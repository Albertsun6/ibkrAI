"""Phase 1 端到端验收测试：盈亏报告（TWR + UTC 原币 + 严格订单合并）与命名操作报告。"""

from __future__ import annotations

import shutil
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.models import ObservedExecution
from ibkr_engine.pnl_reports import account_return, build_pnl_report, compute_twr_series
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


def test_spcx_order_merge_weighted_avg_and_multiccy():
    execs = [
        # SPCX 同一订单 3 笔拆单：20 + 25 + 355 = 400 股 @ 137.50
        {"exec_id": "e1", "symbol": "SPCX", "side": "SLD", "qty": 20, "price": 137.5, "realized_pnl": -28.519, "commission": 0.47, "currency": "USD", "perm_id": 978335683, "account_masked": "U2***08", "exec_time": "2026-12-02T15:47:51+00:00"},
        {"exec_id": "e2", "symbol": "SPCX", "side": "SLD", "qty": 25, "price": 137.5, "realized_pnl": -35.211, "commission": 0.15, "currency": "USD", "perm_id": 978335683, "account_masked": "U2***08", "exec_time": "2026-12-02T15:47:51+00:00"},
        {"exec_id": "e3", "symbol": "SPCX", "side": "SLD", "qty": 355, "price": 137.5, "realized_pnl": -501.047, "commission": 3.19, "currency": "USD", "perm_id": 978335683, "account_masked": "U2***08", "exec_time": "2026-12-02T15:47:51+00:00"},
        # 另一张订单同秒同价卖出 SPCX -> 必须另列一行！
        {"exec_id": "e4", "symbol": "SPCX", "side": "SLD", "qty": 10, "price": 137.5, "realized_pnl": -10.0, "commission": 0.1, "currency": "USD", "perm_id": 999999999, "account_masked": "U2***08", "exec_time": "2026-12-02T15:47:51+00:00"},
        # 加权均价测试：同一订单 10 * 100 + 30 * 104 => 103.00
        {"exec_id": "w1", "symbol": "ANT", "side": "BOT", "qty": 10, "price": 100.0, "realized_pnl": 0.0, "commission": 0.1, "currency": "USD", "perm_id": 555001, "account_masked": "U2***08", "exec_time": "2026-12-02T16:00:00+00:00"},
        {"exec_id": "w2", "symbol": "ANT", "side": "BOT", "qty": 30, "price": 104.0, "realized_pnl": 0.0, "commission": 0.2, "currency": "USD", "perm_id": 555001, "account_masked": "U2***08", "exec_time": "2026-12-02T16:00:05+00:00"},
        # 港股 HKD 独立币种汇总
        {"exec_id": "hk1", "symbol": "2800", "side": "SLD", "qty": 1000, "price": 26.0, "realized_pnl": 477.49, "commission": 20.5, "currency": "HKD", "ib_order_id": 501141895, "account_masked": "U2***08", "exec_time": "2026-12-02T03:00:00+00:00"},
    ]
    rep = build_pnl_report(
        raw_executions=execs,
        nav_rows=[(date(2026, 12, 1), 50000.0), (date(2026, 12, 2), 51000.0)],
        flow_rows=[],
        report_map={},
        start_str="2026-12-02",
        end_str="2026-12-02",
        coverage_from="2026-12-01",
        coverage_to="2026-12-02",
    )
    assert rep["ok"] is True
    assert len(rep["days"]) == 1
    day = rep["days"][0]
    assert day["fill_count"] == 7
    assert day["order_count"] == 4  # SPCX(400) + SPCX(10) + ANT(40) + 2800(1000)

    spcx_400 = next(o for o in day["orders"] if o["order_id_label"] == "978335683")
    assert spcx_400["qty"] == 400.0
    assert spcx_400["avg_price"] == 137.5
    assert spcx_400["fill_count"] == 3
    assert round(spcx_400["realized_pnl"], 2) == -564.78

    spcx_10 = next(o for o in day["orders"] if o["order_id_label"] == "999999999")
    assert spcx_10["qty"] == 10.0

    ant_40 = next(o for o in day["orders"] if o["symbol"] == "ANT")
    assert ant_40["qty"] == 40.0
    assert ant_40["avg_price"] == 103.0

    # 原币分加且不重复扣佣
    assert round(rep["realized_by_ccy"]["USD"], 2) == -574.78
    assert round(rep["realized_by_ccy"]["HKD"], 2) == 477.49
    # TWR = 51000 / 50000 - 1 = +2%
    assert rep["twr"]["ok"] is True
    assert abs(rep["twr"]["value"] - 0.02) < 1e-9


