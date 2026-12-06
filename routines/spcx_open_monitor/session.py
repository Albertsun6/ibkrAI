"""美东监控窗口。夏令时和冬令时都用 America/New_York，不把 UTC 小时写死在判断里。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.config import Config


def in_monitor_window(cfg: Config, now: datetime) -> bool:
    local = now.astimezone(ZoneInfo(cfg.timezone))
    if local.weekday() >= 5:
        return False
    if local.date().isoformat() in cfg.holidays:
        return False
    minutes = local.hour * 60 + local.minute
    return cfg.minutes_of(cfg.monitor_start) <= minutes <= cfg.minutes_of(cfg.monitor_end)
