from __future__ import annotations

from datetime import date, datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from ibkr_engine.analytics import (
    cushion_level,
    daily_pnl_pct,
    daily_report_markdown,
    greeks_summary,
    historical_periods,
    max_drawdown,
    parse_cushion,
    period_change,
    severity_band,
    sharpe_ratio,
)
from ibkr_engine.constants import (
    EVENT_MARGIN_CUSHION,
    EVENT_OPTION_EXPIRY,
    EVENT_TRADE_ALERT,
    GREEKS_INSUFFICIENT,
    NAV_INSUFFICIENT,
)
from ibkr_engine.flex import FlexClient, FlexNotConfigured
from ibkr_engine.models import AccountPnL, ObservedExecution, Position
from ibkr_engine.web.app import create_app

from test_ibapi_session import RecordingSession, _broker


def test_daily_pnl_pct_uses_prior_nav_approx():
    assert daily_pnl_pct(101_000, 1_000) == pytest.approx(0.01)
    assert daily_pnl_pct(1000, 1000) is None


def test_parse_cushion_percent_and_fraction():
    assert parse_cushion(0.08) == 0.08
    assert parse_cushion(8.0) == 0.08
    assert parse_cushion(None) is None


def test_severity_prefers_highest_then_cushion():
    assert severity_band("Red", 0.2, 0.10, 0.05, 0.025) == "red"
    assert severity_band("", 0.04, 0.10, 0.05, 0.025) == "orange"
    assert cushion_level(0.20, 0.10, 0.05, 0.025) == "ok"


def test_historical_and_risk_insufficient_then_ok():
    rows = [(date(2026, 1, 2), 100.0)]
    hist = historical_periods(rows, date(2026, 1, 10))
    assert hist["week"]["label"] == NAV_INSUFFICIENT
    assert max_drawdown(rows)["label"] == NAV_INSUFFICIENT
    assert sharpe_ratio(rows)["label"] == NAV_INSUFFICIENT

    series = [
        (date(2026, 1, 2), 100.0),
        (date(2026, 1, 5), 110.0),
        (date(2026, 1, 6), 105.0),
        (date(2026, 1, 7), 108.0),
        (date(2026, 1, 8), 120.0),
        (date(2026, 1, 9), 118.0),
    ]
    week = period_change(series, start=date(2026, 1, 5))
    assert week["ok"] is True
    assert week["amount"] == pytest.approx(8.0)
    dd = max_drawdown(series)
    assert dd["ok"] is True
    assert dd["pct"] < 0
    assert sharpe_ratio(series)["ok"] is True


def test_flex_unconfigured_skips_fetch():
    client = FlexClient()
    status = client.status()
    assert status["enabled"] is False
    assert status["configured"] is False
    with pytest.raises(FlexNotConfigured):
        client.fetch()


def test_update_portfolio_prices_and_option_fields(cfg):
    broker = _broker(cfg)
    broker._replace_pnl(net_liquidation=10_000)
    stock = SimpleNamespace(
        symbol="AAPL",
        conId=265598,
        secType="STK",
        currency="USD",
        multiplier="",
        lastTradeDateOrContractMonth="",
        strike=0,
        right="",
        localSymbol="AAPL",
        exchange="SMART",
    )
    opt = SimpleNamespace(
        symbol="AAPL",
        conId=123456,
        secType="OPT",
        currency="USD",
        multiplier="100",
        lastTradeDateOrContractMonth="20261016",
        strike=180,
        right="C",
        localSymbol="AAPL  261016C00180000",
        exchange="SMART",
    )
    broker._on_update_portfolio(stock, 10, 190.0, 1900.0, 180.0, 100.0, "U00000000")
    broker._on_update_portfolio(opt, 2, 3.5, 700.0, 2.0, 300.0, "U00000000")
    broker._on_account_summary("NetLiquidation", 10_000)
    rows = { (p.symbol, p.sec_type): p for p in broker.positions() }
    assert set(rows) == {("AAPL", "STK"), ("AAPL", "OPT")}
    assert rows[("AAPL", "STK")].market_price == 190.0
    assert rows[("AAPL", "STK")].market_value == 1900.0
    assert rows[("AAPL", "STK")].unrealized_pnl == 100.0
    assert rows[("AAPL", "STK")].price_source == "portfolio"
    assert rows[("AAPL", "STK")].weight_pct == pytest.approx(0.19)
    opt_pos = rows[("AAPL", "OPT")]
    assert opt_pos.expiry == "2026-10-16"
    assert opt_pos.strike == 180.0
    assert opt_pos.right == "CALL"
    assert opt_pos.multiplier == 100.0
    assert opt_pos.market_price == 3.5
    assert opt_pos.weight_pct == pytest.approx(0.07)


