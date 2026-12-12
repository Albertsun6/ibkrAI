"""统一总账/明细账、多归属管理、交易流水与时段分析路由模块（ADR-0024 v11）。"""

from __future__ import annotations

import logging
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.bookkeeping import (
    IdempotencyConflictError,
    add_bookkeeping_entry,
    add_person,
    batch_update_entry_owners,
    build_bookkeeping_summary,
    delete_bookkeeping_entry,
    delete_person,
    export_bookkeeping_csv,
    fetch_live_positions_safe,
    list_people,
    set_default_person,
    update_person,
)
from ibkr_engine.db import transaction
from ibkr_engine.trade_time_analytics import (
    build_pnl_time_report,
    build_trades_history,
    export_trades_history_csv,
)
from ibkr_engine.web.http_helpers import csv_attachment_response, guard_panel_write, require_json_dict


def register_bookkeeping_routes(
    app: FastAPI,
    engine: Any,
    *,
    deny_panel_api: Callable[[Request], Any] | None = None,
    actor_of: Callable[[Request], str] | None = None,
    ip_of: Callable[[Request], str] | None = None,
) -> None:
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

    def _raw_execs_and_pairings() -> tuple[list[dict[str, Any]] | tuple[dict[str, Any], ...], list[dict[str, Any]]]:
        cached_fn = getattr(engine.store, "cached_observed_executions", None)
        raw_execs = cached_fn() if callable(cached_fn) else [dict(r) for r in engine.store.list_observed_executions()]
        return raw_execs, engine.store.list_manual_pairings()

    def _audit(request: Request, action: str, detail: str) -> None:
        actor = actor_of(request) if callable(actor_of) else "panel"
        ip = ip_of(request) if callable(ip_of) else ""
        audit_fn = getattr(engine.store, "audit", None)
        rec_fn = getattr(engine.store, "record_panel_audit", None)
        try:
            if callable(audit_fn):
                audit_fn(actor, action, detail=detail, ip=ip)
            elif callable(rec_fn):
                rec_fn(actor=actor, ip=ip, action=action, detail=detail)
        except Exception:
            logging.getLogger("ibkr_engine").warning("记录记账/交易历史面板审计失败: %s", action, exc_info=True)

    @app.get("/api/trades/history")
    def api_trades_history(
        preset: str = "",
        start: str = "",
        end: str = "",
        session: str = "all",
        time_from: str = "",
        time_to: str = "",
        side: str = "all",
        trader: str = "all",
        symbol: str = "",
    ) -> dict[str, Any]:
        raw_execs, _ = _raw_execs_and_pairings()
        people = list_people(engine.store, include_inactive=True)
        return build_trades_history(
            raw_executions=raw_execs,
            assignments=engine.store.list_ledger_owner_assignments(),
            default_trader=engine.store.get_default_trade_person(),
            people=people,
            name_lookup=_company_name_map(),
            preset=preset,
            start_str=start,
            end_str=end,
            session_filter=session,
            time_from=time_from,
            time_to=time_to,
            side_filter=side,
            trader_filter=trader,
            symbol_filter=symbol,
            default_history=engine.store.get_owner_default_history(),
            trader_config=engine.store.get_trader_config(),
        )

    @app.get("/api/trades/history.csv")
    def api_trades_history_csv(
        preset: str = "",
        start: str = "",
        end: str = "",
        session: str = "all",
        time_from: str = "",
        time_to: str = "",
        side: str = "all",
        trader: str = "all",
        symbol: str = "",
    ) -> Any:
        rep = api_trades_history(
            preset=preset,
            start=start,
            end=end,
            session=session,
            time_from=time_from,
            time_to=time_to,
            side=side,
            trader=trader,
            symbol=symbol,
        )
        fname = f"hetian-trades-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_trades_history_csv(rep), fname)

    @app.post("/api/trades/assign-trader")
    async def api_trades_assign_trader(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            changed = 0
            with transaction(engine.store.conn):
                if "default_person_id" in body and body.get("default_person_id") is not None:
                    pid = str(body.get("default_person_id") or "").strip()
                    set_default_person(engine.store, pid)
                    _audit(request, "trades.default_trader", f"default={pid}")
                if "exec_ids" in body:
                    eids = [str(x).strip() for x in (body.get("exec_ids") or []) if str(x).strip()]
                    tid = str(body.get("person_id") or "").strip()
                    if tid:
                        valid_ids = {p["id"] for p in list_people(engine.store, include_inactive=False)}
                        if tid not in valid_ids:
                            raise ValueError("指定归属不存在或已停用")
                    changed = engine.store.assign_exec_traders(eids, tid)
                    _audit(request, "trades.assign_trader", f"count={len(eids)} person={tid or 'default'}")
            return {
                "ok": True,
                "changed": changed,
                "default_trader": engine.store.get_default_trade_person(),
            }
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.get("/api/reports/pnl-time")
    def api_reports_pnl_time(
        preset: str = "",
        start: str = "",
        end: str = "",
        trader: str = "all",
        symbol: str = "",
        time_basis: str = "entry",
    ) -> dict[str, Any]:
        raw_execs, manual = _raw_execs_and_pairings()
        people = list_people(engine.store, include_inactive=True)
        return build_pnl_time_report(
            raw_executions=raw_execs,
            manual_pairings=manual,
            assignments=engine.store.list_ledger_owner_assignments(),
            default_trader=engine.store.get_default_trade_person(),
            people=people,
            name_lookup=_company_name_map(),
            preset=preset,
            start_str=start,
            end_str=end,
            trader_filter=trader,
            symbol_filter=symbol,
            time_basis=time_basis,
            default_history=engine.store.get_owner_default_history(),
            trader_config=engine.store.get_trader_config(),
        )

    @app.get("/api/bookkeeping/summary")
    def api_bookkeeping_summary(
        preset: str = "",
        start: str = "",
        end: str = "",
        person: str = "all",
        kind: str = "all",
        q: str = "",
    ) -> dict[str, Any]:
        raw_execs, manual = _raw_execs_and_pairings()
        positions, val_ok, val_err = fetch_live_positions_safe(engine)
        return build_bookkeeping_summary(
            store=engine.store,
            raw_executions=raw_execs,
            manual_pairings=manual,
            borrow_fees=engine.store.list_flex_borrow_fees(),
            flex_dividends=engine.store.list_flex_dividends(),
            interest_vouchers=engine.store.list_flex_interest_vouchers(),
            live_positions=positions,
            preset=preset,
            start_str=start,
            end_str=end,
            person_filter=person,
            kind_filter=kind,
            query=q,
            valuation_available=val_ok,
            valuation_error=val_err,
        )

    @app.get("/api/bookkeeping/entries.csv")
    def api_bookkeeping_entries_csv(
        preset: str = "",
        start: str = "",
        end: str = "",
        person: str = "all",
        kind: str = "all",
        q: str = "",
    ) -> Any:
        rep = api_bookkeeping_summary(preset=preset, start=start, end=end, person=person, kind=kind, q=q)
        fname = f"hetian-bookkeeping-{rep['start_date']}-{rep['end_date']}.csv"
        return csv_attachment_response(export_bookkeeping_csv(rep), fname)

    @app.post("/api/bookkeeping/entries")
    async def api_bookkeeping_entry_add(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            idem = str(body.get("idempotency_key") or request.headers.get("Idempotency-Key") or "")
            rec = add_bookkeeping_entry(
                engine.store,
                entry_date=str(body.get("entry_date") or ""),
                kind=str(body.get("kind") or ""),
                category=str(body.get("category") or ""),
                person_id=str(body.get("person_id") or ""),
                symbol=str(body.get("symbol") or ""),
                currency=str(body.get("currency") or "USD"),
                fx_rate=float(body.get("fx_rate") if body.get("fx_rate") is not None else 1.0),
                raw_amount=body.get("raw_amount"),
                note=str(body.get("note") or ""),
                idempotency_key=idem,
            )
            if not rec.get("idempotent_replay"):
                _audit(request, "bookkeeping.entry_add", f"id={rec['id']} kind={rec['kind']} amt={rec['amount_usd']}")
            return {"ok": True, "entry": rec}
        except IdempotencyConflictError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=409)
        except (ValueError, TypeError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/bookkeeping/entries/batch-owner")
    async def api_bookkeeping_batch_owner(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            raw_execs, manual = _raw_execs_and_pairings()
            res = batch_update_entry_owners(
                engine.store,
                targets=body.get("targets") or [],
                owner_id=str(body.get("owner_id") or ""),
                raw_executions=raw_execs,
                manual_pairings=manual,
            )
            _audit(request, "bookkeeping.batch_owner", f"count={res['updated_count']} owner={res['owner_id']}")
            return res
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.delete("/api/bookkeeping/entries/{entry_id}")
    def api_bookkeeping_entry_delete(entry_id: int, request: Request) -> JSONResponse:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=False)
        if denied is not None:
            return denied
        ok = delete_bookkeeping_entry(engine.store, entry_id)
        if ok:
            _audit(request, "bookkeeping.entry_delete", f"id={entry_id}")
        return JSONResponse({"ok": ok}, status_code=200 if ok else 404)

    @app.get("/api/bookkeeping/people")
    def api_bookkeeping_people_list() -> dict[str, Any]:
        default_owner = engine.store.get_default_trade_person()
        return {
            "ok": True,
            "people": list_people(engine.store, include_inactive=True),
            "default_owner": default_owner,
            "default_trader": default_owner,
        }

    @app.post("/api/bookkeeping/people")
    async def api_bookkeeping_person_add(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            person = add_person(engine.store, name=str(body.get("name") or ""), role=str(body.get("role") or ""))
            _audit(request, "bookkeeping.person_add", f"id={person['id']}")
            default_owner = engine.store.get_default_trade_person()
            return {
                "ok": True,
                "person": person,
                "people": list_people(engine.store, include_inactive=True),
                "default_owner": default_owner,
                "default_trader": default_owner,
            }
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.put("/api/bookkeeping/people/{person_id}")
    async def api_bookkeeping_person_update(person_id: str, request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            person = update_person(
                engine.store,
                person_id,
                name=body.get("name") if "name" in body else None,
                role=body.get("role") if "role" in body else None,
                active=body.get("active") if "active" in body else None,
                successor_id=str(body.get("successor_id") or "") if "successor_id" in body else None,
            )
            _audit(request, "bookkeeping.person_update", f"id={person_id} active={person['active']}")
            default_owner = engine.store.get_default_trade_person()
            return {
                "ok": True,
                "person": person,
                "people": list_people(engine.store, include_inactive=True),
                "default_owner": default_owner,
                "default_trader": default_owner,
            }
        except KeyError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.delete("/api/bookkeeping/people/{person_id}")
    def api_bookkeeping_person_delete(person_id: str, request: Request) -> JSONResponse:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=False)
        if denied is not None:
            return denied
        try:
            ok = delete_person(engine.store, person_id)
            if ok:
                _audit(request, "bookkeeping.person_delete", f"id={person_id}")
            default_owner = engine.store.get_default_trade_person()
            return JSONResponse(
                {
                    "ok": ok,
                    "people": list_people(engine.store, include_inactive=True),
                    "default_owner": default_owner,
                    "default_trader": default_owner,
                },
                status_code=200 if ok else 404,
            )
        except KeyError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.put("/api/bookkeeping/default-owner")
    async def api_bookkeeping_default_owner(request: Request) -> Any:
        denied = guard_panel_write(request, engine, deny_panel_api, strict_csrf=True, require_json=True)
        if denied is not None:
            return denied
        body, err = await require_json_dict(request)
        if err is not None or body is None:
            return err
        try:
            pid = str(body.get("person_id") or "").strip()
            person = set_default_person(engine.store, pid)
            _audit(request, "bookkeeping.default_owner", f"default={pid}")
            return {
                "ok": True,
                "person": person,
                "people": list_people(engine.store, include_inactive=True),
                "default_owner": pid,
                "default_trader": pid,
            }
        except KeyError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
