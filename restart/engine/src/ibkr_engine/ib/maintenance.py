"""IBKR 北美日切 / 周末维护窗。时区 America/New_York。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Iterable

from ibkr_engine.clock import ET


def _parse_hhmm(raw: str) -> time:
    hh, _, mm = (raw or "").strip().partition(":")
    return time(int(hh or 0), int(mm or 0))


def _in_span(now: datetime, start: time, end: time) -> bool:
    cur = now.astimezone(ET).time().replace(tzinfo=None)
    start_t = start.replace(tzinfo=None) if getattr(start, "tzinfo", None) else start
    end_t = end.replace(tzinfo=None) if getattr(end, "tzinfo", None) else end
    if start_t <= end_t:
        return start_t <= cur < end_t
    return cur >= start_t or cur < end_t


@dataclass(frozen=True)
class MaintenanceWindow:
    kind: str
    start: time
    end: time
    weekday: int | None = None  # 0=Mon … 6=Sun

    def matches(self, now_et: datetime) -> bool:
        local = now_et.astimezone(ET)
        if self.kind == "daily":
            return _in_span(local, self.start, self.end)
        if self.weekday is not None and local.weekday() != self.weekday:
            return False
        return _in_span(local, self.start, self.end)


def default_windows(gateway_restart: str = "") -> list[MaintenanceWindow]:
    out = [
        MaintenanceWindow("daily", _parse_hhmm("00:15"), _parse_hhmm("01:45")),
        MaintenanceWindow("saturday", _parse_hhmm("00:00"), _parse_hhmm("02:00"), weekday=5),
        MaintenanceWindow("weekly_2fa", _parse_hhmm("00:45"), _parse_hhmm("02:30"), weekday=6),
    ]
    raw = (gateway_restart or "").strip()
    if raw and "-" in raw:
        a, _, b = raw.partition("-")
        out.append(MaintenanceWindow("gateway_restart", _parse_hhmm(a), _parse_hhmm(b)))
    return out


def inspect_windows(now_et: datetime, windows: Iterable[MaintenanceWindow]) -> dict:
    active = [w for w in windows if w.matches(now_et)]
    needs_2fa = any(w.kind == "weekly_2fa" for w in active)
    return {
        "in_window": bool(active),
        "kinds": [w.kind for w in active],
        "needs_owner_2fa": needs_2fa,
        "reason": "、".join(w.kind for w in active),
    }
