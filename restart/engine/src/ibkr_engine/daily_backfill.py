"""选股、关注、持仓要补的日 K。

只决定「哪些代码的磁盘日 K 还没覆盖上一个交易日」。
真正的 reqHistoricalData 由 DetailFeed 按已有的历史数据节奏发出，写进 data/market_cache。
不下单，不订行情。
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from ibkr_engine.bar_freshness import bars_cover_returns
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.stock_detail import normalize_symbol


def collect_bar_symbols(
    picks: dict[str, Any] | None,
    watch_items: list[dict[str, Any]] | None,
    positions: list[Any] | None,
    manual: list[dict[str, Any]] | None = None,
) -> list[str]:
    """选股行、峰哥关注、手动分组、面板关注、持仓标的。去重，保持这个顺序。"""
    ordered: list[str] = []
    seen: set[str] = set()

    def add(raw: Any) -> None:
        sym = normalize_symbol(raw) or ""
        if not sym or sym in seen:
            return
        seen.add(sym)
        ordered.append(sym)

    picks = picks or {}
    if picks.get("ok"):
        for row in list(picks.get("rows") or []) + list(picks.get("watchlist") or []):
            if isinstance(row, dict):
                add(row.get("symbol"))
    for item in manual or []:
        if isinstance(item, dict):
            add(item.get("symbol"))
    for item in watch_items or []:
        if isinstance(item, dict):
            add(item.get("symbol"))
        else:
            add(item)
    for pos in positions or []:
        sec = str(getattr(pos, "sec_type", "") or "").upper()
        if sec and sec not in {"STK", "OPT"}:
            continue
        add(getattr(pos, "symbol", None))
    return ordered


_DISK_BARS_CACHE: dict[str, tuple[int, int, list[dict[str, Any]]]] = {}
_DISK_BARS_CACHE_MAX = 512


def _disk_bars(data_dir: Path | str, symbol: str) -> list[dict[str, Any]]:
    path = market_cache_file(cache_dir_for(data_dir), symbol)
    try:
        st = path.stat()
    except OSError:
        return []
    key = str(path)
    cached = _DISK_BARS_CACHE.get(key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return []
    if not isinstance(raw, dict):
        return []
    bars = raw.get("bars")
    result = bars if isinstance(bars, list) else []
    if len(_DISK_BARS_CACHE) >= _DISK_BARS_CACHE_MAX:
        _DISK_BARS_CACHE.clear()
    _DISK_BARS_CACHE[key] = (st.st_mtime_ns, st.st_size, result)
    return result


def symbols_missing_bars(data_dir: Path | str, symbols: list[str], as_of: date) -> list[str]:
    """磁盘日 K 还盖不住 as_of 的上一个交易日。这些才去排队。"""
    missing: list[str] = []
    for raw in symbols:
        sym = normalize_symbol(raw) or ""
        if not sym:
            continue
        if bars_cover_returns(_disk_bars(data_dir, sym), as_of):
            continue
        missing.append(sym)
    return missing