def test_twr_handles_flows_and_missing_baseline():
    # 缺少首日前基准日 => 数据不足
    res_miss = compute_twr_series(
        nav_rows=[(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 110.0)],
        flow_rows=[],
        start_day=date(2026, 12, 1),
        end_day=date(2026, 12, 2),
    )
    assert res_miss["ok"] is False
    assert res_miss["label"] == "数据不足"

    # 有首日前基准日 + 出入金日初计入：11-30=100, 12-01入金100后期末220 (+10%), 12-02无流期末242 (+10%) => 区间 +21%
    res_ok = compute_twr_series(
        nav_rows=[(date(2026, 11, 30), 100.0), (date(2026, 12, 1), 220.0), (date(2026, 12, 2), 242.0)],
        flow_rows=[(date(2026, 12, 1), 100.0)],
        start_day=date(2026, 12, 1),
        end_day=date(2026, 12, 2),
    )
    assert res_ok["ok"] is True
    assert abs(res_ok["period_twr"] - 0.21) < 1e-9


def test_account_return_excludes_deposits_and_clamps_start(engine):
    navs = [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 220.0), (date(2026, 12, 3), 198.0)]
    flows = [(date(2026, 12, 2), 100.0)]
    # 12-02 入金 100 后 220（+10%），12-03 跌到 198（−10%）；开始日早于第一条净值就从它算起
    assert account_return(navs, flows, "2026-01-01", "2026-12-03") == {
        "pct": -1.0, "max_drawdown_pct": -10.0, "start": "2026-12-02", "end": "2026-12-03",
    }
    assert account_return([], [], "2026-12-01", "2026-12-03")["pct"] is None
    # 入金那天没有净值，算不准就不给数
    assert account_return([navs[0], navs[2]], flows, "2026-12-02", "2026-12-03")["pct"] is None

    engine.store.merge_flex_nav([(d.isoformat(), n) for d, n in navs], [(d.isoformat(), a) for d, a in flows])
    client = TestClient(create_app(engine))
    rep = client.get("/api/reports/subbook?start=2026-12-02&end=2026-12-03&trader=all").json()
    assert rep["account_return"]["pct"] == -1.0


