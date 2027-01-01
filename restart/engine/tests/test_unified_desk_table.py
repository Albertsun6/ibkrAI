"""统一超级表格引擎（positions / picks / orders）与 IBKR 持仓增强测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.table_config import desk_tables_path, load_desk_tables
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


def test_desk_tables_api_roundtrip_and_reset(engine):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    r0 = client.get("/api/desk-tables")
    assert r0.status_code == 200
    body0 = r0.json()
    assert body0["ok"] is True
    assert set(body0["tables"].keys()) == {
        "positions",
        "picks",
        "orders",
        "screener",
        "ledger_attr",
        "ledger_pnl",
        "ledger_daily",
        "ledger_pos",
        "ledger_symbol",
        "ledger_fills",
        "bk_journal",
        "auto_trade",
        "order_archive",
        "order_fills",
        "news",
    }
    assert body0["tables"]["positions"]["trunc_int"] is True
    assert body0["tables"]["positions"]["trunc_v"] == 2
    assert body0["tables"]["positions"]["group_by"] == "flat"
    assert body0["tables"]["positions"]["hide_locked"] is True

    r1 = client.put(
        "/api/desk-tables/positions",
        json={
            "order": ["symbol", "name", "mv", "pnl", "cost"],
            "hidden": ["chg", "pct"],
            "widths": {"symbol": 140, "mv": 130, "bad": 9999},
            "preset": "risk",
            "trunc_int": True,
            "group_by": "underlying",
            "hide_locked": False,
        },
    )
    assert r1.status_code == 200
    saved = r1.json()["config"]
    assert saved["preset"] == "risk"
    assert saved["trunc_int"] is True
    assert saved["group_by"] == "underlying"
    assert saved["hide_locked"] is False
    assert saved["widths"] == {"symbol": 140, "mv": 130, "bad": 520}

    # 非 positions 页面不允许 underlying
    r_picks = client.put(
        "/api/desk-tables/picks",
        json={"preset": "compact", "group_by": "underlying", "hidden": ["hq"]},
    )
    assert r_picks.status_code == 200
    assert r_picks.json()["config"]["group_by"] == "flat"
    assert r_picks.json()["config"]["hidden"] == ["hq"]

    # 磁盘持久化校验
    disk = load_desk_tables(desk_tables_path(engine.cfg.data_dir))
    assert disk["positions"]["trunc_int"] is True
    assert disk["positions"]["group_by"] == "underlying"

    # 持仓与选股无固定锁定列：允许隐藏 symbol / code / name
    r_pos_hide = client.put("/api/desk-tables/positions", json={"hidden": ["symbol", "name"]})
    assert r_pos_hide.status_code == 200
    assert r_pos_hide.json()["config"]["hidden"] == ["symbol", "name"]
    r_picks_hide = client.put("/api/desk-tables/picks", json={"hidden": ["code", "name"]})
    assert r_picks_hide.status_code == 200
    assert r_picks_hide.json()["config"]["hidden"] == ["code", "name"]

    # 重置
    r_rst = client.post("/api/desk-tables/positions/reset")
    assert r_rst.status_code == 200
    assert r_rst.json()["config"]["preset"] == "standard"
    assert r_rst.json()["config"]["trunc_int"] is True
    assert r_rst.json()["config"]["group_by"] == "flat"
    assert r_rst.json()["config"]["hide_locked"] is True

    # 非法页面与非法 JSON
    assert client.put("/api/desk-tables/unknown", json={}).status_code == 404
    assert client.post("/api/desk-tables/unknown/reset").status_code == 404
    bad = client.put("/api/desk-tables/orders", content="not-json", headers={"Content-Type": "application/json"})
    assert bad.status_code == 400


def test_unified_desk_table_and_positions_frontend():
    node = shutil.which("node")
    assert node
    files = sorted((WEB / "static").rglob("*.js"))
    assert len(files) > 50
    bad = [f.name for f in files if subprocess.run([node, "--check", str(f)], capture_output=True).returncode]
    assert not bad, f"有语法错误：{bad}"

    script = r"""
const fs = require("fs");
const vm = require("vm");
const ls = {};
const elements = {};
const mounted = [];
let timers = [];
let nextTid = 1;

