"""Google AI Studio · Gemini 4 原生多模态流式对话与全双工实时语音桥接器。

核心设计：
1. API Key 仅保存在服务端（环境变量 `IBKR_ENGINE_GEMINI_API_KEY` / `GEMINI_API_KEY` 或 macOS Keychain
   `ibkr-engine.gemini-api-key`），绝不下发前端浏览器。
2. REST 文本/音频/截图链路对接 `:streamGenerateContent?alt=sse` 真流式输出，按序完整保留 `thoughtSignature`；
   切模型或重启恢复历史时剥离签名仅保留近 6 轮纯文本摘要。
3. 实时语音优先探测 `gemini-4-live`（兼容回落 `gemini-3.8-live`），通过 `/api/ai/live-ws` 双向流式传输 PCM，
   支持随时开口打断及页面上下文同步。
4. 全引擎统一委托 `ai_tools_core.exec_ai_tool` 执行 21 项受控工具（12 读 + 9 受控操控），物理隔离真实发单入口。
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import copy
import importlib.util
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any

import httpx
import websockets
from starlette.websockets import WebSocketDisconnect

from ibkr_engine.ai_tools_core import (
    build_system_prompt,
    exec_ai_tool,
    format_context_banner,
)
from ibkr_engine.gemini_history import (
    LIVE_END_SESSION_DECL,
    LIVE_END_SESSION_TOOL_NAME,
    _compact_thread_for_ram,
    _load_sqlite_text_history,
    _msg_has_fn_call,
    _msg_has_fn_resp,
    _sanitize_gemini_contents,
    _strip_thoughts_from_contents,
    build_end_live_session_packets,
)
from ibkr_engine.gemini_live_policy import (
    ClaimGuard,
    SilentResults,
    _is_compression_unsupported,
    _is_proactivity_or_vad_unsupported,
    is_vocabulary_unsupported,
    live_input_transcription,
    live_stock_directory,
)
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, PURE_UI_TOOL_NAMES, TOOLS, active_tools

log = logging.getLogger("ibkr_engine.gemini_live")

GEMINI_WS_BASE = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"

LIVE_INPUT_SAMPLE_RATE = 16000
LIVE_OUTPUT_SAMPLE_RATE = 24000
LIVE_HANDSHAKE_TOTAL_TIMEOUT_SEC = 18.0
LIVE_MAX_PCM_CHUNK_BYTES = 65536
LIVE_MAX_TEXT_FRAME_BYTES = 262144
LIVE_AUDIO_RATE_BYTES_PER_SEC = 131072.0
LIVE_AUDIO_BURST_BYTES = 196608.0
LIVE_CONTROL_RATE_PER_SEC = 20.0
LIVE_CONTROL_BURST = 40.0
LIVE_MAX_CONCURRENT_TOOLS = 4
LIVE_TURN_PERSIST_MAX_CHARS = 8000

_PCM_MIME_RE = re.compile(r"^audio/pcm(?:\s*;\s*.*)?$", re.IGNORECASE)
_PCM_RATE_RE = re.compile(r"(?:^|[;\s])rate=(\d+)", re.IGNORECASE)
_SECRET_REDACT_RE = re.compile(r"(AIza[A-Za-z0-9_-]{8,}|([?&](?:key|ticket)=)[^&\s\"']+)")

_ORIG_WS_CONNECT = websockets.connect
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


def _clean_json_schema_for_gemini(schema: Any, *, _is_props_map: bool = False) -> Any:
    """递归清洗 JSON Schema，使其严格符合 Gemini v1beta FunctionDeclaration Schema 规范。"""
    if isinstance(schema, dict):
        if _is_props_map:
            return {
                k: _clean_json_schema_for_gemini(v, _is_props_map=False)
                for k, v in schema.items()
            }
        cleaned: dict[str, Any] = {}
        for k, v in schema.items():
            if k in {"additionalProperties", "$schema", "default"}:
                continue
            if k == "properties" and isinstance(v, dict):
                cleaned[k] = _clean_json_schema_for_gemini(v, _is_props_map=True)
            else:
                cleaned[k] = _clean_json_schema_for_gemini(v, _is_props_map=False)

        raw_type_val = cleaned.get("type")
        if isinstance(raw_type_val, list):
            non_null = [str(t).strip() for t in raw_type_val if str(t).strip().lower() != "null"]
            if any(str(t).strip().lower() == "null" for t in raw_type_val):
                cleaned["nullable"] = True
            if non_null:
                cleaned["type"] = non_null[0]
            else:
                cleaned.pop("type", None)

        if "enum" in cleaned and isinstance(cleaned["enum"], list):
            enum_vals = cleaned["enum"]
            raw_type = str(cleaned.get("type") or "").strip().lower()
            if raw_type in ("", "string"):
                if not raw_type:
                    cleaned["type"] = "string"
                str_vals = [str(x) for x in enum_vals if x is not None]
                if str_vals:
                    cleaned["enum"] = str_vals
                else:
                    cleaned.pop("enum", None)
            else:
                cleaned.pop("enum", None)
                vals_preview = ", ".join(str(x) for x in enum_vals if x is not None)
                if vals_preview:
                    hint = f"可选值: {vals_preview}"
                    desc = str(cleaned.get("description") or "").strip()
                    if not desc:
                        cleaned["description"] = hint
                    elif vals_preview not in desc:
                        cleaned["description"] = f"{desc}（{hint}）"
        return cleaned
    if isinstance(schema, list):
        return [_clean_json_schema_for_gemini(x, _is_props_map=False) for x in schema]
    return schema


def build_gemini_function_declarations(*, for_live: bool = True) -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for t in active_tools():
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
    if for_live:
        decls.append(copy.deepcopy(LIVE_END_SESSION_DECL))
    return decls


_live_function_declarations = build_gemini_function_declarations


def _redact_live_err(raw: Any, key: str = "") -> str:
    txt = str(raw or "")
    if key:
        txt = txt.replace(key, "***")
    return _SECRET_REDACT_RE.sub(lambda m: f"{m.group(2)}***" if m.group(2) else "***", txt)


def _has_python_socks() -> bool:
    try:
        return importlib.util.find_spec("python_socks") is not None
    except Exception:
        return False


def _resolve_external_proxy() -> str | None:
    """检查环境变量与 macOS 系统代理；缺失 python_socks 时跳过 socks 代理以防建连崩溃。"""
    sys_proxies = urllib.request.getproxies()
    candidates = [
        os.environ.get("HTTPS_PROXY"),
        os.environ.get("https_proxy"),
        os.environ.get("HTTP_PROXY"),
        os.environ.get("http_proxy"),
        sys_proxies.get("https"),
        sys_proxies.get("http"),
        os.environ.get("ALL_PROXY"),
        os.environ.get("all_proxy"),
        sys_proxies.get("all"),
    ]
    socks_ok = _has_python_socks()
    for raw in candidates:
        url = str(raw or "").strip()
        if not url:
            continue
        low = url.lower()
        if low.startswith("socks") and not socks_ok:
            log.warning("检测到 SOCKS 代理但未安装 python-socks，跳过该代理尝试直连/HTTP 代理")
            continue
        return url
    return None


class _TokenBucket:
    """单协程使用的轻量令牌桶，限制音频字节率与控制帧速率。"""

    def __init__(self, rate: float, capacity: float) -> None:
        self._rate = max(1.0, float(rate))
        self._capacity = max(1.0, float(capacity))
        self._tokens = self._capacity
        self._last = time.monotonic()

    def allow(self, cost: float, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        if t > self._last:
            self._tokens = min(self._capacity, self._tokens + (t - self._last) * self._rate)
            self._last = t
        if cost <= 0:
            return True
        if self._tokens >= cost:
            self._tokens -= cost
            return True
        return False


def _is_fatal_auth_error(err: Any) -> bool:
    low = str(err or "").lower()
    return any(tok in low for tok in ("api key", "unauthenticated", "permission_denied", "401", "403"))


def _parse_pcm_rate(mime_type: str, default: int = LIVE_OUTPUT_SAMPLE_RATE) -> tuple[bool, int]:
    mime = str(mime_type or "").strip()
    if mime and not _PCM_MIME_RE.match(mime):
        return False, default
    m = _PCM_RATE_RE.search(mime)
    if not m:
        return True, default
    rate = int(m.group(1))
    if rate < 8000 or rate > 96000:
        return False, default
    return True, rate


def _decode_pcm_base64(raw_data: Any) -> bytes | None:
    if isinstance(raw_data, (bytes, bytearray)):
        raw = bytes(raw_data)
    elif isinstance(raw_data, str) and raw_data:
        try:
            raw = base64.b64decode(raw_data, validate=True)
        except (binascii.Error, ValueError):
            return None
    else:
        return None
    if len(raw) < 2 or (len(raw) % 2) != 0:
        return None
    return raw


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
            resp = await client.get(GEMINI_MODELS_URL, headers={"x-goog-api-key": api_key}, params={"pageSize": 200})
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
        log.warning("探测 Gemini Live 模型列表失败，使用默认模型：%s", _redact_live_err(exc, api_key))

    return "models/gemini-4-live"


def _start_broker_run(
    action_broker: Any,
    *,
    session_id: str = "",
    provider: str = "",
    persistent: bool = False,
) -> tuple[str, str]:
    if action_broker is None:
        return ("", "")
    try:
        return action_broker.start_run(session_id=session_id, provider=provider, persistent=persistent)
    except TypeError:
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
    u_clean = str(user_text or "").strip()[:LIVE_TURN_PERSIST_MAX_CHARS]
    b_clean = str(assistant_text or "").strip()[:LIVE_TURN_PERSIST_MAX_CHARS]
    try:
        if u_clean or attachments_meta:
            fn(
                session_id,
                "user",
                u_clean,
                provider=provider,
                attachments_meta=attachments_meta or [],
            )
        if b_clean or tools:
            fn(
                session_id,
                "assistant",
                b_clean,
                provider=provider,
                tools=tools or [],
            )
    except Exception:
        pass


async def run_gemini_live_ws(
    websocket: Any, *, engine: Any, news_service: Any, ai_broker: Any, accepted: bool = False, binary_audio: bool = False, actor: str = "panel", initial_mode: str = "active",
) -> None:
    from ibkr_engine.gemini_live_interactions import run_gemini_live_interactions_ws, use_live_interactions_protocol
    if use_live_interactions_protocol() and websockets.connect is _ORIG_WS_CONNECT:
        return await run_gemini_live_interactions_ws(websocket, engine=engine, news_service=news_service, ai_broker=ai_broker, accepted=accepted, binary_audio=binary_audio, actor=actor, initial_mode=initial_mode)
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
    acq_fn = getattr(ai_broker, "acquire_live_session", None)
    rel_fn = getattr(ai_broker, "release_live_session", None)
    session_acquired = False
    if callable(acq_fn):
        ok_slot, slot_err = acq_fn(live_session_id, actor=actor)
        if not ok_slot:
            try:
                await websocket.send_json({"type": "error", "error": slot_err or "实时语音连接已达上限"})
            except Exception:
                pass
            try:
                await websocket.close(code=4429)
            except Exception:
                pass
            return
        session_acquired = True

    run_id = ""
    turn_state = {"user": "", "bot": ""}
    active_model = ""
    try:
        primary_model = await resolve_live_model(api_key)
        override_set = bool((os.environ.get("IBKR_ENGINE_GEMINI_LIVE_MODEL") or "").strip())
        candidate_models = [primary_model]
        if not override_set and primary_model != "models/gemini-3.8-live":
            candidate_models.append("models/gemini-3.8-live")

        declarations = build_gemini_function_declarations()
        sys_text = build_system_prompt("live") + "\n" + await asyncio.to_thread(live_stock_directory, engine)
        input_tr = await asyncio.to_thread(live_input_transcription, engine, with_vocabulary=True)
        proxy_url = _resolve_external_proxy()
        connect_kwargs: dict[str, Any] = {
            "max_size": 8 * 1024 * 1024,
            "open_timeout": 8.0,
            "additional_headers": {"x-goog-api-key": api_key},
            "proxy": proxy_url,
        }

        def _setup_payload(model_name: str, *, enable_compression: bool, enable_proactivity_vad: bool = True) -> dict[str, Any]:
            setup_obj: dict[str, Any] = {
                "model": model_name,
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Aoede"}}}},
                "inputAudioTranscription": input_tr, "outputAudioTranscription": {},
                "systemInstruction": {"parts": [{"text": sys_text}]},
                "tools": [{"functionDeclarations": declarations}],
            }
            if enable_proactivity_vad:
                setup_obj["proactivity"] = {"proactiveAudio": True}
                setup_obj["realtimeInputConfig"] = {"automaticActivityDetection": {"disabled": False, "startOfSpeechSensitivity": "START_SENSITIVITY_LOW", "endOfSpeechSensitivity": "END_SENSITIVITY_LOW", "prefixPaddingMs": 40, "silenceDurationMs": 500}}
            if enable_compression:
                setup_obj["contextWindowCompression"] = {"slidingWindow": {}}
            return {"setup": setup_obj}

        async def _handshake_once(model_name: str, *, enable_compression: bool, enable_proactivity_vad: bool, timeout_sec: float) -> Any:
            gws = await websockets.connect(GEMINI_WS_BASE, **connect_kwargs)
            try:
                await gws.send(json.dumps(_setup_payload(model_name, enable_compression=enable_compression, enable_proactivity_vad=enable_proactivity_vad), ensure_ascii=False))
                first_raw = await asyncio.wait_for(gws.recv(), timeout=timeout_sec)
                first_txt = first_raw.decode("utf-8") if isinstance(first_raw, (bytes, bytearray)) else str(first_raw)
                first_ev = json.loads(first_txt)
                if not isinstance(first_ev, dict) or "error" in first_ev or "setupComplete" not in first_ev:
                    err_info = first_ev.get("error") if isinstance(first_ev, dict) else first_ev
                    raise RuntimeError(f"setup 未确认({err_info})")
                return gws
            except Exception:
                try: await gws.close()
                except Exception: pass
                raise

        async def _try_handshake(model_name: str, **kw: Any) -> Any:
            nonlocal input_tr
            try:
                return await _handshake_once(model_name, **kw)
            except Exception as exc:
                if not input_tr or not is_vocabulary_unsupported(f"{exc} {getattr(exc, 'reason', '')}", getattr(exc, "code", None)):
                    raise
                input_tr = {}  # 上游不认名词表：去掉后按原配置重试一次
                return await _handshake_once(model_name, **kw)

        active_gws = None
        active_model = primary_model
        active_compression = True
        last_exc: Exception | None = None
        last_stage = "handshake"
        deadline = time.monotonic() + LIVE_HANDSHAKE_TOTAL_TIMEOUT_SEC

        for idx, cand_model in enumerate(candidate_models):
            if time.monotonic() >= deadline:
                break
            for use_comp, use_proact in ((True, True), (False, True), (True, False), (False, False)):
                rem = deadline - time.monotonic()
                if rem <= 0.5:
                    break
                try:
                    last_stage = f"{cand_model}/comp={'on' if use_comp else 'off'}/proact={'on' if use_proact else 'off'}"
                    active_gws = await _try_handshake(cand_model, enable_compression=use_comp, enable_proactivity_vad=use_proact, timeout_sec=min(8.0, max(1.0, rem)))
                    active_model, active_compression = cand_model, use_comp
                    if idx > 0:
                        global _CACHED_LIVE_MODEL
                        _CACHED_LIVE_MODEL = cand_model
                    break
                except Exception as exc:
                    last_exc = exc
                    close_code = getattr(exc, "code", None)
                    err_detail = f"{exc} {getattr(exc, 'reason', '')}".strip()
                    log.warning("Gemini Live 握手 %s 失败：%s", last_stage, _redact_live_err(err_detail))
                    if _is_fatal_auth_error(err_detail): break
                    comp_err = _is_compression_unsupported(err_detail, close_code=close_code)
                    proact_err = _is_proactivity_or_vad_unsupported(err_detail, close_code=close_code)
                    if comp_err or proact_err: continue
                    break
            if active_gws is not None or (last_exc and _is_fatal_auth_error(last_exc)):
                break

        if active_gws is None:
            raise last_exc or RuntimeError(f"Gemini Live 握手超时（{last_stage}）")

        run_id, _ = _start_broker_run(
            ai_broker,
            session_id=live_session_id,
            provider=active_model,
            persistent=True,
        )

        ws_send_lock = asyncio.Lock()
        gws_send_lock = asyncio.Lock()
        closing = asyncio.Event()
        claims, silent = ClaimGuard(), SilentResults(active_model)
        audio_bucket = _TokenBucket(LIVE_AUDIO_RATE_BYTES_PER_SEC, LIVE_AUDIO_BURST_BYTES)
        ctrl_bucket = _TokenBucket(LIVE_CONTROL_RATE_PER_SEC, LIVE_CONTROL_BURST)
        tool_sem = asyncio.Semaphore(LIVE_MAX_CONCURRENT_TOOLS)
        tool_tasks: dict[str, asyncio.Task[None]] = {}
        last_rate_warn_at = 0.0
        current_out_rate = LIVE_OUTPUT_SAMPLE_RATE

        async def _ws_send_json(payload: dict[str, Any]) -> None:
            async with ws_send_lock:
                await websocket.send_json(payload)

        async def _ws_send_bytes(data: bytes) -> None:
            async with ws_send_lock:
                await websocket.send_bytes(data)

        async def _gws_send_json(gws_conn: Any, payload: dict[str, Any]) -> None:
            raw_json = json.dumps(payload, ensure_ascii=False)
            async with gws_send_lock:
                await gws_conn.send(raw_json)

        async def _flush_turn_state() -> None:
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

        async def _run_tool_call(gws_conn: Any, call_key: str, fname: str, fid: Any, fargs: dict[str, Any]) -> None:
            try:
                async with tool_sem:
                    if closing.is_set():
                        return
                    if fname == LIVE_END_SESSION_TOOL_NAME:
                        tool_resp, browser_ev = build_end_live_session_packets(fid, fargs)
                        await _ws_send_json({"type": "tool_call", "tool": fname})
                        await _gws_send_json(gws_conn, tool_resp)
                        await _ws_send_json(browser_ev)
                        return
                    await _ws_send_json({"type": "tool_call", "tool": fname})
                    res_obj = await asyncio.to_thread(
                        _exec_tool_inproc, engine, news_service, ai_broker, run_id, fname, fargs
                    )
                    if closing.is_set():
                        return
                    claims.tool_done(fname, res_obj)
                    if ai_broker is not None:
                        for ui_ev in ai_broker.drain_events(run_id):
                            await _ws_send_json(ui_ev)
                    resp_entry: dict[str, Any] = {"name": fname, "response": {"result": res_obj}}
                    if fid is not None:
                        resp_entry["id"] = fid
                    if silent.apply(fname, res_obj, resp_entry):
                        await _ws_send_json({"type": "ui_done", "tool": fname})
                        await _flush_turn_state()  # 静默后上游可能不发回合结束
                    await _gws_send_json(gws_conn, {"toolResponse": {"functionResponses": [resp_entry]}})
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                log.warning("Gemini Live 工具 %s 执行异常：%s", fname, _redact_live_err(exc))
            finally:
                tool_tasks.pop(call_key, None)

        async with active_gws as gws:
            await _ws_send_json(
                {
                    "type": "ready",
                    "model": active_model,
                    "session_id": live_session_id,
                    "audio_fmt": "bin" if binary_audio else "json",
                    "tools_count": len(declarations),
                    "input_sample_rate": LIVE_INPUT_SAMPLE_RATE,
                    "output_sample_rate": LIVE_OUTPUT_SAMPLE_RATE,
                    "compression": active_compression, "vocabulary": bool(input_tr),
                }
            )
            last_ctx_banner = ""

            async def _maybe_warn_rate() -> None:
                nonlocal last_rate_warn_at
                now = time.monotonic()
                if now - last_rate_warn_at >= 5.0:
                    last_rate_warn_at = now
                    try:
                        await _ws_send_json({"type": "rate_limit", "message": "上行音频速率过高，已限流保护"})
                    except Exception:
                        pass

            async def _browser_to_gemini() -> None:
                nonlocal last_ctx_banner
                while not closing.is_set():
                    try:
                        pkt = await websocket.receive()
                    except WebSocketDisconnect:
                        return
                    if pkt.get("type") == "websocket.disconnect":
                        return

                    bin_data = pkt.get("bytes")
                    if bin_data is not None:
                        if len(bin_data) > LIVE_MAX_PCM_CHUNK_BYTES:
                            await websocket.close(code=1009, reason="音频帧超限")
                            return
                        if len(bin_data) < 2 or (len(bin_data) % 2) != 0:
                            continue
                        if not audio_bucket.allow(float(len(bin_data))):
                            await _maybe_warn_rate()
                            continue
                        b64_pcm = base64.b64encode(bin_data).decode("ascii")
                        await _gws_send_json(
                            gws,
                            {
                                "realtimeInput": {
                                    "audio": {
                                        "mimeType": f"audio/pcm;rate={LIVE_INPUT_SAMPLE_RATE}",
                                        "data": b64_pcm,
                                    }
                                }
                            },
                        )
                        continue

                    txt_data = pkt.get("text")
                    if txt_data is None:
                        continue
                    if len(txt_data.encode("utf-8")) > LIVE_MAX_TEXT_FRAME_BYTES:
                        await websocket.close(code=1009, reason="文本帧超限")
                        return
                    try:
                        msg = json.loads(txt_data)
                    except Exception:
                        continue
                    if not isinstance(msg, dict):
                        continue
                    mtype = msg.get("type")
                    if mtype == "audio":
                        raw_b64 = msg.get("data")
                        if not isinstance(raw_b64, str) or not raw_b64:
                            continue
                        if len(raw_b64) > ((LIVE_MAX_PCM_CHUNK_BYTES * 4) // 3) + 16:
                            await websocket.close(code=1009, reason="音频帧超限")
                            return
                        try:
                            pcm = base64.b64decode(raw_b64, validate=True)
                        except (binascii.Error, ValueError):
                            continue
                        if len(pcm) > LIVE_MAX_PCM_CHUNK_BYTES:
                            await websocket.close(code=1009, reason="音频帧超限")
                            return
                        if len(pcm) < 2 or (len(pcm) % 2) != 0:
                            continue
                        if not audio_bucket.allow(float(len(pcm))):
                            await _maybe_warn_rate()
                            continue
                        norm_b64 = base64.b64encode(pcm).decode("ascii")
                        await _gws_send_json(
                            gws,
                            {
                                "realtimeInput": {
                                    "audio": {
                                        "mimeType": f"audio/pcm;rate={LIVE_INPUT_SAMPLE_RATE}",
                                        "data": norm_b64,
                                    }
                                }
                            },
                        )
                    elif mtype == "audio_stream_end":
                        if ctrl_bucket.allow(1.0):
                            await _gws_send_json(gws, {"realtimeInput": {"audioStreamEnd": True}})
                    elif mtype == "text" and isinstance(msg.get("text"), str) and msg.get("text"):
                        if ctrl_bucket.allow(1.0):
                            await _gws_send_json(
                                gws,
                                {"realtimeInput": {"text": msg["text"][:4000]}},
                            )
                    elif mtype == "context":
                        if ai_broker is not None and run_id and callable(getattr(ai_broker, "set_run_active_preview", None)):
                            ai_broker.set_run_active_preview(run_id, str(msg.get("active_preview_id") or ""))
                        banner = format_context_banner(msg)
                        if banner and banner != last_ctx_banner and ctrl_bucket.allow(1.0):
                            last_ctx_banner = banner
                            await _gws_send_json(
                                gws,
                                {
                                    "clientContent": {
                                        "turns": [{"role": "user", "parts": [{"text": banner.strip()}]}],
                                        "turnComplete": False,
                                    }
                                },
                            )

            async def _gemini_to_browser() -> None:
                nonlocal current_out_rate
                async for raw in gws:
                    text_msg = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                    try:
                        ev = json.loads(text_msg)
                    except Exception:
                        continue
                    if not isinstance(ev, dict):
                        continue

                    ga = ev.get("goAway")
                    if isinstance(ga, dict):
                        await _ws_send_json({"type": "go_away", "time_left": str(ga.get("timeLeft") or "")})

                    sc = ev.get("serverContent")
                    if isinstance(sc, dict):
                        if sc.get("interrupted"):
                            await _ws_send_json({"type": "interrupted"})
                            await _flush_turn_state()
                        in_tr = sc.get("inputTranscription")
                        if isinstance(in_tr, dict) and in_tr.get("text"):
                            claims.user_spoke(new_turn=not turn_state["user"])
                            turn_state["user"] += str(in_tr["text"])
                            await _ws_send_json({"type": "user_transcript", "text": str(in_tr["text"])})
                        out_tr = sc.get("outputTranscription")
                        if isinstance(out_tr, dict) and out_tr.get("text"):
                            turn_state["bot"] += str(out_tr["text"])
                            await _ws_send_json({"type": "bot_transcript", "text": str(out_tr["text"])})
                        mturn = sc.get("modelTurn")
                        if isinstance(mturn, dict):
                            for part in (mturn.get("parts") or []):
                                if not isinstance(part, dict):
                                    continue
                                inl = part.get("inlineData")
                                if not isinstance(inl, dict) or not inl.get("data"):
                                    continue
                                ok_mime, rate = _parse_pcm_rate(str(inl.get("mimeType") or ""))
                                if not ok_mime:
                                    continue
                                pcm_bytes = _decode_pcm_base64(inl.get("data"))
                                if pcm_bytes is None:
                                    continue
                                if binary_audio:
                                    if rate != current_out_rate:
                                        current_out_rate = rate
                                        await _ws_send_json({"type": "audio_meta", "sample_rate": rate})
                                    await _ws_send_bytes(pcm_bytes)
                                else:
                                    await _ws_send_json(
                                        {
                                            "type": "audio",
                                            "data": str(inl["data"]),
                                            "sample_rate": rate,
                                        }
                                    )
                        if sc.get("turnComplete"):
                            if not tool_tasks and claims.is_unbacked(turn_state["bot"]):
                                await _ws_send_json({"type": "unbacked_claim"})
                            await _ws_send_json({"type": "turn_complete"})
                            await _flush_turn_state()

                    t_cancel = ev.get("toolCallCancellation")
                    if isinstance(t_cancel, dict):
                        for cid in (t_cancel.get("ids") or []):
                            task = tool_tasks.pop(str(cid), None)
                            if task is not None and not task.done():
                                task.cancel()

                    tc = ev.get("toolCall")
                    if isinstance(tc, dict) and tc.get("functionCalls"):
                        batch_replaced = False
                        for idx_fc, fc in enumerate(tc["functionCalls"]):
                            if not isinstance(fc, dict):
                                continue
                            fname = str(fc.get("name") or "")
                            fid = fc.get("id")
                            call_key = str(fid if fid is not None else f"anon_{idx_fc}_{time.monotonic_ns()}")
                            if call_key in tool_tasks:
                                continue
                            fargs = dict(fc.get("args")) if isinstance(fc.get("args"), dict) else {}
                            if not batch_replaced and fname in {"prepare_order_preview", "prepare_order_action_preview"}:
                                fargs["_live_replace_run"] = True
                                batch_replaced = True
                            tool_tasks[call_key] = asyncio.create_task(
                                _run_tool_call(gws, call_key, fname, fid, fargs)
                            )

            b2g_task = asyncio.create_task(_browser_to_gemini())
            g2b_task = asyncio.create_task(_gemini_to_browser())
            done, pending = await asyncio.wait(
                [b2g_task, g2b_task],
                return_when=asyncio.FIRST_COMPLETED,
            )
            closing.set()
            to_cancel = list(pending) + [t for t in tool_tasks.values() if not t.done()]
            for task in to_cancel:
                task.cancel()
            if to_cancel:
                await asyncio.gather(*to_cancel, return_exceptions=True)
            await _flush_turn_state()
            for task in done:
                exc = task.exception()
                if exc is not None:
                    silent.note_closed(exc)
                    raise exc
    except Exception as exc:
        safe_err = _redact_live_err(exc, api_key)
        log.info("Gemini Live 会话结束或异常：%s", safe_err)
        try:
            await websocket.send_json({"type": "error", "error": f"实时语音连接中断：{safe_err[:140]}"})
        except Exception:
            pass
    finally:
        if active_model:
            try:
                await asyncio.to_thread(
                    _persist_ai_turn,
                    engine,
                    session_id=live_session_id,
                    provider=active_model,
                    user_text=turn_state["user"],
                    assistant_text=turn_state["bot"],
                )
            except Exception:
                pass
        if ai_broker is not None and run_id:
            ai_broker.finish_run(run_id)
        if session_acquired and callable(rel_fn):
            rel_fn(live_session_id)
        try:
            await websocket.close()
        except Exception:
            pass


from ibkr_engine.gemini_stream import (  # noqa: E402,F401
    _GEMINI_THREAD_VERSIONS,
    _GEMINI_THREADS,
    _GEMINI_THREADS_LOCK,
    _invalidate_gemini_thread_if_fresh,
    _load_gemini_history,
    _sse_json,
    _store_gemini_thread_if_fresh,
    get_gemini_thread_version,
    invalidate_gemini_thread,
    stream_gemini_ask,
)
