"""拉取公开新闻源。密钥只从环境变量或钥匙串读，不写进仓库。

失败的源单独记一条，不挡住其它源。CI 设 ``IBKR_ENGINE_NEWS_FIXTURE=1`` 时不访问网络。
"""

from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import ipaddress
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from ibkr_engine.news.items import NewsItem, to_utc_iso
from ibkr_engine.news.match import UniverseName
from ibkr_engine.news.parse import (
    parse_alpaca_news,
    parse_benzinga_news,
    parse_feed_xml,
    parse_finnhub,
    parse_polygon_news,
    parse_wscn_lives,
)
from ibkr_engine.secrets import resolve_secret

RSS_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
_RSS_HEADERS = {
    "User-Agent": RSS_UA,
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

RSS_FEEDS: tuple[tuple[str, str, str], ...] = (
    ("yahoo", "Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ("mw-top", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("mw-realtime", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines"),
    ("cnbc-top", "CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"),
    (
        # CNBC 公开 combinedcms：15839069 是市场/投资头条。
        "cnbc-markets",
        "CNBC",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069",
    ),
)
EDGAR_URL = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&count=20&output=atom"
WSCN_LIVES_URL = "https://api-one-wscn.awtmt.com/apiv1/content/lives"
FINNHUB_GENERAL = "https://finnhub.io/api/v1/news"
FINNHUB_COMPANY = "https://finnhub.io/api/v1/company-news"
POLYGON_NEWS_URL = "https://api.polygon.io/v2/reference/news"
ALPACA_NEWS_URL = "https://data.alpaca.markets/v1beta1/news"
BENZINGA_NEWS_URL = "https://api.benzinga.com/api/v2/news"
COMPANY_SYMBOL_LIMIT = 8
FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "headlines.json"

ALLOWED_NEWS_HOSTS = frozenset(
    {
        "finance.yahoo.com",
        "feeds.content.dowjones.io",
        "search.cnbc.com",
        "www.sec.gov",
        "api-one-wscn.awtmt.com",
        "finnhub.io",
        "api.polygon.io",
        "api.massive.com",
        "data.alpaca.markets",
        "api.benzinga.com",
    }
)

_HTTP_STATE_LOCK = threading.Lock()
_CONDITIONAL_CACHE: dict[str, dict[str, str]] = {}
_SOURCE_BACKOFF_UNTIL: dict[str, float] = {}
_SOURCE_DISABLED: set[str] = set()

_SECRET = re.compile(r"(token|api[_-]?key|apikey)=([^&\s]+)", re.I)
_BEARER = re.compile(r"Bearer\s+\S+", re.I)


def validate_news_url(url: str) -> bool:
    """SSRF 守卫：仅放行白名单 HTTPS 域名与标准 443 端口，拒绝本机、内网与链路本地地址。"""
    raw = str(url or "").strip()
    if not raw:
        return False
    parsed = urlsplit(raw)
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False
    if parsed.port is not None and parsed.port != 443:
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        pass
    if host in {"localhost", "127.0.0.1", "::1"}:
        return False
    return host in ALLOWED_NEWS_HOSTS


def reset_fetch_circuit_state() -> None:
    """仅用于测试重置条件请求缓存与单源退避状态。"""
    with _HTTP_STATE_LOCK:
        _CONDITIONAL_CACHE.clear()
        _SOURCE_BACKOFF_UNTIL.clear()
        _SOURCE_DISABLED.clear()


def forget_source_failures(vendor: str) -> None:
    """换了密钥：这一家因为旧密钥被停用或限流的状态作废，下次抓取重新试。"""
    with _HTTP_STATE_LOCK:
        for source_id in [s for s in {*_SOURCE_DISABLED, *_SOURCE_BACKOFF_UNTIL} if s.startswith(f"{vendor}-")]:
            _SOURCE_DISABLED.discard(source_id)
            _SOURCE_BACKOFF_UNTIL.pop(source_id, None)


@dataclass
class SourceReport:
    id: str
    name: str
    ok: bool
    status: str
    count: int = 0
    error: str = ""
    items: list[NewsItem] = field(default_factory=list)
    tier: str = "free"

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "ok": self.ok,
            "status": self.status,
            "count": self.count,
            "error": self.error,
            "tier": "paid" if str(self.tier or "").lower() == "paid" else "free",
        }


