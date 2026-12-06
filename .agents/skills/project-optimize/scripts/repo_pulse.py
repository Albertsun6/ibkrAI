#!/usr/bin/env python3
"""Deterministic repository telemetry for `project-optimize` (zero external deps)."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".so", ".dylib", ".dll",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z",
    ".mp3", ".mp4", ".m4a", ".wav", ".mov", ".webm",
}

CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs",
    ".css", ".scss", ".less", ".html", ".htm",
    ".go", ".rs", ".swift", ".java", ".kt", ".c", ".cpp", ".cc", ".h", ".hpp",
    ".sh", ".zsh", ".bash", ".sql", ".rb", ".php",
}

DOC_EXTS = {".md", ".rst", ".txt"}
TODO_RE = re.compile(r"\b(?:TODO|FIXME|HACK|XXX)\b")
JS_FUNC_RE = re.compile(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", re.MULTILINE)
JS_DUP_IGNORE = {"init", "render", "close", "open", "destroy", "update", "reset", "$", "boot"}


def redact_path(p: Path) -> str:
    """Redact local user home directory to prevent leaking personal paths."""
    resolved = p.resolve()
    try:
        rel = resolved.relative_to(Path.home().resolve())
        return f"~/{rel.as_posix()}" if rel.as_posix() != "." else "~"
    except ValueError:
        return resolved.name or "."


def is_doc_html(rel: str) -> bool:
    p = Path(rel)
    return p.suffix.lower() in {".html", ".htm"} and "docs" in p.parts


def run_git(root: Path, args: list[str]) -> tuple[int, str]:
    """Run a git command with UTF-8 unescaped path output."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "-c", "core.quotepath=false", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        return proc.returncode, proc.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def list_repo_files(root: Path) -> tuple[bool, list[str]]:
    """Return tracked/untracked non-ignored relative paths if git, else walk tree."""
    rc, out = run_git(root, ["rev-parse", "--is-inside-work-tree"])
    is_git = rc == 0 and out.strip() == "true"
    if is_git:
        rc_ls, ls_out = run_git(root, ["ls-files", "-co", "--exclude-standard"])
        if rc_ls == 0:
            rels: list[str] = []
            seen: set[str] = set()
            for raw in ls_out.splitlines():
                rel = raw.strip()
                if not rel or rel in seen:
                    continue
                if any(part in SKIP_DIRS for part in Path(rel).parts):
                    continue
                if (root / rel).is_file():
                    seen.add(rel)
                    rels.append(rel)
            return True, sorted(rels)

    rels = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if full.is_file():
                rels.append(full.relative_to(root).as_posix())
    return is_git, rels


