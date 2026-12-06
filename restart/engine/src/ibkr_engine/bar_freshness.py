"""日 K 够不够拿来算列表涨幅。

5 日、10 日、近半年、年初至今都用已经落盘的日 K。
最新一根必须落在计价日当天，或计价日的上一个美股交易日。
更早的序列直接当没有：页面画「--」，不用旧收盘冒充最近几个交易日。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ibkr_engine.us_session import is_us_equity_session


def previous_equity_session(day: date) -> date:
    """day 之前的上一个美股交易日。day 本身不算。"""
    cursor = day - timedelta(days=1)
    for _ in range(14):
        if is_us_equity_session(cursor):
            return cursor
        cursor -= timedelta(days=1)
    return day - timedelta(days=1)


def latest_bar_date(bars: list[dict[str, Any]] | None) -> date | None:
    latest: date | None = None
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        text = str(row.get("date") or "")[:10]
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        if latest is None or day > latest:
            latest = day
    return latest


def bars_cover_returns(bars: list[dict[str, Any]] | None, as_of: date) -> bool:
    """最新一根够到 as_of，或够到 as_of 的上一个交易日。"""
    latest = latest_bar_date(bars)
    if latest is None:
        return False
    return latest >= previous_equity_session(as_of)
