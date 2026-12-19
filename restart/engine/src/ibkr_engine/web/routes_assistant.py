"""外部炒股小助 /assistant/v1/* 受控命令路由模块（带 HMAC 防重放鉴权与速率限制）。"""

from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ibkr_engine.assistant_reads import hist_command, news_command, watchlist_command
from ibkr_engine.web.auth import RateLimiter, verify_assistant


def _pending_public(engine: Any) -> list:
    """待确认草稿。字段里没有账户号。"""
    snap = engine.snapshot()
    return list(snap.get("drafts_pending") or [])


def _confirm_command(engine: Any, kind: str, payload: dict, actor: str) -> dict:
    """炒股小助口头确认。渠道必须是 voice，并带峰哥原话摘要和具体草稿或订单号。"""
    draft_id = str(payload.get("draft_id") or payload.get("order_id") or payload.get("ib_order_id") or "")
    channel = str(payload.get("channel") or "")
    if channel != "voice":
        return {"ok": False, "error": "炒股小助这条命令的确认渠道必须是 voice"}
    credential = {
        "draft_id": draft_id,
        "order_id": str(payload.get("order_id") or payload.get("ib_order_id") or ""),
        "channel": "voice",
        "confirmed_at": str(payload.get("confirmed_at") or ""),
        "actor": actor,
        "utterance": str(payload.get("utterance") or payload.get("summary") or ""),
        "symbol": payload.get("symbol"),
        "side": payload.get("side"),
        "qty": payload.get("qty"),
        "order_type": payload.get("order_type"),
        "limit_price": payload.get("limit_price", payload.get("price")),
        "tif": payload.get("tif"),
        "notional": payload.get("notional"),
        "legs": payload.get("legs"),
        "leg": payload.get("leg") or "",
        "ack_over_limit": payload.get("ack_over_limit"),
        "dont_ask_again": payload.get("dont_ask_again"),
    }
    ack = bool(payload.get("ack_warnings"))
    if kind == "submit":
        result = engine.confirm_and_submit(draft_id, credential, ack_warnings=ack)
    elif kind == "cancel":
        result = engine.confirm_cancel(draft_id, credential)
    elif kind == "amend":
        try:
            price = float(payload.get("limit_price"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "改单需要 limit_price"}
        result = engine.confirm_amend(draft_id, credential, price)
    else:
        return {"ok": False, "error": "未知确认动作"}
    result["cmd"] = f"confirm_and_{kind}" if kind != "submit" else "confirm_and_submit"
    return result


def register_assistant_routes(
    app: FastAPI,
    engine: Any,
    *,
    api_limiter: RateLimiter,
    ip_of: Callable[[Request], str],
) -> None:
    async def _assistant_auth(request: Request) -> JSONResponse | None:
        ip = ip_of(request)
        if not getattr(engine.cfg, "assistant_enabled", True):
            engine.store.audit("assistant", "disabled_block", detail=request.url.path, ip=ip)
            return JSONResponse({"ok": False, "error": "外部助手接口已停用"}, status_code=403)
        if not api_limiter.allow(f"asst:{ip}"):
            return JSONResponse({"ok": False, "error": "速率限制"}, status_code=429)
        body = await request.body()
        auth = request.headers.get("authorization") or ""
        bearer = ""
        if auth.lower().startswith("bearer "):
            bearer = auth[7:].strip()
        ok, why = verify_assistant(
            engine.cfg,
            engine.store,
            bearer=bearer,
            timestamp=request.headers.get("x-engine-timestamp") or "",
            nonce=request.headers.get("x-engine-nonce") or "",
            signature=request.headers.get("x-engine-signature") or "",
            method=request.method,
            path=request.url.path,
            body=body,
        )
        if not ok:
            engine.store.audit("assistant", "auth_fail", detail=why, ip=ip)
            return JSONResponse({"ok": False, "error": why}, status_code=401)
        request.state.body = body
        request.state.actor = "assistant"
        return None

    def _run_command(cmd: str, draft_id: str, actor: str, ip: str, payload: dict | None = None) -> dict:
        cmd = (cmd or "").strip().lower()
        if cmd == "news":
            return news_command(engine.cfg.data_dir)
        if cmd == "watchlist":
            return watchlist_command(engine)
        if cmd == "hist":
            return hist_command(engine.cfg.data_dir, payload)
        if cmd == "status":
            return {"ok": True, "cmd": cmd, **engine.snapshot()["status"]}
        if cmd == "positions":
            return {"ok": True, "cmd": cmd, "positions": engine.snapshot()["positions"]}
        if cmd == "orders":
            snap = engine.snapshot()
            return {"ok": True, "cmd": cmd, "open_orders": snap["open_orders"], "executions": snap["executions_today"]}
        if cmd == "executions":
            return {"ok": True, "cmd": cmd, "executions": engine.snapshot()["executions_today"]}
        if cmd == "pnl":
            return {"ok": True, "cmd": cmd, "pnl": engine.snapshot()["pnl"]}
        if cmd == "drafts":
            return {"ok": True, "cmd": cmd, "drafts": engine.snapshot()["drafts"]}
        if cmd in {"pending_drafts", "pending-drafts"}:
            return {"ok": True, "cmd": "pending_drafts", "drafts": _pending_public(engine)}
        if cmd == "pause":
            engine.pause(actor, ip)
            return {"ok": True, "cmd": cmd, "paused": True}
        if cmd == "resume":
            engine.resume(actor, ip)
            return {"ok": True, "cmd": cmd, "paused": False}
        if cmd == "veto":
            if not draft_id:
                return {"ok": False, "error": "缺少 draft_id"}
            engine.veto(draft_id, actor, ip)
            return {"ok": True, "cmd": cmd, "draft_id": draft_id}
        body = payload or {}
        if draft_id and not body.get("draft_id"):
            body = {**body, "draft_id": draft_id}
        if cmd == "confirm_and_submit":
            return _confirm_command(engine, "submit", body, actor)
        if cmd == "confirm_and_cancel":
            return _confirm_command(engine, "cancel", body, actor)
        if cmd == "confirm_and_amend":
            return _confirm_command(engine, "amend", body, actor)
        return {
            "ok": False,
            "error": (
                "未知命令："
                f"{cmd}（只允许 status/positions/orders/executions/pnl/drafts/pending_drafts/"
                "news/watchlist/hist/pause/resume/veto/"
                "confirm_and_submit/confirm_and_cancel/confirm_and_amend）"
            ),
        }

    @app.api_route("/assistant/v1/command", methods=["GET", "POST"])
    async def assistant_command(request: Request):
        denied = await _assistant_auth(request)
        if denied:
            return denied
        payload: dict = {}
        if request.method == "POST" and getattr(request.state, "body", b""):
            try:
                parsed = json.loads(request.state.body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
            if not isinstance(parsed, dict):
                return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
            payload = parsed
        for key, value in request.query_params.items():
            payload.setdefault(key, value)
        cmd = str(payload.get("cmd") or "")
        draft_id = str(payload.get("draft_id") or "")
        result = _run_command(cmd, draft_id, "assistant", ip_of(request), payload)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.get("/assistant/v1/pending-drafts")
    async def assistant_pending_drafts(request: Request):
        """炒股小助拉取待确认草稿。鉴权与命令接口相同。webhook 失败时用这个兜底。"""
        denied = await _assistant_auth(request)
        if denied:
            return denied
        return {"ok": True, "drafts": _pending_public(engine)}

    @app.get("/assistant/v1/{cmd}")
    async def assistant_alias(cmd: str, request: Request, draft_id: str = ""):
        denied = await _assistant_auth(request)
        if denied:
            return denied
        payload = {key: request.query_params.get(key) or "" for key in request.query_params.keys()}
        if draft_id and not payload.get("draft_id"):
            payload["draft_id"] = draft_id
        result = _run_command(
            cmd,
            str(payload.get("draft_id") or draft_id or ""),
            "assistant",
            ip_of(request),
            payload,
        )
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)
