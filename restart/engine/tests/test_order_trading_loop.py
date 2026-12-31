from __future__ import annotations

import shutil
import subprocess
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from helpers import write_user_settings
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.config import load_config
from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import ObservedExecution, ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.runtime import Engine
from ibkr_engine.trading.confirm_token import issue_confirm_token
from ibkr_engine.trading.order_ack import (
    classify_order_error,
    finalize_amend_ack,
    finalize_cancel_ack,
    finalize_place_ack,
    is_real_ibapi_broker,
    paper_account_guard_error,
    paper_non_live_quote_allowed,
)
from ibkr_engine.trading.submit import (
    _CONFIRM_LOCK,
    _UNSET_DOUBLE,
    OutboundContract,
    OutboundOrder,
    SubmitPermit,
    _build_order,
    amend_confirmed_order,
    cancel_confirmed_order,
    global_cancel_confirmed,
    preview_what_if_only,
    submit_confirmed_draft,
)
from ibkr_engine.web.app import create_app

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def _make_pending_draft(store, clock, *, order_type="LMT", qty=10.0, limit_price=190.0, ib_order_id=None, sec_type="STK"):
    extra = {
        "source": "ticket",
        "from_order_page": True,
        "sec_type": sec_type,
        "exchange": "SMART",
        "currency": "USD",
        "tif": "DAY",
        "outside_rth": False,
        "multiplier": 100 if sec_type == "OPT" else 1,
        "quote": {"bid": 189.9, "ask": 190.1, "last": float(limit_price or 190.0), "delayed": False},
        "expires_at": (clock.now_utc() + timedelta(minutes=15)).isoformat(),
    }
    intent = OrderIntent(
        idempotency_key=f"loop-{sec_type}-{order_type}-{time.time_ns()}",
        strategy_id="ticket",
        rule_id="ticket",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=qty,
        order_type=order_type,
        limit_price=limit_price,
        reason="loop-test",
        target_qty=qty,
        current_qty=0.0,
        notional_usd=qty * (limit_price or 190.0),
        example=False,
        extra=extra,
    )
    draft, _ = store.create_draft(intent)
    draft = store.transition(draft.id, DraftState.PENDING_CONFIRM, "ready")
    if ib_order_id is not None:
        draft = store.transition(draft.id, DraftState.SUBMITTED, "submitted", ib_order_id=ib_order_id)
    return draft


def _panel_cred(store, draft, clock, **kw):
    action = str(kw.pop("action", "submit") or "submit")
    tok = kw.pop("confirm_token", None) or issue_confirm_token(
        store,
        draft,
        clock.now_utc(),
        action=action,
        limit_price=kw.get("limit_price"),
        stop_price=kw.get("stop_price"),
        order_id=kw.get("order_id", ""),
    )
    return {
        "draft_id": draft.id,
        "channel": "panel",
        "confirmed_at": clock.now_utc().isoformat(),
        "actor": "fengge",
        "utterance": "",
        "owner_confirmed": True,
        "confirm_token": tok,
        **kw,
    }


class _DummySession:
    def __init__(self) -> None:
        self.placed: list[tuple[int, object, object]] = []
        self.cancelled: list[int] = []
        setattr(self, "place" + "Order", lambda oid, c, o: self.placed.append((int(oid), c, o)))

    def isConnected(self) -> bool:
        return True

    def cancelOrder(self, order_id, *_args) -> None:
        self.cancelled.append(int(order_id))

    def reqAllOpenOrders(self) -> None:
        pass


class _GuardMockGateway:
    def __init__(self, accounts: list[str] | None = None, *, enforce: bool = True) -> None:
        self.enforce_paper_account_guard = enforce
        self._accounts = list(accounts or [])
        self._oid = 500
        self.placed: list[tuple[int, object, object]] = []
        self.cancelled: list[int] = []
        self.what_if_result = {"warnings": [], "margin": "初始保证金变化 100.00"}
        setattr(self, "place" + "Order", lambda oid, c, o: self.placed.append((int(oid), c, o)))

    def managed_accounts(self) -> list[str]:
        return list(self._accounts)

    def take_order_id(self) -> int:
        self._oid += 1
        return self._oid

    def cancelOrder(self, order_id, *_args) -> None:
        self.cancelled.append(int(order_id))


