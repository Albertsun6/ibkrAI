"""AI 副驾会话记忆与受控动作无敏审计持久化模块（复用 SerializedConnection 短事务）。"""

from __future__ import annotations

import json
import re
from typing import Any

from ibkr_engine.db import transaction
from ibkr_engine.models import mask_account

_RAW_ACCT_RE = re.compile(r"\b(DU|U)(\d{4,})\b", re.IGNORECASE)
_DATA_URI_RE = re.compile(r"data:(?:audio|image)/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]+", re.IGNORECASE)
_LONG_B64_RE = re.compile(r"[A-Za-z0-9+/]{128,}={0,2}")


def sanitize_ai_text(text: Any, *, max_len: int = 12000) -> str:
    """脱敏账户号、清除控制字符并清除误传入的媒体 base64 串，禁止敏感原文落盘。"""
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", str(text or ""))
    if not s:
        return ""
    s = _DATA_URI_RE.sub("[已脱敏媒体]", s)
    s = _LONG_B64_RE.sub("[已脱敏载荷]", s)
    s = _RAW_ACCT_RE.sub(lambda m: mask_account(m.group(0).upper()), s)
    if len(s) > max_len:
        return s[:max_len] + "…"
    return s


def _sanitize_attachments_meta(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw[:6]:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip().lower()
        mime = str(item.get("mime_type") or "").strip().lower()
        try:
            size = max(0, int(item.get("bytes") or 0))
        except (TypeError, ValueError):
            size = 0
        if kind in {"audio", "image"} or mime:
            out.append({"kind": kind or "media", "mime_type": mime[:64], "bytes": size})
    return out


def _sanitize_tools(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:24]:
        if isinstance(item, str) and item.strip():
            out.append({"tool": item.strip()[:64], "label": ""})
        elif isinstance(item, dict) and str(item.get("tool") or "").strip():
            out.append(
                {
                    "tool": str(item.get("tool") or "").strip()[:64],
                    "label": sanitize_ai_text(item.get("label") or "", max_len=64),
                }
            )
    return out


def sanitize_audit_value(val: Any, *, max_len: int = 400) -> str:
    """将工具入参或返回摘要脱敏为无敏短文本。"""
    if isinstance(val, (dict, list)):
        try:
            raw = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            raw = str(val)
    else:
        raw = str(val or "")
    return sanitize_ai_text(raw, max_len=max_len)


def upsert_ai_session(
    conn: Any,
    clock: Any,
    session_id: str,
    provider: str,
    title: str = "",
    summary: str = "",
) -> None:
    sid = str(session_id or "").strip()[:80]
    if not sid:
        return
    now = clock.now_utc().isoformat()
    clean_prov = str(provider or "").strip()[:64] or "gemini-4-hydrogen"
    clean_title = sanitize_ai_text(title, max_len=80).replace("\n", " ").strip()
    clean_sum = sanitize_ai_text(summary, max_len=300).strip()
    with transaction(conn):
        conn.execute(
            "INSERT INTO ai_sessions (session_id, provider, title, summary, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "provider = excluded.provider, "
            "title = CASE WHEN ai_sessions.title = '' THEN excluded.title ELSE ai_sessions.title END, "
            "summary = CASE WHEN excluded.summary != '' THEN excluded.summary ELSE ai_sessions.summary END, "
            "updated_at = excluded.updated_at",
            (sid, clean_prov, clean_title, clean_sum, now, now),
        )


def append_ai_message(
    conn: Any,
    clock: Any,
    session_id: str,
    role: str,
    content: str,
    *,
    provider: str = "",
    attachments_meta: list[dict[str, Any]] | None = None,
    tools: list[Any] | None = None,
    title_hint: str = "",
) -> None:
    sid = str(session_id or "").strip()[:80]
    if not sid:
        return
    clean_role = "assistant" if str(role or "").strip().lower() in {"model", "assistant"} else "user"
    clean_prov = str(provider or "").strip()[:64] or "gemini-4-hydrogen"
    clean_att = _sanitize_attachments_meta(attachments_meta or [])
    clean_tools = _sanitize_tools(tools or [])
    clean_text = sanitize_ai_text(content, max_len=12000).strip()
    if not clean_text and clean_att:
        kinds = {a["kind"] for a in clean_att}
        if "audio" in kinds and "image" in kinds:
            clean_text = "[语音与截图提问]"
        elif "audio" in kinds:
            clean_text = "[原生语音提问]"
        else:
            clean_text = "[截图提问]"
    if not clean_text and not clean_tools:
        return

    now = clock.now_utc().isoformat()
    title_src = sanitize_ai_text(title_hint or (clean_text if clean_role == "user" else ""), max_len=48)
    title_src = title_src.replace("\n", " ").strip()
    summary_src = sanitize_ai_text(clean_text, max_len=120).replace("\n", " ").strip() if clean_role == "user" else ""

    with transaction(conn):
        conn.execute(
            "INSERT INTO ai_sessions (session_id, provider, title, summary, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "provider = excluded.provider, "
            "title = CASE WHEN ai_sessions.title = '' AND excluded.title != '' THEN excluded.title ELSE ai_sessions.title END, "
            "summary = CASE WHEN excluded.summary != '' THEN excluded.summary ELSE ai_sessions.summary END, "
            "updated_at = excluded.updated_at",
            (sid, clean_prov, title_src, summary_src, now, now),
        )
        conn.execute(
            "INSERT INTO ai_messages (session_id, role, provider, content, attachments_meta, tools_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                sid,
                clean_role,
                clean_prov,
                clean_text,
                json.dumps(clean_att, ensure_ascii=False),
                json.dumps(clean_tools, ensure_ascii=False),
                now,
            ),
        )


