"""#105 / #112：持仓现价变了，整行底色闪一下。

只看显示出来的现价。首次加载、价格没变、排序都不加 class。
没有开关，旧的 ibkr-row-flash=0 也仍然闪。期权行同一套。合计行不闪。不出声，不改字号。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ibkr_engine.web.pages.lists import list_toolbar

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
LIST_JS = WEB / "static" / "list-table.js"
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")


def test_flash_colors_live_in_both_palettes_and_do_not_change_type_size():
    dark = CSS.split(":root {", 1)[1].split('html[data-theme="light"] {', 1)[0]
    light = CSS.split('html[data-theme="light"] {', 1)[1].split("}", 1)[0]
    assert "--flash-up: color-mix(in srgb, var(--green) 32%, transparent);" in dark
    assert "--flash-down: color-mix(in srgb, var(--red) 30%, transparent);" in dark
    assert "--flash-ms: 1200ms;" in dark
    assert "--flash-up: color-mix(in srgb, var(--green) 18%, transparent);" in light
    assert "--flash-down: color-mix(in srgb, var(--red) 16%, transparent);" in light
    assert "--green: #7dbe7a;" in dark and "--red: #e06a5c;" in dark
    assert "--green: #0d7a32;" in light and "--red: #b42318;" in light
    anim = CSS.split("@keyframes row-flash", 1)[1].split("@media (prefers-reduced-motion: reduce)", 1)[0]
    assert "font-size" not in anim
    assert "line-height" not in anim
    assert "8.333%" in anim and "33.333%" in anim
    reduced = CSS.split("@media (prefers-reduced-motion: reduce)", 1)[1].split("}", 1)[0]
    assert "animation: none" in reduced
    assert "range-near-high" in anim and "range-out-low" in anim
    assert ".flash-toggle" not in CSS


def test_positions_toolbar_has_no_flash_switch():
    html = list_toolbar("positions")
    assert 'id="positions-view-toggle"' in html
    assert "positions-flash-toggle" not in html
    assert "flash-toggle" not in html
    assert ">闪烁<" not in html
    js = LIST_JS.read_text(encoding="utf-8")
    assert "positions-flash-toggle" not in js
    assert 'removeItem("ibkr-row-flash")' in js
    assert "new Audio" not in js and "speechSynthesis" not in js and ".play(" not in js


def test_js_flashes_shown_price_only():
    node = shutil.which("node")
    assert node, "需要 node 来跑持仓行闪烁"
    script = r"""
const s = require(process.argv[1]);
function fail(msg) { console.error(msg); process.exit(1); }

let clock = 5000;
performance.now = function () { return clock; };

