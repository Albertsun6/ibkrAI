"""#108 / #111：期权可读名称、每股均价、离到期天数，持仓页分段。

#118（峰哥 2026-10-05 12:29）：期权产品名改成 OCC 风格短写，不带中文：AAPL 10-16 182.5C。
跨年前面加两位年份：AAPL 27-1-15 180P。悬停仍看 IB 原始代码；正股不变。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ibkr_engine.web.pages.lists import (
    days_to_expiry,
    eastern_today,
    option_avg_parts,
    option_label,
    _dte_parts,
    _greek_parts,
)

LIST_JS = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "list-table.js"
ET = ZoneInfo("America/New_York")

CALL = {
    "symbol": "AAPL",
    "sec_type": "OPT",
    "expiry": "2026-10-16",
    "strike": 182.5,
    "right": "CALL",
    "local_symbol": "AAPL  261016C00182500",
    "multiplier": 100,
    "avg_cost": 250,
    "qty": 1,
    "market_price": 3.5,
    "market_value": 350,
    "cost_amount": 250,
    "unrealized_pnl": 100,
    "unrealized_pnl_pct": 0.4,
    "display_name": "苹果",
    "con_id": 99,
    "delta": 0.42,
}
PUT = {
    "symbol": "AAPL",
    "sec_type": "OPT",
    "expiry": "2027-01-15",
    "strike": 180,
    "right": "P",
    "local_symbol": "AAPL  270115P00180000",
    "multiplier": "100",
    "avg_cost": 1520.5,
    "qty": 1,
    "market_price": 15.2,
    "market_value": 1520,
    "cost_amount": 1520.5,
    "unrealized_pnl": -10,
    "unrealized_pnl_pct": -0.0066,
    "display_name": "苹果",
    "con_id": 100,
}
STOCK = {
    "symbol": "AAPL",
    "sec_type": "STK",
    "expiry": "",
    "strike": 0,
    "right": "",
    "avg_cost": 180.25,
    "qty": 10,
    "market_price": 190.2,
    "market_value": 1902,
    "cost_amount": 1802.5,
    "unrealized_pnl": 99.5,
    "unrealized_pnl_pct": 0.055,
    "display_name": "苹果",
    "con_id": 1,
    "delta": 1,
    "multiplier": 1,
}


def test_python_option_label_avg_and_dte_leave_stock_alone():
    today = date(2026, 10, 5)
    assert option_label(CALL, today) == "AAPL 10-16 182.5C"
    assert option_label({**CALL, "right": "C"}, today) == "AAPL 10-16 182.5C"
    assert option_label(PUT, today) == "AAPL 27-1-15 180P"
    assert option_label(PUT, date(2027, 1, 1)) == "AAPL 1-15 180P"
    assert option_label(STOCK, today) == ""
    assert option_label({**CALL, "expiry": "20261016"}, today) == "AAPL 10-16 182.5C"
    # 峰哥给的例子：月日不补 0，行权价去掉 .0
    nok = {"symbol": "NOK", "sec_type": "OPT", "expiry": "20261009", "strike": 11.0, "right": "CALL"}
    assert option_label(nok, today) == "NOK 10-9 11C"
    assert option_label({**nok, "symbol": "TSLA", "expiry": "2026-10-16", "strike": 400}, today) == "TSLA 10-16 400C"
    assert option_label({**nok, "symbol": "TSM", "strike": 490.0}, today) == "TSM 10-9 490C"
    assert option_label({**nok, "symbol": "SPCX", "strike": 155, "right": "PUT"}, today) == "SPCX 10-9 155P"
    assert option_label({**nok, "symbol": "TSLA", "expiry": "20270115", "strike": 400}, today) == "TSLA 27-1-15 400C"
    for sample in (CALL, PUT, nok):
        assert not any("\u4e00" <= ch <= "\u9fff" for ch in option_label(sample, today))

    shown, tip, raw = option_avg_parts(CALL)
    assert shown == "2.50"
    assert tip == "每张成本 250.00，乘数 100"
    assert raw == 2.5
    shown_put, tip_put, _ = option_avg_parts(PUT)
    assert shown_put == "15.21"
    assert "1,520.50" in tip_put
    stock_shown, _, stock_raw = option_avg_parts(STOCK)
    # 正股不走这条；调用方只对期权用。这里确认函数本身会除以乘数。
    assert stock_shown == "180.25" and stock_raw == 180.25

    assert days_to_expiry("2026-10-16", today) == 11
    assert days_to_expiry("2026-10-16", date(2026, 10, 16)) == 0
    assert days_to_expiry("2026-10-16", date(2026, 10, 17)) == -1
    assert days_to_expiry("20261016", today) == 11
    assert _dte_parts(STOCK, today)[0] == "—"
    assert _dte_parts(CALL, date(2026, 10, 16))[0].endswith(">0</span>")
    assert _greek_parts(STOCK, "delta") == ("—", "")
    assert _greek_parts(CALL, "delta")[0] == "0.42"
    # 美东还在前一天时，跨日界不要算成今天。
    assert eastern_today(datetime(2026, 10, 5, 3, 30, tzinfo=ZoneInfo("UTC"))) == date(2026, 10, 4)


def test_js_option_label_avg_dte_segment_and_stock_rows():
    node = shutil.which("node")
    assert node, "需要 node 来跑期权显示"
    script = r"""