def redact(text: object) -> str:
    raw = _BEARER.sub("Bearer ***", str(text or ""))
    raw = _SECRET.sub(r"\1=***", raw)
    raw = raw.replace("\n", " ").strip()
    return raw[:200]


def finnhub_key() -> str:
    return resolve_secret("IBKR_ENGINE_FINNHUB_API_KEY", "finnhub-api-key")


def polygon_key() -> str:
    return resolve_secret("IBKR_ENGINE_POLYGON_API_KEY", "polygon-api-key")


def alpaca_keys() -> tuple[str, str]:
    k = resolve_secret("IBKR_ENGINE_ALPACA_API_KEY", "alpaca-api-key")
    s = resolve_secret("IBKR_ENGINE_ALPACA_API_SECRET", "alpaca-api-secret")
    return (k, s) if (k and s) else ("", "")


def benzinga_key() -> str:
    return resolve_secret("IBKR_ENGINE_BENZINGA_API_KEY", "benzinga-api-key")


def sec_user_agent() -> str:
    return (os.environ.get("IBKR_ENGINE_SEC_USER_AGENT") or os.environ.get("SEC_USER_AGENT") or "").strip()


def company_symbols(universe: list[UniverseName], limit: int = COMPANY_SYMBOL_LIMIT) -> list[str]:
    ranked: list[tuple[int, str]] = []
    seen: set[str] = set()
    for entry in universe:
        if entry.symbol in seen:
            continue
        if "position" in entry.buckets:
            rank = 0
        elif "open_order" in entry.buckets:
            rank = 1
        elif "watch" in entry.buckets:
            rank = 2
        else:
            continue
        seen.add(entry.symbol)
        ranked.append((rank, entry.symbol))
    ranked.sort()
    return [symbol for _rank, symbol in ranked[:limit]]


def load_fixture(path: str | Path | None = None) -> list[NewsItem]:
    file = Path(path) if path else FIXTURE_PATH
    raw = json.loads(file.read_text(encoding="utf-8"))
    items: list[NewsItem] = []
    if not isinstance(raw, list):
        return items
    for row in raw:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        items.append(
            NewsItem(
                title=title[:300],
                source=str(row.get("source") or "").strip(),
                published_at=to_utc_iso(row.get("published_at")),
                summary=str(row.get("summary") or "").strip()[:800],
                url=str(row.get("url") or "").strip(),
                title_zh=str(row.get("title_zh") or "").strip()[:300],
                summary_zh=str(row.get("summary_zh") or "").strip()[:800],
            )
        )
    return items


def _fixture_mode() -> str:
    return (os.environ.get("IBKR_ENGINE_NEWS_FIXTURE") or "").strip()


def default_fetch(universe: list[UniverseName]) -> tuple[list[NewsItem], list[SourceReport]]:
    mode = _fixture_mode()
    if mode:
        path = None if mode == "1" else mode
        items = load_fixture(path)
        return items, [SourceReport("fixture", "fixture", True, "ok", count=len(items), items=items)]
    return fetch_live(universe)


