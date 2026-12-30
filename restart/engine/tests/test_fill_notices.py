"""成交消息：新成交进列表，旧的兜底成交不弹，更正不重复。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.decision.engine import decide
from ibkr_engine.fill_notices import correction_seq, exec_family, split_exec_id
from ibkr_engine.ib.ibapi_session import IbapiBroker, execution_is_backfill
from ibkr_engine.models import ObservedExecution, Signal
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
IBAPI = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "ib" / "ibapi_session.py"
SENTINEL = 1.7976931348623157e308


def _ex(exec_id: str, when, **kwargs) -> ObservedExecution:
    fields = dict(
        ib_order_id=kwargs.pop("ib_order_id", 0),
        symbol=kwargs.pop("symbol", "AAPL"),
        side=kwargs.pop("side", "BOT"),
        qty=kwargs.pop("qty", 10),
        price=kwargs.pop("price", 190.5),
        time=when,
        client_id=kwargs.pop("client_id", 0),
        client_known=kwargs.pop("client_known", True),
        currency=kwargs.pop("currency", "USD"),
        commission=kwargs.pop("commission", None),
        realized_pnl=kwargs.pop("realized_pnl", None),
    )
    fields.update(kwargs)
    return ObservedExecution(exec_id, **fields)


def test_exec_family_keeps_partials_and_groups_corrections():
    first = "0000e0d5.57f8c8c1.01.01"
    corrected = "0000e0d5.57f8c8c1.01.02"
    partial = "0000e0d5.57f8c8c1.02.01"
    assert split_exec_id(first) == ("0000e0d5.57f8c8c1.01", 1)
    assert exec_family(first) == exec_family(corrected)
    assert exec_family(first) != exec_family(partial)
    assert correction_seq(corrected) == 2
    assert exec_family("live-1") == "live-1"
    assert correction_seq("live-1") == 0
    assert execution_is_backfill(-1) is False
    assert execution_is_backfill(7) is True
    assert execution_is_backfill("nope") is False
    assert "execution_is_backfill(reqId)" in IBAPI.read_text(encoding="utf-8")


def test_commission_sentinel_lands_on_one_notice(cfg, clock):
    class Contract:
        symbol = "AAPL"
        conId = 1
        multiplier = "1"
        currency = "USD"
        secType = "STK"

    class Execution:
        execId = "0000e1a7.67890abc.01.01"
        orderId = 7
        side = "BOT"
        shares = 5
        price = 188.25
        time = "20261003 12:00:00 US/Eastern"
        permId = 9
        clientId = 71
        exchange = "NASDAQ"
        acctNumber = "DU00000000"
        orderRef = ""

    class Report:
        execId = "0000e1a7.67890abc.01.01"
        commission = SENTINEL
        commissionAndFees = 0.65
        currency = "USD"
        realizedPNL = SENTINEL

    broker = IbapiBroker(cfg, session=object())
    broker._on_commission(Report())
    broker._on_exec(Contract(), Execution(), from_request=False)
    assert broker.execution_from_request(Execution.execId) is False
    rec = broker.executions()[0]
    assert rec.commission == pytest.approx(0.65)
    assert rec.realized_pnl is None
    assert "00000000" not in (rec.account or "")

    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    store.observe_execution(rec, now=clock.now_utc(), from_request=False)
    store.observe_execution(rec, now=clock.now_utc(), from_request=True)
    notices = store.list_fill_notices()
    assert len(notices) == 1
    assert notices[0]["commission"] == pytest.approx(0.65)
    assert notices[0]["realized_pnl"] is None
    assert notices[0]["currency"] == "USD"
    assert notices[0]["read_at"] is None
    saved = store.conn.execute(
        "SELECT commission, realized_pnl FROM observed_executions WHERE exec_id = ?",
        (Execution.execId,),
    ).fetchone()
    assert saved["commission"] == pytest.approx(0.65)
    assert saved["realized_pnl"] is None

    broker._on_exec(Contract(), Execution(), from_request=True)
    assert broker.execution_from_request(Execution.execId) is False


def test_same_exec_id_is_one_notice_and_commission_fills_in(store, clock):
    when = clock.now_utc()
    ex = _ex("live-1", when, client_id=71)
    store.observe_execution(ex, now=when, from_request=False)
    store.observe_execution(replace(ex, commission=0.4, realized_pnl=2.5), now=when, from_request=False)
    notices = store.list_fill_notices()
    assert len(notices) == 1
    assert notices[0]["commission"] == pytest.approx(0.4)
    assert notices[0]["realized_pnl"] == pytest.approx(2.5)
    assert store.conn.execute("SELECT COUNT(*) AS n FROM observed_executions").fetchone()["n"] == 1


def test_old_backfill_is_stored_without_a_notice(store, clock):
    when = clock.now_utc()
    old = when - timedelta(hours=5)
    store.observe_execution(_ex("aged-1", old), now=when, from_request=True)
    assert store.list_fill_notices() == []
    assert store.conn.execute("SELECT COUNT(*) AS n FROM observed_executions").fetchone()["n"] == 1
    store.observe_execution(_ex("no-time", None), now=when, from_request=True)
    assert store.list_fill_notices() == []


def test_recent_request_fallback_still_announces(store, clock):
    when = clock.now_utc()
    recent = when - timedelta(seconds=30)
    store.observe_execution(_ex("recent-1", recent, side="SLD", client_id=0), now=when, from_request=True)
    notices = store.list_fill_notices()
    assert len(notices) == 1
    assert notices[0]["side"] == "SLD"


def test_restart_and_repeat_do_not_open_another_notice(engine, store, cfg, clock):
    when = clock.now_utc()
    ex = _ex("restart-1", when, client_id=71)
    store.observe_execution(ex, now=when, from_request=False)
    assert engine.fill_notice_payload()["unread"] == 1
    reopened = EngineStore.open(cfg.sqlite_path, clock=clock)
    reopened.observe_execution(ex, now=when, from_request=True)
    assert len(reopened.list_fill_notices()) == 1
    assert engine.fill_notice_payload()["unread"] == 1
    rows = reopened.conn.execute("SELECT COUNT(*) AS n FROM fill_notices").fetchone()["n"]
    assert rows == 1


def test_correction_updates_one_row_and_partial_is_another(store, clock):
    when = clock.now_utc()
    first = "0000e0d5.57f8c8c1.01.01"
    corrected = "0000e0d5.57f8c8c1.01.02"
    partial = "0000e0d5.57f8c8c1.02.01"
    store.observe_execution(_ex(first, when, price=10, qty=2, client_id=71), now=when, from_request=False)
    store.observe_execution(
        _ex(corrected, when, price=11, qty=2, client_id=71, commission=0.2),
        now=when,
        from_request=False,
    )
    store.observe_execution(_ex(partial, when, price=12, qty=1, client_id=0), now=when, from_request=False)
    notices = store.list_fill_notices()
    assert len(notices) == 2
    by_key = {row["notice_key"]: row for row in notices}
    assert by_key[exec_family(first)]["exec_id"] == corrected
    assert by_key[exec_family(first)]["price"] == pytest.approx(11)
    assert by_key[exec_family(first)]["commission"] == pytest.approx(0.2)
    assert by_key[exec_family(partial)]["price"] == pytest.approx(12)
    fills = store.conn.execute("SELECT exec_id, price, qty FROM observed_executions").fetchall()
    assert {row["exec_id"] for row in fills} == {corrected, partial}
    assert store.conn.execute("SELECT price FROM observed_executions WHERE exec_id = ?", (corrected,)).fetchone()[
        "price"
    ] == pytest.approx(11)

    older = _ex(first, when, price=1, qty=9, commission=0.05)
    store.observe_execution(older, now=when, from_request=False)
    kept = store.conn.execute("SELECT exec_id, price, qty FROM observed_executions WHERE exec_id = ?", (corrected,)).fetchone()
    assert kept["price"] == pytest.approx(11)
    assert kept["qty"] == pytest.approx(2)
    assert len(store.list_fill_notices()) == 2


def test_correction_does_not_double_draft_fill(store, clock):
    when = clock.now_utc()
    intents = decide(
        [Signal("example_threshold", "EXAMPLE-AAPL-BAND", "AAPL", 265598, 10, 190, "示例", True)],
        [],
        clock,
    )
    draft, _ = store.create_draft(intents[0])
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "p")
    from ibkr_engine.models import ObservedOrder

    store.observe_order(
        ObservedOrder(42, "AAPL", "BUY", draft.qty, 0, draft.qty, draft.limit_price, "Submitted", draft.id, client_id=71)
    )
    first = store.observe_execution(
        _ex("0000e0d5.57f8c8c1.01.01", when, ib_order_id=42, qty=draft.qty, price=190, client_id=71)
    )
    assert first is not None
    assert first.state == DraftState.FILLED
    filled = first.filled_qty
    again = store.observe_execution(
        _ex("0000e0d5.57f8c8c1.01.02", when, ib_order_id=42, qty=draft.qty, price=191, client_id=71),
        now=when,
    )
    assert again is None
    latest = store.get_draft(draft.id)
    assert latest.filled_qty == pytest.approx(filled)
    assert store.conn.execute("SELECT COUNT(*) AS n FROM observed_executions").fetchone()["n"] == 1


def test_tick_pushes_one_notice_and_panel_api(engine, fake, clock):
    assert engine.cfg.trading_enabled is False
    when = clock.now_utc()
    fake.inject_execution(_ex("tick-1", when, symbol="MSFT", side="SLD", qty=4, price=400.5, client_id=71))
    engine.start()
    engine.tick()
    engine.tick()
    payload = engine.fill_notice_payload()
    assert payload["unread"] == 1
    assert len(payload["notices"]) == 1
    notice = payload["notices"][0]
    assert notice["symbol"] == "MSFT"
    assert notice["side_zh"] == "卖出"
    assert notice["qty_text"] == "4"
    assert notice["price_text"] == "400.5"
    assert notice["source_zh"] == "引擎单"
    assert notice["time_hkt"] == "2026-10-04 00:00:00"
    assert notice["commission"] is None

    fake.inject_execution(replace(fake.executions()[0], commission=1.25, realized_pnl=8, currency="USD"))
    engine.tick()
    payload = engine.fill_notice_payload()
    assert payload["unread"] == 1
    assert payload["notices"][0]["commission"] == pytest.approx(1.25)
    assert payload["notices"][0]["realized_pnl"] == pytest.approx(8)

    aged = when - timedelta(hours=4)
    fake.mark_execution_from_request("aged-tick")
    fake.inject_execution(_ex("aged-tick", aged, symbol="IBM"))
    engine.tick()
    assert engine.fill_notice_payload()["unread"] == 1
    assert engine.store.conn.execute(
        "SELECT 1 FROM observed_executions WHERE exec_id = 'aged-tick'"
    ).fetchone()

    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.get("/api/fill-notices").status_code == 200
    page = client.get("/").text
    top = page.split("<header", 1)[1].split("</header>", 1)[0]
    assert 'id="fill-notices"' in top
    assert "MSFT" in top and "卖出" in top and "引擎单" in top
    assert "400.5" in top and "2026-10-04 00:00:00" in top
    fills = page[page.index('id="page-fills"') : page.index('id="page-risk"')]
    orders = page[page.index('id="page-orders"') : page.index('id="page-fills"')]
    assert 'id="fill-notices"' not in fills
    assert 'id="fill-notices"' not in orders
    picks = client.get("/picks").text
    assert 'id="fill-notices"' in picks.split("</header>", 1)[0]
    reports = client.get("/reports").text
    assert 'id="fill-notices"' in reports.split("</header>", 1)[0]

    listed = client.get("/api/fill-notices")
    assert listed.status_code == 200
    assert listed.json()["unread"] == 1
    read = client.post("/api/fill-notices/read", json={})
    assert read.status_code == 200
    body = read.json()
    assert body["unread"] == 0
    assert len(body["notices"]) == 1
    assert body["notices"][0]["read"] is True
    cleared = client.post("/api/fill-notices/clear", json={"id": body["notices"][0]["id"]})
    assert cleared.json()["notices"] == []
    assert cleared.json()["unread"] == 0
    engine.tick()
    assert engine.fill_notice_payload()["notices"] == []
    assert engine.store.conn.execute("SELECT COUNT(*) AS n FROM fill_notices").fetchone()["n"] == 1


def test_header_widget_is_shared_and_has_no_sound():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    reports = (WEB / "templates" / "reports.html").read_text(encoding="utf-8")
    report = (WEB / "templates" / "report.html").read_text(encoding="utf-8")
    js = (WEB / "static" / "fill-notices.js").read_text(encoding="utf-8")
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    for text in (html, reports, report):
        assert '{% include "fill_notices.html" %}' in text
        assert 'src="/static/fill-notices.js' in text
    assert "新成交出现在右上角消息里" in html
    assert "Notification" not in js
    assert "Audio(" not in js
    assert "webkitNotifications" not in js
    assert "/api/fill-notices/read" in js and "/api/fill-notices/clear" in js
    assert "data-notice-close" in js
    assert "data-toast-body" in js
    assert "isSticky" in js and "visibleSlice" in js
    assert "TOAST_AUTO_MS = 5000" in js
    assert "请查看" not in js and "建议" not in js
    head = css.split("/* ---- 紧凑列表", 1)[0]
    block = head.split(".fill-notices {", 1)[1]
    assert "font-size: 14px" in block
    pop = css.split(".fill-notices-pop {", 1)[1].split("}", 1)[0]
    assert "position: fixed" in pop
    assert "flex-direction: column" in pop
    assert "position: absolute" not in pop
    panel = css.split(".fill-notices-panel {", 1)[1].split("}", 1)[0]
    assert "position: absolute" in panel
    assert ".page-fills .list-table { font-size: 14px;" in css
    top = head.split(".top {", 1)[1].split("}", 1)[0]
    assert "overflow: visible" in top
    assert "overflow: hidden" not in top
    notices = (WEB / "templates" / "fill_notices.html").read_text(encoding="utf-8")
    assert "<span>消息</span>" not in notices
    assert 'aria-label="消息"' in notices
    assert "position: absolute" in block and "right: -5px" in block


def test_toast_stack_follows_the_plan():
    node = shutil.which("node")
    assert node, "需要 node 来跑消息提示"
    script = r"""
