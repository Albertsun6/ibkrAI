"""持仓与选股页面配置化统一及持仓多图宫格回归测试。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.table_config import DESK_WORKBENCH_PROFILES
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


def test_desk_tables_api_exposes_unified_workbench_profiles(engine):
    engine.start()
    client = TestClient(create_app(engine))
    resp = client.get("/api/desk-tables")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    profiles = body.get("profiles")
    assert isinstance(profiles, dict)
    assert set(profiles.keys()) == {"positions", "picks"}
    assert profiles["positions"]["multi_chart"] is True
    assert profiles["picks"]["multi_chart"] is True
    assert profiles["positions"]["right_detail"] is True
    assert profiles["picks"]["right_detail"] is True
    assert profiles["positions"]["overview"] is True
    assert profiles["picks"]["overview"] is False
    assert profiles["positions"]["total_row"] is True
    assert profiles["picks"]["total_row"] is False
    assert profiles["positions"]["group_by_underlying"] is True
    assert profiles["picks"]["group_by_underlying"] is False
    assert profiles["positions"]["screener_entry"] is False
    assert profiles["picks"]["screener_entry"] is True
    assert tuple(profiles["positions"]["default_columns"]) == DESK_WORKBENCH_PROFILES["positions"]["default_columns"]
    assert tuple(profiles["picks"]["default_columns"]) == DESK_WORKBENCH_PROFILES["picks"]["default_columns"]


def test_positions_and_picks_unified_field_catalog_and_positions_multichart():
    node = shutil.which("node")
    assert node
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert "/static/desk-workbench.js?v={{ asset_v() }}" in html
    assert 'id="books-grid-btn"' in html
    assert 'id="books-gridview"' in html
    assert 'id="books-grid"' in html

    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const ls = {};
const nodes = {};
const mounted = [];
const chartLoads = [];
const chartRedraws = [];
const stoppedCharts = [];
let hash = "#positions";
let timers = [];
let nextTid = 1;

function makeClassList(node) {
  const set = new Set();
  return {
    add(...a) { a.forEach((x) => set.add(x)); node.className = Array.from(set).join(" "); },
    remove(...a) { a.forEach((x) => set.delete(x)); node.className = Array.from(set).join(" "); },
    contains(x) { return set.has(x); },
    toggle(x, f) {
      if (f === undefined) { if (set.has(x)) set.delete(x); else set.add(x); }
      else if (f) set.add(x);
      else set.delete(x);
      node.className = Array.from(set).join(" ");
    }
  };
}

function makeNode(id, tag) {
  const listeners = {};
  const attrs = {};
  const node = {
    id: id || "",
    tagName: tag || "DIV",
    value: "",
    textContent: "",
    hidden: false,
    className: "",
    style: {
      setProperty(k, v) { this[k] = String(v); },
      getPropertyValue(k) { return this[k] || ""; }
    },
    attrs,
    listeners,
    _inner: "",
    _gcCards: [],
    get innerHTML() { return this._inner; },
    set innerHTML(v) {
      this._inner = String(v);
      if (this.id === "books-grid") {
        this._gcCards = [];
        const re = /<div class="gc([^"]*)" data-symbol="([^"]+)" data-i="(\d+)"/g;
        let m;
        while ((m = re.exec(this._inner)) !== null) {
          const sym = m[2];
          const gpSpan = { textContent: "", className: "" };
          const gchNode = makeNode("bgch-" + sym, "DIV");
          const card = {
            _sym: sym,
            _idx: m[3],
            classList: makeClassList({}),
            getAttribute(k) { return k === "data-symbol" ? sym : (k === "data-i" ? m[3] : null); },
            querySelector(sel) { return sel === "[data-gp]" ? gpSpan : (sel === ".gch" ? gchNode : null); },
            _gpSpan: gpSpan,
            _gchNode: gchNode
          };
          if (m[1].indexOf("sel") >= 0) card.classList.add("sel");
          this._gcCards.push(card);
        }
      }
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
    appendChild(child) { child.parentNode = this; if (child.id) nodes[child.id] = child; return child; },
    getBoundingClientRect() { return { left: 100, top: 60, bottom: 84, right: 160, width: 60, height: 24 }; },
    querySelectorAll(sel) {
      if (this.id === "books-grid" && sel === ".gc") return this._gcCards;
      if (this.id === "books-grid" && sel === ".gch") return this._gcCards.map((c) => c._gchNode);
      return [];
    },
    querySelector(sel) {
      if (this.id === "books-grid") {
        const m = sel.match(/data-symbol="([^"]+)"/);
        if (m) {
          const hit = this._gcCards.find((c) => c._sym === m[1]);
          return hit ? hit._gchNode : null;
        }
      }
      return null;
    },
    contains() { return true; }
  };
  node.classList = makeClassList(node);
  if (id) nodes[id] = node;
  return node;
}

const samplePositions = [
  { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120, cost_amount: 12000, market_price: 135, market_value: 13500, unrealized_pnl: 1500, unrealized_pnl_pct: 0.125, daily_pnl: 250, weight_pct: 0.5, display_name: "英伟达", currency: "USD" },
  { symbol: "NVDA", sec_type: "OPT", expiry: "20261218", strike: 140, right: "C", multiplier: 100, days_to_expiry: 14, qty: 2, avg_cost: 300, cost_amount: 600, market_price: 4.0, market_value: 800, unrealized_pnl: 200, unrealized_pnl_pct: 0.333, daily_pnl: 40, weight_pct: 0.05, display_name: "NVDA Call", currency: "USD" },
  { symbol: "TSLA", sec_type: "OPT", expiry: "20261218", strike: 300, right: "P", multiplier: 100, days_to_expiry: 14, qty: 1, avg_cost: 500, cost_amount: 500, market_price: 6.0, market_value: 600, unrealized_pnl: 100, unrealized_pnl_pct: 0.2, daily_pnl: 20, weight_pct: 0.04, display_name: "TSLA Put", currency: "USD" },
  { symbol: "AAPL", sec_type: "STK", qty: 50, avg_cost: 200, cost_amount: 10000, market_price: 210, market_value: 10500, unrealized_pnl: 500, unrealized_pnl_pct: 0.05, daily_pnl: -30, weight_pct: 0.41, display_name: "苹果", currency: "USD" }
];

makeNode("list-rows-positions", "SCRIPT").textContent = JSON.stringify(samplePositions);
makeNode("books-pnl-json", "SCRIPT").textContent = JSON.stringify({ net_liquidation: 30000, daily: 280, daily_pct: 0.01, unrealized: 2300, realized: 0, excess_liquidity: 15000, cushion: 0.5 });
makeNode("desk-boot", "SCRIPT").textContent = JSON.stringify({ rows: [{ symbol: "TSLA", name: "特斯拉", group: "AI" }], catalog: [] });
[
  "vBooks", "books-top-slot", "books-title", "books-tabs", "books-q", "pos-overview",
  "books-cols", "books-csv", "books-grid-btn", "books-side-btn", "books-side",
  "books-detail-slot", "books-split", "books-wrap", "books-tbl", "books-th", "books-tb",
  "books-gridview", "books-grid", "bg-periods", "bg-ctools", "bg-src", "bg-lay",
  "bg-prev", "bg-page", "bg-next"
].forEach((id) => makeNode(id, "DIV"));

const body = makeNode("", "BODY");
const win = {
  location: { get hash() { return hash; }, set hash(v) { hash = v.startsWith("#") ? v : "#" + v; } },
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: makeClassList({}) },
    body,
    getElementById(id) { return nodes[id] || null; },
    createElement(tag) { return makeNode("", tag.toUpperCase()); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {}
  },
  navigator: {},
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, tables: {}, rows: [] }); } }); },
  setTimeout(fn) { const id = nextTid++; timers.push({ id, fn }); return id; },
  clearTimeout(id) { timers = timers.filter((t) => t.id !== id); },
  setInterval() { return 1; },
  clearInterval() {},
  requestAnimationFrame(fn) { fn(); },
  addEventListener() {},
  removeEventListener() {},
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); }
  },
  DeskChart: {
    loadChart(sym, period, el) { chartLoads.push({ sym, period, elId: el && el.id }); },
    redrawGridChart(sym, force, q) { chartRedraws.push({ sym, last: q && q.last }); },
    stopChartRequest(el) { stoppedCharts.push(el && el.id); },
    mountGridChartChrome() {}
  },
  DeskPanel: {
    isWatched() { return false; },
    isFollowed() { return false; },
    getPositions() { return samplePositions; },
    logoHtml(row) { return '<span class="lg">' + row.symbol[0] + "</span>"; },
    loadChart(sym, period, el) { chartLoads.push({ sym, period, elId: el && el.id }); },
    mountSharedDetail(sym) { mounted.push(sym); },
    restoreSharedDetail() { mounted.push("RESTORED"); }
  }
};
win.window = win;
vm.createContext(win);

const staticDir = process.argv[1];
[
  "page-lifecycle.js",
  "desk-core.js",
  "desk-table.js",
  "desk-workbench.js",
  "desk-chart-config.js",
  "desk-grid.js",
  "desk-picks-data.js",
  "desk-books-orders.js",
  "desk-books.js"
].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win, { filename: f });
});

const WB = win.DeskWorkbench;
const DT = win.DeskTable;
const DB = win.DeskBooks;
const PD = win.DeskPicksData;

// 1) Unified page config & bidirectional field catalog
assert.strictEqual(DB.pageConfig.pageId, "positions");
assert.strictEqual(WB.PAGE_CONFIGS.picks.pageId, "picks");
assert.strictEqual(DB.pageConfig.features.multiChart, true);
assert.strictEqual(WB.PAGE_CONFIGS.picks.features.multiChart, true);

const posKeys = DB.posSchema.columns.map((c) => c.k);
["ytd", "r5", "pb", "dy", "industry", "ceo", "turn", "iv"].forEach((k) => {
  assert(posKeys.indexOf(k) >= 0, "POS_SCHEMA missing unified field: " + k);
});
const pickKeys = PD.COLS.map((c) => c.k);
["pos_qty", "pos_mv", "pos_pnl", "pos_pnl_pct"].forEach((k) => {
  assert(pickKeys.indexOf(k) >= 0, "PICKS COLS missing holding field: " + k);
});
assert.strictEqual(PD.PICKS_SCHEMA.presets[0].columns.length, 8);
// Verify picks holding column computes aggregated NVDA holding (100 STK shares, $14,300 MV, +$1,700 PnL)
const nvdaRow = { symbol: "NVDA", name: "英伟达" };
assert.strictEqual(PD.cellText(nvdaRow, { k: "pos_qty" }, {}, {}), "100");
assert.strictEqual(PD.cellText(nvdaRow, { k: "pos_mv" }, {}, {}), "14,300.00");
assert.strictEqual(PD.cellText(nvdaRow, { k: "pos_pnl" }, {}, {}), "+1,700.00");

// 2) Open #positions in list mode: right detail opens, multi-chart button visible
DB.open("positions");
assert.strictEqual(nodes["books-grid-btn"].hidden, false);
assert.strictEqual(nodes["books-side"].hidden, false);
assert.strictEqual(nodes["books-gridview"].classList.contains("on"), false);

// 3) Click #books-grid-btn -> enter multi-chart mode!
//    - Deduplicates NVDA STK+OPT into 1 card, keeps option-only TSLA (using boot name 特斯拉) and AAPL => 3 cards
//    - Auto-collapses right detail without breaking list-mode restore
(nodes["books-grid-btn"].listeners.click || []).forEach((fn) => fn({}));
assert.strictEqual(nodes["books-grid-btn"].getAttribute("data-tip"), "列表");
assert.strictEqual(DB.isGridOn(), true);
assert.strictEqual(nodes["books-gridview"].classList.contains("on"), true);
assert.strictEqual(nodes["books-wrap"].classList.contains("off"), true);
assert.strictEqual(nodes["books-side"].hidden, true, "entering multi-chart should auto-collapse right detail");
assert.strictEqual(nodes["books-grid"]._gcCards.length, 3, "expected 3 deduplicated underlying cards (NVDA, AAPL, TSLA)");
assert(nodes["books-grid"].innerHTML.indexOf("特斯拉") >= 0, "option-only TSLA should resolve stock name 特斯拉");
assert.strictEqual(chartLoads.length, 3);
assert(chartLoads.every((c) => c.elId.startsWith("bgch-")), "positions grid charts must use bgch- prefix");

// 4) Repeated SSE snapshot with unchanged symbols MUST NOT reload charts
const loadsBeforeSnap = chartLoads.length;
DB.apply({ positions: samplePositions, pnl: { net_liquidation: 30100 } });
assert.strictEqual(chartLoads.length, loadsBeforeSnap, "SSE snapshot with unchanged symbols must not reload charts");

// 5) Live quote ticks update card price & redraw grid chart in-place
DB.onQuotes({ rows: [{ symbol: "NVDA", last: 136.25, pct: 1.85 }], session: { kind: "rth" } });
const nvdaCard = nodes["books-grid"]._gcCards.find((c) => c._sym === "NVDA");
assert.strictEqual(nvdaCard._gpSpan.textContent, "136.25 (+1.85%)");
assert(chartRedraws.some((r) => r.sym === "NVDA" && r.last === 136.25), "expected redrawGridChart on live quote");

// 6) Cycle layout 9 -> 1 -> 2 -> 4
(nodes["bg-lay"].listeners.click || []).forEach((fn) => fn({}));
assert.strictEqual(nodes["bg-lay"].textContent, "1");
assert.strictEqual(nodes["books-grid"]._gcCards.length, 1);
assert.strictEqual(nodes["bg-page"].textContent, "1/3");
(nodes["bg-next"].listeners.click || []).forEach((fn) => fn({}));
assert.strictEqual(nodes["bg-page"].textContent, "2/3");

// 7) Single click .gc expands right detail; double click navigates to #stock/<SYM>
const firstCard = nodes["books-grid"]._gcCards[0];
const firstSym = firstCard._sym;
(nodes["books-grid"].listeners.click || []).forEach((fn) => fn({
  detail: 1,
  target: { closest(sel) { return sel === ".gc" ? firstCard : null; } }
}));
timers.slice().forEach((t) => t.fn());
assert.strictEqual(nodes["books-side"].hidden, false, "clicking grid card should open right detail");
assert.strictEqual(mounted[mounted.length - 1], firstSym);

(nodes["books-grid"].listeners.dblclick || []).forEach((fn) => fn({
  target: { closest(sel) { return sel === ".gc" ? firstCard : null; } }
}));
assert.strictEqual(hash, "#stock/" + firstSym);

// 8) Switch to #orders -> hides multi-chart button & turns off grid without overwriting desk.pos.view
DB.open("orders");
assert.strictEqual(nodes["books-grid-btn"].hidden, true);
assert.strictEqual(nodes["books-gridview"].classList.contains("on"), false);
assert.strictEqual(nodes["books-wrap"].classList.contains("off"), false);
assert.strictEqual(JSON.parse(ls["desk.pos.view"]), "grid", "opening orders must not overwrite saved positions view mode");

// 9) Return to #positions and toggle back to list mode -> restores right detail
DB.open("positions");
assert.strictEqual(nodes["books-gridview"].classList.contains("on"), true);
(nodes["books-grid-btn"].listeners.click || []).forEach((fn) => fn({}));
assert.strictEqual(DB.isGridOn(), false);
assert.strictEqual(nodes["books-gridview"].classList.contains("on"), false);
assert.strictEqual(nodes["books-side"].hidden, false, "returning to list mode should restore right detail");

console.log("UNIFIED_WORKBENCH_OK");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "UNIFIED_WORKBENCH_OK" in proc.stdout


def test_triad_review_round1_regressions():
    """针对 triad_review Round 1 发现的 F1-F11 补齐回归锁定。"""
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const staticDir = process.argv[1];

// F1: desk-workbench.js 缺失时，期权+正股同持点击期权平仓必须保留完整 OPT 合约而非退化为 STK
{
  const nodes = {};
  const opened = [];
  function mk(id) {
    if (!nodes[id]) nodes[id] = { id, textContent: "", innerHTML: "", value: "", hidden: false, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } }, addEventListener() {}, setAttribute() {}, getAttribute() { return null; } };
    return nodes[id];
  }
  const pos = [
    { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120, market_price: 135, market_value: 13500, unrealized_pnl: 1500 },
    { symbol: "NVDA", sec_type: "OPT", expiry: "20261218", strike: 140, right: "C", multiplier: 100, qty: 2, avg_cost: 300, market_price: 4, market_value: 800, unrealized_pnl: 200 }
  ];
  mk("list-rows-positions").textContent = JSON.stringify(pos);
  const w = {
    document: { readyState: "complete", getElementById: (id) => nodes[id] || null, addEventListener() {} },
    localStorage: { getItem() { return null; }, setItem() {} },
    OrderHub: { openGlobalDrawer(spec) { opened.push(spec); } },
    addEventListener() {}
  };
  w.window = w;
  vm.createContext(w);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "desk-books.js"), "utf8"), w, { filename: "desk-books.js" });
  w.DeskBooks.openDrawer({ symbol: "NVDA", secType: "OPT", expiry: "20261218", strike: 140, right: "C", action: "close" });
  assert.strictEqual(opened.length, 1);
  assert.strictEqual(opened[0].secType, "OPT");
  assert.strictEqual(opened[0].expiry, "20261218");
  assert.strictEqual(opened[0].strike, 140);
  assert.strictEqual(opened[0].right, "C");
  assert.strictEqual(opened[0].position.qty, 2);
}

// F2 + F6 + F11: 混合多空逐腿绝对成本收益率、旧持久化列配置升级不暴露新增 defaultHidden 列、远端 profiles 驱动配置生效
{
  const ls = {};
  const w = {
    document: { readyState: "complete", getElementById() { return null; }, addEventListener() {} },
    localStorage: { getItem(k) { return ls[k] ?? null; }, setItem(k, v) { ls[k] = String(v); } },
    fetch() { return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, tables: {}, profiles: {} }) }); },
    setTimeout() { return 1; },
    clearTimeout() {}
  };
  w.window = w;
  vm.createContext(w);
  ["desk-core.js", "desk-table.js", "desk-workbench.js", "desk-picks-data.js"].forEach((f) => {
    vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), w, { filename: f });
  });
  // F2: +1000 long & -900 short, total PnL +95 => +95 / 1900 = +5.00%
  const mixed = [
    { symbol: "NVDA", sec_type: "STK", qty: 10, cost_amount: 1000, market_value: 1050, unrealized_pnl: 50 },
    { symbol: "NVDA", sec_type: "OPT", qty: -1, cost_amount: -900, market_value: -855, unrealized_pnl: 45 }
  ];
  assert.strictEqual(w.DeskWorkbench.evalHoldingForPick("NVDA", "pos_pnl_pct", mixed).text, "+5.00%");
  const equalOpp = [
    { symbol: "NVDA", sec_type: "STK", qty: 10, cost_amount: 1000, market_value: 1050, unrealized_pnl: 50 },
    { symbol: "NVDA", sec_type: "OPT", qty: -1, cost_amount: -1000, market_value: -955, unrealized_pnl: 45 }
  ];
  assert.strictEqual(w.DeskWorkbench.evalHoldingForPick("NVDA", "pos_pnl_pct", equalOpp).text, "+4.75%");

  // F6: legacy saved order+hidden without new pos_* keys must keep pos_* hidden on upgrade
  const oldPicksOrder = w.DeskPicksData.COLS.filter((c) => !c.k.startsWith("pos_")).map((c) => c.k);
  const oldPicksHidden = oldPicksOrder.filter((k) => ["code", "name", "last", "pct", "chg", "vol", "cap"].indexOf(k) < 0);
  ls["desk.table.v1.picks"] = JSON.stringify({ order: oldPicksOrder, hidden: oldPicksHidden, widths: {}, preset: "standard" });
  w.DeskTable.register("picks", w.DeskPicksData.PICKS_SCHEMA);
  const migrated = w.DeskTable.getState("picks", w.DeskPicksData.PICKS_SCHEMA);
  ["pos_qty", "pos_mv", "pos_pnl", "pos_pnl_pct"].forEach((k) => {
    assert(migrated.hidden.indexOf(k) >= 0, "F6 failed: new defaultHidden column exposed after upgrade: " + k);
  });

  // F11: applyRemoteProfiles updates PAGE_CONFIGS & standard preset columns
  let synced = false;
  w.DeskBooks = { syncProfile() { synced = true; } };
  const fakeSchemas = { positions: { columns: [{ k: "symbol" }, { k: "name" }, { k: "mv" }], presets: [{ id: "standard", columns: ["symbol", "name", "mv"] }] } };
  let rebuilt = "";
  w.DeskWorkbench.applyRemoteProfiles(
    { positions: { multi_chart: false, default_columns: ["symbol", "mv"] } },
    fakeSchemas,
    { rebuildDefault(pid) { rebuilt = pid; } }
  );
  assert.strictEqual(w.DeskWorkbench.PAGE_CONFIGS.positions.features.multiChart, false);
  assert.deepStrictEqual(fakeSchemas.positions.presets[0].columns, ["symbol", "mv"]);
  assert.strictEqual(rebuilt, "positions");
  assert.strictEqual(synced, true);
}

// F3 + F4 + F7 + F8 + F10: 41 标的订阅优先级、图表子作用域零泄漏、扩容自定义格换位、来源切分段同步表体、总页数原地刷新
{
  const ls = {};
  const nodes = {};
  const sentSubs = [];
  let chartLoadCount = 0;
  function mkCls(n) {
    const s = new Set();
    return {
      add(...a) { a.forEach((x) => s.add(x)); n.className = Array.from(s).join(" "); },
      remove(...a) { a.forEach((x) => s.delete(x)); n.className = Array.from(s).join(" "); },
      contains(x) { return s.has(x); },
      toggle(x, f) { if (f === undefined) { if (s.has(x)) s.delete(x); else s.add(x); } else if (f) s.add(x); else s.delete(x); n.className = Array.from(s).join(" "); }
    };
  }
  function mk(id) {
    if (!nodes[id]) {
      const n = {
        id, textContent: "", innerHTML: "", value: "", hidden: false, className: "",
        style: { setProperty() {} }, listeners: {}, attrs: {},
        addEventListener(k, fn) { (this.listeners[k] = this.listeners[k] || []).push(fn); },
        setAttribute(k, v) { this.attrs[k] = String(v); },
        getAttribute(k) { return this.attrs[k] || null; },
        removeAttribute(k) { delete this.attrs[k]; },
        appendChild(c) { if (c.id) nodes[c.id] = c; return c; },
        getBoundingClientRect() { return { left: 0, top: 0, bottom: 20, right: 60, width: 60, height: 20 }; },
        querySelectorAll() { return []; },
        contains() { return true; }
      };
      n.classList = mkCls(n);
      nodes[id] = n;
    }
    return nodes[id];
  }
  const pos41 = [];
  for (let i = 1; i <= 41; i++) {
    pos41.push({ symbol: "SYM" + String(i).padStart(2, "0"), sec_type: "STK", qty: 10, avg_cost: 10, market_price: 10, market_value: 1000 - i, unrealized_pnl: 10, display_name: "股票" + i });
  }
  pos41.push({ symbol: "OPT1", sec_type: "OPT", expiry: "20261218", strike: 50, right: "C", multiplier: 100, qty: 1, avg_cost: 100, market_price: 2, market_value: 200, unrealized_pnl: 10, display_name: "期权1" });
  mk("list-rows-positions").textContent = JSON.stringify(pos41);
  mk("books-pnl-json").textContent = JSON.stringify({ net_liquidation: 50000 });
  [
    "vBooks", "books-top-slot", "books-title", "books-tabs", "books-q", "pos-overview",
    "books-cols", "books-csv", "books-grid-btn", "books-side-btn", "books-side",
    "books-detail-slot", "books-split", "books-wrap", "books-tbl", "books-th", "books-tb",
    "books-gridview", "books-grid", "bg-periods", "bg-ctools", "bg-src", "bg-lay",
    "bg-prev", "bg-page", "bg-next"
  ].forEach(mk);

  const w = {
    document: { readyState: "complete", hidden: false, body: mk("body"), documentElement: { classList: mkCls({}) }, getElementById: (id) => nodes[id] || null, createElement: () => mk("tmp_" + Math.random()), addEventListener() {} },
    localStorage: { getItem(k) { return ls[k] ?? null; }, setItem(k, v) { ls[k] = String(v); } },
    navigator: {},
    fetch() { return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, tables: {}, rows: [] }) }); },
    setTimeout() { return 1; }, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {},
    requestAnimationFrame(fn) { fn(); }, addEventListener() {}, removeEventListener() {},
    AbortController: class { constructor() { this.signal = {}; } abort() {} },
    __PANEL_LIVE: { isWsReady: () => true, syncView(p) { sentSubs.push(p.desk.symbols.slice()); return true; } },
    DeskChart: {
      loadChart(sym, p, el, sc) { chartLoadCount += 1; if (sc && sc.chart) sc.chart(() => {}); },
      redrawGridChart() {}, stopChartRequest() {}, mountGridChartChrome() {}
    },
    DeskPanel: { isWatched: () => false, isFollowed: () => false, logoHtml: () => "", loadChart(sym, p, el, sc) { chartLoadCount += 1; if (sc && sc.chart) sc.chart(() => {}); }, mountSharedDetail() {}, restoreSharedDetail() {} }
  };
  w.window = w;
  vm.createContext(w);
  ["page-lifecycle.js", "desk-core.js", "desk-table.js", "desk-workbench.js", "desk-chart-config.js", "desk-grid.js", "desk-books-orders.js", "desk-books.js"].forEach((f) => {
    vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), w, { filename: f });
  });

  w.DeskBooks.open("positions");
  // Enter grid mode, switch to 1-chart layout, step to page 41 (SYM41)
  (nodes["books-grid-btn"].listeners.click || []).forEach((fn) => fn({}));
  (nodes["bg-lay"].listeners.click || []).forEach((fn) => fn({})); // 9 -> 1
  for (let i = 0; i < 40; i++) (nodes["bg-next"].listeners.click || []).forEach((fn) => fn({}));
  const latestSub = sentSubs[sentSubs.length - 1] || [];
  assert(latestSub.indexOf("SYM41") >= 0, "F3 failed: 41st symbol visible in grid missing from subscription: " + JSON.stringify(latestSub));
  assert(latestSub.length <= 40, "F3 failed: subscription cap exceeded");

  // F4: After 10+ layout switches, desk-positions-grid scope holds <= current layout count and 0 in page scope
  for (let i = 0; i < 10; i++) (nodes["bg-lay"].listeners.click || []).forEach((fn) => fn({}));
  const scopesInGrid = w.PageLifecycle.stats().scopes;
  assert((scopesInGrid["desk-positions-grid"] && scopesInGrid["desk-positions-grid"].charts) <= 9, "F4 failed: leaked chart cleanups in grid scope: " + JSON.stringify(scopesInGrid));
  assert.strictEqual((scopesInGrid["desk-positions"] && scopesInGrid["desk-positions"].charts) || 0, 0, "F4 failed: leaked chart cleanups into page scope: " + JSON.stringify(scopesInGrid));

  // F10: In 1-chart layout page 1, adding a 43rd position updates bg-page total without reloading chart
  while (nodes["bg-lay"].textContent !== "1") (nodes["bg-lay"].listeners.click || []).forEach((fn) => fn({}));
  for (let i = 0; i < 45; i++) (nodes["bg-prev"].listeners.click || []).forEach((fn) => fn({}));
  assert.strictEqual(nodes["bg-page"].textContent, "1/42");
  const loadsBeforeAdd = chartLoadCount;
  w.DeskBooks.apply({ positions: pos41.concat([{ symbol: "NEW99", sec_type: "STK", qty: 5, avg_cost: 10, market_price: 10, market_value: 50, unrealized_pnl: 0 }]), pnl: { net_liquidation: 50000 } });
  assert.strictEqual(nodes["bg-page"].textContent, "1/43", "F10 failed: total pages did not update on snapshot");
  assert.strictEqual(chartLoadCount, loadsBeforeAdd, "F10 failed: page-1 chart reloaded unnecessarily");

  // F8: Switching source to "option" then returning to list immediately filters books-tb to options only
  (nodes["bg-src"].listeners.click || []).forEach((fn) => fn({}));
  const gMenu = nodes["g-menu"];
  assert(gMenu && gMenu._onPickSrc, "expected #g-menu source handler");
  gMenu._onPickSrc("option");
  (nodes["books-grid-btn"].listeners.click || []).forEach((fn) => fn({}));
  assert.strictEqual(w.PageLifecycle.stats().scopes["desk-positions-grid"], undefined, "F4 failed: grid scope not closed on return to list");
  assert(nodes["books-tb"].innerHTML.indexOf("OPT1") >= 0 && nodes["books-tb"].innerHTML.indexOf("SYM01") < 0, "F8 failed: table body not synced to option segment on return");

  // F7: Single-chart custom -> expand to 2-chart -> replaceGridCell slot 1 with slot 0 symbol must not produce null
  const customSt = {
    dom: w.DeskWorkbench.PAGE_CONFIGS.positions.dom,
    storage: w.DeskWorkbench.PAGE_CONFIGS.positions.storage,
    allowExternalCustom: true,
    _src: "custom", _cells: ["SYM01"], _lay: 2, _page: 0,
    getGridSrc() { return this._src; }, setGridSrc(v) { this._src = v; },
    getGridCells() { return this._cells; }, setGridCells(v) { this._cells = v; },
    getGridLay() { return this._lay; }, getGridPage() { return this._page; }, setGridPage(v) { this._page = v; },
    getGroup() { return "all"; }, getRows() { return [{ symbol: "SYM01", name: "S1" }, { symbol: "SYM02", name: "S2" }]; },
    visibleRows() { return this.getRows(); }, saveJSON() {}, renderGrid() {}
  };
  w.DeskGrid.replaceGridCell(1, "SYM01", customSt);
  assert.deepStrictEqual(customSt._cells, ["SYM02", "SYM01"], "F7 failed: expanded custom slot swap produced bad cells: " + JSON.stringify(customSt._cells));
}

console.log("TRIAD_R1_REGRESSIONS_OK");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "TRIAD_R1_REGRESSIONS_OK" in proc.stdout