def test_position_callback_does_not_overwrite_portfolio_or_price_options_with_stock_quote(cfg):
    broker = _broker(cfg)
    broker._quotes["AAPL"] = broker._quotes.get("AAPL")
    from ibkr_engine.models import Quote

    broker._quotes["AAPL"] = Quote("AAPL", 265598, last=200.0)
    opt = SimpleNamespace(
        symbol="AAPL",
        conId=99,
        secType="OPT",
        currency="USD",
        multiplier="100",
        lastTradeDateOrContractMonth="20261016",
        strike=180,
        right="P",
        localSymbol="AAPL  261016P00180000",
    )
    broker._on_update_portfolio(opt, -1, 4.2, -420.0, 5.0, 80.0, "U00000000")
    broker._on_position("U00000000", opt, -1, 5.0)
    pos = broker.positions()[0]
    assert pos.market_price == 4.2
    assert pos.price_source == "portfolio"
    assert pos.right == "PUT"
    assert pos.sec_type == "OPT"


def test_account_summary_fills_a01_a06_a07_and_cushion(cfg):
    broker = _broker(cfg)
    broker._on_account_summary("NetLiquidation", 250000)
    broker._on_account_summary("ExcessLiquidity", 40000)
    broker._on_account_summary("InitMarginReq", 12000)
    broker._on_account_summary("MaintMarginReq", 9000)
    broker._on_account_summary("Cushion", 8)
    broker._on_account_summary("HighestSeverity", "Yellow")
    broker._on_account_summary("DailyPnL", 500)
    pnl = broker.pnl()
    assert pnl.net_liquidation == 250000
    assert pnl.excess_liquidity == 40000
    assert pnl.init_margin == 12000
    assert pnl.maint_margin == 9000
    assert pnl.cushion == pytest.approx(0.08)
    assert pnl.highest_severity == "Yellow"
    assert pnl.daily_pnl == 500
    assert pnl.updated_at


