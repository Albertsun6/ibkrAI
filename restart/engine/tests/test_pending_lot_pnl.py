"""没对账的平仓：每行按自己的买卖价算盈亏，当天合计仍等于盈透原值。"""

from __future__ import annotations

import pytest

from ibkr_engine.trade_time_analytics import build_pnl_time_report
from ibkr_engine.trader_reports import build_subbook_report


def _x(eid, side, qty, price, hour, *, rpnl=0.0, comm=1.0, day="2026-09-02", settled=False):
    return {
        "exec_id": eid, "perm_id": int(eid.split(".")[0]), "symbol": "TEST", "side": side, "qty": qty, "price": price,
        "commission": comm, "realized_pnl": rpnl, "currency": "USD", "multiplier": 1.0, "sec_type": "STK",
        "exec_time": f"{day}T{hour}:00:00+00:00", "trade_date": day if settled else "", "exchange": "ARCA", "fx_rate_to_base": 1.0,
    }


def _rows(execs):
    r = build_subbook_report(
        raw_executions=execs, manual_pairings=None, assignments={}, trader_config={}, settlements=[],
        live_positions=[], start_str="2026-01-01", end_str="2026-12-31", trader_filter="all",
    )
    rows = sorted(r["round_trips"], key=lambda x: x["sort_ts"])
    return [round(x["net_pnl_usd"], 2) for x in rows], r["cards"]["all"]["trade_net_pnl_usd"]


# 买 100@10、100@12，平均成本 11.01（含佣金），两单都在 13 卖。盈透实时回报每单都是 +198。
OPEN = [_x("1.1", "BOT", 100, 10, 14), _x("2.1", "BOT", 100, 12, 15)]
CLOSE = [_x("3.1", "SLD", 100, 13, 16, rpnl=198.0), _x("4.1", "SLD", 100, 13, 17, rpnl=198.0)]


def test_long_rows_match_their_own_prices_and_total_is_kept():
    rows, total = _rows([*OPEN, *CLOSE])
    assert rows == [298.0, 98.0]
    assert total == pytest.approx(396.0)


def test_short_rows_match_their_own_prices():
    execs = [
        _x("1.1", "SLD", 100, 12, 14), _x("2.1", "SLD", 100, 10, 15),
        _x("3.1", "BOT", 100, 9, 16, rpnl=198.0), _x("4.1", "BOT", 100, 9, 17, rpnl=198.0),
    ]
    assert _rows(execs) == ([298.0, 98.0], pytest.approx(396.0))


def test_partly_closed_keeps_broker_number():
    rows, total = _rows([*OPEN, CLOSE[0]])
    assert rows == [198.0] and total == pytest.approx(198.0)


def test_settled_fills_keep_broker_number():
    execs = [dict(x, trade_date="2026-09-02") for x in (*OPEN, *CLOSE)]
    assert _rows(execs)[0] == [198.0, 198.0]


def test_cent_rounding_stays_in_total():
    close = [dict(CLOSE[0], realized_pnl=198.1), dict(CLOSE[1], realized_pnl=198.1)]
    rows, total = _rows([*OPEN, *close])
    assert rows == [298.1, 98.1] and total == pytest.approx(396.2)


def test_time_page_uses_the_same_split():
    r = build_pnl_time_report(
        raw_executions=[*OPEN, *CLOSE], manual_pairings=None, assignments={}, default_trader="me",
        people=[{"id": "me", "name": "我"}], start_str="2026-09-01", end_str="2026-09-30",
    )
    by_hour = {x["hour_et"]: round(x["net_pnl_usd"], 2) for x in r["time_analytics"]["by_hour"] if x["closed_count"]}
    assert by_hour == {10: 298.0, 11: 98.0} and r["summary"]["net_pnl_usd"] == pytest.approx(396.0)