const mem = {};
global.localStorage = {
  getItem(k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
  setItem(k, v) { mem[k] = String(v); },
  removeItem(k) { delete mem[k]; },
};
let reduce = false;
global.matchMedia = function () { return { matches: reduce }; };

function el() {
  return {
    textContent: "",
    innerHTML: "",
    value: "",
    hidden: false,
    attrs: {},
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    addEventListener() {},
    classList: { add() {}, remove() {}, contains() { return false; } },
  };
}
const els = {};
function box(id) { if (!els[id]) els[id] = el(); return els[id]; }
const spec = {
  positions: {
    totals: true,
    columns: [
      { key: "product", type: "product", sort_type: "text", sort_key: "symbol", label: "产品" },
      { key: "market_price", type: "price", sort_type: "num", sort_key: "market_price", align: "num", label: "现价" },
      { key: "unrealized_pnl", type: "pnl", sort_type: "num", sort_key: "unrealized_pnl", align: "num", label: "未实现盈亏" },
    ],
  },
  options: {
    totals: true,
    columns: [
      { key: "product", type: "product_opt", sort_type: "text", sort_key: "symbol", label: "产品" },
      { key: "market_price", type: "price", sort_type: "num", sort_key: "market_price", align: "num", label: "现价" },
    ],
  },
};
box("list-columns").textContent = JSON.stringify(spec);
box("positions-body");
box("options-body");
box("list-rows-positions");
global.document = {
  hidden: false,
  readyState: "complete",
  documentElement: { setAttribute() {}, getAttribute() { return "dark"; } },
  getElementById(id) { return els[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};

function row(symbol, conId, price, sec, extra) {
  return Object.assign({
    symbol: symbol,
    con_id: conId,
    sec_type: sec || "STK",
    market_price: price,
    unrealized_pnl: sec === "OPT" ? 2 : 1,
    qty: 1,
    display_name: symbol,
    market_value: 100,
    local_symbol: "",
  }, extra || {});
}
let book = [
  row("AAPL", 10, 100, "STK"),
  row("NOK", 20, 5, "STK"),
  row("AAPL", 11, 3.5, "OPT", { local_symbol: "AAPL  261016C00180000" }),
];
function apply() { s.applyPositions({ positions: book, status: { connected: true } }); }
function body() { return els["positions-body"].innerHTML; }
function optBody() { return els["options-body"].innerHTML; }
function tr(html, key) {
  const mark = 'data-key="' + key + '"';
  const at = html.indexOf(mark);
  if (at < 0) return "";
  return html.slice(html.lastIndexOf("<tr", at), html.indexOf("</tr>", at));
}
function flashed(html, key) {
  const line = tr(html, key);
  if (!line) fail("missing " + key);
  if (line.indexOf("flash-up") >= 0) return "up";
  if (line.indexOf("flash-down") >= 0) return "down";
  return "";
}
function totalHasFlash(html) {
  const at = html.indexOf('class="list-total"');
  if (at < 0) fail("no total");
  return html.slice(at, html.indexOf("</tr>", at)).indexOf("flash-") >= 0;
}

apply();
if (body().indexOf("flash-") >= 0) fail("first positions " + body());
if (optBody().indexOf("flash-") >= 0) fail("first options");
if (totalHasFlash(body())) fail("total first");

apply();
if (body().indexOf("flash-") >= 0) fail("unchanged");
if (optBody().indexOf("flash-") >= 0) fail("opt unchanged");

s.writeSort("positions", { key: "symbol", dir: "desc", type: "text" });
apply();
if (body().indexOf("flash-") >= 0) fail("sort added flash");
if (body().indexOf('data-key="c:20"') > body().indexOf('data-key="c:10"')) fail("sort order");
s.writeSort("positions", { key: "symbol", dir: "asc", type: "text" });

book[0].market_price = 101;
clock = 5200;
apply();
if (flashed(body(), "c:10") !== "up") fail("up " + tr(body(), "c:10"));
if (flashed(body(), "c:20") !== "") fail("nok flashed");
if (tr(body(), "c:10").indexOf("--flash-elapsed") >= 0) fail("fresh delay");
if (totalHasFlash(body())) fail("total flashed");
if (optBody().indexOf("flash-") >= 0) fail("opt flashed with stock");

clock = 5600;
apply();
const cont = tr(body(), "c:10");
if (cont.indexOf("flash-up") < 0) fail("sort redraw dropped flash");
if (cont.indexOf("--flash-elapsed:-400ms") < 0) fail("delay " + cont);

book[0].market_price = 99;
clock = 5700;
apply();
const restarted = tr(body(), "c:10");
if (restarted.indexOf("flash-down") < 0 || restarted.indexOf("flash-up") >= 0) fail("restart " + restarted);
if (restarted.indexOf("--flash-elapsed") >= 0) fail("restart delay " + restarted);

clock = 7000;
apply();
if (body().indexOf("flash-") >= 0) fail("expired still on");

book[0].market_price = 99.004;
clock = 7100;
apply();
book[0].market_price = 99.001;
clock = 7300;
apply();
if (flashed(body(), "c:10") !== "") fail("subcent " + tr(body(), "c:10"));
book[0].market_price = 99.006;
clock = 7500;
apply();
if (flashed(body(), "c:10") !== "up") fail("shown cent " + tr(body(), "c:10"));

if (body().indexOf("positions-flash-toggle") >= 0 || body().indexOf("闪烁") >= 0) fail("switch ui");
localStorage.setItem("ibkr-row-flash", "0");
book[0].market_price = 90;
clock = 7700;
apply();
if (flashed(body(), "c:10") !== "down") fail("old off still flashes " + tr(body(), "c:10"));
if (localStorage.getItem("ibkr-row-flash") !== null) fail("pref kept");

book[2].market_price = 4.25;
clock = 8100;
apply();
if (flashed(optBody(), "c:11") !== "up") fail("option up " + tr(optBody(), "c:11"));
book[2].market_price = 4.1;
clock = 8300;
apply();
if (flashed(optBody(), "c:11") !== "down") fail("option down " + tr(optBody(), "c:11"));
if (totalHasFlash(optBody())) fail("option total");

book.push(row("IBM", null, 50, "STK", { con_id: null }));
clock = 8500;
apply();
if (body().indexOf('data-key="s:IBM|STK|"') < 0) fail("fallback key");
if (flashed(body(), "s:IBM|STK|") !== "") fail("new row flashed");
book[book.length - 1].market_price = 51;
clock = 8700;
apply();
if (flashed(body(), "s:IBM|STK|") !== "up") fail("fallback flash");

document.hidden = true;
book[1].market_price = 6;
clock = 8900;
apply();
if (body().indexOf("flash-") >= 0) fail("hidden");
document.hidden = false;
clock = 9100;
apply();
if (flashed(body(), "c:20") !== "") fail("hidden catchup");
book[1].market_price = 6.5;
clock = 9300;
apply();
if (flashed(body(), "c:20") !== "up") fail("visible again");

clock = 21000;
book[1].market_price = 7;
apply();
if (body().indexOf("flash-") >= 0 || optBody().indexOf("flash-") >= 0) fail("reconnect batch");
book[1].market_price = 7.5;
clock = 22000;
apply();
if (flashed(body(), "c:20") !== "up") fail("after reconnect");

reduce = true;
book[1].market_price = 8;
clock = 23000;
apply();
if (body().indexOf("flash-") >= 0) fail("reduced motion");
reduce = false;

s.writeView("positions", "underlying");
clock = 25000;
apply();
if (body().indexOf("list-group") < 0) fail("no group");
if (body().indexOf("flash-") >= 0) fail("view switch flashed");
book[0].market_price = 110;
clock = 26000;
apply();
if (flashed(body(), "g:AAPL") !== "up") fail("group " + tr(body(), "g:AAPL"));
if (flashed(body(), "c:10") !== "up") fail("child stock");
if (flashed(body(), "c:11") !== "") fail("option child flashed with stock");
book[2].market_price = 5;
clock = 28000;
apply();
if (flashed(body(), "c:11") !== "up") fail("option child");
if (flashed(body(), "g:AAPL") !== "up") fail("group follows option");
if (flashed(body(), "c:10") !== "") fail("stock still flashing");

book.push(row("ZERO", 30, 0, "STK"));
clock = 30000;
apply();
book[book.length - 1].market_price = 4;
clock = 31000;
apply();
if (flashed(body(), "c:30") !== "") fail("from zero");
book[book.length - 1].market_price = 4.5;
clock = 32000;
apply();
if (flashed(body(), "c:30") !== "up") fail("after zero");
"""
    proc = subprocess.run([node, "-e", script, str(LIST_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
