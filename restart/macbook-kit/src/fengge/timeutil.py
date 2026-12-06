"""US Eastern scheduling with automatic Hong Kong offset after DST changes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
UTC = ZoneInfo("UTC")

DEFAULT_JOBS: dict[str, time] = {
    "overnight": time(19, 30),
    "preopen": time(4, 0),
    "premarket": time(8, 0),
    "macro": time(8, 40),
    "postopen": time(10, 0),
}

REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)


def now_utc() -> datetime:
    return datetime.now(tz=UTC)


def to_et(dt: datetime | None = None) -> datetime:
    dt = dt or now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(ET)


def to_hkt(dt: datetime | None = None) -> datetime:
    dt = dt or now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(HKT)


def hkt_offset_hours(dt: datetime | None = None) -> int:
    """Hong Kong minus US Eastern in whole hours. 12 during EDT, 13 during EST."""
    et = to_et(dt)
    hkt = to_hkt(dt)
    delta = hkt.replace(tzinfo=None) - et.replace(tzinfo=None)
    return int(round(delta.total_seconds() / 3600))


def combine_et(day: date, hhmm: time) -> datetime:
    return datetime(day.year, day.month, day.day, hhmm.hour, hhmm.minute, tzinfo=ET)


def job_et_time(job: str, jobs: dict[str, time] | None = None) -> time:
    table = jobs or DEFAULT_JOBS
    if job not in table:
        raise KeyError(f"unknown job: {job}")
    return table[job]


def fire_datetimes(job: str, on_et_date: date, jobs: dict[str, time] | None = None) -> tuple[datetime, datetime]:
    et_dt = combine_et(on_et_date, job_et_time(job, jobs))
    return et_dt, et_dt.astimezone(HKT)


def job_due(
    job: str,
    now: datetime | None = None,
    *,
    window_minutes: int = 8,
    jobs: dict[str, time] | None = None,
) -> bool:
    """True when current US Eastern clock is inside the job's fire window."""
    now_et = to_et(now)
    target = job_et_time(job, jobs)
    start = combine_et(now_et.date(), target)
    end = start + timedelta(minutes=window_minutes)
    return start <= now_et < end


def hkt_clock_for_job(job: str, on_et_date: date, jobs: dict[str, time] | None = None) -> time:
    _, hkt_dt = fire_datetimes(job, on_et_date, jobs)
    return hkt_dt.timetz().replace(tzinfo=None) if False else time(hkt_dt.hour, hkt_dt.minute)


