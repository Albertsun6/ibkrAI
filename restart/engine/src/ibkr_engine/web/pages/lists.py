"""统一列表：列配置只在这里定义。

模板用这里生成的 HTML 做首屏。同一份列配置以 JSON 嵌进页面，
panel-render.js / list-table.js 实时更新时读这份配置，不再各写一套列。
"""

from __future__ import annotations

import json
import math
from contextvars import ContextVar
from datetime import date, datetime
from html import escape
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from markupsafe import Markup

from ibkr_engine.list_layout import (
    CONFIGURABLE_PAGES,
    default_layout,
    normalize_layout,
    visible_columns,
)

from ibkr_engine.company_names import cached_company_names
from ibkr_engine.expected_range import HINT as RANGE_HINT
from ibkr_engine.expected_range import MISSING as RANGE_MISSING
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine.web.pages.watchlist_view import render_watchlist_table, watch_star_html
from ibkr_engine.list_metrics import MISSING, format_ratio, format_signed_pct, format_yield_pct
from ibkr_engine.listfmt import (
    cost_amount,
    format_money,
    format_pct,
    num_attr,
    pnl_css,
    trunc_parts,
)
from ibkr_engine.quote_display import CLOSED_STALE_HINT, DAILY_PNL_PCT_TITLE, DAILY_PNL_TITLE

STALE_HINT = "超过 5 分钟或未收到每秒盈亏"
_closed_hint: ContextVar[str] = ContextVar("closed_hint", default="")
ET = ZoneInfo("America/New_York")
# 和引擎期权到期提醒同一窗口：3 天内用警告色，只改颜色。
DTE_SOON_DAYS = 3


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def eastern_today(now: datetime | None = None) -> date:
    moment = now or datetime.now(ET)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ET)
    return moment.astimezone(ET).date()


def parse_expiry(value: Any) -> date | None:
    """到期日。接受 2026-10-16，也接受 IB 的 20261016。"""
    text = str(value or "").strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    if len(text) >= 8 and text[:8].isdigit():
        try:
            return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
        except ValueError:
            return None
    return None


def days_to_expiry(expiry: Any, today: date | None = None) -> int | None:
    """到期日减美东今天。到期当天是 0，已过期是负数。"""
    exp = parse_expiry(expiry)
    if exp is None:
        return None
    return (exp - (today or eastern_today())).days


def _is_option(row: dict | None) -> bool:
    return str((row or {}).get("sec_type") or "").upper() == "OPT"


def _multiplier(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def format_multiplier(value: Any) -> str:
    number = _multiplier(value)
    if number is None:
        return ""
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:g}"


def _strike_text(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number) or number == 0:
        return ""
    return f"{number:g}"


def _right_letter(value: Any) -> str:
    right = str(value or "").strip().upper()
    if right in {"C", "CALL"}:
        return "C"
    if right in {"P", "PUT"}:
        return "P"
    return ""


def option_label(row: dict | None, today: date | None = None) -> str:
    """期权产品名（#118，峰哥 2026-10-05 定）：OCC 风格短写，不带中文，如 NOK 10-9 11C、AAPL 10-16 182.5P。

    月、日不补 0；行权价去掉末尾的 .0；C = 看涨，P = 看跌。到期年不是美东今年时前面加两位年份：TSLA 27-1-15 400C。
    """
    if not _is_option(row):
        return ""
    row = row or {}
    symbol = str(row.get("symbol") or "").strip()
    exp = parse_expiry(row.get("expiry"))
    base = today or eastern_today()
    date_text = ""
    if exp is not None:
        year = f"{exp.year % 100:02d}-" if exp.year != base.year else ""
        date_text = f"{year}{exp.month}-{exp.day}"
    contract = _strike_text(row.get("strike")) + _right_letter(row.get("right"))
    bits = [symbol, date_text, contract]
    return " ".join(bit for bit in bits if bit)


def raw_option_code(row: dict | None) -> str:
    row = row or {}
    return str(row.get("local_symbol") or row.get("contract_label") or "").strip()


def option_avg_parts(row: dict) -> tuple[str, str, Any]:
    """每股均价、悬停文案、排序用的数值。乘数缺失时不除，文案说明显示的是每张成本。"""
    cost = row.get("avg_cost")
    if cost is None or cost == "":
        return "—", "", None
    try:
        number = float(cost)
    except (TypeError, ValueError):
        return "—", "", None
    if not math.isfinite(number):
        return "—", "", None
    mult = _multiplier(row.get("multiplier"))
    if mult is None:
        return format_money(number), "乘数未确认，显示的是每张成本", number
    per = number / mult
    tip = f"每张成本 {format_money(number)}，乘数 {format_multiplier(mult)}"
    return format_money(per), tip, per


def _greek_parts(row: dict, key: str) -> tuple[str, Any]:
    """期权 Greek。正股、空值都是 —。"""
    if not _is_option(row):
        return "—", ""
    value = row.get(key)
    if value is None or value == "":
        return "—", ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—", ""
    if not math.isfinite(number):
        return "—", ""
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        text = "0"
    return text, number


def _option_only_parts(row: dict, key: str, type_: str) -> tuple[str, Any]:
    if not _is_option(row):
        return "—", ""
    if type_ == "contract":
        text = " ".join(
            bit
            for bit in (
                str(row.get("expiry") or "")[:10],
                _strike_text(row.get("strike")),
                str(row.get("right") or "").upper(),
            )
            if bit
        )
        return (text or "—"), text
    shown = format_multiplier(row.get(key))
    return (shown or "—"), row.get(key) if shown else ""


def _dte_parts(row: dict, today: date | None = None) -> tuple[str, Any, str]:
    """显示文字、排序值、附加 class。正股和没有到期日的行是 —。"""
    if not _is_option(row):
        return "—", "", ""
    days = days_to_expiry(row.get("expiry"), today)
    if days is None:
        return "—", "", ""
    if days < 0:
        extra = " dte-past"
        tip = "已过到期日（美东）"
    elif days <= DTE_SOON_DAYS:
        extra = " dte-soon"
        tip = "到期日当天（美东）" if days == 0 else "按美东日期计算"
    else:
        extra = ""
        tip = "按美东日期计算"
    return f'<span title="{esc(tip)}">{esc(days)}</span>', days, extra


def _col(
    key: str,
    label: str,
    type_: str,
    *,
    sort_type: str = "text",
    sort_key: str = "",
    align: str = "",
    abs_sort: bool = False,
    trunc: bool = False,
    default_hidden: bool = False,
    title: str = "",
    full: str = "",
) -> dict[str, str]:
    col = {
        "key": key,
        "label": label,
        "type": type_,
        "sort_type": sort_type,
        "sort_key": sort_key or key,
        "align": align,
    }
    # 有正负号的金额、涨跌百分比才多一档「按绝对值降序」。
    if abs_sort:
        col["abs_sort"] = "1"
    # #46 第 1–5 条：数量、成本金额、市值、未实现盈亏只显示整数部分（截断）。
    if trunc:
        col["trunc"] = "1"
    # 阶段 2 的列配置会读这个标记。本阶段英文列仍然画出来。
    if default_hidden:
        col["default_hidden"] = "1"
    if title:
        col["title"] = title
    if full and full != label:
        col["full"] = full
    return col


