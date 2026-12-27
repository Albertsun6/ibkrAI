from __future__ import annotations

import re
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_TAGS,
    DEFAULT_EXECUTIONS_REFRESH_SEC,
    DEFAULT_OPEN_ORDERS_REFRESH_SEC,
    DEFAULT_RECONCILE_SEC,
    MKT_DATA_DELAYED_FROZEN,
    MKT_DATA_FROZEN,
    READONLY_CONFIRMED_NOTE,
    TICK_CLOSE,
    TICK_DELAYED_LAST,
    TICK_LAST,
)
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.models import Quote, effective_quote_price


class RecordingSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def args_for(self, name: str) -> list[tuple]:
        return [args for n, args in self.calls if n == name]


def _broker(cfg, session=None) -> IbapiBroker:
    sess = session or RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._connected = True
    broker._accounts = ["DU00000000"]
    broker._last_heartbeat = time.monotonic()
    return broker


def test_effective_quote_price_falls_back_to_close():
    q = Quote("AAPL", 1, last=0.0, close=188.5)
    px, src, delayed = effective_quote_price(q)
    assert px == 188.5
    assert src == "close"
    assert delayed is False


def test_effective_quote_price_marks_delayed_last():
    q = Quote("AAPL", 1, last=189.0, delayed=True, market_data_type=4)
    px, src, delayed = effective_quote_price(q)
    assert px == 189.0
    assert src == "delayed"
    assert delayed is True


def test_order_warning_text_is_kept_verbatim(cfg):
    broker = _broker(cfg)
    broker.on_ib_error(88001, 399, "Order message: your limit is far")
    assert broker.order_warnings()[88001] == ["399 Order message: your limit is far"]
    state = SimpleNamespace(warningText="价格被封顶，原文保留", status="Submitted")
    order = SimpleNamespace(action="BUY", totalQuantity=1, lmtPrice=10, orderRef="d", whatIf=False, account="")
    contract = SimpleNamespace(symbol="AAPL", conId=1)
    broker._on_open_order(88002, contract, order, state)
    assert broker.order_warnings()[88002] == ["价格被封顶，原文保留"]


def test_321_sets_readonly_confirmed_zh_and_en(cfg):
    broker = _broker(cfg)
    assert not broker.readonly_status().confirmed
    broker.on_ib_error(-1, 321, "错误验证请求：API接口现处于只读模式")
    assert broker.readonly_status().confirmed
    assert broker.readonly_status().warning == READONLY_CONFIRMED_NOTE

    broker2 = _broker(cfg)
    broker2.on_ib_error(-1, 1_728_012_345, 321, "API interface is currently in Read-Only mode")
    assert broker2.readonly_status().confirmed


def test_unrelated_321_does_not_confirm(cfg):
    broker = _broker(cfg)
    broker.on_ib_error(12, 321, "Error validating request.-'sid' : cause - Invalid strike")
    assert not broker.readonly_status().confirmed


