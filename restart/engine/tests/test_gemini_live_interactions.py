"""Gemini Live Interactions API (gemini-live-1) 预连双态机、激活代次隔离、原子租约与前端单页签测试。"""

from __future__ import annotations

import asyncio
import base64
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import gemini_live as gl
from ibkr_engine import gemini_live_interactions as gli
from ibkr_engine.ai_actions import AIActionBroker
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"


class _FakeBrowserWS:
    def __init__(self, incoming: list[dict[str, Any]]) -> None:
        self._in = list(incoming)
        self.sent_json: list[dict[str, Any]] = []
        self.sent_bytes: list[bytes] = []
        self.closed = False
        self.close_code = 0

    async def accept(self) -> None:
        pass

    async def receive(self) -> dict[str, Any]:
        if not self._in:
            return {"type": "websocket.disconnect"}
        item = self._in.pop(0)
        delay = item.pop("_delay", 0.0)
        if delay:
            await asyncio.sleep(delay)
        return item

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent_json.append(data)

    async def send_bytes(self, data: bytes) -> None:
        self.sent_bytes.append(data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True
        self.close_code = code


class _FakeUpstreamWS:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self._events = list(events)
        self.sent: list[dict[str, Any]] = []
        self.closed = False

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    async def close(self) -> None:
        self.closed = True

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        if not self._events:
            await asyncio.sleep(0.2)
            raise StopAsyncIteration
        ev = self._events.pop(0)
        delay = ev.pop("_delay", 0.0)
        if delay:
            await asyncio.sleep(delay)
        return json.dumps(ev)


def test_live_lease_registry_evicts_standby_and_protects_new_owner():
    reg = gli.LiveLeaseRegistry(max_per_actor_active=2, max_global=2)
    closed_ids: list[str] = []

    l1, err1, cbs1 = reg.acquire("s1", actor="alice", initial_mode="standby", close_cb=lambda d: closed_ids.append(f"s1:{d}"))
    assert l1 is not None and err1 == "" and cbs1 == []
    assert reg.mark_state(l1.lease_id, "standby")[0] is True

    # 同一用户再次申请 standby：原子驱逐旧 standby 并返回 close_cb
    l2, err2, cbs2 = reg.acquire("s2", actor="alice", initial_mode="standby", close_cb=lambda d: closed_ids.append(f"s2:{d}"))
    assert l2 is not None and err2 == "" and len(cbs2) == 1
    cbs2[0](True)
    assert closed_ids == ["s1:True"]
    # 旧连接退出释放自己的 lease_id，绝不误删新租约 l2
    reg.release(l1.lease_id)
    assert reg.mark_state(l2.lease_id, "standby")[0] is True

    # 正式 active 申请同样能顶掉同用户的 standby；全局上限严格统计
    l3, err3, cbs3 = reg.acquire("s3", actor="alice", initial_mode="active")
    assert l3 is not None and err3 == "" and len(cbs3) == 1
    cbs3[0](True)
    reg.release(l2.lease_id)
    assert reg.mark_state(l3.lease_id, "active") == (True, 1, [])

    l4, err4, _ = reg.acquire("s4", actor="bob", initial_mode="active")
    assert l4 is not None and reg.mark_state(l4.lease_id, "active") == (True, 1, [])

    # 全局 2 路满且无 standby 可驱逐 -> 拒绝第 3 路
    l5, err5, _ = reg.acquire("s5", actor="carol", initial_mode="active")
    assert l5 is None and "上限" in err5


def test_live_lease_registry_evicts_connecting_standby_and_on_park_back():
    """F5：并发握手中的 standby 目标租约与 active 回落 standby 均原子驱逐同用户旧 standby。"""
    reg = gli.LiveLeaseRegistry(max_per_actor_active=2, max_global=4)
    closed: list[str] = []

    # 1. 两个页签同时握手 standby（第一个尚在 connecting + target_mode=standby）
    c1, err1, _ = reg.acquire("c1", actor="alice", initial_mode="standby", close_cb=lambda d: closed.append(f"c1:{d}"))
    assert c1 is not None and err1 == ""
    c2, err2, ev_cbs = reg.acquire("c2", actor="alice", initial_mode="standby", close_cb=lambda d: closed.append(f"c2:{d}"))
    assert c2 is not None and err2 == "" and len(ev_cbs) == 1
    ev_cbs[0](True)
    assert closed == ["c1:True"]
    reg.release(c1.lease_id)
    assert reg.mark_state(c2.lease_id, "standby")[0] is True

    # 2. active 租约存在，同时另起 standby；当 active 挂断回落 standby 时必须驱逐已有 standby
    a1, err_a, ev_a = reg.acquire("a1", actor="alice", initial_mode="active", close_cb=lambda d: closed.append(f"a1:{d}"))
    assert a1 is not None and err_a == "" and len(ev_a) == 1
    ev_a[0](True)
    reg.release(c2.lease_id)
    assert reg.mark_state(a1.lease_id, "active")[:2] == (True, 1)

    # 此时 alice 再开一条新的 standby
    s_new, err_s, _ = reg.acquire("s_new", actor="alice", initial_mode="standby", close_cb=lambda d: closed.append(f"s_new:{d}"))
    assert s_new is not None and err_s == ""
    assert reg.mark_state(s_new.lease_id, "standby")[0] is True

    # a1 挂断回落 standby -> 必须驱逐 s_new
    ok_park, _, park_cbs = reg.mark_state(a1.lease_id, "standby")
    assert ok_park is True and len(park_cbs) == 1
    park_cbs[0](True)
    assert "s_new:True" in closed


def test_reconnect_buffers_audio_and_tool_results_without_drop(engine, monkeypatch):
    """F1：interaction.requires_reconnection 重连握手期间的音频与工具回执全部缓冲并在重连后补发。"""
    broker = AIActionBroker()
    monkeypatch.setattr(gl, "get_gemini_api_key", lambda: "AIzaFakeTestKey1234567890")
    monkeypatch.setattr(gl, "_persist_ai_turn", lambda *a, **kw: None)

    def fake_tool(_eng, _news, _broker, _run_id, fname, fargs):
        import time as _t

        _t.sleep(0.05)  # 故意在重连握手期间完成
        return {"ok": True, "val": 99}

    monkeypatch.setattr(gl, "_exec_tool_inproc", fake_tool)

    upstream_boxes: list[_FakeUpstreamWS] = []
    connect_calls = [0]

    async def fake_create(*a, **kw):
        return "v1_int_reconn"

    async def fake_connect(_key, iid, **kw):
        connect_calls[0] += 1
        if connect_calls[0] == 1:
            ws = _FakeUpstreamWS(
                [
                    {"_delay": 0.01, "event_type": "function_call", "call_id": "c_reconn", "name": "get_account_summary", "arguments": {}},
                    {"_delay": 0.02, "event_type": "interaction.requires_reconnection"},
                ]
            )
        else:
            await asyncio.sleep(0.07)  # 重连窗口覆盖音频与工具回执发送
            ws = _FakeUpstreamWS(
                [
                    {"_delay": 0.06, "event_type": "interaction.status_update", "status": "idle"},
                ]
            )
        upstream_boxes.append(ws)
        return ws

    monkeypatch.setattr(gli, "create_live_interaction", fake_create)
    monkeypatch.setattr(gli, "connect_live_interaction_ws", fake_connect)

    browser_ws = _FakeBrowserWS(
        [
            {"_delay": 0.04, "bytes": b"\xaa\xbb\xcc\xdd"},
            # 连续灌入 80 帧音频（超过旧 64 帧上限），确认高频音频绝不挤掉 pending_ctrl_sends 中的 function_result
            *[{"bytes": bytes([i % 256, 0x11, 0x22, 0x33])} for i in range(80)],
            {"_delay": 0.18, "text": json.dumps({"type": "close"})},
        ]
    )

    asyncio.run(
        gli.run_gemini_live_interactions_ws(
            browser_ws,
            engine=engine,
            news_service=None,
            ai_broker=broker,
            binary_audio=True,
            actor="owner",
            initial_mode="active",
        )
    )

    assert len(upstream_boxes) == 2
    ws2 = upstream_boxes[1]
    audio_sent_ws2 = [m for m in ws2.sent if m.get("event_type") == "input.audio.append"]
    assert len(audio_sent_ws2) >= 81
    assert any(base64.b64decode(m["data"]) == b"\xaa\xbb\xcc\xdd" for m in audio_sent_ws2)
    assert any(m.get("event_type") == "function_result" and m.get("call_id") == "c_reconn" for m in ws2.sent)


def test_busy_hangup_rotates_upstream_isolates_late_tool_and_keeps_session_alive(engine, monkeypatch):
    """F2 + F4：即使旧回合已收到 idle，挂断回落 standby 仍强制轮换全新 interaction_id，物理隔离迟到 function_call 且会话不中断。"""
    broker = AIActionBroker()
    monkeypatch.setattr(gl, "get_gemini_api_key", lambda: "AIzaFakeTestKey1234567890")
    monkeypatch.setattr(gl, "_persist_ai_turn", lambda *a, **kw: None)

    tool_calls: list[str] = []
    monkeypatch.setattr(gl, "_exec_tool_inproc", lambda _e, _n, _b, _r, fname, _a: (tool_calls.append(fname), {"ok": True})[1])

    created_ids = ["v1_int_old", "v1_int_new"]
    upstream_boxes: list[_FakeUpstreamWS] = []

    async def fake_create(*a, **kw):
        return created_ids.pop(0)

    async def fake_connect(_key, iid, **kw):
        if iid == "v1_int_old":
            ws = _FakeUpstreamWS(
                [
                    # 模拟旧回合甚至已收到 idle，随后用户挂断并立即重新激活
                    {"_delay": 0.01, "event_type": "output.transcript.start", "transcript_id": "t_old", "source": "model"},
                    {"_delay": 0.01, "event_type": "interaction.status_update", "status": "idle"},
                    # 旧连接在第二次 ready 后迟到吐出 function_call，必须被彻底隔离
                    {"_delay": 0.08, "event_type": "function_call", "call_id": "late_old", "name": "get_account_summary", "arguments": {}},
                ]
            )
        else:
            ws = _FakeUpstreamWS(
                [
                    {"_delay": 0.04, "event_type": "output.audio.start", "stream_id": "a_new", "mime_type": "audio/pcm;rate=24000"},
                    {"event_type": "output.audio.append", "stream_id": "a_new", "data": base64.b64encode(b"\x07\x08\x09\x0a\x0b\x0c").decode()},
                    {"_delay": 0.02, "event_type": "interaction.status_update", "status": "idle"},
                ]
            )
        upstream_boxes.append(ws)
        return ws

    monkeypatch.setattr(gli, "create_live_interaction", fake_create)
    monkeypatch.setattr(gli, "connect_live_interaction_ws", fake_connect)

    browser_ws = _FakeBrowserWS(
        [
            {"_delay": 0.04, "text": json.dumps({"type": "standby"})},  # 未 idle 时挂断 -> 触发 _rotate_upstream
            {"_delay": 0.04, "text": json.dumps({"type": "activate"})},  # 轮换后再次激活
            {"_delay": 0.02, "bytes": b"\x55\x66\x77\x88"},
            {"_delay": 0.12, "text": json.dumps({"type": "close"})},
        ]
    )

    asyncio.run(
        gli.run_gemini_live_interactions_ws(
            browser_ws,
            engine=engine,
            news_service=None,
            ai_broker=broker,
            binary_audio=True,
            actor="owner",
            initial_mode="active",
        )
    )

    # 确实轮换到了第二个 interaction_id，且旧连接收到了 interaction.complete
    assert len(upstream_boxes) == 2
    assert any(m.get("event_type") == "interaction.complete" for m in upstream_boxes[0].sent)
    # 迟到工具被彻底隔离
    assert tool_calls == []
    # 新连接正常工作：上行音频成功发送，下行音频成功回传到浏览器，会话未因轮换提前退出
    assert any(m.get("event_type") == "input.audio.append" for m in upstream_boxes[1].sent)
    assert browser_ws.sent_bytes == [b"\x07\x08\x09\x0a\x0b\x0c"]
    readies = [m for m in browser_ws.sent_json if m.get("type") == "ready"]
    assert len(readies) == 2 and readies[1]["activation_gen"] > readies[0]["activation_gen"]


def test_standby_drops_audio_and_isolates_activation_gen_and_tool_idempotency(engine, monkeypatch):
    broker = AIActionBroker()
    monkeypatch.setattr(gl, "get_gemini_api_key", lambda: "AIzaFakeTestKey1234567890")
    monkeypatch.setattr(gl, "_persist_ai_turn", lambda *a, **kw: None)

    tool_exec_calls: list[tuple[str, dict]] = []

    def fake_tool(_eng, _news, _broker, _run_id, fname, fargs):
        tool_exec_calls.append((fname, dict(fargs)))
        return {"ok": True, "val": 42}

    monkeypatch.setattr(gl, "_exec_tool_inproc", fake_tool)

    created_ids = ["v1_int_1", "v1_int_2"]
    upstream_boxes: list[_FakeUpstreamWS] = []

    async def fake_create(*a, **kw):
        return created_ids.pop(0)

    async def fake_connect(_key, iid, **kw):
        ws = _FakeUpstreamWS(
            [
                # 待命期间迟到工具调用必须被丢弃
                {"event_type": "function_call", "call_id": "late_0", "name": "get_account_summary", "arguments": {}},
                # 激活后：正常转录 + 过滤 <=4 字节全零块 + 工具幂等重复 call_id + idle
                {"_delay": 0.04, "event_type": "output.transcript.start", "transcript_id": "t1", "source": "model"},
                {"event_type": "output.transcript.delta", "transcript_id": "t1", "text": "临时", "transcription_type": "interim"},
                {"event_type": "output.transcript.delta", "transcript_id": "t1", "text": "你好", "transcription_type": "final"},
                {"event_type": "output.audio.start", "stream_id": "a1", "mime_type": "audio/pcm;rate=24000"},
                {"event_type": "output.audio.append", "stream_id": "a1", "data": base64.b64encode(b"\x00\x00\x00\x00").decode()},
                {"event_type": "output.audio.append", "stream_id": "a1", "data": base64.b64encode(b"\x01\x02\x03\x04\x05\x06").decode()},
                {"event_type": "function_call", "call_id": "c1", "name": "get_account_summary", "arguments": {}},
                {"_delay": 0.02, "event_type": "function_call", "call_id": "c1", "name": "get_account_summary", "arguments": {}},
                {"_delay": 0.02, "event_type": "interaction.status_update", "status": "idle"},
            ]
        )
        upstream_boxes.append(ws)
        return ws

    monkeypatch.setattr(gli, "create_live_interaction", fake_create)
    monkeypatch.setattr(gli, "connect_live_interaction_ws", fake_connect)

    browser_ws = _FakeBrowserWS(
        [
            # 待命态发音频与文本：必须全部物理丢弃，零转发到上游
            {"bytes": b"\x01\x02\x03\x04"},
            {"text": json.dumps({"type": "text", "text": "standby_should_drop"})},
            # 激活进入 gen=1，带上下文
            {"_delay": 0.02, "text": json.dumps({"type": "activate", "context": {"page": "positions", "symbol": "NVDA"}})},
            {"_delay": 0.02, "bytes": b"\x10\x20\x30\x40"},
            # 等待工具与下行事件处理完后回落 standby，再二次激活 gen=2，最后关闭
            {"_delay": 0.14, "text": json.dumps({"type": "standby"})},
            {"_delay": 0.02, "text": json.dumps({"type": "activate"})},
            {"_delay": 0.02, "text": json.dumps({"type": "close"})},
        ]
    )

    asyncio.run(
        gli.run_gemini_live_interactions_ws(
            browser_ws,
            engine=engine,
            news_service=None,
            ai_broker=broker,
            binary_audio=True,
            actor="owner",
            initial_mode="standby",
        )
    )

    up = upstream_boxes[0]
    # 待命期的音频和文本均未发往上游；仅激活后的 1 帧音频发往上游
    audio_sent = [m for m in up.sent if m.get("event_type") == "input.audio.append"]
    assert len(audio_sent) == 1 and base64.b64decode(audio_sent[0]["data"]) == b"\x10\x20\x30\x40"
    assert not any(m.get("event_type") == "input" for m in up.sent)
    # 静默上下文通过 interaction.update 更新
    assert any(m.get("event_type") == "interaction.update" and "NVDA" in m.get("system_instruction", "") for m in up.sent)
    # 工具仅真正执行 1 次（待命期的 late_0 被丢弃，重复 c1 走幂等缓存不重跑）
    assert len(tool_exec_calls) == 1 and tool_exec_calls[0][0] == "get_account_summary"
    fn_results = [m for m in up.sent if m.get("event_type") == "function_result" and m.get("call_id") == "c1"]
    assert len(fn_results) == 2
    assert all("scheduling" not in m for m in fn_results)
    # 结束时发送 interaction.complete 销毁上游会话
    assert any(m.get("event_type") == "interaction.complete" for m in up.sent)

    # 下行：过滤了 4 字节全零块，只收到 6 字节真实音频；收到两次不同代次 ready；仅 final 转录转发
    assert browser_ws.sent_bytes == [b"\x01\x02\x03\x04\x05\x06"]
    readies = [m for m in browser_ws.sent_json if m.get("type") == "ready"]
    assert len(readies) == 2 and readies[1]["activation_gen"] > readies[0]["activation_gen"]
    bot_trs = [m["text"] for m in browser_ws.sent_json if m.get("type") == "bot_transcript"]
    assert bot_trs == ["你好"]


def test_routes_ai_live_ticket_and_bidi_standby_rejection(engine, monkeypatch):
    app = create_app(engine)
    client = TestClient(app)
    client.cookies.set("ibkr_panel_token", engine.cfg.panel_token)

    monkeypatch.setenv("IBKR_ENGINE_GEMINI_LIVE_PROTOCOL", "bidi")
    st = client.get("/api/ai/status").json()
    assert st["gemini_live_protocol"] == "bidi" and st["gemini_live_preconnect"] is False

    # 缺票据被 4403 拒绝
    with pytest.raises(Exception):
        with client.websocket_connect("/api/ai/live-ws?audio=bin&mode=active"):
            pass

    # bidi 模式下请求 mode=standby 必须被 4400 拒绝
    tok = st["csrf_token"]
    tk = client.post("/api/ai/live-ticket", json={}, headers={"X-CSRF-Token": tok}).json()["ticket"]
    with pytest.raises(Exception):
        with client.websocket_connect(f"/api/ai/live-ws?ticket={tk}&audio=bin&mode=standby"):
            pass


PRECONNECT_RUNNER = r"""
let vis = "visible";
let timers = [];
let tickets = 0;
let createdWs = [];
let channels = [];
global.BroadcastChannel = class {
  constructor(name) { this.name = name; this.onmessage = null; channels.push(this); }
  postMessage(data) { channels.forEach((c) => { if (c !== this && c.onmessage) c.onmessage({ data }); }); }
};
global.WebSocket = class {
  constructor(url) {
    this.url = url; this.readyState = 1; this.sent = []; this.closed = false;
    createdWs.push(this);
  }
  send(d) { this.sent.push(JSON.parse(d)); }
  close() { this.closed = true; this.readyState = 3; if (this.onclose) this.onclose({}); }
};
global.setTimeout = (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t; };
global.clearTimeout = (t) => { if (t) t.cleared = true; };
let visListeners = [];
global.document = {
  get visibilityState() { return vis; },
  addEventListener: (ev, fn) => { if (ev === "visibilitychange") visListeners.push(fn); },
};
global.location = { protocol: "http:", host: "127.0.0.1:8787" };
global.window = global;
global.addEventListener = () => {};
global.fetch = (url) => {
  if (url === "/api/ai/live-ticket") {
    tickets += 1;
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, ticket: "tk_" + tickets }) });
  }
  return Promise.resolve({ ok: true, json: () => Promise.resolve({ gemini_live_ready: true, gemini_live_preconnect: true }) });
};
require(process.argv[1]);
const P = global.DeskAILivePreconnect;
P.configure({ gemini_live_ready: true, gemini_live_preconnect: true });
setImmediate(() => setImmediate(() => {
  const ws1 = createdWs[0];
  ws1.onmessage({ data: JSON.stringify({ type: "standby_ready", model: "gemini-live-1" }) });
  const hand = P.takeover({ page: "positions" });
  const activated = !!(hand && hand.ws === ws1 && hand.sendActivate());
  const parked = P.park(ws1);
  ws1.onmessage({ data: JSON.stringify({ type: "standby_ready", model: "gemini-live-1" }) });
  // 切后台超 5 分钟自动释放
  vis = "hidden";
  visListeners.forEach((fn) => fn());
  const bgTimer = timers.find((t) => !t.cleared && t.ms === 300000);
  if (bgTimer) bgTimer.fn();
  console.log(JSON.stringify({
    tickets,
    urlHasStandby: ws1.url.includes("mode=standby") && ws1.url.includes("ticket=tk_1"),
    activated,
    sentTypes: ws1.sent.map((x) => x.type),
    parked,
    bgReleased: ws1.closed,
  }));
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node")
def test_ai_live_preconnect_frontend_vm_lifecycle():
    res = subprocess.run(
        ["node", "-e", PRECONNECT_RUNNER, str(WEB / "static" / "ai-live-preconnect.js")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["tickets"] == 1
    assert data["urlHasStandby"] is True
    assert data["activated"] is True
    assert data["parked"] is True
    assert data["sentTypes"] == ["activate", "standby", "close"]
    assert data["bgReleased"] is True


AI_CHAT_BOOT_RUNNER = r"""
let booted = 0;
let menuOpened = 0;
const noop = () => {};
const fakeEl = () => ({
  addEventListener: noop,
  removeEventListener: noop,
  setAttribute: noop,
  getAttribute: () => "",
  classList: { add: noop, remove: noop, toggle: noop, contains: () => false },
  style: {},
  value: "",
  innerHTML: "",
  textContent: "",
  querySelector: () => null,
  querySelectorAll: () => [],
  closest: () => null,
});
global.window = global;
global.localStorage = { getItem: () => null, setItem: noop, removeItem: noop };
global.sessionStorage = { getItem: () => null, setItem: noop, removeItem: noop };
global.location = { hash: "", protocol: "http:", host: "127.0.0.1:8787" };
global.navigator = { userAgent: "node" };
global.addEventListener = noop;
global.document = {
  readyState: "complete",
  visibilityState: "visible",
  getElementById: (id) => (id === "ai-drawer" ? fakeEl() : null),
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener: noop,
  createElement: fakeEl,
};
global.DeskAILivePreconnect = {
  boot: () => { booted += 1; },
  configure: noop,
  setModelMenu: () => { menuOpened += 1; },
};
global.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
require(process.argv[1]);
console.log(JSON.stringify({ booted, menuOpened }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node")
def test_ai_chat_bind_boots_preconnect_at_top_level():
    """F3：ai-chat.js bind() 顶层即调用 DeskAILivePreconnect.boot，无需先展开模型菜单。"""
    res = subprocess.run(
        ["node", "-e", AI_CHAT_BOOT_RUNNER, str(WEB / "static" / "ai-chat.js")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["booted"] == 1 and data["menuOpened"] == 0