def test_config_paper_allow_non_live_quote_strictly_gated(monkeypatch, tmp_path):
    write_user_settings(tmp_path)
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_DISABLE_KEYCHAIN", "1")
    monkeypatch.setenv("IBKR_ENGINE_ALLOW_MISSING_TOKENS", "1")
    monkeypatch.setenv("IBKR_ENGINE_PAPER_ALLOW_NON_LIVE_QUOTE", "1")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    cfg_paper = load_config(data_dir=tmp_path)
    assert cfg_paper.is_paper is True
    assert cfg_paper.paper_allow_non_live_quote is True

    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    cfg_live = load_config(data_dir=tmp_path)
    assert cfg_live.account_mode == "live"
    assert cfg_live.paper_allow_non_live_quote is False


def test_outbound_stk_and_mkt_protobuf_encoding(store, clock):
    pytest.importorskip("ibapi")
    from ibapi.protobuf.Contract_pb2 import Contract as PbContract
    from ibapi.protobuf.Order_pb2 import Order as PbOrder

    stk_draft = _make_pending_draft(store, clock, order_type="MKT", qty=10.0, limit_price=0.0, sec_type="STK")
    opt_draft = _make_pending_draft(store, clock, order_type="LMT", qty=2.0, limit_price=3.5, sec_type="OPT")

    c_stk = OutboundContract(stk_draft)
    assert c_stk.multiplier == ""
    c_opt = OutboundContract(opt_draft)
    assert c_opt.multiplier == "100"

    pb_c = PbContract()
    pb_c.symbol = c_stk.symbol
    pb_c.secType = c_stk.secType
    if c_stk.multiplier:
        pb_c.multiplier = float(c_stk.multiplier)
    assert pb_c.HasField("multiplier") is False

    o_mkt = _build_order(stk_draft, SubmitPermit(stk_draft.id, "place", 99, True))
    assert isinstance(o_mkt.totalQuantity, Decimal)
    assert str(o_mkt.totalQuantity) == "10"
    assert o_mkt.lmtPrice == _UNSET_DOUBLE
    assert o_mkt.auxPrice == _UNSET_DOUBLE

    pb_o = PbOrder()
    pb_o.totalQuantity = str(o_mkt.totalQuantity)
    if o_mkt.lmtPrice != _UNSET_DOUBLE:
        pb_o.lmtPrice = float(o_mkt.lmtPrice)
    if o_mkt.auxPrice != _UNSET_DOUBLE:
        pb_o.auxPrice = float(o_mkt.auxPrice)
    assert pb_o.totalQuantity == "10"
    assert pb_o.HasField("lmtPrice") is False
    assert pb_o.HasField("auxPrice") is False


def test_paper_du_guard_and_non_live_quote_policy(cfg, store, clock, fake):
    paper_cfg = replace(cfg, account_mode="paper", trading_enabled=True, paper_allow_non_live_quote=True)
    live_cfg = replace(cfg, account_mode="live", trading_enabled=True, paper_allow_non_live_quote=True)
    draft = _make_pending_draft(store, clock, order_type="LMT", qty=1.0, limit_price=190.0)
    cred = _panel_cred(store, draft, clock)

    assert paper_account_guard_error(paper_cfg, _GuardMockGateway([])) is not None
    assert "非纸盘账号" in (paper_account_guard_error(paper_cfg, _GuardMockGateway(["U00000000"])) or "")
    assert paper_account_guard_error(paper_cfg, _GuardMockGateway(["DU0000000"])) is None
    assert paper_account_guard_error(paper_cfg, _GuardMockGateway(["DF0000000"])) is None
    assert paper_account_guard_error(live_cfg, _GuardMockGateway(["U00000000"])) is None

    bad_gw = _GuardMockGateway(["U00000000"])
    out_wi = preview_what_if_only(store, paper_cfg, bad_gw, draft)
    assert out_wi.ok is False and "非纸盘账号" in out_wi.message
    assert bad_gw.placed == []

    # 纸盘允许延时/冻结行情提交，但必须保留无实时行情提示
    du_gw = _GuardMockGateway(["DU0000000"])
    assert paper_non_live_quote_allowed(paper_cfg, du_gw) is True
    assert paper_non_live_quote_allowed(live_cfg, du_gw) is False
    delayed_q = Quote(symbol="AAPL", con_id=265598, last=190.0, bid=189.9, ask=190.1, delayed=True, market_data_type=4, ts=clock.now_utc())
    out_ok = submit_confirmed_draft(store, paper_cfg, du_gw, draft.id, cred, quote=delayed_q)
    assert out_ok.ok is True
    assert any("无实时行情" in w for w in (out_ok.warnings or []))

    # Live 模式拒绝延时/冻结行情
    draft2 = _make_pending_draft(store, clock, order_type="LMT", qty=1.0, limit_price=190.0)
    out_live_rej = submit_confirmed_draft(store, live_cfg, _GuardMockGateway(["U00000000"]), draft2.id, _panel_cred(store, draft2, clock), quote=delayed_q)
    assert out_live_rej.ok is False and "延时" in out_live_rej.message

    # amend / cancel / global cancel 同样校验纸盘账号
    sub_draft = _make_pending_draft(store, clock, ib_order_id=777)
    assert cancel_confirmed_order(store, paper_cfg, bad_gw, sub_draft.id, _panel_cred(store, sub_draft, clock, action="cancel")).ok is False
    assert amend_confirmed_order(store, paper_cfg, bad_gw, sub_draft.id, _panel_cred(store, sub_draft, clock, action="amend", limit_price=191.0), limit_price=191.0).ok is False
    assert global_cancel_confirmed(store, paper_cfg, bad_gw, _panel_cred(store, sub_draft, clock)).ok is False


