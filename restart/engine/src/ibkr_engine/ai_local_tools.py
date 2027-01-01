"""本机全栈受控 AI 工具与冻结确认卡执行器（ADR-0022）。

安全红线：
1. 绝对禁止导入报单执行模块或最大可买试算模块，绝不触发真实报单或全局撤单。
2. order_budget_estimate 纯内存只读计算，仅读取账户快照、持仓与估算佣金公式，零 IBKR pacing 消耗。
3. manage_bookkeeping 全引擎强制走 confirm_card；所有本地写操作均冻结目标快照并在确认后经白名单执行器表落盘并记审计日志。
"""

from __future__ import annotations

import logging
import math
from typing import Any

from ibkr_engine import features
from ibkr_engine.bookkeeping import (
    add_bookkeeping_entry,
    build_bookkeeping_summary,
    delete_bookkeeping_entry,
    fetch_live_positions_safe,
    list_bookkeeping_entries,
    list_people,
)
from ibkr_engine.company_names import cached_company_names, display_company_name
from ibkr_engine.engine_flex import effective_flex_report_meta
from ibkr_engine.order_presets import load_order_presets
from ibkr_engine.order_ticket import clean_symbol, estimated_commission
from ibkr_engine.picks_manual import add_member, manual_path
from ibkr_engine.owner_change import _report
from ibkr_engine.pnl_reports import get_fill_pairing_detail, preview_fill_manual_pairing
from ibkr_engine.row_numbers import number_executions, number_journal
from ibkr_engine.trade_time_analytics import (
    DATE_PRESETS,
    ET,
    SESSION_GROUPS,
    SESSION_LABEL_MAP,
    _parse_iso_date,
    build_pnl_time_report,
    build_trades_history,
    resolve_et_date_range,
)
from ibkr_engine.trader_reports import build_subbook_report, infer_us_trade_date
from ibkr_engine.version_info import version_payload

log = logging.getLogger("ibkr_engine")


def _company_name_map(engine: Any) -> dict[str, str]:
    try:
        cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
        if not cpath:
            return {}
        raw_map = cached_company_names(cpath) or {}
        return {str(k).upper(): display_company_name(v) for k, v in raw_map.items() if k}
    except Exception:
        return {}


