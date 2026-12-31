"""新面板下单区。只用假客户端，不连真实账户。没有确认就不报单。"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.models import OrderIntent, Position
from ibkr_engine.order_ticket import (
    TicketMarket,
    confirmation_waived,
    estimated_commission,
    prepare_ticket,
)
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 10, 3, 16, 0, tzinfo=timezone.utc)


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


def _live(gateway: MockGateway):
    return [call for call in gateway.calls if not isinstance(call, tuple) and not call.whatIf]


def _arm(engine, fake, *, enabled: bool):
    gateway = MockGateway()
    engine.order_client = gateway
    engine.cfg = replace(engine.cfg, trading_enabled=enabled)
    fake.set_readonly(confirmed=False)
    engine.start()
    return gateway


def _voice(draft, clock, utterance: str, *, actor: str = "assistant") -> dict:
    extra = draft.extra or {}
    return {
        "draft_id": draft.id,
        "channel": "voice",
        "confirmed_at": clock.now_utc().isoformat(),
        "actor": actor,
        "utterance": utterance,
        "symbol": draft.symbol,
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "limit_price": draft.limit_price,
        "tif": extra.get("tif") or "DAY",
        "notional": draft.notional_usd,
        "legs": extra.get("legs"),
    }


def test_all_types_enabled_and_never_waive_confirmation():
    market = TicketMarket(last=190, bid=189.9, ask=190.1, name="Apple", con_id=265598, underlying_con_id=265598)
    valid_payloads = [
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 185},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "MKT"},
        {"symbol": "AAPL", "side": "SELL", "qty": 1, "order_type": "STP", "stop_price": 180},
        {"symbol": "AAPL", "side": "SELL", "qty": 1, "order_type": "STP LMT", "stop_price": 180, "limit_price": 179},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LIT", "stop_price": 185, "limit_price": 185.5},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "MIT", "stop_price": 185},
        {"symbol": "AAPL", "side": "SELL", "qty": 1, "order_type": "TRAIL", "trailing_percent": 2.5},
        {"symbol": "AAPL", "side": "SELL", "qty": 1, "order_type": "TRAIL LIMIT", "trailing_percent": 2.5, "stop_price": 185, "limit_offset": -0.2},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "TRAIL LIMIT", "trailing_percent": 2.0, "lmt_price_offset": 0.1},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "MOC"},
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LOC", "limit_price": 189},
    ]
    for payload in valid_payloads:
        prepared, err = prepare_ticket(payload, market, now=NOW)
        assert err == "", (payload["order_type"], err)
        assert prepared is not None
        assert prepared.sheet["confirmation_waived"] is False
    bad_type, bad_err = prepare_ticket(
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "BOGUS", "limit_price": 180},
        market,
        now=NOW,
    )
    assert bad_type is None
    assert "不支持" in bad_err
    for raw_opt_blocked in ("MKT", "STP", "TRAIL", "MIT", "MOC", "LOC"):
        opt_p, opt_err = prepare_ticket(
            {
                "symbol": "AAPL",
                "sec_type": "OPT",
                "expiry": "20260619",
                "strike": 190,
                "right": "C",
                "side": "BUY",
                "qty": 1,
                "order_type": raw_opt_blocked,
                "limit_price": 5.0,
                "stop_price": 4.5,
                "trailing_percent": 2.0,
            },
            market,
            now=NOW,
        )
        assert opt_p is None and opt_err
    bag, bag_why = prepare_ticket(
        {"symbol": "AAPL", "sec_type": "BAG", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 1},
        market,
        now=NOW,
    )
    assert bag is None and "多腿" in bag_why
    for amount in (0.01, 1, 100, 1_000_000):
        assert confirmation_waived(amount) is False
    assert estimated_commission(100, 190) == 1
    assert estimated_commission(1, 10) == 0.1
    assert estimated_commission(2, 3.5, sec_type="OPT") == 1.3
    blocked, why = prepare_ticket(
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180, "deposit": 1},
        market,
        now=NOW,
    )
    assert blocked is None
    assert "出入金" in why
    cond, cond_why = prepare_ticket(
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180, "conditions": [{"k": "px", "op": "ge", "v": 195}]},
        market,
        now=NOW,
    )
    assert cond_why == ""
    assert cond is not None
    assert len(cond.conditions) == 1


def test_attached_stop_is_refused_when_rounding_eats_the_gap():
    """期权 3 块以上最少跳 5 分，3.02/3.00 会取整成同一个价：说清楚，不悄悄发。带在新单上、挂给持仓两种都要。"""
    opt = {"symbol": "NVDA", "sec_type": "OPT", "expiry": "20270115", "strike": 200, "right": "C", "qty": 1, "order_type": "LMT"}
    market = TicketMarket(last=4, bid=3.9, ask=4.1, position_qty=1, position_avg=4, name="NVDA", sec_type="OPT", multiplier=100, right="C", penny_pilot=True)
    for kind in ({"side": "BUY", "limit_price": 4, "stop_loss": True}, {"side": "SELL", "intent": "oca_tp_sl", "stop_loss": True}):
        for limit, bad in ((3.0, True), (2.9, False)):
            out, why = prepare_ticket({**opt, **kind, "stop_loss_price": 3.02, "stop_loss_limit": limit}, market, now=NOW)
            assert ("没有缓冲" in why) is bad and (out is None) is bad, (kind, limit, why)


def test_bracket_close_and_stop_limit_shapes():
    market = TicketMarket(last=190, bid=189.9, ask=190.1, position_qty=10, position_avg=100, name="Apple")
    bracket, err = prepare_ticket(
        {
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 180,
            "take_profit": True,
            "take_profit_price": 200,
            "stop_loss": True,
            "stop_loss_price": 170,
        },
        market,
        now=NOW,
    )
    assert err == ""
    assert bracket is not None
    assert [leg["role"] for leg in bracket.legs] == ["parent", "take_profit", "stop"]
    assert bracket.legs[2]["order_type"] == "STP LMT"
    labels = [row[0] for row in bracket.sheet["rows"]]
    for name in ("标的", "方向", "数量", "类型", "价格", "预估金额", "预估佣金", "止盈", "止损"):
        assert name in labels
    sell_attach, sell_why = prepare_ticket(
        {
            "symbol": "AAPL",
            "side": "SELL",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 180,
            "take_profit": True,
            "stop_loss": True,
            "take_profit_price": 170,
            "stop_loss_price": 200,
        },
        market,
        now=NOW,
    )
    assert sell_attach is None
    assert "OCA" in sell_why
    closed, close_err = prepare_ticket(
        {"symbol": "AAPL", "intent": "close", "order_type": "LMT", "limit_price": 191, "qty": 1},
        market,
        now=NOW,
    )
    assert close_err == ""
    assert closed is not None
    assert closed.side == "SELL"
    assert closed.qty == 1
    assert closed.intent == "close"
    assert "平仓" in closed.sheet["direction_zh"]
    full_closed, full_err = prepare_ticket(
        {"symbol": "AAPL", "intent": "close", "order_type": "LMT", "limit_price": 191},
        market,
        now=NOW,
    )
    assert full_err == ""
    assert full_closed is not None
    assert full_closed.qty == 10
    stop, stop_err = prepare_ticket(
        {
            "symbol": "AAPL",
            "side": "SELL",
            "qty": 3,
            "order_type": "STP LMT",
            "stop_price": 180,
            "limit_price": 179,
        },
        market,
        now=NOW,
    )
    assert stop_err == ""
    assert stop is not None
    assert stop.order_type == "STP LMT"
    assert stop.stop_price == 180


def test_preview_and_unconfirmed_commit_do_not_place(engine, fake):
    gateway = _arm(engine, fake, enabled=True)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    before = len(engine.store.list_drafts())
    body = {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 1}
    preview = client.post("/api/order-ticket/preview", json=body)
    assert preview.status_code == 200
    assert preview.json()["placed"] is False
    assert preview.json()["confirmation_waived"] is False
    assert "预估金额" in [row[0] for row in preview.json()["sheet"]["rows"]]
    skipped = client.post("/api/order-ticket/commit", json=body)
    assert skipped.json()["placed"] is False
    assert skipped.json()["draft_id"] == ""
    assert gateway.calls == []
    assert len(engine.store.list_drafts()) == before
    tiny = client.post("/api/order-ticket/commit", json={**body, "confirmed": False, "limit_price": 0.01, "qty": 1})
    assert tiny.json()["placed"] is False
    assert _live(gateway) == []


def _preview_commit(client, body):
    pv = client.post("/api/order-ticket/preview", json=body).json()
    assert pv.get("ok") is True, pv
    return client.post("/api/order-ticket/commit", json={**body, "preview_id": pv["preview_id"]})


def test_trading_off_and_readonly_only_draft(engine, fake):
    gateway = _arm(engine, fake, enabled=False)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    body = {"symbol": "AAPL", "side": "BUY", "qty": 2, "order_type": "LMT", "limit_price": 180, "confirmed": True}
    # 拒绝缺少 preview_id 的直接 commit
    no_pv = client.post("/api/order-ticket/commit", json=body)
    assert no_pv.status_code == 400
    assert no_pv.json()["placed"] is False

    # 开关关闭 + 有效 preview_id：直接 403 拒绝且零幽灵草稿
    drafted = _preview_commit(client, body)
    assert drafted.status_code == 403
    assert drafted.json()["placed"] is False
    assert drafted.json()["status"] == "disabled"
    assert drafted.json()["draft_id"] == ""
    assert engine.store.list_drafts() == []
    assert gateway.calls == []

    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=True)
    blocked = _preview_commit(
        client,
        {"symbol": "AAPL", "side": "SELL", "qty": 1, "order_type": "LMT", "limit_price": 180, "confirmed": True},
    )
    assert blocked.status_code == 403
    assert blocked.json()["placed"] is False
    assert blocked.json()["status"] == "readonly"
    assert blocked.json()["draft_id"] == ""
    assert engine.store.list_drafts() == []
    assert _live(gateway) == []


def test_confirmed_panel_places_limit_stop_bracket_and_close(engine, fake, clock):
    gateway = _arm(engine, fake, enabled=True)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    limit = _preview_commit(
        client,
        {"symbol": "AAPL", "side": "BUY", "qty": 2, "order_type": "LMT", "limit_price": 180, "confirmed": True},
    )
    assert limit.json()["placed"] is True
    live = _live(gateway)
    assert len(live) == 1
    assert live[0].action == "BUY"
    assert live[0].orderType == "LMT"
    assert float(live[0].totalQuantity) == 2

    stop = _preview_commit(
        client,
        {
            "symbol": "AAPL",
            "side": "SELL",
            "qty": 1,
            "order_type": "STP LMT",
            "stop_price": 180,
            "limit_price": 179,
            "confirmed": True,
        },
    )
    assert stop.json()["placed"] is True, stop.json()
    stops = [call for call in _live(gateway) if call.orderType == "STP LMT"]
    assert len(stops) == 1
    assert float(stops[0].auxPrice) == 180

    bracket = _preview_commit(
        client,
        {
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 180,
            "take_profit": True,
            "take_profit_price": 200,
            "stop_loss": True,
            "stop_loss_price": 170,
            "confirmed": True,
        },
    )
    assert bracket.json()["placed"] is True, bracket.json()
    parents = [
        call
        for call in _live(gateway)
        if call.orderType == "LMT" and call.action == "BUY" and float(call.lmtPrice) == 180 and float(call.totalQuantity) == 1
    ]
    assert parents
    take = [call for call in _live(gateway) if call.action == "SELL" and call.orderType == "LMT" and float(call.lmtPrice) == 200]
    stop_leg = [call for call in _live(gateway) if call.action == "SELL" and call.orderType == "STP LMT" and float(call.auxPrice) == 170]
    assert len(take) == 1
    assert len(stop_leg) == 1

    fake.set_positions([Position("AAPL", 265598, qty=10, avg_cost=100, market_price=190, sec_type="STK", multiplier=1)])
    closed = _preview_commit(
        client,
        {"symbol": "AAPL", "intent": "close", "order_type": "LMT", "limit_price": 190, "confirmed": True},
    )
    assert closed.json()["placed"] is True, closed.json()
    assert closed.json()["sheet"]["qty"] == 10
    assert closed.json()["sheet"]["side"] == "SELL"
    closes = [call for call in _live(gateway) if call.action == "SELL" and call.orderType == "LMT" and float(call.totalQuantity) == 10]
    assert len(closes) == 1


def test_voice_routine_and_cancel_need_owner_confirmation(engine, fake, clock):
    gateway = _arm(engine, fake, enabled=False)
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="voice-gate-1",
            strategy_id="s1",
            rule_id="r1",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=1.0,
            order_type="LMT",
            limit_price=180.0,
            reason="测试语音门禁",
            target_qty=1.0,
            current_qty=0.0,
            notional_usd=180.0,
            example=False,
            tif="DAY",
            sec_type="STK",
            extra={"source": "ticket", "sec_type": "STK", "tif": "DAY"},
        )
    )
    draft = engine.store.transition(draft.id, DraftState.PENDING_CONFIRM, "test")
    draft_id = draft.id
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    pv = engine.order_ticket_preview({"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180})
    refused = engine.order_ticket_commit(
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 180, "preview_id": pv["preview_id"]},
        actor="patrol",
        confirmed=True,
    )
    assert refused["placed"] is False
    assert refused["draft_id"] == ""
    assert gateway.calls == []

    mute = engine.confirm_and_submit(draft_id, _voice(draft, clock, "就这样下"))
    assert mute["ok"] is False
    assert "可以" in mute["message"]
    assert _live(gateway) == []
    pushed = engine.confirm_and_submit(draft_id, _voice(draft, clock, "可以", actor="grok-bot"))
    assert pushed["ok"] is False
    assert "机器人" in pushed["message"]
    assert _live(gateway) == []

    said = engine.confirm_and_submit(draft_id, _voice(draft, clock, "可以，下这一张"))
    assert said["ok"] is True, said
    assert len(_live(gateway)) == 1
    placed = engine.store.get_draft(draft_id)
    cancels_before = [call for call in gateway.calls if isinstance(call, tuple)]
    blocked_cancel = engine.confirm_cancel(draft_id, _voice(placed, clock, "撤销"))
    assert blocked_cancel["ok"] is False
    assert [call for call in gateway.calls if isinstance(call, tuple)] == cancels_before
    blocked_amend = engine.confirm_amend(draft_id, _voice(placed, clock, "改成 181"), 181)
    assert blocked_amend["ok"] is False
    assert len(_live(gateway)) == 1


def test_ticket_files_do_not_call_place_order():
    src = (ROOT / "src" / "ibkr_engine" / "order_ticket.py").read_text(encoding="utf-8")
    js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "order-ticket.js").read_text(encoding="utf-8")
    opt_js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "order-ticket-opt.js").read_text(encoding="utf-8")
    modal_js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "order-modal.js").read_text(encoding="utf-8")
    hub_js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "order-hub.js").read_text(encoding="utf-8")
    css = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "order-ticket.css").read_text(encoding="utf-8")
    assert not (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "order_ticket.html").exists()
    html = (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert "place" + "Order(" not in src
    assert "transmit = " + "True" not in src
    for script in (js, opt_js, modal_js, hub_js):
        assert "place" + "Order" not in script
    assert "确认提交" in modal_js
    assert "/api/order-ticket/commit" in modal_js
    assert "confirmed: true" in modal_js
    assert "/api/order-ticket/whatif" in modal_js
    assert "/api/order-ticket/preview" in js
    assert "/api/order-ticket/presets" in js
    assert "#307EF2" in css
    assert "#EA484C" in css
    assert "order-ticket.js" in html
    assert "desk-ticket-slot" in html
    assert "disabled" in js
    assert 'class="oadd" disabled' not in js
    assert 'data-o="addcond"' in (js + opt_js)
    assert "/api/voice-order/parse" in js
    assert "/api/options/chain" in js
    for label in ("价格", "涨跌幅", "成交量", "时间", "保证金"):
        assert label in js
    assert "cursor: pointer" in css
    assert ".oadd:disabled" in css
    for fname in ("order-modal.js", "order-hub.js", "order-ticket.js"):
        subprocess.run(["node", "--check", str(ROOT / "src" / "ibkr_engine" / "web" / "static" / fname)], check=True)


_DOM = r"""
const posts = [];
function parseAttrs(raw) {
  const attrs = new Map();
  const re = /([^\s=\/]+)(?:\s*=\s*"([^"]*)")?/g;
  let m;
  while ((m = re.exec(raw || ""))) attrs.set(m[1], m[2] == null ? "" : m[2]);
  return attrs;
}
function makeEl(tag, attrs) {
  const el = {
    kind: "el",
    tag: String(tag || "DIV").toUpperCase(),
    attrs: attrs || new Map(),
    children: [],
    parent: null,
    listeners: {},
    _value: null,
    _data: {},
    _className: "",
  };
  for (const [k, v] of el.attrs) {
    if (k === "class") el._className = v;
    if (k === "id") el.id = v;
    if (k.startsWith("data-")) {
      const name = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      el._data[name] = v;
    }
  }
  if (!el.id) el.id = "";
  Object.defineProperty(el, "dataset", { get() { return el._data; } });
  Object.defineProperty(el, "className", {
    get() { return el._className; },
    set(v) { el._className = String(v); el.attrs.set("class", el._className); },
  });
  el.classList = {
    add(c) {
      const parts = el._className.split(/\s+/).filter(Boolean);
      if (parts.indexOf(c) < 0) parts.push(c);
      el.className = parts.join(" ");
    },
    toggle(c, force) {
      const has = this.contains(c);
      if (force === undefined ? !has : !!force) this.add(c);
      else this.remove(c);
    },
    remove(c) {
      el.className = el._className.split(/\s+/).filter((x) => x && x !== c).join(" ");
    },
    contains(c) { return el._className.split(/\s+/).indexOf(c) >= 0; },
  };
  Object.defineProperty(el, "disabled", {
    get() { return el.attrs.has("disabled"); },
    set(v) { if (v) el.attrs.set("disabled", ""); else el.attrs.delete("disabled"); },
  });
  el.getAttribute = (k) => (el.attrs.has(k) ? el.attrs.get(k) : null);
  el.setAttribute = (k, v) => {
    el.attrs.set(k, String(v));
    if (k === "id") el.id = String(v);
    if (k === "class") el._className = String(v);
  };
  el.removeAttribute = (k) => { el.attrs.delete(k); };
  el.contains = (child) => {
    let n = child;
    while (n) { if (n === el) return true; n = n.parent; }
    return false;
  };
  Object.defineProperty(el, "checked", {
    get() { return el.attrs.has("checked"); },
    set(v) { if (v) el.attrs.set("checked", ""); else el.attrs.delete("checked"); },
  });
  Object.defineProperty(el, "value", {
    get() {
      if (el._value != null) return el._value;
      if (el.tag === "SELECT") {
        const opts = el.querySelectorAll("option");
        const picked = opts.filter((o) => o.attrs.has("selected"))[0] || opts[0];
        return picked ? (picked.attrs.get("value") || "") : "";
      }
      return el.attrs.get("value") || "";
    },
    set(v) {
      el._value = String(v);
      el.attrs.set("value", el._value);
      if (el.tag === "SELECT") {
        el.querySelectorAll("option").forEach((o) => {
          if ((o.attrs.get("value") || "") === el._value) o.attrs.set("selected", "");
          else o.attrs.delete("selected");
        });
      }
    },
  });
  Object.defineProperty(el, "type", { get() { return el.attrs.get("type") || ""; } });
  Object.defineProperty(el, "tagName", { get() { return el.tag; } });
  Object.defineProperty(el, "textContent", {
    get() { return el.children.map((c) => (c.kind === "text" || c.type === "text" ? c.text : c.textContent)).join(""); },
    set(v) { el.children = [{ kind: "text", text: String(v), parent: el }]; },
  });
  Object.defineProperty(el, "innerHTML", {
    get() { return ""; },
    set(v) { el.children = []; parseInto(el, String(v)); },
  });
  el.matches = (sel) => matches(el, sel);
  el.closest = (sel) => {
    let n = el;
    while (n) {
      if (n.matches && n.matches(sel)) return n;
      n = n.parent;
    }
    return null;
  };
  el.querySelectorAll = (sel) => collect(el, sel);
  el.querySelector = (sel) => collect(el, sel)[0] || null;
  el.addEventListener = (type, fn) => {
    (el.listeners[type] || (el.listeners[type] = [])).push(fn);
  };
  el.dispatchEvent = (ev) => {
    ev.target = el;
    let n = el;
    while (n) {
      (n.listeners[ev.type] || []).forEach((fn) => fn(ev));
      if (n._onclick && ev.type === "click") n._onclick(ev);
      if (ev.bubbles === false) break;
      n = n.parent;
    }
  };
  el.click = () => el.dispatchEvent({ type: "click", bubbles: true, preventDefault() {} });
  el.focus = () => { if (typeof document !== "undefined") document.activeElement = el; };
  el.appendChild = (child) => {
    child.parent = el;
    el.children.push(child);
    return child;
  };
  Object.defineProperty(el, "onclick", {
    set(fn) { el._onclick = fn; },
    get() { return el._onclick; },
  });
  el.options = [];
  Object.defineProperty(el, "options", {
    get() { return el.tag === "SELECT" ? el.querySelectorAll("option") : []; },
  });
  return el;
}
function matches(el, sel) {
  if (!el || el.kind !== "el") return false;
  sel = String(sel).trim();
  if (sel[0] === "#") return el.id === sel.slice(1);
  if (sel[0] === ".") return el._className.split(/\s+/).indexOf(sel.slice(1)) >= 0;
  const tagAttr = sel.match(/^([a-zA-Z0-9*]+)?\[([^\=\]]+)(?:\=(?:"([^"]*)"|'([^']*)'))?\]$/);
  if (tagAttr) {
    if (tagAttr[1] && tagAttr[1] !== "*" && el.tag !== tagAttr[1].toUpperCase()) return false;
    if (!el.attrs.has(tagAttr[2])) return false;
    if (tagAttr[3] == null && tagAttr[4] == null) return true;
    return el.attrs.get(tagAttr[2]) === (tagAttr[3] != null ? tagAttr[3] : tagAttr[4]);
  }
  return el.tag === sel.toUpperCase();
}
function collect(root, sel) {
  const out = [];
  function walk(node) {
    (node.children || []).forEach((child) => {
      if (child.kind === "text" || child.type === "text") return;
      if (matches(child, sel)) out.push(child);
      walk(child);
    });
  }
  walk(root);
  return out;
}
function parseInto(parent, html) {
  const re = /<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)([^>]*?)(\/?)>|([^<]+)/g;
  const stack = [parent];
  const voidTags = { INPUT: 1, IMG: 1, BR: 1, META: 1, LINK: 1, PATH: 1 };
  let m;
  while ((m = re.exec(html))) {
    if (m[1]) {
      const tag = m[1].toUpperCase();
      for (let i = stack.length - 1; i > 0; i -= 1) {
        if (stack[i].tag === tag) { stack.length = i; break; }
      }
    } else if (m[2]) {
      const node = makeEl(m[2], parseAttrs(m[3] || ""));
      stack[stack.length - 1].appendChild(node);
      if (!m[4] && !voidTags[node.tag]) stack.push(node);
    } else if (m[5]) {
      stack[stack.length - 1].children.push({ kind: "text", text: m[5], parent: stack[stack.length - 1] });
    }
  }
}
const document = makeEl("DOCUMENT", new Map());
document.head = makeEl("HEAD", new Map());
document.appendChild(document.head);
const csrfMeta = makeEl("META", new Map([["name", "ibkr-csrf"], ["content", "test-csrf"]]));
document.head.appendChild(csrfMeta);
document.body = makeEl("BODY", new Map());
document.appendChild(document.body);
document.readyState = "complete";
document.activeElement = null;
document.createElement = (tag) => makeEl(tag, new Map());
function walkAll(node, out) {
  (node.children || []).forEach((child) => {
    if (!child || child.kind === "text") return;
    out.push(child);
    walkAll(child, out);
  });
}
document.getElementById = (id) => {
  const all = [];
  walkAll(document, all);
  return all.filter((n) => n.id === id)[0] || null;
};
document.addEventListener = (type, fn) => {
  (document.listeners[type] || (document.listeners[type] = [])).push(fn);
};
const root = document.createElement("div");
root.dataset.symbol = "AAPL";
root.attrs.set("data-order-ticket", "");
root._data.orderTicket = "";
document.body.appendChild(root);
global.document = document;
global.window = global;
global.posts = posts;
global.fetch = (url, opts) => {
  const u = String(url);
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  posts.push({ url: u, body });
  const data = u.indexOf("context") >= 0
    ? { name: "Apple", last: 190, bid: 189.9, ask: 190.1, position: null,
        types: [{ code: "LMT", label: "限价", enabled: true }, { code: "STP LMT", label: "止损限价", enabled: true }],
        tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }] }
    : (u.indexOf("/presets") >= 0
      ? { ok: true, presets: { STK: { order_type: "LMT", default_qty: 100, tif: "GTC", outside_rth: true, use_price_mgmt_algo: true }, OPT: { order_type: "LMT", default_qty: 1, tif: "GTC", outside_rth: false, price_mode: "mid", use_price_mgmt_algo: true } } }
      : { ok: true, placed: false, preview_id: "prv_test_1", margin_states: {}, sheet: { side: "BUY", rows: [["标的", "AAPL"]] }, toast: "已确认", message: "" });
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) });
};
"""


def _ticket_bundle() -> str:
    sdir = ROOT / "src" / "ibkr_engine" / "web" / "static"
    return "\n".join(
        (sdir / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-modal-views.js", "order-modal.js", "order-hub.js", "order-ticket-opt.js", "order-ticket-form.js", "order-ticket.js")
    )


def test_add_condition_stays_on_the_draft_form(tmp_path):
    """点「＋ 添加」能在票据加条件并随预览/确认透传，不绕过预览提交。"""
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node 来点条件添加按钮")
    js = _ticket_bundle()
    script = tmp_path / "add-cond.js"
    script.write_text(
        _DOM
        + js
        + r"""
