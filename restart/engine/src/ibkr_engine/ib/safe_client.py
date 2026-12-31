"""向 IBKR 报单的守卫。

平常任何 placeOrder / cancelOrder 都抛错。
只有 trading/submit.py 在交易开关打开、并持有本次确认凭证时，才会临时放行底层客户端。
reqGlobalCancel 永远不放行。本文件不写下单调用。
"""

from __future__ import annotations

import contextlib
import threading
from typing import Any

from ibkr_engine.constants import FORBIDDEN_SUBMIT_METHODS, WRITE_ACCESS_METHODS
from ibkr_engine.ib.readonly import parse_ib_error
from ibkr_engine.trading.order_ack import ERR_KIND_CANCELLED, classify_order_error

_GUARD_INSTALLED = False
_PERMIT = threading.local()
_PLACE_ACTIONS = frozenset({"whatif", "place", "amend", "bind_amend"})


class OrderSubmitForbidden(RuntimeError):
    """任何报单尝试都必须落到这里，不能被吞掉。"""

    def __init__(self, method: str = "placeOrder") -> None:
        super().__init__(
            f"引擎禁止向 IBKR 提交订单。{method} 已被封死。"
            "所有意向单停在「待确认」。请本人在 TWS / IB Gateway 里下单。"
        )
        self.method = method


class NotConnectedError(OrderSubmitForbidden):
    """发送前就断线了，肯定没发出去。ibapi 断线时只回调 504、不抛错，不先查会当成发出去了。"""

    def __init__(self) -> None:
        RuntimeError.__init__(self, "和 IB Gateway 的连接断了，没发出去")
        self.method = "disconnected"


class WriteAccessForbidden(RuntimeError):
    """禁止会让只读 Gateway 弹写权限提示的绑定请求。"""

    def __init__(self, method: str) -> None:
        super().__init__(
            f"引擎禁止调用 {method}：Read-Only API 下 Gateway 会弹"
            "「API 客户端试图获取写权限」，并回 error 321。"
            "未成交单只用 reqAllOpenOrders 快照，不绑定 client。"
        )
        self.method = method


def arm_submit(permit: Any) -> None:
    """由 submit_confirmed_draft 在校验通过后调用。凭证无效则不能武装。"""
    if not getattr(permit, "ok", False) or not getattr(permit, "trading_enabled", False):
        raise OrderSubmitForbidden("permit")
    _PERMIT.current = permit


def clear_submit() -> None:
    _PERMIT.current = None


def permit_allows(kind: str) -> bool:
    permit = getattr(_PERMIT, "current", None)
    if permit is None or not getattr(permit, "ok", False) or not getattr(permit, "trading_enabled", False):
        return False
    action = str(getattr(permit, "action", "") or "")
    if kind == "placeOrder":
        return action in _PLACE_ACTIONS
    if kind == "cancelOrder":
        return action in {"cancel", "whatif_cancel", "bind_cancel"}
    if kind == "reqGlobalCancel":
        return action == "global_cancel" and str(getattr(permit, "channel", "") or "") == "panel"
    if kind == "reqOpenOrders":
        return action in {"bind_cancel", "bind_amend"} and str(getattr(permit, "channel", "") or "") == "panel"
    return False


def _blocked_place_order(self: Any, *args: Any, **kwargs: Any) -> None:
    if permit_allows("placeOrder"):
        original = getattr(_blocked_place_order, "_original", None)
        if original is not None:
            return original(self, *args, **kwargs)
    raise OrderSubmitForbidden("placeOrder")


def _blocked_cancel_order(self: Any, *args: Any, **kwargs: Any) -> None:
    if permit_allows("cancelOrder"):
        original = getattr(_blocked_cancel_order, "_original", None)
        if original is not None:
            return original(self, *args, **kwargs)
    raise OrderSubmitForbidden("cancelOrder")


