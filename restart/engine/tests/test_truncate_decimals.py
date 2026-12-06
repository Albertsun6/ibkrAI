"""#46 第 1–5 条：数量、成本金额、市值、未实现盈亏截断小数。

- 直接去掉小数部分，不四舍五入（3023.909 → 3,023；-12.7 → -12）。
- 文字颜色不变：未实现盈亏仍负红正绿，不用琥珀色。
- 只有被截掉小数的数字加灰蓝 #94a3b8 细虚线（.trunc），精确数字不加（数量 100 不再画虚线）。
- 鼠标悬停显示完整精确值。
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.listfmt import trunc_parts
from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import LIST_COLUMNS, trunc_html

ROOT = Path(__file__).resolve().parents[1]
LIST_JS = ROOT / "src" / "ibkr_engine" / "web" / "static" / "list-table.js"
APP_CSS = ROOT / "src" / "ibkr_engine" / "web" / "static" / "app.css"

CASES = [
    (3023.909, "3,023", "3023.909", True),
    (1234.99, "1,234", "1234.99", True),
    (-12.7, "-12", "-12.7", True),
    (-0.4, "0", "-0.4", True),
    (100, "100", "100", False),
    (12180.000000000002, "12,180", "12180", False),  # 121.8 × 100 的浮点尾巴不算小数
    (0, "0", "0", False),
    (31055.55, "31,055", "31055.55", True),
]


def test_trunc_parts_truncates_never_rounds():
    for value, shown, exact, cut in CASES:
        assert trunc_parts(value) == (shown, exact, cut), value
    assert trunc_parts(1.99)[0] == "1"
    assert trunc_parts(-1.99)[0] == "-1"
    assert trunc_parts(None) == ("—", "", False)
    assert trunc_parts("") == ("—", "", False)
    assert trunc_parts("abc") == ("—", "", False)


def test_trunc_html_only_marks_cut_numbers():
    assert trunc_html(100) == "100"
    assert trunc_html(3023.909) == '<span class="trunc" title="3023.909">3,023</span>'
    stale = trunc_html(32174.39, stale=True)
    assert stale.startswith('<span class="stale"')
    assert 'class="trunc" title="32174.39（' in stale
    assert ">32,174<" in stale
    assert trunc_html(37144.0, stale=True).endswith(">37,144</span>")


def test_columns_flag_only_the_four_columns():
    for page in ("positions", "options"):
        flagged = {col["key"] for col in LIST_COLUMNS[page] if col.get("trunc") == "1"}
        assert flagged == {"qty", "cost_amount", "market_value", "unrealized_pnl"}, page
    for page in ("orders", "executions", "drafts_done", "picks", "names"):
        assert not any(col.get("trunc") for col in LIST_COLUMNS[page]), page


def test_js_trunc_matches_python():
    node = shutil.which("node")
    assert node, "需要 node 来跑前端截断"
    script = r"""
const s = require(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
const out = cases.map(([v]) => s.truncParts(v));
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node, "-e", script, str(LIST_JS), json.dumps([[c[0]] for c in CASES])],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    for (value, shown, exact, cut), js in zip(CASES, got):
        assert (js["shown"], js["exact"], js["cut"]) == (shown, exact, cut), value
    html = subprocess.run(
        [node, "-e", "const s=require(process.argv[1]);process.stdout.write(s.truncHtml(100,false)+'|'+s.truncHtml(3023.909,false))", str(LIST_JS)],
        capture_output=True,
        text=True,
    ).stdout
    assert html == '100|<span class="trunc" title="3023.909">3,023</span>'


def test_css_dashed_slate_underline_no_layout_change():
    css = APP_CSS.read_text(encoding="utf-8")
    block = css.split(".trunc {", 1)[1].split("}", 1)[0]
    assert "var(--trunc-line)" in block
    dark = css.split(":root {", 1)[1].split('html[data-theme="light"] {', 1)[0]
    assert "--trunc-line: #94a3b8;" in dark
    assert "dashed" in block
    assert "1px" in block
    # 不改字号、行高，不改文字颜色，不用琥珀色。
    for banned in ("font-size", "line-height", "#f59e0b", "border"):
        assert banned not in block, banned
    assert not re.search(r"(^|[\s;])color\s*:", block)
    assert ".qty-tip" not in css


def _page(engine, start: str, end: str) -> str:
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    return html[html.index(start) : html.index(end)]


def _row(html: str, symbol: str) -> str:
    return html.split(f'data-symbol="{symbol}"', 1)[1].split("</tr>", 1)[0]


