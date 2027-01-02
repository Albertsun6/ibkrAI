"""美股 23×5 全时段升级与 API 协议契约漂移/自愈回归测试（ADR-0010）。"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.ai_actions import build_ai_order_preview
from ibkr_engine.api_health import CUTOVER_23X5_EPOCH, ApiHealthTracker
from ibkr_engine.clock import FrozenClock
from ibkr_engine.config import EngineConfig
from ibkr_engine.constants import MKT_DATA_DELAYED_FROZEN, MKT_DATA_LIVE
from ibkr_engine.fills import on_exact_session, trading_day
from ibkr_engine.ib.detail_feed import DetailFeed
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.models import Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.pnl_reports import _normalize_fill
from ibkr_engine.trader_reports import infer_us_trade_date
from ibkr_engine.trading.order_checks import verify_amend_outbound_parity
from ibkr_engine.trading.submit import SubmitPermit, _build_leg_order
from ibkr_engine.us_session import (
    equity_trade_date,
    is_us_equity_extended_open,
    next_us_equity_session,
    session_status,
)
from ibkr_engine.voice_order.parser import parse_voice_order
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")


def _et(y: int, m: int, d: int, hh: int, mm: int) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=ET)


def test_equity_trade_date_and_session_full_boundary_table():
    # 周一至周四 19:59 -> 当日；20:00–20:59 (pause) 与 21:00–23:59 (overnight) -> 下一交易日
    assert equity_trade_date(_et(2026, 12, 7, 19, 59)) == date(2026, 12, 7)
    assert equity_trade_date(_et(2026, 12, 7, 20, 0)) == date(2026, 12, 8)
    assert equity_trade_date(_et(2026, 12, 7, 21, 30)) == date(2026, 12, 8)

    pause = session_status(_et(2026, 12, 7, 20, 30))
    assert pause["kind"] == "early"
    assert pause["label"] == "24/7·夜盘"
    assert pause["closed"] is False and pause["ats_only"] is True
    assert is_us_equity_extended_open(_et(2026, 12, 7, 20, 30)) is True
    assert is_us_equity_extended_open(_et(2026, 12, 7, 21, 0)) is True

    # 周五 19:59 -> 周五；周五 20:00 至周日 23:59 -> 周一（若周一节假日则顺延周二）
    assert equity_trade_date(_et(2026, 12, 11, 19, 59)) == date(2026, 12, 11)
    assert equity_trade_date(_et(2026, 12, 11, 20, 0)) == date(2026, 12, 14)
    assert equity_trade_date(_et(2026, 12, 12, 12, 0)) == date(2026, 12, 14)
    assert equity_trade_date(_et(2026, 12, 13, 20, 30)) == date(2026, 12, 14)
    assert session_status(_et(2026, 12, 13, 20, 30))["kind"] == "weekend_24_7"
    assert session_status(_et(2026, 12, 13, 21, 0))["kind"] == "overnight"
    # IBKR 的 BRUCE 假日周末时段，和订单默认值的保守策略分开验证。
    assert session_status(_et(2026, 12, 25, 19, 59))["kind"] == "holiday"
    assert session_status(_et(2026, 12, 25, 20, 0))["kind"] == "weekend_24_7"
    assert session_status(_et(2026, 12, 26, 12, 0))["closed"] is False
    assert session_status(_et(2026, 12, 25, 20, 30), for_orders=True)["kind"] == "holiday"
    assert session_status(_et(2026, 12, 26, 12, 0), for_orders=True)["kind"] == "holiday"
    assert session_status(_et(2026, 12, 26, 12, 0), for_orders=True)["closed"] is True

    # 节假日前夜（感恩节 2026-11-26 前夜周三 21:00 ET）：休市且跳过周四归属周五 11-27
    assert session_status(_et(2026, 11, 25, 21, 0))["kind"] == "holiday"
    assert equity_trade_date(_et(2026, 11, 25, 21, 0)) == date(2026, 11, 27)
    # 感恩节周四当晚 21:00 ET：次日周五黑色星期五开市，夜盘开启且归属 11-27
    assert session_status(_et(2026, 11, 26, 21, 0))["kind"] == "overnight"
    assert equity_trade_date(_et(2026, 11, 26, 21, 0)) == date(2026, 11, 27)
    # 半日市常规交易结束后还有晚市。订单默认规则仍在 13:00 截止。
    assert session_status(_et(2026, 11, 27, 14, 0))["kind"] == "post"
    early = session_status(_et(2026, 11, 27, 14, 0), for_orders=True)
    assert early["kind"] == "early_close" and early["closed"] is True
    # 2028 节假日表生效（2028-01-17 MLK Day）
    assert next_us_equity_session(date(2028, 1, 14)) == date(2028, 1, 18)


def test_error_354_single_stream_isolation_and_paper_escalation(cfg):
    class _DummySession:
        def __init__(self):
            self.calls: list[tuple[str, tuple]] = []

        def isConnected(self):
            return True

        def reqMarketDataType(self, mdt):
            self.calls.append(("reqMarketDataType", (mdt,)))

        def serverVersion(self):
            return 228

    sess = _DummySession()
    broker = IbapiBroker(cfg, session=sess)
    broker._connected = True
    broker._mkt_data_type = MKT_DATA_LIVE
    broker._req_symbols = {101: "AAPL", 102: "MSFT", 103: "NVDA"}

    # 场景 A：已收到实时 Tick 的实盘账户，单流 354 仅单流隔离，不污染全局通道
    broker.api_health.note_connected(10.0)
    broker.api_health.note_stream_activity(is_live=True, now_mono=11.0)
    broker.on_ib_error(101, 354, "Requested market data is not subscribed")
    assert broker._delayed_switched is False
    assert broker._mkt_data_type == MKT_DATA_LIVE
    assert broker._md_by_req[101] == MKT_DATA_DELAYED_FROZEN
    assert broker.api_health.summary()["auto_isolated_354"] >= 1

    # 场景 B：纸盘 0 条 live Tick 且 >= 3 个不同标的触发 354 -> 自动升级全局延时冻结 (4)
    broker.api_health.note_connected(100.0)
    broker.on_ib_error(101, 354, "Requested market data is not subscribed")
    broker.on_ib_error(102, 354, "Requested market data is not subscribed")
    assert broker._delayed_switched is False
    broker.on_ib_error(103, 354, "Requested market data is not subscribed")
    assert broker._delayed_switched is True
    assert broker._mkt_data_type == MKT_DATA_DELAYED_FROZEN
    assert broker.api_health.is_globally_unsubscribed_delayed() is True
    # 非强制自愈不盲目把纸盘切回实时
    assert broker.reset_delayed_mode(force=False) is False
    assert broker._mkt_data_type == MKT_DATA_DELAYED_FROZEN
    # 显式强制才切换
    assert broker.reset_delayed_mode(force=True) is True


def test_api_health_drift_cache_purge_and_heal_endpoint(engine, tmp_path):
    tracker = ApiHealthTracker(tmp_path)
    # 握手漂移：Gateway 228+ 但本地 Order 缺 includeEarly
    class _OldOrder:
        def __init__(self):
            self.outsideRth = False

    tracker.note_handshake(228, ibapi_version="10.50.2", order_cls=_OldOrder)
    snap = tracker.snapshot()
    assert any(d["code"] == "IBAPI_SDK_BEHIND_GATEWAY" for d in snap["drifts"])

    # 旧 16h 缓存自愈与 24h 结构漂移
    old_chk = tracker.inspect_contract_schedule(
        "AMD",
        "20261205:0400-20261205:2000",
        fetched_at=CUTOVER_23X5_EPOCH - 3600,
        from_cache=True,
        now_wall=CUTOVER_23X5_EPOCH + 3600,
    )
    assert old_chk["stale_cache"] is True

    drift_chk = tracker.inspect_contract_schedule(
        "INTC",
        "20261207:2000-20261208:2000",
        fetched_at=CUTOVER_23X5_EPOCH + 7200,
        from_cache=False,
        now_wall=CUTOVER_23X5_EPOCH + 7200,
    )
    assert drift_chk["drift"] is False
    assert not any(d["code"] == "TRADING_HOURS_SCHEMA_CHANGED" for d in tracker.snapshot()["drifts"])

    # 未知新错误码进入面板告警
    tracker.record_ib_error(99887, "New upstream protocol error", symbol="AAPL")
    assert any(a["key"] == "api-unknown:99887" for a in tracker.alarm_items())

    # DetailFeed.purge_stale_contract_caches 清理磁盘旧 16h 合约时间戳
    cache_dir = tmp_path / "market_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "AMD.json"
    cache_file.write_text(
        json.dumps(
            {
                "symbol": "AMD",
                "contract": {"con_id": 4391, "trading_hours": "20261205:0400-20261205:2000"},
                "contract_at": CUTOVER_23X5_EPOCH - 1000,
                "bars": [{"date": "2026-12-04", "close": 140.0}],
            }
        ),
        encoding="utf-8",
    )
    feed = DetailFeed(cache_dir, wall=lambda: CUTOVER_23X5_EPOCH + 3600)
    feed.api_health = tracker
    assert feed.purge_stale_contract_caches() == 1
    assert json.loads(cache_file.read_text(encoding="utf-8"))["contract_at"] == 0.0

    # HTTP 路由：GET /api/diagnostics/api-health + POST /heal (CSRF 403 / 成功 200 / 15s 冷却 429)
    engine.start()
    client = TestClient(create_app(engine))
    r_get = client.get("/api/diagnostics/api-health")
    assert r_get.status_code == 200 and r_get.json()["ok"] is True

    r_403 = client.post("/api/diagnostics/api-health/heal", json={})
    assert r_403.status_code == 403

    tok = panel_csrf_token(engine)
    hdrs = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": tok,
    }
    r_ok = client.post("/api/diagnostics/api-health/heal", json={}, headers=hdrs)
    assert r_ok.status_code == 200 and r_ok.json()["healed"] is True
    r_429 = client.post("/api/diagnostics/api-health/heal", json={}, headers=hdrs)
    assert r_429.status_code == 429


def test_order_ticket_23x5_extended_guards_and_child_amend_parity():
    now_ext = _et(2026, 12, 7, 21, 30)
    mkt_wide = TicketMarket(
        last=100.0,
        bid=99.0,
        ask=101.0,  # 2% spread > 1.5%
        position_qty=100.0,
    )
    # 1) STK oca_tp_sl 解锁 outside_rth=True，且价差 >1.5% 给出盘外警告
    prep_oca, err = prepare_ticket(
        {
            "symbol": "AAPL",
            "intent": "oca_tp_sl",
            "qty": 50,
            "tif": "DAY",
            "outside_rth": True,
            "take_profit": True,
            "take_profit_price": 108.0,  # 偏离 8% > 5% 价格笼子警告
            "stop_loss": True,
            "stop_loss_price": 96.0,
            "stop_loss_limit": 95.5,
        },
        mkt_wide,
        now=now_ext,
    )
    assert err == "" and prep_oca is not None
    assert prep_oca.outside_rth is True
    assert all(leg.get("outside_rth") is True for leg in prep_oca.legs)
    warns_txt = " ".join(prep_oca.sheet.get("warnings") or [])
    assert "盘外流动性偏薄" in warns_txt
    assert "盘外价格笼子" in warns_txt

    # 2) 全时段限价偏离 > 20%（夜盘 LULD 带）硬拒
    prep_bad, err_luld = prepare_ticket(
        {
            "symbol": "AAPL",
            "side": "BUY",
            "intent": "open",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 125.0,
            "tif": "DAY",
            "outside_rth": True,
        },
        mkt_wide,
        now=now_ext,
    )
    assert prep_bad is None and "LULD" in err_luld

    # 3) bracket 子腿 child_outside_rth=True + _build_leg_order + verify_amend_outbound_parity fail-closed
    prep_br, err_br = prepare_ticket(
        {
            "symbol": "AAPL",
            "side": "BUY",
            "intent": "open",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "outside_rth": True,
            "take_profit": True,
            "take_profit_price": 104.0,
            "stop_loss": True,
            "stop_loss_price": 97.0,
            "stop_loss_limit": 96.5,
            "child_outside_rth": True,
        },
        mkt_wide,
        now=now_ext,
    )
    assert err_br == "" and prep_br is not None
    tp_leg = [l for l in prep_br.legs if l["role"] == "take_profit"][0]
    assert tp_leg["outside_rth"] is True

    draft = SimpleNamespace(
        id="d-child-rth",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=10.0,
        order_type="LMT",
        extra={"sec_type": "STK", "tif": "DAY", "outside_rth": True, "oca_group": "OCA1", "parent_order_id": 10},
    )
    out_order = _build_leg_order(draft, SubmitPermit("d-child-rth", "amend", 11, True), tp_leg, parent_id=10, oca="OCA1", transmit=False)
    assert out_order.outsideRth is True

    # live_order 缺 outside_rth 属性或为 False 时，对期望 outside_rth=True 的子腿必须 fail-closed 拒绝
    live_missing = SimpleNamespace(symbol="AAPL", con_id=265598, side="SELL", qty=10.0, order_type="LMT", tif="DAY", oca_group="OCA1", parent_id=10)
    assert "盘前盘后标记" in verify_amend_outbound_parity(draft, tp_leg, "take_profit", live_missing)
    live_match = SimpleNamespace(symbol="AAPL", con_id=265598, side="SELL", qty=10.0, order_type="LMT", tif="DAY", oca_group="OCA1", parent_id=10, outside_rth=True)
    assert verify_amend_outbound_parity(draft, tp_leg, "take_profit", live_match) == ""


def test_voice_extended_hours_and_bbo_spread_block(engine):
    parsed = parse_voice_order("夜盘限价200买入10股AAPL")
    assert parsed["ok"] is True
    assert parsed["payload"]["outside_rth"] is True
    assert parsed["payload"]["order_type"] == "LMT"

    # 盘外价差 > 1.0% 时禁止自动按「现价」代填
    engine.clock = FrozenClock(_et(2026, 12, 7, 21, 30).astimezone(timezone.utc))
    engine.start()
    engine._book_quote = lambda _s: Quote("AAPL", 265598, last=100.0, bid=99.0, ask=101.0, close=100.0, market_data_type=1)
    res, _ev = build_ai_order_preview(
        engine,
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 10, "order_type": "LMT", "price_mode": "natural", "outside_rth": True},
        run_id="r-ext-bbo",
        require_realtime_bbo=True,
    )
    assert res["ok"] is False
    assert "1.0%" in str(res.get("error") or "")


def test_four_ledger_trade_date_parity_and_daily_maint_fast_reconnect(engine):
    # 美东周日晚 21:30 ET (= UTC 周一 02:30Z) 成交 -> 四账本统一归属周一 2026-12-07
    fill_dt = _et(2026, 12, 6, 21, 30)
    fill_iso = fill_dt.astimezone(timezone.utc).isoformat()
    assert trading_day(fill_dt) == date(2026, 12, 7)
    assert on_exact_session(fill_dt, date(2026, 12, 7)) is True
    assert infer_us_trade_date({"exec_time": fill_iso}) == "2026-12-07"
    norm = _normalize_fill({"exec_id": "E1", "symbol": "AAPL", "side": "BOT", "qty": 10, "price": 200.0, "exec_time": fill_iso})
    assert norm is not None and norm["trade_date"] == "2026-12-07"

    # 00:15–01:45 ET 夜盘日常维护窗心跳超时：抑制告警但主动断开并限退避 <= 5s 快速重连
    engine.clock = FrozenClock(_et(2026, 12, 8, 0, 30).astimezone(timezone.utc))
    engine.start()
    engine._backoff = 30.0
    disconnected = []
    engine.broker.heartbeat = lambda: False
    orig_disc = engine.broker.disconnect
    engine.broker.disconnect = lambda: (disconnected.append(True), orig_disc())
    engine.tick()
    assert disconnected == [True]
    assert engine._backoff <= 5.0


def test_api_health_gateway_behind_sdk_handshake_drift_and_auto_clear(tmp_path):
    tracker = ApiHealthTracker(tmp_path)

    # 1) 极旧 Gateway (<189，v188) -> 第 0 秒告警且明确提示 DAY 与 GTC 均不可用
    tracker.note_handshake(188, ibapi_version="1054.1")
    drifts_188 = [d for d in tracker.snapshot()["drifts"] if d["code"] == "GATEWAY_BEHIND_IBAPI_SDK"]
    assert len(drifts_188) == 1
    assert drifts_188[0]["severity"] == "alarm"
    assert "DAY 与 GTC 均不可用" in drifts_188[0]["message"]
    assert "取消勾选 24/7" in drifts_188[0]["message"]

    # 2) 中间旧 Gateway (189..227，v189/v226) -> 提示降级走旧版 includeOvernight，23×5 盘外不受影响
    for sv in (189, 226):
        tracker.note_handshake(sv, ibapi_version="1054.1")
        snap_old = tracker.snapshot()
        drifts_old = [d for d in snap_old["drifts"] if d["code"] == "GATEWAY_BEHIND_IBAPI_SDK"]
        assert len(drifts_old) == 1
        assert drifts_old[0]["severity"] == "alarm"
        assert "includeOvernight" in drifts_old[0]["message"]
        assert "23×5 盘外不受影响" in drifts_old[0]["message"]
        assert tracker.summary()["status"] == "degraded"
        assert any(
            a["key"] == "api-drift:GATEWAY_BEHIND_IBAPI_SDK" and a["kind"] == "alarm"
            for a in tracker.alarm_items()
        )

    # 3) 升级 Gateway 至 10.54 (sv=228) 重连握手 -> 自动消警并恢复正常态
    tracker.note_handshake(228, ibapi_version="1054.1")
    snap_new = tracker.snapshot()
    assert not any(d["code"] == "GATEWAY_BEHIND_IBAPI_SDK" for d in snap_new["drifts"])
    assert not any(a["key"] == "api-drift:GATEWAY_BEHIND_IBAPI_SDK" for a in tracker.alarm_items())
    assert tracker.summary()["status"] == "ok"

    # 4) #10052 与 #399 正确归类，unknown_code_count 清零
    rec = tracker.record_ib_error(10052, "Invalid time in force: GTC", symbol="ANT")
    assert rec["category"] == "exchange_rule_reject"
    rec399 = tracker.record_ib_error(399, "警告：您的委托单在2026-12-20 21:00:00 美国/东部前不会被下达交易所。", symbol="CRWV")
    assert rec399["category"] == "order_attribute_notice" and rec399["severity"] == "hint"
    assert tracker.summary()["unknown_code_count"] == 0