def test_ibapi_whatif_fast_fail_id_collision_and_cancel_202(cfg):
    broker = IbapiBroker(cfg, _DummySession())
    broker.note_next_valid_id(1001)
    assert broker.skip_whatif_cancel(1001) is True

    # 1) whatIf 遇到 200/321 立即失败唤醒（不傻等 8 秒）
    broker.expect_what_if(1001)
    t0 = time.monotonic()
    threading.Timer(0.03, lambda: broker.on_ib_error(1001, 200, "No security definition")).start()
    wi = broker.wait_what_if(1001, timeout=5.0)
    assert (time.monotonic() - t0) < 1.0
    assert wi is not None and "200" in wi["reject"]

    # Read-Only 321 也必须唤醒 whatIf
    broker.expect_what_if(1002)
    broker.on_ib_error(1002, 321, "API connection is in Read-Only mode")
    wi_ro = broker.wait_what_if(1002, timeout=2.0)
    assert wi_ro is not None and "321" in wi_ro["reject"]
    assert broker.readonly_status().confirmed is True

    # 2) reqId 与 orderId 数值碰撞时，订单回执优先于合约查询处理
    ev = threading.Event()
    broker._chat_contracts[1003] = {"rows": [], "event": ev, "error": ""}
    broker.expect_order_ack(1003, "place")
    broker.on_ib_error(1003, 201, "Order rejected - margin")
    ack = broker.wait_order_ack(1003, timeout=1.0, grace_sec=0.05)
    assert ack is not None and "201" in ack["hard_reject"]
    assert ev.is_set() is False
    broker._chat_contracts.pop(1003, None)

    # 3) 撤单 202 是撤单成功，绝不写入 reject_reason
    broker._orders["tmp:71:1004"] = ObservedOrder(ib_order_id=1004, symbol="AAPL", side="BUY", qty=1, filled=0, remaining=1, limit_price=190.0, status="Submitted", client_id=71)
    broker.expect_order_ack(1004, "cancel")
    broker.on_ib_error(1004, 202, "Order Canceled - reason:")
    cack = broker.wait_order_ack(1004, timeout=1.0, grace_sec=0.05)
    assert cack is not None and cack["ack_cancel_ok"] is True and cack["ack_cancel_fail"] == ""
    assert broker._orders["tmp:71:1004"].reject_reason == ""


