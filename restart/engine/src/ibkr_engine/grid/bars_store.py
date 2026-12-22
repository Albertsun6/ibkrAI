"""1 分钟 K 线的本地库。独立于 engine.db，删掉可以重新下载。

时间按 UTC 秒存，`day` 是美东交易日，方便按天取。
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple

from ibkr_engine.clock import ET, UTC
from ibkr_engine.us_session import is_early_close, is_us_equity_session

DEFAULT_DB = Path.home() / ".ibkr-grid" / "bars.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS grid_bars (
    symbol TEXT NOT NULL,
    ts_utc INTEGER NOT NULL,
    day TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    wap REAL NOT NULL,
    bar_count INTEGER NOT NULL,
    PRIMARY KEY (symbol, ts_utc)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_grid_bars_day ON grid_bars (symbol, day);
CREATE TABLE IF NOT EXISTS grid_days (
    symbol TEXT NOT NULL,
    day TEXT NOT NULL,
    bars INTEGER NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (symbol, day)
) WITHOUT ROWID;
"""


class Bar(NamedTuple):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    wap: float = 0.0
    count: int = 0


def et_day(ts: int) -> date:
    return datetime.fromtimestamp(ts, UTC).astimezone(ET).date()


def session_close(day: date) -> datetime:
    """常规时段收盘（UTC）。半日市是美东 13:00。"""
    hour = 13 if is_early_close(day) else 16
    return datetime.combine(day, time(hour), ET).astimezone(UTC)


def expected_bars(day: date) -> int:
    return 210 if is_early_close(day) else 390


def sessions_between(start: date, end: date) -> list[date]:
    """含两端的美股交易日，升序。"""
    span = (end - start).days
    days = (start + timedelta(days=i) for i in range(span + 1))
    return [d for d in days if is_us_equity_session(d)]


class BarStore:
    def __init__(self, path: Path | str = DEFAULT_DB) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        if str(path) != ":memory:":
            os.chmod(path, 0o600)
        self.conn.executescript(_SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def save(self, symbol: str, bars: Iterable[Bar], covered: Iterable[date]) -> int:
        """写入 K 线，并把 covered 里的交易日记成「已取过」。"""
        rows = [
            (symbol, b.ts, et_day(b.ts).isoformat(), b.open, b.high, b.low, b.close, b.volume, b.wap, b.count)
            for b in bars
        ]
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self.conn:
            self.conn.executemany("INSERT OR REPLACE INTO grid_bars VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            for day in covered:
                key = day.isoformat()
                (n,) = self.conn.execute(
                    "SELECT COUNT(*) FROM grid_bars WHERE symbol=? AND day=?", (symbol, key)
                ).fetchone()
                self.conn.execute("INSERT OR REPLACE INTO grid_days VALUES (?,?,?,?)", (symbol, key, n, now))
        return len(rows)

    def day_counts(self, symbol: str) -> dict[date, int]:
        cur = self.conn.execute("SELECT day, bars FROM grid_days WHERE symbol=? ORDER BY day", (symbol,))
        return {date.fromisoformat(d): n for d, n in cur}

    def load(self, symbol: str, start: date | None = None, end: date | None = None) -> dict[date, list[Bar]]:
        """按交易日分组，升序。"""
        cur = self.conn.execute(
            "SELECT day, ts_utc, open, high, low, close, volume, wap, bar_count FROM grid_bars"
            " WHERE symbol=? AND day>=? AND day<=? ORDER BY ts_utc",
            (symbol, (start or date.min).isoformat(), (end or date.max).isoformat()),
        )
        out: dict[date, list[Bar]] = {}
        for row in cur:
            out.setdefault(date.fromisoformat(row[0]), []).append(Bar(*row[1:]))
        return out
