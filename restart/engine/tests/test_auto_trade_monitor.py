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
let dialog = null; w.DeskUI.confirm = (o) => { dialog = o; o.held = !!o.hold; return Object.assign(() => {}, { hold: (on) => { o.held = on; } }); };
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
  routes["/api/auto-trade/check"] = () => ({ ok: true, state: "ok", text: "", notes: [] });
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


def test_price_outside_the_range_cannot_be_submitted():
    """现价在最高最低之外或没拿到，提交点不了、写明原因；回到里面就能点；确认框开着时跑出去也不收。"""
    out = stage("""
      await open({}, {});
      let q = null; routes["/api/picks/quotes"] = () => ({ ok: true, rows: q ? [{ symbol: "ABCD", price_source: "session", ...q }] : [] });
      const see = async (next) => { q = next; await ctx.pull("ABCD"); return [el("at-save").disabled, el("at-err").textContent]; };
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 30, live: true });
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1"; await wait();
      out.none = await see(null); out.high = await see({ last: 104.01 }); out.low = await see({ last: 99.99 });
      out.edge = [await see({ last: 104 }), await see({ last: 100 })]; out.old = await see({ last: 102, price_source: "bar_close" }); out.delayed = await see({ last: 102, delayed: true });
      const save = () => w.AutoTradeForm.onClick({ target: el("x") }, (n) => n === "save" ? "1" : null);
      await see({ last: 105 }); save(); out.asked = !!dialog;
      await see({ last: 102 }); save(); out.fine = dialog.check(); await see({ last: 99 }); out.left = dialog.check();""")
    assert out["none"] == [True, "没拿到现价，不能挂"] and out["old"] == out["none"]
    assert out["high"] == [True, "现价 104.01 高过最高价 104.00，不能挂"] and out["low"] == [True, "现价 99.99 低过最低价 100.00，不能挂"]
    assert out["edge"] == [[False, ""], [False, ""]] and out["delayed"] == [False, ""]
    assert out["asked"] is False and out["fine"] == "" and "低过最低价" in out["left"]


def test_voice_waits_for_a_price_then_opens_the_confirm_box():
    """AI 填完时还没有现价：等到了再弹确认框；价在外面就不弹，回来了也不再自己弹。"""
    script = """
      await open({}, {});
      let q = null; routes["/api/picks/quotes"] = () => ({ ok: true, rows: q ? [{ symbol: "ABCD", price_source: "session", last: q }] : [] });
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1";
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 30, live: true, ai: true });
      await wait(); await wait(); out.first = !!dialog;
      q = FIRST; await ctx.pull("ABCD"); out.second = !!dialog; q = 102; await ctx.pull("ABCD"); out.third = !!dialog"""
    assert stage(script.replace("FIRST", "102")) == {"first": False, "second": True, "third": True}
    assert stage(script.replace("FIRST", "105")) == {"first": False, "second": False, "third": False}


def test_a_waiting_plan_keeps_its_start_when_edited():
    """以前建好、还没开始的：开始时间不变，也不看现价；新建的带「现在」。"""
    out = stage("""
      await open({ state: "待开", start_ts: now + 7200, end_ts: now + 14400 }, {});
      const save = () => w.AutoTradeForm.onClick({ target: el("x") }, (n) => n === "save" ? "1" : null), sent = [];
      const put = () => { el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1"; };
      const go = async () => { save(); dialog.onOk(); await wait(); };
      w.AutoTradeForm.openPlan(ctx, ctx.plans()[0], null); put(); await wait();
      const all = routes["/api/auto-trade/plans"]; routes["/api/auto-trade/plans"] = (u, o) => { if (o && o.json) { sent.push(o.json); return { ok: true, plan_id: "p1" }; } return all(); };
      await go(); routes["/api/picks/quotes"] = () => ({ ok: true, rows: [{ symbol: "ABCD", price_source: "session", last: 102 }] });
      w.AutoTradeForm.openPlan(ctx, null, ctx.plans()[0]); put(); await wait(); await go();
      out.old = [sent[0].plan_id, sent[0].start - now, !!sent[0].now]; out.copy = [sent[1].plan_id, sent[1].now, sent[1].start <= now + 60, sent[1].end - now]""")
    assert out == {"old": ["p1", 7200, False], "copy": ["", True, True, 14400]}


def test_voice_without_shares_also_waits_for_a_price():
    """实盘、没说股数、一开始没有现价：价到了填上推荐的股数，再弹确认框。"""
    out = stage("""
      await open({}, {});
      let q = null; routes["/api/picks/quotes"] = () => ({ ok: true, rows: q ? [{ symbol: "ABCD", price_source: "session", last: q }] : [] });
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-strategy").value = "1";
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, live: true, ai: true }); el("at-shares").value = "";
      await wait(); await wait(); out.first = [!!dialog, el("at-err").textContent];
      q = 102; await ctx.pull("ABCD"); out.second = !!dialog""")
    assert out == {"first": [False, "没拿到现价，不能挂"], "second": True}


