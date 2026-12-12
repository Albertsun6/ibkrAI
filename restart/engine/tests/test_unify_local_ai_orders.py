"""ADR-0022 专项回归测试：单源下单预检、受限来源封禁、26 项本地受控工具、冻结确认卡、防对调槽位与前端票据联动。"""

from __future__ import annotations

import ast
import asyncio
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine import ai_local_tools, ai_tools_core, order_ticket_unifier, voice_local_intent
from ibkr_engine.bookkeeping import list_bookkeeping_entries
from ibkr_engine.models import ObservedExecution, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"
STATIC = SRC / "web" / "static"


def test_new_modules_zero_submit_imports():
    """AST 物理隔离守门：order_ticket_unifier 与 ai_local_tools 严禁导入 trading.submit 或含报单字面量。"""
    for path in (SRC / "order_ticket_unifier.py", SRC / "ai_local_tools.py"):
        code = path.read_text(encoding="utf-8")
        tree = ast.parse(code)
        mods: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                mods.append(str(node.module or ""))
        joined = " ".join(mods)
        assert "trading.submit" not in joined and "submit" not in joined.split(), path.name
        for banned in (
            "place" + "Order(",
            ".transmit" + " = True",
            "req" + "GlobalCancel(",
            "preview_what_if_detail",
            "compute_ticket_max_qty",
        ):
            assert banned not in code, f"{path.name} leaked {banned}"


def test_unified_restricted_source_blocks_unprotected_orders_across_voice_and_ai(engine, fake):
    """P0-1：内嵌语音 /api/voice-order/parse、AI 预览与回票据微调均保留受限来源，统一封禁五类无保护单与 flatten；纯手动票据不受影响。"""
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, last=135.0, bid=134.9, ask=135.1, close=134.0)])
    # 1) voice_ticket 来源尝试 MKT / flatten -> 服务端直接拦截
    for bad_ot in ("MKT", "MOC", "LOC", "STP", "TRAIL"):
        res = engine.order_ticket_preview({"symbol": "NVDA", "side": "BUY", "qty": 10, "order_type": bad_ot, "source": "voice_ticket"})
        assert res["ok"] is False, bad_ot
    res_flat = engine.order_ticket_preview({"symbol": "NVDA", "side": "SELL", "qty": 10, "intent": "flatten", "order_type": "LMT", "limit_price": 135.0, "source": "voice_ticket"})
    assert res_flat["ok"] is False

    # 2) 纯手动 ticket 来源下单 MKT 仍正常放行
    res_manual = engine.order_ticket_preview({"symbol": "NVDA", "side": "BUY", "qty": 10, "order_type": "MKT", "source": "ticket"})
    assert res_manual["ok"] is True

    # 3) 单次期权预览仅调用 resolve_option_contract 一次
    calls = {"n": 0}
    orig_res = getattr(engine.broker, "resolve_option_contract", None)

    def _fake_resolve(symbol, expiry, strike, right, con_id=0):
        calls["n"] += 1
        return {
            "ok": True,
            "contract": {
                "con_id": 778899,
                "local_symbol": f"{symbol} {expiry} {strike:g}{right}",
                "trading_class": symbol,
                "multiplier": 100,
                "min_tick": 0.01,
                "penny_pilot": True,
                "market_rule_ids": [],
            },
        }

    engine.broker.resolve_option_contract = _fake_resolve
    try:
        out_opt = engine.order_ticket_preview(
            {
                "symbol": "NVDA",
                "sec_type": "OPT",
                "side": "BUY",
                "qty": 1,
                "order_type": "LMT",
                "limit_price": 3.5,
                "expiry": "20261218",
                "strike": 140.0,
                "right": "C",
            },
            ai_initiated=True,
            ai_run_id="run_opt_1",
        )
        assert out_opt["ok"] is True
        assert calls["n"] == 1, f"expected 1 resolve_option_contract call, got {calls['n']}"
    finally:
        if orig_res is not None:
            engine.broker.resolve_option_contract = orig_res


