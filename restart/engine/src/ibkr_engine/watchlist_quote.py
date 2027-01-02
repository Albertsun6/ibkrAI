"""关注页行情显示。对齐 #122 的来源标签，但不另订夜盘。

主价格：有最新价用最新价；没有就用收盘，再没有用买卖中间价。
用收盘或中间价兜底时，不把来源写成「延时」。
盘前、盘后若 SMART 上已有不同于收盘的成交，主价格仍是收盘，下面另起一行。
夜盘 v1 不订 OVERNIGHT：没有夜盘价就显示收盘，不拿 SMART 的 last 当成夜盘价。
休市（周末、假日）价格变灰。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.listfmt import format_money
from ibkr_engine.us_session import session_status

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
_STALE_SEC = 300.0

_SOURCE = {
    "live": "实时",
    "delayed": "延时",
    "frozen": "冻结",
    "close": "收盘",
    "mid": "中间价",
    "none": "无行情",
}


def equity_session(now: datetime) -> dict[str, Any]:
    """页头时段。统一委托 us_session.session_status（24/7 单一真相源，ADR-0010 / ADR-0032）。"""
    st = session_status(now)
    kind = str(st.get("kind") or "")
    return {
        "kind": kind,
        "label": str(st.get("label") or ""),
        "closed": bool(st.get("closed")),
        "show_ext": bool(st.get("show_ext")),
        "ats_only": bool(st.get("ats_only")),
        "clock": str(st.get("clock") or ""),
    }


def decorate_watch_quote(quote: Any, *, session: dict[str, Any], connected: bool, now: datetime) -> dict[str, Any]:
    """一行关注的价格、涨跌、来源。没有持仓盈亏。"""
    last = _px(getattr(quote, "last", 0) if quote is not None else 0)
    close = _px(getattr(quote, "close", 0) if quote is not None else 0)
    bid = _px(getattr(quote, "bid", 0) if quote is not None else 0)
    ask = _px(getattr(quote, "ask", 0) if quote is not None else 0)
    md = int(getattr(quote, "market_data_type", 0) or 0) if quote is not None else 0
    delayed = bool(getattr(quote, "delayed", False)) or md in (3, 4)
    kind = str(session.get("kind") or "")
    show_ext = bool(session.get("show_ext"))
    ext_px = 0.0
    is_night_ats = kind in {"overnight", "weekend_24_7", "early"}
    if kind in {"weekend_24_7", "early"}:
        last_ts = int(getattr(quote, "last_ts", 0) or 0)
        trade = session_status(datetime.fromtimestamp(last_ts, ET)) if last_ts > 0 else {}
        show_ext = show_ext and trade.get("kind") == kind and trade.get("trade_date") == session_status(now)["trade_date"]
    if show_ext and close > 0 and last > 0 and abs(last - close) > 1e-9 and (not is_night_ats or md != 2):
        ext_px = last
        display = close
        source = "close"
    elif is_night_ats:
        # 24/7 SMART 单轨：非冻结时直接用 SMART last，否则回退收盘价。
        if close > 0:
            display = close
            source = "close"
        elif last > 0:
            display = last
            source = _live_source(delayed, md)
        else:
            display, source = _fallback_mid(bid, ask)
    elif last > 0:
        display = last
        source = _live_source(delayed, md)
    elif close > 0:
        display = close
        source = "close"
    else:
        display, source = _fallback_mid(bid, ask)

    change = None
    if ext_px > 0 and close > 0:
        change = ext_px - close
    elif source != "close" and source != "none" and close > 0 and display > 0:
        change = display - close
    pct = (change / close) if change is not None and close > 0 else None

    stale = bool(session.get("closed")) or not connected or _stale(quote, now)
    ext_text = ""
    ext_css = ""
    if ext_px > 0 and close > 0:
        ext_pct = (ext_px - close) / close
        ext_text = f"{session.get('label') or ''} {format_money(ext_px)} {ext_pct * 100:+.2f}%".strip()
        ext_css = _css(ext_pct)

    label = _SOURCE.get(source, "无行情")
    session_label = str(session.get("label") or "")
    title = _hover(getattr(quote, "ts", None) if quote is not None else None, _source_tip(source, session_label))
    if is_night_ats and source == "close" and not ext_px:
        title = (title + "。" if title else "") + f"{session_label or '夜盘'}暂无新成交，显示收盘"
    change_text, change_css = _signed_money(change)
    pct_text, pct_css = _signed_pct(pct)
    return {
        "last_text": format_money(display) if source != "none" else "—",
        "last_num": display if source != "none" else None,
        "change_text": change_text,
        "change_num": change,
        "change_css": change_css,
        "change_pct_text": pct_text,
        "change_pct_num": pct,
        "change_pct_css": pct_css,
        "source": source,
        "source_label": label,
        "session_kind": kind,
        "session_label": session_label,
        "quote_label": f"{label} · {session_label}" if session_label else label,
        "ext_text": ext_text,
        "ext_css": ext_css,
        "stale": stale,
        "price_title": title,
    }


def _kind(local: datetime, minutes: int) -> str:
    if _overnight(local, minutes):
        return "overnight"
    session_day = is_us_equity_session(local.date())
    if not session_day:
        return "weekend" if local.weekday() >= 5 else "holiday"
    if minutes < 9 * 60 + 30:
        return "pre"
    if minutes < 16 * 60:
        return "rth"
    if minutes < 20 * 60:
        return "post"
    return "overnight"


def _overnight(local: datetime, minutes: int) -> bool:
    if minutes >= 20 * 60:
        return is_us_equity_session(local.date()) or local.weekday() == 6
    if minutes < 3 * 60 + 50:
        prev = local.date() - timedelta(days=1)
        return is_us_equity_session(prev) or prev.weekday() == 6
    return False


def _live_source(delayed: bool, md: int) -> str:
    if delayed or md in (3, 4):
        return "delayed"
    if md == 2:
        return "frozen"
    return "live"


def _fallback_mid(bid: float, ask: float) -> tuple[float, str]:
    if bid > 0 and ask > 0:
        return (bid + ask) / 2.0, "mid"
    if bid > 0:
        return bid, "mid"
    if ask > 0:
        return ask, "mid"
    return 0.0, "none"


def _source_tip(source: str, session_label: str) -> str:
    tips = {
        "live": "实时最新价",
        "delayed": "延时行情",
        "frozen": "冻结：收盘时最后记录的报价",
        "close": "收盘价",
        "mid": "无成交，用买卖中间价",
        "none": "没有行情",
    }
    tip = tips.get(source, "")
    if session_label and tip:
        return f"{session_label}。{tip}"
    return tip or session_label


def _hover(stamp: Any, tip: str) -> str:
    clock = ""
    if isinstance(stamp, datetime):
        moment = stamp if stamp.tzinfo else stamp.replace(tzinfo=ZoneInfo("UTC"))
        hkt = moment.astimezone(HKT)
        et = moment.astimezone(ET)
        clock = f"报价时间 {hkt.strftime('%H:%M:%S')} HKT（美东 {et.strftime('%H:%M')}）"
    if clock and tip:
        return f"{clock}。{tip}"
    return clock or tip


def _stale(quote: Any, now: datetime) -> bool:
    stamp = getattr(quote, "ts", None) if quote is not None else None
    if not isinstance(stamp, datetime):
        return False
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo("UTC"))
    moment = _as_et(now).astimezone(ZoneInfo("UTC"))
    return (moment - stamp.astimezone(ZoneInfo("UTC"))).total_seconds() > _STALE_SEC


def _as_et(now: datetime) -> datetime:
    if now.tzinfo is None:
        return now.replace(tzinfo=ET)
    return now.astimezone(ET)


def _px(value: Any) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number <= 0 or number >= 1e300:
        return 0.0
    return number


def _css(value: float | None) -> str:
    if value is None or abs(value) < 1e-12:
        return ""
    return "pnl-up" if value > 0 else "pnl-down"


def _signed_money(value: float | None) -> tuple[str, str]:
    if value is None:
        return "—", ""
    text = f"{value:+.2f}"
    return text, _css(value)


def _signed_pct(value: float | None) -> tuple[str, str]:
    if value is None:
        return "—", ""
    return f"{value * 100:+.2f}%", _css(value)
