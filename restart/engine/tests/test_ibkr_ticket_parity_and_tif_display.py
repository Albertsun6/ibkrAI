"""挂单对齐 IBKR 新版（正股卖空括号单、OPG 开盘竞价、EPD/ERL/OPG 兼容）与全站有效期/盘外展示回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ibkr_engine import glossary, order_history_store
from ibkr_engine.ib import safe_client
from ibkr_engine.models import DraftState, ObservedOrder, OrderIntent, Position
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.trading import order_checks, submit

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


class _BracketGateway:
    """捕获多腿发单的测试网关。"""

    def __init__(self):
        self.placed: list[tuple[int, object, object]] = []
        self._next = 95000
        self.what_if_result = {"margin": "初始 +5,000", "warnings": []}
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", lambda oid: None)

    def take_order_id(self) -> int:
        cur = self._next
        self._next += 1
        return cur

    def _place(self, order_id, contract, order):
        self.placed.append((int(order_id), contract, order))


def _et(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    from zoneinfo import ZoneInfo

    return datetime(year, month, day, hour, minute, tzinfo=ZoneInfo("America/New_York"))


def test_stk_short_bracket_preview_submit_and_guards(engine, fake):
    now = _et(2026, 12, 10, 10, 0)
    mkt = TicketMarket(last=100.0, bid=99.95, ask=100.05, position_qty=0.0, sec_type="STK", con_id=265598)

    # 1) 双腿正股卖空开仓括号单
    prep, err = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 100,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "take_profit": True,
            "take_profit_price": 90.0,
            "stop_loss": True,
            "stop_loss_price": 105.0,
            "stop_loss_limit": 105.5,
        },
        mkt,
        now=now,
    )
    assert err == "" and prep is not None
    assert len(prep.legs) == 3
    assert prep.legs[0]["side"] == "SELL"
    assert prep.legs[1]["role"] == "take_profit" and prep.legs[1]["side"] == "BUY" and prep.legs[1]["limit_price"] == 90.0
    assert prep.legs[2]["role"] == "stop" and prep.legs[2]["side"] == "BUY" and prep.legs[2]["stop_price"] == 105.0
    assert prep.sheet["warnings"] == []

    # 2) 仅勾止盈未设止损 -> 追加裸空风险提示
    prep_tp, err_tp = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 50,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "take_profit": True,
            "take_profit_price": 92.0,
            "stop_loss": False,
        },
        mkt,
        now=now,
    )
    assert err_tp == "" and prep_tp is not None
    assert len(prep_tp.legs) == 2
    assert any("裸空" in w for w in prep_tp.sheet["warnings"])

    # 3) 仅勾止损 -> 正常生成 2 腿
    prep_sl, err_sl = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 50,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "take_profit": False,
            "stop_loss": True,
            "stop_loss_price": 106.0,
            "stop_loss_limit": 106.5,
        },
        mkt,
        now=now,
    )
    assert err_sl == "" and prep_sl is not None and len(prep_sl.legs) == 2

    # 4) 当前持多头仓位或持仓查询失败 -> 拒绝卖空开仓括号单
    mkt_long = TicketMarket(last=100.0, bid=99.95, ask=100.05, position_qty=100.0, sec_type="STK", con_id=265598)
    bad_long, err_long = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 100,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "take_profit": True,
            "take_profit_price": 90.0,
        },
        mkt_long,
        now=now,
    )
    assert bad_long is None and "OCA" in err_long

    mkt_fail = TicketMarket(last=100.0, position_qty=0.0, position_query_failed=True, sec_type="STK", con_id=265598)
    bad_fail, err_fail = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 100,
            "order_type": "LMT",
            "limit_price": 100.0,
            "tif": "DAY",
            "stop_loss": True,
            "stop_loss_price": 105.0,
        },
        mkt_fail,
        now=now,
    )
    assert bad_fail is None and "无法核实持仓" in err_fail

    # 5) 端到端通过引擎预览 + 确认提交：验证模拟网关收到 3 条腿，且提交前若变为多头会被拦截
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    gw = _BracketGateway()
    engine.order_client = gw
    fake.set_readonly(confirmed=False)
    fake.set_positions([])
    pv = engine.order_ticket_preview(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 200.0,
            "tif": "DAY",
            "take_profit": True,
            "take_profit_price": 180.0,
            "stop_loss": True,
            "stop_loss_price": 210.0,
            "stop_loss_limit": 211.0,
        }
    )
    assert pv["ok"] is True
    # 模拟预览后、提交前突然变成多头持仓 -> commit 必须实时重读并拒绝
    fake.set_positions([Position(symbol="AAPL", qty=50, avg_cost=190.0, sec_type="STK", con_id=265598)])
    time.sleep(1.05)
    rej = engine.order_ticket_commit(
        pv["canonical_payload"],
        actor="panel",
        confirmed=True,
        preview_id=pv["preview_id"],
    )
    assert rej["ok"] is False and "OCA" in rej["message"]

    # 恢复空仓重新预览并确认提交 -> 3 条腿直达网关
    fake.set_positions([])
    pv2 = engine.order_ticket_preview(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "open",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 200.0,
            "tif": "DAY",
            "take_profit": True,
            "take_profit_price": 180.0,
            "stop_loss": True,
            "stop_loss_price": 210.0,
            "stop_loss_limit": 211.0,
        }
    )
    assert pv2["ok"] is True
    time.sleep(1.05)
    ok_res = engine.order_ticket_commit(
        pv2["canonical_payload"],
        actor="panel",
        confirmed=True,
        preview_id=pv2["preview_id"],
    )
    assert ok_res["ok"] is True and ok_res["placed"] is True
    live_orders = [o for (_oid, _c, o) in gw.placed if not getattr(o, "whatIf", False)]
    assert len(live_orders) == 3
    assert live_orders[0].action == "SELL" and live_orders[1].action == "BUY" and live_orders[2].action == "BUY"
    assert live_orders[1].parentId == live_orders[2].parentId and live_orders[1].parentId > 0


def test_opg_tif_rules_warnings_and_child_guard():
    mkt = TicketMarket(last=100.0, bid=99.95, ask=100.05, sec_type="STK", con_id=265598)
    early_et = _et(2026, 12, 10, 9, 10)
    late_et = _et(2026, 12, 10, 10, 5)

    # 1) 盘前 09:10 ET 提交 LOO（LMT+OPG）无截止警告；10:05 ET 提交 MOO（MKT+OPG）同时含截止与跳空警告
    p_loo, err = prepare_ticket(
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG"},
        mkt,
        now=early_et,
    )
    assert err == "" and p_loo is not None and p_loo.tif == "OPG"
    assert not any("09:28" in w for w in p_loo.sheet["warnings"])

    p_moo, err2 = prepare_ticket(
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "MKT", "tif": "OPG"},
        mkt,
        now=late_et,
    )
    assert err2 == "" and p_moo is not None and p_moo.tif == "OPG"
    assert any("09:28" in w for w in p_moo.sheet["warnings"])
    assert any("跳空" in w for w in p_moo.sheet["warnings"])

    # 2) OPG 全通道硬互斥拦截
    cases = [
        ({"symbol": "AAPL", "sec_type": "OPT", "expiry": "20261218", "strike": 100, "right": "C", "side": "BUY", "qty": 1, "order_type": "LMT", "limit_price": 2.0, "tif": "OPG"}, TicketMarket(last=2.0, sec_type="OPT", con_id=999, expiry="20261218", strike=100, right="C"), "美股正股"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "STP LMT", "stop_price": 102.0, "limit_price": 103.0, "tif": "OPG"}, mkt, "LOO"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG", "outside_rth": True}, mkt, "盘外"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG", "take_profit": True, "take_profit_price": 110.0}, mkt, "括号子单"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "oca_tp_sl", "qty": 50, "order_type": "OCA", "tif": "OPG", "take_profit": True, "take_profit_price": 110.0}, TicketMarket(last=100.0, position_qty=50.0, sec_type="STK", con_id=265598), "OCA"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 50, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG"}, TicketMarket(last=100.0, position_qty=50.0, sec_type="STK", con_id=265598), "清场"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG", "conditions": [{"k": "px", "op": "ge", "v": 101.0}]}, mkt, "触发条件"),
        ({"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 100.0, "tif": "OPG", "algo_strategy": "Adaptive"}, mkt, "自适应"),
        ({"symbol": "VWRA", "sec_type": "STK", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 140.0, "tif": "OPG"}, mkt, "VWRA"),
    ]
    for payload, cmkt, expected_kw in cases:
        res, msg = prepare_ticket(payload, cmkt, now=early_et)
        assert res is None, f"预期拦截 {payload}"
        assert expected_kw in msg, f"预期提示含 {expected_kw}，实际：{msg}"

    # 3) submit._build_leg_order 纵深防线：禁止任何子腿携带 OPG
    fake_draft = SimpleNamespace(id="d_opg_child", symbol="AAPL", con_id=265598, extra={"sec_type": "STK", "tif": "OPG"})
    permit = submit.SubmitPermit("d_opg_child", "place", 1001, True)
    with pytest.raises(safe_client.OrderSubmitForbidden):
        submit._build_leg_order(
            fake_draft,
            permit,
            {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 10, "limit_price": 110.0},
            parent_id=1000,
            oca="b_test",
            transmit=bool(1),
        )


def test_glossary_safe_client_1050_error_and_negative_parent_id(monkeypatch):
    # 1) 名词库新 TIF 映射
    assert glossary.tif_zh("OPG") == "开盘竞价"
    assert glossary.tif_zh("ERL") == "早盘"
    assert glossary.tif_zh("EPD") == "早盘+当日"

    # 2) ADR-0028：负 parentId 的外部绑定括号子单按 IBKR 规则放行改量；未知 OCA 类型 Fail-Closed
    neg_child = ObservedOrder(
        ib_order_id=-11,
        perm_id=770011,
        client_id=0,
        symbol="AAPL",
        side="BUY",
        qty=100,
        filled=0,
        remaining=100,
        order_type="LMT",
        limit_price=190.0,
        tif="EPD",
        parent_id=-7,
        status="Submitted",
    )
    can_qty, reason = order_checks.check_amend_qty_eligibility(live_order=neg_child, all_open_orders=[neg_child])
    assert can_qty is True and reason == ""
    unk_oca = ObservedOrder(
        ib_order_id=-12, perm_id=770012, client_id=0, symbol="AAPL", side="SELL",
        qty=100, filled=0, remaining=100, order_type="LMT", limit_price=195.0,
        oca_group="OCA_UNK", oca_type=0, status="Submitted",
    )
    can_unk, unk_reason = order_checks.check_amend_qty_eligibility(live_order=unk_oca, require_known_oca_type=True)
    assert can_unk is False and "OCA 类型未知" in unk_reason

    codes = [201]
    # 3) safe_client 兼容 ibapi 10.50 五参数 error(reqId, errorTime, errorCode, errorString, rejectJson)
    class _FakeEClient:
        def __init__(self, wrapper):
            self._connected = False

        def connect(self, host, port, clientId):
            self._connected = True
            self.nextValidId(1)

        def run(self):
            pass

        def disconnect(self):
            self._connected = False

        def _req_open(self):
            c = SimpleNamespace(conId=265598, symbol="AAPL")
            o = SimpleNamespace(permId=888001, orderType="LMT", lmtPrice=100.0, totalQuantity=10, tif="EPD", parentId=0, ocaGroup="")
            self.openOrder(-5, c, o, SimpleNamespace())
            self.openOrderEnd()

        def _place_ord(self, oid, contract, order):
            # 模拟 ibapi 10.50.2 五参数回调：第二位是毫秒时间戳 errorTime，第三位才是 errorCode=201
            self.error(oid, 1733800000000, codes[0], "Order rejected - reason: test 10.50", "")

    setattr(_FakeEClient, "req" + "OpenOrders", _FakeEClient._req_open)
    setattr(_FakeEClient, "place" + "Order", _FakeEClient._place_ord)

    class _FakeWrapper:
        pass

    import ibapi.client as ib_client_mod
    import ibapi.wrapper as ib_wrapper_mod
    import ibkr_engine.trading.order_ack as order_ack_mod

    monkeypatch.setattr(ib_client_mod, "EClient", _FakeEClient)
    monkeypatch.setattr(ib_wrapper_mod, "EWrapper", _FakeWrapper)
    monkeypatch.setattr(order_ack_mod, "is_real_ibapi_broker", lambda _x: True)
    fake_book = SimpleNamespace(_is_fake=False)
    for code in (201, 202, 104):  # 202：改价时盈透把整张撤了，也要当场报
        codes[0] = code
        safe_client.arm_submit(submit.SubmitPermit("d_test", "bind_amend", 0, True, channel="panel"))
        try:
            with safe_client.open_bound_manual_order_client0(
                fake_book, host="127.0.0.1", port=4002, target_con_id=265598, target_perm_id=888001, timeout_sec=1.0
            ) as sess:
                assert sess["ok"] is True
                getattr(sess["app"], "place" + "Order")(sess["bound_oid"], sess["contract"], sess["order"])
                ack = sess["await_ack"](1.0)
                assert ack["ok"] is False
                assert str(code) in ack["message"]
        finally:
            safe_client.clear_submit()


def test_snapshot_child_outside_rth_isolation_and_archive_tif(engine, store, fake, clock):
    engine.start()
    # 1) 父单盘外=True，止损子腿盘外=False -> engine_snapshot 严禁把父单盘外误标到子腿
    draft, _ = store.create_draft(
        OrderIntent(
            idempotency_key="child-rth-iso-1",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="SNDK",
            con_id=123456,
            side="BUY",
            qty=100,
            order_type="LMT",
            limit_price=90.0,
            reason="bracket",
            target_qty=100,
            current_qty=0,
            notional_usd=9000.0,
            extra={
                "source": "ticket",
                "sec_type": "STK",
                "tif": "GTC",
                "outside_rth": True,
                "child_outside_rth": False,
                "oca_group": "b_iso_1",
                "legs": [
                    {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 100, "limit_price": 90.0, "outside_rth": True},
                    {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 100, "stop_price": 85.0, "limit_price": 84.5, "outside_rth": False},
                ],
                "bracket": {
                    "parent": {"order_id": 7101, "state": "Submitted"},
                    "stop_loss": {"order_id": 7102, "state": "PreSubmitted"},
                },
            },
        )
    )
    from ibkr_engine.trading.bracket import make_record, save_record

    save_record(store, draft.id, make_record(7101, 0, 7102))
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(draft.id, DraftState.SUBMITTING, "test")
    store.transition(draft.id, DraftState.SUBMITTED, "test", ib_order_id=7101)
    cid = engine.cfg.ib_client_id
    fake._open_orders = [
        ObservedOrder(ib_order_id=7101, perm_id=507101, client_id=cid, order_ref=draft.id, symbol="SNDK", side="BUY", qty=100, filled=0, remaining=100, order_type="LMT", limit_price=90.0, tif="GTC", outside_rth=True, status="Submitted"),
        ObservedOrder(ib_order_id=7102, perm_id=507102, client_id=cid, order_ref=draft.id, symbol="SNDK", side="SELL", qty=100, filled=0, remaining=100, order_type="STP LMT", limit_price=84.5, aux_price=85.0, tif="GTC", outside_rth=False, parent_id=7101, oca_group="b_iso_1", status="PreSubmitted"),
    ]
    snap = engine.snapshot()
    by_oid = {int(r["ib_order_id"]): r for r in snap["open_orders"]}
    assert by_oid[7101]["outside_rth"] is True
    assert by_oid[7102]["outside_rth"] is False

    # 2) order_history_store 归档两条路径均输出 tif（且缺失时不伪造 DAY）
    t0 = clock.now_utc().isoformat()
    completed_epd = ObservedOrder(
        ib_order_id=0,
        perm_id=990011,
        client_id=0,
        symbol="NVDA",
        side="SELL",
        qty=50,
        filled=50,
        remaining=0,
        order_type="LMT",
        limit_price=140.0,
        tif="EPD",
        outside_rth=True,
        status="Filled",
        completed_time="20261210 08:30:00",
    )
    order_history_store.record_order_delta(
        store.conn,
        prev=None,
        merged=ObservedOrder(ib_order_id=8801, perm_id=990022, client_id=0, symbol="TSLA", side="BUY", qty=10, filled=0, remaining=10, order_type="LMT", limit_price=300.0, tif="OPG", outside_rth=False, status="Submitted"),
        engine_client_id=cid,
        at_iso=t0,
    )
    order_history_store.record_order_delta(
        store.conn,
        prev=ObservedOrder(ib_order_id=8801, perm_id=990022, client_id=0, symbol="TSLA", side="BUY", qty=10, filled=0, remaining=10, order_type="LMT", limit_price=300.0, tif="OPG", outside_rth=False, status="Submitted"),
        merged=ObservedOrder(ib_order_id=8801, perm_id=990022, client_id=0, symbol="TSLA", side="BUY", qty=10, filled=0, remaining=0, order_type="LMT", limit_price=300.0, tif="OPG", outside_rth=False, status="Cancelled"),
        engine_client_id=cid,
        at_iso=t0,
    )
    # 模拟缺 tif 的历史旧记录
    order_history_store.record_order_delta(
        store.conn,
        prev=None,
        merged=ObservedOrder(ib_order_id=8802, perm_id=990033, client_id=0, symbol="AMD", side="BUY", qty=5, filled=0, remaining=0, order_type="LMT", limit_price=120.0, tif="", outside_rth=False, status="Cancelled"),
        engine_client_id=cid,
        at_iso=t0,
    )
    store.conn.commit()
    arc = order_history_store.query_orders_archive(store.conn, broker_completed=[completed_epd], engine_client_id=cid)
    by_sym = {r["symbol"]: r for r in arc}
    assert by_sym["NVDA"]["tif"] == "EPD" and by_sym["NVDA"]["outside_rth"] is True
    assert by_sym["TSLA"]["tif"] == "OPG" and by_sym["TSLA"]["outside_rth"] is False
    assert by_sym["AMD"]["tif"] == ""


def test_frontend_node_vm_tif_display_and_short_bracket_parity():
    node = shutil.which("node")
    assert node
    payload = glossary.export_frontend_payload()
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const payload = JSON.parse(process.argv[1]);
const staticDir = process.argv[2];

const ctx = {
  console,
  window: null,
  document: { readyState: "complete", addEventListener() {}, getElementById() { return null; }, querySelector() { return null; } },
  localStorage: { getItem() { return null; }, setItem() {} },
};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);

vm.runInContext(fs.readFileSync(staticDir + "/desk-core.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/desk-books-orders.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-modal-views.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-ticket-v7.js", "utf8"), ctx);

assert.strictEqual(ctx.DeskGlossary.tif("OPG"), "开盘竞价");
assert.strictEqual(ctx.DeskGlossary.tif("ERL"), "早盘");
assert.strictEqual(ctx.DeskGlossary.tif("EPD"), "早盘+当日");

const H = ctx.DeskOrdersHelper;
assert.strictEqual(H.formatOrderTifSession({ tif: "GTC", outside_rth: true }), "撤前有效 · 盘外");
assert.strictEqual(H.formatOrderTifSession({ tif: "EPD", outside_rth: false }), "早盘+当日");
assert.strictEqual(H.formatOrderTifSession({ tif: "", outside_rth: false }), "--");
assert.ok(H.archiveHeadHtml().includes("有效期"));
assert.ok(H.archiveBodyHtml([{ symbol: "SNDK", tif: "GTC", outside_rth: true, status: "Cancelled", qty: 100, limit_price: 93.99 }], "").includes("撤前有效 · 盘外"));

const V7 = ctx.IbkrTicketV7;
// 改单弹窗显示 盘外 且子腿角色中文展示（不泄露英文 take_profit）
const amendHtml = V7.buildAmendModalHtml(
  { symbol: "SNDK", side: "SELL", orderType: "LMT", tif: "GTC", outsideRth: true, legRole: "take_profit", qty: 600, limitPrice: 93.99, permId: 123, manual: true },
  { sideZh: (s) => (s === "BUY" ? "买" : "卖"), typeZh: () => "限价" }
);
assert.ok(amendHtml.includes("撤前有效") && amendHtml.includes("盘外") && amendHtml.includes("止盈") && !amendHtml.includes("take_profit"), amendHtml);

// 正股卖空括号单统一判定：空仓/空头允许，持多头禁止，OPG/IOC/Adaptive 禁止
assert.strictEqual(V7.canAttachBracket({ secType: "STK", side: "sell", intent: "open", type: "LMT", tif: "DAY", algoStrategy: "", position: null }), true);
assert.strictEqual(V7.canAttachBracket({ secType: "STK", side: "sell", intent: "open", type: "LMT", tif: "DAY", algoStrategy: "", position: { qty: -100 } }), true);
assert.strictEqual(V7.canAttachBracket({ secType: "STK", side: "sell", intent: "open", type: "LMT", tif: "DAY", algoStrategy: "", position: { qty: 100 } }), false);
assert.strictEqual(V7.canAttachBracket({ secType: "STK", side: "sell", intent: "open", type: "LMT", tif: "OPG", algoStrategy: "", position: null }), false);
assert.strictEqual(V7.rthAllowedFor({ secType: "STK", type: "LMT", tif: "OPG", algoStrategy: "" }, false), false);
assert.ok(V7.tifRthRowHtml({ secType: "STK", type: "LMT", tif: "DAY", rth: false, intent: "open", algoStrategy: "", conds: [] }, (l, c) => c, false, false).includes("开盘竞价"));

// K 线挂单归一化与 OrderHub.amendOrder 统一锁量富化（防括号子腿从 K 线/底表入口漏锁数量框）
let capturedAmendOpts = null;
ctx.OrderModal = { openAmend(opts) { capturedAmendOpts = opts; } };
const sndkChildRow = {
  draft_id: "08c6248568da43a787b7ff33ce1f3f7a",
  manual: false,
  ib_order_id: 43,
  perm_id: 1104937140,
  symbol: "SNDK",
  side: "SELL",
  qty: 200,
  filled: 0,
  remaining: 200,
  order_type: "LMT",
  limit_price: 92.7,
  tif: "DAY",
  outside_rth: true,
  oca_group: "1104937139",
  parent_id: 42,
  leg_role: "take_profit",
  can_amend_qty: false,
  amend_qty_block_reason: "括号/OCA 关联单仅支持改价，改量请撤单重下防保护敞口错配",
  status: "PreSubmitted",
};
ctx.DeskInspector = { ordersForSymbol(sym) { return sym === "SNDK" ? [sndkChildRow] : []; } };
vm.runInContext(fs.readFileSync(staticDir + "/order-hub.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/desk-chart-trading.js", "utf8"), ctx);

// 1) K 线挂单归一化必须保留关联单锁量元数据
const normOrders = ctx.DeskChartTrading.extractStockOrders("SNDK", { open_orders: [sndkChildRow] });
assert.strictEqual(normOrders.length, 1);
assert.strictEqual(normOrders[0].canAmendQty, false);
assert.strictEqual(normOrders[0].ocaGroup, "1104937139");
assert.strictEqual(normOrders[0].parentId, 42);
assert.strictEqual(normOrders[0].legRole, "take_profit");

// 2) 仅传最小字段走 OrderHub.amendOrder 也必须自动富化锁量与止盈角色
ctx.OrderHub.amendOrder({ draftId: sndkChildRow.draft_id, manual: false, permId: 1104937140, orderId: 43, symbol: "SNDK", side: "SELL", qty: 200, orderType: "LMT", limitPrice: 92.7 });
assert.ok(capturedAmendOpts, "OrderModal.openAmend must be called");
assert.strictEqual(capturedAmendOpts.canAmendQty, false);
assert.strictEqual(capturedAmendOpts.legRole, "take_profit");
assert.strictEqual(capturedAmendOpts.parentId, 42);
const enrichedHtml = V7.buildAmendModalHtml(capturedAmendOpts, { sideZh: () => "卖出", typeZh: () => "限价" });
assert.ok(enrichedHtml.includes('id="omAmendQty"') && enrichedHtml.includes(" disabled") && enrichedHtml.includes("不可改量") && !enrichedHtml.includes("ot-amend-guard") && enrichedHtml.includes("dlg-close") && enrichedHtml.includes("止盈") && !enrichedHtml.includes("take_profit"), enrichedHtml);
const unlockedHtml = V7.buildAmendModalHtml(Object.assign({}, capturedAmendOpts, { canAmendQty: true }), { sideZh: () => "卖出", typeZh: () => "限价" });
assert.ok(unlockedHtml.includes('id="omAmendQty"') && !unlockedHtml.includes(" disabled") && !unlockedHtml.includes("关联单锁定") && unlockedHtml.includes("止盈"), unlockedHtml);
"""
    proc = subprocess.run([node, "-e", script, json.dumps(payload), str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
