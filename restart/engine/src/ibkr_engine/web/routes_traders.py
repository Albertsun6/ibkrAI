"""多归属分账报告（我 / 合作 / 成员）、归属切换、分账配置与分润台账路由模块（ADR-0024 v11）。"""

from __future__ import annotations

import logging
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from ibkr_engine import features
from ibkr_engine.bookkeeping import fetch_live_positions_safe, list_people
from ibkr_engine.engine_flex import effective_flex_report_meta
from ibkr_engine.owner_change import _report
from ibkr_engine.row_numbers import number_report
from ibkr_engine.web.http_helpers import csv_attachment_response, guard_panel_write, read_json_dict


def register_trader_routes(
    app: FastAPI,
    engine: Any,
    *,
    nav_and_flow_dates: Callable[[], tuple[list, list]],
    company_name_map: Callable[[], dict[str, str]],
    execs_and_cache_key: Callable[[], tuple[Any, list[dict[str, Any]], tuple | None]],
) -> None:
    def _audit(request: Request, action: str, detail: str) -> None:
        audit_fn = getattr(engine.store, "audit", None)
        rec_fn = getattr(engine.store, "record_panel_audit", None)
        host = request.client.host if getattr(request, "client", None) else ""
        try:
            if callable(audit_fn):
                audit_fn("panel", action, detail=detail, ip=host)
            elif callable(rec_fn):
                rec_fn(actor="panel", ip=host, action=action, detail=detail)
        except Exception:
            logging.getLogger("ibkr_engine").warning("记录分账报告审计失败: %s", action, exc_info=True)

    def _build_subbook(start: str = "", end: str = "", symbol: str = "", trader: str = "") -> dict[str, Any]:
        from ibkr_engine.trader_reports import build_subbook_report

        navs, flows = nav_and_flow_dates()
        raw_execs, manual, base_ck = execs_and_cache_key()
        trader_stamp_fn = getattr(engine.store, "trader_report_stamp", None)
        cache_key = (base_ck, trader_stamp_fn()) if (base_ck is not None and callable(trader_stamp_fn)) else None

        acct_rpnl = None
        nlv = None
        daily_pnl = None
        if hasattr(engine, "broker") and engine.broker.is_connected():
            try:
                pnl_obj = engine.broker.pnl()
                acct_rpnl = getattr(pnl_obj, "realized_pnl", None)
                nlv = getattr(pnl_obj, "net_liquidation", None)
                daily_pnl = getattr(pnl_obj, "daily_pnl", None)
            except Exception:
                pass
        elif callable(getattr(engine, "snapshot", None)):
            snap = engine.snapshot() or {}
            sp = snap.get("pnl") or {}
            acct_rpnl = sp.get("realized")
            nlv = sp.get("net_liquidation")
            daily_pnl = sp.get("daily")
        positions, val_ok, val_err = fetch_live_positions_safe(engine)

        flex_meta = effective_flex_report_meta(engine, nav_count_fallback=len(navs))
        if not features.on("owners"):
            trader = "all"

        res = build_subbook_report(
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
            interest_summary=engine.store.get_interest_summary(),
            interest_vouchers=engine.store.list_flex_interest_vouchers(),
            flex_dividends=engine.store.list_flex_dividends(),
            people=list_people(engine.store, include_inactive=True),
            default_history=engine.store.get_owner_default_history(),
            default_owner=engine.store.get_default_trade_person(),
            live_positions=positions,
            nav_rows=navs,
            flow_rows=flows,
            start_str=start or None,
            end_str=end or None,
            trader_filter=trader or None,
            symbol_filter=symbol or None,
            name_lookup=company_name_map(),
            coverage_from=flex_meta["coverage_from"],
            coverage_to=flex_meta["coverage_to"],
            broker_daily_realized_usd=acct_rpnl,
            net_liquidation_usd=nlv,
            daily_pnl_usd=daily_pnl,
            cache_key=cache_key,
        )
        number_report(engine.store, res, lambda: _report(engine.store, raw_execs, positions, flex_meta["coverage_to"]))
        res["valuation_available"] = val_ok
        res["valuation_error"] = val_err
        res["flex_meta"]["last_ok_at"] = flex_meta["last_ok_at"]
        res["flex_meta"]["nav_count"] = flex_meta["nav_count"]
        res["flex_meta"]["query_id"] = flex_meta["query_id"]
        res["flex_meta"]["trade_confirm_query_id"] = flex_meta["trade_confirm_query_id"]
        res["flex_meta"]["tc_last_ok_at"] = flex_meta["tc_last_ok_at"]
        res["flex_meta"]["disabled_in_paper"] = flex_meta["disabled_in_paper"]
        return res

    @app.get("/api/reports/subbook")
    def api_reports_subbook(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.pnl_reports import account_return

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        rep["account_return"] = account_return(*nav_and_flow_dates(), rep["start_date"], rep["end_date"])
        return rep

    @app.get("/api/reports/subbook.csv")
    def api_reports_subbook_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_subbook_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        fname = f"hetian-report-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_subbook_csv(rep), fname)

    @app.get("/api/reports/fills.csv")
    def api_reports_fills_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_fills_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        fname = f"hetian-fills-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_fills_csv(rep), fname)

    @app.get("/api/reports/positions.csv")
    def api_reports_positions_csv(symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_positions_csv

        rep = _build_subbook(symbol=symbol, trader=trader)
        fname = f"hetian-positions-{rep['active_trader']}-{rep['cutoff_date']}.csv"
        return csv_attachment_response(export_positions_csv(rep), fname)

    @app.get("/api/reports/symbols.csv")
    def api_reports_symbols_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_symbols_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        fname = f"hetian-symbols-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_symbols_csv(rep), fname)

    @app.get("/api/reports/daily.csv")
    def api_reports_daily_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_daily_reports import export_daily_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        fname = f"hetian-daily-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_daily_csv(rep), fname)

    @app.get("/api/reports/subbook.html", response_class=HTMLResponse)
    def api_reports_subbook_html(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.web.report_html import export_report_html

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        fname = f"hetian-report-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.html"
        # 只许下载：在面板同源下直接打开的话，页内脚本就能调面板接口。
        return HTMLResponse(
            export_report_html(rep),
            headers={"Content-Disposition": f'attachment; filename="{fname}"', "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/reports/traders/config")
    def api_traders_config_get() -> dict[str, Any]:
        return {"ok": True, "config": engine.store.get_trader_config()}

    @app.put("/api/reports/traders/config")
    async def api_traders_config_put(request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        try:
            from ibkr_engine.db import transaction

            reset_flex = False
            is_paper = bool(getattr(getattr(engine, "cfg", None), "is_paper", False))
            with transaction(engine.store.conn):
                if "flex_query_id" in body:
                    fqid = str(body.get("flex_query_id") or "").strip()
                    if is_paper:
                        if fqid:
                            raise ValueError("模拟盘（paper）模式已硬禁用 Flex，不可保存 Flex Query ID")
                    else:
                        if fqid and (not fqid.isdigit() or not (4 <= len(fqid) <= 12)):
                            raise ValueError("Activity Flex Query ID 需为 4–12 位数字")
                        if fqid:
                            engine.store.set_meta("flex.query_id", fqid)
                            reset_flex = True
                if "trade_confirm_query_id" in body:
                    tcqid = str(body.get("trade_confirm_query_id") or "").strip()
                    if is_paper:
                        if tcqid:
                            raise ValueError("模拟盘（paper）模式已硬禁用 Flex，不可保存 Flex Query ID")
                    else:
                        if tcqid and (not tcqid.isdigit() or not (4 <= len(tcqid) <= 12)):
                            raise ValueError("成交确认 Flex Query ID 需为 4–12 位数字")
                        engine.store.set_meta("flex.trade_confirm_query_id", tcqid)
                updated = engine.store.save_trader_config(body)
            if reset_flex:
                engine._flex_client = None
            _audit(request, "traders.config_put", "updated trader config")
            return {"ok": True, "config": updated}
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
