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

BUCKET_ORDER = ("position", "open_order", "watch", "chain", "pick")
BUCKET_ZH = {
    "position": "持仓",
    "open_order": "挂单",
    "watch": "关注",
    "chain": "产业链",
    "pick": "选股",
}

# 高频美股核心产业链传导映射：当持仓/挂单/关注含左侧标的时，自动把右侧上游/同行标的纳入 chain 维度。
SUPPLY_CHAIN_MAP: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "NVDA": (("TSM", ("台积电", "TSMC")), ("ASML", ("阿斯麦",)), ("SMCI", ("超微电脑",)), ("MU", ("美光",))),
    "AMD": (("TSM", ("台积电", "TSMC")), ("ASML", ("阿斯麦",)), ("NVDA", ("英伟达",))),
    "AVGO": (("TSM", ("台积电", "TSMC")), ("NVDA", ("英伟达",))),
    "AAPL": (("TSM", ("台积电", "TSMC")), ("QCOM", ("高通",))),
    "TSLA": (("BYDDY", ("比亚迪",)), ("NVDA", ("英伟达",))),
    "MSFT": (("NVDA", ("英伟达",)), ("ORCL", ("甲骨文",))),
    "META": (("NVDA", ("英伟达",)), ("GOOGL", ("谷歌",))),
    "AMZN": (("NVDA", ("英伟达",)), ("MSFT", ("微软",))),
}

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


def build_universe(
    positions: list | None,
    watch_rows: list | None,
    pick_rows: list | None = None,
    open_orders: list | None = None,
) -> list[UniverseName]:
    """持仓、未成交挂单和关注必匹配；选股名单有则一并匹配，并自动扩展核心产业链关联标的。"""
    table: dict[str, UniverseName] = {}
    for row in positions or []:
        _add(table, "position", row, "name_zh", "name_en", "display_name", "long_name", "name")
    for row in open_orders or []:
        if not isinstance(row, dict):
            continue
        _add(table, "open_order", row, "name_zh", "name_en", "display_name", "long_name", "name")
    for row in watch_rows or []:
        _add(table, "watch", row, "name", "name_zh", "name_en", "display_name")
    for row in pick_rows or []:
        _add(table, "pick", row, "name", "name_zh", "name_en", "display_name")

    # 为持仓/挂单/关注中的核心标的扩展产业链上下游映射
    core_syms = [sym for sym, entry in table.items() if entry.buckets & {"position", "open_order", "watch"}]
    for sym in core_syms:
        for peer_sym, peer_names in SUPPLY_CHAIN_MAP.get(sym, ()):
            entry = table.get(peer_sym)
            if entry is None:
                entry = UniverseName(symbol=peer_sym)
                table[peer_sym] = entry
            entry.buckets.add("chain")
            for nm in peer_names:
                entry.names.add(nm)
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
        for raw_sym in getattr(item, "related_symbols", None) or ():
            sym = norm_symbol(raw_sym)
            entry = by_symbol.get(sym)
            if entry is None:
                continue
            row = hit.setdefault(sym, {"symbol": sym, "buckets": _ordered_buckets(entry.buckets), "via": "symbol"})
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
