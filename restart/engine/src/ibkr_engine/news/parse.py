"""把 RSS、Atom、Finnhub JSON 收成同一条结构。不访问网络。"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from ibkr_engine.news.items import MAX_CONTENT, MAX_SUMMARY, NewsItem, strip_html, strip_html_paragraphs, to_utc_iso

_PER_FEED = 30
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_XXE_RE = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child_text(node: ET.Element, name: str) -> str:
    for child in list(node):
        if _local(child.tag) == name:
            return strip_html("".join(child.itertext()))
    return ""


def _link(node: ET.Element) -> str:
    for child in list(node):
        if _local(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if href:
            return href
        text = (child.text or "").strip()
        if text:
            return text
    return ""


def _when(node: ET.Element) -> str:
    for name in ("published", "updated", "pubDate", "date"):
        text = _child_text(node, name)
        if text:
            iso = to_utc_iso(text)
            if iso:
                return iso
    return ""


def _child_paragraphs(node: ET.Element, name: str) -> str:
    for child in list(node):
        if _local(child.tag) == name:
            return strip_html_paragraphs("".join(child.itertext()))
    return ""


def _headline_from_body(body: str, max_len: int = 72) -> str:
    text = strip_html(body)
    if len(text) <= max_len:
        return text
    # 优先在首个句末标点截出清爽标题
    m = re.search(r"[。！？!?；;\n]", text[: max_len + 12])
    if m and m.start() >= 16:
        return text[: m.start() + 1].strip()
    return text[:max_len].rstrip(" ，,;；:：") + "…"


def _summary_from_body(body: str, max_len: int = 260) -> str:
    text = strip_html(body)
    if len(text) <= max_len:
        return text
    m = re.search(r"[。！？!?；;]", text[max_len - 40 : max_len + 20])
    if m:
        return text[: max_len - 40 + m.start() + 1].strip()
    return text[:max_len].rstrip(" ，,;；") + "…"


def parse_feed_xml(payload: bytes | str, source: str, *, limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, str):
        raw = payload.encode("utf-8")
    else:
        raw = payload
    if len(raw) > 2_000_000:
        raise ValueError("feed too large")
    if _XXE_RE.search(raw):
        raise ValueError("xml doctype/entity forbidden")
    root = ET.fromstring(raw)
    items: list[NewsItem] = []
    for node in root.iter():
        if _local(node.tag) not in {"item", "entry"}:
            continue
        title = _child_text(node, "title")
        if not title:
            continue
        desc = _child_text(node, "description") or _child_text(node, "summary")
        desc_full = _child_paragraphs(node, "description") or _child_paragraphs(node, "summary")
        encoded = _child_paragraphs(node, "encoded") or _child_paragraphs(node, "content")
        raw_full = encoded if len(encoded) >= len(desc_full) else desc_full
        summary = desc[:MAX_SUMMARY] if len(desc) <= MAX_SUMMARY else _summary_from_body(desc, max_len=280)
        if not summary:
            summary = _summary_from_body(encoded, max_len=280)
        full_content = raw_full if len(raw_full) > len(summary) + 16 else ""
        items.append(
            NewsItem(
                title=title[:300],
                source=source,
                published_at=_when(node),
                summary=summary[:MAX_SUMMARY],
                content=full_content[:MAX_CONTENT],
                url=_link(node),
            )
        )
        if len(items) >= limit:
            break
    return items


def parse_finnhub(payload: object, *, source_fallback: str = "Finnhub", limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    if isinstance(payload, dict):
        message = strip_html(payload.get("error") or payload.get("message") or "finnhub")
        raise ValueError(message[:160] or "finnhub")
    if not isinstance(payload, list):
        raise ValueError("finnhub")
    items: list[NewsItem] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        title = strip_html(row.get("headline") or row.get("title") or "")
        if not title:
            continue
        source = strip_html(row.get("source") or "") or source_fallback
        items.append(
            NewsItem(
                title=title[:300],
                source=source[:80],
                published_at=to_utc_iso(row.get("datetime") or row.get("published_at")),
                summary=strip_html(row.get("summary") or "")[:MAX_SUMMARY],
                url=str(row.get("url") or "").strip(),
                source_tier="paid",
                article_id=str(row.get("id") or "").strip(),
            )
        )
        if len(items) >= limit:
            break
    return items


def _cn_time_to_utc(value: object) -> str:
    """解析中文 7x24 快讯时间：Unix 秒直转 UTC；无时区日期串显式按 Asia/Shanghai 转 UTC。"""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return to_utc_iso(value)
    text = str(value or "").strip()
    if not text:
        return ""
    if text.isdigit():
        num = int(text)
        if num > 10_000_000_000:
            num = num // 1000
        return to_utc_iso(num)
    if text.endswith("Z") or "+" in text[10:]:
        return to_utc_iso(text)
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T")).replace(tzinfo=_SHANGHAI)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return to_utc_iso(text)


def parse_wscn_lives(payload: object, *, source: str = "7x24快讯", limit: int = _PER_FEED) -> list[NewsItem]:
    """解析华尔街见闻全球 7x24 免费实时财经快讯 JSON。"""
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    rows = []
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            rows = data["items"]
        elif isinstance(payload.get("items"), list):
            rows = payload["items"]
    items: list[NewsItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_content = row.get("content_text") or row.get("content") or ""
        full_content = strip_html_paragraphs(raw_content)[:MAX_CONTENT]
        plain_content = strip_html(raw_content)
        explicit_title = strip_html(row.get("title") or "")
        title = explicit_title or _headline_from_body(plain_content, max_len=72)
        if not title:
            continue
        summary_text = _summary_from_body(plain_content, max_len=260)
        uri = str(row.get("uri") or row.get("url") or "").strip()
        items.append(
            NewsItem(
                title=title[:300],
                title_zh=title[:300],
                source=source,
                published_at=_cn_time_to_utc(row.get("display_time") or row.get("created_at")),
                summary=summary_text[:MAX_SUMMARY],
                summary_zh=summary_text[:MAX_SUMMARY],
                content=full_content,
                content_zh=full_content,
                url=uri if uri.startswith(("http://", "https://")) else "",
                source_tier="free",
                article_id=str(row.get("id") or "").strip(),
            )
        )
        if len(items) >= limit:
            break
    return items


def parse_polygon_news(payload: object, *, limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    rows = payload.get("results") if isinstance(payload, dict) else []
    items: list[NewsItem] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        title = strip_html(row.get("title") or "")
        if not title:
            continue
        pub = row.get("publisher") if isinstance(row.get("publisher"), dict) else {}
        src = strip_html(pub.get("name") or "") or "Polygon"
        tickers = [str(t).upper() for t in (row.get("tickers") or []) if t][:6]
        desc = strip_html(row.get("description") or "")
        if tickers and not any(t in title for t in tickers):
            desc = f"[{' '.join(tickers)}] {desc}".strip()
        items.append(
            NewsItem(
                title=title[:300],
                source=src[:80],
                published_at=to_utc_iso(row.get("published_utc")),
                summary=desc[:MAX_SUMMARY],
                url=str(row.get("article_url") or "").strip(),
                source_tier="paid",
                article_id=str(row.get("id") or "").strip(),
            )
        )
        if len(items) >= limit:
            break
    return items


def parse_alpaca_news(payload: object, *, limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    rows = payload.get("news") if isinstance(payload, dict) else []
    items: list[NewsItem] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        title = strip_html(row.get("headline") or "")
        if not title:
            continue
        syms = [str(s).upper() for s in (row.get("symbols") or []) if s][:6]
        summary = strip_html(row.get("summary") or "")
        if syms and not any(s in title for s in syms):
            summary = f"[{' '.join(syms)}] {summary}".strip()
        items.append(
            NewsItem(
                title=title[:300],
                source=strip_html(row.get("source") or "") or "Alpaca",
                published_at=to_utc_iso(row.get("created_at") or row.get("updated_at")),
                summary=summary[:MAX_SUMMARY],
                url=str(row.get("url") or "").strip(),
                source_tier="paid",
                article_id=str(row.get("id") or "").strip(),
            )
        )
        if len(items) >= limit:
            break
    return items


def parse_benzinga_news(payload: object, *, limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    rows = payload if isinstance(payload, list) else (payload.get("data") if isinstance(payload, dict) else [])
    items: list[NewsItem] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        title = strip_html(row.get("title") or "")
        if not title:
            continue
        stocks = [str(s.get("name") or "").upper() for s in (row.get("stocks") or []) if isinstance(s, dict) and s.get("name")][:6]
        raw_teaser = strip_html(row.get("teaser") or "")
        raw_body = strip_html_paragraphs(row.get("body") or "")[:MAX_CONTENT]
        teaser = raw_teaser or _summary_from_body(raw_body, max_len=260)
        if stocks and not any(s in title for s in stocks):
            teaser = f"[{' '.join(stocks)}] {teaser}".strip()
        items.append(
            NewsItem(
                title=title[:300],
                source="Benzinga",
                published_at=to_utc_iso(row.get("created") or row.get("updated")),
                summary=teaser[:MAX_SUMMARY],
                content=raw_body if len(raw_body) > len(teaser) + 16 else "",
                url=str(row.get("url") or "").strip(),
                source_tier="paid",
                article_id=str(row.get("id") or "").strip(),
            )
        )
        if len(items) >= limit:
            break
    return items
