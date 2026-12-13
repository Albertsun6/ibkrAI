"""日内高低点期权定量选优、安全自动执行、语音纠错与 AI 工具联动测试。"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from ibkr_engine.ai_actions import AIActionBroker
from ibkr_engine.clock import FrozenClock
from ibkr_engine.mcp_readonly import TOOLS
from ibkr_engine.models import ObservedOrder, Position, Quote
from ibkr_engine.option_range_pricer import (
    PricerConfig,
    bs_price,
    implied_vol_bisection,
    score_option_range,
    trading_minutes_to_expiry,
)
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.voice_order.parser import parse_range_voice_query, parse_voice_order
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")


def _seed_nvda_chain(fake, engine, *, expiry="20261218"):
    fake.set_quotes(
        [
            Quote("NVDA", 4815747, last=140.0, bid=139.95, ask=140.05, close=139.0, volume=25000000),
            Quote("AAPL", 265598, last=190.0, bid=189.95, ask=190.05, close=188.5),
        ]
    )
    fake.set_option_chain("NVDA", expirations=[expiry, "20261224"], strikes=[130.0, 135.0, 140.0, 145.0, 150.0])
    # 故意混入低权利金远虚值彩票单(0.04/0.06)、宽价差黑洞单(2.00/3.20)、以及标准流动性单
    fake.set_option_quotes(
        "NVDA",
        expiry,
        [
            {
                "strike": 135.0,
                "call": {"con_id": 913501, "bid": 7.40, "ask": 7.60, "last": 7.50, "delta": 0.68, "iv": 0.44, "volume": 420, "oi": 1800},
                "put": {"con_id": 913502, "bid": 2.30, "ask": 2.42, "last": 2.36, "delta": -0.32, "iv": 0.45, "volume": 510, "oi": 2100},
            },
            {
                "strike": 140.0,
                "call": {"con_id": 914001, "bid": 4.50, "ask": 4.65, "last": 4.58, "delta": 0.52, "iv": 0.42, "volume": 1200, "oi": 5400},
                "put": {"con_id": 914002, "bid": 4.30, "ask": 4.45, "last": 4.38, "delta": -0.48, "iv": 0.43, "volume": 950, "oi": 4100},
            },
            {
                "strike": 145.0,
                "call": {"con_id": 914501, "bid": 2.35, "ask": 2.48, "last": 2.40, "delta": 0.34, "iv": 0.42, "volume": 880, "oi": 3200},
                "put": {"con_id": 914502, "bid": 7.10, "ask": 7.35, "last": 7.22, "delta": -0.66, "iv": 0.44, "volume": 310, "oi": 1400},
            },
            {
                "strike": 150.0,
                "call": {"con_id": 915001, "bid": 0.04, "ask": 0.06, "last": 0.05, "delta": 0.05, "iv": 0.42, "volume": 200, "oi": 800},
                "put": {"con_id": 915002, "bid": 2.00, "ask": 3.20, "last": 2.60, "delta": -0.78, "iv": 0.50, "volume": 5, "oi": 2},
            },
        ],
    )
    engine.start()


def test_bs_iv_roundtrip_bounds_and_trading_calendar():
    spot, strike, tau, rate, vol = 140.0, 140.0, 10.0 / 252.0, 0.045, 0.42
    c_px = bs_price(spot, strike, tau, rate, vol, "C")
    iv_solved, err = implied_vol_bisection(c_px, spot, strike, tau, rate, "C")
    assert err == ""
    assert iv_solved is not None and abs(iv_solved - vol) < 1e-4

    # 违反无套利下界（低于内在价值）必须拒绝
    bad_iv, bad_err = implied_vol_bisection(5.0, 150.0, 130.0, tau, rate, "C")
    assert bad_iv is None and "边界" in bad_err

    # 交易日历与 0DTE 尾盘 15:45 ET 停开新仓门槛
    now_normal = datetime(2026, 12, 4, 15, 50, tzinfo=ET)
    rem_min, is_0dte, cutoff = trading_minutes_to_expiry(now_normal, "20261204")
    assert is_0dte is True and cutoff is True and abs(rem_min - 10.0) < 0.1

    # 平安夜 13:00 ET 早收盘识别
    now_eve = datetime(2026, 12, 24, 10, 0, tzinfo=ET)
    rem_eve, _, cutoff_eve = trading_minutes_to_expiry(now_eve, "20261224")
    assert cutoff_eve is False and abs(rem_eve - 180.0) < 0.1


def test_pricer_filters_lottery_spread_multiplier_dividend_and_separates_scenarios():
    now_et = datetime(2026, 12, 4, 10, 30, tzinfo=ET)
    spot = 140.0
    tau = (8.0 * 390.0 + 330.0) / (252 * 390)
    fair_140c = bs_price(spot, 140.0, tau, 0.045, 0.42, "C")
    fair_145c = bs_price(spot, 145.0, tau, 0.045, 0.42, "C")
    fair_140p = bs_price(spot, 140.0, tau, 0.045, 0.42, "P")
    fair_135p = bs_price(spot, 135.0, tau, 0.045, 0.42, "P")

    chain = [
        {
            "expiry": "20261204",
            "dte": 0,
            "rows": [
                {"strike": 140.0, "call": {"con_id": 1, "bid": 1.80, "ask": 1.90, "iv": 0.40}, "put": {"con_id": 2, "bid": 1.70, "ask": 1.80, "iv": 0.40}},
            ],
        },
        {
            "expiry": "20261218",
            "dte": 10,
            "rows": [
                # 低权利金 0.04/0.06（彩票股过滤）+ 非标乘数 50 过滤
                {
                    "strike": 160.0,
                    "call": {"con_id": 11, "bid": 0.04, "ask": 0.06, "iv": 0.42, "volume": 500, "oi": 2000},
                    "put": {"con_id": 12, "bid": 18.0, "ask": 18.5, "multiplier": 50, "volume": 10, "oi": 50},
                },
                # 宽价差 > 25% + 无买盘过滤
                {
                    "strike": 145.0,
                    "call": {"con_id": 21, "bid": round(fair_145c - 0.05, 2), "ask": round(fair_145c + 0.05, 2), "iv": 0.42, "volume": 600, "oi": 1500},
                    "put": {"con_id": 22, "bid": 0.0, "ask": 7.50, "iv": 0.42, "volume": 10, "oi": 20},
                },
                {
                    "strike": 140.0,
                    "call": {"con_id": 31, "bid": round(fair_140c - 0.05, 2), "ask": round(fair_140c + 0.05, 2), "iv": 0.42, "volume": 900, "oi": 3000},
                    "put": {"con_id": 32, "bid": round(fair_140p - 0.05, 2), "ask": round(fair_140p + 0.05, 2), "iv": 0.42, "volume": 900, "oi": 3000},
                },
                {
                    "strike": 135.0,
                    "call": {"con_id": 41, "bid": 7.50, "ask": 10.50, "iv": 0.42, "volume": 10, "oi": 50},
                    "put": {"con_id": 42, "bid": round(fair_135p - 0.05, 2), "ask": round(fair_135p + 0.05, 2), "iv": 0.42, "volume": 700, "oi": 2500},
                },
            ],
        },
    ]
    res = score_option_range(
        symbol="NVDA",
        spot=spot,
        low_price=135.0,
        high_price=145.0,
        chain_snapshots=chain,
        now_et=now_et,
        config=PricerConfig(include_0dte=False),
        dividend_cash=0.80,
        ex_dividend_date=date(2026, 12, 10),
    )
    assert res["ok"] is True
    assert "20261204" not in res["scanned_expiries"]
    assert res["skipped_expiries"][0]["expiry"] == "20261204"
    c_edge = res["scenarios"]["call_range_edge"]
    p_edge = res["scenarios"]["put_range_edge"]
    assert c_edge["ok"] is True and p_edge["ok"] is True
    assert c_edge["best_roi"]["strike"] in {140.0, 145.0}
    assert c_edge["best_roi"]["con_id"] != 11
    assert c_edge["best_roi"]["stress_worst_roi_pct"] <= c_edge["best_roi"]["scenario_net_roi_pct"] <= c_edge["best_roi"]["stress_best_roi_pct"]
    assert any("除息" in w for w in c_edge["best_roi"]["warnings"])
    assert any("高于" not in k for k in p_edge["rejected"].keys())

    # 极端估算（语音把 135 听成 13.5 偏离 > 25%）必须拦截
    bad = score_option_range(
        symbol="NVDA",
        spot=140.0,
        low_price=13.5,
        high_price=145.0,
        chain_snapshots=chain,
        now_et=now_et,
    )
    assert bad["ok"] is False and bad["extreme_range"] is True

    # 当现价已超出日高（spot=148 > high=145）时，call_current_spot 必须拒掉而不推荐追高
    past_res = score_option_range(
        symbol="NVDA",
        spot=148.0,
        low_price=135.0,
        high_price=145.0,
        chain_snapshots=chain,
        now_et=now_et,
    )
    assert past_res["scenarios"]["call_current_spot"]["ok"] is False


def test_voice_parser_never_drops_protection_and_extracts_range_queries():
    now = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
    # Codex 检出的 P0 回归 1：期权同时说限价+止盈+止损，绝不能降级成裸 STP LMT 并丢掉止盈
    ok_bkt = parse_voice_order("买入英伟达 12月18日 140看涨期权 1张 限价4.2 止盈6.0 止损触发3.0 止损限价2.8", now=now)
    assert ok_bkt["ok"] is True
    p = ok_bkt["payload"]
    assert p["order_type"] == "LMT"
    assert p["limit_price"] == 4.2
    assert p["take_profit"] is True and p["take_profit_price"] == 6.0
    assert p["stop_loss"] is True and p["stop_loss_price"] == 3.0 and p["stop_loss_limit"] == 2.8

    # P0 回归 2（升级为单腿保护括号单）：期权/正股限价单只说止盈（或只说止损），不得静默丢失保护条款，且缺数字仍必须拒掉
    only_tp_opt = parse_voice_order("买入英伟达 12月18日 140看涨期权 1张 限价4.2 止盈6.0", now=now)
    assert only_tp_opt["ok"] is True
    assert only_tp_opt["payload"]["take_profit"] is True and only_tp_opt["payload"]["take_profit_price"] == 6.0
    assert not only_tp_opt["payload"].get("stop_loss")

    missing_tp_num_opt = parse_voice_order("买入英伟达 12月18日 140看涨期权 1张 限价4.2 止盈", now=now)
    assert missing_tp_num_opt["ok"] is False
    assert "止盈" in missing_tp_num_opt["message"]

    only_tp_stk = parse_voice_order("买入苹果 100股 限价190 止盈205", now=now)
    assert only_tp_stk["ok"] is True
    assert only_tp_stk["payload"]["take_profit"] is True and only_tp_stk["payload"]["take_profit_price"] == 205.0
    assert not only_tp_stk["payload"].get("stop_loss")

    missing_sl_num_stk = parse_voice_order("买入苹果 100股 限价190 止损", now=now)
    assert missing_sl_num_stk["ok"] is False

    # 区间高低点语音口令解析（含中文数字）
    rq = parse_range_voice_query("英伟达今天低点一百三十五高点一百四十五帮我算收益最高看涨期权两张自动下单")
    assert rq is not None
    assert rq["symbol"] == "NVDA"
    assert rq["low_price"] == 135.0
    assert rq["high_price"] == 145.0
    assert rq["direction"] == "call"
    assert rq["qty"] == 2
    assert rq["want_auto_preview"] is True

    through_ticket = parse_voice_order("英伟达今天低点 135 高点 145 算收益最高期权买卖价", now=now)
    assert through_ticket["ok"] is False
    assert through_ticket.get("kind") == "range_strategy"


def test_range_routes_preview_commit_compiles_condition_and_guards_duplicates(engine, fake, monkeypatch):
    fc = FrozenClock(datetime(2026, 12, 4, 15, 30, tzinfo=timezone.utc))
    engine.clock = fc
    engine.store.clock = fc
    engine.cfg = type(engine.cfg)(**{**engine.cfg.__dict__, "trading_enabled": True})
    fake.set_readonly(confirmed=False)
    _seed_nvda_chain(fake, engine)

    placed: list[dict] = []

    class _Gateway:
        def __init__(self):
            self._oid = 95001
            setattr(self, "place" + "Order", self._place)

        def take_order_id(self):
            v = self._oid
            self._oid += 1
            return v

        def _place(self, order_id, contract, order):
            if getattr(order, "whatIf", False):
                return
            placed.append({"order_id": order_id, "contract": contract, "order": order})

    engine.order_client = _Gateway()
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    headers = {"X-CSRF-Token": csrf}

    r1 = client.post(
        "/api/options/range-pricer",
        json={"symbol": "NVDA", "low_price": 135.0, "high_price": 145.0, "qty": 2},
        headers=headers,
    )
    assert r1.status_code == 200
    body = r1.json()
    assert body["ok"] is True
    call_cand = body["scenarios"]["call_range_edge"]["best_roi"]
    assert call_cand is not None
    assert call_cand["buy_price"] > 0 and call_cand["sell_price"] > call_cand["buy_price"]

    # bracket_auto_exit 缺少明确止损价时必须拒绝，绝不私自伪造止损
    bad_bkt = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "NVDA",
            "plan_id": body["plan_id"],
            "candidate_id": call_cand["candidate_id"],
            "execution_plan": "bracket_auto_exit",
            "qty": 2,
        },
        headers=headers,
    )
    assert bad_bkt.status_code == 400

    # 生成正股条件触发买单预览 -> 面板路由即使伪造 ai_initiated=True 也强制归因为人工面板单 -> 提交验证 PriceCondition
    r2 = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "NVDA",
            "plan_id": body["plan_id"],
            "candidate_id": call_cand["candidate_id"],
            "execution_plan": "conditional_entry",
            "qty": 2,
            "ai_initiated": True,
        },
        headers=headers,
    )
    assert r2.status_code == 200
    pv = r2.json()
    assert pv["ok"] is True and pv["ai_initiated"] is False and pv["preview_id"]

    r3 = client.post(
        "/api/order-ticket/commit",
        json={
            **pv["canonical_payload"],
            "confirmed": True,
            "preview_id": pv["preview_id"],
            "client_nonce": "rangecond1",
        },
        headers=headers,
    )
    assert r3.status_code == 200
    assert r3.json()["placed"] is True, r3.json()
    assert len(placed) == 1
    sent_order = placed[0]["order"]
    assert sent_order.orderType == "LMT"
    assert sent_order.tif == "DAY"
    assert len(sent_order.conditions) == 1
    cond0 = sent_order.conditions[0]
    assert int(getattr(cond0, "conId", 0)) == 4815747
    assert bool(getattr(cond0, "isMore", True)) is False
    assert abs(float(getattr(cond0, "price", 0)) - 135.0) < 1e-4

    # 业务级防重：注入同合约买入在途单，再推预览应被拦截（除非显式 allow_duplicate）
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=95001,
            perm_id=95001,
            client_id=engine.cfg.ib_client_id,
            symbol="NVDA",
            con_id=call_cand["con_id"],
            sec_type="OPT",
            expiry=call_cand["expiry"],
            strike=call_cand["strike"],
            right="C",
            side="BUY",
            qty=2,
            filled=0,
            remaining=2,
            limit_price=call_cand["buy_price"],
            status="Submitted",
        )
    )
    r_dup = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "NVDA",
            "plan_id": body["plan_id"],
            "candidate_id": call_cand["candidate_id"],
            "execution_plan": "conditional_entry",
            "qty": 2,
        },
        headers=headers,
    )
    assert r_dup.status_code == 400 and r_dup.json()["duplicate_order"] is True

    # 正股报价漂移 > 1% 时拒绝用旧方案推入预览
    fake.set_quotes([Quote("NVDA", 4815747, last=143.0, bid=142.95, ask=143.05, close=139.0)])
    r_drift = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "NVDA",
            "plan_id": body["plan_id"],
            "candidate_id": call_cand["candidate_id"],
            "execution_plan": "conditional_entry",
            "qty": 2,
            "allow_duplicate": True,
        },
        headers=headers,
    )
    assert r_drift.status_code == 400 and "重新测算" in r_drift.json()["message"]


def test_ai_option_range_tool_isolation_and_calc_available_close_fail_closed(engine, fake):
    _seed_nvda_chain(fake, engine, expiry="20261016")
    # 1. MCP 工具列表仍无任何 direct submit/placeOrder 工具
    tool_names = {t["name"] for t in TOOLS}
    assert "option_range_strategy" in tool_names
    assert not any("submit" in n or "confirm" in n for n in tool_names)

    # 2. AI 调 option_range_strategy -> 推送 ui_action.range_strategy；再调 prepare_order_preview 仅弹出预览
    broker = AIActionBroker()
    rid, _tok = broker.start_run()
    res = broker.dispatch(
        engine,
        rid,
        "option_range_strategy",
        {"symbol": "NVDA", "low_price": 135.0, "high_price": 145.0, "qty": 1},
    )
    assert res["ok"] is True
    call_best = res["scenarios"]["call_range_edge"]["best_roi"]
    assert call_best is not None
    events = broker.drain_events(rid)
    assert any(ev.get("type") == "ui_action" and "range_strategy" in ev for ev in events)

    pv = broker.dispatch(
        engine,
        rid,
        "prepare_order_preview",
        {
            "symbol": "NVDA",
            "plan_id": res["plan_id"],
            "candidate_id": call_best["candidate_id"],
            "execution_plan": "conditional_entry",
            "qty": 1,
        },
    )
    assert pv["ok"] is True and pv["placed_to_broker"] is False and pv["requires_user_confirmation"] is True
    assert getattr(fake, "placed_orders", []) == []
    assert engine.store.list_drafts() == []

    # 3. _calc_available_close 在 broker.open_orders 报错时必须保守归零
    fake.set_positions([Position("NVDA", 914001, qty=3, sec_type="OPT", expiry="20261218", strike=140.0, right="C")])
    orig_oo = fake.open_orders

    def _boom():
        raise RuntimeError("timeout")

    fake.open_orders = _boom
    try:
        from ibkr_engine.engine_order_ticket import _calc_available_close

        avail, blockers = _calc_available_close(engine, 3, symbol="NVDA", sec_type="OPT", con_id=914001, expiry="20261218", strike=140.0, right="C")
        assert avail == 0.0 and blockers == []
    finally:
        fake.open_orders = orig_oo


def test_explicit_bracket_auto_exit_with_range_pricer_submits_three_legs(engine, fake, monkeypatch):
    fc = FrozenClock(datetime(2026, 12, 4, 15, 30, tzinfo=timezone.utc))
    engine.clock = fc
    engine.store.clock = fc
    engine.cfg = type(engine.cfg)(**{**engine.cfg.__dict__, "trading_enabled": True})
    fake.set_readonly(confirmed=False)
    _seed_nvda_chain(fake, engine)

    placed: list[dict] = []

    class _Gateway:
        def __init__(self):
            self._oid = 96001
            setattr(self, "place" + "Order", self._place)

        def take_order_id(self):
            v = self._oid
            self._oid += 1
            return v

        def _place(self, order_id, contract, order):
            if getattr(order, "whatIf", False):
                return
            placed.append({"order_id": order_id, "contract": contract, "order": order})

    engine.order_client = _Gateway()
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    headers = {"X-CSRF-Token": csrf}

    r1 = client.post(
        "/api/options/range-pricer",
        json={"symbol": "NVDA", "low_price": 135.0, "high_price": 145.0, "qty": 1},
        headers=headers,
    )
    assert r1.status_code == 200
    b = r1.json()
    cand = b["scenarios"]["call_current_spot"]["best_roi"]
    assert cand is not None
    stop_px = max(0.5, round(cand["buy_price"] * 0.65, 2))

    pv = client.post(
        "/api/options/range-preview",
        json={
            "symbol": "NVDA",
            "plan_id": b["plan_id"],
            "candidate_id": cand["candidate_id"],
            "execution_plan": "bracket_auto_exit",
            "qty": 1,
            "stop_loss_price": stop_px,
            "stop_loss_limit": round(stop_px - 0.05, 2),
        },
        headers=headers,
    )
    assert pv.status_code == 200 and pv.json()["ok"] is True
    cm = client.post(
        "/api/order-ticket/commit",
        json={
            **pv.json()["canonical_payload"],
            "confirmed": True,
            "preview_id": pv.json()["preview_id"],
            "client_nonce": "rangebkt1",
        },
        headers=headers,
    )
    assert cm.status_code == 200 and cm.json()["placed"] is True, cm.json()
    assert len(placed) == 3
    assert [p["order"].action for p in placed] == ["BUY", "SELL", "SELL"]
    assert [p["order"].orderType for p in placed] == ["LMT", "LMT", "STP LMT"]
    assert [bool(p["order"].transmit) for p in placed] == [False, False, True]


def test_frontend_range_pricer_module_and_local_llm_sse_flow(engine, fake, monkeypatch):
    import shutil
    import subprocess
    from pathlib import Path
    from types import SimpleNamespace

    from ibkr_engine.local_llm import stream_local_llm_ask

    # 1. Node VM 检验 desk-range-pricer.js DOM 渲染与 XSS 单引号转义
    node = shutil.which("node")
    assert node
    js_path = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "desk-range-pricer.js"
    node_script = r"""
