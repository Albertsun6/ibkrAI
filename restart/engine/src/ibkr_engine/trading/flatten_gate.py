"""平仓确认的关口：先过只读检查，再撤单、收数量（ADR-0015 修订）。撤单本身在 flatten_max / submit。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from ibkr_engine.prompts import msg as _pmsg


def cancelled_note(items: list[dict[str, Any]]) -> str:
    """平仓没成、但挂单已经撤了：把撤掉的列出来，让人知道现在没有保护。"""
    if not items:
        return ""
    names = "、".join(f"{'卖' if x['side'] == 'SELL' else '买'} {x['qty']:g} @ {x.get('stop_price') or x.get('limit_price') or '市价'}" for x in items)
    return f"。注意：原来的挂单已撤（{names}），仓位还在，需要的话请重新挂上"


def live_qty(rt: Any, prepared: Any) -> float:
    from ibkr_engine.engine_ticket_queries import ticket_position

    pos = ticket_position(
        rt,
        prepared.symbol,
        sec_type=prepared.sec_type,
        expiry=prepared.expiry,
        strike=float(prepared.strike or 0),
        right=prepared.right,
        con_id=int(prepared.con_id or 0),
    )
    return float(getattr(pos, "qty", 0.0) or 0.0) if pos is not None else 0.0


def new_fill_qty(rt: Any, prepared: Any, seen: set[str]) -> float:
    """撤单期间这个合约新到的成交，买为正、卖为负。"""
    total = 0.0
    for ex in rt.broker.executions() or []:
        if str(ex.exec_id) in seen or int(ex.con_id or 0) != int(prepared.con_id or 0) or not int(prepared.con_id or 0):
            continue
        total += float(ex.qty or 0) * (-1 if str(ex.side or "").upper() in {"SLD", "SELL"} else 1)
    return total


def flatten_precheck_reason(
    store: Any, cfg: Any, broker: Any, draft_id: str, credential: dict[str, Any], *, quote=None, positions=None, daily_pnl: float = 0.0
) -> str:
    """平仓撤单之前，把提交时会拦的只读检查先过一遍：过不了就一张挂单都不撤。不核销令牌、不改草稿。"""
    from ibkr_engine.ib.safe_client import OrderSubmitForbidden
    from ibkr_engine.trading.confirm_token import consume_confirm_token
    from ibkr_engine.trading.order_ack import paper_account_guard_error
    from ibkr_engine.trading.submit import _market_risk_reason, _open_confirmed, _ticket_owner_block, _utcnow, resolve_order_client

    moment = _utcnow(store.clock.now_utc())
    draft, early = _open_confirmed(store, draft_id, credential, action="submit")
    if early is not None:
        return early.message
    reason = _ticket_owner_block(draft, credential) or paper_account_guard_error(cfg, broker)
    if not reason and not cfg.trading_enabled:
        reason = _pmsg("submit.trading_disabled")
    if not reason:
        reason = consume_confirm_token(
            store, draft, str(credential.get("confirm_token") or ""), moment, action="submit",
            risk_digest=str((draft.extra or {}).get("pending_risk_digest") or ""), peek=True,
        )
    if not reason:
        reason = _market_risk_reason(draft, quote, cfg, broker, positions, daily_pnl, moment)
    if not reason:
        try:
            resolve_order_client(broker)
        except OrderSubmitForbidden as exc:
            reason = str(exc)
    return str(reason or "")


def clear_way_for_flatten(rt: Any, draft: Any, credential: dict[str, Any]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """平仓草稿确认时：先过只读检查，再撤挂单、按最新持仓收数量。返回（拦下的结果或 None，已撤的挂单）。

    调用方要持有 flatten_contract_lock。检查没过时一张挂单都不撤。
    """
    from ibkr_engine.trading.flatten_max import orchestrate_flatten_pre_submit

    over = rt._over_limit_block(draft.id, credential)
    if over is not None:
        return over, []
    positions, daily = rt._positions_and_pnl()
    reason = flatten_precheck_reason(
        rt.store, rt.cfg, rt.order_client or rt.broker, draft.id, credential,
        quote=rt._quote_for_draft(draft), positions=positions, daily_pnl=daily,
    )
    if reason:
        return {"ok": False, "status": "rejected", "message": f"{reason}（没有撤单，原来的挂单都还在）", "order_id": None, "warnings": [], "margin": "", "need_ack": False}, []
    extra = dict(draft.extra or {})
    ticket = SimpleNamespace(
        symbol=draft.symbol, con_id=int(draft.con_id or 0), side=draft.side, qty=float(draft.qty),
        limit_price=float(draft.limit_price or 0), notional=float(draft.notional_usd or 0), commission=extra.get("commission_est"),
        sec_type=str(extra.get("sec_type") or "STK"), expiry=str(extra.get("expiry") or ""), strike=float(extra.get("strike") or 0),
        right=str(extra.get("right") or ""), multiplier=float(extra.get("multiplier") or 1),
        quote_last=float((extra.get("quote") or {}).get("last") or 0), sheet={},
    )
    done, early = orchestrate_flatten_pre_submit(
        rt, ticket, {"expected_cancel_keys": list(extra.get("flatten_cancel_keys") or [])}, actor=str(credential.get("actor") or "panel"), lock_held=True
    )
    if done is None:
        early = {"order_id": None, "warnings": [], "margin": "", "need_ack": False, **(early or {"ok": False, "status": "rejected", "message": "平仓前置清场中止"}), "flatten_early": True}
        return early, []
    fresh = rt.store.get_draft(draft.id) or draft
    extra = dict(fresh.extra or {})
    extra.pop("flatten_cancel_keys", None)
    if float(done.qty) != float(fresh.qty):
        extra["commission_est"] = done.commission
        rt.store.replace_pending_terms(draft.id, qty=float(done.qty), limit_price=float(fresh.limit_price or 0), notional_usd=float(done.notional), extra=extra)
        # 数量变了，令牌按新数量重发；人已经确认过平掉全部持仓。
        token, _ = rt.issue_confirm_token(draft.id, action="submit", risk_digest=str(extra.get("pending_risk_digest") or ""))
        credential["confirm_token"] = token
    else:
        rt.store.set_extra(draft.id, extra)
    return None, list(done.sheet.get("cancelled_orders") or [])
