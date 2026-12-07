"""IbapiBroker What-If 保证金预览、订单号分配与合约查询 Mixin。"""

from __future__ import annotations

import math
import threading
from typing import Any


class IbapiWhatIfContractsMixin:
    def note_next_valid_id(self, order_id: int) -> None:
        """只往大了调。重连时 Gateway 给了更大的号才覆盖。"""
        with self._lock:
            if self._next_order_id is None or int(order_id) > self._next_order_id:
                self._next_order_id = int(order_id)

    def take_order_id(self) -> int | None:
        with self._lock:
            if self._next_order_id is None:
                return None
            current = self._next_order_id
            self._next_order_id += 1
            return current

    def expect_what_if(self, order_id: int) -> None:
        with self._lock:
            self._whatif_events.setdefault(int(order_id), threading.Event())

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
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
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
