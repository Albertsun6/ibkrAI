"""ADR-0033 报告页人工匹配端到端测试：预扣除+剩余 FIFO、SNDK 810 股守恒、未实现盯市守恒、安全边界与前端 VM。"""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app


STATIC_DIR = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def _mk_exec(
    eid: str,
    *,
    ts: str,
    side: str,
    qty: float,
    price: float,
    comm: float = 0.0,
    rpnl: float | None = None,
    symbol: str = "SNDK",
    perm_id: int = 1001,
    account: str = "U1***99",
) -> ObservedExecution:
    return ObservedExecution(
        exec_id=eid,
        ib_order_id=perm_id,
        perm_id=perm_id,
        symbol=symbol,
        side=side,
        qty=qty,
        price=price,
        time=datetime.fromisoformat(ts.replace("Z", "+00:00")),
        account=account,
        commission=comm,
        realized_pnl=rpnl,
        currency="USD",
        sec_type="STK",
        multiplier=1.0,
    )


def _seed_sndk_day(store) -> None:
    """1:1 复刻 2026-11-27 SNDK 810 股实盘成交（「我」早盘空 200 + 「合作」后续买卖与尾盘 270 买平）。"""
    rows = [
        ("S1",  "2026-11-27T02:23:14Z", "SLD", 100, 78.22, 0.63, 101, "me"),
        ("S2",  "2026-11-27T02:52:15Z", "SLD", 100, 79.46, 0.47, 102, "me"),
        ("S3",  "2026-11-27T07:17:47Z", "SLD",  50, 80.00, 0.54, 103, "partner"),
        ("S4",  "2026-11-27T08:06:28Z", "SLD",  50, 79.88, 0.41, 104, "partner"),
        ("B5",  "2026-11-27T09:57:42Z", "BOT", 100, 81.03, 0.37, 105, "partner"),
        ("B6",  "2026-11-27T14:27:50Z", "BOT", 249, 80.80, 0.43, 106, "partner"),
        ("B7",  "2026-11-27T14:27:50Z", "BOT",  51, 80.80, 0.29, 107, "partner"),
        ("S8a", "2026-11-27T15:11:30Z", "SLD", 100, 80.56, 0.40, 108, "partner"),
        ("S8b", "2026-11-27T15:11:30Z", "SLD", 200, 80.56, 0.81, 109, "partner"),
        ("S9",  "2026-11-27T15:43:55Z", "SLD",  20, 83.50, 0.36, 110, "partner"),
        ("B10", "2026-11-27T16:39:29Z", "BOT",  10, 83.46, 0.35, 111, "partner"),
        ("B11", "2026-11-27T16:40:44Z", "BOT",  10, 83.42, 0.35, 112, "partner"),
        ("S12", "2026-11-27T16:46:37Z", "SLD",  20, 83.96, 0.32, 113, "partner"),
        ("B13", "2026-11-27T17:10:01Z", "BOT",  20, 83.28, 0.33, 114, "partner"),
        ("S14", "2026-11-27T17:54:00Z", "SLD",  20, 83.76, 0.36, 115, "partner"),
        ("S15", "2026-11-27T18:01:56Z", "SLD",  50, 85.00, 0.38, 116, "partner"),
        ("B16", "2026-11-27T20:46:04Z", "BOT", 270, 85.17, 1.45, 117, "partner"),
    ]
    for eid, ts, side, qty, px, comm, pid, owner in rows:
        store.observe_execution(_mk_exec(eid, ts=ts, side=side, qty=qty, price=px, comm=comm, perm_id=pid))
        store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-27' WHERE exec_id = ?", (eid,))
        store.assign_ledger_owners([("exec", eid)], owner)
    store.conn.commit()