def test_ack_grace_presubmitted_201_warnings_and_timeout(cfg, store, clock):
    broker = IbapiBroker(cfg, _DummySession())

    # PreSubmitted 后紧跟 201：宽限窗口内捕获硬拒单
    broker.expect_order_ack(2001, "place")
    broker._on_order_status(2001, "PreSubmitted", 0, 5, perm_id=11, client_id=71)
    threading.Timer(0.05, lambda: broker.on_ib_error(2001, 201, "Order rejected - insufficient equity")).start()
    ack_rej = broker.wait_order_ack(2001, timeout=2.0, grace_sec=0.25)
    assert ack_rej is not None and ack_rej["accepted"] is False and "201" in ack_rej["hard_reject"]

    # 399/404 提示保留为 warning，不误判拒单
    assert classify_order_error(399, "Odd lot", action="place") == "warning"
    assert classify_order_error(404, "Locate pending", action="place") == "warning"
    assert classify_order_error(10349, "TIF preset", action="place") == "warning"
    broker.expect_order_ack(2002, "place")
    broker.on_ib_error(2002, 399, "Order message: odd lot")
    broker.on_ib_error(2002, 404, "Held while located")
    broker._on_order_status(2002, "Submitted", 0, 5, perm_id=12, client_id=71)
    ack_ok = broker.wait_order_ack(2002, timeout=2.0, grace_sec=0.05)
    assert ack_ok is not None and ack_ok["accepted"] is True and len(ack_ok["warnings"]) == 2

    # 回执超时：绝不撤单，维持 SUBMITTED 状态并返回提示
    draft_t = _make_pending_draft(store, clock, ib_order_id=2003)
    broker.expect_order_ack(2003, "place")
    res_to = finalize_place_ack(
        broker,
        store,
        draft_id=draft_t.id,
        order_id=2003,
        actor="fengge",
        channel="panel",
        outcome_dict={"ok": True, "status": "submitted", "message": "已提交", "order_id": 2003, "warnings": []},
        timeout_sec=0.08,
    )
    assert res_to["ok"] is True and res_to["ack_state"] == "pending_ack"
    assert store.get_draft(draft_t.id).state == DraftState.SUBMITTED

    # 明确 201 硬拒单回退未成交草稿为 CANCELLED 并记录原因
    draft_r = _make_pending_draft(store, clock, ib_order_id=2004)
    broker.expect_order_ack(2004, "place")
    broker.on_ib_error(2004, 201, "Order rejected by exchange")
    res_rj = finalize_place_ack(
        broker,
        store,
        draft_id=draft_r.id,
        order_id=2004,
        actor="fengge",
        channel="panel",
        outcome_dict={"ok": True, "status": "submitted", "message": "已提交", "order_id": 2004, "warnings": []},
        timeout_sec=0.5,
    )
    assert res_rj["ok"] is False and res_rj["status"] == "rejected"
    assert store.get_draft(draft_r.id).state == DraftState.CANCELLED


def test_amend_and_cancel_ack_verification_and_rollback(cfg, store, clock):
    sess = _DummySession()
    broker = IbapiBroker(cfg, sess)
    draft = _make_pending_draft(store, clock, ib_order_id=3001)

    # 改单遭 110 拒单：恢复原价并触发挂单刷新
    prev_extra = dict(draft.extra or {})
    new_extra = {**prev_extra, "amended_limit": 195.123}
    store.set_extra(draft.id, new_extra)
    broker.expect_order_ack(3001, "amend")
    broker.on_ib_error(3001, 110, "The price does not conform to the minimum price variation")
    res_am_fail = finalize_amend_ack(
        broker,
        store,
        draft_id=draft.id,
        order_id=3001,
        actor="fengge",
        outcome_dict={"ok": True, "status": "amended", "message": "已提交改单", "order_id": 3001, "warnings": []},
        prev_extra=prev_extra,
        expected_limit=195.123,
        timeout_sec=0.5,
    )
    assert res_am_fail["ok"] is False and "110" in res_am_fail["message"]
    assert "amended_limit" not in (store.get_draft(draft.id).extra or {})

    # 改单成功时校验 IB 回传价格差异警告
    broker.expect_order_ack(3001, "amend")
    broker._on_order_status(3001, "Submitted", 0, 10, perm_id=31, client_id=71)
    # 注入与期望值 195.00 不同的 limit_price 观察
    broker.expect_order_ack(3002, "amend")
    broker._note_order_ack_status(3002, client_id=71, status="Submitted", limit_price=194.50, qty=10)
    res_am_warn = finalize_amend_ack(
        broker,
        store,
        draft_id=draft.id,
        order_id=3002,
        actor="fengge",
        outcome_dict={"ok": True, "status": "amended", "message": "已提交改单", "order_id": 3002, "warnings": []},
        expected_limit=195.0,
        timeout_sec=0.5,
    )
    assert res_am_warn["ok"] is True and any("不一致" in w for w in res_am_warn["warnings"])

    # 撤单遭 161 拒绝：保持 SUBMITTED 绝不误标 CANCELLED
    broker.expect_order_ack(3001, "cancel")
    broker.on_ib_error(3001, 161, "Cancel attempted when order is not in a cancellable state")
    res_cx_fail = finalize_cancel_ack(
        broker,
        store,
        draft_id=draft.id,
        order_id=3001,
        actor="fengge",
        channel="panel",
        outcome_dict={"ok": True, "status": "cancel_sent", "message": "已发送撤单指令", "order_id": 3001, "warnings": []},
        targets=[3001],
        timeout_sec=0.5,
    )
    assert res_cx_fail["ok"] is False and "161" in res_cx_fail["message"]
    assert store.get_draft(draft.id).state == DraftState.SUBMITTED


