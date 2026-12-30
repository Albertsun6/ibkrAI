"""Wave 2 统一超级表格协议（L3）与单一关注真源收口（L2）回归测试。"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


def _run_node(script: str, *files: str) -> str:
    node = shutil.which("node")
    assert node, "需要 node"
    args = [node, "-e", script] + [str(STATIC / f) for f in files]
    proc = subprocess.run(args, capture_output=True, text=True)
    assert proc.returncode == 0, f"node failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return proc.stdout


def test_wave2_picks_sort_direction_and_abs_mode():
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const ctx = { window: null, document: { getElementById() { return null; } }, localStorage: { getItem() { return null; }, setItem() {} } };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);

const DT = ctx.DeskTable;
const PD = ctx.DeskPicksData;
const rows = [
  { symbol: "AAA", name: "甲" },
  { symbol: "BBB", name: "乙" },
  { symbol: "CCC", name: "丙" },
];
const quotes = {
  AAA: { last: 100, pct: 2.0 },
  BBB: { last: 50, pct: -8.5 },
  CCC: { last: 200, pct: 5.0 },
};

// 1) 文本列 code 默认首击升序，数值列 pct 默认首击降序且支持 abs 模式
const codeCol = PD.COLS.find((c) => c.k === "code");
const pctCol = PD.COLS.find((c) => c.k === "pct");
let sCode = DT.nextSortState({ key: "", dir: 0, mode: "val" }, "code", { allowAbs: !!codeCol.absSort, allowReset: true, firstDir: codeCol.l ? 1 : -1 });
if (sCode.dir !== 1) throw new Error("code first click should be ascending: " + JSON.stringify(sCode));

let sPct = DT.nextSortState({ key: "", dir: 0, mode: "val" }, "pct", { allowAbs: !!pctCol.absSort, allowReset: true, firstDir: pctCol.l ? 1 : -1 });
if (sPct.dir !== -1 || sPct.mode !== "val") throw new Error("pct first click should be val desc: " + JSON.stringify(sPct));
sPct = DT.nextSortState(sPct, "pct", { allowAbs: true, allowReset: true, firstDir: -1 });
if (sPct.dir !== 1 || sPct.mode !== "val") throw new Error("pct second click should be val asc: " + JSON.stringify(sPct));
sPct = DT.nextSortState(sPct, "pct", { allowAbs: true, allowReset: true, firstDir: -1 });
if (sPct.dir !== -1 || sPct.mode !== "abs") throw new Error("pct third click should be abs desc: " + JSON.stringify(sPct));

const sortedAbs = PD.visibleRows({
  getGroup: () => "全部",
  getRows: () => rows,
  getQuery: () => "",
  getSort: () => sPct,
  getFollowState: () => ({ symbols: [], rowsMap: {} }),
  followDisplayList: () => [],
  passFilter: () => true,
  rowInGroup: () => true,
  sortValue: (row, key) => PD.sortValue(row, key, {}, quotes),
}).map((r) => r.symbol);
if (sortedAbs.join(",") !== "BBB,CCC,AAA") {
  throw new Error("abs desc sort failed: " + sortedAbs.join(","));
}
console.log("PICKS_SORT_OK");
""",
        "desk-table.js",
        "desk-picks-data.js",
    )
    assert "PICKS_SORT_OK" in out


def test_wave2_orders_archive_fills_sort_and_compact_buttons():
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const ctx = { window: null, document: { getElementById() { return null; } }, localStorage: { getItem() { return null; }, setItem() {} } };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

const H = ctx.DeskOrdersHelper;
const archRows = [
  { ib_order_id: 10, symbol: "NVDA", qty: 5, limit_price: 120.5, status: "Filled", updated_at: "2026-12-09T10:00:00Z" },
  { ib_order_id: 20, symbol: "AAPL", qty: 30, limit_price: 210.0, status: "Cancelled", updated_at: "2026-12-09T11:00:00Z" },
];
const body0 = H.archiveBodyHtml(archRows, "");
if (body0.indexOf('class="b-btn"') < 0 || body0.indexOf('class="btn"') >= 0) {
  throw new Error("archive row button must use compact .b-btn: " + body0);
}

// 数值列 qty 首击降序 ▼ -> 次击升序 ▲ -> 三击重置
H.toggleModeSort("archive", "qty");
const head1 = H.archiveHeadHtml();
if (head1.indexOf('data-k="qty" aria-sort="descending">数量 ▼</th>') < 0) {
  throw new Error("expected descending indicator on qty: " + head1);
}
const body1 = H.archiveBodyHtml(archRows, "");
if (body1.indexOf("AAPL") > body1.indexOf("NVDA")) {
  throw new Error("archive qty desc order wrong: " + body1);
}
H.toggleModeSort("archive", "qty");
const body2 = H.archiveBodyHtml(archRows, "");
if (body2.indexOf("NVDA") > body2.indexOf("AAPL")) {
  throw new Error("archive qty asc order wrong: " + body2);
}
H.toggleModeSort("archive", "qty");
if (H.getModeSort("archive").dir !== 0) {
  throw new Error("archive third click should reset sort");
}

