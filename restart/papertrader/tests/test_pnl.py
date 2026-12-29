"""盈亏：一张单分几次成交的合成一笔，总数不变。"""

import pytest

from papertrader.pnl import summary
from papertrader.runner import Fill

PLAN = {"stop_low": 90.0, "stop_high": 110.0}


def fill(ts, side, qty, price, kind="entry", oid=0, fee=0.5):
    return Fill(ts, f"e{ts}", side, qty, price, kind, False, fee, oid)


def test_partial_fills_of_one_order_are_one_trade():
    fills = [fill(1, 1, 2, 100.0, oid=7), fill(2, 1, 6, 101.0, oid=7), fill(9, -1, 5, 103.0, "take", oid=8), fill(99, -1, 3, 104.0, "take", oid=8)]
    s = summary(fills, 104.0, 1, PLAN)
    [t] = s["trades"]
    assert (t["qty"], t["open"], t["close"], t["open_ts"], t["close_ts"]) == (8, 100.75, 103.375, 1, 99)
    assert t["net"] == s["realized"] == pytest.approx(sum(-f.side * f.qty * f.price - f.fee for f in fills))
    assert set(t) == {"side", "qty", "open_ts", "open", "close_ts", "close", "why", "grid", "net"}


def test_two_orders_stay_apart_even_at_the_same_price():
    fills = [fill(1, 1, 2, 100.0, oid=7), fill(2, 1, 2, 100.0, oid=9)]
    assert [a["qty"] for a in summary(fills, 100.0, 1, PLAN)["lots"]] == [2, 2]
    assert [t["qty"] for t in summary([*fills, fill(3, -1, 4, 101.0, "close", oid=10)], 100.0, 1, PLAN)["trades"]] == [2, 2]


def test_old_records_without_order_numbers():
    """早先存下的成交没有单号，照旧按同价、同一分钟合。"""
    old = [fill(1, 1, 2, 100.0), fill(2, 1, 2, 100.0), fill(3, 1, 2, 100.5)]
    assert [a["qty"] for a in summary(old, 100.0, 1, PLAN)["lots"]] == [4, 2]
