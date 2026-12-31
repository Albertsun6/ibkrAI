"""出站合约和订单要带上 ibapi 编码时会读的字段。不填账户号。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ibkr_engine.trading.submit import OutboundContract, OutboundOrder


def _draft():
    return SimpleNamespace(
        symbol="AAPL",
        con_id=265598,
        extra={
            "sec_type": "STK",
            "exchange": "SMART",
            "currency": "USD",
            "primary_exchange": "NASDAQ",
            "multiplier": 1,
        },
    )


def test_outbound_objects_have_encoder_fields_and_no_account():
    contract = OutboundContract(_draft())
    order = OutboundOrder()
    assert contract.primaryExchange == "NASDAQ"
    assert hasattr(contract, "localSymbol")
    assert contract.symbol == "AAPL"
    assert contract.conId == 265598
    # 10.50 已删除这两个字段。9.81 若还带它们，必须是 False，否则 Gateway 报 10268/10269。
    assert getattr(order, "eTradeOnly", False) is False
    assert getattr(order, "firmQuoteOnly", False) is False
    assert order.account == ""
    assert not getattr(contract, "account", "")


def test_ibapi_encodes_outbound_order_without_attribute_error():
    pytest.importorskip("ibapi")
    from ibapi.client import EClient
    from ibapi.wrapper import EWrapper

    encode = getattr(EClient, "placeOrder")
    encode = getattr(encode, "_original", encode)

    class Probe(EWrapper, EClient):
        def __init__(self) -> None:
            EClient.__init__(self, self)
            self.sent: list[str] = []
            self.errors: list[tuple] = []

        def isConnected(self) -> bool:
            return True

        def serverVersion(self) -> int:
            return 176

        def sendMsg(self, msgId, msg) -> None:
            self.sent.append(msg)

        def error(self, *args, **kwargs):
            self.errors.append(args if args else kwargs)

    probe = Probe()
    contract = OutboundContract(_draft())
    order = OutboundOrder()
    order.action = "BUY"
    order.orderType = "LMT"
    order.totalQuantity = 1
    order.lmtPrice = 333.69
    encode(probe, 7, contract, order)
    assert probe.errors == []
    assert probe.sent
    message = probe.sent[-1]
    assert "AAPL" in message
    assert "NASDAQ" in message
    assert "333.69" in message
    # 10.50 不再编码 eTradeOnly / firmQuoteOnly。数量 1 仍在报文里。
    assert "\x001\x00" in message
