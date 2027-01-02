"""Google AI Studio · Gemini Live 1（Live Interactions API v1beta）全双工桥接与单活跃页签预连管理。

核心契约（ADR-0046）：
1. 默认协议为 `interactions`（`gemini-live-1`，`store=False`）；设置 `IBKR_ENGINE_GEMINI_LIVE_PROTOCOL=bidi` 可一键回退旧 `BidiGenerateContent`。
2. `standby`（待命态）与 `active`（激活态）严格隔离：
   - 待命态仅放行控制白名单（`activate`、`standby`、`ping`、`close`），物理拦截一切上行音频/文本/上下文帧，0 音频 Token 消耗；
   - 每次 `activate` 分配独立 `activation_gen` 与 `run_id`，工具执行前与结果投递前均校验代次与激活态，杜绝挂断后的迟到回调污染下一次会话。
3. 服务端原子租约 `LiveLeaseRegistry`：
   - 严格统计 `connecting|standby|activating|active|closing` 全状态直至上游 WS 真实关闭；
   - 同用户最多 1 条 `standby` 预连，新 `standby` 或 `active` 到来时原子顶替旧 `standby` 并通过 `close_cb` 发送 `interaction.complete` 销毁上游会话；旧连接退出核对 `lease_id`，绝不误释放新租约。
4. 工具幂等与生命周期：
   - 以 `(interaction_id, call_id)` 缓存工具执行态（`in_flight` / `done`），`requires_reconnection` 续连只重放已完成结果，绝不重放未知副作用工具；
   - 单会话自首次激活超 30 分钟且回落 `standby` 时主动 `interaction.complete` 并重建干净 `interaction_id`，抑制历史音频复利膨胀。
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections import deque
import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx
import websockets
from starlette.websockets import WebSocketDisconnect

from ibkr_engine.ai_tools_core import build_system_prompt, format_context_banner
from ibkr_engine.gemini_history import LIVE_END_SESSION_TOOL_NAME
from ibkr_engine.gemini_live_policy import ClaimGuard, live_stock_directory
from ibkr_engine.mcp_readonly import PURE_UI_TOOL_NAMES

log = logging.getLogger("ibkr_engine.gemini_live_interactions")

INTERACTIONS_REST_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
INTERACTIONS_WS_URL = "wss://generativelanguage.googleapis.com/v1beta/interactions/live"
DEFAULT_INTERACTIONS_MODEL = "gemini-live-1"
DEFAULT_VOICE_NAME = "Fola"
DEFAULT_VOICE_LANG = "zh-CN"

LIVE_INPUT_SAMPLE_RATE = 16000
LIVE_OUTPUT_SAMPLE_RATE = 24000
LIVE_MAX_PCM_CHUNK_BYTES = 65536
LIVE_MAX_TEXT_FRAME_BYTES = 262144
LIVE_AUDIO_RATE_BYTES_PER_SEC = 131072.0
LIVE_AUDIO_BURST_BYTES = 196608.0
LIVE_CONTROL_RATE_PER_SEC = 20.0
LIVE_CONTROL_BURST = 40.0
LIVE_MAX_CONCURRENT_TOOLS = 4
ROTATE_AFTER_ACTIVE_SEC = 1800.0
RECONNECT_WINDOW_SEC = 3500.0
MAX_RECONNECT_ATTEMPTS = 2


def live_protocol_mode() -> str:
    raw = str(os.environ.get("IBKR_ENGINE_GEMINI_LIVE_PROTOCOL") or "").strip().lower()
    if raw in {"bidi", "legacy", "v1"}:
        return "bidi"
    return "interactions"


def use_live_interactions_protocol() -> bool:
    return live_protocol_mode() == "interactions"


def _is_leading_zero_pcm(pcm: bytes) -> bool:
    """过滤 Live API 前导 <=4 字节全零 PCM 块，防止重采样或首字指标抖动。"""
    return len(pcm) <= 4 and all(b == 0 for b in pcm)


def build_interactions_tools(declarations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把内部 FunctionDeclaration 列表转换为 Live Interactions API 要求的 tools 格式。"""
    out: list[dict[str, Any]] = []
    for decl in declarations:
        if not isinstance(decl, dict) or not decl.get("name"):
            continue
        item: dict[str, Any] = {
            "type": "function",
            "name": str(decl["name"]),
            "description": str(decl.get("description") or ""),
        }
        if isinstance(decl.get("parameters"), dict):
            item["parameters"] = decl["parameters"]
        out.append(item)
    return out


@dataclass
class LiveLease:
    lease_id: str
    session_id: str
    actor: str
    state: str  # connecting | standby | activating | active | closing
    target_mode: str = "active"  # standby | active
    activation_gen: int = 0
    created_at: float = field(default_factory=time.monotonic)
    close_cb: Callable[[bool], Any] | None = None