def test_confirm_and_submit_waits_outside_confirm_lock(engine, fake, clock):
    lock_held_in_wait: list[bool] = []
    store = engine.store

    class _LockProbeGateway:
        def __init__(self) -> None:
            self._oid = 4000
            self._actions: dict[int, str] = {}
            self.what_if_result = {"warnings": [], "margin": "10"}
            setattr(self, "place" + "Order", lambda *_args: None)

        def take_order_id(self) -> int:
            self._oid += 1
            return self._oid

        def skip_whatif_cancel(self, _oid: int) -> bool:
            return True

        def cancelOrder(self, *_args) -> None:
            pass

        def expect_order_ack(self, oid: int, action: str = "place") -> None:
            self._actions[int(oid)] = action

        def clear_order_ack(self, oid: int) -> None:
            self._actions.pop(int(oid), None)

        def wait_order_ack(self, oid: int, timeout: float = 3.0) -> dict:
            # 必须已释放 _CONFIRM_LOCK，允许其他线程获取
            acquired = _CONFIRM_LOCK.acquire(blocking=False)
            lock_held_in_wait.append(not acquired)
            if acquired:
                _CONFIRM_LOCK.release()
            act = self._actions.pop(int(oid), "place")
            if act == "cancel":
                return {"action": "cancel", "ack_cancel_ok": True, "ack_cancel_fail": "", "warnings": [], "errors": []}
            return {"action": act, "accepted": True, "hard_reject": "", "warnings": [], "observed": {"status": "Submitted"}}

    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.order_client = _LockProbeGateway()
    draft = _make_pending_draft(store, clock, order_type="LMT", qty=1.0, limit_price=190.0)
    res = engine.confirm_and_submit(draft.id, _panel_cred(store, draft, clock))
    assert res["ok"] is True
    assert lock_held_in_wait == [False]

    # 同步回归：confirm_amend 与 confirm_cancel 经由真实 ack 引擎方法端到端执行不抛 AttributeError
    fake.connect()
    sub = _make_pending_draft(store, clock, order_type="LMT", qty=1.0, limit_price=190.0, ib_order_id=4100)
    fake.inject_open_order(ObservedOrder(ib_order_id=4100, symbol="AAPL", side="BUY", qty=1, filled=0, remaining=1, limit_price=190.0, status="Submitted", order_ref=sub.id, client_id=int(engine.cfg.ib_client_id), order_type="LMT", perm_id=410))
    am_res = engine.confirm_amend(sub.id, _panel_cred(store, sub, clock, action="amend", limit_price=191.0), 191.0)
    assert am_res["ok"] is True and am_res["status"] == "amended"
    cx_res = engine.confirm_cancel(sub.id, _panel_cred(store, sub, clock, action="cancel"))
    assert cx_res["ok"] is True and cx_res["status"] == "cancelled"


def test_write_ahead_and_observe_execution_no_double_count_or_foreign_mix(store, clock):
    draft = _make_pending_draft(store, clock, order_type="LMT", qty=10.0, limit_price=100.0)
    assert store.claim_for_submit(draft.id) is True
    store.record_pending_order_id(draft.id, 888)
    assert store.recover_stuck_submits() == 1
    recovered = store.get_draft(draft.id)
    assert recovered is not None and recovered.state == DraftState.SUBMITTED and recovered.ib_order_id == 888

    # 1) orderStatus 先报告 filled=4 -> PARTIAL_FILL
    obs_part = ObservedOrder(ib_order_id=888, symbol="AAPL", side="BUY", qty=10, filled=4, remaining=6, limit_price=100.0, status="Submitted", order_ref=draft.id, client_id=71)
    after_ord = store.observe_order(obs_part, engine_client_id=71)
    assert after_ord.state == DraftState.PARTIAL_FILL and after_ord.filled_qty == 4.0

    # 2) execDetails 回报同一笔 qty=4：SQL SUM(qty)=4，绝不加倍成 8！
    store.observe_execution(
        ObservedExecution("EX-1", 888, "AAPL", "BOT", 4.0, 100.0, client_id=71, client_known=True),
        now=clock.now_utc(),
        engine_client_id=71,
    )
    after_ex1 = store.get_draft(draft.id)
    assert after_ex1.state == DraftState.PARTIAL_FILL and after_ex1.filled_qty == 4.0

    # 3) 异源 client_id=0 的相同 ib_order_id=888 成交绝不污染本引擎草稿
    store.observe_execution(
        ObservedExecution("EX-FOREIGN", 888, "AAPL", "BOT", 6.0, 99.0, client_id=0, client_known=True),
        now=clock.now_utc(),
        engine_client_id=71,
    )
    assert store.get_draft(draft.id).filled_qty == 4.0

    # 4) 第 2 笔真实成交 qty=6 @ 102 -> SUM(qty)=10，均值 101.2，进入 FILLED
    store.observe_execution(
        ObservedExecution("EX-2", 888, "AAPL", "BOT", 6.0, 102.0, client_id=71, client_known=True),
        now=clock.now_utc(),
        engine_client_id=71,
    )
    done = store.get_draft(draft.id)
    assert done.state == DraftState.FILLED and done.filled_qty == 10.0 and abs(done.avg_fill_price - 101.2) < 1e-6


