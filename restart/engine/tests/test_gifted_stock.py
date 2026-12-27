"""赠股不进交易盈亏：自己买卖照算，DRIP 并入赠股，卖出赠股记其他收入。"""

from __future__ import annotations

import pytest

from ibkr_engine.bookkeeping import build_bookkeeping_summary
from ibkr_engine.gifted_stock import clean_gifted_stocks
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trader_reports import build_subbook_report


def _x(eid, side, qty, price, day, *, exchange="ARCA", symbol="GIFT", rpnl=0.0, comm=0.0):
    return {
        "exec_id": eid, "perm_id": hash(eid) % 10**8 + 1, "symbol": symbol, "side": side, "qty": qty, "price": price,
        "commission": comm, "realized_pnl": rpnl, "currency": "USD", "multiplier": 1.0, "sec_type": "STK",
        "exec_time": f"{day}T15:00:00+00:00", "trade_date": day, "exchange": exchange, "fx_rate_to_base": 1.0,
    }


OWN = [
    _x("drip1.01", "BOT", 0.01, 100, "2026-09-01", exchange="IBDRIPUS"),
    _x("buy.01", "BOT", 70, 100, "2026-09-02", comm=1.0),
    _x("sell.01", "SLD", 70, 102, "2026-09-03", comm=1.0, rpnl=138.0),
]
CFG = {"gifted_stocks": {"GIFT": 5.0}}


def _report(execs, pos=None, cfg=CFG, **kw):
    live = [] if pos is None else [
        {"symbol": "GIFT", "sec_type": "STK", "currency": "USD", "qty": pos, "avg_cost": 90.0, "market_price": 110.0, "unrealized_pnl": pos * 20.0}
    ]
    return build_subbook_report(
        raw_executions=execs, manual_pairings=None, assignments={}, trader_config=cfg, settlements=[],
        live_positions=live, start_str="2026-01-01", end_str="2026-12-31", trader_filter="all", **kw,
    )


def test_gift_position_and_drip_hidden_but_own_trades_kept():
    r = _report(OWN, pos=5.01)
    assert r["open_lots"] == [] and r["open_summary"]["unrealized_pnl_usd"] == 0
    assert [(t["qty"], round(t["net_pnl_usd"], 2)) for t in r["round_trips"]] == [(70, 138.0)]
    assert {e for f in r["fills"] for e in f["exec_ids"]} == {"buy.01", "sell.01"}
    assert r["gift_sales"] == []


def test_without_config_nothing_changes():
    r = _report(OWN, pos=5.01, cfg={})
    assert sum(x["qty"] for x in r["open_lots"]) == pytest.approx(5.01)
    assert len(r["fills"]) == 3 and r["gift_sales"] == []


def test_selling_gift_is_income_not_trade_pnl():
    r = _report([*OWN, _x("g.01", "SLD", 5.01, 110, "2026-12-01", comm=1.0, rpnl=99.0)])
    assert len(r["round_trips"]) == 1 and r["cards"]["all"]["trade_net_pnl_usd"] == pytest.approx(138.0)
    assert r["gift_sales"][0]["amount_usd"] == pytest.approx(5.01 * 110 - 1)


def test_mixed_sale_splits_own_first_then_gift():
    execs = [_x("b.01", "BOT", 10, 100, "2026-09-02"), _x("s.01", "SLD", 15, 110, "2026-09-03", comm=3.0, rpnl=999.0)]
    r = _report(execs)
    assert [t["qty"] for t in r["round_trips"]] == [10]
    assert r["cards"]["all"]["trade_net_pnl_usd"] == pytest.approx(10 * 10 - 2)
    assert r["gift_sales"][0]["qty"] == 5 and r["gift_sales"][0]["amount_usd"] == pytest.approx(550 - 1)


def test_short_after_gift_is_gone_is_still_a_trade():
    execs = [_x("s1.01", "SLD", 5, 110, "2026-09-03"), _x("s2.01", "SLD", 8, 110, "2026-09-04", rpnl=0), _x("b2.01", "BOT", 8, 100, "2026-09-05", rpnl=80)]
    r = _report(execs)
    assert [s["qty"] for s in r["gift_sales"]] == [5]
    assert [(t["direction_zh"][0], t["qty"], round(t["net_pnl_usd"], 2)) for t in r["round_trips"]] == [("空", 8, 80.0)]


def test_own_open_shares_valued_at_own_cost():
    r = _report([_x("b.01", "BOT", 10, 100, "2026-09-02")], pos=15)
    assert [(x["qty"], round(x["unrealized_pnl_usd"], 2)) for x in r["open_lots"]] == [(10, 100.0)]


def test_bookkeeping_other_income_and_config_roundtrip(tmp_path):
    store = EngineStore.open(tmp_path / "e.db")
    assert store.save_trader_config({"gifted_stocks": {"gift": "5"}})["gifted_stocks"] == {"GIFT": 5.0}
    store.save_trader_config({"default_view_trader": "all"})
    assert store.get_trader_config()["gifted_stocks"] == {"GIFT": 5.0}
    s = build_bookkeeping_summary(
        store=store, raw_executions=[*OWN, _x("g.01", "SLD", 5.01, 110, "2026-12-01", comm=1.0)], manual_pairings=None,
        live_positions=[], start_str="2026-01-01", end_str="2026-12-31",
    )
    rows = {x["key"]: x["amount_usd"] for sec in s["general_ledger"]["sections"] for x in sec["rows"]}
    assert (rows["stocks_realized"], rows["other_income"], rows["dividends"]) == (138.0, 550.1, 0.0)
    assert rows["realized_net_profit"] == pytest.approx(688.1)
    gift = [j for j in s["journal"] if j["kind"] == "income"]
    assert len(gift) == 1 and gift[0]["readonly"] and not gift[0]["can_delete"]


@pytest.mark.parametrize("bad", [0, -1, "x", float("nan"), None])
def test_bad_quantity_rejected(bad):
    with pytest.raises(ValueError):
        clean_gifted_stocks({"GIFT": bad})
