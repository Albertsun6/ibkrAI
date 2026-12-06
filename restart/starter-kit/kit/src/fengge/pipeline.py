from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from fengge.claude_runner import ClaudeRunner, make_runner
from fengge.config import ConfigStore
from fengge.db import init_db, session
from fengge.feed import collect, render_payload
from fengge.ibkr_client import IBKRClient, make_ibkr
from fengge.notify import Notifier, build_notifier
from fengge.orders import propose_and_guard
from fengge.timeutil import briefing_label, increment_interval_minutes, should_run_scheduled, to_et
from fengge.usage import notify_if_needed, record_invocation, snapshot


COMMANDS = {
    "overnight": "/overnight",
    "preopen": "/preopen",
    "premarket": "/premarket",
    "macro": "/macro",
    "postopen": "/postopen",
    "update": "/update",
    "health": "/health",
    "options": "/options",
}


def save_briefing(sqlite_path, kind: str, title: str, body: str, payload: str) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with session(sqlite_path) as conn:
        cur = conn.execute(
            "INSERT INTO briefings (kind, title, body, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (kind, title, body, payload, now),
        )
        return int(cur.lastrowid)


def last_run_path(cfg, name: str) -> Path:
    return Path(cfg.last_run_dir) / f"{name}.stamp"


def already_ran(cfg, name: str, window_minutes: int) -> bool:
    path = last_run_path(cfg, name)
    if not path.exists():
        return False
    try:
        prev = datetime.fromisoformat(path.read_text(encoding="utf-8").strip())
    except ValueError:
        return False
    now = datetime.now(timezone.utc)
    return (now - prev).total_seconds() < window_minutes * 60


def mark_ran(cfg, name: str) -> None:
    path = last_run_path(cfg, name)
    path.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")


def run_pipeline(
    store: ConfigStore,
    kind: str,
    *,
    client: IBKRClient | None = None,
    runner: ClaudeRunner | None = None,
    notifier: Notifier | None = None,
    automated: bool = True,
    force: bool = False,
) -> dict:
    cfg = store.current()
    init_db(cfg.sqlite_path)
    client = client or make_ibkr(cfg)
    runner = runner or make_runner(cfg)
    notifier = notifier or build_notifier(cfg)
    snap = snapshot(cfg)
    notify_if_needed(cfg, snap, notifier, cfg.last_run_dir / "usage.flag")
    if automated and snap.hard_capped and not force:
        notifier.send("已跳过自动简报", "Claude 用量触及硬顶。手动运行仍可用。", level="warn")
        return {"ok": False, "skipped": "usage_hard_cap"}

    bundle = collect(cfg, client)
    high = bundle["alerts"]
    for item in high:
        notifier.send(
            f"即时提醒：{item.title}",
            f"{item.summary}\n{item.url}\n分数 {item.score:.0f} 标的 {','.join(item.symbols)}",
            level="warn",
        )

    if kind == "update" and not bundle["news"] and not force:
        return {"ok": True, "skipped": "no_new_content", "news": 0}

    if kind == "premarket":
        extras = ["health", "options"]
    else:
        extras = []

    results = []
    for step in [kind, *extras]:
        payload = render_payload(step, bundle, cfg)
        command = COMMANDS.get(step, f"/{step}")
        briefing = runner.run(command, payload, model=cfg.claude_model)
        record_invocation(
            cfg.sqlite_path,
            kind=step,
            estimated_tokens=briefing.estimated_tokens,
            automated=automated,
        )
        bid = save_briefing(cfg.sqlite_path, step, briefing_label(step), briefing.body, payload)
        notifier.send(briefing_label(step), briefing.body[:1500], level="info")
        submitted = []
        for order in briefing.orders:
            submitted.append(propose_and_guard(store, order, notifier))
        results.append({"kind": step, "briefing_id": bid, "orders": submitted})

    mark_ran(cfg, kind)
    return {"ok": True, "results": results, "news": len(bundle["news"])}


def dispatch(store: ConfigStore, job: str, *, force: bool = False, automated: bool = True) -> dict:
    cfg = store.current()
    now = datetime.now(timezone.utc)
    if job == "increment":
        interval = increment_interval_minutes(
            now,
            calendar=cfg.calendar,
            jobs=cfg.jobs,
            regular_minutes=cfg.increment_regular_minutes,
            offhours_minutes=cfg.increment_offhours_minutes,
        )
        if interval is None and not force:
            return {"ok": True, "skipped": "outside_increment_window"}
        wait = interval or cfg.increment_offhours_minutes
        if already_ran(cfg, "update", wait - 1) and not force:
            return {"ok": True, "skipped": "recent_increment"}
        return run_pipeline(store, "update", automated=automated, force=force)
    if job not in COMMANDS:
        return {"ok": False, "error": f"unknown job {job}"}
    if not force and not should_run_scheduled(
        job,
        now,
        calendar=cfg.calendar,
        macro_dates=cfg.macro_dates,
        window_minutes=cfg.due_window_minutes,
        jobs=cfg.jobs,
        saturday_overnight=cfg.saturday_overnight,
    ):
        return {"ok": True, "skipped": "not_due", "et": to_et(now).isoformat()}
    if already_ran(cfg, job, cfg.due_window_minutes) and not force:
        return {"ok": True, "skipped": "already_ran"}
    return run_pipeline(store, job, automated=automated, force=force)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a feed + briefing job")
    parser.add_argument(
        "job",
        nargs="?",
        default="update",
        help="overnight|preopen|premarket|macro|postopen|update|increment|health|options",
    )
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--live-claude", action="store_true", help="Use the real Claude Code CLI")
    parser.add_argument("--live-ibkr", action="store_true", help="Use the real IBKR connection")
    parser.add_argument("--manual", action="store_true", help="Count as manual (not paused by hard cap)")
    args = parser.parse_args(argv)
    store = ConfigStore()
    if args.live_claude:
        store.base.mock_claude = False
        store.update({"mock_claude": False})
    if args.live_ibkr:
        store.base.mock_ibkr = False
        store.update({"mock_ibkr": False})
    result = dispatch(store, args.job, force=args.force, automated=not args.manual)
    print(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