def test_new_price_does_not_wake_the_button_while_submitting():
    out = stage("""
      await open({}, {});
      routes["/api/picks/quotes"] = () => ({ ok: true, rows: [{ symbol: "ABCD", price_source: "session", last: 102 }] });
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 30, live: true });
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1"; await wait();
      w.AutoTradeForm.onClick({ target: el("x") }, (n) => n === "save" ? "1" : null);
      let answer; routes["/api/auto-trade/plans"] = () => new Promise((r) => { answer = r; });
      dialog.onOk(); await wait(); await ctx.pull("ABCD"); out.busy = el("at-save").disabled;
      answer({ ok: false, error: "没存上" }); await wait(); await ctx.pull("ABCD"); out.after = el("at-save").disabled""")
    assert out == {"busy": True, "after": False}


ORDERS = """[{ price: 98, side: -1, kind: "stop", qty: 100, no: 3, stop: 0 }, { price: 100, side: 1, kind: "entry", qty: 100, no: 9, stop: 98 }]"""


def test_keep_button_and_its_box():
    """留仓排在平仓左边；确认框写清多空、股数、止损也撤、以撤完为准；点确认才发。"""
    out = stage("""
      const press = () => w.AutoTradeRun.onClick({ target: el("x") });
      await open({}, { orders: ORDERS }); out.buttons = el("at-run-btns").innerHTML;
      const see = async (r) => { dialog = null; await open({}, { orders: ORDERS, ...r }); el("x").closest = (s) => s === "[data-atr-keep]" ? { getAttribute: () => "p1", hasAttribute: () => true, disabled: false } : null;
        press(); return dialog && (dialog.title + dialog.bodyHtml).replace(/<[^>]+>/g, ""); };
      out.long = await see({}); out.short = await see({ pos: -100 }); out.none = await see({ pos: 0, lots: [] });
      out.before = calls.filter((u) => u.includes("paper/act")).length;
      const was = routes["/api/auto-trade/paper"]; routes["/api/auto-trade/paper"] = (u, o) => { if (!u.endsWith("act")) return was(); out.sent = o.json; return { ok: true }; }; await dialog.onOk(); await wait(); out.toast = toasts.pop()""".replace("ORDERS", ORDERS))
    b = out["buttons"]
    assert b.index("data-atr-hold") < b.index("data-atr-edit") < b.index("data-atr-keep") < b.index("data-atr-flat")
    assert "止损也撤" in out["long"] and "100 股留着" in out["long"] and "以撤完为准" in out["long"] and "照样平" in out["long"]
    assert "空" in out["short"] and "没有持仓，撤完就结束" in out["none"]
    assert out["before"] == 0 and out["sent"]["action"] == "keep" and out["toast"][0] == "正在留仓"


def test_keep_is_grey_when_it_cannot_be_done():
    out = stage("""
      const off = async (p, r, prog) => { await open(p, r, prog); return /data-atr-keep="p1" disabled/.test(el("at-run-btns").innerHTML); };
      out.ok = await off({}, {}); out.late = await off({ end_ts: now + 20 }, {}); out.down = await off({}, {}, { connected: false });
      out.closing = await off({}, { doing: "平仓中" }); await off({ state: "已结束" }, { state: "已结束" }); out.over = !/data-atr-keep="p1" data-ai/.test(el("at-run-btns").innerHTML)""")
    assert out == {"ok": False, "late": True, "down": True, "closing": True, "over": True}


def test_while_keeping_and_after():
    """留仓中四个按钮都灰，写还有几张；结束后写留了多少；那一刻没现价写待核对，不写 0。"""
    out = stage("""
      await open({}, { kept: true, unpriced: false, doing: "留仓中", note: "还有 3 张没撤掉，到点单 1 张" });
      out.buttons = el("at-run-btns").innerHTML; out.run = text("at-run");
      await open({ state: "已结束", end_ts: now - 60 }, { state: "已结束", kept: true, unpriced: false, note: "留仓 100 股" }); out.done = text("at-run");
      await open({ state: "已结束", end_ts: now - 60 }, { state: "已结束", kept: true, unpriced: true, floating: 0, note: "留仓 100 股" }); out.unpriced = text("at-run"); out.net = text("at-net"); out.lots = Object.keys(els).map(text).filter((t) => t.includes("均价")).join(" ")""")
    assert out["buttons"].count(" disabled") == 4
    assert "还有 3 张没撤掉" in out["run"] and "止损时" not in out["run"]
    assert "留仓 100 股" in out["done"] and "+60" in out["done"].replace(" ", "")
    assert "待核对" in out["unpriced"] and "0" not in out["net"]
    assert "—" in out["lots"] and "+60" not in out["lots"]
