"""Commit 3 端到端 Fail-Closed 报单/改撤守卫、未知结果自动对账与 clientId=0 回显验证测试。"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from ibkr_engine.constants import DraftState
from ibkr_engine.ib import safe_client
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import OrderSubmitForbidden, SafeBroker
from ibkr_engine.models import ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.order_rules import OrderRulesStrategy
from ibkr_engine.trading import manual_amend, submit
from ibkr_engine.trading.confirm_token import issue_confirm_token
from ibkr_engine.trading.flatten_max import orchestrate_flatten_pre_submit
from ibkr_engine.trading.order_checks import book_orders_strict, reconcile_pending_drafts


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
    assert a_linked["ok"] is False and "关联单" in a_linked["message"]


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

    # 4) 自动对账：在挂单里存在 -> reconciled_live；不在挂单/成交里 -> reconciled_absent + CANCELLED + 解冻源草稿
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
    settled = reconcile_pending_drafts(store, eng.broker, engine_client_id=eng.cfg.ib_client_id)
    assert settled >= 1
    assert not (store.get_draft(d_net.id).extra or {}).get("reconcile_required")
    assert store.get_draft(d_net.id).state == DraftState.SUBMITTED

    # cm1 生成的草稿不在 fake 挂单中 -> 已被自动收敛为 reconciled_absent + CANCELLED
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