def _cell(row: str, key: str) -> str:
    """整个 <td …>…（不含 </td>），带 class，方便查红绿色。"""
    idx = row.index(f'data-k="{key}"')
    return row[row.rfind("<td", 0, idx) : row.index("</td>", idx)]


def test_server_positions_truncate_and_mark(engine, fake):
    fake.set_positions(
        [
            Position(
                "NOK", 1, qty=3023.909, avg_cost=10.27, market_price=10.64, market_value=32174.39,
                unrealized_pnl=-12.7, unrealized_pnl_pct=-0.0004, weight_pct=0.29, sec_type="STK",
            ),
            Position(
                "INTC", 2, qty=100, avg_cost=121.8, market_price=119.14, market_value=11914.0,
                unrealized_pnl=100.0, unrealized_pnl_pct=0.01, weight_pct=0.1, sec_type="STK",
            ),
        ]
    )
    pos = _page(engine, 'id="page-positions"', 'id="page-orders"')
    nok = _row(pos, "NOK")
    intc = _row(pos, "INTC")
    # 数量
    assert '<span class="trunc" title="3023.909">3,023</span>' in _cell(nok, "qty")
    qty_exact = _cell(intc, "qty")
    assert ">100" in qty_exact and "trunc" not in qty_exact and "title=" not in qty_exact
    # 成本金额：10.27 × 3023.909 = 31055.54543 截断；121.8 × 100 视为精确 12,180
    assert 'title="31055.54543">31,055<' in _cell(nok, "cost_amount")
    cost_exact = _cell(intc, "cost_amount")
    assert ">12,180" in cost_exact and "trunc" not in cost_exact
    # 市值（没有每秒盈亏，外层仍是 stale 灰字）
    mv = _cell(nok, "market_value")
    assert 'class="stale"' in mv and ">32,174<" in mv and 'title="32174.39（' in mv
    # 未实现盈亏：负数直接去掉小数，红色不变
    pnl_nok = _cell(nok, "unrealized_pnl")
    assert "pnl-down" in pnl_nok and 'title="-12.7">-12<' in pnl_nok
    pnl_intc = _cell(intc, "unrealized_pnl")
    assert "pnl-up" in pnl_intc and ">100" in pnl_intc and "trunc" not in pnl_intc
    # 均价、现价不在本次范围，仍两位小数
    assert _cell(nok, "avg_cost").endswith(">10.27")
    assert ">10.64" in _cell(nok, "market_price")
    # 排序 / 导出用的 data-v 仍是精确值
    assert 'data-v="3023.909"' in nok
    assert 'data-v="32174.39"' in nok
    # 合计行同样截断：成本 31055.54543 + 12180 = 43235.54543；盈亏 -12.7 + 100 = 87.3
    total = pos.split('class="list-total"', 1)[1].split("</tr>", 1)[0]
    assert 'title="43235.54543">43,235<' in _cell(total, "cost_amount")
    assert 'title="87.3">87<' in _cell(total, "unrealized_pnl")
    # 不出现琥珀色
    assert "#f59e0b" not in pos


def test_server_options_truncate(engine, fake):
    fake.set_positions(
        [
            Position(
                "TSLA", 9, qty=2, sec_type="OPT", expiry="20261120", strike=400, right="C", multiplier=100,
                local_symbol="TSLA  261120C00400000", avg_cost=1520.5, market_price=16.1, market_value=3220.0,
                unrealized_pnl=179.0, unrealized_pnl_pct=0.059, weight_pct=0.03,
            ),
        ]
    )
    opt = _page(engine, 'id="page-positions"', 'id="page-orders"')
    row = _row(opt, "TSLA")
    qty = _cell(row, "qty")
    assert ">2" in qty and "trunc" not in qty
    assert 'title="3041">3,041<' not in row  # 1520.5 × 2 = 3041，精确
    assert ">3,041" in _cell(row, "cost_amount") and "trunc" not in _cell(row, "cost_amount")
    avg = _cell(row, "avg_cost")
    # #108：期权均价按每股（1520.5 ÷ 100），悬停仍是每张成本和乘数。
    assert ">15.21<" in avg
    assert "1,520.50" in avg
    assert "乘数 100" in avg
    mv = _cell(row, "market_value")
    assert ">3,220" in mv and "3,220.00" not in mv


def test_old_qty_tip_gone_from_markup_and_js():
    js = LIST_JS.read_text(encoding="utf-8")
    assert "qty-tip" not in js
    lists_py = (ROOT / "src" / "ibkr_engine" / "web" / "pages" / "lists.py").read_text(encoding="utf-8")
    assert "qty-tip" not in lists_py
    assert re.search(r'col\.trunc === "1"', js)
