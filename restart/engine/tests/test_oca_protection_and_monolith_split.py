"""Stage 2/3 探针回归测试：OCA 状态机/崩溃恢复/原子预编译/单双腿条件保护/持仓保护聚合/模块二缓存与带入。"""

from __future__ import annotations

import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ibkr_engine.clock import FrozenClock
from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedExecution, ObservedOrder, OrderIntent, Position
from ibkr_engine.order_preview import frozen_payload_from_prepared
from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
from ibkr_engine.position_protection import summarize_position_protection
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.stock_detail import load_company_profiles
from ibkr_engine.stock_dossier import load_stock_dossiers
from ibkr_engine.trading.bracket import make_record, read_record, save_record
from ibkr_engine.trading.order_checks import prove_engine_order_draft
from ibkr_engine.trading.submit import _submit_oca_pair
from old_gateway_desk import wrap


def _new_draft(
    store: EngineStore,
    *,
    symbol: str = "AAPL",
    side: str = "SELL",
    qty: float = 10.0,
    limit_price: float = 220.0,
    order_type: str = "OCA",
    extra: dict | None = None,
):
    intent = OrderIntent(
        idempotency_key=f"test-{uuid.uuid4().hex}",
        strategy_id="manual",
        rule_id="oca",
        symbol=symbol,
        con_id=265598,
        side=side,
        qty=qty,
        order_type=order_type,
        limit_price=limit_price,
        reason="probe",
        target_qty=0.0,
        current_qty=qty,
        notional_usd=qty * limit_price,
    )
    draft, _ = store.create_draft(intent)
    if extra is not None:
        store.set_extra(draft.id, extra)
        draft = store.get_draft(draft.id)
    return draft


