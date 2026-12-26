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
  // 勾选 oS1 (100, me) 再勾选 oB16 (270, partner) -> 归属冲突时必须要求明确选择归属，禁止沿用默认值静默保存
  ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-chk", getAttribute: () => "oS1", checked: true }, { paint: () => {} });
  ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-chk", getAttribute: () => "oB16", checked: true }, { paint: () => {} });
  const htmlBlocked = ctx.LedgerMatching.renderModalHtml(ctx.DeskUI, [{ id: "me", name: "我", active: true }, { id: "partner", name: "合作", active: true }]);
  if (!htmlBlocked.includes("归属冲突") || !htmlBlocked.includes('data-lm-save="1" disabled')) {
    console.error("expected conflict block before explicit owner pick", htmlBlocked.slice(0, 800));
    process.exit(1);
  }
  ctx.LedgerMatching.handleClick({ closest: (s) => s === "[data-lm-save]" ? {} : null, hasAttribute: () => false }, { apiJson, toast: () => {}, paint: () => {}, onSaved: () => {} });
  if (savedBody !== null) {
    console.error("must not save silently when owner conflicts", savedBody);
    process.exit(1);
  }
  // 显式选择归属 me 后解锁保存
  ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-owner", getAttribute: () => null, value: "me" }, { paint: () => {} });
  const html = ctx.LedgerMatching.renderModalHtml(ctx.DeskUI, [{ id: "me", name: "我", active: true }, { id: "partner", name: "合作", active: true }]);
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


def test_independent_flat_cycle_zero_drift_vs_interleaved_recalc(engine):
    """同标的完全独立的已平仓周期在另一周期保存人工匹配后零漂移；交错周期则按剩余 FIFO 预期重算且守恒。"""
    store = engine.store
    # 周期 1（独立已平仓，含券商规费尾差 rpnl=997.55 != 998.00，归属 me）
    store.observe_execution(_mk_exec("I1_B", ts="2026-11-18T14:00:00Z", side="BOT", qty=100, price=100.0, comm=1.0, rpnl=0.0, symbol="INDT", perm_id=601))
    store.observe_execution(_mk_exec("I1_S", ts="2026-11-18T15:00:00Z", side="SLD", qty=100, price=110.0, comm=1.0, rpnl=997.55, symbol="INDT", perm_id=602))
    # 周期 2（独立等量买卖，归属 partner）
    store.observe_execution(_mk_exec("I2_B", ts="2026-11-19T14:00:00Z", side="BOT", qty=50, price=200.0, comm=0.5, rpnl=0.0, symbol="INDT", perm_id=603))
    store.observe_execution(_mk_exec("I2_S", ts="2026-11-19T15:00:00Z", side="SLD", qty=50, price=210.0, comm=0.5, rpnl=499.0, symbol="INDT", perm_id=604))
    # 周期 3（未平仓批次，不受周期 2 人工匹配影响）
    store.observe_execution(_mk_exec("I3_B", ts="2026-11-20T14:00:00Z", side="BOT", qty=100, price=205.0, comm=1.0, rpnl=0.0, symbol="INDT", perm_id=605))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-18' WHERE exec_id IN ('I1_B','I1_S')")
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-19' WHERE exec_id IN ('I2_B','I2_S')")
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-20' WHERE exec_id = 'I3_B'")
    store.assign_ledger_owners([("exec", "I1_B"), ("exec", "I1_S")], "me")
    store.conn.commit()

    raw_broker = getattr(engine.broker, "_inner", getattr(engine.broker, "_broker", engine.broker))
    raw_broker.connect()
    raw_broker.set_positions([
        Position(symbol="INDT", con_id=8801, sec_type="STK", currency="USD", qty=100.0, avg_cost=205.0, market_price=210.0, unrealized_pnl=492.34)
    ])

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "I2_B", "qty": 50}, {"exec_id": "I2_S", "qty": 50}]}).status_code == 200

    sub = client.get("/api/reports/subbook?start=2026-11-18&end=2026-11-20&symbol=INDT&trader=all").json()
    by_dt = {r["trade_date"]: r for r in sub["round_trips"]}
    assert round(by_dt["2026-11-18"]["net_pnl_usd"], 2) == 997.55
    assert round(by_dt["2026-11-18"]["comm_usd"], 2) == 1.00
    assert by_dt["2026-11-18"]["trader_id"] == "me"
    assert round(by_dt["2026-11-19"]["net_pnl_usd"], 2) == 499.00
    assert by_dt["2026-11-19"]["has_manual_match"] is True
    assert round(sub["open_lots"][0]["unrealized_pnl_usd"], 2) == 492.34
    pt = client.get("/api/reports/pnl-time?start=2026-11-18&end=2026-11-20&symbol=INDT&trader=all").json()
    assert round(pt["summary"]["net_pnl_usd"], 2) == 1496.55

    # 交错周期：B1@100 -> B2@110 -> S1@112(rpnl=1200) -> S2@115(rpnl=500)，匹配 (B2, S1) 后 S2 预期重算为 +1500，合计守恒 1700
    store.observe_execution(_mk_exec("X_B1", ts="2026-11-18T14:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="INTL", perm_id=611))
    store.observe_execution(_mk_exec("X_B2", ts="2026-11-18T14:10:00Z", side="BOT", qty=100, price=110.0, rpnl=0.0, symbol="INTL", perm_id=612))
    store.observe_execution(_mk_exec("X_S1", ts="2026-11-18T15:00:00Z", side="SLD", qty=100, price=112.0, rpnl=1200.0, symbol="INTL", perm_id=613))
    store.observe_execution(_mk_exec("X_S2", ts="2026-11-19T15:00:00Z", side="SLD", qty=100, price=115.0, rpnl=500.0, symbol="INTL", perm_id=614))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-18' WHERE exec_id IN ('X_B1','X_B2','X_S1')")
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-19' WHERE exec_id = 'X_S2'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "X_B2", "qty": 100}, {"exec_id": "X_S1", "qty": 100}]}).status_code == 200
    sub_x = client.get("/api/reports/subbook?start=2026-11-18&end=2026-11-19&symbol=INTL&trader=all").json()
    by_x = {r["trade_date"]: r for r in sub_x["round_trips"]}
    assert round(by_x["2026-11-18"]["net_pnl_usd"], 2) == 200.00
    assert round(by_x["2026-11-19"]["net_pnl_usd"], 2) == 1500.00
    assert round(sub_x["cards"]["all"]["trade_net_pnl_usd"], 2) == 1700.00


def test_prehistory_gap_with_prior_buy_then_split_sells_conservation(engine):
    """期初已有 100@50 多仓，期内 B1(100@100)->S1(100@110,rpnl=6000)->S2(100@105,rpnl=500)，配(B1,S1)或(B1,S2)三处均守恒 6500。"""
    store = engine.store
    store.observe_execution(_mk_exec("PG_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="PGB1", perm_id=621))
    store.observe_execution(_mk_exec("PG_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=100, price=110.0, rpnl=6000.0, symbol="PGB1", perm_id=622))
    store.observe_execution(_mk_exec("PG_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=100, price=105.0, rpnl=500.0, symbol="PGB1", perm_id=623))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'PGB1'")
    store.conn.commit()

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 情形 A: 人工匹配 (PG_B1, PG_S1) -> +1000，剩余 PG_S2 承接期初 100@50 -> +5500，合计 6500
    r_a = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "PG_B1", "qty": 100}, {"exec_id": "PG_S1", "qty": 100}]}).json()
    assert r_a["ok"] is True
    sub_a = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=PGB1&trader=all").json()
    bk_a = client.get("/api/bookkeeping/summary?start=2026-11-26&end=2026-11-26&person=all").json()
    pt_a = client.get("/api/reports/pnl-time?start=2026-11-26&end=2026-11-26&symbol=PGB1&trader=all").json()
    assert round(sub_a["cards"]["all"]["trade_net_pnl_usd"], 2) == 6500.00
    assert round(bk_a["general_ledger"]["stocks_realized_usd"], 2) == 6500.00
    assert round(pt_a["summary"]["net_pnl_usd"], 2) == 6500.00
    assert any(r["pairing_flag"] == "pending_reconcile" for r in sub_a["round_trips"])

    # 解除后情形 B: 人工匹配 (PG_B1, PG_S2) -> +500，剩余 PG_S1 承接期初 100@50 -> +6000（绝不误判为开空单！）
    assert client.delete(f"/api/reports/manual-matches/{r_a['match_id']}").status_code == 200
    r_b = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "PG_B1", "qty": 100}, {"exec_id": "PG_S2", "qty": 100}]}).json()
    assert r_b["ok"] is True
    sub_b = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=PGB1&trader=all").json()
    bk_b = client.get("/api/bookkeeping/summary?start=2026-11-26&end=2026-11-26&person=all").json()
    pt_b = client.get("/api/reports/pnl-time?start=2026-11-26&end=2026-11-26&symbol=PGB1&trader=all").json()
    assert round(sub_b["cards"]["all"]["trade_net_pnl_usd"], 2) == 6500.00
    assert round(bk_b["general_ledger"]["stocks_realized_usd"], 2) == 6500.00
    assert round(pt_b["summary"]["net_pnl_usd"], 2) == 6500.00
    assert any(r["pairing_flag"] == "pending_reconcile" for r in sub_b["round_trips"])


