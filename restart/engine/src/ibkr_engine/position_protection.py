"""持仓保护覆盖率纯计算模块（只读，不含任何报单逻辑）。

按合约精确匹配反向活动平仓/保护挂单，分别统计：
- TP 止盈覆盖量（tp_covered_qty）
- SL 止损覆盖量（sl_covered_qty）
- 总占用可平量（reserved_close_qty，同一非空 OCA 组仅计 max(remaining) 一次；主单还没成交的附带单不计）
- 超覆盖告警（over_covered_qty = reserved_close_qty - abs(pos.qty) > 0，防部分平仓后旧 OCA 触发反手裸卖）
"""

from __future__ import annotations

from typing import Any

_CLOSED_STATUSES = frozenset({"filled", "cancelled", "canceled", "apicancelled", "inactive"})
_STOP_TYPES = frozenset({"STP", "STP LMT", "TRAIL", "TRAIL LIMIT"})


def _get(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def _match_contract(pos: Any, ord_obj: Any) -> bool:
    want_sym = str(_get(pos, "symbol", "") or "").strip().upper()
    o_sym = str(_get(ord_obj, "symbol", "") or "").strip().upper()
    if not want_sym or o_sym != want_sym:
        return False
    want_sec = str(_get(pos, "sec_type", "STK") or "STK").strip().upper()
    o_sec = str(_get(ord_obj, "sec_type", "") or "").strip().upper()
    want_con = int(_get(pos, "con_id", 0) or 0)
    o_con = int(_get(ord_obj, "con_id", 0) or 0)
    if want_sec == "OPT":
        if want_con > 0 and o_con > 0:
            return o_con == want_con
        if o_sec and o_sec != "OPT":
            return False
        want_exp = str(_get(pos, "expiry", "") or "").replace("-", "").strip()
        o_exp = str(_get(ord_obj, "expiry", "") or "").replace("-", "").strip()
        want_right = str(_get(pos, "right", "") or "").strip().upper()[:1]
        o_right = str(_get(ord_obj, "right", "") or "").strip().upper()[:1]
        try:
            want_strike = float(_get(pos, "strike", 0.0) or 0.0)
            o_strike = float(_get(ord_obj, "strike", 0.0) or 0.0)
        except (TypeError, ValueError):
            return False
        if not o_sec and (not o_exp or o_strike <= 0 or o_right not in {"C", "P"}):
            return False
        return o_exp == want_exp and o_right == want_right and abs(o_strike - want_strike) <= 1e-4
    if o_sec == "OPT":
        return False
    if want_con > 0 and o_con > 0 and o_con != want_con:
        return False
    return True


def _remaining_qty(ord_obj: Any) -> float:
    rem = float(_get(ord_obj, "remaining", 0.0) or 0.0)
    if rem <= 0:
        qty = float(_get(ord_obj, "qty", 0.0) or _get(ord_obj, "total_qty", 0.0) or 0.0)
        filled = float(_get(ord_obj, "filled", 0.0) or 0.0)
        rem = max(0.0, qty - filled)
    return max(0.0, rem)


def waiting_for_parent(ord_obj: Any, orders: list[Any] | None) -> bool:
    """附带的止盈止损，主单一股都没成交：还没生效，不占现有持仓。

    主单成交了一部分、看不到、对不上的，都不算「没生效」，照旧占着。单号只在同一个客户端编号里不重复。
    """
    parent_id = int(_get(ord_obj, "parent_id", 0) or 0)
    if not parent_id:
        return False
    client_id = int(_get(ord_obj, "client_id", 0) or 0)
    for p in orders or []:
        if int(_get(p, "ib_order_id", 0) or 0) != parent_id or int(_get(p, "client_id", 0) or 0) != client_id:
            continue
        qty = float(_get(p, "qty", 0.0) or 0.0)
        return (
            str(_get(p, "status", "") or "").strip().lower() not in _CLOSED_STATUSES
            and _match_contract(ord_obj, p)
            and str(_get(p, "side", "") or "").strip().upper() != str(_get(ord_obj, "side", "") or "").strip().upper()
            and qty > 0
            and float(_get(p, "filled", 0.0) or 0.0) <= 0
            and float(_get(p, "remaining", 0.0) or 0.0) >= qty
        )
    return False


def _classify_exit_leg(ord_obj: Any, *, close_side: str, ref_price: float) -> str:
    """将活动平仓单归类为 'stop_loss' 或 'take_profit'。"""
    leg_role = str(_get(ord_obj, "leg_role", "") or "").strip().lower()
    if leg_role in {"stop", "stop_loss"}:
        return "stop_loss"
    if leg_role == "take_profit":
        return "take_profit"
    otype = str(_get(ord_obj, "order_type", "") or "").strip().upper()
    if otype in _STOP_TYPES:
        return "stop_loss"
    # LMT/LIT/MIT 结合方向与现价：卖出止盈高于现价，条件止损限价若低于现价归入止损
    lmt = float(_get(ord_obj, "limit_price", 0.0) or 0.0)
    has_cond = bool(_get(ord_obj, "conditions_raw") or _get(ord_obj, "conditions_summary"))
    if has_cond and ref_price > 0 and lmt > 0:
        if close_side == "SELL" and lmt < ref_price:
            return "stop_loss"
        if close_side == "BUY" and lmt > ref_price:
            return "stop_loss"
    return "take_profit"


def summarize_position_protection(
    pos: Any,
    open_orders: list[Any] | None,
    *,
    connected: bool = True,
) -> dict[str, Any]:
    """汇总单条持仓的止盈/止损覆盖量、超额挂单告警与净可平数量。"""
    pos_qty = float(_get(pos, "qty", 0.0) or 0.0)
    abs_pos = abs(pos_qty)
    if not connected:
        return {
            "status": "unknown",
            "label_zh": "待核对",
            "tp_covered_qty": 0.0,
            "sl_covered_qty": 0.0,
            "reserved_close_qty": 0.0,
            "available_close_qty": round(abs_pos, 6),
            "over_covered_qty": 0.0,
            "tp_price": None,
            "sl_price": None,
            "summary_zh": "未连接 Gateway，挂单保护状态待核对",
        }
    if abs_pos <= 1e-9:
        return {
            "status": "none",
            "label_zh": "无持仓",
            "tp_covered_qty": 0.0,
            "sl_covered_qty": 0.0,
            "reserved_close_qty": 0.0,
            "available_close_qty": 0.0,
            "over_covered_qty": 0.0,
            "tp_price": None,
            "sl_price": None,
            "summary_zh": "",
        }

    close_side = "SELL" if pos_qty > 0 else "BUY"
    ref_price = float(_get(pos, "market_price", 0.0) or 0.0)

    oca_max: dict[str, float] = {}
    loose_reserved = 0.0
    tp_covered = 0.0
    sl_covered = 0.0
    tp_price: float | None = None
    sl_price: float | None = None

    for ord_obj in open_orders or []:
        status = str(_get(ord_obj, "status", "") or "").strip().lower()
        if status in _CLOSED_STATUSES:
            continue
        side = str(_get(ord_obj, "side", "") or _get(ord_obj, "action", "") or "").strip().upper()
        if side != close_side:
            continue
        if not _match_contract(pos, ord_obj) or waiting_for_parent(ord_obj, open_orders):
            continue
        rem = _remaining_qty(ord_obj)
        if rem <= 1e-9:
            continue

        oca = str(_get(ord_obj, "oca_group", "") or "").strip()
        if oca:
            oca_max[oca] = max(oca_max.get(oca, 0.0), rem)
        else:
            loose_reserved += rem

        role = _classify_exit_leg(ord_obj, close_side=close_side, ref_price=ref_price)
        if role == "stop_loss":
            sl_covered += rem
            stp = float(_get(ord_obj, "stop_price", 0.0) or _get(ord_obj, "aux_price", 0.0) or 0.0)
            lmt = float(_get(ord_obj, "limit_price", 0.0) or 0.0)
            px = stp if stp > 0 else (lmt if lmt > 0 else 0.0)
            if px > 0 and sl_price is None:
                sl_price = px
        else:
            tp_covered += rem
            lmt = float(_get(ord_obj, "limit_price", 0.0) or 0.0)
            if lmt > 0 and tp_price is None:
                tp_price = lmt

    reserved = round(loose_reserved + sum(oca_max.values()), 6)
    tp_covered = round(tp_covered, 6)
    sl_covered = round(sl_covered, 6)
    avail = max(0.0, round(abs_pos - reserved, 6))
    over = max(0.0, round(reserved - abs_pos, 6))

    if over > 1e-9:
        st, label = "over_covered", f"超额挂单 +{over:g}"
    elif tp_covered + 1e-9 >= abs_pos and sl_covered + 1e-9 >= abs_pos:
        st, label = "full", "全保护"
    elif sl_covered + 1e-9 >= abs_pos:
        st, label = "sl_only", "仅止损"
    elif tp_covered + 1e-9 >= abs_pos:
        st, label = "tp_only", "仅止盈"
    elif tp_covered > 1e-9 or sl_covered > 1e-9:
        st, label = "partial", f"部分保护"
    else:
        st, label = "none", "未保护"

    parts: list[str] = []
    if over > 1e-9:
        parts.append(f"在途平仓/OCA 占用 {reserved:g} 大于持仓 {abs_pos:g}（超额 {over:g}，防反手开空）")
    if tp_covered > 1e-9:
        parts.append(f"止盈覆盖 {tp_covered:g}" + (f" @ {tp_price:.2f}" if tp_price else ""))
    if sl_covered > 1e-9:
        parts.append(f"止损覆盖 {sl_covered:g}" + (f" @ {sl_price:.2f}" if sl_price else ""))
    if avail > 1e-9 and (tp_covered > 1e-9 or sl_covered > 1e-9):
        parts.append(f"余量可平 {avail:g}")
    if not parts:
        parts.append("当前无在途止盈/止损保护挂单")

    return {
        "status": st,
        "label_zh": label,
        "tp_covered_qty": tp_covered,
        "sl_covered_qty": sl_covered,
        "reserved_close_qty": reserved,
        "available_close_qty": avail,
        "over_covered_qty": over,
        "tp_price": tp_price,
        "sl_price": sl_price,
        "summary_zh": " · ".join(parts),
    }
