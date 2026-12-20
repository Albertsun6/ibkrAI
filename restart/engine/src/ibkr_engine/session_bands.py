"""分时 / 五日 / 分钟 K 的四时段：夜盘、盘前、盘中、盘后。

夜盘起止只认 OVERNIGHT 合约详情里的 tradingHours（时区按 US/Eastern）。
盘前 04:00–09:30、盘中 09:30–16:00、盘后 16:00–20:00 是 SMART、useRTH=0 那一段的钟点。
K 线的 date/time 必须已经是美东。分钟历史在 detail_feed 里用 formatDate=2，
把 UTC epoch 换成美东后再交给这里；登录时区的墙钟对不上这些窗口。
一个交易日从前一晚夜盘开始算到当天盘后；周日夜盘起点以 tradingHours 为准（实测是 18:00，不写死）。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

SESSION_ZH = {
    "overnight": "夜盘",
    "pre": "盘前",
    "rth": "盘中",
    "post": "盘后",
}

NO_OVERNIGHT_NOTE = "这只没有夜盘数据，只画盘前、盘中、盘后。"
OVERNIGHT_LOADING_NOTE = "夜盘还在向 IB 取，先画盘前、盘中、盘后。"
OVERNIGHT_STALE_NOTE = "夜盘这次没更新，图上仍是上次取到的夜盘。"

# 23×5 SMART useRTH=0 四时段边界（ADR-0010）：
# 夜盘 21:00–04:00、盘前 04:00–09:30、盘中 09:30–16:00、盘后 16:00–20:00。
_PRE_START = 4 * 60
_RTH_START = 9 * 60 + 30
_RTH_END = 16 * 60
_POST_END = 20 * 60
_OVERNIGHT_START = 21 * 60

_RANGE = re.compile(r"(\d{8}):(\d{4})-(?:(\d{8}):)?(\d{4})")


def eastern_zone(name: str = "") -> ZoneInfo:
    """合约时区。US/Eastern 与 America/New_York 是同一套钟。认不出就用美东。"""
    text = (name or "").strip()
    if text in ("", "US/Eastern", "EST", "EDT", "America/New_York"):
        return ET
    try:
        return ZoneInfo(text)
    except Exception:
        return ET


def parse_trading_hours(text: str, time_zone: str = "") -> list[tuple[datetime, datetime]]:
    """解析 IB tradingHours。

    例：``20261004:1800-20261005:0400;20261005:2000-20261006:0400;20261006:CLOSED``。
    同一天多段用逗号隔开。CLOSED 跳过。结束不晚于开始时再加一天。
    """
    tz = eastern_zone(time_zone)
    out: list[tuple[datetime, datetime]] = []
    for part in str(text or "").split(";"):
        chunk = part.strip()
        if not chunk:
            continue
        found = False
        for match in _RANGE.finditer(chunk):
            found = True
            day1, hm1, day2, hm2 = match.groups()
            start = _stamp(day1, hm1, tz)
            end = _stamp(day2 or day1, hm2, tz)
            if start is None or end is None:
                continue
            if end <= start:
                end = end + timedelta(days=1)
            out.append((start, end))
        if not found:
            continue
    out.sort(key=lambda pair: pair[0])
    return out


def merge_session_bars(
    smart_bars: list[dict],
    overnight_bars: list[dict],
    windows: list[tuple[datetime, datetime]] | None = None,
) -> list[dict]:
    """按时间合并 SMART 与 OVERNIGHT，同一分钟只留一根。

    盘前 / 盘中 / 盘后优先留 SMART；夜盘优先留 OVERNIGHT。
    两边都有量时也按这个时段规则，避免夜盘收盘那一分钟盖住 04:00 盘前。
    一边有成交、另一边成交是 0（IB 用前值补的空分钟）时留有成交的那根。
    """
    spans = list(windows or [])
    chosen: dict[str, dict] = {}
    for row in smart_bars or []:
        _put(chosen, row, "smart", spans)
    for row in overnight_bars or []:
        _put(chosen, row, "overnight", spans)
    return [chosen[key] for key in sorted(chosen)]


def overnight_note(*, loading: bool, error: str, overnight_count: int) -> str:
    """没有夜盘时页面只加这一句，不当成整图失败。"""
    if overnight_count > 0:
        if error:
            return OVERNIGHT_STALE_NOTE
        return ""
    if loading:
        return OVERNIGHT_LOADING_NOTE
    return NO_OVERNIGHT_NOTE


def extended_last(bars: list[dict]) -> dict:
    """行情区用的夜盘 / 盘前 / 盘后最新价。没有就时段名仍写夜盘、价格空。"""
    best: dict | None = None
    best_key = ""
    for row in bars or []:
        session = row.get("session") or ""
        if session not in ("overnight", "pre", "post"):
            continue
        key = str(row.get("ts") or "")
        if best is None or key >= best_key:
            best = row
            best_key = key
    if best is None:
        return {"session": "", "session_zh": "夜盘", "last": None, "time": "", "session_date": ""}
    last = best.get("close")
    try:
        last_n = float(last) if last is not None else None
    except (TypeError, ValueError):
        last_n = None
    return {
        "session": best.get("session") or "",
        "session_zh": best.get("session_zh") or SESSION_ZH.get(best.get("session") or "", "夜盘"),
        "last": last_n,
        "time": best.get("time") or "",
        "session_date": str(best.get("session_date") or best.get("date") or "")[:10],
    }


def in_regular_session(row: dict) -> bool:
    """均价只累计盘中。已标好时段的听时段；老数据没有时段时看钟点，没时间的仍算进去。"""
    session = row.get("session") or ""
    if session:
        return session == "rth"
    minutes = _minutes(str(row.get("time") or ""))
    if minutes is None:
        return True
    return _RTH_START <= minutes < _RTH_END


def _put(chosen: dict[str, dict], row: dict, source: str, windows: list[tuple[datetime, datetime]]) -> None:
    if not isinstance(row, dict):
        return
    stamp = _bar_dt(row)
    key = _bar_key(row, stamp)
    if not key:
        return
    session = _session_of(stamp, source, windows)
    item = dict(row)
    item["source"] = source
    item["session"] = session
    sess_zh = SESSION_ZH.get(session, "")
    if session == "overnight" and not windows and stamp is not None:
        from ibkr_engine.us_session import session_status

        sk = str(session_status(stamp).get("kind") or "")
        if sk == "weekend_24_7":
            sess_zh = "24/7·周末"
        elif sk == "early":
            sess_zh = "24/7·夜盘"
    item["session_zh"] = sess_zh
    if stamp is not None:
        item["ts"] = stamp.strftime("%Y-%m-%d %H:%M")
        item["session_date"] = _trading_day(stamp, session, windows)
    elif row.get("date"):
        item["session_date"] = str(row.get("date"))[:10]
    prev = chosen.get(key)
    chosen[key] = item if prev is None else _prefer(prev, item)


def _prefer(left: dict, right: dict) -> dict:
    left_vol = _volume(left)
    right_vol = _volume(right)
    if left_vol > 0 and right_vol <= 0:
        return left
    if right_vol > 0 and left_vol <= 0:
        return right
    for item in (left, right):
        if item.get("source") == "smart" and item.get("session") in ("pre", "rth", "post"):
            return item
    for item in (left, right):
        if item.get("source") == "overnight":
            return item
    return left


def _session_of(stamp: datetime | None, source: str, windows: list[tuple[datetime, datetime]]) -> str:
    """24/7 四时段判定（ADR-0032）：非美股交易日（周六/周日/假日）及 20:00–04:00 ET 一律归夜盘，严防周末柱污染盘中 rth。"""
    if stamp is not None and _in_windows(stamp, windows):
        return "overnight"
    if stamp is not None:
        from ibkr_engine.us_session import is_us_equity_session

        if not is_us_equity_session(stamp.date()):
            return "overnight"
        minutes = stamp.hour * 60 + stamp.minute
        if _PRE_START <= minutes < _RTH_START:
            return "pre"
        if _RTH_START <= minutes < _RTH_END:
            return "rth"
        if _RTH_END <= minutes < _POST_END:
            return "post"
        if minutes >= _POST_END or minutes < _PRE_START:
            return "overnight"
    if source == "overnight":
        return "overnight"
    return ""


def _trading_day(stamp: datetime, session: str, windows: list[tuple[datetime, datetime]]) -> str:
    """夜盘归到下一有效交易日；其余用日历日。"""
    if session == "overnight":
        if windows:
            for start, end in windows:
                if start <= stamp < end:
                    return end.date().isoformat()
        return _fallback_trading_day(stamp).isoformat()
    return stamp.date().isoformat()


def _fallback_trading_day(stamp: datetime):
    """委托 us_session.equity_trade_date 统一归日（自动跳过周末与节假日）。"""
    from ibkr_engine.us_session import equity_trade_date

    return equity_trade_date(stamp)


def _in_windows(stamp: datetime, windows: list[tuple[datetime, datetime]]) -> bool:
    for start, end in windows:
        if start <= stamp < end:
            return True
    return False


def _bar_dt(row: dict) -> datetime | None:
    date = str(row.get("date") or "")[:10]
    hm = str(row.get("time") or "")
    if len(date) < 10 or not hm:
        return None
    minutes = _minutes(hm)
    if minutes is None:
        return None
    try:
        year, month, day = (int(x) for x in date.split("-"))
    except ValueError:
        return None
    return datetime(year, month, day, minutes // 60, minutes % 60, tzinfo=ET)


def _bar_key(row: dict, stamp: datetime | None) -> str:
    if stamp is not None:
        return stamp.strftime("%Y-%m-%d %H:%M")
    ts = str(row.get("ts") or "").strip()
    if ts:
        return ts
    date = str(row.get("date") or "")[:10]
    hm = str(row.get("time") or "")
    return f"{date} {hm}".strip()


def _minutes(hm: str) -> int | None:
    text = hm.strip()
    if len(text) < 4 or ":" not in text:
        return None
    hour_s, minute_s = text.split(":", 1)
    try:
        hour = int(hour_s)
        minute = int(minute_s[:2])
    except ValueError:
        return None
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def _volume(row: dict) -> float:
    try:
        vol = float(row.get("volume") or 0)
    except (TypeError, ValueError):
        return 0.0
    if vol != vol or vol < 0:
        return 0.0
    return vol


def _stamp(day: str, hm: str, tz: ZoneInfo) -> datetime | None:
    if len(day) != 8 or len(hm) != 4:
        return None
    try:
        return datetime(
            int(day[0:4]),
            int(day[4:6]),
            int(day[6:8]),
            int(hm[0:2]),
            int(hm[2:4]),
            tzinfo=tz,
        )
    except ValueError:
        return None
