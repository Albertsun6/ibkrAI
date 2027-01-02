"""新闻条目、去重、按时间倒序。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_TITLE_KEY = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")
_UTM = re.compile(r"^(utm_|mc_|yclid|gclid|fbclid)", re.I)
_CORRECTION_RE = re.compile(r"(?:\bcorrection\b|\bcorrected\b|更正|修正|撤回)", re.I)

MAX_ITEMS = 80
MAX_SUMMARY = 600
MAX_CONTENT = 12000


@dataclass
class NewsItem:
    title: str
    source: str
    published_at: str
    summary: str
    url: str
    title_zh: str = ""
    summary_zh: str = ""
    matches: list[dict] = field(default_factory=list)
    relevant: bool = False
    buckets: list[str] = field(default_factory=list)
    analysis: dict | None = None
    source_tier: str = "free"
    article_id: str = ""
    content: str = ""
    content_zh: str = ""
    provider_code: str = ""
    related_symbols: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = strip_html(self.title)[:300]
        self.summary = strip_html(self.summary)[:MAX_SUMMARY]
        if self.title_zh:
            self.title_zh = strip_html(self.title_zh)[:300]
        if self.summary_zh:
            self.summary_zh = strip_html(self.summary_zh)[:MAX_SUMMARY]
        if self.content:
            self.content = strip_html_paragraphs(self.content)[:MAX_CONTENT]
        if self.content_zh:
            self.content_zh = strip_html_paragraphs(self.content_zh)[:MAX_CONTENT]
        self.source_tier = "paid" if str(self.source_tier or "").lower() == "paid" else "free"
        self.article_id = str(self.article_id or "").strip()[:120]
        self.provider_code = str(self.provider_code or "").strip().upper()[:24]

    def public(self) -> dict:
        url = self.url if self.url.startswith(("http://", "https://")) else ""
        summary_eff = self.summary_zh or self.summary
        content_eff = self.content_zh or self.content
        has_full = bool(
            (len(content_eff) > len(summary_eff) + 24)
            or bool(url)
            or bool(self.provider_code and self.article_id)
        )
        return {
            "item_key": compute_item_key(self),
            "title": self.title,
            "title_zh": self.title_zh,
            "source": self.source,
            "source_tier": self.source_tier,
            "provider_code": self.provider_code,
            "article_id": self.article_id,
            "published_at": self.published_at,
            "summary": self.summary,
            "summary_zh": self.summary_zh,
            "content": self.content,
            "content_zh": self.content_zh,
            "has_full_content": has_full,
            "url": url,
            "relevant": bool(self.relevant),
            "buckets": list(self.buckets),
            "matches": [dict(row) for row in self.matches],
            "analysis": None if self.analysis is None else dict(self.analysis),
        }


def compute_item_key(item: NewsItem) -> str:
    if item.article_id:
        return f"{item.source.lower()}:id:{item.article_id}"
    if item.url:
        return f"url:{item.url.strip().lower()}"
    digest = hashlib.sha1(f"{item.source}|{item.title}".encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"h:{digest}"


_BLOCK_BREAK = re.compile(r"</(?:p|div|li|br|h[1-6]|tr)>|<br\s*/?>", re.I)


def strip_html_paragraphs(raw: object) -> str:
    """保留自然段落换行（\\n\\n）的 HTML 清洗，供完整正文阅读与朗读使用。"""
    text = _BLOCK_BREAK.sub("\n\n", str(raw or ""))
    text = _TAG.sub(" ", text)
    text = unescape(text)
    paras = []
    for part in re.split(r"\n{2,}|\r\n\r\n", text):
        cleaned = _SPACE.sub(" ", part).strip()
        if cleaned:
            paras.append(cleaned)
    return "\n\n".join(paras)


def strip_html(raw: object) -> str:
    text = _TAG.sub(" ", str(raw or ""))
    return _SPACE.sub(" ", unescape(text)).strip()


def to_utc_iso(value: object) -> str:
    """统一成 UTC 的 ``YYYY-MM-DDTHH:MM:SSZ``。认不出就空串。"""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            moment = datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return ""
        return _fmt(moment)
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return _fmt(moment.astimezone(timezone.utc))
    text = str(value).strip()
    if not text:
        return ""
    if text.isdigit():
        return to_utc_iso(int(text))
    moment = _parse_datetime(text)
    if moment is None:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return _fmt(moment.astimezone(timezone.utc))


def _fmt(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_datetime(text: str) -> datetime | None:
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError, OverflowError):
        parsed = None
    if parsed is not None:
        return parsed
    raw = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def sort_epoch(item: NewsItem) -> float:
    if not item.published_at:
        return float("-inf")
    try:
        moment = datetime.fromisoformat(item.published_at.replace("Z", "+00:00"))
    except ValueError:
        return float("-inf")
    return moment.timestamp()


def _title_key(title: str) -> str:
    return _TITLE_KEY.sub("", (title or "").lower())


def _url_key(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    base, _, query = raw.partition("?")
    kept = []
    for part in query.split("&"):
        if not part or _UTM.match(part):
            continue
        kept.append(part)
    joined = base.rstrip("/")
    if kept:
        joined = joined + "?" + "&".join(kept)
    return joined.lower()


def _absorb(prev: NewsItem, item: NewsItem) -> None:
    # 严格更晚时间戳的明确更正稿保留新正文（防止“新时间+旧正文”错配，无论合并顺序如何）；普通转载仍保留更长摘要/正文。
    item_newer = bool(item.published_at and prev.published_at and item.published_at > prev.published_at)
    prev_newer = bool(prev.published_at and item.published_at and prev.published_at > item.published_at)
    item_is_correction = bool(item_newer and _CORRECTION_RE.search(f"{item.title} {item.summary}"))
    prev_is_correction = bool(prev_newer and _CORRECTION_RE.search(f"{prev.title} {prev.summary}"))
    if item_is_correction:
        prev.published_at = item.published_at
        if item.summary:
            prev.summary = item.summary
            prev.summary_zh = item.summary_zh or ""
        if item.content:
            prev.content = item.content
            prev.content_zh = item.content_zh or ""
        else:
            prev.content = ""
            prev.content_zh = ""
        if item.title:
            prev.title = item.title
            prev.title_zh = item.title_zh or ""
    elif prev_is_correction:
        # prev 本身就是更新时间戳的更正稿，绝不让更早旧稿的更长正文覆盖它
        pass
    else:
        if len(item.summary) > len(prev.summary):
            prev.summary = item.summary
            prev.summary_zh = item.summary_zh or ""
        elif not prev.summary_zh and item.summary_zh and item.summary == prev.summary:
            prev.summary_zh = item.summary_zh
        if len(item.content) > len(prev.content):
            prev.content = item.content
            prev.content_zh = item.content_zh or ""
        elif not prev.content_zh and item.content_zh and item.content == prev.content:
            prev.content_zh = item.content_zh
        if item.published_at and (not prev.published_at or item.published_at > prev.published_at):
            prev.published_at = item.published_at
    if item.source_tier == "paid":
        prev.source_tier = "paid"
    if not prev.provider_code and item.provider_code:
        prev.provider_code = item.provider_code
    if not prev.article_id and item.article_id:
        prev.article_id = item.article_id
    if not prev.url and item.url:
        prev.url = item.url
    if not prev.source and item.source:
        prev.source = item.source
    if not prev.title and item.title:
        prev.title = item.title
    if not prev.title_zh and item.title_zh:
        prev.title_zh = item.title_zh
    if item.related_symbols:
        merged_syms = list(dict.fromkeys([*prev.related_symbols, *item.related_symbols]))
        prev.related_symbols = merged_syms


def dedupe_news(items: list[NewsItem]) -> list[NewsItem]:
    """同一 URL 或同一标题（忽略大小写和标点）只留一条。摘要取更长的，时间取更晚的。"""
    by_url: dict[str, NewsItem] = {}
    by_title: dict[str, NewsItem] = {}
    out: list[NewsItem] = []
    for item in items:
        if not (item.title or "").strip():
            continue
        url_key = _url_key(item.url)
        title_key = _title_key(item.title)
        prev = by_url.get(url_key) if url_key else None
        if prev is None and title_key:
            prev = by_title.get(title_key)
        if prev is None:
            out.append(item)
        else:
            _absorb(prev, item)
            item = prev
        if url_key:
            by_url[url_key] = item
        if title_key:
            by_title[title_key] = item
    return out


def sort_news(items: list[NewsItem]) -> list[NewsItem]:
    """新的在前。没有时间的保持原顺序，排在最后。"""
    known = [item for item in items if item.published_at]
    unknown = [item for item in items if not item.published_at]
    known.sort(key=sort_epoch, reverse=True)
    return known + unknown


def merge_news(items: list[NewsItem], *, limit: int = MAX_ITEMS) -> list[NewsItem]:
    merged = sort_news(dedupe_news(items))
    if limit > 0:
        return merged[:limit]
    return merged
