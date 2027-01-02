"""最近一个美股交易日。

成交页不再用「美东日历上的今天」。周末和全日休市要回到上一个还开市的日子。
盘前、盘后只要这一天交易所开市，就算这一天，不退回前一天。
早收盘的日子仍然算交易日。
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from ibkr_engine.clock import ET
from ibkr_engine.session_bands import _POST_END, _PRE_START, _RTH_END, _RTH_START

HKT = ZoneInfo("Asia/Hong_Kong")
_WEEKDAY = "一二三四五六日"

# 24/7 美股全时段钟点（ADR-0010 / ADR-0032）：
# 常规夜盘 21:00–04:00 ET；20:00–21:00 ET（工作日非假日前夜）与周末（周一假日延续至周一 04:00 ET）
# 经 SMART 自动路由至 Bruce Markets ATS / IBEOS，开放正股限价单 24/7 交易（ats_only=True）。
_PAUSE_START = _POST_END  # 20:00 ET
_OVERNIGHT_START = 21 * 60  # 21:00 ET
_OVERNIGHT_END = _PRE_START  # 04:00 ET
_EARLY_RTH_END = 13 * 60

# 纽交所 13:00 ET 早收盘。不含全日休市。
_EARLY_CLOSES = frozenset(
    {
        date(2025, 7, 3),
        date(2025, 11, 28),
        date(2025, 12, 24),
        date(2026, 11, 27),
        date(2026, 12, 24),
        date(2027, 11, 26),
        date(2028, 7, 3),
        date(2028, 11, 24),
        date(2029, 7, 3),
        date(2029, 11, 23),
        date(2029, 12, 24),
    }
)

# 纽交所全日休市。不含早收盘。年份不够用时，周末逻辑仍然有效。
_FULL_HOLIDAYS = frozenset(
    {
        date(2025, 1, 1),
        date(2025, 1, 9),
        date(2025, 1, 20),
        date(2025, 2, 17),
        date(2025, 4, 18),
        date(2025, 5, 26),
        date(2025, 6, 19),
        date(2025, 7, 4),
        date(2025, 9, 1),
        date(2025, 11, 27),
        date(2025, 12, 25),
        date(2026, 1, 1),
        date(2026, 1, 19),
        date(2026, 2, 16),
        date(2026, 4, 3),
        date(2026, 5, 25),
        date(2026, 6, 19),
        date(2026, 7, 3),
        date(2026, 9, 7),
        date(2026, 11, 26),
        date(2026, 12, 25),
        date(2027, 1, 1),
        date(2027, 1, 18),
        date(2027, 2, 15),
        date(2027, 3, 26),
        date(2027, 5, 31),
        date(2027, 6, 18),
        date(2027, 7, 5),
        date(2027, 9, 6),
        date(2027, 11, 25),
        date(2027, 12, 24),
        date(2028, 1, 17),
        date(2028, 2, 21),
        date(2028, 4, 14),
        date(2028, 5, 29),
        date(2028, 6, 19),
        date(2028, 7, 4),
        date(2028, 9, 4),
        date(2028, 11, 23),
        date(2028, 12, 25),
        date(2029, 1, 1),
        date(2029, 1, 15),
        date(2029, 2, 19),
        date(2029, 3, 30),
        date(2029, 5, 28),
        date(2029, 6, 19),
        date(2029, 7, 4),
        date(2029, 9, 3),
        date(2029, 11, 22),
        date(2029, 12, 25),
    }
)


def is_us_equity_session(day: date) -> bool:
    if day.weekday() >= 5:
        return False
    return day not in _FULL_HOLIDAYS


def last_us_equity_session(moment: datetime) -> date:
    """moment 所在的美东日期如果开市，就返回这一天；否则往前找到上一个交易日。"""
    local = _as_et(moment)
    day = local.date()
    while not is_us_equity_session(day):
        day -= timedelta(days=1)
    return day


def next_us_equity_session(day: date) -> date:
    """严格晚于 day 的下一个美股有效交易日（自动跳过周末与节假日）。"""
    nxt = day + timedelta(days=1)
    while not is_us_equity_session(nxt):
        nxt += timedelta(days=1)
    return nxt


def equity_trade_date(moment: datetime) -> date:
    """23×5 统一归属交易日（ADR-0010）：

    - 美东 >= 20:00（日切停盘窗与夜盘起算）：归属下一有效交易日（自动跳过周末与节假日）。
    - 美东 < 20:00：当日为交易日则归当日，否则（周末/节假日白天）归下一有效交易日。
    """
    local = _as_et(moment)
    minutes = local.hour * 60 + local.minute
    day = local.date()
    if minutes >= _PAUSE_START:
        return next_us_equity_session(day)
    if is_us_equity_session(day):
        return day
    return next_us_equity_session(day)


def is_us_equity_extended_open(moment: datetime) -> bool:
    """美股行情时段，含符合条件的 24/7 时段。不能据此判断单个合约可否下单。"""
    return not bool(session_status(moment).get("closed"))


def is_early_close(day: date) -> bool:
    return day in _EARLY_CLOSES


def session_status(moment: datetime, *, for_orders: bool = False) -> dict:
    """持仓页时段徽章。只看本地钟、全日休市表和盘前/盘中/盘后钟点，不向 IB 请求。

    for_orders 保留票据默认值和网格暂停规则，不随行情新增的窗口自动扩大。
    closed 为真时市值和当日盈亏按休市变灰。show_ext 为真时现价主值保持盘中收盘，另列盘外价。
    """
    local = _as_et(moment)
    minutes = local.hour * 60 + local.minute
    day = local.date()
    weekday = local.weekday()
    hkt = local.astimezone(HKT)
    clock = f"美东 {local.strftime('%H:%M')} · 香港 {hkt.strftime('%H:%M')}"

    def pack(
        label: str,
        kind: str,
        *,
        closed: bool,
        extended: bool,
        show_ext: bool,
        ats_only: bool = False,
    ) -> dict:
        prev = last_us_equity_session(local)
        close_day = _rth_close_day(local, kind)
        done_rth_day = _completed_rth_day(local, kind)
        early = is_early_close(close_day) if close_day else False
        close_hm = "13:00" if early else "16:00"
        return {
            "label": label,
            "kind": kind,
            "closed": closed,
            "extended": extended,
            "show_ext": show_ext,
            "ats_only": ats_only,
            "et": local.strftime("%H:%M"),
            "hkt": hkt.strftime("%H:%M"),
            "clock": clock,
            "prev_session": prev.isoformat(),
            "prev_weekday": _WEEKDAY[prev.weekday()],
            "close_date": close_day.isoformat() if close_day else "",
            "completed_rth_date": done_rth_day.isoformat() if done_rth_day else "",
            "close_weekday": _WEEKDAY[close_day.weekday()] if close_day else "",
            "close_hm": close_hm,
            "early_close": is_early_close(day),
            "trade_date": equity_trade_date(local).isoformat(),
        }

    friday_evening = weekday == 4 and minutes >= _PAUSE_START
    saturday = weekday == 5
    sunday_before = weekday == 6 and minutes < _OVERNIGHT_START
    # IBKR 假日周末仍有 BRUCE。正常周日 21 点起优先显示覆盖面更广的夜盘。
    monday_holiday = weekday == 0 and day in _FULL_HOLIDAYS
    weekend_extension = (
        (weekday == 6 and day + timedelta(days=1) in _FULL_HOLIDAYS)
        or (monday_holiday and minutes < _OVERNIGHT_END)
    )
    if friday_evening or saturday or sunday_before or (weekend_extension and not for_orders):
        fri = day - timedelta(days=(weekday - 4) % 7)
        mon = fri + timedelta(days=3)
        holiday_weekend = (
            (weekday == 4 and fri in _FULL_HOLIDAYS)
            or (weekday == 5 and (fri in _FULL_HOLIDAYS or mon in _FULL_HOLIDAYS))
            or (weekday == 6 and mon in _FULL_HOLIDAYS)
        )
        if for_orders and holiday_weekend:
            return pack("休市·假日", "holiday", closed=True, extended=False, show_ext=False, ats_only=False)
        return pack("24/7·周末", "weekend_24_7", closed=False, extended=True, show_ext=True, ats_only=True)

    # 节假日当晚若次日开市，IBKR 早段从 18:00 开始。接受委托时间不等于成交时段。
    early_start = 18 * 60 if not for_orders and day in _FULL_HOLIDAYS else _PAUSE_START
    if early_start <= minutes < _OVERNIGHT_START:
        target = day + timedelta(days=1)
        if not is_us_equity_session(target):
            return pack("休市·假日", "holiday", closed=True, extended=False, show_ext=False, ats_only=False)
        return pack("24/7·夜盘", "early", closed=False, extended=True, show_ext=True, ats_only=True)

    in_overnight = minutes >= _OVERNIGHT_START or minutes < _OVERNIGHT_END
    if in_overnight:
        target = day + timedelta(days=1) if minutes >= _OVERNIGHT_START else day
        if target.weekday() >= 5:
            return pack("休市·周末", "weekend", closed=True, extended=False, show_ext=False)
        if not is_us_equity_session(target):
            return pack("休市·假日", "holiday", closed=True, extended=False, show_ext=False)
        return pack("夜盘", "overnight", closed=False, extended=True, show_ext=True)

    if not is_us_equity_session(day):
        if weekday >= 5:
            return pack("休市·周末", "weekend", closed=True, extended=False, show_ext=False)
        return pack("休市·假日", "holiday", closed=True, extended=False, show_ext=False)

    rth_end = _EARLY_RTH_END if is_early_close(day) else _RTH_END
    if _PRE_START <= minutes < _RTH_START:
        return pack("盘前", "pre", closed=False, extended=True, show_ext=True)
    if _RTH_START <= minutes < rth_end:
        return pack("盘中", "rth", closed=False, extended=False, show_ext=False)
    # NYSE 提前收盘的晚市到 17:00 ET。网格与订单预设仍按原先 13:00 截止。
    if is_early_close(day) and (for_orders or minutes >= 17 * 60):
        return pack("早收盘", "early_close", closed=True, extended=False, show_ext=True)
    return pack("盘后", "post", closed=False, extended=True, show_ext=True)


def matches_session(ts: int, kind: str, trade_date: str) -> bool:
    """周末与假日晚间可能归入同一交易日，必须同时匹配成交时段。"""
    if not ts or ts <= 0 or not trade_date:
        return False
    actual = session_status(datetime.fromtimestamp(ts, ET))
    return actual["kind"] == kind and actual["trade_date"] == trade_date


@lru_cache(maxsize=8)
def _clock_windows(day: date) -> tuple[tuple[int, str], ...]:
    """美东自然日生成实际切换点，跨夏令时不能按固定 24 小时平移。"""
    windows = []
    for offset in range(3):
        start = datetime.combine(day + timedelta(days=offset), time.min, tzinfo=ET)
        for minute in (0, _PRE_START, _RTH_START, _EARLY_RTH_END, _RTH_END,
                       17 * 60, 18 * 60, _POST_END, _OVERNIGHT_START):
            at = start + timedelta(minutes=minute)
            kind = session_status(at)["kind"]
            if not windows or windows[-1][1] != kind:
                windows.append((int(at.timestamp()), kind))
    end = datetime.combine(day + timedelta(days=3), time.min, tzinfo=ET)
    windows.append((int(end.timestamp()), ""))
    return tuple(windows)


def session_snapshot(moment: datetime) -> dict:
    """只在快照附上短期时刻表，行情推送间隔内顶栏也能准时切换。"""
    return {**session_status(moment), "clock_windows": _clock_windows(_as_et(moment).date())}


def _as_et(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=ET)
    return moment.astimezone(ET)


def _rth_close_day(local: datetime, kind: str) -> date | None:
    """主价格上那笔盘中收盘属于哪一天。"""
    day = local.date()
    if kind in {"rth", "post", "early_close", "pause", "early"}:
        return day if is_us_equity_session(day) else last_us_equity_session(local)
    if kind == "pre":
        return last_us_equity_session(datetime.combine(day - timedelta(days=1), time(12, 0), tzinfo=ET))
    if kind == "overnight":
        if local.hour * 60 + local.minute >= _OVERNIGHT_START and is_us_equity_session(day):
            return day
        return last_us_equity_session(datetime.combine(day - timedelta(days=1), time(12, 0), tzinfo=ET))
    return last_us_equity_session(local)


def _completed_rth_day(local: datetime, kind: str) -> date | None:
    """截至 moment 已正式收盘完成的最近一个常规交易日（盘中不含当天）。"""
    if kind == "rth":
        return last_us_equity_session(datetime.combine(local.date() - timedelta(days=1), time(12, 0), tzinfo=ET))
    return _rth_close_day(local, kind)


def completed_rth_date(moment: datetime) -> date | None:
    """对外导出：截至 moment 已完成常规收盘的最近美股交易日。"""
    st = session_status(moment)
    raw = str(st.get("completed_rth_date") or "")
    return date.fromisoformat(raw) if raw else None


def rth_close_dt(day_str: str) -> datetime | None:
    """返回指定 YYYY-MM-DD 交易日常规收盘的美东精确时刻（早收盘日 13:00，其余 16:00）。"""
    raw = str(day_str or "").strip()[:10]
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        return None
    close_min = _EARLY_RTH_END if is_early_close(d) else _RTH_END
    return datetime.combine(d, time(close_min // 60, close_min % 60), tzinfo=ET)


def bars_missed_close(fetched_at: str, moment: datetime) -> bool:
    """K 线抓取时间早于最近一次已完成的常规收盘：图上至少缺一个交易日的走势。"""
    day = completed_rth_date(moment)
    close_dt = rth_close_dt(day.isoformat()) if day else None
    if not fetched_at or close_dt is None:
        return False
    return datetime.fromisoformat(fetched_at) < close_dt


def bars_stale_until(last_bar: dict, fetched: str, *, minute: bool, rth: int, failing: bool, moment: datetime) -> str:
    """旧 K 线停在哪一刻（美东）；不算旧时返回空串。

    两种算旧：缺了已收盘的交易日；或分钟线在开市时段里取不到新数据。周末取不到不算，因为没有新的常规走势。
    """
    open_kinds = {"rth"} if rth else {"overnight", "pre", "rth", "post"}
    stuck = minute and failing and str(session_status(moment).get("kind") or "") in open_kinds
    if not fetched or not (stuck or bars_missed_close(fetched, moment)):
        return ""
    return " ".join(x for x in (str(last_bar.get("date") or "")[:10], str(last_bar.get("time") or "") if minute else "") if x)


def is_completed_daily_bar(day_str: str, bars_at: float) -> bool:
    """当日 K 带真实抓取时间戳 bars_at 时，拦截收盘前(如 15:50 ET)抓到的未完成当日快照。"""
    raw = str(day_str or "").strip()[:10]
    if not raw or len(raw) != 10:
        return False
    if bars_at < 1_500_000_000.0:
        return True
    close_dt = rth_close_dt(raw)
    if close_dt is None:
        return False
    fetch_dt = datetime.fromtimestamp(float(bars_at), tz=timezone.utc).astimezone(ET)
    return fetch_dt >= close_dt
