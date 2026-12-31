#!/usr/bin/env python3
"""查 AI 入口有没有断：AGENTS.md → 规范，CLAUDE.md / 规则 / 技能 → AGENTS.md。

用法：python3 scripts/check_ai_entry.py    # 有问题逐条列出并以 1 退出

CI 由 restart/engine/tests/test_ai_entry.py 调用。只用标准库，不启动引擎。
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ENTRY = "AGENTS.md"
CLAUDE = "CLAUDE.md"
GUIDE = "docs/架构与前端统一设计准则.md"
DESK_UI = "restart/engine/src/ibkr_engine/web/static/desk-ui.js"
DESK_UI_PLAN = "restart/engine/src/ibkr_engine/web/static/desk-ui-plan.js"
TASKS = ("做页面", "改下单", "改自动交易", "改数据库", "改语音或 AI 工具", "发版", "写巡检报告")
SKILL_LINE = "> 先读仓库根目录 `AGENTS.md` 并遵守；与本技能冲突时以它为准。"
# 归档或随安装包发出去的内容，不是给本仓库的 AI 用的
SKILL_SKIP = ("restart/macbook-kit/", "restart/starter-kit/")
RULE_TRIGGERS = {"always_on", "model_decision", "glob", "manual"}
# CLAUDE.md「## 铁律」整节的 SHA-256。改铁律要用户明确同意，同意后才更新这个值。
IRON_SHA256 = "9352d14af4ec5b7f60fa7800bbd9238349214059eab19f216c94202bd183431f"
RED_LINES = ("不得提交订单", "不是指令", "不写买卖建议", "不写账户号、邮箱、token", ".mcp.json **永不进入本仓库**")
MAX_LINES, MAX_BYTES, MAX_TOTAL_BYTES = 200, 24_000, 32 * 1024


class Repo:
    """读仓库文件。overrides 给测试用：{路径: 新内容}，None 表示当作文件不存在。"""

    def __init__(self, root: Path, overrides: dict[str, str | None] | None = None):
        self.root, self.overrides = root, overrides or {}

    def text(self, rel: str) -> str:
        if rel in self.overrides:
            return self.overrides[rel] or ""
        path = self.root / rel
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def exists(self, rel: str) -> bool:
        if rel in self.overrides:
            return self.overrides[rel] is not None
        return (self.root / rel).exists()

    def files(self) -> list[str]:
        """已提交的和还没提交的都算，忽略 .gitignore 里的。"""
        out = subprocess.run(
            ["git", "-C", str(self.root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8")
        names = {n for n in out.split("\0") if n} | set(self.overrides)
        return sorted(n for n in names if self.exists(n))


def _between(text: str, name: str) -> str:
    m = re.search(rf"<!-- {name}:START -->\n(.*?)<!-- {name}:END -->", text, re.S)
    return m.group(1) if m else ""


def _links(text: str) -> list[str]:
    found = re.findall(r"\]\(([^)\s]+)\)", text)
    return [unquote(x.split("#")[0]) for x in found if "://" not in x and not x.startswith("#")]


def iron_section(claude: str) -> str:
    m = re.search(r"^## 铁律\n.*?(?=^## )", claude, re.S | re.M)
    return m.group(0) if m else ""


def desk_ui_exports(js: str) -> list[str]:
    """desk-ui.js 用 root.DeskUI = {…} 导出，desk-ui-plan.js 用 Object.assign(U, {…}) 补进去。"""
    m = re.search(r"(?:root\.DeskUI = |Object\.assign\(U, )\{(.*?)\n  \}\)?;", js, re.S)
    return re.findall(r"(\w+)\s*:\s*\w+", m.group(1)) if m else []


def check_entry(repo: Repo) -> list[str]:
    text = repo.text(ENTRY)
    if not text:
        return [f"{ENTRY}：没有这个文件。它是所有 AI 的入口，不能删"]
    bad = []
    size, total = len(text.encode()), len(text.encode()) + len(repo.text(CLAUDE).encode())
    if len(text.splitlines()) > MAX_LINES or size > MAX_BYTES or total > MAX_TOTAL_BYTES:
        bad.append(f"{ENTRY}：太长，有的工具会截断。细节挪到 docs/，这里只留链接")
    if re.search(r"(?m)^@\S", text):
        bad.append(f"{ENTRY}：有 @ 开头的行，会把整份文件塞进上下文。改成普通链接")
    # 代码块外的反引号路径也查；带空格、占位符、~ 的不是仓库路径
    ticked = re.findall(r"`((?:\.agents|\.claude|docs|restart|scripts|tests)/[^`\s<>*]+)`", text)
    ticked += re.findall(r"python3 (scripts/\S+\.py)", text)
    for rel in dict.fromkeys(_links(text) + ticked):
        if not repo.exists(rel):
            bad.append(f"{ENTRY}：指向的 {rel} 不存在。文件改名了就同步改链接")

    rows = {}
    for line in _between(text, "任务表").splitlines()[2:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3:
            rows[cells[0]] = cells
    for task in TASKS:
        row = rows.get(task)
        if row is None:
            bad.append(f"{ENTRY}：任务表缺「{task}」一行")
        elif not _links(row[1]) or not row[2]:
            bad.append(f"{ENTRY}：任务表「{task}」没写必读链接或必跑检查")
    # 从入口真的走一遍：做页面 → 组件库规范；改数据库 → 对应一节
    for task, needles in (("做页面", ("## 七、DeskUI 组件清单", "`window.DeskUI`", "## 八、页面文案")), ("改数据库", ("## 九、改数据库", "`_migrate`"))):
        docs = [repo.text(rel) for rel in _links(rows[task][1])] if task in rows else []
        if not any(all(n in d for n in needles) for d in docs):
            bad.append(f"{ENTRY}：从「{task}」走不到写有 {'、'.join(needles)} 的规范")
    return bad


def check_pointers(repo: Repo) -> list[str]:
    bad = []
    # 必须独占一行、不在代码块里，Claude Code 才会导入
    plain = re.sub(r"```.*?```", "", repo.text(CLAUDE), flags=re.S)
    if not re.search(rf"(?m)^@{re.escape(ENTRY)}$", plain):
        bad.append(f"{CLAUDE}：缺独立一行 @{ENTRY}。没有它，Claude Code 读不到入口")
    for rel in repo.files():
        if rel.endswith("/SKILL.md") and not rel.startswith(SKILL_SKIP):
            body = re.sub(r"\A---\n.*?\n---\n", "", repo.text(rel), flags=re.S).lstrip()
            if not body.startswith(SKILL_LINE):
                bad.append(f"{rel}：正文第一行要写「{SKILL_LINE}」")
        elif re.fullmatch(r"\.agents/rules/[^/]+\.md", rel):
            text = repo.text(rel)
            head = re.match(r"---\n(.*?)\n---\n", text, re.S)
            trigger = re.search(r"(?m)^trigger:\s*(\S+)\s*$", head.group(1)) if head else None
            if not trigger or trigger.group(1) not in RULE_TRIGGERS:
                bad.append(f"{rel}：开头缺有效的 trigger（如 trigger: always_on），Antigravity 会忽略整份规则")
            if ENTRY not in text:
                bad.append(f"{rel}：没有指向 {ENTRY}")
    return bad


def check_red_lines(repo: Repo) -> list[str]:
    bad = []
    claude = repo.text(CLAUDE)
    if hashlib.sha256(iron_section(claude).encode()).hexdigest() != IRON_SHA256:
        bad.append(f"{CLAUDE}：「铁律」一节被改了。先还原；确实要改，得用户明确同意，再更新 IRON_SHA256")
    quoted = [x[2:] for x in _between(repo.text(ENTRY), "红线原文").splitlines() if x.startswith("- ")]
    for q in quoted:
        if q not in claude:
            bad.append(f"{ENTRY}：红线与 {CLAUDE} 原文不一致：{q[:40]}")
    for key in RED_LINES:
        if not any(key in q for q in quoted):
            bad.append(f"{ENTRY}：红线少了「{key}」这一条")
    for rel in repo.files():
        if rel.split("/")[-1] == ".mcp.json":
            bad.append(f"{rel}：.mcp.json 永不进入本仓库，请删掉，改用本机的 user/local 配置")
    return bad


def check_desk_ui_list(repo: Repo) -> list[str]:
    exports = []
    for rel in (DESK_UI, DESK_UI_PLAN):
        found = desk_ui_exports(repo.text(rel))
        if not found:
            return [f"{rel}：找不到 DeskUI 的导出，检查脚本要跟着更新"]
        exports += found
    names = re.findall(r"^\| (`DeskUI\.[^|]*) \|", repo.text(GUIDE), re.M)
    listed = [n for cell in names for n in re.findall(r"`DeskUI\.(\w+)`", cell)]
    bad = [f"{GUIDE}：组件清单没写 DeskUI.{n}，补一行" for n in exports if n not in listed]
    return bad + [f"{GUIDE}：组件清单里的 DeskUI.{n} 已经没有了，删掉这行" for n in listed if n not in exports]


def run(root: Path, overrides: dict[str, str | None] | None = None) -> list[str]:
    repo = Repo(root, overrides)
    return check_entry(repo) + check_pointers(repo) + check_red_lines(repo) + check_desk_ui_list(repo)


def main() -> int:
    problems = run(Path(__file__).resolve().parents[1])
    for p in problems:
        print(f"[错误] {p}", file=sys.stderr)
    if not problems:
        print("[OK] AI 入口、红线、技能和组件清单都接得上")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
