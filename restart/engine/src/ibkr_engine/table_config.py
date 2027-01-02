"""新版桌面端统一表格配置（持仓、选股、订单、筛选器、账本归因）。

独立落盘于数据目录 `desk_tables.json`，与旧版 `list_columns.json` 互不覆盖。
支持列顺序、隐藏列、列宽、预设模板、整数截断开关与持仓聚合模式（平铺 / 按标的）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_update_json, read_json_safe

DESK_TABLE_PAGES = (
    "positions",
    "picks",
    "orders",
    "screener",
    "ledger_attr",
    "ledger_pnl",
    "ledger_daily",
    "ledger_pos",
    "ledger_symbol",
    "ledger_fills",
    "bk_journal",
    "auto_trade",
    "order_archive",
    "order_fills",
    "news",
)
FILE_NAME = "desk_tables.json"
MIN_COL_WIDTH = 34
MAX_COL_WIDTH = 520
CURRENT_TRUNC_V = 2

PINNED_COLS: dict[str, tuple[str, ...]] = {
    "positions": ("no",),
    "picks": ("no",),
    "orders": ("no", "id", "symbol"),
    "screener": ("no", "sel", "name"),
    "ledger_attr": ("symbol",),
    "ledger_pnl": ("no", "chk"),
    "ledger_daily": ("no", "trade_date"),
    "ledger_pos": ("no", "chk"),
    "ledger_symbol": ("no", "symbol"),
    "ledger_fills": ("no", "chk"),
    "bk_journal": ("no", "chk"),
    "auto_trade": ("num",),
    "order_archive": ("no",),
    "order_fills": ("no",),
    "news": ("no",),
}

# 持仓与选股共用同一套「列表 + 多图宫格 + 右侧共享详情」工作台，仅通过声明式页面配置区分字段与特性。
DESK_WORKBENCH_PROFILES: dict[str, dict[str, Any]] = {
    "positions": {
        "page_id": "positions",
        "title": "持仓",
        "code_col": "symbol",
        "default_columns": (
            "no",
            "symbol",
            "name",
            "qty",
            "avg",
            "last",
            "chg",
            "pct",
            "mv",
            "pnl",
            "pnlPct",
            "day",
            "weight",
            "marginPct",
            "protect",
        ),
        "multi_chart": True,
        "right_detail": True,
        "overview": True,
        "total_row": True,
        "group_by_underlying": True,
        "screener_entry": False,
        "trailing_act": "positions",
    },
    "picks": {
        "page_id": "picks",
        "title": "选股",
        "code_col": "code",
        "default_columns": ("no", "code", "name", "last", "pct", "chg", "vol", "cap"),
        "multi_chart": True,
        "right_detail": True,
        "overview": False,
        "total_row": False,
        "group_by_underlying": False,
        "screener_entry": True,
        "trailing_act": "picks",
    },
}


def desk_tables_path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def default_desk_table(page_id: str) -> dict[str, Any]:
    return {
        "order": [],
        "hidden": [],
        "widths": {},
        "preset": "standard",
        "trunc_int": page_id == "positions",
        "trunc_v": CURRENT_TRUNC_V,
        "group_by": "flat",
        "hide_locked": page_id == "positions",
    }


def normalize_desk_table(page_id: str, raw: Any) -> dict[str, Any]:
    """清洗单页桌面表格配置，保证字段类型与边界安全。"""
    if page_id not in DESK_TABLE_PAGES:
        raise ValueError(page_id)
    base = default_desk_table(page_id)
    if not isinstance(raw, dict):
        return base

    pinned = set(PINNED_COLS.get(page_id, ()))

    order: list[str] = []
    for item in raw.get("order") or []:
        if isinstance(item, str):
            key = item.strip()
            if key and len(key) <= 32 and key not in order:
                order.append(key)

    hidden: list[str] = []
    for item in raw.get("hidden") or []:
        if isinstance(item, str):
            key = item.strip()
            if key and len(key) <= 32 and key not in pinned and key not in hidden:
                hidden.append(key)

    widths: dict[str, int] = {}
    raw_widths = raw.get("widths")
    if isinstance(raw_widths, dict):
        for k, v in raw_widths.items():
            if not isinstance(k, str):
                continue
            key = k.strip()
            if not key or len(key) > 32:
                continue
            try:
                num = int(round(float(v)))
            except (TypeError, ValueError):
                continue
            widths[key] = max(MIN_COL_WIDTH, min(MAX_COL_WIDTH, num))

    preset = str(raw.get("preset") or "standard").strip()[:32] or "standard"
    try:
        raw_trunc_v = int(raw.get("trunc_v") or 0)
    except (TypeError, ValueError):
        raw_trunc_v = 0
    if page_id == "positions" and raw_trunc_v < CURRENT_TRUNC_V:
        trunc_int = True
    else:
        trunc_int = bool(raw.get("trunc_int", page_id == "positions"))
    group_by = str(raw.get("group_by") or "flat").strip().lower()
    if group_by not in {"flat", "underlying"}:
        group_by = "flat"
    hide_locked = bool(raw.get("hide_locked", True)) if page_id == "positions" else False

    return {
        "order": order,
        "hidden": hidden,
        "widths": widths,
        "preset": preset,
        "trunc_int": trunc_int,
        "trunc_v": CURRENT_TRUNC_V,
        "group_by": group_by if page_id == "positions" else "flat",
        "hide_locked": hide_locked,
    }


def load_desk_tables(path: Path) -> dict[str, dict[str, Any]]:
    """读取全部桌面表格配置。缺失或损坏时返回默认配置，不抛异常。"""
    parsed = read_json_safe(path, {})
    raw = parsed if isinstance(parsed, dict) else {}
    return {page: normalize_desk_table(page, raw.get(page)) for page in DESK_TABLE_PAGES}


def save_desk_table(path: Path, page_id: str, raw: Any) -> dict[str, Any]:
    """原子保存单页桌面表格配置（路径级线程锁 + 独立临时文件）。"""
    if page_id not in DESK_TABLE_PAGES:
        raise ValueError(page_id)
    cleaned = normalize_desk_table(page_id, raw)

    def _update(existing: Any) -> dict[str, dict[str, Any]]:
        src = existing if isinstance(existing, dict) else {}
        merged = {page: normalize_desk_table(page, src.get(page)) for page in DESK_TABLE_PAGES}
        merged[page_id] = cleaned
        return merged

    atomic_update_json(path, _update, default={})
    return cleaned


def reset_desk_table(path: Path, page_id: str) -> dict[str, Any]:
    """重置单页桌面表格配置为默认值。"""
    if page_id not in DESK_TABLE_PAGES:
        raise ValueError(page_id)
    return save_desk_table(path, page_id, default_desk_table(page_id))
