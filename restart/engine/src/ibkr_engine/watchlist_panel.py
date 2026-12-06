"""面板「关注」名单。和选股页的峰哥关注栏不是同一份数据。

选股名单在 `restart/screening/picks/watchlist.yaml`，由选股脚本读写。
本模块只读写自己的 JSON（默认 `restart/engine/config/watchlist_panel.json`），
不打开那份 YAML。

v1 只收美股正股和 ETF。上限 30。不下单。
写入必须带 Gateway 核对过的 conid。没有 conid 的旧行仍能读出来。
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_write_json

from ibkr_engine.stock_detail import normalize_symbol

MAX_SYMBOLS = 30
FULL_ERROR = "关注已满 30 只"
OPTION_ERROR = "关注页只收正股和 ETF，不收期权"

_OPTION_WORD = re.compile(r"(^|[^A-Z])(PUT|CALL)([^A-Z]|$)")
_OCC = re.compile(r"\d{6}[CP]\d")


def parse_watch_symbol(raw: Any) -> tuple[str | None, str]:
    """美股代码。期权描述、OCC 短码一律拒绝。BRK.B / BRK B 收成 BRK.B。"""
    text = str(raw or "").strip().upper()
    if not text:
        return None, "请输入美股代码"
    compact = re.sub(r"\s+", "", text)
    if "'" in text or _OPTION_WORD.search(text) or _OCC.search(compact):
        return None, OPTION_ERROR
    # 多于两段、或第二段不是单字母类别，不当成正股代码。
    parts = text.split()
    if len(parts) > 2 or (len(parts) == 2 and not re.fullmatch(r"[A-Z]", parts[1])):
        return None, OPTION_ERROR
    symbol = normalize_symbol(text)
    if symbol is None:
        return None, "不是美股代码"
    return symbol, ""


def plan_watch_market_data(
    *,
    active: bool,
    wanted: list[str],
    already: set[str],
    owned: set[str],
    keep: set[str],
) -> dict[str, Any]:
    """关注页行情线：只订 SMART。离开页面时取消自己订的线。

    持仓或策略宇宙已经在用的线留着，不因为离开关注页被取消。
    不返回 OVERNIGHT。v1 不另订夜盘。
    """
    ordered: list[str] = []
    if active:
        for raw in wanted:
            symbol, _err = parse_watch_symbol(raw)
            if symbol and symbol not in ordered:
                ordered.append(symbol)
    want = set(ordered)
    cancel = [symbol for symbol in owned if symbol not in want and symbol not in keep]
    release = [symbol for symbol in owned if symbol not in want and symbol in keep]
    subscribe = [symbol for symbol in ordered if symbol not in already and symbol not in owned]
    return {
        "exchange": "SMART",
        "sec_type": "STK",
        "subscribe": subscribe,
        "cancel": cancel,
        "release": release,
    }


class PanelWatchlist:
    """一份有顺序的代码表。文件不存在当作空名单，第一次写入才创建。"""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def items(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._sorted(self._read())

    def symbols(self) -> list[str]:
        return [str(item["symbol"]) for item in self.items()]

    def contains(self, symbol: str) -> bool:
        parsed, _err = parse_watch_symbol(symbol)
        if not parsed:
            return False
        return parsed in set(self.symbols())

    def add_contract(self, contract: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
        """只收已经核对过的合约。缺 conid、期权、自由文本都不写盘。"""
        symbol, err = parse_watch_symbol((contract or {}).get("symbol"))
        if err or not symbol:
            return {"ok": False, "error": err or "不是美股代码", "limit": MAX_SYMBOLS}
        sec_type = str((contract or {}).get("sec_type") or "STK").strip().upper()
        if sec_type != "STK":
            return {"ok": False, "error": OPTION_ERROR, "limit": MAX_SYMBOLS}
        try:
            con_id = int((contract or {}).get("con_id") or 0)
        except (TypeError, ValueError):
            con_id = 0
        if con_id <= 0:
            return {"ok": False, "error": "合约未通过校验", "limit": MAX_SYMBOLS}
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        with self._lock:
            rows = self._read()
            for item in rows:
                if item["symbol"] == symbol or int(item.get("con_id") or 0) == con_id:
                    return {
                        "ok": True,
                        "already": True,
                        "symbol": item["symbol"],
                        "con_id": int(item.get("con_id") or 0) or con_id,
                        "count": len(rows),
                        "limit": MAX_SYMBOLS,
                    }
            if len(rows) >= MAX_SYMBOLS:
                return {
                    "ok": False,
                    "error": FULL_ERROR,
                    "symbol": symbol,
                    "con_id": con_id,
                    "count": len(rows),
                    "limit": MAX_SYMBOLS,
                }
            rows.append(
                {
                    "symbol": symbol,
                    "sec_type": "STK",
                    "con_id": con_id,
                    "primary_exchange": str((contract or {}).get("primary_exchange") or ""),
                    "long_name": str((contract or {}).get("long_name") or ""),
                    "added_at": moment.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
                    "order": len(rows),
                }
            )
            self._write(rows)
            count = len(rows)
        return {
            "ok": True,
            "already": False,
            "symbol": symbol,
            "con_id": con_id,
            "count": count,
            "limit": MAX_SYMBOLS,
        }

    def remove(self, raw: Any) -> dict[str, Any]:
        symbol, err = parse_watch_symbol(raw)
        if err or not symbol:
            return {"ok": False, "error": err or "不是美股代码", "limit": MAX_SYMBOLS}
        with self._lock:
            current = self._read()
            kept = [item for item in current if item["symbol"] != symbol]
            removed_flag = len(kept) != len(current)
            if removed_flag:
                self._write(self._reindex(kept))
            count = len(kept)
        return {
            "ok": True,
            "removed": removed_flag,
            "symbol": symbol,
            "count": count,
            "limit": MAX_SYMBOLS,
        }

    def reorder(self, raw_symbols: list[Any]) -> dict[str, Any]:
        parsed: list[str] = []
        for raw in raw_symbols or []:
            symbol, err = parse_watch_symbol(raw)
            if err or not symbol:
                return {"ok": False, "error": err or "不是美股代码", "limit": MAX_SYMBOLS}
            if symbol in parsed:
                return {"ok": False, "error": "排序里有重复代码", "limit": MAX_SYMBOLS}
            parsed.append(symbol)
        with self._lock:
            current = self._read()
            have = [item["symbol"] for item in self._sorted(current)]
            if parsed != have and set(parsed) != set(have):
                return {"ok": False, "error": "排序名单和当前关注不一致", "limit": MAX_SYMBOLS}
            if len(parsed) != len(have):
                return {"ok": False, "error": "排序名单和当前关注不一致", "limit": MAX_SYMBOLS}
            by_symbol = {item["symbol"]: item for item in current}
            ordered = []
            for index, symbol in enumerate(parsed):
                item = dict(by_symbol[symbol])
                item["order"] = index
                ordered.append(item)
            self._write(ordered)
        return {"ok": True, "symbols": parsed, "count": len(parsed), "limit": MAX_SYMBOLS}

    def _read(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError, UnicodeError):
            return []
        rows = raw.get("symbols") if isinstance(raw, dict) else None
        if not isinstance(rows, list):
            return []
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in rows:
            if not isinstance(item, dict):
                continue
            symbol, err = parse_watch_symbol(item.get("symbol"))
            if err or not symbol or symbol in seen:
                continue
            sec_type = str(item.get("sec_type") or "STK").strip().upper()
            if sec_type != "STK":
                continue
            seen.add(symbol)
            try:
                order = int(item.get("order"))
            except (TypeError, ValueError):
                order = len(out)
            try:
                con_id = int(item.get("con_id") or 0)
            except (TypeError, ValueError):
                con_id = 0
            out.append(
                {
                    "symbol": symbol,
                    "sec_type": "STK",
                    "con_id": con_id if con_id > 0 else 0,
                    "primary_exchange": str(item.get("primary_exchange") or ""),
                    "long_name": str(item.get("long_name") or ""),
                    "added_at": str(item.get("added_at") or ""),
                    "order": order,
                }
            )
        return out

    def _write(self, rows: list[dict[str, Any]]) -> None:
        payload = {"version": 1, "symbols": self._reindex(rows)}
        atomic_write_json(self.path, payload, fsync=True)

    @staticmethod
    def _sorted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(rows, key=lambda item: (int(item.get("order") or 0), str(item.get("symbol") or "")))

    @staticmethod
    def _reindex(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ordered = PanelWatchlist._sorted(rows)
        out = []
        for index, item in enumerate(ordered):
            copy = dict(item)
            copy["order"] = index
            out.append(copy)
        return out
