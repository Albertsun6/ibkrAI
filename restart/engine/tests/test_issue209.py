"""#209：新面板个股走势图。图不在 .stock-detail 里，涨跌色要跟面板同一套；K 线还在取时要重试，离开页面取消重试和订阅。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
CHART_JS_SRC = (WEB / "static" / "desk-chart.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
DETAIL_CSS = (WEB / "static" / "stock-detail.css").read_text(encoding="utf-8")
TOKENS = (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")

NODE = r"""
const fs = require("fs");
const vm = require("vm");

function fail(msg) { console.error(msg); process.exit(1); }

const pending = [];
let seq = 0;
global.setTimeout = (fn, ms) => {
  const id = ++seq;
  pending.push({ id, fn, ms, on: true });
  return id;
};
global.clearTimeout = (id) => {
  pending.forEach((item) => { if (item.id === id) item.on = false; });
};
global.setInterval = () => 0;
global.clearInterval = () => {};

function fire() {
  const item = pending.find((row) => row.on);
  if (!item) return false;
  item.on = false;
  item.fn();
  return true;
}

function flush() {
  return new Promise((resolve) => setImmediate(resolve));
}

function boot() {
  const calls = [];
  const chartEl = {
    id: "big-chart",
    isConnected: true,
    clientWidth: 800,
    clientHeight: 420,
    innerHTML: "",
    addEventListener() {},
    querySelector() { return null; },
  };
  global.window = global;
  global.__DESK_TEST = true;
  global.localStorage = { getItem() { return null; }, setItem() {} };
  global.location = { hash: "#stock/AAPL" };
  global.navigator = { sendBeacon() { return true; } };
  global.StockDetail = {
    chartSvg(bars, chart) {
      const bar = bars[0] || {};
      const up = Number(bar.close) >= Number(bar.open == null ? bar.close : bar.open);
      if ((chart && chart.style) === "line") {
        return '<svg class="sd-chart"><path class="sd-price sd-price-' + (up ? "up" : "down") + '"/></svg>';
      }
      return '<svg class="sd-chart"><rect class="' + (up ? "sd-up" : "sd-down") + '"/></svg>';
    },
    applyLiveBar(chart, bar) {
      if (!chart || !chart.bars || !chart.bars.length) return false;
      chart.bars[chart.bars.length - 1].close = bar.close;
      return true;
    },
  };
  global.fetch = (url, opts) => {
    const rec = { url: String(url), method: (opts && opts.method) || "GET", signal: opts && opts.signal };
    calls.push(rec);
    if (rec.method === "DELETE") {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
    }
    if (rec.url.indexOf("/api/stock/") < 0) {
      return Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve(null) });
    }
    const n = calls.filter((row) => row.method === "GET" && row.url.indexOf("/api/stock/") >= 0).length;
    if (global.__chartMode === "error" && n === 1) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({
          ok: true,
          chart: { view: "intraday", status: "error", bars: [], message: "正在向 IB 取分时，取不到" },
        }),
      });
    }
    if (global.__chartMode === "day" && n === 1) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({
          ok: true,
          chart: {
            view: "day",
            status: "ok",
            style: "candle",
            bars: [{ open: 10, close: 12, high: 13, low: 9 }],
          },
        }),
      });
    }
    if (n === 1) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({
          ok: true,
          chart: { view: "intraday", status: "loading", bars: [], message: "正在向 IB 取分时…" },
        }),
      });
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({
        ok: true,
        chart: {
          view: "intraday",
          status: "ok",
          style: "line",
          bars: [{ open: 10, close: 11, high: 12, low: 9 }],
          message: "正在向 IB 取分时…",
        },
      }),
    });
  };
  global.document = {
    readyState: "loading",
    hidden: false,
    body: { dataset: {} },
    head: { appendChild() {} },
    addEventListener() {},
    removeEventListener() {},
    createElement() { return { style: {}, className: "", appendChild() {} }; },
    getElementById(id) { return id === "big-chart" ? chartEl : null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
  const path = require("path");
  const staticDir = path.dirname(process.env.DESK_JS);
  vm.runInThisContext(fs.readFileSync(process.env.LIFE_JS, "utf8"), { filename: "page-lifecycle.js" });
  vm.runInThisContext(fs.readFileSync(process.env.CHART_JS, "utf8"), { filename: "desk-chart.js" });
  ["desk-picks-data.js", "desk-detail.js", "desk-grid.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js"].forEach((f) => {
    vm.runInThisContext(fs.readFileSync(path.join(staticDir, f), "utf8"), { filename: f });
  });
  vm.runInThisContext(fs.readFileSync(process.env.DESK_JS, "utf8"), { filename: "desk.js" });
  if (!global.DeskPanel || !global.DeskPanel.loadChart) fail("loadChart 没挂上");
  return { calls, chartEl };
}

function stockGets(calls) {
  return calls.filter((row) => row.method === "GET" && row.url.indexOf("/api/stock/") >= 0);
}

(async () => {
  const mode = process.env.CHART_MODE;
  global.__chartMode = mode;
  const { calls, chartEl } = boot();
  const sc = global.PageLifecycle.openView("desk-stock");
  if (mode === "push") {
    if (global.DeskChartConfig && global.DeskChartConfig.setPeriod) global.DeskChartConfig.setPeriod("intraday");
    global.DeskPanel.onStock({
      symbol: "aapl",
      chart_view: "intraday",
      chart: {
        view: "intraday",
        status: "ok",
        style: "line",
        bars: [{ open: 10, close: 8, high: 10, low: 7 }],
        message: "正在向 IB 取分时…",
      },
    });
    if (chartEl.innerHTML.indexOf("sd-price-down") < 0) fail("推送没画出价格线 " + chartEl.innerHTML);
    if (chartEl.innerHTML.indexOf("正在") >= 0) fail("推送把说明写进图里");
    console.log(JSON.stringify({ ok: true }));
    return;
  }
  const view = mode === "day" ? "day" : "intraday";
  global.DeskPanel.loadChart("AAPL", view, chartEl, sc, { w: 960, h: 420 });
  await flush();
  await flush();
  if (mode === "day") {
    if (chartEl.innerHTML.indexOf('class="sd-up"') < 0) fail("日 K 没画涨柱 " + chartEl.innerHTML);
    if (stockGets(calls)[0].url.indexOf("rth=1") < 0) fail("日 K 没用常规时段 " + stockGets(calls)[0].url);
    console.log(JSON.stringify({ ok: true }));
    return;
  }
  if (mode === "error") {
    if (chartEl.innerHTML !== '<div class="chart-miss">--</div>') fail("出错不是 -- " + chartEl.innerHTML);
    if (pending.some((item) => item.on)) fail("出错还在重试");
    console.log(JSON.stringify({ ok: true }));
    return;
  }
  if (chartEl.innerHTML !== '<div class="chart-miss">--</div>') fail("加载中不是 -- " + chartEl.innerHTML);
  if (chartEl.innerHTML.indexOf("正在") >= 0) fail("加载说明写进页面");
  if (!pending.some((item) => item.on && item.ms === 3000)) fail("没有 3 秒重试");
  if (mode === "leave") {
    const before = stockGets(calls).length;
    global.PageLifecycle.closeView("desk-stock");
    if (!calls.some((row) => row.method === "DELETE" && row.url.indexOf("symbol=AAPL") >= 0)) fail("离开没退订");
    if (!stockGets(calls)[0].signal || !stockGets(calls)[0].signal.aborted) fail("离开没取消请求");
    if (pending.some((item) => item.on)) fail("离开后重试还在");
    fire();
    await flush();
    if (stockGets(calls).length !== before) fail("离开后又打了行情");
    console.log(JSON.stringify({ ok: true }));
    return;
  }
  if (!fire()) fail("重试定时器没触发");
  await flush();
  await flush();
  if (chartEl.innerHTML.indexOf("sd-price-up") < 0) fail("重试后没有价格线 " + chartEl.innerHTML);
  if (chartEl.innerHTML.indexOf("正在") >= 0) fail("画出图后还有说明");
  if (pending.some((item) => item.on)) fail("有数据后还在重试");
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => fail(err && err.stack ? err.stack : String(err)));
"""


def test_chart_retry_is_owned_by_the_page_scope():
    """重试必须挂在页面作用域上，不能留一个没人取消的 setTimeout。"""
    retry = CHART_JS_SRC.split("function armChartRetry", 1)[1].split("function armChartWatch", 1)[0]
    assert "sc.timeout(run, CHART_RETRY_MS)" in retry
    assert "setTimeout(" not in retry


def test_desk_chart_uses_panel_up_down_colors():
    """个股图在新面板里，不在 .stock-detail 里。变量只写在旧详情上时，K 线填充落成黑色，价格线没有描边。"""
    stock = HTML.split('id="vStock"', 1)[1].split('id="vScreener"', 1)[0]
    assert 'id="big-chart"' in stock
    assert "stock-detail" not in stock
    assert "--chart-up: var(--c-up);" in CSS
    assert "--chart-down: var(--c-down);" in CSS
    assert "--c-up: #00ADA2;" in TOKENS
    assert "--c-down: #FF3874;" in TOKENS
    assert "var(--chart-up, var(--c-up))" in DETAIL_CSS
    assert "var(--chart-down, var(--c-down))" in DETAIL_CSS
    assert "--chart-up: var(--green);" in DETAIL_CSS
    assert "--chart-down: var(--red);" in DETAIL_CSS
    assert ".chart-miss" in CSS
    assert "font-size: var(--fs-base);" in CSS.split(".chart-miss", 1)[1].split("}", 1)[0]
    cells = CSS.split(".qt th, .qt td", 1)[1].split("}", 1)[0]
    assert "font-size: var(--fs-base);" in cells
    assert "--fs-base: 14px" in TOKENS


def test_stock_chart_retries_then_stops_on_leave():
    node = shutil.which("node")
    assert node
    life = str(WEB / "static" / "page-lifecycle.js")
    chart = str(WEB / "static" / "desk-chart.js")
    desk = str(WEB / "static" / "desk.js")
    for mode in ("retry", "leave", "error", "push", "day"):
        env = os.environ.copy()
        env["CHART_MODE"] = mode
        env["LIFE_JS"] = life
        env["CHART_JS"] = chart
        env["DESK_JS"] = desk
        out = subprocess.check_output([node, "-e", NODE], text=True, env=env)
        assert json.loads(out)["ok"] is True