def test_pnl_time_no_phantom_close_when_former_close_becomes_open(engine):
    """跨轮次人工匹配使原平仓单在剩余 FIFO 中转为开仓单时，时段分析不得吐出幽灵平仓或重复扣佣。"""
    store = engine.store
    store.observe_execution(_mk_exec("T_B1", ts="2026-11-20T14:00:00Z", side="BOT", qty=100, price=10.0, comm=1.0, rpnl=0.0, symbol="PHT2", perm_id=631))
    store.observe_execution(_mk_exec("T_S1", ts="2026-11-20T15:00:00Z", side="SLD", qty=100, price=12.0, comm=1.0, rpnl=198.0, symbol="PHT2", perm_id=632))
    store.observe_execution(_mk_exec("T_B2", ts="2026-11-20T16:00:00Z", side="BOT", qty=100, price=11.0, comm=1.0, rpnl=0.0, symbol="PHT2", perm_id=633))
    store.observe_execution(_mk_exec("T_S2", ts="2026-11-20T17:00:00Z", side="SLD", qty=100, price=13.0, comm=1.0, rpnl=198.0, symbol="PHT2", perm_id=634))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-20' WHERE symbol = 'PHT2'")
    store.conn.commit()

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "T_B1", "qty": 100}, {"exec_id": "T_S2", "qty": 100}]}).status_code == 200
    sub = client.get("/api/reports/subbook?start=2026-11-20&end=2026-11-20&symbol=PHT2&trader=all").json()
    pt = client.get("/api/reports/pnl-time?start=2026-11-20&end=2026-11-20&symbol=PHT2&trader=all").json()
    assert pt["summary"]["closed_count"] == 2
    assert round(sub["cards"]["all"]["trade_net_pnl_usd"], 2) == 396.00
    assert round(pt["summary"]["net_pnl_usd"], 2) == 396.00


