"""运行时强制：只允许只读观察用的 EClient 方法。"""

from __future__ import annotations

from typing import Any

from ibkr_engine.constants import (
    ALLOWED_ECLIENT_METHODS,
    FORBIDDEN_SUBMIT_METHODS,
    WRITE_ACCESS_METHODS,
)
from ibkr_engine.ib.safe_client import OrderSubmitForbidden, WriteAccessForbidden


class MethodNotAllowed(RuntimeError):
    def __init__(self, method: str) -> None:
        super().__init__(
            f"EClient.{method} 不在只读允许名单里。"
            "本引擎只订行情/账户流，并用 reqAllOpenOrders + reqExecutions 对账。"
        )
        self.method = method


def assert_allowed(method: str) -> None:
    """只读名单。placeOrder / cancelOrder / reqGlobalCancel 永远不在名单里。"""
    blocked = {"placeorder", "place_order", "cancelorder", "cancel_order", "reqglobalcancel"}
    if method in FORBIDDEN_SUBMIT_METHODS or method.lower() in blocked:
        raise OrderSubmitForbidden(method)
    if method in WRITE_ACCESS_METHODS:
        raise WriteAccessForbidden(method)
    if method not in ALLOWED_ECLIENT_METHODS:
        raise MethodNotAllowed(method)


class AllowlistedClient:
    """包一层真实 EClient / 测试会话：未列名的出站方法当场抛错。"""

    _PASSTHROUGH_PREFIXES = ("_",)

    def __init__(self, inner: Any) -> None:
        object.__setattr__(self, "_inner", inner)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            return getattr(object.__getattribute__(self, "_inner"), name)
        inner = object.__getattribute__(self, "_inner")
        attr = getattr(inner, name)
        if not callable(attr):
            return attr
        if name in ALLOWED_ECLIENT_METHODS:
            return attr

        def _blocked(*args: Any, **kwargs: Any) -> None:
            assert_allowed(name)

        return _blocked

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_inner":
            object.__setattr__(self, name, value)
            return
        setattr(object.__getattribute__(self, "_inner"), name, value)
