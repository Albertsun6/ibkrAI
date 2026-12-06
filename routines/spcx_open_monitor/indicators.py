"""开盘区间、VWAP、放量、回踩、ATR。只做算术，不访问网络。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from routines.spcx_open_monitor.bars import Bar, between, on_date, plus_minutes, session_open, sort_unique
from routines.spcx_open_monitor.config import Config


@dataclass(frozen=True)
class OrbFact:
    minutes: int
    high: float | None
    low: float | None
    complete: bool
    break_up: Bar | None
    break_down: Bar | None
    volume_breaks: tuple[Bar, ...]


@dataclass(frozen=True)
class Facts:
    previous_close: float | None
    latest: Bar | None
    premarket: tuple[Bar, ...]
    today: tuple[Bar, ...]
    rth: tuple[Bar, ...]
    orbs: tuple[OrbFact, ...]
    vwap: float | None
    vwap_series: tuple[float | None, ...]
    vwap_retests: tuple[Bar, ...]
    atr: float | None


def change_pct(price: float | None, previous: float | None) -> float | None:
    if price is None or previous is None or previous == 0:
        return None
    return (price - previous) / previous * 100.0


def previous_close(daily: list[Bar], tz: ZoneInfo, session_date) -> float | None:
    """昨收用日 K 里会话日之前最后一根的收盘。

    Yahoo 分钟图的 previousClose 在盘前会停在更早的交易日（2026-10-06 盘前
    分钟图给过 158.96，而 10-05 日 K 收盘是 171.09）。日 K 时间戳是美东 09:30。
    """
    prior = [bar for bar in daily if bar.at(tz).date() < session_date]
    if not prior:
        return None
    return prior[-1].close


def completed_daily(daily: list[Bar], tz: ZoneInfo, session_date) -> list[Bar]:
    return [bar for bar in daily if bar.at(tz).date() < session_date]


def wilder_atr(daily: list[Bar], period: int) -> float | None:
    """Wilder ATR。第一段是前 period 个真实波幅的平均，之后按 (前值×(n-1)+今日)/n。

    第一根没有昨收，真实波幅就是最高减最低。调用方要先去掉当天还没走完的日 K。
    """
    if period <= 0 or len(daily) < period:
        return None
    true_ranges: list[float] = []
    prev_close: float | None = None
    for bar in daily:
        span = bar.high - bar.low
        if prev_close is None:
            true_ranges.append(span)
        else:
            true_ranges.append(max(span, abs(bar.high - prev_close), abs(bar.low - prev_close)))
        prev_close = bar.close
    atr = sum(true_ranges[:period]) / period
    for span in true_ranges[period:]:
        atr = (atr * (period - 1) + span) / period
    return atr


def _window_high_low(bars: list[Bar]) -> tuple[float | None, float | None]:
    if not bars:
        return None, None
    return max(bar.high for bar in bars), min(bar.low for bar in bars)


def opening_range(rth: list[Bar], open_at: datetime, minutes: int, now: datetime, tz: ZoneInfo) -> tuple[float | None, float | None, bool, list[Bar]]:
    end = plus_minutes(open_at, minutes)
    window = between(rth, tz, open_at, end)
    high, low = _window_high_low(window)
    complete = bool(window) and now >= end
    return high, low, complete, window


def vwap_series(bars: list[Bar]) -> list[float | None]:
    """成交量加权均价。典型价 = (高 + 低 + 收) / 3。成交量为 0 的 K 线不推进均价。"""
    cum_pv = 0.0
    cum_v = 0.0
    out: list[float | None] = []
    for bar in bars:
        if bar.volume > 0:
            typical = (bar.high + bar.low + bar.close) / 3.0
            cum_pv += typical * bar.volume
            cum_v += bar.volume
        out.append(cum_pv / cum_v if cum_v > 0 else None)
    return out


def vwap_retest_bars(bars: list[Bar], series: list[float | None]) -> list[Bar]:
    """先有收盘在 VWAP 之上，之后触及或跌破，并在当根或后面某根收回 VWAP 之上。

    参照价是前一根已经算完的 VWAP。当根收回看的是含当根成交量之后的 VWAP。
    """
    armed = False
    pending = False
    found: list[Bar] = []
    for index, bar in enumerate(bars):
        current = series[index]
        previous = series[index - 1] if index else None
        ref = previous if previous is not None else current
        if ref is None or current is None:
            continue
        touched = bar.low <= ref
        reclaimed = bar.close > current
        if armed and touched and reclaimed:
            found.append(bar)
            pending = False
            armed = True
        elif (armed or pending) and touched and not reclaimed:
            pending = True
            armed = False
        elif pending and reclaimed:
            found.append(bar)
            pending = False
            armed = True
        elif bar.close > current:
            armed = True
            pending = False
        elif not pending:
            armed = False
    return found


def _prior(bars: list[Bar], bar: Bar, lookback: int) -> list[Bar]:
    earlier = [item for item in bars if item.ts < bar.ts]
    if len(earlier) < lookback:
        return []
    return earlier[-lookback:]


def volume_multiple(bar: Bar, prior: list[Bar]) -> float | None:
    if not prior:
        return None
    avg = sum(item.volume for item in prior) / len(prior)
    if avg <= 0 or bar.volume < 0:
        return None
    return bar.volume / avg


def breaks_after(level_high: float, level_low: float, later: list[Bar]) -> tuple[Bar | None, Bar | None]:
    up = next((bar for bar in later if bar.close > level_high), None)
    down = next((bar for bar in later if bar.close < level_low), None)
    return up, down


def volume_breaks_above(level_high: float, later: list[Bar], today: list[Bar], lookback: int, multiple: float) -> list[Bar]:
    hits: list[Bar] = []
    for bar in later:
        if bar.close <= level_high:
            continue
        ratio = volume_multiple(bar, _prior(today, bar, lookback))
        if ratio is not None and ratio >= multiple:
            hits.append(bar)
    return hits


def build_facts(cfg: Config, now: datetime, minute_bars: list[Bar], daily_bars: list[Bar]) -> Facts:
    minute_bars = sort_unique(minute_bars)
    daily_bars = sort_unique(daily_bars)
    tz = ZoneInfo(cfg.timezone)
    now_local = now.astimezone(tz)
    day = now_local.date()
    open_at = session_open(day, tz, cfg.rth_open)
    pre_start = session_open(day, tz, cfg.premarket_start)
    today = [
        bar
        for bar in on_date(minute_bars, tz, day)
        if pre_start <= bar.at(tz) <= now_local
    ]
    premarket = between(today, tz, pre_start, open_at)
    rth = [bar for bar in today if bar.at(tz) >= open_at]
    orbs: list[OrbFact] = []
    for minutes in cfg.orb_windows:
        high, low, complete, _window = opening_range(rth, open_at, minutes, now_local, tz)
        end = plus_minutes(open_at, minutes)
        later = [bar for bar in rth if end <= bar.at(tz) <= now_local]
        up = down = None
        vol_hits: list[Bar] = []
        if complete and high is not None and low is not None:
            up, down = breaks_after(high, low, later)
            vol_hits = volume_breaks_above(
                high,
                later,
                today,
                cfg.volume_breakout_lookback,
                cfg.volume_breakout_multiple,
            )
        orbs.append(
            OrbFact(
                minutes=minutes,
                high=high,
                low=low,
                complete=complete,
                break_up=up,
                break_down=down,
                volume_breaks=tuple(vol_hits),
            )
        )
    series = vwap_series(rth)
    retests = vwap_retest_bars(rth, series)
    return Facts(
        previous_close=previous_close(daily_bars, tz, day),
        latest=today[-1] if today else None,
        premarket=tuple(premarket),
        today=tuple(today),
        rth=tuple(rth),
        orbs=tuple(orbs),
        vwap=next((value for value in reversed(series) if value is not None), None),
        vwap_series=tuple(series),
        vwap_retests=tuple(retests),
        atr=wilder_atr(completed_daily(daily_bars, tz, day), cfg.atr_period),
    )