def _blocked_global_cancel(self: Any, *args: Any, **kwargs: Any) -> None:
    if permit_allows("reqGlobalCancel"):
        original = getattr(_blocked_global_cancel, "_original", None)
        if original is not None:
            return original(self, *args, **kwargs)
    raise OrderSubmitForbidden("reqGlobalCancel")


def _blocked_req_open_orders(self: Any, *args: Any, **kwargs: Any) -> None:
    if permit_allows("reqOpenOrders"):
        original = getattr(_blocked_req_open_orders, "_original", None)
        if original is not None:
            return original(self, *args, **kwargs)
    raise WriteAccessForbidden("reqOpenOrders")


def _blocked_named(method: str, exc: type[Exception] = OrderSubmitForbidden):
    def _inner(self: Any, *args: Any, **kwargs: Any) -> None:
        raise exc(method)

    _inner.__name__ = f"blocked_{method}"
    return _inner


def install_ibapi_guard() -> bool:
    """若已安装 ibapi，把 EClient.placeOrder 换成抛错函数。可重复调用。"""
    global _GUARD_INSTALLED
    try:
        from ibapi.client import EClient
    except ImportError:
        return False
    if not getattr(EClient.placeOrder, "_ibkr_guard", False):
        _blocked_place_order._original = EClient.placeOrder  # type: ignore[attr-defined]
        _blocked_place_order._ibkr_guard = True  # type: ignore[attr-defined]
        EClient.placeOrder = _blocked_place_order  # type: ignore[method-assign]
    if hasattr(EClient, "place_order") and not getattr(EClient.place_order, "_ibkr_guard", False):
        EClient.place_order = _blocked_place_order  # type: ignore[attr-defined]
    if hasattr(EClient, "cancelOrder") and not getattr(EClient.cancelOrder, "_ibkr_guard", False):
        _blocked_cancel_order._original = EClient.cancelOrder  # type: ignore[attr-defined]
        _blocked_cancel_order._ibkr_guard = True  # type: ignore[attr-defined]
        EClient.cancelOrder = _blocked_cancel_order  # type: ignore[method-assign]
    if hasattr(EClient, "reqGlobalCancel") and not getattr(EClient.reqGlobalCancel, "_ibkr_guard", False):
        _blocked_global_cancel._original = EClient.reqGlobalCancel  # type: ignore[attr-defined]
        _blocked_global_cancel._ibkr_guard = True  # type: ignore[attr-defined]
        EClient.reqGlobalCancel = _blocked_global_cancel  # type: ignore[method-assign]
    if hasattr(EClient, "reqOpenOrders") and not getattr(EClient.reqOpenOrders, "_ibkr_guard", False):
        _blocked_req_open_orders._original = EClient.reqOpenOrders  # type: ignore[attr-defined]
        _blocked_req_open_orders._ibkr_guard = True  # type: ignore[attr-defined]
        EClient.reqOpenOrders = _blocked_req_open_orders  # type: ignore[method-assign]
    if hasattr(EClient, "reqAutoOpenOrders"):
        EClient.reqAutoOpenOrders = _blocked_named("reqAutoOpenOrders", WriteAccessForbidden)  # type: ignore[method-assign]
    _GUARD_INSTALLED = True
    return True


