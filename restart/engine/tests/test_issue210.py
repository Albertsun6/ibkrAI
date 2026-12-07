"""持仓页和个股页底部持仓用同一套现价、涨跌、颜色和持仓字段。

现价、涨跌额、涨跌幅跟个股页报价同一写法。盈亏、盈亏百分比、当日盈亏、占净值留在持仓里，个股页底部也画。
期权均价按每股：有乘数就用平均成本除以乘数。缺数据是 --。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
DESK = (WEB / "static" / "desk-stock-view.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "desk.js").read_text(encoding="utf-8")
DESK_ANALYSIS = (WEB / "static" / "desk-analysis.js").read_text(encoding="utf-8")
BOOKS = (WEB / "static" / "desk-books.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")


def _extract(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    depth = 0
    began = False
    for index in range(start, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
            began = True
        elif char == "}":
            depth -= 1
            if began and depth == 0:
                return source[start : index + 1]
    raise AssertionError(name)


def test_list_font_stays_14px_and_pages_share_the_holdings_table():
    assert "--fs-base: 14px" in TOKENS
    cells = CSS.split(".qt th, .qt td {", 1)[1].split("}", 1)[0]
    assert "font-size: var(--fs-base)" in cells
    assert 'return \'<table class="qt">' in BOOKS
    assert "DeskBooks.holdingsHtml" in DESK_ANALYSIS
    assert "fmtNum(row.avg_cost" not in DESK and "fmtNum(row.avg_cost" not in DESK_ANALYSIS
    assert "成本价" not in DESK and "成本价" not in DESK_ANALYSIS
    bottom = DESK_ANALYSIS.split("function paintBottom", 1)[1]
    assert 'bTab === "持仓"' in bottom
    assert "paintHoldings(sym" in bottom
    assert "abortBottomFetch" in bottom
    stock = DESK.split("function renderStock", 1)[1].split("function switchStockTab", 1)[0]
    assert "releaseDetailWatch" in stock
    assert "abortBottomFetch" in stock
    assert "pullQuotes(sc)" in stock
    assert 'lc.closeView("desk-stock")' in DESK
    assert "DeskPanel.onSnapshot" in HTML
    assert "function onSnapshot" in DESK
    view = HTML.split('id="vBooks"', 1)[1].split('id="books-side"', 1)[0]
    assert "说明" not in view


def test_position_and_stock_holdings_use_the_same_numbers():
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "desk-books.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
    bundle = "\n".join((_extract(DESK, name) for name in ("fmtNum", "fmtChg", "fmtPct")))
    proc = subprocess.run(
        [node, "-e", _NODE, str(WEB / "static" / "page-lifecycle.js"), str(WEB / "static" / "desk-books.js"), bundle],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


_NODE = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = {};
let intervals = [];
let nextId = 1;
const posts = [];
const elements = {};
function el(id) {
  if (!elements[id]) elements[id] = {
    id, textContent: "", innerHTML: "", value: "", hidden: false,
    classList: { add() {}, remove() {}, toggle() {} }, className: "", parentNode: null,
    addEventListener() {}, appendChild(node) { node.parentNode = this; }
  };
  return elements[id];
}
const year = new Date().getFullYear();
const positions = [
  { symbol: "AAPL", sec_type: "STK", qty: 10, avg_cost: 100, market_price: 110, market_value: 1100, unrealized_pnl: 100, unrealized_pnl_pct: 0.1, daily_pnl: 5, weight_pct: 0.2, display_name: "苹果" },
  { symbol: "AAPL", sec_type: "OPT", qty: 1, avg_cost: 250, multiplier: 100, market_price: 3.2, market_value: 320, unrealized_pnl: 70, unrealized_pnl_pct: 0.28, daily_pnl: 10, weight_pct: 0.01, strike: 180, right: "C", expiry: year + "-10-16", display_name: "苹果" },
  { symbol: "AAPL", sec_type: "OPT", qty: -1, avg_cost: 1528.03, multiplier: null, market_price: 8, market_value: -800, unrealized_pnl: -200, unrealized_pnl_pct: -0.13, daily_pnl: null, weight_pct: null, strike: 200, right: "P", expiry: year + "-11-20" },
  { symbol: "NOK", sec_type: "STK", qty: 3, avg_cost: null, market_price: 4, market_value: null, unrealized_pnl: null, unrealized_pnl_pct: null, daily_pnl: null, weight_pct: null, display_name: "" }
];
el("list-rows-positions").textContent = JSON.stringify(positions);
["books-th", "books-tb", "books-title", "books-tabs", "books-q"].forEach(el);
const window = {
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    getElementById(id) { return elements[id] || null; },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
  },
  navigator: { sendBeacon(url, blob) { posts.push({ url, beacon: true, body: blob._text }); return true; } },
  fetch(url, opts) {
    posts.push({ url, body: opts && opts.body });
    const rows = String(url).indexOf("/api/picks/quotes") >= 0
      ? [{ symbol: "AAPL", last: 190.5, chg: 2.5, pct: 1.33, delayed: false }, { symbol: "NOK", last: null, chg: null, pct: null, delayed: true }]
      : [];
    return Promise.resolve({ ok: true, json() { return Promise.resolve({ rows: rows }); } });
  },
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  setInterval(fn, ms) { const id = nextId++; intervals.push({ id, fn, ms }); return id; },
  clearInterval(id) { intervals = intervals.filter((item) => item.id !== id); },
  addEventListener() {},
  AbortController: class { constructor() { this.signal = {}; this.aborted = false; } abort() { this.aborted = true; } },
  localStorage: { getItem() { return null; }, setItem() {} },
};
window.window = window;
window.Blob = class { constructor(parts) { this._text = parts.join(""); } };
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
vm.runInContext(process.argv[3], window);
const books = window.DeskBooks;
const life = window.PageLifecycle;
if (!books || !life) throw new Error("missing");
const samples = [null, "", "x", 0, 1.2, -1.2, 1.335, 190.5, -0.004];
samples.forEach(function (value) {
  if (window.fmtNum(value, 2) !== books.priceText(value)) throw new Error("price " + value + " " + window.fmtNum(value, 2) + " vs " + books.priceText(value));
  if (window.fmtChg(value) !== books.chgText(value)) throw new Error("chg " + value);
  if (window.fmtPct(value) !== books.pctPointsText(value)) throw new Error("pct " + value + " " + window.fmtPct(value) + " vs " + books.pctPointsText(value));
});
if (books.avgValue({ sec_type: "OPT", avg_cost: 250, multiplier: 100 }) !== 2.5) throw new Error("option avg");
if (books.avgValue({ sec_type: "OPT", avg_cost: 1528.03, multiplier: null }) !== 1528.03) throw new Error("raw avg");
if (books.avgValue({ sec_type: "STK", avg_cost: 100, multiplier: 100 }) !== 100) throw new Error("stock avg");
const quote = { last: 190.5, chg: 2.5, pct: 1.33, delayed: false };
const held = books.holdingsHtml(positions.filter(function (row) { return row.symbol === "AAPL"; }), function () { return quote; });
if (held.indexOf("\u2014") >= 0) throw new Error("em dash in holdings");
if (held.indexOf("说明") >= 0) throw new Error("note in holdings");
["盈亏", "盈亏%", "当日盈亏", "占净值", "涨跌额", "涨跌幅", "最新价", "均价"].forEach(function (label) {
  if (held.indexOf(label) < 0) throw new Error("missing column " + label);
});
if (held.indexOf("190.50") < 0 || held.indexOf("+2.50") < 0 || held.indexOf("+1.33%") < 0) throw new Error("quote " + held);
if (held.indexOf('class="num up"') < 0) throw new Error("up color");
if (held.indexOf("110.00") >= 0) throw new Error("used portfolio price");
if (held.indexOf("3.20") < 0 || held.indexOf(">2.50<") < 0) throw new Error("option price " + held);
if (held.indexOf("1,528.03") < 0) throw new Error("unconfirmed multiplier " + held);
if (held.indexOf("+70.00") < 0 || held.indexOf("+28.00%") < 0 || held.indexOf("+10.00") < 0 || held.indexOf("+1.00%") < 0) throw new Error("pnl fields " + held);
if (held.indexOf("+100.00") < 0 || held.indexOf("+10.00%") < 0 || held.indexOf("+5.00") < 0 || held.indexOf("+20.00%") < 0) throw new Error("stock pnl " + held);
const optOnly = books.holdingsHtml([positions[1]], function () { return quote; });
if (optOnly.indexOf("190.50") >= 0 || optOnly.indexOf("+1.33%") >= 0) throw new Error("option took stock quote " + optOnly);
if (optOnly.indexOf("3.20") < 0 || optOnly.indexOf(">2.50<") < 0) throw new Error("option own price " + optOnly);
const nok = books.holdingsHtml(positions.filter(function (row) { return row.symbol === "NOK"; }), function () { return { last: null, chg: null, pct: null, delayed: true }; });
if (nok.indexOf("4.00") >= 0) throw new Error("nok used portfolio price");
if (nok.indexOf("--") < 0 || nok.indexOf("\u2014") >= 0) throw new Error("nok missing " + nok);
const down = books.holdingsHtml([positions[0]], function () { return { last: 100, chg: -1.2, pct: -0.5, delayed: true }; });
if (down.indexOf('class="num dly down"') < 0 || down.indexOf("-1.20") < 0 || down.indexOf("-0.50%") < 0) throw new Error("down " + down);
books.open("positions");
Promise.resolve().then(function () { return Promise.resolve(); }).then(function () {
  const page = elements["books-tb"].innerHTML;
  if (page.indexOf("190.50") < 0 || page.indexOf("+1.33%") < 0 || page.indexOf("3.20") < 0) throw new Error("page " + page);
  if (page.indexOf("\u2014") >= 0 || page.indexOf("说明") >= 0) throw new Error("page mark");
  const head = elements["books-th"].innerHTML;
  ["涨跌额", "涨跌幅", "盈亏%", "当日盈亏", "占净值"].forEach(function (label) {
    if (head.indexOf(label) < 0) throw new Error("head " + label);
  });
  if (!intervals.length) throw new Error("timer");
  if (life.stats().scopes["desk-positions"].sse !== 0) throw new Error("sse");
  books.close({ keepLines: false });
  if (intervals.length) throw new Error("timer left");
  if (life.stats().scopes["desk-positions"]) throw new Error("scope left");
  const gone = JSON.parse(posts.filter(function (item) { return item.beacon; }).pop().body);
  if (gone.active || gone.symbols.length) throw new Error("release " + JSON.stringify(gone));
  console.log("ok");
}).catch(function (err) {
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
});
"""