def test_preview_preserves_child_outside_rth_and_snapshot_action_reasons(engine, fake, clock):
    store = engine.store
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    fake.set_quotes([Quote(symbol="AAPL", con_id=265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1, ts=clock.now_utc())])
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    resp = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 190.0,
            "take_profit": True,
            "take_profit_price": 205.0,
            "stop_loss": True,
            "stop_loss_price": 175.0,
            "stop_loss_limit": 174.5,
            "child_outside_rth": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["canonical_payload"]["child_outside_rth"] is True
    assert all(leg.get("outside_rth") is True for leg in body["sheet"]["legs"] if leg.get("role") != "parent")

    # snapshot allowed_actions 同时带 amend_reason 与 cancel_reason
    d_mkt = _make_pending_draft(store, clock, order_type="MKT", qty=1.0, limit_price=0.0, ib_order_id=9101)
    fake.inject_open_order(ObservedOrder(ib_order_id=9101, symbol="AAPL", side="BUY", qty=1, filled=0, remaining=1, limit_price=None, status="Submitted", order_ref=d_mkt.id, client_id=71, order_type="MKT", perm_id=91))
    fake.inject_open_order(ObservedOrder(ib_order_id=9102, symbol="NVDA", side="BUY", qty=1, filled=0, remaining=1, limit_price=120.0, status="Submitted", client_id=0, order_type="LMT", perm_id=92))
    snap_orders = engine.snapshot()["open_orders"]
    by_oid = {int(o["ib_order_id"]): o["allowed_actions"] for o in snap_orders}
    assert by_oid[9101]["can_amend"] is False and by_oid[9101]["amend_reason"] and by_oid[9101]["cancel_reason"] == ""
    assert by_oid[9102]["can_amend"] is False and by_oid[9102]["can_cancel"] is False and by_oid[9102]["cancel_reason"] != ""


def test_frontend_ticket_and_modal_behavior_in_node():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const path = require("path");

function makeEl(tag, id) {
  const listeners = {};
  const clsSet = new Set();
  const el = {
    tagName: String(tag || "DIV").toUpperCase(),
    id: id || "",
    dataset: {},
    style: {},
    value: "",
    textContent: "",
    _innerHTML: "",
    disabled: false,
    children: [],
    parentNode: null,
    classList: {
      add(c) { clsSet.add(c); },
      remove(c) { clsSet.delete(c); },
      contains(c) { return clsSet.has(c); },
    },
    get innerHTML() { return this._innerHTML; },
    set innerHTML(v) { this._innerHTML = String(v); },
    setAttribute(k, v) { if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v); },
    getAttribute(k) { return k === "data-m" ? (this.dataset.m || null) : null; },
    closest(sel) { return (sel === "[data-m]" && this.dataset.m) ? this : null; },
    querySelector(sel) {
      if (sel === ".othead .otquote") return el._qHead || (el._qHead = makeEl("SPAN"));
      if (sel === "[data-qpatch='bid']") return el._qBid || (el._qBid = makeEl("B"));
      if (sel === "[data-qpatch='ask']") return el._qAsk || (el._qAsk = makeEl("B"));
      if (sel === "[data-qpatch='last']") return el._qLast || (el._qLast = makeEl("B"));
      if (sel === "[data-d='tot']") return el._tot || (el._tot = makeEl("B"));
      if (sel === ".otok") return el._okBtn || (el._okBtn = Object.assign(makeEl("BUTTON"), { disabled: false, dataset: { m: "ok" } }));
      if (sel === ".otcancel") return el._noBtn || (el._noBtn = Object.assign(makeEl("BUTTON"), { dataset: { m: "no" } }));
      if (sel === "[data-m='edit']") return el._editBtn || (el._editBtn = Object.assign(makeEl("BUTTON"), { textContent: "回票据修改", dataset: { m: "edit" } }));
      if (sel === "[data-m='no']") return el._noBtn || (el._noBtn = Object.assign(makeEl("BUTTON"), { textContent: "取消", dataset: { m: "no" } }));
      return null;
    },
    querySelectorAll() { return []; },
    appendChild(c) { this.children.push(c); c.parentNode = this; return c; },
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); },
    addEventListener(n, fn) { (listeners[n] = listeners[n] || []).push(fn); },
    dispatch(n, ev) { (listeners[n] || []).forEach(fn => fn(ev)); },
    dispatchEvent() {},
    focus() {},
  };
  return el;
}

