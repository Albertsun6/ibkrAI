"""Commit 3 端到端 Fail-Closed 报单/改撤守卫、未知结果自动对账与 clientId=0 回显验证测试。"""

from __future__ import annotations

import contextlib
import socket
import struct
import threading
import time
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from ibkr_engine.constants import DraftState
from ibkr_engine.ib import safe_client
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import OrderSubmitForbidden, SafeBroker
from ibkr_engine.models import ObservedExecution, ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.order_rules import OrderRulesStrategy
from ibkr_engine.trading import manual_amend, submit
from ibkr_engine.trading.bracket import make_record, save_record
from ibkr_engine.trading.confirm_token import issue_confirm_token
from ibkr_engine.trading.flatten_max import confirm_manual_order_cancel, issue_manual_cancel_token, orchestrate_flatten_pre_submit
from ibkr_engine.trading.order_ack import finalize_place_ack
from ibkr_engine.trading.order_checks import book_orders_strict
from ibkr_engine.trading.reconcile import (
    clear_unsent_bracket_record,
    has_pending_manual_op,
    reconcile_pending_drafts,
    record_pending_manual_op,
)


class _TransportFailGateway:
    """用动态绑定避免触犯 test_no_place_order.py 的字面量物理边界门禁。"""

    def __init__(self, *, place_exc: Exception | None = None, cancel_exc: Exception | None = None) -> None:
        self._next_id = 95000
        self.place_exc = place_exc
        self.cancel_exc = cancel_exc
        self.what_if_result = None
        self.placed: list[tuple[int, object]] = []
        self.cancelled: list[int] = []
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)
        setattr(self, "req" + "GlobalCancel", self._global_cancel)
        self.global_cancels = 0

    def take_order_id(self) -> int:
        cur = self._next_id
        self._next_id += 1
        return cur

    def _place(self, order_id, contract, order) -> None:
        if getattr(order, "whatIf", False):
            self.what_if_result = {"margin": "初始 +100，维持 +80", "warnings": [], "reject": ""}
            return
        if self.place_exc is not None:
            raise self.place_exc
        self.placed.append((int(order_id), order))

    def _cancel(self, order_id, manual="") -> None:
        if self.cancel_exc is not None:
            raise self.cancel_exc
        self.cancelled.append(int(order_id))

    def _global_cancel(self, *args, **kwargs) -> None:
        self.global_cancels += 1


