"""离线样本。不访问网络。"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.bars import Bar

ET = ZoneInfo("America/New_York")
DAY = datetime(2026, 10, 6, tzinfo=ET)


def at(hour: int, minute: int, *, day: datetime = DAY) -> datetime:
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def bar(hour: int, minute: int, price: float = 100.0, volume: float = 1000.0, *, low: float | None = None, high: float | None = None) -> Bar:
    moment = at(hour, minute)
    return Bar(
        ts=moment,
        open=price,
        high=price if high is None else high,
        low=price if low is None else low,
        close=price,
        volume=volume,
    )


def minute_bars() -> list[Bar]:
    """08:00–10:00，多数收在 100。09:36 收 102 且放量，用来触发 5 分钟涨跌、ORB 和放量。"""
    bars: list[Bar] = []
    cursor = at(8, 0)
    end = at(10, 0)
    while cursor <= end:
        if cursor.hour == 9 and cursor.minute == 36:
            bars.append(bar(9, 36, 102.0, volume=3000))
        else:
            bars.append(bar(cursor.hour, cursor.minute, 100.0, volume=1000))
        cursor += timedelta(minutes=1)
    return bars


def daily_bars(days: int = 20) -> list[Bar]:
    """会话日之前的日 K。高低相差 2，收盘 100，Wilder ATR 等于 2。"""
    found: list[Bar] = []
    day = datetime(2026, 10, 5, 9, 30, tzinfo=ET)
    while len(found) < days:
        if day.weekday() < 5:
            found.append(
                Bar(
                    ts=day,
                    open=100.0,
                    high=101.0,
                    low=99.0,
                    close=100.0,
                    volume=1_000_000,
                )
            )
        day -= timedelta(days=1)
    found.reverse()
    return found


def clock() -> datetime:
    return at(10, 0)
