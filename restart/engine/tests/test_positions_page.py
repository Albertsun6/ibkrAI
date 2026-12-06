"""持仓页：去掉到期/乘数，公司中文名，盈亏百分比独立列，表头可排序。"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.company_names import contract_label, load_company_names, clear_company_name_cache
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SORT_JS = ROOT / "src" / "ibkr_engine" / "web" / "static" / "list-table.js"


def _positions_html(engine) -> str:
    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/")
    assert page.status_code == 200
    html = page.text
    start = html.index('id="page-positions"')
    end = html.index('id="page-orders"')
    return html[start:end]


def test_positions_columns_and_apple_name(engine, fake):
    fake.set_positions(
        [
            Position(
                "AAPL",
                265598,
                qty=10,
                market_price=190,
                market_value=1900,
                unrealized_pnl=100,
                unrealized_pnl_pct=0.0556,
                weight_pct=0.02,
                sec_type="STK",
            ),
            Position(
                "AAPL",
                99,
                qty=1,
                sec_type="OPT",
                expiry="2026-10-16",
                strike=180,
                right="CALL",
                multiplier=100,
                local_symbol="AAPL  261016C00180000",
                market_price=3.5,
                market_value=350,
            ),
        ]
    )
    pos = _positions_html(engine)
    assert "产品" in pos
    assert "公司名称" not in pos
    assert "类型" not in pos
    assert "未实现盈亏" in pos
    assert "未实现盈亏百分比" in pos
    assert "苹果" in pos
    # #108 持仓页默认有「离到期天数」。旧的「到期」列没有加回来。
    assert "离到期天数" in pos
    assert 'data-sort="days_to_expiry"' in pos
    assert 'data-sort="expiry"' not in pos
    assert 'class="num mono pnl-amt' in pos
    amt = pos.split('class="num mono pnl-amt', 1)[1].split("</td>", 1)[0]
    assert "%" not in amt
    # #46：未实现盈亏截断小数；100 是精确数，不画虚线。
    assert ">100" in amt and "100.00" not in amt and 'class="trunc"' not in amt
    assert 'class="num mono pnl-pct' in pos
    assert "5.6%" in pos
    for key in (
        "symbol",
        "qty",
        "avg_cost",
        "cost_amount",
        "market_price",
        "market_value",
        "unrealized_pnl",
        "unrealized_pnl_pct",
        "daily_pnl",
        "weight_pct",
    ):
        assert f'data-sort="{key}"' in pos
    assert 'data-sort="sec_type"' not in pos
    assert "<summary>消息</summary>" not in pos
    assert 'id="positions-messages"' not in pos
    assert "更新于" not in pos
    assert 'id="positions-view-toggle"' in pos
    assert pos.index('id="list-search-positions"') < pos.index('id="positions-view-toggle"')
    assert 'id="positions-segment-toggle"' in pos
    assert "期权" in pos
    whole = TestClient(create_app(engine))
    page = whole.get("/").text
    columns = page.split('id="list-columns">', 1)[1].split("</script>", 1)[0]
    assert '"key": "contract"' in columns
    assert "AAPL  261016C00180000" in pos
    from ibkr_engine.web.pages.lists import option_label

    assert option_label(
        {"symbol": "AAPL", "sec_type": "OPT", "expiry": "2026-10-16", "strike": 180, "right": "CALL"}
    ) in pos


def test_missing_name_table_does_not_error(engine, fake, tmp_path):
    engine.cfg = replace(engine.cfg, company_names_path=tmp_path / "missing.yaml")
    fake.set_positions([Position("AAPL", 1, qty=1, market_price=10, market_value=10, sec_type="STK")])
    pos = _positions_html(engine)
    assert "苹果" not in pos
    assert ">—<" in pos or ">—" in pos
    broken = tmp_path / "bad.yaml"
    broken.write_text("names: [", encoding="utf-8")
    assert load_company_names(broken) == {}
    assert load_company_names(tmp_path / "nope.yaml") == {}


def test_ibkr_chinese_name_is_in_the_table():
    clear_company_name_cache()
    table = load_company_names(ROOT / "config" / "company_names_zh.yaml")
    assert table["IBKR"].zh == "盈透证券集团股份有限公司"
    assert table["SPCX"].zh == "太空探索技术公司"
    assert table["SPCX"].en == "SpaceX"


def test_option_contract_label_keeps_expiry():
    label = contract_label("TSLA", "OPT", "", "2026-11-20", 250, "PUT")
    assert "2026-11-20" in label
    assert "250" in label
    assert "PUT" in label
    assert contract_label("AAPL", "STK", "AAPL", "", 0, "") == "AAPL"


def test_saved_sort_boot_still_binds_segment_and_column_config():
    """本地已有排序时，首屏渲染不能把分段和配置列的点击监听吃掉。"""
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node")
    script = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = [];
const nodes = {};
function makeEl(id) {
  if (nodes[id]) return nodes[id];
  const el = {
    id: id,
    hidden: id === "column-config",
    textContent: "",
    value: "",
    innerHTML: "",
    style: {},
    getAttribute: function (name) { return (this._attr && this._attr[name]) || ""; },
    setAttribute: function (name, value) { this._attr = this._attr || {}; this._attr[name] = String(value); },
    querySelector: function () { return null; },
    querySelectorAll: function () { return []; },
    addEventListener: function () {},
    closest: function () { return null; },
  };
  if (id === "list-columns") {
    el.textContent = JSON.stringify({
      positions: {
        columns: [{ key: "symbol", label: "产品", sort_key: "symbol", sort_type: "text" }],
        catalog: [{ key: "symbol", label: "产品", sort_key: "symbol", sort_type: "text" }],
        layout: { order: ["symbol"], hidden: [] },
      },
    });
  }
  if (id === "list-rows-positions") el.textContent = "[]";
  if (id === "column-config") {
    const list = { innerHTML: "" };
    el.querySelector = function (sel) {
      if (sel === ".column-config-list") return list;
      if (sel === ".column-config-error") return { hidden: true, textContent: "" };
      return null;
    };
  }
  nodes[id] = el;
  return el;
}
const document = {
  readyState: "complete",
  body: { getAttribute: function () { return "positions"; } },
  getElementById: function (id) { return makeEl(id); },
  querySelector: function () { return null; },
  querySelectorAll: function () { return []; },
  addEventListener: function (type, fn) { listeners.push({ type: type, fn: fn }); },
};
const mem = { "ibkr-list-sort:positions": JSON.stringify({ key: "qty", dir: "asc", type: "num" }) };
const window = {
  document: document,
  localStorage: {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
    setItem: function (k, v) { mem[k] = String(v); },
    removeItem: function (k) { delete mem[k]; },
  },
  addEventListener: function () {},
  WatchlistPage: { paintStars: function () { window.starred = true; } },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({
  window: window, document: document, console: console, setTimeout: setTimeout, clearTimeout: clearTimeout,
}), { filename: "list-table.js" });
const clicks = listeners.filter(function (item) { return item.type === "click"; });
if (!window.starred) process.exit(2);
if (clicks.length < 2) process.exit(3);
const stock = {
  getAttribute: function (name) { return name === "data-segment" ? "stock" : ""; },
  closest: function (sel) { return String(sel).indexOf("data-segment") >= 0 ? stock : null; },
};
clicks[0].fn({ target: stock, preventDefault: function () {} });
if (mem["ibkr-list-seg:positions"] !== "stock") process.exit(5);
const cols = {
  getAttribute: function (name) { return name === "data-column-config" ? "positions" : ""; },
  getBoundingClientRect: function () { return { left: 10, bottom: 20, right: 40 }; },
  closest: function (sel) { return String(sel).indexOf("data-column-config") >= 0 ? cols : null; },
};
clicks[1].fn({ target: cols });
if (makeEl("column-config").hidden) process.exit(6);
const src = fs.readFileSync(process.argv[1], "utf8");
if (src.indexOf("global.WatchlistPage") >= 0) process.exit(7);
"""
    proc = subprocess.run([node, "-e", script, str(SORT_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_position_sort_numbers_text_and_empty_last():
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node 来跑持仓排序函数")
    script = r"""
const s = require(process.argv[1]);
const rows = [
  { symbol: "B", name_zh: "微软", qty: 10, unrealized_pnl: "" },
  { symbol: "A", name_zh: "苹果", qty: 2, unrealized_pnl: 1 },
  { symbol: "C", name_zh: "", qty: 1, unrealized_pnl: -3 },
  { symbol: "合计", market_value: 1, is_total: true, qty: 99, unrealized_pnl: 0 },
];
const byQty = s.sortRows(rows, "qty", "asc", "num").map((r) => r.symbol);
if (byQty.join(",") !== "C,A,B,合计") process.exit(1);
const byQtyDesc = s.sortRows(rows, "qty", "desc", "num").map((r) => r.symbol);
if (byQtyDesc.join(",") !== "B,A,C,合计") process.exit(2);
const byName = s.sortRows(rows, "name_zh", "asc", "zh").map((r) => r.symbol);
if (byName[byName.length - 2] !== "C" || byName[byName.length - 1] !== "合计") process.exit(3);
const byPnl = s.sortRows(rows.filter((r) => !r.is_total), "unrealized_pnl", "asc", "num").map((r) => r.symbol);
if (byPnl[0] !== "C" || byPnl[byPnl.length - 1] !== "B") process.exit(5);
if (s.formatQtyDisplay(3.5761) !== "3") process.exit(6);
if (s.formatQtyDisplay(3023.909) !== "3,023") process.exit(7);
if (s.nextSortDir(null, "qty") !== "asc") process.exit(8);
if (s.nextSortDir({ key: "qty", dir: "asc" }, "qty") !== "desc") process.exit(9);
const groups = s.groupByUnderlying([
  { symbol: "TSLA", sec_type: "STK", market_value: 100, unrealized_pnl: 5, daily_pnl: 1, weight_pct: 0.1, display_name: "特斯拉公司" },
  { symbol: "TSLA", sec_type: "OPT", market_value: 20, unrealized_pnl: -2, daily_pnl: -0.5, weight_pct: 0.02, display_name: "特斯拉公司" },
]);
if (groups.length !== 1 || groups[0].market_value !== 120 || groups[0].daily_pnl !== 0.5) process.exit(10);
const mem = {};
global.localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
  setItem: function (k, v) { mem[k] = String(v); },
};
s.writeSort("positions", { key: "qty", dir: "asc", type: "num" });
s.writeSort("picks", { key: "symbol", dir: "desc", type: "text" });
if (s.readSort("positions").key !== "qty" || s.readSort("picks").key !== "symbol") process.exit(11);
if (s.sortStorageKey("positions") === s.sortStorageKey("picks")) process.exit(12);
"""
    proc = subprocess.run([node, "-e", script, str(SORT_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
