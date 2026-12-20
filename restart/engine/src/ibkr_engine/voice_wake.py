"""AI 入口本地常驻语音唤醒配置、回环门禁、独立票据池与 18081 WS 安全代理。

安全红线（fail-closed）：
1. 物理隔离任何发单模块：绝不导入 trading.*，绝不调用 placeOrder/transmit/reqGlobalCancel。
2. 仅允许本机回环页（127.0.0.1 / localhost / ::1）启用唤醒；严禁 Tailscale 远端浏览器或跨站代理开启麦克风并回传待机音频。
3. 唤醒票据（wk_*）与 Gemini Live 票据物理隔离，禁止交叉核销；连接 18081 必须携带非空 local_ai.key 且 Origin 为空。
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlsplit

import httpx
import websockets
from fastapi import WebSocket, WebSocketDisconnect

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.gemini_live import _TokenBucket
from ibkr_engine.local_stt import _is_loopback_url, local_stt_config
from ibkr_engine.web.auth import is_loopback_client, socket_peer_host, tailscale_login_from

log = logging.getLogger("ibkr_voice_wake")

DEFAULT_WAKE_KEYWORD = "旺财旺财"
DEFAULT_WAKE_PINYIN = "w àng c ái w àng c ái"
DEFAULT_WAKE_MODE = "live"
DEFAULT_WAKE_SENSITIVITY = "mid"
DEFAULT_FOLLOWUP_SEC = 8
DEFAULT_LIVE_IDLE_TIMEOUT_SEC = 90
WAKE_CONFIG_VERSION = 4

WAKE_MODES = frozenset({"smart", "live"})
WAKE_SENSITIVITIES = frozenset({"low", "mid", "high"})
WAKE_SENSITIVITY_PARAMS: dict[str, tuple[float, float]] = {
    "low": (1.40, 0.30),
    "mid": (1.80, 0.18),
    "high": (2.10, 0.13),
}

_WAKE_WORD_RE = re.compile(r"^[\u4e00-\u9fff]{2,8}$")
_STOP_FOLLOWUP_PHRASES = (
    "退下",
    "没事了",
    "不用了",
    "算了",
    "闭嘴",
    "结束对话",
    "结束唤醒",
)
_LOOPBACK_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1"})

MAX_WAKE_WS_PER_ACTOR = 1
MAX_WAKE_WS_GLOBAL = 2
MAX_WAKE_PCM_BYTES = 65536
MAX_WAKE_TEXT_BYTES = 4096
WAKE_PCM_BYTES_PER_SEC = 65536.0
WAKE_PCM_BURST_BYTES = 131072.0
WAKE_CTRL_RATE_PER_SEC = 20.0
WAKE_CTRL_BURST = 40.0

DEFAULT_INSTALL_KWS_CMD = "bash restart/engine/scripts/local_ai_stack.sh install-kws"


def default_wake_config() -> dict[str, Any]:
    return {
        "config_version": WAKE_CONFIG_VERSION,
        "keyword": DEFAULT_WAKE_KEYWORD,
        "pinyin": DEFAULT_WAKE_PINYIN,
        "mode": DEFAULT_WAKE_MODE,
        "sensitivity": DEFAULT_WAKE_SENSITIVITY,
        "reply_enabled": True,
        "followup_enabled": False,
        "followup_sec": DEFAULT_FOLLOWUP_SEC,
        "allow_cloud_escalate": True,
        "cloud_direct_audio": True,
        "auto_start": True,
        "live_idle_timeout_sec": DEFAULT_LIVE_IDLE_TIMEOUT_SEC,
    }


def _config_path(data_dir: Any) -> Path | None:
    if not data_dir:
        return None
    return Path(data_dir) / "wake_config.json"


def _normalize_loaded_config(raw: Any) -> dict[str, Any]:
    cfg = default_wake_config()
    if not isinstance(raw, dict):
        return cfg
    try:
        raw_ver = int(raw.get("config_version") or 1)
    except (TypeError, ValueError):
        raw_ver = 1
    kw = str(raw.get("keyword") or "").strip()
    if _WAKE_WORD_RE.match(kw):
        cfg["keyword"] = kw
    py = str(raw.get("pinyin") or "").strip()
    if py:
        cfg["pinyin"] = py
    elif cfg["keyword"] != DEFAULT_WAKE_KEYWORD:
        cfg["pinyin"] = ""
    sens = str(raw.get("sensitivity") or "").strip().lower()
    if sens in WAKE_SENSITIVITIES:
        cfg["sensitivity"] = sens
    if "reply_enabled" in raw:
        cfg["reply_enabled"] = bool(raw.get("reply_enabled"))
    if "followup_enabled" in raw and raw_ver >= 2:
        cfg["followup_enabled"] = bool(raw.get("followup_enabled"))
    try:
        fsec = int(raw.get("followup_sec", DEFAULT_FOLLOWUP_SEC))
        cfg["followup_sec"] = max(3, min(15, fsec))
    except (TypeError, ValueError):
        pass
    if "allow_cloud_escalate" in raw and raw_ver >= 3:
        cfg["allow_cloud_escalate"] = bool(raw.get("allow_cloud_escalate"))
    if "cloud_direct_audio" in raw and raw_ver >= 3:
        cfg["cloud_direct_audio"] = bool(raw.get("cloud_direct_audio"))
    mode = str(raw.get("mode") or "").strip().lower()
    if raw_ver < WAKE_CONFIG_VERSION:
        # v1-v3 期间 UI 隐藏了 mode 切换且前端自启强改 smart；升级 v4 时除显式锁死离线隐私的 v3 配置外统一迁为 live
        cfg["mode"] = "live" if (cfg["allow_cloud_escalate"] and cfg["cloud_direct_audio"]) else "smart"
    elif mode in WAKE_MODES:
        cfg["mode"] = mode
    if "auto_start" in raw:
        cfg["auto_start"] = bool(raw.get("auto_start"))
    if "live_idle_timeout_sec" in raw:
        try:
            idle_sec = int(raw.get("live_idle_timeout_sec", DEFAULT_LIVE_IDLE_TIMEOUT_SEC))
            cfg["live_idle_timeout_sec"] = 0 if idle_sec <= 0 else max(30, min(600, idle_sec))
        except (TypeError, ValueError):
            pass
    cfg["config_version"] = WAKE_CONFIG_VERSION
    return cfg


def load_wake_config(data_dir: Any) -> dict[str, Any]:
    path = _config_path(data_dir)
    if path is None:
        return default_wake_config()
    raw = read_json_safe(path, None)
    return _normalize_loaded_config(raw)


def validate_wake_keyword_format(raw: str) -> str:
    kw = str(raw or "").strip()
    if not _WAKE_WORD_RE.match(kw):
        raise ValueError("唤醒词必须为 2–8 个常用汉字（不可含空格、数字或英文符号）")
    return kw


_WAKE_SEP_PATTERN = r"[\s,，、。.!！?？:：;；~～\-]*"
_WAKE_SEP_REQ_PATTERN = r"[\s,，、。.!！?？:：;；~～\-]+"
_WANGCAI_HOMOPHONE_DUP_RE = re.compile(
    r"^\s*[旺汪王网万]" + _WAKE_SEP_PATTERN + r"[财才材柴]"
    + _WAKE_SEP_PATTERN + r"[旺汪王网万]" + _WAKE_SEP_PATTERN + r"[财才材柴]"
    + _WAKE_SEP_PATTERN
)
_WANGCAI_HALF_ONLY_RE = re.compile(r"^\s*[旺汪]" + _WAKE_SEP_PATTERN + r"[财才]" + _WAKE_SEP_PATTERN + r"$")
_WANGCAI_HALF_SEP_RE = re.compile(r"^\s*[旺汪]" + _WAKE_SEP_PATTERN + r"[财才]" + _WAKE_SEP_REQ_PATTERN)


def strip_leading_wake_phrase(text: str, keyword: str = DEFAULT_WAKE_KEYWORD) -> str:
    raw = str(text or "").strip()
    kw = str(keyword or "").strip()
    if not raw or not kw:
        return raw
    # 兼容 ASR 在叠词/多字唤醒词中间插入逗号或空格，如「旺财，旺财，打开 Space X。」
    pat = r"^\s*" + _WAKE_SEP_PATTERN.join(re.escape(ch) for ch in kw) + _WAKE_SEP_PATTERN
    m = re.match(pat, raw)
    if m:
        return raw[m.end() :].strip()
    if kw == "旺财旺财":
        m_hom = _WANGCAI_HOMOPHONE_DUP_RE.match(raw)
        if m_hom:
            return raw[m_hom.end() :].strip()
        if _WANGCAI_HALF_ONLY_RE.match(raw):
            return ""
        m_half = _WANGCAI_HALF_SEP_RE.match(raw)
        if m_half:
            return raw[m_half.end() :].strip()
    if len(kw) == 4 and kw[:2] == kw[2:]:
        half_pat = _WAKE_SEP_PATTERN.join(re.escape(ch) for ch in kw[:2])
        m_only = re.match(r"^\s*" + half_pat + _WAKE_SEP_PATTERN + r"$", raw)
        if m_only:
            return ""
        m_sep = re.match(r"^\s*" + half_pat + _WAKE_SEP_REQ_PATTERN, raw)
        if m_sep:
            return raw[m_sep.end() :].strip()
    return raw


def is_stop_followup_utterance(text: str) -> bool:
    clean = re.sub(r"[\s,，。.!！?？~～吧啊呀嘛呢]+", "", str(text or "").strip())
    if not clean:
        return False
    return any(clean == p or clean.startswith(p) for p in _STOP_FOLLOWUP_PHRASES)


def _auth_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def probe_local_kws_status(*, probe_timeout: float = 1.2) -> dict[str, Any]:
    cfg = local_stt_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        return {
            "ok": False,
            "ready": False,
            "model": "",
            "error": "本机唤醒引擎仅允许回环地址",
            "install_cmd": DEFAULT_INSTALL_KWS_CMD,
        }
    if not cfg["api_key"]:
        return {
            "ok": False,
            "ready": False,
            "model": "",
            "error": "缺少 ~/.local/share/ibkr-local-ai/local_ai.key，拒绝连接唤醒服务",
            "install_cmd": DEFAULT_INSTALL_KWS_CMD,
        }
    try:
        with httpx.Client(timeout=probe_timeout, trust_env=False, follow_redirects=False) as client:
            resp = client.get(f"{base}/v1/audio/wake-status", headers=_auth_headers(cfg["api_key"]))
        body = resp.json() if resp.content else {}
        if resp.status_code == 200 and isinstance(body, dict):
            return {
                "ok": bool(body.get("ok")),
                "ready": bool(body.get("ready")),
                "model": str(body.get("model") or ""),
                "error": str(body.get("error") or ""),
                "install_cmd": DEFAULT_INSTALL_KWS_CMD,
            }
        err = str((body or {}).get("error") or f"18081 返回 HTTP {resp.status_code}")
        return {
            "ok": False,
            "ready": False,
            "model": "",
            "error": err,
            "install_cmd": DEFAULT_INSTALL_KWS_CMD,
        }
    except Exception:
        return {
            "ok": False,
            "ready": False,
            "model": "",
            "error": f"本机语音服务 {base} 未启动或未升级唤醒接口",
            "install_cmd": DEFAULT_INSTALL_KWS_CMD,
        }


def validate_wake_keyword_with_local_stt(
    keyword: str,
    sensitivity: str = DEFAULT_WAKE_SENSITIVITY,
    *,
    probe_timeout: float = 1.5,
) -> dict[str, Any]:
    kw = validate_wake_keyword_format(keyword)
    sens = str(sensitivity or DEFAULT_WAKE_SENSITIVITY).strip().lower()
    if sens not in WAKE_SENSITIVITIES:
        raise ValueError("灵敏度仅支持 low / mid / high")

    cfg = local_stt_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        raise ValueError("仅允许连本机回环 18081 校验唤醒词")
    if not cfg["api_key"]:
        if kw == DEFAULT_WAKE_KEYWORD:
            return {"ok": True, "keyword": kw, "pinyin": DEFAULT_WAKE_PINYIN, "sensitivity": sens}
        raise ValueError("缺少本机 local_ai.key，暂无法校验自定义唤醒词")

    try:
        with httpx.Client(timeout=probe_timeout, trust_env=False, follow_redirects=False) as client:
            resp = client.post(
                f"{base}/v1/audio/wake-validate",
                headers=_auth_headers(cfg["api_key"]),
                json={"keyword": kw, "sensitivity": sens},
            )
        body = resp.json() if resp.content else {}
    except Exception as exc:
        if kw == DEFAULT_WAKE_KEYWORD:
            return {"ok": True, "keyword": kw, "pinyin": DEFAULT_WAKE_PINYIN, "sensitivity": sens}
        raise ValueError("本机语音服务 18081 未就绪，暂无法校验自定义唤醒词发音") from exc

    if resp.status_code == 200 and isinstance(body, dict) and body.get("ok"):
        return {
            "ok": True,
            "keyword": str(body.get("keyword") or kw),
            "pinyin": str(body.get("pinyin") or ""),
            "sensitivity": str(body.get("sensitivity") or sens),
        }
    err_msg = str((body if isinstance(body, dict) else {}).get("error") or f"唤醒词校验失败（HTTP {resp.status_code}）")
    raise ValueError(err_msg)


def save_wake_config(data_dir: Any, updates: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(updates, dict):
        raise ValueError("配置请求体必须为 JSON 对象")
    cur = load_wake_config(data_dir)

    kw = validate_wake_keyword_format(updates.get("keyword", cur["keyword"]))
    mode = str(updates.get("mode", cur["mode"]) or "").strip().lower()
    if mode not in WAKE_MODES:
        raise ValueError("唤醒后模式仅支持 smart（智能指令）或 live（Live 通话）")
    sens = str(updates.get("sensitivity", cur["sensitivity"]) or "").strip().lower()
    if sens not in WAKE_SENSITIVITIES:
        raise ValueError("灵敏度仅支持 low / mid / high")

    val_res = validate_wake_keyword_with_local_stt(kw, sens)

    reply_enabled = bool(updates.get("reply_enabled", cur["reply_enabled"]))
    followup_enabled = bool(updates.get("followup_enabled", cur["followup_enabled"]))
    try:
        followup_sec = int(updates.get("followup_sec", cur["followup_sec"]))
    except (TypeError, ValueError) as exc:
        raise ValueError("追问超时时间必须为 3–15 秒整数") from exc
    if followup_sec < 3 or followup_sec > 15:
        raise ValueError("追问超时时间仅支持 3–15 秒")
    allow_cloud = bool(updates.get("allow_cloud_escalate", cur["allow_cloud_escalate"]))
    cloud_direct = bool(updates.get("cloud_direct_audio", cur.get("cloud_direct_audio", True)))
    auto_start = bool(updates.get("auto_start", cur.get("auto_start", True)))
    try:
        live_idle_sec = int(updates.get("live_idle_timeout_sec", cur.get("live_idle_timeout_sec", DEFAULT_LIVE_IDLE_TIMEOUT_SEC)))
    except (TypeError, ValueError) as exc:
        raise ValueError("实时语音静音超时必须为 0 或 30–600 秒整数") from exc
    if live_idle_sec <= 0:
        live_idle_sec = 0
    elif live_idle_sec < 30 or live_idle_sec > 600:
        raise ValueError("实时语音静音超时仅支持 0（关闭）或 30–600 秒")

    clean = {
        "config_version": WAKE_CONFIG_VERSION,
        "keyword": val_res["keyword"],
        "pinyin": val_res["pinyin"],
        "mode": mode,
        "sensitivity": sens,
        "reply_enabled": reply_enabled,
        "followup_enabled": followup_enabled,
        "followup_sec": followup_sec,
        "allow_cloud_escalate": allow_cloud,
        "cloud_direct_audio": cloud_direct,
        "auto_start": auto_start,
        "live_idle_timeout_sec": live_idle_sec,
    }
    path = _config_path(data_dir)
    if path is not None:
        atomic_write_json(path, clean, fsync=True)
    return clean


def _parse_host_only(raw_host: str) -> str:
    s = str(raw_host or "").strip().lower()
    if not s:
        return ""
    parsed = urlsplit(f"//{s}")
    return str(parsed.hostname or "").strip().lower()


def check_wake_loopback_request(conn: Any) -> tuple[bool, str]:
    """P0 硬门禁：确保唤醒会话仅从本机回环浏览器发起，拦截 Tailscale 远端及反向代理穿透请求。"""
    peer = socket_peer_host(conn)
    if not is_loopback_client(peer):
        return False, "仅限本机浏览器访问时启用语音唤醒（非回环对端禁止待机收音）"

    headers = getattr(conn, "headers", None)
    if headers is None:
        return False, "缺少请求头，拒绝建立本机唤醒会话"

    if tailscale_login_from(None, raw_get=headers.get):
        return False, "语音唤醒仅限本机浏览器访问时启用（Tailscale 远端面板禁止回传待机音频）"

    hdr_keys = list(headers.keys()) if hasattr(headers, "keys") else [k for k, _ in headers.items()]
    for raw_k in hdr_keys:
        hk = str(raw_k or "").strip().lower()
        if hk.startswith("x-forwarded-") or hk == "x-real-ip":
            return False, "语音唤醒仅限直连本机浏览器访问（禁止代理穿透页回传音频）"

    allowed_hosts = set(_LOOPBACK_HOSTNAMES)
    if peer == "testclient":
        allowed_hosts.add("testserver")

    host_name = _parse_host_only(str(headers.get("host") or ""))
    if not host_name or host_name not in allowed_hosts:
        return False, "语音唤醒仅限本机地址（127.0.0.1 / localhost）访问时启用"

    origin_raw = str(headers.get("origin") or "").strip()
    if origin_raw:
        origin_host = str(urlsplit(origin_raw).hostname or "").strip().lower()
        if not origin_host or origin_host not in allowed_hosts:
            return False, "远端 Origin 禁止启用本机语音唤醒"

    return True, ""


class WakeTicketBroker:
    """独立管理唤醒 WS 一次性票据（wk_*）与并发连接配额，物理隔离 Live 票据池。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tickets: dict[str, dict[str, Any]] = {}
        self._sessions: dict[str, dict[str, Any]] = {}

    def _gc_locked(self, now: float) -> None:
        dead = [tk for tk, rec in self._tickets.items() if now > float(rec.get("expires_at") or 0.0)]
        for tk in dead:
            self._tickets.pop(tk, None)

    def issue_wake_ticket(self, *, actor: str, origin: str, host: str, ttl_sec: float = 60.0) -> str:
        now = time.monotonic()
        ticket = "wk_" + secrets.token_urlsafe(24)
        with self._lock:
            self._gc_locked(now)
            self._tickets[ticket] = {
                "kind": "wake",
                "actor": str(actor or ""),
                "origin": str(origin or "").strip().lower(),
                "host": str(host or "").strip().lower(),
                "expires_at": now + max(5.0, float(ttl_sec)),
            }
        return ticket

    def consume_wake_ticket(self, ticket: str, *, actor: str, origin: str, host: str) -> bool:
        clean = str(ticket or "").strip()
        if not clean or not clean.startswith("wk_"):
            return False
        now = time.monotonic()
        with self._lock:
            self._gc_locked(now)
            rec = self._tickets.pop(clean, None)
        if rec is None or rec.get("kind") != "wake" or now > float(rec.get("expires_at") or 0.0):
            return False
        if not secrets.compare_digest(str(rec.get("actor") or ""), str(actor or "")):
            return False
        exp_origin = str(rec.get("origin") or "")
        got_origin = str(origin or "").strip().lower()
        if exp_origin and got_origin and not secrets.compare_digest(exp_origin, got_origin):
            return False
        if bool(exp_origin) != bool(got_origin):
            return False
        exp_host = str(rec.get("host") or "")
        got_host = str(host or "").strip().lower()
        if exp_host and got_host and not secrets.compare_digest(exp_host, got_host):
            return False
        return True

    def acquire_wake_session(
        self,
        session_id: str,
        *,
        actor: str,
        max_per_actor: int = MAX_WAKE_WS_PER_ACTOR,
        max_global: int = MAX_WAKE_WS_GLOBAL,
    ) -> tuple[bool, str]:
        sid = str(session_id or "").strip()
        who = str(actor or "panel").strip() or "panel"
        if not sid:
            return False, "缺少唤醒会话编号"
        with self._lock:
            if sid in self._sessions:
                return True, ""
            if len(self._sessions) >= max_global:
                return False, f"本机语音唤醒连接数已达上限（最多 {max_global} 路）"
            actor_cnt = sum(1 for rec in self._sessions.values() if rec.get("actor") == who)
            if actor_cnt >= max_per_actor:
                return False, "其他页面的唤醒通道正忙，请稍后重试"
            self._sessions[sid] = {"actor": who, "preempt": None, "done": None}
            return True, ""

    def acquire_wake_session_with_preempt(
        self,
        session_id: str,
        *,
        actor: str,
        preempt_cb: Callable[[], Any] | None = None,
        done_event: asyncio.Event | None = None,
        allow_preempt: bool = True,
        max_per_actor: int = MAX_WAKE_WS_PER_ACTOR,
        max_global: int = MAX_WAKE_WS_GLOBAL,
    ) -> tuple[bool, str, list[tuple[Callable[[], Any], asyncio.Event | None]]]:
        """登记新唤醒会话；allow_preempt=True 时原子弹出最早可抢占旧会话，allow_preempt=False（自动待命）时不打断旧页。"""
        sid = str(session_id or "").strip()
        who = str(actor or "panel").strip() or "panel"
        if not sid:
            return False, "缺少唤醒会话编号", []
        with self._lock:
            if sid in self._sessions:
                self._sessions[sid] = {"actor": who, "preempt": preempt_cb, "done": done_event}
                return True, "", []

            actor_sids = [k for k, rec in self._sessions.items() if rec.get("actor") == who]
            evictable_actor_sids = (
                [k for k in actor_sids if callable(self._sessions[k].get("preempt"))]
                if allow_preempt
                else []
            )
            need_actor = max(0, len(actor_sids) - max_per_actor + 1)
            if need_actor > len(evictable_actor_sids):
                return False, "其他页面的唤醒通道正忙，请稍后重试", []

            evict_sids = list(evictable_actor_sids[:need_actor])
            remaining_global = len(self._sessions) - len(evict_sids)
            if remaining_global >= max_global:
                need_more = remaining_global - max_global + 1
                extra_actor = evictable_actor_sids[need_actor:]
                if need_more > len(extra_actor):
                    return False, f"本机语音唤醒连接数已达上限（最多 {max_global} 路）", []
                evict_sids.extend(extra_actor[:need_more])

            evicted: list[tuple[Callable[[], Any], asyncio.Event | None]] = []
            for old_sid in evict_sids:
                rec = self._sessions.pop(old_sid, None)
                if rec and callable(rec.get("preempt")):
                    evicted.append((rec["preempt"], rec.get("done")))

            self._sessions[sid] = {"actor": who, "preempt": preempt_cb, "done": done_event}
            return True, "", evicted

    def release_wake_session(self, session_id: str) -> None:
        sid = str(session_id or "").strip()
        if not sid:
            return
        with self._lock:
            self._sessions.pop(sid, None)


