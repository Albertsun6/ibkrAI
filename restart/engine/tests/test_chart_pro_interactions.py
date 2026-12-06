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
            { symbol: "AAPL", sec_type: "STK", order_type: "LMT", side: "BUY", limit_price: 215.0, status: "Submitted" },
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
vm.runInThisContext(fs.readFileSync(process.env.STOCK_DETAIL_JS, "utf8"), { filename: "stock-detail.js" });
vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });

(async () => {
  // 1) 对数坐标精度：lo=100, hi=400 主图垂直中点必须读 200.00 (<0.5% 误差)
  const midPrice = global.StockDetail.yToPrice(110, { ph: 220, topInset: 10, botInset: 10, lo: 100, hi: 400, log: true });
  if (Math.abs(midPrice - 200) / 200 > 0.005) fail("对数坐标垂直中点未读 200: " + midPrice);

  // 2) 初始化加载完整 252 根日 K，但开箱默认窗口必须是近 126 根且保留 rightPad=3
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
  if (big._rightPad !== 3) fail("默认 rightPad 不是 3: " + big._rightPad);
  if (byId["s-nav"].hidden !== false) fail("252 根时缩略导航滑块未显示");
  if (big.innerHTML.indexOf("持仓 220.00") < 0 || big.innerHTML.indexOf("买单 215.00") < 0) {
    fail("正股持仓/限价挂单参考线未渲染");
  }
  if (big.innerHTML.indexOf("225.00") >= 0) fail("错误把期权单 225.00 画成了正股参考线");

  // 重绘两次后 rightPad 不变
  global.DeskChart.redrawZoomedChart(big);
  global.DeskChart.redrawZoomedChart(big);
  if (big._rightPad !== 3) fail("多次重绘后 rightPad 漂移: " + big._rightPad);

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
  if (big._bars.length !== 126 || big._rightPad !== 3) fail("resetChartZoom 未回到 126 根默认窗口");

  // 触控板双指横向滑动向左看历史
  const prevEnd = big._winF.end;
  big.dispatch("wheel", { deltaMode: 0, deltaX: -120, deltaY: 2, clientX: 480, clientY: 200, preventDefault() {} });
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
  if (big.innerHTML.indexOf("买单 215.00") >= 0) fail("撤单快照后参考线残留");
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
