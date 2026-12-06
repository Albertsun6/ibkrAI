"""期权未实现盈亏百分比：分母 = |averageCost × 数量|，IB 期权 averageCost 已含乘数。

数字取自 2026-10-04 实盘只读面板（TSLA 380C 多头、400C 空头、正股）。
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.listfmt import cost_amount


class _Sess:
    def __getattr__(self, name):
        return lambda *a, **k: None


def _broker(cfg) -> IbapiBroker:
    broker = IbapiBroker(cfg, session=_Sess())
    broker._connected = True
    broker._accounts = ["DU00000000"]
    broker._last_heartbeat = time.monotonic()
    return broker


def _opt(con_id: int, strike: float) -> SimpleNamespace:
    return SimpleNamespace(
        symbol="TSLA",
        conId=con_id,
        secType="OPT",
        currency="USD",
        multiplier="100",
        lastTradeDateOrContractMonth="20261016",
        strike=strike,
        right="C",
        localSymbol=f"TSLA  261016C00{int(strike)}000",
    )


def _stk() -> SimpleNamespace:
    return SimpleNamespace(symbol="TSLA", conId=76792991, secType="STK", currency="USD")


def _by_con(broker: IbapiBroker, con_id: int):
    return next(p for p in broker.positions() if p.con_id == con_id)


def test_long_option_pct_matches_ibkr(cfg):
    broker = _broker(cfg)
    broker._on_update_portfolio(_opt(1, 380), 1.0, 7.4822, 748.22, 1528.03, -779.81, "DU00000000")
    pos = _by_con(broker, 1)
    # 修前是 -779.81 / (1528.03×1×100) ≈ -0.5%，IBKR 网页显示约 -51%。
    assert pos.unrealized_pnl_pct == pytest.approx(-779.81 / 1528.03)
    assert pos.unrealized_pnl_pct == pytest.approx(-0.5103, abs=1e-4)
    assert cost_amount(pos.avg_cost, pos.qty) == pytest.approx(1528.03)


def test_short_option_pct_sign_follows_pnl(cfg):
    broker = _broker(cfg)
    broker._on_update_portfolio(_opt(2, 400), -1.0, 2.5868, -258.68, 905.94, 647.26, "DU00000000")
    pos = _by_con(broker, 2)
    # 空头赚钱：百分比为正（修前分母为负，显示 -0.7%）。
    assert pos.unrealized_pnl_pct == pytest.approx(647.26 / 905.94)
    assert pos.unrealized_pnl_pct > 0
    # #118：空头成本金额为负，市值 − 成本 = 盈亏。百分比分母仍是 |成本|。
    assert cost_amount(pos.avg_cost, pos.qty) == pytest.approx(-905.94)
    assert pos.market_value - cost_amount(pos.avg_cost, pos.qty) == pytest.approx(pos.unrealized_pnl)

    broker._on_update_portfolio(_opt(2, 400), -1.0, 12.0, -1200.0, 905.94, -294.06, "DU00000000")
    assert _by_con(broker, 2).unrealized_pnl_pct == pytest.approx(-294.06 / 905.94)


def test_stock_pct_unchanged(cfg):
    broker = _broker(cfg)
    broker._on_update_portfolio(_stk(), 100.0, 371.44, 37144.0, 372.682406, -124.24, "DU00000000")
    pos = _by_con(broker, 76792991)
    assert pos.unrealized_pnl_pct == pytest.approx(-124.24 / 37268.2406)
    assert pos.unrealized_pnl_pct == pytest.approx(-0.0033, abs=1e-4)
    assert cost_amount(pos.avg_cost, pos.qty) == pytest.approx(37268.2406)


def test_position_callback_after_portfolio_keeps_option_pnl(cfg):
    """reqPositions 的 position() 晚于 updatePortfolio 到达时，期权盈亏不能按每股均价重算。"""
    broker = _broker(cfg)
    broker._on_update_portfolio(_opt(1, 380), 1.0, 7.4822, 748.22, 1528.03, -779.81, "DU00000000")
    broker._on_position("DU00000000", _opt(1, 380), 1.0, 1528.03)
    pos = _by_con(broker, 1)
    assert pos.unrealized_pnl == pytest.approx(-779.81)
    assert pos.unrealized_pnl_pct == pytest.approx(-779.81 / 1528.03)


def test_stock_revalue_from_quote_unchanged(cfg):
    broker = _broker(cfg)
    broker._req_symbols[1001] = "AAPL"
    from ibkr_engine.constants import TICK_LAST

    broker._on_tick(1001, TICK_LAST, 190.0)
    broker._on_position("DU00000000", SimpleNamespace(symbol="AAPL", conId=265598, secType="STK", currency="USD"), 10.0, 180.0)
    pos = broker.positions()[0]
    assert pos.unrealized_pnl == pytest.approx(100.0)
    assert pos.unrealized_pnl_pct == pytest.approx(100.0 / 1800.0)


# ---- 持仓页平铺合计含期权（峰哥 2026-10-04 20:11）----

import shutil
import subprocess
from pathlib import Path

from ibkr_engine.web.pages.lists import _positions_table, group_by_underlying, totals_row

LIST_JS = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "list-table.js"

_ROWS = [
    {"symbol": "TSLA", "sec_type": "STK", "qty": 100, "avg_cost": 372.682406, "cost_amount": 37268.2406,
     "market_value": 37144.0, "unrealized_pnl": -124.24, "weight_pct": 0.3344, "daily_pnl": None},
    {"symbol": "TSLA", "sec_type": "OPT", "qty": 1, "avg_cost": 1528.03, "cost_amount": 1528.03,
     "market_value": 748.22, "unrealized_pnl": -779.81, "weight_pct": 0.0067, "daily_pnl": None},
    {"symbol": "TSLA", "sec_type": "OPT", "qty": -1, "avg_cost": 905.94, "cost_amount": 905.94,
     "market_value": -258.68, "unrealized_pnl": 647.26, "weight_pct": -0.0023, "daily_pnl": None},
    {"symbol": "NOK", "sec_type": "STK", "qty": 3023.909, "avg_cost": 10.2678176, "cost_amount": 31048.946,
     "market_value": 32174.39, "unrealized_pnl": 1125.45, "weight_pct": 0.2896, "daily_pnl": None},
]


def test_flat_total_includes_options_and_matches_underlying():
    flat = totals_row(_ROWS, label_options=True)
    groups = group_by_underlying(_ROWS)
    assert flat["label"] == "合计（含期权）"
    assert flat["market_value"] == pytest.approx(37144.0 + 748.22 - 258.68 + 32174.39)
    assert flat["unrealized_pnl"] == pytest.approx(-124.24 - 779.81 + 647.26 + 1125.45)
    assert flat["weight_pct"] == pytest.approx(0.3344 + 0.0067 - 0.0023 + 0.2896)
    # #118：空头 400C 的成本记负数；合计成本 = 带符号求和，市值 − 总成本 = 未实现盈亏。
    cost = 37268.2406 + 1528.03 - 905.94 + 31048.946
    base = 37268.2406 + 1528.03 + 905.94 + 31048.946
    assert flat["cost_amount"] == pytest.approx(cost)
    assert flat["market_value"] - flat["cost_amount"] == pytest.approx(flat["unrealized_pnl"], abs=0.01)
    # 合计盈亏% 的分母仍是各行 |成本| 之和，数值和改之前一样。
    assert flat["unrealized_pnl_pct"] == pytest.approx(flat["unrealized_pnl"] / base)
    # 平铺合计 = 各标的组合计之和。
    assert flat["market_value"] == pytest.approx(sum(g["market_value"] for g in groups))
    assert flat["weight_pct"] == pytest.approx(sum(g["weight_pct"] for g in groups))
    tsla = next(g for g in groups if g["symbol"] == "TSLA")
    assert tsla["cost_amount"] == pytest.approx(37268.2406 + 1528.03 - 905.94)
    assert tsla["market_value"] - tsla["cost_amount"] == pytest.approx(tsla["unrealized_pnl"], abs=0.01)
    assert tsla["unrealized_pnl_pct"] == pytest.approx(tsla["unrealized_pnl"] / (37268.2406 + 1528.03 + 905.94))
    # 只有正股时不加「含期权」。
    assert totals_row([_ROWS[3]], label_options=True)["label"] == "合计"


def test_server_flat_table_lists_stocks_and_options():
    html = _positions_table(_ROWS)
    assert "合计（含期权）" not in html
    total_tr = html.split('class="list-total"', 1)[1]
    # 37144 + 748.22 − 258.68 + 32174.39 = 69807.93；#46 起截断显示 69,807，悬停精确值。
    assert 'title="69807.93">69,807<' in total_tr
    assert "868.66" in total_tr  # −124.24 − 779.81 + 647.26 + 1125.45
    assert html.count('class="list-row') == 4


def test_js_flat_total_includes_filtered_options():
    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node 来跑平铺合计")
    import json

    script = r"""
