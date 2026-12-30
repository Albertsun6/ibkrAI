"""#96 四时段：合并、分段、均价从图上当天第一根起、tradingHours（含周日 18:00）、无夜盘、开关默认。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.chart_math import prepare_series, prev_close_line, spec_for
from ibkr_engine.ib.detail_feed import _split_stamp
from ibkr_engine.ib.fake import fake_daily_bars
from ibkr_engine.session_bands import (
    NO_OVERNIGHT_NOTE,
    extended_last,
    merge_session_bars,
    overnight_note,
    parse_trading_hours,
)
from ibkr_engine.stock_detail import _chart_block
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")
WEB_JS_KEY = "ibkr-detail-rth-only"

HOURS = "20261004:1800-20261005:0400;20261005:2000-20261006:0400;20261006:CLOSED"


def _bar(day, hm, close, volume=10, wap=None):
    row = {
        "date": day,
        "time": hm,
        "ts": f"{day} {hm}",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
    }
    if wap is not None:
        row["wap"] = wap
    return row


def test_parse_trading_hours_sunday_1800_and_weekday_2000():
    windows = parse_trading_hours(HOURS, "US/Eastern")
    assert len(windows) == 2
    start, end = windows[0]
    assert start == datetime(2026, 10, 4, 18, 0, tzinfo=ET)
    assert end == datetime(2026, 10, 5, 4, 0, tzinfo=ET)
    assert start.weekday() == 6
    assert windows[1][0] == datetime(2026, 10, 5, 20, 0, tzinfo=ET)
    assert windows[1][1] == datetime(2026, 10, 6, 4, 0, tzinfo=ET)
    assert parse_trading_hours("20261006:CLOSED") == []
    # 同一天用结束钟点、不写第二天的日期
    same = parse_trading_hours("20261005:0400-2000", "America/New_York")
    assert same[0][0].hour == 4 and same[0][1].hour == 20
    assert same[0][0].tzinfo == ET


def test_merge_dedupes_and_labels_four_sessions():
    windows = parse_trading_hours(HOURS, "US/Eastern")
    smart = [
        _bar("2026-10-05", "04:00", 10, volume=0),
        _bar("2026-10-05", "09:29", 11, volume=5),
        _bar("2026-10-05", "09:30", 12, volume=20),
        _bar("2026-10-05", "15:59", 13, volume=20),
        _bar("2026-10-05", "16:00", 14, volume=8),
        _bar("2026-10-05", "19:59", 15, volume=1),
    ]
    overnight = [
        _bar("2026-10-04", "18:00", 9, volume=1),
        _bar("2026-10-05", "03:59", 9.5, volume=1),
        # 和盘前 04:00 撞分钟：SMART 那根成交是 0，夜盘这根有量，留夜盘。
        _bar("2026-10-05", "04:00", 9.8, volume=3),
    ]
    merged = merge_session_bars(smart, overnight, windows)
    by_ts = {row["ts"]: row for row in merged}
    assert [row["session"] for row in merged] == [
        "overnight", "overnight", "pre", "pre", "rth", "rth", "post", "post",
    ]
    # 04:00 有成交的夜盘与成交为 0 的 SMART：留有成交的。这根钟点落在盘前，
    # 夜盘窗口是到 04:00 为止（不含），所以时段按 SMART 的盘前，但价格用有量的那根。
    assert by_ts["2026-10-05 04:00"]["close"] == 9.8
    assert by_ts["2026-10-05 04:00"]["session"] == "pre"
    assert by_ts["2026-10-04 18:00"]["session_zh"] == "夜盘"
    assert by_ts["2026-10-04 18:00"]["session_date"] == "2026-10-05"
    assert by_ts["2026-10-05 09:30"]["session_zh"] == "盘中"
    assert by_ts["2026-10-05 16:00"]["session"] == "post"
    assert by_ts["2026-10-05 19:59"]["session_date"] == "2026-10-05"


def test_boundary_without_volume_keeps_smart_premarket():
    windows = parse_trading_hours(HOURS)
    smart = [_bar("2026-10-05", "04:00", 10, volume=4)]
    overnight = [_bar("2026-10-05", "04:00", 99, volume=0)]
    merged = merge_session_bars(smart, overnight, windows)
    assert len(merged) == 1
    assert merged[0]["close"] == 10
    assert merged[0]["session"] == "pre"
    assert merged[0]["source"] == "smart"


def test_avg_runs_from_first_bar_shown_and_prev_close_is_regular():
    rows = [
        _bar("2026-10-04", "18:00", 50, volume=1000, wap=50),
        _bar("2026-10-05", "04:05", 80, volume=500, wap=80),
        _bar("2026-10-05", "09:30", 10, volume=100, wap=10),
        _bar("2026-10-05", "09:31", 12, volume=100, wap=12),
        _bar("2026-10-05", "16:00", 1, volume=9000, wap=1),
    ]
    windows = parse_trading_hours(HOURS)
    tagged = merge_session_bars(rows[1:], rows[:1], windows)
    series = prepare_series(tagged, spec_for("intraday"), prev_map={"2026-10-02": 9.0})
    by_ts = {row["ts"]: row for row in series}
    want = [50, 90000 / 1500, 91000 / 1600, 92200 / 1700, 101200 / 10700]  # 夜盘、盘前、盘后都算
    assert [row["avg"] for row in series] == pytest.approx(want, abs=1e-3)
    day_only = prepare_series(rows[2:4], spec_for("intraday"))  # 只看盘中就只算盘中
    assert [row["avg"] for row in day_only] == pytest.approx([10, 11])
    bare = prepare_series([_bar("2026-10-05", "09:30", 10, volume=100, wap=10), {**_bar("2026-10-05", "09:31", 99, volume=900), "wap": None}], spec_for("intraday"))
    assert [row["avg"] for row in bare] == pytest.approx([10, 10])  # 盈透没给均价的不估
    # 周日夜盘和周一盘中都属于 10-05 这个交易日，昨收都是常规收盘 9。
    assert by_ts["2026-10-04 18:00"]["ref"] == pytest.approx(9)
    assert by_ts["2026-10-05 09:30"]["ref"] == pytest.approx(9)
    assert prev_close_line(series) == pytest.approx(9)
    assert extended_last(series)["session_zh"] == "盘后"
    assert extended_last(series)["last"] == pytest.approx(1)


def test_no_overnight_degrades_to_three_sessions():
    smart = [
        _bar("2026-10-05", "04:00", 10),
        _bar("2026-10-05", "09:30", 11),
        _bar("2026-10-05", "16:00", 12),
    ]
    merged = merge_session_bars(smart, [], [])
    assert [row["session"] for row in merged] == ["pre", "rth", "post"]
    assert overnight_note(loading=False, error="IB 162：no permissions", overnight_count=0) == NO_OVERNIGHT_NOTE
    assert "没有夜盘" in NO_OVERNIGHT_NOTE
    assert overnight_note(loading=True, error="", overnight_count=0) != NO_OVERNIGHT_NOTE
    assert extended_last(merged)["last"] == pytest.approx(12)
    assert extended_last([])["last"] is None
    assert extended_last([])["session_zh"] == "夜盘"


def test_api_extended_quote_and_missing_overnight_note(engine, fake):
    from dataclasses import replace
    from pathlib import Path

    picks = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "stock_picks_example.json"
    engine.cfg = replace(engine.cfg, stock_picks_path=picks)
    daily = fake_daily_bars(100.0)
    smart = [
        _bar("2026-10-02", "04:00", 10, volume=1, wap=10),
        _bar("2026-10-02", "09:30", 11, volume=100, wap=11),
        _bar("2026-10-02", "16:05", 12, volume=5, wap=12),
    ]
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 11.0, "close": 9.0},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=0,
        chart_bars=smart,
        chart_fresh=True,
        chart_overnight_bars=[],
        chart_overnight_loading=False,
        chart_overnight_error="IB 查不到夜盘合约",
        overnight_trading_hours="",
    )
    engine.start()
    client = TestClient(create_app(engine))
    chart = client.get("/api/stock/AAPL?chart=intraday&rth=0").json()["chart"]
    assert chart["status"] == "ok"
    assert [b["session"] for b in chart["bars"]] == ["pre", "rth", "post"]
    assert chart["overnight_note"] == NO_OVERNIGHT_NOTE
    assert chart["status"] != "error"
    assert chart["bars"][1]["avg"] == pytest.approx(10.9901)  # 盘前那根也算
    assert chart["bars"][0]["avg"] == pytest.approx(chart["bars"][0]["close"])
    quote = client.get("/api/stock/AAPL?chart=intraday&rth=0").json()["quote"]
    assert quote["ext_session_zh"] == "盘后"
    assert quote["ext_last"] == pytest.approx(12)
    # 日 K 仍只看常规时段，即使客户端传 rth=0。
    day = client.get("/api/stock/AAPL?chart=day&rth=0").json()["chart"]
    assert day["use_rth"] == 1
    assert day["overnight_note"] == ""
    week = spec_for("week").rth(0)
    month = spec_for("month").rth(0)
    assert week == 1 and month == 1


def _epoch_bar(moment: datetime, close: float):
    """formatDate=2：IB 回的是 UTC epoch 秒，不是登录时区的墙钟。"""
    date, hm = _split_stamp(str(int(moment.timestamp())))
    return _bar(date, hm, close)


def test_hkt_wall_clock_hides_overnight_epoch_keeps_it():
    """香港登录的 Gateway 用 formatDate=1 时，夜盘墙钟比美东早 12 小时（夏令时）。

    2026-10-04 18:17 ET 会写成 2026-10-05 06:17。按美东去对 tradingHours，
    这根落在盘前，合并后夜盘根数是 0，页面就说没有夜盘。
    同一时刻走 epoch → 美东，三根都在 18:00–04:00 里，分时图能画出夜盘。
    """
    windows = parse_trading_hours(HOURS, "US/Eastern")
    hkt = ZoneInfo("Asia/Hong_Kong")
    moments = [
        datetime(2026, 10, 4, 18, 17, tzinfo=ET),
        datetime(2026, 10, 5, 0, 0, tzinfo=ET),
        datetime(2026, 10, 5, 2, 45, tzinfo=ET),
    ]
    mislabeled = []
    epoch_rows = []
    for moment in moments:
        local = moment.astimezone(hkt)
        mislabeled.append(_bar(local.date().isoformat(), local.strftime("%H:%M"), 9))
        epoch_rows.append(_epoch_bar(moment, 9))
    assert [row["ts"] for row in mislabeled] == [
        "2026-10-05 06:17",
        "2026-10-05 12:00",
        "2026-10-05 14:45",
    ]
    assert [row["ts"] for row in epoch_rows] == [
        "2026-10-04 18:17",
        "2026-10-05 00:00",
        "2026-10-05 02:45",
    ]
    smart = [
        _bar("2026-10-05", "04:00", 10),
        _epoch_bar(datetime(2026, 10, 5, 9, 30, tzinfo=ET), 11),
        _bar("2026-10-05", "16:00", 12),
    ]
    bad = merge_session_bars(smart, mislabeled, windows)
    assert sum(1 for row in bad if row["session"] == "overnight") == 0
    assert overnight_note(loading=False, error="", overnight_count=0) == NO_OVERNIGHT_NOTE
    good = merge_session_bars(smart, epoch_rows, windows)
    by_ts = {row["ts"]: row["session"] for row in good}
    assert by_ts["2026-10-04 18:17"] == "overnight"
    assert by_ts["2026-10-05 00:00"] == "overnight"
    assert by_ts["2026-10-05 02:45"] == "overnight"
    assert by_ts["2026-10-05 04:00"] == "pre"
    assert by_ts["2026-10-05 09:30"] == "rth"
    assert by_ts["2026-10-05 16:00"] == "post"
    state = {
        "bars": [{"date": "2026-10-02", "open": 9, "high": 9, "low": 9, "close": 9, "volume": 1}],
        "quote": {"close": 9},
        "chart_view": "intraday",
        "chart_use_rth": 0,
        "chart_bars": smart,
        "chart_overnight_bars": epoch_rows,
        "chart_fresh": True,
        "chart_overnight_loading": False,
        "chart_overnight_error": "",
        "overnight_trading_hours": HOURS,
        "overnight_time_zone": "US/Eastern",
    }
    chart = _chart_block(state, True, "intraday", 0)
    assert chart["status"] == "ok"
    assert chart["overnight_note"] == ""
    assert [row["session"] for row in chart["bars"] if row["session"] == "overnight"] == [
        "overnight",
        "overnight",
        "overnight",
    ]
    hidden = dict(state)
    hidden["chart_overnight_bars"] = mislabeled
    missed = _chart_block(hidden, True, "intraday", 0)
    assert missed["overnight_note"] == NO_OVERNIGHT_NOTE
    assert all(row["session"] != "overnight" for row in missed["bars"])


def test_merge_session_bars_labels_weekend_24x7_and_early_without_legacy_windows():
    smart = [_bar("2026-12-18", "19:59", 153.91, volume=14302)]
    early = [
        _bar("2026-12-18", "20:30", 154.0, volume=100),
        _bar("2026-12-19", "14:00", 153.6, volume=200),
        _bar("2026-12-20", "01:15", 153.0, volume=395),
    ]
    merged = merge_session_bars(smart, early, None)
    by_ts = {r["ts"]: r for r in merged}
    assert by_ts["2026-12-18 19:59"]["session"] == "post" and by_ts["2026-12-18 19:59"]["session_zh"] == "盘后"
    for ts in ("2026-12-18 20:30", "2026-12-19 14:00", "2026-12-20 01:15"):
        assert by_ts[ts]["session"] == "overnight"
        assert by_ts[ts]["session_zh"] == "24/7·周末"
    # 工作日 20:30 ET -> 24/7·夜盘
    wk_early = merge_session_bars([], [_bar("2026-12-16", "20:30", 150.0, volume=50)], None)
    assert wk_early[0]["session"] == "overnight" and wk_early[0]["session_zh"] == "24/7·夜盘"


def test_rth_only_switch_defaults_off():
    from pathlib import Path

    js = Path(__file__).resolve().parents[1].joinpath("src/ibkr_engine/web/static/stock-detail.js").read_text(encoding="utf-8")
    assert "rthOnly: false" in js
    assert WEB_JS_KEY in js
    assert 'localStorage.getItem(RTH_ONLY_KEY) === "1"' in js
    assert "只看盘中" in js
    # 没打开「只看盘中」时，分时 / 分钟 K 请求带 rth=0。
    assert 'if (!daily && !state.rthOnly) q += "&rth=0"' in js
