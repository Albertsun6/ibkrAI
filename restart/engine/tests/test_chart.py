"""#81 走势图：分时 / K 线周期、指标、IB 历史请求节奏。不发单。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from ibapi.common import BarData

from ibkr_engine.chart_math import (
    CHART_SPECS,
    bar_size_zh,
    bollinger,
    ema,
    kdj,
    macd,
    moving_average,
    prepare_series,
    prev_close_line,
    rollup_bars,
    rsi,
    spec_for,
)
from ibkr_engine.clock import ET
from ibkr_engine.ib.detail_feed import (
    FORMAT_DATE_DAILY,
    FORMAT_DATE_INTRADAY,
    INTRADAY_STAMP_REV,
    DetailFeed,
)
from ibkr_engine.ib.fake import fake_daily_bars
from ibkr_engine.web.app import create_app

ENGINE_ROOT = Path(__file__).resolve().parents[1]
WEB = ENGINE_ROOT / "src" / "ibkr_engine" / "web"
EXAMPLE_PICKS = ENGINE_ROOT / "tests" / "fixtures" / "stock_picks_example.json"


class _Rec:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.req = 8000

    def send(self, method, *args, now=None):
        self.calls.append((method, args))
        return True

    def next_req(self):
        self.req += 1
        return self.req

    def contract(self, symbol, con_id, exchange="SMART", primary_exchange=""):
        return SimpleNamespace(
            symbol=symbol, conId=con_id, exchange=exchange, primaryExchange=primary_exchange, secType="STK"
        )

    def hist_calls(self):
        return [c[1] for c in self.calls if c[0] == "reqHistoricalData"]


def test_periods_match_ib_bars_and_share_caches():
    by_id = {s.id: s for s in CHART_SPECS}
    assert [s.id for s in CHART_SPECS] == [
        "intraday", "d5", "day", "week", "month", "quarter", "year",
        "1min", "2min", "3min", "5min", "10min", "15min", "30min", "60min",
    ]
    assert by_id["intraday"].style == "line" and by_id["day"].style == "candle"
    assert by_id["intraday"].key(1) == "1 min|1 D|1"
    assert by_id["1min"].key(1) == "1 min|5 D|1"
    assert by_id["d5"].key(1) == by_id["5min"].key(1) == "5 mins|1 W|1"
    # 日 K 不拆盘前盘后；分钟线才拆。
    assert by_id["day"].key(0) == by_id["day"].key(1)
    assert by_id["intraday"].key(0) == "1 min|1 D|0"
    expect = {
        "intraday": ("1 min", "1 D"),
        "d5": ("5 mins", "1 W"),
        "day": ("1 day", "1 Y"),
        "week": ("1 week", "2 Y"),
        "month": ("1 month", "5 Y"),
        "quarter": ("1 month", "20 Y"),
        "year": ("1 month", "20 Y"),
        "1min": ("1 min", "5 D"),
        "2min": ("2 mins", "2 D"),
        "3min": ("3 mins", "1 W"),
        "5min": ("5 mins", "1 W"),
        "10min": ("10 mins", "1 W"),
        "15min": ("15 mins", "1 W"),
        "30min": ("30 mins", "1 M"),
        "60min": ("1 hour", "1 M"),
    }
    for vid, pair in expect.items():
        assert (by_id[vid].bar_size, by_id[vid].duration) == pair
    assert by_id["1min"].volume_lot is False
    assert by_id["day"].volume_lot and by_id["week"].volume_lot and by_id["month"].volume_lot
    # 季 K、年 K 不向 IB 要它没有的 bar size，共用一段 20 年月 K。
    assert by_id["quarter"].rollup == "quarter" and by_id["year"].rollup == "year"
    assert by_id["quarter"].bar_size == by_id["year"].bar_size == "1 month"
    assert by_id["quarter"].key(1) == by_id["year"].key(1) == "1 month|20 Y|1"
    assert by_id["quarter"].key(0) == by_id["quarter"].key(1)
    assert by_id["month"].key(1) == "1 month|5 Y|1"


def test_indicators_follow_documented_formulas():
    assert moving_average([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]
    assert ema([1, 2, 3, 4], 3) == [None, None, 2.0, 3.0]
    mid, up, dn = bollinger([1, 3], 2, 2)
    assert mid[1] == 2 and up[1] == 4 and dn[1] == 0
    closes = [float(i) for i in range(1, 16)]
    long = [float(i) for i in range(1, 80)]
    dif, dea, hist = macd(long)
    paired = [(d, s, h) for d, s, h in zip(dif, dea, hist) if d is not None and s is not None and h is not None]
    assert paired, "MACD 应该在足够长的序列上算出柱"
    for d, s, h in paired:
        assert h == pytest.approx((d - s) * 2, abs=1e-3)
    assert rsi(closes, 14)[-1] == 100.0
    flat_h = [10.0] * 9
    ks, ds, js = kdj(flat_h, flat_h, flat_h)
    assert ks[-1] == 50 and ds[-1] == 50 and js[-1] == 50


def test_intraday_avg_resets_each_day_and_volume_is_not_lot_scaled():
    rows = [
        {"date": "2026-10-02", "time": "09:30", "ts": "2026-10-02 09:30", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100, "wap": 10.2},
        {"date": "2026-10-02", "time": "09:31", "ts": "2026-10-02 09:31", "open": 10.5, "high": 12, "low": 10, "close": 11, "volume": 300, "wap": 11},
        {"date": "2026-10-03", "time": "09:30", "ts": "2026-10-03 09:30", "open": 20, "high": 21, "low": 19, "close": 20, "volume": 10, "wap": 20},
    ]
    series = prepare_series(rows, spec_for("d5"), prev_map={"2026-10-01": 10.0, "2026-10-02": 12.0})
    assert series[0]["avg"] == pytest.approx(10.2)
    assert series[1]["avg"] == pytest.approx((10.2 * 100 + 11 * 300) / 400)
    assert series[2]["avg"] == pytest.approx(20)  # 新的一天重新累计
    assert series[0]["volume"] == 100  # 分钟线不 ×100
    assert series[0]["ref"] == pytest.approx(10)
    assert series[2]["ref"] == pytest.approx(12)
    assert series[1]["chg"] == pytest.approx(11 - 10)
    assert prev_close_line(series) is None  # 五日每天昨收不同，不画一条横线
    one_day = prepare_series(rows[:2], spec_for("intraday"), prev_map={"2026-10-01": 10.0})
    assert prev_close_line(one_day) == pytest.approx(10)
    assert one_day[0]["ma5"] is None


def test_daily_series_still_scales_volume_and_keeps_ma():
    bars = fake_daily_bars(100.0, days=252)
    series = prepare_series(bars, spec_for("day"))
    assert len(series) == 126
    assert series[0]["ma50"] is not None and series[0]["ma20"] is not None
    closes = [b["close"] for b in bars]
    assert series[-1]["ma20"] == pytest.approx(sum(closes[-20:]) / 20, rel=1e-6)
    assert series[-1]["volume"] == bars[-1]["volume"] * 100
    assert series[-1]["ema12"] is not None
    assert series[-1]["boll_up"] is not None and series[-1]["rsi"] is not None


def test_feed_intraday_is_cached_and_does_not_replace_daily(tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.ib.detail_feed.us_session_open", lambda *a, **k: True)
    wall = {"t": 1_700_000_000.0}
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: wall["t"])
    feed.want("AAPL", con_id=1, now=0.0, chart="intraday")
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    hist = rec.hist_calls()
    assert len(hist) == 1
    assert hist[0][3:8] == ("1 D", "1 min", "TRADES", 1, FORMAT_DATE_INTRADAY)
    req = hist[0][0]
    bar = BarData()  # 用盈透自己的类，字段名改了测试才会发现
    bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume, bar.wap = "20261002  09:30:00", 10.0, 11.0, 9.0, 10.5, Decimal(100), Decimal("10.2")
    assert feed.on_hist_bar(req, bar)
    feed.on_hist_end(req)
    saved = json.loads((tmp_path / "AAPL.json").read_text(encoding="utf-8"))
    assert saved["intraday_stamp_rev"] == INTRADAY_STAMP_REV
    st = feed.state("AAPL", now=1.0)
    assert st["chart_view"] == "intraday"
    assert st["chart_bars"][0]["time"] == "09:30" and st["chart_bars"][0]["wap"] == 10.2
    assert st["bars"] == []  # 日 K 还没取，不能把分时塞进日 K
    # 分时本身 60 秒内不重取；间隔过了 20 秒才补一条日 K（昨收 / 52 周用）。
    feed.want("AAPL", con_id=1, now=30.0, chart="intraday")
    feed.pump(rec.send, rec.next_req, rec.contract, now=30.0)
    assert [c[4] for c in rec.hist_calls()] == ["1 min", "1 day"]
    assert rec.hist_calls()[-1][7] == FORMAT_DATE_DAILY
    # 切到 1 分 K：和分时同一档缓存，日 K 还在途，不再请求。
    feed.want("AAPL", con_id=1, now=31.0, chart="1min")
    feed.pump(rec.send, rec.next_req, rec.contract, now=31.0)
    assert [c[4] for c in rec.hist_calls()] == ["1 min", "1 day"]
    assert feed.state("AAPL", now=31.0)["chart_view"] == "1min"
    day_req = rec.hist_calls()[-1][0]
    feed.on_hist_bar(day_req, SimpleNamespace(date="20261002", open=10, high=11, low=9, close=10.4, volume=20))
    feed.on_hist_end(day_req)
    # 盘前盘后是另一档。
    feed.want("AAPL", con_id=1, now=70.0, chart="intraday", use_rth=0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=70.0)
    assert rec.hist_calls()[-1][3:8] == ("1 D", "1 min", "TRADES", 0, FORMAT_DATE_INTRADAY)
    # 磁盘缓存能恢复常规时段分时，不重发这一档。
    again = DetailFeed(tmp_path, wall=lambda: wall["t"])
    again.want("AAPL", con_id=1, now=0.0, chart="intraday")
    rec2 = _Rec()
    again.pump(rec2.send, rec2.next_req, rec2.contract, now=0.0)
    cached = again.state("AAPL", now=1.0)
    assert cached["chart_bars"] and cached["chart_bars"][0]["close"] == 10.5
    assert not any(args[4] == "1 min" and args[6] == 1 for args in rec2.hist_calls())


def test_feed_intraday_permission_error_is_isolated(tmp_path):
    rec = _Rec()
    feed = DetailFeed(None)
    feed.want("AAPL", con_id=1, now=0.0, chart="intraday")
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    req = rec.hist_calls()[0][0]
    assert feed.on_error(req, 162, "Historical Market Data Service error message:No market data permissions")
    st = feed.state("AAPL", now=1.0)
    assert "162" in st["chart_error"]
    assert st["bars_error"] == ""
    feed.want("AAPL", now=5.0, chart="intraday")
    feed.pump(rec.send, rec.next_req, rec.contract, now=5.0)
    assert len(rec.hist_calls()) == 1  # 权限错误退避，不连打


def test_api_intraday_and_minute_switch(engine, fake):
    from dataclasses import replace

    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    daily = fake_daily_bars(150.0)
    minutes = [
        {"date": "2026-10-02", "time": "09:30", "ts": "2026-10-02 09:30", "open": 188, "high": 190, "low": 187, "close": 189, "volume": 1000, "wap": 188.5},
        {"date": "2026-10-02", "time": "09:31", "ts": "2026-10-02 09:31", "open": 189, "high": 192, "low": 188, "close": 191, "volume": 2000, "wap": 190},
    ]
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 191.0, "close": 188.0, "implied_vol": 0.316},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=1,
        chart_bars=minutes,
        chart_fresh=True,
    )
    engine.start()
    client = TestClient(create_app(engine))
    day = client.get("/api/stock/AAPL").json()["chart"]
    assert day["view"] == "day" and day["style"] == "candle" and day["days"] == 126
    assert day["bands"] is None
    ids = [v["id"] for v in day["views"]]
    assert ids[0] == "intraday" and "60min" in ids and "week" in ids
    intra = client.get("/api/stock/AAPL?chart=intraday").json()["chart"]
    assert intra["status"] == "ok" and intra["style"] == "line"
    assert intra["bands"]["low1"] < 188 < intra["bands"]["high1"]
    prior = [b["close"] for b in daily if b["date"] < "2026-10-02"]
    assert prior and intra["prev_close"] == pytest.approx(prior[-1])
    assert intra["bars"][0]["volume"] == 1000
    assert intra["bars"][0]["avg"] == pytest.approx(188.5)
    assert intra["bars"][1]["avg"] == pytest.approx((188.5 * 1000 + 190 * 2000) / 3000)
    assert "每分钟" in intra["range_zh"] and "1 min" not in intra["range_zh"]
    assert "1 min" in intra["source_zh"] and "1 D" in intra["source_zh"]
    hour = client.get("/api/stock/AAPL?chart=60min").json()["chart"]
    assert hour["bar_size"] == "1 hour"
    assert "每小时" in hour["range_zh"] and "1 hour" not in hour["range_zh"]
    assert "1 hour" in hour["source_zh"]
    assert "不会改用其他数据源" not in (intra["message"] or "")
    missing = client.get("/api/stock/AAPL?chart=15min").json()["chart"]
    assert missing["view"] == "15min" and missing["style"] == "candle"
    assert missing["bars"] == [] and missing["status"] == "loading"
    assert missing["bands"] is None
    assert "15分" in missing["message"]
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 191.0, "close": 188.0},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=1,
        chart_bars=[],
        chart_fresh=False,
        chart_error="IB 354：Requested market data is not subscribed",
    )
    denied = client.get("/api/stock/AAPL?chart=intraday").json()["chart"]
    assert denied["status"] == "error"
    assert "354" in denied["message"] and "不会改用其他数据源" in denied["message"]
    assert denied["bars"] == []


def test_bar_size_zh_is_display_only():
    assert bar_size_zh("1 min") == "每分钟"
    assert bar_size_zh("2 mins") == "每 2 分钟"
    assert bar_size_zh("3 mins") == "每 3 分钟"
    assert bar_size_zh("5 mins") == "每 5 分钟"
    assert bar_size_zh("10 mins") == "每 10 分钟"
    assert bar_size_zh("15 mins") == "每 15 分钟"
    assert bar_size_zh("30 mins") == "每 30 分钟"
    assert bar_size_zh("1 hour") == "每小时"
    assert bar_size_zh("1 day") == "每日"
    assert bar_size_zh("1 week") == "每周"
    assert bar_size_zh("1 month") == "每月"
    # 请求参数和缓存键仍是英文。
    assert spec_for("1min").bar_size == "1 min" and spec_for("1min").key(1) == "1 min|5 D|1"
    from ibkr_engine.chart_math import MAX_BARS_OUT
    assert MAX_BARS_OUT >= 7200
    assert spec_for("2min").key(1) == "2 mins|2 D|1"
    assert spec_for("60min").bar_size == "1 hour" and spec_for("60min").key(1) == "1 hour|1 M|1"
    assert spec_for("day").key(1) == "1 day|1 Y|1"
    assert spec_for("季") is spec_for("quarter") and spec_for("年k") is spec_for("year")
    assert [s.id for s in CHART_SPECS] == [
        "intraday", "d5", "day", "week", "month", "quarter", "year",
        "1min", "2min", "3min", "5min", "10min", "15min", "30min", "60min",
    ]


def _months():
    return [
        {"date": "2024-03-29", "open": 12, "high": 14, "low": 11, "close": 13, "volume": 120},
        {"date": "2024-01-31", "open": 10, "high": 12, "low": 9, "close": 11, "volume": 100},
        {"date": "2024-02-29", "open": 11, "high": 13, "low": 10, "close": 12, "volume": 110},
        {"date": "2024-04-30", "open": 13, "high": 15, "low": 12, "close": 10, "volume": 90},
        {"date": "2025-01-31", "open": 20, "high": 22, "low": 19, "close": 21, "volume": 200},
        {"date": "2024-06-01", "open": 1, "high": 1, "low": 1, "close": None, "volume": 1},
    ]


def test_quarter_and_year_rollup_real_months_and_skip_gaps():
    months = _months()
    quarter = rollup_bars(months, "quarter")
    assert [row["date"] for row in quarter] == ["2024-03-29", "2024-04-30", "2025-01-31"]
    assert quarter[0]["open"] == 10 and quarter[0]["high"] == 14 and quarter[0]["low"] == 9
    assert quarter[0]["close"] == 13 and quarter[0]["volume"] == 330
    assert quarter[1]["close"] == 10 and quarter[1]["volume"] == 90
    # 2024 年缺了三季，不补空季。
    assert len(quarter) == 3
    year = rollup_bars(months, "year")
    assert [row["date"] for row in year] == ["2024-04-30", "2025-01-31"]
    assert year[0]["open"] == 10 and year[0]["high"] == 15 and year[0]["low"] == 9
    assert year[0]["close"] == 10 and year[0]["volume"] == 420
    assert rollup_bars([], "quarter") == []
    assert rollup_bars([{"date": "2024-01-31", "close": None}], "year") == []
    assert prepare_series([], spec_for("quarter")) == []
    assert prepare_series([{"date": "", "close": 1}], spec_for("year")) == []
    series = prepare_series(months, spec_for("quarter"))
    assert series[0]["volume"] == 330 * 100
    assert series[0]["ma5"] is None


def test_feed_quarter_requests_monthly_bars_and_year_reuses_them(tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.ib.detail_feed.us_session_open", lambda *a, **k: False)
    wall = {"t": 1_700_000_000.0}
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: wall["t"])
    feed.want("AAPL", con_id=1, now=0.0, chart="quarter")
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    hist = rec.hist_calls()
    assert len(hist) == 1
    assert hist[0][3:8] == ("20 Y", "1 month", "TRADES", 1, FORMAT_DATE_DAILY)
    req = hist[0][0]
    for row in _months():
        if row["close"] is None:
            continue
        assert feed.on_hist_bar(
            req,
            SimpleNamespace(date=row["date"].replace("-", ""), open=row["open"], high=row["high"], low=row["low"], close=row["close"], volume=row["volume"]),
        )
    feed.on_hist_end(req)
    st = feed.state("AAPL", now=1.0)
    assert st["chart_view"] == "quarter"
    assert len(st["chart_bars"]) == 5
    feed.want("AAPL", con_id=1, now=1.0, chart="year")
    feed.pump(rec.send, rec.next_req, rec.contract, now=1.0)
    assert [call[4] for call in rec.hist_calls()] == ["1 month"]
    again = feed.state("AAPL", now=1.0)
    assert again["chart_view"] == "year" and len(again["chart_bars"]) == 5


def test_api_quarter_uses_months_and_empty_history_stays_empty(engine, fake):
    from dataclasses import replace

    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    daily = fake_daily_bars(150.0)
    months = [row for row in _months() if row["close"] is not None]
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 21.0, "close": 20.0},
        md_type=1,
        chart_view="quarter",
        chart_use_rth=1,
        chart_bars=months,
        chart_fresh=True,
    )
    engine.start()
    client = TestClient(create_app(engine))
    quarter = client.get("/api/stock/AAPL?chart=quarter").json()["chart"]
    assert quarter["view"] == "quarter" and quarter["style"] == "candle" and quarter["status"] == "ok"
    assert quarter["bar_size"] == "1 month" and quarter["duration"] == "20 Y"
    assert [row["date"] for row in quarter["bars"]] == ["2024-03-29", "2024-04-30", "2025-01-31"]
    assert quarter["bars"][0]["open"] == 10 and quarter["bars"][0]["close"] == 13
    assert quarter["bars"][0]["volume"] == 330 * 100
    assert "由月 K 合并" in quarter["range_zh"]
    assert "不补 K 线" in quarter["source_zh"]
    assert len(quarter["bars"]) != 126
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 21.0, "close": 20.0},
        md_type=1,
        chart_view="year",
        chart_use_rth=1,
        chart_bars=months,
        chart_fresh=True,
    )
    year = client.get("/api/stock/AAPL?chart=year").json()["chart"]
    assert year["view"] == "year" and year["bars"][0]["date"] == "2024-04-30"
    assert year["bars"][0]["open"] == 10 and year["bars"][0]["close"] == 10
    assert year["bars"][0]["high"] == 15 and year["bars"][0]["low"] == 9
    assert year["bars"][0]["volume"] == 420 * 100
    assert year["bars"][1]["date"] == "2025-01-31" and year["bars"][1]["close"] == 21
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 21.0, "close": 20.0},
        md_type=1,
        chart_view="quarter",
        chart_use_rth=1,
        chart_bars=[],
        chart_fresh=False,
        chart_loading=True,
    )
    empty = client.get("/api/stock/AAPL?chart=quarter").json()["chart"]
    assert empty["view"] == "quarter" and empty["style"] == "candle"
    assert empty["bars"] == [] and empty["days"] == 0
    ids = [item["id"] for item in empty["views"]]
    assert ids.index("month") < ids.index("quarter") < ids.index("year") < ids.index("1min")


def test_minute_bars_keep_session_avg_for_line_drawing():
    rows = [
        {"date": "2026-10-02", "time": "09:30", "ts": "2026-10-02 09:30", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100, "wap": 10.2},
        {"date": "2026-10-02", "time": "09:31", "ts": "2026-10-02 09:31", "open": 10.5, "high": 12, "low": 10, "close": 11, "volume": 300, "wap": 11},
    ]
    series = prepare_series(rows, spec_for("5min"))
    assert spec_for("5min").style == "candle"
    assert series[0]["avg"] == pytest.approx(10.2)
    assert series[1]["avg"] == pytest.approx((10.2 * 100 + 11 * 300) / 400)
    # 蜡烛图的涨跌仍相对上一根，不改成相对昨收。
    assert series[0]["ref"] is None
    assert series[1]["chg"] == pytest.approx(11 - 10.5)


def test_live_intraday_bar_patches_this_minute_and_appends_the_next():
    from ibkr_engine.stock_detail import live_intraday_bar

    series = [
        {
            "date": "2026-10-05",
            "time": "10:00",
            "close": 10.0,
            "high": 11.0,
            "low": 9.0,
            "ref": 10.0,
            "session_date": "2026-10-05",
        }
    ]
    bar = live_intraday_bar(series, 12.0, datetime(2026, 10, 5, 10, 0, tzinfo=ET))
    assert bar is not None and bar["append"] is False
    assert bar["close"] == 12.0 and bar["high"] == 12.0 and bar["low"] == 9.0
    assert bar["chg"] == pytest.approx(2.0)
    assert series[0]["close"] == 10.0
    nxt = live_intraday_bar(series, 12.5, datetime(2026, 10, 5, 10, 1, tzinfo=ET))
    assert nxt is not None and nxt["append"] is True and nxt["time"] == "10:01" and nxt["close"] == 12.5
    assert live_intraday_bar(series, 12.0, datetime(2026, 10, 6, 10, 0, tzinfo=ET)) is None


def test_chart_assets_keep_font_size_and_css_variables():
    css = (WEB / "static" / "stock-detail.css").read_text(encoding="utf-8")
    import re

    sizes = [int(x) for x in re.findall(r"font-size:\s*(\d+)px", css)]
    assert sizes and min(sizes) >= 13
    assert "var(--green)" in css and "var(--red)" in css
    assert "--chart-up" in css and "--chart-down" in css
    js = (WEB / "static" / "stock-detail.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "stock-detail-chart.js").read_text(encoding="utf-8")
    assert "分时" in js or "intraday" in js
    assert "data-view" in js and "均价" in js and "昨收" in js
    assert "只看盘中" in js
    assert "ibkr-detail-rth-only" in js
    assert "rthOnly: false" in js
    assert "ibkr-detail-min-style" in js
    assert 'data-min-style="line"' in js and 'data-min-style="candle"' in js
    assert "折线" in js and "K线" in js
    assert "ResizeObserver" in js and "function resizeChart" in js
    assert "20min" not in js and "20分" not in js
    # 四段底色在 chartSvg 里先画，分钟折线和 K 线走同一条路径。
    assert "if (hasSession) pushSessionBands" in js
    assert "sd-quote-bar" in js and "ext_session_zh" in js
    node = shutil.which("node")
    if node:
        subprocess.run([node, "--check", str(WEB / "static" / "stock-detail.js")], check=True)
    assert "localStorage.getItem(RTH_ONLY_KEY) === \"1\"" in js
    assert "sd-band-ovn" in css and "sd-band-ext" in css
    # #152 最新价：横虚线、圆点、轴上药丸。分时有昨收时右侧是涨跌幅。
    assert "POLL_MS" not in js
    assert "POLL_LOADING_MS" in js
    assert "function applyPush" in js and "function applyLiveBar" in js
    assert "STREAM_DOWN_MS" in js
    assert "sd-last-line" in js and "sd-last-dot" in js and "sd-last-pill" in js
    assert "function signedPct" in js and "data-plotl" in js
    assert "sd-last-line" in css and "--chart-last-pill" in css and "--chart-last-ink" in css
    assert "最新价" not in js and "行情截止" not in js and "报价" not in js
    node = shutil.which("node")
    if node:
        script = r"""