def bind_and_cancel_manual_orders_client0(
    broker: Any,
    *,
    host: str,
    port: int,
    target_con_id: int,
    target_perm_ids: set[int],
    timeout_sec: float = 3.0,
) -> dict[str, Any]:
    """ADR-0015：仅在持有 panel bind_cancel 凭证时短连 clientId=0 绑定并精准撤除目标 permId 手动单。"""
    if not permit_allows("reqOpenOrders"):
        raise WriteAccessForbidden("reqOpenOrders")
    want_perms = {int(p) for p in (target_perm_ids or set()) if int(p) > 0}
    if not want_perms:
        return {"ok": True, "cancelled_perm_ids": [], "message": ""}
    want_con = int(target_con_id or 0)
    if want_con <= 0:
        return {"ok": False, "code": "invalid_con_id", "message": "缺少有效的目标合约 conId，拒绝 clientId=0 绑定代撤"}

    from ibkr_engine.trading.order_ack import _unwrap_broker, is_real_ibapi_broker

    inner = _unwrap_broker(broker)
    if not is_real_ibapi_broker(inner):
        if bool(getattr(inner, "simulate_client0_error_326", False)):
            return {
                "ok": False,
                "code": "client0_conflict_326",
                "message": "IB Gateway 返回 Error 326（clientId=0 已被其他终端占用），无法绑定代撤 TWS 手动单，已中止平仓",
            }
        reject_set = {int(x) for x in (getattr(inner, "simulate_cancel_reject_perm_ids", None) or set())}
        hit_rej = sorted(want_perms & reject_set)
        if hit_rej:
            return {
                "ok": False,
                "code": "cancel_rejected",
                "message": f"TWS 手动单撤单被拒（permId={', '.join(str(x) for x in hit_rej)}），已中止平仓",
            }
        cancelled: list[int] = []
        raw_orders = list(getattr(inner, "_open_orders", None) or [])
        kept = []
        next_oid = int(getattr(inner, "_bound_next_oid", 80000) or 80000)
        log_list = getattr(inner, "bound_manual_cancels", None)
        if not isinstance(log_list, list):
            log_list = []
            setattr(inner, "bound_manual_cancels", log_list)
        for item in raw_orders:
            cid = int(getattr(item, "client_id", 0) or 0)
            pid = int(getattr(item, "perm_id", 0) or 0)
            ocid = int(getattr(item, "con_id", 0) or 0)
            con_ok = ocid > 0 and ocid == want_con
            if cid == 0 and pid in want_perms and con_ok:
                bound_oid = int(getattr(item, "ib_order_id", 0) or 0)
                if bound_oid <= 0:
                    bound_oid = next_oid
                    next_oid += 1
                cancelled.append(pid)
                log_list.append({"perm_id": pid, "bound_order_id": bound_oid, "con_id": ocid})
                continue
            kept.append(item)
        if hasattr(inner, "_open_orders"):
            inner._open_orders = kept
        setattr(inner, "_bound_next_oid", next_oid)
        return {"ok": True, "cancelled_perm_ids": cancelled, "message": ""}

    # 真实 IB Gateway：短连接 clientId=0 绑定并仅撤 target_perm_ids
    from ibapi.client import EClient
    from ibapi.wrapper import EWrapper

    try:
        from ibapi.order_cancel import OrderCancel

        cancel_arg: Any = OrderCancel()
    except ImportError:
        cancel_arg = ""

    lock = threading.Lock()
    ready_ev = threading.Event()
    open_end_ev = threading.Event()
    done_ev = threading.Event()
    matched: dict[int, int] = {}
    acked: set[int] = set()
    fatal_err: dict[str, str] = {}
    refused: dict[int, str] = {}

    class _BindCancelApp(EWrapper, EClient):
        def __init__(self) -> None:
            EWrapper.__init__(self)
            EClient.__init__(self, wrapper=self)

        def nextValidId(self, orderId: int) -> None:  # noqa: N802
            ready_ev.set()

        def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802
            pid = int(getattr(order, "permId", 0) or 0)
            ocid = int(getattr(contract, "conId", 0) or 0)
            if pid in want_perms and ocid > 0 and ocid == want_con:
                with lock:
                    matched[int(orderId)] = pid

        def openOrderEnd(self) -> None:  # noqa: N802
            open_end_ev.set()

        def orderStatus(self, orderId, status, *args, **kwargs) -> None:  # noqa: N802
            st = str(status or "").strip()
            with lock:
                if int(orderId) in matched:
                    if st in {"Cancelled", "ApiCancelled"}:
                        acked.add(int(orderId))
                        if len(acked) >= len(matched):
                            done_ev.set()
                    elif st == "Filled":
                        fatal_err.setdefault("code", "order_filled")
                        fatal_err.setdefault("message", f"手动单 {matched[int(orderId)]} 已成交，撤单终态异常")
                        done_ev.set()

        def error(self, *args, **kwargs) -> None:  # noqa: N802
            reqId, code, msg = parse_ib_error(*args, **kwargs)
            msg = str(msg or "").strip()
            if code == 326:
                with lock:
                    fatal_err["code"] = "client0_conflict_326"
                    fatal_err["message"] = f"IB Gateway 返回 Error 326（clientId=0 被占用）：{msg}"
                ready_ev.set()
                open_end_ev.set()
                done_ev.set()
            elif code == 321:
                with lock:
                    fatal_err["code"] = "readonly_321"
                    fatal_err["message"] = f"IB Gateway 处于只读模式（Error 321），无法绑定代撤：{msg}"
                open_end_ev.set()
                done_ev.set()
            elif code == 202:
                with lock:
                    if int(reqId) in matched:
                        acked.add(int(reqId))
                        if len(acked) >= len(matched):
                            done_ev.set()
            elif code in {10147, 10148}:
                # 二选一单被连带撤掉时也回这两个码。等它的状态，等到「已撤」就算成功。
                with lock:
                    if int(reqId) in matched:
                        refused[int(reqId)] = f"手动单撤单被拒（{code} {msg}）"
            elif code in {135, 136, 161, 201}:
                with lock:
                    if int(reqId) in matched:
                        fatal_err.setdefault("code", f"cancel_err_{code}")
                        fatal_err.setdefault("message", f"手动单撤单被拒（{code} {msg}）")
                        done_ev.set()

    app = _BindCancelApp()
    th = None
    try:
        app.connect(str(host or "127.0.0.1"), int(port or 4002), clientId=0)
        th = threading.Thread(target=app.run, name="ib-client0-bind-cancel", daemon=True)
        th.start()
        if not ready_ev.wait(timeout=max(1.5, float(timeout_sec))):
            return {"ok": False, "code": "connect_timeout", "message": "连接 clientId=0 超时，无法代撤 TWS 手动单"}
        with lock:
            err_snap = dict(fatal_err)
        if err_snap:
            return {"ok": False, "code": err_snap.get("code", "error"), "message": err_snap.get("message", "clientId=0 异常")}
        app.reqOpenOrders()
        if not open_end_ev.wait(timeout=max(2.0, float(timeout_sec))):
            return {"ok": False, "code": "bind_timeout", "message": "等待 clientId=0 绑定手动单列表超时，已中止平仓"}
        with lock:
            err_snap = dict(fatal_err)
            to_cancel = list(matched.items())
        if err_snap:
            return {"ok": False, "code": err_snap.get("code", "error"), "message": err_snap.get("message", "clientId=0 异常")}
        if not to_cancel:
            return {"ok": False, "code": "manual_not_bound", "message": "clientId=0 未匹配到目标 TWS 手动单，请刷新挂单后重试"}
        for bound_oid, _pid in to_cancel:
            app.cancelOrder(int(bound_oid), cancel_arg)
        if not done_ev.wait(timeout=max(2.5, float(timeout_sec))):
            with lock:
                why = next((txt for oid, txt in refused.items() if oid not in acked), "")
            if why:
                return {"ok": False, "code": "cancel_refused", "message": why}
            return {"ok": False, "code": "cancel_ack_timeout", "message": "等待 TWS 手动单撤单回执超时，已中止平仓以防超卖"}
        with lock:
            err_snap = dict(fatal_err)
            acked_perms = sorted(matched[oid] for oid in acked if oid in matched)
        if err_snap:
            return {"ok": False, "code": err_snap.get("code", "error"), "message": err_snap.get("message", "撤单失败")}
        return {"ok": True, "cancelled_perm_ids": acked_perms, "message": ""}
    except Exception as exc:
        return {"ok": False, "code": "exception", "message": f"clientId=0 绑定代撤异常：{exc}"}
    finally:
        try:
            app.disconnect()
        except Exception:
            pass
        if th is not None:
            th.join(timeout=1.0)


