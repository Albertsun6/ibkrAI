"""AI 副驾路由模块：状态检查、Gemini Live 实时语音流、确定性本地/云端智能路由与受控动作网关。"""

from __future__ import annotations

import json
from typing import Any, Callable, Iterator

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, StreamingResponse

from ibkr_engine.ai_router import (
    AUTO_LOCAL_ALLOWED_TOOLS,
    pick_cloud_provider,
    route_ai_provider,
)
from ibkr_engine.order_preview import csrf_headers_error, panel_csrf_token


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
    def api_ai_status():
        """检查本机 Codex CLI、Gemini Live、本地模型就绪状态与智能路由能力。纯只读。"""
        from ibkr_engine.codex_ai import codex_status
        from ibkr_engine.gemini_live import gemini_live_configured
        from ibkr_engine.local_llm import local_llm_status

        st = codex_status()
        st["gemini_live_ready"] = gemini_live_configured()
        st["local_llm"] = local_llm_status()
        st["auto_routing"] = {
            "supported": True,
            "local_allowed_tools": sorted(AUTO_LOCAL_ALLOWED_TOOLS),
        }
        return st

    @app.websocket("/api/ai/live-ws")
    async def api_ai_live_ws(websocket: WebSocket):
        """Google Gemini Multimodal Live 全双工实时双向语音流 + 受控工具桥接。"""
        from ibkr_engine.gemini_live import run_gemini_live_ws

        await run_gemini_live_ws(
            websocket,
            engine=engine,
            news_service=news,
            ai_broker=ai_broker,
        )

    @app.post("/api/ai/stream")
    async def api_ai_stream(request: Request):
        """流式调用 Auto 智能路由 / 本地模型 / Gemini / ChatGPT Codex CLI。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = csrf_headers_error(request, expected_token=panel_csrf_token(engine), require_json=True)
        if sec is not None:
            return sec

        raw = await request.body()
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
            provider = "codex"

        if not _is_valid_explicit_provider(provider):
            return JSONResponse(
                {"ok": False, "error": f"不支持的 AI 引擎 provider: {provider}"},
                status_code=400,
            )

        from ibkr_engine.codex_ai import codex_status, stream_codex_ask
        from ibkr_engine.gemini_live import _sse_json, gemini_live_configured, stream_gemini_ask
        from ibkr_engine.local_llm import local_llm_status, stream_local_llm_ask

        prompt = str(body.get("prompt") or "")
        thread_id = str(body.get("thread_id") or "")
        context = body.get("context") if isinstance(body.get("context"), dict) else {}
        panel_url = f"http://{engine.cfg.panel_host}:{engine.cfg.panel_port}"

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
                return stream_gemini_ask(
                    prompt,
                    model_id=chosen_prov,
                    thread_id=tid,
                    context=context,
                    engine=engine,
                    news_service=news,
                    action_broker=ai_broker,
                )
            return stream_codex_ask(
                prompt,
                thread_id=tid,
                context=context,
                panel_url=panel_url,
                action_broker=ai_broker,
            )

        if provider == "auto":
            auto_threads_raw = body.get("auto_threads")
            auto_threads = (
                {str(k): str(v or "") for k, v in auto_threads_raw.items()}
                if isinstance(auto_threads_raw, dict)
                else {}
            )
            auto_pinned_cloud = bool(body.get("auto_pinned_cloud"))
            preferred_cloud = str(body.get("preferred_cloud") or "gemini-3-flash-preview").strip().lower()

            loc_st = local_llm_status()
            gem_ready = gemini_live_configured()
            cdx_st = codex_status()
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
            resolved_tid = str(auto_threads.get(target) or "")
            allowed = route.get("allowed_tools")

            def _auto_stream() -> Iterator[str]:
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
                        if ev_type in {"message", "delta", "tool", "tool_done", "tool_call", "ui_action", "confirm_card"}:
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
            stream_iter = _stream_for("local", provider, thread_id, None)
        elif provider.startswith("gemini"):
            stream_iter = _stream_for("gemini", provider, thread_id, None)
        else:
            stream_iter = _stream_for("codex", "codex", thread_id, None)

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
        res = ai_broker.dispatch(engine, run_id, tool, args)
        return JSONResponse(res, status_code=200 if res.get("ok", True) else 400)

    @app.post("/api/ai/confirm-proposal")
    async def api_ai_confirm_proposal(request: Request):
        """前端用户人工点击「确认执行」一次性破坏性动作提案（删整份操作报告 / 清空自选）。"""
        denied = deny_panel_api(request)
        if denied is not None:
            return denied
        sec = csrf_headers_error(request, expected_token=panel_csrf_token(engine), require_json=True)
        if sec is not None:
            return sec
        try:
            body = await request.json()
        except Exception:
            body = {}
        pid = str((body or {}).get("proposal_id") or "").strip()
        res = ai_broker.confirm_proposal(engine, pid)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)
