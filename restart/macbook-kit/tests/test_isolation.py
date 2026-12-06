"""改动 6 的硬性要求：真实持仓只读通道和下单代码互不引用（静态检查，AST）。

- 下单侧：fengge.orders / guard / ibkr_client / paper_only，以及它们递归 import 到的所有 fengge 模块，
  都不能 import fengge.portfolio_view、fengge_holdings，源码里也不能出现持仓快照文件名。
- 持仓侧：fengge_holdings 包和 scripts/run_holdings.py 不能 import fengge（任何模块）或 ib_async。
- 简报侧读快照的 fengge.portfolio_view 不能 import fengge_holdings，也不能 import 下单模块。
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ORDER_SIDE = ["fengge.orders", "fengge.guard", "fengge.ibkr_client", "fengge.paper_only"]
HOLDINGS_MARKERS = ("snapshot.json", "manual_holdings", "fengge_holdings", "portfolio_view", "FlexWebService")


def module_file(mod: str) -> Path | None:
    parts = mod.split(".")
    p = SRC.joinpath(*parts)
    if p.with_suffix(".py").exists():
        return p.with_suffix(".py")
    if (p / "__init__.py").exists():
        return p / "__init__.py"
    return None


def imports_of(path: Path, pkg: str) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # 相对导入
                base = pkg.rsplit(".", node.level - 1)[0] if node.level > 1 else pkg
                name = f"{base}.{node.module}" if node.module else base
            else:
                name = node.module or ""
            out.add(name)
            for a in node.names:
                out.add(f"{name}.{a.name}")
        elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "__import__":
            out.add("<dynamic __import__>")
        elif isinstance(node, ast.Attribute) and node.attr == "import_module":
            out.add("<dynamic importlib>")
    return out


def closure(start: list[str]) -> dict[str, set[str]]:
    seen: dict[str, set[str]] = {}
    todo = list(start)
    while todo:
        mod = todo.pop()
        if mod in seen:
            continue
        f = module_file(mod)
        if f is None:
            continue
        pkg = mod if f.name == "__init__.py" else mod.rsplit(".", 1)[0]
        imps = imports_of(f, pkg)
        seen[mod] = imps
        for name in imps:
            if name.startswith("fengge"):
                # from fengge.x import y → 可能是模块 fengge.x.y 也可能是属性
                for cand in (name, name.rsplit(".", 1)[0]):
                    if module_file(cand) is not None:
                        todo.append(cand)
    return seen


def test_order_side_never_reaches_holdings():
    graph = closure(ORDER_SIDE)
    assert set(ORDER_SIDE) <= set(graph)
    for mod, imps in graph.items():
        bad = {i for i in imps if i.startswith(("fengge_holdings", "fengge.portfolio_view", "fengge.feed", "fengge.pipeline"))}
        assert not bad, f"{mod} 引用了持仓 / 简报模块：{bad}"
        assert "<dynamic __import__>" not in imps and "<dynamic importlib>" not in imps, mod
        text = module_file(mod).read_text(encoding="utf-8")
        for marker in HOLDINGS_MARKERS:
            assert marker not in text, f"{mod} 源码里出现了 {marker}"


def test_holdings_package_is_standalone():
    files = list((SRC / "fengge_holdings").glob("*.py")) + [ROOT / "scripts" / "run_holdings.py"]
    assert len(files) >= 5
    for f in files:
        imps = imports_of(f, "fengge_holdings")
        bad = {i for i in imps if i == "fengge" or i.startswith("fengge.") or i.startswith("ib_async") or i.startswith("ib_insync")}
        assert not bad, f"{f.name} 引用了下单 / IB 代码：{bad}"
        text = f.read_text(encoding="utf-8")
        for word in ("placeOrder", "place_limit", "LimitOrder", "pending_orders"):
            assert word not in text, f"{f.name} 出现了下单相关代码 {word}"


def test_portfolio_view_does_not_import_writer_or_orders():
    imps = imports_of(SRC / "fengge" / "portfolio_view.py", "fengge")
    assert not {i for i in imps if i.startswith("fengge")}, imps


def test_isolation_checker_catches_violation(tmp_path):
    """自测：人为造一个违规模块，检查器必须能抓到。"""
    fake_src = tmp_path / "src" / "fengge"
    fake_src.mkdir(parents=True)
    (fake_src / "__init__.py").write_text("")
    (fake_src / "orders.py").write_text("from fengge import helper\n")
    (fake_src / "helper.py").write_text("from fengge.portfolio_view import load_view\n")
    (fake_src / "portfolio_view.py").write_text("")
    global SRC
    old = SRC
    SRC = tmp_path / "src"
    try:
        graph = closure(["fengge.orders"])
        assert any(i.startswith("fengge.portfolio_view") for imps in graph.values() for i in imps)
    finally:
        SRC = old
