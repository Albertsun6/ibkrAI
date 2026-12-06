"""区间数字。Wilder ATR 与 SPCX 开盘监控同一算法，这里只吃日 K。"""

from __future__ import annotations

from routines.spcx_open_monitor.bars import Bar
from routines.spcx_open_monitor.indicators import wilder_atr

ATR_PERIOD = 14
WINDOW = 20


def range_stats(bars: list[Bar]) -> dict | None:
    """用最后一根日 K 的收盘当现价。K 线不足时 ATR 为空，收盘仍留下。"""
    ordered = sorted(bars, key=lambda bar: bar.ts)
    if not ordered:
        return None
    last = ordered[-1]
    window = ordered[-WINDOW:]
    high = max(bar.high for bar in window)
    low = min(bar.low for bar in window)
    span = high - low
    position = None if span <= 0 else (last.close - low) / span
    atr = wilder_atr(ordered, ATR_PERIOD)
    return {
        "close": last.close,
        "high": last.high,
        "low": last.low,
        "date": last.ts.date().isoformat(),
        "atr": atr,
        "upper": None if atr is None else last.close + atr,
        "lower": None if atr is None else last.close - atr,
        "high20": high,
        "low20": low,
        "position": position,
        "bars": len(ordered),
    }
