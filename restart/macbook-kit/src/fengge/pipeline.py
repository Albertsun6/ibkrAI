from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from fengge.claude_runner import ClaudeRunner, make_runner
from fengge.config import ConfigStore
from fengge.db import init_db, session
from fengge.feed import collect, render_payload
from fengge.ibkr_client import IBKRClient, make_ibkr
from fengge.catchup import SCHEDULED_JOBS, claim, decide, finish, late_candidates, record_missed, sweep_missed
from fengge.notify import Notifier, build_notifier, send_briefing
from fengge.orders import handle_paper_violation, propose_and_guard
from fengge.timeutil import briefing_label, increment_interval_minutes, to_et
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


# 持仓体检、期权提醒这两份是按真实持仓快照写的，只做提醒，里面即使出现订单建议也不进入下单流程。
NO_ORDER_KINDS = {"health", "options"}


def run_pipeline(
    store: ConfigStore,
    kind: str,
    *,
    client: IBKRClient | None = None,
    runner: ClaudeRunner | None = None,
    notifier: Notifier | None = None,
    automated: bool = True,
    force: bool = False,
    late_note: str = "",
    fire_at: datetime | None = None,
) -> dict:
    cfg = store.current()
    init_db(cfg.sqlite_path)
    client = client or make_ibkr(cfg, role="feed")
    runner = runner or make_runner(cfg)
    notifier = notifier or build_notifier(cfg)
    snap = snapshot(cfg)
    notify_if_needed(cfg, snap, notifier, cfg.last_run_dir / "usage.flag")
    if automated and snap.hard_capped and not force:
        notifier.send("已跳过自动简报", "Claude 用量触及硬顶。手动运行仍可用。", level="warn")
        return {"ok": False, "skipped": "usage_hard_cap"}

    bundle = collect(cfg, client)
    if bundle.get("paper_violation"):
        handle_paper_violation(store, notifier, RuntimeError(bundle["paper_violation"]))
    for item in bundle["alerts"]:
        notifier.send(
            f"即时提醒：{item.title}",
            f"{item.summary}\n{item.url}\n分数 {item.score:.0f} 标的 {','.join(item.symbols)}",
            level="warn",
        )

    if kind == "update" and not bundle["news"] and not force:
        return {"ok": True, "skipped": "no_new_content", "news": 0}

    extras = ["health", "options"] if kind == "premarket" else []
    results = []
    for step in [kind, *extras]:
        payload = render_payload(step, bundle, cfg, late_note=late_note)
        command = COMMANDS.get(step, f"/{step}")
        briefing = runner.run(command, payload, model=cfg.claude_model)
        record_invocation(
            cfg.sqlite_path,
            kind=step,
            estimated_tokens=briefing.estimated_tokens,
            automated=automated,
        )
        title = briefing_label(step, fire_at)
        body = briefing.body
        if late_note:
            title = f"{title}（{late_note}）"
            if late_note not in body[:200]:
                body = f"【{late_note}】\n\n{body}"
        bid = save_briefing(cfg.sqlite_path, step, title, body, payload)
        send_briefing(notifier, bid, title, body)
        submitted = []
        if step in NO_ORDER_KINDS:
            if briefing.orders:
                notifier.send(
                    "已忽略订单建议",
                    f"{title} 是按真实持仓快照写的提醒，里面的 {len(briefing.orders)} 条订单建议不进入下单流程。",
                    level="info",
                )
        else:
            for order in briefing.orders:
                submitted.append(propose_and_guard(store, order, notifier))
        results.append({"kind": step, "briefing_id": bid, "title": title, "orders": submitted})

    mark_ran(cfg, kind)
    return {"ok": True, "results": results, "news": len(bundle["news"])}


def _run_scheduled_decision(store: ConfigStore, decision, *, automated: bool, runner=None, client=None, notifier=None) -> dict:
    cfg = store.current()
    if not claim(cfg.sqlite_path, decision.job, decision.fire_at):
        return {"ok": True, "skipped": "claimed_by_other"}
    try:
        result = run_pipeline(
            store,
            decision.job,
            automated=automated,
            late_note=decision.late_note(),
            fire_at=decision.fire_at,
            runner=runner,
            client=client,
            notifier=notifier,
        )
    except Exception as exc:
        finish(cfg.sqlite_path, decision.job, decision.fire_at, "failed", f"{type(exc).__name__}: {exc}")
        raise
    status = ("late" if decision.kind == "late" else "ran") if result.get("ok") else "skipped"
    finish(cfg.sqlite_path, decision.job, decision.fire_at, status, str(result.get("skipped", "")))
    result["schedule"] = {"job": decision.job, "fire_at": decision.fire_key, "status": status}
    return result


def dispatch(store: ConfigStore, job: str, *, force: bool = False, automated: bool = True,
             now: datetime | None = None, runner=None, client=None, notifier=None) -> dict:
    cfg = store.current()
    init_db(cfg.sqlite_path)
    now = now or datetime.now(timezone.utc)
    if job == "increment":
        # 顺便补发睡眠期间错过、仍在有效期内的定时简报，并把过期的记成漏发。
        extra = {}
        missed = sweep_missed(now, cfg)
        if missed:
            extra["missed"] = [(j, f.isoformat()) for j, f in missed]
        for decision in late_candidates(now, cfg):
            extra.setdefault("catchup", []).append(
                _run_scheduled_decision(store, decision, automated=automated, runner=runner, client=client, notifier=notifier)
            )
        interval = increment_interval_minutes(
            now,
            calendar=cfg.calendar,
            jobs=cfg.jobs,
            regular_minutes=cfg.increment_regular_minutes,
            offhours_minutes=cfg.increment_offhours_minutes,
        )
        if interval is None and not force:
            return {"ok": True, "skipped": "outside_increment_window", **extra}
        wait = interval or cfg.increment_offhours_minutes
        if already_ran(cfg, "update", wait - 1) and not force:
            return {"ok": True, "skipped": "recent_increment", **extra}
        out = run_pipeline(store, "update", automated=automated, force=force, runner=runner, client=client, notifier=notifier)
        out.update(extra)
        return out
    if job not in COMMANDS:
        return {"ok": False, "error": f"unknown job {job}"}
    if force or job not in SCHEDULED_JOBS:
        return run_pipeline(store, job, automated=automated, force=force, runner=runner, client=client, notifier=notifier)
    decision = decide(job, now, cfg)
    if decision.kind in {"none", "done"}:
        return {"ok": True, "skipped": "not_due" if decision.kind == "none" else "already_ran", "et": to_et(now).isoformat()}
    if decision.kind == "missed":
        record_missed(cfg.sqlite_path, job, decision.fire_at)
        return {"ok": True, "skipped": "missed", "fire_at": decision.fire_key}
    return _run_scheduled_decision(store, decision, automated=automated, runner=runner, client=client, notifier=notifier)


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
