"""交易账本、日报、区间盈亏报告、命名操作报告与跨日 FIFO 批次改配路由模块（纯只读与本地复盘标注）。"""

from __future__ import annotations

import asyncio
from datetime import date as _date
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from ibkr_engine.engine_flex import effective_flex_report_meta
from ibkr_engine.us_session import is_us_equity_session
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
            cache_key = (engine.store.store_uid, exec_stamp_fn(), pair_stamp_fn())
            return raw_execs, manual, cache_key
        return [dict(r) for r in engine.store.list_observed_executions()], manual, None

    @app.post("/api/ledger/sync-fills")
    def api_ledger_sync_fills(request: Request):
        """触发 IB Gateway 全量回放会话成交（不截断时间）并返回最新账本。纯只读。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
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
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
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

    @app.get("/api/nav-history")
    def api_nav_history(days: int = 30) -> dict[str, Any]:
        """近几个有记录的日子的净值（默认 30），这段时间里每天的出入金，和落在工作日的假日。"""
        navs, flows = _nav_and_flow_dates()
        days = navs[-max(1, min(days, 3700)):]
        moved = [[d.isoformat(), amt] for d, amt in flows if days and amt and d > days[0][0]]
        holidays = [d.isoformat() for d, _ in days if d.weekday() < 5 and not is_us_equity_session(d)]
        return {"ok": True, "days": [[d.isoformat(), nav] for d, nav in days], "flows": moved, "holidays": holidays}

    @app.get("/api/reports/daily/{day_et}")
    def api_report_daily_one(day_et: str):
        markdown = engine.store.get_daily_report(day_et)
        if not markdown:
            return JSONResponse({"ok": False, "error": "没有这份日报"}, status_code=404)
        return {"ok": True, "day_et": day_et, "markdown": markdown}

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
        mm_groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        csv_text = export_op_report_csv(
            report=rep,
            raw_executions=raw_execs,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            name_lookup=_company_name_map(),
            cache_key=cache_key,
            manual_match_groups=mm_groups,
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
        mm_groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        return build_op_report_detail(
            report=rep,
            raw_executions=raw_execs,
            report_map=engine.store.exec_report_map(),
            manual_pairings=manual,
            name_lookup=_company_name_map(),
            cache_key=cache_key,
            manual_match_groups=mm_groups,
        )

    @app.post("/api/reports/ops/add")
    async def api_reports_ops_add(request: Request):
        """将选中订单或成交加入已有或新建的命名操作报告（自动去重）。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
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
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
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
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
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
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        ok = engine.store.delete_op_report(report_id)
        return JSONResponse({"ok": ok, "reports": engine.store.list_op_reports()}, status_code=200 if ok else 404)

    @app.get("/api/reports/pairings/{exec_id}")
    def api_reports_pairing_detail(exec_id: str):
        """查询单笔成交的跨日买卖配对详情及可选更早开仓候选列表。纯只读。"""
        from ibkr_engine.pnl_reports import get_fill_pairing_detail

        raw_execs, manual, cache_key = _execs_and_cache_key()
        mm_groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        detail = get_fill_pairing_detail(
            raw_executions=raw_execs,
            manual_pairings=manual,
            exec_id=exec_id,
            cache_key=cache_key,
            manual_match_groups=mm_groups,
        )
        if detail is None:
            return JSONResponse({"ok": False, "error": "未找到该笔成交记录"}, status_code=404)
        return {"ok": True, "pairing": detail}

    @app.post("/api/reports/pairings/{exec_id}/preview")
    async def api_reports_pairing_preview(exec_id: str, request: Request):
        """预览手动改配前后的配对价差盈亏与剩余数量（全历史防冲突校验，不落库）。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import preview_fill_manual_pairing

        body = await read_json_dict(request)
        allocs = body.get("allocations") or []
        raw_execs, manual, _ck = _execs_and_cache_key()
        mm_groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        res = preview_fill_manual_pairing(
            raw_executions=list(raw_execs),
            manual_pairings=manual,
            close_exec_id=exec_id,
            allocations=allocs,
            manual_match_groups=mm_groups,
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/reports/pairings/{exec_id}")
    async def api_reports_pairing_save(exec_id: str, request: Request):
        """保存手动改配（保存前原子防冲突校验，失败时保留原配对）。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import get_fill_pairing_detail

        body = await read_json_dict(request)
        allocs = body.get("allocations") or []
        saved = await asyncio.to_thread(
            engine.store.save_validated_manual_pairings,
            close_exec_id=exec_id,
            allocations=allocs,
        )
        if not saved.get("ok"):
            return JSONResponse(saved, status_code=400)
        res = saved["preview"]
        raw_execs2, manual2, cache_key2 = _execs_and_cache_key()
        mm_groups2 = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        updated = get_fill_pairing_detail(
            raw_executions=raw_execs2,
            manual_pairings=manual2,
            exec_id=exec_id,
            cache_key=cache_key2,
            manual_match_groups=mm_groups2,
        )
        return {"ok": True, "pairing": updated, "preview": res}

    @app.post("/api/reports/pairings/{exec_id}/reset")
    def api_reports_pairing_reset(exec_id: str, request: Request):
        """恢复该笔平仓成交的自动 FIFO 配对。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        from ibkr_engine.pnl_reports import get_fill_pairing_detail

        engine.store.reset_manual_pairings_for_close(exec_id)
        raw_execs, manual, cache_key = _execs_and_cache_key()
        mm_groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        updated = get_fill_pairing_detail(
            raw_executions=raw_execs,
            manual_pairings=manual,
            exec_id=exec_id,
            cache_key=cache_key,
            manual_match_groups=mm_groups,
        )
        return {"ok": True, "pairing": updated}

    @app.get("/api/reports/manual-matches")
    def api_reports_manual_matches_get(symbol: str = "", start: str = "", end: str = ""):
        """查询标的候选挂单（含可配余量与底层拆单）及当前已生效人工匹配组。纯只读。"""
        from ibkr_engine.manual_matching import build_manual_match_workbench

        raw_execs, _manual, _ck = _execs_and_cache_key()
        return build_manual_match_workbench(
            store=engine.store,
            raw_executions=raw_execs,
            symbol=symbol,
            start_str=start,
            end_str=end,
        )

    @app.post("/api/reports/manual-matches/preview")
    async def api_reports_manual_matches_preview(request: Request):
        """预览人工匹配组（含完整汇率与乘数、校验平衡与余量，不落库）。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.gifted_stock import without_gifts
        from ibkr_engine.manual_matching import validate_and_preview_manual_match_group
        from ibkr_engine.pnl_reports import _normalize_all_fills
        from ibkr_engine.position_lots import fill_fx_rate, known_fx_rates

        body = await read_json_dict(request)
        raw_execs, manual, _ck = _execs_and_cache_key()
        raw_by_id = {str((r if isinstance(r, dict) else dict(r)).get("exec_id") or ""): (r if isinstance(r, dict) else dict(r)) for r in raw_execs}
        known_fx = known_fx_rates(raw_by_id.values())
        fills = _normalize_all_fills(list(raw_execs))
        for f in fills:
            raw = raw_by_id.get(str(f["exec_id"])) or {}
            fx = fill_fx_rate(f["currency"], raw.get("fx_rate_to_base"), known_fx)
            f["fx_rate"] = fx
            f["comm_usd"] = (float(f["commission"]) * fx) if f.get("commission") is not None else 0.0
        fills = without_gifts(fills, engine.store)
        groups = engine.store.list_manual_match_groups() if hasattr(engine.store, "list_manual_match_groups") else []
        res = validate_and_preview_manual_match_group(
            fills=fills,
            existing_groups=groups,
            existing_legacy_pairings=manual,
            owner_id=str(body.get("owner_id") or ""),
            proposed_legs=list(body.get("legs") or ()),
            note=str(body.get("note") or ""),
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/reports/manual-matches")
    async def api_reports_manual_matches_save(request: Request):
        """原子校验并保存人工匹配组（审计与落库同事务，失败自动回滚）。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        from ibkr_engine.manual_matching import build_manual_match_workbench

        body = await read_json_dict(request)
        host = request.client.host if getattr(request, "client", None) else ""
        saved = await asyncio.to_thread(
            engine.store.save_validated_manual_match_group,
            owner_id=str(body.get("owner_id") or ""),
            legs=list(body.get("legs") or ()),
            note=str(body.get("note") or ""),
            audit_actor="panel",
            audit_ip=host,
        )
        if not saved.get("ok"):
            return JSONResponse(saved, status_code=400)
        sym = str((saved.get("group") or {}).get("symbol") or "")
        raw_execs2, _m2, _ck2 = _execs_and_cache_key()
        wb = await asyncio.to_thread(build_manual_match_workbench, store=engine.store, raw_executions=raw_execs2, symbol=sym)
        return {"ok": True, "match_id": saved["match_id"], "group": saved["group"], "preview": saved["preview"], "workbench": wb}

    @app.delete("/api/reports/manual-matches/{match_id}")
    def api_reports_manual_matches_delete(match_id: str, request: Request):
        """解除单组人工匹配（审计与删除同事务），自动恢复默认 FIFO。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=False)
        if sec is not None:
            return sec
        host = request.client.host if getattr(request, "client", None) else ""
        ok = engine.store.delete_manual_match_group(match_id, audit_actor="panel", audit_ip=host)
        return JSONResponse({"ok": ok, "match_id": match_id}, status_code=200 if ok else 404)

    @app.post("/api/reports/manual-matches/reset")
    async def api_reports_manual_matches_reset(request: Request):
        """按标的或合约清空全部人工匹配组（审计与清空同事务），恢复默认整户 FIFO。"""
        sec = guard_panel_write(request, engine, strict_csrf=True, require_json=True)
        if sec is not None:
            return sec
        body = await read_json_dict(request)
        sym = str(body.get("symbol") or "").strip().upper()
        ck = str(body.get("contract_key") or "").strip()
        host = request.client.host if getattr(request, "client", None) else ""
        removed = engine.store.reset_manual_match_groups(symbol=sym, contract_key=ck, audit_actor="panel", audit_ip=host)
        return {"ok": True, "removed": removed}

    from ibkr_engine.web.routes_traders import register_trader_routes

    register_trader_routes(
        app,
        engine,
        nav_and_flow_dates=_nav_and_flow_dates,
        company_name_map=_company_name_map,
        execs_and_cache_key=_execs_and_cache_key,
    )
