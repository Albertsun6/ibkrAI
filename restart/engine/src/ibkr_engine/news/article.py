"""按需只读新闻完整正文提取器（ADR-0021）。

安全红线：
1. 严禁接收任意用户外部 URL；仅通过服务端已收录的 item_key / alert_id 查找记录的 url 或 IBKR (provider_code, article_id)。
2. 外部网页抓取严格执行精确主机白名单 + HTTPS 443 + 单次 DNS 解析校验（拒绝一切私网/回环/链路本地/保留地址及 ::ffff: IPv6 映射）+ 直连已校验公网 IP（保留 TLS SNI 证书校验，消除 DNS Rebinding 窗口）+ 最多 3 跳重定向校验 + 1.5MB 流式硬上限。
3. 有界磁盘缓存 news_articles_cache.json（上限 120 条、TTL 48 小时、原子写盘）。
"""

from __future__ import annotations

import gzip
import hashlib
import http.client
import ipaddress
import json
import logging
import re
import socket
import ssl
import threading
import time
import zlib
from collections import OrderedDict
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.news.items import MAX_CONTENT, NewsItem, strip_html_paragraphs

log = logging.getLogger("ibkr_engine.news.article")

ARTICLE_CACHE_FILE = "news_articles_cache.json"
ARTICLE_CACHE_MAX = 120
ARTICLE_CACHE_TTL_SEC = 48 * 3600
MAX_ARTICLE_BYTES = 1_500_000
MAX_REDIRECT_HOPS = 3
FETCH_TIMEOUT_SEC = 4.5

ALLOWED_ARTICLE_HOSTS = frozenset(
    {
        "finance.yahoo.com",
        "www.cnbc.com",
        "cnbc.com",
        "www.marketwatch.com",
        "marketwatch.com",
        "wallstreetcn.com",
        "api-one-wscn.awtmt.com",
        "www.sec.gov",
        "finnhub.io",
        "www.reuters.com",
        "www.benzinga.com",
        "api.benzinga.com",
    }
)

_ARTICLE_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
_NOISE_BLOCK_RE = re.compile(
    r"<(?:script|style|noscript|svg|nav|footer|header|aside|form|iframe)[^>]*>[\s\S]*?</(?:script|style|noscript|svg|nav|footer|header|aside|form|iframe)>",
    re.I,
)
_JSONLD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>', re.I)
_ARTICLE_TAG_RE = re.compile(r"<(?:article|main)\b[^>]*>([\s\S]*?)</(?:article|main)>", re.I)
_P_TAG_RE = re.compile(r"<p\b[^>]*>([\s\S]*?)</p>", re.I)


def _is_public_ip(raw_ip: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw_ip)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        return False
    return bool(ip.is_global)


def validate_article_url(url: str) -> tuple[str, str]:
    """校验文章 URL 仅限白名单精确主机 + HTTPS + 标准 443 端口，返回 (host, path_and_query)。"""
    raw = str(url or "").strip()
    if not raw:
        raise ValueError("empty article url")
    parsed = urlsplit(raw)
    if parsed.scheme.lower() != "https":
        raise ValueError("https required")
    host = (parsed.hostname or "").strip().lower()
    if not host or host not in ALLOWED_ARTICLE_HOSTS:
        raise ValueError(f"blocked article host: {host}")
    if parsed.port is not None and parsed.port != 443:
        raise ValueError("only port 443 allowed")
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    return host, path


