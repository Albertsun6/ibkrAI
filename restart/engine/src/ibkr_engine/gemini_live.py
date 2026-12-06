"""Google AI Studio · Gemini 4 原生多模态流式对话与全双工实时语音桥接器。

核心设计：
1. API Key 仅保存在服务端（环境变量 `IBKR_ENGINE_GEMINI_API_KEY` / `GEMINI_API_KEY` 或 macOS Keychain
   `ibkr-engine.gemini-api-key`），绝不下发前端浏览器。
2. REST 文本/音频/截图链路对接 `:streamGenerateContent?alt=sse` 真流式输出，按序完整保留 `thoughtSignature`；
   切模型或重启恢复历史时剥离签名仅保留近 6 轮纯文本摘要。
3. 实时语音优先探测 `gemini-4-live`（兼容回落 `gemini-3.8-live`），通过 `/api/ai/live-ws` 双向流式传输 PCM，
   支持随时开口打断及页面上下文同步。
4. 全引擎统一委托 `ai_tools_core.exec_ai_tool` 执行 20 项受控工具（12 读 + 8 受控操控），物理隔离真实发单入口。
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import urllib.request
from typing import Any

import httpx
import websockets

from ibkr_engine.ai_tools_core import (
    build_system_prompt,
    exec_ai_tool,
    format_context_banner,
)
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, TOOLS

log = logging.getLogger("ibkr_engine.gemini_live")

GEMINI_WS_BASE = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativanguage.v1beta.GenerativeService.BidiGenerateContent"
)
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"

_CACHED_LIVE_MODEL: str = ""

_THINKING_LEVEL_BY_MODEL: dict[str, str] = {
    "gemini-4-hydrogen": "LOW",
    "gemini-4-carbon": "MEDIUM",
    "gemini-4-neon": "HIGH",
    "gemini-4-argon": "LOW",
    "gemini-3.8-flash": "LOW",
    "gemini-3.5-flash-lite": "MINIMAL",
}

ALLOWED_GEMINI_MODELS: frozenset[str] = frozenset(
    {
        "gemini-4-hydrogen",
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-4-argon",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
    }
)


def get_gemini_api_key() -> str:
    for env_name in ("IBKR_ENGINE_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            return val
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(
                [
                    "security",
                    "find-generic-password",
                    "-s",
                    "ibkr-engine.gemini-api-key",
                    "-a",
                    "ibkr-engine",
                    "-w",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            ).strip()
            if out:
                return out
        except Exception:
            pass
    return ""


def gemini_live_configured() -> bool:
    return bool(get_gemini_api_key())


def _clean_json_schema_for_gemini(schema: Any) -> Any:
    """递归移除 Gemini v1beta FunctionDeclaration Schema 不支持的 `additionalProperties` 等字段。"""
    if isinstance(schema, dict):
        cleaned: dict[str, Any] = {}
        for k, v in schema.items():
            if k in {"additionalProperties", "$schema", "default"}:
                continue
            cleaned[k] = _clean_json_schema_for_gemini(v)
        return cleaned
    if isinstance(schema, list):
        return [_clean_json_schema_for_gemini(x) for x in schema]
    return schema


def build_gemini_function_declarations(*, for_live: bool = True) -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for t in TOOLS:
        raw_schema = copy.deepcopy(t.get("inputSchema") or {"type": "object", "properties": {}})
        clean_schema = _clean_json_schema_for_gemini(raw_schema)
        params: dict[str, Any] = {"type": "OBJECT", "properties": {}}
        props = clean_schema.get("properties") or {}
        if props:
            params["properties"] = props
        if clean_schema.get("required"):
            params["required"] = clean_schema["required"]
        entry: dict[str, Any] = {
            "name": t["name"],
            "description": t["description"],
            "parameters": params,
        }
        if for_live:
            entry["behavior"] = "NON_BLOCKING"
        decls.append(entry)
    return decls


def _resolve_external_proxy() -> str | None:
    """检查环境变量与 macOS 系统代理（优先 HTTP/HTTPS 代理，避免 SOCKS 缺包或守护进程漏环境变量）。"""
    sys_proxies = urllib.request.getproxies()
    return (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY")
        or os.environ.get("http_proxy")
        or sys_proxies.get("https")
        or sys_proxies.get("http")
        or None
    )


async def resolve_live_model(api_key: str) -> str:
    global _CACHED_LIVE_MODEL
    override = (os.environ.get("IBKR_ENGINE_GEMINI_LIVE_MODEL") or "").strip()
    if override:
        return override if override.startswith("models/") else f"models/{override}"
    if _CACHED_LIVE_MODEL:
        return _CACHED_LIVE_MODEL

    proxy_url = _resolve_external_proxy()
    ac_kwargs: dict[str, Any] = {"timeout": 8.0}
    if proxy_url:
        ac_kwargs["proxy"] = proxy_url

    try:
        async with httpx.AsyncClient(**ac_kwargs) as client:
            resp = await client.get(GEMINI_MODELS_URL, params={"key": api_key, "pageSize": 200})
            if resp.status_code == 200:
                models = (resp.json() or {}).get("models") or []
                bidi_candidates: list[str] = []
                for m in models:
                    methods = m.get("supportedGenerationMethods") or []
                    name = str(m.get("name") or "")
                    if "bidiGenerateContent" in methods and name:
                        bidi_candidates.append(name)
                # 优先选当前主流 Gemini 4 Live，兼容性回落 Gemini 3.8 Live
                for pref in ("gemini-4-live", "gemini-3.8-live", "3.8-live", "live"):
                    for cand in bidi_candidates:
                        if pref in cand and "translate" not in cand and "transcribe" not in cand:
                            _CACHED_LIVE_MODEL = cand
                            return cand
                if bidi_candidates:
                    _CACHED_LIVE_MODEL = bidi_candidates[0]
                    return bidi_candidates[0]
    except Exception as exc:
        log.warning("探测 Gemini Live 模型列表失败，使用默认模型：%s", exc)

    return "models/gemini-4-live"


def _start_broker_run(action_broker: Any, *, session_id: str = "", provider: str = "") -> tuple[str, str]:
    if action_broker is None:
        return ("", "")
    try:
        return action_broker.start_run(session_id=session_id, provider=provider)
    except TypeError:
        return action_broker.start_run()


def _exec_tool_inproc(
    engine: Any,
    news_service: Any,
    ai_broker: Any,
    run_id: str,
    name: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """保持 6 参数签名兼容现有单测桩，统一委托 ai_tools_core.exec_ai_tool 执行与审计。"""
    meta = {}
    if ai_broker is not None and callable(getattr(ai_broker, "get_run_meta", None)):
        meta = ai_broker.get_run_meta(run_id) or {}
    return exec_ai_tool(
        engine,
        news_service,
        ai_broker,
        run_id,
        name,
        args,
        session_id=str(meta.get("session_id") or ""),
        provider=str(meta.get("provider") or ""),
    )


def _persist_ai_turn(
    engine: Any,
    *,
    session_id: str,
    provider: str,
    user_text: str,
    assistant_text: str,
    attachments_meta: list[dict[str, Any]] | None = None,
    tools: list[dict[str, str]] | None = None,
) -> None:
    store = getattr(engine, "store", None)
    fn = getattr(store, "append_ai_message", None)
    if not callable(fn) or not session_id:
        return
    try:
        if user_text or attachments_meta:
            fn(
                session_id,
                "user",
                user_text,
                provider=provider,
                attachments_meta=attachments_meta or [],
            )
        if assistant_text or tools:
            fn(
                session_id,
                "assistant",
                assistant_text,
                provider=provider,
                tools=tools or [],
            )
    except Exception:
        pass


async def run_gemini_live_ws(
    websocket: Any,
    *,
    engine: Any,
    news_service: Any,
    ai_broker: Any,
    accepted: bool = False,
) -> None:
    if not accepted:
        await websocket.accept()
    api_key = get_gemini_api_key()
    if not api_key:
        await websocket.send_json(
            {
                "type": "error",
                "error": "尚未配置 Google AI Studio API Key（拿到 AIza... 密钥后发给助手写入后台即可立即启用实时通话）",
            }
        )
        await websocket.close()
        return

    live_session_id = "lv_" + secrets.token_hex(8)
    primary_model = await resolve_live_model(api_key)
    override_set = bool((os.environ.get("IBKR_ENGINE_GEMINI_LIVE_MODEL") or "").strip())
    candidate_models = [primary_model]
    if not override_set and primary_model != "models/gemini-3.8-live":
        candidate_models.append("models/gemini-3.8-live")

    run_id, _ = _start_broker_run(ai_broker, session_id=live_session_id, provider=primary_model)
    ws_url = f"{GEMINI_WS_BASE}?key={api_key}"
    sys_text = build_system_prompt("live")
    proxy_url = _resolve_external_proxy()
    connect_kwargs: dict[str, Any] = {"max_size": 8 * 1024 * 1024, "open_timeout": 12.0}
    if proxy_url:
        connect_kwargs["proxy"] = proxy_url

    def _setup_payload(model_name: str) -> dict[str, Any]:
        return {
            "setup": {
                "model": model_name,
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Aoede"}}},
                },
                "inputAudioTranscription": {},
                "outputAudioTranscription": {},
                "systemInstruction": {"parts": [{"text": sys_text}]},
                "tools": [{"functionDeclarations": build_gemini_function_declarations()}],
            }
        }

    try:
        active_gws = None
        active_model = primary_model
        last_exc: Exception | None = None
        for idx, cand_model in enumerate(candidate_models):
            try:
                gws = await websockets.connect(ws_url, **connect_kwargs)
                await gws.send(json.dumps(_setup_payload(cand_model), ensure_ascii=False))
                first_raw = await asyncio.wait_for(gws.recv(), timeout=10.0)
                first_txt = first_raw.decode("utf-8") if isinstance(first_raw, (bytes, bytearray)) else str(first_raw)
                first_ev = json.loads(first_txt)
                if "error" in first_ev:
                    await gws.close()
                    raise RuntimeError(str(first_ev["error"]))
                active_gws = gws
                active_model = cand_model
                if idx > 0:
                    global _CACHED_LIVE_MODEL
                    _CACHED_LIVE_MODEL = cand_model
                break
            except Exception as exc:
                last_exc = exc
                log.warning("Gemini Live 握手模型 %s 失败：%s", cand_model, exc)
                continue

        if active_gws is None:
            raise last_exc or RuntimeError("Gemini Live 连接失败")

        async with active_gws as gws:
            await websocket.send_json({"type": "ready", "model": active_model, "session_id": live_session_id})
            last_ctx_banner = ""
            turn_state = {"user": "", "bot": ""}

            async def _browser_to_gemini() -> None:
                nonlocal last_ctx_banner
                while True:
                    raw = await websocket.receive_text()
                    msg = json.loads(raw)
                    mtype = msg.get("type")
                    if mtype == "audio" and msg.get("data"):
                        await gws.send(
                            json.dumps(
                                {
                                    "realtimeInput": {
                                        "audio": {
                                            "mimeType": "audio/pcm;rate=16000",
                                            "data": msg["data"],
                                        }
                                    }
                                }
                            )
                        )
                    elif mtype == "text" and msg.get("text"):
                        await gws.send(
                            json.dumps(
                                {
                                    "realtimeInput": {
                                        "text": str(msg["text"]),
                                    }
                                },
                                ensure_ascii=False,
                            )
                        )
                    elif mtype == "context":
                        banner = format_context_banner(msg)
                        if banner and banner != last_ctx_banner:
                            last_ctx_banner = banner
                            await gws.send(
                                json.dumps(
                                    {
                                        "clientContent": {
                                            "turns": [{"role": "user", "parts": [{"text": banner.strip()}]}],
                                            "turnComplete": False,
                                        }
                                    },
                                    ensure_ascii=False,
                                )
                            )

            async def _gemini_to_browser() -> None:
                async for raw in gws:
                    text_msg = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                    ev = json.loads(text_msg)

                    sc = ev.get("serverContent")
                    if isinstance(sc, dict):
                        if sc.get("interrupted"):
                            await websocket.send_json({"type": "interrupted"})
                            if turn_state["user"] or turn_state["bot"]:
                                u_snap, b_snap = turn_state["user"], turn_state["bot"]
                                turn_state["user"], turn_state["bot"] = "", ""
                                await asyncio.to_thread(
                                    _persist_ai_turn,
                                    engine,
                                    session_id=live_session_id,
                                    provider=active_model,
                                    user_text=u_snap,
                                    assistant_text=b_snap,
                                )
                        in_tr = sc.get("inputTranscription")
                        if isinstance(in_tr, dict) and in_tr.get("text"):
                            turn_state["user"] += str(in_tr["text"])
                            await websocket.send_json({"type": "user_transcript", "text": in_tr["text"]})
                        out_tr = sc.get("outputTranscription")
                        if isinstance(out_tr, dict) and out_tr.get("text"):
                            turn_state["bot"] += str(out_tr["text"])
                            await websocket.send_json({"type": "bot_transcript", "text": out_tr["text"]})
                        mturn = sc.get("modelTurn")
                        if isinstance(mturn, dict):
                            for part in (mturn.get("parts") or []):
                                inl = part.get("inlineData")
                                if isinstance(inl, dict) and inl.get("data"):
                                    await websocket.send_json({"type": "audio", "data": inl["data"]})
                        if sc.get("turnComplete"):
                            await websocket.send_json({"type": "turn_complete"})
                            if turn_state["user"] or turn_state["bot"]:
                                u_snap, b_snap = turn_state["user"], turn_state["bot"]
                                turn_state["user"], turn_state["bot"] = "", ""
                                await asyncio.to_thread(
                                    _persist_ai_turn,
                                    engine,
                                    session_id=live_session_id,
                                    provider=active_model,
                                    user_text=u_snap,
                                    assistant_text=b_snap,
                                )

                    tc = ev.get("toolCall")
                    if isinstance(tc, dict) and tc.get("functionCalls"):
                        f_resps = []
                        for fc in tc["functionCalls"]:
                            fname = str(fc.get("name") or "")
                            fid = fc.get("id")
                            fargs = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                            await websocket.send_json({"type": "tool_call", "tool": fname})
                            res_obj = await asyncio.to_thread(
                                _exec_tool_inproc, engine, news_service, ai_broker, run_id, fname, fargs
                            )
                            for ui_ev in ai_broker.drain_events(run_id):
                                await websocket.send_json(ui_ev)
                            resp_entry: dict[str, Any] = {"name": fname, "response": {"result": res_obj}}
                            if fid is not None:
                                resp_entry["id"] = fid
                            f_resps.append(resp_entry)
                        await gws.send(json.dumps({"toolResponse": {"functionResponses": f_resps}}, ensure_ascii=False))

            done, pending = await asyncio.wait(
                [asyncio.create_task(_browser_to_gemini()), asyncio.create_task(_gemini_to_browser())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception()
                if exc and not isinstance(exc, Exception):
                    raise exc
    except Exception as exc:
        log.info("Gemini Live 会话结束或异常：%s", exc)
        try:
            await websocket.send_json({"type": "error", "error": f"实时语音连接中断：{str(exc)[:140]}"})
        except Exception:
            pass
    finally:
        ai_broker.finish_run(run_id)
        try:
            await websocket.close()
        except Exception:
            pass


_GEMINI_THREADS: dict[str, dict[str, Any]] = {}
_GEMINI_THREADS_LOCK = threading.Lock()
_GEMINI_THREAD_VERSIONS: dict[str, int] = {}


def get_gemini_thread_version(tid: str) -> int:
    with _GEMINI_THREADS_LOCK:
        return int(_GEMINI_THREAD_VERSIONS.get(tid, 0))


def invalidate_gemini_thread(tid: str) -> int:
    """递增会话版本号并剔除内存缓存，防止并发旧轮回填覆盖 Tier-0 落库历史。"""
    key = str(tid or "").strip()
    if not key:
        return 0
    with _GEMINI_THREADS_LOCK:
        nxt = int(_GEMINI_THREAD_VERSIONS.get(key, 0)) + 1
        _GEMINI_THREAD_VERSIONS[key] = nxt
        _GEMINI_THREADS.pop(key, None)
        return nxt


def _store_gemini_thread_if_fresh(tid: str, expected_ver: int, payload: dict[str, Any]) -> bool:
    with _GEMINI_THREADS_LOCK:
        if int(_GEMINI_THREAD_VERSIONS.get(tid, 0)) != expected_ver:
            return False
        if tid not in _GEMINI_THREADS and len(_GEMINI_THREADS) > 50:
            _GEMINI_THREADS.pop(next(iter(_GEMINI_THREADS)), None)
        _GEMINI_THREADS[tid] = payload
        return True


def _sse_json(payload: dict[str, Any]) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def _strip_thoughts_from_contents(contents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """跨模型切换或降级时剥离旧模型的 thought / thoughtSignature，避免上游 HTTP 400。"""
    cleaned: list[dict[str, Any]] = []
    for msg in contents:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user")
        parts_out: list[dict[str, Any]] = []
        for p in (msg.get("parts") or []):
            if not isinstance(p, dict):
                continue
            if p.get("thought"):
                continue
            p_copy = {k: v for k, v in p.items() if k not in {"thought", "thoughtSignature"}}
            if p_copy.get("text") == "" and len(p_copy) == 1:
                continue
            if p_copy:
                parts_out.append(p_copy)
        if parts_out:
            cleaned.append({"role": role, "parts": parts_out})
    return cleaned


def _compact_thread_for_ram(contents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """内存缓存中剥离多 MB 音频/图片 inlineData 载荷，防止进程内存膨胀。"""
    compacted: list[dict[str, Any]] = []
    for msg in contents[-24:]:
        if not isinstance(msg, dict):
            continue
        new_parts: list[dict[str, Any]] = []
        for p in (msg.get("parts") or []):
            if isinstance(p, dict) and "inlineData" in p:
                mime = str((p.get("inlineData") or {}).get("mimeType") or "")
                tag = "[已附原生音频]" if mime.startswith("audio/") else "[已附截图]"
                new_parts.append({"text": tag})
            else:
                new_parts.append(p)
        if new_parts:
            compacted.append({"role": msg.get("role", "user"), "parts": new_parts})
    return compacted


def _load_gemini_history(tid: str, model_id: str, engine: Any) -> list[dict[str, Any]]:
    with _GEMINI_THREADS_LOCK:
        cached = copy.deepcopy(_GEMINI_THREADS.get(tid))
    if cached and cached.get("model") == model_id and isinstance(cached.get("messages"), list):
        return list(cached["messages"][-20:])

    store = getattr(engine, "store", None)
    getter = getattr(store, "get_ai_session_messages", None)
    if callable(getter):
        try:
            rows = getter(tid, limit=12)
            out: list[dict[str, Any]] = []
            for r in rows:
                role = "model" if r.get("role") == "assistant" else "user"
                txt = str(r.get("content") or "").strip()
                if txt:
                    out.append({"role": role, "parts": [{"text": txt}]})
            if out:
                return out
        except Exception:
            pass

    if cached and isinstance(cached.get("messages"), list):
        return _strip_thoughts_from_contents(list(cached["messages"][-12:]))
    return []


def stream_gemini_ask(
    prompt: str,
    *,
    model_id: str = "gemini-4-hydrogen",
    thread_id: str = "",
    session_id: str = "",
    context: dict | None = None,
    audio: dict[str, Any] | None = None,
    images: list[dict[str, Any]] | None = None,
    engine: Any = None,
    news_service: Any = None,
    action_broker: Any = None,
):
    """使用 Google AI Studio Gemini 4 执行真流式多模态对话 + 进程内 20 项系统操控。"""
    from ibkr_engine.codex_ai import _TOOL_LABELS

    clean_prompt = (prompt or "").strip()
    has_media = bool(audio or images)
    if not clean_prompt and not has_media:
        yield _sse_json({"type": "error", "error": "指令不能为空"})
        return

    api_key = get_gemini_api_key()
    if not api_key:
        yield _sse_json({"type": "error", "error": "尚未配置 Gemini API Key，请切换回 Codex 或配置密钥"})
        return

    primary_mid = model_id if model_id in ALLOWED_GEMINI_MODELS else "gemini-4-hydrogen"
    fallback_chain = [primary_mid] + [
        m for m in ("gemini-4-hydrogen", "gemini-3.5-flash-lite") if m != primary_mid
    ]

    raw_tid = (session_id or thread_id or "").strip()
    tid = raw_tid if raw_tid and raw_tid.startswith(("gm_", "cdx_", "lc_", "ai_")) else "gm_" + secrets.token_hex(10)
    start_ver = get_gemini_thread_version(tid)

    yield _sse_json({"type": "thread", "thread_id": tid, "session_id": tid})
    yield _sse_json({"type": "status", "text": f"正在连接 {primary_mid}..."})

    turn_messages = _load_gemini_history(tid, primary_mid, engine)
    ctx_line = format_context_banner(context)
    prompt_body = clean_prompt or "请理解附带的语音或图片信息，并直接调用工具查数或执行。"
    user_parts: list[dict[str, Any]] = [{"text": f"{ctx_line}{prompt_body}"}]
    attachments_meta: list[dict[str, Any]] = []
    if isinstance(audio, dict) and audio.get("data") and audio.get("mime_type"):
        user_parts.append({"inlineData": {"mimeType": str(audio["mime_type"]), "data": str(audio["data"])}})
        attachments_meta.append(
            {"kind": "audio", "mime_type": str(audio["mime_type"]), "bytes": int(audio.get("bytes") or 0)}
        )
    for img in (images or []):
        if isinstance(img, dict) and img.get("data") and img.get("mime_type"):
            user_parts.append({"inlineData": {"mimeType": str(img["mime_type"]), "data": str(img["data"])}})
            attachments_meta.append(
                {"kind": "image", "mime_type": str(img["mime_type"]), "bytes": int(img.get("bytes") or 0)}
            )
    turn_messages.append({"role": "user", "parts": user_parts})

    sys_guide = build_system_prompt("text")
    run_id, _ = _start_broker_run(action_broker, session_id=tid, provider=primary_mid)
    decls = build_gemini_function_declarations(for_live=False)
    proxy_url = _resolve_external_proxy()
    client_kwargs: dict[str, Any] = {"timeout": 60.0}
    if proxy_url:
        client_kwargs["proxy"] = proxy_url

    active_mid = primary_mid
    emitted_any_output = False
    assistant_full_chunks: list[str] = []
    tools_used: list[dict[str, str]] = []
    completed_ok = False

    try:
        with httpx.Client(**client_kwargs) as client:
            for _step in range(6):
                step_parts: list[dict[str, Any]] = []
                fcalls: list[dict[str, Any]] = []
                cand_list = [active_mid] if emitted_any_output else (
                    [active_mid] + [m for m in fallback_chain if m != active_mid]
                )
                stream_ok = False
                last_err_text = ""

                for cand_mid in cand_list:
                    req_contents = (
                        turn_messages[-24:]
                        if cand_mid == active_mid
                        else _strip_thoughts_from_contents(turn_messages[-24:])
                    )
                    req_body: dict[str, Any] = {
                        "systemInstruction": {"parts": [{"text": sys_guide}]},
                        "contents": req_contents,
                        "tools": [{"functionDeclarations": decls}],
                    }
                    tlevel = _THINKING_LEVEL_BY_MODEL.get(cand_mid)
                    if tlevel:
                        req_body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": tlevel}}

                    cand_url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand_mid}:streamGenerateContent"
                    step_parts = []
                    fcalls = []
                    with client.stream("POST", cand_url, params={"key": api_key, "alt": "sse"}, json=req_body) as resp:
                        if resp.status_code in (429, 503, 404) and not emitted_any_output and cand_mid != cand_list[-1]:
                            _ = resp.read()
                            continue
                        if resp.status_code != 200:
                            err_bytes = resp.read()
                            last_err_text = f"Gemini 接口返回 HTTP {resp.status_code}：{err_bytes.decode('utf-8', errors='replace')[:200]}"
                            break
                        active_mid = cand_mid
                        stream_ok = True
                        for raw_line in resp.iter_lines():
                            line = raw_line.strip()
                            if not line.startswith("data:"):
                                continue
                            payload_str = line[5:].strip()
                            if not payload_str or payload_str == "[DONE]":
                                continue
                            try:
                                chunk_obj = json.loads(payload_str)
                            except json.JSONDecodeError:
                                continue
                            cands = chunk_obj.get("candidates") or []
                            if not cands:
                                continue
                            parts = ((cands[0].get("content") or {}).get("parts")) or []
                            for p in parts:
                                if not isinstance(p, dict):
                                    continue
                                if "text" in p and p.get("text") and not p.get("thought"):
                                    txt = str(p["text"])
                                    emitted_any_output = True
                                    assistant_full_chunks.append(txt)
                                    yield _sse_json({"type": "delta", "text": txt})
                                if "functionCall" in p and isinstance(p["functionCall"], dict):
                                    fcalls.append(p["functionCall"])
                                if set(p.keys()) == {"text"} and step_parts and set(step_parts[-1].keys()) == {"text"}:
                                    step_parts[-1]["text"] += str(p.get("text") or "")
                                else:
                                    step_parts.append(copy.deepcopy(p))
                        break

                if not stream_ok:
                    yield _sse_json({"type": "error", "error": last_err_text or "Gemini 未返回有效候选结果"})
                    break

                if step_parts:
                    turn_messages.append({"role": "model", "parts": step_parts})

                if not fcalls:
                    _store_gemini_thread_if_fresh(
                        tid,
                        start_ver,
                        {
                            "model": active_mid,
                            "messages": _compact_thread_for_ram(turn_messages),
                        },
                    )
                    completed_ok = True
                    break

                fn_resp_parts = []
                for fc in fcalls:
                    fname = str(fc.get("name") or "")
                    fargs = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                    zh = _TOOL_LABELS.get(fname, fname or "系统功能")
                    verb = "正在执行" if fname in ACTION_TOOL_NAMES else "正在读取"
                    emitted_any_output = True
                    yield _sse_json({"type": "status", "text": f"{verb}：{zh}..."})
                    res_obj = _exec_tool_inproc(engine, news_service, action_broker, run_id, fname, fargs)
                    tools_used.append({"tool": fname, "label": zh})
                    yield _sse_json({"type": "tool_done", "tool": fname, "label": zh})
                    if action_broker is not None and run_id:
                        for ui_ev in action_broker.drain_events(run_id):
                            yield _sse_json(ui_ev)
                    resp_body: dict[str, Any] = {"functionResponse": {"name": fname, "response": {"result": res_obj}}}
                    if "id" in fc and fc["id"] is not None:
                        resp_body["functionResponse"]["id"] = fc["id"]
                    fn_resp_parts.append(resp_body)

                turn_messages.append({"role": "user", "parts": fn_resp_parts})
                yield _sse_json({"type": "status", "text": "正在整理结论..."})
            else:
                _store_gemini_thread_if_fresh(
                    tid,
                    start_ver,
                    {
                        "model": active_mid,
                        "messages": _compact_thread_for_ram(turn_messages),
                    },
                )
                completed_ok = True
    except Exception as exc:
        yield _sse_json({"type": "error", "error": f"Gemini 调用异常：{str(exc)[:160]}"})
    finally:
        if action_broker is not None and run_id:
            action_broker.finish_run(run_id)
        if completed_ok or assistant_full_chunks or tools_used:
            _persist_ai_turn(
                engine,
                session_id=tid,
                provider=active_mid,
                user_text=clean_prompt,
                assistant_text="".join(assistant_full_chunks).strip(),
                attachments_meta=attachments_meta,
                tools=tools_used,
            )

    yield _sse_json({"type": "done"})
