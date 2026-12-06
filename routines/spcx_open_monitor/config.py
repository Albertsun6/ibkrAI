"""读取阈值配置。配置里没有密钥。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).with_name("config.yaml")


def _hhmm(value: object, label: str) -> time:
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ValueError(f"{label} 必须是 HH:MM，收到 {value!r}")
    hour = int(value[:2])
    minute = int(value[3:])
    if hour > 23 or minute > 59:
        raise ValueError(f"{label} 超出时钟范围：{value}")
    return time(hour, minute)


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} 必须是正整数，收到 {value!r}")
    return value


def _positive_float(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) <= 0:
        raise ValueError(f"{label} 必须是正数，收到 {value!r}")
    return float(value)


@dataclass(frozen=True)
class Config:
    symbol: str
    timezone: str
    premarket_start: time
    monitor_start: time
    monitor_end: time
    rth_open: time
    orb_windows: tuple[int, ...]
    volume_breakout_lookback: int
    volume_breakout_multiple: float
    move_window_minutes: int
    move_pct: float
    volume_spike_lookback: int
    volume_spike_multiple: float
    orb_break: bool
    vwap_retest: bool
    range_atr_ratio: float
    atr_period: int
    stale_bar_minutes: int
    stale_fail_minutes: int
    holidays: frozenset[str]

    def minutes_of(self, clock: time) -> int:
        return clock.hour * 60 + clock.minute


def load_config(path: Path | None = None) -> Config:
    source = path or DEFAULT_PATH
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("配置必须是映射")
    session = raw.get("session") or {}
    orb = raw.get("orb") or {}
    volume_breakout = raw.get("volume_breakout") or {}
    alerts = raw.get("alerts") or {}
    atr = raw.get("atr") or {}
    symbol = str(raw.get("symbol") or "").strip().upper()
    if not symbol:
        raise ValueError("symbol 不能为空")
    windows = tuple(_positive_int(item, "orb.windows_minutes") for item in (orb.get("windows_minutes") or []))
    if not windows:
        raise ValueError("orb.windows_minutes 不能为空")
    premarket = _hhmm(session.get("premarket_start"), "premarket_start")
    monitor_start = _hhmm(session.get("monitor_start"), "monitor_start")
    monitor_end = _hhmm(session.get("monitor_end"), "monitor_end")
    rth_open = _hhmm(session.get("rth_open"), "rth_open")
    if not (premarket <= monitor_start <= rth_open <= monitor_end):
        raise ValueError("时间顺序必须是盘前起点 ≤ 监控起点 ≤ 正式开盘 ≤ 监控终点")
    stale = _positive_int(raw.get("stale_bar_minutes"), "stale_bar_minutes")
    stale_fail = _positive_int(raw.get("stale_fail_minutes"), "stale_fail_minutes")
    if stale_fail < stale:
        raise ValueError("stale_fail_minutes 不能小于 stale_bar_minutes")
    holidays = raw.get("holidays") or []
    if not isinstance(holidays, list):
        raise ValueError("holidays 必须是列表")
    return Config(
        symbol=symbol,
        timezone=str(session.get("timezone") or "America/New_York"),
        premarket_start=premarket,
        monitor_start=monitor_start,
        monitor_end=monitor_end,
        rth_open=rth_open,
        orb_windows=windows,
        volume_breakout_lookback=_positive_int(volume_breakout.get("lookback_bars"), "volume_breakout.lookback_bars"),
        volume_breakout_multiple=_positive_float(volume_breakout.get("multiple"), "volume_breakout.multiple"),
        move_window_minutes=_positive_int(alerts.get("move_window_minutes"), "move_window_minutes"),
        move_pct=_positive_float(alerts.get("move_pct"), "move_pct"),
        volume_spike_lookback=_positive_int(alerts.get("volume_spike_lookback_bars"), "volume_spike_lookback_bars"),
        volume_spike_multiple=_positive_float(alerts.get("volume_spike_multiple"), "volume_spike_multiple"),
        orb_break=bool(alerts.get("orb_break", True)),
        vwap_retest=bool(alerts.get("vwap_retest", True)),
        range_atr_ratio=_positive_float(alerts.get("range_atr_ratio"), "range_atr_ratio"),
        atr_period=_positive_int(atr.get("period"), "atr.period"),
        stale_bar_minutes=stale,
        stale_fail_minutes=stale_fail,
        holidays=frozenset(str(item) for item in holidays),
    )