const pending = [];
global.setTimeout = (fn, ms) => {
  const id = pending.length + 1;
  pending.push({ id, fn, ms });
  return id;
};
global.clearTimeout = (id) => {
  const at = pending.findIndex((t) => t.id === id);
  if (at >= 0) pending.splice(at, 1);
};
function due(ms) {
  const run = pending.filter((t) => t.ms === ms);
  run.forEach((t) => {
    const at = pending.findIndex((x) => x.id === t.id);
    if (at >= 0) pending.splice(at, 1);
  });
  run.forEach((t) => t.fn());
}
const calls = [];
global.fetch = (url, opts) => {
  calls.push(url + " " + ((opts && opts.body) || ""));
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ notices: [], unread: 0 }) });
};
global.innerHeight = 2000;
const heights = {};
const listeners = {};
function idsOf(html) {
  return [...String(html || "").matchAll(/data-bubble-id="([^"]*)"/g)].map((m) => m[1]);
}
function stickyOf(html, id) {
  const m = String(html || "").match(new RegExp('data-bubble-id="' + id + '" data-sticky="([01])"'));
  return m ? m[1] : "";
}
function bubblesFrom(html) {
  const ids = idsOf(html);
  let y = 12;
  return ids.map((id) => {
    const h = heights[id] || 72;
    const rect = { top: y, bottom: y + h, height: h };
    y += h + 8;
    return {
      getAttribute(k) { return k === "data-bubble-id" ? id : null; },
      getBoundingClientRect() { return rect; },
    };
  });
}
function el(id) {
  const node = {
    id,
    hidden: false,
    textContent: "",
    _html: "",
    parentNode: null,
    children: [],
    attrs: {},
    classList: { flags: {}, toggle(name, on) { this.flags[name] = !!on; } },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    addEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    appendChild(child) {
      if (child.parentNode) {
        child.parentNode.children = child.parentNode.children.filter((c) => c !== child);
      }
      child.parentNode = node;
      node.children.push(child);
      return child;
    },
  };
  Object.defineProperty(node, "innerHTML", {
    get() { return node._html; },
    set(v) { node._html = String(v); node._nodes = bubblesFrom(node._html); },
  });
  return node;
}
const root = el("fill-notices");
const list = el("fill-notices-list");
const badge = el("fill-notices-badge");
const pop = el("fill-notices-pop");
pop.hidden = true;
pop.querySelectorAll = (sel) => (sel === ".fill-notices-bubble" ? pop._nodes || [] : []);
const panel = el("fill-notices-panel");
panel.hidden = true;
const bell = el("fill-notices-bell");
root.appendChild(pop);
const body = el("body");
const els = {
  "fill-notices": root,
  "fill-notices-list": list,
  "fill-notices-badge": badge,
  "fill-notices-pop": pop,
  "fill-notices-panel": panel,
  "fill-notices-bell": bell,
};
global.document = {
  readyState: "complete",
  body,
  getElementById(id) { return els[id] || null; },
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
};
global.PanelRender = { apply() {} };
function fail(msg) { throw new Error(msg); }
function click(target) {
  if (!listeners.click || !listeners.click.length) fail("no click");
  listeners.click[0]({ target, preventDefault() {}, stopPropagation() {} });
}
require(process.argv[1]);
const api = global.FillNotices;
if (!api) fail("missing FillNotices");
if (api.TOAST_MAX !== 3 || api.TOAST_AUTO_MS !== 5000) fail("limits");
if (api.isSticky({ kind: "fill" })) fail("fill should auto");
if (api.isSticky({ kind: "error" })) fail("error should auto");
if (api.isSticky({ kind: "severe" })) fail("severe should auto");
if (api.isSticky({ kind: "alarm", severe: true })) fail("alarm should auto");
if (api.isSticky({ kind: "hint", pinned: true })) fail("pinned should auto");
if (api.isSticky({ kind: "hint" })) fail("hint should auto");
if (api.isSticky({ kind: "info" })) fail("info should auto");
if (api.isSticky({ kind: "reminder" })) fail("reminder should auto");
if (api.visibleSlice(["a", "b", "c", "d"], null).join() !== "a,b,c") fail("max 3");
const cut = api.visibleSlice(["a", "b", "c"], { edge: 192, top: 12, gap: 8, heights: { a: 80, b: 80, c: 80 } });
if (cut.join() !== "a,b") fail("viewport " + cut.join());
if (pop.parentNode !== body) fail("pop not on body");

