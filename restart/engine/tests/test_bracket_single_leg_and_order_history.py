"""单双腿附带止盈/止损括号单、AI 数量与防漂移门禁、语音解析与订单全生命周期追溯综合测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import _merge_order
from ibkr_engine.models import ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.order_history_store import (
    amend_counts_by_order,
    query_order_history,
    query_orders_archive,
    record_order_delta,
)
from ibkr_engine.trading.bracket import classify, make_record, read_record, save_record
from ibkr_engine.trading.confirm_id import voice_recital_error
from ibkr_engine.trading.submit import (
    _classify_legs_topology,
    _policy_for_draft,
    cancel_confirmed_order,
    submit_confirmed_draft,
)
from ibkr_engine.voice_order.parser import parse_voice_order
from ibkr_engine.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]
WEB_STATIC = REPO_ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static"


class _MockGateway:
    def __init__(self) -> None:
        self.placed: list[dict] = []
        self.cancelled: list[int] = []
        self.what_if_result = None
        self._next_id = 81000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self) -> int:
        oid = self._next_id
        self._next_id += 1
        return oid

    def _place(self, order_id, contract, order) -> None:
        self.placed.append({"order_id": int(order_id), "contract": contract, "order": order})
        if getattr(order, "whatIf", False):
            self.what_if_result = {"margin": "初始 +100，维持 +80", "warnings": [], "reject": ""}

    def _cancel(self, order_id) -> None:
        self.cancelled.append(int(order_id))


def _insert_submit_log(store, *, draft_id: str, actor: str, channel: str, action: str, params: dict, ib_order_id: int | None, status: str, detail: str, at: str) -> None:
    with store.conn:
        store.conn.execute(
            "INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (draft_id, at, actor, channel, action, json.dumps(params, ensure_ascii=False), ib_order_id, status, detail),
        )


def _seed_market(fake, clock) -> None:
    fake.connect()
    fake.set_readonly(confirmed=False)
    fake.set_quotes(
        [
            Quote(symbol="AAPL", con_id=265598, last=190.0, bid=189.9, ask=190.1, close=188.0, ts=clock.now_utc()),
            Quote(symbol="NVDA", con_id=4815747, last=140.0, bid=139.95, ask=140.05, close=139.0, ts=clock.now_utc()),
        ]
    )
    fake.set_option_chain("NVDA", expirations=["20261218"], strikes=[140.0])
    fake.set_option_quotes(
        "NVDA",
        "20261218",
        [
            {
                "strike": 140.0,
                "call": {"con_id": 914001, "bid": 5.4, "ask": 5.6, "last": 5.5, "iv": 0.45, "delta": 0.52, "oi": 1000, "volume": 200},
                "put": {"con_id": 914002, "bid": 4.8, "ask": 5.0, "last": 4.9, "iv": 0.47, "delta": -0.48, "oi": 900, "volume": 180},
            }
        ],
    )


def _preview_and_commit(client: TestClient, payload: dict) -> dict:
    pv = client.post("/api/order-ticket/preview", json=payload).json()
    assert pv.get("ok") is True, pv
    return client.post("/api/order-ticket/commit", json={**payload, "preview_id": pv["preview_id"]}).json()


def test_single_tp_and_single_sl_brackets_stk_and_opt(engine, fake, clock):
    _seed_market(fake, clock)
    gw = _MockGateway()
    engine.order_client = gw
    engine.cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "trading_enabled": True})
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 1) STK BUY LMT + 单附止盈（2 腿，含 outside_rth=True 仅传父单，不写 1 元素 child_order_ids）
    tp_res = _preview_and_commit(
        client,
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "BUY",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 190.0,
            "tif": "DAY",
            "outside_rth": True,
            "take_profit": True,
            "take_profit_price": 205.0,
            "confirmed": True,
            "client_nonce": "stk_tp_only_1",
        },
    )
    assert tp_res["placed"] is True, tp_res
    assert "止损限价单可能不成交" not in json.dumps(tp_res["sheet"], ensure_ascii=False)
    live_tp = [p for p in gw.placed if not getattr(p["order"], "whatIf", False)]
    assert len(live_tp) == 2
    assert [bool(p["order"].transmit) for p in live_tp] == [False, True]
    assert bool(live_tp[0]["order"].outsideRth) is True
    assert bool(live_tp[1]["order"].outsideRth) is False
    assert live_tp[1]["order"].parentId == live_tp[0]["order_id"]
    assert live_tp[1]["order"].ocaGroup
    draft_tp = engine.store.get_draft(tp_res["draft_id"])
    assert "child_order_ids" not in (draft_tp.extra or {})
    rec_tp = read_record(engine.store.conn, draft_tp)
    assert rec_tp["take_profit"]["order_id"] == live_tp[1]["order_id"]
    assert rec_tp["stop_loss"]["order_id"] == 0

    # 2) STK BUY LMT + 单附止损（2 腿 STP LMT）
    gw.placed.clear()
    sl_res = _preview_and_commit(
        client,
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "BUY",
            "qty": 5,
            "order_type": "LMT",
            "limit_price": 190.0,
            "stop_loss": True,
            "stop_loss_price": 182.0,
            "stop_loss_limit": 181.0,
            "confirmed": True,
            "client_nonce": "stk_sl_only_1",
        },
    )
    assert sl_res["placed"] is True, sl_res
    assert "止损限价单可能不成交" not in json.dumps(sl_res["sheet"], ensure_ascii=False)
    live_sl = [p for p in gw.placed if not getattr(p["order"], "whatIf", False)]
    assert len(live_sl) == 2
    assert [bool(p["order"].transmit) for p in live_sl] == [False, True]
    assert live_sl[1]["order"].orderType == "STP LMT"
    assert float(live_sl[1]["order"].auxPrice) == 182.0
    assert float(live_sl[1]["order"].lmtPrice) == 181.0
    draft_sl = engine.store.get_draft(sl_res["draft_id"])
    assert "child_order_ids" not in (draft_sl.extra or {})
    rec_sl = read_record(engine.store.conn, draft_sl)
    assert rec_sl["stop_loss"]["order_id"] == live_sl[1]["order_id"]
    assert rec_sl["take_profit"]["order_id"] == 0

    # 3) OPT SELL LMT + 单附止盈（2 腿，含无止损风险提醒 + classify 识别 BUY 子腿）
    gw.placed.clear()
    opt_sell_tp = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "SELL",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 5.5,
            "take_profit": True,
            "take_profit_price": 3.0,
            "confirmed": True,
            "client_nonce": "opt_sell_tp_1",
        },
    )
    assert opt_sell_tp["placed"] is True, opt_sell_tp
    assert any("裸空敞口风险" in w for w in (opt_sell_tp["sheet"].get("warnings") or []))
    live_opt = [p for p in gw.placed if not getattr(p["order"], "whatIf", False)]
    assert [p["order"].action for p in live_opt] == ["SELL", "BUY"]
    draft_opt = engine.store.get_draft(opt_sell_tp["draft_id"])
    assert classify(None, draft_opt, ObservedOrder(ib_order_id=999999, perm_id=1, client_id=engine.cfg.ib_client_id, symbol="NVDA", side="BUY", qty=1, filled=0, remaining=1, limit_price=3.0, status="Submitted")) == "child"

    # 4) 正股卖空开仓附挂现已开放（空仓允许、带裸空提醒），平仓不允许附挂、期权 outside_rth 拒绝
    pv_stk_sell = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "qty": 5, "limit_price": 190.0, "take_profit": True, "take_profit_price": 180.0},
    ).json()
    assert pv_stk_sell["ok"] is True
    assert any("裸空" in w for w in (pv_stk_sell["sheet"].get("warnings") or []))

    fake.set_positions([Position("AAPL", 265598, qty=10, avg_cost=180.0, market_price=190.0)])
    pv_close = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "intent": "close", "qty": 5, "limit_price": 190.0, "take_profit": True, "take_profit_price": 200.0},
    ).json()
    assert pv_close["ok"] is False

    pv_opt_rth = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "NVDA", "sec_type": "OPT", "expiry": "20261218", "strike": 140.0, "right": "C", "side": "BUY", "qty": 1, "limit_price": 5.5, "outside_rth": True, "stop_loss": True, "stop_loss_price": 4.0},
    ).json()
    assert pv_opt_rth["ok"] is False


def test_bracket_topology_guard_voice_recital_and_amend_cancel(cfg, store, clock, fake):
    _seed_market(fake, clock)
    gw = _MockGateway()
    live_cfg = cfg.__class__(**{**cfg.__dict__, "trading_enabled": True})

    # 1) 拓扑白名单：1 腿或错序腿严禁静默降级为单腿提交
    assert _classify_legs_topology([], {}) == ("single", "")
    bad_topo, bad_err = _classify_legs_topology([{"role": "parent"}], {})
    assert bad_topo == "" and "仅支持 2 腿或 3 腿" in bad_err
    bad_order, err2 = _classify_legs_topology([{"role": "take_profit"}, {"role": "parent"}], {})
    assert bad_order == "" and "必须为主单" in err2

    # 2) 语音口头复述支持 2 腿并校验止损触发价
    legs_2 = [
        {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 2, "limit_price": 190.0, "stop_price": None, "notional_usd": 380.0},
        {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 2, "limit_price": 180.0, "stop_price": 182.0, "notional_usd": 360.0},
    ]
    draft, _ = store.create_draft(
        OrderIntent(
            idempotency_key="voice-2leg-1",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=2.0,
            order_type="LMT",
            limit_price=190.0,
            reason="2leg",
            target_qty=2.0,
            current_qty=0.0,
            notional_usd=380.0,
            expires_at=(clock.now_utc() + timedelta(minutes=15)).isoformat(),
            extra={
                "source": "ticket",
                "sec_type": "STK",
                "tif": "DAY",
                "outside_rth": False,
                "bracket": True,
                "legs": legs_2,
                "expires_at": (clock.now_utc() + timedelta(minutes=15)).isoformat(),
                "quote": {"last": 190.0, "ts": clock.now_utc().isoformat(), "delayed": False},
            },
        )
    )
    draft = store.transition(draft.id, DraftState.PENDING_CONFIRM, "test")
    cred_bad_stop = {
        "draft_id": draft.id,
        "channel": "voice",
        "actor": "assistant",
        "utterance": "可以",
        "confirmed_at": clock.now_utc().isoformat(),
        "symbol": "AAPL",
        "side": "BUY",
        "qty": 2.0,
        "order_type": "LMT",
        "limit_price": 190.0,
        "tif": "DAY",
        "notional": 380.0,
        "legs": [legs_2[0], {**legs_2[1], "stop_price": 175.0}],
    }
    assert "触发价" in voice_recital_error(draft, cred_bad_stop, action="submit")

    cred_ok = {**cred_bad_stop, "legs": legs_2}
    assert voice_recital_error(draft, cred_ok, action="submit") == ""
    out = submit_confirmed_draft(
        store,
        live_cfg,
        gw,
        draft.id,
        cred_ok,
        quote=fake.quotes()[0],
    )
    assert out.ok is True and out.status == "submitted"
    save_draft = store.get_draft(draft.id)
    rec = read_record(store.conn, save_draft)
    p_oid = rec["parent"]["order_id"]
    sl_oid = rec["stop_loss"]["order_id"]
    assert p_oid > 0 and sl_oid > 0 and rec["take_profit"]["order_id"] == 0

    # 3) 2-leg 单附止损改价（止损腿）+ 整组撤单能完整撤掉 [parent, stop_loss]
    from ibkr_engine.trading.submit import amend_confirmed_order

    fake._open_orders = [
        ObservedOrder(ib_order_id=p_oid, perm_id=501, client_id=live_cfg.ib_client_id, order_ref=draft.id, symbol="AAPL", side="BUY", qty=2, filled=0, remaining=2, limit_price=190.0, order_type="LMT", status="Submitted"),
        ObservedOrder(ib_order_id=sl_oid, perm_id=502, client_id=live_cfg.ib_client_id, order_ref=draft.id, symbol="AAPL", side="SELL", qty=2, filled=0, remaining=2, limit_price=180.0, aux_price=182.0, order_type="STP LMT", parent_id=p_oid, status="PreSubmitted"),
    ]
    a_out = amend_confirmed_order(
        store,
        live_cfg,
        gw,
        draft.id,
        {
            **cred_ok,
            "leg": "stop_loss",
            "order_id": sl_oid,
            "side": "SELL",
            "qty": 2,
            "order_type": "STP LMT",
            "limit_price": 179.0,
            "notional": 358.0,
        },
        limit_price=179.0,
        stop_price=181.0,
        quote=fake.quotes()[0],
        book=fake,
    )
    assert a_out.ok is True and a_out.status == "amended", a_out
    gw.cancelled.clear()
    c_out = cancel_confirmed_order(store, live_cfg, gw, draft.id, cred_ok, book=fake)
    assert c_out.ok is True
    assert set(gw.cancelled) == {p_oid, sl_oid}


def test_ai_preview_strict_qty_close_drift_409_and_oca_policy(engine, fake, clock):
    _seed_market(fake, clock)
    gw = _MockGateway()
    engine.order_client = gw
    engine.cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "trading_enabled": True})
    app = create_app(engine)
    broker = app.state.ai_broker
    rid, _tok = broker.start_run()

    # 1) open 省略/0/-1 数量必须明确报错，绝不静默回落成 100 股或 1 张
    for bad_q in (None, "", 0, -1):
        res = broker.dispatch(
            engine,
            rid,
            "prepare_order_preview",
            {"symbol": "AAPL", "side": "BUY", "intent": "open", "qty": bad_q, "limit_price": 190.0},
        )
        assert res["ok"] is False
        assert "qty" in res["error"] or "数量" in res["error"]

    # 2) AI 2-leg 单附止盈期权卖出开仓预览暴露 attached_legs_zh / preview_ref / 无止损风险警告
    res_opt = broker.dispatch(
        engine,
        rid,
        "prepare_order_preview",
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "SELL",
            "qty": 1,
            "limit_price": 5.5,
            "take_profit_price": 3.0,
            "note": "仅附止盈卖 Call",
        },
    )
    assert res_opt["ok"] is True, res_opt
    assert "preview_ref" in res_opt and "..." in res_opt["preview_ref"]
    assert "止盈限价 3" in res_opt["attached_legs_zh"]
    assert any("裸空敞口风险" in w for w in res_opt["warnings"])
    assert "confirm_token" not in json.dumps(res_opt)
    engine.dismiss_order_preview(res_opt["preview_id"])

    # 3) close 省略 qty 自动推导全部可平量，但在 commit 前若持仓反手 +5 -> -5 返回 409
    fake.set_positions([Position("AAPL", 265598, qty=5, avg_cost=180.0, market_price=190.0)])
    rid2, _ = broker.start_run()
    res_close = broker.dispatch(
        engine,
        rid2,
        "prepare_order_preview",
        {"symbol": "AAPL", "intent": "close", "limit_price": 191.0, "note": "全平 AAPL"},
    )
    assert res_close["ok"] is True, res_close
    assert any("卖出平仓" in " ".join(r) for r in res_close["sheet"]["rows"])
    fake.set_positions([Position("AAPL", 265598, qty=-5, avg_cost=190.0, market_price=190.0)])
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    engine._order_previews._records[res_close["preview_id"]]["created_mono"] -= 1.2
    commit_drift = client.post(
        "/api/order-ticket/commit",
        json={
            "preview_id": res_close["preview_id"],
            "symbol": "AAPL",
            "side": "SELL",
            "intent": "close",
            "qty": 5,
            "order_type": "LMT",
            "limit_price": 191.0,
            "confirmed": True,
        },
    )
    assert commit_drift.status_code == 409
    assert "方向" in commit_drift.json()["message"]

    # 4) AI oca_tp_sl 省略 qty 推导全持仓，并且 _policy_for_draft 放行已校验 2 腿 OCA，而禁止 AI 正股 MKT
    fake.set_positions([Position("AAPL", 265598, qty=4, avg_cost=180.0, market_price=190.0)])
    rid3, _ = broker.start_run()
    res_oca = broker.dispatch(
        engine,
        rid3,
        "prepare_order_preview",
        {"symbol": "AAPL", "intent": "oca_tp_sl", "take_profit_price": 210.0, "stop_loss_price": 178.0, "stop_loss_limit": 177.0, "note": "持仓保护"},
    )
    assert res_oca["ok"] is True, res_oca
    # AI 预览强制 1s 服务端驻留门禁：未满 1s 提交必须拦截且不作废原 preview_id
    fast_oca = client.post(
        "/api/order-ticket/commit",
        json={
            "preview_id": res_oca["preview_id"],
            "symbol": "AAPL",
            "side": "SELL",
            "intent": "oca_tp_sl",
            "qty": 4,
            "order_type": "OCA",
            "limit_price": 210.0,
            "stop_price": 178.0,
            "take_profit": True,
            "take_profit_price": 210.0,
            "stop_loss": True,
            "stop_loss_price": 178.0,
            "stop_loss_limit": 177.0,
            "confirmed": True,
        },
    )
    assert fast_oca.status_code == 409 and "至少等待 1 秒" in fast_oca.json()["message"]
    engine._order_previews._records[res_oca["preview_id"]]["created_mono"] -= 1.2
    commit_oca = client.post(
        "/api/order-ticket/commit",
        json={
            "preview_id": res_oca["preview_id"],
            "symbol": "AAPL",
            "side": "SELL",
            "intent": "oca_tp_sl",
            "qty": 4,
            "order_type": "OCA",
            "limit_price": 210.0,
            "stop_price": 178.0,
            "take_profit": True,
            "take_profit_price": 210.0,
            "stop_loss": True,
            "stop_loss_price": 178.0,
            "stop_loss_limit": 177.0,
            "confirmed": True,
        },
    )
    assert commit_oca.status_code == 200 and commit_oca.json()["placed"] is True, commit_oca.json()

    mkt_draft = engine.store.create_draft(
        OrderIntent(
            idempotency_key="ai-mkt-blocked",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=1,
            order_type="MKT",
            limit_price=0.0,
            reason="bad",
            target_qty=1,
            current_qty=0,
            notional_usd=190.0,
            extra={"source": "ai_preview", "sec_type": "STK"},
        )
    )[0]
    assert _policy_for_draft(mkt_draft, clock.now_utc()).ok is False


def test_voice_parser_single_leg_brackets_close_and_opt_oca():
    # 1) 正股平仓识别
    cls = parse_voice_order("AAPL 平仓卖出 10 股限价 195")
    assert cls["ok"] is True and cls["payload"]["intent"] == "close"
    assert cls["payload"]["side"] == "SELL" and cls["payload"]["qty"] == 10.0

    # 2) 期权持仓 OCA 抽取合约要素
    oca_opt = parse_voice_order("AAPL 持仓 2026年12月18日 230 看涨期权 2张 止盈 8.5 止损 4.2")
    assert oca_opt["ok"] is True, oca_opt
    p_oca = oca_opt["payload"]
    assert p_oca["sec_type"] == "OPT" and p_oca["expiry"] == "20261218"
    assert p_oca["strike"] == 230.0 and p_oca["right"] == "C" and p_oca["intent"] == "oca_tp_sl"

    # 3) 正股 & 期权单附止损 + 独立 STP LMT 互不干扰
    stk_sl = parse_voice_order("买入 AAPL 10 股 限价 180 止损触发 172 止损限价 170")
    assert stk_sl["ok"] is True
    assert stk_sl["payload"].get("take_profit") is not True
    assert stk_sl["payload"]["stop_loss"] is True and stk_sl["payload"]["stop_loss_price"] == 172.0 and stk_sl["payload"]["stop_loss_limit"] == 170.0

    standalone_stp = parse_voice_order("卖出 AAPL 10 股 止损限价 180 触发价 182")
    assert standalone_stp["ok"] is True
    assert standalone_stp["payload"]["order_type"] == "STP LMT"
    assert standalone_stp["payload"].get("stop_loss") is not True

    opt_sl = parse_voice_order("买入 NVDA 2026年12月18日 140看涨期权 1张 限价 5.5 止损触发 3.2")
    assert opt_sl["ok"] is True
    assert opt_sl["payload"]["stop_loss"] is True and opt_sl["payload"]["stop_loss_limit"] == 3.2
    assert opt_sl["payload"].get("take_profit") is not True


def test_order_history_attribution_dedup_outside_rth_isolation_and_related_legs(cfg, store, clock):
    cid = cfg.ib_client_id
    # 1) _attribute_source: 忽略 rejected，只认 [-12s, +2s] 内 AI/面板 submit_log
    t0 = clock.now_utc()
    d_ai, _ = store.create_draft(
        OrderIntent(
            idempotency_key="hist-ai-1",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=10,
            order_type="LMT",
            limit_price=190.0,
            reason="ai",
            target_qty=10,
            current_qty=0,
            notional_usd=1900.0,
            extra={
                "source": "ai_preview",
                "ai_initiated": True,
                "parent_order_id": 7001,
                "bracket": True,
                "legs": [
                    {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 10, "limit_price": 190.0, "stop_price": None},
                    {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 10, "limit_price": 205.0, "stop_price": None},
                ],
            },
        )
    )
    save_record(store, d_ai.id, make_record(7001, 7002, 0))
    _insert_submit_log(
        store,
        draft_id=d_ai.id,
        actor="panel",
        channel="panel",
        action="amend",
        params={"limit_price": 188.0, "ai_run_id": "run_secret_123", "state_digest": "deadbeef", "preview_id": "prv_secret_full_123456"},
        ib_order_id=7001,
        status="rejected",
        detail="rejected test",
        at=(t0 + timedelta(seconds=1)).isoformat(),
    )
    _insert_submit_log(
        store,
        draft_id=d_ai.id,
        actor="panel",
        channel="panel",
        action="place",
        params={
            "source": "ai_preview",
            "ai_initiated": True,
            "preview_ref": "prv_abcd...wxyz",
            "ai_note": "客户要求挂 190 买入附 205 止盈",
            "ai_run_id": "run_secret_999",
            "state_digest": "cafebabe",
            "limit_price": 190.0,
            "qty": 10,
        },
        ib_order_id=7001,
        status="Submitted",
        detail="Submitted",
        at=t0.isoformat(),
    )

    o0 = ObservedOrder(ib_order_id=7001, perm_id=9001, client_id=cid, order_ref=d_ai.id, symbol="AAPL", side="BUY", qty=10, filled=0, remaining=10, limit_price=190.0, order_type="LMT", tif="DAY", outside_rth=True, conditions_summary="AAPL >= 189", status="Submitted")
    record_order_delta(store.conn, prev=None, merged=o0, engine_client_id=cid, at_iso=(t0 + timedelta(seconds=2)).isoformat())

    # 2) ibapi_session._merge_order 支持 from_status=False 清除 outside_rth / conditions_summary
    merged_status = _merge_order(
        o0,
        ObservedOrder(ib_order_id=7001, perm_id=9001, client_id=cid, symbol="AAPL", side="BUY", qty=10, filled=0, remaining=10, limit_price=190.0, status="Submitted", outside_rth=False, conditions_summary=""),
        from_status=True,
    )
    assert merged_status.outside_rth is True and merged_status.conditions_summary == "AAPL >= 189"

    # 3) 单次回调同时改 limit_price + outside_rth + conditions_summary，按 1 次改单计
    _insert_submit_log(
        store,
        draft_id=d_ai.id,
        actor="panel",
        channel="panel",
        action="amend",
        params={
            "source": "ai_action_preview",
            "ai_initiated": True,
            "leg": "parent",
            "preview_ref": "apv_1234...9999",
            "ai_note": "取消条件并调至 189",
            "ai_run_id": "run_secret_999",
            "state_digest": "digest_hide",
            "limit_price": 189.0,
        },
        ib_order_id=7001,
        status="Submitted",
        detail="",
        at=(t0 + timedelta(seconds=5)).isoformat(),
    )
    merged_full = _merge_order(
        o0,
        ObservedOrder(ib_order_id=7001, perm_id=9001, client_id=cid, order_ref=d_ai.id, symbol="AAPL", side="BUY", qty=10, filled=0, remaining=10, limit_price=189.0, order_type="LMT", tif="DAY", outside_rth=False, conditions_summary="", status="Submitted"),
        from_status=False,
    )
    assert merged_full.outside_rth is False and merged_full.conditions_summary == ""
    n_ins = record_order_delta(store.conn, prev=o0, merged=merged_full, engine_client_id=cid, from_status=False, at_iso=(t0 + timedelta(seconds=6)).isoformat())
    assert n_ins == 3  # limit_price + outside_rth + conditions_summary

    by_perm, by_oid = amend_counts_by_order(store.conn)
    assert by_perm[9001] == 1 and by_oid[7001] == 1

    # 4) 验证同 ib_order_id 不同 perm_id 绝不串单，且 >200 条返回最新 N 条 + submit_log 脱敏
    other = ObservedOrder(ib_order_id=7001, perm_id=88888, client_id=0, symbol="TSLA", side="SELL", qty=3, filled=0, remaining=3, limit_price=250.0, status="Submitted")
    record_order_delta(store.conn, prev=None, merged=other, engine_client_id=cid, at_iso=(t0 + timedelta(seconds=7)).isoformat())
    for idx in range(205):
        store.conn.execute(
            "INSERT INTO order_change_log (at, perm_id, client_id, ib_order_id, draft_id, symbol, contract_desc, event_type, source, field, old_value, new_value, detail_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ((t0 + timedelta(seconds=10 + idx)).isoformat(), 9001, cid, 7001, d_ai.id, "AAPL", "AAPL", "status_change", "ib_callback", "status", "Submitted", f"S_{idx}", "{}"),
        )
    store.conn.commit()

    hist = query_order_history(store.conn, perm_id=9001, ib_order_id=7001, limit=50)
    dumped = json.dumps(hist, ensure_ascii=False)
    assert "TSLA" not in dumped
    assert "run_secret" not in dumped
    assert "state_digest" not in dumped and "deadbeef" not in dumped and "cafebabe" not in dumped and "digest_hide" not in dumped
    assert "prv_secret_full_123456" not in dumped
    assert "客户要求挂 190 买入附 205 止盈" in dumped
    assert "S_204" in dumped  # 最新事件未被截断掉
    assert len(hist["related_legs"]) == 2
    assert hist["related_legs"][0]["ib_order_id"] == 7001 and hist["related_legs"][1]["ib_order_id"] == 7002

    # 5) EXPLAIN QUERY PLAN 验证 submit_log 新建双索引生效
    plan1 = store.conn.execute("EXPLAIN QUERY PLAN SELECT id FROM submit_log WHERE ib_order_id=? ORDER BY at DESC LIMIT 1", (7001,)).fetchall()
    plan2 = store.conn.execute("EXPLAIN QUERY PLAN SELECT id FROM submit_log WHERE draft_id=? ORDER BY at DESC LIMIT 1", (d_ai.id,)).fetchall()
    assert any("idx_submit_oid_at" in str(dict(r)) for r in plan1), [dict(r) for r in plan1]
    assert any("idx_submit_draft_at" in str(dict(r)) for r in plan2), [dict(r) for r in plan2]


def test_orders_archive_beyond_1000_source_filter_csv_and_frontend_vm(engine, store, clock):
    cid = engine.cfg.ib_client_id
    t0 = clock.now_utc()
    # 先插入一条较早的 AI 终态订单（带公式注入风险样本的 ai_note）
    d_old, _ = store.create_draft(
        OrderIntent(
            idempotency_key="arc-ai-old",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="META",
            con_id=107113386,
            side="BUY",
            qty=2,
            order_type="LMT",
            limit_price=500.0,
            reason="old",
            target_qty=2,
            current_qty=0,
            notional_usd=1000.0,
            extra={"source": "ai_preview", "ai_initiated": True, "ai_note": "=CMD|'/C calc'!A0"},
        )
    )
    _insert_submit_log(
        store,
        draft_id=d_old.id,
        actor="panel",
        channel="panel",
        action="place",
        params={"source": "ai_preview", "ai_initiated": True, "ai_note": "=CMD|'/C calc'!A0"},
        ib_order_id=3001,
        status="Submitted",
        detail="",
        at=t0.isoformat(),
    )
    meta_ord = ObservedOrder(ib_order_id=3001, perm_id=50001, client_id=cid, order_ref=d_old.id, symbol="META", side="BUY", qty=2, filled=2, remaining=0, limit_price=500.0, status="Filled")
    record_order_delta(store.conn, prev=None, merged=meta_ord, engine_client_id=cid, at_iso=(t0 + timedelta(seconds=1)).isoformat())

    # 插入超过 1100 条无关原始噪音事件 + 一条外部 TWS 撤单
    for idx in range(1105):
        store.conn.execute(
            "INSERT INTO order_change_log (at, perm_id, client_id, ib_order_id, draft_id, symbol, contract_desc, event_type, source, field, old_value, new_value, detail_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ((t0 + timedelta(seconds=10 + idx)).isoformat(), 60000 + (idx % 3), cid, 4000 + (idx % 3), "", "SPY", "SPY", "status_change", "ib_callback", "status", "Submitted", "Submitted", '{"symbol":"SPY","status":"Submitted"}'),
        )
    ext_ord = ObservedOrder(ib_order_id=0, perm_id=70001, client_id=0, symbol="TSLA", side="SELL", qty=3, filled=0, remaining=3, limit_price=240.0, status="Cancelled")
    record_order_delta(store.conn, prev=None, merged=ext_ord, engine_client_id=cid, at_iso=(t0 + timedelta(seconds=1500)).isoformat())
    store.conn.commit()

    # 1) 旧 AI 终态订单绝不被 1000 条截断丢失
    rows_ai = query_orders_archive(store.conn, source="ai", limit=50, engine_client_id=cid)
    assert any(r["symbol"] == "META" and r["source_kind"] == "ai" for r in rows_ai)
    rows_ext = query_orders_archive(store.conn, source="external_tws", limit=50, engine_client_id=cid)
    assert any(r["symbol"] == "TSLA" and r["source_kind"] == "external_tws" for r in rows_ext)

    # 2) CSV 导出：权限（tailscale 缺头禁止）、BOM、白名单与公式注入转义
    ts_cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "panel_auth": "tailscale"})
    orig_cfg = engine.cfg
    engine.cfg = ts_cfg
    try:
        denied_client = TestClient(create_app(engine))
        assert denied_client.get("/api/orders/archive.csv").status_code == 403
    finally:
        engine.cfg = orig_cfg
    client = TestClient(create_app(engine))
    resp = client.get("/api/orders/archive.csv?source=ai")
    assert resp.status_code == 200
    assert resp.content.startswith(b"\xef\xbb\xbf")
    text = resp.content.decode("utf-8-sig")
    assert "META" in text
    assert "'=CMD|'/C calc'!A0" in text
    assert "ai_run_id" not in text and "state_digest" not in text

    # 3) Node VM 验证前端 DeskOrdersHelper 来源筛选、CSV 按钮、关联腿与 XSS 转义
    node = shutil.which("node")
    assert node
    orders_js = WEB_STATIC / "desk-books-orders.js"
    subprocess.run([node, "--check", str(orders_js)], check=True)
    vm_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const code = fs.readFileSync(process.argv[1], "utf8");
const elements = {};
function mkEl(id) {
  return {
    id: id,
    hidden: false,
    innerHTML: "",
    children: [],
    style: {},
    classList: { add() {}, remove() {} },
    appendChild(child) { this.children.push(child); elements[child.id] = child; },
    onclick: null,
  };
}
elements["books-side"] = mkEl("books-side");
elements["books-detail-slot"] = mkEl("books-detail-slot");
elements["books-split"] = mkEl("books-split");

const ctx = {
  window: {},
  document: {
    getElementById: (id) => elements[id] || null,
    createElement: () => mkEl("books-history-slot"),
  },
  localStorage: { getItem: () => null, setItem() {} },
  fetch: (url) => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({
      symbol: "AAPL",
      ib_order_id: url.includes("ib_order_id=7002") ? 7002 : 7001,
      related_legs: [
        { role: "parent", role_zh: "主单", ib_order_id: 7001, limit_price: 190, is_current: !url.includes("7002") },
        { role: "take_profit", role_zh: "止盈腿", ib_order_id: 7002, limit_price: 205, is_current: url.includes("7002") },
      ],
      timeline: [
        { at: "2026-12-06T12:00:00Z", category: "操作指令", source: "ai_submit", source_zh: "AI 发起", event: "AI 发起报单 · 已提交", detail: "说明：<script>alert(1)</script>" }
      ],
    }),
  }),
};
ctx.window = ctx;
vm.runInNewContext(code, ctx);
const h = ctx.window.DeskOrdersHelper;
const tabsHtml = h.ordersTabsHtml([], [], "archive", "", 0, "ai");
assert(tabsHtml.includes('data-ord-arch-src="ai"') && tabsHtml.includes('data-ord-arch-csv="1"'));
assert(h.archiveHeadHtml().includes("来源"));
const archBody = h.archiveBodyHtml([
  { ib_order_id: 3001, symbol: "META", contract_label: "META", side: "BUY", qty: 2, limit_price: 500, status: "Filled", source_zh: "AI", ai_note: "<img src=x onerror=1>", amend_count: 1, updated_at: "2026-12-06T12:00:00Z" }
], "");
assert(archBody.includes("AI") && archBody.includes("已成交") && !archBody.includes("<img src=x"));
h.openOrderHistoryDrawer({ perm_id: 9001, ib_order_id: 7001, symbol: "AAPL" });
setImmediate(() => {
  const html = elements["books-history-slot"].innerHTML;
  assert(html.includes('data-ord-h-leg-oid="7002"'), html);
  assert(html.includes("止盈腿 #7002"), html);
  assert(!html.includes("<script>alert(1)</script>"), html);
});
"""
    subprocess.run([node, "-e", vm_script, str(orders_js)], check=True)
