"""个股页布局：右栏默认展开、区块顺序、开高低收、估值页签、空表留 --、深度「展开」隐藏。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "desk-screener-data.js").read_text(encoding="utf-8")
NAV_JS = (WEB / "static" / "desk-nav.js").read_text(encoding="utf-8")
STOCK_VIEW_JS = (WEB / "static" / "desk-stock-view.js").read_text(encoding="utf-8")
CHART_JS = (WEB / "static" / "desk-chart.js").read_text(encoding="utf-8")
ANALYSIS_JS = (WEB / "static" / "desk-analysis.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
TICKET = (WEB / "static" / "order-ticket.js").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


def test_stock_page_shares_global_inspector_side_state():
    assert 'loadJSON("desk.sideHidden", false)' in JS
    chrome = _slice(NAV_JS, "function syncChrome", "function handleDocumentClick")
    assert "setStockSideHidden(false)" not in chrome
    side = _slice(STOCK_VIEW_JS, "function fillStockSide", "function renderStock")
    assert "getStockSideHidden" in side
    toggle = _slice(JS, "function toggleSide", "function tipGap")
    assert "setInspHidden" in toggle
    shown = _slice(JS, "function sideShown", "function syncSide")
    assert "inspHidden()" in shown


def test_stock_side_order_is_price_then_ticket_then_quote_grid():
    side = _slice(STOCK_VIEW_JS, "function fillStockSide", "function renderStock")
    assert side.index('class="px') < side.index('id="s-ticket"') < side.index('id="s-detail-facts"')
    assert "data-compact" not in side
    assert "DeskLongbridge.factsHtml" in side
    assert "dataset.compact" not in TICKET
    assert 'data-o="submit"' in TICKET
    assert "#307EF2" in (WEB / "static" / "order-ticket.css").read_text(encoding="utf-8")
    assert "#EA484C" in (WEB / "static" / "order-ticket.css").read_text(encoding="utf-8")


def test_chart_tab_paints_ohlc_and_valuation_tab_is_unconditional():
    tabs = _slice(STOCK_VIEW_JS, "var STOCK_PANE_TABS", "function $(id)")
    for name in ("图表", "财务", "估值", "档案", "简况"):
        assert name in tabs
    assert "m.pe" not in tabs
    refresh = _slice(STOCK_VIEW_JS, "function refreshStockFacts", "function paintStockCore")
    stock = _slice(STOCK_VIEW_JS, "function renderStock", "function switchStockTab")
    assert "writeStockTabs()" in refresh
    assert "writeStockTabs()" in stock
    assert 'names.push("财务")' not in refresh
    assert 'names.push("财务")' not in stock
    assert "m.industry" not in refresh
    pane = _slice(ANALYSIS_JS, "function fillStockPane", "function abortBottomFetch")
    assert 'window._sTab === "估值"' in pane
    assert "市盈率(TTM)" in pane and "市盈率(动)" in pane and "市净率" in pane
    ohlc = _slice(CHART_JS, "function paintOhlc", "function drawChart")
    for label in ("开", "高", "低", "收", "成交量"):
        assert label in ohlc
    assert "fmtNum(open, 2)" in ohlc
    assert "paintOhlc(null)" in stock
    assert "paintOhlc(bars[bars.length - 1])" in _slice(CHART_JS, "function drawChart", "function armChartRetry")
    assert "{ w: 960, h: 420 }" not in JS and "{ w: 960, h: 420 }" not in CHART_JS


def test_stock_simple_watch_is_a_class_toggle():
    """简洁看盘只加 html.stock-simple，完整模式的页签、右栏顺序、开高低收不动。"""
    assert 'id="s-watch"' in HTML and "data-watch" in HTML
    assert ">简洁</button>" in HTML
    assert 'id="s-core"' in HTML
    assert 'loadJSON("desk.stockSimple", false)' in JS
    assert 'saveJSON("desk.stockSimple", stockSimple)' in JS
    assert 'classList.toggle("stock-simple"' in JS
    assert 'document.documentElement.classList.add("stock-simple")' in HTML
    assert 'closest("[data-watch]")' in NAV_JS
    head = _slice(STOCK_VIEW_JS, "function paintStockHead", "function fillStockSide")
    assert 'class="snm"' in head and 'class="sq' in head and 'class="schg' in head and 'class="spct' in head
    assert "fmtChg(q.chg)" in head and "fmtPct(q.pct)" in head
    assert 'named && named.name ? named.name : "--"' in head
    core = _slice(STOCK_VIEW_JS, "function paintStockCore", "function paintStockHead")
    for label in ("今开", "最高", "最低", "昨收", "成交量"):
        assert label in core
    assert 'el.innerHTML = ""' in core
    full = _slice(STOCK_VIEW_JS, "function paintStockHead", "function fillStockSide")
    assert '" (" + esc(ctx.fmtPct(q.pct)) + ")</span>"' in full
    simple_css = CSS.split("html.stock-simple", 1)[1]
    for sel in (".stabs", ".btabs", ".bpanel", ".detail", "#s-ticket", "#s-book-rail", ".sidebtn", "#s-core"):
        assert sel in simple_css
    assert "display: none" in simple_css
    shead = _slice(CSS, ".desk-app .shead {", "}")
    assert "display: none" not in shead
    assert "height: calc(var(--search-h) + 4px)" in shead


def test_empty_regions_stay_and_depth_expand_is_hidden():
    bottom = ANALYSIS_JS.split("function paintBottom", 1)[1]
    holdings = _slice(ANALYSIS_JS, "function paintHoldings", "function bottomPlaceholder")
    assert 'if (!bTab) { panel.innerHTML = ""; panel.hidden = true; return; }' in bottom
    assert "bottomPlaceholder()" in bottom
    assert 'classList.toggle("on"' not in holdings
    assert "bottomPlaceholder()" in holdings
    assert ".bpanel { display: none" not in CSS
    assert "display: block" in _slice(CSS, ".bpanel {", ".bpanel .bempty")
    assert ".bpanel[hidden] { display: none" in CSS
    assert ".spane.off { display: none" not in CSS
    assert "height: 420px" not in CSS
    big = _slice(CSS, ".bigchart {", "}")
    assert "flex: 1" in big and "420" not in big
    assert ".spane {" in CSS and "flex: 1" in _slice(CSS, ".spane {", "}")
    flex_at = CSS.index(".bk-h, .bkrail { display: flex;")
    hide_at = CSS.index(".bkrail[hidden] { display: none; }")
    assert hide_at > flex_at
    assert "display: none" in _slice(CSS, ".bkrail[hidden]", "}")
    assert "stockSymbol()" in _slice(JS, "function bookWanted()", "function bookHasRows")
    stock = _slice(HTML, 'id="vStock"', 'id="vScreener"')
    assert 'id="s-book-rail" hidden' in stock
    assert ">展开</button>" in stock
    render = _slice(STOCK_VIEW_JS, "function renderStock", "function switchStockTab")
    assert 'closeView("desk-stock")' in render
    assert "abortBottomFetch" in render
    assert "releaseDetailWatch" in render
    assert "--fs-base: 14px" in TOKENS
    assert "font-size: var(--fs-base)" in _slice(CSS, ".qt th, .qt td {", "}")


_RUNTIME = r"""
const fs = require("fs");
const vm = require("vm");
function fail(msg) { console.error(msg); process.exit(1); }
function flush() { return new Promise((resolve) => setImmediate(resolve)); }