def _make_oca_draft(store: EngineStore, *, qty: float = 10.0, tp_id: int = 101, sl_id: int = 102) -> str:
    draft = _new_draft(
        store,
        qty=qty,
        extra={
            "sec_type": "STK",
            "oca_pair": True,
            "oca_group": "HETIAN-OCA-TEST",
            "legs": [
                {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": qty, "limit_price": 220.0},
                {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": qty, "stop_price": 190.0, "limit_price": 189.0},
            ],
        },
    )
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(draft.id, DraftState.SUBMITTING, "test")
    store.transition(draft.id, DraftState.SUBMITTED, "test", ib_order_id=tp_id)
    save_record(store, draft.id, make_record(0, tp_id, sl_id))
    return draft.id


def _obs(oid: int, *, qty: float = 10.0, filled: float = 0.0, remaining: float = 0.0, status: str = "Submitted", limit_price: float = 220.0) -> ObservedOrder:
    return ObservedOrder(
        ib_order_id=oid,
        symbol="AAPL",
        side="SELL",
        qty=qty,
        limit_price=limit_price,
        filled=filled,
        remaining=remaining,
        status=status,
        client_id=71,
    )


def test_probe1_oca_state_machine_aggregation_overfill_late_cancel_and_exec_only(tmp_path: Path) -> None:
    clock = FrozenClock(datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc))
    store = EngineStore.open(tmp_path / "oca_sm.db", clock=clock)

    # 1) 双腿合计成交满额 -> FILLED，随后迟到 sibling Cancelled 不覆盖 FILLED
    did1 = _make_oca_draft(store, qty=10.0, tp_id=101, sl_id=102)
    store.observe_order(_obs(101, qty=10.0, filled=4.0, remaining=6.0, status="Submitted"))
    assert store.get_draft(did1).state == DraftState.PARTIAL_FILL
    store.observe_order(_obs(102, qty=10.0, filled=6.0, remaining=0.0, status="Filled", limit_price=189.0))
    d1 = store.get_draft(did1)
    assert d1.state == DraftState.FILLED
    assert d1.filled_qty == 10.0
    store.observe_order(_obs(101, qty=10.0, filled=4.0, remaining=0.0, status="Cancelled"))
    assert store.get_draft(did1).state == DraftState.FILLED

    # 2) 超额成交（TP 6 + SL 6 > 10）-> FILLED + oca_overfill_warning=True
    did2 = _make_oca_draft(store, qty=10.0, tp_id=201, sl_id=202)
    store.observe_order(_obs(201, qty=10.0, filled=6.0, remaining=4.0, status="Submitted"))
    store.observe_order(_obs(202, qty=10.0, filled=6.0, remaining=0.0, status="Filled", limit_price=189.0))
    d2 = store.get_draft(did2)
    assert d2.state == DraftState.FILLED
    assert d2.extra.get("oca_overfill_warning") is True

    # 3) 部分成交后两腿均撤 -> PARTIAL_FILL + oca_partial_unprotected=True
    did3 = _make_oca_draft(store, qty=10.0, tp_id=301, sl_id=302)
    store.observe_order(_obs(301, qty=10.0, filled=3.0, remaining=0.0, status="Cancelled"))
    store.observe_order(_obs(302, qty=10.0, filled=0.0, remaining=0.0, status="Cancelled", limit_price=189.0))
    d3 = store.get_draft(did3)
    assert d3.state == DraftState.PARTIAL_FILL
    assert d3.extra.get("oca_partial_unprotected") is True

    # 4) 纯成交回报推动（无 observe_order）-> FILLED
    did4 = _make_oca_draft(store, qty=5.0, tp_id=401, sl_id=402)
    store.observe_execution(ObservedExecution(exec_id="EX-OCA-1", ib_order_id=401, symbol="AAPL", side="SELL", qty=5.0, price=220.0, client_id=71))
    assert store.get_draft(did4).state == DraftState.FILLED

    # 5) 零成交双腿全撤 -> CANCELLED
    did5 = _make_oca_draft(store, qty=5.0, tp_id=501, sl_id=502)
    store.observe_order(_obs(501, qty=5.0, filled=0.0, remaining=0.0, status="Cancelled"))
    assert store.get_draft(did5).state == DraftState.SUBMITTED
    store.observe_order(_obs(502, qty=5.0, filled=0.0, remaining=0.0, status="Cancelled", limit_price=189.0))
    assert store.get_draft(did5).state == DraftState.CANCELLED

    # 6) 单腿保护（仅止盈）冻结载荷二次 prepare_ticket 幂等通过
    mkt = TicketMarket(last=200.0, position_qty=10.0, available_close_qty=10.0)
    raw = {"symbol": "AAPL", "intent": "oca_tp_sl", "qty": 10, "take_profit": True, "take_profit_price": 220.0, "stop_loss": False}
    prep1, err1 = prepare_ticket(raw, mkt, now=clock.now_et())
    assert err1 == "" and prep1 is not None and prep1.intent == "close"
    frozen = frozen_payload_from_prepared(raw, prep1)
    assert frozen["take_profit"] is False and frozen["stop_loss"] is False
    prep2, err2 = prepare_ticket(frozen, mkt, now=clock.now_et())
    assert err2 == "" and prep2 is not None and prep2.intent == "close" and prep2.limit_price == 220.0


def test_probe2_crash_recovery_role_binding_precompile_and_partial_cancel(tmp_path: Path) -> None:
    clock = FrozenClock(datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc))
    store = EngineStore.open(tmp_path / "oca_rec.db", clock=clock)

    # 1) SUBMITTING 已有 bracket_ids -> recover_stuck_submits 转 SUBMITTED + reconcile_required=True
    d_sent = _new_draft(store, symbol="NVDA", qty=5, limit_price=150.0, order_type="OCA", extra={"oca_pair": True, "source": "ticket"})
    store.transition(d_sent.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(d_sent.id, DraftState.SUBMITTING, "test")
    save_record(store, d_sent.id, make_record(0, 801, 802))
    # SUBMITTING 无任何 order_id -> CANCELLED
    d_unsent = _new_draft(store, symbol="NVDA", qty=5, limit_price=150.0, order_type="LMT", extra={"source": "ticket"})
    store.transition(d_unsent.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(d_unsent.id, DraftState.SUBMITTING, "test")

    recovered = store.recover_stuck_submits()
    assert recovered == 2
    reloaded_sent = store.get_draft(d_sent.id)
    assert reloaded_sent.state == DraftState.SUBMITTED
    assert reloaded_sent.extra.get("reconcile_required") is True
    assert store.get_draft(d_unsent.id).state == DraftState.CANCELLED

    # 2) allow_partial_cancel 逃生口：reconcile_required 拦截改价，放行撤单
    live_801 = _obs(801, qty=5.0, filled=0.0, remaining=5.0, status="PreSubmitted", limit_price=150.0)
    d_chk, _r1, err_amend = prove_engine_order_draft(store, live_801, engine_client_id=71, allow_partial_cancel=False)
    assert d_chk is None and "核对" in err_amend
    d_ok, _r2, err_cancel = prove_engine_order_draft(store, live_801, engine_client_id=71, allow_partial_cancel=True)
    assert err_cancel == "" and d_ok is not None and d_ok.id == d_sent.id

    # 3) _submit_oca_pair：逆序 legs 按 role 精确绑定 order_id + 预编译失败 0 次实单发送
    class _SpyGateway:
        def __init__(self) -> None:
            self._next = 900
            self.live_placed: list[dict] = []
            self.what_if_result = None
            setattr(self, "place" + "Order", self._place)

        def take_order_id(self) -> int:
            self._next += 1
            return self._next

        def _place(self, order_id, _contract, order) -> None:
            if getattr(order, "whatIf", False):
                self.what_if_result = {"margin": "+0", "warnings": [], "reject": ""}
                return
            self.live_placed.append({"order_id": int(order_id), "order_type": str(order.orderType), "limit": order.lmtPrice, "stop": order.auxPrice})

    spy = _SpyGateway()
    legs_rev = [
        {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 4, "stop_price": 190.0, "limit_price": 189.0},
        {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 4, "limit_price": 220.0},
    ]
    d_rev = _new_draft(store, symbol="AAPL", qty=4, limit_price=220.0, order_type="OCA", extra={"sec_type": "STK", "oca_pair": True, "legs": legs_rev})
    store.transition(d_rev.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(d_rev.id, DraftState.SUBMITTING, "test")
    out_rev = _submit_oca_pair(
        store,
        wrap(spy),
        store.get_draft(d_rev.id),
        legs_rev,
        actor="owner",
        channel="ticket",
        credential={"confirmed_at": "2026-12-07T15:00:00Z"},
    )
    assert out_rev.ok is True and len(spy.live_placed) == 2
    rec = read_record(store.conn, store.get_draft(d_rev.id))
    by_oid = {item["order_id"]: item for item in spy.live_placed}
    assert by_oid[rec["stop_loss"]["order_id"]]["order_type"] == "STP LMT"
    assert by_oid[rec["take_profit"]["order_id"]]["order_type"] == "LMT"

    # 预编译失败（缺条件止损 LMT）-> 0 次实单发送
    spy_fail = _SpyGateway()
    legs_bad = [
        {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 4, "limit_price": 6.0},
        {"role": "stop", "side": "SELL", "order_type": "LMT", "qty": 4, "limit_price": 3.0, "conditions": []},
    ]
    d_bad = _new_draft(
        store,
        symbol="AAPL",
        qty=4,
        limit_price=5.0,
        order_type="OCA",
        extra={"sec_type": "OPT", "expiry": "20261218", "strike": 200.0, "right": "C", "oca_pair": True, "legs": legs_bad},
    )
    store.transition(d_bad.id, DraftState.PENDING_CONFIRM, "test")
    store.transition(d_bad.id, DraftState.SUBMITTING, "test")
    out_bad = _submit_oca_pair(
        store,
        wrap(spy_fail),
        store.get_draft(d_bad.id),
        legs_bad,
        actor="owner",
        channel="ticket",
        credential={"confirmed_at": "2026-12-07T15:00:00Z"},
    )
    assert out_bad.ok is False and len(spy_fail.live_placed) == 0


def test_probe3_single_dual_and_long_opt_conditional_oca() -> None:
    now = datetime(2026, 12, 7, 10, 30, tzinfo=timezone.utc)
    opt_long = TicketMarket(
        sec_type="OPT",
        con_id=999001,
        expiry="20261218",
        strike=200.0,
        right="C",
        multiplier=100,
        last=5.0,
        bid=4.9,
        ask=5.1,
        underlying_last=200.0,
        underlying_con_id=265598,
        position_qty=5.0,
        available_close_qty=5.0,
    )
    # 1) 两腿都不选 -> 拒绝
    _, err_none = prepare_ticket({"symbol": "AAPL", "sec_type": "OPT", "intent": "oca_tp_sl", "qty": 5, "take_profit": False, "stop_loss": False}, opt_long, now=now)
    assert "至少" in err_none

    # 2) 多头 Call 双腿正股触发（TP ge + SL LMT le）通过，con_id == 正股 conId
    prep_cond, err_cond = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "intent": "oca_tp_sl",
            "qty": 5,
            "take_profit": True,
            "take_profit_price": 6.5,
            "take_profit_underlying_trigger": {"op": "ge", "price": 205.0},
            "stop_loss": True,
            "stop_loss_order_type": "LMT",
            "stop_loss_limit": 3.5,
            "stop_loss_underlying_trigger": {"op": "le", "price": 195.0},
        },
        opt_long,
        now=now,
    )
    assert err_cond == "" and prep_cond is not None and prep_cond.oca_pair is True and len(prep_cond.legs) == 2
    assert prep_cond.legs[0]["conditions"][0]["con_id"] == 265598
    assert prep_cond.legs[1]["order_type"] == "LMT" and prep_cond.legs[1]["conditions"][0]["con_id"] == 265598

    # 3) 正股或空头 OPT 传入逐腿正股触发 -> 显式拒绝
    stk_mkt = TicketMarket(sec_type="STK", con_id=265598, underlying_con_id=265598, last=200.0, position_qty=10.0, available_close_qty=10.0)
    _, err_stk = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "intent": "oca_tp_sl",
            "qty": 10,
            "take_profit": True,
            "take_profit_price": 215.0,
            "take_profit_underlying_trigger": {"op": "ge", "price": 215.0, "con_id": 265598},
            "stop_loss": True,
            "stop_loss_price": 190.0,
            "stop_loss_limit": 189.0,
        },
        stk_mkt,
        now=now,
        resolve_stock_con_id=lambda _s: 265598,
    )
    assert "多头期权" in err_stk

    opt_short = TicketMarket(
        sec_type="OPT",
        con_id=999002,
        expiry="20261218",
        strike=200.0,
        right="C",
        multiplier=100,
        last=5.0,
        underlying_last=200.0,
        underlying_con_id=265598,
        position_qty=-5.0,
        available_close_qty=5.0,
    )
    _, err_short = prepare_ticket(
        {
            "symbol": "AAPL",
            "sec_type": "OPT",
            "intent": "oca_tp_sl",
            "qty": 5,
            "take_profit": True,
            "take_profit_price": 3.0,
            "take_profit_underlying_trigger": {"op": "le", "price": 195.0},
            "stop_loss": False,
        },
        opt_short,
        now=now,
    )
    assert "多头期权" in err_short


