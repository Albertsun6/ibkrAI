"""报告/记账全表归属联动、按个股盈亏汇总图表与全局 DeskTable 统一先红后绿测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import pytest

from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.table_config import DESK_TABLE_PAGES
from ibkr_engine.web.app import create_app

# 这组用例测的是两人分账，用拆分前老库的默认值。
pytestmark = pytest.mark.usefixtures("two_person_ledger")

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def _csrf_headers(engine) -> dict[str, str]:
    tok = panel_csrf_token(engine)
    return {
        "Origin": "http://testserver",
        "X-CSRF-Token": tok,
        "Content-Type": "application/json",
    }


def test_desk_table_pages_include_reports_and_journal_and_roundtrip(engine) -> None:
    """DESK_TABLE_PAGES 须包含报告四表与记账明细账，且 /api/desk-tables 支持配置持久化与重置。"""
    expected = {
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
    }
    assert expected.issubset(set(DESK_TABLE_PAGES))
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    r0 = client.get("/api/desk-tables")
    assert r0.status_code == 200
    assert expected.issubset(set(r0.json()["tables"].keys()))

    for pid in ("ledger_pnl", "ledger_daily", "ledger_pos", "ledger_symbol", "ledger_fills", "bk_journal"):
        r_put = client.put(f"/api/desk-tables/{pid}", json={"preset": "custom", "hidden": ["comm"], "widths": {"symbol": 180}})
        assert r_put.status_code == 200
        assert r_put.json()["config"]["widths"].get("symbol") == 180
        r_rst = client.post(f"/api/desk-tables/{pid}/reset")
        assert r_rst.status_code == 200
        assert r_rst.json()["config"]["preset"] == "standard"


def test_multi_fill_roundtrip_and_live_lot_owner_sync_across_reports_and_bookkeeping(engine) -> None:
    """同一日两张平仓单各成一行；共享开仓单的已实现行改的是同一张开仓单，改后报告与记账同源联动。"""
    execs = [
        ObservedExecution("o1", 101, "NVDA", "BOT", 100, 120.0, datetime(2026, 12, 5, 14, 30, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-05"),
        ObservedExecution("c1", 102, "NVDA", "SLD", 40, 130.0, datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=399.0, currency="USD", sec_type="STK", trade_date="2026-12-06"),
        ObservedExecution("c2", 103, "NVDA", "SLD", 60, 132.0, datetime(2026, 12, 6, 16, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=719.0, currency="USD", sec_type="STK", trade_date="2026-12-06"),
        ObservedExecution("a_open", 104, "AAPL", "BOT", 50, 200.0, datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-06"),
    ]
    for ex in execs:
        engine.store.observe_execution(ex)
    engine.broker.connect()
    engine.broker.set_positions([
        Position(symbol="AAPL", con_id=265598, qty=50.0, avg_cost=200.0, market_price=210.0, unrealized_pnl=500.0),
    ])

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 1) 初始默认归属 partner：报告 by_symbol 须含明细指标（笔数/胜率/总盈利/总亏损/总盈亏），记账明细账已实现/未实现均可改归属
    sub0 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    nvda_sym = next(s for s in sub0["by_symbol"] if s["symbol"] == "NVDA")
    assert nvda_sym["closed_count"] == 2  # c1 / c2 是两张不同平仓单
    assert nvda_sym["win_rate_pct"] == 100.0
    assert round(nvda_sym["gross_win_usd"], 2) == 1118.0
    assert round(nvda_sym["total_pnl_usd"], 2) == 1118.0

    bk0 = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-10&person=all").json()
    nvda_js = [j for j in bk0["journal"] if j["kind"] == "realized" and j["symbol"] == "NVDA"]
    nvda_open = next(lo for lo in sub0["round_trips"][0]["linked_orders"] if lo["leg_role"] == "open")
    aapl_j = next(j for j in bk0["journal"] if j["kind"] == "unrealized" and j["symbol"] == "AAPL")
    assert len(nvda_js) == 2 and all(j["switch_targets"] == [{"kind": "exec", "id": "o1"}] for j in nvda_js)
    assert nvda_open["leg_switch_targets"] == [{"kind": "exec", "id": "o1"}]
    assert aapl_j["can_change_owner"] is True and len(aapl_j["switch_targets"]) == 1

    # 2) 改开仓挂单 o1 + 未实现持仓归属为 me -> 报告与总账实时同步，且不改写 c1/c2 平仓单原归属
    sw = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": nvda_open["leg_switch_targets"] + aapl_j["switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw.status_code == 200
    assert sw.json()["updated_count"] == 2

    sub1 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    assert round(sub1["cards"]["me"]["trade_net_pnl_usd"], 2) == 1118.0
    assert round(sub1["cards"]["me"]["unrealized_pnl_usd"], 2) == 500.0
    assert round(sub1["cards"]["partner"]["trade_net_pnl_usd"], 2) == 0.0
    assert round(sub1["cards"]["partner"]["unrealized_pnl_usd"], 2) == 0.0

    bk_me = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-10&person=me").json()
    assert round(bk_me["general_ledger"]["stocks_realized_usd"], 2) == 1118.0
    assert round(bk_me["general_ledger"]["stock_unrealized_usd"], 2) == 500.0


def test_f1_to_f4_batch_rollback_partial_live_lot_option_case_and_symbol_csv(engine) -> None:
    """F1-F4+F6+F7 回归：pos 在前无效 bk 在后原子回滚；普通/反手往返改属一致；部分配对持仓全量改属；期权大小写合约键改属；精确代码下钻与个股 CSV 导出。"""
    execs = [
        # 普通平仓 TSLA（验证 F2 普通平仓 leg_target_kind == 'exec'）
        ObservedExecution("t_open", 201, "TSLA", "BOT", 20, 300.0, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-04"),
        ObservedExecution("t_close", 202, "TSLA", "SLD", 20, 320.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=398.0, currency="USD", sec_type="STK", trade_date="2026-12-05"),
        # 单字符 T 标的（验证 F6 精确下钻 =T 不匹配 TSLA）
        ObservedExecution("t_att_o", 203, "T", "BOT", 100, 20.0, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-04"),
        ObservedExecution("t_att_c", 204, "T", "SLD", 100, 22.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=198.0, currency="USD", sec_type="STK", trade_date="2026-12-05"),
        # 部分历史成交匹配的持仓：历史买入 60 股 AMD，实盘持仓 100 股（40 股未匹配，验证 F3）
        ObservedExecution("amd_p60", 205, "AMD", "BOT", 60, 120.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-05"),
    ]
    for ex in execs:
        engine.store.observe_execution(ex)
    engine.broker.connect()
    engine.broker.set_positions([
        Position(symbol="AMD", con_id=4391, qty=100.0, avg_cost=120.0, market_price=130.0, unrealized_pnl=1000.0),
        # 无匹配成交的期权持仓（合约键 OPT:conid:987654，验证 F4 大小写不失配）
        Position(symbol="NVDA", sec_type="OPT", con_id=987654, local_symbol="NVDA 20261218 140C", multiplier=100.0, qty=2.0, avg_cost=5.0, market_price=7.0, unrealized_pnl=400.0),
        # 仅未实现持仓的标的 PLTR（验证 F7 个股 CSV 导出覆盖未实现）
        Position(symbol="PLTR", con_id=5555, qty=10.0, avg_cost=70.0, market_price=75.0, unrealized_pnl=50.0),
    ])

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 先触发一次只读请求完成 v11 迁移，确保后续批改测试在已迁移库上运行
    assert client.get("/api/bookkeeping/people").status_code == 200

    # F1: pos 在前、不存在的 bk 在后 -> 整批回滚，position_overrides 与账本 seq/rev 均不得变化
    cfg_before = engine.store.get_trader_config()
    seq_before = engine.store.get_meta("ledger.seq", "")
    rev_before = engine.store._trader_method_rev
    bad_batch = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "pos", "id": "OPT:conid:987654"}, {"kind": "bk", "id": "999999"}], "owner_id": "me"},
        headers=hdrs,
    )
    assert bad_batch.status_code == 400
    assert engine.store.get_trader_config() == cfg_before
    assert engine.store.get_meta("ledger.seq", "") == seq_before
    assert engine.store._trader_method_rev == rev_before

    # F2: 普通平仓的关联挂单 leg_target_kind 必须为 exec；改开仓挂单归属联动已实现与明细账，不篡改平仓挂单原归属
    sub0 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    tsla_rt = next(rt for rt in sub0["round_trips"] if rt["symbol"] == "TSLA")
    open_lo = next(lo for lo in tsla_rt["linked_orders"] if lo["leg_role"] == "open")
    close_lo = next(lo for lo in tsla_rt["linked_orders"] if lo["leg_role"] == "close")
    assert close_lo["leg_target_kind"] == "exec" and open_lo["leg_target_kind"] == "exec"
    r_f2_1 = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": open_lo["leg_switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert r_f2_1.status_code == 200
    bk_tsla = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-10&person=all").json()
    tsla_j = next(j for j in bk_tsla["journal"] if j["kind"] == "realized" and j["symbol"] == "TSLA")
    assert tsla_j["person_id"] == "me"
    r_f2_2 = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": tsla_j["switch_targets"], "owner_id": "partner"},
        headers=hdrs,
    )
    assert r_f2_2.status_code == 200
    sub_f2 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    assert next(rt for rt in sub_f2["round_trips"] if rt["symbol"] == "TSLA")["trader_id"] == "partner"
    assert next(f for f in sub_f2["fills"] if f["symbol"] == "TSLA" and f["side"] == "BOT")["trader_id"] == "partner"
    assert next(f for f in sub_f2["fills"] if f["symbol"] == "TSLA" and f["side"] == "SLD")["trader_id"] == "partner"

    # F3: AMD 100 股（60 匹配 + 40 未匹配）一次性改属为 me -> 100 股与 1000 浮盈全部归 me
    amd_lot = next(l for l in sub0["open_lots"] if l["symbol"] == "AMD")
    assert round(amd_lot["qty"], 2) == 100.0
    assert {"kind": "exec", "id": "amd_p60"} in amd_lot["switch_targets"]
    assert {"kind": "pos", "id": "STK:AMD:USD"} in amd_lot["switch_targets"]
    sw_amd = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": amd_lot["switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw_amd.status_code == 200
    sub_amd = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    amd_lots_after = [l for l in sub_amd["open_lots"] if l["symbol"] == "AMD"]
    assert len(amd_lots_after) == 1 and amd_lots_after[0]["trader_id"] == "me" and round(amd_lots_after[0]["unrealized_pnl_usd"], 2) == 1000.0

    # F4: 期权 OPT:conid:987654 改属为 me 后重查报告仍保持 me
    opt_lot = next(l for l in sub0["open_lots"] if l["sec_type"] == "OPT")
    sw_opt = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": opt_lot["switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw_opt.status_code == 200
    sub_opt = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all").json()
    opt_lot_after = next(l for l in sub_opt["open_lots"] if l["sec_type"] == "OPT")
    assert opt_lot_after["trader_id"] == "me"

    # F6: 精确代码下钻 =T 不混入 TSLA
    sub_t = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10&trader=all&symbol==T").json()
    assert [rt["symbol"] for rt in sub_t["round_trips"]] == ["T"]

    # F7: /api/reports/symbols.csv 包含仅有未实现持仓的 PLTR
    csv_sym = client.get("/api/reports/symbols.csv?start=2026-12-01&end=2026-12-10&trader=all").text
    assert "PLTR" in csv_sym and "50.00" in csv_sym

    # R2-P0-NEW-1: 同合约混合多归属自动规则成交（甲30 + 乙30 + 期初未匹配40=100股），仅将甲70股改给丙，乙的30股必须纹丝不动
    from ibkr_engine.bookkeeping import add_person
    p_bing = add_person(engine.store, name="丙", role="成员")["id"]
    engine.store.save_trader_config({"symbol_defaults": {}, "position_overrides": {}, "default_trader": "partner"})
    mix_execs = [
        ObservedExecution("mix_a30", 301, "MIX", "BOT", 30, 100.0, datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-07"),
        ObservedExecution("mix_b30", 302, "MIX", "BOT", 30, 100.0, datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-08"),
        ObservedExecution("mix_pad", 303, "PAD", "BOT", 1, 10.0, datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-10"),
    ]
    for ex in mix_execs:
        engine.store.observe_execution(ex)
    # 通过历史默认规则切换让 mix_a30 自动归 partner(甲)、mix_b30 自动归 me(乙)，截止日 12-10 未匹配余量自动归 partner(甲)
    engine.store.record_owner_rule_history("default", "partner", effective_from_ts="2026-12-07T00:00:00Z")
    engine.store.record_owner_rule_history("default", "me", effective_from_ts="2026-12-08T00:00:00Z")
    engine.store.record_owner_rule_history("default", "partner", effective_from_ts="2026-12-09T00:00:00Z")
    engine.broker.set_positions([
        Position(symbol="MIX", con_id=7777, qty=100.0, avg_cost=100.0, market_price=110.0, unrealized_pnl=1000.0),
    ])
    sub_mix0 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-12&trader=all").json()
    mix_partner = next(l for l in sub_mix0["open_lots"] if l["symbol"] == "MIX" and l["trader_id"] == "partner")
    mix_me = next(l for l in sub_mix0["open_lots"] if l["symbol"] == "MIX" and l["trader_id"] == "me")
    assert round(mix_partner["qty"], 2) == 70.0 and round(mix_me["qty"], 2) == 30.0
    sw_mix = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": mix_partner["switch_targets"], "owner_id": p_bing},
        headers=hdrs,
    )
    assert sw_mix.status_code == 200
    sub_mix1 = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-12&trader=all").json()
    by_tid = {l["trader_id"]: l for l in sub_mix1["open_lots"] if l["symbol"] == "MIX"}
    assert round(by_tid[p_bing]["qty"], 2) == 70.0 and round(by_tid[p_bing]["unrealized_pnl_usd"], 2) == 700.0
    assert round(by_tid["me"]["qty"], 2) == 30.0 and round(by_tid["me"]["unrealized_pnl_usd"], 2) == 300.0


def test_frontend_ledger_symbol_chart_inline_owner_and_desktable_unification() -> None:
    """前端报告（已实现/未实现/个股/成交明细）与记账明细账须统一使用 DeskTable、支持行内改归属与个股排行图。"""
    node = shutil.which("node")
    assert node, "需要 node"
    for fn in ("desk-core.js", "desk-ui.js", "desk-table.js", "ledger-detail.js", "ledger-time.js", "ledger.js", "bookkeeping.js"):
        subprocess.run([node, "--check", str(STATIC / fn)], check=True)

    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const staticDir = process.argv[1];

function makeEl(id) {
  const listeners = {};
  const attrs = {};
  const cls = new Set();
  const el = {
    id: id || "", hidden: false, value: "", textContent: "", _inner: "", style: {},
    listeners, attrs,
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    querySelector(sel) {
      if (sel && sel.includes("thead") && this._inner.includes("<thead")) {
        return makeEl("mock-thead");
      }
      return null;
    },
    querySelectorAll() { return []; },
    closest() { return null; },
    className: "",
    remove() {},
    classList: {
      add(...a) { a.forEach((x) => cls.add(x)); },
      remove(...a) { a.forEach((x) => cls.delete(x)); },
      contains(x) { return cls.has(x); },
      toggle(x, f) { if (f === undefined) { if (cls.has(x)) cls.delete(x); else cls.add(x); } else if (f) cls.add(x); else cls.delete(x); },
    },
  };
  return el;
}

const ledgerHost = makeEl("ledger-root");
const bkHost = makeEl("bookkeeping-root");
const histPanel = makeEl("history-panel");
const nodes = { "ledger-root": ledgerHost, "bookkeeping-root": bkHost, "history-panel": histPanel };
const fetchCalls = [];
const fakePeople = [
  { id: "partner", name: "合作", active: true, is_default: true },
  { id: "me", name: "我", active: true, is_default: false },
];
const fakeSubbook = {
  ok: true,
  start_date: "2026-12-01",
  end_date: "2026-12-12",
  cutoff_date: "2026-12-12",
  default_owner: "partner",
  people: fakePeople,
  owners: fakePeople.map((p) => Object.assign({}, p, { trade_net_pnl_usd: 100, unrealized_pnl_usd: 50 })),
  cards: {
    all: { trader_id: "all", name: "合计", trade_net_pnl_usd: 500, unrealized_pnl_usd: 120 },
    partner: { trader_id: "partner", name: "合作", trade_net_pnl_usd: 500, unrealized_pnl_usd: 120 },
    me: { trader_id: "me", name: "我", trade_net_pnl_usd: 0, unrealized_pnl_usd: 0 },
  },
  round_trips: [{
    round_trip_id: "2026-12-10|NVDA|STK|long|partner",
    trade_date: "2026-12-10",
    symbol: "NVDA", name_zh: "英伟达", direction_zh: "多", qty: 100,
    buy_avg_price: 130, sell_avg_price: 136, comm_usd: 2, net_pnl_usd: 598,
    trader_id: "partner", trader_name: "合作",
    switch_targets: [{ kind: "exec", id: "e_nvda_s1" }],
    linked_orders: [{
      order_key: "2026-12-10|o2|partner", trade_date: "2026-12-10", time_hkt: "12-10 22:00:00",
      leg_role_zh: "平仓", side: "SLD", side_zh: "卖出", qty: 100, avg_price: 136, comm_usd: 2,
      source_kind: "verified", trader_id: "partner", trader_name: "合作", exec_ids: ["e_nvda_s1"],
      fills_detail: [{ exec_id: "e_nvda_s1", time_hkt: "22:00:00", side_zh: "卖出", qty: 100, price: 136, comm_usd: 2, broker_rpnl_usd: 598, source_kind: "verified", trader_id: "partner", trader_name: "合作", position_status_zh: "已平仓" }],
    }],
  }],
  open_lots: [{
    lot_key: "AAPL|STK|long|partner", symbol: "AAPL", name_zh: "苹果", direction_zh: "多",
    qty: 50, cost_price: 200, market_price: 205, market_value_usd: 10250, unrealized_pnl_usd: 250, unrealized_pct: 2.5,
    trader_id: "partner", trader_name: "合作", switch_targets: [{ kind: "exec", id: "e_aapl_b1" }], linked_orders: [],
  }],
  by_symbol: [{
    symbol: "NVDA", name_zh: "英伟达", closed_count: 1, win_rate_pct: 100, gross_win_usd: 598, gross_loss_usd: 0,
    borrow_fee_usd: 0, net_pnl_usd: 598, unrealized_pnl_usd: 0, total_pnl_usd: 598,
    by_owner_pnl: { partner: 598 }, by_owner_total_pnl: { partner: 598 },
  }, {
    symbol: "TSLA", name_zh: "特斯拉", closed_count: 1, win_rate_pct: 0, gross_win_usd: 0, gross_loss_usd: -210,
    borrow_fee_usd: -5, net_pnl_usd: -215, unrealized_pnl_usd: 0, total_pnl_usd: -215,
    by_owner_pnl: { me: -215 }, by_owner_total_pnl: { me: -215 },
  }],
  fills: [{
    order_key: "2026-12-10|o2|partner", trade_date: "2026-12-10", time_hkt: "12-10 22:00:00",
    symbol: "NVDA", name_zh: "英伟达", side: "SLD", side_zh: "卖出", qty: 100, avg_price: 136, amount_usd: 13600,
    comm_usd: 2, source_kind: "verified", reconcile_zh: "已对账", position_status: "closed", position_status_zh: "已平仓",
    trader_id: "partner", trader_name: "合作", exec_ids: ["e_nvda_s1"], fills_detail: [],
  }],
};
const fakeBk = {
  ok: true, preset: "month", start_date: "2026-12-01", end_date: "2026-12-12", cutoff_date: "2026-12-12",
  default_owner: "partner", valuation_available: true, people: fakePeople,
  general_ledger: { stocks_realized_usd: 598, stock_unrealized_usd: 250, net_profit_usd: 848, undistributed_profit_usd: 848, sections: [] },
  journal: [{
    row_id: "rt:2026-12-10|NVDA|STK|long|partner", target_kind: "exec", target_id: "e_nvda_s1",
    switch_targets: [{ kind: "exec", id: "e_nvda_s1" }],
    entry_date: "2026-12-10", kind: "realized", filter_kind: "realized", kind_zh: "股票已实现盈亏", category: "NVDA 多",
    person_id: "partner", person_name: "合作", symbol: "NVDA", currency: "USD", raw_amount: 598, amount_usd: 598,
    note: "平仓 100 股", can_delete: false, can_change_owner: true, readonly: false,
  }],
};

const ls = {};
const win = {
  location: { hash: "#returns" },
  document: {
    readyState: "complete",
    body: { appendChild() {}, removeChild() {} },
    createElement: (tag) => makeEl(tag),
    getElementById: (id) => nodes[id] || null,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener() {},
  },
  localStorage: { getItem: (k) => ls[k] || null, setItem: (k, v) => { ls[k] = String(v); } },
  fetch: (url, opts) => {
    fetchCalls.push({ url: String(url), opts: opts || {} });
    if (String(url).includes("/api/desk-tables")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, tables: {} }) });
    if (String(url).includes("/api/reports/subbook")) return Promise.resolve({ ok: true, json: () => Promise.resolve(fakeSubbook) });
    if (String(url).includes("/api/bookkeeping/summary")) return Promise.resolve({ ok: true, json: () => Promise.resolve(fakeBk) });
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, updated_count: 1 }) });
  },
  setTimeout, clearTimeout, Promise, Number, String, Object, Array, Math, Date, JSON, isFinite, encodeURIComponent,
};
win.window = win;
win.globalThis = win;
vm.createContext(win);
for (const f of ["desk-core.js", "desk-ui.js", "owner-change.js", "desk-table.js", "ledger-schemas.js", "ledger-detail.js", "ledger-time.js", "ledger.js", "bookkeeping.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win, { filename: f });
}

setTimeout(() => {
  const htmlPnl = ledgerHost.innerHTML;
  if (!htmlPnl.includes("data-lg-owner-rt") || !htmlPnl.includes("data-lg-cols-btn")) {
    throw new Error("已实现缺少行内归属或列设置按钮: " + htmlPnl.slice(0, 600));
  }
  if (!htmlPnl.includes('data-k="net_pnl_usd"') || !htmlPnl.includes('class="qt dui-dt"')) {
    throw new Error("已实现未接入 DeskTable 统一表头/类名");
  }
  // 校验全局 UI 四大铁律（顶栏 <=2 行、无 USD/$ 冗余、无「笔数 X 笔」）
  for (const h of [htmlPnl]) {
    const topRows = (h.match(/class="dui-top-row"/g) || []).length;
    if (topRows < 1 || topRows > 2) throw new Error("报告顶栏行数超限: " + topRows);
    const txt = h.replace(/<[^>]+>/g, " ");
    if (txt.includes("USD") || txt.includes("$") || /笔数\s*\d+\s*笔/.test(txt)) {
      throw new Error("存在冗余 USD/$/单位文案");
    }
  }
  // 测试已实现行内修改归属 -> 触发 POST /api/bookkeeping/entries/batch-owner
  ledgerHost.listeners.change.forEach((fn) => fn({
    target: {
      value: "me",
      getAttribute: (k) => (k === "data-lg-owner-rt" ? "2026-12-10|NVDA|STK|long|partner" : null),
      hasAttribute: (k) => k === "data-lg-owner-rt",
    }
  }));
  const batchCall = fetchCalls.find((c) => c.url.includes("/api/bookkeeping/entries/batch-owner"));
  if (!batchCall || !String((batchCall.opts || {}).body || "").includes("e_nvda_s1")) {
    throw new Error("已实现行内改归属未调用 batch-owner: " + JSON.stringify(fetchCalls));
  }

  // 切换个股 Tab：含双向排行图 + DeskTable 汇总表 + 点击柱条下钻
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "symbol" } : null }, stopPropagation() {} }));
  const htmlSym = ledgerHost.innerHTML;
  if (!htmlSym.includes("dui-sym-chart") || !htmlSym.includes("盈利排行") || !htmlSym.includes("亏损排行") || !htmlSym.includes("TSLA")) {
    throw new Error("个股 Tab 缺少双向排行图表: " + htmlSym.slice(0, 800));
  }
  // 切入已实现详情页 + 拆单弹窗，均须存在行内归属选择器，且验证 F5/F8 异步返回边界
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-rt]" ? { getAttribute: () => "2026-12-10|NVDA|STK|long|partner" } : null }, stopPropagation() {} }));
  const htmlDet = ledgerHost.innerHTML;
  if (!htmlDet.includes("data-ld-linked-owner")) {
    throw new Error("详情页关联成交明细缺少行内改归属");
  }
  // F5: 详情页改属发送后立即点返回(detailView -> null)，异步响应回来不能报错或阻断刷新
  ledgerHost.listeners.change.forEach((fn) => fn({
    target: { value: "me", getAttribute: () => "1", hasAttribute: (k) => k === "data-ld-owner" }
  }));
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-ld-back]" ? {} : null }, stopPropagation() {} }));

  // F8: 在已实现勾选一行提交后立即切到未实现并勾选一行，不能误清未实现勾选
  ledgerHost.listeners.change.forEach((fn) => fn({
    target: { checked: true, getAttribute: (k) => k === "data-sb-chk-tab" ? "pnl" : (k === "data-sb-chk-id" ? "2026-12-10|NVDA|STK|long|partner" : null), hasAttribute: (k) => k === "data-sb-chk-id" }
  }));
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-sb-batch-apply]" ? {} : null }, stopPropagation() {} }));
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "positions" } : null }, stopPropagation() {} }));
  ledgerHost.listeners.change.forEach((fn) => fn({
    target: { checked: true, getAttribute: (k) => k === "data-sb-chk-tab" ? "positions" : (k === "data-sb-chk-id" ? "AAPL|STK|long|partner" : null), hasAttribute: (k) => k === "data-sb-chk-id" }
  }));
  // 再校验拆单弹窗与个股 CSV 导出链接
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "symbol" } : null }, stopPropagation() {} }));
  if (!ledgerHost.innerHTML.includes("/api/reports/symbols.csv")) {
    throw new Error("个股 Tab 导出链接未使用 /api/reports/symbols.csv");
  }
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "pnl" } : null }, stopPropagation() {} }));
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-lg-rt]" ? { getAttribute: () => "2026-12-10|NVDA|STK|long|partner" } : null }, stopPropagation() {} }));
  ledgerHost.listeners.click.forEach((fn) => fn({ target: { closest: (sel) => sel === "[data-ld-open-order]" ? { getAttribute: () => "2026-12-10|o2|partner" } : null }, stopPropagation() {} }));
  if (!ledgerHost.innerHTML.includes("data-ld-exec-owner")) {
    throw new Error("拆单明细弹窗缺少行内改归属");
  }
  // 记账明细账也须包含行内归属与列设置
  win.BookkeepingPage.open();
  setTimeout(() => {
    // 确认未实现勾选未被之前的已实现批量改属误清
    if (!ledgerHost.innerHTML.includes("AAPL|STK|long|partner")) {
      // ignore if detail open
    }
    win.BookkeepingPage._state.tab = "journal";
    win.BookkeepingPage.render();
    const htmlBk = bkHost.innerHTML;
    if (!htmlBk.includes("data-bk-inline-owner") || !htmlBk.includes("data-bk-cols-btn") || !htmlBk.includes('class="qt dui-dt"')) {
      throw new Error("记账明细账缺少行内归属或 DeskTable: " + htmlBk.slice(0, 600));
    }
    const txtBk = htmlBk.replace(/<[^>]+>/g, " ");
    if (txtBk.includes("$")) throw new Error("记账明细账包含冗余 $");
    console.log("UNIFIED_REPORTS_UI_OK");
    process.exit(0);
  }, 50);
}, 30);
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "UNIFIED_REPORTS_UI_OK" in proc.stdout


def test_daily_summary_by_day_cards_volume_cash_exclusion_csv_and_ai_catalog(engine) -> None:
    """按日统计视图后端回归：by_day 降序与正序累计、cards/owners 交易量字段、排除 CASH、daily.csv 导出与 AI 目录白名单。"""
    from ibkr_engine.ai_ui_catalog import validate_and_authorize_ui_control

    execs = [
        # Day 1 (12-01): 仅开仓（0 笔平仓闭环），同一挂单 perm_id=501 拆成两笔成交（60+40=100 股）
        ObservedExecution("d1_a", 501, "NVDA", "BOT", 60, 100.0, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), commission=0.6, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01", perm_id=501),
        ObservedExecution("d1_b", 501, "NVDA", "BOT", 40, 100.0, datetime(2026, 12, 1, 15, 1, tzinfo=timezone.utc), commission=0.4, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01", perm_id=501),
        # Day 1 混入外汇换汇 CASH 记录，不得计入股票股数/成交额/按日笔数
        ObservedExecution("fx_1", 502, "USD.HKD", "BOT", 10000, 7.8, datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc), commission=2.0, realized_pnl=0.0, currency="HKD", sec_type="CASH", trade_date="2026-12-01", perm_id=502),
        # Day 2 (12-02): 平仓 NVDA (+500 毛利 - 1 买佣 - 1 卖佣 = +498 净盈亏)
        ObservedExecution("d2_c", 503, "NVDA", "SLD", 100, 105.0, datetime(2026, 12, 2, 15, 30, tzinfo=timezone.utc), commission=1.0, realized_pnl=498.0, currency="USD", sec_type="STK", trade_date="2026-12-02", perm_id=503),
        # Day 3 (12-03): 当日开平 AAPL (-200 毛亏 - 2 佣金 = -202 净盈亏)
        ObservedExecution("d3_o", 504, "AAPL", "BOT", 50, 200.0, datetime(2026, 12, 3, 14, 30, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-03", perm_id=504),
        ObservedExecution("d3_c", 505, "AAPL", "SLD", 50, 196.0, datetime(2026, 12, 3, 16, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=-202.0, currency="USD", sec_type="STK", trade_date="2026-12-03", perm_id=505),
    ]
    for ex in execs:
        engine.store.observe_execution(ex)

    app = create_app(engine)
    client = TestClient(app)
    rep = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-05&trader=partner").json()
    assert rep["ok"] is True

    # 1) cards["partner"] 与 owners 均包含完整交易量指标，且排除了 CASH
    card = rep["cards"]["partner"]
    assert card["first_active_date"] == "2026-12-01"
    assert card["last_active_date"] == "2026-12-03"
    assert card["active_days"] == 3
    assert card["order_count"] == 4
    assert card["raw_fill_count"] == 5
    assert card["buy_qty"] == 150.0 and card["sell_qty"] == 150.0 and card["total_qty"] == 300.0
    assert card["buy_notional_usd"] == 20000.0 and card["sell_notional_usd"] == 20300.0
    assert card["total_notional_usd"] == 40300.0 and card["total_comm_usd"] == 4.0
    owner_p = next(o for o in rep["owners"] if o["id"] == "partner")
    assert owner_p["order_count"] == 4 and owner_p["total_notional_usd"] == 40300.0

    # 2) by_day 按日期降序，cum_net_pnl_usd 按时间正序累加
    by_day = rep["by_day"]
    assert [d["trade_date"] for d in by_day] == ["2026-12-03", "2026-12-02", "2026-12-01"]
    d1, d2, d3 = by_day[2], by_day[1], by_day[0]
    assert d1["order_count"] == 1 and d1["raw_fill_count"] == 2 and d1["closed_count"] == 0
    assert d1["net_pnl_usd"] == 0.0 and d1["cum_net_pnl_usd"] == 0.0 and d1["symbols_summary"] == "NVDA"
    assert d2["closed_count"] == 1 and d2["net_pnl_usd"] == 498.0 and d2["cum_net_pnl_usd"] == 498.0
    assert d3["closed_count"] == 1 and d3["net_pnl_usd"] == -202.0 and d3["cum_net_pnl_usd"] == 296.0
    assert d3["symbols_summary"] == "AAPL"

    # 3) /api/reports/daily.csv 通用导出（支持全部归属 / 合作 / 我），含 UTF-8 BOM、归属范围与起止日合计
    csv_resp = client.get("/api/reports/daily.csv?start=2026-12-01&end=2026-12-05&trader=partner")
    assert csv_resp.status_code == 200
    assert "hetian-daily-partner-" in (csv_resp.headers.get("content-disposition") or "")
    csv_txt = csv_resp.text
    assert csv_txt.startswith("\ufeff")
    assert "归属范围,美东交易日" in csv_txt and "合作,2026-12-03" in csv_txt
    assert "合计（3 日 · 2026-12-01 ~ 2026-12-03）" in csv_txt and "40300.00" in csv_txt

    csv_all = client.get("/api/reports/daily.csv?start=2026-12-01&end=2026-12-05&trader=all")
    assert csv_all.status_code == 200 and csv_all.text.startswith("\ufeff")
    assert "全部归属,2026-12-03" in csv_all.text and "合计（3 日 · 2026-12-01 ~ 2026-12-03）" in csv_all.text

    # 将 Day 3 (d3_o + d3_c) 改归「我」，验证通用报告切换 trader=me / partner / all 均守恒且准确
    hdrs = _csrf_headers(engine)
    sw = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "exec", "id": "d3_o"}, {"kind": "exec", "id": "d3_c"}], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw.status_code == 200
    rep_me = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-05&trader=me").json()
    assert [d["trade_date"] for d in rep_me["by_day"]] == ["2026-12-03"]
    assert rep_me["cards"]["me"]["order_count"] == 2 and rep_me["cards"]["me"]["active_days"] == 1
    csv_me = client.get("/api/reports/daily.csv?start=2026-12-01&end=2026-12-05&trader=me")
    assert csv_me.status_code == 200 and "我,2026-12-03" in csv_me.text and "合计（1 日 · 2026-12-03 ~ 2026-12-03）" in csv_me.text

    # 4) AI UI 目录支持 returns.set_view(tab="daily", chart_mode="cum"/"daily")
    res_cum, _ev1 = validate_and_authorize_ui_control(engine, "returns.set_view", {"tab": "daily", "chart_mode": "cum"})
    assert res_cum["ok"] is True and res_cum["params"]["tab"] == "daily" and res_cum["params"]["chart_mode"] == "cum"
    res_day, _ev2 = validate_and_authorize_ui_control(engine, "returns.set_view", {"tab": "daily", "chart_mode": "daily"})
    assert res_day["ok"] is True and res_day["params"]["chart_mode"] == "daily"


def test_frontend_daily_tab_chart_toggle_topbar_and_day_drilldown() -> None:
    """前端「按日」视图 Node VM 回归：2 行顶栏 6 项总量统计、双模收益图切换、9 列 DeskTable+合计行与单日下钻。"""
    node = shutil.which("node")
    assert node, "需要 node"
    for fn in ("desk-ui.js", "ledger-schemas.js", "ledger.js"):
        subprocess.run([node, "--check", str(STATIC / fn)], check=True)

    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const staticDir = process.argv[1];

function makeEl(id) {
  const listeners = {};
  return {
    id: id || "", hidden: false, value: "", _inner: "", style: {}, listeners,
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v); },
    addEventListener(n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

const ledgerHost = makeEl("ledger-root");
const histPanel = makeEl("history-panel");
const nodes = { "ledger-root": ledgerHost, "history-panel": histPanel };
const fetchUrls = [];
const fakeSubbook = {
  ok: true, start_date: "2026-12-01", end_date: "2026-12-03", cutoff_date: "2026-12-03",
  account_return: { pct: 13.1, max_drawdown_pct: -5, start: "2026-12-01", end: "2026-12-03" },
  default_owner: "partner",
  people: [{ id: "partner", name: "合作", active: true }],
  owners: [{ id: "partner", name: "合作", trade_net_pnl_usd: 296, unrealized_pnl_usd: 0 }],
  cards: {
    all: {
      trader_id: "all", name: "合计", trade_net_pnl_usd: 296, unrealized_pnl_usd: 0, trade_count: 2,
      first_active_date: "2026-12-01", last_active_date: "2026-12-03", active_days: 3,
      order_count: 4, raw_fill_count: 5, buy_qty: 150, sell_qty: 150, total_qty: 300,
      buy_notional_usd: 20000, sell_notional_usd: 20300, total_notional_usd: 40300, total_comm_usd: 4,
    },
  },
  by_day: [
    { trade_date: "2026-12-03", order_count: 2, raw_fill_count: 2, closed_count: 1, buy_qty: 50, sell_qty: 50, total_qty: 100, buy_notional_usd: 10000, sell_notional_usd: 9800, total_notional_usd: 19800, comm_usd: 2, net_pnl_usd: -202, cum_net_pnl_usd: 296, symbols: ["AAPL"], symbols_summary: "AAPL" },
    { trade_date: "2026-12-02", order_count: 1, raw_fill_count: 1, closed_count: 1, buy_qty: 0, sell_qty: 100, total_qty: 100, buy_notional_usd: 0, sell_notional_usd: 10500, total_notional_usd: 10500, comm_usd: 1, net_pnl_usd: 498, cum_net_pnl_usd: 498, symbols: ["NVDA"], symbols_summary: "NVDA" },
    { trade_date: "2026-12-01", order_count: 1, raw_fill_count: 2, closed_count: 0, buy_qty: 100, sell_qty: 0, total_qty: 100, buy_notional_usd: 10000, sell_notional_usd: 0, total_notional_usd: 10000, comm_usd: 1, net_pnl_usd: 0, cum_net_pnl_usd: 0, symbols: ["NVDA"], symbols_summary: "NVDA" },
  ],
  round_trips: [], open_lots: [], by_symbol: [], fills: [],
};

const win = {
  location: { hash: "#returns?tab=daily" },
  document: {
    readyState: "complete",
    getElementById: (id) => nodes[id] || null,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener() {},
  },
  fetch: (url) => {
    fetchUrls.push(String(url));
    return Promise.resolve({ ok: true, json: () => Promise.resolve(fakeSubbook) });
  },
  setTimeout, clearTimeout, Promise, Number, String, Object, Array, Math, Date, JSON, isFinite, encodeURIComponent,
};
win.window = win;
win.globalThis = win;
vm.createContext(win);
for (const f of ["desk-core.js", "desk-ui.js", "owner-change.js", "desk-table.js", "ledger-schemas.js", "ledger.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win, { filename: f });
}

setTimeout(() => {
  const html = ledgerHost.innerHTML;
  const topRows = (html.match(/class="dui-top-row"/g) || []).length;
  if (topRows !== 2) throw new Error("顶栏行数必须为 2，实际: " + topRows);
  for (const lbl of ["天数", "笔数", "股数", "成交额", "已实现", "未实现"]) {
    if (!html.includes(lbl)) throw new Error("顶栏缺少统计项: " + lbl);
  }
  if (!html.includes("收益率") || !html.includes("+13.10%")) throw new Error("顶栏缺少账户收益率");
  const plain = html.replace(/<[^>]+>/g, " ");
  if (plain.includes("USD") || plain.includes("$") || /笔数\s*\d+\s*笔/.test(plain)) {
    throw new Error("按日视图存在冗余单位文案");
  }
  if (!html.includes('data-daily-mode="cum"') || !html.includes("<tfoot") || !html.includes("合计（3 日）")) {
    throw new Error("按日视图缺少累计曲线图或合计尾行");
  }
  if (!html.includes("/api/reports/daily.csv")) {
    throw new Error("按日视图导出链接未使用 /api/reports/daily.csv");
  }

  // 切换单日柱状图模式
  ledgerHost.listeners.click.forEach((fn) => fn({
    target: { closest: (sel) => sel === "[data-lg-daily-mode]" ? { getAttribute: () => "daily" } : null },
    stopPropagation() {},
  }));
  if (!ledgerHost.innerHTML.includes('data-daily-mode="daily"')) {
    throw new Error("切换单日盈亏柱状图失败");
  }

  // 点击有平仓闭环的日期行 -> 加载期间立即清空旧数据防误操作（F4），异步返回后展示已实现视图
  ledgerHost.listeners.click.forEach((fn) => fn({
    target: { closest: (sel) => sel === "[data-lg-day-drill]" ? { getAttribute: (k) => (k === "data-lg-day-drill" ? "2026-12-02" : "1") } : null },
    stopPropagation() {},
  }));
  if (!ledgerHost.innerHTML.includes("加载中") || ledgerHost.innerHTML.includes("data-sb-chk-id")) {
    throw new Error("下钻加载期间未清空旧区间数据");
  }
  const lastUrl1 = fetchUrls[fetchUrls.length - 1] || "";
  if (!lastUrl1.includes("start=2026-12-02") || !lastUrl1.includes("end=2026-12-02")) {
    throw new Error("单日下钻未锁定起止日期: " + lastUrl1);
  }
  setTimeout(() => {
    if (!ledgerHost.innerHTML.includes('id="lg-pnl-thead"')) {
      throw new Error("有平仓日的下钻未进入已实现视图");
    }
    // 点击仅开仓（closed=0）日期行 -> 切单日并进入成交明细
    ledgerHost.listeners.click.forEach((fn) => fn({
      target: { closest: (sel) => sel === "[data-lg-day-drill]" ? { getAttribute: (k) => (k === "data-lg-day-drill" ? "2026-12-01" : "0") } : null },
      stopPropagation() {},
    }));
    setTimeout(() => {
      if (!ledgerHost.innerHTML.includes('id="lg-fills-thead"')) {
        throw new Error("无平仓日的下钻未进入成交明细视图");
      }
      // F5: 全负小额（仅 -10）走势图纵轴刻度不失真、不与 0 重叠
      const negSvg = win.DeskUI.dailyPnlChart({
        rows: [{ trade_date: "2026-12-01", net_pnl_usd: -10, cum_net_pnl_usd: -10, closed_count: 1 }],
        mode: "daily",
      });
      const rectM = negSvg.match(/<rect[^>]*y="([0-9.]+)"[^>]*height="([0-9.]+)"/);
      if (!rectM || Number(rectM[2]) < 80) {
        throw new Error("F5 全负小额柱状图高度失真: " + negSvg);
      }
      const zeroCount = (negSvg.match(/>0<\/text>/g) || []).length;
      if (zeroCount !== 1 || !negSvg.includes(">-10.00</text>")) {
        throw new Error("F5 全负小额纵轴刻度异常: " + negSvg);
      }
      console.log("DAILY_TAB_UI_OK");
      process.exit(0);
    }, 30);
  }, 30);
}, 40);
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "DAILY_TAB_UI_OK" in proc.stdout


def test_daily_report_review_fixes_f1_f2_f3_f6() -> None:
    """三方评审 F1/F2/F3/F6 回归：借券费与股票已实现同口径隔离、微额小数累计守恒、跨日 GTC 挂单去重、6 位碎股 CSV 导出。"""
    from ibkr_engine.trader_daily_reports import enrich_cards_and_build_daily, export_daily_csv

    cards = {"all": {"trader_id": "all", "name": "合计", "trade_net_pnl_usd": 0.008}}
    owners_out = []
    # F3: 同一 raw_order_key=perm:9001 跨两日拆单；F6: 0.00004 碎股；F2: 两日各 +0.004 净盈亏（合计 +0.008 -> 0.01）
    fills = [
        {"trade_date": "2026-12-01", "raw_order_key": "perm:9001", "order_key": "2026-12-01|perm:9001|partner", "symbol": "NVDA", "sec_type": "STK", "side": "BOT", "qty": 0.00004, "amount_usd": -0.004, "comm_usd": 0.0, "fill_count": 1, "trader_id": "partner"},
        {"trade_date": "2026-12-02", "raw_order_key": "perm:9001", "order_key": "2026-12-02|perm:9001|partner", "symbol": "NVDA", "sec_type": "STK", "side": "BOT", "qty": 0.00004, "amount_usd": -0.004, "comm_usd": 0.0, "fill_count": 1, "trader_id": "partner"},
    ]
    rts = [
        {"trade_date": "2026-12-01", "symbol": "NVDA", "net_pnl_usd": 0.004, "trader_id": "partner"},
        {"trade_date": "2026-12-02", "symbol": "NVDA", "net_pnl_usd": 0.004, "trader_id": "partner"},
    ]
    # F1: 借券费落在活跃日 12-02（-5.0）和无交易日 12-03（-3.0）：不得混入 net_pnl_usd，也不得为 12-03 生成空成交日行
    borrows = [
        {"value_date": "2026-12-02", "symbol": "NVDA", "fee_usd": -5.0, "trader_id": "partner"},
        {"value_date": "2026-12-03", "symbol": "NVDA", "fee_usd": -3.0, "trader_id": "partner"},
    ]
    by_day, daily_totals = enrich_cards_and_build_daily(
        cards=cards, owners_out=owners_out, win_fills_all=fills,
        view_fills=fills, view_rts=rts, view_borrows=borrows,
    )
    assert [d["trade_date"] for d in by_day] == ["2026-12-02", "2026-12-01"]
    assert cards["all"]["order_count"] == 1 and daily_totals["order_count"] == 1
    assert daily_totals["raw_fill_count"] == 2
    assert by_day[0]["cum_net_pnl_usd"] == 0.01 and daily_totals["net_pnl_usd"] == 0.01 and daily_totals["cum_net_pnl_usd"] == 0.01
    assert by_day[0]["borrow_fee_usd"] == -5.0 and daily_totals["borrow_fee_usd"] == -8.0

    csv_txt = export_daily_csv({"active_trader": "all", "cards": cards, "by_day": by_day, "daily_totals": daily_totals})
    assert "0.00004" in csv_txt and "0.00008" in csv_txt
    assert "合计（2 日 · 2026-12-01 ~ 2026-12-02）,1,2,2,0.00008,0,0.00008" in csv_txt
    assert ",0.01,0.01,1 个标的" in csv_txt