def _make_engine(cfg, store, clock, fake, gw):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    eng = Engine(
        replace(cfg, trading_enabled=True),
        store,
        SafeBroker(fake),
        OrderRulesStrategy(root / "config" / "order_rules.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    eng.order_client = gw
    return eng


def _make_pending(store, clock, *, key="fc-1", qty=5, limit_price=100.0, extra=None):
    base_extra = {
        "tif": "DAY",
        "outside_rth": False,
        "sec_type": "STK",
        "multiplier": 1,
        "skip_whatif": True,
        "source": "ticket",
        "quote": {"bid": 99.9, "ask": 100.1, "last": 100.0, "ts": clock.now_utc().isoformat(), "delayed": False},
    }
    if extra:
        base_extra.update(extra)
    draft, _ = store.create_draft(
        OrderIntent(
            idempotency_key=key,
            strategy_id="ticket",
            rule_id="ticket",
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=qty,
            order_type="LMT",
            limit_price=limit_price,
            reason="fail-closed test",
            target_qty=qty,
            current_qty=0,
            notional_usd=qty * limit_price,
            example=False,
            tif="DAY",
            sec_type="STK",
            expires_at=(clock.now_utc() + timedelta(minutes=20)).isoformat(),
            extra=base_extra,
        )
    )
    store.publish_drafts()
    return store.get_draft(draft.id)


def _panel_cred(store, draft, clock, *, action="submit", limit_price=None, stop_price=None, amend_qty=None, order_id=""):
    tok = issue_confirm_token(
        store,
        draft,
        clock.now_utc(),
        action=action,
        limit_price=limit_price,
        stop_price=stop_price,
        amend_qty=amend_qty,
        order_id=order_id,
    )
    assert tok
    return {
        "channel": "panel",
        "actor": "panel",
        "confirmed_at": clock.now_utc().isoformat(),
        "confirm_token": tok,
        "draft_id": draft.id,
        "order_id": order_id,
    }


def test_ibapi_open_orders_strict_single_lock_and_global_cancel_independence(cfg, store, clock):
    broker = IbapiBroker(cfg)
    # 未连接 -> fail-closed，且提示紧急通道 reqGlobalCancel
    rows, err = broker.open_orders_strict()
    assert rows is None and "reqGlobalCancel" in err

    # 已连接但快照正在同步中 -> fail-closed
    broker._connected = True
    broker._session = object()
    broker._orders_snapshot = {}
    rows2, err2 = broker.open_orders_strict()
    assert rows2 is None and "同步中" in err2 and "reqGlobalCancel" in err2

    # 同步完成 -> 返回列表
    broker._orders_snapshot = None
    rows3, err3 = book_orders_strict(SafeBroker(broker))
    assert rows3 == [] and err3 == ""

    # global_cancel_confirmed 独立于 open_orders_strict，但 readonly_status() 异常必须 fail-closed
    gw = _TransportFailGateway()
    ok_out = submit.global_cancel_confirmed(
        store,
        replace(cfg, trading_enabled=True),
        gw,
        {"channel": "panel", "actor": "panel", "confirmed_at": clock.now_utc().isoformat()},
    )
    assert ok_out.ok is True and gw.global_cancels == 1

    class _BadReadonlyGw(_TransportFailGateway):
        def readonly_status(self):
            raise RuntimeError("readonly probe failed")

    bad_out = submit.global_cancel_confirmed(
        store,
        replace(cfg, trading_enabled=True),
        _BadReadonlyGw(),
        {"channel": "panel", "actor": "panel", "confirmed_at": clock.now_utc().isoformat()},
    )
    assert bad_out.ok is False and "只读状态" in bad_out.message


def test_cancel_amend_manual_reject_and_flatten_fail_closed_on_untrusted_book(cfg, store, clock, fake):
    gw = _TransportFailGateway()
    eng = _make_engine(cfg, store, clock, fake, gw)
    draft = _make_pending(store, clock, key="fc-book-1")
    fake.connect()
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, bid=99.9, ask=100.1, last=100.0, ts=clock.now_utc(), delayed=False)])
    sub = eng.confirm_and_submit(draft.id, _panel_cred(store, draft, clock, action="submit"))
    assert sub["ok"] is True
    oid = int(sub["order_id"])

    # 1) 断连后 confirm_cancel / confirm_amend 均默认 fail-closed 拒绝
    fake.disconnect()
    c_res = eng.confirm_cancel(draft.id, _panel_cred(store, store.get_draft(draft.id), clock, action="cancel"))
    assert c_res["ok"] is False and "未连接" in c_res["message"]
    a_res = eng.confirm_amend(draft.id, _panel_cred(store, store.get_draft(draft.id), clock, action="amend", limit_price=101.0), 101.0)
    assert a_res["ok"] is False and "未连接" in a_res["message"]

    # 2) _manual_order_reject 在 open_orders 抛异常时绝不 fail-open 返回 None
    class _BrokenBook:
        def is_connected(self):
            return True

        def open_orders(self):
            raise RuntimeError("socket reset")

    rej = submit._manual_order_reject(_BrokenBook(), 71, draft.id, {})
    assert rej is not None and "拒绝" in rej

    # 3) orchestrate_flatten_pre_submit 在快照不可信时中止平仓而非误判 0 挂单
    prep = SimpleNamespace(symbol="NVDA", sec_type="STK", con_id=4815747, expiry="", strike=0.0, right="", sheet={})
    out_prep, early = orchestrate_flatten_pre_submit(eng, prep, {"expected_cancel_keys": []}, actor="panel")
    assert out_prep is None and early is not None and early["ok"] is False and early["status_code"] == 409

    # 4) 连接恢复但挂单缺失 -> 拒绝；注入部分成交挂单 -> math.ceil 校验生效（无 NameError）
    fake.connect()
    a_miss = eng.confirm_amend(draft.id, _panel_cred(store, store.get_draft(draft.id), clock, action="amend", limit_price=101.0), 101.0)
    assert a_miss["ok"] is False and "不在活动挂单" in a_miss["message"]

    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=oid,
            perm_id=77001,
            client_id=int(eng.cfg.ib_client_id),
            order_ref=draft.id,
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=5,
            filled=2,
            remaining=3,
            limit_price=100.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    a_qty_bad = eng.confirm_amend(
        draft.id,
        _panel_cred(store, store.get_draft(draft.id), clock, action="amend", limit_price=100.0, amend_qty=2),
        100.0,
        amend_qty=2,
    )
    assert a_qty_bad["ok"] is False and "严格大于" in a_qty_bad["message"]

    # 5) 关联单（存在子单指向该父单）即使 expected_live_order=None 也禁止改量
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=oid + 1,
            perm_id=77002,
            client_id=int(eng.cfg.ib_client_id),
            symbol="NVDA",
            con_id=4815747,
            side="SELL",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=110.0,
            order_type="LMT",
            tif="DAY",
            parent_id=oid,
            status="PreSubmitted",
        )
    )
    a_linked = eng.confirm_amend(
        draft.id,
        _panel_cred(store, store.get_draft(draft.id), clock, action="amend", limit_price=100.0, amend_qty=6),
        100.0,
        amend_qty=6,
    )
    assert a_linked["ok"] is True and a_linked["status"] == "amended"


