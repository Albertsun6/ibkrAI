"""单源下单预检与载荷归一化模块（ADR-0022）。

安全红线：
1. 物理隔离任何真实发单入口（绝不导入 trading.submit，绝不调用 placeOrder/transmit/reqGlobalCancel）。
2. 手动票据、票据内嵌语音（/api/voice-order/parse）、全局语音（/api/voice-order/local-dispatch）与 AI 副驾
   共用本模块进行标的、单型、受限来源、期权单次合约消歧、price_mode/实时 L1 BBO 及保护腿字段归一化。
3. 凡 ai_initiated=True 或 source 属于 RESTRICTED_NON_MANUAL_SOURCES，服务端硬性封禁五类无保护单
   （MKT / MOC / LOC / STP / TRAIL）与 flatten，且单次预览内期权仅解析一次合约（commit 仍独立复核）。
"""

from __future__ import annotations

from typing import Any

from ibkr_engine.order_ticket import clean_symbol
from ibkr_engine.prompts import msg as _pmsg

RESTRICTED_NON_MANUAL_SOURCES: frozenset[str] = frozenset({"ai_preview", "voice", "voice_ticket"})
AI_VOICE_FORBIDDEN_ORDER_TYPES: frozenset[str] = frozenset({"MKT", "MOC", "LOC", "STP", "TRAIL"})


def is_restricted_source(raw: dict[str, Any] | None, *, ai_initiated: bool = False) -> bool:
    if ai_initiated:
        return True
    src = str((raw or {}).get("source") or "").strip().lower()
    return src in RESTRICTED_NON_MANUAL_SOURCES


def check_restricted_order_guards(
    *,
    intent: str,
    order_type: str,
    restricted: bool,
) -> str:
    """对受限来源（AI / 语音 / 回票据微调的语音 AI 单）施加服务端硬门禁。"""
    if not restricted:
        return ""
    if str(intent or "").strip().lower() == "flatten":
        return _pmsg("ticket.flatten_panel_only")
    ot = str(order_type or "").strip().upper()
    if ot in AI_VOICE_FORBIDDEN_ORDER_TYPES:
        return _pmsg("ticket.ai_no_unprotected", order_type=ot)
    return ""


def _resolve_stk_price_mode(
    rt: Any,
    *,
    symbol: str,
    raw_ticket: dict[str, Any],
    intent_val: str,
    require_realtime_bbo: bool,
) -> str:
    pm = str(raw_ticket.get("price_mode") or "").strip().lower()
    if not pm or raw_ticket.get("limit_price") not in (None, "", 0):
        return ""
    q = rt._book_quote(symbol)
    if q is None:
        if require_realtime_bbo:
            return f"暂无 {symbol} 实时行情，无法按「现价」填充限价，请明确报出具体限价"
        return ""
    q_md = int(getattr(q, "market_data_type", 0) or 0)
    q_delayed = bool(getattr(q, "delayed", False))
    if require_realtime_bbo and (q_md != 1 or q_delayed):
        return "当前行情非实时 L1（延迟或冻结），禁止按「现价」代填买一/卖一，请明确报出具体限价"
    q_bid = float(getattr(q, "bid", 0) or 0)
    q_ask = float(getattr(q, "ask", 0) or 0)
    q_last = float(getattr(q, "last", 0) or 0)

    from ibkr_engine.us_session import session_status

    in_ext_sess = bool(session_status(rt.clock.now_et(), for_orders=True).get("extended"))
    if bool(raw_ticket.get("outside_rth")) or in_ext_sess:
        if q_bid <= 0 or q_ask <= q_bid:
            return "盘外/全时段缺少有效买一/卖一盘口报价，禁止自动按「现价」代填，请明确报出具体限价"
        ext_mid = (q_bid + q_ask) / 2.0
        if ext_mid > 0 and (q_ask - q_bid) / ext_mid > 0.01:
            return f"盘外/全时段盘口价差达 {(q_ask - q_bid) / ext_mid * 100:.2f}%（超过 1.0%），禁止自动按「现价」代填，请明确报出具体限价"

    side_eff = str(raw_ticket.get("side") or "").strip().upper()
    if not side_eff and intent_val == "close":
        try:
            from ibkr_engine.engine_ticket_queries import ticket_position

            pos = ticket_position(rt, symbol, sec_type="STK")
        except Exception:
            pos = None
        if pos is not None and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9:
            side_eff = "SELL" if float(pos.qty) > 0 else "BUY"

    if pm == "bid" and q_bid > 0:
        raw_ticket["limit_price"] = q_bid
    elif pm == "ask" and q_ask > 0:
        raw_ticket["limit_price"] = q_ask
    elif pm == "natural":
        if side_eff == "BUY" and q_ask > 0:
            raw_ticket["limit_price"] = q_ask
        elif side_eff == "SELL" and q_bid > 0:
            raw_ticket["limit_price"] = q_bid
        elif require_realtime_bbo:
            return "当前缺少实时买一/卖一盘口报价，禁止按「现价」代填限价，请明确报出限价"
        elif q_last > 0:
            raw_ticket["limit_price"] = q_last
    elif pm == "mid" and q_bid > 0 and q_ask > 0:
        raw_ticket["limit_price"] = round((q_bid + q_ask) / 2.0, 2)
    elif require_realtime_bbo:
        return "当前缺少实时买一/卖一盘口报价，禁止按「现价」代填限价，请明确报出限价"
    elif q_last > 0:
        raw_ticket["limit_price"] = q_last
    return ""