def hkt_times_for_both_offsets(job: str, jobs: dict[str, time] | None = None) -> list[time]:
    """HKT clock times used by launchd (EDT +12h and EST +13h)."""
    et = job_et_time(job, jobs)
    seen: list[time] = []
    for offset in (12, 13):
        minutes = et.hour * 60 + et.minute + offset * 60
        minutes %= 24 * 60
        hhmm = time(minutes // 60, minutes % 60)
        if hhmm not in seen:
            seen.append(hhmm)
    return seen


def is_us_weekend(day: date) -> bool:
    return day.weekday() >= 5


def parse_dates(raw: list[str] | None) -> set[date]:
    out: set[date] = set()
    for item in raw or []:
        out.add(date.fromisoformat(str(item)))
    return out


@dataclass(frozen=True)
class MarketCalendar:
    full_closes: set[date]
    early_closes: set[date]

    def is_full_close(self, day: date) -> bool:
        return day in self.full_closes

    def is_early_close(self, day: date) -> bool:
        return day in self.early_closes

    def is_equity_session(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self.full_closes


def in_regular_hours(now: datetime | None = None, calendar: MarketCalendar | None = None) -> bool:
    now_et = to_et(now)
    day = now_et.date()
    if calendar and not calendar.is_equity_session(day):
        return False
    close = time(13, 0) if calendar and calendar.is_early_close(day) else REGULAR_CLOSE
    return REGULAR_OPEN <= now_et.timetz().replace(tzinfo=None) < close


def in_night_increment_window(now: datetime | None = None, jobs: dict[str, time] | None = None) -> bool:
    """HKT from postopen through next overnight (exclusive of overnight fire)."""
    now_hkt = to_hkt(now)
    post = hkt_clock_for_job("postopen", to_et(now).date(), jobs)
    over = hkt_clock_for_job("overnight", to_et(now).date(), jobs)
    clock = time(now_hkt.hour, now_hkt.minute)
    if post <= over:
        return post <= clock < over
    return clock >= post or clock < over


def in_day_increment_window(now: datetime | None = None, jobs: dict[str, time] | None = None) -> bool:
    """HKT overnight through preopen: US overnight session."""
    now_hkt = to_hkt(now)
    over = hkt_clock_for_job("overnight", to_et(now).date(), jobs)
    pre = hkt_clock_for_job("preopen", to_et(now).date(), jobs)
    clock = time(now_hkt.hour, now_hkt.minute)
    if over <= pre:
        return over <= clock < pre
    return clock >= over or clock < pre


def increment_interval_minutes(
    now: datetime | None = None,
    *,
    calendar: MarketCalendar | None = None,
    jobs: dict[str, time] | None = None,
    regular_minutes: int = 30,
    offhours_minutes: int = 60,
) -> int | None:
    """Return minutes between increment checks, or None if no increment now.

    Night window (after postopen until overnight): 30 min in regular US hours, 60 after hours.
    Day window (overnight until preopen): always 60.
    Weekend/holiday daytime: no scheduled increment (high-impact alerts still allowed elsewhere).
    """
    now_et = to_et(now)
    if in_night_increment_window(now, jobs):
        if in_regular_hours(now, calendar):
            return regular_minutes
        return offhours_minutes
    if in_day_increment_window(now, jobs):
        if is_us_weekend(now_et.date()) or (calendar and calendar.is_full_close(now_et.date())):
            return None
        return offhours_minutes
    return None


def should_run_scheduled(
    job: str,
    now: datetime | None = None,
    *,
    calendar: MarketCalendar | None = None,
    macro_dates: set[date] | None = None,
    window_minutes: int = 8,
    jobs: dict[str, time] | None = None,
    saturday_overnight: bool = True,
) -> bool:
    now_et = to_et(now)
    day = now_et.date()
    if not job_due(job, now, window_minutes=window_minutes, jobs=jobs):
        return False
    return job_runs_on_day(job, day, calendar=calendar, macro_dates=macro_dates, saturday_overnight=saturday_overnight)


def job_runs_on_day(
    job: str,
    day: date,
    *,
    calendar: MarketCalendar | None = None,
    macro_dates: set[date] | None = None,
    saturday_overnight: bool = True,
) -> bool:
    """该任务在这个美东日期是否排了班（不看钟点）。"""
    if job == "macro":
        return day in (macro_dates or set())
    if job == "overnight":
        # 隔夜摘要按美东晚上 19:30 排班，对应香港次日 07:30（冬令时 08:30）。
        # 计划书 4.3：香港周六 07:30 照常（= 美东周五晚）；香港周日不发（= 美东周六晚）；
        # 香港周一 07:30 发「周末摘要」（= 美东周日晚）。
        # （起步包原来把美东周六晚当成要发、周日晚不发，正好差了一天，这里修正。）
        wd = day.weekday()
        if wd == 4:
            return saturday_overnight
        if wd == 5:
            return False
        return True
    if calendar and not calendar.is_equity_session(day):
        return False
    if is_us_weekend(day):
        return False
    return True


def briefing_label(job: str, now: datetime | None = None) -> str:
    now_et = to_et(now)
    if job == "overnight" and now_et.weekday() == 6:
        return "周末摘要"  # 美东周日晚 = 香港周一早上
    names = {
        "overnight": "隔夜摘要",
        "preopen": "盘前开场",
        "premarket": "盘前主简报",
        "macro": "宏观数据补充",
        "postopen": "开盘后更新",
        "update": "增量检查",
        "health": "持仓体检",
        "options": "期权风险",
    }
    return names.get(job, job)
