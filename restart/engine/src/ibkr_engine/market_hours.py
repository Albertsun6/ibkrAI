"""交易时段。伦敦时间用时区库按 Europe/London 计算，不写死香港或美东偏移。"""

from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")

# LSE 连续交易。夏令时切换由 Europe/London 自己处理。
# 08:00 与 16:30 是本地钟点，不是换算后的香港时间。
LONDON_OPEN = time(8, 0)
LONDON_CLOSE = time(16, 30)


def as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def london_local(moment: datetime) -> datetime:
    return as_utc(moment).astimezone(LONDON)


def london_session_open(moment: datetime) -> bool:
    """周一到周五，伦敦当地 08:00 ≤ 现在 < 16:30。"""
    local = london_local(moment)
    if local.weekday() >= 5:
        return False
    current = local.timetz().replace(tzinfo=None)
    return LONDON_OPEN <= current < LONDON_CLOSE