function msg(id, extra) {
  return Object.assign({
    id, kind: "fill", symbol: id, side_zh: "买入", qty_text: "1", price_text: "10",
    time_hkt: "2026-10-05 09:00:00", source_zh: "手动单", commission: 1.352, commission_text: "1.352", currency: "USD", read: false,
  }, extra || {});
}
api.onSnapshot({ messages: [msg("hist")], message_unread: 1 });
if (idsOf(pop.innerHTML).length) fail("seeded history toasted");
api.onSnapshot({ messages: [msg("new"), msg("old"), msg("hist")], message_unread: 3 });
if (idsOf(pop.innerHTML).join() !== "old,new") fail("newer not below " + idsOf(pop.innerHTML).join());
if (stickyOf(pop.innerHTML, "new") !== "0") fail("fill should be auto-dismiss");
if (pop.innerHTML.indexOf("佣金 $1.352") < 0 || pop.innerHTML.indexOf("1.352 USD") >= 0) fail("usd fee clean " + pop.innerHTML);
if (pending.length !== 2 || pending.some((t) => t.ms !== 5000)) fail("fill timers " + pending.length);
if (badge.textContent !== "3" || badge.hidden) fail("badge");

// 悬停 old 气泡：暂停 old 计时器，即使再次 onSnapshot 重绘也不恢复；new 到 5s 自动收起，old 保留
if (!listeners.mouseover || !listeners.mouseout) fail("missing hover listeners");
listeners.mouseover[0]({
  target: { closest(sel) { return sel === "[data-bubble-id]" ? { getAttribute() { return "old"; } } : null; } },
});
api.onSnapshot({ messages: [msg("new"), msg("old"), msg("hist")], message_unread: 3 });
if (pending.length !== 1) fail("hover did not pause old " + pending.length);
due(5000);
if (idsOf(pop.innerHTML).join() !== "old") fail("new should auto close while hovered old stays: " + idsOf(pop.innerHTML).join());
if (calls.length) fail("auto close marked read " + calls.join("|"));
if (badge.textContent !== "3") fail("badge changed on auto close");

