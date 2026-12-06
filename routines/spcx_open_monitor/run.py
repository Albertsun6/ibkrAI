"""命令行入口。默认只打印报告。--publish 才写入 claude/reports。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from routines.spcx_open_monitor.config import DEFAULT_PATH, Config, load_config
from routines.spcx_open_monitor.last_run import TASK, dump_json, is_failed, merge_last_run, normalize_at
from routines.spcx_open_monitor.monitor import LAST_RUN_PATH, SEEN_PATH, build_outputs, report_path
from routines.spcx_open_monitor.publish import (
    GitFailure,
    assert_safe_branch,
    commit_and_push,
    fetch_branch,
    scrub_secrets,
    show_file,
)
from routines.spcx_open_monitor.report import with_publish_failure
from routines.spcx_open_monitor.session import in_monitor_window
from routines.spcx_open_monitor.yahoo import fetch_minute_and_daily

BRANCH = "claude/reports"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def parse_now(text: str | None) -> datetime:
    if not text:
        return datetime.now(timezone.utc)
    stamp = text.strip()
    if stamp.endswith("Z"):
        stamp = stamp[:-1] + "+00:00"
    parsed = datetime.fromisoformat(stamp)
    if parsed.tzinfo is None:
        raise ValueError("--now 必须带时区")
    return parsed


def force_requested(flag: bool) -> bool:
    if flag:
        return True
    return os.environ.get("SPCX_MONITOR_FORCE", "").strip().lower() in {"1", "true", "yes", "on"}


def _load_obj(text: str | None) -> dict:
    if not text or not text.strip():
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("状态文件必须是 JSON 对象")
    return data


def read_branch_state(repo: Path, branch: str) -> tuple[dict, dict]:
    last = show_file(repo, f"origin/{branch}", LAST_RUN_PATH)
    seen = show_file(repo, f"origin/{branch}", SEEN_PATH)
    return _load_obj(last), _load_obj(seen)


def failure_bundle(files: dict[str, str], original_last_run: dict, stamp: str, stderr: str, session_date: str) -> dict[str, str]:
    """推送失败：标题改成发布失败，成功时间退回推送前。事件去重仍写入，因为失败稿里已经列出本次新触发。"""
    clean = scrub_secrets(stderr).strip()[:2000]
    first_line = clean.splitlines()[0] if clean else "无 stderr"
    rewritten = dict(files)
    path = report_path(session_date)
    rewritten[path] = with_publish_failure(files[path], clean)
    merged = merge_last_run(
        original_last_run,
        status="failed",
        at=stamp,
        missing=[f"git push 失败：{first_line}"],
        extra={
            "spcx_open_monitor_source": "YahooFinance_chart_v8",
            "spcx_open_monitor_top_status": "DELAYED",
        },
    )
    if not is_failed(str(merged.get(f"{TASK}_status"))):
        raise RuntimeError("发布失败时状态必须是 failed")
    if merged.get(TASK) == normalize_at(stamp) and original_last_run.get(TASK) != normalize_at(stamp):
        raise RuntimeError("发布失败不得把这次记成成功")
    rewritten[LAST_RUN_PATH] = dump_json(merged)
    return rewritten


def publish(
    cfg: Config,
    now: datetime,
    repo: Path,
    branch: str = BRANCH,
    *,
    load_market=fetch_minute_and_daily,
    pusher=commit_and_push,
) -> int:
    assert_safe_branch(branch)
    try:
        fetch_branch(repo, branch)
        last_run, seen = read_branch_state(repo, branch)
    except GitFailure as exc:
        print(exc.stderr, file=sys.stderr)
        return 1
    minute, daily, errors, urls = load_market(cfg.symbol)
    built = build_outputs(cfg, now, minute, daily, errors, urls, seen, last_run)
    try:
        pusher(repo, branch, built["files"], built["commit_message"])
    except GitFailure as first:
        if first.rejected:
            try:
                fetch_branch(repo, branch)
                last_run, seen = read_branch_state(repo, branch)
                built = build_outputs(cfg, now, minute, daily, errors, urls, seen, last_run)
                pusher(repo, branch, built["files"], built["commit_message"])
                print(f"status={built['status']} new_events={built['new_count']} date={built['session_date']}")
                return 0
            except GitFailure as second:
                first = second
        failed = failure_bundle(built["files"], last_run, built["stamp"], first.stderr, built["session_date"])
        try:
            pusher(repo, branch, failed, "report: spcx-open-monitor 发布失败")
        except GitFailure as second:
            print(second.stderr, file=sys.stderr)
            return 1
        print(first.stderr, file=sys.stderr)
        return 1
    print(f"status={built['status']} new_events={built['new_count']} date={built['session_date']}")
    return 0


def dry_run(cfg: Config, now: datetime, repo: Path | None = None, *, load_market=fetch_minute_and_daily) -> str:
    minute, daily, errors, urls = load_market(cfg.symbol)
    last_run: dict = {}
    seen: dict = {}
    if repo is not None:
        try:
            last_run, seen = read_branch_state(repo, BRANCH)
        except (json.JSONDecodeError, ValueError, OSError):
            last_run, seen = {}, {}
    built = build_outputs(cfg, now, minute, daily, errors, urls, seen, last_run)
    return built["files"][report_path(built["session_date"])]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SPCX 开盘监控（只读，不下单）")
    parser.add_argument("--config", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--now", help="覆盖时钟，ISO8601，必须带时区")
    parser.add_argument("--force", action="store_true", help="窗口外也跑")
    parser.add_argument("--dry-run", action="store_true", help="只打印报告，不推送")
    parser.add_argument("--publish", action="store_true", help="写入并推送 claude/reports")
    args = parser.parse_args(argv)
    if args.publish and args.dry_run:
        parser.error("--publish 和 --dry-run 只能选一个")
    cfg = load_config(args.config)
    now = parse_now(args.now)
    if not force_requested(args.force) and not in_monitor_window(cfg, now):
        local = now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        print(f"窗口外（{local}），不拉取、不写报告")
        return 0
    root = repo_root()
    if args.publish:
        return publish(cfg, now, root)
    print(dry_run(cfg, now, root))
    return 0
