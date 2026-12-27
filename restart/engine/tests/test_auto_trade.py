"""自动交易计划：开始即锁定、可改可撤、资金校验、老表迁移、不碰草稿。"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.ai_actions import validate_ui_route
from ibkr_engine.clock import UTC, FrozenClock
from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.auto_trade import (
    DEFAULT_TESTED,
    RESULTS,
    PlanError,
    cancel,
    default_start,
    latest,
    mnq_contract,
    page_data,
    listed_symbols,
)
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

START = datetime(2026, 12, 28, 13, 30, tzinfo=UTC)
BEFORE = START - timedelta(seconds=1)
SIM = {"strategy": "2", "capital": 40000, "dev": 0.5, "stop_low": 149.5, "stop_high": "155"}


def save(conn, data_dir, now, body, tested=DEFAULT_TESTED):
    return auto_trade.save(conn, data_dir, now, body, tested)


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "engine.db")


def item(symbol="SPCX", start=START, minutes=120, low=150, high=154.5, **more):
    ts = int(start.timestamp())
    return {"symbol": symbol, "start": ts, "end": ts + minutes * 60, "low": low, "high": high, **more}


def test_default_starts():
    # 冬令时美东 8:30 是 13:30 UTC，夏令时 12:30；MNQ 全年 7:30 UTC
    assert default_start("SPCX", BEFORE) == START
    assert default_start("SPCX", START) == START + timedelta(days=1)
    assert default_start("SPCX", datetime(2026, 7, 7, tzinfo=UTC)) == datetime(2026, 7, 7, 12, 30, tzinfo=UTC)
    assert default_start("MNQ", datetime(2026, 7, 7, tzinfo=UTC)) == datetime(2026, 7, 7, 7, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("day", "contract"),
    [
        (date(2026, 12, 9), "202612"),
        (date(2026, 12, 10), "202703"),
        (date(2026, 6, 9), "202606"),  # 第三个周五是六月节，到期提前到 18 日
        (date(2026, 6, 10), "202609"),
    ],
)
def test_mnq_contract_rolls_eight_days_before_expiry(day, contract):
    assert mnq_contract(day) == contract


def test_edit_and_cancel_only_before_the_start(conn, tmp_path):
    first = save(conn, tmp_path, BEFORE - timedelta(hours=1), item(**SIM))
    later = {**item(low=151, start=START + timedelta(minutes=5)), "plan_id": first}
    assert save(conn, tmp_path, BEFORE, later) == first
    [plan] = latest(conn)
    assert (plan["low"], plan["start_ts"], plan["strategy"], plan["capital"]) == (151, later["start"], "", 0)
    after = START + timedelta(minutes=5)
    for attempt in (
        lambda: save(conn, tmp_path, after, {**item(start=after + timedelta(hours=1)), "plan_id": first}),
        lambda: cancel(conn, after, first),
        lambda: save(conn, tmp_path, after, later),
    ):
        with pytest.raises(PlanError):
            attempt()
    assert latest(conn) == [plan]
    cancel(conn, START, first)
    assert latest(conn) == []
    with pytest.raises(PlanError, match="找不到"):
        save(conn, tmp_path, BEFORE, later)
    assert conn.execute("SELECT COUNT(*) FROM grid_window_forecasts").fetchone()[0] == 3


def test_same_symbol_cannot_overlap(conn, tmp_path):
    first = save(conn, tmp_path, BEFORE, item())
    for minutes in (-60, 0, 119):
        with pytest.raises(PlanError, match="已经有一条"):
            save(conn, tmp_path, BEFORE - timedelta(hours=2), item(start=START + timedelta(minutes=minutes)))
    save(conn, tmp_path, BEFORE, item("TSLA", low=300, high=310))  # 别的标的不受影响
    second = save(conn, tmp_path, BEFORE, item(start=START + timedelta(hours=2)))  # 首尾相接不算重叠
    with pytest.raises(PlanError, match="已经有一条"):  # 改到别人的时间里也不行
        save(conn, tmp_path, BEFORE, {**item(), "plan_id": second})
    cancel(conn, BEFORE, first)
    save(conn, tmp_path, BEFORE, {**item(), "plan_id": second})
    assert sorted(p["symbol"] for p in latest(conn)) == ["SPCX", "TSLA"]


def test_any_us_stock_can_be_predicted_but_only_listed_ones_get_a_strategy(conn, tmp_path):
    save(conn, tmp_path, BEFORE, item("brk b", low=480, high=490))
    assert latest(conn)[0]["symbol"] == "BRK.B"
    sim = {**SIM, "stop_low": 299, "stop_high": 311}
    with pytest.raises(PlanError, match="回测清单"):
        save(conn, tmp_path, BEFORE, item("TSLA", low=300, high=310, **sim))
    save(conn, tmp_path, BEFORE, item("TSLA", low=300, high=310, **sim), {"TSLA": 2.0})
    [plan] = [p for p in latest(conn) if p["symbol"] == "TSLA"]
    assert {k: plan[k] for k in sim} == {**sim, "capital": 40000.0}


@pytest.mark.parametrize(
    "bad",
    [
        item(low=155), item(low="x"), item(low=float("nan")), item(low=-1), item(low=0), item(low=15), item("0700"), item("ABC'27C"),
        item(minutes=29), item(minutes=-60), item(minutes=24 * 60 + 1), item(start=START - timedelta(days=1)),
        item(start=START + timedelta(days=15)), {}, {**item(), "start": "abc"}, {**item(), "plan_id": "没有这条"},
        *(item(**{**SIM, **wrong}) for wrong in (
            {"strategy": "4"}, {"capital": 0}, {"capital": "x"}, {"capital": 1e12}, {"dev": 0}, {"dev": ""},
            {"stop_low": 150}, {"stop_low": 0}, {"stop_high": 154.5}, {"stop_high": 999},
        )),
        item("MNQ", low=21000, high=21100, strategy="1", capital=10, dev=20, stop_low=20980, stop_high=21120),
    ],
)  # fmt: skip
def test_bad_input_saves_nothing(conn, tmp_path, bad):
    with pytest.raises(PlanError):
        save(conn, tmp_path, BEFORE, bad)
    assert latest(conn) == []


def test_far_from_the_last_close_is_refused(conn, tmp_path):
    (tmp_path / "market_cache").mkdir()
    bars = [{"date": "2026-12-24", "close": 150}]
    (tmp_path / "market_cache" / "SPCX.json").write_text(json.dumps({"bars": bars, "bars_at": BEFORE.timestamp()}))
    with pytest.raises(PlanError, match="150.00"):
        save(conn, tmp_path, BEFORE, item(low=15, high=16))
    save(conn, tmp_path, BEFORE, item())


def test_first_version_rows_are_kept(tmp_path):
    path = tmp_path / "engine.db"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE grid_window_forecasts (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL,"
        " symbol TEXT NOT NULL, contract TEXT NOT NULL DEFAULT '', start_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL,"
        " low REAL NOT NULL, high REAL NOT NULL, created_at TEXT NOT NULL, actor TEXT NOT NULL DEFAULT '')"
    )
    for low in (150, 151):
        raw.execute(
            "INSERT INTO grid_window_forecasts (day, symbol, start_ts, end_ts, low, high, created_at)"
            " VALUES ('2026-12-28', 'SPCX', 100, 7300, ?, 154, '2026-12-27T00:00:00+00:00')", (low,)
        )  # fmt: skip
    raw.commit()
    raw.close()
    for _ in range(2):  # 重启一次也不变
        [plan] = latest(init_db(path))
        assert (plan["plan_id"], plan["low"], plan["strategy"], plan["dev"]) == ("SPCX-100", 151, "", 0)


def test_page_and_api(engine):
    engine.clock = FrozenClock(BEFORE)
    client = TestClient(create_app(engine))
    url = "/api/auto-trade/plans"
    assert client.post(url, json=item()).status_code == 403
    assert client.post(url + "/cancel", json={"plan_id": "x"}).status_code == 403
    headers = {"X-CSRF-Token": panel_csrf_token(engine)}
    assert client.post(url, json=item(**SIM), headers=headers).json() == {"ok": True}
    for old in ("/grid-forecast", "/auto-trade"):  # 老地址跳到面板里的页
        assert client.get(old, follow_redirects=False).headers["location"] == "/#auto-trade"
    old = client.get("/auto-trade?symbol=BRK.B", follow_redirects=False)
    assert old.headers["location"] == "/#auto-trade?symbol=BRK.B"
    [shown] = client.get(url).json()["plans"]
    assert (shown["high"], shown["capital"], shown["state"]) == (154.5, 40000, "未开始")
    conn, data_dir = engine.store.conn, engine.cfg.data_dir
    [plan] = latest(conn)
    engine.clock = FrozenClock(START)
    late = client.post(url + "/cancel", json={"plan_id": plan["plan_id"]}, headers=headers)
    assert late.status_code == 400 and "已经开始" in late.json()["error"]
    # 结果只在截止后显示
    strategies = {k: {"net": 1234.4 if k == "2" else -56.0, "skipped": k == "3"} for k in "123"}
    result = {"low": 149.5, "high": 155, "note": "", "strategies": strategies}
    (data_dir / RESULTS).write_text(json.dumps({plan["plan_id"]: result}))
    assert page_data(conn, data_dir, START, DEFAULT_TESTED)["plans"][0]["result"] is None
    engine.clock = FrozenClock(START + timedelta(hours=2))
    assert client.get(url).json()["plans"][0]["result"] == result
    assert conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] == 0


def test_tested_list_is_editable(engine):
    client = TestClient(create_app(engine))
    url, headers = "/api/auto-trade/symbols", {"X-CSRF-Token": panel_csrf_token(engine)}
    assert listed_symbols(engine.store) == DEFAULT_TESTED
    rows = [{"symbol": "spcx", "dev": "0.8"}, {"symbol": "TSLA", "dev": 2}]
    assert client.post(url, json={"symbols": rows}).status_code == 403
    assert client.post(url, json={"symbols": rows}, headers=headers).json() == {"ok": True}
    for bad in ([], "x", [{"symbol": "TSLA", "dev": 0}], [rows[0], rows[0]], [{"symbol": "", "dev": 1}]):
        assert client.post(url, json={"symbols": bad}, headers=headers).status_code == 400
    assert listed_symbols(engine.store) == {"SPCX": 0.8, "TSLA": 2.0}
    assert list(client.get("/api/auto-trade/plans").json()["tested"].items()) == [("SPCX", 0.8), ("TSLA", 2.0)]


def test_page_uses_the_shared_components():
    """ADR-0019：业务页只用 DeskUI 组件，不自带样式。"""
    static = Path(auto_trade.__file__).parents[1] / "web" / "static"
    source = (static / "auto-trade.js").read_text(encoding="utf-8")
    assert "style=" not in source and set(re.findall(r'class="([a-z]+)-', source)) <= {"dui", "is"}


def test_voice_can_open_the_page_only_when_it_is_on(monkeypatch):
    assert validate_ui_route("auto-trade") == ("#auto-trade", None)
    monkeypatch.setattr("ibkr_engine.ai_actions.features.on", lambda name: name != "grid")
    assert validate_ui_route("auto-trade")[0] is None
