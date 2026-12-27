"""Gemini Live AudioWorklet 双工音频管线、WS 协议安全边界、detail-200 退避与归档时间格式全覆盖测试。"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from ibkr_engine import gemini_live
from ibkr_engine.ai_actions import AIActionBroker
from ibkr_engine.config import load_config
from ibkr_engine.constants import TAILSCALE_USER_LOGIN_HEADER
from ibkr_engine.ib import detail_feed as df_mod
from ibkr_engine.ib.detail_feed import BACKOFF_CONTRACT_SEC, DetailFeed
from ibkr_engine.ib.pacing import RequestMonitor
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.mcp_readonly import TOOLS
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


class _FakeRecv:
    def __init__(self, feed: DetailFeed, *, sync_error_on: set[str] | None = None, sync_msg: str = "未找到该请求的证券定义"):
        self.feed = feed
        self.sync_error_on = sync_error_on or set()
        self.sync_msg = sync_msg
        self._seq = 1000
        self.calls: list[tuple[str, tuple]] = []

    def next_req(self) -> int:
        self._seq += 1
        return self._seq

    def contract(self, sym: str, con_id: int = 0, exchange: str = "SMART", primary_exchange: str = ""):
        return SimpleNamespace(
            symbol=sym,
            conId=con_id,
            exchange=exchange,
            primaryExchange=primary_exchange,
        )

    def send(self, method: str, *args, now: float = 0.0) -> bool:
        self.calls.append((method, args))
        if method in self.sync_error_on:
            req_id = int(args[0])
            self.feed.on_error_with_label(req_id, 200, self.sync_msg)
        return True


class _FakeGws:
    """可编程假上游 Gemini Live WebSocket 连接。"""

    def __init__(
        self,
        incoming: list[dict | BaseException] | None = None,
        *,
        setup_responses: list[dict | BaseException] | None = None,
        on_send=None,
    ) -> None:
        self.sent: list[dict] = []
        self.closed = False
        self.close_calls = 0
        self._on_send = on_send
        self._setup_queue: asyncio.Queue = asyncio.Queue()
        self._in_queue: asyncio.Queue = asyncio.Queue()
        for item in setup_responses or [{"setupComplete": {}}]:
            self._setup_queue.put_nowait(item)
        for item in incoming or []:
            self._in_queue.put_nowait(item)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def send(self, raw: str) -> None:
        obj = json.loads(raw)
        self.sent.append(obj)
        if self._on_send is not None:
            res = self._on_send(obj, self)
            if asyncio.iscoroutine(res):
                await res

    async def recv(self) -> str:
        self._loop = asyncio.get_running_loop()
        item = await self._setup_queue.get()
        if isinstance(item, BaseException):
            raise item
        return json.dumps(item)

    async def close(self) -> None:
        self.closed = True
        self.close_calls += 1
        self._in_queue.put_nowait(StopAsyncIteration())

    def push_upstream(self, item: dict | BaseException) -> None:
        # 测试线程调用：asyncio.Queue 不跨线程，直接 put 不会唤醒已休眠的事件循环，消息会一直没人处理
        self._loop.call_soon_threadsafe(self._in_queue.put_nowait, item)

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        item = await self._in_queue.get()
        if isinstance(item, StopAsyncIteration):
            raise StopAsyncIteration
        if isinstance(item, BaseException):
            raise item
        return json.dumps(item)


# ---------------------------------------------------------------------------
# 1. detail-200 退避、登记时序、合约解锁、告警有界聚合与归档时间格式
# ---------------------------------------------------------------------------


def test_detail_feed_sync_200_no_ghost_inflight_and_long_backoff():
    from ibkr_engine.ib.detail_feed import BACKOFF_NO_SEC_DEF_PERSIST_SEC

    now_box = [100.0]
    wall_box = [1700000000.0]
    feed = DetailFeed(
        None,
        clock=lambda: now_box[0],
        wall=lambda: wall_box[0],
        secdef_healthy=lambda: False,
    )
    rec = _FakeRecv(feed, sync_error_on={"reqHistoricalData"})

    feed.queue_daily_bars(["AES"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])

    # 同步 200 回调后不得留有幽灵在途请求，req_label 也必须已清理
    assert feed.open_hist_ids() == []
    assert rec.calls and rec.calls[0][0] == "reqHistoricalData"
    req_id = int(rec.calls[0][1][0])
    assert feed.req_label(req_id) == ""

    # secdef 不健康时仅走 3600s 暂态退避：3599s 内不再重试；满 3600s 才重试
    now_box[0] = 100.0 + BACKOFF_CONTRACT_SEC - 1.0
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])
    assert len(rec.calls) == 1

    now_box[0] = 100.0 + BACKOFF_CONTRACT_SEC
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])
    assert len(rec.calls) == 2

    # secdef 健康时对精准 code=200（退市如 AES）持久化 24h 负缓存，3600s 后也不打网关
    healthy_feed = DetailFeed(
        None,
        clock=lambda: now_box[0],
        wall=lambda: wall_box[0],
        secdef_healthy=lambda: True,
    )
    rec2 = _FakeRecv(healthy_feed, sync_error_on={"reqHistoricalData"})
    healthy_feed.queue_daily_bars(["AES"])
    healthy_feed.pump(rec2.send, rec2.next_req, rec2.contract, now=now_box[0])
    assert len(rec2.calls) == 1
    now_box[0] += BACKOFF_CONTRACT_SEC + 10.0
    wall_box[0] += BACKOFF_CONTRACT_SEC + 10.0
    healthy_feed.pump(rec2.send, rec2.next_req, rec2.contract, now=now_box[0])
    assert len(rec2.calls) == 1
    now_box[0] += BACKOFF_NO_SEC_DEF_PERSIST_SEC
    wall_box[0] += BACKOFF_NO_SEC_DEF_PERSIST_SEC
    healthy_feed.queue_daily_bars(["AES"])
    healthy_feed.pump(rec2.send, rec2.next_req, rec2.contract, now=now_box[0])
    assert len(rec2.calls) == 2


def test_detail_feed_200_bilingual_all_branches_and_contract_unlock_isolation():
    now_box = [1000.0]
    feed = DetailFeed(None, clock=lambda: now_box[0], wall=lambda: 1700000000.0)
    rec = _FakeRecv(feed)

    # 1) bars / stream / xbar（含夜盘）均按 3600s 退避且标签准确（含 3 元组 xbar）
    feed.want("AES", con_id=111, now=now_box[0], chart="5m", use_rth=0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])

    stream_req = next(c[1][0] for c in rec.calls if c[0] == "reqMktData")
    xbar_req = next(c[1][0] for c in rec.calls if c[0] == "reqHistoricalData")
    assert feed.req_label(stream_req) == "AES(stream)"
    assert feed.req_label(xbar_req).startswith("AES(xbar:")

    handled_s, lbl_s = feed.on_error_with_label(stream_req, 200, "未找到该请求的证券定义")
    handled_x, lbl_x = feed.on_error_with_label(xbar_req, 200, "No security definition has been found")
    assert handled_s and lbl_s == "AES(stream)"
    assert handled_x and lbl_x.startswith("AES(xbar:")

    # 相同 con_id 重复 want() 不绕过 3600s 退避
    now_box[0] += 100.0
    feed.want("AES", con_id=111, now=now_box[0], chart="5m", use_rth=0)
    prev_calls = len(rec.calls)
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])
    assert len([c for c in rec.calls[prev_calls:] if c[0] in {"reqMktData", "reqHistoricalData"}]) == 0

    # 为 EARLY 扩展轨构造独立 200 退避，并验证 SMART 纠正 con_id 只解锁 SMART、不解冻扩展轨
    st = feed._get("AES")
    ovn_extra = st.extras[f"{st.active_key}|early"]
    ovn_extra.retry_at = now_box[0] + BACKOFF_CONTRACT_SEC

    feed.want("AES", con_id=222, now=now_box[0], chart="5m", use_rth=0)
    assert st.stream_retry_at == 0.0
    assert st.extras[st.active_key].retry_at == 0.0
    assert ovn_extra.retry_at > now_box[0]  # 扩展轨退避不受影响

    # 断线重连 reset_requests 不清空 *_retry_at
    st.bars_retry_at = now_box[0] + BACKOFF_CONTRACT_SEC
    feed.reset_requests()
    assert st.bars_retry_at > now_box[0]

    # iv_bars_req 60s 超时对称清理
    feed.queue_daily_bars([])
    feed._iv_wanted = ["NVDA"]
    nv = feed._get("NVDA")
    nv.bars = [{"date": "2026-12-04", "close": 140.0}]
    nv.iv_bars_req = 9999
    nv.iv_bars_sent = now_box[0] - 65.0
    feed._by_req[9999] = ("NVDA", "ivbars")
    feed.pump(rec.send, rec.next_req, rec.contract, now=now_box[0])
    assert nv.iv_bars_req is None
    assert 9999 not in feed._by_req


def test_pacing_bounded_alarm_aggregation():
    mon = RequestMonitor()
    mon.note_error(200, key="detail-200", message="详情页请求 AES(bars) req=1：200", detail_label="AES(bars)")
    mon.note_error(200, key="detail-200", message="详情页请求 XYZ(stream) req=2：200", detail_label="XYZ(stream)")
    alarms = mon.snapshot()["alarms"]
    detail_alarms = [a for a in alarms if a["key"] == "detail-200"]
    assert len(detail_alarms) == 1
    assert detail_alarms[0]["count"] == 2
    assert "AES(bars)" in detail_alarms[0]["message"]
    assert "XYZ(stream)" in detail_alarms[0]["message"]

    for i in range(10):
        mon.note_error(200, key="detail-200", message="x", detail_label=f"S{i}(bars)")
    assert len(detail_alarms[0]["_labels"]) <= 6


def test_archive_timestamp_formatter_node_vm():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const window = { localStorage: { getItem: () => null, setItem() {} } };
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const H = window.DeskOrdersHelper;
assert.strictEqual(H.fmtTimeShort("20261205 22:03:40 US/Eastern"), "12-05 22:03:40");
assert.strictEqual(H.fmtTimeShort("2026-12-05T22:03:40Z"), "12-05 22:03:40");
assert.strictEqual(H.fmtTimeShort(""), "--");
console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC / "desk-books-orders.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


# ---------------------------------------------------------------------------
# 2. Gemini Live 后端 WS 协议、握手降级、限流、慢工具并发与安全门禁
# ---------------------------------------------------------------------------


def test_live_ws_endpoint_headers_redaction_and_tool_catalog():
    assert "google.ai.generativelanguage.v1beta" in gemini_live.GEMINI_WS_BASE
    assert gemini_live.GEMINI_WS_BASE == (
        "wss://generativelanguage.googleapis.com/ws/"
        "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
    )
    decls = gemini_live.build_gemini_function_declarations()
    assert {d["name"] for d in decls} == ({t["name"] for t in TOOLS} | {gemini_live.LIVE_END_SESSION_TOOL_NAME})
    assert len(decls) == 28
    rest_decls = gemini_live.build_gemini_function_declarations(for_live=False)
    assert gemini_live.LIVE_END_SESSION_TOOL_NAME not in {d["name"] for d in rest_decls}
    assert len(rest_decls) == 27

    leak = "https://x.test/ws?key=AIzaSySecret123456789&ticket=tk_abc987"
    redacted = gemini_live._redact_live_err(leak)
    assert "AIzaSySecret" not in redacted
    assert "tk_abc987" not in redacted


def test_live_ws_handshake_compression_fallback_and_binary_json_parity(engine, monkeypatch):
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaSecretLiveTestKey999")
    monkeypatch.setattr(gemini_live, "_CACHED_LIVE_MODEL", "")

    async def _fake_resolve(_k: str) -> str:
        return "models/gemini-4-live"

    monkeypatch.setattr(gemini_live, "resolve_live_model", _fake_resolve)

    connect_calls: list[dict] = []
    created_gws: list[_FakeGws] = []

    async def _fake_connect(url: str, **kwargs):
        connect_calls.append({"url": url, "kwargs": kwargs})
        idx = len(connect_calls)
        if idx == 1:
            # 第 1 次开启 compression，上游回不支持 compression 报错
            g = _FakeGws(setup_responses=[{"error": "Unknown name contextWindowCompression"}])
            created_gws.append(g)
            return g
        # 第 2 次同模型自动降级无 compression 并返回 setupComplete={}
        g = _FakeGws(setup_responses=[{"setupComplete": {}}])
        created_gws.append(g)
        return g

    monkeypatch.setattr(gemini_live.websockets, "connect", _fake_connect)

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    t1 = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]

    with client.websocket_connect(f"/api/ai/live-ws?ticket={t1}&audio=bin", headers={"Origin": "http://testserver"}) as ws:
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["audio_fmt"] == "bin"
        assert ready["tools_count"] == 28
        assert ready["compression"] is False
        assert ready["input_sample_rate"] == 16000
        assert ready["output_sample_rate"] == 24000

        # 验证鉴权走 Header 而不进 URL，且首次失败的连接被关闭
        assert "AIza" not in connect_calls[0]["url"]
        assert connect_calls[1]["kwargs"]["additional_headers"]["x-goog-api-key"] == "AIzaSecretLiveTestKey999"
        assert created_gws[0].closed is True

        # 合法二进制 PCM（2B 与 65536B）透传，1B 奇数字节被丢弃不透传
        gws = created_gws[1]
        ws.send_bytes(b"\x01")  # 1 字节非法奇长 -> 丢弃
        ws.send_bytes(b"\x01\x02\x03\x04")
        ws.send_json({"type": "audio_stream_end"})
        time.sleep(0.05)

        pcm_msgs = [m for m in gws.sent if isinstance(m.get("realtimeInput"), dict) and "audio" in m["realtimeInput"]]
        end_msgs = [m for m in gws.sent if isinstance(m.get("realtimeInput"), dict) and m["realtimeInput"].get("audioStreamEnd") is True]
        assert len(pcm_msgs) == 1
        assert base64.b64decode(pcm_msgs[0]["realtimeInput"]["audio"]["data"]) == b"\x01\x02\x03\x04"
        assert len(end_msgs) == 1

        # 下行：非 audio/pcm 忽略，audio/pcm;rate=16000 发 audio_meta + binary bytes，goAway 透传
        gws.push_upstream({"goAway": {"timeLeft": "45s"}})
        gws.push_upstream(
            {
                "serverContent": {
                    "modelTurn": {
                        "parts": [
                            {"inlineData": {"mimeType": "text/plain", "data": base64.b64encode(b"bad").decode()}},
                            {"inlineData": {"mimeType": "audio/pcm;rate=16000", "data": base64.b64encode(b"\x10\x20\x30\x40").decode()}},
                        ]
                    }
                }
            }
        )
        ev_go = ws.receive_json()
        assert ev_go == {"type": "go_away", "time_left": "45s"}
        ev_meta = ws.receive_json()
        assert ev_meta == {"type": "audio_meta", "sample_rate": 16000}
        raw_out = ws.receive_bytes()
        assert raw_out == b"\x10\x20\x30\x40"


def test_live_ws_frame_limits_reject_zero_upstream_and_auth_no_accept(engine, monkeypatch):
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaSecretLiveTestKey999")
    monkeypatch.setattr(gemini_live, "resolve_live_model", lambda _k: asyncio.sleep(0, result="models/gemini-4-live"))

    upstream_calls = 0

    async def _count_connect(url: str, **kwargs):
        nonlocal upstream_calls
        upstream_calls += 1
        return _FakeGws()

    monkeypatch.setattr(gemini_live.websockets, "connect", _count_connect)

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    # 1) 非法 audio 参数、缺票、跨站 Origin 必须在 accept() 前拒绝且 0 次上游连接
    for path, hdrs in [
        ("/api/ai/live-ws?ticket=x&audio=bad", {"Origin": "http://testserver"}),
        ("/api/ai/live-ws?audio=bin", {"Origin": "http://testserver"}),
        ("/api/ai/live-ws?ticket=forged&audio=bin", {"Origin": "https://evil.example"}),
    ]:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(path, headers=hdrs):
                pass
    assert upstream_calls == 0

    # 2) 超限二进制（65537B）与超限 JSON audio（65537B）均关闭 1009 且上游转发为 0
    for mode_qs, send_fn in [
        ("bin", lambda ws: ws.send_bytes(b"\x00" * 65537)),
        ("json", lambda ws: ws.send_json({"type": "audio", "data": base64.b64encode(b"\x00" * 65537).decode()})),
    ]:
        gws_holder: list[_FakeGws] = []

        async def _ok_connect(url: str, **kwargs):
            g = _FakeGws()
            gws_holder.append(g)
            return g

        monkeypatch.setattr(gemini_live.websockets, "connect", _ok_connect)
        tk = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
        with client.websocket_connect(f"/api/ai/live-ws?ticket={tk}&audio={mode_qs}", headers={"Origin": "http://testserver"}) as ws:
            assert ws.receive_json()["type"] == "ready"
            send_fn(ws)
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 1009
        assert not [m for m in gws_holder[0].sent if "realtimeInput" in m]


def test_live_ws_slow_tool_does_not_block_interrupted_and_concurrency_cap(engine, fake, monkeypatch):
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaSecretLiveTestKey999")
    monkeypatch.setattr(gemini_live, "resolve_live_model", lambda _k: asyncio.sleep(0, result="models/gemini-4-live"))

    tool_gate = threading.Event()
    slow_started = threading.Event()

    def _slow_exec(eng, news, broker, rid, name, args):
        if name == "account_overview":
            slow_started.set()
            tool_gate.wait(timeout=2.0)
            return {"ok": True}
        return gemini_live.exec_ai_tool(eng, news, broker, rid, name, args)

    monkeypatch.setattr(gemini_live, "_exec_tool_inproc", _slow_exec)

    gws_box: list[_FakeGws] = []

    async def _connect(url: str, **kwargs):
        g = _FakeGws()
        gws_box.append(g)
        return g

    monkeypatch.setattr(gemini_live.websockets, "connect", _connect)

    app = create_app(engine)
    broker: AIActionBroker = app.state.ai_broker
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    # 先验证 persistent run 不被 600s 周期 GC 误删
    rid, _ = broker.start_run(session_id="lv_keep", provider="models/gemini-4-live", persistent=True)
    with broker._lock:
        broker._runs[rid]["created_at"] = time.monotonic() - 900.0
        broker._gc_locked(time.monotonic())
        assert rid in broker._runs
    broker.finish_run(rid)

    # 验证并发限额：先占满同一 actor 2 路名额，第 3 路返回 4429 且不连上游
    from ibkr_engine.web.auth import panel_actor
    cur_actor = panel_actor(engine.cfg)
    assert broker.acquire_live_session("lv_hold_1", actor=cur_actor)[0]
    assert broker.acquire_live_session("lv_hold_2", actor=cur_actor)[0]
    tk_cap = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    before_cnt = len(gws_box)
    with client.websocket_connect(f"/api/ai/live-ws?ticket={tk_cap}&audio=bin", headers={"Origin": "http://testserver"}) as ws:
        err = ws.receive_json()
        assert err["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == 4429
    assert len(gws_box) == before_cnt
    broker.release_live_session("lv_hold_1")
    broker.release_live_session("lv_hold_2")

    # 慢工具阻塞期间 interrupted 必须毫秒级转发且不触发真实报单
    tk = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/live-ws?ticket={tk}&audio=bin", headers={"Origin": "http://testserver"}) as ws:
        assert ws.receive_json()["type"] == "ready"
        gws = gws_box[-1]
        gws.push_upstream({"toolCall": {"functionCalls": [{"id": "c1", "name": "account_overview", "args": {}}]}})
        assert ws.receive_json() == {"type": "tool_call", "tool": "account_overview"}
        assert slow_started.wait(timeout=1.5)
        gws.push_upstream({"serverContent": {"interrupted": True}})
        # 工具仍在 wait，interrupted 必须立刻到达！
        assert ws.receive_json() == {"type": "interrupted"}
        tool_gate.set()
        time.sleep(0.05)
        assert any("toolResponse" in m for m in gws.sent)
    assert getattr(fake, "placed_orders", []) == []


# ---------------------------------------------------------------------------
# 3. 前端 AudioWorklet DSP、控制流代际隔离与静音防竞态（Node VM）
# ---------------------------------------------------------------------------


def test_frontend_worklet_dsp_ringbuffer_overflow_and_drain_vm():
    node = shutil.which("node")
    assert node
    worklet_js = STATIC / "ai-live-worklet.js"

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const workletSrc = fs.readFileSync(process.argv[1], "utf8");

function loadProcessors(sr) {
  const registered = {};
  const ctx = {
    sampleRate: sr,
    AudioWorkletProcessor: class {
      constructor() {
        this.port = {
          posted: [],
          onmessage: null,
          postMessage(msg, transfer) {
            this.posted.push({ msg, transfer });
          },
        };
      }
    },
    registerProcessor(name, cls) { registered[name] = cls; },
    Math, Number, Uint8Array, Float32Array, Int16Array, ArrayBuffer, isFinite,
  };
  vm.createContext(ctx);
  vm.runInContext(workletSrc, ctx);
  return registered;
}

// 1) 44.1 / 48 / 96 kHz 连续 10 秒稳态输出样本数精度 + 1kHz vs 12kHz 抗混叠 + DC 抑制
for (const sr of [44100, 48000, 96000]) {
  const reg = loadProcessors(sr);
  const cap = new reg["hetian-capture-processor"]({ processorOptions: { inputSampleRate: sr } });
  const totalIn = sr * 10;
  let emittedFrames = 0;
  const blk = new Float32Array(128);
  for (let off = 0; off < totalIn; off += 128) {
    const len = Math.min(128, totalIn - off);
    for (let i = 0; i < len; i++) blk[i] = 0.5 * Math.sin(2 * Math.PI * 1000 * (off + i) / sr);
    cap.process([[blk.subarray(0, len)]]);
    while (cap.port.posted.length) {
      const ev = cap.port.posted.shift();
      if (ev.msg.type === "pcm") {
        assert.strictEqual(ev.msg.buffer.byteLength, 1280);
        emittedFrames++;
      }
    }
  }
  const outSamples = emittedFrames * 640;
  assert(Math.abs(outSamples - 160000) <= 640, `${sr}Hz 输出样本偏差过大: ${outSamples}`);
}

// DC 抑制 & 12kHz 阻带衰减
{
  const reg = loadProcessors(48000);
  const capDc = new reg["hetian-capture-processor"]({ processorOptions: { inputSampleRate: 48000 } });
  const dcBlk = new Float32Array(128).fill(0.5);
  let lastRms = 1;
  for (let k = 0; k < 200; k++) {
    capDc.process([[dcBlk]]);
    while (capDc.port.posted.length) {
      const ev = capDc.port.posted.shift();
      if (ev.msg.type === "pcm") lastRms = ev.msg.rms;
    }
  }
  assert(lastRms < 0.03, "DC 直流未被高通抑制: " + lastRms);

  function measureFreqRms(freq) {
    const cap = new reg["hetian-capture-processor"]({ processorOptions: { inputSampleRate: 48000 } });
    const blk = new Float32Array(128);
    let rms = 0;
    for (let off = 0; off < 48000; off += 128) {
      for (let i = 0; i < 128; i++) blk[i] = Math.sin(2 * Math.PI * freq * (off + i) / 48000);
      cap.process([[blk]]);
      while (cap.port.posted.length) {
        const ev = cap.port.posted.shift();
        if (ev.msg.type === "pcm") rms = ev.msg.rms;
      }
    }
    return rms;
  }
  const rms1k = measureFreqRms(1000);
  const rms12k = measureFreqRms(12000);
  assert(rms1k > 0.65 && rms12k < rms1k * 0.25, `抗混叠衰减不足: 1k=${rms1k}, 12k=${rms12k}`);
}

// 2) PlaybackProcessor：40ms 短句 drain、超容丢最旧、连续 clear + 新包无 NaN
{
  const reg = loadProcessors(48000);
  const pb = new reg["hetian-playback-processor"]({
    processorOptions: { outputSampleRate: 48000, inputSampleRate: 24000, ringCapacity: 4096 },
  });
  // 40ms @ 24kHz = 960 样本（小于 60ms=1440 预缓冲），收到 drain 必须立刻播完
  const shortBytes = new Uint8Array(960 * 2);
  for (let i = 0; i < 960; i++) {
    const iv = 8000;
    shortBytes[i * 2] = iv & 0xff;
    shortBytes[i * 2 + 1] = (iv >> 8) & 0xff;
  }
  pb.port.onmessage({ data: { type: "pcm16", buffer: shortBytes.buffer } });
  pb.port.onmessage({ data: { type: "drain" } });
  const out = new Float32Array(128);
  let nonZero = 0;
  for (let k = 0; k < 40; k++) {
    pb.process([], [[out]]);
    for (let s of out) {
      assert(Number.isFinite(s), "输出出现 NaN/Infinity");
      if (Math.abs(s) > 0.01) nonZero++;
    }
  }
  assert(nonZero > 500, "40ms 短句 drain 未播出来: " + nonZero);

  // 超容量（写入 6000 > 4096）：必须丢掉最旧且计入 overflowDropped
  const big = new Float32Array(6000).fill(0.25);
  pb.port.onmessage({ data: { type: "f32", samples: big } });
  assert(pb._overflowDropped > 0 && pb._count === 4096);

  // 连续两次 clear 并立即来新音频：无 NaN，且旧轮样本被清零
  pb.process([], [[out]]);
  pb.port.onmessage({ data: { type: "clear" } });
  pb.port.onmessage({ data: { type: "clear" } });
  assert.strictEqual(pb._count, 0);
  const nextWave = new Float32Array(2000).fill(0.4);
  pb.port.onmessage({ data: { type: "f32", samples: nextWave } });
  for (let k = 0; k < 20; k++) {
    pb.process([], [[out]]);
    for (let s of out) assert(Number.isFinite(s));
  }
}

console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(worklet_js)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_frontend_live_session_races_mute_epoch_and_fallback_vm():
    node = shutil.which("node")
    assert node
    audio_js = STATIC / "ai-live-audio.js"
    chat_js = STATIC / "ai-chat.js"

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function makeEl(tag, id) {
  const el = {
    tagName: tag || "DIV",
    id: id || "",
    className: "",
    children: [],
    style: {},
    attrs: {},
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _innerHTML: "",
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, on) { if (on === undefined) { if (this._set.has(c)) this._set.delete(c); else this._set.add(c); } else if (on) this._set.add(c); else this._set.delete(c); },
      contains(c) { return this._set.has(c); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(ch) { this.children.push(ch); return ch; },
    remove() {},
    addEventListener() {},
    closest() { return null; },
    querySelector(sel) {
      if (sel.startsWith("#")) return byId[sel.slice(1)] || null;
      return makeEl("DIV");
    },
    querySelectorAll() { return []; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return el._innerHTML; },
    set(v) {
      el._innerHTML = String(v);
      if (el.id === "ai-live-bar" && v) {
        // 挂载固定骨架子元素供后续原地更新引用校验
        byId["ai-live-status"] = makeEl("SPAN", "ai-live-status");
        byId["ai-live-mode"] = makeEl("SPAN", "ai-live-mode");
        byId["ai-live-meter"] = makeEl("SPAN", "ai-live-meter");
        for (let i = 0; i < 5; i++) byId["ai-live-meter"].children.push(makeEl("I"));
        byId["ai-live-drop"] = makeEl("SPAN", "ai-live-drop");
        byId["ai-live-cap"] = makeEl("DIV", "ai-live-cap");
        byId["ai-live-mute"] = makeEl("BUTTON", "ai-live-mute");
        byId["ai-live-expand"] = makeEl("BUTTON", "ai-live-expand");
        byId["ai-live-stop"] = makeEl("BUTTON", "ai-live-stop");
      }
    },
  });
  return el;
}

const byId = {
  "ai-mask": makeEl("DIV", "ai-mask"),
  "ai-drawer": makeEl("ASIDE", "ai-drawer"),
  "ai-sheet": makeEl("DIV", "ai-sheet"),
  "ai-log": makeEl("DIV", "ai-log"),
  "ai-q": makeEl("TEXTAREA", "ai-q"),
  "ai-attach": makeEl("DIV", "ai-attach"),
  "ai-composer-shell": makeEl("DIV", "ai-composer-shell"),
  "ai-live-bar": makeEl("DIV", "ai-live-bar"),
  "ai-live-btn": makeEl("BUTTON", "ai-live-btn"),
  "ai-send": makeEl("BUTTON", "ai-send"),
  "ai-model-main": makeEl("SPAN", "ai-model-main"),
  "ai-model-sub": makeEl("SPAN", "ai-model-sub"),
};
byId["ai-live-bar"].setAttribute("data-worklet-url", "/static/ai-live-worklet.js?v=1");

let ctxCount = 0;
let workletShouldFail = false;
const createdNodes = [];
const allTracks = [];
const allSockets = [];
const deferredTickets = [];

class FakeAudioWorkletNode {
  constructor(_ctx, name) {
    this.name = name;
    this.disconnected = false;
    this.port = { onmessage: null, sent: [], postMessage: (m) => this.port.sent.push(m) };
    createdNodes.push(this);
  }
  connect() {}
  disconnect() { this.disconnected = true; }
}

class FakeAudioContext {
  constructor() {
    ctxCount++;
    this.sampleRate = 48000;
    this.currentTime = 0;
    this.state = "suspended";
    this.closed = false;
    this.audioWorklet = {
      addModule: () => workletShouldFail ? Promise.reject(new Error("boom")) : Promise.resolve(),
    };
  }
  resume() { this.state = "running"; return Promise.resolve(); }
  close() { this.closed = true; this.state = "closed"; }
  createGain() {
    const g = { gain: { value: 1, cancelScheduledValues() {}, setValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {}, disconnect() {} };
    return g;
  }
  createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
  createScriptProcessor() { return { onaudioprocess: null, connect() {}, disconnect() {} }; }
  createBuffer() { return { duration: 0.04, getChannelData: () => new Float32Array(960) }; }
  createBufferSource() { return { buffer: null, connect() {}, disconnect() {}, start() {}, stop() {} }; }
}

const window = {
  isSecureContext: true,
  location: { hash: "#positions", host: "127.0.0.1:8788", protocol: "http:" },
  AudioContext: FakeAudioContext,
  AudioWorkletNode: FakeAudioWorkletNode,
  navigator: {
    mediaDevices: {
      getUserMedia: () => {
        const track = { stopped: false, onended: null, stop() { this.stopped = true; } };
        allTracks.push(track);
        return Promise.resolve({ getTracks: () => [track], getAudioTracks: () => [track] });
      },
    },
  },
  DeskCore: {
    esc: (v) => String(v == null ? "" : v).replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])),
    pushEsc() {}, popEsc() {},
  },
  localStorage: { getItem: () => null, setItem() {} },
  document: {
    readyState: "complete",
    getElementById: (id) => byId[id] || null,
    querySelector: (sel) => sel === 'meta[name="ibkr-csrf"]' ? { getAttribute: () => "csrf" } : null,
    querySelectorAll: () => [],
    createElement: (tag) => makeEl(tag),
    addEventListener() {},
  },
  WebSocket: class {
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      this.bufferedAmount = 0;
      this.sent = [];
      this.closed = false;
      allSockets.push(this);
    }
    send(d) { this.sent.push(d); }
    close() { this.closed = true; this.readyState = 3; }
  },
  fetch: (url) => {
    if (String(url).includes("/api/ai/live-ticket")) {
      return new Promise((resolve) => deferredTickets.push(resolve));
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, sessions: [] }) });
  },
  addEventListener() {},
  btoa: (s) => Buffer.from(s, "binary").toString("base64"),
  atob: (s) => Buffer.from(s, "base64").toString("binary"),
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);

async function run() {
  // 1) 点击同步建 AudioContext；连点启动 A -> 立即挂断 A -> 启动 B -> 延迟 A 票据与旧事件绝不杀死 B
  window.DeskAI.startGeminiLive();
  assert.strictEqual(ctxCount, 1, "必须在点击同步栈内立刻创建 AudioContext");
  window.DeskAI.stopGeminiLive();
  window.DeskAI.startGeminiLive();
  assert.strictEqual(deferredTickets.length, 2);

  // 延迟放行 A 的票据（应被丢弃，不创建 WS）
  deferredTickets[0]({ ok: true, json: () => Promise.resolve({ ok: true, ticket: "tkA" }) });
  await new Promise((r) => setTimeout(r, 15));
  assert.strictEqual(allSockets.length, 0);

  // 放行 B 的票据并发送 ready
  deferredTickets[1]({ ok: true, json: () => Promise.resolve({ ok: true, ticket: "tkB" }) });
  await new Promise((r) => setTimeout(r, 15));
  assert.strictEqual(allSockets.length, 1);
  const wsB = allSockets[0];
  assert(wsB.url.includes("audio=bin"));

  wsB.onmessage({ data: JSON.stringify({ type: "ready", audio_fmt: "bin", tools_count: 26, output_sample_rate: 24000 }) });
  await new Promise((r) => setTimeout(r, 15));
  const stopBtnBefore = byId["ai-live-stop"];
  const capNode = createdNodes.find((n) => n.name === "hetian-capture-processor");
  assert(capNode, "应建立 capture worklet 节点");
  assert(byId["ai-composer-shell"].classList.contains("is-live-on"), "Live 开启后必须原地变形隐藏底栏");
  assert.strictEqual(byId["ai-live-status"].textContent, "实时通话", "Live 状态文案严禁暴露受控工具数等工程术语");
  assert.strictEqual(byId["ai-live-mode"].hidden, true, "Worklet 内部模式徽章必须隐藏");
  wsB.onmessage({ data: JSON.stringify({ type: "bot_transcript", text: "我可以调用 option_chain_" }) });
  assert(!byId["ai-live-cap"].textContent.includes("option_chain"), "流式中间帧严禁泄露工具名前缀 (F5)");
  wsB.onmessage({ data: JSON.stringify({ type: "bot_transcript", text: "lookup、option_range_strategy 以及 manual_order=true" }) });
  assert(!byId["ai-live-cap"].textContent.includes("option_chain_lookup"), "Live 字幕严禁泄露英文工具名");
  assert(!byId["ai-live-cap"].textContent.includes("manual_order"), "Live 字幕严禁泄露 manual_order (F6)");
  assert(byId["ai-live-cap"].textContent.includes("期权链查询") && byId["ai-live-cap"].textContent.includes("区间期权测算") && byId["ai-live-cap"].textContent.includes("外部手工单"), "Live 字幕应自动转译为中文业务名");
  assert(byId["ai-attach"].classList.contains("is-live-hidden"), "进入 Live 通话必须隐藏待发附件条保持严格单行 (F2)");
  byId["ai-mask"].setAttribute("data-ai-layout", "floating");
  byId["ai-q"].value = "第一行\n第二行\n第三行";
  byId["ai-q"].scrollHeight = 96;
  window.DeskAI.resizeComposerInput();
  assert.strictEqual(byId["ai-q"].style.height, "28px", "悬浮态粘贴多行指令时输入区可视高度必须锁死单行 (F1)");

  // 2) 严格静音时序：发 1 帧 PCM -> 触发静音 -> 投递滞后旧 epoch 0 的 PCM -> 重复静音 -> 解静音发新 epoch 1 的 PCM
  const audioSess = window.DeskAILiveAudio;
  assert(audioSess);
  const pcm1 = new ArrayBuffer(1280);
  capNode.port.onmessage({ data: { type: "pcm", buffer: pcm1, rms: 0.3, epoch: 0 } });
  const muteBtn = byId["ai-live-mute"];
  // 模拟点击静音与重复静音
  const curSess = allSockets[0];
  byId["ai-drawer"]._click = null;
  // 通过 DeskAI 拿到实际 DOM 交互等价流：直接验证 audio controller + liveSession 静音链路
  // 我们触发 capture_level 验证 12Hz 更新不重建 stop 按钮引用
  capNode.port.onmessage({ data: { type: "capture_level", rms: 0.4, epoch: 0 } });
  assert.strictEqual(byId["ai-live-stop"], stopBtnBefore, "电平刷新绝不能重建挂断按钮 DOM");

  // 用独立 DeskAILiveAudio.createSession 精确验证 mute epoch 隔离 + 强制 fallback + track.onended
  let endCalls = 0;
  let forwarded = 0;
  let modeSeen = "";
  let endedMsg = "";
  const s = window.DeskAILiveAudio.createSession({
    onPcmChunk: () => { forwarded++; },
    onStreamEnd: () => { endCalls++; },
    onModeChange: (m) => { modeSeen = m; },
    onEnded: (msg) => { endedMsg = msg; },
  });
  s.unlockAudioContext();
  await s.start();
  assert.strictEqual(modeSeen, "worklet");
  const latestCap = createdNodes[createdNodes.length - 2];
  latestCap.port.onmessage({ data: { type: "pcm", buffer: new ArrayBuffer(1280), rms: 0.2, epoch: 0 } });
  assert.strictEqual(forwarded, 1);

  assert.strictEqual(s.setMuted(true), true);
  assert.strictEqual(endCalls, 1);
  // 滞后到达旧 epoch 0 帧：必须被拦截！
  latestCap.port.onmessage({ data: { type: "pcm", buffer: new ArrayBuffer(1280), rms: 0.5, epoch: 0 } });
  assert.strictEqual(forwarded, 1);
  // 重复静音：幂等不发第二次 end
  assert.strictEqual(s.setMuted(true), false);
  assert.strictEqual(endCalls, 1);

  // track.onended 必须触发清理并停麦
  const tr = allTracks[allTracks.length - 1];
  tr.onended();
  assert.strictEqual(s.isStopped(), true);
  assert.strictEqual(tr.stopped, true);
  assert(endedMsg.length > 0);

  // 3) addModule 失败平滑降级 fallback
  workletShouldFail = true;
  let fbMode = "";
  const sFb = window.DeskAILiveAudio.createSession({ onModeChange: (m) => { fbMode = m; } });
  sFb.unlockAudioContext();
  await sFb.start();
  assert.strictEqual(fbMode, "fallback");
  sFb.stop();

  console.log("ok");
}
run().catch((e) => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script, str(audio_js), str(chat_js)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ok" in proc.stdout


def test_live_ws_end_live_session_tool_interception(engine, monkeypatch):
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaSecretLiveEndTestKey999")
    monkeypatch.setattr(gemini_live, "_CACHED_LIVE_MODEL", "")

    async def _fake_resolve(_k: str) -> str:
        return "models/gemini-4-live"

    monkeypatch.setattr(gemini_live, "resolve_live_model", _fake_resolve)

    inproc_calls: list[str] = []

    def _forbid_inproc(_engine, _news, _broker, _run_id, fname, _fargs):
        inproc_calls.append(fname)
        return {"ok": True}

    monkeypatch.setattr(gemini_live, "_exec_tool_inproc", _forbid_inproc)

    gws = _FakeGws(
        setup_responses=[{"setupComplete": {}}],
        incoming=[
            {
                "toolCall": {
                    "functionCalls": [
                        {
                            "id": "fc_end_1",
                            "name": "end_live_session",
                            "args": {"return_to_wake": True, "reason": "用户要求关闭实时语音"},
                        }
                    ]
                }
            }
        ],
    )

    async def _fake_connect(_url: str, **_kwargs):
        return gws

    monkeypatch.setattr(gemini_live.websockets, "connect", _fake_connect)

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    tk = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]

    events = []
    with client.websocket_connect(f"/api/ai/live-ws?ticket={tk}&audio=bin", headers={"Origin": "http://testserver"}) as ws:
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["tools_count"] == 28
        for _ in range(2):
            events.append(ws.receive_json())

    assert inproc_calls == [], "end_live_session 必须由 Live 桥接层进程内拦截，绝不透传给业务工具执行器"
    assert any(e.get("type") == "tool_call" and e.get("tool") == "end_live_session" for e in events)
    end_evs = [e for e in events if e.get("type") == "session_end"]
    assert len(end_evs) == 1
    assert end_evs[0]["switch_to_wake"] is True
    assert "关闭实时语音" in end_evs[0]["reason"]
    tool_resps = [m for m in gws.sent if isinstance(m.get("toolResponse"), dict)]
    assert len(tool_resps) == 1
    fr0 = tool_resps[0]["toolResponse"]["functionResponses"][0]
    assert fr0["id"] == "fc_end_1"
    assert fr0["name"] == "end_live_session"
    assert fr0["response"]["result"]["ending_session"] is True


def test_live_echo_guard_and_barge_in_suppression():
    node = shutil.which("node")
    assert node
    audio_js = STATIC / "ai-live-audio.js"
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

let nowMs = 1000;
const window = {
  AudioContext: function () {
    this.state = "running";
    this.close = () => {};
  },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);

const liveAudio = window.DeskAILiveAudio;
assert.strictEqual(liveAudio.LIVE_RESUME_COOLDOWN_MS, 450, "待命冷却常数应为 450ms");
// 无 createOscillator 的降级 AudioContext 不触发遮罩
assert.strictEqual(liveAudio.playReadyChime(), false);

const g = liveAudio.createEchoGuard({ nowFn: () => nowMs });
assert.strictEqual(g.isGuarding(), false);

// 1) chime 遮罩期 (0..359ms) 拦帧，>=360ms 放行
g.markChime();
assert.strictEqual(g.isGuarding(), true);
assert.deepStrictEqual(g.evaluateCapture(0.3).reason, "chime");
nowMs += 359;
assert.strictEqual(g.evaluateCapture(0.3).allow, false);
nowMs += 1;
assert.strictEqual(g.isGuarding(), false);
assert.strictEqual(g.evaluateCapture(0.02).allow, true);

// 2) 外放期间 (playActive=true, rms=0.25) 拦截低/中能量回声与 1~2 帧瞬态尖峰
g.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(g.isGuarding(), true);
const rEcho = g.evaluateCapture(0.10);
assert.strictEqual(rEcho.allow, false);
assert.strictEqual(rEcho.reason, "echo_guard");
assert(rEcho.threshold >= 0.13, "动态打断阈值应高于 0.25*0.55");
// 连续 2 帧高能量仍拦截（滤除瞬态尖峰）
assert.strictEqual(g.evaluateCapture(0.20).allow, false);
assert.strictEqual(g.evaluateCapture(0.20).allow, false);
// 回落清零 streak
assert.strictEqual(g.evaluateCapture(0.04).allow, false);
assert.strictEqual(g.evaluateCapture(0.20).allow, false);
assert.strictEqual(g.evaluateCapture(0.20).allow, false);

// 3) 第 3 帧连续高能量触发真实打断并保持 bargeHoldMs (900ms)
const rBarge = g.evaluateCapture(0.20);
assert.strictEqual(rBarge.allow, true);
assert.strictEqual(rBarge.reason, "barge_triggered");
assert.strictEqual(rBarge.bargeTriggered, true);
assert.strictEqual(g.isGuarding(), false);
nowMs += 500;
const rKeep = g.evaluateCapture(0.04); // >= 0.055 * 0.6 = 0.033 自动顺延
assert.strictEqual(rKeep.allow, true);
assert.strictEqual(rKeep.reason, "barge_active");

// 4) 播后残响尾窗 (0..279ms) 拦截回声，>=280ms 恢复全双工
nowMs += 1000;
g.updatePlayback({ active: false, rms: 0 });
assert.strictEqual(g.isGuarding(), true);
const rTail = g.evaluateCapture(0.03);
assert.strictEqual(rTail.allow, false);
assert.strictEqual(rTail.reason, "echo_guard");
nowMs += 279;
assert.strictEqual(g.evaluateCapture(0.03).allow, false);
nowMs += 1;
assert.strictEqual(g.isGuarding(), false);
assert.strictEqual(g.evaluateCapture(0.03).allow, true);

// 5) 服务端 interrupted 立即打开打断放行窗口并清除尾窗；新回复开始播放立即重建门控 (F3)
g.updatePlayback({ active: true, rms: 0.2 });
g.updatePlayback({ active: false, rms: 0 });
g.markInterrupted();
assert.strictEqual(g.isGuarding(), false);
assert.strictEqual(g.evaluateCapture(0.02).allow, true);
// 新一轮回复在 900ms 放行窗口内立即开始播放 -> 必须重建门控，拦截低能量回声 (F3)
nowMs += 100;
g.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(g.isGuarding(), true, "interrupted 后新一轮回复开始必须立刻重建门控 (F3)");
assert.strictEqual(g.evaluateCapture(0.04).allow, false, "新回复低能量回声必须被拦截 (F3)");

// 6) F3 防无限续期：主动打断放行窗口内弱回声 (0.04 < 动态阈值) 不得无限延长 bargeUntil
const gExp = liveAudio.createEchoGuard({ nowFn: () => nowMs });
gExp.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
assert.strictEqual(gExp.evaluateCapture(0.20).reason, "barge_triggered");
nowMs += 500;
assert.strictEqual(gExp.evaluateCapture(0.04).reason, "barge_active");
nowMs += 400; // 已满 900ms，若被 0.04 弱回声续期则会误放行
assert.strictEqual(gExp.evaluateCapture(0.04).allow, false, "低于动态阈值的回声不得延长打断窗口 (F3)");
// 本地打断开启放行窗口 -> 回复结束 (markTurnEnd) -> 窗口内新一轮回复立即开始播放 -> 必须立刻重建门控
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
assert.strictEqual(gExp.evaluateCapture(0.20).reason, "barge_triggered");
gExp.updatePlayback({ active: false, rms: 0 });
gExp.markTurnEnd();
nowMs += 100;
gExp.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(gExp.isGuarding(), true, "本地打断后新一轮回复开始必须立刻重建门控");
assert.strictEqual(gExp.evaluateCapture(0.04).allow, false, "本地打断后的新回复低能量回声必须被拦截");

// 6b) 同轮欠载恢复 (true -> false -> true，无 markTurnEnd/interrupted) 不得清零 bargeStreak 与已放行窗口
const gUnder = liveAudio.createEchoGuard({ nowFn: () => nowMs });
gUnder.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(gUnder.evaluateCapture(0.20).allow, false);
assert.strictEqual(gUnder.evaluateCapture(0.20).allow, false);
// 欠载抖动
gUnder.updatePlayback({ active: false, rms: 0 });
nowMs += 40;
gUnder.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(gUnder.evaluateCapture(0.20).reason, "barge_triggered", "同轮欠载恢复后第 3 帧必须立即触发打断");
// 已进入 900ms 放行窗口期间再次欠载恢复，不得截断放行
gUnder.updatePlayback({ active: false, rms: 0 });
nowMs += 40;
gUnder.updatePlayback({ active: true, rms: 0.25 });
assert.strictEqual(gUnder.evaluateCapture(0.04).reason, "barge_active", "同轮欠载恢复不得截断已打开的放行窗口");

// 6c) 样本级 turnId 代际追踪：turn_complete 到达后本轮尾巴周期心跳/欠载恢复不误重置，无缝跨入新 turnId 首量子立刻重建门控
const gTurn = liveAudio.createEchoGuard({ nowFn: () => nowMs });
gTurn.updatePlayback({ active: true, rms: 0.25, turnId: 1 });
assert.strictEqual(gTurn.evaluateCapture(0.20).allow, false);
assert.strictEqual(gTurn.evaluateCapture(0.20).allow, false);
// 本轮尾巴持续 80ms 心跳及欠载恢复均带 turnId=1 -> 保留 streak 并在第 3 帧触发打断
gTurn.updatePlayback({ active: true, rms: 0.25, turnId: 1 });
gTurn.updatePlayback({ active: false, rms: 0, turnId: 1 });
nowMs += 30;
gTurn.updatePlayback({ active: true, rms: 0.25, turnId: 1 });
assert.strictEqual(gTurn.evaluateCapture(0.20).reason, "barge_triggered");
assert.strictEqual(gTurn.evaluateCapture(0.04).reason, "barge_active");
// 无缝切入新一轮 turnId=2（无 active=false 空隙）-> 立即重建门控拦截弱回声
gTurn.updatePlayback({ active: true, rms: 0.25, turnId: 2 });
assert.strictEqual(gTurn.isGuarding(), true, "跨入新 turnId=2 必须立即重建门控");
assert.strictEqual(gTurn.evaluateCapture(0.04).allow, false, "新 turnId=2 弱回声必须被拦截");

// 7) F5 跨静音重置：连续 2 帧高能量后静音/解除静音，清零 bargeStreak 与放行窗口但保留播放态
gExp.resetCapture();
assert.strictEqual(gExp.isGuarding(), true, "resetCapture 必须保留当前播放门控态 (F5)");
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false);
gExp.resetCapture();
assert.strictEqual(gExp.evaluateCapture(0.20).allow, false, "静音重置后单帧高能量瞬态不得误触发打断 (F5)");

// 8) F4 Worklet 播放状态边沿瞬发上报（含单量子极短音频与 clear 边沿）
const workletEvents = [];
let capturedProcessors = {};
const wCtx = {
  sampleRate: 48000,
  AudioWorkletProcessor: class { constructor() { this.port = { onmessage: null, postMessage: (m) => workletEvents.push(m) }; } },
  registerProcessor: (name, cls) => { capturedProcessors[name] = cls; },
};
vm.createContext(wCtx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), wCtx);
const pb = new capturedProcessors["hetian-playback-processor"]({ processorOptions: { outputSampleRate: 48000, inputSampleRate: 24000 } });
const shortPcm = new Int16Array(64).fill(12000).buffer; // 极短帧 (< 3ms)
pb.port.onmessage({ data: { type: "pcm16", buffer: shortPcm } });
pb.port.onmessage({ data: { type: "drain" } });
pb.process([], [[new Float32Array(128)]]);
assert(workletEvents.length >= 2, "单量子极短播放必须同时瞬发 active=true 与 active=false (F4): " + JSON.stringify(workletEvents));
assert.strictEqual(workletEvents[0].active, true);
assert.strictEqual(workletEvents[1].active, false);

workletEvents.length = 0;
const preRollShortPcm = new Int16Array(640).fill(12000).buffer; // ~26ms < 60ms 预缓冲阈值，未 drain
pb.port.onmessage({ data: { type: "pcm16", buffer: preRollShortPcm } });
for (let q = 0; q < 40; q++) pb.process([], [[new Float32Array(128)]]);
assert(workletEvents.every(e => !e.active), "未达预缓冲阈值且未 drain 时不得提前上报 active=true: " + JSON.stringify(workletEvents));
pb.port.onmessage({ data: { type: "drain" } });
pb.process([], [[new Float32Array(128)]]);
assert(workletEvents.some(e => e.active === true), "收到 drain 真正出声后才上报 active=true");
pb.port.onmessage({ data: { type: "clear" } });

// 8b) 降级播放模式按 AudioContext.currentTime 调度上报当前块 RMS，不被未来排队块污染
let fakeTime = 1.0;
const scheduledSrcs = [];
const fbLevels = [];
const fbWin = {
  navigator: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) } },
  setInterval: () => 1,
  clearInterval: () => {},
  AudioContext: function () {
    this.state = "running";
    this.sampleRate = 24000;
    Object.defineProperty(this, "currentTime", { get: () => fakeTime });
    this.resume = async () => {};
    this.close = () => {};
    this.createMediaStreamSource = () => ({ connect() {}, disconnect() {} });
    this.createScriptProcessor = () => ({ connect() {}, disconnect() {}, onaudioprocess: null });
    this.createGain = () => ({ gain: { value: 1, cancelScheduledValues() {}, setValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {}, disconnect() {} });
    this.createBuffer = (ch, len, rate) => {
      const data = new Float32Array(len);
      return { duration: len / rate, getChannelData: () => data };
    };
    this.createBufferSource = () => {
      const src = { buffer: null, onended: null, connect() {}, disconnect() {}, start(t) { src._startAt = t; }, stop() {} };
      scheduledSrcs.push(src);
      return src;
    };
    this.destination = {};
  },
};
fbWin.window = fbWin;
vm.createContext(fbWin);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), fbWin);
const fbPipe = fbWin.DeskAILiveAudio.createSession({ onPlaybackLevel: (ev) => fbLevels.push(ev) });
(async () => {
  await fbPipe.start();
  const quietPcm = new Int16Array(12000).fill(1600); // 0.5s, rms ~0.049
  const loudPcm = new Int16Array(12000).fill(16000); // 0.5s, rms ~0.488
  fbPipe.enqueuePcm24k(quietPcm, 24000);
  fakeTime = 1.05;
  fbPipe.enqueuePcm24k(loudPcm, 24000);
  const lastWhileQuiet = fbLevels[fbLevels.length - 1];
  assert(lastWhileQuiet && lastWhileQuiet.active && lastWhileQuiet.rms < 0.12, "低音量块播放期间不得被未来高音量块 RMS 污染: " + JSON.stringify(lastWhileQuiet));
  fakeTime = 1.60;
  scheduledSrcs[0].onended();
  const lastWhileLoud = fbLevels[fbLevels.length - 1];
  assert(lastWhileLoud && lastWhileLoud.active && lastWhileLoud.rms > 0.40, "切入高音量块区间后应上报高音量 RMS: " + JSON.stringify(lastWhileLoud));
  fbPipe.stop();
  console.log("ok_fb");
})().catch(e => { console.error(e); process.exit(1); });

workletEvents.length = 0;
const longPcm = new Int16Array(2400).fill(12000).buffer; // 100ms
pb.port.onmessage({ data: { type: "pcm16", buffer: longPcm } });
pb.process([], [[new Float32Array(128)]]); // 仅 ~2.6ms，远未到 80ms 周期上报
assert(workletEvents.length === 1 && workletEvents[0].active === true, "播放启动首量子必须立刻上报 active=true (F4)");
pb.port.onmessage({ data: { type: "clear" } });
assert(workletEvents.length === 2 && workletEvents[1].active === false, "clear 必须立刻上报 active=false (F4)");

// 8c) Worklet 无缝跨轮拼接 (turnId=1 后紧接 turnId=2，无停播空隙) 消费越界瞬间必须立即上报新 turnId=2
workletEvents.length = 0;
const t1Pcm = new Int16Array(1500).fill(10000).buffer; // 62.5ms @ 24kHz (> 60ms 预缓冲)
const t2Pcm = new Int16Array(1500).fill(12000).buffer;
pb.port.onmessage({ data: { type: "pcm16", buffer: t1Pcm, turnId: 1 } });
pb.port.onmessage({ data: { type: "pcm16", buffer: t2Pcm, turnId: 2 } });
for (let q = 0; q < 30; q++) pb.process([], [[new Float32Array(128)]]); // ~80ms @ 48kHz -> 跨过 62.5ms 边界进入 turnId=2
const turnIds = workletEvents.filter(e => e.active).map(e => e.turnId);
assert(turnIds[0] === 1 && turnIds.includes(2), "Worklet 无缝跨轮拼接必须在越界瞬间上报 turnId=2: " + JSON.stringify(turnIds));
pb.port.onmessage({ data: { type: "clear" } });

// 9) F1 & F2 静态结构守门 + F2 背压重叠验证
const wakeSrc = fs.readFileSync(process.argv[3], "utf8");
assert(wakeSrc.includes('AudioMod.playChime("wake", capGraph.audioCtx)) liveChimeExcludeUntil = Date.now() + 360;'), "唤醒交接播放提示音必须同步开启 360ms 提示音高门限过滤 (F1)");
assert(wakeSrc.includes("nowPre < liveChimeExcludeUntil && frame.rms < Math.max(0.14"), "提示音窗内必须过滤低能量回声并放行近场抢话 (F1)");
const chatSrc = fs.readFileSync(process.argv[4], "utf8");
const onPcmBlock = chatSrc.slice(chatSrc.indexOf("onPcmChunk:"), chatSrc.indexOf("onStreamEnd:"));
assert(onPcmBlock.indexOf("evaluateCapture") > 0 && onPcmBlock.indexOf("evaluateCapture") < onPcmBlock.indexOf("prePcmQueue.push"), "F2: onPcmChunk 必须先过回声门控再入 prePcmQueue");
assert(chatSrc.includes("liveSession.echoGuard.resetCapture"), "F5: 静音切换必须调用 echoGuard.resetCapture()");

const st = g.stats();
assert.strictEqual(st.bargeCount, 1);
assert(st.suppressedFrames >= 10, "统计应记录所有被拦截回声/提示音帧");
console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, str(audio_js), str(STATIC / "ai-live-worklet.js"), str(STATIC / "ai-wake.js"), str(STATIC / "ai-chat.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ok" in proc.stdout and "ok_fb" in proc.stdout