function makeClassList(el) {
  const set = new Set();
  return {
    add(...a) { a.forEach((x) => set.add(x)); el.className = Array.from(set).join(" "); },
    remove(...a) { a.forEach((x) => set.delete(x)); el.className = Array.from(set).join(" "); },
    contains(x) { return set.has(x); },
    toggle(x, f) { if (f === undefined) { if (set.has(x)) set.delete(x); else set.add(x); } else if (f) set.add(x); else set.delete(x); el.className = Array.from(set).join(" "); }
  };
}
function el(id) {
  if (!elements[id]) {
    const node = {
      id, textContent: "", innerHTML: "", value: "", hidden: false, style: {}, attrs: {}, listeners: {},
      className: "", parentNode: null,
      addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); },
      setAttribute(k, v) { this.attrs[k] = String(v); },
      getAttribute(k) { return this.attrs[k] || null; },
      appendChild(child) { child.parentNode = this; }
    };
    node.classList = makeClassList(node);
    elements[id] = node;
  }
  return elements[id];
}

const samplePositions = [
  { symbol: "IBKR", sec_type: "STK", qty: 3.9862, avg_cost: 60, cost_amount: 239.17, market_price: 75.5, market_value: 300.96, unrealized_pnl: 61.79, unrealized_pnl_pct: 0.2583, daily_pnl: 5.25, weight_pct: 0.45, display_name: "盈透证券", currency: "USD" },
  { symbol: "IBKR", sec_type: "OPT", expiry: "20261218", strike: 80, right: "C", multiplier: 100, days_to_expiry: 14, delta: 0.42, gamma: 0.03, theta: -0.05, vega: 0.12, qty: 1, avg_cost: 250, cost_amount: 250, market_price: 3.1, market_value: 310, unrealized_pnl: 60, unrealized_pnl_pct: 0.24, daily_pnl: 10, weight_pct: 0.46, display_name: "IBKR Call", currency: "USD" },
  { symbol: "NVDA", sec_type: "STK", qty: 10, avg_cost: 120, cost_amount: 1200, market_price: 135, market_value: 1350, unrealized_pnl: 150, unrealized_pnl_pct: 0.125, daily_pnl: -12.4, weight_pct: 0.09, display_name: "英伟达", currency: "USD" }
];
el("list-rows-positions").textContent = JSON.stringify(samplePositions);
el("books-pnl-json").textContent = JSON.stringify({ net_liquidation: 3000, daily: 2.85, daily_pct: 0.001, unrealized: 271.79, realized: 0, excess_liquidity: 1500, init_margin: 400, maint_margin: 300, cushion: 0.5 });
["vBooks", "books-th", "books-tb", "books-title", "books-tabs", "books-q", "books-count", "pos-overview", "books-cols", "books-csv", "books-side-btn", "books-side", "books-place", "books-detail-slot", "books-split"].forEach(el);