def test_no_repeated_subscriptions_per_tick(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = 1_000.0
    for i in range(10):
        broker.request_refresh(now=t0 + i * cfg.tick_sec)
    assert sess.count("reqAccountSummary") == 1
    assert sess.args_for("reqAccountSummary")[0][1:] == ("All", ACCOUNT_SUMMARY_TAGS)
    assert sess.count("reqPnL") == 1
    assert sess.count("reqPositions") == 1
    assert sess.count("reqAccountUpdates") == 1
    assert sess.count("reqAllOpenOrders") == 1
    assert sess.count("reqExecutions") == 1
    assert sess.count("reqOpenOrders") == 0
    assert sess.count("reqAutoOpenOrders") == 0
    assert sess.count("placeOrder") == 0


def test_322_stops_further_account_summary(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker.on_ib_error(7101, 322, "Maximum number of account summary requests exceeded")
    broker.request_refresh(now=1_000.0)
    assert sess.count("reqAccountSummary") == 0


def test_account_summary_one_live_and_cancel_before_replace(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._open_account_summary(10.0)
    broker._open_account_summary(11.0)
    assert sess.count("reqAccountSummary") == 1
    assert broker._acct_summary_live == 1
    broker._acct_summary_key = ("All", "NetLiquidation")
    broker._open_account_summary(12.0)
    assert sess.count("cancelAccountSummary") == 1
    assert sess.count("reqAccountSummary") == 2
    assert broker._acct_summary_live == 1


def test_account_summary_alarms_if_second_without_cancel(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._acct_summary_live = 1
    broker._acct_summary_req_id = None
    broker._open_account_summary(20.0)
    assert sess.count("reqAccountSummary") == 0
    keys = {a["key"] for a in broker.ib_alarms()}
    assert "acct-summary-cap" in keys


def test_never_calls_bind_methods_even_on_live(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    from ibkr_engine.config import load_config

    live_cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    sess = RecordingSession()
    broker = _broker(live_cfg, sess)
    for i in range(5):
        broker.request_refresh(now=2_000.0 + i * live_cfg.tick_sec)
        broker.heartbeat(now=2_000.0 + i * live_cfg.tick_sec)
    assert sess.count("reqOpenOrders") == 0
    assert sess.count("reqAutoOpenOrders") == 0
    assert sess.count("placeOrder") == 0
    assert hasattr(broker, "probe_readonly_once") is False


def test_executions_and_open_orders_follow_reconcile_cadence(cfg):
    assert cfg.reconcile_sec == DEFAULT_RECONCILE_SEC == 60
    assert cfg.executions_refresh_sec == DEFAULT_EXECUTIONS_REFRESH_SEC
    assert cfg.open_orders_refresh_sec == DEFAULT_OPEN_ORDERS_REFRESH_SEC
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = 5_000.0
    broker.request_refresh(now=t0)
    broker.request_refresh(now=t0 + 59)
    assert sess.count("reqExecutions") == 1
    assert sess.count("reqAllOpenOrders") == 1
    broker.request_refresh(now=t0 + 60)
    assert sess.count("reqExecutions") == 2
    assert sess.count("reqAllOpenOrders") == 2
    assert sess.count("reqPositions") == 1
    assert sess.count("reqAccountSummary") == 1
    assert sess.count("reqPnL") == 1
    assert sess.count("reqAccountUpdates") == 1


def _exec(exec_id: str, when: str):
    return SimpleNamespace(
        execId=exec_id,
        orderId=1,
        side="BOT",
        shares=1,
        price=10.0,
        time=when,
        permId=1,
        clientId=7,
        exchange="SMART",
        acctNumber="DU00000000",
        orderRef="",
    )


def _contract():
    return SimpleNamespace(symbol="SPCX", conId=1, multiplier="1", currency="USD", secType="STK")


def test_reconcile_requests_incremental_executions_not_empty_filter(cfg):
    assert cfg.executions_full_replay is False
    assert cfg.executions_lookback_hours == 24
    cfg = replace(cfg, gateway_timezone="Asia/Hong_Kong")
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    wall = datetime(2026, 10, 8, 20, 0, tzinfo=timezone.utc)
    broker.reconcile(now=5_000.0, wall=wall)
    filt = sess.args_for("reqExecutions")[0][1]
    # 20:00 UTC 再往前 24 小时，写成香港时间 2026-10-08 04:00。
    assert filt.time == "20261008-04:00:00"
    assert filt.clientId == 0
    broker._on_exec(_contract(), _exec("e1", "20261008 21:00:00"), from_request=True)
    broker.reconcile(now=5_060.0, wall=wall)
    filt2 = sess.args_for("reqExecutions")[1][1]
    # 21:00 UTC = 次日 05:00 HKT，再往前 2 分钟。
    assert filt2.time == "20261009-04:58:00"
    assert filt2.time != ""
    broker._on_exec(_contract(), _exec("e-old", "20261008 10:00:00"), from_request=True)
    broker.reconcile(now=5_120.0, wall=wall)
    assert sess.args_for("reqExecutions")[2][1].time == "20261009-04:58:00"


def test_reconcile_watermark_keeps_hong_kong_clock(cfg):
    cfg = replace(cfg, gateway_timezone="Asia/Hong_Kong")
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._on_exec(_contract(), _exec("e2", "20261008 21:00:00 Asia/Hong_Kong"), from_request=True)
    wall = datetime(2026, 10, 8, 20, 0, tzinfo=timezone.utc)
    broker.reconcile(now=6_000.0, wall=wall)
    filt = sess.args_for("reqExecutions")[0][1]
    # 21:00 HKT 再往前 2 分钟，过滤器仍用香港钟面。
    assert filt.time == "20261008-20:58:00"


def test_reconcile_full_replay_keeps_empty_execution_filter(cfg):
    object.__setattr__(cfg, "executions_full_replay", True)
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    wall = datetime(2026, 10, 8, 20, 0, tzinfo=timezone.utc)
    broker._on_exec(_contract(), _exec("e3", "20261008 21:00:00"), from_request=True)
    broker.reconcile(now=7_000.0, wall=wall)
    filt = sess.args_for("reqExecutions")[0][1]
    assert filt.time == ""


def test_execution_since_does_not_move_backward():
    from ibkr_engine.ib.ibapi_session import execution_since

    now = datetime(2026, 10, 8, 20, 0, tzinfo=timezone.utc)
    first = execution_since(None, now=now, lookback_hours=24)
    assert first == now - timedelta(hours=24)
    later = datetime(2026, 10, 8, 18, 0, tzinfo=timezone.utc)
    nxt = execution_since(later, now=now, lookback_hours=24)
    assert nxt == later - timedelta(seconds=120)


def test_executions_full_replay_env(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_EXECUTIONS_FULL_REPLAY", "yes")
    monkeypatch.setenv("IBKR_ENGINE_EXECUTIONS_LOOKBACK_HOURS", "0.5")
    from ibkr_engine.config import load_config

    loaded = load_config(data_dir=tmp_path, load_dotenv=False)
    assert loaded.executions_full_replay is True
    assert loaded.executions_lookback_hours == 1.0


def test_heartbeat_uses_config_and_stale_after_2x(cfg):
    object.__setattr__(cfg, "heartbeat_sec", 10.0)
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = 8_000.0
    broker._last_heartbeat = t0
    assert broker.heartbeat(now=t0) is True
    assert broker.heartbeat(now=t0 + 2) is True
    assert broker.heartbeat(now=t0 + 9) is True
    assert sess.count("reqCurrentTime") == 1
    assert broker.heartbeat(now=t0 + 10) is True
    assert sess.count("reqCurrentTime") == 2
    assert broker.heartbeat(now=t0 + 10.5) is True
    assert sess.count("reqCurrentTime") == 2
    broker._last_heartbeat = t0
    assert broker.heartbeat(now=t0 + 21) is False


def test_heartbeat_never_more_than_one_per_second(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = 9_000.0
    broker._last_heartbeat = t0
    broker._last_heartbeat_sent = 0.0
    object.__setattr__(cfg, "heartbeat_sec", 1.0)
    broker.heartbeat(now=t0)
    broker.heartbeat(now=t0 + 0.2)
    broker.heartbeat(now=t0 + 0.9)
    assert sess.count("reqCurrentTime") == 1


def test_close_and_delayed_ticks_price_positions(cfg):
    broker = _broker(cfg)
    broker._req_symbols[1001] = "AAPL"
    broker._on_tick(1001, TICK_LAST, 0.0)
    broker._on_tick(1001, TICK_CLOSE, 188.5)
    contract = SimpleNamespace(symbol="AAPL", conId=265598, secType="STK", currency="USD")
    broker._on_position("U00000000", contract, 10.0, 180.0)
    pos = broker.positions()[0]
    assert pos.market_price == 188.5
    assert pos.market_value == 1885.0
    assert pos.delayed is False
    assert pos.price_source == "close"
    assert pos.account == "U0***00"

    broker._on_tick(1001, TICK_DELAYED_LAST, 189.25)
    q = broker.quotes()[0]
    assert q.delayed is True
    assert q.last == 189.25
    pos = broker.positions()[0]
    assert pos.market_price == 189.25
    assert pos.delayed is True
    assert pos.price_source == "delayed"


def test_354_and_10186_switch_delayed_once(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker.on_ib_error(-1, 354, "Requested market data is not subscribed")
    assert sess.count("reqMarketDataType") == 1
    assert sess.args_for("reqMarketDataType")[0] == (MKT_DATA_DELAYED_FROZEN,)
    broker.on_ib_error(-1, 10186, "Requested market data requires additional subscription")
    assert sess.count("reqMarketDataType") == 1
    keys = {a["key"] for a in broker.ib_alarms()}
    assert "delayed-354" in keys


def test_zero_quotes_do_not_loop_delayed(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._quotes["AAPL"] = Quote("AAPL", 1, last=0.0, close=0.0)
    broker.request_refresh(now=9_000.0)
    broker.request_refresh(now=9_002.0)
    assert sess.count("reqMarketDataType") == 0


def test_account_ready_false_is_not_trustworthy(cfg):
    broker = _broker(cfg)
    broker._on_account_summary("AccountReady", "false")
    assert broker.account_ready() is False
    broker._on_account_summary("AccountReady", "true")
    assert broker.account_ready() is True


def test_1100_degraded_once_1101_resubscribes_1102_keeps(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    specs = [ContractSpec("AAPL", 265598), ContractSpec("SPY", 756733)]
    t0 = 20_000.0
    broker._mark_connected(now=t0)
    broker.subscribe(specs, now=t0)
    ids_before = dict(broker._req_symbols)
    assert ids_before
    broker.on_ib_error(-1, 1100, "Connectivity between IB and Trader Workstation has been lost")
    assert broker.connectivity_state() == "degraded"
    broker.on_ib_error(-1, 1100, "Connectivity between IB and Trader Workstation has been lost")
    assert sum(1 for a in broker.ib_alarms() if a.get("code") == 1100) == 1

    cancels_before = sess.count("cancelMktData") + sess.count("cancelPnL") + sess.count("cancelAccountSummary")
    broker.on_ib_error(-1, 1101, "Connectivity has been restored - data lost.")
    assert broker.connectivity_state() == "ok"
    ids_after = dict(broker._req_symbols)
    assert set(ids_before) != set(ids_after)
    assert set(ids_before.values()) == {"AAPL", "SPY"}
    assert set(ids_after.values()) == {"AAPL", "SPY"}
    cancels_after = sess.count("cancelMktData") + sess.count("cancelPnL")
    assert cancels_after == cancels_before
    mkt_after_1101 = sess.count("reqMktData")
    pnl_after_1101 = sess.count("reqPnL")

    open_before_1102 = sess.count("reqAllOpenOrders")
    broker.on_ib_error(-1, 1102, "Connectivity has been restored - data maintained.")
    assert sess.count("reqMktData") == mkt_after_1101
    assert sess.count("reqPnL") == pnl_after_1101
    assert sess.count("reqAllOpenOrders") == open_before_1102 + 1
    assert sess.count("reqOpenOrders") == 0
    assert sess.count("reqAutoOpenOrders") == 0


def test_disconnect_unsubscribes_account_updates_with_req_false(cfg):
    """关闭订阅时用 reqAccountUpdates(False)，不能调不存在的 cancelAccountUpdates。"""
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._acct_updates_subscribed = True
    broker._positions_subscribed = True
    broker._pnl_req_id = 7
    broker._acct_summary_req_id = 8
    broker._req_symbols[41] = "AAPL"
    broker.disconnect()
    assert sess.count("cancelAccountUpdates") == 0
    assert (False, "DU00000000") in sess.args_for("reqAccountUpdates")
    assert sess.count("cancelPositions") == 1
    assert sess.count("cancelPnL") == 1
    assert sess.count("cancelAccountSummary") == 1
    assert sess.count("cancelMktData") == 1
    assert broker.subscriptions_view()["account_updates"] is False


def test_session_cancel_calls_exist_on_eclient():
    """ibapi_session 里点名的 cancel* 必须是 EClient 上真有的方法。"""
    try:
        from ibapi.client import EClient
    except ImportError:
        pytest.skip("ibapi 未安装")
    ib_dir = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "ib"
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(ib_dir.glob("ibapi_*.py")))
    names = set(re.findall(r"""["'](cancel[A-Za-z0-9_]+)["']""", text))
    assert names, "应该扫到关闭订阅用的 cancel 方法"
    missing = sorted(name for name in names if not hasattr(EClient, name))
    assert missing == []
    assert "cancelAccountUpdates" not in names
    assert hasattr(EClient, "reqAccountUpdates")
    assert not hasattr(EClient, "cancelAccountUpdates")


def test_socket_dead_clears_maps_without_cancel(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._mark_connected(now=30_000.0)
    broker.subscribe([ContractSpec("AAPL", 265598)], now=30_000.0)
    assert broker.subscriptions_view()["mkt_data"]
    broker._on_socket_dead()
    assert broker.subscriptions_view()["mkt_data"] == {}
    assert broker.subscriptions_view()["pnl_req_id"] is None
    before = list(sess.calls)
    broker.disconnect()
    after = sess.calls[len(before) :]
    assert not any(name.startswith("cancel") for name, _ in after)


def test_326_backoff_does_not_change_client_id(cfg):
    broker = _broker(cfg)
    cid = cfg.ib_client_id
    broker.on_ib_error(-1, 326, "Unable to connect as the client id is already in use")
    assert cfg.ib_client_id == cid == 71
    assert broker.monitor.backoff_until > 0
    keys = {a["key"] for a in broker.ib_alarms()}
    assert "err-326" in keys


def test_farm_2104_log_only_2103_alarms_after_n_minutes(cfg):
    object.__setattr__(cfg, "farm_down_alarm_sec", 120.0)
    broker = _broker(cfg)
    broker.on_ib_error(-1, 2104, "Market data farm connection is OK")
    broker.on_ib_error(-1, 2106, "HMDS data farm connection is OK")
    broker.on_ib_error(-1, 2158, "Sec-def data farm connection is OK")
    assert broker.ib_alarms() == []
    broker.on_ib_error(-1, 2103, "Market data farm connection is broken")
    now = time.monotonic()
    broker.check_farm_alarms(now=now)
    assert not any(a.get("code") == 2103 for a in broker.ib_alarms())
    broker._farm_down_since[2103] = now - 121
    broker.check_farm_alarms(now=now)
    assert any(a.get("code") == 2103 for a in broker.ib_alarms())


def test_pnl_duplicate_guard(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._open_pnl(1.0)
    broker._open_pnl(2.0)
    assert sess.count("reqPnL") == 1


def test_subscribe_does_not_leak_same_symbols(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    specs = [ContractSpec("AAPL", 265598), ContractSpec("SPY", 756733)]
    broker.subscribe(specs, now=1.0)
    broker.subscribe(specs, now=2.0)
    assert sess.count("reqMktData") == 2


def test_connection_closed_then_mark_connected_clears_degraded(cfg):
    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    broker._on_socket_dead()
    assert broker._degraded is True
    assert broker.connectivity_state() == "disconnected"
    broker._mark_connected(now=50_000.0)
    assert broker._degraded is False
    assert broker.is_connected()
    assert broker.connectivity_state() == "ok"


def test_disconnected_does_not_send_market_data_or_refresh(cfg):
    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    assert broker.is_connected() is False
    specs = [ContractSpec("AAPL", 265598), ContractSpec("SPY", 756733)]
    broker.subscribe(specs, now=1.0)
    broker.request_refresh(now=1.0)
    broker.reconcile(now=1.0, force=True)
    broker._send("reqMktData", 1001, specs[0], "", False, False, [])
    broker._send("reqMktData", 1002, specs[1], "", False, False, [])
    assert sess.calls == []
    assert sess.count("reqMktData") == 0
    assert 1001 not in broker._req_symbols
    assert 1002 not in broker._req_symbols


def test_pnl_single_subscribes_once_and_drops_closed_positions(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    aapl = SimpleNamespace(symbol="AAPL", conId=265598, secType="STK", currency="USD")
    msft = SimpleNamespace(symbol="MSFT", conId=272093, secType="STK", currency="USD")
    broker._on_position("DU00000000", aapl, 10, 180)
    broker._sync_pnl_single(now=1_000)
    broker.request_refresh(now=1_002)
    broker.request_refresh(now=1_004)
    assert sess.count("reqPnLSingle") == 1
    assert sess.args_for("reqPnLSingle")[0][1:] == ("DU00000000", "", 265598)
    broker._on_position("DU00000000", msft, 5, 400)
    assert sess.count("reqPnLSingle") == 2
    broker._on_position("DU00000000", aapl, 0, 180)
    assert sess.count("cancelPnLSingle") == 1
    assert 265598 not in broker._pnl_single_by_con
    assert 272093 in broker._pnl_single_by_con
    req_id = broker._pnl_single_by_con[272093]
    broker._on_pnl_single(req_id, 5, 12.5, 40, 0, 2012.5)
    pos = [p for p in broker.positions() if p.symbol == "MSFT"][0]
    assert pos.daily_pnl == 12.5
    assert pos.pnl_single_value == 2012.5
    assert pos.pnl_single_at


def test_mark_connected_requests_frozen_not_live(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._mark_connected(now=1.0)
    assert sess.args_for("reqMarketDataType")[0] == (MKT_DATA_FROZEN,)


def test_frozen_market_data_type_is_not_delayed(cfg):
    broker = _broker(cfg)
    broker._req_symbols[7] = "AAPL"
    broker._on_market_data_type(7, 2)
    broker._on_tick(7, TICK_LAST, 190.0)
    quote = broker.quotes()[0]
    assert quote.market_data_type == 2
    assert quote.delayed is False
    px, src, delayed = effective_quote_price(quote)
    assert px == 190.0
    assert src == "frozen"
    assert delayed is False


def test_mid_fallback_is_not_marked_delayed():
    q = Quote("AAPL", 1, last=0.0, bid=10.0, ask=10.4, market_data_type=1)
    px, src, delayed = effective_quote_price(q)
    assert src == "mid"
    assert px == pytest.approx(10.2)
    assert delayed is False


def test_overnight_subscribes_every_stock_not_options(cfg):
    ibapi = pytest.importorskip("ibapi")
    assert ibapi
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    stock = SimpleNamespace(
        symbol="AAPL", conId=1, secType="STK", currency="USD", primaryExchange="NASDAQ", exchange="SMART"
    )
    other = SimpleNamespace(
        symbol="MSFT", conId=2, secType="STK", currency="USD", primaryExchange="NASDAQ", exchange="SMART"
    )
    option = SimpleNamespace(
        symbol="AAPL",
        conId=3,
        secType="OPT",
        currency="USD",
        exchange="SMART",
        lastTradeDateOrContractMonth="20261016",
        strike=100,
        right="C",
        multiplier="100",
        localSymbol="AAPL  261016C00100000",
    )
    broker._on_position("DU00000000", stock, 10, 100)
    broker._on_position("DU00000000", other, 5, 200)
    broker._on_position("DU00000000", option, 1, 3)
    broker._sync_overnight_market_data(1.0)
    # 23×5 SMART 单轨已覆盖夜盘全时段，不再额外订阅已退役的 exchange=OVERNIGHT（ADR-0010）
    overnight = [args[1] for args in sess.args_for("reqMktData") if getattr(args[1], "exchange", "") == "OVERNIGHT"]
    assert overnight == []


def test_quote_from_detail_keeps_frozen_separate_from_delayed(cfg):
    broker = _broker(cfg)
    broker.detail.state = lambda symbol: {
        "quote": {"last": 11, "bid": 10, "ask": 12},
        "md_type": 2,
        "con_id": 5,
    }
    quote = broker._quote_from_detail("AAPL", 5)
    assert quote is not None
    assert quote.delayed is False
    assert quote.market_data_type == 2
    broker.detail.state = lambda symbol: {
        "quote": {"last": 11},
        "md_type": 4,
        "con_id": 5,
    }
    delayed = broker._quote_from_detail("AAPL", 5)
    assert delayed is not None and delayed.delayed is True and delayed.market_data_type == 4


def test_search_contracts_sends_matching_symbols(cfg):
    import threading

    sess = RecordingSession()
    broker = _broker(cfg, sess)
    holder: dict = {}

    def run() -> None:
        holder["out"] = broker.search_contracts("AAPL", timeout=2.0)

    thread = threading.Thread(target=run)
    thread.start()
    deadline = time.time() + 2
    while time.time() < deadline and sess.count("reqMatchingSymbols") == 0:
        time.sleep(0.01)
    assert sess.count("reqMatchingSymbols") == 1
    req_id, pattern = sess.args_for("reqMatchingSymbols")[0][:2]
    assert pattern == "AAPL"
    sample = SimpleNamespace(
        contract=SimpleNamespace(
            conId=265598,
            symbol="AAPL",
            secType="STK",
            currency="USD",
            primaryExchange="NASDAQ",
            description="APPLE INC",
        ),
        derivativeSecTypes=["OPT"],
    )
    broker._on_symbol_samples(req_id, [sample])
    thread.join(2)
    assert not thread.is_alive()
    row = holder["out"]["rows"][0]
    assert row["con_id"] == 265598
    assert row["long_name"] == "APPLE INC"
    assert row["sec_type"] == "STK"
    assert row["primary_exchange"] == "NASDAQ"


def test_search_contracts_error_ends_wait(cfg):
    import threading

    sess = RecordingSession()
    broker = _broker(cfg, sess)
    holder: dict = {}

    def run() -> None:
        holder["out"] = broker.search_contracts("NOTEXIST", timeout=2.0)

    thread = threading.Thread(target=run)
    thread.start()
    deadline = time.time() + 2
    while time.time() < deadline and sess.count("reqMatchingSymbols") == 0:
        time.sleep(0.01)
    req_id = sess.args_for("reqMatchingSymbols")[0][0]
    broker.on_ib_error(req_id, 200, "No security definition has been found")
    thread.join(2)
    assert not thread.is_alive()
    assert holder["out"]["rows"] == []
    assert holder["out"]["error"] == "empty"


def test_watchlist_market_data_uses_conid(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker.set_watchlist_market_data(
        ["AAPL"],
        active=True,
        contracts=[{"symbol": "AAPL", "con_id": 265598, "sec_type": "STK"}],
    )
    contract = sess.args_for("reqMktData")[-1][1]
    assert contract.symbol == "AAPL"
    assert contract.conId == 265598
    assert contract.secType == "STK"
    assert contract.exchange == "SMART"
    broker.set_watchlist_market_data([], active=False)
    assert sess.count("cancelMktData") == 1


def test_quote_from_detail_guards_conid_freshness_and_unknown_md_type(cfg):
    broker = _broker(cfg)
    broker.detail.state = lambda symbol: {
        "quote": {"last": 50.0, "bid": 49.9, "ask": 50.1},
        "quote_at": "2026-10-01T12:00:00+00:00",
        "md_type": 1,
        "con_id": 111,
    }
    assert broker._quote_from_detail("AAPL", 222) is None
    matched = broker._quote_from_detail("AAPL", 111)
    assert matched is not None
    assert matched.con_id == 111
    assert matched.ts.year == 2026 and matched.ts.month == 10 and matched.ts.day == 1

    broker.detail.state = lambda symbol: {
        "quote": {"last": 50.0},
        "quote_at": "2026-10-01T12:00:00+00:00",
        "md_type": 0,
        "con_id": 111,
    }
    assert broker._quote_from_detail("AAPL", 111) is None


def test_book_tape_error_clears_req_applies_cooldown_and_suppresses_late_300(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._book_symbol = "SPCX"
    broker._sync_book(100.0)
    assert sess.count("reqTickByTickData") == 1
    tape_id = broker._book_tape_req
    assert tape_id is not None

    # 10189 逐笔无权限：应清空 _book_tape_req 并冷却，不重复发 reqTickByTickData
    assert broker._note_book_error(tape_id, 10189, "No market data permissions") is True
    assert broker._book_tape_req is None
    broker._sync_book(105.0)
    assert sess.count("reqTickByTickData") == 1
    broker._cancel_book(106.0)
    assert sess.count("cancelTickByTickData") == 0

    # 已知主动取消的 reqMktData 收到迟到 300 应静默压制且计入诊断计数
    broker.set_watchlist_market_data(["AAPL"], active=True)
    req_id = broker._watch_owned["AAPL"]
    broker.set_watchlist_market_data([], active=False)
    before_suppressed = broker._suppressed_late_cancel_errors
    broker.on_ib_error(req_id, 300, "Can't find EId with tickerId")
    assert broker._suppressed_late_cancel_errors == before_suppressed + 1
    assert req_id not in broker._order_messages


def test_book_tape_backfill_overlap_dedup_delayed_and_cooldown(cfg):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from ibkr_engine.constants import MKT_DATA_DELAYED, MKT_DATA_LIVE
    from ibkr_engine.models import Quote

    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = time.monotonic()
    broker._book_symbol = "AAPL"
    broker._mkt_data_type = MKT_DATA_LIVE
    broker._quotes["AAPL"] = Quote("AAPL", 1, 180.0, bid=179.98, ask=180.02, ts=datetime.now(timezone.utc), delayed=False, market_data_type=MKT_DATA_LIVE)
    broker._sync_book(t0)
    assert sess.count("reqMktDepth") == 0
    assert sess.count("reqTickByTickData") == 1
    req_id = broker._book_tape_req
    assert sess.args_for("reqTickByTickData")[0][2:] == ("AllLast", 0, False)

    ts0 = int(datetime(2026, 10, 8, 14, 30, 0, tzinfo=timezone.utc).timestamp())
    hist = [
        SimpleNamespace(time=ts0, price=180.00, size=100, exchange="ISLAND", tickAttribLast=SimpleNamespace(unreported=False, pastLimit=False), specialConditions=""),
        SimpleNamespace(time=ts0, price=180.02, size=50, exchange="ISLAND", tickAttribLast=SimpleNamespace(unreported=False, pastLimit=False), specialConditions=""),
    ]
    broker._on_tape_hist(req_id, hist, True)
    assert len(broker._book_ticks) == 2
    assert broker._book_ticks[0]["dir"] == "B"
    # 重叠边界内的完全一致首包跳过，而下一秒两笔同价同量实时流保留
    broker._on_tape(req_id, 180.02, 50, "ISLAND", ts0)
    assert len(broker._book_ticks) == 2
    broker._on_tape(req_id, 180.02, 50, "ISLAND", ts0 + 1)
    broker._on_tape(req_id, 180.02, 50, "ISLAND", ts0 + 1)
    assert len(broker._book_ticks) == 4
    assert broker._book_ticks[0]["dir"] == "B"

    # DELAYED 时逐笔方向一律为 N
    broker._quotes["AAPL"] = Quote("AAPL", 1, 180.0, delayed=True, market_data_type=MKT_DATA_DELAYED)
    broker._on_tape(req_id, 180.10, 10, "ISLAND", ts0 + 2)
    assert broker._book_ticks[0]["dir"] == "N"

    # 15s 内 A->B->A 切换遵守冷却，不再超频发 reqTickByTickData；10190 入退避
    broker.set_desk_market_data(["MSFT"], active=True, indices=False, book="MSFT")
    msft_req = broker._book_tape_req
    assert msft_req is not None
    broker._note_book_error(msft_req, 10190, "Max tick-by-tick streams", now=t0 + 5.0)
    assert broker._book_tape_req is None
    broker.set_desk_market_data(["AAPL"], active=True, indices=False, book="AAPL")
    assert sess.count("reqTickByTickData") == 2  # AAPL + MSFT, second AAPL blocked by 15s cooldown

    # 321 错误直接退避清空，不再二次重发 reqTickByTickData
    broker.set_desk_market_data(["NVDA"], active=True, indices=False, book="NVDA")
    nv_req = broker._book_tape_req
    before_321 = sess.count("reqTickByTickData")
    broker._note_book_error(nv_req, 321, "Validation error", now=t0 + 10.0)
    assert broker._book_tape_req is None
    assert sess.count("reqTickByTickData") == before_321


def test_book_tape_early_cancel_suppresses_300_reaps_zombie_stream_and_cancels_on_disconnect(cfg):
    from types import SimpleNamespace

    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = 1000.0
    broker.set_desk_market_data(["TSM"], active=True, indices=False, book="TSM")
    old_req = broker._book_tape_req
    assert old_req is not None
    assert sess.count("reqTickByTickData") == 1

    # 切走 book 触发早退订；若此时 IB 尚在 HMDS 阶段回了 300，不应记成 book-300 告警
    broker.set_desk_market_data([], active=False, indices=False, book="")
    assert broker._book_tape_req is None
    assert sess.count("cancelTickByTickData") == 1
    before_suppressed = broker._suppressed_late_cancel_errors
    broker.on_ib_error(old_req, 300, f"Can't find EId with tickerId:{old_req}")
    assert broker._suppressed_late_cancel_errors == before_suppressed + 1
    assert not any(a.get("key") == "book-300" for a in broker.ib_alarms())

    # 随后 HMDS 完成并转入实时推送：僵尸回调到达时必须自动补发 cancelTickByTickData 终结该流，且短时间内节流不刷屏
    hist = [SimpleNamespace(time=1796620992, price=135.98, size=9, exchange="ARCA", tickAttribLast=None, specialConditions="FTI")]
    broker._on_tape_hist(old_req, hist, True)
    assert sess.count("cancelTickByTickData") == 2
    assert sess.args_for("cancelTickByTickData")[-1] == (old_req,)
    # 1s 内连续多条僵尸逐笔不会重复轰炸 cancelTickByTickData
    broker._on_tape(old_req, 135.98, 9, "ARCA", 1796620992)
    assert sess.count("cancelTickByTickData") == 2

    # disconnect() 必须退订在途的逐笔流
    broker.set_desk_market_data(["AAPL"], active=True, indices=False, book="AAPL")
    live_req = broker._book_tape_req
    assert live_req is not None
    before_cancel = sess.count("cancelTickByTickData")
    broker.disconnect()
    assert sess.count("cancelTickByTickData") == before_cancel + 1
    assert sess.args_for("cancelTickByTickData")[-1] == (live_req,)


def test_farm_down_2103_2105_cleared_on_2104_2106_2107_hist_end_and_reconnect(cfg):
    object.__setattr__(cfg, "farm_down_alarm_sec", 60.0)
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    now = time.monotonic()

    # 1) 2105 超时触发 farm-down-2105，收到 2106 恢复应自动清除并退役
    broker.on_ib_error(-1, 2105, "HMDS data farm connection is broken:ushmds")
    broker._farm_down_since[2105] = now - 65.0
    broker.check_farm_alarms(now=now)
    assert any(a.get("key") == "farm-down-2105" for a in broker.ib_alarms())
    broker.on_ib_error(-1, 2106, "HMDS data farm connection is OK:ushmds")
    assert not any(a.get("key") == "farm-down-2105" for a in broker.ib_alarms())
    assert "farm-down-2105" in broker.monitor.take_retired_alarms()

    # 2) 2103 超时触发 farm-down-2103，收到 2104 恢复应自动清除并退役
    broker.on_ib_error(-1, 2103, "Market data farm connection is broken:usfarm")
    broker._farm_down_since[2103] = now - 65.0
    broker.check_farm_alarms(now=now)
    assert any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    broker.on_ib_error(-1, 2104, "Market data farm connection is OK:usfarm")
    assert not any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    assert "farm-down-2103" in broker.monitor.take_retired_alarms()

    # 3) 2107/2108 按需休眠态与 2119 连接中态：清理对应中断告警，且不写入 api_health 异常
    broker._farm_down_since[2105] = now - 65.0
    broker._farm_down_since[2103] = now - 65.0
    broker.check_farm_alarms(now=now)
    broker.on_ib_error(-1, 2107, "HMDS data farm connection is inactive but should be available upon demand.apachmds")
    broker.on_ib_error(-1, 2108, "Market data farm connection is inactive but should be available upon demand.usopt")
    broker.on_ib_error(-1, 2119, "Market data farm is connecting:usfarm")
    broker.on_ib_error(1074, 165, "历史市场数据服务查询消息:HMDS server connection was successful.")
    assert not any(a.get("key") in {"farm-down-2105", "farm-down-2103"} for a in broker.ib_alarms())
    retired = set(broker.monitor.take_retired_alarms())
    assert {"farm-down-2105", "farm-down-2103"}.issubset(retired)
    assert broker.api_health.snapshot()["anomalies"] == []
    assert 1074 not in broker._order_messages

    # 4) 实际收到 historicalDataEnd 回调时，自动清除残留的 farm-down-2105
    broker._farm_down_since[2105] = now - 65.0
    broker.check_farm_alarms(now=now)
    assert any(a.get("key") == "farm-down-2105" for a in broker.ib_alarms())
    broker._raw_session = None
    wrapper_sess = broker._make_session()._inner
    wrapper_sess.historicalDataEnd(1077, "20251207 08:27:54 US/Eastern", "20261207 08:27:54 US/Eastern")
    assert 2105 not in broker._farm_down_since
    assert not any(a.get("key") == "farm-down-2105" for a in broker.ib_alarms())
    assert "farm-down-2105" in broker.monitor.take_retired_alarms()

    # 5) _mark_connected() 重连时，残留的 2103/2105/2157 全部清除
    broker._farm_down_since[2103] = now - 65.0
    broker._farm_down_since[2105] = now - 65.0
    broker._secdef_farm_down_since = now - 65.0
    broker.check_farm_alarms(now=now)
    assert {"farm-down-2103", "farm-down-2105", "farm-down-2157"}.issubset(
        {a.get("key") for a in broker.ib_alarms()}
    )
    broker._session = sess
    broker._mark_connected(now=now + 1.0)
    assert broker._farm_down_since == {}
    assert not any(a.get("key") in {"farm-down-2103", "farm-down-2105", "farm-down-2157"} for a in broker.ib_alarms())
    retired_reconnect = set(broker.monitor.take_retired_alarms())
    assert {"farm-down-2103", "farm-down-2105", "farm-down-2157"}.issubset(retired_reconnect)


def test_cancelled_historical_data_suppresses_162_and_366_even_before_detail_pop(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)

    # 模拟 detail 仍持有在途 reqId 时主动发出 cancelHistoricalData
    now = time.monotonic()
    st = broker.detail._get("CRWV")
    st.bars_req = 1077
    broker.detail._by_req[1077] = ("CRWV", "bars")
    assert broker._send("cancelHistoricalData", 1077, now=now)
    before = broker._suppressed_late_cancel_errors

    # 迟到 162 回执到达：前置拦截，不产生 detail-162 告警、不写 order_messages、不记 api_health
    broker.on_ib_error(
        1077,
        162,
        "Historical Market Data Service error message:API historical data query cancelled: 1077",
    )
    assert broker._suppressed_late_cancel_errors == before + 1
    assert not broker.detail.owns(1077)
    assert st.bars_req is None
    assert not any(a.get("key") == "detail-162" for a in broker.ib_alarms())
    assert broker.api_health.snapshot()["anomalies"] == []

    # 同样验证 366（No historical data query found for ticker id）
    st.iv_bars_req = 1078
    broker.detail._by_req[1078] = ("CRWV", "ivbars")
    assert broker._send("cancelHistoricalData", 1078, now=now)
    broker.on_ib_error(1078, 366, "No historical data query found for ticker id:1078")
    assert broker._suppressed_late_cancel_errors == before + 2
    assert not broker.detail.owns(1078)
    assert st.iv_bars_req is None
    assert not any(a.get("key") == "detail-366" for a in broker.ib_alarms())
    assert broker.api_health.snapshot()["anomalies"] == []


def test_tick_by_tick_refreshes_api_health_stream_activity(cfg):
    broker = IbapiBroker(cfg)
    wrapper_sess = broker._make_session()._inner
    broker._connected = True
    broker._mkt_data_type = 1
    broker.api_health.note_connected(now_mono=10.0)
    broker.api_health._last_stream_tick_mono = 10.0
    before_live = broker.api_health._live_tick_count

    wrapper_sess.tickByTickAllLast(
        1074,
        2,
        1796650076,
        46.45,
        100,
        SimpleNamespace(pastLimit=False, unreported=False),
        "DRCTEDGE",
        "FT",
    )
    assert broker.api_health._last_stream_tick_mono > 10.0
    assert broker.api_health._live_tick_count == before_live + 1
    # 活跃流心跳已刷新，不触发 STREAM_SILENT_STALL
    assert (
        broker.api_health.check_stream_liveness(
            connected=True,
            session_closed=False,
            in_maintenance=False,
            active_stream_count=4,
            now_mono=broker.api_health._last_stream_tick_mono + 60.0,
        )
        is False
    )


def test_finra_form_t_outlier_kept_on_tape_without_polluting_quote_last(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker.set_desk_market_data(["CRWV"], active=True, indices=False, book="CRWV")
    req_id = broker._book_tape_req
    assert req_id is not None

    # 预置盘前实时 NBBO（46.38 x 46.41）与现价 46.39
    broker._quotes["CRWV"] = Quote(
        symbol="CRWV",
        con_id=0,
        last=46.39,
        bid=46.38,
        ask=46.41,
        high=46.50,
        low=46.30,
        market_data_type=1,
    )
    attrib = SimpleNamespace(unreported=False, pastLimit=False)

    # 1) NBBO 内的 FINRA Form-T 零售撮合成交：正常更新主价
    broker._on_tape(req_id, 46.40, 100.0, "FINRA", 1796650075, attrib=attrib, special="T")
    assert broker._quotes["CRWV"].last == 46.40

    # 2) 偏离 NBBO 之外的 FINRA Form-T 大宗暗盘打印（10000 @ 46.18）：保留在逐笔列表，但绝不污染主价/最低价/时段价
    broker._on_tape(req_id, 46.18, 10000.0, "FINRA", 1796650077, attrib=attrib, special="T")
    ticks = broker.book_view("CRWV")["ticks"]
    assert ticks[0]["px"] == 46.18 and ticks[0]["q"] == 10000.0 and ticks[0]["ex"] == "FINRA"
    assert broker._quotes["CRWV"].last == 46.40
    assert broker._quotes["CRWV"].low == 46.30
    marks = broker._session_marks.get("CRWV") or {}
    assert all(abs(float(v) - 46.18) > 1e-6 for k, v in marks.items() if k != "_day")

    # 3) 连续竞价交易所（NASDAQ）真实盘前成交：正常更新主价
    broker._on_tape(req_id, 46.35, 100.0, "NASDAQ", 1796650078, attrib=attrib, special="T")
    assert broker._quotes["CRWV"].last == 46.35
    assert broker._quotes["CRWV"].last_ts == 1796650078


def test_md_type_isolation_bbo_separation_out_of_order_45_and_unowned_cleanup(cfg):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from ibkr_engine.constants import (
        MKT_DATA_DELAYED_FROZEN,
        MKT_DATA_FROZEN,
        MKT_DATA_LIVE,
        TICK_ASK,
        TICK_BID,
        TICK_LAST,
        TICK_LAST_TIMESTAMP,
    )
    from ibkr_engine.models import effective_quote_price

    et = ZoneInfo("America/New_York")
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._mkt_data_type = MKT_DATA_LIVE

    # 1) _on_market_data_type 只改对应 req 报价，不污染全局或他股
    broker._req_symbols[101] = "AAPL"
    broker._req_symbols[102] = "MSFT"
    ts_live = int(datetime(2026, 12, 10, 18, 5, 0, tzinfo=et).timestamp())
    broker._on_tick(101, TICK_LAST, 210.0)
    broker._on_tick_string(101, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._on_tick(102, TICK_LAST, 420.0)
    broker._on_tick_string(102, TICK_LAST_TIMESTAMP, str(ts_live))

    broker._on_market_data_type(101, MKT_DATA_FROZEN)
    q_map = {q.symbol: q for q in broker.quotes()}
    assert q_map["AAPL"].market_data_type == MKT_DATA_FROZEN
    assert q_map["MSFT"].market_data_type == MKT_DATA_LIVE
    assert broker._mkt_data_type == MKT_DATA_LIVE

    # 未知 req_id 不连坐全市场标延时
    broker._on_market_data_type(9999, MKT_DATA_DELAYED_FROZEN)
    assert broker._mkt_data_type == MKT_DATA_LIVE
    assert {q.symbol: q for q in broker.quotes()}["MSFT"].delayed is False

    # 2) BID/ASK 不再混入 Quote.last；effective_quote_price 仍提供 mid 给估值
    broker._req_symbols[103] = "BBOONLY"
    broker._on_tick(103, TICK_BID, 50.0)
    broker._on_tick(103, TICK_ASK, 52.0)
    q_bbo = {q.symbol: q for q in broker.quotes()}["BBOONLY"]
    assert q_bbo.last == 0.0
    px, src, _d = effective_quote_price(q_bbo)
    assert px == pytest.approx(51.0) and src == "mid"

    # 3) 45 先于 4 到达时同样配对提交；迟到旧 45 绝不覆盖新价
    broker._req_symbols[104] = "RACE"
    ts_new = ts_live + 30
    broker._on_tick_string(104, TICK_LAST_TIMESTAMP, str(ts_new))
    broker._on_tick(104, TICK_LAST, 88.8)
    q_race = {q.symbol: q for q in broker.quotes()}["RACE"]
    assert q_race.last == 88.8 and q_race.last_ts == ts_new
    # 迟到旧时间戳 45 (ts_live) 绝不覆盖
    broker._on_tick(104, TICK_LAST, 77.7)
    broker._on_tick_string(104, TICK_LAST_TIMESTAMP, str(ts_live))
    q_race_after = {q.symbol: q for q in broker.quotes()}["RACE"]
    assert q_race_after.last == 88.8 and q_race_after.last_ts == ts_new

    # 4) 关注退订不误伤选股活跃线，无任何持有者退订后清理无主 _quotes 与 _session_marks
    broker.set_desk_market_data(["BRK.B", "TEMP"], active=True, indices=False)
    broker.set_watchlist_market_data(["BRK.B"], active=True)
    req_temp = broker._picks_owned["TEMP"]
    broker._on_tick(req_temp, TICK_LAST, 123.4)
    broker._on_tick_string(req_temp, TICK_LAST_TIMESTAMP, str(ts_new))
    assert any(q.symbol == "TEMP" for q in broker.quotes())
    assert "TEMP" in broker.session_marks()

    # 关注页退出：BRK.B 仍被选股占用，不能被关注页退订误取消
    cancels_before = sess.count("cancelMktData")
    broker.set_watchlist_market_data([], active=False)
    assert sess.count("cancelMktData") == cancels_before
    assert "BRK.B" in broker._picks_owned

    # 选股页退出：TEMP 无任何活跃持有者，必须取消并清理无主 _quotes 与 _session_marks
    broker.set_desk_market_data([], active=False, indices=False)
    assert sess.count("cancelMktData") > cancels_before
    assert all(q.symbol != "TEMP" for q in broker.quotes())
    assert "TEMP" not in broker.session_marks()

    # 5) 回归守门：_on_tape 不将冻结 BBO 改标 LIVE；detail on_tick_string 迟到不刷新 quote_at；pend price 过期不误配
    from ibkr_engine.constants import MKT_DATA_FROZEN, TICK_BID, TICK_ASK
    import time as _time

    broker._req_symbols[777] = "FRZN"
    broker._on_market_data_type(777, MKT_DATA_FROZEN)
    broker._on_tick(777, TICK_BID, 100.0)
    broker._on_tick(777, TICK_ASK, 100.5)
    broker._book_symbol = "FRZN"
    broker._book_tape_req = 778
    broker._book_tape_gen = 1
    broker._on_tape(778, 100.2, 10, "NASDAQ", "1796944020")
    q_frzn = next(q for q in broker.quotes() if q.symbol == "FRZN")
    assert q_frzn.last == 100.2
    assert q_frzn.market_data_type == MKT_DATA_FROZEN

    # 首笔成交前仅先收到 marketDataType=2 且尚无 Quote 时，首笔 tape 仍保留 FROZEN
    broker._req_symbols[776] = "FRZ0"
    broker._on_market_data_type(776, MKT_DATA_FROZEN)
    broker._book_symbol = "FRZ0"
    broker._book_tape_req = 775
    broker._book_tape_gen = 1
    broker._on_tape(775, 99.5, 10, "NASDAQ", "1796944020")
    q_frz0 = next(q for q in broker.quotes() if q.symbol == "FRZ0")
    assert q_frz0.last == 99.5 and q_frz0.market_data_type == MKT_DATA_FROZEN

    # detail on_tick_string 浮点 quote_at（生产实际类型）在旧 tick 45 到来时同样不刷新
    from ibkr_engine.ib.detail_feed import DetailFeed

    df = DetailFeed(cfg.data_dir / "detail_cache")
    df.want("OLDQ")
    st_d = df._syms["OLDQ"]
    st_d.stream_req = 801
    df._by_req[801] = ("OLDQ", "stream")
    st_d.quote = {"last": 50.0, "last_ts": ts_live - 100}
    st_d.quote_at = float(ts_live)
    df.on_tick_string(801, TICK_LAST_TIMESTAMP, str(ts_live - 10))
    assert st_d.quote_at == float(ts_live)

    # 乱序 600ms 延迟配对成功（<=5s TTL）；超过 TTL(>5s) 不误消费后续 45
    broker._req_symbols[780] = "JITR"
    broker._on_tick(780, TICK_LAST, 100.0)
    broker._on_tick_string(780, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._on_tick(780, TICK_LAST, 101.0)
    gen_cur = int(getattr(broker, "_connect_gen", 0) or 0)
    broker._req_trade_pending[(gen_cur, 780, False)]["price_mono"] = _time.monotonic() - 0.6
    broker._on_tick_string(780, TICK_LAST_TIMESTAMP, str(ts_new))
    q_jitr = next(q for q in broker.quotes() if q.symbol == "JITR")
    assert q_jitr.last == 101.0 and q_jitr.last_ts == ts_new

    broker._req_symbols[779] = "PAIR"
    broker._on_tick(779, TICK_LAST, 100.0)
    broker._on_tick_string(779, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._on_tick(779, TICK_LAST, 101.0)
    broker._req_trade_pending[(gen_cur, 779, False)]["price_mono"] = _time.monotonic() - 6.0
    broker._on_tick_string(779, TICK_LAST_TIMESTAMP, str(ts_new))
    broker._on_tick(779, TICK_LAST, 102.0)
    q_pair = next(q for q in broker.quotes() if q.symbol == "PAIR")
    assert q_pair.last == 102.0 and q_pair.last_ts == ts_new

    # BBO 刷新不得把过期 Quote.close 的 close_ts 冲成当天
    from datetime import timezone as _tz2
    old_dec4 = Quote("COLD", 781, 0.0, close=88.0, ts=datetime(2026, 12, 4, 21, 0, tzinfo=_tz2.utc))
    with broker._lock:
        broker._quotes["COLD"] = old_dec4
    broker._req_symbols[781] = "COLD"
    broker._on_tick(781, TICK_BID, 90.0)
    q_cold = next(q for q in broker.quotes() if q.symbol == "COLD")
    assert q_cold.close_ts == int(datetime(2026, 12, 4, 21, 0, tzinfo=_tz2.utc).timestamp())

    # 6) md_type=2 后先来成交量 tick(_on_size) 再来首笔 tape -> 仍保留 FROZEN，且 tape 推进后迟到 45 不拿旧 committed_price 100 覆盖 110
    from ibkr_engine.constants import TICK_VOLUME

    broker._req_symbols[782] = "VOLF"
    broker._on_market_data_type(782, MKT_DATA_FROZEN)
    broker._on_size(782, TICK_VOLUME, 500)
    broker._book_symbol = "VOLF"
    broker._book_tape_req = 783
    broker._book_tape_gen = 1
    broker._on_tape(783, 88.5, 10, "NASDAQ", str(ts_live))
    q_volf = next(q for q in broker.quotes() if q.symbol == "VOLF")
    assert q_volf.last == 88.5 and q_volf.market_data_type == MKT_DATA_FROZEN

    broker._req_symbols[784] = "TAPEOVR"
    broker._on_tick(784, TICK_LAST, 100.0)
    broker._on_tick_string(784, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._book_symbol = "TAPEOVR"
    broker._book_tape_req = 785
    broker._book_tape_gen = 1
    broker._on_tape(785, 110.0, 10, "NASDAQ", str(ts_live + 1))
    broker._on_tick_string(784, TICK_LAST_TIMESTAMP, str(ts_live + 2))
    q_to = next(q for q in broker.quotes() if q.symbol == "TAPEOVR")
    assert q_to.last == 110.0

    # 7) 跨 20:00 换日首笔夜盘成交后 session_marks_detail 仍保留 prev_day 盘后价
    ts_1950 = int(datetime(2026, 12, 10, 19, 50, 0, tzinfo=et).timestamp())
    ts_2101 = int(datetime(2026, 12, 10, 21, 1, 0, tzinfo=et).timestamp())
    broker._req_symbols[786] = "OVNK"
    broker._on_tick(786, TICK_LAST, 90.0)
    broker._on_tick_string(786, TICK_LAST_TIMESTAMP, str(ts_1950))
    broker._on_tick(786, TICK_LAST, 95.0)
    broker._on_tick_string(786, TICK_LAST_TIMESTAMP, str(ts_2101))
    det_ov = broker.session_marks_detail()["OVNK"]
    assert det_ov["prev_day"]["day"] == "2026-12-10"
    assert det_ov["prev_day"]["slots"]["post"][0] == 90.0

    # 8) 夜盘 md_type=4 下首个 _on_size 保留 md_type=4；_on_size/_set_implied_vol 不冲掉旧 Quote.close_ts
    from ibkr_engine.constants import TICK_OPTION_IMPLIED_VOL

    broker._overnight_req[787] = "OVNSZ"
    broker._on_market_data_type(787, MKT_DATA_DELAYED_FROZEN)
    broker._on_size(787, TICK_VOLUME, 200)
    q_ovnsz = next(q for q in broker.overnight_quotes() if q.symbol == "OVNSZ")
    assert q_ovnsz.market_data_type == MKT_DATA_DELAYED_FROZEN and q_ovnsz.delayed is True

    old_cs = Quote("CSZ", 788, 0.0, close=77.0, ts=datetime(2026, 12, 4, 21, 0, tzinfo=_tz2.utc))
    with broker._lock:
        broker._quotes["CSZ"] = old_cs
    broker._req_symbols[788] = "CSZ"
    broker._on_size(788, TICK_VOLUME, 100)
    broker._on_tick(788, TICK_OPTION_IMPLIED_VOL, 0.35)
    broker._on_tick(788, TICK_BID, 78.0)
    q_csz = next(q for q in broker.quotes() if q.symbol == "CSZ")
    assert q_csz.close_ts == int(datetime(2026, 12, 4, 21, 0, tzinfo=_tz2.utc).timestamp())

    # 9) 100 @ T 后迟到 45=T-10 与紧随的旧价 LAST=88 必须一并丢弃，绝不把 88 错挂到 T+10；随后新成交 110 @ T+10 正常提交
    broker._req_symbols[789] = "STALETS"
    broker._on_tick(789, TICK_LAST, 100.0)
    broker._on_tick_string(789, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._on_tick_string(789, TICK_LAST_TIMESTAMP, str(ts_live - 10))
    broker._on_tick(789, TICK_LAST, 88.0)
    broker._on_tick_string(789, TICK_LAST_TIMESTAMP, str(ts_live + 10))
    assert next(q for q in broker.quotes() if q.symbol == "STALETS").last == 100.0
    assert (broker.session_marks().get("STALETS") or {}).get("post") != 88.0
    broker._on_tick(789, TICK_LAST, 110.0)
    q_st = next(q for q in broker.quotes() if q.symbol == "STALETS")
    assert q_st.last == 110.0 and q_st.last_ts == ts_live + 10

    # LAST=88 -> 45(4102444800 异常未来) -> 45(T+1) 同样必须一并丢弃 88，不得挂成 88@T+1
    broker._req_symbols[815] = "FUT88"
    broker._on_tick(815, TICK_LAST, 100.0)
    broker._on_tick_string(815, TICK_LAST_TIMESTAMP, str(ts_live))
    broker._on_tick(815, TICK_LAST, 88.0)
    broker._on_tick_string(815, TICK_LAST_TIMESTAMP, "4102444800")
    broker._on_tick_string(815, TICK_LAST_TIMESTAMP, str(ts_live + 15))
    assert next(q for q in broker.quotes() if q.symbol == "FUT88").last == 100.0
    broker._on_tick(815, TICK_LAST, 101.0)
    assert next(q for q in broker.quotes() if q.symbol == "FUT88").last == 101.0

    # 10) 100 @ T 后先到 45=T+20 再到 LAST=120 时，必须发布 120 @ T+20（不能只留在 100 @ T+20）；重复同价 TICK_CLOSE 不刷近 close_ts
    broker._on_tick_string(789, TICK_LAST_TIMESTAMP, str(ts_live + 20))
    broker._on_tick(789, TICK_LAST, 120.0)
    q_st2 = next(q for q in broker.quotes() if q.symbol == "STALETS")
    assert q_st2.last == 120.0 and q_st2.last_ts == ts_live + 20

    with broker._lock:
        broker._quotes["OLDCLOSE"] = Quote("OLDCLOSE", 790, 0.0, close=95.0, close_ts=1796914800)
    broker._req_symbols[790] = "OLDCLOSE"
    broker._on_tick(790, TICK_CLOSE, 95.0)
    q_oc = next(q for q in broker.quotes() if q.symbol == "OLDCLOSE")
    assert q_oc.close_ts == 1796914800

    # 11) broker 路径 68=90 -> md_type=1 -> 45=T+1 不得留 90 为 live；TICK_CLOSE 95->120 记录 prev_ib_close=95
    from ibkr_engine.constants import TICK_DELAYED_LAST

    broker._req_symbols[791] = "DEL2LIVE"
    broker._on_tick(791, TICK_DELAYED_LAST, 90.0)
    broker._on_market_data_type(791, MKT_DATA_LIVE)
    broker._on_tick_string(791, TICK_LAST_TIMESTAMP, str(ts_live + 10))
    q_d2l = next(q for q in broker.quotes() if q.symbol == "DEL2LIVE")
    assert q_d2l.last == 0.0 and q_d2l.last_ts == 0

    with broker._lock:
        broker._quotes["CHGC"] = Quote("CHGC", 792, 110.0, close=95.0, close_ts=int(datetime(2026, 12, 9, 17, 0, tzinfo=et).timestamp()))
    broker._req_symbols[792] = "CHGC"
    broker._on_tick(792, TICK_CLOSE, 120.0)
    det_chgc = broker.session_marks_detail().get("CHGC") or {}
    assert det_chgc.get("prev_ib_close") and det_chgc["prev_ib_close"][0] == 95.0

    # 12) live 请求上 68=90 -> live BID=91 -> marketDataType(1) -> 45=T 不得把 90 留成 live；冻结 LAST=90+45=T -> md_type=1 须清掉冻结 session_marks
    broker._req_symbols[793] = "BIDMASK"
    broker._on_market_data_type(793, MKT_DATA_LIVE)
    broker._on_tick(793, TICK_DELAYED_LAST, 90.0)
    broker._on_tick(793, TICK_BID, 91.0)
    broker._on_market_data_type(793, MKT_DATA_LIVE)
    broker._on_tick_string(793, TICK_LAST_TIMESTAMP, str(ts_live + 10))
    q_bm = next(q for q in broker.quotes() if q.symbol == "BIDMASK")
    assert q_bm.last == 0.0 and q_bm.last_ts == 0

    broker._req_symbols[794] = "FRZSCRUB"
    broker._on_market_data_type(794, MKT_DATA_FROZEN)
    ts_rth = int(datetime(2026, 12, 10, 14, 0, 0, tzinfo=et).timestamp())
    broker._on_tick(794, TICK_LAST, 90.0)
    broker._on_tick_string(794, TICK_LAST_TIMESTAMP, str(ts_rth))
    assert broker.session_marks().get("FRZSCRUB", {}).get("rth") == 90.0
    broker._on_market_data_type(794, MKT_DATA_LIVE)
    assert "rth" not in (broker.session_marks().get("FRZSCRUB") or {})

    # 延时 BID=100 / ASK=110 / LAST=90 切 live 后必须清掉非 live 盘口，持仓重估不得返回 live mid (105, "mid", False)
    from ibkr_engine.constants import TICK_DELAYED_ASK, TICK_DELAYED_BID

    broker._req_symbols[795] = "DLYMID"
    broker._on_market_data_type(795, 3)
    broker._on_tick(795, TICK_DELAYED_BID, 100.0)
    broker._on_tick(795, TICK_DELAYED_ASK, 110.0)
    broker._on_tick(795, TICK_DELAYED_LAST, 90.0)
    broker._on_market_data_type(795, MKT_DATA_LIVE)
    q_dm = next(q for q in broker.quotes() if q.symbol == "DLYMID")
    assert q_dm.bid == 0.0 and q_dm.ask == 0.0 and q_dm.last == 0.0
    assert effective_quote_price(q_dm) == (0.0, "none", False)

    # 迟到 45=T-1 必须一并丢弃配对前的挂起 LAST=110，T+1 到来时绝不先把 110 错挂成 T+1；随后新成交 120 才按 T+1 提交
    broker._req_symbols[796] = "LATEKEEP"
    ts_base = int(datetime(2026, 12, 10, 15, 0, 0, tzinfo=et).timestamp())
    broker._on_tick(796, TICK_LAST, 100.0)
    broker._on_tick_string(796, TICK_LAST_TIMESTAMP, str(ts_base))
    broker._on_tick(796, TICK_LAST, 110.0)
    broker._on_tick_string(796, TICK_LAST_TIMESTAMP, str(ts_base - 1))
    broker._on_tick_string(796, TICK_LAST_TIMESTAMP, str(ts_base + 1))
    q_lk = next(q for q in broker.quotes() if q.symbol == "LATEKEEP")
    assert q_lk.last == 100.0 and q_lk.last_ts == ts_base
    broker._on_tick(796, TICK_LAST, 120.0)
    q_lk2 = next(q for q in broker.quotes() if q.symbol == "LATEKEEP")
    assert q_lk2.last == 120.0 and q_lk2.last_ts == ts_base + 1

    # 冻结 RTH 90 / POST 92 跨日滚入 prev_day 后再切 live，必须连同 prev_day 与 prev_rth 一起清干净
    broker._req_symbols[797] = "FRZROLL"
    broker._on_market_data_type(797, MKT_DATA_FROZEN)
    ts_d1_rth = int(datetime(2026, 12, 9, 15, 30, 0, tzinfo=et).timestamp())
    ts_d1_post = int(datetime(2026, 12, 9, 17, 30, 0, tzinfo=et).timestamp())
    ts_d2_ovn = int(datetime(2026, 12, 9, 21, 0, 0, tzinfo=et).timestamp())
    broker._on_tick(797, TICK_LAST, 90.0)
    broker._on_tick_string(797, TICK_LAST_TIMESTAMP, str(ts_d1_rth))
    broker._on_tick(797, TICK_LAST, 92.0)
    broker._on_tick_string(797, TICK_LAST_TIMESTAMP, str(ts_d1_post))
    broker._on_tick(797, TICK_LAST, 93.0)
    broker._on_tick_string(797, TICK_LAST_TIMESTAMP, str(ts_d2_ovn))
    md_roll = broker.session_marks_detail().get("FRZROLL") or {}
    assert (md_roll.get("prev_day") or {}).get("slots", {}).get("post", (0,))[0] == 92.0
    broker._on_market_data_type(797, MKT_DATA_LIVE)
    md_after = broker.session_marks_detail().get("FRZROLL") or {}
    assert md_after.get("prev_day") is None and md_after.get("prev_rth") is None and md_after.get("last_verified") is None

    # 延时 TICK_DELAYED_CLOSE=90 切 live 后必须清掉，不得由 (90, "close", True) 变成 (90, "close", False)
    from ibkr_engine.constants import TICK_DELAYED_CLOSE

    broker._req_symbols[798] = "DLYCLS"
    broker._on_market_data_type(798, 3)
    broker._on_tick(798, TICK_DELAYED_CLOSE, 90.0)
    assert effective_quote_price(next(q for q in broker.quotes() if q.symbol == "DLYCLS")) == (90.0, "close", True)
    broker._on_market_data_type(798, MKT_DATA_LIVE)
    assert effective_quote_price(next(q for q in broker.quotes() if q.symbol == "DLYCLS")) == (0.0, "none", False)

    # 同一请求在 LAST 与 45 之间重复收到相同 md=1 时，不得清掉排队中的成交
    broker._req_symbols[799] = "REPMD"
    broker._on_market_data_type(799, MKT_DATA_LIVE)
    broker._on_tick(799, TICK_LAST, 115.0)
    broker._on_market_data_type(799, MKT_DATA_LIVE)
    broker._on_tick_string(799, TICK_LAST_TIMESTAMP, str(ts_base + 5))
    q_rep = next(q for q in broker.quotes() if q.symbol == "REPMD")
    assert q_rep.last == 115.0 and q_rep.last_ts == ts_base + 5

    # 超范围时间戳 1e30 不得写入 Quote.last_ts 也不得引发 OverflowError
    broker._on_tick_string(799, TICK_LAST_TIMESTAMP, "1e30")
    q_after_big = next(q for q in broker.quotes() if q.symbol == "REPMD")
    assert q_after_big.last == 115.0 and q_after_big.last_ts == ts_base + 5

    # reqMktData 抛 BrokenPipeError 后必须回滚订阅登记，允许后续重试发出第二次订阅
    class _PipeFailSess(RecordingSession):
        def __init__(self):
            super().__init__()
            self.fail_once = True

        def reqMktData(self, *args, **kwargs):
            self.calls.append(("reqMktData", args))
            if self.fail_once:
                self.fail_once = False
                raise BrokenPipeError("broken pipe")

    sess_pf = _PipeFailSess()
    broker_pf = _broker(cfg, sess_pf)
    broker_pf._connected = True
    plan = {"cancel": [], "release": [], "subscribe": ["QQQ"], "sec_type": "STK", "exchange": "SMART"}
    with pytest.raises(BrokenPipeError):
        broker_pf._apply_symbol_plan(plan, broker_pf._picks_owned, now=1.0)
    assert "QQQ" not in broker_pf._picks_owned
    broker_pf._apply_symbol_plan(plan, broker_pf._picks_owned, now=2.0)
    assert sess_pf.count("reqMktData") == 2 and "QQQ" in broker_pf._picks_owned

    # 13) 延时收盘 90 曾给持仓估值 -> 切 live 后 _revalue_positions_locked 必须清零延迟估值，不能保留 (90, 'close', True)
    from ibkr_engine.models import Position

    with broker._lock:
        broker._positions["DLYPOS:8801"] = Position("DLYPOS", 8801, qty=10.0, avg_cost=80.0, multiplier=1.0, account="DU1")
    broker._req_symbols[800] = "DLYPOS"
    broker._on_market_data_type(800, 3)
    broker._on_tick(800, TICK_DELAYED_CLOSE, 90.0)
    pos_d = next(p for p in broker.positions() if p.symbol == "DLYPOS")
    assert pos_d.market_price == 90.0 and pos_d.delayed is True and pos_d.market_value == 900.0
    broker._on_market_data_type(800, MKT_DATA_LIVE)
    pos_l = next(p for p in broker.positions() if p.symbol == "DLYPOS")
    assert pos_l.market_price == 0.0 and pos_l.market_value == 0.0 and pos_l.delayed is False and pos_l.price_source == "none"

    # 14) 持仓底层 _sync_underlying_market_data 遇 BrokenPipeError 必须回滚 _iv_extra/_req_symbols 允许重试
    sess_hp = _PipeFailSess()
    broker_hp = _broker(cfg, sess_hp)
    with broker_hp._lock:
        broker_hp._positions["AAPL:265598"] = Position("AAPL", 265598, qty=10.0, avg_cost=150.0, account="DU1")
    with pytest.raises(BrokenPipeError):
        broker_hp._sync_underlying_market_data(now=1.0)
    assert "AAPL" not in broker_hp._iv_extra
    broker_hp._sync_underlying_market_data(now=2.0)
    assert sess_hp.count("reqMktData") == 2 and "AAPL" in broker_hp._iv_extra

    # 15) 远未来时间戳 4102444800 (2100年) 必须被拒绝，不得阻断随后正常的 2026 成交
    broker._req_symbols[801] = "FUT45"
    broker._on_tick(801, TICK_LAST, 100.0)
    broker._on_tick_string(801, TICK_LAST_TIMESTAMP, str(ts_base))
    broker._on_tick(801, TICK_LAST, 105.0)
    broker._on_tick_string(801, TICK_LAST_TIMESTAMP, "4102444800")
    broker._on_tick(801, TICK_LAST, 120.0)
    broker._on_tick_string(801, TICK_LAST_TIMESTAMP, str(ts_base + 10))
    q_fut = next(q for q in broker.quotes() if q.symbol == "FUT45")
    assert q_fut.last == 120.0 and q_fut.last_ts == ts_base + 10

    # 16) 夜盘回放 12-09 22:00 成交不得按收到时间 (12-10夜盘->12-11) 错算进 12-11 新日 marks
    broker._overnight_req[802] = "OVNOLD"
    ts_dec9_ovn = int(datetime(2026, 12, 9, 22, 0, 0, tzinfo=et).timestamp())
    broker._on_tick(802, TICK_LAST, 100.0)
    broker._on_tick_string(802, TICK_LAST_TIMESTAMP, str(ts_dec9_ovn))
    assert (broker.session_marks().get("OVNOLD") or {}).get("_day") == "2026-12-10"
    assert (next(q for q in broker.overnight_quotes() if q.symbol == "OVNOLD").last_ts) == ts_dec9_ovn

    # 17) 未来+1天 tick 45 与 tape 未来 4102444800 均被拒绝；88@T-1 后紧跟先到 45=T+1 再到 LAST=101 必须保留 101@T+1；夜盘冻结 pending 90 切 live 被清；延时 90->110 prev_ib_close 切 live 被清
    day_ahead_ts = int(time.time()) + 86400
    broker._on_tick(801, TICK_LAST, 105.0)
    broker._on_tick_string(801, TICK_LAST_TIMESTAMP, str(day_ahead_ts))
    broker._on_tick(801, TICK_LAST, 121.0)
    broker._on_tick_string(801, TICK_LAST_TIMESTAMP, str(ts_base + 15))
    assert next(q for q in broker.quotes() if q.symbol == "FUT45").last == 121.0

    broker._req_symbols[803] = "TAPEFUT"
    broker._on_tick(803, TICK_LAST, 105.0)
    broker._on_tick_string(803, TICK_LAST_TIMESTAMP, str(ts_base))
    broker._book_symbol = "TAPEFUT"
    broker._book_tape_req = 804
    broker._book_tape_gen = 1
    broker._on_tape(804, 199.0, 10, "NASDAQ", "4102444800")
    broker._on_tick(803, TICK_LAST, 120.0)
    broker._on_tick_string(803, TICK_LAST_TIMESTAMP, str(ts_base + 5))
    assert next(q for q in broker.quotes() if q.symbol == "TAPEFUT").last == 120.0

    broker._req_symbols[805] = "RECLM"
    broker._on_tick(805, TICK_LAST, 100.0)
    broker._on_tick_string(805, TICK_LAST_TIMESTAMP, str(ts_base))
    broker._on_tick(805, TICK_LAST, 88.0)
    broker._on_tick_string(805, TICK_LAST_TIMESTAMP, str(ts_base - 1))
    broker._on_tick_string(805, TICK_LAST_TIMESTAMP, str(ts_base + 1))
    assert next(q for q in broker.quotes() if q.symbol == "RECLM").last == 100.0
    broker._on_tick(805, TICK_LAST, 101.0)
    q_rc = next(q for q in broker.quotes() if q.symbol == "RECLM")
    assert q_rc.last == 101.0 and q_rc.last_ts == ts_base + 1

    broker._overnight_req[806] = "OVNFRZ"
    broker._on_market_data_type(806, MKT_DATA_FROZEN)
    broker._on_tick(806, TICK_LAST, 90.0)
    broker._on_market_data_type(806, MKT_DATA_LIVE)
    broker._on_tick_string(806, TICK_LAST_TIMESTAMP, str(ts_base + 10))
    assert next(q for q in broker.overnight_quotes() if q.symbol == "OVNFRZ").last == 0.0

    broker._req_symbols[807] = "DLYPIB"
    broker._on_market_data_type(807, 3)
    broker._on_tick(807, TICK_DELAYED_CLOSE, 90.0)
    broker._on_tick(807, TICK_DELAYED_CLOSE, 110.0)
    assert (broker.session_marks_detail().get("DLYPIB") or {}).get("prev_ib_close")[0] == 90.0
    broker._on_market_data_type(807, MKT_DATA_LIVE)
    assert (broker.session_marks_detail().get("DLYPIB") or {}).get("prev_ib_close") is None

    # 18) 未来 tape 4102444800 不得写入 2099-12-31 逐笔或清空当日累计资金流；夜盘同支持 100@T->88->T-1->T+1->101；默认冻结模式下未先发 md=2 的 LAST=90 切 live 被清
    broker._req_symbols[808] = "TAPEFLOW"
    broker._book_symbol = "TAPEFLOW"
    broker._book_tape_req = 809
    broker._book_tape_gen = 1
    broker._on_tick(808, TICK_BID, 104.0)
    broker._on_tick(808, TICK_ASK, 105.0)
    broker._on_tape(809, 105.0, 100.0, "NASDAQ", str(ts_base))
    bk_before = broker.book_view(symbol="TAPEFLOW")
    flow_before = bk_before["flow"]["day"]
    ticks_before = len(bk_before["ticks"])
    assert flow_before != "" and ticks_before >= 1
    broker._on_tape(809, 199.0, 50.0, "NASDAQ", "4102444800")
    bk_after = broker.book_view(symbol="TAPEFLOW")
    assert len(bk_after["ticks"]) == ticks_before and bk_after["flow"]["day"] == flow_before
    broker._on_tape(809, 120.0, 10.0, "NASDAQ", str(ts_base + 2))
    assert next(q for q in broker.quotes() if q.symbol == "TAPEFLOW").last == 120.0

    broker._overnight_req[810] = "OVNREC"
    broker._on_tick(810, TICK_LAST, 100.0)
    broker._on_tick_string(810, TICK_LAST_TIMESTAMP, str(ts_base))
    broker._on_tick(810, TICK_LAST, 88.0)
    broker._on_tick_string(810, TICK_LAST_TIMESTAMP, str(ts_base - 1))
    broker._on_tick_string(810, TICK_LAST_TIMESTAMP, str(ts_base + 1))
    assert next(q for q in broker.overnight_quotes() if q.symbol == "OVNREC").last == 100.0
    broker._on_tick(810, TICK_LAST, 101.0)
    q_or = next(q for q in broker.overnight_quotes() if q.symbol == "OVNREC")
    assert q_or.last == 101.0 and q_or.last_ts == ts_base + 1

    broker_def = _broker(cfg, RecordingSession())
    assert broker_def._mkt_data_type == MKT_DATA_FROZEN
    broker_def._req_symbols[811] = "DEFFRZ"
    broker_def._overnight_req[812] = "DEFOVN"
    broker_def._on_tick(811, TICK_LAST, 90.0)
    broker_def._on_tick(812, TICK_LAST, 90.0)
    broker_def._on_market_data_type(811, MKT_DATA_LIVE)
    broker_def._on_market_data_type(812, MKT_DATA_LIVE)
    broker_def._on_tick_string(811, TICK_LAST_TIMESTAMP, str(ts_base + 10))
    broker_def._on_tick_string(812, TICK_LAST_TIMESTAMP, str(ts_base + 10))
    assert next(q for q in broker_def.quotes() if q.symbol == "DEFFRZ").last == 0.0
    assert next(q for q in broker_def.overnight_quotes() if q.symbol == "DEFOVN").last == 0.0

    # 冻结 BBO 90/92 估值 mid=91 切 live 清空盘口后，持仓 valuation 不得滞留 91 mid
    broker._req_symbols[813] = "FRZMID"
    broker._positions["DU1:FRZMID"] = Position("FRZMID", 813, 10.0, avg_cost=90.0, market_price=0.0, market_value=0.0, unrealized_pnl=0.0, account="DU1", price_source="none")
    broker._on_market_data_type(813, MKT_DATA_FROZEN)
    broker._on_tick(813, TICK_BID, 90.0)
    broker._on_tick(813, TICK_ASK, 92.0)
    p_mid = next(p for p in broker.positions() if p.symbol == "FRZMID")
    assert p_mid.market_price == pytest.approx(91.0) and p_mid.price_source == "mid"
    broker._on_market_data_type(813, MKT_DATA_LIVE)
    p_cleared = next(p for p in broker.positions() if p.symbol == "FRZMID")
    assert p_cleared.market_price == 0.0 and p_cleared.price_source == "none"

    # _on_tape_hist 遇到未来 4102444800 时必须丢弃该历史异常笔，绝不冲掉当日累计成交流
    broker._book_symbol = "THFUT"
    broker._book_tape_req = 814
    broker._book_tape_gen = 1
    broker._book_tape_reqs[814] = (1, "THFUT", True)
    broker._on_tape(814, 100.0, 50, "NASDAQ", str(ts_base))
    bv_before = broker.book_view(symbol="THFUT")
    ticks_th_before = len(bv_before["ticks"])
    broker._on_tape_hist(
        814,
        [SimpleNamespace(time=4102444800, price=500.0, size=100, exchange="NASDAQ", tickAttribLast=None, specialConditions="")],
        True,
    )
    broker._on_tape(814, 120.0, 20, "NASDAQ", str(ts_base + 5))
    bv_after = broker.book_view(symbol="THFUT")
    assert len(bv_after["ticks"]) == ticks_th_before + 1 and bv_after["flow"]["day"] == bv_before["flow"]["day"]
    assert all(int(t.get("ts") or 0) != 4102444800 for t in broker._book_ticks)

    # md=1 下未配 45 的 LAST=90 给持仓估值 "last" 后，重复 md=1 清掉 Quote.last=0.0 时持仓估值也必须清零
    broker._req_symbols[816] = "LASTSCRUB"
    broker._positions["DU1:LASTSCRUB"] = Position("LASTSCRUB", 816, 10.0, avg_cost=80.0, market_price=0.0, account="DU1", price_source="none")
    broker._on_market_data_type(816, MKT_DATA_LIVE)
    broker._on_tick(816, TICK_LAST, 90.0)
    assert next(p for p in broker.positions() if p.symbol == "LASTSCRUB").price_source == "last"
    broker._on_market_data_type(816, MKT_DATA_LIVE)
    p_ls = next(p for p in broker.positions() if p.symbol == "LASTSCRUB")
    assert next(q for q in broker.quotes() if q.symbol == "LASTSCRUB").last == 0.0
    assert p_ls.market_price == 0.0 and p_ls.price_source == "none"


def test_degraded_and_usfarm_2103_marks_stale_and_resubscribes_orphan_streams_on_1102(cfg):
    """1100/2103 usfarm 降级期新开的 0-tick 选股与逐笔孤儿流，须等 1102 与 usfarm 均恢复后原子单次补订，且不动断流前常驻流。"""
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    t0 = time.monotonic()
    broker._mark_connected(now=t0)
    broker.subscribe([ContractSpec("SNDK", 101)], now=t0)
    sndk_req_before = next(rid for rid, sym in broker._req_symbols.items() if sym == "SNDK")

    # 1) hfarm + usfarm 2103 + 1100
    broker.on_ib_error(-1, 2103, "市场数据场连接中断:hfarm")
    broker.on_ib_error(-1, 2103, "市场数据场连接中断:usfarm")
    broker.on_ib_error(-1, 1100, "Connectivity between IB and Trader Workstation has been lost")
    assert broker.connectivity_state() == "degraded"

    # 2) 降级黑洞窗口内打开 #picks 选股与逐笔流（均 0 tick）
    broker.set_desk_market_data(["NVDA", "GOOGL"], active=True, indices=False, book="NVDA")
    nvda_req_1 = next(rid for rid, sym in broker._req_symbols.items() if sym == "NVDA")
    googl_req_1 = next(rid for rid, sym in broker._req_symbols.items() if sym == "GOOGL")
    tape_req_1 = broker._book_tape_req
    assert tape_req_1 is not None

    mkt_before_recovery = sess.count("reqMktData")
    tape_before_recovery = sess.count("reqTickByTickData")

    # 3) 先收 1102（但 usfarm 仍中断），再收 hfarm 2104 与 usopt 2108（demand.usopt 不误清 usfarm）：仍属 degraded，绝不提前重订
    broker.on_ib_error(-1, 1102, "Connectivity has been restored - data maintained.")
    assert broker.connectivity_state() == "degraded"
    broker.on_ib_error(-1, 2104, "市场数据场连接正常:hfarm")
    assert broker.connectivity_state() == "degraded"
    broker.on_ib_error(-1, 2108, "Market data farm connection is inactive but should be available upon demand.usopt")
    assert broker.connectivity_state() == "degraded"
    assert sess.count("reqMktData") == mkt_before_recovery
    assert sess.count("reqTickByTickData") == tape_before_recovery

    # 3b) 仅收到 tickSize(VOLUME) 的降级流（GOOGL）在恢复后应视为有效流，保留原 req_id 不误取消（F11）
    broker._on_size(googl_req_1, 8, 1000.0)

    # 4) usfarm 2104 恢复：connectivity_state 恢复 ok；仅 0-tick 的 NVDA 换新 req_id，SNDK 与已收 size 的 GOOGL 不动；
    #    逐笔流在 <15s 内先取消、受 15s 冷却保护不立即二发，冷却到期后 request_refresh 补发 1 次（F9）
    broker.on_ib_error(-1, 2104, "市场数据场连接正常:usfarm")
    assert broker.connectivity_state() == "ok"
    assert broker._req_symbols.get(sndk_req_before) == "SNDK"
    assert broker._req_symbols.get(googl_req_1) == "GOOGL"
    nvda_req_2 = next(rid for rid, sym in broker._req_symbols.items() if sym == "NVDA")
    assert nvda_req_2 != nvda_req_1
    cancelled_mkt = {args[0] for args in sess.args_for("cancelMktData")}
    assert nvda_req_1 in cancelled_mkt
    assert sndk_req_before not in cancelled_mkt and googl_req_1 not in cancelled_mkt
    cancelled_tape = {args[0] for args in sess.args_for("cancelTickByTickData")}
    assert tape_req_1 in cancelled_tape
    assert sess.count("reqTickByTickData") == tape_before_recovery  # 15s 冷却内不立即二发
    mkt_after_recovery = sess.count("reqMktData")
    assert mkt_after_recovery == mkt_before_recovery + 1

    # 推进超过 15s 冷却后 request_refresh 精确补发 1 次逐笔
    broker.request_refresh(now=t0 + 25.0)
    assert sess.count("reqTickByTickData") == tape_before_recovery + 1
    assert broker._book_tape_req is not None and broker._book_tape_req != tape_req_1

    # 5) 紧接着再来一条 usfarm.nj 2104，不得二次重复重订
    broker.on_ib_error(-1, 2104, "市场数据场连接正常:usfarm.nj")
    assert sess.count("reqMktData") == mkt_after_recovery

    # 6) 无名 2103 + 具名 2104:usfarm 配对解除（F3）
    broker.on_ib_error(-1, 2103, "Market data farm connection is broken")
    assert broker.connectivity_state() == "degraded"
    broker.on_ib_error(-1, 2104, "Market data farm connection is OK:usfarm")
    assert broker.connectivity_state() == "ok"

    # 7) 1101 恢复优先保障核心策略 subscribe，不被满编 40 只选股页面线挤掉（F8）
    broker._picks_active = True
    broker._picks_wanted = [f"P{i:02d}" for i in range(40)]
    broker._subscribed_specs = [ContractSpec("CORE1", 999)]
    t_1101 = t0 + 100.0
    broker._resubscribe_after_data_loss(t_1101)
    assert "CORE1" in set(broker._req_symbols.values())

    # 8) R2-P0-NEW-1 回归：DetailFeed.pump 持 detail._lock 调 _detail_send 与期权快照持 broker._lock 调 open_stream_ids 绝不 AB-BA 互锁
    import threading as _th
    from types import SimpleNamespace as _NS

    broker.on_ib_error(-1, 1100, "Connectivity lost")
    barrier = _th.Barrier(2)
    errs: list[Exception] = []

    def _t_detail() -> None:
        try:
            with broker.detail._lock:
                barrier.wait(timeout=2.0)
                broker._detail_send("reqMktData", 9901, _NS(symbol="AAPL"), "", False, False, [], now=t_1101 + 70.0)
        except Exception as exc:
            errs.append(exc)

    def _t_broker() -> None:
        try:
            with broker._lock:
                barrier.wait(timeout=2.0)
                broker.detail.open_stream_ids()
        except Exception as exc:
            errs.append(exc)

    th1 = _th.Thread(target=_t_detail)
    th2 = _th.Thread(target=_t_broker)
    th1.start()
    th2.start()
    th1.join(timeout=2.0)
    th2.join(timeout=2.0)
    assert not th1.is_alive() and not th2.is_alive(), "检测到 _detail_send 与 broker._lock 发生 AB-BA 死锁"
    assert not errs
    assert 9901 in broker._degraded_detail_reqs


def test_farm_alarm_dedup_hfarm_unblock_and_secdef_auto_clear(cfg):
    object.__setattr__(cfg, "farm_down_alarm_sec", 60.0)
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    now = time.monotonic()

    # 1) check_farm_alarms 在同一轮超时内多次轮询，error_counts 仅累加 1 次；恢复后再次超时才累加第 2 次
    broker._farm_down_since[2105] = now - 65.0
    broker._secdef_farm_down_since = now - 65.0
    for i in range(5):
        broker.check_farm_alarms(now=now + i)
    assert broker.monitor.error_counts[2105] == 1
    assert broker.monitor.error_counts[2157] == 1

    # 恢复 2105 后再次超时复发 -> 计数推进至 2
    broker.on_ib_error(-1, 2106, "HMDS data farm connection is OK:ushmds")
    broker._farm_down_since[2105] = now - 65.0
    broker.check_farm_alarms(now=now + 10.0)
    assert broker.monitor.error_counts[2105] == 2

    # 2) 仅闲置港股 hfarm 断连不触发 farm-down-2103；hfarm + usfarm 齐断后 usfarm 2108 恢复即自动清警
    broker.on_ib_error(-1, 2103, "市场数据场连接中断:hfarm")
    assert 2103 not in broker._farm_down_since
    broker.check_farm_alarms(now=now + 400.0)
    assert not any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())

    broker.on_ib_error(-1, 2103, "市场数据场连接中断:usfarm")
    assert 2103 in broker._farm_down_since
    broker._farm_down_since[2103] = now - 65.0
    broker.check_farm_alarms(now=now + 20.0)
    assert broker.monitor.error_counts[2103] == 1
    assert any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    broker.on_ib_error(-1, 2108, "市场数据场连接暂未激活，但可按需提供。:usfarm")
    assert 2103 not in broker._farm_down_since
    assert not any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    assert "farm-down-2103" in broker.monitor.take_retired_alarms()

    # 2b) 订阅港股合约（SEHK/HKD）时：hfarm 断连必须触发 farm-down-2103，且美股恢复不得提前清警，待 hfarm 恢复才清警
    broker._subscribed_specs = [ContractSpec("0700", 700, exchange="SEHK", currency="HKD")]
    broker.on_ib_error(-1, 2103, "市场数据场连接中断:hfarm")
    broker.on_ib_error(-1, 2103, "市场数据场连接中断:usfarm")
    assert 2103 in broker._farm_down_since
    broker._farm_down_since[2103] = now - 65.0
    broker.check_farm_alarms(now=now + 22.0)
    assert any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    broker.on_ib_error(-1, 2108, "市场数据场连接暂未激活，但可按需提供。:usfarm")
    assert 2103 in broker._farm_down_since
    assert any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    broker.on_ib_error(-1, 2104, "市场数据场连接正常:hfarm")
    assert 2103 not in broker._farm_down_since
    assert not any(a.get("key") == "farm-down-2103" for a in broker.ib_alarms())
    broker._subscribed_specs = []

    # 3) farm-down-2157 仅对故障发生后发起且返回有效结果的已登记请求清警；未知/过期/空结果请求绝不误清
    import threading as _th

    assert any(a.get("key") == "farm-down-2157" for a in broker.ib_alarms())
    outage_ts = broker._secdef_farm_down_since
    broker._raw_session = None
    wrapper_sess = broker._make_session()._inner

    # 3a) 未登记 reqId 不误清
    wrapper_sess.contractDetailsEnd(5001)
    wrapper_sess.securityDefinitionOptionParameterEnd(5002)
    assert broker._secdef_farm_down_since == outage_ts
    assert any(a.get("key") == "farm-down-2157" for a in broker.ib_alarms())

    # 3b) 故障前发起的迟到请求（started_at < outage_ts）与空结果请求均不误清
    broker._chat_contracts[5010] = {
        "rows": [{"con_id": 1}],
        "event": _th.Event(),
        "error": "",
        "started_at": outage_ts - 5.0,
    }
    wrapper_sess.contractDetailsEnd(5010)
    assert broker._secdef_farm_down_since == outage_ts

    broker._chat_contracts[5011] = {
        "rows": [],
        "event": _th.Event(),
        "error": "",
        "started_at": outage_ts + 5.0,
    }
    wrapper_sess.contractDetailsEnd(5011)
    assert broker._secdef_farm_down_since == outage_ts

    # 3c) 故障后发起且返回非空无错结果的 _chat_contracts 请求 -> 清警并退役
    broker._chat_contracts[5012] = {
        "rows": [{"con_id": 2}],
        "event": _th.Event(),
        "error": "",
        "started_at": outage_ts + 5.0,
    }
    wrapper_sess.contractDetailsEnd(5012)
    assert broker._secdef_farm_down_since is None
    assert not any(a.get("key") == "farm-down-2157" for a in broker.ib_alarms())
    assert "farm-down-2157" in broker.monitor.take_retired_alarms()

    # 3d) _opt_params_pending 对照：故障前请求不误清，故障后有效结果清警
    broker._secdef_farm_down_since = now - 65.0
    broker.check_farm_alarms(now=now + 30.0)
    outage_ts2 = broker._secdef_farm_down_since
    assert any(a.get("key") == "farm-down-2157" for a in broker.ib_alarms())
    broker._opt_params_pending[5020] = {
        "rows": [{"exchange": "SMART"}],
        "event": _th.Event(),
        "error": "",
        "started_at": outage_ts2 - 1.0,
    }
    wrapper_sess.securityDefinitionOptionParameterEnd(5020)
    assert broker._secdef_farm_down_since == outage_ts2

    broker._opt_params_pending[5021] = {
        "rows": [{"exchange": "SMART"}],
        "event": _th.Event(),
        "error": "",
        "started_at": outage_ts2 + 1.0,
    }
    wrapper_sess.securityDefinitionOptionParameterEnd(5021)
    assert broker._secdef_farm_down_since is None
    assert not any(a.get("key") == "farm-down-2157" for a in broker.ib_alarms())
    assert "farm-down-2157" in broker.monitor.take_retired_alarms()








