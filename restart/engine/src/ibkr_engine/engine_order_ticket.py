"""下单票据、期权链、一键全撤与语音下单运行时辅助模块（从 runtime.py 拆出以保持 runtime.py < 2100 行）。"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import uuid
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any

from ibkr_engine.company_names import cached_company_names, display_company_name, lookup_company
from ibkr_engine.constants import CONFIRM_TTL_MIN
from ibkr_engine.models import DraftState, OrderIntent

_SOURCE_DRAFT_LOCK = threading.Lock()
_SOURCE_DRAFT_INFLIGHT: set[str] = set()


def _ticket_payload_digests(prepared: Any, raw: dict | None = None) -> tuple[str, str]:
    from ibkr_engine.order_preview import (
        canonicalize_ticket_payload,
        frozen_payload_from_prepared,
        ticket_digest,
    )

    frozen = frozen_payload_from_prepared(raw or {}, prepared)
    canon = canonicalize_ticket_payload(frozen)
    return ticket_digest(canon, zero_con_id=False), ticket_digest(canon, zero_con_id=True)


def _hash_risk_digest(*, need_ack: bool, need_over_limit: bool, warnings: list[str], message: str) -> str:
    blob = json.dumps(
        {
            "need_ack": bool(need_ack),
            "need_over_limit_ack": bool(need_over_limit),
            "warnings": [str(w) for w in (warnings or [])],
            "message": str(message or ""),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def order_form_public(rt: Any, draft_id: str, draft_view_fn: Any) -> dict | None:
    """打开草稿时填下单页。只读，不报单。"""
    from ibkr_engine.order_page import estimated_notional, price_basis_zh

    draft = rt.store.get_draft(str(draft_id or "").strip())
    if draft is None:
        return None
    view = draft_view_fn(draft, now=rt.clock.now_utc(), cfg=rt.cfg, cushion=rt._cushion_now())
    extra = draft.extra or {}
    try:
        mult = float(extra.get("multiplier") or 1)
    except (TypeError, ValueError):
        mult = 1.0
    quote = rt._quote_for_draft(draft)
    last = float(getattr(quote, "last", 0) or 0) if quote is not None else 0.0
    amount, text = estimated_notional(
        draft.qty,
        draft.limit_price,
        mult,
        order_type=draft.order_type,
        last=last or None,
    )
    legs = list(extra.get("legs") or [])
    tp_leg = next((leg for leg in legs if isinstance(leg, dict) and leg.get("role") == "take_profit"), None)
    sl_leg = next((leg for leg in legs if isinstance(leg, dict) and leg.get("role") == "stop"), None)
    tp_price = tp_leg.get("limit_price") if tp_leg else extra.get("take_profit_price")
    sl_price = (sl_leg.get("stop_price") or sl_leg.get("limit_price")) if sl_leg else extra.get("stop_loss_price")
    sl_limit = sl_leg.get("limit_price") if sl_leg else extra.get("stop_loss_limit")
    conds = list(extra.get("conditions") or [])
    und_trig = next((c for c in conds if isinstance(c, dict) and c.get("is_underlying")), None)
    return {
        "ok": True,
        "draft_id": draft.id,
        "short_id": view.get("short_id") or "",
        "symbol": draft.symbol,
        "con_id": int(getattr(draft, "con_id", 0) or 0),
        "sec_type": str(getattr(draft, "sec_type", None) or extra.get("sec_type") or "STK").upper(),
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "price": None if str(draft.order_type).upper() == "MKT" else draft.limit_price,
        "limit_price": None if str(draft.order_type).upper() == "MKT" else draft.limit_price,
        "multiplier": mult,
        "last": last or None,
        "notional": amount,
        "notional_zh": text,
        "price_basis_zh": price_basis_zh(extra, float(draft.limit_price or 0)),
        "expired": bool(view.get("expired")),
        "state": draft.state.value,
        "state_zh": draft.state_zh,
        "source": str(extra.get("source") or ""),
        "tif": str(getattr(draft, "tif", None) or extra.get("tif") or "DAY").upper(),
        "outside_rth": bool(extra.get("outside_rth")),
        "use_price_mgmt_algo": extra.get("use_price_mgmt_algo"),
        "algo_strategy": str(extra.get("algo_strategy") or ""),
        "adaptive_priority": str(extra.get("adaptive_priority") or ""),
        "intent": str(extra.get("intent") or "open"),
        "expiry": str(extra.get("expiry") or ""),
        "strike": extra.get("strike"),
        "right": str(extra.get("right") or ""),
        "stop_price": extra.get("stop_price"),
        "trailing_percent": extra.get("trailing_percent"),
        "trail_amount": extra.get("trail_amount"),
        "lmt_price_offset": extra.get("lmt_price_offset"),
        "trail_stop_price": extra.get("trail_stop_price"),
        "good_till_date": str(extra.get("good_till_date") or ""),
        "take_profit": bool(tp_leg is not None or extra.get("take_profit")),
        "take_profit_price": tp_price,
        "stop_loss": bool(sl_leg is not None or extra.get("stop_loss")),
        "stop_loss_price": sl_price,
        "stop_loss_limit": sl_limit,
        "conditions": conds,
        "conditions_cancel_order": bool(extra.get("conditions_cancel_order")),
        "conditions_ignore_rth": bool(extra.get("conditions_ignore_rth")),
        "underlying_trigger": {"op": und_trig.get("op") or "le", "price": und_trig.get("v")} if und_trig else extra.get("underlying_trigger"),
        "oca_pair": bool(extra.get("oca_pair")),
    }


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

    body.update(
        {
            "ok": True,
            "trading_enabled": enabled,
            "readonly": readonly,
            "can_transmit": enabled and not readonly and not bool(paper_err),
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


def prepare_order_ticket(rt: Any, raw: dict, *, resolved_opt: dict[str, Any] | None = None):
    from ibkr_engine.order_ticket import TicketMarket, clean_symbol, prepare_ticket

    data = dict(raw or {})
    symbol = clean_symbol(data.get("symbol"))
    if not symbol:
        return None, "标的要填美股代码，例如 AAPL"
    sec_type = str(data.get("sec_type") or "STK").strip().upper()
    stk_row, stk_err = rt._resolve_one_stock(symbol)
    if stk_err or stk_row is None:
        return None, stk_err or "没有合约"
    stk_con_id = int(stk_row["con_id"])
    stk_quote = rt._book_quote(symbol)
    stk_last = float(getattr(stk_quote, "last", 0) or 0) if stk_quote is not None else 0.0
    name = str(stk_row.get("long_name") or symbol)

    if sec_type == "OPT":
        expiry = str(data.get("expiry") or "").replace("-", "").strip()
        right = str(data.get("right") or "").strip().upper()[:1]
        want_con = int(data.get("con_id") or 0)
        try:
            strike = float(data.get("strike") or 0)
        except (TypeError, ValueError):
            strike = 0.0
        if not expiry or right not in {"C", "P"} or strike <= 0:
            return None, "期权单必须填写到期日、行权价和方向（C/P）"
        if isinstance(resolved_opt, dict) and resolved_opt.get("con_id"):
            opt = resolved_opt
        else:
            resolver = getattr(rt.broker, "resolve_option_contract", None)
            if not callable(resolver):
                return None, "当前连接不支持期权合约查询"
            try:
                looked = resolver(symbol, expiry, strike, right, con_id=want_con)
            except TypeError:
                looked = resolver(symbol, expiry, strike, right)
            if not looked.get("ok") or not isinstance(looked.get("contract"), dict):
                return None, str(looked.get("error") or f"查不到 {symbol} {expiry} {strike:g}{right} 期权合约")
            opt = looked["contract"]
        con_id = int(opt.get("con_id") or 0)
        side_q = _fetch_opt_single_quote(rt, symbol, expiry, strike, right, con_id=con_id)
        opt_bid = float(side_q.get("bid") or 0)
        opt_ask = float(side_q.get("ask") or 0)
        opt_last = float(side_q.get("last") or 0)
        opt_iv = side_q.get("iv")
        opt_delta = side_q.get("delta")
        opt_md_type = int(side_q.get("md_type") or 1)
        opt_delayed = opt_md_type in {3, 4} or bool(side_q.get("delayed"))

        pos_status: dict[str, bool] = {}
        pos = ticket_position(
            rt,
            symbol,
            sec_type="OPT",
            expiry=expiry,
            strike=strike,
            right=right,
            con_id=con_id,
            status_out=pos_status,
        )
        pos_qty = float(getattr(pos, "qty", 0) or 0) if pos is not None else 0.0
        pos_avg = float(getattr(pos, "avg_cost", 0) or 0) if pos is not None else 0.0
        avail_close, blockers = _calc_available_close(
            rt,
            pos_qty,
            symbol=symbol,
            sec_type="OPT",
            con_id=con_id,
            expiry=expiry,
            strike=strike,
            right=right,
        )

        price_mode = str(data.get("price_mode") or "").strip().lower()
        if price_mode and data.get("limit_price") in (None, "", 0):
            side_upper = str(data.get("side") or "").strip().upper()
            if not side_upper and str(data.get("intent") or "").strip().lower() == "close" and abs(pos_qty) > 1e-9:
                side_upper = "SELL" if pos_qty > 0 else "BUY"
            if price_mode == "bid" and opt_bid > 0:
                data["limit_price"] = opt_bid
            elif price_mode == "ask" and opt_ask > 0:
                data["limit_price"] = opt_ask
            elif price_mode == "mid" and opt_bid > 0 and opt_ask > 0:
                data["limit_price"] = (opt_bid + opt_ask) / 2.0
            elif price_mode == "natural":
                if side_upper in {"BUY", "买", "买入"} and opt_ask > 0:
                    data["limit_price"] = opt_ask
                elif side_upper in {"SELL", "卖", "卖出"} and opt_bid > 0:
                    data["limit_price"] = opt_bid
            elif opt_last > 0:
                data["limit_price"] = opt_last

        rule_increments: list[tuple[float, float]] = []
        mr_fn = getattr(rt.broker, "market_rule_increments", None)
        rule_ids = list(opt.get("market_rule_ids") or [])
        smart_rule = int(opt.get("smart_rule_id") or 0) or (int(rule_ids[0]) if rule_ids else 0)
        if callable(mr_fn) and smart_rule > 0:
            rule_increments = mr_fn(smart_rule)
        market = TicketMarket(
            last=opt_last,
            bid=opt_bid,
            ask=opt_ask,
            position_qty=pos_qty,
            position_avg=pos_avg,
            position_query_failed=bool(pos_status.get("failed")),
            available_close_qty=avail_close,
            blocking_close_orders=blockers,
            name=name,
            sec_type="OPT",
            con_id=con_id,
            underlying_con_id=stk_con_id,
            underlying_last=stk_last,
            expiry=expiry,
            strike=strike,
            right=right,
            multiplier=int(opt.get("multiplier") or 100),
            trading_class=str(opt.get("trading_class") or symbol),
            local_symbol=str(opt.get("local_symbol") or ""),
            penny_pilot=bool(opt.get("penny_pilot", True)),
            tick_increments=rule_increments,
            iv=opt_iv,
            delta=opt_delta,
            gamma=side_q.get("gamma"),
            theta=side_q.get("theta"),
            vega=side_q.get("vega"),
            volume=side_q.get("volume"),
            oi=side_q.get("oi"),
            md_type=opt_md_type,
        )
        prepared, message = prepare_ticket(
            data,
            market,
            now=rt.clock.now_utc(),
            resolve_stock_con_id=rt._resolve_stock_con_id_for_cond,
        )
        if prepared is None:
            return None, message
        prepared.con_id = con_id
        prepared.primary_exchange = ""
        prepared.long_name = name
        prepared.min_tick = float(opt.get("min_tick") or 0.01)
        prepared.quote_last = opt_last or ((opt_bid + opt_ask) / 2.0 if opt_bid > 0 and opt_ask > 0 else 0.0)
        prepared.quote_delayed = opt_delayed
        return prepared, ""

    last = stk_last
    bid = float(getattr(stk_quote, "bid", 0) or 0) if stk_quote is not None else 0.0
    ask = float(getattr(stk_quote, "ask", 0) or 0) if stk_quote is not None else 0.0
    pos_status: dict[str, bool] = {}
    pos = ticket_position(rt, symbol, sec_type="STK", con_id=stk_con_id, status_out=pos_status)
    qty = float(getattr(pos, "qty", 0) or 0) if pos is not None else 0.0
    avg = float(getattr(pos, "avg_cost", 0) or 0) if pos is not None else 0.0
    avail_close, blockers = _calc_available_close(rt, qty, symbol=symbol, sec_type="STK", con_id=stk_con_id)
    prepared, message = prepare_ticket(
        data,
        TicketMarket(
            last=last,
            bid=bid,
            ask=ask,
            position_qty=qty,
            position_avg=avg,
            position_query_failed=bool(pos_status.get("failed")),
            available_close_qty=avail_close,
            blocking_close_orders=blockers,
            name=name,
            sec_type="STK",
            con_id=stk_con_id,
            underlying_con_id=stk_con_id,
            underlying_last=last,
        ),
        now=rt.clock.now_utc(),
        resolve_stock_con_id=rt._resolve_stock_con_id_for_cond,
    )
    if prepared is None:
        return None, message
    prepared.con_id = stk_con_id
    prepared.primary_exchange = str(stk_row.get("primary_exchange") or "")
    prepared.long_name = name
    prepared.min_tick = float(stk_row.get("min_tick") or 0.01)
    prepared.quote_last = last
    prepared.quote_delayed = bool(getattr(stk_quote, "delayed", False)) if stk_quote is not None else False
    return prepared, ""


def order_ticket_context(
    rt: Any,
    symbol: str,
    *,
    sec_type: str = "STK",
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
    con_id: int = 0,
    one_shot: bool = False,
) -> dict:
    from ibkr_engine.order_ticket import clean_symbol

    sym = clean_symbol(symbol)
    status = order_ticket_status(rt)
    if not sym:
        status["ok"] = False
        status["message"] = "标的要填美股代码，例如 AAPL"
        return status
    want_sec = str(sec_type or "STK").strip().upper()
    want_exp = str(expiry or "").replace("-", "").strip()
    want_right = str(right or "").strip().upper()[:1]
    want_con = int(con_id or 0)
    try:
        want_strike = float(strike or 0)
    except (TypeError, ValueError):
        want_strike = 0.0
    quote = rt._book_quote(sym)
    last = float(getattr(quote, "last", 0) or 0) if quote is not None else 0.0
    bid = float(getattr(quote, "bid", 0) or 0) if quote is not None else 0.0
    ask = float(getattr(quote, "ask", 0) or 0) if quote is not None else 0.0
    close = float(getattr(quote, "close", 0) or 0) if quote is not None else 0.0
    chg = round(last - close, 4) if (last > 0 and close > 0) else None
    pct = round((last - close) / close * 100.0, 4) if (last > 0 and close > 0) else None

    position = None
    opt_contract = None
    opt_quote = None
    opt_ambiguous = False
    opt_choices: list[dict[str, Any]] = []
    if want_sec == "OPT" and want_exp and want_strike > 0 and want_right in {"C", "P"}:
        resolver = getattr(rt.broker, "resolve_option_contract", None)
        resolved_cid = want_con
        if callable(resolver):
            try:
                looked = resolver(sym, want_exp, want_strike, want_right, con_id=want_con)
            except TypeError:
                looked = resolver(sym, want_exp, want_strike, want_right)
            if looked.get("ok") and isinstance(looked.get("contract"), dict):
                opt = looked["contract"]
                resolved_cid = int(opt.get("con_id") or resolved_cid or 0)
                rule_ids = list(opt.get("market_rule_ids") or [])
                smart_rule = int(opt.get("smart_rule_id") or 0) or (int(rule_ids[0]) if rule_ids else 0)
                mr_fn = getattr(rt.broker, "market_rule_increments", None)
                increments = mr_fn(smart_rule) if callable(mr_fn) and smart_rule > 0 else []
                opt_contract = {
                    "con_id": resolved_cid,
                    "local_symbol": str(opt.get("local_symbol") or ""),
                    "trading_class": str(opt.get("trading_class") or sym),
                    "multiplier": int(opt.get("multiplier") or 100),
                    "min_tick": float(opt.get("min_tick") or 0.01),
                    "penny_pilot": bool(opt.get("penny_pilot", True)),
                    "tick_increments": [[float(lo), float(inc)] for lo, inc in increments],
                }
            elif looked.get("ambiguous"):
                opt_ambiguous = True
                opt_choices = list(looked.get("choices") or [])

        sq = _fetch_opt_single_quote(
            rt,
            sym,
            want_exp,
            want_strike,
            want_right,
            con_id=resolved_cid,
            one_shot=one_shot,
        )
        obid = float(sq.get("bid") or 0)
        oask = float(sq.get("ask") or 0)
        olast = float(sq.get("last") or 0)
        omid = round((obid + oask) / 2.0, 4) if (obid > 0 and oask > 0) else None
        ospread = round((oask - obid) / omid * 100.0, 1) if (omid and omid > 0) else None
        q_status = str(sq.get("quote_status") or ("ok" if (obid > 0 and oask > 0) else ("partial" if (obid > 0 or oask > 0 or olast > 0) else "none")))
        opt_quote = {
            "bid": obid or None,
            "ask": oask or None,
            "last": olast or None,
            "mid": omid,
            "spread_pct": ospread,
            "iv": sq.get("iv"),
            "delta": sq.get("delta"),
            "gamma": sq.get("gamma"),
            "theta": sq.get("theta"),
            "vega": sq.get("vega"),
            "volume": sq.get("volume"),
            "oi": sq.get("oi"),
            "md_type": int(sq.get("md_type") or 0),
            "delayed": int(sq.get("md_type") or 0) in {3, 4} or bool(sq.get("delayed")),
            "source": str(sq.get("source") or ""),
            "quote_at": str(sq.get("quote_at") or sq.get("updated_at") or ""),
            "quote_status": q_status,
            "fetched_at": str(sq.get("fetched_at") or ""),
            "error": str(sq.get("error") or ""),
        }

        pos = ticket_position(
            rt,
            sym,
            sec_type="OPT",
            expiry=want_exp,
            strike=want_strike,
            right=want_right,
            con_id=resolved_cid,
        )
        if pos is not None:
            qty = float(pos.qty)
            mult = float(getattr(pos, "multiplier", 100) or 100)
            raw_avg = float(pos.avg_cost or 0)
            avg = raw_avg / mult if mult > 0 else raw_avg
            pnl = float(pos.unrealized_pnl or 0)
            mkt_px = float(getattr(pos, "market_price", 0) or 0)
            if not pnl and mkt_px and avg:
                pnl = (mkt_px - avg) * qty * mult
            avail_close, blockers = _calc_available_close(
                rt,
                qty,
                symbol=sym,
                sec_type="OPT",
                con_id=resolved_cid or int(getattr(pos, "con_id", 0) or 0),
                expiry=want_exp,
                strike=want_strike,
                right=want_right,
            )
            position = {
                "qty": qty,
                "available_close_qty": avail_close,
                "blocking_close_orders": blockers,
                "avg": avg,
                "pnl": pnl,
                "sec_type": "OPT",
                "multiplier": int(mult),
                "expiry": want_exp,
                "strike": want_strike,
                "right": want_right,
                "con_id": int(getattr(pos, "con_id", 0) or resolved_cid or 0),
            }
    else:
        pos = ticket_position(rt, sym, sec_type="STK")
        if pos is not None:
            qty = float(pos.qty)
            avg = float(pos.avg_cost or 0)
            pnl = float(pos.unrealized_pnl or 0)
            if not pnl and last and avg:
                pnl = (last - avg) * qty
            avail_close, blockers = _calc_available_close(
                rt,
                qty,
                symbol=sym,
                sec_type="STK",
                con_id=int(getattr(pos, "con_id", 0) or 0),
            )
            position = {
                "qty": qty,
                "available_close_qty": avail_close,
                "blocking_close_orders": blockers,
                "avg": avg,
                "pnl": pnl,
                "sec_type": "STK",
                "multiplier": 1,
            }

    table = cached_company_names(getattr(rt.cfg, "company_names_path", None))
    entry = lookup_company(sym, table)
    disp = display_company_name(entry)
    if disp:
        name = disp
    else:
        row, _err = rt._resolve_one_stock(sym)
        name = str((row or {}).get("long_name") or sym)
    pending_drafts: list[dict[str, Any]] = []
    store = getattr(rt, "store", None)
    if store is not None and (hasattr(store, "pending_drafts") or hasattr(store, "list_drafts")):
        from ibkr_engine.state_machine import _parse_ts
        from ibkr_engine.trading.confirm_id import short_draft_id

        now_utc = rt.clock.now_utc()
        if hasattr(store, "pending_drafts"):
            raw_rows = list(reversed(list(store.pending_drafts() or [])))
        else:
            raw_rows = [
                r
                for r in (store.list_drafts() or [])
                if getattr(r, "state", None) in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}
            ]
        for row in raw_rows:
            if row.state not in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                continue
            extra_row = row.extra or {}
            exp_ts = str(getattr(row, "expires_at", None) or extra_row.get("expires_at") or "").strip()
            exp_dt = _parse_ts(exp_ts)
            is_exp = bool(exp_dt is not None and now_utc > exp_dt)
            row_id = str(getattr(row, "id", "") or "")
            short_id = str(getattr(row, "short_id", None) or short_draft_id(row_id)).upper()
            pending_drafts.append(
                {
                    "id": row_id,
                    "short_id": short_id,
                    "symbol": row.symbol,
                    "sec_type": str(getattr(row, "sec_type", None) or extra_row.get("sec_type") or "STK").upper(),
                    "side": row.side,
                    "qty": row.qty,
                    "order_type": row.order_type,
                    "limit_price": row.limit_price,
                    "expiry": str(extra_row.get("expiry") or ""),
                    "strike": extra_row.get("strike"),
                    "right": str(extra_row.get("right") or ""),
                    "state": row.state.value,
                    "state_zh": row.state_zh,
                    "expired": is_exp,
                    "source": str(extra_row.get("source") or ""),
                }
            )
            if len(pending_drafts) >= 12:
                break

    from ibkr_engine.trading.flatten_max import context_symbol_open_orders

    sym_open_orders = context_symbol_open_orders(
        rt, symbol=sym, sec_type=want_sec, expiry=want_exp, strike=want_strike, right=want_right, con_id=want_con
    )

    status.update(
        {
            "symbol": sym,
            "name": name,
            "last": last or None,
            "bid": bid or None,
            "ask": ask or None,
            "chg": chg,
            "pct": pct,
            "position": position,
            "open_orders": sym_open_orders,
            "opt_contract": opt_contract,
            "opt_quote": opt_quote,
            "opt_ambiguous": opt_ambiguous,
            "opt_choices": opt_choices,
            "pending_drafts": pending_drafts,
        }
    )
    return status


def _previews_store(rt: Any):
    store = getattr(rt, "_order_previews", None)
    if store is None:
        from ibkr_engine.order_preview import OrderPreviewStore

        store = OrderPreviewStore(clock=getattr(rt, "clock", None))
        setattr(rt, "_order_previews", store)
    return store


def order_preview_public(rt: Any, preview_id: str) -> dict | None:
    return _previews_store(rt).get_public(preview_id)


def dismiss_order_preview(rt: Any, preview_id: str) -> bool:
    return _previews_store(rt).mark_ai_dismissed(preview_id)


def order_ticket_preview(
    rt: Any,
    raw: dict,
    *,
    ai_initiated: bool = False,
    ai_run_id: str = "",
    draft_id: str = "",
    require_realtime_bbo: bool = False,
) -> dict:
    from ibkr_engine.order_ticket_unifier import (
        check_restricted_order_guards,
        normalize_unified_ticket_request,
    )

    norm = normalize_unified_ticket_request(
        rt,
        raw or {},
        ai_initiated=ai_initiated,
        require_realtime_bbo=require_realtime_bbo,
    )
    if not norm.get("ok"):
        err_resp: dict[str, Any] = {
            "ok": False,
            "placed": False,
            "confirmation_waived": False,
            "draft_id": "",
            "message": str(norm.get("error") or "无法生成下单预览"),
        }
        if norm.get("ambiguous"):
            err_resp["ambiguous"] = True
            err_resp["choices"] = list(norm.get("choices") or [])
        return err_resp

    norm_ticket = norm["ticket"]
    prepared, err = prepare_order_ticket(rt, norm_ticket, resolved_opt=norm.get("opt_contract"))
    if prepared is None:
        return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": err}
    restricted = bool(norm.get("is_restricted"))
    guard_err = check_restricted_order_guards(intent=prepared.intent, order_type=prepared.order_type, restricted=restricted)
    if guard_err:
        return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": guard_err}
    if prepared.intent == "flatten":
        from ibkr_engine.trading.flatten_max import attach_flatten_preview_orders

        attach_flatten_preview_orders(rt, prepared)
    issue_src = "ai_preview" if ai_initiated else (str(norm_ticket.get("source") or prepared.source or "ticket"))
    issue_raw = norm_ticket if (ai_initiated or require_realtime_bbo) else (raw or {})
    resolved_draft_id = draft_id if ai_initiated else (draft_id or str(norm_ticket.get("draft_id") or ""))
    if ai_initiated and ai_run_id:
        from ibkr_engine.order_action_preview import _CROSS_STORE_LOCK

        with _CROSS_STORE_LOCK:
            action_store = getattr(rt, "_order_action_previews", None)
            if action_store is not None and action_store.has_active_ai_run(ai_run_id):
                return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": "本轮对话已有一张未消费的改撤核对弹窗，请先处理当前核对窗后再发起下一条预览"}
            try:
                issued = _previews_store(rt).issue(issue_raw, prepared, source=issue_src, ai_initiated=ai_initiated, ai_run_id=ai_run_id, draft_id=resolved_draft_id, extra_sheet=prepared.sheet)
            except ValueError as exc:
                return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": str(exc)}
    else:
        try:
            issued = _previews_store(rt).issue(issue_raw, prepared, source=issue_src, ai_initiated=ai_initiated, ai_run_id=ai_run_id, draft_id=resolved_draft_id, extra_sheet=prepared.sheet)
        except ValueError as exc:
            return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": str(exc)}
    return {
        "ok": True,
        "placed": False,
        "confirmation_waived": False,
        "draft_id": issued.get("draft_id") or "",
        "preview_id": issued["preview_id"],
        "expires_at": issued["expires_at"],
        "expires_in_sec": issued["expires_in_sec"],
        "ai_initiated": bool(issued["ai_initiated"]),
        "canonical_payload": issued["canonical_payload"],
        "sheet": prepared.sheet,
        "message": "",
    }


def write_ticket_draft(
    rt: Any,
    prepared: Any,
    *,
    skip_whatif: bool = True,
    client_nonce: str = "",
    raw: dict | None = None,
):
    expires = (rt.clock.now_utc() + timedelta(minutes=CONFIRM_TTL_MIN)).isoformat()
    clean_nonce = re.sub(r"[^a-zA-Z0-9_-]+", "", str(client_nonce or ""))[:64]
    idem_key = f"ticket:{prepared.symbol}:{clean_nonce}" if clean_nonce else f"ticket:{uuid.uuid4().hex}"
    dig_exact, dig_nocon = _ticket_payload_digests(prepared, raw)
    if clean_nonce:
        existing = rt.store.get_by_idempotency(idem_key)
        if existing is not None:
            saved_exact = str((existing.extra or {}).get("payload_digest") or "")
            saved_nocon = str((existing.extra or {}).get("payload_digest_nocon") or "")
            if saved_exact and dig_exact != saved_exact and dig_nocon != saved_nocon:
                raise ValueError("conflict")
    source_draft_id = str((raw or {}).get("draft_id") or "").strip()
    extra = {
        "source": prepared.source or "ticket",
        "intent": prepared.intent,
        "tif": prepared.tif,
        "outside_rth": bool(prepared.outside_rth),
        "use_price_mgmt_algo": prepared.use_price_mgmt_algo,
        "algo_strategy": prepared.algo_strategy,
        "adaptive_priority": prepared.adaptive_priority,
        "sec_type": prepared.sec_type or "STK",
        "exchange": "SMART",
        "currency": "USD",
        "stop_price": prepared.stop_price,
        "name_zh": prepared.long_name,
        "primary_exchange": prepared.primary_exchange,
        "long_name": prepared.long_name,
        "min_tick": prepared.min_tick,
        "multiplier": int(prepared.multiplier or (100 if prepared.sec_type == "OPT" else 1)),
        "expiry": prepared.expiry,
        "strike": prepared.strike,
        "right": prepared.right,
        "trading_class": prepared.trading_class,
        "local_symbol": prepared.local_symbol,
        "penny_pilot": bool(prepared.penny_pilot),
        "trailing_percent": prepared.trailing_percent,
        "trail_amount": prepared.trail_amount,
        "lmt_price_offset": prepared.lmt_price_offset,
        "limit_offset": prepared.lmt_price_offset,
        "trail_stop_price": prepared.trail_stop_price,
        "good_till_date": prepared.good_till_date,
        "conditions": list(prepared.conditions or []),
        "conditions_cancel_order": bool(prepared.conditions_cancel_order),
        "conditions_ignore_rth": bool(prepared.conditions_ignore_rth),
        "conditions_zh": prepared.conditions_zh,
        "oca_pair": bool(prepared.oca_pair),
        "skip_whatif": bool(skip_whatif),
        "utterance": prepared.utterance,
        "expires_at": expires,
        "commission_est": prepared.commission,
        "gap_warning_zh": prepared.gap_warning_zh,
        "payload_digest": dig_exact,
        "payload_digest_nocon": dig_nocon,
    }
    if source_draft_id:
        extra["source_draft_id"] = source_draft_id
    if prepared.quote_last > 0:
        extra["quote"] = {
            "last": prepared.quote_last,
            "ts": rt.clock.now_utc().isoformat(),
            "delayed": bool(prepared.quote_delayed),
        }
    if getattr(prepared, "planned_take_profit_price", None) not in (None, "", 0):
        extra["planned_take_profit_price"] = float(prepared.planned_take_profit_price)
    raw_map = raw or {}
    if bool(raw_map.get("ai_initiated")) or str(prepared.source or "") == "ai_preview":
        extra["ai_initiated"] = True
    if raw_map.get("ai_run_id"):
        extra["ai_run_id"] = str(raw_map.get("ai_run_id") or "").strip()
    if raw_map.get("preview_ref"):
        extra["preview_ref"] = str(raw_map.get("preview_ref") or "").strip()
    ai_note_val = str(raw_map.get("ai_note") or raw_map.get("note") or "")[:160].strip()
    if ai_note_val:
        extra["ai_note"] = ai_note_val
    if prepared.legs:
        if not prepared.oca_pair:
            extra["bracket"] = True
        extra["legs"] = list(prepared.legs)
    intent = OrderIntent(
        idempotency_key=idem_key,
        strategy_id="ticket",
        rule_id="ticket",
        symbol=prepared.symbol,
        con_id=int(prepared.con_id),
        side=prepared.side,
        qty=float(prepared.qty),
        order_type=prepared.order_type,
        limit_price=float(prepared.limit_price),
        reason=prepared.sheet.get("direction_zh") or prepared.symbol,
        target_qty=float(prepared.qty),
        current_qty=0.0,
        notional_usd=float(prepared.notional),
        example=False,
        tif=prepared.tif,
        sec_type=prepared.sec_type or "STK",
        expires_at=expires,
        extra=extra,
    )
    draft, _created = rt.store.create_draft(intent)
    if draft.state == DraftState.DRAFT:
        draft = rt.store.transition(draft.id, DraftState.PENDING_CONFIRM, "ticket")
    return draft


def order_ticket_commit(
    rt: Any,
    raw: dict,
    *,
    actor: str,
    confirmed: bool,
    ack_over_limit: bool = False,
    ack_warnings: bool = False,
    client_nonce: str = "",
    preview_id: str = "",
    ai_initiated: bool = False,
) -> dict:
    from ibkr_engine.order_ticket import clean_symbol, owner_confirmation_error

    raw_dict = dict(raw or {})
    pid = str(preview_id or raw_dict.get("preview_id") or "").strip()
    if not confirmed:
        prepared, err = prepare_order_ticket(rt, raw_dict)
        if prepared is None:
            return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": err}
        return {
            "ok": False,
            "placed": False,
            "confirmation_waived": False,
            "draft_id": "",
            "sheet": prepared.sheet,
            "message": "还没有确认",
        }
    if not pid:
        return {
            "ok": False,
            "placed": False,
            "confirmation_waived": False,
            "draft_id": "",
            "status_code": 400,
            "message": "缺少下单预览凭证 preview_id，请先点击预览并核对",
        }

    nonce = str(client_nonce or raw_dict.get("client_nonce") or "").strip()
    clean_nonce = re.sub(r"[^a-zA-Z0-9_-]+", "", nonce)[:64]
    if clean_nonce:
        sym_hint = clean_symbol(str(raw_dict.get("symbol") or ""))
        existing = rt.store.get_by_idempotency(f"ticket:{sym_hint}:{clean_nonce}") if sym_hint else None
        if existing is not None:
            cand_prep, _cand_err = prepare_order_ticket(rt, raw_dict)
            if cand_prep is not None:
                cand_exact, cand_nocon = _ticket_payload_digests(cand_prep, raw_dict)
                saved_exact = str((existing.extra or {}).get("payload_digest") or "")
                saved_nocon = str((existing.extra or {}).get("payload_digest_nocon") or "")
                if saved_exact and cand_exact != saved_exact and cand_nocon != saved_nocon:
                    return {
                        "ok": False,
                        "placed": False,
                        "status": "conflict",
                        "status_code": 409,
                        "confirmation_waived": False,
                        "draft_id": "",
                        "message": "幂等键 client_nonce 与历史下单参数不一致，拒绝重放",
                    }
            if existing.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
                return {
                    "ok": True,
                    "placed": True,
                    "duplicate_prevented": True,
                    "status": existing.state.value,
                    "confirmation_waived": False,
                    "draft_id": existing.id,
                    "order_id": existing.ib_order_id,
                    "sheet": cand_prep.sheet if cand_prep else {},
                    "message": "同一确认请求已受理，跳过重复下单",
                    "toast": "已提交",
                }
            if existing.state == DraftState.SUBMITTING:
                return {
                    "ok": False,
                    "placed": False,
                    "duplicate_prevented": True,
                    "status": existing.state.value,
                    "confirmation_waived": False,
                    "draft_id": existing.id,
                    "sheet": cand_prep.sheet if cand_prep else {},
                    "message": "同一草稿正在提交中，请勿重复下单",
                    "toast": "正在提交中",
                }
            if existing.state == DraftState.PENDING_CONFIRM:
                return {
                    "ok": False,
                    "placed": False,
                    "status": "conflict",
                    "status_code": 409,
                    "confirmation_waived": False,
                    "draft_id": existing.id,
                    "message": "该幂等键正在等待风险二次确认，请在核对弹窗中完成提交",
                }
            return {
                "ok": False,
                "placed": False,
                "status": "conflict",
                "status_code": 409,
                "confirmation_waived": False,
                "draft_id": "",
                "message": "该幂等键对应的历史请求已结束，请重新发起预览",
            }

    consumed, perr = _previews_store(rt).consume(pid, raw_dict, strict_match=True)
    if consumed is None:
        code = 409 if "至少等待 1 秒" in perr else 400
        return {
            "ok": False,
            "placed": False,
            "confirmation_waived": False,
            "draft_id": "",
            "status_code": code,
            "message": perr,
        }
    commit_source_raw = dict(consumed["frozen_payload"])
    if nonce:
        commit_source_raw["client_nonce"] = nonce
    elif raw_dict.get("client_nonce"):
        commit_source_raw["client_nonce"] = raw_dict.get("client_nonce")
    consumed_ai = bool(consumed.get("ai_initiated"))
    commit_source_raw["preview_ref"] = f"{pid[:8]}...{pid[-4:]}" if len(pid) > 14 else pid
    if consumed.get("ai_run_id"):
        commit_source_raw["ai_run_id"] = str(consumed.get("ai_run_id") or "").strip()
    if consumed_ai:
        commit_source_raw["ai_initiated"] = True
        commit_source_raw["source"] = "ai_preview"

    prepared, err = prepare_order_ticket(rt, commit_source_raw)
    if prepared is None:
        return {"ok": False, "placed": False, "confirmation_waived": False, "draft_id": "", "message": err}
    if consumed_ai:
        prepared.source = "ai_preview"
    frozen_side = str(commit_source_raw.get("side") or "").strip().upper()
    if frozen_side and prepared.side != frozen_side:
        return {
            "ok": False,
            "placed": False,
            "status": "conflict",
            "status_code": 409,
            "confirmation_waived": False,
            "draft_id": "",
            "message": "目标持仓方向自预览后已发生变化，委托方向已漂移，请重新预览核对",
        }
    if prepared.intent in {"close", "oca_tp_sl", "flatten"}:
        frozen_con = int(commit_source_raw.get("con_id") or 0)
        if frozen_con > 0 and int(prepared.con_id or 0) > 0 and int(prepared.con_id) != frozen_con:
            return {"ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "message": "目标合约 conId 自预览后已发生变化，请重新预览核对"}
        if prepared.intent in {"close", "oca_tp_sl"}:
            frozen_qty = int(commit_source_raw.get("qty") or 0)
            if frozen_qty > 0 and int(round(float(prepared.qty or 0))) != frozen_qty:
                return {"ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "message": "可用可平仓数量自预览后已发生变化，请重新预览核对"}
    from ibkr_engine.order_ticket_unifier import check_restricted_order_guards, is_restricted_source

    commit_restricted = is_restricted_source(commit_source_raw, ai_initiated=consumed_ai) or is_restricted_source(
        {"source": consumed.get("source")}
    )
    commit_guard_err = check_restricted_order_guards(
        intent=prepared.intent,
        order_type=prepared.order_type,
        restricted=commit_restricted,
    )
    if commit_guard_err:
        return {"ok": False, "placed": False, "status": "rejected", "status_code": 403, "confirmation_waived": False, "draft_id": "", "message": commit_guard_err}
    raw = commit_source_raw
    block = owner_confirmation_error(
        {
            "channel": "panel",
            "actor": actor or "",
            "utterance": "",
            "confirmed_at": rt.clock.now_utc().isoformat(),
        }
    )
    if block:
        rt.store.audit(actor or "panel", "ticket_confirm_rejected", detail=block)
        return {
            "ok": False,
            "placed": False,
            "confirmation_waived": False,
            "draft_id": "",
            "message": block,
        }

    source_draft_id = str((raw or {}).get("draft_id") or "").strip()
    locked_source_id = ""
    if source_draft_id:
        with _SOURCE_DRAFT_LOCK:
            if source_draft_id in _SOURCE_DRAFT_INFLIGHT:
                return {
                    "ok": False,
                    "placed": False,
                    "status": "conflict",
                    "status_code": 409,
                    "confirmation_waived": False,
                    "draft_id": "",
                    "message": "源草稿正在提交中，请勿并发重复下单",
                }
            old = rt.store.get_draft(source_draft_id)
            if old is None or old.state not in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                return {
                    "ok": False,
                    "placed": False,
                    "status": "conflict",
                    "status_code": 409,
                    "confirmation_waived": False,
                    "draft_id": "",
                    "message": "源草稿不存在或已被处理，无法从该草稿下单",
                }
            _SOURCE_DRAFT_INFLIGHT.add(source_draft_id)
            locked_source_id = source_draft_id

    try:
        readonly = bool(rt.broker.readonly_status().confirmed)
        if not rt.cfg.trading_enabled:
            return {
                "ok": False,
                "placed": False,
                "status": "disabled",
                "status_code": 403,
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": "交易开关未打开，禁止提交（不写入草稿）",
                "toast": "交易开关未打开",
            }
        if readonly:
            return {
                "ok": False,
                "placed": False,
                "status": "readonly",
                "status_code": 403,
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": "IB Gateway 处于只读模式，禁止提交（不写入草稿）",
                "toast": "Gateway 只读模式",
            }
        from ibkr_engine.trading.order_ack import paper_account_guard_error

        paper_err = paper_account_guard_error(rt.cfg, rt.order_client or rt.broker)
        if paper_err:
            return {
                "ok": False,
                "placed": False,
                "status": "rejected",
                "status_code": 403,
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": paper_err,
                "toast": "模拟盘账号校验拦截",
            }
        from contextlib import nullcontext
        from ibkr_engine.trading.flatten_max import flatten_contract_lock, orchestrate_flatten_pre_submit

        flat_cm = flatten_contract_lock(rt, prepared) if prepared.intent == "flatten" else nullcontext()
        with flat_cm:
            if prepared.intent == "flatten":
                prepared, early_res = orchestrate_flatten_pre_submit(rt, prepared, commit_source_raw, actor=actor or "panel", lock_held=True)
                if early_res is not None or prepared is None:
                    return early_res or {"ok": False, "placed": False, "message": "平仓前置清场中止"}
            try:
                draft = write_ticket_draft(rt, prepared, client_nonce=nonce, raw=commit_source_raw)
            except ValueError as exc:
                if str(exc) == "conflict":
                    return {"ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "message": "幂等键 client_nonce 与历史下单参数不一致，拒绝重放"}
                raise
            if draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
                return {"ok": True, "placed": True, "duplicate_prevented": True, "status": draft.state.value, "confirmation_waived": False, "draft_id": draft.id, "order_id": draft.ib_order_id, "sheet": prepared.sheet, "message": "同一确认请求已受理，跳过重复下单", "toast": "已提交"}
            if draft.state == DraftState.SUBMITTING:
                return {"ok": False, "placed": False, "duplicate_prevented": True, "status": draft.state.value, "confirmation_waived": False, "draft_id": draft.id, "sheet": prepared.sheet, "message": "同一草稿正在提交中，请勿重复下单", "toast": "正在提交中"}
            if draft.state != DraftState.PENDING_CONFIRM:
                return {"ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": draft.id, "sheet": prepared.sheet, "message": f"该幂等键状态为 {draft.state_zh}，不能重复提交"}
            # 一阶段提交强制忽略客户端预填的风险放行标志，必须先经过服务端风控判定
            outcome = rt._confirm_order_page_click(draft.id, actor or "panel", ack_warnings=False, ack_over_limit=False)
        placed = bool(outcome.get("ok"))
        msg = str(outcome.get("message") or "")
        need_ack = bool(outcome.get("need_ack"))
        need_over_limit = bool(outcome.get("need_over_limit_ack") or "超过硬限制" in msg)
        if placed and source_draft_id and source_draft_id != draft.id:
            old = rt.store.get_draft(source_draft_id)
            if old is not None and old.state in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                rt.store.transition(old.id, DraftState.VETOED, f"superseded:{draft.id}")
        res = {
            "ok": placed,
            "placed": placed,
            "status": outcome.get("status"),
            "confirmation_waived": False,
            "draft_id": draft.id,
            "order_id": outcome.get("order_id"),
            "sheet": prepared.sheet,
            "message": msg,
            "toast": "已提交" if placed else msg,
        }
        if not placed and (need_ack or need_over_limit):
            risk_warnings = list(outcome.get("warnings") or [])
            risk_digest = _hash_risk_digest(
                need_ack=need_ack,
                need_over_limit=need_over_limit,
                warnings=risk_warnings,
                message=msg,
            )
            fresh = rt.store.get_draft(draft.id) or draft
            ex = dict(fresh.extra or {})
            ex["pending_risk_digest"] = risk_digest
            rt.store.set_extra(draft.id, ex)
            token, _terr = rt.issue_confirm_token(draft.id, action="submit", risk_digest=risk_digest)
            res["confirm_token"] = token
            res["risk_digest"] = risk_digest
            res["need_ack"] = need_ack
            res["need_over_limit_ack"] = need_over_limit
            res["warnings"] = risk_warnings
            res["margin"] = str(outcome.get("margin") or "")
        elif not placed:
            rt._retire_failed_panel_audit(draft.id, outcome)
        return res
    finally:
        if locked_source_id:
            with _SOURCE_DRAFT_LOCK:
                _SOURCE_DRAFT_INFLIGHT.discard(locked_source_id)


def order_ticket_whatif(rt: Any, raw: dict, *, actor: str = "panel") -> dict:
    """核对窗异步试算保证金/佣金（whatIf），不落库、不发正式单。"""
    from ibkr_engine.trading.submit import preview_what_if_detail

    prepared, err = prepare_order_ticket(rt, raw or {})
    if prepared is None:
        return {"ok": False, "margin": "拿不到", "warnings": [], "message": err}
    draft_like = SimpleNamespace(
        id="whatif",
        symbol=prepared.symbol,
        con_id=int(prepared.con_id),
        side=prepared.side,
        qty=float(prepared.qty),
        order_type=prepared.order_type,
        limit_price=float(prepared.limit_price),
        notional_usd=float(prepared.notional),
        extra={
            "source": "ticket",
            "sec_type": prepared.sec_type,
            "exchange": "SMART",
            "currency": "USD",
            "tif": prepared.tif,
            "outside_rth": bool(prepared.outside_rth),
            "use_price_mgmt_algo": prepared.use_price_mgmt_algo,
            "algo_strategy": prepared.algo_strategy,
            "adaptive_priority": prepared.adaptive_priority,
            "stop_price": prepared.stop_price,
            "primary_exchange": prepared.primary_exchange,
            "multiplier": prepared.multiplier,
            "expiry": prepared.expiry,
            "strike": prepared.strike,
            "right": prepared.right,
            "trading_class": prepared.trading_class,
            "local_symbol": prepared.local_symbol,
            "trailing_percent": prepared.trailing_percent,
            "trail_amount": prepared.trail_amount,
            "lmt_price_offset": prepared.lmt_price_offset,
            "limit_offset": prepared.lmt_price_offset,
            "trail_stop_price": prepared.trail_stop_price,
            "good_till_date": prepared.good_till_date,
            "conditions": list(prepared.conditions or []),
            "conditions_cancel_order": bool(prepared.conditions_cancel_order),
            "conditions_ignore_rth": bool(prepared.conditions_ignore_rth),
            "legs": list(prepared.legs or []),
        },
    )
    outcome, margin_states = preview_what_if_detail(
        rt.store,
        rt.cfg,
        rt.order_client or rt.broker,
        draft_like,
        actor=actor or "panel",
    )
    return {
        "ok": outcome.ok,
        "margin": outcome.margin or "拿不到",
        "margin_states": margin_states,
        "warnings": list(outcome.warnings or []),
        "message": outcome.message,
    }


def option_chain_view(
    rt: Any,
    symbol: str,
    expiry: str = "",
    *,
    center_strike: float = 0.0,
    owner: str = "",
    takeover: bool = True,
    strict_expiry: bool = False,
    window: int = 16,
    one_shot: bool = False,
    cache_only: bool = False,
    timeout: float | None = None,
) -> dict:
    """返回标的期权链到期日列表与当前选中到期日的 T 型报价（真值目录过滤、ATM 向外开流、持仓标记与主池租约）。"""
    from ibkr_engine.ib.option_catalog import option_session_meta
    from ibkr_engine.order_ticket import clean_symbol

    sym = clean_symbol(symbol)
    if not sym:
        return {"ok": False, "message": "标的要填美股代码"}
    params_fn = getattr(rt.broker, "option_chain_params", None)
    if not callable(params_fn):
        return {"ok": False, "message": "当前连接不支持期权链查询"}
    stk_quote = rt._book_quote(sym)
    und_last = float(getattr(stk_quote, "last", 0) or 0) if stk_quote is not None else 0.0
    params = params_fn(sym)
    if params.get("error") or not params.get("expirations"):
        return {
            "ok": False,
            "symbol": sym,
            "expirations": [],
            "rows": [],
            "message": str(params.get("error") or "没有期权链数据"),
        }
    now_et = rt.clock.now_et() if hasattr(rt.clock, "now_et") else rt.clock.now_utc()
    today = now_et.date()
    sess_meta = option_session_meta(now_et)
    exp_items: list[dict] = []
    for raw_exp in params.get("expirations") or []:
        s = str(raw_exp).replace("-", "")
        if len(s) != 8 or not s.isdigit():
            continue
        try:
            d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            continue
        dte = (d - today).days
        if dte < 0:
            continue
        exp_items.append({"value": s, "label": f"{s[:4]}-{s[4:6]}-{s[6:8]} ({dte}D)", "dte": dte})
    if not exp_items:
        return {"ok": False, "symbol": sym, "expirations": [], "rows": [], "message": "没有未到期合约"}
    want_exp = str(expiry or "").replace("-", "").strip()
    if want_exp and not any(item["value"] == want_exp for item in exp_items):
        if strict_expiry:
            return {
                "ok": False,
                "symbol": sym,
                "expirations": exp_items,
                "expiry": want_exp,
                "rows": [],
                "message": f"{sym} 没有到期日 {want_exp} 的期权链",
            }
        want_exp = exp_items[0]["value"]
    elif not want_exp:
        want_exp = exp_items[0]["value"]
    selected_dte = next((item["dte"] for item in exp_items if item["value"] == want_exp), 0)

    series_map = params.get("series_by_expiry") or {}
    exp_series = series_map.get(want_exp) if isinstance(series_map, dict) else None
    all_strikes = sorted(
        float(x)
        for x in ((exp_series.get("strikes") if isinstance(exp_series, dict) and exp_series.get("strikes") else None) or params.get("strikes") or [])
    )
    strikes_verified = False
    contracts_by_leg: dict[tuple[float, str], dict[str, Any]] | None = None
    cat_fn = getattr(rt.broker, "option_expiry_catalog", None)
    if callable(cat_fn):
        try:
            cat = cat_fn(
                sym,
                want_exp,
                underlying_con_id=int(params.get("underlying_con_id") or 0),
                timeout=0.0 if cache_only else 2.2,
            )
            if isinstance(cat, dict) and cat.get("verified") and cat.get("strikes"):
                all_strikes = sorted(float(x) for x in cat["strikes"])
                contracts_by_leg = dict(cat.get("contracts") or {})
                strikes_verified = True
        except Exception:
            pass

    atm_strike = None
    if all_strikes and und_last > 0:
        atm_strike = all_strikes[min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - und_last))]
    try:
        want_center = float(center_strike or 0.0)
    except (TypeError, ValueError):
        want_center = 0.0
    win = max(4, min(16, int(window or 16)))
    half = win // 2
    lo = 0
    hi = len(all_strikes)
    if all_strikes:
        if want_center > 0:
            target_idx = min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - want_center))
        elif und_last > 0:
            target_idx = min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - und_last))
        else:
            target_idx = len(all_strikes) // 2
        lo = max(0, target_idx - half)
        hi = min(len(all_strikes), lo + win)
        lo = max(0, hi - win)
        sliced = all_strikes[lo:hi]
    else:
        sliced = []

    held_map: dict[str, dict[str, float]] = {}
    if rt.broker.is_connected():
        try:
            for pos in rt.broker.positions() or []:
                if (
                    str(getattr(pos, "symbol", "") or "").upper() == sym
                    and str(getattr(pos, "sec_type", "") or "").upper() == "OPT"
                    and str(getattr(pos, "expiry", "") or "").replace("-", "") == want_exp
                    and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9
                ):
                    st_key = f"{float(getattr(pos, 'strike', 0) or 0):g}"
                    r_key = str(getattr(pos, "right", "") or "").upper()[:1]
                    if r_key in {"C", "P"}:
                        held_map.setdefault(st_key, {})[r_key] = float(pos.qty)
        except Exception:
            pass

    qres: dict[str, Any] = {"rows": [], "md_type": 0}
    if cache_only:
        cfn = getattr(rt.broker, "option_chain_cached_quotes", None)
        if callable(cfn):
            qres = cfn(sym, want_exp, sliced, owner=owner, max_strikes=win)
        else:
            qfn = getattr(rt.broker, "option_chain_quotes", None)
            if callable(qfn):
                try:
                    qres = qfn(sym, want_exp, sliced, timeout=0.0, owner=owner, takeover=False, one_shot=False, max_strikes=win)
                except TypeError:
                    qres = qfn(sym, want_exp, sliced)
    else:
        qfn = getattr(rt.broker, "option_chain_quotes", None)
        if callable(qfn):
            ref_px = want_center if want_center > 0 else und_last
            kw_extra: dict[str, Any] = {
                "owner": owner,
                "takeover": takeover,
                "one_shot": one_shot,
                "max_strikes": win,
                "ref_price": ref_px,
                "contracts_by_leg": contracts_by_leg,
            }
            if timeout is not None:
                kw_extra["timeout"] = float(timeout)
            try:
                qres = qfn(sym, want_exp, sliced, **kw_extra)
            except TypeError:
                try:
                    qres = qfn(
                        sym,
                        want_exp,
                        sliced,
                        owner=owner,
                        takeover=takeover,
                        one_shot=one_shot,
                        max_strikes=win,
                    )
                except TypeError:
                    try:
                        qres = qfn(sym, want_exp, sliced, owner=owner, takeover=takeover)
                    except TypeError:
                        qres = qfn(sym, want_exp, sliced)

    rows_by_strike = {round(float(r["strike"]), 4): r for r in (qres.get("rows") or [])}
    rows: list[dict] = []
    throttled_count = 0
    latest_bbo_at = ""
    for st in sliced:
        item = rows_by_strike.get(round(st, 4)) or {"strike": st, "call": {}, "put": {}}
        for side_key in ("call", "put"):
            leg = dict(item.get(side_key) or {})
            if contracts_by_leg:
                c_meta = contracts_by_leg.get((round(st, 4), "C" if side_key == "call" else "P"))
                if c_meta:
                    if int(c_meta.get("con_id") or 0) > 0:
                        leg.setdefault("con_id", int(c_meta["con_id"]))
                    if c_meta.get("min_tick"):
                        leg.setdefault("min_tick", float(c_meta["min_tick"]))
            bid = float(leg.get("bid") or 0)
            ask = float(leg.get("ask") or 0)
            olast = float(leg.get("last") or 0)
            if bid > 0 and ask > 0 and ask >= bid:
                mid = round((bid + ask) / 2.0, 4)
                leg["mid"] = round(mid, 2) if abs(mid - round(mid, 2)) < 1e-6 else mid
                leg["spread_pct"] = round((ask - bid) / mid * 100.0, 1) if mid > 0 else None
            else:
                leg.pop("mid", None)
                leg["spread_pct"] = None
            if not leg.get("quote_status"):
                if leg.get("throttled"):
                    leg["quote_status"] = "throttled"
                elif bid > 0 and ask > 0 and ask >= bid:
                    leg["quote_status"] = "ok"
                elif bid > 0 or ask > 0 or olast > 0:
                    leg["quote_status"] = "partial"
                elif leg.get("error"):
                    leg["quote_status"] = "error"
                elif leg.get("bid_state") == "no_quote" or leg.get("ask_state") == "no_quote" or leg.get("close") or leg.get("model_px"):
                    leg["quote_status"] = "no_market"
                else:
                    leg["quote_status"] = "none"
            if leg.get("quote_status") == "throttled":
                throttled_count += 1
            if not leg.get("quote_at") and leg.get("bbo_at"):
                leg["quote_at"] = str(leg["bbo_at"])
            elif not leg.get("quote_at") and leg.get("updated_at"):
                leg["quote_at"] = str(leg["updated_at"])
            leg.setdefault("quote_at", "")
            cand_ts = str(leg.get("bbo_at") or leg.get("quote_at") or "")
            if cand_ts and cand_ts > latest_bbo_at:
                latest_bbo_at = cand_ts
            item[side_key] = leg
        st_held = held_map.get(f"{st:g}")
        if st_held:
            item["held"] = st_held
        rows.append(item)
    lower_center = all_strikes[max(0, lo - half)] if lo > 0 else None
    upper_center = all_strikes[min(len(all_strikes) - 1, hi + max(0, half - 1))] if hi < len(all_strikes) else None
    msg = str(qres.get("error") or "")
    if not msg and throttled_count > 0:
        msg = "部分远端行权价受行情线或速率保护暂未展开，平值核心档已优先加载"
    quote_at_out = latest_bbo_at or str(qres.get("quote_at") or (qres.get("fetched_at") if one_shot else "") or "")
    out = {
        "ok": True,
        "symbol": sym,
        "underlying_con_id": int(params.get("underlying_con_id") or 0),
        "underlying_last": und_last or None,
        "expirations": exp_items[:24],
        "selected_expiry": want_exp,
        "selected_dte": selected_dte,
        "atm_strike": atm_strike,
        "center_strike": sliced[len(sliced) // 2] if sliced else None,
        "window": win,
        "one_shot": bool(one_shot),
        "market_open": bool(sess_meta["market_open"]),
        "session_label_zh": str(sess_meta["session_label_zh"]),
        "strikes_verified": bool(strikes_verified),
        "throttled_count": throttled_count,
        "quote_at": quote_at_out,
        "fetched_at": str(qres.get("fetched_at") or ""),
        "window_start": lo,
        "window_end": hi,
        "all_strikes_count": len(all_strikes),
        "has_lower": lo > 0,
        "has_upper": hi < len(all_strikes),
        "lower_center": lower_center,
        "upper_center": upper_center,
        "held_map": held_map,
        "md_type": int(qres.get("md_type") or 0),
        "owner": str(qres.get("owner") or owner or ""),
        "owner_conflict": bool(qres.get("owner_conflict")),
        "rows": rows,
        "message": msg,
    }
    if cache_only and not qres.get("owner_conflict") and (qres.get("pool_missing") or int(qres.get("missing_legs") or 0) > 0):
        out["_pool_needs_sync"] = True
    return out


def sync_option_chain_viewport(
    rt: Any,
    *,
    tab_id: str,
    symbol: str,
    expiry: str = "",
    center_strike: float = 0.0,
    window: int = 10,
    takeover: bool = True,
) -> dict:
    """供只读 WS 声明期权链视口租约：短超时差分开撤流，不阻塞事件循环。"""
    owner = f"{str(tab_id or '').strip()}_chain_tab" if str(tab_id or "").strip() else "ws_chain_tab"
    return option_chain_view(
        rt,
        symbol,
        expiry=expiry,
        center_strike=center_strike,
        owner=owner,
        takeover=takeover,
        window=max(4, min(16, int(window or 10))),
        one_shot=False,
        cache_only=False,
        timeout=0.2,
    )


def build_option_chain_push(
    rt: Any,
    *,
    tab_id: str,
    symbol: str,
    expiry: str = "",
    center_strike: float = 0.0,
    window: int = 10,
) -> dict | None:
    """供只读 WS 推送泵纯内存读取当前期权视口状态（零 IB 出站、零阻塞）。"""
    owner = f"{str(tab_id or '').strip()}_chain_tab" if str(tab_id or "").strip() else "ws_chain_tab"
    win = max(4, min(16, int(window or 10)))
    res = option_chain_view(
        rt, symbol, expiry=expiry, center_strike=center_strike,
        owner=owner, takeover=False, window=win, one_shot=False, cache_only=True,
    )
    if not isinstance(res, dict) or not res.get("ok"):
        return None
    if res.pop("_pool_needs_sync", False) and not res.get("owner_conflict"):
        healed = option_chain_view(
            rt, symbol, expiry=expiry, center_strike=center_strike,
            owner=owner, takeover=False, window=win, one_shot=False, cache_only=False, timeout=0.0,
        )
        if isinstance(healed, dict) and healed.get("ok"):
            healed.pop("_pool_needs_sync", None)
            res = healed
    return res


def release_option_chain(rt: Any, owner: str = "") -> dict:
    fn = getattr(rt.broker, "release_option_chain_pool", None)
    if not callable(fn):
        return {"ok": True, "released": 0}
    try:
        cnt = fn(owner=owner)
    except TypeError:
        cnt = fn()
    return {"ok": True, "released": int(cnt or 0)}


def issue_global_cancel_token(rt: Any) -> str:
    token = secrets.token_urlsafe(18)
    expires = (rt.clock.now_utc() + timedelta(seconds=120)).isoformat()
    rt.store.set_meta("global_cancel_token", json.dumps({"token": token, "expires_at": expires}))
    return token


def confirm_global_cancel(rt: Any, token: str, *, actor: str = "panel", channel: str = "panel") -> dict:
    from ibkr_engine.trading.submit import global_cancel_confirmed

    if str(channel or "").strip().lower() != "panel":
        return {"ok": False, "status": "rejected", "message": "一键全撤仅允许在面板由本人二次确认触发"}
    err = rt.store.claim_global_cancel_token(token, rt.clock.now_utc())
    if err:
        return {"ok": False, "status": "rejected", "message": err}
    outcome = global_cancel_confirmed(
        rt.store,
        rt.cfg,
        rt.order_client or rt.broker,
        {
            "channel": "panel",
            "actor": actor or "panel",
            "confirmed_at": rt.clock.now_utc().isoformat(),
            "utterance": "",
        },
    )
    return {"ok": outcome.ok, "status": outcome.status, "message": outcome.message}


def parse_voice_order_ticket(rt: Any, text: str, *, default_symbol: str = "") -> dict:
    """语音口令 → 统一安全门 + 标准化下单载荷 → 经单源 order_ticket_preview 生成核对单（不自动报单）。"""
    from ibkr_engine.voice_local_intent import _apply_explicit_bbo_flag, validate_utterance_safety
    from ibkr_engine.voice_order.parser import parse_voice_order

    safety_err = validate_utterance_safety(text)
    if safety_err:
        return {"ok": False, "utterance": text, "partial": {}, "message": safety_err}
    parsed = parse_voice_order(
        text,
        names=cached_company_names(rt.cfg.company_names_path),
        default_symbol=default_symbol,
        now=rt.clock.now_utc(),
    )
    if not parsed.get("ok"):
        out = {
            "ok": False,
            "utterance": text,
            "partial": parsed.get("partial") or {},
            "message": str(parsed.get("message") or "未能识别完整下单指令"),
        }
        if parsed.get("kind"):
            out["kind"] = parsed["kind"]
        if parsed.get("range_query"):
            out["range_query"] = parsed["range_query"]
        return out
    payload = dict(parsed["payload"])
    payload["source"] = "voice_ticket"
    payload["utterance"] = text.strip()
    require_bbo = _apply_explicit_bbo_flag(text, payload)
    preview = order_ticket_preview(rt, payload, ai_initiated=False, require_realtime_bbo=require_bbo)
    if not preview.get("ok"):
        return {
            "ok": False,
            "utterance": text,
            "partial": payload,
            "message": str(preview.get("message") or "无法生成下单预览"),
        }
    return {
        "ok": True,
        "utterance": text.strip(),
        "preview_id": preview["preview_id"],
        "payload": dict(preview["canonical_payload"]),
        "sheet": preview["sheet"],
        "message": "",
    }
