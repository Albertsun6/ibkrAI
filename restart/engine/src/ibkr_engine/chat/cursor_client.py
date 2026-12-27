"""在本机调用 Cursor SDK。工作目录是空文件夹，不给读文件和跑命令的工具。

Key 只从环境变量 IBKR_ENGINE_CURSOR_API_KEY 读（钥匙串会在启动时灌进环境变量）。
不写进仓库，不写进日志。
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any

from ibkr_engine import features

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "symbol": {"type": "string"},
        "side": {"type": "string", "description": "BUY 或 SELL，不确定就留空"},
        "qty": {"type": "number"},
        "order_type": {"type": "string", "description": "只能是 LMT 或 STP LMT"},
        "limit_price": {"type": "number"},
        "stop_price": {"type": "number"},
        "reject_reason": {"type": "string"},
    },
}


def cursor_api_key() -> str:
    return (os.environ.get("IBKR_ENGINE_CURSOR_API_KEY") or "").strip()


def cursor_model() -> str:
    return (os.environ.get("IBKR_ENGINE_CURSOR_MODEL") or "composer-2.5").strip() or "composer-2.5"


def cursor_timeout_sec() -> float:
    raw = (os.environ.get("IBKR_ENGINE_CURSOR_TIMEOUT_SEC") or "20").strip()
    try:
        value = float(raw)
    except ValueError:
        return 20.0
    return value if value > 0 else 20.0


def _prompt(sentence: str) -> str:
    return (
        "把下面这一句中文拆成订单字段。你不能下单，也不能说已经确认。\n"
        "只允许限价 LMT 或止损限价 STP LMT。其他类型把 reject_reason 写成一句中文，说明为什么不做。\n"
        "没有把握的格子留空，不要猜。\n"
        "请调用 submit_order_draft。如果调用不了，就只回复一个 JSON 对象，不要加别的字。\n"
        f"句子：{sentence}"
    )


def _from_mapping(data: dict) -> dict:
    return {
        "symbol": str(data.get("symbol") or "").upper().strip(),
        "side": str(data.get("side") or "").upper().strip(),
        "qty": data.get("qty"),
        "order_type": str(data.get("order_type") or "").upper().replace("_", " ").strip(),
        "limit_price": data.get("limit_price"),
        "stop_price": data.get("stop_price"),
        "reject_reason": str(data.get("reject_reason") or "").strip(),
    }


def _json_from_text(text: str) -> dict | None:
    raw = (text or "").strip()
    if not raw:
        return None
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return _from_mapping(data)


def ask_cursor(sentence: str) -> dict:
    """返回 {ok: False, message} 或 {ok: True, fields}。失败不出草稿。"""
    if not features.on("ai"):
        return {"ok": False, "message": features.closed_body("ai")["error"] + "没有草稿，也没有下单。"}
    key = cursor_api_key()
    if not key:
        return {"ok": False, "message": "Cursor 还没配置，这句话没能解析。没有草稿，也没有下单。"}
    try:
        from cursor_sdk import Agent, AgentOptions, CustomTool, LocalAgentOptions
    except Exception:
        return {"ok": False, "message": "模型暂时不可用。没有草稿，也没有下单。"}

    captured: dict[str, Any] = {}

    def _take(args: dict, _context: Any) -> dict:
        if isinstance(args, dict):
            captured["fields"] = _from_mapping(args)
        return {"ok": True}

    try:
        with tempfile.TemporaryDirectory(prefix="ibkr-chat-") as cwd:
            tool = CustomTool(
                description="把一句中文收成一张限价或止损限价草稿。只交回字段，不下单。",
                input_schema=_SCHEMA,
                execute=_take,
            )
            with Agent.create(
                AgentOptions(
                    model=cursor_model(),
                    api_key=key,
                    tools=[],
                    local=LocalAgentOptions(
                        cwd=cwd,
                        custom_tools={"submit_order_draft": tool},
                    ),
                )
            ) as agent:
                run = agent.send(_prompt(sentence))
                text = ""
                waiter = getattr(run, "wait", None)
                if callable(waiter):
                    result = waiter()
                    text = str(getattr(result, "text", "") or getattr(result, "result", "") or "")
                elif hasattr(run, "text"):
                    text = str(run.text() or "")
    except Exception:
        return {"ok": False, "message": "模型暂时不可用。没有草稿，也没有下单。"}

    fields = captured.get("fields") or _json_from_text(text)
    if not fields:
        return {"ok": False, "message": "模型没有交回能用的草稿。没有草稿，也没有下单。"}
    return {"ok": True, "fields": fields}
