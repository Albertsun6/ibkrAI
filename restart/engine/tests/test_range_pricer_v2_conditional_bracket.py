"""Range Pricer v2（0DTE/短周期定价 + 双向正股价格触发期权括号联单 + 全安全防线）回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from ibapi.order_condition import PriceCondition, TimeCondition
from old_gateway_desk import wrap

from ibkr_engine.ai_actions import AIActionBroker
from ibkr_engine.clock import FrozenClock
from ibkr_engine.ib.ibapi_session import IbapiBroker, _merge_order
from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.models import DraftState, ObservedOrder, OrderIntent, Quote
from ibkr_engine.option_range_pricer import _MIN_IV, PricerConfig, bs_price, score_option_range
from ibkr_engine.order_preview import OrderPreviewStore, frozen_payload_from_prepared, panel_csrf_token
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.trading.conditions import (
    canonical_conditions_key,
    extract_ib_conditions,
    normalize_conditions,
)
from ibkr_engine.trading.confirm_id import voice_recital_error
from ibkr_engine.trading.confirm_token import draft_fingerprint
from ibkr_engine.trading.order_checks import verify_amend_outbound_parity
from ibkr_engine.trading.submit import OutboundOrder, _build_leg_order, _submit_bracket
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")


class _CaptureGateway:
    def __init__(self) -> None:
        self.placed: list[dict] = []
        self._oid = 97001
        setattr(self, "place" + "Order", self._place)

    def take_order_id(self) -> int:
        v = self._oid
        self._oid += 1
        return v

    def _place(self, order_id, contract, order) -> None:
        if getattr(order, "whatIf", False):
            return
        self.placed.append({"order_id": order_id, "contract": contract, "order": order})


def _seed_aapl_short_dated_chain(fake, engine, *, spot=103.0, exp_0="20261207", exp_3="20261210", exp_14="20261221"):
    fake.set_quotes(
        [
            Quote("AAPL", 265598, last=spot, bid=spot - 0.05, ask=spot + 0.05, close=102.5, volume=45000000),
        ]
    )
    fake.set_option_chain(
        "AAPL",
        underlying_con_id=265598,
        expirations=[exp_0, exp_3, exp_14],
        strikes=[98.0, 100.0, 102.0, 104.0, 106.0],
    )
    # 使用 2026-12-07 10:30 ET 的合理 BS 期权报价
    rows_0 = [
        {
            "strike": 100.0,
            "call": {"con_id": 810001, "bid": 3.25, "ask": 3.40, "last": 3.32, "delta": 0.78, "iv": 0.42, "volume": 800, "oi": 2400},
            "put": {"con_id": 810002, "bid": 0.30, "ask": 0.36, "last": 0.33, "delta": -0.22, "iv": 0.42, "volume": 650, "oi": 1900},
        },
        {
            "strike": 102.0,
            "call": {"con_id": 810201, "bid": 1.65, "ask": 1.75, "last": 1.70, "delta": 0.62, "iv": 0.40, "volume": 1500, "oi": 4800},
            "put": {"con_id": 810202, "bid": 0.72, "ask": 0.80, "last": 0.76, "delta": -0.38, "iv": 0.40, "volume": 1200, "oi": 3900},
        },
        {
            "strike": 104.0,
            "call": {"con_id": 810401, "bid": 0.60, "ask": 0.68, "last": 0.64, "delta": 0.36, "iv": 0.41, "volume": 1100, "oi": 3200},
            "put": {"con_id": 810402, "bid": 1.68, "ask": 1.78, "last": 1.73, "delta": -0.64, "iv": 0.41, "volume": 900, "oi": 2800},
        },
    ]
    rows_3 = [
        {
            "strike": 100.0,
            "call": {"con_id": 820001, "bid": 4.05, "ask": 4.20, "last": 4.12, "delta": 0.70, "iv": 0.40, "volume": 500, "oi": 2100},
            "put": {"con_id": 820002, "bid": 1.00, "ask": 1.10, "last": 1.05, "delta": -0.30, "iv": 0.40, "volume": 480, "oi": 1800},
        },
        {
            "strike": 102.0,
            "call": {"con_id": 820201, "bid": 2.60, "ask": 2.75, "last": 2.68, "delta": 0.58, "iv": 0.40, "volume": 1300, "oi": 5200},
            "put": {"con_id": 820202, "bid": 1.55, "ask": 1.65, "last": 1.60, "delta": -0.42, "iv": 0.40, "volume": 1100, "oi": 4100},
        },
        {
            "strike": 104.0,
            "call": {"con_id": 820401, "bid": 1.50, "ask": 1.62, "last": 1.56, "delta": 0.44, "iv": 0.41, "volume": 950, "oi": 3600},
            "put": {"con_id": 820402, "bid": 2.45, "ask": 2.60, "last": 2.52, "delta": -0.56, "iv": 0.41, "volume": 720, "oi": 2400},
        },
    ]
    rows_14 = [
        {
            "strike": 102.0,
            "call": {"con_id": 830201, "bid": 4.20, "ask": 4.40, "last": 4.30, "delta": 0.56, "iv": 0.38, "volume": 400, "oi": 1900},
            "put": {"con_id": 830202, "bid": 3.10, "ask": 3.25, "last": 3.18, "delta": -0.44, "iv": 0.38, "volume": 350, "oi": 1500},
        }
    ]
    fake.set_option_quotes("AAPL", exp_0, rows_0)
    fake.set_option_quotes("AAPL", exp_3, rows_3)
    fake.set_option_quotes("AAPL", exp_14, rows_14)
    engine.start()


def test_p0_underlying_con_id_never_falls_back_to_option_and_rejects_mismatch():
    # 1. is_underlying=True 缺失正股 conId 且无 resolver 时绝不回退 default_con_id（期权 conId 820201）
    bad, err = normalize_conditions(
        [{"k": "px", "op": "le", "v": 100.0, "is_underlying": True}],
        default_symbol="AAPL",
        default_con_id=820201,
        resolve_stock_con_id=None,
        forbid_con_id=820201,
    )
    assert bad == [] and "缺少正股合约号" in err

    # 2. 即使显式传入 con_id == forbid_con_id（期权自身 conId）也必须拒绝
    bad2, err2 = normalize_conditions(
        [{"k": "px", "op": "le", "v": 100.0, "con_id": 820201, "is_underlying": True}],
        default_symbol="AAPL",
        default_con_id=820201,
        forbid_con_id=820201,
    )
    assert bad2 == [] and "不能与期权" in err2

    # 3. prepare_ticket 拦截客户端在 underlying_trigger / take_profit_underlying_trigger 伪造期权 conId
    now = datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)
    mkt = TicketMarket(
        last=2.68,
        bid=2.60,
        ask=2.75,
        sec_type="OPT",
        con_id=820201,
        underlying_con_id=265598,
        underlying_last=103.0,
        expiry="20261210",
        strike=102.0,
        right="C",
        multiplier=100,
    )
    prep_bad, perr_bad = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0, "con_id": 820201},
        },
        mkt,
        now=now,
    )
    assert prep_bad is None and "不匹配" in perr_bad

    # 4. 正常路径锁定正股 conId=265598 且默认 trigger_method=3
    prep_ok, perr_ok = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0},
            "take_profit": True,
            "take_profit_price": 3.80,
            "take_profit_underlying_trigger": {"op": "ge", "price": 105.0},
        },
        mkt,
        now=now,
    )
    assert prep_ok is not None and perr_ok == ""
    assert prep_ok.conditions[0]["con_id"] == 265598
    assert prep_ok.conditions[0]["trigger_method"] == 3
    assert prep_ok.legs[1]["conditions"][0]["con_id"] == 265598


def test_p0_frozen_payload_roundtrip_and_tamper_resistance():
    now = datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)
    mkt = TicketMarket(
        last=2.68,
        bid=2.60,
        ask=2.75,
        sec_type="OPT",
        con_id=820201,
        underlying_con_id=265598,
        underlying_last=103.0,
        expiry="20261210",
        strike=102.0,
        right="C",
        multiplier=100,
    )
    variants = [
        # (a) 2 腿双向正股触发
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0},
            "take_profit": True,
            "take_profit_price": 3.80,
            "take_profit_underlying_trigger": {"op": "ge", "price": 105.0},
        },
        # (b) 3 腿：模式 A 正股触价止损 LMT
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0},
            "take_profit": True,
            "take_profit_price": 3.80,
            "take_profit_underlying_trigger": {"op": "ge", "price": 105.0},
            "stop_loss": True,
            "stop_loss_order_type": "LMT",
            "stop_loss_limit": 0.45,
            "stop_loss_underlying_trigger": {"op": "le", "price": 98.0},
        },
        # (c) 3 腿：模式 B 期权 STP LMT 止损
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0},
            "take_profit": True,
            "take_profit_price": 3.80,
            "take_profit_underlying_trigger": {"op": "ge", "price": 105.0},
            "stop_loss": True,
            "stop_loss_price": 0.65,
            "stop_loss_limit": 0.60,
        },
    ]

    store = OrderPreviewStore()
    for raw in variants:
        p1, e1 = prepare_ticket(raw, mkt, now=now)
        assert p1 is not None and e1 == "", e1
        p1.con_id = 820201
        frozen = frozen_payload_from_prepared(raw, p1)
        p2, e2 = prepare_ticket(frozen, mkt, now=now)
        assert p2 is not None and e2 == "", e2
        assert p2.conditions == p1.conditions
        assert len(p2.legs) == len(p1.legs)
        for l1, l2 in zip(p1.legs, p2.legs):
            assert l1["order_type"] == l2["order_type"]
            assert l1["limit_price"] == l2["limit_price"]
            assert l1["stop_price"] == l2["stop_price"]
            assert l1.get("conditions", []) == l2.get("conditions", [])

        issued = store.issue(raw, p1)
        tampered = dict(issued["canonical_payload"])
        tampered["take_profit_conditions"] = [{"k": "px", "op": "ge", "v": 109.0, "con_id": 265598, "is_underlying": True}]
        consumed, cerr = store.consume(issued["preview_id"], tampered, strict_match=True)
        assert consumed is None and "修改" in cerr

    # draft_fingerprint 必须覆盖逐腿条件
    p_mode_a, _ = prepare_ticket(variants[1], mkt, now=now)
    assert p_mode_a is not None
    d = type("D", (), {
        "id": "d_fp_1",
        "symbol": "AAPL",
        "con_id": 820201,
        "side": "BUY",
        "qty": 1,
        "order_type": "LMT",
        "limit_price": 1.25,
        "notional_usd": 125.0,
        "extra": {
            "sec_type": "OPT",
            "tif": "DAY",
            "bracket": True,
            "conditions": list(p_mode_a.conditions),
            "legs": [dict(x) for x in p_mode_a.legs],
        },
    })()
    fp0 = draft_fingerprint(d)
    d.extra["legs"][1]["conditions"][0]["v"] = 106.0
    assert draft_fingerprint(d) != fp0

    # voice_recital_error 核对逐腿触发条件
    d.extra["legs"][1]["conditions"][0]["v"] = 105.0
    bad_cred = {
        "channel": "voice",
        "actor": "fengge",
        "utterance": "可以",
        "confirmed_at": now.isoformat(),
        "symbol": "AAPL",
        "side": "BUY",
        "qty": 1,
        "order_type": "LMT",
        "limit_price": 1.25,
        "tif": "DAY",
        "notional": 125.0,
        "legs": [{**x, "conditions": [{"k": "px", "op": "ge", "v": 199.0, "con_id": 265598}] if x.get("conditions") else []} for x in d.extra["legs"]],
    }
    assert "触发条件" in voice_recital_error(d, bad_cred, action="submit")


def test_p0_conditional_bracket_submit_amend_and_parity_guards(engine, fake, monkeypatch):
    # 2026-12-07 10:30 ET (周一盘中)
    fc = FrozenClock(datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc))
    engine.clock = fc
    engine.store.clock = fc
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    _seed_aapl_short_dated_chain(fake, engine, spot=103.0)

    gw = _CaptureGateway()
    engine.order_client = gw
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    headers = {"X-CSRF-Token": csrf}

    # 1. 选 ≤5天 + 指定行权价 102
    r1 = client.post(
        "/api/options/range-pricer",
        json={"symbol": "AAPL", "low_price": 100.0, "high_price": 105.0, "qty": 1, "max_dte": 5, "target_strike": 102.0},
        headers=headers,
    )
    assert r1.status_code == 200, r1.json()
    b = r1.json()
    assert b["ok"] is True and b["is_rth"] is True
    assert "20261221" not in b["scanned_expiries"]
    call_cand = b["scenarios"]["call_range_edge"]["best_roi"]
    assert call_cand is not None and call_cand["strike"] == 102.0
    assert call_cand["sell_price_executable"] <= call_cand["sell_price"]
    assert call_cand["buy_price"] < call_cand["sell_price_executable"]

    # 2. 双向正股触发联单（模式 A：正股跌破 98 止损 LMT 0.45）
    pv = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "AAPL",
            "plan_id": b["plan_id"],
            "candidate_id": call_cand["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
            "stop_loss_underlying_price": 98.0,
            "stop_loss_limit": 0.45,
        },
        headers=headers,
    )
    assert pv.status_code == 200, pv.json()
    pv_json = pv.json()
    assert pv_json["ai_initiated"] is False
    sheet_text = json.dumps(pv_json["sheet"], ensure_ascii=False)
    assert "AAPL 正股价格 ≤ 100.00" in sheet_text
    assert "AAPL 正股价格 ≥ 105.00" in sheet_text
    assert "AAPL 正股价格 ≤ 98.00" in sheet_text
    assert "可能当日归零" not in sheet_text  # 已设止损

    cm = client.post(
        "/api/order-ticket/commit",
        json={**pv_json["canonical_payload"], "confirmed": True, "preview_id": pv_json["preview_id"], "client_nonce": "aaplcb1"},
        headers=headers,
    )
    assert cm.status_code == 200 and cm.json()["placed"] is True, cm.json()
    assert len(gw.placed) == 3

    o_parent, o_tp, o_sl = (p["order"] for p in gw.placed)
    assert [o_parent.action, o_tp.action, o_sl.action] == ["BUY", "SELL", "SELL"]
    assert [o_parent.orderType, o_tp.orderType, o_sl.orderType] == ["LMT", "LMT", "LMT"]
    assert [bool(o_parent.transmit), bool(o_tp.transmit), bool(o_sl.transmit)] == [False, False, True]
    assert o_tp.parentId == gw.placed[0]["order_id"] and o_sl.parentId == gw.placed[0]["order_id"]
    assert o_tp.ocaGroup and o_tp.ocaGroup == o_sl.ocaGroup and o_tp.ocaType == 1

    # 三条腿全部挂载正股 conId=265598 的 PriceCondition
    for leg_ord, exp_more, exp_px in ((o_parent, False, 100.0), (o_tp, True, 105.0), (o_sl, False, 98.0)):
        assert len(leg_ord.conditions) == 1
        c = leg_ord.conditions[0]
        assert isinstance(c, PriceCondition)
        assert int(c.conId) == 265598
        assert bool(c.isMore) is exp_more
        assert abs(float(c.price) - exp_px) < 1e-4

    # 3. 核验 _build_leg_order 物理拒发：条件止损 LMT 一旦丢失条件立即抛 OrderSubmitForbidden，且不放行父单
    bad_draft = engine.store.get_draft(cm.json()["draft_id"])
    assert bad_draft is not None
    bad_extra = dict(bad_draft.extra or {})
    bad_extra["legs"] = [dict(x) for x in bad_extra["legs"]]
    bad_extra["legs"][2]["conditions"] = []
    bad_draft_obj = replace(bad_draft, extra=bad_extra)
    with pytest.raises(OrderSubmitForbidden, match="conditional-stop-missing-condition"):
        _build_leg_order(bad_draft_obj, type("P", (), {"draft_id": bad_draft.id, "action": "place"})(), bad_extra["legs"][2])

    gw_len_before = len(gw.placed)
    pre_claim = engine.store.create_draft(
        OrderIntent(
            idempotency_key="bad-cond-stop",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="AAPL",
            con_id=820201,
            side="BUY",
            qty=1,
            order_type="LMT",
            limit_price=float(bad_draft.limit_price),
            reason="t",
            target_qty=1,
            current_qty=0,
            notional_usd=100.0,
            example=False,
            tif="DAY",
            sec_type="OPT",
            extra={
                **{k: v for k, v in bad_extra.items() if k not in {"bracket_ids", "child_order_ids", "bracket", "oca_group"}},
                "skip_whatif": True,
            },
        )
    )[0]
    out_atomic = _submit_bracket(
        engine.store,
        wrap(gw),
        pre_claim,
        bad_extra["legs"],
        actor="panel",
        channel="panel",
        credential={"confirmed_at": fc.now_utc().isoformat()},
        ack_warnings=True,
    )
    assert out_atomic.ok is False and len(gw.placed) == gw_len_before

    # 4. 改单路径：条件止损 LMT 在 ai_preview 下可改期权限价且保留正股 PriceCondition；parity 检出条件篡改
    pid_p, pid_tp, pid_sl = gw.placed[0]["order_id"], gw.placed[1]["order_id"], gw.placed[2]["order_id"]
    raw_tp = extract_ib_conditions(o_tp)
    raw_sl = extract_ib_conditions(o_sl)
    assert len(raw_sl) == 1 and raw_sl[0]["con_id"] == 265598
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=pid_p,
            perm_id=90101,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=bad_draft.id,
            symbol="AAPL",
            con_id=int(bad_draft.con_id),
            sec_type="OPT",
            expiry=str((bad_draft.extra or {}).get("expiry") or "20261210"),
            strike=102.0,
            right="C",
            side="BUY",
            qty=1,
            filled=0,
            remaining=1,
            limit_price=o_parent.lmtPrice,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
            conditions_raw=extract_ib_conditions(o_parent),
            conditions_summary="AAPL 价格 ≤ 100",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=pid_sl,
            perm_id=90103,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=bad_draft.id,
            symbol="AAPL",
            con_id=int(bad_draft.con_id),
            sec_type="OPT",
            expiry=str((bad_draft.extra or {}).get("expiry") or "20261210"),
            strike=102.0,
            right="C",
            side="SELL",
            qty=1,
            filled=0,
            remaining=1,
            limit_price=o_sl.lmtPrice,
            order_type="LMT",
            tif="DAY",
            oca_group=o_sl.ocaGroup,
            parent_id=pid_p,
            status="PreSubmitted",
            conditions_raw=raw_sl,
            conditions_summary="AAPL 价格 ≤ 98",
        )
    )
    # AI 来源标记同样允许改 LMT 条件止损腿
    import ibkr_engine.order_action_preview as oap

    tbox = [oap.time.monotonic() + 100.0]
    monkeypatch.setattr(oap.time, "monotonic", lambda: tbox[0])
    sl_extra = dict(bad_draft.extra or {})
    sl_extra["source"] = "ai_preview"
    engine.store.set_extra(bad_draft.id, sl_extra)
    gw.placed.clear()
    apv = engine.order_action_preview({"op": "amend", "ib_order_id": pid_sl, "leg": "stop_loss", "new_limit_price": 0.40})
    assert apv["ok"] is True, apv
    assert "AAPL" in apv["sheet"]["conditions_zh"] and not any("原触发条件将原样保留" in w for w in apv["sheet"]["warnings"])
    tbox[0] += 2.0
    acm = engine.commit_order_action_preview(apv["preview_id"], actor="panel", confirmed=True)
    assert acm["ok"] is True, acm
    assert len(gw.placed) == 1
    amended_sl = gw.placed[0]["order"]
    assert amended_sl.orderType == "LMT" and amended_sl.lmtPrice == 0.40
    assert len(amended_sl.conditions) == 1 and int(amended_sl.conditions[0].conId) == 265598

    # verify_amend_outbound_parity 检出正股 conId 被篡改或丢失条件
    tampered_live = ObservedOrder(
        ib_order_id=pid_sl,
        perm_id=90103,
        client_id=int(engine.cfg.ib_client_id),
        order_ref=bad_draft.id,
        symbol="AAPL",
        con_id=int(bad_draft.con_id),
        sec_type="OPT",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=0.40,
        order_type="LMT",
        tif="DAY",
        oca_group=o_sl.ocaGroup,
        parent_id=pid_p,
        status="PreSubmitted",
        conditions_raw=[{**raw_sl[0], "con_id": int(bad_draft.con_id)}],  # 被换成期权 conId!
    )
    parity_msg = verify_amend_outbound_parity(bad_draft, bad_draft.extra["legs"][2], "stop_loss", tampered_live)
    assert "触发条件" in parity_msg
    # _merge_order 在 orderStatus 回调（from_status=True）不清除 conditions_raw
    merged_status = _merge_order(tampered_live, ObservedOrder(ib_order_id=pid_sl, perm_id=90103, client_id=int(engine.cfg.ib_client_id), symbol="AAPL", side="SELL", qty=1, filled=0, remaining=1, limit_price=0.40, status="PreSubmitted", conditions_raw=[]), from_status=True)
    assert len(merged_status.conditions_raw) == 1
    assert IbapiBroker is not None and canonical_conditions_key(raw_tp) != canonical_conditions_key(raw_sl)


def test_p0_monotonicity_0dte_cutoff_and_ai_attribution_isolation(engine, fake):
    fc = FrozenClock(datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc))
    engine.clock = fc
    engine.store.clock = fc
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    _seed_aapl_short_dated_chain(fake, engine, spot=103.0)

    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    headers = {"X-CSRF-Token": csrf}

    # 1. 含 0DTE 测算（max_dte=0 自动开启 include_0dte）
    r0 = client.post(
        "/api/options/range-pricer",
        json={"symbol": "AAPL", "low_price": 100.0, "high_price": 105.0, "qty": 1, "max_dte": 0, "target_strike": 102.0},
        headers=headers,
    )
    assert r0.status_code == 200, r0.json()
    b0 = r0.json()
    assert b0["scanned_expiries"] == ["20261207"]
    cand0 = b0["scenarios"]["call_range_edge"]["best_roi"]
    assert cand0 is not None and cand0["is_0dte"] is True

    # 2. 0DTE 无止损且未勾选 allow_no_stop_0dte 被拦截
    bad_nostop = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "AAPL",
            "plan_id": b0["plan_id"],
            "candidate_id": cand0["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
        },
        headers=headers,
    )
    assert bad_nostop.status_code == 400 and bad_nostop.json()["need_stop_confirm"] is True

    # 3. 混传两种止损被拦截
    bad_mix = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "AAPL",
            "plan_id": b0["plan_id"],
            "candidate_id": cand0["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
            "stop_loss_underlying_price": 98.0,
            "stop_loss_limit": 0.40,
            "stop_loss_price": 0.50,
        },
        headers=headers,
    )
    assert bad_mix.status_code == 400 and "二选一" in bad_mix.json()["message"]

    # 4. 0DTE 带 allow_no_stop_0dte=True 预览，自动附加 15:30 ET 入场截止 TimeCondition
    ok0 = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "AAPL",
            "plan_id": b0["plan_id"],
            "candidate_id": cand0["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
            "allow_no_stop_0dte": True,
        },
        headers=headers,
    )
    assert ok0.status_code == 200, ok0.json()
    conds0 = ok0.json()["canonical_payload"]["conditions"]
    assert any(c.get("k") == "time" and "15:30:00 US/Eastern" in str(c.get("v")) for c in conds0)

    # 5. 推进时钟至 15:46 ET -> 同一 0DTE 候选二次预览必须被截止门拦截
    engine.clock = FrozenClock(datetime(2026, 12, 7, 20, 46, tzinfo=timezone.utc))
    late0 = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "AAPL",
            "plan_id": b0["plan_id"],
            "candidate_id": cand0["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
            "allow_no_stop_0dte": True,
        },
        headers=headers,
    )
    assert late0.status_code == 400 and "停开新仓" in late0.json()["message"]

    # 6. 过期/不存在 plan_id 及篡改快照行权价均硬拒绝
    engine.clock = fc
    assert client.post(
        "/api/options/range-preview",
        json={"symbol": "AAPL", "plan_id": "rng_missing", "candidate_id": cand0["candidate_id"], "qty": 1},
        headers=headers,
    ).status_code == 400
    assert client.post(
        "/api/options/range-preview",
        json={"symbol": "AAPL", "plan_id": b0["plan_id"], "candidate_id": cand0["candidate_id"], "strike": 106.0, "qty": 1},
        headers=headers,
    ).status_code == 400

    # 7. AI 渠道通过 AIActionBroker 生成 conditional_bracket 预览标记为 ai_initiated=True
    broker = AIActionBroker()
    rid, _ = broker.start_run()
    ai_res = broker.dispatch(
        engine,
        rid,
        "option_range_strategy",
        {"symbol": "AAPL", "low_price": 100.0, "high_price": 105.0, "qty": 1, "max_dte": 5, "target_strike": 102.0},
    )
    assert ai_res["ok"] is True
    ai_cand = ai_res["scenarios"]["call_range_edge"]["best_roi"]
    ai_pv = broker.dispatch(
        engine,
        rid,
        "prepare_order_preview",
        {
            "symbol": "AAPL",
            "plan_id": ai_res["plan_id"],
            "candidate_id": ai_cand["candidate_id"],
            "execution_plan": "conditional_bracket",
            "qty": 1,
            "stop_loss_underlying_price": 98.0,
            "stop_loss_limit": 0.45,
        },
    )
    assert ai_pv["ok"] is True and ai_pv["placed_to_broker"] is False
    rec = engine.order_preview_public(ai_pv["preview_id"])
    assert rec is not None and rec["ai_initiated"] is True and rec["source"] == "ai_preview"

    # 8. 单调性校验：Call 止损 >= 入场 或 Put 方向写反必须拒单
    mkt = TicketMarket(
        last=2.68,
        sec_type="OPT",
        con_id=820201,
        underlying_con_id=265598,
        underlying_last=103.0,
        expiry="20261210",
        strike=102.0,
        right="C",
        multiplier=100,
    )
    bad_mono, mono_err = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "expiry": "20261210",
            "strike": 102.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 1.25,
            "underlying_trigger": {"op": "le", "price": 100.0},
            "take_profit": True,
            "take_profit_price": 3.80,
            "take_profit_underlying_trigger": {"op": "ge", "price": 105.0},
            "stop_loss": True,
            "stop_loss_order_type": "LMT",
            "stop_loss_limit": 0.45,
            "stop_loss_underlying_trigger": {"op": "le", "price": 101.0},  # 高于入场 100！
        },
        mkt,
        now=fc.now_utc(),
    )
    assert bad_mono is None and "低于入场" in mono_err


def test_quant_v2_dte_strike_tau_monotone_executable_and_best_expected_cache():
    # 0DTE 仅剩 20 分钟边界：15:40 ET（spot=102.0 使 102C 处于平值 Delta~0.51）
    now_et = datetime(2026, 12, 7, 15, 40, tzinfo=ET)
    spot = 102.0
    tau = 20.0 / (252 * 390)
    fair_102c = bs_price(spot, 102.0, tau, 0.045, 0.45, "C")
    fair_102p = bs_price(spot, 102.0, tau, 0.045, 0.45, "P")
    # 故意混入低 IV（3.5%）以及倒挂（高点差卖不出）合约
    chain = [
        {
            "expiry": "20261207",
            "dte": 0,
            "rows": [
                {
                    "strike": 102.0,
                    "call": {"con_id": 1021, "bid": round(max(0.20, fair_102c - 0.03), 2), "ask": round(max(0.24, fair_102c + 0.03), 2), "iv": 0.45, "volume": 400, "oi": 1200},
                    "put": {"con_id": 1022, "bid": round(max(0.20, fair_102p - 0.03), 2), "ask": round(max(0.24, fair_102p + 0.03), 2), "iv": 0.45, "volume": 400, "oi": 1200},
                },
                {
                    "strike": 103.0,
                    "call": {"con_id": 1031, "bid": 0.25, "ask": 0.45, "iv": 0.035, "volume": 100, "oi": 200},
                    "put": {"con_id": 1032, "bid": 0.25, "ask": 0.45, "iv": 0.035, "volume": 100, "oi": 200},
                },
            ],
        },
        {
            "expiry": "20261214",
            "dte": 7,
            "rows": [
                {"strike": 102.0, "call": {"con_id": 1029, "bid": 3.0, "ask": 3.1, "iv": 0.40, "volume": 500, "oi": 1000}, "put": {}},
            ],
        },
    ]
    res = score_option_range(
        symbol="AAPL",
        spot=spot,
        low_price=100.0,
        high_price=105.0,
        chain_snapshots=chain,
        now_et=now_et,
        config=PricerConfig(include_0dte=True, max_dte=0, target_strike=102.0),
    )
    assert res["ok"] is True
    assert res["scanned_expiries"] == ["20261207"]
    assert res["skipped_expiries"][0]["expiry"] == "20261214"
    c0 = res["scenarios"]["call_range_edge"]["best_roi"]
    assert c0 is not None and c0["strike"] == 102.0
    assert c0["tau_out_min"] < c0["tau_entry_min"] <= c0["tau_in_min"]
    assert c0["sell_price_executable"] <= c0["sell_price"]
    assert c0["sell_price_executable"] > c0["buy_price"]
    assert c0["iv_solved"] >= _MIN_IV


def test_frontend_range_pricer_v2_node_vm_no_ai_spoof_and_top5_pick():
    node = shutil.which("node")
    assert node
    js_path = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "desk-range-pricer.js"
    script = r"""
