"""合天运行时版本元信息与更新日志只读解析器。"""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import threading
from typing import Any

from ibkr_engine import __version__

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)

_CACHE_LOCK = threading.Lock()
_CACHED_BUILD_INFO: dict[str, Any] | None = None


def find_repo_root(start: Path | None = None) -> Path | None:
    """向上查找包含 VERSION 或 .git（目录或 worktree 文件）的仓库根目录。"""
    base = (start or Path(__file__)).resolve()
    candidates = [base] if base.is_dir() else [base.parent]
    candidates.extend(candidates[0].parents)
    for directory in candidates:
        if (directory / "VERSION").is_file() or (directory / ".git").exists():
            return directory
    return None


def _run_git(root: Path, args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def _read_version_for_root(repo_root: Path | None) -> str:
    if repo_root is not None:
        ver_file = repo_root / "VERSION"
        if ver_file.is_file():
            try:
                raw = ver_file.read_text(encoding="utf-8").strip()
                if raw and SEMVER_RE.match(raw):
                    return raw
            except OSError:
                pass
    return str(__version__)


def _compute_build_info(repo_root: Path | None = None) -> dict[str, Any]:
    root = repo_root.resolve() if repo_root is not None else find_repo_root()
    version = _read_version_for_root(repo_root)
    tag = f"v{version}"

    env_sha = str(os.environ.get("IBKR_ENGINE_GIT_SHA") or "").strip()
    git_sha = env_sha[:7] if env_sha else ""
    git_commit_date = ""
    git_branch = ""
    git_dirty = False

    if root is not None and (root / ".git").exists():
        if not git_sha:
            git_sha = _run_git(root, ["rev-parse", "--short=7", "HEAD"])[:7]
        git_commit_date = _run_git(root, ["show", "-s", "--format=%cs", "HEAD"])
        git_branch = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        dirty_out = _run_git(root, ["status", "--porcelain", "--untracked-files=no"])
        git_dirty = bool(dirty_out)

    display = f"v{version} · {git_sha}{'*' if git_dirty else ''}" if git_sha else f"v{version}"
    return {
        "version": version,
        "tag": tag,
        "git_sha": git_sha,
        "git_commit_date": git_commit_date,
        "git_branch": git_branch,
        "git_dirty": git_dirty,
        "display": display,
    }


def get_build_info(*, force_refresh: bool = False, repo_root: Path | None = None) -> dict[str, Any]:
    """返回当前运行时版本与 Git 构建元数据（默认进程级线程安全缓存）。"""
    global _CACHED_BUILD_INFO
    if repo_root is not None:
        return _compute_build_info(repo_root=repo_root)

    with _CACHE_LOCK:
        if force_refresh or _CACHED_BUILD_INFO is None:
            _CACHED_BUILD_INFO = _compute_build_info(repo_root=None)
        return dict(_CACHED_BUILD_INFO)


def parse_changelog(changelog_path: Path | None = None, *, limit: int = 8) -> list[dict[str, Any]]:
    """解析 Keep a Changelog 格式的 CHANGELOG.md，返回结构化版本变更列表。"""
    target = changelog_path
    if target is None:
        root = find_repo_root()
        target = (root / "CHANGELOG.md") if root is not None else None
    if target is None or not target.is_file():
        return []

    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return []

    entries: list[dict[str, Any]] = []
    cur_entry: dict[str, Any] | None = None
    cur_section: dict[str, Any] | None = None

    def _flush_section() -> None:
        nonlocal cur_section
        if cur_entry is not None and cur_section is not None and cur_section["items"]:
            cur_entry["sections"].append(cur_section)
        cur_section = None

    def _flush_entry() -> None:
        nonlocal cur_entry
        _flush_section()
        if cur_entry is None:
            return
        if cur_entry["version"] == "Unreleased" and not cur_entry["sections"]:
            cur_entry = None
            return
        entries.append(cur_entry)
        cur_entry = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        m_ver = re.match(r"^##\s+\[([^\]]+)\](?:\s+-\s+(\S+))?\s*$", line)
        if m_ver:
            _flush_entry()
            cur_entry = {
                "version": m_ver.group(1).strip(),
                "date": (m_ver.group(2) or "").strip(),
                "sections": [],
            }
            continue
        if cur_entry is None:
            continue

        m_sec = re.match(r"^###\s+(.+)$", line)
        if m_sec:
            _flush_section()
            cur_section = {"heading": m_sec.group(1).strip(), "items": []}
            continue

        m_item = re.match(r"^[-*]\s+(.+)$", line)
        if m_item:
            if cur_section is None:
                cur_section = {"heading": "", "items": []}
            cur_section["items"].append(m_item.group(1).strip())

    _flush_entry()
    max_items = max(1, int(limit or 8))
    return entries[:max_items]


def version_payload(
    *,
    include_changelog: bool = True,
    limit: int = 8,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """构造 /api/version 与面板只读版本接口响应载荷。"""
    info = get_build_info(repo_root=repo_root)
    if include_changelog:
        cl_path = (repo_root / "CHANGELOG.md") if repo_root is not None else None
        changelog = parse_changelog(changelog_path=cl_path, limit=limit)
    else:
        changelog = []
    return {
        "ok": True,
        **info,
        "changelog": changelog,
    }
