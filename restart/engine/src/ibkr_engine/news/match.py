"""把标题和摘要对上持仓、关注、选股。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ibkr_engine.news.items import NewsItem

_TOKEN = re.compile(r"(?<![A-Za-z])(\$?)([A-Z]{1,5}(?:\.[A-Z])?)(?![A-Za-z])")
_SUFFIX = re.compile(
    r"(?:,?\s+|\s+)(?:Inc\.?|Incorporated|Corp\.?|Corporation|Ltd\.?|Limited|PLC|Co\.?|Company)\.?$",
    re.I,
)
_CJK = re.compile(r"[\u4e00-\u9fff]")
_SPLIT = re.compile(r"[（）()·/|,，]+")
_SYMBOL = re.compile(r"[A-Z]{1,5}(?:\.[A-Z])?")

BUCKET_ORDER = ("position", "watch", "pick")
BUCKET_ZH = {"position": "持仓", "watch": "关注", "pick": "选股"}

# 标题里大写很常见、又不是这只股票的词。前面带 $ 仍然算代码。
SYMBOL_STOP = frozenset(
    {
        "US",
        "AI",
        "IT",
        "ON",
        "ALL",
        "BIG",
        "LOW",
        "NOW",
        "FOR",
        "ARE",
        "CEO",
        "CFO",
        "COO",
        "IPO",
        "ETF",
        "EPS",
        "GDP",
        "CPI",
        "FED",
        "SEC",
        "USD",
        "ATH",
        "OTC",
        "YOY",
        "QOQ",
        "FDA",
        "EU",
        "UK",
        "IMF",
        "ECB",
        "BOJ",
        "PCE",
        "NFP",
        "NYSE",
        "API",
        "THE",
        "AND",
        "NEW",
        "TOP",
    }
)
NAME_STOP = frozenset(
    {
        "group",
        "holdings",
        "international",
        "technologies",
        "technology",
        "company",
        "corporation",
        "class",
        "common",
        "stock",
        "shares",
        "the",
    }
)


@dataclass
class UniverseName:
    symbol: str
    buckets: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)


def norm_symbol(raw: object) -> str:
    text = str(raw or "").strip().upper().replace(" ", ".")
    if not _SYMBOL.fullmatch(text):
        return ""
    return text


def _name_ok(text: str) -> bool:
    if not text or text.lower() in NAME_STOP:
        return False
    if _CJK.search(text):
        return len(_CJK.findall(text)) >= 2
    letters = re.sub(r"[^A-Za-z]", "", text)
    return len(letters) >= 4


def name_variants(raw: object) -> list[str]:
    text = re.sub(r"\s+", " ", str(raw or "")).strip()
    if not text or text in {"—", "-", "–", "暂无"}:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for part in [text, *_SPLIT.split(text)]:
        cleaned = _SUFFIX.sub("", part).strip(" ,.")
        cleaned = _SUFFIX.sub("", cleaned).strip(" ,.")
        if not _name_ok(cleaned):
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        found.append(cleaned)
    return found


def _qty_open(row: dict) -> bool:
    if "qty" not in row:
        return True
    try:
        return float(row.get("qty") or 0) != 0
    except (TypeError, ValueError):
        return True


def _add(table: dict[str, UniverseName], bucket: str, row: dict, *fields: str) -> None:
    if not isinstance(row, dict) or not _qty_open(row):
        return
    symbol = norm_symbol(row.get("symbol"))
    if not symbol:
        return
    entry = table.get(symbol)
    if entry is None:
        entry = UniverseName(symbol=symbol)
        table[symbol] = entry
    entry.buckets.add(bucket)
    for field_name in fields:
        for name in name_variants(row.get(field_name)):
            entry.names.add(name)


def build_universe(positions: list | None, watch_rows: list | None, pick_rows: list | None = None) -> list[UniverseName]:
    """持仓和关注必匹配。选股名单有则一并匹配，没有就跳过。"""
    table: dict[str, UniverseName] = {}
    for row in positions or []:
        _add(table, "position", row, "name_zh", "name_en", "display_name", "long_name", "name")
    for row in watch_rows or []:
        _add(table, "watch", row, "name", "name_zh", "name_en", "display_name")
    for row in pick_rows or []:
        _add(table, "pick", row, "name", "name_zh", "name_en", "display_name")
    return [table[key] for key in sorted(table)]


def _ordered_buckets(buckets: set[str]) -> list[str]:
    return [name for name in BUCKET_ORDER if name in buckets]


def _name_in(text: str, name: str) -> bool:
    if _CJK.search(name):
        return name in text
    return re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", text, re.I) is not None


def match_items(items: list[NewsItem], universe: list[UniverseName]) -> None:
    by_symbol = {entry.symbol: entry for entry in universe}
    for item in items:
        text = f"{item.title}\n{item.summary}"
        hit: dict[str, dict] = {}
        for dollar, token in _TOKEN.findall(text):
            entry = by_symbol.get(token)
            if entry is None:
                continue
            if token in SYMBOL_STOP and not dollar:
                continue
            row = hit.setdefault(token, {"symbol": token, "buckets": _ordered_buckets(entry.buckets), "via": "symbol"})
            row["via"] = "symbol"
        for entry in universe:
            for name in entry.names:
                if not _name_in(text, name):
                    continue
                row = hit.setdefault(
                    entry.symbol,
                    {"symbol": entry.symbol, "buckets": _ordered_buckets(entry.buckets), "via": "name"},
                )
                if row["via"] != "symbol":
                    row["via"] = "name"
                break
        rows = [hit[key] for key in sorted(hit)]
        item.matches = rows
        buckets: set[str] = set()
        for row in rows:
            buckets.update(row["buckets"])
        item.buckets = _ordered_buckets(buckets)
        item.relevant = bool(rows)
        if not item.relevant:
            item.analysis = None
