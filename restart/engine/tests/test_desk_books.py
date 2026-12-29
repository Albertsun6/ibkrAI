"""持仓、挂单、下单走长桥列表，不再掉进旧合天页。确认表单仍是原来的提交。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
DESK = "\n".join(
    (WEB / "static" / name).read_text(encoding="utf-8")
    for name in ("desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-detail.js", "desk.js")
)
BOOKS = (WEB / "static" / "desk-books.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")


def test_books_pages_stay_on_the_longbridge_shell():
    assert 'id="vBooks"' in HTML
    assert 'id="books-title"' in HTML
    assert 'id="books-orders"' in HTML
    assert 'id="books-drafts"' not in HTML
    assert 'id="fills-data"' in HTML
    assert "/static/desk-books.js" in HTML
    assert HTML.index("/static/desk-books.js") < HTML.index("/static/desk.js")
    view = HTML.split('id="vBooks"', 1)[1].split('id="books-side"', 1)[0]
    for phrase in ("说明", "这页现在不能", "正在向", "只写草稿"):
        assert phrase not in view
    assert "function isBooksHash" in DESK
    assert 'id === "positions" || id === "orders"' in DESK
    assert 'id === "place"' not in DESK
    assert "books ? \"books:\" + id" in DESK
    assert 'document.body.classList.toggle("desk-legacy", !desk);' in DESK
    chrome = DESK.split("function syncChrome", 1)[1].split("function viewportSymbols", 1)[0]
    assert "DeskBooks.open(id)" in chrome
    assert "DeskBooks.close" in chrome
    assert 'class="qt"' in view
    assert 'id="page-place"' not in HTML
    assert 'id="page-drafts"' not in HTML
    assert 'id="btn-quick-order"' not in HTML
    assert 'id="order-form"' not in HTML
    assert 'id="confirm-dialog"' not in HTML
    assert 'window.OrderModal' in (WEB / "static" / "order-modal.js").read_text(encoding="utf-8")
    assert 'window.OrderHub' in (WEB / "static" / "order-hub.js").read_text(encoding="utf-8")
    assert "font-size: 11px" not in CSS
    assert CSS.count("font-size: 10px") == 1
    assert ".desk-app .bbo .tg" in CSS
    assert "font-size: 12px" not in CSS
    assert "minmax(7.5ch, auto) minmax(9ch, auto)" in CSS
    bbo_blk = CSS.split(".dh-bbo-r .k", 1)[1].split(".dh-ord-slot", 1)[0]
    assert bbo_blk.count("white-space: nowrap") >= 3
    assert ".ot-global-drawer" in (WEB / "static" / "order-ticket.css").read_text(encoding="utf-8")
    assert "font-size: var(--fs-base)" in CSS


def test_leaving_books_releases_quotes_and_timer():
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "desk-books.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
    script = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = {};
let intervals = [];
let nextId = 1;
const posts = [];
const elements = {};
function el(id) {
  if (!elements[id]) elements[id] = { id, textContent: "", innerHTML: "", value: "", hidden: false, classList: { add() {}, remove() {} }, className: "", parentNode: null, addEventListener() {}, appendChild(node) { node.parentNode = this; } };
  return elements[id];
}
el("list-rows-positions").textContent = JSON.stringify([{ symbol: "AAPL", sec_type: "STK", qty: 10, avg_cost: 100, market_price: 110, market_value: 1100, unrealized_pnl: 100, unrealized_pnl_pct: 0.1, daily_pnl: 5, weight_pct: 0.2, display_name: "苹果" }]);
el("books-th");
el("books-tb");
el("books-title");
el("books-tabs");
el("books-q");
const window = {
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    getElementById(id) { return elements[id] || null; },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
  },
  navigator: { sendBeacon(url, blob) { posts.push({ url, beacon: true, body: blob._text }); return true; } },
  fetch(url, opts) { posts.push({ url, body: opts && opts.body }); return Promise.resolve({ ok: true, json() { return Promise.resolve({ rows: [] }); } }); },
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  setInterval(fn, ms) { const id = nextId++; intervals.push({ id, fn, ms }); return id; },
  clearInterval(id) { intervals = intervals.filter((item) => item.id !== id); },
  addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: { getItem() { return null; }, setItem() {} },
};
window.window = window;
window.Blob = class { constructor(parts) { this._text = parts.join(""); } };
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
const life = window.PageLifecycle;
const books = window.DeskBooks;
if (!life || !books) throw new Error("missing");
books.open("positions");
if (!intervals.length) throw new Error("timer");
const sub = posts.filter((item) => item.url === "/api/picks/presence" && !item.beacon);
if (!sub.length) throw new Error("no subscribe");
const first = JSON.parse(sub[sub.length - 1].body);
if (!first.active || first.symbols.indexOf("AAPL") < 0 || first.indices || first.book) throw new Error("subscribe " + sub[sub.length - 1].body);
if (life.stats().scopes["desk-positions"] == null) throw new Error("scope");
books.close({ keepLines: false });
if (intervals.length) throw new Error("timer left");
if (life.stats().scopes["desk-positions"]) throw new Error("scope left");
const off = posts.filter((item) => item.beacon);
if (!off.length) throw new Error("no release");
const gone = JSON.parse(off[off.length - 1].body);
if (gone.active || gone.symbols.length || gone.indices || gone.book) throw new Error("release " + off[off.length - 1].body);
books.open("orders");
if (!life.stats().scopes["desk-orders"]) throw new Error("orders scope missing");
books.open("positions");
if (life.stats().scopes["desk-orders"]) throw new Error("orders scope left");
if (!life.stats().scopes["desk-positions"]) throw new Error("positions scope missing");
books.close({ keepLines: true });
const beacons = posts.filter((item) => item.beacon).length;
if (beacons !== off.length) throw new Error("kept lines still released");
if (intervals.length) throw new Error("timer left after close");
console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "page-lifecycle.js"), str(WEB / "static" / "desk-books.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_attached_orders_sit_under_their_parent_and_working_stock_shows():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = {};
let intervals = [];
let nextId = 1;
const posts = [];
const elements = {};
function el(id) {
  if (!elements[id]) elements[id] = { id, textContent: "", innerHTML: "", value: "", hidden: false, classList: { add() {}, remove() {} }, className: "", parentNode: null, addEventListener() {}, appendChild(node) { node.parentNode = this; } };
  return elements[id];
}
el("list-rows-positions").textContent = JSON.stringify([{ symbol: "AAPL", sec_type: "STK", qty: 10, avg_cost: 100, market_price: 110, market_value: 1100, unrealized_pnl: 100, unrealized_pnl_pct: 0.1, daily_pnl: 5, weight_pct: 0.2, display_name: "苹果" }]);
el("books-th");
el("books-tb");
el("books-title");
el("books-tabs");
el("books-q");
const window = {
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    getElementById(id) { return elements[id] || null; },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
  },
  navigator: { sendBeacon(url, blob) { posts.push({ url, beacon: true, body: blob._text }); return true; } },
  fetch(url, opts) { posts.push({ url, body: opts && opts.body }); return Promise.resolve({ ok: true, json() { return Promise.resolve({ rows: [] }); } }); },
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  setInterval(fn, ms) { const id = nextId++; intervals.push({ id, fn, ms }); return id; },
  clearInterval(id) { intervals = intervals.filter((item) => item.id !== id); },
  addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: { getItem() { return null; }, setItem() {} },
};
window.window = window;
window.Blob = class { constructor(parts) { this._text = parts.join(""); } };
let click; el("books-tb").addEventListener = (name, fn) => { if (name === "click") click = fn; };
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
const life = window.PageLifecycle;
const books = window.DeskBooks;
const mk = (id, parent, type, ref, side) => ({ symbol: "ZZZ", sec_type: "STK", client_id: 7, ib_order_id: id, parent_id: parent, order_type: type, order_ref: ref, side, qty: 10, limit_price: 100 + id, no: "OD" + id });
const open_orders = [
  mk(5, 0, "LMT", "HTAT1-5-entry", "SELL"), mk(3, 1, "STP LMT", "HTAT1-3-guard", "SELL"), mk(4, 1, "MKT", "HTAT1-4-clock", "SELL"),
  mk(1, 0, "LMT", "HTAT1-1-entry", "BUY"), mk(2, 1, "LMT", "HTAT1-2-take", "SELL"), mk(12, 11, "STP", "", "SELL"),
  { ...mk(1, 0, "LMT", "", "BUY"), client_id: 8, no: "OD90" },
];
books.apply({ positions: [{ symbol: "AAPL", sec_type: "STK", qty: 10, market_value: 1100 }], open_orders });
const rows = () => el("books-tb").innerHTML.split("<tr").slice(1);
const nos = () => rows().map((r) => (r.match(/OD\d+/) || [""])[0]).join();
books.open("orders");
if (nos() !== "OD12,OD5,OD1,OD90" || !/止盈 102.00 · 止损 103.00/.test(rows()[2])) throw new Error("folded " + nos());
click({ stopPropagation() {}, target: { closest: (sel) => (sel === "[data-ord-tgl]" ? { getAttribute: () => "7|1" } : null) } });
if (nos() !== "OD12,OD5,OD1,OD2,OD3,OD4,OD90") throw new Error("order " + nos());
const parts = rows();
if (!/grp-parent/.test(parts[2]) || !/grp-child/.test(parts[3]) || /grp-/.test(parts[0]) || /grp-/.test(parts[1]) || /grp-/.test(parts[6])) throw new Error("class");
if (!/止盈/.test(parts[3]) || !/>止损</.test(parts[4]) || !/到点平仓/.test(parts[5]) || !/>止损</.test(parts[0])) throw new Error("role");
books.open("positions");
if (!/AT1<.*ZZZ/.test(rows()[0]) || !/AAPL/.test(rows()[1])) throw new Error("working " + rows().length);
books.apply({ positions: [{ symbol: "AAPL", sec_type: "STK", qty: 10, market_value: 1100 }], open_orders: [] });
if (/ZZZ/.test(el("books-tb").innerHTML)) throw new Error("still there");
console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "page-lifecycle.js"), str(WEB / "static" / "desk-books.js")],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_dashboard_still_serves_place_form(engine):
    engine.start()
    page = TestClient(create_app(engine)).get("/")
    assert page.status_code == 200
    text = page.text
    assert 'id="vBooks"' in text
    assert 'id="books-orders"' in text
    assert 'id="btn-quick-order"' not in text
    assert "order-modal.js" in text
    assert "order-hub.js" in text
    assert "order-ticket.js" in text
    assert 'id="page-place"' not in text
    assert 'id="order-form"' not in text
    orders = json.loads(text.split('id="books-orders">', 1)[1].split("</script>", 1)[0])
    assert isinstance(orders, list)


def test_positions_row_and_actions_slide_out_unified_ticket():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const selectedSpecs = [];
const fetched = [];
const elements = {};
function makeEl(id) {
  if (!elements[id]) {
    const listeners = {};
    elements[id] = {
      id, textContent: "", innerHTML: "", value: "", hidden: id === "books-side",
      className: "", parentNode: null,
      classList: {
        _set: new Set(),
        add(c) { this._set.add(c); },
        remove(c) { this._set.delete(c); },
        toggle(c, on) { if (on) this._set.add(c); else this._set.delete(c); },
        contains(c) { return this._set.has(c); }
      },
      addEventListener(t, fn) { (listeners[t] = listeners[t] || []).push(fn); },
      _fire(t, ev) { (listeners[t] || []).forEach((fn) => fn(ev)); },
      appendChild(node) { node.parentNode = this; }
    };
  }
  return elements[id];
}
const posRows = [
  { symbol: "AAPL", sec_type: "STK", qty: 100, avg_cost: 175, market_price: 190.25, market_value: 19025, unrealized_pnl: 1525, unrealized_pnl_pct: 0.087, daily_pnl: 50, weight_pct: 0.1, display_name: "苹果" },
  { symbol: "AAPL", sec_type: "OPT", qty: 2, avg_cost: 380, multiplier: 100, market_price: 4.2, market_value: 840, unrealized_pnl: 80, unrealized_pnl_pct: 0.105, daily_pnl: 20, weight_pct: 0.01, strike: 190, right: "C", expiry: "2026-12-18", display_name: "苹果" }
];
makeEl("list-rows-positions").textContent = JSON.stringify(posRows);
["books-th", "books-tb", "books-title", "books-tabs", "books-q", "books-side", "books-place", "books-side-btn", "order-ticket", "place-pro-ticket"].forEach(makeEl);
elements["order-ticket"].parentNode = makeEl("page-place");
const window = {
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    getElementById(id) { return elements[id] || null; },
    addEventListener() {}
  },
  navigator: {},
  fetch(url) {
    fetched.push(String(url));
    if (String(url) === "/api/snapshot") {
      return Promise.resolve({ ok: true, json() { return Promise.resolve({ open_orders: [{ ib_order_id: 88001, symbol: "AAPL", side: "BUY", qty: 10, filled: 0, limit_price: 190, status: "Submitted", source_zh: "引擎单" }], positions: posRows }); } });
    }
    return Promise.resolve({ ok: true, json() { return Promise.resolve({ rows: [] }); } });
  },
  IbkrOrderTicket: {
    get() { return { selectContract(spec) { selectedSpecs.push(spec); } }; }
  },
  OrderHub: {
    openGlobalDrawer(spec) {
      openedDrawer += 1;
      selectedSpecs.push(spec);
      return {};
    }
  },
  setTimeout() { return 1; },
  clearTimeout() {},
  setInterval() { return 1; },
  clearInterval() {},
  addEventListener() {},
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: { getItem() { return null; }, setItem() {} }
};
let openedDrawer = 0;
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
window.DeskBooks.open("positions");
if (elements["books-side"].hidden !== true) throw new Error("positions should start with drawer closed");
const optRow = { getAttribute(k) { return k === "data-row-key" ? "OPT|AAPL|20261218|190|C" : null; } };
const ocaBtn = { getAttribute(k) { return k === "data-book-act" ? "oca" : null; } };
elements["books-tb"]._fire("click", {
  target: {
    closest(sel) {
      if (sel === "a, form, [data-confirm-for]") return null;
      if (sel === "[data-book-act]") return ocaBtn;
      if (sel === "tr[data-row-key]") return optRow;
      return null;
    }
  }
});
if (openedDrawer !== 1) throw new Error("OrderHub global drawer did not open on option OCA click");
if (selectedSpecs.length !== 1) throw new Error("selectContract not called");
const spec = selectedSpecs[0];
if (spec.secType !== "OPT" || spec.symbol !== "AAPL" || spec.strike !== 190 || spec.right !== "C" || spec.action !== "oca") {
  throw new Error("bad spec " + JSON.stringify(spec));
}
if (Math.abs(spec.position.avg - 3.8) > 1e-6) throw new Error("option avg not divided by multiplier: " + spec.position.avg);
window.DeskBooks.open("orders");
Promise.resolve().then(() => Promise.resolve()).then(() => {
  if (fetched.indexOf("/api/snapshot") < 0) throw new Error("orders did not pull /api/snapshot");
  if (elements["books-tb"].innerHTML.indexOf("88001") < 0) throw new Error("orders table did not render live snapshot");
  console.log("ok");
}).catch((err) => { console.error(err); process.exit(1); });
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "page-lifecycle.js"), str(WEB / "static" / "desk-books.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