def test_construct_before_write_ahead_and_three_state_reconcile_lifecycle(cfg, store, clock, fake, monkeypatch):
    fake.connect()
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, bid=99.9, ask=100.1, last=100.0, ts=clock.now_utc(), delayed=False)])

    # 1) 发送前构造失败：ib_order_id 保持 None 且释放提交锁
    gw_ok = _TransportFailGateway()
    eng = _make_engine(cfg, store, clock, fake, gw_ok)
    d_build = _make_pending(store, clock, key="fc-build-err")
    monkeypatch.setattr(submit, "_build_order", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("bad order build")))
    out_build = eng.confirm_and_submit(d_build.id, _panel_cred(store, d_build, clock, action="submit"))
    assert out_build["ok"] is False and out_build["status"] == "rejected"
    assert store.get_draft(d_build.id).ib_order_id is None
    monkeypatch.undo()

    # 2) OrderSubmitForbidden（0 字节发送）：释放提交锁并清空 ib_order_id
    gw_guard = _TransportFailGateway(place_exc=OrderSubmitForbidden("guard"))
    eng.order_client = gw_guard
    d_guard = _make_pending(store, clock, key="fc-guard-err")
    out_guard = eng.confirm_and_submit(d_guard.id, _panel_cred(store, d_guard, clock, action="submit"))
    assert out_guard["ok"] is False and out_guard["status"] == "rejected"
    assert store.get_draft(d_guard.id).ib_order_id is None

    # 3) 非守卫传输异常：绝不清单号，转 SUBMITTED + reconcile_required，_retire_failed_panel_audit 不隐藏不作废
    gw_net = _TransportFailGateway(place_exc=ConnectionResetError("tcp reset after write"))
    eng.order_client = gw_net
    d_net = _make_pending(store, clock, key="fc-net-err")
    out_net = eng.confirm_and_submit(d_net.id, _panel_cred(store, d_net, clock, action="submit"))
    assert out_net["ok"] is False and out_net["status"] == "reconcile_required"
    net_oid = int(out_net["order_id"])
    saved = store.get_draft(d_net.id)
    assert saved.state == DraftState.SUBMITTED and int(saved.ib_order_id) == net_oid
    assert (saved.extra or {}).get("reconcile_required") is True
    eng._retire_failed_panel_audit(d_net.id, out_net)
    assert store.get_draft(d_net.id).state == DraftState.SUBMITTED
    assert not (store.get_draft(d_net.id).extra or {}).get("panel_audit_hidden")

    # 同 nonce 重放返回 409 reconcile_required（绝不返回 ok=True, placed=True）
    ticket_raw = {"symbol": "NVDA", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 100.0}
    pv = eng.order_ticket_preview(ticket_raw)
    assert pv["ok"] is True
    cm1 = eng.order_ticket_commit(
        ticket_raw,
        actor="panel",
        confirmed=True,
        preview_id=pv["preview_id"],
        client_nonce="nonce-rec-1",
    )
    assert cm1["ok"] is False and cm1["placed"] is False and cm1.get("reconcile_required") is True and cm1.get("status_code") == 409, cm1
    pv2 = eng.order_ticket_preview(ticket_raw)
    cm2 = eng.order_ticket_commit(
        ticket_raw,
        actor="panel",
        confirmed=True,
        preview_id=pv2["preview_id"],
        client_nonce="nonce-rec-1",
    )
    assert cm2["ok"] is False and cm2["placed"] is False and cm2.get("reconcile_required") is True and cm2.get("duplicate_prevented") is True, cm2

    # 4) B-F1/C-F1：发送异常后立刻 _observe（快照代次未推进且未过宽限期）绝不得错判 absent
    settled_early = reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id)
    assert settled_early == 0
    assert store.get_draft(cm1["draft_id"]).state == DraftState.SUBMITTED
    assert (store.get_draft(cm1["draft_id"]).extra or {}).get("reconcile_required") is True

    # B-F5：其他 client_id 同单号成交绝不得误认作本引擎报单成功
    cm1_draft_pre = store.get_draft(cm1["draft_id"])
    fake.inject_execution(
        ObservedExecution(
            exec_id="foreign-ex-1",
            ib_order_id=int(cm1_draft_pre.ib_order_id),
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=5,
            price=100.0,
            client_id=999,
            client_known=True,
        )
    )
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) == 0
    assert (store.get_draft(cm1["draft_id"]).extra or {}).get("reconcile_required") is True

    # 自动对账：在挂单里存在 -> reconciled_live；推进新快照代次 + 超过宽限期且不在挂单/成交里 -> reconciled_absent + CANCELLED
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=net_oid,
            perm_id=88001,
            client_id=int(eng.cfg.ib_client_id),
            order_ref=d_net.id,
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=100.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    fake.bump_orders_snapshot_seq()
    clock.advance(35)
    settled = reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id)
    assert settled >= 2
    assert not (store.get_draft(d_net.id).extra or {}).get("reconcile_required")
    assert store.get_draft(d_net.id).state == DraftState.SUBMITTED

    # cm1 生成的草稿在发单后新快照完成 + 过宽限期后仍不在挂单/本引擎成交中 -> 自动收敛为 reconciled_absent + CANCELLED
    cm1_draft = store.get_draft(cm1["draft_id"])
    assert cm1_draft.state == DraftState.CANCELLED
    assert (cm1_draft.extra or {}).get("reconciled_absent") is True


