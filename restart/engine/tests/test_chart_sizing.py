"""选股多图尺寸、紧凑微图比例、ResizeObserver 联动及网格行情卡片同步回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


def test_grid_load_chart_measures_live_container_without_hardcoded_box():
    grid_js = (WEB / "static" / "desk-grid.js").read_text(encoding="utf-8")
    render_grid = grid_js.split("function renderGrid", 1)[1].split("function renderScreener", 1)[0]
    assert "320" not in render_grid and "180" not in render_grid
    assert "ctx.loadChart(row.symbol, gridPeriod, $(pfx + row.symbol), listScope);" in render_grid
    assert "var layBtn = $(d.gridLayId);" in render_grid


def test_chart_sizing_and_resize_observers_in_node():
    node = shutil.which("node")
    assert node, "需要 node"

    script = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }
function flush() { return new Promise((resolve) => setImmediate(resolve)); }

const observers = [];
class FakeResizeObserver {
  constructor(cb) {
    this.cb = cb;
    this.targets = [];
    this.disconnected = false;
    observers.push(this);
  }
  observe(el) { this.targets.push(el); }
  disconnect() { this.disconnected = true; }
  trigger() { this.cb([{ target: this.targets[0] }]); }
}

function makeEl(id, tag) {
  return {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    isConnected: true,
    clientWidth: 0,
    clientHeight: 0,
    children: [],
    attrs: {},
    style: { setProperty() {} },
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, f) { const on = f == null ? !this._set.has(c) : !!f; if (on) this._set.add(c); else this._set.delete(c); },
      contains(c) { return this._set.has(c); }
    },
    textContent: "",
    _html: "",
    set innerHTML(v) { this._html = String(v || ""); },
    get innerHTML() { return this._html; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(type, fn) { (this._l = this._l || {})[type] = (this._l[type] || []).concat([fn]); },
    removeEventListener(type, fn) { if (this._l && this._l[type]) this._l[type] = this._l[type].filter((f) => f !== fn); },
    closest() { return null; },
    matches() { return false; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

const byId = {};
function reg(id, tag, w, h) {
  const el = makeEl(id, tag);
  if (w) el.clientWidth = w;
  if (h) el.clientHeight = h;
  byId[id] = el;
  return el;
}

const boot = reg("desk-boot", "SCRIPT");
boot.textContent = JSON.stringify({
  ok: true,
  groups: ["AI 产业链"],
  rows: [{ symbol: "AAPL", name: "苹果", group: "AI 产业链" }],
  watch: [],
});
reg("desk-tablewrap", "DIV");
const tbl = reg("desk-tbl", "TABLE");
tbl.appendChild(reg("desk-th", "THEAD"));
tbl.appendChild(reg("desk-tb", "TBODY"));
reg("gridview", "DIV");
const gridEl = reg("grid", "DIV");
const gLay = reg("g-lay", "BUTTON");
const bigChart = reg("big-chart", "DIV", 600, 400);
reg("s-info", "DIV");
reg("s-periods", "DIV");
reg("s-tabs", "DIV");
reg("s-pane", "DIV");

let gSpan = makeEl("", "SPAN");
let gCell = makeEl("", "DIV");
let gchEl = null;

const svgCalls = [];
const ls = {
  "desk.view": JSON.stringify("grid"),
  "desk.gLay": "4",
  "desk.gPeriod": JSON.stringify("day"),
};
let hash = "#picks";

global.window = global;
global.addEventListener = () => {};
global.removeEventListener = () => {};
global.__DESK_TEST = true;
global.ResizeObserver = FakeResizeObserver;
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.cancelAnimationFrame = () => {};
global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
  setItem(k, v) { ls[k] = String(v); },
};
global.location = {
  get hash() { return hash; },
  set hash(v) { const s = String(v || ""); hash = s.startsWith("#") ? s : "#" + s; },
};
global.navigator = { sendBeacon() { return false; } };
global.setTimeout = () => 1;
global.clearTimeout = () => {};
global.setInterval = () => 1;
global.clearInterval = () => {};
global.fetch = (url) => {
  if (String(url).indexOf("/api/stock/AAPL") >= 0) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({
        ok: true,
        quote: { last: 215.5, change_pct: 2.34 },
        chart: {
          view: "day",
          style: "candle",
          status: "ok",
          bars: [
            { date: "2026-12-03", open: 210, high: 214, low: 209, close: 213, volume: 10000 },
            { date: "2026-12-04", open: 213, high: 216, low: 212, close: 215.5, volume: 12000 }
          ]
        }
      })
    });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, rows: [] }) });
};
const docListeners = {};
const bodyEl = makeEl("body", "BODY");
global.document = {
  readyState: "loading",
  hidden: false,
  body: bodyEl,
  documentElement: makeEl("html", "HTML"),
  head: makeEl("head", "HEAD"),
  addEventListener(type, fn) { (docListeners[type] = docListeners[type] || []).push(fn); },
  removeEventListener(type, fn) { docListeners[type] = (docListeners[type] || []).filter((x) => x !== fn); },
  createElement(tag) { return makeEl("", tag); },
  getElementById(id) {
    if (id === "gch-AAPL") return gchEl;
    return byId[id] || null;
  },
  querySelector(sel) {
    if (sel === '#grid .gc[data-symbol="AAPL"] [data-gp]') return gSpan;
    if (sel === '#grid .gc[data-symbol="AAPL"]') return gCell;
    return null;
  },
  querySelectorAll(sel) {
    if (sel === "#grid .gc") return gCell ? [gCell] : [];
    return [];
  },
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
const origChartSvg = global.StockDetail.chartSvg;
global.StockDetail.chartSvg = function (bars, chart, i0, box) {
  svgCalls.push({ barsLen: bars.length, box: box ? { w: box.w, h: box.h } : null });
  return origChartSvg(bars, chart, i0, box);
};
vm.runInThisContext(fs.readFileSync(process.env.DESK_DETAIL_JS, "utf8"), { filename: "desk-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.GRID_JS, "utf8"), { filename: "desk-grid.js" });

// Override grid.innerHTML setter right before desk.js boots so gch-AAPL exists when loadChart runs
Object.defineProperty(gridEl, "innerHTML", {
  set(v) {
    this._html = String(v || "");
    if (this._html.indexOf('id="gch-AAPL"') >= 0) {
      gchEl = makeEl("gch-AAPL", "DIV");
      gchEl.clientWidth = 520;
      gchEl.clientHeight = 360;
      gCell = makeEl("", "DIV");
      gCell.setAttribute("data-symbol", "AAPL");
      gSpan = makeEl("", "SPAN");
    }
  },
  get() { return this._html; }
});

const path = require("path");
const staticDir = path.dirname(process.env.DESK_JS);
["desk-chart-config.js", "desk-picks-data.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js"].forEach((f) => {
  vm.runInThisContext(fs.readFileSync(path.join(staticDir, f), "utf8"), { filename: f });
});
vm.runInThisContext(fs.readFileSync(process.env.DESK_JS, "utf8"), { filename: "desk.js" });

(async () => {
  (docListeners.DOMContentLoaded || []).forEach((fn) => fn());
  await flush();
  await flush();
  await flush();

  // 1) Layout button syncs with persisted gridLay = 4
  if (gLay.textContent !== "4") fail("#g-lay 应同步为 4，实际 " + gLay.textContent);

  // 2) Initial grid loadChart measured real 520x360 container instead of hardcoded 320x180
  if (!svgCalls.length) fail("多图没有触发 chartSvg");
  const firstBox = svgCalls[0].box;
  if (!firstBox || firstBox.w !== 520 || firstBox.h !== 360) {
    fail("首次多图未使用真实容器尺寸 520x360: " + JSON.stringify(firstBox));
  }
  if (gchEl._html.indexOf('viewBox="0 0 520 360"') < 0) fail("多图 SVG viewBox 不匹配真实容器");

  // 3) Grid header quote updated immediately when /api/stock/AAPL returned quote
  if (gSpan.textContent.indexOf("215.50") < 0) fail("多图卡片报价未随行情同步: " + gSpan.textContent);

  // 4) Unchanged container size does NOT redundantly redraw on poll
  const beforePoll = svgCalls.length;
  const redrawnSame = global.DeskChart.redrawGridChart("AAPL");
  if (redrawnSame !== false || svgCalls.length !== beforePoll) fail("尺寸未变却发生了冗余重绘");

  // 5) ResizeObserver redraws when cell resizes to 680x360
  gchEl.clientWidth = 680;
  const gridObs = observers.find((o) => o.targets.indexOf(gchEl) >= 0);
  if (!gridObs) fail("未注册多图 ResizeObserver");
  gridObs.trigger();
  if (svgCalls.length !== beforePoll + 1 || svgCalls[svgCalls.length - 1].box.w !== 680) {
    fail("容器缩放后未按新宽度重绘: " + JSON.stringify(svgCalls[svgCalls.length - 1]));
  }

  // 6) Verify StockDetail.chartSvg compact (#desk-mini 92px) and medium (9-grid 190px) modes
  const sampleBars = [
    { date: "2026-12-03", time: "09:30", open: 100, high: 102, low: 99, close: 101, volume: 5000 },
    { date: "2026-12-04", time: "09:31", open: 101, high: 104, low: 100, close: 103, volume: 6000 }
  ];
  const miniSvg = origChartSvg(sampleBars, { view: "intraday", style: "line", prev_close: 100 }, 0, { w: 440, h: 92 });
  if (miniSvg.indexOf('viewBox="0 0 440 92"') < 0) fail("紧凑微图 viewBox 高度未按 92 渲染");
  if (miniSvg.indexOf("sd-vol-") >= 0) fail("92px 紧凑微图不应强塞成交量副图");
  if (miniSvg.indexOf("sd-price") < 0 || miniSvg.indexOf("sd-last-pill") < 0) fail("紧凑微图缺少价格曲线或最新价药丸");

  const grid9Svg = origChartSvg(sampleBars, { view: "day", style: "candle" }, 0, { w: 360, h: 190 });
  if (grid9Svg.indexOf('viewBox="0 0 360 190"') < 0) fail("9 宫格中等卡片 viewBox 高度不是 190");
  if (grid9Svg.indexOf("sd-vol-") < 0 || grid9Svg.indexOf("sd-up") < 0) fail("中等高度卡片缺少 K 线或成交量");

  const bigSvg = origChartSvg(sampleBars, { view: "day", style: "candle" }, 0, { w: 960, h: 520 });
  if (bigSvg.indexOf('viewBox="0 0 960 520"') < 0) fail("大图 960x520 viewBox 被破坏");

  // 7) Verify #big-chart ResizeObserver, SSE push uses latest live width (not stale 600), and cleanup disconnects observer
  let chartObj = null;
  const scoped = {
    chart(c) { chartObj = c; },
    track() {},
    timeout() { return { clear() {} }; }
  };
  global.DeskChart.loadChart("AAPL", "day", bigChart, scoped);
  await flush();
  await flush();
  bigChart.clientWidth = 900;
  const bigObs = observers.find((o) => o.targets.indexOf(bigChart) >= 0);
  if (!bigObs) fail("#big-chart 未注册 ResizeObserver");
  bigObs.trigger();
  global.DeskChart.paintPushedChart({
    symbol: "AAPL",
    chart_view: "day",
    chart: { view: "day", style: "candle", status: "ok", bars: sampleBars }
  }, "day");
  if (bigChart._html.indexOf('viewBox="0 0 900 400"') < 0) {
    fail("SSE 推送回退到了旧宽度而不是 900x400: " + bigChart._html.slice(0, 120));
  }
  chartObj.destroy();
  if (!bigObs.disconnected) fail("页面销毁时未断开 ResizeObserver");

  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""

    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "DESK_DETAIL_JS": str(WEB / "static" / "desk-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
        "GRID_JS": str(WEB / "static" / "desk-grid.js"),
        "DESK_JS": str(WEB / "static" / "desk.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True
