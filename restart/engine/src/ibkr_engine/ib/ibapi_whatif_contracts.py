"""IbapiBroker What-If 保证金预览、订单号分配与合约查询 Mixin。"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Any

from ibkr_engine.trading.order_ack import (
    ERR_KIND_CANCEL_FAIL,
    ERR_KIND_CANCEL_OK,
    ERR_KIND_CANCELLED,
    classify_order_error,
)

log = logging.getLogger("ibkr_engine.ib")
ORDER_ID_FLOOR_MAX_JUMP = 10000


class IbapiWhatIfContractsMixin:
    def set_order_id_floor(self, floor_id: int) -> None:
        """设置本地已用订单号下限，绝不在 Gateway 给出 nextValidId 前凭空赋号。"""
        val = int(floor_id or 0)
        if val <= 0:
            return
        with self._lock:
            cur_floor = int(getattr(self, "_order_id_floor", 0) or 0)
            if val > cur_floor:
                self._order_id_floor = val
                cur_floor = val
            if (
                self._next_order_id is not None
                and 0 < cur_floor - self._next_order_id <= ORDER_ID_FLOOR_MAX_JUMP
            ):
                self._next_order_id = cur_floor

    def set_order_id_floor_provider(self, provider: Any) -> None:
        """注册按 Gateway 候选号查询正常区间内本地已用单号下限的回调（免疫远端孤号污染）。"""
        with self._lock:
            self._order_id_floor_fn = provider
            current = self._next_order_id
        if current is not None and callable(provider):
            self.note_next_valid_id(current)

    def note_next_valid_id(self, order_id: int) -> None:
        """只往大了调；水位回调异常时 fail-closed 拒发未对齐订单号。"""
        candidate = int(order_id)
        with self._lock:
            floor_fn = getattr(self, "_order_id_floor_fn", None)
        provider_floor = 0
        if callable(floor_fn):
            try:
                provider_floor = int(floor_fn(candidate) or 0)
            except Exception as exc:
                log.error("读取本地订单号水位失败，拒绝推进 nextValidId=%s: %s", candidate, exc)
                with self._lock:
                    self._order_id_floor_failed = True
                return
        with self._lock:
            self._order_id_floor_failed = False
            if 0 < provider_floor - candidate <= ORDER_ID_FLOOR_MAX_JUMP + 1:
                candidate = provider_floor
            floor = int(getattr(self, "_order_id_floor", 0) or 0)
            if 0 < floor - candidate <= ORDER_ID_FLOOR_MAX_JUMP:
                candidate = floor
            if self._next_order_id is None or candidate > self._next_order_id:
                self._next_order_id = candidate

    def note_seen_order_id(self, order_id: int) -> None:
        """看到别的程序（自动交易）用过的单号：盈透要求新单号比它大，不然报 103 重复。"""
        with self._lock:
            after = int(order_id or 0) + 1
            if self._next_order_id is not None and 0 < after - self._next_order_id <= ORDER_ID_FLOOR_MAX_JUMP:
                self._next_order_id = after

    def take_order_id(self) -> int | None:
        with self._lock:
            if getattr(self, "_order_id_floor_failed", False) or self._next_order_id is None:
                return None
            current = self._next_order_id
            self._next_order_id += 1
            return current

    def expect_what_if(self, order_id: int) -> None:
        oid = int(order_id)
        with self._lock:
            self._whatif_events.setdefault(oid, threading.Event())
            wmap = getattr(self, "_whatif_warnings", None)
            if not isinstance(wmap, dict):
                self._whatif_warnings = {}

    def skip_whatif_cancel(self, order_id: int) -> bool:
        """真实 IB Gateway 下 whatIf=True 为纯试算问询，无需额外发送 cancelOrder（避免 10147 噪点）。"""
        return True

    def _handle_whatif_error(self, order_id: int, code: int, message: str) -> bool:
        oid = int(order_id or 0)
        if oid <= 0:
            return False
        kind = classify_order_error(int(code), str(message or ""), action="whatif")
        err_txt = f"{int(code)} {str(message or '').strip()}".strip()
        with self._lock:
            event = self._whatif_events.get(oid)
            if event is None:
                return False
            if (2000 <= int(code) < 10000 and kind != "warning") or kind == "info":
                return False
            wmap = getattr(self, "_whatif_warnings", None)
            if not isinstance(wmap, dict):
                wmap = {}
                self._whatif_warnings = wmap
            if kind == "warning":
                bucket = wmap.setdefault(oid, [])
                if err_txt and err_txt not in bucket:
                    bucket.append(err_txt)
                return True
            warns = list(wmap.pop(oid, []))
            self._whatif_done[oid] = {
                "warnings": warns,
                "margin": "拿不到",
                "margin_states": {},
                "reject": err_txt or f"error {code}",
            }
            event.set()
            return True

    def wait_what_if(self, order_id: int, timeout: float = 8.0) -> dict[str, Any] | None:
        oid = int(order_id)
        try:
            with self._lock:
                done = self._whatif_done.get(oid)
                if done is not None:
                    return done
                event = self._whatif_events.setdefault(oid, threading.Event())
            event.wait(timeout)
            with self._lock:
                return self._whatif_done.get(oid)
        finally:
            with self._lock:
                self._whatif_events.pop(oid, None)
                self._whatif_done.pop(oid, None)
                wmap = getattr(self, "_whatif_warnings", None)
                if isinstance(wmap, dict):
                    wmap.pop(oid, None)

    def expect_order_ack(self, order_id: int, action: str = "place") -> None:
        oid = int(order_id)
        act = str(action or "place").strip().lower()
        with self._lock:
            waiters = getattr(self, "_order_ack_waiters", None)
            if not isinstance(waiters, dict):
                waiters = {}
                self._order_ack_waiters = waiters
            waiters[oid] = {
                "action": act,
                "cond": threading.Condition(self._lock),
                "statuses": [],
                "warnings": [],
                "errors": [],
                "observed": {},
                "hard_reject": "",
                "ack_cancel_ok": False,
                "ack_cancel_fail": "",
                "accepted": False,
                "accepted_at": None,
                "created_at": time.monotonic(),
            }

    def clear_order_ack(self, order_id: int) -> None:
        oid = int(order_id or 0)
        if oid <= 0:
            return
        with self._lock:
            waiters = getattr(self, "_order_ack_waiters", None)
            if isinstance(waiters, dict):
                waiters.pop(oid, None)

    def _note_order_ack_status(
        self,
        order_id: int,
        *,
        client_id: int,
        status: str,
        limit_price: float | None = None,
        aux_price: float | None = None,
        qty: float | None = None,
    ) -> None:
        oid = int(order_id or 0)
        if oid <= 0 or client_id not in (0, int(self.cfg.ib_client_id)):  # 别的程序的同号单，不是这张的回话
            return
        st = str(status or "").strip()
        with self._lock:
            waiters = getattr(self, "_order_ack_waiters", None)
            if not isinstance(waiters, dict):
                return
            waiter = waiters.get(oid)
            if waiter is None:
                return
            if st:
                waiter["statuses"].append(st)
            obs = waiter["observed"]
            if st:
                obs["status"] = st
            if limit_price is not None and float(limit_price) > 0:
                obs["limit_price"] = float(limit_price)
            if aux_price is not None and float(aux_price) > 0:
                obs["aux_price"] = float(aux_price)
            if qty is not None and float(qty) > 0:
                obs["qty"] = float(qty)
            act = waiter["action"]
            cond = waiter["cond"]
            if act == "cancel":
                if st in {"Cancelled", "ApiCancelled"}:
                    waiter["ack_cancel_ok"] = True
                    cond.notify_all()
                elif st == "Filled":
                    waiter["ack_cancel_fail"] = "委托已成交，无法撤单"
                    cond.notify_all()
                return
            if st in {"Submitted", "Filled", "PreSubmitted"}:
                if not waiter["accepted"]:
                    waiter["accepted"] = True
                    waiter["accepted_at"] = time.monotonic()
                cond.notify_all()
            elif st in {"Cancelled", "ApiCancelled"}:
                if not waiter["hard_reject"]:
                    waiter["hard_reject"] = "委托已被 IBKR 撤消/拒绝"
                cond.notify_all()

    def _note_order_ack_error(self, order_id: int, code: int, message: str) -> bool:
        oid = int(order_id or 0)
        if oid <= 0:
            return False
        err_txt = f"{int(code)} {str(message or '').strip()}".strip()
        with self._lock:
            waiters = getattr(self, "_order_ack_waiters", None)
            if not isinstance(waiters, dict):
                return False
            waiter = waiters.get(oid)
            if waiter is None:
                return False
            kind = classify_order_error(int(code), str(message or ""), action=waiter["action"])
            if (2000 <= int(code) < 10000 and kind != "warning") or kind == "info":
                return False
            waiter["errors"].append({"code": int(code), "message": str(message or ""), "kind": kind})
            cond = waiter["cond"]
            if kind == "warning":
                if err_txt and err_txt not in waiter["warnings"]:
                    waiter["warnings"].append(err_txt)
                return True
            if kind == ERR_KIND_CANCEL_OK:
                waiter["ack_cancel_ok"] = True
                cond.notify_all()
                return True
            if kind == ERR_KIND_CANCEL_FAIL:
                waiter["ack_cancel_fail"] = err_txt or f"error {code}"
                cond.notify_all()
                return True
            if kind in {"reject", ERR_KIND_CANCELLED}:
                if not waiter["hard_reject"]:
                    waiter["hard_reject"] = err_txt or f"error {code}"
                cond.notify_all()
                return True
            return False

    def wait_order_ack(self, order_id: int, timeout: float = 3.0, grace_sec: float = 0.35) -> dict[str, Any] | None:
        """等待 IBKR 对单笔报单/改单/撤单的首次真实回执（带宽限窗口捕获 PreSubmitted->201 竞态）。"""
        oid = int(order_id or 0)
        if oid <= 0:
            return None
        deadline = time.monotonic() + max(0.05, float(timeout or 3.0))
        with self._lock:
            waiters = getattr(self, "_order_ack_waiters", None)
            if not isinstance(waiters, dict) or oid not in waiters:
                return None
            waiter = waiters[oid]
            cond = waiter["cond"]
            try:
                while True:
                    if waiter["hard_reject"] or waiter["ack_cancel_fail"] or waiter["ack_cancel_ok"]:
                        break
                    obs_status = str((waiter["observed"] or {}).get("status") or "")
                    if waiter["accepted"]:
                        if obs_status == "Filled":
                            break
                        acc_at = float(waiter["accepted_at"] or waiter["created_at"])
                        grace_rem = acc_at + max(0.0, float(grace_sec or 0.0)) - time.monotonic()
                        rem = deadline - time.monotonic()
                        wait_for = min(rem, grace_rem)
                        if wait_for <= 0:
                            break
                        cond.wait(wait_for)
                        continue
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        break
                    cond.wait(rem)
                return {
                    "action": waiter["action"],
                    "accepted": bool(waiter["accepted"] and not waiter["hard_reject"]),
                    "hard_reject": str(waiter["hard_reject"] or ""),
                    "ack_cancel_ok": bool(waiter["ack_cancel_ok"]),
                    "ack_cancel_fail": str(waiter["ack_cancel_fail"] or ""),
                    "warnings": list(waiter["warnings"]),
                    "errors": [dict(x) for x in waiter["errors"]],
                    "statuses": list(waiter["statuses"]),
                    "observed": dict(waiter["observed"]),
                    "timed_out": not bool(
                        waiter["accepted"]
                        or waiter["hard_reject"]
                        or waiter["ack_cancel_ok"]
                        or waiter["ack_cancel_fail"]
                    ),
                }
            finally:
                waiters.pop(oid, None)

    def note_order_message(self, order_id: int, text: str) -> None:
        """原样留下 IB 返回的警告或拒单说明，不改写、不丢。"""
        cleaned = (text or "").strip()
        if order_id <= 0 or not cleaned:
            return
        with self._lock:
            bucket = self._order_messages.setdefault(int(order_id), [])
            if cleaned not in bucket:
                bucket.append(cleaned)

    def order_warnings(self) -> dict[int, list[str]]:
        with self._lock:
            return {key: list(value) for key, value in self._order_messages.items()}

    def _store_what_if(self, order_id: int, order_state: Any) -> None:
        warnings: list[str] = []
        warn = str(getattr(order_state, "warningText", "") or "").strip()
        reject = str(getattr(order_state, "rejectReason", "") or "").strip()
        if warn:
            warnings.append(warn)

        def _clean_state_num(attr: str) -> str | None:
            value = getattr(order_state, attr, None)
            if value in (None, ""):
                return None
            sval = str(value).strip()
            if not sval or "1.7976931348623157" in sval:
                return None
            try:
                fval = float(sval)
                if not math.isfinite(fval) or abs(fval) >= 1e100:
                    return None
                return f"{fval:.2f}"
            except (TypeError, ValueError):
                return sval

        margin_states: dict[str, Any] = {}
        for key, b_attr, c_attr, a_attr in (
            ("init_margin", "initMarginBefore", "initMarginChange", "initMarginAfter"),
            ("maint_margin", "maintMarginBefore", "maintMarginChange", "maintMarginAfter"),
            ("equity_with_loan", "equityWithLoanBefore", "equityWithLoanChange", "equityWithLoanAfter"),
        ):
            before_v = _clean_state_num(b_attr)
            change_v = _clean_state_num(c_attr)
            after_v = _clean_state_num(a_attr)
            if any(v is not None for v in (before_v, change_v, after_v)):
                margin_states[key] = {"before": before_v, "change": change_v, "after": after_v}
        comm_v = _clean_state_num("commissionAndFees") or _clean_state_num("commission")
        if comm_v is not None:
            margin_states["commission"] = comm_v
        parts: list[str] = []
        for candidates in (
            (("初始保证金变化", "initMarginChange"), ("初始保证金(估)", "initMarginAfter")),
            (("维持保证金变化", "maintMarginChange"), ("维持保证金(估)", "maintMarginAfter")),
            (("佣金", "commissionAndFees"), ("佣金", "commission")),
        ):
            chosen_label = ""
            chosen = None
            for label, attr in candidates:
                chosen = _clean_state_num(attr)
                if chosen is not None:
                    chosen_label = label
                    break
            if chosen is not None:
                parts.append(f"{chosen_label} {chosen}")
        result = {
            "warnings": warnings,
            "margin": "；".join(parts) if parts else "拿不到",
            "margin_states": margin_states,
            "reject": reject,
        }
        with self._lock:
            wmap = getattr(self, "_whatif_warnings", None)
            if isinstance(wmap, dict):
                for w in wmap.pop(int(order_id), []):
                    if w not in warnings:
                        warnings.append(w)
            result["warnings"] = warnings
            self._whatif_done[int(order_id)] = result
            states_map = getattr(self, "_last_whatif_states", None)
            if isinstance(states_map, dict):
                states_map[int(order_id)] = dict(margin_states)
                if len(states_map) > 64:
                    for old_id in list(states_map.keys())[:-32]:
                        states_map.pop(old_id, None)
            if len(self._whatif_done) > 64:
                for old_id in list(self._whatif_done.keys())[:-32]:
                    self._whatif_done.pop(old_id, None)
                    self._whatif_events.pop(old_id, None)
            event = self._whatif_events.get(int(order_id))
            if event is not None:
                event.set()

    def what_if_states(self, order_id: int) -> dict[str, Any]:
        with self._lock:
            return dict(self._last_whatif_states.get(int(order_id)) or {})

    def contract_choices(self, symbol: str, timeout: float = 5.0) -> dict:
        """查一只股票的合约。多个结果都返回，不自动挑。没连上就 error=disconnected。"""
        if not self.is_connected() or self._session is None:
            return {"rows": [], "error": "disconnected"}
        from ibapi.contract import Contract

        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": "", "started_at": time.monotonic()}
        with self._lock:
            self._chat_contracts[req] = box
        contract = Contract()
        contract.symbol = (symbol or "").upper()
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        if not self._send("reqContractDetails", req, contract):
            with self._lock:
                self._chat_contracts.pop(req, None)
            return {"rows": [], "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._chat_contracts.pop(req, box)
        rows = list(done.get("rows") or [])
        if not rows:
            return {"rows": [], "error": str(done.get("error") or "empty")}
        return {"rows": rows, "error": ""}

    def _chat_contract_row(self, req_id: int, details: Any) -> None:
        contract = getattr(details, "contract", None)
        raw_exchs = [tok.strip().upper() for tok in str(getattr(details, "validExchanges", "") or "").split(",")]
        raw_rules = [tok.strip() for tok in str(getattr(details, "marketRuleIds", "") or "").split(",")]
        rule_by_exch: dict[str, int] = {}
        rule_ids: list[int] = []
        for idx, tok in enumerate(raw_rules):
            if tok.isdigit():
                rid = int(tok)
                if idx < len(raw_exchs) and raw_exchs[idx]:
                    rule_by_exch[raw_exchs[idx]] = rid
                if rid not in rule_ids:
                    rule_ids.append(rid)
        smart_rule_id = rule_by_exch.get("SMART") or (rule_ids[0] if rule_ids else 0)
        if smart_rule_id:
            rule_ids = [smart_rule_id] + [r for r in rule_ids if r != smart_rule_id]
        row = {
            "con_id": int(getattr(contract, "conId", 0) or 0),
            "symbol": str(getattr(contract, "symbol", "") or ""),
            "currency": str(getattr(contract, "currency", "") or ""),
            "primary_exchange": str(getattr(contract, "primaryExchange", "") or ""),
            "sec_type": str(getattr(contract, "secType", "") or "STK"),
            "expiry": str(getattr(contract, "lastTradeDateOrContractMonth", "") or ""),
            "strike": float(getattr(contract, "strike", 0) or 0),
            "right": str(getattr(contract, "right", "") or ""),
            "multiplier": int(float(getattr(contract, "multiplier", 1) or 1)),
            "trading_class": str(getattr(contract, "tradingClass", "") or ""),
            "local_symbol": str(getattr(contract, "localSymbol", "") or ""),
            "long_name": str(getattr(details, "longName", "") or ""),
            "stock_type": str(getattr(details, "stockType", "") or ""),
            "min_tick": float(getattr(details, "minTick", 0) or 0) or 0.01,
            "smart_rule_id": smart_rule_id,
            "rule_by_exch": rule_by_exch,
            "market_rule_ids": rule_ids,
        }
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return
            max_rows = int(box.get("max_rows") or 0)
            if max_rows > 0 and len(box["rows"]) >= max_rows:
                box["overflow"] = True
                box["event"].set()
                return
            box["rows"].append(row)

    def _chat_contract_end(self, req_id: int) -> None:
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return
            box["ended"] = True
            if (
                box.get("rows")
                and not box.get("error")
                and self._secdef_farm_down_since is not None
                and float(box.get("started_at") or 0.0) >= self._secdef_farm_down_since
            ):
                self._secdef_farm_down_since = None
                self.monitor.clear_alarm("farm-down-2157")
            box["event"].set()

    def _chat_contract_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error_code"] = int(code)
            box["error"] = "empty"
            box["event"].set()
            return True
