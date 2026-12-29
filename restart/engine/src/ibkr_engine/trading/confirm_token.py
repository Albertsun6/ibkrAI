"""面板确认用的一次性令牌。口头确认不走这里。"""

from __future__ import annotations

import secrets
from contextlib import nullcontext
from datetime import datetime, timedelta

from ibkr_engine.state_machine import EngineStore, _parse_ts

TOKEN_TTL = timedelta(minutes=10)


def _norm_oid(order_id: int | str | None) -> str:
    if order_id in (None, "", 0, "0"):
        return ""
    try:
        num = int(order_id)
        return str(num) if num > 0 else ""
    except (TypeError, ValueError):
        return str(order_id or "").strip()


def draft_fingerprint(
    draft,
    *,
    action: str = "submit",
    limit_price: float | None = None,
    stop_price: float | None = None,
    amend_qty: float | None = None,
    orig_qty: float | None = None,
    leg_role: str = "",
    order_id: int | str = "",
    risk_digest: str = "",
    target_ids: list[int] | None = None,
) -> str:
    from ibkr_engine.trading.conditions import canonical_conditions_key
    from ibkr_engine.trading.confirm_id import effective_limit, shown_notional

    extra = draft.extra or {}
    stop = extra.get("stop_price")
    if action == "amend" and stop_price not in (None, ""):
        stop = stop_price
    stop_s = "" if stop in (None, "") else f"{float(stop):.6f}"
    if action == "amend":
        price = float(limit_price or 0)
    elif action == "cancel":
        price = effective_limit(draft)
    else:
        price = float(draft.limit_price)
    base_qty = float(orig_qty) if (action == "amend" and orig_qty not in (None, "") and float(orig_qty) > 0) else float(draft.qty)
    eff_qty = float(amend_qty) if (action == "amend" and amend_qty not in (None, "") and float(amend_qty) > 0) else base_qty
    if action == "amend" and amend_qty not in (None, "") and float(amend_qty) > 0:
        mult = float(extra.get("multiplier") or (100 if str(extra.get("sec_type") or "STK").upper() == "OPT" else 1))
        px_for_notional = price if price > 0 else float(stop or 0)
        notional = abs(eff_qty) * px_for_notional * mult
    else:
        notional = shown_notional(draft, action=action, limit_price=price)
    top_cond_key = canonical_conditions_key(
        extra.get("conditions"),
        cancel_on_met=bool(extra.get("conditions_cancel_order")),
        ignore_rth=bool(extra.get("conditions_ignore_rth")),
    )
    parts = [
        action,
        str(draft.symbol),
        str(int(getattr(draft, "con_id", 0) or 0)),
        str(draft.side),
        f"{eff_qty:.6f}",
        str(draft.order_type),
        f"{price:.6f}",
        str(extra.get("tif") or "DAY"),
        str(extra.get("good_till_date") or ""),
        "1" if bool(extra.get("outside_rth")) else "0",
        "1" if bool(extra.get("oca_pair")) else "0",
        "1" if bool(extra.get("bracket")) else "0",
        stop_s,
        f"{notional:.2f}",
        top_cond_key,
        _norm_oid(order_id) if action == "amend" else "",
        str(leg_role or "") if action == "amend" else "",
        f"{base_qty:.6f}" if (action == "amend" and orig_qty not in (None, "") and float(orig_qty) > 0) else "",
        str(risk_digest or "") if action == "submit" else "",
    ]
    if action == "cancel" and target_ids:
        parts.append(",".join(str(int(x)) for x in sorted(set(int(i) for i in target_ids if int(i) > 0))))
    for leg in extra.get("legs") or []:
        leg_stop = leg.get("stop_price")
        leg_cond_key = canonical_conditions_key(leg.get("conditions"), cancel_on_met=False, ignore_rth=False)
        parts.extend(
            (
                str(leg.get("role") or ""),
                str(leg.get("side") or ""),
                str(leg.get("order_type") or ""),
                f"{float(leg.get('qty') or 0):.6f}",
                f"{float(leg.get('limit_price') or 0):.6f}",
                "" if leg_stop in (None, "") else f"{float(leg_stop):.6f}",
                f"{float(leg.get('notional_usd') or 0):.2f}",
                leg_cond_key,
            )
        )
    return "|".join(parts)