const fs = require("fs");
const vm = require("vm");
const window = {
  document: {
    readyState: "loading",
    hidden: false,
    addEventListener: function () {},
    getElementById: function () { return null; },
    createElement: function () { return { innerHTML: "", firstElementChild: null }; },
  },
  location: { hash: "" },
  addEventListener: function () {},
  setTimeout: function () { return 1; },
  clearTimeout: function () {},
  localStorage: { getItem: function () { return null; }, setItem: function () {} },
  sessionStorage: { getItem: function () { return null; }, setItem: function () {} },
};
window.window = window;
const ctx = vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const chart = { view: "intraday", bars: [{ date: "2026-10-03", time: "12:00", close: 100, high: 102, low: 99 }] };
if (!ctx.StockDetail.applyLiveBar(chart, { date: "2026-10-03", time: "12:00", close: 110, high: 110, low: 99, chg: 10, chg_pct: 0.1 })) {
  throw new Error("patch");
}
if (chart.bars[0].close !== 110 || chart.bars[0].high !== 110) throw new Error("close " + chart.bars[0].close);
if (ctx.StockDetail.applyLiveBar(chart, { date: "2026-10-03", time: "12:01", close: 1, high: 1, low: 1 })) {
  throw new Error("wrong minute");
}
if (chart.bars[0].close !== 110) throw new Error("clobbered");
if (!ctx.StockDetail.applyLiveBar(chart, { date: "2026-10-03", time: "12:01", close: 111, high: 111, low: 111, append: true })) {
  throw new Error("append");
}
if (chart.bars.length !== 2 || chart.bars[1].time !== "12:01" || chart.bars[1].close !== 111) throw new Error("new bar");
if (chart.bars[1].append) throw new Error("flag leaked");
"""
        subprocess.run([node, "-e", script, str(WEB / "static" / "stock-detail.js")], check=True)


def test_extended_chart_requests_smart_then_overnight(tmp_path):
    """ADR-0034 四时段：SMART 完成后按 validExchanges 串行补拉只读 EARLY 历史轨；绝不发 EARLY 合约/实时流/OVERNIGHT。"""
    wall = {"t": 1_797_747_000.0}  # 2026-12-20 周日（24/7·周末）
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: wall["t"])
    feed.want("ANT", con_id=943990769, now=0.0, chart="1min", use_rth=0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    hist = rec.hist_calls()
    assert len(hist) == 1
    assert hist[0][3:8] == ("5 D", "1 min", "TRADES", 0, FORMAT_DATE_INTRADAY)
    assert hist[0][1].exchange == "SMART"
    smart_req = hist[0][0]
    contract_req = next(c[1][0] for c in rec.calls if c[0] == "reqContractDetails")
    details = SimpleNamespace(
        contract=SimpleNamespace(conId=943990769, symbol="ANT", currency="USD", primaryExchange="NASDAQ", exchange="SMART"),
        longName="Anthropic", industry="", category="", subcategory="", stockType="COMMON",
        timeZoneId="US/Eastern", minTick=0.01, tradingHours="", validExchanges="SMART,NASDAQ,EARLY",
    )
    feed.on_contract_details(contract_req, details)
    feed.on_contract_end(contract_req)
    feed.on_hist_bar(smart_req, SimpleNamespace(date="1797641940", open=153.8, high=154.0, low=153.7, close=153.91, volume=14302, wap=153.85))
    feed.on_hist_end(smart_req)
    # 跨轨间隔 < 1s 时不并发发 EARLY，满 1s 后串行补拉 EARLY；且绝不发 reqContractDetails(EARLY)/reqMktData(EARLY)/OVERNIGHT
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.5)
    assert len(rec.hist_calls()) == 1
    feed.pump(rec.send, rec.next_req, rec.contract, now=1.2)
    hist2 = rec.hist_calls()
    assert len(hist2) == 2 and hist2[1][1].exchange == "EARLY"
    assert hist2[1][1].primaryExchange == "NASDAQ" and hist2[1][1].conId == 943990769
    assert all(c[1][1].exchange == "SMART" for c in rec.calls if c[0] == "reqContractDetails")
    assert all(c[1][1].exchange == "SMART" for c in rec.calls if c[0] == "reqMktData")
    early_req = hist2[1][0]
    feed.on_hist_bar(early_req, SimpleNamespace(date="1797747420", open=153.0, high=153.1, low=152.9, close=153.0, volume=395, wap=153.0))
    feed.on_hist_end(early_req)
    st = feed.state("ANT", now=2.0)
    assert st["chart_bars"] and st["chart_bars"][0]["close"] == 153.91
    assert st["chart_overnight_bars"] and st["chart_overnight_bars"][0]["close"] == 153.0
    assert st["chart_overnight_source"] == "early" and st["chart_overnight_fetched_at"]
    assert st["chart_error"] == "" and st["chart_overnight_error"] == "" and st["chart_overnight_loading"] is False


def test_early_rail_filters_guards_empty_clear_and_benign_hints(tmp_path):
    """validExchanges 过滤、200/162 无数据隔离不污染 SMART、空回包清旧柱、配额预留与结构化 hint/alarm 区分。"""
    from ibkr_engine.ib.detail_feed import HIST_EARLY_RESERVE, HIST_WINDOW_MAX, is_early_benign_detail_error

    wall = {"t": 1_797_747_000.0}
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: wall["t"])
    # 1) 不含 EARLY 的标的（VWRA）跳过 EARLY
    feed.want("VWRA", con_id=101, now=0.0, chart="1min", use_rth=0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    c_req = next(c[1][0] for c in rec.calls if c[0] == "reqContractDetails")
    feed.on_contract_details(c_req, SimpleNamespace(contract=SimpleNamespace(conId=101, symbol="VWRA", currency="USD", primaryExchange="LSEETF", exchange="SMART"), longName="VWRA", industry="", category="", subcategory="", stockType="ETF", timeZoneId="US/Eastern", minTick=0.01, tradingHours="", validExchanges="SMART,LSEETF"))
    feed.on_contract_end(c_req)
    smart_r = rec.hist_calls()[0][0]
    feed.on_hist_bar(smart_r, SimpleNamespace(date="1797641940", open=10, high=10, low=10, close=10, volume=100))
    feed.on_hist_end(smart_r)
    feed.pump(rec.send, rec.next_req, rec.contract, now=5.0)
    assert len(rec.hist_calls()) == 1

    # 2) KO 返回 162 无数据 / 200 时仅清空/退避 |early，绝不污染 SMART 与 no_sec_def_at
    feed.want("KO", con_id=202, now=10.0, chart="1min", use_rth=0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=10.0)
    ko_smart = rec.hist_calls()[-1][0]
    feed.on_hist_bar(ko_smart, SimpleNamespace(date="1797641940", open=60, high=60, low=60, close=60, volume=50))
    feed.on_hist_end(ko_smart)
    feed.pump(rec.send, rec.next_req, rec.contract, now=12.0)
    ko_early = rec.hist_calls()[-1][0]
    assert rec.hist_calls()[-1][1].exchange == "EARLY"
    # 先喂一根旧柱再模拟 162 无数据 -> 必须清空旧 |early 柱且不写 no_sec_def_at
    st_ko = feed._syms["KO"]
    st_ko.extras["1 min|5 D|0|early"].bars = [{"date": "2026-12-19", "time": "10:00", "ts": "2026-12-19 10:00", "close": 61.0}]
    handled, lbl = feed.on_error_with_label(ko_early, 162, "历史市场数据查询未返回数据：KO@EARLY Trades")
    assert handled and is_early_benign_detail_error(lbl, 162, "历史市场数据查询未返回数据：KO@EARLY Trades") is True
    assert is_early_benign_detail_error(lbl, 162, "no market data permissions") is False
    assert is_early_benign_detail_error(lbl, 162, "pacing violation") is False
    assert st_ko.extras["1 min|5 D|0|early"].bars == [] and st_ko.no_sec_def_at == 0.0 and st_ko.bars_retry_at == 0.0
    # 空回包同样清空残留旧 |early 柱
    st_ko.extras["1 min|5 D|0|early"].bars = [{"date": "2026-12-19", "time": "10:01", "ts": "2026-12-19 10:01", "close": 62.0}]
    st_ko.extras["1 min|5 D|0|early"].retry_at = 0.0
    st_ko.extras["1 min|5 D|0|early"].bars_at = 0.0
    feed.pump(rec.send, rec.next_req, rec.contract, now=40.0)
    ko_early2 = rec.hist_calls()[-1][0]
    feed.on_hist_end(ko_early2)
    assert st_ko.extras["1 min|5 D|0|early"].bars == [] and st_ko.extras["1 min|5 D|0|early"].error == ""

    # 3) _symbol_hist_busy 覆盖 iv_bars_req 且全局历史配额预留 HIST_EARLY_RESERVE 给主轨
    st_ko.iv_bars_req = 999
    assert feed._symbol_hist_busy(st_ko) is True
    st_ko.iv_bars_req = None
    feed._hist_sent.clear()
    for _ in range(HIST_WINDOW_MAX - HIST_EARLY_RESERVE):
        feed._hist_sent.append(45.0)
    assert feed._extra_wait_locked(st_ko, st_ko.extras["1 min|5 D|0|early"], 70.0) > 0
    assert feed._extra_wait_locked(st_ko, st_ko.extras["1 min|5 D|0"], 70.0) == 0


def test_old_minute_cache_without_stamp_rev_is_dropped(tmp_path, monkeypatch):
    """formatDate=1 落盘的分钟线没有时区。升 intraday_stamp_rev 后不复用，日 K 和周 K 仍留着。"""
    monkeypatch.setattr("ibkr_engine.ib.detail_feed.us_session_open", lambda *a, **k: False)
    wall = 1_700_000_000.0
    dirty = {
        "date": "2026-10-05",
        "time": "06:17",
        "ts": "2026-10-05 06:17",
        "open": 10,
        "high": 10,
        "low": 10,
        "close": 10,
        "volume": 1,
    }
    payload = {
        "symbol": "AAPL",
        "bars": [{"date": "2026-10-02", "open": 1, "high": 1, "low": 1, "close": 9, "volume": 1}],
        "bars_at": wall,
        "contract": {"con_id": 1, "primary_exchange": "NASDAQ", "time_zone": "US/Eastern"},
        "contract_at": wall,
        "extras": {
            "1 min|1 D|0": {
                "bars": [dirty],
                "bars_at": wall,
                "bar_size": "1 min",
                "duration": "1 D",
                "use_rth": 0,
                "label": "分时",
            },
            "1 min|1 D|0|ovn": {
                "bars": [{**dirty, "close": 11}],
                "bars_at": wall,
                "bar_size": "1 min",
                "duration": "1 D",
                "use_rth": 0,
                "label": "分时夜盘",
            },
            "1 min|1 D|0|early": {
                "bars": [{**dirty, "close": 12}],
                "bars_at": wall,
                "bar_size": "1 min",
                "duration": "1 D",
                "use_rth": 0,
                "label": "分时24/7",
            },
            "1 week|2 Y|1": {
                "bars": [{"date": "2026-10-02", "open": 8, "high": 8, "low": 8, "close": 8, "volume": 1}],
                "bars_at": wall,
                "bar_size": "1 week",
                "duration": "2 Y",
                "use_rth": 1,
                "label": "周K",
            },
        },
    }
    (tmp_path / "AAPL.json").write_text(json.dumps(payload), encoding="utf-8")
    feed = DetailFeed(tmp_path, wall=lambda: wall + 10)
    feed.want("AAPL", con_id=1, now=0.0, chart="intraday", use_rth=0)
    rec = _Rec()
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    st = feed.state("AAPL", now=1.0)
    assert st["bars"][0]["close"] == 9
    assert st["chart_bars"] == []
    assert st["chart_overnight_bars"] == []
    assert st["chart_fresh"] is False
    minute = [c for c in rec.hist_calls() if c[4] == "1 min"]
    assert minute and minute[0][7] == FORMAT_DATE_INTRADAY
    feed.want("AAPL", con_id=1, now=1.0, chart="week")
    week = feed.state("AAPL", now=1.0)
    assert week["chart_bars"][0]["close"] == 8
    # 新版 stamp_rev 下旧 |ovn 仍必须丢弃，SMART 与新 |early 保留
    payload_new = {**payload, "intraday_stamp_rev": INTRADAY_STAMP_REV}
    (tmp_path / "TSLA.json").write_text(json.dumps({**payload_new, "symbol": "TSLA"}), encoding="utf-8")
    feed2 = DetailFeed(tmp_path, wall=lambda: wall + 10)
    feed2.want("TSLA", con_id=2, now=0.0, chart="intraday", use_rth=0)
    st_tsla = feed2.state("TSLA", now=1.0)
    feed2._load_disk_locked(feed2._get("TSLA"))
    st_tsla = feed2.state("TSLA", now=1.0)
    assert len(st_tsla["chart_bars"]) == 1
    assert len(st_tsla["chart_overnight_bars"]) == 1 and st_tsla["chart_overnight_bars"][0]["close"] == 12
    assert "1 min|1 D|0|ovn" not in feed2._get("TSLA").extras
    assert week["chart_fresh"] is True
