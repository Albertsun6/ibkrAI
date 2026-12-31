"""合约和订单存进指令表再原样取出来。只认 ibapi 自己的类，存的是它们的全部字段。"""

from __future__ import annotations

import importlib
from decimal import Decimal
from typing import Any

_MODULES = ("ibapi.contract", "ibapi.order", "ibapi.order_condition", "ibapi.softdollartier", "ibapi.tag_value")


def pack(v: Any) -> Any:
    if v is None or isinstance(v, bool | str):
        return v
    if isinstance(v, int):
        return int(v)
    if isinstance(v, float):
        return float(v)
    if isinstance(v, Decimal):
        return {"$d": str(v)}
    if isinstance(v, list | tuple):
        return [pack(x) for x in v]
    for cls in type(v).__mro__:  # 合天自己的订单子类按它的 ibapi 父类存
        if cls.__module__ in _MODULES:
            return {"$c": f"{cls.__module__}:{cls.__name__}", "v": {k: pack(x) for k, x in vars(v).items()}}
    raise TypeError(f"不会存 {type(v).__name__}")


def unpack(v: Any) -> Any:
    if isinstance(v, list):
        return [unpack(x) for x in v]
    if not isinstance(v, dict):
        return v
    if "$d" in v:
        return Decimal(v["$d"])
    module, _, name = v["$c"].partition(":")
    if module not in _MODULES:
        raise TypeError(f"不认识 {module}")
    cls = getattr(importlib.import_module(module), name)
    out = cls() if name in ("Contract", "Order") else cls.__new__(cls)  # 这两个先填默认值，旧指令缺字段也能发
    out.__dict__.update({k: unpack(x) for k, x in v["v"].items()})
    return out


# 中文网关把没填的字段回成这几个中文，原样发回会被 10363 拒。2026-12-31 在模拟盘逐字段查过，只有这三个。
_ZH_BLANK = {"deltaNeutralOrderType": "无", "adjustedOrderType": "无", "shareholder": "非内部人士或大股东"}


def ready_to_resend(contract: Any, order: Any) -> str:
    """盈透回显的单要再发回去之前过一遍。没填的清成空；别处还有中文的不敢替人删，返回原因，不发。"""
    for name, blank in _ZH_BLANK.items():
        if getattr(order, name) == blank:
            setattr(order, name, "")
    name = _not_ascii(order) or _not_ascii(contract)
    return f"这张单的 {name} 里有中文，盈透接口不收，请在盈透软件里改" if name else ""


def _not_ascii(v: Any, name: str = "") -> str:
    if isinstance(v, str):
        return "" if v.isascii() else name
    if isinstance(v, list | tuple):
        return next((hit for x in v if (hit := _not_ascii(x, name))), "")
    if type(v).__module__ in _MODULES:
        return next((hit for k, x in vars(v).items() if (hit := _not_ascii(x, k))), "")
    return ""
