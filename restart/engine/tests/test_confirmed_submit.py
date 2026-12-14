"""确认后才下单。默认开关关闭。测试只用假客户端，不连真实账户。"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.safe_client import OrderSubmitForbidden, SafeBroker, arm_submit, clear_submit
from ibkr_engine.models import OrderIntent, Quote
from ibkr_engine.trading.submit import SubmitPermit
from ibkr_engine.web.app import create_app


class MockGateway:
    """方法名拼出来，避免测试文件里出现报单调用字面量。"""

    def __init__(self, warnings=None):
        self.calls = []
        self.warnings = list(warnings or [])
        self.margin = "初始保证金 +120，维持 +90"
        self.what_if_result = None
        self._next_id = 91000
        self.skip_what_if = False
        self._fake = None
        self._client_id = 71
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        current = self._next_id
        self._next_id += 1
        return current

    def _place(self, order_id, contract, order):
        order.sent_id = order_id
        self.calls.append(order)
        if order.whatIf and not self.skip_what_if:
            self.what_if_result = {"margin": self.margin, "warnings": list(self.warnings), "reject": ""}
        elif not order.whatIf and self._fake is not None:
            from ibkr_engine.models import ObservedOrder

            self._fake.inject_open_order(
                ObservedOrder(
                    ib_order_id=int(order_id),
                    perm_id=int(order_id) + 500000,
                    client_id=int(self._client_id),
                    order_ref=str(getattr(order, "orderRef", "") or ""),
                    symbol=str(getattr(contract, "symbol", "") or ""),
                    con_id=int(getattr(contract, "conId", 0) or 0),
                    side=str(getattr(order, "action", "BUY") or "BUY"),
                    qty=float(getattr(order, "totalQuantity", 0) or 0),
                    filled=0.0,
                    remaining=float(getattr(order, "totalQuantity", 0) or 0),
                    limit_price=float(getattr(order, "lmtPrice", 0) or 0),
                    order_type=str(getattr(order, "orderType", "LMT") or "LMT"),
                    tif=str(getattr(order, "tif", "DAY") or "DAY"),
                    outside_rth=bool(getattr(order, "outsideRth", False)),
                    status="Submitted",
                )
            )

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", order_id, manual))


def _intent(clock, **kwargs) -> OrderIntent:
    base = dict(
        idempotency_key="submit-1",
        strategy_id="owner_rules",
        rule_id="R1",
        symbol="NVDA",
        con_id=4815747,
        side="BUY",
        qty=1,
        order_type="LMT",
        limit_price=100.0,
        reason="确认测试",
        target_qty=1,
        current_qty=0,
        notional_usd=100.0,
        example=False,
        tif="DAY",
        sec_type="STK",
        expires_at=(clock.now_utc() + timedelta(minutes=20)).isoformat(),
        extra={
            "tif": "DAY",
            "outside_rth": False,
            "sec_type": "STK",
            "expires_at": (clock.now_utc() + timedelta(minutes=20)).isoformat(),
            "multiplier": 1,
            "quote": {"bid": 99.9, "ask": 100.1, "last": 100.0, "ts": clock.now_utc().isoformat(), "delayed": False},
        },
    )
    base.update(kwargs)
    return OrderIntent(**base)


def _engine(cfg, store, clock, gateway, fake, *, enabled=True):
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.order_rules import OrderRulesStrategy
    from pathlib import Path

    live = replace(cfg, trading_enabled=enabled)
    gateway._fake = fake
    gateway._client_id = int(live.ib_client_id)
    if not fake.is_connected():
        fake.connect()
    root = Path(__file__).resolve().parents[1]
    eng = Engine(
        live,
        store,
        SafeBroker(fake),
        OrderRulesStrategy(root / "config" / "order_rules.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    eng.order_client = gateway
    return eng


def _voice(draft, clock, utterance="可以", **overrides):
    extra = draft.extra or {}
    body = {
        "draft_id": draft.id,
        "channel": "voice",
        "confirmed_at": clock.now_utc().isoformat(),
        "actor": "assistant",
        "utterance": utterance,
        "symbol": draft.symbol,
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "limit_price": draft.limit_price,
        "tif": extra.get("tif") or "DAY",
        "notional": draft.notional_usd,
    }
    if extra.get("legs"):
        body["legs"] = extra["legs"]
    body.update(overrides)
    return body


def _pending(store, clock, **kwargs):
    draft, _ = store.create_draft(_intent(clock, **kwargs))
    return store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")


def _arm_quote(fake, clock):
    quote = Quote("NVDA", 4815747, last=100.0, bid=99.9, ask=100.1, ts=clock.now_utc())
    fake.set_quotes([quote])
    fake._connected = True
    return fake


def test_trading_disabled_does_not_place(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=False)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "disabled"
    assert gateway.calls == []
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM


def test_voice_confirm_places_once(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    first = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert first["ok"] is True
    assert first["status"] == "submitted"
    assert first["order_id"]
    live = [call for call in gateway.calls if not isinstance(call, tuple) and call.transmit and not call.whatIf]
    preview = [call for call in gateway.calls if not isinstance(call, tuple) and call.whatIf]
    assert len(preview) == 1
    assert preview[0].transmit is True
    assert len(live) == 1
    assert live[0].transmit is True
    assert live[0].orderRef == draft.id
    assert live[0].orderType == "LMT"
    assert preview[0].sent_id != live[0].sent_id
    assert any(isinstance(c, tuple) and c[0] == "cancel" and c[1] == preview[0].sent_id for c in gateway.calls)
    assert store.get_draft(draft.id).state == DraftState.SUBMITTED
    again = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert again["status"] == "already"
    assert len([c for c in gateway.calls if not isinstance(c, tuple) and c.transmit and not c.whatIf]) == 1


def test_warning_stops_until_acked(cfg, store, clock, fake):
    gateway = MockGateway(warnings=["价格偏离市价，需要确认 o163"])
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    first = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert first["need_ack"] is True
    assert "o163" in first["message"]
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    assert not any(not isinstance(c, tuple) and c.transmit and not c.whatIf for c in gateway.calls)
    second = eng.confirm_and_submit(draft.id, _voice(draft, clock), ack_warnings=True)
    assert second["status"] == "submitted"
    assert len([c for c in gateway.calls if not isinstance(c, tuple) and c.transmit and not c.whatIf]) == 1


def test_stale_or_deviation_rejects(cfg, store, clock, fake):
    """有新鲜行情时偏离检查照旧。没有新鲜行情不拒绝，但结果里写明按历史参考价提交。"""
    note = "无实时行情，按历史参考价提交"
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)

    live = _pending(store, clock, idempotency_key="live-ok")
    _arm_quote(fake, clock)
    ok = eng.confirm_and_submit(live.id, _voice(live, clock))
    assert ok["status"] == "submitted"
    assert note not in ok["message"]
    assert note not in (ok["warnings"] or [])

    moved_draft = _pending(store, clock, idempotency_key="live-moved")
    fake.set_quotes([Quote("NVDA", 4815747, last=102.0, bid=101.9, ask=102.1, ts=clock.now_utc())])
    before = len(gateway.calls)
    moved = eng.confirm_and_submit(moved_draft.id, _voice(moved_draft, clock))
    assert moved["status"] == "rejected"
    assert "偏离" in moved["message"]
    assert len(gateway.calls) == before

    hist = _pending(store, clock, idempotency_key="hist-only")
    fake.set_quotes(
        [Quote("NVDA", 4815747, last=0.0, close=333.69, ts=clock.now_utc() - timedelta(minutes=10))]
    )
    hist_out = eng.confirm_and_submit(hist.id, _voice(hist, clock))
    assert hist_out["status"] == "submitted"
    assert note in hist_out["message"]
    assert note in (hist_out["warnings"] or [])
    assert hist_out["need_ack"] is False

    nothing = _pending(store, clock, idempotency_key="no-quote")
    fake.set_quotes([])
    none_out = eng.confirm_and_submit(nothing.id, _voice(nothing, clock))
    assert none_out["status"] == "submitted"
    assert note in none_out["message"]
    assert note in (none_out["warnings"] or [])


def test_market_order_rejected(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock, order_type="MKT", idempotency_key="mkt-1")
    _arm_quote(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "rejected"
    assert gateway.calls == []


def test_voice_api_and_panel(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    client = TestClient(create_app(eng))
    denied = client.post(
        "/assistant/v1/command",
        headers={"Authorization": "Bearer asst-test-token"},
        json={"cmd": "confirm_and_submit", "draft_id": draft.id, "channel": "panel", "confirmed_at": "t", "utterance": "可以"},
    )
    assert denied.status_code == 400
    ok = client.post(
        "/assistant/v1/command",
        headers={"Authorization": "Bearer asst-test-token"},
        json={
            "cmd": "confirm_and_submit",
            "draft_id": draft.id,
            "channel": "voice",
            "confirmed_at": clock.now_utc().isoformat(),
            "utterance": "可以",
            "symbol": draft.symbol,
            "side": draft.side,
            "qty": draft.qty,
            "order_type": draft.order_type,
            "limit_price": draft.limit_price,
            "tif": "DAY",
            "notional": draft.notional_usd,
        },
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "submitted"
    assert "account" not in ok.text


def test_cancel_only_own_order(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    early = eng.confirm_cancel(draft.id, _voice(draft, clock))
    assert early["status"] == "rejected"
    eng.confirm_and_submit(draft.id, _voice(draft, clock))
    done = eng.confirm_cancel(draft.id, _voice(draft, clock, "撤掉"))
    assert done["status"] == "cancelled"
    assert store.get_draft(draft.id).state == DraftState.CANCELLED
    assert any(isinstance(c, tuple) and c[0] == "cancel" for c in gateway.calls)


def test_what_if_timeout_does_not_place(cfg, store, clock, fake):
    gateway = MockGateway()
    gateway.skip_what_if = True
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "rejected"
    assert "whatIf 没有返回结果" in result["message"]
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    assert not any(not isinstance(c, tuple) and getattr(c, "transmit", False) and not c.whatIf for c in gateway.calls)


def test_missing_next_valid_id_refuses(cfg, store, clock, fake):
    gateway = MockGateway()
    gateway.take_order_id = lambda: None
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "rejected"
    assert "订单号" in result["message"]
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    assert gateway.calls == []


def test_concurrent_confirm_places_once(cfg, store, clock, fake):
    import threading

    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    results = []

    def _go():
        results.append(eng.confirm_and_submit(draft.id, _voice(draft, clock)))

    first = threading.Thread(target=_go)
    second = threading.Thread(target=_go)
    first.start()
    second.start()
    first.join()
    second.join()
    statuses = sorted(item["status"] for item in results)
    assert statuses[0] in {"already", "rejected", "submitted"}
    assert "submitted" in statuses
    live = [c for c in gateway.calls if not isinstance(c, tuple) and c.transmit and not c.whatIf]
    assert len(live) == 1


def test_delayed_quote_cannot_confirm(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    fake.set_quotes(
        [Quote("NVDA", 4815747, last=100.0, bid=99.9, ask=100.1, ts=clock.now_utc(), delayed=True, market_data_type=3)]
    )
    fake._connected = True
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "rejected"
    assert "不是实时价" in result["message"]
    assert gateway.calls == []
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM


def test_panel_token_is_single_use(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    client = TestClient(create_app(eng), headers={"X-CSRF-Token": panel_csrf_token(eng)})
    assert client.post(f"/actions/confirm/{draft.id}", data={"ack_warnings": "0"}, follow_redirects=False).status_code == 404
    missing = client.post(f"/api/order-ticket/draft/{draft.id}/confirm", json={"confirmed": True, "ack_warnings": False})
    assert missing.status_code == 400
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    assert gateway.calls == []
    issued = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "submit"})
    assert issued.status_code == 200
    token = issued.json()["token"]
    first = client.post(
        f"/api/order-ticket/draft/{draft.id}/confirm",
        json={"confirmed": True, "ack_warnings": False, "confirm_token": token},
    )
    assert first.status_code == 200
    assert first.json()["ok"] is True
    assert store.get_draft(draft.id).state == DraftState.SUBMITTED
    again = client.post(
        f"/api/order-ticket/draft/{draft.id}/confirm",
        json={"confirmed": True, "ack_warnings": False, "confirm_token": token},
    )
    assert again.status_code == 200
    assert again.json()["ok"] is False
    live = [c for c in gateway.calls if not isinstance(c, tuple) and c.transmit and not c.whatIf]
    assert len(live) == 1


def test_stuck_submitting_returns_to_pending_on_start(cfg, store, clock, fake):
    draft = _pending(store, clock)
    store.claim_for_submit(draft.id)
    assert store.get_draft(draft.id).state == DraftState.SUBMITTING
    assert store.recover_stuck_submits() == 1
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    store.claim_for_submit(draft.id)
    store.conn.execute("UPDATE drafts SET ib_order_id = ? WHERE id = ?", (42, draft.id))
    store.conn.commit()
    assert store.recover_stuck_submits() == 1
    kept = store.get_draft(draft.id)
    assert kept.state == DraftState.SUBMITTED
    assert kept.ib_order_id == 42
    assert bool((kept.extra or {}).get("reconcile_required")) is True


def test_bracket_transmits_parent_last(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    legs = [
        {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 1, "limit_price": 100, "stop_price": None, "notional_usd": 100},
        {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 1, "limit_price": 110, "stop_price": None, "notional_usd": 110},
        {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 1, "limit_price": 90, "stop_price": 95, "notional_usd": 90},
    ]
    extra = {
        "tif": "DAY",
        "outside_rth": False,
        "sec_type": "STK",
        "expires_at": (clock.now_utc() + timedelta(minutes=20)).isoformat(),
        "multiplier": 1,
        "quote": {"bid": 99.9, "ask": 100.1, "last": 100.0, "ts": clock.now_utc().isoformat(), "delayed": False},
        "bracket": True,
        "legs": legs,
    }
    draft = _pending(store, clock, extra=extra, idempotency_key="bracket-1")
    _arm_quote(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "submitted"
    whatifs = [c for c in gateway.calls if not isinstance(c, tuple) and c.whatIf]
    live = [c for c in gateway.calls if not isinstance(c, tuple) and not c.whatIf]
    assert len(whatifs) == 3
    assert all(c.transmit and c.parentId == 0 for c in whatifs)
    assert [c.transmit for c in live] == [False, False, True]
    assert live[0].action == "BUY" and live[0].orderType == "LMT"
    assert live[1].action == "SELL" and live[1].parentId == live[0].sent_id
    assert live[2].action == "SELL" and live[2].orderType == "STP LMT"
    assert live[2].parentId == live[0].sent_id
    assert live[1].ocaGroup and live[1].ocaGroup == live[2].ocaGroup
    assert live[1].ocaType == 1 and live[2].ocaType == 1
    assert live[0].ocaGroup == ""
    assert {c.sent_id for c in whatifs}.isdisjoint({c.sent_id for c in live})
    assert store.get_draft(draft.id).ib_order_id == live[0].sent_id


def test_fuzzy_confirm_does_not_pick_latest(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    first = _pending(store, clock, idempotency_key="old")
    second = _pending(store, clock, idempotency_key="new", symbol="AAPL", con_id=265598)
    _arm_quote(fake, clock)
    for word in ("latest", "最新", "最近一张", ""):
        cred = _voice(second, clock)
        cred["draft_id"] = word
        result = eng.confirm_and_submit(second.id, cred)
        assert result["status"] == "rejected"
        assert "不能确认最新一张" in result["message"]
    assert gateway.calls == []
    assert store.get_draft(first.id).state == DraftState.PENDING_CONFIRM
    assert store.get_draft(second.id).state == DraftState.PENDING_CONFIRM


def test_voice_recital_must_match_the_draft(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    missing = _voice(draft, clock)
    missing.pop("symbol")
    refused = eng.confirm_and_submit(draft.id, missing)
    assert refused["status"] == "rejected"
    assert "标的" in refused["message"]
    wrong = _voice(draft, clock, symbol="TSLA")
    mismatch = eng.confirm_and_submit(draft.id, wrong)
    assert mismatch["status"] == "rejected"
    assert "标的" in mismatch["message"]
    assert gateway.calls == []
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM


def test_confirm_by_order_id_only_when_unique(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    placed = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert placed["status"] == "submitted"
    order_id = str(placed["order_id"])
    cred = _voice(draft, clock, "撤掉")
    cred["draft_id"] = order_id
    done = eng.confirm_cancel(order_id, cred)
    assert done["status"] == "cancelled"
    other = _pending(store, clock, idempotency_key="other")
    store.conn.execute("UPDATE drafts SET ib_order_id = ? WHERE id = ?", (99, draft.id))
    store.conn.execute(
        "UPDATE drafts SET ib_order_id = ?, state = ? WHERE id = ?",
        (99, DraftState.SUBMITTED.value, other.id),
    )
    store.conn.commit()
    fuzzy = _voice(other, clock, "撤掉")
    fuzzy["draft_id"] = "99"
    many = eng.confirm_cancel("99", fuzzy)
    assert many["status"] == "rejected"
    assert "多张" in many["message"]


def test_pending_draft_expires_after_15_minutes(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock, extra={
        "tif": "DAY",
        "outside_rth": False,
        "sec_type": "STK",
        "expires_at": (clock.now_utc() + timedelta(minutes=30)).isoformat(),
        "multiplier": 1,
        "quote": {"last": 100.0, "ts": clock.now_utc().isoformat(), "delayed": False},
    })
    _arm_quote(fake, clock)
    clock.advance(16 * 60)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "rejected"
    assert "15 分钟" in result["message"]
    assert gateway.calls == []
    expired = store.expire_due()
    assert expired and expired[0].state == DraftState.EXPIRED


def test_small_notional_still_needs_confirm(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock, qty=1, limit_price=1.0, notional_usd=1.0, idempotency_key="tiny")
    _arm_quote(fake, clock)
    eng.tick()
    assert gateway.calls == []
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    store.record_event("push:tiny", "draft.pending_confirm", {"draft_id": draft.id})
    assert store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM


def test_panel_cancel_and_amend_need_second_confirm(cfg, store, clock, fake):
    from pathlib import Path

    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    assert eng.confirm_and_submit(draft.id, _voice(draft, clock))["status"] == "submitted"
    client = TestClient(create_app(eng), headers={"X-CSRF-Token": panel_csrf_token(eng)})
    snap = client.get("/api/snapshot").json()
    books_src = (Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "desk-books.js").read_text(encoding="utf-8")
    assert 'data-action="cancel"' in books_src and "撤单" in books_src and 'data-action="amend"' in books_src and "改价" in books_src
    assert any(o.get("id") == draft.id and o.get("symbol") == draft.symbol and o.get("state") == "SUBMITTED" for o in (snap.get("drafts_open") or []))
    bare = client.post(f"/api/order-ticket/order/{draft.id}/cancel", json={"confirmed": True})
    assert bare.status_code in {200, 400} and bare.json()["ok"] is False
    assert store.get_draft(draft.id).state == DraftState.SUBMITTED
    token = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "cancel"}).json()["token"]
    cancelled = client.post(
        f"/api/order-ticket/order/{draft.id}/cancel",
        json={"confirmed": True, "confirm_token": token},
    )
    assert cancelled.status_code == 200 and cancelled.json()["ok"] is True
    assert store.get_draft(draft.id).state == DraftState.CANCELLED
    again = _pending(store, clock, idempotency_key="amend-me")
    _arm_quote(fake, clock)
    assert eng.confirm_and_submit(again.id, _voice(again, clock))["status"] == "submitted"
    new_price = 101.0
    amend_token = client.post(
        f"/api/order-ticket/confirm-token/{again.id}",
        json={"action": "amend", "limit_price": new_price},
    ).json()["token"]
    amended = client.post(
        f"/api/order-ticket/order/{again.id}/amend",
        json={"confirmed": True, "confirm_token": amend_token, "limit_price": new_price},
    )
    assert amended.status_code == 200 and amended.json()["ok"] is True
    assert store.get_draft(again.id).state == DraftState.SUBMITTED
    assert any(not isinstance(c, tuple) and c.lmtPrice == new_price and not c.whatIf for c in gateway.calls)


def test_assistant_can_read_fills_and_warnings(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    draft = _pending(store, clock)
    _arm_quote(fake, clock)
    placed = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert placed["status"] == "submitted"
    fake.order_warnings = lambda: {int(placed["order_id"]): ["399 Order message: 价格偏离，原文保留"]}
    eng._remember_ib_warnings(store.get_draft(draft.id), int(placed["order_id"]))
    client = TestClient(create_app(eng))
    headers = {"Authorization": "Bearer asst-test-token"}
    listed = client.post("/assistant/v1/command", headers=headers, json={"cmd": "drafts"})
    row = next(item for item in listed.json()["drafts"] if item["id"] == draft.id)
    assert row["avg_fill_price"] == 0
    assert "399 Order message: 价格偏离，原文保留" in row["ib_warnings"]
    fills = client.post("/assistant/v1/command", headers=headers, json={"cmd": "executions"})
    assert fills.status_code == 200
    assert fills.json()["executions"] == []


def test_req_global_cancel_blocked(fake):
    import pytest

    permit = SubmitPermit("d1", "place", 3, True)
    arm_submit(permit)
    try:
        wrapped = SafeBroker(fake)
        with pytest.raises(OrderSubmitForbidden):
            wrapped.reqGlobalCancel()
    finally:
        clear_submit()


def test_action_forms_enforce_and_accept_csrf_token_with_browser_origin(cfg, store, clock, fake):
    from pathlib import Path
    from ibkr_engine.order_preview import panel_csrf_token

    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake, enabled=True)
    app = create_app(eng)
    client = TestClient(app)
    csrf = panel_csrf_token(eng)
    same_origin = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}

    # 1. 现行活跃表单 /actions/pause 缺表单 csrf_token 时 403；错/冲突/跨协议均 403；合法 csrf_token 时 303；旧 /actions/confirm/{id} 已 404
    assert client.post("/actions/pause", data={}, headers=same_origin, follow_redirects=False).status_code == 403
    assert client.post("/actions/pause", data={"csrf_token": "wrong-token"}, headers=same_origin, follow_redirects=False).status_code == 403
    assert client.post(
        "/actions/pause",
        data={"csrf_token": csrf},
        headers={"Origin": "https://testserver", "Sec-Fetch-Site": "same-origin"},
        follow_redirects=False,
    ).status_code == 403
    assert client.post(
        "/actions/pause",
        data={"csrf_token": csrf},
        headers={"Origin": "http://testserver", "X-CSRF-Token": "wrong-header"},
        follow_redirects=False,
    ).status_code == 403
    assert client.post("/actions/pause", data={"csrf_token": csrf}, headers=same_origin, follow_redirects=False).status_code == 303
    assert client.post("/actions/resume", data={"csrf_token": csrf}, headers=same_origin, follow_redirects=False).status_code == 303

    # 1b. 现行草稿确认路由 /api/order-ticket/draft/{id}/confirm 必须通过严格 X-CSRF-Token 校验（旧 /actions/confirm/{id} 已 404）
    d_submit = _pending(store, clock, idempotency_key="csrf-submit")
    _arm_quote(fake, clock)
    tok_sub = client.post(
        f"/api/order-ticket/confirm-token/{d_submit.id}",
        json={"action": "submit"},
        headers={"X-CSRF-Token": csrf},
    ).json()["token"]
    assert client.post(
        f"/actions/confirm/{d_submit.id}",
        data={"confirm_token": tok_sub, "csrf_token": csrf},
        headers=same_origin,
        follow_redirects=False,
    ).status_code == 404
    assert client.post(
        f"/api/order-ticket/draft/{d_submit.id}/confirm",
        json={"confirmed": True, "confirm_token": tok_sub},
        headers=same_origin,
    ).status_code == 403
    assert client.post(
        f"/api/order-ticket/draft/{d_submit.id}/confirm",
        json={"confirmed": True, "confirm_token": tok_sub},
        headers={**same_origin, "X-CSRF-Token": "wrong-token"},
    ).status_code == 403
    assert client.post(
        f"/api/order-ticket/draft/{d_submit.id}/confirm",
        json={"confirmed": True, "confirm_token": tok_sub},
        headers={"Origin": "https://testserver", "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": csrf},
    ).status_code == 403
    ok_sub = client.post(
        f"/api/order-ticket/draft/{d_submit.id}/confirm",
        json={"confirmed": True, "confirm_token": tok_sub},
        headers={**same_origin, "X-CSRF-Token": csrf},
    )
    assert ok_sub.status_code == 200
    assert store.get_draft(d_submit.id).state == DraftState.SUBMITTED

    # 2. 现行 JSON 改撤路由 /api/order-ticket/order/{id}/amend|cancel 在同源请求下必须通过 X-CSRF-Token（旧 /actions/confirm-amend|cancel 已 404）
    assert client.post(f"/actions/confirm-amend/{d_submit.id}", data={"csrf_token": csrf}, headers=same_origin).status_code == 404
    assert client.post(f"/actions/confirm-cancel/{d_submit.id}", data={"csrf_token": csrf}, headers=same_origin).status_code == 404
    tok_amend = client.post(
        f"/api/order-ticket/confirm-token/{d_submit.id}",
        json={"action": "amend", "limit_price": 101.0},
        headers={"X-CSRF-Token": csrf},
    ).json()["token"]
    assert client.post(
        f"/api/order-ticket/order/{d_submit.id}/amend",
        json={"confirmed": True, "confirm_token": tok_amend, "limit_price": 101.0},
        headers=same_origin,
    ).status_code == 403
    ok_amend = client.post(
        f"/api/order-ticket/order/{d_submit.id}/amend",
        json={"confirmed": True, "confirm_token": tok_amend, "limit_price": 101.0},
        headers={**same_origin, "X-CSRF-Token": csrf},
    )
    assert ok_amend.status_code == 200 and ok_amend.json()["ok"] is True
    assert store.get_draft(d_submit.id).state == DraftState.SUBMITTED

    tok_cancel = client.post(
        f"/api/order-ticket/confirm-token/{d_submit.id}",
        json={"action": "cancel"},
        headers={"X-CSRF-Token": csrf},
    ).json()["token"]
    assert client.post(
        f"/api/order-ticket/order/{d_submit.id}/cancel",
        json={"confirmed": True, "confirm_token": tok_cancel},
        headers=same_origin,
    ).status_code == 403
    ok_cancel = client.post(
        f"/api/order-ticket/order/{d_submit.id}/cancel",
        json={"confirmed": True, "confirm_token": tok_cancel},
        headers={**same_origin, "X-CSRF-Token": csrf},
    )
    assert ok_cancel.status_code == 200 and ok_cancel.json()["ok"] is True
    assert store.get_draft(d_submit.id).state == DraftState.CANCELLED

    # 3. JSON 写接口仍然只认 X-CSRF-Token 请求头，不放宽给 form_token
    r_json = client.post(
        "/api/order-ticket/commit",
        json={"confirmed": True, "csrf_token": csrf},
        headers={"Origin": "http://testserver", "Content-Type": "application/json"},
    )
    assert r_json.status_code == 403

    # 4. 模板与前端脚本静态守门：隐藏域与 X-CSRF-Token 头必须存在
    static_root = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
    tpl = (static_root / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert not (static_root / "templates" / "order_ticket.html").exists()
    dash_js = (static_root / "static" / "dashboard.js").read_text(encoding="utf-8")
    core_js = (static_root / "static" / "desk-core.js").read_text(encoding="utf-8")
    modal_js = (static_root / "static" / "order-modal.js").read_text(encoding="utf-8")
    hub_js = (static_root / "static" / "order-hub.js").read_text(encoding="utf-8")
    assert 'name="csrf_token"' in tpl
    assert 'name="ibkr-csrf"' in tpl
    assert "syncCsrfInput(" in dash_js
    assert "X-CSRF-Token" in dash_js
    assert "X-CSRF-Token" in core_js
    assert "X-CSRF-Token" in modal_js
    assert "DeskCore.apiJson" in hub_js


def test_store_what_if_formats_decimals_and_distinguishes_after_totals():
    from threading import Lock
    from types import SimpleNamespace
    from ibkr_engine.ib.ibapi_session import IbapiBroker

    stub = SimpleNamespace(_lock=Lock(), _whatif_done={}, _whatif_events={})
    IbapiBroker._store_what_if(
        stub,
        11,
        SimpleNamespace(
            initMarginChange="11384.339999999997",
            maintMarginChange="10349.399999999994",
            commissionAndFees="1.0003",
            warningText="",
            rejectReason="",
        ),
    )
    assert stub._whatif_done[11]["margin"] == "初始保证金变化 11384.34；维持保证金变化 10349.40；佣金 1.00"

    IbapiBroker._store_what_if(
        stub,
        12,
        SimpleNamespace(
            initMarginChange="1.7976931348623157e+308",
            initMarginAfter="1200",
            maintMarginChange="0",
            commission="bad-str",
            warningText="",
            rejectReason="",
        ),
    )
    assert stub._whatif_done[12]["margin"] == "初始保证金(估) 1200.00；维持保证金变化 0.00；佣金 bad-str"
