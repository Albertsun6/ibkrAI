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
