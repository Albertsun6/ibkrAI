"""语音/AI 多轮缺参追问补槽、静默自动重问与云端续聊全链路测试。"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine import voice_local_intent, voice_slot_probing
from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def test_screenshot_regression_missing_qty_probes_instead_of_red_error(engine, fake):
    """回归用户截图：现价/限价/裸开仓缺数量时绝不抛「开仓必须明确指定数量 qty」红字停机，而是多轮追问直至弹预览窗。"""
    fake.set_quotes([Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1, market_data_type=1)])
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    hdrs = {"Origin": "http://testserver", "X-CSRF-Token": csrf}

    # 场景 1：「现价买入英伟达」缺股数 -> 追问股数 -> 答「100股」-> 弹出 OrderModal 预览（零报单 + 1s 驻留锁）
    r1 = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "现价买入英伟达", "context": {"page": "positions", "symbol": ""}, "interactive_probe": True},
        headers=hdrs,
    ).json()
    assert r1["ok"] is True and r1["status"] == "need_clarify", r1
    assert r1["probe_id"].startswith("vp_")
    assert r1["missing_slots"] == ["qty"]
    assert r1["local_only_tts"] is True
    assert "qty" not in r1["reply"] and "绝不代猜" not in r1["reply"]
    assert "多少股" in r1["reply"]

    r2 = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "100股", "context": {"page": "positions", "symbol": ""}, "interactive_probe": True, "probe_id": r1["probe_id"]},
        headers=hdrs,
    ).json()
    assert r2["ok"] is True and r2["status"] == "order_preview", r2
    assert r2["sheet"]["symbol"] == "NVDA"
    assert r2["sheet"]["side"] == "BUY"
    assert float(r2["sheet"]["qty"]) == 100.0
    assert r2["placed_to_broker"] is False
    assert getattr(fake, "placed_orders", []) == []
    # 1s 驻留锁依然生效
    pid = r2["preview_id"]
    rec = client.get(f"/api/order-ticket/preview-record/{pid}").json()
    assert rec["ok"] is True and rec["ai_initiated"] is True
    r_early = client.post(
        "/api/order-ticket/commit",
        json={**rec["canonical_payload"], "preview_id": pid, "confirmed": True},
        headers=hdrs,
    )
    assert r_early.status_code == 409
    assert getattr(fake, "placed_orders", []) == []
    engine.dismiss_order_preview(pid)

    # 场景 2：「买入英伟达」同时缺股数与限价 -> 连续 2 轮补答「50」（裸数字）-> 再答「限价 139」-> 弹预览窗
    m1 = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "买入英伟达", "context": {"page": "positions", "symbol": ""}, "interactive_probe": True},
        headers=hdrs,
    ).json()
    assert m1["ok"] is True and m1["status"] == "need_clarify" and m1["missing_slots"] == ["qty", "limit_price"], m1

    m2 = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "50", "context": {"page": "positions", "symbol": ""}, "interactive_probe": True, "probe_id": m1["probe_id"]},
        headers=hdrs,
    ).json()
    assert m2["ok"] is True and m2["status"] == "need_clarify" and m2["missing_slots"] == ["limit_price"], m2
    assert "50" in m2["reply"] and "限价" in m2["reply"]

    m3 = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "139", "context": {"page": "positions", "symbol": ""}, "interactive_probe": True, "probe_id": m2["probe_id"]},
        headers=hdrs,
    ).json()
    assert m3["ok"] is True and m3["status"] == "order_preview", m3
    assert m3["sheet"]["symbol"] == "NVDA" and float(m3["sheet"]["qty"]) == 50.0
    assert any("139" in " ".join(r) for r in m3["sheet"]["rows"])
    engine.dismiss_order_preview(m3["preview_id"])


def test_probing_all_slot_types_mid_quote_naked_mkt_cancel_and_security(engine, fake, monkeypatch):
    """覆盖缺标的/缺方向/平仓全平/期权多轮/改单缺价/区间测算/中途查价/中途市价软拦截/取消/actor隔离/切标作废/过期只读门禁。"""
    fake.set_quotes(
        [
            Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1, market_data_type=1),
            Quote("TSLA", 76792991, last=250.0, bid=249.8, ask=250.2, market_data_type=3),
        ]
    )
    fake.set_positions([Position("NVDA", 4815747, 100.0, 120.0, sec_type="STK")])
    d701, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="probe-test-701",
            strategy_id="manual",
            rule_id="test",
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=10,
            target_qty=10,
            current_qty=0,
            limit_price=135.0,
            notional_usd=1350.0,
            order_type="LMT",
            tif="DAY",
            reason="test",
        )
    )
    engine.store.transition(d701.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(d701.id, DraftState.SUBMITTED, "submitted", ib_order_id=701)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=701,
            perm_id=9701,
            client_id=engine.cfg.ib_client_id,
            order_ref=d701.id,
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=135.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    # 1) 缺标的 -> 补「英伟达」
    s1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入 10 股限价 139", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert s1["ok"] is True and s1["status"] == "need_clarify" and s1["missing_slots"] == ["symbol"], s1
    s2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=s1["probe_id"]
        )
    )
    assert s2["ok"] is True and s2["status"] == "order_preview" and s2["sheet"]["symbol"] == "NVDA", s2
    engine.dismiss_order_preview(s2["preview_id"])

    # 2) 平仓缺数量 -> 中途查现价不丢草稿 -> 再答「全平」
    c1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="平仓英伟达 限价 141", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert c1["ok"] is True and c1["status"] == "need_clarify" and c1["missing_slots"] == ["close_qty"], c1
    c_q = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="英伟达现价多少", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=c1["probe_id"]
        )
    )
    assert c_q["ok"] is True and c_q["status"] == "need_clarify" and c_q["probe_id"] == c1["probe_id"]
    assert "140.00" in c_q["reply"]
    c2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="全平", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=c1["probe_id"]
        )
    )
    assert c2["ok"] is True and c2["status"] == "order_preview", c2
    engine.dismiss_order_preview(c2["preview_id"])

    # 3) 追问限价时答「市价」软提示不销毁草稿；答「现价」遇延迟盘口(TSLA md_type=3)保留草稿回退追问具体限价；再答「248」出预览
    t1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入 5 股特斯拉", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert t1["ok"] is True and t1["status"] == "need_clarify" and t1["missing_slots"] == ["limit_price"], t1
    t_mkt = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="市价", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=t1["probe_id"]
        )
    )
    assert t_mkt["ok"] is True and t_mkt["status"] == "need_clarify" and "不支持无保护市价单" in t_mkt["reply"]
    t_bbo = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="现价", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=t1["probe_id"]
        )
    )
    assert t_bbo["ok"] is True and t_bbo["status"] == "need_clarify" and "具体限价" in t_bbo["reply"]
    t_ok = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="248", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=t1["probe_id"]
        )
    )
    assert t_ok["ok"] is True and t_ok["status"] == "order_preview" and t_ok["sheet"]["symbol"] == "TSLA", t_ok
    engine.dismiss_order_preview(t_ok["preview_id"])

    # 4) 改单缺新限价 -> 补「138」-> action_preview
    a1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="把 701 号单改价", context={"page": "orders", "symbol": ""}, interactive_probe=True
        )
    )
    assert a1["ok"] is True and a1["status"] == "need_clarify" and a1["missing_slots"] == ["new_limit_price"], a1
    a2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="138", context={"page": "orders", "symbol": ""}, interactive_probe=True, probe_id=a1["probe_id"]
        )
    )
    assert a2["ok"] is True and a2["status"] == "action_preview" and a2["preview_id"].startswith("apv_"), a2
    engine.dismiss_order_action_preview(a2["preview_id"], actor="test")

    # 5) 单腿期权多轮补齐到期日/行权价/张数/限价
    monkeypatch.setattr(
        fake,
        "resolve_option_contract",
        lambda sym, exp, strike, right, con_id=0: {
            "ok": True,
            "contract": {
                "con_id": 889900,
                "local_symbol": f"{sym} {exp} {strike:g}{right}",
                "trading_class": sym,
                "multiplier": 100,
                "min_tick": 0.01,
                "penny_pilot": True,
                "market_rule_ids": [],
            },
        },
        raising=False,
    )
    o1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入英伟达看涨期权", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert o1["ok"] is True and o1["status"] == "need_clarify"
    assert set(["expiry", "strike", "qty", "limit_price"]).issubset(set(o1["missing_slots"]))
    o2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="20261218 行权价 140", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=o1["probe_id"]
        )
    )
    assert o2["ok"] is True and o2["status"] == "need_clarify" and o2["missing_slots"] == ["qty", "limit_price"], o2
    o3 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="2张 限价 3.5", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=o2["probe_id"]
        )
    )
    assert o3["ok"] is True and o3["status"] == "order_preview" and o3["sheet"]["sec_type"] == "OPT", o3
    engine.dismiss_order_preview(o3["preview_id"])

    # 6) 跨 actor 隔离 + 取消 + 隐式标的切换作废 + 过期 probe_id 在 read_only=True 下严格拦截
    sec1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="现价买入", context={"page": "stock", "symbol": "NVDA"}, interactive_probe=True, actor="alice"
        )
    )
    assert sec1["ok"] is True and sec1["status"] == "need_clarify"
    # bob 不能劫持 alice 的 probe_id
    bob_try = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="100股", context={"page": "stock", "symbol": "NVDA"}, read_only=True, interactive_probe=True, probe_id=sec1["probe_id"], actor="bob"
        )
    )
    assert bob_try["ok"] is False and bob_try["status"] == "rejected"
    # alice 切换标的 -> 隐式草稿自动作废
    sw = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="100股", context={"page": "stock", "symbol": "TSLA"}, interactive_probe=True, probe_id=sec1["probe_id"], actor="alice"
        )
    )
    assert sw["ok"] is False and sw["status"] == "rejected" and "切换" in sw["message"]

    # 取消草稿
    can1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True, actor="alice"
        )
    )
    can2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="算了", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=can1["probe_id"], actor="alice"
        )
    )
    assert can2["ok"] is False and can2["status"] == "probe_cancelled" and can2["probe_cleared"] is True

    # TTL 过期后 read_only=True 严禁放行交易
    exp1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True, actor="alice"
        )
    )
    store = voice_slot_probing.get_probe_store(engine)
    store._drafts[exp1["probe_id"]].updated_mono -= 120.0
    exp2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="100股 限价 139", context={"page": "positions", "symbol": ""}, read_only=True, interactive_probe=True, probe_id=exp1["probe_id"], actor="alice"
        )
    )
    assert exp2["ok"] is False and exp2["status"] == "rejected" and "超时" in exp2["message"]
    assert getattr(fake, "placed_orders", []) == []


def test_frontend_continuous_probing_silence_retry_and_cloud_followup_node_vm():
    """Node VM 真实验证 ai-chat.js + ai-wake.js 缺参追问气泡、多轮补槽、静默重问 1 次与云端续聊。"""
    node = shutil.which("node")
    assert node

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function makeClassList(initial) {
  const s = new Set(initial || []);
  return {
    add: (...c) => c.forEach(x => s.add(x)),
    remove: (...c) => c.forEach(x => s.delete(x)),
    toggle: (c, on) => { const n = on == null ? !s.has(c) : !!on; if (n) s.add(c); else s.delete(c); return n; },
    contains: c => s.has(c),
  };
}
function makeEl(tag, id) {
  const el = {
    tagName: tag || "DIV", id: id || "", hidden: false, textContent: "", innerHTML: "", value: "", checked: false,
    style: {}, classList: makeClassList(), _attrs: {}, _listeners: {}, children: [], parentNode: null,
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return this._attrs[k] || ""; },
    addEventListener(ev, fn) { (this._listeners[ev] = this._listeners[ev] || []).push(fn); },
    removeEventListener() {},
    dispatch(ev, arg) { (this._listeners[ev] || []).forEach(fn => fn(arg || { preventDefault(){}, stopPropagation(){}, target: el })); },
    appendChild(c) { c.parentNode = el; if (c && c.id) byId[c.id] = c; this.children.push(c); return c; },
    insertBefore(c) { return this.appendChild(c); },
    firstChild: null,
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentNode = null; },
    querySelector(sel) {
      if (sel === ".ai-status") return el._st || (el._st = makeEl("DIV"));
      if (sel === ".ai-bub") return el._bub || (el._bub = makeEl("DIV"));
      if (sel === ".ai-cards") return el._cards || (el._cards = makeEl("DIV"));
      if (sel === ".ai-tools") return el._tools || (el._tools = makeEl("DIV"));
      if (sel === "[data-ai-speak]") return el._spk || (el._spk = makeEl("BUTTON"));
      return null;
    },
    querySelectorAll() { return []; },
    focus() {},
    getBoundingClientRect() { return { left: 100, top: 100, width: 54, height: 54 }; },
  };
  return el;
}

const byId = {};
["ai-wake-slot", "ai-composer-shell", "ai-mask", "ai-sheet", "ai-log", "ai-q", "ai-send", "otMask", "ai-dock"].forEach(id => {
  byId[id] = makeEl("DIV", id);
});
byId["ai-q"] = makeEl("TEXTAREA", "ai-q");
byId["ai-mask"].hidden = true;

const doc = {
  readyState: "complete",
  hidden: false,
  body: makeEl("BODY", "body"),
  documentElement: { clientWidth: 1280, clientHeight: 800 },
  getElementById(id) { return byId[id] || null; },
  querySelector(sel) {
    if (sel === 'meta[name="ibkr-csrf"]') return { getAttribute: () => "tok1", setAttribute() {} };
    return null;
  },
  querySelectorAll() { return []; },
  createElement(tag) {
    const e = makeEl(tag.toUpperCase());
    Object.defineProperty(e, "innerHTML", {
      get() { return e._ih || ""; },
      set(v) {
        e._ih = String(v);
        const re = /id="([^"]+)"/g;
        let m;
        while ((m = re.exec(e._ih)) !== null) {
          if (!byId[m[1]]) byId[m[1]] = makeEl("DIV", m[1]);
        }
      },
    });
    return e;
  },
  addEventListener() {},
  removeEventListener() {},
};

const ttsSpoken = [];
let dispatchLog = [];
let nextAsrText = "";
let nextDispatchReply = null;
let fakeLiveOn = false;

const win = {
  location: { hostname: "127.0.0.1", protocol: "http:", host: "127.0.0.1:8787", hash: "#positions" },
  innerWidth: 1280, innerHeight: 800,
  localStorage: { _m: {}, getItem(k){ return this._m[k] || null; }, setItem(k,v){ this._m[k] = String(v); } },
  document: doc,
  navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop(){} }] }) } },
  DeskCore: { esc: s => String(s == null ? "" : s), csrfToken: () => "tok1" },
  DeskAITts: {
    isPlaying: () => false,
    isAutoEnabled: () => false,
    unlockAudio() {},
    stop() {},
    speak(txt, opts) {
      ttsSpoken.push({ txt, provider: opts && opts.provider, bypassAiAuto: !!(opts && opts.bypassAiAuto) });
      if (opts && opts.onDone) opts.onDone();
    },
  },
  AbortController: global.AbortController,
  FormData: function () { this.append = () => {}; },
  Blob: function () {},
  URL: { createObjectURL: () => "blob:1", revokeObjectURL() {} },
  WebSocket: function () {
    this.readyState = 1;
    this.sent = [];
    this.send = m => this.sent.push(m);
    this.close = () => { this.readyState = 3; };
  },
  AudioContext: function () {
    this.state = "running";
    this.sampleRate = 16000;
    this.destination = {};
    this.audioWorklet = { addModule: () => Promise.resolve() };
    this.createMediaStreamSource = () => ({ connect() {}, disconnect() {} });
    this.createGain = () => ({ gain: { value: 0 }, connect() {}, disconnect() {} });
    this.close = () => Promise.resolve();
  },
  AudioWorkletNode: function () {
    this.port = { onmessage: null };
    this.connect = () => {};
    this.disconnect = () => {};
  },
  addEventListener() {},
  removeEventListener() {},
  setTimeout, clearTimeout, setInterval, clearInterval,
  fetch(url, init) {
    const u = String(url);
    if (u.includes("wake-config")) {
      if (init && init.method === "PUT") {
        const body = JSON.parse(init.body || "{}");
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: Object.assign({ keyword: "旺财旺财", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: true, auto_start: false }, body) }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { keyword: "旺财旺财", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: true, auto_start: false }, kws_status: { ready: true } }) });
    }
    if (u.includes("wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_1" }) });
    if (u.includes("local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: nextAsrText }) });
    if (u.includes("local-dispatch")) {
      const body = JSON.parse((init && init.body) || "{}");
      dispatchLog.push(body);
      const out = typeof nextDispatchReply === "function" ? nextDispatchReply(body) : nextDispatchReply;
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(out) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
};
win.window = win;
win.globalThis = win;
const origSendVoice = null;

const ctx = vm.createContext({
  window: win, document: doc, location: win.location, navigator: win.navigator, localStorage: win.localStorage,
  fetch: win.fetch, setTimeout, clearTimeout, setInterval, clearInterval,
  Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: win.Blob, FormData: win.FormData,
  AbortController: global.AbortController, URL: win.URL, console,
});

vm.runInContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-chat.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-wake-audio.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-wake-ui.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-wake.js", "utf8"), ctx);

(async () => {
  const W = win.DeskAIWake;
  const C = win.DeskAI;
  await W.init({ autoStart: false });
  await W.start();
  W.enterPetMode("", 0);

  // 1) 截图原景：第 1 轮「现价买入英伟达」-> need_clarify -> 小金气泡 .is-probe（非 .is-err）且本地 TTS 开口追问，进入 followup 不停机
  nextAsrText = "现价买入英伟达";
  nextDispatchReply = {
    ok: true, tier: "tier0", status: "need_clarify", probe_id: "vp_1", missing_slots: ["qty"],
    local_only_tts: true, reply: "已识别按现价买入 NVDA，请问买入多少股？", panel_action: {},
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "followup", "缺参追问必须进入免唤醒 followup，绝不停回 standby");
  assert.strictEqual(W.getActiveProbeId(), "vp_1");
  assert.strictEqual(C.getPendingVoiceProbeId(), "vp_1");
  assert.strictEqual(byId["ai-wake-pet-bub"].classList.contains("is-probe"), true, "追问气泡应为品牌态 is-probe");
  assert.strictEqual(byId["ai-wake-pet-bub"].classList.contains("is-err"), false, "追问气泡绝不能标红 is-err");
  assert(ttsSpoken.some(t => t.txt.includes("多少股") && t.provider === "local-fast" && t.bypassAiAuto), "追问必须经本机离线语音开口播报");

  // 2) 静默超时第 1 次 -> 自动轻声重问「还在听，…」并保持 followup 与 probe_id；连续第 2 次才清空回 standby
  const spokenBeforeRetry = ttsSpoken.length;
  W._triggerTestProbeSilenceTimeout();
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "followup", "首次静默重问后必须继续保持 followup 聆听");
  assert.strictEqual(W.getActiveProbeId(), "vp_1");
  assert(ttsSpoken.length > spokenBeforeRetry && ttsSpoken[ttsSpoken.length - 1].txt.includes("还在听"), "首次静默必须播报重问");

  // 3) 用户趁第 2 轮聆听补答「100股」（含数量词）不被 isTradeUtteranceBlockedInFollowup 误杀，且成功带 probe_id 完成弹窗回 standby
  nextAsrText = "100股";
  nextDispatchReply = (body) => {
    assert.strictEqual(body.probe_id, "vp_1", "续轮必须回传 probe_id");
    assert.strictEqual(body.read_only, false, "活跃追问补槽时不得强加 read_only=true");
    return {
      ok: true, tier: "tier0", status: "order_preview", probe_cleared: true, preview_id: "pv_9", preview_ref: "pv_9",
      reply: "已生成预览", panel_action: { open_order_preview: { preview_id: "pv_9" } },
    };
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, true);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "standby", "弹出 OrderModal 预览后回 standby");
  assert.strictEqual(W.getActiveProbeId(), "");
  assert.strictEqual(C.getPendingVoiceProbeId(), "");

  // 4) 连续 2 次静默超时 -> 清空草稿回 standby
  nextAsrText = "买入英伟达";
  nextDispatchReply = {
    ok: true, tier: "tier0", status: "need_clarify", probe_id: "vp_2", missing_slots: ["qty", "limit_price"],
    local_only_tts: true, reply: "已识别买入 NVDA，请问多少股，限价多少？", panel_action: {},
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getActiveProbeId(), "vp_2");
  W._triggerTestProbeSilenceTimeout();
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "followup");
  W._triggerTestProbeSilenceTimeout();
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "standby", "连续第 2 次静默无应答必须清空草稿回 standby");
  assert.strictEqual(W.getActiveProbeId(), "");

  // 5) 普通本地只读查价后的空闲 followup 窗，依然拦截无唤醒直接新开单（ADR-0023 B-F1 零退化）
  nextAsrText = "看看英伟达";
  nextDispatchReply = { ok: true, tier: "tier0", status: "answered", local_only_tts: true, reply: "NVDA 140", panel_action: {} };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "followup");
  const dispCountBefore = dispatchLog.length;
  nextAsrText = "限价 135 买入 100 股 NVDA";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, true);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(dispatchLog.length, dispCountBefore, "普通只读空闲追问窗绝不能放行无唤醒新开单");

  // 6) 文字输入框在 pendingVoiceProbeId 激活时直接打「100」也能路由到 local-dispatch 补槽
  nextDispatchReply = {
    ok: true, tier: "tier0", status: "need_clarify", probe_id: "vp_txt", missing_slots: ["qty"],
    local_only_tts: true, reply: "请问买入多少股？", panel_action: {},
  };
  C.sendVoiceCommand("现价买入英伟达", { page: "positions", symbol: "" }, {
    interactiveProbe: true,
    onTurnDone() {},
  });
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(C.getPendingVoiceProbeId(), "vp_txt");
  const cntTxt = dispatchLog.length;
  nextDispatchReply = { ok: true, tier: "tier0", status: "order_preview", probe_cleared: true, reply: "已生成预览", panel_action: {} };
  C.sendPrompt("100", false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(dispatchLog.length, cntTxt + 1);
  assert.strictEqual(dispatchLog[dispatchLog.length - 1].probe_id, "vp_txt");
  assert.strictEqual(C.getPendingVoiceProbeId(), "");

  // 7) 一事一毕闭环：关闭连续追问后（v2 默认），云端回答完结立回 standby（不再自动开启续聊录音），面板保持折叠
  await W.saveConfig({ followup_enabled: false });
  const origSendVoice = C.sendVoiceCommand;
  let sawQuietCloud = false;
  C.sendVoiceCommand = (txt, c, o) => {
    sawQuietCloud = !!(o && o.quietLocal);
    o.onTurnDone({ ok: true, hasModal: false, escalatedCloud: true, reply: "业绩超预期，净利润同比增长。" });
  };
  nextAsrText = "英伟达财报怎么看";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(sawQuietCloud, true, "气泡态升级云端必须透传 quietLocal");
  assert.strictEqual(W.getState(), "standby", "一事一毕默认模式下云端答完必须立回 standby");
  C.sendVoiceCommand = origSendVoice;

  W.stop();
  console.log("NODE_VM_PROBING_OK");
  process.exit(0);
})().catch(err => { console.error(err); process.exit(1); });
"""
    res = subprocess.run(
        [node, "-e", script],
        env={"STATIC_DIR": str(STATIC)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, f"stdout={res.stdout}\nstderr={res.stderr}"
    assert "NODE_VM_PROBING_OK" in res.stdout


def test_triad_review_f1_to_f10_regressions(engine, fake, monkeypatch):
    """专项回归测试：覆盖三方评审 Round 1 检出的全部 F1–F10 安全与状态机边界。"""
    fake.set_quotes(
        [
            Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1, market_data_type=1),
            Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1),
            Quote("TSLA", 76792991, last=250.0, bid=249.8, ask=250.2, market_data_type=3),
        ]
    )
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    client = TestClient(create_app(engine))

    # F1: 缺限价时答「按卖一价」绝不把「一」写成 limit_price=1，必须走实时 ask=140.10
    f1_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="卖出 10 股英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert f1_1["ok"] is True and f1_1["missing_slots"] == ["limit_price"]
    f1_2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="按卖一价", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f1_1["probe_id"]
        )
    )
    assert f1_2["ok"] is True and f1_2["status"] == "order_preview", f1_2
    assert any("140.10" in " ".join(r) for r in f1_2["sheet"]["rows"]), f1_2["sheet"]["rows"]
    rec_f1 = client.get(f"/api/order-ticket/preview-record/{f1_2['preview_id']}").json()
    assert rec_f1["ok"] is True and abs(float(rec_f1["canonical_payload"]["limit_price"]) - 140.1) < 1e-6, rec_f1
    engine.dismiss_order_preview(f1_2["preview_id"])

    # F2: 续轮犹豫二选一「5股还是10股」与疑问「5股可以吗？」绝不合并生成预览
    f2_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="限价 139 买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    for bad_reply in ("5股还是10股", "5股可以吗？", "买5股然后再卖10股"):
        r_bad = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=bad_reply, context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f2_1["probe_id"]
            )
        )
        assert r_bad["status"] == "need_clarify" and not r_bad.get("preview_id"), (bad_reply, r_bad)
    voice_slot_probing.get_probe_store(engine).delete(f2_1["probe_id"])

    # F3: 条件单「英伟达涨超5%买入，限价139」+「10股」必须完整保留 conditions，与单轮结果一致
    f3_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="英伟达涨超5%买入，限价139", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    assert f3_1["ok"] is True and f3_1["status"] == "need_clarify" and f3_1["missing_slots"] == ["qty"], f3_1
    f3_2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="10股", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f3_1["probe_id"]
        )
    )
    assert f3_2["ok"] is True and f3_2["status"] == "order_preview", f3_2
    rec_f3 = client.get(f"/api/order-ticket/preview-record/{f3_2['preview_id']}").json()
    assert rec_f3["ok"] is True and rec_f3["canonical_payload"].get("conditions"), rec_f3
    assert rec_f3["canonical_payload"]["conditions"][0]["k"] == "pct"
    assert float(rec_f3["canonical_payload"]["conditions"][0]["v"]) == 5.0
    engine.dismiss_order_preview(f3_2["preview_id"])

    # F4: Tier-1 模型返回冲突标的(TSLA vs 原话NVDA)与虚构数量时，interactive_probe=True 也必须严格 rejected
    async def _fake_hallucinated_llm(utterance, *, frozen_ctx, timeout_sec=5.0):
        return {
            "ok": True,
            "data": {
                "intent_kind": "order_create",
                "symbol": "TSLA",
                "sec_type": "STK",
                "side": "BUY",
                "intent": "open",
                "qty": 999,
                "order_type": "LMT",
                "limit_price": 139.0,
                "use_realtime_bbo": False,
                "stop_price": None,
                "take_profit_price": None,
                "stop_loss_price": None,
                "stop_loss_limit": None,
                "expiry": "",
                "strike": None,
                "right": "",
                "ib_order_id": None,
                "op": "",
                "new_limit_price": None,
                "low_price": None,
                "high_price": None,
                "query_tool": "",
                "page": "",
                "watchlist_op": "",
                "reason": "",
            },
        }

    with monkeypatch.context() as mp:
        mp.setattr(voice_local_intent, "parse_voice_order", lambda *a, **kw: {"ok": False, "partial": {}, "message": "x"})
        mp.setattr(voice_local_intent, "extract_initial_partial_draft", lambda *a, **kw: None)
        mp.setattr(voice_local_intent, "_call_local_intent_llm", _fake_hallucinated_llm)
        f4 = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance="帮我买一点英伟达，限价139", context={"page": "positions", "symbol": ""}, interactive_probe=True
            )
        )
        assert f4["ok"] is False and f4["status"] == "rejected" and "不匹配" in f4["message"], f4

    # F6: read_only=False 下过期或已消费 probe_id 必须直接 rejected，严禁按首轮新单执行
    f6_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    voice_slot_probing.get_probe_store(engine).delete(f6_1["probe_id"])
    f6_2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="限价 139 买入 10 股英伟达",
            context={"page": "positions", "symbol": ""},
            read_only=False,
            interactive_probe=True,
            probe_id=f6_1["probe_id"],
        )
    )
    assert f6_2["ok"] is False and f6_2["status"] == "rejected" and f6_2.get("probe_cleared") is True, f6_2

    # F7: 续轮 await 本地模型期间并发取消草稿 -> 返回后绝不合并生成幽灵预览
    f7_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="限价 139 买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )

    async def _run_concurrent_cancel():
        ev_enter = asyncio.Event()
        ev_release = asyncio.Event()

        async def _slow_llm(utterance, *, frozen_ctx, timeout_sec=5.0):
            ev_enter.set()
            await ev_release.wait()
            return {"ok": True, "data": {"qty": 10}}

        with monkeypatch.context() as mp:
            mp.setattr(voice_local_intent, "local_intent_status", lambda **kw: {"ready": True})
            mp.setattr(voice_local_intent, "_call_local_intent_llm", _slow_llm)
            t_fill = asyncio.create_task(
                voice_local_intent.dispatch_local_fixed_intent(
                    engine, utterance="来点吧", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f7_1["probe_id"]
                )
            )
            await ev_enter.wait()
            res_cancel = await voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance="算了", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f7_1["probe_id"]
            )
            assert res_cancel["status"] == "probe_cancelled"
            ev_release.set()
            res_stale = await t_fill
            assert res_stale["ok"] is False and res_stale["status"] == "rejected" and not res_stale.get("preview_id"), res_stale

    asyncio.run(_run_concurrent_cancel())

    # F8: 已有 NVDA 草稿时用户答「改成苹果，买5股」-> 标的冲突拦截，绝不生成 NVDA 5 股预览
    f8_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="限价 139 买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    f8_2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="改成苹果，买5股", context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f8_1["probe_id"]
        )
    )
    assert f8_2["status"] == "need_clarify" and not f8_2.get("preview_id") and "AAPL" in f8_2["reply"], f8_2
    voice_slot_probing.get_probe_store(engine).delete(f8_1["probe_id"])

    # F9: 310 个连续 9（float 溢出为 inf）绝不抛 OverflowError
    f9_1 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="限价 139 买入英伟达", context={"page": "positions", "symbol": ""}, interactive_probe=True
        )
    )
    f9_2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="9" * 310, context={"page": "positions", "symbol": ""}, interactive_probe=True, probe_id=f9_1["probe_id"]
        )
    )
    assert f9_2["ok"] is True and f9_2["status"] == "need_clarify" and not f9_2.get("preview_id"), f9_2
    voice_slot_probing.get_probe_store(engine).delete(f9_1["probe_id"])

    # F5 & F10 前端 Node VM 回归：
    # F5: Auto 路由落到 local/tier0 完成只读回答时 escalatedCloud 必须为 false
    # F10: 云端追问下回答单字「5」（后端返回 too_short=true）必须成功转发到 /api/ai/stream
    node = shutil.which("node")
    assert node
    vm_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function makeClassList() {
  const s = new Set();
  return { add(...c){c.forEach(x=>s.add(x));}, remove(...c){c.forEach(x=>s.delete(x));}, toggle(c,on){const n=on==null?!s.has(c):!!on; if(n)s.add(c);else s.delete(c); return n;}, contains:c=>s.has(c) };
}
function makeEl(id) {
  return {
    id: id || "", tagName: "DIV", hidden: false, textContent: "", innerHTML: "", value: "", style: {},
    classList: makeClassList(), children: [], parentNode: null,
    setAttribute(){}, getAttribute(){ return ""; }, addEventListener(){}, removeEventListener(){},
    appendChild(c){ c.parentNode = this; this.children.push(c); return c; },
    removeChild(c){ const i = this.children.indexOf(c); if(i>=0) this.children.splice(i,1); c.parentNode = null; },
    querySelector(sel){
      if (sel === ".ai-status") return this._st || (this._st = makeEl());
      if (sel === ".ai-bub") return this._bub || (this._bub = makeEl());
      if (sel === ".ai-cards") return this._cards || (this._cards = makeEl());
      if (sel === ".ai-tools") return this._tools || (this._tools = makeEl());
      if (sel === "[data-ai-speak]") return this._spk || (this._spk = makeEl());
      return null;
    },
    querySelectorAll(){ return []; },
  };
}
const byId = { "ai-log": makeEl("ai-log"), "ai-q": makeEl("ai-q"), "ai-mask": makeEl("ai-mask"), "ai-sheet": makeEl("ai-sheet") };
const doc = {
  readyState: "complete", body: makeEl("body"),
  getElementById: id => byId[id] || null,
  querySelector: sel => sel === 'meta[name="ibkr-csrf"]' ? { getAttribute: () => "tok1", setAttribute(){} } : null,
  querySelectorAll: () => [],
  createElement: () => makeEl(),
  addEventListener(){},
};
function makeSseResp(events) {
  const payload = events.map(e => "data: " + JSON.stringify(e) + "\n\n").join("");
  let sent = false;
  return {
    ok: true, status: 200,
    body: {
      getReader() {
        return {
          read() {
            if (sent) return Promise.resolve({ done: true, value: undefined });
            sent = true;
            return Promise.resolve({ done: false, value: new TextEncoder().encode(payload) });
          },
        };
      },
    },
  };
}

