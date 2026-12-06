"""面板下单区核心校验与核对单组装（二期：直连 API · 全系条件单 · 持仓 OCA · 单腿期权与正股触发）。

只校验、估价、拼极简核对单和草稿载荷。不调用报单。
真正发出去仍走 trading/submit.py：面板核对窗点「确认提交」后 1-RTT 直发 IB API，
或口头「可以」经现有确认通道。任何金额都不免确认。交易开关关着或 Gateway 只读时只留草稿。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from ibkr_engine.chat.checks import bracket_side_error, marketable_note, stop_side_error
from ibkr_engine.order_policy import (
    GAP_WARNING_ZH,
    GTC_REMINDER_ZH,
    apply_order_policy,
    option_tick,
    round_option_limit,
    round_stock_limit,
    round_to_tick,
)
from ibkr_engine.trading.conditions import (
    describe_conditions_zh,
    normalize_conditions,
    normalize_ib_time,
    validate_conditions_for_order_type,
)

_SYMBOL = re.compile(r"[A-Z][A-Z0-9.]{0,9}")
_EXPIRY = re.compile(r"^\d{8}$")

# 开放的订单类型（正股 STK / 单腿期权 OPT 分开约束）。
ENABLED_TYPES = frozenset({"LMT", "MKT", "STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC", "OCA"})
ENABLED_OPT_TYPES = frozenset({"LMT", "STP LMT", "LIT", "TRAIL LIMIT", "OCA"})
GREYED_TYPES: tuple[tuple[str, str, str], ...] = ()
TYPE_ROWS = (
    ("LMT", "限价", "LMT", True),
    ("MKT", "市价", "MKT", True),
    ("STP", "止损市价", "STP", True),
    ("STP LMT", "止损限价", "STP LMT", True),
    ("LIT", "触及限价", "LIT", True),
    ("MIT", "触及市价", "MIT", True),
    ("TRAIL", "追踪止损", "TRAIL", True),
    ("TRAIL LIMIT", "移动止损限价", "TRAIL LIMIT", True),
    ("MOC", "收盘市价", "MOC", True),
    ("LOC", "收盘限价", "LOC", True),
    ("OCA", "持仓止盈止损", "OCA", True),
)
ENABLED_TIFS = frozenset({"DAY", "GTC", "IOC", "GTD"})

_BLOCKED_ACTORS = frozenset(
    {
        "routine",
        "patrol",
        "patrols",
        "grok",
        "grokbot",
        "grok-bot",
        "bot",
        "webhook",
        "push",
        "scheduler",
        "cron",
        "message",
        "alert",
        "notifier",
    }
)
_BLOCKED_ACTOR_PARTS = ("routine", "patrol", "webhook", "scheduler", "grok")
_BLOCKED_CHANNELS = frozenset({"routine", "patrol", "push", "webhook", "bot", "message", "alert"})
_FORBIDDEN_KEYS = frozenset(
    {
        "deposit",
        "withdraw",
        "withdrawal",
        "transfer",
        "wire",
        "permission",
        "permissions",
        "auto_execute",
        "skip_confirm",
        "skip_confirmation",
        "bypass",
        "transmit",
    }
)
_TYPE_ALIASES = {
    "LMT": "LMT",
    "LIMIT": "LMT",
    "限价": "LMT",
    "MKT": "MKT",
    "MARKET": "MKT",
    "市价": "MKT",
    "STP": "STP",
    "STOP": "STP",
    "止损": "STP",
    "STP LMT": "STP LMT",
    "STPLMT": "STP LMT",
    "STOP LIMIT": "STP LMT",
    "止损限价": "STP LMT",
    "LIT": "LIT",
    "LIMIT IF TOUCHED": "LIT",
    "触及限价": "LIT",
    "反弹买入": "LIT",
    "MIT": "MIT",
    "MARKET IF TOUCHED": "MIT",
    "触及市价": "MIT",
    "TRAIL": "TRAIL",
    "TRAILLMT": "TRAIL LIMIT",
    "TRAIL LIMIT": "TRAIL LIMIT",
    "TRAILING STOP LIMIT": "TRAIL LIMIT",
    "移动止损限价": "TRAIL LIMIT",
    "追踪止损限价": "TRAIL LIMIT",
    "回落卖出": "TRAIL LIMIT",
    "MOC": "MOC",
    "LOC": "LOC",
    "OCA": "OCA",
    "持仓止盈止损": "OCA",
}
_TYPE_ZH = {
    "LMT": "限价 LMT",
    "MKT": "市价 MKT",
    "STP": "止损市价 STP",
    "STP LMT": "止损限价 STP LMT",
    "LIT": "触及限价 LIT",
    "MIT": "触及市价 MIT",
    "TRAIL": "追踪止损 TRAIL",
    "TRAIL LIMIT": "移动止损限价 TRAIL LIMIT",
    "MOC": "收盘市价 MOC",
    "LOC": "收盘限价 LOC",
    "OCA": "持仓止盈止损 OCA",
}


def clean_symbol(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    if not _SYMBOL.fullmatch(text):
        return ""
    return text


def confirmation_waived(_notional: float) -> bool:
    """任何金额都不免确认，也没有低于某金额就自动发出的分支。"""
    return False


def estimated_commission(qty: float, price: float, *, sec_type: str = "STK") -> float:
    """正股按 IBKR Pro Fixed（$0.005/股，最低 $1，最高 1%）；美股期权按 $0.65/张（最低 $1）。"""
    units = abs(float(qty or 0))
    px = abs(float(price or 0))
    if units <= 0:
        return 0.0
    if str(sec_type or "STK").upper() == "OPT":
        return round(max(1.0, units * 0.65), 2)
    if px <= 0:
        return 0.0
    raw = units * 0.005
    cap = units * px * 0.01
    return round(min(max(1.0, raw), cap), 2)


def tick_from_increments(price: float, increments: list[tuple[float, float]] | None, *, penny_pilot: bool = True) -> float:
    if increments:
        picked = increments[0][1]
        for low_edge, inc in increments:
            if price >= low_edge - 1e-9:
                picked = inc
            else:
                break
        if picked > 0:
            return float(picked)
    return option_tick(price, penny_pilot=penny_pilot)


def catalog() -> dict[str, Any]:
    return {
        "types": [
            {"id": code, "label": label, "code": code, "enabled": enabled}
            for code, label, _short, enabled in TYPE_ROWS
        ],
        "tifs": [
            {"id": "DAY", "enabled": True},
            {"id": "GTC", "enabled": True},
            {"id": "IOC", "enabled": True},
            {"id": "GTD", "enabled": True},
        ],
        "conditions_enabled": True,
        "attach_enabled": True,
        "close_enabled": True,
        "oca_enabled": True,
        "options_enabled": True,
        "voice_enabled": True,
    }


def _norm_type(raw: Any) -> str:
    text = str(raw or "LMT").strip().upper().replace("_", " ")
    text = re.sub(r"\s+", " ", text)
    return _TYPE_ALIASES.get(text, text)


def _blocked_actor(actor: str) -> bool:
    name = (actor or "").strip().lower()
    if not name:
        return False
    if name in _BLOCKED_ACTORS:
        return True
    return any(part in name for part in _BLOCKED_ACTOR_PARTS)


def owner_confirmation_error(credential: dict[str, Any] | None) -> str:
    """面板确认，或口头「可以」。例程、巡检、推送和其他机器人的消息不算。"""
    data = credential or {}
    channel = str(data.get("channel") or "").strip().lower()
    actor = str(data.get("actor") or "").strip().lower()
    if channel in _BLOCKED_CHANNELS or _blocked_actor(actor):
        return "例程、巡检、推送或其他机器人的消息不算确认"
    if channel == "voice":
        if "可以" not in str(data.get("utterance") or ""):
            return "口头确认必须是峰哥亲口说的「可以」"
        return ""
    if channel == "panel":
        return ""
    return "确认只能来自面板上的确认，或峰哥亲口说的可以"


def ticket_confirmation_error(draft, credential: dict[str, Any] | None) -> str:
    """约束面板下单区、语音核对单与 AI 下单/改撤预览写下的草稿。"""
    extra = getattr(draft, "extra", None) or {}
    if str(extra.get("source") or "") not in {"ticket", "voice_ticket", "ai_preview"}:
        return ""
    return owner_confirmation_error(credential)


def _forbidden(node: Any, found: list[str] | None = None) -> list[str]:
    found = found if found is not None else []
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).strip().lower() in _FORBIDDEN_KEYS:
                found.append(str(key))
            _forbidden(value, found)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _forbidden(item, found)
    return found


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class TicketMarket:
    last: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    position_qty: float = 0.0
    position_avg: float = 0.0
    available_close_qty: float | None = None
    blocking_close_orders: list[dict[str, Any]] = field(default_factory=list)
    name: str = ""
    sec_type: str = "STK"
    con_id: int = 0
    underlying_con_id: int = 0
    underlying_last: float = 0.0
    expiry: str = ""
    strike: float = 0.0
    right: str = ""
    multiplier: int = 1
    trading_class: str = ""
    local_symbol: str = ""
    penny_pilot: bool = True
    tick_increments: list[tuple[float, float]] = field(default_factory=list)
    iv: float | None = None
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    volume: float | None = None
    oi: float | None = None
    md_type: int = 0


def available_close_qty_from_orders(
    pos_qty: float,
    open_orders: list[Any] | None,
    *,
    symbol: str,
    sec_type: str = "STK",
    con_id: int = 0,
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
) -> tuple[float, list[dict[str, Any]]]:
    """扣减在途同向平仓委托后的净可平仓数量（同一非空 OCA 组只计 max(remaining) 一次）。"""
    abs_pos = abs(float(pos_qty or 0.0))
    if abs_pos <= 1e-9:
        return 0.0, []
    close_side = "SELL" if float(pos_qty) > 0 else "BUY"
    want_sym = str(symbol or "").strip().upper()
    want_sec = str(sec_type or "STK").strip().upper()
    want_con = int(con_id or 0)
    want_exp = str(expiry or "").replace("-", "").strip()
    want_strike = float(strike or 0.0)
    want_right = str(right or "").strip().upper()[:1]
    closed_statuses = {"filled", "cancelled", "apicancelled", "inactive"}

    oca_groups: dict[str, float] = {}
    loose_reserved = 0.0
    blockers: list[dict[str, Any]] = []

    def _get(obj: Any, key: str, default: Any = None) -> Any:
        return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)

    for ord_obj in open_orders or []:
        status = str(_get(ord_obj, "status", "") or "").strip().lower()
        if status in closed_statuses:
            continue
        side = str(_get(ord_obj, "side", "") or _get(ord_obj, "action", "") or "").strip().upper()
        if side != close_side:
            continue
        o_sym = str(_get(ord_obj, "symbol", "") or "").strip().upper()
        if o_sym != want_sym:
            continue
        o_con = int(_get(ord_obj, "con_id", 0) or 0)
        o_sec = str(_get(ord_obj, "sec_type", "") or "").strip().upper()
        if want_sec == "OPT":
            if want_con > 0 and o_con > 0:
                if o_con != want_con:
                    continue
            else:
                if o_sec and o_sec != "OPT":
                    continue
                o_exp = str(_get(ord_obj, "expiry", "") or "").replace("-", "").strip()
                o_right = str(_get(ord_obj, "right", "") or "").strip().upper()[:1]
                try:
                    o_strike = float(_get(ord_obj, "strike", 0.0) or 0.0)
                except (TypeError, ValueError):
                    o_strike = 0.0
                if not o_sec and (not o_exp or o_strike <= 0 or o_right not in {"C", "P"}):
                    continue
                if o_exp != want_exp or o_right != want_right or abs(o_strike - want_strike) > 1e-4:
                    continue
        else:
            if o_sec == "OPT":
                continue
            if want_con > 0 and o_con > 0 and o_con != want_con:
                continue

        rem_val = float(_get(ord_obj, "remaining", 0.0) or 0.0)
        if rem_val <= 0:
            qty_val = float(_get(ord_obj, "qty", 0.0) or _get(ord_obj, "total_qty", 0.0) or 0.0)
            filled_val = float(_get(ord_obj, "filled", 0.0) or 0.0)
            rem_val = max(0.0, qty_val - filled_val)
        if rem_val <= 1e-9:
            continue
        oca = str(_get(ord_obj, "oca_group", "") or "").strip()
        if oca:
            oca_groups[oca] = max(oca_groups.get(oca, 0.0), rem_val)
        else:
            loose_reserved += rem_val
        blockers.append(
            {
                "order_id": int(_get(ord_obj, "ib_order_id", 0) or _get(ord_obj, "order_id", 0) or 0),
                "side": side,
                "remaining": rem_val,
                "order_type": str(_get(ord_obj, "order_type", "") or ""),
                "oca_group": oca,
            }
        )

    reserved = loose_reserved + sum(oca_groups.values())
    return max(0.0, round(abs_pos - reserved, 6)), blockers


@dataclass
class PreparedTicket:
    symbol: str
    side: str
    intent: str
    qty: float
    order_type: str
    limit_price: float
    stop_price: float | None
    tif: str
    outside_rth: bool
    notional: float
    commission: float
    legs: list[dict[str, Any]] = field(default_factory=list)
    sheet: dict[str, Any] = field(default_factory=dict)
    gap_warning_zh: str = ""
    note: str = ""
    con_id: int = 0
    primary_exchange: str = ""
    long_name: str = ""
    min_tick: float = 0.01
    quote_last: float = 0.0
    quote_delayed: bool = False
    sec_type: str = "STK"
    expiry: str = ""
    strike: float = 0.0
    right: str = ""
    multiplier: int = 1
    trading_class: str = ""
    local_symbol: str = ""
    penny_pilot: bool = True
    trailing_percent: float | None = None
    trail_amount: float | None = None
    lmt_price_offset: float | None = None
    trail_stop_price: float | None = None
    good_till_date: str = ""
    conditions: list[dict[str, Any]] = field(default_factory=list)
    conditions_cancel_order: bool = False
    conditions_ignore_rth: bool = False
    conditions_zh: str = ""
    oca_pair: bool = False
    planned_take_profit_price: float | None = None
    source: str = "ticket"
    utterance: str = ""


def _side(raw: Any) -> str:
    text = str(raw or "").strip().upper()
    return {
        "BUY": "BUY",
        "SELL": "SELL",
        "买": "BUY",
        "买入": "BUY",
        "卖": "SELL",
        "卖出": "SELL",
    }.get(text, "")


def _reference(market: TicketMarket) -> float:
    if market.last > 0:
        return market.last
    if market.bid > 0 and market.ask > 0:
        return (market.bid + market.ask) / 2
    return 0.0


def _round_px(price: float, market: TicketMarket) -> float:
    if market.sec_type == "OPT":
        tick = tick_from_increments(price, market.tick_increments, penny_pilot=market.penny_pilot)
        return round_to_tick(price, tick)
    return round_stock_limit(price)


def _spread_warning(market: TicketMarket) -> str:
    if market.sec_type != "OPT":
        return ""
    if market.bid > 0 and market.ask > market.bid:
        mid = (market.bid + market.ask) / 2.0
        if mid > 0 and (market.ask - market.bid) / mid > 0.15:
            return f"买卖价差较宽（买一 {market.bid:.2f} / 卖一 {market.ask:.2f}），建议使用中间价 {mid:.2f}"
    return ""


def _contract_label(symbol: str, market: TicketMarket) -> str:
    if market.sec_type == "OPT":
        right_zh = "Call" if market.right == "C" else "Put"
        exp = market.expiry
        exp_fmt = f"{exp[:4]}-{exp[4:6]}-{exp[6:8]}" if len(exp) == 8 else exp
        return f"{symbol} {exp_fmt} {market.strike:g} {right_zh}"
    return f"{market.name} {symbol}".strip()


def _sheet(
    *,
    symbol: str,
    market: TicketMarket,
    side: str,
    intent: str,
    qty: float,
    order_type: str,
    price_zh: str,
    tif: str,
    outside_rth: bool,
    notional: float,
    commission: float,
    legs: list[dict[str, Any]],
    conditions_zh: str = "",
    warnings: list[str] | None = None,
    utterance: str = "",
) -> dict[str, Any]:
    buy = side == "BUY"
    side_zh = "买入" if buy else "卖出"
    if intent == "close":
        intent_zh = "平仓"
        direction_zh = f"{side_zh}平仓"
    elif intent == "oca_tp_sl":
        intent_zh = "持仓止盈止损"
        direction_zh = f"{side_zh}平仓（OCA 二选一）"
    else:
        intent_zh = "开仓"
        direction_zh = side_zh
    type_zh = _TYPE_ZH.get(order_type, order_type)
    unit_zh = "张" if market.sec_type == "OPT" else "股"
    rows: list[list[str]] = []
    if utterance:
        rows.append(["语音指令", utterance])
    rows.extend(
        [
            ["标的", _contract_label(symbol, market)],
            ["方向", direction_zh],
            ["开平", intent_zh],
            ["数量", f"{qty:g} {unit_zh}"],
            ["类型", type_zh],
            ["价格", price_zh],
        ]
    )
    if conditions_zh:
        rows.append(["触发条件", conditions_zh])
    rows.append(["有效期", tif + (" · 盘前盘后" if outside_rth else "")])
    notional_label = "预估权利金" if market.sec_type == "OPT" else "预估金额"
    rows.append([notional_label, f"{_money(notional)} USD" if notional > 0 else "按成交价"])
    rows.append(["预估佣金", f"{_money(commission)} USD"])
    if market.sec_type == "OPT" and (market.iv is not None or market.delta is not None):
        bits = []
        if market.delta is not None:
            bits.append(f"Δ {market.delta:+.2f}")
        if market.iv is not None:
            bits.append(f"IV {market.iv * 100:.1f}%")
        rows.append(["期权指标", " · ".join(bits)])
    for leg in legs:
        if leg.get("role") == "parent":
            continue
        leg_side_zh = "买入" if leg.get("side") == "BUY" else "卖出"
        label = "止盈" if leg.get("role") == "take_profit" else "止损"
        if leg.get("order_type") == "STP LMT":
            detail = f"{leg_side_zh} {float(leg['qty']):g} {unit_zh} · 触发 {float(leg['stop_price']):.2f} / 限价 {float(leg['limit_price']):.2f}"
        else:
            detail = f"{leg_side_zh} {float(leg['qty']):g} {unit_zh} · 限价 {float(leg['limit_price']):.2f}"
        rows.append([label, detail])
    warn_list = [w for w in (warnings or []) if w]
    if warn_list:
        rows.append(["提示", "；".join(warn_list)])
    return {
        "symbol": symbol,
        "name": market.name or symbol,
        "sec_type": market.sec_type,
        "expiry": market.expiry,
        "strike": market.strike,
        "right": market.right,
        "side": side,
        "side_zh": side_zh,
        "intent": intent,
        "intent_zh": intent_zh,
        "direction_zh": direction_zh,
        "qty": qty,
        "order_type": order_type,
        "order_type_zh": type_zh,
        "price_zh": price_zh,
        "tif": tif,
        "outside_rth": outside_rth,
        "notional": notional,
        "notional_zh": f"{_money(notional)} USD",
        "commission": commission,
        "commission_zh": f"{_money(commission)} USD",
        "conditions_zh": conditions_zh,
        "legs": legs,
        "rows": rows,
        "warnings": warn_list,
        "utterance": utterance,
        "confirmation_waived": False,
    }


def prepare_ticket(
    raw: dict | None,
    market: TicketMarket,
    *,
    now: datetime,
    resolve_stock_con_id: Callable[[str], tuple[int, str]] | None = None,
) -> tuple[PreparedTicket | None, str]:
    """把下单区/语音载荷收成核对单。不合格就不出核对单、也不报单。"""
    data = dict(raw or {})
    blocked = _forbidden(data)
    if blocked:
        return None, "不处理出入金、转账、账户权限，也不接受跳过确认"
    if str(data.get("sec_type") or "").strip().upper() == "BAG" or data.get("combo_legs"):
        return None, "多腿组合单（BAG）本阶段暂未开放"
    symbol = clean_symbol(data.get("symbol"))
    if not symbol:
        return None, "标的要填美股代码，例如 AAPL"

    sec_type = str(data.get("sec_type") or market.sec_type or "STK").strip().upper()
    if sec_type not in {"STK", "OPT"}:
        return None, "标的只支持正股（STK）或单腿期权（OPT）"
    market.sec_type = sec_type
    if sec_type == "OPT":
        expiry = str(data.get("expiry") or market.expiry or "").replace("-", "").strip()
        right = str(data.get("right") or market.right or "").strip().upper()[:1]
        strike = _num(data.get("strike"))
        if strike is None:
            strike = market.strike if market.strike > 0 else None
        if not _EXPIRY.fullmatch(expiry):
            return None, "期权到期日格式应为 YYYYMMDD"
        if right not in {"C", "P"}:
            return None, "期权方向请选看涨（C）或看跌（P）"
        if strike is None or strike <= 0:
            return None, "期权行权价必须大于 0"
        market.expiry = expiry
        market.right = right
        market.strike = float(strike)
        market.multiplier = int(market.multiplier or 100)
    else:
        market.multiplier = 1

    raw_intent = str(data.get("intent") or "").strip().lower()
    order_type = _norm_type(data.get("order_type") or ("OCA" if raw_intent == "oca_tp_sl" else "LMT"))
    intent = "oca_tp_sl" if (raw_intent == "oca_tp_sl" or order_type == "OCA") else ("close" if raw_intent == "close" else "open")

    allowed_types = ENABLED_OPT_TYPES if sec_type == "OPT" else ENABLED_TYPES
    if order_type not in allowed_types:
        if sec_type == "OPT" and order_type in {"MKT", "MIT", "MOC", "LOC", "STP", "TRAIL"}:
            return None, f"期权为防宽价差滑点不允许 {order_type}，请改用限价单（LMT）或止损限价单"
        return None, f"不支持的订单类型：{order_type}"

    tif = str(data.get("tif") or "DAY").strip().upper()
    if tif not in ENABLED_TIFS:
        return None, "有效期只支持 DAY、GTC、IOC 和 GTD"
    good_till_date = ""
    if tif == "GTD":
        good_till_date = normalize_ib_time(data.get("good_till_date"))
        if not good_till_date:
            return None, "GTD 订单必须填写有效截止时间"
    if order_type in {"MOC", "LOC"}:
        tif = "DAY"

    outside = _flag(data.get("outside_rth"))
    if sec_type == "OPT":
        if outside:
            return None, "期权不允许盘前盘后"
        outside = False
    elif outside and order_type not in {"LMT", "STP LMT"}:
        return None, "盘前盘后仅支持限价（LMT）或止损限价（STP LMT）"

    source = "voice_ticket" if str(data.get("source") or "") == "voice_ticket" else "ticket"
    utterance = str(data.get("utterance") or "").strip()
    ref = _reference(market)
    mult = float(market.multiplier or (100 if sec_type == "OPT" else 1))

    # 汇总普通条件 + 正股触发期权快捷条件
    raw_conds = list(data.get("conditions") or [])
    und_trig = data.get("underlying_trigger")
    if isinstance(und_trig, dict) and und_trig.get("price") not in (None, ""):
        raw_conds.insert(
            0,
            {
                "k": "px",
                "op": und_trig.get("op") or "le",
                "v": und_trig.get("price"),
                "symbol": symbol,
                "con_id": int(und_trig.get("con_id") or market.underlying_con_id or 0),
                "exchange": "SMART",
                "trigger_method": int(und_trig.get("trigger_method") or 0),
                "is_underlying": True,
                "conj": "and",
            },
        )
    cancel_on_met = _flag(data.get("conditions_cancel_order"))
    ignore_rth = _flag(data.get("conditions_ignore_rth"))
    norm_conds, cond_err = normalize_conditions(
        raw_conds,
        default_symbol=symbol,
        default_con_id=int(market.con_id or 0),
        default_exchange="SMART",
        resolve_stock_con_id=resolve_stock_con_id,
    )
    if cond_err:
        return None, cond_err
    compat_err = validate_conditions_for_order_type(order_type, norm_conds, cancel_on_met=cancel_on_met)
    if compat_err:
        return None, compat_err
    conditions_zh = describe_conditions_zh(norm_conds, cancel_on_met=cancel_on_met, ignore_rth=ignore_rth)

    # 1) 已有持仓独立挂 OCA 二选一止盈止损组
    pos_qty = float(market.position_qty or 0.0)
    avail_close = (
        abs(pos_qty)
        if market.available_close_qty is None
        else max(0.0, float(market.available_close_qty))
    )
    if intent == "oca_tp_sl":
        if norm_conds:
            return None, "持仓止盈止损 OCA 组暂不叠加额外条件"
        if abs(pos_qty) <= 1e-9:
            return None, "没有持仓，无法挂持仓止盈止损 OCA"
        if avail_close <= 1e-9:
            return None, "当前持仓已全部被在途平仓/止盈止损挂单占用，可平仓数为 0"
        qty_raw = _num(data.get("qty"))
        if qty_raw is None:
            qty = float(round(avail_close))
        else:
            if qty_raw <= 0:
                return None, "止盈止损 OCA 数量要大于 0"
            if abs(qty_raw - round(qty_raw)) > 1e-6:
                return None, "数量必须是整数"
            qty = float(round(qty_raw))
        if qty > avail_close + 1e-9:
            return None, f"止盈止损 OCA 数量（{int(qty)}）超过当前可用可平仓数量（{int(avail_close)}）"
        side = "SELL" if pos_qty > 0 else "BUY"
        tp = _num(data.get("take_profit_price"))
        sl = _num(data.get("stop_loss_price"))
        sl_limit = _num(data.get("stop_loss_limit"))
        if tp is None or tp <= 0 or sl is None or sl <= 0:
            return None, "持仓止盈止损 OCA 必须同时填止盈价和止损触发价"
        if sl_limit is None or sl_limit <= 0:
            sl_limit = sl
        tp_px = _round_px(float(tp), market)
        sl_px = _round_px(float(sl), market)
        sl_lmt = _round_px(float(sl_limit), market)
        if side == "SELL":
            if ref > 0 and tp_px <= ref:
                return None, f"多头止盈价（{tp_px:.2f}）应高于现价（{ref:.2f}）"
            if ref > 0 and sl_px >= ref:
                return None, f"多头止损触发价（{sl_px:.2f}）应低于现价（{ref:.2f}）"
            if sl_lmt > sl_px + 1e-9:
                return None, "卖出止损限价必须小于或等于触发价"
        else:
            if ref > 0 and tp_px >= ref:
                return None, f"空头止盈价（{tp_px:.2f}）应低于现价（{ref:.2f}）"
            if ref > 0 and sl_px <= ref:
                return None, f"空头止损触发价（{sl_px:.2f}）应高于现价（{ref:.2f}）"
            if sl_lmt < sl_px - 1e-9:
                return None, "买入止损限价必须大于或等于触发价"
        legs = [
            {
                "role": "take_profit",
                "side": side,
                "order_type": "LMT",
                "qty": qty,
                "limit_price": tp_px,
                "stop_price": None,
                "notional_usd": qty * tp_px * mult,
            },
            {
                "role": "stop",
                "side": side,
                "order_type": "STP LMT",
                "qty": qty,
                "limit_price": sl_lmt,
                "stop_price": sl_px,
                "notional_usd": qty * sl_lmt * mult,
            },
        ]
        notional = qty * tp_px * mult
        commission = estimated_commission(qty, tp_px, sec_type=sec_type)
        warnings = [GAP_WARNING_ZH, GTC_REMINDER_ZH if tif == "GTC" else "", _spread_warning(market)]
        prepared = PreparedTicket(
            symbol=symbol,
            side=side,
            intent="oca_tp_sl",
            qty=qty,
            order_type="OCA",
            limit_price=tp_px,
            stop_price=sl_px,
            tif=tif,
            outside_rth=False,
            notional=notional,
            commission=commission,
            legs=legs,
            gap_warning_zh=GAP_WARNING_ZH,
            sec_type=sec_type,
            expiry=market.expiry,
            strike=market.strike,
            right=market.right,
            multiplier=int(mult),
            trading_class=market.trading_class,
            local_symbol=market.local_symbol,
            penny_pilot=market.penny_pilot,
            good_till_date=good_till_date,
            oca_pair=True,
            source=source,
            utterance=utterance,
        )
        prepared.sheet = _sheet(
            symbol=symbol,
            market=market,
            side=side,
            intent="oca_tp_sl",
            qty=qty,
            order_type="OCA",
            price_zh=f"止盈 {tp_px:.2f} / 止损 {sl_px:.2f}（限 {sl_lmt:.2f}）",
            tif=tif,
            outside_rth=False,
            notional=notional,
            commission=commission,
            legs=legs,
            warnings=warnings,
            utterance=utterance,
        )
        return prepared, ""

    # 2) 平仓快捷模式（支持部分平仓 + 限价/止损限价/移动止损限价 + 有效期）
    if intent == "close":
        if abs(market.position_qty) <= 1e-9:
            return None, "没有持仓"
        if avail_close <= 1e-9:
            return None, "当前持仓已全部被在途平仓/止盈止损挂单占用，请先撤单后再平仓"
        side = "SELL" if market.position_qty > 0 else "BUY"
        qty_raw = _num(data.get("qty"))
        if qty_raw is None:
            qty = float(round(avail_close))
        else:
            if qty_raw <= 0:
                return None, "平仓数量要大于 0"
            if abs(qty_raw - round(qty_raw)) > 1e-6:
                return None, "平仓数量要是整数"
            qty = float(round(qty_raw))
            if qty > avail_close + 1e-9:
                return None, f"平仓数量（{int(qty)}）超过当前可用可平仓数量（{int(avail_close)}）"
        outside = False
    else:
        side = _side(data.get("side"))
        if not side:
            return None, "方向要选买或卖"
        qty_raw = _num(data.get("qty"))
        if qty_raw is None or qty_raw <= 0:
            return None, "数量要大于 0"
        if abs(qty_raw - round(qty_raw)) > 1e-6:
            return None, "数量要是整数"
        qty = float(round(qty_raw))

    # 3) 建仓限价附带止盈止损括号单（正股限买入限价；期权支持买入/卖出限价，且在 tick 取整后校验方向）
    take_on = _flag(data.get("take_profit"))
    stop_on = _flag(data.get("stop_loss"))
    if take_on or stop_on:
        if norm_conds:
            return None, "附带止盈止损的括号单暂不支持叠加条件触发"
        if intent == "close":
            return None, "平仓不附带止盈止损，请改用持仓止盈止损 OCA"
        if order_type != "LMT" or (side != "BUY" and not (sec_type == "OPT" and side == "SELL")):
            return None, "建仓附带止盈止损只附在买入限价上（期权另支持卖出限价开仓）"
        limit_raw = _num(data.get("limit_price"))
        if limit_raw is None:
            limit_raw = _num(data.get("price"))
        if limit_raw is None or limit_raw <= 0:
            return None, "限价要大于 0"
        tp_px: float | None = None
        sl_px: float | None = None
        sl_lmt: float | None = None
        if take_on:
            tp = _num(data.get("take_profit_price"))
            if tp is None or tp <= 0:
                return None, "止盈价要大于 0"
            tp_px = _round_px(float(tp), market)
        if stop_on:
            sl = _num(data.get("stop_loss_price"))
            sl_limit = _num(data.get("stop_loss_limit"))
            if sl is None or sl <= 0:
                return None, "止损触发价要大于 0"
            if sl_limit is None or sl_limit <= 0:
                sl_limit = sl
            sl_px = _round_px(float(sl), market)
            sl_lmt = _round_px(float(sl_limit), market)
        p_px = _round_px(float(limit_raw), market)
        err = bracket_side_error(p_px, tp_px, sl_px, sl_lmt, ref or None, side=side)
        if err:
            return None, err
        child_side = "BUY" if side == "SELL" else "SELL"
        legs = [
            {"role": "parent", "side": side, "order_type": "LMT", "qty": qty, "limit_price": p_px, "stop_price": None, "notional_usd": qty * p_px * mult},
        ]
        if tp_px is not None:
            legs.append(
                {"role": "take_profit", "side": child_side, "order_type": "LMT", "qty": qty, "limit_price": tp_px, "stop_price": None, "notional_usd": qty * tp_px * mult}
            )
        if sl_px is not None and sl_lmt is not None:
            legs.append(
                {"role": "stop", "side": child_side, "order_type": "STP LMT", "qty": qty, "limit_price": sl_lmt, "stop_price": sl_px, "notional_usd": qty * sl_lmt * mult}
            )
        short_opt_no_sl_warn = (
            "期权卖出开仓仅附带止盈单、未设止损保护，若标的逆向波动存在裸空敞口风险"
            if (sec_type == "OPT" and side == "SELL" and take_on and not stop_on)
            else ""
        )
        notional = qty * p_px * mult
        commission = estimated_commission(qty, p_px, sec_type=sec_type)
        warnings = [
            GAP_WARNING_ZH if stop_on else "",
            short_opt_no_sl_warn,
            GTC_REMINDER_ZH if tif == "GTC" else "",
            _spread_warning(market),
        ]
        prepared = PreparedTicket(
            symbol=symbol,
            side=side,
            intent=intent,
            qty=qty,
            order_type="LMT",
            limit_price=p_px,
            stop_price=None,
            tif=tif,
            outside_rth=outside,
            notional=notional,
            commission=commission,
            legs=legs,
            gap_warning_zh=GAP_WARNING_ZH if stop_on else "",
            note=marketable_note(side, p_px, ref or None),
            sec_type=sec_type,
            expiry=market.expiry,
            strike=market.strike,
            right=market.right,
            multiplier=int(mult),
            trading_class=market.trading_class,
            local_symbol=market.local_symbol,
            penny_pilot=market.penny_pilot,
            good_till_date=good_till_date,
            source=source,
            utterance=utterance,
        )
        prepared.sheet = _sheet(
            symbol=symbol,
            market=market,
            side=side,
            intent=intent,
            qty=qty,
            order_type="LMT",
            price_zh=f"{p_px:.2f}",
            tif=tif,
            outside_rth=outside,
            notional=notional,
            commission=commission,
            legs=legs,
            warnings=warnings,
            utterance=utterance,
        )
        return prepared, ""

    # 4) 普通单腿单（含 LMT / MKT / STP LMT / LIT / MIT / TRAIL LIMIT / MOC / LOC + 可选云端条件）
    limit_raw = _num(data.get("limit_price"))
    if limit_raw is None:
        limit_raw = _num(data.get("price"))
    stop_raw = _num(data.get("stop_price"))
    if stop_raw is None:
        stop_raw = _num(data.get("trigger_price"))
    trailing_pct = _num(data.get("trailing_percent"))
    trail_amt = _num(data.get("trail_amount"))
    lmt_offset = _num(data.get("lmt_price_offset"))
    if lmt_offset is None:
        lmt_offset = _num(data.get("limit_offset"))
    trail_stop_px = _num(data.get("trail_stop_price"))
    if trail_stop_px is None and order_type in {"TRAIL", "TRAIL LIMIT"}:
        trail_stop_px = stop_raw

    limit_px = 0.0
    stop_px: float | None = None
    price_zh = ""
    basis_px = ref
    gap_warn = ""

    if order_type in {"LMT", "LOC"}:
        if limit_raw is None or limit_raw <= 0:
            return None, "限价要大于 0"
        limit_px = _round_px(float(limit_raw), market)
        basis_px = limit_px
        price_zh = f"{limit_px:.2f}"
    elif order_type in {"MKT", "MOC"}:
        limit_px = 0.0
        price_zh = "市价" if order_type == "MKT" else "收盘市价"
    elif order_type == "STP":
        if stop_raw is None or stop_raw <= 0:
            return None, "止损单要填触发价"
        stop_px = _round_px(float(stop_raw), market)
        basis_px = stop_px
        price_zh = f"触发 {stop_px:.2f} / 市价"
        gap_warn = GAP_WARNING_ZH
    elif order_type == "STP LMT":
        if stop_raw is None or stop_raw <= 0:
            return None, "止损限价要填触发价"
        if limit_raw is None or limit_raw <= 0:
            return None, "止损限价要填限价"
        err = stop_side_error(side, float(stop_raw), float(limit_raw), ref or None)
        if err:
            return None, err
        stop_px = _round_px(float(stop_raw), market)
        limit_px = _round_px(float(limit_raw), market)
        basis_px = limit_px
        price_zh = f"触发 {stop_px:.2f} / 限价 {limit_px:.2f}"
        gap_warn = GAP_WARNING_ZH
    elif order_type == "LIT":
        if stop_raw is None or stop_raw <= 0:
            return None, "触及限价单（LIT）要填触发价"
        if limit_raw is None or limit_raw <= 0:
            return None, "触及限价单（LIT）要填限价"
        stop_px = _round_px(float(stop_raw), market)
        limit_px = _round_px(float(limit_raw), market)
        basis_px = limit_px
        price_zh = f"触及 {stop_px:.2f} / 限价 {limit_px:.2f}"
    elif order_type == "MIT":
        if stop_raw is None or stop_raw <= 0:
            return None, "触及市价单（MIT）要填触发价"
        stop_px = _round_px(float(stop_raw), market)
        basis_px = stop_px
        price_zh = f"触及 {stop_px:.2f} / 市价"
    elif order_type == "TRAIL":
        has_pct = trailing_pct is not None and trailing_pct > 0
        has_amt = trail_amt is not None and trail_amt > 0
        if has_pct and has_amt:
            return None, "追踪止损的追踪比例和追踪金额请二选一"
        if not has_pct and not has_amt:
            return None, "追踪止损必须填追踪比例（%）或追踪金额（$）"
        if has_pct and float(trailing_pct) >= 100:
            return None, "追踪比例必须小于 100%"
        trail_desc = f"回撤 {float(trailing_pct):g}%" if has_pct else f"回撤 ${float(trail_amt):.2f}"
        price_zh = f"{trail_desc} / 市价"
        gap_warn = GAP_WARNING_ZH
        if trail_stop_px is not None and trail_stop_px > 0:
            trail_stop_px = _round_px(float(trail_stop_px), market)
            price_zh += f"（初始触发 {trail_stop_px:.2f}）"
        else:
            trail_stop_px = None
        if not has_pct:
            trailing_pct = None
        if not has_amt:
            trail_amt = None
    elif order_type == "TRAIL LIMIT":
        has_pct = trailing_pct is not None and trailing_pct > 0
        has_amt = trail_amt is not None and trail_amt > 0
        if has_pct and has_amt:
            return None, "移动止损限价的追踪比例和追踪金额请二选一"
        if not has_pct and not has_amt:
            return None, "移动止损限价必须填追踪比例（%）或追踪金额（$）"
        if has_pct and float(trailing_pct) >= 100:
            return None, "追踪比例必须小于 100%"
        offset = 0.0 if lmt_offset is None else round(float(lmt_offset), 4)
        lmt_offset = offset
        trail_desc = f"回撤 {float(trailing_pct):g}%" if has_pct else f"回撤 ${float(trail_amt):.2f}"
        price_zh = f"{trail_desc} / 限价偏移 {offset:g}"
        gap_warn = GAP_WARNING_ZH
        if trail_stop_px is not None and trail_stop_px > 0:
            trail_stop_px = _round_px(float(trail_stop_px), market)
            price_zh += f"（初始触发 {trail_stop_px:.2f}）"
        else:
            trail_stop_px = None
        if not has_pct:
            trailing_pct = None
        if not has_amt:
            trail_amt = None

    # 校验 VWRA 伦敦时段等基础规则（仅对普通 STK LMT/STP LMT 调用）
    if sec_type == "STK" and order_type in {"LMT", "STP LMT"} and tif in {"DAY", "GTC"}:
        checked = apply_order_policy(
            _policy_spec(symbol, order_type, tif, outside, stop_px),
            now=now,
            qty=qty,
            raw_limit=float(limit_px),
        )
        if not checked.ok:
            return None, "；".join(checked.errors)
        limit_px = float(checked.limit_price)

    notional = abs(qty) * basis_px * mult if basis_px > 0 else 0.0
    commission = estimated_commission(qty, basis_px or 1.0, sec_type=sec_type)
    warnings = [
        gap_warn,
        GTC_REMINDER_ZH if tif == "GTC" else "",
        _spread_warning(market),
        marketable_note(side, limit_px, ref or None) if order_type == "LMT" else "",
    ]
    prepared = PreparedTicket(
        symbol=symbol,
        side=side,
        intent=intent,
        qty=qty,
        order_type=order_type,
        limit_price=limit_px,
        stop_price=stop_px,
        tif=tif,
        outside_rth=outside,
        notional=notional,
        commission=commission,
        gap_warning_zh=gap_warn,
        note=marketable_note(side, limit_px, ref or None) if order_type == "LMT" else "",
        sec_type=sec_type,
        expiry=market.expiry,
        strike=market.strike,
        right=market.right,
        multiplier=int(mult),
        trading_class=market.trading_class,
        local_symbol=market.local_symbol,
        penny_pilot=market.penny_pilot,
        trailing_percent=trailing_pct,
        trail_amount=trail_amt,
        lmt_price_offset=lmt_offset,
        trail_stop_price=trail_stop_px,
        good_till_date=good_till_date,
        conditions=norm_conds,
        conditions_cancel_order=cancel_on_met,
        conditions_ignore_rth=ignore_rth,
        conditions_zh=conditions_zh,
        planned_take_profit_price=_num(data.get("planned_take_profit_price")),
        source=source,
        utterance=utterance,
    )
    prepared.sheet = _sheet(
        symbol=symbol,
        market=market,
        side=side,
        intent=intent,
        qty=qty,
        order_type=order_type,
        price_zh=price_zh,
        tif=tif,
        outside_rth=outside,
        notional=notional,
        commission=commission,
        legs=[],
        conditions_zh=conditions_zh,
        warnings=warnings,
        utterance=utterance,
    )
    if confirmation_waived(notional):
        return None, "任何金额都要确认"
    return prepared, ""


def _policy_spec(symbol: str, order_type: str, tif: str, outside: bool, stop: float | None) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "symbol": symbol,
        "sec_type": "STK",
        "exchange": "SMART",
        "currency": "USD",
        "order_type": order_type,
        "tif": tif,
        "outside_rth": bool(outside),
        "protective_stop": order_type == "STP LMT",
    }
    if stop not in (None, ""):
        spec["stop_price"] = stop
    return spec
