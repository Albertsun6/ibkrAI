#!/usr/bin/env python3
"""Deterministic 10-dimension repository telemetry for `project-optimize` v2.0 (Python 3.9+, zero deps)."""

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
JS_DUP_IGNORE = {
    "init", "render", "close", "open", "destroy", "update", "reset", "$", "boot",
    "bind", "bindHost", "load", "paint", "apply", "renderTabs", "refresh",
    "mount", "unmount", "sync", "teardown", "handleKeydown", "onResize",
}
CSS_VAR_DECL_RE = re.compile(r"(?:^|[{;\s])(--[A-Za-z0-9_-]+)\s*:")
ENV_ACCESS_RE = re.compile(r"\bos\.(?:getenv|environ)\b")
CUSTOM_ESC_JS_RE = re.compile(r"^\s*function\s+(?:esc|escapeHtml)\s*\(", re.MULTILINE)
RAW_FETCH_JS_RE = re.compile(r"\bfetch\s*\(")
STATIC_REF_RE = re.compile(r"""(?:['"`(])(/static/([A-Za-z0-9_./-]+\.[A-Za-z0-9]+))(?:\?[^'"`)\s]*)?""")
RAW_SQL_RE = re.compile(
    r"""['"`]\s*(?:SELECT\s+.+?\s+FROM\s+|INSERT\s+INTO\s+|UPDATE\s+\w+\s+SET\s+|DELETE\s+FROM\s+)""",
    re.IGNORECASE,
)
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")

LOCKFILE_NAMES = {
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "requirements.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
}

UPPER_LAYERS = {"web", "routes", "views", "ui", "cli", "pages"}
LOWER_LAYERS = {"trading", "domain", "core", "models", "db", "storage", "ib"}
COMPOSITION_ROOT_STEMS = {"runtime", "app", "__main__", "bootstrap", "main", "cli"}

FALLBACK_PY_STDLIB = {
    "abc", "aifc", "argparse", "array", "ast", "asynchat", "asyncio", "asyncore",
    "atexit", "audioop", "base64", "bdb", "binascii", "binhex", "bisect", "builtins",
    "bz2", "calendar", "cgi", "cgitb", "chunk", "cmath", "cmd", "code", "codecs",
    "codeop", "collections", "colorsys", "compileall", "concurrent", "configparser",
    "contextlib", "contextvars", "copy", "copyreg", "cProfile", "crypt", "csv",
    "ctypes", "curses", "dataclasses", "datetime", "dbm", "decimal", "difflib",
    "dis", "distutils", "doctest", "email", "encodings", "enum", "errno",
    "faulthandler", "fcntl", "filecmp", "fileinput", "fnmatch", "formatter",
    "fractions", "ftplib", "functools", "gc", "getopt", "getpass", "gettext",
    "glob", "graphlib", "grp", "gzip", "hashlib", "heapq", "hmac", "html", "http",
    "imaplib", "imghdr", "imp", "importlib", "inspect", "io", "ipaddress",
    "itertools", "json", "keyword", "lib2to3", "linecache", "locale", "logging",
    "lzma", "mailbox", "mailcap", "marshal", "math", "mimetypes", "mmap",
    "modulefinder", "multiprocessing", "netrc", "nis", "nntplib", "numbers",
    "operator", "optparse", "os", "ossaudiodev", "pathlib", "pdb", "pickle",
    "pickletools", "pipes", "pkgutil", "platform", "plistlib", "poplib", "posix",
    "posixpath", "pprint", "profile", "pstats", "pty", "pwd", "py_compile",
    "pyclbr", "pydoc", "queue", "quopri", "random", "re", "readline", "reprlib",
    "resource", "rlcompleter", "runpy", "sched", "secrets", "select", "selectors",
    "shelve", "shlex", "shutil", "signal", "site", "smtpd", "smtplib", "sndhdr",
    "socket", "socketserver", "spwd", "sqlite3", "ssl", "stat", "statistics",
    "string", "stringprep", "struct", "subprocess", "sunau", "symtable", "sys",
    "sysconfig", "syslog", "tabnanny", "tarfile", "telnetlib", "tempfile",
    "termios", "test", "textwrap", "threading", "time", "timeit", "tkinter",
    "token", "tokenize", "tomllib", "trace", "traceback", "tracemalloc", "tty",
    "turtle", "turtledemo", "types", "typing", "unicodedata", "unittest", "urllib",
    "uu", "uuid", "venv", "warnings", "wave", "weakref", "webbrowser", "winreg",
    "winsound", "wsgiref", "xdrlib", "xml", "xmlrpc", "zipapp", "zipfile",
    "zipimport", "zlib", "zoneinfo", "__future__", "typing_extensions",
}
STDLIB_MODULES = set(getattr(sys, "stdlib_module_names", ())) | FALLBACK_PY_STDLIB

PYPI_TO_IMPORT_MAP: dict[str, set[str]] = {
    "pyyaml": {"yaml"},
    "python-multipart": {"multipart", "python_multipart"},
    "pillow": {"pil"},
    "beautifulsoup4": {"bs4"},
    "scikit-learn": {"sklearn"},
    "opencv-python": {"cv2"},
    "opencv-python-headless": {"cv2"},
    "python-dotenv": {"dotenv"},
    "python-dateutil": {"dateutil"},
    "pyjwt": {"jwt"},
    "fastapi": {"fastapi", "starlette"},
    "jinja2": {"jinja2", "markupsafe"},
    "uvicorn": {"uvicorn", "websockets", "httptools"},
    "ib-async": {"ib_async"},
    "pytest-asyncio": {"pytest"},
    "pytest-cov": {"pytest"},
    "google-genai": {"google"},
    "openai": {"openai"},
    "anthropic": {"anthropic"},
}

RUNTIME_OR_PLUGIN_PKGS = {
    "uvicorn",
    "gunicorn",
    "python-multipart",
    "pytest",
    "pytest-cov",
    "pytest-asyncio",
    "ruff",
    "mypy",
    "black",
    "flake8",
    "setuptools",
    "wheel",
    "pip",
    "httptools",
    "uvloop",
    "watchfiles",
    "websockets",
    "lxml",
}


def redact_path(p: Path) -> str:
    """Redact local user home directory to prevent leaking personal paths."""
    try:
        resolved = p.expanduser().resolve()
    except OSError:
        resolved = p
    try:
        rel = resolved.relative_to(Path.home().resolve())
        return f"~/{rel.as_posix()}" if rel.as_posix() != "." else "~"
    except ValueError:
        return resolved.name or "."


def short_label(rel: str) -> str:
    """Return parent/name label to disambiguate files sharing a basename."""
    p = Path(rel)
    if len(p.parts) >= 2:
        return f"{p.parent.name}/{p.name}"
    return p.name


def norm_pkg_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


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
        (name.startswith("test_") and p.suffix == ".py")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def safe_read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


_TRY_STMT_TYPES: tuple[type[ast.stmt], ...] = (
    ast.Try,
    *((ast.TryStar,) if hasattr(ast, "TryStar") else ()),
)
_MATCH_STMT_TYPES: tuple[type[ast.stmt], ...] = (
    (ast.Match,) if hasattr(ast, "Match") else ()
)


def _max_control_depth(body: list[ast.stmt], current: int = 0) -> int:
    """Compute max control-flow nesting depth inside a function without crossing inner def/class."""
    best = current
    ctrl_types = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.With,
        ast.AsyncWith,
        *_TRY_STMT_TYPES,
        *_MATCH_STMT_TYPES,
    )
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, ctrl_types):
            nxt = current + 1
            if nxt > best:
                best = nxt
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(stmt, attr, None)
                if sub:
                    sub_depth = (
                        current
                        if (
                            isinstance(stmt, ast.If)
                            and attr == "orelse"
                            and len(sub) == 1
                            and isinstance(sub[0], ast.If)
                        )
                        else nxt
                    )
                    best = max(best, _max_control_depth(sub, sub_depth))
            if isinstance(stmt, _TRY_STMT_TYPES):
                for h in stmt.handlers:
                    best = max(best, _max_control_depth(h.body, nxt))
            if _MATCH_STMT_TYPES and isinstance(stmt, _MATCH_STMT_TYPES):
                for case in stmt.cases:
                    best = max(best, _max_control_depth(case.body, nxt))
    return best