# 列表页列。汇总页 / 图表页 / 文档页不在这里。
LIST_COLUMNS: dict[str, list[dict[str, str]]] = {
    "positions": [
        _col("product", "产品", "product", sort_key="symbol"),
        _col(
            "days_to_expiry",
            "离到期天数",
            "dte",
            sort_type="num",
            align="num",
            title="按美东日期计算。到期当天为 0。正股显示 —。",
        ),
        _col("delta", "Delta", "greek", sort_type="num", align="num", default_hidden=True, title="期权行。正股显示 —。"),
        _col("gamma", "Gamma", "greek", sort_type="num", align="num", default_hidden=True, title="期权行。正股显示 —。"),
        _col("theta", "Theta", "greek", sort_type="num", align="num", default_hidden=True, title="期权行。正股显示 —。"),
        _col("vega", "Vega", "greek", sort_type="num", align="num", default_hidden=True, title="期权行。正股显示 —。"),
        _col("contract", "合约", "contract", sort_key="contract", default_hidden=True, full="到期 / 行权 / 方向"),
        _col("multiplier", "乘数", "multiplier", sort_type="num", align="num", default_hidden=True, title="期权行。正股显示 —。"),
        _col("qty", "持仓", "qty", sort_type="num", align="num", trunc=True),
        _col("avg_cost", "均价", "money", sort_type="num", align="num"),
        _col("cost_amount", "总成本", "money", sort_type="num", align="num", trunc=True, full="成本金额", title="空头为负数：每行和合计都是 市值 − 总成本 = 未实现盈亏。"),
        _col("market_price", "现价", "price", sort_type="num", align="num"),
        _col(
            "day_range",
            "今日范围",
            "day_range",
            sort_type="num",
            sort_key="day_range_high",
            align="num",
            title=RANGE_HINT,
        ),
        _col("market_value", "市值", "money_stale", sort_type="num", align="num", trunc=True),
        _col("unrealized_pnl", "盈亏", "pnl", sort_type="num", align="num", abs_sort=True, trunc=True, full="未实现盈亏"),
        _col("unrealized_pnl_pct", "盈亏%", "pct1", sort_type="num", align="num", abs_sort=True, full="未实现盈亏百分比"),
        _col(
            "daily_pnl_pct",
            "日涨跌%",
            "pct1_stale",
            sort_type="num",
            align="num",
            abs_sort=True,
            full="当日涨跌%",
            title=DAILY_PNL_PCT_TITLE,
        ),
        _col("daily_pnl", "当日盈亏", "pnl_stale", sort_type="num", align="num", abs_sort=True, title=DAILY_PNL_TITLE),
        _col("weight_pct", "占净值", "pct2", sort_type="num", align="num"),
    ],
    "options": [
        _col("product", "产品", "product_opt", sort_key="symbol"),
        _col("contract", "合约", "text", sort_key="contract", full="到期 / 行权 / 方向"),
        _col(
            "days_to_expiry",
            "离到期天数",
            "dte",
            sort_type="num",
            align="num",
            title="按美东日期计算。到期当天为 0。",
        ),
        _col("multiplier", "乘数", "text", sort_type="num", align="num"),
        _col("qty", "持仓", "qty", sort_type="num", align="num", trunc=True),
        _col("avg_cost", "均价", "money", sort_type="num", align="num"),
        _col("cost_amount", "总成本", "money", sort_type="num", align="num", trunc=True, full="成本金额", title="空头为负数：每行和合计都是 市值 − 总成本 = 未实现盈亏。"),
        _col("market_price", "现价", "price", sort_type="num", align="num"),
        _col("market_value", "市值", "money_stale", sort_type="num", align="num", trunc=True),
        _col("unrealized_pnl", "盈亏", "pnl", sort_type="num", align="num", abs_sort=True, trunc=True, full="未实现盈亏"),
        _col("unrealized_pnl_pct", "盈亏%", "pct1", sort_type="num", align="num", abs_sort=True, full="未实现盈亏百分比"),
        _col("daily_pnl", "当日盈亏", "pnl_stale", sort_type="num", align="num", abs_sort=True, title=DAILY_PNL_TITLE),
        _col("weight_pct", "占净值", "pct2", sort_type="num", align="num"),
    ],
    "orders": [
        _col("ib_order_id", "单号", "text", sort_type="num", align="num", full="IB 单号"),
        _col("symbol", "代码", "text"),
        _col("side", "方向", "text"),
        _col("qty", "数量", "num", sort_type="num", align="num"),
        _col("filled", "已成", "num", sort_type="num", align="num"),
        _col("limit_price", "限价", "money", sort_type="num", align="num"),
        _col("status", "状态", "text"),
        _col("source_zh", "来源", "text"),
        _col("match_zh", "草稿", "text", full="对应草稿"),
        _col("actions", "操作", "order_actions"),
    ],
    # 对齐 TWS Trades / Client Portal Trades 的列，表头用中文。
    "executions": [
        _col("time_hkt", "时间（香港）", "text", sort_key="time_sort"),
        _col("us_session", "美股交易日", "text"),
        _col("symbol", "代码", "text"),
        _col("side_zh", "方向", "text"),
        _col("qty", "数量", "num", sort_type="num", align="num"),
        _col("price", "成交价", "money", sort_type="num", align="num"),
        _col("proceeds", "金额", "pnl", sort_type="num", align="num"),
        _col("commission", "佣金", "money", sort_type="num", align="num"),
        _col("realized_pnl", "已实现盈亏", "pnl", sort_type="num", align="num"),
        _col("exchange", "交易所", "text"),
        _col("order_id_zh", "订单号", "text", sort_key="ib_order_id", sort_type="num"),
        _col("perm_id_zh", "permId", "text", sort_key="perm_id", sort_type="num"),
        _col("account", "账户", "text"),
        _col("source_zh", "来源", "text"),
    ],
    "drafts_done": [
        _col("state_zh", "状态", "text"),
        _col("symbol", "代码", "text"),
        _col("side", "方向", "text"),
        _col("qty", "数量", "num", sort_type="num", align="num"),
        _col("limit_price", "限价", "money", sort_type="num", align="num"),
        _col("reason", "理由", "text"),
    ],
    # 公司 / 总部 / CEO 各拆中英两列（#62）。英文三列 default_hidden 留给阶段 2，现在仍显示。
    "picks": [
        _col("bucket", "板块", "text"),
        _col("symbol", "代码", "text"),
        _col("name_zh", "名称", "text", full="公司名称"),
        _col("name_en", "英文名", "text", default_hidden=True),
        _col("headquarters_zh", "总部", "text", full="总部地址"),
        _col("headquarters", "总部（英文）", "text", default_hidden=True),
        _col("ceo_zh", "老板", "text", full="CEO"),
        _col("ceo_en", "老板（英文）", "text", default_hidden=True, full="CEO（英文）"),
        _col("pb", "市净率", "num", sort_type="num", align="num"),
        _col("dy", "股息率", "num", sort_type="num", align="num"),
        _col("r5", "5 日涨幅", "num", sort_type="num", align="num"),
        _col("r10", "10 日涨幅", "num", sort_type="num", align="num"),
        _col("r6m", "近半年", "num", sort_type="num", align="num"),
        _col("ytd", "年初至今涨幅", "num", sort_type="num", align="num"),
        _col("industry", "所属行业", "text"),
        _col("score", "流动性", "text", sort_type="num", align="num", full="流动性评分"),
        _col(
            "day_range",
            "今日范围",
            "day_range",
            sort_type="num",
            sort_key="day_range_high",
            align="num",
            default_hidden=True,
            title=RANGE_HINT,
        ),
    ],
    "names": [
        _col("symbol", "代码", "text"),
        _col("zh", "中文名", "text", sort_type="zh"),
        _col("en", "英文名", "text", full="英文全名"),
    ],
}

LIST_DEFAULT_SORT = {
    "positions": ("market_value", "desc"),
    "options": ("market_value", "desc"),
    "executions": ("time_sort", "desc"),
}

# 合计行要加总的列。未实现百分比不直接加总，用 合计未实现盈亏 / 合计成本金额。
TOTAL_KEYS = ("market_value", "cost_amount", "unrealized_pnl", "daily_pnl", "weight_pct")
TOTAL_LABEL = "合计"
TOTAL_LABEL_WITH_OPTIONS = "合计（含期权）"

# build_lists 期间：可配置页的「当前要画出来的列」。没有时用默认（选股藏英文三列）。
_visible: ContextVar[dict[str, list[dict]] | None] = ContextVar("list_visible_columns", default=None)
# 同一轮渲染里的持仓册：代码 -> {shares, options}。选股 / 峰哥关注 / 名称对照用来画绿点。
_holdings: ContextVar[dict[str, dict] | None] = ContextVar("list_holdings", default=None)
_watched: ContextVar[frozenset[str] | None] = ContextVar("panel_watched", default=None)


def columns_for(page_id: str) -> list[dict]:
    active = _visible.get()
    if active and page_id in active:
        return active[page_id]
    cols = LIST_COLUMNS[page_id]
    if page_id in CONFIGURABLE_PAGES:
        return visible_columns(cols, default_layout(cols))
    return cols