def is_test_file(rel: str) -> bool:
    p = Path(rel)
    name = p.name.lower()
    if any(part in {"tests", "__tests__", "test"} for part in p.parts):
        if p.suffix.lower() in CODE_EXTS:
            return True
    return (
        name.startswith("test_") and p.suffix == ".py"
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def safe_read_lines(path: Path) -> list[str] | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return text.splitlines()


def analyze_python_ast(rel: str, text: str) -> dict[str, Any]:
    """Extract function sizes, type annotation rate, bare excepts, and syntax errors."""
    result: dict[str, Any] = {
        "funcs": [],
        "total_funcs": 0,
        "typed_funcs": 0,
        "bare_except_lines": [],
        "syntax_error": None,
    }
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        result["syntax_error"] = f"{rel}:{exc.lineno or 1}"
        return result

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["total_funcs"] += 1
            args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
            non_self = [a for a in args if a.arg not in {"self", "cls"}]
            has_arg_type = any(a.annotation is not None for a in non_self)
            has_ret_type = node.returns is not None
            if has_ret_type or (non_self and has_arg_type) or (not non_self and has_ret_type):
                result["typed_funcs"] += 1
            end_ln = getattr(node, "end_lineno", None)
            if end_ln is not None:
                length = end_ln - node.lineno + 1
                result["funcs"].append(
                    {
                        "file": rel,
                        "function": node.name,
                        "line": node.lineno,
                        "lines": length,
                    }
                )
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            result["bare_except_lines"].append(f"{rel}:{node.lineno}")

    return result


def inspect_doc_drift(root: Path, is_git: bool, rel_files: list[str]) -> list[dict[str, Any]]:
    """Measure how many commits key docs/AI guides sit behind HEAD."""
    candidates: list[str] = []
    root_docs = {
        "README.md",
        "TODO.md",
        "USAGE.md",
        "PROJECT.md",
        "CLAUDE.md",
        "AGENTS.md",
        ".agents/CODE_MAP.md",
    }
    rel_set = set(rel_files)
    for item in [
        "README.md",
        "TODO.md",
        "USAGE.md",
        "PROJECT.md",
        "CLAUDE.md",
        "AGENTS.md",
        ".agents/CODE_MAP.md",
    ]:
        if item in rel_set:
            candidates.append(item)

    for rel in rel_files:
        p = Path(rel)
        if rel in root_docs:
            continue
        if len(p.parts) == 2 and p.parts[0] == "docs" and p.suffix.lower() in {".md", ".html"}:
            candidates.append(rel)
        elif len(p.parts) == 3 and p.parts[0] == "docs" and p.parts[1] == "adr" and p.suffix.lower() == ".md" and p.name != "template.md":
            candidates.append(rel)

    rows: list[dict[str, Any]] = []
    for rel in candidates[:80]:
        line_count = len(safe_read_lines(root / rel) or [])
        entry: dict[str, Any] = {
            "file": rel,
            "lines": line_count,
            "last_commit_date": "-",
            "commits_behind": None,
        }
        if is_git:
            rc, log_out = run_git(root, ["log", "-n", "1", "--format=%H\t%cs", "--", rel])
            line = log_out.strip()
            if rc == 0 and "\t" in line:
                sha, date_str = line.split("\t", 1)
                entry["last_commit_date"] = date_str
                rc_cnt, cnt_out = run_git(
                    root,
                    [
                        "rev-list",
                        "--count",
                        f"{sha}..HEAD",
                        "--",
                        ".",
                        ":(exclude)docs",
                        ":(exclude)reports",
                        ":(exclude)state",
                        ":(exclude)*.md",
                    ],
                )
                if rc_cnt != 0:
                    rc_cnt, cnt_out = run_git(root, ["rev-list", "--count", f"{sha}..HEAD"])
                if rc_cnt == 0 and cnt_out.strip().isdigit():
                    entry["commits_behind"] = int(cnt_out.strip())
        rows.append(entry)
    rows.sort(key=lambda r: (r["commits_behind"] is None, -(r["commits_behind"] or 0), r["file"]))
    return rows


def collect_churn(root: Path, is_git: bool, days: int, src_lines_by_file: dict[str, int]) -> list[dict[str, Any]]:
    """Compute most frequently edited non-test source files over recent N days."""
    if not is_git:
        return []
    rc, out = run_git(
        root,
        ["log", f"--since={days} days ago", "--relative", "--name-only", "--pretty=format:", "--", "."],
    )
    if rc != 0:
        return []
    counts: Counter[str] = Counter()
    for raw in out.splitlines():
        rel = raw.strip()
        if rel and rel in src_lines_by_file:
            counts[rel] += 1
    hotspots = []
    for rel, commits in counts.most_common(40):
        lines = src_lines_by_file[rel]
        hotspots.append(
            {
                "file": rel,
                "commits": commits,
                "lines": lines,
                "hotspot_score": commits * lines,
            }
        )
    hotspots.sort(key=lambda x: (-x["hotspot_score"], -x["commits"], x["file"]))
    return hotspots[:10]


def detect_ai_and_guardrails(rel_files: list[str]) -> dict[str, list[str]]:
    rules = [r for r in rel_files if r.startswith(".agents/rules/") or r in {"CLAUDE.md", "AGENTS.md", ".agents/CODE_MAP.md"}]
    skills = [r for r in rel_files if r.startswith(".agents/skills/") and r.endswith("/SKILL.md")]
    adrs = [r for r in rel_files if r.startswith("docs/adr/") and r.endswith(".md") and Path(r).name not in {"README.md", "template.md"}]
    workflows = [r for r in rel_files if r.startswith(".github/workflows/")]
    manifests = [r for r in rel_files if r in {"pyproject.toml", "package.json", "requirements.txt", "Cargo.toml", "go.mod"} or r.endswith("/pyproject.toml") or r.endswith("/package.json")]
    return {
        "ai_docs_and_rules": sorted(rules),
        "skills": sorted(skills),
        "adrs": sorted(adrs),
        "ci_workflows": sorted(workflows),
        "manifests": sorted(manifests),
    }


def analyze_repo(root: Path, top_n: int, days: int) -> dict[str, Any]:
    is_git, rel_files = list_repo_files(root)

    branch = "-"
    head_sha = "-"
    head_date = "-"
    if is_git:
        rc_b, out_b = run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        if rc_b == 0 and out_b.strip():
            branch = out_b.strip()
        rc_h, out_h = run_git(root, ["log", "-n", "1", "--format=%h\t%cs"])
        if rc_h == 0 and "\t" in out_h.strip():
            head_sha, head_date = out_h.strip().split("\t", 1)

    ext_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"files": 0, "lines": 0})
    code_files: list[dict[str, Any]] = []
    src_lines_by_file: dict[str, int] = {}
    test_files_count = 0
    src_code_files_count = 0
    doc_lines_total = 0
    code_lines_total = 0
    todo_markers = 0
    bare_except_locs: list[str] = []
    syntax_error_locs: list[str] = []
    total_py_funcs = 0
    typed_py_funcs = 0
    untyped_by_file: dict[str, int] = {}
    long_py_funcs: list[dict[str, Any]] = []
    js_func_names: dict[str, list[str]] = defaultdict(list)

    for rel in rel_files:
        p = Path(rel)
        ext = p.suffix.lower() or "(no-ext)"
        if ext in BINARY_EXTS:
            continue
        lines = safe_read_lines(root / rel)
        if lines is None:
            continue
        line_count = len(lines)
        ext_stats[ext]["files"] += 1
        ext_stats[ext]["lines"] += line_count

        if ext in DOC_EXTS or is_doc_html(rel):
            doc_lines_total += line_count
            continue

        if ext in CODE_EXTS:
            code_lines_total += line_count
            is_test = is_test_file(rel)
            if is_test:
                test_files_count += 1
            else:
                src_code_files_count += 1
                src_lines_by_file[rel] = line_count
                code_files.append({"file": rel, "lines": line_count, "ext": ext})

            text = "\n".join(lines)
            todo_markers += len(TODO_RE.findall(text))

            if ext == ".py" and not is_test:
                py_info = analyze_python_ast(rel, text)
                if py_info["syntax_error"]:
                    syntax_error_locs.append(py_info["syntax_error"])
                bare_except_locs.extend(py_info["bare_except_lines"])
                total_py_funcs += py_info["total_funcs"]
                typed_py_funcs += py_info["typed_funcs"]
                untyped_cnt = py_info["total_funcs"] - py_info["typed_funcs"]
                if untyped_cnt > 0:
                    untyped_by_file[rel] = untyped_cnt
                long_py_funcs.extend(py_info["funcs"])
            elif ext == ".js" and not is_test:
                for m in JS_FUNC_RE.finditer(text):
                    fn_name = m.group(1)
                    if fn_name in JS_DUP_IGNORE:
                        continue
                    snippet = text[m.start():m.start() + 240]
                    if "DeskCore." in snippet:
                        continue
                    js_func_names[fn_name].append(rel)

    code_files.sort(key=lambda x: (-x["lines"], x["file"]))
    long_py_funcs.sort(key=lambda x: (-x["lines"], x["file"]))
    ext_ranked = sorted(
        [{"ext": k, "files": v["files"], "lines": v["lines"]} for k, v in ext_stats.items()],
        key=lambda x: (-x["lines"], x["ext"]),
    )[:10]

    duplicate_js_helpers = [
        {"name": name, "count": len(set(paths)), "files": sorted(set(paths))[:6]}
        for name, paths in sorted(js_func_names.items(), key=lambda kv: (-len(set(kv[1])), kv[0]))
        if len(set(paths)) >= 3
    ][:10]

    files_over_800 = [f for f in code_files if f["lines"] >= 800]
    files_over_1500 = [f for f in code_files if f["lines"] >= 1500]
    long_funcs_over_80 = [f for f in long_py_funcs if f["lines"] >= 80][:15]
    type_rate = round((typed_py_funcs / total_py_funcs) * 100, 1) if total_py_funcs else 0.0
    top_untyped_py = [
        {"file": rel, "untyped_funcs": cnt}
        for rel, cnt in sorted(untyped_by_file.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    ]
    test_ratio = round((test_files_count / src_code_files_count), 2) if src_code_files_count else 0.0

    doc_drift = inspect_doc_drift(root, is_git, rel_files)
    churn_hotspots = collect_churn(root, is_git, days, src_lines_by_file)
    guardrails = detect_ai_and_guardrails(rel_files)

    return {
        "summary": {
            "repo_name": root.resolve().name,
            "root": redact_path(root),
            "is_git": is_git,
            "branch": branch,
            "head_sha": head_sha,
            "head_date": head_date,
            "total_files_scanned": len(rel_files),
            "source_code_files": src_code_files_count,
            "test_files": test_files_count,
            "test_to_source_file_ratio": test_ratio,
            "code_lines_total": code_lines_total,
            "doc_lines_total": doc_lines_total,
        },
        "ai_readiness": {
            "files_over_800_lines": len(files_over_800),
            "files_over_1500_lines": len(files_over_1500),
            "python_functions_total": total_py_funcs,
            "python_functions_typed": typed_py_funcs,
            "python_type_annotation_pct": type_rate,
            "top_untyped_python_files": top_untyped_py,
            "python_functions_over_80_lines": len([f for f in long_py_funcs if f["lines"] >= 80]),
            "python_syntax_errors": len(syntax_error_locs),
            "python_syntax_error_locations": syntax_error_locs[:10],
            "bare_except_count": len(bare_except_locs),
            "bare_except_locations": bare_except_locs[:10],
            "todo_fixme_markers": todo_markers,
        },
        "top_languages": ext_ranked,
        "largest_source_files": code_files[:top_n],
        "longest_python_functions": long_funcs_over_80,
        "duplicate_js_helpers": duplicate_js_helpers,
        "churn_hotspots": churn_hotspots,
        "doc_drift": doc_drift,
        "guardrails": guardrails,
    }


def render_markdown(data: dict[str, Any], days: int) -> str:
    s = data["summary"]
    ai = data["ai_readiness"]
    lines: list[str] = []

    lines.append(f"# Repo Pulse 体检基线 — {s['repo_name']}")
    lines.append("")
    lines.append("## 1. 仓库概览与 AI 维护性核心指标")
    lines.append("| 指标 | 实测数值 |")
    lines.append("|---|---|")
    lines.append(f"| 分支 / HEAD | `{s['branch']}` @ `{s['head_sha']}` ({s['head_date']}) |")
    lines.append(f"| 代码文件 / 测试文件（比值） | {s['source_code_files']} / {s['test_files']} (`{s['test_to_source_file_ratio']}`) |")
    lines.append(f"| 代码总行数 / 文档总行数 | {s['code_lines_total']:,} / {s['doc_lines_total']:,} |")
    lines.append(f"| AI 上下文超载文件（≥800行 / ≥1500行） | **{ai['files_over_800_lines']}** / **{ai['files_over_1500_lines']}** |")
    lines.append(f"| Python 函数类型标注覆盖率 | **{ai['python_type_annotation_pct']}%** ({ai['python_functions_typed']}/{ai['python_functions_total']}) |")
    if ai.get("top_untyped_python_files"):
        top_u = ", ".join(f"`{Path(x['file']).name}`({x['untyped_funcs']})" for x in ai["top_untyped_python_files"][:5])
        lines.append(f"| 未标注 Python 函数 Top 5 文件 | {top_u} |")
    lines.append(f"| Python 超长函数（≥80行） / 裸 `except:` | {ai['python_functions_over_80_lines']} / {ai['bare_except_count']} ({', '.join(ai['bare_except_locations'][:3]) or '无'}) |")
    lines.append(f"| Python 语法解析失败文件数 | {ai['python_syntax_errors']} ({', '.join(ai['python_syntax_error_locations'][:3]) or '无'}) |")
    lines.append(f"| 代码 `TODO/FIXME/HACK` 标记数 | {ai['todo_fixme_markers']} |")
    lines.append("")

    lines.append("## 2. 体积最大的非测试源码文件（大文件拆分优先候选）")
    lines.append("| 排名 | 文件路径 | 行数 | AI 上下文评级 |")
    lines.append("|---|---|---|---|")
    for idx, item in enumerate(data["largest_source_files"], 1):
        badge = "🔴 巨石(>1500)" if item["lines"] >= 1500 else ("🟡 偏大(>=800)" if item["lines"] >= 800 else "🟢 适中")
        lines.append(f"| {idx} | `{item['file']}` | {item['lines']} | {badge} |")
    lines.append("")

    if data["longest_python_functions"]:
        lines.append("## 3. 最长 Python 函数（≥80行，逻辑拆解候选）")
        lines.append("| 函数 | 位置 | 行数 |")
        lines.append("|---|---|---|")
        for fn in data["longest_python_functions"][:10]:
            lines.append(f"| `{fn['function']}()` | `{fn['file']}:{fn['line']}` | {fn['lines']} |")
        lines.append("")

    if data["duplicate_js_helpers"]:
        lines.append("## 4. 跨文件重复定义的 JS 函数名（公共抽象提取候选）")
        lines.append("| 函数名 | 出现文件数 | 示例文件 |")
        lines.append("|---|---|---|")
        for dup in data["duplicate_js_helpers"]:
            sample = ", ".join(f"`{Path(p).name}`" for p in dup["files"][:4])
            lines.append(f"| `{dup['name']}()` | {dup['count']} | {sample} |")
        lines.append("")

    if data["churn_hotspots"]:
        lines.append(f"## 5. 近 {days} 天高频修改热区（Churn × 体积）")
        lines.append("| 文件 | 修改次数 | 当前行数 |")
        lines.append("|---|---|---|")
        for hot in data["churn_hotspots"]:
            lines.append(f"| `{hot['file']}` | {hot['commits']} | {hot['lines']} |")
        lines.append("")

    if data["doc_drift"]:
        lines.append("## 6. 关键文档与 AI 索引同步状态（距 HEAD 落后源码提交数）")
        lines.append("| 文档路径 | 行数 | 最后更新 | 落后源码提交数 |")
        lines.append("|---|---|---|---|")
        for doc in data["doc_drift"][:25]:
            behind = "-" if doc["commits_behind"] is None else str(doc["commits_behind"])
            is_adr_record = re.match(r"^docs/adr/\d{4}-.*\.md$", doc["file"]) is not None
            is_frozen = (
                doc["file"] in {"CLAUDE.md", "docs/last_run.md"}
                or "docs/reviews/" in doc["file"]
                or re.search(r"20\d{2}-\d{2}-\d{2}", doc["file"]) is not None
            )
            if is_adr_record:
                warn = " (ADR定稿)"
            elif is_frozen:
                warn = " (基准/归档)"
            elif (doc["commits_behind"] or 0) >= 5:
                warn = " ⚠️"
            else:
                warn = ""
            lines.append(f"| `{doc['file']}` | {doc['lines']} | {doc['last_commit_date']} | {behind}{warn} |")
        lines.append("")

    g = data["guardrails"]
    lines.append("## 7. 已有 AI 指引、ADR 与工程门禁资产")
    lines.append(f"- **AI 规则与索引**：{len(g['ai_docs_and_rules'])} 项（{', '.join(f'`{x}`' for x in g['ai_docs_and_rules'][:8]) or '无'}）")
    lines.append(f"- **Skills**：{len(g['skills'])} 项 · **ADR 架构决策**：{len(g['adrs'])} 篇 · **CI Workflows**：{len(g['ci_workflows'])} 个")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-dimensional repo pulse scanner")
    parser.add_argument("--root", default=".", help="Repository root path")
    parser.add_argument("--top", type=int, default=15, help="Max largest files to display")
    parser.add_argument("--days", type=int, default=30, help="Git churn lookback days")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Output format")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 2

    report = analyze_repo(root, top_n=args.top, days=args.days)
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report, days=args.days))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
