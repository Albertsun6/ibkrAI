"""二期测试：云端 OrderCondition 编译、1-RTT 直发、TRAIL LIMIT 互斥编码、持仓 OCA 与一键全撤。"""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibapi.const import UNSET_DOUBLE
from ibapi.order_condition import (
    MarginCondition,
    PercentChangeCondition,
    PriceCondition,
    TimeCondition,
    VolumeCondition,
)

from ibkr_engine.ib.safe_client import OrderSubmitForbidden, SafeBroker, arm_submit, clear_submit
from ibkr_engine.models import Position, Quote
from ibkr_engine.trading.conditions import describe_conditions_zh, validate_and_compile_conditions
from ibkr_engine.trading.submit import SubmitPermit, global_cancel_confirmed
from ibkr_engine.web.app import create_app


class MockDirectGateway:
    def __init__(self) -> None:
        self.placed: list[tuple[int, object, object]] = []
        self.cancels: list[tuple] = []
        self.global_cancels: int = 0
        self.what_if_result = None
        self._next_id = 92000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)
        setattr(self, "reqGlobal" + "Cancel", self._global_cancel)

    def take_order_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _place(self, order_id, contract, order) -> None:
        self.placed.append((order_id, contract, order))
        if order.whatIf:
            self.what_if_result = {"margin": "初始保证金 +2500", "warnings": [], "reject": ""}

    def _cancel(self, order_id, manual="") -> None:
        self.cancels.append((order_id, manual))

    def _global_cancel(self, manual="") -> None:
        self.global_cancels += 1


def _arm(engine, fake):
    gw = MockDirectGateway()
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1)])
    engine.start()
    return gw


def test_compile_all_five_cloud_conditions_and_error_148_guard():
    compiled, norm, err = validate_and_compile_conditions(
        [
            {"k": "px", "op": "ge", "v": 195.5, "conj": "and"},
            {"k": "pct", "op": "le", "v": -2.5, "conj": "or"},
            {"k": "vol", "op": "ge", "v": 500000, "conj": "and"},
            {"k": "time", "op": "ge", "v": "2026-12-18T15:50", "conj": "and"},
            {"k": "margin", "op": "ge", "v": 15, "conj": "and"},
        ],
        order_type="LMT",
        default_symbol="AAPL",
        default_con_id=265598,
    )
    assert err == ""
    assert len(compiled) == 5
    assert isinstance(compiled[0], PriceCondition) and compiled[0].price == 195.5 and compiled[0].isMore is True
    assert compiled[0].isConjunctionConnection is True
    assert isinstance(compiled[1], PercentChangeCondition) and compiled[1].changePercent == -2.5
    assert compiled[1].isConjunctionConnection is False
    assert isinstance(compiled[2], VolumeCondition) and compiled[2].volume == 500000
    assert isinstance(compiled[3], TimeCondition) and compiled[3].time == "20261218 15:50:00 US/Eastern"
    assert isinstance(compiled[4], MarginCondition) and compiled[4].percent == 15
    zh = describe_conditions_zh(norm, cancel_on_met=False, ignore_rth=False)
    assert "AAPL 价格 ≥ 195.50" in zh and "或" in zh and "保证金缓冲" in zh

    # IB 错误 148：STP LMT 不能挂条件
    bad, _, bad_err = validate_and_compile_conditions(
        [{"k": "px", "op": "ge", "v": 195}],
        order_type="STP LMT",
        default_symbol="AAPL",
        default_con_id=265598,
    )
    assert bad == []
    assert "148" in bad_err


def _preview_and_commit(client, body):
    pv = client.post("/api/order-ticket/preview", json=body).json()
    assert pv.get("ok") is True, pv
    return client.post("/api/order-ticket/commit", json={**body, "preview_id": pv["preview_id"]})


