"""报告页「导出 HTML」：把当前筛选下的 build_subbook_report 结果渲染成单个离线文件。

只排版、不重算：各表与顶栏直接取报告引擎的字段，文件内的 CSV 按钮内嵌同一份面板 CSV。
只取下面用到的字段，不把整个报告写进文件（里面有查询编号、成交编号、净值等不该外发的内容）。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader

from ibkr_engine import features
from ibkr_engine.listfmt import HKT
from ibkr_engine.trader_daily_reports import export_daily_csv
from ibkr_engine.trader_reports import export_positions_csv
from ibkr_engine.web.http_helpers import strip_owner_columns

_ENV = Environment(loader=FileSystemLoader(str(Path(__file__).parent / "templates")), autoescape=True)


def _num(v: Any, signed: bool = False) -> str:
    if v is None:
        return "--"
    n = float(v)
    if abs(n) < 0.005:
        return "0.00"
    return f"{n:+,.2f}" if signed else f"{n:,.2f}"


def _pct(v: Any, signed: bool = False) -> str:
    if v is None:
        return "--"
    return f"{_num(v, True)}%" if signed else f"{float(v):.1f}%"


def _qty(v: Any) -> str:
    s = f"{float(v or 0.0):,.6f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


def _cls(v: Any) -> str:
    n = float(v or 0.0)
    return "up" if n >= 0.005 else ("down" if n <= -0.005 else "muted")


_ENV.filters.update(num=_num, pct=_pct, qty=_qty, cls=_cls)


def _chart(days: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """按日盈亏图的坐标（days 按日期升序）。"""
    w, h, left, right, top, bottom = 1220, 152, 78, 18, 14, 24
    vals = [float(d[key]) for d in days]
    hi, lo = max([0.0, *vals]), min([0.0, *vals])
    if hi - lo < 1e-6:
        hi, lo = 1.0, -1.0
    step = (w - left - right) / max(1, len(days))

    def y_of(v: float) -> float:
        return round(top + (hi - v) / (hi - lo) * (h - top - bottom), 1)

    y0 = y_of(0.0)
    label_every = max(1, -(-len(days) // 8))
    points = []
    for i, (d, v) in enumerate(zip(days, vals)):
        y = y_of(v)
        points.append(
            {
                "day": d,
                "x": round(left + (i + 0.5) * step, 1),
                "y": y,
                "bar_y": min(y, y0),
                "bar_h": round(max(2.0, abs(y - y0)), 1),
                "cls": _cls(v),
                "label": d["trade_date"][5:] if i % label_every == 0 else "",
            }
        )
    ticks = [(v, _num(v, True)) for v in (max(vals, default=0.0), min(vals, default=0.0)) if abs(v) >= 0.005 and v in (hi, lo)]
    return {
        "w": w, "h": h, "left": left, "right": w - right, "y0": y0,
        "bar_w": round(max(3.0, min(28.0, step * 0.58)), 1),
        "points": points,
        "ticks": [{"y": max(top + 8, min(h - bottom, y_of(v) + 4)), "text": t} for v, t in ticks],
    }


def _csv_href(text: str) -> str:
    return "data:text/csv;charset=utf-8," + quote(text)


def export_report_html(report: dict[str, Any], *, now: datetime | None = None) -> str:
    """当前归属 / 日期 / 代码筛选下的离线 HTML 报告。"""
    tid = str(report.get("active_trader") or "all")
    card = report["cards"][tid]
    lots = report["open_lots"]
    symbols = sorted(report["by_symbol"], key=lambda s: float(s["total_pnl_usd"]), reverse=True)
    days = report["by_day"]
    days_asc = sorted(days, key=lambda d: d["trade_date"])
    unrealized = float(report["open_summary"]["unrealized_pnl_usd"])
    realized = float(card["trade_net_pnl_usd"])
    lots_cost = sum(abs(float(x["market_value_usd"]) - float(x["unrealized_pnl_usd"])) for x in lots if x["market_value_usd"] is not None)
    return _ENV.get_template("report_export.html").render(
        scope=("全部归属" if features.on("owners") else "整个账户") if tid == "all" else card["name"],
        is_all=tid == "all" and features.on("owners"),
        start=report["start_date"],
        end=report["end_date"],
        symbol_filter=report.get("symbol_filter") or "",
        snapshot=(now or datetime.now(HKT)).astimezone(HKT).strftime("%Y-%m-%d %H:%M"),
        valuation_ok=report.get("valuation_available", True),
        card=card,
        realized=realized,
        unrealized=unrealized,
        total=realized + unrealized,
        lots=lots,
        lots_value=report["open_summary"]["market_value_usd"],
        no_fx=report["open_summary"]["no_fx_symbols"],
        lots_pct=unrealized / lots_cost * 100.0 if lots_cost > 0.01 else None,
        days=days,
        trips=sorted(report["round_trips"], key=lambda t: t["sort_ts"], reverse=True),
        day_total=report["daily_totals"],
        charts=[("cum", _chart(days_asc, "cum_net_pnl_usd")), ("daily", _chart(days_asc, "net_pnl_usd"))],
        symbols=symbols,
        symbol_total={
            k: sum(float(s[k]) for s in symbols)
            for k in ("closed_count", "borrow_fee_usd", "net_pnl_usd", "unrealized_pnl_usd", "total_pnl_usd")
        },
        daily_csv=_csv_href(export_daily_csv(report)),
        positions_csv=_csv_href(strip_owner_columns(export_positions_csv(report))),
        file_tag=f"{tid}-{report['start_date']}-{report['end_date']}",
        cutoff=report["cutoff_date"],
    )
