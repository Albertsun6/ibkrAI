"""下单票据只读状态、持仓查询、可平数量与单腿期权快拍查询（叶子模块，从 engine_order_ticket.py 拆出）。"""

from __future__ import annotations

from typing import Any


def order_ticket_status(rt: Any) -> dict:
    readonly = bool(rt.broker.readonly_status().confirmed)
    enabled = bool(rt.cfg.trading_enabled)
    from ibkr_engine.order_ticket import catalog
    from ibkr_engine.trading.order_ack import paper_account_guard_error

    paper_err = paper_account_guard_error(rt.cfg, rt.broker)
    pnl = None
    extra: dict[str, Any] = {}
    try:
        pnl = rt.broker.pnl() if rt.broker.is_connected() else None
    except Exception:
        pnl = None
    fn_extra = getattr(rt.broker, "account_extra", None)
    if callable(fn_extra):
        try:
            extra = dict(fn_extra() or {})
        except Exception:
            extra = {}
    bp = extra.get("BuyingPower")
    af = extra.get("AvailableFunds")
    body = catalog()
    from ibkr_engine.prompts import get_frontend_prompt_overrides
    from ibkr_engine.us_session import session_status

    _sess = session_status(rt.clock.now_utc(), for_orders=True) if getattr(rt, "clock", None) is not None else {}
    _sess_kind = str(_sess.get("kind") or "")

    body.update(
        {
            "ok": True,
            "trading_enabled": enabled,
            "readonly": readonly,
            "can_transmit": enabled and not readonly and not bool(paper_err),
            "market_session_kind": _sess_kind,
            "is_ats_24x7_window": _sess_kind in {"weekend_24_7", "early"},
            "account_mode": str(getattr(rt.cfg, "account_mode", "paper") or "paper"),
            "account_mode_zh": str(
                getattr(rt.cfg, "account_mode_zh", "")
                or ("模拟" if getattr(rt.cfg, "is_paper", True) else "真实")
            ),
            "paper_account_error": paper_err or "",
            "net_liquidation": float(getattr(pnl, "net_liquidation", 0.0) or 0.0) if pnl is not None else 0.0,
            "excess_liquidity": float(getattr(pnl, "excess_liquidity", 0.0) or 0.0) if pnl is not None else 0.0,
            "buying_power": float(bp or 0.0) if bp not in (None, "") else 0.0,
            "available_funds": float(af) if af not in (None, "") else None,
            "prompt_overrides": get_frontend_prompt_overrides(rt.cfg.data_dir),
        }
    )
    return body


def ticket_position(
    rt: Any,
    symbol: str,
    *,
    sec_type: str = "STK",
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
    con_id: int = 0,
    status_out: dict[str, bool] | None = None,
):
    if not rt.broker.is_connected():
        return None
    try:
        rows = list(rt.broker.positions() or [])
    except Exception:
        if status_out is not None:
            status_out["failed"] = True
        return None
    want_sec = str(sec_type or "STK").upper()
    want_exp = str(expiry or "").replace("-", "")
    want_right = str(right or "").upper()[:1]
    want_con = int(con_id or 0)
    for pos in rows:
        if str(getattr(pos, "symbol", "") or "").upper() != symbol:
            continue
        if str(getattr(pos, "sec_type", "") or "STK").upper() != want_sec:
            continue
        if abs(float(getattr(pos, "qty", 0) or 0)) <= 1e-9:
            continue
        pos_con = int(getattr(pos, "con_id", 0) or 0)
        if want_con > 0 and pos_con > 0 and pos_con != want_con:
            continue
        if want_sec == "OPT":
            if str(getattr(pos, "expiry", "") or "").replace("-", "") != want_exp:
                continue
            if abs(float(getattr(pos, "strike", 0) or 0) - float(strike or 0)) > 1e-4:
                continue
            if str(getattr(pos, "right", "") or "").upper()[:1] != want_right:
                continue
        return pos
    return None


def resolve_stock_con_id_for_cond(rt: Any, symbol: str) -> tuple[int, str]:
    row, err = rt._resolve_one_stock(symbol)
    if err or row is None:
        return 0, err or f"查不到 {symbol} 正股合约"
    return int(row["con_id"]), ""


def _calc_available_close(
    rt: Any,
    pos_qty: float,
    *,
    symbol: str,
    sec_type: str = "STK",
    con_id: int = 0,
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
) -> tuple[float, list[dict[str, Any]]]:
    from ibkr_engine.order_ticket import available_close_qty_from_orders

    if abs(float(pos_qty or 0.0)) <= 1e-9:
        return 0.0, []
    open_orders = []
    if rt.broker.is_connected():
        try:
            open_orders = list(rt.broker.open_orders() or [])
        except Exception:
            # 无法确认在途挂单时保守归零，避免重复卖出超平仓
            return 0.0, []
    return available_close_qty_from_orders(
        pos_qty,
        open_orders,
        symbol=symbol,
        sec_type=sec_type,
        con_id=con_id,
        expiry=expiry,
        strike=strike,
        right=right,
    )


def _fetch_opt_single_quote(
    rt: Any,
    symbol: str,
    expiry: str,
    strike: float,
    right: str,
    *,
    con_id: int = 0,
    one_shot: bool = False,
) -> dict[str, Any]:
    """优先走独立单腿行情池或一次性快拍，不惊动宽屏期权链行情池。"""
    sq_fn = getattr(rt.broker, "option_single_quote", None)
    if callable(sq_fn):
        try:
            res = sq_fn(
                symbol,
                expiry,
                strike,
                right,
                con_id=con_id,
                timeout=1.5 if one_shot else 1.2,
                one_shot=one_shot,
            )
        except TypeError:
            try:
                res = sq_fn(symbol, expiry, strike, right, con_id=con_id, timeout=1.2)
            except TypeError:
                res = sq_fn(symbol, expiry, strike, right)
        if isinstance(res, dict) and res.get("ok"):
            q = dict(res.get("quote") or {})
            md_type = int(res.get("md_type") or q.get("md_type") or 0)
            q.setdefault("md_type", md_type)
            q.setdefault("source", str(res.get("source") or "single_pool"))
            if res.get("quote_at") and not q.get("quote_at"):
                q["quote_at"] = str(res["quote_at"])
            if res.get("quote_status") and not q.get("quote_status"):
                q["quote_status"] = str(res["quote_status"])
            if res.get("fetched_at") and not q.get("fetched_at"):
                q["fetched_at"] = str(res["fetched_at"])
            return q
        return {
            "md_type": int((res or {}).get("md_type") or 0),
            "quote_at": str((res or {}).get("quote_at") or ""),
            "quote_status": str((res or {}).get("quote_status") or "none"),
            "fetched_at": str((res or {}).get("fetched_at") or ""),
            "error": str((res or {}).get("error") or ""),
        }
    qfn = getattr(rt.broker, "option_chain_quotes", None)
    if callable(qfn):
        qres = qfn(symbol, expiry, [strike], timeout=1.2)
        md_type = int(qres.get("md_type") or 1)
        for qrow in qres.get("rows") or []:
            if abs(float(qrow.get("strike") or 0) - strike) < 1e-4:
                side_q = dict(qrow.get("call" if right == "C" else "put") or {})
                side_q.setdefault("md_type", md_type)
                side_q.setdefault("source", "chain_pool")
                return side_q
    return {}
