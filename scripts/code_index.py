#!/usr/bin/env python3
"""Zero-dependency repository code locator, outline extractor, impact analyzer, and CODE_MAP sync tool.

职责：用 Python 标准库静态解析全仓 Python AST、FastAPI 路由、SQLite 表、前端 JS/HTML 与单测映射，
     提供 locate / outline / impact / sync 四个极省 Token 的本地查询与防腐烂同步子命令。
写边界：仅在显式执行 `sync --write` 时更新 `.agents/CODE_MAP.md` 的自动生成区块，绝不修改业务源码。
"""

from __future__ import annotations

import argparse
import ast
import gc
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "restart" / "engine" / "src" / "ibkr_engine"
WEB_STATIC_ROOT = SRC_ROOT / "web" / "static"
WEB_TEMPLATES_ROOT = SRC_ROOT / "web" / "templates"
TESTS_ROOT = REPO_ROOT / "restart" / "engine" / "tests"
ADR_ROOT = REPO_ROOT / "docs" / "adr"
CODE_MAP_PATH = REPO_ROOT / ".agents" / "CODE_MAP.md"

AUTO_START = "<!-- AUTO-GENERATED:START -->"
AUTO_END = "<!-- AUTO-GENERATED:END -->"

FLOW_MAP_PATH = REPO_ROOT / "docs" / "FLOW_MAP.md"
ARCH_DOC_PATH = REPO_ROOT / "docs" / "现行架构.md"
FLOW_MAP_MAX_LINES = 200
FLOW_MIN_SYMBOL_REFS = 20
FLOW_MIN_ROUTE_REFS = 12
ADR_WATERMARK_RE = re.compile(r"ADR\s*水位上限\*{0,2}\s*[:：]\s*`?(ADR-\d{4})`?")
ADR_ID_RE = re.compile(r"\b(ADR-\d{4})\b")
BACKTICK_TOKEN_RE = re.compile(r"`([^`\n]+)`")
FLOW_SYMBOL_REF_RE = re.compile(r"^([A-Za-z0-9_./-]+\.(?:py|js))::([A-Za-z_$][\w$.]*)$")
FLOW_FILE_REF_RE = re.compile(r"^[^\s/`][^`\s]*/[^\s/`]+\.(?:py|js|html|md|sh|yaml|yml)$")
FLOW_METHOD_ROUTE_RE = re.compile(r"^([A-Z][A-Z0-9_-]{1,15})\s+(/[A-Za-z0-9_./{}-]*)$")
FLOW_BARE_ROUTE_RE = re.compile(r"^((?:/api|/ws|/assistant|/actions)/[A-Za-z0-9_./{}-]+)$")