async function tick() { await new Promise((r) => setTimeout(r, 0)); }
(async () => {
  await tick();
  const q = (sel) => document.querySelector(sel);
  const qa = (sel) => document.querySelectorAll(sel);
  q(".tbuy").click();
  q("[data-o='adv']").click();
  const add = q(".oadd");
  const before = { disabled: !!add.disabled, text: add.textContent };
  add.click();
  q("[data-o='cinc']").click();
  const price = q("[data-f='cv']").value;
  let kind = q("[data-f='ck']");
  const labels = kind.options.map((opt) => opt.textContent);
  kind.value = "pct";
  kind.dispatchEvent({ type: "change", bubbles: true, preventDefault() {} });
  const pct = q("[data-f='cv']").value;
  const hasPct = !!q(".otunit");
  kind = q("[data-f='ck']");
  kind.value = "vol";
  kind.dispatchEvent({ type: "change", bubbles: true, preventDefault() {} });
  q("[data-o='cinc']").click();
  const vol = q("[data-f='cv']").value;
  q(".oadd").click();
  const two = qa(".otcondrow").length;
  q("[data-o='rmcond']").click();
  const one = qa(".otcondrow").length;
  kind = q("[data-f='ck']");
  kind.value = "time";
  kind.dispatchEvent({ type: "change", bubbles: true, preventDefault() {} });
  const time = q(".otime").value;
  const noOp = !q("[data-f='cop']");
  q("[data-o='submit']").click();
  await tick();
  q("[data-m='ok']").click();
  await tick();
  process.stdout.write(JSON.stringify({
    before, labels, price, pct, hasPct, vol, two, one, time, noOp, posts
  }));
})().catch((err) => { console.error(err); process.exit(1); });
""",
        encoding="utf-8",
    )
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr
    body = json.loads(proc.stdout)
    assert body["before"]["disabled"] is False
    assert "添加" in body["before"]["text"]
    assert body["labels"] == ["价格", "涨跌幅", "成交量", "时间", "保证金"]
    assert body["price"] == "190.01"
    assert body["pct"] == "1.00"
    assert body["hasPct"] is True
    assert body["vol"] == "1100"
    assert body["two"] == 2
    assert body["one"] == 1
    assert body["noOp"] is True
    assert "T" in body["time"] and len(body["time"]) >= 16
    posts = body["posts"]
    preview = [row for row in posts if row["url"].endswith("/preview")]
    commit = [row for row in posts if row["url"].endswith("/commit")]
    assert len(preview) == 1
    assert len(commit) == 1
    assert len(preview[0]["body"]["conditions"]) == 1
    assert preview[0]["body"]["conditions"][0]["k"] == "time"
    assert len(commit[0]["body"]["conditions"]) == 1
    assert commit[0]["body"]["confirmed"] is True
    assert preview[0]["body"]["symbol"] == "AAPL"
    assert "place" + "Order" not in js


def test_option_context_and_draft_commit_supersedes_pending(engine, fake):
    from dataclasses import replace
    from ibkr_engine.constants import DraftState
    from ibkr_engine.models import Position

    fake.set_positions(
        [
            Position(
                "AAPL",
                9001,
                qty=2,
                avg_cost=380.0,
                market_price=4.20,
                market_value=840.0,
                unrealized_pnl=80.0,
                sec_type="OPT",
                expiry="20261218",
                strike=190.0,
                right="C",
                multiplier=100,
            ),
        ]
    )
    gateway = MockGateway()
    engine.order_client = gateway
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    ctx = client.get(
        "/api/order-ticket/context",
        params={"symbol": "AAPL", "sec_type": "OPT", "expiry": "20261218", "strike": 190, "right": "C"},
    ).json()
    assert ctx["ok"] is True
    assert ctx["position"]["sec_type"] == "OPT"
    assert ctx["position"]["qty"] == 2
    assert ctx["position"]["avg"] == 3.8

    # 从草稿回填并经专业下单面板提交后，旧待确认草稿应自动消解
    from ibkr_engine.models import OrderIntent

    old_draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="ai-draft-test-1",
            strategy_id="ai",
            rule_id="ai",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=10.0,
            order_type="LMT",
            limit_price=185.0,
            reason="AI 建议",
            target_qty=10.0,
            current_qty=0.0,
            notional_usd=1850.0,
            example=False,
            tif="DAY",
            sec_type="STK",
            extra={"source": "ai", "sec_type": "STK", "tif": "DAY"},
        )
    )
    old_draft = engine.store.transition(old_draft.id, DraftState.PENDING_CONFIRM, "ai")
    assert old_draft.state == DraftState.PENDING_CONFIRM
    assert client.get("/api/order-form", params={"draft_id": old_draft.id}).status_code == 404
    form_data = engine.order_form_public(old_draft.id)
    assert form_data and form_data["ok"] is True
    assert form_data["sec_type"] == "STK"
    res = _preview_commit(
        client,
        {
            "confirmed": True,
            "draft_id": old_draft.id,
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 185,
            "tif": "DAY",
        },
    ).json()
    assert res["ok"] is True and res["placed"] is True
    assert engine.store.get_draft(old_draft.id).state == DraftState.VETOED


def test_oca_clears_conditions_and_voice_cross_symbol_syncs(tmp_path):
    """切换 OCA 自动清空残留条件；语音跨标的同步刷新新标的 context 与期权链。"""
    node = shutil.which("node")
    assert node
    js = _ticket_bundle()
    script = tmp_path / "oca-and-voice.js"
    script.write_text(
        _DOM
        + r"""