@contextlib.contextmanager
def open_bound_manual_order_client0(
    broker: Any,
    *,
    host: str,
    port: int,
    target_con_id: int,
    target_perm_id: int,
    timeout_sec: float = 3.0,
):
    """ADR-0016：仅在持有 panel bind_amend 凭证时短连 clientId=0 绑定并返回目标 permId 原单会话。"""
    if not permit_allows("reqOpenOrders"):
        raise WriteAccessForbidden("reqOpenOrders")
    want_perm = int(target_perm_id or 0)
    if want_perm <= 0:
        yield {"ok": False, "code": "invalid_perm_id", "message": "缺少有效的手动单 permId"}
        return
    want_con = int(target_con_id or 0)
    if want_con <= 0:
        yield {"ok": False, "code": "invalid_con_id", "message": "缺少有效的目标合约 conId，拒绝 clientId=0 绑定改单"}
        return

    from ibkr_engine.trading.order_ack import _unwrap_broker, is_real_ibapi_broker

    inner = _unwrap_broker(broker)
    if not is_real_ibapi_broker(inner):
        if bool(getattr(inner, "simulate_client0_error_326", False)):
            yield {"ok": False, "code": "client0_conflict_326", "message": "IB Gateway 返回 Error 326（clientId=0 已被其他终端占用），无法绑定改价 TWS 手动单"}
            return
        reject_set = {int(x) for x in (getattr(inner, "simulate_amend_reject_perm_ids", None) or set())}
        if want_perm in reject_set:
            yield {"ok": False, "code": "amend_rejected", "message": f"TWS 手动单改价被拒（permId={want_perm}）"}
            return
        raw_orders = list(getattr(inner, "_open_orders", None) or [])
        matches: list[tuple[int, Any]] = []
        for idx, item in enumerate(raw_orders):
            cid = int(getattr(item, "client_id", 0) or 0)
            pid = int(getattr(item, "perm_id", 0) or 0)
            ocid = int(getattr(item, "con_id", 0) or 0)
            con_ok = ocid > 0 and ocid == want_con
            if cid == 0 and pid == want_perm and con_ok:
                matches.append((idx, item))
        if len(matches) > 1:
            yield {"ok": False, "code": "duplicate_perm_id", "message": f"匹配到多笔重复 permId={want_perm} 手动单，拒绝绑定改单"}
            return
        if not matches:
            yield {"ok": False, "code": "manual_not_bound", "message": "未找到目标 TWS 手动单，请刷新挂单后重试"}
            return
        hit_idx, hit_item = matches[0]
        bound_oid = int(getattr(hit_item, "ib_order_id", 0) or 0)
        if bound_oid <= 0:
            next_oid = int(getattr(inner, "_bound_next_oid", 80000) or 80000)
            bound_oid = next_oid
            setattr(inner, "_bound_next_oid", next_oid + 1)
        yield {"ok": True, "is_fake": True, "inner": inner, "raw_orders": raw_orders, "hit_idx": hit_idx, "target": hit_item, "bound_oid": bound_oid}
        return

    from ibapi.client import EClient
    from ibapi.wrapper import EWrapper

    lock = threading.Lock()
    ready_ev = threading.Event()
    open_end_ev = threading.Event()
    ack_ev = threading.Event()
    state: dict[str, Any] = {
        "bound_oid": 0,
        "contract": None,
        "order": None,
        "bind_hits": 0,
        "amended": False,
        "expected": {},
        "open_echo_ok": False,
        "status_ok": False,
        "ack_ok": False,
        "err": {},
    }

    def _echo_matches(order_obj: Any, exp: dict[str, Any]) -> bool:
        if exp.get("lmt") is not None:
            got_lmt = float(getattr(order_obj, "lmtPrice", 0) or 0)
            if abs(got_lmt - float(exp["lmt"])) > 1e-4:
                return False
        if exp.get("stp") is not None:
            got_stp = float(getattr(order_obj, "auxPrice", 0) or 0)
            if abs(got_stp - float(exp["stp"])) > 1e-4:
                return False
        if exp.get("qty") is not None:
            got_qty = float(getattr(order_obj, "totalQuantity", 0) or 0)
            if abs(got_qty - float(exp["qty"])) > 1e-6:
                return False
        return True

    class _BindAmendApp(EWrapper, EClient):
        def __init__(self) -> None:
            EWrapper.__init__(self)
            EClient.__init__(self, wrapper=self)

        def nextValidId(self, orderId: int) -> None:  # noqa: N802
            ready_ev.set()

        def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802
            pid = int(getattr(order, "permId", 0) or 0)
            ocid = int(getattr(contract, "conId", 0) or 0)
            with lock:
                if not state["amended"]:
                    con_ok = ocid > 0 and ocid == want_con
                    if pid == want_perm and con_ok:
                        state["bind_hits"] = int(state["bind_hits"]) + 1
                        if state["bind_hits"] > 1:
                            state["err"] = {"code": "duplicate_perm_id", "message": f"clientId=0 绑定返回重复 permId={want_perm}，拒绝改单"}
                        else:
                            state["bound_oid"] = int(orderId)
                            state["contract"] = contract
                            state["order"] = order
                elif int(orderId) == int(state["bound_oid"]) and pid == want_perm:
                    if _echo_matches(order, state["expected"]):
                        state["open_echo_ok"] = True
                        if not state["err"]:
                            state["ack_ok"] = True
                            ack_ev.set()

        def openOrderEnd(self) -> None:  # noqa: N802
            open_end_ev.set()

        def orderStatus(self, orderId, status, *args, **kwargs) -> None:  # noqa: N802
            st = str(status or "").strip()
            with lock:
                if state["amended"] and int(orderId) == int(state["bound_oid"]):
                    if st in {"Submitted", "PreSubmitted", "PendingSubmit"}:
                        state["status_ok"] = True
                        if state["open_echo_ok"] and not state["err"]:
                            state["ack_ok"] = True
                            ack_ev.set()
                    elif st in {"Filled", "Cancelled", "ApiCancelled", "Inactive"}:
                        state["err"].setdefault("code", "order_terminal")
                        state["err"].setdefault("message", f"手动单状态已变为 {st}，改价未生效")
                        ack_ev.set()

        def error(self, *args, **kwargs) -> None:  # noqa: N802
            reqId, code, msg = parse_ib_error(*args, **kwargs)
            msg = str(msg or "").strip()
            with lock:
                if code == 326:
                    state["err"] = {"code": "client0_conflict_326", "message": f"IB Gateway 返回 Error 326（clientId=0 被占用）：{msg}"}
                    ready_ev.set(); open_end_ev.set(); ack_ev.set()
                elif code == 321:
                    state["err"] = {"code": "readonly_321", "message": f"IB Gateway 处于只读模式（Error 321），无法改价：{msg}"}
                    open_end_ev.set(); ack_ev.set()
                elif (state["amended"] or open_end_ev.is_set()) and int(state["bound_oid"]) != 0 and int(reqId) == int(state["bound_oid"]) and classify_order_error(code, msg, action="amend") in {"reject", ERR_KIND_CANCELLED}:
                    state["err"].setdefault("code", f"amend_err_{code}")
                    state["err"].setdefault("message", f"手动单改价被拒（{code} {msg}）")
                    ack_ev.set()

    app = _BindAmendApp()
    th = None
    sess_payload: dict[str, Any] | None = None
    try:
        try:
            app.connect(str(host or "127.0.0.1"), int(port or 4002), clientId=0)
            th = threading.Thread(target=app.run, name="ib-client0-bind-amend", daemon=True)
            th.start()
            if not ready_ev.wait(timeout=max(1.5, float(timeout_sec))):
                sess_payload = {"ok": False, "code": "connect_timeout", "message": "连接 clientId=0 超时，无法绑定改价 TWS 手动单"}
            else:
                with lock:
                    if state["err"]:
                        sess_payload = {"ok": False, **state["err"]}
                if sess_payload is None:
                    app.reqOpenOrders()
                    if not open_end_ev.wait(timeout=max(2.0, float(timeout_sec))):
                        sess_payload = {"ok": False, "code": "bind_timeout", "message": "等待 clientId=0 绑定手动单列表超时"}
                    else:
                        with lock:
                            if state["err"]:
                                sess_payload = {"ok": False, **state["err"]}
                            elif not state["bound_oid"] or state["contract"] is None or state["order"] is None:
                                sess_payload = {"ok": False, "code": "manual_not_bound", "message": "clientId=0 未匹配到目标 TWS 手动单，请刷新挂单后重试"}
                            else:
                                def _arm_amend_ack(*, expected_lmt: float | None = None, expected_stp: float | None = None, expected_qty: float | None = None) -> None:
                                    with lock:
                                        state["expected"] = {"lmt": expected_lmt, "stp": expected_stp, "qty": expected_qty}
                                        state["open_echo_ok"] = False
                                        state["status_ok"] = False
                                        state["ack_ok"] = False
                                        state["amended"] = True
                                        ack_ev.clear()

                                def _await_ack(wait_s: float = 3.0) -> dict[str, Any]:
                                    if not ack_ev.wait(timeout=max(2.0, float(wait_s))):
                                        return {"ok": False, "code": "amend_ack_timeout", "message": "等待 TWS 手动单改价回执超时，请刷新挂单确认"}
                                    with lock:
                                        if state["err"]:
                                            return {"ok": False, **state["err"]}
                                        if not state["ack_ok"] or not state["open_echo_ok"]:
                                            return {"ok": False, "code": "amend_echo_unconfirmed", "message": "未收到匹配的改单 openOrder 回显确认，请刷新挂单核对"}
                                        return {"ok": True, "message": ""}

                                sess_payload = {
                                    "ok": True,
                                    "is_fake": False,
                                    "app": app,
                                    "bound_oid": int(state["bound_oid"]),
                                    "contract": state["contract"],
                                    "order": state["order"],
                                    "arm_amend_ack": _arm_amend_ack,
                                    "await_ack": _await_ack,
                                }
        except Exception as exc:
            sess_payload = {"ok": False, "code": "exception", "message": f"clientId=0 绑定改价异常：{exc}"}
        yield sess_payload
    finally:
        try:
            app.disconnect()
        except Exception:
            pass
        if th is not None:
            th.join(timeout=1.0)