def _http_to_ws_url(base_url: str, *, keyword: str = "", sensitivity: str = "") -> str:
    parsed = urlsplit(base_url.strip())
    scheme = "wss" if parsed.scheme == "https" else "ws"
    params: dict[str, str] = {}
    if keyword:
        params["keyword"] = keyword
    if sensitivity:
        params["sensitivity"] = sensitivity
    qs = f"?{urlencode(params)}" if params else ""
    return f"{scheme}://{parsed.netloc}/v1/audio/wake-ws{qs}"


async def run_wake_ws_proxy(
    websocket: WebSocket,
    *,
    engine: Any,
    wake_broker: WakeTicketBroker,
    session_id: str,
    preempt_event: asyncio.Event | None = None,
) -> None:
    """将已通过五道鉴权的浏览器唤醒 WS 流安全桥接至本机回环 18081 KWS 端点。"""
    preempted = False
    try:
        stt_cfg = local_stt_config()
        base = stt_cfg["base_url"]
        api_key = stt_cfg["api_key"]
        if not _is_loopback_url(base):
            await websocket.send_json({"type": "error", "message": "唤醒服务仅允许本机回环地址"})
            await websocket.close(code=4403)
            return
        if not api_key:
            await websocket.send_json({"type": "error", "message": "缺少本机 local_ai.key，拒绝启动唤醒引擎"})
            await websocket.close(code=4403)
            return

        if preempt_event is not None and preempt_event.is_set():
            preempted = True
            try:
                await websocket.send_json({"type": "preempted", "code": 4409, "message": "已由新打开的页面接管语音唤醒"})
                await websocket.close(code=4409)
            except Exception:
                pass
            return

        wake_cfg = load_wake_config(getattr(getattr(engine, "cfg", None), "data_dir", None))
        upstream_url = _http_to_ws_url(
            base,
            keyword=wake_cfg["keyword"],
            sensitivity=wake_cfg["sensitivity"],
        )
        audio_bucket = _TokenBucket(WAKE_PCM_BYTES_PER_SEC, WAKE_PCM_BURST_BYTES)
        ctrl_bucket = _TokenBucket(WAKE_CTRL_RATE_PER_SEC, WAKE_CTRL_BURST)
        ws_send_lock = asyncio.Lock()
        up_send_lock = asyncio.Lock()
        closing = asyncio.Event()

        async def _ws_send_json(payload: dict[str, Any]) -> None:
            async with ws_send_lock:
                await websocket.send_json(payload)

        try:
            upstream_conn = await websockets.connect(
                upstream_url,
                additional_headers={"Authorization": f"Bearer {api_key}"},
                origin=None,
                proxy=None,
                open_timeout=4.0,
                max_size=262144,
            )
            async with upstream_conn as up_ws:
                target_kw = wake_cfg["keyword"]
                target_sens = wake_cfg["sensitivity"]
                target_epoch: int | None = None
                pending_browser_config = False
                ready_published = False
                awaiting_sync_ready = False
                inflight_sync_configs = 0

                async def _up_send(payload: bytes | str) -> None:
                    async with up_send_lock:
                        await up_ws.send(payload)

                async def _browser_to_upstream() -> None:
                    nonlocal awaiting_sync_ready, inflight_sync_configs, target_kw, target_sens, target_epoch, pending_browser_config
                    while not closing.is_set():
                        try:
                            pkt = await websocket.receive()
                        except WebSocketDisconnect:
                            return
                        if pkt.get("type") == "websocket.disconnect":
                            return
                        raw_bytes = pkt.get("bytes")
                        if raw_bytes is not None:
                            blen = len(raw_bytes)
                            if blen > MAX_WAKE_PCM_BYTES:
                                await websocket.close(code=1009)
                                return
                            if blen < 2 or (blen % 2) != 0:
                                continue
                            if not audio_bucket.allow(float(blen)):
                                await websocket.close(code=4429)
                                return
                            # 握手对齐发布 ready 前不向上游灌入 PCM，防止上游重配清零导致 end_sample 偏移
                            if not ready_published:
                                continue
                            await _up_send(bytes(raw_bytes))
                            continue

                        raw_text = pkt.get("text")
                        if raw_text is None:
                            continue
                        if len(raw_text.encode("utf-8", errors="ignore")) > MAX_WAKE_TEXT_BYTES:
                            await websocket.close(code=1009)
                            return
                        try:
                            ev = json.loads(raw_text)
                        except Exception:
                            continue
                        if not isinstance(ev, dict):
                            continue
                        etype = str(ev.get("type") or "").strip().lower()
                        if not ctrl_bucket.allow(1.0):
                            if etype in {"reset", "config"}:
                                # 严禁静默丢弃 reset/config 导致前后端 epoch 永久错位，触发 4429 干净重连
                                await websocket.close(code=4429)
                                return
                            continue
                        if etype in {"reset", "ping"}:
                            out_ev: dict[str, Any] = {"type": etype}
                            if etype == "reset" and isinstance(ev.get("epoch"), int):
                                out_ev["epoch"] = int(ev["epoch"])
                            await _up_send(json.dumps(out_ev))
                        elif etype == "config":
                            try:
                                kw = validate_wake_keyword_format(str(ev.get("keyword") or target_kw))
                            except ValueError as exc:
                                await _ws_send_json({"type": "error", "message": str(exc)})
                                continue
                            sens = str(ev.get("sensitivity") or target_sens).strip().lower()
                            if sens not in WAKE_SENSITIVITIES:
                                sens = DEFAULT_WAKE_SENSITIVITY
                            target_kw = kw
                            target_sens = sens
                            cfg_ev: dict[str, Any] = {"type": "config", "keyword": kw, "sensitivity": sens}
                            if isinstance(ev.get("epoch"), int):
                                target_epoch = int(ev["epoch"])
                                cfg_ev["epoch"] = target_epoch
                            else:
                                target_epoch = None
                            if not ready_published:
                                pending_browser_config = True
                                awaiting_sync_ready = True
                                inflight_sync_configs += 1
                            await _up_send(json.dumps(cfg_ev, ensure_ascii=False))

                async def _upstream_to_browser() -> None:
                    nonlocal awaiting_sync_ready, inflight_sync_configs, ready_published, pending_browser_config
                    async for raw in up_ws:
                        txt = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                        try:
                            ev = json.loads(txt)
                        except Exception:
                            continue
                        if not isinstance(ev, dict):
                            continue
                        etype = str(ev.get("type") or "").strip().lower()
                        if etype == "ready" and not ready_published:
                            up_kw = str(ev.get("keyword") or "").strip()
                            up_sens = str(ev.get("sensitivity") or "").strip().lower()
                            needs_sync = (
                                (up_kw and up_kw != target_kw)
                                or (up_sens and up_sens != target_sens)
                                or (target_epoch is not None)
                            )
                            if needs_sync:
                                awaiting_sync_ready = True
                                if not pending_browser_config:
                                    inflight_sync_configs += 1
                                    sync_ev: dict[str, Any] = {
                                        "type": "config",
                                        "keyword": target_kw,
                                        "sensitivity": target_sens,
                                    }
                                    if target_epoch is not None:
                                        sync_ev["epoch"] = target_epoch
                                    await _up_send(json.dumps(sync_ev, ensure_ascii=False))
                                continue
                            ready_published = True
                        elif etype == "config_ok" and awaiting_sync_ready:
                            ok_kw = str(ev.get("keyword") or "").strip()
                            ok_sens = str(ev.get("sensitivity") or "").strip().lower()
                            ok_epoch = ev.get("epoch")
                            kw_match = not ok_kw or ok_kw == target_kw
                            sens_match = not ok_sens or ok_sens == target_sens
                            epoch_match = target_epoch is None or ok_epoch is None or ok_epoch == target_epoch
                            if not (kw_match and sens_match and epoch_match):
                                inflight_sync_configs = max(0, inflight_sync_configs - 1)
                                if inflight_sync_configs == 0:
                                    pending_browser_config = False
                                    awaiting_sync_ready = False
                                continue
                            inflight_sync_configs = 0
                            pending_browser_config = False
                            awaiting_sync_ready = False
                            ready_published = True
                            out_ready: dict[str, Any] = {
                                "type": "ready",
                                "keyword": ok_kw or target_kw,
                                "pinyin": str(ev.get("pinyin") or (wake_cfg.get("pinyin") if target_kw == wake_cfg["keyword"] else "") or ""),
                                "sensitivity": ok_sens or target_sens,
                                "sample_rate": 16000,
                            }
                            if isinstance(ok_epoch, int):
                                out_ready["epoch"] = ok_epoch
                            await _ws_send_json(out_ready)
                            continue
                        elif etype == "error" and awaiting_sync_ready:
                            inflight_sync_configs = max(0, inflight_sync_configs - 1)
                            if inflight_sync_configs == 0:
                                pending_browser_config = False
                                awaiting_sync_ready = False
                        await _ws_send_json(ev)

                t_in = asyncio.create_task(_browser_to_upstream())
                t_out = asyncio.create_task(_upstream_to_browser())
                tasks: list[asyncio.Task[Any]] = [t_in, t_out]
                t_pre: asyncio.Task[Any] | None = None
                if preempt_event is not None:
                    t_pre = asyncio.create_task(preempt_event.wait())
                    tasks.append(t_pre)
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                closing.set()
                for t in pending:
                    t.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
                if t_pre is not None and (t_pre in done or preempt_event.is_set()):
                    preempted = True
                else:
                    for t in done:
                        exc = t.exception()
                        if exc is not None:
                            raise exc
            if preempted:
                try:
                    await _ws_send_json({"type": "preempted", "code": 4409, "message": "已由新打开的页面接管语音唤醒"})
                    await websocket.close(code=4409)
                except Exception:
                    pass
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            log.info("唤醒 WS 代理中断：%s", str(exc)[:120])
            try:
                await _ws_send_json({"type": "error", "message": "本机语音唤醒引擎未启动或不可用（127.0.0.1:18081）"})
            except Exception:
                pass
    finally:
        wake_broker.release_wake_session(session_id)
        if not preempted:
            try:
                await websocket.close()
            except Exception:
                pass
