"""回归测试：ib_order_id 重启撞号后同号历史死草稿消歧与重启单号水位对齐。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import ObservedOrder, OrderIntent, Quote
from ibkr_engine.order_action_preview import create_order_action_preview
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trading.bracket import make_record, save_record
from ibkr_engine.trading.confirm_id import resolve_confirm_draft
from ibkr_engine.trading.order_checks import prove_engine_order_draft


def _create_draft(
    store: EngineStore,
    *,
    key: str,
    symbol: str = "CRWV",
    side: str = "BUY",
    qty: float = 5.0,
    limit_price: float = 55.0,
    ib_order_id: int = 139,
    state: DraftState = DraftState.SUBMITTED,
    extra: dict | None = None,
):
    draft, _ = store.create_draft(
        OrderIntent(
            idempotency_key=key,
            strategy_id="ticket",
            rule_id="ticket",
            symbol=symbol,
            con_id=771759702,
            side=side,
            qty=qty,
            order_type="LMT",
            limit_price=limit_price,
            reason="test",
            target_qty=qty,
            current_qty=0.0,
            notional_usd=qty * limit_price,
            example=False,
        )
    )
    base_extra = {
        "source": "ticket",
        "from_order_page": True,
        "tif": "DAY",
        "sec_type": "STK",
        "quote": {"last": 55.5},
    }
    if extra:
        base_extra.update(extra)
    store.set_extra(draft.id, base_extra)
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    store.transition(draft.id, DraftState.SUBMITTED, "submitted", ib_order_id=ib_order_id)
    if state != DraftState.SUBMITTED:
        store.transition(draft.id, state, "update", ib_order_id=ib_order_id)
    return store.get_draft(draft.id)


def _live_order(
    *,
    ib_order_id: int = 139,
    perm_id: int = 1912074504,
    client_id: int = 71,
    order_ref: str = "",
    symbol: str = "CRWV",
    side: str = "BUY",
    qty: float = 5.0,
    limit_price: float = 55.01,
    status: str = "Submitted",
) -> ObservedOrder:
    return ObservedOrder(
        ib_order_id=ib_order_id,
        perm_id=perm_id,
        client_id=client_id,
        order_ref=order_ref,
        symbol=symbol,
        con_id=771759702,
        sec_type="STK",
        side=side,
        qty=qty,
        filled=0.0,
        remaining=qty,
        limit_price=limit_price,
        order_type="LMT",
        tif="DAY",
        status=status,
    )


def test_reused_order_id_with_cancelled_history_and_order_ref_unblocks_ai_preview(engine, fake):
    d_old = _create_draft(
        engine.store,
        key="ticket:CRWV:old_139",
        side="SELL",
        limit_price=55.95,
        ib_order_id=139,
        state=DraftState.CANCELLED,
    )
    d_live = _create_draft(
        engine.store,
        key="ticket:CRWV:live_139",
        side="BUY",
        limit_price=55.01,
        ib_order_id=139,
        state=DraftState.SUBMITTED,
    )
    assert d_old.id != d_live.id

    fake.connect()
    live = _live_order(client_id=int(engine.cfg.ib_client_id), order_ref=d_live.id)
    fake.inject_open_order(live)
    fake.set_quotes(
        [Quote(symbol="CRWV", con_id=771759702, bid=55.0, ask=55.05, last=55.02, ts=engine.clock.now_utc(), market_data_type=1)]
    )

    proven, role, err = prove_engine_order_draft(
        engine.store,
        live,
        engine_client_id=int(engine.cfg.ib_client_id),
        allow_partial_cancel=False,
    )
    assert err == ""
    assert proven is not None and proven.id == d_live.id
    assert role == "parent"

    pv_cancel = create_order_action_preview(
        engine,
        {"op": "cancel", "ib_order_id": 139},
        ai_initiated=True,
        ai_run_id="run-cancel-139",
    )
    assert pv_cancel["ok"] is True, pv_cancel
    assert pv_cancel["draft_id"] == d_live.id

    pv_amend = create_order_action_preview(
        engine,
        {"op": "amend", "ib_order_id": 139, "limit_price": 54.0},
        ai_initiated=True,
        ai_run_id="run-amend-139",
    )
    assert pv_amend["ok"] is True, pv_amend
    assert pv_amend["draft_id"] == d_live.id


def test_mismatched_order_ref_is_still_rejected(engine):
    _create_draft(engine.store, key="ticket:CRWV:live_139", ib_order_id=139, state=DraftState.SUBMITTED)
    bad = _live_order(client_id=int(engine.cfg.ib_client_id), order_ref="wrong-draft-id")
    proven, _role, err = prove_engine_order_draft(
        engine.store,
        bad,
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert proven is None
    assert "orderRef" in err


def test_empty_order_ref_filters_dead_draft_and_keeps_fail_closed_for_two_live(engine):
    _create_draft(engine.store, key="ticket:CRWV:old_139", ib_order_id=139, state=DraftState.CANCELLED)
    d_live = _create_draft(engine.store, key="ticket:CRWV:live_139", ib_order_id=139, state=DraftState.SUBMITTED)

    live_no_ref = _live_order(client_id=int(engine.cfg.ib_client_id), order_ref="")
    proven, role, err = prove_engine_order_draft(
        engine.store,
        live_no_ref,
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert err == ""
    assert proven is not None and proven.id == d_live.id
    assert role == "parent"

    # 若出现两张活动草稿同号且无 orderRef，仍必须 fail-closed 拒绝自动推断
    _create_draft(engine.store, key="ticket:CRWV:live_139_dup", ib_order_id=139, state=DraftState.SUBMITTED)
    proven_dup, _r2, err_dup = prove_engine_order_draft(
        engine.store,
        live_no_ref,
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert proven_dup is None
    assert "同时命中多张本地草稿" in err_dup


def test_empty_order_ref_filled_bracket_leg_status_disambiguation(engine):
    # 场景 1：旧括号单主单 FILLED 且该腿已终态 Cancelled -> 视为非可操作，唯一选中新活单
    d_brk_done = _create_draft(
        engine.store,
        key="ticket:CRWV:brk_done",
        ib_order_id=139,
        state=DraftState.FILLED,
        extra={"bracket": True, "child_order_ids": [140, 141]},
    )
    rec_done = make_record(139, 140, 141)
    rec_done["parent"]["status"] = "Filled"
    save_record(engine.store, d_brk_done.id, rec_done)

    d_live = _create_draft(engine.store, key="ticket:CRWV:live_after_brk", ib_order_id=139, state=DraftState.SUBMITTED)
    live_no_ref = _live_order(client_id=int(engine.cfg.ib_client_id), order_ref="", ib_order_id=139)
    proven, _role, err = prove_engine_order_draft(
        engine.store,
        live_no_ref,
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert err == ""
    assert proven is not None and proven.id == d_live.id

    # 场景 2：旧括号单 FILLED 但匹配子腿仍处于 Submitted -> 视为可操作，触发多活冲突拦截
    d_brk_open = _create_draft(
        engine.store,
        key="ticket:CRWV:brk_open",
        ib_order_id=200,
        state=DraftState.FILLED,
        extra={"bracket": True, "child_order_ids": [201, 202]},
    )
    rec_open = make_record(200, 201, 202)
    rec_open["take_profit"]["status"] = "Submitted"
    save_record(engine.store, d_brk_open.id, rec_open)
    _create_draft(engine.store, key="ticket:CRWV:live_201", ib_order_id=201, state=DraftState.SUBMITTED)

    live_201 = _live_order(client_id=int(engine.cfg.ib_client_id), order_ref="", ib_order_id=201)
    proven_conflict, _r2, err_conflict = prove_engine_order_draft(
        engine.store,
        live_201,
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert proven_conflict is None
    assert "同时命中多张本地草稿" in err_conflict


def test_match_open_order_and_resolve_confirm_draft_prefer_unique_active(engine):
    _create_draft(engine.store, key="ticket:CRWV:old_139", ib_order_id=139, state=DraftState.CANCELLED)
    d_live = _create_draft(engine.store, key="ticket:CRWV:live_139", ib_order_id=139, state=DraftState.SUBMITTED)

    matched = engine.store.match_open_order(
        _live_order(client_id=int(engine.cfg.ib_client_id), order_ref=""),
        engine_client_id=int(engine.cfg.ib_client_id),
    )
    assert matched is not None and matched.id == d_live.id

    # confirm_id 契约保持严格：纯数字订单号命中多张草稿（即便一死一活）仍拒绝确认
    resolved, err = resolve_confirm_draft(engine.store, "139")
    assert resolved is None
    assert "对上了多张草稿" in err


def test_order_id_floor_alignment_and_engine_startup_wiring(cfg, tmp_path):
    store = EngineStore.open(tmp_path / "floor.db")
    try:
        assert store.max_known_order_id() == 0
        d = _create_draft(
            store,
            key="ticket:CRWV:brk_143",
            ib_order_id=140,
            state=DraftState.CANCELLED,
            extra={"bracket": True, "child_order_ids": [141, 143]},
        )
        save_record(store, d.id, make_record(140, 141, 143))
        assert store.max_known_order_id() == 143

        with store.conn:
            store.conn.execute(
                "INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (d.id, "2026-12-20T18:40:00+00:00", "owner", "panel", "place", "{}", 148, "Submitted", "ok"),
            )
        assert store.max_known_order_id() == 148

        raw_broker = IbapiBroker(cfg)
        strat = ExampleYamlStrategy(cfg.strategy_yaml)
        eng = Engine(cfg, store, SafeBroker(raw_broker), strat)
        assert callable(eng.broker._order_id_floor_fn)
        # 严格守卫：收到 Gateway nextValidId 前绝不凭空赋号
        assert raw_broker.take_order_id() is None

        # F4 场景：本地库同时存在正常号段（140, 148）与远端历史孤号（71000）
        with store.conn:
            store.conn.execute(
                "INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (d.id, "2026-12-20T18:41:00+00:00", "owner", "panel", "place", "{}", 71000, "Submitted", "legacy"),
            )
        assert store.max_known_order_id() == 71000
        assert store.max_known_order_id(start_id=140, max_jump=10000) == 148

        # Gateway 给落后水位 140 -> 按正常区间 [140, 10140] 抬升至 149（不被 71000 污染失效）
        raw_broker.note_next_valid_id(140)
        assert raw_broker.take_order_id() == 149
        assert raw_broker.take_order_id() == 150

        # Gateway 给更大单号 200 -> 采用 200
        raw_broker.note_next_valid_id(200)
        assert raw_broker.take_order_id() == 200

        # 大跨度异常水位（直接 set_order_id_floor，差值 > 10000）-> 仍保留跃迁保护
        b2 = IbapiBroker(cfg)
        b2.set_order_id_floor(71001)
        b2.note_next_valid_id(140)
        assert b2.take_order_id() == 140
    finally:
        store.conn.close()


def test_f1_match_open_order_two_live_same_oid_disambiguate_by_perm_or_return_none(engine):
    d_old = _create_draft(
        engine.store,
        key="ticket:CRWV:f1_old",
        ib_order_id=500,
        state=DraftState.SUBMITTED,
        extra={"bracket": True, "child_order_ids": [501, 502]},
    )
    rec_old = make_record(500, 501, 502)
    rec_old["parent"]["perm_id"] = 10001
    save_record(engine.store, d_old.id, rec_old)

    d_new = _create_draft(
        engine.store,
        key="ticket:CRWV:f1_new",
        ib_order_id=500,
        state=DraftState.SUBMITTED,
        extra={"bracket": True, "child_order_ids": [503, 504]},
    )
    rec_new = make_record(500, 503, 504)
    rec_new["parent"]["perm_id"] = 20002
    save_record(engine.store, d_new.id, rec_new)

    cid = int(engine.cfg.ib_client_id)
    # 1) perm_id 精确指向旧单 -> observe_order 仅撤销旧单，绝不误伤新单
    old_cancel = _live_order(ib_order_id=500, perm_id=10001, client_id=cid, order_ref="", status="Cancelled")
    m_old = engine.store.match_open_order(old_cancel, engine_client_id=cid)
    assert m_old is not None and m_old.id == d_old.id
    engine.store.observe_order(old_cancel, engine_client_id=cid)
    assert engine.store.get_draft(d_old.id).state == DraftState.CANCELLED
    assert engine.store.get_draft(d_new.id).state == DraftState.SUBMITTED

    # 2) 再插入第三张同号活动草稿，无 orderRef 且 perm_id 未知 -> match_open_order 必须返回 None，禁按时间猜选
    d_third = _create_draft(engine.store, key="ticket:CRWV:f1_third", ib_order_id=500, state=DraftState.SUBMITTED)
    ambig = _live_order(ib_order_id=500, perm_id=0, client_id=cid, order_ref="", status="Cancelled")
    assert engine.store.match_open_order(ambig, engine_client_id=cid) is None
    engine.store.observe_order(ambig, engine_client_id=cid)
    assert engine.store.get_draft(d_new.id).state == DraftState.SUBMITTED
    assert engine.store.get_draft(d_third.id).state == DraftState.SUBMITTED


def test_f2_all_terminal_candidates_including_filled_bracket_leg_are_rejected(engine):
    _create_draft(engine.store, key="ticket:CRWV:f2_cancel", ib_order_id=600, state=DraftState.CANCELLED)
    d_brk = _create_draft(
        engine.store,
        key="ticket:CRWV:f2_brk_done",
        ib_order_id=600,
        state=DraftState.FILLED,
        extra={"bracket": True, "child_order_ids": [601, 602]},
    )
    rec = make_record(600, 601, 602)
    rec["parent"]["status"] = "Filled"
    save_record(engine.store, d_brk.id, rec)

    cid = int(engine.cfg.ib_client_id)
    live_no_ref = _live_order(ib_order_id=600, perm_id=0, client_id=cid, order_ref="", status="Submitted")
    proven, _role, err = prove_engine_order_draft(engine.store, live_no_ref, engine_client_id=cid)
    assert proven is None
    assert "均已终结" in err

    # 即便显式携带 order_ref 指向该 FILLED 括号单且该腿已终态，最终校验也必须拒绝
    live_with_ref = _live_order(ib_order_id=600, perm_id=0, client_id=cid, order_ref=d_brk.id, status="Submitted")
    proven_ref, _role2, err_ref = prove_engine_order_draft(engine.store, live_with_ref, engine_client_id=cid)
    assert proven_ref is None
    assert "终态" in err_ref


def test_f3_cross_leg_perm_id_mismatch_is_rejected(engine):
    d_brk = _create_draft(
        engine.store,
        key="ticket:CRWV:f3_brk",
        ib_order_id=700,
        state=DraftState.SUBMITTED,
        extra={"bracket": True, "child_order_ids": [701, 702]},
    )
    rec = make_record(700, 701, 702)
    rec["parent"]["perm_id"] = 30001
    rec["take_profit"]["perm_id"] = 30002
    save_record(engine.store, d_brk.id, rec)
    _create_draft(engine.store, key="ticket:CRWV:f3_other", ib_order_id=700, state=DraftState.SUBMITTED)

    cid = int(engine.cfg.ib_client_id)
    # parent 的 oid=700 搭配 take_profit 的 perm_id=30002 -> 跨腿矛盾，必须拒绝
    bad_cross = _live_order(ib_order_id=700, perm_id=30002, client_id=cid, order_ref="", status="Submitted")
    proven_bad, _r1, err_bad = prove_engine_order_draft(engine.store, bad_cross, engine_client_id=cid)
    assert proven_bad is None
    assert err_bad

    # 同腿 (oid=700, perm_id=30001) 正向精确匹配 -> 放行并定位 parent
    good_same = _live_order(ib_order_id=700, perm_id=30001, client_id=cid, order_ref="", status="Submitted")
    proven_ok, role_ok, err_ok = prove_engine_order_draft(engine.store, good_same, engine_client_id=cid)
    assert err_ok == ""
    assert proven_ok is not None and proven_ok.id == d_brk.id
    assert role_ok == "parent"


def test_f5_order_id_watermark_db_error_fails_closed(cfg):
    class _LockedConn:
        def execute(self, sql, params=()):
            raise sqlite3.OperationalError("database is locked")

    from ibkr_engine.trading.order_checks import max_used_order_id_in_range

    with pytest.raises(sqlite3.OperationalError, match="locked"):
        max_used_order_id_in_range(_LockedConn(), start_id=140, max_jump=10000)

    broker = IbapiBroker(cfg)
    broker.note_next_valid_id(140)
    assert broker.take_order_id() == 140

    def _boom(_cand: int) -> int:
        raise sqlite3.OperationalError("database is locked")

    broker.set_order_id_floor_provider(_boom)
    # 回调抛错时 fail-closed，绝不返回未对齐订单号
    assert broker.take_order_id() is None


def test_ids_used_by_another_program_are_skipped(cfg):
    """自动交易用到 211，手动单不能还从 196 发，盈透会报 103 重复。"""
    from types import SimpleNamespace as NS

    broker = IbapiBroker(cfg)
    broker.note_next_valid_id(196)
    order = NS(orderId=211, clientId=77, permId=9, action="SELL", totalQuantity=1, orderType="LMT", lmtPrice=1.0, auxPrice=0.0, tif="GTC", orderRef="")
    broker._on_open_order(211, NS(symbol="ABC", conId=1, secType="STK", currency="USD"), order, NS(status="Submitted"))
    assert broker.take_order_id() == 212
    broker._on_order_status(220, "Cancelled", 0, 1, 10, 77)
    assert broker.take_order_id() == 221
    broker._on_order_status(-5, "Submitted", 0, 1, 11, 0)
    broker._on_order_status(80001, "Submitted", 0, 1, 12, 0)  # 离得太远的不跟
    assert broker.take_order_id() == 222


def test_duplicate_id_error_asks_for_a_fresh_one(cfg, monkeypatch):
    broker, sent = IbapiBroker(cfg), []
    broker.note_next_valid_id(196)
    monkeypatch.setattr(broker, "_send", lambda name, *a, **k: sent.append((name, *a)) or True)
    oid = broker.take_order_id()
    broker.expect_what_if(oid)
    broker.on_ib_error(oid, 1733800000000, 103, "Duplicate order id")
    assert ("reqIds", -1) in sent
