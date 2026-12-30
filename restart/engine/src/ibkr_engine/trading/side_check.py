"""新建自动交易时，拿盈透的试算问一遍这个账户能不能买、能不能卖。只问不发单，结果只提醒、不拦。"""

from __future__ import annotations

from typing import Any

from ibkr_engine.trading.flatten_max import _probe_whatif, _to_float, clean_symbol

# 价格离现价远、不合最小价位，是挂单价的事，和账户没关系。
_PRICE_ONLY = {"price_band", "tick_size"}


def check_sides(rt: Any, raw: dict[str, Any], *, actor: str = "panel") -> dict[str, Any]:
    """买按最低价、卖按最高价，各问一次。``notes`` 是盈透不让做的，``unknown`` 是没问到。"""
    symbol = clean_symbol(raw.get("symbol"))
    qty, low, high = (_to_float(raw.get(k)) or 0.0 for k in ("shares", "low", "high"))
    if not symbol or qty < 1 or low <= 0 or high <= low:
        return {"ok": False, "message": "数据不全"}
    row, _err = rt._resolve_one_stock(symbol)
    if not row:
        return {"ok": True, "notes": [], "unknown": True}
    notes, unknown = [], False
    for side, name, price in (("BUY", "买", low), ("SELL", "卖", high)):
        ok, _avail, why, kind = _probe_whatif(
            rt, symbol=symbol, con_id=int(row.get("con_id") or 0), primary_exchange=str(row.get("primary_exchange") or ""),
            side=side, qty=int(qty), order_type="LMT", limit_price=round(price, 2), tif="DAY", outside_rth=True, actor=actor,
        )  # fmt: skip
        if ok or kind in _PRICE_ONLY:
            continue
        if kind:
            notes.append(f"盈透不让{name}：{why}")
        else:
            unknown = True
    return {"ok": True, "notes": notes, "unknown": unknown}