def append_ai_turn(
    conn: Any,
    clock: Any,
    session_id: str,
    user_content: str,
    assistant_content: str,
    *,
    provider: str = "tier0",
    tools: list[Any] | None = None,
    title_hint: str = "",
) -> None:
    """在单事务中原子落盘整轮 user + assistant 对话，严禁留下半轮半写状态。"""
    sid = str(session_id or "").strip()[:80]
    if not sid:
        return
    clean_prov = str(provider or "").strip()[:64] or "tier0"
    clean_user = sanitize_ai_text(user_content, max_len=12000).strip()
    clean_assistant = sanitize_ai_text(assistant_content, max_len=12000).strip()
    clean_tools = _sanitize_tools(tools or [])
    if not clean_user or (not clean_assistant and not clean_tools):
        return
    now = clock.now_utc().isoformat()
    title_src = sanitize_ai_text(title_hint or clean_user, max_len=48).replace("\n", " ").strip()
    summary_src = sanitize_ai_text(clean_user, max_len=120).replace("\n", " ").strip()
    empty_att = "[]"
    tools_json = json.dumps(clean_tools, ensure_ascii=False)

    with transaction(conn):
        conn.execute(
            "INSERT INTO ai_sessions (session_id, provider, title, summary, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "provider = excluded.provider, "
            "title = CASE WHEN ai_sessions.title = '' AND excluded.title != '' THEN excluded.title ELSE ai_sessions.title END, "
            "summary = CASE WHEN excluded.summary != '' THEN excluded.summary ELSE ai_sessions.summary END, "
            "updated_at = excluded.updated_at",
            (sid, clean_prov, title_src, summary_src, now, now),
        )
        conn.execute(
            "INSERT INTO ai_messages (session_id, role, provider, content, attachments_meta, tools_json, created_at) "
            "VALUES (?, 'user', ?, ?, ?, '[]', ?)",
            (sid, clean_prov, clean_user, empty_att, now),
        )
        conn.execute(
            "INSERT INTO ai_messages (session_id, role, provider, content, attachments_meta, tools_json, created_at) "
            "VALUES (?, 'assistant', ?, ?, ?, ?, ?)",
            (sid, clean_prov, clean_assistant, empty_att, tools_json, now),
        )


def list_ai_sessions(conn: Any, limit: int = 20) -> list[dict[str, Any]]:
    cap = max(1, min(100, int(limit)))
    rows = conn.execute(
        "SELECT s.session_id, s.provider, s.title, s.summary, s.created_at, s.updated_at, "
        "(SELECT COUNT(*) FROM ai_messages m WHERE m.session_id = s.session_id) AS msg_count "
        "FROM ai_sessions s ORDER BY s.updated_at DESC LIMIT ?",
        (cap,),
    ).fetchall()
    return [
        {
            "session_id": str(r["session_id"]),
            "provider": str(r["provider"]),
            "title": str(r["title"] or "未命名会话"),
            "summary": str(r["summary"] or ""),
            "created_at": str(r["created_at"]),
            "updated_at": str(r["updated_at"]),
            "msg_count": int(r["msg_count"] or 0),
        }
        for r in rows
    ]


def get_ai_session_messages(conn: Any, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
    sid = str(session_id or "").strip()[:80]
    if not sid:
        return []
    cap = max(1, min(200, int(limit)))
    rows = conn.execute(
        "SELECT id, session_id, role, provider, content, attachments_meta, tools_json, created_at "
        "FROM ai_messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
        (sid, cap),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in reversed(rows):
        try:
            att = json.loads(r["attachments_meta"] or "[]")
        except Exception:
            att = []
        try:
            tools = json.loads(r["tools_json"] or "[]")
        except Exception:
            tools = []
        out.append(
            {
                "id": int(r["id"]),
                "session_id": str(r["session_id"]),
                "role": str(r["role"]),
                "provider": str(r["provider"] or ""),
                "content": str(r["content"] or ""),
                "attachments_meta": att if isinstance(att, list) else [],
                "tools": tools if isinstance(tools, list) else [],
                "created_at": str(r["created_at"]),
            }
        )
    return out


def record_ai_tool_audit(
    conn: Any,
    clock: Any,
    *,
    run_id: str,
    session_id: str = "",
    provider: str = "",
    tool_name: str,
    ok: bool,
    args_summary: Any = "",
    result_summary: Any = "",
) -> None:
    now = clock.now_utc().isoformat()
    with transaction(conn):
        conn.execute(
            "INSERT INTO ai_tool_audit "
            "(run_id, session_id, provider, tool_name, ok, args_summary, result_summary, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(run_id or "")[:64],
                str(session_id or "")[:80],
                str(provider or "")[:64],
                str(tool_name or "")[:64],
                1 if ok else 0,
                sanitize_audit_value(args_summary, max_len=300),
                sanitize_audit_value(result_summary, max_len=500),
                now,
            ),
        )


def list_ai_tool_audit(conn: Any, limit: int = 50) -> list[dict[str, Any]]:
    cap = max(1, min(200, int(limit)))
    rows = conn.execute(
        "SELECT id, run_id, session_id, provider, tool_name, ok, args_summary, result_summary, created_at "
        "FROM ai_tool_audit ORDER BY id DESC LIMIT ?",
        (cap,),
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "run_id": str(r["run_id"]),
            "session_id": str(r["session_id"]),
            "provider": str(r["provider"]),
            "tool_name": str(r["tool_name"]),
            "ok": bool(r["ok"]),
            "args_summary": str(r["args_summary"]),
            "result_summary": str(r["result_summary"]),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]