HTTP_VERBS = {"get", "post", "put", "delete", "patch", "websocket", "head", "options"}
CREATE_TABLE_RE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
SQL_REF_RE = re.compile(r"\b(?:FROM|INTO|UPDATE|JOIN|DELETE\s+FROM)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
JS_EXPORT_RE = re.compile(r"(?:window|root|globalThis)\.([A-Za-z_$][\w$]*)\s*=", re.MULTILINE)
JS_FUNC_RE = re.compile(r"^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)", re.MULTILINE)
API_PATH_RE = re.compile(
    r"""["'`](/api/[a-zA-Z0-9_./{}-]+|/ws/[a-zA-Z0-9_./{}-]+|/actions/[a-zA-Z0-9_./{}-]+|/assistant/[a-zA-Z0-9_./{}-]+|/events)["'`]"""
)
STATIC_JS_RE = re.compile(r"/static/([a-zA-Z0-9_.-]+\.js)")
JS_FILENAME_RE = re.compile(r"""["'`]([a-zA-Z0-9_.-]+\.js)["'`]""")
PY_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+(ibkr_engine(?:\.[a-zA-Z0-9_]+)*)", re.MULTILINE)
PY_FROM_IMPORT_RE = re.compile(
    r"^\s*from\s+(ibkr_engine(?:\.[a-zA-Z0-9_]+)*)\s+import\s+(?:\(([\s\S]*?)\)|([^\n#]+))",
    re.MULTILINE,
)


@dataclass
class SymbolInfo:
    kind: str  # class | func | method | js_export | js_func
    name: str
    file: str
    start: int
    end: int
    sig: str = ""
    doc: str = ""


@dataclass
class RouteInfo:
    method: str
    path: str
    handler: str
    file: str
    start: int
    end: int


@dataclass
class TableInfo:
    name: str
    file: str
    line: int
    readers_writers: list[str] = field(default_factory=list)


@dataclass
class ModuleInfo:
    rel_path: str
    module_name: str
    kind: str  # py | js
    lines: int
    summary: str
    imports: set[str] = field(default_factory=set)
    exports: list[str] = field(default_factory=list)
    api_refs: set[str] = field(default_factory=set)
    symbols: list[SymbolInfo] = field(default_factory=list)


@dataclass
class RepoIndex:
    root: Path
    modules: dict[str, ModuleInfo] = field(default_factory=dict)
    routes: list[RouteInfo] = field(default_factory=list)
    tables: dict[str, TableInfo] = field(default_factory=dict)
    template_scripts: dict[str, list[str]] = field(default_factory=dict)
    test_imports: dict[str, set[str]] = field(default_factory=dict)
    test_js_refs: dict[str, set[str]] = field(default_factory=dict)
    test_api_refs: dict[str, set[str]] = field(default_factory=dict)
    adrs: list[tuple[str, str, str]] = field(default_factory=list)


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _first_sentence(text: str, max_len: int = 72) -> str:
    if not text:
        return ""
    for line in text.splitlines():
        s = line.strip().lstrip("/*# ").rstrip("*/ ").strip()
        if s:
            return s if len(s) <= max_len else s[: max_len - 1] + "…"
    return ""


def _py_module_name(rel_path: str) -> str:
    prefix = "restart/engine/src/"
    mod = rel_path[len(prefix) :] if rel_path.startswith(prefix) else rel_path
    if mod.endswith("/__init__.py"):
        mod = mod[: -len("/__init__.py")]
    elif mod.endswith(".py"):
        mod = mod[: -len(".py")]
    return mod.replace("/", ".")


def _format_args(args: ast.arguments) -> str:
    names = [a.arg for a in (*args.posonlyargs, *args.args) if a.arg not in {"self", "cls"}]
    kw = [a.arg for a in args.kwonlyargs]
    parts = names[:4]
    if len(names) > 4:
        parts.append("…")
    if kw:
        parts.append("*" + ",".join(kw[:3]) + ("…" if len(kw) > 3 else ""))
    return ", ".join(parts)


def _extract_route_decorator(
    dec: ast.expr,
    route_consts: dict[str, str] | None = None,
    module_aliases: dict[str, str] | None = None,
    module_consts: dict[str, dict[str, str]] | None = None,
) -> list[tuple[str, str]]:
    if not isinstance(dec, ast.Call):
        return []
    func = dec.func
    if not isinstance(func, ast.Attribute):
        return []
    verb = func.attr.lower()
    if not isinstance(func.value, ast.Name) or func.value.id not in {"app", "router"}:
        return []
    if not dec.args:
        return []
    arg0 = dec.args[0]
    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
        path = arg0.value
    elif isinstance(arg0, ast.Name) and route_consts and arg0.id in route_consts:
        path = route_consts[arg0.id]
    elif (
        isinstance(arg0, ast.Attribute)
        and isinstance(arg0.value, ast.Name)
        and module_aliases
        and module_consts
        and arg0.value.id in module_aliases
        and arg0.attr in module_consts.get(module_aliases[arg0.value.id], {})
    ):
        path = module_consts[module_aliases[arg0.value.id]][arg0.attr]
    else:
        return []
    if verb in HTTP_VERBS:
        return [(verb.upper(), path)]
    if verb == "api_route":
        methods: list[str] = []
        for kw in dec.keywords:
            if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
                for elt in kw.value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        methods.append(elt.value.upper())
        return [(m, path) for m in (methods or ["GET"])]
    return []


def _extract_top_level_path_consts(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            if node.value.value.startswith("/"):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        out[target.id] = node.value.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and node.value.value.startswith("/")
        ):
            out[node.target.id] = node.value.value
    return out


def _resolve_import_from_module(current_mod: str, is_pkg_init: bool, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    pkg_parts = current_mod.split(".") if is_pkg_init else current_mod.split(".")[:-1]
    drop = node.level - 1
    if drop > len(pkg_parts):
        return ""
    base = pkg_parts[: len(pkg_parts) - drop] if drop else pkg_parts
    if node.module:
        base = [*base, *node.module.split(".")]
    return ".".join(base)


def _parse_python_file(
    path: Path,
    root: Path,
    *,
    include_symbols: bool = True,
    include_api_refs: bool = True,
    module_consts: dict[str, dict[str, str]] | None = None,
    text: str | None = None,
    tree: ast.Module | None = None,
) -> tuple[ModuleInfo, list[RouteInfo], str]:
    rel = _rel(path, root)
    if text is None:
        text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    mod_name = _py_module_name(rel)
    routes: list[RouteInfo] = []
    symbols: list[SymbolInfo] = []
    imports: set[str] = set()
    summary = ""

    if tree is None:
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            return ModuleInfo(rel_path=rel, module_name=mod_name, kind="py", lines=len(lines), summary="(SyntaxError)"), [], text

    doc = ast.get_docstring(tree) or ""
    summary = _first_sentence(doc)

    # Resolve route path constants strictly via AST imports and local assignments (no cross-module overwrite).
    local_consts: dict[str, str] = {}
    module_aliases: dict[str, str] = {}
    is_pkg_init = rel.endswith("/__init__.py")
    if module_consts:
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                src_mod = _resolve_import_from_module(mod_name, is_pkg_init, node)
                src_map = module_consts.get(src_mod, {})
                for alias in node.names:
                    if alias.name == "*":
                        local_consts.update(src_map)
                    else:
                        local_name = alias.asname or alias.name
                        if alias.name in src_map:
                            local_consts[local_name] = src_map[alias.name]
                        elif f"{src_mod}.{alias.name}" in module_consts:
                            module_aliases[local_name] = f"{src_mod}.{alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in module_consts:
                        local_name = alias.asname or alias.name.split(".")[0]
                        if alias.asname or "." not in alias.name:
                            module_aliases[local_name] = alias.name
    local_consts.update(_extract_top_level_path_consts(tree))

    if include_symbols:
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                end = getattr(node, "end_lineno", node.lineno) or node.lineno
                cdoc = _first_sentence(ast.get_docstring(node) or "")
                symbols.append(SymbolInfo("class", node.name, rel, node.lineno, end, doc=cdoc))
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        iend = getattr(item, "end_lineno", item.lineno) or item.lineno
                        sig = f"({_format_args(item.args)})"
                        symbols.append(
                            SymbolInfo("method", f"{node.name}.{item.name}", rel, item.lineno, iend, sig=sig)
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end = getattr(node, "end_lineno", node.lineno) or node.lineno
                sig = f"({_format_args(node.args)})"
                fdoc = _first_sentence(ast.get_docstring(node) or "")
                symbols.append(SymbolInfo("func", node.name, rel, node.lineno, end, sig=sig, doc=fdoc))

    # Walk statement blocks only (skip expression AST nodes -> ~15x fewer visits)
    stack: list[ast.stmt] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("ibkr_engine"):
                    imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.startswith("ibkr_engine"):
                imports.add(node.module)
                for alias in node.names:
                    if alias.name != "*":
                        imports.add(f"{node.module}.{alias.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.decorator_list:
                end = getattr(node, "end_lineno", node.lineno) or node.lineno
                for dec in node.decorator_list:
                    for method, rpath in _extract_route_decorator(
                        dec,
                        local_consts,
                        module_aliases=module_aliases,
                        module_consts=module_consts,
                    ):
                        routes.append(RouteInfo(method, rpath, node.name, rel, node.lineno, end))
            stack.extend(node.body)
        elif isinstance(node, ast.ClassDef):
            stack.extend(node.body)
        elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            stack.extend(node.body)
            if node.orelse:
                stack.extend(node.orelse)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            stack.extend(node.body)
        elif isinstance(node, ast.Try):
            stack.extend(node.body)
            for handler in node.handlers:
                stack.extend(handler.body)
            if node.orelse:
                stack.extend(node.orelse)
            if node.finalbody:
                stack.extend(node.finalbody)

    api_refs = {m.group(1) for m in API_PATH_RE.finditer(text)} if include_api_refs else set()
    info = ModuleInfo(
        rel_path=rel,
        module_name=mod_name,
        kind="py",
        lines=len(lines),
        summary=summary,
        imports=imports,
        api_refs=api_refs,
        symbols=symbols,
    )
    return info, routes, text


_REGEX_PREV_CHARS = frozenset("(,=:[!&|?;{}")


def _skip_js_regex(text: str, start: int) -> int:
    """Skip a JS regex literal starting at `/` and return the index after its closing `/`."""
    n = len(text)
    i = start + 1
    in_class = False
    while i < n:
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "\n":
            return start + 1  # not a regex literal
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            return i + 1
        i += 1
    return start + 1


def _find_js_brace_end(text: str, open_pos: int, total_lines: int) -> int:
    """Track balanced JS braces starting at open_pos while skipping comments, strings, and regexes."""
    n = len(text)
    depth = 0
    i = open_pos
    in_str = ""
    in_line_cmt = False
    in_block_cmt = False
    prev_sig = "{"
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_cmt:
            if ch == "\n":
                in_line_cmt = False
            i += 1
            continue
        if in_block_cmt:
            if ch == "*" and nxt == "/":
                in_block_cmt = False
                i += 2
                continue
            i += 1
            continue
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = ""
                prev_sig = ")"
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_cmt = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_cmt = True
            i += 2
            continue
        if ch == "/" and prev_sig in _REGEX_PREV_CHARS:
            i = _skip_js_regex(text, i)
            prev_sig = ")"
            continue
        if ch in {"'", '"', "`"}:
            in_str = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth <= 0:
                return text.count("\n", 0, i) + 1
        if not ch.isspace():
            prev_sig = ch
        i += 1
    return total_lines


def _scan_js_top_functions(text: str, total_lines: int) -> list[tuple[str, str, int, int]]:
    """Single-pass O(N) JS brace scanner returning top/IIFE-level (name, args, start_line, end_line)."""
    func_matches = list(JS_FUNC_RE.finditer(text))
    if not func_matches:
        return []
    n = len(text)
    depth = 0
    i = 0
    in_str = ""
    in_line_cmt = False
    in_block_cmt = False
    prev_sig = ";"

    def _advance_to(target: int) -> None:
        nonlocal i, depth, in_str, in_line_cmt, in_block_cmt, prev_sig
        while i < target and i < n:
            ch = text[i]
            nxt = text[i + 1] if i + 1 < n else ""
            if in_line_cmt:
                if ch == "\n":
                    in_line_cmt = False
                i += 1
                continue
            if in_block_cmt:
                if ch == "*" and nxt == "/":
                    in_block_cmt = False
                    i += 2
                    continue
                i += 1
                continue
            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == in_str:
                    in_str = ""
                    prev_sig = ")"
                i += 1
                continue
            if ch == "/" and nxt == "/":
                in_line_cmt = True
                i += 2
                continue
            if ch == "/" and nxt == "*":
                in_block_cmt = True
                i += 2
                continue
            if ch == "/" and prev_sig in _REGEX_PREV_CHARS:
                i = _skip_js_regex(text, i)
                prev_sig = ")"
                continue
            if ch in {"'", '"', "`"}:
                in_str = ch
                i += 1
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            if not ch.isspace():
                prev_sig = ch
            i += 1

    results: list[tuple[str, str, int, int]] = []
    for m in func_matches:
        _advance_to(m.start())
        if depth > 1:
            continue
        name = m.group(1)
        args = " ".join(m.group(2).split())
        if len(args) > 40:
            args = args[:39] + "…"
        start = text.count("\n", 0, m.start()) + 1
        brace_pos = text.find("{", m.end())
        end = _find_js_brace_end(text, brace_pos, total_lines) if brace_pos != -1 else start
        results.append((name, args, start, max(start, end)))
    return results


def _parse_js_file(
    path: Path,
    root: Path,
    *,
    include_js_funcs: bool = True,
    include_api_refs: bool = True,
) -> ModuleInfo:
    rel = _rel(path, root)
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    summary = ""
    head = "\n".join(lines[:6])
    m_doc = re.search(r"/\*+([\s\S]*?)\*/", head)
    if m_doc:
        summary = _first_sentence(m_doc.group(1))
    else:
        for ln in lines[:4]:
            s = ln.strip()
            if s.startswith("//"):
                summary = _first_sentence(s.lstrip("/ "))
                break

    exports: list[str] = []
    symbols: list[SymbolInfo] = []
    seen_exports: set[str] = set()
    for m in JS_EXPORT_RE.finditer(text):
        name = m.group(1)
        if name.startswith("__") or name in seen_exports:
            continue
        seen_exports.add(name)
        ln = text.count("\n", 0, m.start()) + 1
        exports.append(name)
        symbols.append(SymbolInfo("js_export", f"window.{name}", rel, ln, ln))

    if include_js_funcs:
        for name, args, start, end in _scan_js_top_functions(text, len(lines)):
            symbols.append(SymbolInfo("js_func", name, rel, start, end, sig=f"({args})"))

    api_refs = {m.group(1) for m in API_PATH_RE.finditer(text)} if include_api_refs else set()
    return ModuleInfo(
        rel_path=rel,
        module_name=path.name,
        kind="js",
        lines=len(lines),
        summary=summary,
        exports=exports,
        api_refs=api_refs,
        symbols=symbols,
    )


def _scan_adrs(root: Path) -> list[tuple[str, str, str]]:
    adr_dir = root / "docs" / "adr"
    if not adr_dir.is_dir():
        return []
    out: list[tuple[str, str, str]] = []
    for p in sorted(adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md")):
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        title = ""
        status = ""
        in_frontmatter = bool(lines and lines[0].strip() == "---")
        for idx, ln in enumerate(lines[:40]):
            s = ln.strip()
            if in_frontmatter:
                if idx > 0 and s == "---":
                    in_frontmatter = False
                    continue
                m_yaml = re.match(r"^status\s*:\s*(.+)$", s, re.IGNORECASE)
                if m_yaml and not status:
                    status = m_yaml.group(1).strip().strip("\"'`")
                continue
            if not title and s.startswith("# "):
                title = s[2:].strip()
            if not status and re.match(r"^[-*]?\s*\*{0,2}(?:状态|Status)\*{0,2}\s*[:：]", s, re.IGNORECASE):
                m_st = re.search(r"`([^`]+)`", s)
                status = m_st.group(1).strip() if m_st else re.split(r"[:：]", s, 1)[1].strip()
        out.append((p.name, title or p.stem, status or "Accepted"))
    return out


def build_index(root: Path = REPO_ROOT, *, mode: str = "full") -> RepoIndex:
    idx = RepoIndex(root=root)
    is_sync = mode == "sync"
    src_root = root / "restart" / "engine" / "src" / "ibkr_engine"
    static_root = src_root / "web" / "static"
    tpl_root = src_root / "web" / "templates"
    tests_root = root / "restart" / "engine" / "tests"
    py_texts: list[tuple[Path, str, str]] = []

    # 1. Python source modules & routes (per-module AST route constants resolved strictly via imports)
    if src_root.is_dir():
        parsed_py_files: list[tuple[Path, str, ast.Module | None]] = []
        module_consts: dict[str, dict[str, str]] = {}
        for py_file in sorted(src_root.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = _rel(py_file, root)
            txt = py_file.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(txt, filename=rel)
            except SyntaxError:
                tree = None
            parsed_py_files.append((py_file, txt, tree))
            if tree is not None:
                consts = _extract_top_level_path_consts(tree)
                if consts:
                    module_consts[_py_module_name(rel)] = consts
        for py_file, txt, tree in parsed_py_files:
            mod, routes, _ = _parse_python_file(
                py_file,
                root,
                include_symbols=not is_sync,
                include_api_refs=not is_sync,
                module_consts=module_consts,
                text=txt,
                tree=tree,
            )
            idx.modules[mod.rel_path] = mod
            idx.routes.extend(routes)
            py_texts.append((py_file, mod.rel_path, txt))

    # 2. SQLite tables (definitions in db.py, references across src_root)
    db_path = src_root / "db.py"
    if db_path.is_file():
        db_rel = _rel(db_path, root)
        db_txt = next((txt for p, _, txt in py_texts if p == db_path), None)
        if db_txt is None:
            db_txt = db_path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(db_txt.splitlines(), 1):
            m = CREATE_TABLE_RE.search(line)
            if m:
                tname = m.group(1)
                if tname not in idx.tables:
                    idx.tables[tname] = TableInfo(name=tname, file=db_rel, line=lineno)
    if idx.tables and py_texts:
        table_names = set(idx.tables.keys())
        refs_by_table: dict[str, set[str]] = defaultdict(set)
        for py_file, rel, txt in py_texts:
            if py_file == db_path:
                continue
            for m in SQL_REF_RE.finditer(txt):
                cand = m.group(1)
                if cand in table_names:
                    refs_by_table[cand].add(rel)
        for tname, tinfo in idx.tables.items():
            tinfo.readers_writers = sorted(refs_by_table.get(tname, set()))

    # 3. Frontend static JS & HTML template loading
    if static_root.is_dir():
        for js_file in sorted(static_root.glob("*.js")):
            mod = _parse_js_file(
                js_file,
                root,
                include_js_funcs=not is_sync,
                include_api_refs=not is_sync,
            )
            idx.modules[mod.rel_path] = mod
    if not is_sync and tpl_root.is_dir():
        for tpl in sorted(tpl_root.glob("*.html")):
            txt = tpl.read_text(encoding="utf-8", errors="replace")
            scripts = [m.group(1) for m in STATIC_JS_RE.finditer(txt)]
            idx.template_scripts[_rel(tpl, root)] = scripts

    # 4. Tests reverse index (fast regex scan — expands `from ibkr_engine import submod`)
    if tests_root.is_dir():
        for tf in sorted(tests_root.glob("test_*.py")):
            trel = _rel(tf, root)
            if is_sync:
                idx.test_imports[trel] = set()
                continue
            txt = tf.read_text(encoding="utf-8", errors="replace")
            imps = {m.group(1) for m in PY_IMPORT_RE.finditer(txt)}
            for m in PY_FROM_IMPORT_RE.finditer(txt):
                base = m.group(1)
                raw_names = m.group(2) or m.group(3) or ""
                for part in raw_names.split(","):
                    token = part.strip().split(" as ", 1)[0].strip()
                    if token and token != "*" and re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", token):
                        imps.add(f"{base}.{token}")
            idx.test_imports[trel] = imps
            idx.test_js_refs[trel] = {m.group(1) for m in JS_FILENAME_RE.finditer(txt)}
            idx.test_api_refs[trel] = {m.group(1) for m in API_PATH_RE.finditer(txt)}

    idx.routes.sort(key=lambda r: (r.path, r.method, r.file, r.start))
    idx.adrs = _scan_adrs(root)
    return idx


def _api_ref_matches_route(ref: str, route_path: str) -> bool:
    if ref == route_path:
        return True
    if "{" in route_path:
        prefix = route_path.split("{", 1)[0]
        if len(prefix) > 6 and ref.startswith(prefix):
            return True
    return False


def _tests_for_file(idx: RepoIndex, rel_path: str, api_paths: set[str] | None = None) -> list[str]:
    mod = idx.modules.get(rel_path)
    matched: set[str] = set()
    if mod is not None:
        if mod.kind == "py":
            mname = mod.module_name
            for trel, imps in idx.test_imports.items():
                if any(imp == mname or imp.startswith(mname + ".") for imp in imps):
                    matched.add(trel)
        elif mod.kind == "js":
            js_name = Path(rel_path).name
            for trel, refs in idx.test_js_refs.items():
                if js_name in refs:
                    matched.add(trel)
    if api_paths:
        for trel, refs in idx.test_api_refs.items():
            if any(_api_ref_matches_route(ref, rp) or _api_ref_matches_route(rp, ref) for ref in refs for rp in api_paths):
                matched.add(trel)
    return sorted(matched)


def cmd_locate(idx: RepoIndex, query: str, limit: int = 15) -> str:
    q = query.strip()
    ql = q.lower()
    if not ql:
        return "ERROR: empty query"

    hits: list[tuple[int, str, str, str, str]] = []  # (score, kind, loc, label, file)

    # Routes
    for r in idx.routes:
        pl = r.path.lower()
        hl = r.handler.lower()
        score = 0
        if ql == pl:
            score = 120
        elif ql in pl:
            score = 95
        elif ql in hl:
            score = 80
        if score:
            hits.append((score, "ROUTE", f"{r.file}:{r.start}-{r.end}", f"{r.method} {r.path} -> {r.handler}", r.file))

    # SQLite tables
    for tname, tinfo in idx.tables.items():
        tl = tname.lower()
        score = 115 if ql == tl else (90 if ql in tl else 0)
        if score:
            rw = ", ".join(Path(x).name for x in tinfo.readers_writers[:4])
            extra = f" (refs: {rw})" if rw else ""
            hits.append((score, "TABLE", f"{tinfo.file}:{tinfo.line}", f"{tname}{extra}", tinfo.file))

    # Modules & symbols
    for rel, mod in idx.modules.items():
        fname = Path(rel).name.lower()
        ml = mod.module_name.lower()
        sl = mod.summary.lower()
        mscore = 0
        if ql == fname or ql == ml:
            mscore = 110
        elif ql in fname or ql in rel.lower():
            mscore = 85
        elif ql in sl:
            mscore = 65
        if mscore:
            desc = f"{mod.summary} ({mod.lines}L)" if mod.summary else f"({mod.lines}L)"
            hits.append((mscore, "FILE", f"{rel}:1-{mod.lines}", desc, rel))

        for sym in mod.symbols:
            nl = sym.name.lower()
            sscore = 0
            if ql == nl or ql == nl.split(".")[-1]:
                sscore = 105 if sym.kind in {"class", "js_export", "func"} else 98
            elif ql in nl:
                sscore = 75 if sym.kind in {"class", "js_export", "func"} else 68
            elif sym.doc and ql in sym.doc.lower():
                sscore = 55
            if sscore:
                label = f"{sym.name}{sym.sig}" + (f" — {sym.doc}" if sym.doc else "")
                hits.append((sscore, sym.kind.upper(), f"{sym.file}:{sym.start}-{sym.end}", label, sym.file))

    hits.sort(key=lambda x: (-x[0], x[2], x[3]))
    top = hits[:limit]
    if not top:
        return f"No matches for '{q}'."

    lines = [f"# locate: {q} (showing {len(top)}/{len(hits)})"]
    matched_files: list[str] = []
    for _score, kind, loc, label, fpath in top:
        lines.append(f"- [{kind}] `{loc}` | {label}")
        if fpath not in matched_files:
            matched_files.append(fpath)

    # Attach concise related tests for top 3 matched files
    rel_tests: list[str] = []
    for fpath in matched_files[:3]:
        for t in _tests_for_file(idx, fpath):
            if t not in rel_tests:
                rel_tests.append(t)
    if rel_tests:
        lines.append(f"- [TESTS] {', '.join(f'`{t}`' for t in rel_tests[:5])}")
    return "\n".join(lines)


def _resolve_module(idx: RepoIndex, target: str) -> ModuleInfo | None:
    norm = target.strip().replace("\\", "/")
    if norm in idx.modules:
        return idx.modules[norm]
    # Suffix match (e.g. runtime.py or web/routes_orders.py)
    cands = [m for rel, m in idx.modules.items() if rel.endswith("/" + norm) or rel == norm]
    if len(cands) == 1:
        return cands[0]
    if cands:
        return sorted(cands, key=lambda m: len(m.rel_path))[0]
    return None


def cmd_outline(idx: RepoIndex, target: str) -> str:
    mod = _resolve_module(idx, target)
    if mod is None:
        return f"ERROR: file not indexed: {target}"

    out = [f"# outline: `{mod.rel_path}` ({mod.lines}L)"]
    if mod.summary:
        out.append(f"> {mod.summary}")

    file_routes = [r for r in idx.routes if r.file == mod.rel_path]
    if file_routes:
        out.append("## Routes")
        for r in file_routes:
            out.append(f"- `{r.method} {r.path}` -> `{r.handler}` (L{r.start}-{r.end})")

    if mod.exports:
        out.append("## Exports")
        out.append("- " + ", ".join(f"`window.{e}`" for e in mod.exports))

    if mod.symbols:
        out.append("## Symbols")
        for s in mod.symbols:
            if s.kind == "js_export":
                continue
            prefix = "  " if s.kind == "method" else ""
            doc = f" — {s.doc}" if s.doc else ""
            out.append(f"{prefix}- [{s.kind}] `{s.name}{s.sig}` (L{s.start}-{s.end}){doc}")

    return "\n".join(out)


def cmd_impact(idx: RepoIndex, target: str) -> str:
    mod = _resolve_module(idx, target)
    if mod is None:
        return f"ERROR: file not indexed: {target}"

    out = [f"# impact: `{mod.rel_path}` ({mod.lines}L)"]

    # Upstream Python importers
    if mod.kind == "py":
        importers = sorted(
            rel
            for rel, other in idx.modules.items()
            if other.kind == "py"
            and rel != mod.rel_path
            and any(imp == mod.module_name or imp.startswith(mod.module_name + ".") for imp in other.imports)
        )
        out.append(f"- Python callers ({len(importers)}): " + (", ".join(f"`{x}`" for x in importers[:12]) or "none"))

    # Frontend API / template links
    file_routes = {r.path for r in idx.routes if r.file == mod.rel_path}
    if mod.kind == "py" and file_routes:
        js_callers = sorted(
            rel
            for rel, other in idx.modules.items()
            if other.kind == "js"
            and any(_api_ref_matches_route(ref, rp) for ref in other.api_refs for rp in file_routes)
        )
        if js_callers:
            out.append(f"- Frontend callers ({len(js_callers)}): " + ", ".join(f"`{x}`" for x in js_callers[:20]))
    elif mod.kind == "js":
        js_name = Path(mod.rel_path).name
        tpls = sorted(tpl for tpl, scripts in idx.template_scripts.items() if js_name in scripts)
        out.append(f"- HTML templates ({len(tpls)}): " + (", ".join(f"`{x}`" for x in tpls) or "none"))
        if mod.exports:
            js_users = sorted(
                rel
                for rel, other in idx.modules.items()
                if other.kind == "js"
                and rel != mod.rel_path
                and any(
                    re.search(rf"\b{re.escape(exp)}\b", (idx.root / rel).read_text(encoding="utf-8", errors="replace"))
                    for exp in mod.exports
                )
            )
            if js_users:
                out.append(f"- JS consumers ({len(js_users)}): " + ", ".join(f"`{x}`" for x in js_users[:12]))

    tests = _tests_for_file(idx, mod.rel_path, api_paths=file_routes or mod.api_refs)
    out.append(f"- Related tests ({len(tests)}): " + (", ".join(f"`{x}`" for x in tests[:8]) or "none"))
    if tests:
        sample = " ".join(tests[:6])
        out.append(f"- Fast pytest: `PYTHONPATH=\"$PWD/restart/engine/src\" ~/code/ibkrAI/restart/engine/.venv/bin/pytest {sample} -q --tb=short`")
    return "\n".join(out)


def _group_py_module(rel_path: str) -> str:
    sub = rel_path.replace("restart/engine/src/ibkr_engine/", "")
    if sub.startswith("web/"):
        return "Web 路由与页面 (`web/`)"
    if sub.startswith("ib/"):
        return "IB 接口与行情池 (`ib/`)"
    if sub.startswith("trading/") or any(k in sub for k in ("order_", "option", "range", "position_protection")):
        return "下单安全、票据与期权"
    if any(k in sub for k in ("ai_", "gemini", "codex", "local_llm", "local_stt", "mcp_", "voice")):
        return "AI 副驾、MCP 与语音"
    if sub.startswith("chat/") or sub.startswith("decision/") or sub.startswith("signal/") or sub.startswith("news/"):
        return "分析、信号、新闻与对话子包"
    return "引擎核心、状态机、选股与账本"


def render_auto_code_map(idx: RepoIndex) -> str:
    py_mods = [m for m in idx.modules.values() if m.kind == "py" and not m.rel_path.endswith("__init__.py")]
    js_mods = [m for m in idx.modules.values() if m.kind == "js"]
    py_total_lines = sum(m.lines for m in idx.modules.values() if m.kind == "py")
    js_total_lines = sum(m.lines for m in js_mods)

    lines: list[str] = [
        AUTO_START,
        f"<!-- 由 scripts/code_index.py sync --write 自动生成；请勿手改此区块 -->",
        "",
        f"## 2. 全仓统计快照（自动同步）",
        "",
        f"- 后端 Python：`{len(py_mods)}` 个业务模块（共 `{py_total_lines}` 行） · 前端静态 JS：`{len(js_mods)}` 个文件（共 `{js_total_lines}` 行）",
        f"- HTTP/WS 路由：`{len(idx.routes)}` 条 · SQLite 表：`{len(idx.tables)}` 张 · 自动化测试：`{len(idx.test_imports)}` 个文件 · 架构 ADR：`{len(idx.adrs)}` 篇",
        "",
        "## 3. 后端模块索引（按分层自动生成）",
    ]

    groups: dict[str, list[ModuleInfo]] = defaultdict(list)
    for m in sorted(py_mods, key=lambda x: x.rel_path):
        groups[_group_py_module(m.rel_path)].append(m)

    group_order = [
        "引擎核心、状态机、选股与账本",
        "下单安全、票据与期权",
        "IB 接口与行情池 (`ib/`)",
        "Web 路由与页面 (`web/`)",
        "AI 副驾、MCP 与语音",
        "分析、信号、新闻与对话子包",
    ]
    for gname in group_order:
        items = groups.get(gname, [])
        if not items:
            continue
        lines.append(f"\n### {gname}")
        for m in items:
            desc = f" — {m.summary}" if m.summary else ""
            lines.append(f"- `{m.rel_path}` ({m.lines}L){desc}")

    lines.extend(["", "## 4. 前端静态 JS 模块索引（`restart/engine/src/ibkr_engine/web/static/`）", ""])
    for m in sorted(js_mods, key=lambda x: x.rel_path):
        ex = f" [`{', '.join(m.exports[:3])}`]" if m.exports else ""
        desc = f" — {m.summary}" if m.summary else ""
        lines.append(f"- `{m.rel_path}` ({m.lines}L){ex}{desc}")

    # Route prefix -> files map
    lines.extend(["", "## 5. HTTP / WebSocket 路由归属速查", ""])
    by_file: dict[str, list[RouteInfo]] = defaultdict(list)
    for r in idx.routes:
        by_file[r.file].append(r)
    for fpath in sorted(by_file.keys()):
        rlist = by_file[fpath]
        prefixes = sorted({"/".join(r.path.split("/")[:3]) for r in rlist})
        lines.append(f"- `{fpath}` (`{len(rlist)}` 条)：{', '.join(f'`{p}`' for p in prefixes[:8])}")

    # SQLite tables
    lines.extend(["", "## 6. SQLite 表定义与引用归属（`db.py`）", ""])
    for tname in sorted(idx.tables.keys()):
        t = idx.tables[tname]
        refs = ", ".join(f"`{Path(x).name}`" for x in t.readers_writers[:6]) or "仅 `db.py`"
        lines.append(f"- `{tname}` (`db.py:{t.line}`) → {refs}")

    # ADRs
    lines.extend(["", "## 7. 已登记 ADR 索引（`docs/adr/`）", ""])
    for fname, title, status in idx.adrs:
        lines.append(f"- `docs/adr/{fname}` [{status}] — {title}")

    lines.append("")
    lines.append(AUTO_END)
    return "\n".join(lines)


def _merge_code_map(existing: str, generated_block: str) -> str:
    if AUTO_START in existing and AUTO_END in existing:
        before = existing.split(AUTO_START, 1)[0].rstrip()
        after = existing.split(AUTO_END, 1)[1].lstrip("\n")
        merged = before + "\n\n" + generated_block + "\n"
        if after:
            merged += "\n" + after
        return merged
    return existing.rstrip() + "\n\n" + generated_block + "\n"


def cmd_sync(idx: RepoIndex, *, write: bool = False, check: bool = False) -> int:
    map_path = idx.root / ".agents" / "CODE_MAP.md"
    existing = map_path.read_text(encoding="utf-8") if map_path.is_file() else ""
    generated = render_auto_code_map(idx)
    expected = _merge_code_map(existing, generated)

    if write:
        map_path.parent.mkdir(parents=True, exist_ok=True)
        map_path.write_text(expected, encoding="utf-8")
        print(f"Updated { _rel(map_path, idx.root) } ({len(expected.splitlines())} lines).")
        return 0

    if check:
        if existing == expected:
            print("CODE_MAP.md is in sync.")
            return 0
        print(
            "CODE_MAP.md is out of sync with repository source.\n"
            "Run: python3 scripts/code_index.py sync --write",
            file=sys.stderr,
        )
        return 1

    print(generated)
    return 0


def _max_adr_info(idx: RepoIndex) -> tuple[str | None, set[str]]:
    nums: list[int] = []
    valid: set[str] = set()
    for fname, _title, _status in idx.adrs:
        m = re.match(r"^(\d{4})-", fname)
        if m:
            n = int(m.group(1))
            nums.append(n)
            valid.add(f"ADR-{n:04d}")
    if not nums:
        return None, valid
    return f"ADR-{max(nums):04d}", valid


def check_flows(
    idx: RepoIndex,
    *,
    flow_map_path: Path | None = None,
    arch_doc_path: Path | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """静态校验 docs/FLOW_MAP.md 的路径/符号/路由存在性、行数红线，以及双文档 ADR 水位上限。"""
    f_path = (flow_map_path or (idx.root / "docs" / "FLOW_MAP.md")).resolve()
    a_path = (arch_doc_path or (idx.root / "docs" / "现行架构.md")).resolve()
    errors: list[str] = []
    max_adr, valid_adrs = _max_adr_info(idx)
    stats: dict[str, Any] = {"lines": 0, "max_adr": max_adr or "", "symbols": 0, "files": 0, "routes": 0}

    # 1. ADR 水位上限（fail-closed：无可用编号 ADR 时明确报错；双文档均须声明且等于 docs/adr/ 最大编号）
    if max_adr is None:
        errors.append("docs/adr/: 未找到任何编号 ADR（NNNN-*.md），无法校验 ADR 水位上限")

    def _check_adr_watermark(doc_path: Path, label: str) -> str | None:
        if not doc_path.is_file():
            errors.append(f"{label}: 文件不存在 ({doc_path})")
            return None
        text = doc_path.read_text(encoding="utf-8")
        head = "\n".join(text.splitlines()[:15])
        m = ADR_WATERMARK_RE.search(head)
        if not m:
            errors.append(f"{label}: 头部前 15 行缺少 `ADR 水位上限：ADR-NNNN` 声明")
        elif max_adr is not None and m.group(1) != max_adr:
            errors.append(f"{label}: ADR 水位上限为 {m.group(1)}，但 docs/adr/ 最大编号为 {max_adr}")
        return text

    flow_text = _check_adr_watermark(f_path, "docs/FLOW_MAP.md")
    _check_adr_watermark(a_path, "docs/现行架构.md")
    if flow_text is None:
        return errors, stats

    # 2. FLOW_MAP.md 行数红线（<= 200 行）
    flow_lines = flow_text.splitlines()
    stats["lines"] = len(flow_lines)
    if len(flow_lines) > FLOW_MAP_MAX_LINES:
        errors.append(f"docs/FLOW_MAP.md: 总行数 {len(flow_lines)} 超过上限 {FLOW_MAP_MAX_LINES}")

    # 3. 校验正文引用的 ADR 编号均在 docs/adr/ 中真实存在
    for lineno, line in enumerate(flow_lines, 1):
        for m in ADR_ID_RE.finditer(line):
            adr_id = m.group(1)
            if adr_id not in valid_adrs:
                errors.append(f"docs/FLOW_MAP.md:{lineno}: 引用了不存在的 ADR 编号 `{adr_id}`")

    # 4. 校验反引号内的 `路径::符号名`、独立文件路径与 HTTP/WS 路由
    route_pairs = {(r.method.upper(), r.path) for r in idx.routes}
    route_paths = {r.path for r in idx.routes}
    mod_symbols: dict[str, set[str]] = {
        rel: {s.name for s in mod.symbols} for rel, mod in idx.modules.items()
    }
    seen_symbols: set[str] = set()
    seen_files: set[str] = set()
    seen_routes: set[str] = set()

    for lineno, line in enumerate(flow_lines, 1):
        for m_tok in BACKTICK_TOKEN_RE.finditer(line):
            tok = m_tok.group(1).strip()
            if not tok:
                continue

            m_sym = FLOW_SYMBOL_REF_RE.match(tok)
            if m_sym:
                rel_path, sym_name = m_sym.group(1), m_sym.group(2)
                seen_symbols.add(tok)
                if not (idx.root / rel_path).is_file():
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 引用文件不存在 `{rel_path}`")
                elif rel_path not in mod_symbols:
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 文件未进入代码索引 `{rel_path}`")
                elif sym_name not in mod_symbols[rel_path]:
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 符号不存在 `{rel_path}::{sym_name}`")
                continue

            m_mroute = FLOW_METHOD_ROUTE_RE.match(tok)
            if m_mroute:
                method, rpath = m_mroute.group(1).upper(), m_mroute.group(2)
                seen_routes.add(f"{method} {rpath}")
                if method.lower() not in HTTP_VERBS:
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 非法 HTTP/WS 方法 `{method}`（`{method} {rpath}`）")
                elif (method, rpath) not in route_pairs:
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 路由不存在 `{method} {rpath}`")
                continue

            m_broute = FLOW_BARE_ROUTE_RE.match(tok)
            if m_broute:
                rpath = m_broute.group(1)
                seen_routes.add(rpath)
                if rpath not in route_paths:
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 路由不存在 `{rpath}`")
                continue

            if FLOW_FILE_REF_RE.match(tok):
                seen_files.add(tok)
                if not (idx.root / tok).is_file():
                    errors.append(f"docs/FLOW_MAP.md:{lineno}: 引用文件不存在 `{tok}`")

    stats["symbols"] = len(seen_symbols)
    stats["files"] = len(seen_files)
    stats["routes"] = len(seen_routes)
    if len(seen_symbols) < FLOW_MIN_SYMBOL_REFS:
        errors.append(
            f"docs/FLOW_MAP.md: `路径::符号` 引用仅 {len(seen_symbols)} 条，低于防空壳下限 {FLOW_MIN_SYMBOL_REFS}"
        )
    if len(seen_routes) < FLOW_MIN_ROUTE_REFS:
        errors.append(
            f"docs/FLOW_MAP.md: 路由引用仅 {len(seen_routes)} 条，低于防空壳下限 {FLOW_MIN_ROUTE_REFS}"
        )
    return errors, stats


def cmd_check_flows(
    idx: RepoIndex,
    *,
    flow_map_path: Path | None = None,
    arch_doc_path: Path | None = None,
) -> int:
    errors, stats = check_flows(idx, flow_map_path=flow_map_path, arch_doc_path=arch_doc_path)
    if errors:
        for err in errors:
            print(f"FLOW_CHECK_ERROR: {err}", file=sys.stderr)
        return 1
    print(
        f"FLOW_MAP check passed ({stats['lines']}L, {stats['max_adr']}, "
        f"{stats['symbols']} symbols, {stats['files']} files, {stats['routes']} routes)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ibkrAI fast zero-dependency code locator & index sync tool.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Repository root path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_loc = sub.add_parser("locate", help="Locate routes, tables, symbols, or modules")
    p_loc.add_argument("query", help="Search keyword, route path, symbol, or table name")
    p_loc.add_argument("--limit", type=int, default=15, help="Max results (default: 15)")

    p_out = sub.add_parser("outline", help="Print compact line-range outline for a Python/JS file")
    p_out.add_argument("path", help="Relative path or filename")

    p_imp = sub.add_parser("impact", help="Show callers, templates, and minimal pytest subset")
    p_imp.add_argument("path", help="Relative path or filename")

    p_sync = sub.add_parser("sync", help="Generate or check auto-synced section of .agents/CODE_MAP.md")
    g = p_sync.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="Write synced block into .agents/CODE_MAP.md")
    g.add_argument("--check", action="store_true", help="Exit non-zero if .agents/CODE_MAP.md is out of sync")

    p_flows = sub.add_parser("check-flows", help="Validate docs/FLOW_MAP.md symbols/routes and ADR watermarks")
    p_flows.add_argument("--flow-map", type=Path, default=None, help="Override FLOW_MAP.md path")
    p_flows.add_argument("--arch-doc", type=Path, default=None, help="Override 现行架构.md path")

    args = parser.parse_args(argv)
    root = args.root.resolve()

    if args.cmd == "outline":
        cand = (root / args.path).resolve()
        if not cand.is_relative_to(root):
            print(f"ERROR: path outside repository root: {args.path}", file=sys.stderr)
            return 1
        if cand.is_file() and cand.suffix in {".py", ".js"}:
            idx = RepoIndex(root=root)
            if cand.suffix == ".py":
                mod, routes, _ = _parse_python_file(cand, root)
                idx.modules[mod.rel_path] = mod
                idx.routes.extend(routes)
            else:
                mod = _parse_js_file(cand, root)
                idx.modules[mod.rel_path] = mod
            print(cmd_outline(idx, mod.rel_path))
            return 0

    idx = build_index(root, mode="sync" if args.cmd == "sync" else "full")

    if args.cmd == "locate":
        print(cmd_locate(idx, args.query, limit=max(1, min(args.limit, 40))))
        return 0
    if args.cmd == "outline":
        print(cmd_outline(idx, args.path))
        return 0
    if args.cmd == "impact":
        print(cmd_impact(idx, args.path))
        return 0
    if args.cmd == "sync":
        return cmd_sync(idx, write=args.write, check=args.check)
    if args.cmd == "check-flows":
        return cmd_check_flows(idx, flow_map_path=args.flow_map, arch_doc_path=args.arch_doc)
    return 0


if __name__ == "__main__":
    gc.disable()  # 跑一次就退，解析几百个文件时不停回收要多花三分之一时间
    raise SystemExit(main())
