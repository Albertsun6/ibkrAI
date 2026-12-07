from dataclasses import replace
import hashlib
import threading
from types import SimpleNamespace

import pytest

from ibkr_engine.desktop_tws import (
    DesktopAccountBroker,
    DesktopPaperBroker,
    OfflinePaperBroker,
    _BoundCallbacks,
    _Discovery,
    account_profile,
    discover_account,
    discover_paper,
    validate_connection,
    paper_profile,
)
from ibkr_engine.ib.safe_client import OrderSubmitForbidden


ACCOUNT = "DUR" + "12345"
IDENTITY = hashlib.sha256(("ibkr:paper:" + ACCOUNT).encode("ascii")).hexdigest()


@pytest.mark.parametrize("account", ["", "U123", "DU123,DU124", "DU123,U1", "DU", "DS123"])
def test_only_unique_paper_identity(account):
    with pytest.raises(ValueError):
        paper_profile(account)


def test_simulator_with_an_extra_letter_has_a_stable_identity():
    assert paper_profile(ACCOUNT) == (ACCOUNT, IDENTITY)


@pytest.mark.parametrize("port", [0, True, "7497", 4001, 7496, 65536])
def test_discovery_refuses_invalid_or_live_port_before_sdk(port):
    with pytest.raises(ValueError):
        discover_paper(port)


def test_discovery_reports_unique_nonzero_positions_only_after_snapshot_end(monkeypatch):
    from ibapi.client import EClient

    stopped = threading.Event()
    calls = []

    def connect(raw, host, port, client_id):
        assert (host, port) == ("127.0.0.1", 7497)
        assert client_id > 0
        raw.wrapper.managedAccounts(ACCOUNT)
        assert calls == []
        raw.wrapper.nextValidId(7)

    def request(raw):
        calls.append("positions")
        contract = SimpleNamespace(conId=4)
        raw.wrapper.position(ACCOUNT, contract, 2, 10)
        raw.wrapper.position(ACCOUNT, contract, 3, 10)
        raw.wrapper.position(ACCOUNT, SimpleNamespace(conId=5), 0, 0)
        assert not raw.wrapper.done.is_set()
        raw.wrapper.positionEnd()

    monkeypatch.setattr(EClient, "connect", connect)
    monkeypatch.setattr(EClient, "disconnect", lambda raw: stopped.set())
    monkeypatch.setattr(EClient, "reqPositions", request)
    assert discover_paper(7497) == {
        "profile_id": IDENTITY,
        "masked_account": "DU***45",
        "position_count": 1,
    }
    assert calls == ["positions"] and stopped.is_set()


def test_discovery_refuses_positions_of_other_account_before_end():
    probe = _Discovery()
    probe.client = SimpleNamespace(reqPositions=lambda: None)
    probe.nextValidId(1)
    probe.managedAccounts(ACCOUNT)
    probe.position("U123", SimpleNamespace(conId=2), 1, 2)
    probe.positionEnd()
    assert probe.done.is_set() and probe.failure
    assert not probe.positions


class CallbackRecorder:
    def __init__(self):
        self.calls = []

    def managedAccounts(self, accountsList):
        self.calls.append("managed")

    def nextValidId(self, orderId):
        self.calls.append("ready")

    def positionEnd(self):
        self.calls.append("positions end")

    def openOrderEnd(self):
        self.calls.append("orders end")

    def orderStatus(self, *args):
        self.calls.append("order")

    def position(self, *args):
        self.calls.append("position")

    def disconnect(self):
        self.calls.append("disconnect")


def gate_for(cfg):
    broker = DesktopPaperBroker(replace(cfg, ib_port=7497, ib_terminal="tws"), IDENTITY)
    raw = CallbackRecorder()
    gate = broker._gate = _BoundCallbacks(broker, raw)
    return broker, raw, gate