def fetch_live(universe: list[UniverseName]) -> tuple[list[NewsItem], list[SourceReport]]:
    jobs: list = []
    # 1) 零配置免费实时底座（7x24 中文全球财经电报 + 英文权威实时 RSS + SEC 8-K）
    jobs.append(lambda: _wscn_job())
    for feed_id, name, url in RSS_FEEDS:
        jobs.append(lambda feed_id=feed_id, name=name, url=url: _rss_job(feed_id, name, url))
    ua = sec_user_agent()
    if ua:
        jobs.append(lambda ua=ua: _edgar_job(ua))
    else:
        jobs.append(lambda: SourceReport("edgar-8k", "SEC EDGAR", False, "skipped", tier="free"))

    # 2) 付费/专业阶梯源（检测到环境变量或 Keychain 密钥即自动升级启用，异常单源隔离）
    symbols = company_symbols(universe)
    bz_k = benzinga_key()
    if bz_k:
        jobs.append(lambda key=bz_k: _benzinga_job(key))
    poly_k = polygon_key()
    if poly_k:
        jobs.append(lambda key=poly_k: _polygon_job(key))
    alp_k, alp_s = alpaca_keys()
    if alp_k and alp_s:
        jobs.append(lambda k=alp_k, s=alp_s: _alpaca_job(k, s))
    key = finnhub_key()
    if key:
        jobs.append(lambda key=key: _finnhub_general(key))
        if symbols:
            jobs.append(lambda key=key, symbols=tuple(symbols): _finnhub_company(key, symbols))
    else:
        jobs.append(lambda: SourceReport("finnhub-general", "Finnhub", False, "skipped", tier="paid"))

    reports: list[SourceReport] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for report in pool.map(lambda fn: fn(), jobs):
            reports.append(report)
    items: list[NewsItem] = []
    for report in reports:
        items.extend(report.items)
    return items, reports


class _NotModified(Exception):
    pass


def _check_source_circuit(source_id: str) -> str | None:
    with _HTTP_STATE_LOCK:
        if source_id in _SOURCE_DISABLED:
            return "disabled_401"
        until = _SOURCE_BACKOFF_UNTIL.get(source_id, 0.0)
        if until > time.monotonic():
            return "backoff_429"
    return None


def _note_http_status(source_id: str, status_code: int, headers: dict | Any) -> None:
    if status_code == 401:
        with _HTTP_STATE_LOCK:
            _SOURCE_DISABLED.add(source_id)
    elif status_code == 429:
        retry_raw = ""
        try:
            retry_raw = str(headers.get("retry-after") or "").strip()
        except Exception:
            retry_raw = ""
        wait_sec = 60.0
        if retry_raw.isdigit():
            wait_sec = max(15.0, min(600.0, float(retry_raw)))
        with _HTTP_STATE_LOCK:
            _SOURCE_BACKOFF_UNTIL[source_id] = time.monotonic() + wait_sec


def _get(
    client: httpx.Client,
    url: str,
    *,
    headers: dict,
    params: dict | None = None,
    source_id: str = "",
    use_conditional: bool = True,
) -> bytes:
    """安全出站抓取：SSRF 域名白名单 + 手动逐跳重定向校验 + 流式 2MB 截断 + ETag/304。"""
    cur_url = str(url or "").strip()
    cur_params = params
    req_headers = dict(headers or {})
    if use_conditional and not cur_params:
        with _HTTP_STATE_LOCK:
            meta = _CONDITIONAL_CACHE.get(cur_url)
            if meta:
                if meta.get("etag"):
                    req_headers["If-None-Match"] = meta["etag"]
                if meta.get("last_modified"):
                    req_headers["If-Modified-Since"] = meta["last_modified"]

    for _hop in range(3):
        if not validate_news_url(cur_url):
            raise ValueError("blocked news host")
        with client.stream("GET", cur_url, headers=req_headers, params=cur_params, follow_redirects=False) as resp:
            if resp.status_code == 304:
                raise _NotModified()
            if resp.status_code in {301, 302, 303, 307, 308}:
                loc = str(resp.headers.get("location") or "").strip()
                if not loc:
                    raise ValueError("empty redirect")
                cur_url = urljoin(cur_url, loc)
                cur_params = None
                continue
            if resp.status_code in {401, 429} and source_id:
                _note_http_status(source_id, resp.status_code, resp.headers)
            resp.raise_for_status()
            buf = bytearray()
            for chunk in resp.iter_bytes():
                buf.extend(chunk)
                if len(buf) > 2_000_000:
                    raise ValueError("feed too large")
            if use_conditional and not params:
                etag = str(resp.headers.get("etag") or "").strip()
                lm = str(resp.headers.get("last-modified") or "").strip()
                if etag or lm:
                    with _HTTP_STATE_LOCK:
                        if len(_CONDITIONAL_CACHE) > 64:
                            _CONDITIONAL_CACHE.clear()
                        _CONDITIONAL_CACHE[cur_url] = {"etag": etag, "last_modified": lm}
            return bytes(buf)
    raise ValueError("too many redirects")