class LiveLeaseRegistry:
    """服务端原子 Live 租约表：统一管理并发配额、单 standby 驱逐与真实上游回收。"""

    def __init__(self, *, max_per_actor_active: int = 2, max_global: int = 4) -> None:
        self._lock = threading.Lock()
        self._leases: dict[str, LiveLease] = {}
        self.max_per_actor_active = max_per_actor_active
        self.max_global = max_global

    def _is_standby_slot(self, ls: LiveLease) -> bool:
        return ls.state == "standby" or (ls.state == "connecting" and ls.target_mode == "standby")

    def _evict_candidates_locked(self, actor: str, *, need_global_slot: bool, exclude_lease_id: str = "") -> list[LiveLease]:
        evict: list[LiveLease] = []
        # 同 actor 仅允许 1 条 standby（含握手中的 standby 目标租约）
        for ls in self._leases.values():
            if ls.lease_id == exclude_lease_id:
                continue
            if ls.actor == actor and self._is_standby_slot(ls):
                ls.state = "closing"
                evict.append(ls)
        active_cnt = sum(1 for ls in self._leases.values() if ls.state != "closing")
        if need_global_slot and active_cnt >= self.max_global:
            standbys = sorted(
                (ls for ls in self._leases.values() if ls.lease_id != exclude_lease_id and self._is_standby_slot(ls)),
                key=lambda x: x.created_at,
            )
            if standbys:
                standbys[0].state = "closing"
                evict.append(standbys[0])
        return evict

    def acquire(
        self,
        session_id: str,
        *,
        actor: str,
        initial_mode: str,
        close_cb: Callable[[bool], Any] | None = None,
    ) -> tuple[LiveLease | None, str, list[Callable[[bool], Any]]]:
        who = str(actor or "panel").strip() or "panel"
        mode = "standby" if initial_mode == "standby" else "active"
        callbacks: list[Callable[[bool], Any]] = []
        with self._lock:
            evicted = self._evict_candidates_locked(who, need_global_slot=True)
            for ls in evicted:
                if callable(ls.close_cb):
                    callbacks.append(ls.close_cb)

            active_live = [ls for ls in self._leases.values() if ls.state != "closing"]
            if len(active_live) >= self.max_global:
                return None, f"实时语音全局并发连接已达上限（最多 {self.max_global} 路）", callbacks

            if mode == "active":
                actor_active = sum(
                    1
                    for ls in active_live
                    if ls.actor == who and (ls.state in {"activating", "active"} or (ls.state == "connecting" and ls.target_mode == "active"))
                )
                if actor_active >= self.max_per_actor_active:
                    return None, f"当前用户实时语音连接已达上限（最多 {self.max_per_actor_active} 路）", callbacks

            lease = LiveLease(
                lease_id="ls_" + secrets.token_hex(8),
                session_id=session_id,
                actor=who,
                state="connecting",
                target_mode=mode,
                close_cb=close_cb,
            )
            self._leases[lease.lease_id] = lease
            return lease, "", callbacks

    def set_close_cb(self, lease_id: str, close_cb: Callable[[bool], Any]) -> None:
        with self._lock:
            ls = self._leases.get(lease_id)
            if ls is not None:
                ls.close_cb = close_cb

    def mark_state(self, lease_id: str, new_state: str) -> tuple[bool, int, list[Callable[[bool], Any]]]:
        """原子状态切换；仅允许当前未进入 closing 的所有者转换。转入 standby 时同时驱逐同用户其他 standby。"""
        callbacks: list[Callable[[bool], Any]] = []
        with self._lock:
            ls = self._leases.get(lease_id)
            if ls is None or (ls.state == "closing" and new_state != "closing"):
                return False, 0, callbacks
            if new_state == "active":
                actor_active = sum(
                    1
                    for other in self._leases.values()
                    if other.lease_id != lease_id
                    and other.actor == ls.actor
                    and other.state in {"activating", "active"}
                )
                if actor_active >= self.max_per_actor_active:
                    return False, ls.activation_gen, callbacks
                ls.activation_gen += 1
                ls.target_mode = "active"
            elif new_state == "standby":
                evicted = self._evict_candidates_locked(ls.actor, need_global_slot=False, exclude_lease_id=lease_id)
                for ev_ls in evicted:
                    if callable(ev_ls.close_cb):
                        callbacks.append(ev_ls.close_cb)
                if ls.state in {"activating", "active"}:
                    ls.activation_gen += 1
                ls.target_mode = "standby"
            ls.state = new_state
            return True, ls.activation_gen, callbacks

    def current_gen(self, lease_id: str) -> tuple[str, int]:
        with self._lock:
            ls = self._leases.get(lease_id)
            if ls is None:
                return "closing", -1
            return ls.state, ls.activation_gen

    def release(self, lease_id: str) -> None:
        with self._lock:
            self._leases.pop(lease_id, None)

    def snapshot_counts(self) -> dict[str, int]:
        with self._lock:
            out: dict[str, int] = {"total": len(self._leases)}
            for ls in self._leases.values():
                out[ls.state] = out.get(ls.state, 0) + 1
            return out