def _resolve_opt_bbo_price_mode(
    rt: Any,
    *,
    symbol: str,
    exp: str,
    strike: float,
    right: str,
    want_con: int,
    raw_ticket: dict[str, Any],
    intent_val: str,
) -> str:
    from ibkr_engine.engine_ticket_queries import _fetch_opt_single_quote, ticket_position

    opt_q = _fetch_opt_single_quote(rt, symbol, exp, strike, right, con_id=want_con)
    opt_md = int(opt_q.get("md_type") or 0)
    if opt_md != 1 or bool(opt_q.get("delayed")):
        return "当前期权行情非实时 L1，禁止按现价/盘口代填限价，请明确报出具体限价"
    o_bid = float(opt_q.get("bid") or 0)
    o_ask = float(opt_q.get("ask") or 0)
    pm = str(raw_ticket.get("price_mode") or "").strip().lower()
    if pm == "bid":
        if o_bid <= 0:
            return "当前缺少期权实时买一报价，禁止按「买一」代填，请明确报出限价"
        raw_ticket["limit_price"] = o_bid
    elif pm == "ask":
        if o_ask <= 0:
            return "当前缺少期权实时卖一报价，禁止按「卖一」代填，请明确报出限价"
        raw_ticket["limit_price"] = o_ask
    elif pm == "mid":
        if o_bid <= 0 or o_ask <= 0:
            return "当前缺少期权实时买一/卖一报价，禁止按「中间价」代填，请明确报出限价"
        raw_ticket["limit_price"] = round((o_bid + o_ask) / 2.0, 4)
    elif pm == "natural":
        side_eff = str(raw_ticket.get("side") or "").strip().upper()
        if not side_eff and intent_val == "close":
            pos = ticket_position(rt, symbol, sec_type="OPT", expiry=exp, strike=strike, right=right, con_id=want_con)
            if pos is not None and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9:
                side_eff = "SELL" if float(pos.qty) > 0 else "BUY"
        if side_eff == "BUY" and o_ask > 0:
            raw_ticket["limit_price"] = o_ask
        elif side_eff == "SELL" and o_bid > 0:
            raw_ticket["limit_price"] = o_bid
        else:
            return "当前缺少期权实时买一/卖一报价，禁止按「现价」代填，请明确报出限价"
    else:
        o_last = float(opt_q.get("last") or 0)
        if o_last > 0:
            raw_ticket["limit_price"] = o_last
        elif o_bid > 0 and o_ask > 0:
            raw_ticket["limit_price"] = round((o_bid + o_ask) / 2.0, 4)
        else:
            return "当前缺少期权实时买一/卖一报价，禁止按「现价」代填，请明确报出限价"
    return ""


