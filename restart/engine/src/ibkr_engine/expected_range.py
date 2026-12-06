"""今日预期范围。

标的的期权隐含波动率（IV）是期权市场对未来波动的报价，不是对明天收盘价的预测。
把年化 IV 换成一个交易日的标准差：

    日 σ = 价格 × IV ÷ √252

252 是美股一年大约的交易日数。价格用昨收（IB tick 9 / Quote.close），
全日固定，现价才能走到区间边上或外面。现价不用来当圆心。

IV 来自 IB generic tick 106，tickPrice 类型 24（OPTION_IMPLIED_VOL）。
官方这一档是小数：0.316 表示 31.6%。大于 5 的数当成百分数再除以 100
（31.6 → 0.316）。0、负数、空、非数字都当成没有。

展示取整：昨收 ≥ 100 美元取整数（台积电 477.42、IV 0.316 → ±1σ 468–487、±2σ 458–496），
否则保留两位小数。着色看的是未取整的 ±1σ 边界。
"""

from __future__ import annotations

import math
from typing import Any

TRADING_DAYS = 252
SQRT_TRADING_DAYS = math.sqrt(TRADING_DAYS)
# 还在 ±1σ 里面、但离边界不到 0.2 个日 σ，算「靠近边缘」。
NEAR_EDGE_FRACTION = 0.2
# IB tick 24 是小数。比这更大的当成「31.6」这种百分数。
IV_AS_PERCENT_ABOVE = 5.0
ANCHOR = "prev_close"

HINT = "期权市场对今日波动的预期，不是预测。财报前会变宽。盘前 IV 可能是旧的。以昨收为中心。"
MISSING = "—"


def _positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def normalize_iv(value: Any) -> float | None:
    """隐含波动率换成小数。没有、0、非法都返回 None。"""
    number = _positive(value)
    if number is None:
        return None
    if number > IV_AS_PERCENT_ABOVE:
        number = number / 100.0
    if number <= 0 or number > IV_AS_PERCENT_ABOVE:
        return None
    return number


def daily_sigma(price: Any, iv: Any) -> float | None:
    """日 σ = 价格 × IV ÷ √252。价格或 IV 无效时返回 None。"""
    px = _positive(price)
    vol = normalize_iv(iv)
    if px is None or vol is None:
        return None
    return px * vol / SQRT_TRADING_DAYS


def format_level(anchor: float, value: float) -> str:
    if anchor >= 100:
        return str(int(round(value)))
    if anchor >= 1:
        return f"{value:.2f}"
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def classify_zone(current: Any, anchor: float, sigma: float) -> str:
    """现价相对 ±1σ 的位置。没有现价返回空字符串（区间仍可显示）。"""
    px = _positive(current)
    if px is None or sigma <= 0:
        return ""
    high = anchor + sigma
    low = anchor - sigma
    if px > high:
        return "out_high"
    if px < low:
        return "out_low"
    margin = NEAR_EDGE_FRACTION * sigma
    if px >= high - margin:
        return "near_high"
    if px <= low + margin:
        return "near_low"
    return "inside"


def _empty() -> dict[str, Any]:
    return {
        "ok": False,
        "anchor": ANCHOR,
        "anchor_price": None,
        "iv": None,
        "sigma": None,
        "low1": None,
        "high1": None,
        "low2": None,
        "high2": None,
        "text": MISSING,
        "text1": MISSING,
        "text2": MISSING,
        "zone": "",
        "hint": HINT,
        "title": "没有可用的隐含波动率或昨收。" + HINT,
    }


def range_view(price: Any, iv: Any, current: Any = None) -> dict[str, Any]:
    """以昨收为圆心的 ±1σ / ±2σ。price 必须是昨收，不是现价。"""
    anchor = _positive(price)
    vol = normalize_iv(iv)
    sigma = daily_sigma(anchor, vol)
    if anchor is None or vol is None or sigma is None:
        return _empty()
    low1, high1 = anchor - sigma, anchor + sigma
    low2, high2 = anchor - 2 * sigma, anchor + 2 * sigma
    text1 = f"{format_level(anchor, low1)}–{format_level(anchor, high1)}"
    text2 = f"{format_level(anchor, low2)}–{format_level(anchor, high2)}"
    title = f"±1σ {text1}（≈68%）· ±2σ {text2}（≈95%）。{HINT}"
    return {
        "ok": True,
        "anchor": ANCHOR,
        "anchor_price": anchor,
        "iv": vol,
        "sigma": sigma,
        "low1": low1,
        "high1": high1,
        "low2": low2,
        "high2": high2,
        "text": text1,
        "text1": text1,
        "text2": text2,
        "zone": classify_zone(current, anchor, sigma),
        "hint": HINT,
        "title": title,
    }


def chart_bands(view: dict[str, Any] | None) -> dict[str, float] | None:
    if not view or not view.get("ok"):
        return None
    return {"low1": view["low1"], "high1": view["high1"], "low2": view["low2"], "high2": view["high2"]}


def _field(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def underlying_spot(sec_type: str, market_price: Any, quote: Any, stock_market_price: Any = None) -> float | None:
    """期权行用标的现价，不用权利金。正股优先用持仓市价，没有再用行情最新价。"""
    last = _positive(_field(quote, "last"))
    if (sec_type or "") == "OPT":
        return last or _positive(stock_market_price)
    return _positive(market_price) or last


def position_range_fields(
    sec_type: str,
    market_price: Any,
    quote: Any,
    stock_market_price: Any = None,
) -> dict[str, Any]:
    """列表行上的四个字段。区间一律用标的的昨收和标的 IV。"""
    view = range_view(
        _field(quote, "close"),
        _field(quote, "implied_vol"),
        underlying_spot(sec_type, market_price, quote, stock_market_price),
    )
    return {
        "day_range": view["text"],
        "day_range_high": view["high1"],
        "day_range_title": view["title"],
        "day_range_zone": view["zone"],
    }


def quote_range_fields(quote: Any) -> dict[str, Any]:
    """选股 / 关注没有持仓价，现价用行情最新价，圆心仍是昨收。"""
    return position_range_fields("STK", None, quote, None)