const s = require(process.argv[1]);
const rows = JSON.parse(process.argv[2]);
function fail(m) { console.error(m); process.exit(1); }
function near(a, b) { return Math.abs(a - b) < 1e-6; }
const t = s.totalsOf(rows, true);
if (t.label !== "合计（含期权）") fail("label " + t.label);
if (!near(t.market_value, 69807.93)) fail("mv " + t.market_value);
if (!near(t.unrealized_pnl, 868.66)) fail("unreal " + t.unrealized_pnl);
// #118：空头成本记负数；合计成本带符号求和；盈亏% 分母仍是 |成本| 之和。
const cost = 37268.2406 + 1528.03 - 905.94 + 31048.946;
const base = 37268.2406 + 1528.03 + 905.94 + 31048.946;
if (!near(t.cost_amount, cost)) fail("cost " + t.cost_amount);
if (Math.abs(t.market_value - t.cost_amount - t.unrealized_pnl) > 0.01) fail("mv - cost != pnl");
if (!near(t.unrealized_pnl_pct, 868.66 / base)) fail("pct " + t.unrealized_pnl_pct);
groupsCheck();
function groupsCheck() {
  s.groupByUnderlying(rows).forEach(function (g) {
    if (Math.abs(g.market_value - g.cost_amount - g.unrealized_pnl) > 0.01) fail("group " + g.symbol);
  });
}
const groups = s.groupByUnderlying(rows);
const gw = groups.reduce((a, g) => a + g.weight_pct, 0);
if (!near(gw, t.weight_pct)) fail("weight " + gw + " vs " + t.weight_pct);
// 亏损筛选：正股 TSLA + 380C 多头，空头 400C 赚钱被筛掉。
const loss = s.filterRows(rows, { pnl: "loss" });
const lt = s.totalsOf(loss, true);
if (!near(lt.unrealized_pnl, -124.24 - 779.81)) fail("loss " + lt.unrealized_pnl);
if (lt.label !== "合计（含期权）") fail("loss label");
// 搜 NOK：只有正股，标签不写含期权。
const nok = s.totalsOf(s.filterRows(rows, { q: "nok" }), true);
if (nok.label !== "合计") fail("nok label " + nok.label);
// 没有 cost_amount 时按 |avg_cost × qty| 算，空头记负；盈亏% 按 |成本|，符号跟盈亏。
const short = s.totalsOf([{ sec_type: "OPT", qty: -1, avg_cost: 905.94, unrealized_pnl: 647.26 }]);
if (!near(short.cost_amount, -905.94) || !near(short.unrealized_pnl_pct, 647.26 / 905.94)) fail("short");
// 快照里空头 cost_amount 是正数时也按数量定符号。
if (!near(s.rowCost({ qty: -10, cost_amount: 133 }), -133)) fail("rowCost sign");
if (!near(s.rowCost({ qty: 10, cost_amount: -133 }), 133)) fail("rowCost long");
"""
    proc = subprocess.run([node, "-e", script, str(LIST_JS), json.dumps(_ROWS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_flat_render_uses_all_prepared_rows_for_total():
    js = LIST_JS.read_text(encoding="utf-8")
    body = js.split("function renderPositionsBody", 1)[1].split("function markHeaders", 1)[0]
    flat = body.split("} else {", 1)[1]
    assert "totalsOf(prepared)" in flat
    assert "totalsOf(prepared, true)" not in flat