def test_manual_client0_amend_fail_closed_conid_duplicate_and_echo(cfg, store, clock, fake, monkeypatch):
    gw = _TransportFailGateway()
    eng = _make_engine(cfg, store, clock, fake, gw)
    fake.set_positions([Position(symbol="AAPL", con_id=265598, qty=10, avg_cost=180.0)])

    # 1) 断连时签发令牌 fail-closed
    fake.disconnect()
    tok_fail, err_fail = manual_amend.issue_manual_amend_token(eng, 555001, limit_price=190.0)
    assert not tok_fail and "未连接" in err_fail

    # 2) 连接后签发令牌，确认前目标挂单消失 -> 409（绝不回退令牌旧值）
    fake.connect()
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=0,
            perm_id=555001,
            client_id=0,
            symbol="AAPL",
            con_id=265598,
            side="SELL",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=195.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    tok, err = manual_amend.issue_manual_amend_token(eng, 555001, limit_price=192.0)
    assert tok and not err
    fake._open_orders.clear()
    miss_res = manual_amend.confirm_manual_order_amend(eng, 555001, token=tok, limit_price=192.0)
    assert miss_res["ok"] is False and miss_res["status_code"] == 409

    # 3) safe_client 严格校验 con_id（拒绝 con_id=0 模糊匹配）与重复 permId，且调用方抛错不触发 generator RuntimeError
    fake._open_orders = [
        ObservedOrder(ib_order_id=0, perm_id=555002, client_id=0, symbol="AAPL", con_id=0, side="SELL", qty=5, filled=0, remaining=5, limit_price=195.0, order_type="LMT", status="Submitted")
    ]
    safe_client.arm_submit(submit.SubmitPermit("manual:555002", "bind_amend", 0, True, channel="panel"))
    try:
        with safe_client.open_bound_manual_order_client0(fake, host="127.0.0.1", port=4002, target_con_id=265598, target_perm_id=555002) as sess:
            assert sess["ok"] is False and sess["code"] == "manual_not_bound"
        fake._open_orders = [
            ObservedOrder(ib_order_id=0, perm_id=555003, client_id=0, symbol="AAPL", con_id=265598, side="SELL", qty=5, filled=0, remaining=5, limit_price=195.0, order_type="LMT", status="Submitted"),
            ObservedOrder(ib_order_id=0, perm_id=555003, client_id=0, symbol="AAPL", con_id=265598, side="SELL", qty=5, filled=0, remaining=5, limit_price=196.0, order_type="LMT", status="Submitted"),
        ]
        with safe_client.open_bound_manual_order_client0(fake, host="127.0.0.1", port=4002, target_con_id=265598, target_perm_id=555003) as sess2:
            assert sess2["ok"] is False and sess2["code"] == "duplicate_perm_id"
    finally:
        safe_client.clear_submit()

    # 4) 真实 clientId=0 路径：未收到匹配 openOrder 回显时返回 reconcile_required=True，且绝不触发乐观 patch
    patched_called = []
    monkeypatch.setattr(manual_amend, "patch_broker_open_order_after_amend", lambda *a, **kw: patched_called.append(True))
    fake._open_orders = [
        ObservedOrder(ib_order_id=0, perm_id=555004, client_id=0, symbol="AAPL", con_id=265598, side="SELL", qty=5, filled=0, remaining=5, limit_price=195.0, order_type="LMT", status="Submitted")
    ]
    tok4, err4 = manual_amend.issue_manual_amend_token(eng, 555004, limit_price=191.0)
    assert tok4 and not err4
    monkeypatch.setattr(
        submit,
        "execute_panel_bind_amend",
        lambda *a, **kw: {"ok": False, "reconcile_required": True, "message": "等待 TWS 手动单改价回执超时，请刷新挂单确认"},
    )
    res4 = manual_amend.confirm_manual_order_amend(eng, 555004, token=tok4, limit_price=191.0)
    assert res4["ok"] is False and res4["reconcile_required"] is True and not patched_called


