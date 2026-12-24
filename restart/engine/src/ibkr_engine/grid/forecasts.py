"""峰哥每天的高低点预测：开盘前记录，开盘后锁定，收盘后打分。

只记录，不下单，也不生成草稿。用来判断网格值不值得往下做（见 restart/docs/grid-step1-result.md）。
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import transaction
from ibkr_engine.grid.backtest import Daily, past_range
from ibkr_engine.chart_math import SPEC_BY_ID
from ibkr_engine.grid.bars_store import expected_bars, session_close
from ibkr_engine.grid.download import SAMPLES
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.us_session import is_us_equity_session, next_us_equity_session

# 攒够 30 个交易日再下结论。
TARGET_DAYS = 30
FIRSTS = ("", "low", "high")
MINUTE_KEY = SPEC_BY_ID["5min"].key(1)
# 5 分钟线一次只取近一周，更早的日子补不回来。
ORDER_LOOKBACK_DAYS = 6


class ForecastError(ValueError):
    """填写有误，文字直接给人看。"""


def session_open(day: date) -> datetime:
    return datetime.combine(day, time(9, 30), ET).astimezone(UTC)


def target_day(now: datetime) -> date:
    """现在填的是哪个交易日：今天还没开盘就是今天，否则是下一个交易日。"""
    today = now.astimezone(ET).date()
    if is_us_equity_session(today) and now < session_open(today):
        return today
    return next_us_equity_session(today)


def _cached(data_dir: Path | str, symbol: str) -> dict[str, Any]:
    return json.loads(market_cache_file(cache_dir_for(data_dir), symbol).read_text(encoding="utf-8"))


def _daily_bars(data_dir: Path | str, symbol: str) -> tuple[list[Daily], datetime]:
    """合天已落盘的日线，以及这份日线的取数时间。"""
    try:
        raw = _cached(data_dir, symbol)
        bars = [
            Daily(date.fromisoformat(str(b["date"])[:10]), *(float(b[k]) for k in ("open", "high", "low", "close")))
            for b in raw["bars"]
        ]
        return bars, datetime.fromtimestamp(float(raw["bars_at"]), UTC)
    except (OSError, ValueError, KeyError, TypeError):
        return [], datetime.fromtimestamp(0, UTC)


def closed_bars(data_dir: Path | str, symbol: str) -> list[Daily]:
    """只留收盘之后才取到的日线，盘中取的那根还没走完，不能用。"""
    bars, fetched = _daily_bars(data_dir, symbol)
    return [b for b in bars if fetched >= session_close(b.day) + timedelta(minutes=15)]


def actual_first(data_dir: Path | str, symbol: str, day: date) -> str | None:
    """当天先到最低还是最高。5 分钟线没取全就是 None。"""
    try:
        extra = _cached(data_dir, symbol)["extras"][MINUTE_KEY]
        fetched = datetime.fromtimestamp(float(extra["bars_at"]), UTC)
        bars = [(float(b["low"]), float(b["high"])) for b in extra["bars"] if b["date"] == day.isoformat()]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if fetched < session_close(day) + timedelta(minutes=15) or len(bars) < expected_bars(day) // 5:
        return None
    low = min(range(len(bars)), key=lambda i: bars[i][0])
    high = max(range(len(bars)), key=lambda i: bars[i][1])
    return "same" if low == high else "low" if low < high else "high"


def settle_order(conn: Any, data_dir: Path | str, now: datetime) -> list[str]:
    """给猜过先后、已经收盘的日子记下实际先后，返回还缺 5 分钟线的股票。"""
    since = now.astimezone(ET).date() - timedelta(days=ORDER_LOOKBACK_DAYS)
    done = {(r[0], r[1]) for r in conn.execute("SELECT day, symbol FROM grid_day_order WHERE day >= ?", (since.isoformat(),)).fetchall()}
    missing, rows = set(), []
    for (day, symbol), zone in latest(conn).items():
        closed = now >= session_close(day) + timedelta(minutes=15)
        if not zone[2] or day < since or not closed or (day.isoformat(), symbol) in done:
            continue
        first = actual_first(data_dir, symbol, day)
        if first:
            rows.append((day.isoformat(), symbol, first))
        else:
            missing.add(symbol)
    if rows:
        with transaction(conn):
            conn.executemany("INSERT OR IGNORE INTO grid_day_order (day, symbol, first) VALUES (?,?,?)", rows)
    return sorted(missing)


def _price(value: Any, label: str) -> float:
    try:
        price = float(value)
    except (TypeError, ValueError):
        raise ForecastError(f"{label}不是数字") from None
    if not math.isfinite(price) or price <= 0:
        raise ForecastError(f"{label}必须大于 0")
    return round(price, 2)


def save(conn: Any, data_dir: Path | str, now: datetime, day: str, items: list[dict[str, Any]], actor: str = "") -> int:
    """记录一批预测。day 是页面上显示的交易日，与服务器算出的不一致就拒绝（多半是刚开盘）。"""
    target = target_day(now)
    if day != target.isoformat():
        raise ForecastError(f"{day} 已经开盘，不能再填或修改。请刷新页面，填 {target} 的预测")
    rows = []
    for item in items:
        symbol = str(item.get("symbol") or "").upper()
        if symbol not in SAMPLES:
            raise ForecastError(f"不支持的股票：{symbol or '空'}")
        low, high = _price(item.get("low"), f"{symbol} 最低价"), _price(item.get("high"), f"{symbol} 最高价")
        if low >= high:
            raise ForecastError(f"{symbol} 最低价要小于最高价")
        first = str(item.get("first") or "")
        if first not in FIRSTS:
            raise ForecastError(f"{symbol} 的先后顺序不认识")
        bars = closed_bars(data_dir, symbol)
        if bars and not (bars[-1].close * 0.5 < low and high < bars[-1].close * 1.5):
            raise ForecastError(f"{symbol} 离最近收盘价 {bars[-1].close:.2f} 太远，请检查是否填错")
        rows.append((target.isoformat(), symbol, low, high, now.astimezone(UTC).isoformat(timespec="seconds"), actor, first))
    if not rows:
        raise ForecastError("还没有填任何一只")
    with transaction(conn):
        conn.executemany(
            "INSERT INTO grid_forecasts (day, symbol, low, high, created_at, actor, first) VALUES (?,?,?,?,?,?,?)", rows
        )
    return len(rows)


def latest(conn: Any) -> dict[tuple[date, str], tuple[float, float, str]]:
    """每天每只股票最后一次填的值。开盘后写不进来，所以最后一次就是开盘前的定稿。"""
    cur = conn.execute("SELECT day, symbol, low, high, first FROM grid_forecasts ORDER BY id")
    return {(date.fromisoformat(r[0]), r[1]): (r[2], r[3], r[4]) for r in cur.fetchall()}


def _miss(zone: tuple[float, float], actual: Daily) -> tuple[float, float]:
    """(下沿, 上沿) 的带方向误差，占当天波幅的比例。正数表示报高了。"""
    span = actual.high - actual.low
    return (zone[0] - actual.low) / span, (zone[1] - actual.high) / span


def _size(miss: tuple[float, float]) -> float:
    return (abs(miss[0]) + abs(miss[1])) / 2


def scored(conn: Any, data_dir: Path | str) -> list[dict[str, Any]]:
    """每条预测的成绩，新的在前。日线还没到的 actual 为 None。"""
    bars = {s: closed_bars(data_dir, s) for s in SAMPLES}
    reference = past_range()
    order = {(r[0], r[1]): r[2] for r in conn.execute("SELECT day, symbol, first FROM grid_day_order").fetchall()}
    out = []
    for (day, symbol), zone in sorted(latest(conn).items(), reverse=True):
        row: dict[str, Any] = {"day": day, "symbol": symbol, "low": zone[0], "high": zone[1], "actual": None}
        row["first"], row["actual_first"] = zone[2], order.get((day.isoformat(), symbol))
        history = bars[symbol]
        actual = next((b for b in history if b.day == day), None)
        if actual and actual.high > actual.low:
            row["actual"] = actual
            row["miss"] = _miss(zone[:2], actual)
            row["size"] = _size(row["miss"])
            naive = reference(day, [b for b in history if b.day < day])
            row["reference"] = _size(_miss(naive, actual)) if naive else None
        out.append(row)
    return out


def overall(rows: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in rows if r["actual"]]
    both = [r for r in done if r["reference"] is not None]
    guessed = [r for r in rows if r["first"] and r["actual_first"] in ("low", "high")]

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    return {
        "days": len({r["day"] for r in done}),
        "count": len(done),
        "waiting": len(rows) - len(done),
        "miss": mean([r["size"] for r in done]),
        "reference": mean([r["reference"] for r in both]),
        "low_bias": mean([r["miss"][0] for r in done]),
        "order_count": len(guessed),
        "order_right": sum(r["first"] == r["actual_first"] for r in guessed),
        "high_bias": mean([r["miss"][1] for r in done]),
    }


def page_data(conn: Any, data_dir: Path | str, now: datetime) -> dict[str, Any]:
    day = target_day(now)
    filled = latest(conn)
    form = []
    for symbol in SAMPLES:
        bars = closed_bars(data_dir, symbol)
        form.append({"symbol": symbol, "last": bars[-1] if bars else None, "zone": filled.get((day, symbol))})
    rows = scored(conn, data_dir)
    return {
        "day": day,
        "opens_ts": int(session_open(day).timestamp()),
        "form": form,
        "rows": rows,
        "total": overall(rows),
        "target_days": TARGET_DAYS,
    }