const fs = require("fs");
const vm = require("vm");
const window = { document: { querySelector() { return null; } } };
window.window = window;
window.document = window.document;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const P = window.DeskRangePricer;
const box = {
  _rpBound: false,
  innerHTML: "",
  addEventListener() {},
  querySelector() { return null; },
};
P.renderInto(box, {
  ok: true,
  plan_id: "rng_1",
  symbol: "NVDA",
  spot: 140.0,
  low_price: 135.0,
  high_price: 145.0,
  implied_1sigma_usd: 2.8,
  range_sigma_multiple: 1.8,
  notes: ["'quoted' note <script>"],
  scenarios: {
    call_range_edge: {
      ok: true,
      best_roi: {
        candidate_id: "NVDA:20261218:140:C:914001:range_edge",
        symbol: "NVDA",
        expiry: "20261218",
        dte: 14,
        strike: 140,
        right: "C",
        qty: 2,
        buy_price: 2.45,
        sell_price: 7.20,
        scenario_net_roi_pct: 192.0,
        expected_roi_pct: 48.0,
        net_profit_usd: 940,
        p_round_trip: 35,
        stress_worst_roi_pct: 170,
        stress_best_roi_pct: 215,
        delta: 0.52,
        spread_pct: 3.2,
        underlying_trigger: { op: "le", price: 135 },
        warnings: [],
      },
    },
    put_range_edge: { ok: false, message: "无" },
  },
});
if (box.innerHTML.indexOf("&#39;quoted&#39; note &lt;script&gt;") < 0) throw new Error("xss fail: " + box.innerHTML);
if (box.innerHTML.indexOf("data-rp-order=\"conditional_entry\"") < 0) throw new Error("missing button");
console.log("ok");
"""
    p = subprocess.run([node, "-e", node_script, str(js_path)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr or p.stdout

    # 2. Local LLM 对接 option_range_strategy 工具链路闭环
    _seed_nvda_chain(fake, engine, expiry="20261016")
    calls = {"n": 0}

    class _FakeHttpClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            calls["n"] += 1
            if calls["n"] == 1:
                body = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_rng_1",
                                        "type": "function",
                                        "function": {
                                            "name": "option_range_strategy",
                                            "arguments": '{"symbol":"NVDA","low_price":135,"high_price":145,"qty":2}',
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                }
            else:
                body = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "已测算 NVDA 135–145 区间最优 Call 与 Put 买卖价，请核对卡片后选择预览下单。",
                            }
                        }
                    ]
                }
            return SimpleNamespace(status_code=200, json=lambda: body, text="")

    monkeypatch.setattr("httpx.Client", _FakeHttpClient)
    broker = AIActionBroker()
    chunks = list(
        stream_local_llm_ask(
            "英伟达今天低点 135 高点 145 算收益最高期权买卖价",
            engine=engine,
            action_broker=broker,
        )
    )
    joined = "".join(chunks)
    assert '"range_strategy"' in joined
    assert '"type": "done"' in joined


def test_voice_parse_api_preserves_range_strategy_and_coexists_with_chain_tab(engine, fake):
    from ibkr_engine.order_preview import panel_csrf_token

    _seed_nvda_chain(fake, engine, expiry="20261016")
    # 模拟宽屏期权链主视图已占用 pool owner="chain_tab"
    ch = engine.option_chain_view("NVDA", owner="chain_tab", takeover=True)
    assert ch["rows"] and fake._opt_pool_owner == "chain_tab"

    app = create_app(engine)
    client = TestClient(app)
    headers = {"X-CSRF-Token": panel_csrf_token(engine), "Content-Type": "application/json"}

    r_voice = client.post(
        "/api/voice-order/parse",
        json={"text": "英伟达今天低点 135 高点 145 算收益最高看涨期权 2张 自动下单"},
        headers=headers,
    )
    assert r_voice.status_code == 200
    vb = r_voice.json()
    assert vb["ok"] is False
    assert vb["kind"] == "range_strategy"
    assert vb["range_query"]["symbol"] == "NVDA"
    assert vb["range_query"]["low_price"] == 135.0
    assert vb["range_query"]["high_price"] == 145.0
    assert vb["range_query"]["qty"] == 2
    assert vb["range_query"]["direction"] == "call"
    assert vb["range_query"]["want_auto_preview"] is True

    # 在 chain_tab 已占池的情况下调用区间选权，仍可正常出方案且不抢占 chain_tab owner
    r_pricer = client.post(
        "/api/options/range-pricer",
        json={"symbol": "NVDA", "low_price": 135.0, "high_price": 145.0, "qty": 2},
        headers=headers,
    )
    assert r_pricer.status_code == 200
    pb = r_pricer.json()
    assert pb["ok"] is True
    assert pb["scenarios"]["call_range_edge"]["best_roi"] is not None
    assert pb["scenarios"]["put_range_edge"]["best_roi"] is not None
    assert fake._opt_pool_owner == "chain_tab"

    # 静态资源版本参数已挂载，避免持久浏览器复用旧 JS 缓存
    home = client.get("/").text
    assert "/static/desk-range-pricer.js?v=" in home
    assert "/static/order-ticket.js?v=" in home
    assert "/static/ai-chat.js?v=" in home

