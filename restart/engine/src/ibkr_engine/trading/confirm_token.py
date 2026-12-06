"""面板确认用的一次性令牌。口头确认不走这里。"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from ibkr_engine.state_machine import EngineStore, _parse_ts

TOKEN_TTL = timedelta(minutes=10)


def draft_fingerprint(draft, *, action: str = "submit", limit_price: float | None = None) -> str:
    from ibkr_engine.trading.confirm_id import effective_limit, shown_notional

    extra = draft.extra or {}
    stop = extra.get("stop_price")
    stop_s = "" if stop in (None, "") else f"{float(stop):.6f}"
    if action == "amend":
        price = float(limit_price or 0)
    elif action == "cancel":
        price = effective_limit(draft)
    else:
        price = float(draft.limit_price)
    notional = shown_notional(draft, action=action, limit_price=price)
    parts = [
        action,
        str(draft.symbol),
        str(draft.side),
        f"{float(draft.qty):.6f}",
        str(draft.order_type),
        f"{price:.6f}",
        str(extra.get("tif") or "DAY"),
        stop_s,
        f"{notional:.2f}",
    ]
    for leg in extra.get("legs") or []:
        leg_stop = leg.get("stop_price")
        parts.extend(
            (
                str(leg.get("role") or ""),
                str(leg.get("side") or ""),
                str(leg.get("order_type") or ""),
                f"{float(leg.get('qty') or 0):.6f}",
                f"{float(leg.get('limit_price') or 0):.6f}",
                "" if leg_stop in (None, "") else f"{float(leg_stop):.6f}",
                f"{float(leg.get('notional_usd') or 0):.2f}",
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
) -> str:
    token = secrets.token_urlsafe(24)
    extra = dict(draft.extra or {})
    extra["confirm_token"] = token
    extra["confirm_token_exp"] = (now + TOKEN_TTL).isoformat()
    extra["confirm_token_fp"] = draft_fingerprint(draft, action=action, limit_price=limit_price)
    extra["confirm_token_action"] = action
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
) -> str:
    """对上了就作废。返回空字符串表示通过，否则是给峰哥看的原因。"""
    extra = dict(draft.extra or {})
    saved = str(extra.get("confirm_token") or "")
    if not token or token != saved:
        return "确认令牌不对或已经用过。请重新打开确认。"
    exp = _parse_ts(str(extra.get("confirm_token_exp") or ""))
    if exp is None or exp <= now:
        return "确认令牌过期了。请重新打开确认。"
    if str(extra.get("confirm_token_action") or "submit") != action:
        return "这张确认令牌不是给这个动作的。请重新打开确认。"
    if str(extra.get("confirm_token_fp") or "") != draft_fingerprint(draft, action=action, limit_price=limit_price):
        return "草稿内容变了，请重新打开确认。"
    extra.pop("confirm_token", None)
    extra.pop("confirm_token_exp", None)
    extra.pop("confirm_token_fp", None)
    extra.pop("confirm_token_action", None)
    store.set_extra(draft.id, extra)
    return ""
