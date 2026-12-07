"""IbapiBroker 期权链参数、合约解析与双行情池 Mixin（只读，不含报单边界）。"""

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


def _contract_option_fields(contract: Any) -> dict[str, Any]:
    raw_mult = getattr(contract, "multiplier", None) or ""
    try:
        mult = float(raw_mult) if raw_mult not in ("", None) else 0.0
    except (TypeError, ValueError):
        mult = 0.0
    sec = getattr(contract, "secType", "STK") or "STK"
    if mult <= 0:
        mult = 100.0 if sec == "OPT" else 1.0
    expiry = str(getattr(contract, "lastTradeDateOrContractMonth", "") or "")
    if len(expiry) >= 8 and expiry.isdigit():
        expiry = f"{expiry[:4]}-{expiry[4:6]}-{expiry[6:8]}"
    right = str(getattr(contract, "right", "") or "").upper()
    if right in {"C", "CALL"}:
        right = "CALL"
    elif right in {"P", "PUT"}:
        right = "PUT"
    return {
        "expiry": expiry,
        "strike": float(getattr(contract, "strike", 0) or 0),
        "right": right,
        "multiplier": mult,
        "local_symbol": str(getattr(contract, "localSymbol", "") or ""),
        "sec_type": sec,
    }


class IbapiOptionsPoolMixin:
    # ---- 单腿期权链骨架、合约、市场规则与受控 32 路行情池 ----
    def _on_opt_param(
        self,
        req_id: int,
        exchange: str,
        underlying_con_id: int,
        trading_class: str,
        multiplier: str,
        expirations: list[str],
        strikes: list[float],
    ) -> None:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is None:
                return
            box["rows"].append(
                {
                    "exchange": exchange.upper(),
                    "underlying_con_id": underlying_con_id,
                    "trading_class": trading_class,
                    "multiplier": multiplier,
                    "expirations": [str(x) for x in expirations],
                    "strikes": [float(x) for x in strikes],
                }
            )

    def _on_opt_param_end(self, req_id: int) -> None:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is not None:
                box["event"].set()

    def _opt_param_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error"] = str(message or f"error {code}")
            box["event"].set()
            return True

    def option_chain_params(self, symbol: str, underlying_con_id: int = 0, timeout: float = 6.0) -> dict:
        sym = ib_symbol(symbol)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_params_cache.get(sym)
            if cached and now - cached[0] < 600.0:
                return dict(cached[1])
        if not self.is_connected() or self._session is None:
            return {"symbol": sym, "expirations": [], "strikes": [], "error": "disconnected"}
        con_id = int(underlying_con_id or 0)
        if not con_id:
            looked = self.contract_choices(sym, timeout=min(timeout, 5.0))
            rows = [r for r in (looked.get("rows") or []) if int(r.get("con_id") or 0) > 0]
            if rows:
                con_id = int(rows[0]["con_id"])
        if not con_id:
            return {"symbol": sym, "expirations": [], "strikes": [], "error": f"查不到 {sym} 正股合约"}
        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._opt_params_pending[req] = box
        if not self._send("reqSecDefOptParams", req, sym, "", "STK", con_id):
            with self._lock:
                self._opt_params_pending.pop(req, None)
            return {"symbol": sym, "expirations": [], "strikes": [], "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._opt_params_pending.pop(req, box)
        raw_rows = list(done.get("rows") or [])
        std_rows = [r for r in raw_rows if str(r.get("multiplier") or "100") == "100"]
        candidates = std_rows or raw_rows
        smart_rows = [r for r in candidates if r.get("exchange") == "SMART"]
        base_rows = smart_rows or candidates
        exact_rows = [r for r in base_rows if r.get("trading_class") == sym]
        picked = exact_rows or base_rows
        if not picked:
            return {
                "symbol": sym,
                "underlying_con_id": con_id,
                "expirations": [],
                "strikes": [],
                "error": str(done.get("error") or "empty"),
            }
        exps: set[str] = set()
        strikes: set[float] = set()
        trading_class = sym
        for item in picked:
            if item.get("trading_class") == sym:
                trading_class = sym
            elif trading_class == sym and item.get("trading_class"):
                trading_class = str(item["trading_class"])
            exps.update(item.get("expirations") or [])
            strikes.update(item.get("strikes") or [])
        result = {
            "symbol": sym,
            "underlying_con_id": con_id,
            "trading_class": trading_class,
            "multiplier": 100,
            "expirations": sorted(exps),
            "strikes": sorted(strikes),
            "error": "",
        }
        with self._lock:
            self._opt_params_cache[sym] = (time.monotonic(), dict(result))
        return result

    def resolve_option_contract(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        exchange: str = "SMART",
        timeout: float = 6.0,
        con_id: int = 0,
    ) -> dict:
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        r = str(right or "").strip().upper()[:1]
        st = round(float(strike), 4)
        want_cid = int(con_id or 0)
        key = (sym, exp, st, r, want_cid)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_contract_cache.get(key)
            if cached and now - cached[0] < 3600.0:
                return {"ok": True, "contract": dict(cached[1]), "error": ""}
        if not self.is_connected() or self._session is None:
            return {"ok": False, "error": "disconnected"}
        from ibapi.contract import Contract

        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._chat_contracts[req] = box
        contract = Contract()
        contract.symbol = sym
        contract.secType = "OPT"
        contract.lastTradeDateOrContractMonth = exp
        contract.strike = float(strike)
        contract.right = r
        contract.exchange = exchange or "SMART"
        contract.currency = "USD"
        if want_cid > 0:
            contract.conId = want_cid
        else:
            contract.multiplier = "100"
        if not self._send("reqContractDetails", req, contract):
            with self._lock:
                self._chat_contracts.pop(req, None)
            return {"ok": False, "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._chat_contracts.pop(req, box)
        rows = [item for item in (done.get("rows") or []) if int(item.get("con_id") or 0) > 0]
        if not rows:
            return {"ok": False, "error": f"查不到 {sym} {exp} {strike:g}{r} 期权合约"}
        picked = None
        if want_cid > 0:
            by_cid = [row for row in rows if int(row.get("con_id") or 0) == want_cid]
            if not by_cid:
                return {
                    "ok": False,
                    "error": f"指定的期权合约 conId={want_cid} 与 {sym} {exp} {strike:g}{r} 不匹配",
                }
            picked = by_cid[0]
        else:
            distinct_cids = {int(row["con_id"]) for row in rows}
            if len(distinct_cids) == 1:
                picked = rows[0]
            else:
                exact = [
                    row
                    for row in rows
                    if int(row.get("multiplier") or 100) == 100
                    and (not row.get("trading_class") or row.get("trading_class") == sym)
                ]
                if len({int(row["con_id"]) for row in exact}) == 1 and exact:
                    picked = exact[0]
                else:
                    seen_cids: set[int] = set()
                    choices: list[dict[str, Any]] = []
                    for row in rows:
                        cid = int(row.get("con_id") or 0)
                        if cid <= 0 or cid in seen_cids:
                            continue
                        seen_cids.add(cid)
                        choices.append(
                            {
                                "con_id": cid,
                                "symbol": sym,
                                "sec_type": "OPT",
                                "expiry": str(row.get("expiry") or exp),
                                "strike": float(row.get("strike") or strike),
                                "right": str(row.get("right") or r),
                                "multiplier": int(row.get("multiplier") or 100),
                                "trading_class": str(row.get("trading_class") or ""),
                                "local_symbol": str(row.get("local_symbol") or ""),
                                "min_tick": float(row.get("min_tick") or 0.01),
                            }
                        )
                    return {
                        "ok": False,
                        "ambiguous": True,
                        "choices": choices,
                        "error": f"存在多个 {sym} {exp} {strike:g}{r} 期权合约（含调整合约），请指定具体合约 conId",
                    }
        picked.setdefault("penny_pilot", float(picked.get("min_tick") or 0.01) <= 0.01 + 1e-9)
        with self._lock:
            self._opt_contract_cache[key] = (time.monotonic(), dict(picked))
        return {"ok": True, "contract": dict(picked), "error": ""}

    def _on_market_rule(self, rule_id: int, increments: list[Any]) -> None:
        parsed: list[tuple[float, float]] = []
        for item in increments:
            low = float(getattr(item, "lowEdge", 0) or 0)
            inc = float(getattr(item, "increment", 0) or 0)
            if inc > 0:
                parsed.append((low, inc))
        parsed.sort(key=lambda pair: pair[0])
        with self._lock:
            if parsed:
                self._market_rules_cache[rule_id] = parsed
            box = self._market_rules_pending.get(rule_id)
            if box is not None:
                box["rows"] = parsed
                box["event"].set()

    def market_rule_increments(self, rule_id: int, timeout: float = 3.0) -> list[tuple[float, float]]:
        rid = int(rule_id or 0)
        if rid <= 0:
            return []
        with self._lock:
            cached = self._market_rules_cache.get(rid)
            if cached is not None:
                return list(cached)
        if not self.is_connected() or self._session is None:
            return []
        box: dict[str, Any] = {"rows": [], "event": threading.Event()}
        with self._lock:
            self._market_rules_pending[rid] = box
        if not self._send("reqMarketRule", rid):
            with self._lock:
                self._market_rules_pending.pop(rid, None)
            return []
        box["event"].wait(timeout)
        with self._lock:
            done = self._market_rules_pending.pop(rid, box)
        return list(done.get("rows") or [])

    def _retire_opt_reqs_locked(self, req_ids: list[int], now: float) -> None:
        retired = getattr(self, "_opt_retired_reqs", None)
        if retired is None:
            retired = {}
            self._opt_retired_reqs = retired
        for rid in req_ids:
            retired[int(rid)] = now
        if len(retired) > 512:
            cutoff = now - 60.0
            self._opt_retired_reqs = {k: v for k, v in retired.items() if v >= cutoff}

    def _cancel_opt_reqs(self, req_ids: list[int], *, now: float | None = None) -> None:
        if not req_ids:
            return
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._retire_opt_reqs_locked(req_ids, t)
        retry: list[int] = []
        for req_id in req_ids:
            rid = int(req_id)
            sent = False
            try:
                sent = bool(self._send("cancelMktData", rid, now=t, skippable=False))
            except Exception:
                sent = False
            if not sent and self.is_connected() and self._session is not None:
                retry.append(rid)
        if retry:
            with self._lock:
                self._opt_pending_cancels.update(retry)

    def _flush_opt_pending_cancels(self, now: float | None = None) -> None:
        if not self.is_connected() or self._session is None:
            return
        with self._lock:
            pending = list(self._opt_pending_cancels)
            self._opt_pending_cancels.clear()
        if pending:
            self._cancel_opt_reqs(pending, now=now)

    def release_option_chain_pool(self, owner: str = "") -> int:
        want_owner = str(owner or "").strip()
        with self._lock:
            if want_owner and self._opt_pool_owner and want_owner != self._opt_pool_owner:
                return 0
            req_ids = list(self._opt_pool_by_req.keys())
            self._opt_pool_by_req.clear()
            self._opt_pool_by_leg.clear()
            self._opt_pool_quotes.clear()
            self._opt_pool_key = None
            self._opt_pool_owner = ""
            self._opt_pool_touched = 0.0
        self._cancel_opt_reqs(req_ids)
        return len(req_ids)

    def _release_opt_market_line(self, req_id: int) -> bool:
        now = time.monotonic()
        with self._lock:
            rid = int(req_id)
            leg = self._opt_pool_by_req.pop(rid, None)
            if leg is not None:
                self._opt_pool_by_leg.pop(leg, None)
                self._opt_pool_quotes.pop(leg, None)
                self._retire_opt_reqs_locked([rid], now)
                return True
            sleg = self._opt_single_by_req.pop(rid, None)
            if sleg is not None:
                self._opt_single_by_leg.pop(sleg, None)
                self._opt_single_quotes.pop(sleg, None)
                self._opt_single_touched.pop(sleg, None)
                self._retire_opt_reqs_locked([rid], now)
                return True
            return False

    def _opt_pool_error(self, req_id: int, code: int, message: str) -> bool:
        rid = int(req_id)
        num = int(code)
        now = time.monotonic()
        with self._lock:
            slot = None
            leg = self._opt_pool_by_req.get(rid)
            if leg is not None:
                slot = self._opt_pool_quotes.setdefault(leg, {})
            else:
                sleg = self._opt_single_by_req.get(rid)
                if sleg is not None:
                    slot = self._opt_single_quotes.setdefault(sleg, {})
            if slot is None:
                retired = getattr(self, "_opt_retired_reqs", None) or {}
                ret_ts = retired.get(rid)
                if ret_ts is not None and now - float(ret_ts) <= 60.0:
                    if num in {354, 10167, 10186, 200, 300, 10089, 10090, 10168, 10197}:
                        self._suppressed_late_cancel_errors = int(getattr(self, "_suppressed_late_cancel_errors", 0)) + 1
                        return True
                return False
            if num in {354, 10167, 10186}:
                slot["delayed"] = True
                slot["md_type"] = 3
                return True
            if num in {200, 300, 10089, 10090, 10168, 10197}:
                slot["error"] = str(message or f"error {num}")
                return True
            return False

    def _gc_option_chain_pool(self, now: float) -> None:
        self._flush_opt_pending_cancels(now)
        with self._lock:
            active = bool(self._opt_pool_by_req)
            idle = now - self._opt_pool_touched if self._opt_pool_touched else 0.0
            single_expired = [
                sleg for sleg, touched in self._opt_single_touched.items() if now - touched > 60.0
            ]
            single_reqs: list[int] = []
            for sleg in single_expired:
                rid = self._opt_single_by_leg.pop(sleg, None)
                if rid is not None:
                    self._opt_single_by_req.pop(rid, None)
                    single_reqs.append(rid)
                self._opt_single_quotes.pop(sleg, None)
                self._opt_single_touched.pop(sleg, None)
        if active and idle > 60.0:
            self.release_option_chain_pool()
        self._cancel_opt_reqs(single_reqs, now=now)

    def _opt_slot_for_req_locked(self, req_id: int) -> tuple[dict[str, Any] | None, str]:
        leg = self._opt_pool_by_req.get(req_id)
        if leg is not None:
            return self._opt_pool_quotes.setdefault(leg, {}), str(leg[1])
        sleg = self._opt_single_by_req.get(req_id)
        if sleg is not None:
            return self._opt_single_quotes.setdefault(sleg, {}), str(sleg[3])
        return None, ""

    def _on_opt_pool_tick(self, req_id: int, tick_type: int, price: float) -> bool:
        with self._lock:
            slot, _right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            if tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0:
                slot["bid"] = price
            elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
                slot["ask"] = price
            elif tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                slot["last"] = price
            if tick_type in (TICK_DELAYED_BID, TICK_DELAYED_ASK, TICK_DELAYED_LAST):
                slot["delayed"] = True
                if int(slot.get("md_type") or 0) < 3:
                    slot["md_type"] = 3
            elif "md_type" not in slot:
                slot["md_type"] = int(self._mkt_data_type or 1)
            if price > 0:
                slot["updated_at"] = datetime.now(timezone.utc).isoformat()
            return True

    def _on_opt_pool_size(self, req_id: int, tick_type: int, size: float) -> bool:
        with self._lock:
            slot, right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            if size < 0:
                return True
            if tick_type in (TICK_VOLUME, TICK_DELAYED_VOLUME) or (right == "C" and tick_type == 29) or (right == "P" and tick_type == 30):
                slot["volume"] = int(round(size))
            elif (right == "C" and tick_type == 27) or (right == "P" and tick_type == 28):
                slot["oi"] = int(round(size))
            return True

    def _on_opt_pool_greeks(
        self,
        req_id: int,
        tick_type: int,
        iv: Any,
        delta: Any,
        gamma: Any,
        theta: Any,
        vega: Any,
    ) -> bool:
        with self._lock:
            slot, _right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            # 优先使用 tick 13（Model Option Computation），其他仅在无模型值时补位。
            if tick_type == 13 or "delta" not in slot:
                if _finite(iv) is not None:
                    slot["iv"] = _finite(iv)
                if _finite(delta) is not None:
                    slot["delta"] = _finite(delta)
                if _finite(gamma) is not None:
                    slot["gamma"] = _finite(gamma)
                if _finite(theta) is not None:
                    slot["theta"] = _finite(theta)
                if _finite(vega) is not None:
                    slot["vega"] = _finite(vega)
                slot["updated_at"] = datetime.now(timezone.utc).isoformat()
            return True

    def option_chain_quotes(
        self,
        symbol: str,
        expiry: str,
        strikes: list[float],
        timeout: float = 2.5,
        owner: str = "",
        takeover: bool = True,
    ) -> dict:
        if not self.is_connected() or self._session is None:
            return {"rows": [], "md_type": 0, "error": "disconnected"}
        from ibapi.contract import Contract

        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        want_owner = str(owner or "").strip()
        # 严格限制最多 16 个行权价 × Call/Put = 32 条行情线，严防撑爆 100 路配额。
        sliced = [round(float(s), 4) for s in strikes[:16]]
        key = (sym, exp)
        now = time.monotonic()

        stale_reqs: list[int] = []
        with self._lock:
            if not takeover and want_owner and self._opt_pool_owner and want_owner != self._opt_pool_owner:
                if self._opt_pool_touched and now - self._opt_pool_touched < 10.0:
                    return {"rows": [], "md_type": int(self._mkt_data_type or 1), "owner_conflict": True, "error": ""}
            if self._opt_pool_key != key:
                stale_reqs.extend(self._opt_pool_by_req.keys())
                self._opt_pool_by_req.clear()
                self._opt_pool_by_leg.clear()
                self._opt_pool_quotes.clear()
                self._opt_pool_key = key
            if want_owner:
                self._opt_pool_owner = want_owner
            self._opt_pool_touched = now
            want_legs = {(st, r) for st in sliced for r in ("C", "P")}
            stale = [leg for leg in list(self._opt_pool_by_leg.keys()) if leg not in want_legs]
            for leg in stale:
                rid = self._opt_pool_by_leg.pop(leg, None)
                if rid is not None:
                    self._opt_pool_by_req.pop(rid, None)
                    stale_reqs.append(rid)
                self._opt_pool_quotes.pop(leg, None)
        self._cancel_opt_reqs(stale_reqs, now=now)

        newly_opened = 0
        for st in sliced:
            for r in ("C", "P"):
                leg = (st, r)
                with self._lock:
                    if leg in self._opt_pool_by_leg:
                        continue
                req = self._next_req()
                c = Contract()
                c.symbol = sym
                c.secType = "OPT"
                c.lastTradeDateOrContractMonth = exp
                c.strike = float(st)
                c.right = r
                c.exchange = "SMART"
                c.currency = "USD"
                c.multiplier = "100"
                with self._lock:
                    self._opt_pool_by_req[req] = leg
                    self._opt_pool_by_leg[leg] = req
                    self._opt_pool_quotes.setdefault(leg, {})
                if self._send("reqMktData", req, c, "100,101", False, False, []):
                    newly_opened += 1
                else:
                    with self._lock:
                        self._opt_pool_by_req.pop(req, None)
                        self._opt_pool_by_leg.pop(leg, None)
        if newly_opened > 0 and timeout > 0 and sliced:
            deadline = time.monotonic() + min(1.0, float(timeout))
            target_ready = max(1, len(sliced))
            while time.monotonic() < deadline:
                with self._lock:
                    ready = sum(
                        1
                        for st in sliced
                        for r in ("C", "P")
                        if (self._opt_pool_quotes.get((st, r)) or {}).get("bid")
                        and (self._opt_pool_quotes.get((st, r)) or {}).get("ask")
                    )
                if ready >= target_ready:
                    break
                time.sleep(0.05)
        rows: list[dict[str, Any]] = []
        with self._lock:
            md_type = int(self._mkt_data_type or 1)
            for st in sliced:
                c_q = dict(self._opt_pool_quotes.get((st, "C")) or {})
                p_q = dict(self._opt_pool_quotes.get((st, "P")) or {})
                if c_q.get("delayed") or p_q.get("delayed"):
                    md_type = 3
                rows.append({"strike": st, "call": c_q, "put": p_q})
        return {"rows": rows, "md_type": md_type, "error": ""}

    def option_single_quote(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        *,
        con_id: int = 0,
        timeout: float = 1.2,
    ) -> dict:
        """读取单腿期权报价：若命中活跃链池则直接读且不撤他档，否则使用 LRU<=4 路的独立单腿池。"""
        if not self.is_connected() or self._session is None:
            return {"ok": False, "quote": {}, "md_type": 0, "error": "disconnected"}
        from ibapi.contract import Contract

        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        r = str(right or "").strip().upper()[:1]
        st = round(float(strike or 0), 4)
        if not sym or not exp or r not in {"C", "P"} or st <= 0:
            return {"ok": False, "quote": {}, "md_type": 0, "error": "invalid-option"}

        now = time.monotonic()
        with self._lock:
            if self._opt_pool_key == (sym, exp) and (st, r) in self._opt_pool_by_leg:
                self._opt_pool_touched = now
                slot = dict(self._opt_pool_quotes.get((st, r)) or {})
                md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 1))
                return {"ok": True, "quote": slot, "md_type": md, "source": "chain_pool", "error": str(slot.get("error") or "")}

        sleg = (sym, exp, st, r)
        evict_reqs: list[int] = []
        need_sub = False
        with self._lock:
            self._opt_single_touched[sleg] = now
            if sleg not in self._opt_single_by_leg:
                while len(self._opt_single_by_leg) >= 4:
                    oldest = min(self._opt_single_touched.items(), key=lambda kv: kv[1])[0]
                    if oldest == sleg:
                        break
                    old_rid = self._opt_single_by_leg.pop(oldest, None)
                    if old_rid is not None:
                        self._opt_single_by_req.pop(old_rid, None)
                        evict_reqs.append(old_rid)
                    self._opt_single_quotes.pop(oldest, None)
                    self._opt_single_touched.pop(oldest, None)
                need_sub = True
        self._cancel_opt_reqs(evict_reqs, now=now)

        if need_sub:
            req = self._next_req()
            c = Contract()
            c.symbol = sym
            c.secType = "OPT"
            c.lastTradeDateOrContractMonth = exp
            c.strike = float(st)
            c.right = r
            c.exchange = "SMART"
            c.currency = "USD"
            if int(con_id or 0) > 0:
                c.conId = int(con_id)
            else:
                c.multiplier = "100"
            with self._lock:
                self._opt_single_by_req[req] = sleg
                self._opt_single_by_leg[sleg] = req
                self._opt_single_quotes.setdefault(sleg, {})
            if self._send("reqMktData", req, c, "100,101", False, False, [], now=now):
                if timeout > 0:
                    deadline = time.monotonic() + float(timeout)
                    while time.monotonic() < deadline:
                        with self._lock:
                            slot = self._opt_single_quotes.get(sleg) or {}
                            if slot.get("error") or (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0) or float(slot.get("last") or 0) > 0:
                                break
                        time.sleep(0.05)
            else:
                with self._lock:
                    self._opt_single_by_req.pop(req, None)
                    self._opt_single_by_leg.pop(sleg, None)

        with self._lock:
            slot = dict(self._opt_single_quotes.get(sleg) or {})
            md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 1))
        return {"ok": True, "quote": slot, "md_type": md, "source": "single_pool", "error": str(slot.get("error") or "")}

    def _sync_underlying_market_data(self, now: float) -> None:
        """持仓标的如果还没在行情订阅里，用同一路 reqMktData 补上，并带 generic tick 106。

        策略宇宙里已经订过的代码不重复订。期权行订的是标的股票，不拿期权合约的 conId。
        持仓没了、又不是策略宇宙里的，才 cancel。
        """
        if not self.is_connected() or self._session is None:
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return
        with self._lock:
            held: dict[str, Position] = {}
            for pos in self._positions.values():
                if not pos.symbol:
                    continue
                prev = held.get(pos.symbol)
                if prev is None or (prev.sec_type == "OPT" and pos.sec_type != "OPT"):
                    held[pos.symbol] = pos
            strategy = {spec.symbol for spec in self._subscribed_specs}
            have = set(self._req_symbols.values())
            extra = dict(self._iv_extra)
        for symbol, req_id in list(extra.items()):
            if symbol in held or symbol in strategy:
                continue
            if self._send("cancelMktData", req_id, now=now):
                self._iv_extra.pop(symbol, None)
                if self._req_symbols.get(req_id) == symbol:
                    self._req_symbols.pop(req_id, None)
        for symbol, pos in held.items():
            if symbol in have or symbol in self._iv_extra:
                continue
            req_id = self._next_req()
            c = Contract()
            c.symbol = symbol
            c.exchange = "SMART"
            c.currency = pos.currency or "USD"
            if pos.sec_type == "OPT":
                c.secType = "STK"
            else:
                c.secType = pos.sec_type or "STK"
                if pos.con_id:
                    c.conId = int(pos.con_id)
            if self._send("reqMktData", req_id, c, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=now):
                self._req_symbols[req_id] = symbol
                self._iv_extra[symbol] = req_id
        self._sync_overnight_market_data(now)

    def _sync_overnight_market_data(self, now: float) -> None:
        """23×5 SMART 单轨已覆盖 21:00–20:00 ET 全时段，退役废弃的 exchange=OVERNIGHT 独立订阅（ADR-0010）。"""
        if not self.is_connected() or self._session is None:
            return
        with self._lock:
            current = dict(self._overnight_by_symbol)
        for symbol, req_id in list(current.items()):
            if self._send("cancelMktData", req_id, now=now):
                self._overnight_by_symbol.pop(symbol, None)
                if self._overnight_req.get(req_id) == symbol:
                    self._overnight_req.pop(req_id, None)