def test_local_tools_bookkeeping_frozen_confirm_cards_and_prompt_injection_zero_write(engine, fake):
    """P0-2/P0-3/P0-4：新增只读工具、本地写 100% 走冻结 confirm_card、clear_watchlist 冻结标的防误删与新闻注入零写盘。"""
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, last=135.0, bid=134.9, ask=135.1, close=134.0)])
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="EX_TR_1",
            ib_order_id=11,
            perm_id=1011,
            symbol="NVDA",
            side="BOT",
            qty=10,
            price=130.0,
            time=datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc),
            account="U1***99",
            realized_pnl=0.0,
            currency="USD",
        )
    )
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    broker = app.state.ai_broker

    # 1) 新增 4 项只读工具均可直连执行
    r_tr = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "trades_and_time_analytics", {"mode": "trades"}, provider="local")
    assert r_tr["ok"] is True and r_tr["mode"] == "trades"
    r_bt = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "trades_and_time_analytics", {"mode": "best_time"}, provider="local")
    assert r_bt["ok"] is True and r_bt["mode"] == "best_time"
    r_bk = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "bookkeeping_and_subbook", {"mode": "bookkeeping"}, provider="local")
    assert r_bk["ok"] is True and r_bk["mode"] == "bookkeeping"
    r_sb = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "bookkeeping_and_subbook", {"mode": "subbook"}, provider="local")
    assert r_sb["ok"] is True and r_sb["mode"] == "subbook"
    r_est = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "order_budget_estimate", {"symbol": "NVDA", "side": "BUY", "qty": 10, "limit_price": 135.0}, provider="local")
    assert r_est["ok"] is True and r_est["local_estimate_only"] is True and r_est["estimated_notional_usd"] == 1350.0
    r_sys = ai_tools_core.exec_ai_tool(engine, None, None, "r1", "system_health_and_pacing", {}, provider="local")
    assert r_sys["ok"] is True and "order_presets" in r_sys

    # 2) 本地模式写操作（模拟新闻 Prompt Injection 试图偷加自选/记账/暂停引擎）-> 零静默写盘，仅出确认卡
    rid, _ = broker.start_run(provider="local:qwen2.5-14b", require_confirm_for_writes=True)
    w_res = broker.dispatch(engine, rid, "manage_watchlist", {"op": "add", "symbol": "NVDA"})
    assert w_res["ok"] is True and w_res["requires_user_click"] is True
    assert not engine.watchlist.contains("NVDA")

    p_res = broker.dispatch(engine, rid, "engine_control", {"op": "pause"})
    assert p_res["ok"] is True and p_res["requires_user_click"] is True
    assert engine.snapshot()["status"]["paused"] is False

    # manage_bookkeeping 新增记账 -> 必须点确认卡后才落库并记审计
    bk_add = broker.dispatch(
        engine,
        rid,
        "manage_bookkeeping",
        {"op": "add_entry", "kind": "dividend", "person_id": "me", "raw_amount": 120.5, "symbol": "NVDA", "note": "季度分红"},
    )
    assert bk_add["ok"] is True and bk_add["requires_user_click"] is True
    assert len(list_bookkeeping_entries(engine.store)) == 0
    pid_bk = bk_add["proposal_id"]

    r_conf = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": pid_bk},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_conf.status_code == 200 and r_conf.json()["ok"] is True
    entries_after_add = list_bookkeeping_entries(engine.store)
    assert len(entries_after_add) == 1
    # 重放拒绝
    r_rep = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": pid_bk},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_rep.status_code == 400

    # settlement 别名自动归一化为 payout，并验证 delete_entry 确认卡落库
    bk_settle = broker.dispatch(
        engine,
        rid,
        "manage_bookkeeping",
        {"op": "add_entry", "kind": "settlement", "person_id": "me", "raw_amount": 50.0, "note": "分润结算"},
    )
    assert bk_settle["ok"] is True and bk_settle["requires_user_click"] is True
    r_conf_s = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": bk_settle["proposal_id"]},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_conf_s.status_code == 200 and r_conf_s.json()["ok"] is True
    assert r_conf_s.json()["entry"]["kind"] == "payout"
    del_id = r_conf_s.json()["entry"]["id"]

    bk_del = broker.dispatch(engine, rid, "manage_bookkeeping", {"op": "delete_entry", "entry_id": del_id})
    assert bk_del["ok"] is True and bk_del["requires_user_click"] is True
    r_conf_d = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": bk_del["proposal_id"]},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_conf_d.status_code == 200 and r_conf_d.json()["ok"] is True
    assert len(list_bookkeeping_entries(engine.store)) == 1

    # 3) clear_watchlist 冻结标的快照：出卡后新加的标的绝不被误删
    engine.watchlist.add_contract({"symbol": "NVDA", "con_id": 4815747})
    clr = broker.dispatch(engine, rid, "manage_watchlist", {"op": "clear_all"})
    assert clr["ok"] is True and clr["requires_user_click"] is True
    engine.watchlist.add_contract({"symbol": "AAPL", "con_id": 265598})
    r_clr = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": clr["proposal_id"]},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_clr.status_code == 200 and r_clr.json()["ok"] is True
    assert not engine.watchlist.contains("NVDA")
    assert engine.watchlist.contains("AAPL")
    broker.finish_run(rid)
    assert getattr(fake, "placed_orders", []) == []


