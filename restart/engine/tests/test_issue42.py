"""issue 42：绝对值排序、筛选、合计重算、导出 CSV。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import LIST_COLUMNS, sort_rows

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"
LIST_JS = STATIC / "list-table.js"


def _button(html: str, sort_key: str) -> str:
    match = re.search(rf'<button[^>]*data-sort="{sort_key}"[^>]*>', html)
    assert match, sort_key
    return match.group(0)


def test_abs_sort_keeps_empty_last_and_total_at_bottom():
    rows = [
        {"symbol": "A", "unrealized_pnl": 10},
        {"symbol": "B", "unrealized_pnl": -50},
        {"symbol": "C", "unrealized_pnl": -3},
        {"symbol": "D", "unrealized_pnl": None},
        {"symbol": "E", "unrealized_pnl": "—"},
        {"symbol": "F", "unrealized_pnl": ""},
        {"symbol": "合计", "is_total": True, "unrealized_pnl": -999},
    ]
    ordered = sort_rows(rows, "unrealized_pnl", "abs", "num")
    assert [row["symbol"] for row in ordered] == ["B", "A", "C", "D", "E", "F", "合计"]
    assert ordered[-1]["is_total"] is True
    # 普通升降序还在，空值仍然垫底。
    asc = sort_rows(rows, "unrealized_pnl", "asc", "num")
    assert [row["symbol"] for row in asc[:3]] == ["B", "C", "A"]
    assert asc[-1]["is_total"] is True
    assert {row["symbol"] for row in asc[3:-1]} == {"D", "E", "F"}


def test_abs_sort_is_column_config_not_every_number():
    positions = {col["key"]: col for col in LIST_COLUMNS["positions"]}
    options = {col["key"]: col for col in LIST_COLUMNS["options"]}
    for key in ("unrealized_pnl", "unrealized_pnl_pct", "daily_pnl", "daily_pnl_pct"):
        assert positions[key]["abs_sort"] == "1"
    for key in ("unrealized_pnl", "unrealized_pnl_pct", "daily_pnl"):
        assert options[key]["abs_sort"] == "1"
    for key in ("qty", "market_value", "avg_cost", "cost_amount", "market_price", "weight_pct"):
        assert "abs_sort" not in positions[key]
    for col in LIST_COLUMNS["picks"] + LIST_COLUMNS["names"] + LIST_COLUMNS["orders"]:
        assert "abs_sort" not in col


def test_toolbars_abs_headers_and_sort_button_css(engine):
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    pos = html[html.index('id="page-positions"') : html.index('id="page-orders"')]
    orders = html[html.index('id="page-orders"') : html.index('id="page-fills"')]
    fills = html[html.index('id="page-fills"') : html.index('id="page-drafts"')]
    drafts = html[html.index('id="page-drafts"') : html.index('id="page-risk"')]
    picks = html[html.index('id="page-picks"') : html.index('id="page-watch"')]
    names = html[html.index('id="help-names"') : html.index('id="stream-status"')]

    assert pos.index('data-list-toolbar="positions"') < pos.index('id="positions-scroll"')
    assert orders.index('data-list-toolbar="orders"') < orders.index('id="orders-scroll"')
    assert fills.index('data-list-toolbar="executions"') < fills.index('id="executions-scroll"')
    assert drafts.index('data-list-toolbar="drafts_done"') < drafts.index('id="drafts-done-scroll"')
    assert picks.index('data-list-toolbar="picks"') < picks.index('id="picks-table-scroll"')
    assert names.index('data-list-toolbar="names"') < names.index('id="names-scroll"')

    for chunk, page_id, title in (
        (pos, "positions", "持仓"),
        (orders, "orders", "挂单"),
        (fills, "executions", "成交"),
        (drafts, "drafts_done", "已处理草稿"),
        (picks, "picks", "选股"),
        (names, "names", "名称对照"),
    ):
        assert f'data-title="{title}"' in chunk
        assert f'data-export="{page_id}"' in chunk
        assert "导出 CSV" in chunk
        assert f'data-list-search="{page_id}"' in chunk

    assert 'id="names-search"' in names
    assert "搜索代码、中文名或英文全名" in names
    assert "<form" not in names.lower()
    for chunk in (pos,):
        assert 'data-pnl="all"' in chunk
        assert 'data-pnl="profit"' in chunk
        assert 'data-pnl="loss"' in chunk
        assert ">全部</button>" in chunk
        assert ">盈利</button>" in chunk
        assert ">亏损</button>" in chunk
    for chunk in (orders, fills, drafts, picks, names):
        assert "data-pnl" not in chunk

    unreal = _button(pos, "unrealized_pnl")
    assert 'data-abs="1"' in unreal
    assert 'data-abs="1"' in _button(pos, "unrealized_pnl_pct")
    assert 'data-abs="1"' in _button(pos, "daily_pnl")
    assert 'data-abs="1"' in _button(pos, "daily_pnl_pct")
    assert "data-abs" not in _button(pos, "qty")
    assert "data-abs" not in _button(pos, "market_value")
    assert 'data-abs="1"' in _button(pos, "unrealized_pnl")

    columns = json.loads(html.split('id="list-columns">', 1)[1].split("</script>", 1)[0])
    flags = {col["key"]: col.get("abs_sort") for col in columns["positions"]["columns"]}
    assert flags["unrealized_pnl"] == "1"
    assert flags["daily_pnl_pct"] == "1"
    assert flags.get("qty") in {None, ""}
    assert flags.get("market_value") in {None, ""}

    css = (STATIC / "app.css").read_text(encoding="utf-8")
    rule = css.split(".list-table .sort-btn", 1)[1].split("}", 1)[0]
    assert "appearance: none" in rule
    assert "border: 0" in rule
    assert "color: inherit" in rule
    assert "background: transparent" in rule
    bar = css.split(".list-toolbar input[type=\"search\"]", 1)[1].split("}", 1)[0]
    assert "height: 24px" in bar

    js = LIST_JS.read_text(encoding="utf-8")
    apply_spec = js.split("function applySpec", 1)[1].split("function renderPositionsBody", 1)[0]
    assert "viewRows" in apply_spec
    positions_body = js.split("function renderPositionsBody", 1)[1].split("function markHeaders", 1)[0]
    assert "filterRows" in positions_body
    assert "totalsOf" in positions_body


def test_js_abs_sort_filter_totals_and_csv():
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node 来跑列表排序、筛选和 CSV")
    script = r"""