def test_sndk_manual_match_split_residual_fifo_conservation_and_sync(engine):
    """SNDK 810 股完整算例：拆 270 股平仓单中的 200 股给「我」，剩余自动理顺多空且报告/总账/时段严格守恒。"""
    _seed_sndk_day(engine.store)
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1. 未人工匹配前：合作空 610（卖均 80.57 / 买均 82.94）+ 合作多 100
    sub0 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&trader=all").json()
    rts0 = {(r["direction"], r["trader_id"]): r for r in sub0["round_trips"]}
    assert ("short", "partner") in rts0
    assert abs(rts0[("short", "partner")]["qty"] - 610.0) < 1e-6
    assert round(rts0[("short", "partner")]["open_avg_price"], 2) == 80.57
    assert round(rts0[("short", "partner")]["close_avg_price"], 2) == 82.94
    assert ("long", "partner") in rts0 and abs(rts0[("long", "partner")]["qty"] - 100.0) < 1e-6
    total_pnl_before = round(sub0["cards"]["all"]["trade_net_pnl_usd"], 2)

    # 2. 工作台接口返回全部 17 笔候选挂单
    wb0 = client.get("/api/reports/manual-matches?symbol=SNDK").json()
    assert wb0["ok"] is True
    assert len(wb0["candidates"]) == 17
    assert wb0["groups"] == []

    # 3. 预览并保存人工匹配：S1(100) + S2(100) <-> B16(200/270) 归属 me
    legs = [
        {"exec_id": "S1", "qty": 100},
        {"exec_id": "S2", "qty": 100},
        {"exec_id": "B16", "qty": 200},
    ]
    pv = client.post("/api/reports/manual-matches/preview", json={"owner_id": "me", "legs": legs}).json()
    assert pv["ok"] is True
    assert pv["direction"] == "short"
    assert abs(pv["qty"] - 200.0) < 1e-6

    saved = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": legs}).json()
    assert saved["ok"] is True
    mid = saved["match_id"]

    # 4. 校验已实现裂变理顺为：我空 200、合作空 210、合作多 300，且整户总盈亏分毫不差守恒
    sub1 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&trader=all").json()
    rts1 = {(r["direction"], r["trader_id"]): r for r in sub1["round_trips"]}
    assert abs(rts1[("short", "me")]["qty"] - 200.0) < 1e-6
    assert rts1[("short", "me")]["has_manual_match"] is True
    assert rts1[("short", "me")]["manual_match_ids"] == [mid]
    assert abs(rts1[("short", "partner")]["qty"] - 210.0) < 1e-6
    assert abs(rts1[("long", "partner")]["qty"] - 300.0) < 1e-6

    total_pnl_after = round(sub1["cards"]["all"]["trade_net_pnl_usd"], 2)
    me_pnl = round(sub1["cards"]["me"]["trade_net_pnl_usd"], 2)
    partner_pnl = round(sub1["cards"]["partner"]["trade_net_pnl_usd"], 2)
    assert total_pnl_after == total_pnl_before
    assert round(me_pnl + partner_pnl, 2) == total_pnl_after

    # 5. 校验记账总账与时段分析同步一致
    bk1 = client.get("/api/bookkeeping/summary?start=2026-11-27&end=2026-11-27&person=all").json()
    assert round(bk1["general_ledger"]["stocks_realized_usd"], 2) == total_pnl_after
    pt1 = client.get("/api/reports/pnl-time?start=2026-11-27&end=2026-11-27&trader=all").json()
    assert round(pt1["summary"]["net_pnl_usd"], 2) == total_pnl_after

    # 6. 校验对人工匹配组行内改归属（target_kind=manual_match）仅更新匹配组 200 股，不污染 B16 剩余 70 股
    r_chg = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "manual_match", "id": mid}], "owner_id": "partner"},
    )
    assert r_chg.status_code == 200
    sub2 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&trader=all").json()
    assert round(sub2["cards"]["me"]["trade_net_pnl_usd"], 2) == 0.0
    assert round(sub2["cards"]["partner"]["trade_net_pnl_usd"], 2) == total_pnl_before

    # 7. 解除匹配恢复初始整户 FIFO
    r_del = client.delete(f"/api/reports/manual-matches/{mid}")
    assert r_del.status_code == 200
    sub3 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&trader=all").json()
    rts3 = {(r["direction"], r["trader_id"]): r for r in sub3["round_trips"]}
    assert abs(rts3[("short", "partner")]["qty"] - 610.0) < 1e-6
    assert round(sub3["cards"]["all"]["trade_net_pnl_usd"], 2) == total_pnl_before