def _wscn_job() -> SourceReport:
    if _check_source_circuit("wscn-live"):
        return SourceReport("wscn-live", "7x24快讯", False, "backoff", tier="free")
    try:
        with httpx.Client(timeout=4.5) as client:
            body = _get(
                client,
                WSCN_LIVES_URL,
                headers={"User-Agent": RSS_UA, "Accept": "application/json"},
                params={"channel": "global-channel", "limit": "25"},
                source_id="wscn-live",
                use_conditional=False,
            )
        items = parse_wscn_lives(body, source="7x24快讯")
    except _NotModified:
        return SourceReport("wscn-live", "7x24快讯", True, "not_modified", count=0, tier="free")
    except Exception as exc:
        return SourceReport("wscn-live", "7x24快讯", False, "error", error=redact(exc), tier="free")
    return SourceReport("wscn-live", "7x24快讯", True, "ok", count=len(items), items=items, tier="free")


def _rss_job(feed_id: str, name: str, url: str) -> SourceReport:
    if _check_source_circuit(feed_id):
        return SourceReport(feed_id, name, False, "backoff", tier="free")
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(client, url, headers=_RSS_HEADERS, source_id=feed_id)
        items = parse_feed_xml(body, name)
    except _NotModified:
        return SourceReport(feed_id, name, True, "not_modified", count=0, tier="free")
    except Exception as exc:
        return SourceReport(feed_id, name, False, "error", error=redact(exc), tier="free")
    return SourceReport(feed_id, name, True, "ok", count=len(items), items=items, tier="free")


def _edgar_job(ua: str) -> SourceReport:
    if _check_source_circuit("edgar-8k"):
        return SourceReport("edgar-8k", "SEC EDGAR", False, "backoff", tier="free")
    headers = {"User-Agent": ua, "Accept": "application/atom+xml, application/xml, text/xml"}
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(client, EDGAR_URL, headers=headers, source_id="edgar-8k")
        items = parse_feed_xml(body, "SEC EDGAR")
    except _NotModified:
        return SourceReport("edgar-8k", "SEC EDGAR", True, "not_modified", count=0, tier="free")
    except Exception as exc:
        return SourceReport("edgar-8k", "SEC EDGAR", False, "error", error=redact(exc), tier="free")
    return SourceReport("edgar-8k", "SEC EDGAR", True, "ok", count=len(items), items=items, tier="free")


def _polygon_job(key: str) -> SourceReport:
    if _check_source_circuit("polygon-news"):
        return SourceReport("polygon-news", "Polygon", False, "backoff", tier="paid")
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(
                client,
                POLYGON_NEWS_URL,
                headers={"User-Agent": RSS_UA, "Accept": "application/json", "Authorization": f"Bearer {key}"},
                params={"limit": "25", "order": "desc"},
                source_id="polygon-news",
                use_conditional=False,
            )
        items = parse_polygon_news(body)
    except Exception as exc:
        return SourceReport("polygon-news", "Polygon", False, "error", error=redact(exc), tier="paid")
    return SourceReport("polygon-news", "Polygon", True, "ok", count=len(items), items=items, tier="paid")