def test_probe4_position_protection_all_scenarios() -> None:
    pos = Position(symbol="AAPL", con_id=265598, qty=10.0, avg_cost=190.0, market_price=200.0, market_value=2000.0, unrealized_pnl=100.0)
    assert summarize_position_protection(pos, [], connected=False)["status"] == "unknown"
    r_none = summarize_position_protection(pos, [], connected=True)
    assert r_none["status"] == "none" and r_none["available_close_qty"] == 10.0
    oca_orders = [
        {"symbol": "AAPL", "sec_type": "STK", "con_id": 265598, "side": "SELL", "order_type": "LMT", "qty": 10, "remaining": 10, "status": "Submitted", "oca_group": "G1"},
        {"symbol": "AAPL", "sec_type": "STK", "con_id": 265598, "side": "SELL", "order_type": "STP LMT", "qty": 10, "remaining": 10, "status": "Submitted", "oca_group": "G1"},
    ]
    r_full = summarize_position_protection(pos, oca_orders, connected=True)
    assert r_full["status"] == "full" and r_full["available_close_qty"] == 0.0 and r_full["over_covered_qty"] == 0.0
    assert summarize_position_protection(pos, [oca_orders[1]], connected=True)["status"] == "sl_only"
    assert summarize_position_protection(pos, [oca_orders[0]], connected=True)["status"] == "tp_only"
    partial_ord = [{"symbol": "AAPL", "sec_type": "STK", "con_id": 265598, "side": "SELL", "order_type": "STP LMT", "qty": 4, "remaining": 4, "status": "Submitted"}]
    assert summarize_position_protection(pos, partial_ord, connected=True)["status"] == "partial"
    pos_half = Position(symbol="AAPL", con_id=265598, qty=5.0, avg_cost=190.0, market_price=200.0, market_value=1000.0, unrealized_pnl=50.0)
    r_over = summarize_position_protection(pos_half, oca_orders, connected=True)
    assert r_over["status"] == "over_covered" and r_over["over_covered_qty"] == 5.0 and r_over["available_close_qty"] == 0.0