def get_lease_registry(ai_broker: Any) -> LiveLeaseRegistry:
    if ai_broker is None:
        return _FALLBACK_REGISTRY
    reg = getattr(ai_broker, "_live_lease_registry", None)
    if isinstance(reg, LiveLeaseRegistry):
        return reg
    reg = LiveLeaseRegistry()
    try:
        setattr(ai_broker, "_live_lease_registry", reg)
    except Exception:
        return _FALLBACK_REGISTRY
    return reg


_FALLBACK_REGISTRY = LiveLeaseRegistry()


async def create_live_interaction(
    api_key: str,
    *,
    model: str,
    system_instruction: str,
    tools: list[dict[str, Any]],
    proxy_url: str | None,
    initial_context: str = "",
) -> str:
    """调用 POST /v1beta/interactions 创建 store=False 的 Live 会话并返回 interaction_id。"""
    body: dict[str, Any] = {
        "model": model,
        "store": False,
        "system_instruction": system_instruction,
        "tools": tools,
        "generation_config": {
            "thinking_level": "minimal",
            "speech_config": [{"voice": DEFAULT_VOICE_NAME, "language": DEFAULT_VOICE_LANG}],
        },
    }
    if initial_context:
        body["input"] = [{"type": "text", "text": initial_context}]
        body["input_mode"] = "silent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    async with httpx.AsyncClient(proxy=proxy_url, timeout=12.0) as client:
        resp = await client.post(INTERACTIONS_REST_URL, headers=headers, json=body)
        if resp.status_code != 200:
            raise RuntimeError(f"Live Interactions 创建失败 HTTP {resp.status_code}: {resp.text[:240]}")
        data = resp.json()
        iid = str(data.get("id") or "").strip()
        if not iid:
            raise RuntimeError("Live Interactions 未返回 interaction_id")
        return iid


async def connect_live_interaction_ws(
    api_key: str,
    interaction_id: str,
    *,
    proxy_url: str | None,
    timeout_sec: float = 10.0,
) -> Any:
    """连接 wss://.../v1beta/interactions/live 并完成 interaction.connect 握手。"""
    gws = await websockets.connect(
        INTERACTIONS_WS_URL,
        max_size=8 * 1024 * 1024,
        open_timeout=min(8.0, timeout_sec),
        additional_headers={"x-goog-api-key": api_key},
        proxy=proxy_url,
    )
    try:
        await gws.send(json.dumps({"event_type": "interaction.connect", "id": interaction_id}))
        raw = await asyncio.wait_for(gws.recv(), timeout=timeout_sec)
        txt = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        ev = json.loads(txt)
        if not isinstance(ev, dict) or ev.get("event_type") != "interaction.connected":
            raise RuntimeError(f"interaction.connect 未确认({ev})")
        return gws
    except Exception:
        try:
            await gws.close()
        except Exception:
            pass
        raise


async def _trigger_callbacks(callbacks: list[Callable[[bool], Any]]) -> None:
    for cb in callbacks:
        try:
            res = cb(True)
            if asyncio.iscoroutine(res):
                await res
        except Exception:
            pass


