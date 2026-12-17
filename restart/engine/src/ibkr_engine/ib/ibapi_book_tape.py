"""IbapiBroker 合约搜索、关注/桌面行情池预算、深度与逐笔成交 Mixin（只读，不含报单边界）。"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.account_cards import ACCOUNT_NUMBER_TAGS, ACCOUNT_TEXT_TAGS
from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_HARD_CAP,
    ACCOUNT_SUMMARY_SOFT_CAP,
    ACCOUNT_SUMMARY_TAGS,
    MKT_DATA_DELAYED_FROZEN,
    MKT_DATA_FROZEN,
    MKT_DATA_LIVE,
    TICK_ASK,
    TICK_ASK_SIZE,
    TICK_BID,
    TICK_BID_SIZE,
    TICK_CLOSE,
    TICK_DELAYED_ASK,
    TICK_DELAYED_ASK_SIZE,
    TICK_DELAYED_BID,
    TICK_DELAYED_BID_SIZE,
    TICK_DELAYED_CLOSE,
    TICK_DELAYED_HIGH,
    TICK_DELAYED_LAST,
    TICK_DELAYED_LAST_SIZE,
    TICK_DELAYED_LOW,
    TICK_DELAYED_OPEN,
    TICK_DELAYED_VOLUME,
    TICK_HIGH,
    TICK_LAST,
    TICK_LAST_SIZE,
    TICK_LOW,
    TICK_OPEN,
    TICK_OPTION_IMPLIED_VOL,
    TICK_VOLUME,
    UNDERLYING_IV_GENERIC_TICKS,
)
from ibkr_engine.expected_range import normalize_iv
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib.detail_feed import ib_symbol
from ibkr_engine.ib_time import parse_ib_time
from ibkr_engine.models import (
    AccountPnL,
    ObservedExecution,
    ObservedOrder,
    Position,
    Quote,
    effective_quote_price,
    order_storage_key,
)

log = logging.getLogger("ibkr_engine.ib")

_DELAYED_TICKS = frozenset(
    {
        TICK_DELAYED_BID,
        TICK_DELAYED_ASK,
        TICK_DELAYED_LAST,
        TICK_DELAYED_CLOSE,
        TICK_DELAYED_HIGH,
        TICK_DELAYED_LOW,
        TICK_DELAYED_OPEN,
        TICK_DELAYED_VOLUME,
        TICK_DELAYED_BID_SIZE,
        TICK_DELAYED_ASK_SIZE,
        TICK_DELAYED_LAST_SIZE,
    }
)
_BOOK_DENY = frozenset({354, 10089, 10090, 10092, 10167, 10186, 10189, 10197, 2152, 309, 310, 316, 317})


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) > 1e12:
        return None
    return number


def _parse_ib_time(raw: str | None) -> datetime | None:
    return parse_ib_time(raw)


def _ib_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) > 1e100:
        return None
    return number


def _matching_symbol_row(desc: Any) -> dict[str, Any] | None:
    """reqMatchingSymbols 的一条结果。公司名在 contract.description。"""
    if isinstance(desc, dict):
        contract = desc.get("contract") or desc
        long_name = str(desc.get("long_name") or desc.get("description") or "")
    else:
        contract = getattr(desc, "contract", None) or desc
        long_name = ""
    if contract is None:
        return None
    if not long_name:
        long_name = str(getattr(contract, "description", "") or getattr(contract, "long_name", "") or "")
    try:
        con_id = int(getattr(contract, "conId", 0) or (contract.get("con_id") if isinstance(contract, dict) else 0) or 0)
    except (TypeError, ValueError):
        con_id = 0
    if isinstance(contract, dict):
        symbol = str(contract.get("symbol") or "")
        sec_type = str(contract.get("sec_type") or contract.get("secType") or "")
        currency = str(contract.get("currency") or "")
        primary = str(contract.get("primary_exchange") or contract.get("primaryExchange") or "")
        if not long_name:
            long_name = str(contract.get("long_name") or contract.get("description") or "")
        if not con_id:
            try:
                con_id = int(contract.get("con_id") or contract.get("conId") or 0)
            except (TypeError, ValueError):
                con_id = 0
    else:
        symbol = str(getattr(contract, "symbol", "") or "")
        sec_type = str(getattr(contract, "secType", "") or "")
        currency = str(getattr(contract, "currency", "") or "")
        primary = str(getattr(contract, "primaryExchange", "") or "")
    if not symbol:
        return None
    return {
        "con_id": con_id,
        "symbol": symbol,
        "sec_type": sec_type or "STK",
        "currency": currency,
        "primary_exchange": primary,
        "long_name": long_name.strip(),
    }


class IbapiBookTapeMixin:
    def search_contracts(self, pattern: str, timeout: float = 3.0) -> dict:
        """IB Gateway 符号搜索（reqMatchingSymbols）。和 TWS 合约搜索同一条只读请求。"""
        text = " ".join(str(pattern or "").split())
        if not text:
            return {"rows": [], "error": ""}
        if len(text) > 40:
            text = text[:40]
        if not self.is_connected() or self._session is None:
            return {"rows": [], "error": "disconnected"}
        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._symbol_search[req] = box
        search_ok = False
        try:
            search_ok = bool(self._send("reqMatchingSymbols", req, text))
        finally:
            if not search_ok:
                with self._lock:
                    self._symbol_search.pop(req, None)
        if not search_ok:
            if self.is_connected():
                return {"rows": [], "error": "empty"}
            return {"rows": [], "error": "disconnected"}
        finished = box["event"].wait(timeout)
        with self._lock:
            done = self._symbol_search.pop(req, box)
        rows = list(done.get("rows") or [])
        if rows:
            return {"rows": rows, "error": ""}
        if not finished:
            return {"rows": [], "error": "timeout"}
        return {"rows": [], "error": str(done.get("error") or "empty")}

    def _on_symbol_samples(self, req_id: int, descriptions: Any) -> None:
        rows: list[dict[str, Any]] = []
        for desc in list(descriptions or []):
            row = _matching_symbol_row(desc)
            if row is not None:
                rows.append(row)
        with self._lock:
            box = self._symbol_search.get(int(req_id))
            if box is None:
                return
            box["rows"] = rows
            box["event"].set()

    def _symbol_search_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._symbol_search.get(int(req_id))
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error"] = "empty"
            box["event"].set()
            return True

    def set_watchlist_market_data(
        self, symbols: list[str], *, active: bool, contracts: list[dict[str, Any]] | None = None
    ) -> None:
        """关注页要盯的正股。只订 SMART。active 为假时取消仅属于关注页的线。不订 OVERNIGHT。"""
        self._watch_active = bool(active)
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper()
            if text and text not in cleaned:
                cleaned.append(text)
        self._watch_wanted = cleaned
        mapped: dict[str, dict[str, Any]] = {}
        if active:
            for item in contracts or []:
                if not isinstance(item, dict):
                    continue
                sym = str(item.get("symbol") or "").strip().upper()
                if not sym:
                    continue
                try:
                    con_id = int(item.get("con_id") or 0)
                except (TypeError, ValueError):
                    con_id = 0
                mapped[sym] = {"symbol": sym, "con_id": con_id, "sec_type": "STK"}
        self._watch_contracts = mapped
        self._sync_watchlist_market_data(time.monotonic())

    def _cleanup_unowned_quote_locked(self, symbol: str) -> None:
        from ibkr_engine.picks_market import _norm_set, _symbol_keys
        from ibkr_engine.stock_detail import normalize_symbol

        norm_sym = normalize_symbol(symbol) or str(symbol or "").strip().upper()
        if not norm_sym:
            return
        held = _norm_set([pos.symbol for pos in self._positions.values() if pos.symbol])
        strategy = _norm_set([spec.symbol for spec in self._subscribed_specs])
        active_reqs = _norm_set(list(self._req_symbols.values()))
        owned_syms = _norm_set(
            list(self._picks_owned)
            + list(self._index_owned)
            + list(self._watch_owned)
            + list(self._iv_extra)
        )
        book_sym = normalize_symbol(self._book_symbol) or ""
        if norm_sym in (held | strategy | active_reqs | owned_syms) or (book_sym and norm_sym == book_sym):
            return
        marks_meta = getattr(self, "_session_marks_meta", None)
        commit_gens = getattr(self, "_quote_commit_gen", None)
        for key in _symbol_keys(norm_sym):
            self._quotes.pop(key, None)
            self._session_marks.pop(key, None)
            if isinstance(marks_meta, dict):
                marks_meta.pop(key, None)
            if isinstance(commit_gens, dict):
                commit_gens.pop(key, None)

    def _sync_watchlist_market_data(self, now: float) -> None:
        from ibkr_engine.picks_market import _norm_set
        from ibkr_engine.watchlist_panel import plan_watch_market_data

        with self._mkt_sub_guard_lock():
            with self._lock:
                held = _norm_set([pos.symbol for pos in self._positions.values() if pos.symbol])
                strategy = _norm_set([spec.symbol for spec in self._subscribed_specs])
                already = _norm_set(list(self._req_symbols.values()))
                owned = _norm_set(list(self._watch_owned))
                picks_keep = _norm_set(list(self._picks_owned) + list(self._index_owned))
                active = self._watch_active
                wanted = list(self._watch_wanted)
                contracts_map = dict(self._watch_contracts)
            plan = plan_watch_market_data(
                active=active,
                wanted=wanted,
                already=already,
                owned=owned,
                keep=held | strategy | picks_keep,
            )
            self._apply_symbol_plan(plan, self._watch_owned, now, contracts=contracts_map)

    def set_desk_market_data(
        self,
        symbols: list[str],
        *,
        active: bool,
        indices: bool,
        book: str = "",
    ) -> None:
        """选股页可见行订 SMART。底栏三只 ETF 单独记。book 最多一只，只给逐笔。深度不再订。"""
        self._picks_active = bool(active)
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper().replace(" ", ".")
            if text and text not in cleaned:
                cleaned.append(text)
        self._picks_wanted = cleaned
        self._index_active = bool(indices)
        book_symbol = str(book or "").strip().upper().replace(" ", ".")
        now = time.monotonic()
        with self._book_guard_lock():
            if book_symbol != self._book_symbol:
                self._book_symbol = book_symbol
                self._cancel_book(now)
        self._sync_desk_market_data(now)

    def book_view(self, symbol: str = "") -> dict[str, Any]:
        want = str(symbol or self._book_symbol or "").strip().upper()
        with self._lock:
            flow_map = getattr(self, "_book_flow_stats", None) or {}
            target_sym = want or self._book_symbol
            raw_flow = flow_map.get(target_sym) if target_sym else None
            flow_copy = (
                {
                    "day": raw_flow["day"],
                    "buy_amt": round(float(raw_flow["buy_amt"]), 2),
                    "sell_amt": round(float(raw_flow["sell_amt"]), 2),
                    "neu_amt": round(float(raw_flow["neu_amt"]), 2),
                    "count": int(raw_flow["count"]),
                    "since": str(raw_flow.get("since") or ""),
                    "has_gap": bool(raw_flow.get("has_gap", False)),
                }
                if isinstance(raw_flow, dict) and int(raw_flow.get("count") or 0) > 0
                else None
            )
            if want and want != self._book_symbol:
                return {"available": False, "reason": "", "bids": [], "asks": [], "ticks": [], "pending": False, "flow": flow_copy}
            return {
                "symbol": self._book_symbol,
                "available": bool(self._book_available and (self._book_bids or self._book_asks or self._book_ticks)),
                "pending": bool(self._book_symbol) and not self._book_reason and not self._book_available,
                "reason": self._book_reason,
                "bids": list(self._book_bids),
                "asks": list(self._book_asks),
                "ticks": list(self._book_ticks),
                "flow": flow_copy,
            }

    def _effective_mkt_line_cap_locked(self, now: float | None = None) -> int:
        cap = self._mkt_line_cap
        if cap is None:
            return 95
        t = time.monotonic() if now is None else float(now)
        ts = getattr(self, "_mkt_line_cap_ts", None)
        if ts is not None and t - float(ts) >= 300.0:
            self._mkt_line_cap = None
            self._mkt_line_cap_ts = None
            return 95
        return max(0, min(95, int(cap)))

    def _page_line_budget(self, already: set[str]) -> int:
        """选股新开的线不超过 40，也不超过账户行情线数上限剩下的空位。

        上限只在 IB 回 101 之后才知道，并在 300s/重连/农场恢复后自动复位。深度摆盘不占这里。
        """
        from ibkr_engine.picks_market import PICKS_LINE_BUDGET, _norm_set

        room = PICKS_LINE_BUDGET
        cap = self._mkt_line_cap
        if cap is not None:
            eff_cap = self._effective_mkt_line_cap_locked()
            room = max(0, eff_cap - len(_norm_set(already)))
        return min(PICKS_LINE_BUDGET, room)

    def _release_page_market_line(self, req_id: int) -> bool:
        """101 拒绝的选股/关注/底栏线从占用里拿掉，按全引擎总占线记录上限避免误饿死期权池。"""
        with self._lock:
            symbol = self._req_symbols.get(int(req_id))
            if not symbol:
                return False
            owned_maps = (self._picks_owned, self._index_owned, self._watch_owned)
            hit = any(owned.get(symbol) == int(req_id) for owned in owned_maps)
            if not hit:
                return False
            self._req_symbols.pop(int(req_id), None)
            self._degraded_mkt_reqs.discard(int(req_id))
            self._clear_pending_for_req_locked(int(req_id))
            for owned in owned_maps:
                if owned.get(symbol) == int(req_id):
                    owned.pop(symbol, None)
            used_total = self._used_market_lines_locked()
            self._mkt_line_cap = max(0, min(95, int(used_total)))
            self._mkt_line_cap_ts = time.monotonic()
        return True

    def _sync_desk_market_data(self, now: float) -> None:
        from ibkr_engine.picks_market import _norm_set, plan_index_market_data, plan_picks_market_data

        with self._mkt_sub_guard_lock():
            with self._lock:
                held = _norm_set([pos.symbol for pos in self._positions.values() if pos.symbol])
                strategy = _norm_set([spec.symbol for spec in self._subscribed_specs])
                already = _norm_set(list(self._req_symbols.values()))
                picks_owned = _norm_set(list(self._picks_owned))
                index_owned = _norm_set(list(self._index_owned))
                watch_owned = _norm_set(list(self._watch_owned))
            keep = held | strategy | index_owned | watch_owned
            picks_plan = plan_picks_market_data(
                active=self._picks_active,
                wanted=self._picks_wanted,
                already=already,
                owned=picks_owned,
                keep=keep,
                budget=self._page_line_budget(already),
            )
            self._apply_symbol_plan(picks_plan, self._picks_owned, now)
            with self._lock:
                already = _norm_set(list(self._req_symbols.values()))
                picks_owned = _norm_set(list(self._picks_owned))
                index_owned = _norm_set(list(self._index_owned))
                watch_owned = _norm_set(list(self._watch_owned))
            index_keep = held | strategy | picks_owned | watch_owned
            index_plan = plan_index_market_data(
                active=self._index_active,
                already=already,
                owned=index_owned,
                keep=index_keep,
                budget=self._page_line_budget(already),
            )
            self._apply_symbol_plan(index_plan, self._index_owned, now)
        self._sync_book(now)

    def _other_holders_for_locked(self, symbol: str, owned: dict[str, int]) -> bool:
        from ibkr_engine.picks_market import _norm_set
        from ibkr_engine.stock_detail import normalize_symbol

        norm_sym = normalize_symbol(symbol) or str(symbol or "").strip().upper()
        if not norm_sym:
            return False
        holders = _norm_set(
            [pos.symbol for pos in self._positions.values() if pos.symbol]
            + [spec.symbol for spec in self._subscribed_specs]
        )
        for pool in (self._picks_owned, self._index_owned, self._watch_owned, self._iv_extra):
            if pool is not owned:
                holders |= _norm_set(list(pool))
        return norm_sym in holders

    def _apply_symbol_plan(
        self,
        plan: dict[str, Any],
        owned: dict[str, int],
        now: float,
        *,
        contracts: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        from ibkr_engine.picks_market import _norm_set
        from ibkr_engine.stock_detail import normalize_symbol

        with self._mkt_sub_guard_lock():
            for symbol in plan["cancel"]:
                with self._lock:
                    req_id = owned.get(symbol)
                    if req_id is None:
                        continue
                    if self._other_holders_for_locked(symbol, owned):
                        owned.pop(symbol, None)
                        continue
                if self._send("cancelMktData", req_id, now=now):
                    with self._lock:
                        if owned.get(symbol) == req_id:
                            owned.pop(symbol, None)
                        if self._req_symbols.get(req_id) == symbol:
                            self._req_symbols.pop(req_id, None)
                        self._degraded_mkt_reqs.discard(int(req_id))
                        self._clear_pending_for_req_locked(req_id)
                        self._mkt_resub_cooldown_until[symbol] = now + 2.0
                        self._cleanup_unowned_quote_locked(symbol)
            with self._lock:
                for symbol in plan["release"]:
                    owned.pop(symbol, None)
            if not self.is_connected() or self._session is None:
                return
            try:
                from ibapi.contract import Contract
            except ImportError:
                return
            for symbol in plan["subscribe"]:
                if (not self._delayed_switched) and now < self._unsubscribed_354_until.get(symbol, 0.0):
                    continue
                if now < self._mkt_resub_cooldown_until.get(symbol, 0.0):
                    continue
                norm_sym = normalize_symbol(symbol) or symbol
                with self._lock:
                    if symbol in owned or norm_sym in _norm_set(list(self._req_symbols.values())):
                        continue
                    req_id = self._next_req()
                    self._req_symbols[req_id] = symbol
                    owned[symbol] = req_id
                    if self._is_us_mkt_degraded_locked():
                        self._degraded_mkt_reqs.add(int(req_id))
                contract = Contract()
                contract.symbol = ib_symbol(symbol)
                contract.secType = plan["sec_type"]
                contract.exchange = plan["exchange"]
                contract.currency = "USD"
                if contracts:
                    meta = contracts.get(symbol) or contracts.get(ib_symbol(symbol)) or {}
                    try:
                        con_id = int(meta.get("con_id") or 0)
                    except (TypeError, ValueError):
                        con_id = 0
                    if con_id > 0:
                        contract.conId = con_id
                generic_ticks = (
                    UNDERLYING_IV_GENERIC_TICKS
                    if plan["sec_type"] == "STK" and plan["exchange"] == "SMART"
                    else ""
                )
                mkt_sent = False
                try:
                    mkt_sent = bool(self._send("reqMktData", req_id, contract, generic_ticks, False, False, [], now=now))
                finally:
                    if not mkt_sent:
                        with self._lock:
                            if self._req_symbols.get(req_id) == symbol:
                                self._req_symbols.pop(req_id, None)
                            if owned.get(symbol) == req_id:
                                owned.pop(symbol, None)
                            self._degraded_mkt_reqs.discard(int(req_id))
                            self._clear_pending_for_req_locked(req_id)

    def _book_guard_lock(self) -> threading.RLock:
        lock = getattr(self, "_book_op_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._book_op_lock = lock
        return lock

    def _reap_zombie_tape(self, req_id: int, now: float | None = None) -> None:
        """迟到/作废的逐笔流若在 HMDS->CCP 切换后继续推送，按单 req_id 节流补发 cancelTickByTickData。"""
        rid = int(req_id)
        if rid <= 0 or not self.is_connected() or self._session is None:
            return
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            if rid == self._book_tape_req:
                return
            zombies = getattr(self, "_book_zombie_cancels", None)
            if zombies is None:
                zombies = {}
                self._book_zombie_cancels = zombies
            last_sent = float(zombies.get(rid, 0.0) or 0.0)
            if last_sent > 0.0 and t - last_sent < 1.0:
                return
            zombies[rid] = t
            if len(zombies) > 128:
                cutoff = t - 120.0
                self._book_zombie_cancels = {k: v for k, v in zombies.items() if v == 0.0 or v >= cutoff}
        self._send("cancelTickByTickData", rid, now=t)

    def _sync_book(self, now: float) -> None:
        """逐笔只订 book 里的那一只。深度摆盘已关闭，这里不发 reqMktDepth。

        旧订阅如果还在，先按 isSmartDepth=True 取消一次。IB 同时最多 3 条深度，
        取消和订阅的标志不一致时名额不会放开，换股再订就会 309。310 是「找不到这条订阅」。
        """
        with self._book_guard_lock():
            symbol = self._book_symbol
            if not symbol or not self.is_connected() or self._session is None:
                self._cancel_book(now)
                return
            self._cancel_depth(now)
            if self._book_tape_req is not None:
                return
            if now < self._book_backoff_until.get(symbol, 0.0):
                return
            if now < self._book_req_cooldown_until.get(symbol, 0.0):
                return
            try:
                from ibapi.contract import Contract
            except ImportError:
                self._book_reason = "行情库不可用"
                return
            contract = Contract()
            contract.symbol = ib_symbol(symbol)
            contract.secType = "STK"
            contract.exchange = "SMART"
            contract.currency = "USD"
            tape_id = self._next_req()
            # ADR-0011: 统一使用 num_ticks=0 纯实时逐笔流，彻底绕开 IB Gateway jhmds.tickbytick 与 EMsgPacer 的 AB-BA 死锁路径。
            use_hist = False
            num_ticks = 0
            with self._lock:
                self._book_tape_gen += 1
                gen = self._book_tape_gen
                self._book_tape_req = tape_id
                self._book_tape_reqs[tape_id] = (gen, symbol, use_hist)
                self._degraded_book_tape_req = int(tape_id) if self._is_us_mkt_degraded_locked() else None
                if len(self._book_tape_reqs) > 64:
                    for old_id in list(self._book_tape_reqs.keys())[:-64]:
                        if old_id != tape_id:
                            self._book_tape_reqs.pop(old_id, None)
            tape_ok = False
            try:
                tape_ok = bool(self._send("reqTickByTickData", tape_id, contract, "AllLast", num_ticks, False, now=now))
            finally:
                if not tape_ok:
                    with self._lock:
                        if self._book_tape_req == tape_id:
                            self._book_tape_req = None
                        if self._degraded_book_tape_req == int(tape_id):
                            self._degraded_book_tape_req = None
                        self._book_tape_reqs.pop(tape_id, None)
            if not tape_ok:
                self._book_available = False
                self._book_reason = "逐笔请求未发出"
                return
            self._book_req_cooldown_until[symbol] = now + 15.0

    def _request_depth(self, contract: Any, now: float) -> bool:
        """深度默认不走这里。选股同步不会调用。

        同一时间最多一只。上一只还占着名额，或者 cancel 还没被 310 确认，直接拒绝。
        """
        if self._book_depth_req is not None or self._book_depth_cancel_pending is not None:
            return False
        if not self.is_connected() or self._session is None:
            return False
        depth_id = self._next_req()
        if not self._send("reqMktDepth", depth_id, contract, 5, True, [], now=now):
            return False
        self._book_depth_req = depth_id
        return True

    def _cancel_depth(self, now: float) -> None:
        """按订阅时的 isSmartDepth=True 取消。标志写成 False 时 IB 回 310，名额仍占着。

        只发一次。请求号留到 310，避免换股时把「已经发出取消」当成「名额已经空出来」。
        """
        req_id = self._book_depth_req
        if req_id is None:
            return
        if self._book_depth_cancel_pending != req_id:
            if self._send("cancelMktDepth", req_id, True, now=now):
                self._book_depth_cancel_pending = req_id
        self._book_bids = []
        self._book_asks = []

    def _confirm_depth_gone(self, req_id: int) -> None:
        if self._book_depth_req == req_id:
            self._book_depth_req = None
        if self._book_depth_cancel_pending == req_id:
            self._book_depth_cancel_pending = None
        self._book_bids = []
        self._book_asks = []

    def _cancel_book(self, now: float) -> None:
        with self._book_guard_lock():
            self._cancel_depth(now)
            with self._lock:
                req_id = self._book_tape_req
                prev_sym = self._book_tape_reqs.get(int(req_id))[1] if (req_id is not None and int(req_id) in self._book_tape_reqs) else ""
                if prev_sym:
                    flow_map = getattr(self, "_book_flow_stats", None)
                    if isinstance(flow_map, dict) and prev_sym in flow_map and int(flow_map[prev_sym].get("count") or 0) > 0:
                        flow_map[prev_sym]["paused"] = True
                self._book_tape_gen += 1
                self._book_tape_req = None
                if req_id is not None and self._degraded_book_tape_req == int(req_id):
                    self._degraded_book_tape_req = None
                self._book_ticks = []
                self._book_available = False
                if not self._book_symbol:
                    self._book_reason = ""
                if req_id is not None:
                    zombies = getattr(self, "_book_zombie_cancels", None)
                    if zombies is None:
                        zombies = {}
                        self._book_zombie_cancels = zombies
                    zombies[int(req_id)] = 0.0
            if req_id is not None:
                prev_meta = self._book_tape_reqs.get(int(req_id))
                if prev_meta and prev_meta[1]:
                    self._book_req_cooldown_until[prev_meta[1]] = max(
                        float(self._book_req_cooldown_until.get(prev_meta[1], 0.0) or 0.0),
                        now + 15.0,
                    )
                self._send("cancelTickByTickData", req_id, now=now)

    def _on_depth(self, req_id: int, position: int, operation: int, side: int, price: float, size: float) -> None:
        if req_id != self._book_depth_req or price <= 0:
            return
        book = self._book_bids if side == 1 else self._book_asks
        if operation == 2:
            if 0 <= position < len(book):
                book.pop(position)
        elif operation == 0:
            book.insert(position, {"price": price, "size": size})
        else:
            while len(book) <= position:
                book.append({"price": 0.0, "size": 0.0})
            book[position] = {"price": price, "size": size}
        del book[10:]
        self._book_available = True
        self._book_reason = ""

    @staticmethod
    def _tape_ts_sec(when: Any) -> int:
        from ibkr_engine.ib_time import parse_unix_ts_sec

        if isinstance(when, datetime):
            return parse_unix_ts_sec(when.timestamp())
        return parse_unix_ts_sec(when)

    def _accumulate_tape_flow_locked(self, symbol: str, item: dict[str, Any]) -> None:
        if not symbol or not item.get("regular", False):
            return
        px = float(item.get("px") or 0.0)
        q = float(item.get("q") or 0.0)
        day = str(item.get("day") or "")
        if px <= 0.0 or q <= 0.0 or not day:
            return
        flow_map = getattr(self, "_book_flow_stats", None)
        if flow_map is None:
            flow_map = {}
            self._book_flow_stats = flow_map
        rec = flow_map.get(symbol)
        if rec is None or rec.get("day") != day:
            if len(flow_map) >= 64 and symbol not in flow_map:
                oldest = next(iter(flow_map))
                flow_map.pop(oldest, None)
            rec = {
                "day": day,
                "buy_amt": 0.0,
                "sell_amt": 0.0,
                "neu_amt": 0.0,
                "count": 0,
                "since": str(item.get("t") or ""),
                "last_ts": 0,
                "has_gap": False,
                "paused": False,
            }
            flow_map[symbol] = rec
        elif rec.get("paused"):
            rec["has_gap"] = True
            rec["paused"] = False
        clock = str(item.get("t") or "")
        if clock and (not rec["since"] or clock < rec["since"]):
            rec["since"] = clock
        ts_sec = int(item.get("ts") or 0)
        if ts_sec > int(rec.get("last_ts") or 0):
            rec["last_ts"] = ts_sec
        amt = px * q
        d = str(item.get("dir") or "N").upper()
        if d == "B":
            rec["buy_amt"] += amt
        elif d == "S":
            rec["sell_amt"] += amt
        else:
            rec["neu_amt"] += amt
        rec["count"] += 1

    def _tape_realtime_and_bbo_locked(self, symbol: str) -> tuple[bool, float, float, bool]:
        quote = self._quotes.get(symbol)
        if quote is not None:
            md_type = int(getattr(quote, "market_data_type", 0) or self._mkt_data_type)
            realtime = (not bool(getattr(quote, "delayed", False))) and (md_type == MKT_DATA_LIVE)
            if not realtime:
                return False, 0.0, 0.0, False
            bbo_map = getattr(self, "_bbo_ts", None)
            bbo_ts = bbo_map.get(symbol) if isinstance(bbo_map, dict) else None
            ts = bbo_ts if isinstance(bbo_ts, datetime) else getattr(quote, "ts", None)
            fresh = False
            if isinstance(ts, datetime):
                moment = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
                fresh = abs((datetime.now(timezone.utc) - moment).total_seconds()) < 15.0
            return True, float(getattr(quote, "bid", 0.0) or 0.0), float(getattr(quote, "ask", 0.0) or 0.0), fresh
        return int(self._mkt_data_type) == MKT_DATA_LIVE, 0.0, 0.0, False

    def _on_tape_hist(self, req_id: int, ticks: list[Any], done: bool) -> None:
        from ibkr_engine.picks_market import classify_tape_direction, tape_day_and_clock

        reap_stale = False
        with self._lock:
            meta = self._book_tape_reqs.get(int(req_id))
            if not meta:
                reap_stale = int(req_id) != self._book_tape_req
            else:
                gen, sym, _use_hist = meta
                if gen != self._book_tape_gen or sym != self._book_symbol or int(req_id) != self._book_tape_req:
                    reap_stale = True
            if reap_stale:
                pass
            else:
                realtime, _bid, _ask, _fresh = self._tape_realtime_and_bbo_locked(sym)
                hist_bag = self._book_hist_keys.setdefault((gen, sym), {})
                max_ts = self._book_hist_max_ts.get((gen, sym), 0)
                parsed: list[dict[str, Any]] = []
                for raw in ticks or []:
                    price = float(getattr(raw, "price", 0.0) or 0.0)
                    if price <= 0:
                        continue
                    size = ib_size(getattr(raw, "size", 0))
                    ex = str(getattr(raw, "exchange", "") or "")
                    when = getattr(raw, "time", 0)
                    attrib = getattr(raw, "tickAttribLast", None)
                    special = str(getattr(raw, "specialConditions", "") or "")
                    unreported = bool(getattr(attrib, "unreported", False))
                    past_limit = bool(getattr(attrib, "pastLimit", False))
                    regular = (not unreported) and (not past_limit)
                    ts_sec = self._tape_ts_sec(when)
                    if str(when or "").strip() and ts_sec <= 0:
                        continue
                    day, text = tape_day_and_clock(when)
                    parsed.append(
                        {
                            "day": day,
                            "t": text,
                            "ts": ts_sec,
                            "px": price,
                            "q": size,
                            "ex": ex,
                            "regular": regular,
                            "unreported": unreported,
                            "past_limit": past_limit,
                            "cond": special,
                        }
                    )
                    key = (ts_sec, round(price, 4), round(size, 4), ex)
                    hist_bag[key] = hist_bag.get(key, 0) + 1
                    if ts_sec > max_ts:
                        max_ts = ts_sec
                self._book_hist_max_ts[(gen, sym)] = max_ts
                prev_by_day: dict[str, tuple[float, str]] = {}
                for item in parsed:
                    if item["regular"]:
                        prev_px, prev_dir = prev_by_day.get(item["day"], (None, "N"))
                        d = classify_tape_direction(
                            item["px"],
                            allow_quote=False,
                            realtime=realtime,
                            prev_price=prev_px,
                            prev_dir=prev_dir,
                        )
                        prev_by_day[item["day"]] = (item["px"], d)
                    else:
                        d = "N"
                    item["dir"] = d
                flow_map = getattr(self, "_book_flow_stats", None)
                prev_rec = flow_map.get(sym) if isinstance(flow_map, dict) else None
                prev_day = str(prev_rec.get("day") or "") if isinstance(prev_rec, dict) else ""
                prev_last_ts = int(prev_rec.get("last_ts") or 0) if isinstance(prev_rec, dict) and int(prev_rec.get("count") or 0) > 0 else 0
                for item in parsed:
                    self._book_ticks.insert(0, item)
                    if prev_last_ts > 0 and str(item.get("day") or "") == prev_day and int(item.get("ts") or 0) <= prev_last_ts:
                        continue
                    self._accumulate_tape_flow_locked(sym, item)
                del self._book_ticks[60:]
                if self._book_ticks:
                    self._book_available = True
                    self._book_reason = ""
                elif done:
                    self._book_reason = ""
        if reap_stale:
            self._reap_zombie_tape(int(req_id))
            return
        self._notify_market_dirty()

    @staticmethod
    def _should_tape_update_quote(exchange: str, special: str, price: float, prev_q: Any) -> bool:
        """过滤场外 TRF（FINRA/ADF）迟到或盘外 Form-T 偏离 NBBO 的异价大宗打印，避免污染主价与时段价。"""
        ex = str(exchange or "").strip().upper()
        if not (ex.startswith("FINRA") or ex == "ADF"):
            return True
        conds = set(str(special or "").strip().upper())
        if conds & {"Z", "U", "W", "B", "4", "M", "Q"}:
            return False
        if "T" in conds and prev_q is not None:
            bid = float(getattr(prev_q, "bid", 0.0) or 0.0)
            ask = float(getattr(prev_q, "ask", 0.0) or 0.0)
            if 0.0 < bid <= ask:
                if price < bid - 1e-6 or price > ask + 1e-6:
                    return False
                return True
            prev_last = float(getattr(prev_q, "last", 0.0) or 0.0)
            if prev_last > 0.0 and abs(price - prev_last) / prev_last > 0.003:
                return False
        return True

    def _on_tape(
        self,
        req_id: int,
        price: float,
        size: float,
        exchange: str,
        when: Any,
        *,
        attrib: Any = None,
        special: str = "",
    ) -> None:
        if price <= 0:
            return
        from ibkr_engine.picks_market import classify_tape_direction, tape_day_and_clock

        ts_sec = self._tape_ts_sec(when)
        if str(when or "").strip() and ts_sec <= 0:
            return
        day, text = tape_day_and_clock(when)
        unreported = bool(getattr(attrib, "unreported", False))
        past_limit = bool(getattr(attrib, "pastLimit", False))
        regular = (not unreported) and (not past_limit)

        reap_stale = False
        with self._lock:
            meta = self._book_tape_reqs.get(int(req_id))
            if meta:
                gen, sym, _ = meta
                if gen != self._book_tape_gen or sym != self._book_symbol or req_id != self._book_tape_req:
                    reap_stale = True
                elif self._degraded_book_tape_req == int(req_id):
                    self._degraded_book_tape_req = None
            elif req_id != self._book_tape_req:
                reap_stale = True
            else:
                gen = self._book_tape_gen
                sym = self._book_symbol

            if not reap_stale:
                # 仅跳过回补边界内（ts <= hist_max_ts）与 historicalTicksLast 重叠的同指纹首包，不误删实时连续同秒同价成交。
                hist_max = self._book_hist_max_ts.get((gen, sym), 0)
                if hist_max > 0 and ts_sec <= hist_max:
                    bag = self._book_hist_keys.get((gen, sym))
                    key = (ts_sec, round(price, 4), round(size, 4), exchange)
                    if bag and bag.get(key, 0) > 0:
                        bag[key] -= 1
                        return

                realtime, bid, ask, fresh = self._tape_realtime_and_bbo_locked(sym)
                prev_px = None
                prev_dir = "N"
                if regular:
                    for row in self._book_ticks:
                        if row.get("regular", True) and (not day or not row.get("day") or row.get("day") == day):
                            prev_px = float(row.get("px") or 0) or None
                            prev_dir = str(row.get("dir") or "N")
                            break
                direction = (
                    classify_tape_direction(
                        price,
                        bid=bid,
                        ask=ask,
                        allow_quote=fresh,
                        realtime=realtime,
                        prev_price=prev_px,
                        prev_dir=prev_dir,
                    )
                    if regular
                    else "N"
                )
                tick_item = {
                    "day": day,
                    "t": text,
                    "ts": ts_sec,
                    "px": price,
                    "q": size,
                    "ex": exchange,
                    "dir": direction,
                    "regular": regular,
                    "unreported": unreported,
                    "past_limit": past_limit,
                    "cond": special,
                }
                self._book_ticks.insert(0, tick_item)
                self._accumulate_tape_flow_locked(sym, tick_item)
                del self._book_ticks[60:]
                self._book_available = True
                self._book_reason = ""
                if regular and sym:
                    prev_q = self._quotes.get(sym)
                    if (prev_q is None or not prev_q.delayed) and self._should_tape_update_quote(
                        exchange, special, price, prev_q
                    ):
                        md_override = None
                        delayed_override = None
                        no_price_placeholder = prev_q is None or (
                            prev_q.last <= 0 and prev_q.bid <= 0 and prev_q.ask <= 0
                        )
                        if no_price_placeholder:
                            sym_md = 0
                            md_map = getattr(self, "_md_by_req", {})
                            for rid, s in getattr(self, "_req_symbols", {}).items():
                                if s == sym and rid in md_map:
                                    sym_md = int(md_map[rid] or 0)
                                    break
                            eff_md = sym_md if sym_md > 0 else MKT_DATA_LIVE
                            md_override = eff_md
                            delayed_override = eff_md in (3, 4)
                        if self._commit_trade_locked(
                            sym,
                            float(price),
                            trade_ts=int(ts_sec or 0),
                            source="tape",
                            md_type=md_override,
                            delayed=delayed_override,
                            update_hl=True,
                        ):
                            self._revalue_positions_locked()
        if reap_stale:
            self._reap_zombie_tape(int(req_id))
            return
        self._notify_market_dirty()

    def _note_book_error(
        self, req_id: int | None, code: int, message: str, *, now: float | None = None
    ) -> bool:
        if req_id is None:
            return False
        try:
            number = int(code)
        except (TypeError, ValueError):
            number = 0
        if req_id == self._book_depth_req or req_id == self._book_depth_cancel_pending:
            # 310：这条深度订阅 IB 已经没有了，名额可以视为放开。309：这次请求被拒绝，并没有占住名额。
            if number == 310:
                self._confirm_depth_gone(int(req_id))
                return True
            if number == 309 and req_id == self._book_depth_req and self._book_depth_cancel_pending != req_id:
                self._book_depth_req = None
                self._book_bids = []
                self._book_asks = []
                return True
            return True
        meta = self._book_tape_reqs.get(int(req_id))
        if req_id != self._book_tape_req and not meta:
            return False
        sym = meta[1] if meta else self._book_symbol
        used_hist = meta[2] if meta else False
        if meta and (meta[0] != self._book_tape_gen or sym != self._book_symbol):
            return True
        if number == 321:
            self._book_no_hist_symbols.add(sym)
            self._book_tape_req = None
            self._book_available = False
            self._book_reason = message or "逐笔请求被拒绝"
            if sym:
                t = time.monotonic() if now is None else float(now)
                self._book_backoff_until[sym] = t + 300.0
            return True
        from ibkr_engine.picks_market import book_error_hides

        self._book_available = False
        self._book_reason = message or "逐笔不可用"
        hides = book_error_hides(code, message)
        if hides:
            self._book_reason = message or "没有逐笔权限"
        terminal = hides or number in {200, 354, 10089, 10090, 10187, 10189, 10190, 10197}
        if terminal:
            self._book_tape_req = None
            if sym:
                t = time.monotonic() if now is None else float(now)
                cooldown = 60.0 if number == 10197 else 300.0
                self._book_backoff_until[sym] = t + cooldown
        return True

    @staticmethod
    def _extract_farm_name(message: Any) -> str:
        import re as _re

        text = str(message or "").strip()
        for sep in (":", "："):
            if sep in text:
                tail = text.rsplit(sep, 1)[-1].strip().lower()
                if tail:
                    return tail.split()[0].rstrip(".")
        m = _re.search(r"\bupon\s+demand\.([a-z0-9_.-]+)", text, _re.IGNORECASE)
        if m:
            return m.group(1).lower().rstrip(".")
        return ""

    def _is_us_mkt_degraded_locked(self) -> bool:
        return bool(self._degraded) or any(
            f == "_unnamed" or f.startswith("usfarm") for f in self._mkt_farms_down
        )

    def _has_relevant_mkt_farm_down_locked(self) -> bool:
        specs = getattr(self, "_subscribed_specs", ())
        has_hk = any(
            str(getattr(s, "exchange", "") or "").upper() in {"SEHK", "HKFE"}
            or str(getattr(s, "currency", "") or "").upper() == "HKD"
            for s in specs
        )
        has_eu = any(
            str(getattr(s, "exchange", "") or "").upper() in {"LSE", "SBF", "IBIS", "AEB", "SWX", "EBS"}
            or str(getattr(s, "currency", "") or "").upper() in {"EUR", "GBP", "CHF"}
            for s in specs
        )
        for f in self._mkt_farms_down:
            if f.startswith("hfarm") and not has_hk:
                continue
            if f.startswith("eufarm") and not has_eu:
                continue
            return True
        return False

    def _note_farm_broken_locked(self, code: int, message: Any, now: float) -> None:
        if int(code) == 2103:
            self._mkt_farms_down.add(self._extract_farm_name(message) or "_unnamed")
            self._us_mkt_degraded = self._is_us_mkt_degraded_locked()
            if self._has_relevant_mkt_farm_down_locked():
                self._farm_down_since.setdefault(2103, now)
        else:
            self._farm_down_since.setdefault(int(code), now)

    def _clear_farm_down_locked(self, code: int, message: Any, *, broken_override: int | None = None) -> None:
        broken_code = broken_override if broken_override is not None else int(code) - 1
        if broken_code == 2103:
            fname = self._extract_farm_name(message)
            if fname:
                self._mkt_farms_down.discard(fname)
                if fname.startswith("usfarm") or self._mkt_farms_down == {"_unnamed"}:
                    self._mkt_farms_down.discard("_unnamed")
            else:
                self._mkt_farms_down.clear()
            if not self._has_relevant_mkt_farm_down_locked():
                self._farm_down_since.pop(2103, None)
                self.monitor.clear_alarm("farm-down-2103")
            self._us_mkt_degraded = self._is_us_mkt_degraded_locked()
        else:
            self._farm_down_since.pop(broken_code, None)
            self.monitor.clear_alarm(f"farm-down-{broken_code}")

    def _detail_send(self, method: str, *args: Any, now: float | None = None) -> bool:
        if method == "reqMktData" and args:
            rid = int(args[0])
            if getattr(self, "_us_mkt_degraded", False):
                with self._detail_deg_lock:
                    self._degraded_detail_reqs.add(rid)
            ok = bool(self._send(method, *args, now=now))
            if not ok:
                with self._detail_deg_lock:
                    self._degraded_detail_reqs.discard(rid)
            return ok
        if method == "cancelMktData" and args:
            with self._detail_deg_lock:
                self._degraded_detail_reqs.discard(int(args[0]))
        return bool(self._send(method, *args, now=now))

    def _recover_degraded_streams(self, now: float) -> None:
        if not self.is_connected() or self._session is None:
            return
        with self._detail_deg_lock:
            has_det_work = bool(self._degraded_detail_reqs)
        with self._lock:
            if self._is_us_mkt_degraded_locked():
                return
            has_work = bool(
                self._degraded_mkt_reqs
                or has_det_work
                or self._degraded_book_tape_req is not None
            )
        if not has_work:
            return

        need_core_resub = False
        cancelled_mkt = False
        with self._mkt_sub_guard_lock():
            with self._lock:
                if self._is_us_mkt_degraded_locked():
                    return
                cand_mkt = sorted(self._degraded_mkt_reqs)
            for rid in cand_mkt:
                with self._lock:
                    if rid not in self._degraded_mkt_reqs:
                        continue
                    sym = self._req_symbols.get(rid)
                    if not sym:
                        self._degraded_mkt_reqs.discard(rid)
                        continue
                if not self._send("cancelMktData", rid, now=now):
                    continue
                with self._lock:
                    self._degraded_mkt_reqs.discard(rid)
                    if self._req_symbols.get(rid) == sym:
                        self._req_symbols.pop(rid, None)
                    self._clear_pending_for_req_locked(rid)
                    for pool in (self._picks_owned, self._watch_owned, self._index_owned, self._iv_extra):
                        if pool.get(sym) == rid:
                            pool.pop(sym, None)
                    self._mkt_resub_cooldown_until.pop(sym, None)
                    if any(s.symbol == sym for s in self._subscribed_specs):
                        need_core_resub = True
                cancelled_mkt = True

        detail_cancelled = False
        if not getattr(self, "_us_mkt_degraded", False):
            with self._detail_deg_lock:
                cand_det = sorted(self._degraded_detail_reqs)
        else:
            cand_det = []
        for rid in cand_det:
            with self.detail._lock:
                entry = self.detail._by_req.get(rid)
                st = self.detail._syms.get(entry[0]) if (entry and entry[1] == "stream") else None
                active_det = st is not None and st.stream_req == rid
            if not active_det:
                with self._detail_deg_lock:
                    self._degraded_detail_reqs.discard(rid)
                continue
            if not self._send("cancelMktData", rid, now=now):
                continue
            with self._detail_deg_lock:
                self._degraded_detail_reqs.discard(rid)
            with self.detail._lock:
                entry2 = self.detail._by_req.get(rid)
                st2 = self.detail._syms.get(entry2[0]) if (entry2 and entry2[1] == "stream") else None
                if st2 is not None and st2.stream_req == rid:
                    self.detail._by_req.pop(rid, None)
                    st2.stream_req = None
                    st2.stream_retry_at = 0.0
                    detail_cancelled = True

        tape_cancelled = False
        with self._book_guard_lock():
            with self._lock:
                orphan_tape = None if self._is_us_mkt_degraded_locked() else self._degraded_book_tape_req
                cur_tape = self._book_tape_req
                if orphan_tape is not None and cur_tape != orphan_tape:
                    self._degraded_book_tape_req = None
                    orphan_tape = None
            if orphan_tape is not None:
                if self._send("cancelTickByTickData", orphan_tape, now=now):
                    with self._lock:
                        if self._degraded_book_tape_req == orphan_tape:
                            self._degraded_book_tape_req = None
                        if self._book_tape_req == orphan_tape:
                            self._book_tape_gen += 1
                            self._book_tape_req = None
                            self._book_ticks = []
                            self._book_available = False
                            zombies = getattr(self, "_book_zombie_cancels", None)
                            if zombies is None:
                                zombies = {}
                                self._book_zombie_cancels = zombies
                            zombies[int(orphan_tape)] = 0.0
                            tape_cancelled = True

        if need_core_resub and self._subscribed_specs:
            self.subscribe(list(self._subscribed_specs), now=now)
        if cancelled_mkt:
            self._sync_underlying_market_data(now)
            if self._watch_active:
                self._sync_watchlist_market_data(now)
        if cancelled_mkt or tape_cancelled:
            if self._picks_active or self._index_active or self._book_symbol:
                self._sync_desk_market_data(now)
        if detail_cancelled:
            self._pump_detail(now)