def test_probe5_module2_cache_fstat_deepcopy_and_today_sigma_seed_zero_network(tmp_path: Path) -> None:
    prof_path = tmp_path / "company_profiles.json"
    prof_path.write_text(json.dumps({"profiles": {"AAPL": {"ceo": "Tim", "nested": {"k": 1}}}}), encoding="utf-8")
    p1 = load_company_profiles(prof_path)
    p1["AAPL"]["nested"]["k"] = 999
    p2 = load_company_profiles(prof_path)
    assert p2["AAPL"]["nested"]["k"] == 1
    prof_path.write_text(json.dumps({"profiles": {"AAPL": {"ceo": "Tim Cook", "nested": {"k": 2}}}}), encoding="utf-8")
    p3 = load_company_profiles(prof_path)
    assert p3["AAPL"]["ceo"] == "Tim Cook" and p3["AAPL"]["nested"]["k"] == 2

    dos_path = tmp_path / "stock_dossiers.json"
    dos_path.write_text(json.dumps({"dossiers": {"NVDA": {"summary": "v1", "events": [{"title": "E1"}]}}}), encoding="utf-8")
    d1 = load_stock_dossiers(dos_path)
    d1["NVDA"]["events"].append({"title": "MUTATED"})
    d2 = load_stock_dossiers(dos_path)
    assert len(d2["NVDA"]["events"]) == 1
    dos_path.write_text(json.dumps({"dossiers": {"NVDA": {"summary": "v2-updated", "events": [{"title": "E2"}]}}}), encoding="utf-8")
    d3 = load_stock_dossiers(dos_path)
    assert d3["NVDA"]["summary"] == "v2-updated"

    static_dir = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    script = f"""
const fs = require('fs');
const vm = require('vm');
let fetchCount = 0;
const hostEl = {{ innerHTML: '', addEventListener: () => {{}}, querySelector: () => null, _ocBound: false }};
const ctx = {{
  window: {{
    _sTab: '今日',
    DeskPanel: {{ stockSymbol: () => 'NVDA' }},
    addEventListener: () => {{}},
  }},
  document: {{
    getElementById: (id) => (id === 's-info' ? hostEl : null),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  }},
  location: {{ hash: '#stock/NVDA' }},
  fetch: () => {{ fetchCount += 1; return Promise.resolve({{ json: () => Promise.resolve({{}}) }}); }},
  console,
  setInterval: () => 1,
  clearInterval: () => {{}},
  setTimeout: () => 1,
  clearTimeout: () => {{}},
}};
ctx.window.window = ctx.window;
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync({json.dumps(str(static_dir / 'desk-range-pricer.js'))}, 'utf8'), ctx);
vm.runInContext(fs.readFileSync({json.dumps(str(static_dir / 'desk-options.js'))}, 'utf8'), ctx);
const bad = ctx.window.DeskOptions.seedRangePricer({{ symbol: 'AAPL', low: 190, high: 210, noFetch: true }});
if (bad !== false) throw new Error('expected mismatch symbol rejected');
const ok = ctx.window.DeskOptions.seedRangePricer({{ symbol: 'NVDA', low: 120.5, high: 135.25, delayed: true, source: '期权IV', noFetch: true }});
if (ok !== true) throw new Error('expected matching symbol accepted');
const draft = ctx.window.DeskOptions.getRangeDraft();
if (!draft || draft.low !== '120.50' || draft.high !== '135.25') throw new Error('bad draft: ' + JSON.stringify(draft));
if (!String(draft.note || '').includes('延时')) throw new Error('missing delayed note');
if (ctx.window._sTab !== '期权链') throw new Error('expected tab switch');
if (!hostEl.innerHTML.includes('120.50') || !hostEl.innerHTML.includes('135.25')) throw new Error('html missing prefill');
if (fetchCount !== 0) throw new Error('expected 0 network calls, got ' + fetchCount);
console.log('OK');
"""
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert res.stdout.strip() == "OK"
