"""命令行。默认只打印两份报告。--publish 才写入 claude/reports。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from routines.holdings_daily.report import LAST_RUN_PATH, build_reports, session_date
from routines.holdings_daily.sources import fetch_daily, fetch_feeds, fetch_finnhub, fetch_positions, scrub
from routines.holdings_daily.universe import load_universe
from routines.spcx_open_monitor.publish import (
    GitFailure,
    assert_safe_branch,
    commit_and_push,
    fetch_branch,
    scrub_secrets,
    show_file,
)
from scripts.update_last_run import apply_update, is_failed

BRANCH = "claude/reports"
PICKS = Path("restart/engine/config/stock_picks.json")
WATCH = Path("restart/engine/config/watchlist_panel.json")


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


def _load_obj(text: str | None) -> dict:
    if not text or not text.strip():
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("last_run.json 必须是对象")
    return data


def collect(now: datetime, root: Path, *, daily=fetch_daily, feeds=fetch_feeds, positions=fetch_positions, finnhub=fetch_finnhub) -> dict:
    universe, universe_errors = load_universe(root / PICKS, root / WATCH)
    token = os.environ.get("IBKR_ENGINE_ASSISTANT_TOKEN", "").strip()
    base = os.environ.get("IBKR_ENGINE_ASSISTANT_URL", "").strip()
    holdings, holdings_error = positions(base, token)
    bars = {}
    bar_errors = []
    for row in universe:
        series, err = daily(row["symbol"])
        if err:
            bar_errors.append(err)
        elif series:
            bars[row["symbol"]] = series
    rss, news_errors = feeds()
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    day = session_date(now)
    extra, finn_errors = finnhub([row["symbol"] for row in universe], key, start=day - timedelta(days=1), end=day)
    news_errors = list(news_errors) + list(finn_errors)
    secrets = [token, key]
    news_errors = [scrub(item, secrets) for item in news_errors]
    holdings_error = scrub(holdings_error, secrets)
    bar_errors = [scrub(item, secrets) for item in bar_errors]
    return {
        "universe": universe,
        "universe_errors": universe_errors,
        "holdings": holdings,
        "holdings_error": holdings_error,
        "bars": bars,
        "bar_errors": bar_errors,
        "news": list(rss) + list(extra),
        "news_errors": news_errors,
        "finnhub_configured": bool(key),
    }


def with_publish_failure(markdown: str, stderr: str) -> str:
    lines = markdown.splitlines()
    if not lines:
        lines = ["# 发布失败"]
    elif lines[0].startswith("# 发布失败"):
        pass
    elif lines[0].startswith("# "):
        lines[0] = "# 发布失败 · " + lines[0][2:]
    else:
        lines.insert(0, "# 发布失败")
    text = "\n".join(lines).rstrip() + "\n"
    if "## 发布" not in text:
        text += (
            "\n## 发布\n\n"
            "`git push` 退出码非 0。这次不记成成功。\n\n"
            "```\n"
            f"{stderr.strip()}\n"
            "```\n"
        )
    return text


def mark_publish_failed(built: dict, stderr: str) -> dict:
    clean = scrub_secrets(stderr).strip()[:2000]
    first = clean.splitlines()[0] if clean else "无 stderr"
    files = dict(built["files"])
    for path, body in list(files.items()):
        if path.endswith(".md"):
            files[path] = with_publish_failure(body, clean)
    failed = apply_update(
        built["last_run"],
        "intraday_range",
        "failed",
        built["stamp"],
        [f"git push 失败：{first}"],
        {"intraday_range_source": "YahooFinance_chart_v8"},
    )
    failed = apply_update(
        failed,
        "intraday_news",
        "failed",
        built["stamp"],
        [f"git push 失败：{first}"],
        {},
    )
    if not is_failed(str(failed.get("intraday_range_status"))) or not is_failed(str(failed.get("intraday_news_status"))):
        raise RuntimeError("发布失败时两个任务都必须是 failed")
    files[LAST_RUN_PATH] = json.dumps(failed, ensure_ascii=False, indent=2) + "\n"
    return {"files": files, "commit_message": built["commit_message"], "last_run": failed}


def publish(now: datetime, repo: Path, branch: str = BRANCH, *, load=None, pusher=commit_and_push) -> int:
    assert_safe_branch(branch)
    try:
        fetch_branch(repo, branch)
        last_run = _load_obj(show_file(repo, f"origin/{branch}", LAST_RUN_PATH))
    except GitFailure as exc:
        print(exc.stderr, file=sys.stderr)
        return 1
    payload = load(now, repo) if load else collect(now, repo)
    built = build_reports(now=now, last_run=last_run, **payload)
    try:
        pusher(repo, branch, built["files"], built["commit_message"])
    except GitFailure as first:
        if first.rejected:
            try:
                fetch_branch(repo, branch)
                last_run = _load_obj(show_file(repo, f"origin/{branch}", LAST_RUN_PATH))
                built = build_reports(now=now, last_run=last_run, **payload)
                pusher(repo, branch, built["files"], built["commit_message"])
                print(f"range={built['range_status']} news={built['news_status']} date={built['session_date']}")
                return 0
            except GitFailure as second:
                first = second
        failed = mark_publish_failed(built, first.stderr)
        try:
            pusher(repo, branch, failed["files"], "report: holdings-daily 发布失败")
        except GitFailure as second:
            print(second.stderr, file=sys.stderr)
            return 1
        print(first.stderr, file=sys.stderr)
        return 1
    print(f"range={built['range_status']} news={built['news_status']} date={built['session_date']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="持仓区间日报与新闻（只读）")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--now", default="")
    args = parser.parse_args(argv)
    now = parse_now(args.now or None)
    root = repo_root()
    if not args.publish:
        last_path = root / LAST_RUN_PATH
        try:
            last_run = json.loads(last_path.read_text(encoding="utf-8")) if last_path.exists() else {}
        except (OSError, json.JSONDecodeError):
            last_run = {}
        if not isinstance(last_run, dict):
            last_run = {}
        built = build_reports(now=now, last_run=last_run, **collect(now, root))
        for path, body in built["files"].items():
            if path.endswith(".md"):
                print(body)
        print(f"range={built['range_status']} news={built['news_status']} date={built['session_date']}")
        return 0
    return publish(now, root)


if __name__ == "__main__":
    raise SystemExit(main())