def _is_broad_exception_type(exc_type: ast.expr | None) -> bool:
    if exc_type is None:
        return True
    if isinstance(exc_type, ast.Name):
        return exc_type.id in {"Exception", "BaseException"}
    if isinstance(exc_type, ast.Tuple):
        return any(_is_broad_exception_type(elt) for elt in exc_type.elts)
    return False


def _is_silent_handler_body(body: list[ast.stmt]) -> bool:
    if not body:
        return True
    for stmt in body:
        if isinstance(stmt, (ast.Pass, ast.Continue)):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis:
            continue
        return False
    return True


def _is_import_error_handler(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return False
    if isinstance(handler.type, ast.Name):
        return handler.type.id in {"ImportError", "ModuleNotFoundError"}
    if isinstance(handler.type, ast.Tuple):
        return any(
            isinstance(e, ast.Name) and e.id in {"ImportError", "ModuleNotFoundError"}
            for e in handler.type.elts
        )
    return False


def _is_pure_import_try(body: list[ast.stmt]) -> bool:
    return bool(body) and all(isinstance(s, (ast.Import, ast.ImportFrom, ast.Pass)) for s in body)


def _handler_has_raise(stmts: list[ast.stmt]) -> bool:
    for stmt in stmts:
        if isinstance(stmt, ast.Raise):
            return True
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for child in ast.iter_child_nodes(stmt):
            if isinstance(child, ast.stmt):
                if _handler_has_raise([child]):
                    return True
            else:
                sub_body = getattr(child, "body", None)
                if isinstance(sub_body, list) and _handler_has_raise(sub_body):
                    return True
    return False


def _is_stub_body(body: list[ast.stmt]) -> str | None:
    """Return 'not_implemented' or 'empty_pass' if function body is a pure stub."""
    stmts = list(body)
    if (
        stmts
        and isinstance(stmts[0], ast.Expr)
        and isinstance(stmts[0].value, ast.Constant)
        and isinstance(stmts[0].value.value, str)
    ):
        stmts = stmts[1:]
    if not stmts:
        return None
    if len(stmts) == 1:
        only = stmts[0]
        if isinstance(only, ast.Raise) and only.exc is not None:
            exc = only.exc
            name = ""
            if isinstance(exc, ast.Name):
                name = exc.id
            elif isinstance(exc, ast.Call) and isinstance(exc.func, ast.Name):
                name = exc.func.id
            if name == "NotImplementedError":
                return "not_implemented"
        if isinstance(only, ast.Pass):
            return "empty_pass"
        if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis:
            return "empty_pass"
    return None


def _decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name):
            names.add(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.add(dec.attr)
    return names


def _class_is_abstract_or_exception(cls: ast.ClassDef) -> bool:
    for base in cls.bases:
        name = ""
        if isinstance(base, ast.Name):
            name = base.id
        elif isinstance(base, ast.Attribute):
            name = base.attr
        if name in {"ABC", "Protocol", "Exception", "BaseException", "RuntimeError", "ValueError", "TypedDict"}:
            return True
    return False


def _is_type_checking_guard(test: ast.expr) -> bool:
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def analyze_python_ast(rel: str, text: str) -> dict[str, Any]:
    """Single-pass Python AST extractor for quality, architecture, deps, and completeness."""
    result: dict[str, Any] = {
        "funcs": [],
        "total_funcs": 0,
        "typed_funcs": 0,
        "bare_except_lines": [],
        "broad_silent_except_lines": [],
        "global_lines": [],
        "deep_nested_funcs": [],
        "wide_param_funcs": [],
        "stub_locations": [],
        "regular_top_imports": set(),
        "optional_top_imports": set(),
        "full_imports": [],  # list of (level, module_or_empty, imported_names)
        "top_full_imports": [],  # module-level imports excluding function-body lazy imports
        "syntax_error": None,
    }
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        result["syntax_error"] = f"{rel}:{exc.lineno or 1}"
        return result

    is_init = Path(rel).name == "__init__.py"

    def visit_block(
        stmts: list[ast.stmt],
        in_optional_import_try: bool,
        in_abstract_cls: bool,
        in_func_body: bool = False,
    ) -> None:
        for node in stmts:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if in_optional_import_try:
                        result["optional_top_imports"].add(top)
                    else:
                        result["regular_top_imports"].add(top)
                    entry = (0, alias.name, [])
                    result["full_imports"].append(entry)
                    if not in_func_body:
                        result["top_full_imports"].append(entry)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                names = [a.name for a in node.names if a.name != "*"]
                if node.level == 0 and mod:
                    top = mod.split(".")[0]
                    if in_optional_import_try:
                        result["optional_top_imports"].add(top)
                    else:
                        result["regular_top_imports"].add(top)
                entry = (node.level, mod, names)
                result["full_imports"].append(entry)
                if not in_func_body:
                    result["top_full_imports"].append(entry)
            elif isinstance(node, ast.Global):
                result["global_lines"].append(f"{rel}:{node.lineno}")
            elif isinstance(node, ast.ClassDef):
                cls_abs = in_abstract_cls or _class_is_abstract_or_exception(node)
                visit_block(node.body, in_optional_import_try, cls_abs, in_func_body)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result["total_funcs"] += 1
                args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
                non_self = [a for a in args if a.arg not in {"self", "cls"}]
                has_arg_type = any(a.annotation is not None for a in non_self)
                has_ret_type = node.returns is not None
                if has_ret_type or (non_self and has_arg_type):
                    result["typed_funcs"] += 1

                end_ln = getattr(node, "end_lineno", None)
                length = (end_ln - node.lineno + 1) if end_ln is not None else 0
                if end_ln is not None:
                    result["funcs"].append(
                        {"file": rel, "function": node.name, "line": node.lineno, "lines": length}
                    )

                depth = _max_control_depth(node.body, 0)
                if depth >= 5:
                    result["deep_nested_funcs"].append(
                        {
                            "file": rel,
                            "function": node.name,
                            "line": node.lineno,
                            "depth": depth,
                            "lines": length,
                        }
                    )
                if len(non_self) >= 7:
                    result["wide_param_funcs"].append(
                        {
                            "file": rel,
                            "function": node.name,
                            "line": node.lineno,
                            "params": len(non_self),
                        }
                    )

                decs = _decorator_names(node)
                if not is_init and not in_abstract_cls and not (decs & {"abstractmethod", "overload"}):
                    stub_kind = _is_stub_body(node.body)
                    if stub_kind and not node.name.startswith("__"):
                        result["stub_locations"].append(
                            f"{rel}:{node.lineno} ({node.name}: {stub_kind})"
                        )

                visit_block(node.body, in_optional_import_try, False, True)
            elif isinstance(node, _TRY_STMT_TYPES):
                is_opt_try = (
                    in_optional_import_try
                    or any(
                        _is_import_error_handler(h) and not _handler_has_raise(h.body)
                        for h in node.handlers
                    )
                    or (
                        _is_pure_import_try(node.body)
                        and bool(node.handlers)
                        and all(
                            (_is_import_error_handler(h) or _is_broad_exception_type(h.type))
                            and not _handler_has_raise(h.body)
                            for h in node.handlers
                        )
                    )
                )
                visit_block(node.body, is_opt_try, in_abstract_cls, in_func_body)
                for h in node.handlers:
                    if h.type is None:
                        result["bare_except_lines"].append(f"{rel}:{h.lineno}")
                    if _is_broad_exception_type(h.type) and _is_silent_handler_body(h.body):
                        result["broad_silent_except_lines"].append(f"{rel}:{h.lineno}")
                    visit_block(h.body, in_optional_import_try, in_abstract_cls, in_func_body)
                visit_block(node.orelse, in_optional_import_try, in_abstract_cls, in_func_body)
                visit_block(node.finalbody, in_optional_import_try, in_abstract_cls, in_func_body)
            elif _MATCH_STMT_TYPES and isinstance(node, _MATCH_STMT_TYPES):
                for case in node.cases:
                    visit_block(case.body, in_optional_import_try, in_abstract_cls, in_func_body)
            elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                if isinstance(node, ast.If) and _is_type_checking_guard(node.test):
                    orelse = getattr(node, "orelse", None)
                    if orelse:
                        visit_block(orelse, in_optional_import_try, in_abstract_cls, in_func_body)
                    continue
                visit_block(node.body, in_optional_import_try, in_abstract_cls, in_func_body)
                orelse = getattr(node, "orelse", None)
                if orelse:
                    visit_block(orelse, in_optional_import_try, in_abstract_cls, in_func_body)

    visit_block(tree.body, False, False)
    return result


def rel_to_module_name(rel: str) -> str:
    """Map a Python source file relative path to its canonical dotted module name."""
    p = Path(rel)
    parts = list(p.parts)
    if "src" in parts:
        idx = parts.index("src")
        if idx + 1 < len(parts):
            parts = parts[idx + 1 :]
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = Path(parts[-1]).stem
    return ".".join(parts)


def analyze_architecture(
    py_file_infos: dict[str, dict[str, Any]],
    file_texts: dict[str, str],
) -> dict[str, Any]:
    """Build internal Python import graph for cycles, coupling hubs, layer violations, and globals."""
    mod_to_file: dict[str, str] = {}
    file_to_mod: dict[str, str] = {}
    for rel in py_file_infos:
        mod = rel_to_module_name(rel)
        if mod:
            file_to_mod[rel] = mod
            mod_to_file.setdefault(mod, rel)

    known_mods = set(mod_to_file.keys())
    adj: dict[str, set[str]] = {m: set() for m in known_mods}
    top_adj: dict[str, set[str]] = {m: set() for m in known_mods}
    global_locs: list[str] = []

    def _resolve_targets(src_mod: str, pkg_parts: list[str], items: list[tuple[int, str, list[str]]]) -> set[str]:
        targets: set[str] = set()
        for level, mod, names in items:
            candidates: list[str] = []
            if level > 0:
                up = level - 1
                if up <= len(pkg_parts):
                    base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else list(pkg_parts)
                    base = ".".join(base_parts)
                    if mod:
                        full = f"{base}.{mod}" if base else mod
                        sub_hits = [f"{full}.{n}" for n in names if f"{full}.{n}" in known_mods]
                        candidates.extend(sub_hits)
                        if not names or len(sub_hits) < len(names):
                            candidates.append(full)
                    else:
                        for n in names:
                            candidates.append(f"{base}.{n}" if base else n)
            elif mod:
                sub_hits = [f"{mod}.{n}" for n in names if f"{mod}.{n}" in known_mods]
                candidates.extend(sub_hits)
                if not names or len(sub_hits) < len(names):
                    candidates.append(mod)

            for cand in candidates:
                target = cand
                while target and target not in known_mods and "." in target:
                    target = target.rsplit(".", 1)[0]
                if target in known_mods and target != src_mod:
                    targets.add(target)
        return targets

    for rel, info in py_file_infos.items():
        global_locs.extend(info["global_lines"])
        src_mod = file_to_mod.get(rel)
        if not src_mod:
            continue
        is_pkg_init = Path(rel).name == "__init__.py"
        pkg_parts = src_mod.split(".") if is_pkg_init else src_mod.split(".")[:-1]
        adj[src_mod].update(_resolve_targets(src_mod, pkg_parts, info["full_imports"]))
        top_adj[src_mod].update(
            _resolve_targets(src_mod, pkg_parts, info.get("top_full_imports", info["full_imports"]))
        )

    # Tarjan SCC for module-level circular dependency detection (excluding function-body lazy imports)
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index_counter
        indices[v] = index_counter
        lowlink[v] = index_counter
        index_counter += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(top_adj.get(v, ())):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) >= 2:
                sccs.append(sorted(comp))

    sys_limit = sys.getrecursionlimit()
    if len(known_mods) + 100 > sys_limit:
        sys.setrecursionlimit(min(5000, len(known_mods) + 200))
    for node in sorted(known_mods):
        if node not in indices:
            strongconnect(node)

    circular_deps: list[dict[str, Any]] = []
    for comp in sorted(sccs, key=lambda c: (-len(c), c[0]))[:10]:
        comp_set = set(comp)
        # Extract a concrete cycle path within the SCC
        start = comp[0]
        path = [start]
        visited = {start}
        cur = start
        cycle_str = " <-> ".join(comp[:4])
        for _ in range(len(comp) + 1):
            nxts = sorted(w for w in top_adj.get(cur, ()) if w in comp_set)
            if not nxts:
                break
            if start in nxts and len(path) >= 2:
                cycle_str = " -> ".join(path + [start])
                break
            chosen = next((w for w in nxts if w not in visited), nxts[0])
            path.append(chosen)
            visited.add(chosen)
            cur = chosen
        circular_deps.append(
            {
                "size": len(comp),
                "cycle": cycle_str,
                "members": comp[:6],
            }
        )

    # Coupling Hubs: Ca (fan-in) * Ce (fan-out)
    ca_counts: Counter[str] = Counter()
    for u, targets in adj.items():
        for v in targets:
            ca_counts[v] += 1

    hubs: list[dict[str, Any]] = []
    for m in known_mods:
        ca = ca_counts[m]
        ce = len(adj[m])
        if ca >= 3 and ce >= 3:
            hubs.append(
                {
                    "module": m,
                    "file": mod_to_file[m],
                    "fan_in": ca,
                    "fan_out": ce,
                    "hub_score": ca * ce,
                }
            )
    hubs.sort(key=lambda x: (-x["hub_score"], -x["fan_in"], x["module"]))

    # Layer violation candidates
    layer_violations: list[dict[str, str]] = []
    for u, targets in adj.items():
        u_file = mod_to_file.get(u, "")
        u_parts = set(Path(u_file).parts[:-1])
        u_stem = Path(u_file).stem
        if u_stem in COMPOSITION_ROOT_STEMS:
            continue
        if (u_parts & LOWER_LAYERS) and not (u_parts & UPPER_LAYERS):
            for v in sorted(targets):
                v_file = mod_to_file.get(v, "")
                v_parts = set(Path(v_file).parts[:-1])
                if v_parts & UPPER_LAYERS:
                    layer_violations.append(
                        {
                            "kind": "reverse_layer_import",
                            "source": u_file,
                            "target": v_file,
                        }
                    )

    # Raw SQL in presentation route/page files
    for rel, text in file_texts.items():
        p = Path(rel)
        if p.suffix != ".py" or is_test_file(rel):
            continue
        name_l = p.name.lower()
        parts_l = {pt.lower() for pt in p.parts}
        if ("web" in parts_l or "views" in parts_l) and (
            name_l.startswith("routes") or "pages" in parts_l or name_l.startswith("views")
        ):
            m = RAW_SQL_RE.search(text)
            if m:
                ln = text.count("\n", 0, m.start()) + 1
                layer_violations.append(
                    {
                        "kind": "route_inline_sql",
                        "source": f"{rel}:{ln}",
                        "target": m.group(0).strip()[:48],
                    }
                )

    return {
        "internal_modules_count": len(known_mods),
        "internal_edges_count": sum(len(v) for v in adj.values()),
        "circular_dependencies_count": len(sccs),
        "circular_dependencies": circular_deps,
        "coupling_hubs": hubs[:10],
        "layer_violation_candidates": layer_violations[:15],
        "global_statement_count": len(global_locs),
        "global_statement_locations": global_locs[:10],
    }