const s = require(process.argv[1]);
function fail(msg) { console.error(msg); process.exit(1); }

const rows = [
  { symbol: "A", unrealized_pnl: 10 },
  { symbol: "B", unrealized_pnl: -50 },
  { symbol: "C", unrealized_pnl: -3 },
  { symbol: "D", unrealized_pnl: "—" },
  { symbol: "E", unrealized_pnl: "" },
  { symbol: "合计", is_total: true, unrealized_pnl: 1 },
];
const abs = s.sortRows(rows, "unrealized_pnl", "abs", "num").map((r) => r.symbol);
if (abs.join(",") !== "B,A,C,D,E,合计") fail("abs " + abs.join(","));

if (s.nextSortDir(null, "unrealized_pnl", true) !== "asc") fail("cycle1");
if (s.nextSortDir({ key: "unrealized_pnl", dir: "asc" }, "unrealized_pnl", true) !== "desc") fail("cycle2");
if (s.nextSortDir({ key: "unrealized_pnl", dir: "desc" }, "unrealized_pnl", true) !== "abs") fail("cycle3");
if (s.nextSortDir({ key: "unrealized_pnl", dir: "abs" }, "unrealized_pnl", true) !== "asc") fail("cycle4");
if (s.nextSortDir({ key: "qty", dir: "desc" }, "qty", false) !== "asc") fail("cycle-plain");
if (s.nextSortDir(null, "qty") !== "asc") fail("cycle-old");
if (s.nextSortDir({ key: "qty", dir: "asc" }, "qty") !== "desc") fail("cycle-old2");
if (s.sortSuffix("abs") !== " ▼|x|") fail("suffix");

const mem = {};
global.localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null; },
  setItem: function (k, v) { mem[k] = String(v); },
};
s.writeSort("positions", { key: "unrealized_pnl", dir: "abs", type: "num" });
s.writeSort("options", { key: "symbol", dir: "asc", type: "text" });
if (s.readSort("positions").dir !== "abs") fail("store");
if (s.readSort("options").dir !== "asc") fail("store-other");
if (s.sortStorageKey("positions") === s.sortStorageKey("options")) fail("store-key");
s.writePnl("positions", "loss");
s.writePnl("options", "profit");
if (s.readPnl("positions") !== "loss" || s.readPnl("options") !== "profit") fail("pnl-store");
if (s.pnlStorageKey("positions") === s.pnlStorageKey("options")) fail("pnl-key");

const book = [
  { symbol: "TSLA", display_name: "特斯拉公司", name_zh: "特斯拉公司", name_en: "Tesla Inc.", unrealized_pnl: 5, market_value: 100, daily_pnl: 1, weight_pct: 0.1 },
  { symbol: "NOK", display_name: "诺基亚", name_zh: "诺基亚", name_en: "Nokia Oyj", unrealized_pnl: -8, market_value: 40, daily_pnl: null, weight_pct: 0.04 },
  { symbol: "IBM", display_name: "国际商业机器", name_en: "IBM", unrealized_pnl: 0, market_value: 10, daily_pnl: 0, weight_pct: 0.01 },
  { symbol: "VOID", display_name: "空", unrealized_pnl: null, market_value: 1 },
];
const bySymbol = s.viewRows(book, { symbol: "TSLA", pnl: "all", q: "" }, null);
if (bySymbol.rows.length !== 1 || bySymbol.rows[0].symbol !== "TSLA") fail("symbol-filter");
if (bySymbol.total.market_value !== 100) fail("total-mv " + bySymbol.total.market_value);
if (bySymbol.total.unrealized_pnl !== 5) fail("total-pnl " + bySymbol.total.unrealized_pnl);
if (bySymbol.total.weight_pct !== 0.1) fail("total-weight");
const all = s.viewRows(book, { pnl: "all", q: "" }, null);
if (all.total.market_value !== 151) fail("unfiltered-total " + all.total.market_value);

