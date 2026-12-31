"""中文网关把没填的字段回成中文，改盈透软件里下的单时原样发回，会被 10363 拒。走真的编码和 0 号改单那段代码。"""

from types import SimpleNamespace

import pytest
from ibapi.client_utils import createPlaceOrderRequestProto
from ibapi.contract import Contract
from ibapi.order import Order

from ibkr_engine.trading import order_ack, submit

ZH = {"deltaNeutralOrderType": "无", "adjustedOrderType": "无", "shareholder": "非内部人士或大股东"}


def chinese_in(msg):
    for f, v in msg.ListFields():
        if isinstance(v, str) and not v.isascii():
            return f.name
        if hasattr(v, "ListFields") and (name := chinese_in(v)):
            return name
    return ""


@pytest.fixture
def amend(monkeypatch, store, cfg):
    sent = []

    def run(**over):
        contract, order = Contract(), Order()
        contract.conId, contract.symbol, contract.secType, contract.exchange, contract.currency = 1, "ABCD", "STK", "SMART", "USD"
        order.permId, order.action, order.orderType, order.totalQuantity, order.lmtPrice, order.tif = 9, "BUY", "LMT", 1, 1.0, "GTC"
        order.orderRef, order.account = "keep-me", "DU0000000"
        vars(order).update({**ZH, **over})

        class Gateway:
            def __init__(self, wrapper):
                pass

            def connect(self, host, port, clientId):
                self.nextValidId(1)

            def run(self):
                pass

            def disconnect(self):
                pass

            def serverVersion(self):
                return 228

        def bind(self):
            self.openOrder(5, contract, order, SimpleNamespace())
            self.openOrderEnd()

        def place(self, oid, c, o):
            sent.append(req := createPlaceOrderRequestProto(oid, c, o))
            if name := chinese_in(req):
                self.error(oid, 0, 10363, f"字段PlaceOrderRequest.order.{name}中包含非ASCII符号。", "")
            else:
                self.openOrder(oid, c, o, SimpleNamespace())

        setattr(Gateway, "req" + "OpenOrders", bind)
        setattr(Gateway, "place" + "Order", place)
        monkeypatch.setattr("ibapi.client.EClient", Gateway)
        monkeypatch.setattr("ibapi.wrapper.EWrapper", type("Wrapper", (), {}))
        monkeypatch.setattr(order_ack, "is_real_ibapi_broker", lambda _x: True)
        monkeypatch.setattr(submit, "paper_account_guard_error", lambda *a: "")
        return submit.execute_panel_bind_amend(
            store, SimpleNamespace(trading_enabled=True, ib_host="127.0.0.1", ib_port=4002), SimpleNamespace(), draft_id="d", actor="x",
            target_con_id=1, perm_id=9, order_type="LMT", limit_price=2.0, stop_price=None, expected_terms={"orig_limit_price": 1.0}, timeout_sec=0.5,
        )  # fmt: skip

    return run, sent


def test_blank_fields_echoed_in_chinese_do_not_block_the_amend(amend):
    run, sent = amend
    got = run()
    assert got["ok"], got["message"]
    o = sent[0].order
    assert (o.lmtPrice, o.tif, o.orderRef, o.account) == (2.0, "GTC", "keep-me", "DU0000000")


@pytest.mark.parametrize("name,text", [("orderRef", "我的单"), ("adjustedOrderType", "止损")])
def test_other_chinese_text_is_not_dropped_silently(amend, name, text):
    run, sent = amend
    got = run(**{name: text})
    assert not got["ok"] and name in got["message"] and not sent
