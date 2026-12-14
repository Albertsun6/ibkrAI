"""Gemini 多轮会话历史清洗、成对工具滑窗与内存载荷压缩。"""

from __future__ import annotations

from contextlib import contextmanager
import threading
from typing import Any

import httpx

_REAL_HTTPX_CLIENT = httpx.Client
_SYNC_POOL_LOCK = threading.Lock()
_SYNC_HTTP_POOLS: dict[str, httpx.Client] = {}
TERMINAL_FAST_TOOLS: frozenset[str] = frozenset(
    {"prepare_order_preview", "prepare_order_action_preview", "manage_watchlist", "ui_navigate", "ui_control"}
)


def evict_gemini_http_client(proxy_url: str | None, failed_client: Any = None) -> None:
    """连接级异常时仅驱逐匹配的失败客户端实例，不强行关闭正在被并发流读取的连接。"""
    key = str(proxy_url or "")
    with _SYNC_POOL_LOCK:
        cur = _SYNC_HTTP_POOLS.get(key)
        if cur is not None and (failed_client is None or cur is failed_client):
            _SYNC_HTTP_POOLS.pop(key, None)


@contextmanager
def borrow_gemini_http_client(httpx_mod: Any, client_kwargs: dict[str, Any], *, api_key: str = ""):
    """复⽤按 proxy_url 分桶的进程级 httpx.Client；单测桩替换 Client 时自动退回原上下文。"""
    if getattr(httpx_mod, "Client", None) is not _REAL_HTTPX_CLIENT:
        with httpx_mod.Client(**client_kwargs) as client:
            yield client, None
        return
    proxy_key = str(client_kwargs.get("proxy") or "")
    with _SYNC_POOL_LOCK:
        client = _SYNC_HTTP_POOLS.get(proxy_key)
        if client is None or client.is_closed:
            pool_kw: dict[str, Any] = {
                "timeout": float(client_kwargs.get("timeout") or 60.0),
                "limits": httpx.Limits(max_keepalive_connections=8, max_connections=16, keepalive_expiry=90.0),
            }
            if proxy_key:
                pool_kw["proxy"] = proxy_key
            client = _REAL_HTTPX_CLIENT(**pool_kw)
            _SYNC_HTTP_POOLS[proxy_key] = client
    req_hdrs = {"x-goog-api-key": api_key} if api_key else dict(client_kwargs.get("headers") or {})
    yield client, req_hdrs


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


def _msg_has_fn_call(msg: Any) -> bool:
    if not isinstance(msg, dict):
        return False
    return any(isinstance(p, dict) and isinstance(p.get("functionCall"), dict) for p in (msg.get("parts") or []))


def _msg_has_fn_resp(msg: Any) -> bool:
    if not isinstance(msg, dict):
        return False
    return any(isinstance(p, dict) and isinstance(p.get("functionResponse"), dict) for p in (msg.get("parts") or []))


def _sanitize_gemini_contents(
    contents: list[dict[str, Any]],
    *,
    max_messages: int = 24,
    allow_trailing_fn_resp: bool = False,
) -> list[dict[str, Any]]:
    """保证发往 Gemini 的 contents 满足成对工具调用与角色轮次不变量，绝不因滑窗截断产出孤儿 functionResponse。"""
    if not isinstance(contents, list) or not contents:
        return []
    raw_slice = list(contents[-max_messages:]) if (max_messages > 0 and len(contents) > max_messages) else list(contents)

    start_idx = 0
    while start_idx < len(raw_slice):
        m = raw_slice[start_idx]
        if isinstance(m, dict) and str(m.get("role") or "") == "user" and not _msg_has_fn_resp(m) and (m.get("parts") or []):
            break
        start_idx += 1
    aligned = raw_slice[start_idx:]

    out: list[dict[str, Any]] = []
    for msg in aligned:
        if not isinstance(msg, dict):
            continue
        parts = msg.get("parts") or []
        if not isinstance(parts, list) or not parts:
            continue
        role = str(msg.get("role") or "user")
        has_resp = _msg_has_fn_resp(msg)

        if has_resp:
            if role == "user" and out and out[-1].get("role") == "model" and _msg_has_fn_call(out[-1]):
                out.append(msg)
            continue

        if out and out[-1].get("role") == "model" and _msg_has_fn_call(out[-1]):
            out.pop()

        if out and out[-1].get("role") == role and role == "user" and not _msg_has_fn_resp(out[-1]):
            out[-1] = msg
            continue

        out.append(msg)

    while out:
        tail = out[-1]
        if tail.get("role") == "model" and _msg_has_fn_call(tail):
            out.pop()
            continue
        if not allow_trailing_fn_resp and tail.get("role") == "user" and _msg_has_fn_resp(tail):
            out.pop()
            continue
        break

    return out


