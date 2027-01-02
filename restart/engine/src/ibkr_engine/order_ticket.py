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
from ibkr_engine.clock import ET
from ibkr_engine.order_algo import describe_algo_sheet_rows, normalize_ticket_algo
from ibkr_engine.order_policy import GAP_WARNING_ZH, apply_order_policy, gap_lost, opg_ticket_warnings, option_tick, round_option_limit, round_stock_limit, round_to_tick, validate_opg_ticket
from ibkr_engine.position_protection import _get, waiting_for_parent
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.share_qty import FRACTION_ONLY, whole_shares
from ibkr_engine.trading.conditions import (
    DEFAULT_UNDERLYING_TRIGGER_METHOD,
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
    ("TRAIL LIMIT", "追踪止损限价", "TRAIL LIMIT", True),
    ("MOC", "收盘市价", "MOC", True),
    ("LOC", "收盘限价", "LOC", True),
    ("OCA", "持仓止盈止损", "OCA", True),
)
ENABLED_TIFS = frozenset({"DAY", "GTC", "IOC", "GTD", "OPG"})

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
    "LMT": "限价",
    "MKT": "市价",
    "STP": "止损",
    "STP LMT": "止损限价",
    "LIT": "触及限价",
    "MIT": "触及市价",
    "TRAIL": "追踪止损",
    "TRAIL LIMIT": "追踪限价",
    "MOC": "收盘市价",
    "LOC": "收盘限价",
    "OCA": "止盈止损",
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
            {"id": "OPG", "enabled": True},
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
        return _pmsg("ticket.bot_actor_blocked")
    if channel == "voice":
        if "可以" not in str(data.get("utterance") or ""):
            return _pmsg("ticket.voice_confirm_word")
        return ""
    if channel == "panel":
        return ""
    return _pmsg("ticket.confirm_channel_only")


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
    position_query_failed: bool = False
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
    gateway_server_version: int = 0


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
    """扣减在途同向平仓委托后的净可平仓数量（同一非空 OCA 组只计 max(remaining) 一次；主单还没成交的附带单不计）。"""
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
        if rem_val <= 1e-9 or waiting_for_parent(ord_obj, open_orders):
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
    include_early: bool = False
    child_outside_rth: bool = False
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
    expected_cancel_keys: list[str] = field(default_factory=list)
    use_price_mgmt_algo: bool | None = None
    algo_strategy: str = ""
    adaptive_priority: str = ""


def _finalize_ticket_algo(prepared: PreparedTicket, data: dict[str, Any]) -> tuple[PreparedTicket | None, str]:
    algo_cfg, algo_err = normalize_ticket_algo(
        data, sec_type=prepared.sec_type, order_type=prepared.order_type, tif=prepared.tif,
        outside_rth=prepared.outside_rth, has_child_legs=bool(prepared.legs) and not prepared.oca_pair,
        oca_pair=prepared.oca_pair, intent=prepared.intent, has_conditions=bool(prepared.conditions),
    )
    if algo_err or algo_cfg is None:
        return None, algo_err or "执行算法参数无效"
    prepared.use_price_mgmt_algo = algo_cfg["use_price_mgmt_algo"]
    prepared.algo_strategy = algo_cfg["algo_strategy"]
    prepared.adaptive_priority = algo_cfg["adaptive_priority"]
    sh = prepared.sheet
    if isinstance(sh, dict):
        next_tzh, extra_rows = describe_algo_sheet_rows(
            order_type_zh=str(sh.get("order_type_zh") or ""), use_price_mgmt_algo=prepared.use_price_mgmt_algo,
            algo_strategy=prepared.algo_strategy, adaptive_priority=prepared.adaptive_priority,
            order_type=prepared.order_type, oca_pair=prepared.oca_pair,
        )
        sh["order_type_zh"] = next_tzh
        sh["use_price_mgmt_algo"] = prepared.use_price_mgmt_algo
        sh["algo_strategy"] = prepared.algo_strategy
        sh["adaptive_priority"] = prepared.adaptive_priority
        if extra_rows and isinstance(sh.get("rows"), list):
            for row in sh["rows"]:
                if isinstance(row, list) and row and row[0] == "类型":
                    row[1] = next_tzh
            ins = next((i + 1 for i, r in enumerate(sh["rows"]) if isinstance(r, list) and r and r[0] == "有效期"), len(sh["rows"]))
            for offset, er in enumerate(extra_rows):
                sh["rows"].insert(ins + offset, er)
    return prepared, ""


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
            return _pmsg("guard.opt_wide_spread", bid=f"{market.bid:.2f}", ask=f"{market.ask:.2f}", mid=f"{mid:.2f}")
    return ""


