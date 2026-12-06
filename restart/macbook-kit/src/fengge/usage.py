from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fengge.config import AppConfig
from fengge.db import session
from fengge.models import UsageSnapshot
from fengge.notify import Notifier


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(round(len(text) / 4)))


def record_invocation(
    sqlite_path,
    *,
    kind: str,
    estimated_tokens: int,
    automated: bool,
    now: datetime | None = None,
) -> None:
    now = now or datetime.now(timezone.utc)
    with session(sqlite_path) as conn:
        conn.execute(
            "INSERT INTO usage_events (kind, estimated_tokens, created_at, automated) VALUES (?, ?, ?, ?)",
            (kind, int(estimated_tokens), now.isoformat(), 1 if automated else 0),
        )


def snapshot(cfg: AppConfig, now: datetime | None = None) -> UsageSnapshot:
    now = now or datetime.now(timezone.utc)
    start_5h = (now - timedelta(hours=5)).isoformat()
    start_week = (now - timedelta(days=7)).isoformat()
    with session(cfg.sqlite_path) as conn:
        row5 = conn.execute(
            """
            SELECT COUNT(*) AS n, COALESCE(SUM(estimated_tokens), 0) AS tokens
            FROM usage_events WHERE created_at >= ?
            """,
            (start_5h,),
        ).fetchone()
        roww = conn.execute(
            """
            SELECT COUNT(*) AS n, COALESCE(SUM(estimated_tokens), 0) AS tokens
            FROM usage_events WHERE created_at >= ?
            """,
            (start_week,),
        ).fetchone()
    snap = UsageSnapshot(
        window_5h_invocations=int(row5["n"]),
        window_5h_tokens=int(row5["tokens"]),
        week_invocations=int(roww["n"]),
        week_tokens=int(roww["tokens"]),
        as_of=now.isoformat(),
    )
    if snap.window_5h_invocations >= cfg.warn_invocations_5h:
        snap.warn = True
        snap.warn_reasons.append("5 小时窗口调用次数接近上限")
    if snap.window_5h_tokens >= cfg.warn_tokens_5h:
        snap.warn = True
        snap.warn_reasons.append("5 小时窗口估算 token 接近上限")
    if snap.week_invocations >= cfg.warn_invocations_week:
        snap.warn = True
        snap.warn_reasons.append("本周调用次数接近上限")
    if snap.week_tokens >= cfg.warn_tokens_week:
        snap.warn = True
        snap.warn_reasons.append("本周估算 token 接近上限")
    if snap.window_5h_invocations >= cfg.hard_invocations_5h:
        snap.hard_capped = True
        snap.hard_reasons.append("5 小时窗口调用次数已达硬顶")
    if snap.window_5h_tokens >= cfg.hard_tokens_5h:
        snap.hard_capped = True
        snap.hard_reasons.append("5 小时窗口估算 token 已达硬顶")
    if snap.week_invocations >= cfg.hard_invocations_week:
        snap.hard_capped = True
        snap.hard_reasons.append("本周调用次数已达硬顶")
    if snap.week_tokens >= cfg.hard_tokens_week:
        snap.hard_capped = True
        snap.hard_reasons.append("本周估算 token 已达硬顶")
    return snap


def notify_if_needed(cfg: AppConfig, snap: UsageSnapshot, notifier: Notifier, last_flag_path) -> None:
    from pathlib import Path

    path = Path(last_flag_path)
    key = "hard" if snap.hard_capped else "warn" if snap.warn else "ok"
    prev = path.read_text(encoding="utf-8") if path.exists() else ""
    if key == prev:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    if snap.hard_capped:
        notifier.send("Claude 用量已达硬顶", "；".join(snap.hard_reasons) + "。已暂停自动简报，手动命令仍可用。", level="error")
    elif snap.warn:
        notifier.send("Claude 用量接近警告线", "；".join(snap.warn_reasons), level="warn")