def _raw_execs_and_pairings(engine: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    cached_fn = getattr(engine.store, "cached_observed_executions", None)
    raw = list(cached_fn()) if callable(cached_fn) else [dict(r) for r in engine.store.list_observed_executions()]
    return raw, engine.store.list_manual_pairings()


def _record_panel_audit(engine: Any, actor: str, action: str, detail: str, ip: str = "") -> None:
    try:
        audit_fn = getattr(engine.store, "audit", None)
        if callable(audit_fn):
            audit_fn(actor or "panel", action, detail=detail, ip=ip or "127.0.0.1")
    except Exception:
        log.warning("记录 AI 确认卡审计失败: %s", action, exc_info=True)


def _word_error(name: str, value: str, known: Any) -> str:
    """认不出的词直说，不当成默认值算出一个看着对的数。"""
    return "" if not value or value.lower() in known else f"不支持的 {name}：{value}（可用 {' / '.join(sorted(known))}）"


def _date_error(a: dict[str, Any]) -> str:
    """写错的日期直说，不当成没写、悄悄放大范围。"""
    for name in ("start_date", "end_date"):
        value = str(a.get(name) or "").strip()
        if value and _parse_iso_date(value) is None:
            return f"不认识的 {name}：{value}（要写成 YYYY-MM-DD，而且真有这一天）"
    return ""


def tool_trades_and_time_analytics(engine: Any, a: dict[str, Any]) -> dict[str, Any]:
    """只读查询挂单级交易历史（#trades）与美东最佳时间盈亏分析（#returns?tab=best_time）。"""
    mode = str(a.get("mode") or "trades").strip().lower() or "trades"
    if mode not in {"trades", "best_time"}:
        return {"ok": False, "error": f"不支持的 mode：{mode}（仅支持 trades | best_time）"}
    session_f = str(a.get("session") or "all").strip() or "all"
    side_f = str(a.get("side") or "all").strip() or "all"
    if error := (
        _word_error("preset", str(a.get("preset") or "").strip(), DATE_PRESETS)
        or _word_error("session", session_f, {"all", *SESSION_LABEL_MAP, *SESSION_GROUPS})
        or _word_error("side", side_f, {"all", "buy", "sell", "bot", "sld"})
        or _word_error("time_basis", str(a.get("time_basis") or "").strip(), {"entry", "exit"})
        or _date_error(a)
    ):
        return {"ok": False, "error": error}
    raw_execs, manual = _raw_execs_and_pairings(engine)
    people = list_people(engine.store, include_inactive=True)
    assignments = engine.store.list_ledger_owner_assignments()
    default_trader = engine.store.get_default_trade_person()
    default_history = engine.store.get_owner_default_history()
    trader_config = engine.store.get_trader_config()
    nmap = _company_name_map(engine)
    preset = str(a.get("preset") or "").strip()
    start_str = str(a.get("start_date") or "").strip()
    end_str = str(a.get("end_date") or "").strip()
    trader = str(a.get("trader") or "all").strip() or "all"
    symbol = clean_symbol(str(a.get("symbol") or "")) or ""

    if mode == "best_time":
        time_basis = str(a.get("time_basis") or "entry").strip().lower() or "entry"
        rep = build_pnl_time_report(
            raw_executions=raw_execs,
            manual_pairings=manual,
            manual_match_groups=(
                engine.store.list_manual_match_groups()
                if hasattr(engine.store, "list_manual_match_groups")
                else []
            ),
            assignments=assignments,
            default_trader=default_trader,
            people=people,
            name_lookup=nmap,
            preset=preset,
            start_str=start_str,
            end_str=end_str,
            trader_filter=trader,
            symbol_filter=symbol,
            time_basis=time_basis,
            default_history=default_history,
            trader_config=trader_config,
        )
        ta = rep.get("time_analytics") or {}
        return {
            "ok": True,
            "mode": "best_time",
            "start_date": rep.get("start_date"),
            "end_date": rep.get("end_date"),
            "time_basis": rep.get("time_basis"),
            "summary": rep.get("summary") or {},
            "best_session": ta.get("best_session"),
            "best_hour": ta.get("best_hour"),
            "sessions": ta.get("by_session") or [],
            "hours": ta.get("by_hour") or [],
        }

    try:
        limit = max(1, min(int(a.get("limit") or 20), 50))
    except (TypeError, ValueError):
        limit = 20
    rep = build_trades_history(
        raw_executions=raw_execs,
        assignments=assignments,
        default_trader=default_trader,
        people=people,
        name_lookup=nmap,
        preset=preset,
        start_str=start_str,
        end_str=end_str,
        session_filter=session_f,
        side_filter=side_f,
        trader_filter=trader,
        symbol_filter=symbol,
        default_history=default_history,
        trader_config=trader_config,
    )
    every = list(rep.get("orders") or [])
    orders = every[:limit]
    narrowed = session_f.lower() != "all" or side_f.lower() != "all"
    firsts = [{"exec_id": (o.get("exec_ids") or [""])[0]} for o in orders]
    number_executions(engine.store, firsts)
    stats = rep.get("stats") or {}
    pnl_rep = build_pnl_time_report(
        raw_executions=raw_execs,
        manual_pairings=manual,
        manual_match_groups=(
            engine.store.list_manual_match_groups()
            if hasattr(engine.store, "list_manual_match_groups")
            else []
        ),
        assignments=assignments,
        default_trader=default_trader,
        people=people,
        name_lookup=nmap,
        preset="custom",
        start_str=str(rep.get("start_date") or ""),
        end_str=str(rep.get("end_date") or ""),
        trader_filter=trader,
        symbol_filter=symbol,
        default_history=default_history,
        trader_config=trader_config,
        only_execs={x for o in every for x in o["exec_ids"]} if narrowed else None,  # 挑了时段或方向，盈亏也只算挑出来的
    )
    pnl_sm = pnl_rep.get("summary") or {}
    earned: dict[str, float] = {}
    for ev in pnl_rep.get("pnl_rows") or []:
        earned[ev["exec_id"]] = earned.get(ev["exec_id"], 0.0) + float(ev["net_pnl_usd"])
    order_pnl = [[earned[x] for x in o["exec_ids"] if x in earned] for o in orders]
    return {
        "ok": True,
        "mode": "trades",
        "start_date": rep.get("start_date"),
        "end_date": rep.get("end_date"),
        "stats": stats,
        "summary": {
            "order_count": stats.get("order_count", len(rep.get("orders") or [])),
            "fill_count": stats.get("fill_count", 0),
            "buy_count": stats.get("buy_count", 0),
            "sell_count": stats.get("sell_count", 0),
            "net_pnl_usd": pnl_sm.get("net_pnl_usd"),
            "realized_pnl_usd": pnl_sm.get("net_pnl_usd"),
            "commission_usd": stats.get("total_fee_usd", 0.0),
        },
        "total_orders": len(every),
        "orders": [
            {
                "no": first["no"].partition("-")[0],
                "order_key": o.get("order_key"),
                "date_et": o.get("date_et"),
                "time_et": o.get("time_et"),
                "session": o.get("session"),
                "symbol": o.get("symbol"),
                "side": o.get("side"),
                "qty": o.get("qty"),
                "avg_price": o.get("avg_price"),
                "realized_pnl": sum(pnl) if pnl else None,
                "commission": o.get("fee_usd"),
                "trader_id": o.get("trader_id"),
                "trader_name": o.get("trader_name"),
                "exec_ids": o.get("exec_ids") or [],
            }
            for o, first, pnl in zip(orders, firsts, order_pnl, strict=True)
        ],
    }


def tool_bookkeeping_and_subbook(engine: Any, a: dict[str, Any]) -> dict[str, Any]:
    """只读查询独立多人记账（#bookkeeping）与多人分账子账本（#returns）。"""
    mode = str(a.get("mode") or "bookkeeping").strip().lower() or "bookkeeping"
    if mode not in {"bookkeeping", "subbook", "people"}:
        return {"ok": False, "error": f"不支持的 mode：{mode}（仅支持 bookkeeping | subbook | people）"}
    if mode == "people":
        return {
            "ok": True,
            "mode": "people",
            "people": list_people(engine.store, include_inactive=True),
            "default_trader": engine.store.get_default_trade_person(),
        }

    preset = str(a.get("preset") or "").strip()
    if error := _word_error("preset", preset, DATE_PRESETS) or _date_error(a):
        return {"ok": False, "error": error}
    raw_execs, manual = _raw_execs_and_pairings(engine)
    start_str = str(a.get("start_date") or "").strip()
    end_str = str(a.get("end_date") or "").strip()

    positions, val_ok, val_err = fetch_live_positions_safe(engine)
    if mode == "bookkeeping":
        person = str(a.get("person") or "all").strip() or "all"
        kind = str(a.get("kind") or "all").strip().lower() or "all"
        if kind == "settlement":
            kind = "payout"
        q = str(a.get("query") or "").strip()

        def build(**view: Any) -> dict[str, Any]:
            return build_bookkeeping_summary(
                store=engine.store,
                raw_executions=raw_execs,
                manual_pairings=manual,
                borrow_fees=engine.store.list_flex_borrow_fees(),
                flex_dividends=engine.store.list_flex_dividends(),
                interest_vouchers=engine.store.list_flex_interest_vouchers(),
                live_positions=positions,
                valuation_available=val_ok,
                valuation_error=val_err,
                **view,
            )

        rep = build(preset=preset, start_str=start_str, end_str=end_str, person_filter=person, kind_filter=kind, query=q)
        number_journal(
            engine.store,
            rep["journal"],
            lambda: _report(engine.store, raw_execs, positions, ""),
            lambda: build(preset="all", start_str="", end_str="", person_filter="all", kind_filter="all", query="")["journal"],
        )
        return {
            "ok": True,
            "mode": "bookkeeping",
            "start_date": rep.get("start_date"),
            "end_date": rep.get("end_date"),
            "valuation_available": val_ok,
            "valuation_error": val_err,
            "general_ledger": rep.get("general_ledger") or {},
            "summary": rep.get("summary") or {},
            "by_person": rep.get("by_person") or [],
            "entries_count": len(rep.get("entries") or []),
            "entries": (rep.get("entries") or [])[:25],
            "journal_count": len(rep.get("journal") or []),
            "journal": (rep.get("journal") or [])[:25],
            "people": rep.get("people") or [],
        }

    from datetime import date as _date
    from datetime import datetime as _datetime

    if preset and preset.lower() != "custom":  # 分账报告只认起止日期
        days = sorted(d for r in raw_execs if (d := infer_us_trade_date(r)))  # 夜盘的成交记在下一个交易日，没写交易日的要推算
        today = _datetime.now(ET).date()
        first, last = (_date.fromisoformat(days[i]) if days else today for i in (0, -1))
        start_str, end_str, _ = resolve_et_date_range(preset, start_str, end_str, cutoff_date=last, earliest_date=first, today=today)

    navs: list[tuple[_date, float]] = []
    for r in engine.store.list_daily_nav():
        try:
            d_s = r["day_et"] if hasattr(r, "keys") else r[0]
            v = r["nav"] if hasattr(r, "keys") else r[1]
            navs.append((_date.fromisoformat(str(d_s)[:10]), float(v)))
        except Exception:
            continue
    flows: list[tuple[_date, float]] = []
    for r in engine.store.list_daily_flows():
        try:
            d_s = r["day_et"] if hasattr(r, "keys") else r[0]
            v = r["amount"] if hasattr(r, "keys") else r[1]
            flows.append((_date.fromisoformat(str(d_s)[:10]), float(v)))
        except Exception:
            continue
    snap = engine.snapshot() if callable(getattr(engine, "snapshot", None)) else {}
    sp = snap.get("pnl") or {}
    flex_meta = effective_flex_report_meta(engine)
    sub = build_subbook_report(
        raw_executions=raw_execs,
        manual_pairings=manual,
        manual_match_groups=(
            engine.store.list_manual_match_groups()
            if hasattr(engine.store, "list_manual_match_groups")
            else []
        ),
        assignments=engine.store.list_ledger_owner_assignments(),
        trader_config=engine.store.get_trader_config(),
        settlements=engine.store.list_trader_settlements(),
        borrow_fees=engine.store.list_flex_borrow_fees(),
        interest_vouchers=engine.store.list_flex_interest_vouchers(),
        flex_dividends=engine.store.list_flex_dividends(),
        people=list_people(engine.store, include_inactive=True),
        default_history=engine.store.get_owner_default_history(),
        default_owner=engine.store.get_default_trade_person(),
        live_positions=positions,
        nav_rows=navs,
        flow_rows=flows,
        start_str=start_str or None,
        end_str=end_str or None,
        trader_filter=str(a.get("trader") or "").strip() or None,
        symbol_filter=clean_symbol(str(a.get("symbol") or "")) or None,
        name_lookup=_company_name_map(engine),
        coverage_from=flex_meta["coverage_from"],
        coverage_to=flex_meta["coverage_to"],
        broker_daily_realized_usd=sp.get("realized"),
        net_liquidation_usd=sp.get("net_liquidation"),
        daily_pnl_usd=sp.get("daily"),
    )
    cards = sub.get("cards") or {}
    all_card = cards.get("all") if isinstance(cards, dict) else {}
    return {
        "ok": True,
        "mode": "subbook",
        "active_trader": sub.get("active_trader"),
        "start_date": sub.get("start_date"),
        "end_date": sub.get("end_date"),
        "cards": cards,
        "traders": {k: v for k, v in cards.items() if k != "all"} if isinstance(cards, dict) else {},
        "total": all_card if isinstance(all_card, dict) else {},
        "settlements_count": len(sub.get("settlements") or []),
    }


def tool_order_budget_estimate(engine: Any, a: dict[str, Any]) -> dict[str, Any]:
    """纯本地只读估算下单金额、佣金、保守保证金占用与可买/可平股数（零接触 submit.py，不调用 IB What-If）。"""
    from ibkr_engine.engine_ticket_queries import order_ticket_status, ticket_position

    st = order_ticket_status(engine)
    avail = float(st.get("available_funds") or 0.0)
    excess = float(st.get("excess_liquidity") or 0.0)
    buying_power = float(st.get("buying_power") or 0.0)
    nlv = float(st.get("net_liquidation") or 0.0)
    account_snapshot = {
        "net_liquidation": round(nlv, 2),
        "available_funds": round(avail, 2),
        "excess_liquidity": round(excess, 2),
        "buying_power": round(buying_power, 2),
    }

    sym = clean_symbol(str(a.get("symbol") or ""))
    if not sym:
        return {
            "ok": True,
            "mode": "account_budget_only",
            "local_estimate_only": True,
            "account_snapshot": account_snapshot,
            "note": "未指定 symbol，仅返回当前账户可用资金与购买力快照；传入 symbol 与参考价可估算单笔保证金、佣金与最大可买股数。",
        }
    sec_type = str(a.get("sec_type") or "STK").strip().upper() or "STK"
    if sec_type not in {"STK", "OPT"}:
        return {"ok": False, "error": "仅支持 STK 正股或 OPT 单腿期权"}
    side = str(a.get("side") or "BUY").strip().upper() or "BUY"
    if side in {"买入", "BOT", "B"}:
        side = "BUY"
    elif side in {"卖出", "SLD", "S"}:
        side = "SELL"
    if side not in {"BUY", "SELL"}:
        return {"ok": False, "error": "方向 side 必须是 BUY 或 SELL"}

    mult = 100 if sec_type == "OPT" else 1
    try:
        price = float(a.get("limit_price") or a.get("price") or 0)
    except (TypeError, ValueError):
        price = 0.0
    if price <= 0 and sec_type == "STK":
        q = engine._book_quote(sym)
        if q is not None:
            price = float(getattr(q, "ask" if side == "BUY" else "bid", 0) or getattr(q, "last", 0) or 0)
    if price <= 0:
        return {"ok": False, "error": f"缺少 {sym} 参考价格，请传入 limit_price 后重新估算"}

    opt_exp = str(a.get("expiry") or "").replace("-", "").strip()
    opt_right = str(a.get("right") or "").strip().upper()[:1]
    try:
        opt_strike = float(a.get("strike") or 0)
    except (TypeError, ValueError):
        opt_strike = 0.0
    try:
        opt_con = int(a.get("con_id") or 0)
    except (TypeError, ValueError):
        opt_con = 0
    if sec_type == "OPT":
        if not (opt_con > 0 or (opt_exp and opt_strike > 0 and opt_right in {"C", "P"})):
            return {"ok": False, "error": "估算期权预算/可平张数时必须指定 expiry、strike 和 right（或 con_id）"}
        pos = ticket_position(
            engine,
            sym,
            sec_type="OPT",
            con_id=opt_con,
            expiry=opt_exp,
            strike=opt_strike,
            right=opt_right,
        )
    else:
        pos = ticket_position(engine, sym, sec_type="STK")
    pos_qty = float(getattr(pos, "qty", 0.0) or 0.0) if pos is not None else 0.0
    flatten_qty = int(round(abs(pos_qty))) if ((side == "SELL" and pos_qty > 0) or (side == "BUY" and pos_qty < 0)) else 0

    # 保守保证金率估算：正股买 50%、正股卖空 100%、期权买 100% 权利金（卖权提示以核对窗实时 What-If 为准）
    margin_rate = 1.0 if (sec_type == "OPT" or side == "SELL") else 0.50
    per_unit_margin = price * mult * margin_rate
    est_open_max = int(math.floor(max(0.0, avail) / max(per_unit_margin * 1.005, 0.01))) if avail > 0 else 0
    if sec_type == "OPT" and side == "SELL":
        est_open_max = 0

    try:
        qty_in = int(round(float(a.get("qty") or 0)))
    except (TypeError, ValueError):
        qty_in = 0
    est_qty = qty_in if qty_in > 0 else max(1, flatten_qty + est_open_max)
    notional = round(price * est_qty * mult, 2)
    est_comm = round(estimated_commission(est_qty, price, sec_type=sec_type), 2)
    est_margin_req = round(max(0, est_qty - flatten_qty) * per_unit_margin, 2)

    return {
        "ok": True,
        "local_estimate_only": True,
        "symbol": sym,
        "sec_type": sec_type,
        "side": side,
        "ref_price": round(price, 4),
        "qty": qty_in if qty_in > 0 else None,
        "estimated_notional_usd": notional,
        "estimated_commission_usd": est_comm,
        "estimated_margin_usd": est_margin_req,
        "assumed_margin_rate_pct": int(round(margin_rate * 100)),
        "position_qty": pos_qty,
        "flatten_qty": flatten_qty,
        "estimated_max_open_qty": est_open_max,
        "estimated_max_total_qty": flatten_qty + est_open_max,
        "account_snapshot": {
            "net_liquidation": round(nlv, 2),
            "available_funds": round(avail, 2),
            "excess_liquidity": round(excess, 2),
            "buying_power": round(buying_power, 2),
        },
        "note": "以上为纯本机保守资金估算（未调用券商 What-If）；精确保证金变化请以弹出下单核对窗后的 IBKR 实时试算为准。",
    }


def tool_system_health_and_pacing(engine: Any, _a: dict[str, Any]) -> dict[str, Any]:
    """只读聚合出站行情线配额（#pacing）、API 健康诊断（#status）、默认下单预设与当前版本信息。"""
    api_health = getattr(engine, "api_health", None)
    health_snap = api_health.snapshot() if api_health is not None and callable(getattr(api_health, "snapshot", None)) else {}
    health_summary = health_snap.get("summary") if isinstance(health_snap.get("summary"), dict) else {}
    lines = engine.page_market_lines() if callable(getattr(engine, "page_market_lines", None)) else {}
    presets = load_order_presets(engine.cfg.data_dir)
    ver = version_payload(include_changelog=False, limit=1)
    paused_val = False
    is_paused_fn = getattr(getattr(engine, "store", None), "is_paused", None)
    if callable(is_paused_fn):
        paused_val = bool(is_paused_fn())
    elif callable(getattr(engine, "snapshot", None)):
        paused_val = bool((engine.snapshot().get("status") or {}).get("paused"))
    return {
        "ok": True,
        "connected": bool(engine.broker.is_connected()),
        "paused": paused_val,
        "market_lines": lines,
        "api_health": {
            "status": health_summary.get("status") or health_snap.get("status") or "unknown",
            "drift_count": health_summary.get("drift_count", health_snap.get("drift_count", 0)),
            "delayed_global": health_summary.get("delayed_global", health_snap.get("delayed_global")),
            "recent_events": (health_snap.get("events") or [])[:8],
        },
        "order_presets": presets,
        "version": {
            "version": ver.get("version"),
            "display": ver.get("display"),
            "git_sha": ver.get("git_sha"),
        },
    }


def prepare_bookkeeping_proposal(broker: Any, engine: Any, run_id: str, a: dict[str, Any]) -> dict[str, Any]:
    """独立多人记账与交易归属受控写操作：全引擎强制走 confirm_card 二次确认提案。"""
    op = str(a.get("op") or "").strip().lower()
    active_people = {p["id"]: p for p in list_people(engine.store, include_inactive=False)}

    if op == "add_entry":
        kind = str(a.get("kind") or "").strip().lower()
        if kind == "settlement":
            kind = "payout"
        if kind not in {"expense", "dividend", "income", "payout"}:
            return {"ok": False, "error": "kind 必须是 expense / dividend / income / payout"}
        person_id = str(a.get("person_id") or "").strip()
        if not person_id and not features.on("owners"):  # 不分账时不必问是谁的，和页面「记一笔」一样记默认归属
            person_id = next((p["id"] for p in active_people.values() if p["is_default"]), "")
        if person_id not in active_people:
            return {"ok": False, "error": f"交易人/归属人不存在或已停用：{person_id}"}
        try:
            raw_amt = float(a.get("raw_amount"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "raw_amount 必须是有效数字"}
        if not math.isfinite(raw_amt) or raw_amt <= 0:
            return {"ok": False, "error": "记账金额 raw_amount 必须大于 0"}
        entry_date = str(a.get("entry_date") or "").strip()
        category = str(a.get("category") or "").strip()
        symbol = clean_symbol(str(a.get("symbol") or "")) or ""
        currency = str(a.get("currency") or "USD").strip().upper() or "USD"
        raw_fx = a.get("fx_rate")
        if currency == "USD":
            fx_rate = 1.0
        elif raw_fx in (None, ""):
            return {"ok": False, "error": f"外币 {currency} 记账必须明确提供有效的美元汇率 fx_rate"}
        else:
            if isinstance(raw_fx, bool):
                return {"ok": False, "error": "汇率 fx_rate 必须是大于 0 的有限数字"}
            try:
                fx_rate = float(raw_fx)
            except (TypeError, ValueError):
                return {"ok": False, "error": f"汇率 fx_rate 无法解析：{raw_fx!r}，请提供有效数字"}
            if not math.isfinite(fx_rate) or fx_rate <= 0 or fx_rate > 10_000.0:
                return {"ok": False, "error": "汇率 fx_rate 必须是大于 0 且不超过 10000 的有限数字"}
        est_usd = round(raw_amt * fx_rate, 2)
        note = str(a.get("note") or "").strip()[:160]
        params = {
            "entry_date": entry_date,
            "kind": kind,
            "category": category,
            "person_id": person_id,
            "symbol": symbol,
            "currency": currency,
            "fx_rate": fx_rate,
            "raw_amount": raw_amt,
            "note": note,
        }
        pname = active_people[person_id].get("name") or person_id
        card = broker.create_proposal(
            action="bookkeeping_add_entry",
            params=params,
            title=f"确认新增记账：{pname} · {kind} {raw_amt:g} {currency}（折算 ${est_usd:.2f}）？",
            detail=f"日期：{entry_date or '今日'}｜汇率：{fx_rate:g}｜折算：${est_usd:.2f}｜分类：{category or '默认'}｜标的：{symbol or '无'}｜备注：{note or '无'}",
        )
        broker.push_event(run_id, {"type": "confirm_card", **card})
        return {"ok": True, "requires_user_click": True, "proposal_id": card["proposal_id"], "confirm_card": card, "message": "已在聊天框弹出记账确认卡片，请核对金额与归属人后点击「确认执行」。"}

    if op == "delete_entry":
        try:
            eid = int(a.get("entry_id") or 0)
        except (TypeError, ValueError):
            eid = 0
        if eid <= 0:
            return {"ok": False, "error": "缺少有效的记账记录 entry_id"}
        existing = next((e for e in (list_bookkeeping_entries(engine.store) or []) if int(e.get("id") or 0) == eid), None)
        if existing is None:
            return {"ok": False, "error": f"未找到记账记录 #{eid}"}
        card = broker.create_proposal(
            action="bookkeeping_delete_entry",
            params={"entry_id": eid, "frozen_amount_usd": existing.get("amount_usd"), "frozen_kind": existing.get("kind")},
            title=f"确认删除记账记录 #{eid}？",
            detail=f"原记录：{existing.get('entry_date')} · {existing.get('person_id')} · {existing.get('kind')} · ${float(existing.get('amount_usd') or 0):.2f}（{existing.get('note') or '无备注'}）",
        )
        broker.push_event(run_id, {"type": "confirm_card", **card})
        return {"ok": True, "requires_user_click": True, "proposal_id": card["proposal_id"], "confirm_card": card, "message": "已在聊天框弹出删除记账确认卡片，请点击「确认执行」。"}

    if op == "assign_trader":
        if not features.on("owners"):
            return features.closed_body("owners")
        eids = [str(x).strip() for x in (a.get("exec_ids") or []) if str(x).strip()]
        if not eids:
            return {"ok": False, "error": "缺少待归属的成交 exec_ids 列表"}
        person_id = str(a.get("person_id") or "").strip()
        if person_id and person_id not in active_people:
            return {"ok": False, "error": f"指定交易人不存在或已停用：{person_id}"}
        pname = active_people[person_id].get("name") if person_id else "默认交易人"
        card = broker.create_proposal(
            action="bookkeeping_assign_trader",
            params={"exec_ids": list(eids), "person_id": person_id},
            title=f"确认将 {len(eids)} 笔成交归属调整为「{pname}」？",
            detail=f"成交标识：{', '.join(eids[:6])}{'...' if len(eids) > 6 else ''}（绝不改变整户真实券商总账）。",
        )
        broker.push_event(run_id, {"type": "confirm_card", **card})
        return {"ok": True, "requires_user_click": True, "proposal_id": card["proposal_id"], "confirm_card": card, "message": "已在聊天框弹出交易归属调整确认卡片，请点击「确认执行」。"}

    return {"ok": False, "error": f"未知 manage_bookkeeping 操作：{op}"}


def run_notices_sync_data(engine: Any) -> dict[str, Any]:
    """统一执行网关会话成交回放与 Flex 历史同步，paper 模式下无可用对账动作时明确返回失败。"""
    broker = getattr(engine, "broker", None)
    is_conn_fn = getattr(broker, "is_connected", None)
    connected = bool(is_conn_fn()) if callable(is_conn_fn) else False
    rec_fn = getattr(broker, "reconcile", None)
    reconcile_ok = False
    reconcile_err = ""
    if callable(rec_fn) and connected:
        try:
            try:
                rec_fn(force=True, full_replay=True)
            except TypeError:
                rec_fn(force=True)
            reconcile_ok = True
        except Exception as exc:
            reconcile_err = str(exc) or exc.__class__.__name__
            log.warning("AI sync_data 触发 reconcile 失败", exc_info=True)
    elif not connected:
        reconcile_err = "网关未连接，无法执行会话成交对账"
    else:
        reconcile_err = "当前网关不支持会话成交对账"

    flex_res = engine.sync_flex_now()
    paper_disabled = isinstance(flex_res, dict) and bool(flex_res.get("disabled_in_paper"))
    flex_ok = isinstance(flex_res, dict) and bool(flex_res.get("ok"))
    if paper_disabled:
        if reconcile_ok:
            return {
                "ok": True,
                "reconcile_ok": True,
                "flex_sync": flex_res,
                "message": "已触发当前会话成交对账（模拟盘模式已禁用 Flex 历史同步）",
            }
        return {
            "ok": False,
            "reconcile_ok": False,
            "flex_sync": flex_res,
            "error": f"{reconcile_err}，且模拟盘模式已硬禁用 Flex 历史同步",
        }
    if not reconcile_ok and not flex_ok:
        flex_err = (flex_res.get("error") if isinstance(flex_res, dict) else "") or "Flex 同步未执行"
        return {
            "ok": False,
            "reconcile_ok": False,
            "flex_sync": flex_res,
            "error": f"{reconcile_err}；{flex_err}",
        }
    if reconcile_ok and flex_ok:
        msg = "已触发成交对账与 Flex 历史同步"
    elif reconcile_ok:
        flex_err = (flex_res.get("error") if isinstance(flex_res, dict) else "") or ""
        msg = f"已触发当前会话成交对账（Flex 未同步：{flex_err}）" if flex_err else "已触发当前会话成交对账"
    else:
        msg = f"已完成 Flex 历史同步（{reconcile_err}）"
    return {
        "ok": True,
        "reconcile_ok": reconcile_ok,
        "flex_sync": flex_res,
        "message": msg,
    }


def execute_confirmed_proposal(
    engine: Any,
    act: str,
    params: dict[str, Any],
    *,
    actor: str = "panel",
    ip: str = "127.0.0.1",
) -> dict[str, Any]:
    """白名单确认卡执行器表：严格校验冻结参数、落库并记录面板审计。"""
    if act == "delete_op_report":
        rid = int(params["report_id"])
        ok = engine.store.delete_op_report(rid)
        if ok:
            _record_panel_audit(engine, actor, "ai_confirm.delete_op_report", f"report_id={rid}", ip)
        return {"ok": ok, "message": f"已删除操作报告「{params.get('report_name', rid)}」" if ok else "操作报告已不存在", "ui_action": {"refresh": ["reports"]}}

    if act == "clear_watchlist":
        frozen_syms = [str(s).strip().upper() for s in (params.get("frozen_symbols") or []) if str(s).strip()]
        target_syms = frozen_syms if frozen_syms else list((engine.watchlist_public().get("symbols")) or [])
        removed = 0
        for s in target_syms:
            r = engine.watchlist_remove(s)
            if isinstance(r, dict) and r.get("ok"):
                removed += 1
        _record_panel_audit(engine, actor, "ai_confirm.clear_watchlist", f"removed={removed}", ip)
        return {"ok": True, "message": f"已清空确认卡冻结的 {removed} 只自选关注", "ui_action": {"refresh": ["watchlist", "picks"]}}

    if act == "watchlist_add":
        sym = str(params["symbol"]).strip().upper()
        res = {"ok": True, "already_in_watchlist": True} if engine.watchlist.contains(sym) else engine.watchlist_add(sym, auto_pick=True)
        if res.get("ok"):
            _record_panel_audit(engine, actor, "ai_confirm.watchlist_add", f"symbol={sym}", ip)
        return {**res, "message": f"已将 {sym} 加入自选关注" if res.get("ok") else str(res.get("error") or "添加失败"), "ui_action": {"refresh": ["watchlist", "picks"]}}

    if act == "watchlist_remove":
        sym = str(params["symbol"]).strip().upper()
        res = engine.watchlist_remove(sym)
        if res.get("ok"):
            _record_panel_audit(engine, actor, "ai_confirm.watchlist_remove", f"symbol={sym}", ip)
        return {**res, "message": f"已将 {sym} 移出自选关注" if res.get("ok") else str(res.get("error") or "移除失败"), "ui_action": {"refresh": ["watchlist", "picks"]}}

    if act == "watchlist_reorder":
        syms = [str(x).strip().upper() for x in (params.get("symbols") or []) if str(x).strip()]
        res = engine.watchlist_reorder(syms)
        if res.get("ok"):
            _record_panel_audit(engine, actor, "ai_confirm.watchlist_reorder", f"count={len(syms)}", ip)
        return {**res, "message": "已更新自选关注顺序" if res.get("ok") else str(res.get("error") or "排序失败"), "ui_action": {"refresh": ["watchlist", "picks"]}}

    if act == "watchlist_add_to_group":
        res = add_member(manual_path(engine.cfg.data_dir), symbol=str(params.get("symbol") or ""), name=str(params.get("name") or ""), group=str(params.get("group") or ""), names_path=engine.cfg.company_names_path)
        if res.get("ok"):
            _record_panel_audit(engine, actor, "ai_confirm.watchlist_add_to_group", f"symbol={params.get('symbol')} group={params.get('group')}", ip)
        return {**res, "message": f"已加入分组「{params.get('group')}」" if res.get("ok") else str(res.get("error") or "加入分组失败"), "ui_action": {"refresh": ["picks"]}}

    if act == "bookkeeping_add_entry":
        try:
            rec = add_bookkeeping_entry(
                engine.store,
                entry_date=str(params.get("entry_date") or ""),
                kind=str(params.get("kind") or ""),
                category=str(params.get("category") or ""),
                person_id=str(params.get("person_id") or ""),
                symbol=str(params.get("symbol") or ""),
                currency=str(params.get("currency") or "USD"),
                fx_rate=float(params.get("fx_rate") if params.get("fx_rate") is not None else 1.0),
                raw_amount=params.get("raw_amount"),
                note=str(params.get("note") or ""),
            )
            _record_panel_audit(engine, actor, "bookkeeping.entry_add", f"id={rec['id']} kind={rec['kind']} amt={rec['amount_usd']}", ip)
            return {"ok": True, "entry": rec, "message": f"已新增记账记录 #{rec['id']}（${rec['amount_usd']:.2f}）", "ui_action": {"refresh": ["reports"]}}
        except (ValueError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "bookkeeping_delete_entry":
        eid = int(params["entry_id"])
        ok = delete_bookkeeping_entry(engine.store, eid)
        if ok:
            _record_panel_audit(engine, actor, "bookkeeping.entry_delete", f"id={eid}", ip)
        return {"ok": ok, "message": f"已删除记账记录 #{eid}" if ok else f"记账记录 #{eid} 已不存在", "ui_action": {"refresh": ["reports"]}}

    if act == "bookkeeping_assign_trader":
        if not features.on("owners"):
            return features.closed_body("owners")
        try:
            eids = [str(x).strip() for x in (params.get("exec_ids") or []) if str(x).strip()]
            pid = str(params.get("person_id") or "").strip()
            changed = engine.store.assign_exec_traders(eids, pid)
            _record_panel_audit(engine, actor, "trades.assign_trader", f"count={len(eids)} person={pid or 'default'}", ip)
            return {"ok": True, "changed": changed, "message": f"已更新 {changed} 笔成交归属", "ui_action": {"refresh": ["reports"]}}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    if act == "op_report_create_or_add":
        try:
            rid_raw = params.get("report_id")
            rname = str(params.get("report_name") or "").strip()
            if rid_raw not in (None, ""):
                rid = int(rid_raw)
            else:
                rid = engine.store.create_or_get_op_report(rname)["id"]
            eids = [str(x).strip() for x in (params.get("exec_ids") or []) if str(x).strip()]
            res = engine.store.add_fills_to_op_report(rid, eids) if eids else {"report_id": rid, "report_name": rname, "added_count": 0}
            _record_panel_audit(engine, actor, "ai_confirm.op_report_add", f"report_id={rid} fills={len(eids)}", ip)
            return {"ok": True, **res, "message": f"已更新操作报告 #{rid}", "ui_action": {"refresh": ["reports"], "select_op_id": rid}}
        except (ValueError, KeyError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "op_report_rename":
        try:
            rid = int(params["report_id"])
            res = engine.store.rename_op_report(rid, str(params.get("new_name") or ""))
            _record_panel_audit(engine, actor, "ai_confirm.op_report_rename", f"report_id={rid}", ip)
            return {"ok": True, **res, "message": f"已重命名操作报告 #{rid}", "ui_action": {"refresh": ["reports"], "select_op_id": rid}}
        except (ValueError, KeyError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "op_report_remove_fill":
        try:
            rid = int(params["report_id"])
            eid = str(params.get("exec_id") or "").strip()
            res = engine.store.remove_fill_from_op_report(rid, eid)
            _record_panel_audit(engine, actor, "ai_confirm.op_report_remove_fill", f"report_id={rid} exec_id={eid}", ip)
            return {"ok": True, **res, "message": f"已从操作报告 #{rid} 移出成交 {eid}", "ui_action": {"refresh": ["reports"]}}
        except (ValueError, KeyError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "lot_pairing_save":
        cid = str(params["close_exec_id"])
        allocs = list(params.get("allocations") or [])
        saved = engine.store.save_validated_manual_pairings(close_exec_id=cid, allocations=allocs)
        if not saved.get("ok"):
            return saved
        _record_panel_audit(engine, actor, "ai_confirm.lot_pairing_save", f"close_exec_id={cid}", ip)
        return {"ok": True, "saved": True, "message": f"已保存平仓成交 {cid} 的手动配对", "ui_action": {"refresh": ["reports"]}}

    if act == "lot_pairing_reset":
        cid = str(params["close_exec_id"])
        removed = engine.store.reset_manual_pairings_for_close(cid)
        _record_panel_audit(engine, actor, "ai_confirm.lot_pairing_reset", f"close_exec_id={cid} removed={removed}", ip)
        return {"ok": True, "removed_manual_rows": removed, "message": f"已恢复 {cid} 自动 FIFO 配对", "ui_action": {"refresh": ["reports"]}}

    if act == "draft_revise":
        try:
            did = str(params["draft_id"])
            msg = engine.revise_draft_fields(did, dict(params.get("updates") or {}), actor, ip)
            return {"ok": True, "draft_id": did, "message": msg, "ui_action": {"refresh": ["orders"]}}
        except (ValueError, KeyError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "draft_veto":
        try:
            did = str(params["draft_id"])
            engine.veto(did, actor, ip)
            return {"ok": True, "draft_id": did, "message": f"已作废草稿 {did}", "ui_action": {"refresh": ["orders"]}}
        except (ValueError, KeyError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)}

    if act == "notices_mark_read":
        frozen_keys = [str(k).strip() for k in (params.get("frozen_notice_keys") or []) if str(k).strip()]
        if frozen_keys:
            updated = int(engine.store.mark_fill_notices_read_keys(frozen_keys) or 0)
            _record_panel_audit(engine, actor, "ai_confirm.notices_mark_read", f"frozen={len(frozen_keys)} updated={updated}", ip)
            return {"ok": True, "updated": updated, "message": f"已标记确认卡冻结的 {updated} 条成交提醒为已读", "ui_action": {"refresh": ["notices"]}}
        nid = params.get("notice_id")
        if not nid:
            return {"ok": False, "error": "缺少冻结的提醒标识，已拒绝全局已读操作"}
        updated = int(engine.store.mark_fill_notices_read_keys([str(nid)]) or 0)
        _record_panel_audit(engine, actor, "ai_confirm.notices_mark_read", str(nid), ip)
        return {"ok": True, "updated": updated, "message": "已标记成交提醒为已读", "ui_action": {"refresh": ["notices"]}}

    if act == "notices_clear":
        frozen_keys = [str(k).strip() for k in (params.get("frozen_notice_keys") or []) if str(k).strip()]
        if frozen_keys:
            cleared = int(engine.store.clear_fill_notices_keys(frozen_keys) or 0)
            _record_panel_audit(engine, actor, "ai_confirm.notices_clear", f"frozen={len(frozen_keys)} cleared={cleared}", ip)
            return {"ok": True, "cleared": cleared, "message": f"已归档清空确认卡冻结的 {cleared} 条提醒（底层成交完好保留）", "ui_action": {"refresh": ["notices"]}}
        nid = params.get("notice_id")
        if not nid:
            return {"ok": False, "error": "缺少冻结的提醒标识，已拒绝全局清空操作"}
        cleared = int(engine.store.clear_fill_notices_keys([str(nid)]) or 0)
        _record_panel_audit(engine, actor, "ai_confirm.notices_clear", str(nid), ip)
        return {"ok": True, "cleared": cleared, "message": "已归档清空提醒列表（底层成交完好保留）", "ui_action": {"refresh": ["notices"]}}

    if act == "notices_sync_data":
        res = run_notices_sync_data(engine)
        _record_panel_audit(engine, actor, "ai_confirm.notices_sync_data", "ok" if res.get("ok") else "failed", ip)
        if res.get("ok"):
            res["ui_action"] = {"refresh": ["reports", "positions", "orders"]}
        return res

    if act == "notices_scan_picks":
        from ibkr_engine import stock_picks
        from ibkr_engine.list_metrics import clear_metrics_mem_cache

        stock_picks._PICKS_CACHE.clear()
        clear_metrics_mem_cache()
        _record_panel_audit(engine, actor, "ai_confirm.notices_scan_picks", "scan_picks", ip)
        return {"ok": True, "message": "已刷新选股池指标缓存", "ui_action": {"refresh": ["picks"]}}

    if act == "engine_pause":
        engine.pause(actor, ip)
        return {"ok": True, "paused": True, "message": "已暂停策略引擎自动生成草稿", "ui_action": {"refresh": ["status"]}}

    if act == "engine_resume":
        engine.resume(actor, ip)
        return {"ok": True, "paused": False, "message": "已恢复策略引擎自动生成草稿", "ui_action": {"refresh": ["status"]}}

    return {"ok": False, "error": "未知确认动作"}