def _parse_req_line(raw: str) -> tuple[str, bool] | None:
    """Return (normalized_pkg_name, is_unconstrained) from a PEP 508 spec string."""
    s = raw.split("#", 1)[0].strip()
    if not s or s.startswith(("-", "--", "git+", "http://", "https://")):
        return None
    s = s.split(";", 1)[0].strip()
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(.*)$", s)
    if not m:
        return None
    pkg = norm_pkg_name(m.group(1))
    constraint = m.group(2).strip()
    unconstrained = (not constraint) or ("*" in constraint and not re.search(r"[<>=!~]", constraint))
    return pkg, unconstrained


def _parse_pyproject_deps(text: str) -> tuple[set[str], set[str], list[str], str]:
    """Zero-dep lightweight parser for PEP 621 [project] dependencies (Python 3.9+ safe)."""
    prod_deps: set[str] = set()
    opt_deps: set[str] = set()
    unconstrained: list[str] = []
    status = "ok"

    section = ""
    collecting: str | None = None  # "prod" or "opt"
    buf: list[str] = []
    bracket_depth = 0

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        sec_m = re.match(r"^\[([^\]]+)\]$", line)
        if sec_m and collecting is None:
            section = sec_m.group(1).strip()
            continue

        if collecting is None:
            if section == "project" and re.match(r"^dynamic\s*=", line) and "dependencies" in line:
                status = "partial"
                continue
            if section == "project" and re.match(r"^dependencies\s*=\s*\[", line):
                collecting = "prod"
                after = line.split("[", 1)[1]
                bracket_depth = 1 + after.count("[") - after.count("]")
                buf = [after]
            elif section == "project.optional-dependencies" and "=" in line and "[" in line:
                collecting = "opt"
                after = line.split("[", 1)[1]
                bracket_depth = 1 + after.count("[") - after.count("]")
                buf = [after]
            else:
                continue
        else:
            bracket_depth += line.count("[") - line.count("]")
            buf.append(line)

        if collecting is not None and bracket_depth <= 0:
            blob = " ".join(buf)
            for item in re.findall(r"""["']([^"']+)["']""", blob):
                parsed = _parse_req_line(item)
                if not parsed:
                    continue
                pkg, is_unc = parsed
                if collecting == "prod":
                    prod_deps.add(pkg)
                    if is_unc:
                        unconstrained.append(pkg)
                else:
                    opt_deps.add(pkg)
            collecting = None
            buf = []
            bracket_depth = 0

    if collecting is not None:
        status = "partial"
    return prod_deps, opt_deps, unconstrained, status