const window = {
  location: { hash: "#positions" },
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: makeClassList({}) },
    body: { appendChild() {} },
    getElementById(id) { return elements[id] || null; },
    addEventListener() {},
  },
  navigator: {},
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, tables: {}, rows: [] }); } }); },
  setTimeout(fn) { const id = nextTid++; timers.push({ id, fn }); return id; },
  clearTimeout(id) { timers = timers.filter((t) => t.id !== id); },
  setInterval() { return 1; },
  clearInterval() {},
  addEventListener() {},
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
  DeskPanel: {
    isWatched(sym) { return sym === "IBKR"; },
    toggleWatch() {},
    logoHtml(row) { return '<span class="lg">' + row.symbol[0] + "</span>"; },
    mountSharedDetail(sym) { mounted.push(sym); },
    restoreSharedDetail() { mounted.push("RESTORED"); }
  }
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2].replace("desk-table.js", "desk-table-modal.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
const realUI = { DeskUI: { esc: String } };
vm.runInNewContext(fs.readFileSync(process.argv[3].replace("desk-books.js", "desk-ui-plan.js"), "utf8"), { window: realUI });
vm.runInContext(fs.readFileSync(process.argv[3].replace("desk-books.js", "desk-ui.js"), "utf8"), window);
window.DeskUI.pie = realUI.DeskUI.pie;
window.localStorage.setItem("desk.posOvCollapsed", "0");
vm.runInContext(fs.readFileSync(process.argv[3].replace("desk-books.js", "desk-books-overview.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[3].replace("desk-books.js", "desk-books-orders.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), window);

const DT = window.DeskTable;
const DB = window.DeskBooks;
DB.open("positions");

// 1) 默认自动隐藏未解禁正股 IBKR（期权与 NVDA 仍正常显示），关闭开关后恢复显示 3.9862 碎股精度
if (el("books-tb").innerHTML.indexOf("3.9862") >= 0) throw new Error("expected locked IBKR STK hidden by default");
if (el("books-tb").innerHTML.indexOf("NVDA") < 0) throw new Error("expected NVDA visible");
if (el("pos-overview").innerHTML.indexOf("持仓市值") < 0) throw new Error("expected 持仓市值");
if (el("books-count").textContent !== "2") throw new Error("hidden locked stock must not be counted: " + el("books-count").textContent);
DT.setState("positions", { hide_locked: false }, DB.posSchema);
if (el("books-tb").innerHTML.indexOf("3.9862") < 0) throw new Error("expected IBKR fractional qty 3.9862 when hide_locked=false");
if (el("books-tb").innerHTML.indexOf("wt-bar") < 0) throw new Error("expected wt-bar");
if (el("pos-overview").innerHTML.indexOf("stroke-dasharray") < 0) throw new Error("expected pie");
if (el("books-tabs").innerHTML.indexOf("合并") < 0) throw new Error("expected underlying toggle");

// 2) 默认开启总额整数截断：持仓数量保留完整碎股 3.9862，金额列截断并带 trunc-num 与精确值气泡
if (el("books-tb").innerHTML.indexOf("trunc-num") < 0) throw new Error("expected trunc-num class by default");
if (el("books-tb").innerHTML.indexOf("精确值 300.96") < 0) throw new Error("expected exact tooltip for market_value 300.96");
if (el("books-tb").innerHTML.indexOf("3.9862") < 0) throw new Error("expected qty 3.9862 to stay full precision");
DT.setState("positions", { trunc_int: false, trunc_v: 2 }, DB.posSchema);
if (el("books-tb").innerHTML.indexOf("300.96") < 0 || el("books-tb").innerHTML.indexOf("trunc-num") >= 0) {
  throw new Error("expected full decimals when trunc_int=false");
}
DT.setState("positions", { trunc_int: true, trunc_v: 2 }, DB.posSchema);

// 3) 切换风控全景预设 & 期权 Greeks 预设
DT.applyPreset("positions", "risk", DB.posSchema);
if (el("books-th").innerHTML.indexOf("组合 Delta") < 0) throw new Error("risk preset missing 组合 Delta");
DT.applyPreset("positions", "options", DB.posSchema);
if (el("books-th").innerHTML.indexOf("Theta") < 0) throw new Error("options preset missing Theta");

// 4) 按标的聚合（IBKR 有正股 + 期权，应生成 grp-parent 和 grp-child）
DT.setState("positions", { group_by: "underlying" }, DB.posSchema);
if (el("books-tb").innerHTML.indexOf("grp-parent") < 0 || el("books-tb").innerHTML.indexOf("grp-child") < 0) {
  throw new Error("expected grp-parent and grp-child for IBKR");
}

// 5) CSV 导出（含公式注入防护）
const csv = DT.exportCsv("test.csv", [{ k: "symbol", t: "代码" }, { k: "name", t: "名称" }], [{ symbol: "IBKR", name: "=SUM(A1)" }], null);
if (!csv.startsWith("\uFEFF") || csv.indexOf("IBKR") < 0) throw new Error("bad csv");
if (csv.indexOf("'=SUM(A1)") < 0) throw new Error("csv formula injection not escaped: " + csv);

// 5b) resetState 取消排队中的 PUT 防抖定时器
DT.setState("positions", { trunc_int: true }, DB.posSchema);
if (timers.length < 1) throw new Error("expected debounced PUT timer");
DT.resetState("positions", DB.posSchema);
if (timers.length !== 0) throw new Error("resetState did not clear debounced PUT timer");

// 6) 进入持仓页默认展开右侧共享详情抽屉，toggleDetail 可手动收起且 apply 不强行弹回，再 toggleDetail 展开，close 时恢复
if (el("books-side").hidden !== false) throw new Error("side drawer should open by default on positions");
if (mounted.indexOf("NVDA") < 0 && mounted.indexOf("IBKR") < 0) throw new Error("expected auto mountSharedDetail call on open");
DB.toggleDetail();
if (el("books-side").hidden !== true) throw new Error("toggleDetail should close drawer");
DB.apply({ positions: samplePositions, pnl: { net_liquidation: 3000 } });
if (el("books-side").hidden !== true) throw new Error("apply should not reopen user-closed drawer");
DB.toggleDetail();
if (el("books-side").hidden !== false) throw new Error("toggleDetail should reopen drawer");
DB.close({ keepLines: false });
if (mounted[mounted.length - 1] !== "RESTORED") throw new Error("expected restoreSharedDetail on close");

// 7) 持仓页与选股页统一：只有编号列固定在最前、无行内交易按钮、关注与位置调整统一置于最后一列「关注/排序」
const posLocked = DB.posSchema.columns.filter((c) => c.stk || c.pin).map((c) => c.k).join();
if (posLocked !== "no") {
  throw new Error("positions schema should only pin the number column: " + JSON.stringify(posLocked));
}
const booksBodyHtml = (DB.open("positions"), el("books-tb").innerHTML);
const booksHeadHtml = el("books-th").innerHTML;
if (booksBodyHtml.indexOf("mini-buy") >= 0 || booksBodyHtml.indexOf('class="mini"') >= 0) {
  throw new Error("positions still uses .mini button class: " + booksBodyHtml);
}
if (booksHeadHtml.replace(/<t[hd] data-k="no"[^>]*>/g, "").indexOf("stk") >= 0 || booksBodyHtml.replace(/<t[hd] data-k="no"[^>]*>/g, "").indexOf("stk") >= 0) {
  throw new Error("only the number column may be sticky on positions");
}
if (booksHeadHtml.indexOf('data-k="act"') < 0 || booksHeadHtml.indexOf("关注/排序") < 0 || booksHeadHtml.indexOf("交易") >= 0) {
  throw new Error("positions header should have trailing 关注/排序 column without 交易: " + booksHeadHtml);
}
if (booksHeadHtml.indexOf("最新价") < 0) {
  throw new Error("positions header should align last column title to 最新价: " + booksHeadHtml);
}
if (booksHeadHtml.indexOf('data-k="qty"') < 0 || booksHeadHtml.indexOf(">持仓<") < 0) {
  throw new Error("positions qty header should be titled 持仓: " + booksHeadHtml);
}
if (el("vBooks").attrs["data-book"] !== "positions") {
  throw new Error("vBooks should set data-book=positions on #positions: " + JSON.stringify(el("vBooks").attrs));
}
if (!/<td data-k="qty"[^>]*><span class="num up">10<\/span><\/td>/.test(booksBodyHtml)) {
  throw new Error("long position qty should render green .num.up: " + booksBodyHtml);
}
const totQtyCell = (booksBodyHtml.split('class="tot"')[1] || "").match(/<td data-k="qty"[^>]*>([\s\S]*?)<\/td>/);
if (!totQtyCell || totQtyCell[1].indexOf("num up") >= 0 || totQtyCell[1].indexOf("num down") >= 0) {
  throw new Error("total row qty should stay neutral without up/down: " + (totQtyCell ? totQtyCell[0] : "missing"));
}
// 空头持仓渲染红色 .num.down
DB.apply({
  positions: samplePositions.concat([
    { symbol: "TSLA", sec_type: "STK", qty: -200, avg_cost: 300, cost_amount: -60000, market_price: 290, market_value: -58000, unrealized_pnl: 2000, unrealized_pnl_pct: 0.0333, daily_pnl: 500, weight_pct: -0.2, display_name: "特斯拉", currency: "USD" }
  ]),
  pnl: { net_liquidation: 3000 }
});
if (!/<td data-k="qty"[^>]*><span class="num down">-200<\/span><\/td>/.test(el("books-tb").innerHTML)) {
  throw new Error("short position qty should render red .num.down: " + el("books-tb").innerHTML);
}
DB.apply({ positions: samplePositions, pnl: { net_liquidation: 3000 } });
if (
  booksBodyHtml.indexOf('data-book-act="close"') >= 0 ||
  booksBodyHtml.indexOf('data-book-act="buy"') >= 0 ||
  booksBodyHtml.indexOf('data-book-act="sell"') >= 0 ||
  booksBodyHtml.indexOf('data-book-act="opt"') >= 0
) {
  throw new Error("positions rows must not render inline 平仓/买/卖/期权 trade buttons: " + booksBodyHtml);
}
const posSymCell = booksBodyHtml.match(/<td data-k="symbol"[^>]*>([\s\S]*?)<\/td>/);
if (!posSymCell || posSymCell[1].indexOf("data-bstar") >= 0 || posSymCell[1].indexOf("row-star") >= 0) {
  throw new Error("positions symbol cell should not contain follow star: " + (posSymCell ? posSymCell[0] : "missing"));
}
const posActCell = booksBodyHtml.match(/<td data-k="act"[^>]*>([\s\S]*?)<\/td><\/tr>/);
if (
  !posActCell ||
  posActCell[1].indexOf('data-bstar="') < 0 ||
  posActCell[1].indexOf('data-pos-move="-1"') < 0 ||
  posActCell[1].indexOf('data-pos-move="1"') < 0
) {
  throw new Error("positions trailing act cell must contain star and move buttons: " + booksBodyHtml);
}
const totChunk = booksBodyHtml.split('class="tot"')[1] || "";
if (totChunk.indexOf("data-book-act=") >= 0 || totChunk.indexOf("data-bstar=") >= 0 || totChunk.indexOf("data-pos-move=") >= 0) {
  throw new Error("positions total row must not render action buttons: " + totChunk);
}
if (booksBodyHtml.indexOf('class="stock-link"') < 0 || booksBodyHtml.indexOf('class="nmc"') < 0) {
  throw new Error("missing unified cell markup in positions: " + booksBodyHtml);
}
// 7b) 点击第 2 行「↑」上移按钮后行序上移并落盘 desk.posRowOrder
const beforeRows = Array.from(el("books-tb").innerHTML.matchAll(/data-row-key="([^"]+)"/g)).map((m) => m[1]);
if (beforeRows.length < 2) throw new Error("expected >= 2 position rows for reorder test: " + JSON.stringify(beforeRows));
const secondKey = beforeRows[1];
const mvBtn = {
  getAttribute(k) { return k === "data-pos-move" ? "-1" : (k === "data-pos-mv" ? secondKey : null); }
};
(el("books-tb").listeners.click || []).forEach((fn) => fn({
  preventDefault() {},
  stopPropagation() {},
  target: { closest(sel) { return sel === "[data-pos-move]" ? mvBtn : null; } }
}));
const afterRows = Array.from(el("books-tb").innerHTML.matchAll(/data-row-key="([^"]+)"/g)).map((m) => m[1]);
if (afterRows[0] !== secondKey) {
  throw new Error("positions row move up failed: before=" + JSON.stringify(beforeRows) + " after=" + JSON.stringify(afterRows));
}
if (!ls["desk.posRowOrder"] || JSON.parse(ls["desk.posRowOrder"])[0] !== secondKey) {
  throw new Error("desk.posRowOrder not persisted: " + ls["desk.posRowOrder"]);
}

// 8) 共享行情 Store：盘前时段标签与跳价闪烁 + 共享行情与波动列（换手率/量比/盘前涨跌幅/期权IV）
const flashed = [];
const mockLastTd = {
  offsetWidth: 100,
  classList: {
    remove() {},
    add(c) { flashed.push(c); }
  }
};
window.document.querySelectorAll = (sel) => (sel.indexOf('NVDA') >= 0 ? [mockLastTd] : []);
DT.ingestMetrics([{ symbol: "NVDA", shares: 1000000, avg_vol: 500000, iv: 42.5 }]);
DB.onQuotes({ rows: [{ symbol: "NVDA", last: 134.87, pct: -2.5, chg: -3.45, vol: 20000, label: "盘前", pre_pct: -2.5 }] });
if (el("books-tb").innerHTML.indexOf("134.87 盘前") < 0) {
  throw new Error("positions did not render unified 最新价 + 盘前 session label: " + el("books-tb").innerHTML);
}
DB.onQuotes({ rows: [{ symbol: "NVDA", last: 135.10, pct: -2.3, chg: -3.22, vol: 20000, label: "盘前" }] });
if (flashed.indexOf("td-flash-up") < 0) {
  throw new Error("positions did not trigger td-flash-up on price uptick: " + JSON.stringify(flashed));
}
const sharedCols = DB.posSchema.columns.filter((c) => c.group === "共享行情与波动").map((c) => c.k);
["turn", "vr", "prePct", "iv"].forEach((k) => {
  if (sharedCols.indexOf(k) < 0) throw new Error("POS_SCHEMA missing shared market column: " + k);
});
DT.setState("positions", { hidden: DB.posSchema.columns.filter((c) => ["symbol", "name", "last", "turn", "vr", "iv"].indexOf(c.k) < 0 && !c.pin).map((c) => c.k) }, DB.posSchema);
if (el("books-tb").innerHTML.indexOf("2.00%") < 0 || el("books-tb").innerHTML.indexOf("42.5%") < 0) {
  throw new Error("positions shared market columns (turn/iv) did not compute from shared store: " + el("books-tb").innerHTML);
}

console.log("ok");
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(WEB / "static" / "page-lifecycle.js"),
            str(WEB / "static" / "desk-table.js"),
            str(WEB / "static" / "desk-books.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
    books_src = (WEB / "static" / "desk-books.js").read_text(encoding="utf-8")
    assert "var(--bd)" not in books_src
    assert 'c.k !== "act"' in books_src
    desk_css = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
    assert '#vBooks .qt th[data-k="act"]' not in desk_css


def test_unified_picks_and_col_config_modal_in_node():
    node = shutil.which("node")
    assert node
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert 'id="btn-picks-csv"' in html
    assert 'id="books-csv"' in html
    desk_src = (
        (WEB / "static" / "desk.js").read_text(encoding="utf-8")
        + "\n"
        + (WEB / "static" / "desk-nav.js").read_text(encoding="utf-8")
        + "\n"
        + (WEB / "static" / "desk-picks-data.js").read_text(encoding="utf-8")
    )
    assert "DeskTable.renderHeaderHtml" in desk_src
    assert "DeskTable.bindHeaderInteractions" in desk_src
    assert "exportPicksCsv" in desk_src
    assert 'class="l picks-act"' in desk_src
    assert 'data-follow-move="-1"' in desk_src
    assert '<span class="mk">US</span>' not in desk_src
    assert "#col-pop" not in desk_src

    desk_css = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
    assert '#desk-tbl th[data-k="act"],\n#desk-tbl td[data-k="act"]' not in desk_css

    script = r"""
const fs = require("fs");
const vm = require("vm");
const ls = {};
const nodes = {};

function makeNode(id, tag) {
  const listeners = {};
  const attrs = {};
  const children = [];
  const cls = new Set();
  const node = {
    id: id || "",
    tagName: tag || "DIV",
    value: "",
    textContent: "",
    hidden: false,
    disabled: false,
    checked: false,
    offsetWidth: 396,
    offsetHeight: 480,
    style: {},
    children,
    classList: {
      add(...a) { a.forEach((x) => cls.add(x)); node.className = Array.from(cls).join(" "); },
      remove(...a) { a.forEach((x) => cls.delete(x)); node.className = Array.from(cls).join(" "); },
      contains(x) { return cls.has(x); },
      toggle(x, f) { if (f === undefined) { if (cls.has(x)) cls.delete(x); else cls.add(x); } else if (f) cls.add(x); else cls.delete(x); node.className = Array.from(cls).join(" "); },
    },
    _inner: "",
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    hasAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) || this._inner.indexOf(k) >= 0; },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
    appendChild(child) { children.push(child); child.parentNode = this; if (child.id) nodes[child.id] = child; return child; },
    getBoundingClientRect() { return { left: 900, right: 1020, top: 60, bottom: 84, width: 120, height: 24 }; },
    querySelector(sel) {
      if (sel === "[data-dt-body]") return bodySlot;
      if (sel === "[data-dt-count]") return countSlot;
      if (sel === "[data-dt-custom]") return customSlot;
      return null;
    },
    querySelectorAll() { return []; },
  };
  if (id) nodes[id] = node;
  return node;
}

const bodySlot = makeNode("", "DIV");
const countSlot = makeNode("", "SPAN");
const customSlot = makeNode("", "SPAN");
const aiMask = makeNode("ai-mask", "ASIDE");
aiMask.hidden = false;
aiMask.getBoundingClientRect = () => ({ left: 1060, right: 1440, width: 380, height: 800 });
makeNode("desk-tbl", "TABLE");
const deskTh = makeNode("desk-th", "THEAD");
const deskTb = makeNode("desk-tb", "TBODY");

const body = makeNode("", "BODY");
const window = {
  innerWidth: 1440,
  innerHeight: 900,
  document: {
    body,
    getElementById(id) { return nodes[id] || null; },
    createElement(tag) { return makeNode("", tag.toUpperCase()); },
    addEventListener() {},
  },
  addEventListener() {},
  removeEventListener() {},
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, tables: {} }); } }); },
  setTimeout() { return 1; },
  clearTimeout() {},
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1].replace("desk-table.js", "desk-table-modal.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);

const DT = window.DeskTable;
const PD = window.DeskPicksData;
const schema = {
  columns: [
    { k: "code", t: "代码", group: "核心行情", l: 1, stk: 1, pin: 1, w: 120 },
    { k: "name", t: "名称", group: "核心行情", l: 1, stk: 2, pin: 1, w: 180 },
    { k: "last", t: "现价", group: "核心行情", w: 100 },
    { k: "pct", t: "涨跌幅", group: "核心行情", w: 100, absSort: 1 },
    { k: "pe", t: "市盈率", group: "估值", w: 100, defaultHidden: true },
    { k: "ceo", t: "CEO", group: "公司概况", w: 120 },
  ],
  presets: [
    { id: "standard", label: "全部", columns: ["code", "name", "last", "pct", "ceo"] },
  ],
};
DT.register("picks", schema);

// 1) nextSortState 支持选股首击升序 / 次击降序 / 三击重置 & 统一 ▲/▼
let srt = DT.nextSortState({ key: "", dir: 0 }, "last", { firstDir: 1, allowReset: true });
if (srt.dir !== 1 || DT.sortIndicator(srt, "last") !== " ▲" || DT.ariaSort(srt, "last") !== "ascending") {
  throw new Error("expected first click ascending ▲: " + JSON.stringify(srt));
}
srt = DT.nextSortState(srt, "last", { firstDir: 1, allowReset: true });
if (srt.dir !== -1 || DT.sortIndicator(srt, "last") !== " ▼" || DT.ariaSort(srt, "last") !== "descending") {
  throw new Error("expected second click descending ▼: " + JSON.stringify(srt));
}
srt = DT.nextSortState(srt, "last", { firstDir: 1, allowReset: true });
if (srt.dir !== 0 || DT.ariaSort(srt, "last") !== "none") {
  throw new Error("expected third click reset: " + JSON.stringify(srt));
}

// 2) openConfigModal：搜索框独立于 body 之外、显示计数、包含 CSV 与跨组排序按钮
let changes = 0;
DT.openConfigModal({
  pageId: "picks",
  schema,
  anchor: { getBoundingClientRect() { return { left: 900, right: 1200, top: 60, bottom: 84 }; } },
  onChange() { changes += 1; },
  onExportCsv() {},
});
const modal = nodes["desk-col-modal"];
if (!modal || !modal.classList.contains("on")) throw new Error("modal did not open");
if (modal.innerHTML.indexOf('data-dt-search') < 0) throw new Error("missing search input in modal shell");
if (modal.innerHTML.indexOf('data-dt-csv') < 0) throw new Error("missing CSV button in picks modal footer");
if (countSlot.textContent !== "已显示 5 / 6 列") throw new Error("unexpected count text: " + countSlot.textContent);

// AI 抽屉展开时，弹窗左边界应避让 aiMask.left (1060)
const leftPx = parseInt(modal.style.left, 10);
if (!(leftPx + 396 <= 1060)) throw new Error("modal overlaps AI drawer: left=" + leftPx);

// ceo（公司概况组）紧跟 pct（核心行情组），跨组上移应把 ceo 排到 pct 之前！
if (bodySlot.innerHTML.indexOf('data-dt-up="ceo"') < 0) throw new Error("missing up button for ceo");
modal.onclick({ target: { closest(sel) { return sel === "[data-dt-up]" ? { disabled: false, getAttribute() { return "ceo"; } } : null; } } });
const nextOrd = DT.getState("picks", schema).order;
if (nextOrd.indexOf("ceo") > nextOrd.indexOf("pct")) throw new Error("cross-group move failed: " + JSON.stringify(nextOrd));
if (changes !== 1) throw new Error("expected onChange fired after cross-group move");

// 隐藏列分组一键全显 & 搜索筛选
if (bodySlot.innerHTML.indexOf('data-dt-grp-show="估值"') < 0) throw new Error("missing group show-all button for hidden group");
modal.onclick({ target: { closest(sel) { return sel === "[data-dt-grp-show]" ? { getAttribute() { return "估值"; } } : null; } } });
if (DT.getState("picks", schema).hidden.indexOf("pe") >= 0) throw new Error("group show-all did not reveal pe");

modal.oninput({ target: { value: "市盈率", hasAttribute(a) { return a === "data-dt-search"; } } });
if (bodySlot.innerHTML.indexOf("市盈率") < 0 || bodySlot.innerHTML.indexOf("CEO") >= 0) {
  throw new Error("search filter failed: " + bodySlot.innerHTML);
}

// 3) 真实选股列表（DeskPicksData）：只有编号列固定在最前、无行内交易按钮、关注星标与调序按钮统一置于最后一列
const lockedCols = PD.COLS.filter((c) => c.stk || c.pin).map((c) => c.k).join();
if (lockedCols !== "no") {
  throw new Error("picks COLS should only pin the number column: " + JSON.stringify(lockedCols));
}
DT.register("picks_real", PD.PICKS_SCHEMA);
modal.classList.remove("on");
DT.openConfigModal({ pageId: "picks_real", schema: PD.PICKS_SCHEMA });
if (bodySlot.innerHTML.split("is-lock").length !== 2 || bodySlot.innerHTML.split(">固定<").length !== 2) {
  throw new Error("picks config modal should lock only the number column: " + bodySlot.innerHTML);
}

const sampleRows = [
  { symbol: "NVDA", name: "英伟达", group: "AI" },
  { symbol: "TSLA", name: "特斯拉", group: "AI" },
];
const sampleQuotes = { NVDA: { last: 133.37, pct: -1.2, label: "盘前" }, TSLA: { last: 407.5, pct: 0.8, label: "盘前" } };
function makePicksCtx(grp) {
  return {
    getGroup: () => grp,
    getRows: () => sampleRows,
    getQuery: () => "",
    getSort: () => ({ key: "", dir: 0, mode: "val" }),
    getSelected: () => "NVDA",
    getFollowState: () => ({ symbols: ["NVDA"], rowsMap: {} }),
    followDisplayList: () => ["NVDA"],
    passFilter: () => true,
    rowInGroup: () => true,
    picksState: () => DT.getState("picks_real", PD.PICKS_SCHEMA),
    visCols: () => DT.visibleColumns(PD.COLS, DT.getState("picks_real", PD.PICKS_SCHEMA)),
    colWidth: PD.colWidth,
    colStyle: PD.colStyle,
    cellText: (row, col) => PD.cellText(row, col, {}, sampleQuotes),
    cellClass: (row, col) => PD.cellClass(row, col, {}, sampleQuotes),
    logoHtml: (row) => '<span class="lg">' + row.symbol[0] + "</span>",
    sortValue: (row, key) => PD.sortValue(row, key, {}, sampleQuotes),
  };
}

// 关注分组：表头最后列为「关注/排序」、无 stk 类、无交易按钮、code 列无星标、最后列含星标与 ↑↓
PD.renderHead(makePicksCtx("关注"));
PD.renderBody(makePicksCtx("关注"));
if (deskTh.innerHTML.replace(/<t[hd] data-k="no"[^>]*>/g, "").indexOf("stk") >= 0 || deskTb.innerHTML.replace(/<t[hd] data-k="no"[^>]*>/g, "").indexOf("stk") >= 0) {
  throw new Error("only the number column may be sticky on picks");
}
if (deskTh.innerHTML.indexOf("关注/排序") < 0 || deskTh.innerHTML.indexOf("交易") >= 0) {
  throw new Error("unexpected follow header: " + deskTh.innerHTML);
}
if (deskTb.innerHTML.indexOf("data-picks-trade") >= 0) {
  throw new Error("picks table should not render inline trade buttons: " + deskTb.innerHTML);
}
const followCodeCell = deskTb.innerHTML.match(/<td data-k="code"[^>]*>([\s\S]*?)<\/td>/);
if (!followCodeCell || followCodeCell[1].indexOf("data-follow-toggle") >= 0 || followCodeCell[1].indexOf("row-star") >= 0) {
  throw new Error("code cell should not contain follow star: " + (followCodeCell ? followCodeCell[0] : "missing"));
}
const followActCell = deskTb.innerHTML.match(/<td data-k="act"[^>]*>([\s\S]*?)<\/td><\/tr>/);
if (
  !followActCell ||
  followActCell[1].indexOf('data-follow-toggle="NVDA"') < 0 ||
  followActCell[1].indexOf('data-follow-move="-1"') < 0 ||
  followActCell[1].indexOf('data-follow-move="1"') < 0
) {
  throw new Error("follow act cell must be last td with star and move buttons: " + deskTb.innerHTML);
}

// 全部分组：表头最后列为「关注」、最后列含星标且不含 ↑↓ 排序按钮
PD.renderHead(makePicksCtx("全部"));
PD.renderBody(makePicksCtx("全部"));
if (deskTh.innerHTML.indexOf(">关注</span><span class=\"rz\"></span></th>") < 0 || deskTh.innerHTML.indexOf("关注/排序") >= 0) {
  throw new Error("unexpected all-group header: " + deskTh.innerHTML);
}
if (deskTb.innerHTML.indexOf("data-follow-move") >= 0 || deskTb.innerHTML.indexOf("data-picks-trade") >= 0) {
  throw new Error("all-group body should not have move or trade buttons: " + deskTb.innerHTML);
}
if (deskTb.innerHTML.indexOf('data-follow-toggle="TSLA"') < 0) {
  throw new Error("all-group body missing follow toggle for TSLA: " + deskTb.innerHTML);
}

console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "desk-table.js"), str(WEB / "static" / "desk-picks-data.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