const byId = {};
function make(id) {
  const node = {
    id: id || "",
    hidden: false,
    className: "",
    textContent: "",
    style: {},
    isConnected: true,
    clientWidth: 960,
    clientHeight: 480,
    children: [],
    parent: null,
    attrs: {},
    dataset: {},
    listeners: {},
  };
  const parts = () => node.className.trim().split(/\s+/).filter(Boolean);
  node.classList = {
    add(c) { const p = parts(); if (p.indexOf(c) < 0) p.push(c); node.className = p.join(" "); },
    remove(c) { node.className = parts().filter((x) => x !== c).join(" "); },
    toggle(c, on) {
      if (on === true) this.add(c);
      else if (on === false) this.remove(c);
      else if (this.contains(c)) this.remove(c);
      else this.add(c);
    },
    contains(c) { return parts().indexOf(c) >= 0; },
  };
  node.setAttribute = (k, v) => {
    node.attrs[k] = String(v);
    if (String(k).indexOf("data-") === 0) {
      const name = String(k).slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      node.dataset[name] = String(v);
    }
  };
  node.getAttribute = (k) => (node.attrs[k] == null ? null : node.attrs[k]);
  node.addEventListener = (type, fn) => { (node.listeners[type] || (node.listeners[type] = [])).push(fn); };
  node.appendChild = (child) => { child.parent = node; node.children.push(child); return child; };
  node.querySelector = () => null;
  node.querySelectorAll = () => [];
  node.getBoundingClientRect = () => ({ left: 0, top: 0, width: node.clientWidth, height: node.clientHeight });
  let html = "";
  Object.defineProperty(node, "innerHTML", {
    get() { return html; },
    set(v) {
      html = String(v);
      const re = /\bid="([^"]+)"/g;
      let m;
      while ((m = re.exec(html))) if (!byId[m[1]]) make(m[1]);
    },
  });
  if (id) byId[id] = node;
  return node;
}