def _discover_vendor_modules(root: Path) -> set[str]:
    mods: set[str] = set()
    vendor_roots = [
        p
        for p in [root / "vendor", *root.glob("*/vendor"), *root.glob("*/*/vendor")]
        if p.is_dir()
    ]
    for vendor_root in vendor_roots:
        for child in vendor_root.iterdir():
            if not child.is_dir():
                continue
            # e.g. vendor/ibapi-10.50.02 -> ibapi
            base = re.split(r"[-_]\d", child.name, maxsplit=1)[0].strip()
            if base:
                mods.add(base.lower())
            for sub in child.iterdir():
                if sub.is_dir() and (sub / "__init__.py").is_file():
                    mods.add(sub.name.lower())
    return mods


def analyze_dependencies(
    root: Path,
    rel_files: list[str],
    py_file_infos: dict[str, dict[str, Any]],
    test_py_imports: dict[str, set[str]],
) -> dict[str, Any]:
    """Subproject-scoped dependency hygiene analyzer (zero deps, Python 3.9+ safe)."""
    lockfiles = sorted(r for r in rel_files if Path(r).name in LOCKFILE_NAMES)
    vendored_mods = _discover_vendor_modules(root)

    # Collect internal module top-level names to exclude from external imports
    internal_top_names: set[str] = set()
    for rel in rel_files:
        p = Path(rel)
        if p.suffix == ".py":
            internal_top_names.add(p.stem.lower())
            if "src" in p.parts:
                idx = p.parts.index("src")
                if idx + 1 < len(p.parts):
                    internal_top_names.add(Path(p.parts[idx + 1]).stem.lower())
            if len(p.parts) >= 2:
                internal_top_names.add(p.parts[0].lower())
                internal_top_names.add(p.parent.name.lower())

    # Discover manifests grouped by nearest subproject directory
    py_scopes: dict[str, dict[str, Any]] = {}
    js_manifests: list[str] = []
    unconstrained_specs: list[str] = []

    for rel in rel_files:
        p = Path(rel)
        name = p.name
        scope_dir = p.parent.as_posix()
        if scope_dir == ".":
            scope_dir = ""

        if name == "pyproject.toml":
            text = safe_read_text(root / rel) or ""
            prod, opt, unc, status = _parse_pyproject_deps(text)
            entry = py_scopes.setdefault(
                scope_dir,
                {"manifests": [], "prod": set(), "opt": set(), "status": "ok"},
            )
            entry["manifests"].append(rel)
            entry["prod"].update(prod)
            entry["opt"].update(opt)
            if status != "ok":
                entry["status"] = "partial"
            for u in unc:
                unconstrained_specs.append(f"{rel}: {u}")
        elif name == "requirements.txt" or (name.startswith("requirements-") and name.endswith(".txt")):
            text = safe_read_text(root / rel) or ""
            entry = py_scopes.setdefault(
                scope_dir,
                {"manifests": [], "prod": set(), "opt": set(), "status": "ok"},
            )
            entry["manifests"].append(rel)
            for line in text.splitlines():
                parsed = _parse_req_line(line)
                if not parsed:
                    continue
                pkg, is_unc = parsed
                entry["prod"].add(pkg)
                if is_unc:
                    unconstrained_specs.append(f"{rel}: {pkg}")
        elif name == "package.json":
            js_manifests.append(rel)
            text = safe_read_text(root / rel) or ""
            try:
                pkg_data = json.loads(text)
                for sec in ("dependencies", "devDependencies"):
                    deps = pkg_data.get(sec)
                    if isinstance(deps, dict):
                        for k, v in deps.items():
                            if isinstance(v, str) and v.strip() in {"*", "latest", ""}:
                                unconstrained_specs.append(f"{rel}: {k}={v!r}")
            except ValueError:
                pass

    def find_nearest_scope(rel: str) -> str | None:
        cur = Path(rel).parent
        while True:
            key = "" if cur.as_posix() == "." else cur.as_posix()
            if key in py_scopes:
                return key
            if cur == cur.parent or cur.as_posix() == ".":
                break
            cur = cur.parent
        return None

    scope_imports: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    scope_all_imports: dict[str, set[str]] = defaultdict(set)
    vendored_used: set[str] = set()

    for rel, info in py_file_infos.items():
        scope = find_nearest_scope(rel)
        if scope is None:
            continue
        for imp in info["regular_top_imports"]:
            imp_l = imp.lower()
            if imp in STDLIB_MODULES or imp_l in STDLIB_MODULES:
                continue
            if imp_l in vendored_mods:
                vendored_used.add(imp)
                continue
            if imp_l in internal_top_names:
                continue
            scope_imports[scope][imp].append(rel)
            scope_all_imports[scope].add(imp_l)
        for imp in info["optional_top_imports"]:
            imp_l = imp.lower()
            if imp_l in vendored_mods:
                vendored_used.add(imp)
            scope_all_imports[scope].add(imp_l)

    for rel, imps in test_py_imports.items():
        scope = find_nearest_scope(rel)
        if scope is None:
            continue
        for imp in imps:
            scope_all_imports[scope].add(imp.lower())

    undeclared_candidates: list[dict[str, str]] = []
    unused_candidates: list[dict[str, str]] = []

    for scope_dir, meta in sorted(py_scopes.items()):
        allowed_imports: set[str] = set()
        all_declared = meta["prod"] | meta["opt"]
        for pkg in all_declared:
            allowed_imports.add(pkg.replace("-", "_"))
            allowed_imports.add(pkg.replace("-", ""))
            if pkg in PYPI_TO_IMPORT_MAP:
                allowed_imports.update(PYPI_TO_IMPORT_MAP[pkg])

        scope_label = scope_dir or "."
        for imp, files in sorted(scope_imports.get(scope_dir, {}).items()):
            if imp.lower() not in allowed_imports:
                undeclared_candidates.append(
                    {
                        "scope": scope_label,
                        "import": imp,
                        "sample_file": sorted(files)[0],
                    }
                )

        if meta["status"] == "ok":
            used_set = scope_all_imports.get(scope_dir, set())
            for pkg in sorted(meta["prod"]):
                if pkg in RUNTIME_OR_PLUGIN_PKGS:
                    continue
                expected = {pkg.replace("-", "_"), pkg.replace("-", "")}
                if pkg in PYPI_TO_IMPORT_MAP:
                    expected.update(PYPI_TO_IMPORT_MAP[pkg])
                if not (expected & used_set):
                    unused_candidates.append(
                        {
                            "scope": scope_label,
                            "package": pkg,
                            "manifest": meta["manifests"][0],
                        }
                    )

    return {
        "python_scopes_count": len(py_scopes),
        "js_manifests_count": len(js_manifests),
        "lockfiles_found": lockfiles,
        "unconstrained_specs": unconstrained_specs[:15],
        "undeclared_import_candidates": undeclared_candidates[:15],
        "unused_declared_dep_candidates": unused_candidates[:15],
        "vendored_imports_used": sorted(vendored_used),
    }