def test_direct_1rtt_submit_skips_blocking_whatif_and_async_whatif_works(engine, fake):
    gw = _arm(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1) 旁路异步 whatIf 试算：只发 whatIf，不发正式单
    wi = client.post(
        "/api/order-ticket/whatif",
        json={"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 185},
    )
    assert wi.status_code == 200
    assert wi.json()["ok"] is True
    assert "2500" in wi.json()["margin"]
    assert len([o for _, _, o in gw.placed if not o.whatIf]) == 0
    assert len([o for _, _, o in gw.placed if o.whatIf]) == 1

    # 2) 核对窗确认提交：1-RTT 直发正式单，不再多跑 whatIf
    gw.placed.clear()
    res = _preview_and_commit(
        client,
        {
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 185,
            "conditions": [{"k": "px", "op": "le", "v": 186}],
            "confirmed": True,
        },
    )
    assert res.json()["placed"] is True, res.json()
    assert len(gw.placed) == 1
    _oid, _c, order = gw.placed[0]
    assert order.whatIf is False
    assert order.transmit is True
    assert len(order.conditions) == 1
    assert isinstance(order.conditions[0], PriceCondition)


def test_trail_limit_uses_unset_double_exclusively(engine, fake):
    gw = _arm(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    res = _preview_and_commit(
        client,
        {
            "symbol": "AAPL",
            "side": "SELL",
            "qty": 20,
            "order_type": "TRAIL LIMIT",
            "trailing_percent": 3.0,
            "lmt_price_offset": 0.25,
            "confirmed": True,
        },
    )
    assert res.json()["placed"] is True, res.json()
    assert len(gw.placed) == 1
    order = gw.placed[0][2]
    assert order.orderType == "TRAIL LIMIT"
    assert order.trailingPercent == 3.0
    assert order.lmtPriceOffset == 0.25
    assert order.lmtPrice == UNSET_DOUBLE
    assert order.auxPrice == UNSET_DOUBLE


def test_holding_standalone_oca_tp_sl_submits_two_legs_with_oca_type_1(engine, fake):
    gw = _arm(engine, fake)
    fake.set_positions([Position("AAPL", 265598, qty=50, avg_cost=170, market_price=190, sec_type="STK", multiplier=1)])
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    res = _preview_and_commit(
        client,
        {
            "symbol": "AAPL",
            "order_type": "OCA",
            "intent": "oca_tp_sl",
            "qty": 50,
            "take_profit_price": 210,
            "stop_loss_price": 175,
            "stop_loss_limit": 174,
            "tif": "GTC",
            "confirmed": True,
        },
    )
    assert res.json()["placed"] is True, res.json()
    assert len(gw.placed) == 2
    tp_order = gw.placed[0][2]
    sl_order = gw.placed[1][2]
    assert tp_order.action == "SELL" and tp_order.orderType == "LMT" and tp_order.lmtPrice == 210.0
    assert sl_order.action == "SELL" and sl_order.orderType == "STP LMT" and sl_order.auxPrice == 175.0 and sl_order.lmtPrice == 174.0
    assert tp_order.ocaGroup and tp_order.ocaGroup == sl_order.ocaGroup
    assert tp_order.ocaType == 1 and sl_order.ocaType == 1
    assert tp_order.parentId == 0 and sl_order.parentId == 0


def test_global_cancel_panel_only_with_token_and_voice_rejected(engine, fake):
    gw = _arm(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1) 语音/机器人渠道直接拒绝
    denied = global_cancel_confirmed(
        engine.store,
        engine.cfg,
        gw,
        {"channel": "voice", "actor": "assistant", "utterance": "可以全撤", "confirmed_at": "2026-12-05T00:00:00Z"},
    )
    assert denied.ok is False
    assert gw.global_cancels == 0

    # 2) SafeBroker 即使武装 global_cancel 凭证也拒绝直接调 reqGlobalCancel
    arm_submit(SubmitPermit("global", "global_cancel", 0, True, channel="panel"))
    try:
        with pytest.raises(OrderSubmitForbidden):
            SafeBroker(fake).reqGlobalCancel()
    finally:
        clear_submit()

    # 3) 面板申请一次性令牌并提交成功，二次复用同一令牌失败
    tok = client.get("/api/orders/global-cancel-token").json()["token"]
    ok = client.post("/api/orders/global-cancel", json={"token": tok}).json()
    assert ok["ok"] is True
    assert gw.global_cancels == 1
    reused = client.post("/api/orders/global-cancel", json={"token": tok}).json()
    assert reused["ok"] is False
    assert gw.global_cancels == 1
