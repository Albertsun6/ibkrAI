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
AUTO_ROUTE_TOOL_NAME = "auto_route"
_ROUTE_REASON_ZH: dict[str, str] = {
    "local_fast_read_nav": "本地快读/导航",
    "pinned_cloud_thread": "锁定云端续聊",
    "cloud_only_trigger": "交易/期权/分析走云端",
    "prompt_too_long": "长文本转云端",
    "multimodal_cloud": "多模态直连云端",
    "local_offline_fallback_cloud": "本地离线回退云端",
    "local_error_fallback_cloud": "本地报错回退云端",
    "non_local_fallback_cloud": "常规问答转云端",
    "tier0_fastpath": "Tier-0 零模型直出",
}


def classify_ai_lane(provider: str) -> str:
    """将 AI provider 标识归类为状态页统一通道（tier0 / local / live / codex / cloud / other）。"""
    p = str(provider or "").strip().lower()
    if not p:
        return "other"
    if p == "tier0" or p.startswith("tier0"):
        return "tier0"
    if p == "local-llm" or p.startswith("local:"):
        return "local"
    if "live" in p:
        return "live"
    if p == "codex":
        return "codex"
    if p.startswith("gemini"):
        return "cloud"
    return "other"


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


def _parse_route_meta(args_summary: str, provider: str) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    raw = str(args_summary or "").strip()
    if raw.startswith("{"):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            meta = {}
    lane = classify_ai_lane(provider)
    target = str(meta.get("target") or "").strip().lower()
    if not target:
        if lane == "tier0":
            target = "tier0"
        elif lane == "local":
            target = "local"
        elif lane == "codex":
            target = "codex"
        else:
            target = "gemini"
    reason = str(meta.get("reason") or "").strip()
    return {
        "target": target,
        "reason": reason,
        "reason_zh": _ROUTE_REASON_ZH.get(reason, reason or "常规路由"),
        "pinned_cloud": bool(meta.get("pinned_cloud")),
        "fallback": bool(meta.get("fallback")),
        "from_target": str(meta.get("from_target") or "").strip().lower(),
    }


