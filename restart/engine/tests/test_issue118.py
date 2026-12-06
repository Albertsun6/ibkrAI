"""#118（峰哥 2026-10-05 12:28–12:31 HKT）持仓页五处改动：

1. Greeks 汇总挪进工具栏：分段和筛选按钮后、「配置列」前；去掉表格上方的独立卡片。
2. 名字改成「Greeks 汇总」；无数据显示「Greeks 汇总 无数据」。正股分段不显示。
3. 期权产品名改 OCC 短写（NOK 10-9 11C；跨年 TSLA 27-1-15 400C），见 test_option_display.py。
4. 空头总成本记负数：每行和合计都满足 市值 − 总成本 = 未实现盈亏；盈亏% 分母仍是 |成本|。
5. 合计行的未实现盈亏写「未实现盈亏」并放大加粗，涨绿跌红。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.listfmt import cost_amount
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import (
    _positions_table,
    group_by_underlying,
    greek_total_text,
    greeks_toolbar_inner,
    list_toolbar,
    prepare_position_rows,
    totals_row,
)

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
LIST_JS = WEB / "static" / "list-table.js"
RENDER_JS = WEB / "static" / "panel-render.js"

# 峰哥给的例子：NOK 10-9 11C 空 10 张，成本 133（快照里是正数），市值 -157，盈亏 -24。
NOK_SHORT = {
    "symbol": "NOK", "sec_type": "OPT", "qty": -10, "avg_cost": 13.3, "cost_amount": 133.0,
    "market_value": -157.0, "unrealized_pnl": -24.0, "unrealized_pnl_pct": -24.0 / 133.0,
    "expiry": "20261009", "strike": 11.0, "right": "CALL", "multiplier": 100,
    "local_symbol": "NOK   261009C00011000", "display_name": "诺基亚", "con_id": 7, "weight_pct": -0.001,
}
NOK_STOCK = {
    "symbol": "NOK", "sec_type": "STK", "qty": 1000, "avg_cost": 10.0, "cost_amount": 10000.0,
    "market_value": 10500.0, "unrealized_pnl": 500.0, "unrealized_pnl_pct": 0.05,
    "display_name": "诺基亚", "con_id": 8, "weight_pct": 0.08, "multiplier": 1,
}
SHORT_STOCK = {
    "symbol": "XYZ", "sec_type": "STK", "qty": -50, "avg_cost": 20.0, "cost_amount": 1000.0,
    "market_value": -1100.0, "unrealized_pnl": -100.0, "unrealized_pnl_pct": -0.1,
    "display_name": "", "con_id": 9, "weight_pct": -0.01, "multiplier": 1,
}
ROWS = [NOK_STOCK, NOK_SHORT, SHORT_STOCK]


# ---- 1 / 2 Greeks 汇总在工具栏 ----

def test_toolbar_order_greeks_after_filters_before_column_config():
    bar = list_toolbar("positions", {"ok": True, "delta": 123.456789, "gamma": 0.0123456, "theta": -45.6, "vega": 78.9})
    order = [
        bar.index('id="list-search-positions"'),
        bar.index('id="positions-segment-toggle"'),
        bar.index('id="positions-view-toggle"'),
        bar.index('class="pnl-switch"'),
        bar.index('id="positions-greeks"'),
        bar.index("配置列"),
        bar.index("导出 CSV"),
    ]
    assert order == sorted(order)
    assert '<span class="toolbar-greeks-label">Greeks 汇总</span>' in bar
    assert "期权 Greeks 汇总</span>" not in bar
    assert 'data-greek="delta"' in bar and ">123.46<" in bar and 'title="Delta 合计 123.456789"' in bar
    assert ">0.0123<" in bar and ">-45.6<" in bar and ">78.9<" in bar
    # 其他页的工具栏不带 Greeks
    assert "positions-greeks" not in list_toolbar("orders")


def test_greeks_no_data_text():
    inner = greeks_toolbar_inner({"ok": False, "label": "无数据"})
    text = re.sub(r"<[^>]+>", "", inner)
    assert text == "Greeks 汇总无数据" or text == "Greeks 汇总 无数据"
    assert greeks_toolbar_inner(None).count("无数据") == 1
    assert greek_total_text(None) == "—" and greek_total_text(-0.00001) == "0" and greek_total_text(2.0) == "2"


def test_dashboard_has_no_standalone_greeks_card(engine, fake):
    fake.set_positions(
        [Position("AAPL", 2, qty=2, sec_type="OPT", multiplier=100, delta=0.5, gamma=0.01, theta=-0.1, vega=0.2,
                  expiry="20261016", strike=180, right="C", market_price=3, market_value=600, avg_cost=250)]
    )
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    assert "greeks-panel" not in html and "positions-greeks-toggle" not in html and 'id="greeks-block"' not in html
    assert html.count('id="positions-greeks"') == 1
    toolbar = html.split('data-list-toolbar="positions"', 1)[1].split("</div>\n", 1)[0]
    assert 'id="positions-greeks"' in toolbar
    assert "Greeks 汇总" in toolbar and ">100<" in toolbar  # 0.5 × 2 × 100
    assert toolbar.index('id="positions-greeks"') < toolbar.index("配置列")


def _node() -> str:
    node = shutil.which("node")
    assert node, "需要 node"
    return node


def test_js_greeks_refresh_and_stock_segment_hides_it():
    script = r"""