def test_voice_18082_unit_swap_guard_and_extended_intents(engine, fake, monkeypatch):
    """P1：数量/价格对调幻觉拦截、止盈止损倒挂拦截，以及 open_ticket / watchlist_action 确认卡。"""
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, last=150.0, bid=149.9, ask=150.1, close=148.0)])
    # 数量与价格对调反例：原话“买 2 股 NVDA 限价 150”，槽位却错填 qty=150, limit_price=2
    err_swap = voice_local_intent._trace_slots_or_error(
        "买 2 股 NVDA 限价 150",
        {"symbol": "NVDA", "side": "BUY", "qty": 150, "limit_price": 2.0, "intent": "open"},
        names={},
        frozen_symbol="",
    )
    assert "数量单位不匹配" in err_swap

    # 买入单止盈低于限价反例
    err_tp = voice_local_intent._trace_slots_or_error(
        "买 10 股 NVDA 限价 150 止盈 140",
        {"symbol": "NVDA", "side": "BUY", "qty": 10, "limit_price": 150.0, "take_profit_price": 140.0, "intent": "open"},
        names={},
        frozen_symbol="",
    )
    assert "止盈" in err_tp

    # Tier-0 打开统一下单票据与自选确认卡
    from ibkr_engine.ai_actions import AIActionBroker

    broker = AIActionBroker()
    res_tk = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="打开 NVDA 下单票据",
            context={"page": "picks", "symbol": "NVDA"},
            ai_broker=broker,
        )
    )
    assert res_tk["ok"] is True and res_tk["status"] == "open_ticket"
    assert res_tk["panel_action"]["open_order_ticket"]["symbol"] == "NVDA"
    assert res_tk["panel_action"]["open_order_ticket"]["source"] == "voice_ticket"

    res_wl = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="把 NVDA 加入自选",
            context={},
            ai_broker=broker,
        )
    )
    assert res_wl["ok"] is True and res_wl["status"] == "confirm_card"
    assert res_wl["confirm_card"]["proposal_id"]
    assert not engine.watchlist.contains("NVDA")


def test_frontend_order_hub_mirror_sync_and_local_prompts_filter():
    """P1 前端 VM 验真：OrderHub 先检 OrderModal 忙碌再同步底层票据（单 preview_id、skipEsc）+ 指令库本机可说筛选。"""
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.env.STATIC_DIR;

const byId = {};
const escStack = [];
let ticketMounted = [];
function makeEl(tag, id) {
  const cls = new Set();
  const el = {
    tagName: tag || "DIV", id: id || "", hidden: false, value: "", textContent: "", _html: "",
    dataset: {}, style: {}, attrs: {},
    classList: {
      add(c) { cls.add(c); }, remove(c) { cls.delete(c); },
      toggle(c, on) { if (on) cls.add(c); else cls.delete(c); },
      contains(c) { return cls.has(c); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] || null; },
    hasAttribute(k) { return k in this.attrs; },
    appendChild(c) { if (c.id) byId[c.id] = c; return c; },
    addEventListener() {},
    querySelector(sel) {
      if (sel === "[data-order-ticket]") return byId["tk-host"] || (byId["tk-host"] = makeEl("DIV", "tk-host"));
      if (sel === ".otok") return makeEl("BUTTON");
      if (sel === ".otcancel") return makeEl("BUTTON");
      return null;
    },
    querySelectorAll() { return []; },
    get innerHTML() { return this._html; },
    set innerHTML(v) { this._html = String(v); },
  };
  if (id) byId[id] = el;
  return el;
}
makeEl("BUTTON", "ai-prompts-btn");
makeEl("DIV", "ai-prompts-panel");

