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
from pathlib import Path

import httpx

from ibkr_engine.news.items import NewsItem, to_utc_iso
from ibkr_engine.news.match import UniverseName
from ibkr_engine.news.parse import parse_feed_xml, parse_finnhub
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
FINNHUB_GENERAL = "https://finnhub.io/api/v1/news"
FINNHUB_COMPANY = "https://finnhub.io/api/v1/company-news"
COMPANY_SYMBOL_LIMIT = 6
FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "headlines.json"

_SECRET = re.compile(r"(token|api[_-]?key|apikey)=([^&\s]+)", re.I)
_BEARER = re.compile(r"Bearer\s+\S+", re.I)


@dataclass
class SourceReport:
    id: str
    name: str
    ok: bool
    status: str
    count: int = 0
    error: str = ""
    items: list[NewsItem] = field(default_factory=list)

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "ok": self.ok,
            "status": self.status,
            "count": self.count,
            "error": self.error,
        }


def redact(text: object) -> str:
    raw = _BEARER.sub("Bearer ***", str(text or ""))
    raw = _SECRET.sub(r"\1=***", raw)
    raw = raw.replace("\n", " ").strip()
    return raw[:200]


def finnhub_key() -> str:
    return resolve_secret("IBKR_ENGINE_FINNHUB_API_KEY", "finnhub-api-key")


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
        elif "watch" in entry.buckets:
            rank = 1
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
    for feed_id, name, url in RSS_FEEDS:
        jobs.append(lambda feed_id=feed_id, name=name, url=url: _rss_job(feed_id, name, url))
    ua = sec_user_agent()
    if ua:
        jobs.append(lambda ua=ua: _edgar_job(ua))
    else:
        jobs.append(lambda: SourceReport("edgar-8k", "SEC EDGAR", False, "skipped"))
    key = finnhub_key()
    symbols = company_symbols(universe)
    if key:
        jobs.append(lambda key=key: _finnhub_general(key))
        if symbols:
            jobs.append(lambda key=key, symbols=tuple(symbols): _finnhub_company(key, symbols))
    else:
        jobs.append(lambda: SourceReport("finnhub-general", "Finnhub", False, "skipped"))
    reports: list[SourceReport] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for report in pool.map(lambda fn: fn(), jobs):
            reports.append(report)
    items: list[NewsItem] = []
    for report in reports:
        items.extend(report.items)
    return items, reports


def _get(client: httpx.Client, url: str, *, headers: dict, params: dict | None = None) -> bytes:
    response = client.get(url, headers=headers, params=params, follow_redirects=True)
    response.raise_for_status()
    if len(response.content) > 2_000_000:
        raise ValueError("feed too large")
    return response.content


def _rss_job(feed_id: str, name: str, url: str) -> SourceReport:
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(client, url, headers=_RSS_HEADERS)
        items = parse_feed_xml(body, name)
    except Exception as exc:
        return SourceReport(feed_id, name, False, "error", error=redact(exc))
    return SourceReport(feed_id, name, True, "ok", count=len(items), items=items)


def _edgar_job(ua: str) -> SourceReport:
    headers = {"User-Agent": ua, "Accept": "application/atom+xml, application/xml, text/xml"}
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(client, EDGAR_URL, headers=headers)
        items = parse_feed_xml(body, "SEC EDGAR")
    except Exception as exc:
        return SourceReport("edgar-8k", "SEC EDGAR", False, "error", error=redact(exc))
    return SourceReport("edgar-8k", "SEC EDGAR", True, "ok", count=len(items), items=items)


def _finnhub_general(key: str) -> SourceReport:
    try:
        with httpx.Client(timeout=5.0) as client:
            body = _get(
                client,
                FINNHUB_GENERAL,
                headers={"User-Agent": RSS_UA, "Accept": "application/json"},
                params={"category": "general", "token": key},
            )
        items = parse_finnhub(body)
    except Exception as exc:
        return SourceReport("finnhub-general", "Finnhub", False, "error", error=redact(exc))
    return SourceReport("finnhub-general", "Finnhub", True, "ok", count=len(items), items=items)


def _finnhub_company(key: str, symbols: tuple[str, ...]) -> SourceReport:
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
        )
    if errors:
        return SourceReport("finnhub-company", "Finnhub", False, "error", error="; ".join(errors)[:200])
    return SourceReport("finnhub-company", "Finnhub", True, "ok", count=0)