const R = require(process.argv[1]).PanelRender || globalThis.PanelRender;
function fail(m) { console.error(m); process.exit(1); }
const ok = R.greeksToolbarInner({ ok: true, delta: 123.456789, gamma: 0.0123456, theta: -45.6, vega: 78.9 });
if (ok.indexOf('<span class="toolbar-greeks-label">Greeks 汇总</span>') < 0) fail("label " + ok);
if (ok.indexOf(">123.46<") < 0 || ok.indexOf(">0.0123<") < 0 || ok.indexOf(">-45.6<") < 0) fail("values " + ok);
const none = R.greeksToolbarInner({ ok: false, label: "无数据" }).replace(/<[^>]+>/g, "");
if (none !== "Greeks 汇总无数据") fail("none " + none);
"""
    proc = subprocess.run([_node(), "-e", script, str(RENDER_JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout

    script2 = r"""
const s = require(process.argv[1]);
function fail(m) { console.error(m); process.exit(1); }
const els = {};
function box(id) {
  els[id] = { id: id, textContent: "", innerHTML: "", hidden: false, classList: { add() {}, remove() {}, contains() { return false; } }, setAttribute() {}, getAttribute() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; } };
  return els[id];
}
box("list-columns").textContent = JSON.stringify({ positions: { totals: true, columns: [{ key: "product", type: "product", sort_type: "text", sort_key: "symbol", label: "产品" }] } });
box("positions-body");
box("positions-greeks");
global.document = { hidden: true, readyState: "complete", getElementById(id) { return els[id] || null; }, querySelector() { return null; }, querySelectorAll() { return []; }, addEventListener() {} };
const mem = {};
global.localStorage = { getItem(k) { return mem[k] == null ? null : mem[k]; }, setItem(k, v) { mem[k] = String(v); } };
const rows = JSON.parse(process.argv[2]);
for (const [seg, hidden] of [["all", false], ["stock", true], ["option", false]]) {
  s.writeSegment(seg);
  s.applyPositions({ positions: rows, status: { connected: true } });
  if (els["positions-greeks"].hidden !== hidden) fail(seg + " hidden=" + els["positions-greeks"].hidden);
}
"""
    proc = subprocess.run([_node(), "-e", script2, str(LIST_JS), json.dumps(ROWS, ensure_ascii=False)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


# ---- 4 空头总成本为负 ----

def test_cost_amount_is_signed_for_shorts():
    assert cost_amount(13.3, -10) == pytest.approx(-133.0)
    assert cost_amount(13.3, 10) == pytest.approx(133.0)


def test_server_rows_and_total_mv_minus_cost_equals_pnl():
    prepared = prepare_position_rows([dict(r) for r in ROWS])
    by_id = {r["con_id"]: r for r in prepared}
    assert by_id[7]["cost_amount"] == pytest.approx(-133.0)
    assert by_id[9]["cost_amount"] == pytest.approx(-1000.0)
    assert by_id[8]["cost_amount"] == pytest.approx(10000.0)
    for row in prepared:
        assert row["market_value"] - row["cost_amount"] == pytest.approx(row["unrealized_pnl"])
        assert row["avg_cost"] > 0  # 均价保持正数
    total = totals_row(prepared)
    assert total["cost_amount"] == pytest.approx(10000.0 - 133.0 - 1000.0)
    assert total["market_value"] - total["cost_amount"] == pytest.approx(total["unrealized_pnl"])
    # 合计盈亏% 分母 = 各行 |成本| 之和（和以前一样）
    assert total["unrealized_pnl_pct"] == pytest.approx((500 - 24 - 100) / (10000 + 133 + 1000))
    for group in group_by_underlying(prepared):
        assert group["market_value"] - group["cost_amount"] == pytest.approx(group["unrealized_pnl"])
    nok = next(g for g in group_by_underlying(prepared) if g["symbol"] == "NOK")
    assert nok["unrealized_pnl_pct"] == pytest.approx(476 / 10133)

    html = _positions_table(prepared)
    short_tr = html.split('<tr class="list-row is-option" data-symbol="NOK">', 1)[1].split("</tr>", 1)[0]
    cost_td = re.search(r'<td[^>]*data-k="cost_amount"[^>]*>.*?</td>', short_tr).group(0)
    assert 'data-v="-133' in cost_td and "-133" in cost_td  # CSV 取 data-v，也是负数
    total_tr = html.split('class="list-total"', 1)[1]
    total_cost = re.search(r'<td[^>]*data-k="cost_amount"[^>]*>', total_tr).group(0)
    assert 'data-v="8867' in total_cost


def test_js_rows_total_groups_and_csv_sign():
    script = r"""
