"""系统时钟与测试冻结时钟抽象（统一提供 UTC 与美东 ET 时间）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


class Clock(Protocol):
    def now_utc(self) -> datetime: ...
    def now_et(self) -> datetime: ...
    def today_et(self) -> date: ...


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(UTC)

    def now_et(self) -> datetime:
        return self.now_utc().astimezone(ET)

    def today_et(self) -> date:
        return self.now_et().date()


@dataclass
class FrozenClock:
    """测试用：把「现在」钉死，避免跨日抖动。"""

    instant: datetime

    def now_utc(self) -> datetime:
        if self.instant.tzinfo is None:
            return self.instant.replace(tzinfo=UTC)
        return self.instant.astimezone(UTC)

    def now_et(self) -> datetime:
        return self.now_utc().astimezone(ET)

    def today_et(self) -> date:
        return self.now_et().date()

    def advance(self, seconds: float) -> None:
        self.instant = self.now_utc() + timedelta(seconds=seconds)
