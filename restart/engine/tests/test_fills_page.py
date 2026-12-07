"""成交页：从本地库读、按美股交易日筛选、佣金补上。日间/夜间是全站开关。"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.fills import proceeds, trading_day
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.models import ObservedExecution
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
HKT = ZoneInfo("Asia/Hong_Kong")
ET = ZoneInfo("America/New_York")


def test_migrate_pre_perm_table_keeps_old_rows(tmp_path, clock):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE observed_executions ("
        "exec_id TEXT PRIMARY KEY, ib_order_id INTEGER, draft_id TEXT, "
        "symbol TEXT, side TEXT, qty REAL, price REAL, at TEXT)"
    )
    raw.execute(
        "INSERT INTO observed_executions VALUES (?, ?, NULL, ?, ?, ?, ?, ?)",
        ("old-1", None, "AAPL", "BOT", 2, 10.5, "2026-10-05T00:44:00+00:00"),
    )
    raw.commit()
    raw.close()

    store = EngineStore.open(path, clock=clock)
    cols = {row[1] for row in store.conn.execute("PRAGMA table_info(observed_executions)")}
    for name in ("perm_id", "client_id", "commission", "realized_pnl", "exec_time", "client_known", "account_masked"):
        assert name in cols
    row = store.conn.execute("SELECT * FROM observed_executions WHERE exec_id = 'old-1'").fetchone()
    assert row["symbol"] == "AAPL"
    assert row["perm_id"] == 0
    assert row["client_id"] == 0
    assert row["client_known"] == 0
    assert row["exec_time"] == ""
    assert row["commission"] is None
    assert int(store.conn.execute("SELECT COUNT(*) AS n FROM observed_executions").fetchone()["n"]) == 1


def test_legacy_friday_fills_show_from_db_while_disconnected(engine):
    """生产库那种旧行：写入时刻是周一 08:44 香港，perm_id/client_id 为 0。美股交易日是周五。"""
    at = "2026-10-05T00:44:00+00:00"
    for i in range(14):
        engine.store.conn.execute(
            "INSERT INTO observed_executions("
            "exec_id, ib_order_id, draft_id, symbol, side, qty, price, at, perm_id, client_id"
            ") VALUES (?, 0, NULL, ?, ?, ?, ?, ?, 0, 0)",
            (f"legacy-{i}", "NOK" if i % 2 else "AAPL", "SLD" if i % 2 else "BOT", 1 + i, 10 + i, at),
        )
    engine.store.conn.commit()
    assert engine.broker.is_connected() is False

    snap = engine.snapshot()
    # 2026-10-05T00:44Z = 美东周日 20:44 ET，按 23×5 交易日归属规则顺延至周一 2026-10-05（ADR-0010）
    assert snap["fills_default_day"] == "2026-10-05"
    assert len(snap["fills"]) == 14
    assert {row["us_session"] for row in snap["fills"]} == {"2026-10-05"}
    assert all(row["time_hkt"] == "2026-10-05 08:44:00" for row in snap["fills"])
    assert all(row["source_zh"] == "" for row in snap["fills"])
    assert all(row["perm_id_zh"] == "" for row in snap["fills"])
    assert snap["executions_today"] == []

    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/").text
    fills = page[page.index('id="page-fills"') : page.index('id="page-risk"')]
    orders = page[page.index('id="page-orders"') : page.index('id="page-fills"')]
    assert 'id="executions-table"' not in orders
    assert 'href="#fills"' in page
    assert ">成交</a>" in page
    assert ">订单</a>" in page
    assert "挂单成交" not in page
    assert 'id="fills-from"' in fills and 'value="2026-10-05"' in fills
    assert 'id="fills-to"' in fills
    assert fills.count("data-exec=") == 14
    assert "买入" in fills and "卖出" in fills
    assert "时间（香港）" in fills and "美股交易日" in fills
    assert "成交价" in fills and "已实现盈亏" in fills and "permId" in fills
    assert "2026-10-05 08:44:00" in fills
    assert "2026-10-05" in fills


def test_live_fill_written_once_and_commission_attaches(engine, fake):
    when = datetime(2026, 10, 2, 15, 0, tzinfo=ET)
    fake.inject_execution(
        ObservedExecution(
            "live-1",
            0,
            "AAPL",
            "BOT",
            10,
            190,
            time=when,
            perm_id=555,
            client_id=0,
            exchange="NASDAQ",
            account="DU00000000",
            client_known=True,
        )
    )
    engine.start()
    engine.tick()
    engine.tick()
    count = engine.store.conn.execute(
        "SELECT COUNT(*) AS n FROM observed_executions WHERE exec_id = 'live-1'"
    ).fetchone()["n"]
    assert count == 1
    saved = engine.store.conn.execute(
        "SELECT perm_id, client_id, client_known, exchange, account_masked, exec_time FROM observed_executions WHERE exec_id = 'live-1'"
    ).fetchone()
    assert saved["perm_id"] == 555
    assert saved["client_id"] == 0
    assert saved["client_known"] == 1
    assert saved["exchange"] == "NASDAQ"
    assert saved["account_masked"] == "DU***00"
    assert "00000000" not in saved["account_masked"]
    assert saved["exec_time"]

    row = next(item for item in engine.snapshot()["fills"] if item["exec_id"] == "live-1")
    assert row["source_zh"] == "手动单"
    assert row["us_session"] == "2026-10-02"
    assert row["time_hkt"] == "2026-10-03 03:00:00"
    assert row["proceeds"] == pytest.approx(-1900)
    assert "DU00000000" not in row["account"]

    fake.inject_execution(
        replace(
            fake.executions()[0],
            commission=1.23,
            realized_pnl=4.5,
        )
    )
    engine.tick()
    again = engine.store.conn.execute(
        "SELECT commission, realized_pnl, COUNT(*) AS n FROM observed_executions WHERE exec_id = 'live-1'"
    ).fetchone()
    assert again["n"] == 1
    assert again["commission"] == pytest.approx(1.23)
    assert again["realized_pnl"] == pytest.approx(4.5)
    shown = next(item for item in engine.snapshot()["fills"] if item["exec_id"] == "live-1")
    assert shown["commission"] == pytest.approx(1.23)
    assert shown["realized_pnl"] == pytest.approx(4.5)


def test_engine_client_is_labeled_and_repeat_does_not_double_fill(engine, fake, store):
    assert engine.cfg.ib_client_id == 71
    when = datetime(2026, 10, 2, 14, 0, tzinfo=timezone.utc)
    first = ObservedExecution(
        "eng-1", 42, "AAPL", "SLD", 1, 100, time=when, perm_id=9, client_id=71, client_known=True
    )
    store.observe_execution(first)
    store.observe_execution(replace(first, commission=0.35, realized_pnl=None))
    rows = store.conn.execute("SELECT * FROM observed_executions WHERE exec_id = 'eng-1'").fetchall()
    assert len(rows) == 1
    assert rows[0]["commission"] == pytest.approx(0.35)
    snap = engine.snapshot()
    row = next(item for item in snap["fills"] if item["exec_id"] == "eng-1")
    assert row["source_zh"] == "引擎单"
    assert row["proceeds"] == pytest.approx(100)


def test_date_range_defaults_to_latest_session_with_fills(engine):
    friday = datetime(2026, 10, 2, 15, 0, tzinfo=ET)
    older = datetime(2026, 9, 30, 15, 0, tzinfo=ET)
    engine.store.observe_execution(ObservedExecution("old", 1, "MSFT", "BOT", 1, 400, time=older, client_id=71))
    engine.store.observe_execution(ObservedExecution("new", 2, "AAPL", "BOT", 2, 190, time=friday, client_id=71))
    snap = engine.snapshot()
    assert snap["fills_default_day"] == "2026-10-02"
    assert {row["exec_id"] for row in snap["fills"]} == {"old", "new"}
    assert trading_day(older).isoformat() == "2026-09-30"
    assert proceeds("BOT", 2, 190, 1) == pytest.approx(-380)
    assert proceeds("SLD", 2, 190, 100) == pytest.approx(38000)

    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    fills = html[html.index('id="page-fills"') : html.index('id="page-risk"')]
    assert 'data-exec="new"' in fills
    assert 'data-exec="old"' not in fills.split('id="fills-data"', 1)[0]
    blob = fills.split('id="fills-data">', 1)[1].split("</script>", 1)[0]
    assert "old" in blob and "new" in blob


def test_commission_report_attaches_without_placing_orders(cfg):
    class Contract:
        symbol = "AAPL"
        conId = 265598
        multiplier = "100"
        currency = "USD"
        secType = "OPT"

    class Execution:
        execId = "c-1"
        orderId = 7
        side = "SLD"
        shares = 1
        price = 2.5
        time = "20261002 15:00:00 US/Eastern"
        permId = 88
        clientId = 71
        exchange = "CBOE"
        acctNumber = "DU00000000"
        orderRef = "draft-1"

    class Report:
        execId = "c-1"
        commission = 1.7976931348623157e308
        commissionAndFees = 0.65
        currency = "USD"
        realizedPNL = 12.5

    broker = IbapiBroker(cfg, session=object())
    broker._on_commission(Report())
    broker._on_exec(Contract(), Execution())
    rec = broker.executions()[0]
    assert rec.commission == pytest.approx(0.65)
    assert rec.realized_pnl == pytest.approx(12.5)
    assert rec.account == "DU***00"
    assert rec.multiplier == 100
    assert rec.client_id == 71
    assert "00000000" not in rec.account
    broker._on_commission(Report())
    assert len(broker.executions()) == 1


def test_fills_page_no_longer_has_its_own_theme_and_keeps_table_font():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    js = (WEB / "static" / "list-table.js").read_text(encoding="utf-8")
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    fills = html[html.index('id="page-fills"') : html.index('id="page-risk"')]
    assert "fills-theme" not in fills
    assert "白天" not in fills and "晚上" not in fills
    assert "applyFillsTheme" not in js
    assert "data-fills-theme" not in js
    assert "data-fills-theme" not in css
    assert ".page-fills[data-theme" not in css
    assert ".page-fills .list-table { font-size: 14px;" in css
    compact = css.split("/* ---- 紧凑列表", 1)[1]
    assert "page-fills" not in compact or "font-size" not in compact.split("page-fills", 1)[-1][:80]
