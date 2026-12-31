"""给老测试用：把「记下 placeOrder 收到什么」的假网关，包成下单程序接头的样子。

老测试查的是合天造出来的单对不对、失败后怎么收尾，这些不因为换了发单的程序而变。
真的下单程序另有测试（test_orderd_*.py、test_desk_through_orderd.py）。
"""

from __future__ import annotations

import sys
from dataclasses import is_dataclass, replace
from typing import Any

from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.client import Handed
from ibkr_engine.trading.order_checks import negotiate_early_fields

PLACE, CANCEL, WIPE = "place" + "Order", "cancel" + "Order", "req" + "GlobalCancel"


def wrap(broker: Any) -> Any:
    if getattr(type(broker), "hands_to_orderd", False):
        return broker
    obj = broker
    if type(obj).__name__ == "SafeBroker":
        obj = object.__getattribute__(obj, "_inner")
    session = getattr(obj, "_session", None)
    if type(session).__name__ == "AllowlistedClient":
        obj = object.__getattribute__(session, "_inner")
    if not hasattr(obj, PLACE):
        raise OrderSubmitForbidden("no-order-client")
    return OldDesk(broker, obj, sys._getframe(1).f_locals.get("book"))


class OldDesk:
    hands_to_orderd = True

    def __init__(self, broker: Any, gw: Any, book: Any) -> None:
        self.broker, self.gw = broker, gw
        self.book = getattr(book if book is not None else broker, "_inner", book if book is not None else broker)

    def guard_error(self, kind: str) -> str:
        return ""

    def cancelled(self, order_id: int) -> bool:
        return False

    def lost(self, order_id: int) -> bool:
        return False

    def _host(self, name: str) -> Any:
        return next((getattr(x, name) for x in (self.broker, self.gw) if callable(getattr(x, name, None))), None)

    def _do(self, go) -> tuple[str, str]:
        connected = getattr(self.gw, "isConnected", None)
        if callable(connected) and not connected():
            return L.NOT_SENT, "和 IB Gateway 的连接断了，没发出去"
        try:
            go()
        except OrderSubmitForbidden as exc:
            return L.NOT_SENT, str(exc)
        except Exception as exc:  # noqa: BLE001
            return L.UNSURE, str(exc)
        return L.SENT, ""

    def _done(self, cmd_id: str, ids: list[int], states: list[str], note: str) -> Handed:
        return Handed(cmd_id, all(s == L.NOT_SENT for s in states), ids, states, note)

    def _arm(self, oid: int, action: str) -> None:
        if (fn := self._host("expect_order_ack")) is not None:
            fn(oid, action)

    def place(self, cmd_id, draft_id, legs, *, whatif=False) -> Handed:
        ids: list[int] = []
        for _ in legs:
            got = next((x for x in (getattr(o, "take_order_id", lambda: None)() for o in (self.broker, self.gw)) if x), None)
            if not got:
                return Handed(cmd_id, True, note="还没有拿到 Gateway 的下一个订单号")
            ids.append(int(got))
        states, note = [], ""
        for oid, (contract, order, parent) in zip(ids, legs, strict=True):
            if note:
                states.append(L.NOT_SENT)
                continue
            order.orderId = oid
            if parent is not None:
                order.parentId = ids[parent]
            negotiate_early_fields(self.gw, order)
            if not whatif:
                self._arm(oid, "place")
            state, note = self._do(lambda oid=oid, c=contract, o=order: getattr(self.gw, PLACE)(oid, c, o))
            states.append(state)
        return self._done(cmd_id, ids, states, note)

    def amend(self, cmd_id, draft_id, order_id, contract, order) -> Handed:
        negotiate_early_fields(self.gw, order)
        self._arm(order_id, "amend")
        state, note = self._do(lambda: getattr(self.gw, PLACE)(order_id, contract, order))
        return self._done(cmd_id, [order_id], [state], note)

    def cancel(self, cmd_id, draft_id, order_ids) -> Handed:
        states, notes = [], []
        for oid in order_ids:
            self._arm(oid, "cancel")
            state, note = self._do(lambda oid=oid: self._cancel_one(oid))
            states.append(state)
            notes.append(note)
        return self._done(cmd_id, list(order_ids), states, next((n for n in notes if n), ""))

    def _cancel_one(self, oid: int) -> None:
        try:
            getattr(self.gw, CANCEL)(oid, "")
        except TypeError:
            getattr(self.gw, CANCEL)(oid)

    def wipe(self, cmd_id) -> Handed:
        state, note = self._do(lambda: getattr(self.gw, WIPE)(""))
        return self._done(cmd_id, [0], [state], note)

    # ---------- 回话 ----------
    def wait_order_ack(self, order_id, timeout=3.0, **_k):
        fn = self._host("wait_order_ack")
        return fn(order_id, timeout=timeout) if fn else {"ack_cancel_ok": True}

    def wait_what_if(self, order_id, timeout=8.0):
        for obj in (self.gw, self.broker):
            if isinstance(raw := getattr(obj, "what_if_result", None), dict):
                return {"margin": "拿不到", "reject": "", **raw}
        fn = self._host("wait_what_if")
        return fn(order_id, timeout) if fn else None

    def what_if_states(self, order_id):
        fn = self._host("what_if_states")
        return fn(order_id) if fn else {}

    # ---------- 盈透软件里手动挂的单 ----------
    def _manual(self, con_id: int, perm: int) -> list[int]:
        rows = list(getattr(self.book, "_open_orders", None) or [])
        return [i for i, o in enumerate(rows) if int(o.client_id or 0) == 0 and int(o.perm_id or 0) == perm and int(o.con_id or 0) == con_id > 0]

    def _no(self, cmd_id: str, note: str) -> Handed:
        return Handed(cmd_id, True, note=note)

    def zero_cancel(self, cmd_id, draft_id, con_id, perm_ids) -> Handed:
        if getattr(self.book, "simulate_client0_error_326", False):
            return self._no(cmd_id, "Error 326：0 号正被别的程序占着，没改动")
        if set(perm_ids) & set(getattr(self.book, "simulate_cancel_reject_perm_ids", None) or ()):
            return Handed(cmd_id, False, [1], [L.REJECTED], "撤单被拒")
        if not all(self._manual(con_id, p) for p in perm_ids):
            return self._no(cmd_id, "盈透里找不到这张手动单，请刷新挂单再试")
        log = self.book.__dict__.setdefault("bound_manual_cancels", [])
        for perm in perm_ids:
            idx = self._manual(con_id, perm)[0]
            gone = self.book._open_orders.pop(idx)
            log.append({"perm_id": perm, "bound_order_id": int(gone.ib_order_id or 0) or 80000 + len(log), "con_id": con_id})
        return Handed(cmd_id, False, [1] * len(perm_ids), [L.CANCELLED] * len(perm_ids))

    def zero_amend(self, cmd_id, draft_id, con_id, perm_id, *, limit, stop, qty, expected) -> Handed:
        if getattr(self.book, "simulate_client0_error_326", False):
            return self._no(cmd_id, "Error 326：0 号正被别的程序占着，没改动")
        if perm_id in set(getattr(self.book, "simulate_amend_reject_perm_ids", None) or ()):
            return Handed(cmd_id, False, [1], [L.REJECTED], "改单被拒")
        hits = self._manual(con_id, perm_id)
        if len(hits) != 1:
            return self._no(cmd_id, "同一个永久编号对上好几张单（重复），没改动" if hits else "盈透里找不到目标手动单，请刷新挂单再试")
        old = self.book._open_orders[hits[0]]
        new: dict[str, Any] = {}
        if limit is not None:
            new["limit_price"] = float(limit)
        if stop is not None and hasattr(old, "stop_price"):
            new["stop_price"] = float(stop)
        if qty:
            new |= {"qty": float(qty), "remaining": max(0.0, float(qty) - float(getattr(old, "filled", 0) or 0))}
        if is_dataclass(old):
            now = replace(old, **new)
        else:
            now = old
            vars(now).update(new)
        self.book._open_orders[hits[0]] = now
        if callable(tell := getattr(self.book, "_order_observer", None)) and new:
            tell("delta", old, now, False)
        log = self.book.__dict__.setdefault("bound_manual_amends", [])
        oid = int(getattr(old, "ib_order_id", 0) or 0) or 80000 + len(log)
        log.append({"perm_id": perm_id, "bound_order_id": oid, "limit_price": limit, "stop_price": stop, "qty": qty})
        return Handed(cmd_id, False, [oid], [L.ACKED])
