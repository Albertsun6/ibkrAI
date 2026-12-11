"""把 IB 回报里的时间字符串收成 UTC。

Gateway 的时区常常是 Asia/Hong_Kong。旧逻辑只截前 17 位再当成 UTC，
香港时间会被当成 UTC，和美东差大约 8 到 12 小时，成交日对不上。
"""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

_FORMATS = (
    "%Y%m%d %H:%M:%S",
    "%Y%m%d  %H:%M:%S",
    "%Y%m%d-%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)

# IB 有时写 US/Eastern，而不是 America/New_York。
_ZONE_ALIASES = {
    "UTC": "UTC",
    "GMT": "UTC",
    "ETC/UTC": "UTC",
    "US/EASTERN": "America/New_York",
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "EST5EDT": "America/New_York",
    "US/CENTRAL": "America/Chicago",
    "US/PACIFIC": "America/Los_Angeles",
    "HONGKONG": "Asia/Hong_Kong",
    "ASIA/HONG_KONG": "Asia/Hong_Kong",
    "ASIA/SHANGHAI": "Asia/Shanghai",
}


def _zone(name: str) -> ZoneInfo | None:
    key = (name or "").strip()
    if not key:
        return None
    mapped = _ZONE_ALIASES.get(key.upper(), key)
    try:
        return ZoneInfo(mapped)
    except Exception:
        return None


def parse_ib_time(raw: str) -> datetime | None:
    """解析 IB 时间，结果一律是带时区的 UTC。

    认这些样子：
    - ``20261005 08:44:15 Asia/Hong_Kong``
    - ``20261002 10:00:00 US/Eastern``
    - ``20261002-14:00:00``（横线格式，IB 当作 UTC）
    - ``20261002 14:00:00``（没有时区，按 UTC，兼容旧串）
    - ``2026-10-02T14:00:00Z``
    """
    text = (raw or "").strip()
    if not text:
        return None
    if text.endswith("Z") and " " not in text:
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
    zone_name = ""
    body = text
    parts = text.split()
    if parts:
        tail = parts[-1]
        if "/" in tail or tail.upper() in _ZONE_ALIASES:
            zone_name = tail
            body = " ".join(parts[:-1]).strip()
    naive: datetime | None = None
    for fmt in _FORMATS:
        try:
            naive = datetime.strptime(body, fmt)
            break
        except ValueError:
            continue
    if naive is None:
        return None
    if zone_name:
        zone = _zone(zone_name)
        if zone is None:
            return None
        return naive.replace(tzinfo=zone).astimezone(timezone.utc)
    return naive.replace(tzinfo=timezone.utc)


def parse_unix_ts_sec(raw: Any) -> int:
    """将 IB Unix 秒或毫秒时间值解析为非负整数秒（非法返回 0）。"""
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(number) or number <= 0:
        return 0
    if number > 1e12:
        number /= 1000.0
    sec = int(number)
    if sec <= 0 or sec > int(time.time()) + 300:
        return 0
    return sec


def parse_quote_at_epoch(raw: Any) -> float:
    """将 float 秒或 ISO 时间字符串统一解析为 epoch 秒（无效返回 0.0）。"""
    if isinstance(raw, (int, float)):
        val = float(raw or 0.0)
        return val if math.isfinite(val) and val > 0 else 0.0
    text = str(raw or "").strip()
    if not text:
        return 0.0
    try:
        val = float(text)
        return val if math.isfinite(val) and val > 0 else 0.0
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return float(dt.timestamp())
    except ValueError:
        return 0.0
