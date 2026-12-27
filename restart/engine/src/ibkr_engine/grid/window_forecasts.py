"""两小时窗口的高低点预测：窗口开始前可改，开始那一刻锁定。

只记录，不打分，不下单。窗口含盘前和期货，不能拿常规时段日线打分；
以后用 restart/backtest 的分钟线回放。窗口、换月规则与那边的 data.py 一致。
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import transaction
from ibkr_engine.grid.forecasts import ForecastError, _price, closed_bars
from ibkr_engine.us_session import is_us_equity_session

LENGTH = timedelta(hours=2)
# 时段文字给人看；北京 15:30 全年都是 UTC 7:30。
WINDOWS = {
    "SPCX": {"at": time(8, 30, tzinfo=ET), "label": "美东 8:30–10:30", "tick": "0.01"},
    "MNQ": {"at": time(7, 30, tzinfo=UTC), "label": "北京 15:30–17:30", "tick": "0.25"},
}


def _trades(symbol: str, day: date) -> bool:
    if symbol != "MNQ" or day.weekday() >= 5:
        return is_us_equity_session(day)
    # 美股休市时期货多半照常开，只有圣诞、元旦前后确定没有行情。
    return is_us_equity_session(day) or (day.month, day.day) not in {(12, 24), (12, 25), (12, 26), (1, 1), (1, 2)}


def next_window(symbol: str, now: datetime) -> tuple[date, datetime]:
    """还没开始的最近一个窗口：(日期, 开始时刻 UTC)。"""
    at = WINDOWS[symbol]["at"]
    day = now.astimezone(at.tzinfo).date()
    while True:
        start = datetime.combine(day, at).astimezone(UTC)
        if start > now and _trades(symbol, day):
            return day, start
        day += timedelta(days=1)


def mnq_contract(day: date) -> str:
    """当天该看哪张季度合约，到期前 8 天换到下一张。"""
    year, month = day.year, (day.month + 2) // 3 * 3
    while True:
        first = date(year, month, 1)
        expiry = first + timedelta(days=(4 - first.weekday()) % 7 + 14)  # 第三个周五
        while not is_us_equity_session(expiry):
            expiry -= timedelta(days=1)
        if day < expiry - timedelta(days=8):
            return f"{year}{month:02d}"
        year, month = (year + 1, 3) if month == 12 else (year, month + 3)


def save(conn: Any, data_dir: Path | str, now: datetime, item: dict[str, Any], actor: str = "") -> None:
    """记录一条。start 是页面上显示的窗口开始秒数，和服务器算出的不一致就拒绝（多半是刚开始）。"""
    symbol = str(item.get("symbol") or "").upper()
    if symbol not in WINDOWS:
        raise ForecastError(f"不支持的标的：{symbol or '空'}")
    day, start = next_window(symbol, now)
    if item.get("start") != int(start.timestamp()):
        raise ForecastError(f"{symbol} 这个窗口已经开始，不能再填或修改。请刷新页面，填下一个窗口")
    low, high = _price(item.get("low"), "最低价"), _price(item.get("high"), "最高价")
    if low >= high:
        raise ForecastError("最低价要小于最高价")
    if high > low * 1.5:
        raise ForecastError("最高价和最低价差得太远，请检查是否填错")
    bars = closed_bars(data_dir, symbol) if symbol != "MNQ" else []
    if bars and not (bars[-1].close * 0.5 < low and high < bars[-1].close * 1.5):
        raise ForecastError(f"离最近收盘价 {bars[-1].close:.2f} 太远，请检查是否填错")
    contract = mnq_contract(day) if symbol == "MNQ" else ""
    with transaction(conn):
        conn.execute(
            "INSERT INTO grid_window_forecasts (day, symbol, contract, start_ts, end_ts, low, high, created_at, actor)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                day.isoformat(), symbol, contract, int(start.timestamp()), int((start + LENGTH).timestamp()),
                low, high, now.astimezone(UTC).isoformat(timespec="seconds"), actor,
            ),
        )  # fmt: skip


def latest(conn: Any) -> list[dict[str, Any]]:
    """每个窗口最后一次填的值，新的在前。开始后写不进来，所以最后一次就是定稿。"""
    cur = conn.execute(
        "SELECT day, symbol, contract, start_ts, end_ts, low, high, created_at FROM grid_window_forecasts"
        " WHERE id IN (SELECT MAX(id) FROM grid_window_forecasts GROUP BY symbol, start_ts)"
        " ORDER BY start_ts DESC, symbol"
    )
    keys = ("day", "symbol", "contract", "start_ts", "end_ts", "low", "high", "created_at")
    return [dict(zip(keys, tuple(r), strict=True)) for r in cur.fetchall()]


def page_data(conn: Any, now: datetime) -> dict[str, Any]:
    rows = latest(conn)
    for r in rows:
        r["saved_ts"] = int(datetime.fromisoformat(r["created_at"]).timestamp())
        ts = now.timestamp()
        r["state"] = "还能改" if ts < r["start_ts"] else "进行中" if ts < r["end_ts"] else "已结束"
    filled = {(r["symbol"], r["start_ts"]): r for r in rows}
    form = []
    for symbol, spec in WINDOWS.items():
        day, start = next_window(symbol, now)
        ts = int(start.timestamp())
        form.append({
            "symbol": symbol, "day": day, "start_ts": ts, "label": spec["label"], "tick": spec["tick"],
            "contract": mnq_contract(day) if symbol == "MNQ" else "", "zone": filled.get((symbol, ts)),
        })  # fmt: skip
    return {"form": form, "rows": rows}
