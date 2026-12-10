"""选股页行情订阅：打开才订，离开就退，预算之外不新开线。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from ibkr_engine.models import Quote
from ibkr_engine.picks_market import (
    PICKS_LINE_BUDGET,
    book_error_hides,
    cached_bar_close,
    cached_last_close,
    display_quote,
    plan_index_market_data,
    plan_picks_market_data,
    tape_clock,
)
from ibkr_engine.us_session import session_status
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")


def test_plan_subscribes_smart_and_unsubscribes_on_leave():
    plan = plan_picks_market_data(
        active=True,
        wanted=["nok", "AAPL", "NOK"],
        already={"AAPL"},
        owned=set(),
        keep={"AAPL"},
    )
    assert plan["exchange"] == "SMART"
    assert plan["sec_type"] == "STK"
    assert plan["subscribe"] == ["NOK"]
    assert "OVERNIGHT" not in str(plan)
    leave = plan_picks_market_data(
        active=False,
        wanted=["NOK", "MSFT"],
        already={"NOK", "MSFT"},
        owned={"NOK", "MSFT"},
        keep={"MSFT"},
    )
    assert leave["subscribe"] == []
    assert leave["cancel"] == ["NOK"]
    assert "MSFT" in leave["release"]
    assert "MSFT" not in leave["cancel"]


def test_plan_defers_past_the_line_budget():
    wanted = [f"S{i:02d}" for i in range(PICKS_LINE_BUDGET + 5)]
    plan = plan_picks_market_data(active=True, wanted=wanted, already=set(), owned=set(), keep=set(), budget=40)
    assert len(plan["subscribe"]) == 40
    assert len(plan["deferred"]) == 5
    assert plan["subscribe"][0] == "S00"
    assert "S40" in plan["deferred"]


def test_index_plan_uses_etf_proxies_and_clears_on_leave():
    on = plan_index_market_data(active=True, already=set(), owned=set(), keep=set())
    assert on["subscribe"] == ["DIA", "QQQ", "SPY"]
    assert on["exchange"] == "SMART"
    off = plan_index_market_data(active=False, already={"DIA"}, owned={"DIA", "QQQ"}, keep={"DIA"})
    assert off["subscribe"] == []
    assert off["cancel"] == ["QQQ"]
    assert "DIA" in off["release"]


def test_display_quote_premarket_uses_previous_close_and_labels_session():
    session = session_status(datetime(2026, 10, 8, 8, 0, tzinfo=ET))
    quote = Quote("NOK", 1, last=10.35, close=10.62, high=10.4, low=10.2, open=10.3, volume=12000)
    row = display_quote(
        symbol="NOK",
        quote=quote,
        overnight=None,
        session=session,
        marks={"_day": "2026-10-08", "pre": 10.35},
        bar_close=None,
        day="2026-10-08",
    )
    assert row["label"] == "盘前"
    assert row["last"] == 10.35
    assert row["prev"] == 10.62
    assert row["pct"] == pytest_approx(-2.542372)
    assert row["pre_pct"] == pytest_approx(-2.542372)
    assert row["pre_chg"] < 0
    assert row["chg"] < 0
    assert row["vol"] == 12000
    assert row["pre"] == 10.35
    assert row["post"] is None
    assert row["night"] is None


def test_display_quote_does_not_fill_session_columns_from_another_price():
    session = session_status(datetime(2026, 10, 8, 8, 0, tzinfo=ET))
    quote = Quote("NOK", 1, last=171.09, close=170.0)
    row = display_quote(
        symbol="NOK",
        quote=quote,
        overnight=None,
        session=session,
        marks={},
        bar_close=None,
        day="2026-10-08",
    )
    assert row["pre"] is None
    assert row["post"] is None
    assert row["night"] is None
    assert row["label"] == "收盘"
    assert row["last"] == 170.0
    assert "盘中" not in (row["pre_label"] or "")


def test_display_quote_drops_previous_day_post():
    session = session_status(datetime(2026, 10, 8, 8, 0, tzinfo=ET))
    row = display_quote(
        symbol="SPCX",
        quote=None,
        overnight=None,
        session=session,
        marks={"_day": "2026-10-07", "post": 171.09},
        bar_close=166,
        day="2026-10-08",
    )
    assert row["post"] is None
    assert row["last"] == 166
    assert row["label"] == "收盘"


def test_post_and_night_changes_use_rth_close():
    session = session_status(datetime(2026, 10, 8, 18, 0, tzinfo=ET))
    quote = Quote("NOK", 1, last=101, close=90)
    row = display_quote(
        symbol="NOK",
        quote=quote,
        overnight=None,
        session=session,
        marks={"_day": "2026-10-08", "rth": 100, "post": 101, "overnight": 102},
        bar_close=None,
        day="2026-10-08",
    )
    assert row["label"] == "盘后"
    assert row["post"] == 101
    assert row["post_chg"] == pytest_approx(1)
    assert row["post_pct"] == pytest_approx(1)
    assert row["night_chg"] == pytest_approx(2)
    assert row["pre"] is None
    assert row["pre_pct"] is None


def test_regular_session_keeps_today_premarket_instead_of_previous_close():
    session = session_status(datetime(2026, 10, 8, 10, 0, tzinfo=ET))
    quote = Quote("NVDA", 1, last=131.2, close=128.4)
    row = display_quote(
        symbol="NVDA",
        quote=quote,
        overnight=None,
        session=session,
        marks={"_day": "2026-10-08", "pre": 131.2},
        bar_close=None,
        day="2026-10-08",
    )
    assert session["kind"] == "rth"
    assert row["label"] == "盘前"
    assert row["last"] == 131.2
    assert row["pct"] == pytest_approx((131.2 - 128.4) / 128.4 * 100)
    assert row["pre"] == 131.2
    assert row["rth"] is None


def test_display_quote_change_uses_prior_close_not_today_bar():
    session = session_status(datetime(2026, 10, 8, 10, 0, tzinfo=ET))
    row = display_quote(
        symbol="SPY",
        quote=None,
        overnight=None,
        session=session,
        marks={"_day": "2026-10-08", "rth": 450.0},
        bar_close=450.2,
        prev_close=440.0,
        day="2026-10-08",
        stale=True,
    )
    assert row["last"] == 450.0
    assert row["prev"] == 440.0
    assert row["label"] == ""
    assert row["stale"] is True
    assert row["pct"] == pytest_approx((450.0 - 440.0) / 440.0 * 100)
    live = display_quote(
        symbol="SPY",
        quote=Quote("SPY", 1, last=450.0, close=440.0),
        overnight=None,
        session=session,
        marks={"_day": "2026-10-08", "rth": 450.0},
        bar_close=450.2,
        prev_close=400.0,
        day="2026-10-08",
    )
    assert live["label"] == "盘中"
    assert live["prev"] == 440.0
    assert live["stale"] is False


def test_cached_bar_close_skips_today_and_undated(tmp_path):
    import json

    from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file

    path = market_cache_file(cache_dir_for(tmp_path), "DIA")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "bars": [
                    {"close": 999},
                    {"date": "20261007", "close": 400},
                    {"date": "2026-10-08", "close": 450.2},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert cached_last_close(tmp_path, "DIA") == 450.2
    assert cached_bar_close(tmp_path, "DIA", "2026-10-08") == 400
    assert cached_bar_close(tmp_path, "DIA") is None
    only = market_cache_file(cache_dir_for(tmp_path), "QQQ")
    only.write_text(json.dumps({"bars": [{"date": "2026-10-08", "close": 480}]}), encoding="utf-8")
    assert cached_last_close(tmp_path, "QQQ") == 480
    assert cached_bar_close(tmp_path, "QQQ", "2026-10-08") is None


def test_display_quote_falls_back_to_bar_close():
    session = session_status(datetime(2026, 10, 8, 8, 0, tzinfo=ET))
    row = display_quote(symbol="SPCX", quote=None, overnight=None, session=session, marks={}, bar_close=166, day="2026-10-08")
    assert row["last"] == 166
    assert row["label"] == "收盘"
    assert row["pct"] is None
    assert row["chg"] is None
    assert row["prev"] is None
    assert row["pre"] is None
    assert row["pre_label"] == ""


def test_tape_clock_is_eastern_and_book_error_hides_10092():
    from datetime import timezone
    from ibkr_engine.picks_market import classify_tape_direction, tape_day_and_clock

    stamp = datetime(2026, 10, 8, 14, 30, tzinfo=timezone.utc).timestamp()
    assert tape_clock(stamp) == "10:30:00"
    assert tape_day_and_clock(stamp) == ("2026-10-08", "10:30:00")
    assert book_error_hides(10092, "")
    assert book_error_hides(10190, "")
    assert book_error_hides(1, "Deep market data is not supported")
    assert book_error_hides(1, "nope") is False
    assert classify_tape_direction(100.5, bid=100.4, ask=100.5, allow_quote=True, realtime=True) == "B"
    assert classify_tape_direction(100.4, bid=100.4, ask=100.5, allow_quote=True, realtime=True) == "S"
    assert classify_tape_direction(100.5, bid=100.4, ask=100.5, allow_quote=True, realtime=False) == "N"


def pytest_approx(value):
    import pytest

    return pytest.approx(value, rel=1e-4)


def test_presence_subscribes_then_clears(engine, fake):
    engine.start()
    client = TestClient(create_app(engine))
    on = client.post("/api/picks/presence", json={"active": True, "symbols": ["nok", "AAPL"], "indices": True, "book": "NOK"})
    assert on.status_code == 200
    body = on.json()
    assert body["active"] is True
    assert body["symbols"] == ["NOK", "AAPL"]
    assert fake.desk_md_calls[-1]["active"] is True
    assert fake.desk_md_calls[-1]["exchange"] == "SMART"
    assert fake.desk_md_calls[-1]["symbols"] == ["NOK", "AAPL"]
    assert fake.desk_md_calls[-1]["indices"] is True
    assert body["book"]["available"] is False
    quotes = client.get("/api/picks/quotes").json()
    assert [row["key"] for row in quotes["indices"]] == ["DIA", "QQQ", "SPY"]
    extra_q = client.get("/api/picks/quotes?symbols=CRWV").json()
    assert [row["symbol"] for row in extra_q["rows"]] == ["NOK", "AAPL", "CRWV"]
    off = client.post("/api/picks/presence", json={"active": False, "symbols": ["NOK"], "indices": False, "book": ""})
    assert off.json()["active"] is False
    assert fake.desk_md_calls[-1]["active"] is False
    assert fake.desk_md_calls[-1]["symbols"] == []


def test_tape_midpoint_neutral_bbo_freshness_and_persistent_flow(cfg):
    from datetime import timedelta, timezone
    from types import SimpleNamespace
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.models import Quote
    from ibkr_engine.picks_market import classify_tape_direction

    # 1) 新鲜双边报价内严格落入价差中点归 N（不沿用 prev_dir）；过期或锁盘才回退 tick-rule
    assert classify_tape_direction(100.05, bid=100.00, ask=100.10, allow_quote=True, realtime=True, prev_price=100.02, prev_dir="B") == "N"
    assert classify_tape_direction(100.05, bid=100.00, ask=100.10, allow_quote=False, realtime=True, prev_price=100.02, prev_dir="B") == "B"
    assert classify_tape_direction(100.05, bid=100.05, ask=100.05, allow_quote=True, realtime=True, prev_price=100.02, prev_dir="B") == "B"

    # 2) 独立 _bbo_ts 不被 _on_tape 刷鲜 + 超过 60 笔仍持续累计 + 切股返回保留累计并标 has_gap
    broker = IbapiBroker(cfg)
    broker._mkt_data_type = 1
    broker._book_symbol = "NVDA"
    broker._book_tape_req = 101
    broker._book_tape_gen = 1
    broker._book_tape_reqs[101] = (1, "NVDA", False)
    stale_ts = datetime.now(timezone.utc) - timedelta(seconds=60)
    broker._quotes["NVDA"] = Quote(symbol="NVDA", con_id=1, last=140.0, bid=139.9, ask=140.1, market_data_type=1, ts=stale_ts)
    broker._bbo_ts = {"NVDA": stale_ts}
    t0 = int(datetime(2026, 12, 10, 15, 0, 0, tzinfo=timezone.utc).timestamp())
    attrib = SimpleNamespace(unreported=False, pastLimit=False)

    # 60 秒旧 BBO 收到一笔成交后，仍不应把 BBO 判定为新鲜
    broker._on_tape(101, 140.05, 100.0, "ISLAND", t0, attrib=attrib)
    _rt, _b, _a, fresh_after = broker._tape_realtime_and_bbo_locked("NVDA")
    assert fresh_after is False

    # 刷新真实 BBO 时间戳后连续注入 64 笔（总 65 笔，超过 _book_ticks 60 笔上限）
    broker._bbo_ts["NVDA"] = datetime.now(timezone.utc)
    for i in range(64):
        px = 140.10 if i % 2 == 0 else 140.00
        broker._on_tape(101, px, 10.0, "ISLAND", t0 + i + 1, attrib=attrib)
    view1 = broker.book_view("NVDA")
    assert len(view1["ticks"]) == 60
    assert view1["flow"] is not None
    assert view1["flow"]["count"] == 65
    assert view1["flow"]["has_gap"] is False

    # 切股取消再切回：保留既有累计并标 has_gap=True
    broker._cancel_book(100.0)
    broker._book_symbol = "NVDA"
    broker._book_tape_req = 102
    broker._book_tape_gen += 1
    broker._book_tape_reqs[102] = (broker._book_tape_gen, "NVDA", False)
    broker._on_tape(102, 140.10, 10.0, "ISLAND", t0 + 100, attrib=attrib)
    view2 = broker.book_view("NVDA")
    assert view2["flow"]["count"] == 66
    assert view2["flow"]["has_gap"] is True

    # 再次切回推送历史逐笔时，已累计过的历史时间戳不得重复计入 flow，仅增量新时间戳累加
    broker._book_tape_req = 103
    broker._book_tape_reqs[103] = (broker._book_tape_gen, "NVDA", True)
    broker._on_tape_hist(
        103,
        [
            SimpleNamespace(time=t0 + 100, price=140.10, size=10.0, exchange="ISLAND", specialConditions="", tickAttribLast=attrib),
            SimpleNamespace(time=t0 + 105, price=140.15, size=20.0, exchange="ISLAND", specialConditions="", tickAttribLast=attrib),
        ],
        done=True,
    )
    view3 = broker.book_view("NVDA")
    assert view3["flow"]["count"] == 67



def test_presence_multitab_leases_merge_without_evicting_other_tab_book(engine, fake):
    engine.start()
    client = TestClient(create_app(engine))
    r1 = client.post(
        "/api/picks/presence",
        json={"active": True, "symbols": ["NVDA", "TSM"], "indices": True, "book": "TSM", "tab_id": "tab-a"},
    )
    assert r1.status_code == 200
    assert fake.desk_md_calls[-1]["book"] == "TSM"

    # 另一标签页（如持仓页）book 为空、股票列表不同，不应冲掉 tab-a 的行情线和 TSM 逐笔订阅
    r2 = client.post(
        "/api/picks/presence",
        json={"active": True, "symbols": ["CRWV", "AAPL"], "indices": False, "book": "", "tab_id": "tab-b"},
    )
    assert r2.status_code == 200
    last = fake.desk_md_calls[-1]
    assert last["active"] is True
    assert last["indices"] is True
    assert last["book"] == "TSM"
    assert set(last["symbols"]) == {"NVDA", "TSM", "CRWV", "AAPL"}

    # tab-b 关闭释放后，tab-a 的 TSM 逐笔与行情仍保留；tab-a 关闭后全部释放
    r3 = client.post(
        "/api/picks/presence",
        json={"active": False, "symbols": [], "indices": False, "book": "", "tab_id": "tab-b"},
    )
    assert r3.status_code == 200
    assert fake.desk_md_calls[-1]["book"] == "TSM"
    assert set(fake.desk_md_calls[-1]["symbols"]) == {"NVDA", "TSM"}

    r4 = client.post(
        "/api/picks/presence",
        json={"active": False, "symbols": [], "indices": False, "book": "", "tab_id": "tab-a"},
    )
    assert r4.status_code == 200
    assert fake.desk_md_calls[-1]["active"] is False
    assert fake.desk_md_calls[-1]["book"] == ""
    assert fake.desk_md_calls[-1]["symbols"] == []

