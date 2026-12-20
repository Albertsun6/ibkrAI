"""回归测试：AI/Live 下单核对弹窗 7x24 默认时段、跨轮原位改价改量、AI 关闭弹窗与前端防误挂断联动。"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ibkr_engine import ai_ui_catalog, mcp_readonly, voice_local_intent
from ibkr_engine.ai_actions import build_ai_order_preview
from ibkr_engine.clock import FrozenClock
from ibkr_engine.models import Quote
from ibkr_engine.order_preview import supersede_live_run_previews
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")
STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def _seed_crwv(engine, fake, et_dt: datetime) -> None:
    engine.clock = FrozenClock(et_dt.astimezone(timezone.utc))
    fake.set_quotes([Quote(symbol="CRWV", con_id=990001, last=56.19, bid=56.15, ask=56.25, close=56.0, market_data_type=1)])
    engine.start()
    engine._resolve_one_stock = lambda sym: (
        {"symbol": sym, "con_id": 990001, "long_name": "COREWEAVE INC-CL A", "primary_exchange": "NASDAQ", "min_tick": 0.01},
        "",
    )


def test_mcp_schema_exposes_24x7_and_dismiss_preview_without_changing_tool_count():
    assert len(mcp_readonly.TOOLS) == 27
    by_name = {t["name"]: t for t in mcp_readonly.TOOLS}
    prev_props = by_name["prepare_order_preview"]["inputSchema"]["properties"]
    assert "trading_session" in prev_props
    assert prev_props["trading_session"]["enum"] == ["24_7", "extended", "rth"]
    assert "include_early" in prev_props
    assert "默认 DAY" not in prev_props["tif"]["description"]

    draft_props = by_name["manage_draft"]["inputSchema"]["properties"]
    assert "dismiss_preview" in draft_props["op"]["enum"]
    assert "trading_session" in draft_props
    assert "include_early" in draft_props


def test_ai_stk_defaults_24x7_weekend_and_old_gateway_graceful_downgrade(engine, fake):
    # 美东周日 12:51 ET (24/7 周末时段)
    _seed_crwv(engine, fake, datetime(2026, 12, 20, 12, 51, tzinfo=ET))

    res, ev = build_ai_order_preview(
        engine,
        {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10},
        run_id="live-247-1",
    )
    assert res["ok"] is True, res
    # ADR-0035：24/7 周末时段默认自适应为合法的 DAY + include_early=True（不再发出必拒的 GTC+24/7）
    assert res["sheet"]["tif"] == "DAY"
    assert res["sheet"]["outside_rth"] is True
    assert res["sheet"]["include_early"] is True
    assert ev is not None and ev["open_order_preview"]["replace_open"] is False and ev["open_order_preview"]["supersedes_preview_id"] == ""

    # 显式指定仅盘中与 DAY 不被默认覆盖
    res_rth, _ = build_ai_order_preview(
        engine,
        {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10, "tif": "DAY", "trading_session": "rth"},
        run_id="live-247-rth",
    )
    assert res_rth["ok"] is True
    assert res_rth["sheet"]["tif"] == "DAY"
    assert res_rth["sheet"]["outside_rth"] is False
    assert res_rth["sheet"]["include_early"] is False

    # 旧网关 v220 (<228) 未显式指定 tif 时自动降级 DAY 保留 24/7
    engine.api_health.note_handshake(220, ibapi_version="1054.1")
    res_gw220, _ = build_ai_order_preview(
        engine,
        {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10},
        run_id="live-247-gw220",
    )
    assert res_gw220["ok"] is True, res_gw220
    assert res_gw220["sheet"]["tif"] == "DAY"
    assert res_gw220["sheet"]["outside_rth"] is True
    assert res_gw220["sheet"]["include_early"] is True

    # 极旧网关 v188 (<189) 自动关闭 include_early，不误拒
    engine.api_health.note_handshake(188, ibapi_version="1054.1")
    res_gw188, _ = build_ai_order_preview(
        engine,
        {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10},
        run_id="live-247-gw188",
    )
    assert res_gw188["ok"] is True, res_gw188
    assert res_gw188["sheet"]["include_early"] is False


def test_live_cross_turn_supersede_revise_dismiss_and_voice_open_modal_fast_lane(engine, fake):
    _seed_crwv(engine, fake, datetime(2026, 12, 20, 12, 51, tzinfo=ET))
    app = create_app(engine)
    broker = app.state.ai_broker
    rid, _ = broker.start_run(provider="models/gemini-4-live", persistent=True)

    # 1) 第一轮弹窗：10 @ 56.10
    r1 = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10})
    assert r1["ok"] is True
    pid1 = r1["preview_id"]

    # 2) 同一批次并发双发仍被拒绝
    r_dup = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 20, "limit_price": 56.50})
    assert r_dup["ok"] is False

    # 3) 跨轮 Live 新 toolCall 批次通过 _live_replace_run=True 原子替换（先校验，无效参数绝不作废旧预览）
    r_bad = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 0, "limit_price": 56.50, "_live_replace_run": True})
    assert r_bad["ok"] is False
    assert engine.order_preview_public(pid1) is not None, "F6/F10: 新参数校验失败时绝不得作废原有效预览"

    broker.drain_events(rid)
    r2 = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 20, "limit_price": 56.50, "_live_replace_run": True})
    assert r2["ok"] is True and r2["sheet"]["qty"] == 20 and r2["sheet"]["price_zh"] == "56.50"
    assert engine.order_preview_public(pid1) is None
    evs2 = broker.drain_events(rid)
    assert any(e.get("open_order_preview", {}).get("supersedes_preview_id") == pid1 and e.get("open_order_preview", {}).get("replace_open") is True for e in evs2)
    pid2 = r2["preview_id"]

    # 4) manage_draft(op="revise") 非法参数失败不破坏原预览；合法参数原子替换
    r_rev_bad = broker.dispatch(engine, rid, "manage_draft", {"op": "revise", "qty": 0})
    assert r_rev_bad["ok"] is False
    assert engine.order_preview_public(pid2) is not None, "F6: revise 失败后原预览必须继续有效"
    r3 = broker.dispatch(engine, rid, "manage_draft", {"op": "revise", "qty": 30, "limit_price": 57.00})
    assert r3["ok"] is True, r3
    assert engine.order_preview_public(pid2) is None
    assert r3["sheet"]["qty"] == 30 and r3["sheet"]["price_zh"] == "57.00"
    pid3 = r3["preview_id"]

    # F1/F2: 显式过期/未知/手工预览 ID 绝不回退或越权作废
    from ibkr_engine.order_preview import dismiss_all_active_ai_previews

    assert dismiss_all_active_ai_previews(engine, preview_id="unknown_999")[0] == []
    assert engine.order_preview_public(pid3) is not None
    assert engine._order_previews.get_latest_active_ai_preview(pid2) is None
    manual_p = engine.order_ticket_preview({"symbol": "CRWV", "side": "SELL", "qty": 5, "limit_price": 56.10}, ai_initiated=False)
    assert manual_p["ok"] is True
    assert engine._order_previews.get_latest_active_ai_preview(manual_p["preview_id"]) is None

    # F3/F4/F5: 否定句、假设问句、小数数量、排除周末口令均严格安全处理
    ctx_modal = {"page": "stock", "symbol": "CRWV", "order_modal_open": True, "active_preview_id": pid3}
    for bad_utt in ("不要把价格改成100美元", "如果数量改成200股会怎样"):
        v_neg = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance=bad_utt, context=ctx_modal, ai_run_id="voice-neg"))
        assert v_neg.get("status") != "preview_ready", bad_utt
        assert engine.order_preview_public(pid3) is not None
    v_frac = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="数量改成1.6股", context=ctx_modal, ai_run_id="voice-frac"))
    assert v_frac["ok"] is False and "正整数" in v_frac["message"]
    assert engine.order_preview_public(pid3) is not None
    v_nowk = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="改成不含周末", context=ctx_modal, ai_run_id="voice-nowk"))
    assert v_nowk["ok"] is True and v_nowk["sheet"]["outside_rth"] is True and v_nowk["sheet"]["include_early"] is False, v_nowk
    pid3 = v_nowk["preview_id"]

    # 5) 本地语音在弹窗打开时改价改量，不误落入挂单改撤
    v_rev = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="数量改成 15 股，价格改成 56.8",
            context={"page": "stock", "symbol": "CRWV", "order_modal_open": True, "active_preview_id": pid3},
            ai_run_id="voice-rev-1",
        )
    )
    assert v_rev["ok"] is True and v_rev["status"] == "preview_ready", v_rev
    assert v_rev["sheet"]["qty"] == 15 and v_rev["sheet"]["price_zh"] == "56.80"
    assert v_rev["ui_action"]["open_order_preview"]["replace_open"] is True
    assert v_rev["ui_action"]["open_order_preview"]["supersedes_preview_id"] == pid3
    pid4 = v_rev["preview_id"]
    assert engine.order_preview_public(pid3) is None

    # 6) 本地语音「关闭弹窗」立即作废并下发 close_order_preview
    v_cls = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="关闭弹窗",
            context={"page": "stock", "symbol": "CRWV", "order_modal_open": True, "active_preview_id": pid4},
            ai_run_id="voice-cls-1",
        )
    )
    assert v_cls["ok"] is True and v_cls["ui_action"]["close_order_preview"]["dismiss"] is True
    assert engine.order_preview_public(pid4) is None

    # 7) manage_draft(op="dismiss_preview") 无活跃预览时如实返回 ok=False，有活跃预览时作废并下发 close_order_preview
    r_empty = broker.dispatch(engine, rid, "manage_draft", {"op": "dismiss_preview"})
    assert r_empty["ok"] is False and r_empty.get("dismissed_preview") is False
    r4 = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10})
    assert r4["ok"] is True
    broker.drain_events(rid)
    r_dis = broker.dispatch(engine, rid, "manage_draft", {"op": "dismiss_preview"})
    assert r_dis["ok"] is True and r_dis["dismissed_preview"] is True
    evs = broker.drain_events(rid)
    assert any(isinstance(e.get("close_order_preview"), dict) for e in evs)
    assert engine.order_preview_public(r4["preview_id"]) is None

    # 8) 文本对话跨 run_id 通过 set_run_active_preview 原子替换旧预览并回传 supersedes_preview_id
    r_t1 = broker.dispatch(engine, rid, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 10, "limit_price": 56.10})
    assert r_t1["ok"] is True
    rid_text2, _ = broker.start_run(provider="gemini-4")
    broker.set_run_active_preview(rid_text2, r_t1["preview_id"])
    r_t2 = broker.dispatch(engine, rid_text2, "prepare_order_preview", {"symbol": "CRWV", "side": "SELL", "qty": 25, "limit_price": 56.60})
    assert r_t2["ok"] is True and engine.order_preview_public(r_t1["preview_id"]) is None
    evs_t2 = broker.drain_events(rid_text2)
    assert any(e.get("open_order_preview", {}).get("replace_open") is True and e.get("open_order_preview", {}).get("supersedes_preview_id") == r_t1["preview_id"] for e in evs_t2)
    broker.finish_run(rid_text2)

    # 9) 上下文白名单正确输出待核对交易弹窗状态
    bits = ai_ui_catalog.format_extended_context_bits({"order_modal_open": True, "active_preview_id": "prv_abc12345"})
    assert "待核对交易弹窗=打开" in bits


def test_frontend_modal_replace_close_drawer_cleanup_and_live_goodbye_guard_vm():
    node = shutil.which("node")
    assert node, "需要 node 运行前端 vm 回归测试"
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.env.STATIC_DIR;

const byId = {};
const dismissedUrls = [];
const ticketMounted = [];
let ctxPushes = 0;

function makeEl(tag, id) {
  const cls = new Set();
  const el = {
    tagName: tag, id: id || "", dataset: {}, _inner: "", children: [], style: {},
    classList: {
      add: (...a) => a.forEach(x => cls.add(x)),
      remove: (...a) => a.forEach(x => cls.delete(x)),
      contains: x => cls.has(x),
      toggle: (x, f) => (f ? cls.add(x) : cls.delete(x)),
    },
    setAttribute() {}, getAttribute() { return ""; }, hasAttribute() { return false; },
    addEventListener() {}, removeEventListener() {},
    querySelector(sel) {
      if (sel === "[data-order-ticket]" && this._inner.includes("data-order-ticket")) {
        if (!this._tkHost) this._tkHost = makeEl("DIV");
        return this._tkHost;
      }
      return null;
    }, querySelectorAll() { return []; },
    appendChild(c) { if (c.id) byId[c.id] = c; el.children.push(c); return c; },
    get innerHTML() { return this._inner; },
    set innerHTML(v) { this._inner = String(v || ""); },
  };
  if (id) byId[id] = el;
  return el;
}

const recs = {
  prv_1: { ok: true, preview_id: "prv_1", ai_initiated: true, sheet: { symbol: "CRWV", side: "SELL", qty: 10, price_zh: "56.10", tif: "GTC", outside_rth: true, include_early: true, rows: [["数量", "10"], ["价格", "56.10"]] }, canonical_payload: { symbol: "CRWV", side: "SELL", qty: 10, limit_price: 56.10, tif: "GTC", outside_rth: true, include_early: true, source: "ai_preview" } },
  prv_2: { ok: true, preview_id: "prv_2", ai_initiated: true, sheet: { symbol: "CRWV", side: "SELL", qty: 20, price_zh: "56.50", tif: "GTC", outside_rth: true, include_early: true, rows: [["数量", "20"], ["价格", "56.50"]] }, canonical_payload: { symbol: "CRWV", side: "SELL", qty: 20, limit_price: 56.50, tif: "GTC", outside_rth: true, include_early: true, source: "ai_preview" } },
};

const ctx = {
  location: { hash: "#stock/CRWV" },
  document: {
    readyState: "complete",
    body: { appendChild(el) { if (el.id) byId[el.id] = el; return el; }, getAttribute() { return "stock"; } },
    getElementById: id => byId[id] || null,
    querySelector: sel => (sel.includes("#global-order-drawer.on") && byId["global-order-drawer"] && byId["global-order-drawer"].classList.contains("on")) ? byId["global-order-drawer"] : null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener() {},
  },
  DeskCore: {
    esc: v => String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c])),
    pushEsc() {}, popEsc() {}, toast() {},
  },
  IbkrOrderTicket: {
    mount: () => ({ applyCanonicalPayload: (p, opts) => ticketMounted.push({ p, opts }) }),
    destroy() {},
  },
  DeskAI: { onOrderModalStateChange: () => { ctxPushes += 1; } },
  fetch: (url, opts) => {
    const u = String(url || "");
    if (u.includes("/dismiss")) { dismissedUrls.push(u); return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }); }
    const m = u.match(/preview-record\/([^/?]+)/);
    if (m && recs[m[1]]) return Promise.resolve({ ok: true, json: () => Promise.resolve(recs[m[1]]) });
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) });
  },
  setTimeout, clearTimeout, setInterval, clearInterval,
};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
["ai-ui-registry.js", "order-modal.js", "order-hub.js", "ai-order-bridge.js", "ai-live-audio.js"].forEach(f => {
  vm.runInContext(fs.readFileSync(staticDir + "/" + f, "utf8"), ctx);
});

(async () => {
  // 1) 纯视图总线拒绝混入 close_order_preview 的非法载荷
  const badUi = ctx.DeskAIUIRegistry.applyPureUiEvent({ ui_control: { action_id: "global.set_palette", params: { palette: "warm" } }, close_order_preview: { dismiss: true } });
  assert.strictEqual(badUi.ok, false);

  // 2) 通过交易桥打开 prv_1
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ open_order_preview: { preview_id: "prv_1", replace_open: true } });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(ctx.OrderModal.isOpen(), true);
  assert.strictEqual(ctx.OrderModal.activeState().previewId, "prv_1");
  assert.strictEqual(ticketMounted.length, 1);
  assert.strictEqual(ticketMounted[0].p.qty, 10);
  assert.strictEqual(byId["global-order-drawer"].classList.contains("on"), true);

  // 3) 弹窗打开时说「关掉」被防误挂断守卫抑制，但「拜拜」仍放行
  assert.strictEqual(ctx.DeskAILiveAudio.shouldSuppressGoodbyeWhenModalOpen("关掉吧"), true);
  assert.strictEqual(ctx.DeskAILiveAudio.shouldSuppressGoodbyeWhenModalOpen("拜拜"), false);

  // 4) 弹窗打开时通过交易桥下发 prv_2 (携带匹配的 supersedes_preview_id) -> 作废 prv_1 并原位刷新弹窗与底层票据
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ open_order_preview: { preview_id: "prv_2", replace_open: true, supersedes_preview_id: "prv_1" } });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(ctx.OrderModal.isOpen(), true);
  assert.strictEqual(ctx.OrderModal.activeState().previewId, "prv_2");
  assert(dismissedUrls.some(u => u.includes("prv_1/dismiss")), "旧预览 prv_1 必须被作废");
  assert.strictEqual(ticketMounted.length, 2);
  assert.strictEqual(ticketMounted[1].p.qty, 20);
  assert.strictEqual(ticketMounted[1].p.limit_price, 56.5);

  // 4b) F8: 提交忙碌态下 close_order_preview 必须拒绝关闭
  byId["otMask"]._busy = true;
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ close_order_preview: { dismiss: true, close_ticket: true } });
  assert.strictEqual(ctx.OrderModal.isOpen(), true, "提交忙碌态下禁止 AI 关闭弹窗");
  byId["otMask"]._busy = false;

  // 4c) R2-P0-NEW-1: 当前弹窗已切至 prv_2，收到旧预览 prv_1 的关闭事件绝不得误关 prv_2 或发送 prv_2/dismiss
  const disBeforeMismatch = dismissedUrls.length;
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ close_order_preview: { dismiss: true, close_ticket: true, preview_ids: ["prv_1"] } });
  assert.strictEqual(ctx.OrderModal.isOpen(), true, "R2-P0-NEW-1: 不匹配的 preview_ids 绝不得关闭当前弹窗 prv_2");
  assert.strictEqual(ctx.OrderModal.activeState().previewId, "prv_2");
  assert.strictEqual(dismissedUrls.length, disBeforeMismatch, "R2-P0-NEW-1: 不匹配时绝不得向服务端发 prv_2/dismiss");

  // 5) 收到匹配 prv_2 的 close_order_preview -> 弹窗关闭、作废 prv_2、底层自动镜像抽屉同步关闭且不再阻塞导航守卫
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ close_order_preview: { dismiss: true, close_ticket: true, preview_ids: ["prv_2"] } });
  assert.strictEqual(ctx.OrderModal.isOpen(), false);
  assert(dismissedUrls.some(u => u.includes("prv_2/dismiss")), "关闭时须作废 prv_2");
  assert.strictEqual(byId["global-order-drawer"].classList.contains("on"), false, "自动镜像抽屉必须同步收起");
  assert.strictEqual(ctx.DeskAIOrderBridge.tradeNavigationGuard("#orders", {}).blocked, false);
  assert(ctxPushes >= 3, "弹窗打开/替换/关闭应触发上下文同步");

  // 6) F9 & R2-P0-NEW-1: 手工预览弹窗绝不可被 AI replace_open 抢占替换，也绝不可被 AI close_order_preview 误关
  ctx.OrderModal.openPreview({ previewId: "prv_manual", aiInitiated: false, sheet: { symbol: "CRWV", side: "BUY", rows: [] }, payload: { symbol: "CRWV" } });
  assert.strictEqual(ctx.OrderModal.isOpen(), true);
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ open_order_preview: { preview_id: "prv_2", replace_open: true, supersedes_preview_id: "prv_manual" } });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(ctx.OrderModal.activeState().previewId, "prv_manual", "手工预览绝不可被 AI 预览替换");
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ close_order_preview: { dismiss: true, close_ticket: true, preview_ids: ["prv_manual"] } });
  assert.strictEqual(ctx.OrderModal.isOpen(), true, "手工预览绝不可被 AI 关闭事件关闭");
  ctx.OrderModal.close({ dismissPreview: false });

  // 7) F7: 发起打开后立刻收到关闭事件，迟到的 fetch 响应不得重新打开弹窗
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ open_order_preview: { preview_id: "prv_1", replace_open: false } });
  ctx.DeskAIOrderBridge.applyOrderOrDataEvent({ close_order_preview: { dismiss: true, close_ticket: true } });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(ctx.OrderModal.isOpen(), false, "关闭后迟到的预览响应必须被代际号丢弃");
  console.log("AI_MODAL_SYNC_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script], env={"STATIC_DIR": str(STATIC)}, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "AI_MODAL_SYNC_VM_OK" in proc.stdout