let streamPrompts = [];
let nextStreamTarget = "local";
const win = {
  location: { hostname: "127.0.0.1", hash: "#positions" },
  localStorage: { _m: { "desk.aiProvider": "auto", "desk.aiProvDefaultV2": "1" }, getItem(k){ return this._m[k] || null; }, setItem(k,v){ this._m[k]=String(v); } },
  document: doc,
  DeskCore: { esc: s => String(s == null ? "" : s) },
  DeskAITts: { isAutoEnabled: () => false, stop(){}, unlockAudio(){} },
  AbortController: global.AbortController,
  addEventListener(){},
  fetch(url, init) {
    const u = String(url);
    if (u.includes("/api/voice-order/local-dispatch")) {
      const b = JSON.parse((init && init.body) || "{}");
      assert.strictEqual(b.interactive_probe, false, "cloudFollowup 下 local-dispatch 不得劫持为本地缺参草稿");
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({ ok: false, tier: "safety", status: "rejected", too_short: true, message: "语音指令过短" }),
      });
    }
    if (u.includes("/api/ai/stream")) {
      const b = JSON.parse((init && init.body) || "{}");
      streamPrompts.push(b.prompt);
      return Promise.resolve(makeSseResp([
        { type: "route", target: nextStreamTarget, reason: "test" },
        { type: "message", text: "好的" },
        { type: "done" },
      ]));
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
};
win.window = win;
const ctx = vm.createContext({
  window: win, document: doc, location: win.location, localStorage: win.localStorage,
  fetch: win.fetch, TextDecoder, TextEncoder, AbortController: global.AbortController, setTimeout, clearTimeout, console,
});
vm.runInContext(fs.readFileSync(process.env.STATIC_DIR + "/ai-chat.js", "utf8"), ctx);