// 移出悬停后 old 恢复计时并自动收起，未读角标仍保留
listeners.mouseout[0]({ relatedTarget: null });
if (pending.length !== 1) fail("mouseout did not resume timer " + pending.length);
due(pending[0].ms);
if (idsOf(pop.innerHTML).length !== 0) fail("old remained after mouseout");
if (badge.textContent !== "3") fail("badge changed after old auto close");
if (calls.length) fail("auto close should not mark read");

// 超过 3 条时仅可见气泡启动计时，手动关闭后队列下一条晋升并启动计时
api.onSnapshot({
  messages: [
    msg("info", { kind: "info", text: "提示" }),
    msg("err", { kind: "error", text: "拒单" }),
    msg("sev", { kind: "alarm", severe: true, pinned: true, text: "断线" }),
    msg("m1"),
  ],
  message_unread: 5,
});
if (idsOf(pop.innerHTML).join() !== "m1,sev,err") fail("queue hid " + idsOf(pop.innerHTML).join());
if (pending.length !== 3) fail("only visible 3 should arm timers " + pending.length);
const before = badge.textContent;
click({
  closest(sel) {
    if (sel === "[data-notice-close]") return { getAttribute() { return "m1"; } };
    return null;
  },
});
if (calls.length) fail("manual close marked read");
if (badge.textContent !== before) fail("badge changed on close");
if (idsOf(pop.innerHTML).join() !== "sev,err,info") fail("promote " + idsOf(pop.innerHTML).join());
if (stickyOf(pop.innerHTML, "err") !== "0") fail("error should be auto");
click({
  closest(sel) {
    if (sel === "[data-toast-body]") return {};
    if (sel === "[data-notice-close]") return null;
    if (sel === "#fill-notices" || sel === "#fill-notices-pop") return null;
    return null;
  },
});
if (panel.hidden) fail("body click did not open panel");
if (bell.attrs["aria-expanded"] !== "true") fail("aria");
if (calls.length) fail("open panel marked read");
due(5000);
if (idsOf(pop.innerHTML).length !== 0) fail("all visible should auto dismiss");
if (calls.length) fail("auto close marked read");

