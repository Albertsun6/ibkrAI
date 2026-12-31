"""AI 入口（AGENTS.md）接得上规范；弄断任何一环都要报错。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("check_ai_entry", REPO / "scripts" / "check_ai_entry.py")
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)

SKILL = ".claude/skills/f3-screen/SKILL.md"
RULE = ".agents/rules/frontend-interaction-stability.md"


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _swap(rel: str, old: str, new: str) -> dict[str, str]:
    text = _read(rel)
    assert old in text, f"{rel} 里没有 {old!r}，这条破坏没有生效"
    return {rel: text.replace(old, new)}


def _drop_line(rel: str, start: str) -> dict[str, str]:
    lines = _read(rel).splitlines(keepends=True)
    kept = [x for x in lines if not x.startswith(start)]
    assert len(kept) == len(lines) - 1, f"{rel} 里以 {start!r} 开头的行不是正好一行"
    return {rel: "".join(kept)}


def test_ai_entry_is_connected():
    assert mod.run(REPO) == []


BREAKS = {
    "入口被删": (lambda: {mod.ENTRY: None}, "没有这个文件"),
    "链接断了": (lambda: _swap(mod.ENTRY, "(docs/FLOW_MAP.md)", "(docs/FLOW_MAP_OLD.md)"), "FLOW_MAP_OLD.md 不存在"),
    "规范文件没了": (lambda: {mod.GUIDE: None}, "走不到"),
    "少了做页面": (lambda: _drop_line(mod.ENTRY, "| 做页面 |"), "缺「做页面」"),
    "做页面指错文件": (lambda: _swap(mod.ENTRY, "| 做页面 | [架构与前端统一设计准则](docs/架构与前端统一设计准则.md)", "| 做页面 | [现行架构](docs/现行架构.md)"), "从「做页面」走不到"),
    "入口太长": (lambda: {mod.ENTRY: _read(mod.ENTRY) + "x\n" * 200}, "太长"),
    "Claude 没指向入口": (lambda: _drop_line(mod.CLAUDE, "@AGENTS.md"), "Claude Code 读不到入口"),
    "Claude 指向写进了代码块": (lambda: _swap(mod.CLAUDE, "\n@AGENTS.md\n", "\n```\n@AGENTS.md\n```\n"), "Claude Code 读不到入口"),
    "铁律改了一个字": (lambda: _swap(mod.CLAUDE, "都不得提交订单", "都不宜提交订单"), "「铁律」一节被改了"),
    "入口红线与原文不一致": (lambda: _swap(mod.ENTRY, "都不得提交订单", "都不得提交订单（模拟盘除外）"), "原文不一致"),
    "入口少一条红线": (lambda: _drop_line(mod.ENTRY, "- .mcp.json"), "红线少了"),
    "放进了 .mcp.json": (lambda: {".mcp.json": "{}"}, "永不进入本仓库"),
    "技能没指向入口": (lambda: _swap(SKILL, mod.SKILL_LINE, ""), f"{SKILL}：正文第一行"),
    "新技能漏写": (lambda: {".agents/skills/new-one/SKILL.md": "---\nname: new-one\n---\n\n# 新技能\n"}, "new-one/SKILL.md：正文第一行"),
    "规则没有文件头": (lambda: _swap(RULE, "---\ntrigger: always_on\n---\n", ""), "缺有效的 trigger"),
    "新组件没写进清单": (lambda: _swap(mod.DESK_UI, "    modal: modal,", "    modal: modal,\n    brandNew: brandNew,"), "没写 DeskUI.brandNew"),
    "扩展库的新组件没写进清单": (lambda: _swap(mod.DESK_UI_PLAN, "pie: pie,", "pie: pie, brandNew: brandNew,"), "没写 DeskUI.brandNew"),
    "清单里的组件已删": (lambda: _swap(mod.DESK_UI, "    barList: barList,\n", ""), "DeskUI.barList 已经没有了"),
}


@pytest.mark.parametrize("name", BREAKS)
def test_every_break_is_caught(name):
    make, expected = BREAKS[name]
    problems = mod.run(REPO, make())
    assert any(expected in p for p in problems), f"「{name}」没有被拦住：{problems}"
