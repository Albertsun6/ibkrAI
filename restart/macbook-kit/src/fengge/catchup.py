"""睡眠补跑：错过的定时简报在「有效期」内补发并注明原定时间，过期只记一条漏发。

launchd 的 StartCalendarInterval 在电脑睡着时不会跑，醒来后会把错过的几次合并成一次补跑
（launchd.plist(5)：“Unlike cron which skips job invocations when the computer is asleep, launchd
will start the job the next time the computer wakes up. If multiple intervals transpire before the
computer is woken, those events will be coalesced into one event upon wake from sleep.”）。
起步包原来只在排定时间后 8 分钟内才跑，补跑会被判为 not_due 丢掉；这里改成按有效期判断。

有效期（从原定时间算起，按计划书各简报的用途定；香港时间以夏令时为例）：
- 隔夜摘要 07:30：510 分钟，到 16:00 盘前开场为止（之后内容被盘前开场覆盖）
- 盘前开场 16:00：240 分钟，到 20:00 主盘前简报为止
- 主盘前简报 20:00：90 分钟，到 21:30 美股开盘为止（开盘后再发盘前判断没有意义）
- 宏观数据补充 20:40：50 分钟，到 21:30 开盘为止
- 开盘后更新 22:00：90 分钟，到 23:30 为止（之后由增量检查接手）
美东时间对齐，冬令时自动顺延 1 小时。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from fengge.db import session
from fengge.timeutil import combine_et, job_et_time, job_runs_on_day, to_et, to_hkt

VALIDITY_MINUTES: dict[str, int] = {
    "overnight": 510,
    "preopen": 240,
    "premarket": 90,
    "macro": 50,
    "postopen": 90,
}
SCHEDULED_JOBS = tuple(VALIDITY_MINUTES)


@dataclass(frozen=True)
class Decision:
    kind: str  # on_time | late | missed | done | none
    job: str
    fire_at: datetime | None = None

    @property
    def fire_key(self) -> str:
        return self.fire_at.isoformat() if self.fire_at else ""

    def late_note(self) -> str:
        if self.kind != "late" or self.fire_at is None:
            return ""
        return f"补发，原定 {to_hkt(self.fire_at).strftime('%H:%M')} 香港时间"


def _eligible(job: str, fire: datetime, cfg) -> bool:
    return job_runs_on_day(
        job,
        fire.date(),
        calendar=cfg.calendar,
        macro_dates=cfg.macro_dates,
        saturday_overnight=cfg.saturday_overnight,
    )


def recent_fires(job: str, now: datetime, cfg, days: int = 2) -> list[datetime]:
    """最近 days+1 天里、已经到点的排班时间（美东），新的在前。"""
    now_et = to_et(now)
    t = job_et_time(job, cfg.jobs)
    out = []
    for back in range(0, days + 1):
        day = now_et.date() - timedelta(days=back)
        fire = combine_et(day, t)
        if fire <= now_et and _eligible(job, fire, cfg):
            out.append(fire)
    return out


def recorded(sqlite_path, job: str, fire: datetime) -> str | None:
    with session(sqlite_path) as conn:
        row = conn.execute(
            "SELECT status FROM schedule_runs WHERE job = ? AND fire_at = ?", (job, fire.isoformat())
        ).fetchone()
    return row["status"] if row else None


def decide(job: str, now: datetime, cfg) -> Decision:
    if job not in VALIDITY_MINUTES:
        raise KeyError(job)
    fires = recent_fires(job, now, cfg, days=1)
    if not fires:
        return Decision("none", job)
    fire = fires[0]
    if recorded(cfg.sqlite_path, job, fire):
        return Decision("done", job, fire)
    minutes = (to_et(now) - fire).total_seconds() / 60
    if minutes < cfg.due_window_minutes:
        return Decision("on_time", job, fire)
    if minutes < VALIDITY_MINUTES[job]:
        return Decision("late", job, fire)
    return Decision("missed", job, fire)


def claim(sqlite_path, job: str, fire: datetime, status: str = "running", detail: str = "") -> bool:
    """用 UNIQUE(job, fire_at) 当锁：同一次排班只会被一个进程认领。"""
    now = datetime.now(tz=fire.tzinfo).isoformat()
    try:
        with session(sqlite_path) as conn:
            conn.execute(
                "INSERT INTO schedule_runs (job, fire_at, status, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (job, fire.isoformat(), status, detail, now),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def finish(sqlite_path, job: str, fire: datetime, status: str, detail: str = "") -> None:
    with session(sqlite_path) as conn:
        conn.execute(
            "UPDATE schedule_runs SET status = ?, detail = ? WHERE job = ? AND fire_at = ?",
            (status, detail, job, fire.isoformat()),
        )


def record_missed(sqlite_path, job: str, fire: datetime) -> bool:
    return claim(sqlite_path, job, fire, status="missed", detail="过了有效期才醒来，未补发")


def sweep_missed(now: datetime, cfg) -> list[tuple[str, datetime]]:
    """把最近两天里已过有效期、又没有任何记录的排班记成漏发（每次排班只记一条）。"""
    out = []
    for job in SCHEDULED_JOBS:
        for fire in recent_fires(job, now, cfg, days=2):
            if (to_et(now) - fire).total_seconds() / 60 < VALIDITY_MINUTES[job]:
                continue
            if recorded(cfg.sqlite_path, job, fire) is None and record_missed(cfg.sqlite_path, job, fire):
                out.append((job, fire))
    return out


def late_candidates(now: datetime, cfg) -> list[Decision]:
    return [d for d in (decide(job, now, cfg) for job in SCHEDULED_JOBS) if d.kind == "late"]
