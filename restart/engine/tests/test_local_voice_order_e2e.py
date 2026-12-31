"""本机回环语音下单全链路测试（18081 STT / Tier0-1-2 漏斗 / 安全门 / 1s 驻留 / Node VM 前端交互）。"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import local_stt, voice_local_intent
from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedOrder, OrderIntent, Position, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app


class _MockGateway:
    def __init__(self) -> None:
        self.placed: list[dict] = []
        self.cancelled: list[int] = []
        self.what_if_result = None
        self._next_id = 82000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self) -> int:
        oid = self._next_id
        self._next_id += 1
        return oid

    def _place(self, order_id, contract, order) -> None:
        self.placed.append({"order_id": int(order_id), "contract": contract, "order": order})

    def _cancel(self, order_id) -> None:
        self.cancelled.append(int(order_id))

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def _fake_wav(size: int = 256) -> bytes:
    body = b"\x00" * max(0, size - 12)
    return b"RIFF\x00\x00\x00\x00WAVE" + body


def test_local_stt_loopback_validation_hotwords_and_fail_closed(engine, fake, monkeypatch):
    fake.set_positions([Position("AAPL", 265598, qty=10, avg_cost=180.0, market_price=190.0)])
    engine.start()

    # 1) 热词仅含 Ticker，不含方向词
    words = local_stt.build_ticker_hotwords(engine)
    assert "AAPL" in words
    assert not any(w in words for w in ("BUY", "SELL", "买入", "卖出"))

    # 2) 音频体积与魔数校验
    with pytest.raises(ValueError, match="过短"):
        local_stt.validate_audio_bytes(b"abc", "audio/wav")
    with pytest.raises(ValueError, match="2MB"):
        local_stt.validate_audio_bytes(_fake_wav(local_stt.MAX_LOCAL_AUDIO_BYTES + 16), "audio/wav")
    with pytest.raises(ValueError, match="格式"):
        local_stt.validate_audio_bytes(b"NOT_A_REAL_AUDIO_HEADER_" * 10, "audio/wav")
    mime, ext = local_stt.validate_audio_bytes(_fake_wav(256), "audio/wav")
    assert mime == "audio/wav" and ext == "wav"

    # 3) 禁止非回环 STT 地址
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_STT_URL", "http://198.51.100.2:18081")
    bad = asyncio.run(local_stt.transcribe_local_audio(_fake_wav(), content_type="audio/wav", engine=engine))
    assert bad["ok"] is False and "回环" in bad["error"]

    # 4) 回环 18081 成功转写与失败不回退云端（CI 无本机 key 文件时显式注入测试密钥）
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_STT_URL", "http://127.0.0.1:18081")
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY_FILE", raising=False)
    monkeypatch.setenv("IBKR_LOCAL_AI_HOME", "/tmp/ibkr_test_nonexistent_local_ai_home")
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_AI_KEY", "test-ci-local-ai-key")

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            self.kwargs = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            assert url == "http://127.0.0.1:18081/v1/audio/transcriptions"
            assert "Vocabulary:" in kwargs["data"]["context"]
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"ok": True, "text": "买入十股苹果，限价190", "language": "Chinese", "latency_ms": 110},
            )

    monkeypatch.setattr(local_stt.httpx, "AsyncClient", _MockAsyncClient)
    ok_res = asyncio.run(local_stt.transcribe_local_audio(_fake_wav(), content_type="audio/wav", engine=engine))
    assert ok_res["ok"] is True and ok_res["text"] == "买入十股苹果，限价190"

    class _OfflineClient(_MockAsyncClient):
        async def post(self, url, **kwargs):
            raise RuntimeError("conn refused")

    monkeypatch.setattr(local_stt.httpx, "AsyncClient", _OfflineClient)
    fail_res = asyncio.run(local_stt.transcribe_local_audio(_fake_wav(), content_type="audio/wav", engine=engine))
    assert fail_res["ok"] is False and "18081" in fail_res["error"]


def test_local_intent_safety_gates_traceability_realtime_bbo_and_tiers(engine, fake, monkeypatch):
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1)])
    fake.set_quotes(
        [
            Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1),
            Quote("NVDA", 4815747, last=135.0, bid=134.9, ask=135.1, market_data_type=1),
            Quote("TSLA", 76792991, last=250.0, bid=249.5, ask=250.5, delayed=True, market_data_type=3),
        ]
    )
    fake.set_positions([Position("AAPL", 265598, qty=20, avg_cost=175.0, market_price=190.0)])
    d701, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="seed-701",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=10,
            order_type="LMT",
            limit_price=185.0,
            reason="seed",
            target_qty=10,
            current_qty=0.0,
            notional_usd=1850.0,
            example=False,
        )
    )
    engine.store.set_extra(d701.id, {"source": "ticket", "sec_type": "STK"})
    engine.store.transition(d701.id, DraftState.PENDING_CONFIRM, "publish")
    engine.store.transition(d701.id, DraftState.SUBMITTED, "submitted", ib_order_id=701)
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=701,
            perm_id=9701,
            client_id=engine.cfg.ib_client_id,
            order_ref=d701.id,
            symbol="AAPL",
            con_id=265598,
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=185.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    gw = _MockGateway()
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    placed_count_before = len(gw.placed)

    # 1) 前置语义门禁：否定/疑问/二选一/多意图/裸市价全数 fail-closed 拦截
    for bad_text in (
        "不要买入 10 股 AAPL 限价 190",
        "买入 10 股 AAPL 限价 190 吗？",
        "买入 AAPL 还是 NVDA 10 股限价 140",
        "买入 10 股 AAPL 限价 190 然后卖出 5 股 NVDA 限价 135",
        "市价买入 10 股 AAPL",
        "MOC 买入 10 股 AAPL",
    ):
        res = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=bad_text, context={"page": "stock", "symbol": "AAPL"}, allow_cloud_escalate=True
            )
        )
        assert res["ok"] is False and res["status"] == "rejected", (bad_text, res)

    # 2) 无右侧栏上下文标的时仍拦截；右侧栏已展开具体标的时默认绑定该标的，显式说出其他代码则优先按口令标的；禁止无数量平仓
    no_sym = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入 10 股 限价 190", context={"page": "positions", "symbol": ""}
        )
    )
    assert no_sym["ok"] is False and no_sym["status"] == "rejected"

    implicit_right_pane = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入 10 股 限价 190", context={"page": "positions", "symbol": "AAPL"}
        )
    )
    assert implicit_right_pane["ok"] is True and implicit_right_pane["status"] == "order_preview"
    assert implicit_right_pane["sheet"]["symbol"] == "AAPL" and implicit_right_pane["placed_to_broker"] is False
    engine.dismiss_order_preview(implicit_right_pane["preview_id"])

    explicit_override = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入 10 股英伟达 限价 135", context={"page": "positions", "symbol": "AAPL"}
        )
    )
    assert explicit_override["ok"] is True and explicit_override["status"] == "order_preview"
    assert explicit_override["sheet"]["symbol"] == "NVDA" and explicit_override["placed_to_broker"] is False
    engine.dismiss_order_preview(explicit_override["preview_id"])

    deictic_ok = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="买入这只 10 股 限价 190", context={"page": "stock", "symbol": "AAPL"}
        )
    )
    assert deictic_ok["ok"] is True and deictic_ok["status"] == "order_preview"
    assert deictic_ok["sheet"]["symbol"] == "AAPL" and deictic_ok["placed_to_broker"] is False
    engine.dismiss_order_preview(deictic_ok["preview_id"])

    vague_close = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance="平仓 AAPL 限价 190")
    )
    assert vague_close["ok"] is False and "全平" in vague_close["message"]

    close_all = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance="全平 AAPL 限价 191")
    )
    assert close_all["ok"] is True and close_all["status"] == "order_preview"
    engine.dismiss_order_preview(close_all["preview_id"])

    # 3) 汉字同音「现价 135」按限价 135 解析；无数字「现价」仅放行 md_type==1 实时 BBO，拒绝延迟盘口
    homophone = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance="买入十股英伟达，现价一百三十五块")
    )
    assert homophone["ok"] is True and homophone["status"] == "order_preview"
    assert any("135" in " ".join(r) for r in homophone["sheet"]["rows"])
    engine.dismiss_order_preview(homophone["preview_id"])

    live_bbo = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance="现价买入 5 股英伟达")
    )
    assert live_bbo["ok"] is True and live_bbo["status"] == "order_preview"
    assert any("135.1" in " ".join(r) for r in live_bbo["sheet"]["rows"])
    engine.dismiss_order_preview(live_bbo["preview_id"])

    delayed_bbo = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance="现价买入 5 股特斯拉")
    )
    assert delayed_bbo["ok"] is False and delayed_bbo["status"] == "rejected"
    assert "非实时" in delayed_bbo["message"] or "L1" in delayed_bbo["message"]

    # 4) Tier-0 只读与挂单撤单预览
    q_res = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="查净值"))
    assert q_res["ok"] is True and q_res["status"] == "answered" and ("净清算价值" in q_res["reply"] or "账户快照" in q_res["reply"])
    nav_res = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="打开持仓页"))
    assert nav_res["ok"] is True and nav_res["status"] == "answered" and nav_res["panel_action"].get("navigate") == "#positions"

    cancel_res = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="撤单 701"))
    assert cancel_res["ok"] is True and cancel_res["status"] == "action_preview", cancel_res
    assert cancel_res["preview_id"].startswith("apv_")
    engine.dismiss_order_action_preview(cancel_res["preview_id"], actor="test")

    # 5) Tier-1 mocked 18082 Qwen3.5-4B：正常提取、防数字幻觉、unsupported_complex 升云开关
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY_FILE", raising=False)
    monkeypatch.setenv("IBKR_LOCAL_AI_HOME", "/tmp/ibkr_test_nonexistent_local_ai_home")
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_AI_KEY", "test-ci-local-ai-key")
    llm_queue: list[dict] = []

    class _MockLlmClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            assert kwargs["json"]["tools"] == []
            assert kwargs["json"]["response_format"]["type"] == "json_schema"
            data = llm_queue.pop(0)
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"choices": [{"message": {"content": json.dumps(data, ensure_ascii=False)}}]},
            )

    monkeypatch.setattr(voice_local_intent.httpx, "AsyncClient", _MockLlmClient)

    # 5a) 幻觉篡改数字必须被 Python 溯源层拦截
    llm_queue.append(
        {
            "intent_kind": "order_create",
            "symbol": "NVDA",
            "sec_type": "STK",
            "side": "BUY",
            "intent": "open",
            "qty": 999,
            "order_type": "LMT",
            "limit_price": 135.0,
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
            "reason": "",
        }
    )
    hallucinated = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="帮我把英伟达单子挂 135 买十股吧"))
    assert hallucinated["ok"] is False and "幻觉" in hallucinated["message"]

    # 5b) 合法槽位抽取直出 AI 预览（不直接下单）
    llm_queue.append(
        {
            "intent_kind": "order_create",
            "symbol": "NVDA",
            "sec_type": "STK",
            "side": "BUY",
            "intent": "open",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 135.0,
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
            "reason": "",
        }
    )
    tier1_ok = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="帮我把英伟达单子挂 135 买 10 股"))
    assert tier1_ok["ok"] is True and tier1_ok["tier"] == "tier1" and tier1_ok["status"] == "order_preview"
    engine.dismiss_order_preview(tier1_ok["preview_id"])

    # 5c) 非固定复杂分析：local-fast 拒升云，auto 允许标 escalate_cloud
    for allow_esc, expect_status in ((False, "rejected"), (True, "escalate_cloud")):
        llm_queue.append(
            {
                "intent_kind": "unsupported_complex",
                "symbol": "NVDA",
                "sec_type": "",
                "side": "",
                "intent": "",
                "qty": None,
                "order_type": "",
                "limit_price": None,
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
                "reason": "需多季度基本面分析",
            }
        )
        comp = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance="分析英伟达财报毛利率", allow_cloud_escalate=allow_esc
            )
        )
        assert comp["status"] == expect_status

    assert len(gw.placed) == placed_count_before


def test_local_voice_routes_csrf_strict_boolean_and_1s_dwell(engine, fake, monkeypatch):
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1)])
    engine.order_client = _MockGateway()
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()
    client = TestClient(create_app(engine))
    csrf = panel_csrf_token(engine)
    hdrs = {"X-CSRF-Token": csrf, "Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}

    # 1) /api/ai/status 暴露 local_stt 与 local_intent 状态字段
    st = client.get("/api/ai/status").json()
    assert "local_stt" in st and "local_intent" in st

    # 2) /api/voice-order/local-transcribe CSRF、大小限制与转写连通
    no_csrf = client.post("/api/voice-order/local-transcribe", files={"file": ("ptt.wav", _fake_wav(), "audio/wav")})
    assert no_csrf.status_code == 403

    too_big = client.post(
        "/api/voice-order/local-transcribe",
        headers=hdrs,
        files={"file": ("ptt.wav", _fake_wav(local_stt.MAX_LOCAL_AUDIO_BYTES + 64), "audio/wav")},
    )
    assert too_big.status_code == 413

    async def _fake_stt(*args, **kwargs):
        return {"ok": True, "text": "买入 10 股 AAPL 限价 190", "latency_ms": 80}

    monkeypatch.setenv("IBKR_VOICE_CLOUD_STT", "0")
    monkeypatch.setattr(local_stt, "transcribe_local_audio", _fake_stt)
    tr = client.post(
        "/api/voice-order/local-transcribe",
        headers=hdrs,
        files={"file": ("ptt.wav", _fake_wav(), "audio/wav")},
    )
    assert tr.status_code == 200 and tr.json()["text"] == "买入 10 股 AAPL 限价 190"

    # 3) /api/voice-order/local-dispatch -> 生成 AI 预览并验证 readonly 字段与 1s 驻留锁 + 布尔 confirmed
    disp = client.post(
        "/api/voice-order/local-dispatch",
        headers=hdrs,
        json={"text": tr.json()["text"], "context": {"page": "picks", "symbol": "AAPL"}},
    ).json()
    assert disp["ok"] is True and disp["status"] == "order_preview" and disp["preview_id"].startswith("prv_")
    pid = disp["preview_id"]

    rec_pub = client.get(f"/api/order-ticket/preview-record/{pid}").json()
    assert rec_pub["ok"] is True and rec_pub["ai_initiated"] is True and rec_pub["readonly"] is False

    # 字符串 confirmed="true" 必须被拒
    bad_bool = client.post(
        "/api/order-ticket/commit",
        headers=hdrs,
        json={**rec_pub["canonical_payload"], "preview_id": pid, "confirmed": "true"},
    )
    assert bad_bool.status_code == 400

    # < 1s 提交必须返回 409 且不作废 preview_id
    too_fast = client.post(
        "/api/order-ticket/commit",
        headers=hdrs,
        json={**rec_pub["canonical_payload"], "preview_id": pid, "confirmed": True},
    )
    assert too_fast.status_code == 409 and "至少等待 1 秒" in too_fast.json()["message"]

    # 满足 1s 后确认成功报单
    engine._order_previews._records[pid]["created_mono"] -= 1.2
    ok_commit = client.post(
        "/api/order-ticket/commit",
        headers=hdrs,
        json={**rec_pub["canonical_payload"], "preview_id": pid, "confirmed": True},
    )
    assert ok_commit.status_code == 200 and ok_commit.json()["placed"] is True


def test_frontend_space_ptt_wave_modal_edit_roundtrip_and_batch1_layout():
    node = shutil.which("node") or "/opt/homebrew/bin/node"
    assert os.path.exists(node) or shutil.which("node"), "需要 node 执行 VM 测试"
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.env.STATIC_DIR;

function mkCls(initial = []) {
  const set = new Set(initial);
  return {
    add: (...a) => a.forEach(x => set.add(x)),
    remove: (...a) => a.forEach(x => set.delete(x)),
    toggle: (x, f) => (f === undefined ? (set.has(x) ? (set.delete(x), false) : (set.add(x), true)) : (f ? set.add(x) : set.delete(x), !!f)),
    contains: x => set.has(x),
  };
}
const listeners = {};
const byId = {};
const fetchCalls = [];
let mockResponses = [];
function makeEl(tag, id) {
  const cls = mkCls();
  const ev = {};
  const el = {
    tagName: String(tag || "DIV").toUpperCase(),
    id: id || "",
    classList: cls,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _innerHTML: "",
    style: {},
    dataset: {},
    children: [],
    parentNode: null,
    get innerHTML() { return this._innerHTML; },
    set innerHTML(v) { this._innerHTML = String(v); },
    getAttribute(k) { return k === "content" ? "csrf_e2e_tok" : null; },
    setAttribute() {},
    closest(sel) {
      if (!sel) return null;
      if (sel.includes("#ai-mic") && this.id === "ai-mic") return this;
      if (sel.includes("#ai-ptt-cancel") && this.id === "ai-ptt-cancel") return this;
      if (sel.includes("#ai-ptt-to-input") && this.id === "ai-ptt-to-input") return this;
      if (sel.includes("#ai-ptt-send") && this.id === "ai-ptt-send") return this;
      if (sel.includes("[data-m]") && this._attrM) return this;
      return null;
    },
    querySelector(sel) {
      if (sel === ".otok") return this._okBtn || (this._okBtn = Object.assign(makeEl("BUTTON"), { disabled: true, textContent: "请核对 (1s)", _attrM: "ok" }));
      if (sel === ".otcancel") return this._cancelBtn || (this._cancelBtn = Object.assign(makeEl("BUTTON"), { _attrM: "no" }));
      if (sel === "[data-order-ticket]") return byId["ticket-host"] || (byId["ticket-host"] = makeEl("DIV", "ticket-host"));
      return makeEl("DIV");
    },
    querySelectorAll() { return []; },
    appendChild(c) { this.children.push(c); c.parentNode = this; return c; },
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); },
    remove() { if (this.parentNode && this.parentNode.removeChild) this.parentNode.removeChild(this); },
    focus() { this.focused = true; },
    setSelectionRange() {},
    addEventListener(n, fn) { (ev[n] = ev[n] || []).push(fn); },
    dispatchEvent(e) { (ev[e.type] || []).forEach(fn => fn(e)); },
    getContext() { return { clearRect() {}, fillRect() {}, fillStyle: "" }; },
  };
  if (id) byId[id] = el;
  return el;
}

["ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-prompts-btn", "ai-prompts-panel", "ai-tts-btn", "ai-composer-shell", "ai-composer", "ai-wave-pill",
 "ai-ptt-wave", "ai-ptt-time", "ai-ptt-cancel", "ai-ptt-to-input", "ai-ptt-send", "ai-mic", "ai-q", "ai-send",
 "ai-model-main", "ai-model-sub", "ai-model-menu", "ai-hist-menu", "ai-live-btn", "ai-attach", "cmd", "column-config"
].forEach(id => makeEl(id === "ai-q" ? "TEXTAREA" : id === "ai-ptt-wave" ? "CANVAS" : "DIV", id));
byId["ai-mask"].hidden = true;
byId["ai-wave-pill"].hidden = true;
byId["ai-sheet"].hidden = true;
byId["cmd"].hidden = false;
byId["column-config"].hidden = true;
byId["ai-model-menu"].hidden = true;
byId["ai-hist-menu"].hidden = true;
byId["ai-q"].tagName = "TEXTAREA";

let trackStopped = 0;
let micResolve = null;
const ls = { "desk.aiProvider": "local-fast" };
ls["desk.tbl:picks"] = JSON.stringify({ preset: "standard", hidden: [], order: [] });

const ctx = {
  URL: {
    createObjectURL: () => "blob:mock-tts-1",
    revokeObjectURL: () => {},
  },
  Audio: function() {
    this.paused = true;
    this.muted = false;
    this.src = "";
    this.play = () => { this.paused = false; return Promise.resolve(); };
    this.pause = () => { this.paused = true; };
  },
  TextDecoder,
  Event: function(n) { this.type = n; },
  FormData: function() { this.data = {}; this.append = (k, v) => { this.data[k] = v; }; },
  Blob: function(parts, opts) { this.size = 320; this.type = (opts && opts.type) || "audio/webm"; },
  MediaRecorder: function(stream) {
    this.state = "recording";
    this.mimeType = "audio/webm";
    this.start = () => {};
    this.stop = () => { this.state = "inactive"; if (this.onstop) this.onstop(); };
    setTimeout(() => { if (this.ondataavailable) this.ondataavailable({ data: { size: 128 } }); }, 1);
  },
  navigator: {
    mediaDevices: {
      getUserMedia: () => new Promise(res => {
        micResolve = res;
      }),
    },
  },
  location: { hash: "#stock/NVDA", host: "127.0.0.1:8787", protocol: "http:" },
  localStorage: {
    getItem: k => Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null,
    setItem: (k, v) => { ls[k] = String(v); },
  },
  StockDetail: { getConId: () => 4815747 },
  DeskCore: {
    esc: v => String(v == null ? "" : v).replace(/[&<>"']/g, ch => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[ch])),
    pushEsc: () => {},
    popEsc: () => {},
    apiJson: (url, opts) => {
      fetchCalls.push({ url, opts });
      return Promise.resolve(mockResponses.length ? mockResponses.shift() : { ok: true });
    },
  },
  document: {
    readyState: "complete",
    hidden: false,
    body: { appendChild: el => { if (el.id) byId[el.id] = el; return el; } },
    getElementById: id => byId[id] || null,
    querySelector: sel => sel === 'meta[name="ibkr-csrf"]' ? { getAttribute: () => "csrf_e2e_tok" } : null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener(n, fn, cap) { (listeners[n] = listeners[n] || []).push({ fn, cap: !!cap }); },
  },
  addEventListener() {},
  fetch(url, opts) {
    fetchCalls.push({ url, opts });
    if (String(url).includes("/api/desk-tables")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({
          ok: true,
          tables: {
            picks: { order: [], hidden: [], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: false },
            orders: { order: [], hidden: [], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: false },
            positions: { order: [], hidden: [], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: true },
          },
        }),
      });
    }
    if (String(url).includes("/api/ai/tts")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: k => String(k).toLowerCase() === "content-type" ? "audio/wav" : "" },
        blob: () => Promise.resolve({ size: 128 }),
      });
    }
    if (String(url).includes("/api/ai/stream")) {
      const sseText = 'data: {"type":"message","text":"ET 04:00 起算"}\n\ndata: {"type":"done"}\n\n';
      const chunks = [Buffer.from(sseText, "utf8")];
      return Promise.resolve({
        ok: true,
        status: 200,
        body: {
          getReader() {
            return {
              read() {
                if (chunks.length) return Promise.resolve({ done: false, value: chunks.shift() });
                return Promise.resolve({ done: true, value: undefined });
              },
            };
          },
        },
      });
    }
    const next = mockResponses.length ? mockResponses.shift() : { ok: true, text: "买入 10 股 NVDA 限价 135" };
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(next) });
  },
  setTimeout, clearTimeout, setInterval, clearInterval,
};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(staticDir + "/ai-tts.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/ai-prompts.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/ai-chat.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/voice-ptt.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-modal.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/order-hub.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/desk-table.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/desk-picks-data.js", "utf8"), ctx);
vm.runInContext(fs.readFileSync(staticDir + "/desk-nav.js", "utf8"), ctx);

function fireKey(type, opts) {
  let prevented = false;
  let stopped = false;
  const ev = Object.assign({
    type, code: "Space", key: " ", target: makeEl("DIV"),
    preventDefault() { prevented = true; },
    stopPropagation() { stopped = true; },
  }, opts || {});
  (listeners[type] || []).forEach(x => x.fn(ev));
  return { ev, prevented, stopped };
}

async function run() {
  // 1) 聚焦输入框 / 按钮 / IME / 打开下单核对窗时，裸 Space 不得触发语音
  assert.strictEqual(ctx.VoicePTT.canTriggerSpaceKey({ code: "Space", key: " ", target: byId["ai-q"] }), false);
  assert.strictEqual(ctx.VoicePTT.canTriggerSpaceKey({ code: "Space", key: " ", target: makeEl("BUTTON") }), false);
  assert.strictEqual(ctx.VoicePTT.canTriggerSpaceKey({ code: "Space", key: " ", isComposing: true, target: makeEl("DIV") }), false);

  const otMask = makeEl("DIV", "otMask");
  otMask.classList.add("on");
  const blockedOnModal = fireKey("keydown", { target: makeEl("BUTTON") });
  assert.strictEqual(blockedOnModal.prevented, true);
  assert.strictEqual(ctx.VoicePTT.isActive(), false);
  otMask.classList.remove("on");

  // 2) 安全画布按住 Space -> 原地切波形胶囊；极短(<200ms)松开 -> 零请求 & recGen 清理后续迟到流
  fireKey("keydown", {});
  assert.strictEqual(ctx.VoicePTT.isActive(), true);
  assert.strictEqual(byId["ai-mask"].hidden, false);
  assert.strictEqual(byId["ai-composer"].hidden, true);
  assert.strictEqual(byId["ai-wave-pill"].hidden, false);
  fireKey("keyup", {});
  assert.strictEqual(ctx.VoicePTT.isActive(), false);
  assert.strictEqual(fetchCalls.some(c => c.url.includes("voice-order")), false);
  // 模拟滞后到达的 getUserMedia stream：必须立刻 stop() track
  micResolve({ getTracks: () => [{ stop: () => { trackStopped += 1; } }] });
  await new Promise(r => setTimeout(r, 15));
  assert.strictEqual(trackStopped, 1);

  // 3) 点击麦克风 + 点 ■（粘贴到输入框聚焦）；再测试按住 Space (>200ms) 松手自动直发 + 弹窗打开时松手 cancel
  ctx.MediaRecorder.isTypeSupported = () => true;
  ctx.VoicePTT.start({ viaKey: false });
  micResolve({ getTracks: () => [{ stop: () => {} }] });
  await new Promise(r => setTimeout(r, 230));
  mockResponses.push({ ok: true, text: "买入 10 股 NVDA 限价 135" });
  ctx.VoicePTT.finish("paste");
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(byId["ai-q"].value, "买入 10 股 NVDA 限价 135");
  assert.strictEqual(byId["ai-q"].focused, true);

  // 3b) 按住 Space 说话 > 200ms 后松开 keyup -> 自动转写并直发 /local-dispatch
  const beforeSpaceCalls = fetchCalls.length;
  fireKey("keydown", {});
  micResolve({ getTracks: () => [{ stop: () => {} }] });
  await new Promise(r => setTimeout(r, 230));
  mockResponses.push({ ok: true, text: "闪迪现在的价格是多少？" });
  mockResponses.push({ ok: true, tier: "tier0", status: "answered", reply: "SNDK 现价 $92.50" });
  fireKey("keyup", {});
  await new Promise(r => setTimeout(r, 30));
  const afterSpaceUrls = fetchCalls.slice(beforeSpaceCalls).map(c => c.url);
  assert(afterSpaceUrls.some(u => u.includes("/api/voice-order/local-transcribe")), "space keyup did not transcribe");
  assert(afterSpaceUrls.some(u => u.includes("/api/voice-order/local-dispatch")), "space keyup did not auto-send");

  // 3b-2) 语音升云 (escalate_cloud -> sendPrompt) 绝不得重复渲染用户气泡，且不误清空等待期间新输入的草稿
  byId["ai-log"].children.length = 0;
  byId["ai-q"].value = "草稿保留测试";
  mockResponses.push({ ok: true, tier: "tier2", status: "escalate_cloud", utterance: "当日盈亏指的是几点到几点？" });
  ctx.DeskAI.sendVoiceCommand("当日盈亏指的是几点到几点？", null, { allowCloudEscalate: true, skipClearInput: true });
  await new Promise(r => setTimeout(r, 30));
  const userBubblesEsc = byId["ai-log"].children.filter(c => String(c.className || "").includes("ai-user"));
  assert.strictEqual(userBubblesEsc.length, 1, "escalate_cloud duplicated user bubble: " + userBubblesEsc.length);
  assert(String(userBubblesEsc[0].innerHTML || "").includes("当日盈亏指的是几点到几点？"));
  const botTurnsEsc = byId["ai-log"].children.filter(c => String(c.className || "").includes("ai-bot"));
  assert.strictEqual(botTurnsEsc.length, 1, "escalate_cloud should keep exactly 1 assistant turn");
  assert.strictEqual(byId["ai-q"].value, "草稿保留测试", "escalate_cloud should not wipe input box");

  // 3b-2b) 追问后直接转给模型（空格走长连接就是这样），旧追问必须作废，否则下一句会报「追问已超时」
  mockResponses.push({ ok: true, tier: "tier0", status: "need_clarify", probe_id: "vp_demo", reply: "请问限价多少？" });
  ctx.DeskAI.sendVoiceCommand("帮我买五十股苹果", null, { allowCloudEscalate: true, skipClearInput: true });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(ctx.DeskAI.getPendingVoiceProbeId(), "vp_demo");
  ctx.DeskAI.sendPrompt("帮我买五十股苹果，比现价低一块", true, { bypassLocalFast: true, skipClearInput: true });
  assert.strictEqual(ctx.DeskAI.getPendingVoiceProbeId(), "", "old probe survived handoff to model");
  await new Promise(r => setTimeout(r, 30));

  // 3b-3) 自动朗读开关 (#ai-tts-btn)：在非离线模式 (auto) 下，开启时普通回复自动合成播报、纯跳页短确认跳过 TTS；关闭时零 /api/ai/tts 请求
  byId["ai-drawer"].dispatchEvent({
    type: "click",
    target: { closest: sel => sel === "[data-ai-prov]" ? { getAttribute: () => "auto" } : null },
  });
  assert.strictEqual(ctx.DeskAITts.isAutoEnabled(), false);
  const ttsCount0 = fetchCalls.filter(c => String(c.url).includes("/api/ai/tts")).length;
  ctx.DeskAITts.setAutoEnabled(true);
  assert.strictEqual(ctx.DeskAITts.isAutoEnabled(), true);
  assert(byId["ai-tts-btn"].textContent.includes("🔊"));
  // 普通实质回答 -> 自动调 /api/ai/tts
  mockResponses.push({ ok: true, tier: "tier0", status: "answered", reply: "SNDK 现价 $93.54，距日内均线偏离 1.2%。" });
  ctx.DeskAI.sendVoiceCommand("闪迪现在的价格是多少？", null, { allowCloudEscalate: false });
  await new Promise(r => setTimeout(r, 30));
  const ttsCount1 = fetchCalls.filter(c => String(c.url).includes("/api/ai/tts")).length;
  assert.strictEqual(ttsCount1, ttsCount0 + 1, "auto-tts ON should synthesize substantive reply");
  // 纯跳页确认 (panel_action.navigate) -> 自动跳过 TTS
  mockResponses.push({ ok: true, tier: "tier0", status: "answered", reply: "已切至 ANT 个股详情。", panel_action: { navigate: "#stock/ANT" } });
  ctx.DeskAI.sendVoiceCommand("打开ANT页面。", null, { allowCloudEscalate: false });
  await new Promise(r => setTimeout(r, 30));
  const ttsCount2 = fetchCalls.filter(c => String(c.url).includes("/api/ai/tts")).length;
  assert.strictEqual(ttsCount2, ttsCount1, "auto-tts should skip pure ui_navigate short confirmation");
  // 关闭自动朗读 -> 普通回答零 /api/ai/tts 请求
  ctx.DeskAITts.setAutoEnabled(false);
  mockResponses.push({ ok: true, tier: "tier0", status: "answered", reply: "账户净值 $81,244。" });
  ctx.DeskAI.sendVoiceCommand("账户净值。", null, { allowCloudEscalate: false });
  await new Promise(r => setTimeout(r, 30));
  const ttsCount3 = fetchCalls.filter(c => String(c.url).includes("/api/ai/tts")).length;
  assert.strictEqual(ttsCount3, ttsCount2, "auto-tts OFF must not call /api/ai/tts");
  byId["ai-drawer"].dispatchEvent({
    type: "click",
    target: { closest: sel => sel === "[data-ai-prov]" ? { getAttribute: () => "local-fast" } : null },
  });

  // 3b-4) 收纳式「指令库」：/ 唤起过滤、fill 下单条目仅填入 #ai-q 绝不直发、send 条目正常发送
  ctx.DeskAIPrompts.handleComposerInput("/买入");
  assert.strictEqual(ctx.DeskAIPrompts.isOpen(), true);
  assert.strictEqual(byId["ai-prompts-panel"].hidden, false);
  const callsBeforeFill = fetchCalls.length;
  ctx.DeskAIPrompts.handlePanelClick({
    closest: sel => sel === "[data-ai-ptext]" ? {
      getAttribute: k => k === "data-ai-pmode" ? "fill" : "限价 118 买入 100 股 NVDA",
    } : null,
  });
  assert.strictEqual(ctx.DeskAIPrompts.isOpen(), false);
  assert.strictEqual(byId["ai-q"].value, "限价 118 买入 100 股 NVDA");
  assert.strictEqual(fetchCalls.length, callsBeforeFill, "fill mode prompt must NOT auto-send");

  // 3c) 录音中途弹出下单确认窗，松开 Space 必须 cancel 释放录音且不触发发单
  let stoppedOnModal = 0;
  fireKey("keydown", {});
  micResolve({ getTracks: () => [{ stop: () => { stoppedOnModal += 1; } }] });
  await new Promise(r => setTimeout(r, 20));
  otMask.classList.add("on");
  fireKey("keyup", {});
  await new Promise(r => setTimeout(r, 10));
  assert.strictEqual(ctx.VoicePTT.isActive(), false);
  assert(stoppedOnModal >= 1, "mic track not stopped when modal opened mid-recording");
  otMask.classList.remove("on");

  // 4) OrderModal：拒绝 detail===0 键盘点击 + 展示原话/只读提示 + 「回票据微调」先 dismiss 再回填
  const openedTickets = [];
  let appliedCanon = null;
  ctx.IbkrOrderTicket = {
    mount: () => ({
      applyCanonicalPayload: (p, opts) => { appliedCanon = { p, opts }; },
    }),
  };
  ctx.OrderModal.openPreview({
    previewId: "prv_ai_1",
    aiInitiated: true,
    readonly: true,
    accountMode: "live",
    utterance: "买入 10 股 NVDA 限价 135",
    sheet: { side: "BUY", rows: [["标的", "NVDA"], ["语音指令", "买入 10 股 NVDA 限价 135"]], readonly: true, utterance: "买入 10 股 NVDA 限价 135" },
    payload: {
      symbol: "NVDA", sec_type: "OPT", con_id: 9988, side: "BUY", qty: 2,
      order_type: "LMT", limit_price: 5.5, expiry: "20261218", strike: 140, right: "C",
      take_profit: true, take_profit_price: 7.0, ai_initiated: true,
    },
  });
  assert(otMask.innerHTML.includes("指令原话：买入 10 股 NVDA 限价 135"));
  assert(!otMask.innerHTML.includes("otenv live") && !otMask.innerHTML.includes(">实盘<"));
  assert(otMask.innerHTML.includes("只读守护状态"));
  assert(otMask.innerHTML.includes('data-m="edit"'));
  const okBtn = otMask.querySelector(".otok");
  okBtn.disabled = false;
  // detail===0 键盘模拟不得发 commit
  const beforeCommitCalls = fetchCalls.length;
  otMask.onclick({ target: okBtn, detail: 0, preventDefault() {} });
  assert.strictEqual(fetchCalls.length, beforeCommitCalls);

  // 点击回票据微调 -> 必须先调 /dismiss，再回填保留 con_id 与 aiInitiated
  mockResponses.push({ ok: true, dismissed: true });
  otMask.onclick({ target: Object.assign(makeEl("BUTTON"), { _attrM: "edit", getAttribute: k => k === "data-m" ? "edit" : null }), detail: 1 });
  await new Promise(r => setTimeout(r, 20));
  assert(fetchCalls.some(c => c.url.includes("/api/order-ticket/preview-record/prv_ai_1/dismiss")));
  assert(appliedCanon && appliedCanon.p.con_id === 9988 && appliedCanon.opts.aiInitiated === true);

  // 5) Batch 1：选股精简 7 列 + 旧缓存迁移 + 切回选股回「关注」
  assert.strictEqual(ctx.DeskPicksData.PICKS_SCHEMA.presets[0].columns.length, 8);
  ctx.DeskTable.register("picks", ctx.DeskPicksData.PICKS_SCHEMA);
  await new Promise(r => setTimeout(r, 20));
  const picksState = ctx.DeskTable.getState("picks", ctx.DeskPicksData.PICKS_SCHEMA);
  assert.strictEqual(picksState.hidden.length, ctx.DeskPicksData.PICKS_SCHEMA.columns.length - 8);
  assert.strictEqual(ctx.DeskPicksData.visCols().length, 8);
  let groupSet = "";
  ctx.location.hash = "#picks";
  if (!ctx.document.body.classList) ctx.document.body.classList = mkCls();
  ctx.DeskNav.syncChrome({
    hashPage: () => "picks",
    stockSymbol: () => "",
    isListHash: h => h === "picks",
    isBooksHash: () => false,
    getViewKey: () => "books:orders",
    setStockSideHidden: () => {},
    setGroup: g => { groupSet = g; },
    rememberListScroll: () => {},
    clearDeskCaches: () => {},
    setViewKey: () => {},
    paintTopQuick: () => {},
    lifecycle: () => ({ openView: () => ({ interval() {}, track() {} }), closeView() {} }),
    setActiveStockScope: () => {},
    getListScope: () => ({ ok: 1 }),
    setListScope: () => {},
    loadMetrics: () => {},
    pullQuotes: () => {},
    renderStatus: () => {},
    getSelected: () => "NVDA",
    visibleRows: () => [],
    setSelected: () => {},
    renderList: () => {},
    restoreListScroll: () => {},
    effectiveListSideHidden: () => true,
    getDetailOpenSymbol: () => "NVDA",
    getRowClickTimer: () => null,
    renderDetail: () => {},
    syncPresence: () => Promise.resolve(),
    syncSide: () => {},
    applyStockWatch: () => {},
  });
  assert.strictEqual(groupSet, "关注");
  console.log("E2E_VM_ALL_OK");
}
run().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run(
        [node, "-e", script],
        env={"STATIC_DIR": str(STATIC)},
        capture_output=True,
        text=True,
        check=False,
        timeout=25,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "E2E_VM_ALL_OK" in proc.stdout


def test_local_intent_colloquial_sell_tier0_and_tier1_order_action_misroute_guard(engine, fake, monkeypatch):
    fake.set_quotes([Quote("CRWV", 771759702, last=48.0, bid=47.9, ask=48.1, market_data_type=1)])
    fake.set_positions([Position("CRWV", 771759702, qty=600, avg_cost=40.0, market_price=48.0)])
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    # 1) Tier-0 直接识别口语卖单「五十块卖一百股CRWV。」并生成 order_preview，绝不误判改撤
    res = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="五十块卖一百股CRWV。", context={"page": "positions", "symbol": "CRWV"}
        )
    )
    assert res["ok"] is True, res
    assert res["tier"] == "tier0"
    assert res["status"] == "order_preview"
    assert res["sheet"]["symbol"] == "CRWV"
    assert res["sheet"]["side"] == "SELL"
    assert float(res["sheet"]["qty"]) == 100.0
    assert any("50.00" in " ".join(r) for r in res["sheet"]["rows"])
    assert res["placed_to_broker"] is False
    engine.dismiss_order_preview(res["preview_id"])

    # 2) 即使跳过 Tier-0 且 Tier-1 本地模型误返回 intent_kind="order_action"，无改撤线索词时也绝不误走 order_action_preview
    async def _fake_bad_llm(utterance, *, frozen_ctx, timeout_sec=5.0):
        return {
            "ok": True,
            "data": {
                "intent_kind": "order_action",
                "symbol": "CRWV",
                "sec_type": "STK",
                "side": "SELL",
                "intent": "open",
                "qty": 100,
                "order_type": "LMT",
                "limit_price": None,
                "use_realtime_bbo": False,
                "stop_price": None,
                "take_profit_price": None,
                "stop_loss_price": None,
                "stop_loss_limit": None,
                "expiry": "",
                "strike": None,
                "right": "",
                "ib_order_id": None,
                "op": "amend",
                "new_limit_price": 50.0,
                "low_price": None,
                "high_price": None,
                "reason": "",
            },
        }

    monkeypatch.setattr(voice_local_intent, "parse_voice_order", lambda *a, **kw: {"ok": False, "partial": {}, "message": "缺限价"})
    monkeypatch.setattr(voice_local_intent, "_call_local_intent_llm", _fake_bad_llm)
    res2 = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="帮我出掉一百股CRWV，价格五十", context={"page": "positions", "symbol": "CRWV"}
        )
    )
    assert res2["ok"] is True, res2
    assert res2["status"] == "order_preview"
    assert res2["sheet"]["symbol"] == "CRWV"
    assert any("50.00" in " ".join(r) for r in res2["sheet"]["rows"])
    engine.dismiss_order_preview(res2["preview_id"])


def test_voice_readonly_questions_and_sndk_homophone_and_strict_bool(engine, fake):
    fake.set_quotes([Quote("SNDK", 777001, last=91.25, bid=91.20, ask=91.30, market_data_type=1)])
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    engine.start()

    # 1) 「闪迪现在的价格是多少？」与同音词「山地现在的价格是多少？」走 Tier-0 秒回，绝不误报语音下单拦截
    for q in ("闪迪现在的价格是多少？", "山地现在的价格是多少？"):
        r = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=q, context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
            )
        )
        assert r["ok"] is True and r["status"] == "answered", (q, r)
        assert "SNDK" in r["reply"] and "91.25" in r["reply"], (q, r)

    # 2) 非 Tier-0 的纯只读问句，授权升云时返回 escalate_cloud，绝不进入下单槽位器
    esc = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="闪迪今天财报和走势怎么看？", context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
        )
    )
    assert esc["ok"] is True and esc["status"] == "escalate_cloud", esc

    # 2b) Whisper 语音转写自动附带句尾句号的导航与只读口令（如「打开ANT页面。」、「打开闪迪页面。」、「账户净值。」）直接命中 Tier-0 秒切，不升云
    nav_ant = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="打开ANT页面。", context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
        )
    )
    assert nav_ant["ok"] is True and nav_ant["tier"] == "tier0" and nav_ant["status"] == "answered", nav_ant
    assert nav_ant["panel_action"].get("navigate") == "#stock/ANT", nav_ant

    nav_sndk = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="打开闪迪页面。", context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
        )
    )
    assert nav_sndk["ok"] is True and nav_sndk["tier"] == "tier0" and nav_sndk["status"] == "answered", nav_sndk
    assert nav_sndk["panel_action"].get("navigate") == "#stock/SNDK", nav_sndk

    acct_q = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="账户净值。", context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
        )
    )
    assert acct_q["ok"] is True and acct_q["tier"] == "tier0" and acct_q["status"] == "answered", acct_q

    # 3) 「九十块买十股山地。」即使右侧无默认标的，也能靠同音映射精准识别 SNDK 并生成预览单
    buy_sndk = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine, utterance="九十块买十股山地。", context={"page": "positions", "symbol": ""}, allow_cloud_escalate=True
        )
    )
    assert buy_sndk["ok"] is True and buy_sndk["status"] == "order_preview", buy_sndk
    assert buy_sndk["sheet"]["symbol"] == "SNDK" and buy_sndk["placed_to_broker"] is False
    engine.dismiss_order_preview(buy_sndk["preview_id"])

    # 4) 含交易动作的疑问/复合句仍 100% fail-closed 拦截且绝不上云
    for bad in ("查闪迪价格后买十股", "闪迪来一百股吗？", "买入 10 股 SNDK 限价 90 吗？"):
        rej = asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=bad, context={"page": "positions", "symbol": "SNDK"}, allow_cloud_escalate=True
            )
        )
        assert rej["ok"] is False and rej["status"] == "rejected", (bad, rej)

    # 5) 路由层严格校验 allow_cloud_escalate 布尔值（字符串 "false" 绝不当作 True）
    client = TestClient(create_app(engine))
    tok = panel_csrf_token(engine)
    resp = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "英伟达今天走势怎么看？", "context": {}, "allow_cloud_escalate": "false"},
        headers={"X-CSRF-Token": tok, "Origin": "http://testserver"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False and body["status"] == "rejected"
    assert "语音下单仅接受明确陈述指令" not in body["message"]


def test_local_stt_partial_nonblocking_and_tier05_research_fast_bypass(engine, fake, monkeypatch):
    """ADR-0027: 18081 partial=1 在推理单锁忙碌时非阻塞毫秒返回 busy 且裁切最近 4s；Tier-0.5 开放问答免 18082 直返升云且不误伤 UI 词。"""
    import importlib.util
    import io
    import time
    import wave
    import httpx

    stt_path = Path(__file__).resolve().parents[1] / "scripts" / "local_stt_server.py"
    spec = importlib.util.spec_from_file_location("local_stt_server_adr0027", str(stt_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod, "_read_api_key", lambda: "test-key-adr27")
    seen_samples: list[int] = []

    class _FakeModel:
        def transcribe(self, samples, **_kw):
            seen_samples.append(len(samples))
            return type("Res", (), {"text": "英伟达走势", "language": "zh"})()

    monkeypatch.setattr(mod, "_ensure_model", lambda: _FakeModel())

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x10\x00" * (16000 * 6))  # 6 秒 16kHz PCM
    wav_6s = buf.getvalue()

    async def _exercise_partial():
        await mod._INFER_SEM.acquire()
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mod.app), base_url="http://127.0.0.1:18081") as ac:
                t0 = time.monotonic()
                r_busy = await ac.post(
                    "/v1/audio/transcriptions",
                    headers={"Authorization": "Bearer test-key-adr27"},
                    data={"partial": "1"},
                    files={"file": ("snap.wav", wav_6s, "audio/wav")},
                )
                assert r_busy.status_code == 200
                assert r_busy.json().get("busy") is True
                assert (time.monotonic() - t0) < 0.5
        finally:
            mod._INFER_SEM.release()

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mod.app), base_url="http://127.0.0.1:18081") as ac:
            r_ok = await ac.post(
                "/v1/audio/transcriptions",
                headers={"Authorization": "Bearer test-key-adr27"},
                data={"partial": "1"},
                files={"file": ("snap.wav", wav_6s, "audio/wav")},
            )
            assert r_ok.status_code == 200
            body_ok = r_ok.json()
            assert body_ok["ok"] is True and body_ok["partial"] is True and body_ok["text"] == "英伟达走势"
            assert body_ok["duration_sec"] <= 2.51

        # B-F6: 慢 partial 占锁时，并发到达的正式请求先排队抢占优先权，后续到达的 partial 必须让路返回 busy
        import threading

        gate_started = threading.Event()
        gate_release = threading.Event()

        def _blocking_transcribe(samples, **_kw):
            gate_started.set()
            gate_release.wait(timeout=2.0)
            return type("Res", (), {"text": f"len:{len(samples)}", "language": "zh"})()

        monkeypatch.setattr(mod, "_ensure_model", lambda: type("M", (), {"transcribe": staticmethod(_blocking_transcribe)})())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mod.app), base_url="http://127.0.0.1:18081") as ac:
            t_part = asyncio.create_task(
                ac.post(
                    "/v1/audio/transcriptions",
                    headers={"Authorization": "Bearer test-key-adr27"},
                    data={"partial": "1"},
                    files={"file": ("snap.wav", wav_6s, "audio/wav")},
                )
            )
            while not gate_started.is_set():
                await asyncio.sleep(0.005)
            t_full = asyncio.create_task(
                ac.post(
                    "/v1/audio/transcriptions",
                    headers={"Authorization": "Bearer test-key-adr27"},
                    data={"partial": "0"},
                    files={"file": ("full.wav", wav_6s, "audio/wav")},
                )
            )
            for _ in range(50):
                if mod._FULL_WAITING >= 1:
                    break
                await asyncio.sleep(0.01)
            assert mod._FULL_WAITING >= 1, "正式请求等待期间 _FULL_WAITING 必须置位以阻挡低优 partial"
            r_part2 = await ac.post(
                "/v1/audio/transcriptions",
                headers={"Authorization": "Bearer test-key-adr27"},
                data={"partial": "1"},
                files={"file": ("snap2.wav", wav_6s, "audio/wav")},
            )
            assert r_part2.status_code == 200 and r_part2.json().get("busy") is True
            gate_release.set()
            res_p1, res_full = await asyncio.gather(t_part, t_full)
            assert res_p1.status_code == 200 and res_full.status_code == 200
            assert res_p1.json()["text"] == "len:40000"
            assert res_full.json()["ok"] is True and res_full.json()["text"] == "len:96000"

        # B-F3 (round-2): partial=1 通过前置检查后在 await _ensure_model() 期间正式请求入队，返回模型后绝不可抢进 transcribe
        prep_entered = threading.Event()
        prep_release = threading.Event()
        prep_transcribe_calls: list[int] = []

        class _PrepFakeModel:
            def transcribe(self, samples, **_kw):
                prep_transcribe_calls.append(len(samples))
                return type("Res", (), {"text": f"prep:{len(samples)}", "language": "zh"})()

        def _slow_ensure_model():
            prep_entered.set()
            prep_release.wait(timeout=2.0)
            return _PrepFakeModel()

        monkeypatch.setattr(mod, "_ensure_model", _slow_ensure_model)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mod.app), base_url="http://127.0.0.1:18081") as ac:
            t_p_slow = asyncio.create_task(
                ac.post(
                    "/v1/audio/transcriptions",
                    headers={"Authorization": "Bearer test-key-adr27"},
                    data={"partial": "1"},
                    files={"file": ("snap_prep.wav", wav_6s, "audio/wav")},
                )
            )
            for _ in range(50):
                if prep_entered.is_set():
                    break
                await asyncio.sleep(0.01)
            assert prep_entered.is_set(), "partial=1 应已进入 _ensure_model 准备阶段"
            t_full_preempt = asyncio.create_task(
                ac.post(
                    "/v1/audio/transcriptions",
                    headers={"Authorization": "Bearer test-key-adr27"},
                    data={"partial": "0"},
                    files={"file": ("full_prep.wav", wav_6s, "audio/wav")},
                )
            )
            for _ in range(50):
                if mod._FULL_WAITING >= 1:
                    break
                await asyncio.sleep(0.01)
            assert mod._FULL_WAITING >= 1, "正式请求应已在 _INFER_SEM 前等待并置位 _FULL_WAITING"
            prep_release.set()
            r_p_slow, r_full_preempt = await asyncio.gather(t_p_slow, t_full_preempt)
            assert r_p_slow.status_code == 200 and r_p_slow.json().get("busy") is True
            assert r_full_preempt.status_code == 200 and r_full_preempt.json().get("ok") is True
            assert prep_transcribe_calls == [96000], f"让路后的 partial=1 绝不得调用 transcribe: {prep_transcribe_calls}"

    asyncio.run(_exercise_partial())
    assert seen_samples == [40000], f"partial=1 必须截断到最近 2.5s (40000 样本): {seen_samples}"

    # Tier-0.5 快筛：纯投研问答跳过 18082，而含「打开」等 UI 操控词仍走本地 18082
    llm_calls: list[str] = []

    async def _fake_local_llm(utterance: str, **_kw):
        llm_calls.append(utterance)
        return {"ok": True, "data": {"intent_kind": "unsupported_complex"}}

    monkeypatch.setattr(voice_local_intent, "_call_local_intent_llm", _fake_local_llm)
    r_research = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="总结一下英伟达财报利好",
            context={"page": "positions", "symbol": "NVDA"},
            allow_cloud_escalate=True,
        )
    )
    assert r_research["ok"] is True and r_research["status"] == "escalate_cloud"
    assert llm_calls == [], f"Tier-0.5 开放问答不应调用 18082: {llm_calls}"

    r_offline = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="总结一下英伟达财报利好",
            context={"page": "positions", "symbol": "NVDA"},
            allow_cloud_escalate=False,
        )
    )
    assert r_offline["ok"] is False and r_offline["status"] == "rejected"
    assert llm_calls == [], "纯离线关闭上云时仍跳过 18082 并安全拒绝"

    _ = asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(
            engine,
            utterance="打开风险分析设置面板",
            context={"page": "positions", "symbol": ""},
            allow_cloud_escalate=True,
        )
    )
    assert llm_calls == ["打开风险分析设置面板"], "含界面动词「打开」必须先经 18082 核对而非被 Tier-0.5 抢走"



