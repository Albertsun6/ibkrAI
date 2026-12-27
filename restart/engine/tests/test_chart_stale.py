"""K 线过旧时：标明停在哪一刻，且不再拿旧 K 线算短线评分。"""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.stock_detail import _chart_block
from ibkr_engine.stock_detail_live import _engine_now_et
from ibkr_engine.tech_analysis import _lookup_cached_series_bars
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")
STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
SUNDAY = datetime(2026, 12, 27, 7, 40, tzinfo=ET)  # 上一次常规收盘是 12-24 13:00（早收盘）


def _min_bars(end: datetime, count: int = 60) -> list[dict]:
    rows = []
    for i in range(count):
        at = end - timedelta(minutes=5 * (count - 1 - i))
        px = 100 + i * 0.1
        rows.append({"date": at.strftime("%Y-%m-%d"), "time": at.strftime("%H:%M"), "ts": at.strftime("%Y-%m-%d %H:%M"),
                     "session": "rth", "open": px, "high": px + 1, "low": px - 1, "close": px, "volume": 10.0})
    return rows


def _state(fetched: datetime, *, rth: int = 0, **extra) -> dict:
    return {"bars": [], "chart_view": "5min", "chart_use_rth": rth, "chart_bars": _min_bars(datetime(2026, 12, 14, 15, 0, tzinfo=ET)),
            "chart_fetched_at": fetched.astimezone(timezone.utc).isoformat(), "chart_fresh": False, **extra}


def _stale(state: dict, moment: datetime, *, connected: bool = True, rth: int = 0) -> str:
    return _chart_block(state, connected, "5min", rth, moment=moment)["stale_until"]


def test_missing_a_closed_session_is_stale():
    assert _stale(_state(datetime(2026, 12, 14, 15, 1, tzinfo=ET)), SUNDAY) == "2026-12-14 15:00"
    assert _stale(_state(datetime(2026, 12, 24, 12, 59, tzinfo=ET)), SUNDAY) != ""
    # 收盘后取过：周末取不到也不缺走势
    assert _stale(_state(datetime(2026, 12, 24, 13, 1, tzinfo=ET), chart_error="超时"), SUNDAY) == ""


def test_open_session_failure_is_stale_but_plain_refresh_is_not():
    noon = datetime(2026, 12, 28, 12, 0, tzinfo=ET)
    at = datetime(2026, 12, 28, 11, 30, tzinfo=ET)
    assert _stale(_state(at), noon) == ""
    assert _stale(_state(at, chart_error="超时"), noon) != ""
    assert _stale(_state(at), noon, connected=False) != ""
    assert _stale(_state(at, chart_error="超时", chart_fresh=True), noon) == ""
    # 只看常规盘的图，盘前取不到不算旧
    pre = datetime(2026, 12, 28, 8, 0, tzinfo=ET)
    last = datetime(2026, 12, 24, 14, 0, tzinfo=ET)
    assert _stale(_state(last, rth=1, chart_error="超时"), pre, rth=1) == ""
    assert _stale(_state(last, chart_error="超时"), pre) != ""


def test_stale_change_updates_revision():
    state = _state(datetime(2026, 12, 14, 15, 1, tzinfo=ET))
    old = _chart_block(state, True, "5min", 0, moment=SUNDAY)
    now = _chart_block({**state, "chart_fresh": True}, True, "5min", 0, moment=SUNDAY)
    assert old["bars_rev"] != now["bars_rev"]


@pytest.mark.parametrize("days_old,scored", [(1, True), (22, False)])  # 夹具时钟是周六，退一天是周五
def test_api_drops_short_term_score_when_stale(engine, fake, days_old, scored):
    end = _engine_now_et(engine) - timedelta(days=days_old)
    fake.set_detail("AAPL", bars=[], chart_view="5min", chart_use_rth=0, chart_bars=_min_bars(end.replace(hour=15, minute=0)),
                    chart_fetched_at=end.astimezone(timezone.utc).isoformat(), chart_fresh=scored)
    engine.start()
    data = TestClient(create_app(engine)).get("/api/stock/AAPL?chart=5min&rth=0").json()
    assert bool(data["chart"]["stale_until"]) is not scored
    assert bool(data["analysis"]["technical"]["active_timeframe"]) is scored


def test_ai_board_skips_stale_cached_series():
    from ibkr_engine.chart_math import spec_for

    key = spec_for("5min").key(1)
    bars = _min_bars(datetime(2026, 12, 14, 15, 0, tzinfo=ET))
    state = {"cached_series": {key: bars}, "cached_series_at": {key: "2026-12-14T20:01:00+00:00"}}
    assert _lookup_cached_series_bars(state, "5min", SUNDAY) == []
    state["cached_series_at"][key] = "2026-12-24T18:01:00+00:00"
    assert _lookup_cached_series_bars(state, "5min", SUNDAY) == bars


def test_page_shows_stale_tag_and_no_score():
    node = shutil.which("node")
    if not node:
        pytest.skip("没有 node")
    script = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const win = {
  document: { readyState: "loading", hidden: false, addEventListener() {}, getElementById() { return null; }, createElement() { return {}; } },
  location: { hash: "" }, addEventListener() {}, setTimeout() { return 1; }, clearTimeout() {},
  localStorage: { getItem() { return null; }, setItem() {} }, sessionStorage: { getItem() { return null; }, setItem() {} },
};
win.window = win;
vm.createContext(win);
["desk-core.js", "stock-detail-chart.js", "stock-detail.js", "desk-tech.js"].forEach((f) =>
  vm.runInContext(fs.readFileSync(path.join(process.argv[1], f), "utf8"), win, { filename: f }));
const bars = [1, 2, 3].map((i) => ({ date: "2026-12-14", time: "15:0" + i, open: i, high: i + 1, low: i, close: i, volume: 1 }));
const chart = { view: "5min", style: "candle", status: "ok", bars, message: "取不到" };
const svg = (c) => win.StockDetail.chartSvg(bars, c, 0, { w: 800, h: 400 });
assert(!svg(chart).includes("sd-stale-tag"));
const old = Object.assign({}, chart, { stale_until: "2026-12-14 15:03" });
assert(svg(old).includes("旧数据 · 停在 2026-12-14 15:03"));
const detail = { chart: old, analysis: { technical: { daily: { ok: true, score: 81 }, active_timeframe: null } } };
const html = win.DeskTech.renderInspectorTechStrip({ stockDetail: detail, followActiveTf: true, chartPeriod: "5min" });
assert(html.includes("数据已旧") && html.includes("停在 2026-12-14 15:03，不评分"), html);
"""
    subprocess.run([node, "-e", script, str(STATIC)], check=True)
