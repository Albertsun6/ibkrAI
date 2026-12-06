"""发布到临时仓库。不访问 GitHub，也不访问 Yahoo。"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from routines.spcx_open_monitor.config import load_config
from routines.spcx_open_monitor.publish import GitFailure, assert_safe_branch, commit_and_push, scrub_secrets
from routines.spcx_open_monitor.run import publish
from routines.spcx_open_monitor.tests.fixture import clock, daily_bars, minute_bars

TOKEN = "ghs_ABCDEFGHIJKLMNOP"


def _git(cwd: Path, *args: str) -> str:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "tester",
            "GIT_COMMITTER_EMAIL": "tester@example.com",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    proc = subprocess.run(["git", "-C", str(cwd), *args], check=True, env=env, text=True, capture_output=True)
    return proc.stdout


def _repo(tmp_path: Path) -> tuple[Path, Path]:
    bare = tmp_path / "remote.git"
    src = tmp_path / "src"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
    src.mkdir()
    _git(src, "init", "-b", "main")
    _git(src, "remote", "add", "origin", str(bare))
    (src / "README.md").write_text("base\n", encoding="utf-8")
    _git(src, "add", "README.md")
    _git(src, "commit", "-m", "base")
    _git(src, "checkout", "-b", "claude/reports")
    state = src / "state"
    state.mkdir()
    (state / "last_run.json").write_text(
        json.dumps(
            {
                "status": "failed",
                "missing": ["close 2026-09-15: 示例"],
                "intraday_range": "2026-10-05T08:54:44Z",
                "spcx_open_monitor": "2026-10-05T14:00:00Z",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    _git(src, "add", "state/last_run.json")
    _git(src, "commit", "-m", "state")
    _git(src, "push", "-u", "origin", "claude/reports")
    _git(src, "checkout", "main")
    return src, bare


def _market(_symbol: str):
    return minute_bars(), daily_bars(), [], ["https://query1.finance.yahoo.com/v8/finance/chart/SPCX?interval=1m"]


def _show(bare: Path, spec: str) -> str:
    return subprocess.run(
        ["git", "--git-dir", str(bare), "show", spec],
        check=True,
        text=True,
        capture_output=True,
    ).stdout


def test_scrub_removes_tokens_from_push_errors():
    raw = f"fatal: Authentication failed for https://x-access-token:{TOKEN}@github.com/Albertsun6/ibkrAI"
    cleaned = scrub_secrets(raw)
    assert TOKEN not in cleaned
    assert "x-access-token" not in cleaned
    assert GitFailure(raw).stderr == cleaned


def test_refuse_main():
    with pytest.raises(RuntimeError):
        assert_safe_branch("main")


def test_publish_preserves_existing_last_run_and_dedups(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "tester")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "tester@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "tester")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "tester@example.com")
    src, bare = _repo(tmp_path)
    code = publish(load_config(), clock(), src, load_market=_market)
    assert code == 0
    assert _git(src, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    report = _show(bare, "claude/reports:reports/2026-10-06/spcx-open-monitor.md")
    assert report.startswith("# SPCX 开盘监控")
    assert "本次新触发" in report
    assert "- （无）" not in report.split("## 本次新触发")[1].split("##")[0]
    last = json.loads(_show(bare, "claude/reports:state/last_run.json"))
    # #158 约定 B：顶层 status / missing 作废，写入时删掉；其它任务的键原样保留。
    assert "status" not in last and "missing" not in last
    assert last["intraday_range"] == "2026-10-05T08:54:44Z"
    assert last["spcx_open_monitor"] == "2026-10-06T14:00:00Z"
    assert last["spcx_open_monitor_status"] == "ok"
    task = last["tasks"]["spcx_open_monitor"]
    assert task["status"] == "ok" and task["last_success"] == "2026-10-06T14:00:00Z"
    again = publish(load_config(), clock(), src, load_market=_market)
    assert again == 0
    report2 = _show(bare, "claude/reports:reports/2026-10-06/spcx-open-monitor.md")
    fresh = report2.split("## 本次新触发")[1].split("##")[0]
    assert "- （无）" in fresh
    recorded = report2.split("## 已记录事件")[1].split("##")[0]
    assert "orb:5:up" in recorded


def test_push_failure_does_not_mark_success_and_strips_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "tester")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "tester@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "tester")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "tester@example.com")
    src, bare = _repo(tmp_path)
    calls: list[str] = []

    def pusher(repo, branch, files, message):
        calls.append(message)
        if len(calls) == 1:
            raise GitFailure(
                f"fatal: Authentication failed for https://x-access-token:{TOKEN}@github.com/Albertsun6/ibkrAI"
            )
        commit_and_push(repo, branch, files, message)

    code = publish(load_config(), clock(), src, load_market=_market, pusher=pusher)
    assert code == 1
    assert len(calls) == 2
    report = _show(bare, "claude/reports:reports/2026-10-06/spcx-open-monitor.md")
    assert report.startswith("# 发布失败")
    assert TOKEN not in report
    assert "x-access-token" not in report
    last = json.loads(_show(bare, "claude/reports:state/last_run.json"))
    assert last["spcx_open_monitor"] == "2026-10-05T14:00:00Z"
    assert last["spcx_open_monitor_status"] == "failed"
    assert "status" not in last
    task = last["tasks"]["spcx_open_monitor"]
    assert task["status"] == "failed" and task["last_attempt"] == "2026-10-06T14:00:00Z"
    blob = report + json.dumps(last)
    assert TOKEN not in blob
