"""下单页和紧凑草稿表。

手填「确认下单」不进待确认队列：同一请求里写一张 source=panel 的审计草稿，
立刻走 trading/submit.py 的 Gateway placeOrder。失败且不是「再确认一次」时，
把这张审计标成隐藏并撤掉，不出现在 AI 草稿或待确认表。
炒股小助的一句话仍只写 source=chat 的待确认草稿，不会进这个函数。

不下单本身在 trading/submit.py。这里只校验字段、算预计金额、画紧凑表。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from typing import Any

from ibkr_engine.listfmt import format_money

TRADING_OFF_ZH = "交易开关未打开（IBKR_ENGINE_TRADING_ENABLED 不是 true），拒绝下单。"
READONLY_ZH = "IB Gateway 处于 Read-Only API（只读），拒绝下单。请先关掉 Gateway 的 Read-Only API。"

_SYMBOL = re.compile(r"[A-Z][A-Z0-9.]{0,9}")


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def guard_message(*, trading_enabled: bool, readonly_confirmed: bool) -> str:
    """开关关或 Gateway 已确认只读时返回拒绝原因。两者都过才返回空字符串。"""
    if not trading_enabled:
        return TRADING_OFF_ZH
    if readonly_confirmed:
        return READONLY_ZH
    return ""


def estimated_notional(
    qty: float,
    price: float,
    multiplier: float = 1.0,
    *,
    order_type: str = "LMT",
    last: float | None = None,
) -> tuple[float | None, str]:
    """预计金额 = 数量 × 价格 × 乘数。市价没有限价时，用现价估算。"""
    try:
        mult = float(multiplier or 1)
    except (TypeError, ValueError):
        mult = 1.0
    if mult <= 0:
        mult = 1.0
    try:
        shares = abs(float(qty))
    except (TypeError, ValueError):
        return None, ""
    kind = str(order_type or "LMT").upper()
    if kind == "MKT":
        try:
            basis = float(last or 0)
        except (TypeError, ValueError):
            basis = 0.0
        if basis <= 0 or shares <= 0:
            return None, "市价，暂无现价，预计金额待行情"
        amount = shares * basis * mult
        return amount, f"{format_money(amount)}（按现价 {basis:.2f} 估算）"
    try:
        limit = float(price or 0)
    except (TypeError, ValueError):
        return None, ""
    if shares <= 0 or limit <= 0:
        return None, ""
    amount = shares * limit * mult
    return amount, format_money(amount)


def price_basis_zh(extra: dict | None, limit_price: float) -> str:
    """百分比或「下浮/上浮」句子要写出算出来的限价、基准价和时间。没有这种句子就返回空。"""
    data = extra or {}
    explicit = str(data.get("price_basis_zh") or "").strip()
    if explicit:
        return explicit
    sentence = str(data.get("sentence") or "")
    if not any(token in sentence for token in ("%", "％", "下浮", "上浮", "百分比")):
        return ""
    parts = [f"算出的限价 {float(limit_price):.2f}"]
    ref = str(data.get("reference_zh") or "").strip()
    if ref:
        parts.append(ref)
    else:
        raw = data.get("reference_price")
        try:
            basis = float(raw)
        except (TypeError, ValueError):
            basis = 0.0
        if basis > 0:
            parts.append(f"基准价 {basis:.4f}".rstrip("0").rstrip("."))
    quote = data.get("quote") or {}
    when = str(quote.get("ts") or "") if isinstance(quote, dict) else ""
    if when:
        parts.append(f"基准时间 {when}")
    return "。".join(parts)


@dataclass
class OrderForm:
    symbol: str
    side: str
    qty: float
    order_type: str
    price: float
    draft_id: str
    ack_over_limit: bool
    ack_warnings: bool


def parse_order_form(data: dict | None) -> tuple[OrderForm | None, str]:
    raw = data or {}
    symbol = str(raw.get("symbol") or "").strip().upper()
    if not _SYMBOL.fullmatch(symbol):
        return None, "标的要填美股代码，例如 AAPL"
    side_raw = str(raw.get("side") or "").strip().upper()
    side = {
        "BUY": "BUY",
        "SELL": "SELL",
        "买": "BUY",
        "买入": "BUY",
        "卖": "SELL",
        "卖出": "SELL",
    }.get(side_raw, "")
    if side_raw in {"买", "买入", "卖", "卖出"}:
        side = {"买": "BUY", "买入": "BUY", "卖": "SELL", "卖出": "SELL"}[side_raw]
    if not side:
        return None, "方向要选买或卖"
    try:
        qty = float(raw.get("qty"))
    except (TypeError, ValueError):
        return None, "数量要填数字"
    if qty <= 0:
        return None, "数量要大于 0"
    type_raw = str(raw.get("order_type") or "LMT").strip().upper()
    order_type = {
        "LMT": "LMT",
        "LIMIT": "LMT",
        "限价": "LMT",
        "MKT": "MKT",
        "MARKET": "MKT",
        "市价": "MKT",
    }.get(type_raw, "")
    if type_raw in {"限价", "市价"}:
        order_type = {"限价": "LMT", "市价": "MKT"}[type_raw]
    if not order_type:
        return None, "订单类型只支持限价或市价"
    price = 0.0
    if order_type == "LMT":
        token = raw.get("price")
        if token in (None, ""):
            token = raw.get("limit_price")
        try:
            price = float(token)
        except (TypeError, ValueError):
            return None, "限价要填数字"
        if price <= 0:
            return None, "限价要大于 0"
    draft_id = str(raw.get("draft_id") or "").strip()
    ack_over = str(raw.get("ack_over_limit") or "").strip().lower() in {"1", "true", "on", "yes"}
    ack_warn = str(raw.get("ack_warnings") or "").strip().lower() in {"1", "true", "on", "yes"}
    return OrderForm(symbol, side, qty, order_type, price, draft_id, ack_over, ack_warn), ""