const mem = { "desk.sideHidden": "true" };
const docListeners = {};
const document = {
  readyState: "loading",
  hidden: false,
  documentElement: make("html"),
  body: make("body"),
  addEventListener(t, fn) { (docListeners[t] || (docListeners[t] = [])).push(fn); },
  removeEventListener(t, fn) { docListeners[t] = (docListeners[t] || []).filter((f) => f !== fn); },
  createElement() { return make(""); },
  getElementById(id) { return byId[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
};
["s-detail", "s-split-d", "detail", "splitD", "s-info", "s-tabs", "s-pane", "b-tabs", "b-panel", "s-head",
 "big-chart", "s-book", "desk-book", "s-book-rail", "book-rail", "s-split-b", "splitB", "s-core", "s-watch"].forEach(make);

global.window = global;
global.document = document;
global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
  setItem(k, v) { mem[k] = String(v); },
};
global.location = { hash: "#stock/JNJ" };
global.navigator = {};
global.__DESK_TEST = true;
global.StockDetail = { chartSvg() { return "<svg></svg>"; } };
global.fetch = (url) => {
  const u = String(url);
  if (u.indexOf("/api/stock/") >= 0) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => ({
        chart: {
          view: "intraday",
          status: "ok",
          style: "line",
          bars: [{ open: 160.1, high: 162.4, low: 159.2, close: 161.55, volume: 1200000 }],
        },
      }),
    });
  }
  if (u.indexOf("order-ticket/context") >= 0) {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        name: "强生", last: 161.5, bid: 161.4, ask: 161.6, position: null,
        types: [{ code: "LMT", label: "限价", enabled: true }],
        tifs: [{ id: "DAY", enabled: true }],
      }),
    });
  }
  return Promise.resolve({ ok: true, json: async () => ({ open_orders: [], executions_today: [], rows: [] }) });
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.LB_JS, "utf8"), { filename: "desk-longbridge.js" });
vm.runInThisContext(fs.readFileSync(process.env.LOGOS_JS, "utf8"), { filename: "desk-logos.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.ANALYSIS_JS, "utf8"), { filename: "desk-analysis.js" });
vm.runInThisContext(fs.readFileSync(process.env.GRID_JS, "utf8"), { filename: "desk-grid.js" });
vm.runInThisContext(fs.readFileSync(process.env.FOLLOW_JS, "utf8"), { filename: "desk-follow.js" });
const path = require("path");
const staticDir = path.dirname(process.env.DESK_JS);
vm.runInThisContext(fs.readFileSync(process.env.DETAIL_JS, "utf8"), { filename: "desk-detail.js" });
["desk-picks-data.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js", "desk-screener-data.js", "order-ticket-form.js"].forEach((f) => {
  vm.runInThisContext(fs.readFileSync(path.join(staticDir, f), "utf8"), { filename: f });
});
vm.runInThisContext(fs.readFileSync(process.env.DESK_JS, "utf8"), { filename: "desk.js" });
vm.runInThisContext(fs.readFileSync(process.env.TICKET_JS, "utf8"), { filename: "order-ticket.js" });

(async () => {
  const detail = byId["s-detail"];
  // 全局 desk.sideHidden=true 时，个股右栏同步保持收起；手动点击展开后同步写回全局 desk.sideHidden=false
  global.DeskPanel.fillStockSide({ symbol: "JNJ", name: "强生" });
  if (detail.classList.contains("on")) fail("全局收起态下个股右栏应保持收起");
  global.DeskPanel.toggleSide();
  if (!detail.classList.contains("on")) fail("个股页点击展开右栏失败");
  if (mem["desk.sideHidden"] !== "false") fail("个股展开未同步全局 desk.sideHidden: " + mem["desk.sideHidden"]);
  const html = detail.innerHTML;
  const px = html.indexOf('class="px');
  const ticketAt = html.indexOf('id="s-ticket"');
  const factsAt = html.indexOf('id="s-detail-facts"');
  if (!(px >= 0 && px < ticketAt && ticketAt < factsAt)) fail("右栏顺序不是价格、下单、行情网格 " + html.slice(0, 240));
  if (html.indexOf("今开") < 0 || html.indexOf("市净率") < 0) fail("行情网格缺行");
  if (html.indexOf(">--<") < 0) fail("空行情没有 --");
  if (html.indexOf('data-qg-cfg-toggle="1"') < 0) fail("行情字段配置按钮缺失 " + html);
  if (html.indexOf('data-trade-drawer="buy"') >= 0) fail("行情分页不应保留冗余交易按钮 " + html);

  global.DeskPanel.toggleSide();
  if (detail.classList.contains("on")) fail("个股页不能手动收起");
  if (mem["desk.sideHidden"] !== "true") fail("个股收起未同步全局 desk.sideHidden");
  global.DeskPanel.toggleSide();
  if (!detail.classList.contains("on")) fail("个股页不能再展开");

  const tabs = byId["s-tabs"];
  global.DeskPanel.setMetrics({ JNJ: {} });
  global.DeskPanel.writeStockTabs();
  ["图表", "财务", "估值", "简况"].forEach((name) => {
    if (tabs.innerHTML.indexOf('data-st="' + name + '"') < 0) fail("页签缺失 " + name + " " + tabs.innerHTML);
  });
  global._sTab = "估值";
  global.DeskPanel.fillStockPane("JNJ");
  const emptyVal = byId["s-info"].innerHTML;
  ["市盈率(TTM)", "市盈率(动)", "市盈率(静)", "市净率", "股息率(TTM)"].forEach((label) => {
    if (emptyVal.indexOf(label) < 0) fail("估值缺行 " + label);
  });
  if (emptyVal.indexOf("--") < 0) fail("估值空值不是 --");
  global.DeskPanel.setMetrics({ JNJ: { pe: 22.5, pb: 4.2, dy: 1.5 } });
  global.DeskPanel.fillStockPane("JNJ");
  const fullVal = byId["s-info"].innerHTML;
  if (fullVal.indexOf("22.50") < 0 || fullVal.indexOf("4.20") < 0 || fullVal.indexOf("1.50%") < 0) fail("估值没有用到缓存 " + fullVal);
  if (fullVal.indexOf("市盈率(动)") < 0 || fullVal.split("市盈率(动)")[1].indexOf("--") < 0) fail("没有来源的估值行被藏了");
  global._sTab = "财务";
  global.DeskPanel.setMetrics({ JNJ: {} });
  global.DeskPanel.fillStockPane("JNJ");
  const fin = byId["s-info"].innerHTML;
  if (fin.indexOf("营业收入") < 0 || fin.indexOf("净利润") < 0 || fin.indexOf("--") < 0) fail("财务空表被藏 " + fin);
  global._sTab = "简况";
  global.DeskPanel.fillStockPane("JNJ");
  const prof = byId["s-info"].innerHTML;
  ["行业", "板块", "总部", "CEO"].forEach((label) => {
    if (prof.indexOf(label) < 0) fail("简况缺行 " + label);
  });
  if (prof.indexOf("--") < 0) fail("简况空值不是 --");

  global._sTab = "图表";
  global.DeskPanel.paintOhlc(null);
  const blank = byId["s-info"].innerHTML;
  ["开", "高", "低", "收", "成交量"].forEach((label) => {
    if (blank.indexOf(label) < 0) fail("开高低收缺 " + label);
  });
  if ((blank.match(/--/g) || []).length < 5) fail("缺 K 线不是 -- " + blank);
  global.DeskPanel.paintOhlc({ open: 160.1, high: 162.4, low: 159.2, close: 161.55, volume: 1200000 });
  const row = byId["s-info"].innerHTML;
  ["160.10", "162.40", "159.20", "161.55", "120.00 万"].forEach((bit) => {
    if (row.indexOf(bit) < 0) fail("最新一根没写上 " + bit + " " + row);
  });

  const sc = global.PageLifecycle.openView("desk-stock-test");
  global.DeskPanel.loadChart("JNJ", "intraday", byId["big-chart"], sc, null);
  await flush();
  await flush();
  const fromChart = byId["s-info"].innerHTML;
  if (fromChart.indexOf("161.55") < 0 || fromChart.indexOf("成交量") < 0) fail("图回来后开高低收没更新 " + fromChart);
  global.PageLifecycle.closeView("desk-stock-test");

  global.DeskPanel.setBottomTab("");
  global.DeskPanel.paintBottom("JNJ");
  if (byId["b-panel"].hidden !== true) fail("底栏未选页签时未默认收起");
  global.DeskPanel.setBottomTab("持仓");
  global.DeskBooks = { positions() { return []; } };
  global.DeskPanel.paintBottom("JNJ");
  if (byId["b-panel"].hidden !== false || byId["b-panel"].innerHTML.indexOf("bempty") < 0) fail("空持仓被藏了");
  global.DeskPanel.setBottomTab("交易");
  global.DeskPanel.paintBottom("JNJ");
  await flush();
  await flush();
  if (byId["b-panel"].hidden !== false || byId["b-panel"].innerHTML.indexOf("--") < 0) fail("空订单被藏了 " + byId["b-panel"].innerHTML);

  const rail = byId["s-book-rail"];
  rail.hidden = false;
  global.DeskPanel.paintBook();
  if (rail.hidden !== true) fail("深度关掉后展开按钮没有 hidden");
  if (byId["book-rail"].hidden !== true || byId["s-book"].hidden !== true) fail("深度栏没有保持关闭");

  if (document.documentElement.classList.contains("stock-simple")) fail("默认不该是简洁");
  global._sTab = "图表";
  global.DeskPanel.toggleStockWatch();
  if (!document.documentElement.classList.contains("stock-simple")) fail("简洁没加到 html");
  if (!document.body.classList.contains("stock-simple")) fail("简洁没加到 body");
  if (mem["desk.stockSimple"] !== "true") fail("简洁没记住 " + mem["desk.stockSimple"]);
  const simpleHead = byId["s-head"].innerHTML;
  ["snm", "sq", "schg", "spct"].forEach((cls) => {
    if (simpleHead.indexOf(cls) < 0) fail("简洁页头缺 " + cls + " " + simpleHead);
  });
  if ((simpleHead.match(/--/g) || []).length < 4) fail("简洁缺数不是 -- " + simpleHead);
  const core = byId["s-core"].innerHTML;
  ["今开", "最高", "最低", "昨收", "成交量"].forEach((label) => {
    if (core.indexOf(label) < 0) fail("简洁行情缺 " + label + " " + core);
  });
  if ((core.match(/--/g) || []).length < 5) fail("简洁行情缺数不是 -- " + core);
  if (byId["s-tabs"].innerHTML.indexOf("估值") < 0) fail("简洁把估值页签从结构里拿掉了");
  if (!byId["s-detail"].classList.contains("on")) fail("简洁不该拆掉右栏展开状态");
  global.DeskPanel.toggleStockWatch();
  if (document.documentElement.classList.contains("stock-simple")) fail("完整没去掉 html 标记");
  if (document.body.classList.contains("stock-simple")) fail("完整没去掉 body 标记");
  if (mem["desk.stockSimple"] !== "false") fail("完整没记住");
  if (byId["s-core"].innerHTML !== "") fail("完整模式还留着简洁行情");
  if (byId["s-head"].innerHTML.indexOf("snm") >= 0) fail("完整页头不该带名称槽");
  if (byId["s-head"].innerHTML.indexOf("(--)") < 0) fail("完整页头价格格式变了 " + byId["s-head"].innerHTML);

  global._sTab = "估值";
  global.DeskPanel.toggleStockWatch();
  if (global._sTab !== "图表") fail("简洁没有回到图表");
  if (!document.documentElement.classList.contains("stock-simple")) fail("从估值切简洁没加上标记");
  global.DeskPanel.toggleStockWatch();
  if (global._sTab !== "估值") fail("完整没有回到估值");
  if (document.documentElement.classList.contains("stock-simple")) fail("回到估值后还停在简洁");

  // 语音切换走 DeskNav.setStockSimpleMode：真的要切过去，重复说不能切反
  global.addEventListener = global.addEventListener || (() => {});
  delete global.DeskBooks;
  (docListeners.DOMContentLoaded || []).forEach((fn) => fn());
  [[true, "true"], [true, "true"], [false, "false"], [false, "false"]].forEach(([want, saved]) => {
    const res = global.DeskNav.setStockSimpleMode(want);
    if (!res.ok) fail("语音切简洁报错 " + JSON.stringify(res));
    if (document.documentElement.classList.contains("stock-simple") !== want) fail("语音没切到 " + want);
    if (mem["desk.stockSimple"] !== saved) fail("语音切完没记住 " + mem["desk.stockSimple"]);
  });
  global.PageLifecycle.closeView("desk-stock");

  // 验证 #s-split-d 拖拽调整宽度（含右侧 AI 栏展开时 rightEdge < innerWidth）与双击复位
  global.innerWidth = 1440;
  const stockContent = make("stock-content");
  stockContent.clientWidth = 1000; // 例如左侧主工作区 1000px，右侧 AI 栏占 380px + 侧导 60px
  detail.parentElement = stockContent;
  detail.clientWidth = 440;
  detail.getBoundingClientRect = () => ({ left: 620, top: 0, width: 440, height: 720 });
  global._sTab = "图表";
  byId["big-chart"]._bars = [{ open: 160, high: 162, low: 159, close: 161, volume: 100 }];
  byId["big-chart"]._fullBars = byId["big-chart"]._bars.slice();
  global.DeskPanel.bindSplit();
  const sGrip = byId["s-split-d"];
  const down = (sGrip.listeners.mousedown || [])[0];
  if (!down) fail("个股分隔条 #s-split-d 没有绑定 mousedown");
  let prevented = false;
  down({ preventDefault() { prevented = true; } });
  if (!prevented) fail("拖拽未阻止默认选中文本");
  if (document.body.style.userSelect !== "none") fail("拖拽期间未锁定 body userSelect");
  const move = (docListeners.mousemove || [])[0];
  const up = (docListeners.mouseup || [])[0];
  if (!move || !up) fail("未注册全局 mousemove/mouseup");
  move({ clientX: 680 }); // rightEdge = 1060 -> 1060 - 680 = 380px
  if (detail.style.width !== "380px") fail("拖拽宽度计算错误（未按面板右缘扣除 AI 栏）: " + detail.style.width);
  move({ clientX: 850 }); // 尝试拖窄至 210px，必须锁定在 380px 最小宽
  if (detail.style.width !== "380px") fail("右栏最小锁宽 380px 未生效: " + detail.style.width);
  move({ clientX: 100 }); // 超出上限，应夹紧为 stockContent(1000) - minLeft(300) = 700px
  if (detail.style.width !== "700px") fail("拖拽上限夹紧失败: " + detail.style.width);
  up();
  if (document.body.style.userSelect !== "") fail("松开鼠标后未恢复 body userSelect");
  if (mem["desk.detailW"] !== "700") fail("拖拽宽度未持久化到统一 desk.detailW: " + mem["desk.detailW"]);
  const dbl = (sGrip.listeners.dblclick || [])[0];
  if (!dbl) fail("#s-split-d 未绑定双击复位");
  dbl();
  if (detail.style.width !== "460px" || mem["desk.detailW"] !== "460") fail("双击复位 #s-split-d 失败: " + detail.style.width);

  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""


def test_stock_split_and_tabs_no_wrap():
    stabs = _slice(CSS, ".desk-app .stabs {", "}")
    assert "overflow-x: auto" in stabs
    assert "overflow-y: hidden" in stabs
    st = _slice(CSS, ".desk-app .st {", "}")
    assert "white-space: nowrap" in st
    assert "flex: none" in st
    dsplit = _slice(CSS, ".dsplit {", "}")
    assert "user-select: none" in dsplit
    ai_split = _slice(CSS, ".ai-split {", "}")
    assert "width: 10px" in ai_split


def test_stock_page_layout_runtime():
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "order-ticket.js")], check=True)
    subprocess.run([node, "--check", str(WEB / "static" / "ai-chat.js")], check=True)
    env = os.environ.copy()
    env.update({
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "LB_JS": str(WEB / "static" / "desk-longbridge.js"),
        "LOGOS_JS": str(WEB / "static" / "desk-logos.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
        "ANALYSIS_JS": str(WEB / "static" / "desk-analysis.js"),
        "GRID_JS": str(WEB / "static" / "desk-grid.js"),
        "FOLLOW_JS": str(WEB / "static" / "desk-follow.js"),
        "DETAIL_JS": str(WEB / "static" / "desk-detail.js"),
        "DESK_JS": str(WEB / "static" / "desk.js"),
        "TICKET_JS": str(WEB / "static" / "order-ticket.js"),
    })
    proc = subprocess.run([node, "-e", _RUNTIME], check=False, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or "") + (proc.stdout or ""))
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
