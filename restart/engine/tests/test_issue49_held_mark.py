"""#49：选股、峰哥关注、名称对照里，已持仓的整行用很浅的绿底。

峰哥 2026-10-04 20:48 HKT：正股、期权或两者都一样，不打绿点、竖条或「期」标记。
字色、字号、行高不动。代码格悬停是「正股 N 股」「期权 N 张」（建议，待峰哥定）。
持仓、期权、挂单页不加这层底色。今日范围格子保持原来的琥珀/蓝/红。
"""

from __future__ import annotations

from dataclasses import replace

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from helpers import REAL_PICKS
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import _holdings, _watch_table, held_lines, holding_book

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
LIST_JS = WEB / "static" / "list-table.js"
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")

ROWS = [
    {"symbol": "aapl", "sec_type": "STK", "qty": 100},
    {"symbol": "AAPL", "sec_type": "STK", "qty": 20},
    {"symbol": "AAPL", "sec_type": "OPT", "qty": 3},
    {"symbol": "NOK", "sec_type": "OPT", "qty": 2},
    {"symbol": "MSFT", "sec_type": "STK", "qty": 0},
    {"symbol": "brk b", "sec_type": "STK", "qty": -4},
    {"symbol": "ZZ", "sec_type": "STK", "qty": 1},
    {"symbol": "ZZ", "sec_type": "STK", "qty": -1},
    {"symbol": "<bad>", "sec_type": "STK", "qty": 5},
]


def _watch_picks() -> dict:
    return {
        "ok": True,
        "watchlist": [
            {
                "symbol": "NOK",
                "display_name": "诺基亚",
                "score_text": "6",
                "in_main_list": "未入选",
                "watch_note": "关注",
            }
        ],
    }


def test_holding_book_sums_shares_and_option_contracts():
    book = holding_book(ROWS)
    assert book["AAPL"]["shares"] == 120
    assert book["AAPL"]["contracts"] == 3
    assert held_lines(book["AAPL"]) == ["正股 120 股", "期权 3 张"]
    assert held_lines(book["NOK"]) == ["期权 2 张"]
    assert held_lines(book["BRK.B"]) == ["正股 -4 股"]
    assert held_lines(book["ZZ"]) == ["正股 0 股"]
    assert "MSFT" not in book
    assert held_lines(None) == []
    # 三种情况都只是「有仓」，行样式不靠这里区分。
    assert {info["has_stock"] for info in book.values()} == {True, False}
    assert {info["has_options"] for info in book.values()} == {True, False}


def test_watch_row_is_pale_and_keeps_range_cell():
    assert "is-held" not in _watch_table(_watch_picks())
    token = _holdings.set(
        holding_book(
            [
                {"symbol": "NOK", "sec_type": "STK", "qty": 120},
                {"symbol": "NOK", "sec_type": "OPT", "qty": 3},
            ]
        )
    )
    try:
        html = _watch_table(
            _watch_picks(),
            {
                "NOK": {
                    "day_range": "4.00–6.00",
                    "day_range_zone": "near_high",
                    "day_range_high": 6,
                    "day_range_title": "hint",
                }
            },
        )
    finally:
        _holdings.reset(token)
    assert 'class="watch-row is-held"' in html
    assert 'title="正股 120 股&#10;期权 3 张"' in html
    assert "range-near-high" in html
    assert "held-mark" not in html
    assert ">期<" not in html


def _section(html: str, page_id: str, next_id: str) -> str:
    return html[html.index(f'id="page-{page_id}"') : html.index(f'id="page-{next_id}"')]


def _row(section: str, symbol: str) -> str:
    key = f'data-symbol="{symbol}"'
    start = section.index(key)
    tr = section.rfind("<tr", 0, start)
    return section[tr : section.index("</tr>", start)]