def test_op_reports_dedup_partial_selection_and_isolation(engine):
    t = datetime(2026, 12, 2, 15, 47, 51, tzinfo=timezone.utc)
    for eid, qty, rpnl in (("e1", 20.0, -28.52), ("e2", 25.0, -35.21), ("e3", 355.0, -501.05)):
        engine.store.observe_execution(
            ObservedExecution(
                exec_id=eid,
                ib_order_id=0,
                symbol="SPCX",
                side="SLD",
                qty=qty,
                price=137.5,
                time=t,
                perm_id=978335683,
                currency="USD",
                realized_pnl=rpnl,
                sec_type="STK",
            )
        )

    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 0. 验证退役 /api/reports/pnl 已 404，底层 build_pnl_report 仍返回 SPCX 400 股汇总
    from ibkr_engine.pnl_reports import build_pnl_report

    assert client.get("/api/reports/pnl?start=2026-12-02&end=2026-12-02").status_code == 404
    pnl_body = build_pnl_report(
        raw_executions=[dict(r) for r in engine.store.list_observed_executions()],
        nav_rows=[],
        flow_rows=[],
        report_map=engine.store.exec_report_map(),
        manual_pairings=engine.store.list_manual_pairings(),
        start_str="2026-12-02",
        end_str="2026-12-02",
    )
    assert pnl_body["ok"] is True
    assert pnl_body["days"][0]["orders"][0]["qty"] == 400.0

    # 1. 将 20 股成交加入「张三操作报告」
    r1 = client.post("/api/reports/ops/add", json={"report_name": "张三操作报告", "exec_ids": ["e1"]}).json()
    assert r1["ok"] is True and r1["added_count"] == 1 and r1["total_count"] == 1
    zs_id = r1["report_id"]

    # 查看部分选中提示：已选 1 / 3 笔
    zs_part = client.get(f"/api/reports/ops/{zs_id}").json()
    assert zs_part["orders"][0]["is_partial_selection"] is True
    assert zs_part["orders"][0]["fill_count"] == 1
    assert zs_part["orders"][0]["total_order_fills"] == 3
    assert zs_part["orders"][0]["qty"] == 20.0

    # 2. 再加入整张订单（e1, e2, e3）-> 去重，只新增 2 笔，最终 3 笔 400 股
    r2 = client.post("/api/reports/ops/add", json={"report_id": zs_id, "exec_ids": ["e1", "e2", "e3"]}).json()
    assert r2["ok"] is True and r2["added_count"] == 2 and r2["total_count"] == 3
    zs_full = client.get(f"/api/reports/ops/{zs_id}").json()
    assert zs_full["orders"][0]["is_partial_selection"] is False
    assert zs_full["orders"][0]["qty"] == 400.0
    assert round(zs_full["realized_by_ccy"]["USD"], 2) == -564.78

    # 3. 将同一笔 20 股另加入「李四操作报告」-> 李四只显示 20 股
    r3 = client.post("/api/reports/ops/add", json={"report_name": "李四操作报告", "exec_ids": ["e1"]}).json()
    ls_id = r3["report_id"]
    ls_detail = client.get(f"/api/reports/ops/{ls_id}").json()
    assert ls_detail["report"]["fill_count"] == 1
    assert ls_detail["orders"][0]["qty"] == 20.0

    # 4. 移出李四报告中的成交，不影响张三报告
    rm = client.post(f"/api/reports/ops/{ls_id}/remove", json={"exec_id": "e1"}).json()
    assert rm["ok"] is True and rm["removed"] is True
    assert client.get(f"/api/reports/ops/{ls_id}").json()["report"]["fill_count"] == 0
    assert client.get(f"/api/reports/ops/{zs_id}").json()["report"]["fill_count"] == 3

    # 5. 重命名、CSV 导出与整单批量移出
    ren = client.post(f"/api/reports/ops/{zs_id}/rename", json={"name": "SPCX波段复盘"}).json()
    assert ren["ok"] is True and ren["name"] == "SPCX波段复盘"
    op_csv = client.get(f"/api/reports/ops/{zs_id}.csv")
    assert op_csv.status_code == 200
    assert op_csv.text.startswith("\ufeffUTC日期,UTC时间,代码")
    assert "SPCX" in op_csv.text

    rm_batch = client.post(f"/api/reports/ops/{zs_id}/remove", json={"exec_ids": ["e1", "e2", "e3"]}).json()
    assert rm_batch["ok"] is True and rm_batch["removed_count"] == 3
    assert client.get(f"/api/reports/ops/{zs_id}").json()["report"]["fill_count"] == 0

    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "ledger.js")], check=True)