def issue_confirm_token(
    store: EngineStore,
    draft,
    now: datetime,
    *,
    action: str = "submit",
    limit_price: float | None = None,
    stop_price: float | None = None,
    amend_qty: float | None = None,
    orig_qty: float | None = None,
    leg_role: str = "",
    order_id: int | str = "",
    risk_digest: str = "",
    target_ids: list[int] | None = None,
) -> str:
    lock = getattr(store, "_token_lock", None) or nullcontext()
    with lock:
        token = secrets.token_urlsafe(24)
        extra = dict(draft.extra or {})
        extra["confirm_token"] = token
        extra["confirm_token_exp"] = (now + TOKEN_TTL).isoformat()
        extra["confirm_token_fp"] = draft_fingerprint(
            draft,
            action=action,
            limit_price=limit_price,
            stop_price=stop_price,
            amend_qty=amend_qty,
            orig_qty=orig_qty,
            leg_role=leg_role,
            order_id=order_id,
            risk_digest=risk_digest,
            target_ids=target_ids,
        )
        extra["confirm_token_action"] = action
        if action == "amend":
            extra["confirm_token_oid"] = _norm_oid(order_id)
            extra["confirm_token_stop"] = None if stop_price in (None, "") else float(stop_price)
            extra["confirm_token_qty"] = None if amend_qty in (None, "") else float(amend_qty)
            extra["confirm_token_orig_qty"] = None if orig_qty in (None, "") else float(orig_qty)
            extra["confirm_token_role"] = str(leg_role or "")
        if action == "cancel" and target_ids:
            extra["confirm_token_targets"] = sorted(set(int(i) for i in target_ids if int(i) > 0))
        if action == "submit" and risk_digest:
            extra["pending_risk_digest"] = str(risk_digest)
        store.set_extra(draft.id, extra)
        return token


def consume_confirm_token(
    store: EngineStore,
    draft,
    token: str,
    now: datetime,
    *,
    action: str = "submit",
    limit_price: float | None = None,
    stop_price: float | None = None,
    amend_qty: float | None = None,
    order_id: int | str = "",
    risk_digest: str = "",
    target_ids: list[int] | None = None,
    peek: bool = False,
) -> str:
    """原子单次核销。对上了就作废并返回空字符串，否则返回拒绝原因。peek 只核对、不作废。"""
    lock = getattr(store, "_token_lock", None) or nullcontext()
    with lock:
        fresh = store.get_draft(draft.id) if hasattr(store, "get_draft") else draft
        current = fresh or draft
        extra = dict(current.extra or {})
        saved = str(extra.get("confirm_token") or "")
        if not token or token != saved:
            return "确认令牌不对或已经用过。请重新打开确认。"
        exp = _parse_ts(str(extra.get("confirm_token_exp") or ""))
        if exp is None or exp <= now:
            return "确认令牌过期了。请重新打开确认。"
        if str(extra.get("confirm_token_action") or "submit") != action:
            return "这张确认令牌不是给这个动作的。请重新打开确认。"
        expected_targets = target_ids if target_ids is not None else extra.get("confirm_token_targets")
        saved_orig_qty = extra.get("confirm_token_orig_qty")
        saved_role = str(extra.get("confirm_token_role") or "")
        expected_fp = draft_fingerprint(
            current,
            action=action,
            limit_price=limit_price,
            stop_price=stop_price,
            amend_qty=amend_qty,
            orig_qty=saved_orig_qty,
            leg_role=saved_role,
            order_id=order_id,
            risk_digest=risk_digest or str(extra.get("pending_risk_digest") or ""),
            target_ids=expected_targets,
        )
        if str(extra.get("confirm_token_fp") or "") != expected_fp:
            return "改单目标订单、条款或风险状态已变更，请重新打开确认。"
        if peek:
            return ""
        extra.pop("confirm_token", None)
        extra.pop("confirm_token_exp", None)
        extra.pop("confirm_token_fp", None)
        extra.pop("confirm_token_action", None)
        extra.pop("confirm_token_oid", None)
        extra.pop("confirm_token_stop", None)
        extra.pop("confirm_token_qty", None)
        extra.pop("confirm_token_orig_qty", None)
        extra.pop("confirm_token_role", None)
        extra.pop("confirm_token_targets", None)
        store.set_extra(current.id, extra)
        return ""
