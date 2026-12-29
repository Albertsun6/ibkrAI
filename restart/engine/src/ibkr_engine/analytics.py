"""自存每日净值上的百分比、回撤、夏普。不访问 IBKR。"""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from typing import Iterable

from ibkr_engine.constants import GREEKS_INSUFFICIENT, NAV_INSUFFICIENT
from ibkr_engine.pnl_reports import compute_twr_series


def daily_pnl_pct(net_liquidation: float, daily_pnl: float) -> float | None:
    """当日盈亏 ÷ (净值 − 当日盈亏)，近似上一交易日净值。"""
    denom = float(net_liquidation) - float(daily_pnl)
    if abs(denom) < 1e-9:
        return None
    return float(daily_pnl) / denom


def parse_cushion(raw: float | None) -> float | None:
    """Cushion 可能是小数或百分数。>1 当作百分数。"""
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value > 1.0:
        return value / 100.0
    return value


def severity_band(highest_severity: str, cushion: float | None, yellow: float, orange: float, red: float) -> str:
    """E01：有 HighestSeverity 用它，否则按 Cushion 分黄/橙/红。"""
    text = (highest_severity or "").strip().lower()
    for name in ("red", "orange", "yellow"):
        if name in text:
            return name
    return cushion_level(cushion, yellow, orange, red)


def greeks_summary(positions: Iterable) -> dict:
    opts = [p for p in positions if getattr(p, "sec_type", "") == "OPT"]
    empty = {
        "ok": False,
        "label": GREEKS_INSUFFICIENT,
        "delta": None,
        "gamma": None,
        "theta": None,
        "vega": None,
    }
    if not opts:
        return empty
    have = [
        p
        for p in opts
        if any(getattr(p, name, None) is not None for name in ("delta", "gamma", "theta", "vega"))
    ]
    if not have:
        return empty

    def _acc(name: str) -> float | None:
        total = 0.0
        seen = False
        for pos in have:
            value = getattr(pos, name, None)
            if value is None:
                continue
            seen = True
            total += float(value) * float(pos.qty) * float(pos.multiplier or 100.0)
        return total if seen else None

    return {
        "ok": True,
        "label": "",
        "delta": _acc("delta"),
        "gamma": _acc("gamma"),
        "theta": _acc("theta"),
        "vega": _acc("vega"),
    }