def test_account_updates_once_and_cleared_on_1101(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker.request_refresh(now=1_000.0)
    broker.request_refresh(now=1_002.0)
    assert sess.count("reqAccountUpdates") == 1
    assert broker.subscriptions_view()["account_updates"] is True
    broker.on_ib_error(-1, 1101, "Connectivity has been restored - data lost.")
    assert sess.count("cancelAccountUpdates") == 0
    assert sess.count("reqAccountUpdates") == 2


def test_greeks_summary_missing_is_label():
    empty = greeks_summary([Position("AAPL", 1, qty=10, sec_type="STK")])
    assert empty["ok"] is False
    assert empty["label"] == GREEKS_INSUFFICIENT
    filled = greeks_summary(
        [Position("AAPL", 2, qty=2, sec_type="OPT", multiplier=100, delta=0.5, gamma=0.01, theta=-0.1, vega=0.2)]
    )
    assert filled["ok"] is True
    assert filled["delta"] == pytest.approx(100.0)


def test_persist_nav_history_report_and_idempotent_alerts(engine, fake, clock):
    fake.set_pnl(
        AccountPnL(
            daily_pnl=1000,
            unrealized_pnl=200,
            realized_pnl=100,
            net_liquidation=101000,
            excess_liquidity=20000,
            init_margin=5000,
            maint_margin=4000,
            cushion=0.04,
            highest_severity="",
        )
    )
    fake.set_positions(
        [
            Position(
                "AAPL",
                99,
                qty=1,
                sec_type="OPT",
                expiry="2026-10-06",
                strike=180,
                right="CALL",
                multiplier=100,
                market_price=3,
                market_value=300,
                unrealized_pnl=50,
            )
        ]
    )
    fake.inject_execution(
        ObservedExecution(
            "ex-alert-1",
            7,
            "AAPL",
            "BOT",
            1,
            190.0,
            time=datetime(2026, 10, 2, 15, 0, tzinfo=ZoneInfo("America/New_York")),
        )
    )
    engine.start()
    engine.tick()
    engine.tick()
    rows = engine.store.list_daily_nav()
    assert rows
    assert rows[0][1] == 101000
    events = [dict(r) for r in engine.store.conn.execute("SELECT event_key, event_type FROM outbound_events").fetchall()]
    types = {e["event_type"] for e in events}
    assert EVENT_MARGIN_CUSHION in types
    assert EVENT_TRADE_ALERT in types
    assert EVENT_OPTION_EXPIRY in types
    assert sum(1 for e in events if e["event_type"] == EVENT_TRADE_ALERT) == 1
    assert sum(1 for e in events if e["event_type"] == EVENT_MARGIN_CUSHION) == 1

    clock.instant = datetime(2026, 10, 3, 21, 0, tzinfo=timezone.utc)
    engine.tick()
    day = clock.today_et().isoformat()
    md = engine.store.get_daily_report(day)
    assert md.startswith("# 日报")
    assert "不会自动发送" in md
    engine.tick()
    assert engine.store.get_daily_report(day) == md

    snap = engine.snapshot()
    assert snap["pnl"]["daily_pct"] == pytest.approx(1000 / 100000)
    assert "近似上一交易日净值" in snap["pnl"]["daily_pct_note"]
    assert snap["pnl"]["excess_liquidity"] == 20000
    assert snap["history"]["periods"]["inception"]["label"] == NAV_INSUFFICIENT
    assert snap["flex"]["enabled"] is False
    assert snap["stamps"]["daily_pnl_pct"]["note"]


def test_dashboard_and_reports_routes(engine, fake, clock):
    fake.set_pnl(AccountPnL(500, 0, 0, 100500, excess_liquidity=1, init_margin=2, maint_margin=3, cushion=0.2))
    engine.start()
    engine.store.save_daily_report("2026-10-03", "# 日报 2026-10-03\n本地")
    from fastapi.testclient import TestClient

    client = TestClient(create_app(engine))
    page = client.get("/")
    assert page.status_code == 200
    assert "<h3>净值</h3>" in page.text
    assert "<h3>超额流动性</h3>" in page.text
    assert "近似上一交易日净值" in page.text
    assert "<h2>成交</h2>" in page.text
    assert "<h2>Flex</h2>" in page.text
    assert "黄 5% / 橙 2.5% / 红 1.25%" in page.text
    top = page.text.split("<header", 1)[1].split("</header>", 1)[0]
    assert top.index('id="clock-et"') < top.index('id="clock-hk"') < top.index('id="session-badge"')
    assert "行情截至" not in page.text
    positions = page.text.split('id="page-positions"', 1)[1].split('id="page-orders"', 1)[0]
    assert "报价时间" not in positions and "主价格为" not in positions
    listing = client.get("/reports")
    assert listing.status_code == 200
    one = client.get("/reports/2026-10-03")
    assert one.status_code == 200
    assert "日报 2026-10-03" in one.text
    assert client.get("/api/reports/2026-10-03").status_code == 404
    api = client.get("/api/reports/daily/2026-10-03")
    assert api.json()["ok"] is True


def test_daily_report_markdown_mentions_口径():
    text = daily_report_markdown(
        day_et="2026-10-04",
        pnl=AccountPnL(10, 0, 0, 110),
        positions=[],
        executions=[],
        history={"max_drawdown": {"ok": False}, "sharpe": {"ok": False}},
    )
    assert "净值 − 当日盈亏" in text
    assert NAV_INSUFFICIENT in text
