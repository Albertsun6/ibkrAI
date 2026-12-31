"""自动交易计划：开始即锁定、可改可撤、固定编号、股数和止损校验、设置、老表迁移、实盘不开放、不碰草稿。"""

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
    DEFAULT_SETTINGS,
    RESULTS,
    PlanError,
    cancel,
    default_start,
    latest,
    mnq_contract,
    page_data,
    settings,
)
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

START = datetime(2026, 12, 28, 13, 30, tzinfo=UTC)
BEFORE = START - timedelta(seconds=1)
SIM = {"strategy": "2", "shares": 300, "dev": 0.5, "stop_low": 149.5, "stop_high": "155", "own": True}


def save(conn, data_dir, now, body):
    return auto_trade.save(conn, data_dir, now, body)


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "engine.db")


def item(symbol="SPCX", start=START, minutes=120, low=150, high=154.5, **more):
    ts = int(start.timestamp())
    return {"symbol": symbol, "start": ts, "end": ts + minutes * 60, "low": low, "high": high, **SIM, **more}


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
    first = save(conn, tmp_path, BEFORE - timedelta(hours=1), item())
    later = {**item(low=151, strategy="1", start=START + timedelta(minutes=5)), "plan_id": first}
    assert save(conn, tmp_path, BEFORE, later) == first
    [plan] = latest(conn)
    assert (plan["low"], plan["start_ts"], plan["strategy"], plan["num"]) == (151, later["start"], "1", 1)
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


def test_numbers_are_fixed_and_never_reused(conn, tmp_path):
    ids = [save(conn, tmp_path, BEFORE, item()) for _ in range(3)]  # 同一时段可以再建几条来比
    save(conn, tmp_path, BEFORE, {**item(high=154), "plan_id": ids[0]})
    cancel(conn, BEFORE, ids[2])
    fourth = save(conn, tmp_path, BEFORE, item("brk b", low=480, high=490, stop_low=479, stop_high=491))
    assert {p["plan_id"]: p["num"] for p in latest(conn)} == {ids[0]: 1, ids[1]: 2, fourth: 4}
    assert [p["symbol"] for p in latest(conn) if p["num"] == 4] == ["BRK.B"]


def test_every_real_change_is_logged(conn, tmp_path):
    plan_id = save(conn, tmp_path, BEFORE - timedelta(hours=1), item())
    save(conn, tmp_path, BEFORE, {**item(), "plan_id": plan_id})  # 没改东西不留记录
    save(conn, tmp_path, BEFORE, {**item(high=154, shares=600), "plan_id": plan_id})
    [plan] = page_data(conn, tmp_path, BEFORE)["plans"]
    assert [e["changes"] for e in plan["edits"]] == [[], [["high", 154.5, 154.0], ["shares", 300, 600]]]


def test_live_is_refused(conn, tmp_path):
    with pytest.raises(PlanError, match="还没开放"):
        save(conn, tmp_path, BEFORE, item(live=True))
    assert latest(conn) == []