def analyze_consistency(rel_files: list[str], file_texts: dict[str, str]) -> dict[str, Any]:
    """Detect CSS token drift, scattered env reads, and duplicated frontend wrappers."""
    token_files = [
        r for r in rel_files
        if Path(r).suffix.lower() == ".css"
        and any(k in Path(r).name.lower() for k in ("tokens", "variables", "theme"))
    ]
    css_redecl: list[dict[str, Any]] = []
    if token_files:
        token_set = set(token_files)
        ds_prefix_re = re.compile(r"^--(?:c|fs|fw|lb|sp|radius|z|font)-")
        var_name_re = re.compile(r"(?<![A-Za-z0-9_-])(--[A-Za-z0-9_-]+)\s*:")
        per_file_vars: dict[str, list[str]] = {}
        var_file_owners: dict[str, set[str]] = defaultdict(set)
        for rel in rel_files:
            if Path(rel).suffix.lower() != ".css" or rel in token_set:
                continue
            vars_found = var_name_re.findall(file_texts.get(rel, ""))
            if vars_found:
                per_file_vars[rel] = vars_found
                for v in set(vars_found):
                    var_file_owners[v].add(rel)
        for rel, vars_found in per_file_vars.items():
            violations = [v for v in vars_found if ds_prefix_re.match(v)]
            if violations:
                css_redecl.append({"file": rel, "declarations": len(violations)})
        css_redecl.sort(key=lambda x: (-x["declarations"], x["file"]))

    env_counts: list[dict[str, Any]] = []
    custom_esc_files: list[str] = []
    raw_fetch_files: list[str] = []

    for rel, text in file_texts.items():
        if is_test_file(rel):
            continue
        ext = Path(rel).suffix.lower()
        if ext == ".py":
            hits = len(ENV_ACCESS_RE.findall(text))
            if hits > 0:
                env_counts.append({"file": rel, "count": hits})
        elif ext == ".js":
            if CUSTOM_ESC_JS_RE.search(text):
                # Exclude core helper module itself if named *core*.js
                if "core" not in Path(rel).stem.lower():
                    custom_esc_files.append(rel)
            if RAW_FETCH_JS_RE.search(text):
                raw_fetch_files.append(rel)

    env_counts.sort(key=lambda x: (-x["count"], x["file"]))
    return {
        "token_css_files": token_files,
        "css_token_redeclarations": css_redecl[:10],
        "env_access_files_count": len(env_counts),
        "top_env_access_files": env_counts[:5],
        "custom_esc_js_files": sorted(custom_esc_files)[:10],
        "raw_fetch_js_files_count": len(raw_fetch_files),
    }


def analyze_completeness(
    rel_files: list[str],
    py_file_infos: dict[str, dict[str, Any]],
    file_texts: dict[str, str],
    todo_locations: list[str],
) -> dict[str, Any]:
    """Detect stub functions and bidirectional static asset orphans."""
    stubs: list[str] = []
    for info in py_file_infos.values():
        stubs.extend(info["stub_locations"])

    # Map static files by their suffix after /static/
    static_files_by_rel: dict[str, list[str]] = defaultdict(list)
    for rel in rel_files:
        parts = Path(rel).parts
        if "static" in parts:
            idx = parts.index("static")
            sub = "/".join(parts[idx + 1 :])
            if sub:
                static_files_by_rel[sub].append(rel)

    missing_static_refs: list[dict[str, str]] = []
    referenced_static: set[str] = set()
    all_searchable_blob_parts: list[str] = []

    if static_files_by_rel:
        for rel, text in file_texts.items():
            ext = Path(rel).suffix.lower()
            if ext not in {".html", ".htm", ".jinja2", ".js", ".py", ".css"}:
                continue
            if not is_test_file(rel):
                all_searchable_blob_parts.append(text)
            if is_test_file(rel):
                continue
            for m in STATIC_REF_RE.finditer(text):
                ref_sub = m.group(2)
                referenced_static.add(ref_sub)
                if ref_sub not in static_files_by_rel:
                    ln = text.count("\n", 0, m.start()) + 1
                    missing_static_refs.append({"source": f"{rel}:{ln}", "ref": f"/static/{ref_sub}"})

    combined_non_test = "\n".join(all_searchable_blob_parts)
    orphan_static: list[str] = []
    for sub, full_paths in sorted(static_files_by_rel.items()):
        p = Path(sub)
        if p.suffix.lower() not in {".js", ".css"}:
            continue
        if sub in referenced_static or p.name in combined_non_test:
            continue
        orphan_static.append(full_paths[0])

    return {
        "stub_functions_count": len(stubs),
        "stub_function_locations": sorted(stubs)[:15],
        "todo_sample_locations": todo_locations[:12],
        "missing_static_refs": missing_static_refs[:15],
        "orphan_static_candidates": orphan_static[:15],
    }


def _test_func_has_assertion(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    local_assert_helpers: set[str] | None = None,
) -> bool:
    helpers = local_assert_helpers or set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Assert):
            return True
        if isinstance(sub, ast.Call):
            fn_name = ""
            if isinstance(sub.func, ast.Name):
                fn_name = sub.func.id
            elif isinstance(sub.func, ast.Attribute):
                fn_name = sub.func.attr
            fn_l = fn_name.lower()
            if (
                fn_name in helpers
                or fn_l in {"raises", "warns", "deprecated_call", "fail", "xfail"}
                or fn_l.startswith(("assert", "check", "verify", "_assert", "_check", "_verify"))
            ):
                return True
    return False