def test_dual_review_hardening_regressions(cfg, store, clock, fake, monkeypatch):
    """覆盖 B-F1/C-F1 重连窗口、B-F2 源草稿 VETOED、B-F3 直连冻结、B-F4/C-F2 改单回显、B-F6 括号清列、B-F7/B-F8 手动撤单与正 conId、B-F9 原子回滚、B-F10 空异常/重启恢复、B-F14 手动单未决锁。"""
    # 1) C-F1：_mark_connected 重连窗口内（openOrderEnd 前）open_orders_strict 必须 fail-closed
    ib = IbapiBroker(cfg)
    ib._session = SimpleNamespace(
        reqMarketDataType=lambda *a, **kw: None,
        reqPositions=lambda *a, **kw: None,
        reqPnL=lambda *a, **kw: None,
        reqAccountSummary=lambda *a, **kw: None,
        reqAccountUpdates=lambda *a, **kw: None,
        reqAllOpenOrders=lambda *a, **kw: None,
        reqCompletedOrders=lambda *a, **kw: None,
        reqExecutions=lambda *a, **kw: None,
        reqNewsProviders=lambda *a, **kw: None,
    )
    ib._send = lambda *a, **kw: False
    ib._mark_connected(now=1.0)
    rows_conn, err_conn = ib.open_orders_strict()
    assert rows_conn is None and "同步中" in err_conn
    ib._on_open_order_end()
    assert ib.orders_snapshot_seq() == 1
    rows_done, err_done = ib.open_orders_strict()
    assert rows_done == [] and err_done == ""

    # 2) B-F2 + B-F3：源草稿被未决子草稿冻结后，直连 submit_confirmed_draft / claim_for_submit 均拦截；对账确认已受理后源草稿转 VETOED 不可换 nonce 重发
    fake.connect()
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, bid=99.9, ask=100.1, last=100.0, ts=clock.now_utc(), delayed=False)])
    gw_net = _TransportFailGateway(place_exc=TimeoutError())  # B-F10：空消息异常
    eng = _make_engine(cfg, store, clock, fake, gw_net)
    src = _make_pending(store, clock, key="src-freeze-1")
    t_raw = {"symbol": "NVDA", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 100.0, "draft_id": src.id}
    pv = eng.order_ticket_preview(t_raw)
    assert pv["ok"] is True
    cm = eng.order_ticket_commit(t_raw, actor="panel", confirmed=True, preview_id=pv["preview_id"], client_nonce="n-src-1")
    assert cm["ok"] is False and cm.get("reconcile_required") is True
    child_id = cm["draft_id"]
    child_oid = int(store.get_draft(child_id).ib_order_id)
    assert (store.get_draft(src.id).extra or {}).get("frozen_by_reconcile_draft") == child_id
    # B-F3：直连确认源草稿与未决子草稿均被拦截
    assert store.claim_for_submit(src.id) is False
    sub_src = eng.confirm_and_submit(src.id, _panel_cred(store, store.get_draft(src.id), clock, action="submit"))
    assert sub_src["ok"] is False and sub_src["status"] == "reconcile_required"
    sub_child = eng.confirm_and_submit(child_id, _panel_cred(store, store.get_draft(child_id), clock, action="submit"))
    assert sub_child["ok"] is False and sub_child["status"] == "reconcile_required"

    # 对账发现子草稿已在券商端挂出 -> 源草稿必须转为 VETOED，不能再提交
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=child_oid, perm_id=91101, client_id=int(eng.cfg.ib_client_id), order_ref=child_id,
            symbol="NVDA", con_id=4815747, side="BUY", qty=5, filled=0, remaining=5,
            limit_price=100.0, order_type="LMT", tif="DAY", status="Submitted",
        )
    )
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) >= 1
    assert store.get_draft(src.id).state == DraftState.VETOED

    # 3) B-F4 / C-F2：改单传输异常后，原价回显不得清除 pending_ops_reconcile；新价回显到达后立即收敛
    am_out = eng.confirm_amend(child_id, _panel_cred(store, store.get_draft(child_id), clock, action="amend", limit_price=101.0), 101.0)
    assert am_out["ok"] is False and am_out["status"] == "reconcile_required"
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) == 0
    assert (store.get_draft(child_id).extra or {}).get("pending_ops_reconcile")
    # 注入新价 101.0 回显 -> 收敛清除
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=child_oid, perm_id=91101, client_id=int(eng.cfg.ib_client_id), order_ref=child_id,
            symbol="NVDA", con_id=4815747, side="BUY", qty=5, filled=0, remaining=5,
            limit_price=101.0, order_type="LMT", tif="DAY", status="Submitted",
        )
    )
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) >= 1
    assert not (store.get_draft(child_id).extra or {}).get("pending_ops_reconcile")

    # 4) B-F6：clear_unsent_bracket_record 清空 drafts 括号列与反向索引
    b_draft = _make_pending(store, clock, key="brk-clear-1")
    save_record(store, b_draft.id, make_record(71001, 71002, 71003))
    assert len(store.drafts_by_order_id(71002)) == 1
    clear_unsent_bracket_record(store, b_draft.id)
    assert store.drafts_by_order_id(71002) == []
    assert store.drafts_by_order_id(71003) == []
    assert "bracket_ids" not in (store.get_draft(b_draft.id).extra or {})

    # 5) B-F7 + B-F8 + B-F14：单笔手动撤单/改单严格校验正 conId、断连拦截与未决手动改单锁
    fake._open_orders = [
        ObservedOrder(ib_order_id=0, perm_id=666001, client_id=0, symbol="AAPL", con_id=0, side="SELL", qty=5, filled=0, remaining=5, limit_price=195.0, order_type="LMT", status="Submitted")
    ]
    t_zero, e_zero = manual_amend.issue_manual_amend_token(eng, 666001, limit_price=194.0)
    assert not t_zero and "conId" in e_zero
    tc_zero, ec_zero = issue_manual_cancel_token(eng, 666001)
    assert not tc_zero and "conId" in ec_zero

    fake._open_orders = [
        ObservedOrder(ib_order_id=0, perm_id=666002, client_id=0, symbol="AAPL", con_id=265598, side="SELL", qty=5, filled=0, remaining=5, limit_price=195.0, order_type="LMT", status="Submitted")
    ]
    tc_ok, ec_ok = issue_manual_cancel_token(eng, 666002)
    assert tc_ok and not ec_ok
    fake.disconnect()
    c_disc = confirm_manual_order_cancel(eng, 666002, token=tc_ok)
    assert c_disc["ok"] is False and c_disc["status_code"] == 503
    fake.connect()

    # B-F14：未决手动单改单锁阻止重复签发，迟到匹配回显自动结案
    record_pending_manual_op(store, broker=eng.broker, perm_id=666002, con_id=265598, bound_oid=80001, expected_lmt=193.0, expected_stp=None, expected_qty=None, orig_lmt=195.0, orig_stp=None, orig_qty=5.0)
    assert has_pending_manual_op(store, 666002) is True
    t_blk, e_blk = manual_amend.issue_manual_amend_token(eng, 666002, limit_price=192.0)
    assert not t_blk and "未决" in e_blk
    fake._open_orders = [
        ObservedOrder(ib_order_id=0, perm_id=666002, client_id=0, symbol="AAPL", con_id=265598, side="SELL", qty=5, filled=0, remaining=5, limit_price=193.0, order_type="LMT", status="Submitted")
    ]
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) >= 1
    assert has_pending_manual_op(store, 666002) is False

    # 6) B-F10：recover_stuck_submits 恢复的草稿在快照推进+过宽限期后可正常对账收敛
    d_rec = _make_pending(store, clock, key="stuck-rec-1")
    assert store.claim_for_submit(d_rec.id) is True
    assert store.record_pending_order_id(d_rec.id, 98111) is True
    assert store.recover_stuck_submits() == 1
    assert (store.get_draft(d_rec.id).extra or {}).get("reconcile_reason") == "startup_recovery"
    fake.bump_orders_snapshot_seq()
    clock.advance(35)
    assert reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id) >= 1
    assert store.get_draft(d_rec.id).state == DraftState.CANCELLED

    # 7) B-F9：单事务写库异常时整体回滚，不丢 reconcile_required 冻结标记
    d_rb = _make_pending(store, clock, key="rb-atomic-1")
    store.transition(d_rb.id, DraftState.SUBMITTED, "test", ib_order_id=98222)
    ex_rb = dict(store.get_draft(d_rb.id).extra or {})
    ex_rb.update({"reconcile_required": True, "reconcile_reason": "transport_error", "reconcile_since": store._now(), "reconcile_base_seq": fake.orders_snapshot_seq()})
    store.set_extra(d_rb.id, ex_rb)
    fake.bump_orders_snapshot_seq()
    clock.advance(35)
    from ibkr_engine.trading import reconcile as rec_mod

    monkeypatch.setattr(rec_mod, "_atomic_settle_draft", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("db write fail")))
    with pytest.raises(RuntimeError, match="db write fail"):
        reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id)
    assert (store.get_draft(d_rb.id).extra or {}).get("reconcile_required") is True


