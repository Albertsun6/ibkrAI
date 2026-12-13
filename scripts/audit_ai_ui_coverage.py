#!/usr/bin/env python3
"""合天全站交互控件 AI 覆盖与存量未分类 ID 快照门禁（ADR-0025）。

用法：
  python3 scripts/audit_ai_ui_coverage.py --check   # 提交期 CI 硬门禁：校验零新增未分类控件、零非法 action/exempt
  python3 scripts/audit_ai_ui_coverage.py --write   # 生成/更新一期存量未分类控件 ID 快照（仅限单向收口）
"""

from __future__ import annotations

import argparse
import json
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_HTML = ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html"
BASELINE_PATH = ROOT / "scripts" / "ai_ui_unclassified_baseline.json"
ALLOWED_EXEMPT_REASONS = frozenset({"order-boundary", "destructive", "pure-visual"})
FORBIDDEN_ORDER_CONTROL_IDS = frozenset({"orders-global-cancel"})


class _ControlScanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.controls: list[dict[str, str]] = []
        self._occ: dict[str, int] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in {"button", "select"}:
            return
        amap = {k: (v or "") for k, v in attrs}
        if amap.get("id"):
            base_fp = f"{tag}#{amap['id']}"
        elif amap.get("data-nav"):
            base_fp = f"{tag}[data-nav={amap['data-nav']}]"
        elif amap.get("data-sort"):
            base_fp = f"{tag}[data-sort={amap['data-sort']}]"
        elif amap.get("data-action"):
            base_fp = f"{tag}[data-action={amap['data-action']}]"
        elif amap.get("name"):
            base_fp = f"{tag}[name={amap['name']}]"
        else:
            cls = ".".join(sorted(c for c in amap.get("class", "").split() if c)[:2]) or "anon"
            base_fp = f"{tag}.{cls}"
        cnt = self._occ.get(base_fp, 0) + 1
        self._occ[base_fp] = cnt
        fp = base_fp if cnt == 1 else f"{base_fp}#{cnt}"
        self.controls.append(
            {
                "fp": fp,
                "id": amap.get("id", ""),
                "action": amap.get("data-ai-action", "").strip(),
                "exempt": amap.get("data-ai-exempt", "").strip(),
            }
        )


def audit_controls() -> dict:
    sys.path.insert(0, str(ROOT / "restart" / "engine" / "src"))
    from ibkr_engine import ai_ui_catalog

    scanner = _ControlScanner()
    scanner.feed(DASHBOARD_HTML.read_text(encoding="utf-8"))

    valid_actions = set(ai_ui_catalog.ALL_ACTION_IDS)
    errors: list[str] = []
    classified_action: list[str] = []
    classified_exempt: list[str] = []
    unclassified: list[str] = []

    for c in scanner.controls:
        fp = c["fp"]
        act = c["action"]
        ex = c["exempt"]
        if c["id"] in FORBIDDEN_ORDER_CONTROL_IDS and act:
            errors.append(f"资金红线阻断：{fp} 严禁挂载 data-ai-action={act!r}")
        if act and ex:
            errors.append(f"标注冲突：{fp} 不能同时携带 data-ai-action 与 data-ai-exempt")
        elif act:
            if act not in valid_actions:
                errors.append(f"未知动作：{fp} 声明的 data-ai-action={act!r} 不在 ai_ui_catalog 中")
            classified_action.append(fp)
        elif ex:
            if ex not in ALLOWED_EXEMPT_REASONS:
                errors.append(f"非法豁免原因：{fp} 的 data-ai-exempt={ex!r} 不在允许集合 {sorted(ALLOWED_EXEMPT_REASONS)} 中")
            classified_exempt.append(fp)
        else:
            unclassified.append(fp)

    return {
        "total": len(scanner.controls),
        "classified_action": sorted(classified_action),
        "classified_exempt": sorted(classified_exempt),
        "unclassified": sorted(unclassified),
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合天 UI 控件 AI 覆盖与存量未分类 ID 快照门禁")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="校验新增未分类控件为 ∅ 且标注合法")
    group.add_argument("--write", action="store_true", help="写入当前存量未分类控件 ID 快照")
    args = parser.parse_args(argv)

    rep = audit_controls()
    if rep["errors"]:
        for err in rep["errors"]:
            print(f"[AI-UI 门禁拦截] {err}", file=sys.stderr)
        return 1

    if args.write:
        if BASELINE_PATH.is_file():
            prev = set(json.loads(BASELINE_PATH.read_text(encoding="utf-8")).get("unclassified_ids") or [])
            expanded = sorted(set(rep["unclassified"]) - prev)
            if expanded:
                print(
                    f"[AI-UI 门禁拦截] 禁止扩张存量未分类快照（仅允许向 0 单向收口），"
                    f"请为新增控件补 data-ai-action 或 data-ai-exempt：{expanded}",
                    file=sys.stderr,
                )
                return 1
        payload = {
            "version": 1,
            "note": "ADR-0025 一期存量未分类控件 ID 快照：仅允许向 0 单向收口，严禁新增未分类控件。",
            "unclassified_ids": rep["unclassified"],
        }
        BASELINE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"[OK] 已写入存量快照：{len(rep['unclassified'])} 项未分类，"
            f"{len(rep['classified_action'])} 项已接入，{len(rep['classified_exempt'])} 项显式豁免"
        )
        return 0

    if not BASELINE_PATH.is_file():
        print(f"[AI-UI 门禁拦截] 缺少存量快照文件：{BASELINE_PATH}", file=sys.stderr)
        return 1
    base = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    base_set = set(base.get("unclassified_ids") or [])
    # 若基线分支已含存量快照，强校验本分支快照不得扩张（防止同步修改基线 JSON 绕过）
    import subprocess as _sp

    git_base = _sp.run(
        ["git", "show", "origin/main:scripts/ai_ui_unclassified_baseline.json"],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if git_base.returncode == 0 and git_base.stdout.strip():
        try:
            ref_set = set(json.loads(git_base.stdout).get("unclassified_ids") or [])
            if base_set - ref_set:
                print(
                    f"[AI-UI 门禁拦截] 检测到存量快照相对 origin/main 扩张：{sorted(base_set - ref_set)}",
                    file=sys.stderr,
                )
                return 1
        except Exception:
            pass
    curr_set = set(rep["unclassified"])
    new_unclassified = sorted(curr_set - base_set)
    if new_unclassified:
        print(
            f"[AI-UI 门禁拦截] 检测到 {len(new_unclassified)} 个新增未分类交互控件，"
            f"请补充 data-ai-action 或 data-ai-exempt：{new_unclassified}",
            file=sys.stderr,
        )
        return 1

    print(
        f"[OK] AI-UI 覆盖门禁通过：总计 {rep['total']} 控件 "
        f"(已接入 {len(rep['classified_action'])} / 豁免 {len(rep['classified_exempt'])} / "
        f"存量待二期清零 {len(curr_set)} / 新增未分类 0)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
