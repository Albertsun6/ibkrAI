"""Phase 2 端到端测试：跨日 FIFO 自动买卖配对 + 原子防冲突全局手动改配。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.db import init_db
from ibkr_engine.lot_pairing import compute_lot_pairings, validate_and_preview_manual_pairing
from ibkr_engine.models import ObservedExecution
from ibkr_engine.pnl_reports import build_pnl_report
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app


def _mk_exec(
    eid: str,
    *,
    ts: str,
    side: str,
    qty: float,
    price: float,
    symbol: str = "SPCX",
    sec_type: str = "STK",
    con_id: int = 0,
    contract_desc: str = "",
    multiplier: float = 1.0,
    realized_pnl: float | None = 0.0,
    currency: str = "USD",
    account: str = "U1***99",
    perm_id: int = 1001,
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
        realized_pnl=realized_pnl,
        currency=currency,
        sec_type=sec_type,
        multiplier=multiplier,
    )


def test_spec_acceptance_fifo_manual_overalloc_reset_and_persistence(engine):
    """第三节 + 第五节完整验收样例：100×10 + 100×12，卖 150×15（650 → 550 → 超量拒绝 → 恢复 650）。"""
    store = engine.store
    store.observe_execution(_mk_exec("O1", ts="2026-11-20T10:00:00Z", side="BOT", qty=100, price=10.0, realized_pnl=0.0, perm_id=1))
    store.observe_execution(_mk_exec("O2", ts="2026-11-25T10:00:00Z", side="BOT", qty=100, price=12.0, realized_pnl=0.0, perm_id=2))
    store.observe_execution(_mk_exec("C1", ts="2026-12-02T15:00:00Z", side="SLD", qty=150, price=15.0, realized_pnl=640.0, perm_id=3))

    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1. 退役 /api/reports/pnl 返回 404；底层 build_pnl_report 仍可看到跨区间开仓 O1(11-20) 与 O2(11-25) 的 FIFO 配对
    from ibkr_engine.pnl_reports import build_pnl_report

    assert client.get("/api/reports/pnl?start=2026-12-02&end=2026-12-02").status_code == 404
    pnl_data = build_pnl_report(
        raw_executions=[dict(r) for r in engine.store.list_observed_executions()],
        nav_rows=[],
        flow_rows=[],
        report_map=engine.store.exec_report_map(),
        manual_pairings=engine.store.list_manual_pairings(),
        start_str="2026-12-02",
        end_str="2026-12-02",
    )
    day_fills = pnl_data["days"][0]["orders"][0]["fills"]
    assert len(day_fills) == 1
    p = day_fills[0]["pairing"]
    assert p["spread_pnl_total"] == 650.0
    assert p["has_manual"] is False
    assert [x["open_exec_id"] for x in p["close_pairings"]] == ["O1", "O2"]
    assert [x["qty"] for x in p["close_pairings"]] == [100.0, 50.0]
    assert p["close_pairings"][0]["open_date"] == "2026-11-20"
    assert day_fills[0]["realized_pnl"] == 640.0

    # 2. 预览手动改配：O1 50 股 + O2 100 股 → 价差盈亏 650 → 550，O1 剩余 50，O2 剩余 0
    r_prev = client.post(
        "/api/reports/pairings/C1/preview",
        json={"allocations": [{"open_exec_id": "O1", "qty": 50}, {"open_exec_id": "O2", "qty": 100}]},
    )
    assert r_prev.status_code == 200
    pv = r_prev.json()
    assert pv["before"]["spread_pnl_total"] == 650.0
    assert pv["after"]["spread_pnl_total"] == 550.0
    lots = {x["open_exec_id"]: x for x in pv["lot_changes"]}
    assert lots["O1"]["after_remaining_qty"] == 50.0
    assert lots["O2"]["after_remaining_qty"] == 0.0

    # 3. 保存手动改配
    r_save = client.post(
        "/api/reports/pairings/C1",
        json={"allocations": [{"open_exec_id": "O1", "qty": 50}, {"open_exec_id": "O2", "qty": 100}]},
    )
    assert r_save.status_code == 200
    assert r_save.json()["pairing"]["spread_pnl_total"] == 550.0
    assert r_save.json()["pairing"]["has_manual"] is True

    # 4. 超量改配被拒绝，且保留原手动配对（550）
    r_bad = client.post(
        "/api/reports/pairings/C1",
        json={"allocations": [{"open_exec_id": "O1", "qty": 120}]},
    )
    assert r_bad.status_code == 400
    r_check = client.get("/api/reports/pairings/C1")
    assert r_check.json()["pairing"]["spread_pnl_total"] == 550.0

    # 5. 全局共享：在不同操作报告查看同一笔 C1，看到相同配对；同时选入 O1+C1 不得重复累加配对价差
    r_a = client.post("/api/reports/ops/add", json={"report_name": "张三操作报告", "exec_ids": ["O1", "C1"]}).json()
    r_b = client.post("/api/reports/ops/add", json={"report_name": "李四操作报告", "exec_ids": ["C1"]}).json()
    det_a = client.get(f"/api/reports/ops/{r_a['report_id']}").json()
    det_b = client.get(f"/api/reports/ops/{r_b['report_id']}").json()
    assert det_a["realized_by_ccy"] == {"USD": 640.0}
    assert det_b["realized_by_ccy"] == {"USD": 640.0}
    c1_in_a = [f for o in det_a["orders"] for f in o["fills"] if f["exec_id"] == "C1"][0]
    c1_in_b = [f for o in det_b["orders"] for f in o["fills"] if f["exec_id"] == "C1"][0]
    assert c1_in_a["pairing"]["spread_pnl_total"] == 550.0
    assert c1_in_b["pairing"]["spread_pnl_total"] == 550.0

    # 6. 重启（重新打开同一 SQLite 文件）后，手动配对与操作报告依然存在
    store2 = EngineStore(init_db(engine.cfg.data_dir / "engine.db"))
    assert len(store2.list_manual_pairings()) == 2
    engine.store = store2
    client2 = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client2.get("/api/reports/pairings/C1").json()["pairing"]["spread_pnl_total"] == 550.0

    # 7. 恢复自动 FIFO 配对 → 回到 650
    r_rst = client2.post("/api/reports/pairings/C1/reset")
    assert r_rst.status_code == 200
    assert r_rst.json()["pairing"]["spread_pnl_total"] == 650.0
    assert r_rst.json()["pairing"]["has_manual"] is False


def test_short_reversal_options_isolation_and_missing_open():
    """验证空头平仓、反向开仓拆分、股票/期权合约隔离及乘数、缺期初开仓标「待核对」。"""
    fills = [
        # 空头开仓 100 @ 50 -> 买回 150 @ 40（平 100 空 + 开 50 多）-> 卖 50 @ 45（平 50 多）
        {"exec_id": "S1", "account": "A1", "symbol": "AAPL", "sec_type": "STK", "con_id": 0, "contract_desc": "AAPL",
         "side": "SLD", "side_zh": "卖出", "qty": 100.0, "price": 50.0, "realized_pnl": 0.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-01", "utc_time": "10:00:00", "utc_ts": "2026-11-01T10:00:00+00:00"},
        {"exec_id": "B1", "account": "A1", "symbol": "AAPL", "sec_type": "STK", "con_id": 0, "contract_desc": "AAPL",
         "side": "BOT", "side_zh": "买入", "qty": 150.0, "price": 40.0, "realized_pnl": 990.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-02", "utc_time": "10:00:00", "utc_ts": "2026-11-02T10:00:00+00:00"},
        {"exec_id": "S2", "account": "A1", "symbol": "AAPL", "sec_type": "STK", "con_id": 0, "contract_desc": "AAPL",
         "side": "SLD", "side_zh": "卖出", "qty": 50.0, "price": 45.0, "realized_pnl": 245.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-03", "utc_time": "10:00:00", "utc_ts": "2026-11-03T10:00:00+00:00"},
        # 期权按具体合约 con_id 隔离，乘数 100
        {"exec_id": "OPT_B1", "account": "A1", "symbol": "TSLA", "sec_type": "OPT", "con_id": 101, "contract_desc": "TSLA 260619C400",
         "side": "BOT", "side_zh": "买入", "qty": 2.0, "price": 5.0, "realized_pnl": 0.0, "currency": "USD",
         "multiplier": 100.0, "utc_date": "2026-11-01", "utc_time": "10:00:00", "utc_ts": "2026-11-01T10:00:00+00:00"},
        {"exec_id": "OPT_S1", "account": "A1", "symbol": "TSLA", "sec_type": "OPT", "con_id": 101, "contract_desc": "TSLA 260619C400",
         "side": "SLD", "side_zh": "卖出", "qty": 2.0, "price": 7.5, "realized_pnl": 495.0, "currency": "USD",
         "multiplier": 100.0, "utc_date": "2026-11-05", "utc_time": "10:00:00", "utc_ts": "2026-11-05T10:00:00+00:00"},
        # 另一份期权合约 con_id=102，期初无开仓但有已实现盈亏 -> 待核对
        {"exec_id": "OPT_MISS", "account": "A1", "symbol": "TSLA", "sec_type": "OPT", "con_id": 102, "contract_desc": "TSLA 260619P300",
         "side": "SLD", "side_zh": "卖出", "qty": 1.0, "price": 4.0, "realized_pnl": 120.0, "currency": "USD",
         "multiplier": 100.0, "utc_date": "2026-11-05", "utc_time": "11:00:00", "utc_ts": "2026-11-05T11:00:00+00:00"},
    ]
    res = compute_lot_pairings(fills, [])
    assert res["B1"]["role"] == "split"
    assert res["B1"]["close_qty"] == 100.0
    assert res["B1"]["open_qty"] == 50.0
    assert res["B1"]["spread_pnl_total"] == 1000.0  # (50 - 40) * 100
    assert res["S2"]["spread_pnl_total"] == 250.0   # (45 - 40) * 50
    assert res["OPT_S1"]["spread_pnl_total"] == 500.0  # (7.5 - 5.0) * 2 * 100
    assert res["OPT_MISS"]["needs_review"] is True
    assert res["OPT_MISS"]["unmatched_close_qty"] == 1.0


def test_atomic_anti_conflict_and_guardrails():
    """验证原子防冲突（不能抢走更早自动平仓唯一可用开仓）、禁止更晚开仓与跨账户/跨合约。"""
    fills = [
        {"exec_id": "O1", "account": "A1", "symbol": "NVDA", "sec_type": "STK", "con_id": 0, "contract_desc": "NVDA",
         "side": "BOT", "side_zh": "买入", "qty": 100.0, "price": 100.0, "realized_pnl": 0.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-01", "utc_time": "10:00:00", "utc_ts": "2026-11-01T10:00:00+00:00"},
        {"exec_id": "C1", "account": "A1", "symbol": "NVDA", "sec_type": "STK", "con_id": 0, "contract_desc": "NVDA",
         "side": "SLD", "side_zh": "卖出", "qty": 100.0, "price": 110.0, "realized_pnl": 1000.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-02", "utc_time": "10:00:00", "utc_ts": "2026-11-02T10:00:00+00:00"},
        {"exec_id": "O2", "account": "A1", "symbol": "NVDA", "sec_type": "STK", "con_id": 0, "contract_desc": "NVDA",
         "side": "BOT", "side_zh": "买入", "qty": 100.0, "price": 105.0, "realized_pnl": 0.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-03", "utc_time": "10:00:00", "utc_ts": "2026-11-03T10:00:00+00:00"},
        {"exec_id": "C2", "account": "A1", "symbol": "NVDA", "sec_type": "STK", "con_id": 0, "contract_desc": "NVDA",
         "side": "SLD", "side_zh": "卖出", "qty": 100.0, "price": 120.0, "realized_pnl": 1500.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-04", "utc_time": "10:00:00", "utc_ts": "2026-11-04T10:00:00+00:00"},
        {"exec_id": "OTHER_ACCT", "account": "A2", "symbol": "NVDA", "sec_type": "STK", "con_id": 0, "contract_desc": "NVDA",
         "side": "BOT", "side_zh": "买入", "qty": 100.0, "price": 90.0, "realized_pnl": 0.0, "currency": "USD",
         "multiplier": 1.0, "utc_date": "2026-11-01", "utc_time": "09:00:00", "utc_ts": "2026-11-01T09:00:00+00:00"},
    ]
    # 1. C2 强行抢占 O1 → 会导致更早的 C1 无开仓可配 → 原子拒绝！
    r_conflict = validate_and_preview_manual_pairing(
        fills=fills,
        existing_manual_rules=[],
        close_exec_id="C2",
        proposed_allocations=[{"open_exec_id": "O1", "qty": 100.0}],
    )
    assert r_conflict["ok"] is False
    assert "缺少可用开仓" in r_conflict["error"]

    # 2. C1 试图匹配更晚的 O2 → 拒绝
    r_later = validate_and_preview_manual_pairing(
        fills=fills,
        existing_manual_rules=[],
        close_exec_id="C1",
        proposed_allocations=[{"open_exec_id": "O2", "qty": 100.0}],
    )
    assert r_later["ok"] is False
    assert "更晚" in r_later["error"]

    # 3. 跨账户匹配 → 拒绝
    r_acct = validate_and_preview_manual_pairing(
        fills=fills,
        existing_manual_rules=[],
        close_exec_id="C1",
        proposed_allocations=[{"open_exec_id": "OTHER_ACCT", "qty": 100.0}],
    )
    assert r_acct["ok"] is False
    assert "跨账户" in r_acct["error"]
