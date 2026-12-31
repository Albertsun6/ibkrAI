"""峰哥确认的 9 条挂单默认规则。只校验草稿，不下单。

原清单第 8 条（到期期权 16:00 ET 前强制平仓或展期）已删除，这里不实现。
PDT 是否适用取决于账户托管地，本模块不做判断。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from ibkr_engine.market_hours import london_local, london_session_open

# 卡片上的固定说明。引擎不调用 whatIf，也不提供屏蔽预防性提示的开关。
HOW_TO_PLACE_ZH = "本人确认后，由合天经 Gateway 下单。预览警告会原文停在这里。"
MARGIN_UNAVAILABLE_ZH = "拿不到"
GTC_REMINDER_ZH = (
    "GTC 自动撤销提醒：季度末、90 天未登录、拆股或换股、"
    "高额派息（股息超过前收 3% 或特别股息）会被自动撤销；改单会重置到期日。"
)
GAP_WARNING_ZH = "跳空时止损限价单可能不成交。"
ALLOWED_ORDER_TYPES = frozenset({"LMT", "STP LMT"})
# 这些字段一旦出现就拒绝整条规则，避免以后有人加上绕过或屏蔽。
FORBIDDEN_RULE_KEYS = frozenset(
    {
        "suppress_confirmations",
        "suppressconfirmations",
        "bypass_precautions",
        "bypassorderprecautions",
        "advancederroroverride",
        "advanced_error_override",
        "questions_suppress",
        "transmit",
    }
)


@dataclass
class PolicyResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    order_type: str = "LMT"
    tif: str = "DAY"
    outside_rth: bool = False
    include_early: bool = False
    limit_price: float = 0.0
    stop_price: float | None = None
    notional: float = 0.0
    multiplier: float = 1.0
    margin_zh: str = MARGIN_UNAVAILABLE_ZH
    how_to_zh: str = HOW_TO_PLACE_ZH
    gtc_reminder_zh: str = ""
    gap_warning_zh: str = ""
    preview_zh: str = ""


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


def round_to_tick(price: float, tick: float) -> float:
    """按最小报价单位四舍五入（半数进位，不走银行家舍入）。"""
    if tick <= 0:
        raise ValueError("tick 必须大于 0")
    units = (_dec(price) / _dec(tick)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return float(units * _dec(tick))


def option_tick(price: float, *, penny_pilot: bool) -> float:
    """期权最小报价单位。Penny：$3 以下 0.01，否则 0.05。非 Penny：$3 以下 0.05，否则 0.10。"""
    if penny_pilot:
        return 0.01 if price < 3 else 0.05
    return 0.05 if price < 3 else 0.10


def round_option_limit(price: float, *, penny_pilot: bool) -> float:
    return round_to_tick(price, option_tick(price, penny_pilot=penny_pilot))


def round_stock_limit(price: float) -> float:
    """美股价格 ≥ $1 按 $0.01。低于 $1 仍按 $0.01 取整，避免更细的报价。"""
    return round_to_tick(price, 0.01)


def _norm_type(raw: str) -> str:
    text = (raw or "LMT").strip().upper().replace("_", " ")
    aliases = {
        "LIMIT": "LMT",
        "MKT": "MKT",
        "MARKET": "MKT",
        "STP": "STP",
        "STOP": "STP",
        "STP LMT": "STP LMT",
        "STOP LIMIT": "STP LMT",
        "STPLMT": "STP LMT",
    }
    return aliases.get(text, text)


def _norm_tif(raw: str) -> str:
    text = (raw or "DAY").strip().upper()
    aliases = {
        "DAY": "DAY",
        "GTC": "GTC",
        "OPG": "OPG",
        "OVT": "OVT",
        "OVERNIGHT": "OVT",
        "OVERNIGHT ONLY": "OVT",
    }
    return aliases.get(text, text)


def forbidden_keys(node: Any, found: list[str] | None = None) -> list[str]:
    """递归找出试图绕过或屏蔽预防性提示的字段名。"""
    found = found if found is not None else []
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).strip().lower() in FORBIDDEN_RULE_KEYS:
                found.append(str(key))
            forbidden_keys(value, found)
    elif isinstance(node, (list, tuple)):
        for item in node:
            forbidden_keys(item, found)
    return found


def vwra_block_reason(
    *,
    symbol: str,
    exchange: str,
    currency: str,
    order_type: str,
    tif: str,
    now: datetime,
) -> str:
    """VWRA 只在伦敦时段、LSE 的 USD 线、限价。不是 VWRA 则返回空字符串。"""
    if (symbol or "").upper() != "VWRA":
        return ""
    if not london_session_open(now):
        local = london_local(now)
        return f"VWRA 不在伦敦交易时段（当地 {local.strftime('%Y-%m-%d %H:%M %Z')}），不出草稿"
    exch = (exchange or "").upper()
    if "LSE" not in exch:
        return "VWRA 只用 LSE 的上市线，当前交易所不是 LSE"
    if (currency or "").upper() != "USD":
        return "VWRA 只用 LSE 的 USD 上市线"
    if _norm_type(order_type) != "LMT":
        return "VWRA 只下限价单"
    if _norm_tif(tif) in {"GTC", "OPG"}:
        return "VWRA 限价单默认当日有效，本规则不使用 GTC 或 OPG"
    return ""


def apply_order_policy(
    spec: dict[str, Any],
    *,
    now: datetime,
    qty: float,
    raw_limit: float,
) -> PolicyResult:
    """把一条规则的订单模板收成可写进草稿的字段。不通过就 ok=False，调用方不得写草稿。"""
    errors: list[str] = []
    blocked = forbidden_keys(spec)
    if blocked:
        errors.append("规则含绕过或屏蔽预防性提示的字段：" + "、".join(blocked))

    sec_type = str(spec.get("sec_type") or "STK").upper()
    symbol = str(spec.get("symbol") or "").upper()
    protective = bool(spec.get("protective_stop"))
    overnight = bool(spec.get("overnight"))
    outside = bool(spec.get("outside_rth"))
    include_early = bool(spec.get("include_early"))
    if include_early:
        outside = True
    penny = bool(spec.get("penny_pilot"))
    order_type = _norm_type(str(spec.get("order_type") or "LMT"))
    tif = _norm_tif(str(spec.get("tif") or "DAY"))
    multiplier = float(spec.get("multiplier") or (100.0 if sec_type == "OPT" else 1.0))
    stop_price = spec.get("stop_price")
    exchange = str(spec.get("exchange") or "")
    currency = str(spec.get("currency") or "USD")

    # 1. 默认只有限价。市价单直接拒绝。
    if order_type == "MKT":
        errors.append("默认只用限价单，不出市价单")

    # 8. 保护性止损默认 STP LMT，不用 STP。
    if order_type == "STP":
        errors.append("保护性止损不用 STP（止损市价）。要保护止损请写 STP LMT")
    if protective and order_type not in {"STP LMT", "LMT"}:
        errors.append("保护性止损只允许 STP LMT")
    if protective and order_type == "LMT":
        # 规则写了保护止损但类型仍是 LMT：收成 STP LMT，限价沿用，触发价必须另给。
        order_type = "STP LMT"
    if order_type == "STP LMT":
        if stop_price in (None, ""):
            errors.append("STP LMT 必须写止损触发价 stop_price")
        elif raw_limit <= 0:
            errors.append("STP LMT 必须写限价")
    if order_type not in ALLOWED_ORDER_TYPES and order_type != "MKT":
        errors.append(f"本阶段不允许的订单类型：{order_type}")

    # 2. 期权只用限价，并按最小报价单位取整。
    if sec_type == "OPT":
        if order_type != "LMT":
            errors.append("期权一律限价，不出期权市价单或市价止损")
        if outside or include_early:
            errors.append("期权不允许盘前盘后或 24/7 周末交易")
            outside = False
            include_early = False
        if overnight:
            errors.append("期权不做隔夜交易")
        limit = round_option_limit(raw_limit, penny_pilot=penny) if raw_limit > 0 else 0.0
    else:
        limit = round_stock_limit(raw_limit) if raw_limit > 0 else 0.0

    if limit <= 0 and "市价" not in " ".join(errors):
        errors.append("限价必须大于 0")

    # 3. 有效期默认 DAY。只有规则显式写 GTC 才用 GTC。
    explicit_tif = "tif" in spec and spec.get("tif") not in (None, "")
    if not explicit_tif:
        tif = "DAY"
    if tif == "GTC" and not explicit_tif:
        tif = "DAY"
    if tif not in {"DAY", "GTC", "OVT", "OPG"}:
        errors.append(f"不支持的有效期：{tif}")
    if tif == "OPG" and (sec_type != "STK" or order_type != "LMT"):
        errors.append("策略层 OPG 仅支持美股限价单")

    # 4. 默认不勾盘前盘后。勾了只允许 LMT 或 STP LMT；24/7 仅限正股 LMT + DAY（ADR-0035）。
    if not spec.get("outside_rth") and not include_early:
        outside = False
    if include_early:
        if symbol == "VWRA":
            errors.append("VWRA 不支持美股 24/7 周末交易")
        if order_type != "LMT":
            errors.append("24/7 周末交易仅允许限价单（LMT）")
        if tif != "DAY":
            errors.append("24/7 周末交易有效期仅允许当日（DAY）")
    if outside and tif == "OPG":
        errors.append("开盘竞价（OPG）不允许勾选盘前盘后")
    if outside and order_type not in {"LMT", "STP LMT"}:
        errors.append("勾选盘前盘后时只允许 LMT 或 STP LMT")

    # 5. 23×5 隔夜/全时段（ADR-0010）：统一走 SMART + LMT + DAY + outside_rth=True（退役 OVT）。
    if overnight:
        if order_type != "LMT":
            errors.append("隔夜交易只允许限价单")
        if tif == "GTC":
            errors.append("隔夜单不能 GTC，只在当个时段有效")
        tif = "DAY"
        outside = True
    elif tif == "OVT":
        errors.append("OVT 有效期已随 23×5 退役，请改用 SMART + DAY + outside_rth=True")

    venue = vwra_block_reason(
        symbol=symbol,
        exchange=exchange,
        currency=currency,
        order_type=order_type,
        tif=tif,
        now=now,
    )
    if venue:
        errors.append(venue)

    if sec_type == "OPT":
        notional = abs(qty) * limit * multiplier
    else:
        notional = abs(qty) * limit

    gtc_text = GTC_REMINDER_ZH if tif == "GTC" else ""
    gap_text = GAP_WARNING_ZH if order_type == "STP LMT" else ""
    preview = (
        f"数量 {qty:g}，价格 {limit:.2f}，预估金额 {notional:,.2f}，"
        f"保证金影响 {MARGIN_UNAVAILABLE_ZH}"
    )
    return PolicyResult(
        ok=not errors,
        errors=errors,
        order_type=order_type if order_type in ALLOWED_ORDER_TYPES else order_type,
        tif=tif,
        outside_rth=bool(outside) and sec_type != "OPT",
        include_early=bool(include_early) and sec_type != "OPT",
        limit_price=limit,
        stop_price=float(stop_price) if stop_price not in (None, "") else None,
        notional=notional,
        multiplier=multiplier,
        gtc_reminder_zh=gtc_text,
        gap_warning_zh=gap_text,
        preview_zh=preview,
    )


def validate_opg_ticket(*, sec_type: str, order_type: str, outside_rth: bool, child_outside_rth: bool, intent: str, symbol: str = "") -> str:
    """校验美股开盘竞价（OPG）前置硬约束，不通过返回中文拦截原因。"""
    if sec_type != "STK":
        return "开盘竞价（OPG）仅支持美股正股"
    if (symbol or "").upper() == "VWRA":
        return "VWRA 仅在伦敦交易所时段交易，不支持美股开盘竞价（OPG）"
    if intent in {"oca_tp_sl", "flatten"}:
        return "持仓止盈止损（OCA）与一键清场平仓不支持开盘竞价（OPG）"
    if order_type not in {"LMT", "MKT"}:
        return "开盘竞价（OPG）仅支持限价单（LOO）或市价单（MOO）"
    if outside_rth or child_outside_rth:
        return "开盘竞价（OPG）仅参与主交易所开盘集合竞价，不支持勾选盘外"
    return ""


def normalize_trading_session(raw: dict[str, Any] | None) -> tuple[bool, bool, str]:
    """统一归一化 trading_session / outside_rth / include_early，并拦截冲突组合（ADR-0032）。"""
    src = raw if isinstance(raw, dict) else {}
    def _b(v: Any) -> bool:
        return v if isinstance(v, bool) else str(v or "").strip().lower() in {"1", "true", "yes", "on"}
    has_sess = "trading_session" in src and src.get("trading_session") not in (None, "")
    sess = str(src.get("trading_session") or "").strip().lower() if has_sess else ""
    has_rth = "outside_rth" in src and src.get("outside_rth") not in (None, "")
    has_early = "include_early" in src and src.get("include_early") not in (None, "")
    rth_val = _b(src.get("outside_rth")) if has_rth else False
    early_val = _b(src.get("include_early")) if has_early else False
    if has_sess:
        if sess not in {"rth", "extended", "24_7"}:
            return False, False, f"不支持的交易时段枚举：{sess}"
        if sess == "24_7":
            if (has_rth and not rth_val) or (has_early and not early_val):
                return False, False, "trading_session=24_7 与 outside_rth/include_early=False 冲突"
            return True, True, ""
        if sess == "extended":
            if (has_rth and not rth_val) or (has_early and early_val):
                return False, False, "trading_session=extended 与盘外/24/7 参数冲突"
            return True, False, ""
        if (has_rth and rth_val) or (has_early and early_val):
            return False, False, "trading_session=rth 与盘外/24/7 参数冲突"
        return False, False, ""
    if has_early and early_val and has_rth and not rth_val:
        return False, False, "24/7（include_early=True）与 outside_rth=False 冲突"
    return (rth_val or early_val), early_val, ""


def opg_ticket_warnings(*, order_type: str, now: datetime) -> list[str]:
    """生成开盘竞价（OPG）美东 09:28 截止提醒与 MOO 跳空风险提示。"""
    from ibkr_engine.clock import ET

    warns: list[str] = []
    now_et = now.astimezone(ET) if now.tzinfo is not None else now.replace(tzinfo=ET)
    if now_et.weekday() < 5 and (9, 28) <= (now_et.hour, now_et.minute) < (16, 0):
        warns.append("当前已过美东 09:28 开盘竞价截止时间，OPG 委托可能被交易所拒绝或顺延至下一交易日开盘竞价")
    if order_type == "MKT":
        warns.append("开盘市价单（MOO）无价格保护，开盘大幅跳空时实际成交金额可能显著偏离预估金额")
    return warns


def gap_lost(limit: Any, stop: Any, q_limit: float | None, q_stop: float | None) -> str:
    """填的限价和触发价有差距，取整后却一样了（期权换档时会这样）：不悄悄发出去。"""
    if q_limit is None or q_stop is None or abs(q_limit - q_stop) > 1e-9 or abs(float(limit) - float(stop)) < 1e-9:
        return ""
    return f"按最小报价单位取整后，限价和触发价都是 {q_stop:g}，没有缓冲了。请把限价再放远一点"


def follow_limit(old_limit: float, old_stop: float | None, new_stop: Any, quantize: Any) -> float:
    """只改了触发价：限价跟着走，差距不变。取整后差距会变小的，再往远处挪一档。"""
    stop, _ = quantize(new_stop)
    if not stop or not old_stop:
        return old_limit
    gap = old_limit - old_stop
    limit = max(0.01, round(stop + gap, 4))
    got, _ = quantize(limit)
    if got is None or abs(got - stop) >= abs(gap) - 1e-6:
        return limit
    return max(0.01, round(limit + (0.025 if gap > 0 else -0.025), 4))  # 半档，期权大的一档是 5 分
