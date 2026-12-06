"""选股页手动加进分组的股票。

选股脚本重写 `config/stock_picks.json`，不读、不写这份文件。
文件在数据目录 `picks_manual.json`。页面打开时和脚本名单合并。
只记代码、名称、分组。不下单，不写 conid。
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.company_names import cached_company_names, display_company_name, lookup_company
from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.watchlist_panel import parse_watch_symbol

FILE_NAME = "picks_manual.json"
MAX_GROUP = 32
MAX_NAME = 80

_GUARD = threading.Lock()
_LOCKS: dict[str, threading.Lock] = {}
_MEMBERS_CACHE: dict[str, tuple[int, int, list[dict[str, str]]]] = {}
_CATALOG_CACHE: dict[str, tuple[int, int, list[dict[str, str]]]] = {}


def manual_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / FILE_NAME


def load_members(path: Path | str) -> list[dict[str, str]]:
    """文件没有或坏了当作空名单，不抛异常。"""
    return _read(Path(path))


def add_member(
    path: Path | str,
    *,
    symbol: str,
    name: str = "",
    group: str,
    names_path: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """同一代码加进同一分组只留一行。期权和空分组不写盘。"""
    parsed, err = parse_watch_symbol(symbol)
    if err or not parsed:
        return {"ok": False, "error": err or "不是美股代码"}
    cleaned, gerr = _clean_group(group)
    if gerr or not cleaned:
        return {"ok": False, "error": gerr or "没有分组"}
    label = _resolve_name(parsed, name, names_path)
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    stamp = moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    target = Path(path)
    with _lock(target):
        rows = _read(target)
        for item in rows:
            if item["symbol"] == parsed and item["group"] == cleaned:
                return {
                    "ok": True,
                    "already": True,
                    "symbol": parsed,
                    "name": item["name"],
                    "group": cleaned,
                }
        rows.append({"symbol": parsed, "name": label, "group": cleaned, "added_at": stamp})
        _write(target, rows)
    return {"ok": True, "already": False, "symbol": parsed, "name": label, "group": cleaned}


def search_catalog(path: Path | None) -> list[dict[str, str]]:
    """本地名称表，给选股页搜索用（按 mtime 缓存）。不向 IB 查合约。"""
    key = str(path or "")
    mtime_ns = 0
    size = 0
    if path is not None:
        try:
            st = Path(path).stat()
            mtime_ns, size = st.st_mtime_ns, st.st_size
        except OSError:
            pass
    hit = _CATALOG_CACHE.get(key)
    if hit is not None and hit[0] == mtime_ns and hit[1] == size:
        return [dict(item) for item in hit[2]]
    table = cached_company_names(path)
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw, entry in table.items():
        symbol, err = parse_watch_symbol(raw)
        if err or not symbol or symbol in seen:
            continue
        seen.add(symbol)
        label = display_company_name(entry) or symbol
        out.append({"symbol": symbol, "name": label})
    out.sort(key=lambda item: item["symbol"])
    _CATALOG_CACHE[key] = (mtime_ns, size, out)
    return [dict(item) for item in out]


def _clean_group(raw: Any) -> tuple[str, str]:
    text = " ".join(str(raw or "").split())
    if not text:
        return "", "没有分组"
    if len(text) > MAX_GROUP:
        return "", "分组名太长"
    if any(ch in text for ch in "<>/\\"):
        return "", "分组名不对"
    return text, ""


def _resolve_name(symbol: str, name: str, names_path: Path | None) -> str:
    text = " ".join(str(name or "").split())
    if len(text) > MAX_NAME:
        text = text[:MAX_NAME].rstrip()
    if text and text.upper() != symbol:
        return text
    if names_path is not None:
        found = display_company_name(lookup_company(symbol, cached_company_names(names_path)))
        if found:
            return found[:MAX_NAME]
    return text or symbol


def _read(path: Path) -> list[dict[str, str]]:
    key = str(path)
    try:
        st = path.stat()
    except OSError:
        return []
    hit = _MEMBERS_CACHE.get(key)
    if hit is not None and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return [dict(item) for item in hit[2]]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return []
    items = raw.get("members") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return []
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        symbol, err = parse_watch_symbol(item.get("symbol"))
        group, gerr = _clean_group(item.get("group"))
        if err or not symbol or gerr or not group:
            continue
        pair = (symbol, group)
        if pair in seen:
            continue
        seen.add(pair)
        name = " ".join(str(item.get("name") or "").split()) or symbol
        out.append(
            {
                "symbol": symbol,
                "name": name[:MAX_NAME],
                "group": group,
                "added_at": str(item.get("added_at") or ""),
            }
        )
    _MEMBERS_CACHE[key] = (st.st_mtime_ns, st.st_size, out)
    return [dict(item) for item in out]


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    atomic_write_json(path, {"members": rows})


def _lock(path: Path) -> threading.Lock:
    key = str(path)
    with _GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[key] = lock
        return lock
