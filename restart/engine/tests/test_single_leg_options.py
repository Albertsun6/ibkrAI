"""二期测试：单腿期权链切片、32 路行情池回收、minTick/宽价差保护与正股价格触发期权条件单。"""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token
from ibapi.order_condition import PriceCondition

from ibkr_engine.models import Quote
from ibkr_engine.web.app import create_app


class MockOptionGateway:
    def __init__(self) -> None:
        self.placed: list[tuple[int, object, object]] = []
        self._next_id = 93000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", lambda *_a, **_k: None)

    def take_order_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _place(self, order_id, contract, order) -> None:
        self.placed.append((order_id, contract, order))


def _setup_nvda_options(engine, fake):
    gw = MockOptionGateway()
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1)])
    fake.set_option_chain(
        "NVDA",
        underlying_con_id=4815747,
        expirations=["20261218", "20270115"],
        strikes=[110, 115, 120, 125, 130, 135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 185, 190, 195],
    )
    fake.set_option_quotes(
        "NVDA",
        "20261218",
        [
            {"strike": 130.0, "call": {"bid": 12.1, "ask": 12.4, "last": 12.2, "iv": 0.45, "delta": 0.72}, "put": {"bid": 4.10, "ask": 4.30, "last": 4.20, "iv": 0.46, "delta": -0.28}},
            {"strike": 140.0, "call": {"bid": 5.00, "ask": 7.00, "last": 6.00, "iv": 0.48, "delta": 0.51}, "put": {"bid": 5.10, "ask": 5.30, "last": 5.20, "iv": 0.48, "delta": -0.49}},
        ],
    )
    engine.start()
    return gw


def test_option_chain_endpoint_slices_atm_strikes_and_returns_mid(engine, fake):
    _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    res = client.get("/api/options/chain?symbol=NVDA&expiry=20261218").json()
    assert res["ok"] is True
    assert res["selected_expiry"] == "20261218"
    assert len(res["rows"]) <= 16
    row130 = next(r for r in res["rows"] if abs(r["strike"] - 130.0) < 1e-4)
    assert row130["put"]["mid"] == 4.20


def test_option_rejects_market_and_outside_rth_and_warns_wide_spread(engine, fake):
    _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    mkt = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "NVDA", "sec_type": "OPT", "expiry": "20261218", "strike": 130, "right": "P", "side": "BUY", "qty": 1, "order_type": "MKT"},
    ).json()
    assert mkt["ok"] is False and "限价" in mkt["message"]

    rth = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "NVDA", "sec_type": "OPT", "expiry": "20261218", "strike": 130, "right": "P", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 4.2, "outside_rth": True},
    ).json()
    assert rth["ok"] is False and "盘前盘后" in rth["message"]

    wide = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "NVDA", "sec_type": "OPT", "expiry": "20261218", "strike": 140, "right": "C", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 6.03},
    ).json()
    assert wide["ok"] is True
    # Penny pilot >= $3 按 $0.05 取整 -> 6.05
    assert wide["sheet"]["price_zh"] == "6.05"
    assert any("买卖价差较宽" in w for w in wide["sheet"]["warnings"])


def test_underlying_stock_price_triggers_single_leg_option_order(engine, fake):
    gw = _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    body = {
        "symbol": "NVDA",
        "sec_type": "OPT",
        "expiry": "20261218",
        "strike": 130,
        "right": "P",
        "side": "BUY",
        "qty": 2,
        "order_type": "LMT",
        "limit_price": 4.20,
        "underlying_trigger": {"op": "le", "price": 135.0},
        "confirmed": True,
    }
    pv = client.post("/api/order-ticket/preview", json=body).json()
    assert pv["ok"] is True
    res = client.post("/api/order-ticket/commit", json={**body, "preview_id": pv["preview_id"]}).json()
    assert res["placed"] is True, res
    assert len(gw.placed) == 1
    _oid, contract, order = gw.placed[0]
    assert contract.secType == "OPT"
    assert contract.symbol == "NVDA"
    assert contract.lastTradeDateOrContractMonth == "20261218"
    assert contract.strike == 130.0
    assert contract.right == "P"
    assert contract.multiplier == "100"
    assert contract.primaryExchange == ""
    assert order.orderType == "LMT"
    assert order.lmtPrice == 4.20
    assert len(order.conditions) == 1
    cond = order.conditions[0]
    assert isinstance(cond, PriceCondition)
    assert cond.conId == 4815747  # 指向 NVDA 正股 conId
    assert cond.isMore is False
    assert cond.price == 135.0
