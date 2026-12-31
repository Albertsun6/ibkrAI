#!/usr/bin/env python3
"""查页面有没有绕开 window.DeskUI：新页面文件手写控件必须为 0，老文件只减不增。

用法：
  python3 scripts/check_desk_ui_usage.py --check   # 比对基线，超了就列出并以 1 退出
  python3 scripts/check_desk_ui_usage.py --write   # 收紧基线；拆分或改名老文件后也用它。总数变多会拒绝

不算：组件库自己、左栏导航按钮、#help 说明页。
查不到：用脚本一个属性一个属性拼出来的控件，所以交付前仍要在浏览器里看一遍。
规范见 docs/架构与前端统一设计准则.md 第七、八节。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WEB = "restart/engine/src/ibkr_engine/web"
BASELINE = "scripts/desk_ui_usage_baseline.json"
KIT = {f"{WEB}/static/desk-ui.js", f"{WEB}/static/desk-ui-plan.js"}
TAGS = "button|input|select|textarea|table"
CONTROL = re.compile(rf"<(?:{TAGS})\b|createElement\(\s*[\"'](?:{TAGS})[\"']", re.I)
NAV = re.compile(r"<button\b[^>]*\sdata-nav=[^>]*>")
HELP = re.compile(r'<section\b[^>]*id="page-help"')
HINT = re.compile(r"""placeholder(?:=|["']?\s*:\s*)(["'])((?:(?!\1).)*)\1""")
KINDS = {
    "controls": "手写控件",
    "hints": "超过 6 个字的输入框提示",
    "paragraphs": "<p> 段落",
}
FIX = {
    "controls": "改用 window.DeskUI 的组件，缺的先加进 desk-ui.js",
    "hints": "缩到 6 个字以内，说明放 data-tip",
    "paragraphs": "页面上不放说明文字，挪到 data-tip 或 #help",
}


def without_help(text: str) -> str:
    """去掉整个 #help 说明页；里面还套着小节，要数到配对的 </section>。"""
    start = HELP.search(text)
    if not start:
        return text
    depth = 0
    for m in re.finditer(r"<section\b|</section>", text[start.start() :]):
        depth += -1 if m.group(0) == "</section>" else 1
        if depth == 0:
            return text[: start.start()] + text[start.start() + m.end() :]
    return text


def count(text: str) -> dict[str, int]:
    text = NAV.sub("", without_help(text))
    return {
        "controls": len(CONTROL.findall(text)),
        "hints": sum(len(m.group(2)) > 6 for m in HINT.finditer(text)),
        "paragraphs": len(re.findall(r"<p[\s>]", text)),
    }


def scan(root: Path, extra: dict[str, str] | None = None) -> dict[str, dict[str, int]]:
    """只留有数的文件。extra 给测试用：{路径: 内容}，覆盖或新增文件。"""
    web = root / WEB
    paths = [*web.glob("static/**/*.js"), *web.glob("templates/**/*.html")]
    texts = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in paths}
    texts.update(extra or {})
    counted = {rel: count(t) for rel, t in sorted(texts.items()) if rel not in KIT}
    return {rel: c for rel, c in counted.items() if any(c.values())}


def load(root: Path) -> dict[str, dict[str, int]]:
    return json.loads((root / BASELINE).read_text(encoding="utf-8"))["files"]


def check(now: dict, base: dict) -> list[str]:
    bad = []
    for rel, got in now.items():
        for kind, name in KINDS.items():
            limit = base.get(rel, {}).get(kind, 0)
            if got[kind] > limit:
                what = f"原来 {limit} 处，现在 {got[kind]} 处" if rel in base else f"新文件里有 {got[kind]} 处，应为 0"
                bad.append(f"{rel}：{name}{what}。{FIX[kind]}")
    return bad


def grown(now: dict, base: dict) -> list[str]:
    total = lambda d, k: sum(c[k] for c in d.values())
    return [f"{KINDS[k]}总数从 {total(base, k)} 变成 {total(now, k)}" for k in KINDS if total(now, k) > total(base, k)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    now, first = scan(root), not (root / BASELINE).exists()
    base = {} if first else load(root)
    if args.check:
        problems = check(now, base)
    else:
        problems = [] if first else grown(now, base)
        if not problems:
            data = {"note": "页面手写控件的现有数量，只许减少。由 scripts/check_desk_ui_usage.py --write 生成。", "files": now}
            (root / BASELINE).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for p in problems:
        print(f"[错误] {p}", file=sys.stderr)
    if not problems:
        print(f"[OK] 页面手写控件共 {sum(c['controls'] for c in now.values())} 处，没有增加")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