def test_flex_live_cross_source_pairing_attribution_and_csv(engine):
    """验证 Flex 无账户历史开仓与实盘脱敏账户平仓自动对齐配对、不覆盖实盘 perm_id/order_ref、标的归因与 CSV 导出。"""
    from ibkr_engine.flex import parse_flex_statement

    # 1. Flex XML 含脱敏账号与期权描述，且绝不泄露明文账号
    xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement fromDate="20261120" toDate="20261202" whenGenerated="20261202;210000">
          <EquitySummaryInBase>
            <EquitySummaryByReportDateInBase reportDate="20261130" total="100000" />
            <EquitySummaryByReportDateInBase reportDate="20261201" total="102000" />
            <EquitySummaryByReportDateInBase reportDate="20261202" total="105060" />
          </EquitySummaryInBase>
          <Trades>
            <Trade accountId="U00000000" ibExecID="flex_open_1" ibOrderID="70001" symbol="NVDA" buySell="BUY"
                   quantity="100" tradePrice="120.0" ibCommission="-1.0" fifoPnlRealized="0"
                   dateTime="20261125;100000" assetCategory="STK" currency="USD" />
            <Trade accountId="U00000000" ibExecID="live_sell_1" ibOrderID="80002" symbol="NVDA" buySell="SELL"
                   quantity="60" tradePrice="135.0" ibCommission="-1.2" fifoPnlRealized="898.8"
                   dateTime="20261202;103000" assetCategory="STK" currency="USD" />
          </Trades>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    parsed = parse_flex_statement(xml)
    assert len(parsed.trades) == 2
    assert parsed.trades[0].account_masked == "U0***00"
    assert "U00000000" not in parsed.trades[0].account_masked

    # 2. 先模拟实盘回报写入 live_sell_1（带真实 perm_id=987654321 和 order_ref='manual_ui'），再跑 _apply_flex_trades
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="live_sell_1",
            ib_order_id=80002,
            perm_id=987654321,
            symbol="NVDA",
            side="SLD",
            qty=60.0,
            price=135.0,
            time=datetime(2026, 12, 2, 15, 30, 0, tzinfo=timezone.utc),
            account="U00000000",
            commission=1.2,
            realized_pnl=898.8,
            currency="USD",
            sec_type="STK",
            order_ref="manual_ui",
        )
    )
    # 同时模拟旧版库里已有一笔 account_masked='' 的早期开仓（如 ANT）与实盘卖出配对
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="legacy_flex_open",
            ib_order_id=60001,
            perm_id=0,
            symbol="ANT",
            side="BOT",
            qty=50.0,
            price=80.0,
            time=datetime(2026, 11, 26, 15, 0, 0, tzinfo=timezone.utc),
            account="",
            commission=0.5,
            realized_pnl=0.0,
            currency="USD",
            sec_type="STK",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="live_ant_sell",
            ib_order_id=60002,
            perm_id=987654999,
            symbol="ANT",
            side="SLD",
            qty=50.0,
            price=90.0,
            time=datetime(2026, 12, 2, 16, 0, 0, tzinfo=timezone.utc),
            account="U00000000",
            commission=0.6,
            realized_pnl=498.9,
            currency="USD",
            sec_type="STK",
        )
    )

    engine.store.merge_flex_nav([(d.isoformat(), n) for d, n in parsed.nav], [])
    engine._apply_flex_trades(parsed.trades)

    # 校验实盘 perm_id 与 order_ref 未被 Flex 覆盖
    rows_by_id = {str(r["exec_id"]): dict(r) for r in engine.store.list_observed_executions()}
    assert rows_by_id["live_sell_1"]["perm_id"] == 987654321
    assert rows_by_id["live_sell_1"]["order_ref"] == "manual_ui"

    from datetime import date as _date
    from ibkr_engine.pnl_reports import build_pnl_report, export_pnl_csv

    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.get("/api/reports/pnl?start=2026-12-01&end=2026-12-02").status_code == 404
    raw_execs = [dict(r) for r in engine.store.list_observed_executions()]
    nav_rows = [(_date.fromisoformat(d), float(n)) for d, n, _ in engine.store.list_daily_nav()]
    pnl = build_pnl_report(
        raw_executions=raw_execs,
        nav_rows=nav_rows,
        flow_rows=[],
        report_map=engine.store.exec_report_map(),
        manual_pairings=engine.store.list_manual_pairings(),
        start_str="2026-12-01",
        end_str="2026-12-02",
    )
    assert pnl["ok"] is True
    # TWR: 105060 / 100000 - 1 = +5.06%
    assert pnl["twr"]["ok"] is True
    assert abs(pnl["twr"]["value"] - 0.0506) < 1e-6
    assert len(pnl["nav_series"]) == 2
    assert pnl["trade_stats"]["win_orders"] == 2
    assert pnl["trade_stats"]["win_rate_pct"] == 100.0
    assert pnl["trade_stats"]["needs_review_count"] == 0  # legacy 无账号开仓已与唯一实盘账号自动连通配对！

    by_sym = {r["symbol"]: r for r in pnl["by_symbol"]}
    assert by_sym["NVDA"]["spread_pnl_total"] == 900.0  # (135 - 120) * 60
    assert by_sym["NVDA"]["open_lot_qty"] == 40.0       # 100 - 60 剩余 40 股未平批次
    assert by_sym["ANT"]["spread_pnl_total"] == 500.0   # (90 - 80) * 50

    # 按代码过滤仅返回 ANT 明细，同时对账与全局配对不受影响
    pnl_ant = build_pnl_report(
        raw_executions=raw_execs,
        nav_rows=nav_rows,
        flow_rows=[],
        report_map=engine.store.exec_report_map(),
        manual_pairings=engine.store.list_manual_pairings(),
        start_str="2026-12-01",
        end_str="2026-12-02",
        symbol_filter="ANT",
    )
    assert pnl_ant["symbol_filter"] == "ANT"
    assert pnl_ant["total_fill_count"] == 1
    assert round(pnl_ant["realized_by_ccy"]["USD"], 2) == 498.9

    # CSV 导出包含配对价差与开仓来源明细
    csv_text = export_pnl_csv(
        raw_executions=raw_execs,
        nav_rows=nav_rows,
        flow_rows=[],
        report_map=engine.store.exec_report_map(),
        manual_pairings=engine.store.list_manual_pairings(),
        start_str="2026-12-01",
        end_str="2026-12-02",
    )
    assert "900.00" in csv_text
    assert "2026-11-25@120×60" in csv_text


