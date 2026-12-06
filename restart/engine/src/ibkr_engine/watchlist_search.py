"""关注页合约搜索。身份以 Gateway 返回的合约为准。

代码、中文名、英文名都能对上。拼音以后再说。
只留美股正股和 ETF（secType=STK、美元）。没有 conid 的结果丢掉。
"""

from __future__ import annotations

import re
from typing import Any

from ibkr_engine.company_names import CompanyName, display_company_name, lookup_company
from ibkr_engine.watchlist_panel import parse_watch_symbol

MAX_RESULTS = 12
LOCAL_LOOKUP_CAP = 3

NOT_FOUND = "找不到这只"
INVALID_CONTRACT = "合约未通过校验"
NEED_PICK = "有多只，请从列表选择"
DISCONNECTED = "未连接"
SEARCH_TIMEOUT = "查询超时"

_ETF = re.compile(r"\bETF\b", re.IGNORECASE)


def is_us_equity(row: dict[str, Any] | None) -> bool:
    """美元正股或 ETF。期权、外币、缺字段里明确不是 STK 的都不要。"""
    if not isinstance(row, dict):
        return False
    sec = str(row.get("sec_type") or row.get("secType") or "STK").strip().upper()
    if sec != "STK":
        return False
    currency = str(row.get("currency") or "USD").strip().upper()
    return currency == "USD"


def type_label(row: dict[str, Any]) -> str:
    stock_type = str(row.get("stock_type") or "").strip().upper()
    if stock_type == "ETF" or _ETF.search(str(row.get("long_name") or "")):
        return "ETF"
    return "股票"


def candidate_symbols(query: str, table: dict[str, CompanyName]) -> list[str]:
    """本地名称表里对得上的代码。调用方再用 Gateway 核对 conid。

    单字母只认完整代码，避免把半个字母扩成几十次合约查询。
    """
    text = str(query or "").strip()
    if not text:
        return []
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    parsed, err = parse_watch_symbol(text)
    if parsed and not err:
        scored.append((100, parsed))
        seen.add(parsed)
    if len(text) < 2 or not table:
        return [symbol for _score, symbol in scored]
    needle = text.lower()
    compact = needle.replace(".", "").replace(" ", "")
    for raw_symbol, entry in table.items():
        symbol, sym_err = parse_watch_symbol(raw_symbol)
        if sym_err or not symbol or symbol in seen:
            continue
        score = _name_score(needle, compact, symbol, entry)
        if score:
            scored.append((score, symbol))
            seen.add(symbol)
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [symbol for _score, symbol in scored]


def merge_search_rows(
    ib_rows: list[dict[str, Any]],
    extra_rows: list[dict[str, Any]],
    names: dict[str, CompanyName],
    *,
    limit: int = MAX_RESULTS,
) -> list[dict[str, Any]]:
    """Gateway 搜索在前，本地名称补上的、并且已经核对过的合约在后。按 conid 去重。"""
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for raw in list(ib_rows or []) + list(extra_rows or []):
        row = _public_row(raw, names)
        if row is None or row["con_id"] in seen:
            continue
        seen.add(row["con_id"])
        out.append(row)
        if len(out) >= limit:
            break
    return out


def _public_row(raw: dict[str, Any], names: dict[str, CompanyName]) -> dict[str, Any] | None:
    if not is_us_equity(raw):
        return None
    symbol, err = parse_watch_symbol(raw.get("symbol"))
    if err or not symbol:
        return None
    try:
        con_id = int(raw.get("con_id") or 0)
    except (TypeError, ValueError):
        return None
    if con_id <= 0:
        return None
    long_name = str(raw.get("long_name") or raw.get("description") or "").strip()
    entry = lookup_company(symbol, names)
    name = display_company_name(entry) or long_name
    market = str(raw.get("primary_exchange") or raw.get("market") or "").strip()
    return {
        "symbol": symbol,
        "name": name,
        "long_name": long_name,
        "market": market,
        "sec_type": "STK",
        "type": type_label({**raw, "long_name": long_name}),
        "con_id": con_id,
        "currency": "USD",
    }


def _name_score(needle: str, compact: str, symbol: str, entry: CompanyName) -> int:
    sym = symbol.lower().replace(".", "").replace(" ", "")
    if sym == compact:
        return 100
    en = (entry.en or "").lower()
    zh = (entry.zh or "").lower()
    if sym.startswith(compact):
        return 80
    if needle in zh or needle in en:
        return 60
    if any(part.startswith(needle) for part in en.replace(",", " ").split()):
        return 50
    return 0