// fills 成交明细排序
const fillRows = [
  { exec_id: "e1", symbol: "TSLA", qty: 2, price: 300, realized_pnl: -50, time_hkt: "10:01:00" },
  { exec_id: "e2", symbol: "NVDA", qty: 10, price: 130, realized_pnl: 420, time_hkt: "10:05:00" },
];
H.toggleModeSort("fills", "rpnl");
const fhead = H.fillsHeadHtml();
if (fhead.indexOf('data-k="rpnl" aria-sort="descending">已实现盈亏 ▼</th>') < 0) {
  throw new Error("expected descending indicator on rpnl: " + fhead);
}
const fbody = H.fillsBodyHtml(fillRows, "");
if (fbody.indexOf("NVDA") > fbody.indexOf("TSLA")) {
  throw new Error("fills rpnl desc order wrong: " + fbody);
}
console.log("ORDERS_MODE_SORT_OK");
""",
        "desk-books-orders.js",
    )
    assert "ORDERS_MODE_SORT_OK" in out
    books_src = (STATIC / "desk-books.js").read_text(encoding="utf-8")
    assert 'class="b-btn danger"' in books_src
    assert 'class="b-btn"' in books_src
    assert 'class="btn danger"' not in books_src
    assert 'openBooksDetail: openBooksDetail' in books_src


def test_wave2_books_empty_toggle_and_dblclick_clean_symbol():
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const elements = {};
function makeEl(id) {
  const listeners = {};
  const attrs = {};
  const cls = new Set();
  const el = {
    id, hidden: false, value: "", textContent: "", _inner: "", style: {},
    listeners, attrs,
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    querySelectorAll() { return []; },
    classList: {
      add(...a) { a.forEach((x) => cls.add(x)); },
      remove(...a) { a.forEach((x) => cls.delete(x)); },
      contains(x) { return cls.has(x); },
      toggle(x, f) { if (f === undefined) { if (cls.has(x)) cls.delete(x); else cls.add(x); } else if (f) cls.add(x); else cls.delete(x); },
    },
  };
  elements[id] = el;
  return el;
}
["vBooks", "books-top-slot", "books-title", "books-tabs", "books-th", "books-tb", "books-q", "pos-overview", "books-cols", "books-csv", "books-side-btn", "books-side", "books-detail-slot", "books-split", "books-wrap", "books-tbl", "books-history-slot"].forEach(makeEl);
elements["books-positions"] = { textContent: "[]" };
elements["books-orders"] = { textContent: "[]" };
elements["books-pnl-json"] = { textContent: "{}" };

let drawerOpened = 0;
const loc = { hash: "#positions" };
const win = {
  location: loc,
  document: { readyState: "complete", hidden: false, body: { appendChild() {} }, getElementById(id) { return elements[id] || null; }, addEventListener() {} },
  addEventListener() {}, removeEventListener() {}, setTimeout() { return 1; }, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {},
  localStorage: { getItem() { return null; }, setItem() {} },
  OrderHub: { openGlobalDrawer() { drawerOpened += 1; } },
  DeskPanel: { restoreSharedDetail() {}, mountSharedDetail() {} },
};
win.window = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), win);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), win);

win.DeskBooks.open("positions");
win.DeskBooks.toggleDetail();
if (drawerOpened !== 0) {
  throw new Error("toggleDetail on empty table must not open OrderHub drawer, got " + drawerOpened);
}

// 双击含空格代码 "BRK B" 清洗为 #stock/BRK.B
const mockTr = { classList: { contains() { return false; } }, getAttribute(k) { return k === "data-symbol" ? "BRK B" : null; } };
(elements["books-tb"].listeners.dblclick || []).forEach((fn) => fn({
  target: { closest(sel) { return sel === "tr[data-symbol]" ? mockTr : null; } }
}));
if (loc.hash !== "stock/BRK.B") {
  throw new Error("dblclick did not normalize BRK B -> stock/BRK.B, got " + loc.hash);
}
console.log("BOOKS_GUARD_OK");
""",
        "page-lifecycle.js",
        "desk-table.js",
        "desk-books.js",
    )
    assert "BOOKS_GUARD_OK" in out