def _compact_thread_for_ram(contents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """内存缓存中剥离多 MB 音频/图片 inlineData 载荷，防止进程内存膨胀。"""
    sanitized = _sanitize_gemini_contents(contents, max_messages=24, allow_trailing_fn_resp=False)
    compacted: list[dict[str, Any]] = []
    for msg in sanitized:
        if not isinstance(msg, dict):
            continue
        new_parts: list[dict[str, Any]] = []
        for p in (msg.get("parts") or []):
            if isinstance(p, dict) and "inlineData" in p:
                mime = str((p.get("inlineData") or {}).get("mimeType") or "")
                tag = "[已附原生音频]" if mime.startswith("audio/") else "[已附截图]"
                new_parts.append({"text": tag})
            elif isinstance(p, dict) and isinstance(p.get("text"), str) and "【股票中英实体词典" in p["text"] and "【原生语音直通协议】" in p["text"]:
                new_parts.append({"text": "[原生语音指令]"})
            else:
                new_parts.append(p)
        if new_parts:
            compacted.append({"role": msg.get("role", "user"), "parts": new_parts})
    return _sanitize_gemini_contents(compacted, max_messages=24, allow_trailing_fn_resp=False)


def _load_sqlite_text_history(tid: str, engine: Any, limit: int = 12) -> list[dict[str, Any]]:
    store = getattr(engine, "store", None)
    getter = getattr(store, "get_ai_session_messages", None)
    if callable(getter):
        try:
            rows = getter(tid, limit=limit)
            out: list[dict[str, Any]] = []
            for r in rows:
                role = "model" if r.get("role") == "assistant" else "user"
                txt = str(r.get("content") or "").strip()
                if txt:
                    out.append({"role": role, "parts": [{"text": txt}]})
            if out:
                return _sanitize_gemini_contents(out, max_messages=limit, allow_trailing_fn_resp=False)
        except Exception:
            pass
    return []


LIVE_END_SESSION_TOOL_NAME = "end_live_session"
LIVE_END_SESSION_DECL: dict[str, Any] = {
    "name": LIVE_END_SESSION_TOOL_NAME,
    "description": (
        "当用户明确要求关闭、结束或挂断当前实时语音对话，或要求退下、回到旺财待命状态时调用。"
        "仅用于结束当前实时语音通话；若用户在讨论撤销交易挂单、关闭止损止盈、关闭界面弹窗/菜单或进行假设性提问，严禁调用。"
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "return_to_wake": {
                "type": "BOOLEAN",
                "description": "挂断后是否切回旺财语音唤醒待命状态，默认 true",
            },
            "reason": {
                "type": "STRING",
                "description": "简短中文结束原因（可选）",
            },
        },
    },
    "behavior": "NON_BLOCKING",
}


def build_end_live_session_packets(fid: Any, fargs: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """构造 end_live_session 的上游 toolResponse 与浏览器端 session_end 事件。"""
    ret_raw = fargs.get("return_to_wake")
    switch_wake = True if ret_raw is None else bool(ret_raw)
    reason_txt = str(fargs.get("reason") or "").strip()[:80]
    end_res = {
        "ok": True,
        "ending_session": True,
        "return_to_wake": switch_wake,
        "instruction": "请用一句简短自然中文道别（如：好的，已切回旺财待命），不要反问或暴露工具名。",
    }
    entry: dict[str, Any] = {"name": LIVE_END_SESSION_TOOL_NAME, "response": {"result": end_res}}
    if fid is not None:
        entry["id"] = fid
    tool_resp = {"toolResponse": {"functionResponses": [entry]}}
    browser_ev = {"type": "session_end", "switch_to_wake": switch_wake, "reason": reason_txt}
    return tool_resp, browser_ev
