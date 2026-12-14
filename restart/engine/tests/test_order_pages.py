"""下单页和 AI 草稿紧凑表（#123 / #127）。测试只用假客户端，不连真实账户。"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.order_page import (
    READONLY_ZH,
    TRADING_OFF_ZH,
    estimated_notional,
    price_basis_zh,
)
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")


class MockGateway:
    def __init__(self):
        self.calls = []
        self.what_if_result = None
        self._next_id = 91000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        current = self._next_id
        self._next_id += 1
        return current

    def _place(self, order_id, contract, order):
        self.calls.append(order)
        if order.whatIf:
            self.what_if_result = {"margin": "初始保证金 +1", "warnings": [], "reject": ""}

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", order_id, manual))


def _visible(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


def test_nav_has_order_and_ai_draft_pages_and_no_position_popup():
    nav = HTML.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    sidenav = HTML.split('<nav class="sidenav"', 1)[1].split("</nav>", 1)[0]
    assert 'data-nav="place"' not in sidenav
    assert 'data-nav="drafts"' not in sidenav
    assert 'data-nav="fills"' not in sidenav
    assert 'data-nav="orders"' in sidenav
    assert '<a href="#place"' not in nav
    assert '<a href="#drafts"' not in nav
    assert '<a href="#ai-drafts"' not in nav
    assert 'id="page-place"' not in HTML
    assert 'id="page-drafts"' not in HTML
    assert 'id="page-ai-drafts"' not in HTML
    assert 'id="btn-quick-order"' not in HTML
    assert "order-modal.js" in HTML
    assert "order-hub.js" in HTML
    assert "order-ticket.js" in HTML
    assert "draft-card.js" not in HTML
    assert "order-page.js" not in HTML
    assert 'id="order-form"' not in HTML
    positions = HTML.split('id="page-positions"', 1)[1].split('id="page-orders"', 1)[0]
    assert "order-form" not in positions
    assert "order-ticket-popup" not in HTML
    assert "data-position-ticket" not in HTML
    assert "持仓行" not in positions
    js = (WEB / "static" / "panel-render.js").read_text(encoding="utf-8")
    render = js.split("function renderDrafts", 1)[1].split("function ", 1)[0]
    assert "DraftCard" not in render
    assert "draft-card" not in render


def test_estimated_notional_and_percent_basis():
    amount, text = estimated_notional(10, 180, 1)
    assert amount == 1800
    assert text == "1,800.00"
    opt, opt_text = estimated_notional(2, 1.5, 100)
    assert opt == 300
    assert opt_text == "300.00"
    market, market_text = estimated_notional(10, 0, 1, order_type="MKT", last=190)
    assert market == 1900
    assert "190.00" in market_text
    empty, empty_text = estimated_notional(10, 0, 1, order_type="MKT", last=None)
    assert empty is None
    assert "暂无现价" in empty_text
    line = price_basis_zh(
        {
            "sentence": "现价下浮 2% 买入",
            "reference_zh": "参考价：实时现价 100",
            "quote": {"ts": "2026-10-05T05:00:00+00:00"},
        },
        98,
    )
    assert "算出的限价 98.00" in line
    assert "实时现价 100" in line
    assert "2026-10-05T05:00:00+00:00" in line
    assert price_basis_zh({"sentence": "买入 AAPL 10 股 限价 180"}, 180) == ""


def test_trading_off_and_readonly_refuse_without_placing(engine, fake):
    gateway = MockGateway()
    engine.order_client = gateway
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.post("/actions/place-order", data={"symbol": "AAPL"}).status_code == 404
    before = len(engine.store.list_drafts())
    prv = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180},
    ).json()
    off = client.post(
        "/api/order-ticket/commit",
        json={
            "confirmed": True,
            "preview_id": prv["preview_id"],
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 180,
        },
    )
    assert off.status_code == 403
    assert off.json()["ok"] is False
    assert gateway.calls == []
    assert len(engine.store.list_drafts()) == before

    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=True)
    prv2 = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180},
    ).json()
    blocked = client.post(
        "/api/order-ticket/commit",
        json={
            "confirmed": True,
            "preview_id": prv2["preview_id"],
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 180,
        },
    )
    assert blocked.status_code == 403
    assert gateway.calls == []
    assert len(engine.store.list_drafts()) == before


def test_direct_place_when_enabled_and_not_readonly(engine, fake):
    gateway = MockGateway()
    engine.order_client = gateway
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    prv = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "BUY", "qty": 2, "order_type": "LMT", "limit_price": 180},
    ).json()
    sent = client.post(
        "/api/order-ticket/commit",
        json={
            "confirmed": True,
            "preview_id": prv["preview_id"],
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 180,
        },
    )
    assert sent.status_code == 200
    assert sent.json()["placed"] is True
    live = [call for call in gateway.calls if not isinstance(call, tuple) and not call.whatIf]
    assert len(live) == 1
    assert live[0].action == "BUY"
    assert live[0].orderType == "LMT"
    assert float(live[0].totalQuantity) == 2
    draft = engine.store.list_drafts()[-1]
    assert draft.state == DraftState.SUBMITTED
    assert str((draft.extra or {}).get("source") or "") == "ticket"
    assert draft.id not in {row.id for row in engine._drafts_pending()}

    prv_mkt = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "SELL", "qty": 3, "order_type": "MKT"},
    ).json()
    market = client.post(
        "/api/order-ticket/commit",
        json={
            "confirmed": True,
            "preview_id": prv_mkt["preview_id"],
            "symbol": "AAPL",
            "side": "SELL",
            "qty": 3,
            "order_type": "MKT",
        },
    )
    assert market.status_code == 200
    assert market.json()["placed"] is True
    markets = [call for call in gateway.calls if not isinstance(call, tuple) and not call.whatIf and call.orderType == "MKT"]
    assert len(markets) == 1
    from ibkr_engine.trading.submit import _UNSET_DOUBLE

    assert float(markets[0].lmtPrice) == _UNSET_DOUBLE
    assert float(markets[0].auxPrice) == _UNSET_DOUBLE
    assert engine.store.list_drafts()[-1].notional_usd == 570


def test_chat_still_only_creates_a_draft(engine):
    gateway = MockGateway()
    engine.order_client = gateway
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    message = engine.accept_chat_sentence("卖出 AAPL 10 股 限价 180", actor="fengge")
    assert gateway.calls == []
    draft = engine.store.list_drafts()[-1]
    assert draft.state == DraftState.PENDING_CONFIRM
    assert "草稿" in message or draft.symbol == "AAPL"
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    snap = client.get("/api/snapshot").json()
    assert any(item["id"] == draft.id for item in snap["drafts_pending"])
    assert client.get("/api/order-form", params={"draft_id": draft.id}).status_code == 404
    body = engine.order_form_public(draft.id)
    assert body is not None
    assert body["symbol"] == "AAPL"
    assert body["side"] == "SELL"
    assert body["qty"] == 10
    assert body["price"] == 180
    assert body["notional"] == 1800
    assert client.post(f"/actions/veto/{draft.id}", data={"return_page": "orders"}, follow_redirects=False).status_code == 404
    veto = client.post(f"/api/order-ticket/draft/{draft.id}/veto", json={})
    assert veto.status_code == 200
    assert veto.json()["ok"] is True
    assert engine.store.get_draft(draft.id).state == DraftState.VETOED
    assert gateway.calls == []
    gone = client.get("/api/snapshot").json()
    assert all(item["id"] != draft.id for item in gone["drafts_pending"])
