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
from ibkr_engine.ib.option_catalog import (
    order_strikes_atm_outward,
    pick_canonical_option_contracts,
    select_option_series,
)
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
        self._opt_expiry_catalog_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
        self._opt_expiry_catalog_inflight: dict[tuple[str, str], dict[str, Any]] = {}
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
        self._opt_single_by_req: dict[int, tuple[str, str, float, str, int]] = {}
        self._opt_single_by_leg: dict[tuple[str, str, float, str, int], int] = {}
        self._opt_single_quotes: dict[tuple[str, str, float, str, int], dict[str, Any]] = {}
        self._opt_single_touched: dict[tuple[str, str, float, str, int], float] = {}
        self._opt_retired_reqs: dict[int, float] = {}
        self._opt_oneshot_by_req: dict[int, dict[str, Any]] = {}
        self._opt_batch_by_req: dict[int, dict[str, Any]] = {}
        self._opt_oneshot_inflight: dict[tuple, dict[str, Any]] = {}
        if not hasattr(self, "_opt_oneshot_sem"):
            self._opt_oneshot_sem = threading.Semaphore(2)

    def _clear_opt_oneshot_maps(self) -> None:
        for entry in list(getattr(self, "_opt_oneshot_by_req", {}).values()):
            ev = entry.get("event") if isinstance(entry, dict) else None
            if ev is not None:
                ev.set()
        self._opt_oneshot_by_req = {}
        for entry in list(getattr(self, "_opt_batch_by_req", {}).values()):
            ev = entry.get("event") if isinstance(entry, dict) else None
            if ev is not None:
                ev.set()
        self._opt_batch_by_req = {}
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
        for box in list(getattr(self, "_opt_expiry_catalog_inflight", {}).values()):
            ev = box.get("event") if isinstance(box, dict) else None
            if ev is not None:
                ev.set()
        self._opt_expiry_catalog_inflight = {}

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
                if (
                    box.get("rows")
                    and not box.get("error")
                    and self._secdef_farm_down_since is not None
                    and float(box.get("started_at") or 0.0) >= self._secdef_farm_down_since
                ):
                    self._secdef_farm_down_since = None
                    self.monitor.clear_alarm("farm-down-2157")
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
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": "", "started_at": time.monotonic()}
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
        series = select_option_series(raw_rows, sym)
        if not series["expirations"]:
            return {
                "symbol": sym,
                "underlying_con_id": con_id,
                "expirations": [],
                "strikes": [],
                "series_by_expiry": {},
                "error": str(done.get("error") or "empty"),
            }
        result = {
            "symbol": sym,
            "underlying_con_id": con_id,
            "trading_class": series["trading_class"],
            "multiplier": series["multiplier"],
            "expirations": series["expirations"],
            "strikes": series["strikes"],
            "series_by_expiry": series["series_by_expiry"],
            "error": "",
        }
        with self._lock:
            self._opt_params_cache[sym] = (time.monotonic(), dict(result))
        return result

    def option_expiry_catalog(
        self,
        symbol: str,
        expiry: str,
        *,
        underlying_con_id: int = 0,
        trading_class: str = "",
        timeout: float = 1.8,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """单到期日 reqContractDetails 真值目录（30min 缓存 + 单飞 + 1200 行上限 + End 完整性校验）。"""
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        if not sym or len(exp) != 8 or not exp.isdigit():
            return {"ok": False, "verified": False, "strikes": [], "contracts": {}, "error": "invalid"}
        ckey = (sym, exp)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_expiry_catalog_cache.get(ckey)
            if not force_refresh and cached and now - cached[0] < 1800.0:
                return dict(cached[1])
        if timeout <= 0.0:
            return {"ok": False, "verified": False, "strikes": [], "contracts": {}, "error": "cache_miss"}
        if not self.is_connected() or self._session is None:
            return {"ok": False, "verified": False, "strikes": [], "contracts": {}, "error": "disconnected"}
        from ibapi.contract import Contract

        sf_box: dict[str, Any] | None = None
        is_leader = False
        with self._lock:
            existing = self._opt_expiry_catalog_inflight.get(ckey)
            if existing is not None:
                sf_box = existing
            else:
                sf_box = {"event": threading.Event(), "result": None}
                self._opt_expiry_catalog_inflight[ckey] = sf_box
                is_leader = True
        if not is_leader and sf_box is not None:
            sf_box["event"].wait(min(2.5, max(0.2, float(timeout)) + 0.3))
            res = sf_box.get("result")
            if isinstance(res, dict):
                return dict(res)
            return {"ok": False, "verified": False, "strikes": [], "contracts": {}, "error": "timeout"}

        try:
            req = self._next_req()
            box: dict[str, Any] = {
                "rows": [],
                "event": threading.Event(),
                "error": "",
                "error_code": 0,
                "ended": False,
                "overflow": False,
                "max_rows": 1200,
                "started_at": time.monotonic(),
            }
            with self._lock:
                self._chat_contracts[req] = box
            c = Contract()
            c.symbol = sym
            c.secType = "OPT"
            c.lastTradeDateOrContractMonth = exp
            c.exchange = "SMART"
            c.currency = "USD"
            c.multiplier = "100"
            if trading_class:
                c.tradingClass = str(trading_class)
            if not self._send("reqContractDetails", req, c):
                with self._lock:
                    self._chat_contracts.pop(req, None)
                res = {"ok": False, "verified": False, "strikes": [], "contracts": {}, "error": "throttled"}
                sf_box["result"] = res
                return dict(res)
            fired = box["event"].wait(max(0.1, float(timeout)))
            with self._lock:
                done = self._chat_contracts.pop(req, box)
            rows = list(done.get("rows") or [])
            complete = bool(fired and done.get("ended") and not done.get("overflow") and not done.get("error_code"))
            if not complete or not rows:
                res = {
                    "ok": False,
                    "verified": False,
                    "strikes": [],
                    "contracts": {},
                    "error": "overflow" if done.get("overflow") else (str(done.get("error") or "") or ("timeout" if not complete else "empty")),
                }
                sf_box["result"] = res
                return dict(res)
            parsed = pick_canonical_option_contracts(
                rows,
                sym,
                exp,
                underlying_con_id=int(underlying_con_id or 0),
            )
            now_done = time.monotonic()
            with self._lock:
                self._opt_expiry_catalog_cache[ckey] = (now_done, dict(parsed))
                for (st_k, r_k), c_item in (parsed.get("contracts") or {}).items():
                    cid = int(c_item.get("con_id") or 0)
                    if cid > 0:
                        self._opt_contract_cache[(sym, exp, st_k, r_k, 0)] = (now_done, dict(c_item))
                        self._opt_contract_cache[(sym, exp, st_k, r_k, cid)] = (now_done, dict(c_item))
            sf_box["result"] = parsed
            return dict(parsed)
        finally:
            with self._lock:
                if self._opt_expiry_catalog_inflight.get(ckey) is sf_box:
                    self._opt_expiry_catalog_inflight.pop(ckey, None)
            if sf_box is not None:
                sf_box["event"].set()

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
            box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": "", "error_code": 0, "ended": False, "started_at": time.monotonic()}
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
            ended_ok = bool(fired and done.get("ended"))
            if not rows:
                err_code = int(done.get("error_code") or 0)
                secdef_ok = getattr(self, "_secdef_farm_down_since", None) is None
                if fired and (ended_ok or err_code == 200) and self.is_connected() and secdef_ok and err_code in (0, 200):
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
            if not ended_ok and want_cid <= 0:
                res = {"ok": False, "error": f"查询 {sym} {exp} {strike:g}{r} 合约明细未完整返回，请重试"}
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
                os_entry["slot"]["throttled"] = True
                self._retire_opt_reqs_locked([rid], now)
                ev = os_entry.get("event")
                if ev is not None:
                    ev.set()
                return True
            bt_entry = getattr(self, "_opt_batch_by_req", {}).pop(rid, None)
            if bt_entry is not None:
                bt_entry["slot"]["error"] = "101 行情线数已满"
                bt_entry["slot"]["throttled"] = True
                self._retire_opt_reqs_locked([rid], now)
                ev = bt_entry.get("event")
                if ev is not None:
                    ev.set()
                return True
            return False

    def _opt_pool_error(self, req_id: int, code: int, message: str) -> bool:
        rid = int(req_id)
        num = int(code)
        now = time.monotonic()
        notify = False
        with self._lock:
            slot = None
            os_ev = None
            leg = self._opt_pool_by_req.get(rid)
            if leg is not None:
                slot = self._opt_pool_quotes.setdefault(leg, {})
                notify = True
            else:
                sleg = self._opt_single_by_req.get(rid)
                if sleg is not None:
                    slot = self._opt_single_quotes.setdefault(sleg, {})
                else:
                    os_entry = getattr(self, "_opt_oneshot_by_req", {}).get(rid) or getattr(self, "_opt_batch_by_req", {}).get(rid)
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
                handled = True
            elif num == 10090:
                slot["partial_perm"] = True
                handled = True
            elif num in {200, 300, 10089, 10168, 10197}:
                slot["error"] = str(message or f"error {num}")
                if os_ev is not None:
                    os_ev.set()
                handled = True
            else:
                return False
        if notify:
            self._notify_market_dirty()
        return handled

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
        bt_entry = getattr(self, "_opt_batch_by_req", {}).get(rid)
        if bt_entry is not None:
            return bt_entry["slot"], str(bt_entry.get("right") or "")
        return None, ""

    def _on_opt_pool_tick(self, req_id: int, tick_type: int, price: float) -> bool:
        notify = False
        with self._lock:
            rid = int(req_id)
            slot, _right = self._opt_slot_for_req_locked(rid)
            if slot is None:
                return False
            is_pool = rid in self._opt_pool_by_req
            now_iso = datetime.now(timezone.utc).isoformat()
            changed = False
            bbo_touched = False
            if tick_type in (TICK_BID, TICK_DELAYED_BID):
                if price > 0:
                    slot["bid"] = price
                    slot["bid_state"] = "valid"
                    bbo_touched = True
                else:
                    slot.pop("bid", None)
                    slot["bid_state"] = "no_quote"
                changed = True
            elif tick_type in (TICK_ASK, TICK_DELAYED_ASK):
                if price > 0:
                    slot["ask"] = price
                    slot["ask_state"] = "valid"
                    bbo_touched = True
                else:
                    slot.pop("ask", None)
                    slot["ask_state"] = "no_quote"
                changed = True
            elif tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                slot["last"] = price
                changed = True
            elif tick_type in (TICK_CLOSE, TICK_DELAYED_CLOSE) and price > 0:
                slot["close"] = price
                changed = True
            if tick_type in (TICK_DELAYED_BID, TICK_DELAYED_ASK, TICK_DELAYED_LAST, TICK_DELAYED_CLOSE):
                slot["delayed"] = True
                if int(slot.get("md_type") or 0) < 3:
                    slot["md_type"] = 3
            elif "md_type" not in slot:
                known_md = self._md_by_req.get(rid)
                if known_md:
                    slot["md_type"] = int(known_md)
                elif rid not in getattr(self, "_opt_oneshot_by_req", {}) and rid not in getattr(self, "_opt_batch_by_req", {}):
                    slot["md_type"] = int(self._mkt_data_type or 1)
                elif int(self._mkt_data_type or 0) in (1, 2):
                    slot["md_type"] = int(self._mkt_data_type)
            if slot.get("bid_state") in {"valid", "no_quote"} and slot.get("ask_state") in {"valid", "no_quote"}:
                slot["bbo_answered"] = True
            if changed:
                slot["updated_at"] = now_iso
                if bbo_touched:
                    slot["bbo_at"] = now_iso
                    slot["quote_at"] = now_iso
                elif not slot.get("bbo_at") and price > 0 and tick_type in (TICK_LAST, TICK_DELAYED_LAST):
                    slot["quote_at"] = now_iso
                entry = getattr(self, "_opt_oneshot_by_req", {}).get(rid) or getattr(self, "_opt_batch_by_req", {}).get(rid)
                if entry is not None:
                    bbo_done = bool(slot.get("bbo_answered")) or (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0)
                    if bbo_done and ("delta" in slot or "iv" in slot or slot.get("bid_state") == "no_quote" and slot.get("ask_state") == "no_quote"):
                        ev = entry.get("event")
                        if ev is not None:
                            ev.set()
                notify = is_pool
        if notify:
            self._notify_market_dirty()
        return True

    def _on_opt_pool_size(self, req_id: int, tick_type: int, size: float) -> bool:
        notify = False
        with self._lock:
            rid = int(req_id)
            slot, right = self._opt_slot_for_req_locked(rid)
            if slot is None:
                return False
            if size < 0:
                return True
            val = int(round(size))
            changed = False
            if tick_type in (TICK_VOLUME, TICK_DELAYED_VOLUME):
                if slot.get("volume") != val:
                    changed = True
                slot["volume"] = val
                slot["_vol_direct"] = True
            elif ((right == "C" and tick_type == 29) or (right == "P" and tick_type == 30)) and not slot.get("_vol_direct"):
                if slot.get("volume") != val:
                    changed = True
                slot["volume"] = val
            elif (right == "C" and tick_type == 27) or (right == "P" and tick_type == 28):
                if slot.get("oi") != val:
                    changed = True
                slot["oi"] = val
            notify = changed and (rid in self._opt_pool_by_req)
        if notify:
            self._notify_market_dirty()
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
        opt_price: Any = None,
        und_price: Any = None,
    ) -> bool:
        notify = False
        with self._lock:
            rid = int(req_id)
            slot, _right = self._opt_slot_for_req_locked(rid)
            if slot is None:
                return False
            if tick_type in (80, 81, 82, 83):
                slot["delayed"] = True
                if int(slot.get("md_type") or 0) < 3:
                    slot["md_type"] = 3
            prev_src = int(slot.get("_greeks_src") or 0)
            # 优先级：实时模型(13) > 延迟模型(83) > 其它(10/11/12/80/81/82 仅在尚无模型值时补位)。
            accept = (
                tick_type == 13
                or (tick_type == 83 and prev_src != 13)
                or (prev_src not in (13, 83) and slot.get("delta") is None)
            )
            if accept:
                if _finite(iv) is not None and float(iv) > 0:
                    slot["iv"] = _finite(iv)
                if _finite(delta) is not None:
                    slot["delta"] = _finite(delta)
                if _finite(gamma) is not None:
                    slot["gamma"] = _finite(gamma)
                if _finite(theta) is not None:
                    slot["theta"] = _finite(theta)
                if _finite(vega) is not None:
                    slot["vega"] = _finite(vega)
                opx = _finite(opt_price)
                if opx is not None and opx > 0:
                    slot["model_px"] = round(opx, 4)
                upx = _finite(und_price)
                if upx is not None and upx > 0:
                    slot["und_px"] = round(upx, 4)
                slot["_greeks_src"] = int(tick_type)
                now_iso = datetime.now(timezone.utc).isoformat()
                slot["greeks_at"] = now_iso
                slot["updated_at"] = now_iso
                entry = getattr(self, "_opt_oneshot_by_req", {}).get(rid) or getattr(self, "_opt_batch_by_req", {}).get(rid)
                if entry is not None:
                    bbo_done = bool(slot.get("bbo_answered")) or (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0)
                    if bbo_done:
                        ev = entry.get("event")
                        if ev is not None:
                            ev.set()
                notify = rid in self._opt_pool_by_req
        if notify:
            self._notify_market_dirty()
        return True

    @staticmethod
    def _opt_leg_status(slot: dict[str, Any]) -> str:
        if slot.get("throttled"):
            return "throttled"
        bid = float(slot.get("bid") or 0.0)
        ask = float(slot.get("ask") or 0.0)
        last = float(slot.get("last") or 0.0)
        if bid > 0 and ask > 0 and ask >= bid:
            return "ok"
        if bid > 0 or ask > 0 or last > 0:
            return "partial"
        if slot.get("error"):
            return "error"
        if (
            slot.get("bid_state") == "no_quote"
            or slot.get("ask_state") == "no_quote"
            or float(slot.get("close") or 0.0) > 0
            or float(slot.get("model_px") or 0.0) > 0
        ):
            return "no_market"
        return "none"

    def _used_market_lines_locked(self) -> int:
        return (
            len(self._req_symbols)
            + len(self._greeks_req)
            + len(self._opt_pool_by_req)
            + len(self._opt_single_by_req)
            + len(getattr(self, "_opt_oneshot_by_req", {}))
            + len(getattr(self, "_opt_batch_by_req", {}))
            + len(self._opt_pending_cancels)
            + len(self.detail.open_stream_ids())
        )

    def _build_opt_contract(
        self,
        sym: str,
        exp: str,
        st: float,
        right: str,
        *,
        con_id: int = 0,
        trading_class: str = "",
    ) -> Any:
        from ibapi.contract import Contract

        c = Contract()
        c.symbol = sym
        c.secType = "OPT"
        c.lastTradeDateOrContractMonth = exp
        c.strike = float(st)
        c.right = right
        c.exchange = "SMART"
        c.currency = "USD"
        if int(con_id or 0) > 0:
            c.conId = int(con_id)
        else:
            c.multiplier = "100"
        if trading_class:
            c.tradingClass = str(trading_class)
        return c

    def _lookup_cached_opt_meta_locked(
        self,
        sym: str,
        exp: str,
        st: float,
        right: str,
        contracts_by_leg: dict[tuple[float, str], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        leg_k = (round(float(st), 4), right)
        if contracts_by_leg and leg_k in contracts_by_leg:
            return dict(contracts_by_leg[leg_k])
        cached = self._opt_contract_cache.get((sym, exp, leg_k[0], right, 0))
        if cached and time.monotonic() - cached[0] < 3600.0:
            return dict(cached[1])
        return {}

    def _option_chain_oneshot(
        self,
        sym: str,
        exp: str,
        sliced: list[float],
        timeout: float,
        *,
        ref_price: float = 0.0,
        contracts_by_leg: dict[tuple[float, str], dict[str, Any]] | None = None,
    ) -> dict:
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
            emit_strikes = order_strikes_atm_outward(sliced, ref_price=ref_price)
            now_alloc = time.monotonic()
            with self._lock:
                soft_limit = self._effective_mkt_line_cap_locked(now_alloc)
                avail_lines = max(0, soft_limit - self._used_market_lines_locked())
                cur_gen = int(getattr(self, "_connect_gen", 0))
                if avail_lines <= 0 or not emit_strikes:
                    res = {
                        "rows": [],
                        "md_type": 0,
                        "one_shot": True,
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "error": "当前行情线预算已满，请稍后刷新" if emit_strikes else "",
                    }
                    sf_box["result"] = res
                    return res
                # 同一把锁内按 ATM 向外、C/P 成对原子预占席位，并发绝不冲破 95 线。
                reserved = 0
                for st in emit_strikes:
                    for r in ("C", "P"):
                        slot: dict[str, Any] = {}
                        meta = self._lookup_cached_opt_meta_locked(sym, exp, st, r, contracts_by_leg)
                        cid = int(meta.get("con_id") or 0)
                        if cid > 0:
                            slot["con_id"] = cid
                        if meta.get("min_tick"):
                            slot["min_tick"] = float(meta["min_tick"])
                        leg_slots[(st, r)] = slot
                        if reserved >= avail_lines:
                            slot["throttled"] = True
                            slot["error"] = "行情线预算受限"
                            continue
                        req = self._next_req()
                        c = self._build_opt_contract(
                            sym,
                            exp,
                            st,
                            r,
                            con_id=cid,
                            trading_class=str(meta.get("trading_class") or ""),
                        )
                        ev = threading.Event()
                        self._opt_oneshot_by_req[req] = {
                            "slot": slot,
                            "right": r,
                            "event": ev,
                            "gen": cur_gen,
                        }
                        req_specs.append(((st, r), req, c, slot, ev))
                        reserved += 1

            for (_leg, req, c, slot, _ev) in req_specs:
                if self._send("reqMktData", req, c, "100,101", False, False, []):
                    opened_reqs.append(req)
                else:
                    slot["throttled"] = True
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
                            has_bbo = float(sl.get("bid") or 0) > 0 and float(sl.get("ask") or 0) > 0
                            bbo_ans = bool(sl.get("bbo_answered"))
                            if not (has_bbo or bbo_ans):
                                all_bbo_or_err = False
                                all_greeks_or_err = False
                                break
                            if "delta" not in sl and "iv" not in sl:
                                all_greeks_or_err = False
                    if all_greeks_or_err:
                        break
                    if all_bbo_or_err:
                        if greeks_grace_deadline is None:
                            greeks_grace_deadline = min(deadline, time.monotonic() + 0.25)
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

    def option_chain_cached_quotes(
        self,
        symbol: str,
        expiry: str,
        strikes: list[float],
        *,
        owner: str = "",
        max_strikes: int = 16,
    ) -> dict[str, Any]:
        """纯内存只读快照（零 IB 请求、零阻塞等待），供只读 WS 推送泵安全调用。"""
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        cap = max(4, min(16, int(max_strikes or 16)))
        sliced = [round(float(s), 4) for s in (strikes or [])[:cap]]
        want_owner = str(owner or "").strip()
        key = (sym, exp)
        now = time.monotonic()
        with self._lock:
            active_owner = self._opt_pool_owner
            pool_live = bool(active_owner and self._opt_pool_touched and now - self._opt_pool_touched < 60.0)
            if pool_live and want_owner and want_owner != active_owner and self._opt_pool_key != key:
                return {
                    "rows": [],
                    "md_type": 0,
                    "owner": active_owner,
                    "owner_conflict": True,
                    "error": "",
                }
            if self._opt_pool_key != key:
                return {"rows": [], "md_type": 0, "owner": active_owner, "pool_missing": True, "error": ""}
            if self._opt_pool_by_req and (not want_owner or want_owner == active_owner or not active_owner):
                self._opt_pool_touched = now
                if not active_owner and want_owner:
                    self._opt_pool_owner = want_owner
                    active_owner = want_owner
            rows: list[dict[str, Any]] = []
            seen_mds: list[int] = []
            any_delayed = False
            missing_legs = 0
            for st in sliced:
                c_q = dict(self._opt_pool_quotes.get((st, "C")) or {})
                p_q = dict(self._opt_pool_quotes.get((st, "P")) or {})
                for r_key, sl in (("C", c_q), ("P", p_q)):
                    if (st, r_key) not in self._opt_pool_by_leg and not sl.get("throttled") and not sl.get("error"):
                        missing_legs += 1
                    if sl:
                        sl["quote_status"] = self._opt_leg_status(sl)
                        sl.setdefault("quote_at", "")
                        if sl.get("delayed"):
                            any_delayed = True
                        mv = int(sl.get("md_type") or 0)
                        if mv > 0:
                            seen_mds.append(mv)
                rows.append({"strike": st, "call": c_q, "put": p_q})
            md_type = 3 if (any_delayed or any(m in (3, 4) for m in seen_mds)) else (seen_mds[0] if seen_mds else 0)
            return {
                "rows": rows,
                "md_type": md_type,
                "owner": active_owner,
                "owner_conflict": False,
                "missing_legs": missing_legs,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "error": "",
            }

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
        ref_price: float = 0.0,
        contracts_by_leg: dict[tuple[float, str], dict[str, Any]] | None = None,
    ) -> dict:
        if not self.is_connected() or self._session is None:
            return {"rows": [], "md_type": 0, "error": "disconnected"}
        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        cap = max(4, min(16, int(max_strikes or 16)))
        sliced = [round(float(s), 4) for s in strikes[:cap]]
        if one_shot:
            return self._option_chain_oneshot(
                sym,
                exp,
                sliced,
                timeout=timeout,
                ref_price=ref_price,
                contracts_by_leg=contracts_by_leg,
            )

        want_owner = str(owner or "").strip()
        key = (sym, exp)
        now = time.monotonic()

        stale_reqs: list[int] = []
        with self._lock:
            pool_active = bool(self._opt_pool_owner and self._opt_pool_touched and now - self._opt_pool_touched < 60.0)
            # 严禁 takeover=False 时（含 owner=""）越权抢占或清空主视图活跃池！
            if not takeover and pool_active and want_owner != self._opt_pool_owner:
                if self._opt_pool_key == key:
                    rows_shared: list[dict[str, Any]] = []
                    seen_mds_s: list[int] = []
                    for st in sliced:
                        c_q = dict(self._opt_pool_quotes.get((st, "C")) or {})
                        p_q = dict(self._opt_pool_quotes.get((st, "P")) or {})
                        for sl in (c_q, p_q):
                            if sl:
                                sl["quote_status"] = self._opt_leg_status(sl)
                                mv = int(sl.get("md_type") or 0)
                                if mv > 0:
                                    seen_mds_s.append(mv)
                        rows_shared.append({"strike": st, "call": c_q, "put": p_q})
                    return {
                        "rows": rows_shared,
                        "md_type": seen_mds_s[0] if seen_mds_s else int(self._mkt_data_type or 0),
                        "owner": self._opt_pool_owner,
                        "owner_conflict": False,
                        "shared": True,
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "error": "",
                    }
                return {
                    "rows": [],
                    "md_type": int(self._mkt_data_type or 0),
                    "owner": self._opt_pool_owner,
                    "owner_conflict": True,
                    "error": "期权链行情当前被主视图占用",
                }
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

        emit_strikes = order_strikes_atm_outward(sliced, ref_price=ref_price)
        to_send: list[tuple[tuple[float, str], int, Any]] = []
        with self._lock:
            soft_limit = max(20, self._effective_mkt_line_cap_locked(now) - 5)
            for st in emit_strikes:
                for r in ("C", "P"):
                    leg = (st, r)
                    if leg in self._opt_pool_by_leg:
                        continue
                    slot = self._opt_pool_quotes.setdefault(leg, {})
                    meta = self._lookup_cached_opt_meta_locked(sym, exp, st, r, contracts_by_leg)
                    cid = int(meta.get("con_id") or 0)
                    if cid > 0:
                        slot["con_id"] = cid
                    if meta.get("min_tick"):
                        slot["min_tick"] = float(meta["min_tick"])
                    if self._used_market_lines_locked() >= soft_limit:
                        slot["throttled"] = True
                        slot["error"] = "行情线预算受限"
                        continue
                    req = self._next_req()
                    c = self._build_opt_contract(
                        sym,
                        exp,
                        st,
                        r,
                        con_id=cid,
                        trading_class=str(meta.get("trading_class") or ""),
                    )
                    slot.pop("throttled", None)
                    self._opt_pool_by_req[req] = leg
                    self._opt_pool_by_leg[leg] = req
                    to_send.append((leg, req, c))

        newly_opened = 0
        for leg, req, c in to_send:
            if self._send("reqMktData", req, c, "100,101", False, False, []):
                newly_opened += 1
            else:
                with self._lock:
                    self._opt_pool_by_req.pop(req, None)
                    if self._opt_pool_by_leg.get(leg) == req:
                        self._opt_pool_by_leg.pop(leg, None)
                    sl = self._opt_pool_quotes.setdefault(leg, {})
                    sl["throttled"] = True
                    sl.setdefault("error", "请求受限")

        if newly_opened > 0 and timeout > 0 and sliced:
            deadline = time.monotonic() + min(1.0, float(timeout))
            target_ready = max(1, len(sliced))
            while time.monotonic() < deadline:
                with self._lock:
                    ready = sum(
                        1
                        for st in sliced
                        for r in ("C", "P")
                        if (
                            ((self._opt_pool_quotes.get((st, r)) or {}).get("bid")
                             and (self._opt_pool_quotes.get((st, r)) or {}).get("ask"))
                            or (self._opt_pool_quotes.get((st, r)) or {}).get("bbo_answered")
                            or (self._opt_pool_quotes.get((st, r)) or {}).get("error")
                        )
                    )
                if ready >= target_ready:
                    break
                time.sleep(0.04)
        rows: list[dict[str, Any]] = []
        seen_mds: list[int] = []
        any_delayed = False
        with self._lock:
            for st in sliced:
                c_q = dict(self._opt_pool_quotes.get((st, "C")) or {})
                p_q = dict(self._opt_pool_quotes.get((st, "P")) or {})
                for sl in (c_q, p_q):
                    if sl:
                        sl["quote_status"] = self._opt_leg_status(sl)
                        sl.setdefault("quote_at", "")
                        if sl.get("delayed"):
                            any_delayed = True
                        mv = int(sl.get("md_type") or 0)
                        if mv > 0:
                            seen_mds.append(mv)
                rows.append({"strike": st, "call": c_q, "put": p_q})
            md_type = 3 if (any_delayed or any(m in (3, 4) for m in seen_mds)) else (seen_mds[0] if seen_mds else 0)
            active_owner = self._opt_pool_owner
        return {
            "rows": rows,
            "md_type": md_type,
            "owner": active_owner,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "error": "",
        }

    def option_range_batch_quotes(
        self,
        symbol: str,
        exp_list: list[tuple[str, int]],
        strikes_by_exp: dict[str, list[float]],
        *,
        right_filter: str | None = None,
        spot: float = 0.0,
        timeout_per_exp: float = 1.5,
    ) -> dict[str, Any]:
        """高低点选权专用独立批量通道：零触碰前台 UI 期权池，优先复用已有腿，按 right_filter 减半开流。"""
        if not self.is_connected() or self._session is None:
            return {"ok": False, "snapshots": [], "requested_legs": 0, "admitted_legs": 0, "error": "disconnected"}
        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        rf = str(right_filter or "").strip().upper()
        if rf in {"C", "CALL"}:
            rights: tuple[str, ...] = ("C",)
        elif rf in {"P", "PUT"}:
            rights = ("P",)
        else:
            rights = ("C", "P")

        snapshots: list[dict[str, Any]] = []
        requested_legs = 0
        admitted_legs = 0
        reused_legs = 0

        for exp_str, dte in exp_list:
            exp = str(exp_str or "").replace("-", "").strip()
            raw_strikes = [round(float(s), 4) for s in (strikes_by_exp.get(exp_str) or strikes_by_exp.get(exp) or [])]
            emit_strikes = order_strikes_atm_outward(raw_strikes, ref_price=spot)
            leg_slots: dict[tuple[float, str], dict[str, Any]] = {}
            req_specs: list[tuple[tuple[float, str], int, Any, dict[str, Any], threading.Event]] = []
            opened_reqs: list[int] = []
            now_alloc = time.monotonic()

            try:
                with self._lock:
                    cur_gen = int(getattr(self, "_connect_gen", 0))
                    soft_limit = self._effective_mkt_line_cap_locked(now_alloc)
                    pool_same = self._opt_pool_key == (sym, exp)
                    for st in emit_strikes:
                        for r in rights:
                            requested_legs += 1
                            if pool_same:
                                cached_q = self._opt_pool_quotes.get((st, r))
                                if cached_q and (float(cached_q.get("bid") or 0) > 0 or float(cached_q.get("ask") or 0) > 0 or float(cached_q.get("last") or 0) > 0):
                                    leg_slots[(st, r)] = dict(cached_q)
                                    reused_legs += 1
                                    admitted_legs += 1
                                    continue
                            slot: dict[str, Any] = {}
                            leg_slots[(st, r)] = slot
                            if self._used_market_lines_locked() >= soft_limit:
                                slot["throttled"] = True
                                slot["error"] = "行情线预算受限"
                                continue
                            meta = self._lookup_cached_opt_meta_locked(sym, exp, st, r)
                            cid = int(meta.get("con_id") or 0)
                            if cid > 0:
                                slot["con_id"] = cid
                            req = self._next_req()
                            c = self._build_opt_contract(
                                sym,
                                exp,
                                st,
                                r,
                                con_id=cid,
                                trading_class=str(meta.get("trading_class") or ""),
                            )
                            ev = threading.Event()
                            self._opt_batch_by_req[req] = {"slot": slot, "right": r, "event": ev, "gen": cur_gen}
                            req_specs.append(((st, r), req, c, slot, ev))

                for (_leg, req, c, slot, _ev) in req_specs:
                    if self._send("reqMktData", req, c, "100,101", False, False, []):
                        opened_reqs.append(req)
                        admitted_legs += 1
                    else:
                        slot["throttled"] = True
                        slot.setdefault("error", "请求受限")
                        with self._lock:
                            self._opt_batch_by_req.pop(req, None)

                if opened_reqs and timeout_per_exp > 0:
                    deadline = time.monotonic() + min(1.8, max(0.1, float(timeout_per_exp)))
                    grace_dl: float | None = None
                    while time.monotonic() < deadline:
                        if not self.is_connected() or int(getattr(self, "_connect_gen", 0)) != cur_gen:
                            break
                        with self._lock:
                            all_bbo = True
                            all_greeks = True
                            for rid in opened_reqs:
                                ent = self._opt_batch_by_req.get(rid)
                                if ent is None:
                                    continue
                                sl = ent["slot"]
                                if sl.get("error"):
                                    continue
                                if not ((float(sl.get("bid") or 0) > 0 and float(sl.get("ask") or 0) > 0) or sl.get("bbo_answered")):
                                    all_bbo = False
                                    all_greeks = False
                                    break
                                if "delta" not in sl and "iv" not in sl:
                                    all_greeks = False
                        if all_greeks:
                            break
                        if all_bbo:
                            if grace_dl is None:
                                grace_dl = min(deadline, time.monotonic() + 0.2)
                            if time.monotonic() >= grace_dl:
                                break
                        time.sleep(0.04)

                rows_out: list[dict[str, Any]] = []
                with self._lock:
                    for st in raw_strikes:
                        c_q = dict(leg_slots.get((st, "C")) or {})
                        p_q = dict(leg_slots.get((st, "P")) or {})
                        for sl in (c_q, p_q):
                            if sl:
                                sl["quote_status"] = self._opt_leg_status(sl)
                        rows_out.append({"strike": st, "call": c_q, "put": p_q})
                snapshots.append({"expiry": exp_str, "dte": dte, "rows": rows_out})
            finally:
                now_clean = time.monotonic()
                spec_rids = {item[1] for item in req_specs}
                with self._lock:
                    for rid in spec_rids:
                        self._opt_batch_by_req.pop(rid, None)
                    if opened_reqs:
                        self._retire_opt_reqs_locked(opened_reqs, now_clean)
                if opened_reqs:
                    self._cancel_opt_reqs(opened_reqs, now=now_clean)

        return {
            "ok": True,
            "snapshots": snapshots,
            "requested_legs": requested_legs,
            "admitted_legs": admitted_legs,
            "reused_legs": reused_legs,
            "error": "",
        }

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
                soft_limit = self._effective_mkt_line_cap_locked()
                if self._used_market_lines_locked() >= soft_limit:
                    res = {
                        "ok": False,
                        "quote": {},
                        "md_type": 0,
                        "source": "oneshot",
                        "quote_at": "",
                        "quote_status": "throttled",
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "error": "当前行情线预算已满，请稍后刷新",
                    }
                    sf_box["result"] = res
                    return res
                cur_gen = int(getattr(self, "_connect_gen", 0))
                req = self._next_req()
                ev = threading.Event()
                self._opt_oneshot_by_req[req] = {"slot": slot, "right": r, "event": ev, "gen": cur_gen}
            c = self._build_opt_contract(sym, exp, st, r, con_id=int(con_id or 0))
            if self._send("reqMktData", req, c, "100,101", False, False, []):
                opened_req = req
                deadline = time.monotonic() + min(1.5, max(0.1, float(timeout)))
                greeks_grace_deadline: float | None = None
                while time.monotonic() < deadline:
                    if not self.is_connected() or int(getattr(self, "_connect_gen", 0)) != cur_gen:
                        break
                    with self._lock:
                        has_err = bool(slot.get("error"))
                        has_bbo = (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0) or bool(slot.get("bbo_answered"))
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
                slot["throttled"] = True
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
        want_cid = int(con_id or 0)
        with self._lock:
            if self._opt_pool_key == (sym, exp) and (st, r) in self._opt_pool_by_leg:
                raw_slot = self._opt_pool_quotes.get((st, r)) or {}
                slot_cid = int(raw_slot.get("con_id") or 0)
                if want_cid <= 0 or (slot_cid > 0 and slot_cid == want_cid):
                    self._opt_pool_touched = now
                    slot = dict(raw_slot)
                    md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 0))
                    return {"ok": True, "quote": slot, "md_type": md, "source": "chain_pool", "error": str(slot.get("error") or "")}

        if one_shot:
            return self._option_single_oneshot(sym, exp, st, r, con_id=want_cid, timeout=max(1.2, float(timeout)))

        sleg = (sym, exp, st, r, want_cid)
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
            c = self._build_opt_contract(sym, exp, st, r, con_id=want_cid)
            with self._lock:
                self._opt_single_by_req[req] = sleg
                self._opt_single_by_leg[sleg] = req
                slot_init = self._opt_single_quotes.setdefault(sleg, {})
                if want_cid > 0:
                    slot_init["con_id"] = want_cid
            if self._send("reqMktData", req, c, "100,101", False, False, [], now=now):
                if timeout > 0:
                    deadline = time.monotonic() + float(timeout)
                    while time.monotonic() < deadline:
                        with self._lock:
                            slot = self._opt_single_quotes.get(sleg) or {}
                            if slot.get("error") or (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0) or slot.get("bbo_answered") or float(slot.get("last") or 0) > 0:
                                break
                        time.sleep(0.05)
            else:
                with self._lock:
                    self._opt_single_by_req.pop(req, None)
                    self._opt_single_by_leg.pop(sleg, None)

        with self._lock:
            slot = dict(self._opt_single_quotes.get(sleg) or {})
            md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 0))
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
        guard_fn = getattr(self, "_mkt_sub_guard_lock", None)
        with (guard_fn() if callable(guard_fn) else self._lock):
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
                    with self._lock:
                        self._iv_extra.pop(symbol, None)
                        if self._req_symbols.get(req_id) == symbol:
                            self._req_symbols.pop(req_id, None)
                        self._degraded_mkt_reqs.discard(int(req_id))
            for symbol, pos in held.items():
                if symbol in have or symbol in self._iv_extra:
                    continue
                with self._lock:
                    if symbol in set(self._req_symbols.values()) or symbol in self._iv_extra:
                        continue
                    req_id = self._next_req()
                    self._req_symbols[req_id] = symbol
                    self._iv_extra[symbol] = req_id
                    if self._is_us_mkt_degraded_locked():
                        self._degraded_mkt_reqs.add(int(req_id))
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
                iv_sent = False
                try:
                    iv_sent = bool(self._send("reqMktData", req_id, c, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=now))
                finally:
                    if not iv_sent:
                        with self._lock:
                            if self._iv_extra.get(symbol) == req_id:
                                self._iv_extra.pop(symbol, None)
                            if self._req_symbols.get(req_id) == symbol:
                                self._req_symbols.pop(req_id, None)
                            self._degraded_mkt_reqs.discard(int(req_id))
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
