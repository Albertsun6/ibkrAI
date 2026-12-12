"""AI 入口本地常驻语音唤醒 HTTP 配置、票据签发与 WS 安全代理路由模块。"""

from __future__ import annotations

import asyncio
import secrets
from typing import Any, Callable

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse

from ibkr_engine.voice_wake import (
    DEFAULT_INSTALL_KWS_CMD,
    WakeTicketBroker,
    check_wake_loopback_request,
    load_wake_config,
    probe_local_kws_status,
    run_wake_ws_proxy,
    save_wake_config,
)
from ibkr_engine.web.auth import check_panel_connection_gate
from ibkr_engine.web.http_helpers import guard_panel_write, require_json_dict
from ibkr_engine.web.routes_ai import _valid_ws_origin


def register_wake_routes(
    app: FastAPI,
    engine: Any,
    *,
    deny_panel_api: Callable[[Request], Any],
) -> None:
    wake_broker = WakeTicketBroker()
    app.state.wake_broker = wake_broker

    @app.get("/api/ai/wake-config")
    def api_ai_wake_config(request: Request):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        lb_ok, lb_reason = check_wake_loopback_request(request)
        data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
        return {
            "ok": True,
            "loopback_ok": lb_ok,
            "loopback_reason": lb_reason,
            "config": load_wake_config(data_dir),
            "kws_status": probe_local_kws_status(),
            "install_cmd": DEFAULT_INSTALL_KWS_CMD,
        }

    @app.put("/api/ai/wake-config")
    async def api_ai_wake_config_save(request: Request):
        sec = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
        )
        if sec is not None:
            return sec
        body, err_resp = await require_json_dict(request, err_key="error", err_msg="JSON 无效")
        if err_resp is not None or body is None:
            return err_resp
        try:
            saved = save_wake_config(getattr(getattr(engine, "cfg", None), "data_dir", None), body)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return {"ok": True, "config": saved}

    @app.post("/api/ai/wake-ticket")
    async def api_ai_wake_ticket(request: Request):
        sec = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
        )
        if sec is not None:
            return sec
        lb_ok, lb_reason = check_wake_loopback_request(request)
        if not lb_ok:
            return JSONResponse({"ok": False, "error": lb_reason}, status_code=403)
        ok_gate, actor = check_panel_connection_gate(engine.cfg, request)
        if not ok_gate:
            return JSONResponse({"ok": False, "error": actor}, status_code=403)
        origin = str(request.headers.get("origin") or "").strip().lower()
        host = str(request.headers.get("host") or request.url.netloc or "").strip().lower()
        ticket = wake_broker.issue_wake_ticket(actor=actor, origin=origin, host=host, ttl_sec=60.0)
        return {"ok": True, "ticket": ticket, "expires_in_sec": 60}

    @app.websocket("/api/ai/wake-ws")
    async def api_ai_wake_ws(websocket: WebSocket):
        ok_gate, actor = check_panel_connection_gate(engine.cfg, websocket)
        if not ok_gate:
            await websocket.close(code=4403)
            return

        origin_ok, origin, host = _valid_ws_origin(engine, websocket)
        if not origin_ok:
            await websocket.close(code=4403)
            return

        lb_ok, _ = check_wake_loopback_request(websocket)
        if not lb_ok:
            await websocket.close(code=4403)
            return

        ticket = str(websocket.query_params.get("ticket") or "").strip()
        if not wake_broker.consume_wake_ticket(ticket, actor=actor, origin=origin, host=host):
            await websocket.close(code=4403)
            return

        await websocket.accept()
        sid = f"wk_{secrets.token_hex(8)}"
        raw_preempt = str(websocket.query_params.get("preempt") or "1").strip().lower()
        allow_preempt = raw_preempt not in {"0", "false", "no", "off"}
        preempt_ev = asyncio.Event()
        done_ev = asyncio.Event()
        ok_cap, cap_err, evicted = wake_broker.acquire_wake_session_with_preempt(
            sid,
            actor=actor,
            preempt_cb=preempt_ev.set,
            done_event=done_ev,
            allow_preempt=allow_preempt,
        )
        if not ok_cap:
            await websocket.send_json({"type": "error", "code": 4429, "message": cap_err})
            await websocket.close(code=4429)
            return

        for evict_cb, evict_done in evicted:
            try:
                evict_cb()
                if evict_done is not None:
                    await asyncio.wait_for(evict_done.wait(), timeout=0.8)
            except Exception:
                pass

        try:
            await run_wake_ws_proxy(
                websocket,
                engine=engine,
                wake_broker=wake_broker,
                session_id=sid,
                preempt_event=preempt_ev,
            )
        finally:
            done_ev.set()