@pytest.mark.parametrize("accounts_first", [False, True])
def test_binding_blocks_callbacks_and_orders_until_both_handshake_messages(cfg, accounts_first):
    broker, raw, gate = gate_for(cfg)
    write = gate.protect_order_method(lambda: raw.calls.append("write"))
    if accounts_first:
        gate.managedAccounts(ACCOUNT)
    else:
        gate.nextValidId(3)
    gate.orderStatus()
    with pytest.raises(OrderSubmitForbidden):
        write()
    gate.positionEnd()
    gate.openOrderEnd()
    assert raw.calls == [] and not broker.reconciled
    if accounts_first:
        gate.nextValidId(3)
    else:
        gate.managedAccounts(ACCOUNT)
    gate.orderStatus()
    with pytest.raises(OrderSubmitForbidden):
        write()
    gate.openOrderEnd()
    assert not broker.reconciled
    with pytest.raises(OrderSubmitForbidden):
        write()
    gate.positionEnd()
    assert broker.reconciled and not broker.session_trading_enabled
    with pytest.raises(OrderSubmitForbidden):
        write()
    broker.enable_session_trading(broker.trading_session_id)
    write()
    assert raw.calls == ["managed", "ready", "order", "orders end", "positions end", "write"]
    gate.managedAccounts("U123")
    gate.orderStatus()
    with pytest.raises(OrderSubmitForbidden):
        write()
    assert raw.calls[-1] == "disconnect"
    assert broker.binding_error and not broker.reconciled and not broker.session_trading_enabled
    with pytest.raises(ConnectionError):
        broker.connect()


def test_foreign_callbacks_and_retired_sessions_cannot_reenter(cfg):
    broker, raw, old = gate_for(cfg)
    old.nextValidId(9)
    old.managedAccounts(ACCOUNT)
    old.position("U123", object(), 1, 2)
    assert "position" not in raw.calls and broker.binding_error
    new = broker._gate = _BoundCallbacks(broker, CallbackRecorder())
    old.managedAccounts(ACCOUNT)
    old.orderStatus()
    old.connectionClosed()
    assert not new.ready and not new.closed
    new.nextValidId(10)
    new.managedAccounts(ACCOUNT + ",DU123")
    assert not new.ready and new.closed


def test_offline_broker_never_connects_or_generates_data(cfg):
    broker = OfflinePaperBroker(cfg)
    broker.connect()
    assert not broker.is_connected()
    assert not broker.reconciled
    assert broker.positions() == []
    assert broker._session is None


def test_each_new_wire_session_must_reverify_before_business_subscriptions(cfg, monkeypatch):
    from ibapi.client import EClient
    from ibkr_engine.ib.ibapi_session import IbapiBroker

    sessions = []
    requests = []
    accounts = iter([ACCOUNT, "U123"])

    def connect(raw, *args):
        raw.stop_test = threading.Event()
        raw.wrapper.nextValidId(11)
        assert requests == []
        raw.wrapper.openOrder(1, None, None, None)
        sessions.append(raw)
        raw.wrapper.managedAccounts(next(accounts))

    def disconnect(raw):
        raw.stop_test.set()
        raw.wrapper.connectionClosed()

    def record_request(broker, method, *args, **kwargs):
        requests.append(method)
        return True

    monkeypatch.setattr(EClient, "connect", connect)
    monkeypatch.setattr(EClient, "disconnect", disconnect)
    monkeypatch.setattr(EClient, "run", lambda raw: raw.stop_test.wait(3))
    monkeypatch.setattr(EClient, "isConnected", lambda raw: not raw.stop_test.is_set())
    monkeypatch.setattr(IbapiBroker, "_send", record_request)
    broker = DesktopPaperBroker(replace(cfg, ib_port=7497, ib_terminal="tws"), IDENTITY)
    broker.connect()
    assert broker.is_connected() and "reqPositions" in requests
    broker.disconnect()
    requests.clear()
    with pytest.raises(ConnectionError, match="不符"):
        broker.connect()
    sessions[0].wrapper.nextValidId(13)
    assert not broker.is_connected() and not requests


MODES = [("paper", "tws", 7497), ("paper", "ibgateway", 4002),
         ("live", "tws", 7496), ("live", "ibgateway", 4001)]
LIVE = "UR" + "12345"


@pytest.mark.parametrize("mode, terminal, port", MODES)
def test_readonly_discovery_matches_environment_before_positions(monkeypatch, mode, terminal, port):
    from ibapi.client import EClient

    seen = []
    account = LIVE if mode == "live" else ACCOUNT
    wire_accounts = iter([account, ACCOUNT if mode == "live" else LIVE])

    def connect(raw, host, wire_port, client_id):
        assert host == "127.0.0.1" and port == wire_port and client_id > 0
        assert raw.optCapab == "readonly"
        raw.wrapper.nextValidId(42)
        raw.wrapper.managedAccounts(next(wire_accounts))

    def req_positions(raw):
        seen.append(True)
        raw.wrapper.positionEnd()

    monkeypatch.setattr(EClient, "connect", connect)
    monkeypatch.setattr(EClient, "disconnect", lambda _: None)
    monkeypatch.setattr(EClient, "reqPositions", req_positions)
    expected = hashlib.sha256(f"ibkr:{mode}:{account}".encode()).hexdigest()
    assert discover_account(port, mode, terminal) == {
        "profile_id": expected, "masked_account": account[:2] + "***45",
        "position_count": 0, "mode": mode, "terminal": terminal,
    }
    with pytest.raises(ConnectionError):
        discover_account(port, mode, terminal)
    assert len(seen) == 1


