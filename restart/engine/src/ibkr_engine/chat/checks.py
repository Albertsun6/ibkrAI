"""价格在不在参考价的正确一侧。限价单只提示可能马上成交，不因此拒绝。

括号单的参考价按这个顺序取：新鲜实时现价、行情快照里的收盘/前收/最后一笔、
详情页已经缓存的日线收盘、最后才退回买入限价。没有实时现价不再因此拒绝出草稿。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.signal.order_rules import quote_is_fresh

_WEEKDAY = "一二三四五六日"


@dataclass(frozen=True)
class ReferencePrice:
    """草稿和确认文字都用 label。line 是给峰哥看的整句。"""

    price: float
    kind: str
    label: str

    @property
    def line(self) -> str:
        return f"参考价：{self.label}"


def _positive(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number <= 0 or number >= 1e300:
        return 0.0
    return number


def _fmt(price: float) -> str:
    return f"{float(price):.4f}".rstrip("0").rstrip(".")


def _weekday_zh(raw: Any) -> str:
    text = str(raw or "")[:10]
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return ""
    return "周" + _WEEKDAY[day.weekday()]


def _latest_bar(bars: list | None, *, price: float | None = None) -> dict | None:
    best: dict | None = None
    best_date = ""
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        close = _positive(row.get("close"))
        day = str(row.get("date") or "")[:10]
        if close <= 0 or len(day) < 10:
            continue
        if price is not None and round(close, 4) != round(float(price), 4):
            continue
        if day >= best_date:
            best = row
            best_date = day
    return best


def _dated_label(price: float, bars: list | None, word: str) -> str:
    """收盘价如果和某一根日 K 对得上，用那天的星期，方便确认时看见是哪一天。"""
    matched = _latest_bar(bars, price=price)
    day = _weekday_zh(matched.get("date")) if matched else ""
    if day:
        return f"{day}{word} {_fmt(price)}（非实时）"
    return f"{word} {_fmt(price)}（非实时）"


def _fresh_live_last(quote: Any, now: datetime, max_age_sec: float) -> float:
    """新鲜、而且不是延时/冻结的最新价，才算实时现价。"""
    if quote is None:
        return 0.0
    if bool(getattr(quote, "delayed", False)):
        return 0.0
    md = int(getattr(quote, "market_data_type", 1) or 0)
    if md not in {0, 1}:
        return 0.0
    last = _positive(getattr(quote, "last", 0))
    if last <= 0 or not quote_is_fresh(quote, now, max_age_sec):
        return 0.0
    return last


def _daily_reference(bars: list | None) -> ReferencePrice | None:
    bar = _latest_bar(bars)
    if bar is None:
        return None
    price = _positive(bar.get("close"))
    day = _weekday_zh(bar.get("date"))
    if day:
        label = f"{day}收盘 {_fmt(price)}（非实时）"
    else:
        label = f"收盘 {_fmt(price)}（非实时）"
    return ReferencePrice(price, "daily", label)


def resolve_reference_price(
    quote: Any,
    bars: list | None,
    *,
    now: datetime,
    max_age_sec: float,
) -> ReferencePrice | None:
    """选出括号单用来比方向的参考价。没有可用价格时返回空，调用方再退回买入限价。

    顺序：新鲜实时现价 → 快照收盘 → 快照前收 → 快照最后一笔 → 已缓存的日线收盘。
    日线只读缓存，这里不发新的历史数据请求。
    """
    live = _fresh_live_last(quote, now, max_age_sec)
    if live > 0:
        return ReferencePrice(live, "live", f"实时现价 {_fmt(live)}")
    if quote is not None:
        close = _positive(getattr(quote, "close", 0))
        if close > 0:
            return ReferencePrice(close, "close", _dated_label(close, bars, "收盘"))
        prev = _positive(getattr(quote, "prev_close", 0))
        if prev <= 0:
            prev = _positive(getattr(quote, "prevClose", 0))
        if prev > 0:
            return ReferencePrice(prev, "prev_close", _dated_label(prev, bars, "前收盘"))
        last = _positive(getattr(quote, "last", 0))
        if last > 0:
            return ReferencePrice(last, "last", f"最后一笔 {_fmt(last)}（非实时）")
    return _daily_reference(bars)


def limit_reference(parent_limit: float) -> ReferencePrice:
    px = float(parent_limit)
    return ReferencePrice(px, "limit", f"买入限价 {_fmt(px)}（无行情）")


def coerce_bracket_reference(found: Any, parent_limit: float, raw_price: Any = None) -> ReferencePrice:
    """调用方已经解析过的参考价优先。裸数字按实时现价用，给只传入价格的旧调用留着。"""
    if isinstance(found, ReferencePrice) and found.price > 0:
        return found
    if isinstance(raw_price, ReferencePrice) and raw_price.price > 0:
        return raw_price
    px = _positive(raw_price)
    if px > 0:
        return ReferencePrice(px, "live", f"实时现价 {_fmt(px)}")
    if parent_limit > 0:
        return limit_reference(parent_limit)
    return ReferencePrice(0.0, "none", "没有参考价")


def stop_side_error(side: str, stop: float, limit: float, last: float | None) -> str:
    if last is None or last <= 0:
        return "没有现价，不能检查止损在不在正确的一侧。没有草稿。"
    if side == "BUY":
        if stop <= last:
            return _pmsg("ticket.buy_stop_above", stop=f"{stop:g}", last=f"{last:g}")
        if limit < stop:
            return _pmsg("ticket.buy_stop_lmt", limit=f"{limit:g}", stop=f"{stop:g}")
        return ""
    if side == "SELL":
        if stop >= last:
            return _pmsg("ticket.sell_stop_below", stop=f"{stop:g}", last=f"{last:g}")
        if limit > stop:
            return _pmsg("ticket.sell_stop_lmt", limit=f"{limit:g}", stop=f"{stop:g}")
        return ""
    return "没有方向，不能检查止损。没有草稿。"


def bracket_side_error(
    parent_limit: float,
    take_profit: float | None,
    stop_trigger: float | None,
    stop_limit: float | None,
    last: float | None,
    *,
    reference: ReferencePrice | None = None,
    side: str = "BUY",
    parent_conditional: bool = False,
    stop_is_conditional_lmt: bool = False,
) -> str:
    """括号单方向与边界检查：支持单附止盈/单附止损/双附；条件入场括号单按买入限价校验且支持正股触价 LMT 止损。"""
    has_tp = take_profit is not None
    has_sl = (stop_limit is not None) if stop_is_conditional_lmt else (stop_trigger is not None)
    if not has_tp and not has_sl:
        return "止盈和止损至少要填一个，不能生成空括号单。"
    if parent_limit <= 0:
        return "主单限价必须大于 0。"
    ref = reference if isinstance(reference, ReferencePrice) and reference.price > 0 else None
    if ref is None:
        ref = coerce_bracket_reference(None, parent_limit, last)
    if ref.price <= 0 and not parent_conditional:
        return "没有参考价，不能检查止盈和止损在不在正确的一侧。没有草稿。"
    px = ref.price if ref.price > 0 else float(parent_limit)
    check_ref = not parent_conditional
    is_sell = str(side or "BUY").strip().upper() == "SELL"
    eff_sl_limit = float(stop_trigger if stop_limit is None else stop_limit) if has_sl else 0.0
    if is_sell:
        if has_tp and (float(take_profit) >= parent_limit or (check_ref and float(take_profit) >= px)):
            return (
                f"卖出括号单的止盈买回限价必须低于卖出限价，也必须低于参考价。"
                f"{ref.line}，卖出限价 {_fmt(parent_limit)}，止盈 {_fmt(float(take_profit))}。整组没有生成。"
            )
        if has_sl:
            if stop_is_conditional_lmt:
                if eff_sl_limit <= parent_limit or (check_ref and eff_sl_limit <= px):
                    return (
                        f"卖出括号单的条件止损买回限价必须高于卖出限价。"
                        f"卖出限价 {_fmt(parent_limit)}，止损限价 {_fmt(eff_sl_limit)}。整组没有生成。"
                    )
            else:
                if float(stop_trigger) <= parent_limit or (check_ref and float(stop_trigger) <= px):
                    return (
                        f"卖出括号单的止损买回触发价必须高于卖出限价，也必须高于参考价。"
                        f"{ref.line}，卖出限价 {_fmt(parent_limit)}，触发价 {_fmt(float(stop_trigger))}。整组没有生成。"
                    )
                if eff_sl_limit < float(stop_trigger):
                    return (
                        f"卖出括号单的止损限价必须高于或等于触发价。触发价 {_fmt(float(stop_trigger))}，止损限价 {_fmt(eff_sl_limit)}。整组没有生成。"
                    )
        return ""
    if has_tp and (float(take_profit) <= parent_limit or (check_ref and float(take_profit) <= px)):
        return (
            f"止盈限价必须高于买入限价{'' if parent_conditional else '，也必须高于参考价'}。"
            f"{ref.line}，买入限价 {_fmt(parent_limit)}，止盈 {_fmt(float(take_profit))}。整组没有生成。"
        )
    if has_sl:
        if stop_is_conditional_lmt:
            if eff_sl_limit <= 0 or eff_sl_limit >= parent_limit or (check_ref and eff_sl_limit >= px):
                return (
                    f"条件止损限价必须大于 0 且低于买入限价{'' if parent_conditional else '与参考价'}。"
                    f"{ref.line}，买入限价 {_fmt(parent_limit)}，止损限价 {_fmt(eff_sl_limit)}。整组没有生成。"
                )
        else:
            if float(stop_trigger) >= parent_limit or (check_ref and float(stop_trigger) >= px):
                return (
                    f"止损触发价必须低于买入限价，也必须低于参考价。"
                    f"{ref.line}，买入限价 {_fmt(parent_limit)}，触发价 {_fmt(float(stop_trigger))}。整组没有生成。"
                )
            if eff_sl_limit > float(stop_trigger):
                return (
                    f"止损限价必须低于或等于触发价。触发价 {_fmt(float(stop_trigger))}，止损限价 {_fmt(eff_sl_limit)}。整组没有生成。"
                )
    return ""


def marketable_note(side: str, limit: float, last: float | None) -> str:
    if last is None or last <= 0 or limit <= 0:
        return ""
    if side == "BUY" and limit > last:
        return _pmsg("guard.cross_buy")
    if side == "SELL" and limit < last:
        return _pmsg("guard.cross_sell")
    return ""