(async () => {
  // F5: Auto 路由落到 local -> escalatedCloud 必须为 false
  nextStreamTarget = "local";
  let outLocal = null;
  win.DeskAI.sendPrompt("看看账户概览", true, { bypassLocalFast: true, onTurnDone: o => { outLocal = o; } });
  await new Promise(r => setTimeout(r, 40));
  assert(outLocal && outLocal.ok === true && outLocal.escalatedCloud === false, "Auto 路由落到本地模型时 escalatedCloud 必须为 false");

  // F10: cloudFollowup 下回答单字「5」-> too_short 必须转发到云端 /api/ai/stream
  nextStreamTarget = "gemini";
  let outCloud = null;
  win.DeskAI.sendVoiceCommand("5", { page: "positions", symbol: "NVDA" }, {
    cloudFollowup: true, allowCloudEscalate: true, readOnly: false,
    onTurnDone: o => { outCloud = o; },
  });
  await new Promise(r => setTimeout(r, 50));
  assert(streamPrompts.includes("5"), "云端追问下的单字答复 5 必须送达云端流");
  assert(outCloud && outCloud.ok === true && outCloud.escalatedCloud === true, "云端完成回复后 escalatedCloud 应为 true");
  console.log("F5_F10_VM_OK");
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
"""
    vm_res = subprocess.run(
        [node, "-e", vm_script],
        env={"STATIC_DIR": str(STATIC)},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert vm_res.returncode == 0, f"stdout={vm_res.stdout}\nstderr={vm_res.stderr}"
    assert "F5_F10_VM_OK" in vm_res.stdout
    assert getattr(fake, "placed_orders", []) == []