const fs = require("fs");
const vm = require("vm");
let lastFetch = null;
const window = {
  document: { querySelector() { return null; } },
  fetch(url, opts) {
    lastFetch = { url, body: JSON.parse(opts.body) };
    return Promise.resolve({ json: () => Promise.resolve({ ok: true, preview_id: "prv_v2", sheet: {}, canonical_payload: {} }) });
  },
  OrderHub: { openPreviewFromServer() {} },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const P = window.DeskRangePricer;
const calcHtml = P.inlineCalculatorHtml("AAPL", 103.0, {});
if (calcHtml.indexOf('value="5" selected') < 0) throw new Error("max_dte=5 not default selected");
if (calcHtml.indexOf('data-rp-f="strike"') < 0) throw new Error("missing strike input");

let clickHandler = null;
const box = {
  _rpBound: false,
  innerHTML: "",
  addEventListener(ev, fn) { if (ev === "click") clickHandler = fn; },
  querySelector() { return null; },
};
P.renderInto(box, {
  ok: true,
  plan_id: "rng_v2",
  symbol: "AAPL",
  spot: 103.0,
  low_price: 100.0,
  high_price: 105.0,
  notes: [],
  scenarios: {
    call_range_edge: {
      ok: true,
      best_roi: {
        candidate_id: "AAPL:20261210:102:C:820201:range_edge",
        symbol: "AAPL", expiry: "20261210", dte: 3, strike: 102, right: "C", qty: 1,
        buy_price: 1.25, sell_price: 4.10, sell_price_executable: 3.85,
        scenario_net_roi_pct: 225, scenario_exec_roi_pct: 205, expected_roi_pct: 80,
        net_profit_usd: 280, net_profit_exec_usd: 255, p_round_trip: 42,
        stress_worst_roi_pct: 120, stress_best_roi_pct: 260, delta: 0.58, spread_pct: 5.2,
        suggested_underlying_stop: 97.5, est_option_at_stop: 0.45,
        underlying_trigger: { op: "le", price: 100 },
        exit_underlying_trigger: { op: "ge", price: 105 },
        warnings: [],
      },
      candidates: [
        {
          candidate_id: "AAPL:20261210:102:C:820201:range_edge",
          symbol: "AAPL", expiry: "20261210", dte: 3, strike: 102, right: "C", qty: 1,
          buy_price: 1.25, sell_price: 4.10, sell_price_executable: 3.85,
          scenario_net_roi_pct: 225, scenario_exec_roi_pct: 205, expected_roi_pct: 80,
          net_profit_usd: 280, net_profit_exec_usd: 255, p_round_trip: 42,
          stress_worst_roi_pct: 120, stress_best_roi_pct: 260, delta: 0.58, spread_pct: 5.2,
          underlying_trigger: { op: "le", price: 100 }, exit_underlying_trigger: { op: "ge", price: 105 }, warnings: [],
        },
        {
          candidate_id: "AAPL:20261210:104:C:820401:range_edge",
          symbol: "AAPL", expiry: "20261210", dte: 3, strike: 104, right: "C", qty: 1,
          buy_price: 0.70, sell_price: 2.35, sell_price_executable: 2.15,
          scenario_net_roi_pct: 230, scenario_exec_roi_pct: 200, expected_roi_pct: 70,
          net_profit_usd: 162, net_profit_exec_usd: 142, p_round_trip: 38,
          stress_worst_roi_pct: 100, stress_best_roi_pct: 250, delta: 0.44, spread_pct: 7.4,
          underlying_trigger: { op: "le", price: 100 }, exit_underlying_trigger: { op: "ge", price: 105 }, warnings: [],
        },
      ],
    },
    put_range_edge: { ok: false, message: "无" },
  },
});
if (calcHtml.indexOf('placeholder="行权价"') < 0) throw new Error("expected compact strike placeholder");
if (box.innerHTML.indexOf('data-rp-order="conditional_bracket"') < 0) throw new Error("missing conditional_bracket btn");
if (box.innerHTML.indexOf("rp-cand-tbl") < 0) throw new Error("missing top 5 table");
// 选中 104C 后即使重新挂载到新 DOM 容器（模拟轮询刷新），仍保留 plan_id 级选中状态
const pickRow104 = {
  getAttribute(k) {
    return { "data-rp-bucket": "call_range_edge", "data-rp-pick-cand": "AAPL:20261210:104:C:820401:range_edge" }[k] || "";
  },
};
clickHandler({ target: { closest(sel) { return sel === "[data-rp-pick-cand]" ? pickRow104 : null; } } });
const freshBox2 = { _rpBound: false, innerHTML: "", addEventListener() {}, querySelector() { return null; } };
P.renderInto(freshBox2, {
  ok: true,
  plan_id: "rng_v2",
  symbol: "AAPL",
  spot: 103.0,
  low_price: 100.0,
  high_price: 105.0,
  notes: [],
  scenarios: {
    call_range_edge: {
      ok: true,
      best_roi: {
        candidate_id: "AAPL:20261210:102:C:820201:range_edge",
        symbol: "AAPL", expiry: "20261210", dte: 3, strike: 102, right: "C", qty: 1,
        buy_price: 1.25, sell_price: 4.10, sell_price_executable: 3.85,
        scenario_net_roi_pct: 225, scenario_exec_roi_pct: 205, expected_roi_pct: 80,
        net_profit_usd: 280, net_profit_exec_usd: 255, p_round_trip: 42,
        stress_worst_roi_pct: 120, stress_best_roi_pct: 260, delta: 0.58, spread_pct: 5.2,
        suggested_underlying_stop: 97.5, est_option_at_stop: 0.45,
        underlying_trigger: { op: "le", price: 100 }, exit_underlying_trigger: { op: "ge", price: 105 }, warnings: [],
      },
      candidates: [
        {
          candidate_id: "AAPL:20261210:102:C:820201:range_edge",
          symbol: "AAPL", expiry: "20261210", dte: 3, strike: 102, right: "C", qty: 1,
          buy_price: 1.25, sell_price: 4.10, sell_price_executable: 3.85,
          scenario_net_roi_pct: 225, scenario_exec_roi_pct: 205, expected_roi_pct: 80,
          net_profit_usd: 280, net_profit_exec_usd: 255, p_round_trip: 42,
          stress_worst_roi_pct: 120, stress_best_roi_pct: 260, delta: 0.58, spread_pct: 5.2,
          underlying_trigger: { op: "le", price: 100 }, exit_underlying_trigger: { op: "ge", price: 105 }, warnings: [],
        },
        {
          candidate_id: "AAPL:20261210:104:C:820401:range_edge",
          symbol: "AAPL", expiry: "20261210", dte: 3, strike: 104, right: "C", qty: 1,
          buy_price: 0.70, sell_price: 2.35, sell_price_executable: 2.15,
          scenario_net_roi_pct: 230, scenario_exec_roi_pct: 200, expected_roi_pct: 70,
          net_profit_usd: 162, net_profit_exec_usd: 142, p_round_trip: 38,
          stress_worst_roi_pct: 100, stress_best_roi_pct: 250, delta: 0.44, spread_pct: 7.4,
          underlying_trigger: { op: "le", price: 100 }, exit_underlying_trigger: { op: "ge", price: 105 }, warnings: [],
        },
      ],
    },
    put_range_edge: { ok: false, message: "无" },
  },
});
if (freshBox2.innerHTML.indexOf('data-rp-cid="AAPL:20261210:104:C:820401:range_edge"') < 0) throw new Error("did not preserve picked 104C across re-render");
const fakeBtn = {
  disabled: false,
  getAttribute(k) {
    return {
      "data-rp-plan": "rng_v2",
      "data-rp-cid": "AAPL:20261210:102:C:820201:range_edge",
      "data-rp-qty": "1",
      "data-rp-order": "conditional_bracket",
      "data-rp-with-sl": "",
    }[k] || "";
  },
  closest() { return null; },
};
clickHandler({ target: { closest(sel) { return sel === "[data-rp-order]" ? fakeBtn : null; } } });
if (!lastFetch || lastFetch.url !== "/api/options/range-preview") throw new Error("did not fetch range-preview");
if (lastFetch.body.ai_initiated) throw new Error("must not send ai_initiated=true from panel button");
if (lastFetch.body.execution_plan !== "conditional_bracket") throw new Error("wrong execution_plan");
console.log("ok");
"""
    p = subprocess.run([node, "-e", script, str(js_path)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr or p.stdout
    assert "ok" in p.stdout