def test_ledger_js_renders_all_tabs_and_modals_cleanly():
    """在 Node VM 中加载并运行 ledger.js (v11)，校验 4 页签切换、独立详情页、归属切换与成交明细弹窗无运行期异常。"""
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const staticDir = process.argv[1];

let listeners = {};
const host = {
  innerHTML: "",
  addEventListener: function(t, fn) { listeners[t] = fn; },
  querySelectorAll: function() { return []; },
  querySelector: function() { return null; },
  closest: function() { return { scrollTop: 0 }; },
};
const histPanel = { hidden: false, querySelector: function() { return null; } };

const fakeSubbook = {
  ok: true,
  config: {
    traders: [{ id: "partner", name: "合作" }, { id: "me", name: "我" }],
    default_trader: "partner",
    default_view_trader: "all",
    coop_start_date: "2026-11-27",
    pre_start_trader: "me",
    symbol_defaults: {},
  },
  people: [{ id: "partner", name: "合作", active: true, is_default: true }, { id: "me", name: "我", active: true }],
  owners: [
    { id: "partner", name: "合作", trade_net_pnl_usd: 898.8, dividend_usd: 0, net_pnl_usd: 898.8, unrealized_pnl_usd: 452.34 },
    { id: "me", name: "我", trade_net_pnl_usd: 499, dividend_usd: 0, net_pnl_usd: 497, unrealized_pnl_usd: 0 },
  ],
  default_owner: "partner",
  active_trader: "all",
  start_date: "2026-11-27",
  end_date: "2026-12-02",
  default_start: "2026-11-27",
  cutoff_date: "2026-12-02",
  earliest_date: "2026-11-25",
  account: { net_liquidation_usd: 125000, daily_pnl_usd: 1850 },
  cards: {
    partner: { trader_id: "partner", name: "合作", trade_net_pnl_usd: 898.8, borrow_fee_usd: 0, net_pnl_usd: 898.8, trade_count: 1, win_rate_pct: 100, unrealized_pnl_usd: 452.34 },
    me: { trader_id: "me", name: "我", trade_net_pnl_usd: 499, borrow_fee_usd: -2, net_pnl_usd: 497, trade_count: 1, win_rate_pct: 100, unrealized_pnl_usd: 0 },
    all: { trader_id: "all", name: "合计", trade_net_pnl_usd: 1397.8, borrow_fee_usd: -2, net_pnl_usd: 1395.8, trade_count: 2, win_rate_pct: 100, unrealized_pnl_usd: 452.34 },
  },
  margin_interest: { net_usd: -7 },
  reconcile: { ok: true, has_gap: false, gap_usd: 0 },
  round_trips: [{
    round_trip_id: "2026-12-02|NVDA|STK|long|partner", trade_date: "2026-12-02",
    symbol: "NVDA", name_zh: "英伟达", trader_id: "partner", trader_name: "合作", direction: "long", direction_zh: "多",
    qty: 60, buy_avg_price: 120, sell_avg_price: 135, net_pnl_usd: 898.8, comm_usd: 1.2,
    switch_targets: [{ kind: "exec", id: "e2" }],
    linked_orders: [
      { order_key: "2026-11-27|o1|partner", trade_date: "2026-11-27", time_hkt: "22:30:00", leg_role_zh: "开仓", side: "BOT", side_zh: "买入", qty: 60, avg_price: 120, comm_usd: 1.0, source_kind: "verified", trader_name: "合作", exec_ids: ["e1"] },
      { order_key: "2026-12-02|o2|partner", trade_date: "2026-12-02", time_hkt: "22:40:00", leg_role_zh: "平仓", side: "SLD", side_zh: "卖出", qty: 60, avg_price: 135, comm_usd: 1.2, source_kind: "verified", trader_name: "合作", exec_ids: ["e2"] },
    ],
  }],
  open_lots: [{ lot_key: "MSFT|long|me", symbol: "MSFT", name_zh: "微软", direction_zh: "多", qty: 10, cost_price: 400, market_price: 445.23, market_value_usd: 4452.3, unrealized_pnl_usd: 452.34, unrealized_pct: 11.31, trader_id: "me", trader_name: "我", linked_orders: [] }],
  fills: [{
    order_key: "2026-12-02|o2|partner", trade_date: "2026-12-02", time_hkt: "22:40:00", symbol: "NVDA", name_zh: "英伟达",
    side: "SLD", side_zh: "卖出", qty: 60, avg_price: 135, amount_usd: 8100, comm_usd: 1.2,
    source_kind: "live_pending", reconcile_zh: "待结单", position_status: "closed", position_status_zh: "已平仓",
    trader_id: "partner", trader_name: "合作", exec_ids: ["e2a", "e2b"],
    fills_detail: [
      { exec_id: "e2a", time_hkt: "22:39:00", side_zh: "卖出", qty: 20, price: 134.5, comm_usd: 0.4, broker_rpnl_usd: 290, source_kind: "verified", position_status_zh: "已平仓", trader_name: "合作" },
      { exec_id: "e2b", time_hkt: "22:40:00", side_zh: "卖出", qty: 40, price: 135.25, comm_usd: 0.8, broker_rpnl_usd: 608.8, source_kind: "live_pending", position_status_zh: "已平仓", trader_name: "合作" },
    ],
  }],
  settlements: [],
};