def test_unrealized_lot_mtm_conservation_after_manual_match(engine):
    """我早盘空 100 @ 78.22 持仓未动、合作午后空 100 @ 80.00 并买平 @ 81.03，人工匹配后已实现+未实现总额守恒。"""
    store = engine.store
    store.observe_execution(_mk_exec("O_ME", ts="2026-11-27T02:23:14Z", side="SLD", qty=100, price=78.22, comm=0.5, rpnl=0.0, perm_id=201))
    store.observe_execution(_mk_exec("O_PT", ts="2026-11-27T07:17:47Z", side="SLD", qty=100, price=80.00, comm=0.5, rpnl=0.0, perm_id=202))
    store.observe_execution(_mk_exec("C_PT", ts="2026-11-27T09:57:42Z", side="BOT", qty=100, price=81.03, comm=0.5, rpnl=-282.0, perm_id=203))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-27'")
    store.assign_ledger_owners([("exec", "O_ME")], "me")
    store.assign_ledger_owners([("exec", "O_PT"), ("exec", "C_PT")], "partner")
    store.conn.commit()

    # IBKR 实盘剩余空 100 @ 现价 82.00（IBKR FIFO 留的是 80.00 含 0.5 佣金 -> live_unreal = -200.50）
    raw_broker = getattr(engine.broker, "_inner", getattr(engine.broker, "_broker", engine.broker))
    raw_broker.connect()
    raw_broker.set_positions([
        Position(symbol="SNDK", con_id=9991, sec_type="STK", currency="USD", qty=-100.0, avg_cost=80.005, market_price=82.0, unrealized_pnl=-200.50)
    ])

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    res = client.post(
        "/api/reports/manual-matches",
        json={"owner_id": "partner", "legs": [{"exec_id": "O_PT", "qty": 100}, {"exec_id": "C_PT", "qty": 100}]},
    )
    assert res.status_code == 200
    sub = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&trader=all").json()
    # 合作已实现 = (80 - 81.03)*100 - 0.5 - 0.5 = -104.00
    assert round(sub["cards"]["partner"]["trade_net_pnl_usd"], 2) == -104.00
    # 我未实现空 100 成本 78.22 现价 82.00 含开仓佣金 0.50 -> 浮盈 = (78.22 - 82.00)*100 - 0.50 = -378.50
    assert len(sub["open_lots"]) == 1
    assert sub["open_lots"][0]["trader_id"] == "me"
    assert round(sub["open_lots"][0]["cost_price"], 2) == 78.22
    assert round(sub["open_lots"][0]["unrealized_pnl_usd"], 2) == -378.50
    # 整户已实现+未实现 = -104.00 + -378.50 = -482.50 == IBKR(-282.00) + IBKR(-200.50)
    assert round(sub["cards"]["all"]["trade_net_pnl_usd"] + sub["cards"]["all"]["unrealized_pnl_usd"], 2) == -482.50


