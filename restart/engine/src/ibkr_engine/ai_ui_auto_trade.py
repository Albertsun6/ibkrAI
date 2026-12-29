"""「自动交易」的界面动作（ADR-0025）：右栏切到这只股票，或把新建表单填好并弹出确认框。

只动界面，不保存、不下单：填好后弹出确认框，由用户自己点「确认提交」，和挂单一样。没说开始就从现在开始；缺股票、高低点、截止，或实盘没说股数，就报缺什么，让 AI 去问，不替用户猜。
"""

from __future__ import annotations

import re
from typing import Any

ACTION_ID = "auto_trade.prefill"
_TIME = {"type": "pattern", "re": r"(?:[01]?\d|2[0-3]):[0-5]\d", "hint": "要写成 21:30 这样"}
_NEEDED = (("high", "最高价"), ("low", "最低价"), ("end_time", "截止时间"))

SPEC: dict[str, Any] = {
    "action_id": ACTION_ID,
    "scope": "auto_trade",
    "target_pages": ("all",),
    "safety_level": "pure_ui",
    "ui_side_effect": None,
    "doc_title": "打开这只股票的自动交易，或填好新建表单并弹出确认框（不提交、不下单）",
    "highlight_target": '[data-insp-mode="auto"]',
    "narration_tpl": "说「自动交易」看这只股票的计划；再说最高、最低和截止时间，就填好并弹出确认框，由你点确认提交。",
    "params_schema": {
        "symbol": {"type": "symbol"},
        "high": {"type": "positive_num"},
        "low": {"type": "positive_num"},
        "start_time": _TIME,
        "end_time": _TIME,
        "hours": {"type": "positive_num"},
        "shares": {"type": "positive_num"},
        "day": {"type": "enum", "choices": ("today", "tomorrow", "day_after")},
    },
    "require_any": (),
}

SCHEMA_PROPS: dict[str, Any] = {
    "high": {"type": "number", "description": "自动交易：预测最高价"},
    "low": {"type": "number", "description": "自动交易：预测最低价"},
    "start_time": {"type": "string", "description": "自动交易：开始，用户本机时间 24 小时制，如 21:30。用户说从现在开始，或没说几点开始，就不填"},
    "end_time": {"type": "string", "description": "自动交易：截止，写法同上，可以过半夜"},
    "hours": {"type": "number", "description": "自动交易：做几个小时，如一个半小时写 1.5；用户说的是时长才填，和 end_time 只填一个"},
    "shares": {"type": "number", "description": "自动交易：股数，MNQ 是手数，要是 3 的倍数；用户说了才填"},
    "day": {"type": "string", "enum": ["today", "tomorrow", "day_after"], "description": "自动交易：开始那天，用户说了才填"},
}

TOOL_HINT = (
    "用户说「自动交易」并且在说某只股票时用 auto_trade.prefill：只说名字就只传 symbol，切到这只的计划；"
    "说了高低点或时间就把说过的都传：symbol、high、low，截止用 end_time 或 hours，开始 start_time 不传就是从现在开始，说了股数传 shares；填好后会弹出确认框，由用户自己点「确认提交」，不能说已提交或已开始。"
    "没说股票时，只有当前页面是 #stock 才用「当前浏览个股」，其他页面先问是哪只；缺高低点或截止就问，不要自己补。"
)

_SAY = re.compile(r"^(?:请|帮我)?(?:打开|切到|切换到|看看|看一下|看)?(?:这只股票的|这只的|它的)?自动交易$")


def match_spoken(text: str, context: dict[str, Any] | None) -> tuple[str, dict[str, Any], str] | None:
    """在个股页上只说「自动交易」，就切到当前这只；别的页面不接，照旧打开自动交易页。"""
    from ibkr_engine import features

    symbol = page_symbol(context)
    if symbol and features.on("grid") and _SAY.match(text):
        return (ACTION_ID, {"symbol": symbol}, f"打开 {symbol} 的自动交易")
    return None


def page_symbol(context: dict[str, Any] | None) -> str:
    """当前个股页是哪只；不在个股页就是空，右栏里选中的不算。"""
    ctx = context or {}
    page = str(ctx.get("page") or "").strip().lower().lstrip("#")
    return str(ctx.get("symbol") or "").strip().upper() if page.split("/")[0].split("?")[0] == "stock" else ""


def check(engine: Any, params: dict[str, Any], context: dict[str, Any] | None) -> dict[str, Any] | None:
    """补上当前个股、核对代码和缺项。有问题返回报错，没问题返回 None 并就地改好 params。"""
    from ibkr_engine import ai_actions, features

    def bad(code: str, error: str) -> dict[str, Any]:
        return {"ok": False, "code": code, "error": error}

    if not features.on("grid"):
        return bad("feature_off", "自动交易已在设置里关掉")
    symbol = str(params.get("symbol") or page_symbol(context))
    if not symbol:
        return bad("missing_param", "没说是哪只股票，请问用户")
    if symbol.upper() != "MNQ":
        target, err = ai_actions.resolve_and_validate_ui_navigation(engine, "stock", raw_sym=symbol)
        if err or not target:
            return bad("invalid_symbol", err or "找不到这只股票")
        symbol = target.split("/", 1)[1]
    params["symbol"] = symbol.upper()
    if not set(params) - {"symbol"}:
        return None
    missing = [name for k, name in _NEEDED if k not in params and not (k == "end_time" and "hours" in params)]
    if "day" in params and "start_time" not in params:
        missing.append("开始时间")
    if "shares" not in params and not engine.cfg.is_paper:
        missing.append("股数")
    if missing:
        return bad("missing_param", f"还缺{'、'.join(missing)}，请问用户，问到后连同已说过的一起重新传")
    if params["high"] <= params["low"]:
        return bad("invalid_param", "最高价要大于最低价，请和用户核对")
    if "end_time" in params and "hours" in params:
        return bad("invalid_param", "截止时间和时长只传一个，请和用户核对")
    if params.get("hours", 1) > 24:
        return bad("invalid_param", "最长 24 小时，请和用户核对")
    if params.get("shares", 3) % 3:
        return bad("invalid_param", "股数要是 3 的倍数，因为分三档挂单，请问用户改成多少")
    if "end_time" in params and params.get("start_time", "").zfill(5) == params["end_time"].zfill(5):
        return bad("invalid_param", "开始和截止不能一样，请和用户核对")
    return None
