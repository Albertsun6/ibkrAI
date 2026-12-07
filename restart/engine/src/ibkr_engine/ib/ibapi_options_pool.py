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
    def _init_opt_pool_state(self) -> None:
        self._opt_params_pending: dict[int, dict[str, Any]] = {}
        self._opt_params_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._opt_contract_cache: dict[tuple[str, str, float, str, int], tuple[float, dict[str, Any]]] = {}
        self._opt_contract_neg_cache: dict[tuple[str, str, float, str, int, str], float] = {}
        self._opt_contract_inflight: dict[tuple[str, str, float, str, int, str], dict[str, Any]] = {}
        self._market_rules_pending: dict[int, dict[str, Any]] = {}
        self._market_rules_cache: dict[int, list[tuple[float, float]]] = {}
        self._opt_pool_key: tuple[str, str] | None = None
        self._opt_pool_owner: str = ""
        self._opt_pool_touched = 0.0
        self._opt_pool_by_req: dict[int, tuple[float, str]] = {}
        self._opt_pool_by_leg: dict[tuple[float, str], int] = {}
        self._opt_pool_quotes: dict[tuple[float, str], dict[str, Any]] = {}
        self._opt_pending_cancels: set[int] = set()
        self._opt_single_by_req: dict[int, tuple[str, str, float, str]] = {}
        self._opt_single_by_leg: dict[tuple[str, str, float, str], int] = {}
        self._opt_single_quotes: dict[tuple[str, str, float, str], dict[str, Any]] = {}
        self._opt_single_touched: dict[tuple[str, str, float, str], float] = {}
        self._opt_retired_reqs: dict[int, float] = {}
        self._opt_oneshot_by_req: dict[int, dict[str, Any]] = {}
        self._opt_oneshot_inflight: dict[tuple, dict[str, Any]] = {}
        if not hasattr(self, "_opt_oneshot_sem"):
            self._opt_oneshot_sem = threading.Semaphore(2)

    def _clear_opt_oneshot_maps(self) -> None:
        for entry in list(getattr(self, "_opt_oneshot_by_req", {}).values()):
            ev = entry.get("event") if isinstance(entry, dict) else None
            if ev is not None:
                ev.set()
        self._opt_oneshot_by_req = {}
        for box in list(getattr(self, "_opt_oneshot_inflight", {}).values()):
            ev = box.get("event") if isinstance(box, dict) else None
            if ev is not None:
                ev.set()
        self._opt_oneshot_inflight = {}
        for box in list(getattr(self, "_opt_contract_inflight", {}).values()):
            ev = box.get("event") if isinstance(box, dict) else None
            if ev is not None:
                ev.set()
        self._opt_contract_inflight = {}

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
        exch_key = (exchange or "SMART").strip().upper()
        key = (sym, exp, st, r, want_cid)
        neg_key = (sym, exp, st, r, want_cid, exch_key)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_contract_cache.get(key)
            if cached and now - cached[0] < 3600.0:
                return {"ok": True, "contract": dict(cached[1]), "error": ""}
            neg_ts = getattr(self, "_opt_contract_neg_cache", {}).get(neg_key)
            if neg_ts is not None and now - float(neg_ts) < 300.0:
                return {
                    "ok": False,
                    "cached_not_found": True,
                    "error": f"查不到 {sym} {exp} {strike:g}{r} 期权合约",
                }
        if not self.is_connected() or self._session is None:
            return {"ok": False, "error": "disconnected"}
        from ibapi.contract import Contract

        sf_box: dict[str, Any] | None = None
        is_leader = False
        with self._lock:
            inflight_map = getattr(self, "_opt_contract_inflight", None)
            if inflight_map is None:
                inflight_map = {}
                self._opt_contract_inflight = inflight_map
            existing = inflight_map.get(neg_key)
            if existing is not None:
                sf_box = existing
            else:
                sf_box = {"event": threading.Event(), "result": None}
                inflight_map[neg_key] = sf_box
                is_leader = True
        if not is_leader and sf_box is not None:
            sf_box["event"].wait(timeout)
            res = sf_box.get("result")
            if isinstance(res, dict):
                return dict(res)
            return {"ok": False, "error": "disconnected" if not self.is_connected() else "timeout"}

        try:
            req = self._next_req()
            box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": "", "error_code": 0}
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
                res = {"ok": False, "error": "disconnected" if not self.is_connected() else "throttled"}
                sf_box["result"] = res
                return dict(res)
            fired = box["event"].wait(timeout)
            with self._lock:
                done = self._chat_contracts.pop(req, box)
            rows = [item for item in (done.get("rows") or []) if int(item.get("con_id") or 0) > 0]
            if not rows:
                err_code = int(done.get("error_code") or 0)
                secdef_ok = getattr(self, "_secdef_farm_down_since", None) is None
                if fired and self.is_connected() and secdef_ok and err_code in (0, 200):
                    with self._lock:
                        self._opt_contract_neg_cache[neg_key] = time.monotonic()
                err_msg = (
                    f"查询 {sym} {exp} {strike:g}{r} 超时"
                    if not fired
                    else f"查不到 {sym} {exp} {strike:g}{r} 期权合约"
                )
                res = {"ok": False, "error": err_msg}
                sf_box["result"] = res
                return dict(res)
            picked = None
            if want_cid > 0:
                by_cid = [row for row in rows if int(row.get("con_id") or 0) == want_cid]
                if not by_cid:
                    res = {
                        "ok": False,
                        "error": f"指定的期权合约 conId={want_cid} 与 {sym} {exp} {strike:g}{r} 不匹配",
                    }
                    sf_box["result"] = res
                    return dict(res)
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
                        res = {
                            "ok": False,
                            "ambiguous": True,
                            "choices": choices,
                            "error": f"存在多个 {sym} {exp} {strike:g}{r} 期权合约（含调整合约），请指定具体合约 conId",
                        }
                        sf_box["result"] = res
                        return dict(res)
            picked.setdefault("penny_pilot", float(picked.get("min_tick") or 0.01) <= 0.01 + 1e-9)
            with self._lock:
                self._opt_contract_neg_cache.pop(neg_key, None)
                self._opt_contract_cache[key] = (time.monotonic(), dict(picked))
            res = {"ok": True, "contract": dict(picked), "error": ""}
            sf_box["result"] = res
            return dict(res)
        finally:
            with self._lock:
                cur = getattr(self, "_opt_contract_inflight", {}).get(neg_key)
                if cur is sf_box:
                    self._opt_contract_inflight.pop(neg_key, None)
            if sf_box is not None:
                sf_box["event"].set()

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
            os_entry = getattr(self, "_opt_oneshot_by_req", {}).pop(rid, None)
            if os_entry is not None:
                os_entry["slot"]["error"] = "101 行情线数已满"
                self._retire_opt_reqs_locked([rid], now)
                ev = os_entry.get("event")
                if ev is not None:
                    ev.set()
                return True
            return False

    def _opt_pool_error(self, req_id: int, code: int, message: str) -> bool:
        rid = int(req_id)
        num = int(code)
        now = time.monotonic()
        with self._lock:
            slot = None
            os_ev = None
            leg = self._opt_pool_by_req.get(rid)
            if leg is not None:
                slot = self._opt_pool_quotes.setdefault(leg, {})
            else:
                sleg = self._opt_single_by_req.get(rid)
                if sleg is not None:
                    slot = self._opt_single_quotes.setdefault(sleg, {})
                else:
                    os_entry = getattr(self, "_opt_oneshot_by_req", {}).get(rid)
                    if os_entry is not None:
                        slot = os_entry["slot"]
                        os_ev = os_entry.get("event")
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
                if os_ev is not None:
                    os_ev.set()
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
        rid = int(req_id)
        leg = self._opt_pool_by_req.get(rid)
        if leg is not None:
            return self._opt_pool_quotes.setdefault(leg, {}), str(leg[1])
        sleg = self._opt_single_by_req.get(rid)
        if sleg is not None:
            return self._opt_single_quotes.setdefault(sleg, {}), str(sleg[3])
        os_entry = getattr(self, "_opt_oneshot_by_req", {}).get(rid)
        if os_entry is not None:
            return os_entry["slot"], str(os_entry.get("right") or "")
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
                known_md = self._md_by_req.get(int(req_id))
                if known_md:
                    slot["md_type"] = int(known_md)
                elif int(req_id) not in getattr(self, "_opt_oneshot_by_req", {}):
                    slot["md_type"] = int(self._mkt_data_type or 1)
                elif int(self._mkt_data_type or 0) in (1, 2):
                    slot["md_type"] = int(self._mkt_data_type)
            if price > 0:
                now_iso = datetime.now(timezone.utc).isoformat()
                slot["updated_at"] = now_iso
                if int(req_id) in getattr(self, "_opt_oneshot_by_req", {}):
                    slot["quote_at"] = now_iso
                    entry = self._opt_oneshot_by_req[int(req_id)]
                    if slot.get("bid") and slot.get("ask") and ("delta" in slot or "iv" in slot):
                        ev = entry.get("event")
                        if ev is not None:
                            ev.set()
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
            # 优先使用 tick 13 / 83（Model / Delayed Model Option Computation），其他仅在无模型值时补位。
            if tick_type in (13, 83) or slot.get("delta") is None:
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
                now_iso = datetime.now(timezone.utc).isoformat()
                slot["updated_at"] = now_iso
                if int(req_id) in getattr(self, "_opt_oneshot_by_req", {}):
                    slot["quote_at"] = now_iso
                    entry = self._opt_oneshot_by_req[int(req_id)]
                    if slot.get("bid") and slot.get("ask"):
                        ev = entry.get("event")
                        if ev is not None:
                            ev.set()
            return True

    @staticmethod
    def _opt_leg_status(slot: dict[str, Any]) -> str:
        bid = float(slot.get("bid") or 0.0)
        ask = float(slot.get("ask") or 0.0)
        last = float(slot.get("last") or 0.0)
        if bid > 0 and ask > 0:
            return "ok"
        if bid > 0 or ask > 0 or last > 0:
            return "partial"
        return "none"

    def _used_market_lines_locked(self) -> int:
        return (
            len(self._req_symbols)
            + len(self._greeks_req)
            + len(self._opt_pool_by_req)
            + len(self._opt_single_by_req)
            + len(getattr(self, "_opt_oneshot_by_req", {}))
            + len(self._opt_pending_cancels)
            + len(self.detail.open_stream_ids())
        )

    def _option_chain_oneshot(
        self,
        sym: str,
        exp: str,
        sliced: list[float],
        timeout: float,
    ) -> dict:
        from ibapi.contract import Contract

        sf_key = ("chain", sym, exp, tuple(sliced))
        sf_box: dict[str, Any] | None = None
        is_leader = False
        with self._lock:
            existing = self._opt_oneshot_inflight.get(sf_key)
            if existing is not None:
                sf_box = existing
            else:
                sf_box = {"event": threading.Event(), "result": None}
                self._opt_oneshot_inflight[sf_key] = sf_box
                is_leader = True
        if not is_leader and sf_box is not None:
            sf_box["event"].wait(min(2.8, max(0.3, float(timeout)) + 0.4))
            res = sf_box.get("result")
            if isinstance(res, dict):
                return dict(res)
            return {
                "rows": [],
                "md_type": 0,
                "one_shot": True,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "error": "期权快拍中断",
            }

        acquired = self._opt_oneshot_sem.acquire(timeout=0.5)
        if not acquired:
            res = {
                "rows": [],
                "md_type": 0,
                "busy": True,
                "one_shot": True,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "error": "期权快拍繁忙，请稍后重试",
            }
            with self._lock:
                if self._opt_oneshot_inflight.get(sf_key) is sf_box:
                    self._opt_oneshot_inflight.pop(sf_key, None)
            sf_box["result"] = res
            sf_box["event"].set()
            return res

        opened_reqs: list[int] = []
        req_specs: list[tuple[tuple[float, str], int, Any, dict[str, Any], threading.Event]] = []
        leg_slots: dict[tuple[float, str], dict[str, Any]] = {}
        try:
            with self._lock:
                soft_limit = int(getattr(self, "_mkt_line_cap", None) or 95)
                avail_lines = max(0, soft_limit - self._used_market_lines_locked())
                max_strikes_room = avail_lines // 2
                cur_gen = int(getattr(self, "_connect_gen", 0))
            if max_strikes_room <= 0 or not sliced:
                res = {
                    "rows": [],
                    "md_type": 0,
                    "one_shot": True,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "error": "当前行情线预算已满，请稍后刷新" if sliced else "",
                }
                sf_box["result"] = res
                return res
            if len(sliced) > max_strikes_room:
                mid_idx = len(sliced) // 2
                half_r = max_strikes_room // 2
                lo_r = max(0, mid_idx - half_r)
                hi_r = min(len(sliced), lo_r + max_strikes_room)
                lo_r = max(0, hi_r - max_strikes_room)
                use_strikes = sliced[lo_r:hi_r]
            else:
                use_strikes = list(sliced)

            for st in use_strikes:
                for r in ("C", "P"):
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
                    slot: dict[str, Any] = {}
                    ev = threading.Event()
                    req_specs.append(((st, r), req, c, slot, ev))
                    leg_slots[(st, r)] = slot

            with self._lock:
                for (_leg, req, _c, slot, ev) in req_specs:
                    self._opt_oneshot_by_req[req] = {
                        "slot": slot,
                        "right": _leg[1],
                        "event": ev,
                        "gen": cur_gen,
                    }
            for (_leg, req, c, slot, _ev) in req_specs:
                if self._send("reqMktData", req, c, "100,101", False, False, []):
                    opened_reqs.append(req)
                else:
                    slot.setdefault("error", "请求受限")
                    with self._lock:
                        self._opt_oneshot_by_req.pop(req, None)

            if opened_reqs and timeout > 0:
                deadline = time.monotonic() + min(2.2, max(0.1, float(timeout)))
                greeks_grace_deadline: float | None = None
                while time.monotonic() < deadline:
                    if not self.is_connected() or int(getattr(self, "_connect_gen", 0)) != cur_gen:
                        break
                    with self._lock:
                        all_bbo_or_err = True
                        all_greeks_or_err = True
                        for rid in opened_reqs:
                            ent = self._opt_oneshot_by_req.get(rid)
                            if ent is None:
                                continue
                            sl = ent["slot"]
                            if sl.get("error"):
                                continue
                            if not (float(sl.get("bid") or 0) > 0 and float(sl.get("ask") or 0) > 0):
                                all_bbo_or_err = False
                                all_greeks_or_err = False
                                break
                            if "delta" not in sl and "iv" not in sl:
                                all_greeks_or_err = False
                    if all_greeks_or_err:
                        break
                    if all_bbo_or_err:
                        if greeks_grace_deadline is None:
                            greeks_grace_deadline = min(deadline, time.monotonic() + 0.3)
                        if time.monotonic() >= greeks_grace_deadline:
                            break
                    time.sleep(0.04)

            fetched_at = datetime.now(timezone.utc).isoformat()
            rows: list[dict[str, Any]] = []
            seen_mds: list[int] = []
            any_delayed = False
            with self._lock:
                for st in sliced:
                    c_slot = dict(leg_slots.get((st, "C")) or {})
                    p_slot = dict(leg_slots.get((st, "P")) or {})
                    for sl in (c_slot, p_slot):
                        if not sl:
                            sl["quote_status"] = "none"
                            sl["quote_at"] = ""
                            continue
                        sl["quote_status"] = self._opt_leg_status(sl)
                        sl.setdefault("quote_at", "")
                        if sl.get("delayed"):
                            any_delayed = True
                        md_v = int(sl.get("md_type") or 0)
                        if md_v > 0:
                            seen_mds.append(md_v)
                    rows.append({"strike": st, "call": c_slot, "put": p_slot})
            if any_delayed or any(m in (3, 4) for m in seen_mds):
                md_type = 3
            elif seen_mds:
                md_type = seen_mds[0]
            else:
                md_type = 0
            res = {
                "rows": rows,
                "md_type": md_type,
                "one_shot": True,
                "fetched_at": fetched_at,
                "error": "",
            }
            sf_box["result"] = res
            return res
        finally:
            now_clean = time.monotonic()
            all_reg = list(opened_reqs)
            spec_rids = {item[1] for item in req_specs}
            with self._lock:
                for rid in spec_rids:
                    self._opt_oneshot_by_req.pop(rid, None)
                if all_reg:
                    self._retire_opt_reqs_locked(all_reg, now_clean)
                if self._opt_oneshot_inflight.get(sf_key) is sf_box:
                    self._opt_oneshot_inflight.pop(sf_key, None)
            if all_reg:
                self._cancel_opt_reqs(all_reg, now=now_clean)
            if sf_box is not None:
                sf_box["event"].set()
            self._opt_oneshot_sem.release()

    def option_chain_quotes(
        self,
        symbol: str,
        expiry: str,
        strikes: list[float],
        timeout: float = 2.5,
        owner: str = "",
        takeover: bool = True,
        one_shot: bool = False,
        max_strikes: int = 16,
    ) -> dict:
        if not self.is_connected() or self._session is None:
            return {"rows": [], "md_type": 0, "error": "disconnected"}
        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        cap = max(4, min(16, int(max_strikes or 16)))
        sliced = [round(float(s), 4) for s in strikes[:cap]]
        if one_shot:
            return self._option_chain_oneshot(sym, exp, sliced, timeout=timeout)

        from ibapi.contract import Contract

        want_owner = str(owner or "").strip()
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

    def _option_single_oneshot(
        self,
        sym: str,
        exp: str,
        st: float,
        r: str,
        *,
        con_id: int = 0,
        timeout: float = 1.5,
    ) -> dict:
        from ibapi.contract import Contract

        sf_key = ("single", sym, exp, st, r, int(con_id or 0))
        sf_box: dict[str, Any] | None = None
        is_leader = False
        with self._lock:
            existing = self._opt_oneshot_inflight.get(sf_key)
            if existing is not None:
                sf_box = existing
            else:
                sf_box = {"event": threading.Event(), "result": None}
                self._opt_oneshot_inflight[sf_key] = sf_box
                is_leader = True
        if not is_leader and sf_box is not None:
            sf_box["event"].wait(min(2.0, max(0.2, float(timeout)) + 0.4))
            res = sf_box.get("result")
            if isinstance(res, dict):
                return dict(res)
            return {
                "ok": False,
                "quote": {},
                "md_type": 0,
                "source": "oneshot",
                "quote_at": "",
                "quote_status": "none",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "error": "单腿快拍中断",
            }

        acquired = self._opt_oneshot_sem.acquire(timeout=0.5)
        if not acquired:
            res = {
                "ok": False,
                "quote": {},
                "md_type": 0,
                "busy": True,
                "source": "oneshot",
                "quote_at": "",
                "quote_status": "none",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "error": "期权快拍繁忙，请稍后重试",
            }
            with self._lock:
                if self._opt_oneshot_inflight.get(sf_key) is sf_box:
                    self._opt_oneshot_inflight.pop(sf_key, None)
            sf_box["result"] = res
            sf_box["event"].set()
            return res

        opened_req: int | None = None
        slot: dict[str, Any] = {}
        try:
            with self._lock:
                soft_limit = int(getattr(self, "_mkt_line_cap", None) or 95)
                if self._used_market_lines_locked() >= soft_limit:
                    res = {
                        "ok": False,
                        "quote": {},
                        "md_type": 0,
                        "source": "oneshot",
                        "quote_at": "",
                        "quote_status": "none",
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "error": "当前行情线预算已满，请稍后刷新",
                    }
                    sf_box["result"] = res
                    return res
                cur_gen = int(getattr(self, "_connect_gen", 0))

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
            ev = threading.Event()
            with self._lock:
                self._opt_oneshot_by_req[req] = {"slot": slot, "right": r, "event": ev, "gen": cur_gen}
            if self._send("reqMktData", req, c, "100,101", False, False, []):
                opened_req = req
                deadline = time.monotonic() + min(1.5, max(0.1, float(timeout)))
                greeks_grace_deadline: float | None = None
                while time.monotonic() < deadline:
                    if not self.is_connected() or int(getattr(self, "_connect_gen", 0)) != cur_gen:
                        break
                    with self._lock:
                        has_err = bool(slot.get("error"))
                        has_bbo = float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0
                        has_greeks = "delta" in slot or "iv" in slot
                    if has_err or (has_bbo and has_greeks):
                        break
                    if has_bbo:
                        if greeks_grace_deadline is None:
                            greeks_grace_deadline = min(deadline, time.monotonic() + 0.25)
                        if time.monotonic() >= greeks_grace_deadline:
                            break
                    ev.wait(0.04)
            else:
                slot["error"] = "请求受限"
                with self._lock:
                    self._opt_oneshot_by_req.pop(req, None)

            fetched_at = datetime.now(timezone.utc).isoformat()
            with self._lock:
                snap = dict(slot)
            status = self._opt_leg_status(snap)
            snap["quote_status"] = status
            snap.setdefault("quote_at", "")
            md = int(snap.get("md_type") or (3 if snap.get("delayed") else 0))
            res = {
                "ok": not bool(snap.get("error")) or status != "none",
                "quote": snap,
                "md_type": md,
                "source": "oneshot",
                "quote_at": str(snap.get("quote_at") or ""),
                "quote_status": status,
                "fetched_at": fetched_at,
                "error": str(snap.get("error") or ""),
            }
            sf_box["result"] = res
            return res
        finally:
            now_clean = time.monotonic()
            if opened_req is not None:
                with self._lock:
                    self._opt_oneshot_by_req.pop(opened_req, None)
                    self._retire_opt_reqs_locked([opened_req], now_clean)
                self._cancel_opt_reqs([opened_req], now=now_clean)
            with self._lock:
                if self._opt_oneshot_inflight.get(sf_key) is sf_box:
                    self._opt_oneshot_inflight.pop(sf_key, None)
            if sf_box is not None:
                sf_box["event"].set()
            self._opt_oneshot_sem.release()

    def option_single_quote(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        *,
        con_id: int = 0,
        timeout: float = 1.2,
        one_shot: bool = False,
    ) -> dict:
        """读取单腿期权报价：命中活跃链池则直接读；one_shot=True 走即用即撤快拍；否则走 LRU<=4 路单腿池。"""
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

        if one_shot:
            return self._option_single_oneshot(sym, exp, st, r, con_id=con_id, timeout=max(1.2, float(timeout)))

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