global.fetch = (url, opts) => {
  const u = String(url);
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  posts.push({ url: u, body });
  if (u.indexOf("/api/order-ticket/context") >= 0) {
    const isNvda = u.indexOf("symbol=NVDA") >= 0;
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        name: isNvda ? "英伟达" : "苹果",
        last: isNvda ? 140.5 : 190.25,
        bid: isNvda ? 140.45 : 190.2,
        ask: isNvda ? 140.55 : 190.3,
        chg: isNvda ? 2.5 : 1.75,
        pct: isNvda ? 1.81 : 0.93,
        position: isNvda ? { qty: 50, avg: 125, pnl: 775 } : { qty: 100, avg: 175, pnl: 1525 },
        opt_quote: isNvda && u.indexOf("sec_type=OPT") >= 0 ? { bid: 5.4, ask: 5.6, last: 5.5, delta: 0.5 } : undefined,
        types: [
          { code: "LMT", label: "限价", enabled: true },
          { code: "OCA", label: "持仓止盈止损", enabled: true }
        ],
        tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }]
      })
    });
  }
  if (u.indexOf("/api/options/chain") >= 0) {
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        ok: true,
        selected_expiry: "20261218",
        expirations: [{ value: "20261218", label: "2026-12-18" }],
        underlying_last: 140.5,
        rows: [{ strike: 140, call: { bid: 5.4, ask: 5.6, last: 5.5, delta: 0.5 }, put: { bid: 7.9, ask: 8.2, last: 8.05, delta: -0.5 } }]
      })
    });
  }
  if (u.indexOf("/api/voice-order/parse") >= 0) {
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        ok: true,
        payload: {
          symbol: "NVDA", sec_type: "OPT", side: "BUY", intent: "open",
          qty: 2, order_type: "LMT", limit_price: 5.5, expiry: "20261218", strike: 140, right: "C"
        },
        sheet: { side: "BUY", rows: [["标的", "NVDA 2026-12-18 140 Call"]] }
      })
    });
  }
  if (u.indexOf("/api/order-ticket/presets") >= 0) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ ok: true, presets: { STK: { order_type: "LMT", default_qty: 100, tif: "GTC", outside_rth: true, use_price_mgmt_algo: true }, OPT: { order_type: "LMT", default_qty: 1, tif: "GTC", outside_rth: false, price_mode: "mid", use_price_mgmt_algo: true } } })
    });
  }
  return Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve({ ok: true, placed: true, preview_id: "prv_oca_1", margin_states: {}, sheet: { side: "SELL", intent: "oca_tp_sl", rows: [["标的", "AAPL"]] }, toast: "已提交" })
  });
};
"""
        + js
        + r"""
