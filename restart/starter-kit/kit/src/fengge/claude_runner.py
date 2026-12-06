"""Invoke the owner's logged-in Claude Code CLI in normal non-interactive mode.

Uses `claude -p` plus a slash command. Does not simulate keystrokes.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Protocol

from fengge.models import BriefingResult, ProposedOrder
from fengge.paths import ROOT
from fengge.usage import estimate_tokens

ORDER_FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class ClaudeRunner(Protocol):
    def run(self, command: str, prompt: str, *, model: str = "opus") -> BriefingResult: ...


def parse_orders(text: str) -> list[ProposedOrder]:
    orders: list[ProposedOrder] = []
    for match in ORDER_FENCE.finditer(text):
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        raw_orders = payload.get("orders") if isinstance(payload, dict) else None
        if raw_orders is None and isinstance(payload, dict) and payload.get("symbol"):
            raw_orders = [payload]
        for item in raw_orders or []:
            try:
                orders.append(ProposedOrder.from_dict(item))
            except (KeyError, ValueError, TypeError):
                continue
    return orders


def build_prompt(command: str, payload: str) -> str:
    return (
        f"{command}\n\n"
        "请根据下面这份已去重、打分的资讯与行情写出简报。"
        "判断必须带来源链接。结尾请读者打 1–5 分。\n"
        "如果建议下单，在回复末尾单独给出一个 JSON 代码块，格式：\n"
        '```json\n{"orders":[{"symbol":"AAPL","side":"BUY","qty":10,'
        '"limit_price":200.0,"reason":"...","asset_type":"stock"}]}\n```\n'
        "没有建议则 orders 为空数组。\n\n"
        f"{payload}"
    )


class SubprocessClaudeRunner:
    def __init__(self, bin_name: str = "claude", extra_args: list[str] | None = None, cwd: Path | None = None) -> None:
        self.bin_name = bin_name
        self.extra_args = extra_args or []
        self.cwd = cwd or ROOT

    def run(self, command: str, prompt: str, *, model: str = "opus") -> BriefingResult:
        full = build_prompt(command, prompt)
        args = [self.bin_name, "-p", full, "--model", model, *self.extra_args]
        env = os.environ.copy()
        completed = subprocess.run(
            args,
            cwd=str(self.cwd),
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
            check=False,
        )
        text = (completed.stdout or "").strip()
        if completed.returncode != 0:
            err = (completed.stderr or completed.stdout or "claude 调用失败").strip()
            text = f"Claude Code 返回错误（{completed.returncode}）：\n{err}"
        return BriefingResult(
            kind=command.lstrip("/"),
            title=command,
            body=text,
            orders=parse_orders(text),
            raw=text,
            estimated_tokens=estimate_tokens(full + text),
        )


class MockClaudeRunner:
    def __init__(self, scripted: list[BriefingResult] | None = None) -> None:
        self.scripted = list(scripted or [])
        self.calls: list[tuple[str, str]] = []

    def run(self, command: str, prompt: str, *, model: str = "opus") -> BriefingResult:
        self.calls.append((command, prompt))
        if self.scripted:
            return self.scripted.pop(0)
        kind = command.lstrip("/")
        body = (
            f"# {kind} 简报（模拟）\n\n"
            "模拟 Claude 根据当前资讯生成的简报。\n\n"
            "- AAPL：盘前有分析师上调目标价，长期逻辑未改。来源：https://www.cnbc.com/\n"
            "- TSLA：短期波动，留意网格下沿。来源：https://www.cnbc.com/\n\n"
            "请为本简报打 1–5 分。\n\n"
            "```json\n"
            '{"orders":[{"symbol":"AAPL","side":"BUY","qty":20,'
            '"limit_price":190.0,"reason":"盘前评级上调，白名单内分批加仓",'
            '"asset_type":"stock"}]}\n'
            "```\n"
        )
        return BriefingResult(
            kind=kind,
            title=f"{kind} 简报（模拟）",
            body=body,
            orders=parse_orders(body),
            raw=body,
            estimated_tokens=estimate_tokens(prompt + body),
        )


def make_runner(cfg) -> ClaudeRunner:
    if cfg.mock_claude:
        return MockClaudeRunner()
    return SubprocessClaudeRunner(cfg.claude_bin, cfg.claude_extra_args)