["t1", "t2", "t3", "t4"].forEach((id) => { heights[id] = 80; });
global.innerHeight = 200;
api.onSnapshot({
  messages: [msg("t4"), msg("t3"), msg("t2"), msg("t1")],
  message_unread: 4,
});
if (idsOf(pop.innerHTML).join() !== "t1,t2") fail("offscreen " + idsOf(pop.innerHTML).join());
global.innerHeight = 2000;
api.onSnapshot({
  messages: [msg("t4"), msg("t3"), msg("t2"), msg("t1")],
  message_unread: 4,
});
if (idsOf(pop.innerHTML).join() !== "t1,t2,t3") fail("max3 " + idsOf(pop.innerHTML).join());
click({
  closest(sel) {
    if (sel === "[data-notice-close]") return { getAttribute() { return "t1"; } };
    return null;
  },
});
if (idsOf(pop.innerHTML).join() !== "t2,t3,t4") fail("queue promote " + idsOf(pop.innerHTML).join());
if (calls.length) fail("unexpected post");

// AI 解读没成要写出原因，不能悄悄变回原样
api.onSnapshot({ messages: [{ id: "nw", kind: "news", title: "News", tier: "A", via: "rule", read: false }], message_unread: 1 });
global.fetch = () => Promise.resolve({ ok: false, status: 429, json: () => Promise.resolve({ ok: false, error: "AI 分析请求过于频繁" }) });
const ai = { disabled: false, textContent: "", getAttribute() { return "nw"; } };
click({ closest(sel) { return sel === "[data-news-ai]" ? ai : null; } });
setImmediate(() => {
  if (!list.innerHTML.includes("AI 解读失败：AI 分析请求过于频繁")) fail("silent ai failure " + list.innerHTML);
  if (!list.innerHTML.includes('data-news-ai="nw"')) fail("no retry button");
  console.log("ok");
});
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "fill-notices.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_news_card_shows_publish_time_in_the_second_clock_zone():
    js = (WEB / "static" / "fill-notices.js").read_text(encoding="utf-8")
    body = js.split("  function newsTime(n) {", 1)[1].split("\n  }\n", 1)[0]
    code = (
        "const esc = String, document = { getElementById: () => null };"
        "function newsTime(n) {" + body + "}"
        "console.log(JSON.stringify([newsTime({ published_at: '2020-01-02T18:05:09Z' }), newsTime({ published_at: new Date().toISOString() }), newsTime({})]))"
    )
    old, today, none = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert ">01-03 02:05<" in old and "2020-01-03 02:05:09 香港 / 2020-01-02 13:05:09 美东" in old
    assert re.search(r">\d\d:\d\d<", today) and none == ""
    assert js.count("newsViaBadge(n) + newsTime(n)") == 2
