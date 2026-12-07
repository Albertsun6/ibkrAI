"""假时钟只读巡检：模拟数分钟，核对预算、零写、重连不泄漏、110x、维护窗。"""

from __future__ import annotations

from datetime import datetime, timezone
import time

from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS, DEFAULT_CLIENT_ID
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.runtime import Engine

# 0d195c5 时代：2 秒 tick 每拍都向 IB 要持仓/摘要/PnL/绑定未成交/成交。
# 30 拍/分钟 × 5 种 ≈ 150，实测约 180 条/分钟。
BEFORE_MSGS_PER_MIN = {
    "reqPositions": 30,
    "reqAccountSummary": 30,
    "reqPnL": 30,
    "reqOpenOrders": 30,
    "reqExecutions": 30,
}
BEFORE_TOTAL_PER_MIN = sum(BEFORE_MSGS_PER_MIN.values())


class RecordingSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def methods(self) -> list[str]:
        return [n for n, _ in self.calls]


def _rates(counts: dict[str, int], minutes: float) -> dict[str, float]:
    return {k: v / minutes for k, v in sorted(counts.items())}


def test_readonly_patrol_several_minutes(cfg):
    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    t0 = 100_000.0
    minutes = 6.0
    horizon = int(minutes * 60)
    specs = [ContractSpec("AAPL", 265598), ContractSpec("SPY", 756733)]

    broker._mark_connected(now=t0)
    broker.subscribe(specs, now=t0)
    for elapsed in range(0, horizon + 1, 2):
        now = t0 + elapsed
        broker.heartbeat(now=now)
        broker.request_refresh(now=now)

    counts = dict(broker.monitor.counts_total)
    after_rates = _rates(counts, minutes)
    assert BEFORE_TOTAL_PER_MIN >= 150
    assert sum(after_rates.values()) < 8
    assert after_rates.get("reqPositions", 0) < 0.3
    assert after_rates.get("reqAccountSummary", 0) < 0.3
    assert after_rates.get("reqPnL", 0) < 0.3
    assert after_rates.get("reqCurrentTime", 0) <= 2.2
    assert after_rates.get("reqAllOpenOrders", 0) <= 2.5
    assert after_rates.get("reqExecutions", 0) <= 2.5
    assert counts.get("reqPositions") == 1
    assert counts.get("reqAccountSummary") == 1
    assert counts.get("reqPnL") == 1
    assert counts.get("reqAccountUpdates") == 1
    assert counts.get("reqMktData") == 2
    assert counts.get("reqAllOpenOrders") == 7
    assert counts.get("reqExecutions") == 7
    assert counts.get("reqCurrentTime") == 13
    assert counts.get("reqOpenOrders", 0) == 0
    assert counts.get("reqAutoOpenOrders", 0) == 0
    assert counts.get("placeOrder", 0) == 0
    assert sess.count("reqOpenOrders") == 0
    assert all(name in ALLOWED_ECLIENT_METHODS for name in sess.methods())
    assert broker.monitor.snapshot(t0 + horizon)["msgs_last_minute"] <= 120
    assert not broker.monitor.skip_snapshots
    assert 322 not in broker.monitor.error_counts

    # 重连：清本地表，新 reqId，不给死 id 发 cancel。
    ids_before = dict(broker._req_symbols)
    sess.calls.clear()
    broker._on_socket_dead()
    assert broker.subscriptions_view()["mkt_data"] == {}
    broker.disconnect()
    assert sess.count("cancelMktData") == 0
    assert sess.count("cancelPnL") == 0
    assert sess.count("cancelAccountSummary") == 0
    broker._session = broker._make_session()
    broker._mark_connected(now=t0 + horizon + 2)
    broker.subscribe(specs, now=t0 + horizon + 2)
    ids_after = dict(broker._req_symbols)
    assert set(ids_before).isdisjoint(set(ids_after))
    assert set(ids_after.values()) == {"AAPL", "SPY"}
    assert broker._acct_summary_live == 1

    patrol_rates = {
        "before_per_min": BEFORE_MSGS_PER_MIN,
        "before_total_per_min": BEFORE_TOTAL_PER_MIN,
        "after_counts": counts,
        "after_per_min": after_rates,
        "after_total_per_min": sum(after_rates.values()),
    }
    assert patrol_rates["after_total_per_min"] < patrol_rates["before_total_per_min"] / 10


