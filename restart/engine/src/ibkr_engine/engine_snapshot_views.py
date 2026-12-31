"""引擎快照只读视图序列化纯函数（从 engine_snapshot.py 抽离，零循环导入）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.company_names import contract_label
from ibkr_engine.models import Position


def _pos(p: Position) -> dict:
    return {
        "symbol": p.symbol,
        "con_id": p.con_id,
        "qty": p.qty,
        "avg_cost": p.avg_cost,
        "market_price": p.market_price,
        "market_value": p.market_value,
        "unrealized_pnl": p.unrealized_pnl,
        "unrealized_pnl_pct": p.unrealized_pnl_pct,
        "sec_type": p.sec_type,
        "currency": getattr(p, "currency", "USD") or "USD",
        "delayed": bool(getattr(p, "delayed", False)),
        "price_source": getattr(p, "price_source", "last"),
        "expiry": p.expiry,
        "strike": p.strike,
        "right": p.right,
        "multiplier": p.multiplier,
        "local_symbol": p.local_symbol,
        "weight_pct": p.weight_pct,
        "delta": p.delta,
        "gamma": p.gamma,
        "theta": p.theta,
        "vega": p.vega,
        "updated_at": p.updated_at,
        "daily_pnl": p.daily_pnl,
        "daily_pnl_pct": p.daily_pnl_pct,
        "pnl_single_value": p.pnl_single_value,
        "pnl_single_at": p.pnl_single_at,
        "realized_day": getattr(p, "realized_day", None),
        "day_open_qty": getattr(p, "day_open_qty", None),
    }


def use_native_currency(view: dict, rates: dict[str, float]) -> None:
    """外币持仓：每行按原币显示，带上换美元的汇率供合计用；没有真实汇率时为空，合计显示「--」。

    盈透的单只盈亏接口没写明是原币还是美元，拿它给的市值和「价格 × 数量」比一下，是美元就换回原币。
    """
    rate = rates.get(str(view["currency"]).upper())
    view["fx_to_usd"] = rate
    value = view.get("pnl_single_value")
    native = float(view["market_price"] or 0.0) * float(view["qty"]) * float(view["multiplier"] or 1.0)
    if rate and value is not None and native and abs(value - native * rate) < abs(value - native):
        view["pnl_single_value"] = view["market_value"] = value / rate
        if view.get("daily_pnl") is not None:
            view["daily_pnl"] /= rate


def _exec(e) -> dict:
    when = e.time
    if isinstance(when, datetime):
        when = when.astimezone(ET).isoformat() if when.tzinfo else when.isoformat()
    return {
        "exec_id": e.exec_id,
        "ib_order_id": e.ib_order_id,
        "perm_id": int(getattr(e, "perm_id", 0) or 0),
        "client_id": int(getattr(e, "client_id", 0) or 0),
        "symbol": e.symbol,
        "side": e.side,
        "qty": e.qty,
        "price": e.price,
        "time": when,
        "con_id": e.con_id,
        "sec_type": str(getattr(e, "sec_type", "") or "").upper(),
    }


def _ord(o, match_zh: str = "无对应草稿", warnings: list | None = None) -> dict:
    sec_type = str(getattr(o, "sec_type", "") or "").upper() or "STK"
    expiry = str(getattr(o, "expiry", "") or "")
    strike = float(getattr(o, "strike", 0) or 0)
    right = str(getattr(o, "right", "") or "").upper()[:1]
    local_sym = str(getattr(o, "local_symbol", "") or "")
    return {
        "ib_order_id": o.ib_order_id,
        "perm_id": int(getattr(o, "perm_id", 0) or 0),
        "client_id": int(getattr(o, "client_id", 0) or 0),
        "symbol": o.symbol,
        "side": o.side,
        "qty": o.qty,
        "filled": o.filled,
        "remaining": o.remaining,
        "limit_price": o.limit_price,
        "status": o.status,
        "con_id": getattr(o, "con_id", 0),
        "order_ref": getattr(o, "order_ref", "") or "",
        "match_zh": match_zh,
        "warnings": list(warnings or []),
        "source_zh": "",
        "manual": False,
        "draft_id": "",
        "can_act": False,
        "sec_type": sec_type,
        "expiry": expiry,
        "strike": strike,
        "right": right,
        "multiplier": float(getattr(o, "multiplier", 0) or (100.0 if sec_type == "OPT" else 1.0)),
        "local_symbol": local_sym,
        "contract_label": contract_label(o.symbol, sec_type, local_sym, expiry, strike, right),
        "order_type": str(getattr(o, "order_type", "") or ""),
        "stop_price": getattr(o, "aux_price", None),
        "tif": str(getattr(o, "tif", "") or ""),
        "oca_group": str(getattr(o, "oca_group", "") or ""),
        "parent_id": int(getattr(o, "parent_id", 0) or 0),
        "avg_fill_price": getattr(o, "avg_fill_price", None),
        "last_fill_price": getattr(o, "last_fill_price", None),
        "why_held": str(getattr(o, "why_held", "") or ""),
        "outside_rth": bool(getattr(o, "outside_rth", False)),
        "include_early": bool(getattr(o, "include_early", False)),
        "ticket_owner_session": str(getattr(o, "ticket_owner_session", "") or ""),
        "conditions_summary": str(getattr(o, "conditions_summary", "") or ""),
        "completed_time": str(getattr(o, "completed_time", "") or ""),
        "completed_status": str(getattr(o, "completed_status", "") or ""),
        "reject_reason": str(getattr(o, "reject_reason", "") or ""),
        "partial_sent_warning": False,
        "allowed_actions": {"can_amend": False, "can_cancel": False, "reason": "委托不可操作"},
        "notional_usd": 0,
    }


_NON_AMENDABLE_TYPES = frozenset({"MKT", "MOC", "MIT", "STP", "TRAIL", "TRAIL LIMIT"})


def _allowed_order_actions(
    *,
    manual: bool,
    can_act: bool,
    order_type: str,
    draft_state: str,
    parent_id: int,
    oca_group: str,
    ib_order_id: int,
) -> dict[str, Any]:
    if manual:
        msg = "TWS/App 手工单只读（请到 IBKR 处理）"
        return {"can_amend": False, "can_cancel": False, "reason": msg, "amend_reason": msg, "cancel_reason": msg}
    if not can_act:
        msg = "当前委托不可由本面板操作"
        return {"can_amend": False, "can_cancel": False, "reason": msg, "amend_reason": msg, "cancel_reason": msg}
    otype = str(order_type or "LMT").strip().upper()
    if otype in _NON_AMENDABLE_TYPES:
        msg = f"{otype} 委托不支持改价，请撤单重下"
        return {"can_amend": False, "can_cancel": True, "reason": msg, "amend_reason": msg, "cancel_reason": ""}
    is_child_leg = int(parent_id or 0) > 0 or bool(str(oca_group or "").strip())
    if str(draft_state or "").upper() == "FILLED" and not (is_child_leg and int(ib_order_id or 0) > 0):
        msg = "主单已成交"
        return {"can_amend": False, "can_cancel": True, "reason": msg, "amend_reason": msg, "cancel_reason": ""}
    return {"can_amend": True, "can_cancel": True, "reason": "", "amend_reason": "", "cancel_reason": ""}


def _draft(d, *, now=None, cfg=None, cushion=None) -> dict:
    extra = dict(d.extra or {})
    payload = {
        "id": d.id,
        "strategy_id": d.strategy_id,
        "rule_id": d.rule_id,
        "symbol": d.symbol,
        "con_id": d.con_id,
        "side": d.side,
        "qty": d.qty,
        "limit_price": d.limit_price,
        "order_type": d.order_type,
        "state": d.state.value,
        "state_zh": d.state_zh,
        "unsure": bool(extra.get("reconcile_required")),
        "reason": d.reason,
        "filled_qty": d.filled_qty,
        "avg_fill_price": d.avg_fill_price,
        "notional_usd": d.notional_usd,
        "example": d.example,
        "created_at": d.created_at,
        "updated_at": d.updated_at,
        "ib_order_id": d.ib_order_id,
        "tif": extra.get("tif") or "DAY",
        "outside_rth": bool(extra.get("outside_rth")),
        "include_early": bool(extra.get("include_early")),
        "sec_type": extra.get("sec_type") or "STK",
        "expiry": extra.get("expiry") or "",
        "strike": extra.get("strike") or 0,
        "right": extra.get("right") or "",
        "multiplier": extra.get("multiplier") or 1,
        "quote": extra.get("quote") or {},
        "risk_checks": extra.get("risk_checks") or [],
        "expires_at": extra.get("expires_at") or "",
        "margin_impact_zh": extra.get("margin_impact_zh") or "拿不到",
        "preview_zh": extra.get("preview_zh") or "",
        "how_to_zh": extra.get("how_to_zh") or "",
        "gtc_reminder_zh": extra.get("gtc_reminder_zh") or "",
        "gap_warning_zh": extra.get("gap_warning_zh") or "",
        "quote_stale": bool(extra.get("quote_stale")),
        "quote_stale_zh": extra.get("quote_stale_zh") or "",
        "owner_marked_placed": bool(extra.get("owner_marked_placed")),
        "owner_marked_zh": extra.get("owner_marked_zh") or "",
        "copy_line": extra.get("copy_line") or "",
        "source": extra.get("source") or "",
        "name_zh": extra.get("name_zh") or "",
        "stop_price": extra.get("stop_price"),
        "whatif_warnings": extra.get("whatif_warnings") or [],
        "whatif_margin": extra.get("whatif_margin") or "",
        "ib_warnings": extra.get("ib_warnings") or [],
        "legs": extra.get("legs") or [],
        "child_order_ids": extra.get("child_order_ids") or [],
        "bracket_ids": extra.get("bracket_ids") or {},
        "no_bracket": bool(extra.get("no_bracket")),
        "max_loss_zh": extra.get("max_loss_zh") or "",
    }
    if now is not None and cfg is not None:
        from ibkr_engine.draft_card import enrich_public_draft

        enrich_public_draft(payload, d, now=now, cfg=cfg, cushion=cushion)
    return payload