def test_wave2_follow_single_truth_and_cmd_actions_and_context_menu():
    out = _run_node(
        r"""
const fs = require("fs");
const vm = require("vm");
const docListeners = {};
const nodes = {};
const escStack = [];
function makeEl(id, tag) {
  const attrs = {};
  const cls = new Set();
  const el = {
    id: id || "", tagName: tag || "DIV", hidden: true, value: "", textContent: "", _inner: "", style: {},
    attrs,
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    click() { el._clicked = (el._clicked || 0) + 1; },
    classList: {
      add(...a) { a.forEach((x) => cls.add(x)); },
      remove(...a) { a.forEach((x) => cls.delete(x)); },
      contains(x) { return cls.has(x); },
      toggle(x, f) { if (f === undefined) { if (cls.has(x)) cls.delete(x); else cls.add(x); } else if (f) cls.add(x); else cls.delete(x); },
    },
  };
  if (id) nodes[id] = el;
  return el;
}
makeEl("top-quick", "DIV");
makeEl("cmd", "DIV");
makeEl("cmdq", "INPUT");
makeEl("cmdl", "DIV");
const booksCols = makeEl("books-cols", "BUTTON");
booksCols.hidden = false;

const rowActions = [];
const followToggles = [];
const loc = { hash: "#positions" };
let syncedWatch = null;
const win = {
  innerWidth: 1440, innerHeight: 900, location: loc,
  document: {
    body: { appendChild(ch) { if (ch && ch.id) nodes[ch.id] = ch; } },
    createElement(tag) { return makeEl("", tag.toUpperCase()); },
    getElementById(id) { return nodes[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener(n, fn) { (docListeners[n] = docListeners[n] || []).push(fn); },
  },
  addEventListener() {}, setTimeout() { return 1; }, clearTimeout() {},
  DeskCore: {
    esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); },
    cleanSymbol(s) { return String(s || "").trim().toUpperCase().replace(/ /g, "."); },
    pushEsc(id, fn) { escStack.push({ id, fn }); },
    popEsc(id) { const idx = escStack.findIndex((x) => x.id === id); if (idx >= 0) escStack.splice(idx, 1); },
  },
  DeskBooks: {
    openRowActionByKey(rk, act) { rowActions.push({ rk, act }); },
  },
  DeskPanel: {
    isFollowed(sym) { return sym === "NVDA"; },
    toggleFollow(sym) { followToggles.push(sym); },
  },
};
win.window = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), win);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), win);

// 1) L2 单一关注真源：applyFollowList 强制覆写本地 watch
const followState = { symbols: ["OLD"], rowsMap: {}, ghostOrder: [], loaded: false };
win.DeskFollow.applyFollowList(followState, ["NVDA", "MSFT"], [], {
  stockSymbol: () => "", getQuotes: () => ({}), getGroup: () => "全部",
  syncWatch: (next) => { syncedWatch = next.slice(); },
});
if (!syncedWatch || syncedWatch.join(",") !== "NVDA,MSFT") {
  throw new Error("applyFollowList did not overwrite local watch truth: " + JSON.stringify(syncedWatch));
}

// 2) Cmd+K > 命令模式过滤与执行
const cmdObj = { open: true, idx: 0, list: [] };
const cmdCtx = {
  getCmd: () => cmdObj, getWatch: () => ["NVDA"], getRecent: () => [], getRows: () => [], getBoot: () => ({}),
  getCmdPick: () => null, setCmdPick() {}, setSelected() {}, saveJSON() {},
  lifecycle: () => ({ cache: () => ({ set() {} }) }), logoHtml: () => "",
};
const actHits = win.DeskCmd.cmdItems(">订单", cmdCtx);
if (!actHits.length || actHits[0].kind !== "action" || actHits[0].symbol !== "nav:orders") {
  throw new Error("expected >订单 action item: " + JSON.stringify(actHits));
}
win.DeskCmd.chooseCmd(actHits[0], cmdCtx);
if (loc.hash !== "orders") {
  throw new Error("executing >订单 did not navigate to orders: " + loc.hash);
}

// 3) 右键表头 -> 触发列设置按钮
let prevented = false;
const thMock = { closest(sel) { return sel === "#books-th" ? {} : null; } };
(docListeners.contextmenu || []).forEach((fn) => fn({
  preventDefault() { prevented = true; },
  target: { closest(sel) { return sel.indexOf("#books-th th") >= 0 ? thMock : null; } },
}));
if (!prevented || booksCols._clicked !== 1) {
  throw new Error("right-click on #books-th did not trigger #books-cols");
}

// 4) 右键持仓期权行 -> 弹出菜单 -> 点「买入」按 rowKey 精准派发，且 Esc 栈正确回收
const trMock = {
  classList: { contains() { return false; } },
  getAttribute(k) { return k === "data-symbol" ? "NVDA" : (k === "data-row-key" ? "OPT|NVDA|20261218|140|C" : null); },
  closest(sel) { return sel === "#books-tb" ? {} : null; },
};
(docListeners.contextmenu || []).forEach((fn) => fn({
  clientX: 200, clientY: 180,
  preventDefault() {},
  target: { closest(sel) { return sel.indexOf("tr[data-symbol]") >= 0 ? trMock : null; } },
}));
const menu = nodes["desk-ctx-menu"];
if (!menu || menu.hidden || menu.innerHTML.indexOf("取消关注") < 0) {
  throw new Error("context menu did not open with 取消关注 for followed NVDA: " + (menu && menu.innerHTML));
}
if (!escStack.some((x) => x.id === "desk-ctx-menu")) {
  throw new Error("context menu did not register Esc handler");
}
const buyBtn = { getAttribute() { return "buy"; } };
(docListeners.click || []).forEach((fn) => fn({
  preventDefault() {},
  target: { closest(sel) { return sel === "#desk-ctx-menu [data-ctx-act]" ? buyBtn : null; } },
}));
if (rowActions.length !== 1 || rowActions[0].rk !== "OPT|NVDA|20261218|140|C" || rowActions[0].act !== "buy") {
  throw new Error("context menu buy did not preserve option rowKey: " + JSON.stringify(rowActions));
}
if (!menu.hidden || escStack.some((x) => x.id === "desk-ctx-menu")) {
  throw new Error("context menu did not close and pop Esc after action");
}
console.log("L2_CMD_CTX_OK");
""",
        "desk-follow.js",
        "desk-cmd.js",
        "desk-inspector.js",
    )
    assert "L2_CMD_CTX_OK" in out
    ledger_src = (STATIC / "ledger.js").read_text(encoding="utf-8")
    ledger_schemas_src = (STATIC / "ledger-schemas.js").read_text(encoding="utf-8")
    desk_ui_src = (STATIC / "desk-ui.js").read_text(encoding="utf-8")
    assert 'DeskTable.bindHeaderInteractions(' in ledger_src
    assert 'DT.bindHeaderInteractions(' in ledger_schemas_src
    assert 'DT.renderHeaderHtml(' in desk_ui_src


