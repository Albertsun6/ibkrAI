"""手动平仓：检查没过不撤单、成对单被连带撤掉、碎股、成交先于持仓回报、重连后的旧持仓、止损被拒。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from ibkr_engine.constants import DraftState
from ibkr_engine.models import AccountPnL, ObservedExecution, ObservedOrder, Position, Quote
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.trading.submit import execute_panel_bind_cancel
from test_ibapi_session import RecordingSession, _broker
from test_order_ticket_v7_unification import _arm_v7, _live_orders

NOW = datetime(2026, 12, 30, 16, tzinfo=timezone.utc)
BODY = {"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "order_type": "LMT", "limit_price": 190.0, "tif": "DAY", "qty": 100}


def _cancels(gw):
    return [c[1] for c in gw.calls if c[0] == "cancel"]


def _ready(engine, fake):
    fake.set_positions([Position("AAPL", 265598, qty=100.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(
        ObservedOrder(ib_order_id=7201, symbol="AAPL", side="SELL", qty=100, filled=0, remaining=100, limit_price=179.0, aux_price=180.0,
                      status="PreSubmitted", con_id=265598, client_id=engine.cfg.ib_client_id, perm_id=8201, order_type="STP LMT", tif="GTC")
    )
    return _arm_v7(engine, fake)


def _commit(engine):
    pv = engine.order_ticket_preview(dict(BODY), ai_initiated=False)
    assert pv["ok"], pv
    return engine.order_ticket_commit(dict(BODY), actor="panel", confirmed=True, preview_id=pv["preview_id"])


@pytest.mark.parametrize("kw", [{"market_data_type": 2}, {"market_data_type": 3, "delayed": True}])
def test_not_live_quote_keeps_the_stop(engine, fake, kw):
    gw = _ready(engine, fake)
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, **kw)])
    out = _commit(engine)
    assert not out["ok"] and "原来的挂单都还在" in out["message"]
    assert _cancels(gw) == [] and _live_orders(gw) == []
    assert [o.ib_order_id for o in fake.open_orders()] == [7201]


def test_low_cushion_cancels_only_after_second_confirm(engine, fake):
    gw = _ready(engine, fake)
    fake.set_pnl(AccountPnL(daily_pnl=0.0, unrealized_pnl=0.0, realized_pnl=0.0, net_liquidation=100000, cushion=0.02))
    first = _commit(engine)
    assert first["need_over_limit_ack"] and first["confirm_token"]
    assert _cancels(gw) == [] and _live_orders(gw) == []

    cred = {"draft_id": first["draft_id"], "channel": "panel", "confirmed_at": engine.clock.now_utc().isoformat(), "actor": "panel", "utterance": ""}
    bad = engine.confirm_and_submit(first["draft_id"], {**cred, "confirm_token": "wrong", "ack_over_limit": "1"})
    assert not bad["ok"] and _cancels(gw) == []

    # 撤单期间持仓变少：第二次确认也要按最新持仓收数量。
    fake.on_flatten_cancel_hook = lambda: fake.set_positions([Position("AAPL", 265598, qty=70.0, avg_cost=180.0, market_price=190.0)])
    out = engine.confirm_and_submit(first["draft_id"], {**cred, "confirm_token": first["confirm_token"], "ack_over_limit": "1"})
    assert out["ok"], out
    assert _cancels(gw) == [7201]
    assert [float(o[2].totalQuantity) for o in _live_orders(gw)] == [70.0]


def test_failure_after_cancel_names_the_cancelled_orders(engine, fake, monkeypatch):
    gw = _ready(engine, fake)
    monkeypatch.setattr(engine, "_confirm_locked", lambda *a, **k: {"ok": False, "status": "rejected", "message": "盈透拒单", "order_id": None})
    out = _commit(engine)
    assert _cancels(gw) == [7201]
    assert not out["ok"] and "原来的挂单已撤（卖 100 @ 180.0）" in out["message"]


def test_fills_ahead_of_position_do_not_oversell(engine, fake):
    gw = _ready(engine, fake)
    fake.on_flatten_cancel_hook = lambda: fake.inject_execution(
        ObservedExecution(exec_id="x1", ib_order_id=7201, symbol="AAPL", side="SLD", qty=40, price=180.0, time=NOW, con_id=265598, client_id=engine.cfg.ib_client_id)
    )
    out = _commit(engine)
    assert out["ok"], out
    assert [float(o[2].totalQuantity) for o in _live_orders(gw)] == [60.0]
    assert out["sheet"]["qty"] == 60.0


class _Linked(RecordingSession):
    """撤第一张时把同组第二张一并撤掉；再撤第二张回 10148。"""

    broker = None
    second = "Cancelled"

    def isConnected(self):
        return True

    def cancelOrder(self, oid, *a):
        self.calls.append(("cancelOrder", (oid,)))
        if oid == 501:
            self.broker._on_order_status(501, "Cancelled", 0, 100, perm_id=9501, client_id=71)
            return
        self.broker.on_ib_error(oid, 10148, "OrderId 502 that needs to be cancelled cannot be cancelled")
        self.broker._on_order_status(502, self.second, 0, 100, perm_id=9502, client_id=71)


@pytest.mark.parametrize("second,ok", [("Cancelled", True), ("Submitted", False)])
def test_linked_cancel_counts_only_when_really_cancelled(cfg, store, second, ok):
    cfg = replace(cfg, trading_enabled=True)
    s = _Linked()
    s.second = second
    b = _broker(cfg, s)
    s.broker = b
    for oid in (501, 502):
        b._on_open_order(
            oid, NS(symbol="AAPL", conId=265598, secType="STK"),
            NS(action="SELL", totalQuantity=100, lmtPrice=200, orderRef="d", whatIf=False, account="", permId=9000 + oid, clientId=71, ocaGroup="g", orderType="LMT"),
            NS(warningText="", status="Submitted"),
        )
    out = execute_panel_bind_cancel(store, cfg, b, book=b, draft_id="flatten:AAPL", actor="panel", target_con_id=265598,
                                    engine_targets=[(501, "d"), (502, "d")], manual_perm_ids=[])
    assert out["ok"] is ok, out
    if not ok:
        assert out["cancelled"] == [501]


def _listed(b, oid, client, perm, status, warning=""):
    b._on_open_order(
        oid, NS(symbol="AAPL", conId=265598, secType="STK"),
        NS(action="SELL", totalQuantity=100, lmtPrice=200, orderRef="d", whatIf=False, account="", permId=perm, clientId=client, ocaGroup="", orderType="LMT"),
        NS(warningText=warning, status=status),
    )


def test_same_number_from_auto_trade_is_not_ours(cfg, store):
    """自动交易的 501 号撤了，我们的 501 号还挂着：平仓前照样要撤我们这张。"""
    cfg = replace(cfg, trading_enabled=True)
    s = _Linked()
    b = _broker(cfg, s)
    s.broker = b
    _listed(b, 501, 71, 9501, "Submitted")
    _listed(b, 501, 77, 8501, "Cancelled")
    out = execute_panel_bind_cancel(store, cfg, b, book=b, draft_id="flatten:AAPL", actor="panel", target_con_id=265598,
                                    engine_targets=[(501, "d")], manual_perm_ids=[])
    assert out["ok"], out
    assert ("cancelOrder", (501,)) in s.calls


def test_answer_for_auto_trade_order_does_not_count_as_ours(cfg):
    b = _broker(cfg, RecordingSession())
    b.expect_order_ack(501, "place")
    _listed(b, 501, 77, 8501, "Submitted", warning="别人的警告")
    b._on_order_status(501, "Submitted", 0, 100, perm_id=8501, client_id=77)
    ack = b.wait_order_ack(501, timeout=0.05)
    assert ack["timed_out"] and not ack["accepted"], ack
    assert 501 not in b.order_warnings()
    _listed(b, 501, 71, 9501, "Submitted")
    b._attach_order_reject(501, "拒了")
    assert {o.client_id: o.reject_reason for o in b.open_orders()} == {71: "拒了", 77: ""}


def _order(oid, client, status="Submitted", filled=0.0, ref="d"):
    return ObservedOrder(ib_order_id=oid, symbol="AAPL", side="SELL", qty=100, filled=filled, remaining=100 - filled, limit_price=200, status=status, client_id=client, perm_id=client * 1000 + oid, order_ref=ref)


def test_same_numbers_from_auto_trade_do_not_shrink_the_cancel_plan():
    """自动交易的同号主单成交了、子单撤了，我们这一组三张都还要撤。"""
    from ibkr_engine.trading.bracket import make_record
    from ibkr_engine.trading.order_checks import bracket_cancel_plan, manual_order_reject

    draft = NS(state=DraftState.SUBMITTED, qty=100, filled_qty=0, ib_order_id=500)
    others = [_order(500, 75, "Filled", 100), _order(501, 77, "Cancelled")]
    rows = others + [_order(o, 71) for o in (500, 501, 502)]
    targets, filled, _, err = bracket_cancel_plan(draft, make_record(500, 501, 502), None, engine_cid=71, orders=rows, fail_closed=True)
    assert (sorted(targets), filled, err) == ([500, 501, 502], False, "")
    assert manual_order_reject(None, 71, "d", {"order_id": 500}, orders=rows) is None
    assert manual_order_reject(None, 71, "d", {"order_id": 500}, orders=others)


def test_auto_trade_fill_does_not_fill_our_pair(tmp_path):
    from test_oca_protection_and_monolith_split import _make_oca_draft

    from ibkr_engine.state_machine import EngineStore

    st = EngineStore.open(tmp_path / "pair.db")
    did = _make_oca_draft(st, qty=10.0, tp_id=101, sl_id=102)
    st.observe_execution(ObservedExecution(exec_id="AUTO-1", ib_order_id=101, symbol="AAPL", side="SELL", qty=10.0, price=220.0, client_id=77, client_known=True), engine_client_id=71)
    st.observe_execution(ObservedExecution(exec_id="AUTO-1", ib_order_id=101, symbol="AAPL", side="SELL", qty=10.0, price=220.0, client_id=0, client_known=True, order_ref="flex"), engine_client_id=71)
    st.observe_order(replace(_order(101, 71), qty=10.0, remaining=10.0, order_ref=did), engine_client_id=71)
    assert st.get_draft(did).state == DraftState.SUBMITTED
    st.observe_execution(ObservedExecution(exec_id="OURS-1", ib_order_id=102, symbol="AAPL", side="SELL", qty=10.0, price=190.0, client_id=71, client_known=True), engine_client_id=71)
    assert st.get_draft(did).state == DraftState.FILLED


def test_waiting_action_not_ended_by_auto_trade_order():
    from ibkr_engine.order_action_preview import OrderActionPreviewStore

    st = OrderActionPreviewStore()
    st._pending_actions["cid:71:oid:501"] = {"order_id": 501, "draft_id": "d", "prev_status": "Submitted", "prev_limit_price": 200, "prev_aux_price": None, "prev_filled": 0.0, "expires_mono": st._now_mono() + 60}
    st.reconcile_pending_actions([_order(501, 71), _order(501, 77, "Cancelled", ref="")], 71)
    assert "cid:71:oid:501" in st._pending_actions


def test_our_own_answers_still_count(cfg):
    b = _broker(cfg, RecordingSession())
    b.expect_order_ack(501, "cancel")
    b._on_order_status(501, "Cancelled", 0, 100, perm_id=8501, client_id=77)
    assert not b.wait_order_ack(501, timeout=0.05)["ack_cancel_ok"]
    b.expect_order_ack(501, "cancel")
    b._on_order_status(501, "Cancelled", 0, 100, perm_id=9501, client_id=71)
    assert b.wait_order_ack(501, timeout=0.05)["ack_cancel_ok"]


def test_own_number_not_arrived_yet_still_counts():
    from ibkr_engine.trading.bracket import make_record
    from ibkr_engine.trading.order_checks import bracket_cancel_plan, still_working

    draft = NS(state=DraftState.FILLED, qty=100, filled_qty=100, ib_order_id=500)
    rows = [_order(501, 77, "Cancelled"), _order(501, 0), _order(502, 72)]
    targets, *_ = bracket_cancel_plan(draft, make_record(500, 501, 502), None, engine_cid=72, orders=rows, fail_closed=True)
    assert sorted(targets) == [501, 502]
    assert still_working(None, 501, engine_cid=72, orders=[_order(501, 0, "Cancelled"), _order(501, 72)]) is True


def test_status_without_a_client_number_keeps_the_known_one(cfg):
    b = _broker(cfg, RecordingSession())
    _listed(b, 501, 71, 9501, "Submitted")
    _listed(b, 501, 77, 8501, "Submitted")
    b.expect_order_ack(501, "cancel")
    b._on_order_status(501, "Cancelled", 0, 100, perm_id=8501, client_id=77)
    b._on_order_status(501, "Cancelled", 0, 100, perm_id=9501, client_id=2147483647)
    assert b.wait_order_ack(501, timeout=0.05)["statuses"] == ["Cancelled"]
    assert {o.perm_id: o.client_id for o in b.open_orders()} == {9501: 71, 8501: 77}


@pytest.mark.parametrize("held,want", [(3.9862, 3.0), (3.5761, 3.0), (5.0, 5.0), (-2.7, 2.0)])
def test_fraction_rounds_down(held, want):
    for intent in ("flatten", "close"):
        out, err = prepare_ticket({"symbol": "AAPL", "intent": intent, "order_type": "LMT", "limit_price": 190, "tif": "DAY"},
                                  TicketMarket(last=190, position_qty=held, con_id=265598), now=NOW)
        assert out is not None, err
        assert out.qty == want


def test_less_than_one_share_says_so():
    out, err = prepare_ticket({"symbol": "AAPL", "intent": "flatten", "order_type": "LMT", "limit_price": 190, "tif": "DAY"},
                              TicketMarket(last=190, position_qty=0.4, con_id=265598), now=NOW)
    assert out is None and "碎股" in err


def test_reconnect_drops_positions_closed_elsewhere(cfg):
    def stk(sym, cid):
        return NS(symbol=sym, conId=cid, secType="STK", currency="USD")

    b = _broker(cfg, RecordingSession())
    b._on_position("DU1", stk("AAPL", 265598), 100, 180.0)
    b._on_position("DU1", stk("MSFT", 272093), 5, 400.0)
    b._on_socket_dead()
    b._session = RecordingSession()
    b._mark_connected()
    assert not b.positions_ready()
    b._on_position("DU1", stk("MSFT", 272093), 5, 400.0)
    assert {p.symbol for p in b.positions()} == {"AAPL", "MSFT"}
    b._on_position_end()
    assert b.positions_ready()
    assert [(p.symbol, p.qty) for p in b.positions()] == [("MSFT", 5)]


def test_flatten_waits_until_positions_are_read(engine, fake, monkeypatch):
    gw = _ready(engine, fake)
    monkeypatch.setattr(fake, "positions_ready", lambda: False, raising=False)
    out = _commit(engine)
    assert not out["ok"] and "持仓还没读完" in out["message"]
    assert _cancels(gw) == []


@pytest.mark.parametrize("reject", [True, False])
def test_rejected_stop_leg_is_reported(cfg, store, clock, reject):
    from helpers import enabled_example_strategy
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine

    s = RecordingSession()
    s.isConnected = lambda: True
    b = _broker(cfg, s)
    b.contract_choices = lambda sym, **k: {"rows": [{"con_id": 265598, "symbol": "AAPL", "long_name": "A", "primary_exchange": "NASDAQ", "currency": "USD", "min_tick": 0.01}], "error": ""}
    b._next_order_id = 600
    eng = Engine(cfg, store, SafeBroker(b), enabled_example_strategy(cfg.data_dir / "x.yaml"), notifier=WebhookNotifier("", ""), clock=clock)
    eng.cfg = replace(cfg, trading_enabled=True)

    def place(oid, _c, o):
        if reject and o.orderType == "STP LMT":
            b.on_ib_error(oid, 201, "Order rejected - reason: stop price invalid")
            return
        b._on_open_order(
            oid, NS(symbol="AAPL", conId=265598, secType="STK"),
            NS(action=o.action, totalQuantity=o.totalQuantity, lmtPrice=o.lmtPrice, auxPrice=o.auxPrice, orderRef=o.orderRef, whatIf=False, account="",
               permId=9000 + oid, clientId=71, orderType=o.orderType, tif=o.tif, parentId=o.parentId, ocaGroup=o.ocaGroup),
            NS(warningText="", status="Submitted"),
        )

    client = NS(isConnected=lambda: True, take_order_id=b.take_order_id, expect_order_ack=b.expect_order_ack, wait_order_ack=b.wait_order_ack)
    setattr(client, "place" + "Order", place)
    eng.order_client = client
    body = {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "intent": "open", "order_type": "LMT", "limit_price": 190.0, "tif": "GTC", "qty": 10,
            "take_profit": True, "take_profit_price": 200, "stop_loss": True, "stop_loss_price": 180, "stop_loss_limit": 179}
    pv = eng.order_ticket_preview(dict(body), ai_initiated=False)
    out = eng.order_ticket_commit(dict(body), actor="panel", confirmed=True, preview_id=pv["preview_id"])
    assert out["ok"] and store.get_draft(out["draft_id"]).state == DraftState.SUBMITTED
    assert out["child_reject"] is reject
    if reject:
        assert "止损单被盈透拒了" in out["message"] and out["toast"] == out["message"]
        assert store.conn.execute("SELECT count(*) FROM outbound_events WHERE event_key LIKE 'child-reject:%'").fetchone()[0] == 1