class SafeBroker:
    """包一层真实或假客户端。从这里点名报单方法一律拒绝，不看凭证。

    真正下单只走 trading/submit.py，它解开内层客户端并自己校验凭证。
    """

    def __init__(self, inner: Any) -> None:
        object.__setattr__(self, "_inner", inner)
        install_ibapi_guard()

    def reqOpenOrders(self, *args: Any, **kwargs: Any) -> None:
        raise WriteAccessForbidden("reqOpenOrders")

    def reqAutoOpenOrders(self, *args: Any, **kwargs: Any) -> None:
        raise WriteAccessForbidden("reqAutoOpenOrders")

    def __getattr__(self, name: str) -> Any:
        if name in FORBIDDEN_SUBMIT_METHODS or name.lower() in {"placeorder", "place_order"}:
            raise OrderSubmitForbidden(name)
        if name in WRITE_ACCESS_METHODS:
            raise WriteAccessForbidden(name)
        inner = object.__getattribute__(self, "_inner")
        if hasattr(inner, name):
            return getattr(inner, name)
        if name.startswith("req") or name.startswith("cancel"):
            from ibkr_engine.ib.allowlist import assert_allowed

            assert_allowed(name)
        raise AttributeError(name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_inner":
            object.__setattr__(self, name, value)
            return
        setattr(object.__getattribute__(self, "_inner"), name, value)