def test_110x_and_pacer_and_322_during_patrol(cfg):
    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    t0 = max(200_000.0, time.monotonic() + 10_000.0)
    broker._mark_connected(now=t0)
    broker.subscribe([ContractSpec("AAPL", 265598)], now=t0)
    broker.on_ib_error(-1, 1100, "lost")
    assert broker.connectivity_state() == "degraded"
    broker.on_ib_error(-1, 1101, "restored lost")
    assert broker.connectivity_state() == "ok"
    mkt = sess.count("reqMktData")
    broker.on_ib_error(-1, 1102, "restored kept")
    assert sess.count("reqMktData") == mkt
    assert sess.count("reqOpenOrders") == 0

    base = t0 + 330
    over_n = int(broker.monitor.per_min) + 1
    for n in range(over_n):
        broker.monitor.admit("reqMktData", now=base + n * 0.12)
    assert broker.monitor.skip_snapshots is True
    before_exec = sess.count("reqExecutions")
    broker.reconcile(now=base + over_n * 0.12 + 0.5, force=False)
    assert sess.count("reqExecutions") == before_exec

    before_summary = sess.count("reqAccountSummary")
    assert before_summary == 2
    broker.on_ib_error(1, 322, "Maximum number of account summary requests exceeded")
    broker.on_ib_error(2, 322, "Maximum number of account summary requests exceeded")
    broker.on_ib_error(3, 322, "Maximum number of account summary requests exceeded")
    broker._open_account_summary(t0 + 401)
    assert sess.count("reqAccountSummary") == before_summary


def test_maintenance_suppresses_disconnect_and_marks_2fa(engine, clock, fake):
    # 2026-10-03 00:30 ET = 04:30 UTC（夏令时）周六维护窗。
    clock.instant = datetime(2026, 10, 3, 4, 30, tzinfo=timezone.utc)
    engine.start()
    fake._heartbeat_ok = False
    engine.tick()
    types = [row["event_type"] for row in engine.store.conn.execute("SELECT event_type FROM outbound_events")]
    assert "connection.disconnected" not in types
    st = engine.status()
    assert st.in_maintenance is True
    assert st.needs_owner_2fa is False

    # 周日 01:00 ET = 05:00 UTC → 需要峰哥 2FA。
    clock.instant = datetime(2026, 10, 4, 5, 0, tzinfo=timezone.utc)
    engine.tick()
    st = engine.status()
    assert st.needs_owner_2fa is True
    assert st.in_maintenance is True

    # 走出维护窗：应尝试对账。
    clock.instant = datetime(2026, 10, 4, 7, 0, tzinfo=timezone.utc)
    fake._heartbeat_ok = True
    engine.tick()
    assert engine.status().in_maintenance is False
    assert fake.reconcile_calls >= 1


def test_start_after_failed_connect_does_not_subscribe(engine, fake):
    fake.fail_next_connect()
    engine.start()
    assert fake.connect_calls == 1
    assert fake.is_connected() is False
    assert fake._subscribed == []


def test_unconfirmed_readonly_does_not_alarm_or_degrade(engine):
    engine.start()
    types = [row["event_type"] for row in engine.store.conn.execute("SELECT event_type FROM outbound_events")]
    assert "security.readonly_unconfirmed" not in types
    st = engine.status()
    assert st.readonly.confirmed is False
    assert "无法自动确认" in st.readonly_warning
    assert st.connectivity_state == "ok"
    assert st.ib_alarms == []


def test_engine_tick_is_local_only_on_fake(engine, fake):
    engine.start()
    before = fake.refresh_calls
    engine.tick()
    engine.tick()
    engine.tick()
    assert fake.refresh_calls == before + 3
    assert fake.connect_calls == 1


def test_healthz_exposes_pacer_and_master_id(engine):
    from fastapi.testclient import TestClient

    from ibkr_engine.web.app import create_app

    engine.start()
    client = TestClient(create_app(engine))
    body = client.get("/healthz").json()
    assert body["software_guard"] is True
    assert "request_stats" in body
    assert body["request_stats"]["per_min_budget"] == 120
    assert body["master_client_id"] == DEFAULT_CLIENT_ID
    assert body["client_id"] == DEFAULT_CLIENT_ID
    assert "ib_alarms" in body
