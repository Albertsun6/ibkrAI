"""流式股票专有词转写（Gemini 3.5 Transcribe Live）与本地 <5ms 确定性快车道桥接（ADR-0030）。

安全红线：
1. 物理隔离任何发单模块（绝不导入交易报单模块）。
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

TRANSCRIBE_LIVE_MODEL = "models/gemini-transcribe-live-1"
TRANSCRIBE_LIVE_FALLBACK_MODEL = "models/gemini-3.5-transcribe-live"
TRANSCRIBE_HTTP_MODEL = "gemini-transcribe-1"
WARM_IDLE_TTL_SEC = 75.0
WARM_MAX_AGE_SEC = 480.0
WARM_MAX_GLOBAL = 2
UPSTREAM_SETUP_TIMEOUT_SEC = 3.5
UPSTREAM_FINAL_TIMEOUT_SEC = 2.2
UPSTREAM_PREFINAL_GRACE_SEC = 0.35
MAX_TURN_PCM_BYTES = 640_000  # 20s @ 16kHz 16-bit mono
MAX_PCM_FRAME_BYTES = 32_768
MAX_CTRL_FRAME_BYTES = 16_384
MIN_FALLBACK_PCM_BYTES = 1_600  # 50ms
TURN_DEDUP_TTL_SEC = 120.0
TURN_DEDUP_MAX = 256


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
        self._idle: dict[str, _WarmEntry] = {}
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

    async def _reap_later(self, delay_sec: float) -> None:
        await asyncio.sleep(delay_sec)
        now = time.monotonic()
        async with self._lock:
            to_close = await self._prune_locked(now)
        for ws in to_close:
            await self._close_quiet(ws)

    async def take(self, actor: str, vocab_hash: str, *, context_symbol: str = "") -> _WarmEntry | None:
        now = time.monotonic()
        to_close: list[Any] = []
        chosen: _WarmEntry | None = None
        async with self._lock:
            to_close.extend(await self._prune_locked(now))
            ent = self._idle.pop(actor, None)
            if ent is not None:
                sym_ok = (not context_symbol) or (context_symbol.lower() in ent.vocab_set)
                if ent.vocab_hash == vocab_hash and sym_ok and ent.model in {TRANSCRIBE_LIVE_MODEL, TRANSCRIBE_LIVE_FALLBACK_MODEL}:
                    chosen = ent
                else:
                    to_close.append(ent.ws)
        for ws in to_close:
            await self._close_quiet(ws)
        return chosen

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


class _TurnDedupStore:
    """按 (actor, turn_id) 原子互斥登记处理中与已完结状态，防止跨连接重复提交派发。"""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    def _prune_locked(self, now: float) -> None:
        for k, v in list(self._items.items()):
            if (now - float(v.get("ts") or 0.0)) > TURN_DEDUP_TTL_SEC:
                self._items.pop(k, None)
        while len(self._items) > TURN_DEDUP_MAX:
            oldest = min(self._items, key=lambda kk: float(self._items[kk].get("ts") or 0.0))
            self._items.pop(oldest, None)

    async def claim(self, actor: str, turn_id: str) -> tuple[str, dict[str, Any] | None]:
        key = (actor, turn_id)
        now = time.monotonic()
        async with self._lock:
            self._prune_locked(now)
            cur = self._items.get(key)
            if cur is not None:
                return str(cur["state"]), cur.get("payload")
            self._items[key] = {"state": "in_progress", "ts": now, "payload": None}
            return "claimed", None

    async def finish(self, actor: str, turn_id: str, payload: dict[str, Any] | None) -> None:
        key = (actor, turn_id)
        now = time.monotonic()
        async with self._lock:
            self._prune_locked(now)
            if payload is None:
                self._items.pop(key, None)
            else:
                self._items[key] = {"state": "done", "ts": now, "payload": dict(payload)}

    async def clear(self) -> None:
        async with self._lock:
            self._items.clear()


_WARM_POOL = _WarmTranscribePool()
_TURN_DEDUP = _TurnDedupStore()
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


async def _evict_fallback_async_client(proxy_url: str | None, failed_client: httpx.AsyncClient | None = None) -> None:
    key = str(proxy_url or "")
    async with _FALLBACK_CLIENT_LOCK:
        cur = _FALLBACK_ASYNC_CLIENTS.get(key)
        if cur is not None and (failed_client is None or cur is failed_client):
            _FALLBACK_ASYNC_CLIENTS.pop(key, None)


async def _open_upstream_transcribe_ws(
    api_key: str,
    vocab: list[str],
    *,
    actor: str,
    proxy_url: str | None = None,
) -> _WarmEntry:
    from ibkr_engine import gemini_live as _gl

    ws_url = f"{_gl.GEMINI_WS_BASE}?key={api_key}"
    models_to_try = [TRANSCRIBE_LIVE_MODEL]
    if TRANSCRIBE_LIVE_FALLBACK_MODEL and TRANSCRIBE_LIVE_FALLBACK_MODEL != TRANSCRIBE_LIVE_MODEL:
        models_to_try.append(TRANSCRIBE_LIVE_FALLBACK_MODEL)

    last_exc: BaseException | None = None
    for idx, model_name in enumerate(models_to_try):
        connect_kw: dict[str, Any] = {"max_size": 4 * 1024 * 1024, "open_timeout": UPSTREAM_SETUP_TIMEOUT_SEC}
        if proxy_url:
            connect_kw["proxy"] = proxy_url
        try:
            try:
                ws = await websockets.connect(ws_url, **connect_kw)
            except TypeError:
                connect_kw.pop("proxy", None)
                ws = await websockets.connect(ws_url, **connect_kw)
        except Exception as exc:
            last_exc = exc
            break

        setup_msg = {
            "setup": {
                "model": model_name,
                "generationConfig": {"responseModalities": ["TEXT"]},
                # 保持默认 VERBATIM 模式：官方 SMART 模式默认启用 Voice Editing，会把「取消/清空」口令当成清空缓冲区并改写原话否定安全门
                "inputAudioTranscription": {"languageCodes": [], "customVocabulary": list(vocab)[:96]},
            }
        }
        try:
            await asyncio.wait_for(ws.send(json.dumps(setup_msg, ensure_ascii=False)), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
            await asyncio.wait_for(ws.recv(), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
            now = time.monotonic()
            return _WarmEntry(
                ws=ws,
                actor=actor,
                vocab_hash=_vocab_hash(vocab),
                vocab_set=frozenset(t.lower() for t in vocab),
                model=model_name,
                created_at=now,
                last_used_at=now,
            )
        except BaseException as exc:
            with contextlib.suppress(Exception):
                await ws.close()
            if isinstance(exc, asyncio.CancelledError):
                raise
            last_exc = exc
            if idx + 1 < len(models_to_try):
                log.debug("主转写模型 %s 建连失败，回退兼容模型: %s", model_name, _gl._redact_live_err(exc, api_key)[:100])
                continue
            raise
    assert last_exc is not None
    raise last_exc


async def transcribe_pcm_fast_fallback(
    pcm_bytes: bytes,
    *,
    engine: Any,
    context: dict[str, Any] | None = None,
    wake_keyword: str = DEFAULT_WAKE_KEYWORD,
    provider: str = "",
) -> dict[str, Any]:
    """上游流式 WS 超时/故障时的热连接池 HTTP 极速兜底（先走 gemini-transcribe-1，再回落 Hydrogen）。"""
    allowed, reason = is_cloud_voice_stream_allowed(engine, provider=provider)
    if not allowed:
        return {"ok": False, "text": "", "error": reason, "auth_denied": True}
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
        ok_a, deny_a = is_cloud_voice_stream_allowed(engine, provider=provider)
        if not ok_a:
            return {"ok": False, "text": "", "error": deny_a, "auth_denied": True}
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
            await _evict_fallback_async_client(proxy_url, failed_client=client)
            if attempt == 0:
                continue
            break
        except Exception:
            break

    ok_b, deny_b = is_cloud_voice_stream_allowed(engine, provider=provider)
    if not ok_b:
        return {"ok": False, "text": "", "error": deny_b, "auth_denied": True}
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
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    upstream_ready: asyncio.Event = field(default_factory=asyncio.Event)
    final_ready: asyncio.Event = field(default_factory=asyncio.Event)
    upstream_failed: bool = False
    upstream_closed: bool = False
    dirty: bool = False
    committed: bool = False
    audio_stream_ended: bool = False
    in_voice_activity: bool = False
    saw_segment_complete: bool = False
    sent_audio_bytes: int = 0
    last_complete_sent_bytes: int = -1
    user_cancelled: bool = False
    corrupted_reason: str = ""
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
    inflight_commits: dict[str, tuple[_ActiveTurn, asyncio.Task[Any]]] = {}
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
        vocab = build_stock_custom_vocabulary(engine, context=ctx, wake_keyword=wake_kw, max_terms=96)
        proxy_url = _gl._resolve_external_proxy()

        async def _do_prewarm() -> None:
            try:
                ok_inner, _ = is_cloud_voice_stream_allowed(engine, provider=prov)
                if not ok_inner:
                    return
                ent = await _open_upstream_transcribe_ws(api_key, vocab, actor=actor, proxy_url=proxy_url)
                await _WARM_POOL.put_clean_idle(ent)
            except Exception as exc:
                log.debug("预热流式转写连接跳过: %s", _gl._redact_live_err(exc, api_key)[:100])

        t = asyncio.create_task(_do_prewarm())
        prewarm_tasks.add(t)
        t.add_done_callback(prewarm_tasks.discard)

    async def _close_turn_upstream(turn: _ActiveTurn | None) -> None:
        """仅释放上游 WS 与读写协程，绝不篡改 turn.user_cancelled 状态（B-F1/C-F1）。"""
        if turn is None:
            return
        turn.upstream_closed = True
        for tsk in (turn.setup_task, turn.recv_task):
            if tsk is not None and not tsk.done():
                tsk.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await tsk
        if turn.upstream is not None:
            ws_ref = turn.upstream.ws
            turn.upstream = None
            with contextlib.suppress(Exception):
                await ws_ref.close()

    async def _cancel_turn(turn: _ActiveTurn | None) -> None:
        if turn is None:
            return
        turn.user_cancelled = True
        await _close_turn_upstream(turn)

    async def _upstream_recv_loop(turn: _ActiveTurn, ws_up: Any) -> None:
        try:
            async for raw in ws_up:
                if turn.user_cancelled or turn.upstream_closed:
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
                va = msg.get("voiceActivity") or {}
                va_type = str(va.get("type") or "").strip().upper() if isinstance(va, dict) else ""
                if va_type == "ACTIVITY_START":
                    turn.in_voice_activity = True
                    turn.saw_segment_complete = False
                elif va_type == "ACTIVITY_END":
                    turn.in_voice_activity = False
                inter = sc.get("interimInputTranscription")
                if isinstance(inter, dict) and inter.get("text"):
                    clean_i = normalize_voice_transcript(str(inter["text"]), turn.wake_keyword)
                    turn.last_interim = clean_i
                    if clean_i and not turn.committed and not turn.user_cancelled:
                        await _send_json({"type": "interim", "turn_id": turn.turn_id, "text": clean_i})
                fin = sc.get("inputTranscription")
                if isinstance(fin, dict) and fin.get("text"):
                    turn.finals.append(str(fin["text"]))
                # 区分语音活动结束(ACTIVITY_END)与转写生成完结(generationComplete/turnComplete/finished)，防止 ACTIVITY_END 先于最终文本到达时早退截断
                fin_done = bool(isinstance(fin, dict) and fin.get("finished") is True)
                seg_done = bool(sc.get("turnComplete") or sc.get("generationComplete") or fin_done)
                if seg_done and turn.finals:
                    turn.saw_segment_complete = True
                    turn.last_complete_sent_bytes = turn.sent_audio_bytes
                if turn.audio_stream_ended and seg_done:
                    turn.final_ready.set()
                    return
        except asyncio.CancelledError:
            return
        except Exception:
            turn.upstream_failed = True
            turn.final_ready.set()

    async def _start_upstream_for_turn(turn: _ActiveTurn) -> None:
        ent: _WarmEntry | None = None
        try:
            ok_u, deny_u = is_cloud_voice_stream_allowed(engine, provider=turn.provider)
            if not ok_u:
                turn.upstream_failed = True
                turn.corrupted_reason = deny_u
                turn.upstream_ready.set()
                return
            api_key = _gl.get_gemini_api_key()
            if not api_key:
                turn.upstream_failed = True
                turn.upstream_ready.set()
                return
            vocab = build_stock_custom_vocabulary(engine, context=turn.context, wake_keyword=turn.wake_keyword, max_terms=96)
            vh = _vocab_hash(vocab)
            sym_ctx = str(turn.context.get("symbol") or "").strip().upper()
            ent = await _WARM_POOL.take(actor, vh, context_symbol=sym_ctx)
            warm_hit = ent is not None
            if ent is None:
                proxy_url = _gl._resolve_external_proxy()
                ent = await _open_upstream_transcribe_ws(api_key, vocab, actor=actor, proxy_url=proxy_url)
            if turn.user_cancelled or turn.upstream_closed or turn.corrupted_reason:
                with contextlib.suppress(Exception):
                    await ent.ws.close()
                return
            # C-F3：在 send_lock 内先用局部变量按严格 FIFO 冲刷积压帧，全部冲完后再暴露 turn.upstream
            turn.recv_task = asyncio.create_task(_upstream_recv_loop(turn, ent.ws))
            async with turn.send_lock:
                while turn.pending_chunks:
                    ok_f, deny_f = is_cloud_voice_stream_allowed(engine, provider=turn.provider)
                    if not ok_f:
                        turn.corrupted_reason = deny_f
                        turn.upstream_failed = True
                        with contextlib.suppress(Exception):
                            await ent.ws.close()
                        turn.upstream_ready.set()
                        return
                    ch = turn.pending_chunks.pop(0)
                    turn.dirty = True
                    turn.sent_audio_bytes += len(ch)
                    turn.saw_segment_complete = False
                    b64 = base64.b64encode(ch).decode("ascii")
                    await ent.ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": b64}}}))
                turn.upstream = ent
                ent = None
            turn.upstream_ready.set()
            if not turn.user_cancelled and not turn.upstream_closed:
                await _send_json({"type": "turn_ready", "turn_id": turn.turn_id, "warm": warm_hit})
        except BaseException:
            if ent is not None:
                with contextlib.suppress(Exception):
                    await ent.ws.close()
            turn.upstream_failed = True
            turn.upstream_ready.set()
            if isinstance(asyncio.current_task(), asyncio.Task) and asyncio.current_task().cancelling():
                raise

    async def _handle_commit(turn: _ActiveTurn, msg: dict[str, Any]) -> None:
        if turn.committed or turn.user_cancelled:
            return
        turn.committed = True

        # B-F7：以 start 冻结上下文与权限为上限，严禁 commit 阶段篡改标的/追问 ID 或放宽只读/升云权限
        commit_ctx = sanitize_ui_context(msg.get("context") if isinstance(msg.get("context"), dict) else turn.context)
        start_sym = str(turn.context.get("symbol") or "").strip().upper()
        commit_sym = str(commit_ctx.get("symbol") or "").strip().upper()
        if start_sym and commit_sym and start_sym != commit_sym:
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": "提交标的与录音起始标的不一致，已安全拦截", "fatal_only": True})
            return
        commit_probe = str(msg.get("probe_id") if "probe_id" in msg else turn.probe_id or "").strip()
        if commit_probe != turn.probe_id:
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": "追问会话标识与起始轮次不一致，已安全拦截", "fatal_only": True})
            return
        if "read_only" in msg and turn.read_only and not bool(msg.get("read_only")):
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": "禁止在提交阶段放宽只读追问权限", "fatal_only": True})
            return
        read_only = bool(turn.read_only or msg.get("read_only"))
        allow_esc = bool(turn.allow_cloud_escalate and not read_only and (msg.get("allow_cloud_escalate", True) is not False))
        mode = msg.get("mode") if msg.get("mode") in {"dispatch", "transcribe_only"} else turn.mode  # 说完才定：点「发送」还是「填入」
        prov = turn.provider
        ctx = turn.context

        if turn.corrupted_reason:
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": turn.corrupted_reason, "fatal_only": True})
            return

        ok_c, deny_c = is_cloud_voice_stream_allowed(engine, provider=prov)
        if not ok_c:
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": deny_c, "fatal_only": True})
            return

        # B-F12：跨连接/同连接按 (actor, turn_id) 原子去重
        claim_st, cached_payload = await _TURN_DEDUP.claim(actor, turn.turn_id)
        if claim_st == "done" and cached_payload is not None:
            await _close_turn_upstream(turn)
            await _send_json(cached_payload)
            return
        if claim_st == "in_progress":
            await _close_turn_upstream(turn)
            await _send_json({"type": "error", "turn_id": turn.turn_id, "error": "该轮语音指令正在处理中，请勿重复提交", "fatal_only": True})
            return

        async def _emit_terminal(payload: dict[str, Any], *, cache: bool = True) -> None:
            await _TURN_DEDUP.finish(actor, turn.turn_id, payload if cache else None)
            if not turn.user_cancelled:
                await _send_json(payload)

        try:
            raw_final = ""
            used_ws = False
            try:
                await asyncio.wait_for(turn.upstream_ready.wait(), timeout=UPSTREAM_SETUP_TIMEOUT_SEC)
            except asyncio.TimeoutError:
                turn.upstream_failed = True

            if not turn.user_cancelled and not turn.upstream_failed and turn.upstream is not None:
                try:
                    flushed_tail = False
                    async with turn.send_lock:
                        if turn.pending_chunks:
                            flushed_tail = True
                            turn.saw_segment_complete = False
                        while turn.pending_chunks:
                            ch = turn.pending_chunks.pop(0)
                            turn.dirty = True
                            turn.sent_audio_bytes += len(ch)
                            b64 = base64.b64encode(ch).decode("ascii")
                            await turn.upstream.ws.send(json.dumps({"realtimeInput": {"audio": {"mimeType": "audio/pcm;rate=16000", "data": b64}}}))
                        turn.audio_stream_ended = True
                        await turn.upstream.ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
                    prefinalized = bool(
                        turn.finals
                        and turn.saw_segment_complete
                        and not turn.in_voice_activity
                        and not flushed_tail
                        and turn.last_complete_sent_bytes == turn.sent_audio_bytes
                    )
                    wait_sec = UPSTREAM_PREFINAL_GRACE_SEC if prefinalized else UPSTREAM_FINAL_TIMEOUT_SEC
                    try:
                        await asyncio.wait_for(turn.final_ready.wait(), timeout=wait_sec)
                    except asyncio.TimeoutError:
                        # 仅当 commit 前已完结且覆盖全部已发送音频字节时保留 turn.finals；否则回退完整录音 HTTP 转写防半句截断
                        if not (prefinalized and not turn.in_voice_activity and turn.last_complete_sent_bytes == turn.sent_audio_bytes):
                            turn.upstream_failed = True
                    if turn.finals and not turn.upstream_failed:
                        raw_final = "".join(turn.finals).strip()
                        used_ws = True
                except Exception:
                    turn.upstream_failed = True

            pcm_copy = bytes(turn.pcm_buf)
            await _close_turn_upstream(turn)
            if turn.user_cancelled:
                await _TURN_DEDUP.finish(actor, turn.turn_id, None)
                return
            if used_ws:
                _schedule_prewarm(ctx, prov=prov)

            clean_text = normalize_voice_transcript(raw_final, turn.wake_keyword) if used_ws else ""
            if not used_ws:
                fb = await transcribe_pcm_fast_fallback(
                    pcm_copy, engine=engine, context=ctx, wake_keyword=turn.wake_keyword, provider=prov
                )
                if turn.user_cancelled:
                    await _TURN_DEDUP.finish(actor, turn.turn_id, None)
                    return
                if not fb.get("ok"):
                    err_txt = str(fb.get("error") or "云端语音识别失败")
                    if mode == "transcribe_only":
                        await _emit_terminal({"type": "final", "turn_id": turn.turn_id, "ok": False, "text": "", "error": err_txt}, cache=False)
                    else:
                        await _emit_terminal({"type": "error", "turn_id": turn.turn_id, "error": err_txt, "fatal_only": bool(fb.get("auth_denied"))}, cache=False)
                    return
                clean_text = str(fb.get("text") or "").strip()

            if turn.user_cancelled:
                await _TURN_DEDUP.finish(actor, turn.turn_id, None)
                return

            if mode == "transcribe_only":
                await _emit_terminal(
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
                await _emit_terminal({"type": "fast_done", "turn_id": turn.turn_id, "voice_ctrl": "empty", "heard": ""})
                return
            if not turn.probe_id and is_voice_abort_phrase(clean_text):
                await _emit_terminal({"type": "fast_done", "turn_id": turn.turn_id, "voice_ctrl": "stop", "heard": clean_text})
                return
            if not turn.probe_id and not read_only and is_open_live_phrase(clean_text):
                await _emit_terminal({"type": "fast_done", "turn_id": turn.turn_id, "heard": clean_text, "ui_action": {"live_dialog": "start"}})
                return

            if turn.user_cancelled:
                await _TURN_DEDUP.finish(actor, turn.turn_id, None)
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
                probe_id=turn.probe_id,
                actor=actor,
                provider=prov,
            )
            if turn.user_cancelled:
                await _TURN_DEDUP.finish(actor, turn.turn_id, None)
                return
            if res.get("status") == "ignored" and res.get("voice_ctrl") == "empty":
                await _emit_terminal({"type": "fast_done", "turn_id": turn.turn_id, "voice_ctrl": "empty", "heard": clean_text})
                return
            if res.get("status") == "escalate_cloud" and allow_esc and not read_only:
                await _emit_terminal({"type": "escalate_cloud", "turn_id": turn.turn_id, "text": str(res.get("utterance") or clean_text)})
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
            await _emit_terminal({"type": "fast_done", "turn_id": turn.turn_id, "heard": clean_text, "result": res})
        except asyncio.CancelledError:
            await _close_turn_upstream(turn)
            await _TURN_DEDUP.finish(actor, turn.turn_id, None)
            raise
        except Exception as exc:
            await _close_turn_upstream(turn)
            await _TURN_DEDUP.finish(actor, turn.turn_id, None)
            log.warning("流式语音快车道提交异常: %s", exc)
            if not turn.user_cancelled:
                await _send_json({"type": "error", "turn_id": turn.turn_id, "error": "语音指令处理异常，请重试"})

    try:
        while True:
            ev = await websocket.receive()
            if ev.get("type") == "websocket.disconnect":
                break
            raw_bytes = ev.get("bytes")
            if raw_bytes is not None:
                if active is None or active.committed or active.user_cancelled or active.corrupted_reason:
                    continue
                # B-F9：帧损坏或超长时立即作废整轮，严禁静默丢尾段导致残缺指令下单
                if not raw_bytes or len(raw_bytes) > MAX_PCM_FRAME_BYTES or (len(raw_bytes) & 1) == 1:
                    active.corrupted_reason = "录音音频帧异常，已安全中止本次指令"
                    await _close_turn_upstream(active)
                    continue
                if len(active.pcm_buf) + len(raw_bytes) > MAX_TURN_PCM_BYTES:
                    active.corrupted_reason = "录音超过 20 秒上限，已安全中止本次指令，请精简重说"
                    await _close_turn_upstream(active)
                    continue
                # B-F6：发送 PCM 前实时校验云端授权，撤销后立即中断外发
                ok_pcm, deny_pcm = is_cloud_voice_stream_allowed(engine, provider=active.provider)
                if not ok_pcm:
                    active.corrupted_reason = deny_pcm
                    await _close_turn_upstream(active)
                    await _send_json({"type": "error", "turn_id": active.turn_id, "error": deny_pcm, "fatal_only": True})
                    continue
                active.pcm_buf.extend(raw_bytes)
                if active.upstream is not None and not active.upstream_failed:
                    async with active.send_lock:
                        if active.upstream is not None and not active.upstream_failed:
                            active.dirty = True
                            active.sent_audio_bytes += len(raw_bytes)
                            active.saw_segment_complete = False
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
                await _cancel_turn(active)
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
                    allow_cloud_escalate=bool(msg.get("allow_cloud_escalate", True) is not False and not msg.get("read_only")),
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
                # B-F3 / C-F4：commit 异步执行并纳入 inflight_commits 跟踪，接收循环持续响应 cancel 与断连
                c_task = asyncio.create_task(_handle_commit(cur_turn, msg))
                inflight_commits[cur_turn.turn_id] = (cur_turn, c_task)
                c_task.add_done_callback(lambda _t, k=cur_turn.turn_id: inflight_commits.pop(k, None))
            elif mtype == "cancel":
                req_tid = str(msg.get("turn_id") or "").strip()
                if active is not None and (not req_tid or active.turn_id == req_tid):
                    await _cancel_turn(active)
                    active = None
                for k_tid, (c_turn, c_tsk) in list(inflight_commits.items()):
                    if not req_tid or k_tid == req_tid:
                        c_turn.user_cancelled = True
                        if not c_tsk.done():
                            c_tsk.cancel()
                        await _close_turn_upstream(c_turn)
    except WebSocketDisconnect:
        pass
    finally:
        await _cancel_turn(active)
        for _k, (c_turn, c_tsk) in list(inflight_commits.items()):
            c_turn.user_cancelled = True
            if not c_tsk.done():
                c_tsk.cancel()
            await _close_turn_upstream(c_turn)
        for pt in list(prewarm_tasks):
            if not pt.done():
                pt.cancel()