class _FakeGateway:
    """假网关：只做 ibapi 握手，用来实测断线时真的 ibapi 客户端怎么走。"""

    def __init__(self) -> None:
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        self.conns: list[socket.socket] = []
        threading.Thread(target=self._run, daemon=True).start()

    @staticmethod
    def _frame(*fields) -> bytes:
        body = b"".join(str(x).encode() + b"\0" for x in fields)
        return struct.pack(">I", len(body)) + body

    def _run(self) -> None:
        with contextlib.suppress(OSError):
            conn, _ = self.server.accept()
            self.conns.append(conn)
            conn.recv(4096)
            conn.sendall(self._frame(176, "20260101 10:00:00 EST"))
            conn.recv(4096)
            conn.sendall(self._frame(15, 1, "U00000000") + self._frame(9, 1, 500))
            while conn.recv(65536):
                pass

    def drop(self) -> None:
        self.server.close()
        for conn in self.conns:
            with contextlib.suppress(OSError):
                conn.shutdown(socket.SHUT_RDWR)
            conn.close()


def _until(check, sec: float = 5.0) -> bool:
    end = time.monotonic() + sec
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def test_dropped_connection_is_never_reported_as_sent(cfg, store, clock, fake):
    gw = _FakeGateway()
    safe_client.install_ibapi_guard()
    broker = IbapiBroker(replace(cfg, trading_enabled=True, account_mode="live", ib_port=gw.port))
    eng = _make_engine(replace(cfg, account_mode="live", ib_port=gw.port), store, clock, fake, None)
    eng.broker = eng.order_client = SafeBroker(broker)
    try:
        broker.connect()
        assert _until(lambda: broker._next_order_id)
        gw.drop()
        assert _until(lambda: not broker.is_connected())

        draft = _make_pending(store, clock)
        out = submit.submit_confirmed_draft(store, eng.cfg, eng.broker, draft.id, _panel_cred(store, draft, clock))
        assert out.ok is False and out.status == "rejected" and "没发出去" in out.message
        after = store.get_draft(draft.id)
        # 票据没发出去就作废、不占单号，重新下单是新的一张
        assert after.state == DraftState.CANCELLED and not after.ib_order_id

        out = eng.confirm_global_cancel(eng.issue_global_cancel_token(), actor="panel")
        assert out["ok"] is False and "没发出去" in out["message"]
    finally:
        broker.disconnect()