async function tick() { await new Promise((r) => setTimeout(r, 0)); }
(async () => {
  await tick();
  const q = (sel) => document.querySelector(sel);
  q(".tbuy").click();
  q("[data-o='adv']").click();
  q(".oadd").click();
  const typeSel = q("[data-f='type']");
  typeSel.value = "OCA";
  typeSel.dispatchEvent({ type: "change", bubbles: true, preventDefault() {} });
  q("[data-o='submit']").click();
  await tick();
  const ocaPreview = posts.filter((p) => p.url.indexOf("/preview") >= 0)[0];
  if (!ocaPreview || ocaPreview.body.conditions.length !== 0) {
    throw new Error("OCA did not clear conditions: " + JSON.stringify(ocaPreview));
  }
  q("[data-m='no']").click();
  q("[data-o='vtoggle']").click();
  const vin = q("[data-f='voiceText']");
  vin.value = "英伟达 12月18日 140 看涨期权 买 2 张 限价 5.5";
  vin.dispatchEvent({ type: "input", bubbles: true, preventDefault() {} });
  q("[data-o='vparse']").click();
  await tick();
  await tick();
  const ctxCalls = posts.filter((p) => p.url.indexOf("/api/order-ticket/context?symbol=NVDA") >= 0);
  if (!ctxCalls.length) throw new Error("voice cross-symbol did not fetch NVDA context");
  if (!ctxCalls.some((p) => p.url.indexOf("sec_type=OPT") >= 0 && p.url.indexOf("strike=140") >= 0)) {
    throw new Error("voice cross-symbol did not pass OPT contract params to context: " + JSON.stringify(ctxCalls));
  }
  const st = window.IbkrOrderTicket.get(root).getState();
  if (st.symbol !== "NVDA" || st.secType !== "OPT" || st.optBid !== 5.4) {
    throw new Error("voice cross-symbol state not synced: " + JSON.stringify(st));
  }
  console.log("ok");
})().catch((err) => { console.error(err); process.exit(1); });
""",
        encoding="utf-8",
    )
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_order_presets_api_get_put_reset_and_safety_validation(engine):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    g0 = client.get("/api/order-ticket/presets")
    assert g0.status_code == 200
    body0 = g0.json()
    assert body0["ok"] is True
    assert body0["presets"]["STK"]["order_type"] == "LMT"
    assert body0["presets"]["STK"]["tif"] == "GTC"
    assert body0["presets"]["STK"]["outside_rth"] is True
    assert body0["presets"]["STK"]["use_price_mgmt_algo"] is True
    assert body0["presets"]["OPT"]["tif"] == "GTC"
    assert body0["presets"]["OPT"]["outside_rth"] is False
    assert body0["presets"]["OPT"]["use_price_mgmt_algo"] is True

    # 安全拒绝 MKT/MOC 及 OPT outside_rth=True / OPT STP 预设
    bad_mkt = client.put("/api/order-ticket/presets", json={"STK": {"order_type": "MKT"}})
    assert bad_mkt.status_code == 400
    bad_opt_rth = client.put("/api/order-ticket/presets", json={"OPT": {"outside_rth": True}})
    assert bad_opt_rth.status_code == 400
    bad_opt = client.put("/api/order-ticket/presets", json={"OPT": {"order_type": "STP"}})
    assert bad_opt.status_code == 400

    # 合法更新 + 重置
    ok_put = client.put(
        "/api/order-ticket/presets",
        json={"STK": {"order_type": "LMT", "default_qty": 25, "tif": "DAY", "outside_rth": False, "use_price_mgmt_algo": False}},
    )
    assert ok_put.status_code == 200
    assert ok_put.json()["presets"]["STK"]["default_qty"] == 25
    assert ok_put.json()["presets"]["STK"]["tif"] == "DAY"
    assert ok_put.json()["presets"]["STK"]["outside_rth"] is False
    assert ok_put.json()["presets"]["STK"]["use_price_mgmt_algo"] is False

    rst = client.post("/api/order-ticket/presets/reset", json={})
    assert rst.status_code == 200
    assert rst.json()["presets"]["STK"]["tif"] == "GTC"
    assert rst.json()["presets"]["STK"]["outside_rth"] is True
    assert rst.json()["presets"]["STK"]["use_price_mgmt_algo"] is True