def daily_report_markdown(
    *,
    day_et: str,
    pnl,
    positions: Iterable,
    executions: Iterable,
    history: dict,
) -> str:
    daily_pct = daily_pnl_pct(getattr(pnl, "net_liquidation", 0.0), getattr(pnl, "daily_pnl", 0.0))
    pct_txt = f"{daily_pct * 100:.2f}%" if daily_pct is not None else NAV_INSUFFICIENT
    dd = history.get("max_drawdown") or {}
    sh = history.get("sharpe") or {}
    cush_val = getattr(pnl, "cushion", None)
    cush_txt = format_cushion_pct(cush_val) if cush_val is not None else NAV_INSUFFICIENT
    dd_txt = f"{float(dd['pct']) * 100:.2f}%" if dd.get("ok") and dd.get("pct") is not None else NAV_INSUFFICIENT
    sh_txt = f"{float(sh['value']):.2f}" if sh.get("ok") and sh.get("value") is not None else NAV_INSUFFICIENT
    lines = [
        f"# 日报 {day_et}",
        "",
        f"- 净值：{getattr(pnl, 'net_liquidation', 0.0):,.2f}",
        f"- 当日盈亏：{getattr(pnl, 'daily_pnl', 0.0):,.2f}（{pct_txt}；口径：当日盈亏 ÷ (净值 − 当日盈亏)）",
        f"- 未实现：{getattr(pnl, 'unrealized_pnl', 0.0):,.2f} · 已实现：{getattr(pnl, 'realized_pnl', 0.0):,.2f}",
        f"- 距强平：{getattr(pnl, 'excess_liquidity', 0.0):,.2f}",
        f"- 初始 / 维持保证金：{getattr(pnl, 'init_margin', 0.0):,.2f} / {getattr(pnl, 'maint_margin', 0.0):,.2f}",
        f"- 保证金缓冲：{cush_txt}",
        f"- 最大回撤：{dd_txt}",
        f"- 夏普比率：{sh_txt}",
        "",
        "## 区间收益（金额 = ΔNAV − 出入金；百分比 = 日收益链式 TWR）",
        "",
    ]
    periods = history.get("periods") or {}
    for key, title in (
        ("week_1", "1 周"),
        ("month_1", "1 月"),
        ("month_3", "3 月"),
        ("ytd", "年初至今"),
        ("year_1", "1 年"),
        ("inception", "累计"),
    ):
        row = periods.get(key) or {}
        if row.get("ok"):
            pct = row.get("pct")
            pct_s = f"{pct * 100:.2f}%" if pct is not None else NAV_INSUFFICIENT
            lines.append(f"- {title}：{row.get('amount'):.2f}（{pct_s}）")
        else:
            lines.append(f"- {title}：{row.get('label') or NAV_INSUFFICIENT}")
    lines.extend(
        [
            "",
            "## 持仓",
            "",
        ]
    )
    pos_list = list(positions)
    if not pos_list:
        lines.append("（无）")
    else:
        for pos in pos_list:
            extra = ""
            if getattr(pos, "sec_type", "") == "OPT":
                extra = f" {pos.expiry} {pos.strike} {pos.right} ×{pos.multiplier}"
            mp = float(getattr(pos, "market_price", 0.0) or 0.0)
            mv = float(getattr(pos, "market_value", 0.0) or 0.0)
            up = float(getattr(pos, "unrealized_pnl", 0.0) or 0.0)
            qty_f = float(getattr(pos, "qty", 0.0) or 0.0)
            qty_s = str(int(round(qty_f))) if abs(qty_f - round(qty_f)) < 1e-9 else f"{qty_f:.4f}".rstrip("0").rstrip(".")
            lines.append(
                f"- {pos.symbol}{extra} qty={qty_s} last={mp:,.2f} "
                f"mv={mv:,.2f} upnl={up:+,.2f}"
            )
    lines.extend(["", "## 最近一个美股交易日成交", ""])
    ex_list = list(executions)
    if not ex_list:
        lines.append("（无）")
    else:
        for ex in ex_list:
            ex_q = float(getattr(ex, "qty", 0.0) or 0.0)
            ex_qs = str(int(round(ex_q))) if abs(ex_q - round(ex_q)) < 1e-9 else f"{ex_q:.4f}".rstrip("0").rstrip(".")
            ex_px = float(getattr(ex, "price", 0.0) or 0.0)
            lines.append(f"- {ex.symbol} {ex.side} {ex_qs}@{ex_px:,.2f} id={ex.exec_id}")
    lines.extend(["", "本文件只存在本地，不会自动发送。", ""])
    return "\n".join(lines)


def format_cushion_pct(value: float) -> str:
    """0.05 → 5%，0.025 → 2.5%，0.0125 → 1.25%。"""
    text = f"{float(value) * 100:.2f}".rstrip("0").rstrip(".")
    return (text or "0") + "%"


def cushion_threshold_phrase(yellow: float, orange: float, red: float) -> str:
    """面板上那句阈值。数字来自配置，不写死。"""
    return (
        f"Cushion 阈值黄 {format_cushion_pct(yellow)}"
        f" / 橙 {format_cushion_pct(orange)}"
        f" / 红 {format_cushion_pct(red)}"
    )


def cushion_level(cushion: float | None, yellow: float, orange: float, red: float) -> str:
    if cushion is None:
        return "unknown"
    if cushion <= red:
        return "red"
    if cushion <= orange:
        return "orange"
    if cushion <= yellow:
        return "yellow"
    return "ok"


def _nav_on_or_after(rows: list[tuple[date, float]], start: date) -> tuple[date, float] | None:
    for day, nav in rows:
        if day >= start and nav > 0:
            return day, nav
    return None


def _twr(series: list[tuple[date, float]], flows: dict[date, float], first_day: date, last_day: date) -> dict:
    """和报告页同一套收益率、回撤、夏普算法：以 first_day 的净值为起点，剔除之后的出入金。"""
    return compute_twr_series(series, list(flows.items()), first_day + timedelta(days=1), last_day)