const ctx = {
  location: { hash: "#picks" },
  document: {
    readyState: "complete",
    body: { appendChild(el) { if (el.id) byId[el.id] = el; return el; } },
    getElementById(id) { return byId[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    createElement(tag) { return makeEl(tag); },
    addEventListener() {},
  },
  DeskCore: {
    esc: v => String(v == null ? "" : v).replace(/[&<>"']/g, ch => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[ch])),
    pushEsc: (id) => escStack.push(id),
    popEsc: (id) => { const i = escStack.lastIndexOf(id); if (i >= 0) escStack.splice(i, 1); },
    toast: () => {},
  },
  IbkrOrderTicket: {
    mount: () => ({
      applyCanonicalPayload: (p, opts) => { ticketMounted.push({ p, opts }); },
    }),
  },
  fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }),
  setTimeout, clearTimeout,
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-modal.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-hub.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/ai-prompts.js", "utf8"), ctx);

// 1) OrderModal 空闲时，openPreviewFromServer 先静默同步底层票据（不压 Esc），再打开 OrderModal（压 Esc）
ctx.OrderHub.openPreviewFromServer({
  preview_id: "prv_1",
  ai_initiated: true,
  sheet: { side: "BUY", rows: [["标的", "NVDA"]] },
  canonical_payload: { symbol: "NVDA", side: "BUY", qty: 10, limit_price: 135, source: "ai_preview" },
});
assert.strictEqual(ticketMounted.length, 1);
assert.strictEqual(ticketMounted[0].p.symbol, "NVDA");
assert.strictEqual(ctx.OrderModal.isOpen(), true);
assert(!escStack.includes("order-hub-drawer"), "background ticket must NOT push Esc when mirroring behind OrderModal");

// 2) OrderModal 已打开时，第二张 AI 预览不得覆盖底层票据
const ret2 = ctx.OrderHub.openPreviewFromServer({
  preview_id: "prv_2",
  ai_initiated: true,
  sheet: { side: "SELL", rows: [["标的", "AAPL"]] },
  canonical_payload: { symbol: "AAPL", side: "SELL", qty: 5, limit_price: 200, source: "ai_preview" },
});
assert.strictEqual(ret2, false);
assert.strictEqual(ticketMounted.length, 1, "busy modal must NOT overwrite underlying ticket");

// 3) DeskAIPrompts 本机可说筛选隐藏 cloud-only 条目
ctx.DeskAIPrompts.setCatalog({
  categories: [{ id: "all", label: "推荐" }, { id: "acct", label: "账户" }],
  items: [
    { id: "i1", category: "acct", template: "账户净值", action_mode: "send", badge: "0ms", local_tier: "0ms" },
    { id: "i2", category: "acct", template: "暂停引擎", action_mode: "fill", badge: "开关", local_tier: "cloud" },
  ],
});
ctx.DeskAIPrompts.toggle(true);
assert(byId["ai-prompts-panel"].innerHTML.includes("暂停引擎"));
ctx.DeskAIPrompts.handlePanelClick({ closest: sel => sel === "[data-ai-plocal]" ? {} : null });
assert(!byId["ai-prompts-panel"].innerHTML.includes("暂停引擎"));
assert(byId["ai-prompts-panel"].innerHTML.includes("本机0ms"));
console.log("UNIFY_VM_OK");
"""
    proc = subprocess.run([node, "-e", script], env={"STATIC_DIR": str(STATIC)}, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "UNIFY_VM_OK" in proc.stdout


def test_dual_review_p0_p1_hardening(engine, fake):
    """覆盖双盲审 P0/P1 关键加固：draft_id 注入过滤、outside_rth 字符串布尔、非数字 con_id、外币非法汇率、暂停态系统体检与未识别标的不回退。"""
    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, last=135.0, bid=134.9, ask=135.1, close=134.0)])
    app = create_app(engine)
    broker = app.state.ai_broker
    rid, _ = broker.start_run(provider="local:qwen2.5-14b", require_confirm_for_writes=True)

    # B-F1 / C-F1: AI prepare_order_preview 夹带无关 draft_id 时必须被剥离
    res_p = broker.dispatch(
        engine,
        rid,
        "prepare_order_preview",
        {"symbol": "NVDA", "side": "BUY", "qty": 5, "limit_price": 135.0, "draft_id": "d_unrelated_999"},
    )
    assert res_p["ok"] is True
    pub = engine.order_preview_public(res_p["preview_id"])
    assert pub is not None and not pub.get("draft_id")
    assert not (pub.get("canonical_payload") or {}).get("draft_id")

    # B-F2: outside_rth="false" / "0" 必须解析为 False
    r_f1 = engine.order_ticket_preview({"symbol": "NVDA", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 135.0, "outside_rth": "false"})
    assert r_f1["ok"] is True and r_f1["canonical_payload"]["outside_rth"] is False
    r_f2 = engine.order_ticket_preview({"symbol": "NVDA", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 135.0, "outside_rth": "0"})
    assert r_f2["ok"] is True and r_f2["canonical_payload"]["outside_rth"] is False

    # B-F8: 非数字 con_id 返回结构化错误而非抛 500
    r_bad_con = engine.order_ticket_preview({"symbol": "NVDA", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 135.0, "con_id": "abc"})
    assert r_bad_con["ok"] is False

    # B-F5 & R2-P0-NEW-1: 外币非法汇率拦截；USD 传非 1 汇率时与底层 add_bookkeeping_entry 统一强制按 1.0 折算，确保确认卡与入账金额一致
    r_bad_fx = broker.dispatch(
        engine,
        rid,
        "manage_bookkeeping",
        {"op": "add_entry", "kind": "expense", "person_id": "me", "currency": "HKD", "raw_amount": 780, "fx_rate": "未知"},
    )
    assert r_bad_fx["ok"] is False
    r_usd_fx = broker.dispatch(
        engine,
        rid,
        "manage_bookkeeping",
        {"op": "add_entry", "kind": "income", "person_id": "me", "currency": "USD", "raw_amount": 100, "fx_rate": 2},
    )
    assert r_usd_fx["ok"] is True and "$100.00" in r_usd_fx["confirm_card"]["title"]
    r_usd_conf = broker.confirm_proposal(engine, r_usd_fx["proposal_id"])
    assert r_usd_conf["ok"] is True and r_usd_conf["entry"]["amount_usd"] == 100.0

    # B-F7: 确认卡执行重命名不存在报告返回结构化失败而非 500
    c_ren = broker.create_proposal(action="op_report_rename", params={"report_id": 999999, "new_name": "X"}, title="t", detail="d")
    r_ren = broker.confirm_proposal(engine, c_ren["proposal_id"])
    assert r_ren["ok"] is False and r_ren.get("error")

    # B-F12: 引擎暂停时 system_health_and_pacing 真实返回 paused=True
    engine.pause("tester", "127.0.0.1")
    r_sys = ai_tools_core.exec_ai_tool(engine, None, None, rid, "system_health_and_pacing", {}, provider="local")
    assert r_sys["ok"] is True and r_sys["paused"] is True

    # B-F14: 明确说出无法识别的中文标的时不得静默回退到页面 frozen_symbol
    r_unk = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="打开某某未知公司的下单票据",
            context={"page": "stock", "symbol": "AAPL"},
            ai_broker=broker,
        )
    )
    assert r_unk["ok"] is False and r_unk["status"] == "rejected"

    # B-F6: 冻结成交提醒单事务批量更新，制卡后新到成交提醒绝不被误标已读或误清
    base_t = engine.clock.now_utc()
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="EX_N_1",
            ib_order_id=21,
            perm_id=2021,
            symbol="NVDA",
            side="BOT",
            qty=2,
            price=135.0,
            time=base_t - timedelta(seconds=30),
            account="U1***99",
            realized_pnl=0.0,
            currency="USD",
        ),
        now=base_t,
        from_request=False,
    )
    c_read = broker.dispatch(engine, rid, "manage_notices_and_sync", {"op": "mark_read"})
    assert c_read["ok"] is True and c_read["requires_user_click"] is True
    # 制卡后插入一条新成交提醒
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="EX_N_2",
            ib_order_id=22,
            perm_id=2022,
            symbol="AAPL",
            side="BOT",
            qty=3,
            price=228.0,
            time=base_t - timedelta(seconds=20),
            account="U1***99",
            realized_pnl=0.0,
            currency="USD",
        ),
        now=base_t,
        from_request=False,
    )
    r_read = broker.confirm_proposal(engine, c_read["proposal_id"])
    assert r_read["ok"] is True and r_read["updated"] == 1
    notices_map = {str(r["notice_key"]): r for r in engine.store.list_fill_notices()}
    assert notices_map["EX_N_1"]["read_at"] is not None
    assert notices_map["EX_N_2"]["read_at"] is None

    c_clr = broker.dispatch(engine, rid, "manage_notices_and_sync", {"op": "clear_notices"})
    assert c_clr["ok"] is True and c_clr["requires_user_click"] is True
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="EX_N_3",
            ib_order_id=23,
            perm_id=2023,
            symbol="MSFT",
            side="BOT",
            qty=1,
            price=420.0,
            time=base_t - timedelta(seconds=10),
            account="U1***99",
            realized_pnl=0.0,
            currency="USD",
        ),
        now=base_t,
        from_request=False,
    )
    r_clr = broker.confirm_proposal(engine, c_clr["proposal_id"])
    assert r_clr["ok"] is True and r_clr["cleared"] == 2
    remaining_keys = [str(r["notice_key"]) for r in engine.store.list_fill_notices()]
    assert remaining_keys == ["EX_N_3"]
    broker.finish_run(rid)

