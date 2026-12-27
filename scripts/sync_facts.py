#!/usr/bin/env python3
"""说明文档里能从代码算出来的内容，直接从代码取。

- ``--write``：把文档里的版本号、页签、菜单、订单类型、默认值改成代码里现在的值，并重建手册网页。
- ``--check``：只比对，不一致就报出是哪份文档、哪一句、代码里是什么（CI 用，见 test_docs_facts.py）。

加规则：在 rules() 里写「文件、带一个 (?P<v>…) 的正则、代码里的值」。正则一处都匹配不到也算错，
免得句子被改写后检查悄悄失效。另外检查功能、菜单、向导步骤有没有写进操作手册（must_mention）。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

MANUAL = "docs/合天操作手册.md"
WBS = "docs/合天功能规格_WBS.md"
ENGINE_README = "restart/engine/README.md"
WEB = "restart/engine/src/ibkr_engine/web/"
HELP = WEB + "templates/dashboard.html"
CN = "零一二三四五六七八九十"


def _one(text: str, pattern: str, what: str) -> str:
    m = re.search(pattern, text, re.S)
    if not m:
        raise ValueError(f"代码里找不到「{what}」，sync_facts.py 的取值方式要更新")
    return m.group(1)


def facts(root: Path) -> dict:
    """全部从源码文本里取，不启动引擎、不连任何服务。"""
    read = lambda rel: (root / rel).read_text(encoding="utf-8")
    ledger, stock, books = (read(WEB + "static/" + n) for n in ("ledger.js", "desk-stock-view.js", "desk-books.js"))
    wizard, html = read(WEB + "static/setup-wizard.js"), read(HELP)
    ticket, const = read("restart/engine/src/ibkr_engine/order_ticket.py"), read("restart/engine/src/ibkr_engine/constants.py")
    features = read("restart/engine/src/ibkr_engine/features.py")
    vendor = sorted((root / "restart/engine/vendor").glob("ibapi-*"))
    if len(vendor) != 1:
        raise ValueError("restart/engine/vendor 里应该只有一个 ibapi 版本")
    type_order = re.findall(r'\("([A-Z ]+)", "[^"]+", "[A-Z ]+", True\)', _one(ticket, r"TYPE_ROWS = \((.*?)\n\)", "订单类型"))
    opt = set(re.findall(r'"([A-Z ]+)"', _one(ticket, r"ENABLED_OPT_TYPES = frozenset\(\{(.*?)\}", "期权订单类型")))
    tabs = re.findall(r'\{ id: "(\w+)", label: "([^"]+)"', _one(ledger, r'attr: "data-lg-tab".*?items: \[(.*?)\]', "报告页签"))
    labels = re.compile(r">([^<>{}]+)</a>|'([^']+)' if feature_on[^}]*? else '([^']+)' \}\}</a>")
    fly = _one(html, r'id="fly-reports" hidden>(.*?)</div>', "设置菜单")
    nav = _one(html, r'id="sidenav".*?(<button.*?)<div class="nv-fly"', "左栏")
    return {
        "version": read("VERSION").strip(),
        "adr": max(p.name[:4] for p in (root / "docs/adr").glob("[0-9][0-9][0-9][0-9]-*.md")),
        "ibapi": vendor[0].name.removeprefix("ibapi-"),
        "tabs": [t[1] for t in tabs],
        "tab_ids": tabs,
        "stock_tabs": re.findall(r'"([^"]+)"', _one(stock, r"STOCK_PANE_TABS = \[(.*?)\]", "个股页签")),
        "presets": re.findall(r'\{ id: "\w+", label: "([^"]+)", columns', _one(books, r'(\{ id: "standard".*?)switches:', "持仓预设")),
        "types": type_order,
        "opt_types": [t for t in type_order if t in opt],
        "per_min": str(int(float(_one(const, r"DEFAULT_PACING_PER_MIN = ([\d.]+)", "分钟预算")))),
        "reconcile": str(int(float(_one(const, r"DEFAULT_RECONCILE_SEC = ([\d.]+)", "对账间隔")))),
        "features": re.findall(r'^    \("\w+", "([^"]+)", "', _one(features, r"FEATURES = \((.*?)\n\)", "可选功能"), re.M),
        "nav": [x for x in re.findall(r'class="nvl">([^<{]+)</span>|\{\{ \'([^\']+)\' if feature_on', nav) for x in x if x and x != "关注"],
        "menu": [x for m in labels.findall(fly) for x in m if x],
        "wizard": [re.sub(r"（.*?）", "", s) for s in re.findall(r'\["\w+", "([^"]+)"\]', _one(wizard, r"var STEPS = \[(.*?)\];", "向导步骤"))],
    }


def rules(f: dict) -> list[tuple[str, str, str]]:
    ver, adr, n = f["version"], f["adr"], len(f["tabs"])
    out = [
        ("README.md", r"当前版本 `v(?P<v>[\d.]+)`", ver),
        ("docs/仓库说明.md", r"当前版本 `v(?P<v>[\d.]+)`", ver),
        ("docs/仓库说明.md", r"`ADR-0001`–`ADR-(?P<v>\d+)`", adr),
        ("docs/现行架构.md", r"基线版本 `v(?P<v>[\d.]+)`", ver),
        ("docs/现行架构.md", r"覆盖 `ADR-0001`–`ADR-(?P<v>\d+)`", adr),
        ("docs/现行架构.md", r"ADR 水位上限：`ADR-(?P<v>\d+)`", adr),
        ("docs/FLOW_MAP.md", r"\*\*基线版本\*\*：`v(?P<v>[\d.]+)`", ver),
        ("docs/FLOW_MAP.md", r"\*\*ADR 水位上限\*\*：`ADR-(?P<v>\d+)`", adr),
        (WBS, r"\*\*基线版本\*\*：`v(?P<v>[\d.]+)`", ver),
        (WBS, r"\*\*基线版本\*\*：`v[\d.]+`（`ADR-0001`–`ADR-(?P<v>\d+)`", adr),
        (WBS, r"统一承载 `(?P<v>[^`]+)` \d+ 个页签", " / ".join(f["tabs"])),
        (WBS, r"统一承载 `[^`]+` (?P<v>\d+) 个页签", str(n)),
        (WBS, r"(?<!\d)(?P<v>\d+) 页签(?:收益|切换|工作台)", str(n)),
        (MANUAL, r"AI 横切入口 · `v(?P<v>[\d.]+)`", ver),
        (MANUAL, r"AI 横切入口 · `v[\d.]+` · `ADR-0001`–`(?P<v>\d+)`", adr),
        (MANUAL, r"官方 `ibapi (?P<v>[\d.]+)`", f["ibapi"]),
        (MANUAL, r"`#returns`（\d+ 页签：(?P<v>[^）]+)）", "/".join(f"`{t}`" for t in f["tabs"])),
        (MANUAL, r"(?:`#returns`（|收益账本 )(?P<v>\d+) 页签", str(n)),
        (MANUAL, r"收益账本（\*\*(?P<v>\d+) 个页签\*\*", str(n)),
        (MANUAL, r"\*\*\d+ 个页签\*\*：(?P<v>.+?)，原 `#trades`", " / ".join(f"`{t}` `?tab={i}`" for i, t in f["tab_ids"])),
        (MANUAL, r"\*\*(?P<v>\d+) 套预设\*\*", str(len(f["presets"]))),
        (MANUAL, r"\*\*\d+ 套预设\*\*（(?P<v>[^）]+)）", " / ".join(f"`{p}`" for p in f["presets"])),
        (MANUAL, r"正股开放全部 (?P<v>\d+) 种", str(len(f["types"]))),
        (MANUAL, r"正股开放全部 \d+ 种（`(?P<v>[^`]+)`）", " / ".join(f["types"])),
        (MANUAL, r"单腿期权安全开放 (?P<v>\d+) 种", str(len(f["opt_types"]))),
        (MANUAL, r"单腿期权安全开放 \d+ 种（`(?P<v>[^`]+)`", " / ".join(f["opt_types"])),
        (MANUAL, r"每分钟 `(?P<v>\d+) 条`", f["per_min"]),
        (ENGINE_README, r"现行权威规程提示（`v(?P<v>[\d.]+)`）", ver),
        (ENGINE_README, r"vendor/ibapi-(?P<v>[\d.]+\d)", f["ibapi"]),
        (ENGINE_README, r"对账默认 (?P<v>\d+) 秒", f["reconcile"]),
        (ENGINE_README, r"条/秒 \+ (?P<v>\d+) 条/分钟", f["per_min"]),
        (HELP, r"（#returns）有(?P<v>.)个页签", CN[n]),
        (HELP, r"（#returns）有.个页签：(?P<v>[^；]+)；", "、".join(f["tabs"])),
        (HELP, r"个股详情页（#stock/代码）有(?P<v>.)个页签", CN[len(f["stock_tabs"])]),
        (HELP, r"并提供 (?P<v>\d+) 套预设", str(len(f["presets"]))),
        (HELP, r"并提供 \d+ 套预设（(?P<v>[^）]+)）", " / ".join(f["presets"])),
    ]
    return out


def must_mention(f: dict) -> list[tuple[str, str, list[str]]]:
    """新加了功能、菜单或向导步骤，操作手册或使用说明里必须写到。"""
    return [
        ("可选功能", MANUAL, f["features"]),
        ("左栏", MANUAL, f["nav"]),
        ("设置菜单", MANUAL, f["menu"]),
        ("个股页签", HELP, f["stock_tabs"]),
        ("订单类型", HELP, f["types"]),
        ("向导步骤", "docs/hetian-install.html", [s for s in f["wizard"] if s not in {"开始", "完成", "人员与分账", "AI 密钥"}]),
    ]


def run(root: Path, write: bool) -> list[str]:
    f, texts, problems = facts(root), {}, []
    load = lambda rel: texts.setdefault(rel, (root / rel).read_text(encoding="utf-8"))
    before = {}
    for rel, pattern, want in rules(f):
        text = load(rel)
        before.setdefault(rel, text)
        found = list(re.finditer(pattern, text))
        if not found:
            problems.append(f"{rel}：找不到规则 {pattern!r} 对应的句子。句子改写了就同步改 scripts/sync_facts.py")
            continue
        for m in reversed(found):
            if m.group("v") != want:
                if write:
                    text = text[: m.start("v")] + want + text[m.end("v") :]
                else:
                    problems.append(f"{rel}:{text.count(chr(10), 0, m.start()) + 1}：写的是「{m.group('v')}」，代码里是「{want}」")
        texts[rel] = text
    for what, rel, names in must_mention(f):
        body = load(rel)
        if rel == HELP:
            body = body[body.index('id="page-help"') :]
        problems += [f"{rel}：没有写到{what}「{n}」" for n in names if n not in body]
    if write:
        for rel, old in before.items():
            if texts[rel] != old:
                (root / rel).write_text(texts[rel], encoding="utf-8")
                print(f"已更新 {rel}")
        subprocess.run([sys.executable, str(root / "scripts/build_docs_html.py"), "--root", str(root)], check=True)
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="让说明文档和代码保持一致。")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="按代码更新文档")
    mode.add_argument("--check", action="store_true", help="只检查")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    problems = run(root, args.write)
    for p in problems:
        print("✗ " + p, file=sys.stderr)
    if problems:
        print("能自动改的运行：python3 scripts/sync_facts.py --write；「没有写到」的要人写。", file=sys.stderr)
        return 1
    print("[OK] 说明文档和代码一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
