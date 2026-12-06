"""ibapi 10.50：Decimal 数量，以及 error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson)。"""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace

from ibkr_engine.constants import READONLY_CONFIRMED_NOTE, TICK_VOLUME
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.readonly import apply_readonly_capability, parse_ib_error
from ibkr_engine.listfmt import format_qty_full

import ibapi
from ibapi.server_versions import MAX_CLIENT_VER, MIN_SERVER_VER_FRACTIONAL_SIZE_SUPPORT


def test_installed_ibapi_is_official_10_50_with_fractional_sizes():
    assert ibapi.__version__ == "10.50.2"
    assert MAX_CLIENT_VER >= 163
    assert MIN_SERVER_VER_FRACTIONAL_SIZE_SUPPORT == 163
    assert MAX_CLIENT_VER >= MIN_SERVER_VER_FRACTIONAL_SIZE_SUPPORT


def test_ib_size_keeps_fraction_and_drops_unset_sentinel():
    assert ib_size(Decimal("3.5761")) == 3.5761
    assert ib_size(Decimal("-2.5")) == -2.5
    assert ib_size(Decimal(2**127 - 1)) == 0.0
    assert ib_size(None) == 0.0
    raw = json.dumps({"qty": ib_size(Decimal("3.5761"))})
    assert json.loads(raw)["qty"] == 3.5761


def _wrapper(cfg):
    broker = IbapiBroker(cfg)
    wrapped = broker._make_session()
    inner = object.__getattribute__(wrapped, "_inner")
    return broker, inner


def test_session_requests_readonly_capability_on_10_50(cfg):
    broker, inner = _wrapper(cfg)
    assert broker._capability_requested is True
    assert inner.optCapab == "readonly"
    assert apply_readonly_capability(inner) is True


def test_decimal_position_order_exec_and_json(cfg):
    broker, inner = _wrapper(cfg)
    contract = SimpleNamespace(
        symbol="AAPL",
        conId=265598,
        secType="STK",
        currency="USD",
        multiplier="",
        lastTradeDateOrContractMonth="",
        strike=0,
        right="",
        localSymbol="AAPL",
        primaryExchange="NASDAQ",
        exchange="SMART",
    )
    inner.position("DU0000000", contract, Decimal("3.5761"), 180.25)
    held = broker.positions()
    assert len(held) == 1
    assert held[0].qty == 3.5761
    assert format_qty_full(held[0].qty) == "3.5761"
    body = json.dumps({"qty": held[0].qty, "symbol": held[0].symbol})
    assert json.loads(body) == {"qty": 3.5761, "symbol": "AAPL"}

    inner.orderStatus(
        70,
        "Submitted",
        Decimal("1.5"),
        Decimal("2.0761"),
        180.25,
        9001,
        0,
        180.25,
        71,
        "",
        0.0,
    )
    order = broker.open_orders()[0]
    assert order.filled == 1.5
    assert order.remaining == 2.0761
    assert order.qty == 3.5761

    execution = SimpleNamespace(
        execId="exec-1",
        orderId=70,
        permId=9001,
        clientId=71,
        side="BOT",
        shares=Decimal("3.5761"),
        price=180.25,
        time="20261008  10:15:00",
        exchange="NASDAQ",
        acctNumber="DU0000000",
        orderRef="",
    )
    inner.execDetails(-1, contract, execution)
    fill = broker.executions()[0]
    assert fill.qty == 3.5761
    assert json.loads(json.dumps({"qty": fill.qty}))["qty"] == 3.5761

    report = SimpleNamespace(execId="exec-1", commissionAndFees=1.25, currency="USD", realizedPNL=0.5)
    inner.commissionAndFeesReport(report)
    assert broker.executions()[0].commission == 1.25


def test_decimal_tick_size_depth_and_historical_volume(cfg):
    broker, inner = _wrapper(cfg)
    broker._req_symbols[41] = "AAPL"
    inner.tickSize(41, TICK_VOLUME, Decimal("1500.25"))
    quote = next(row for row in broker.quotes() if row.symbol == "AAPL")
    assert quote.volume == 1500.25

    broker._book_depth_req = 42
    broker._book_symbol = "AAPL"
    inner.updateMktDepth(42, 0, 0, 1, 180.1, Decimal("3.5761"))
    inner.updateMktDepthL2(42, 0, "ISLAND", 1, 0, 180.2, Decimal("4.25"), True)
    book = broker.book_view("AAPL")
    assert book["bids"][0]["size"] == 3.5761
    assert book["asks"][0]["size"] == 4.25
    raw = json.dumps(book["bids"] + book["asks"])
    parsed = json.loads(raw)
    assert parsed[0]["size"] == 3.5761
    assert parsed[1]["size"] == 4.25

    class _Rec:
        def __init__(self) -> None:
            self.calls: list[tuple] = []
            self.req = 8000

        def send(self, method, *args, now=None):
            self.calls.append((method, args))
            return True

        def next_req(self):
            self.req += 1
            return self.req

        def contract(self, symbol, con_id, exchange="SMART", primary_exchange=""):
            return SimpleNamespace(symbol=symbol, conId=con_id, secType="STK", exchange=exchange)

    rec = _Rec()
    broker.detail.want("AAPL", con_id=265598, now=0.0)
    broker.detail.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    hist = [args for method, args in rec.calls if method == "reqHistoricalData"]
    assert hist
    day_req = hist[0][0]
    bar = SimpleNamespace(date="20261002", open=10, high=11, low=9, close=10.4, volume=Decimal("1500.25"))
    inner.historicalData(day_req, bar)
    inner.historicalDataEnd(day_req, "", "")
    state = broker.detail.state("AAPL", now=1.0)
    assert state["bars"][-1]["volume"] == 1500.25
    json.dumps(state["bars"])


def test_error_callback_10_50_signature(cfg):
    broker, inner = _wrapper(cfg)
    warning = "Your API version does not support fractional share size rules. Please upgrade to a minimum version 163."
    inner.error(8, 0, 2176, warning, "")
    assert parse_ib_error(8, 0, 2176, warning, "") == (8, 2176, warning)
    assert not broker.readonly_status().confirmed

    inner.error(-1, 1_728_000_000, 321, "API interface is currently in Read-Only mode", "")
    assert broker.readonly_status().confirmed
    assert broker.readonly_status().warning == READONLY_CONFIRMED_NOTE

    inner.error(4, 1_700_000_000_000, 201, "Order rejected", '{"advanced":1}')
    assert broker.order_warnings()[4] == ["201 Order rejected"]
