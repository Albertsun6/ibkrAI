"""向 IBKR 报单的守卫。

平常任何 placeOrder / cancelOrder 都抛错。
只有 trading/submit.py 在交易开关打开、并持有本次确认凭证时，才会临时放行底层客户端。
reqGlobalCancel 永远不放行。本文件不写下单调用。
"""

from __future__ import annotations

import threading
from typing import Any

from ibkr_engine.constants import FORBIDDEN_SUBMIT_METHODS, WRITE_ACCESS_METHODS

_GUARD_INSTALLED = False
_PERMIT = threading.local()
_PLACE_ACTIONS = frozenset({"whatif", "place", "amend"})


class OrderSubmitForbidden(RuntimeError):
    """任何报单尝试都必须落到这里，不能被吞掉。"""

    def __init__(self, method: str = "placeOrder") -> None:
        super().__init__(
            f"引擎禁止向 IBKR 提交订单。{method} 已被封死。"
            "所有意向单停在「待峰哥确认」。峰哥本人在 TWS / IB Gateway 里下单。"
        )
        self.method = method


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
        return action in {"cancel", "whatif_cancel"}
    if kind == "reqGlobalCancel":
        return action == "global_cancel" and str(getattr(permit, "channel", "") or "") == "panel"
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
    for name in ("reqOpenOrders", "reqAutoOpenOrders"):
        if hasattr(EClient, name):
            setattr(EClient, name, _blocked_named(name, WriteAccessForbidden))
    _GUARD_INSTALLED = True
    return True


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
