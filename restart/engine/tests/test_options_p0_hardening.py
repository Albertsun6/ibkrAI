"""P0 期权安全底座与行权链路回归测试。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.models import AccountPnL, ObservedOrder, Position, Quote
from ibkr_engine.voice_order.parser import parse_voice_order
from ibkr_engine.web.app import create_app


class MockOptionGateway:
    def __init__(self, *, fail_on_call: int = 0) -> None:
        self.placed: list[dict] = []
        self._next_id = 95000
        self._fail_on_call = fail_on_call
        self._call_count = 0
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", lambda *_a, **_k: None)

    def take_order_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _place(self, order_id, contract, order) -> None:
        self._call_count += 1
        if self._fail_on_call and self._call_count == self._fail_on_call:
            raise RuntimeError("mock gateway leg reject")
        self.placed.append({"order_id": order_id, "contract": contract, "order": order})


def _setup_nvda_options(engine, fake, *, fail_on_call: int = 0) -> MockOptionGateway:
    gw = MockOptionGateway(fail_on_call=fail_on_call)
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    fake.set_quotes([Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1)])
    fake.set_option_chain(
        "NVDA",
        expirations=["20261218", "20270115"],
        strikes=[120.0, 130.0, 140.0, 150.0, 160.0],
    )
    fake.set_option_quotes(
        "NVDA",
        "20261218",
        [
            {
                "strike": 140.0,
                "call": {
                    "con_id": 914001,
                    "bid": 6.0,
                    "ask": 6.4,
                    "last": 6.2,
                    "iv": 0.45,
                    "delta": 0.52,
                    "oi": 1200,
                    "volume": 350,
                },
                "put": {
                    "con_id": 914002,
                    "bid": 5.0,
                    "ask": 5.4,
                    "last": 5.2,
                    "iv": 0.47,
                    "delta": -0.48,
                    "oi": 900,
                    "volume": 210,
                },
            },
            {
                "strike": 150.0,
                "call": {
                    "con_id": 915001,
                    "bid": 2.4,
                    "ask": 2.6,
                    "last": 2.5,
                    "iv": 0.43,
                    "delta": 0.30,
                    "oi": 800,
                    "volume": 120,
                },
                "put": {
                    "con_id": 915002,
                    "bid": 11.4,
                    "ask": 11.8,
                    "last": 11.6,
                    "iv": 0.48,
                    "delta": -0.70,
                    "oi": 400,
                    "volume": 80,
                },
            },
        ],
    )
    fake._option_contracts[("NVDA", "20261218", 140.0, "C")] = {
        "con_id": 914001,
        "symbol": "NVDA",
        "sec_type": "OPT",
        "expiry": "20261218",
        "strike": 140.0,
        "right": "C",
        "multiplier": 100,
        "trading_class": "NVDA",
        "local_symbol": "NVDA 261218C00140000",
        "exchange": "SMART",
        "currency": "USD",
        "min_tick": 0.01,
        "penny_pilot": True,
        "market_rule_ids": [26],
        "smart_rule_id": 26,
    }
    engine.start()
    return gw


def test_opt_quote_isolated_by_con_id_and_never_falls_back_to_stock(engine, fake):
    _setup_nvda_options(engine, fake)
    from ibkr_engine.engine_order_ticket import prepare_order_ticket

    prep, err = prepare_order_ticket(
        engine,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "BUY",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 6.2,
        },
    )
    assert err == ""
    d = engine._write_ticket_draft(prep)
    fake.set_quotes([Quote(symbol="NVDA", con_id=0, bid=139.0, ask=140.0, last=140.0)])
    q = engine._quote_for_draft(d)
    assert q is not None
    assert int(q.con_id) == 914001
    assert q.last == 6.2

    fake._option_quotes.clear()
    q_missing = engine._quote_for_draft(d)
    assert q_missing is None


def test_single_leg_quote_does_not_steal_chain_pool_and_owner_release(engine, fake):
    _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    r1 = client.get("/api/options/chain?symbol=NVDA&expiry=20261218&owner=chain_tab&takeover=true").json()
    assert r1["ok"] is True
    assert r1["owner"] == "chain_tab"
    assert len(fake._opt_pool_sub_calls) == 1

    # 抽屉轮询不 takeover 且带不同 owner 时，不强抢主视图链池
    r_conflict = client.get("/api/options/chain?symbol=NVDA&expiry=20261218&owner=drawer&takeover=false").json()
    assert r_conflict["owner_conflict"] is True
    assert len(fake._opt_pool_sub_calls) == 1

    # 打开上下文与预览期权票据时走单腿池，绝不再触发期权链重订
    ctx = client.get("/api/order-ticket/context?symbol=NVDA&sec_type=OPT&expiry=20261218&strike=140&right=C").json()
    assert ctx["opt_quote"]["mid"] == 6.2
    assert len(fake._opt_pool_sub_calls) == 1
    assert len(fake._opt_single_sub_calls) >= 1

    # sendBeacon 释放链池后恢复无 owner
    rel = client.post(
        "/api/options/chain/release",
        content='{"owner":"chain_tab"}',
        headers={"Content-Type": "text/plain"},
    ).json()
    assert rel["ok"] is True
    assert fake._opt_pool_owner == ""


def test_available_close_qty_deducts_open_orders_dedupes_oca_and_supports_partial_opt_close(engine, fake):
    _setup_nvda_options(engine, fake)
    fake.set_positions(
        [
            Position(
                symbol="NVDA",
                con_id=914001,
                sec_type="OPT",
                expiry="20261218",
                strike=140.0,
                right="C",
                multiplier=100,
                qty=5,
                avg_cost=500.0,
            )
        ]
    )
    # 挂出一对同一 oca_group 的 TP + SL（共占 3 张，而非 6 张！）
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=101,
            client_id=0,
            perm_id=101,
            symbol="NVDA",
            con_id=914001,
            sec_type="OPT",
            expiry="20261218",
            strike=140.0,
            right="C",
            side="SELL",
            qty=3,
            filled=0,
            remaining=3,
            limit_price=8.0,
            order_type="LMT",
            oca_group="oca1",
            status="Submitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=102,
            client_id=0,
            perm_id=102,
            symbol="NVDA",
            con_id=914001,
            sec_type="OPT",
            expiry="20261218",
            strike=140.0,
            right="C",
            side="SELL",
            qty=3,
            filled=0,
            remaining=3,
            limit_price=4.0,
            aux_price=4.2,
            order_type="STP LMT",
            oca_group="oca1",
            status="PreSubmitted",
        )
    )
    # 正股挂单不能误扣期权可平数
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=103,
            client_id=0,
            perm_id=103,
            symbol="NVDA",
            con_id=4815747,
            sec_type="STK",
            side="SELL",
            qty=100,
            filled=0,
            remaining=100,
            limit_price=150.0,
            order_type="LMT",
            status="Submitted",
        )
    )
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    ctx = client.get("/api/order-ticket/context?symbol=NVDA&sec_type=OPT&expiry=20261218&strike=140&right=C").json()
    assert ctx["position"]["qty"] == 5
    assert ctx["position"]["available_close_qty"] == 2

    # 部分平仓 2 张且用 STP LMT + GTC：应通过并保留 qty=2、order_type=STP LMT、tif=GTC
    prev_ok = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "intent": "close",
            "qty": 2,
            "order_type": "STP LMT",
            "stop_price": 5.6,
            "limit_price": 5.5,
            "tif": "GTC",
        },
    ).json()
    assert prev_ok["ok"] is True
    assert prev_ok["sheet"]["qty"] == 2
    assert prev_ok["sheet"]["order_type"] == "STP LMT"
    assert prev_ok["sheet"]["tif"] == "GTC"

    # 平仓 3 张超过净可平 2 张：应明确拒绝
    prev_over = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "intent": "close",
            "qty": 3,
            "order_type": "LMT",
            "limit_price": 6.2,
        },
    ).json()
    assert prev_over["ok"] is False
    assert "超过当前可用可平仓数量" in prev_over["message"]

    # 持仓止盈止损 OCA 也必须校验可用持仓（即使传 side=SELL，空仓也绝不允许绕过）
    fake.set_positions([])
    oca_empty = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "intent": "oca_tp_sl",
            "side": "SELL",
            "qty": 1,
            "take_profit_price": 8.0,
            "stop_loss_price": 4.2,
            "stop_loss_limit": 4.0,
        },
    ).json()
    assert oca_empty["ok"] is False
    assert "没有持仓" in oca_empty["message"]


def _preview_and_commit(client, payload):
    pv = client.post("/api/order-ticket/preview", json=payload).json()
    assert pv.get("ok") is True, pv
    return client.post("/api/order-ticket/commit", json={**payload, "preview_id": pv["preview_id"]})


def test_commit_idempotent_nonce_and_over_limit_uses_draft_confirm(engine, fake):
    _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    payload1 = {
        "symbol": "NVDA",
        "sec_type": "OPT",
        "expiry": "20261218",
        "strike": 140.0,
        "right": "C",
        "side": "BUY",
        "qty": 1,
        "order_type": "LMT",
        "limit_price": 6.2,
        "confirmed": True,
        "client_nonce": "nonce_dup_001",
    }
    res1_resp = _preview_and_commit(client, payload1)
    res1 = res1_resp.json()
    assert res1["ok"] is True
    assert res1["placed"] is True

    # 同 nonce 同参数重放（即使带同一 preview_id）幂等返回原订单
    res2 = _preview_and_commit(client, payload1).json()
    assert res2["ok"] is True
    assert res2["duplicate_prevented"] is True
    assert res2["draft_id"] == res1["draft_id"]
    assert res2["order_id"] == res1["order_id"]

    # 同 nonce 篡改关键参数必须返回 409 Conflict
    tampered = {**payload1, "qty": 3}
    conflict = _preview_and_commit(client, tampered)
    assert conflict.status_code == 409
    assert conflict.json()["status"] == "conflict"

    # 超硬限制：即使一阶段传 ack_over_limit=True 也必须被服务端强制忽略，返回 confirm_token 走二阶段确认
    fake.set_pnl(AccountPnL(0.0, 0.0, 0.0, 100000.0, cushion=0.01))
    over = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "BUY",
            "qty": 100,
            "order_type": "LMT",
            "limit_price": 6.2,
            "confirmed": True,
            "ack_over_limit": True,
            "client_nonce": "nonce_over_001",
        },
    ).json()
    assert over["ok"] is False
    assert over["need_over_limit_ack"] is True
    assert over["draft_id"]
    assert over["confirm_token"]

    confirmed = client.post(
        f"/api/order-ticket/draft/{over['draft_id']}/confirm",
        json={"confirmed": True, "confirm_token": over["confirm_token"], "ack_over_limit": True},
    ).json()
    assert confirmed["ok"] is True
    assert confirmed["order_id"] is not None


def test_oca_partial_failure_locks_draft_and_oca_child_amend_with_stop_price(engine, fake):
    gw = _setup_nvda_options(engine, fake)
    fake.set_positions(
        [
            Position(
                symbol="NVDA",
                con_id=914001,
                sec_type="OPT",
                expiry="20261218",
                strike=140.0,
                right="C",
                multiplier=100,
                qty=2,
                avg_cost=500.0,
            )
        ]
    )
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    ok_oca = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "intent": "oca_tp_sl",
            "qty": 2,
            "take_profit_price": 9.0,
            "stop_loss_price": 4.5,
            "stop_loss_limit": 4.3,
            "tif": "GTD",
            "good_till_date": "20261215 16:00:00 US/Eastern",
            "confirmed": True,
            "client_nonce": "oca_ok_1",
        },
    ).json()
    assert ok_oca["ok"] is True
    placed_orders = gw.placed[-2:]
    assert all(
        o["order"].tif == "GTD" and o["order"].goodTillDate == "20261215 16:00:00 US/Eastern"
        for o in placed_orders
    )
    sl_oid = placed_orders[1]["order_id"]

    # 多腿 OCA 取改单令牌时不传真实子腿订单号或传错订单号都应拒绝
    bad_req = client.post(
        f"/api/order-ticket/confirm-token/{ok_oca['draft_id']}",
        json={"action": "amend", "limit_price": 4.1, "order_id": 999999},
    )
    assert bad_req.status_code == 400
    # 即使拿了真实 sl_oid 令牌去改另一个订单号，也会被 consume_confirm_token 指纹绑定拒绝
    sl_tok = client.post(
        f"/api/order-ticket/confirm-token/{ok_oca['draft_id']}",
        json={"action": "amend", "limit_price": 4.1, "order_id": sl_oid},
    ).json()["token"]
    bad_amend = client.post(
        f"/api/order-ticket/order/{ok_oca['draft_id']}/amend",
        json={"confirmed": True, "confirm_token": sl_tok, "order_id": 999999, "limit_price": 4.1},
    ).json()
    assert bad_amend["ok"] is False

    # 正确止损订单号 + 绑定 stop_price：同时修改止损触发价和止损限价
    good_tok = client.post(
        f"/api/order-ticket/confirm-token/{ok_oca['draft_id']}",
        json={"action": "amend", "limit_price": 4.0, "stop_price": 4.2, "order_id": sl_oid},
    ).json()["token"]
    # 止损触发价若在提交时被篡改成与令牌不同的值，同样拒绝
    tamper_stop = client.post(
        f"/api/order-ticket/order/{ok_oca['draft_id']}/amend",
        json={"confirmed": True, "confirm_token": good_tok, "order_id": sl_oid, "limit_price": 4.0, "stop_price": 3.5},
    ).json()
    assert tamper_stop["ok"] is False
    good_tok2 = client.post(
        f"/api/order-ticket/confirm-token/{ok_oca['draft_id']}",
        json={"action": "amend", "limit_price": 4.0, "stop_price": 4.2, "order_id": sl_oid},
    ).json()["token"]
    sl_placed = next(p for p in gw.placed if int(p["order_id"]) == int(sl_oid))
    oca_draft = engine.store.get_draft(ok_oca["draft_id"])
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=int(sl_oid),
            perm_id=int(sl_oid) + 800000,
            client_id=int(engine.cfg.ib_client_id),
            order_ref=ok_oca["draft_id"],
            symbol="NVDA",
            con_id=int(oca_draft.con_id or 0),
            sec_type="OPT",
            side=str(getattr(sl_placed["order"], "action", "SELL") or "SELL"),
            qty=float(getattr(sl_placed["order"], "totalQuantity", 1) or 1),
            filled=0.0,
            remaining=float(getattr(sl_placed["order"], "totalQuantity", 1) or 1),
            limit_price=float(getattr(sl_placed["order"], "lmtPrice", 0) or 0),
            aux_price=float(getattr(sl_placed["order"], "auxPrice", 0) or 0),
            order_type=str(getattr(sl_placed["order"], "orderType", "STP LMT") or "STP LMT"),
            tif=str(getattr(sl_placed["order"], "tif", "DAY") or "DAY"),
            oca_group=str(getattr(sl_placed["order"], "ocaGroup", "") or ""),
            status="Submitted",
        )
    )
    good_amend = client.post(
        f"/api/order-ticket/order/{ok_oca['draft_id']}/amend",
        json={"confirmed": True, "confirm_token": good_tok2, "order_id": sl_oid, "limit_price": 4.0, "stop_price": 4.2},
    ).json()
    assert good_amend["ok"] is True, good_amend
    last_placed = gw.placed[-1]
    assert last_placed["order_id"] == sl_oid
    assert last_placed["order"].lmtPrice == 4.0
    assert last_placed["order"].auxPrice == 4.2
    fake.drop_open_order(int(sl_oid))

    # 模拟 OCA 第 2 腿发送失败：必须锁定为 SUBMITTED，绝不释放提交锁回待确认
    gw._fail_on_call = gw._call_count + 2
    part = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "intent": "oca_tp_sl",
            "qty": 2,
            "take_profit_price": 9.5,
            "stop_loss_price": 4.5,
            "stop_loss_limit": 4.3,
            "confirmed": True,
            "client_nonce": "oca_fail_2",
        },
    ).json()
    assert part["placed"] is False
    draft_after = engine.store.get_draft(part["draft_id"])
    assert draft_after is not None
    assert draft_after.state == DraftState.SUBMITTED
    assert draft_after.extra.get("oca_partial_sent") is True

    # 模拟括号单（Bracket）第 2 腿发送失败：前序腿已发出，同样锁定 SUBMITTED + bracket_partial_sent=True
    gw._fail_on_call = gw._call_count + 2
    brk_part = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "BUY",
            "intent": "open",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 5.5,
            "take_profit": True,
            "take_profit_price": 7.5,
            "stop_loss": True,
            "stop_loss_price": 4.0,
            "confirmed": True,
            "client_nonce": "brk_fail_2",
        },
    ).json()
    assert brk_part["placed"] is False
    brk_draft = engine.store.get_draft(brk_part["draft_id"])
    assert brk_draft is not None
    assert brk_draft.state == DraftState.SUBMITTED
    assert brk_draft.extra.get("bracket_partial_sent") is True


def test_ibapi_session_whatif_isolated_valid_exchanges_and_tick_oi_ticks(cfg):
    sess = IbapiBroker(cfg)
    c = SimpleNamespace(
        symbol="NVDA",
        secType="OPT",
        conId=914001,
        lastTradeDateOrContractMonth="20261218",
        strike=140.0,
        right="C",
        multiplier="100",
        localSymbol="NVDA 261218C00140000",
    )
    o_whatif = SimpleNamespace(
        orderId=501,
        clientId=0,
        permId=0,
        action="BUY",
        totalQuantity=1,
        lmtPrice=6.0,
        auxPrice=0.0,
        orderType="LMT",
        tif="DAY",
        ocaGroup="",
        parentId=0,
        whatIf=True,
    )
    st_whatif = SimpleNamespace(
        status="PreSubmitted",
        initMarginAfter="1000",
        maintMarginAfter="900",
        equityWithLoanAfter="50000",
        commission=1.05,
        commissionCurrency="USD",
        warningText="",
    )
    sess._on_open_order(501, c, o_whatif, st_whatif)
    assert sess.open_orders() == []
    assert sess.wait_what_if(501, timeout=0.1) is not None

    # 真实期权委派单完整字段写入 ObservedOrder
    o_real = SimpleNamespace(
        orderId=502,
        clientId=0,
        permId=88,
        action="SELL",
        totalQuantity=2,
        lmtPrice=6.5,
        auxPrice=6.7,
        orderType="STP LMT",
        tif="GTC",
        ocaGroup="o123",
        parentId=0,
        whatIf=False,
    )
    st_real = SimpleNamespace(status="Submitted")
    sess._on_open_order(502, c, o_real, st_real)
    orders = sess.open_orders()
    assert len(orders) == 1
    assert orders[0].sec_type == "OPT"
    assert orders[0].order_type == "STP LMT"
    assert orders[0].aux_price == 6.7
    assert orders[0].oca_group == "o123"
    sess._on_order_status(502, "PreSubmitted", 0.0, 2.0, 88, 0)
    assert sess.open_orders()[0].sec_type == "OPT"

    # validExchanges + marketRuleIds 精确配对出 SMART 规则
    cd = SimpleNamespace(
        contract=SimpleNamespace(
            conId=914001,
            symbol="NVDA",
            secType="OPT",
            primaryExchange="",
            exchange="SMART",
            localSymbol="NVDA 261218C00140000",
            tradingClass="NVDA",
            lastTradeDateOrContractMonth="20261218",
            strike=140.0,
            right="C",
            multiplier="100",
            currency="USD",
        ),
        marketName="NVDA",
        longName="NVIDIA",
        minTick=0.01,
        validExchanges="SMART,CBOE,PHLX",
        marketRuleIds="26,26,67",
    )
    with sess._lock:
        sess._chat_contracts[8801] = {"rows": [], "event": __import__("threading").Event()}
    sess._chat_contract_row(8801, cd)
    row = sess._chat_contracts[8801]["rows"][0]
    assert row["smart_rule_id"] == 26
    assert row["rule_by_exch"]["PHLX"] == 67

    # tickSize OI (27/28) 与 volume (8/74) 正确写入链池行
    with sess._lock:
        sess._opt_pool_by_req[9991] = (140.0, "C")
        sess._opt_pool_quotes[(140.0, "C")] = {}
    sess._on_opt_pool_size(9991, 27, 4321)
    sess._on_opt_pool_size(9991, 8, 987)
    with sess._lock:
        assert sess._opt_pool_quotes[(140.0, "C")]["oi"] == 4321
        assert sess._opt_pool_quotes[(140.0, "C")]["volume"] == 987


def test_voice_parser_bid_ask_side_close_intent_and_opt_stop_trail():
    now = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)
    r_sell_bid = parse_voice_order("按买一价卖出英伟达 12月18日 140看涨期权 1张", now=now)
    assert r_sell_bid["ok"] is True
    assert r_sell_bid["payload"]["side"] == "SELL"
    assert r_sell_bid["payload"]["price_mode"] == "bid"

    r_buy_ask = parse_voice_order("按卖一价买入NVDA 12月18日 140看跌期权 2张", now=now)
    assert r_buy_ask["ok"] is True
    assert r_buy_ask["payload"]["side"] == "BUY"
    assert r_buy_ask["payload"]["price_mode"] == "ask"

    r_close = parse_voice_order("平仓NVDA 12月18日 140看涨期权 1张 限价6.1", now=now)
    assert r_close["ok"] is True
    assert r_close["payload"]["intent"] == "close"
    assert r_close["payload"]["side"] == ""

    r_stp = parse_voice_order("卖出NVDA 12月18日 140看涨期权 1张 止损触发 5.8 止损限价 5.6", now=now)
    assert r_stp["ok"] is True
    assert r_stp["payload"]["order_type"] == "STP LMT"
    assert r_stp["payload"]["stop_price"] == 5.8
    assert r_stp["payload"]["limit_price"] == 5.6

    r_trail = parse_voice_order("卖出NVDA 12月18日 140看涨期权 1张 移动止损 回撤10% 限价偏移0.05", now=now)
    assert r_trail["ok"] is True
    assert r_trail["payload"]["order_type"] == "TRAIL LIMIT"
    assert r_trail["payload"]["trailing_percent"] == 10.0


def test_opt_seller_bracket_post_rounding_and_rejects_conditions(engine, fake):
    gw = _setup_nvda_options(engine, fake)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 期权卖出限价允许附带止盈（买回低价）+ 止损（买回高触发/高限价）括号单
    sell_brk = _preview_and_commit(
        client,
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "SELL",
            "intent": "open",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 6.20,
            "take_profit": True,
            "take_profit_price": 4.50,
            "stop_loss": True,
            "stop_loss_price": 7.80,
            "stop_loss_limit": 8.00,
            "confirmed": True,
            "client_nonce": "opt_sell_brk_1",
        },
    ).json()
    assert sell_brk["ok"] is True, sell_brk
    legs = gw.placed[-3:]
    assert [x["order"].action for x in legs] == ["SELL", "BUY", "BUY"]
    assert [x["order"].orderType for x in legs] == ["LMT", "LMT", "STP LMT"]
    assert legs[1]["order"].lmtPrice == 4.50
    assert legs[2]["order"].auxPrice == 7.80
    assert legs[2]["order"].lmtPrice == 8.00

    # 取整后相等（例如 6.22 与 6.21 在 >=$3 penny $0.05 档位都取整到 6.20）：必须在取整后拒绝
    same_after_round = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "SELL",
            "intent": "open",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 6.22,
            "take_profit": True,
            "take_profit_price": 6.21,
            "stop_loss": True,
            "stop_loss_price": 7.50,
            "stop_loss_limit": 7.60,
        },
    ).json()
    assert same_after_round["ok"] is False

    # 括号单 + 条件叠加必须显式拒绝，而不是静默丢弃条件
    with_cond = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "NVDA",
            "sec_type": "OPT",
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
            "side": "SELL",
            "intent": "open",
            "qty": 1,
            "order_type": "LMT",
            "limit_price": 6.20,
            "take_profit": True,
            "take_profit_price": 4.50,
            "stop_loss": True,
            "stop_loss_price": 7.80,
            "conditions": [{"k": "px", "op": "le", "v": 135.0}],
        },
    ).json()
    assert with_cond["ok"] is False
    assert "不支持叠加条件" in with_cond["message"]


def test_option_chain_paging_held_map_and_zero_spot_fallback(engine, fake):
    _setup_nvda_options(engine, fake)
    many_strikes = [float(80 + i * 5) for i in range(24)]
    fake.set_option_chain("NVDA", expirations=["20261218"], strikes=many_strikes)
    fake.set_positions(
        [
            Position(
                symbol="NVDA",
                con_id=914001,
                sec_type="OPT",
                expiry="20261218",
                strike=140.0,
                right="C",
                multiplier=100,
                qty=-2,
                avg_cost=600.0,
            )
        ]
    )
    fake.set_quotes([])
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    # 正股现价缺失时退回中间行权价居中，不取最深实值头部 16 档；并带有翻页标志与 held_map
    res = client.get("/api/options/chain?symbol=NVDA&expiry=20261218").json()
    assert res["ok"] is True
    assert len(res["rows"]) == 16
    assert res["has_lower"] is True or res["has_upper"] is True
    assert res["held_map"].get("140", {}).get("C") == -2

    # 翻页到更低行权价
    low_c = res["lower_center"]
    if low_c:
        paged = client.get(f"/api/options/chain?symbol=NVDA&expiry=20261218&center_strike={low_c}").json()
        assert paged["rows"][0]["strike"] < res["rows"][0]["strike"]


def test_frontend_opt_helpers_and_roll_fill_gate_in_node():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    assert node
    opt_js = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "ibkr_engine"
        / "web"
        / "static"
        / "order-ticket-opt.js"
    ).read_text(encoding="utf-8")
    script = (
        "const window = {};\n"
        + opt_js
        + r"""
