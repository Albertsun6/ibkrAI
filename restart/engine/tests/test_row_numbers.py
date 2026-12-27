"""列表编号：发出去就固定。改归属、筛选、补账都不换号，删了不补号，旧记录从最早一条补起。"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import row_numbers
from ibkr_engine.bookkeeping import batch_update_entry_owners
from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.web.app import create_app

pytestmark = pytest.mark.usefixtures("two_person_ledger")
ALL = "start=2026-12-01&end=2026-12-31&trader=all"


def _ex(eid, oid, sym, side, qty, px, day, rpnl=0.0, perm=None):
    return ObservedExecution(
        eid, oid, sym, side, qty, px, datetime(2026, 12, day, 15, oid % 60, tzinfo=timezone.utc),
        commission=1.0, realized_pnl=rpnl, currency="USD", sec_type="STK", trade_date=f"2026-12-{day:02d}",
        perm_id=oid if perm is None else perm,
    )


@pytest.fixture
def client(engine, fake) -> TestClient:
    for ex in (
        _ex("x-a1", 901, "NVDA", "BOT", 100, 100.0, 1),
        _ex("x-a2", 902, "NVDA", "SLD", 60, 105.0, 2, 298.0),
        _ex("x-a3", 902, "NVDA", "SLD", 40, 105.0, 2, 198.0),
        _ex("x-b1", 903, "AAPL", "BOT", 50, 200.0, 3),
        _ex("x-b2", 904, "AAPL", "SLD", 50, 196.0, 3, -202.0),
        _ex("x-c1", 905, "MSFT", "BOT", 10, 300.0, 3),
    ):
        engine.store.observe_execution(ex)
    fake.set_positions([Position("MSFT", 11, qty=10.0, avg_cost=300.1, market_price=310.0, unrealized_pnl=99.0)])
    fake.connect()
    return TestClient(create_app(engine))


def _rep(client, extra=""):
    return client.get(f"/api/reports/subbook?{ALL}{extra}").json()


def _nos(rep, name, key="symbol"):
    return {r[key]: r["no"] for r in rep[name]}


def test_old_records_are_numbered_from_the_earliest(client) -> None:
    rep = _rep(client)
    assert _nos(rep, "round_trips") == {"NVDA": "CL1", "AAPL": "CL2"}
    assert {(f["symbol"], f["side"]): f["no"] for f in rep["fills"]} == {
        ("NVDA", "BOT"): "EX1", ("NVDA", "SLD"): "EX2", ("AAPL", "BOT"): "EX3", ("AAPL", "SLD"): "EX4", ("MSFT", "BOT"): "EX5",
    }
    assert _nos(rep, "open_lots") == {"MSFT": "PS1"}
    assert _nos(rep, "by_day", "trade_date") == {"2026-12-01": "DY1", "2026-12-02": "DY2", "2026-12-03": "DY3"}
    assert _nos(rep, "by_symbol") == {"NVDA": "SY1", "AAPL": "SY2", "MSFT": "SY3"}


def test_a_filtered_first_look_does_not_change_the_numbers(client) -> None:
    only = _rep(client, "&symbol=%3DAAPL")
    assert _nos(only, "round_trips") == {"AAPL": "CL2"} and _nos(only, "by_symbol") == {"AAPL": "SY2"}


def test_changing_the_owner_keeps_the_number(client, engine) -> None:
    before = _rep(client)
    was = {r["trader_id"] for r in before["round_trips"] if r["symbol"] == "NVDA"}
    owner = "me" if was == {"partner"} else "partner"
    batch_update_entry_owners(engine.store, targets=[{"kind": "exec", "id": e} for e in ("x-a1", "x-a2", "x-a3", "x-c1")], owner_id=owner)
    after = _rep(client)
    assert was != {owner} == {r["trader_id"] for r in after["round_trips"] if r["symbol"] == "NVDA"}
    for name in ("round_trips", "open_lots", "by_symbol"):
        assert _nos(before, name) == _nos(after, name)
    fills = [{tuple(f["exec_ids"]): f["no"] for f in rep["fills"]} for rep in (before, after)]
    assert fills[0] == fills[1]


def test_numbers_survive_a_restart_and_new_rows_go_on_from_the_end(client, engine) -> None:
    _rep(client)
    engine.store.observe_execution(_ex("x-d1", 906, "KO", "BOT", 5, 60.0, 1))  # 晚到的旧成交也排在后面
    engine.store.observe_execution(_ex("x-d2", 907, "KO", "SLD", 5, 61.0, 1, 3.0))
    engine.store._row_numbers = None  # 重启后只剩数据库里的
    assert _nos(_rep(client), "round_trips") == {"NVDA": "CL1", "AAPL": "CL2", "KO": "CL3"}


def test_split_row_keeps_one_number_and_removed_numbers_are_not_reused(engine) -> None:
    book = row_numbers.numbers(engine.store)
    book.assign("CL", [("t1|me", ["t1"]), ("t2|me", ["t2"])])
    book.assign("CL", [("t1|me", ["t1"]), ("t1|partner", ["t1"])])
    assert [book.label("CL", k) for k in ("t1|me", "t1|partner", "t2|me")] == ["CL1", "CL3", "CL2"]
    book.assign("CL", [("t9|me", ["t9"])])
    assert book.label("CL", "t9|me") == "CL4"
    # 反过来：整行改归属后只剩新归属，仍是原号
    book.assign("CL", [("t2|partner", ["t2"])])
    assert book.label("CL", "t2|partner") == "CL2"


def test_owner_change_preview_takes_no_number(client, engine) -> None:
    from ibkr_engine.owner_change import preview_owner_change

    _rep(client)
    count = lambda: engine.store.conn.execute("SELECT COUNT(*) FROM row_numbers").fetchone()[0]  # noqa: E731
    before = count()
    preview_owner_change(
        engine.store, targets=[{"kind": "exec", "id": e} for e in ("x-a1", "x-a2", "x-a3")], owner_id="me",
        raw_executions=list(engine.store.list_observed_executions()),
    )
    assert count() == before


def test_every_execution_of_an_order_shares_its_number(client, engine) -> None:
    fills = {f["exec_id"]: f["no"] for f in engine.snapshot()["fills"]}
    assert fills["x-a1"] == "EX1-1" and {fills["x-a2"], fills["x-a3"]} == {"EX2-1", "EX2-2"}
    assert {(f["symbol"], f["side"]): f["no"] for f in _rep(client)["fills"]}[("NVDA", "SLD")] == "EX2"


def test_the_same_position_has_one_number_on_both_pages(client, engine) -> None:
    assert [p["no"] for p in engine.snapshot()["positions"]] == ["PS1"] == list(_nos(_rep(client), "open_lots").values())


def test_order_keeps_its_number_when_ib_gives_the_permanent_id(engine) -> None:
    store = engine.store
    new = {"perm_id": 0, "client_id": 7, "ib_order_id": 12}
    row_numbers.number_orders(store, [new])
    known = {**new, "perm_id": 5001}
    row_numbers.number_orders(store, [known])
    other = {"perm_id": 5002, "client_id": 7, "ib_order_id": 12}  # 本地单号后来又用在另一张单上
    row_numbers.number_orders(store, [other])
    row_numbers.number_orders(store, [known])
    assert (new["no"], known["no"], other["no"]) == ("OD1", "OD1", "OD2")


def test_journal_uses_the_report_numbers_and_its_own(client) -> None:
    rows = client.get("/api/bookkeeping/summary?preset=all").json()["journal"]
    rep = _rep(client)
    realized = {r["no"] for r in rows if r["row_id"].startswith("rt:")}
    assert realized == {r["no"] for r in rep["round_trips"]}
    assert all(r["no"].startswith("JE") for r in rows if not r["row_id"].startswith(("rt:", "lot:")))


def test_csv_shows_the_same_number(client) -> None:
    for name, prefix in (("subbook", "CL"), ("fills", "EX"), ("symbols", "SY"), ("daily", "DY")):
        text = client.get(f"/api/reports/{name}.csv?{ALL}").text.lstrip("\ufeff")
        table = list(csv.reader(io.StringIO(text)))
        head = next(i for i, r in enumerate(table) if r and r[0] == "编号")
        assert table[head + 1][0].startswith(prefix), name


def test_ai_reads_the_same_numbers(client, engine) -> None:
    from ibkr_engine import ai_local_tools as tools

    page = {r["no"] for r in client.get(f"/api/reports/subbook?{ALL}").json()["fills"]}
    trades = tools.tool_trades_and_time_analytics(engine, {"mode": "trades", "start_date": "2026-12-01", "end_date": "2026-12-31"})
    assert {o["no"] for o in trades["orders"]} == page


def test_page_lists_ask_for_numbers(client, engine) -> None:
    from ibkr_engine.order_preview import panel_csrf_token

    head = {"X-CSRF-Token": panel_csrf_token(engine)}
    ask = lambda kind, keys, h=head: client.post("/api/row-numbers", json={"kind": kind, "keys": keys}, headers=h)  # noqa: E731
    assert ask("WL", ["AAPL", "NVDA"]).json()["numbers"] == {"AAPL": "WL1", "NVDA": "WL2"}
    assert ask("WL", ["TLT", "NVDA"]).json()["numbers"] == {"TLT": "WL3", "NVDA": "WL2"}
    assert ask("CL", ["x"]).status_code == 400
    assert ask("WL", ["MU"], {}).status_code == 403


def test_daily_reports_are_numbered_from_the_oldest(engine) -> None:
    engine.store.save_daily_report("2026-12-01", "a")
    engine.store.save_daily_report("2026-12-02", "b")
    assert [(r["no"], r["day_et"]) for r in engine.store.list_daily_reports()] == [("RP2", "2026-12-02"), ("RP1", "2026-12-01")]