@pytest.mark.parametrize("mode, terminal, port", MODES)
def test_known_port_selects_exact_combination(mode, terminal, port):
    validate_connection(port, mode, terminal)
    validate_connection(19500, mode, terminal)
    for _, _, other in MODES:
        if other != port:
            with pytest.raises(ValueError):
                validate_connection(other, mode, terminal)


@pytest.mark.parametrize("text", ["", ACCOUNT, "U123,UR123", "UNKNOWN", "SIM123", "DF123", "F123"])
def test_live_account_is_positive_identification(text):
    with pytest.raises(ValueError):
        account_profile(text, "live")


@pytest.mark.parametrize("mode, terminal, port", MODES)
def test_trade_authorization_is_scoped_to_the_verified_wire(cfg, mode, terminal, port):
    account = LIVE if mode == "live" else ACCOUNT
    profile = account_profile(account, mode)[1]
    broker = DesktopAccountBroker(replace(cfg, ib_port=port, ib_terminal=terminal,
                                          account_mode=mode, trading_enabled=True), profile)
    with pytest.raises(ValueError):
        broker.enable_session_trading(broker.trading_session_id)
    raw = CallbackRecorder()
    changes = []
    broker.on_trading_change = changes.append
    previous_id = ""
    previous_gate = None
    for _ in range(2):
        gate = broker._gate = _BoundCallbacks(broker, raw)
        assert not broker.trading_session_id
        gate.managedAccounts(account)
        gate.nextValidId(51)
        gate.positionEnd()
        with pytest.raises(ValueError):
            broker.enable_session_trading(broker.trading_session_id)
        gate.openOrderEnd()
        assert broker.trading_session_id and broker.trading_session_id != previous_id
        with pytest.raises(ValueError):
            broker.enable_session_trading(previous_id)
        previous_id = broker.trading_session_id
        checked = gate.protect_order_method(lambda *args: True, "placeOrder")
        order = SimpleNamespace(account="")
        with pytest.raises(OrderSubmitForbidden):
            checked(1, object(), order)
        broker.enable_session_trading(broker.trading_session_id)
        with pytest.raises(OrderSubmitForbidden):
            checked(1, object(), SimpleNamespace(account="U999"))
        assert checked(1, object(), order) and order.account == account
        broker.disable_session_trading()
        with pytest.raises(OrderSubmitForbidden):
            checked(1, object(), order)
        broker.enable_session_trading(broker.trading_session_id)
        if previous_gate is not None:
            previous_gate.connectionClosed()
            assert broker.session_trading_enabled
        gate.connectionClosed()
        previous_gate = gate
        assert not broker.session_trading_enabled and not broker.trading_session_id
        with pytest.raises(OrderSubmitForbidden):
            checked(1, object(), order)

    assert changes == [True, False, True, False] * 2

def test_old_paper_entry_always_refuses_live(cfg):
    with pytest.raises(ValueError):
        DesktopPaperBroker(replace(cfg, account_mode="live", ib_terminal="tws", ib_port=7496), IDENTITY)


def test_disputed_or_missing_account_callback_revokes_live_before_any_record(cfg):
    profile = account_profile(LIVE, "live")[1]
    broker = DesktopAccountBroker(replace(cfg, account_mode="live", ib_terminal="tws", ib_port=7496), profile)
    raw = CallbackRecorder()
    gate = broker._gate = _BoundCallbacks(broker, raw)
    gate.managedAccounts(LIVE)
    gate.nextValidId(7)
    gate.positionEnd()
    gate.openOrderEnd()
    broker.enable_session_trading(broker.trading_session_id)
    gate.position("", object(), 1, 2)
    assert raw.calls[-1] == "disconnect"
    assert "position" not in raw.calls
    assert not broker.reconciled and not broker.session_trading_enabled


def test_failed_application_authorization_keeps_wire_read_only(cfg):
    broker, _, gate = gate_for(cfg)
    gate.managedAccounts(ACCOUNT)
    gate.nextValidId(7)
    gate.positionEnd()
    gate.openOrderEnd()
    changes = []

    def notify(allowed):
        changes.append(allowed)
        if allowed:
            raise RuntimeError

    broker.on_trading_change = notify
    with pytest.raises(ValueError, match="保持只读"):
        broker.enable_session_trading(broker.trading_session_id)
    assert not broker.session_trading_enabled and changes == [True, False]
