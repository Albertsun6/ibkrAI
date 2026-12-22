"""网格历史数据下载：分段、断点续传、守卫。不连 Gateway。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from ibkr_engine.clock import UTC
from ibkr_engine.grid.bars_store import Bar, BarStore, expected_bars, session_close, sessions_between
from ibkr_engine.grid.download import (
    HistoryClient,
    HistoryError,
    download,
    last_closed_session,
    missing_days,
    quality,
)

START, END = date(2026, 11, 2), date(2026, 12, 21)


def day_bars(day: date, price: float = 100.0) -> list[Bar]:
    n = expected_bars(day)
    t0 = int(session_close(day).timestamp()) - n * 60
    return [Bar(t0 + i * 60, price, price + 1, price - 1, price, 10.0, price, 1) for i in range(n)]


class Gateway:
    """按请求区间返回合成数据；可指定第几次请求失败。"""

    def __init__(self, fail_on: dict[int, HistoryError] | None = None) -> None:
        self.calls: list[tuple[date, int]] = []
        self.fail_on = fail_on or {}

    def fetch(self, symbol: str, end: datetime, n: int) -> list[Bar]:
        self.calls.append((end.date(), n))
        if err := self.fail_on.get(len(self.calls)):
            raise err
        days = sessions_between(end.date() - timedelta(days=60), end.date())[-n:]
        return [b for d in days for b in day_bars(d)]


def run(store, gw, **kw):
    return download(store, gw.fetch, "TSLA", START, END, sleep=lambda s: None, log=lambda s: None, **kw)


def test_full_range_then_rerun_requests_nothing():
    store, gw = BarStore(":memory:"), Gateway()
    run(store, gw, chunk=10)
    q = quality(store, "TSLA", START, END)
    assert (q["missing"], q["short"], q["extra"], q["bad_ohlc"]) == ([], [], [], 0)
    # 感恩节次日是半日市，只有 210 根
    assert store.day_counts("TSLA")[date(2026, 11, 27)] == 210
    n = len(gw.calls)
    run(store, gw, chunk=10)
    assert len(gw.calls) == n


def test_resume_after_crash_keeps_finished_chunks():
    store = BarStore(":memory:")
    with pytest.raises(HistoryError):
        run(store, Gateway({2: HistoryError(504, "断线")}), chunk=10)
    left = missing_days(store, "TSLA", START, END)
    assert left and left[-1] < sessions_between(START, END)[-10]
    gw = Gateway()
    run(store, gw, chunk=10)
    assert missing_days(store, "TSLA", START, END) == []
    assert gw.calls[0][0] == left[-1]


def test_pacing_error_is_retried_but_not_forever():
    store = BarStore(":memory:")
    run(store, Gateway({1: HistoryError(162, "pacing violation")}), chunk=50)
    assert missing_days(store, "TSLA", START, END) == []
    always = Gateway({i: HistoryError(162, "pacing violation") for i in range(1, 99)})
    with pytest.raises(HistoryError):
        run(BarStore(":memory:"), always, max_retries=3)
    assert len(always.calls) == 4


def test_partial_first_day_is_refetched():
    store = BarStore(":memory:")

    class Cut(Gateway):
        def fetch(self, symbol, end, n):
            bars = super().fetch(symbol, end, n)
            return bars[100:] if len(self.calls) == 1 and n > 1 else bars

    run(store, Cut(), chunk=10)
    assert quality(store, "TSLA", START, END)["short"] == []


def test_quality_flags_unadjusted_split():
    store = BarStore(":memory:")
    d1, d2 = date(2026, 12, 17), date(2026, 12, 18)
    store.save("X", day_bars(d1, 100.0) + day_bars(d2, 10.0), [d1, d2])
    assert quality(store, "X", d1, d2)["gaps"] == [(d2, -0.9)]


def test_today_is_not_fetched_before_close():
    assert last_closed_session(datetime(2026, 12, 21, 18, 0, tzinfo=UTC)) == date(2026, 12, 18)
    assert last_closed_session(datetime(2026, 12, 21, 21, 31, tzinfo=UTC)) == date(2026, 12, 21)


@pytest.mark.parametrize("client_id", [0, 71, 72])
def test_client_id_never_collides_with_engine(client_id):
    with pytest.raises(ValueError):
        HistoryClient("127.0.0.1", 1, client_id)


def test_empty_reply_is_an_error_not_a_finished_day():
    store = BarStore(":memory:")
    with pytest.raises(HistoryError):
        download(store, lambda *a: [], "TSLA", START, END, sleep=lambda s: None, log=lambda s: None)
    assert store.day_counts("TSLA") == {}


def test_history_client_is_allowlisted():
    pytest.importorskip("ibapi")
    from ibkr_engine.ib.allowlist import AllowlistedClient, assert_allowed
    from ibkr_engine.ib.safe_client import OrderSubmitForbidden

    assert isinstance(HistoryClient("127.0.0.1", 1, 74).client, AllowlistedClient)
    with pytest.raises(OrderSubmitForbidden):
        assert_allowed("placeOrder")