const s = require(process.argv[1]);
const rows = JSON.parse(process.argv[2]);
const call = rows[0], put = rows[1], stock = rows[2];
function fail(m) { console.error(m); process.exit(1); }
const today = "2026-10-05";
if (s.optionLabel(call, today) !== "AAPL 10-16 182.5C") fail("call " + s.optionLabel(call, today));
if (s.optionLabel(Object.assign({}, call, { right: "C" }), today) !== "AAPL 10-16 182.5C") fail("C");
if (s.optionLabel(put, today) !== "AAPL 27-1-15 180P") fail("put " + s.optionLabel(put, today));
if (s.optionLabel(put, "2027-01-01") !== "AAPL 1-15 180P") fail("same year");
const nok = { symbol: "NOK", sec_type: "OPT", expiry: "20261009", strike: 11.0, right: "CALL" };
if (s.optionLabel(nok, today) !== "NOK 10-9 11C") fail("nok " + s.optionLabel(nok, today));
if (s.optionLabel(Object.assign({}, nok, { symbol: "TSLA", expiry: "2026-10-16", strike: 400 }), today) !== "TSLA 10-16 400C") fail("tsla");
if (s.optionLabel(Object.assign({}, nok, { symbol: "TSM", strike: 490.0 }), today) !== "TSM 10-9 490C") fail("tsm");
if (s.optionLabel(Object.assign({}, nok, { symbol: "SPCX", strike: 155, right: "PUT" }), today) !== "SPCX 10-9 155P") fail("spcx");
if (s.optionLabel(Object.assign({}, nok, { symbol: "TSLA", expiry: "20270115", strike: 400 }), today) !== "TSLA 27-1-15 400C") fail("cross year");
if (/[\u4e00-\u9fff]/.test(s.optionLabel(call, today) + s.optionLabel(put, today) + s.optionLabel(nok, today))) fail("chinese in label");
if (s.optionLabel(stock, today) !== "") fail("stock label");
if (s.daysToExpiry("2026-10-16", today) !== 11) fail("dte 11");
if (s.daysToExpiry("20261016", today) !== 11) fail("compact");
if (s.daysToExpiry("2026-10-16", "2026-10-16") !== 0) fail("today");
if (s.daysToExpiry("2026-10-16", "2026-10-17") !== -1) fail("past");
if (s.perShareAvg(call) !== 2.5) fail("avg " + s.perShareAvg(call));
if (Math.abs(s.perShareAvg(put) - 15.205) > 1e-9) fail("put avg");
if (s.perShareAvg(stock) !== null) fail("stock avg should stay out of the helper");
if (s.easternDateString(new Date("2026-10-05T03:30:00Z")) !== "2026-10-04") fail("et prev");
if (s.easternDateString(new Date("2026-10-05T04:30:00Z")) !== "2026-10-05") fail("et same");
if (s.rowsForSegment(rows, "all").length !== 3) fail("all");
if (s.rowsForSegment(rows, "stock").length !== 1 || s.rowsForSegment(rows, "stock")[0].sec_type !== "STK") fail("stock seg");
if (s.rowsForSegment(rows, "option").length !== 2) fail("opt seg");

