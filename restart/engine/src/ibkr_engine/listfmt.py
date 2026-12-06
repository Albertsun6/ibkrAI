"""列表页共用的数字、成本和新鲜度。服务端渲染与列配置都走这里。"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HKT = ZoneInfo("Asia/Hong_Kong")
# reqPnLSingle 超过这个秒数没更新，格子变灰。
PNL_SINGLE_STALE_SEC = 300.0


def cost_amount(avg_cost: float, qty: float) -> float:
    """成本金额（带符号，#118 峰哥 2026-10-05 定）= |IB averageCost × 数量|，空头为负。

    averageCost 已含佣金。期权的 averageCost 在 IB 里已经乘过乘数，这里不能再乘。
    空头记负数，这样每一行和合计都满足 市值 − 总成本 = 未实现盈亏。
    盈亏百分比的分母仍用 |成本|（见 cost_abs）。
    """
    total = abs(float(avg_cost or 0.0) * float(qty or 0.0))
    return -total if float(qty or 0.0) < 0 else total


def cost_abs(avg_cost: float, qty: float) -> float:
    """|averageCost × 数量|：盈亏百分比的分母。"""
    return abs(float(avg_cost or 0.0) * float(qty or 0.0))


def parse_ts(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    try:
        ts = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def is_fresh(stamp: str | None, now: datetime | None = None, limit: float = PNL_SINGLE_STALE_SEC) -> bool:
    ts = parse_ts(stamp)
    if ts is None:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return (current - ts).total_seconds() <= limit


def hkt_phrase(stamp: str | None) -> str:
    ts = parse_ts(stamp)
    if ts is None:
        return "更新于 —"
    return "更新于 " + ts.astimezone(HKT).strftime("%H:%M:%S") + " HKT"


def format_qty_display(qty: float) -> str:
    """只留整数，直接截断，不四舍五入。3.5761 → 3，3023.909 → 3,023。"""
    try:
        number = float(qty)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    whole = math.trunc(number)
    return f"{whole:,}"


def format_qty_full(qty: float) -> str:
    try:
        number = float(qty)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    text = f"{round(number, 8):.8f}".rstrip("0").rstrip(".")
    return text or "0"


# 截断显示：先按 8 位小数取整理掉浮点尾巴（121.8 × 100 = 12180.000000000002 算精确），
# 再直接去掉小数部分，不四舍五入。浏览器端 list-table.js 的 truncParts 用同一口径（toFixed(8)）。
TRUNC_CLEAN_DIGITS = 8


def trunc_parts(value) -> tuple[str, str, bool]:
    """返回 (显示文字, 精确值文字, 是否截掉了小数)。

    3023.909 → ("3,023", "3023.909", True)；12180.0 → ("12,180", "12180", False)；
    -12.7 → ("-12", "-12.7", True)；-0.4 → ("0", "-0.4", True)。
    截断后整数是 0 时显示「0」，不显示红色「-0」；虚线和悬停精确值仍在。
    空值 / 非数字 → ("—", "", False)。
    """
    if value is None or value == "":
        return "—", "", False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—", "", False
    if not math.isfinite(number):
        return "—", "", False
    clean = float(f"{number:.{TRUNC_CLEAN_DIGITS}f}")
    whole = math.trunc(clean)
    cut = clean != whole
    # 不足 1 的亏损截成 0 后不再带负号，避免红字「-0」。精确值仍在悬停里。
    if whole == 0:
        shown = "0"
    else:
        sign = "-" if clean < 0 else ""
        shown = f"{sign}{abs(whole):,}"
    exact = f"{clean:.{TRUNC_CLEAN_DIGITS}f}".rstrip("0").rstrip(".")
    if exact in {"", "-0"}:
        exact = "0"
    return shown, exact, cut


def format_money(value: float | None, digits: int = 2) -> str:
    if value is None or value == "":
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    return f"{number:,.{digits}f}"


def format_pct(fraction: float | None, digits: int = 2) -> str:
    """fraction 是 0.0556 这种小数，显示成百分数。"""
    if fraction is None or fraction == "":
        return "—"
    try:
        number = float(fraction)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    return f"{number * 100:.{digits}f}%"


def num_attr(value) -> str:
    if value is None or value == "":
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    return f"{number:.10g}"


def pnl_css(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number) or number == 0:
        return ""
    return "pnl-up" if number > 0 else "pnl-down"


def daily_pnl_fraction(daily: float | None, market_value: float | None) -> float | None:
    """当日盈亏 ÷ (市值 − 当日盈亏)，和账户当日百分比同一口径。"""
    if daily is None or market_value is None:
        return None
    try:
        d = float(daily)
        mv = float(market_value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(d) or not math.isfinite(mv):
        return None
    base = mv - d
    if abs(base) <= 1e-9:
        return None
    return d / base