def test_bidirectional_attribution_sync_lossless_unbind_and_partial_linked_qty(engine):
    """全量人工匹配成交在成交明细与已实现/记账间双向改归属实时同步且解绑无损回滚；部分拆单自动行精确显示剩余股数。"""
    store = engine.store
    store.observe_execution(_mk_exec("AT_B", ts="2026-11-21T14:00:00Z", side="BOT", qty=100, price=50.0, rpnl=0.0, symbol="ATTR", perm_id=641))
    store.observe_execution(_mk_exec("AT_S", ts="2026-11-21T15:00:00Z", side="SLD", qty=100, price=55.0, rpnl=500.0, symbol="ATTR", perm_id=642))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-21' WHERE symbol = 'ATTR'")
    store.assign_ledger_owners([("exec", "AT_B"), ("exec", "AT_S")], "me")
    store.conn.commit()

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    saved = client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "AT_B", "qty": 100}, {"exec_id": "AT_S", "qty": 100}]}).json()
    mid = saved["match_id"]

    # 1. 人工匹配设为 partner 后，成交明细实时投影显示 partner 且 switch_targets 指向 manual_match
    sub1 = client.get("/api/reports/subbook?start=2026-11-21&end=2026-11-21&symbol=ATTR&trader=all").json()
    assert all(f["trader_id"] == "partner" for f in sub1["fills"])
    assert all({"kind": "manual_match", "id": mid} in (f.get("switch_targets") or []) for f in sub1["fills"])

    # 2. 通过 exec 改归属为 me（如外部或拆单弹窗），独占人工匹配组同步更新为 me
    assert client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [{"kind": "exec", "id": "AT_B"}], "owner_id": "me"}).status_code == 200
    sub2 = client.get("/api/reports/subbook?start=2026-11-21&end=2026-11-21&symbol=ATTR&trader=all").json()
    assert sub2["round_trips"][0]["trader_id"] == "me"
    assert all(f["trader_id"] == "me" for f in sub2["fills"])

    # 3. 经 manual_match 切回 partner 后再解除匹配，两笔成交无损恢复原 exec 归属 me
    assert client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [{"kind": "manual_match", "id": mid}], "owner_id": "partner"}).status_code == 200
    assert client.delete(f"/api/reports/manual-matches/{mid}").status_code == 200
    sub3 = client.get("/api/reports/subbook?start=2026-11-21&end=2026-11-21&symbol=ATTR&trader=all").json()
    assert all(f["trader_id"] == "me" for f in sub3["fills"])

    # 4. 部分拆单（270 股中 200 入人工、70 留自动）在自动行 linked_orders 精确记录 matched_qty=70
    _seed_sndk_day(store)
    r_sn = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "S1", "qty": 100}, {"exec_id": "S2", "qty": 100}, {"exec_id": "B16", "qty": 200}]}).json()
    assert r_sn["ok"] is True
    sub_sn = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&symbol=SNDK&trader=all").json()
    pt_short = next(r for r in sub_sn["round_trips"] if r["direction"] == "short" and r["trader_id"] == "partner")
    b16_lo = next(lo for lo in pt_short["linked_orders"] if "B16" in (lo.get("exec_ids") or []))
    assert abs(float(b16_lo.get("matched_qty") or 0.0) - 70.0) < 1e-6


