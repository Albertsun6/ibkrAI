"""交易账本、日报、区间盈亏报告、命名操作报告与跨日 FIFO 批次改配路由模块（纯只读与本地复盘标注）。"""

from __future__ import annotations

import asyncio
from datetime import date as _date
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from ibkr_engine.engine_flex import effective_flex_report_meta
from ibkr_engine.web.http_helpers import csv_attachment_response, guard_panel_write, read_json_dict


def register_ledger_routes(
    app: FastAPI,
    engine: Any,
    *,
    templates: Jinja2Templates,
    ctx_fn: Callable[..., dict[str, Any]],
) -> None:
    def _nav_and_flow_dates() -> tuple[list[tuple[_date, float]], list[tuple[_date, float]]]:
        navs = []
        for row in engine.store.list_daily_nav():
            d_str = row["day_et"] if hasattr(row, "keys") else row[0]
            val = row["nav"] if hasattr(row, "keys") else row[1]
            try:
                navs.append((_date.fromisoformat(str(d_str)[:10]), float(val)))
            except (TypeError, ValueError):
                continue
        flows = []
        for row in engine.store.list_daily_flows():
            d_str = row["day_et"] if hasattr(row, "keys") else row[0]
            amt = row["amount"] if hasattr(row, "keys") else row[1]
            try:
                flows.append((_date.fromisoformat(str(d_str)[:10]), float(amt)))
            except (TypeError, ValueError):
                continue
        return navs, flows

    def _company_name_map() -> dict[str, str]:
        try:
            from ibkr_engine.company_names import cached_company_names, display_company_name

            cpath = getattr(getattr(engine, "cfg", None), "company_names_path", None)
            if not cpath:
                return {}
            raw_map = cached_company_names(cpath) or {}
            return {str(k).upper(): display_company_name(v) for k, v in raw_map.items() if k}
        except Exception:
            return {}

    def _execs_and_cache_key() -> tuple[tuple[dict[str, Any], ...] | list[dict[str, Any]], list[dict[str, Any]], tuple | None]:
        manual = engine.store.list_manual_pairings()
        cached_fn = getattr(engine.store, "cached_observed_executions", None)
        exec_stamp_fn = getattr(engine.store, "executions_stamp", None)
        pair_stamp_fn = getattr(engine.store, "manual_pairings_stamp", None)
        if callable(cached_fn) and callable(exec_stamp_fn) and callable(pair_stamp_fn):
            raw_execs = cached_fn()
            cache_key = (id(engine.store), exec_stamp_fn(), pair_stamp_fn())
            return raw_execs, manual, cache_key
        return [dict(r) for r in engine.store.list_observed_executions()], manual, None

    @app.get("/api/ledger")
    def api_ledger() -> dict[str, Any]:
        """只读每日交易账本：按订单合并拆单成交、按日/按标的归因与回撤统计。"""
        from ibkr_engine.ledger import build_ledger

        return build_ledger(engine.snapshot())

    @app.post("/api/ledger/sync-fills")
    def api_ledger_sync_fills(request: Request):
        """触发 IB Gateway 全量回放会话成交（不截断时间）并返回最新账本。纯只读。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=False)
        if sec is not None:
            return sec
        from ibkr_engine.ledger import build_ledger

        fn = getattr(engine.broker, "reconcile", None)
        if fn is not None:
            try:
                fn(force=True, full_replay=True)
            except TypeError:
                fn(force=True)
            except Exception:
                pass
        return build_ledger(engine.snapshot())

    @app.post("/api/ledger/sync-flex")
    async def api_ledger_sync_flex(request: Request):
        """触发 IBKR Flex 历史拉取（每日净值 + 出入金 + 历史成交）并返回最新账本。纯只读。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=False)
        if sec is not None:
            return sec
        from ibkr_engine.ledger import build_ledger

        body = await read_json_dict(request)
        qid = str(body.get("query_id") or "")
        tc_qid = str(body.get("trade_confirm_query_id") or "")

        def _run_sync() -> tuple[dict[str, Any], dict[str, Any]]:
            res = engine.sync_flex_now(qid, trade_confirm_query_id=tc_qid)
            return res, build_ledger(engine.snapshot())

        sync, ledger_data = await asyncio.to_thread(_run_sync)
        payload: dict[str, Any] = {"ok": bool(sync.get("ok")), "sync": sync, "ledger": ledger_data}
        if not sync.get("ok") and sync.get("error"):
            payload["error"] = sync["error"]
        return JSONResponse(
            payload,
            status_code=200 if sync.get("ok") else 400,
        )

    @app.get("/reports", response_class=HTMLResponse)
    def reports_index(request: Request):
        return templates.TemplateResponse(
            request,
            "reports.html",
            ctx_fn(request, reports=engine.store.list_daily_reports()),
        )

    @app.get("/reports/{day_et}", response_class=HTMLResponse)
    def report_one(day_et: str, request: Request):
        markdown = engine.store.get_daily_report(day_et)
        if not markdown:
            return HTMLResponse("没有这份日报", status_code=404)
        return templates.TemplateResponse(
            request,
            "report.html",
            ctx_fn(request, day_et=day_et, markdown=markdown),
        )

    @app.get("/api/reports")
    def api_reports() -> dict[str, Any]:
        return {"ok": True, "reports": engine.store.list_daily_reports()}

    @app.get("/api/reports/daily/{day_et}")
    def api_report_daily_one(day_et: str):
        markdown = engine.store.get_daily_report(day_et)
        if not markdown:
            return JSONResponse({"ok": False, "error": "没有这份日报"}, status_code=404)
        return {"ok": True, "day_et": day_et, "markdown": markdown}

    @app.get("/api/reports/pnl.csv")
    def api_reports_pnl_csv(start: str = "", end: str = "", symbol: str = ""):
        """导出指定区间（可选代码过滤）的盈亏与买卖配对明细 CSV（UTF-8 BOM）。纯只读。"""
        from ibkr_engine.pnl_reports import export_pnl_csv

        navs, flows = _nav_and_flow_dates()
        raw_execs, manual, cache_key = _execs_and_cache_key()
        flex_meta = effective_flex_report_meta(engine)
        csv_text = export_pnl_csv(
            raw_executions=raw_execs,
            nav_rows=navs,
            flow_rows=flows,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            start_str=start or None,
            end_str=end or None,
            symbol_filter=symbol or None,
            name_lookup=_company_name_map(),
            coverage_from=flex_meta["coverage_from"],
            coverage_to=flex_meta["coverage_to"],
            cache_key=cache_key,
        )
        safe_start = "".join(ch for ch in str(start or "") if ch.isalnum() or ch in ("_", "-")) or "recent"
        safe_end = "".join(ch for ch in str(end or "") if ch.isalnum() or ch in ("_", "-")) or "latest"
        fname = f"hetian-pnl-{safe_start}-{safe_end}.csv"
        return csv_attachment_response(csv_text, fname)

    @app.get("/api/reports/pnl")
    def api_reports_pnl(start: str = "", end: str = "", symbol: str = ""):
        """盈亏报告（UTC 归集、原币分加、链式 TWR、标的归因、日期→订单→成交三级展开）。纯只读。"""
        from ibkr_engine.pnl_reports import build_pnl_report

        navs, flows = _nav_and_flow_dates()
        raw_execs, manual, cache_key = _execs_and_cache_key()
        acct_rpnl = None
        if hasattr(engine, "broker") and engine.broker.is_connected():
            try:
                acct_rpnl = engine.broker.pnl().realized_pnl
            except Exception:
                acct_rpnl = None
        elif callable(getattr(engine, "snapshot", None)):
            snap = engine.snapshot()
            acct_rpnl = ((snap.get("pnl") or {}).get("realized")) if isinstance(snap, dict) else None
        flex_meta = effective_flex_report_meta(engine, nav_count_fallback=len(navs))
        res = build_pnl_report(
            raw_executions=raw_execs,
            nav_rows=navs,
            flow_rows=flows,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            start_str=start or None,
            end_str=end or None,
            symbol_filter=symbol or None,
            name_lookup=_company_name_map(),
            coverage_from=flex_meta["coverage_from"],
            coverage_to=flex_meta["coverage_to"],
            broker_daily_realized_usd=acct_rpnl,
            cache_key=cache_key,
        )
        res["trade_confirm_configured"] = bool(flex_meta["trade_confirm_query_id"])
        res["flex_meta"] = {
            "coverage_from": flex_meta["coverage_from"],
            "coverage_to": flex_meta["coverage_to"],
            "last_ok_at": flex_meta["last_ok_at"],
            "nav_count": flex_meta["nav_count"],
            "disabled_in_paper": flex_meta["disabled_in_paper"],
        }
        return res

    @app.get("/api/reports/ops")
    def api_reports_ops() -> dict[str, Any]:
        """列出所有命名操作报告。纯只读。"""
        return {"ok": True, "reports": engine.store.list_op_reports()}

    @app.get("/api/reports/ops/{report_id}.csv")
    def api_reports_ops_csv(report_id: int):
        """导出单份命名操作报告明细 CSV（UTF-8 BOM）。纯只读。"""
        from ibkr_engine.pnl_reports import export_op_report_csv

        rep = engine.store.get_op_report(report_id)
        if rep is None:
            return JSONResponse({"ok": False, "error": "操作报告不存在"}, status_code=404)
        raw_execs, manual, cache_key = _execs_and_cache_key()
        csv_text = export_op_report_csv(
            report=rep,
            raw_executions=raw_execs,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            name_lookup=_company_name_map(),
            cache_key=cache_key,
        )
        return csv_attachment_response(csv_text, f"hetian-op-{report_id}.csv")

    @app.get("/api/reports/ops/{report_id}")
    def api_reports_ops_detail(report_id: int):
        """查看单份命名操作报告（含订单合并与部分选中提示）。纯只读。"""
        from ibkr_engine.pnl_reports import build_op_report_detail

        rep = engine.store.get_op_report(report_id)
        if rep is None:
            return JSONResponse({"ok": False, "error": "操作报告不存在"}, status_code=404)
        raw_execs, manual, cache_key = _execs_and_cache_key()
        return build_op_report_detail(
            report=rep,
            raw_executions=raw_execs,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            name_lookup=_company_name_map(),
            cache_key=cache_key,
        )

    @app.post("/api/reports/ops/add")
    async def api_reports_ops_add(request: Request):
        """将选中订单或成交加入已有或新建的命名操作报告（自动去重）。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        exec_ids = [str(x).strip() for x in (body.get("exec_ids") or []) if str(x).strip()]
        report_id = body.get("report_id")
        report_name = str(body.get("report_name") or "").strip()
        try:
            if report_id is not None and str(report_id).strip():
                rid = int(report_id)
                rep = engine.store.get_op_report(rid)
                if rep is None:
                    return JSONResponse({"ok": False, "error": "操作报告不存在"}, status_code=404)
            else:
                created = engine.store.create_or_get_op_report(report_name)
                rid = created["id"]
            if exec_ids:
                res = engine.store.add_fills_to_op_report(rid, exec_ids)
            else:
                rep = engine.store.get_op_report(rid) or {"id": rid, "name": report_name, "exec_ids": []}
                res = {"report_id": rid, "report_name": rep["name"], "added_count": 0, "total_count": len(rep["exec_ids"])}
            return {"ok": True, **res, "reports": engine.store.list_op_reports()}
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/reports/ops/{report_id}/remove")
    async def api_reports_ops_remove(report_id: int, request: Request):
        """从指定操作报告移出单笔或多笔成交（不影响其他报告）。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        exec_ids_in = [str(x).strip() for x in (body.get("exec_ids") or []) if str(x).strip()]
        exec_id = str(body.get("exec_id") or "").strip()
        if exec_ids_in:
            res = engine.store.remove_fills_from_op_report(report_id, exec_ids_in)
            return {"ok": True, **res, "reports": engine.store.list_op_reports()}
        if not exec_id:
            return JSONResponse({"ok": False, "error": "缺少 exec_id"}, status_code=400)
        res = engine.store.remove_fill_from_op_report(report_id, exec_id)
        return {"ok": True, **res, "reports": engine.store.list_op_reports()}

    @app.post("/api/reports/ops/{report_id}/rename")
    async def api_reports_ops_rename(report_id: int, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        new_name = str(body.get("name") or "").strip()
        try:
            res = engine.store.rename_op_report(report_id, new_name)
            return {"ok": True, **res, "reports": engine.store.list_op_reports()}
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.delete("/api/reports/ops/{report_id}")
    def api_reports_ops_delete(report_id: int, request: Request):
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=False)
        if sec is not None:
            return sec
        ok = engine.store.delete_op_report(report_id)
        return JSONResponse({"ok": ok, "reports": engine.store.list_op_reports()}, status_code=200 if ok else 404)

    @app.get("/api/reports/pairings/{exec_id}")
    def api_reports_pairing_detail(exec_id: str):
        """查询单笔成交的跨日买卖配对详情及可选更早开仓候选列表。纯只读。"""
        from ibkr_engine.pnl_reports import get_fill_pairing_detail

        raw_execs, manual, cache_key = _execs_and_cache_key()
        detail = get_fill_pairing_detail(
            raw_executions=raw_execs,
            manual_pairings=manual,
            exec_id=exec_id,
            cache_key=cache_key,
        )
        if detail is None:
            return JSONResponse({"ok": False, "error": "未找到该笔成交记录"}, status_code=404)
        return {"ok": True, "pairing": detail}

    @app.post("/api/reports/pairings/{exec_id}/preview")
    async def api_reports_pairing_preview(exec_id: str, request: Request):
        """预览手动改配前后的配对价差盈亏与剩余数量（全历史防冲突校验，不落库）。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import preview_fill_manual_pairing

        body = await read_json_dict(request)
        allocs = body.get("allocations") or []
        raw_execs, manual, _ck = _execs_and_cache_key()
        res = preview_fill_manual_pairing(
            raw_executions=list(raw_execs),
            manual_pairings=manual,
            close_exec_id=exec_id,
            allocations=allocs,
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/reports/pairings/{exec_id}")
    async def api_reports_pairing_save(exec_id: str, request: Request):
        """保存手动改配（保存前原子防冲突校验，失败时保留原配对）。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import get_fill_pairing_detail, preview_fill_manual_pairing

        body = await read_json_dict(request)
        allocs = body.get("allocations") or []
        raw_execs, manual, _ck = _execs_and_cache_key()
        res = preview_fill_manual_pairing(
            raw_executions=list(raw_execs),
            manual_pairings=manual,
            close_exec_id=exec_id,
            allocations=allocs,
        )
        if not res.get("ok"):
            return JSONResponse(res, status_code=400)
        engine.store.replace_manual_pairings_for_close(
            account_key=res["account_key"],
            contract_key=res["contract_key"],
            close_exec_id=exec_id,
            allocations=res["allocations"],
        )
        raw_execs2, manual2, cache_key2 = _execs_and_cache_key()
        updated = get_fill_pairing_detail(
            raw_executions=raw_execs2,
            manual_pairings=manual2,
            exec_id=exec_id,
            cache_key=cache_key2,
        )
        return {"ok": True, "pairing": updated, "preview": res}

    @app.post("/api/reports/pairings/{exec_id}/reset")
    def api_reports_pairing_reset(exec_id: str, request: Request):
        """恢复该笔平仓成交的自动 FIFO 配对。"""
        sec = guard_panel_write(request, engine, strict_csrf=False, require_json=False)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import get_fill_pairing_detail

        engine.store.reset_manual_pairings_for_close(exec_id)
        raw_execs, manual, cache_key = _execs_and_cache_key()
        updated = get_fill_pairing_detail(
            raw_executions=raw_execs,
            manual_pairings=manual,
            exec_id=exec_id,
            cache_key=cache_key,
        )
        return {"ok": True, "pairing": updated}

    from ibkr_engine.web.routes_traders import register_trader_routes

    register_trader_routes(
        app,
        engine,
        nav_and_flow_dates=_nav_and_flow_dates,
        company_name_map=_company_name_map,
        execs_and_cache_key=_execs_and_cache_key,
    )

    @app.get("/api/reports/{day_et}")
    def api_report_one(day_et: str):
        markdown = engine.store.get_daily_report(day_et)
        if not markdown:
            return JSONResponse({"ok": False, "error": "没有这份日报"}, status_code=404)
        return {"ok": True, "day_et": day_et, "markdown": markdown}
