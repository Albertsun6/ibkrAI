"""选股多图硬刷新初始化、多图默认收起右栏及窄屏 AI/右栏互斥回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


def test_picks_grid_reload_and_narrow_split_in_node():
    node = shutil.which("node")
    assert node, "需要 node"

    script = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }
function flush() { return new Promise((resolve) => setImmediate(resolve)); }

function classListFor(el) {
  return {
    add(c) { const a = el._cls; if (!a.includes(c)) a.push(c); },
    remove(c) { el._cls = el._cls.filter((x) => x !== c); },
    toggle(c, f) {
      const on = f == null ? !el._cls.includes(c) : !!f;
      if (on) this.add(c); else this.remove(c);
      return on;
    },
    contains(c) { return el._cls.includes(c); },
  };
}

function makeEl(id, tag) {
  const el = {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    isConnected: true,
    hidden: false,
    clientWidth: 900,
    clientHeight: 500,
    children: [],
    attrs: {},
    _cls: [],
    _l: {},
    style: { setProperty() {} },
    textContent: "",
    _html: "",
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(type, fn) { (this._l[type] = this._l[type] || []).push(fn); },
    removeEventListener(type, fn) { if (this._l[type]) this._l[type] = this._l[type].filter((f) => f !== fn); },
    closest() { return null; },
    matches() { return false; },
    focus() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
  el.classList = classListFor(el);
  Object.defineProperty(el, "innerHTML", {
    configurable: true,
    set(v) { this._html = String(v || ""); },
    get() { return this._html; },
  });
  return el;
}

const byId = {};
function reg(id, tag, w, h) {
  const el = makeEl(id, tag);
  if (w != null) el.clientWidth = w;
  if (h != null) el.clientHeight = h;
  byId[id] = el;
  return el;
}

const boot = reg("desk-boot", "SCRIPT");
boot.textContent = JSON.stringify({
  ok: true,
  groups: ["AI 产业链"],
  rows: [
    { symbol: "SNDK", name: "Sandisk", group: "AI 产业链" },
    { symbol: "ANT", name: "Anthropic", group: "AI 产业链" },
    { symbol: "CRWV", name: "CoreWeave", group: "AI 产业链" },
  ],
  watch: [],
});

reg("desk-tablewrap", "DIV");
const tbl = reg("desk-tbl", "TABLE");
tbl.appendChild(reg("desk-th", "THEAD"));
tbl.appendChild(reg("desk-tb", "TBODY"));
reg("desk-tabs", "DIV");
reg("gridview", "DIV");
const gridEl = reg("grid", "DIV");
const gLay = reg("g-lay", "BUTTON");
const btnGrid = reg("btn-grid", "BUTTON");
const detailEl = reg("detail", "ASIDE");
reg("splitD", "DIV");
reg("desk-detail-head", "DIV");
reg("desk-detail-facts", "DIV");
reg("desk-dtabs", "DIV");
reg("desk-detail-body", "DIV");
reg("desk-mini", "DIV", 320, 92);
reg("desk-ticket-slot", "DIV");
const sDetail = reg("s-detail", "ASIDE");
reg("s-split-d", "DIV");
reg("big-chart", "DIV", 600, 400);
reg("s-head", "DIV");
reg("s-tabs", "DIV");
reg("s-pane", "DIV");
reg("s-info", "DIV");
reg("s-periods", "DIV");
reg("b-panel", "DIV");
const aiMask = reg("ai-mask", "DIV");
aiMask.hidden = true;
reg("btn-ai", "BUTTON");

let resolveWatchlist;
const watchlistPromise = new Promise((r) => { resolveWatchlist = r; });
const stockFetches = [];
const gridCards = [];
let gchMap = {};

Object.defineProperty(gridEl, "innerHTML", {
  set(v) {
    this._html = String(v || "");
    gridCards.length = 0;
    gchMap = {};
    const matches = this._html.match(/id="gch-([A-Z0-9.]+)"/g) || [];
    matches.forEach((m) => {
      const sym = m.slice(8, -1);
      const cell = makeEl("", "DIV");
      cell.setAttribute("data-symbol", sym);
      gridCards.push(cell);
      gchMap["gch-" + sym] = makeEl("gch-" + sym, "DIV");
    });
  },
  get() { return this._html; }
});
gridEl.querySelector = (sel) => (sel === ".gc" ? (gridCards[0] || null) : null);

const ls = {
  "desk.view": JSON.stringify("grid"),
  "desk.gLay": "4",
  "desk.sideHidden": "false",
};
let hash = "#picks";
const docListeners = {};
const winListeners = {};

global.window = global;
global.innerWidth = 1440;
global.addEventListener = (t, fn) => { (winListeners[t] = winListeners[t] || []).push(fn); };
global.removeEventListener = (t, fn) => { if (winListeners[t]) winListeners[t] = winListeners[t].filter((x) => x !== fn); };
global.dispatchEvent = () => {};
global.Event = function (t) { this.type = t; };
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.cancelAnimationFrame = () => {};
global.setTimeout = () => 1;
global.clearTimeout = () => {};
global.setInterval = () => 1;
global.clearInterval = () => {};
global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
  setItem(k, v) { ls[k] = String(v); },
};
global.location = {
  get hash() { return hash; },
  set hash(v) { const s = String(v || ""); hash = s.startsWith("#") ? s : "#" + s; },
};
global.navigator = { sendBeacon() { return false; } };
global.fetch = (url) => {
  const u = String(url);
  if (u === "/api/watchlist") return watchlistPromise;
  if (u.indexOf("/api/stock/") >= 0) {
    stockFetches.push(u);
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({
        ok: true,
        quote: { last: 100, change_pct: 1.5 },
        chart: { view: "day", style: "candle", status: "ok", bars: [{ date: "2026-12-04", open: 99, high: 101, low: 98, close: 100, volume: 1000 }] }
      })
    });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, rows: [] }) });
};
global.document = {
  readyState: "loading",
  hidden: false,
  body: makeEl("body", "BODY"),
  documentElement: makeEl("html", "HTML"),
  head: makeEl("head", "HEAD"),
  addEventListener(type, fn) { (docListeners[type] = docListeners[type] || []).push(fn); },
  removeEventListener(type, fn) { if (docListeners[type]) docListeners[type] = docListeners[type].filter((x) => x !== fn); },
  createElement(tag) { return makeEl("", tag); },
  getElementById(id) { return gchMap[id] || byId[id] || null; },
  querySelector() { return null; },
  querySelectorAll(sel) {
    if (sel === "#grid .gc") return gridCards;
    return [];
  },
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.DESK_DETAIL_JS, "utf8"), { filename: "desk-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.LONGBRIDGE_JS, "utf8"), { filename: "desk-longbridge.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.GRID_JS, "utf8"), { filename: "desk-grid.js" });
vm.runInThisContext(fs.readFileSync(process.env.FOLLOW_JS, "utf8"), { filename: "desk-follow.js" });
vm.runInThisContext(fs.readFileSync(process.env.PICKS_DATA_JS, "utf8"), { filename: "desk-picks-data.js" });
const path = require("path");
const staticDir = path.dirname(process.env.DESK_JS);
vm.runInThisContext(fs.readFileSync(process.env.NAV_JS, "utf8"), { filename: "desk-nav.js" });
vm.runInThisContext(fs.readFileSync(path.join(staticDir, "desk-cmd.js"), "utf8"), { filename: "desk-cmd.js" });
vm.runInThisContext(fs.readFileSync(path.join(staticDir, "desk-stock-view.js"), "utf8"), { filename: "desk-stock-view.js" });
vm.runInThisContext(fs.readFileSync(process.env.DESK_JS, "utf8"), { filename: "desk.js" });

(async () => {
  (docListeners.DOMContentLoaded || []).forEach((fn) => fn());
  await flush();

  // Before /api/watchlist resolves, #grid has 0 cards
  if (gridCards.length !== 0) fail("watchlist 返回前不应该有卡片: " + gridCards.length);

  // 1) Multi-chart auto-collapses right detail drawer without mutating desk.sideHidden
  if (detailEl.classList.contains("on")) fail("多图模式初次进入不应展开右栏");
  if (ls["desk.sideHidden"] !== "false") fail("多图自动收起右栏不应改写 localStorage desk.sideHidden");

  // 2) Resolve /api/watchlist asynchronously -> #grid must populate immediately on hard reload!
  resolveWatchlist({
    ok: true,
    json: () => Promise.resolve({ ok: true, watchlist: { symbols: ["SNDK", "ANT", "CRWV"], rows: [] } })
  });
  await flush();
  await flush();
  await flush();

  if (gridCards.length !== 3) fail("硬刷新 watchlist 返回后未渲染多图卡片，实际: " + gridCards.length);
  if (gLay.textContent !== "4") fail("#g-lay 应为 4，实际: " + gLay.textContent);
  if (stockFetches.length !== 3) fail("硬刷新后应请求 3 只多图K线，实际: " + stockFetches.length);

  // 3) Repeated identical SSE snapshot must NOT trigger redundant renderGrid / chart fetches
  const countBeforeSnap = stockFetches.length;
  global.DeskPanel.onSnapshot({ watchlist: { symbols: ["SNDK", "ANT", "CRWV"], rows: [] } });
  await flush();
  if (stockFetches.length !== countBeforeSnap) fail("相同关注列表 SSE 推送不应触发重复重绘请求");

  // 4) Switch to list mode (#btn-grid click): right detail opens on wide screen (desk.sideHidden=false)
  (btnGrid._l.click || []).forEach((fn) => fn({ target: btnGrid }));
  await flush();
  if (!detailEl.classList.contains("on")) fail("切回列表模式后右栏应恢复展开");

  // 5) Narrow screen (<1280px) mutual exclusion between AI drawer and right detail drawer on #picks list
  global.innerWidth = 1120;
  global.DeskPanel.toggleAI(true);
  if (aiMask.hidden) fail("AI 抽屉未打开");
  if (detailEl.classList.contains("on")) fail("窄屏打开 AI 时列表右栏应自动互斥收起");
  if (ls["desk.sideHidden"] !== "false") fail("窄屏自动收起不应改写 desk.sideHidden");

  // Closing AI restores muted list detail drawer
  global.DeskPanel.toggleAI(false);
  if (!detailEl.classList.contains("on")) fail("关闭 AI 后原右栏应自动恢复");

  // Wide screen (>=1280px) allows AI + right detail simultaneously
  global.innerWidth = 1440;
  global.DeskPanel.toggleAI(true);
  if (!detailEl.classList.contains("on") || aiMask.hidden) fail("宽屏应允许右栏与 AI 抽屉并存");

  // 6) Narrow screen mutual exclusion on #stock/ANT
  global.DeskPanel.toggleAI(false);
  hash = "#stock/ANT";
  global.DeskPanel.sync();
  await flush();
  if (!sDetail.classList.contains("on")) fail("个股页默认应展开右栏");

  global.innerWidth = 1120;
  global.DeskPanel.toggleAI(true);
  if (sDetail.classList.contains("on")) fail("窄屏个股页打开 AI 时应互斥收起右栏");

  // Explicitly clicking right-side toggle reopens #s-detail and hides AI on narrow screen
  const sideBtn = makeEl("side-btn", "BUTTON");
  sideBtn.matches = () => true;
  (docListeners.click || []).forEach((fn) => fn({ target: { closest: (sel) => (sel === "[data-side]" ? sideBtn : null) } }));
  if (!sDetail.classList.contains("on") || !aiMask.hidden) {
    fail("窄屏手动展开个股右栏时应自动合上 AI 抽屉");
  }

  // 7) Floating AI dock (data-ai-layout="floating") does NOT collapse right detail on narrow viewport
  aiMask.setAttribute("data-ai-layout", "floating");
  global.innerWidth = 1120;
  global.DeskPanel.toggleAI(true);
  if (aiMask.hidden || !sDetail.classList.contains("on")) {
    fail("底部悬浮胶囊打开时不应在窄屏强行收起右侧个股详情/下单栏");
  }
  hash = "#picks";
  global.DeskPanel.sync();
  await flush();
  global.DeskPanel.toggleAI(true);
  if (aiMask.hidden || !detailEl.classList.contains("on")) {
    fail("底部悬浮胶囊打开时不应在窄屏强行收起列表右侧详情栏");
  }

  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""

    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "DESK_DETAIL_JS": str(WEB / "static" / "desk-detail.js"),
        "LONGBRIDGE_JS": str(WEB / "static" / "desk-longbridge.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
        "GRID_JS": str(WEB / "static" / "desk-grid.js"),
        "FOLLOW_JS": str(WEB / "static" / "desk-follow.js"),
        "PICKS_DATA_JS": str(WEB / "static" / "desk-picks-data.js"),
        "NAV_JS": str(WEB / "static" / "desk-nav.js"),
        "DESK_JS": str(WEB / "static" / "desk.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True
