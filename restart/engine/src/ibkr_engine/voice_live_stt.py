"""流式股票专有词转写（Gemini 3.5 Transcribe Live）与本地 <5ms 确定性快车道桥接（ADR-0030）。

安全红线：
1. 物理隔离任何发单模块（绝不导入 ibkr_engine.trading.*）。
2. 全阶段前置 `is_cloud_voice_stream_allowed` 云端授权门禁；纯本地/关闭云端时零上游建连、零词表与音频外发。
3. 上游热池按 (actor, vocab_hash, model) 严格隔离，实行「一轮一连接 + 正常完结后后台预热下一条干净连接」，杜绝跨轮串音。
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import os
import secrets
import struct
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import websockets
from starlette.websockets import WebSocket, WebSocketDisconnect

from ibkr_engine.ai_tools_core import sanitize_ui_context
from ibkr_engine.voice_lexicon import (
    build_stock_custom_vocabulary,
    build_stock_voice_lexicon_prompt,
    is_open_live_phrase,
    is_voice_abort_phrase,
    normalize_voice_transcript,
    transcribe_audio_via_gemini,
)
from ibkr_engine.voice_wake import DEFAULT_WAKE_KEYWORD, load_wake_config

log = logging.getLogger("ibkr_engine.voice_live_stt")

TRANSCRIBE_LIVE_MODEL = "models/gemini-3.5-transcribe-live"
TRANSCRIBE_HTTP_MODEL = "gemini-3.5-transcribe"
WARM_IDLE_TTL_SEC = 75.0
WARM_MAX_AGE_SEC = 480.0
WARM_MAX_GLOBAL = 2
UPSTREAM_SETUP_TIMEOUT_SEC = 3.5
UPSTREAM_FINAL_TIMEOUT_SEC = 2.2
MAX_TURN_PCM_BYTES = 640_000  # 20s @ 16kHz 16-bit mono
MAX_PCM_FRAME_BYTES = 32_768
MAX_CTRL_FRAME_BYTES = 16_384
MIN_FALLBACK_PCM_BYTES = 1_600  # 50ms


def is_cloud_voice_stream_allowed(engine: Any, *, provider: str = "") -> tuple[bool, str]:
    """统一云端流式语音授权判定：覆盖握手、预热、词表外发、推流与 HTTP 降级。"""
    if (os.environ.get("IBKR_VOICE_STREAM_FASTLANE") or "1").strip().lower() in {"0", "false", "no", "off"}:
        return False, "已通过环境变量关闭流式语音快车道"
    if (os.environ.get("IBKR_VOICE_CLOUD_STT") or "1").strip().lower() in {"0", "false", "no", "off"}:
        return False, "已通过环境变量关闭云端语音识别"
    prov = str(provider or "").strip().lower()
    if prov in {"local-fast", "local-llm"} or prov.startswith("local:"):
        return False, "当前为纯本地语音模式，禁止音频与词表外发"
    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    wake_cfg = load_wake_config(data_dir) or {}
    if wake_cfg.get("cloud_direct_audio", True) is False:
        return False, "已关闭云端原生语音直连，禁止音频与词表外发"
    from ibkr_engine import gemini_live as _gl

    if not _gl.gemini_live_configured():
        return False, "尚未配置 Gemini API Key"
    return True, ""


def _pcm16_to_wav_bytes(pcm: bytes, sample_rate: int = 16000) -> bytes:
    data_len = len(pcm)
    hdr = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_len,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        sample_rate,
        sample_rate * 2,
        2,
        16,
        b"data",
        data_len,
    )
    return hdr + pcm


def _vocab_hash(vocab: list[str]) -> str:
    joined = "\n".join(vocab).encode("utf-8")
    return hashlib.sha1(joined).hexdigest()[:16]


@dataclass
class _WarmEntry:
    ws: Any
    actor: str
    vocab_hash: str
    vocab_set: frozenset[str]
    model: str
    created_at: float
    last_used_at: float


class _WarmTranscribePool:
    """按 (actor, vocab_hash, model) 隔离的空闲预热连接池（一轮一连接，绝不回收脏连接）。"""

    def __init__(self) -> None:
        self._idle: dict[str, _WarmEntry] = {}  # actor -> single idle clean entry
        self._lock = asyncio.Lock()

    async def _close_quiet(self, ws: Any) -> None:
        if ws is None:
            return
        with contextlib.suppress(Exception):
            await ws.close()

    async def _prune_locked(self, now: float) -> list[Any]:
        to_close: list[Any] = []
        for act, ent in list(self._idle.items()):
            if (now - ent.last_used_at) > WARM_IDLE_TTL_SEC or (now - ent.created_at) > WARM_MAX_AGE_SEC:
                self._idle.pop(act, None)
                to_close.append(ent.ws)
        return to_close

    async def take(self, actor: str, vocab_hash: str, *, context_symbol: str = "") -> _WarmEntry | None:
        now = time.monotonic()
        to_close: list[Any] = []
        chosen: _WarmEntry | None = None
        async with self._lock:
            to_close.extend(await self._prune_locked(now))
            ent = self._idle.pop(actor, None)
            if ent is not None:
                sym_ok = (not context_symbol) or (context_symbol.lower() in ent.vocab_set)
                if ent.vocab_hash == vocab_hash and sym_ok and ent.model == TRANSCRIBE_LIVE_MODEL:
                    chosen = ent
                else:
                    to_close.append(ent.ws)
        for ws in to_close:
            await self._close_quiet(ws)
        return chosen

    async def _reap_later(self, delay_sec: float) -> None:
        await asyncio.sleep(delay_sec)
        now = time.monotonic()
        async with self._lock:
            to_close = await self._prune_locked(now)
        for ws in to_close:
            await self._close_quiet(ws)

    async def put_clean_idle(self, entry: _WarmEntry) -> None:
        now = time.monotonic()
        to_close: list[Any] = []
        async with self._lock:
            to_close.extend(await self._prune_locked(now))
            old = self._idle.pop(entry.actor, None)
            if old is not None:
                to_close.append(old.ws)
            while len(self._idle) >= WARM_MAX_GLOBAL:
                oldest_act = min(self._idle, key=lambda k: self._idle[k].last_used_at)
                to_close.append(self._idle.pop(oldest_act).ws)
            self._idle[entry.actor] = entry
        for ws in to_close:
            await self._close_quiet(ws)
        with contextlib.suppress(RuntimeError):
            asyncio.create_task(self._reap_later(WARM_IDLE_TTL_SEC + 0.5))

    async def clear_all(self) -> None:
        async with self._lock:
            entries = list(self._idle.values())
            self._idle.clear()
        for ent in entries:
            await self._close_quiet(ent.ws)


_WARM_POOL = _WarmTranscribePool()
_FALLBACK_ASYNC_CLIENTS: dict[str, httpx.AsyncClient] = {}
_FALLBACK_CLIENT_LOCK = asyncio.Lock()


async def _borrow_fallback_async_client(proxy_url: str | None) -> httpx.AsyncClient:
    key = str(proxy_url or "")
    async with _FALLBACK_CLIENT_LOCK:
        client = _FALLBACK_ASYNC_CLIENTS.get(key)
        if client is not None and not client.is_closed:
            return client
        kw: dict[str, Any] = {
            "timeout": 8.0,
            "limits": httpx.Limits(max_keepalive_connections=4, max_connections=8, keepalive_expiry=90.0),
        }
        if proxy_url:
            kw["proxy"] = proxy_url
        client = httpx.AsyncClient(**kw)
        _FALLBACK_ASYNC_CLIENTS[key] = client
        return client


async def _evict_fallback_async_client(proxy_url: str | None) -> None:
    key = str(proxy_url or "")
    async with _FALLBACK_CLIENT_LOCK:
        client = _FALLBACK_ASYNC_CLIENTS.pop(key, None)
    if client is not None:
        with contextlib.suppress(Exception):
            await client.aclose()


async def _open_upstream_transcribe_ws(
    api_key: str,
    vocab: list[str],
    *,
    actor: str,
    proxy_url: str | None = None,
) -> _WarmEntry:
    from ibkr_engine import gemini_live as _gl

    ws_url = f"{_gl.GEMINI_WS_BASE}?key={api_key}"
    connect_kw: dict[str, Any] = {"max_size": 4 * 1024 * 1024, "open_timeout": UPSTREAM_SETUP_TIMEOUT_SEC}
    if proxy_url:
        connect_kw["proxy"] = proxy_url
    try:
        ws = await websockets.connect(ws_url, **connect_kw)
    except TypeError:
        connect_kw.pop("proxy", None)
        ws = await websockets.connect(ws_url, **connect_kw)

    setup_msg = {
        "setup": {
            "model": TRANSCRIBE_LIVE_MODEL,
            "generationConfig": {"responseModalities": ["TEXT"]},
            "inputAudioTranscription": {"languageCodes": [], "customVocabulary": list(vocab)},
        }
    }
    try:
        await asyncio.wait_for(ws.send(json.dumps(setup_msg, ensure_ascii=False)), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
        await asyncio.wait_for(ws.recv(), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
    except Exception:
        with contextlib.suppress(Exception):
            await ws.close()
        raise
    now = time.monotonic()
    return _WarmEntry(
        ws=ws,
        actor=actor,
        vocab_hash=_vocab_hash(vocab),
        vocab_set=frozenset(t.lower() for t in vocab),
        model=TRANSCRIBE_LIVE_MODEL,
        created_at=now,
        last_used_at=now,
    )


async def transcribe_pcm_fast_fallback(
    pcm_bytes: bytes,
    *,
    engine: Any,
    context: dict[str, Any] | None = None,
    wake_keyword: str = DEFAULT_WAKE_KEYWORD,
    provider: str = "",
) -> dict[str, Any]:
    """上游流式 WS 超时/故障时的热连接池 HTTP 极速兜底（先走 gemini-3.5-transcribe，再回落 Hydrogen）。"""
    allowed, reason = is_cloud_voice_stream_allowed(engine, provider=provider)
    if not allowed:
        return {"ok": False, "text": "", "error": reason}
    if len(pcm_bytes) < MIN_FALLBACK_PCM_BYTES:
        return {"ok": False, "text": "", "error": "录音过短，请重说"}

    from ibkr_engine import gemini_live as _gl

    api_key = _gl.get_gemini_api_key()
    if not api_key:
        return {"ok": False, "text": "", "error": "尚未配置 Gemini API Key"}
    wav_bytes = _pcm16_to_wav_bytes(pcm_bytes)
    prompt_txt = build_stock_voice_lexicon_prompt(engine, context=context, wake_keyword=wake_keyword, transcribe_only=True)
    b64 = base64.b64encode(wav_bytes).decode("ascii")
    proxy_url = _gl._resolve_external_proxy()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{TRANSCRIBE_HTTP_MODEL}:generateContent"
    req_body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt_txt},
                    {"inlineData": {"mimeType": "audio/wav", "data": b64}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 256},
    }
    headers = {"x-goog-api-key": api_key}
    for attempt in range(2):
        client = await _borrow_fallback_async_client(proxy_url)
        try:
            resp = await client.post(url, json=req_body, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                cands = data.get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                raw = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
                clean = normalize_voice_transcript(raw, wake_keyword)
                return {"ok": True, "text": clean, "model": TRANSCRIBE_HTTP_MODEL, "fallback": True}
            if resp.status_code in (404, 429, 503):
                break
            break
        except (httpx.RemoteProtocolError, httpx.ConnectError):
            await _evict_fallback_async_client(proxy_url)
            if attempt == 0:
                continue
            break
        except Exception:
            break

    fb = await transcribe_audio_via_gemini(wav_bytes, content_type="audio/wav", engine=engine, context=context, timeout_sec=8.0)
    if fb.get("ok"):
        return {"ok": True, "text": normalize_voice_transcript(str(fb.get("text") or ""), wake_keyword), "model": fb.get("model"), "fallback": True}
    return fb


@dataclass
class _ActiveTurn:
    turn_id: str
    mode: str
    context: dict[str, Any]
    read_only: bool
    probe_id: str
    allow_cloud_escalate: bool
    provider: str
    session_id: str
    wake_keyword: str
    pcm_buf: bytearray = field(default_factory=bytearray)
    pending_chunks: list[bytes] = field(default_factory=list)
    upstream: _WarmEntry | None = None
    upstream_ready: asyncio.Event = field(default_factory=asyncio.Event)
    final_ready: asyncio.Event = field(default_factory=asyncio.Event)
    upstream_failed: bool = False
    dirty: bool = False
    committed: bool = False
    cancelled: bool = False
    finals: list[str] = field(default_factory=list)
    last_interim: str = ""
    setup_task: asyncio.Task[Any] | None = None
    recv_task: asyncio.Task[Any] | None = None


async def run_voice_transcribe_ws(
    websocket: WebSocket,
    *,
    engine: Any,
    news_service: Any = None,
    ai_broker: Any = None,
    actor: str = "panel",
) -> None:
    """处理 /api/ai/transcribe-ws：流式 16kHz PCM -> 实时字幕 -> <5ms 确定性快车道/升云。"""
    from ibkr_engine import gemini_live as _gl
    from ibkr_engine.voice_local_intent import dispatch_local_fixed_intent

    init_prov = str(websocket.query_params.get("provider") or "").strip().lower()
    allowed0, deny_reason0 = is_cloud_voice_stream_allowed(engine, provider=init_prov)
    if not allowed0:
        await websocket.close(code=4403, reason=deny_reason0[:100])
        return

    await websocket.accept()
    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    wake_kw_default = str((load_wake_config(data_dir) or {}).get("keyword") or DEFAULT_WAKE_KEYWORD)
    active: _ActiveTurn | None = None
    prewarm_tasks: set[asyncio.Task[Any]] = set()
    send_lock = asyncio.Lock()

    async def _send_json(payload: dict[str, Any]) -> None:
        async with send_lock:
            with contextlib.suppress(Exception):
                await websocket.send_text(json.dumps(payload, ensure_ascii=False))

    def _schedule_prewarm(ctx: dict[str, Any], prov: str = "") -> None:
        ok_p, _ = is_cloud_voice_stream_allowed(engine, provider=prov)
        if not ok_p:
            return
        api_key = _gl.get_gemini_api_key()
        if not api_key:
            return
        wake_kw = str((load_wake_config(data_dir) or {}).get("keyword") or wake_kw_default)
        vocab = build_stock_custom_vocabulary(engine, context=ctx, wake_keyword=wake_kw)
        proxy_url = _gl._resolve_external_proxy()

        async def _do_prewarm() -> None:
            try:
                ent = await _open_upstream_transcribe_ws(api_key, vocab, actor=actor, proxy_url=proxy_url)
                await _WARM_POOL.put_clean_idle(ent)
            except Exception as exc:
                log.debug("预热流式转写连接跳过: %s", _gl._redact_live_err(exc, api_key)[:100])

        t = asyncio.create_task(_do_prewarm())
        prewarm_tasks.add(t)
        t.add_done_callback(prewarm_tasks.discard)

    async def _close_turn(turn: _ActiveTurn | None) -> None:
        if turn is None:
            return
        turn.cancelled = True
        for tsk in (turn.setup_task, turn.recv_task):
            if tsk is not None and not tsk.done():
                tsk.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await tsk
        if turn.upstream is not None:
            with contextlib.suppress(Exception):
                await turn.upstream.ws.close()
            turn.upstream = None

    async def _upstream_recv_loop(turn: _ActiveTurn) -> None:
        ws_up = turn.upstream.ws if turn.upstream is not None else None
        if ws_up is None:
            return
        try:
            async for raw in ws_up:
                if turn.cancelled:
                    return
                try:
                    msg = json.loads(raw) if isinstance(raw, (str, bytes, bytearray)) else {}
                except Exception:
                    continue
                if msg.get("goAway"):
                    turn.upstream_failed = True
                    turn.final_ready.set()
                    return
                sc = msg.get("serverContent") or {}
                inter = sc.get("interimInputTranscription")
                if isinstance(inter, dict) and inter.get("text"):
                    clean_i = normalize_voice_transcript(str(inter["text"]), turn.wake_keyword)
                    turn.last_interim = clean_i
                    if clean_i and not turn.committed and not turn.cancelled:
                        await _send_json({"type": "interim", "turn_id": turn.turn_id, "text": clean_i})
                fin = sc.get("inputTranscription")
                if isinstance(fin, dict) and fin.get("text"):
                    turn.finals.append(str(fin["text"]))
                if sc.get("turnComplete") or (turn.committed and turn.finals):
                    turn.final_ready.set()
                    if turn.committed:
                        return
        except asyncio.CancelledError:
            return
        except Exception:
            turn.upstream_failed = True
            turn.final_ready.set()

    async def _start_upstream_for_turn(turn: _ActiveTurn) -> None:
        try:
            api_key = _gl.get_gemini_api_key()
            if not api_key:
                turn.upstream_failed = True
                turn.upstream_ready.set()
                return
            vocab = build_stock_custom_vocabulary(engine, context=turn.context, wake_keyword=turn.wake_keyword)
            vh = _vocab_hash(vocab)
            sym_ctx = str(turn.context.get("symbol") or "").strip().upper()
            ent = await _WARM_POOL.take(actor, vh, context_symbol=sym_ctx)
            warm_hit = ent is not None
            if ent is None:
                proxy_url = _gl._resolve_external_proxy()
                ent = await _open_upstream_transcribe_ws(api_key, vocab, actor=actor, proxy_url=proxy_url)
            if turn.cancelled:
                with contextlib.suppress(Exception):
                    await ent.ws.close()
                return
            turn.upstream = ent
            turn.recv_task = asyncio.create_task(_upstream_recv_loop(turn))
            if turn.pending_chunks:
                chunks = turn.pending_chunks[:]
                turn.pending_chunks.clear()
                for ch in chunks:
                    turn.dirty = True
                    b64 = base64.b64encode(ch).decode("ascii")
                    await ent.ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": b64}}}))
            turn.upstream_ready.set()
            if not turn.cancelled:
                await _send_json({"type": "turn_ready", "turn_id": turn.turn_id, "warm": warm_hit})
        except asyncio.CancelledError:
            return
        except Exception:
            turn.upstream_failed = True
            turn.upstream_ready.set()

    async def _handle_commit(turn: _ActiveTurn, msg: dict[str, Any]) -> None:
        if turn.committed or turn.cancelled:
            return
        turn.committed = True
        ctx = sanitize_ui_context(msg.get("context") if isinstance(msg.get("context"), dict) else turn.context)
        read_only = bool(msg.get("read_only")) if "read_only" in msg else turn.read_only
        probe_id = str(msg.get("probe_id") if "probe_id" in msg else turn.probe_id or "").strip()
        allow_esc = bool(msg.get("allow_cloud_escalate", turn.allow_cloud_escalate))
        mode = str(msg.get("mode") or turn.mode or "dispatch").strip()
        prov = str(msg.get("provider") or turn.provider or "").strip().lower()

        ok_c, deny_c = is_cloud_voice_stream_allowed(engine, provider=prov)
        if not ok_c:
            await _close_turn(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": deny_c, "fatal_only": True})
            return

        raw_final = ""
        used_ws = False
        try:
            await asyncio.wait_for(turn.upstream_ready.wait(), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
        except asyncio.TimeoutError:
            turn.upstream_failed = True

        if not turn.cancelled and not turn.upstream_failed and turn.upstream is not None:
            try:
                if turn.pending_chunks:
                    for ch in turn.pending_chunks:
                        turn.dirty = True
                        b64 = base64.b64encode(ch).decode("ascii")
                        await turn.upstream.ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": b64}}}))
                    turn.pending_chunks.clear()
                await turn.upstream.ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
                await asyncio.wait_for(turn.final_ready.wait(), timeout=UPSTREAM_FINAL_TIMEOUT_SEC)
                if turn.finals and not turn.upstream_failed:
                    raw_final = "".join(turn.finals).strip()
                    used_ws = True
            except Exception:
                turn.upstream_failed = True

        # 一轮一连接：立即关闭本轮上游连接，绝不归还脏连接；若本轮正常走通 WS，异步预热下一条干净连接
        pcm_copy = bytes(turn.pcm_buf)
        was_cancelled = turn.cancelled
        await _close_turn(turn)
        if was_cancelled:
            return
        if used_ws:
            _schedule_prewarm(ctx, prov=prov)

        clean_text = normalize_voice_transcript(raw_final, turn.wake_keyword) if used_ws else ""
        if not used_ws:
            fb = await transcribe_pcm_fast_fallback(
                pcm_copy, engine=engine, context=ctx, wake_keyword=turn.wake_keyword, provider=prov
            )
            if turn.cancelled:
                return
            if not fb.get("ok"):
                if mode == "transcribe_only":
                    await _send_json({"type": "final", "turn_id": turn.turn_id, "ok": False, "text": "", "error": str(fb.get("error") or "转写失败")})
                else:
                    await _send_json({"type": "error", "turn_id": turn.turn_id, "error": str(fb.get("error") or "云端语音识别失败")})
                return
            clean_text = str(fb.get("text") or "").strip()

        if mode == "transcribe_only":
            await _send_json(
                {
                    "type": "final",
                    "turn_id": turn.turn_id,
                    "ok": bool(clean_text),
                    "text": clean_text,
                    "error": "" if clean_text else "未听清有效语音内容，请重说",
                }
            )
            return

        await _send_json({"type": "heard", "turn_id": turn.turn_id, "text": clean_text})
        if not clean_text:
            await _send_json({"type": "fast_done", "turn_id": turn.turn_id, "voice_ctrl": "empty", "heard": ""})
            return
        if not probe_id and is_voice_abort_phrase(clean_text):
            await _send_json({"type": "fast_done", "turn_id": turn.turn_id, "voice_ctrl": "stop", "heard": clean_text})
            return
        if not probe_id and not read_only and is_open_live_phrase(clean_text):
            await _send_json({"type": "fast_done", "turn_id": turn.turn_id, "heard": clean_text, "ui_action": {"live_dialog": "start"}})
            return

        run_id = "vstt_" + secrets.token_hex(8)
        res = await dispatch_local_fixed_intent(
            engine,
            utterance=clean_text,
            context=ctx,
            ai_run_id=run_id,
            allow_cloud_escalate=allow_esc,
            ai_broker=ai_broker,
            news_service=news_service,
            read_only=read_only,
            interactive_probe=True,
            probe_id=probe_id,
            actor=actor,
        )
        if res.get("status") == "escalate_cloud" and allow_esc and not read_only:
            await _send_json({"type": "escalate_cloud", "turn_id": turn.turn_id, "text": clean_text})
            return

        if res.get("ok") and res.get("status") not in {"probe_cancelled"}:
            sid = turn.session_id or ("gm_" + secrets.token_hex(10))
            _gl._persist_ai_turn(
                engine,
                session_id=sid,
                provider="voice-fastlane",
                user_text=clean_text,
                assistant_text=str(res.get("reply") or res.get("message") or ""),
                attachments_meta=[{"kind": "audio", "mime_type": "audio/pcm;rate=16000", "bytes": len(pcm_copy)}],
                tools=[{"tool": str(res.get("status") or "tier0"), "label": "语音快车道"}],
            )
        await _send_json({"type": "fast_done", "turn_id": turn.turn_id, "heard": clean_text, "result": res})

    try:
        while True:
            ev = await websocket.receive()
            if ev.get("type") == "websocket.disconnect":
                break
            raw_bytes = ev.get("bytes")
            if raw_bytes is not None:
                if active is None or active.committed or active.cancelled:
                    continue
                if not raw_bytes or len(raw_bytes) > MAX_PCM_FRAME_BYTES or (len(raw_bytes) & 1) == 1:
                    continue
                if len(active.pcm_buf) + len(raw_bytes) > MAX_TURN_PCM_BYTES:
                    continue
                active.pcm_buf.extend(raw_bytes)
                if active.upstream is not None and not active.upstream_failed:
                    active.dirty = True
                    b64 = base64.b64encode(raw_bytes).decode("ascii")
                    try:
                        await active.upstream.ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": b64}}}))
                    except Exception:
                        active.upstream_failed = True
                elif not active.upstream_failed:
                    active.pending_chunks.append(bytes(raw_bytes))
                continue

            raw_txt = ev.get("text")
            if not raw_txt or len(raw_txt.encode("utf-8")) > MAX_CTRL_FRAME_BYTES:
                continue
            try:
                msg = json.loads(raw_txt)
            except Exception:
                continue
            if not isinstance(msg, dict):
                continue
            mtype = str(msg.get("type") or "").strip().lower()
            if mtype == "prewarm":
                prov = str(msg.get("provider") or init_prov).strip().lower()
                ok_pw, deny_pw = is_cloud_voice_stream_allowed(engine, provider=prov)
                if not ok_pw:
                    await _send_json({"type": "error", "error": deny_pw, "fatal_only": True})
                    continue
                ctx_pw = sanitize_ui_context(msg.get("context") if isinstance(msg.get("context"), dict) else {})
                _schedule_prewarm(ctx_pw, prov=prov)
                await _send_json({"type": "prewarm_ack"})
            elif mtype == "start":
                await _close_turn(active)
                active = None
                prov = str(msg.get("provider") or init_prov).strip().lower()
                ok_st, deny_st = is_cloud_voice_stream_allowed(engine, provider=prov)
                tid_str = str(msg.get("turn_id") or secrets.token_hex(6)).strip()[:48]
                if not ok_st:
                    await _send_json({"type": "error", "turn_id": tid_str, "error": deny_st, "fatal_only": True})
                    continue
                wake_kw = str((load_wake_config(data_dir) or {}).get("keyword") or wake_kw_default)
                active = _ActiveTurn(
                    turn_id=tid_str,
                    mode=str(msg.get("mode") or "dispatch").strip(),
                    context=sanitize_ui_context(msg.get("context") if isinstance(msg.get("context"), dict) else {}),
                    read_only=bool(msg.get("read_only")),
                    probe_id=str(msg.get("probe_id") or "").strip(),
                    allow_cloud_escalate=msg.get("allow_cloud_escalate", True) is not False,
                    provider=prov,
                    session_id=str(msg.get("session_id") or "").strip(),
                    wake_keyword=wake_kw,
                )
                active.setup_task = asyncio.create_task(_start_upstream_for_turn(active))
            elif mtype == "commit":
                req_tid = str(msg.get("turn_id") or "").strip()
                if active is None or (req_tid and active.turn_id != req_tid):
                    continue
                cur_turn = active
                active = None
                await _handle_commit(cur_turn, msg)
            elif mtype == "cancel":
                req_tid = str(msg.get("turn_id") or "").strip()
                if active is not None and (not req_tid or active.turn_id == req_tid):
                    await _close_turn(active)
                    active = None
    except WebSocketDisconnect:
        pass
    finally:
        await _close_turn(active)
        for pt in list(prewarm_tasks):
            if not pt.done():
                pt.cancel()