def test_list_pages_shade_held_rows_and_leave_other_lists_alone(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    fake.set_positions(
        [
            Position("NVDA", 4815747, qty=12, sec_type="STK", market_price=190, market_value=2280),
            Position(
                "NOK",
                1,
                qty=2,
                sec_type="OPT",
                expiry="2026-09-18",
                strike=10.5,
                right="PUT",
                multiplier=100,
            ),
        ]
    )
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text

    picks = _section(html, "picks", "watch")
    names = html[html.index('id="help-names"') : html.index('id="stream-status"')]
    watch = _section(html, "watch", "stock")
    nvda = _row(picks, "NVDA")
    symbol_cell = nvda[nvda.index('data-k="symbol"') : nvda.index("</td>", nvda.index('data-k="symbol"'))]
    assert "is-held" in nvda
    assert 'title="正股 12 股"' in symbol_cell
    assert "期权" not in symbol_cell
    assert "held-mark" not in nvda
    tsla = _row(picks, "TSLA")
    assert "is-held" not in tsla
    nok = _row(watch, "NOK")
    assert "is-held" in nok
    assert 'title="期权 2 张"' in nok
    assert "正股" not in nok.split("</td>", 1)[0]
    assert "is-held" in _row(names, "NVDA")
    assert 'title="正股 12 股"' in _row(names, "NVDA")
    assert "is-held" not in _row(names, "TSLA")
    assert 'title="期权 2 张"' in _row(names, "NOK")

    for page_id, next_id in (("positions", "orders"), ("orders", "fills")):
        assert "is-held" not in _section(html, page_id, next_id)

    help_picks = html[html.index('id="help-picks"') : html.index('id="help-names"')]
    assert "很浅的绿底" in help_picks
    assert "正股 N 股" in help_picks
    assert "期权 N 张" in help_picks


def test_held_row_css_stays_pale_on_dark_theme_and_yields_to_range_and_hover():
    assert ".held-mark" not in CSS
    block = CSS.split("tr.is-held > td:not(.range-near-high)", 1)[1].split("}", 1)[0]
    assert "font-size" not in block
    assert "line-height" not in block
    assert "background-color: var(--held-bg);" in block
    dark = CSS.split(":root {", 1)[1].split("html[data-theme=\"light\"] {", 1)[0]
    light = CSS.split('html[data-theme="light"] {', 1)[1].split("}", 1)[0]
    assert "--held-bg: rgba(125, 190, 122, 0.18);" in dark
    assert "--held-bg: #e5f6e8;" in light
    assert "--range-high-bg: rgba(224, 160, 74, 0.22);" in dark
    assert "--range-low-bg: rgba(110, 168, 201, 0.22);" in dark
    assert "--range-out-bg: rgba(224, 106, 92, 0.2);" in dark
    assert "td.range-near-high { background: var(--range-high-bg);" in CSS
    assert "td.range-near-low { background: var(--range-low-bg);" in CSS
    assert "td.range-out-high, td.range-out-low { background: var(--range-out-bg);" in CSS
    assert ".page-picks .picks-row:hover td { background: var(--hover); }" in CSS
    assert "--hover: #243140;" in dark
    hover = CSS.split(".page-picks .picks-row.is-held:hover", 1)[1].split("}", 1)[0]
    assert "var(--hover)" in hover
    assert "range-near-high" in hover and "range-out-low" in hover


def test_js_summary_matches_python_and_repaints_the_row():
    node = shutil.which("node")
    assert node, "需要 node 来跑已持仓行底色"
    script = r"""
const s = require(process.argv[1]);
const rows = JSON.parse(process.argv[2]);
const book = s.holdingBook(rows);
const titles = {};
Object.keys(book).sort().forEach(function (key) { titles[key] = s.heldSummary(book[key]); });

function el(tag) {
  const node = {
    tag: tag, attrs: {}, children: [], parentNode: null, className: "",
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    removeAttribute(k) { delete this.attrs[k]; },
    appendChild(child) { child.parentNode = this; this.children.push(child); return child; },
    removeChild(child) {
      const i = this.children.indexOf(child);
      if (i >= 0) this.children.splice(i, 1);
      child.parentNode = null;
    },
    querySelector(sel) { const found = this.querySelectorAll(sel); return found[0] || null; },
    querySelectorAll(sel) {
      const out = [];
      const walk = function (n) {
        if (match(n, sel)) out.push(n);
        n.children.forEach(walk);
      };
      this.children.forEach(walk);
      return out;
    },
  };
  node.classList = {
    add(c) {
      const parts = String(node.attrs.class || "").split(/\s+/).filter(Boolean);
      if (parts.indexOf(c) < 0) parts.push(c);
      node.attrs.class = parts.join(" ");
    },
    remove(c) {
      node.attrs.class = String(node.attrs.class || "").split(/\s+/).filter(function (x) { return x && x !== c; }).join(" ");
    },
    contains(c) { return String(node.attrs.class || "").split(/\s+/).indexOf(c) >= 0; },
  };
  return node;
}
function match(n, sel) {
  if (sel === "tr[data-symbol]") return n.tag === "tr" && !!n.attrs["data-symbol"];
  if (sel === ".held-mark") return n.attrs.class === "held-mark";
  if (sel === 'td[data-k="symbol"]') return n.tag === "td" && n.attrs["data-k"] === "symbol";
  if (sel === "td") return n.tag === "td";
  if (sel === "a.stock-link") return n.tag === "a" && n.attrs.class === "stock-link";
  return false;
}
function row(symbol) {
  const tr = el("tr");
  tr.attrs["data-symbol"] = symbol;
  tr.attrs.class = "picks-row";
  const td = el("td");
  td.attrs["data-k"] = "symbol";
  const link = el("a");
  link.attrs.class = "stock-link";
  link.attrs.title = "打开 " + symbol + " 详情页";
  td.appendChild(link);
  tr.appendChild(td);
  return tr;
}
const picks = el("table");
const aapl = row("AAPL");
const msft = row("MSFT");
picks.appendChild(aapl);
picks.appendChild(msft);
const watch = el("table");
const nok = el("tr");
nok.attrs["data-symbol"] = "NOK";
nok.attrs.class = "watch-row";
const nokTd = el("td");
const nokLink = el("a");
nokLink.attrs.class = "stock-link";
nokLink.attrs.title = "打开 NOK 详情页";
nokTd.appendChild(nokLink);
nok.appendChild(nokTd);
watch.appendChild(nok);
global.document = {
  getElementById(id) {
    if (id === "picks-table") return picks;
    if (id === "watch-table") return watch;
    if (id === "names-table") return el("table");
    return null;
  },
};
function snap(table, symbol) {
  const tr = table.querySelectorAll("tr[data-symbol]").filter(function (n) {
    return n.attrs["data-symbol"] === symbol;
  })[0];
  const td = tr.querySelector("td");
  const link = td.querySelector("a.stock-link");
  return {
    held: tr.classList.contains("is-held"),
    cell: td.getAttribute("title") || "",
    link: link.getAttribute("title") || "",
  };
}
s.paintHeldMarks(rows);
const first = { aapl: snap(picks, "AAPL"), msft: snap(picks, "MSFT"), nok: snap(watch, "NOK") };
s.paintHeldMarks([{ symbol: "MSFT", sec_type: "STK", qty: 8 }]);
const second = { aapl: snap(picks, "AAPL"), msft: snap(picks, "MSFT"), nok: snap(watch, "NOK") };
process.stdout.write(JSON.stringify({ titles: titles, first: first, second: second }));
"""
    proc = subprocess.run([node, "-e", script, str(LIST_JS), json.dumps(ROWS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    got = json.loads(proc.stdout)
    book = holding_book(ROWS)
    assert got["titles"] == {sym: "\n".join(held_lines(info)) for sym, info in book.items()}
    assert got["first"]["aapl"] == {
        "held": True,
        "cell": "正股 120 股\n期权 3 张",
        "link": "正股 120 股\n期权 3 张",
    }
    assert got["first"]["msft"]["held"] is False
    assert got["first"]["nok"] == {"held": True, "cell": "期权 2 张", "link": "期权 2 张"}
    assert got["second"]["aapl"] == {"held": False, "cell": "", "link": "打开 AAPL 详情页"}
    assert got["second"]["msft"] == {"held": True, "cell": "正股 8 股", "link": "正股 8 股"}
    assert got["second"]["nok"] == {"held": False, "cell": "", "link": "打开 NOK 详情页"}