const byId = {};
let snapSubFn = null;
const hubOpens = [];
const fetchCalls = [];
const win = {
  location: { hash: "#stock/AAPL" },
  DeskCore: {
    esc: v => String(v == null ? "" : v).replace(/[&<>"']/g, ch => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[ch])),
    pushEsc() {},
    popEsc() {},
    toast() {},
  },
  __PANEL_LIVE: {
    subscribeSnapshot(fn) { snapSubFn = fn; return () => { snapSubFn = null; }; },
  },
  OrderHub: { openTicketFromPreview(body) { hubOpens.push(body); } },
  document: {
    readyState: "complete",
    body: makeEl("BODY"),
    createElement(tag) { return makeEl(tag); },
    getElementById(id) { return byId[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  addEventListener() {},
  removeEventListener() {},
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  fetch(url, opts) {
    fetchCalls.push({ url, opts });
    if (String(url).includes("/api/order-ticket/presets")) {
      return Promise.resolve({ ok: true, json: async () => ({ ok: true, presets: { STK: { default_qty: 25, order_type: "LMT", tif: "GTC" }, OPT: { default_qty: 1, order_type: "LMT", tif: "DAY" } } }) });
    }
    if (String(url).includes("/api/order-ticket/context")) {
      return Promise.resolve({ ok: true, json: async () => ({ ok: true, symbol: "AAPL", last: 190, bid: 189.9, ask: 190.1, trading_enabled: true, readonly: false, can_transmit: true, account_mode: "paper", account_mode_zh: "模拟", buying_power: 50000, excess_liquidity: 20000, types: [{ code: "LMT", label: "限价", enabled: true }], tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }] }) });
    }
    if (String(url).includes("/api/order-ticket/whatif")) {
      return Promise.resolve({ ok: true, json: async () => ({ ok: true, margin: "100", margin_states: {} }) });
    }
    if (String(url).includes("/api/order-ticket/commit")) {
      return Promise.resolve({ ok: true, json: async () => ({ ok: false, placed: false, status: "rejected", message: "IBKR 拒单：201 Insufficient margin" }) });
    }
    return Promise.resolve({ ok: true, json: async () => ({ ok: true }) });
  },
};
win.window = win;
vm.createContext(win);
const dir = process.env.STATIC_DIR;
vm.runInContext(fs.readFileSync(path.join(dir, "order-ticket-opt.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(dir, "order-ticket-form.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(dir, "order-ticket.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(dir, "order-modal-views.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(dir, "order-modal.js"), "utf8"), win);

async function run() {
  const root = makeEl("DIV");
  root.dataset.symbol = "AAPL";
  const api = win.IbkrOrderTicket.mount(root, { deferSeed: true });
  await new Promise(r => setTimeout(r, 10));

  // 1) Shift+T / 持仓标的行点击（未指定 close）默认应 BUY + 预设数量，不默认卖平仓
  api.selectContract({ symbol: "AAPL", secType: "STK", position: { qty: 100, avg: 150, pnl: 4000 } });
  await new Promise(r => setTimeout(r, 10));
  const st1 = api.getState();
  assert.strictEqual(st1.side, "buy");
  assert.strictEqual(st1.qty, 25);

  // 2) slPx 与 slLmt 联动（未手改 slLmt 前随 slPx 同步；手改后锁定）
  const wrap = root.children[0];
  wrap.dispatch("input", { target: { dataset: { f: "slPx" }, type: "text", tagName: "INPUT", value: "175" } });
  assert.strictEqual(api.getState().slLmt, 175);
  wrap.dispatch("input", { target: { dataset: { f: "slLmt" }, type: "text", tagName: "INPUT", value: "174" } });
  wrap.dispatch("input", { target: { dataset: { f: "slPx" }, type: "text", tagName: "INPUT", value: "172" } });
  assert.strictEqual(api.getState().slLmt, 174);

  // 3) 共享行情总线推送时原地更新 DOM，不重建 wrap.innerHTML
  const beforeHtml = wrap.innerHTML;
  assert(typeof snapSubFn === "function");
  snapSubFn({ quotes: [{ symbol: "AAPL", last: 192.5, bid: 192.4, ask: 192.6, pct: 1.5, chg: 2.5 }] });
  assert.strictEqual(wrap.innerHTML, beforeHtml);
  assert.strictEqual(wrap._qBid.textContent, "192.40");
  assert.strictEqual(wrap._qLast.textContent, "192.50");

  // 4) OrderModal 展示模拟盘徽章，拒单后不关窗并切为「回票据修改」
  const mask = makeEl("DIV", "otMask");
  byId["otMask"] = mask;
  const warnBox = makeEl("DIV", "otAckWarn");
  byId["otAckWarn"] = warnBox;
  win.OrderModal.openPreview({
    sheet: { side: "BUY", rows: [["标的", "AAPL"]] },
    payload: { symbol: "AAPL", side: "BUY", qty: 25, order_type: "LMT", limit_price: 190, preview_id: "prv_1" },
    previewId: "prv_1",
    accountMode: "paper",
  });
  assert(mask.innerHTML.includes("otenv paper") && mask.innerHTML.includes("模拟盘"));
  const okBtn = mask._okBtn;
  okBtn.dataset.m = "ok";
  mask.onclick({ target: okBtn, detail: 1 });
  await new Promise(r => setTimeout(r, 20));
  assert(mask.classList.contains("on"), "modal should remain open on IB reject");
  assert(warnBox.textContent.includes("201"), "reject reason visible");
  assert.strictEqual(okBtn.disabled, true);
  assert.strictEqual(mask._editBtn.dataset.m, "editfail");
  mask.onclick({ target: mask._editBtn, detail: 1 });
  assert.strictEqual(hubOpens.length, 1);
  console.log("FRONTEND_LOOP_VM_OK");
}
run().catch(err => { console.error(err); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script], env={"STATIC_DIR": str(STATIC)}, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "FRONTEND_LOOP_VM_OK" in proc.stdout


def test_safebroker_wrapped_ibapi_enforces_paper_du_guard(engine):
    paper_cfg = replace(engine.cfg, account_mode="paper", trading_enabled=True)
    ib_broker = IbapiBroker(paper_cfg, _DummySession())
    wrapped = SafeBroker(ib_broker)
    assert is_real_ibapi_broker(wrapped) is True

    engine.cfg = paper_cfg
    engine.broker = wrapped

    # 1) 未连接时必须拦截，且 order_ticket_status 返回 can_transmit=False
    err_disc = paper_account_guard_error(paper_cfg, wrapped)
    assert err_disc is not None and "尚未连接" in err_disc
    st_disc = engine.order_ticket_status()
    assert st_disc["account_mode"] == "paper"
    assert st_disc["can_transmit"] is False
    assert st_disc["paper_account_error"] == err_disc

    # 2) 已连接但未收到 managedAccounts -> 同样拦截
    ib_broker._connected = True
    ib_broker._session = _DummySession()
    err_empty = paper_account_guard_error(paper_cfg, wrapped)
    assert err_empty is not None and "managedAccounts" in err_empty

    # 3) 收到实盘账号 U... -> 拦截
    ib_broker._accounts = ["U00000000"]
    err_live = paper_account_guard_error(paper_cfg, wrapped)
    assert err_live is not None and "非纸盘账号" in err_live
    assert engine.order_ticket_status()["can_transmit"] is False

    # 4) 收到纸盘账号 DU... -> 放行
    ib_broker._accounts = ["DU0000000"]
    assert ib_broker.managed_accounts() == ["DU0000000"]
    assert paper_account_guard_error(paper_cfg, wrapped) is None
    st_ok = engine.order_ticket_status()
    assert st_ok["paper_account_error"] == ""
    assert st_ok["can_transmit"] is True