function mockFetch(url) {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(url.indexOf("pnl-time") >= 0 ? { ok: true, time_analytics: { by_session: [], by_hour: [] }, summary: {} } : fakeSubbook) });
}

const ctx = {
  window: {},
  location: { hash: "#returns" },
  localStorage: { getItem: () => null, setItem: () => {} },
  document: {
    readyState: "complete",
    getElementById: (id) => id === "ledger-root" ? host : (id === "history-panel" ? histPanel : null),
    addEventListener: function() {},
    querySelector: function() { return null; },
    querySelectorAll: function() { return []; },
  },
  fetch: mockFetch,
  setTimeout, clearTimeout, Promise, Number, String, Object, Math, Date, JSON, isFinite, encodeURIComponent,
};
ctx.window = ctx;
ctx.globalThis = ctx;

for (const fn of ["desk-core.js", "desk-ui.js", "ledger-schemas.js", "owner-change.js", "ledger-time.js", "ledger-detail.js", "ledger.js"]) {
  vm.runInNewContext(fs.readFileSync(path.join(staticDir, fn), "utf8"), ctx);
}

setTimeout(() => {
  const html0 = host.innerHTML;
  if (!html0.includes("全部归属") || !html0.includes("+1,397.80") || !html0.includes("+452.34") || !html0.includes("英伟达")) {
    console.error("missing v11 topbar/round_trip row", html0.slice(0, 900));
    process.exit(1);
  }
  if (html0.includes("USD") || html0.includes("$") || html0.includes("→")) {
    console.error("unexpected USD/$/arrow in report UI");
    process.exit(1);
  }
  // 1) 点击已实现行进入独立详情页（含归属标签，绝不含「归属人」）
  listeners.click({ target: { closest: (sel) => sel === "[data-lg-rt]" ? { getAttribute: () => "2026-12-02|NVDA|STK|long|partner" } : null }, stopPropagation: () => {} });
  const detHtml = host.innerHTML;
  if (!detHtml.includes("已实现明细") || !detHtml.includes("data-ld-owner") || detHtml.includes("归属人")) {
    console.error("detail subpage check failed", detHtml.slice(0, 900));
    process.exit(1);
  }
  listeners.click({ target: { closest: (sel) => sel === "[data-ld-back]" ? {} : null }, stopPropagation: () => {} });

  // 2) 切到成交明细，校验 待结单 + 已平仓，并弹出 2 行拆单弹窗
  listeners.click({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "fills" } : null }, stopPropagation: () => {} });
  const fillsHtml = host.innerHTML;
  if (!fillsHtml.includes("待结单") || !fillsHtml.includes("已平仓") || fillsHtml.includes("→")) {
    console.error("fills tab check failed", fillsHtml.slice(0, 900));
    process.exit(1);
  }
  listeners.click({ target: { closest: (sel) => sel === "[data-lg-fill]" ? { getAttribute: () => "2026-12-02|o2|partner" } : null }, stopPropagation: () => {} });
  if (!host.innerHTML.includes("共 2 笔") || !host.innerHTML.includes("e2a") || !host.innerHTML.includes("e2b")) {
    console.error("fills modal check failed", host.innerHTML.slice(0, 900));
    process.exit(1);
  }
  process.exit(0);
}, 50);
"""
    proc = subprocess.run([node, "-e", script, str(WEB / "static")], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


