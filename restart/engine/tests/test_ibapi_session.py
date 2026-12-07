from __future__ import annotations

import re
import time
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
    assert cfg.gateway_timezone == "Asia/Hong_Kong"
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
    assert not any(a.get("key") in {"farm-down-2105", "farm-down-2103"} for a in broker.ib_alarms())
    retired = set(broker.monitor.take_retired_alarms())
    assert {"farm-down-2105", "farm-down-2103"}.issubset(retired)
    assert broker.api_health.snapshot()["anomalies"] == []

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



