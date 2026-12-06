"""真会话对象上的订单号和 whatIf 回调。不连 Gateway。"""

from __future__ import annotations

from types import SimpleNamespace

from ibkr_engine.ib.ibapi_session import IbapiBroker


def test_next_valid_id_increases_only(cfg):
    broker = IbapiBroker(cfg)
    assert broker.take_order_id() is None
    broker.note_next_valid_id(80)
    broker.note_next_valid_id(50)
    assert broker.take_order_id() == 80
    assert broker.take_order_id() == 81
    broker.note_next_valid_id(200)
    assert broker.take_order_id() == 200


def test_whatif_open_order_is_stored(cfg):
    broker = IbapiBroker(cfg)
    order = SimpleNamespace(whatIf=True, action="BUY", totalQuantity=1, lmtPrice=10, orderRef="d1", account="")
    state = SimpleNamespace(
        status="PreSubmitted",
        warningText="价格偏了",
        rejectReason="",
        initMarginChange="12",
        maintMarginChange="9",
        commissionAndFees="1",
    )
    contract = SimpleNamespace(symbol="AAPL", conId=1)
    broker._on_open_order(7, contract, order, state)
    got = broker.wait_what_if(7, 0.2)
    assert got is not None
    assert got["warnings"] == ["价格偏了"]
    assert "12" in got["margin"]
    assert got["reject"] == ""