def summarize_ai_tool_audit(
    conn: Any,
    *,
    limit: int = 50,
    window_limit: int = 500,
) -> dict[str, Any]:
    """聚合最近 AI 工具调用成功率、通道分布、高频工具与 Auto 本地/云端路由摘要。"""
    item_cap = max(1, min(200, int(limit)))
    win_cap = max(1, min(1000, int(window_limit)))

    rows = conn.execute(
        "SELECT id, run_id, session_id, provider, tool_name, ok, args_summary, result_summary, created_at "
        "FROM ai_tool_audit ORDER BY id DESC LIMIT ?",
        (win_cap,),
    ).fetchall()
    total_tools_all = int(
        conn.execute(
            "SELECT COUNT(*) FROM ai_tool_audit WHERE tool_name != ?",
            (AUTO_ROUTE_TOOL_NAME,),
        ).fetchone()[0]
    )
    total_routes_all = int(
        conn.execute(
            "SELECT COUNT(*) FROM ai_tool_audit WHERE tool_name = ?",
            (AUTO_ROUTE_TOOL_NAME,),
        ).fetchone()[0]
    )

    msg_rows = conn.execute(
        "SELECT provider FROM ai_messages WHERE role = 'assistant' ORDER BY id DESC LIMIT ?",
        (win_cap,),
    ).fetchall()
    turns_by_lane: dict[str, int] = {
        "total": 0,
        "tier0": 0,
        "local": 0,
        "cloud": 0,
        "live": 0,
        "codex": 0,
        "other": 0,
    }
    for mr in msg_rows:
        lane = classify_ai_lane(str(mr["provider"] or ""))
        turns_by_lane["total"] += 1
        turns_by_lane[lane] = turns_by_lane.get(lane, 0) + 1

    tool_by_lane: dict[str, int] = {"tier0": 0, "local": 0, "cloud": 0, "live": 0, "codex": 0, "other": 0}
    tool_counts: dict[str, dict[str, int]] = {}
    tool_ok = 0
    tool_fail = 0
    recent_tools: list[dict[str, Any]] = []

    auto_local = 0
    auto_cloud = 0
    auto_tier0 = 0
    auto_fallback = 0
    reason_counts: dict[str, int] = {}
    recent_routes: list[dict[str, Any]] = []

    tool_rec_cap = min(item_cap, 20)
    route_rec_cap = min(item_cap, 15)

    for r in rows:
        prov = str(r["provider"] or "")
        tname = str(r["tool_name"] or "")
        ok_flag = bool(r["ok"])
        lane = classify_ai_lane(prov)

        if tname == AUTO_ROUTE_TOOL_NAME:
            meta = _parse_route_meta(str(r["args_summary"] or ""), prov)
            target = meta["target"]
            if target == "tier0" or lane == "tier0":
                auto_tier0 += 1
            elif target == "local" or lane == "local":
                auto_local += 1
            else:
                auto_cloud += 1
            if meta["fallback"]:
                auto_fallback += 1
            rk = meta["reason"] or "unspecified"
            reason_counts[rk] = reason_counts.get(rk, 0) + 1
            if len(recent_routes) < route_rec_cap:
                recent_routes.append(
                    {
                        "id": int(r["id"]),
                        "run_id": str(r["run_id"]),
                        "session_id": str(r["session_id"]),
                        "provider": prov,
                        "lane": lane,
                        "ok": ok_flag,
                        "created_at": str(r["created_at"]),
                        **meta,
                    }
                )
            continue

        if ok_flag:
            tool_ok += 1
        else:
            tool_fail += 1
        tool_by_lane[lane] = tool_by_lane.get(lane, 0) + 1
        tc = tool_counts.setdefault(tname, {"count": 0, "fail": 0})
        tc["count"] += 1
        if not ok_flag:
            tc["fail"] += 1
        if len(recent_tools) < tool_rec_cap:
            recent_tools.append(
                {
                    "id": int(r["id"]),
                    "run_id": str(r["run_id"]),
                    "session_id": str(r["session_id"]),
                    "provider": prov,
                    "lane": lane,
                    "tool_name": tname,
                    "ok": ok_flag,
                    "args_summary": str(r["args_summary"]),
                    "result_summary": str(r["result_summary"]),
                    "created_at": str(r["created_at"]),
                }
            )

    tool_total = tool_ok + tool_fail
    ok_rate_pct = round(tool_ok * 100.0 / tool_total, 1) if tool_total > 0 else 100.0
    top_tools = [
        {"tool_name": k, "count": v["count"], "fail": v["fail"]}
        for k, v in sorted(tool_counts.items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:6]
    ]
    by_reason = [
        {"reason": k, "label_zh": _ROUTE_REASON_ZH.get(k, k), "count": cnt}
        for k, cnt in sorted(reason_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    ]
    auto_total = auto_local + auto_cloud + auto_tier0

    return {
        "window_limit": win_cap,
        "tools": {
            "total": tool_total,
            "total_all": total_tools_all,
            "ok": tool_ok,
            "fail": tool_fail,
            "ok_rate_pct": ok_rate_pct,
            "by_lane": tool_by_lane,
            "top_tools": top_tools,
        },
        "routing": {
            "auto_total": auto_total,
            "auto_total_all": total_routes_all,
            "local_count": auto_local,
            "cloud_count": auto_cloud,
            "tier0_count": auto_tier0,
            "fallback_count": auto_fallback,
            "by_reason": by_reason,
            "turns_by_lane": turns_by_lane,
        },
        "recent_tools": recent_tools,
        "recent_routes": recent_routes,
    }


class EngineAIStoreMixin:
    """EngineStore AI 会话与工具审计持久化转发 Mixin。"""

    def upsert_ai_session(self, session_id: str, provider: str, title: str = "", summary: str = "") -> None:
        upsert_ai_session(self.conn, self.clock, session_id, provider, title=title, summary=summary)

    def append_ai_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        provider: str = "",
        attachments_meta: list[dict[str, Any]] | None = None,
        tools: list[Any] | None = None,
        title_hint: str = "",
    ) -> None:
        append_ai_message(
            self.conn,
            self.clock,
            session_id,
            role,
            content,
            provider=provider,
            attachments_meta=attachments_meta,
            tools=tools,
            title_hint=title_hint,
        )

    def list_ai_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        return list_ai_sessions(self.conn, limit=limit)

    def get_ai_session_messages(self, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
        return get_ai_session_messages(self.conn, session_id, limit=limit)

    def record_ai_tool_audit(
        self,
        *,
        run_id: str,
        session_id: str = "",
        provider: str = "",
        tool_name: str,
        ok: bool,
        args_summary: Any = "",
        result_summary: Any = "",
    ) -> None:
        record_ai_tool_audit(
            self.conn,
            self.clock,
            run_id=run_id,
            session_id=session_id,
            provider=provider,
            tool_name=tool_name,
            ok=ok,
            args_summary=args_summary,
            result_summary=result_summary,
        )

    def list_ai_tool_audit(self, limit: int = 50) -> list[dict[str, Any]]:
        return list_ai_tool_audit(self.conn, limit=limit)

    def summarize_ai_tool_audit(self, *, limit: int = 50, window_limit: int = 500) -> dict[str, Any]:
        return summarize_ai_tool_audit(self.conn, limit=limit, window_limit=window_limit)