def resolve_and_validate_public_ip(host: str) -> tuple[int, str]:
    """单次 DNS 解析并严格校验全部返回地址均为公网 IP，返回 (address_family, ip_str)。"""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not infos:
        raise ValueError("dns resolution empty")
    chosen: tuple[int, str] | None = None
    for family, _socktype, _proto, _canon, sockaddr in infos:
        ip_str = str(sockaddr[0])
        if not _is_public_ip(ip_str):
            raise ValueError(f"blocked non-public ip: {ip_str}")
        if chosen is None:
            chosen = (family, ip_str)
    if chosen is None:
        raise ValueError("no valid public ip")
    return chosen


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """直接连接已校验的公网 IP，但保持原始域名用于 TLS SNI 与证书校验（防 DNS Rebinding）。"""

    def __init__(self, host: str, pinned_ip: str, *, timeout: float = FETCH_TIMEOUT_SEC) -> None:
        ctx = ssl.create_default_context()
        super().__init__(host, port=443, timeout=timeout, context=ctx)
        self._pinned_ip = pinned_ip
        self._sni_host = host

    def connect(self) -> None:
        raw_sock = socket.create_connection((self._pinned_ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(raw_sock, server_hostname=self._sni_host)


def _decompress_bounded(raw: bytes, *, wbits: int, max_out: int) -> bytes:
    """流式有界解压（防 gzip/deflate 压缩炸弹耗尽内存）。"""
    dec = zlib.decompressobj(wbits)
    out = bytearray()
    pos = 0
    step = 32768
    while pos < len(raw):
        chunk = raw[pos : pos + step]
        pos += step
        remaining = max_out - len(out)
        piece = dec.decompress(chunk, remaining + 1)
        out.extend(piece)
        if len(out) > max_out or dec.unconsumed_tail:
            raise ValueError("decompressed article too large")
    tail = dec.flush(max_out - len(out) + 1)
    out.extend(tail)
    if len(out) > max_out:
        raise ValueError("decompressed article too large")
    return bytes(out)


def _read_bounded_response(resp: http.client.HTTPResponse) -> bytes:
    buf = bytearray()
    while True:
        chunk = resp.read(32768)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > MAX_ARTICLE_BYTES:
            raise ValueError("article payload too large")
    raw = bytes(buf)
    enc = str(resp.getheader("Content-Encoding") or "").lower().strip()
    max_expanded = MAX_ARTICLE_BYTES * 2
    if enc == "gzip":
        raw = _decompress_bounded(raw, wbits=16 + zlib.MAX_WBITS, max_out=max_expanded)
    elif enc == "deflate":
        try:
            raw = _decompress_bounded(raw, wbits=zlib.MAX_WBITS, max_out=max_expanded)
        except zlib.error:
            raw = _decompress_bounded(raw, wbits=-zlib.MAX_WBITS, max_out=max_expanded)
    return raw


def extract_readable_text(html_bytes: bytes, *, content_type: str = "") -> str:
    """从 HTML 或 JSON 响应中提取干净的多段正文。"""
    text = html_bytes.decode("utf-8", errors="replace")
    if "application/json" in (content_type or "").lower():
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                data = obj.get("data") if isinstance(obj.get("data"), dict) else obj
                body = data.get("content_text") or data.get("content") or data.get("body") or ""
                if body:
                    return strip_html_paragraphs(body)[:MAX_CONTENT]
        except Exception:
            pass
        return ""

    # 1) 优先尝试 JSON-LD articleBody（Yahoo / CNBC / MarketWatch / Reuters 常用结构化正文）
    for m in _JSONLD_RE.finditer(text):
        blob = m.group(1).strip()
        if not blob:
            continue
        try:
            parsed = json.loads(blob)
        except Exception:
            continue
        stack = parsed if isinstance(parsed, list) else [parsed]
        for node in stack:
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            if isinstance(graph, list):
                stack.extend(g for g in graph if isinstance(g, dict))
            body = node.get("articleBody")
            if isinstance(body, str) and len(body.strip()) >= 120:
                return strip_html_paragraphs(unescape(body))[:MAX_CONTENT]

    # 2) 剔除脚本/样式/导航后，从 <article>/<main> 或正文 <p> 提取自然段
    cleaned = _NOISE_BLOCK_RE.sub(" ", text)
    art_m = _ARTICLE_TAG_RE.search(cleaned)
    scope = art_m.group(1) if art_m else cleaned
    paras: list[str] = []
    seen: set[str] = set()
    for pm in _P_TAG_RE.finditer(scope):
        p = strip_html_paragraphs(pm.group(1)).strip()
        if len(p) < 24:
            continue
        low = p.lower()
        if any(skip in low for skip in ("cookie", "subscribe", "all rights reserved", "sign in to")):
            continue
        if p in seen:
            continue
        seen.add(p)
        paras.append(p)
        if sum(len(x) for x in paras) >= MAX_CONTENT:
            break
    if paras:
        return "\n\n".join(paras)[:MAX_CONTENT]
    return ""


def fetch_external_article_text(url: str, *, timeout_sec: float = FETCH_TIMEOUT_SEC) -> str:
    """防 DNS Rebinding 的外部白名单新闻正文抓取。"""
    cur_url = str(url or "").strip()
    for _hop in range(MAX_REDIRECT_HOPS + 1):
        host, path = validate_article_url(cur_url)
        _fam, pinned_ip = resolve_and_validate_public_ip(host)
        conn = _PinnedHTTPSConnection(host, pinned_ip, timeout=timeout_sec)
        try:
            conn.request(
                "GET",
                path,
                headers={
                    "Host": host,
                    "User-Agent": _ARTICLE_UA,
                    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                    "Accept-Encoding": "gzip, deflate",
                    "Connection": "close",
                },
            )
            resp = conn.getresponse()
            if resp.status in {301, 302, 303, 307, 308}:
                loc = str(resp.getheader("Location") or "").strip()
                if not loc:
                    raise ValueError("empty redirect")
                cur_url = urljoin(cur_url, loc)
                continue
            if resp.status != 200:
                return ""
            ctype = str(resp.getheader("Content-Type") or "")
            raw = _read_bounded_response(resp)
            return extract_readable_text(raw, content_type=ctype)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    raise ValueError("too many redirects")


class ArticleCache:
    """有界原子磁盘缓存（最多 120 条，TTL 48 小时）。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._rows: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._load()

    def _load(self) -> None:
        raw = read_json_safe(self.path, {})
        if not isinstance(raw, dict):
            return
        now = time.time()
        for k, v in raw.items():
            if not isinstance(v, dict):
                continue
            ts = float(v.get("ts") or 0.0)
            if ts and now - ts > ARTICLE_CACHE_TTL_SEC:
                continue
            self._rows[str(k)] = {
                "content": str(v.get("content") or "")[:MAX_CONTENT],
                "content_zh": str(v.get("content_zh") or "")[:MAX_CONTENT],
                "ts": ts or now,
            }
        while len(self._rows) > ARTICLE_CACHE_MAX:
            self._rows.popitem(last=False)

    def get(self, key: str) -> dict[str, str] | None:
        with self._lock:
            row = self._rows.get(key)
            if not row:
                return None
            if time.time() - float(row.get("ts") or 0.0) > ARTICLE_CACHE_TTL_SEC:
                self._rows.pop(key, None)
                return None
            self._rows.move_to_end(key)
            return {"content": row["content"], "content_zh": row["content_zh"]}

    def put(self, key: str, content: str, content_zh: str) -> None:
        if not content and not content_zh:
            return
        with self._lock:
            self._rows.pop(key, None)
            self._rows[key] = {
                "content": str(content or "")[:MAX_CONTENT],
                "content_zh": str(content_zh or "")[:MAX_CONTENT],
                "ts": time.time(),
            }
            while len(self._rows) > ARTICLE_CACHE_MAX:
                self._rows.popitem(last=False)
            snapshot = dict(self._rows)
        try:
            atomic_write_json(self.path, snapshot)
        except Exception:
            log.debug("新闻正文缓存写盘失败", exc_info=True)


def _article_cache_key(item: NewsItem) -> str:
    ident = f"{item.provider_code}:{item.article_id}" if (item.provider_code and item.article_id) else (item.url or item.title)
    return hashlib.sha256(ident.encode("utf-8", errors="ignore")).hexdigest()[:24]


def resolve_full_article(
    engine: Any,
    news_service: Any,
    key: str,
    *,
    cache: ArticleCache | None = None,
) -> dict[str, Any] | None:
    """严格按服务端已收录 key 解析完整正文（本地已有 -> 缓存 -> IBKR reqNewsArticle -> 白名单网页提取 -> 自动译中）。"""
    clean_key = str(key or "").strip()
    if not clean_key:
        return None
    monitor = getattr(engine, "news_monitor", None)
    item: NewsItem | None = None
    if monitor is not None and hasattr(monitor, "find_item"):
        item = monitor.find_item(clean_key)
    if item is None and news_service is not None and hasattr(news_service, "find_item"):
        item = news_service.find_item(clean_key)
    if item is None:
        return None

    data_dir = Path(getattr(getattr(engine, "cfg", None), "data_dir", None) or getattr(news_service, "data_dir", "."))
    art_cache = cache or ArticleCache(data_dir / ARTICLE_CACHE_FILE)
    ckey = _article_cache_key(item)

    content = str(item.content or "").strip()
    content_zh = str(item.content_zh or "").strip()
    summary_eff = str(item.summary_zh or item.summary or "").strip()

    if len(content_zh or content) <= len(summary_eff) + 24:
        cached = art_cache.get(ckey)
        if cached:
            content = cached["content"] or content
            content_zh = cached["content_zh"] or content_zh

    if len(content_zh or content) <= len(summary_eff) + 24:
        # 通道 1：IBKR 原生单篇 reqNewsArticle
        broker = getattr(engine, "broker", None)
        fetch_ib = getattr(broker, "fetch_ib_news_article", None)
        if item.provider_code and item.article_id and callable(fetch_ib):
            try:
                raw_ib = str(fetch_ib(item.provider_code, item.article_id, timeout_sec=3.5) or "").strip()
                if raw_ib:
                    content = strip_html_paragraphs(raw_ib)[:MAX_CONTENT]
            except Exception:
                log.debug("IBKR 单篇正文拉取失败", exc_info=True)

    if len(content_zh or content) <= len(summary_eff) + 24 and item.url:
        # 通道 2：白名单外部源安全正文提取
        try:
            extracted = fetch_external_article_text(item.url)
            if extracted and len(extracted) > len(summary_eff):
                content = extracted[:MAX_CONTENT]
        except Exception:
            log.debug("外部新闻正文提取降级", exc_info=True)

    # 若正文为英文，按需自动译为简体中文
    if content and not content_zh:
        translator = getattr(monitor, "_translator", None) or getattr(news_service, "translator", None)
        if translator is not None and hasattr(translator, "translate_text"):
            try:
                zh = translator.translate_text(content)
                if zh:
                    content_zh = zh[:MAX_CONTENT]
            except Exception:
                log.debug("新闻正文译中失败，保留原文", exc_info=True)
        else:
            from ibkr_engine.news.translate import _mostly_zh

            if _mostly_zh(content):
                content_zh = content

    if content or content_zh:
        art_cache.put(ckey, content, content_zh)
        if monitor is not None and hasattr(monitor, "update_item_content"):
            monitor.update_item_content(clean_key, content=content, content_zh=content_zh)
        else:
            item.content = content[:MAX_CONTENT]
            if content_zh:
                item.content_zh = content_zh[:MAX_CONTENT]

    final_zh = content_zh or content or summary_eff
    an = item.analysis if isinstance(item.analysis, dict) else {}
    return {
        "ok": True,
        "key": clean_key,
        "title": item.title,
        "title_zh": item.title_zh or item.title,
        "summary": item.summary,
        "summary_zh": item.summary_zh or item.summary,
        "content": content,
        "content_zh": final_zh,
        "full_available": bool(len(content_zh or content) > len(summary_eff) + 24),
        "url": item.url if item.url.startswith(("http://", "https://")) else "",
        "source": item.source,
        "published_at": item.published_at,
        "stance": str(an.get("stance") or "neutral"),
        "stance_zh": str(an.get("stance_zh") or "中性"),
        "stance_label": str(an.get("stance_label") or ("利多" if an.get("stance") == "bullish" else ("利空" if an.get("stance") == "bearish" else "中性"))),
        "reason": str(an.get("reason") or an.get("conclusion") or ""),
        "via": str(an.get("via") or "rule"),
    }
