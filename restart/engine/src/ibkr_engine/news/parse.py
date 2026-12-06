"""把 RSS、Atom、Finnhub JSON 收成同一条结构。不访问网络。"""

from __future__ import annotations

import json
from xml.etree import ElementTree as ET

from ibkr_engine.news.items import MAX_SUMMARY, NewsItem, strip_html, to_utc_iso

_PER_FEED = 30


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


def parse_feed_xml(payload: bytes | str, source: str, *, limit: int = _PER_FEED) -> list[NewsItem]:
    if isinstance(payload, str):
        raw = payload.encode("utf-8")
    else:
        raw = payload
    if len(raw) > 2_000_000:
        raise ValueError("feed too large")
    root = ET.fromstring(raw)
    items: list[NewsItem] = []
    for node in root.iter():
        if _local(node.tag) not in {"item", "entry"}:
            continue
        title = _child_text(node, "title")
        if not title:
            continue
        summary = _child_text(node, "description") or _child_text(node, "summary") or _child_text(node, "content")
        items.append(
            NewsItem(
                title=title[:300],
                source=source,
                published_at=_when(node),
                summary=summary[:MAX_SUMMARY],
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
            )
        )
        if len(items) >= limit:
            break
    return items
