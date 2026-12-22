"""高低点预测：开盘锁定、只用走完的日线打分、写接口守卫。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.clock import UTC, FrozenClock
from ibkr_engine.db import init_db
from ibkr_engine.grid.bars_store import session_close, sessions_between
from ibkr_engine.grid.forecasts import ForecastError, overall, page_data, save, scored, target_day
from ibkr_engine.grid.download import SAMPLES
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

TUE = date(2026, 12, 22)
BEFORE = datetime(2026, 12, 22, 14, 29, 59, tzinfo=UTC)  # 美东 9:29:59
OPEN = datetime(2026, 12, 22, 14, 30, tzinfo=UTC)


def write_bars(data_dir, symbol, last_day, fetched, *, low=95.0, high=105.0):
    days = sessions_between(last_day - timedelta(days=15), last_day)
    bars = [{"date": d.isoformat(), "open": 100, "high": 102, "low": 98, "close": 100, "volume": 1} for d in days]
    bars[-1].update(low=low, high=high)
    (data_dir / "market_cache").mkdir(exist_ok=True)
    (data_dir / "market_cache" / f"{symbol}.json").write_text(json.dumps({"bars": bars, "bars_at": fetched.timestamp()}))


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "engine.db")


def item(low=94, high=106, symbol="TSLA"):
    return {"symbol": symbol, "low": low, "high": high}


def test_target_day_rolls_at_the_open_and_skips_holidays():
    assert target_day(BEFORE) == TUE
    assert target_day(OPEN) == date(2026, 12, 23)
    # 12-24 开盘后：25 日圣诞休市、周末，下一个是 28 日
    assert target_day(datetime(2026, 12, 24, 15, 0, tzinfo=UTC)) == date(2026, 12, 28)
    # 夏令时 9:30 是 13:30 UTC
    assert target_day(datetime(2026, 7, 1, 13, 30, tzinfo=UTC)) == date(2026, 7, 2)


def test_locked_after_open(conn, tmp_path):
    save(conn, tmp_path, BEFORE, "2026-12-22", [item()])
    with pytest.raises(ForecastError, match="已经开盘"):
        save(conn, tmp_path, OPEN, "2026-12-22", [item(90, 110)])
    assert [(r["low"], r["high"]) for r in scored(conn, tmp_path)] == [(94, 106)]


def test_edit_before_open_keeps_history(conn, tmp_path):
    save(conn, tmp_path, BEFORE, "2026-12-22", [item()])
    save(conn, tmp_path, BEFORE, "2026-12-22", [item(96, 104)])
    assert [(r["low"], r["high"]) for r in scored(conn, tmp_path)] == [(96, 104)]
    assert conn.execute("SELECT COUNT(*) FROM grid_forecasts").fetchone()[0] == 2


@pytest.mark.parametrize(
    "bad", [item(106, 94), item("x", 1), item(float("nan"), 1), item(-1, 5), item(symbol="AAPL"), item(9.4, 10.6)]
)
def test_bad_input_saves_nothing(conn, tmp_path, bad):
    write_bars(tmp_path, "TSLA", date(2026, 12, 21), session_close(date(2026, 12, 21)) + timedelta(hours=1))
    with pytest.raises(ForecastError):
        save(conn, tmp_path, BEFORE, "2026-12-22", [item(symbol="NVDA"), bad])
    assert scored(conn, tmp_path) == []


def test_hand_computed_score(conn, tmp_path):
    save(conn, tmp_path, BEFORE, "2026-12-22", [item(94, 106)])
    # 盘中取的日线还没走完：不打分
    write_bars(tmp_path, "TSLA", TUE, OPEN + timedelta(hours=2))
    assert scored(conn, tmp_path)[0]["actual"] is None
    write_bars(tmp_path, "TSLA", TUE, session_close(TUE) + timedelta(hours=1))
    [row] = scored(conn, tmp_path)
    # 实际 95–105，波幅 10：下沿报低 1、上沿报高 1，各 10%
    assert row["miss"] == pytest.approx((-0.1, 0.1)) and row["size"] == pytest.approx(0.1)
    # 过去波幅每天 4%：区间 98–102，两边各差 3，即 30%
    assert row["reference"] == pytest.approx(0.3)
    total = overall([row])
    assert (total["days"], total["miss"], total["waiting"]) == (1, pytest.approx(0.1), 0)


def test_page_and_api(engine, tmp_path):
    engine.clock = FrozenClock(BEFORE)
    client = TestClient(create_app(engine))
    body = {"day": "2026-12-22", "items": [item()]}
    assert client.post("/api/grid/forecasts", json=body).status_code == 403
    headers = {"X-CSRF-Token": panel_csrf_token(engine)}
    assert client.post("/api/grid/forecasts", json=body, headers=headers).json() == {"ok": True, "saved": 1}
    page = client.get("/grid-forecast")
    assert page.status_code == 200 and 'value="94.00"' in page.text and "等日线" in page.text
    engine.clock = FrozenClock(OPEN)
    late = client.post("/api/grid/forecasts", json=body, headers=headers)
    assert late.status_code == 400 and "已经开盘" in late.json()["error"]
    assert engine.store.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] == 0


def test_page_does_not_leak_the_reference_before_scoring(conn, tmp_path):
    write_bars(tmp_path, "TSLA", date(2026, 12, 21), session_close(date(2026, 12, 21)) + timedelta(hours=1))
    save(conn, tmp_path, BEFORE, "2026-12-22", [item()])
    data = page_data(conn, tmp_path, BEFORE)
    assert "reference" not in data["rows"][0] and data["total"]["reference"] is None


def test_all_forecast_symbols_get_daily_bars_even_if_not_watched(engine):
    queued = []

    class Broker:
        def is_connected(self):
            return True

        def positions(self):
            return []

        def queue_daily_bars(self, symbols):
            queued.extend(symbols)

    engine.broker = Broker()
    assert "COIN" not in engine.list_bar_symbols()
    engine._queue_daily_bars()
    assert set(SAMPLES) <= set(queued)
