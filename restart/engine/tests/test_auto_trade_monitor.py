"""自动交易监控页：加载真的前端脚本，只换掉页面元素和接口，看出了岔子时页面写的是不是实情。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).parents[1] / "src/ibkr_engine/web/static"
STAGE = r"""
const fs = require("fs"), vm = require("vm"), els = {}, routes = {}, toasts = [], calls = [];
const make = (id) => ({ id, value: "", innerHTML: "", textContent: "", style: {}, clientWidth: 700, isConnected: true, firstElementChild: { classList: { toggle() {} } },
  classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, addEventListener() {}, setAttribute() {}, getAttribute: () => null, hasAttribute: () => false,
  querySelectorAll: () => [], querySelector: () => null, appendChild() {}, focus() {}, select() {}, closest: () => null, remove() {}, insertAdjacentElement() {}, replaceChildren() {},
  insertAdjacentHTML(where, html) { this.innerHTML = html + this.innerHTML; } });
const el = (id) => els[id] || (els[id] = make(id));
const w = { location: { hash: "" }, addEventListener() {}, setInterval() {}, setTimeout: () => 0, history: { replaceState() {} }, console };
w.window = w; w.globalThis = w;
w.document = { getElementById: el, querySelector: () => make("q"), querySelectorAll: () => [], createElement: make, addEventListener() {}, body: make("body"), hidden: false, activeElement: null };
vm.createContext(w);
w.DeskCore = { esc: String, leverageOf: () => 1, toast: (m, k) => toasts.push([m, k]), pushEsc() {}, popEsc() {}, cleanSymbol: (s) => s, readScriptJson: () => ({}),
  apiJson: (u, o) => { calls.push(u); const k = Object.keys(routes).find((x) => u.startsWith(x)); return Promise.resolve().then(() => k ? routes[k](u, o) : { ok: true }); } };
for (const f of ["desk-ui", "desk-ui-plan", "auto-trade-math", "auto-trade-form", "auto-trade-run", "auto-trade-pane", "auto-trade-guide", "auto-trade"]) vm.runInContext(fs.readFileSync(process.argv[1] + "/" + f + ".js", "utf8"), w, { filename: f });
let dialog = null; w.DeskUI.confirm = (o) => { dialog = o; return () => {}; };
w.LedgerSchemas = { getSchema: () => ({ columns: [] }), bindTable() {} }; w.DeskUI.renderDeskTableBlock = () => "TABLE";
const text = (id) => el(id).innerHTML.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim(), wait = () => new Promise((r) => setTimeout(r, 20));
const now = Math.floor(Date.now() / 1000), ctx = w.AutoTradePage.ctx;
const plan = { plan_id: "p1", num: 1, symbol: "ABCD", strategy: "1", state: "进行中", live: true, sure: true, low: 100, high: 104, dev: 0.4, stop_low: 98, stop_high: 106, shares: 300, edits: [], start_ts: now - 7200, end_ts: now + 3600 };
const run = { state: "运行", doing: "", why: "", note: "", pos: 100, avg: 100.4, last: 101, bid: 100.9, ask: 101.1, floating: 60, realized: 0, at_stop: -240, count: 1, held: false, orders: [], trades: [], lots: [{ side: 1, qty: 100, open: 100.4, open_ts: now - 300, net: 60 }], points: [] };
const paper = { ready: true, real: true, running: true, connected: true, minds: ["p1"], error: "" };
async function open(p, r, prog) {
  const full = { ...plan, ...p, run: { ...run, ...r } }, state = { ...paper, ...prog };
  routes["/api/auto-trade/plans"] = () => ({ ok: true, plans: [JSON.parse(JSON.stringify(full))], strategies: [["1", "区间"]], settings: { tol: 12.5, stop: "levels", ratio: 3, floor: 2 }, funds: 100000, sim: {}, now, paper: state });
  routes["/api/auto-trade/paper"] = () => ({ ok: true, paper: state, runs: { p1: JSON.parse(JSON.stringify(full.run)) } });
  routes["/api/picks/quotes"] = () => ({ ok: true, rows: [] });
  routes["/api/stock/"] = () => ({ ok: true, chart: { bars: [], status: "loading", view: "day" } });
  w.location.hash = "#auto-trade/p1";
  await w.AutoTradePage.refresh(); await wait();
}
(async () => { const out = {}; %s; console.log(JSON.stringify(out)); })().catch((e) => { console.error(e); process.exit(1); });
"""


def stage(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    done = subprocess.run([node, "-e", STAGE % script, str(STATIC)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def test_plan_still_closing_after_the_end_is_not_shown_as_ended():
    out = stage("""
      await open({ state: "已结束", end_ts: now - 600 }, { doing: "平仓中", note: "平不掉" });
      out.left = text("at-left"); out.buttons = el("at-run-btns").innerHTML; out.run = text("at-run"); out.row = w.AutoTradePane.topHtml("ABCD", true);
      await open({ state: "已结束", end_ts: now - 600 }, { state: "已结束", pos: 0, lots: [] });
      out.ended = text("at-left"); out.none = w.AutoTradePane.topHtml("ABCD", true)""")
    assert "已结束" not in out["left"] and "平不掉" in out["run"] and "进行中" in out["row"]
    assert 'data-atr-flat="p1" data-ai' in out["buttons"]  # 平仓还能点
    assert out["ended"] == "已结束" and out["none"] == ""


def test_one_failed_refresh_keeps_the_page():
    out = stage("""
      await open({}, {});
      routes["/api/auto-trade/plans"] = () => ({ ok: false, error: "网络异常" });
      await w.AutoTradePage.refresh(); out.bad = el("at-main").innerHTML; out.buttons = el("at-run-btns").innerHTML;
      await open({}, {}); out.good = el("at-main").innerHTML""")
    assert "网络异常" in out["bad"] and "at-run-btns" in out["bad"] and "data-atr-flat" in out["buttons"]
    assert "没刷新成" not in out["good"]


def test_profit_stands_still_when_the_program_stopped():
    script = """
      const span = { getAttribute: () => "p1", innerHTML: "" }; let q;
      w.DeskTable = { getQuote: () => q };
      for (const running of [true, false]) {
        await open({}, {}, { running });
        w.document.querySelectorAll = (s) => s === "[data-at-top-net]" ? [span] : [];
        out[running] = [101, 95].map((last) => { q = { last }; w.AutoTradePane.paintTop(); return span.innerHTML; });
        w.document.querySelectorAll = () => [];
      }"""
    out = stage(script)
    assert "+60" in out["true"][0] and "−540" in out["true"][1]
    assert out["false"][0] == out["false"][1] and "+60" in out["false"][0] and "dui-muted" in out["false"][0] and "dui-up" not in out["false"][0]


def test_levels_are_fetched_again():
    """没取到的不记；取到的五分钟后重取，走势点不丢。"""
    out = stage("""
      await open({}, {});
      const day = (price) => (u) => /chart=day/.test(u) ? { ok: true, chart: { bars: [{ high: 10, low: 9 }], view: "day" } } : { ok: true, chart: { bars: Array(13).fill({ ts: "2026-01-02 10:00", high: price, low: price }), view: "5min" } };
      const see = async () => { const c = await ctx.chartOf("NEWX"); await new Promise((r) => setTimeout(r, 5)); return [c.bars.length, c.marks ? c.marks.highs : []]; };
      out.loading = await see();
      routes["/api/stock/"] = day(9); out.first = await see();
      routes["/api/stock/"] = day(8); out.kept = await see();
      const real = Date.now; vm.runInContext("Date.now = () => " + (real() + 301000), w);
      out.later = await see(); out.points = ctx.chart("NEWX").points.length""")
    assert out == {"loading": [0, []], "first": [1, [9]], "kept": [1, [9]], "later": [1, [8]], "points": 13}


def test_failed_submit_is_told_even_after_the_box_closed():
    js = (STATIC / "auto-trade-form.js").read_text(encoding="utf-8")
    send = js[js.index("  function send(url, body)") : js.index("  /* ---------- 设置")]
    code = """
      const toasts = [], $ = () => ({}), isPlan = () => true, close = () => {}, say = (m) => toasts.push(["say", m]);
      let form = { id: 1 }; const ctx = { reload: () => Promise.resolve(), toast: (m, k) => toasts.push([k, m]) }, api = () => Promise.resolve({ ok: false, error: "没连上" });
      SEND; send("x", {}); form = null; setTimeout(() => console.log(JSON.stringify(toasts)), 10);"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    done = subprocess.run([node, "-e", code.replace("SEND;", send)], capture_output=True, text=True)
    assert json.loads(done.stdout) == [["error", "没连上"]], done.stderr


