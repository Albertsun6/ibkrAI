#!/usr/bin/env python3
"""合天（ibkrAI）零依赖版本管理与发版工具。

用法：
    python3 scripts/release.py check
    python3 scripts/release.py current [--json]
    python3 scripts/release.py bump <patch|minor|major|X.Y.Z> [--date YYYY-MM-DD] [--note TEXT] [--dry-run]
    python3 scripts/release.py tag [--version X.Y.Z] [--allow-dirty] [--push] [--github-release] [--dry-run]
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
PYPROJECT_REL = Path("restart/engine/pyproject.toml")
INIT_REL = Path("restart/engine/src/ibkr_engine/__init__.py")
VERSION_REL = Path("VERSION")
CHANGELOG_REL = Path("CHANGELOG.md")
README_REL = Path("README.md")
README_VER_RE = re.compile(r"(当前版本\s+`v)([^`]+)(`)")


def _default_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _run_git(root: Path, args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        timeout=10,
        check=check,
    )


def _read_version_file(root: Path) -> tuple[str | None, str | None]:
    path = root / VERSION_REL
    if not path.is_file():
        return None, f"缺少 {VERSION_REL}"
    raw = path.read_text(encoding="utf-8").strip()
    if not raw or "\n" in raw:
        return None, f"{VERSION_REL} 必须为单行版本号，实际为 {raw!r}"
    if not SEMVER_RE.match(raw):
        return None, f"{VERSION_REL} 版本格式不符合 SemVer: {raw!r}"
    return raw, None


def _parse_pyproject_project_section(text: str) -> tuple[int, int, str | None]:
    lines = text.splitlines(keepends=True)
    in_project = False
    offset = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            in_project = stripped == "[project]"
        elif in_project:
            m = re.match(r'^(\s*version\s*=\s*")([^"]*)("\s*(?:#.*)?)$', line.rstrip("\r\n"))
            if m:
                line_start = offset
                line_end = offset + len(line)
                return line_start, line_end, m.group(2)
        offset += len(line)
    return -1, -1, None


def _read_pyproject_version(root: Path) -> tuple[str | None, str | None]:
    path = root / PYPROJECT_REL
    if not path.is_file():
        return None, f"缺少 {PYPROJECT_REL}"
    text = path.read_text(encoding="utf-8")
    _, _, ver = _parse_pyproject_project_section(text)
    if ver is None:
        return None, f"{PYPROJECT_REL} 的 [project] 段中未找到 version 字段"
    if not SEMVER_RE.match(ver):
        return None, f"{PYPROJECT_REL} version 格式不符合 SemVer: {ver!r}"
    return ver, None


def _read_init_version(root: Path) -> tuple[str | None, str | None]:
    path = root / INIT_REL
    if not path.is_file():
        return None, f"缺少 {INIT_REL}"
    text = path.read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, flags=re.MULTILINE)
    if not m:
        return None, f"{INIT_REL} 中未找到 __version__"
    ver = m.group(1).strip()
    if not SEMVER_RE.match(ver):
        return None, f"{INIT_REL} __version__ 格式不符合 SemVer: {ver!r}"
    return ver, None


def _extract_changelog_section(text: str, version: str) -> str | None:
    header_re = re.compile(rf"^##\s+\[{re.escape(version)}\](?:\s+-\s+.*)?\s*$", re.MULTILINE)
    m = header_re.search(text)
    if not m:
        return None
    start = m.end()
    next_h = re.search(r"^##\s+\[", text[start:], flags=re.MULTILINE)
    body = text[start : start + next_h.start()] if next_h else text[start:]
    return body.strip()


def check_consistency(root: Path) -> tuple[bool, str, list[str]]:
    errors: list[str] = []
    v_file, err_v = _read_version_file(root)
    if err_v:
        errors.append(err_v)
    v_py, err_py = _read_pyproject_version(root)
    if err_py:
        errors.append(err_py)
    v_init, err_init = _read_init_version(root)
    if err_init:
        errors.append(err_init)

    versions = {k: v for k, v in ((str(VERSION_REL), v_file), (str(PYPROJECT_REL), v_py), (str(INIT_REL), v_init)) if v}
    unique = set(versions.values())
    if len(unique) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in versions.items())
        errors.append(f"版本不一致: {detail}")

    target_ver = v_file or v_py or v_init or ""
    changelog_path = root / CHANGELOG_REL
    if not changelog_path.is_file():
        errors.append(f"缺少 {CHANGELOG_REL}")
    elif target_ver:
        cl_text = changelog_path.read_text(encoding="utf-8")
        if _extract_changelog_section(cl_text, target_ver) is None:
            errors.append(f"{CHANGELOG_REL} 中缺少版本章节 ## [{target_ver}]")

    readme_path = root / README_REL
    if readme_path.is_file() and target_ver:
        rm_text = readme_path.read_text(encoding="utf-8")
        m_rm = README_VER_RE.search(rm_text)
        if m_rm and m_rm.group(2).strip() != target_ver:
            errors.append(f"{README_REL} 版本不一致: {README_REL}={m_rm.group(2).strip()}, 期望={target_ver}")

    return len(errors) == 0, target_ver, errors


def collect_current_info(root: Path) -> dict[str, Any]:
    ok, ver, errors = check_consistency(root)
    if not ver:
        v_file, _ = _read_version_file(root)
        ver = v_file or ""
    info: dict[str, Any] = {
        "ok": ok,
        "version": ver,
        "tag": f"v{ver}" if ver else "",
        "git_sha": "",
        "git_commit_date": "",
        "git_branch": "",
        "git_dirty": False,
        "latest_tag": "",
        "errors": errors,
    }
    try:
        sha = _run_git(root, ["rev-parse", "--short=7", "HEAD"])
        if sha.returncode == 0:
            info["git_sha"] = sha.stdout.strip()
        cdate = _run_git(root, ["show", "-s", "--format=%cs", "HEAD"])
        if cdate.returncode == 0:
            info["git_commit_date"] = cdate.stdout.strip()
        br = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        if br.returncode == 0:
            info["git_branch"] = br.stdout.strip()
        st = _run_git(root, ["status", "--porcelain", "--untracked-files=no"])
        if st.returncode == 0:
            info["git_dirty"] = bool(st.stdout.strip())
        tg = _run_git(root, ["describe", "--tags", "--abbrev=0", "--match", "v*"])
        if tg.returncode == 0:
            info["latest_tag"] = tg.stdout.strip()
    except Exception:
        pass
    return info


def _compute_next_version(current: str, target: str) -> str:
    m = SEMVER_RE.match(current)
    if not m:
        raise ValueError(f"当前版本不符合 SemVer: {current!r}")
    major, minor, patch = int(m.group("major")), int(m.group("minor")), int(m.group("patch"))
    if target == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if target == "minor":
        return f"{major}.{minor + 1}.0"
    if target == "major":
        return f"{major + 1}.0.0"
    if not SEMVER_RE.match(target):
        raise ValueError(f"目标版本不符合 SemVer: {target!r}")
    if target == current:
        raise ValueError(f"目标版本与当前版本相同: {target}")
    return target


def _replace_pyproject_version(text: str, new_ver: str) -> str:
    start, end, old_ver = _parse_pyproject_project_section(text)
    if start < 0 or old_ver is None:
        raise ValueError(f"{PYPROJECT_REL} 的 [project] 段中未找到 version 字段")
    line = text[start:end]
    updated_line = re.sub(
        r'^(\s*version\s*=\s*")[^"]*(")',
        rf"\g<1>{new_ver}\2",
        line,
        count=1,
    )
    return text[:start] + updated_line + text[end:]


def _replace_init_version(text: str, new_ver: str) -> str:
    updated, count = re.subn(
        r'^(__version__\s*=\s*")[^"]+(")',
        rf"\g<1>{new_ver}\2",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise ValueError(f"{INIT_REL} 中未找到唯一的 __version__ 声明")
    return updated


def _update_changelog(text: str, new_ver: str, release_date: str, note: str | None) -> str:
    note_clean = (note or "").strip()
    note_line = f"### Changed\n- {note_clean}" if note_clean else ""
    unrel_re = re.compile(r"^##\s+\[Unreleased\]\s*$", re.MULTILINE)
    m = unrel_re.search(text)
    if m:
        after_unrel = text[m.end() :]
        next_h = re.search(r"^##\s+\[", after_unrel, flags=re.MULTILINE)
        unrel_body = after_unrel[: next_h.start()] if next_h else after_unrel
        rest = after_unrel[next_h.start() :] if next_h else ""
        unrel_clean = unrel_body.strip()
        parts = [p for p in (unrel_clean, note_line) if p]
        section_body = "\n\n".join(parts) if parts else "- 待补充变更说明"
        new_block = f"\n\n## [{new_ver}] - {release_date}\n\n{section_body}\n\n"
        return text[: m.end()] + new_block + rest.lstrip("\n")

    first_h = re.search(r"^##\s+\[", text, flags=re.MULTILINE)
    section_body = note_line if note_line else "- 待补充变更说明"
    insert_block = f"## [Unreleased]\n\n## [{new_ver}] - {release_date}\n\n{section_body}\n\n"
    if first_h:
        return text[: first_h.start()] + insert_block + text[first_h.start() :]
    sep = "\n\n" if text and not text.endswith("\n\n") else ""
    return f"{text.rstrip()}{sep}\n\n{insert_block}"


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ok, ver, errors = check_consistency(root)
    if not ok:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(f"OK: version={ver} (VERSION, pyproject.toml, __init__.py, CHANGELOG.md)")
    return 0


def cmd_current(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    info = collect_current_info(root)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        dirty = "*" if info["git_dirty"] else ""
        sha = info["git_sha"] or "-"
        br = info["git_branch"] or "-"
        latest = info["latest_tag"] or "-"
        print(f"version={info['version']} sha={sha}{dirty} date={info['git_commit_date'] or '-'} branch={br} latest_tag={latest}")
    return 0 if info["ok"] else 1


def cmd_bump(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ok, cur_ver, errors = check_consistency(root)
    if not ok:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    try:
        date.fromisoformat(args.date)
    except ValueError:
        print(f"ERROR: --date 必须为 YYYY-MM-DD 格式，实际为 {args.date!r}", file=sys.stderr)
        return 1

    try:
        new_ver = _compute_next_version(cur_ver, args.target)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    cl_path = root / CHANGELOG_REL
    cl_text = cl_path.read_text(encoding="utf-8")
    if _extract_changelog_section(cl_text, new_ver) is not None:
        print(f"ERROR: {CHANGELOG_REL} 中已存在 ## [{new_ver}]", file=sys.stderr)
        return 1

    py_path = root / PYPROJECT_REL
    init_path = root / INIT_REL
    ver_path = root / VERSION_REL

    new_py = _replace_pyproject_version(py_path.read_text(encoding="utf-8"), new_ver)
    new_init = _replace_init_version(init_path.read_text(encoding="utf-8"), new_ver)
    new_cl = _update_changelog(cl_text, new_ver, args.date, args.note)
    readme_path = root / README_REL
    new_readme: str | None = None
    if readme_path.is_file():
        rm_text = readme_path.read_text(encoding="utf-8")
        if README_VER_RE.search(rm_text):
            new_readme = README_VER_RE.sub(rf"\g<1>{new_ver}\3", rm_text, count=1)

    updated_list = f"{VERSION_REL}, {PYPROJECT_REL}, {INIT_REL}, {CHANGELOG_REL}"
    if new_readme is not None:
        updated_list += f", {README_REL}"

    if args.dry_run:
        print(f"[dry-run] {cur_ver} -> {new_ver} ({args.date})")
        print(f"[dry-run] will update: {updated_list}")
        return 0

    ver_path.write_text(f"{new_ver}\n", encoding="utf-8")
    py_path.write_text(new_py, encoding="utf-8")
    init_path.write_text(new_init, encoding="utf-8")
    cl_path.write_text(new_cl, encoding="utf-8")
    if new_readme is not None:
        readme_path.write_text(new_readme, encoding="utf-8")
    sync = root / "scripts" / "sync_facts.py"
    if sync.is_file():  # 版本号变了，说明文档和手册网页一起更新
        subprocess.run([sys.executable, str(sync), "--write", "--root", str(root)], check=True)
    print(f"Bumped version: {cur_ver} -> {new_ver} ({args.date})")
    return 0


def cmd_tag(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ok, cur_ver, errors = check_consistency(root)
    if not ok:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    target_ver = args.version or cur_ver
    if target_ver != cur_ver:
        print(f"ERROR: 指定版本 {target_ver} 与当前一致版本 {cur_ver} 不符", file=sys.stderr)
        return 1

    if not args.allow_dirty:
        st = _run_git(root, ["status", "--porcelain", "--untracked-files=no"])
        if st.returncode != 0:
            print(f"ERROR: git status 执行失败: {st.stderr.strip()}", file=sys.stderr)
            return 1
        if st.stdout.strip():
            print("ERROR: 工作区存在未提交改动，请先提交或使用 --allow-dirty", file=sys.stderr)
            return 1

    tag_name = f"v{target_ver}"
    exists = _run_git(root, ["rev-parse", "-q", "--verify", f"refs/tags/{tag_name}"])
    if exists.returncode == 0:
        print(f"ERROR: Tag {tag_name} 已存在", file=sys.stderr)
        return 1

    cl_text = (root / CHANGELOG_REL).read_text(encoding="utf-8")
    notes = _extract_changelog_section(cl_text, target_ver) or f"Release {tag_name}"
    tag_msg = f"Release {tag_name}\n\n{notes}".strip()

    if args.dry_run:
        print(f"[dry-run] git -C {root} tag -a {tag_name} -m ...")
        if args.push:
            print(f"[dry-run] git -C {root} push origin {tag_name}")
        if args.github_release:
            print(f"[dry-run] gh release create {tag_name} --title {tag_name} --notes-file -")
        print("--- notes ---")
        print(notes)
        return 0

    t_proc = _run_git(root, ["tag", "-a", tag_name, "-m", tag_msg])
    if t_proc.returncode != 0:
        print(f"ERROR: 创建 Tag {tag_name} 失败: {t_proc.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Created annotated tag: {tag_name}")

    if args.push:
        p_proc = _run_git(root, ["push", "origin", tag_name])
        if p_proc.returncode != 0:
            print(f"ERROR: 推送 Tag {tag_name} 失败: {p_proc.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"Pushed tag to origin: {tag_name}")

    if args.github_release:
        gh_proc = subprocess.run(
            ["gh", "release", "create", tag_name, "--title", tag_name, "--notes-file", "-"],
            cwd=str(root),
            input=notes,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if gh_proc.returncode != 0:
            print(f"ERROR: 创建 GitHub Release 失败: {gh_proc.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"Created GitHub Release: {tag_name} ({gh_proc.stdout.strip()})")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="合天（ibkrAI）版本管理与发版工具")
    parser.add_argument("--root", default=str(_default_root()), help="仓库根目录（默认当前仓库）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="校验 VERSION / pyproject.toml / __init__.py / CHANGELOG.md 一致性")
    p_check.set_defaults(func=cmd_check)

    p_cur = sub.add_parser("current", help="输出当前版本与 Git 构建元信息")
    p_cur.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_cur.set_defaults(func=cmd_current)

    p_bump = sub.add_parser("bump", help="递增版本并同步 VERSION / pyproject.toml / __init__.py / CHANGELOG.md")
    p_bump.add_argument("target", help="patch | minor | major | X.Y.Z")
    p_bump.add_argument("--date", default=date.today().isoformat(), help="发布日期 YYYY-MM-DD（默认今日）")
    p_bump.add_argument("--note", default="", help="追加一条变更说明到新版本章节")
    p_bump.add_argument("--dry-run", action="store_true", help="仅预览不写入文件")
    p_bump.set_defaults(func=cmd_bump)

    p_tag = sub.add_parser("tag", help="创建带注释的 Git Tag，并可选推送与发布 GitHub Release")
    p_tag.add_argument("--version", default="", help="校验目标版本号（不含 v 前缀）")
    p_tag.add_argument("--allow-dirty", action="store_true", help="允许存在已跟踪未提交改动")
    p_tag.add_argument("--push", action="store_true", help="创建后推送 Tag 到 origin")
    p_tag.add_argument("--github-release", action="store_true", help="调用 gh release create 发布 GitHub Release")
    p_tag.add_argument("--dry-run", action="store_true", help="仅预览命令与 Release Notes")
    p_tag.set_defaults(func=cmd_tag)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
