"""两小时窗口预测：开始即锁定、窗口与合约月和回测一致、不碰草稿。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.clock import UTC, FrozenClock
from ibkr_engine.db import init_db
from ibkr_engine.grid.forecasts import ForecastError
from ibkr_engine.grid.window_forecasts import latest, mnq_contract, next_window, page_data, save
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

SPCX_START = datetime(2026, 12, 28, 13, 30, tzinfo=UTC)  # 冬令时美东 8:30
MNQ_START = datetime(2026, 12, 28, 7, 30, tzinfo=UTC)  # 北京 15:30
SECOND = timedelta(seconds=1)


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "engine.db")


def item(symbol="SPCX", start=SPCX_START, low=150, high=154.5):
    return {"symbol": symbol, "start": int(start.timestamp()), "low": low, "high": high}


def test_window_starts():
    assert next_window("SPCX", SPCX_START - SECOND) == (date(2026, 12, 28), SPCX_START)
    assert next_window("SPCX", SPCX_START)[0] == date(2026, 12, 29)
    # 夏令时美东 8:30 是 12:30 UTC；MNQ 全年 7:30 UTC
    assert next_window("SPCX", datetime(2026, 7, 7, tzinfo=UTC))[1] == datetime(2026, 7, 7, 12, 30, tzinfo=UTC)
    assert next_window("MNQ", datetime(2026, 7, 7, tzinfo=UTC))[1] == datetime(2026, 7, 7, 7, 30, tzinfo=UTC)
    # 周末跳过；马丁路德金日美股休市、期货照开；元旦都不开
    assert next_window("MNQ", datetime(2026, 12, 26, tzinfo=UTC))[1] == MNQ_START
    assert next_window("SPCX", datetime(2027, 1, 18, tzinfo=UTC))[0] == date(2027, 1, 19)
    assert next_window("MNQ", datetime(2027, 1, 18, tzinfo=UTC))[0] == date(2027, 1, 18)
    assert next_window("MNQ", datetime(2027, 1, 1, tzinfo=UTC))[0] == date(2027, 1, 4)


@pytest.mark.parametrize(
    ("day", "contract"),
    [
        (date(2026, 12, 9), "202612"),
        (date(2026, 12, 10), "202703"),
        (date(2026, 12, 28), "202703"),
        (date(2026, 6, 9), "202606"),  # 第三个周五是六月节，到期提前到 18 日
        (date(2026, 6, 10), "202609"),
    ],
)
def test_mnq_contract_rolls_eight_days_before_expiry(day, contract):
    assert mnq_contract(day) == contract


def test_locks_at_the_start_and_keeps_history(conn, tmp_path):
    save(conn, tmp_path, SPCX_START - timedelta(hours=1), item())
    save(conn, tmp_path, SPCX_START - SECOND, item(low=151))
    with pytest.raises(ForecastError, match="已经开始"):
        save(conn, tmp_path, SPCX_START, item(low=140))
    [row] = latest(conn)
    assert (row["low"], row["high"], row["end_ts"] - row["start_ts"]) == (151, 154.5, 7200)
    assert conn.execute("SELECT COUNT(*) FROM grid_window_forecasts").fetchone()[0] == 2


def test_windows_lock_separately(conn, tmp_path):
    save(conn, tmp_path, MNQ_START - SECOND, item("MNQ", MNQ_START, 21000, 21100.25))
    save(conn, tmp_path, MNQ_START, item())  # MNQ 已锁，SPCX 还能填
    data = page_data(conn, MNQ_START)
    assert [(r["symbol"], r["contract"], r["state"]) for r in data["rows"]] == [
        ("SPCX", "", "还能改"), ("MNQ", "202703", "进行中"),
    ]  # fmt: skip
    assert [(f["symbol"], f["zone"] is not None) for f in data["form"]] == [("SPCX", True), ("MNQ", False)]


@pytest.mark.parametrize(
    "bad",
    [
        item(low=155), item(low="x"), item(low=float("nan")), item(low=-1), item(low=15), item(symbol="TSLA"),
        item(start=SPCX_START + timedelta(days=1)), {}, {**item(), "start": "abc"},
    ],
)  # fmt: skip
def test_bad_input_saves_nothing(conn, tmp_path, bad):
    with pytest.raises(ForecastError):
        save(conn, tmp_path, SPCX_START - SECOND, bad)
    assert latest(conn) == []


def test_page_and_api(engine):
    engine.clock = FrozenClock(SPCX_START - SECOND)
    client = TestClient(create_app(engine))
    url = "/api/grid/window-forecasts"
    assert client.post(url, json=item()).status_code == 403
    headers = {"X-CSRF-Token": panel_csrf_token(engine)}
    assert client.post(url, json=item(), headers=headers).json() == {"ok": True}
    page = client.get("/grid-forecast")
    assert page.status_code == 200 and 'value="154.50"' in page.text and "2027 年 3 月合约" in page.text
    engine.clock = FrozenClock(SPCX_START)
    late = client.post(url, json=item(), headers=headers)
    assert late.status_code == 400 and "已经开始" in late.json()["error"]
    count = engine.store.conn.execute
    assert count("SELECT COUNT(*) FROM drafts").fetchone()[0] == 0
    assert count("SELECT COUNT(*) FROM grid_forecasts").fetchone()[0] == 0