def test_correction_first_leg_hkd_save_preview_bk_cache_and_modal_owner_inference(engine):
    """首腿 .01->.02 更正不丢组、HKD 保存预览按汇率折算 USD、记账缓存键不陈旧、弹窗自动对齐已选挂单归属。"""
    store = engine.store
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1. 首腿 .01 -> .02 等量更正后，subbook 与 pnl-time 仍保持人工匹配生效
    store.observe_execution(_mk_exec("C001.01", ts="2026-11-22T14:00:00Z", side="BOT", qty=100, price=50.0, rpnl=0.0, symbol="COR1", perm_id=651))
    store.observe_execution(_mk_exec("C002.01", ts="2026-11-22T15:00:00Z", side="SLD", qty=100, price=54.0, rpnl=400.0, symbol="COR1", perm_id=652))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-22' WHERE symbol = 'COR1'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "C001.01", "qty": 100}, {"exec_id": "C002.01", "qty": 100}]}).status_code == 200
    store.conn.execute("DELETE FROM observed_executions WHERE exec_id = 'C001.01'")
    store.conn.commit()
    store.observe_execution(_mk_exec("C001.02", ts="2026-11-22T14:00:00Z", side="BOT", qty=100, price=51.0, rpnl=0.0, symbol="COR1", perm_id=651))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-22' WHERE exec_id = 'C001.02'")
    store.conn.commit()
    store._exec_method_rev += 1
    store._exec_checked_tc = -1
    sub_c = client.get("/api/reports/subbook?start=2026-11-22&end=2026-11-22&symbol=COR1&trader=all").json()
    assert sub_c["round_trips"][0]["has_manual_match"] is True
    assert sub_c["round_trips"][0]["trader_id"] == "me"
    assert round(sub_c["cards"]["me"]["trade_net_pnl_usd"], 2) == 300.00

    # 2. HKD 保存人工匹配返回的 preview.est_net_pnl_usd 已按 fx=0.128 折算
    store.observe_execution(ObservedExecution(exec_id="HK_B", ib_order_id=661, perm_id=661, symbol="HKP", side="BOT", qty=100, price=80.0, time=datetime(2026, 11, 23, 2, 0, tzinfo=timezone.utc), account="U1***99", commission=10.0, realized_pnl=0.0, currency="HKD", sec_type="STK", multiplier=1.0))
    store.observe_execution(ObservedExecution(exec_id="HK_S", ib_order_id=662, perm_id=662, symbol="HKP", side="SLD", qty=100, price=90.0, time=datetime(2026, 11, 23, 3, 0, tzinfo=timezone.utc), account="U1***99", commission=10.0, realized_pnl=980.0, currency="HKD", sec_type="STK", multiplier=1.0))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-23', fx_rate_to_base = 0.128 WHERE symbol = 'HKP'")
    store.conn.commit()
    r_hk = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "HK_B", "qty": 100}, {"exec_id": "HK_S", "qty": 100}]}).json()
    assert r_hk["ok"] is True
    assert round(r_hk["preview"]["est_net_pnl_usd"], 2) == round((1000.0 - 20.0) * 0.128, 2)

    # 3. 记账缓存键含 executions_stamp，新增平仓成交后立即可见
    bk0 = client.get("/api/bookkeeping/summary?start=2026-11-24&end=2026-11-24&person=all").json()
    assert round(bk0["general_ledger"]["stocks_realized_usd"], 2) == 0.0
    store.observe_execution(_mk_exec("BK_B", ts="2026-11-24T14:00:00Z", side="BOT", qty=10, price=100.0, rpnl=0.0, symbol="BKC", perm_id=671))
    store.observe_execution(_mk_exec("BK_S", ts="2026-11-24T15:00:00Z", side="SLD", qty=10, price=115.0, rpnl=150.0, symbol="BKC", perm_id=672))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-24' WHERE symbol = 'BKC'")
    store.conn.commit()
    bk1 = client.get("/api/bookkeeping/summary?start=2026-11-24&end=2026-11-24&person=all").json()
    assert round(bk1["general_ledger"]["stocks_realized_usd"], 2) == 150.00

    # 4. Node VM 验证 LedgerMatching：冲突或未确认默认归属强制要求明确选择，全显式同归属才自动对齐
    node = shutil.which("node")
    assert node, "node binary required"
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const staticDir = process.argv[1];
const ctx = {
  window: {},
  DeskCore: { esc: (v) => String(v == null ? "" : v), pushEsc: () => {}, popEsc: () => {} },
  isFinite, Number, String, Object, Array, Math, Date, JSON, Promise, encodeURIComponent,
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const fn of ["desk-ui.js", "ledger-matching.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, fn), "utf8"), ctx, { filename: fn });
}
const people = [{ id: "partner", name: "合作", active: true }, { id: "me", name: "我", active: true }];
function runCase(cands, defaultOwner, explicitPick, expectBlocked, expectOwner) {
  return new Promise((resolve, reject) => {
    let savedBody = null;
    const apiJson = (url, opts) => (opts && opts.method === "POST")
      ? ((savedBody = opts.json), Promise.resolve({ ok: true, match_id: "mm_1" }))
      : Promise.resolve({ ok: true, symbol: "TEST", candidates: cands, groups: [] });
    ctx.LedgerMatching.open({
      symbol: "TEST", tradeDate: "2026-11-27", defaultOwner, people,
      ctx: { apiJson, toast: () => {}, paint: () => {}, onSaved: () => {} },
    });
    setTimeout(() => {
      cands.forEach((c) => ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-chk", getAttribute: () => c.order_key, checked: true }, { paint: () => {} }));
      const html0 = ctx.LedgerMatching.renderModalHtml(ctx.DeskUI, people);
      const isDisabled = html0.includes('data-lm-save="1" disabled');
      if (expectBlocked && (!isDisabled || !html0.includes("请选择归属"))) {
        return reject(new Error("expected blocked save & placeholder: " + html0.slice(0, 600)));
      }
      if (!expectBlocked && isDisabled) {
        return reject(new Error("expected enabled save for unanimous explicit owner: " + html0.slice(0, 600)));
      }
      if (expectBlocked) {
        ctx.LedgerMatching.handleClick({ closest: (s) => s === "[data-lm-save]" ? {} : null, hasAttribute: () => false }, { apiJson, toast: () => {}, paint: () => {}, onSaved: () => {} });
        if (savedBody !== null) return reject(new Error("saved silently while blocked"));
        ctx.LedgerMatching.handleChange({ hasAttribute: (k) => k === "data-lm-owner", getAttribute: () => null, value: explicitPick }, { paint: () => {} });
      }
      ctx.LedgerMatching.handleClick({ closest: (s) => s === "[data-lm-save]" ? {} : null, hasAttribute: () => false }, { apiJson, toast: () => {}, paint: () => {}, onSaved: () => {} });
      setTimeout(() => {
        if (!savedBody || savedBody.owner_id !== expectOwner) {
          return reject(new Error("unexpected saved owner: " + JSON.stringify(savedBody)));
        }
        resolve();
      }, 15);
    }, 15);
  });
}
(async () => {
  // 1) 归属冲突 (me vs partner) -> 必须拦截并要求显式选择
  await runCase([
    { order_key: "oB", raw_order_key: "1", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "BOT", qty: 100, avail_qty: 100, avg_price: 10, comm_usd: 0, trader_id: "me", trader_name: "我", is_manual_trader: true, execs: [{ exec_id: "B1", avail_qty: 100 }] },
    { order_key: "oS", raw_order_key: "2", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "SLD", qty: 100, avail_qty: 100, avg_price: 12, comm_usd: 0, trader_id: "partner", trader_name: "合作", is_manual_trader: false, execs: [{ exec_id: "S1", avail_qty: 100 }] },
  ], "partner", "me", true, "me");
  // 2) 未确认默认归属 (均为 is_manual_trader=false) -> 不得沿用默认 partner 静默保存
  await runCase([
    { order_key: "oB2", raw_order_key: "3", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "BOT", qty: 100, avail_qty: 100, avg_price: 10, comm_usd: 0, trader_id: "partner", trader_name: "合作", is_manual_trader: false, execs: [{ exec_id: "B2", avail_qty: 100 }] },
    { order_key: "oS2", raw_order_key: "4", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "SLD", qty: 100, avail_qty: 100, avg_price: 12, comm_usd: 0, trader_id: "partner", trader_name: "合作", is_manual_trader: false, execs: [{ exec_id: "S2", avail_qty: 100 }] },
  ], "partner", "me", true, "me");
  // 3) 两笔均显式指定为 me 且无入口冲突 -> 自动对齐 me 可直接保存
  await runCase([
    { order_key: "oB3", raw_order_key: "5", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "BOT", qty: 100, avail_qty: 100, avg_price: 10, comm_usd: 0, trader_id: "me", trader_name: "我", is_manual_trader: true, execs: [{ exec_id: "B3", avail_qty: 100 }] },
    { order_key: "oS3", raw_order_key: "6", contract_key: "STK:TEST:USD", trade_date: "2026-11-27", side: "SLD", qty: 100, avail_qty: 100, avg_price: 12, comm_usd: 0, trader_id: "me", trader_name: "我", is_manual_trader: true, execs: [{ exec_id: "S3", avail_qty: 100 }] },
  ], "me", "", false, "me");
  console.log("ok");
})().catch((e) => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script, str(STATIC_DIR)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_review_round1_f1_to_f7_prehistory_split_unclosed_reversing_multigroup_and_workbench(engine):
    """覆盖三方评审 Round 1 全部 F1-F7 回归用例。"""
    store = engine.store
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # F1a: 期初多100@50 -> B1(BOT 100@100) -> 单笔跨仓卖出 S_BIG(SLD 200@110, rpnl=7000)，匹配(B1:100, S_BIG:100)后守恒 7000 且无虚假空仓
    store.observe_execution(_mk_exec("F1A_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="F1A", perm_id=701))
    store.observe_execution(_mk_exec("F1A_S", ts="2026-11-26T11:00:00Z", side="SLD", qty=200, price=110.0, rpnl=7000.0, symbol="F1A", perm_id=702))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F1A'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F1A_B1", "qty": 100}, {"exec_id": "F1A_S", "qty": 100}]}).status_code == 200
    sub_f1a = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F1A&trader=all").json()
    assert round(sub_f1a["cards"]["all"]["trade_net_pnl_usd"], 2) == 7000.00
    assert sub_f1a["open_lots"] == []
    assert any(r["pairing_flag"] == "pending_reconcile" for r in sub_f1a["round_trips"])

    # R2-P0-NEW-1: 期初多100@50 -> B1(100@100) -> S(200@110, rpnl=7000) -> 后续真开多 B2(100@120, rpnl=0)，匹配(B1:100, S:100)后守恒 7000 且保留 B2 多仓 100
    store.observe_execution(_mk_exec("R2_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="R2P0", perm_id=741))
    store.observe_execution(_mk_exec("R2_S", ts="2026-11-26T11:00:00Z", side="SLD", qty=200, price=110.0, rpnl=7000.0, symbol="R2P0", perm_id=742))
    store.observe_execution(_mk_exec("R2_B2", ts="2026-11-26T12:00:00Z", side="BOT", qty=100, price=120.0, rpnl=0.0, symbol="R2P0", perm_id=743))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'R2P0'")
    store.conn.commit()
    raw_broker = getattr(engine.broker, "_inner", getattr(engine.broker, "_broker", engine.broker))
    raw_broker.connect()
    raw_broker.set_positions([Position(symbol="R2P0", con_id=8899, sec_type="STK", currency="USD", qty=100.0, avg_cost=120.0, market_price=125.0, unrealized_pnl=500.0)])
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "R2_B1", "qty": 100}, {"exec_id": "R2_S", "qty": 100}]}).status_code == 200
    sub_r2 = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=R2P0&trader=all").json()
    assert round(sub_r2["cards"]["all"]["trade_net_pnl_usd"], 2) == 7000.00
    assert len(sub_r2["open_lots"]) == 1 and abs(sub_r2["open_lots"][0]["qty"] - 100.0) < 1e-6
    assert round(sub_r2["open_lots"][0]["cost_price"], 2) == 120.00
    raw_broker.set_positions([])

    # F1b: 期初多100@50 -> B1(100@100) -> S1(150@110, rpnl=6500) -> S2(50@108, rpnl=400)，匹配(B1:100, S1:100)后守恒 6900
    store.observe_execution(_mk_exec("F1B_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="F1B", perm_id=703))
    store.observe_execution(_mk_exec("F1B_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=150, price=110.0, rpnl=6500.0, symbol="F1B", perm_id=704))
    store.observe_execution(_mk_exec("F1B_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=50, price=108.0, rpnl=400.0, symbol="F1B", perm_id=705))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F1B'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F1B_B1", "qty": 100}, {"exec_id": "F1B_S1", "qty": 100}]}).status_code == 200
    sub_f1b = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F1B&trader=all").json()
    assert round(sub_f1b["cards"]["all"]["trade_net_pnl_usd"], 2) == 6900.00

    # F2: 缺期初开仓的平仓单 S0(100@12, rpnl=200) 直接与后续买入 B1(100@10) 全量配对会导致虚拟期初仓未闭合 -> 400 拒绝
    store.observe_execution(_mk_exec("F2_S0", ts="2026-11-26T10:00:00Z", side="SLD", qty=100, price=12.0, rpnl=200.0, symbol="F2U", perm_id=706))
    store.observe_execution(_mk_exec("F2_B1", ts="2026-11-26T11:00:00Z", side="BOT", qty=100, price=10.0, rpnl=0.0, symbol="F2U", perm_id=707))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F2U'")
    store.conn.commit()
    r_f2 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F2_S0", "qty": 100}, {"exec_id": "F2_B1", "qty": 100}]})
    assert r_f2.status_code == 400 and "期初" in r_f2.json()["error"]

    # F4: 单笔 100 股被同一归属的两个人工组(40+60)全量覆盖，fills_detail 返回 manual_match + 逗号拼接两 match_id，一次改属同步两组合并解绑无损回滚
    store.observe_execution(_mk_exec("F4_B", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=10.0, rpnl=0.0, symbol="F4M", perm_id=708))
    store.observe_execution(_mk_exec("F4_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=40, price=12.0, rpnl=80.0, symbol="F4M", perm_id=709))
    store.observe_execution(_mk_exec("F4_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=60, price=13.0, rpnl=180.0, symbol="F4M", perm_id=710))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F4M'")
    store.assign_ledger_owners([("exec", "F4_B"), ("exec", "F4_S1"), ("exec", "F4_S2")], "me")
    store.conn.commit()
    m1 = client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "F4_B", "qty": 40}, {"exec_id": "F4_S1", "qty": 40}]}).json()["match_id"]
    m2 = client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "F4_B", "qty": 60}, {"exec_id": "F4_S2", "qty": 60}]}).json()["match_id"]
    sub_f4 = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F4M&trader=all").json()
    b_fill = next(f for f in sub_f4["fills"] if "F4_B" in f["exec_ids"])
    fd0 = b_fill["fills_detail"][0]
    assert fd0["target_kind"] == "manual_match" and set(fd0["target_id"].split(",")) == {m1, m2}
    assert client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [{"kind": "manual_match", "id": x} for x in fd0["target_id"].split(",")], "owner_id": "me"}).status_code == 200
    sub_f4_2 = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F4M&trader=all").json()
    assert all(r["trader_id"] == "me" for r in sub_f4_2["round_trips"])

    # F5: 同订单两笔拆单归属不同(首笔默认 partner 已耗尽, 次笔显式 me 仍可配) -> 工作台按归属拆候选且仅次笔标 is_manual_trader=True
    store.observe_execution(_mk_exec("F5_B1", ts="2026-11-27T10:00:00Z", side="BOT", qty=50, price=10.0, symbol="F5W", perm_id=720))
    store.observe_execution(_mk_exec("F5_B2", ts="2026-11-27T10:00:01Z", side="BOT", qty=50, price=10.0, symbol="F5W", perm_id=720))
    store.observe_execution(_mk_exec("F5_S1", ts="2026-11-27T11:00:00Z", side="SLD", qty=50, price=11.0, symbol="F5W", perm_id=721))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-27' WHERE symbol = 'F5W'")
    store.assign_ledger_owners([("exec", "F5_B2")], "me")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "F5_B1", "qty": 50}, {"exec_id": "F5_S1", "qty": 50}]}).status_code == 200
    wb_f5 = client.get("/api/reports/manual-matches?symbol=F5W").json()
    c_me = next(c for c in wb_f5["candidates"] if "F5_B2" in c["exec_ids"])
    c_pt = next(c for c in wb_f5["candidates"] if "F5_B1" in c["exec_ids"])
    assert c_me["trader_id"] == "me" and c_me["is_manual_trader"] is True and abs(c_me["avail_qty"] - 50.0) < 1e-6
    assert c_pt["trader_id"] == "partner" and c_pt["is_manual_trader"] is False and abs(c_pt["avail_qty"]) < 1e-6

    # F6: 小额期初差额 0.50 (< 1.0) 亦触发合并与精准守恒 (1500.50)
    store.observe_execution(_mk_exec("F6S_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="F6SM", perm_id=731))
    store.observe_execution(_mk_exec("F6S_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=100, price=110.0, rpnl=1000.50, symbol="F6SM", perm_id=732))
    store.observe_execution(_mk_exec("F6S_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=100, price=105.0, rpnl=500.00, symbol="F6SM", perm_id=733))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F6SM'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F6S_B1", "qty": 100}, {"exec_id": "F6S_S1", "qty": 100}]}).status_code == 200
    sub_f6s = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F6SM&trader=all").json()
    assert round(sub_f6s["cards"]["all"]["trade_net_pnl_usd"], 2) == 1500.50

    # F3: Node VM 验证反手平仓腿打开拆单弹窗时 leg_target_kind="close_leg" 不被 d.target_kind="exec" 覆盖
    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs"), path = require("path"), vm = require("vm");
const staticDir = process.argv[1];
const ctx = { window: {}, DeskCore: { esc: (v) => String(v == null ? "" : v) } };
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const fn of ["desk-ui.js", "ledger-detail.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, fn), "utf8"), ctx, { filename: fn });
}
const html = ctx.LedgerDetail.renderFillsModal({
  symbol: "REV", side: "SLD", side_zh: "卖出", leg_target_kind: "close_leg",
  leg_trader_id: "me", leg_trader_name: "我", trader_id: "partner", trader_name: "合作",
  fills_detail: [{ exec_id: "E_REV", target_kind: "exec", target_id: "E_REV", trader_id: "partner", trader_name: "合作", qty: 150, price: 12, comm_usd: 1 }]
}, ctx.DeskUI, [{ id: "me", name: "我", active: true }, { id: "partner", name: "合作", active: true }]);
if (!html.includes('data-ld-exec-owner="E_REV" data-ld-exec-kind="close_leg"')) {
  console.error("close_leg overridden!", html);
  process.exit(1);
}
console.log("ok");
"""
    proc = subprocess.run([node, "-e", js, str(STATIC_DIR)], capture_output=True, text=True)
    assert proc.returncode == 0 and "ok" in proc.stdout, proc.stderr or proc.stdout


def test_cache_isolation_across_date_owner_switches_and_csv_exports(engine):
    """连续切换日期与归属筛选时，记账、分账与全部 CSV 导出绝不串缓存且 _SUBBOOK_CACHE 保持不可变。"""
    from ibkr_engine.trader_reports import _SUBBOOK_CACHE

    store = engine.store
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 添加第三成员 p_extra，并在 3 个交易日构造跨归属成交 + 人工匹配 + 记账费用 + 持仓
    p3 = client.post("/api/bookkeeping/people", json={"name": "丙方", "role": "成员"}).json()["person"]["id"]
    rows = [
        ("C1_B", "2026-11-27T14:00:00Z", "BOT", 100, 10.0, 1.0, 0.0, "CA1", 801, "2026-11-27", "me"),
        ("C1_S", "2026-11-27T15:00:00Z", "SLD", 100, 12.0, 1.0, 198.0, "CA1", 802, "2026-11-27", "me"),
        ("C2_B", "2026-11-28T14:00:00Z", "BOT", 50, 20.0, 0.5, 0.0, "CA2", 803, "2026-11-28", "partner"),
        ("C2_S", "2026-11-28T15:00:00Z", "SLD", 50, 26.0, 0.5, 299.0, "CA2", 804, "2026-11-28", "partner"),
        ("C3_B", "2026-11-29T14:00:00Z", "BOT", 40, 30.0, 0.5, 0.0, "CA3", 805, "2026-11-29", p3),
        ("C3_S", "2026-11-29T15:00:00Z", "SLD", 40, 35.0, 0.5, 199.0, "CA3", 806, "2026-11-29", p3),
    ]
    for eid, ts, side, qty, px, comm, rpnl, sym, pid, td, owner in rows:
        store.observe_execution(_mk_exec(eid, ts=ts, side=side, qty=qty, price=px, comm=comm, rpnl=rpnl, symbol=sym, perm_id=pid))
        store.conn.execute("UPDATE observed_executions SET trade_date = ? WHERE exec_id = ?", (td, eid))
        store.assign_ledger_owners([("exec", eid)], owner)
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "C2_B", "qty": 50}, {"exec_id": "C2_S", "qty": 50}]}).status_code == 200
    assert client.post("/api/bookkeeping/entries", json={"entry_date": "2026-11-28", "kind": "expense", "category": "行情订阅", "person_id": "partner", "currency": "USD", "raw_amount": 10.0, "note": "sub"}).status_code == 200

    queries = [
        ("2026-11-27", "2026-11-27", "me", 198.0, "CA1"),
        ("2026-11-28", "2026-11-28", "partner", 299.0, "CA2"),
        ("2026-11-29", "2026-11-29", p3, 199.0, "CA3"),
        ("2026-11-27", "2026-11-29", "all", 696.0, "CA1"),
        ("2026-11-27", "2026-11-27", "partner", 0.0, ""),
        ("2026-11-28", "2026-11-28", "me", 0.0, ""),
        ("2026-11-27", "2026-11-29", "partner", 299.0, "CA2"),
    ]
    for s_d, e_d, who, exp_pnl, exp_sym in queries:
        bk = client.get(f"/api/bookkeeping/summary?start={s_d}&end={e_d}&person={who}").json()
        sub = client.get(f"/api/reports/subbook?start={s_d}&end={e_d}&trader={who}").json()
        assert round(bk["general_ledger"]["stocks_realized_usd"], 2) == exp_pnl
        assert round(sub["cards"][who]["trade_net_pnl_usd"], 2) == exp_pnl
        sub_csv = client.get(f"/api/reports/subbook.csv?start={s_d}&end={e_d}&trader={who}").text
        fills_csv = client.get(f"/api/reports/fills.csv?start={s_d}&end={e_d}&trader={who}").text
        sym_csv = client.get(f"/api/reports/symbols.csv?start={s_d}&end={e_d}&trader={who}").text
        bk_csv = client.get(f"/api/bookkeeping/entries.csv?start={s_d}&end={e_d}&person={who}").text
        if exp_sym:
            assert exp_sym in sub_csv and exp_sym in fills_csv and exp_sym in sym_csv and exp_sym in bk_csv
        else:
            assert "CA1" not in sub_csv and "CA2" not in sub_csv and "CA3" not in sub_csv

    # 校验 _SUBBOOK_CACHE 内 owner_catalog 未被原地追加膨胀
    for sim_val in _SUBBOOK_CACHE.values():
        ids = [o["id"] for o in sim_val["owner_catalog"]]
        assert len(ids) == len(set(ids))


def test_partial_qty_multi_unbind_comm_conservation_unresolvable_gap_f6_boundary_and_f7_modal_vm(engine):
    """覆盖部分拆配/解绑/佣金守恒、欠定期初缺口显式 400 拒绝、F6 0.01 容差边界及 F7 拆单弹窗原地刷新交互回归。"""
    store = engine.store
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1. 多腿不等佣金部分拆配 + 多次解绑 + 净盈亏与总佣金守恒
    store.observe_execution(_mk_exec("PQ_B1", ts="2026-11-27T14:00:00Z", side="BOT", qty=100, price=50.0, comm=3.0, rpnl=0.0, symbol="PQCS", perm_id=811))
    store.observe_execution(_mk_exec("PQ_B2", ts="2026-11-27T14:10:00Z", side="BOT", qty=100, price=54.0, comm=5.0, rpnl=0.0, symbol="PQCS", perm_id=812))
    store.observe_execution(_mk_exec("PQ_S1", ts="2026-11-27T15:00:00Z", side="SLD", qty=150, price=60.0, comm=6.0, rpnl=1300.0 - 3.0 - 2.5 - 6.0, symbol="PQCS", perm_id=813))
    store.observe_execution(_mk_exec("PQ_S2", ts="2026-11-27T16:00:00Z", side="SLD", qty=50, price=58.0, comm=2.0, rpnl=200.0 - 2.5 - 2.0, symbol="PQCS", perm_id=814))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-27' WHERE symbol = 'PQCS'")
    store.conn.commit()
    base_total = round(1500.0 - (3.0 + 5.0 + 6.0 + 2.0), 2)  # 1484.00
    m1 = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "PQ_B2", "qty": 60}, {"exec_id": "PQ_S1", "qty": 60}]}).json()["match_id"]
    m2 = client.post("/api/reports/manual-matches", json={"owner_id": "partner", "legs": [{"exec_id": "PQ_B2", "qty": 40}, {"exec_id": "PQ_S2", "qty": 40}]}).json()["match_id"]
    for step_mid in (None, m1, m2):
        if step_mid:
            assert client.delete(f"/api/reports/manual-matches/{step_mid}").status_code == 200
        s_now = client.get("/api/reports/subbook?start=2026-11-27&end=2026-11-27&symbol=PQCS&trader=all").json()
        b_now = client.get("/api/bookkeeping/summary?start=2026-11-27&end=2026-11-27&person=all").json()
        t_now = client.get("/api/reports/pnl-time?start=2026-11-27&end=2026-11-27&symbol=PQCS&trader=all").json()
        assert round(s_now["cards"]["all"]["trade_net_pnl_usd"], 2) == base_total
        assert round(b_now["general_ledger"]["stocks_realized_usd"], 2) == base_total
        assert round(t_now["summary"]["net_pnl_usd"], 2) == base_total

    # 2. 无法唯一反推成本的欠定期初缺口：期初多60@50 -> B1(100@100) -> S(200@110, 平160+反手空40, rpnl=4600) -> B2(100@120, 平空40+反手多60, rpnl=-400) -> 400 拒绝
    store.observe_execution(_mk_exec("UD_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="UDG", perm_id=821))
    store.observe_execution(_mk_exec("UD_S", ts="2026-11-26T11:00:00Z", side="SLD", qty=200, price=110.0, rpnl=4600.0, symbol="UDG", perm_id=822))
    store.observe_execution(_mk_exec("UD_B2", ts="2026-11-26T12:00:00Z", side="BOT", qty=100, price=120.0, rpnl=-400.0, symbol="UDG", perm_id=823))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'UDG'")
    store.conn.commit()
    r_ud = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "UD_B1", "qty": 100}, {"exec_id": "UD_S", "qty": 100}]})
    assert r_ud.status_code == 400 and "无法唯一核算期初成本" in r_ud.json()["error"]

    # 2b. 缺失后续 rpnl=None 的跨仓期初场景同样 400 拒绝（不得静默算错）
    store.observe_execution(_mk_exec("UN_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="UNG", perm_id=824))
    store.observe_execution(_mk_exec("UN_S", ts="2026-11-26T11:00:00Z", side="SLD", qty=200, price=110.0, rpnl=7000.0, symbol="UNG", perm_id=825))
    store.observe_execution(_mk_exec("UN_B2", ts="2026-11-26T12:00:00Z", side="BOT", qty=100, price=120.0, rpnl=None, symbol="UNG", perm_id=826))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'UNG'")
    store.conn.commit()
    r_un = client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "UN_B1", "qty": 100}, {"exec_id": "UN_S", "qty": 100}]})
    assert r_un.status_code == 400

    # 3. F6: 0.01 容差边界合成回归（差额 0.02 / 0.015 / 0.011 > 0.01 触发合并守恒；亚分 0.004 <= 0.01 不误判）
    for sym_t, diff_v in (("F6B2", 0.02), ("F6B15", 0.015), ("F6B11", 0.011)):
        store.observe_execution(_mk_exec(f"{sym_t}_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol=sym_t, perm_id=831))
        store.observe_execution(_mk_exec(f"{sym_t}_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=100, price=110.0, rpnl=1000.0 + diff_v, symbol=sym_t, perm_id=832))
        store.observe_execution(_mk_exec(f"{sym_t}_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=100, price=105.0, rpnl=500.0, symbol=sym_t, perm_id=833))
        store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = ?", (sym_t,))
        store.conn.commit()
        assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": f"{sym_t}_B1", "qty": 100}, {"exec_id": f"{sym_t}_S1", "qty": 100}]}).status_code == 200
        sub_b = client.get(f"/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol={sym_t}&trader=all").json()
        assert abs(float(sub_b["cards"]["all"]["trade_net_pnl_usd"]) - (1500.0 + diff_v)) < 1e-6

    # 亚分噪声 0.004 <= 0.01：独立前段不与后续缺口段误合并
    store.observe_execution(_mk_exec("F6N_B1", ts="2026-11-26T10:00:00Z", side="BOT", qty=100, price=100.0, rpnl=0.0, symbol="F6NO", perm_id=834))
    store.observe_execution(_mk_exec("F6N_S1", ts="2026-11-26T11:00:00Z", side="SLD", qty=100, price=110.0, rpnl=1000.004, symbol="F6NO", perm_id=835))
    store.observe_execution(_mk_exec("F6N_S2", ts="2026-11-26T12:00:00Z", side="SLD", qty=100, price=105.0, rpnl=500.0, symbol="F6NO", perm_id=836))
    store.conn.execute("UPDATE observed_executions SET trade_date = '2026-11-26' WHERE symbol = 'F6NO'")
    store.conn.commit()
    assert client.post("/api/reports/manual-matches", json={"owner_id": "me", "legs": [{"exec_id": "F6N_B1", "qty": 100}, {"exec_id": "F6N_S1", "qty": 100}]}).status_code == 200
    sub_no = client.get("/api/reports/subbook?start=2026-11-26&end=2026-11-26&symbol=F6NO&trader=all").json()
    assert abs(float(sub_no["cards"]["all"]["trade_net_pnl_usd"]) - 1500.0) < 1e-6

    # 4. F7: Node VM 完整加载 ledger.js + ledger-detail.js，不关闭拆单弹窗改 manual_match 归属后原地刷新标题与下拉
    node = shutil.which("node")
    assert node
    js_f7 = r"""
const fs = require("fs"), path = require("path"), vm = require("vm");
const staticDir = process.argv[1];
const listeners = {};
const host = {
  innerHTML: "",
  addEventListener: (ev, fn) => { listeners[ev] = fn; },
  querySelector: () => null,
};
let curOwner = "partner";
function makeSubData() {
  const nm = curOwner === "me" ? "我" : "合作";
  return {
    ok: true, start_date: "2026-11-27", end_date: "2026-11-27", cutoff_date: "2026-11-27", earliest_date: "2026-11-27",
    default_owner: "partner",
    people: [{ id: "partner", name: "合作", active: true }, { id: "me", name: "我", active: true }],
    owners: [{ id: "partner", name: "合作", trade_net_pnl_usd: 100 }, { id: "me", name: "我", trade_net_pnl_usd: 0 }],
    cards: { all: { trade_net_pnl_usd: 100, unrealized_pnl_usd: 0 } },
    round_trips: [], open_lots: [], by_symbol: [],
    fills: [{
      order_key: "2026-11-27|o1|" + curOwner, raw_order_key: "o1", trade_date: "2026-11-27", time_hkt: "11-27 10:00:00",
      sort_ts: "2026-11-27T14:00:00Z", symbol: "F7T", side: "BOT", side_zh: "买入", qty: 100, avg_price: 10,
      amount_usd: -1000, comm_usd: 1, trader_id: curOwner, trader_name: nm, exec_ids: ["E7_1"],
      switch_targets: [{ kind: "manual_match", id: "mm_f7" }],
      fills_detail: [{ exec_id: "E7_1", time_hkt: "11-27 10:00:00", side_zh: "买入", qty: 100, price: 10, comm_usd: 1, trader_id: curOwner, trader_name: nm, target_kind: "manual_match", target_id: "mm_f7", source_kind: "verified", position_status_zh: "已平仓" }]
    }],
  };
}
const ctx = {
  window: {}, location: { hash: "#returns?tab=fills" },
  document: { readyState: "complete", getElementById: (id) => (id === "ledger-root" ? host : null), querySelector: () => null },
  DeskCore: {
    esc: (v) => String(v == null ? "" : v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"),
    pushEsc: () => {}, popEsc: () => {}, toast: () => {},
    apiJson: (url, opts) => {
      if (url.includes("/api/bookkeeping/entries/batch-owner")) {
        curOwner = opts.json.owner_id;
        return Promise.resolve({ ok: true, updated_count: 1 });
      }
      return Promise.resolve(makeSubData());
    },
  },
  setTimeout, clearTimeout, Promise, Object, Array, Number, String, Math, Date, JSON, encodeURIComponent, isFinite,
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const fn of ["desk-ui.js", "ledger-detail.js", "ledger-matching.js", "ledger.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, fn), "utf8"), ctx, { filename: fn });
}
setTimeout(() => {
  // 点击成交行打开拆单弹窗
  listeners.click({
    target: {
      closest: (s) => s === "[data-lg-fill]" ? { getAttribute: () => "2026-11-27|o1|partner" } : null,
      hasAttribute: () => false,
    },
  });
  if (!host.innerHTML.includes("归属：合作") || !host.innerHTML.includes('data-ld-exec-owner="mm_f7" data-ld-exec-kind="manual_match"')) {
    console.error("initial modal render mismatch", host.innerHTML.slice(0, 600));
    process.exit(1);
  }
  // 在不关闭弹窗的情况下改属为 me
  listeners.change({
    target: {
      hasAttribute: (k) => k === "data-ld-exec-owner",
      getAttribute: (k) => (k === "data-ld-exec-owner" ? "mm_f7" : (k === "data-ld-exec-kind" ? "manual_match" : null)),
      value: "me",
    },
  });
  setTimeout(() => {
    if (!host.innerHTML.includes("归属：我") || !host.innerHTML.includes('value="me" selected')) {
      console.error("modal did not refresh owner in place!", host.innerHTML);
      process.exit(1);
    }
    console.log("ok");
  }, 30);
}, 30);
"""
    proc_f7 = subprocess.run([node, "-e", js_f7, str(STATIC_DIR)], capture_output=True, text=True)
    assert proc_f7.returncode == 0 and "ok" in proc_f7.stdout, proc_f7.stderr or proc_f7.stdout