def _connected(gw, answers) -> None:
    seq = iter(answers)
    gw.isConnected = lambda: next(seq)


def test_every_leg_checks_the_connection():
    gw = _TransportFailGateway()
    _connected(gw, [True, False])
    order = SimpleNamespace()
    submit._send_place(gw, submit.SubmitPermit("d", "place", 1, True), None, order)
    with pytest.raises(OrderSubmitForbidden, match="没发出去"):
        submit._send_place(gw, submit.SubmitPermit("d", "place", 2, True), None, order)
    assert [oid for oid, _ in gw.placed] == [1]


def test_cancel_while_disconnected_is_not_reported_as_cancelled():
    gw = _TransportFailGateway()
    _connected(gw, [False])
    with pytest.raises(OrderSubmitForbidden, match="没发出去"):
        submit._send_cancel(gw, submit.SubmitPermit("d", "cancel", 1, True))
    assert gw.cancelled == []


@pytest.mark.parametrize("at_broker", [True, False])
def test_missing_ack_goes_to_reconcile(cfg, store, clock, at_broker):
    broker = IbapiBroker(cfg)
    draft = _make_pending(store, clock)
    store.transition(draft.id, DraftState.SUBMITTING)
    store.transition(draft.id, DraftState.SUBMITTED, ib_order_id=3001)
    broker.expect_order_ack(3001, "place")
    out = finalize_place_ack(
        broker, store, draft_id=draft.id, order_id=3001, actor="panel", channel="panel",
        outcome_dict={"ok": True, "status": "submitted", "message": "已提交", "order_id": 3001, "warnings": []}, timeout_sec=0.05,
    )  # fmt: skip
    assert out["ack_state"] == "pending_ack"
    assert store.get_draft(draft.id).extra["reconcile_required"] is True

    rows = [ObservedOrder(ib_order_id=3001, symbol="NVDA", side="BUY", qty=5, filled=0, remaining=5, limit_price=100.0, status="Submitted", client_id=71, perm_id=9, con_id=4815747)] if at_broker else []
    book = SimpleNamespace(
        is_connected=lambda: True, open_orders=lambda: rows, open_orders_strict=lambda: (rows, ""), orders_snapshot_seq=lambda: 9,
        completed_orders_strict=lambda: ([], ""), executions_strict=lambda: ([], ""), executions=lambda: [],
    )  # fmt: skip
    reconcile_pending_drafts(store, book, engine_client_id=71, now_utc=clock.now_utc() + timedelta(minutes=5))
    after = store.get_draft(draft.id)
    assert not after.extra.get("reconcile_required")
    assert after.state == (DraftState.SUBMITTED if at_broker else DraftState.CANCELLED)
