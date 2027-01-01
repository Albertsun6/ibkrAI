"""AI 查成交统计：说的区间、方向、时段要真的起作用，数字要对得上手算的。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from ibkr_engine import ai_tools_core
from ibkr_engine.ai_local_tools import tool_bookkeeping_and_subbook, tool_trades_and_time_analytics
from ibkr_engine.models import ObservedExecution
from ibkr_engine.trade_time_analytics import build_pnl_time_report, build_trades_history, resolve_et_date_range


def _put(engine, eid, oid, symbol, side, qty, price, day: date, hour_utc, pnl, fee=1.0):
    at = datetime(day.year, day.month, day.day, hour_utc, 0, tzinfo=timezone.utc)
    engine.store.observe_execution(
        ObservedExecution(eid, oid, symbol, side, qty, price, at, commission=fee, realized_pnl=pnl, currency="USD", sec_type="STK", trade_date=day.isoformat())
    )


@pytest.fixture
def four_orders(engine):
    """冬令时 2026-12：AAPL 盘前买、开盘卖赚 98；NVDA 盘中买、盘后卖亏 52；每笔手续费 1。"""
    d = date(2026, 12, 15)
    _put(engine, "a1", 11, "AAPL", "BOT", 10, 100.0, d, 13, 0.0)   # 08:00 盘前
    _put(engine, "a2", 12, "AAPL", "SLD", 10, 110.0, d, 15, 98.0)  # 10:00 开盘
    _put(engine, "n1", 13, "NVDA", "BOT", 10, 200.0, d, 17, 0.0)   # 12:00 盘中
    _put(engine, "n2", 14, "NVDA", "SLD", 10, 195.0, d, 22, -52.0)  # 17:00 盘后
    return engine


WHOLE = {"start_date": "2026-12-01", "end_date": "2026-12-31"}


def _symbols(res):
    return sorted((o["symbol"], o["side"]) for o in res["orders"])


def test_rolling_presets_count_back_from_today():
    see = lambda p: resolve_et_date_range(p, "", "", cutoff_date=date(2026, 12, 18), earliest_date=date(2026, 1, 5), today=date(2026, 12, 23))[:2]  # noqa: E731
    assert see("7d") == ("2026-12-17", "2026-12-23")
    assert see("30d") == ("2026-11-24", "2026-12-23")
    assert see("week") == ("2026-12-21", "2026-12-23")  # 23 号是周三
    assert see("ytd") == ("2026-01-01", "2026-12-23")
    assert see("month") == ("2026-12-01", "2026-12-18")  # 页面上原有的不变


def test_a_night_trade_booked_on_the_next_day_is_inside_the_range():
    got = resolve_et_date_range("7d", "", "", cutoff_date=date(2026, 12, 21), today=date(2026, 12, 20))
    assert got == ("2026-12-14", "2026-12-21", "7d")


def test_recent_week_leaves_older_trades_out(engine):
    now = datetime.now(timezone.utc).date()
    _put(engine, "old", 1, "OLD", "BOT", 1, 10.0, now - timedelta(days=20), 15, 0.0)
    _put(engine, "new", 2, "NEW", "BOT", 1, 10.0, now - timedelta(days=3), 15, 0.0)
    assert _symbols(tool_trades_and_time_analytics(engine, {"preset": "7d"})) == [("NEW", "BOT")]
    assert _symbols(tool_trades_and_time_analytics(engine, {"preset": "30d"})) == [("NEW", "BOT"), ("OLD", "BOT")]
    for mode in ("bookkeeping", "subbook"):
        got = tool_bookkeeping_and_subbook(engine, {"mode": mode, "preset": "7d"})
        days = date.fromisoformat(got["end_date"]) - date.fromisoformat(got["start_date"])
        assert 6 <= days.days <= 8, (mode, got["start_date"], got["end_date"])


def test_unknown_words_are_refused_not_guessed(engine):
    for bad in ({"preset": "fortnight"}, {"side": "LONG"}, {"session": "lunch"}):
        got = tool_trades_and_time_analytics(engine, bad)
        assert got["ok"] is False and next(iter(bad.values())) in got["error"]
    assert tool_bookkeeping_and_subbook(engine, {"preset": "fortnight"})["ok"] is False


def test_side_words(four_orders):
    for word in ("BUY", "buy", "BOT"):
        assert _symbols(tool_trades_and_time_analytics(four_orders, {**WHOLE, "side": word})) == [("AAPL", "BOT"), ("NVDA", "BOT")]
    assert _symbols(tool_trades_and_time_analytics(four_orders, {**WHOLE, "side": "SELL"})) == [("AAPL", "SLD"), ("NVDA", "SLD")]


def test_session_words_and_the_money_follow_the_filter(four_orders):
    rth = tool_trades_and_time_analytics(four_orders, {**WHOLE, "session": "rth"})
    assert _symbols(rth) == [("AAPL", "SLD"), ("NVDA", "BOT")]
    assert rth["summary"]["net_pnl_usd"] == pytest.approx(98.0)  # NVDA 那笔亏在盘后，不算进来
    post = tool_trades_and_time_analytics(four_orders, {**WHOLE, "session": "post"})
    assert _symbols(post) == [("NVDA", "SLD")]
    assert post["summary"]["net_pnl_usd"] == pytest.approx(-52.0)
    assert tool_trades_and_time_analytics(four_orders, {**WHOLE, "side": "BUY"})["summary"]["net_pnl_usd"] == pytest.approx(0.0)


def test_counts_fees_and_pnl_per_order(four_orders):
    got = tool_trades_and_time_analytics(four_orders, WHOLE)
    sm = got["summary"]
    assert (sm["order_count"], sm["buy_count"], sm["sell_count"]) == (4, 2, 2)
    assert sm["commission_usd"] == pytest.approx(4.0) and sm["net_pnl_usd"] == pytest.approx(46.0)
    by = {(o["symbol"], o["side"]): o for o in got["orders"]}
    assert by["AAPL", "SLD"]["realized_pnl"] == pytest.approx(98.0)
    assert by["AAPL", "BOT"]["realized_pnl"] is None  # 开仓单没有盈亏，不写 0
    assert by["AAPL", "BOT"]["commission"] == pytest.approx(1.0)


def test_best_hour_and_evening_hours_are_there(engine):
    d = date(2026, 12, 15)
    for h in range(24):  # 每个整点开一笔、同一小时不平，隔天一起平
        _put(engine, f"o{h}", 100 + h, f"S{h:02d}", "BOT", 1, 100.0, d, h, 0.0, fee=0.0)
        _put(engine, f"c{h}", 200 + h, f"S{h:02d}", "SLD", 1, 101.0 + (h == 1), d + timedelta(days=2), 15, 1.0 + (h == 1), fee=0.0)
    got = tool_trades_and_time_analytics(engine, {**WHOLE, "mode": "best_time"})
    assert len(got["hours"]) == 24
    assert got["best_hour"]["hour_et"] == 20  # 01:00 UTC 是美东晚上 8 点，只有它赚 2 块


def test_exact_symbol_from_the_ledger_page():
    row = lambda i, sym, side, px, pnl: {  # noqa: E731
        "exec_id": i, "symbol": sym, "sec_type": "STK", "side": side, "qty": 1, "price": px, "exec_time": f"2026-12-15T1{5 + (side == 'SLD')}:00:00+00:00",
        "ib_order_id": int(i), "perm_id": 0, "commission": 0.0, "realized_pnl": pnl, "currency": "USD", "account_masked": "U1", "exchange": "X", "source": "live",
    }  # fmt: skip
    rows = [row("1", "NVDA", "BOT", 10, 0.0), row("2", "NVDA", "SLD", 12, 2.0), row("3", "NVDAX", "BOT", 10, 0.0), row("4", "NVDAX", "SLD", 11, 1.0)]
    kw = {"raw_executions": rows, "assignments": {}, "default_trader": "me", "people": [], "preset": "all"}
    net = lambda q: build_pnl_time_report(manual_pairings=[], symbol_filter=q, **kw)["summary"]["net_pnl_usd"]  # noqa: E731
    assert net("=NVDA") == pytest.approx(2.0) and net("NVDA") == pytest.approx(3.0)
    assert {o["symbol"] for o in build_trades_history(symbol_filter="=NVDA", **kw)["orders"]} == {"NVDA"}


def test_contract_id_alone_says_what_is_missing(engine):
    got = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "option_chain_lookup", {"symbol": "AAPL", "con_id": 123}, provider="local")
    assert got["ok"] is False and "expiry" in got["error"]


def test_contract_id_alone_says_what_is_missing_outside(monkeypatch):
    from ibkr_engine import mcp_readonly

    monkeypatch.setattr(mcp_readonly, "_get_json", lambda *a, **k: pytest.fail("不该再去查整条期权链"))
    got = mcp_readonly._call_tool("option_chain_lookup", {"symbol": "AAPL", "con_id": 123})
    assert got["ok"] is False and "expiry" in got["error"]


def test_spoken_best_time_says_when_and_how_many(four_orders):
    from ibkr_engine.ai_tier0 import match_tier0_command, stream_tier0_reply

    said = "".join(stream_tier0_reply(match_tier0_command("最佳交易时间"), prompt="最佳交易时间", engine=four_orders))
    assert "平仓 2 笔" in said and "盘前" in said and "共 0 笔" not in said  # AAPL 是盘前开的，赚 98


def test_wrong_dates_and_basis_are_refused(engine):
    for bad in ({"start_date": "2026-02-30", "end_date": "2026-03-02"}, {"end_date": "昨天"}, {"start_date": "20261201"}, {"mode": "best_time", "time_basis": "close"}):
        assert tool_trades_and_time_analytics(engine, bad)["ok"] is False, bad
    assert tool_bookkeeping_and_subbook(engine, {"mode": "subbook", "start_date": "2026-13-01"})["ok"] is False


def test_subbook_range_reaches_a_night_trade_without_a_trade_date(engine, monkeypatch):
    """夜盘成交记在下一个交易日，原始记录里没写交易日：「最近 7 天」也要算到那一天，「全部」从最早那笔算起。"""
    from ibkr_engine import ai_local_tools as m

    now = datetime.now(timezone.utc)
    days = {"early": (now.date() - timedelta(days=40)).isoformat(), "late": (now.date() + timedelta(days=1)).isoformat()}
    monkeypatch.setattr(m, "infer_us_trade_date", lambda r: days[r["exec_id"]])
    _put(engine, "early", 1, "AAA", "BOT", 1, 10.0, now.date() - timedelta(days=40), 15, 0.0)
    _put(engine, "late", 2, "BBB", "BOT", 1, 10.0, now.date(), 1, 0.0)
    seen = []
    real = m.build_subbook_report
    monkeypatch.setattr(m, "build_subbook_report", lambda **k: (seen.append((k["start_str"], k["end_str"])), real(**k))[1])
    for preset in ("7d", "all"):
        assert tool_bookkeeping_and_subbook(engine, {"mode": "subbook", "preset": preset})["ok"]
    assert seen[0][1] == days["late"] and seen[1] == (days["early"], days["late"])