def _extended_hours_guards(
    market: TicketMarket,
    *,
    outside_rth: bool,
    limit_price: float,
    now: datetime,
    ref_price: float | None = None,
) -> tuple[list[str], str]:
    """23×5 盘外/全时段双护栏（ADR-0010）：价差 >1.5% 提示；价格偏离 >5% 提示、>20%（LULD）硬拒。"""
    if market.sec_type != "STK":
        return [], ""
    from ibkr_engine.us_session import session_status

    in_ext = bool(session_status(now, for_orders=True).get("extended"))
    if not outside_rth and not in_ext:
        return [], ""
    warns: list[str] = []
    if market.bid > 0 and market.ask > market.bid:
        mid = (market.bid + market.ask) / 2.0
        if mid > 0:
            spread = (market.ask - market.bid) / mid
            if spread > 0.015:
                warns.append(_pmsg("guard.ext_wide_spread", pct=f"{spread * 100:.1f}", bid=f"{market.bid:.2f}", ask=f"{market.ask:.2f}"))
    if outside_rth and limit_price > 0:
        ref = float(ref_price) if (ref_price is not None and ref_price > 0) else _reference(market)
        if ref > 0:
            dev = abs(float(limit_price) - ref) / ref
            if dev > 0.20:
                return [], _pmsg("guard.ext_luld_reject", ref=f"{ref:.2f}", pct=f"{dev * 100:.1f}")
            if dev > 0.05:
                warns.append(_pmsg("guard.ext_price_cage", ref=f"{ref:.2f}", pct=f"{dev * 100:.1f}"))
    return warns, ""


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
    include_early: bool = False,
    conditions_zh: str = "",
    warnings: list[str] | None = None,
    utterance: str = "",
) -> dict[str, Any]:
    buy = side == "BUY"
    side_zh = "买入" if buy else "卖出"
    if intent in {"close", "flatten"}:
        intent_zh = "平仓"
        direction_zh = f"{side_zh}平仓"
    elif intent == "oca_tp_sl":
        intent_zh = "持仓止盈止损"
        direction_zh = f"{side_zh}平仓（OCA 二选一）"
    else:
        intent_zh = "开仓"
        direction_zh = side_zh
    type_zh = _TYPE_ZH.get(order_type, order_type)
    rows: list[list[str]] = []
    if utterance:
        rows.append(["语音指令", utterance])
    rows.extend(
        [
            ["标的", _contract_label(symbol, market)],
            ["方向", direction_zh],
            ["开平", intent_zh],
            ["数量", f"{qty:g}"],
            ["类型", type_zh],
            ["价格", price_zh],
        ]
    )
    if conditions_zh:
        rows.append(["触发条件", conditions_zh])
    tif_core = f"GTD（{getattr(market, '_gtd_label', '')}）" if (tif == "GTD" and getattr(market, "_gtd_label", "")) else tif
    tif_tail = " · 24/7 含周末" if (outside_rth and include_early) else (" · 含盘外" if outside_rth else "")
    rows.append(["有效期", tif_core + tif_tail])
    notional_label = "预估权利金" if market.sec_type == "OPT" else "预估金额"
    rows.append([notional_label, f"${_money(notional)}" if notional > 0 else "按成交价"])
    rows.append(["预估佣金", f"${_money(commission)}"])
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
        leg_cond_zh = str(leg.get("conditions_zh") or "").strip()
        cond_tail = f" · {leg_cond_zh}" if leg_cond_zh else ""
        if leg.get("order_type") == "STP LMT":
            detail = f"{leg_side_zh} {float(leg['qty']):g} · 触发 {float(leg['stop_price']):.2f} / 限价 {float(leg['limit_price']):.2f}"
        else:
            detail = f"{leg_side_zh} {float(leg['qty']):g} · 限价 {float(leg['limit_price']):.2f}{cond_tail}"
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
        "tif_zh": tif_core,
        "outside_rth": outside_rth,
        "include_early": bool(include_early),
        "notional": notional,
        "notional_zh": f"${_money(notional)}" if notional > 0 else "按成交价",
        "commission": commission,
        "commission_zh": f"${_money(commission)}",
        "conditions_zh": conditions_zh,
        "legs": legs,
        "rows": rows,
        "warnings": warn_list,
        "utterance": utterance,
        "confirmation_waived": False,
    }