const s = require(process.argv[1]);
const rows = JSON.parse(process.argv[2]);
function fail(m) { console.error(m); process.exit(1); }
function near(a, b) { return Math.abs(a - b) < 1e-6; }
const t = s.totalsOf(rows);
if (!near(t.cost_amount, 10000 - 133 - 1000)) fail("total cost " + t.cost_amount);
if (!near(t.market_value - t.cost_amount, t.unrealized_pnl)) fail("total mv-cost");
if (!near(t.unrealized_pnl_pct, 376 / 11133)) fail("total pct " + t.unrealized_pnl_pct);
rows.forEach(function (r) {
  if (!near(r.market_value - s.rowCost(r), r.unrealized_pnl)) fail("row " + r.con_id);
});
s.groupByUnderlying(rows).forEach(function (g) {
  if (!near(g.market_value - g.cost_amount, g.unrealized_pnl)) fail("group " + g.symbol);
});
// 表格里空头那一行：成本格 data-v（CSV 导出取它）是负数
const els = {};
function box(id) {
  els[id] = { id: id, textContent: "", innerHTML: "", hidden: false, classList: { add() {}, remove() {}, contains() { return false; } }, setAttribute() {}, getAttribute() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; } };
  return els[id];
}
box("list-columns").textContent = JSON.stringify({ positions: { totals: true, columns: [
  { key: "product", type: "product", sort_type: "text", sort_key: "symbol", label: "产品" },
  { key: "cost_amount", type: "money", sort_type: "num", sort_key: "cost_amount", align: "num", label: "总成本", trunc: "1" },
  { key: "market_value", type: "money", sort_type: "num", sort_key: "market_value", align: "num", label: "市值", trunc: "1" },
  { key: "unrealized_pnl", type: "pnl", sort_type: "num", sort_key: "unrealized_pnl", align: "num", label: "盈亏", trunc: "1" },
] } });
box("positions-body");
global.document = { hidden: true, readyState: "complete", getElementById(id) { return els[id] || null; }, querySelector() { return null; }, querySelectorAll() { return []; }, addEventListener() {} };
const mem = {};
global.localStorage = { getItem(k) { return mem[k] == null ? null : mem[k]; }, setItem(k, v) { mem[k] = String(v); } };
s.writeSegment("all");
s.writeView("positions", "flat");
s.applyPositions({ positions: rows, status: { connected: true } });
const html = els["positions-body"].innerHTML;
const at = html.indexOf('data-key="c:7"');
const tr = html.slice(at, html.indexOf("</tr>", at));
if (!/data-k="cost_amount"[^>]*data-v="-133"/.test(tr)) fail("short cost cell " + tr);
const total = html.slice(html.indexOf('class="list-total"'));
if (!/data-k="cost_amount"[^>]*data-v="8867"/.test(total)) fail("total cost cell " + total);
// 5：合计行的未实现盈亏
if (total.indexOf('<span class="total-pnl-label">未实现盈亏</span>') < 0) fail("label");
if (!/class="num mono pnl-amt total-pnl pnl-up"/.test(total)) fail("tone " + total);
if (total.indexOf('<span class="total-pnl-num">') < 0) fail("num span");
// 按标的：组行成本也带符号
s.writeView("positions", "underlying");
s.applyPositions({ positions: rows, status: { connected: true } });
const grouped = els["positions-body"].innerHTML;
if (grouped.indexOf('data-v="8867"') < 0) fail("underlying total");
if (grouped.indexOf('data-v="9867"') < 0) fail("NOK group cost " + grouped);
"""
    proc = subprocess.run([_node(), "-e", script, str(LIST_JS), json.dumps(ROWS, ensure_ascii=False)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


# ---- 5 合计行的未实现盈亏放大 ----

def test_server_total_unrealized_pnl_prominent_and_colored():
    prepared = prepare_position_rows([dict(NOK_SHORT), dict(SHORT_STOCK)])
    html = _positions_table(prepared)
    total_tr = html.split('class="list-total"', 1)[1]
    cell = re.search(r'<td[^>]*data-k="unrealized_pnl"[^>]*>.*?</td>', total_tr, re.S).group(0)
    assert "pnl-down" in cell and "total-pnl" in cell
    assert '<span class="total-pnl-label">未实现盈亏</span>' in cell
    assert '<span class="total-pnl-num">' in cell and "-124" in cell
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".list-total .total-pnl-num { font-size: 15px; font-weight: 750; line-height: 1; }" in css
    assert ".pnl-up { color: var(--green); }" in css and ".pnl-down { color: var(--red); }" in css
