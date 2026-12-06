"""双人子账本（我 / 合作）报告、归属切换、分账配置与利润结算台账路由模块（严格只读计算与本地记账）。"""

from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response


def register_trader_routes(
    app: FastAPI,
    engine: Any,
    *,
    nav_and_flow_dates: Callable[[], tuple[list, list]],
    company_name_map: Callable[[], dict[str, str]],
    execs_and_cache_key: Callable[[], tuple[Any, list[dict[str, Any]], tuple | None]],
) -> None:
    def _build_subbook(start: str = "", end: str = "", symbol: str = "", trader: str = "") -> dict[str, Any]:
        from ibkr_engine.trader_reports import build_subbook_report

        navs, flows = nav_and_flow_dates()
        raw_execs, manual, base_ck = execs_and_cache_key()
        trader_stamp_fn = getattr(engine.store, "trader_report_stamp", None)
        cache_key = (base_ck, trader_stamp_fn()) if (base_ck is not None and callable(trader_stamp_fn)) else None

        acct_rpnl = None
        nlv = None
        daily_pnl = None
        positions = []
        if hasattr(engine, "broker") and engine.broker.is_connected():
            try:
                pnl_obj = engine.broker.pnl()
                acct_rpnl = getattr(pnl_obj, "realized_pnl", None)
                nlv = getattr(pnl_obj, "net_liquidation", None)
                daily_pnl = getattr(pnl_obj, "daily_pnl", None)
            except Exception:
                pass
            try:
                positions = list(engine.broker.positions() or ())
            except Exception:
                positions = []
        elif callable(getattr(engine, "snapshot", None)):
            snap = engine.snapshot() or {}
            sp = snap.get("pnl") or {}
            acct_rpnl = sp.get("realized")
            nlv = sp.get("net_liquidation")
            daily_pnl = sp.get("daily")
            positions = list(snap.get("positions") or ())

        cov_from = engine.store.get_meta("flex.coverage_from") or ""
        cov_to = engine.store.get_meta("flex.coverage_to") or ""

        res = build_subbook_report(
            raw_executions=raw_execs,
            manual_pairings=manual,
            assignments=engine.store.list_exec_trader_assignments(),
            trader_config=engine.store.get_trader_config(),
            settlements=engine.store.list_trader_settlements(),
            borrow_fees=engine.store.list_flex_borrow_fees(),
            interest_summary=engine.store.get_interest_summary(),
            live_positions=positions,
            nav_rows=navs,
            flow_rows=flows,
            start_str=start or None,
            end_str=end or None,
            trader_filter=trader or None,
            symbol_filter=symbol or None,
            name_lookup=company_name_map(),
            coverage_from=cov_from,
            coverage_to=cov_to,
            broker_daily_realized_usd=acct_rpnl,
            net_liquidation_usd=nlv,
            daily_pnl_usd=daily_pnl,
            cache_key=cache_key,
        )
        res["flex_meta"]["last_ok_at"] = engine.store.get_meta("flex.last_ok_at") or ""
        res["flex_meta"]["nav_count"] = int(engine.store.get_meta("flex.nav_count") or len(navs) or 0)
        qid_fn = getattr(engine, "_flex_query_id", None)
        tc_fn = getattr(engine, "_flex_trade_confirm_query_id", None)
        res["flex_meta"]["query_id"] = qid_fn() if callable(qid_fn) else (engine.store.get_meta("flex.query_id") or "")
        res["flex_meta"]["trade_confirm_query_id"] = (
            tc_fn() if callable(tc_fn) else (engine.store.get_meta("flex.trade_confirm_query_id") or "")
        )
        res["flex_meta"]["tc_last_ok_at"] = engine.store.get_meta("flex.tc_last_ok_at") or ""
        return res

    async def _read_json(request: Request) -> dict[str, Any]:
        try:
            raw = await request.body()
            if raw:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
        except Exception:
            pass
        return {}

    @app.get("/api/reports/subbook")
    def api_reports_subbook(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        return _build_subbook(start=start, end=end, symbol=symbol, trader=trader)

    @app.get("/api/reports/subbook.csv")
    def api_reports_subbook_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_subbook_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        csv_text = export_subbook_csv(rep)
        fname = f"hetian-report-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return Response(
            content=csv_text.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.get("/api/reports/fills.csv")
    def api_reports_fills_csv(start: str = "", end: str = "", symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_fills_csv

        rep = _build_subbook(start=start, end=end, symbol=symbol, trader=trader)
        csv_text = export_fills_csv(rep)
        fname = f"hetian-fills-{rep['active_trader']}-{rep['start_date']}-{rep['end_date']}.csv"
        return Response(
            content=csv_text.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.get("/api/reports/positions.csv")
    def api_reports_positions_csv(symbol: str = "", trader: str = ""):
        from ibkr_engine.trader_reports import export_positions_csv

        rep = _build_subbook(symbol=symbol, trader=trader)
        csv_text = export_positions_csv(rep)
        fname = f"hetian-positions-{rep['active_trader']}-{rep['cutoff_date']}.csv"
        return Response(
            content=csv_text.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.get("/api/reports/traders/config")
    def api_traders_config_get() -> dict[str, Any]:
        return {"ok": True, "config": engine.store.get_trader_config()}

    @app.put("/api/reports/traders/config")
    async def api_traders_config_put(request: Request):
        body = await _read_json(request)
        try:
            if "flex_query_id" in body:
                fqid = str(body.get("flex_query_id") or "").strip()
                if fqid and (not fqid.isdigit() or not (4 <= len(fqid) <= 12)):
                    raise ValueError("Activity Flex Query ID 需为 4–12 位数字")
                if fqid:
                    engine.store.set_meta("flex.query_id", fqid)
                    engine._flex_client = None
            if "trade_confirm_query_id" in body:
                tcqid = str(body.get("trade_confirm_query_id") or "").strip()
                if tcqid and (not tcqid.isdigit() or not (4 <= len(tcqid) <= 12)):
                    raise ValueError("成交确认 Flex Query ID 需为 4–12 位数字")
                engine.store.set_meta("flex.trade_confirm_query_id", tcqid)
            updated = engine.store.save_trader_config(body)
            return {"ok": True, "config": updated}
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/reports/traders/assign")
    async def api_traders_assign(request: Request):
        body = await _read_json(request)
        exec_ids = [str(x).strip() for x in (body.get("exec_ids") or []) if str(x).strip()]
        trader_id = str(body.get("trader_id") or "").strip()
        symbol_default = body.get("symbol_default")
        position_symbol = str(body.get("position_symbol") or "").strip().upper()
        try:
            changed = 0
            if exec_ids:
                changed = engine.store.assign_exec_traders(exec_ids, trader_id)
            cfg = None
            if isinstance(symbol_default, dict) and symbol_default.get("symbol"):
                cfg = engine.store.save_trader_config({"symbol_default": symbol_default})
            if position_symbol:
                cfg = engine.store.save_trader_config(
                    {"position_override": {"symbol": position_symbol, "trader_id": trader_id}}
                )
            return {"ok": True, "changed": changed, "config": cfg or engine.store.get_trader_config()}
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/reports/traders/settlements")
    async def api_traders_settlement_add(request: Request):
        body = await _read_json(request)
        try:
            rec = engine.store.add_trader_settlement(
                trader_id=str(body.get("trader_id") or "partner"),
                settle_date=str(body.get("settle_date") or ""),
                amount_usd=float(body.get("amount_usd") or 0.0),
                note=str(body.get("note") or ""),
            )
            return {"ok": True, "settlement": rec, "settlements": engine.store.list_trader_settlements()}
        except (ValueError, TypeError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.delete("/api/reports/traders/settlements/{settlement_id}")
    def api_traders_settlement_delete(settlement_id: int):
        ok = engine.store.delete_trader_settlement(settlement_id)
        return JSONResponse(
            {"ok": ok, "settlements": engine.store.list_trader_settlements()},
            status_code=200 if ok else 404,
        )