def test_top_quick_overflow_goes_into_the_menu():
    """放不下的关注股票要收进「⋯」，不能挤没；正在看的那只留在外面。"""
    js = (Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static/desk-follow.js").read_text(encoding="utf-8")
    script = """
const els = {};
function el(html) { return {innerHTML: html || "", hidden: false, style: {}, setAttribute() {}, getBoundingClientRect: () => ({left: 0, bottom: 20}),
  cls: new Set(), get classList() { const c = this.cls; return {contains: (n) => c.has(n), toggle: (n, v) => v ? c.add(n) : c.delete(n)}; },
  addEventListener() {}, appendChild(x) { els[x.id] = x; }}; }
let pills = [], more = null;
const box = {clientWidth: 300, parentNode: {children: []}, _h: "",
  set innerHTML(h) { this._h = h; more = el();
    pills = [...h.matchAll(/class="sq-pill( on)?" data-qsym="([A-Z]+)"/g)].map((m) => { const p = el(m[2]); p.getAttribute = () => m[2]; if (m[1]) p.cls.add("on"); return p; }); },
  get scrollWidth() { return 50 * (pills.filter((p) => !p.hidden).length + (more.hidden ? 0 : 1) + 1); },
  querySelector: () => more, querySelectorAll: () => pills};
els["top-quick"] = box;
global.document = {getElementById: (i) => els[i] || null, createElement: () => el(), body: el(), addEventListener() {}, querySelector: () => more};
global.ResizeObserver = class { observe() {} };
global.window = global; window.innerWidth = 1000;
""" + js + """
const names = "AAA BBB CCC DDD EEE FFF GGG HHH III JJJ KKK LLL".split(" ");
const show = (sym) => { DeskFollow.paintTopQuick({symbols: names}, {stockSymbol: () => sym, getQuotes: () => ({})});
  return [pills.filter((p) => !p.hidden).map((p) => p.getAttribute()).join(" "), [...els["quick-menu"].innerHTML.matchAll(/data-qsym="([A-Z]+)"/g)].map((m) => m[1]).join(" "), more.hidden]; };
console.log(JSON.stringify([show("LLL"), (box.clientWidth = 9999, show("AAA"))]));
"""
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    narrow, wide = json.loads(out.stdout)
    assert narrow == ["AAA BBB CCC LLL", "DDD EEE FFF GGG HHH III JJJ KKK", False]
    assert wide == ["AAA BBB CCC DDD EEE FFF GGG HHH III JJJ KKK LLL", "", True]
