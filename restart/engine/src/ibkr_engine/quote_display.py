"""持仓页现价来源、盘外第二行、休市变灰、周末当日盈亏缓存。

不向 IB 下单。夜盘价只读 OVERNIGHT 行情，不拿 SMART 的 last 冒充。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_write_json
from zoneinfo import ZoneInfo

from ibkr_engine.listfmt import daily_pnl_fraction, format_money, parse_ts
from ibkr_engine.us_session import equity_trade_date, is_us_equity_session, session_status

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
_WEEKDAY = "一二三四五六日"

DAILY_PNL_TITLE = "IB口径，美东 23:55 重置（香港 11:55，冬令时 12:55）"
# 单只持仓的日涨跌%按价格：（现价 − 昨收）÷ 昨收。不用当日盈亏去除以（市值 − 当日盈亏）。
DAILY_PNL_PCT_TITLE = "（现价 − 昨收）÷ 昨收"

CLOSED_STALE_HINT = "休市，数值停在收盘，灰色显示"

_SOURCE_LABELS = {
    "delayed": ("延时", "warn", "延时行情"),
    "frozen": ("冻结", "frozen", "冻结：收盘时最后记录的报价"),
    "close": ("收盘", "src", "盘中收盘价"),
    "mid": ("中间价", "src", "无成交，用买卖中间价"),
    "portfolio": ("IB估值", "src", "IB 账户估值，约 3 分钟更新"),
    "close_mark": ("收盘估值", "src", "期权仅盘中交易；此为 IB 收盘后估值"),
}


def positions_stamp_text(session: dict, latest: datetime | None) -> str:
    """持仓页动态时间戳。"""
    kind = str(session.get("kind") or "")
    label = str(session.get("label") or "")
    if kind == "rth":
        when = _quote_clock(latest) or str(session.get("clock") or "")
        return f"行情截至 {when} · 盘中"
    if kind in {"pre", "post", "overnight", "weekend_24_7", "early"}:
        when = _quote_clock(latest) or str(session.get("clock") or "")
        return f"行情截至 {when} · 主价格为盘中收盘 · {label}价另列 · 期权为 IB 估值（约 3 分钟）"
    if kind == "early_close":
        when = _close_phrase(session)
        return f"行情截至 {when} · 早收盘 · 期权为收盘估值（约 3 分钟）"
    if kind == "pause":
        when = _close_phrase(session)
        return f"行情截至 {when} · 日切休市（20:00–21:00 ET）· 期权为收盘估值"
    when = _close_phrase(session)
    return f"行情截至 {when} · 期权为 IB 估值（约 3 分钟）"


def apply_position_quote(
    view: dict,
    quote: Any,
    overnight: Any,
    session: dict,
    *,
    connected: bool,
    nlv: float,
    cache: "DailyPnlCache | None",
    now: datetime,
) -> dict:
    """按峰哥 2026-10-05 的决定改这一行的现价、市值、盈亏和灰色。"""
    kind = str(session.get("kind") or "")
    sec = str(view.get("sec_type") or "")
    view.setdefault("market_value_stale", False)
    view.setdefault("daily_pnl_stale", False)
    show_ext = bool(session.get("show_ext")) and sec != "OPT"
    outside_rth = kind != "rth"

    revalued = False
    if sec == "OPT":
        _label_option(view, outside_rth)
    else:
        _label_stock(view, quote, session, show_ext)
        if show_ext:
            revalued = _apply_extended(view, quote, overnight, session, nlv, now=now)

    opt_weekend = sec == "OPT" and kind == "weekend_24_7"
    if kind not in {"weekend", "holiday"} and not opt_weekend:
        _apply_price_day(view, quote)
    _remember_daily(cache, view, session, now)
    if kind in {"weekend", "holiday"} or opt_weekend or (kind == "weekend_24_7" and not revalued):
        _apply_cached_daily(cache, view, session)

    if kind in {"weekend", "holiday", "weekend_24_7"} and (last := _last_session_row(cache, view, session)):
        view["daily_pnl_prev"] = last.get("daily_pnl")  # 持仓页明细用，不管这行现在显示的是哪天的

    if session.get("closed") or opt_weekend or not connected:
        view["market_value_stale"] = True
        view["daily_pnl_stale"] = True
        if not view.get("stale_hint"):
            view["stale_hint"] = CLOSED_STALE_HINT if (session.get("closed") or opt_weekend) else "未连接或超过 5 分钟没收到每秒盈亏"
    return view


def _label_option(view: dict, outside_rth: bool) -> None:
    key = "close_mark" if outside_rth else "portfolio"
    label, css, tip = _SOURCE_LABELS[key]
    view["price_label"] = label
    view["price_label_class"] = css
    view["price_source"] = "portfolio"
    stamp = _parse_any(view.get("updated_at"))
    view["price_title"] = _hover(stamp, tip)


def _label_stock(view: dict, quote: Any, session: dict, show_ext: bool) -> None:
    md = int(getattr(quote, "market_data_type", 0) or 0) if quote is not None else 0
    delayed = bool(view.get("delayed")) or md in (3, 4)
    source = str(view.get("price_source") or "")
    close = _px(getattr(quote, "close", 0) if quote is not None else 0)
    # 现价格不再改成盘中收盘。盘外价只参与市值、盈亏，不写进现价格。
    if show_ext and close > 0:
        source = "close"
    if delayed:
        key = "delayed"
    elif source == "close" or (show_ext and close > 0):
        key = "close"
    elif md == 2 or source == "frozen":
        key = "frozen"
    elif source == "mid":
        key = "mid"
    else:
        key = ""
    if key:
        label, css, tip = _SOURCE_LABELS[key]
        if key == "close":
            tip = _close_tip(session)
            if md == 2:
                tip += "。冻结：收盘时最后记录的报价"
        view["price_label"] = label
        view["price_label_class"] = css
    else:
        tip = "实时最新价"
        view["price_label"] = ""
        view["price_label_class"] = ""
    stamp = _parse_any(getattr(quote, "ts", None) if quote is not None else None)
    view["price_title"] = _hover(stamp, tip)
    if stamp is not None:
        view["quote_at"] = stamp.isoformat()


def _apply_extended(
    view: dict, quote: Any, overnight: Any, session: dict, nlv: float, *, now: datetime | None = None
) -> bool:
    kind = str(session.get("kind") or "")
    # 昨收是 quote.close。market_price 在盘前经常等于 quote.last，拿它当基准会永远是 +0.0%。
    prev = _px(getattr(quote, "close", 0) if quote is not None else 0)
    if kind in {"overnight", "weekend_24_7", "early"}:
        ext = _px(getattr(overnight, "last", 0) if overnight is not None else 0)
        if ext <= 0:
            ext = _px(getattr(overnight, "close", 0) if overnight is not None else 0)
        if ext <= 0 and overnight is None:
            # 24/7 SMART 单轨：未另订 OVERNIGHT 时，直接采用非冻结的 SMART 最新价/中间价；
            # 在 weekend_24_7 / early（ats_only）时段，严禁把周五盘后或上周末残余旧报价当成本段实时成交重估盈亏。
            md = int(getattr(quote, "market_data_type", 0) or 0) if quote is not None else 0
            if md != 2:
                if kind in {"weekend_24_7", "early"}:
                    cur_tday = equity_trade_date(now) if now is not None else None
                    q_last_ts = int(getattr(quote, "last_ts", 0) or 0) if quote is not None else 0
                    if q_last_ts > 0:
                        q_dt = datetime.fromtimestamp(q_last_ts, tz=timezone.utc)
                        if (
                            str(session_status(q_dt).get("kind") or "") in {"weekend_24_7", "early"}
                            and (cur_tday is None or equity_trade_date(q_dt) == cur_tday)
                        ):
                            ext = _px(getattr(quote, "last", 0) if quote is not None else 0)
                    if ext <= 0 and quote is not None and _px(getattr(quote, "bid", 0)) > 0 and _px(getattr(quote, "ask", 0)) > 0:
                        q_ts_dt = _parse_any(getattr(quote, "ts", None))
                        if (
                            q_ts_dt is not None
                            and str(session_status(q_ts_dt).get("kind") or "") in {"weekend_24_7", "early"}
                            and (cur_tday is None or equity_trade_date(q_ts_dt) == cur_tday)
                            and (now is None or abs((now.astimezone(timezone.utc) - q_ts_dt.astimezone(timezone.utc)).total_seconds()) <= 300.0)
                        ):
                            ext = _stock_mid(quote)
                else:
                    ext = _px(getattr(quote, "last", 0) if quote is not None else 0)
                    if ext <= 0:
                        ext = _stock_mid(quote)
    else:
        ext = _px(getattr(quote, "last", 0) if quote is not None else 0)
        if ext <= 0:
            ext = _stock_mid(quote)
    if ext <= 0:
        return False
    traded = prev <= 0 or abs(ext - prev) > 1e-6
    if traded and kind in {"pre", "post", "overnight", "weekend_24_7", "early"}:
        label = str(session.get("label") or "")
        if label:
            view["price_label"] = label
            view["price_label_class"] = "src"
            view["price_source"] = "extended"
    base = prev
    pct = ((ext - base) / base) if base > 0 else None
    text = f"{session.get('label') or ''} {format_money(ext)}"
    if pct is not None and prev > 0:
        text += f" {pct * 100:+.1f}%"
    view["ext_text"] = text.strip()
    if pct is None or abs(pct) < 1e-12:
        view["ext_css"] = ""
    else:
        view["ext_css"] = "pnl-up" if pct > 0 else "pnl-down"
    _revalue(view, ext, nlv)
    return True


def _revalue(view: dict, price: float, nlv: float) -> None:
    try:
        qty = float(view.get("qty") or 0)
        mult = float(view.get("multiplier") or 1) or 1.0
        avg = float(view.get("avg_cost") or 0)
    except (TypeError, ValueError):
        return
    market_value = price * qty * mult
    ib_mv = view.get("pnl_single_value")
    daily = view.get("daily_pnl")
    if daily is not None and daily != "" and ib_mv not in (None, ""):
        try:
            ib_value = float(ib_mv)
            denom = qty * mult
            if abs(denom) > 1e-12:
                ib_px = ib_value / denom
                view["daily_pnl"] = float(daily) + (price - ib_px) * denom
        except (TypeError, ValueError):
            pass
    view["market_value"] = market_value
    view["unrealized_pnl"] = market_value - avg * qty
    cost = abs(avg * qty)
    view["unrealized_pnl_pct"] = (view["unrealized_pnl"] / cost) if cost > 1e-9 else None
    if nlv:
        view["weight_pct"] = market_value / float(nlv)
    if view.get("daily_pnl") is not None:
        view["daily_pnl_pct"] = daily_pnl_fraction(view.get("daily_pnl"), market_value)
        view["daily_pnl_stale"] = False
    view["market_value_stale"] = False


def _apply_price_day(view: dict, quote: Any) -> None:
    """日涨跌% =（现价 − 昨收）÷ 昨收。

    当日盈亏金额拆成持仓部分（价格变动 × 现有数量）和当日已实现（当日盈亏 − 持仓部分）。
    今天数量比第一次看到的少，标含当日卖出。减过大仓再剩 1 股时，百分比跟价格走，不跟盈亏金额走。
    """
    price = _px(view.get("market_price"))
    prev = _px(getattr(quote, "close", 0) if quote is not None else 0)
    if prev <= 0:
        prev = _px(view.get("prev_close"))
    try:
        qty = float(view.get("qty") or 0)
        mult = float(view.get("multiplier") or 1) or 1.0
    except (TypeError, ValueError):
        qty, mult = 0.0, 1.0
    pct = ((price - prev) / prev) if price > 0 and prev > 0 else None
    view["daily_pnl_pct"] = pct
    position_part = ((price - prev) * qty * mult) if pct is not None else None
    view["daily_position_pnl"] = position_part
    realized = None
    daily = view.get("daily_pnl")
    if position_part is not None and daily not in (None, ""):
        try:
            realized = float(daily) - position_part
        except (TypeError, ValueError):
            realized = None
    view["daily_realized_pnl"] = realized
    sold = False
    open_qty = view.get("day_open_qty")
    if open_qty not in (None, ""):
        try:
            sold = float(qty) < float(open_qty) - 1e-9
        except (TypeError, ValueError):
            sold = False
    view["daily_sold"] = sold


def _remember_daily(cache: "DailyPnlCache | None", view: dict, session: dict, now: datetime) -> None:
    if cache is None:
        return
    local = now.astimezone(ET) if now.tzinfo else now.replace(tzinfo=ET)
    # 隔夜也交易的股票，IB 在下一段开盘前 5 分钟就清零重算，不等 23:55：2026-12-31 晚上实际发生过，
    # 接着记会把盘后那一小段当成全天。盘后 19:55 起不再记。
    if (local.hour, local.minute) >= (19, 55):
        return
    # 只在交易日当天覆盖。周日夜盘的数不属于上周五，不能盖掉上周五的最后一笔。
    if not is_us_equity_session(local.date()):
        return
    daily = view.get("daily_pnl")
    if daily is None or daily == "":
        return
    con_id = int(view.get("con_id") or 0)
    if con_id <= 0:
        return
    day = local.date().isoformat()
    weekday = _WEEKDAY[local.weekday()]
    cache.remember(
        con_id,
        session_date=day,
        weekday=weekday,
        daily_pnl=float(daily),
        daily_pnl_pct=view.get("daily_pnl_pct"),
        symbol=str(view.get("symbol") or ""),
    )


def _last_session_row(cache: "DailyPnlCache | None", view: dict, session: dict) -> dict | None:
    """上一个交易日记下的那份。更早的不算：那天没开合天就没有数。"""
    row = cache.get(int(view.get("con_id") or 0)) if cache is not None else None
    return row if row and row.get("session_date") == session.get("prev_session") else None


def _apply_cached_daily(cache: "DailyPnlCache | None", view: dict, session: dict) -> None:
    if cache is None:
        return
    row = _last_session_row(cache, view, session)
    if not row or row.get("daily_pnl") is None:
        if view.get("daily_pnl") is None:
            view["stale_hint"] = "休市。没有记到上一交易日的当日盈亏"
        return
    view["daily_pnl"] = row["daily_pnl"]
    if row.get("daily_pnl_pct") is not None:
        view["daily_pnl_pct"] = row["daily_pnl_pct"]
    wd = row.get("weekday") or session.get("prev_weekday") or ""
    view["daily_pnl_cached"] = True
    view["stale_hint"] = f"上一交易日（周{wd}）的当日盈亏。休市，灰色显示。"


def _stock_mid(quote: Any) -> float:
    if quote is None:
        return 0.0
    bid = _px(getattr(quote, "bid", 0))
    ask = _px(getattr(quote, "ask", 0))
    if bid > 0 and ask > 0:
        return (bid + ask) / 2.0
    return 0.0


def _px(value: Any) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number <= 0 or number >= 1e300:
        return 0.0
    return number


def _parse_any(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=ZoneInfo("UTC"))
    return parse_ts(str(value or ""))


def _hover(stamp: datetime | None, tip: str) -> str:
    clock = _quote_clock(stamp)
    if clock and tip:
        return f"{clock}。{tip}"
    return clock or tip


def _quote_clock(stamp: datetime | None) -> str:
    if stamp is None:
        return ""
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo("UTC"))
    hkt = stamp.astimezone(HKT)
    et = stamp.astimezone(ET)
    return f"报价时间 {hkt.strftime('%H:%M:%S')} HKT（美东 {et.strftime('%H:%M')}）"


def _close_phrase(session: dict) -> str:
    raw = str(session.get("prev_session") or "")
    wd = str(session.get("prev_weekday") or "")
    if len(raw) >= 10 and wd:
        month = int(raw[5:7])
        day = int(raw[8:10])
        return f"{month}月{day}日（周{wd}）16:00 ET 收盘"
    return "上一交易日 16:00 ET 收盘"


def _close_tip(session: dict) -> str:
    raw = str(session.get("close_date") or "")
    wd = str(session.get("close_weekday") or "")
    hm = str(session.get("close_hm") or "16:00")
    if len(raw) >= 10 and wd:
        month = int(raw[5:7])
        day = int(raw[8:10])
        return f"{month}月{day}日（周{wd}）{hm} ET 收盘"
    return "盘中收盘价"


class DailyPnlCache:
    """周末、假日显示上一交易日重置前最后一笔当日盈亏。

    写在引擎 data_dir，进程重启后还在。19:55 ET 及之后不再覆盖，避免重置后的数盖掉当天的。
    """

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.rows: dict[str, dict] = {}
        self._load()

    def remember(
        self,
        con_id: int,
        *,
        session_date: str,
        weekday: str,
        daily_pnl: float,
        daily_pnl_pct: Any,
        symbol: str,
    ) -> None:
        pct = None
        if daily_pnl_pct not in (None, ""):
            try:
                pct = float(daily_pnl_pct)
            except (TypeError, ValueError):
                pct = None
        with self._lock:
            self.rows[str(int(con_id))] = {
                "session_date": session_date,
                "weekday": weekday,
                "daily_pnl": float(daily_pnl),
                "daily_pnl_pct": pct,
                "symbol": symbol,
            }
            snapshot = dict(self.rows)
        self._save(snapshot)

    def get(self, con_id: int) -> dict | None:
        with self._lock:
            row = self.rows.get(str(int(con_id)))
            return dict(row) if row else None

    def _load(self) -> None:
        if self.path is None or not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        rows = raw.get("rows") if isinstance(raw, dict) else None
        if isinstance(rows, dict):
            self.rows = {str(key): value for key, value in rows.items() if isinstance(value, dict)}

    def _save(self, snapshot: dict[str, dict] | None = None) -> None:
        if self.path is None:
            return
        if snapshot is None:
            with self._lock:
                snapshot = dict(self.rows)
        try:
            atomic_write_json(self.path, {"rows": snapshot}, indent=None)
        except OSError:
            return