def columns_json(layouts: dict | None = None) -> str:
    """columns 是当前要画的列（已按顺序、已去掉隐藏）。catalog 是全部列，给「配置列」菜单。"""
    payload = {}
    stored = layouts or {}
    for page_id, cols in LIST_COLUMNS.items():
        default = LIST_DEFAULT_SORT.get(page_id)
        shown = cols
        entry: dict[str, Any] = {
            "default_sort": {"key": default[0], "dir": default[1]} if default else None,
            "totals": page_id in {"positions", "options"},
        }
        if page_id in CONFIGURABLE_PAGES:
            layout = normalize_layout(cols, stored.get(page_id))
            shown = visible_columns(cols, layout)
            entry["catalog"] = cols
            entry["layout"] = layout
            entry["default_layout"] = default_layout(cols)
        entry["columns"] = shown
        payload[page_id] = entry
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")


def sort_rows(rows: list[dict], key: str, direction: str, value_type: str = "text") -> list[dict]:
    """空值排最后。合计行不参与排序，固定在最底部。

    direction 为 abs 时按绝对值从大到小，正负号不参与先后。
    """
    data = [row for row in rows if not row.get("is_total")]
    totals = [row for row in rows if row.get("is_total")]
    sign = -1 if direction == "desc" else 1
    abs_mode = direction == "abs"

    def sort_key(row: dict):
        value = row.get(key)
        empty = _empty(value)
        if empty:
            return (1, 0, "")
        if value_type == "num":
            try:
                number = float(value)
            except (TypeError, ValueError):
                return (1, 0, "")
            if abs_mode:
                return (0, -abs(number), "")
            return (0, sign * number, "")
        return (0, 0, str(value))

    # 文字排序不能用 sign 乘字符串。分开排。
    if value_type == "num":
        ordered = sorted(data, key=sort_key)
    else:
        filled = [row for row in data if not _empty(row.get(key))]
        empty_rows = [row for row in data if _empty(row.get(key))]
        filled.sort(key=lambda row: str(row.get(key) or ""))
        if direction in {"desc", "abs"}:
            filled.reverse()
        ordered = filled + empty_rows
    return ordered + totals


