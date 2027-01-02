"""AI 副驾路由模块：WS 握手鉴权与一次性票据、Gemini 4 原生多模态真流式、会话审计与受控动作网关。"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import secrets
from typing import Any, Callable, Iterator
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ibkr_engine.ai_router import (
    AUTO_LOCAL_ALLOWED_TOOLS,
    pick_cloud_provider,
    route_ai_provider,
)
from ibkr_engine.ai_tier0 import can_handle_tier0_match, match_tier0_command, stream_tier0_reply
from ibkr_engine.ai_tools_core import CORE_DIRECT_READONLY_TOOLS, exec_ai_tool, record_tool_audit
from ibkr_engine.company_names import cached_company_names
from ibkr_engine.constants import PANEL_AUTH_TAILSCALE
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.auth import check_panel_connection_gate
from ibkr_engine.web.http_helpers import guard_panel_write

MAX_STREAM_BODY_BYTES = 20 * 1024 * 1024
MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_IMAGES_PER_TURN = 2

_AUDIO_MIME_ALIASES = {
    "audio/webm": "audio/webm",
    "audio/ogg": "audio/ogg",
    "audio/mp4": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/x-m4a": "audio/mp4",
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/mpeg": "audio/mpeg",
    "audio/mp3": "audio/mpeg",
}

_IMAGE_MIME_ALIASES = {
    "image/png": "image/png",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/webp": "image/webp",
}


def _is_valid_explicit_provider(provider: str) -> bool:
    if provider in {"auto", "codex", "local-llm"}:
        return True
    if provider.startswith("local:"):
        return bool(provider.split(":", 1)[1].strip())
    if provider.startswith("gemini"):
        return True
    return False


def _parse_sse_event(chunk: str) -> dict[str, Any] | None:
    s = (chunk or "").strip()
    if not s.startswith("data:"):
        return None
    try:
        obj = json.loads(s[5:].strip())
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _matches_audio_magic(mime: str, raw: bytes) -> bool:
    if mime == "audio/webm":
        return raw.startswith(b"\x1a\x45\xdf\xa3")
    if mime == "audio/ogg":
        return raw.startswith(b"OggS")
    if mime == "audio/mp4":
        return len(raw) >= 8 and raw[4:8] == b"ftyp"
    if mime == "audio/wav":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    if mime == "audio/mpeg":
        return raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0)
    return False


def _matches_image_magic(mime: str, raw: bytes) -> bool:
    if mime == "image/png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/jpeg":
        return raw.startswith(b"\xff\xd8\xff")
    if mime == "image/webp":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def _decode_media_item(
    item: Any,
    *,
    aliases: dict[str, str],
    max_bytes: int,
    magic_fn: Callable[[str, bytes], bool],
    label: str,
) -> tuple[dict[str, Any] | None, str | None]:
    if not isinstance(item, dict):
        return None, f"{label}载荷格式无效"
    raw_mime = str(item.get("mime_type") or item.get("mimeType") or "").split(";", 1)[0].strip().lower()
    norm_mime = aliases.get(raw_mime)
    if not norm_mime:
        return None, f"不支持的{label}类型：{raw_mime or '空'}"
    raw_b64 = str(item.get("data") or "").strip()
    if not raw_b64:
        return None, f"{label}内容不能为空"
    if "," in raw_b64[:64] and raw_b64.lower().startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1].strip()
    if len(raw_b64) > (max_bytes * 4 // 3) + 128:
        return None, f"{label}体积超过限制（上限 {max_bytes // (1024 * 1024)}MB）"
    try:
        decoded = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError):
        return None, f"{label} Base64 编码无效"
    if not decoded or len(decoded) > max_bytes:
        return None, f"{label}字节数超出限制（上限 {max_bytes // (1024 * 1024)}MB）"
    if not magic_fn(norm_mime, decoded):
        return None, f"{label}文件头魔数与声明 MIME ({norm_mime}) 不匹配"
    return {
        "mime_type": norm_mime,
        "data": base64.b64encode(decoded).decode("ascii"),
        "bytes": len(decoded),
    }, None


def _parse_and_validate_media(
    body: dict[str, Any],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str | None]:
    audio_out: dict[str, Any] | None = None
    images_out: list[dict[str, Any]] = []

    raw_audio = body.get("audio")
    if raw_audio is not None:
        audio_out, err = _decode_media_item(
            raw_audio,
            aliases=_AUDIO_MIME_ALIASES,
            max_bytes=MAX_AUDIO_BYTES,
            magic_fn=_matches_audio_magic,
            label="音频",
        )
        if err:
            return None, [], err

    raw_images = body.get("images")
    if raw_images is not None:
        if not isinstance(raw_images, list):
            return None, [], "images 必须为数组"
        if len(raw_images) > MAX_IMAGES_PER_TURN:
            return None, [], f"单轮最多附带 {MAX_IMAGES_PER_TURN} 张截图"
        for img_item in raw_images:
            parsed_img, err = _decode_media_item(
                img_item,
                aliases=_IMAGE_MIME_ALIASES,
                max_bytes=MAX_IMAGE_BYTES,
                magic_fn=_matches_image_magic,
                label="图片",
            )
            if err:
                return None, [], err
            if parsed_img is not None:
                images_out.append(parsed_img)

    return audio_out, images_out, None


def _valid_ws_origin(engine: Any, websocket: WebSocket) -> tuple[bool, str, str]:
    sec_site = str(websocket.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_site and sec_site not in {"same-origin", "none"}:
        return False, "", ""
    origin_raw = str(websocket.headers.get("origin") or "").strip()
    host = str(websocket.headers.get("host") or getattr(websocket.url, "netloc", "") or "").strip().lower()
    ws_scheme = str(getattr(websocket.url, "scheme", "ws") or "ws").strip().lower()
    xfp = str(websocket.headers.get("x-forwarded-proto") or "").strip().lower()
    if origin_raw:
        parsed = urlsplit(origin_raw)
        o_scheme = str(parsed.scheme or "").strip().lower()
        o_host = str(parsed.netloc or "").strip().lower()
        if not o_host or (host and o_host != host):
            return False, "", ""
        if ws_scheme == "wss":
            if o_scheme != "https":
                return False, "", ""
        else:
            allow_https_proxy = xfp == "https" or engine.cfg.panel_auth == PANEL_AUTH_TAILSCALE
            if o_scheme != "http" and not (allow_https_proxy and o_scheme == "https"):
                return False, "", ""
    return True, origin_raw.lower(), host


def register_ai_routes(
    app: FastAPI,
    engine: Any,
    *,
    news: Any,
    ai_broker: Any,
    client_host_fn: Callable[[Request], str],
    deny_panel_api: Callable[[Request], Any],
) -> None:
    @app.get("/api/ai/status")
    def api_ai_status() -> dict[str, Any]:
        """检查本机 Gemini 4、Codex CLI、本地模型就绪状态与路由能力。纯只读。"""
        from ibkr_engine.ai_prompt_catalog import get_ai_prompt_catalog_payload
        from ibkr_engine.codex_ai import codex_status
        from ibkr_engine.gemini_live import gemini_live_configured
        from ibkr_engine.gemini_live_interactions import live_protocol_mode
        from ibkr_engine.local_llm import local_llm_status
        from ibkr_engine.local_stt import local_stt_status
        from ibkr_engine.voice_local_intent import local_intent_status

        st = codex_status()
        gem_ok = gemini_live_configured()
        live_proto = live_protocol_mode()
        st["gemini_live_ready"] = gem_ok
        st["gemini_ready"] = gem_ok
        st["gemini_live_protocol"] = live_proto
        st["gemini_live_preconnect"] = bool(gem_ok and live_proto == "interactions")
        st["default_provider"] = "auto"
        st["csrf_token"] = panel_csrf_token(engine)
        st["local_llm"] = local_llm_status()
        st["local_stt"] = local_stt_status()
        st["local_intent"] = local_intent_status()
        st["auto_routing"] = {
            "supported": True,
            "local_allowed_tools": sorted(AUTO_LOCAL_ALLOWED_TOOLS),
        }
        st["tier0"] = {"supported": True}
        st["prompt_catalog"] = get_ai_prompt_catalog_payload()
        return st

    @app.get("/api/ai/sessions")
    def api_ai_sessions(request: Request, limit: int = 20):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {"ok": True, "sessions": engine.store.list_ai_sessions(limit=limit)}

    @app.get("/api/ai/sessions/{session_id}")
    def api_ai_session_detail(request: Request, session_id: str, limit: int = 40):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        msgs = engine.store.get_ai_session_messages(session_id, limit=limit)
        return {"ok": True, "session_id": session_id, "messages": msgs}

    @app.get("/api/ai/audit")
    def api_ai_audit(request: Request, limit: int = 50):
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        return {
            "ok": True,
            "items": engine.store.list_ai_tool_audit(limit=limit),
            "summary": engine.store.summarize_ai_tool_audit(limit=limit),
        }

    @app.post("/api/ai/live-ticket")
    async def api_ai_live_ticket(request: Request):
        """为 Gemini Live WebSocket 签发绑定面板身份与 Origin 的一次性 60s 票据。"""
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

        ok_gate, actor = check_panel_connection_gate(engine.cfg, request)
        if not ok_gate:
            return JSONResponse({"ok": False, "error": actor}, status_code=403)

        origin = str(request.headers.get("origin") or "").strip().lower()
        host = str(request.headers.get("host") or request.url.netloc or "").strip().lower()
        ticket = ai_broker.issue_live_ticket(actor=actor, origin=origin, host=host, ttl_sec=60.0)
        return {"ok": True, "ticket": ticket, "expires_in_sec": 60}

    @app.websocket("/api/ai/live-ws")
    async def api_ai_live_ws(websocket: WebSocket):
        """Google Gemini Multimodal Live 全双工实时双向语音流 + 握手前强鉴权 + 受控工具桥接。"""
        ok_gate, actor = check_panel_connection_gate(engine.cfg, websocket)
        if not ok_gate:
            await websocket.close(code=4403)
            return

        origin_ok, origin, host = _valid_ws_origin(engine, websocket)
        if not origin_ok:
            await websocket.close(code=4403)
            return

        audio_param = str(websocket.query_params.get("audio") or "").strip().lower()
        if audio_param not in {"", "json", "bin"}:
            await websocket.close(code=4400)
            return
        binary_audio = audio_param == "bin"

        mode_param = str(websocket.query_params.get("mode") or "").strip().lower()
        if mode_param not in {"", "active", "standby"}:
            await websocket.close(code=4400)
            return
        initial_mode = mode_param or "active"
        from ibkr_engine.gemini_live_interactions import live_protocol_mode

        if initial_mode == "standby" and live_protocol_mode() != "interactions":
            await websocket.close(code=4400)
            return

        ticket = str(websocket.query_params.get("ticket") or "").strip()
        if not ai_broker.consume_live_ticket(ticket, actor=actor, origin=origin, host=host):
            await websocket.close(code=4403)
            return

        from ibkr_engine.gemini_live import run_gemini_live_ws

        await run_gemini_live_ws(
            websocket,
            engine=engine,
            news_service=news,
            ai_broker=ai_broker,
            binary_audio=binary_audio,
            actor=actor,
            initial_mode=initial_mode,
        )

    @app.websocket("/api/ai/transcribe-ws")
    async def api_ai_transcribe_ws(websocket: WebSocket):
        """流式专有词转写（Gemini 3.5 Transcribe Live）与本地 <5ms 确定性快车道（ADR-0030）。"""
        ok_gate, actor = check_panel_connection_gate(engine.cfg, websocket)
        if not ok_gate:
            await websocket.close(code=4403)
            return

        origin_ok, origin, host = _valid_ws_origin(engine, websocket)
        if not origin_ok:
            await websocket.close(code=4403)
            return

        ticket = str(websocket.query_params.get("ticket") or "").strip()
        if not ai_broker.consume_live_ticket(ticket, actor=actor, origin=origin, host=host):
            await websocket.close(code=4403)
            return

        from ibkr_engine.voice_live_stt import run_voice_transcribe_ws

        await run_voice_transcribe_ws(
            websocket,
            engine=engine,
            news_service=news,
            ai_broker=ai_broker,
            actor=actor,
        )

    @app.post("/api/ai/stream")
    async def api_ai_stream(request: Request):
        """流式调用 Gemini 4 原生多模态 / Auto 路由 / Codex CLI / 本地模型。"""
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

        cl_raw = str(request.headers.get("content-length") or "").strip()
        if cl_raw:
            try:
                if int(cl_raw) > MAX_STREAM_BODY_BYTES:
                    return JSONResponse({"ok": False, "error": "请求体超过 20MB 上限"}, status_code=413)
            except ValueError:
                return JSONResponse({"ok": False, "error": "无效的 Content-Length"}, status_code=400)

        raw = await request.body()
        if len(raw) > MAX_STREAM_BODY_BYTES:
            return JSONResponse({"ok": False, "error": "请求体超过 20MB 上限"}, status_code=413)

        if not raw:
            body: dict[str, Any] = {}
        else:
            try:
                parsed = json.loads(raw)
            except Exception:
                return JSONResponse({"ok": False, "error": "JSON 请求体无效"}, status_code=400)
            if not isinstance(parsed, dict):
                return JSONResponse({"ok": False, "error": "JSON 请求体无效"}, status_code=400)
            body = parsed

        if "provider" in body:
            raw_prov = str(body.get("provider") or "").strip().lower()
            if not raw_prov:
                return JSONResponse({"ok": False, "error": "provider 不能为空"}, status_code=400)
            provider = raw_prov
        else:
            provider = "gemini-4-hydrogen"

        if not _is_valid_explicit_provider(provider):
            return JSONResponse(
                {"ok": False, "error": f"不支持的 AI 引擎 provider: {provider}"},
                status_code=400,
            )

        audio_item, image_items, media_err = _parse_and_validate_media(body)
        if media_err:
            return JSONResponse({"ok": False, "error": media_err}, status_code=400)

        has_media = bool(audio_item or image_items)
        if has_media and (provider == "codex" or provider == "local-llm" or provider.startswith("local:")):
            return JSONResponse(
                {"ok": False, "error": "仅 Gemini 4 引擎支持原生音频与截图多模态输入"},
                status_code=400,
            )

        from ibkr_engine.codex_ai import codex_status, stream_codex_ask
        from ibkr_engine.gemini_live import _sse_json, gemini_live_configured, stream_gemini_ask
        from ibkr_engine.local_llm import local_llm_status, stream_local_llm_ask

        prompt = str(body.get("prompt") or "")
        session_id = str(body.get("session_id") or body.get("thread_id") or "")
        context = body.get("context") if isinstance(body.get("context"), dict) else {}
        read_only = body.get("read_only") is True
        panel_url = f"http://{engine.cfg.panel_host}:{engine.cfg.panel_port}"

        if not has_media and body.get("tier0") is not False and provider in {"gemini-4-hydrogen", "auto"}:
            names_tbl = cached_company_names(getattr(getattr(engine, "cfg", None), "company_names_path", None))
            t0_match = match_tier0_command(prompt, context=context, company_names=names_tbl)
            if t0_match is not None and can_handle_tier0_match(engine, t0_match):
                auto_threads_raw = body.get("auto_threads")
                auto_threads_map = auto_threads_raw if isinstance(auto_threads_raw, dict) else {}
                auto_pinned_cloud = bool(body.get("auto_pinned_cloud"))
                if provider == "auto":
                    t0_sid = str(session_id or auto_threads_map.get("gemini") or "").strip()
                    record_tool_audit(
                        engine,
                        run_id="rt_" + secrets.token_hex(6),
                        session_id=t0_sid,
                        provider="tier0",
                        tool_name="auto_route",
                        ok=True,
                        args={
                            "mode": "auto",
                            "target": "tier0",
                            "reason": "tier0_fastpath",
                            "pinned_cloud": auto_pinned_cloud,
                            "fallback": False,
                        },
                        result={"provider": "tier0", "target": "tier0"},
                    )
                else:
                    t0_sid = str(session_id or "").strip()
                return StreamingResponse(
                    stream_tier0_reply(
                        t0_match,
                        prompt=prompt,
                        engine=engine,
                        news_service=news,
                        session_id=t0_sid,
                        auto_pinned_cloud=auto_pinned_cloud if provider == "auto" else False,
                    ),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                )
            from ibkr_engine import ai_ui_catalog
            from ibkr_engine.voice_intent_router import match_text_tier0_5_ui_control

            t05_hit = match_text_tier0_5_ui_control(prompt, context=context)
            if t05_hit is not None:
                u5_aid, u5_params, u5_label = t05_hit
                u5_res, u5_ev = ai_ui_catalog.validate_and_authorize_ui_control(
                    engine, u5_aid, u5_params, context=context, channel="text_tier0_5", seq=1
                )
                if u5_res.get("ok") and isinstance(u5_ev, dict):
                    t05_sid = str(session_id or "gm_" + secrets.token_hex(10)).strip()
                    record_tool_audit(
                        engine, run_id="rt_" + secrets.token_hex(6), session_id=t05_sid,
                        provider="tier0_5_registry", tool_name="ui_control", ok=True,
                        args={"action_id": u5_aid, "params": u5_params, "reason": "tier0_5_registry"},
                        result={"provider": "tier0_5_registry", "action_id": u5_aid},
                    )
                    def _gen_t05() -> Iterator[str]:
                        yield _sse_json({"type": "thread", "thread_id": t05_sid, "session_id": t05_sid})
                        yield _sse_json({"type": "route", "provider": "tier0_5_registry", "target": "tier0.5", "reason": "tier0_5_registry"})
                        yield _sse_json(u5_ev)
                        yield _sse_json({"type": "delta", "text": f"已为您{u5_label}。"})
                        yield _sse_json({"type": "done", "provider": "tier0_5_registry", "elapsed_ms": 1})
                    return StreamingResponse(_gen_t05(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

        def _stream_for(
            target_kind: str,
            chosen_prov: str,
            tid: str,
            allowed_tools: Any = None,
        ) -> Iterator[str]:
            if target_kind == "local":
                mid = chosen_prov.split(":", 1)[1] if chosen_prov.startswith("local:") else ""
                return stream_local_llm_ask(
                    prompt,
                    model_id=mid,
                    thread_id=tid,
                    context=context,
                    engine=engine,
                    news_service=news,
                    action_broker=ai_broker,
                    allowed_tools=allowed_tools,
                )
            if target_kind == "gemini":
                gem_kw: dict[str, Any] = {
                    "model_id": chosen_prov,
                    "thread_id": tid,
                    "context": context,
                    "engine": engine,
                    "news_service": news,
                    "action_broker": ai_broker,
                }
                if audio_item is not None:
                    gem_kw["audio"] = audio_item
                if image_items:
                    gem_kw["images"] = image_items
                if read_only:
                    gem_kw["read_only"] = True
                return stream_gemini_ask(prompt, **gem_kw)
            return stream_codex_ask(
                prompt,
                thread_id=tid,
                session_id=session_id or tid,
                context=context,
                panel_url=panel_url,
                action_broker=ai_broker,
                engine=engine,
            )

        if provider == "auto":
            auto_threads_raw = body.get("auto_threads")
            auto_threads = (
                {str(k): str(v or "") for k, v in auto_threads_raw.items()}
                if isinstance(auto_threads_raw, dict)
                else {}
            )
            auto_pinned_cloud = bool(body.get("auto_pinned_cloud"))
            preferred_cloud = str(body.get("preferred_cloud") or "gemini-4-hydrogen").strip().lower()

            gem_ready = gemini_live_configured()
            if has_media:
                cdx_ready = False
                fb_prov, fb_target = pick_cloud_provider(
                    gemini_ready=gem_ready,
                    codex_ready=False,
                    preferred_cloud=preferred_cloud if preferred_cloud.startswith("gemini") else "gemini-4-hydrogen",
                )
                if not fb_prov or not fb_target:
                    return JSONResponse({"ok": False, "error": "原生多模态输入需要配置可用 Gemini API Key"}, status_code=503)
                route = {
                    "ok": True,
                    "target": fb_target,
                    "provider": fb_prov,
                    "reason": "multimodal_cloud",
                    "pinned_cloud": True,
                    "allowed_tools": None,
                }
            else:
                loc_st, cdx_st = await asyncio.gather(
                    asyncio.to_thread(local_llm_status),
                    asyncio.to_thread(codex_status),
                )
                cdx_ready = bool(cdx_st.get("codex_found") and cdx_st.get("auth_present"))
                route = route_ai_provider(
                    prompt,
                    context=context,
                    local_status=loc_st,
                    gemini_ready=gem_ready,
                    codex_ready=cdx_ready,
                    pinned_cloud=auto_pinned_cloud,
                    preferred_cloud=preferred_cloud,
                )
                if not route.get("ok"):
                    err_text = str(route.get("error") or "无可用 AI 引擎")
                    status_code = 400 if err_text == "指令不能为空" else 503
                    return JSONResponse({"ok": False, "error": err_text}, status_code=status_code)

            target = str(route["target"])
            chosen_prov = str(route["provider"])
            resolved_tid = str(auto_threads.get(target) or session_id or "")
            allowed = route.get("allowed_tools")

            def _audit_auto_route(
                chosen_provider: str,
                chosen_target: str,
                reason: str,
                *,
                pinned: bool,
                fallback: bool = False,
                from_target: str = "",
                tid: str = "",
            ) -> None:
                args_meta: dict[str, Any] = {
                    "mode": "auto",
                    "target": chosen_target,
                    "reason": reason,
                    "pinned_cloud": pinned,
                    "fallback": fallback,
                }
                if from_target:
                    args_meta["from_target"] = from_target
                record_tool_audit(
                    engine,
                    run_id="rt_" + secrets.token_hex(6),
                    session_id=tid,
                    provider=chosen_provider,
                    tool_name="auto_route",
                    ok=True,
                    args=args_meta,
                    result={"provider": chosen_provider, "target": chosen_target},
                )

            def _auto_stream() -> Iterator[str]:
                _audit_auto_route(
                    chosen_prov,
                    target,
                    str(route.get("reason") or ""),
                    pinned=bool(route.get("pinned_cloud")),
                    tid=resolved_tid,
                )
                yield _sse_json(
                    {
                        "type": "route",
                        "provider": chosen_prov,
                        "target": target,
                        "reason": route["reason"],
                        "pinned_cloud": bool(route.get("pinned_cloud")),
                    }
                )
                emitted_content_or_tool = False
                prim_iter = _stream_for(target, chosen_prov, resolved_tid, allowed)
                try:
                    for chunk in prim_iter:
                        ev = _parse_sse_event(chunk)
                        ev_type = str(ev.get("type") or "") if ev else ""
                        if ev_type in {"message", "delta", "tool", "tool_start", "tool_done", "tool_call", "ui_action", "confirm_card"}:
                            emitted_content_or_tool = True
                        if target == "local" and not emitted_content_or_tool and ev_type == "error":
                            fb_prov, fb_target = pick_cloud_provider(
                                gemini_ready=gem_ready,
                                codex_ready=cdx_ready,
                                preferred_cloud=preferred_cloud,
                            )
                            if fb_prov and fb_target:
                                close_fn = getattr(prim_iter, "close", None)
                                if callable(close_fn):
                                    close_fn()
                                yield _sse_json(
                                    {
                                        "type": "route",
                                        "provider": fb_prov,
                                        "target": fb_target,
                                        "reason": "local_error_fallback_cloud",
                                        "pinned_cloud": True,
                                    }
                                )
                                fb_tid = str(auto_threads.get(fb_target) or "")
                                _audit_auto_route(
                                    fb_prov,
                                    fb_target,
                                    "local_error_fallback_cloud",
                                    pinned=True,
                                    fallback=True,
                                    from_target="local",
                                    tid=fb_tid,
                                )
                                yield from _stream_for(fb_target, fb_prov, fb_tid, None)
                                return
                        yield chunk
                except Exception as exc:
                    if target == "local" and not emitted_content_or_tool:
                        fb_prov, fb_target = pick_cloud_provider(
                            gemini_ready=gem_ready,
                            codex_ready=cdx_ready,
                            preferred_cloud=preferred_cloud,
                        )
                        if fb_prov and fb_target:
                            close_fn = getattr(prim_iter, "close", None)
                            if callable(close_fn):
                                close_fn()
                            yield _sse_json(
                                {
                                    "type": "route",
                                    "provider": fb_prov,
                                    "target": fb_target,
                                    "reason": "local_error_fallback_cloud",
                                    "pinned_cloud": True,
                                }
                            )
                            fb_tid = str(auto_threads.get(fb_target) or "")
                            _audit_auto_route(
                                fb_prov,
                                fb_target,
                                "local_error_fallback_cloud",
                                pinned=True,
                                fallback=True,
                                from_target="local",
                                tid=fb_tid,
                            )
                            yield from _stream_for(fb_target, fb_prov, fb_tid, None)
                            return
                    yield _sse_json({"type": "error", "error": f"AI 流式调用异常：{str(exc)[:160]}"})
                    yield _sse_json({"type": "done"})
                finally:
                    close_fn = getattr(prim_iter, "close", None)
                    if callable(close_fn):
                        close_fn()

            stream_iter = _auto_stream()
        elif provider == "local-llm" or provider.startswith("local:"):
            stream_iter = _stream_for("local", provider, session_id, None)
        elif provider.startswith("gemini"):
            stream_iter = _stream_for("gemini", provider, session_id, None)
        else:
            stream_iter = _stream_for("codex", "codex", session_id, None)

        return StreamingResponse(
            stream_iter,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/ai/act")
    async def api_ai_act(request: Request):
        """本机 MCP 专用受控动作网关（强制校验本机回环 + 短期 run_id 令牌，物理封死真实发单）。"""
        if client_host_fn(request) not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            return JSONResponse({"ok": False, "error": "仅允许本机 MCP 回环调用"}, status_code=403)
        run_id = str(request.headers.get("X-AI-Run-Id") or "").strip()
        run_token = str(request.headers.get("X-AI-Run-Token") or "").strip()
        if not ai_broker.verify_run(run_id, run_token):
            return JSONResponse({"ok": False, "error": "AI 运行凭证无效、已过期或已撤销"}, status_code=403)
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "无效 JSON"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "无效请求体"}, status_code=400)
        tool = str(body.get("tool") or "").strip()
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        if tool in CORE_DIRECT_READONLY_TOOLS:
            def _run_readonly() -> tuple[int, Any]:
                if not ai_broker.verify_run(run_id, run_token):
                    return 403, {"ok": False, "error": "AI 运行凭证无效、已过期或已撤销"}
                meta = ai_broker.get_run_meta(run_id) if callable(getattr(ai_broker, "get_run_meta", None)) else {}
                out = exec_ai_tool(
                    engine,
                    news,
                    None,
                    run_id,
                    tool,
                    args,
                    session_id=str(meta.get("session_id") or ""),
                    provider=str(meta.get("provider") or "codex"),
                    allowed_tools=CORE_DIRECT_READONLY_TOOLS,
                )
                return (200 if out.get("ok", True) else 400), out

            status_code, res = await asyncio.to_thread(_run_readonly)
            return JSONResponse(res, status_code=status_code)

        def _dispatch_and_audit() -> tuple[int, Any]:
            if not ai_broker.verify_run(run_id, run_token):
                return 403, {"ok": False, "error": "AI 运行凭证无效、已过期或已撤销"}
            meta = ai_broker.get_run_meta(run_id) if callable(getattr(ai_broker, "get_run_meta", None)) else {}
            dispatched = ai_broker.dispatch(engine, run_id, tool, args)
            record_tool_audit(
                engine,
                run_id=run_id,
                session_id=str(meta.get("session_id") or ""),
                provider=str(meta.get("provider") or "codex"),
                tool_name=tool,
                ok=bool(dispatched.get("ok", True)) if isinstance(dispatched, dict) else True,
                args=args,
                result=dispatched,
            )
            return (200 if dispatched.get("ok", True) else 400), dispatched

        status_code, res = await asyncio.to_thread(_dispatch_and_audit)
        return JSONResponse(res, status_code=status_code)

    @app.post("/api/ai/confirm-proposal")
    async def api_ai_confirm_proposal(request: Request):
        """前端用户人工点击「确认执行」一次性破坏性动作提案（删整份操作报告 / 清空自选）。"""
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
        try:
            body = await request.json()
        except Exception:
            body = {}
        pid = str((body or {}).get("proposal_id") or "").strip()
        ok_gate, actor_val = check_panel_connection_gate(engine.cfg, request)
        actor = actor_val if ok_gate and actor_val else "panel"
        res = await asyncio.to_thread(ai_broker.confirm_proposal, engine, pid, actor=actor, ip=client_host_fn(request))
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @app.post("/api/ai/tts")
    async def api_ai_tts(request: Request):
        """AI 副驾自然女声朗读合成（面板鉴权 + CSRF 后才允许调用 Gemini Aoede / edge-tts 晓晓）。"""
        sec = guard_panel_write(
            request,
            engine,
            deny_panel_api,
            strict_csrf=True,
            require_json=True,
            csrf_err_key="error",
            allow_during_upgrade=True,
        )
        if sec is not None:
            return sec
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "fallback": "browser", "error": "无效 JSON"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "fallback": "browser", "error": "无效请求体"}, status_code=400)
        raw_text = str(body.get("text") or "").strip()
        if not raw_text:
            return JSONResponse({"ok": False, "fallback": "browser", "error": "无可朗读文本"}, status_code=400)
        prov = str(body.get("provider") or "").strip().lower()
        allow_cloud = prov != "local-fast"
        full_mode = bool(body.get("full"))
        from ibkr_engine.ai_tts import synthesize_female_tts

        res = await synthesize_female_tts(raw_text, allow_cloud=allow_cloud, full=full_mode)
        if not res.get("ok") or not res.get("audio"):
            return JSONResponse(
                {
                    "ok": False,
                    "fallback": str(res.get("fallback") or "browser"),
                    "error": str(res.get("error") or "神经语音合成暂不可用"),
                },
                status_code=200,
            )
        return Response(
            content=res["audio"],
            media_type=str(res.get("mime_type") or "audio/wav"),
            headers={
                "Cache-Control": "no-store",
                "X-TTS-Provider": str(res.get("provider") or ""),
                "X-TTS-Voice": str(res.get("voice") or ""),
            },
        )
