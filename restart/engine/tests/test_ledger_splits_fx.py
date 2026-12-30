"""拆股后成本、借券费修订、外币换算。数字全是虚构的。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ibkr_engine.bookkeeping import build_bookkeeping_summary
from ibkr_engine.db import init_db
from ibkr_engine.flex import FlexBorrowFee, parse_flex_statement
from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.pnl_reports import _normalize_all_fills
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trade_time_analytics import _prepare_enriched_fills
from ibkr_engine.trader_reports import _allocate_flex_dividends, build_subbook_report
from ibkr_engine.web.pages.lists import group_by_underlying, totals_row

STATIC = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"


@pytest.fixture
def store(tmp_path: Path) -> EngineStore:
    return EngineStore(init_db(tmp_path / "e.db"))


def fill(store, eid, side, qty, price, when, pnl=0.0, **k):
    at = datetime.fromisoformat(when).replace(tzinfo=timezone.utc)
    k.setdefault("currency", "USD")
    k.setdefault("trade_date", when[:10])
    store.observe_execution(
        ObservedExecution(eid, abs(hash(eid)) % 100000 + 1, k.pop("symbol", "XYZ"), side, qty, price, at, commission=0.0, realized_pnl=pnl, sec_type="STK", **k)
    )


def report(store, positions=()):
    return build_subbook_report(
        raw_executions=[dict(r) for r in store.list_observed_executions()],
        manual_pairings=store.list_manual_pairings(),
        assignments=store.list_ledger_owner_assignments(),
        trader_config=store.get_trader_config(),
        live_positions=list(positions),
        start_str="2026-10-01",
        end_str="2026-12-30",
    )


def split_xml(kind="FS", text="XYZ(US0000000000) SPLIT 10 FOR 1 (XYZ, XYZ INC, US0000000000)", symbol="XYZ"):
    return (
        '<FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000"><CorporateActions>'
        f'<CorporateAction type="{kind}" symbol="{symbol}" description="{text}" dateTime="2026-10-20;202500" reportDate="2026-10-21" quantity="90" />'
        "</CorporateActions></FlexStatement></FlexStatements></FlexQueryResponse>"
    )


def apply_split(store, **k):
    store.merge_flex_splits(parse_flex_statement(split_xml(**k)).splits)


def test_sale_after_split_uses_split_cost(store):
    fill(store, "b1", "BOT", 10, 1000, "2026-10-05T15:00")
    fill(store, "s1", "SLD", 100, 110, "2026-11-05T15:00", 1000.0)
    apply_split(store)
    rows = report(store)["round_trips"]
    assert [(r["direction"], r["qty"], r["open_avg_price"], r["close_avg_price"], r["net_pnl_usd"]) for r in rows] == [("long", 100, 100, 110, 1000)]
    raw = {r["exec_id"]: (r["qty"], r["price"]) for r in store.list_observed_executions()}
    assert raw["b1"] == (10, 1000)  # 原始成交不改


def test_partial_sale_after_split_leaves_right_lot(store):
    fill(store, "b1", "BOT", 10, 1000, "2026-10-05T15:00")
    fill(store, "s1", "SLD", 40, 110, "2026-11-05T15:00", 400.0)
    apply_split(store)
    lots = report(store, [Position("XYZ", 7, 60, 100, 110, 6600, 600, multiplier=1)])["open_lots"]
    assert [(x["qty"], x["cost_price"], x["pending_reason"]) for x in lots] == [(60, 100, "")]


def test_closed_before_split_and_later_fills_untouched(store):
    fill(store, "old_b", "BOT", 5, 900, "2026-10-01T15:00")
    fill(store, "old_s", "SLD", 5, 950, "2026-10-02T15:00", 250.0)
    fill(store, "new_b", "BOT", 5, 100, "2026-11-02T15:00")
    apply_split(store)
    assert {r["exec_id"]: r["split_factor"] for r in store.list_observed_executions()} == {"old_b": 1, "old_s": 1, "new_b": 1}


def test_flip_then_split_only_grows_the_new_side(store):
    """买 100、卖 150 反手，再 1 拆 2：平掉的 100 股照旧，空的 50 股变 100 股、成本减半。"""
    fill(store, "b1", "BOT", 100, 10, "2026-10-05T15:00")
    fill(store, "s1", "SLD", 150, 12, "2026-10-06T15:00", 200.0)
    apply_split(store, text="XYZ(US0000000000) SPLIT 2 FOR 1 (XYZ, XYZ INC, US0000000000)")
    got = {f["exec_id"]: f["qty"] for f in _normalize_all_fills(store.list_observed_executions())}
    assert got == pytest.approx({"b1": 100, "s1": 200})
    rep = report(store, [Position("XYZ", 7, -100, 6, 5, -500, 100, multiplier=1)])
    assert [(r["qty"], r["open_avg_price"], round(r["close_avg_price"], 6), round(r["net_pnl_usd"], 6)) for r in rep["round_trips"]] == [(100, 10, 12, 200)]
    assert [(round(x["qty"], 6), round(x["cost_price"], 6), x["pending_reason"]) for x in rep["open_lots"]] == [(100, 6, "")]


def test_foreign_amounts_stay_in_their_currency(store):
    """外币平仓盈亏的原币数，和分给几个人的外币分红，都是原币、加起来等于总数。"""
    fill(store, "h1", "BOT", 100, 10, "2026-11-02T03:00", symbol="9999", currency="HKD", fx_rate_to_base=0.125)
    fill(store, "h2", "SLD", 100, 12, "2026-11-03T03:00", 200.0, symbol="9999", currency="HKD", fx_rate_to_base=0.125)
    book = build_bookkeeping_summary(store=store, manual_pairings=[], raw_executions=[dict(r) for r in store.list_observed_executions()], start_str="2026-10-01", end_str="2026-12-30")
    assert [(j["raw_amount"], j["amount_usd"]) for j in book["journal"] if j["kind"] == "realized"] == [(200, 25)]
    held = {"9999": [{"trader_id": t, "open_date": "2026-10-01", "close_date": "9999-12-31", "qty": q} for t, q in (("a", 75), ("b", 25))]}
    div = {"div_key": "d", "symbol": "9999", "ex_date": "2026-11-05", "pay_date": "2026-11-20", "amount_usd": 10.0, "raw_amount": 80.0, "currency": "HKD"}
    assert [(d["trader_id"], d["amount_usd"], d["raw_amount"]) for d in _allocate_flex_dividends([div], held, {}, {}, None, "a")] == [("a", 7.5, 60), ("b", 2.5, 20)]


def test_reverse_split_and_resync_and_late_fill(store):
    fill(store, "b1", "BOT", 100, 5, "2026-10-05T15:00")
    kind = {"kind": "RS", "text": "XYZ(US0000000000) SPLIT 1 FOR 10 (XYZ.OLD, XYZ INC, US0000000000)", "symbol": "XYZ.OLD"}
    apply_split(store, **kind)
    fill(store, "b0", "BOT", 50, 4, "2026-10-04T15:00")  # 后补进来的旧成交
    apply_split(store, **kind)
    store.merge_flex_splits(())
    got = {f["exec_id"]: (f["qty"], f["price"]) for f in _normalize_all_fills(store.list_observed_executions())}
    assert got == {"b1": (10, 50), "b0": (5, 40)}


def test_other_corporate_actions_ignored():
    assert parse_flex_statement(split_xml(kind="TC")).splits == ()
    assert parse_flex_statement(split_xml(text="XYZ NAME CHANGE")).splits == ()


def fee(amount, qty=100, day="2026-11-03"):
    return FlexBorrowFee(f"{day}:XYZ:{qty:g}:{amount:.4f}", day, "XYZ", quantity=qty, fee_usd=amount)


def test_revised_borrow_fee_replaces_old_and_keeps_owner(store):
    store.merge_flex_borrow_fees([fee(-1.0), fee(-2.0, day="2026-11-04")])
    store.conn.execute(
        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) VALUES ('bf', ?, 'p1', '')", (fee(-1.0).fee_key,)
    )
    store.merge_flex_borrow_fees([fee(-1.5)])
    assert [(f["value_date"], f["fee_usd"]) for f in store.list_flex_borrow_fees()] == [("2026-11-03", -1.5), ("2026-11-04", -2.0)]
    rows = store.conn.execute("SELECT target_id, owner_id FROM ledger_owner_assignments WHERE target_kind = 'bf'").fetchall()
    assert [tuple(r) for r in rows] == [(fee(-1.5).fee_key, "p1")]


def test_two_borrow_rows_same_day_both_kept(store):
    both = [fee(-1.0), fee(-3.0, qty=300)]
    store.merge_flex_borrow_fees(both)
    store.merge_flex_borrow_fees(both)
    assert sorted(f["fee_usd"] for f in store.list_flex_borrow_fees()) == [-3.0, -1.0]


def test_unreconciled_foreign_fill_uses_latest_real_rate(store):
    fill(store, "h1", "BOT", 100, 10, "2026-11-02T03:00", symbol="9999", currency="HKD", fx_rate_to_base=0.1279)
    fill(store, "e1", "BOT", 100, 10, "2026-11-02T03:00", symbol="EEE", currency="EUR", fx_rate_to_base=1.17)
    fill(store, "h2", "SLD", 100, 11, "2026-11-03T03:00", 100.0, symbol="9999", currency="HKD")
    fill(store, "e2", "SLD", 100, 11, "2026-11-03T09:00", 100.0, symbol="EEE", currency="EUR")
    rows, _ = _prepare_enriched_fills([dict(r) for r in store.list_observed_executions()], {}, "me", {}, {})
    assert {r["exec_id"]: round(r["broker_rpnl_usd"], 4) for r in rows if r["side"] == "SLD"} == {"h2": 12.79, "e2": 117.0}
    assert report(store)["cards"]["all"]["trade_net_pnl_usd"] == pytest.approx(129.79)


ROWS = [
    {"symbol": "AAA", "qty": 1, "cost_amount": 100.0, "market_value": 110.0, "unrealized_pnl": 10.0, "daily_pnl": 1.0},
    {"symbol": "9999", "qty": 100, "currency": "HKD", "fx_to_usd": 0.125, "cost_amount": 800.0, "market_value": 880.0, "unrealized_pnl": 80.0, "daily_pnl": 16.0},
]
WANT = {"market_value": 220.0, "cost_amount": 200.0, "unrealized_pnl": 20.0, "daily_pnl": 3.0}
NO_RATE = [ROWS[0], dict(ROWS[1], fx_to_usd=None)]


def test_position_totals_in_usd_python():
    total = totals_row(ROWS)
    assert {k: total[k] for k in WANT} == WANT and total["unrealized_pnl_pct"] == pytest.approx(0.1)
    assert all(totals_row(NO_RATE)[k] is None for k in WANT)
    assert [g["market_value"] for g in group_by_underlying(ROWS)] == [110.0, 110.0]


def test_position_totals_in_usd_browser(tmp_path):
    node = shutil.which("node")
    assert node
    script = tmp_path / "t.js"
    script.write_text(
        "globalThis.window=globalThis;globalThis.document=undefined;"
        f"const L=require({json.dumps(str(STATIC / 'list-table.js'))});const T=(L&&L.totalsOf)?L:(globalThis.IbkrListTable||globalThis.ListTable);"
        f"console.log(JSON.stringify([T.totalsOf({json.dumps(ROWS)}),T.totalsOf({json.dumps(NO_RATE)})]));",
        encoding="utf-8",
    )
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    good, bad = json.loads(proc.stdout)
    assert {k: good[k] for k in WANT} == WANT
    assert all(bad[k] is None for k in WANT)


@pytest.mark.parametrize("value", [2600.0, 2600.0 * 0.125])
def test_foreign_position_value_kept_in_native_currency(value):
    from ibkr_engine.engine_snapshot_views import use_native_currency

    view = {"currency": "HKD", "market_price": 26.0, "qty": 100, "multiplier": 1, "pnl_single_value": value, "daily_pnl": value / 26, "market_value": value}
    use_native_currency(view, {"HKD": 0.125})
    assert (view["market_value"], view["daily_pnl"], view["fx_to_usd"]) == (2600.0, 100.0, 0.125)


def test_split_shows_without_restart(store):
    fill(store, "b", "BOT", 10, 100, "2026-10-05T15:00")
    before = store.cached_observed_executions()
    apply_split(store)
    after = store.cached_observed_executions()
    assert (before[0]["split_factor"], after[0]["split_factor"]) == (1.0, 10.0)


def test_report_cache_not_shared_between_ledgers(tmp_path):
    uids = [EngineStore(init_db(tmp_path / f"{i}.db")).store_uid for i in range(5)]
    assert len(set(uids)) == 5