def _empty(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return text in {"", "—", "-"}


_MONEY_KEYS = ("market_value", "cost_amount", "unrealized_pnl", "daily_pnl")


def _usd_rows(rows: list[dict]) -> list[dict]:
    """外币行换成美元再加总，和 list-table.js 的 usdRows 一致。"""
    out = []
    for row in rows:
        if "fx_to_usd" in row:
            rate, native = row["fx_to_usd"], dict(row, cost_amount=_row_cost(row))
            row = dict(native, **{k: float(native[k]) * rate if rate and native.get(k) not in (None, "") else None for k in _MONEY_KEYS})
        out.append(row)
    return out


def _hide_without_rate(total: dict[str, Any], rows: list[dict]) -> dict[str, Any]:
    if any("fx_to_usd" in row and not row["fx_to_usd"] for row in rows):
        total.update(dict.fromkeys((*_MONEY_KEYS, "unrealized_pnl_pct")))
    return total


def group_by_underlying(rows: list[dict]) -> list[dict]:
    """同一标的的正股和期权合成一组。组行上的金额是明细合计。"""
    buckets: dict[str, list[dict]] = {}
    order: list[str] = []
    for row in rows:
        if row.get("is_total"):
            continue
        symbol = str(row.get("symbol") or "")
        if symbol not in buckets:
            order.append(symbol)
            buckets[symbol] = []
        buckets[symbol].append(row)
    groups = []
    for symbol in order:
        children = buckets[symbol]
        usd = _usd_rows(children)
        cost = sum(c for c in (_row_cost(child) for child in usd) if c is not None)
        cost_base = sum(c for c in (_row_cost_abs(child) for child in usd) if c is not None)
        unreal = _sum_key(usd, "unrealized_pnl")
        groups.append(_hide_without_rate(
            {
                "kind": "group",
                "is_total": False,
                "symbol": symbol,
                "display_name": _group_name(children),
                "market_value": _sum_key(usd, "market_value"),
                "cost_amount": cost,
                "unrealized_pnl": unreal,
                "unrealized_pnl_pct": (unreal / cost_base) if cost_base > 1e-9 else None,
                "daily_pnl": _sum_optional(usd, "daily_pnl"),
                "weight_pct": _sum_optional(children, "weight_pct"),
                "market_value_stale": any(bool(child.get("market_value_stale")) for child in children),
                "daily_pnl_stale": any(bool(child.get("daily_pnl_stale")) for child in children),
                "children": children,
            },
            usd,
        ))
    return groups


def _group_name(children: list[dict]) -> str:
    for child in children:
        if child.get("sec_type") != "OPT" and child.get("display_name"):
            return str(child.get("display_name"))
    for child in children:
        if child.get("display_name"):
            return str(child.get("display_name"))
    return ""


def _sum_key(rows: list[dict], key: str) -> float:
    total = 0.0
    for row in rows:
        try:
            total += float(row.get(key) or 0.0)
        except (TypeError, ValueError):
            continue
    return total


def _sum_optional(rows: list[dict], key: str) -> float | None:
    seen = False
    total = 0.0
    for row in rows:
        value = row.get(key)
        if value is None or value == "":
            continue
        try:
            total += float(value)
        except (TypeError, ValueError):
            continue
        seen = True
    return total if seen else None


def _qty_sign(row: dict) -> float:
    try:
        return -1.0 if float(row.get("qty") or 0.0) < 0 else 1.0
    except (TypeError, ValueError):
        return 1.0


def _row_cost(row: dict) -> float | None:
    """成本金额（带符号，#118）：|averageCost × 数量|，空头为负，使 市值 − 总成本 = 盈亏。期权 averageCost 已含乘数。

    不管快照里的 cost_amount 是正是负，一律按数量的正负定符号。
    """
    value = row.get("cost_amount")
    try:
        if value is None or value == "":
            number = abs(float(row.get("avg_cost") or 0.0) * float(row.get("qty") or 0.0))
        else:
            number = abs(float(value))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return _qty_sign(row) * number


def _row_cost_abs(row: dict) -> float | None:
    """|成本|：盈亏百分比的分母，和改符号之前一样。"""
    cost = _row_cost(row)
    return None if cost is None else abs(cost)


def totals_row(rows: list[dict], label_options: bool = False) -> dict[str, Any]:
    """合计行。label_options=True 时：表里不列期权行，但合计含期权，标签写明。"""
    data = _usd_rows([row for row in rows if not row.get("is_total") and row.get("kind") != "group"])
    daily_values = [row.get("daily_pnl") for row in data]
    any_daily = any(value is not None and value != "" for value in daily_values)
    cost = sum(c for c in (_row_cost(row) for row in data) if c is not None)
    cost_base = sum(c for c in (_row_cost_abs(row) for row in data) if c is not None)
    unreal = _sum_key(data, "unrealized_pnl")
    has_option = any(row.get("sec_type") == "OPT" for row in data)
    return _hide_without_rate({
        "is_total": True,
        "symbol": "合计",
        "label": TOTAL_LABEL_WITH_OPTIONS if (label_options and has_option) else TOTAL_LABEL,
        "has_option": has_option,
        "display_name": "",
        "market_value": _sum_key(data, "market_value"),
        "cost_amount": cost,
        "unrealized_pnl": unreal,
        "unrealized_pnl_pct": (unreal / cost_base) if cost_base > 1e-9 else None,
        "daily_pnl": _sum_optional(data, "daily_pnl") if any_daily else None,
        "weight_pct": _sum_optional(data, "weight_pct"),
        "market_value_stale": any(bool(row.get("market_value_stale")) for row in data),
        "daily_pnl_stale": any(bool(row.get("daily_pnl_stale")) for row in data) or not any_daily,
    }, data)


def prepare_position_rows(rows: list[dict]) -> list[dict]:
    """首屏默认按市值从大到小。用户点过表头后由浏览器里的排序覆盖。"""
    flagged = []
    opt_symbols = {str(row.get("symbol") or "") for row in rows if row.get("sec_type") == "OPT"}
    for row in rows:
        item = dict(row)
        item["has_option"] = str(item.get("symbol") or "") in opt_symbols and item.get("sec_type") != "OPT"
        item["is_total"] = False
        signed = _row_cost(item)
        if signed is not None and not _empty(item.get("cost_amount")):
            item["cost_amount"] = signed  # #118 空头总成本为负
        flagged.append(item)
    return sort_rows(flagged, "market_value", "desc", "num")


GATEWAY_DOWN_ZH = "未连接 IB Gateway（周末或断开），暂无数据"


def _position_qty(row: dict) -> float:
    try:
        number = float(row.get("qty") or 0)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return number


def format_shares(qty: float) -> str:
    """悬停里的股数：整数不带小数，其余最多四位，去掉末尾的 0。"""
    if abs(qty - round(qty)) < 1e-9:
        return str(int(round(qty)))
    return f"{qty:.4f}".rstrip("0").rstrip(".")


def holding_book(positions: list[dict] | None) -> dict[str, dict]:
    """代码 -> {shares, contracts, has_stock, has_options}。

    正股、期权各自按代码把数量加总，空头是负数。只要有非零正股或非零期权，
    这一行就算已持仓，行底用同一种浅绿，不再区分只有期权还是只有正股。
    """
    shares: dict[str, float] = {}
    contracts: dict[str, float] = {}
    has_stock: set[str] = set()
    has_options: set[str] = set()
    for row in positions or []:
        if not isinstance(row, dict) or row.get("is_total"):
            continue
        sym = normalize_symbol(row.get("symbol"))
        if not sym:
            continue
        qty = _position_qty(row)
        if abs(qty) < 1e-9:
            continue
        if str(row.get("sec_type") or "STK").upper() == "OPT":
            contracts[sym] = contracts.get(sym, 0.0) + qty
            has_options.add(sym)
        else:
            shares[sym] = shares.get(sym, 0.0) + qty
            has_stock.add(sym)
    book: dict[str, dict] = {}
    for sym in has_stock | has_options:
        book[sym] = {
            "shares": shares.get(sym, 0.0) if sym in has_stock else 0.0,
            "contracts": contracts.get(sym, 0.0) if sym in has_options else 0.0,
            "has_stock": sym in has_stock,
            "has_options": sym in has_options,
        }
    return book


def held_lines(info: dict | None) -> list[str]:
    """悬停文案。建议口径，待峰哥定：正股、期权各一行，空头为负。"""
    if not info:
        return []
    lines: list[str] = []
    if info.get("has_stock"):
        lines.append(f"正股 {format_shares(float(info.get('shares') or 0))} 股")
    if info.get("has_options"):
        lines.append(f"期权 {format_shares(float(info.get('contracts') or 0))} 张")
    return lines


def held_summary(symbol: Any) -> str:
    book = _holdings.get() or {}
    sym = normalize_symbol(symbol)
    return "\n".join(held_lines(book.get(sym) if sym else None))


def _tip_attr(text: str) -> str:
    return "&#10;".join(esc(line) for line in str(text).split("\n"))


def _title_attr(text: str) -> str:
    if not text:
        return ""
    return f' title="{_tip_attr(text)}"'


def _row_class(base: str, symbol: Any) -> str:
    return base + (" is-held" if held_summary(symbol) else "")


def _watch_symbols(snap: dict) -> frozenset[str]:
    block = snap.get("watchlist") or {}
    if not isinstance(block, dict):
        return frozenset()
    found = []
    for raw in block.get("symbols") or []:
        text = str(raw or "").strip().upper()
        if text:
            found.append(text)
    return frozenset(found)


def _star_on(symbol: Any) -> bool:
    text = str(symbol or "").strip().upper().replace(" ", ".")
    return bool(text) and text in (_watched.get() or frozenset())


def _symbol_cell(symbol: Any, *, star: bool = False) -> str:
    summary = held_summary(symbol)
    inner = stock_link(symbol, esc(symbol), "", summary)
    if star:
        inner += watch_star_html(symbol, on=_star_on(symbol))
    return _attr_cell("symbol", "text", symbol, inner, "mono", summary or None)


def build_lists(snap: dict, picks: dict, names_path, layouts: dict | None = None) -> dict[str, Any]:
    down = (snap.get("status") or {}).get("connected") is False
    positions = prepare_position_rows(list(snap.get("positions") or []))
    stocks = [row for row in positions if row.get("sec_type") != "OPT"]
    options = [row for row in positions if row.get("sec_type") == "OPT"]
    stored = layouts or {}
    visible = {
        page: visible_columns(LIST_COLUMNS[page], normalize_layout(LIST_COLUMNS[page], stored.get(page)))
        for page in CONFIGURABLE_PAGES
    }
    token = _visible.set(visible)
    hold = _holdings.set(holding_book(list(snap.get("positions") or [])))
    watched = _watched.set(_watch_symbols(snap))
    hint = CLOSED_STALE_HINT if (snap.get("session") or {}).get("closed") else ""
    hint_token = _closed_hint.set(hint)
    try:
        return _build_lists_body(snap, picks, names_path, positions, stocks, options, down, stored)
    finally:
        _closed_hint.reset(hint_token)
        _watched.reset(watched)
        _holdings.reset(hold)
        _visible.reset(token)


def _build_lists_body(snap, picks, names_path, positions, stocks, options, down, stored) -> dict[str, Any]:
    return {
        "positions_stamp": _positions_stamp(snap),
        "positions_page_stamp": _positions_stamp(snap),
        "session_badge": Markup(_session_badge(snap.get("session") or {})),
        "positions_table": Markup(_positions_table(positions, positions, down=down)),
        "positions_rows_json": Markup(_json_script(positions)),
        "options_table": Markup(_options_table(options, down=down)),
        "orders_table": Markup(
            _simple_table(
                "orders",
                list(snap.get("open_orders") or []),
                table_id="orders-table",
                body_id="orders-body",
                empty=GATEWAY_DOWN_ZH if down else "没有观察到未成交单",
            )
        ),
        "executions_table": Markup(_executions_table(snap)),
        "fills_json": Markup(
            getattr(snap.get("fills"), "script_json", None) or _json_script(list(snap.get("fills") or []))
        ),
        "drafts_done_table": Markup(
            _simple_table(
                "drafts_done",
                list(snap.get("drafts_done_today") or []),
                table_id="draft-done-table",
                body_id="draft-done",
                empty="今天还没有已处理的草稿",
            )
        ),
        "picks_table": Markup(_picks_table(picks, snap.get("day_ranges"))),
        "watch_table": Markup(_watch_table(picks, snap.get("day_ranges"))),
        "names_table": Markup(_names_table(names_path)),
        "panel_watchlist_table": Markup(render_watchlist_table(snap.get("watchlist") or {})),
        "columns_json": Markup(columns_json(stored)),
        "picks_cells_json": Markup(_picks_cells_json(picks, snap.get("day_ranges"))),
        "toolbar_positions": Markup(list_toolbar("positions", snap.get("greeks"))),
        "toolbar_options": Markup(list_toolbar("options")),
        "toolbar_orders": Markup(list_toolbar("orders")),
        "toolbar_executions": Markup(list_toolbar("executions")),
        "toolbar_drafts_done": Markup(list_toolbar("drafts_done")),
        "toolbar_picks": Markup(list_toolbar("picks")),
        "toolbar_names": Markup(list_toolbar("names")),
    }


def _json_script(rows: list[dict]) -> str:
    text = json.dumps(rows, ensure_ascii=False, default=str).replace("<", "\\u003c")
    return text


def _positions_stamp(snap: dict) -> str:
    block = (snap.get("stamps") or {}).get("positions") or {}
    if block.get("text"):
        return str(block.get("text"))
    bits = [bit for bit in (block.get("source"), block.get("cadence")) if bit]
    text = " · ".join(bits)
    if text:
        text += "。"
    return text + "正股和期权在同一页。分段：全部 / 正股 / 期权。逐笔列出当前分段的每一行；合并把同一代码收成一组。"


def _session_badge(session: dict) -> str:
    """顶栏最右侧：美东、香港（略小字），盘段在最后。"""
    label = str(session.get("label") or "")
    et = str(session.get("et") or "")
    hkt = str(session.get("hkt") or "")
    et_text = f"美东 {et}" if et else ""
    hkt_text = f"香港 {hkt}" if hkt else ""
    return (
        '<div class="top-status" id="top-status">'
        f'<span class="top-clock" id="clock-et">{esc(et_text)}</span>'
        f'<span class="top-clock" id="clock-hk">{esc(hkt_text)}</span>'
        f'<span class="session-label" id="session-badge">{esc(label)}</span>'
        "</div>"
    )


def _shown_pnl_css(value, *, trunc: bool = False) -> str:
    """截断后显示成 0 的小亏损不再着红色。"""
    if trunc and trunc_parts(value)[0] == "0":
        return ""
    return pnl_css(value)


def _positions_table(rows: list[dict], all_rows: list[dict] | None = None, *, down: bool = False) -> str:
    """默认「全部 + 平铺」：正股和期权都列出。合计按列出来的这些行，算法不变。"""
    shown = rows if all_rows is None else rows
    body = _data_rows("positions", shown, badge=True)
    if shown:
        body += _total_html("positions", totals_row(shown))
    else:
        body = _empty_row("positions", GATEWAY_DOWN_ZH if down else "暂无持仓快照")
    return _table(
        "positions",
        "positions-table",
        "positions-body",
        body,
        table_class="list-table positions-table",
        default=("market_value", "desc"),
    )


def _options_table(rows: list[dict], *, down: bool = False) -> str:
    prepared = []
    for row in rows:
        item = dict(row)
        item["contract"] = " ".join(
            bit for bit in (str(item.get("expiry") or ""), _strike(item.get("strike")), str(item.get("right") or "")) if bit
        )
        prepared.append(item)
    body = _data_rows("options", prepared, badge=False)
    if prepared:
        body += _total_html("options", totals_row(prepared))
    else:
        body = _empty_row("options", GATEWAY_DOWN_ZH if down else "暂无期权持仓快照")
    return _table(
        "options",
        "options-table",
        "options-body",
        body,
        table_class="list-table",
        default=("market_value", "desc"),
    )


def _simple_table(
    page_id: str,
    rows: list[dict],
    *,
    table_id: str,
    body_id: str,
    empty: str,
    default: tuple[str, str] | None = None,
) -> str:
    body = _data_rows(page_id, rows, badge=False) if rows else _empty_row(page_id, empty)
    return _table(page_id, table_id, body_id, body, table_class="list-table", default=default)


def _executions_table(snap: dict) -> str:
    """成交页首屏只画默认那一个美股交易日。全部成交在 fills JSON 里，改日期时由浏览器筛。"""
    fills = list(snap.get("fills") or [])
    day = str(snap.get("fills_default_day") or "")
    shown = [row for row in fills if not day or row.get("us_session") == day]
    shown = sort_rows(shown, "time_sort", "desc", "text")
    if not fills:
        empty = "没有成交"
    else:
        empty = "这一天没有成交"
    return _simple_table(
        "executions",
        shown,
        table_id="executions-table",
        body_id="executions-body",
        empty=empty,
        default=("time_sort", "desc"),
    )


_NAMES_TABLE_CACHE: dict[tuple, str] = {}


def _names_table(path) -> str:
    table = cached_company_names(path)
    mtime = 0
    if path:
        try:
            mtime = int(path.stat().st_mtime_ns)
        except Exception:
            mtime = 0
    held_keys = tuple(sorted(k for k in (_holdings.get() or {}).keys() if k))
    cache_key = (str(path or ""), mtime, len(table), held_keys)
    hit = _NAMES_TABLE_CACHE.get(cache_key)
    if hit is not None:
        return hit
    rows = [{"symbol": symbol, "zh": entry.zh, "en": entry.en, "is_total": False} for symbol, entry in table.items()]
    rows = sort_rows(rows, "symbol", "asc", "text")
    body = _data_rows("names", rows, badge=False) if rows else _empty_row("names", "对照表是空的")
    rendered = _table("names", "names-table", "names-body", body, table_class="list-table")
    if len(_NAMES_TABLE_CACHE) > 8:
        _NAMES_TABLE_CACHE.clear()
    _NAMES_TABLE_CACHE[cache_key] = rendered
    return rendered


def _watch_table(picks: dict, ranges: dict | None = None) -> str:
    """「峰哥关注」单独页（#62）：不占 30 个名额；照样显示流动性分和「不符合规则」。没有关注股返回空串。

    这一页没有列配置。今日范围跟着选股的默认隐藏：格子先画上，但 hidden，
    页头的勾选才显示（见 dashboard.js）。默认不勾。
    """
    picks = picks or {}
    rows = (picks.get("watchlist") or []) if picks.get("ok") else []
    if not rows:
        return ""
    head = "".join(
        f'<th{title}>{esc(label)}</th>'
        for label, title in (
            ("代码", ""),
            ("名称", ' title="公司名称"'),
            ("AI 环节", ""),
            ("是否入选", ""),
            ("流动性", ' title="流动性评分"'),
            ("关注理由", ""),
        )
    )
    head += f'<th class="watch-range" hidden title="{esc(RANGE_HINT)}">今日范围</th>'
    body = []
    for row in rows:
        warn = f' <span class="score-low">{esc(row.get("score_warn"))}</span>' if row.get("score_warn") else ""
        seg = row.get("ai_segment")
        symbol = row.get("symbol") or ""
        name = row.get("display_name") or ""
        chosen = row.get("in_main_list") or ""
        note = row.get("watch_note") or ""
        body.append(
            f'<tr class="{_row_class("watch-row", symbol)}" data-symbol="{esc(symbol)}">'
            f'<td class="mono"{_title_attr(held_summary(symbol))}>{stock_link(symbol, esc(symbol), "", held_summary(symbol))}</td>'
            f'<td title="{esc(name)}">{esc(name or "—")}</td>'
            f'<td>{esc(("AI·" + seg) if seg else "—")}</td>'
            f'<td title="{esc(chosen)}">{esc(chosen or "—")}</td>'
            f'<td class="num {esc(row.get("score_css") or "")}">{esc(row.get("score_text") or "—")}{warn}</td>'
            f'<td title="{esc(note)}">{esc(note or "—")}</td>'
            f"{_range_cell(_lookup_range(ranges, symbol), watch=True)}"
            "</tr>"
        )
    return (
        f'<table class="list-table watch-table" id="watch-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
    )


def _lookup_range(ranges: dict | None, symbol: Any) -> dict | None:
    if not ranges:
        return None
    text = str(symbol or "").strip().upper()
    if not text:
        return None
    return ranges.get(text) or ranges.get(text.replace(" ", ".")) or ranges.get(text.replace(".", " "))


def _range_cell(fields: dict | None, *, watch: bool = False) -> str:
    fields = fields or {}
    text = fields.get("day_range") or RANGE_MISSING
    zone = str(fields.get("day_range_zone") or "")
    extra = (" range-" + zone.replace("_", "-")) if zone and zone != "inside" else ""
    watch_cls = " watch-range" if watch else ""
    hidden = " hidden" if watch else ""
    title = fields.get("day_range_title") or RANGE_HINT
    cls = ("num mono" + extra + watch_cls).strip()
    return (
        f'<td class="{esc(cls)}"{hidden} title="{esc(title)}" data-k="day_range_high" data-type="num" '
        f'data-v="{esc(num_attr(fields.get("day_range_high")))}">{esc(text)}</td>'
    )


def _picks_table(picks: dict, ranges: dict | None = None) -> str:
    if not picks or not picks.get("ok"):
        return ""
    columns = columns_for("picks")
    head = "".join(_header_cell(col, "", "", drag=True) for col in columns)
    body_bits = []
    for row in picks.get("rows") or []:
        body_bits.append(_picks_pair(row, ranges))
    body = "".join(body_bits) or _empty_row("picks", "没有选股数据")
    return (
        f'<table class="picks-table" id="picks-table" data-list="picks">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    )


def _name_cell(key: str, symbol: Any, text: str) -> str:
    """公司中文名、英文名：有字就链到个股详情，和代码列同一个 stock_link。"""
    shown = (text or "").strip()
    html = stock_link(symbol, esc(shown), "", shown) if shown else "—"
    return _attr_cell(key, "text", shown, html, "", shown or None)


def _plain_cell(key: str, text: str) -> str:
    shown = (text or "").strip()
    return _attr_cell(key, "text", shown, esc(shown or "—"), "", shown or None)


def _dash_cell(key: str, text: str) -> str:
    shown = (text or "").strip()
    if not shown:
        return _attr_cell(key, "text", "", MISSING, "")
    return _attr_cell(key, "text", shown, esc(shown), "")


def _metric_cell(key: str, value: Any, formatter) -> str:
    shown = formatter(value)
    raw = None if shown == MISSING else value
    return _attr_cell(key, "num", raw, esc(shown), "num mono")


def _return_cell(key: str, value: Any) -> str:
    shown = format_signed_pct(value)
    raw = None if shown == MISSING else value
    tone = "" if raw is None else pnl_css(raw)
    cls = ("num mono " + tone).strip()
    return _attr_cell(key, "num", raw, esc(shown), cls)


def _picks_cell_map(row: dict, ranges: dict | None = None) -> dict[str, str]:
    """每一列的 td。藏起来的列也做出来，配置列打开时不用再算一遍。"""
    score_v = "" if row.get("score_text") == "—" else row.get("score_text")
    warn = f' <span class="score-low">{esc(row.get("score_warn"))}</span>' if row.get("score_warn") else ""
    industry = row.get("industry") or row.get("sector") or ""
    symbol = row.get("symbol")
    return {
        "bucket": _plain_cell("bucket", str(row.get("bucket") or "")),
        "symbol": _symbol_cell(symbol, star=True),
        "name_zh": _name_cell("name_zh", symbol, str(row.get("name_zh") or "")),
        "name_en": _name_cell("name_en", symbol, str(row.get("name_en") or "")),
        "headquarters_zh": _plain_cell("headquarters_zh", str(row.get("headquarters_zh") or "")),
        "headquarters": _plain_cell("headquarters", str(row.get("headquarters") or "")),
        "ceo_zh": _plain_cell("ceo_zh", str(row.get("ceo_zh") or "")),
        "ceo_en": _plain_cell("ceo_en", str(row.get("ceo_en") or "")),
        "pb": _metric_cell("pb", row.get("pb"), format_ratio),
        "dy": _metric_cell("dy", row.get("dy"), format_yield_pct),
        "r5": _return_cell("r5", row.get("r5")),
        "r10": _return_cell("r10", row.get("r10")),
        "r6m": _return_cell("r6m", row.get("r6m")),
        "ytd": _return_cell("ytd", row.get("ytd")),
        "industry": _dash_cell("industry", str(industry or "")),
        "score": _attr_cell("score", "num", score_v, esc(row.get("score_text") or "—") + warn, str(row.get("score_css") or "")),
        "day_range": _range_cell(_lookup_range(ranges, symbol)),
    }


def _picks_cells_json(picks: dict, ranges: dict | None = None) -> str:
    rows = []
    if picks and picks.get("ok"):
        for row in picks.get("rows") or []:
            rows.append({"symbol": row.get("symbol") or "", "cells": _picks_cell_map(row, ranges)})
    return _json_script(rows)


def _picks_pair(row: dict, ranges: dict | None = None) -> str:
    cells = _picks_cell_map(row, ranges)
    ordered = [cells[col["key"]] for col in columns_for("picks")]
    # 日均成交额、成交股数、点差及来源、入选理由、来源链接都在个股详情页。
    return (
        f'<tr class="{_row_class("picks-row", row.get("symbol"))}" data-symbol="{esc(row.get("symbol"))}">'
        + "".join(ordered)
        + "</tr>"
    )


def _table(
    page_id: str,
    table_id: str,
    body_id: str,
    body: str,
    *,
    table_class: str,
    default: tuple[str, str] | None = None,
) -> str:
    active_key, active_dir = default or ("", "")
    drag = page_id in CONFIGURABLE_PAGES
    head = "".join(_header_cell(col, active_key, active_dir, drag=drag) for col in columns_for(page_id))
    default_attr = ""
    if default:
        default_attr = f' data-default-sort="{esc(default[0])}" data-default-dir="{esc(default[1])}"'
    return (
        f'<table class="{table_class}" id="{table_id}" data-list="{page_id}"{default_attr}>'
        f"<thead><tr>{head}</tr></thead><tbody id=\"{body_id}\">{body}</tbody></table>"
    )


def _header_cell(col: dict, active_key: str, active_dir: str, *, drag: bool = False) -> str:
    sort_key = col.get("sort_key") or col["key"]
    label = col["label"]
    shown = label
    aria = ""
    if active_key and sort_key == active_key:
        if active_dir == "abs":
            shown = label + " ▼|x|"
            aria = ' aria-sort="other"'
        else:
            shown = label + (" ▼" if active_dir == "desc" else " ▲")
            aria = ' aria-sort="descending"' if active_dir == "desc" else ' aria-sort="ascending"'
    th_cls = ' class="num"' if col.get("align") == "num" else ""
    full = col.get("full") or ""
    hover = col.get("title") or full
    title_attr = f' title="{esc(hover)}"' if hover else ""
    button_title = f' title="{esc(hover)}"' if hover else ""
    full_attr = f' data-full="{esc(full)}"' if full else ""
    abs_attr = ' data-abs="1"' if col.get("abs_sort") == "1" else ""
    # 英文列的默认隐藏标记。本阶段不藏列，阶段 2 的列配置读它。
    hidden_attr = ' data-default-hidden="1"' if col.get("default_hidden") == "1" else ""
    drag_attr = ' draggable="true"' if drag else ""
    return (
        f"<th{th_cls}{hidden_attr}{drag_attr}{title_attr} data-col=\"{esc(col['key'])}\">"
        f"<button type=\"button\" class=\"sort-btn\" data-sort=\"{esc(sort_key)}\" "
        f'data-type="{esc(col.get("sort_type") or "text")}" data-label="{esc(label)}"{full_attr}{button_title}{abs_attr}{aria}>{esc(shown)}</button></th>'
    )


TOOLBAR_TITLES = {
    "positions": "持仓",
    "options": "期权",
    "orders": "订单",
    "executions": "成交",
    "drafts_done": "已处理草稿",
    "picks": "选股",
    "names": "名称对照",
}


GREEKS_TOOLBAR_LABEL = "Greeks 汇总"
GREEKS_TOOLBAR_KEYS = (("delta", "Delta"), ("gamma", "Gamma"), ("theta", "Theta"), ("vega", "Vega"))


def greek_total_text(value: Any) -> str:
    """工具栏里的 Greeks 合计：绝对值 ≥ 1 留两位小数，< 1 留四位，去掉末尾 0。完整值在悬停里。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(number):
        return "—"
    text = f"{number:.{2 if abs(number) >= 1 else 4}f}".rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def greeks_toolbar_inner(gk: dict | None) -> str:
    """持仓页工具栏里那一段（#118）。和 panel-render.js 的 greeksToolbarInner 同一套写法。"""
    gk = gk or {}
    label = f'<span class="toolbar-greeks-label">{esc(GREEKS_TOOLBAR_LABEL)}</span>'
    if not gk.get("ok"):
        return label + f'<span class="toolbar-greeks-empty">{esc(gk.get("label") or "无数据")}</span>'
    parts = []
    for key, name in GREEKS_TOOLBAR_KEYS:
        value = gk.get(key)
        full = "—" if value is None else str(value)
        parts.append(
            f'<span class="toolbar-greek" data-greek="{key}" title="{esc(name)} 合计 {esc(full)}">'
            f'{esc(name)} <span class="num mono">{esc(greek_total_text(value))}</span></span>'
        )
    return label + "".join(parts)


def greeks_toolbar(gk: dict | None) -> str:
    return (
        '<span class="toolbar-greeks" id="positions-greeks" role="group" aria-label="期权 Greeks 汇总" '
        'title="期权 Greek × 数量 × 乘数 的合计；全部、期权分段显示，正股分段不显示">'
        f"{greeks_toolbar_inner(gk)}</span>"
    )


def list_toolbar(page_id: str, greeks: dict | None = None) -> str:
    """表格上方一行：搜索、持仓/期权的盈亏切换、导出。持仓页在筛选按钮后、配置列前放 Greeks 汇总（#118）。"""
    title = TOOLBAR_TITLES[page_id]
    search_id = 'id="names-search" ' if page_id == "names" else f'id="list-search-{page_id}" '
    placeholder = "搜索代码、中文名或英文全名" if page_id == "names" else "搜索代码、中文名或英文名"
    view = ""
    if page_id == "positions":
        view = (
            '<div class="view-toggle" id="positions-segment-toggle" role="group" aria-label="持仓分段">'
            '<button type="button" data-segment="all" aria-pressed="true">全部</button>'
            '<button type="button" data-segment="stock" aria-pressed="false">正股</button>'
            '<button type="button" data-segment="option" aria-pressed="false">期权</button>'
            "</div>"
            '<div class="view-toggle" id="positions-view-toggle">'
            '<button type="button" data-view="flat" aria-pressed="true">逐笔</button>'
            '<button type="button" data-view="underlying" aria-pressed="false">合并</button>'
            "</div>"
        )
    pnl = ""
    if page_id in {"positions", "options"}:
        pnl = (
            '<div class="pnl-switch" role="group" aria-label="盈亏筛选">'
            '<button type="button" data-pnl="all" aria-pressed="true">全部</button>'
            '<button type="button" data-pnl="profit" aria-pressed="false">盈利</button>'
            '<button type="button" data-pnl="loss" aria-pressed="false">亏损</button>'
            "</div>"
        )
    extra = ""
    if page_id == "options":
        extra = (
            '<span class="filter-note" id="options-filter-note" hidden></span>'
            '<button type="button" class="btn" id="options-filter-clear" hidden>清除标的</button>'
        )
    # 峰哥关注不占选股主表，链到 #watch（不进顶部导航）。
    watch = '<a class="btn watch-link" href="#watch">重点关注</a>' if page_id == "picks" else ""
    refresh = ""
    if page_id == "orders":
        refresh = (
            '<button type="button" class="btn" id="orders-refresh">立即刷新</button>'
            '<span class="small" id="orders-refresh-note"></span>'
        )
    greeks_html = greeks_toolbar(greeks) if page_id == "positions" else ""
    config = ""
    if page_id in CONFIGURABLE_PAGES:
        config = f'<button type="button" class="btn column-config-open" data-column-config="{page_id}">配置列</button>'
    return (
        f'<div class="list-toolbar" data-list-toolbar="{page_id}" data-title="{esc(title)}">'
        f"<input type=\"search\" {search_id}data-list-search=\"{page_id}\" "
        f'placeholder="{esc(placeholder)}" aria-label="搜索{esc(title)}" autocomplete="off">'
        f"{view}{pnl}{extra}"
        f'<span class="list-filter-empty" data-filter-empty hidden>没有匹配</span>'
        f"{greeks_html}{config}{watch}{refresh}"
        f'<button type="button" class="btn list-export" data-export="{page_id}">导出 CSV</button>'
        "</div>"
    )


def _empty_row(page_id: str, text: str) -> str:
    span = len(columns_for(page_id))
    return f'<tr class="empty-row"><td colspan="{span}" class="muted">{esc(text)}</td></tr>'


def _data_rows(page_id: str, rows: list[dict], *, badge: bool) -> str:
    return "".join(_data_row(page_id, row, badge=badge) for row in rows)


def _data_row(page_id: str, row: dict, *, badge: bool, extra_class: str = "") -> str:
    columns = columns_for(page_id)
    cells = "".join(_cell(page_id, col, row, badge=badge) for col in columns)
    symbol = esc(row.get("symbol") or "")
    cls = ("list-row " + extra_class).strip()
    if _is_option(row):
        cls += " is-option"
    if page_id == "names" and held_summary(row.get("symbol")):
        cls += " is-held"
    exec_attr = f' data-exec="{esc(row.get("exec_id"))}"' if page_id == "executions" and row.get("exec_id") else ""
    return f'<tr class="{cls}" data-symbol="{symbol}"{exec_attr}>{cells}</tr>'


def _order_actions(row: dict) -> str:
    """引擎单才给撤单、改价。手动单这一格留空。"""
    if not row.get("can_act") or row.get("manual") or not row.get("draft_id"):
        return ""
    draft_id = esc(row.get("draft_id"))
    common = (
        f' data-confirm-for="{draft_id}"'
        f' data-symbol="{esc(row.get("symbol"))}"'
        f' data-side="{esc(row.get("side"))}"'
        f' data-qty="{esc(row.get("qty"))}"'
        f' data-type="{esc(row.get("order_type") or "LMT")}"'
        f' data-price="{esc(row.get("limit_price"))}"'
        f' data-stop-price="{esc(row.get("stop_price") or "")}"'
        f' data-sec-type="{esc(row.get("sec_type") or "STK")}"'
        f' data-expiry="{esc(row.get("expiry") or "")}"'
        f' data-strike="{esc(row.get("strike") or "")}"'
        f' data-right="{esc(row.get("right") or "")}"'
        f' data-tif="{esc(row.get("tif") or "DAY")}"'
        f' data-notional="{esc(row.get("notional_usd"))}"'
        f' data-order-id="{esc(row.get("ib_order_id") or "")}"'
        f' data-children="{esc("、".join(str(item) for item in (row.get("child_order_ids") or [])))}"'
    )
    amend = ""
    if row.get("draft_state") != "FILLED":
        amend = f'<button type="button" class="btn"{common} data-action="amend">确认改价</button>'
    return (
        f'<button type="button" class="btn danger"{common} data-action="cancel">确认撤单</button>'
        f"{amend}"
    )


def _cell(page_id: str, col: dict, row: dict, *, badge: bool) -> str:
    key = col["key"]
    type_ = col["type"]
    sort_key = col.get("sort_key") or key
    if type_ == "product":
        html, raw = _product_html(row, badge=badge), row.get("symbol")
        if page_id == "positions" and not row.get("is_total"):
            html += watch_star_html(row.get("symbol"), on=_star_on(row.get("symbol")))
        sort_type = "text"
    elif type_ == "product_opt":
        html, raw = _product_html(row, badge=False, option=True), row.get("symbol")
        sort_type = "text"
    elif type_ == "dte":
        html, raw, extra = _dte_parts(row)
        return _td(sort_key, "num", raw, html, ("num mono" + extra).strip())
    elif type_ == "greek":
        html, raw = _greek_parts(row, key)
        return _td(sort_key, "num", raw, html, "num mono")
    elif type_ in {"contract", "multiplier"}:
        html, raw = _option_only_parts(row, key, type_)
        sort_type = "num" if type_ == "multiplier" else "text"
        align = "num mono" if type_ == "multiplier" else ""
        return _td(sort_key, sort_type, raw, html, align)
    elif type_ == "qty":
        html = trunc_html(row.get("qty")) if col.get("trunc") else esc(_plain_number(row.get("qty")))
        raw = row.get("qty")
        sort_type = "num"
    elif type_ == "money":
        if key == "avg_cost" and _is_option(row):
            shown, title, raw = option_avg_parts(row)
            html = esc(shown)
            if title:
                html = f'<span class="hover-tip" title="{esc(title)}">{html}</span>'
            return _td(sort_key, "num", raw, html, "num mono")
        html = trunc_html(row.get(key)) if col.get("trunc") else esc(format_money(row.get(key)))
        raw = row.get(key)
        sort_type = "num"
    elif type_ == "money_stale":
        stale = bool(row.get("market_value_stale"))
        hint = str(row.get("stale_hint") or "")
        if col.get("trunc"):
            html = trunc_html(row.get(key), stale=stale, hint=hint)
        else:
            html = _stale_html(format_money(row.get(key)), stale, hint)
        raw = row.get(key)
        sort_type = "num"
    elif type_ == "pnl":
        value = row.get(key)
        html = trunc_html(value) if col.get("trunc") else esc(format_money(value))
        raw = value
        sort_type = "num"
        return _td(sort_key, sort_type, raw, html, "num mono pnl-amt " + _shown_pnl_css(value, trunc=bool(col.get("trunc"))))
    elif type_ == "pnl_stale":
        value = row.get(key)
        stale = bool(row.get("daily_pnl_stale")) or value is None
        shown = "—" if value is None else format_money(value)
        html = _stale_html(shown, stale or value is None, str(row.get("stale_hint") or ""))
        if key == "daily_pnl" and row.get("daily_sold"):
            pos = row.get("daily_position_pnl")
            realized = row.get("daily_realized_pnl")
            bits = []
            if pos is not None:
                bits.append("持仓 " + format_money(pos))
            if realized is not None:
                bits.append("已实现 " + format_money(realized))
            bits.append("含当日卖出")
            html += " " + esc(" ".join(bits))
        raw = "" if value is None else value
        sort_type = "num"
        return _td(sort_key, sort_type, raw, html, "num mono pnl-amt " + pnl_css(value))
    elif type_ == "pct1":
        html = esc(format_pct(row.get(key), 1))
        raw = row.get(key)
        sort_type = "num"
        return _td(sort_key, sort_type, raw, html, "num mono pnl-pct " + pnl_css(row.get(key)))
    elif type_ == "pct1_stale":
        value = row.get(key)
        stale = bool(row.get("daily_pnl_stale")) or value is None
        shown = "—" if value is None else format_pct(value, 1)
        html = _stale_html(shown, stale or value is None, str(row.get("stale_hint") or ""))
        raw = "" if value is None else value
        sort_type = "num"
        return _td(sort_key, sort_type, raw, html, "num mono pnl-pct " + pnl_css(value))
    elif type_ == "pct2":
        html = esc(format_pct(row.get(key), 2))
        raw = row.get(key)
        sort_type = "num"
    elif type_ == "day_range":
        text = row.get(key) or RANGE_MISSING
        zone = str(row.get("day_range_zone") or "")
        extra = (" range-" + zone.replace("_", "-")) if zone and zone != "inside" else ""
        return _td(
            sort_key,
            "num",
            row.get("day_range_high"),
            esc(text),
            "num mono" + extra,
            row.get("day_range_title") or RANGE_HINT,
        )
    elif type_ == "price":
        html = _price_html(row, key)
        raw = row.get(key)
        sort_type = "num"
        align = "num mono"
        return _td(sort_key, sort_type, raw, html, align)
    elif type_ == "num":
        html = esc(_plain_number(row.get(key)))
        raw = row.get(key)
        sort_type = "num"
    elif type_ == "order_actions":
        html = _order_actions(row)
        raw = row.get("source_zh") or ""
        sort_type = "text"
        return _td("actions", "text", raw, html, "")
    else:
        value = row.get(key)
        if value is None or value == "":
            value = "—"
        html = esc(value)
        held_tip = ""
        if key == "symbol" and value != "—" and not row.get("is_total"):
            if page_id == "names":
                held_tip = held_summary(value)
            html = stock_link(value, html, "", held_tip)
        raw = row.get(sort_key)
        sort_type = col.get("sort_type") or "text"
        return _td(sort_key, sort_type, raw, html, "", held_tip or None)
    align = "num mono" if col.get("align") == "num" or type_ in {"money", "money_stale", "price", "qty", "num"} else ""
    return _td(sort_key, sort_type, raw, html, align)


def stock_href(symbol: Any, section: str = "") -> str:
    """个股详情页链接（#52）：#stock/代码；期权行带 ?s=options 定位到持仓里的期权部分。"""
    sym = str(symbol or "").strip().upper().replace(" ", ".")
    if not sym:
        return ""
    return "#stock/" + quote(sym, safe=".-") + (f"?s={quote(section)}" if section else "")


def stock_link(symbol: Any, inner_html: str, section: str = "", title: str = "") -> str:
    href = stock_href(symbol, section)
    if not href:
        return inner_html
    tip = title or f"打开 {str(symbol or '').strip()} 详情页"
    return f'<a class="stock-link" href="{esc(href)}" title="{_tip_attr(tip)}">{inner_html}</a>'


def _product_html(row: dict, *, badge: bool, option: bool = False, child: bool = False) -> str:
    opt = option or _is_option(row)
    raw = raw_option_code(row) if opt else ""
    if opt:
        code = option_label(row) or row.get("symbol") or ""
    else:
        code = row.get("symbol") or ""
    name = str(row.get("display_name") or "").strip() or "—"
    badge_html = ""
    if badge and row.get("has_option"):
        badge_html = (
            f'<a class="opt-badge" href="#positions" data-option-symbol="{esc(row.get("symbol"))}">期</a>'
        )
    # 「期」只打在按标的的期权子行上。平铺的期权行靠可读产品名区分。
    mark = '<span class="opt-mark">期</span>' if child and opt else ""
    section = "options" if opt else ""
    symbol_inner = f'<span class="product-symbol"{_title_attr(raw)}>{esc(code)}</span>'
    return (
        mark
        + stock_link(row.get("symbol"), symbol_inner, section, raw)
        + stock_link(
            row.get("symbol"), f'<span class="product-name" title="{esc(name)}">{esc(name)}</span>', section, name
        )
        + badge_html
    )


def _stale_tip(hint: str = "") -> str:
    return hint or _closed_hint.get() or STALE_HINT


def _stale_html(shown: str, stale: bool, hint: str = "") -> str:
    if not stale:
        return esc(shown)
    return f'<span class="stale" title="{esc(_stale_tip(hint))}">{esc(shown)}</span>'


def trunc_html(value: Any, *, stale: bool = False, hint: str = "") -> str:
    """截断显示的数字。只有真的截掉了小数才加灰蓝虚线（.trunc），悬停显示精确值。

    精确的数字（如 100、12,180）不加虚线、不加悬停。文字颜色由外层单元格决定，这里不改。
    """
    shown, exact, cut = trunc_parts(value)
    tip_name = _stale_tip(hint)
    if cut:
        tip = exact + (f"（{tip_name}）" if stale else "")
        inner = f'<span class="trunc" title="{esc(tip)}">{esc(shown)}</span>'
    else:
        inner = esc(shown)
    if stale:
        return f'<span class="stale" title="{esc(tip_name)}">{inner}</span>'
    return inner


def _price_html(row: dict, key: str) -> str:
    """#124 之前的现价格：一个主价格。延时才在旁边标「延时」。"""
    delayed = ' <span class="pill warn">延时</span>' if row.get("delayed") else ""
    return esc(format_money(row.get(key))) + delayed


def _attr_cell(key: str, type_: str, raw: Any, html: str, cls: str, title: str | None = None) -> str:
    return _td(key, type_, raw, html, cls, title)


def _td(key: str, type_: str, raw: Any, html: str, cls: str, title: str | None = None) -> str:
    class_attr = f' class="{esc(cls)}"' if cls else ""
    title_attr = _title_attr(title or "")
    return (
        f"<td{class_attr}{title_attr} data-k=\"{esc(key)}\" data-type=\"{esc(type_)}\" data-v=\"{esc(num_attr(raw) if type_ == 'num' else ('' if raw is None else raw))}\">"
        f"{html}</td>"
    )


def _plain_number(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    if abs(number - round(number)) < 1e-9:
        return f"{int(round(number)):,}"
    text = f"{number:,.4f}".rstrip("0").rstrip(".")
    return text


def _strike(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not number:
        return ""
    return f"{number:g}"


TOTAL_PNL_LABEL_HTML = '<span class="total-pnl-label">未实现盈亏</span> '


def _total_html(page_id: str, total: dict) -> str:
    columns = columns_for(page_id)
    cells = []
    for col in columns:
        key = col["key"]
        sort_key = col.get("sort_key") or key
        if key == "product":
            label = str(total.get("label") or TOTAL_LABEL)
            cells.append(_td("symbol", "text", label, esc(label), "list-total-label"))
            continue
        if key == "cost_amount":
            value = total.get("cost_amount")
            shown = trunc_html(value) if col.get("trunc") else esc(format_money(value))
            cells.append(_td(sort_key, "num", value, shown, "num mono"))
            continue
        if key == "unrealized_pnl_pct":
            value = total.get("unrealized_pnl_pct")
            cells.append(
                _td(sort_key, "num", "" if value is None else value, esc(format_pct(value, 1)), "num mono pnl-pct " + pnl_css(value))
            )
            continue
        if key == "market_value":
            cells.append(
                _td(
                    sort_key,
                    "num",
                    total.get("market_value"),
                    (
                        trunc_html(total.get("market_value"), stale=bool(total.get("market_value_stale")))
                        if col.get("trunc")
                        else _stale_html(format_money(total.get("market_value")), bool(total.get("market_value_stale")))
                    ),
                    "num mono",
                )
            )
            continue
        if key == "unrealized_pnl":
            # #118：合计行的未实现盈亏放大加粗，前面写「未实现盈亏」；涨绿跌红。
            value = total.get("unrealized_pnl")
            shown = trunc_html(value) if col.get("trunc") else esc(format_money(value))
            shown = TOTAL_PNL_LABEL_HTML + f'<span class="total-pnl-num">{shown}</span>'
            cells.append(
                _td(
                    sort_key,
                    "num",
                    value,
                    shown,
                    "num mono pnl-amt total-pnl " + _shown_pnl_css(value, trunc=bool(col.get("trunc"))),
                )
            )
            continue
        if key == "daily_pnl":
            value = total.get("daily_pnl")
            shown = "—" if value is None else format_money(value)
            stale = bool(total.get("daily_pnl_stale")) or value is None
            cells.append(
                _td(sort_key, "num", "" if value is None else value, _stale_html(shown, stale), "num mono pnl-amt " + pnl_css(value))
            )
            continue
        if key == "weight_pct":
            cells.append(_td(sort_key, "num", total.get("weight_pct"), esc(format_pct(total.get("weight_pct"), 2)), "num mono"))
            continue
        cells.append(_td(sort_key, col.get("sort_type") or "text", "", "", ""))
    return '<tr class="list-total" data-total="1">' + "".join(cells) + "</tr>"

