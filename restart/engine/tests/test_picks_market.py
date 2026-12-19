"""选股页行情订阅：打开才订，离开就退，预算之外不新开线。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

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
        bar_date="2026-10-07",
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
    row = display_quote(
        symbol="SPCX",
        quote=None,
        overnight=None,
        session=session,
        marks={},
        bar_close=166,
        bar_date="2026-10-07",
        day="2026-10-08",
    )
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
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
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
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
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


def test_e2e_replay_net_single_post_tick_and_stale_daily_cache_blocked(tmp_path):
    """验收回放 1：NET 18:07 单笔带 45 成交即刻显 327.23 盘后；同价连打推时间戳；过期 6 日 K 在线显 None、离线灰显真实日期。"""
    import json
    from datetime import timezone
    from types import SimpleNamespace

    from ibkr_engine.config import load_config
    from ibkr_engine.constants import TICK_LAST, TICK_LAST_TIMESTAMP
    from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.us_session import equity_trade_date

    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    broker = IbapiBroker(cfg)
    broker._connected = True
    broker._req_symbols[201] = "NET"

    # 1) 订阅后收到 IB 单笔 4 (327.23) + 45 (18:07 ET)，绝不吞首笔
    ts_1807 = int(datetime(2026, 12, 10, 18, 7, 0, tzinfo=ET).timestamp())
    broker._on_tick(201, TICK_LAST, 327.23)
    broker._on_tick_string(201, TICK_LAST_TIMESTAMP, str(ts_1807))

    # 2) 同价连打时 IB 只推 45 (18:09 ET)，必须推进 last_ts 而不卡住
    ts_1809 = int(datetime(2026, 12, 10, 18, 9, 0, tzinfo=ET).timestamp())
    broker._on_tick_string(201, TICK_LAST_TIMESTAMP, str(ts_1809))

    q_net = next(q for q in broker.quotes() if q.symbol == "NET")
    assert q_net.last == 327.23
    assert q_net.last_ts == ts_1809

    moment = datetime(2026, 12, 10, 18, 10, tzinfo=ET)
    sess = session_status(moment)
    day = equity_trade_date(moment).isoformat()
    row_net = display_quote(
        symbol="NET",
        quote=q_net,
        overnight=None,
        session=sess,
        marks=broker.session_marks().get("NET"),
        marks_detail=broker.session_marks_detail().get("NET"),
        bar_close=349.60,
        bar_date="2026-12-09",
        day=day,
        prev_close=349.60,
    )
    assert row_net["last"] == 327.23
    assert row_net["label"] == "盘后"
    assert row_net["post"] == 327.23
    assert row_net["last_ts"] == ts_1809
    assert row_net["price_source"] == "session"

    # 3) 仅剩 6 天前 2026-12-04 日 K（无实时成交、无 IB close），即使 prev_close 有旧值也绝不绕回 last
    stale_path = market_cache_file(cache_dir_for(tmp_path), "OLDX")
    stale_path.parent.mkdir(parents=True, exist_ok=True)
    stale_path.write_text(json.dumps({"bars": [{"date": "2026-12-04", "close": 100.0}]}), encoding="utf-8")

    row_online = display_quote(
        symbol="OLDX",
        quote=None,
        overnight=None,
        session=sess,
        marks={},
        bar_close=100.0,
        bar_date="2026-12-04",
        prev_close=100.0,
        day=day,
        stale=False,
    )
    assert row_online["last"] is None
    assert row_online["chg"] is None and row_online["pct"] is None
    assert row_online["price_source"] == "none"

    row_offline = display_quote(
        symbol="OLDX",
        quote=None,
        overnight=None,
        session={**sess, "stale": True},
        marks={},
        bar_close=100.0,
        bar_date="2026-12-04",
        prev_close=100.0,
        day=day,
        stale=True,
    )
    assert row_offline["last"] == 100.0
    assert row_offline["label"] == "12-04 收盘"
    assert row_offline["price_date"] == "2026-12-04"
    assert row_offline["price_source"] == "stale_cache"
    assert row_offline["chg"] is None and row_offline["pct"] is None


def test_e2e_replay_cross_2000_rollover_out_of_order_and_intraday_bar_guard(tmp_path):
    """验收回放 2：21:01 夜盘写入后迟到 19:50 盘后不回滚不清空；21:30 无夜盘显 19:50 盘后且夜盘列 None；盘中不用当天未收完日 K 冒充收盘。"""
    from ibkr_engine.config import load_config
    from ibkr_engine.constants import TICK_LAST, TICK_LAST_TIMESTAMP
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.us_session import equity_trade_date

    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    broker = IbapiBroker(cfg)
    broker._connected = True
    broker._req_symbols[301] = "NVDA"
    broker._req_symbols[302] = "XYZ"

    # A) 16:00 RTH 收盘 100，21:01 夜盘成交 102，随后迟到 19:50 盘后包 90 -> 主价不回滚、新日 marks 不被清空
    ts_1600 = int(datetime(2026, 12, 10, 15, 59, 0, tzinfo=ET).timestamp())
    ts_2101 = int(datetime(2026, 12, 10, 21, 1, 0, tzinfo=ET).timestamp())
    ts_1950 = int(datetime(2026, 12, 10, 19, 50, 0, tzinfo=ET).timestamp())
    broker._on_tick(301, TICK_LAST, 100.0)
    broker._on_tick_string(301, TICK_LAST_TIMESTAMP, str(ts_1600))
    broker._on_tick(301, TICK_LAST, 102.0)
    broker._on_tick_string(301, TICK_LAST_TIMESTAMP, str(ts_2101))
    # 迟到 19:50
    broker._on_tick(301, TICK_LAST, 90.0)
    broker._on_tick_string(301, TICK_LAST_TIMESTAMP, str(ts_1950))

    q_nvda = next(q for q in broker.quotes() if q.symbol == "NVDA")
    assert q_nvda.last == 102.0
    assert q_nvda.last_ts == ts_2101
    assert broker.session_marks()["NVDA"]["_day"] == "2026-12-11"
    assert broker.session_marks()["NVDA"]["overnight"] == 102.0

    # B) XYZ 在 16:00 收 100、19:50 盘后 90，到 21:30 ET 夜盘暂无夜盘成交 -> 主价 90 盘后，night 为 None，基准用 100 (-10%)
    broker._on_tick(302, TICK_LAST, 100.0)
    broker._on_tick_string(302, TICK_LAST_TIMESTAMP, str(ts_1600))
    broker._on_tick(302, TICK_LAST, 90.0)
    broker._on_tick_string(302, TICK_LAST_TIMESTAMP, str(ts_1950))

    moment_2130 = datetime(2026, 12, 10, 21, 30, tzinfo=ET)
    sess_2130 = session_status(moment_2130)
    day_2130 = equity_trade_date(moment_2130).isoformat()
    assert day_2130 == "2026-12-11"
    q_xyz = next(q for q in broker.quotes() if q.symbol == "XYZ")
    row_xyz = display_quote(
        symbol="XYZ",
        quote=q_xyz,
        overnight=None,
        session=sess_2130,
        marks=broker.session_marks().get("XYZ"),
        marks_detail=broker.session_marks_detail().get("XYZ"),
        bar_close=100.0,
        bar_date="2026-12-10",
        completed_rth_close=100.0,
        day=day_2130,
        prev_close=105.0,
    )
    assert row_xyz["last"] == 90.0
    assert row_xyz["label"] == "盘后"
    assert row_xyz["night"] is None
    assert row_xyz["post"] == 90.0
    assert row_xyz["price_source"] in {"session", "verified_last"}
    assert row_xyz["pct"] == pytest_approx(-10.0)

    # B2) 无 completed_rth_close 传参时，仍由 prev_day/required_rth_day marks 拿到 100 作为涨跌基准，不落回 prev_close=105 (-14.29%)
    row_xyz_nobar = display_quote(
        symbol="XYZ",
        quote=q_xyz,
        overnight=None,
        session=sess_2130,
        marks=broker.session_marks().get("XYZ"),
        marks_detail=broker.session_marks_detail().get("XYZ"),
        bar_close=None,
        bar_date="",
        completed_rth_close=None,
        day=day_2130,
        prev_close=105.0,
    )
    assert row_xyz_nobar["last"] == 90.0 and row_xyz_nobar["label"] == "盘后"
    assert row_xyz_nobar["post"] == 90.0 and row_xyz_nobar["night"] is None
    assert row_xyz_nobar["pct"] == pytest_approx(-10.0)

    # B3) Dec 10 21:10 夜盘成交提示日期应是实盘日历日 2026-12-10 而非顺延贸易日 2026-12-11
    ts_2110 = int(datetime(2026, 12, 10, 21, 10, 0, tzinfo=ET).timestamp())
    broker._on_tick(301, TICK_LAST, 103.0)
    broker._on_tick_string(301, TICK_LAST_TIMESTAMP, str(ts_2110))
    row_nvda = display_quote(
        symbol="NVDA",
        quote=next(q for q in broker.quotes() if q.symbol == "NVDA"),
        overnight=None,
        session=sess_2130,
        marks=broker.session_marks().get("NVDA"),
        marks_detail=broker.session_marks_detail().get("NVDA"),
        bar_close=None,
        day=day_2130,
    )
    assert row_nvda["price_date"] == "2026-12-10"

    # D) 周六回放周五 10:00 盘中成交 100 + 已完成官方日 K 110 -> 110 收盘胜出
    sat_sess = session_status(datetime(2026, 12, 12, 10, 0, tzinfo=ET))
    ts_fri10 = int(datetime(2026, 12, 11, 10, 0, 0, tzinfo=ET).timestamp())
    row_sat = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=100.0, last_ts=ts_fri10, close=110.0),
        overnight=None,
        session=sat_sess,
        marks={},
        marks_detail={"last_verified": {"price": 100.0, "ts": ts_fri10, "day": "2026-12-11", "kind": "rth"}},
        bar_close=110.0,
        bar_date="2026-12-11",
        completed_rth_close=110.0,
        day="2026-12-11",
    )
    assert row_sat["last"] == 110.0 and row_sat["price_source"] == "bar_close"

    # D2) 18:00 post 时同时存在 10:00 盘中时段记录 100 与已完成官方日 K 110 -> 110 收盘胜出；21:30 盘后 90 基准用 110 (-18.18%)
    post_sess = session_status(datetime(2026, 12, 10, 18, 0, tzinfo=ET))
    row_post_bar = display_quote(
        symbol="AAPL",
        quote=None,
        overnight=None,
        session=post_sess,
        marks={"_day": "2026-12-10", "rth": 100.0},
        bar_close=110.0,
        bar_date="2026-12-10",
        completed_rth_close=110.0,
        day="2026-12-10",
    )
    assert row_post_bar["last"] == 110.0 and row_post_bar["price_source"] == "bar_close"
    row_night_base = display_quote(
        symbol="AAPL",
        quote=None,
        overnight=None,
        session=sess_2130,
        marks={"_day": "2026-12-10", "rth": 100.0, "post": 90.0},
        bar_close=110.0,
        bar_date="2026-12-10",
        completed_rth_close=110.0,
        day=day_2130,
    )
    assert row_night_base["last"] == 90.0 and abs(row_night_base["pct"] - (-18.181818)) < 1e-3

    # D3) 15:50 抓到的盘中未完成日 K 快照（bars_at 早于 16:00 ET）在收盘后不得冒充已完成收盘 bar_close
    import json as _json
    from ibkr_engine.ib.detail_feed import cache_dir_for as _cdf, market_cache_file as _mcf
    from ibkr_engine.picks_market import cached_close_on_date, cached_last_close_with_date

    snap_file = _mcf(_cdf(tmp_path), "INTR")
    snap_file.parent.mkdir(parents=True, exist_ok=True)
    snap_file.write_text(
        _json.dumps(
            {
                "bars": [{"date": "2026-12-09", "close": 105.0}, {"date": "2026-12-10", "close": 99.0}],
                "bars_at": datetime(2026, 12, 10, 15, 50, tzinfo=ET).timestamp(),
            }
        ),
        encoding="utf-8",
    )
    assert cached_close_on_date(tmp_path, "INTR", "2026-12-10") is None
    assert cached_last_close_with_date(tmp_path, "INTR") == (105.0, "2026-12-09")

    # D4) 15:50 快照同样不得污染 cached_bar_close 昨收或 list_metrics._read_disk 的 daily/last_close；post_pct 也须用正式收盘 110 算
    from ibkr_engine.picks_market import cached_bar_close
    from ibkr_engine.list_metrics import _read_disk as _lm_read

    assert cached_bar_close(tmp_path, "INTR", day="2026-12-11") == 105.0
    lm_disk = _lm_read(_cdf(tmp_path), "INTR")
    assert lm_disk["last_close"] == 105.0 and [r["date"] for r in lm_disk["daily"]] == ["2026-12-09"]

    row_post_move = display_quote(
        symbol="AAPL",
        quote=None,
        overnight=None,
        session=sess_2130,
        marks={"_day": "2026-12-10", "rth": 100.0, "post": 112.0},
        bar_close=110.0,
        bar_date="2026-12-10",
        completed_rth_close=110.0,
        day=day_2130,
    )
    assert abs(row_post_move["post_pct"] - 1.818181) < 1e-3

    # D5) 当天 03:00 夜盘成交 90 与 16:00 官方日 K 110 并存，18:00 post 应显 110 收盘而非 03:00 夜盘 90
    ts_0300 = int(datetime(2026, 12, 10, 3, 0, 0, tzinfo=ET).timestamp())
    row_0300 = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=90.0, last_ts=ts_0300),
        overnight=None,
        session=post_sess,
        marks={},
        marks_detail={"last_verified": {"price": 90.0, "ts": ts_0300, "day": "2026-12-10", "kind": "overnight"}},
        bar_close=110.0,
        bar_date="2026-12-10",
        completed_rth_close=110.0,
        day="2026-12-10",
    )
    assert row_0300["last"] == 110.0 and row_0300["price_source"] == "bar_close"

    # D5b) 无日 K 时，17:00 新收到有效 IB 收盘价 110 同样胜过 03:00 夜盘 90
    ts_1700 = int(datetime(2026, 12, 10, 17, 0, 0, tzinfo=ET).timestamp())
    row_0300_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=90.0, last_ts=ts_0300, close=110.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={},
        marks_detail={"last_verified": {"price": 90.0, "ts": ts_0300, "day": "2026-12-10", "kind": "overnight"}},
        bar_close=None,
        day="2026-12-10",
    )
    assert row_0300_ib["last"] == 110.0 and row_0300_ib["price_source"] == "ib_close"

    # D5c) 已校验日 K 官方收盘价 110 存在时，post_pct 基准用 110 (+9.09%) 而非盘中 rth 95 (+26.32%)
    row_post_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=120.0, close=110.0, close_ts=ts_1700),
        overnight=None,
        session=sess_2130,
        marks={"_day": "2026-12-10", "rth": 95.0, "post": 120.0},
        bar_close=110.0,
        bar_date="2026-12-10",
        day=day_2130,
    )
    assert abs(row_post_ib["post_pct"] - 9.090909) < 1e-3

    # D4b) 缺日期尾行 {"close": 99} 不得漏进 list_metrics last_close
    snap_nodate = _mcf(_cdf(tmp_path), "NODT")
    snap_nodate.write_text(
        _json.dumps({"bars": [{"date": "2026-12-09", "close": 105.0}, {"close": 99.0}]}),
        encoding="utf-8",
    )
    assert _lm_read(_cdf(tmp_path), "NODT")["last_close"] == 105.0

    # D6) 15:59 收盘前收到的昨收 IB close=100，在 16:01 post 绝不冒充当天收盘
    sess_1601 = session_status(datetime(2026, 12, 10, 16, 1, tzinfo=ET))
    ts_1559 = int(datetime(2026, 12, 10, 15, 59, 0, tzinfo=ET).timestamp())
    q_preclose = Quote("PRECL", 8, last=0.0, close=100.0, close_ts=ts_1559)
    row_preclose_on = display_quote(symbol="PRECL", quote=q_preclose, overnight=None, session=sess_1601, marks={}, bar_close=None, day="2026-12-10", stale=False)
    assert row_preclose_on["last"] is None and row_preclose_on["price_source"] == "none"

    # E) 仅存 2026-12-04 过期内存 Quote.close=100（无日 K）：在线禁止标成 12-10 收盘；离线标 12-04 收盘
    from datetime import timezone as _tz
    old_quote = Quote("OLDM", 9, last=0.0, close=100.0, ts=datetime(2026, 12, 4, 21, 0, tzinfo=_tz.utc))
    row_old_on = display_quote(
        symbol="OLDM", quote=old_quote, overnight=None, session=sess_2130, marks={}, bar_close=None, day=day_2130, stale=False
    )
    assert row_old_on["last"] is None and row_old_on["price_source"] == "none"
    row_old_off = display_quote(
        symbol="OLDM", quote=old_quote, overnight=None, session={**sess_2130, "stale": True}, marks={}, bar_close=None, day=day_2130, stale=True
    )
    assert row_old_off["last"] == 100.0 and row_old_off["price_date"] == "2026-12-04" and row_old_off["label"] == "12-04 收盘"

    # C) 盘中 10:00 不把当天未收完日 K 当收盘
    moment_1000 = datetime(2026, 12, 10, 10, 0, tzinfo=ET)
    sess_1000 = session_status(moment_1000)
    assert sess_1000["completed_rth_date"] == "2026-12-09"
    row_rth = display_quote(
        symbol="XYZ",
        quote=None,
        overnight=None,
        session=sess_1000,
        marks={},
        bar_close=95.0,
        bar_date="2026-12-10",
        day="2026-12-10",
        stale=False,
    )
    assert row_rth["last"] is None

    # D5d) 17:00 ET 收到的前日 IB close=95 不得取代今日盘中真实成交 rth=110；收到今日新高 IB close=120 时必须展示 120 收盘并按 95 算 +26.32%
    row_prior_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=0.0, close=95.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={"_day": "2026-12-10", "rth": 110.0},
        bar_close=None,
        prev_close=95.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_prior_ib["last"] == 110.0 and row_prior_ib["label"] == "盘中" and row_prior_ib["prev"] == 95.0

    row_changed_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=0.0, close=120.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={"_day": "2026-12-10", "rth": 110.0},
        marks_detail={"_day": "2026-12-10", "prev_ib_close": (95.0, ts_1700 - 3600, "2026-12-10")},
        bar_close=None,
        prev_close=95.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_changed_ib["last"] == 120.0 and row_changed_ib["label"] == "收盘" and row_changed_ib["prev"] == 95.0
    assert abs(row_changed_ib["pct"] - 26.315789) < 1e-3

    # 无日 K 盘中印记（rth=None）且 quote.close==prev_close 在全时段不得触发 None > 0 TypeError；仅 broker prev_ib_close=95 -> 120 也不自比 0%
    for hour in (8, 10, 17, 21):
        s_chk = session_status(datetime(2026, 12, 10, hour, 0, tzinfo=ET))
        r_chk = display_quote(
            symbol="EQC",
            quote=Quote("EQC", 1, last=0.0, close=95.0, close_ts=ts_1700),
            overnight=None,
            session=s_chk,
            marks={},
            bar_close=None,
            prev_close=95.0,
            day=equity_trade_date(datetime(2026, 12, 10, hour, 0, tzinfo=ET)).isoformat(),
            stale=False,
        )
        assert r_chk is not None

    row_post_pct_safe = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=120.0, close=95.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={"_day": "2026-12-10", "rth": 110.0, "post": 120.0},
        bar_close=None,
        prev_close=None,
        day="2026-12-10",
        stale=False,
    )
    assert abs(row_post_pct_safe["post_pct"] - 9.090909) < 1e-3

    row_broker_prev_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=0.0, close=120.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={"_day": "2026-12-10", "rth": 110.0},
        marks_detail={"prev_ib_close": (95.0, int(datetime(2026, 12, 9, 17, 0, tzinfo=ET).timestamp()))},
        bar_close=None,
        prev_close=80.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_broker_prev_ib["last"] == 120.0 and row_broker_prev_ib["prev"] == 95.0 and abs(row_broker_prev_ib["pct"] - 26.315789) < 1e-3

    row_today_close_bar = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=0.0, close=120.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={},
        bar_close=120.0,
        bar_date="2026-12-10",
        prev_close=95.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_today_close_bar["last"] == 120.0 and row_today_close_bar["prev"] == 95.0
    assert abs(row_today_close_bar["pct"] - 26.315789) < 1e-3

    row_today_close_ib = display_quote(
        symbol="AAPL",
        quote=Quote("AAPL", 1, last=0.0, close=120.0, close_ts=ts_1700),
        overnight=None,
        session=post_sess,
        marks={},
        bar_close=None,
        prev_close=95.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_today_close_ib["last"] == 120.0 and row_today_close_ib["prev"] == 95.0
    assert abs(row_today_close_ib["pct"] - 26.315789) < 1e-3


def test_post_close_tick_close_transition_and_frozen_flag(tmp_path, monkeypatch):
    """17:00 首收 TICK_CLOSE=95 -> 17:01 切 120 须压过 80 旧缓存报 +26.32%；冻结 RTH 90 必标 frozen=True；次日盘中不被旧 prev_ib_close 带偏。"""
    from datetime import timezone

    import ibkr_engine.ib.ibapi_portfolio as port_mod
    from ibkr_engine.config import load_config
    from ibkr_engine.constants import MKT_DATA_FROZEN, TICK_CLOSE, TICK_LAST, TICK_LAST_TIMESTAMP
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.us_session import equity_trade_date

    clock_dt = [datetime(2026, 12, 10, 17, 0, 0, tzinfo=ET).astimezone(timezone.utc)]

    class _FakeDt(datetime):
        @classmethod
        def now(cls, tz=None):
            cur = clock_dt[0]
            return cur if tz is None else cur.astimezone(tz)

    import ibkr_engine.ib_time as time_mod
    monkeypatch.setattr(port_mod, "datetime", _FakeDt)
    monkeypatch.setattr(time_mod.time, "time", lambda: clock_dt[0].timestamp())
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    broker = IbapiBroker(cfg)
    broker._connected = True
    broker._req_symbols[811] = "FLIP"
    broker._on_tick(811, TICK_CLOSE, 95.0)
    clock_dt[0] = datetime(2026, 12, 10, 17, 1, 0, tzinfo=ET).astimezone(timezone.utc)
    broker._on_tick(811, TICK_CLOSE, 120.0)
    post_moment = datetime(2026, 12, 10, 17, 1, 0, tzinfo=ET)
    row_flip = display_quote(
        symbol="FLIP",
        quote=next(q for q in broker.quotes() if q.symbol == "FLIP"),
        overnight=None,
        session=session_status(post_moment),
        marks=broker.session_marks().get("FLIP"),
        marks_detail=broker.session_marks_detail().get("FLIP"),
        bar_close=None,
        prev_close=80.0,
        day=equity_trade_date(post_moment).isoformat(),
        stale=False,
    )
    assert row_flip["last"] == 120.0 and row_flip["prev"] == 95.0
    assert abs(row_flip["pct"] - 26.315789) < 1e-3

    # 次日盘中 (12-11 10:00 RTH) 成交 125，必须相对昨收 120 (+4.17%)，不得退回前日 prev_ib_close=95
    ts_rth_next = int(datetime(2026, 12, 11, 10, 0, 0, tzinfo=ET).timestamp())
    clock_dt[0] = datetime(2026, 12, 11, 10, 0, 0, tzinfo=ET).astimezone(timezone.utc)
    broker._on_tick(811, TICK_LAST, 125.0)
    broker._on_tick_string(811, TICK_LAST_TIMESTAMP, str(ts_rth_next))
    rth_next = datetime(2026, 12, 11, 10, 0, 0, tzinfo=ET)
    row_next = display_quote(
        symbol="FLIP",
        quote=next(q for q in broker.quotes() if q.symbol == "FLIP"),
        overnight=None,
        session=session_status(rth_next),
        marks=broker.session_marks().get("FLIP"),
        marks_detail=broker.session_marks_detail().get("FLIP"),
        bar_close=120.0,
        bar_date="2026-12-10",
        completed_rth_close=120.0,
        prev_close=95.0,
        day=equity_trade_date(rth_next).isoformat(),
        stale=False,
    )
    assert row_next["last"] == 125.0 and row_next["prev"] == 120.0
    assert abs(row_next["pct"] - 4.166667) < 1e-3

    # 冻结 md=2 下的 RTH 90 必须标 frozen=True，不能以非冻结“盘中”示人
    broker._req_symbols[812] = "FRZNOW"
    broker._on_market_data_type(812, MKT_DATA_FROZEN)
    ts_rth_now = int(datetime(2026, 12, 11, 11, 0, 0, tzinfo=ET).timestamp())
    clock_dt[0] = datetime(2026, 12, 11, 11, 0, 0, tzinfo=ET).astimezone(timezone.utc)
    broker._on_tick(812, TICK_LAST, 90.0)
    broker._on_tick_string(812, TICK_LAST_TIMESTAMP, str(ts_rth_now))
    row_frz = display_quote(
        symbol="FRZNOW",
        quote=next(q for q in broker.quotes() if q.symbol == "FRZNOW"),
        overnight=None,
        session=session_status(datetime(2026, 12, 11, 11, 0, 0, tzinfo=ET)),
        marks=broker.session_marks().get("FRZNOW"),
        marks_detail=broker.session_marks_detail().get("FRZNOW"),
        bar_close=None,
        day="2026-12-11",
        stale=False,
    )
    assert row_frz["last"] == 90.0 and row_frz["label"] == "盘中" and row_frz["frozen"] is True

    # 16:01 首收昨收 95（无成交翻转、无今日 rth）不得被标成当日收盘；rth=110 且收盘确认翻 120 后盘后 126 的 post_pct 必须用 120 (+5.00%)
    ts_1601 = int(datetime(2026, 12, 10, 16, 1, 0, tzinfo=ET).timestamp())
    sess_1601 = session_status(datetime(2026, 12, 10, 16, 1, 0, tzinfo=ET))
    row_prior_1601 = display_quote(
        symbol="PRI",
        quote=Quote("PRI", 1, last=0.0, close=95.0, close_ts=ts_1601),
        overnight=None,
        session=sess_1601,
        marks={},
        bar_close=None,
        prev_close=95.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_prior_1601["last"] is None and row_prior_1601["price_source"] == "none"

    row_post_confirmed = display_quote(
        symbol="FLIP",
        quote=Quote("FLIP", 1, last=126.0, last_ts=ts_1601 + 3600, close=120.0, close_ts=ts_1601 + 300),
        overnight=None,
        session=session_status(datetime(2026, 12, 10, 17, 5, 0, tzinfo=ET)),
        marks={"_day": "2026-12-10", "rth": 110.0, "post": 126.0},
        marks_detail={
            "_day": "2026-12-10",
            "slots": {"rth": (110.0, ts_1601 - 120), "post": (126.0, ts_1601 + 3600)},
            "prev_ib_close": (95.0, ts_1601, "2026-12-10"),
        },
        bar_close=None,
        prev_close=80.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_post_confirmed["last"] == 126.0 and abs(row_post_confirmed["post_pct"] - 5.0) < 1e-3

    # 16:01 与 16:16 未经确认的 TICK_CLOSE=95（伴随今日盘中 rth=110，即使 prev_close=None 或 80）绝不能盖过 110 或扭曲盘后 120 为 +26.32%
    ts_1616 = ts_1601 + 900
    sess_1616 = session_status(datetime(2026, 12, 10, 16, 16, 0, tzinfo=ET))
    row_unconf_none = display_quote(
        symbol="UNCONF",
        quote=Quote("UNCONF", 1, last=0.0, close=95.0, close_ts=ts_1601),
        overnight=None,
        session=sess_1601,
        marks={"_day": "2026-12-10", "rth": 110.0},
        bar_close=None,
        prev_close=None,
        day="2026-12-10",
        stale=False,
    )
    assert row_unconf_none["last"] == 110.0 and row_unconf_none["label"] == "盘中"
    row_unconf_80 = display_quote(
        symbol="UNCONF",
        quote=Quote("UNCONF", 1, last=120.0, last_ts=ts_1616 + 60, close=95.0, close_ts=ts_1616),
        overnight=None,
        session=sess_1616,
        marks={"_day": "2026-12-10", "rth": 110.0, "post": 120.0},
        bar_close=None,
        prev_close=80.0,
        day="2026-12-10",
        stale=False,
    )
    assert row_unconf_80["last"] == 120.0 and abs(row_unconf_80["post_pct"] - 9.090909) < 1e-3

    # 盘中 10:05 收到昨日盘前旧 ib_close=95 (close_ts < 昨收16:00) 但已有昨日已核验收盘 120 时，涨跌幅分母必须用 120 (+4.17%) 而非 95 (+31.58%)
    d_rth = datetime(2026, 12, 11, 10, 5, tzinfo=ET)
    q_stale_close = Quote(
        "XYZ", 0, 125.0, close=95.0,
        last_ts=int(d_rth.timestamp()),
        close_ts=int(datetime(2026, 12, 10, 10, 0, tzinfo=ET).timestamp()),
        market_data_type=1,
    )
    row_stale_close = display_quote(
        symbol="XYZ",
        quote=q_stale_close,
        overnight=None,
        session=session_status(d_rth),
        day="2026-12-11",
        marks=None,
        bar_close=120.0,
        bar_date="2026-12-10",
        completed_rth_close=120.0,
        prev_close=120.0,
    )
    assert row_stale_close["last"] == 125.0 and row_stale_close["prev"] == 120.0
    assert abs(row_stale_close["pct"] - 4.166667) < 1e-3 and row_stale_close["price_source"] == "verified_last"

    # 18:00 冷订阅收到的旧 close=95 带有接收戳且存在 completed_rth_close=120 时，次日 RTH 主涨跌与 pre_pct 均以 120 为准
    q_cold_stamp = Quote(
        "XYZ", 0, 125.0, close=95.0,
        last_ts=int(d_rth.timestamp()),
        close_ts=int(datetime(2026, 12, 10, 18, 0, tzinfo=ET).timestamp()),
        market_data_type=1,
    )
    row_pre_fix = display_quote(
        symbol="XYZ",
        quote=q_cold_stamp,
        overnight=None,
        session=session_status(d_rth),
        day="2026-12-11",
        marks={"_day": "2026-12-11", "pre": 126.0, "rth": 125.0},
        bar_close=120.0,
        bar_date="2026-12-10",
        completed_rth_close=120.0,
        prev_close=120.0,
    )
    assert abs(row_pre_fix["pct"] - 4.166667) < 1e-3 and abs(row_pre_fix["pre_pct"] - 5.0) < 1e-3

    # 仅有单根已完成日 K (120) 且传 bar_prev_close=None 时，bar_close 兜底不得自比报 0.00%
    row_single_bar = display_quote(
        symbol="ONEBAR",
        quote=None,
        overnight=None,
        session=session_status(d_rth),
        day="2026-12-11",
        marks=None,
        bar_close=120.0,
        bar_date="2026-12-10",
        completed_rth_close=120.0,
        prev_close=120.0,
        bar_prev_close=None,
    )
    assert row_single_bar["last"] == 120.0 and row_single_bar["pct"] is None and row_single_bar["chg"] is None


def test_rth_prior_close_fallback_and_degraded_stale(engine, fake, tmp_path):
    """盘中缺实时流回退前日收盘须带日期标签、锁定当日昨收并置空涨跌幅；1100/2103 降级联动 stale=True。"""
    import json as _json
    from ibkr_engine.ib.detail_feed import cache_dir_for as _cdf, market_cache_file as _mcf

    rth_now = datetime(2026, 12, 11, 13, 19, tzinfo=ET)
    sess_rth = session_status(rth_now)
    assert sess_rth["kind"] == "rth"
    assert sess_rth["completed_rth_date"] == "2026-12-10"

    # 1) 盘中在线但首包未到，回退周四 12-10 日 K 125.57（存在周三 bar_prev_close=132.82）：
    #    必须标 "12-10 收盘" + prior_close=True，prev 锁定 125.57，chg/pct 置空（绝不算出昨日 -5.46%）
    row_rth_bar = display_quote(
        symbol="NVDA",
        quote=None,
        overnight=None,
        session=sess_rth,
        marks={},
        bar_close=125.57,
        bar_date="2026-12-10",
        completed_rth_close=125.57,
        prev_close=125.57,
        bar_prev_close=132.82,
        day="2026-12-11",
        stale=False,
    )
    assert row_rth_bar["last"] == 125.57
    assert row_rth_bar["label"] == "12-10 收盘"
    assert row_rth_bar["prior_close"] is True
    assert row_rth_bar["prev"] == 125.57
    assert row_rth_bar["chg"] is None and row_rth_bar["pct"] is None

    # 2) 盘中在线无日 K 但有昨日有效 IB close=125.57 + supplied_prev=132.82
    ts_thu_1700 = int(datetime(2026, 12, 10, 17, 0, tzinfo=ET).timestamp())
    q_ib = Quote("NVDA", 1, last=0.0, close=125.57, close_ts=ts_thu_1700)
    row_rth_ib = display_quote(
        symbol="NVDA",
        quote=q_ib,
        overnight=None,
        session=sess_rth,
        marks={},
        marks_detail={"_day": "2026-12-10", "prev_ib_close": (132.82, ts_thu_1700 - 3600, "2026-12-10")},
        bar_close=None,
        prev_close=132.82,
        day="2026-12-11",
        stale=False,
    )
    assert row_rth_ib["last"] == 125.57
    assert row_rth_ib["label"] == "12-10 收盘"
    assert row_rth_ib["prior_close"] is True
    assert row_rth_ib["prev"] == 125.57
    assert row_rth_ib["chg"] is None and row_rth_ib["pct"] is None

    # 3a) 盘中断流 stale=True 且有 12-10 日 K：走 stale_cache，输出 "12-10 收盘" + prev=125.57 + chg/pct=None
    row_rth_stale_bar = display_quote(
        symbol="NVDA",
        quote=None,
        overnight=None,
        session={**sess_rth, "stale": True},
        marks={},
        bar_close=125.57,
        bar_date="2026-12-10",
        completed_rth_close=125.57,
        prev_close=125.57,
        bar_prev_close=132.82,
        day="2026-12-11",
        stale=True,
    )
    assert row_rth_stale_bar["price_source"] == "stale_cache"
    assert row_rth_stale_bar["label"] == "12-10 收盘"
    assert row_rth_stale_bar["prior_close"] is True
    assert row_rth_stale_bar["prev"] == 125.57
    assert row_rth_stale_bar["chg"] is None and row_rth_stale_bar["pct"] is None
    assert row_rth_stale_bar["stale"] is True

    # 3b) 盘中断流 stale=True、无日 K、仅存 IB close=125.57：stale_quote 同样必须带日期 "12-10 收盘"
    q_stale_ib = Quote("NVDA", 1, last=0.0, close=125.57, close_ts=int(rth_now.timestamp()))
    row_rth_stale_quote = display_quote(
        symbol="NVDA",
        quote=q_stale_ib,
        overnight=None,
        session={**sess_rth, "stale": True},
        marks={},
        bar_close=None,
        day="2026-12-11",
        stale=True,
    )
    assert row_rth_stale_quote["price_source"] == "stale_quote"
    assert row_rth_stale_quote["label"] == "12-10 收盘"
    assert row_rth_stale_quote["prior_close"] is True
    assert row_rth_stale_quote["chg"] is None and row_rth_stale_quote["pct"] is None

    # 4) engine_watchlist 联动 broker.connectivity_state() != "ok" 时 desk_quotes / unified_display_quote 均标 stale=True
    mc_file = _mcf(_cdf(engine.cfg.data_dir), "NVDA")
    mc_file.parent.mkdir(parents=True, exist_ok=True)
    mc_file.write_text(
        _json.dumps(
            {
                "bars": [
                    {"date": "2026-12-09", "close": 132.82},
                    {"date": "2026-12-10", "close": 125.57},
                ],
                "bars_at": datetime(2026, 12, 10, 17, 0, tzinfo=ET).timestamp(),
            }
        ),
        encoding="utf-8",
    )
    engine.clock.instant = rth_now
    engine.start()
    fake.connectivity_state = lambda: "degraded"
    uq = engine.unified_display_quote("NVDA")
    assert uq is not None and uq["stale"] is True and uq["label"] == "12-10 收盘" and uq["chg"] is None
    dq = engine.desk_quotes(extra_symbols=["NVDA"])
    assert dq["stale"] is True
    nvda_row = next(r for r in dq["rows"] if r["symbol"] == "NVDA")
    assert nvda_row["stale"] is True and nvda_row["label"] == "12-10 收盘" and nvda_row["prev"] == 125.57 and nvda_row["pct"] is None

    # 5) F1 回归：RTH 盘中(12-11)无日 K，仅有前日 12-10 15:59 末笔 110 与 close=100，绝不命中 verified_last 冒充今日盘中 +10%
    ts_prev_1559 = int(datetime(2026, 12, 10, 15, 59, tzinfo=ET).timestamp())
    row_prev_last = display_quote(
        symbol="OLDLAST",
        quote=Quote("OLDLAST", 2, last=110.0, last_ts=ts_prev_1559, close=100.0, close_ts=ts_prev_1559),
        overnight=None,
        session=sess_rth,
        marks={},
        bar_close=None,
        day="2026-12-11",
        stale=False,
    )
    assert row_prev_last["label"] != "盘中"
    assert row_prev_last["pct"] is None and row_prev_last["chg"] is None

    # 6) F12 & F13 回归：stock_detail._merge_unified_quote 处理 RTH stale_cache/prior_close 与周末 frozen ib_close
    from types import SimpleNamespace as _NS
    from ibkr_engine.stock_detail import _merge_unified_quote

    det_rth = {"last": 125.57, "prev_close": 132.82, "price_note": "无实时报价，显示最近日 K", "status": "live", "last_ts": ts_prev_1559}
    _merge_unified_quote(
        det_rth,
        _NS(unified_display_quote=lambda _s: {
            "last": 125.57, "prev": 125.57, "chg": None, "pct": None,
            "label": "12-10 收盘", "price_source": "stale_cache", "price_date": "2026-12-10",
            "stale": True, "prior_close": True, "quote_ts": 1001,
        }),
        "NVDA",
        True,
    )
    assert det_rth["prev_close"] == 125.57 and det_rth["price_note"] == ""
    assert det_rth["status"] == "offline" and det_rth["stale"] is True
    assert det_rth["change"] is None and det_rth["change_pct"] is None and "last_ts" not in det_rth

    det_wknd = {"last": None, "prev_close": 100.0, "price_note": "", "status": "none"}
    _merge_unified_quote(
        det_wknd,
        _NS(unified_display_quote=lambda _s: {
            "last": 110.0, "prev": 100.0, "chg": 10.0, "pct": 10.0,
            "label": "收盘", "price_source": "ib_close", "price_date": "2026-12-11",
            "stale": False, "frozen": True, "prior_close": False, "quote_ts": 1002,
        }),
        "NVDA",
        True,
    )
    assert det_wknd["status"] == "frozen" and det_wknd["change"] == pytest_approx(10.0)


def test_closed_session_prefers_rth_close_and_keeps_post_accurate():
    """周末/节假日/日切停盘时，主列统一展示最近交易日常规收盘价与当日涨跌，盘后价归入 post 列且基准严格对齐当日收盘。"""
    from datetime import datetime
    from ibkr_engine.clock import ET
    from ibkr_engine.us_session import equity_trade_date, session_status

    ts_fri_post = int(datetime(2026, 12, 11, 19, 59, 45, tzinfo=ET).timestamp())
    for moment in (
        datetime(2026, 12, 12, 4, 36, tzinfo=ET),   # 周六休市 (weekend)
        datetime(2026, 12, 11, 20, 30, tzinfo=ET),  # 周五日切/周末
        datetime(2026, 12, 10, 20, 30, tzinfo=ET),  # 周四日切休市 (pause)
    ):
        sess = session_status(moment)
        assert sess["closed"] is False and sess["ats_only"] is True
        done_day = sess["completed_rth_date"]
        post_ts = int(datetime.fromisoformat(f"{done_day}T19:59:45").replace(tzinfo=ET).timestamp())
        day = equity_trade_date(moment).isoformat()

        # 1) 复现线上 GOOGL：IB 冻结流 quote.close 仍停在周四 271.98（close_ts=0），last 为周五盘后 270.20，官方日 K 周五收 268.85
        row_googl = display_quote(
            symbol="GOOGL",
            quote=Quote("GOOGL", 1, last=270.20, last_ts=post_ts, close=271.98, market_data_type=2),
            overnight=None,
            session=sess,
            marks={},
            bar_close=268.85,
            bar_date=done_day,
            completed_rth_close=268.85,
            prev_close=271.98,
            bar_prev_close=271.98,
            day=day,
            stale=False,
        )
        assert row_googl["last"] == pytest_approx(268.85)
        assert row_googl["label"] == "收盘"
        assert row_googl["price_source"] == "bar_close"
        assert row_googl["prev"] == pytest_approx(271.98)
        assert row_googl["chg"] == pytest_approx(268.85 - 271.98)
        assert row_googl["post"] == pytest_approx(270.20)
        assert row_googl["post_chg"] == pytest_approx(270.20 - 268.85)
        assert row_googl["post_pct"] == pytest_approx(((270.20 - 268.85) / 268.85) * 100.0)

        # 2) 复现线上 NVDA：IB 冻结流 quote.close 已翻为周五 127.53，last 为周五盘后 128.29，不得自减得 0.00%
        row_nvda = display_quote(
            symbol="NVDA",
            quote=Quote("NVDA", 2, last=128.29, last_ts=post_ts, close=127.53, market_data_type=2),
            overnight=None,
            session=sess,
            marks={},
            bar_close=127.53,
            bar_date=done_day,
            completed_rth_close=127.53,
            prev_close=125.57,
            bar_prev_close=125.57,
            day=day,
            stale=False,
        )
        assert row_nvda["last"] == pytest_approx(127.53)
        assert row_nvda["label"] == "收盘"
        assert row_nvda["prev"] == pytest_approx(125.57)
        assert row_nvda["chg"] == pytest_approx(1.96)
        assert row_nvda["pct"] == pytest_approx((1.96 / 125.57) * 100.0)
        assert row_nvda["post"] == pytest_approx(128.29)
        assert row_nvda["post_chg"] == pytest_approx(0.76)

    # 3) F1 回归：周六无日 K 与 IB 收盘，仅有周五 14:00 盘中末笔兜底时保留「盘中」标签与时间戳，不冒充官方「收盘」
    sat_sess = session_status(datetime(2026, 12, 12, 4, 36, tzinfo=ET))
    ts_fri_1400 = int(datetime(2026, 12, 11, 14, 0, 0, tzinfo=ET).timestamp())
    row_fallback = display_quote(
        symbol="FBK",
        quote=Quote("FBK", 3, last=270.20, last_ts=ts_fri_post, close=271.98, market_data_type=2),
        overnight=None,
        session=sat_sess,
        marks={"_day": "2026-12-11", "rth": 268.85, "post": 270.20},
        marks_detail={"_day": "2026-12-11", "slots": {"rth": (268.85, ts_fri_1400), "post": (270.20, ts_fri_post)}},
        bar_close=None,
        day="2026-12-14",
        stale=False,
    )
    assert row_fallback["last"] == pytest_approx(268.85)
    assert row_fallback["label"] == "盘中"
    assert row_fallback["last_ts"] == ts_fri_1400
    assert row_fallback["post"] == pytest_approx(270.20)
    assert row_fallback["post_chg"] == pytest_approx(1.35)

    # 4) F2 回归：周六仅有周五盘后成交 105 与周四收盘 100（缺少周五收盘/rth/IB close）-> 主列保留 105 盘后但涨跌留空，与 post_pct 一致
    row_post_only = display_quote(
        symbol="PONLY",
        quote=Quote("PONLY", 4, last=105.0, last_ts=ts_fri_post, close=0.0, market_data_type=2),
        overnight=None,
        session=sat_sess,
        marks={},
        bar_close=None,
        prev_close=100.0,
        day="2026-12-14",
        stale=False,
    )
    assert row_post_only["last"] == pytest_approx(105.0)
    assert row_post_only["label"] == "盘后"
    assert row_post_only["last_ts"] == ts_fri_post
    assert row_post_only["chg"] is None and row_post_only["pct"] is None
    assert row_post_only["post_pct"] is None

    # 5) F3 回归：开市盘后 post 槽为空但 last_verified 有带时间成交 -> 主列沿用 lv_ts / lv_md，合并个股旧详情时价格与时间均推进
    post_open_sess = session_status(datetime(2026, 12, 11, 18, 30, tzinfo=ET))
    ts_1700 = int(datetime(2026, 12, 11, 17, 0, 0, tzinfo=ET).timestamp())
    ts_1820 = int(datetime(2026, 12, 11, 18, 20, 0, tzinfo=ET).timestamp())
    row_lv_post = display_quote(
        symbol="LVPOST",
        quote=None,
        overnight=None,
        session=post_open_sess,
        marks={},
        marks_detail={"last_verified": {"price": 130.5, "ts": ts_1820, "day": "2026-12-11", "kind": "post", "md_type": 1}},
        bar_close=128.0,
        bar_date="2026-12-11",
        completed_rth_close=128.0,
        day="2026-12-11",
        stale=False,
    )
    assert row_lv_post["last"] == pytest_approx(130.5)
    assert row_lv_post["last_ts"] == ts_1820
    assert row_lv_post["price_source"] == "verified_last"
    from types import SimpleNamespace as _NS
    from ibkr_engine.stock_detail import _merge_unified_quote

    det_old = {"last": 129.0, "last_ts": ts_1700, "prev_close": 128.0, "price_note": "", "status": "live"}
    _merge_unified_quote(det_old, _NS(unified_display_quote=lambda _s: row_lv_post), "LVPOST", True)
    assert det_old["last"] == pytest_approx(130.5) and det_old["last_ts"] == ts_1820

    # 6) F5 回归：周一盘中已有周一 rth，尚无周一 post，但 last_verified 残留周五盘后 -> 绝不回填进周一 post 槽
    mon_rth_sess = session_status(datetime(2026, 12, 14, 11, 0, tzinfo=ET))
    ts_mon_1050 = int(datetime(2026, 12, 14, 10, 50, 0, tzinfo=ET).timestamp())
    row_mon = display_quote(
        symbol="MON",
        quote=Quote("MON", 5, last=131.0, last_ts=ts_mon_1050, close=127.53, market_data_type=1),
        overnight=None,
        session=mon_rth_sess,
        marks={"_day": "2026-12-14", "rth": 131.0},
        marks_detail={"_day": "2026-12-14", "slots": {"rth": (131.0, ts_mon_1050)}, "last_verified": {"price": 128.29, "ts": ts_fri_post, "day": "2026-12-11", "kind": "post", "md_type": 1}},
        bar_close=127.53,
        bar_date="2026-12-11",
        completed_rth_close=127.53,
        day="2026-12-14",
        stale=False,
    )
    assert row_mon["last"] == pytest_approx(131.0) and row_mon["post"] is None