def normalize_unified_ticket_request(
    rt: Any,
    raw: dict[str, Any] | None,
    *,
    ai_initiated: bool = False,
    require_realtime_bbo: bool = False,
) -> dict[str, Any]:
    """统一归一化手动/语音/AI 下单请求，并在单次预览内完成受限门禁、期权消歧、BBO 取价与保护腿转换。"""
    a = dict(raw or {})
    restricted = is_restricted_source(a, ai_initiated=ai_initiated)
    sym = clean_symbol(str(a.get("symbol") or ""))
    if not sym:
        return {"ok": False, "error": "标的要填美股代码，例如 AAPL"}

    sec_type = str(a.get("sec_type") or "STK").strip().upper() or "STK"
    if sec_type not in {"STK", "OPT"}:
        return {"ok": False, "error": "仅支持 STK 正股或 OPT 单腿期权"}

    raw_intent = str(a.get("intent") or "").strip().lower()
    order_type = str(a.get("order_type") or ("OCA" if raw_intent == "oca_tp_sl" else "LMT")).strip().upper() or "LMT"
    intent_val = "oca_tp_sl" if (raw_intent == "oca_tp_sl" or order_type == "OCA") else (raw_intent or "open")
    guard_err = check_restricted_order_guards(intent=intent_val, order_type=order_type, restricted=restricted)
    if guard_err:
        return {"ok": False, "error": guard_err}

    raw_side = str(a.get("side") or "").strip().upper()
    if raw_side in {"买入", "BOT", "B"}:
        raw_side = "BUY"
    elif raw_side in {"卖出", "SLD", "S"}:
        raw_side = "SELL"

    # 校验 open 数量必须为明确正整数（受限入口严禁代猜默认数量）
    raw_qty = a.get("qty")
    if restricted:
        if raw_qty in (None, ""):
            if intent_val not in {"close", "oca_tp_sl"}:
                return {"ok": False, "error": "开仓必须明确指定数量 qty（正整数），绝不代猜默认股数或张数"}
            qty_val: Any = None
        else:
            if isinstance(raw_qty, bool):
                return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}
            try:
                qty_f = float(raw_qty)
            except (TypeError, ValueError):
                return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}
            if qty_f <= 0 or abs(qty_f - round(qty_f)) > 1e-6:
                return {"ok": False, "error": "数量 qty 必须是大于 0 的整数"}
            qty_val = int(round(qty_f))
    else:
        qty_val = raw_qty

    exp = str(a.get("expiry") or "").replace("-", "").strip()
    right = str(a.get("right") or "").strip().upper()[:1]
    raw_con = a.get("con_id")
    if raw_con in (None, ""):
        want_con = 0
    elif isinstance(raw_con, bool):
        return {"ok": False, "error": "con_id 必须是整数"}
    else:
        try:
            con_f = float(raw_con)
            if abs(con_f - round(con_f)) > 1e-9 or con_f < 0:
                return {"ok": False, "error": "con_id 必须是非负整数"}
            want_con = int(round(con_f))
        except (TypeError, ValueError):
            return {"ok": False, "error": "con_id 必须是非负整数"}
    try:
        strike = float(a.get("strike") or 0)
    except (TypeError, ValueError):
        strike = 0.0

    resolved_opt: dict[str, Any] | None = None
    if sec_type == "OPT":
        if not exp or right not in {"C", "P"} or strike <= 0:
            return {"ok": False, "error": "期权下单预览必须指定 expiry、strike 和 right (C/P)"}
        resolver = getattr(rt.broker, "resolve_option_contract", None)
        if callable(resolver):
            try:
                looked = resolver(sym, exp, strike, right, con_id=want_con)
            except TypeError:
                looked = resolver(sym, exp, strike, right)
            if not looked.get("ok"):
                if looked.get("ambiguous"):
                    return {
                        "ok": False,
                        "ambiguous": True,
                        "choices": list(looked.get("choices") or []),
                        "error": str(looked.get("error") or "期权存在多个合约，请指定 con_id"),
                    }
                return {"ok": False, "error": str(looked.get("error") or f"查不到 {sym} {exp} {strike:g}{right} 期权合约")}
            if isinstance(looked.get("contract"), dict):
                resolved_opt = dict(looked["contract"])
                if not want_con and resolved_opt.get("con_id"):
                    want_con = int(resolved_opt["con_id"])

    from ibkr_engine.order_ticket import _flag as _parse_flag

    ticket = dict(a)
    if restricted or ai_initiated:
        for _internal_k in ("draft_id", "preview_id", "client_nonce", "ai_initiated", "expected_cancel_keys"):
            ticket.pop(_internal_k, None)
    ticket["symbol"] = sym
    ticket["sec_type"] = sec_type
    ticket["side"] = raw_side
    ticket["intent"] = intent_val
    ticket["qty"] = qty_val
    ticket["order_type"] = order_type
    ticket["price_mode"] = str(a.get("price_mode") or "").strip().lower()
    from ibkr_engine.order_ticket import normalize_trading_session

    ticket["tif"] = str(a.get("tif") or "DAY").strip().upper() or "DAY"
    ticket["good_till_date"] = str(a.get("good_till_date") or "").strip()
    norm_rth, norm_early, sess_err = normalize_trading_session(a)
    if sess_err:
        return {"ok": False, "error": sess_err}
    ticket["outside_rth"] = norm_rth
    ticket["include_early"] = norm_early
    if ai_initiated:
        ticket["source"] = "ai_preview"
    elif str(a.get("source") or "").strip():
        ticket["source"] = str(a.get("source") or "").strip().lower()
    if a.get("note") and not ticket.get("ai_note"):
        ticket["ai_note"] = str(a.get("note") or "")[:160].strip()
    if not ticket.get("utterance") and (a.get("utterance") or a.get("note")):
        ticket["utterance"] = str(a.get("utterance") or a.get("note") or "").strip()[:120]

    if sec_type == "OPT":
        ticket["expiry"] = exp
        ticket["strike"] = strike
        ticket["right"] = right
        if want_con > 0:
            ticket["con_id"] = want_con
        if ticket["price_mode"] and ticket.get("limit_price") in (None, "", 0) and require_realtime_bbo:
            opt_bbo_err = _resolve_opt_bbo_price_mode(
                rt,
                symbol=sym,
                exp=exp,
                strike=strike,
                right=right,
                want_con=want_con,
                raw_ticket=ticket,
                intent_val=intent_val,
            )
            if opt_bbo_err:
                return {"ok": False, "error": opt_bbo_err}
    elif ticket["price_mode"] and ticket.get("limit_price") in (None, "", 0):
        stk_bbo_err = _resolve_stk_price_mode(
            rt,
            symbol=sym,
            raw_ticket=ticket,
            intent_val=intent_val,
            require_realtime_bbo=require_realtime_bbo,
        )
        if stk_bbo_err:
            return {"ok": False, "error": stk_bbo_err}

    # 统一归一化简写止盈/止损与正股触发保护腿
    if a.get("take_profit_price") not in (None, "") and a.get("take_profit") is not False:
        ticket["take_profit"] = True
        ticket["take_profit_price"] = a.get("take_profit_price")
    elif a.get("take_profit") not in (None, "", 0, "0", False, True) and ticket.get("take_profit_price") in (None, ""):
        ticket["take_profit"] = True
        ticket["take_profit_price"] = a.get("take_profit")

    if a.get("take_profit_underlying_price") not in (None, "", 0) and sec_type == "OPT":
        ticket["take_profit_underlying_trigger"] = {
            "op": "ge" if right == "C" else "le",
            "price": a.get("take_profit_underlying_price"),
            "trigger_method": 3,
        }

    if a.get("stop_loss_underlying_price") not in (None, "", 0) and sec_type == "OPT":
        if a.get("stop_loss_price") not in (None, "", 0):
            return {"ok": False, "error": "正股触发止损（LMT）与期权止损触发价（STP LMT）不可同时传入"}
        if a.get("stop_loss_limit") in (None, "", 0):
            return {"ok": False, "error": "正股触发止损 LMT 必须明确指定保护限价 stop_loss_limit"}
        ticket["stop_loss"] = True
        ticket["stop_loss_order_type"] = "LMT"
        ticket["stop_loss_limit"] = a.get("stop_loss_limit")
        ticket["stop_loss_underlying_trigger"] = {
            "op": "le" if right == "C" else "ge",
            "price": a.get("stop_loss_underlying_price"),
            "trigger_method": 3,
        }
    elif a.get("stop_loss_price") not in (None, "") and a.get("stop_loss") is not False:
        ticket["stop_loss"] = True
        ticket["stop_loss_price"] = a.get("stop_loss_price")
        if a.get("stop_loss_limit") not in (None, ""):
            ticket["stop_loss_limit"] = a.get("stop_loss_limit")
    elif a.get("stop_loss") not in (None, "", 0, "0", False, True) and ticket.get("stop_loss_price") in (None, ""):
        ticket["stop_loss"] = True
        ticket["stop_loss_price"] = a.get("stop_loss")

    if isinstance(a.get("underlying_trigger"), dict) and a["underlying_trigger"].get("price") not in (None, ""):
        ticket["underlying_trigger"] = dict(a["underlying_trigger"])
    if a.get("planned_take_profit_price") not in (None, ""):
        ticket["planned_take_profit_price"] = a.get("planned_take_profit_price")

    return {
        "ok": True,
        "ticket": ticket,
        "opt_contract": resolved_opt,
        "is_restricted": restricted,
    }