async def run_gemini_live_interactions_ws(
    websocket: Any,
    *,
    engine: Any,
    news_service: Any,
    ai_broker: Any,
    accepted: bool = False,
    binary_audio: bool = False,
    actor: str = "panel",
    initial_mode: str = "active",
) -> None:
    from ibkr_engine import gemini_live as gl

    if not accepted:
        await websocket.accept()

    api_key = gl.get_gemini_api_key()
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
    registry = get_lease_registry(ai_broker)
    lease, slot_err, evict_cbs = registry.acquire(
        live_session_id,
        actor=actor,
        initial_mode=initial_mode,
    )
    if evict_cbs:
        await _trigger_callbacks(evict_cbs)
    if lease is None:
        try:
            await websocket.send_json({"type": "error", "error": slot_err or "实时语音连接已达上限"})
        except Exception:
            pass
        try:
            await websocket.close(code=4429)
        except Exception:
            pass
        return

    broker_acquired = False
    acq_fn = getattr(ai_broker, "acquire_live_session", None)
    rel_fn = getattr(ai_broker, "release_live_session", None)
    if callable(acq_fn):
        ok_b, b_err = acq_fn(live_session_id, actor=actor)
        if not ok_b:
            registry.release(lease.lease_id)
            try:
                await websocket.send_json({"type": "error", "error": b_err or "实时语音连接已达上限"})
                await websocket.close(code=4429)
            except Exception:
                pass
            return
        broker_acquired = True

    model_name = (os.environ.get("IBKR_ENGINE_GEMINI_LIVE_INTERACTIONS_MODEL") or DEFAULT_INTERACTIONS_MODEL).strip() or DEFAULT_INTERACTIONS_MODEL
    proxy_url = gl._resolve_external_proxy()
    declarations = gl.build_gemini_function_declarations()
    interactions_tools = build_interactions_tools(declarations)
    base_sys_text = build_system_prompt("live") + "\n" + await asyncio.to_thread(live_stock_directory, engine)

    ws_send_lock = asyncio.Lock()
    gws_send_lock = asyncio.Lock()
    lifecycle_lock = asyncio.Lock()
    closing = asyncio.Event()
    swap_event = asyncio.Event()
    swap_event.set()
    swap_state = {"rotated": False}
    upstream_busy = {"busy": False}
    destroy_upstream_flag = {"destroy": True}
    gws_holder: dict[str, Any] = {
        "ws": None,
        "interaction_id": "",
        "created_at": 0.0,
        "first_activated_at": 0.0,
        "reconnecting": False,
        "used_in_active": False,
    }
    pending_ctrl_sends: deque[tuple[str, dict[str, Any]]] = deque(maxlen=128)
    pending_audio_sends: deque[tuple[str, dict[str, Any]]] = deque(maxlen=256)

    run_id = ""
    turn_state = {"user": "", "bot": ""}
    claims = ClaimGuard()
    tool_tasks: dict[str, asyncio.Task[None]] = {}
    tool_idem: dict[tuple[str, str], dict[str, Any]] = {}
    transcript_sources: dict[str, str] = {}
    audio_rates: dict[str, int] = {}
    current_out_rate = LIVE_OUTPUT_SAMPLE_RATE
    had_turn_activity = False
    last_ctx_banner = ""
    last_rate_warn_at = 0.0
    audio_bucket = gl._TokenBucket(LIVE_AUDIO_RATE_BYTES_PER_SEC, LIVE_AUDIO_BURST_BYTES)
    ctrl_bucket = gl._TokenBucket(LIVE_CONTROL_RATE_PER_SEC, LIVE_CONTROL_BURST)
    tool_sem = asyncio.Semaphore(LIVE_MAX_CONCURRENT_TOOLS)

    async def _ws_send_json(payload: dict[str, Any]) -> None:
        async with ws_send_lock:
            await websocket.send_json(payload)

    async def _ws_send_bytes(data: bytes) -> None:
        async with ws_send_lock:
            await websocket.send_bytes(data)

    def _enqueue_pending(tag_iid: str, payload: dict[str, Any]) -> None:
        if payload.get("event_type") == "input.audio.append":
            pending_audio_sends.append((tag_iid, payload))
        else:
            pending_ctrl_sends.append((tag_iid, payload))

    async def _gws_send_json(payload: dict[str, Any], *, iid: str = "") -> None:
        async with gws_send_lock:
            tag_iid = iid or gws_holder["interaction_id"]
            gws_now = gws_holder["ws"]
            if gws_holder["reconnecting"] or gws_now is None:
                _enqueue_pending(tag_iid, payload)
                return
            raw_json = json.dumps(payload, ensure_ascii=False)
            try:
                await gws_now.send(raw_json)
            except Exception:
                if closing.is_set():
                    return
                gws_holder["ws"] = None
                _enqueue_pending(tag_iid, payload)

    async def _flush_pending_sends(current_iid: str) -> None:
        async with gws_send_lock:
            gws_now = gws_holder["ws"]
            if gws_now is None or gws_holder["reconnecting"]:
                return
            queued_ctrl = list(pending_ctrl_sends)
            queued_audio = list(pending_audio_sends)
            pending_ctrl_sends.clear()
            pending_audio_sends.clear()
            for tag_iid, payload in queued_ctrl + queued_audio:
                if tag_iid and tag_iid != current_iid:
                    continue
                await gws_now.send(json.dumps(payload, ensure_ascii=False))

    async def _close_upstream(*, send_complete: bool) -> None:
        gws_conn = gws_holder["ws"]
        gws_holder["ws"] = None
        if gws_conn is None:
            return
        if send_complete:
            try:
                async with gws_send_lock:
                    await gws_conn.send(json.dumps({"event_type": "interaction.complete"}))
            except Exception:
                pass
        try:
            await gws_conn.close()
        except Exception:
            pass

    async def _evict_close(destroy_upstream: bool = True) -> None:
        destroy_upstream_flag["destroy"] = destroy_upstream
        closing.set()
        await _close_upstream(send_complete=destroy_upstream)
        try:
            await websocket.close(code=4000, reason="被新活跃页签接管")
        except Exception:
            pass

    registry.set_close_cb(lease.lease_id, _evict_close)

    async def _flush_turn_state() -> None:
        if turn_state["user"] or turn_state["bot"]:
            u_snap, b_snap = turn_state["user"], turn_state["bot"]
            turn_state["user"], turn_state["bot"] = "", ""
            await asyncio.to_thread(
                gl._persist_ai_turn,
                engine,
                session_id=live_session_id,
                provider=model_name,
                user_text=u_snap,
                assistant_text=b_snap,
            )

    async def _cancel_tool_tasks() -> None:
        pending = [t for t in tool_tasks.values() if not t.done()]
        tool_tasks.clear()
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    async def _create_and_connect(*, initial_context: str = "") -> str:
        iid = await create_live_interaction(
            api_key,
            model=model_name,
            system_instruction=base_sys_text,
            tools=interactions_tools,
            proxy_url=proxy_url,
            initial_context=initial_context,
        )
        gws_conn = await connect_live_interaction_ws(api_key, iid, proxy_url=proxy_url)
        gws_holder["ws"] = gws_conn
        gws_holder["interaction_id"] = iid
        gws_holder["created_at"] = time.monotonic()
        gws_holder["first_activated_at"] = 0.0
        gws_holder["used_in_active"] = False
        transcript_sources.clear()
        audio_rates.clear()
        return iid

    async def _rotate_upstream() -> None:
        """安全轮换上游 interaction_id，通知下行协程无缝切换而不触发整会话退出。"""
        nonlocal last_ctx_banner
        swap_state["rotated"] = True
        swap_event.clear()
        gws_holder["reconnecting"] = True
        pending_ctrl_sends.clear()
        pending_audio_sends.clear()
        await _close_upstream(send_complete=True)
        last_ctx_banner = ""
        upstream_busy["busy"] = False
        try:
            await _create_and_connect()
        finally:
            gws_holder["reconnecting"] = False
            swap_event.set()

    async def _enter_active(ctx_msg: dict[str, Any] | None = None) -> bool:
        nonlocal run_id, claims, had_turn_activity, last_ctx_banner
        async with lifecycle_lock:
            ok_st, new_gen, _ = registry.mark_state(lease.lease_id, "active")
            if not ok_st:
                await _ws_send_json({"type": "error", "error": "当前实时语音连接数已达上限，无法激活"})
                return False
            if ai_broker is not None and run_id:
                try:
                    ai_broker.drain_events(run_id)
                    ai_broker.finish_run(run_id)
                except Exception:
                    pass
            run_id, _ = gl._start_broker_run(ai_broker, session_id=live_session_id, provider=model_name, persistent=True)
            claims = ClaimGuard()
            turn_state["user"] = ""
            turn_state["bot"] = ""
            had_turn_activity = False
            gws_holder["used_in_active"] = True
            if not gws_holder["first_activated_at"]:
                gws_holder["first_activated_at"] = time.monotonic()

            if isinstance(ctx_msg, dict):
                if ai_broker is not None and run_id and callable(getattr(ai_broker, "set_run_active_preview", None)):
                    ai_broker.set_run_active_preview(run_id, str(ctx_msg.get("active_preview_id") or ""))
                banner = format_context_banner(ctx_msg)
                if banner and banner != last_ctx_banner:
                    last_ctx_banner = banner
                    await _gws_send_json(
                        {"event_type": "interaction.update", "system_instruction": base_sys_text + "\n" + banner.strip()}
                    )

            await _ws_send_json(
                {
                    "type": "ready",
                    "model": model_name,
                    "protocol": "interactions",
                    "session_id": live_session_id,
                    "activation_gen": new_gen,
                    "audio_fmt": "bin" if binary_audio else "json",
                    "tools_count": len(interactions_tools),
                    "input_sample_rate": LIVE_INPUT_SAMPLE_RATE,
                    "output_sample_rate": LIVE_OUTPUT_SAMPLE_RATE,
                    "compression": True,
                    "vocabulary": False,
                }
            )
            return True

    async def _enter_standby(*, send_audio_stop: bool) -> None:
        nonlocal run_id, had_turn_activity, last_ctx_banner
        async with lifecycle_lock:
            was_used_active = bool(gws_holder["used_in_active"])
            if send_audio_stop and not was_used_active:
                try:
                    await _gws_send_json({"event_type": "input.audio.stop"})
                except Exception:
                    pass
            ok_st, _, evict_cbs = registry.mark_state(lease.lease_id, "standby")
            if evict_cbs:
                await _trigger_callbacks(evict_cbs)
            await _cancel_tool_tasks()
            await _flush_turn_state()
            if ai_broker is not None and run_id:
                try:
                    ai_broker.drain_events(run_id)
                    ai_broker.finish_run(run_id)
                except Exception:
                    pass
                run_id = ""
            had_turn_activity = False
            # 只要该上游连接曾进入过 active（或未 idle / 超 30 分钟），挂断回落 standby 时无条件轮换全新 interaction_id，
            # 从物理上杜绝旧通话迟到 function_call 在下次激活后从同一上游连接串入。
            first_act = gws_holder["first_activated_at"]
            need_rotate = bool(
                ok_st
                and (
                    was_used_active
                    or upstream_busy["busy"]
                    or (first_act and (time.monotonic() - first_act) >= ROTATE_AFTER_ACTIVE_SEC)
                )
            )
            if need_rotate:
                await _rotate_upstream()
            if ok_st:
                await _ws_send_json(
                    {
                        "type": "standby_ready",
                        "model": model_name,
                        "protocol": "interactions",
                        "session_id": live_session_id,
                        "interaction_id": gws_holder["interaction_id"],
                    }
                )

    def _is_gen_live(expected_gen: int) -> bool:
        st, cur_gen = registry.current_gen(lease.lease_id)
        return (not closing.is_set()) and st == "active" and cur_gen == expected_gen

    async def _run_tool_call(
        call_key: str,
        fname: str,
        call_id: str,
        fargs: dict[str, Any],
        expected_gen: int,
        my_run_id: str,
        iid: str,
    ) -> None:
        nonlocal had_turn_activity
        idem_key = (iid, call_id)
        try:
            async with tool_sem:
                if not _is_gen_live(expected_gen):
                    return
                cached = tool_idem.get(idem_key)
                if cached is not None:
                    if cached["status"] == "done":
                        await _gws_send_json(
                            {
                                "event_type": "function_result",
                                "call_id": call_id,
                                "name": fname,
                                "is_error": bool(cached.get("is_error")),
                                "result": cached["result"],
                            },
                            iid=iid,
                        )
                    else:
                        # 断线重连期间状态未知：绝不重复执行有副作用工具
                        await _gws_send_json(
                            {
                                "event_type": "function_result",
                                "call_id": call_id,
                                "name": fname,
                                "is_error": True,
                                "result": {"ok": False, "error": "该操作正在处理或因重连状态未知，未重复执行，请确认后重试"},
                            },
                            iid=iid,
                        )
                    return

                tool_idem[idem_key] = {"status": "in_flight"}
                had_turn_activity = True

                if fname == LIVE_END_SESSION_TOOL_NAME:
                    switch_to_wake = bool(fargs.get("switch_to_wake", True))
                    res_payload = {"ok": True, "ended": True, "switch_to_wake": switch_to_wake}
                    tool_idem[idem_key] = {"status": "done", "is_error": False, "result": res_payload}
                    if not _is_gen_live(expected_gen):
                        return
                    await _ws_send_json({"type": "tool_call", "tool": fname})
                    await _gws_send_json(
                        {
                            "event_type": "function_result",
                            "call_id": call_id,
                            "name": fname,
                            "is_error": False,
                            "result": res_payload,
                        },
                        iid=iid,
                    )
                    await _ws_send_json({"type": "session_end", "switch_to_wake": switch_to_wake})
                    return

                await _ws_send_json({"type": "tool_call", "tool": fname})
                res_obj = await asyncio.to_thread(
                    gl._exec_tool_inproc, engine, news_service, ai_broker, my_run_id, fname, fargs
                )
                is_err = isinstance(res_obj, dict) and res_obj.get("ok") is False
                tool_idem[idem_key] = {"status": "done", "is_error": is_err, "result": res_obj}
                if not _is_gen_live(expected_gen):
                    return
                claims.tool_done(fname, res_obj)
                if ai_broker is not None:
                    for ui_ev in ai_broker.drain_events(my_run_id):
                        if not _is_gen_live(expected_gen):
                            return
                        await _ws_send_json(ui_ev)
                if fname in PURE_UI_TOOL_NAMES and isinstance(res_obj, dict) and res_obj.get("ok") is True:
                    await _ws_send_json({"type": "ui_done", "tool": fname})
                await _gws_send_json(
                    {
                        "event_type": "function_result",
                        "call_id": call_id,
                        "name": fname,
                        "is_error": is_err,
                        "result": res_obj if isinstance(res_obj, dict) else {"result": res_obj},
                    },
                    iid=iid,
                )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.warning("Live Interactions 工具 %s 执行异常：%s", fname, gl._redact_live_err(exc, api_key))
            tool_idem[idem_key] = {"status": "done", "is_error": True, "result": {"ok": False, "error": "工具执行失败"}}
        finally:
            tool_tasks.pop(call_key, None)

    try:
        await _create_and_connect()
        if initial_mode == "standby":
            await _enter_standby(send_audio_stop=False)
        else:
            if not await _enter_active():
                return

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
            nonlocal last_ctx_banner, had_turn_activity
            while not closing.is_set():
                try:
                    pkt = await websocket.receive()
                except WebSocketDisconnect:
                    return
                if pkt.get("type") == "websocket.disconnect":
                    return

                st, _cur_gen = registry.current_gen(lease.lease_id)

                bin_data = pkt.get("bytes")
                if bin_data is not None:
                    # 待命态物理拦截一切上行音频，保证 0 音频 Token 消耗
                    if st != "active":
                        continue
                    if len(bin_data) > LIVE_MAX_PCM_CHUNK_BYTES:
                        await websocket.close(code=1009, reason="音频帧超限")
                        return
                    if len(bin_data) < 2 or (len(bin_data) % 2) != 0:
                        continue
                    if not audio_bucket.allow(float(len(bin_data))):
                        await _maybe_warn_rate()
                        continue
                    had_turn_activity = True
                    upstream_busy["busy"] = True
                    b64_pcm = base64.b64encode(bin_data).decode("ascii")
                    await _gws_send_json({"event_type": "input.audio.append", "data": b64_pcm})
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
                mtype = str(msg.get("type") or "")

                # 待命态白名单：仅允许 activate / standby / ping / close
                if mtype == "ping":
                    await _ws_send_json({"type": "pong"})
                    continue
                if mtype == "close":
                    destroy_upstream_flag["destroy"] = True
                    return
                if mtype == "activate":
                    if st != "active":
                        ctx_obj = msg.get("context") if isinstance(msg.get("context"), dict) else None
                        if not await _enter_active(ctx_obj):
                            return
                    continue
                if mtype == "standby":
                    if st == "active":
                        await _enter_standby(send_audio_stop=True)
                    continue

                if st != "active":
                    continue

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
                    had_turn_activity = True
                    upstream_busy["busy"] = True
                    norm_b64 = base64.b64encode(pcm).decode("ascii")
                    await _gws_send_json({"event_type": "input.audio.append", "data": norm_b64})
                elif mtype == "audio_stream_end":
                    if ctrl_bucket.allow(1.0):
                        await _gws_send_json({"event_type": "input.audio.stop"})
                elif mtype == "text" and isinstance(msg.get("text"), str) and msg.get("text"):
                    if ctrl_bucket.allow(1.0):
                        had_turn_activity = True
                        upstream_busy["busy"] = True
                        await _gws_send_json(
                            {
                                "event_type": "input",
                                "content": [{"type": "text", "text": msg["text"][:4000]}],
                                "mode": "immediate",
                            }
                        )
                elif mtype == "context":
                    if ai_broker is not None and run_id and callable(getattr(ai_broker, "set_run_active_preview", None)):
                        ai_broker.set_run_active_preview(run_id, str(msg.get("active_preview_id") or ""))
                    banner = format_context_banner(msg)
                    if banner and banner != last_ctx_banner and ctrl_bucket.allow(1.0):
                        last_ctx_banner = banner
                        await _gws_send_json(
                            {
                                "event_type": "interaction.update",
                                "system_instruction": base_sys_text + "\n" + banner.strip(),
                            }
                        )

        async def _gemini_to_browser() -> None:
            nonlocal current_out_rate, had_turn_activity
            reconnect_attempts = 0
            while not closing.is_set():
                gws_conn = gws_holder["ws"]
                if gws_conn is None:
                    return
                need_reconnect = False
                try:
                    async for raw in gws_conn:
                        if closing.is_set():
                            return
                        if gws_conn is not gws_holder["ws"]:
                            break
                        text_msg = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                        try:
                            ev = json.loads(text_msg)
                        except Exception:
                            continue
                        if not isinstance(ev, dict):
                            continue
                        et = str(ev.get("event_type") or "")

                        if et == "interaction.requires_reconnection":
                            need_reconnect = True
                            break
                        if et == "error":
                            err_obj = ev.get("error") or ev
                            raise RuntimeError(f"Live Interactions 错误: {err_obj}")

                        st, cur_gen = registry.current_gen(lease.lease_id)
                        if st != "active":
                            # 待命态严格丢弃上游迟到的音频/转录/工具调用
                            continue

                        if et == "output.audio.start":
                            upstream_busy["busy"] = True
                            sid = str(ev.get("stream_id") or "")
                            ok_m, rate = gl._parse_pcm_rate(str(ev.get("mime_type") or ""))
                            audio_rates[sid] = rate if ok_m else LIVE_OUTPUT_SAMPLE_RATE
                        elif et == "output.audio.append":
                            b64_data = ev.get("data")
                            if not isinstance(b64_data, str) or not b64_data:
                                continue
                            pcm_bytes = gl._decode_pcm_base64(b64_data)
                            if pcm_bytes is None or _is_leading_zero_pcm(pcm_bytes):
                                continue
                            had_turn_activity = True
                            rate = audio_rates.get(str(ev.get("stream_id") or ""), LIVE_OUTPUT_SAMPLE_RATE)
                            if binary_audio:
                                if rate != current_out_rate:
                                    current_out_rate = rate
                                    await _ws_send_json({"type": "audio_meta", "sample_rate": rate})
                                await _ws_send_bytes(pcm_bytes)
                            else:
                                await _ws_send_json({"type": "audio", "data": b64_data, "sample_rate": rate})
                        elif et == "output.audio.stop":
                            audio_rates.pop(str(ev.get("stream_id") or ""), None)
                        elif et == "output.transcript.start":
                            upstream_busy["busy"] = True
                            tid = str(ev.get("transcript_id") or "")
                            src = str(ev.get("source") or "").strip().lower()
                            if tid and src in {"user", "model"}:
                                transcript_sources[tid] = src
                        elif et == "output.transcript.delta":
                            tid = str(ev.get("transcript_id") or "")
                            src = str(ev.get("source") or transcript_sources.get(tid) or "").strip().lower()
                            txt = str(ev.get("text") or "")
                            tr_type = str(ev.get("transcription_type") or "final").strip().lower()
                            if not txt or tr_type == "interim":
                                continue
                            had_turn_activity = True
                            if src == "user":
                                claims.user_spoke(new_turn=not turn_state["user"])
                                turn_state["user"] += txt
                                await _ws_send_json({"type": "user_transcript", "text": txt})
                            elif src == "model":
                                turn_state["bot"] += txt
                                await _ws_send_json({"type": "bot_transcript", "text": txt})
                        elif et == "output.transcript.stop":
                            transcript_sources.pop(str(ev.get("transcript_id") or ""), None)
                        elif et == "output.interrupted":
                            await _ws_send_json({"type": "interrupted"})
                            await _flush_turn_state()
                        elif et == "function_call":
                            upstream_busy["busy"] = True
                            fname = str(ev.get("name") or "")
                            cid = str(ev.get("call_id") or ev.get("id") or f"call_{time.monotonic_ns()}")
                            if not fname or cid in tool_tasks:
                                continue
                            raw_args = ev.get("arguments")
                            fargs = dict(raw_args) if isinstance(raw_args, dict) else {}
                            if fname in {"prepare_order_preview", "prepare_order_action_preview"}:
                                fargs["_live_replace_run"] = True
                            my_run = run_id
                            my_iid = gws_holder["interaction_id"]
                            tool_tasks[cid] = asyncio.create_task(
                                _run_tool_call(cid, fname, cid, fargs, cur_gen, my_run, my_iid)
                            )
                        elif et == "interaction.status_update":
                            if str(ev.get("status") or "").strip().lower() == "idle":
                                upstream_busy["busy"] = False
                                if had_turn_activity:
                                    had_turn_activity = False
                                    if not tool_tasks and claims.is_unbacked(turn_state["bot"]):
                                        await _ws_send_json({"type": "unbacked_claim"})
                                    await _ws_send_json({"type": "turn_complete"})
                                    await _flush_turn_state()
                except Exception:
                    if closing.is_set():
                        return
                    if swap_state["rotated"]:
                        pass
                    else:
                        raise

                if closing.is_set():
                    return
                if swap_state["rotated"]:
                    await swap_event.wait()
                    swap_state["rotated"] = False
                    if closing.is_set():
                        return
                    continue
                if not need_reconnect:
                    return
                reconnect_attempts += 1
                if reconnect_attempts > MAX_RECONNECT_ATTEMPTS:
                    raise RuntimeError("Live Interactions 连续重连超限")
                old_iid = gws_holder["interaction_id"]
                age = time.monotonic() - gws_holder["created_at"]
                gws_holder["reconnecting"] = True
                await _close_upstream(send_complete=False)
                reconnected_same = False
                if old_iid and age < RECONNECT_WINDOW_SEC:
                    try:
                        gws_holder["ws"] = await connect_live_interaction_ws(api_key, old_iid, proxy_url=proxy_url)
                        reconnected_same = True
                    except Exception:
                        reconnected_same = False
                if not reconnected_same:
                    pending_ctrl_sends.clear()
                    pending_audio_sends.clear()
                    await _create_and_connect()
                    st_now, _ = registry.current_gen(lease.lease_id)
                    if st_now == "active":
                        gws_holder["used_in_active"] = True
                        if last_ctx_banner:
                            _enqueue_pending(
                                gws_holder["interaction_id"],
                                {
                                    "event_type": "interaction.update",
                                    "system_instruction": base_sys_text + "\n" + last_ctx_banner.strip(),
                                },
                            )
                gws_holder["reconnecting"] = False
                await _flush_pending_sends(gws_holder["interaction_id"])

        b2g_task = asyncio.create_task(_browser_to_gemini())
        g2b_task = asyncio.create_task(_gemini_to_browser())
        done, pending = await asyncio.wait([b2g_task, g2b_task], return_when=asyncio.FIRST_COMPLETED)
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
                raise exc
    except Exception as exc:
        safe_err = gl._redact_live_err(exc, api_key)
        log.info("Live Interactions 会话结束或异常：%s", safe_err)
        try:
            await websocket.send_json({"type": "error", "error": f"实时语音连接中断：{safe_err[:140]}"})
        except Exception:
            pass
    finally:
        closing.set()
        swap_event.set()
        registry.mark_state(lease.lease_id, "closing")
        await _cancel_tool_tasks()
        await _close_upstream(send_complete=bool(destroy_upstream_flag["destroy"]))
        try:
            await _flush_turn_state()
        except Exception:
            pass
        if ai_broker is not None and run_id:
            try:
                ai_broker.finish_run(run_id)
            except Exception:
                pass
        if broker_acquired and callable(rel_fn):
            rel_fn(live_session_id)
        registry.release(lease.lease_id)
        try:
            await websocket.close()
        except Exception:
            pass