def analyze_test_health(
    root: Path,
    rel_files: list[str],
    file_texts: dict[str, str],
    churn_hotspots: list[dict[str, Any]],
    largest_source_files: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, set[str]]]:
    """Analyze Python test substance, sleep brittleness, and unmapped core/hotspot files."""
    test_funcs_total = 0
    weak_tests: list[str] = []
    sleep_locs: list[str] = []
    test_imported_tokens: set[str] = set()
    test_py_imports: dict[str, set[str]] = defaultdict(set)
    test_filename_stems: set[str] = set()

    for rel in rel_files:
        p = Path(rel)
        if not is_test_file(rel) or p.suffix != ".py":
            continue
        test_filename_stems.add(p.stem.lower())
        text = file_texts.get(rel, "")
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            continue

        local_assert_helpers: set[str] = set()
        for top_node in tree.body:
            if (
                isinstance(top_node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and not top_node.name.startswith("test_")
                and _test_func_has_assertion(top_node)
            ):
                local_assert_helpers.add(top_node.name)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    test_py_imports[rel].add(a.name.split(".")[0])
                    for part in a.name.split("."):
                        test_imported_tokens.add(part.lower())
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    test_py_imports[rel].add(node.module.split(".")[0])
                    for part in node.module.split("."):
                        test_imported_tokens.add(part.lower())
                for a in node.names:
                    test_imported_tokens.add(a.name.lower())
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                test_funcs_total += 1
                if not _test_func_has_assertion(node, local_assert_helpers):
                    weak_tests.append(f"{rel}:{node.lineno} ({node.name})")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and node.func.attr == "sleep":
                    if isinstance(node.func.value, ast.Name) and node.func.value.id in {"time", "asyncio"}:
                        sleep_locs.append(f"{rel}:{node.lineno}")

    # Combine all test file contents for coarse mention fallback
    all_test_text = "\n".join(
        file_texts.get(r, "") for r in rel_files if is_test_file(r) and Path(r).suffix == ".py"
    )

    candidate_sources: list[tuple[str, str]] = []
    seen_src: set[str] = set()
    for hot in churn_hotspots:
        f = hot["file"]
        if f.endswith(".py") and f not in seen_src:
            seen_src.add(f)
            candidate_sources.append((f, f"近30天修改{hot['commits']}次"))
    for item in largest_source_files[:15]:
        f = item["file"]
        if f.endswith(".py") and f not in seen_src:
            seen_src.add(f)
            candidate_sources.append((f, f"{item['lines']}行核心模块"))

    unmapped_hotspots: list[dict[str, str]] = []
    for f, reason in candidate_sources:
        stem = Path(f).stem
        if stem in {"__init__", "__main__"}:
            continue
        stem_l = stem.lower()
        covered = (
            stem_l in test_imported_tokens
            or any(stem_l in ts for ts in test_filename_stems)
            or re.search(rf"\b{re.escape(stem)}\b", all_test_text) is not None
        )
        if not covered:
            unmapped_hotspots.append({"file": f, "reason": reason})

    cov_artifacts = [
        name
        for name in (".coverage", "coverage.xml", "htmlcov/index.html", "coverage/coverage-summary.json")
        if (root / name).exists()
    ]

    return (
        {
            "test_functions_total": test_funcs_total,
            "weak_test_candidates_count": len(weak_tests),
            "weak_test_candidates": weak_tests[:12],
            "sleep_in_tests_count": len(sleep_locs),
            "sleep_in_tests_locations": sleep_locs[:12],
            "unmapped_hotspot_candidates": unmapped_hotspots[:12],
            "coverage_artifacts_found": cov_artifacts,
        },
        test_py_imports,
    )


def _adr_is_settled(text: str) -> bool:
    for raw in text.splitlines()[:30]:
        m = re.match(
            r"^\s*(?:[-*>]\s*)?(?:\*\*)?(?:status|状态)(?:\*\*)?\s*[:：]\s*(.+)$",
            raw,
            re.IGNORECASE,
        )
        if m:
            val = m.group(1).strip().lower()
            return not any(k in val for k in ("draft", "proposed", "草案", "提议", "待定", "wip"))
    head = "\n".join(text.splitlines()[:15]).lower()
    return not any(k in head for k in ("status: draft", "status: proposed", "状态：草案", "状态：提议"))


def _scan_markdown_dead_links(root: Path, doc_rel: str, text: str) -> list[dict[str, str]]:
    broken: list[dict[str, str]] = []
    in_fence = False
    doc_dir = (root / doc_rel).parent

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        stripped = raw_line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        # Strip inline code spans before scanning links
        line_clean = re.sub(r"`[^`]*`", "", raw_line)
        for m in MD_LINK_RE.finditer(line_clean):
            target = m.group(1).strip()
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://", "tel:", "javascript:")):
                continue
            if any(ch in target for ch in ("<", ">", "{", "}", "*")):
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            resolved_rel = (doc_dir / path_part)
            resolved_root = (root / path_part.lstrip("/"))
            if not resolved_rel.exists() and not resolved_root.exists():
                broken.append({"source": f"{doc_rel}:{lineno}", "target": target})
    return broken


def analyze_doc_health(
    root: Path,
    is_git: bool,
    rel_files: list[str],
    file_texts: dict[str, str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Bucket living docs vs settled ADRs/frozen snapshots and scan Markdown dead links."""
    root_docs = [
        "README.md",
        "TODO.md",
        "USAGE.md",
        "PROJECT.md",
        "CLAUDE.md",
        "AGENTS.md",
        ".agents/CODE_MAP.md",
    ]
    rel_set = set(rel_files)
    candidates: list[str] = [item for item in root_docs if item in rel_set]
    root_doc_set = set(root_docs)

    for rel in rel_files:
        p = Path(rel)
        if rel in root_doc_set:
            continue
        if len(p.parts) == 2 and p.parts[0] == "docs" and p.suffix.lower() in {".md", ".html"}:
            candidates.append(rel)
        elif (
            len(p.parts) == 3
            and p.parts[0] == "docs"
            and p.parts[1] == "adr"
            and p.suffix.lower() == ".md"
            and p.name != "template.md"
        ):
            candidates.append(rel)

    living_docs: list[dict[str, Any]] = []
    settled_adrs: list[dict[str, Any]] = []
    frozen_benchmarks: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []
    broken_links: list[dict[str, str]] = []

    for rel in candidates[:120]:
        text = file_texts.get(rel)
        if text is None:
            text = safe_read_text(root / rel) or ""
        line_count = len(text.splitlines())

        is_adr_record = re.match(r"^docs/adr/\d{4}-.*\.md$", rel) is not None
        is_frozen = (
            rel in {"CLAUDE.md", "docs/last_run.md"}
            or "docs/reviews/" in rel
            or re.search(r"20\d{2}-\d{2}-\d{2}", rel) is not None
        )
        bucket = "living"
        if is_adr_record and _adr_is_settled(text):
            bucket = "settled_adr"
        elif is_frozen:
            bucket = "frozen"

        entry: dict[str, Any] = {
            "file": rel,
            "lines": line_count,
            "bucket": bucket,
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

        all_rows.append(entry)
        if bucket == "living":
            living_docs.append(entry)
            if Path(rel).suffix.lower() == ".md":
                broken_links.extend(_scan_markdown_dead_links(root, rel, text))
        elif bucket == "settled_adr":
            settled_adrs.append(entry)
        else:
            frozen_benchmarks.append(entry)

    sort_key = lambda r: (r["commits_behind"] is None, -(r["commits_behind"] or 0), r["file"])
    living_docs.sort(key=sort_key)
    all_rows.sort(key=sort_key)

    return (
        {
            "living_docs": living_docs,
            "stale_living_docs_count": sum(1 for d in living_docs if (d["commits_behind"] or 0) >= 5),
            "settled_adrs_count": len(settled_adrs),
            "frozen_benchmarks_count": len(frozen_benchmarks),
            "broken_doc_links_count": len(broken_links),
            "broken_doc_links": broken_links[:20],
        },
        all_rows,
    )


def collect_churn(
    root: Path, is_git: bool, days: int, src_lines_by_file: dict[str, int]
) -> tuple[str, list[dict[str, Any]]]:
    """Compute most frequently edited non-test source files over recent N days (with rename tracking)."""
    if not is_git:
        return "not_git", []
    rc, out = run_git(
        root,
        ["log", "-M", f"--since={days} days ago", "--relative", "--name-only", "--pretty=format:", "--", "."],
    )
    if rc != 0:
        return "git_unavailable_or_timeout", []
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
    return "ok", hotspots[:15]


def detect_ai_and_guardrails(rel_files: list[str]) -> dict[str, list[str]]:
    rules = [
        r
        for r in rel_files
        if r.startswith(".agents/rules/") or r in {"CLAUDE.md", "AGENTS.md", ".agents/CODE_MAP.md"}
    ]
    skills = [r for r in rel_files if r.startswith(".agents/skills/") and r.endswith("/SKILL.md")]
    adrs = [
        r
        for r in rel_files
        if r.startswith("docs/adr/")
        and r.endswith(".md")
        and Path(r).name not in {"README.md", "template.md"}
    ]
    workflows = [r for r in rel_files if r.startswith(".github/workflows/")]
    manifests = [
        r
        for r in rel_files
        if Path(r).name in {"pyproject.toml", "package.json", "requirements.txt", "Cargo.toml", "go.mod"}
    ]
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
    file_texts: dict[str, str] = {}
    py_file_infos: dict[str, dict[str, Any]] = {}

    test_files_count = 0
    src_code_files_count = 0
    doc_lines_total = 0
    code_lines_total = 0
    todo_markers = 0
    todo_locations: list[str] = []
    bare_except_locs: list[str] = []
    broad_silent_except_locs: list[str] = []
    syntax_error_locs: list[str] = []
    total_py_funcs = 0
    typed_py_funcs = 0
    untyped_by_file: dict[str, int] = {}
    long_py_funcs: list[dict[str, Any]] = []
    deep_nested_funcs: list[dict[str, Any]] = []
    wide_param_funcs: list[dict[str, Any]] = []
    js_func_names: dict[str, list[str]] = defaultdict(list)

    for rel in rel_files:
        p = Path(rel)
        ext = p.suffix.lower() or "(no-ext)"
        if ext in BINARY_EXTS:
            continue
        text = safe_read_text(root / rel)
        if text is None:
            continue
        lines = text.splitlines()
        line_count = len(lines)
        ext_stats[ext]["files"] += 1
        ext_stats[ext]["lines"] += line_count

        if ext in DOC_EXTS or is_doc_html(rel):
            doc_lines_total += line_count
            if ext == ".md":
                file_texts[rel] = text
            continue

        if ext in CODE_EXTS:
            file_texts[rel] = text
            code_lines_total += line_count
            is_test = is_test_file(rel)
            if is_test:
                test_files_count += 1
            else:
                src_code_files_count += 1
                src_lines_by_file[rel] = line_count
                code_files.append({"file": rel, "lines": line_count, "ext": ext})

            for m in TODO_RE.finditer(text):
                todo_markers += 1
                if not is_test and len(todo_locations) < 20:
                    ln = text.count("\n", 0, m.start()) + 1
                    todo_locations.append(f"{rel}:{ln} ({m.group(0)})")

            if ext == ".py" and not is_test:
                py_info = analyze_python_ast(rel, text)
                py_file_infos[rel] = py_info
                if py_info["syntax_error"]:
                    syntax_error_locs.append(py_info["syntax_error"])
                bare_except_locs.extend(py_info["bare_except_lines"])
                broad_silent_except_locs.extend(py_info["broad_silent_except_lines"])
                total_py_funcs += py_info["total_funcs"]
                typed_py_funcs += py_info["typed_funcs"]
                untyped_cnt = py_info["total_funcs"] - py_info["typed_funcs"]
                if untyped_cnt > 0:
                    untyped_by_file[rel] = untyped_cnt
                long_py_funcs.extend(py_info["funcs"])
                deep_nested_funcs.extend(py_info["deep_nested_funcs"])
                wide_param_funcs.extend(py_info["wide_param_funcs"])
            elif ext == ".js" and not is_test:
                for m in JS_FUNC_RE.finditer(text):
                    fn_name = m.group(1)
                    if fn_name in JS_DUP_IGNORE:
                        continue
                    snippet = text[m.start() : m.start() + 240]
                    if "DeskCore." in snippet:
                        continue
                    js_func_names[fn_name].append(rel)

    code_files.sort(key=lambda x: (-x["lines"], x["file"]))
    long_py_funcs.sort(key=lambda x: (-x["lines"], x["file"]))
    deep_nested_funcs.sort(key=lambda x: (-x["depth"], -x["lines"], x["file"]))
    wide_param_funcs.sort(key=lambda x: (-x["params"], x["file"]))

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
        {"file": rel, "label": short_label(rel), "untyped_funcs": cnt}
        for rel, cnt in sorted(untyped_by_file.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    ]
    test_ratio = round((test_files_count / src_code_files_count), 2) if src_code_files_count else 0.0

    churn_status, churn_hotspots = collect_churn(root, is_git, days, src_lines_by_file)
    architecture_health = analyze_architecture(py_file_infos, file_texts)
    test_health, test_py_imports = analyze_test_health(
        root, rel_files, file_texts, churn_hotspots, code_files
    )
    dependency_hygiene = analyze_dependencies(root, rel_files, py_file_infos, test_py_imports)
    consistency = analyze_consistency(rel_files, file_texts)
    completeness = analyze_completeness(rel_files, py_file_infos, file_texts, todo_locations)
    doc_health, doc_drift = analyze_doc_health(root, is_git, rel_files, file_texts)
    guardrails = detect_ai_and_guardrails(rel_files)

    return {
        "summary": {
            "repo_name": root.resolve().name,
            "root": redact_path(root),
            "is_git": is_git,
            "branch": branch,
            "head_sha": head_sha,
            "head_date": head_date,
            "churn_status": churn_status,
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
        "architecture_health": architecture_health,
        "code_quality": {
            "deep_nested_functions_count": len(deep_nested_funcs),
            "deep_nested_functions": deep_nested_funcs[:15],
            "wide_param_functions_count": len(wide_param_funcs),
            "wide_param_functions": wide_param_funcs[:10],
            "broad_silent_except_count": len(broad_silent_except_locs),
            "broad_silent_except_locations": broad_silent_except_locs[:15],
            "duplicate_js_helpers": duplicate_js_helpers,
        },
        "dependency_hygiene": dependency_hygiene,
        "consistency": consistency,
        "completeness": completeness,
        "test_health": test_health,
        "doc_health": doc_health,
        "top_languages": ext_ranked,
        "largest_source_files": code_files[:top_n],
        "longest_python_functions": long_funcs_over_80,
        "duplicate_js_helpers": duplicate_js_helpers,
        "churn_hotspots": churn_hotspots[:10],
        "doc_drift": doc_drift,
        "guardrails": guardrails,
    }


def render_markdown(data: dict[str, Any], days: int) -> str:
    s = data["summary"]
    ai = data["ai_readiness"]
    arch = data["architecture_health"]
    cq = data["code_quality"]
    deps = data["dependency_hygiene"]
    cons = data["consistency"]
    comp = data["completeness"]
    th = data["test_health"]
    dh = data["doc_health"]
    lines: list[str] = []

    lines.append(f"# Repo Pulse v2.0 十维定量基线 — {s['repo_name']}")
    lines.append("")
    lines.append("## 1. 仓库概览与核心健康指标")
    lines.append("| 指标 | 实测数值 |")
    lines.append("|---|---|")
    lines.append(f"| 分支 / HEAD | `{s['branch']}` @ `{s['head_sha']}` ({s['head_date']}) |")
    lines.append(f"| 代码文件 / 测试文件（比值） | {s['source_code_files']} / {s['test_files']} (`{s['test_to_source_file_ratio']}`) |")
    lines.append(f"| 代码总行数 / 文档总行数 | {s['code_lines_total']:,} / {s['doc_lines_total']:,} |")
    lines.append(f"| AI 上下文超载文件（≥800行 / ≥1500行） | **{ai['files_over_800_lines']}** / **{ai['files_over_1500_lines']}** |")
    lines.append(f"| Python 函数类型标注覆盖率 | **{ai['python_type_annotation_pct']}%** ({ai['python_functions_typed']}/{ai['python_functions_total']}) |")
    if ai.get("top_untyped_python_files"):
        top_u = ", ".join(f"`{x['label']}`({x['untyped_funcs']})" for x in ai["top_untyped_python_files"][:5])
        lines.append(f"| 未标注 Python 函数 Top 5 文件 | {top_u} |")
    lines.append(f"| 超长函数(≥80行) / 深嵌套(≥5层) / 多参(≥7) | {ai['python_functions_over_80_lines']} / **{cq['deep_nested_functions_count']}** / {cq['wide_param_functions_count']} |")
    lines.append(f"| 裸 `except:` / 宽泛静默吞错(`pass`/`continue`) | {ai['bare_except_count']} / **{cq['broad_silent_except_count']}** |")
    lines.append(f"| 语法解析失败 / 代码 `TODO/FIXME` 标记 | {ai['python_syntax_errors']} / {ai['todo_fixme_markers']} |")
    lines.append("")

    # D1 [ARCH]
    lines.append("## 2. [D1 ARCH] 架构拓扑健康度（依赖图 / 循环依赖 / 耦合中枢 / 越权）")
    lines.append(
        f"- 内部 Python 模块节点：{arch['internal_modules_count']} · 有向依赖边：{arch['internal_edges_count']} "
        f"· **循环依赖环：{arch['circular_dependencies_count']}** · `global` 语句：{arch['global_statement_count']}"
    )
    if arch["circular_dependencies"]:
        lines.append("| 环节点数 | 循环依赖路径 |")
        lines.append("|---|---|")
        for c in arch["circular_dependencies"][:6]:
            lines.append(f"| {c['size']} | `{c['cycle']}` |")
    if arch["coupling_hubs"]:
        lines.append("")
        lines.append("| 高耦合架构中枢（Ca≥3 且 Ce≥3） | 扇入 Ca | 扇出 Ce | 耦合分(Ca×Ce) |")
        lines.append("|---|---|---|---|")
        for h in arch["coupling_hubs"][:8]:
            lines.append(f"| `{h['file']}` | {h['fan_in']} | {h['fan_out']} | **{h['hub_score']}** |")
    if arch["layer_violation_candidates"]:
        lines.append("")
        lines.append("- **分层越权/路由直拼 SQL 静态候选（需 Subagent 核实）**：")
        for v in arch["layer_violation_candidates"][:6]:
            lines.append(f"  - `[{v['kind']}]` `{v['source']}` → `{v['target']}`")
    lines.append("")

    # D2 [QUALITY]
    lines.append("## 3. [D2 QUALITY] 大文件、复杂度热点与重复工具函数")
    lines.append("| 排名 | 文件路径 | 行数 | AI 上下文评级 |")
    lines.append("|---|---|---|---|")
    for idx, item in enumerate(data["largest_source_files"], 1):
        badge = "🔴 巨石(≥1500)" if item["lines"] >= 1500 else ("🟡 偏大(≥800)" if item["lines"] >= 800 else "🟢 适中")
        lines.append(f"| {idx} | `{item['file']}` | {item['lines']} | {badge} |")
    if cq["deep_nested_functions"]:
        lines.append("")
        lines.append("| 深嵌套函数（控制流深度≥5） | 位置 | 嵌套深度 | 行数 |")
        lines.append("|---|---|---|---|")
        for fn in cq["deep_nested_functions"][:8]:
            lines.append(f"| `{fn['function']}()` | `{fn['file']}:{fn['line']}` | **{fn['depth']}** | {fn['lines']} |")
    if cq["broad_silent_except_locations"]:
        lines.append(f"- **宽泛静默吞错抽样**：{', '.join(f'`{x}`' for x in cq['broad_silent_except_locations'][:8])}")
    if data["duplicate_js_helpers"]:
        lines.append("")
        lines.append("| 跨文件重复 JS 工具函数（已滤生命周期） | 出现文件数 | 示例文件 |")
        lines.append("|---|---|---|")
        for dup in data["duplicate_js_helpers"][:8]:
            sample = ", ".join(f"`{Path(p).name}`" for p in dup["files"][:4])
            lines.append(f"| `{dup['name']}()` | {dup['count']} | {sample} |")
    lines.append("")

    # D3 [DEPS]
    lines.append("## 4. [D3 DEPS] 库与依赖治理（按子工程最近清单就近归属）")
    lines.append(
        f"- Python 依赖子工程数：{deps['python_scopes_count']} · JS 清单：{deps['js_manifests_count']} "
        f"· Lockfiles：{', '.join(f'`{x}`' for x in deps['lockfiles_found']) or '无'} "
        f"· `vendor/` 本地包：{', '.join(f'`{x}`' for x in deps['vendored_imports_used']) or '无'}"
    )
    if deps["unconstrained_specs"]:
        lines.append(f"- **无版本约束依赖**：{', '.join(f'`{x}`' for x in deps['unconstrained_specs'][:8])}")
    if deps["undeclared_import_candidates"]:
        lines.append("- **幽灵依赖静态候选（源码导入但最近清单未声明，需核实）**：")
        for item in deps["undeclared_import_candidates"][:8]:
            lines.append(f"  - `[{item['scope']}]` `import {item['import']}`（例：`{item['sample_file']}`）")
    if deps["unused_declared_dep_candidates"]:
        lines.append("- **僵尸依赖静态候选（清单声明但子工程零导入，需核实运行时插件）**：")
        for item in deps["unused_declared_dep_candidates"][:8]:
            lines.append(f"  - `[{item['scope']}]` `{item['package']}`（声明于 `{item['manifest']}`）")
    lines.append("")

    # D4 [CONSIST] & D5 [COMPLETE]
    lines.append("## 5. [D4 CONSIST & D5 COMPLETE] 跨模块一致性与端到端完整性")
    redecl_str = ", ".join(f"`{short_label(x['file'])}`({x['declarations']})" for x in cons["css_token_redeclarations"][:5]) or "无"
    env_str = ", ".join(f"`{short_label(x['file'])}`({x['count']})" for x in cons["top_env_access_files"][:5]) or "无"
    lines.append(f"- **CSS Token 非真源重声明**：{redecl_str}")
    lines.append(f"- **环境变量散落读取**：{cons['env_access_files_count']} 个文件（Top: {env_str}）")
    lines.append(f"- **前端私写 `esc()` / 直调 `fetch()`**：{len(cons['custom_esc_js_files'])} / {cons['raw_fetch_js_files_count']} 个 JS 文件")
    lines.append(
        f"- **桩函数/未实现体**：{comp['stub_functions_count']} 处"
        + (f"（{', '.join(f'`{x}`' for x in comp['stub_function_locations'][:5])}）" if comp["stub_function_locations"] else "")
    )
    lines.append(
        f"- **静态资源断链 / 零引用孤儿候选**：**{len(comp['missing_static_refs'])}** / {len(comp['orphan_static_candidates'])}"
    )
    if comp["missing_static_refs"]:
        for m in comp["missing_static_refs"][:5]:
            lines.append(f"  - 断链：`{m['source']}` → `{m['ref']}`")
    if comp["orphan_static_candidates"]:
        lines.append(f"  - 孤儿静态候选：{', '.join(f'`{short_label(x)}`' for x in comp['orphan_static_candidates'][:6])}")
    lines.append("")

    # D6 [TEST]
    lines.append("## 6. [D6 TEST] 测试覆盖映射与含金量（静态候选需 Subagent 结合集成测试证伪）")
    lines.append(
        f"- Python `test_*` 用例数：{th['test_functions_total']} · 弱断言候选：{th['weak_test_candidates_count']} "
        f"· 测试内 `sleep()`：{th['sleep_in_tests_count']} · 现有覆盖率产物：{', '.join(th['coverage_artifacts_found']) or '无'}"
    )
    if th["unmapped_hotspot_candidates"]:
        lines.append("| 高频/核心源码（零静态测试映射候选） | 风险原因 |")
        lines.append("|---|---|")
        for u in th["unmapped_hotspot_candidates"][:8]:
            lines.append(f"| `{u['file']}` | {u['reason']} |")
    if th["weak_test_candidates"]:
        lines.append(f"- **弱断言测试抽样**：{', '.join(f'`{x}`' for x in th['weak_test_candidates'][:6])}")
    if th["sleep_in_tests_locations"]:
        lines.append(f"- **脆性 `sleep` 抽样**：{', '.join(f'`{x}`' for x in th['sleep_in_tests_locations'][:6])}")
    lines.append("")

    # Churn Hotspots
    if data["churn_hotspots"]:
        lines.append(f"## 7. 近 {days} 天高频修改热区（Churn × 体积，状态: `{s['churn_status']}`）")
        lines.append("| 文件 | 修改次数 | 当前行数 |")
        lines.append("|---|---|---|")
        for hot in data["churn_hotspots"][:10]:
            lines.append(f"| `{hot['file']}` | {hot['commits']} | {hot['lines']} |")
        lines.append("")

    # D7 [DOC]
    lines.append("## 8. [D7 DOC] 活文档同步状态与 Markdown 死链扫描")
    lines.append(
        f"- 活文档数：{len(dh['living_docs'])}（落后≥5次源码提交：**{dh['stale_living_docs_count']}**） · "
        f"已定稿 ADR：{dh['settled_adrs_count']} 篇（不计漂移） · 历史基准/归档：{dh['frozen_benchmarks_count']} 篇 · "
        f"**本地 Markdown 死链：{dh['broken_doc_links_count']}**"
    )
    if dh["living_docs"]:
        lines.append("| 活文档路径 | 行数 | 最后更新 | 落后源码提交数 |")
        lines.append("|---|---|---|---|")
        for doc in dh["living_docs"][:20]:
            behind = "-" if doc["commits_behind"] is None else str(doc["commits_behind"])
            warn = " ⚠️" if (doc["commits_behind"] or 0) >= 5 else ""
            lines.append(f"| `{doc['file']}` | {doc['lines']} | {doc['last_commit_date']} | {behind}{warn} |")
    if dh["broken_doc_links"]:
        lines.append("")
        lines.append("- **Markdown 本地死链（抽样）**：")
        for bl in dh["broken_doc_links"][:10]:
            lines.append(f"  - `{bl['source']}` → `{bl['target']}`")
    lines.append("")

    g = data["guardrails"]
    lines.append("## 9. 已有 AI 指引、ADR 与工程门禁资产")
    lines.append(f"- **AI 规则与索引**：{len(g['ai_docs_and_rules'])} 项（{', '.join(f'`{x}`' for x in g['ai_docs_and_rules'][:8]) or '无'}）")
    lines.append(f"- **Skills**：{len(g['skills'])} 项 · **ADR 架构决策**：{len(g['adrs'])} 篇 · **CI Workflows**：{len(g['ci_workflows'])} 个")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="10-dimension repo pulse scanner (v2.0)")
    parser.add_argument("--root", default=".", help="Repository root path")
    parser.add_argument("--top", type=int, default=15, help="Max largest files to display")
    parser.add_argument("--days", type=int, default=30, help="Git churn lookback days")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Output format")
    args = parser.parse_args()

    raw_root = Path(args.root)
    if not raw_root.expanduser().is_dir():
        print(f"Error: directory not found: {redact_path(raw_root)}", file=sys.stderr)
        return 2
    root = raw_root.expanduser().resolve()

    report = analyze_repo(root, top_n=args.top, days=args.days)
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report, days=args.days))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