const spec = {
  positions: {
    totals: true,
    columns: [
      { key: "product", type: "product", sort_type: "text", sort_key: "symbol", label: "产品" },
      { key: "days_to_expiry", type: "dte", sort_type: "num", sort_key: "days_to_expiry", align: "num", label: "离到期天数" },
      { key: "delta", type: "greek", sort_type: "num", sort_key: "delta", align: "num", label: "Delta" },
      { key: "avg_cost", type: "money", sort_type: "num", sort_key: "avg_cost", align: "num", label: "均价" },
      { key: "cost_amount", type: "money", sort_type: "num", sort_key: "cost_amount", align: "num", label: "总成本" },
      { key: "unrealized_pnl_pct", type: "pct1", sort_type: "num", sort_key: "unrealized_pnl_pct", align: "num", label: "盈亏%" },
      { key: "market_price", type: "price", sort_type: "num", sort_key: "market_price", align: "num", label: "现价" },
    ],
  },
  options: { totals: true, columns: [{ key: "product", type: "product_opt", sort_type: "text", sort_key: "symbol", label: "产品" }] },
};
const els = {};
function box(id) {
  els[id] = { id: id, textContent: "", innerHTML: "", value: "", hidden: false, classList: { add() {}, remove() {}, contains() { return false; } }, setAttribute() {}, getAttribute() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; } };
  return els[id];
}
box("list-columns").textContent = JSON.stringify(spec);
box("positions-body");
box("options-body");
box("list-rows-positions");
box("positions-greeks");
global.document = {
  hidden: true,
  readyState: "complete",
  getElementById(id) { return els[id] || null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
const mem = {};
global.localStorage = { getItem(k) { return mem[k] == null ? null : mem[k]; }, setItem(k, v) { mem[k] = String(v); } };
s.writeSegment("all");
s.writeView("positions", "flat");
s.applyPositions({ positions: rows, status: { connected: true } });
let html = els["positions-body"].innerHTML;
// 测试机的美东今天不一定是 2026，跨年与否跟今天走；固定标签用 optionLabel 已经验过。这里只认结尾的 C / P。
if (!/182\.5C</.test(html)) fail("flat missing call " + html);
if (!/180P</.test(html)) fail("flat missing put");
if (html.indexOf("看涨") >= 0 || html.indexOf("看跌") >= 0) fail("chinese right left in names");
if (html.indexOf("苹果") < 0) fail("company name after symbol must stay");
if (html.indexOf("AAPL  261016C00182500") < 0) fail("hover raw");
if (html.indexOf(">2.50<") < 0) fail("per share");
if (html.indexOf("每张成本 250.00，乘数 100") < 0) fail("hover cost");
if (html.indexOf(">250.00<") < 0 && html.indexOf(">250<") < 0) fail("cost amount changed");
if (html.indexOf("40.0%") < 0) fail("pct " + html);
if (html.indexOf(">180.25<") < 0) fail("stock avg");
if (html.indexOf('data-key="c:1"') < 0 || html.indexOf('data-key="c:99"') < 0) fail("flash key");
const stockAt = html.indexOf('data-key="c:1"');
const stockTr = html.slice(html.lastIndexOf("<tr", stockAt), html.indexOf("</tr>", stockAt));
if (stockTr.indexOf("opt-mark") >= 0) fail("stock mark");
if (stockTr.indexOf(">180.25<") < 0) fail("stock avg cell");
if ((stockTr.match(/>—</g) || []).length < 2) fail("stock dashes " + stockTr);
if (html.indexOf("list-child-opt") >= 0) fail("flat indent");

s.writeView("positions", "underlying");
s.applyPositions({ positions: rows, status: { connected: true } });
html = els["positions-body"].innerHTML;
if (html.indexOf("list-child-opt") < 0 || html.indexOf("opt-mark") < 0) fail("child " + html);
if (html.indexOf("list-child-opt") > 0) {
  const optAt = html.indexOf("list-child-opt");
  const optTr = html.slice(html.lastIndexOf("<tr", optAt), html.indexOf("</tr>", optAt));
  if (optTr.indexOf("opt-mark") < 0) fail("mark missing");
}

s.writeSegment("stock");
s.writeView("positions", "flat");
s.applyPositions({ positions: rows, status: { connected: true } });
html = els["positions-body"].innerHTML;
if (/182\.5C<|180P</.test(html)) fail("stock segment leaked options");
if (html.indexOf(">180.25<") < 0) fail("stock segment avg");

s.writeSegment("option");
s.applyPositions({ positions: rows, status: { connected: true } });
html = els["positions-body"].innerHTML;
if (html.indexOf(">180.25<") >= 0) fail("option segment has stock avg");
if (!/182\.5C</.test(html) || !/180P</.test(html)) fail("option segment");
if (html.indexOf('data-key="c:99"') < 0) fail("option flash key");
"""
    proc = subprocess.run(
        [node, "-e", script, str(LIST_JS), json.dumps([CALL, PUT, STOCK], ensure_ascii=False)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
