"""ADR-0007 全维度门禁测试：AI 既有挂单改撤预览（方案 A · 仅限引擎自建单）。"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import ai_actions, ai_router, ai_tier0, ai_tools_core, mcp_readonly
from ibkr_engine import order_action_preview as oap
from ibkr_engine.constants import DraftState
from ibkr_engine.models import Draft, ObservedOrder, OrderIntent, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.order_ticket import ticket_confirmation_error
from ibkr_engine.trading import order_checks, submit as submit_mod
from ibkr_engine.trading.bracket import make_record, save_record
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"
STATIC = SRC / "web" / "static"
NOW = datetime(2026, 10, 3, 16, 0, tzinfo=timezone.utc)


class _FakeGateway:
    def __init__(self, *, fail_cancel_ids: set[int] | None = None):
        self.calls: list = []
        self.what_if_result = {"margin": "初始 +10", "warnings": [], "reject": ""}
        self._next_id = 92000
        self._fail_cancel_ids = set(fail_cancel_ids or set())
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _place(self, order_id, contract, order):
        self.calls.append(("place", int(order_id), contract, order))

    def _cancel(self, order_id, manual=""):
        oid = int(order_id)
        if oid in self._fail_cancel_ids:
            raise RuntimeError(f"gateway rejected cancel {oid}")
        self.calls.append(("cancel", oid, manual))


def _arm(engine, fake, *, enabled: bool = True, fail_cancel_ids: set[int] | None = None) -> _FakeGateway:
    gw = _FakeGateway(fail_cancel_ids=fail_cancel_ids)
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=enabled)
    fake.set_readonly(confirmed=False)
    engine.start()
    return gw


def _make_single_order(
    engine,
    fake,
    *,
    draft_id: str = "d_stk_1",
    ib_order_id: int = 701,
    perm_id: int = 5001,
    symbol: str = "AAPL",
    side: str = "BUY",
    qty: float = 10,
    order_type: str = "LMT",
    limit_price: float = 188.0,
    stop_price: float | None = None,
    filled: float = 0.0,
    state: DraftState = DraftState.SUBMITTED,
    source: str = "ticket",
    sec_type: str = "STK",
    extra_overrides: dict | None = None,
) -> Draft:
    extra = {
        "source": source,
        "from_order_page": source == "ticket",
        "tif": "DAY",
        "sec_type": sec_type,
        "quote": {"last": 190.0},
    }
    if stop_price is not None:
        extra["stop_price"] = stop_price
    if extra_overrides:
        extra.update(extra_overrides)
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key=f"k_{draft_id}",
            strategy_id="s1",
            rule_id="r1",
            symbol=symbol,
            con_id=265598,
            side=side,
            qty=qty,
            order_type=order_type,
            limit_price=limit_price,
            reason="test",
            target_qty=qty,
            current_qty=0.0,
            notional_usd=qty * limit_price,
            example=False,
        )
    )
    engine.store.set_extra(draft.id, extra)
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(draft.id, DraftState.SUBMITTED, "submitted", ib_order_id=ib_order_id)
    if state != DraftState.SUBMITTED:
        engine.store.transition(draft.id, state, "update", ib_order_id=ib_order_id, filled_qty=filled)
    draft = engine.store.get_draft(draft.id)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=ib_order_id,
            perm_id=perm_id,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=draft.id,
            symbol=symbol,
            con_id=265598,
            sec_type=sec_type,
            side=side,
            qty=qty,
            filled=filled,
            remaining=qty - filled,
            limit_price=limit_price,
            aux_price=stop_price,
            order_type=order_type,
            tif="DAY",
            status="Submitted",
        )
    )
    return draft


def _make_bracket_draft(
    engine,
    fake,
    *,
    draft_id: str = "d_brk_1",
    parent_id: int = 801,
    tp_id: int = 802,
    sl_id: int = 803,
    parent_filled: bool = False,
    oca_only: bool = False,
    missing_sl_def: bool = False,
) -> Draft:
    legs = [
        {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 10, "limit_price": 210.0, "notional_usd": 2100.0},
    ]
    if not missing_sl_def:
        legs.append(
            {
                "role": "stop",
                "side": "SELL",
                "order_type": "STP LMT",
                "qty": 10,
                "stop_price": 175.0,
                "limit_price": 174.0,
                "notional_usd": 1740.0,
            }
        )
    if not oca_only:
        legs.insert(0, {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 10, "limit_price": 190.0})

    extra = {
        "source": "ticket",
        "from_order_page": True,
        "tif": "DAY",
        "sec_type": "STK",
        "quote": {"last": 190.0},
        "bracket": True,
        "oca_pair": oca_only,
        "oca_group": "OCA_TEST_1",
        "child_order_ids": [tp_id, sl_id],
        "legs": legs,
        "bracket_ids": {
            "parent": {"order_id": 0 if oca_only else parent_id, "status": "Filled" if parent_filled else "Submitted"},
            "take_profit": {"order_id": tp_id, "status": "PreSubmitted"},
            "stop_loss": {"order_id": sl_id, "status": "PreSubmitted"},
        },
    }
    state = DraftState.FILLED if parent_filled else DraftState.SUBMITTED
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key=f"k_{draft_id}",
            strategy_id="s1",
            rule_id="r1",
            symbol="AAPL",
            con_id=265598,
            side="SELL" if oca_only else "BUY",
            qty=10,
            order_type="OCA" if oca_only else "LMT",
            limit_price=190.0,
            reason="bracket",
            target_qty=10,
            current_qty=0.0,
            notional_usd=1900.0,
            example=False,
        )
    )
    engine.store.set_extra(draft.id, extra)
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(draft.id, DraftState.SUBMITTED, "submitted", ib_order_id=(tp_id if oca_only else parent_id))
    if state != DraftState.SUBMITTED:
        engine.store.transition(draft.id, state, "filled", ib_order_id=(tp_id if oca_only else parent_id), filled_qty=10.0)
    draft = engine.store.get_draft(draft.id)
    rec = make_record(0 if oca_only else parent_id, tp_id, sl_id)
    rec["parent"]["status"] = "Filled" if parent_filled else ("" if oca_only else "Submitted")
    rec["take_profit"]["status"] = "PreSubmitted"
    rec["stop_loss"]["status"] = "PreSubmitted"
    save_record(engine.store, draft.id, rec)
    cid = int(engine.cfg.ib_client_id)
    if not oca_only and not parent_filled:
        fake.inject_open_order(
            ObservedOrder(
                ib_order_id=parent_id,
                perm_id=parent_id * 10,
                client_id=cid,
                order_ref=draft.id,
                symbol="AAPL",
                con_id=265598,
                sec_type="STK",
                side="BUY",
                qty=10,
                filled=0,
                remaining=10,
                limit_price=190.0,
                order_type="LMT",
                tif="DAY",
                status="Submitted",
            )
        )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=tp_id,
            perm_id=tp_id * 10,
            client_id=cid,
            order_ref=draft.id,
            symbol="AAPL",
            con_id=265598,
            sec_type="STK",
            side="SELL",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=210.0,
            order_type="LMT",
            tif="DAY",
            oca_group="OCA_TEST_1",
            parent_id=0 if oca_only else parent_id,
            status="PreSubmitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=sl_id,
            perm_id=sl_id * 10,
            client_id=cid,
            order_ref=draft.id,
            symbol="AAPL",
            con_id=265598,
            sec_type="STK",
            side="SELL",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=174.0,
            aux_price=175.0,
            order_type="STP LMT",
            tif="DAY",
            oca_group="OCA_TEST_1",
            parent_id=0 if oca_only else parent_id,
            status="PreSubmitted",
        )
    )
    return engine.store.get_draft(draft.id)


def test_static_isolation_router_and_ai_preview_policy_gates():
    # 1. order_checks 与 order_action_preview AST 严禁导入 submit 或触碰底层报单方法
    for rel in ("trading/order_checks.py", "order_action_preview.py"):
        code = (SRC / rel).read_text(encoding="utf-8")
        tree = ast.parse(code)
        mods: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                mods.append(str(node.module or ""))
        joined = " ".join(mods)
        assert "trading.submit" not in joined and "submit" not in joined.split(), rel
        banned_tokens = (
            "place" + "Order(",
            ".transmit" + " = True",
            "req" + "GlobalCancel(",
            "req" + "OpenOrders(",
            "req" + "AutoOpenOrders(",
        )
        for banned in banned_tokens:
            assert banned not in code, f"{rel} leaked {banned}"

    # 2. 工具边界与路由隔离（ADR-0022/0025：27 项全栈工具；engine_control 排除出 Auto；改撤预览仅产出 preview_id，永不进 Tier-0/只读直连）
    names = [t["name"] for t in mcp_readonly.TOOLS]
    assert len(names) == 27
    assert "prepare_order_action_preview" in names
    assert "prepare_order_action_preview" in mcp_readonly.ACTION_TOOL_NAMES
    assert "engine_control" not in ai_router.AUTO_LOCAL_ALLOWED_TOOLS
    assert "prepare_order_action_preview" not in ai_tier0.TIER0_ALLOWED_TOOLS
    assert "prepare_order_action_preview" not in ai_tools_core.CORE_DIRECT_READONLY_TOOLS

    # 3. Claude P0-1：ai_preview 不得并入 submit._TICKET_SOURCES，但 ticket_confirmation_error 收紧覆盖 ai_preview
    assert "ai_preview" not in submit_mod._TICKET_SOURCES
    ai_draft = Draft(
        id="d_ai_mkt",
        idempotency_key="k_ai_mkt",
        strategy_id="s1",
        rule_id="r1",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=1,
        order_type="MKT",
        limit_price=190.0,
        reason="ai",
        target_qty=1,
        current_qty=0,
        notional_usd=190.0,
        example=False,
        state=DraftState.PENDING_CONFIRM,
        created_at=NOW.isoformat(),
        updated_at=NOW.isoformat(),
        extra={"source": "ai_preview"},
    )
    assert ticket_confirmation_error(ai_draft, {"actor": "assistant", "channel": "routine"}) != ""
    assert ticket_confirmation_error(ai_draft, {"actor": "assistant", "channel": "voice", "utterance": "提交"}) != ""
    pol = submit_mod._policy_for_draft(ai_draft, NOW)
    assert pol.ok is False  # AI 正股 MKT 仍被 9 条规则拦截，未被无声放宽


def test_manual_isolation_fail_closed_and_strict_disambiguation(engine, fake):
    _arm(engine, fake, enabled=True)
    cid = int(engine.cfg.ib_client_id)
    # 外部 TWS/App 手工单（client_id=0 及 orderId=0）
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=0,
            perm_id=90001,
            client_id=0,
            symbol="TSLA",
            side="BUY",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=240.0,
            order_type="LMT",
            status="Submitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=555,
            perm_id=90002,
            client_id=99,
            symbol="MSFT",
            side="BUY",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=410.0,
            order_type="LMT",
            status="Submitted",
        )
    )
    # 无本地草稿证明的 orphan 同 client_id 挂单
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=666,
            perm_id=90003,
            client_id=cid,
            symbol="META",
            side="BUY",
            qty=2,
            filled=0,
            remaining=2,
            limit_price=500.0,
            order_type="LMT",
            status="Submitted",
        )
    )

    r_tsla = engine.order_action_preview({"op": "cancel", "symbol": "TSLA"})
    assert r_tsla["ok"] is False and r_tsla["code"] == "manual_order_forbidden" and r_tsla.get("manual_order") is True

    r_perm = engine.order_action_preview({"op": "amend", "perm_id": 90001, "new_limit_price": 235})
    assert r_perm["ok"] is False and r_perm["code"] == "manual_order_forbidden"

    r_oid0 = engine.order_action_preview({"op": "cancel", "ib_order_id": 0})
    assert r_oid0["ok"] is False and r_oid0["code"] == "manual_order_forbidden"

    r_msft = engine.order_action_preview({"op": "cancel", "ib_order_id": 555})
    assert r_msft["ok"] is False and r_msft["code"] == "manual_order_forbidden"

    r_orphan = engine.order_action_preview({"op": "cancel", "ib_order_id": 666})
    assert r_orphan["ok"] is False and r_orphan["code"] == "ownership_failed"

    # 模糊词拒猜
    for bad in ("latest", "最新", "刚才", "all"):
        rf = engine.order_action_preview({"op": "cancel", "symbol": bad})
        assert rf["ok"] is False and rf["code"] == "fuzzy_target_forbidden"

    # 同标的 2 笔引擎单强制消歧
    _make_single_order(engine, fake, draft_id="d_a1", ib_order_id=711, perm_id=7110, symbol="NVDA", limit_price=130.0)
    _make_single_order(engine, fake, draft_id="d_a2", ib_order_id=712, perm_id=7120, symbol="NVDA", limit_price=131.0)
    r_amb = engine.order_action_preview({"op": "amend", "symbol": "NVDA", "new_limit_price": 129.0})
    assert r_amb["ok"] is False and r_amb["ambiguous"] is True and len(r_amb["candidates"]) == 2

    # 快照同步中 (_orders_snapshot != None) fail-closed 拦截
    fake._orders_snapshot = []
    try:
        r_sync = engine.order_action_preview({"op": "cancel", "ib_order_id": 711})
        assert r_sync["ok"] is False and "同步" in r_sync["message"]
    finally:
        fake._orders_snapshot = None


def test_ai_act_secrets_isolation_dwell_csrf_idempotency_and_toctou(engine, fake, monkeypatch):
    tnow = [1000.0]
    monkeypatch.setattr(oap.time, "monotonic", lambda: tnow[0])
    gw = _arm(engine, fake, enabled=True)
    _make_single_order(engine, fake, draft_id="d_aapl_1", ib_order_id=701, perm_id=5001, symbol="AAPL", limit_price=188.0)
    d_aapl = _make_single_order_ref = next(
        d for d in engine.store.list_drafts() if d.idempotency_key == "k_d_aapl_1"
    )

    app = create_app(engine)
    client = TestClient(app)
    ai_broker = app.state.ai_broker
    rid, rtok = ai_broker.start_run(session_id="s_apv", provider="gemini-4-hydrogen")
    csrf = panel_csrf_token(engine)

    # 1. /api/ai/act 调用第 21 项工具：不返回完整 apv_* preview_id 给 LLM，只推送 ui_action
    act_res = client.post(
        "/api/ai/act",
        json={"tool": "prepare_order_action_preview", "args": {"op": "amend", "ib_order_id": 701, "new_limit_price": 189.0, "note": "上调买价"}},
        headers={"X-AI-Run-Id": rid, "X-AI-Run-Token": rtok},
    )
    assert act_res.status_code == 200
    body = act_res.json()
    assert body["ok"] is True
    assert "preview_id" not in body
    assert "preview_id" not in body["sheet"]
    assert body["preview_ref"].startswith("apv_")
    assert "…" in body["preview_ref"]
    assert gw.calls == []

    evs = ai_broker.drain_events(rid)
    ui_ev = next(e for e in evs if isinstance(e.get("open_order_action_preview"), dict))
    full_pid = ui_ev["open_order_action_preview"]["preview_id"]
    assert full_pid.startswith("apv_") and full_pid != body["preview_ref"]

    # 工具审计表也不得留存完整 preview_id
    audits = engine.store.list_ai_tool_audit(limit=20)
    assert audits and full_pid not in json.dumps(audits, ensure_ascii=False)

    # 2. 跨 Store（OrderPreviewStore）互斥拦截：同一 ai_run_id 不可同时开启下单预览
    dup_order = engine.order_ticket_preview(
        {"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 185},
        ai_initiated=True,
        ai_run_id=rid,
    )
    assert dup_order["ok"] is False and "未消费" in dup_order["message"]

    # 3. 无条件 CSRF（无 Origin 头且无 X-CSRF-Token 一律 403）
    no_csrf = client.post(
        f"/api/order-ticket/action-preview/{full_pid}/commit",
        json={"confirmed": True},
    )
    assert no_csrf.status_code == 403

    # 4. 严格布尔 confirmed 校验（"true" / 1 / False 皆 400，且不消耗预览）
    for bad_conf in ("true", 1, False, None):
        r_bool = client.post(
            f"/api/order-ticket/action-preview/{full_pid}/commit",
            json={"confirmed": bad_conf},
            headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
        )
        assert r_bool.status_code == 400

    # 5. < 1.0s 停留期拦截（409，不消耗预览）
    tnow[0] += 0.4
    r_fast = client.post(
        f"/api/order-ticket/action-preview/{full_pid}/commit",
        json={"confirmed": True},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_fast.status_code == 409
    assert r_fast.json()["code"] == "dwell_too_short"
    assert gw.calls == []

    # 6. 提交成功与 Stripe 式幂等重放
    tnow[0] += 1.0
    r_ok = client.post(
        f"/api/order-ticket/action-preview/{full_pid}/commit",
        json={"confirmed": True},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["ok"] is True and r_ok.json()["status"] == "amended"
    assert len(gw.calls) == 1
    assert float(gw.calls[0][3].lmtPrice) == 189.0

    # 挂起态拦截（PendingReplace 未清前禁重复改撤），并在 snapshot()["open_orders"] 露出 pending_action
    snap1 = engine.snapshot()
    row701 = next(r for r in snap1["open_orders"] if int(r["ib_order_id"]) == 701)
    assert row701.get("pending_action", {}).get("status") == "PendingReplace"
    r_pend = engine.order_action_preview({"op": "cancel", "ib_order_id": 701})
    assert r_pend["ok"] is False and r_pend["code"] == "pending_action"

    # 重放同一 preview_id -> 幂等返回成功但不再次向网关发单
    r_replay = client.post(
        f"/api/order-ticket/action-preview/{full_pid}/commit",
        json={"confirmed": True},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_replay.status_code == 200 and r_replay.json()["idempotent_replay"] is True
    assert len(gw.calls) == 1

    # 模拟 Gateway 推送挂单价变化 -> pending_action 自动清零
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=701,
            perm_id=5001,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=d_aapl.id,
            symbol="AAPL",
            con_id=265598,
            sec_type="STK",
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=189.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    snap2 = engine.snapshot()
    row701_after = next(r for r in snap2["open_orders"] if int(r["ib_order_id"]) == 701)
    assert "pending_action" not in row701_after

    # 部分成交与 >= 5% 大幅改价预警展示验证
    _make_single_order(
        engine,
        fake,
        draft_id="d_warn_1",
        ib_order_id=702,
        perm_id=5002,
        symbol="AAPL",
        side="BUY",
        qty=10,
        order_type="LMT",
        limit_price=180.0,
        filled=4.0,
        state=DraftState.PARTIAL_FILL,
    )
    pv_warn = engine.order_action_preview({"op": "amend", "ib_order_id": 702, "new_limit_price": 165.0})
    assert pv_warn["ok"] is True
    warn_joined = "；".join(pv_warn["sheet"]["warnings"])
    assert "5%" in warn_joined and "部分成交" in warn_joined
    pv2 = engine.order_action_preview({"op": "amend", "ib_order_id": 701, "new_limit_price": 187.0})
    assert pv2["ok"] is True

    # TOCTOU：期间挂单被外部成交一半 -> commit 409 并拒发单
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=701,
            perm_id=5001,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=d_aapl.id,
            symbol="AAPL",
            con_id=265598,
            sec_type="STK",
            side="BUY",
            qty=10,
            filled=3,
            remaining=7,
            limit_price=189.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    tnow[0] += 1.5
    res_stale = engine.commit_order_action_preview(pv2["preview_id"], actor="panel", confirmed=True)
    assert res_stale["ok"] is False and res_stale["code"] == "toctou_stale"
    assert len(gw.calls) == 1


@pytest.mark.parametrize("side,stop,limit,to,want", [("SELL", 180.0, 179.0, 175.0, 174.0), ("SELL", 180.0, 179.0, 183.0, 182.0), ("BUY", 194.0, 195.0, 199.0, 200.0)])
def test_moving_only_the_trigger_keeps_the_gap(engine, fake, side, stop, limit, to, want):
    """只说「触发价改到多少」：限价跟着走，不会停在原处跑到触发价错的一边。"""
    _arm(engine, fake, enabled=True)
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, ts=NOW)])
    _make_single_order(engine, fake, draft_id="d_gap", ib_order_id=731, perm_id=5231, side=side, order_type="STP LMT", limit_price=limit, stop_price=stop)
    got = engine.order_action_preview({"op": "amend", "ib_order_id": 731, "stop_price": to})
    assert got["ok"], got
    assert (got["sheet"]["after"]["stop_price"], got["sheet"]["after"]["limit_price"]) == (to, want)


def test_option_rounding_does_not_eat_the_gap(engine, fake):
    """期权跨过 3 块，最小报价单位变大，3.04 会取整成 3.05，和触发价一样：说清楚，不悄悄发。"""
    from ibkr_engine.trading.manual_amend import _validate_and_quantize as manual

    _arm(engine, fake, enabled=True)
    _make_single_order(engine, fake, draft_id="d_tick", ib_order_id=732, perm_id=5232, side="SELL", qty=1, order_type="STP LMT", limit_price=2.98, stop_price=2.99, sec_type="OPT",
                       extra_overrides={"expiry": "20261218", "strike": 190.0, "right": "C", "multiplier": 100, "penny_pilot": True, "min_tick": 0.01, "quote": {"last": 4.0}})
    assert engine.order_action_preview({"op": "amend", "ib_order_id": 732, "stop_price": 3.05})["sheet"]["after"]["limit_price"] == 3.0
    assert engine.order_action_preview({"op": "amend", "ib_order_id": 732, "stop_price": 2.95})["sheet"]["after"]["limit_price"] == 2.94
    assert engine.order_action_preview({"op": "amend", "ib_order_id": 732, "stop_price": 3.05, "limit_price": 3.04})["code"] == "gap_lost"
    kw = {"order_type": "STP LMT", "side": "SELL", "sec_type": "OPT", "stop_price": 3.05}
    assert "没有缓冲" in manual(limit_price=3.04, **kw)[2] and manual(limit_price=3.0, **kw)[2] == "" == manual(limit_price=3.05, **kw)[2]


def test_option_tick_stplmt_crossing_upgrade_and_outbound_parity(engine, fake, monkeypatch):
    tnow = [2000.0]
    monkeypatch.setattr(oap.time, "monotonic", lambda: tnow[0])
    gw = _arm(engine, fake, enabled=True)

    # 期权缺 penny_pilot 时保守按 0.05 取整，保证预览与出站同口径（1.02 -> 1.00）
    _make_single_order(
        engine,
        fake,
        draft_id="d_opt_1",
        ib_order_id=721,
        perm_id=5221,
        symbol="AAPL",
        side="BUY",
        qty=2,
        order_type="LMT",
        limit_price=1.25,
        sec_type="OPT",
        extra_overrides={"expiry": "20261218", "strike": 190.0, "right": "C", "multiplier": 100},
    )
    fake._quotes = [Quote("AAPL", 265598, last=1.30, bid=1.25, ask=1.35)]
    # note: 对 OPT 无单腿实时盘口时 _quote_for_draft 命中 book/OPT None -> 检查 unknown_non_realtime 标注
    pv_opt = engine.order_action_preview({"op": "amend", "ib_order_id": 721, "new_limit_price": 1.02})
    assert pv_opt["ok"] is True
    assert pv_opt["sheet"]["after"]["limit_price"] == 1.00
    assert pv_opt["sheet"]["crosses_spread"] is None
    assert pv_opt["sheet"]["spread_check_status"] == "unknown_non_realtime" and not any("无法判断" in w for w in pv_opt["sheet"]["warnings"])
    tnow[0] += 1.5
    c_opt = engine.commit_order_action_preview(pv_opt["preview_id"], actor="panel", confirmed=True)
    assert c_opt["ok"] is True
    assert float(gw.calls[-1][3].lmtPrice) == 1.00

    # MIT 禁改价；LMT 禁传 stop_price；STP LMT 止损改价支持并查止损穿盘口
    _make_single_order(engine, fake, draft_id="d_mit_1", ib_order_id=722, perm_id=5222, order_type="MIT", limit_price=185.0)
    assert engine.order_action_preview({"op": "amend", "ib_order_id": 722, "new_limit_price": 184})["code"] == "non_amendable_type"

    _make_single_order(engine, fake, draft_id="d_lmt_x", ib_order_id=723, perm_id=5223, order_type="LMT", limit_price=186.0)
    assert (
        engine.order_action_preview({"op": "amend", "ib_order_id": 723, "new_limit_price": 185.0, "stop_price": 184.0})["code"]
        == "stop_price_forbidden_for_lmt"
    )

    # STP LMT 改价 + 穿盘口升级拦截
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, ts=NOW)])
    _make_single_order(
        engine,
        fake,
        draft_id="d_stplmt_1",
        ib_order_id=724,
        perm_id=5224,
        side="BUY",
        order_type="STP LMT",
        limit_price=195.0,
        stop_price=194.0,
    )
    # 买入限价 189.0（低于卖一 190.1，未穿盘口），但随后卖一跌到 188.0 -> 提交时穿盘口升级 409！
    # 先测试正常 STP LMT 修改触发价 192 + 限价 193
    pv_sl = engine.order_action_preview({"op": "amend", "ib_order_id": 724, "new_limit_price": 193.0, "stop_price": 192.0})
    assert pv_sl["ok"] is True
    assert pv_sl["sheet"]["after"]["stop_price"] == 192.0
    tnow[0] += 1.2
    assert engine.commit_order_action_preview(pv_sl["preview_id"], actor="panel", confirmed=True)["ok"] is True
    assert float(gw.calls[-1][3].auxPrice) == 192.0 and float(gw.calls[-1][3].lmtPrice) == 193.0

    # 盘口移动导致安全改价升级为穿盘口 -> 409 拦截（保持在 price_deviation_pct 内）
    fake.set_quotes([Quote("AAPL", 265598, last=187.5, bid=187.4, ask=187.6, ts=NOW)])
    _make_single_order(
        engine,
        fake,
        draft_id="d_up_1",
        ib_order_id=725,
        perm_id=5225,
        side="BUY",
        order_type="LMT",
        limit_price=185.0,
        extra_overrides={"quote": {"last": 187.5}},
    )
    pv_up = engine.order_action_preview({"op": "amend", "ib_order_id": 725, "new_limit_price": 186.5})
    assert pv_up["ok"] is True and pv_up["sheet"]["crosses_spread"] is False
    # 提交前卖一移动到 186.0 <= 186.5 -> crossing_upgraded
    fake.set_quotes([Quote("AAPL", 265598, last=186.2, bid=185.9, ask=186.0, ts=NOW)])
    tnow[0] += 1.2
    res_up = engine.commit_order_action_preview(pv_up["preview_id"], actor="panel", confirmed=True)
    assert res_up["ok"] is False and res_up["code"] == "crossing_upgraded"

    # 出站条款一致性拦截：TWS 改过 TIF 或带外部条件 -> 拒绝改单防覆盖
    d_par = _make_single_order(engine, fake, draft_id="d_par_1", ib_order_id=726, perm_id=5226, limit_price=180.0)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=726,
            perm_id=5226,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=d_par.id,
            symbol="AAPL",
            con_id=265598,
            sec_type="STK",
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=180.0,
            order_type="LMT",
            tif="GTC",
            status="Submitted",
        )
    )
    assert engine.order_action_preview({"op": "amend", "ib_order_id": 726, "new_limit_price": 179.0})["code"] == "outbound_parity_mismatch"


def test_bracket_cancel_parent_filled_missing_leg_and_partial_reject(engine, fake, monkeypatch):
    tnow = [3000.0]
    monkeypatch.setattr(oap.time, "monotonic", lambda: tnow[0])
    gw = _arm(engine, fake, enabled=True)

    # 1. 未指名腿的多腿改价返回 ambiguous；点名 stop_loss（但 legs 缺定义）绝不回退主单
    d_brk_miss = _make_bracket_draft(engine, fake, draft_id="d_brk_miss", parent_id=801, tp_id=802, sl_id=803, missing_sl_def=True)
    r_amb = engine.order_action_preview({"op": "amend", "draft_id": d_brk_miss.id, "new_limit_price": 215.0})
    assert r_amb["ok"] is False and r_amb["ambiguous"] is True and len(r_amb["candidates"]) == 3
    r_miss = engine.order_action_preview({"op": "amend", "ib_order_id": 803, "leg": "stop_loss", "new_limit_price": 173.0, "stop_price": 174.0})
    assert r_miss["ok"] is False and r_miss["code"] == "missing_leg_def"

    # 2. 主单仍在挂时传 leg 撤销单腿被拦截；整组撤单冻结 [801, 802, 803]
    assert engine.order_action_preview({"op": "cancel", "draft_id": d_brk_miss.id, "leg": "take_profit"})["code"] == "cancel_group_only"
    pv_grp = engine.order_action_preview({"op": "cancel", "draft_id": d_brk_miss.id})
    assert pv_grp["ok"] is True and set(pv_grp["affected_order_ids"]) == {801, 802, 803}

    # 3. 主单已成交，仅撤仍在的止盈+止损保护腿
    d_brk_fill = _make_bracket_draft(engine, fake, draft_id="d_brk_fill", parent_id=811, tp_id=812, sl_id=813, parent_filled=True)
    pv_ch = engine.order_action_preview({"op": "cancel", "draft_id": d_brk_fill.id})
    assert pv_ch["ok"] is True
    assert set(pv_ch["affected_order_ids"]) == {812, 813}
    assert "止盈/止损" in pv_ch["sheet"]["button_label"]
    tnow[0] += 1.2
    res_ch = engine.commit_order_action_preview(pv_ch["preview_id"], actor="panel", confirmed=True)
    assert res_ch["ok"] is True
    sent_cancels = {c[1] for c in gw.calls if c[0] == "cancel"}
    assert sent_cancels == {812, 813}

    # 4. OCA 双腿：止盈被网关拒绝撤单（部分成功 -> partial_rejected）
    gw2 = _arm(engine, fake, enabled=True, fail_cancel_ids={823})
    d_oca_part = _make_bracket_draft(engine, fake, draft_id="d_oca_part", tp_id=822, sl_id=823, oca_only=True)
    pv_part = engine.order_action_preview({"op": "cancel", "draft_id": d_oca_part.id})
    assert pv_part["ok"] is True and set(pv_part["affected_order_ids"]) == {822, 823}
    tnow[0] += 1.2
    res_part = engine.commit_order_action_preview(pv_part["preview_id"], actor="panel", confirmed=True)
    assert res_part["ok"] is False and res_part["status"] == "partial_rejected"
    assert any(c[0] == "cancel" and c[1] == 822 for c in gw2.calls)


def test_concurrency_mutex_trading_off_preserve_and_capacity_eviction(engine, fake, monkeypatch):
    tnow = [4000.0]
    monkeypatch.setattr(oap.time, "monotonic", lambda: tnow[0])
    gw = _arm(engine, fake, enabled=False)
    d = _make_single_order(engine, fake, draft_id="d_conc_1", ib_order_id=750, perm_id=5750, limit_price=185.0)
    pv = engine.order_action_preview({"op": "cancel", "ib_order_id": 750})
    assert pv["ok"] is True and pv["sheet"]["trading_enabled"] is False
    tnow[0] += 1.2

    # 开关关闭期间 commit 403 且不得消耗预览
    dis = engine.commit_order_action_preview(pv["preview_id"], actor="panel", confirmed=True)
    assert dis["ok"] is False and dis["status_code"] == 403
    assert engine.order_action_preview_public(pv["preview_id"]) is not None

    # 打开开关后测试互斥锁 409 不消耗预览，解锁后仍能正常成功提交
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    assert order_checks.try_acquire_draft_action(d.id) is True
    try:
        lk = engine.commit_order_action_preview(pv["preview_id"], actor="panel", confirmed=True)
        assert lk["ok"] is False and lk["status_code"] == 409 and lk["code"] == "concurrent_action_conflict"
        # 其他入口 confirm_cancel 同受并发锁阻断
        lk2 = engine.confirm_cancel(d.id, {"channel": "panel", "actor": "panel", "confirmed_at": NOW.isoformat()})
        assert lk2["ok"] is False and lk2["status_code"] == 409
    finally:
        order_checks.release_draft_action(d.id)

    ok = engine.commit_order_action_preview(pv["preview_id"], actor="panel", confirmed=True)
    assert ok["ok"] is True and any(c[0] == "cancel" and c[1] == 750 for c in gw.calls)

    # 容量淘汰保 committing 不被删
    store = oap._action_store(engine)
    rec_c = store.create(
        op="cancel",
        draft_id="d_keep",
        leg_role="parent",
        target_order_id=999,
        affected_order_ids=[999],
        identity_key="perm:999",
        frozen={"op": "cancel"},
        sheet={"title": "keep"},
    )
    store.claim_for_commit(rec_c["preview_id"], actor="panel")
    for idx in range(oap.MAX_ACTION_PREVIEWS + 10):
        tnow[0] += 0.01
        store.create(
            op="cancel",
            draft_id=f"d_ev_{idx}",
            leg_role="parent",
            target_order_id=1000 + idx,
            affected_order_ids=[1000 + idx],
            identity_key=f"perm:{1000 + idx}",
            frozen={"op": "cancel"},
            sheet={"title": "ev"},
        )
    assert rec_c["preview_id"] in store._records
    assert store._records[rec_c["preview_id"]]["status"] == "committing"


def test_frontend_action_preview_modal_vm_behavior():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available")
    script = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

function makeEl(tag) {
  const classes = new Set();
  const children = [];
  const el = {
    tagName: String(tag || "DIV").toUpperCase(),
    id: "",
    className: "",
    dataset: {},
    disabled: false,
    textContent: "",
    style: {},
    focused: false,
    focus() { this.focused = true; },
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      contains(c) { return classes.has(c); },
    },
    getAttribute(k) { return this.attrs && this.attrs[k] !== undefined ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs = this.attrs || {}; this.attrs[k] = String(v); },
    appendChild(ch) { children.push(ch); return ch; },
    querySelector(sel) {
      if (sel === '[data-apv="ok"]') return el._okBtn || null;
      if (sel === '[data-apv="no"]') return el._cancelBtn || null;
      return null;
    },
    closest() { return null; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return el._html || ""; },
    set(val) {
      el._html = String(val);
      const okBtn = { tagName: "BUTTON", disabled: /data-apv="ok"\s+disabled/.test(el._html), textContent: "请核对 (1s)", attrs: { "data-apv": "ok" }, closest: (s) => (s === "[data-apv]" ? okBtn : null), getAttribute: (k) => okBtn.attrs[k] || null };
      const cancelBtn = { tagName: "BUTTON", disabled: false, textContent: "取消", focused: false, focus() { this.focused = true; }, attrs: { "data-apv": "no" }, closest: (s) => (s === "[data-apv]" ? cancelBtn : null), getAttribute: (k) => cancelBtn.attrs[k] || null };
      el._okBtn = okBtn;
      el._cancelBtn = cancelBtn;
    },
  });
  return el;
}

const byId = {};
const calls = [];
let nextFetchImpl = null;
const ctx = {
  Date, Math, JSON, Number, String, Array, Object, encodeURIComponent, isFinite,
  console, Promise,
  setTimeout(fn, ms) { calls.push(["timer", ms, fn]); return calls.length; },
  clearTimeout() {},
  location: { hash: "#orders" },
  DeskCore: {
    esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); },
    pushEsc(_id, fn) { ctx._escFn = fn; },
    popEsc() { ctx._escFn = null; },
    toast(m, k) { calls.push(["toast", m, k]); },
  },
  document: {
    body: makeEl("body"),
    getElementById(id) { return byId[id] || null; },
    createElement(tag) { const el = makeEl(tag); byId["otMask"] = el; return el; },
    querySelector(sel) {
      if (sel === 'meta[name="ibkr-csrf"]') return { getAttribute: () => "csrf_tok_123" };
      return null;
    },
    addEventListener() {},
  },
  fetch(url, opts) {
    calls.push(["fetch", url, opts]);
    return nextFetchImpl(url, opts);
  },
};
ctx.window = ctx;
ctx.document.body.appendChild = (el) => { byId[el.id] = el; return el; };

vm.runInNewContext(fs.readFileSync(process.env.STATIC_DIR + "/order-modal.js", "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(process.env.STATIC_DIR + "/order-hub.js", "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-ui-registry.js", "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-order-bridge.js", "utf8"), ctx);
vm.runInNewContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-chat.js", "utf8"), ctx);

(async () => {
  nextFetchImpl = async (url) => {
    if (url.includes("/api/order-ticket/action-preview/apv_ui_1") && !url.endsWith("/commit") && !url.endsWith("/dismiss")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          preview_id: "apv_ui_1",
          ai_initiated: true,
          sheet: {
            title: "改价核对：NVDA",
            op: "amend",
            op_zh: "修改限价",
            target_order_id: 711,
            symbol: "NVDA",
            side: "BUY",
            qty: 10,
            order_type: "LMT",
            tif: "DAY",
            before: { limit_price: 130 },
            after: { limit_price: 129 },
            crosses_spread: false,
            spread_check_status: "checked_ok",
            ai_note: '<img onerror="alert(1)">安全截断',
            warnings: [],
            button_label: "确认改价到 129",
          },
        }),
      };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  };

  ctx.DeskAI.applyUiAction({ open_order_action_preview: { preview_id: "apv_ui_1" } });
  await new Promise((r) => setImmediate(r));

  const mask = byId["otMask"];
  assert.strictEqual(mask.classList.contains("on"), true);
  assert(!calls.some((c) => c[0] === "fetch" && c[1].includes("whatif")), "actionPreview must NOT call whatif");
  assert(!/<(?:input|textarea|select)\b/i.test(mask.innerHTML), "must be completely read-only without inputs");
  assert(!mask.innerHTML.includes("<img onerror"), "ai_note must be escaped");
  assert(mask._cancelBtn.focused === true, "default focus must land on cancel button");
  assert(mask._okBtn.disabled === true, "confirm must be disabled for 1s cooldown");

  // 弹窗开启时拒绝另一个 aiInitiated 预览覆盖
  const blockedOpen = ctx.OrderHub.openActionPreview({ previewId: "apv_ui_2", aiInitiated: true });
  assert.strictEqual(blockedOpen, false);

  // 触发 1s 计时器解锁按钮
  const tmr = calls.find((c) => c[0] === "timer" && c[1] === 1000);
  assert(tmr);
  tmr[2]();
  assert.strictEqual(mask._okBtn.disabled, false);
  assert.strictEqual(mask._okBtn.textContent, "确认改价到 129");

  // 模拟提交超时（_status: 0）：必须提示结果未知、保持禁按且关闭时不调 dismiss
  nextFetchImpl = async () => Promise.reject(new Error("timeout"));
  await mask.onclick({ target: mask._okBtn });
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(mask._commitStarted, true);
  assert.strictEqual(mask._okBtn.disabled, true);
  assert(calls.some((c) => c[0] === "toast" && c[1].includes("结果未知")));

  ctx.OrderModal.close({ dismissPreview: true });
  assert(!calls.some((c) => c[0] === "fetch" && c[1].endsWith("/dismiss")), "must not dismiss after commit started");
  console.log("VM_ACTION_PREVIEW_OK");
})();
"""
    proc = subprocess.run(
        [node, "-e", script],
        env={"STATIC_DIR": str(STATIC)},
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    assert "VM_ACTION_PREVIEW_OK" in proc.stdout


def test_amend_after_price_move_and_ibkr_parent_perm_oca(engine, fake, clock):
    """实盘 SPCX #38 同构回归：
    1) 建单快照 138.80，主单 #37 (perm_id=1104937132) 成交后，止盈子腿 #38 (SELL 300 @ 141.20) 挂单中，
       IBKR 将子腿 oca_group 改写为父单 perm_id ("1104937132")。
    2) 现价涨至 140.80（偏离历史建单快照 +1.44% > 1%）：
       - 新建待确认草稿 confirm_and_submit 仍被偏离门禁拒绝；
       - 面板直接改价 confirm_amend（141.20 -> 141.10）成功；
       - AI 预览改价（order_action_preview + commit）成功且兼容父单 perm_id 作为 oca_group；
       - 若在 60s 预览确认窗口内现价再跳变 > 1%，commit 仍返回 409 price_deviation_exceeded。
    """
    tnow = [500.0]
    engine._order_action_previews = oap.OrderActionPreviewStore(clock=clock, mono_fn=lambda: tnow[0])
    gw = _arm(engine, fake, enabled=True)
    now_utc = clock.now_utc()

    # 1) 建单快照 138.80 的全新待确认草稿在现价 140.80 (+1.44%) 时仍被 confirm_and_submit 拒绝
    fresh_draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="k_spcx_new_pending",
            strategy_id="s1",
            rule_id="r1",
            symbol="SPCX",
            con_id=777001,
            side="BUY",
            qty=10,
            order_type="LMT",
            limit_price=137.9,
            reason="test",
            target_qty=10,
            current_qty=0.0,
            notional_usd=1379.0,
            example=False,
        )
    )
    engine.store.set_extra(
        fresh_draft.id,
        {
            "source": "ticket",
            "from_order_page": True,
            "tif": "DAY",
            "sec_type": "STK",
            "quote": {"last": 138.80},
        },
    )
    engine.store.transition(fresh_draft.id, DraftState.PENDING_CONFIRM, "publish")
    fake.set_quotes([Quote("SPCX", 777001, last=140.80, bid=140.84, ask=140.86, ts=now_utc)])
    sub_tok, sub_err = engine.issue_confirm_token(fresh_draft.id, action="submit")
    assert sub_err == "" and sub_tok
    sub_res = engine.confirm_and_submit(
        fresh_draft.id,
        {
            "draft_id": fresh_draft.id,
            "channel": "panel",
            "confirmed_at": now_utc.isoformat(),
            "actor": "fengge",
            "utterance": "",
            "confirm_token": sub_tok,
        },
    )
    assert sub_res["ok"] is False and "偏离" in sub_res["message"]

    # 2) 已成交主单 #37 + 活动止盈子腿 #38（建单快照 138.80，现价 140.80）
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="k_spcx_bracket_37",
            strategy_id="s1",
            rule_id="r1",
            symbol="SPCX",
            con_id=777001,
            side="BUY",
            qty=300,
            order_type="LMT",
            limit_price=137.90,
            reason="test",
            target_qty=300,
            current_qty=0.0,
            notional_usd=41370.0,
            example=False,
        )
    )
    engine.store.set_extra(
        draft.id,
        {
            "source": "ticket",
            "from_order_page": True,
            "tif": "DAY",
            "sec_type": "STK",
            "outside_rth": True,
            "bracket": True,
            "oca_pair": False,
            "oca_group": "b6340ece705d24bbb92c",
            "quote": {"last": 138.80},
            "legs": [
                {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 300.0, "limit_price": 137.90, "outside_rth": True},
                {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 300.0, "limit_price": 141.20, "outside_rth": True},
            ],
        },
    )
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(draft.id, DraftState.SUBMITTED, "submitted", ib_order_id=37)
    rec = make_record(37, 38, 0)
    rec["parent"]["perm_id"] = 1104937132
    rec["parent"]["status"] = "Filled"
    rec["parent"]["filled"] = 300.0
    rec["take_profit"]["perm_id"] = 1104937133
    rec["take_profit"]["status"] = "Submitted"
    save_record(engine.store, draft.id, rec)
    engine.store.transition(draft.id, DraftState.FILLED, "parent filled", ib_order_id=37, filled_qty=300.0, avg_fill_price=137.90)

    tp_live = ObservedOrder(
        ib_order_id=38,
        perm_id=1104937133,
        client_id=int(engine.cfg.ib_client_id),
        order_ref=draft.id,
        symbol="SPCX",
        con_id=777001,
        sec_type="STK",
        side="SELL",
        qty=300,
        filled=0,
        remaining=300,
        limit_price=141.20,
        order_type="LMT",
        tif="DAY",
        oca_group="1104937132",
        parent_id=37,
        outside_rth=True,
        status="Submitted",
    )
    fake.inject_open_order(tp_live)

    # 2a) 面板直接改价 141.20 -> 141.10 必须成功
    tok, err = engine.issue_confirm_token(draft.id, action="amend", order_id=38, limit_price=141.10)
    assert err == "" and tok
    amend_res = engine.confirm_amend(
        draft.id,
        {
            "draft_id": draft.id,
            "order_id": "38",
            "channel": "panel",
            "confirmed_at": now_utc.isoformat(),
            "actor": "fengge",
            "utterance": "",
            "confirm_token": tok,
        },
        141.10,
    )
    assert amend_res["ok"] is True and amend_res["status"] == "amended", amend_res
    assert float(gw.calls[-1][3].lmtPrice) == 141.10

    # 更新内存挂单为 141.10，继续测 AI 预览改价（现价仍偏离历史快照 +1.44%，且 IBKR oca_group 为父单 perm_id）
    fake.inject_open_order(replace(tp_live, limit_price=141.10))
    pv = engine.order_action_preview({"op": "amend", "ib_order_id": 38, "new_limit_price": 141.05})
    assert pv["ok"] is True, pv
    tnow[0] += 1.2
    cm = engine.commit_order_action_preview(pv["preview_id"], actor="panel", confirmed=True)
    assert cm["ok"] is True, cm
    assert float(gw.calls[-1][3].lmtPrice) == 141.05

    # 2b) 预览生成后 60s 窗口内若现价再剧烈跳变 > 1%（140.80 -> 143.00，+1.56%），提交仍应 409 拦截
    fake.inject_open_order(replace(tp_live, limit_price=141.05))
    pv2 = engine.order_action_preview({"op": "amend", "ib_order_id": 38, "new_limit_price": 141.00})
    assert pv2["ok"] is True, pv2
    fake.set_quotes([Quote("SPCX", 777001, last=143.00, bid=142.95, ask=143.05, ts=now_utc)])
    tnow[0] += 1.2
    cm2 = engine.commit_order_action_preview(pv2["preview_id"], actor="panel", confirmed=True)
    assert cm2["ok"] is False and cm2["code"] == "price_deviation_exceeded", cm2
    assert cm2["status_code"] == 409