def test_manual_match_guardrails_conflict_and_node_vm(engine):
    """校验买卖不平、超配、跨合约、旧接口防抢占及前端 ledger-matching.js Node VM 交互零异常。"""
    store = engine.store
    store.observe_execution(_mk_exec("A_B1", ts="2026-11-27T10:00:00Z", side="BOT", qty=100, price=10.0, symbol="AAPL", perm_id=301))
    store.observe_execution(_mk_exec("A_S1", ts="2026-11-27T11:00:00Z", side="SLD", qty=100, price=12.0, symbol="AAPL", perm_id=302))
    store.observe_execution(_mk_exec("M_S1", ts="2026-11-27T11:00:00Z", side="SLD", qty=100, price=20.0, symbol="MSFT", perm_id=303))

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 买卖不平 -> 400
    r1 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "A_B1", "qty": 60}, {"exec_id": "A_S1", "qty": 50}]})
    assert r1.status_code == 400 and "不平衡" in r1.json()["error"]

    # 跨合约 -> 400
    r2 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "A_B1", "qty": 50}, {"exec_id": "M_S1", "qty": 50}]})
    assert r2.status_code == 400 and "跨合约" in r2.json()["error"]

    # 合法保存 60 股后，再匹配 50 股应被余量守卫拒绝
    r3 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "A_B1", "qty": 60}, {"exec_id": "A_S1", "qty": 60}]})
    assert r3.status_code == 200
    r4 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "A_B1", "qty": 50}, {"exec_id": "A_S1", "qty": 50}]})
    assert r4.status_code == 400 and "超过可配余量" in r4.json()["error"]

    # 旧版 /api/reports/pairings/{exec_id} 试图抢占已被锁定的 60 股 -> 400
    r_leg = client.post("/api/reports/pairings/A_S1/preview", json={"allocations": [{"open_exec_id": "A_B1", "qty": 50}]})
    assert r_leg.status_code == 400

    # 清空该标的 -> removed=1
    r_rst = client.post("/api/reports/manual-matches/reset", json={"symbol": "AAPL"})
    assert r_rst.status_code == 200 and r_rst.json()["removed"] == 1

    # Node VM 验证 ledger-matching.js + ledger-detail.js + ledger.js
    node = shutil.which("node")
    assert node, "node binary required"
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const staticDir = process.argv[1];
let escStack = [];
let paintCount = 0;
const ctx = {
  window: {},
  DeskCore: {
    esc: (v) => String(v == null ? "" : v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"),
    pushEsc: (id, fn) => escStack.push({ id, fn }),
    popEsc: (id) => { escStack = escStack.filter((x) => x.id !== id); },
  },
  isFinite, Number, String, Object, Array, Math, Date, JSON, Promise, encodeURIComponent,
};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);
for (const fn of ["desk-ui.js", "ledger-detail.js", "ledger-matching.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, fn), "utf8"), ctx, { filename: fn });
}
const wb = {
  ok: true,
  symbol: "SNDK",
  candidates: [
    { order_key: "oS1", raw_order_key: "101", contract_key: "STK:SNDK:USD", trade_date: "2026-11-27", time_hkt: "11-27 10:23:14", side: "SLD", qty: 100, avail_qty: 100, avg_price: 78.22, comm_usd: 0.63, trader_id: "me", trader_name: "我", execs: [{ exec_id: "S1", avail_qty: 100 }] },
    { order_key: "oB16", raw_order_key: "117", contract_key: "STK:SNDK:USD", trade_date: "2026-11-27", time_hkt: "11-28 04:46:04", side: "BOT", qty: 270, avail_qty: 270, avg_price: 85.17, comm_usd: 1.45, trader_id: "partner", trader_name: "合作", execs: [{ exec_id: "B16", avail_qty: 270 }] },
  ],
  groups: [],
};
let savedBody = null;
const apiJson = (url, opts) => {
  if (opts && opts.method === "POST") { savedBody = opts.json; return Promise.resolve({ ok: true, match_id: "mm_1" }); }
  return Promise.resolve(wb);
};
ctx.LedgerMatching.open({
  symbol: "SNDK", tradeDate: "2026-11-27", defaultOwner: "me",
  people: [{ id: "me", name: "我", active: true }, { id: "partner", name: "合作", active: true }],
  ctx: { apiJson, toast: () => {}, paint: () => { paintCount++; }, onSaved: () => {} },
});
setTimeout(() => {
  // 勾选 oS1 (100) 再勾选 oB16 (270) -> 应自动填入 100 且达到已平衡
  ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-chk", getAttribute: () => "oS1", checked: true }, { paint: () => {} });
  ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-chk", getAttribute: () => "oB16", checked: true }, { paint: () => {} });
  const html = ctx.LedgerMatching.renderModalHtml(ctx.DeskUI, [{ id: "me", name: "我", active: true }]);
  if (!html.includes("已平衡") || html.includes("USD") || html.includes("→") || html.includes("归属人")) {
    console.error("modal html check failed", html.slice(0, 800));
    process.exit(1);
  }
  ctx.LedgerMatching.handleClick({ closest: (s) => s === "[data-lm-save]" ? {} : null, hasAttribute: () => false }, { apiJson, toast: () => {}, paint: () => {}, onSaved: () => {} });
  setTimeout(() => {
    if (!savedBody || savedBody.owner_id !== "me" || savedBody.legs.length !== 2) {
      console.error("unexpected saved payload", savedBody);
      process.exit(1);
    }
    if (escStack.length !== 0) {
      console.error("esc stack not popped after save", escStack);
      process.exit(1);
    }
    console.log("ok");
  }, 15);
}, 15);
"""
    proc = subprocess.run([node, "-e", script, str(STATIC_DIR)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_review_f1_to_f7_cross_round_fx_comm_account_correction_reversing_and_audit(engine, monkeypatch):
    """覆盖三方评审 F1-F7 全部回归：跨轮次非零 rpnl 守恒、双账户隔离、非美元汇率、不同佣金守恒、更正成交迁移、反手 close_leg 隔离与审计事务回滚。"""
    store = engine.store
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # F1: 买100@10 -> 卖100@12(rpnl=200) -> 买100@11 -> 卖100@13(rpnl=200)，将 B1 与 S2 人工匹配 -> 总盈利必须守恒 400（非 500）
    store.observe_execution(_mk_exec("F1_B1", ts="2026-11-20T10:00:00Z", side="BOT", qty=100, price=10.0, comm=0.0, rpnl=0.0, symbol="F1T", perm_id=401))
    store.observe_execution(_mk_exec("F1_S1", ts="2026-11-20T11:00:00Z", side="SLD", qty=100, price=12.0, comm=0.0, rpnl=200.0, symbol="F1T", perm_id=402))
    store.observe_execution(_mk_exec("F1_B2", ts="2026-11-20T12:00:00Z", side="BOT", qty=100, price=11.0, comm=0.0, rpnl=0.0, symbol="F1T", perm_id=403))
    store.observe_execution(_mk_exec("F1_S2", ts="2026-11-20T13:00:00Z", side="SLD", qty=100, price=13.0, comm=0.0, rpnl=200.0, symbol="F1T", perm_id=404))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-20' WHERE symbol = 'F1T'")
    store.conn.commit()
    r_f1 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F1_B1", "qty": 100}, {"exec_id": "F1_S2", "qty": 100}]})
    assert r_f1.status_code == 200
    sub_f1 = client.get("/api/reports/subbook?start=2026-11-20&end=2026-11-20&symbol=F1T&trader=all").json()
    assert round(sub_f1["cards"]["all"]["trade_net_pnl_usd"], 2) == 400.00
    assert sub_f1["open_lots"] == []

    # F2: 双账户同标的隔离（账户 A 建人工匹配，账户 B 仍保持券商原值 rpnl=250.00 不被覆盖）
    store.observe_execution(_mk_exec("F2_AB", ts="2026-11-21T10:00:00Z", side="BOT", qty=100, price=10.0, rpnl=0.0, symbol="F2T", perm_id=411, account="ACCT_A"))
    store.observe_execution(_mk_exec("F2_AS", ts="2026-11-21T11:00:00Z", side="SLD", qty=100, price=12.0, rpnl=200.0, symbol="F2T", perm_id=412, account="ACCT_A"))
    store.observe_execution(_mk_exec("F2_BB", ts="2026-11-21T10:00:00Z", side="BOT", qty=100, price=10.0, rpnl=0.0, symbol="F2T", perm_id=413, account="ACCT_B"))
    store.observe_execution(_mk_exec("F2_BS", ts="2026-11-21T11:00:00Z", side="SLD", qty=100, price=12.0, rpnl=250.0, symbol="F2T", perm_id=414, account="ACCT_B"))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-21' WHERE symbol = 'F2T'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F2_AB", "qty": 100}, {"exec_id": "F2_AS", "qty": 100}]}).status_code == 200
    sub_f2 = client.get("/api/reports/subbook?start=2026-11-21&end=2026-11-21&symbol=F2T&trader=all").json()
    assert round(sub_f2["cards"]["all"]["trade_net_pnl_usd"], 2) == 450.00

    # F3 & F4: 非美元（HKD fx=0.128）+ 不同开仓佣金（1 vs 5 USD）人工匹配后已实现+未实现守恒
    store.observe_execution(ObservedExecution(exec_id="F3_O1", ib_order_id=421, perm_id=421, symbol="HKT", side="BOT", qty=100, price=80.0, time=datetime(2026, 11, 22, 2, 0, tzinfo=timezone.utc), account="U1***99", commission=1.0 / 0.128, realized_pnl=0.0, currency="HKD", sec_type="STK", multiplier=1.0))
    store.observe_execution(ObservedExecution(exec_id="F3_O2", ib_order_id=422, perm_id=422, symbol="HKT", side="BOT", qty=100, price=80.0, time=datetime(2026, 11, 22, 3, 0, tzinfo=timezone.utc), account="U1***99", commission=5.0 / 0.128, realized_pnl=0.0, currency="HKD", sec_type="STK", multiplier=1.0))
    store.observe_execution(ObservedExecution(exec_id="F3_C1", ib_order_id=423, perm_id=423, symbol="HKT", side="SLD", qty=100, price=82.0, time=datetime(2026, 11, 22, 4, 0, tzinfo=timezone.utc), account="U1***99", commission=1.0 / 0.128, realized_pnl=200.0 - 2.0 / 0.128, currency="HKD", sec_type="STK", multiplier=1.0))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-22', fx_rate_to_base = 0.128 WHERE symbol = 'HKT'")
    store.conn.commit()
    raw_broker = getattr(engine.broker, "_inner", getattr(engine.broker, "_broker", engine.broker))
    raw_broker.connect()
    raw_broker.set_positions([Position(symbol="HKT", con_id=9992, sec_type="STK", currency="HKD", qty=100.0, avg_cost=80.0, market_price=82.0, unrealized_pnl=20.60)])
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "F3_O2", "qty": 100}, {"exec_id": "F3_C1", "qty": 100}]}).status_code == 200
    sub_f3 = client.get("/api/reports/subbook?start=2026-11-22&end=2026-11-22&symbol=HKT&trader=all").json()
    # 已实现: 200*0.128 - 5 - 1 = 19.60；未实现: 200*0.128 - 1 = 24.60；合计 44.20 == 原 FIFO (23.60 + 20.60)
    assert round(sub_f3["cards"]["all"]["trade_net_pnl_usd"], 2) == 19.60
    assert round(sub_f3["open_lots"][0]["unrealized_pnl_usd"], 2) == 24.60
    assert round(sub_f3["cards"]["all"]["trade_net_pnl_usd"] + sub_f3["cards"]["all"]["unrealized_pnl_usd"], 2) == 44.20

    # F5: 更正成交 .01 -> .02 且股数缩为 60 后，工作台标 needs_review 且不占有效成交余量
    store.observe_execution(_mk_exec("0001.01", ts="2026-11-23T10:00:00Z", side="BOT", qty=100, price=50.0, symbol="F5T", perm_id=431))
    store.observe_execution(_mk_exec("0002.01", ts="2026-11-23T11:00:00Z", side="SLD", qty=100, price=55.0, symbol="F5T", perm_id=432))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-23' WHERE symbol = 'F5T'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "0001.01", "qty": 100}, {"exec_id": "0002.01", "qty": 100}]}).status_code == 200
    # 模拟券商更正 .01 -> .02 且股数缩为 60（删除旧 .01 并录入更正 .02）
    store.conn.execute("DELETE FROM observed_executions WHERE exec_id = '0001.01'")
    store.conn.commit()
    store.observe_execution(_mk_exec("0001.02", ts="2026-11-23T10:00:00Z", side="BOT", qty=60, price=50.0, symbol="F5T", perm_id=431))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-23' WHERE exec_id = '0001.02'")
    store.conn.commit()
    store._exec_method_rev += 1
    store._exec_checked_tc = -1
    wb_f5 = client.get("/api/reports/manual-matches?symbol=F5T").json()
    assert wb_f5["groups"][0]["effective"] is False
    assert wb_f5["groups"][0]["needs_review"] is True
    c_s = [c for c in wb_f5["candidates"] if c["side"] == "SLD"][0]
    assert abs(c_s["avail_qty"] - 100.0) < 1e-6  # 失效组不得占用其他有效成交可配余量

    # F6: 混合人工平仓(40, partner) + FIFO 平仓(60, me) + 反手开空(50, me) -> 剩余 60 股平仓的 switch_targets 必须为 close_leg
    store.observe_execution(_mk_exec("F6_B1", ts="2026-11-24T10:00:00Z", side="BOT", qty=100, price=10.0, symbol="F6T", perm_id=441))
    store.observe_execution(_mk_exec("F6_S1", ts="2026-11-24T11:00:00Z", side="SLD", qty=150, price=12.0, symbol="F6T", perm_id=442))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-24' WHERE symbol = 'F6T'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "F6_B1", "qty": 40}, {"exec_id": "F6_S1", "qty": 40}]}).status_code == 200
    sub_f6 = client.get("/api/reports/subbook?start=2026-11-24&end=2026-11-24&symbol=F6T&trader=all").json()
    fifo_rt = [r for r in sub_f6["round_trips"] if not r["has_manual_match"]][0]
    assert {"kind": "close_leg", "id": "F6_S1"} in fifo_rt["switch_targets"]

    # F7: 审计写入失败时同事务回滚，不留孤儿匹配组
    store.observe_execution(_mk_exec("F7_B1", ts="2026-11-25T10:00:00Z", side="BOT", qty=10, price=10.0, symbol="F7T", perm_id=451))
    store.observe_execution(_mk_exec("F7_S1", ts="2026-11-25T11:00:00Z", side="SLD", qty=10, price=11.0, symbol="F7T", perm_id=452))
    store.conn.commit()

    def _boom(*_a, **_kw):
        raise RuntimeError("audit write failed")

    monkeypatch.setattr(store, "audit", _boom)
    try:
        client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F7_B1", "qty": 10}, {"exec_id": "F7_S1", "qty": 10}]})
    except RuntimeError:
        pass
    assert store.list_manual_match_groups(symbol="F7T") == []


def test_r2_p0_prehistory_unmatched_close_plus_manual_match_conservation(engine):
    """R2-P0-NEW-1 回归：同合约首笔为缺期初开仓平仓（rpnl=200）且后续完整买卖被人工匹配（+300）时，三处总净盈亏严格守恒 500。"""
    store = engine.store
    store.observe_execution(_mk_exec("PH_S0", ts="2026-11-26T10:00:00Z", side="SLD", qty=100, price=12.0, comm=0.0, rpnl=200.0, symbol="PHT", perm_id=501))
    store.observe_execution(_mk_exec("PH_B1", ts="2026-11-26T11:00:00Z", side="BOT", qty=100, price=10.0, comm=0.0, rpnl=0.0, symbol="PHT", perm_id=502))
    store.observe_execution(_mk_exec("PH_S1", ts="2026-11-26T12:00:00Z", side="SLD", qty=100, price=13.0, comm=0.0, rpnl=300.0, symbol="PHT", perm_id=503))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'PHT'")
    store.conn.commit()

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "PH_B1", "qty": 100}, {"exec_id": "PH_S1", "qty": 100}]}).status_code == 200

    sub = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=PHT&trader=all").json()
    assert round(sub["cards"]["all"]["trade_net_pnl_usd"], 2) == 500.00
    assert any(r["pairing_flag"] == "pending_reconcile" for r in sub["round_trips"])

    bk = client.get("/api/bookkeeping/summary?start=2026-11-26&end=2026-11-26&person=all").json()
    assert round(bk["general_ledger"]["stocks_realized_usd"], 2) == 500.00

    pt = client.get("/api/reports/pnl-time?start=2026-11-26&end=2026-11-26&symbol=PHT&trader=all").json()
    assert round(pt["summary"]["net_pnl_usd"], 2) == 500.00