def test_guide_shows_one_picture_per_step_with_the_plans_own_numbers():
    js = (STATIC / "auto-trade-guide.js").read_text(encoding="utf-8")
    assert "AutoTradeMath.lots" in js or "M.lots(p)" in js  # 股数、价位、止损都现算，不另抄一份
    assert "M.stops(p, set, marks)" in js and "M.outcome(p)" in js
    assert 'title="策略"' not in js and 'data-at-guide="1"' in (STATIC / "auto-trade.js").read_text(encoding="utf-8")


def test_quotes_come_over_the_panel_connection_and_polling_is_only_a_fallback():
    """连着长连接时页面只报要哪些股票、收推送；断了才自己去问。"""
    out = stage("""
      let told = 0, ready = true; const asks = () => calls.filter((u) => u.startsWith("/api/picks/quotes")).length;
      w.DeskPanel = { syncPresence: () => { told++; } }; w.__PANEL_LIVE = { isWsReady: () => ready };
      await open({}, {}); out.told = told; out.symbols = w.AutoTradePage.symbols();
      const q = (last) => ({ rows: [{ symbol: "ABCD", last, price_source: "live" }, { symbol: "OTHER", last: 5 }] });
      w.AutoTradePage.onQuotes(q(102)); out.first = el("at-last").textContent; out.net = text("at-net");
      w.AutoTradePage.onQuotes(q(103)); out.second = el("at-last").textContent; out.other = !!ctx.quote("OTHER");
      let n = asks(); await ctx.pull(); out.live = asks() - n; ready = false; n = asks(); await ctx.pull(); out.down = asks() - n""")
    assert out["told"] == 1 and out["symbols"] == ["ABCD"]
    assert out["first"] == "102.00" and out["second"] == "103.00" and "+160" in out["net"].replace(" ", "")
    assert out["other"] is False
    assert out["live"] == 0 and out["down"] == 1