const profit = s.filterRows(book, { q: "", pnl: "profit" }).map((r) => r.symbol);
if (profit.join(",") !== "TSLA") fail("profit " + profit.join(","));
const loss = s.filterRows(book, { q: "", pnl: "loss" }).map((r) => r.symbol);
if (loss.join(",") !== "NOK") fail("loss " + loss.join(","));
const zh = s.filterRows(book, { q: "诺基", pnl: "all" }).map((r) => r.symbol);
if (zh.join(",") !== "NOK") fail("zh");
const en = s.filterRows(book, { q: "tesla", pnl: "all" }).map((r) => r.symbol);
if (en.join(",") !== "TSLA") fail("en");
const both = s.filterRows(book, { q: "nokia", pnl: "profit" });
if (both.length !== 0) fail("and");
const sortedLoss = s.viewRows(book, { pnl: "loss", q: "" }, { key: "market_value", dir: "asc", type: "num" });
if (sortedLoss.rows.map((r) => r.symbol).join(",") !== "NOK") fail("sort-after-filter");
if (sortedLoss.total.unrealized_pnl !== -8) fail("loss-total");

if (s.plainNumber("1,234.50") !== "1234.5") fail("plain " + s.plainNumber("1,234.50"));
if (s.plainNumber(-12500.5) !== "-12500.5") fail("plain-neg");
if (s.plainNumber("—") !== "") fail("plain-empty");
const csv = s.buildCsv({
  title: "期权",
  headers: ["产品", "未实现盈亏", "备注"],
  rows: [
    ["TSLA 特斯拉公司", -12500.5, "A, B"],
    ["合计", -12500.5, ""],
  ],
  numeric: [false, true, false],
  now: new Date("2026-10-04T11:40:00Z"),
});
if (csv.filename !== "期权_2026-10-04_194000_HKT.csv") fail("filename " + csv.filename);
if (csv.text.charCodeAt(0) !== 0xfeff) fail("bom");
const body = csv.text.slice(1);
if (!body.startsWith("产品,未实现盈亏,备注\r\n")) fail("header " + JSON.stringify(body.slice(0, 40)));
if (body.indexOf("-12500.5") < 0) fail("raw");
if (body.indexOf("1,250") >= 0 || body.indexOf("-12,500") >= 0) fail("comma");
if (body.indexOf('"A, B"') < 0) fail("quote " + body);
if (body.indexOf("特斯拉公司") < 0) fail("zh-body");
"""
    proc = subprocess.run([node, "-e", script, str(LIST_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_csv_blocks_formula_injection_but_keeps_negative_numbers():
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node 来跑 CSV 公式注入检查")
    script = r"""
const s = require(process.argv[1]);
function fail(msg) { console.error(msg); process.exit(1); }
const csv = s.buildCsv({
  title: "持仓",
  headers: ["产品", "未实现盈亏", "备注"],
  rows: [
    ["=HYPERLINK(\"http://x\")", -12.5, "+1"],
    ["-cmd", "-3,000.25", "@SUM(A1)"],
    ["\tTAB", "=1+1", "正常"],
  ],
  numeric: [false, true, false],
  now: new Date("2026-10-04T11:40:00Z"),
});
const lines = csv.text.slice(1).split("\r\n");
if (lines[1] !== '"\'=HYPERLINK(""http://x"")",-12.5,\'+1') fail("row1 " + lines[1]);
if (lines[2] !== "'-cmd,-3000.25,'@SUM(A1)") fail("row2 " + lines[2]);
if (lines[3] !== "'\tTAB,'=1+1,正常") fail("row3 " + JSON.stringify(lines[3]));
if (s.csvSafeText("-5") !== "'-5") fail("text-neg");
if (s.csvSafeText("TSLA") !== "TSLA") fail("plain");
"""
    proc = subprocess.run([node, "-e", script, str(LIST_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_csv_download_does_not_revoke_url_synchronously():
    js = LIST_JS.read_text(encoding="utf-8")
    body = js.split("function downloadCsv", 1)[1].split("function refreshPage", 1)[0]
    assert "setTimeout" in body
    # 下载本身不发请求。列配置的保存才用 fetch，而且只打本机 /api/list-columns/。
    assert "fetch(" not in body and "XMLHttpRequest" not in body and "sendBeacon" not in body
    assert js.count("fetch(") == 1 and "/api/list-columns/" in js