def _alpaca_job(key: str, secret: str) -> SourceReport:
    if _check_source_circuit("alpaca-news"):
        return SourceReport("alpaca-news", "Alpaca", False, "backoff", tier="paid")
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(
                client,
                ALPACA_NEWS_URL,
                headers={
                    "User-Agent": RSS_UA,
                    "Accept": "application/json",
                    "APCA-API-KEY-ID": key,
                    "APCA-API-SECRET-KEY": secret,
                },
                params={"limit": "25", "sort": "desc"},
                source_id="alpaca-news",
                use_conditional=False,
            )
        items = parse_alpaca_news(body)
    except Exception as exc:
        return SourceReport("alpaca-news", "Alpaca", False, "error", error=redact(exc), tier="paid")
    return SourceReport("alpaca-news", "Alpaca", True, "ok", count=len(items), items=items, tier="paid")


def _benzinga_job(key: str) -> SourceReport:
    if _check_source_circuit("benzinga-news"):
        return SourceReport("benzinga-news", "Benzinga", False, "backoff", tier="paid")
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(
                client,
                BENZINGA_NEWS_URL,
                headers={"User-Agent": RSS_UA, "Accept": "application/json"},
                params={"token": key, "pageSize": "25"},
                source_id="benzinga-news",
                use_conditional=False,
            )
        items = parse_benzinga_news(body)
    except Exception as exc:
        return SourceReport("benzinga-news", "Benzinga", False, "error", error=redact(exc), tier="paid")
    return SourceReport("benzinga-news", "Benzinga", True, "ok", count=len(items), items=items, tier="paid")


def _finnhub_general(key: str) -> SourceReport:
    if _check_source_circuit("finnhub-general"):
        return SourceReport("finnhub-general", "Finnhub", False, "backoff", tier="paid")
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(
                client,
                FINNHUB_GENERAL,
                headers={"User-Agent": RSS_UA, "Accept": "application/json"},
                params={"category": "general", "token": key},
                source_id="finnhub-general",
                use_conditional=False,
            )
        items = parse_finnhub(body)
    except Exception as exc:
        return SourceReport("finnhub-general", "Finnhub", False, "error", error=redact(exc), tier="paid")
    return SourceReport("finnhub-general", "Finnhub", True, "ok", count=len(items), items=items, tier="paid")


def _finnhub_company(key: str, symbols: tuple[str, ...]) -> SourceReport:
    if _check_source_circuit("finnhub-company"):
        return SourceReport("finnhub-company", "Finnhub", False, "backoff", tier="paid")
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=2)
    items: list[NewsItem] = []
    errors: list[str] = []

    def _fetch_one(symbol: str) -> tuple[list[NewsItem], str]:
        try:
            with httpx.Client(timeout=4.5) as client:
                body = _get(
                    client,
                    FINNHUB_COMPANY,
                    headers={"User-Agent": RSS_UA, "Accept": "application/json"},
                    params={
                        "symbol": symbol,
                        "from": start.isoformat(),
                        "to": today.isoformat(),
                        "token": key,
                    },
                    source_id="finnhub-company",
                    use_conditional=False,
                )
            return parse_finnhub(body), ""
        except Exception as exc:
            return [], redact(exc)

    try:
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(symbols)))) as pool:
            for sub_items, err in pool.map(_fetch_one, symbols):
                items.extend(sub_items)
                if err:
                    errors.append(err)
    except Exception as exc:
        errors.append(redact(exc))
    if items:
        return SourceReport(
            "finnhub-company",
            "Finnhub",
            True,
            "ok" if not errors else "partial",
            count=len(items),
            error="; ".join(errors)[:200],
            items=items,
            tier="paid",
        )
    if errors:
        return SourceReport("finnhub-company", "Finnhub", False, "error", error="; ".join(errors)[:200], tier="paid")
    return SourceReport("finnhub-company", "Finnhub", True, "ok", count=0, tier="paid")
