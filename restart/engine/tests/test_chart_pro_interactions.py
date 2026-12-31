"""个股图表页（IBKR + 长桥专业版）交互、灵敏度、时间段、SSE 合并与结构回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from ibkr_engine.ib.fake import fake_daily_bars
from ibkr_engine.stock_detail import live_intraday_bar
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
EXAMPLE_PICKS = ROOT / "config" / "stock_picks.example.json"


def test_api_full_daily_bars_watch_isolation_and_rth_live_bar(engine, fake):
    from dataclasses import replace

    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    daily = fake_daily_bars(150.0, days=260)
    minutes = [
        {"date": "2026-10-05", "time": "09:30", "ts": "2026-10-05 09:30", "open": 188, "high": 190, "low": 187, "close": 189, "volume": 1000, "wap": 188.5},
        {"date": "2026-10-05", "time": "15:59", "ts": "2026-10-05 15:59", "open": 189, "high": 191, "low": 188, "close": 190, "volume": 1200, "wap": 189.5},
    ]
    fake.set_detail(
        "AAPL",
        bars=daily,
        bars_fresh=True,
        quote={"last": 191.0, "close": 188.0},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=0,
        chart_bars=minutes,
        chart_fresh=True,
    )
    engine.start()
    app = create_app(engine)
    client = TestClient(app)

    # 默认 day 仍保持 126 根（兼容既有契约）；full=1 返回全部 260 根缓存日 K
    default_day = client.get("/api/stock/AAPL?chart=day").json()["chart"]
    assert default_day["days"] == 126
    assert "近半年" in default_day["range_zh"]

    full_day = client.get("/api/stock/AAPL?chart=day&full=1").json()["chart"]
    assert full_day["days"] == len(daily) == 260
    assert "近 1 年" in full_day["range_zh"]

    # 先以 intraday rth=0 建立 watch，再发 watch=0 的分析请求，不得覆盖订阅
    hub = app.state.hub
    client.get("/api/stock/AAPL?chart=intraday&rth=0&watch_id=w_chart")
    before = hub.detail_watch_info("AAPL")
    assert before is not None and before["chart"] == "intraday" and before["use_rth"] == 0

    client.get("/api/stock/AAPL?chart=day&rth=1&watch=0")
    after = hub.detail_watch_info("AAPL")
    assert after == before

    # 显式图表请求（多图或 WS 同步后的主图）：带 watch=0&chart_req=1 不覆盖订阅，但严格返回所请求的 day 周期
    explicit_grid = client.get("/api/stock/AAPL?chart=day&rth=1&watch=0&chart_req=1").json()["chart"]
    assert explicit_grid["view"] == "day" and len(explicit_grid["bars"]) == 126
    assert hub.detail_watch_info("AAPL") == before

    # full=1 订阅应让 SSE 推送也保持全量日 K
    from ibkr_engine.stock_detail import build_stock_push

    client.get("/api/stock/AAPL?chart=day&rth=1&full=1&watch_id=w_full")
    full_watch = hub.detail_watch_info("AAPL")
    assert full_watch is not None and full_watch["full"] is True
    push_pkg = build_stock_push(engine, "AAPL", chart="day", use_rth=1, full=bool(full_watch["full"]))
    assert push_pkg is not None and len(push_pkg["chart"]["bars"]) == 260

    # 美东 16:05 盘后，仅盘中（use_rth=1）不得追加盘后分钟线
    series = [
        {
            "date": "2026-10-05",
            "time": "15:59",
            "close": 190.0,
            "high": 191.0,
            "low": 188.0,
            "ref": 188.0,
            "session_date": "2026-10-05",
        }
    ]
    assert live_intraday_bar(series, 192.0, datetime(2026, 10, 5, 16, 5, tzinfo=ET), use_rth=1) is None
    ext_bar = live_intraday_bar(series, 192.0, datetime(2026, 10, 5, 16, 5, tzinfo=ET), use_rth=0)
    assert ext_bar is not None and ext_bar["append"] is True and ext_bar["time"] == "16:05"


def test_pro_chart_interactions_sensitivity_log_and_holdings_in_node():
    node = shutil.which("node")
    assert node, "需要 node"

    css = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
    off_rule = css.split(".spane.off .ctools", 1)[1].split("}", 1)[0]
    assert "display: none" in off_rule
    assert ".crange" in css and ".cnav" in css and ".bigchart-wrap" in css

    script = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }
function flush() { return new Promise((resolve) => setImmediate(resolve)); }

function makeEl(id, tag) {
  const el = {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    isConnected: true,
    hidden: false,
    disabled: false,
    value: "",
    clientWidth: 960,
    clientHeight: 460,
    offsetWidth: 160,
    offsetHeight: 140,
    children: [],
    attrs: {},
    style: { setProperty() {} },
    textContent: "",
    _html: "",
    _l: {},
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, f) { const on = f == null ? !this._set.has(c) : !!f; if (on) this._set.add(c); else this._set.delete(c); return on; },
      contains(c) { return this._set.has(c); }
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); },
    remove() { if (this.parentNode) this.parentNode.removeChild(this); },
    addEventListener(type, fn) { (this._l[type] || (this._l[type] = [])).push(fn); },
    removeEventListener(type, fn) { if (this._l[type]) this._l[type] = this._l[type].filter((x) => x !== fn); },
    dispatch(type, ev) { (this._l[type] || []).forEach((fn) => fn(ev)); },
    getBoundingClientRect() { return { left: 0, top: 0, width: this.clientWidth, height: this.clientHeight, bottom: 30 }; },
    contains(n) { return n === this || this.children.indexOf(n) >= 0; },
    closest(sel) {
      if (sel === "[data-ov]" && this.attrs["data-ov"]) return this;
      if (sel === "[data-sub]" && this.attrs["data-sub"]) return this;
      if (sel === "[data-ct]" && this.attrs["data-ct"]) return this;
      if (sel === "[data-range]" && this.attrs["data-range"]) return this;
      return null;
    },
    querySelector(sel) {
      if (sel === "svg.sd-chart") return this._svgNode || null;
      if (sel === ".cnav-track") return this._track || null;
      if (sel === "#cr-meta") return byId["cr-meta"] || null;
      if (sel && sel[0] === ".") {
        const cls = sel.slice(1);
        return this.children.find((c) => c.className && c.className.split(/\s+/).indexOf(cls) >= 0) || null;
      }
      return this.children.find((c) => c.className && sel.indexOf(c.className.split(" ")[0]) >= 0) || null;
    },
    querySelectorAll() { return []; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) {
      this._html = String(v || "");
      const svgMatch = /<svg[^>]+class="sd-chart"([^>]*)>/.exec(this._html);
      if (svgMatch) {
        const attrText = svgMatch[1];
        const attrs = {};
        const re = /([a-z0-9-]+)="([^"]*)"/g;
        let m;
        while ((m = re.exec(attrText))) attrs[m[1]] = m[2];
        this._svgNode = {
          getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; }
        };
      } else {
        this._svgNode = null;
      }
      if (this._html.indexOf('class="cnav-track"') >= 0) {
        this._track = makeEl("cnav-track", "DIV");
        this._track.clientWidth = 900;
      }
      if (this._html.indexOf('id="cr-meta"') >= 0 && !byId["cr-meta"]) {
        byId["cr-meta"] = makeEl("cr-meta", "SPAN");
      }
    }
  });
  return el;
}

const byId = {};
["vStock", "s-pane", "s-ctools", "s-info", "big-chart", "c-jump-live", "c-measure-tip", "s-nav", "s-rangebar", "s-periods"].forEach((id) => {
  byId[id] = makeEl(id, "DIV");
});
byId["vStock"].classList.add("on");

const winListeners = {};
const docListeners = {};
const ls = {};
const ss = {};
const fetches = [];

function makeBars(count) {
  const out = [];
  const d0 = new Date(Date.UTC(2025, 10, 1));
  for (let i = 0; i < count; i++) {
    const dt = new Date(d0.getTime() + i * 86400000);
    const ds = dt.toISOString().slice(0, 10);
    const px = 120 + i * 0.6;
    out.push({
      date: ds,
      open: px,
      high: px + 2,
      low: px - 1.5,
      close: px + 0.5,
      volume: 100000 + i * 100,
      ma5: px - 0.5,
      ma10: px - 1,
      ma20: px - 2,
      ma60: px - 5,
      ema12: px - 0.8,
      ema26: px - 1.5,
      boll_mid: px,
      boll_up: px + 4,
      boll_dn: px - 4,
      macd: 1.2,
      macd_signal: 0.8,
      macd_hist: 0.8,
      k: 55,
      d: 50,
      j: 65,
      rsi: 58,
    });
  }
  return out;
}

const full252 = makeBars(252);

global.window = global;
global.addEventListener = (t, fn) => { (winListeners[t] = winListeners[t] || []).push(fn); };
global.removeEventListener = () => {};
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.cancelAnimationFrame = () => {};
global.ResizeObserver = class { observe() {} disconnect() {} };
global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
  setItem(k, v) { ls[k] = String(v); },
};
global.sessionStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(ss, k) ? ss[k] : null; },
  setItem(k, v) { ss[k] = String(v); },
};
global.location = { hash: "#stock/AAPL" };
global.document = {
  readyState: "loading",
  hidden: false,
  activeElement: byId["big-chart"],
  body: makeEl("body", "BODY"),
  documentElement: makeEl("html", "HTML"),
  addEventListener(t, fn) { (docListeners[t] = docListeners[t] || []).push(fn); },
  removeEventListener(t, fn) { docListeners[t] = (docListeners[t] || []).filter((x) => x !== fn); },
  createElement(t) { return makeEl("", t); },
  getElementById(id) { return byId[id] || null; },
};

global.fetch = (url) => {
  const u = String(url);
  fetches.push(u);
  if (u.indexOf("/api/stock/AAPL") >= 0) {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        symbol: "AAPL",
        holdings: {
          stocks: [{ symbol: "AAPL", sec_type: "STK", qty: 100, avg_cost: 220.0 }],
          orders: [
            { symbol: "AAPL", sec_type: "STK", order_type: "LMT", side: "BUY", qty: 30, limit_price: 215.0, status: "Submitted" },
            { symbol: "AAPL", sec_type: "STK", order_type: "MKT", side: "BUY", limit_price: 0, status: "Submitted" },
            { symbol: "AAPL", sec_type: "OPT", order_type: "LMT", side: "SELL", limit_price: 225.0, expiry: "20261218", strike: 220, right: "C", status: "Submitted" },
          ],
        },
        chart: {
          view: u.indexOf("chart=week") >= 0 ? "week" : "day",
          style: "candle",
          status: "ok",
          bars: u.indexOf("full=1") >= 0 ? full252 : full252.slice(-126),
        },
      }),
    });
  }
  return Promise.resolve({ ok: true, status: 200, json: async () => ({ ok: true }) });
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "desk-chart-trading.js"), "utf8"), { filename: "desk-chart-trading.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

(async () => {
  // 1) 对数坐标精度：lo=100, hi=400 主图垂直中点必须读 200.00 (<0.5% 误差)
  const midPrice = global.StockDetail.yToPrice(110, { ph: 220, topInset: 10, botInset: 10, lo: 100, hi: 400, log: true });
  if (Math.abs(midPrice - 200) / 200 > 0.005) fail("对数坐标垂直中点未读 200: " + midPrice);

  // 2) 初始化加载完整 252 根日 K，但开箱默认窗口必须是近 126 根右边给挂单标签留白
  const big = byId["big-chart"];
  const sc = global.PageLifecycle.openView("test-pro-chart");
  let activePeriod = "day";
  global.DeskChart.mountStockChartChrome({
    symbol: "AAPL",
    period: activePeriod,
    scope: sc,
    periodsEl: byId["s-periods"],
    onSelectPeriod(nextP) { activePeriod = nextP; },
  });
  global.DeskChart.loadChart("AAPL", "day", big, sc);
  await flush();
  await flush();

  if (!fetches.some((u) => u.indexOf("full=1") >= 0)) fail("day 未请求 full=1");
  if (big._fullBars.length !== 252) fail("未缓存完整 252 根: " + big._fullBars.length);
  if (big._bars.length !== 126) fail("开箱可视窗口不是 126 根: " + big._bars.length);
  if (big._rightPad !== 32) fail("有挂单时右边没空出四分之一: " + big._rightPad);
  if (byId["s-nav"].hidden !== false) fail("252 根时缩略导航滑块未显示");
  if (big.innerHTML.indexOf("持仓 220.00") < 0 || big.innerHTML.indexOf("买 30 215.00") < 0) {
    fail("正股持仓/限价挂单参考线未渲染");
  }
  if (big.innerHTML.indexOf("225.00") >= 0) fail("错误把期权单 225.00 画成了正股参考线");

  // 重绘两次后 rightPad 不变
  global.DeskChart.redrawZoomedChart(big);
  global.DeskChart.redrawZoomedChart(big);
  if (big._rightPad !== 32) fail("多次重绘后 rightPad 漂移: " + big._rightPad);

  // 3) 滚轮低灵敏度 + 横向滑动平移 + 拖拽死区 + 向左看历史 + 回到最新浮标 + 重置回 126 根
  const beforeSpan = big._winF.end - big._winF.start;
  for (let i = 0; i < 15; i++) {
    big.dispatch("wheel", { deltaMode: 0, deltaX: 0, deltaY: -2, clientX: 480, clientY: 200, preventDefault() {} });
  }
  const afterSpan = big._winF.end - big._winF.start;
  const pctDelta = Math.abs(afterSpan - beforeSpan) / beforeSpan;
  if (pctDelta <= 0 || pctDelta > 0.12) fail("15 次微小滚轮缩放幅度失控: " + pctDelta);

  // 重置应回到 126 根 homeWin（而不是 252 根）
  global.DeskChart.resetChartZoom(big);
  if (big._bars.length !== 126 || big._rightPad !== 32) fail("resetChartZoom 未回到 126 根默认窗口");

  // 触控板双指横向滑动向左看历史
  const prevEnd = big._winF.end, prevPad = big._rightPad;
  big.dispatch("wheel", { deltaMode: 0, deltaX: -120, deltaY: 2, clientX: 480, clientY: 200, preventDefault() {} });
  if (!(big._rightPad < prevPad)) fail("双指横滑先收右边的空白");
  for (let i = 0; i < 3; i++) big.dispatch("wheel", { deltaMode: 0, deltaX: -120, deltaY: 2, clientX: 480, clientY: 200, preventDefault() {} });
  if (!(big._winF.end < prevEnd)) fail("双指横滑未向左平移");
  if (byId["c-jump-live"].hidden !== false) fail("偏离最新时回到最新浮标未出现");
  const anchoredRightDate = big._fullBars[big._win.end - 1].date;

  // 4) SSE 短包合并防回退：推 126 根带最新价更新的尾段，_fullBars 保持 252 根且历史锚定右端日期不变
  const tail126 = full252.slice(-126).map((b) => Object.assign({}, b));
  tail126[tail126.length - 1].close = 999.99;
  global.DeskChart.paintPushedChart({
    symbol: "AAPL",
    chart_view: "day",
    use_rth: 1,
    chart: { view: "day", style: "candle", status: "ok", bars: tail126 },
  }, "day");
  if (big._fullBars.length !== 252) fail("SSE 短包截断了 252 根历史: " + big._fullBars.length);
  if (big._fullBars[251].close !== 999.99) fail("SSE 合并未更新最新根收盘价");
  if (big._fullBars[big._win.end - 1].date !== anchoredRightDate) fail("SSE 合并导致历史视窗右端日期漂移");

  // 不匹配的 RTH 推送必须忽略
  big._rth = 0;
  global.DeskChart.paintPushedChart({
    symbol: "AAPL",
    chart_view: "day",
    use_rth: 1,
    chart: { view: "day", style: "candle", status: "ok", bars: makeBars(5) },
  }, "day");
  if (big._fullBars.length !== 252) fail("RTH 不匹配的推送覆盖了图表");
  big._rth = 1;

  // 5) 拖拽 3px 死区 + 鼠标落入副图隐藏股价十字线 + Shift 测距
  const beforeDragEnd = big._winF.end;
  big.dispatch("mousedown", { button: 0, clientX: 400, clientY: 180, preventDefault() {} });
  (winListeners.mousemove || []).forEach((fn) => fn({ clientX: 402, clientY: 180 })); // <= 3px 死区
  (winListeners.mouseup || []).forEach((fn) => fn());
  if (big._winF.end !== beforeDragEnd) fail("3px 死区内误触发了平移");

  // 鼠标移入副图（clientY=410 > ph - botInset）不显示水平股价线
  const svgAttrsPh = Number(big._svgNode.getAttribute("data-ph"));
  big.dispatch("mousemove", { clientX: 400, clientY: svgAttrsPh + 25 });
  if (big.innerHTML.indexOf('xhair-px') >= 0 || big.children.some((c) => c.className === "xhair-px")) {
    fail("鼠标落在副图区却画出了股价十字线");
  }

  // Shift+拖拽测距
  big.dispatch("mousedown", { button: 0, shiftKey: true, clientX: 250, clientY: 180, preventDefault() {} });
  (winListeners.mousemove || []).forEach((fn) => fn({ clientX: 450, clientY: 140 }));
  (winListeners.mouseup || []).forEach((fn) => fn());
  if (byId["c-measure-tip"].hidden !== false || big.innerHTML.indexOf("sd-meas-box") < 0) {
    fail("Shift+拖拽测距未生成测距框或浮标");
  }

  // 6) 切换长桥/IBKR 指标、无副图、图型、对数、画线、snapshot 撤单同步
  global.DeskChart.setPrefs({ overlay: "boll", sub: "none", chartStyle: "hollow", logScale: true });
  if (big._svgNode.getAttribute("data-sh") !== "0") fail("sub=none 时副图高度未归零");
  if (big._svgNode.getAttribute("data-log") !== "1") fail("对数开关未生效");
  if (big.innerHTML.indexOf("sd-hollow") < 0) fail("空心蜡烛未渲染");

  // 快照撤单（移除限价买单）应立刻清除参考线
  global.DeskChart.syncHoldingsFromSnapshot({
    positions: [{ symbol: "AAPL", sec_type: "STK", qty: 100, avg_cost: 220.0 }],
    open_orders: [],
  }, "AAPL");
  if (big.innerHTML.indexOf("买 30 215.00") >= 0) fail("撤单快照后参考线残留");
  if (big.innerHTML.indexOf("持仓 220.00") < 0) fail("持仓成本线被误删");

  // 水平线画线持久化 & 清线（必须同时清掉测距框）
  global.DeskChart.setPrefs({ chartStyle: "ohlc", sub: "macd" });
  if (big.innerHTML.indexOf("sd-ohlc") < 0) fail("美国线未渲染");
  const drawRawKey = "desk.chartDrawings.AAPL.k";
  localStorage.setItem(drawRawKey, JSON.stringify([{ type: "hline", price: 210.5 }]));
  global.DeskChart.redrawZoomedChart(big);
  if (big.innerHTML.indexOf("sd-draw-line") < 0 || big.innerHTML.indexOf("210.50") < 0) {
    fail("持久化的水平线未绘制");
  }
  const clrBtn = makeEl("", "BUTTON");
  clrBtn.setAttribute("data-ct", "clear-draw");
  byId["s-ctools"].dispatch("click", { target: clrBtn });
  if (big.innerHTML.indexOf("sd-draw-line") >= 0 || big.innerHTML.indexOf("sd-meas-box") >= 0 || byId["c-measure-tip"].hidden !== true) {
    fail("清线后画线或测距框未清除");
  }

  // OHLC 抬头含涨跌/振幅/指标
  const infoHtml = byId["s-info"].innerHTML;
  ["开", "高", "低", "收", "涨跌", "振幅", "成交量", "MACD"].forEach((lbl) => {
    if (infoHtml.indexOf(lbl) < 0) fail("抬头缺少 " + lbl);
  });

  // 7) 导航滑块拖拽与键盘左右平移
  const navWin = makeEl("", "DIV");
  navWin.setAttribute("data-nav", "win");
  byId["s-nav"].dispatch("mousedown", { button: 0, clientX: 600, target: navWin, preventDefault() {} });
  (winListeners.mousemove || []).forEach((fn) => fn({ clientX: 400 }));
  (winListeners.mouseup || []).forEach((fn) => fn());
  if (big._winF.end >= 252) fail("缩略导航滑块拖拽向左平移失败: " + big._winF.end);

  const beforeArrowEnd = big._winF.end;
  (docListeners.keydown || []).forEach((fn) => fn({ key: "ArrowRight", target: big, preventDefault() {} }));
  if (!(big._winF.end > beforeArrowEnd)) fail("方向键向右平移失败");

  // 7.5) 右侧金额轴去百分比 + 实时重绘悬停十字与 OHLC 保活
  if (Number(big._svgNode.getAttribute("data-padr") || 0) < 48) fail("右侧价格轴宽度不足");
  big.dispatch("mousemove", { clientX: 300, clientY: 160 });
  if (!big.children.some((c) => c.className === "xhair-px")) fail("悬停未生成右侧价格标签 .xhair-px");
  if (big.children.some((c) => c.className === "xhair-pct")) fail("没有昨收时不该有百分比标签");
  const hoverInfoBeforeRedraw = byId["s-info"].innerHTML;
  big.children = [];
  global.DeskChart.redrawZoomedChart(big);
  if (!big.children.some((c) => c.className === "xhair-px")) fail("实时重绘后悬停价格标签消失");
  if (byId["s-info"].innerHTML !== hoverInfoBeforeRedraw) fail("实时重绘后悬停柱 OHLC 被末根覆盖");
  big.dispatch("mouseleave", {});
  if (big._lastHoverClient !== null) fail("mouseleave 后未清理 _lastHoverClient");

  // 8) 中途切周期作废待定时间段
  const rangeBtn = makeEl("", "BUTTON");
  rangeBtn.setAttribute("data-range", "2y");
  byId["s-rangebar"].dispatch("click", { target: rangeBtn });
  if (activePeriod !== "week") fail("2年时间段未切到周 K: " + activePeriod);
  // 中途直接切 15min，应清掉 2y 的待定区间，不出错
  global.DeskChart.loadChart("AAPL", "15min", big, sc);
  if (big._pendingRange !== null) fail("中途切换周期未作废旧的待定时间段");

  global.PageLifecycle.closeView("test-pro-chart");
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""

    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_stock_detail_stk_fills_et_fields_correction_dedup_and_push_scope():
    from ibkr_engine.fills import fill_view
    from ibkr_engine.stock_detail import _holdings_block

    now = datetime(2026, 12, 9, 15, 0, tzinfo=ET)
    # 1) fill_view 输出美东精确 date_et / hm_et / hms_et，且美东 21:30 归入次日 us_session (ADR-0010)
    ovn = fill_view(
        exec_id="e100",
        ib_order_id=10,
        perm_id=9001,
        client_id=7,
        client_known=True,
        symbol="CRWV",
        side="BOT",
        qty=100,
        price=46.38,
        moment=datetime(2026, 12, 7, 21, 30, 15, tzinfo=ET),
        exchange="SMART",
        account="DU0000000",
        commission=1.0,
        realized_pnl=None,
        currency="USD",
        multiplier=1.0,
        sec_type="STK",
        order_ref="",
        con_id=0,
        engine_client_id=7,
        now=now,
    )
    assert ovn["date_et"] == "2026-12-07"
    assert ovn["hm_et"] == "21:30"
    assert ovn["hms_et"] == "21:30:15"
    assert ovn["us_session"] == "2026-12-08"

    # 2) _holdings_block: 按 exec_id 家族保留 .01 更正稿、过滤同名 OPT 期权、push 模式只下发当日
    today_orig = dict(ovn, exec_id="e200", date_et="2026-12-09", hm_et="09:37", hms_et="09:37:12", us_session="2026-12-09", side="SLD", qty=200, price=46.45)
    today_corr = dict(today_orig, exec_id="e200.01", price=46.48)
    opt_fill = dict(today_orig, exec_id="e300", sec_type="OPT", expiry="20261218", strike=50.0, right="C")
    snap = {
        "positions": [],
        "open_orders": [],
        "executions_today": [],
        "drafts": [],
        "fills_default_day": "2026-12-09",
        "fills": [ovn, today_orig, today_corr, opt_fill],
    }
    full_h = _holdings_block(snap, "CRWV", include_all_fills=True)
    assert full_h["fills_complete"] is True
    assert len(full_h["fills"]) == 2
    by_id = {f["exec_id"]: f for f in full_h["fills"]}
    assert "e100" in by_id and "e200.01" in by_id
    assert by_id["e200.01"]["price"] == 46.48
    assert "e300" not in by_id

    push_h = _holdings_block(snap, "CRWV", include_all_fills=False)
    assert push_h["fills_complete"] is False
    assert [f["exec_id"] for f in push_h["fills"]] == ["e200.01"]


def test_2d_pan_fills_and_order_overlay_in_node():
    node = shutil.which("node")
    assert node, "需要 node"

    script = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }

function makeEl(id, tag) {
  const el = {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    isConnected: true,
    hidden: false,
    disabled: false,
    className: "",
    clientWidth: 960,
    clientHeight: 460,
    children: [],
    attrs: {},
    style: { setProperty() {} },
    textContent: "",
    _html: "",
    _l: {},
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, f) { const on = f == null ? !this._set.has(c) : !!f; if (on) this._set.add(c); else this._set.delete(c); return on; },
      contains(c) { return this._set.has(c); }
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(c) { c.parentNode = this; this.children.push(c); if (c.id) byId[c.id] = c; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); },
    remove() { if (this.parentNode) this.parentNode.removeChild(this); },
    addEventListener(type, fn) { (this._l[type] || (this._l[type] = [])).push(fn); },
    removeEventListener(type, fn) { if (this._l[type]) this._l[type] = this._l[type].filter((x) => x !== fn); },
    dispatch(type, ev) { (this._l[type] || []).forEach((fn) => fn(ev)); },
    getBoundingClientRect() { return { left: 0, top: 0, width: this.clientWidth, height: this.clientHeight, bottom: 30 }; },
    contains(n) { return n === this || this.children.indexOf(n) >= 0; },
    closest() { return null; },
    querySelector(sel) {
      if (sel === "svg.sd-chart") return this._svgNode || null;
      if (sel && sel[0] === ".") {
        const cls = sel.slice(1);
        return this.children.find((c) => c.className && c.className.split(/\s+/).indexOf(cls) >= 0) || null;
      }
      return this.children.find((c) => c.className && sel.indexOf(c.className.split(" ")[0]) >= 0) || null;
    },
    querySelectorAll() { return []; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return this._html; },
    set(v) {
      this._html = String(v || "");
      const svgMatch = /<svg[^>]+class="sd-chart"([^>]*)>/.exec(this._html);
      if (svgMatch) {
        const attrs = {};
        const re = /([a-z0-9-]+)="([^"]*)"/g;
        let m;
        while ((m = re.exec(svgMatch[1]))) attrs[m[1]] = m[2];
        this._svgNode = { getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; } };
      } else {
        this._svgNode = null;
      }
    }
  });
  return el;
}

const byId = {};
["vStock", "big-chart-wrap", "big-chart", "s-info", "s-ctools", "s-nav", "s-rangebar", "s-periods", "c-jump-live", "c-measure-tip"].forEach((id) => {
  byId[id] = makeEl(id, "DIV");
});
byId["vStock"].classList.add("on");
byId["big-chart-wrap"].appendChild(byId["big-chart"]);

const winListeners = {};
const calls = { amend: [], cancel: [], ticket: [] };
global.window = global;
global.addEventListener = (t, fn) => { (winListeners[t] = winListeners[t] || []).push(fn); };
global.removeEventListener = () => {};
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.cancelAnimationFrame = () => {};
global.ResizeObserver = class { observe() {} disconnect() {} };
global.localStorage = { getItem() { return null; }, setItem() {} };
global.sessionStorage = { getItem() { return null; }, setItem() {} };
global.location = { hash: "#stock/CRWV" };
global.document = {
  readyState: "complete",
  hidden: false,
  activeElement: byId["big-chart"],
  body: makeEl("body", "BODY"),
  documentElement: makeEl("html", "HTML"),
  addEventListener() {},
  removeEventListener() {},
  createElement(t) { return makeEl("", t); },
  getElementById(id) { return byId[id] || null; },
};
global.OrderHub = {
  amendOrder(p) { calls.amend.push(p); },
  cancelOrder(p) { calls.cancel.push(p); },
  openTicket(p) { calls.ticket.push(p); },
  refreshSnapshot() {},
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.TRADING_JS, "utf8"), { filename: "desk-chart-trading.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

const big = byId["big-chart"];
big._symbol = "CRWV";
big._view = "intraday";
big._rth = 1;
const bars = [];
for (let i = 0; i < 60; i++) {
  const m = 9 * 60 + 30 + i;
  const hm = String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
  const px = 46.5 + Math.sin(i / 8) * 0.4;
  bars.push({ date: "2026-12-09", time: hm, open: px - 0.05, high: px + 0.12, low: px - 0.12, close: px, volume: 1000 });
}

// 同步持仓、近端挂单(47.80 在 +2% 内)、远端挂单(52.50 超出 +3%)、同价双挂单与正股/期权成交
global.DeskChart.syncHoldingsFromSnapshot({
  positions: [{ symbol: "CRWV", sec_type: "STK", qty: 300, avg_cost: 46.6 }],
  open_orders: [
    { symbol: "CRWV", sec_type: "STK", side: "SELL", qty: 400, filled: 0, remaining: 400, order_type: "LMT", limit_price: 47.80, tif: "GTC", status: "Submitted", draft_id: "dr1", ib_order_id: 101, allowed_actions: { can_amend: true, can_cancel: true } },
    { symbol: "CRWV", sec_type: "STK", side: "SELL", qty: 200, filled: 0, remaining: 200, order_type: "LMT", limit_price: 52.50, tif: "GTC", status: "Submitted", draft_id: "dr2", ib_order_id: 102, allowed_actions: { can_amend: true, can_cancel: true } },
  ],
  fills: [
    { exec_id: "f1", perm_id: 501, symbol: "CRWV", sec_type: "STK", side: "BUY", qty: 100, price: 46.52, date_et: "2026-12-09", hm_et: "09:40", hms_et: "09:40:10", us_session: "2026-12-09" },
    { exec_id: "f2", perm_id: 501, symbol: "CRWV", sec_type: "STK", side: "BUY", qty: 200, price: 46.58, date_et: "2026-12-09", hm_et: "09:40", hms_et: "09:40:42", us_session: "2026-12-09" },
    { exec_id: "f2.01", perm_id: 501, symbol: "CRWV", sec_type: "STK", side: "BUY", qty: 200, price: 46.61, date_et: "2026-12-09", hm_et: "09:40", hms_et: "09:40:42", us_session: "2026-12-09" },
    { exec_id: "f_pre", perm_id: 502, symbol: "CRWV", sec_type: "STK", side: "SELL", qty: 50, price: 46.20, date_et: "2026-12-09", hm_et: "08:15", hms_et: "08:15:00", us_session: "2026-12-09" },
    { exec_id: "f_opt", perm_id: 503, symbol: "CRWV", sec_type: "OPT", side: "SELL", qty: 1, price: 2.50, date_et: "2026-12-09", hm_et: "09:45", hms_et: "09:45:00", us_session: "2026-12-09" },
  ],
}, "CRWV");

global.DeskChart.drawChart(big, bars, { view: "intraday", style: "line" }, { w: 960, h: 460 });

// 1) 校验 ±3% 近端挂单纳入首屏、远端挂单不压扁 K 线而收为顶边 ▲ 浮标
const hi0 = Number(big._svgNode.getAttribute("data-hi"));
if (hi0 < 47.80 || hi0 > 50.0) fail("近端/远端挂单纵轴策略异常: hi0=" + hi0);
if (big.innerHTML.indexOf('data-ord-key="d_dr1_101"') < big.innerHTML.indexOf('id="sd-hit"')) fail("挂单标签要在鼠标层上面，不然点不到");
if (big.innerHTML.indexOf("卖 400 47.80") < 0) fail("挂单标签没写数量和价格");
if (byId["c-edge-top"].innerHTML.indexOf("52.50") < 0) fail("远端挂单未渲染为顶边 ▲ 浮标");

// 2) 校验正股成交去重(.01覆盖)、rth=1过滤盘前、过滤OPT、白边高对比箭头(#059669)
const bar10 = big._barFillMap && big._barFillMap[10];
if (!bar10 || !bar10.buy || bar10.buy.qty !== 300 || bar10.buy.fillCount !== 2 || bar10.buy.orderCount !== 1) {
  fail("同单拆单聚合或更正去重异常: " + JSON.stringify(bar10));
}
const expectedAvg = (100 * 46.52 + 200 * 46.61) / 300;
if (Math.abs(bar10.buy.avgPrice - expectedAvg) > 1e-4) fail("成交均价加权计算错误: " + bar10.buy.avgPrice);
if (big._barFillMap[0]) fail("rth=1 时盘前成交错贴到了 09:30");
if (big.innerHTML.indexOf("sd-fill-buy") < 0 || big.innerHTML.indexOf("#059669") < 0 || big.innerHTML.indexOf('stroke="#FFFFFF"') < 0) {
  fail("高对比白边买入成交箭头未渲染");
}
if (big.innerHTML.indexOf('id="sd-hit"') > big.innerHTML.indexOf("sd-fill-buy")) {
  fail("sd-hit 覆盖在 sd-fill-mk 之上会拦截成交悬停事件");
}

// 3) 校验纯垂直向下拖拽（dx=0, dy=60）解锁 2D 纵轴且自动纵轴按钮出现，点重置恢复
const loBefore = Number(big._svgNode.getAttribute("data-lo"));
big.dispatch("mousedown", { button: 0, clientX: 400, clientY: 180, preventDefault() {} });
(winListeners.mousemove || []).forEach((fn) => fn({ clientX: 400, clientY: 240 }));
(winListeners.mouseup || []).forEach((fn) => fn());
if (!big._yRange || !(big._yRange.lo > loBefore)) fail("纯垂直向下拖拽未上移价格视野");
if (byId["c-autoy-btn"].hidden !== false) fail("手动纵轴后自动纵轴复位按钮未显示");

// 对数纵轴极限平移钳位保护（不下溢为 0 或 NaN）
const logShifted = global.DeskChartTrading.computeShiftedYRange(40, 50, -50000, { ph: 400, topInset: 10, botInset: 10, scaleY: 1, log: true });
if (!isFinite(logShifted.lo) || logShifted.lo < 0.0001 || !(logShifted.hi > logShifted.lo)) {
  fail("对数纵轴极限平移未钳位: " + JSON.stringify(logShifted));
}

// 点击远端挂单边缘浮标一键居中到 52.50
global.DeskChart.centerYOnPrice(big, 52.50);
if (!(big._yRange.lo < 52.50 && big._yRange.hi > 52.50)) fail("centerYOnPrice 未将 52.50 居中进视野");
global.DeskChart.resetChartY(big);
if (big._yRange !== null || byId["c-autoy-btn"].hidden !== true) fail("resetChartY 未恢复自动纵轴");

// 4) 校验挂单拖拽改价透传 nextLimitPrice；Escape 中止拖拽；点击 ✕ 走撤单确认；挂单被撤松手零改单
const fakePill = { getAttribute(k) { return k === "data-ord-key" ? "d_dr1_101" : null; }, closest(s) { return s === "[data-ord-key]" ? this : null; } };
byId["c-ord-layer"].dispatch("mousedown", { button: 0, clientY: 100, target: fakePill, stopPropagation() {}, preventDefault() {} });
(winListeners.mousemove || []).forEach((fn) => fn({ clientY: 140 }));
(winListeners.mouseup || []).forEach((fn) => fn());
if (calls.amend.length !== 1 || !(calls.amend[0].nextLimitPrice > 0) || calls.amend[0].limitPrice !== 47.80) {
  fail("拖拽挂单未透传原价与 nextLimitPrice: " + JSON.stringify(calls.amend));
}

// 不拖只点：露出小卡，不发改单；再点收起
const tap = () => { byId["c-ord-layer"].dispatch("mousedown", { button: 0, clientY: 100, target: fakePill, stopPropagation() {}, preventDefault() {} }); (winListeners.mouseup || []).forEach((fn) => fn()); };
tap();
if (calls.amend.length !== 1 || byId["c-ord-layer"].innerHTML.indexOf('data-ord-cancel="d_dr1_101"') < 0) fail("点标签没有露出改价撤单小卡");
tap();
if (byId["c-ord-layer"].innerHTML !== "") fail("再点一下小卡没收起");

// Escape 中止拖拽改价 -> 松手零改单
byId["c-ord-layer"].dispatch("mousedown", { button: 0, clientY: 100, target: fakePill, stopPropagation() {}, preventDefault() {} });
(winListeners.mousemove || []).forEach((fn) => fn({ clientY: 135 }));
if (!big._cancelOrderDrag || !big._cancelOrderDrag()) fail("Escape 未中止拖拽改价");
(winListeners.mouseup || []).forEach((fn) => fn());
if (calls.amend.length !== 1) fail("Escape 中止后松手仍发起了改单");

// 点击胶囊 ✕ 调起 OrderHub.cancelOrder
const fakeX = { getAttribute(k) { return k === "data-ord-cancel" ? "d_dr1_101" : null; }, closest(s) { return s === "[data-ord-cancel]" ? this : null; } };
byId["c-ord-layer"].dispatch("mousedown", { button: 0, target: fakeX, stopPropagation() {}, preventDefault() {} });
if (calls.cancel.length !== 1 || calls.cancel[0].draftId !== "dr1") fail("点击胶囊 ✕ 未触发 OrderHub.cancelOrder");

// 拖拽期间挂单被撤 -> 松手必须零改单请求
byId["c-ord-layer"].dispatch("mousedown", { button: 0, clientY: 100, target: fakePill, stopPropagation() {}, preventDefault() {} });
(winListeners.mousemove || []).forEach((fn) => fn({ clientY: 130 }));
global.DeskChart.syncHoldingsFromSnapshot({ positions: [], open_orders: [], fills: [] }, "CRWV");
(winListeners.mouseup || []).forEach((fn) => fn());
if (calls.amend.length !== 1) fail("拖拽中挂单已撤但松手仍发起了改单");

// 5) 校验季 K 自然周期分桶（bar.date 为季末也能匹配季初成交）
const qBars = [{ date: "2026-03-31", open: 40, high: 50, low: 39, close: 48 }];
const qMatched = global.DeskChartTrading.matchFillsToBars(qBars, [
  { exec_id: "q1", side: "BUY", qty: 10, price: 41, date_et: "2026-01-05", hm_et: "10:00", us_session: "2026-01-05" }
], "quarter", true);
if (qMatched.length !== 1 || qMatched[0].idx !== 0) fail("季 K 自然周期分桶匹配失败");

console.log(JSON.stringify({ ok: true }));
"""
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "TRADING_JS": str(WEB / "static" / "desk-chart-trading.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_stock_chart_clean_autoy_rth_and_live_quote_sync(tmp_path):
    """回归：多周期跨日安全 live_chart_bar、DetailFeed 活跃历史直推判定、分时纵轴去波动带压平与前端双推去重锁步。"""
    from datetime import datetime
    from ibkr_engine.clock import ET
    from ibkr_engine.ib.detail_feed import DetailFeed
    from ibkr_engine.stock_detail import live_chart_bar

    # 1) 后端 live_chart_bar：5min 跨桶、day 仅盘中更新、20:30 日切休市禁生柱、21:15 夜盘归下一交易日
    s5 = [{"date": "2026-10-05", "time": "10:00", "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.5, "ref": 100.0, "session_date": "2026-10-05"}]
    b_same = live_chart_bar(s5, 101.8, datetime(2026, 10, 5, 10, 3, tzinfo=ET), view="5min", use_rth=1)
    assert b_same is not None and b_same["append"] is False and b_same["time"] == "10:00" and b_same["high"] == 101.8
    b_next = live_chart_bar(s5, 102.0, datetime(2026, 10, 5, 10, 5, tzinfo=ET), view="5min", use_rth=1)
    assert b_next is not None and b_next["append"] is True and b_next["time"] == "10:05"
    assert live_chart_bar(s5, 102.0, datetime(2026, 10, 5, 16, 5, tzinfo=ET), view="5min", use_rth=1) is None
    assert live_chart_bar(s5, 102.0, datetime(2026, 10, 5, 20, 30, tzinfo=ET), view="intraday", use_rth=0) is None
    # 单日分时不跨日串柱（周一 21:15 属周二交易日，不追加到周一分时）；五日图与周二夜盘同交易日正常追加
    assert live_chart_bar(s5, 102.5, datetime(2026, 10, 5, 21, 15, tzinfo=ET), view="intraday", use_rth=0) is None
    b_ovn_d5 = live_chart_bar(s5, 102.5, datetime(2026, 10, 5, 21, 15, tzinfo=ET), view="d5", use_rth=0)
    assert b_ovn_d5 is not None and b_ovn_d5["append"] is True and b_ovn_d5["session"] == "overnight" and b_ovn_d5["session_date"] == "2026-10-06"
    s_ovn = [{"date": "2026-10-05", "time": "21:10", "open": 102.0, "high": 102.2, "low": 101.9, "close": 102.1, "ref": 100.5, "session_date": "2026-10-06"}]
    b_ovn_same = live_chart_bar(s_ovn, 102.6, datetime(2026, 10, 6, 0, 5, tzinfo=ET), view="intraday", use_rth=0)
    assert b_ovn_same is not None and b_ovn_same["append"] is True and b_ovn_same["time"] == "00:05" and b_ovn_same["session_date"] == "2026-10-06"
    sday = [{"date": "2026-10-05", "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "ref": 99.5}]
    assert live_chart_bar(sday, 103.0, datetime(2026, 10, 5, 11, 0, tzinfo=ET), view="day", use_rth=1)["high"] == 103.0
    assert live_chart_bar(sday, 103.0, datetime(2026, 10, 5, 17, 0, tzinfo=ET), view="day", use_rth=0) is None

    # 2) DetailFeed 活跃详情历史请求判定（活跃标的可 force=True，后台回填不 force）
    now_t = [100.0]
    feed = DetailFeed(tmp_path, clock=lambda: now_t[0], wall=lambda: 1700000000.0)
    feed.want("AAPL", 0, now=100.0, chart="intraday", use_rth=0)
    st_aapl = feed._get("AAPL")
    feed._by_req[501] = ("AAPL", "bars")
    assert feed.is_active_hist_req(501) is True
    st_aapl.wanted_at = 0.0
    assert feed.is_active_hist_req(501) is False

    # 3) 前端 Node VM：Auto-Y 默认不被 dayBands 撑平、s-nav 分时全显隐藏、s-rangebar 分时隐藏、ingestLiveQuote 去重与切股丢弃
    node = shutil.which("node")
    assert node, "需要 node"
    script = r"""
const fs = require("fs");
const vm = require("vm");
function fail(msg) { console.error(msg); process.exit(1); }

const byId = {};
function makeEl(id) {
  const el = {
    id, hidden: false, disabled: false, isConnected: true, clientWidth: 960, clientHeight: 480,
    innerHTML: "", textContent: "", style: {}, attrs: {}, children: [], _l: {},
    classList: { _s: new Set(), add(c){this._s.add(c);}, remove(c){this._s.delete(c);}, toggle(c,f){const on=f==null?!this._s.has(c):!!f; if(on)this._s.add(c); else this._s.delete(c); return on;}, contains(c){return this._s.has(c);} },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    addEventListener(t, fn) { (this._l[t] || (this._l[t] = [])).push(fn); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    appendChild(c) { this.children.push(c); return c; },
  };
  if (id) byId[id] = el;
  return el;
}
["vStock", "s-pane", "s-ctools", "s-rth-tip", "s-info", "big-chart", "c-jump-live", "c-measure-tip", "s-nav", "s-rangebar", "s-periods"].forEach(makeEl);
const rafQueue = [];
global.window = global;
global.addEventListener = () => {};
global.removeEventListener = () => {};
global.location = { hash: "" };
global.document = {
  hidden: false,
  readyState: "complete",
  getElementById: (id) => byId[id] || null,
  createElement: () => makeEl(""),
  addEventListener() {},
  removeEventListener() {},
  body: makeEl("body"),
};
global.localStorage = { _m: {}, getItem(k){return this._m[k]??null;}, setItem(k,v){this._m[k]=String(v);} };
global.sessionStorage = { _m: {}, getItem(k){return this._m[k]??null;}, setItem(k,v){this._m[k]=String(v);} };
global.requestAnimationFrame = (fn) => { rafQueue.push(fn); return rafQueue.length; };
global.window._sTab = "图表";

vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

const bars = [];
for (let i = 0; i < 60; i++) {
  const px = 350 + Math.sin(i / 8) * 1.8;
  bars.push({ date: "2026-12-09", time: "09:" + String(i).padStart(2, "0"), open: px, high: px + 0.2, low: px - 0.2, close: px, avg: 350.1, volume: 10000, ref: 354.0 });
}
const chart = { view: "intraday", style: "line", prev_close: 354.0, bands: { low1: 338.0, high1: 368.0 } };

// 默认 showBands=false：纵轴不被 368.0 撑开，且昨收右对齐
const svgTight = global.StockDetail.chartSvg(bars, chart, 0, { w: 960, h: 480, showBands: false });
const hiTight = Number(svgTight.match(/data-hi="([^"]+)"/)[1]);
if (!(hiTight < 357)) fail("分时默认 Auto-Y 仍被 dayBands 撑平: hi=" + hiTight);
if (svgTight.indexOf('text-anchor="end"') < 0 || svgTight.indexOf(">昨收</text>") < 0) fail("昨收标签未右对齐");

// 显式 showBands=true：允许波动带进入视野
const svgBand = global.StockDetail.chartSvg(bars, chart, 0, { w: 960, h: 480, showBands: true });
const hiBand = Number(svgBand.match(/data-hi="([^"]+)"/)[1]);
if (!(hiBand >= 368)) fail("开启 showBands 后未包含波动带上沿: hi=" + hiBand);

// DeskChart：分时全显自动隐藏 s-nav 与 s-rangebar，ingestLiveQuote 去重与切股丢弃
const big = byId["big-chart"];
big._symbol = "AAPL";
big._view = "intraday";
big._rth = 0;
global.DeskChart.drawChart(big, bars, chart, { w: 960, h: 480 });
if (byId["s-nav"].hidden !== true) fail("分时全显时 s-nav 未自动隐藏");
if (byId["s-rangebar"].hidden !== true) fail("分时视图下 s-rangebar 未隐藏");

// 切股旧帧 MSFT 必须丢弃；空 sess 与跨交易日旧柱必须拦截
if (global.DeskChart.ingestLiveQuote("MSFT", { last: 400.0 }, { kind: "rth", extended: false, closed: false, trade_date: "2026-12-09" }) !== false) {
  fail("切股旧帧未被丢弃");
}
if (global.DeskChart.ingestLiveQuote("AAPL", { last: 351.23 }, null) !== false) {
  fail("空 sess 未被拦截");
}
if (global.DeskChart.ingestLiveQuote("AAPL", { last: 351.23 }, { kind: "rth", extended: false, closed: false, trade_date: "2026-12-10" }) !== false) {
  fail("跨交易日旧末根未被拦截");
}
// 合法 AAPL 实时价写入 + 同价去重
if (global.DeskChart.ingestLiveQuote("AAPL", { last: 351.23 }, { kind: "post", extended: true, closed: false, trade_date: "2026-12-09" }) !== true) {
  fail("合法全时段盘后实时价未进入图表");
}
if (global.DeskChart.ingestLiveQuote("AAPL", { last: 351.23 }, { kind: "post", extended: true, closed: false, trade_date: "2026-12-09" }) !== false) {
  fail("同价双推未去重");
}
while (rafQueue.length) rafQueue.shift()();
if (big._fullBars[big._fullBars.length - 1].close !== 351.23) fail("rAF 后末根价格未更新");

// 仅盘中且盘后时段：禁改 RTH 柱并弹出 #s-rth-tip
global.DeskChart.setPrefs({ rthOnly: true });
big._rth = 1;
if (global.DeskChart.ingestLiveQuote("AAPL", { last: 349.50 }, { kind: "post", extended: true, closed: false }) !== false) {
  fail("仅盘中模式下盘后价非法修改了盘中柱");
}
if (byId["s-rth-tip"].hidden !== false) fail("仅盘中遭遇盘后活跃成交时未显示一键切全时段提示条");

console.log(JSON.stringify({ ok: true }));
"""
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_unified_live_price_blue_line_clamping_and_quote_store_in_node():
    node = shutil.which("node")
    assert node, "需要 node"
    script = r"""
const fs = require("fs");
const vm = require("vm");
function fail(msg) { console.error(msg); process.exit(1); }

const byId = {};
function makeEl(id) {
  const el = {
    id, hidden: false, disabled: false, isConnected: true, clientWidth: 960, clientHeight: 480,
    innerHTML: "", textContent: "", style: {}, attrs: {}, children: [], _l: {},
    classList: { _s: new Set(), add(c){this._s.add(c);}, remove(c){this._s.delete(c);}, toggle(c,f){const on=f==null?!this._s.has(c):!!f; if(on)this._s.add(c); else this._s.delete(c); return on;}, contains(c){return this._s.has(c);} },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    addEventListener(t, fn) { (this._l[t] || (this._l[t] = [])).push(fn); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    appendChild(c) { this.children.push(c); return c; },
  };
  if (id) byId[id] = el;
  return el;
}
["vStock", "s-pane", "s-ctools", "s-rth-tip", "s-info", "big-chart", "c-jump-live", "c-measure-tip", "s-nav", "s-rangebar", "s-periods", "gch-AAPL"].forEach(makeEl);
const rafQueue = [];
global.window = global;
global.addEventListener = () => {};
global.removeEventListener = () => {};
global.location = { hash: "" };
global.document = {
  hidden: false,
  readyState: "complete",
  getElementById: (id) => byId[id] || null,
  createElement: () => makeEl(""),
  addEventListener() {},
  removeEventListener() {},
  body: makeEl("body"),
};
global.localStorage = { _m: {}, getItem(k){return this._m[k]??null;}, setItem(k,v){this._m[k]=String(v);} };
global.sessionStorage = { _m: {}, getItem(k){return this._m[k]??null;}, setItem(k,v){this._m[k]=String(v);} };
global.requestAnimationFrame = (fn) => { rafQueue.push(fn); return rafQueue.length; };
global.window._sTab = "图表";

vm.runInThisContext(fs.readFileSync(process.env.DESK_TABLE_JS, "utf8"), { filename: "desk-table.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

// 1) DeskTable.ingestQuotes：单调 quote_ts 拒收迟到旧包 + 跨日显式空值清理
const mirror = {};
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 2000, rows: [{ symbol: "AAPL", last: 210.5, prev: 200.0, post: 210.5, post_label: "盘后" }] }, mirror);
if (mirror.AAPL.last !== 210.5 || mirror.AAPL.post !== 210.5) fail("新报价未写入 sharedQuotes");
// 迟到旧包 quote_ts=1500 必须被拦截
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 1500, rows: [{ symbol: "AAPL", last: 205.0, prev: 200.0 }] }, mirror);
if (mirror.AAPL.last !== 210.5) fail("迟到旧包覆盖了最新报价");
// 跨日日切空值必须清空残留 post / post_label
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 3000, rows: [{ symbol: "AAPL", last: 212.0, prev: 210.0, post: null, post_label: "" }] }, mirror);
if (mirror.AAPL.post !== null || mirror.AAPL.post_label !== "") fail("跨日显式空值未清理残留盘后字段");

// 2) 向左平移查看历史低价视口（100..105）而当前最新价为 212.0：蓝线必须贴顶显示 ↑ 212.00，不压扁历史纵轴，且不画悬空 sd-last-dot
const histBars = [];
for (let i = 0; i < 60; i++) {
  const px = i < 40 ? 100 + (i % 5) : 200 + (i - 40) * 0.6;
  histBars.push({ date: "2026-12-09", time: "10:" + String(i).padStart(2, "0"), open: px, high: px + 0.5, low: px - 0.5, close: px, volume: 1000, ref: 200.0 });
}
const big = byId["big-chart"];
big._symbol = "AAPL";
big._view = "intraday";
big._rth = 0;
global.DeskChart.drawChart(big, histBars, { view: "intraday", style: "line", prev_close: 102.0 }, { w: 960, h: 480 });
// 强制切到历史左半区 [0, 30]
big._winF = { start: 0, end: 30 };
big._pinnedRight = false;
global.DeskChart.redrawZoomedChart(big);
const svgHist = big.innerHTML;
const hiHist = Number(svgHist.match(/data-hi="([^"]+)"/)[1]);
if (hiHist > 120) fail("历史视口纵轴被远端最新价撑平: hi=" + hiHist);
if (svgHist.indexOf("↑ 212.00") < 0) fail("越界最新价未在左侧胶囊贴顶显示 ↑ 212.00");
if (svgHist.indexOf("sd-last-clamped") < 0) fail("越界蓝虚线缺少 sd-last-clamped 标记");
if (svgHist.indexOf("sd-last-dot") >= 0) fail("历史视口越界时不应绘制悬空 sd-last-dot");

// 3) 仅盘中遇盘后新价：不篡改 RTH 柱收盘价（return false），但触发 rAF 更新蓝色最新价线到 215.80
big._winF = { start: 0, end: histBars.length };
big._pinnedRight = true;
big._rth = 1;
const tailBefore = big._fullBars[big._fullBars.length - 1].close;
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 4000, rows: [{ symbol: "AAPL", last: 215.8, post: 215.8, prev: 210.0 }] }, mirror);
const barMutated = global.DeskChart.ingestLiveQuote("AAPL", mirror.AAPL, { kind: "post", extended: true, closed: false, trade_date: "2026-12-09" });
if (barMutated !== false) fail("仅盘中模式下盘后价非法修改了 RTH 柱");
while (rafQueue.length) rafQueue.shift()();
if (big._fullBars[big._fullBars.length - 1].close !== tailBefore) fail("仅盘中模式下 RTH 柱收盘价被篡改");
if (big.innerHTML.indexOf("215.80") < 0) fail("仅盘中模式下蓝色最新价胶囊未同步显示盘后最新价 215.80");

// 4) 多图微图 #gch-AAPL：尺寸未变但最新价变更时，redrawGridChart 必须重绘并同步最新价胶囊
const mini = byId["gch-AAPL"];
mini.clientWidth = 300;
mini.clientHeight = 120;
mini._symbol = "AAPL";
mini._view = "intraday";
global.DeskChart.drawChart(mini, histBars, { view: "intraday", style: "line", prev_close: 210.0 }, { w: 300, h: 120 });
if (mini.innerHTML.indexOf("215.80") < 0) fail("多图微图首次绘制未显示统一最新价 215.80");
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5000, rows: [{ symbol: "AAPL", last: 218.25, prev: 210.0 }] }, mirror);
mini._fixedBox = null;
global.DeskChart.redrawGridChart("AAPL", false);
if (mini.innerHTML.indexOf("218.25") < 0) fail("多图微图在尺寸未变时未随最新价更新胶囊 218.25");

// 5) trade_date 单调守卫 + 跨日清理非新批次旧行 + clearQuotes 清理且不被 syncMirror 复活 + quotePriceTip
Object.assign(mirror.AAPL, { open: 211, high: 219, vol: 700 });
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5100, session: { trade_date: "2026-12-10" }, rows: [{ symbol: "OLDX", last: 100.0, prev: 99.0, vol: 5000, iv: 45.0, last_ts: 1796944020, label: "盘后", price_source: "session", price_date: "2026-12-10" }] }, mirror);
if (!mirror.OLDX || mirror.OLDX.last !== 100.0) fail("OLDX 应写入 mirror");
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5200, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "AAPL", last: 219.0, prev: null, iv: null, open: null, high: null, vol: null }] }, mirror);
if (mirror.OLDX || global.DeskTable.getQuote("OLDX")) fail("跨日翻转未清理旧日遗留标的 OLDX");
if (mirror.AAPL.prev !== null || mirror.AAPL.iv !== null) fail("显式 null 未清理 prev/iv");
if (mirror.AAPL.open !== null || mirror.AAPL.high !== null || mirror.AAPL.vol !== null) fail("换了交易日，昨天的开高低量没清掉: " + JSON.stringify(mirror.AAPL));
const staleRet = global.DeskTable.ingestQuotes({ ok: true, quote_ts: 9999, session: { trade_date: "2026-12-10" }, rows: [{ symbol: "OLDX", last: 999.0 }] }, mirror);
if (!staleRet || !staleRet.staleBatch) fail("旧 trade_date 批次未返回 staleBatch 标记");
if (mirror.OLDX || global.DeskTable.getQuote("OLDX")) fail("旧 trade_date 迟到包污染了新日行情");
if (global.DeskTable.getViewGen() < 1) fail("quoteViewGen 初始必须 >= 1，避免首屏切页绕过代数守卫");
// syncMirror 在无关标的新批次到来时不得用 sharedQuotes 的旧 quote_ts 覆盖 mirror 中由详情写入的较新 AAPL 报价
mirror.AAPL = { symbol: "AAPL", last: 225.0, quote_ts: 9000 };
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5500, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "NVDA", last: 140.0 }] }, mirror);
if (!mirror.AAPL || mirror.AAPL.last !== 225.0 || mirror.AAPL.quote_ts !== 9000) fail("syncMirror 用 sharedQuotes 旧缓存覆盖了 AAPL 较新详情报价");
// 仅在详情页写入、尚未进入 sharedQuotes 的镜像标的不应在无关标的新批次到来时被误删
mirror.DETONLY = { symbol: "DETONLY", last: 88.0, quote_ts: 9500 };
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5600, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "NVDA", last: 141.0 }] }, mirror);
if (!mirror.DETONLY || mirror.DETONLY.last !== 88.0) fail("syncMirror 误删了仅由详情页写入 mirror 的 DETONLY");
// 等时间戳无关更新不得抹掉 mirror 上的详情扩展字段；precomputed changedMap 不得用更旧 quote_ts 覆盖 mirror 新详情
// 今开、最高、最低来自详情那一路；列表那一路这几项是空的，同一天不能把它们抹掉（不然页面来回跳）
{
  const day = { trade_date: "2026-12-11" }, blank = { open: null, high: null, low: null, vol: null, amt: null };
  const full = { open: 50.5, high: 52, low: 49, vol: 900, amt: 45000 };
  const m2 = { FLIK: Object.assign({ symbol: "FLIK", last: 51, quote_ts: 5650 }, full) };
  const same = (q) => Object.keys(full).every((k) => q[k] === full[k]);
  global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5660, session: day, rows: [Object.assign({ symbol: "FLIK", last: 51.2 }, blank)] }, m2);
  if (!same(m2.FLIK) || m2.FLIK.last !== 51.2) throw new Error("空值抹掉了今开最高最低: " + JSON.stringify(m2.FLIK));
  const again = global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5670, session: day, rows: [Object.assign({ symbol: "FLIK", last: 51.2 }, blank)] }, m2);
  if (again.changedSymbols.FLIK) throw new Error("没变也报有变化，会一直重画");
  // 详情先写进页面、没带时间戳，下一包也不能抹掉
  const m3 = { FLIK: Object.assign({}, m2.FLIK, { high: 53 }) };
  global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5680, session: day, rows: [Object.assign({ symbol: "FLIK", last: 51.3 }, blank, { low: 48 })] }, m3);
  if (m3.FLIK.low !== 48 || m3.FLIK.open !== 50.5) throw new Error("新值要盖上、空值不能盖: " + JSON.stringify(m3.FLIK));
  // 底栏指数那几只走另一段代码，也不能被空值抹掉
  const m4 = { SPYX: Object.assign({ symbol: "SPYX", last: 51, quote_ts: 5650 }, full) };
  const idx = Object.assign({ symbol: "SPYX", last: 51.4 }, blank);
  global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5690, session: day, rows: [idx], indices: [idx] }, m4);
  if (!same(m4.SPYX) || m4.SPYX.last !== 51.4) throw new Error("指数的开高低被抹掉: " + JSON.stringify(m4.SPYX));
}
{
  // 两份页面各自轮询：第一份先翻到新交易日，第二份再来时不能把昨天的开高低带回来
  const old = { trade_date: "2026-12-11" }, next = { trade_date: "2026-12-12" }, a = {}, b = {}, shared = global.DeskTable;
  vm.runInThisContext(fs.readFileSync(process.env.DESK_TABLE_JS, "utf8")); // 单独一份，别把日期翻到后面的用例里
  const T = global.DeskTable;
  global.DeskTable = shared;
  T.ingestQuotes({ ok: true, quote_ts: 5691, session: old, rows: [{ symbol: "TWOM", last: 9, open: 8, high: 10, low: 7, vol: 5, amt: 45 }] }, a);
  T.ingestQuotes({ ok: true, quote_ts: 5692, session: old, rows: [{ symbol: "TWOM", last: 9, open: 8, high: 10, low: 7, vol: 5, amt: 45 }] }, b);
  a.TWOM = Object.assign({}, a.TWOM); b.TWOM = Object.assign({}, b.TWOM);
  const empty = { symbol: "TWOM", last: 9, open: null, high: null, low: null, vol: null, amt: null };
  T.ingestQuotes({ ok: true, quote_ts: 5693, session: next, rows: [empty] }, a);
  T.ingestQuotes({ ok: true, quote_ts: 5694, session: next, rows: [empty] }, b);
  T.ingestQuotes({ ok: true, quote_ts: 5695, session: next, rows: [empty] }, a);
  if ([a, b].some((m) => m.TWOM.high != null || m.TWOM.open != null || m.TWOM.vol != null)) throw new Error("昨天的开高低又回来了: " + JSON.stringify([a.TWOM, b.TWOM]));
  // 详情那一路把昨天的行原样送回来，不能标成今天的，下一包空值要能清掉
  T.ingestQuotes({ ok: true, quote_ts: 5696, session: next, rows: [{ symbol: "TWOM", last: 9, high: 10, day: "2026-12-11" }] }, a);
  T.ingestQuotes({ ok: true, quote_ts: 5697, session: next, rows: [empty] }, a);
  if (a.TWOM.high != null) throw new Error("昨天的行被标成了今天: " + JSON.stringify(a.TWOM));
}
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5700, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "META", last: 500.0 }] }, mirror);
mirror.META = { ...mirror.META, bid_size: 75 };
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5701, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "NVDA", last: 142.0 }] }, mirror);
if (!mirror.META || mirror.META.bid_size !== 75) fail("等时间戳无关批次抹掉了 mirror.META.bid_size");
mirror.META = { symbol: "META", last: 520.0, quote_ts: 6000, bid_size: 99 };
const staleMetaBatch = global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5800, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "META", last: 495.0 }] });
global.DeskTable.ingestQuotes(null, mirror, staleMetaBatch);
if (!mirror.META || mirror.META.last !== 520.0 || mirror.META.quote_ts !== 6000) fail("changedMap 旧 quote_ts 覆盖了较新 mirror.META");
// indices 更新不得因 sharedQueries 有旧 quote_ts(100) 而用 102 覆盖 mirror(105)；等时间戳仅 vol 变化经 precomputed 不得将 mirror.bid_size 刷成 null
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 100, session: { trade_date: "2026-12-11" }, rows: [], indices: [{ symbol: "DIA", last: 400.0 }] }, {});
mirror.DIA = { symbol: "DIA", last: 405.0, quote_ts: 105 };
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 102, session: { trade_date: "2026-12-11" }, rows: [], indices: [{ symbol: "DIA", last: 402.0 }] }, mirror);
if (!mirror.DIA || mirror.DIA.last !== 405.0 || mirror.DIA.quote_ts !== 105) fail("indices 旧 quote_ts(102) 覆盖了较新 mirror.DIA(105)");
const eqVol1 = global.DeskTable.ingestQuotes({ ok: true, quote_ts: 6100, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "EQV", last: 50.0, vol: 10, bid_size: null }] });
mirror.EQV = { ...eqVol1.quotes.EQV, bid_size: 42 };
const eqVol2 = global.DeskTable.ingestQuotes({ ok: true, quote_ts: 6100, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "EQV", last: 50.0, vol: 20, bid_size: null }] });
global.DeskTable.ingestQuotes(null, mirror, eqVol2);
if (!mirror.EQV || mirror.EQV.vol !== 20 || mirror.EQV.bid_size !== 42) fail("等时间戳放量 precomputed 覆盖把 bid_size 抹成 null: " + JSON.stringify(mirror.EQV));
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5300, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "TEMP", last: 50.0 }, { symbol: "HELD", last: 80.0 }] }, mirror);
global.DeskTable.clearQuotes(["HELD"], mirror);
if (mirror.TEMP || global.DeskTable.getQuote("TEMP")) fail("clearQuotes 未清除非保留标的 TEMP");
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 5299, session: { trade_date: "2026-12-11" }, rows: [], indices: [{ symbol: "TEMP", last: 199.0 }] }, mirror);
if (mirror.TEMP || global.DeskTable.getQuote("TEMP")) fail("clearQuotes 后在途旧 indices 复活了已清标的 TEMP");
if (!mirror.HELD || mirror.HELD.last !== 80.0) fail("clearQuotes 误删了保留持仓 HELD");
const tipLive = global.DeskTable.cells.quotePriceTip({ last: 327.23, label: "盘后", last_ts: 1796944020, price_date: "2026-12-10", price_source: "session" });
if (tipLive.indexOf("盘后成交") < 0 || tipLive.indexOf("美东") < 0) fail("quotePriceTip 缺少盘后成交美东时间: " + tipLive);
const tipEmpty = global.DeskTable.cells.quotePriceTip({});
if (tipEmpty !== "待获取实时报价") fail("空报价提示错误: " + tipEmpty);

// 6) 在线过期 CBRS (price_source="none" & chart.live_price=null)：图表绝不擅自读取末尾日 K 100.69 画实时价蓝线
const cbrsMirror = {};
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 7000, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: null, price_source: "none" }] }, cbrsMirror);
const cbrsBars = [{ date: "2026-12-03", open: 99, high: 101, low: 98, close: 100.0, volume: 100 }, { date: "2026-12-04", open: 100, high: 101, low: 99, close: 100.69, volume: 100 }];
big._symbol = "CBRS";
big._liveQuote = null;
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: null, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("在线过期 CBRS 仍绘制了实时价蓝线: " + big.innerHTML);

// 7) 离线 stale_cache=100.69 + 显式 chart.live_price=null 不画蓝线；已有实盘蓝线收到较新 price_source="none" 推送后必须清掉蓝线
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 7100, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: 100.69, price_source: "stale_cache", stale: true }] }, cbrsMirror);
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: null, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("stale_cache 在显式 live_price=null 下仍画了蓝线: " + big.innerHTML);
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 7200, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: 101.5, price_source: "session" }] }, cbrsMirror);
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: 101.5, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") < 0) fail("正常实盘未画蓝线");
big._past = true;  // 已截止的计划：有实时价也不画
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: 101.5, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("已截止的图画了实时价");
const pastBars = JSON.stringify(big._bars);
global.DeskChart.ingestLiveQuote("CBRS", { symbol: "CBRS", last: 109.5, price_source: "session", quote_ts: 7250 }, { kind: "rth", closed: false, trade_date: "2026-12-04" });
while (rafQueue.length) rafQueue.shift()();
if (big.innerHTML.indexOf("sd-last-line") >= 0 || JSON.stringify(big._bars) !== pastBars || big._liveQuote) fail("已截止的图收了推来的现价");
big._past = false;
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: 101.5, prev_close: 100.0 }, { w: 960, h: 480 });
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 7300, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: null, price_source: "none" }] }, cbrsMirror);
global.DeskChart.ingestLiveQuote("CBRS", { symbol: "CBRS", last: null, price_source: "none", quote_ts: 7300 }, { kind: "post", closed: false, trade_date: "2026-12-11" });
while (rafQueue.length) rafQueue.shift()();
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("收到较新 none 更新后未清除旧实时价蓝线: " + big.innerHTML);
// 迟到旧图响应携带 live_price=101.50 但最新统一态为 price_source="none" (suppressLivePrice=true) 时不得重画 101.50
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: 101.5, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("迟到 live_price 响应覆盖了较新 price_source=none 状态: " + big.innerHTML);

// 8) 最新统一态为 stale_cache=100.69 时，迟到 live_price=101.50 图响应同样不得以 100.69 或 101.50 重画实时价蓝线；bar_close=90 不得把主图/多图今日分时柱压成 low=90/close=90
global.DeskTable.ingestQuotes({ ok: true, quote_ts: 7400, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: 100.69, price_source: "stale_cache", stale: true }] }, cbrsMirror);
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: 101.5, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("stale_cache=100.69 下迟到 live_price=101.50 恢复了实时价蓝线: " + big.innerHTML);

const aaplIntraday = [{ date: "2026-12-11", time: "10:04", ts: "2026-12-11 10:04", open: 106, high: 111, low: 105, close: 110, volume: 1000, session: "rth", session_date: "2026-12-11" }];
big._symbol = "AAPL";
big._view = "intraday";
big._rth = 0;
global.DeskChart.drawChart(big, JSON.parse(JSON.stringify(aaplIntraday)), { view: "intraday", style: "kline", prev_close: 90 }, { w: 960, h: 480 });
const barClosePayload = { symbol: "AAPL", last: 90, prev: 90, price_source: "bar_close", price_date: "2026-12-10", label: "收盘", quote_ts: 9000 };
global.DeskChart.ingestLiveQuote("AAPL", barClosePayload, { kind: "rth", closed: false, trade_date: "2026-12-11" });
while (rafQueue.length) rafQueue.shift()();
const mainLastBar = big._fullBars[big._fullBars.length - 1];
if (mainLastBar.low !== 105 || mainLastBar.close !== 110) fail("主图被昨日 bar_close=90 压坏今日分时 K 线: " + JSON.stringify(mainLastBar));

const gridEl = byId["gch-AAPL"];
gridEl._symbol = "AAPL";
gridEl._view = "intraday";
gridEl._rth = 0;
gridEl._bars = JSON.parse(JSON.stringify(aaplIntraday));
gridEl._fullBars = JSON.parse(JSON.stringify(aaplIntraday));
gridEl._chartMeta = { view: "intraday", style: "kline", prev_close: 90 };
global.DeskChart.redrawGridChart("AAPL", true, barClosePayload, { kind: "rth", closed: false, trade_date: "2026-12-11" });
const gridLastBar = gridEl._fullBars[gridEl._fullBars.length - 1];
if (gridLastBar.low !== 105 || gridLastBar.close !== 110) fail("多图被昨日 bar_close=90 压坏今日分时 K 线: " + JSON.stringify(gridLastBar));

// 9) 首笔盘后成交 90 不得篡改末根 RTH 柱；d5 未拉到今日柱时不得篡改昨日柱；周日 21:05 ET 夜盘(日历日周日 vs 周一交易日)必须更新夜盘柱；live_price=null 图推送须压住旧 101.50 蓝线
global.DeskChart.drawChart(big, JSON.parse(JSON.stringify(aaplIntraday)), { view: "intraday", style: "kline", prev_close: 90 }, { w: 960, h: 480 });
global.DeskChart.ingestLiveQuote("AAPL", { symbol: "AAPL", last: 90, post: 90, price_source: "verified_last", price_date: "2026-12-11", label: "盘后", quote_ts: 9100 }, { kind: "post", closed: false, trade_date: "2026-12-11" });
while (rafQueue.length) rafQueue.shift()();
if (big._fullBars[big._fullBars.length - 1].low !== 105 || big._fullBars[big._fullBars.length - 1].close !== 110) {
  fail("首笔盘后 90 篡改了末根 RTH 收盘柱: " + JSON.stringify(big._fullBars[big._fullBars.length - 1]));
}
big._view = "d5";
global.DeskChart.drawChart(big, [{ date: "2026-12-10", time: "15:59", open: 108, high: 111, low: 108, close: 110, volume: 1000, session: "rth", session_date: "2026-12-10" }], { view: "d5", style: "kline", prev_close: 100 }, { w: 960, h: 480 });
global.DeskChart.ingestLiveQuote("AAPL", { symbol: "AAPL", last: 90, price_source: "verified_last", price_date: "2026-12-11", label: "盘中", quote_ts: 9200 }, { kind: "rth", closed: false, trade_date: "2026-12-11" });
while (rafQueue.length) rafQueue.shift()();
if (big._fullBars[0].close !== 110) fail("d5 视图昨日末根被今日成交篡改");

const sunOvnBar = [{ date: "2026-12-13", time: "21:05", ts: "2026-12-13 21:05", open: 109, high: 111, low: 108, close: 110, volume: 200, session: "overnight", session_date: "2026-12-14" }];
const sunTs = Math.floor(new Date("2026-12-14T02:05:00Z").getTime() / 1000);
big._view = "intraday";
global.DeskChart.drawChart(big, sunOvnBar, { view: "intraday", style: "kline", prev_close: 105 }, { w: 960, h: 480 });
const ovnOk = global.DeskChart.ingestLiveQuote("AAPL", { symbol: "AAPL", last: 115, night: 115, last_ts: sunTs, price_source: "verified_last", price_date: "2026-12-13", label: "夜盘", quote_ts: 9300 }, { kind: "overnight", closed: false, trade_date: "2026-12-14" });
while (rafQueue.length) rafQueue.shift()();
if (!ovnOk || big._fullBars[big._fullBars.length - 1].close !== 115) fail("周日 21:05 ET 合法夜盘成交未更新夜盘柱");

global.DeskTable.ingestQuotes({ ok: true, quote_ts: 9400, session: { trade_date: "2026-12-11" }, rows: [{ symbol: "CBRS", last: 101.5, price_source: "session" }] }, cbrsMirror);
big._symbol = "CBRS";
global.DeskChart.drawChart(big, cbrsBars, { view: "day", style: "line", live_price: null, quote_ts: 9500, prev_close: 100.0 }, { w: 960, h: 480 });
if (big.innerHTML.indexOf("sd-last-line") >= 0) fail("较新 live_price=null 图推送仍画了旧 101.50 蓝线");

console.log(JSON.stringify({ ok: true }));
"""
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "DESK_TABLE_JS": str(WEB / "static" / "desk-table.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_unified_chart_config_syncs_grid_and_stock_detail():
    """DeskChartConfig 统一配置：主图与多图同步周期/指标/图型/时段，纯渲染变更 0 次重复拉取，多图隔离 &watch=0。"""
    node = shutil.which("node")
    assert node, "node is required for JS chart verification"
    script = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error("FAIL:", msg); process.exit(1); }
const byId = {};
const fetches = [];
const gridNodes = [];

function mkEl(id, cls) {
  const listeners = {};
  const clsSet = new Set((cls || "").split(/\s+/).filter(Boolean));
  const el = {
    id: id || "",
    className: cls || "",
    innerHTML: "",
    textContent: "",
    hidden: false,
    disabled: false,
    clientWidth: id === "big-chart" ? 960 : 320,
    clientHeight: id === "big-chart" ? 480 : 180,
    style: {},
    classList: {
      add(c) { clsSet.add(c); },
      remove(c) { clsSet.delete(c); },
      contains(c) { return clsSet.has(c); },
      toggle(c, f) { const on = f === undefined ? !clsSet.has(c) : !!f; if (on) clsSet.add(c); else clsSet.delete(c); return on; },
    },
    getBoundingClientRect() { return { left: 0, top: 0, width: this.clientWidth, height: this.clientHeight, right: this.clientWidth, bottom: this.clientHeight }; },
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter((f) => f !== fn); },
    querySelector(sel) {
      if (sel === '[data-ct="rth"]') return this._rthBtn || (this._rthBtn = mkEl("", "ct-btn"));
      if (sel === '[data-ct="ind-menu"]') return this._indBtn || (this._indBtn = mkEl("", "ct-btn"));
      if (sel === '[data-ct="draw-menu"]') return this._drawBtn || (this._drawBtn = mkEl("", "ct-btn"));
      return null;
    },
    querySelectorAll() { return []; },
    closest() { return null; },
    setAttribute() {},
    getAttribute() { return ""; },
  };
  if (id) byId[id] = el;
  return el;
}

const big = mkEl("big-chart");
const gch = mkEl("gch-AAPL", "gch");
gridNodes.push(gch);
mkEl("s-ctools", "ctools");
mkEl("g-ctools", "ctools");
mkEl("s-periods", "pbar");
mkEl("s-ohlc");
mkEl("s-rangebar");
mkEl("s-rth-tip");
mkEl("c-jump-live");
mkEl("s-nav");
mkEl("vStock", "view");

const lsMap = { "desk.gPeriod": JSON.stringify("5min") };
global.localStorage = { getItem(k) { return lsMap[k] ?? null; }, setItem(k, v) { lsMap[k] = String(v); } };
global.sessionStorage = { _m: {}, getItem(k) { return this._m[k] ?? null; }, setItem(k, v) { this._m[k] = String(v); } };
global.window = global;
global.window.addEventListener = () => {};
global.window.removeEventListener = () => {};
global.location = { hash: "" };
global.document = {
  getElementById(id) { return byId[id] || null; },
  querySelectorAll(sel) { return sel === "#grid .gch" ? gridNodes : []; },
  createElement() { return mkEl(""); },
  addEventListener() {},
  removeEventListener() {},
  body: { appendChild() {}, removeChild() {} },
};
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.fetch = (url) => {
  fetches.push(String(url));
  const bars = [];
  for (let i = 0; i < 40; i++) {
    const px = 200 + i * 0.8 + (i % 3) * 0.4;
    bars.push({ date: "2026-12-09", time: "10:" + String(i).padStart(2, "0"), open: px - 0.3, high: px + 0.9, low: px - 0.9, close: px, volume: 1200 + i * 10 });
  }
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, symbol: "AAPL", chart: { view: "5min", style: "candle", status: "ok", bars, prev_close: 199.5 } }),
  });
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.CFG_JS, "utf8"), { filename: "desk-chart-config.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS.replace("stock-detail.js", "stock-detail-chart.js"), "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

(async () => {
  if (global.DeskChartConfig.getPeriod() !== "5min") fail("旧 desk.gPeriod 未迁移: " + global.DeskChartConfig.getPeriod());
  const barHtml = global.DeskChartConfig.renderPeriodsBarHtml("intraday", "data-gp", false);
  if (barHtml.indexOf('data-gp="intraday"') < 0 || barHtml.indexOf('data-gp="d5"') < 0 || barHtml.indexOf('data-more-min="1"') < 0) {
    fail("renderPeriodsBarHtml 缺少分时/5 日/更多 ▾");
  }

  global.DeskChartConfig.update({ rthOnly: true, overlay: "ma", sub: "vol" });
  const sc = global.PageLifecycle.openView("test-unified-cfg");
  global.DeskChart.mountGridChartChrome({ period: "5min", scope: sc, ctoolsEl: byId["g-ctools"] });
  global.DeskChart.loadChart("AAPL", "5min", gch, sc);
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  if (!fetches.some((u) => u.indexOf("watch=0") >= 0 && u.indexOf("chart_req=1") >= 0 && u.indexOf("rth=1") >= 0)) {
    fail("多图 loadChart 未携带 watch=0&chart_req=1 与 rth=1: " + JSON.stringify(fetches));
  }
  const fetchCountBefore = fetches.length;
  const svgBefore = gch.innerHTML;

  global.DeskChart.setPrefs({ overlay: "boll", sub: "macd" });
  if (fetches.length !== fetchCountBefore) fail("纯渲染偏好变更触发了多余 HTTP 请求");
  if (gch.innerHTML === svgBefore) fail("切换 BOLL+MACD 后多图未原地重绘");
  if (byId["g-ctools"]._indBtn.textContent.indexOf("BOLL·MACD") < 0) {
    fail("多图工具栏指标按钮未同步 BOLL·MACD: " + byId["g-ctools"]._indBtn.textContent);
  }
  if (byId["s-ctools"]._indBtn.textContent.indexOf("BOLL·MACD") < 0) {
    fail("个股工具栏指标按钮未同步 BOLL·MACD: " + byId["s-ctools"]._indBtn.textContent);
  }
  global.DeskChartConfig.setPeriod("intraday");
  if (JSON.parse(lsMap["desk.chartPrefs"]).period !== "intraday" || JSON.parse(lsMap["desk.gPeriod"]) !== "intraday") {
    fail("周期未双向写入持久化存储");
  }
  if (JSON.parse(lsMap["desk.chartPrefs"]).ver !== 4) {
    fail("setPeriod 后 ver 未保持为 4");
  }
  const indHtml1m = global.DeskChartConfig.renderIndMenuHtml(false, "1min");
  if (indHtml1m.indexOf('data-ct="bands" disabled') < 0 || indHtml1m.indexOf("仅分时周期可用") < 0) {
    fail("1min 下未置灰 ±1σ波动带按钮: " + indHtml1m);
  }
  const indHtmlIntra = global.DeskChartConfig.renderIndMenuHtml(true, "intraday");
  if (indHtmlIntra.indexOf('data-ct="bands" disabled') >= 0) {
    fail("分时周期下误禁用了 ±1σ波动带按钮: " + indHtmlIntra);
  }

  // 独立沙盒验证：(1) 空存储默认 1min；(2) ver:3 + intraday(含改过指标)一次性迁至 1min 并双写 ver:4；
  // (3) 仅旧 desk.gPeriod=intraday 迁至 1min；(4) ver:4 手动切回 intraday 并改指标，重载后仍保留 intraday
  const cfgCode = fs.readFileSync(process.env.CFG_JS, "utf8");
  function bootCfg(initLs) {
    const store = Object.assign({}, initLs);
    const w = {
      window: null,
      localStorage: {
        getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
        setItem(k, v) { store[k] = String(v); },
      },
      sessionStorage: { _m: {}, getItem(k) { return this._m[k] ?? null; }, setItem(k, v) { this._m[k] = String(v); } },
    };
    w.window = w;
    const ctx = vm.createContext(w);
    vm.runInContext(cfgCode, ctx, { filename: "desk-chart-config.js" });
    return { cfg: w.window.DeskChartConfig, store };
  }
  const fresh = bootCfg({});
  if (fresh.cfg.getPeriod() !== "1min" || fresh.cfg.get().ver !== 4) fail("空存储默认周期应为 1min/ver=4");
  if (!fresh.store["desk.chartPrefs"] || JSON.parse(fresh.store["desk.chartPrefs"]).period !== "1min" || JSON.parse(fresh.store["desk.gPeriod"]) !== "1min") {
    fail("空存储首次加载未双写 desk.chartPrefs 与 desk.gPeriod");
  }

  const migV3 = bootCfg({ "desk.chartPrefs": JSON.stringify({ ver: 3, period: "intraday", overlay: "boll" }) });
  if (migV3.cfg.getPeriod() !== "1min") fail("ver:3 + intraday 未迁至 1min");
  if (migV3.cfg.get().overlay !== "boll") fail("迁移丢失既有 overlay 偏好");
  if (JSON.parse(migV3.store["desk.chartPrefs"]).ver !== 4 || JSON.parse(migV3.store["desk.gPeriod"]) !== "1min") {
    fail("迁移未立即双写入 ver:4 与 1min");
  }

  const migLegacy = bootCfg({ "desk.gPeriod": JSON.stringify("intraday") });
  if (migLegacy.cfg.getPeriod() !== "1min" || JSON.parse(migLegacy.store["desk.chartPrefs"]).ver !== 4) {
    fail("仅旧键 desk.gPeriod=intraday 未迁至 1min");
  }

  // 在同一 store 上手动切回分时并改指标，再二次重载模拟页面刷新
  migV3.cfg.setPeriod("intraday");
  migV3.cfg.update({ overlay: "ema" });
  const afterReload = bootCfg(migV3.store);
  if (afterReload.cfg.getPeriod() !== "intraday" || afterReload.cfg.get().ver !== 4) {
    fail("ver:4 手动切回分时重载后未保留: " + JSON.stringify(afterReload.cfg.get()));
  }
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "CFG_JS": str(WEB / "static" / "desk-chart-config.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_detached_live_price_tag_and_xhair_yaxis_occlusion():
    """跨时段现价脱离徽标、OHLC 末根时段展示，以及十字线 .xhair-px 贴轴与邻近 .sd-axis 动态避让。"""
    node = shutil.which("node")
    assert node, "需要 node"
    script = r"""
const fs = require("fs");
const vm = require("vm");
function fail(msg) { console.error(msg); process.exit(1); }

function makeClassList(el) {
  const set = new Set();
  return {
    add(c) { set.add(c); el.className = Array.from(set).join(" "); },
    remove(c) { set.delete(c); el.className = Array.from(set).join(" "); },
    contains(c) { return set.has(c); },
    toggle(c, f) { const on = f === undefined ? !set.has(c) : !!f; if (on) set.add(c); else set.delete(c); el.className = Array.from(set).join(" "); return on; },
  };
}
const listeners = {};
const byId = {};
function makeEl(id, tag) {
  const el = {
    id, tagName: tag || "DIV", style: {}, children: [], _ls: {}, _attrs: {}, innerHTML: "", textContent: "",
    clientWidth: 1000, clientHeight: 500, offsetWidth: 160, offsetHeight: 140,
    getBoundingClientRect() { return { left: 0, top: 0, width: 1000, height: 500, right: 1000, bottom: 500 }; },
    addEventListener(t, fn) { (this._ls[t] = this._ls[t] || []).push(fn); },
    removeEventListener(t, fn) { this._ls[t] = (this._ls[t] || []).filter((x) => x !== fn); },
    dispatch(t, ev) { (this._ls[t] || []).slice().forEach((fn) => fn(ev || {})); },
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this._attrs, k) ? this._attrs[k] : null; },
    appendChild(ch) { this.children.push(ch); ch.parentNode = this; return ch; },
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter((x) => x !== this); },
    closest() { return null; },
    querySelector(sel) {
      if (sel.startsWith(".")) return this.children.find((c) => (c.className || "").split(/\s+/).includes(sel.slice(1))) || null;
      return null;
    },
    querySelectorAll(sel) {
      if (sel === ".sd-axis[data-y]") return this._axisNodes || [];
      return [];
    },
    contains(n) { return n === this || this.children.includes(n); },
  };
  el.classList = makeClassList(el);
  if (id) byId[id] = el;
  return el;
}

const big = makeEl("big-chart", "DIV");
const sInfo = makeEl("s-info", "DIV");
makeEl("vStock", "DIV").classList.add("on");
global.window = global;
global._sTab = "图表";
global.addEventListener = (t, fn) => { (listeners[t] = listeners[t] || []).push(fn); };
global.removeEventListener = () => {};
global.requestAnimationFrame = (fn) => { fn(); return 1; };
global.cancelAnimationFrame = () => {};
global.ResizeObserver = class { observe() {} disconnect() {} };
global.localStorage = { getItem: () => null, setItem: () => {} };
global.sessionStorage = { getItem: () => null, setItem: () => {} };
global.location = { hash: "#stock/ANT" };
global.document = {
  readyState: "complete", hidden: false, activeElement: big,
  body: makeEl("body", "BODY"), documentElement: makeEl("html", "HTML"),
  addEventListener() {}, removeEventListener() {},
  createElement(t) { return makeEl("", t); },
  getElementById(id) { return byId[id] || null; },
};

vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
vm.runInThisContext(fs.readFileSync(process.env.CFG_JS, "utf8"), { filename: "desk-chart-config.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_CHART_JS, "utf8"), { filename: "stock-detail-chart.js" });
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

const bars = [];
for (let i = 0; i < 60; i++) {
  const mm = String(i).padStart(2, "0");
  const px = 153.5 + Math.sin(i / 6) * 1.1;
  bars.push({ date: "2026-12-18", time: "19:" + mm, ts: "2026-12-18 19:" + mm, open: px - 0.1, high: px + 0.3, low: px - 0.3, close: i === 59 ? 153.91 : px, volume: 12000, session: "post", session_zh: "盘后" });
}
const detachedSvg = global.StockDetail.chartSvg(bars, { view: "1min", style: "line", prev_close: 155.07, live_price: 153.60, live_price_label: "24/7·周末", live_price_session: "weekend_24_7" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (!detachedSvg.includes('data-tip="') || !detachedSvg.includes("sd-last-tag") || !detachedSvg.includes("24/7·周末") || !detachedSvg.includes("IB 历史分钟线暂不含 24/7 周末/ATS 成交")) {
  fail("跨时段脱离场景缺少 .sd-last-tag、data-tip 或完整 <title> 口径: " + detachedSvg.slice(-600));
}
if (detachedSvg.indexOf("sd-last-tag") <= detachedSvg.indexOf('id="sd-hit"')) {
  fail(".sd-last-tag 必须渲染在 #sd-hit 之上，否则会被透明事件层遮挡无法触发悬停提示");
}
if (!/class="sd-axis" data-y="[0-9.]+"/.test(detachedSvg)) {
  fail("纵轴刻度缺少 data-y 属性");
}
const sameSvg = global.StockDetail.chartSvg(bars, { view: "1min", style: "line", prev_close: 155.07, live_price: 153.91, live_price_label: "盘后", live_price_session: "post" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (sameSvg.includes("sd-last-tag")) {
  fail("同价常规尾端不应渲染脱离徽标 .sd-last-tag");
}
// F2 反例回归：盘后同段异价、盘前同段异价绝不误显示脱离徽标；真正跨时段异价（盘后 vs 盘中）必须显示
const samePostDiffPx = global.StockDetail.chartSvg(bars, { view: "1min", style: "line", prev_close: 155.07, live_price: 154.25, live_price_label: "盘后", live_price_session: "post" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (samePostDiffPx.includes("sd-last-tag")) fail("盘后同段异价误显示跨时段徽标");
const samePostLabelOnly = global.StockDetail.chartSvg(bars, { view: "1min", style: "line", prev_close: 155.07, live_price: 154.25, live_price_label: "盘后" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (samePostLabelOnly.includes("sd-last-tag")) fail("缺 session 字段时盘后同标签异价误显示跨时段徽标");
const preBars = bars.map((b) => Object.assign({}, b, { session: "pre", session_zh: "盘前" }));
const samePreDiffPx = global.StockDetail.chartSvg(preBars, { view: "1min", style: "line", prev_close: 155.07, live_price: 154.25, live_price_label: "盘前", live_price_session: "pre" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (samePreDiffPx.includes("sd-last-tag")) fail("盘前同段异价误显示跨时段徽标");
const rthBars = bars.map((b) => Object.assign({}, b, { session: "rth", session_zh: "盘中" }));
const crossPostVsRth = global.StockDetail.chartSvg(rthBars, { view: "1min", style: "line", prev_close: 155.07, live_price: 154.25, live_price_label: "盘后", live_price_session: "post" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (!crossPostVsRth.includes("sd-last-tag")) fail("盘后价叠在盘中尾端时应显示跨时段徽标");

// ADR-0034：合入 EARLY 24/7·周末柱后，顶部应拆出独立 24/7·周末 区块标签且同段不误挂脱离徽标；跨分钟桶不篡改旧柱
const mixedEarlyBars = bars.slice(-10).concat([
  { date: "2026-12-19", time: "22:20", ts: "2026-12-19 22:20", open: 153.8, high: 153.9, low: 153.7, close: 153.75, volume: 120, session: "overnight", session_zh: "24/7·周末", session_date: "2026-12-21" },
  { date: "2026-12-19", time: "22:21", ts: "2026-12-19 22:21", open: 153.75, high: 153.8, low: 153.6, close: 153.65, volume: 80, session: "overnight", session_zh: "24/7·周末", session_date: "2026-12-21" },
]);
const earlyMergedSvg = global.StockDetail.chartSvg(mixedEarlyBars, { view: "1min", style: "line", prev_close: 155.07, live_price: 153.60, live_price_label: "24/7·周末", live_price_session: "weekend_24_7" }, 0, { w: 1000, h: 500, chartStyle: "area" });
if (earlyMergedSvg.includes("sd-last-tag")) fail("已含 24/7·周末 EARLY 柱且同段时不应误挂脱离徽标");
if (!earlyMergedSvg.includes("sd-band-label-ovn") || !earlyMergedSvg.includes(">24/7·周末<")) fail("缺少 24/7·周末 顶部时段区块标签");

big._symbol = "ANT";
big._view = "1min";
big._rth = 0;
global.DeskChart.drawChart(big, JSON.parse(JSON.stringify(mixedEarlyBars)), { view: "1min", style: "line", prev_close: 155.07 }, { w: 1000, h: 500 });
const satNextMinTs = Math.floor(new Date("2026-12-20T03:22:00Z").getTime() / 1000); // 2026-12-19 22:22 ET
const appOk = global.DeskChart.ingestLiveQuote("ANT", { symbol: "ANT", last: 153.10, night: 153.10, last_ts: satNextMinTs, price_source: "session", price_date: "2026-12-19", label: "24/7·周末", quote_ts: 9999 }, { kind: "weekend_24_7", label: "24/7·周末", closed: false, trade_date: "2026-12-21" });
if (!appOk || big._fullBars.length !== mixedEarlyBars.length + 1) fail("跨分钟桶应追加临时柱而非篡改旧柱");
if (big._fullBars[mixedEarlyBars.length - 1].close !== 153.65) fail("上一分钟桶 22:21 旧柱被 22:22 成交篡改");
if (big._fullBars[big._fullBars.length - 1].time !== "22:22" || big._fullBars[big._fullBars.length - 1].close !== 153.10) fail("追加临时柱桶时间或价格错误");

// 绑定真实 SVG 指标与模拟 .sd-axis 节点，核验 .xhair-px 对齐纵轴列宽与动态避让
const svgMatch = detachedSvg.match(/<svg[^>]*>/)[0];
const attrMap = {};
svgMatch.replace(/data-([a-z0-9-]+)="([^"]*)"/g, (_, k, v) => { attrMap["data-" + k] = v; });
const axisYs = [];
detachedSvg.replace(/class="sd-axis" data-y="([0-9.]+)"/g, (_, y) => { axisYs.push(Number(y)); });
if (axisYs.length < 3) fail("未提取到足够 .sd-axis[data-y] 节点");
const nearY = axisYs[Math.floor(axisYs.length / 2)];
const farY = axisYs[0];
const mockAxisNodes = axisYs.map((y) => {
  const n = makeEl("", "TEXT");
  n.classList.add("sd-axis");
  n.setAttribute("data-y", String(y));
  return n;
});
big._axisNodes = mockAxisNodes;
const origQS = big.querySelector.bind(big);
big.querySelector = (sel) => {
  if (sel === "svg.sd-chart" || sel === "#sd-chart") return { getAttribute: (k) => attrMap[k] ?? null, getBoundingClientRect: () => ({ left: 0, top: 0, width: 1000, height: 500, right: 1000, bottom: 500 }) };
  return origQS(sel);
};
big._symbol = "ANT";
big._view = "1min";
global.DeskChart.drawChart(big, bars, { view: "1min", style: "line", prev_close: 155.07, live_price: 153.60, live_price_label: "24/7·周末" }, { w: 1000, h: 500 });
if (!sInfo.innerHTML.includes("2026-12-18 19:59 · 盘后")) {
  fail("OHLC 栏未展示末根时段: " + sInfo.innerHTML);
}
big._axisNodes = mockAxisNodes;
big.dispatch("mousemove", { clientX: 500, clientY: nearY + 2 });
const pxTag = big.children.find((c) => c.className === "xhair-px");
if (!pxTag || !pxTag.style.left || !pxTag.style.minWidth) fail(".xhair-px 未按纵轴列宽精确定位");
const plotR = Number(attrMap["data-plotr"]);
if (pxTag.style.left !== (plotR + 3).toFixed(1) + "px") fail(".xhair-px left 偏移不对: " + pxTag.style.left + " vs " + (plotR + 3).toFixed(1) + "px");
const nearNode = mockAxisNodes.find((n) => Number(n.getAttribute("data-y")) === nearY);
const farNode = mockAxisNodes.find((n) => Number(n.getAttribute("data-y")) === farY);
if (!nearNode.classList.contains("sd-axis-occluded")) fail("距离 < 18px 的邻近刻度未隐藏");
if (Math.abs(farY - (nearY + 2)) >= 18 && farNode.classList.contains("sd-axis-occluded")) fail("远处刻度被误隐藏");

// 移出主图区（如副图）与 mouseleave 后必须清除避让
big.dispatch("mousemove", { clientX: 500, clientY: 465 });
if (mockAxisNodes.some((n) => n.classList.contains("sd-axis-occluded"))) fail("移出主图后未恢复纵轴刻度");
big.dispatch("mousemove", { clientX: 500, clientY: nearY + 1 });
big.dispatch("mouseleave", {});
if (mockAxisNodes.some((n) => n.classList.contains("sd-axis-occluded"))) fail("mouseleave 后未恢复纵轴刻度");

console.log(JSON.stringify({ ok: true }));
"""
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin:" + str(Path(node).parent),
        "LIFE_JS": str(WEB / "static" / "page-lifecycle.js"),
        "CFG_JS": str(WEB / "static" / "desk-chart-config.js"),
        "STOCK_DETAIL_CHART_JS": str(WEB / "static" / "stock-detail-chart.js"),
        "STOCK_DETAIL_JS": str(WEB / "static" / "stock-detail.js"),
        "CHART_JS": str(WEB / "static" / "desk-chart.js"),
    }
    proc = subprocess.run([node, "-e", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_same_price_orders_share_one_label(tmp_path):
    """一个价一个标签：等进场成交才生效的止盈不算进数量，能拖能撤的不合。"""
    base = {"symbol": "ABCD", "sec_type": "STK", "order_type": "LMT", "status": "Submitted", "manual": True, "client_id": 7, "filled": 0, "tif": "GTC"}
    rows = [
        {**base, "ib_order_id": 1, "perm_id": 1, "side": "SELL", "qty": 100, "limit_price": 104, "tif": "GTD"},
        {**base, "ib_order_id": 2, "perm_id": 2, "side": "BUY", "qty": 100, "limit_price": 100, "tif": "GTD"},
        {**base, "ib_order_id": 3, "perm_id": 3, "side": "SELL", "qty": 100, "limit_price": 104, "parent_id": 2},
        {**base, "ib_order_id": 4, "perm_id": 4, "side": "BUY", "qty": 100, "limit_price": 100, "parent_id": 1},
        {**base, "ib_order_id": 5, "perm_id": 5, "side": "BUY", "qty": 30, "limit_price": 98},
        {**base, "ib_order_id": 6, "perm_id": 6, "side": "BUY", "qty": 20, "limit_price": 98},
        {**base, "ib_order_id": 8, "perm_id": 8, "side": "BUY", "qty": 5, "limit_price": 98, "client_id": 0},
    ]
    script = (
        "global.window = global;"
        f"require({json.dumps(str(WEB / 'static' / 'desk-chart-trading.js'))});"
        "const T = window.DeskChartTrading;"
        "const see = (rows) => T.mergeSamePrice(T.extractStockOrders('ABCD', {orders: rows})).map((o) => [o.side, o.price, o.qty, o.count || 1]);"
        f"const rows = {json.dumps(rows)};"
        "const filled = rows.filter((o) => o.ib_order_id !== 2);"
        "console.log(JSON.stringify([see(rows), see(filled)]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    both, filled = json.loads(out.stdout)
    assert both == [["SELL", 104, 100, 1], ["BUY", 100, 100, 1], ["BUY", 98, 50, 2], ["BUY", 98, 5, 1]]
    assert filled[0] == ["SELL", 104, 200, 2]  # 买的成交了，它的止盈就算数了
