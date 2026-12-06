"""把报告提交到 claude/reports。拒绝推 main。stderr 里的令牌会抹掉再写入报告。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

_TOKEN = re.compile(r"gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+")
_USERINFO = re.compile(r"https://[^\s/@]+@")


def scrub_secrets(text: str) -> str:
    cleaned = _USERINFO.sub("https://", text or "")
    cleaned = _TOKEN.sub("[redacted]", cleaned)
    cleaned = re.sub(
        r"(?i)(token|authorization|bearer|api[_-]?key)(\s*[:=]\s*)(\S+)",
        r"\1\2[redacted]",
        cleaned,
    )
    return cleaned


def assert_safe_branch(branch: str) -> None:
    banned = {"main", "master"}
    if branch in banned or branch.startswith("main/") or branch.startswith("refs/heads/main"):
        raise RuntimeError("refuse to publish to main")


class GitFailure(Exception):
    def __init__(self, stderr: str) -> None:
        clean = scrub_secrets(stderr or "")
        super().__init__(clean)
        self.stderr = clean
        low = clean.lower()
        self.rejected = any(
            phrase in low
            for phrase in ("non-fast-forward", "fetch first", "[rejected]", "failed to push some refs")
        )


def git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def run_git(repo: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        env=env or git_env(),
        text=True,
        capture_output=True,
        check=False,
    )


def _rel(path: str) -> Path:
    relative = Path(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"拒绝写出仓库外的路径：{path}")
    return relative


def show_file(repo: Path, rev: str, path: str) -> str | None:
    proc = run_git(repo, ["show", f"{rev}:{path}"])
    if proc.returncode != 0:
        return None
    return proc.stdout


def fetch_branch(repo: Path, branch: str) -> None:
    assert_safe_branch(branch)
    proc = run_git(repo, ["fetch", "origin", branch])
    if proc.returncode != 0:
        raise GitFailure(proc.stderr or proc.stdout or "git fetch 失败")


def commit_and_push(repo: Path, branch: str, files: dict[str, str], message: str) -> None:
    """在临时 worktree 里提交并推送。不切换调用方当前分支。"""
    assert_safe_branch(branch)
    parent = Path(tempfile.mkdtemp(prefix="spcx-wt-"))
    worktree = parent / "repo"
    try:
        added = run_git(repo, ["worktree", "add", "--detach", str(worktree), f"origin/{branch}"])
        if added.returncode != 0:
            raise GitFailure(added.stderr or added.stdout or "git worktree add 失败")
        for name, content in files.items():
            target = worktree / _rel(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        paths = [str(_rel(name)) for name in files]
        staged = run_git(worktree, ["add", "--", *paths])
        if staged.returncode != 0:
            raise GitFailure(staged.stderr or staged.stdout or "git add 失败")
        dirty = run_git(worktree, ["status", "--porcelain"])
        if dirty.returncode != 0:
            raise GitFailure(dirty.stderr or "git status 失败")
        if not dirty.stdout.strip():
            return
        committed = run_git(worktree, ["commit", "-m", message])
        if committed.returncode != 0:
            raise GitFailure(committed.stderr or committed.stdout or "git commit 失败")
        pushed = run_git(worktree, ["push", "origin", f"HEAD:{branch}"])
        if pushed.returncode != 0:
            raise GitFailure(pushed.stderr or pushed.stdout or "git push 失败")
    finally:
        run_git(repo, ["worktree", "remove", "--force", str(worktree)])
        shutil.rmtree(parent, ignore_errors=True)