def period_change(
    rows: Iterable[tuple[date, float]],
    *,
    start: date | None,
    end: date | None = None,
    flows: Iterable[tuple[date, float]] | None = None,
) -> dict:
    series = [(d, float(n)) for d, n in rows if n > 0]
    series.sort(key=lambda x: x[0])
    flow_map = {d: float(a) for d, a in (flows or [])}
    if len(series) < 2:
        return {"ok": False, "label": NAV_INSUFFICIENT, "amount": None, "pct": None}
    last_day, last_nav = series[-1]
    if end is not None and last_day > end:
        earlier = [(d, n) for d, n in series if d <= end]
        if len(earlier) < 2:
            return {"ok": False, "label": NAV_INSUFFICIENT, "amount": None, "pct": None}
        last_day, last_nav = earlier[-1]
        series = earlier
    if start is None:
        first_day, first_nav = series[0]
    else:
        found = _nav_on_or_after(series, start)
        if found is None:
            return {"ok": False, "label": NAV_INSUFFICIENT, "amount": None, "pct": None}
        first_day, first_nav = found
    if first_day >= last_day or first_nav <= 0:
        return {"ok": False, "label": NAV_INSUFFICIENT, "amount": None, "pct": None}
    window = [(d, n) for d, n in series if first_day <= d <= last_day]
    if len(window) < 2:
        return {"ok": False, "label": NAV_INSUFFICIENT, "amount": None, "pct": None}
    net_flow = sum(a for d, a in flow_map.items() if first_day < d <= last_day)
    amount = last_nav - first_nav - net_flow
    pct = _twr(series, flow_map, first_day, last_day)["period_twr"]
    return {
        "ok": True,
        "label": "",
        "amount": amount,
        "pct": pct,
        "net_flow": net_flow,
        "method": "twr_ex_cash",
        "from_day": first_day.isoformat(),
        "to_day": last_day.isoformat(),
        "from_nav": first_nav,
        "to_nav": last_nav,
    }


def week_start(today: date) -> date:
    return today - timedelta(days=today.weekday())


def add_months(day: date, months: int) -> date:
    y = day.year + (day.month - 1 + months) // 12
    m = (day.month - 1 + months) % 12 + 1
    return date(y, m, min(day.day, monthrange(y, m)[1]))


def historical_periods(
    rows: Iterable[tuple[date, float]],
    today: date,
    flows: Iterable[tuple[date, float]] | None = None,
) -> dict:
    series = list(rows)
    week = period_change(series, start=today - timedelta(days=7), flows=flows)
    month_1 = period_change(series, start=add_months(today, -1), flows=flows)
    month_3 = period_change(series, start=add_months(today, -3), flows=flows)
    ytd = period_change(series, start=date(today.year, 1, 1), flows=flows)
    year_1 = period_change(series, start=add_months(today, -12), flows=flows)
    inception = period_change(series, start=None, flows=flows)
    return {
        "week": week,
        "week_1": week,
        "month": month_1,
        "month_1": month_1,
        "month_3": month_3,
        "year": ytd,
        "ytd": ytd,
        "year_1": year_1,
        "inception": inception,
    }


def _whole_history(rows: Iterable[tuple[date, float]], flows: Iterable[tuple[date, float]] | None) -> dict | None:
    series = sorted((d, float(n)) for d, n in rows if n > 0)
    if len(series) < 2:
        return None
    return _twr(series, {d: float(a) for d, a in (flows or [])}, series[0][0], series[-1][0])


def max_drawdown(rows: Iterable[tuple[date, float]], flows: Iterable[tuple[date, float]] | None = None) -> dict:
    twr = _whole_history(rows, flows)
    if twr is None or twr["max_drawdown"] is None:
        return {"ok": False, "label": NAV_INSUFFICIENT, "pct": None}
    return {"ok": True, "label": "", "pct": twr["max_drawdown"]}


def sharpe_ratio(rows: Iterable[tuple[date, float]], flows: Iterable[tuple[date, float]] | None = None) -> dict:
    twr = _whole_history(rows, flows)
    if twr is None or twr["sharpe"] is None:
        return {"ok": False, "label": NAV_INSUFFICIENT, "value": None}
    return {"ok": True, "label": "", "value": twr["sharpe"]}


def nav_svg_points(rows: Iterable[tuple[date, float]], *, width: int = 240, height: int = 48) -> str:
    series = [(d, float(n)) for d, n in sorted(rows, key=lambda x: x[0]) if n > 0]
    if len(series) < 2:
        return ""
    lo = min(n for _, n in series)
    hi = max(n for _, n in series)
    span = hi - lo if hi > lo else 1.0
    n = len(series)
    pts = []
    for i, (_, nav) in enumerate(series):
        x = 0 if n == 1 else i * (width - 2) / (n - 1)
        y = height - 2 - ((nav - lo) / span) * (height - 4)
        pts.append(f"{x:.1f},{y:.1f}")
    return " ".join(pts)
