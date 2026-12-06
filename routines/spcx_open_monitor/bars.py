"""分钟 K 线。时间一律带时区，会话用美东时钟切，不用 UTC 的日期。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Bar:
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        if self.ts.tzinfo is None:
            raise ValueError("K 线时间必须带时区")

    def at(self, tz: ZoneInfo) -> datetime:
        return self.ts.astimezone(tz)


def parse_epoch(value: int | float, tz: timezone = timezone.utc) -> datetime:
    return datetime.fromtimestamp(int(value), tz)


def on_date(bars: list[Bar], tz: ZoneInfo, day) -> list[Bar]:
    return [bar for bar in bars if bar.at(tz).date() == day]


def between(bars: list[Bar], tz: ZoneInfo, start: datetime, end: datetime) -> list[Bar]:
    """[start, end)。start 和 end 都是带时区的时间。"""
    out = []
    for bar in bars:
        local = bar.at(tz)
        if start <= local < end:
            out.append(bar)
    return out


def session_open(day, tz: ZoneInfo, clock: time) -> datetime:
    return datetime(day.year, day.month, day.day, clock.hour, clock.minute, tzinfo=tz)


def combine(day, tz: ZoneInfo, clock: time) -> datetime:
    return session_open(day, tz, clock)


def sort_unique(bars: list[Bar]) -> list[Bar]:
    ordered = sorted(bars, key=lambda bar: bar.ts)
    deduped: list[Bar] = []
    for bar in ordered:
        if deduped and deduped[-1].ts == bar.ts:
            deduped[-1] = bar
        else:
            deduped.append(bar)
    return deduped


def age_minutes(bar: Bar, now: datetime) -> float:
    return (now.astimezone(timezone.utc) - bar.ts.astimezone(timezone.utc)).total_seconds() / 60


def plus_minutes(moment: datetime, minutes: int) -> datetime:
    return moment + timedelta(minutes=minutes)