@pytest.mark.parametrize(
    "bad",
    [
        item(low=155), item(low="x"), item(low=float("nan")), item(low=-1), item(low=0), item(low=15), item("0700"), item("ABC'27C"),
        item(minutes=0), item(minutes=-60), item(minutes=24 * 60 + 1), item(start=START - timedelta(days=1)),
        item(start=START + timedelta(days=15)), {}, {**item(), "start": "abc"}, {**item(), "plan_id": "没有这条"},
        *(item(**wrong) for wrong in (
            {"strategy": "4"}, {"strategy": ""}, {"shares": 0}, {"shares": "x"}, {"shares": 100}, {"shares": 1e12}, {"shares": 12},
            {"dev": 0}, {"dev": ""}, {"dev": 2}, {"stop_low": 150}, {"stop_low": 0}, {"stop_high": 154.5}, {"stop_high": 999},
        )),
        item("MNQ", low=21000, high=21100, strategy="1", shares=303, dev=20, stop_low=20980, stop_high=21120),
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
        save(conn, tmp_path, BEFORE, item(low=15, high=17, stop_low=14, stop_high=18))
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
        assert (plan["plan_id"], plan["low"], plan["strategy"], plan["num"], plan["shares"]) == ("SPCX-100", 151, "", 1, 0)


def priced(engine, monkeypatch, last=152.0, source="session", **more):
    """面板那份行情里这只股票的现价。"""
    row = {"symbol": "SPCX", "last": last, "price_source": source, "stale": False, "delayed": False, **more}
    monkeypatch.setattr(engine, "desk_quotes", lambda extra_symbols=None: {"rows": [row]})


@pytest.mark.parametrize(
    ("quote", "word"),
    [
        ({"last": 154.51}, "高过最高价"), ({"last": 149.99}, "低过最低价"), ({"last": 154.5}, ""), ({"last": 154.5049}, ""), ({"last": 150}, ""),
        ({"last": None}, "没拿到现价"), ({"source": "bar_close"}, "没拿到现价"), ({"stale": True}, "没拿到现价"), ({"delayed": True}, ""),
    ],
)  # fmt: skip
def test_price_outside_the_range_is_refused(engine, monkeypatch, quote, word):
    """绕过页面直接发请求也一样：现价在最高最低价之外，或拿不到，就不存。"""
    engine.clock = FrozenClock(START)
    priced(engine, monkeypatch, **quote)
    client = TestClient(create_app(engine))
    res = client.post("/api/auto-trade/plans", json={**item(), "now": True}, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert res.status_code == (400 if word else 200) and word in res.json().get("error", "")
    assert len(latest(engine.store.conn)) == (0 if word else 1)


def test_new_ones_start_now_and_old_waiting_ones_stay(engine, monkeypatch):
    """新建只能从现在开始；以前建好还没开始的照旧能改，不看现价。"""
    engine.clock = FrozenClock(BEFORE)
    priced(engine, monkeypatch, last=200)
    client, headers = TestClient(create_app(engine)), {"X-CSRF-Token": panel_csrf_token(engine)}
    send = lambda **b: client.post("/api/auto-trade/plans", json={**item(), **b}, headers=headers)  # noqa: E731
    res = send()
    assert res.status_code == 400 and "从现在开始" in res.json()["error"]
    pid = save(engine.store.conn, engine.cfg.data_dir, BEFORE, item())
    assert send(plan_id=pid, shares=30).status_code == 200
    assert send(plan_id=pid, now=True).status_code == 400
    moved = send(plan_id=pid, start=int(BEFORE.timestamp()) + 1800)
    assert moved.status_code == 400 and "开始时间不能改" in moved.json()["error"]
    [plan] = latest(engine.store.conn)
    assert (plan["shares"], plan["start_ts"]) == (30, int(START.timestamp()))
    engine.clock = FrozenClock(START + timedelta(seconds=5))
    assert "已经开始" in send(plan_id=pid, shares=60).json()["error"]


def test_page_and_api(engine, monkeypatch):
    priced(engine, monkeypatch)
    engine.clock = FrozenClock(BEFORE)
    client = TestClient(create_app(engine))
    url = "/api/auto-trade/plans"
    assert client.post(url, json=item()).status_code == 403
    assert client.post(url + "/cancel", json={"plan_id": "x"}).status_code == 403
    headers = {"X-CSRF-Token": panel_csrf_token(engine)}
    assert client.post(url, json={**item(), "now": True}, headers=headers).json()["ok"]
    [plan] = latest(engine.store.conn)
    assert plan["start_ts"] == int(BEFORE.timestamp())
    engine.store.conn.execute("DELETE FROM grid_window_forecasts")
    save(engine.store.conn, engine.cfg.data_dir, BEFORE, item())  # 以前建的，还没开始
    saved = client.post(url, json=item(plan_id=latest(engine.store.conn)[0]["plan_id"]), headers=headers).json()
    assert saved == {"ok": True, "plan_id": client.get(url).json()["plans"][0]["plan_id"]}
    for old in ("/grid-forecast", "/auto-trade"):  # 老地址跳到面板里的页
        assert client.get(old, follow_redirects=False).headers["location"] == "/#auto-trade"
    old = client.get("/auto-trade?symbol=BRK.B", follow_redirects=False)
    assert old.headers["location"] == "/#auto-trade?symbol=BRK.B"
    [shown] = client.get(url).json()["plans"]
    assert (shown["high"], shown["shares"], shown["state"]) == (154.5, 300, "待开")
    conn, data_dir = engine.store.conn, engine.cfg.data_dir
    [plan] = latest(conn)
    engine.clock = FrozenClock(START)
    late = client.post(url + "/cancel", json={"plan_id": plan["plan_id"]}, headers=headers)
    assert late.status_code == 400 and "已经开始" in late.json()["error"]
    # 结果只在截止后显示
    strategies = {k: {"net": 1234.4 if k == "2" else -56.0, "skipped": k == "3"} for k in "123"}
    result = {"low": 149.5, "high": 155, "note": "", "strategies": strategies}
    (data_dir / RESULTS).write_text(json.dumps({plan["plan_id"]: result}))
    assert page_data(conn, data_dir, START)["plans"][0]["result"] is None
    engine.clock = FrozenClock(START + timedelta(hours=2))
    assert client.get(url).json()["plans"][0]["result"] == result
    assert conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] == 0


def test_settings(engine):
    client = TestClient(create_app(engine))
    url, headers = "/api/auto-trade/settings", {"X-CSRF-Token": panel_csrf_token(engine)}
    assert settings(engine.store) == DEFAULT_SETTINGS
    good = {"tol": 10, "stop": "levels", "ratio": 3, "floor": 1.5}
    assert client.post(url, json=good).status_code == 403
    assert client.post(url, json=good, headers=headers).json() == {"ok": True}
    for bad in ({}, {**good, "tol": 25}, {**good, "stop": "x"}, {**good, "ratio": 99}, {**good, "floor": 0}):
        assert client.post(url, json=bad, headers=headers).status_code == 400
    assert client.get("/api/auto-trade/plans").json()["settings"] == {**good, "lead": 30}  # 旧页面不带「提前平仓」，留着原来的
    assert client.post(url, json={**good, "lead": "60"}, headers=headers).json() == {"ok": True}
    assert client.post(url, json=good, headers=headers).json() == {"ok": True} and settings(engine.store)["lead"] == 60
    for bad in (9, 601, 30.5, -30, "", "x"):
        assert client.post(url, json={**good, "lead": bad}, headers=headers).status_code == 400


def test_page_uses_the_shared_components():
    """ADR-0019：业务页只用 DeskUI 组件，不自带样式。"""
    static = Path(auto_trade.__file__).parents[1] / "web" / "static"
    source = (static / "auto-trade.js").read_text(encoding="utf-8")
    assert "style=" not in source and set(re.findall(r'class="([a-z]+)-', source)) <= {"dui", "is"}


def test_voice_can_open_the_page_only_when_it_is_on(monkeypatch):
    assert validate_ui_route("auto-trade") == ("#auto-trade", None)
    monkeypatch.setattr("ibkr_engine.ai_actions.features.on", lambda name: name != "grid")
    assert validate_ui_route("auto-trade")[0] is None


def test_upgrade_numbers_old_plans_by_first_seen(tmp_path):
    """旧版的表没有编号、股数这些列：升级后补上，编号按最早一条排，再开一次不变。"""
    import sqlite3

    from ibkr_engine.db import init_db

    path = tmp_path / "engine.db"
    init_db(path).close()
    raw = sqlite3.connect(path)
    for name in ("num", "shares", "live", "own"):
        raw.execute(f"ALTER TABLE grid_window_forecasts DROP COLUMN {name}")
    for plan_id in ("b-first", "a-second", "b-first"):
        raw.execute(
            "INSERT INTO grid_window_forecasts (day, symbol, start_ts, end_ts, low, high, created_at, plan_id)"
            " VALUES ('2026-12-23', 'AAPL', 1, 2, 100, 104, '2026-12-23T00:00:00+00:00', ?)", (plan_id,))
    raw.commit()
    raw.close()
    for _ in range(2):
        conn = init_db(path)
        rows = conn.execute("SELECT DISTINCT plan_id, num, shares, live, own FROM grid_window_forecasts ORDER BY num").fetchall()
        assert [tuple(r) for r in rows] == [("b-first", 1, 0, 0, 1), ("a-second", 2, 0, 0, 1)]
        conn.close()


def test_start_now(conn, tmp_path):
    """选「现在」：存的那一刻就是开始，页面给的开始时间不作数；截止还是要晚于现在。"""
    late = {**item(minutes=60), "start": 0, "now": True}
    now = START + timedelta(minutes=7, seconds=20)
    save(conn, tmp_path, now, late)
    plan = auto_trade.latest(conn)[0]
    assert (plan["start_ts"], plan["end_ts"]) == (int(now.timestamp()), late["end"])
    with pytest.raises(PlanError):
        save(conn, tmp_path, START + timedelta(minutes=60), late)
    with pytest.raises(PlanError):  # 没选「现在」的，过了时间照样不收
        save(conn, tmp_path, now, item())


def test_start_now_with_real_money_starts_at_once(conn, tmp_path):
    auto_trade.save(conn, tmp_path, START, {**item(minutes=60, live=True), "now": True}, real=True)
    assert auto_trade.latest(conn)[0]["start_ts"] == int(START.timestamp())