from ibkr_engine.order_policy import normalize_trading_session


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
        return None, _pmsg("ticket.forbidden_action")
    if str(data.get("sec_type") or "").strip().upper() == "BAG" or data.get("combo_legs"):
        return None, _pmsg("ticket.bag_unsupported")
    symbol = clean_symbol(data.get("symbol"))
    if not symbol:
        return None, _pmsg("ticket.symbol_required")

    sec_type = str(data.get("sec_type") or market.sec_type or "STK").strip().upper()
    if sec_type not in {"STK", "OPT"}:
        return None, _pmsg("ticket.sec_type_only")
    market.sec_type = sec_type
    if sec_type == "OPT":
        expiry = str(data.get("expiry") or market.expiry or "").replace("-", "").strip()
        right = str(data.get("right") or market.right or "").strip().upper()[:1]
        strike = _num(data.get("strike"))
        if strike is None:
            strike = market.strike if market.strike > 0 else None
        if not _EXPIRY.fullmatch(expiry):
            return None, _pmsg("ticket.opt_expiry_fmt")
        if right not in {"C", "P"}:
            return None, _pmsg("ticket.opt_right_only")
        if strike is None or strike <= 0:
            return None, _pmsg("ticket.opt_strike_pos")
        market.expiry = expiry
        market.right = right
        market.strike = float(strike)
        market.multiplier = int(market.multiplier or 100)
    else:
        market.multiplier = 1

    raw_intent = str(data.get("intent") or "").strip().lower()
    order_type = _norm_type(data.get("order_type") or ("OCA" if raw_intent == "oca_tp_sl" else "LMT"))
    if raw_intent == "oca_tp_sl" or order_type == "OCA":
        intent = "oca_tp_sl"
    elif raw_intent == "flatten":
        intent = "flatten"
    elif raw_intent == "close":
        intent = "close"
    else:
        intent = "open"

    allowed_types = ENABLED_OPT_TYPES if sec_type == "OPT" else ENABLED_TYPES
    if order_type not in allowed_types:
        if sec_type == "OPT" and order_type in {"MKT", "MIT", "MOC", "LOC", "STP", "TRAIL"}:
            return None, _pmsg("ticket.opt_slippage_guard", order_type=order_type)
        return None, _pmsg("ticket.unsupported_type", order_type=order_type)

    tif = str(data.get("tif") or "DAY").strip().upper()
    if tif not in ENABLED_TIFS:
        return None, _pmsg("ticket.tif_invalid")
    if order_type in {"MOC", "LOC"} and tif != "DAY":
        return None, _pmsg("ticket.close_tif_day_only")
    good_till_date = ""
    if tif == "GTD":
        good_till_date = normalize_ib_time(data.get("good_till_date"))
        if not good_till_date:
            return None, _pmsg("ticket.gtd_required")
        from zoneinfo import ZoneInfo

        et_tz = ZoneInfo("America/New_York")
        parts = good_till_date.split()
        try:
            gtd_dt = datetime.strptime(f"{parts[0]} {parts[1]}", "%Y%m%d %H:%M:%S").replace(tzinfo=et_tz)
        except Exception:
            return None, _pmsg("ticket.gtd_tz")
        now_et = now.astimezone(et_tz) if now.tzinfo is not None else now.replace(tzinfo=timezone.utc).astimezone(et_tz)
        if gtd_dt <= now_et:
            return None, _pmsg("ticket.gtd_past")
        setattr(market, "_gtd_label", gtd_dt.strftime("%m-%d %H:%M ET"))

    outside, include_early, sess_err = normalize_trading_session(data)
    if sess_err:
        return None, sess_err
    child_outside_rth = _flag(data.get("child_outside_rth"))
    if sec_type == "OPT":
        if outside or child_outside_rth or include_early:
            return None, _pmsg("ticket.opt_no_ext")
        outside = False
        include_early = False
        child_outside_rth = False
    elif outside and order_type not in {"LMT", "STP LMT", "OCA"}:
        return None, _pmsg("ticket.ext_types_only")
    if include_early:
        if symbol == "VWRA":
            return None, "VWRA 仅在伦敦交易所时段交易，不支持美股 24/7 周末时段"
        if order_type not in {"LMT", "OCA"}:
            return None, "24/7 周末时段仅支持美股限价单（LMT）"
        if tif != "DAY":
            return (
                None,
                "IBKR 24/7 含周末时段（EARLY）仅支持当日有效（DAY），不支持撤前有效（GTC）或指定日期；"
                "请改选当日（DAY），或取消勾选 24/7 改用 23×5 盘外",
            )
        gw_sv = int(getattr(market, "gateway_server_version", 0) or 0)
        if 0 < gw_sv < 189:
            return (
                None,
                f"当前 IB Gateway 协议版本过旧（v{gw_sv} < v189），不支持 24/7 / includeOvernight（含 DAY 与 GTC）；"
                "请取消勾选 24/7，或升级 IB Gateway 至 10.54+",
            )
    if tif == "IOC" and outside:
        return None, _pmsg("ticket.ioc_no_ext")
    if tif == "IOC" and intent == "oca_tp_sl":
        return None, _pmsg("ticket.oca_no_ioc")
    if tif == "IOC" and order_type in {"STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"}:
        return None, _pmsg("ticket.trigger_no_ioc", order_type=order_type)
    if tif == "OPG":
        opg_err = validate_opg_ticket(sec_type=sec_type, order_type=order_type, outside_rth=outside, child_outside_rth=child_outside_rth, intent=intent, symbol=symbol)
        if opg_err:
            return None, opg_err

    source = "voice_ticket" if str(data.get("source") or "") == "voice_ticket" else "ticket"
    utterance = str(data.get("utterance") or "").strip()
    ref = _reference(market)
    mult = float(market.multiplier or (100 if sec_type == "OPT" else 1))

    # 汇总普通条件 + 正股触发期权快捷条件（严禁信任客户端传入的 con_id）
    raw_conds: list[dict[str, Any]] = []
    for item in list(data.get("conditions") or []):
        if not isinstance(item, dict):
            return None, "触发条件格式无效"
        copied = dict(item)
        if copied.get("is_underlying"):
            req_cid = int(copied.get("con_id") or 0)
            if sec_type == "OPT" and market.underlying_con_id > 0:
                if req_cid > 0 and req_cid != int(market.underlying_con_id):
                    return None, "正股触发条件的合约号与标的正股不匹配"
                copied["con_id"] = int(market.underlying_con_id)
            if not copied.get("symbol"):
                copied["symbol"] = symbol
            if copied.get("trigger_method") in (None, ""):
                copied["trigger_method"] = DEFAULT_UNDERLYING_TRIGGER_METHOD
        raw_conds.append(copied)
    und_trig = data.get("underlying_trigger")
    if isinstance(und_trig, dict) and und_trig.get("price") not in (None, ""):
        req_cid = int(und_trig.get("con_id") or 0)
        srv_cid = int(market.underlying_con_id or 0) if sec_type == "OPT" else int(market.underlying_con_id or market.con_id or 0)
        if req_cid > 0 and srv_cid > 0 and req_cid != srv_cid:
            return None, "正股触发条件的合约号与标的正股不匹配"
        tm_val = (
            int(und_trig["trigger_method"])
            if und_trig.get("trigger_method") not in (None, "")
            else DEFAULT_UNDERLYING_TRIGGER_METHOD
        )
        raw_conds.insert(
            0,
            {
                "k": "px",
                "op": und_trig.get("op") or "le",
                "v": und_trig.get("price"),
                "symbol": symbol,
                "con_id": srv_cid,
                "exchange": "SMART",
                "trigger_method": tm_val,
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
        forbid_con_id=int(market.con_id or 0) if sec_type == "OPT" else 0,
    )
    if cond_err:
        return None, cond_err
    if tif == "IOC" and norm_conds:
        return None, "条件单不支持即成即撤（IOC）"
    if tif == "OPG" and norm_conds:
        return None, "开盘竞价（OPG）不支持叠加触发条件"
    compat_err = validate_conditions_for_order_type(order_type, norm_conds, cancel_on_met=cancel_on_met)
    if compat_err:
        return None, compat_err
    conditions_zh = describe_conditions_zh(norm_conds, cancel_on_met=cancel_on_met, ignore_rth=ignore_rth)

    def _norm_child_und_conds(raw_list: Any, raw_trig: Any, *, label: str) -> tuple[list[dict[str, Any]], str, str]:
        items: list[dict[str, Any]] = []
        if isinstance(raw_trig, dict) and raw_trig.get("price") not in (None, ""):
            req_cid = int(raw_trig.get("con_id") or 0)
            if sec_type == "OPT" and market.underlying_con_id > 0 and req_cid > 0 and req_cid != int(market.underlying_con_id):
                return [], "", f"{label}正股触发条件的合约号与标的正股不匹配"
            items.append(
                {
                    "k": "px",
                    "op": raw_trig.get("op") or "ge",
                    "v": raw_trig.get("price"),
                    "symbol": symbol,
                    "con_id": int(market.underlying_con_id or 0),
                    "exchange": "SMART",
                    "trigger_method": (
                        int(raw_trig["trigger_method"])
                        if raw_trig.get("trigger_method") not in (None, "")
                        else DEFAULT_UNDERLYING_TRIGGER_METHOD
                    ),
                    "is_underlying": True,
                    "conj": "and",
                }
            )
        for c in list(raw_list or []):
            if not isinstance(c, dict):
                return [], "", f"{label}触发条件格式无效"
            copied = dict(c)
            req_cid = int(copied.get("con_id") or 0)
            if sec_type == "OPT" and market.underlying_con_id > 0:
                if req_cid > 0 and req_cid != int(market.underlying_con_id):
                    return [], "", f"{label}正股触发条件的合约号与标的正股不匹配"
                copied["con_id"] = int(market.underlying_con_id)
            copied["symbol"] = symbol
            copied["is_underlying"] = True
            if copied.get("trigger_method") in (None, ""):
                copied["trigger_method"] = DEFAULT_UNDERLYING_TRIGGER_METHOD
            items.append(copied)
        if not items:
            return [], "", ""
        if len(items) > 1:
            return [], "", f"{label}子腿最多支持 1 条正股价格触发条件"
        if str(items[0].get("k") or "").strip().lower() not in {"px", "price", "价格"}:
            return [], "", f"{label}子腿仅支持正股价格（px）触发条件"
        normed, err_msg = normalize_conditions(
            items,
            default_symbol=symbol,
            default_con_id=0,
            default_exchange="SMART",
            resolve_stock_con_id=resolve_stock_con_id,
            forbid_con_id=int(market.con_id or 0) if sec_type == "OPT" else 0,
        )
        if err_msg:
            return [], "", err_msg
        return normed, describe_conditions_zh(normed, cancel_on_met=False, ignore_rth=False), ""

    # 1) 已有持仓保护：支持单腿（仅止盈/仅止损）或双腿独立 OCA 二选一止盈止损组，多头期权可选正股价格条件触发
    pos_qty = float(market.position_qty or 0.0)
    avail_close = (
        abs(pos_qty)
        if market.available_close_qty is None
        else max(0.0, float(market.available_close_qty))
    )
    if intent == "oca_tp_sl":
        if norm_conds:
            return None, "持仓保护 OCA 顶层不支持叠加额外条件（多头期权请使用逐腿正股触发条件）"
        if abs(pos_qty) <= 1e-9:
            return None, "没有持仓，无法挂持仓止盈止损 OCA"
        if avail_close <= 1e-9:
            return None, "当前持仓已全部被在途平仓/止盈止损挂单占用，可平仓数为 0"
        qty_raw = _num(data.get("qty"))
        if qty_raw is None:
            if (qty := whole_shares(avail_close)) <= 0:
                return None, FRACTION_ONLY
        else:
            if qty_raw <= 0:
                return None, "止盈止损 OCA 数量要大于 0"
            if abs(qty_raw - round(qty_raw)) > 1e-6:
                return None, "数量必须是整数"
            qty = float(round(qty_raw))
        if qty > avail_close + 1e-9:
            return None, _pmsg("ticket.exceed_avail_close", qty=int(qty), avail=int(avail_close))
        side = "SELL" if pos_qty > 0 else "BUY"

        has_tp_flag = "take_profit" in data and data.get("take_profit") is not None
        has_sl_flag = "stop_loss" in data and data.get("stop_loss") is not None
        tp_raw = _num(data.get("take_profit_price"))
        sl_raw = _num(data.get("stop_loss_price"))
        sl_lmt_raw = _num(data.get("stop_loss_limit"))
        if has_tp_flag or has_sl_flag:
            tp_on = _flag(data.get("take_profit")) if has_tp_flag else False
            sl_on = _flag(data.get("stop_loss")) if has_sl_flag else False
        else:
            tp_on = True
            sl_on = True
        if not tp_on and not sl_on:
            return None, "持仓保护至少需要勾选止盈或止损之一"

        tp_conds, tp_conds_zh, tp_cond_err = _norm_child_und_conds(
            data.get("take_profit_conditions"),
            data.get("take_profit_underlying_trigger"),
            label="止盈",
        )
        if tp_cond_err:
            return None, tp_cond_err
        sl_conds, sl_conds_zh, sl_cond_err = _norm_child_und_conds(
            data.get("stop_loss_conditions"),
            data.get("stop_loss_underlying_trigger"),
            label="止损",
        )
        if sl_cond_err:
            return None, sl_cond_err
        if (tp_conds or sl_conds) and not (sec_type == "OPT" and pos_qty > 0):
            return None, _pmsg("ticket.opt_cond_long_only")
        if tp_conds and not tp_on:
            return None, "配置止盈触发条件时必须开启止盈腿"
        if sl_conds and not sl_on:
            return None, "配置止损触发条件时必须开启止损腿"

        tp_px: float | None = None
        if tp_on:
            if tp_raw is None or tp_raw <= 0:
                return None, "止盈价要大于 0"
            tp_px = _round_px(float(tp_raw), market)
            if not tp_conds:
                if side == "SELL" and ref > 0 and tp_px <= ref:
                    return None, f"多头止盈价（{tp_px:.2f}）应高于现价（{ref:.2f}）"
                if side == "BUY" and ref > 0 and tp_px >= ref:
                    return None, f"空头止盈价（{tp_px:.2f}）应低于现价（{ref:.2f}）"

        sl_px: float | None = None
        sl_lmt: float | None = None
        sl_order_type = "STP LMT"
        if sl_on:
            sl_otype_in = str(data.get("stop_loss_order_type") or "").strip().upper()
            if sl_otype_in == "LMT" or (sl_conds and not sl_otype_in):
                if sl_raw is not None and sl_raw > 0:
                    return None, _pmsg("ticket.sl_mode_conflict")
                if sl_otype_in == "STP LMT":
                    return None, "正股条件止损与 STP LMT 方式冲突"
                if not sl_conds:
                    return None, "正股条件止损 LMT 必须绑定正股触发条件，禁止无条件低价委托"
                if sl_lmt_raw is None or sl_lmt_raw <= 0:
                    return None, "正股条件止损 LMT 必须填写保护限价"
                sl_order_type = "LMT"
                sl_px = None
                sl_lmt = _round_px(float(sl_lmt_raw), market)
            else:
                if sl_otype_in and sl_otype_in != "STP LMT":
                    return None, f"不支持的止损腿订单类型：{sl_otype_in}"
                if sl_conds:
                    return None, _pmsg("ticket.sl_no_cond")
                if sl_raw is None or sl_raw <= 0:
                    return None, "止损触发价要大于 0"
                sl_limit_eff = sl_lmt_raw if (sl_lmt_raw is not None and sl_lmt_raw > 0) else sl_raw
                sl_order_type = "STP LMT"
                sl_px, sl_lmt = _round_px(float(sl_raw), market), _round_px(float(sl_limit_eff), market)
                if lost := gap_lost(sl_limit_eff, sl_raw, sl_lmt, sl_px):
                    return None, lost
                if side == "SELL":
                    if ref > 0 and sl_px >= ref:
                        return None, f"多头止损触发价（{sl_px:.2f}）应低于现价（{ref:.2f}）"
                    if sl_lmt > sl_px + 1e-9:
                        return None, "卖出止损限价必须小于或等于触发价"
                else:
                    if ref > 0 and sl_px <= ref:
                        return None, f"空头止损触发价（{sl_px:.2f}）应高于现价（{ref:.2f}）"
                    if sl_lmt < sl_px - 1e-9:
                        return None, "买入止损限价必须大于或等于触发价"

        if (tp_conds or sl_conds) and sec_type == "OPT":
            base_u = float(market.underlying_last or 0.0)
            tp_und = tp_conds[0] if tp_conds else None
            sl_und = sl_conds[0] if sl_conds else None
            if market.right == "C":
                if tp_und is not None:
                    if tp_und.get("op") != "ge":
                        return None, "看涨 Call 止盈正股触发条件必须为上涨触达（≥）"
                    if base_u > 0 and float(tp_und["v"]) <= base_u + 1e-6:
                        return None, "看涨 Call 止盈正股触发价必须高于正股现价"
                if sl_und is not None:
                    if sl_und.get("op") != "le":
                        return None, "看涨 Call 止损正股触发条件必须为下跌跌破（≤）"
                    if base_u > 0 and float(sl_und["v"]) >= base_u - 1e-6:
                        return None, "看涨 Call 止损正股触发价必须低于正股现价"
                if tp_und is not None and sl_und is not None and float(sl_und["v"]) >= float(tp_und["v"]):
                    return None, "看涨 Call 正股止损触发价必须低于止盈触发价"
            elif market.right == "P":
                if tp_und is not None:
                    if tp_und.get("op") != "le":
                        return None, "看跌 Put 止盈正股触发条件必须为下跌跌破（≤）"
                    if base_u > 0 and float(tp_und["v"]) >= base_u - 1e-6:
                        return None, "看跌 Put 止盈正股触发价必须低于正股现价"
                if sl_und is not None:
                    if sl_und.get("op") != "ge":
                        return None, "看跌 Put 止损正股触发条件必须为上涨突破（≥）"
                    if base_u > 0 and float(sl_und["v"]) <= base_u + 1e-6:
                        return None, "看跌 Put 止损正股触发价必须高于正股现价"
                if tp_und is not None and sl_und is not None and float(sl_und["v"]) <= float(tp_und["v"]):
                    return None, "看跌 Put 正股止损触发价必须高于止盈触发价"

        # 单腿保护（仅止盈或仅止损）：生成单腿平仓保护单，不构造 2 腿 OCA
        oca_outside = bool(outside) and sec_type != "OPT"
        if tp_on != sl_on:
            single_otype = "LMT" if tp_on else sl_order_type
            if oca_outside and single_otype not in {"LMT", "STP LMT"}:
                return None, _pmsg("ticket.ext_sl_must_stplmt")
            single_lmt = float(tp_px) if tp_on else float(sl_lmt or 0.0)
            ext_warns, ext_err = _extended_hours_guards(market, outside_rth=oca_outside, limit_price=single_lmt, now=now)
            if ext_err:
                return None, ext_err
            single_stp = None if tp_on else sl_px
            single_conds = list(tp_conds) if tp_on else list(sl_conds)
            single_conds_zh = tp_conds_zh if tp_on else sl_conds_zh
            notional = qty * single_lmt * mult
            commission = estimated_commission(qty, single_lmt, sec_type=sec_type)
            price_zh = (
                f"限价止盈 {single_lmt:.2f}"
                if tp_on
                else (f"正股条件止损限价 {single_lmt:.2f}" if single_otype == "LMT" else f"止损触发 {float(single_stp or 0):.2f} / 限 {single_lmt:.2f}")
            )
            warnings = [
                _spread_warning(market),
                *ext_warns,
            ]
            prepared = PreparedTicket(
                symbol=symbol,
                side=side,
                intent="close",
                qty=qty,
                order_type=single_otype,
                limit_price=single_lmt,
                stop_price=single_stp,
                tif=tif,
                outside_rth=oca_outside,
                include_early=include_early and single_otype == "LMT" and oca_outside,
                notional=notional,
                commission=commission,
                legs=[],
                gap_warning_zh=GAP_WARNING_ZH if not tp_on else "",
                sec_type=sec_type,
                expiry=market.expiry,
                strike=market.strike,
                right=market.right,
                multiplier=int(mult),
                trading_class=market.trading_class,
                local_symbol=market.local_symbol,
                penny_pilot=market.penny_pilot,
                good_till_date=good_till_date,
                conditions=single_conds,
                conditions_zh=single_conds_zh,
                oca_pair=False,
                source=source,
                utterance=utterance,
            )
            prepared.sheet = _sheet(
                symbol=symbol, market=market, side=side, intent="close", qty=qty, order_type=single_otype,
                price_zh=price_zh, tif=tif, outside_rth=oca_outside, include_early=prepared.include_early, notional=notional, commission=commission,
                legs=[], warnings=warnings, conditions_zh=single_conds_zh, utterance=utterance,
            )
            return _finalize_ticket_algo(prepared, data)

        if oca_outside and sl_order_type not in {"LMT", "STP LMT"}:
            return None, "全时段止盈止损 OCA 的止损腿必须使用止损限价（STP LMT）"
        ext_warns, ext_err = _extended_hours_guards(market, outside_rth=oca_outside, limit_price=float(tp_px), now=now)
        if ext_err:
            return None, ext_err
        sl_warns, sl_err = _extended_hours_guards(
            market,
            outside_rth=oca_outside,
            limit_price=float(sl_lmt),
            now=now,
            ref_price=float(sl_px) if sl_px else None,
        )
        if sl_err:
            return None, sl_err
        for w in sl_warns:
            if w not in ext_warns:
                ext_warns.append(w)
        tp_leg: dict[str, Any] = {
            "role": "take_profit",
            "side": side,
            "order_type": "LMT",
            "qty": qty,
            "limit_price": float(tp_px),
            "stop_price": None,
            "outside_rth": oca_outside,
            "notional_usd": qty * float(tp_px) * mult,
        }
        if tp_conds:
            tp_leg["conditions"] = list(tp_conds)
            tp_leg["conditions_zh"] = tp_conds_zh
        sl_leg: dict[str, Any] = {
            "role": "stop",
            "side": side,
            "order_type": sl_order_type,
            "qty": qty,
            "limit_price": float(sl_lmt),
            "stop_price": sl_px,
            "outside_rth": oca_outside,
            "notional_usd": qty * float(sl_lmt) * mult,
        }
        if sl_conds:
            sl_leg["conditions"] = list(sl_conds)
            sl_leg["conditions_zh"] = sl_conds_zh
        legs = [tp_leg, sl_leg]
        notional = qty * float(tp_px) * mult
        commission = estimated_commission(qty, float(tp_px), sec_type=sec_type)
        sl_price_zh = (
            f"正股条件止损限 {float(sl_lmt):.2f}"
            if sl_order_type == "LMT"
            else f"止损 {float(sl_px):.2f}（限 {float(sl_lmt):.2f}）"
        )
        all_conds_zh = "；".join(
            part for part in (f"止盈：{tp_conds_zh}" if tp_conds_zh else "", f"止损：{sl_conds_zh}" if sl_conds_zh else "") if part
        )
        warnings = [_spread_warning(market), *ext_warns]
        prepared = PreparedTicket(
            symbol=symbol,
            side=side,
            intent="oca_tp_sl",
            qty=qty,
            order_type="OCA",
            limit_price=float(tp_px),
            stop_price=sl_px,
            tif=tif,
            outside_rth=oca_outside,
            include_early=include_early and oca_outside and sl_order_type == "LMT",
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
            conditions_zh=all_conds_zh,
            oca_pair=True,
            source=source,
            utterance=utterance,
        )
        prepared.sheet = _sheet(
            symbol=symbol, market=market, side=side, intent="oca_tp_sl", qty=qty, order_type="OCA",
            price_zh=f"止盈 {float(tp_px):.2f} / {sl_price_zh}", tif=tif, outside_rth=oca_outside, include_early=prepared.include_early,
            notional=notional, commission=commission, legs=legs, warnings=warnings,
            conditions_zh=all_conds_zh, utterance=utterance,
        )
        return _finalize_ticket_algo(prepared, data)

    # 2) 独立平仓清场模式（flatten：忽略在途占用冻结，锁死总持仓量，提交前全撤该票全部挂单）
    if intent == "flatten":
        if abs(market.position_qty) <= 1e-9:
            return None, "没有持仓"
        side = "SELL" if market.position_qty > 0 else "BUY"
        abs_pos = whole_shares(market.position_qty)
        if abs_pos <= 0:
            return None, FRACTION_ONLY
        qty_raw = _num(data.get("qty"))
        if qty_raw is not None:
            if qty_raw <= 0 or abs(qty_raw - round(qty_raw)) > 1e-6:
                return None, "平仓数量必须是正整数"
            if int(round(qty_raw)) != int(abs_pos):
                return None, _pmsg("ticket.flatten_qty_locked", qty=int(abs_pos))
        qty = abs_pos
    # 2b) 兼容既有 AI/语音/期权展期平仓模式（close：尊重可平数，不触发全撤）
    elif intent == "close":
        if abs(market.position_qty) <= 1e-9:
            return None, "没有持仓"
        if avail_close <= 1e-9:
            return None, "当前持仓已全部被在途平仓/止盈止损挂单占用，请先撤单后再平仓"
        side = "SELL" if market.position_qty > 0 else "BUY"
        qty_raw = _num(data.get("qty"))
        if qty_raw is None:
            if (qty := whole_shares(avail_close)) <= 0:
                return None, FRACTION_ONLY
        else:
            if qty_raw <= 0:
                return None, "平仓数量要大于 0"
            if abs(qty_raw - round(qty_raw)) > 1e-6:
                return None, "平仓数量要是整数"
            qty = float(round(qty_raw))
            if qty > avail_close + 1e-9:
                return None, f"平仓数量（{int(qty)}）超过当前可用可平仓数量（{int(avail_close)}）"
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

    # 3) 建仓限价附带止盈止损括号单（正股与期权均支持买入/卖出限价开仓；OPT BUY LMT 另受控支持双向正股价格条件触发）
    take_on = _flag(data.get("take_profit"))
    stop_on = _flag(data.get("stop_loss"))
    if take_on or stop_on:
        if tif == "IOC":
            return None, _pmsg("ticket.bracket_no_ioc")
        if tif == "OPG":
            return None, "开盘竞价（OPG）不支持附带止盈止损括号子单"
        if intent in {"close", "flatten"}:
            return None, _pmsg("ticket.close_no_bracket")
        if order_type != "LMT" or side not in {"BUY", "SELL"}:
            return None, "建仓附带止盈止损仅支持限价开仓单（LMT）"
        if side == "SELL":
            if market.position_query_failed:
                return None, "当前无法核实持仓状态，暂不允许提交卖出开仓括号单"
            if pos_qty > 1e-9:
                return None, "当前持有该标的多头仓位，卖出附带止盈止损请改用「持仓止盈止损（OCA）」，避免平多后残留反向买回子单"
        tp_conds, tp_conds_zh, tp_cond_err = _norm_child_und_conds(
            data.get("take_profit_conditions"),
            data.get("take_profit_underlying_trigger"),
            label="止盈",
        )
        if tp_cond_err:
            return None, tp_cond_err
        sl_conds, sl_conds_zh, sl_cond_err = _norm_child_und_conds(
            data.get("stop_loss_conditions"),
            data.get("stop_loss_underlying_trigger"),
            label="止损",
        )
        if sl_cond_err:
            return None, sl_cond_err
        if tp_conds and not take_on:
            return None, "配置止盈触发条件时必须开启止盈腿"
        if sl_conds and not stop_on:
            return None, "配置止损触发条件时必须开启止损腿"

        has_any_cond = bool(norm_conds or tp_conds or sl_conds)
        if has_any_cond:
            if not (sec_type == "OPT" and side == "BUY" and order_type == "LMT" and intent == "open" and not cancel_on_met and not ignore_rth):
                return None, "附带止盈止损的括号单暂不支持叠加条件触发"
            for c in norm_conds:
                if c.get("k") == "px" and not c.get("is_underlying"):
                    return None, "期权条件括号单主腿价格条件仅支持正股价格触发"
                if c.get("k") not in {"px", "time"}:
                    return None, "期权条件括号单主腿仅支持正股价格及盘中截止时间条件"

        limit_raw = _num(data.get("limit_price"))
        if limit_raw is None:
            limit_raw = _num(data.get("price"))
        if limit_raw is None or limit_raw <= 0:
            return None, "限价要大于 0"
        tp_px: float | None = None
        sl_px: float | None = None
        sl_lmt: float | None = None
        sl_order_type = "STP LMT"
        if take_on:
            tp = _num(data.get("take_profit_price"))
            if tp is None or tp <= 0:
                return None, "止盈价要大于 0"
            tp_px = _round_px(float(tp), market)
        if stop_on:
            sl_otype_in = str(data.get("stop_loss_order_type") or "").strip().upper()
            sl = _num(data.get("stop_loss_price"))
            sl_limit = _num(data.get("stop_loss_limit"))
            if sl_otype_in == "LMT" or (sl_conds and not sl_otype_in):
                if sl is not None and sl > 0:
                    return None, _pmsg("ticket.sl_mode_conflict")
                if sl_otype_in == "STP LMT":
                    return None, "正股条件止损与 STP LMT 方式冲突"
                if not sl_conds:
                    return None, "正股条件止损 LMT 必须绑定正股触发条件，禁止无条件低价委托"
                if sl_limit is None or sl_limit <= 0:
                    return None, "正股条件止损 LMT 必须填写保护限价"
                sl_order_type = "LMT"
                sl_px = None
                sl_lmt = _round_px(float(sl_limit), market)
            else:
                if sl_otype_in and sl_otype_in != "STP LMT":
                    return None, f"不支持的止损腿订单类型：{sl_otype_in}"
                if sl_conds:
                    return None, _pmsg("ticket.sl_no_cond")
                if sl is None or sl <= 0:
                    return None, "止损触发价要大于 0"
                if sl_limit is None or sl_limit <= 0:
                    sl_limit = sl
                sl_order_type = "STP LMT"
                sl_px, sl_lmt = _round_px(float(sl), market), _round_px(float(sl_limit), market)
                if lost := gap_lost(sl_limit, sl, sl_lmt, sl_px):
                    return None, lost

        if has_any_cond and sec_type == "OPT":
            entry_und = next((c for c in norm_conds if c.get("k") == "px" and c.get("is_underlying")), None)
            tp_und = tp_conds[0] if tp_conds else None
            sl_und = sl_conds[0] if sl_conds else None
            base_u = float(entry_und["v"]) if entry_und is not None else float(market.underlying_last or 0.0)
            if market.right == "C":
                if entry_und is not None and tp_und is not None and entry_und.get("op") == "ge" and float(tp_und["v"]) <= float(entry_und["v"]):
                    return None, "看涨 Call 止盈正股触发价必须高于入场正股触发价"
                if tp_und is not None:
                    if tp_und.get("op") != "ge":
                        return None, "看涨 Call 止盈正股触发条件必须为上涨触达（≥）"
                    if base_u > 0 and float(tp_und["v"]) <= base_u + 1e-6:
                        return None, "看涨 Call 止盈正股触发价必须高于入场/正股参考价"
                if sl_und is not None:
                    if sl_und.get("op") != "le":
                        return None, "看涨 Call 止损正股触发条件必须为下跌跌破（≤）"
                    if base_u > 0 and float(sl_und["v"]) >= base_u - 1e-6:
                        return None, "看涨 Call 止损正股触发价必须低于入场/正股参考价"
                if tp_und is not None and sl_und is not None and float(sl_und["v"]) >= float(tp_und["v"]):
                    return None, "看涨 Call 正股止损触发价必须低于止盈触发价"
            elif market.right == "P":
                if entry_und is not None and tp_und is not None and entry_und.get("op") == "le" and float(tp_und["v"]) >= float(entry_und["v"]):
                    return None, "看跌 Put 止盈正股触发价必须低于入场正股触发价"
                if tp_und is not None:
                    if tp_und.get("op") != "le":
                        return None, "看跌 Put 止盈正股触发条件必须为下跌跌破（≤）"
                    if base_u > 0 and float(tp_und["v"]) >= base_u - 1e-6:
                        return None, "看跌 Put 止盈正股触发价必须低于入场/正股参考价"
                if sl_und is not None:
                    if sl_und.get("op") != "ge":
                        return None, "看跌 Put 止损正股触发条件必须为上涨突破（≥）"
                    if base_u > 0 and float(sl_und["v"]) <= base_u + 1e-6:
                        return None, "看跌 Put 止损正股触发价必须高于入场/正股参考价"
                if tp_und is not None and sl_und is not None and float(tp_und["v"]) <= float(sl_und["v"]):
                    return None, "看跌 Put 正股止损触发价必须高于止盈触发价"

        p_px = _round_px(float(limit_raw), market)
        ext_warns, ext_err = _extended_hours_guards(market, outside_rth=outside, limit_price=p_px, now=now)
        if ext_err:
            return None, ext_err
        child_out = bool(child_outside_rth) and sec_type != "OPT"
        if child_out and stop_on and sl_order_type not in {"LMT", "STP LMT"}:
            return None, "盘外触发的止损子单必须使用止损限价（STP LMT）"
        err = bracket_side_error(
            p_px,
            tp_px,
            sl_px,
            sl_lmt,
            ref or None,
            side=side,
            parent_conditional=bool(norm_conds),
            stop_is_conditional_lmt=(sl_order_type == "LMT"),
        )
        if err:
            return None, err
        child_side = "BUY" if side == "SELL" else "SELL"
        parent_leg: dict[str, Any] = {
            "role": "parent",
            "side": side,
            "order_type": "LMT",
            "qty": qty,
            "limit_price": p_px,
            "stop_price": None,
            "outside_rth": bool(outside) and sec_type != "OPT",
            "notional_usd": qty * p_px * mult,
        }
        if norm_conds:
            parent_leg["conditions"] = list(norm_conds)
            parent_leg["conditions_zh"] = conditions_zh
        legs = [parent_leg]
        if tp_px is not None:
            tp_leg: dict[str, Any] = {
                "role": "take_profit",
                "side": child_side,
                "order_type": "LMT",
                "qty": qty,
                "limit_price": tp_px,
                "stop_price": None,
                "outside_rth": child_out,
                "notional_usd": qty * tp_px * mult,
            }
            if tp_conds:
                tp_leg["conditions"] = list(tp_conds)
                tp_leg["conditions_zh"] = tp_conds_zh
            legs.append(tp_leg)
        if sl_lmt is not None:
            sl_leg: dict[str, Any] = {
                "role": "stop",
                "side": child_side,
                "order_type": sl_order_type,
                "qty": qty,
                "limit_price": sl_lmt,
                "stop_price": sl_px,
                "outside_rth": child_out,
                "notional_usd": qty * sl_lmt * mult,
            }
            if sl_conds:
                sl_leg["conditions"] = list(sl_conds)
                sl_leg["conditions_zh"] = sl_conds_zh
            legs.append(sl_leg)
        short_opt_no_sl_warn = "期权卖出开仓仅附带止盈单、未设止损保护，若标的逆向波动存在裸空敞口风险" if (sec_type == "OPT" and side == "SELL" and take_on and not stop_on) else ""
        short_stk_no_sl_warn = "正股卖空开仓仅附带止盈单、未设止损保护，若标的上涨存在裸空敞口风险" if (sec_type == "STK" and side == "SELL" and take_on and not stop_on) else ""
        now_et_day = (now.astimezone(ET) if now.tzinfo is not None else now.replace(tzinfo=ET)).strftime("%Y%m%d")
        zero_dte_no_sl_warn = (
            "0DTE 期权未设止损子腿，若标的反向波动可能当日归零"
            if (sec_type == "OPT" and market.expiry == now_et_day and not stop_on)
            else ""
        )
        notional = qty * p_px * mult
        commission = estimated_commission(qty, p_px, sec_type=sec_type)
        warnings = [
            short_opt_no_sl_warn,
            short_stk_no_sl_warn,
            zero_dte_no_sl_warn,
            _spread_warning(market),
            *ext_warns,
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
            include_early=include_early,
            child_outside_rth=child_out,
            notional=notional,
            commission=commission,
            legs=legs,
            gap_warning_zh=GAP_WARNING_ZH if (stop_on and sl_order_type == "STP LMT") else "",
            note="" if norm_conds else marketable_note(side, p_px, ref or None),
            sec_type=sec_type,
            expiry=market.expiry,
            strike=market.strike,
            right=market.right,
            multiplier=int(mult),
            trading_class=market.trading_class,
            local_symbol=market.local_symbol,
            penny_pilot=market.penny_pilot,
            good_till_date=good_till_date,
            conditions=norm_conds,
            conditions_cancel_order=False,
            conditions_ignore_rth=False,
            conditions_zh=conditions_zh,
            source=source,
            utterance=utterance,
        )
        prepared.sheet = _sheet(
            symbol=symbol, market=market, side=side, intent=intent, qty=qty, order_type="LMT",
            price_zh=f"{p_px:.2f}", tif=tif, outside_rth=outside, include_early=include_early, notional=notional, commission=commission,
            legs=legs, conditions_zh=conditions_zh, warnings=warnings, utterance=utterance,
        )
        return _finalize_ticket_algo(prepared, data)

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

    if sec_type == "STK" and order_type in {"LMT", "STP LMT"} and tif in {"DAY", "GTC", "OPG"}:
        checked = apply_order_policy(_policy_spec(symbol, order_type, tif, outside, stop_px), now=now, qty=qty, raw_limit=float(limit_px))
        if not checked.ok:
            return None, "；".join(checked.errors)
        limit_px = float(checked.limit_price)

    ext_warns, ext_err = _extended_hours_guards(market, outside_rth=outside, limit_price=float(limit_px or 0.0), now=now)
    if ext_err:
        return None, ext_err
    opg_warns = opg_ticket_warnings(order_type=order_type, now=now) if tif == "OPG" else []
    notional = abs(qty) * basis_px * mult if basis_px > 0 else 0.0
    commission = estimated_commission(qty, basis_px or 1.0, sec_type=sec_type)
    warnings = [
        _spread_warning(market),
        *ext_warns,
        *opg_warns,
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
        include_early=include_early,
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
        symbol=symbol, market=market, side=side, intent=intent, qty=qty, order_type=order_type,
        price_zh=price_zh, tif=tif, outside_rth=outside, include_early=include_early, notional=notional, commission=commission,
        legs=[], conditions_zh=conditions_zh, warnings=warnings, utterance=utterance,
    )
    if confirmation_waived(notional):
        return None, "任何金额都要确认"
    return _finalize_ticket_algo(prepared, data)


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