const H = window.IbkrOptionTicket;
const sOpt = { secType: "OPT", side: "buy", optBid: 0.40, optAsk: 0.44, lmt: 0.42, trailMode: "pct", optContract: { penny_pilot: true, tick_increments: [[0, 0.01], [3, 0.05]] } };
if (H.stepSizeFor("lmt", 0.42, sOpt) !== 0.01) throw new Error("penny < 3 tick wrong");
if (H.stepSizeFor("lmt", 4.5, sOpt) !== 0.05) throw new Error("penny >= 3 tick wrong");
if (H.stepSizeFor("undTrigPx", 140, sOpt) !== 0.01) throw new Error("undTrigPx tick wrong");
H.seedTpSl(sOpt);
if (!(sOpt.tpPx > 0.42 && sOpt.slPx > 0 && sOpt.slPx < 0.42)) throw new Error("buy seedTpSl invalid: " + JSON.stringify(sOpt));
const sSell = { secType: "OPT", side: "sell", lmt: 6.20, optBid: 6.10, optAsk: 6.30, optContract: { penny_pilot: true } };
H.seedTpSl(sSell);
if (!(sSell.tpPx < 6.20 && sSell.tpPx > 0 && sSell.slPx > 6.20 && sSell.slLmt >= sSell.slPx)) {
  throw new Error("sell seedTpSl invalid: " + JSON.stringify(sSell));
}
const filled = H.extractLeg1Filled(
  { open_orders: [{ draft_id: "d1", ib_order_id: 77, filled: 1 }], executions_today: [{ draft_id: "d1", ib_order_id: 77, qty: 2 }] },
  "d1",
  77,
  3
);
if (filled !== 2) throw new Error("extractLeg1Filled expected 2 got " + filled);
console.log("opt-helpers-ok");
"""
    )
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=15, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "opt-helpers-ok" in proc.stdout
