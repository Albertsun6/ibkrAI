"""ADR-0011 回归测试：多标签页防风暴、354 负缓存、出站硬限流、逐笔 num_ticks=0 与 L7 网关假死熔断。"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import EVENT_GATEWAY_FROZEN
from ibkr_engine.ib.gateway_freeze import FREEZE_BACKOFF_INITIAL_SEC, FREEZE_BACKOFF_MAX_SEC, GatewayFreezeDetector
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.pacing import RequestMonitor
from ibkr_engine.web.app import create_app


class _RecordingSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _fn(*args, **kwargs):
            self.calls.append((name, args))

        return _fn

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def args_for(self, name: str) -> list[tuple]:
        return [a for n, a in self.calls if n == name]


def _connected_broker(cfg) -> tuple[IbapiBroker, _RecordingSession]:
    sess = _RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._mark_connected(now=1000.0)
    return broker, sess


def test_multitab_watchlist_lease_prevents_cancel_storm_and_354_negative_cache(cfg, engine):
    broker, sess = _connected_broker(cfg)
    engine.broker = broker
    for idx, sym in enumerate(["NVDA", "ANT", "CRWV", "GOOGL", "TSLA", "SPCX", "SNDK"]):
        engine.watchlist.add_contract({"symbol": sym, "con_id": 1000 + idx, "sec_type": "STK"})

    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    # 模拟 5 个标签页：tab_1 打开关注页，tab_2..tab_5 在其它页面发送 active=False
    r1 = client.post("/api/watchlist/presence", json={"active": True, "tab_id": "tab_1"})
    assert r1.status_code == 200 and r1.json()["active"] is True
    assert sess.count("reqMktData") == 7
    assert sess.count("cancelMktData") == 0

    for tid in ("tab_2", "tab_3", "tab_4", "tab_5"):
        res = client.post("/api/watchlist/presence", json={"active": False, "tab_id": tid})
        assert res.status_code == 200 and res.json()["active"] is True
    # 其它标签页发 active=False 绝不能退掉 tab_1 的 7 只关注股
    assert sess.count("cancelMktData") == 0
    assert sess.count("reqMktData") == 7

    # ANT 返回 354 无实时权限：应释放 ANT 占线并记入 30 分钟负缓存，后续刷新不再重复订阅 ANT
    ant_req = broker._watch_owned["ANT"]
    broker.on_ib_error(ant_req, 354, "Requested market data is not subscribed")
    assert "ANT" not in broker._watch_owned
    assert sess.count("cancelMktData") == 1
    assert broker._unsubscribed_354_until.get("ANT", 0.0) > time.monotonic()

    broker._sync_watchlist_market_data(time.monotonic() + 5.0)
    assert sess.count("reqMktData") == 7  # 未重订 ANT

    # 农场恢复 (2104) 后应清空暂态 354 负缓存
    broker.on_ib_error(-1, 2104, "Market data farm connection is OK:usfarm")
    assert broker._unsubscribed_354_until == {}


def test_desk_multitab_stable_first_ts_and_option_pool_retired_tombstone(cfg, engine):
    broker, sess = _connected_broker(cfg)
    engine.broker = broker

    # 选股多标签页超过 40 路：先打开的 tab_a 保持前 40 路稳定，tab_b 续租刷新 ts 不会把 tab_a 挤掉
    syms_a = [f"A{i}" for i in range(40)]
    syms_b = [f"B{i}" for i in range(10)]
    engine.set_desk_market_data(active=True, symbols=syms_a, indices=False, book="", tab_id="tab_a")
    engine.set_desk_market_data(active=True, symbols=syms_b, indices=False, book="", tab_id="tab_b")
    assert engine._desk_symbols == syms_a
    # tab_b 续租刷新 ts
    engine.set_desk_market_data(active=True, symbols=syms_b, indices=False, book="", tab_id="tab_b")
    assert engine._desk_symbols == syms_a

    # 期权池跨标签页唯一 owner 隔离 + 退订 60s 墓碑吸收迟到 354（使用独立 broker 避免受上文 40 路同秒 35/s 限流影响）
    opt_broker, _opt_sess = _connected_broker(cfg)
    opt_broker.option_chain_quotes("AAPL", "20261218", [200.0, 205.0], timeout=0.0, owner="t1_ot_1", takeover=True)
    # 另一标签页 owner="t2_ot_1" 以 takeover=False 轮询，不得踢掉 t1_ot_1
    conflict = opt_broker.option_chain_quotes("NVDA", "20261218", [140.0], timeout=0.0, owner="t2_ot_1", takeover=False)
    assert conflict.get("owner_conflict") is True
    assert opt_broker._opt_pool_key == ("AAPL", "20261218")

    old_reqs = list(opt_broker._opt_pool_by_req.keys())
    assert len(old_reqs) == 4
    released = opt_broker.release_option_chain_pool(owner="t1_ot_1")
    assert released == 4
    before_suppressed = opt_broker._suppressed_late_cancel_errors
    # 迟到 354 到达已退订的期权腿，必须被墓碑静默吸收，不再穿透记为单流隔离
    for rid in old_reqs:
        assert opt_broker._opt_pool_error(rid, 354, "Requested market data is not subscribed") is True
    assert opt_broker._suppressed_late_cancel_errors == before_suppressed + 4


def test_request_monitor_hard_caps_storm_and_never_starves_cancel():
    mon = RequestMonitor(per_sec=40.0, per_min=120.0)
    t0 = 10_000.0

    # 1 秒内突发 50 次 reqMktData + 20 次 cancelMktData：
    # reqMktData 硬顶 35/s，剩余 5/s 留给 cancelMktData，总出站严格 <= 40/s
    admitted_req = sum(1 for i in range(50) if mon.admit("reqMktData", now=t0 + i * 0.001))
    admitted_cancel = sum(1 for i in range(20) if mon.admit("cancelMktData", now=t0 + 0.1 + i * 0.001))
    assert admitted_req == 35
    assert admitted_cancel == 5
    assert admitted_req + admitted_cancel == 40

    # 推高到每分钟 120 预算以上：新 reqMktData 被拦截，但 cancelMktData 与 reqCurrentTime 在下一秒仍被放行
    t1 = t0 + 2.0
    for s in range(3):
        for i in range(30):
            mon.admit("reqMktData", now=t1 + s * 1.1 + i * 0.01)
    assert mon.admit("reqMktData", now=t1 + 4.0) is False
    assert mon.admit("cancelMktData", now=t1 + 4.0) is True
    assert mon.admit("reqCurrentTime", now=t1 + 4.0) is True


def test_book_tape_uses_zero_backfill_and_enforces_15s_per_symbol_cooldown(cfg):
    broker, sess = _connected_broker(cfg)
    broker.set_desk_market_data(["AAPL"], active=True, indices=False, book="AAPL")
    assert sess.count("reqTickByTickData") == 1
    assert sess.args_for("reqTickByTickData")[0][2:] == ("AllLast", 0, False)

    # A -> B -> A 15 秒内切回 AAPL 必须被冷却拦截
    broker.set_desk_market_data(["MSFT"], active=True, indices=False, book="MSFT")
    assert sess.count("reqTickByTickData") == 2
    broker.set_desk_market_data(["AAPL"], active=True, indices=False, book="AAPL")
    assert sess.count("reqTickByTickData") == 2


def test_gateway_freeze_detector_backoff_sigquit_and_maintenance_probe(engine, clock, fake):
    sigquits: list[int] = []
    det = GatewayFreezeDetector(
        "127.0.0.1",
        4001,
        port_probe=lambda _h, _p: True,
        needs_2fa_probe=lambda: False,
        pid_finder=lambda _p: 99999,
        sigquit_sender=lambda pid: sigquits.append(pid),
    )
    t0 = 5000.0
    # 第 1 次握手超时暂不判死锁
    assert det.note_connect_timeout(saw_502=False, now=t0) is False
    assert det.frozen is False
    # 第 2 次 TCP 通但握手超时 -> 确认 GATEWAY_FROZEN，拉长退避至 120s 并采样 kill -3
    assert det.note_connect_timeout(saw_502=False, now=t0 + 20.0) is True
    assert det.recommended_backoff_sec() == FREEZE_BACKOFF_INITIAL_SEC
    assert det.should_skip_connect(now=t0 + 50.0) is True
    assert det.maybe_send_sigquit(now=t0 + 20.0) == 99999
    assert sigquits == [99999]
    # 15 分钟内不重复发 SIGQUIT
    assert det.maybe_send_sigquit(now=t0 + 100.0) is None
    # 第 3 次超时退避拉长至 300s
    assert det.note_connect_timeout(saw_502=False, now=t0 + 200.0) is True
    assert det.recommended_backoff_sec() == FREEZE_BACKOFF_MAX_SEC
    # 收到 502（端口未听）清零假死态
    det.note_tcp_refused()
    assert det.frozen is False

    # 验证维护窗内 EVENT_GATEWAY_FROZEN 不被静默屏蔽
    clock.instant = datetime(2026, 10, 3, 4, 30, tzinfo=timezone.utc)  # 周六维护窗
    engine._in_maintenance = True
    fake.ib_alarms = lambda: [{"key": "gateway-frozen", "code": 504, "message": "gateway frozen"}]
    engine._flush_ib_alarms()
    ev_types = [row["event_type"] for row in engine.store.conn.execute("SELECT event_type FROM outbound_events")]
    assert EVENT_GATEWAY_FROZEN in ev_types

    # 验证休市维护窗内心跳连续静默 >= 90s 主动断开重握手
    engine.start()
    fake._heartbeat_ok = False
    engine._maint_hb_silent_since = time.monotonic() - 95.0
    engine.tick()
    assert fake.is_connected() is False
