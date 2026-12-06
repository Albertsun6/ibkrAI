"""简报 1–5 分打分记录（网页和 Telegram 共用）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fengge.db import session


def rate_briefing(sqlite_path, briefing_id: int, rating: int, source: str) -> dict:
    try:
        value = int(rating)
    except (TypeError, ValueError):
        return {"ok": False, "error": "分数必须是 1–5 的整数"}
    if value < 1 or value > 5:
        return {"ok": False, "error": "分数必须是 1–5"}
    now = datetime.now(timezone.utc).isoformat()
    with session(sqlite_path) as conn:
        row = conn.execute("SELECT id, title FROM briefings WHERE id = ?", (briefing_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": f"找不到简报 #{briefing_id}"}
        conn.execute(
            "UPDATE briefings SET rating = ?, rated_at = ?, rating_source = ? WHERE id = ?",
            (value, now, source, briefing_id),
        )
    return {"ok": True, "briefing_id": briefing_id, "rating": value, "title": row["title"]}


def latest_unrated_briefing(sqlite_path, within_hours: int = 24) -> int | None:
    since = (datetime.now(timezone.utc) - timedelta(hours=within_hours)).isoformat()
    with session(sqlite_path) as conn:
        row = conn.execute(
            "SELECT id FROM briefings WHERE rating IS NULL AND created_at >= ? ORDER BY id DESC LIMIT 1",
            (since,),
        ).fetchone()
    return int(row["id"]) if row else None
