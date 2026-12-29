"""AI 入口本地常驻语音唤醒（「旺财旺财」）全链路测试（配置校验、五道鉴权、18081 fail-closed、3.3M KWS 实测与 Node VM 状态机）。"""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from ibkr_engine.constants import PANEL_AUTH_TAILSCALE, TAILSCALE_USER_LOGIN_HEADER
from ibkr_engine.models import Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"
WEB = SRC / "web"
STATIC = WEB / "static"
SCRIPTS = ROOT / "scripts"


def _make_wav_bytes(samples_f32: list[float], sample_rate: int = 16000) -> bytes:
    import io

    pcm = bytearray()
    for v in samples_f32:
        clamped = max(-1.0, min(1.0, float(v)))
        iv = int(round(clamped * 32767))
        pcm.extend(struct.pack("<h", iv))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))
    return buf.getvalue()


class _FakeKwsUpstreamWs:
    """可编程假本机 18081 KWS WebSocket 服务。"""

    def __init__(self, *, trigger_on_chunk: int = 0, keyword: str = "旺财旺财") -> None:
        self.trigger_on_chunk = trigger_on_chunk
        self.keyword = keyword
        self.received_json: list[dict] = []
        self.received_bytes: list[bytes] = []
        self.closed = False
        self._samples_seen = 0
        self._chunks_seen = 0
        self._out_q: asyncio.Queue = asyncio.Queue()

    async def __aenter__(self):
        await self._out_q.put(json.dumps({"type": "ready", "keyword": self.keyword, "pinyin": "w àng c ái w àng c ái"}))
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def send(self, data) -> None:
        if isinstance(data, (bytes, bytearray)):
            raw = bytes(data)
            self.received_bytes.append(raw)
            self._chunks_seen += 1
            self._samples_seen += len(raw) // 2
            if self.trigger_on_chunk and self._chunks_seen == self.trigger_on_chunk:
                await self._out_q.put(
                    json.dumps(
                        {
                            "type": "wake",
                            "keyword": self.keyword,
                            "end_sample": self._samples_seen,
                            "ts": 1234.5,
                        }
                    )
                )
        else:
            obj = json.loads(str(data))
            self.received_json.append(obj)
            if obj.get("type") == "config":
                self.keyword = str(obj.get("keyword") or self.keyword)
                await self._out_q.put(
                    json.dumps({"type": "config_ok", "keyword": self.keyword, "pinyin": "n ǐ h ǎo h é t iān"})
                )

    async def recv(self) -> str:
        item = await self._out_q.get()
        if isinstance(item, StopAsyncIteration):
            raise item
        return item

    async def close(self) -> None:
        self.closed = True
        await self._out_q.put(StopAsyncIteration())

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        try:
            return await self.recv()
        except StopAsyncIteration:
            raise


def test_voice_wake_ast_physical_isolation_from_trading():
    for path in (SRC / "voice_wake.py", WEB / "routes_wake.py", SCRIPTS / "local_stt_server.py"):
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "trading" not in alias.name, f"{path.name} 严禁导入 {alias.name}"
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                assert "trading" not in mod, f"{path.name} 严禁导入 {mod}"
        assert ("place" + "Order(") not in text


def test_wake_config_validation_persistence_prefix_strip_and_stop_phrases(engine, monkeypatch):
    from ibkr_engine import voice_wake

    # 默认配置落盘与读取（v4 默认唤醒直连 Live 实时通话 + 关闭事后自动追问）
    cfg0 = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert cfg0["config_version"] == 4
    assert cfg0["keyword"] == "旺财旺财"
    assert cfg0["mode"] == "live"
    assert cfg0["live_idle_timeout_sec"] == 90
    assert cfg0["sensitivity"] == "mid"
    assert cfg0["followup_enabled"] is False
    assert cfg0["allow_cloud_escalate"] is True
    assert cfg0["cloud_direct_audio"] is True
    assert cfg0["auto_start"] is True

    # v1/v2 旧配置迁移：升级至 v4 自动开启云端与默认 live；关闭遗留自动追问
    v1_path = Path(engine.cfg.data_dir) / "wake_config.json"
    v1_path.write_text(
        json.dumps({"keyword": "旺财旺财", "mode": "smart", "followup_enabled": True, "allow_cloud_escalate": False}),
        encoding="utf-8",
    )
    mig_v1 = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert mig_v1["config_version"] == 4
    assert mig_v1["mode"] == "live"
    assert mig_v1["followup_enabled"] is False
    assert mig_v1["allow_cloud_escalate"] is True
    assert mig_v1["cloud_direct_audio"] is True
    # v3 常规云端配置升级至 v4 默认迁为 live
    v1_path.write_text(
        json.dumps({"config_version": 3, "keyword": "旺财旺财", "mode": "smart", "followup_enabled": False, "allow_cloud_escalate": True, "cloud_direct_audio": True}),
        encoding="utf-8",
    )
    mig_v3 = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert mig_v3["config_version"] == 4 and mig_v3["mode"] == "live"
    # v3 显式关闭 cloud_direct_audio / allow_cloud_escalate 时保留原值与 smart 模式（严守离线隐私）
    v1_path.write_text(
        json.dumps({"config_version": 3, "keyword": "旺财旺财", "mode": "smart", "followup_enabled": False, "allow_cloud_escalate": False, "cloud_direct_audio": False}),
        encoding="utf-8",
    )
    v3_explicit = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert v3_explicit["allow_cloud_escalate"] is False and v3_explicit["cloud_direct_audio"] is False
    assert v3_explicit["mode"] == "smart"
    # v4 用户手动保存 mode=smart 时原样保留
    v1_path.write_text(
        json.dumps({"config_version": 4, "keyword": "旺财旺财", "mode": "smart", "followup_enabled": False, "allow_cloud_escalate": True, "cloud_direct_audio": True}),
        encoding="utf-8",
    )
    v4_explicit = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert v4_explicit["config_version"] == 4 and v4_explicit["mode"] == "smart"
    v1_path.unlink(missing_ok=True)

    # 格式校验拦截非汉字、越界、注入字符
    for bad in ("", "金", "小金小金小金小金小", "hi小金", "小金;rm", "NVDA", "小金 1"):
        with pytest.raises(ValueError):
            voice_wake.validate_wake_keyword_format(bad)

    # 句首唤醒词剥离与退下识别（含 ASR 字间标点/空格变体）
    assert voice_wake.strip_leading_wake_phrase("旺财旺财，看看英伟达", "旺财旺财") == "看看英伟达"
    assert voice_wake.strip_leading_wake_phrase("旺财，旺财，打开 Space X。", "旺财旺财") == "打开 Space X。"
    assert voice_wake.strip_leading_wake_phrase("小金，小金，打开 Space X。", "小金小金") == "打开 Space X。"
    assert voice_wake.strip_leading_wake_phrase("小金 小金 打开SpaceX。", "小金小金") == "打开SpaceX。"
    assert voice_wake.strip_leading_wake_phrase("旺财旺财 查下苹果现价", "旺财旺财") == "查下苹果现价"
    assert voice_wake.strip_leading_wake_phrase("旺财，旺财。", "旺财旺财") == ""
    assert voice_wake.strip_leading_wake_phrase("旺财旺财", "旺财旺财") == ""
    assert voice_wake.strip_leading_wake_phrase("汪财汪财，看看英伟达", "旺财旺财") == "看看英伟达"
    assert voice_wake.strip_leading_wake_phrase("旺才旺才 打开特斯拉", "旺财旺财") == "打开特斯拉"
    assert voice_wake.strip_leading_wake_phrase("旺财，查下苹果", "旺财旺财") == "查下苹果"
    assert voice_wake.strip_leading_wake_phrase("旺财科技的股价是多少", "旺财旺财") == "旺财科技的股价是多少"
    assert voice_wake.strip_leading_wake_phrase("小金，看看持仓", "小金小金") == "看看持仓"
    assert voice_wake.strip_leading_wake_phrase("万科今天怎么样", "旺财旺财") == "万科今天怎么样"
    assert voice_wake.strip_leading_wake_phrase("理财收益多少", "旺财旺财") == "理财收益多少"
    assert voice_wake.strip_leading_wake_phrase("小金融股怎么看", "小金小金") == "小金融股怎么看"
    assert voice_wake.strip_leading_wake_phrase("看看英伟达", "旺财旺财") == "看看英伟达"
    assert voice_wake.is_stop_followup_utterance("退下吧") is True
    assert voice_wake.is_stop_followup_utterance("没事了谢谢") is True
    assert voice_wake.is_stop_followup_utterance("看看英伟达") is False

    # 后端意图路由：仅 from_wake=True 时剥离带标点唤醒词并秒跳 SPCX；普通入口绝不剥离（防止两字否定唤醒词绕过安全门 F1）；
    # 纯唤醒词剥离为空串后直接拒绝且绝不升云（F6）
    from ibkr_engine.voice_local_intent import dispatch_local_fixed_intent

    for spoken in ("旺财，旺财，打开 Space X。", "旺财，旺财，打开SpaceX。"):
        nav_res = asyncio.run(
            dispatch_local_fixed_intent(
                engine,
                utterance=spoken,
                context={"page": "positions", "symbol": "NVDA"},
                allow_cloud_escalate=False,
                from_wake=True,
            )
        )
        assert nav_res["ok"] is True, nav_res
        assert nav_res["tier"] == "tier0"
        assert nav_res["panel_action"]["navigate"] == "#stock/SPCX"

    # F6: 仅含带标点/空格唤醒词时，剥离为空串必须直接拒绝（tier=safety），绝不调用模型或升云
    for only_wake in ("旺财，旺财。", "旺财 旺财"):
        empty_wake = asyncio.run(
            dispatch_local_fixed_intent(
                engine,
                utterance=only_wake,
                context={"page": "positions", "symbol": "NVDA"},
                allow_cloud_escalate=True,
                from_wake=True,
            )
        )
        assert empty_wake["ok"] is False and empty_wake["status"] == "rejected" and empty_wake["tier"] == "safety"

    # F1: 将唤醒词设为「不要」时，普通入口输入「不要买入 AAPL 10 股限价 100 美元」绝不能剥离否定词生成预览
    monkeypatch.setattr(
        voice_wake,
        "validate_wake_keyword_with_local_stt",
        lambda kw, sens: {"ok": True, "keyword": kw, "pinyin": "b ù y ào", "sensitivity": sens},
    )
    voice_wake.save_wake_config(engine.cfg.data_dir, {"keyword": "不要"})
    neg_res = asyncio.run(
        dispatch_local_fixed_intent(
            engine,
            utterance="不要买入 AAPL 10 股限价 100 美元",
            context={"page": "positions", "symbol": "AAPL"},
            allow_cloud_escalate=False,
            from_wake=False,
        )
    )
    assert neg_res["ok"] is False and neg_res["status"] == "rejected"
    assert "preview_ref" not in neg_res

    # 恢复默认唤醒词验证升云泛问答
    monkeypatch.setattr(
        voice_wake,
        "validate_wake_keyword_with_local_stt",
        lambda kw, sens: {"ok": True, "keyword": kw, "pinyin": "w àng c ái w àng c ái", "sensitivity": sens},
    )
    voice_wake.save_wake_config(engine.cfg.data_dir, {"keyword": "旺财旺财"})
    esc_res = asyncio.run(
        dispatch_local_fixed_intent(
            engine,
            utterance="旺财，旺财，帮我深度分析商业航天赛道估值逻辑",
            context={"page": "positions", "symbol": "NVDA"},
            allow_cloud_escalate=True,
            from_wake=True,
        )
    )
    assert esc_res["ok"] is True and esc_res["status"] == "escalate_cloud"

    # 18081 校验自定义词成功保存与持久化
    monkeypatch.setattr(
        voice_wake,
        "validate_wake_keyword_with_local_stt",
        lambda kw, sens: {"ok": True, "keyword": kw, "pinyin": "n ǐ h ǎo h é t iān", "sensitivity": sens},
    )
    saved = voice_wake.save_wake_config(
        engine.cfg.data_dir,
        {
            "keyword": "你好合天",
            "mode": "live",
            "sensitivity": "high",
            "reply_enabled": False,
            "followup_enabled": True,
            "followup_sec": 10,
            "allow_cloud_escalate": False,
            "auto_start": False,
        },
    )
    assert saved["keyword"] == "你好合天"
    assert saved["pinyin"] == "n ǐ h ǎo h é t iān"
    assert saved["mode"] == "live"
    assert saved["sensitivity"] == "high"
    assert saved["reply_enabled"] is False
    assert saved["followup_sec"] == 10
    assert saved["auto_start"] is False
    reloaded = voice_wake.load_wake_config(engine.cfg.data_dir)
    assert reloaded == saved


def test_wake_routes_csrf_loopback_p0_and_cross_ticket_isolation(engine, monkeypatch):
    from ibkr_engine import voice_wake

    monkeypatch.setattr(
        voice_wake,
        "probe_local_kws_status",
        lambda **_: {"ok": True, "ready": True, "model": "kws-3.3M", "error": ""},
    )
    monkeypatch.setattr(
        voice_wake,
        "validate_wake_keyword_with_local_stt",
        lambda kw, sens: {"ok": True, "keyword": kw, "pinyin": "w àng c ái w àng c ái", "sensitivity": sens},
    )

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    # 1) GET /api/ai/wake-config 正常返回（本机回环可开启）
    r_get = client.get("/api/ai/wake-config")
    assert r_get.status_code == 200
    body = r_get.json()
    assert body["ok"] is True
    assert body["loopback_ok"] is True
    assert body["config"]["keyword"] == "旺财旺财"

    # 2) PUT /api/ai/wake-config 与 POST /api/ai/wake-ticket 无 CSRF / 跨站 Origin 必须 403
    for method, path in (("PUT", "/api/ai/wake-config"), ("POST", "/api/ai/wake-ticket")):
        r_no_csrf = client.request(method, path, json={"keyword": "你好合天"}, headers={"Origin": "http://testserver"})
        assert r_no_csrf.status_code == 403
        r_evil = client.request(
            method,
            path,
            json={"keyword": "你好合天"},
            headers={"Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site", "X-CSRF-Token": csrf},
        )
        assert r_evil.status_code == 403

    r_remote_host = client.post(
        "/api/ai/wake-ticket",
        json={},
        headers={
            "Host": "macmini.tail123.ts.net",
            "Origin": "http://macmini.tail123.ts.net",
            "X-CSRF-Token": csrf,
        },
    )
    assert r_remote_host.status_code == 403
    assert "本机" in r_remote_host.json()["error"]
    r_remote_https = client.post(
        "/api/ai/wake-ticket",
        json={},
        headers={
            "Host": "macmini.tail123.ts.net",
            "Origin": "https://macmini.tail123.ts.net",
            "X-CSRF-Token": csrf,
        },
    )
    assert r_remote_https.status_code == 403

    r_ts_hdr = client.post(
        "/api/ai/wake-ticket",
        json={},
        headers={
            "Host": "127.0.0.1:8787",
            "Origin": "http://127.0.0.1:8787",
            TAILSCALE_USER_LOGIN_HEADER: "fengge@ts",
            "X-CSRF-Token": csrf,
        },
    )
    assert r_ts_hdr.status_code == 403

    # 3b) 任意 X-Forwarded-* 头（含空/纯空白值）在签票与 WS 握手两端均必须拒接（B-F2）
    for xfp_val in ("https", "   ", ""):
        r_xfp = client.post(
            "/api/ai/wake-ticket",
            json={},
            headers={
                "Host": "127.0.0.1:8787",
                "Origin": "http://127.0.0.1:8787",
                "X-Forwarded-Proto": xfp_val,
                "X-CSRF-Token": csrf,
            },
        )
        assert r_xfp.status_code == 403
    wake_tk_xfp = client.post(
        "/api/ai/wake-ticket",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).json()["ticket"]
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            f"/api/ai/wake-ws?ticket={wake_tk_xfp}",
            headers={"Origin": "http://testserver", "X-Forwarded-Proto": ""},
        ):
            pass

    # 4) 唤醒票据与 Gemini Live 票据双向交叉核销必须 4403 拒绝
    wake_tk = client.post(
        "/api/ai/wake-ticket",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).json()["ticket"]
    assert wake_tk.startswith("wk_")
    live_tk = client.post(
        "/api/ai/live-ticket",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).json()["ticket"]
    assert not live_tk.startswith("wk_")

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/ai/live-ws?ticket={wake_tk}&audio=bin", headers={"Origin": "http://testserver"}):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/ai/wake-ws?ticket={live_tk}", headers={"Origin": "http://testserver"}):
            pass

    # 5) Tailscale 面板即使持合法面板头但非回环 Origin，连 wake-ws 也必须拒接
    from dataclasses import replace as _dc_replace

    orig_cfg = engine.cfg
    monkeypatch.setattr(
        engine,
        "cfg",
        _dc_replace(orig_cfg, panel_auth=PANEL_AUTH_TAILSCALE, tailscale_allowed_logins=("fengge@ts",)),
    )
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            f"/api/ai/wake-ws?ticket={wake_tk}",
            headers={
                "Host": "macmini.tail123.ts.net",
                "Origin": "https://macmini.tail123.ts.net",
                TAILSCALE_USER_LOGIN_HEADER: "fengge@ts",
            },
        ):
            pass
    monkeypatch.setattr(engine, "cfg", orig_cfg)


def test_wake_ws_proxy_forwarding_limits_concurrency_and_zero_order(engine, fake, monkeypatch):
    from ibkr_engine import voice_wake

    monkeypatch.setattr(voice_wake, "local_stt_config", lambda: {"base_url": "http://127.0.0.1:18081", "model": "m", "api_key": "secret-k"})

    upstream_holder: list[_FakeKwsUpstreamWs] = []

    async def _fake_connect(url: str, **kwargs):
        parsed = urlsplit(url)
        assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == "ws://127.0.0.1:18081/v1/audio/wake-ws"
        assert parse_qs(parsed.query) == {"keyword": ["旺财旺财"], "sensitivity": ["mid"]}
        assert kwargs.get("origin") is None
        assert kwargs["additional_headers"]["Authorization"] == "Bearer secret-k"
        ws_up = _FakeKwsUpstreamWs(trigger_on_chunk=2, keyword="旺财旺财")
        upstream_holder.append(ws_up)
        return ws_up

    monkeypatch.setattr(voice_wake.websockets, "connect", _fake_connect)

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    # 1) 正常建连、转发 PCM 帧并收到带 end_sample 的 wake 事件，且支持热改词
    tk1 = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk1}", headers={"Origin": "http://testserver"}) as ws:
        ev_ready = ws.receive_json()
        assert ev_ready["type"] == "ready"
        ws.send_bytes(b"\x01\x02" * 640)
        ws.send_bytes(b"\x03\x04" * 640)
        ev_wake = ws.receive_json()
        assert ev_wake["type"] == "wake"
        assert ev_wake["keyword"] == "旺财旺财"
        assert ev_wake["end_sample"] == 1280
        ws.send_json({"type": "config", "keyword": "你好合天", "sensitivity": "high"})
        ev_cfg = ws.receive_json()
        assert ev_cfg["type"] == "config_ok"

    # 重放同一票据必须被拒
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk1}", headers={"Origin": "http://testserver"}):
            pass

    # 2) 超限二进制帧 (>65536B) 必须关 1009 且绝不转发给上游
    tk2 = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk2}", headers={"Origin": "http://testserver"}) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(b"\x00" * 65538)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 1009
    assert len(upstream_holder[-1].received_bytes) == 0

    # 3) 并发名额上限（不可抢占合成锁）超出关 4429
    from ibkr_engine.web.auth import panel_actor

    wake_broker = app.state.wake_broker
    cur_actor = panel_actor(engine.cfg)
    assert wake_broker.acquire_wake_session("wk_hold", actor=cur_actor)[0]
    tk3 = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk3}", headers={"Origin": "http://testserver"}) as ws:
        err = ws.receive_json()
        assert err["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as exc2:
            ws.receive_json()
        assert exc2.value.code == 4429
    wake_broker.release_wake_session("wk_hold")

    # 3b) 同身份双真实 WS：自动启动(preempt=0)不得中断正在收音的旧页面；用户主动接管(preempt=1)才驱逐旧页面(4409)并立即 ready
    tk_old = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    tk_auto = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    tk_new = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk_old}&preempt=1", headers={"Origin": "http://testserver"}) as ws_old:
        assert ws_old.receive_json()["type"] == "ready"
        with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk_auto}&preempt=0", headers={"Origin": "http://testserver"}) as ws_auto:
            err_auto = ws_auto.receive_json()
            assert err_auto["type"] == "error" and err_auto["code"] == 4429
            with pytest.raises(WebSocketDisconnect) as exc_auto:
                ws_auto.receive_json()
            assert exc_auto.value.code == 4429
        # 旧连接未被自动启动打断，此时主动接管(preempt=1)才释放旧连接
        with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk_new}&preempt=1", headers={"Origin": "http://testserver"}) as ws_new:
            assert ws_new.receive_json()["type"] == "ready"
            pre_ev = ws_old.receive_json()
            assert pre_ev["type"] == "preempted"
            assert pre_ev["code"] == 4409
            with pytest.raises(WebSocketDisconnect) as exc_pre:
                ws_old.receive_json()
            assert exc_pre.value.code == 4409
    # 4) 上游 18081 旧进程忽略 URL 参数、首帧 ready 返回旧词「小金小金」时，代理必须拦截过期 ready、
    #    自动下发 config 对齐为「旺财旺财」，并将对齐后的 config_ok 转为 ready 下发浏览器
    stale_upstreams: list[_FakeKwsUpstreamWs] = []

    async def _fake_stale_connect(url: str, **kwargs):
        parsed = urlsplit(url)
        assert parse_qs(parsed.query) == {"keyword": ["旺财旺财"], "sensitivity": ["mid"]}
        ws_up = _FakeKwsUpstreamWs(trigger_on_chunk=1, keyword="小金小金")
        stale_upstreams.append(ws_up)
        return ws_up

    monkeypatch.setattr(voice_wake.websockets, "connect", _fake_stale_connect)
    tk_stale = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk_stale}", headers={"Origin": "http://testserver"}) as ws_stale:
        ev_ready_aligned = ws_stale.receive_json()
        assert ev_ready_aligned["type"] == "ready"
        assert ev_ready_aligned["keyword"] == "旺财旺财"
        assert {"type": "config", "keyword": "旺财旺财", "sensitivity": "mid"} in stale_upstreams[-1].received_json
        ws_stale.send_bytes(b"\x05\x06" * 640)
        ev_wake_aligned = ws_stale.receive_json()
        assert ev_wake_aligned["type"] == "wake"
        assert ev_wake_aligned["keyword"] == "旺财旺财"

    # 5) F1 回归：旧版 18081 首帧 ready 延迟到达期间，浏览器已发送新词 config(B, epoch=1)，
    #    代理必须按最新目标 B 对齐并忽略过期回执，最终以新词 B 发布 ready 且 PCM 命中新词 B
    class _DelayedStaleUpstream(_FakeKwsUpstreamWs):
        async def __aenter__(self):
            return self

        async def send(self, data) -> None:
            if isinstance(data, (bytes, bytearray)):
                await super().send(data)
                return
            obj = json.loads(str(data))
            self.received_json.append(obj)
            if obj.get("type") == "config":
                # 模拟先收到旧默认词 ready，再收到本次 config 的 config_ok
                if len(self.received_json) == 1:
                    await self._out_q.put(
                        json.dumps({"type": "ready", "keyword": "小金小金", "sensitivity": "mid"})
                    )
                self.keyword = str(obj.get("keyword") or self.keyword)
                sens_out = str(obj.get("sensitivity") or "mid")
                resp = {"type": "config_ok", "keyword": self.keyword, "sensitivity": sens_out, "pinyin": "n ǐ h ǎo h é t iān"}
                if isinstance(obj.get("epoch"), int):
                    resp["epoch"] = obj["epoch"]
                await self._out_q.put(json.dumps(resp))

    delayed_upstreams: list[_DelayedStaleUpstream] = []

    async def _fake_delayed_connect(url: str, **kwargs):
        ws_up = _DelayedStaleUpstream(trigger_on_chunk=1, keyword="小金小金")
        delayed_upstreams.append(ws_up)
        return ws_up

    monkeypatch.setattr(voice_wake.websockets, "connect", _fake_delayed_connect)
    tk_f1 = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk_f1}", headers={"Origin": "http://testserver"}) as ws_f1:
        # 握手未完成前发出的 PCM 不得转发给上游（F2）
        ws_f1.send_bytes(b"\x01\x01" * 640)
        ws_f1.send_json({"type": "config", "keyword": "你好合天", "sensitivity": "high", "epoch": 1})
        ev_ready_f1 = ws_f1.receive_json()
        assert ev_ready_f1["type"] == "ready"
        assert ev_ready_f1["keyword"] == "你好合天"
        assert ev_ready_f1["sensitivity"] == "high"
        assert ev_ready_f1.get("epoch") == 1
        assert len(delayed_upstreams[-1].received_bytes) == 0, "ready 发布前的 PCM 绝不能转发给上游 (F2)"
        ws_f1.send_bytes(b"\x07\x08" * 640)
        ev_wake_f1 = ws_f1.receive_json()
        assert ev_wake_f1["type"] == "wake"
        assert ev_wake_f1["keyword"] == "你好合天"
        assert ev_wake_f1["end_sample"] == 640

    assert wake_broker._sessions == {}
    assert getattr(fake, "placed_orders", []) == []


def test_local_stt_server_kws_fail_closed_and_real_33m_model(tmp_path: Path, monkeypatch):
    """验证 18081 脚本：无 key fail-closed、Origin 拦截、WAV 直读快路径及真实 sherpa-onnx 3.3M 流式命中（若在 stt-venv 下运行则跑实模型）。"""
    stt_py = Path.home() / ".local/share/ibkr-local-ai/stt-venv/bin/python"
    model_dir = Path.home() / ".local/share/ibkr-local-ai/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
    server_path = SCRIPTS / "local_stt_server.py"
    spec = importlib.util.spec_from_file_location("test_local_stt_server_mod", server_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # 1) WAV 直读快路径（无需 ffmpeg 即可解 16kHz 单声道 WAV）
    wav_bytes = _make_wav_bytes([0.1, -0.1, 0.2, -0.2] * 400, 16000)
    monkeypatch.setattr(mod, "_find_ffmpeg", lambda: "")
    samples, dur = mod._decode_to_pcm16k(wav_bytes, ".wav")
    assert len(samples) == 1600 and abs(dur - 0.1) < 0.01

    # 2) fail-closed 鉴权：key 为空时拒绝一切唤醒端点（绝不沿用 fail-open）
    key_file = tmp_path / "empty.key"
    key_file.write_text("", encoding="utf-8")
    key_file.chmod(0o600)
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_LOCAL_AI_KEY", raising=False)
    monkeypatch.delenv("IBKR_LOCAL_AI_KEY_FILE", raising=False)
    monkeypatch.delenv("IBKR_LOCAL_AI_HOME", raising=False)
    monkeypatch.setattr(mod, "DEFAULT_KEY_PATH", key_file)

    c_nokey = TestClient(mod.app)
    assert c_nokey.get("/v1/audio/wake-status").status_code == 403
    assert c_nokey.post("/v1/audio/wake-validate", json={"keyword": "小金小金"}).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with c_nokey.websocket_connect("/v1/audio/wake-ws"):
            pass

    # 3) 配置真实 key：拦截非回环 Host 或带浏览器 Origin 的直连
    key_file.write_text("unit-test-local-key", encoding="utf-8")
    c_key = TestClient(mod.app)
    hdr_ok = {"Authorization": "Bearer unit-test-local-key", "Host": "127.0.0.1:18081"}
    with pytest.raises(WebSocketDisconnect):
        with c_key.websocket_connect("/v1/audio/wake-ws", headers={**hdr_ok, "Origin": "http://127.0.0.1:8787"}):
            pass

    # 3b) 并发连接满额时第 3 路返回 4429 且绝不持有线程锁 await 导致死锁（C-F2）
    monkeypatch.setattr(mod, "_KWS_ACTIVE_CONNS", mod.MAX_KWS_WS_CONNS)
    with pytest.raises(WebSocketDisconnect) as cap_exc:
        with c_key.websocket_connect("/v1/audio/wake-ws", headers=hdr_ok):
            pass
    assert cap_exc.value.code == 4429
    assert c_key.get("/v1/audio/wake-status", headers=hdr_ok).status_code == 200
    monkeypatch.setattr(mod, "_KWS_ACTIVE_CONNS", 0)

    # 4) 在本机安装了 stt-venv + 3.3M 模型时，子进程实测 sherpa-onnx 真实流式推理、严格词过滤与词尾 end_sample（B-F3 + B-F5）
    if stt_py.is_file() and model_dir.is_dir():
        key_file.write_text("real-test-key", encoding="utf-8")
        probe_code = """
import json
from pathlib import Path
from fastapi.testclient import TestClient
import importlib.util, numpy as np, soundfile as sf

spec = importlib.util.spec_from_file_location("srv", %r)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.DEFAULT_KEY_PATH = Path(%r)
client = TestClient(mod.app)
hdr = {"Authorization": "Bearer real-test-key", "Host": "127.0.0.1:18081"}
st = client.get("/v1/audio/wake-status", headers=hdr).json()
assert st["ready"] is True, st
val = client.post("/v1/audio/wake-validate", headers=hdr, json={"keyword": "旺财旺财", "sensitivity": "mid"}).json()
assert val["ok"] is True and val["pinyin"] == "w àng c ái w àng c ái", val
kws_lines = [ln.strip() for ln in str(val.get("kws_line") or "").splitlines() if ln.strip()]
assert len(kws_lines) >= 8 and all(ln.endswith("@旺财旺财") for ln in kws_lines), kws_lines
assert any("w āng c ái" in ln for ln in kws_lines), kws_lines
assert any("w àn c ái" in ln for ln in kws_lines), kws_lines
assert any("uàng c ái" in ln for ln in kws_lines), kws_lines
bad_v = client.post("/v1/audio/wake-validate", headers=hdr, json={"keyword": "abc", "sensitivity": "mid"})
assert bad_v.status_code == 400

wav_p = Path(%r) / "test_wavs" / "3.wav"
samples, sr = sf.read(str(wav_p), dtype="int16")

# B-F3 负例：配置「小金小金」时喂入含内置词/文森特卡索的 3.wav，绝不能误触发 wake
with client.websocket_connect("/v1/audio/wake-ws", headers=hdr) as ws:
    assert ws.receive_json()["type"] == "ready"
    for off in range(0, len(samples), 640):
        ws.send_bytes(samples[off:off+640].tobytes())
    ws.send_json({"type": "flush"})
    ws.send_json({"type": "ping"})
    msg = ws.receive_json()
    assert msg["type"] == "pong", f"未配置词绝不可触发唤醒，实收: {msg}"

# B-F5 正例：配置「文森特卡索」并一次性喂入词+尾随连说语音，断言 end_sample 落在词尾而非总长度末尾
with client.websocket_connect("/v1/audio/wake-ws", headers=hdr) as ws:
    assert ws.receive_json()["type"] == "ready"
    ws.send_json({"type": "config", "keyword": "文森特卡索", "sensitivity": "mid", "epoch": 1})
    cfg_ok = ws.receive_json()
    assert cfg_ok["type"] == "config_ok" and cfg_ok["epoch"] == 1
    chunk = samples[:64000]
    # 分两块大包发送（模拟连说已进入解码缓冲），验证 end_sample 远小于总喂入样本 64000
    ws.send_bytes(chunk[:32000].tobytes())
    ws.send_bytes(chunk[32000:64000].tobytes())
    got = ws.receive_json()
    assert got["type"] == "wake" and got["keyword"] == "文森特卡索" and got["epoch"] == 1, got
    assert 16000 < got["end_sample"] < 45000, f"end_sample 应落在词尾附近而非整包末尾 64000: {got}"
    # C-F1：reset 带 epoch 归零 total_samples
    ws.send_json({"type": "reset", "epoch": 2})
    rst = ws.receive_json()
    assert rst["type"] == "reset_ok" and rst["epoch"] == 2
print("REAL_KWS_OK")
""" % (str(server_path), str(key_file), str(model_dir))
        res = subprocess.run([str(stt_py), "-c", probe_code], capture_output=True, text=True)
        assert res.returncode == 0, (res.stdout or "") + (res.stderr or "")
        assert "REAL_KWS_OK" in res.stdout


def test_fake_broker_never_places_orders_via_wake_paths(engine, fake, monkeypatch):
    """验证唤醒语音指令即使包含交易句式，也只产出预览且绝不调用 placeOrder。"""
    from ibkr_engine import voice_local_intent

    fake.set_quotes([Quote("NVDA", 4815747, last=140.0, bid=139.9, ask=140.1, market_data_type=1)])
    engine.start()
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    r_disp = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "限价 139 买入 10 股 NVDA", "context": {"page": "positions", "symbol": "NVDA"}, "allow_cloud_escalate": False},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_disp.status_code == 200
    body = r_disp.json()
    assert body["ok"] is True
    assert body.get("preview_ref")
    pid = body["preview_id"]
    rec_pub = client.get(f"/api/order-ticket/preview-record/{pid}").json()
    assert rec_pub["ok"] is True and rec_pub["ai_initiated"] is True
    # 人工点确认前对券商零报单；且不满 1.0s 驻留提交必须被拒 (409)
    assert getattr(fake, "placed_orders", []) == []
    r_early = client.post(
        "/api/order-ticket/commit",
        json={**rec_pub["canonical_payload"], "preview_id": pid, "confirmed": True},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_early.status_code == 409
    assert "至少等待 1 秒" in r_early.json().get("message", "")
    assert getattr(fake, "placed_orders", []) == []

    # B-F1：追问窗服务端只读硬边界——「调整挂单123到120」在 read_only=True 时绝不生成改单预览
    r_ro_amend = client.post(
        "/api/voice-order/local-dispatch",
        json={"text": "调整挂单123到120", "context": {"page": "orders", "symbol": "NVDA"}, "allow_cloud_escalate": False, "read_only": True},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_ro_amend.status_code == 200
    ro_body = r_ro_amend.json()
    assert ro_body["ok"] is False
    assert ro_body["status"] == "rejected"
    assert not ro_body.get("preview_ref")
    assert not (ro_body.get("panel_action") or {}).get("open_order_action_preview")


def test_frontend_ai_wake_state_machine_and_safety_guards_node_vm():
    node = shutil.which("node")
    assert node
    wake_js = STATIC / "ai-wake.js"
    chat_js = STATIC / "ai-chat.js"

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
  const listeners = {};
  const attrs = {};
  if (id) attrs.id = id;
  return {
    tagName: tag || "DIV",
    id: id || "",
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    textContent: "",
    innerHTML: "",
    style: {},
    children: [],
    classList: makeClassList([]),
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(k, fn) { (listeners[k] = listeners[k] || []).push(fn); },
    removeEventListener(k, fn) { listeners[k] = (listeners[k] || []).filter(f => f !== fn); },
    dispatch(type, ev) { (listeners[type] || []).forEach(fn => fn(Object.assign({ type, target: this, preventDefault() {}, stopPropagation() {} }, ev || {}))); },
    closest() { return null; },
    querySelector(sel) { return sel.startsWith("#") ? byId[sel.slice(1)] || null : null; },
    querySelectorAll() { return []; },
    _listeners: listeners,
  };
}

const byId = {
  "ai-mask": makeEl("DIV", "ai-mask"),
  "ai-dock": makeEl("DIV", "ai-dock"),
  "ai-composer-shell": makeEl("DIV", "ai-composer-shell"),
  "ai-composer": makeEl("DIV", "ai-composer"),
  "ai-live-bar": makeEl("DIV", "ai-live-bar"),
  "ai-q": makeEl("TEXTAREA", "ai-q"),
  "ai-wake-pill": makeEl("DIV", "ai-wake-pill"),
  "ai-wake-toggle": makeEl("BUTTON", "ai-wake-toggle"),
  "ai-wake-menu-btn": makeEl("BUTTON", "ai-wake-menu-btn"),
  "ai-wake-label": makeEl("SPAN", "ai-wake-label"),
  "ai-wake-bar": makeEl("DIV", "ai-wake-bar"),
  "ai-wake-bar-text": makeEl("SPAN", "ai-wake-bar-text"),
  "ai-wake-bar-cd": makeEl("SPAN", "ai-wake-bar-cd"),
  "ai-wake-bar-act": makeEl("BUTTON", "ai-wake-bar-act"),
  "ai-wake-followup-exit": makeEl("BUTTON", "ai-wake-followup-exit"),
  "ai-wake-wave-status": makeEl("SPAN", "ai-wake-wave-status"),
  "ai-wake-pop": makeEl("DIV", "ai-wake-pop"),
  "ai-wake-word": makeEl("INPUT", "ai-wake-word"),
  "ai-wake-pinyin": makeEl("SPAN", "ai-wake-pinyin"),
  "ai-wake-save": makeEl("BUTTON", "ai-wake-save"),
  "ai-wake-err": makeEl("DIV", "ai-wake-err"),
  "ai-wake-reply": makeEl("INPUT", "ai-wake-reply"),
  "ai-wake-followup": makeEl("INPUT", "ai-wake-followup"),
  "ai-wake-stpill": makeEl("SPAN", "ai-wake-stpill"),
  "ai-wake-status-dot": makeEl("I", "ai-wake-status-dot"),
  "ai-wake-status-txt": makeEl("SPAN", "ai-wake-status-txt"),
  "ai-wake-copy-cmd": makeEl("BUTTON", "ai-wake-copy-cmd"),
  "ai-wake-wave": makeEl("DIV", "ai-wake-wave"),
  "ai-wake-wave-canvas": makeEl("CANVAS", "ai-wake-wave-canvas"),
  "ai-wake-wave-time": makeEl("SPAN", "ai-wake-wave-time"),
  "ai-wake-wave-cancel": makeEl("BUTTON", "ai-wake-wave-cancel"),
  "ai-wake-wave-send": makeEl("BUTTON", "ai-wake-wave-send"),
  "otMask": makeEl("DIV", "otMask"),
  "ai-sheet": makeEl("DIV", "ai-sheet"),
  "ai-log": makeEl("DIV", "ai-log"),
  "ai-send": makeEl("BUTTON", "ai-send"),
  "ai-model-main": makeEl("SPAN", "ai-model-main"),
  "ai-model-sub": makeEl("SPAN", "ai-model-sub"),
  "ai-wake-pet-min": makeEl("BUTTON", "ai-wake-pet-min"),
  "ai-wake-pet": makeEl("DIV", "ai-wake-pet"),
  "ai-wake-pet-bub": makeEl("DIV", "ai-wake-pet-bub"),
  "ai-wake-pet-heard": makeEl("DIV", "ai-wake-pet-heard"),
  "ai-wake-pet-txt": makeEl("SPAN", "ai-wake-pet-txt"),
  "ai-wake-pet-cd": makeEl("SPAN", "ai-wake-pet-cd"),
  "ai-wake-pet-acts": makeEl("DIV", "ai-wake-pet-acts"),
  "ai-wake-pet-stop-tts": makeEl("BUTTON", "ai-wake-pet-stop-tts"),
  "ai-wake-pet-expand": makeEl("BUTTON", "ai-wake-pet-expand"),
  "ai-wake-pet-orb": makeEl("BUTTON", "ai-wake-pet-orb"),
  "ai-wake-pet-off": makeEl("BUTTON", "ai-wake-pet-off"),
  "ai-wake-pet-live": makeEl("BUTTON", "ai-wake-pet-live"),
};
byId["ai-live-bar"].setAttribute("data-worklet-url", "/static/ai-live-worklet.js?v=1");
byId["ai-wake-wave-canvas"].getContext = () => ({ clearRect() {}, fillRect() {} });

const docListeners = {};
const winListeners = {};
const sockets = [];
const tracks = [];
const fetchCalls = [];
const voiceDispatches = [];
let ctxRef = { page: "positions", symbol: "NVDA" };
let ttsPlaying = false;
let transcribeDeferred = null;
let bcInstances = [];

const worklets = [];
let replyPlayedCount = 0;
let liveStartCalls = 0;

class FakeAudioWorkletNode {
  constructor(_ctx, name) {
    this.name = name;
    this.port = { onmessage: null, postMessage() {} };
    worklets.push(this);
  }
  connect() {}
  disconnect() {}
}
class FakeAudioContext {
  constructor() { this.sampleRate = 48000; this.currentTime = 0; this.state = "running"; this.audioWorklet = { addModule: () => Promise.resolve() }; }
  resume() { return Promise.resolve(); }
  close() { return Promise.resolve(); }
  createGain() { return { gain: { value: 1, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} }; }
  createOscillator() {
    return {
      type: "sine",
      frequency: { setValueAtTime() {} },
      connect() {},
      start() { replyPlayedCount += 1; },
      stop() {},
    };
  }
  createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
}

let micPermState = "granted";
let gumCalls = 0;

const window = {
  isSecureContext: true,
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#positions" },
  AudioContext: FakeAudioContext,
  AudioWorkletNode: FakeAudioWorkletNode,
  BroadcastChannel: class {
    constructor(name) { this.name = name; this.onmessage = null; bcInstances.push(this); }
    postMessage(d) { bcInstances.forEach(b => { if (b !== this && b.name === this.name && b.onmessage) b.onmessage({ data: d }); }); }
    close() {}
  },
  navigator: {
    permissions: {
      query: () => Promise.resolve({ state: micPermState }),
    },
    mediaDevices: {
      getUserMedia: () => {
        gumCalls += 1;
        const tr = { stopped: false, onended: null, stop() { this.stopped = true; } };
        tracks.push(tr);
        return Promise.resolve({ getTracks: () => [tr], getAudioTracks: () => [tr] });
      },
    },
  },
  DeskCore: {
    esc: v => String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])),
    pushEsc() {}, popEsc() {}, toast() {},
  },
  DeskAITts: {
    isPlaying: () => ttsPlaying,
    isAutoEnabled: () => false,
    stop() {},
    unlockAudio() {},
  },
  VoicePTT: { isActive: () => false, isRecording: () => false },
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  document: {
    readyState: "complete",
    hidden: false,
    body: makeEl("BODY", "body"),
    getElementById: id => byId[id] || null,
    querySelector: sel => sel === 'meta[name="ibkr-csrf"]' ? { getAttribute: () => "csrf-1" } : null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
    addEventListener(k, fn) { (docListeners[k] = docListeners[k] || []).push(fn); },
    removeEventListener(k, fn) { docListeners[k] = (docListeners[k] || []).filter(f => f !== fn); },
  },
  WebSocket: class {
    constructor(url) { this.url = url; this.readyState = 1; this.sent = []; sockets.push(this); }
    send(d) { this.sent.push(d); }
    close() { this.readyState = 3; }
  },
  fetch: (url, init) => {
    fetchCalls.push({ url: String(url), init });
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "旺财旺财", pinyin: "w àng c ái w àng c ái", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_test_1" }) });
    }
    if (String(url).includes("/api/voice-order/local-transcribe")) {
      if (transcribeDeferred) return new Promise(res => { transcribeDeferred = res; });
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "旺财旺财，看看英伟达" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
  addEventListener(k, fn) { (winListeners[k] = winListeners[k] || []).push(fn); },
  URL: { createObjectURL: () => "blob:ok", revokeObjectURL() {} },
  Blob: class { constructor(parts, opts) { this.parts = parts; this.size = parts.reduce((a, b) => a + (b.byteLength || b.length || 0), 0); this.type = opts && opts.type; } },
  AbortController: globalThis.AbortController,
  requestAnimationFrame: () => 1,
  cancelAnimationFrame() {},
  setTimeout, clearTimeout, setInterval, clearInterval,
  FormData: class { constructor() { this.fields = []; } append(k, v) { this.fields.push([k, v]); } },
};
window.window = window;
window.DeskAI = {
  currentContext: () => Object.assign({}, ctxRef),
  sendVoiceCommand: (text, ctx, opts) => {
    voiceDispatches.push({ text, ctx, opts });
    if (opts && opts.onTurnDone) setTimeout(() => opts.onTurnDone({ ok: true, isPureNav: false }), 10);
  },
  startGeminiLive() { liveStartCalls += 1; },
  stopGeminiLive() {},
  isLiveOn: () => false,
  isBusy: () => false,
  showSheet() {},
  refreshCsrfToken: () => Promise.resolve("csrf-1"),
};

vm.createContext(window);
const path = require("path");
const wakeDir = path.dirname(process.argv[1]);
vm.runInContext(fs.readFileSync(path.join(wakeDir, "ai-wake-audio.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(path.join(wakeDir, "ai-wake-endpoint.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(path.join(wakeDir, "ai-wake-ui.js"), "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);

async function run() {
  const W = window.DeskAIWake;
  assert(W, "DeskAIWake 必须导出");

  // 1) WAV 44 字节 RIFF/WAVE 头封装校验
  const wavBlob = W._buildWavBlob([new Int16Array(640)]);
  assert.strictEqual(wavBlob.size, 44 + 1280);
  const hdr = new Uint8Array(wavBlob.parts[0]);
  assert.strictEqual(String.fromCharCode(hdr[0], hdr[1], hdr[2], hdr[3]), "RIFF");
  assert.strictEqual(String.fromCharCode(hdr[8], hdr[9], hdr[10], hdr[11]), "WAVE");

  // 2) 非回环页面（Tailscale 远端域名）禁止启用唤醒且不发起签票
  window.location.hostname = "macmini.tail123.ts.net";
  assert.strictEqual(W.isLoopbackOrigin(), false);
  const blockedStart = await W.start();
  assert.strictEqual(blockedStart, false);
  window.location.hostname = "127.0.0.1";

  // 3) 正常启动待机 + 连说 end_sample 精准裁切（只留唤醒后样本，彻底丢弃唤醒前交易杂音）
  await W.init();
  const ok = await W.start();
  assert.strictEqual(ok, true);
  assert.strictEqual(W.getState(), "standby");
  const ws = sockets[0];
  ws.onmessage({ data: JSON.stringify({ type: "ready" }) });

  // 送 4 帧（2560 样本）：前 2 帧为“买一万股”，后 2 帧是唤醒词结束 + 后续语音
  const f1 = new Int16Array(640).fill(500);
  const f2 = new Int16Array(640).fill(600);
  const f3 = new Int16Array(640).fill(700);
  const f4 = new Int16Array(640).fill(800);
  W._feedTestPcm(f1.buffer, 0.2); // samples 0..640
  W._feedTestPcm(f2.buffer, 0.2); // samples 640..1280
  W._feedTestPcm(f3.buffer, 0.25); // samples 1280..1920
  // 模拟在第 2 帧结束（end_sample=1280）触发 wake，后接 f3、f4 语音
  ws.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280 }) });
  W._feedTestPcm(f4.buffer, 0.3); // samples 1920..2560
  const postFrames = W._getCapturedFramesSinceWake();
  assert(postFrames.every(fr => fr.localEnd > 1280), "绝不能把 end_sample 之前的旁白帧混入录音");

  // 4) 转写途中切换页面/标的或打开 OrderModal：废弃 wakeGen，晚到 ASR 结果绝不派发
  W._resetForTest();
  await W.start();
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  transcribeDeferred = () => {};
  let pendingResolve = null;
  window.fetch = (url) => {
    if (String(url).includes("local-transcribe")) return new Promise(r => { pendingResolve = r; });
    if (String(url).includes("wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_2" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { keyword: "旺财旺财", mode: "smart", sensitivity: "mid", reply_enabled: false, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false }, kws_status: { ready: true } }) });
  };
  const inflight = W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 10));
  // 转写未归来前弹出下单弹窗 -> 立即进入 paused 并作废当前代
  byId["otMask"].classList.add("on");
  W.syncAvoidance();
  assert.strictEqual(W.getState(), "paused");
  const dispatchesBefore = voiceDispatches.length;
  pendingResolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看英伟达" }) });
  await inflight;
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(voiceDispatches.length, dispatchesBefore, "作废代次的晚到转写结果必须丢弃");
  byId["otMask"].classList.remove("on");
  W.syncAvoidance();
  assert.strictEqual(W.getState(), "standby");

  // 4b) 转写途中切换页面标的（NVDA -> AAPL）：晚到结果绝不派发到新标的
  ctxRef = { page: "positions", symbol: "NVDA" };
  let pendingSymResolve = null;
  window.fetch = (url) => {
    if (String(url).includes("local-transcribe")) return new Promise(r => { pendingSymResolve = r; });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  const inflightSym = W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 10));
  ctxRef = { page: "positions", symbol: "AAPL" };
  const dispatchesSym0 = voiceDispatches.length;
  pendingSymResolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看这只现价" }) });
  await inflightSym;
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(voiceDispatches.length, dispatchesSym0, "标的切换后的旧转写结果必须丢弃");

  // 4c) sendVoiceCommand 异步 onTurnDone 回调：正常只读进入 followup，hasModal=true 回 standby 不开追问窗
  ctxRef = { page: "positions", symbol: "NVDA" };
  let nextTurnOutcome = { ok: true, hasModal: false };
  let triggerTurnDone = null;
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => {
    voiceDispatches.push({ text, ctx, opts });
    triggerTurnDone = () => { if (opts && opts.onTurnDone) opts.onTurnDone(nextTurnOutcome); };
  };
  window.fetch = (url) => {
    if (String(url).includes("local-transcribe")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看英伟达" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 15));
  assert.strictEqual(W.getState(), "dispatching", "onTurnDone 触发前不得提前打开追问窗");
  triggerTurnDone();
  assert.strictEqual(W.getState(), "followup", "只读终态完成后应进入 8s 追问窗");

  nextTurnOutcome = { ok: true, hasModal: true };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 15));
  triggerTurnDone();
  assert.strictEqual(W.getState(), "standby", "返回交易弹窗终态时不得开启追问窗");

  // 4d) visibilitychange 后台标签自动切 paused，回前台恢复 standby
  window.document.hidden = true;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  assert.strictEqual(W.getState(), "paused");
  assert.strictEqual(byId["ai-wake-bar"].hidden, true, "paused 自动避让态严禁弹出 ai-wake-bar 顶条");
  assert.strictEqual(byId["ai-wake-label"].textContent, "已避让");
  assert.strictEqual(W.getState(), "paused");
  window.document.hidden = false;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  assert.strictEqual(W.getState(), "standby");

  // 5) 追问窗权限收缩：追问窗内只放行只读/导航，拦截直接交易口令（含改单/调整挂单）并禁用静默升云
  assert.strictEqual(W.isTradeUtteranceBlockedInFollowup("限价 120 买入 100 股 NVDA"), true);
  assert.strictEqual(W.isTradeUtteranceBlockedInFollowup("调整挂单123到120"), true);
  assert.strictEqual(W.isTradeUtteranceBlockedInFollowup("short"), true);
  assert.strictEqual(W.isTradeUtteranceBlockedInFollowup("short AAPL"), true);
  assert.strictEqual(W.isTradeUtteranceBlockedInFollowup("看看苹果现价"), false);

  // 6) B-F3 前端 Live 误词拦截：配置为小金小金时收到模型内置词「小爱同学」绝不启动 Live
  W._resetForTest();
  window.fetch = (url, init) => {
    if (String(url).includes("wake-config") && init && init.method === "PUT") {
      const cfg = JSON.parse(init.body || "{}");
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: cfg }) });
    }
    if (String(url).includes("wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_live" }) });
    }
    if (String(url).includes("local-transcribe")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看英伟达" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.saveConfig({ mode: "live", keyword: "旺财旺财" });
  const liveOk = await W.start();
  assert.strictEqual(liveOk, true);
  const wsLive = sockets[sockets.length - 1];
  wsLive.onmessage({ data: JSON.stringify({ type: "ready" }) });
  liveStartCalls = 0;
  wsLive.onmessage({ data: JSON.stringify({ type: "wake", keyword: "小爱同学", end_sample: 640, epoch: 0 }) });
  assert.strictEqual(liveStartCalls, 0, "非配置词绝不能在 Live 模式触发 Gemini Live");
  assert.strictEqual(W.getState(), "standby");
  await W.saveConfig({ mode: "smart", keyword: "旺财旺财", reply_enabled: true, followup_enabled: true });

  // 7) B-F4 + B-F6 + C-F1 + B-F9：用真实注册的 Worklet.port.onmessage 与 WS.onmessage 跑通连续三轮唤醒
  W._resetForTest();
  window.fetch = (url) => {
    if (String(url).includes("wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_real_cb" }) });
    if (String(url).includes("local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看英伟达" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.start();
  const realWs = sockets[sockets.length - 1];
  const realWorklet = worklets[worklets.length - 1];
  assert(realWorklet && typeof realWorklet.port.onmessage === "function", "Worklet 回调必须已注册");
  realWs.onmessage({ data: JSON.stringify({ type: "ready" }) });

  // 第 1 轮（一句连说 + 自动朗读 TTS 不得打断 8s 追问窗，B-F4 + B-F9）
  let r1DispatchOpts = null;
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => {
    r1DispatchOpts = opts;
    voiceDispatches.push({ text, ctx, opts });
    // 模拟本轮回答自动朗读开始 -> syncAvoidance 不得打断 dispatching
    ttsPlaying = true;
    W.syncAvoidance();
    assert.strictEqual(W.getState(), "dispatching", "本轮回答自动朗读期间不得把 dispatching 误判为外部避让");
    setTimeout(() => {
      ttsPlaying = false;
      W.syncAvoidance(); // 触发 300ms 冷却
      opts.onTurnDone({ ok: true, hasModal: false });
    }, 30);
  };
  // 经由真实 worklet.port.onmessage 送 2 帧唤醒词 + 2 帧连说指令
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(700).buffer, rms: 0.25 } });
  realWs.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(700).buffer, rms: 0.25 } });
  // 等 350ms splitTimer -> 进入 listening
  await new Promise(r => setTimeout(r, 400));
  assert.strictEqual(W.getState(), "listening", "第 1 轮连说经由真实 Worklet 回调必须进入 listening");
  assert.strictEqual(byId["ai-wake-bar"].hidden, true, "listening 态必须原地用声波胶囊展示，严禁弹出 ai-wake-bar 叠罗汉");
  // 送静音帧，并直接点击发送（模拟静默结束）进入转写 -> dispatching -> 自动朗读 -> 冷却后进入 followup
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 420));
  assert.strictEqual(W.getState(), "followup", "本轮自动朗读及 300ms 冷却结束后必须成功打开 8s 追问窗 (B-F9)");
  assert.strictEqual(byId["ai-wake-bar"].hidden, true, "followup 态必须内聚至主胶囊微标，严禁弹出 ai-wake-bar 叠罗汉");
  assert(byId["ai-wake-label"].textContent.includes("追问"), "followup 态微胶囊应直接显示追问倒计时");
  assert.strictEqual(byId["ai-wake-followup-exit"].hidden, false, "followup 态应显示快捷退回按钮");

  // 追问期间塞入大量非 standby PCM 帧（不发给 18081），然后回到 standby（触发 reset epoch=1）
  for (let i = 0; i < 6; i++) {
    realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(10).buffer, rms: 0.001 } });
  }
  byId["ai-wake-bar-act"].dispatch("click"); // resumeStandby -> 发 reset epoch=1
  assert.strictEqual(W.getState(), "standby");
  const resetMsg = realWs.sent.filter(x => typeof x === "string" && x.includes('"reset"')).pop();
  assert(resetMsg && JSON.parse(resetMsg).epoch >= 1, "恢复待机必须下发带 epoch 的 reset");
  const epoch2 = JSON.parse(resetMsg).epoch;

  // 等待冷却结束（超过 1800ms）后进行第 2 轮停顿唤醒（B-F4 + B-F6 + C-F1）
  await new Promise(r => setTimeout(r, 1450));
  // 真实 Worklet 回调送 2 帧唤醒词 + 2 帧停顿静音
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.25 } });
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.25 } });
  const repliesBefore = replyPlayedCount;
  realWs.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: epoch2 }) });
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(0).buffer, rms: 0.001 } });
  await new Promise(r => setTimeout(r, 420));
  assert(replyPlayedCount > repliesBefore, "第 2 轮停顿唤醒必须准确播放唤醒应答，绝不能把唤醒前旧帧误当连说 (B-F6/C-F1)");
  assert.strictEqual(W.getState(), "listening", "第 2 轮应答后必须进入 listening (B-F4)");

  // 8) B-F8：dispatching 飞行途中调用 stop()，必须触发 dispatchAbort.signal.aborted 与 isStale()===true
  let capturedDispatchOpts = null;
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => { capturedDispatchOpts = opts; };
  await new Promise(r => setTimeout(r, 220));
  realWorklet.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(900).buffer, rms: 0.28 } });
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 30));
  assert(capturedDispatchOpts && capturedDispatchOpts.signal, "sendVoiceCommand 必须收到 AbortSignal");
  assert.strictEqual(capturedDispatchOpts.signal.aborted, false);
  assert.strictEqual(capturedDispatchOpts.isStale(), false);
  W.stop();
  assert.strictEqual(capturedDispatchOpts.signal.aborted, true, "stop() 必须中止飞行中的 local-dispatch 请求 (B-F8)");
  assert.strictEqual(capturedDispatchOpts.isStale(), true, "stop() 后 isStale() 必须为 true (B-F8)");

  // 9) B-F4 暂停恢复后第 3 轮仍能经由真实回调唤醒
  await W.start();
  const ws3 = sockets[sockets.length - 1];
  const wk3 = worklets[worklets.length - 1];
  ws3.onmessage({ data: JSON.stringify({ type: "ready" }) });
  window.document.hidden = true;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  assert.strictEqual(W.getState(), "paused");
  assert.strictEqual(byId["ai-wake-bar"].hidden, true, "paused 自动避让态严禁弹出 ai-wake-bar 顶条");
  assert.strictEqual(byId["ai-wake-label"].textContent, "已避让");
  assert.strictEqual(W.getState(), "paused");
  window.document.hidden = false;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  assert.strictEqual(W.getState(), "standby");
  const reset3 = ws3.sent.filter(x => typeof x === "string" && x.includes('"reset"')).pop();
  const epoch3 = JSON.parse(reset3).epoch;
  await new Promise(r => setTimeout(r, 1850));
  wk3.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(600).buffer, rms: 0.25 } });
  ws3.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: epoch3 }) });
  assert.strictEqual(W.getState(), "listening", "暂停恢复后真实 Worklet/WS 回调仍必须 0ms 直入 listening (B-F4)");

  // 10) B-F7：多标签 BroadcastChannel 抢占时旧标签必须释放麦克风与 WS（归还 1 路并发配额）
  const trackBeforePreempt = tracks[tracks.length - 1];
  const wsBeforePreempt = sockets[sockets.length - 1];
  let releasedNotified = false;
  const peerBc = new window.BroadcastChannel("hetian_wake_master");
  peerBc.onmessage = (ev) => { if (ev && ev.data && ev.data.type === "released") releasedNotified = true; };
  peerBc.postMessage({ type: "claim", tabId: "other-tab", ts: Date.now() + 1000 });
  assert.strictEqual(W.getState(), "paused");
  assert.strictEqual(trackBeforePreempt.stopped, true, "被抢占的旧标签必须立即停止麦克风采集 (B-F7)");
  assert.strictEqual(wsBeforePreempt.readyState, 3, "被抢占的旧标签必须立即关闭 WS 归还并发名额 (B-F7)");
  assert.strictEqual(releasedNotified, true, "被抢占的旧标签应广播 released 通知 (B-F7)");

  W.stop();

  // 11) 标点唤醒词剥离 + 联动底部「智能路由 Auto」升云 + 小宠物免弹窗静默模式回归
  assert.strictEqual(W.stripLeadingWakePhrase("旺财，旺财，打开 Space X。", "旺财旺财"), "打开 Space X。");
  assert.strictEqual(W.stripLeadingWakePhrase("小金，小金，打开 Space X。", "小金小金"), "打开 Space X。");
  assert.strictEqual(W.stripLeadingWakePhrase("小金 小金 打开SpaceX。", "小金小金"), "打开SpaceX。");
  let mockProv = "auto";
  let petCollapsedCalls = [];
  window.DeskAI.getActiveProvider = () => mockProv;
  window.DeskAI.setPetCollapsed = (c, s) => { petCollapsedCalls.push({ collapsed: !!c, openSheet: !!s }); };
  await W.start();
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  assert.strictEqual(W.enterPetMode("小金待命中", 2000), true);
  assert.strictEqual(W.isPetMode(), true);
  assert.strictEqual(byId["ai-wake-pet"].hidden, false);
  assert.strictEqual(byId["ai-wake-pet-txt"].textContent, "小金待命中");
  assert(petCollapsedCalls.some(x => x.collapsed === true), "进入小宠物态必须收起大面板");

  let lastPetDispatch = null;
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => {
    lastPetDispatch = { text, ctx, opts };
    if (opts && opts.onTurnDone) opts.onTurnDone({ ok: true, hasModal: false, isPureNav: true, reply: "已切换至 SPCX 个股详情" });
  };
  window.fetch = (url) => {
    if (String(url).includes("local-transcribe")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "旺财，旺财，打开 Space X。" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(lastPetDispatch.text, "打开 Space X。", "唤醒前带逗号的「小金，小金，」必须完整剥离");
  assert.strictEqual(lastPetDispatch.opts.allowCloudEscalate, true, "底部选智能路由 Auto 时首轮唤醒必须允许升云");
  assert.strictEqual(lastPetDispatch.opts.requireBackendEscalate, true, "唤醒请求必须声明仅由后端决定升云 (F2)");
  assert.strictEqual(lastPetDispatch.opts.quietLocal, true, "小宠物模式下必须静默执行不弹大窗");
  assert.strictEqual(W.isPetMode(), true, "纯本地跳页后必须保持小宠物悬浮态");
  assert.strictEqual(byId["ai-wake-pet-txt"].textContent, "已切换至 SPCX 个股详情");

  // F4: 即使唤醒配置 allow_cloud_escalate=true，底部切到 local-fast 时必须以底部纯本地为准严禁升云
  await W.saveConfig({ allow_cloud_escalate: true });
  mockProv = "local-fast";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(lastPetDispatch.opts.allowCloudEscalate, false, "底部切纯本地模式时严禁升云 (F4)");

  // F3: 小宠物态下收到 WS error 故障停止时，必须展开副驾面板并 toast 提示，绝不静默吞掉错误
  let errToasts = [];
  window.DeskCore.toast = (m) => { errToasts.push(m); };
  petCollapsedCalls = [];
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "error", message: "本地 KWS 模型崩溃" }) });
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), false);
  assert(petCollapsedCalls.some(x => x.collapsed === false), "小宠物态故障停止必须展开面板显示错误 (F3)");
  assert(errToasts.some(m => String(m).includes("本地 KWS 模型崩溃")), "小宠物态故障停止必须 toast 提示原因 (F3)");

  // 重新启动进宠物态，点击小宠物本体应退出小宠物态并展开面板
  window.fetch = (url) => {
    if (String(url).includes("wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_pet_2" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.start();
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  W.enterPetMode("待命", 2000);
  petCollapsedCalls = [];
  byId["ai-wake-pet-orb"].dispatch("click");
  assert.strictEqual(W.isPetMode(), false);
  assert.strictEqual(byId["ai-wake-pet"].hidden, true);
  assert(petCollapsedCalls.some(x => x.collapsed === false), "点击小宠物必须展开完整副驾");

  // 12) 旺财 smart 模式下说「打开实时对话。」直入 live_handoff，且 resumeFromLive({ switchToWake: true }) 切回旺财悬浮球
  assert.strictEqual(W.isOpenLivePhrase("打开实时对话。"), true);
  assert.strictEqual(W.isOpenLivePhrase("开启实时通话"), true);
  assert.strictEqual(W.isOpenLivePhrase("不要打开实时对话"), false);
  assert.strictEqual(W.isOpenLivePhrase("关闭实时对话"), false);
  let liveStartedCount = 0;
  let liveIsOnFlag = false;
  mockProv = "auto";
  window.DeskAI.startGeminiLive = () => { liveStartedCount += 1; liveIsOnFlag = true; };
  window.DeskAI.isLiveOn = () => liveIsOnFlag;
  window.fetch = (url, init) => {
    if (String(url).includes("wake-config") && init && init.method === "PUT") {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: JSON.parse(init.body || "{}") }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.saveConfig({ mode: "smart", keyword: "旺财旺财", cloud_direct_audio: true });
  W.enterPetMode("旺财待命中", 2000);
  window.fetch = (url) => {
    if (String(url).includes("local-transcribe")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "旺财，旺财，打开实时对话。" }) });
    }
    if (String(url).includes("wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_after_bye" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(liveStartedCount, 1, "smart 模式下说「打开实时对话。」必须零云端直接启动 Gemini Live");
  assert.strictEqual(W.getState(), "live_handoff", "交接给 Live 后必须进入 live_handoff 状态");
  liveIsOnFlag = false;
  assert.strictEqual(W.resumeFromLive({ switchToWake: true }), true, "拜拜挂断后必须立即切回旺财");
  await new Promise(r => setTimeout(r, 30));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  assert.strictEqual(W.getState(), "standby", "切回旺财后必须恢复待命监听");
  assert.strictEqual(W.isPetMode(), true, "拜拜挂断后必须自动缩回右下角旺财悬浮球");
  assert(byId["ai-wake-pet-txt"].textContent.includes("旺财待命中"), "气泡必须提示旺财待命中");

  W.stop();

  // 12) 默认开启待命（autoStart）、无手势 AudioContext 解锁、受阻静默金元宝降级、后台页签延迟、手动关闭不自启、金元宝 SVG 验收
  byId["ai-mask"].hidden = true;
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "小金小金", pinyin: "x iǎo j īn x iǎo j īn", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: true },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_auto_1" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };

  // 12a) autoStart=true 且未阻断：自动进入 standby 并缩为右下角小宠物
  W._resetForTest();
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "standby", "打开默认待命应自动进入 standby");
  assert.strictEqual(W.isPetMode(), true, "ai-mask 隐藏时默认待命应缩为悬浮小宠物");

  // 12b) getUserMedia 受阻时的静默金元宝降级（不弹 toast、不展面板），且点击金元宝可手动激活
  W._resetForTest();
  errToasts = [];
  petCollapsedCalls = [];
  const origGum = window.navigator.mediaDevices.getUserMedia;
  window.navigator.mediaDevices.getUserMedia = () => Promise.reject(new Error("Permission denied"));
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), true, "自启受阻应保留可点击金元宝休眠态");
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"), "受阻降级必须加 is-dormant 类");
  assert.strictEqual(errToasts.length, 0, "静默自启受阻绝不弹错误 toast");
  assert(!petCollapsedCalls.some(x => x.collapsed === false), "静默自启受阻绝不强行展开副驾面板");
  window.navigator.mediaDevices.getUserMedia = origGum;
  byId["ai-wake-pet-orb"].dispatch("click");
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "standby", "点击休眠金元宝必须发起用户手势启动");
  assert(!byId["ai-wake-pet"].classList.contains("is-dormant"));

  // 12c) 手动点 × 关闭后不再因 visibilitychange 触发自启
  byId["ai-wake-pet-off"].dispatch("click");
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), false);
  window.document.hidden = false;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "off", "手动关闭后切回前台不得违背用户意图重开");

  // 12d) 后台页签打开（document.hidden=true）延迟到切回前台时再自启
  W._resetForTest();
  window.document.hidden = true;
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "off", "后台标签页打开时不得提前抢占麦克风");
  window.document.hidden = false;
  (docListeners.visibilitychange || []).forEach(fn => fn());
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "standby", "切回前台后应自动恢复延迟待命");

  // 12e) AudioContext suspended 时首击自动 resume 解锁
  W._resetForTest();
  let resumedCount = 0;
  let allowAudioResume = false;
  const OrigAC = window.AudioContext;
  window.AudioContext = class extends OrigAC {
    constructor() { super(); this.state = "suspended"; }
    resume() {
      resumedCount += 1;
      if (allowAudioResume) {
        this.state = "running";
        if (this.onstatechange) this.onstatechange();
      }
      return Promise.resolve();
    }
  };
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(byId["ai-wake-pet-txt"].textContent, "点页面任意处激活旺财收音");
  allowAudioResume = true;
  (docListeners.pointerdown || []).slice().forEach(fn => fn({ type: "pointerdown" }));
  await new Promise(r => setTimeout(r, 20));
  assert(resumedCount >= 1, "首次 pointerdown 必须自动调用 AudioContext.resume()");
  assert(byId["ai-wake-pet-txt"].textContent.includes("旺财待命中"), "解锁后气泡应恢复待命提示");
  window.AudioContext = OrigAC;

  // 12f) auto_start=false 时不自启
  W._resetForTest();
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "小金小金", pinyin: "x iǎo j īn x iǎo j īn", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: false },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), false);

  // 12g) 金元宝图标与配置面板 DOM 断言
  const wakeSrc = fs.readFileSync(path.join(wakeDir, "ai-wake-ui.js"), "utf8") + "\n" + fs.readFileSync(process.argv[1], "utf8");
  assert(wakeSrc.includes("xiaojin-crown-grad") && wakeSrc.includes("xiaojin-body-grad"), "必须采用招财金元宝渐变 SVG");
  assert(wakeSrc.includes("ai-pet-sparkle") && wakeSrc.includes("ai-wake-autostart"), "必须包含金色星芒与打开默认待命开关");

  // 12h) F1：权限为 prompt 或不支持 permissions.query 时不得弹 getUserMedia，直接展现休眠元宝，点按再授权启动
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "小金小金", pinyin: "x iǎo j īn x iǎo j īn", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: true },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_perm_1" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  micPermState = "prompt";
  const gum0 = gumCalls;
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(gumCalls, gum0, "mic 权限为 prompt 时不得在页面打开瞬间弹 getUserMedia (F1)");
  assert.strictEqual(W.getState(), "off");
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"), "prompt 态应先展现休眠金元宝 (F1)");
  byId["ai-wake-pet-orb"].dispatch("click");
  await new Promise(r => setTimeout(r, 30));
  assert(gumCalls > gum0, "点击休眠元宝后必须发起 getUserMedia (F1)");
  assert.strictEqual(W.getState(), "standby");
  micPermState = "granted";

  // 12i) F2：自动启动 A 的异步 getUserMedia 在用户重开 B 之后才失败，绝不能关停 B
  W._resetForTest();
  let rejectA = null;
  const origGum2 = window.navigator.mediaDevices.getUserMedia;
  window.navigator.mediaDevices.getUserMedia = () => new Promise((_res, rej) => { rejectA = rej; });
  const pA = W.start(false, { auto: true });
  await new Promise(r => setTimeout(r, 20));
  W.stop();
  window.navigator.mediaDevices.getUserMedia = origGum2;
  await W.start();
  const wsB = sockets[sockets.length - 1];
  const trB = tracks[tracks.length - 1];
  wsB.onmessage({ data: JSON.stringify({ type: "ready" }) });
  assert.strictEqual(W.getState(), "standby");
  rejectA(new Error("late A fail"));
  await pA;
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "standby", "过期启动 A 失败绝不能关闭已就绪的新会话 B (F2)");
  assert.strictEqual(wsB.readyState, 1, "过期失败回调绝不能关闭 B 的 WS (F2)");
  assert.strictEqual(trB.stopped, false, "过期失败回调绝不能停掉 B 的音频轨 (F2)");

  // 12j) F3：4429 容量报错先发 error 再关 4429 时进入有界重试，重试耗尽保留休眠元宝可点击重试
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  errToasts = [];
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 25));
  // 模拟前 2 次均先收后端 error 再收 close(4429)，第 3 次成功 ready
  const ws4429_1 = sockets[sockets.length - 1];
  ws4429_1.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "本机语音唤醒连接数已达上限（最多 2 路）" }) });
  ws4429_1.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 260));
  assert(sockets.length > 0 && sockets[sockets.length - 1] !== ws4429_1, "收到 4429 error+close 后必须进入有界重试 (F3)");
  const ws4429_2 = sockets[sockets.length - 1];
  ws4429_2.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "本机语音唤醒连接数已达上限（最多 2 路）" }) });
  ws4429_2.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 260));
  const ws4429_3 = sockets[sockets.length - 1];
  ws4429_3.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "本机语音唤醒连接数已达上限（最多 2 路）" }) });
  ws4429_3.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "off");
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"), "4429 重试耗尽后仍必须保留可点击重试的休眠金元宝 (F3)");
  assert.strictEqual(errToasts.length, 0, "自动启动 4429 重试耗尽不弹误报 toast (F3)");
  byId["ai-wake-pet-orb"].dispatch("click");
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.getState(), "standby", "名额释放后点击休眠元宝必须能立即恢复待命 (F3)");

  // 12k) F4：初始化期间用户打开副驾面板，启动完成后不得强行把副驾收起
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  petCollapsedCalls = [];
  let resolveGumOpen = null;
  window.navigator.mediaDevices.getUserMedia = () => new Promise(res => {
    const tr = { stopped: false, onended: null, stop() { this.stopped = true; } };
    tracks.push(tr);
    resolveGumOpen = () => res({ getTracks: () => [tr], getAudioTracks: () => [tr] });
  });
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 20));
  // 麦克风初始化尚在进行时，用户主动展开副驾面板
  byId["ai-mask"].hidden = false;
  W.onPanelOpened();
  resolveGumOpen();
  await new Promise(r => setTimeout(r, 30));
  window.navigator.mediaDevices.getUserMedia = origGum2;
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.isPetMode(), false, "初始化期间已打开面板时绝不能强行缩回宠物态 (F4)");
  assert.strictEqual(byId["ai-mask"].hidden, false, "初始化期间用户刚打开的面板绝不能被强行折叠 (F4)");
  assert(!petCollapsedCalls.some(x => x.collapsed === true), "不得调用 setPetCollapsed(true) 关闭用户面板 (F4)");

  // 12l) 错误横幅（state === "off"）红点着色与「关闭」按钮点击必须能收起横幅，不再卡死
  W._resetForTest();
  byId["ai-mask"].hidden = false;
  errToasts = [];
  await W.start();
  await new Promise(r => setTimeout(r, 20));
  const wsErrBar = sockets[sockets.length - 1];
  wsErrBar.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "其他页面的唤醒通道正忙，请稍后重试" }) });
  wsErrBar.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 260));
  const wsErrBar2 = sockets[sockets.length - 1];
  wsErrBar2.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "其他页面的唤醒通道正忙，请稍后重试" }) });
  wsErrBar2.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 260));
  const wsErrBar3 = sockets[sockets.length - 1];
  wsErrBar3.onmessage({ data: JSON.stringify({ type: "error", code: 4429, message: "其他页面的唤醒通道正忙，请稍后重试" }) });
  wsErrBar3.onclose({ code: 4429 });
  await new Promise(r => setTimeout(r, 25));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(byId["ai-wake-bar"].hidden, false, "手动启动失败后应展示错误提示条");
  assert(byId["ai-wake-bar"].classList.contains("is-error"), "错误提示条必须挂 is-error 红点类");
  assert.strictEqual(byId["ai-wake-bar-act"].textContent, "关闭", "state===off 时横幅按钮文案必须为关闭");
  byId["ai-wake-bar-act"].dispatch("click");
  assert.strictEqual(byId["ai-wake-bar"].hidden, true, "点击关闭按钮必须立即隐藏错误提示条，绝不卡死");

  // 12m) 收到后端 preempted/4409 时静默释放，不弹红 toast、不重试、面板收起态退回休眠金元宝
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  errToasts = [];
  petCollapsedCalls = [];
  await W.start();
  await new Promise(r => setTimeout(r, 20));
  const sockBeforePreempt = sockets.length;
  const wsPre = sockets[sockets.length - 1];
  wsPre.onmessage({ data: JSON.stringify({ type: "ready" }) });
  wsPre.onmessage({ data: JSON.stringify({ type: "preempted", code: 4409, message: "已由新打开的页面接管语音唤醒" }) });
  wsPre.onclose({ code: 4409 });
  await new Promise(r => setTimeout(r, 260));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(sockets.length, sockBeforePreempt, "被 4409 抢占后不得自动重连");
  assert.strictEqual(errToasts.length, 0, "被 4409 抢占不得弹红色错误 toast");
  assert(!petCollapsedCalls.some(x => x.collapsed === false), "被 4409 抢占不得强行展开后台副驾面板");
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"), "后台态被 4409 抢占应静默退回休眠金元宝");

  // 12n) F3 回归：自动启动(auto:true)不得发 claim 广播且 WS URL 带 preempt=0；用户手动启动带 preempt=1
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 25));
  const wsAutoUrl = sockets[sockets.length - 1].url || "";
  assert(wsAutoUrl.includes("preempt=0"), "自动启动必须带 preempt=0，不得打断已活跃页面 (F3)");
  W.stop();
  await W.start();
  await new Promise(r => setTimeout(r, 25));
  const wsManUrl = sockets[sockets.length - 1].url || "";
  assert(wsManUrl.includes("preempt=1"), "用户主动开启必须带 preempt=1 接管唤醒通道 (F3)");

  // 12o) F2+F3+F4+F5+F6：延迟 ready 不发 PCM、不匹配 ready 等待 config_ok、403 CSRF 重试保存自动拉起、
  //      18081 恢复后点保存拉起、启动/转写/处理状态胶囊精确展示
  W._resetForTest();
  let mockKwsReady = true;
  let putAttempt = 0;
  let failFirstPut403 = false;
  window.DeskAI.refreshCsrfToken = () => Promise.resolve("csrf-refreshed");
  window.fetch = (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config") && init && init.method === "PUT") {
      putAttempt += 1;
      if (failFirstPut403 && putAttempt === 1) {
        return Promise.resolve({ ok: false, status: 403, json: () => Promise.resolve({ ok: false, error: "csrf" }) });
      }
      const cfg = JSON.parse(init.body || "{}");
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: cfg }) });
    }
    if (u.includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "旺财旺财", pinyin: "w àng c ái w àng c ái", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: true },
          kws_status: { ready: mockKwsReady, model: "kws-3.3M", error: mockKwsReady ? "" : "未就绪" },
        }),
      });
    }
    if (u.includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_12o" }) });
    }
    if (u.includes("/api/voice-order/local-transcribe")) {
      return new Promise(res => { pending12oTranscribe = () => res({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "看看苹果" }) }); });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  let pending12oTranscribe = null;

  await W.init({ autoStart: false });
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "未开启", "state===off 时弹窗状态不得误报为已开启/就绪");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), false, "state===off 不得亮绿点");

  // F2 + F6: 启动未收到 ready 前显示「启动中」（灰点），且持续喂入 PCM 不发送也不计入 KWS 样本
  await W.start();
  await new Promise(r => setTimeout(r, 20));
  const wsMismatch = sockets[sockets.length - 1];
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "启动中", "未收到 ready 前不得显示待命中 (F6)");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), false, "未收到 ready 前不得亮绿点 (F6)");
  const preReadyFrame = new Int16Array(640).fill(111);
  W._feedTestPcm(preReadyFrame.buffer, 0.2);
  assert.strictEqual(wsMismatch.sent.length, 0, "收到对齐 ready 前禁止向 WS 发送 PCM (F2)");

  // F3: 收到不匹配 ready 后保持 starting 且下发 config，收到过期 config_ok 不放行，收到匹配 config_ok 才进入 standby
  wsMismatch.onmessage({ data: JSON.stringify({ type: "ready", keyword: "小金小金", sensitivity: "low" }) });
  assert.strictEqual(W.getState(), "starting", "不匹配 ready 对齐完成前不得提前进入 standby (F3)");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "启动中", "对齐中胶囊必须显示启动中 (F3/F6)");
  const syncFrames = wsMismatch.sent
    .filter(x => typeof x === "string")
    .map(x => JSON.parse(x))
    .filter(x => x.type === "config");
  assert(
    syncFrames.some(x => x.keyword === "旺财旺财" && x.sensitivity === "mid" && x.epoch === 1),
    "前端收到与配置不一致的 ready 帧必须立即下发 config 自愈对齐"
  );
  wsMismatch.onmessage({ data: JSON.stringify({ type: "config_ok", keyword: "小金小金", sensitivity: "low", epoch: 0 }) });
  assert.strictEqual(W.getState(), "starting", "不匹配的旧 config_ok 不得放行待命 (F3)");
  wsMismatch.onmessage({ data: JSON.stringify({ type: "config_ok", keyword: "旺财旺财", sensitivity: "mid", epoch: 1 }) });
  assert.strictEqual(W.getState(), "standby", "匹配目标的 config_ok 到达后应进入 standby (F3)");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "待命中", "对齐后 standby 应显示待命中");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), true, "真正待命中应亮绿点");

  // F2: 验证对齐后首帧 PCM 从 0 起算，end_sample=640 精准映射到对齐后的本地帧而非握手前的 preReadyFrame
  const post1 = new Int16Array(640).fill(222);
  const post2 = new Int16Array(640).fill(333);
  W._feedTestPcm(post1.buffer, 0.2); // local 640..1280, kws 0..640
  W._feedTestPcm(post2.buffer, 0.3); // local 1280..1920, kws 640..1280
  wsMismatch.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: 1 }) });
  const mappedPost = W._getCapturedFramesSinceWake();
  assert.strictEqual(mappedPost.length, 1, "end_sample=640 必须精准切分出 post2 (F2)");
  assert.strictEqual(mappedPost[0].localStart, 1280, "不得因握手前 PCM 造成 end_sample 漂移 (F2)");

  // F3 重配失败覆盖：对齐期间收到 error 应退回 off
  W._resetForTest();
  await W.start();
  await new Promise(r => setTimeout(r, 20));
  const wsAlignErr = sockets[sockets.length - 1];
  wsAlignErr.onmessage({ data: JSON.stringify({ type: "ready", keyword: "小金小金", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "starting");
  wsAlignErr.onmessage({ data: JSON.stringify({ type: "error", message: "词表不支持" }) });
  assert.strictEqual(W.getState(), "off", "重配失败收到 error 必须退回 off (F3)");

  // F6: 转写中与处理中状态胶囊文案与颜色
  W._resetForTest();
  await W.init({ autoStart: false });
  await W.start();
  await new Promise(r => setTimeout(r, 20));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  let releaseDispatch12o = null;
  window.DeskAI.sendVoiceCommand = (_t, _c, opts) => { releaseDispatch12o = () => opts.onTurnDone && opts.onTurnDone({ ok: true, hasModal: true }); };
  const pTr = W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" });
  assert.strictEqual(W.getState(), "transcribing");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "转写中", "转写阶段应显示转写中 (F6)");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), false, "转写阶段不得亮绿点 (F6)");
  pending12oTranscribe();
  await pTr;
  await new Promise(r => setTimeout(r, 15));
  assert.strictEqual(W.getState(), "dispatching");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "处理中", "分发处理阶段应显示处理中 (F6)");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), false, "处理阶段不得亮绿点 (F6)");
  releaseDispatch12o();

  // F4 + F5: 初始 18081 未就绪(kwsStatus.ready=false) + 首次 PUT 403 CSRF 重试成功 -> 一次点击保存即拉起收音
  W._resetForTest();
  mockKwsReady = false;
  failFirstPut403 = true;
  putAttempt = 0;
  await W.init({ autoStart: false });
  assert.strictEqual(W.getState(), "off");
  const sockBeforeSave = sockets.length;
  byId["ai-wake-word"].value = "旺财旺财";
  byId["ai-wake-save"].dispatch("click");
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(putAttempt, 2, "403 后应自动刷新 CSRF 并完成第二次 PUT (F4)");
  assert(sockets.length > sockBeforeSave, "403 重试成功且旧 kwsStatus.ready=false 时点击保存仍应尝试拉起收音 (F4/F5)");
  const wsAfterSave = sockets[sockets.length - 1];
  wsAfterSave.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(byId["ai-wake-status-txt"].textContent, "待命中", "18081 恢复建连 ready 后应显示待命中 (F5)");
  assert.strictEqual(byId["ai-wake-stpill"].classList.contains("is-ready"), true);

  // 13) 灵敏度修复回归：同音/半词前缀剥离防误剥 + 词尾余音不吞「我在」应答 + 聆听窗内二次呼唤立即应答重听
  assert.strictEqual(W.stripLeadingWakePhrase("汪财汪财，看看英伟达", "旺财旺财"), "看看英伟达");
  assert.strictEqual(W.stripLeadingWakePhrase("旺才旺才 打开特斯拉", "旺财旺财"), "打开特斯拉");
  assert.strictEqual(W.stripLeadingWakePhrase("旺财，查下苹果", "旺财旺财"), "查下苹果");
  assert.strictEqual(W.stripLeadingWakePhrase("旺财科技的股价是多少", "旺财旺财"), "旺财科技的股价是多少");
  assert.strictEqual(W.stripLeadingWakePhrase("小金，看看持仓", "小金小金"), "看看持仓");
  assert.strictEqual(W.stripLeadingWakePhrase("万科今天怎么样", "旺财旺财"), "万科今天怎么样");
  assert.strictEqual(W.stripLeadingWakePhrase("理财收益多少", "旺财旺财"), "理财收益多少");
  assert.strictEqual(W.stripLeadingWakePhrase("小金融股怎么看", "小金小金"), "小金融股怎么看");

  // 用例 A：end_sample 与 wake 到达时刻之间残留词尾余音(rms=0.12)，wake 到达后 350ms 为静音(rms=0.002) -> 必须播应答而非误判连说
  W._resetForTest();
  mockKwsReady = true;
  failFirstPut403 = false;
  let lastTranscribeWavBytes = 0;
  let nextWakeAsrText = "汪财汪财";
  window.fetch = (url, opts) => {
    const u = String(url);
    if (u.includes("wake-config")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({
          ok: true,
          loopback_ok: true,
          config: { keyword: "旺财旺财", pinyin: "w àng c ái w àng c ái", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: true },
          kws_status: { ok: true, ready: true },
        }),
      });
    }
    if (u.includes("wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_sens_1" }) });
    }
    if (u.includes("/api/ai/tts")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: (k) => (String(k).toLowerCase() === "content-type" ? "audio/wav" : "") },
        blob: () => Promise.resolve(new Blob([new Uint8Array(64)], { type: "audio/wav" })),
      });
    }
    if (u.includes("local-transcribe")) {
      const fd = opts && opts.body;
      const pair = fd && Array.isArray(fd.fields) ? fd.fields.find(p => p[0] === "file") : null;
      const f = pair ? pair[1] : null;
      lastTranscribeWavBytes = f && f.size ? f.size : 0;
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: nextWakeAsrText }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: false });
  await W.start();
  const wsSens = sockets[sockets.length - 1];
  const wkSens = worklets[worklets.length - 1];
  wsSens.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  const repliesBeforeTail = replyPlayedCount;
  // 送 2 帧唤醒词(0..1280) + 1 帧词尾韵母余音(1280..1920, rms=0.12)，随后 wake 到达(end_sample=1280)
  wkSens.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkSens.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkSens.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.12 } });
  wsSens.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  // wake 到达后送静音帧(1920..2560, rms=0.002)
  wkSens.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(5).buffer, rms: 0.002 } });
  await new Promise(r => setTimeout(r, 420));
  assert(replyPlayedCount > repliesBeforeTail, "词尾余音在 wake 到达前、到达后静音时必须播放唤醒应答，绝不能误判连说吞掉应答");
  assert.strictEqual(W.getState(), "listening", "播放完唤醒应答后应进入干净 listening");

  // 用例 B：在 listening 窗内用户再次喊出同音唤醒词「汪财汪财」，必须立即应答并重新进入 listening，绝不静默退回 standby
  await new Promise(r => setTimeout(r, 220));
  const repliesBeforeRewake = replyPlayedCount;
  wkSens.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(900).buffer, rms: 0.22 } });
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 80));
  assert(lastTranscribeWavBytes > 44, "应已将监听窗录音送交转写");
  assert(replyPlayedCount > repliesBeforeRewake, "聆听窗内二次喊唤醒词必须立即播放应答");
  assert.strictEqual(W.getState(), "listening", "二次喊唤醒词应答后必须留在 listening 等待指令，绝不可退回 standby");

  // 用例 C (F1)：追问窗内单说「旺财」重听后，必须保留 wasFollowup=true 限制，绝不能借半词绕过交易/Live 拦截
  W._resetForTest();
  await W.init({ autoStart: false });
  await W.start();
  const wsFu = sockets[sockets.length - 1];
  const wkFu = worklets[worklets.length - 1];
  wsFu.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  let fuDispatches = 0;
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => {
    fuDispatches += 1;
    if (opts && opts.onTurnDone) opts.onTurnDone({ ok: true, hasModal: false });
  };
  // 先完成一次只读指令进入 followup
  nextWakeAsrText = "看看持仓";
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(700).buffer, rms: 0.25 } });
  wsFu.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(700).buffer, rms: 0.25 } });
  await new Promise(r => setTimeout(r, 400));
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 120));
  assert.strictEqual(W.getState(), "followup", "只读指令完成后应进入追问窗");
  // 追问窗开口说「旺财」触发二次应答重听
  nextWakeAsrText = "旺财";
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(800).buffer, rms: 0.2 } });
  assert.strictEqual(W.getState(), "listening");
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 80));
  assert.strictEqual(W.getState(), "listening", "追问窗单说旺财应重开聆听窗");
  // 重听后立即说交易指令，必须仍被追问门禁拦截，绝不派发 sendVoiceCommand
  const fuDispatchesBeforeTrade = fuDispatches;
  nextWakeAsrText = "买入100股英伟达";
  await new Promise(r => setTimeout(r, 220));
  wkFu.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(800).buffer, rms: 0.2 } });
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 80));
  assert.strictEqual(fuDispatches, fuDispatchesBeforeTrade, "追问窗经旺财重听后交易语句必须继续被拦截 (F1)");

  // 用例 D (F2)：延迟到达的 wake（切点后已有 >=4 帧完整连说指令，到达后静音）应保留帧直入 listening 送转写
  W._resetForTest();
  await W.init({ autoStart: false });
  await W.start();
  const wsDelay = sockets[sockets.length - 1];
  const wkDelay = worklets[worklets.length - 1];
  wsDelay.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  const repliesBeforeDelay = replyPlayedCount;
  wkDelay.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkDelay.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  // 切点 1280 后已连续说出 4 帧短指令（160ms）才收到 wake
  for (let k = 0; k < 4; k++) {
    wkDelay.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(750).buffer, rms: 0.22 } });
  }
  wsDelay.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  wkDelay.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(2).buffer, rms: 0.001 } });
  await new Promise(r => setTimeout(r, 400));
  assert.strictEqual(replyPlayedCount, repliesBeforeDelay, "延迟到达的 wake 若切点后已有完整短指令应跳过应答保留帧 (F2)");
  assert.strictEqual(W.getState(), "listening");

  // 用例 E (F2)：跨越 wake 到达时刻的衰减短余音（0.16 -> 0.05 -> 静音）仍应判定为余音并正常播放应答
  W._resetForTest();
  await W.init({ autoStart: false });
  await W.start();
  const wsCross = sockets[sockets.length - 1];
  const wkCross = worklets[worklets.length - 1];
  wsCross.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  const repliesBeforeCross = replyPlayedCount;
  wkCross.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkCross.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkCross.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(450).buffer, rms: 0.16 } });
  wsCross.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  wkCross.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(150).buffer, rms: 0.05 } });
  wkCross.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(3).buffer, rms: 0.001 } });
  await new Promise(r => setTimeout(r, 420));
  assert(replyPlayedCount > repliesBeforeCross, "跨越到达时刻的衰减词尾短余音必须播放唤醒应答 (F2)");
  assert.strictEqual(W.getState(), "listening");

  // 用例 F：mode="live" 完整循环（停顿唤醒播提示音 + 握手期首句缓冲 + 连说免提示音 + 冷却防回声与静音回退待命）
  W._resetForTest();
  mockProv = "auto";
  let liveStartCountF = 0;
  let liveOnF = false;
  window.DeskAI.startGeminiLive = () => { liveStartCountF += 1; liveOnF = true; };
  window.DeskAI.isLiveOn = () => liveOnF;
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "旺财旺财", pinyin: "w àng c ái w àng c ái", mode: "live", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: true, cloud_direct_audio: true, auto_start: true, live_idle_timeout_sec: 90 },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_live_loop" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: false });
  assert.strictEqual(W.getConfig().mode, "live");
  assert.strictEqual(W.getConfig().live_idle_timeout_sec, 90);
  await W.start();
  const wsLoop = sockets[sockets.length - 1];
  const wkLoop = worklets[worklets.length - 1];
  const trLoop = tracks[tracks.length - 1];
  wsLoop.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  // 喊「旺财旺财」并紧跟 4 帧连说语音 -> 直接交接 Live，且把连说帧暂存到 preBuffer
  wkLoop.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkLoop.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  for (let k = 0; k < 4; k++) {
    wkLoop.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(780 + k).buffer, rms: 0.24 } });
  }
  wsLoop.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  assert.strictEqual(liveStartCountF, 1, "live 模式命中唤醒词必须立即拉起 Gemini Live");
  assert.strictEqual(W.getState(), "live_handoff");
  assert.strictEqual(wsLoop.readyState, 3, "交接期间必须先释放 18081 唤醒 WS 配额");
  // 握手期间再录 2 帧首句语音
  wkLoop.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(810).buffer, rms: 0.26 } });
  wkLoop.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(820).buffer, rms: 0.25 } });
  const preBufs = W.consumeLivePreBuffer();
  assert(preBufs.length >= 4, "consumeLivePreBuffer 必须返回握手期有效首句 PCM 帧: " + preBufs.length);
  assert.strictEqual(trLoop.stopped, true, "consumeLivePreBuffer 必须同步释放本地麦克风防双麦抢占");
  // 模拟静音超时带冷却回切旺财待命
  liveOnF = false;
  assert.strictEqual(W.resumeFromLive({ switchToWake: true, cooldownMs: 80, reason: "idle" }), true);
  assert.strictEqual(W.getState(), "off", "冷却期内不得提前抢占麦克风");
  await new Promise(r => setTimeout(r, 120));
  const wsAfterIdle = sockets[sockets.length - 1];
  const wkAfterIdle = worklets[worklets.length - 1];
  wsAfterIdle.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby", "冷却结束后必须恢复待命监听");
  assert.strictEqual(W.isPetMode(), true, "静音超时挂断后必须自动缩回旺财悬浮球");
  assert(byId["ai-wake-pet-txt"].textContent.includes("旺财待命中"), "静音超时气泡必须提示旺财待命中");
  // 冷却回声窗内向 standby 喂音频帧不得透传给 18081 KWS
  const sentBeforeEcho = wsAfterIdle.sent.length;
  wkAfterIdle.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(900).buffer, rms: 0.3 } });
  assert.strictEqual(wsAfterIdle.sent.length, sentBeforeEcho, "退出提示音回声保护窗内严禁向 18081 透传音频帧");

  // 用例 G (F2 + F6 回归)：无预存语音时，唤醒后保留的 Worklet 仍能跨 sessionGen 采集握手期首句样本；且 5s 安全定时器仅停麦不清空已录快照
  W._resetForTest();
  window.__DESK_WAKE_PRE_SAFETY_MS = 320;
  liveOnF = false;
  await W.init({ autoStart: false });
  await W.start();
  const wsG = sockets[sockets.length - 1];
  const wkG = worklets[worklets.length - 1];
  const trG = tracks[tracks.length - 1];
  wsG.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  // 仅送 2 帧唤醒词（无预存连说语音）
  wkG.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkG.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wsG.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 1280, epoch: 0 }) });
  assert.strictEqual(W.getState(), "live_handoff");
  // 等待 220ms 唤醒提示音静音窗过去，再经由原 Worklet 注入 3 帧编号样本 [101, 102, 103]
  await new Promise(r => setTimeout(r, 240));
  wkG.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(101).buffer, rms: 0.22 } });
  wkG.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(102).buffer, rms: 0.23 } });
  wkG.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(103).buffer, rms: 0.24 } });
  // 等待安全定时器到期（模拟握手耗时超过 5s，第 6s 才 ready）
  await new Promise(r => setTimeout(r, 140));
  assert.strictEqual(trG.stopped, true, "安全定时器到期必须释放硬件麦克风 (F6)");
  const preSnapG = W.consumeLivePreBuffer();
  const sampleValsG = preSnapG.map(b => new Int16Array(b)[0]);
  assert.strictEqual(JSON.stringify(sampleValsG), "[101,102,103]", "安全定时器释放麦克风后仍须完整保留握手期首句编号样本 (F2+F6): " + JSON.stringify(sampleValsG));
  delete window.__DESK_WAKE_PRE_SAFETY_MS;

  // 用例 H：三层分流、闪断/换麦自愈、悬停 ✦ 一键 Live、手动挂断冷切回 Standby 与 wsConfigAligning 保留缩略回归
  assert.strictEqual(W.isOpenLivePhrase("聊聊"), true, "自然短口令「聊聊」应直入 Live");
  assert.strictEqual(W.isOpenLivePhrase("进入实时模式"), true);
  assert.strictEqual(W.isOpenLivePhrase("开启 Live"), true);
  assert.strictEqual(W.isOpenLivePhrase("别聊聊"), false, "否定句严禁触发 Live");
  assert.strictEqual(W.isOpenLivePhrase("不要开启 Live"), false);
  assert.strictEqual(W.stripLeadingWakePhrase("晓今晓今 看看英伟达", "小金小金"), "看看英伟达", "小金同音前导必须正确剥离");

  // H1) 首帧打开默认待命时未等异步结束即提前点亮右下角底座；且 wsConfigAligning 期间不得吞掉 petAutoMinimizeNext
  W._resetForTest();
  let liveH2Count = 0;
  let liveH2On = false;
  window.DeskAI.startGeminiLive = () => { liveH2Count += 1; liveH2On = true; };
  window.DeskAI.isLiveOn = () => liveH2On;
  byId["ai-mask"].hidden = true;
  let delayedTicketResolve = null;
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { keyword: "小金小金", pinyin: "x iǎo j īn x iǎo j īn", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: false, auto_start: true },
          kws_status: { ready: true, model: "kws-3.3M", error: "" },
        }),
      });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      return new Promise(res => { delayedTicketResolve = () => res({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_align_1" }) }); });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  const initAlignPromise = W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.isPetMode(), true, "首屏配置拉回后在通道未就绪前应先展示右下角底座");
  delayedTicketResolve();
  await initAlignPromise;
  await new Promise(r => setTimeout(r, 20));
  const wsAlign = sockets[sockets.length - 1];
  // 先发不一致的 ready 触发 wsConfigAligning，再等待 config_ok 完成对齐
  wsAlign.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "starting");
  wsAlign.onmessage({ data: JSON.stringify({ type: "config_ok", keyword: "小金小金", sensitivity: "mid", epoch: 1 }) });
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.isPetMode(), true, "wsConfigAligning 对齐完成后仍须正确缩回右下角小图标");

  // H2) 点击悬停 ✦ (#ai-wake-pet-live) 直入 Live + 手动挂断 cooldown 期先展球再恢复 standby
  petCollapsedCalls = [];
  window.fetch = (url) => {
    if (String(url).includes("/api/ai/wake-ticket")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_h2_" + sockets.length }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  byId["ai-wake-pet-live"].dispatch("click");
  assert.strictEqual(liveH2Count, 1, "点击悬停 ✦ 按钮必须立即拉起 Live");
  assert.strictEqual(W.getState(), "live_handoff");
  liveH2On = false;
  byId["ai-mask"].hidden = true;
  assert.strictEqual(W.resumeFromLive({ manualHangup: true, cooldownMs: 50 }), true, "手动挂断必须触发回切待命");
  assert.strictEqual(W.getState(), "off", "冷却期内不得提前抢占麦克风");
  assert.strictEqual(W.isPetMode(), true, "挂断瞬间必须立即缩回右下角图标避免真空消失");
  assert(petCollapsedCalls.some(x => x.collapsed === true), "手动挂断必须立刻收起面板");
  await new Promise(r => setTimeout(r, 80));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "小金小金", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby", "冷却结束后必须恢复 standby");
  assert.strictEqual(W.isPetMode(), true);

  // H3) 中途 WS 闪断与换麦 onended 自动退避重连，连续失败 3 次仍保留休眠图标绝不消失
  window.__DESK_WAKE_RECONNECT_MS = [15, 15, 15];
  const sockBeforeDrop = sockets.length;
  sockets[sockets.length - 1].onclose({ code: 1006 });
  assert.strictEqual(W.isPetMode(), true, "中途 WS 闪断期间小图标绝不可消失");
  assert(byId["ai-wake-pet"].classList.contains("is-reconnecting"), "闪断期间应挂 is-reconnecting 状态类");
  await new Promise(r => setTimeout(r, 40));
  assert(sockets.length > sockBeforeDrop, "中途 WS 闪断必须自动重连");
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "小金小金", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby", "闪断重连 ready 后必须自动恢复 standby");
  assert(!byId["ai-wake-pet"].classList.contains("is-reconnecting"), "恢复后应清除重连态");

  // 触发轨道结束 (换耳机) 后连续 3 次握手失败 -> 必须退回休眠小图标而非隐藏消失
  const trDrop = tracks[tracks.length - 1];
  trDrop.onended();
  await new Promise(r => setTimeout(r, 35));
  sockets[sockets.length - 1].onclose({ code: 1006 });
  await new Promise(r => setTimeout(r, 35));
  sockets[sockets.length - 1].onclose({ code: 1006 });
  await new Promise(r => setTimeout(r, 35));
  sockets[sockets.length - 1].onclose({ code: 1006 });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), true, "重连耗尽后必须保留可点击恢复的休眠图标，绝不消失");
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"));
  delete window.__DESK_WAKE_RECONNECT_MS;

  // H4 (F2+F3+F4+F5+F7 专项回归)：
  // 1) 服务端返回 mode:"live" 时，autoStart 启动保留 mode:"live" 不再强制降级为 smart；随后切换 smart 继续验证 F3+F5 与口令「聊聊」
  W._resetForTest();
  byId["ai-mask"].hidden = true;
  let putSmartCalls = 0;
  let h4Dispatches = [];
  let h4ClearProbeCalls = 0;
  window.DeskAI.getActiveProvider = () => "auto";
  window.DeskAI.clearVoiceProbe = () => { h4ClearProbeCalls += 1; };
  window.DeskAI.sendVoiceCommand = (text, ctx, opts) => {
    h4Dispatches.push({ text, ctx, opts });
    if (text.includes("不足")) {
      if (opts && opts.onTurnDone) opts.onTurnDone({ ok: true, needClarify: true, probeId: "prb_h4_1", missingSlots: ["qty"], reply: "请补充股数" });
    } else if (opts && opts.onTurnDone) {
      opts.onTurnDone({ ok: true, hasModal: false, reply: "已处理" });
    }
  };
  window.fetch = (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) {
      if (init && init.method === "PUT") {
        putSmartCalls += 1;
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: JSON.parse(init.body || "{}") }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { keyword: "旺财旺财", mode: "live", sensitivity: "mid", reply_enabled: true, followup_enabled: true, followup_sec: 8, allow_cloud_escalate: true, cloud_direct_audio: true, auto_start: true }, kws_status: { ready: true, model: "kws-3.3M", error: "" } }) });
    }
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_h4_" + sockets.length }) });
    if (u.includes("local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: nextWakeAsrText }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 35));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(putSmartCalls, 0, "autoStart 启动时不得把 mode=live 强行改回 smart");
  assert.strictEqual(W.getConfig().mode, "live");
  assert.strictEqual(W.getState(), "standby");
  await W.saveConfig({ mode: "smart" });
  assert.strictEqual(W.getConfig().mode, "smart");
  const h4Live0 = liveH2Count;
  // 2) F3+F5: 进入补槽追问态 (activeProbeId="prb_h4_1") 后遭遇服务端先发可恢复 18081 error 再 close -> 自动重连并清空旧 probe 状态
  nextWakeAsrText = "买入苹果不足";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 25));
  assert.strictEqual(W.getState(), "followup");
  assert.strictEqual(W.getActiveProbeId(), "prb_h4_1");
  window.__DESK_WAKE_RECONNECT_MS = [15, 15, 15];
  const sBeforeF3 = sockets.length;
  const clrBeforeF5 = h4ClearProbeCalls;
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "error", message: "本机语音唤醒引擎未启动或不可用（127.0.0.1:18081）" }) });
  if (sockets[sockets.length - 1].onclose) sockets[sockets.length - 1].onclose({ code: 1000 });
  assert.strictEqual(W.isPetMode(), true, "F3: 可恢复 18081 error 后不得丢失悬浮球");
  assert(byId["ai-wake-pet"].classList.contains("is-reconnecting"), "F3: 应立即切入重连态");
  assert(h4ClearProbeCalls > clrBeforeF5 && W.getActiveProbeId() === "", "F5: 闪断重连必须清空跨轮残留 probe 状态");
  await new Promise(r => setTimeout(r, 40));
  assert(sockets.length > sBeforeF3, "F3: error+close 必须拉起自动重连");
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby");
  // 重连后新独立复杂指令不携带旧 probeId 且允许正常升云
  nextWakeAsrText = "帮我深度分析英伟达财报";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 20));
  const lastH4 = h4Dispatches[h4Dispatches.length - 1];
  assert.strictEqual(lastH4.opts.probeId, "", "F5: 重连后新指令不得携带旧 probeId");
  assert.strictEqual(lastH4.opts.allowCloudEscalate, true, "F2+F5: 复杂指令在智能分流下必须允许升云");
  // F2: 说「聊聊」直入 Live
  nextWakeAsrText = "聊聊";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(liveH2Count, h4Live0 + 1, "F2: 说「聊聊」应直入 Live");
  liveH2On = false;
  assert.strictEqual(W.resumeFromLive({ manualHangup: true, cooldownMs: 25 }), true);
  await new Promise(r => setTimeout(r, 50));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby");

  // 3) F4: 连续 3 轮 WS ready 先到、随后 getUserMedia 失败 -> 不得提前清零重连预算，3 轮耗尽必须停进 dormant
  const origGumF4 = window.navigator.mediaDevices.getUserMedia;
  let gumFailCount = 0;
  window.navigator.mediaDevices.getUserMedia = () => {
    gumFailCount += 1;
    const wsCur = sockets[sockets.length - 1];
    if (wsCur && typeof wsCur.onmessage === "function") {
      wsCur.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
    }
    return Promise.reject(new Error("Mic unavailable"));
  };
  sockets[sockets.length - 1].onclose({ code: 1006 });
  await new Promise(r => setTimeout(r, 120));
  assert.strictEqual(gumFailCount, 3, "F4: ready 先到而采集失败时只能有限重试 3 轮不得死循环: " + gumFailCount);
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.isPetMode(), true);
  assert(byId["ai-wake-pet"].classList.contains("is-dormant"));
  window.navigator.mediaDevices.getUserMedia = origGumF4;
  delete window.__DESK_WAKE_RECONNECT_MS;

  // 4) F7: auto_start=false 且未手动关闭 (state==="off") 时直接交接/挂断 Live 必须恢复 Standby
  W._resetForTest();
  window.fetch = (url) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { keyword: "旺财旺财", mode: "smart", sensitivity: "mid", auto_start: false }, kws_status: { ready: true, model: "kws-3.3M", error: "" } }) });
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_f7_" + sockets.length }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "off");
  assert.strictEqual(W.canAutoResume(), true, "F7: auto_start=false 未手动停止时应允许 Live 挂断自恢复");
  assert.strictEqual(W.handoffToGeminiLive({ fromWakeHit: false }), true);
  liveH2On = false;
  assert.strictEqual(W.resumeFromLive({ manualHangup: true, cooldownMs: 25 }), true, "F7: 从 off 直接进 Live 后挂断必须触发恢复");
  await new Promise(r => setTimeout(r, 50));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby", "F7: 手动挂断冷却后必须进入 standby");
  assert.strictEqual(W.isPetMode(), true);

  W.stop();
  console.log("WAKE_VM_OK");
  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script, str(wake_js)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "WAKE_VM_OK" in proc.stdout

    # 额外验证 ai-chat.js 的 sendVoiceCommand 在 signal.aborted / isStale() 为真时丢弃迟到响应（B-F8）
    chat_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const chatSrc = fs.readFileSync(process.argv[1], "utf8");
const regSrc = fs.readFileSync(process.argv[2], "utf8");
const combinedUiSrc = chatSrc + "\n" + regSrc;
assert(chatSrc.includes("read_only: readOnly"), "ai-chat.js 必须透传 read_only 给 local-dispatch (B-F1)");
assert(chatSrc.includes("signal: o.signal || undefined"), "ai-chat.js 必须把 AbortSignal 传给 local-dispatch fetch (B-F8)");
assert(chatSrc.includes("if (stale()) { abortCleanup(); return; }"), "ai-chat.js 在处理响应与应用 UI 动作前必须校验 stale() (B-F8)");
assert(chatSrc.includes("!o.requireBackendEscalate"), "ai-chat.js 唤醒网络异常分支必须禁止静默升云 (F2)");
assert(chatSrc.includes("context: reqCtx"), "ai-chat.js 升云派发必须沿用冻结上下文 reqCtx (F5)");
assert(chatSrc.includes("context: opts.context || currentContext()"), "ai-chat.js 流式请求体必须优先使用冻结上下文 opts.context (F5)");
assert(chatSrc.includes('pushEsc("ai-dock"'), "ai-chat.js setPetCollapsed 展开副驾时必须重新注册 ai-dock Esc (F7)");
assert(chatSrc.includes("isLiveGoodbyeTranscript"), "ai-chat.js 必须导出 Live 告别口令判定函数");
assert(chatSrc.includes("switchToWake: true"), "ai-chat.js 说拜拜挂断时必须传 switchToWake: true 切回旺财");
assert(combinedUiSrc.includes("act.ai_panel"), "ai-chat.js/ai-ui-registry.js applyUiAction 必须支持 ai_panel 面板控制");
assert(combinedUiSrc.includes("act.chart_period"), "ai-chat.js/ai-ui-registry.js applyUiAction 必须支持 chart_period 周期切换");
assert(chatSrc.includes("sess.byePending"), "ai-chat.js 必须用 sess.byePending 防 bot_transcript 清空导致拜拜挂断失效 (F4)");
assert(chatSrc.includes('res.local_only_tts ? "local-fast" : "auto"'), "ai-chat.js 本地查价自动朗读必须强制 local-fast 禁发云端 TTS (F2)");
assert(combinedUiSrc.includes("collapse_sidebar") && combinedUiSrc.includes("expand_sidebar"), "ai-chat.js/ai-ui-registry.js 必须支持定向收起/展开侧边栏 (F9)");
assert(!chatSrc.includes('localStorage.getItem("desk.aiOpen") === "1"'), "initDockVisibility 禁止根据残留 desk.aiOpen 强行展大面板");
assert(chatSrc.includes("manualHangup: !!(opts && opts.manualHangup)"), "stopGeminiLive 必须透传 manualHangup 给 resumeFromLive");
assert(chatSrc.includes("escalatedFromPet = true"), "静音态升云必须标记 escalatedFromPet 以支持收起回待命");
const tplHtmlCheck = fs.readFileSync(process.argv[3], "utf8");
const wakeUiSrcCheck = fs.readFileSync(process.argv[4], "utf8");
const menuHtmlSlice = tplHtmlCheck.split('id="ai-model-menu"')[1] ? tplHtmlCheck.split('id="ai-model-menu"')[1].split("</div>")[0] : "";
assert(menuHtmlSlice.includes('data-ai-prov="local-fast"') && menuHtmlSlice.includes('hidden><b>纯本地</b>'), "纯本地应保留节点并默认隐藏");
assert(menuHtmlSlice.includes('data-ai-prov="codex"') && menuHtmlSlice.includes('hidden><b>Codex</b>'), "Codex 应默认隐藏仅作后台自动兜底");
assert(menuHtmlSlice.includes('data-ai-prov="gemini-4-hydrogen"') && menuHtmlSlice.includes('hidden><b>Gemini 4 Hydrogen</b>'), "Hydrogen 应默认隐藏由智能路由统一调度");
assert(wakeUiSrcCheck.includes('id="ai-wake-pet-live"') && wakeUiSrcCheck.includes('id="ai-wake-mode-seg"'), "ai-wake-ui 必须挂载悬浮 ✦ 按钮并保留兼容 DOM ID");
assert(wakeUiSrcCheck.includes('<div class="ai-wake-row">') && !wakeUiSrcCheck.includes('<div class="ai-wake-row" hidden>'), "ai-wake-ui 必须开放唤醒后 Live/智能指令切换行");
assert(chatSrc.includes("reqLiveTicket(true)") && chatSrc.includes("refreshCsrfToken"), "startGeminiLive 请求 /api/ai/live-ticket 遇 403 必须自动刷新 CSRF 重试");
// 验证真实带 hidden 模型按钮时，旧 codex/gemini-4-hydrogen 归位至 auto，但 local-fast 隐私选择绝不静默升级 (F1)
for (const legacyProv of ["codex", "gemini-4-hydrogen"]) {
  const migLs = { "desk.aiProvider": legacyProv, "desk.aiProvDefaultV2": "1", "desk.aiOpen": "1" };
  const hiddenBtn = { hidden: true };
  const migMask = { hidden: true, classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, getAttribute: () => "floating" };
  const migEls = {
    "ai-mask": migMask,
    "ai-drawer": { _aiBound: false, addEventListener() {}, querySelectorAll: () => [] },
    "ai-model-menu": { hidden: true, querySelector: (sel) => (sel.includes(legacyProv) ? hiddenBtn : null), querySelectorAll: () => [] },
    "ai-model-main": { textContent: "" },
    "ai-model-sub": { textContent: "" },
  };
  const migCtx = {
    window: null,
    localStorage: { getItem: k => migLs[k] || null, setItem: (k, v) => { migLs[k] = String(v); } },
    document: { readyState: "complete", getElementById: id => migEls[id] || null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {} },
    DeskCore: { pushEsc() {}, popEsc() {} },
    addEventListener() {},
  };
  migCtx.window = migCtx;
  vm.createContext(migCtx);
  vm.runInContext(chatSrc, migCtx);
  assert.strictEqual(migCtx.DeskAI.getActiveProvider(), "auto", legacyProv + " 隐藏后应自动迁移回 auto");
  assert.strictEqual(migMask.hidden, true, "残留 desk.aiOpen=1 在初始化时不得强展面板");
  assert.strictEqual(migLs["desk.aiOpen"], "0", "初始化收起态应清零残留 desk.aiOpen");
}
// F1 回归：旧 local-fast 用户必须完整保留纯本地权限、显示纯本地且复杂指令零云端请求
const lfLs = { "desk.aiProvider": "local-fast", "desk.aiProvDefaultV2": "1" };
const lfFetchCalls = [];
const lfOptBtn = { hidden: true, getAttribute: () => "local-fast", classList: { toggle() {} } };
const lfEls = {
  "ai-mask": { hidden: true, classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, getAttribute: () => "floating" },
  "ai-drawer": { _aiBound: false, addEventListener() {}, querySelectorAll: () => [] },
  "ai-model-menu": { hidden: true, querySelector: (sel) => (sel.includes("local-fast") ? lfOptBtn : null), querySelectorAll: () => [lfOptBtn] },
  "ai-model-main": { textContent: "" },
  "ai-model-sub": { textContent: "" },
  "ai-log": { children: [], appendChild() {}, querySelector: () => null, scrollTop: 0, scrollHeight: 0 },
};
const lfCtx = {
  window: null,
  location: { hash: "#positions" },
  localStorage: { getItem: k => lfLs[k] || null, setItem: (k, v) => { lfLs[k] = String(v); } },
  document: { readyState: "complete", getElementById: id => lfEls[id] || null, querySelector: () => null, querySelectorAll: () => [], createElement: () => ({ className: "", innerHTML: "", hidden: false, style: {}, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, querySelector: () => ({ hidden: false, textContent: "", innerHTML: "", setAttribute() {}, appendChild() {} }), appendChild() {} }), addEventListener() {} },
  DeskCore: { pushEsc() {}, popEsc() {}, esc: s => String(s || "") },
  fetch: (url, init) => { lfFetchCalls.push({ url: String(url), body: init && init.body ? JSON.parse(init.body) : {} }); return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: false, status: "rejected", message: "仅限本地规则" }) }); },
  addEventListener() {},
};
lfCtx.window = lfCtx;
vm.createContext(lfCtx);
vm.runInContext(chatSrc, lfCtx);
assert.strictEqual(lfCtx.DeskAI.getActiveProvider(), "local-fast", "F1: 严禁静默覆盖历史 local-fast 隐私选择");
assert.strictEqual(lfLs["desk.aiProvider"], "local-fast");
assert.strictEqual(lfOptBtn.hidden, false, "F1: 已处纯本地模式时须保持纯本地菜单项可见以便明确撤回或知情");
lfCtx.DeskAI.sendPrompt("帮我深度分析英伟达财报");

// F7 回归：ai-chat.js 点击 #ai-live-btn 在 Wake state=off 且 canAutoResume()=true 时走统一交接
let f7DrawerClick = null;
let f7HandoffCalled = 0;
const f7Els = {
  "ai-mask": { hidden: false, classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, getAttribute: () => "floating" },
  "ai-drawer": { _aiBound: false, addEventListener(t, fn) { if (t === "click") f7DrawerClick = fn; }, querySelectorAll: () => [] },
  "ai-model-menu": { hidden: true, querySelector: () => null, querySelectorAll: () => [] },
  "ai-model-main": { textContent: "" },
  "ai-model-sub": { textContent: "" },
};
const f7Ctx = {
  window: null,
  localStorage: { getItem: () => null, setItem() {} },
  document: { readyState: "complete", getElementById: id => f7Els[id] || null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {} },
  DeskCore: { pushEsc() {}, popEsc() {} },
  DeskAIWake: { isActive: () => false, canAutoResume: () => true, handoffToGeminiLive: () => { f7HandoffCalled += 1; return true; }, onPanelOpened() {} },
  addEventListener() {},
};
f7Ctx.window = f7Ctx;
vm.createContext(f7Ctx);
vm.runInContext(chatSrc, f7Ctx);
f7DrawerClick({ target: { closest: (sel) => (sel === "#ai-live-btn" ? {} : null) } });
assert.strictEqual(f7HandoffCalled, 1, "F7: state=off 且 canAutoResume=true 时点击 #ai-live-btn 必须走 handoffToGeminiLive");

// F6 回归：local_llm.ready=true 时 refreshStatusMenu 后菜单仍严格保持 2 个可见项（智能路由 + Carbon）
const histSrcCheck = fs.readFileSync(process.argv[5], "utf8");
const menuOptsF6 = [
  { prov: "auto", hidden: false },
  { prov: "gemini-4-hydrogen", hidden: true },
  { prov: "gemini-4-carbon", hidden: false },
  { prov: "codex", hidden: true },
  { prov: "local-fast", hidden: true },
  { prov: "local-llm", hidden: true },
].map(o => ({
  hidden: o.hidden,
  getAttribute: (k) => (k === "data-ai-prov" ? o.prov : null),
  querySelector: () => ({ firstChild: null, querySelector: () => null, insertBefore() {} }),
}));
const histCtx = {
  window: null,
  document: {
    getElementById: (id) => (id === "ai-model-menu" ? { querySelectorAll: () => menuOptsF6 } : null),
    createElement: () => ({ className: "" }),
  },
  fetch: () => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({
      gemini_ready: true, gemini_live_ready: true, codex_found: true, auth_present: true,
      local_stt: { ready: true }, local_intent: { ready: true }, local_llm: { ready: true },
    }),
  }),
};
histCtx.window = histCtx;
vm.createContext(histCtx);
vm.runInContext(histSrcCheck, histCtx);
(async () => {
  histCtx.DeskAIHistory.refreshStatusMenu();
  await new Promise(r => setTimeout(r, 25));
  assert(lfFetchCalls.some(c => c.url.includes("local-dispatch") && c.body.allow_cloud_escalate === false), "F1: 旧 local-fast 用户复杂指令必须传 allow_cloud_escalate=false");
  assert(!lfFetchCalls.some(c => c.url.includes("/api/ai/stream")), "F1: 旧 local-fast 用户绝不能发起任何云端流请求");
  const visibleOptsF6 = menuOptsF6.filter(o => !o.hidden).map(o => o.getAttribute("data-ai-prov"));
  assert.strictEqual(JSON.stringify(visibleOptsF6), JSON.stringify(["auto", "gemini-4-carbon"]), "F6: local_llm.ready=true 时模型菜单仍仅展示 2 项");
  console.log("CHAT_GUARD_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc2 = subprocess.run([
        node, "-e", chat_script, str(chat_js), str(STATIC / "ai-ui-registry.js"),
        str(WEB / "templates" / "dashboard.html"), str(STATIC / "ai-wake-ui.js"), str(STATIC / "ai-history.js"),
    ], capture_output=True, text=True)
    assert proc2.returncode == 0, (proc2.stdout or "") + (proc2.stderr or "")
    assert "CHAT_GUARD_OK" in proc2.stdout

    # F1 回归：local-fast 模式下仅有远程语音(localService===false)时绝不调用 speechSynthesis.speak
    # 同时验证 F3（ai-history.js 离线 local-llm 即使带 on 也必须隐藏）与 F4（ai-wake.js 离线错误不得泄露 18081/本地路径）
    hist_src = (STATIC / "ai-history.js").read_text(encoding="utf-8")
    assert 'if (p === "local-llm") {\n            opts[i].hidden = true;' in hist_src, "F6: 精简模型菜单下 local-llm 必须始终保持隐藏"
    wake_src = (STATIC / "ai-wake-ui.js").read_text(encoding="utf-8") + "\n" + (STATIC / "ai-wake.js").read_text(encoding="utf-8")
    assert 'footMsg.textContent = "本机语音服务未启动"' in wake_src and 'footMsg.textContent = "本机语音凭证未就绪"' in wake_src, "唤醒页脚必须脱敏映射端口与文件路径错误 (F4)"
    tts_js = STATIC / "ai-tts.js"
    tts_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8");
let speakCalls = 0;
let doneCalls = 0;
const sandbox = {
  window: null,
  document: { querySelector: () => null, addEventListener() {} },
  SpeechSynthesisUtterance: function (t) { this.text = t; },
  speechSynthesis: {
    getVoices: () => [{ name: "Google 普通话（中国大陆）", lang: "zh-CN", localService: false }],
    speak: () => { speakCalls += 1; },
    cancel() {},
  },
  setTimeout, clearTimeout,
};
sandbox.window = sandbox;
vm.runInNewContext(src, sandbox);
sandbox.DeskAITts.speak("AAPL 最新参考价 190 美元", { provider: "local-fast", onDone: () => { doneCalls += 1; } });
assert.strictEqual(speakCalls, 0, "local-fast 仅有远程语音时绝不得调用 speechSynthesis.speak (F1)");
assert.strictEqual(doneCalls, 1, "无本地语音时必须正常触发 onDone 结束朗读 (F1)");
console.log("TTS_LOCAL_ONLY_OK");
"""
    proc3 = subprocess.run([node, "-e", tts_script, str(tts_js)], capture_output=True, text=True)
    assert proc3.returncode == 0, (proc3.stdout or "") + (proc3.stderr or "")
    assert "TTS_LOCAL_ONLY_OK" in proc3.stdout


def test_pr2_playchime_close_bc_reclaim_watchdog_and_cloud_abort_node_vm():
    """PR-2 回归：playChime 临时 AudioContext 回收、BroadcastChannel 抢占清 avoidTimer + 接管重连、15s 活跃续期与 AbortSignal 云端取消。"""
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const staticDir = process.argv[1];

// ── T1: playChime 在无共享 AudioContext 时必须自动 close() 临时上下文 ──
let tempCtxClosed = 0;
const oscList = [];
function FakeTempAudioContext() {
  this.currentTime = 0;
  this.state = "running";
  this.destination = {};
  this.createOscillator = () => {
    const o = { type: "", frequency: { value: 0, setValueAtTime() {} }, connect() {}, start() {}, stop() {}, onended: null };
    oscList.push(o);
    return o;
  };
  this.createGain = () => ({
    gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} },
    connect() {},
  });
  this.close = () => { tempCtxClosed += 1; return Promise.resolve(); };
}
const s1 = { window: null, AudioContext: FakeTempAudioContext, setTimeout: (fn) => { return 1; }, clearTimeout() {} };
s1.window = s1;
vm.createContext(s1);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), s1);
s1.DeskAIWakeAudio.playChime("wake", null);
assert(oscList.length >= 2, "wake chime 应创建 2 个 oscillator");
oscList[oscList.length - 1].onended();
assert.strictEqual(tempCtxClosed, 1, "临时 AudioContext 必须在最后一个 oscillator 结束后 close() 1 次");

// ── T2 + T3a: BroadcastChannel 抢占清 avoidTimer + 单击/resumeFromLive 接管 + 15s 云端活跃续期 ──
let nowMs = 100000;
let nextTid = 1;
const timers = new Map();
function fakeSetTimeout(fn, ms) {
  const id = nextTid++;
  timers.set(id, { fn, at: nowMs + Math.max(0, ms || 0), interval: null });
  return id;
}
function fakeSetInterval(fn, ms) {
  const id = nextTid++;
  timers.set(id, { fn, at: nowMs + Math.max(1, ms || 1), interval: Math.max(1, ms || 1) });
  return id;
}
function fakeClearTimer(id) { timers.delete(id); }
function advanceTime(deltaMs) {
  const target = nowMs + deltaMs;
  while (true) {
    let pickId = null, pick = null;
    for (const [id, t] of timers.entries()) {
      if (t.at <= target && (!pick || t.at < pick.at)) { pickId = id; pick = t; }
    }
    if (!pick) break;
    nowMs = pick.at;
    if (pick.interval != null) pick.at = nowMs + pick.interval;
    else timers.delete(pickId);
    pick.fn();
  }
  nowMs = target;
}

const elMap = {};
function makeEl(id) {
  const listeners = {};
  const cls = new Set();
  const el = {
    id: id || "", hidden: false, disabled: false, value: "", textContent: "", innerHTML: "", style: {},
    classList: {
      add: (...c) => c.forEach(x => cls.add(x)),
      remove: (...c) => c.forEach(x => cls.delete(x)),
      toggle: (c, on) => { const n = on == null ? !cls.has(c) : !!on; if (n) cls.add(c); else cls.delete(c); return n; },
      contains: c => cls.has(c),
    },
    setAttribute() {}, getAttribute() { return ""; },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    click() { (listeners.click || []).forEach(fn => fn({ stopPropagation() {}, preventDefault() {} })); },
    querySelector() { return null; }, querySelectorAll() { return []; }, appendChild() {},
  };
  if (id) elMap[id] = el;
  return el;
}
["ai-wake-toggle", "ai-wake-pill", "ai-wake-label", "ai-wake-menu", "ai-wake-pop", "ai-wake-word",
 "ai-wake-bar", "ai-wake-bar-text", "ai-wake-bar-cd", "ai-wake-bar-act", "ai-composer-shell",
 "ai-wake-wave", "ai-mask", "ai-wake-pet", "ai-wake-pet-orb", "ai-wake-pet-bub", "ai-wake-pet-txt", "ai-wake-pet-cd"
].forEach(makeEl);
elMap["ai-mask"].hidden = false;

const bcSent = [];
let bcInstance = null;
class FakeBC {
  constructor() { bcInstance = this; this.onmessage = null; }
  postMessage(m) { bcSent.push(m); }
}
const sockets = [];
class FakeWS {
  constructor(url) { this.url = url; this.readyState = 1; this.sent = []; sockets.push(this); }
  send(d) { this.sent.push(d); }
  close() { this.readyState = 3; }
}
let aiBusy = false;
let capturedSignal = null;
let ticketCount = 0;

const win = {
  Date: { now: () => nowMs },
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:" },
  isSecureContext: true,
  BroadcastChannel: FakeBC,
  WebSocket: FakeWS,
  AudioWorkletNode: function () { this.port = { onmessage: null }; this.connect = () => {}; this.disconnect = () => {}; },
  AudioContext: function () {
    this.state = "running"; this.sampleRate = 16000; this.currentTime = 0; this.destination = {};
    this.audioWorklet = { addModule: () => Promise.resolve() };
    this.createMediaStreamSource = () => ({ connect() {}, disconnect() {} });
    this.createScriptProcessor = () => ({ connect() {}, disconnect() {}, onaudioprocess: null });
    this.createOscillator = () => ({ type: "", frequency: { value: 0, setValueAtTime() {} }, connect() {}, start() {}, stop() {} });
    this.createGain = () => ({ gain: { value: 0, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} });
    this.close = () => Promise.resolve();
  },
  navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {}, onended: null }] }) } },
  localStorage: { getItem: () => null, setItem() {} },
  Blob: class { constructor(p, o) { this.parts = p; this.type = o && o.type; } },
  FormData: class { append() {} },
  AbortController: global.AbortController,
  Int16Array, Uint8Array, ArrayBuffer, DataView, console,
  setTimeout: fakeSetTimeout, clearTimeout: fakeClearTimer,
  setInterval: fakeSetInterval, clearInterval: fakeClearTimer,
  DeskCore: { esc: s => String(s || ""), csrfToken: () => "tok1" },
  DeskAI: {
    currentContext: () => ({ page: "positions", symbol: "" }),
    isBusy: () => aiBusy,
    getActiveProvider: () => "gemini",
    setPetCollapsed() {},
    sendVoiceCommand: (_t, _c, opts) => { capturedSignal = opts.signal; },
  },
  fetch: (url) => {
    if (String(url).includes("/api/ai/wake-config")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, config: { keyword: "旺财旺财", mode: "local", sensitivity: "mid", reply_enabled: false, auto_start: false }, kws_status: { ok: true, ready: true }, loopback_ok: true }) });
    }
    if (String(url).includes("/api/ai/wake-ticket")) {
      ticketCount += 1;
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk_" + ticketCount }) });
    }
    if (String(url).includes("/api/voice-order/local-transcribe")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "帮我深度分析一下英伟达财报" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
  document: {
    readyState: "complete", hidden: false,
    getElementById: (id) => elMap[id] || null,
    querySelector: () => null, querySelectorAll: () => [],
    addEventListener() {}, removeEventListener() {},
  },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-ui.js"), "utf8"), win);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake.js"), "utf8"), win);

(async () => {
  const W = win.DeskAIWake;
  await W.init({ autoStart: false });
  await W.start();
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  assert.strictEqual(W.getState(), "standby");
  const tkBeforeClaim = ticketCount;

  // 异页 claim 抢占：进入 paused + 广播 released + 清理 avoidTimer（推进 2s 不误恢复 standby）
  bcInstance.onmessage({ data: { type: "claim", tabId: "other_tab" } });
  assert.strictEqual(W.getState(), "paused");
  assert(bcSent.some(m => m && m.type === "released"), "抢占后必须广播 released 兼容 B-F7");
  advanceTime(2000);
  assert.strictEqual(W.getState(), "paused", "清理 avoidTimer 后绝不得在无 ws 时自动恢复 standby");

  // 单击 #ai-wake-toggle 应立即接管重连
  const flush = async () => { for (let i = 0; i < 16; i++) await Promise.resolve(); };
  elMap["ai-wake-toggle"].click();
  await flush();
  assert(ticketCount > tkBeforeClaim, "单击 #ai-wake-toggle 必须重新签票重连");
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  assert.strictEqual(W.getState(), "standby");

  // 再次被抢占后，resumeFromLive({switchToWake:true}) 也应重连
  const tkBeforeResume = ticketCount;
  bcInstance.onmessage({ data: { type: "claim", tabId: "other_tab_2" } });
  assert.strictEqual(W.getState(), "paused");
  W.resumeFromLive({ switchToWake: true });
  await flush();
  assert(ticketCount > tkBeforeResume, "resumeFromLive(switchToWake) 在 paused && !ws 时必须重连");
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });

  // T3a: 15s 云端活跃续期 + stop() 触发 AbortSignal
  aiBusy = true;
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setImmediate(r));
  assert.strictEqual(W.getState(), "dispatching");
  assert(capturedSignal && !capturedSignal.aborted, "dispatching 应透传未中断的 AbortSignal");
  advanceTime(20000);
  assert.strictEqual(W.getState(), "dispatching", "DeskAI.isBusy() 为真时跨过 15s 不得误掐断回待命");
  W.stop();
  assert.strictEqual(capturedSignal.aborted, true, "主动 stop() 必须触发 dispatchAbort.abort() 通知云端取消");

  // T3b: ai-chat.js sendVoiceCommand 透传 AbortSignal 到云端 fetch 并回传 cancelled=true
  let cloudFetchAborted = false;
  let chatDoneOutcome = null;
  const chatEls = {};
  ["ai-in", "ai-send", "ai-body", "ai-msg-list", "ai-provider", "ai-mask"].forEach(id => {
    chatEls[id] = {
      id, value: "", hidden: false, disabled: false, textContent: "", innerHTML: "", scrollTop: 0, scrollHeight: 0,
      classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
      addEventListener() {}, setAttribute() {}, querySelector: () => null, querySelectorAll: () => [], appendChild() {},
    };
  });
  chatEls["ai-provider"].value = "gemini";
  const chatWin = {
    location: { hostname: "127.0.0.1", hash: "" },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    AbortController: global.AbortController,
    setTimeout, clearTimeout, console,
    DeskCore: { esc: s => String(s || ""), csrfToken: () => "tok2" },
    document: {
      readyState: "complete",
      getElementById: id => chatEls[id] || null,
      querySelector: () => null, querySelectorAll: () => [],
      createElement: () => ({ className: "", innerHTML: "", textContent: "", appendChild() {}, classList: { add() {}, remove() {} }, querySelector: () => null, querySelectorAll: () => [] }),
      addEventListener() {},
    },
    fetch: (url, init) => {
      if (String(url).includes("/api/voice-order/local-dispatch")) {
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, status: "escalate_cloud" }) });
      }
      if (String(url).includes("/api/ai/stream")) {
        return new Promise((_resolve, reject) => {
          const sig = init && init.signal;
          const onAb = () => { cloudFetchAborted = true; const e = new Error("aborted"); e.name = "AbortError"; reject(e); };
          if (sig && sig.aborted) onAb();
          else if (sig) sig.addEventListener("abort", onAb, { once: true });
        });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
    },
  };
  chatWin.window = chatWin; chatWin.globalThis = chatWin;
  vm.createContext(chatWin);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-chat.js"), "utf8"), chatWin);
  const ctrl = new global.AbortController();
  chatWin.DeskAI.sendVoiceCommand("分析英伟达", { page: "positions", symbol: "" }, {
    allowCloudEscalate: true, requireBackendEscalate: true, signal: ctrl.signal,
    onTurnDone: (o) => { chatDoneOutcome = o; },
  });
  await new Promise(r => setTimeout(r, 25));
  ctrl.abort();
  await new Promise(r => setTimeout(r, 25));
  assert.strictEqual(cloudFetchAborted, true, "外部 AbortSignal 必须真正中断 ai-chat.js 云端 fetch");
  assert(chatDoneOutcome && chatDoneOutcome.cancelled === true, "中断后 onTurnDone 必须回传 cancelled: true");
  console.log("PR2_NODE_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "PR2_NODE_VM_OK" in proc.stdout


def test_pr2_voice_wake_handshake_error_config_recovery(engine, monkeypatch):
    """PR-2 T4 回归：握手阶段上游先返 error 时，浏览器下发 config 必须拉起 awaiting_sync_ready，收到 config_ok 后补发 ready 并解除音频门禁。"""
    from ibkr_engine import voice_wake

    monkeypatch.setattr(voice_wake, "local_stt_config", lambda: {"base_url": "http://127.0.0.1:18081", "model": "m", "api_key": "k"})

    class _ErrThenRecoverUpstreamWs:
        def __init__(self):
            self._q: asyncio.Queue[str | None] = asyncio.Queue()
            self.received_bytes: list[bytes] = []
            self._q.put_nowait(json.dumps({"type": "error", "message": "init kw failed"}))

        async def send(self, data):
            if isinstance(data, bytes):
                self.received_bytes.append(data)
                return
            ev = json.loads(data)
            if ev.get("type") == "config":
                self._q.put_nowait(json.dumps({
                    "type": "config_ok",
                    "keyword": ev.get("keyword", "旺财旺财"),
                    "sensitivity": ev.get("sensitivity", "mid"),
                    "epoch": ev.get("epoch"),
                    "pinyin": "w àng c ái w àng c ái",
                }))

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            await self.close()
            return False

        async def close(self, code: int = 1000, reason: str = ""):
            self._q.put_nowait(None)

        def __aiter__(self):
            return self

        async def __anext__(self):
            item = await self._q.get()
            if item is None:
                raise StopAsyncIteration
            return item

    up = _ErrThenRecoverUpstreamWs()

    async def _fake_connect(url: str, **kwargs):
        return up

    monkeypatch.setattr(voice_wake.websockets, "connect", _fake_connect)
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    tk = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk}", headers={"Origin": "http://testserver"}) as ws:
        ev1 = ws.receive_json()
        assert ev1["type"] == "error" and ev1["message"] == "init kw failed"
        ws.send_json({"type": "config", "keyword": "旺财旺财", "sensitivity": "mid", "epoch": 1})
        ev2 = ws.receive_json()
        assert ev2["type"] == "ready"
        assert ev2["keyword"] == "旺财旺财"
        assert ev2["epoch"] == 1
        ws.send_bytes(b"\x01\x02" * 320)
        ws.send_json({"type": "config", "keyword": "旺财旺财", "sensitivity": "high", "epoch": 2})
        ev3 = ws.receive_json()
        assert ev3["type"] == "config_ok"
    assert len(up.received_bytes) >= 1, "补发 ready 后必须解除音频转发门禁"


def test_pr2_local_stt_wangcai_kws_variants_pure_python():
    """PR-2 T5 回归：CI 常跑纯 Python 测试，不依赖本地模型/pypinyin 验证「旺财旺财」KWS 音素变体生成。"""
    stt_script = Path(__file__).resolve().parents[1] / "scripts" / "local_stt_server.py"
    spec = importlib.util.spec_from_file_location("local_stt_server_pr2_pure", str(stt_script))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    syls = [
        ("w", "àng", ["w", "àng"]),
        ("c", "ái", ["c", "ái"]),
        ("w", "àng", ["w", "àng"]),
        ("c", "ái", ["c", "ái"]),
    ]
    tokens_set = {"w", "àng", "āng", "áng", "ǎng", "àn", "c", "ch", "ái", "āi", "ǎi", "ài"}
    lines = mod._build_kws_variant_lines("旺财旺财", syls, 1.80, 0.18, tokens_set)
    assert len(lines) >= 5, f"旺财旺财应生成标准序列 + 声调/鼻音/平翘舌变体，实际 {lines}"
    assert lines[0].startswith("w àng c ái w àng c ái :1.80 #0.18 @旺财旺财")
    assert all(line.endswith("@旺财旺财") for line in lines)
    joined = "\n".join(lines)
    assert "w áng c ái" in joined or "w ǎng c ái" in joined, "应包含声调偏移变体"
    assert "w àn c ái" in joined, "应包含前后鼻音互换变体 (àng -> àn)"
    assert "ch ái" in joined, "应包含平翘舌互换变体 (c -> ch)"


def test_pr2_review_round1_f1_to_f7_regressions(engine, monkeypatch):
    """PR-2 Round 1 F1-F7 专项回归：403 刷新失败恢复待命、独立 AbortController 不误杀并发请求、抢占清 probeId、双页并发 claim 唯一胜出、交错 config A/B 握手自愈、playChime 同步异常回收、reply 超时后忽略迟到 reject。"""
    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.argv[1];

// ── F6: playChime 创建临时 AudioContext 后若 createOscillator 同步抛错，仍必须 close() 1 次 ──
let f6Closed = 0;
const s6 = {
  window: null,
  AudioContext: function () {
    this.state = "running"; this.currentTime = 0; this.destination = {};
    this.createOscillator = () => { throw new Error("osc_boom"); };
    this.close = () => { f6Closed += 1; return Promise.resolve(); };
  },
  setTimeout, clearTimeout,
};
s6.window = s6;
vm.createContext(s6);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), s6);
s6.DeskAIWakeAudio.playChime("wake", null);
assert.strictEqual(f6Closed, 1, "F6: 临时 AudioContext 同步异常分支必须回收 1 次");

// ── F7: ADR-0027 零静音轻耳标音 createReplyPlayer 不请求 /api/ai/tts、不调用 setMuteUntil 丢帧且立即回调 onDone ──
let f7ChimeOsc = 0;
let f7DoneCount = 0;
let f7MuteCalls = 0;
let f7FetchCalls = 0;
const s7 = {
  window: null,
  AudioContext: function () {
    this.state = "running"; this.currentTime = 0; this.destination = {};
    this.createOscillator = () => { f7ChimeOsc += 1; return { type: "", frequency: { setValueAtTime() {} }, connect() {}, start() {}, stop() {} }; };
    this.createGain = () => ({ gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} });
    this.close = () => Promise.resolve();
  },
  fetch: () => { f7FetchCalls += 1; return Promise.resolve({ ok: true }); },
  setTimeout, clearTimeout,
};
s7.window = s7;
vm.createContext(s7);
vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), s7);
const rp = s7.DeskAIWakeAudio.createReplyPlayer({
  isReplyEnabled: () => true, getCsrf: () => "t", refreshCsrf: () => Promise.resolve("t"),
  getAudioCtx: () => null, setMuteUntil() { f7MuteCalls += 1; }, echoGuardMs: 180,
});

(async () => {
  await rp.prewarm(false);
  rp.play(() => { f7DoneCount += 1; });
  assert.strictEqual(f7FetchCalls, 0, "F7: 轻耳标音绝不发 /api/ai/tts 请求");
  assert.strictEqual(f7MuteCalls, 0, "F7: 轻耳标音绝不静音麦克风丢帧");
  assert.strictEqual(f7ChimeOsc, 2, "F7: 必须播放双音正弦轻耳标音");
  assert.strictEqual(f7DoneCount, 1, "F7: onDone 仅允许执行 1 次");

  // ── F1: uploadLocalTranscribe 403 且 refreshCsrf 返回空时必须 reject（不得解析为 null 卡死 transcribing） ──
  const s1 = {
    window: null,
    FormData: class { append() {} },
    AbortController: global.AbortController,
    fetch: () => Promise.resolve({ ok: false, status: 403, json: () => Promise.resolve({ ok: false }) }),
  };
  s1.window = s1;
  vm.createContext(s1);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), s1);
  let f1Rejected = false;
  try {
    await s1.DeskAIWakeAudio.uploadLocalTranscribe(new Blob([]), {
      isCancelled: () => false, getCsrf: () => "old", refreshCsrf: () => Promise.resolve(""),
    });
  } catch (e) {
    f1Rejected = /csrf_refresh_failed/.test(String(e && e.message));
  }
  assert.strictEqual(f1Rejected, true, "F1: 403 后 refreshCsrf 返回空必须 reject 交由 catch 恢复待命");

  // ── F3 + F4: 抢占清理 probeId + 双标签页并发 claim 确定性唯一胜出 ──
  function makeTab(idSeed, sharedBus) {
    const elMap = {};
    ["ai-wake-toggle", "ai-wake-pill", "ai-wake-label", "ai-wake-menu", "ai-wake-pop", "ai-wake-word",
     "ai-wake-bar", "ai-wake-bar-text", "ai-wake-bar-cd", "ai-wake-bar-act", "ai-composer-shell",
     "ai-wake-wave", "ai-mask", "ai-wake-pet", "ai-wake-pet-orb", "ai-wake-pet-bub", "ai-wake-pet-txt", "ai-wake-pet-cd"
    ].forEach(id => {
      const cls = new Set();
      elMap[id] = {
        id, hidden: false, disabled: false, value: "", textContent: "", innerHTML: "", style: {},
        classList: { add: (...c) => c.forEach(x => cls.add(x)), remove: (...c) => c.forEach(x => cls.delete(x)), toggle: (c, on) => { const n = on == null ? !cls.has(c) : !!on; if (n) cls.add(c); else cls.delete(c); return n; }, contains: c => cls.has(c) },
        setAttribute() {}, getAttribute() { return ""; }, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], appendChild() {},
      };
    });
    const socks = [];
    const seenProbeIds = [];
    const tabWin = {
      Math: Object.assign(Object.create(Math), { random: () => idSeed }),
      Date: { now: () => 500000 },
      location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:" },
      isSecureContext: true,
      BroadcastChannel: class {
        constructor() { this.onmessage = null; sharedBus.push(this); }
        postMessage(m) { sharedBus.lastMsgs.push({ from: this, data: m }); }
      },
      WebSocket: class { constructor() { this.readyState = 1; socks.push(this); } send() {} close() { this.readyState = 3; } },
      AudioWorkletNode: function () { this.port = { onmessage: null }; this.connect = () => {}; this.disconnect = () => {}; },
      AudioContext: function () {
        this.state = "running"; this.sampleRate = 16000; this.currentTime = 0; this.destination = {};
        this.audioWorklet = { addModule: () => Promise.resolve() };
        this.createMediaStreamSource = () => ({ connect() {}, disconnect() {} });
        this.createGain = () => ({ gain: { value: 0, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} });
        this.createOscillator = () => ({ type: "", frequency: { setValueAtTime() {} }, connect() {}, start() {}, stop() {} });
        this.close = () => Promise.resolve();
      },
      navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {}, onended: null }] }) } },
      localStorage: { getItem: () => null, setItem() {} },
      Blob: class { constructor(p, o) { this.parts = p; this.type = o && o.type; } },
      FormData: class { append() {} },
      AbortController: global.AbortController,
      Int16Array, Uint8Array, ArrayBuffer, DataView, console,
      setTimeout, clearTimeout, setInterval, clearInterval,
      DeskCore: { esc: s => String(s || ""), csrfToken: () => "t" },
      DeskAI: {
        currentContext: () => ({ page: "positions", symbol: "" }),
        isBusy: () => false, getActiveProvider: () => "local-fast", setPetCollapsed() {},
        sendVoiceCommand: (_t, _c, o) => {
          seenProbeIds.push(o.probeId || "");
          if (seenProbeIds.length === 1) o.onTurnDone({ ok: true, needClarify: true, probeId: "vp_stale_1", missingSlots: ["qty"], reply: "多少股？" });
          else o.onTurnDone({ ok: true, reply: "ok" });
        },
      },
      fetch: (url) => {
        if (String(url).includes("/api/ai/wake-config")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, config: { keyword: "旺财旺财", mode: "local", sensitivity: "mid", reply_enabled: false, auto_start: false }, kws_status: { ok: true, ready: true }, loopback_ok: true }) });
        if (String(url).includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk" }) });
        if (String(url).includes("/api/voice-order/local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "买入苹果" }) });
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
      },
      document: { readyState: "complete", hidden: false, getElementById: id => elMap[id] || null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, removeEventListener() {} },
    };
    tabWin.window = tabWin; tabWin.globalThis = tabWin;
    vm.createContext(tabWin);
    vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), tabWin);
    vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-ui.js"), "utf8"), tabWin);
    vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake.js"), "utf8"), tabWin);
    return { win: tabWin, socks, seenProbeIds };
  }
  const bus = []; bus.lastMsgs = [];
  const tA = makeTab(0.111111, bus);
  const tB = makeTab(0.888888, bus);
  await tA.win.DeskAIWake.init({ autoStart: false });
  await tB.win.DeskAIWake.init({ autoStart: false });
  // 并发同时启动并广播同时间戳 claim，再交叉投递
  const pA = tA.win.DeskAIWake.start();
  const pB = tB.win.DeskAIWake.start();
  await Promise.all([pA, pB]);
  tA.socks[tA.socks.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  tB.socks[tB.socks.length - 1].onmessage({ data: JSON.stringify({ type: "ready" }) });
  const claims = bus.lastMsgs.filter(m => m.data && m.data.type === "claim");
  assert.strictEqual(claims.length, 2, "F4: 双页并发启动应各发出 1 条 claim");
  for (const c of claims) {
    for (const ch of bus) { if (ch !== c.from && ch.onmessage) ch.onmessage({ data: c.data }); }
  }
  const activeStates = [tA.win.DeskAIWake.getState(), tB.win.DeskAIWake.getState()];
  assert.strictEqual(activeStates.filter(s => s === "standby").length, 1, "F4: 并发交叉 claim 后必须有且仅有一个活动监听页");
  assert.strictEqual(activeStates.filter(s => s === "paused").length, 1, "F4: 并发交叉 claim 后仅败方进入 paused");

  // F3: 胜方进入追问态产生 probeId 后被更高时间戳 claim 抢占，再切回重新发问时 probeId 必须为空
  const winner = tA.win.DeskAIWake.getState() === "standby" ? tA : tB;
  await winner.win.DeskAIWake._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(winner.win.DeskAIWake.getActiveProbeId(), "vp_stale_1");
  const winCh = winner === tA ? bus[0] : bus[1];
  winCh.onmessage({ data: { type: "claim", tabId: "tab_zzz", ts: 999999 } });
  assert.strictEqual(winner.win.DeskAIWake.getActiveProbeId(), "", "F3: 抢占释放后必须清空 activeProbeId");
  winner.win.DeskAIWake.stop();

  // ── F2: ai-chat.js 轮次 A 完成后发起新请求 B，再 abort A 的 signal 绝不得中断 B ──
  let reqAborted = [false, false];
  let fetchIdx = 0;
  const chatEls = {};
  ["ai-in", "ai-send", "ai-body", "ai-msg-list", "ai-provider", "ai-mask"].forEach(id => {
    chatEls[id] = {
      id, value: "", hidden: false, disabled: false, textContent: "", innerHTML: "", scrollTop: 0, scrollHeight: 0,
      classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
      addEventListener() {}, setAttribute() {}, querySelector: () => null, querySelectorAll: () => [], appendChild() {},
    };
  });
  chatEls["ai-provider"].value = "gemini";
  const chatWin = {
    location: { hostname: "127.0.0.1", hash: "" },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    AbortController: global.AbortController,
    TextDecoder: global.TextDecoder,
    setTimeout, clearTimeout, console,
    DeskCore: { esc: s => String(s || ""), csrfToken: () => "tok" },
    DeskAITts: { isAutoEnabled: () => true, speak: (_t, _o) => {} },
    document: {
      readyState: "complete",
      getElementById: id => chatEls[id] || null,
      querySelector: () => null, querySelectorAll: () => [],
      createElement: () => ({ className: "", innerHTML: "", textContent: "", appendChild() {}, classList: { add() {}, remove() {} }, querySelector: () => null, querySelectorAll: () => [] }),
      addEventListener() {},
    },
    fetch: (url, init) => {
      if (String(url).includes("/api/voice-order/local-dispatch")) {
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, status: "escalate_cloud" }) });
      }
      if (String(url).includes("/api/ai/stream")) {
        const myIdx = fetchIdx++;
        if (init && init.signal) init.signal.addEventListener("abort", () => { reqAborted[myIdx] = true; }, { once: true });
        if (myIdx === 0) {
          let readOnce = false;
          return Promise.resolve({
            ok: true, status: 200,
            body: { getReader: () => ({ read: () => readOnce ? Promise.resolve({ done: true }) : (readOnce = true, Promise.resolve({ done: false, value: Buffer.from('data: {"type":"message","text":"A回答"}\n\n') })) }) },
          });
        }
        return new Promise(() => {});
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
    },
  };
  chatWin.window = chatWin; chatWin.globalThis = chatWin;
  vm.createContext(chatWin);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-chat.js"), "utf8"), chatWin);
  const ctrlA = new global.AbortController();
  chatWin.DeskAI.sendVoiceCommand("问题A", { page: "positions", symbol: "" }, { allowCloudEscalate: true, requireBackendEscalate: true, signal: ctrlA.signal, onTurnDone() {} });
  await new Promise(r => setTimeout(r, 30));
  chatWin.DeskAI.sendPrompt("问题B", true);
  await new Promise(r => setTimeout(r, 20));
  ctrlA.abort();
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(reqAborted[1], false, "F2: 中止旧语音轮次 A 的 AbortSignal 绝不得误杀新请求 B");
  console.log("PR2_ROUND1_JS_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "PR2_ROUND1_JS_OK" in proc.stdout

    # ── F5: voice_wake.py 握手交错顺序 config(A) -> config(B) -> error(A) -> config_ok(B) 必须补发 ready ──
    from ibkr_engine import voice_wake

    monkeypatch.setattr(voice_wake, "local_stt_config", lambda: {"base_url": "http://127.0.0.1:18081", "model": "m", "api_key": "k"})

    class _InterleavedUpstreamWs:
        def __init__(self):
            self._q: asyncio.Queue[str | None] = asyncio.Queue()
            self.received_bytes: list[bytes] = []
            self._cfgs: list[dict] = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            await self.close()
            return False

        async def send(self, data):
            if isinstance(data, bytes):
                self.received_bytes.append(data)
                return
            ev = json.loads(data)
            if ev.get("type") == "config":
                self._cfgs.append(ev)
                if len(self._cfgs) == 2:
                    self._q.put_nowait(json.dumps({"type": "error", "message": "stale config A failed"}))
                    b = self._cfgs[1]
                    self._q.put_nowait(json.dumps({
                        "type": "config_ok", "keyword": b["keyword"], "sensitivity": b["sensitivity"],
                        "epoch": b.get("epoch"), "pinyin": "w àng c ái w àng c ái",
                    }))

        async def close(self, code: int = 1000, reason: str = ""):
            self._q.put_nowait(None)

        def __aiter__(self):
            return self

        async def __anext__(self):
            item = await self._q.get()
            if item is None:
                raise StopAsyncIteration
            return item

    up = _InterleavedUpstreamWs()

    async def _fake_connect(url: str, **kwargs):
        return up

    monkeypatch.setattr(voice_wake.websockets, "connect", _fake_connect)
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    tk = client.post("/api/ai/wake-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/wake-ws?ticket={tk}", headers={"Origin": "http://testserver"}) as ws:
        ws.send_json({"type": "config", "keyword": "旧词测试", "sensitivity": "low", "epoch": 1})
        ws.send_json({"type": "config", "keyword": "旺财旺财", "sensitivity": "mid", "epoch": 2})
        ev_err = ws.receive_json()
        assert ev_err["type"] == "error"
        ev_ready = ws.receive_json()
        assert ev_ready["type"] == "ready" and ev_ready["epoch"] == 2
        ws.send_bytes(b"\x01\x02" * 320)
        ws.send_json({"type": "config", "keyword": "旺财旺财", "sensitivity": "high", "epoch": 3})
    assert len(up.received_bytes) >= 1, "F5: A 失败不得清除 B 的握手等待态，B 成功后必须补发 ready 并转发音频"


def test_left_nav_ai_summons_wangcai_pet_standby():
    """点击左侧菜单「AI」直接唤出右下角旺财悬浮球进入 standby 待命态；点击旺财球再展开输入框；非本机/无 KWS 时回退 toggleAI。"""
    node = shutil.which("node")
    assert node, "需要 node 环境运行前端交互回归测试"

    js = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.argv[1];

function makeEl(id, tag) {
  const attrs = {};
  const classes = new Set();
  const listeners = {};
  const el = {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    textContent: "",
    innerHTML: "",
    style: {},
    children: [],
    classList: {
      add(...cs) { cs.forEach(c => classes.add(c)); },
      remove(...cs) { cs.forEach(c => classes.delete(c)); },
      toggle(c, f) { if (f === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (f) classes.add(c); else classes.delete(c); },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    removeEventListener(ev, fn) { listeners[ev] = (listeners[ev] || []).filter(f => f !== fn); },
    dispatch(ev, payload) { (listeners[ev] || []).forEach(fn => fn(payload || { target: el, stopPropagation() {}, preventDefault() {} })); },
    appendChild(ch) { el.children.push(ch); return ch; },
    insertBefore(ch) { el.children.unshift(ch); return ch; },
    contains(other) { return other === el || el.children.includes(other); },
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    focus() {},
    getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  return el;
}

function createHarness(hostname) {
  const byId = {};
  const ensure = (id, tag) => { if (!byId[id]) byId[id] = makeEl(id, tag); return byId[id]; };
  [
    "ai-mask", "ai-q", "ai-live-bar", "ai-composer-shell", "ai-wake-pill", "ai-wake-toggle",
    "ai-wake-label", "ai-wake-menu-btn", "ai-wake-pop", "ai-wake-word", "ai-wake-pinyin",
    "ai-wake-reply", "ai-wake-followup", "ai-wake-autostart", "ai-wake-save", "ai-wake-err",
    "ai-wake-copy-cmd", "ai-wake-bar", "ai-wake-bar-text", "ai-wake-bar-cd", "ai-wake-bar-act",
    "ai-wake-wave", "ai-wake-wave-cancel", "ai-wake-wave-send", "ai-wake-pet", "ai-wake-pet-orb",
    "ai-wake-pet-bub", "ai-wake-pet-txt", "ai-wake-pet-cd", "ai-wake-pet-off", "ai-wake-pet-live",
    "ai-wake-pet-min", "ai-wake-followup-exit", "btn-ai",
  ].forEach(id => ensure(id, id.includes("btn") || id.includes("toggle") || id.includes("orb") || id.includes("off") ? "BUTTON" : "DIV"));
  byId["ai-mask"].hidden = true;
  byId["ai-wake-pet"].hidden = true;

  const navAi = makeEl("nav-ai", "BUTTON");
  navAi.setAttribute("data-nav", "ai");

  const sockets = [];
  class FakeWS {
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      this.sent = [];
      sockets.push(this);
    }
    send(d) { this.sent.push(d); }
    close() { this.readyState = 3; }
  }
  class FakeAudioCtx {
    constructor() { this.state = "running"; this.sampleRate = 16000; this.destination = {}; this.audioWorklet = { addModule: () => Promise.resolve() }; }
    resume() { this.state = "running"; return Promise.resolve(); }
    close() { this.state = "closed"; return Promise.resolve(); }
    createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
    createGain() { return { gain: { value: 1 }, connect() {}, disconnect() {} }; }
    createScriptProcessor() { return { connect() {}, disconnect() {}, onaudioprocess: null }; }
  }

  let kwsReadyFlag = true;
  let toggleAiCalls = 0;
  let docListeners = {};
  const win = {
    location: { hostname: hostname || "127.0.0.1", host: (hostname || "127.0.0.1") + ":8787", protocol: "http:", hash: "#positions" },
    isSecureContext: true,
    innerWidth: 1440,
    innerHeight: 900,
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    WebSocket: FakeWS,
    AudioContext: FakeAudioCtx,
    AudioWorkletNode: class { constructor() { this.port = { postMessage() {}, onmessage: null }; } connect() {} disconnect() {} },
    AbortController: global.AbortController,
    Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob,
    setTimeout, clearTimeout, setInterval, clearInterval, console,
    navigator: {
      permissions: { query: () => Promise.resolve({ state: "prompt" }) },
      mediaDevices: {
        getUserMedia: () => Promise.resolve({
          getTracks: () => [{ stop() {}, onended: null }],
          getAudioTracks: () => [{ stop() {}, onended: null }],
        }),
      },
    },
    DeskCore: { esc: s => String(s || ""), csrfToken: () => "tok", pushEsc() {}, popEsc() {}, toast() {} },
    DeskAI: {
      isBusy: () => false,
      isLiveOn: () => false,
      onOpen() { if (win.DeskAIWake && win.DeskAIWake.onPanelOpened) win.DeskAIWake.onPanelOpened(); },
      setPetCollapsed(collapsed) {
        byId["ai-mask"].hidden = !!collapsed;
        navAi.classList.toggle("on", !collapsed);
      },
    },
    fetch: (url) => {
      if (String(url).includes("/api/ai/wake-config")) {
        return Promise.resolve({
          ok: true, status: 200,
          json: () => Promise.resolve({
            ok: true, loopback_ok: true,
            config: { keyword: "旺财旺财", mode: "smart", sensitivity: "mid", auto_start: true },
            kws_status: { ok: true, ready: kwsReadyFlag, model: "kws-3.3M", error: kwsReadyFlag ? "" : "not installed" },
          }),
        });
      }
      if (String(url).includes("/api/ai/wake-ticket")) {
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk_" + sockets.length }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
    },
    addEventListener() {},
    removeEventListener() {},
    document: {
      readyState: "complete",
      hidden: false,
      body: makeEl("body", "BODY"),
      getElementById: id => byId[id] || null,
      querySelector: sel => (sel === '.sidenav .nv[data-nav="ai"]' ? navAi : null),
      querySelectorAll: sel => (sel === ".sidenav .nv" ? [navAi] : []),
      createElement: tag => makeEl("", tag),
      addEventListener(ev, fn) { (docListeners[ev] = docListeners[ev] || []).push(fn); },
      removeEventListener() {},
    },
  };
  win.window = win;
  win.globalThis = win;
  vm.createContext(win);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-audio.js"), "utf8"), win);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake-ui.js"), "utf8"), win);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "ai-wake.js"), "utf8"), win);
  vm.runInContext(fs.readFileSync(path.join(staticDir, "desk-nav.js"), "utf8"), win);

  const navCtx = {
    onTooltipOver() {}, onTooltipDown() {}, hideTip() {}, onDocumentClick() {},
    onCmdInput() {}, onResize() {}, onVisible() {}, syncChrome() {}, hashPage: () => "positions",
    isNarrowViewport: () => false, isFloatingAI: () => true, getNarrowDetailMuted: () => false,
    setNarrowDetailMuted() {}, stockSymbol: () => "", getRows: () => [], fillStockSide() {},
    syncSide() {}, isListHash: () => true, renderDetail() {}, getStockSideHidden: () => false,
    effectiveListSideHidden: () => false, getGridOn: () => false, setGridSideOpen() {},
    toggleAI(force) { toggleAiCalls += 1; win.DeskNav.toggleAI(force, navCtx); },
  };
  win.DeskNav.bindChromeEvents(navCtx);
  return {
    win, byId, navAi, sockets,
    setKwsReady(v) { kwsReadyFlag = !!v; },
    getToggleAiCalls: () => toggleAiCalls,
  };
}

(async () => {
  // 1) 本机 Safari/prompt 权限导致初始停留在休眠 off 态 -> 点击左侧菜单 AI 直接唤出旺财悬浮球并进入 standby（不展开长条输入框）
  const h = createHarness("127.0.0.1");
  await new Promise(r => setTimeout(r, 30));
  const W = h.win.DeskAIWake;
  assert.strictEqual(W.getState(), "off", "初始 prompt 权限应停在休眠 off 态");
  assert.strictEqual(h.byId["ai-mask"].hidden, true);

  h.navAi.dispatch("click");
  assert.strictEqual(h.byId["ai-mask"].hidden, true, "点击左侧 AI 不得展开长条输入框");
  assert.strictEqual(h.byId["ai-wake-pet"].hidden, false, "点击左侧 AI 必须立即展示右下角旺财悬浮球");
  assert.strictEqual(W.isPetMode(), true);
  await new Promise(r => setTimeout(r, 30));
  h.sockets[h.sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "standby", "点击左侧 AI 后旺财必须进入 standby 待命态");
  assert.strictEqual(h.byId["ai-wake-pet"].classList.contains("is-standby"), true);
  assert(h.byId["ai-wake-pet-txt"].textContent.includes("旺财待命中"), "气泡应提示旺财待命中");

  // 2) 点击旺财悬浮球本体 -> 展开长条输入框且保持 standby
  h.byId["ai-wake-pet-orb"].dispatch("click");
  assert.strictEqual(h.byId["ai-mask"].hidden, false, "点击旺财悬浮球应展开长条输入框");
  assert.strictEqual(W.isPetMode(), false);
  assert.strictEqual(W.getState(), "standby", "展开输入框后旺财仍须保持 standby");

  // 3) 截图回归场景：手动关闭唤醒（state=off）且长条输入框处于展开态 -> 再次点左侧菜单 AI 必须收起长条框并唤回旺财 standby 悬浮球
  h.byId["ai-wake-pet-off"].dispatch("click");
  assert.strictEqual(W.getState(), "off");
  h.byId["ai-mask"].hidden = false;
  h.navAi.dispatch("click");
  assert.strictEqual(h.byId["ai-mask"].hidden, true, "已展开输入框时点左侧 AI 必须收起输入框");
  assert.strictEqual(h.byId["ai-wake-pet"].hidden, false);
  await new Promise(r => setTimeout(r, 30));
  h.sockets[h.sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.isPetMode(), true);

  // 4) 远端非回环地址（Tailscale）点击左侧 AI 必须回退至 toggleAI 开关输入框
  const rmt = createHarness("100.64.0.10");
  await new Promise(r => setTimeout(r, 20));
  rmt.navAi.dispatch("click");
  assert.strictEqual(rmt.getToggleAiCalls(), 1, "远端浏览器应回退 toggleAI");
  assert.strictEqual(rmt.byId["ai-mask"].hidden, false, "远端点击左侧 AI 应正常打开输入框");

  // 5) 本机未安装 KWS 模型（kwsStatus.ok && !kwsStatus.ready）应回退 toggleAI 且不误关已开输入框
  const noKws = createHarness("127.0.0.1");
  noKws.setKwsReady(false);
  await noKws.win.DeskAIWake.init();
  noKws.navAi.dispatch("click");
  assert.strictEqual(noKws.getToggleAiCalls(), 1, "未安装 KWS 时应回退 toggleAI");
  assert.strictEqual(noKws.byId["ai-mask"].hidden, false);

  W.stop();
  console.log("LEFT_NAV_AI_STANDBY_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "LEFT_NAV_AI_STANDBY_OK" in proc.stdout


def test_adr0027_oneshot_bubble_and_nonblocking_endpointing():
    """ADR-0027 专项端到端 VM 回归 + 双审 B-F1~F7/C-F1 全量门禁：0ms 轻耳标音零吞字、实时 partial=1 上屏、只读白名单复用、气泡静默上云/SSE报错不吞错、真实 proposal_id 确认卡、历史加载展开与跨代单飞隔离。"""
    chat_src = (STATIC / "ai-chat.js").read_text(encoding="utf-8")
    sp_start = chat_src.index("function sendPrompt(")
    sp_end = chat_src.index("function initDockVisibility(")
    outside_chat = chat_src[:sp_start] + chat_src[sp_end:]
    assert "opts.quietBubble" not in outside_chat, "C-F1/B-F1/B-F4: opts.quietBubble 严禁出现在 sendPrompt 之外作用域"

    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.argv[1];

function makeEl(id, tag) {
  const attrs = {};
  const cls = new Set();
  const listeners = {};
  const el = {
    id: id || "", tagName: (tag || "DIV").toUpperCase(),
    hidden: false, disabled: false, checked: false, value: "",
    textContent: "", innerHTML: "", style: {}, children: [],
    scrollTop: 0, scrollHeight: 0,
    classList: {
      add(...cs) { cs.forEach(c => cls.add(c)); },
      remove(...cs) { cs.forEach(c => cls.delete(c)); },
      toggle(c, f) { if (f === undefined) { if (cls.has(c)) cls.delete(c); else cls.add(c); } else if (f) cls.add(c); else cls.delete(c); },
      contains(c) { return cls.has(c); },
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    removeEventListener(ev, fn) { listeners[ev] = (listeners[ev] || []).filter(f => f !== fn); },
    dispatch(ev, payload) { (listeners[ev] || []).forEach(fn => fn(payload || { target: el, stopPropagation() {}, preventDefault() {} })); },
    appendChild(ch) { el.children.push(ch); return ch; },
    removeChild(ch) { el.children = el.children.filter(x => x !== ch); return ch; },
    insertBefore(ch) { el.children.unshift(ch); return ch; },
    contains(other) { return other === el || el.children.includes(other); },
    closest() { return null; },
    querySelector(sel) {
      if (sel === ".ai-status") return el._st || (el._st = makeEl("", "DIV"));
      if (sel === ".ai-tools") return el._tl || (el._tl = makeEl("", "DIV"));
      if (sel === ".ai-bub") return el._bb || (el._bb = makeEl("", "DIV"));
      if (sel === "[data-ai-speak]") return el._sp || (el._sp = makeEl("", "BUTTON"));
      if (sel === ".ai-cards") return el._cd || (el._cd = makeEl("", "DIV"));
      return null;
    },
    querySelectorAll() { return []; },
    remove() { el.children = []; el._removed = true; },
    focus() {},
    getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  return el;
}

const byId = {};
[
  "ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-live-bar", "ai-composer-shell",
  "ai-model-main", "ai-model-sub", "ai-model-menu", "ai-wake-pill", "ai-wake-toggle", "ai-wake-menu-btn",
  "ai-wake-label", "ai-wake-pop", "ai-wake-word", "ai-wake-pinyin", "ai-wake-reply", "ai-wake-followup",
  "ai-wake-autostart", "ai-wake-save", "ai-wake-err", "ai-wake-copy-cmd", "ai-wake-bar", "ai-wake-bar-text",
  "ai-wake-bar-cd", "ai-wake-bar-act", "ai-wake-wave", "ai-wake-wave-cancel", "ai-wake-wave-send",
  "ai-wake-pet", "ai-wake-pet-orb", "ai-wake-pet-bub", "ai-wake-pet-heard", "ai-wake-pet-txt", "ai-wake-pet-cd",
  "ai-wake-pet-acts", "ai-wake-pet-stop-tts", "ai-wake-pet-expand", "ai-wake-pet-off", "ai-wake-pet-live",
  "ai-wake-pet-min", "ai-wake-followup-exit", "otMask",
].forEach(id => { byId[id] = makeEl(id, "DIV"); });
byId["ai-mask"].hidden = true;
byId["ai-wake-pet"].hidden = true;
byId["ai-live-bar"].setAttribute("data-worklet-url", "/static/ai-live-worklet.js?v=1");

const sockets = [];
const worklets = [];
let chimeStarts = 0;
let ttsPlaying = false;
let ttsStopped = 0;
let liveStarted = 0;
let liveOn = false;
let transcribeReqs = [];
let streamBodyChunks = ['data: {"type":"delta","text":"英伟达受益于数据中心强劲需求，财报超预期。"}\n\n'];
let nextAsrFinal = "英伟达今天为什么上涨";
let nextAsrPartial = "看看英伟达";
let nextDispatchStatus = "escalate_cloud";
let customStreamFactory = null;
let fakeHistoryLoader = null;
let escStack = [];
const docListeners = {};

const win = {
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#positions" },
  isSecureContext: true, innerWidth: 1440, innerHeight: 900,
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  WebSocket: class { constructor(u) { this.url = u; this.readyState = 1; this.sent = []; sockets.push(this); } send(d) { this.sent.push(d); } close() { this.readyState = 3; } },
  AudioContext: class {
    constructor() { this.state = "running"; this.sampleRate = 16000; this.currentTime = 0; this.destination = {}; this.audioWorklet = { addModule: () => Promise.resolve() }; }
    resume() { return Promise.resolve(); }
    close() { return Promise.resolve(); }
    createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
    createGain() { return { gain: { value: 1, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} }; }
    createOscillator() { return { type: "sine", frequency: { setValueAtTime() {} }, connect() {}, start() { chimeStarts += 1; }, stop() {} }; }
  },
  AudioWorkletNode: class { constructor() { this.port = { postMessage() {}, onmessage: null }; worklets.push(this); } connect() {} disconnect() {} },
  AbortController: global.AbortController, TextDecoder: global.TextDecoder,
  Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob, console,
  FormData: class { constructor() { this.fields = []; } append(k, v) { this.fields.push([k, v]); } },
  setTimeout, clearTimeout, setInterval, clearInterval,
  navigator: {
    permissions: { query: () => Promise.resolve({ state: "granted" }) },
    mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {}, onended: null }], getAudioTracks: () => [{ stop() {}, onended: null }] }) },
  },
  DeskCore: {
    esc: s => String(s == null ? "" : s), csrfToken: () => "tok",
    pushEsc(k, fn) { escStack.push({ k, fn }); },
    popEsc(k) { escStack = escStack.filter(x => x.k !== k); },
    toast() {},
  },
  DeskAITts: {
    isPlaying: () => ttsPlaying,
    isAutoEnabled: () => true,
    unlockAudio() {},
    stop() { ttsStopped += 1; ttsPlaying = false; },
    speak(_t, opts) {
      ttsPlaying = true;
      setTimeout(() => { if (ttsPlaying) { ttsPlaying = false; if (opts && opts.onDone) opts.onDone(); } }, 60);
    },
  },
  DeskAIHistory: {
    refreshStatusMenu() {},
    refreshHistoryMenu() {},
    loadSessionMessages(sid, prov, cbOpts) {
      if (cbOpts && cbOpts.onLoaded) cbOpts.onLoaded(sid, prov);
    },
  },
  fetch: (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) {
      if (init && init.method === "PUT") {
        const pCfg = JSON.parse(init.body || "{}");
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: pCfg }) });
      }
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, loopback_ok: true,
          config: { config_version: 4, keyword: "旺财旺财", mode: "live", sensitivity: "mid", reply_enabled: true, followup_enabled: false, followup_sec: 8, allow_cloud_escalate: true, cloud_direct_audio: true, auto_start: true },
          kws_status: { ok: true, ready: true },
        }),
      });
    }
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_adr27" }) });
    if (u.includes("/api/voice-order/local-transcribe")) {
      const isP = u.includes("partial=1");
      transcribeReqs.push({ partial: isP });
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, partial: isP, text: isP ? nextAsrPartial : nextAsrFinal }) });
    }
    if (u.includes("/api/voice-order/local-dispatch")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, status: nextDispatchStatus }) });
    }
    if (u.includes("/api/ai/stream")) {
      if (typeof customStreamFactory === "function") return customStreamFactory();
      let i = 0;
      return Promise.resolve({
        ok: true, status: 200,
        body: { getReader: () => ({ read: () => i < streamBodyChunks.length ? Promise.resolve({ done: false, value: Buffer.from(streamBodyChunks[i++]) }) : Promise.resolve({ done: true }) }) },
      });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
  addEventListener() {}, removeEventListener() {},
  document: {
    readyState: "complete", hidden: false, body: byId["ai-drawer"],
    getElementById: id => byId[id] || null,
    querySelector: () => null, querySelectorAll: () => [],
    createElement: tag => makeEl("", tag),
    addEventListener(ev, fn) { (docListeners[ev] = docListeners[ev] || []).push(fn); },
    removeEventListener(ev, fn) { docListeners[ev] = (docListeners[ev] || []).filter(f => f !== fn); },
    dispatchDoc(ev, payload) { (docListeners[ev] || []).forEach(fn => fn(payload || { target: byId["ai-drawer"], stopPropagation() {}, preventDefault() {} })); },
  },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
["ai-chat.js", "ai-wake-audio.js", "ai-wake-endpoint.js", "ai-wake-ui.js", "ai-wake.js"].forEach(f => {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win);
});

const origStartLive = win.DeskAI.startGeminiLive;
win.DeskAI.startGeminiLive = () => { liveStarted += 1; liveOn = true; };
win.DeskAI.isLiveOn = () => liveOn;

(async () => {
  const W = win.DeskAIWake;
  const EP = win.DeskAIWakeEndpoint;
  const AU = win.DeskAIWakeAudio;

  // 1) 口令验证：「打开即时聊天」「开启连续对话」命中，否定/关闭前缀严格拦截
  assert.strictEqual(AU.isOpenLivePhrase("打开即时聊天"), true);
  assert.strictEqual(AU.isOpenLivePhrase("帮我开启连续对话"), true);
  assert.strictEqual(AU.isOpenLivePhrase("不要打开即时聊天"), false);
  assert.strictEqual(AU.isOpenLivePhrase("关闭即时聊天"), false);

  // 2) 动态断句、耳标防误触阈值与交易禁复用草稿不变量
  assert.strictEqual(EP.isFrameVoiced(0.05, 1000, 1260, 0.022), false, "耳标回采窗内纯音能量不得误触人声");
  assert.strictEqual(EP.isFrameVoiced(0.18, 1000, 1260, 0.022), true, "耳标窗内高声抢话必须穿透收录");
  assert.strictEqual(EP.isDanglingUtterance("苹果限价"), true);
  assert.strictEqual(EP.isDanglingUtterance("帮我买"), true);
  assert.strictEqual(EP.isDanglingUtterance("英伟达今天为什么上涨"), false);
  assert.strictEqual(EP.computeSilenceThresholdMs({ draftText: "苹果限价", draftFresh: true, voicedDurationMs: 600 }), 2200);
  assert.strictEqual(EP.computeSilenceThresholdMs({ draftText: "看看苹果", draftFresh: true, voicedDurationMs: 500 }), 950);
  assert.strictEqual(EP.computeSilenceThresholdMs({ draftText: "看看苹果", draftFresh: false, voicedDurationMs: 500 }), 1400);

  // 2b) 交易指令与补槽态绝不允许跳过完整 WAV 终审转写
  const ep = EP.createTurnController({ AudioMod: AU });
  let snapDraft = "";
  await new Promise(r => {
    ep.maybeTriggerSnapshot({
      turnGen: 1,
      frames: [{ localStart: 0, localEnd: 6400, int16: new Int16Array(6400), rms: 0.2 }],
      speechSeen: true, startAt: Date.now() - 800, now: Date.now(), lastVoicedSample: 1200,
      keyword: "旺财旺财", getCsrf: () => "t", refreshCsrf: () => Promise.resolve("t"),
      isCancelled: () => false, onDraft: d => { snapDraft = d; r(); },
    });
  });
  assert.strictEqual(snapDraft, "看看英伟达");
  assert.strictEqual(ep.canReuseAsFinal({ activeProbeId: "vp_1", turnFirstSample: 0, turnEndSample: 6400, lastVoicedSample: 1200 }), "", "补槽态严禁复用快照");
  assert.strictEqual(ep.canReuseAsFinal({ activeProbeId: "", turnFirstSample: 0, turnEndSample: 6400, lastVoicedSample: 1200 }), "看看英伟达", "纯只读完整短句覆盖尾音后可复用缓存");

  // B-F2: 严格只读白名单校验，任何口语交易/做空/孤立英文单词/调价/认购线索绝不允许跳过完整 WAV 转写
  for (const riskyDraft of ["买入十股苹果", "出掉苹果", "short", "查看 short", "short AAPL", "close", "limit", "order", "NVDA", "调高", "认购苹果", "把苹果加入自选", "英伟达今天为什么上涨"]) {
    nextAsrPartial = riskyDraft;
    const epRisky = EP.createTurnController({ AudioMod: AU });
    await new Promise(r => {
      epRisky.maybeTriggerSnapshot({
        turnGen: 2,
        frames: [{ localStart: 0, localEnd: 6400, int16: new Int16Array(6400), rms: 0.2 }],
        speechSeen: true, startAt: Date.now() - 800, now: Date.now(), lastVoicedSample: 1200,
        keyword: "旺财旺财", getCsrf: () => "t", refreshCsrf: () => Promise.resolve("t"),
        isCancelled: () => false, onDraft: () => r(),
      });
    });
    assert.strictEqual(epRisky.canReuseAsFinal({ activeProbeId: "", turnFirstSample: 0, turnEndSample: 6400, lastVoicedSample: 1200 }), "", "B-F2 高危/非白名单短语严禁复用快照: " + riskyDraft);
  }
  for (const safeTickerDraft of ["看看 NVDA", "NVDA 现价", "打开持仓页"]) {
    nextAsrPartial = safeTickerDraft;
    const epSafe = EP.createTurnController({ AudioMod: AU });
    await new Promise(r => {
      epSafe.maybeTriggerSnapshot({
        turnGen: 3,
        frames: [{ localStart: 0, localEnd: 6400, int16: new Int16Array(6400), rms: 0.2 }],
        speechSeen: true, startAt: Date.now() - 800, now: Date.now(), lastVoicedSample: 1200,
        keyword: "旺财旺财", getCsrf: () => "t", refreshCsrf: () => Promise.resolve("t"),
        isCancelled: () => false, onDraft: () => r(),
      });
    });
    assert.strictEqual(epSafe.canReuseAsFinal({ activeProbeId: "", turnFirstSample: 0, turnEndSample: 6400, lastVoicedSample: 1200 }), safeTickerDraft, "显式修饰只读短语应允许复用快照: " + safeTickerDraft);
  }

  // B-F7: 旧轮延迟快照在新轮 reset()+发起后才 resolve 时，绝不得清除新轮 inFlight/abortCtrl
  let resolveOldSnap = null;
  let resolveNewSnap = null;
  const epRace = EP.createTurnController({
    AudioMod: {
      buildWavBlob: AU.buildWavBlob,
      stripLeadingWakePhrase: AU.stripLeadingWakePhrase,
      isTradeUtteranceBlockedInFollowup: AU.isTradeUtteranceBlockedInFollowup,
      uploadLocalTranscribe: (_blob, o) => new Promise(res => {
        if (!resolveOldSnap) resolveOldSnap = () => res({ ok: true, text: "旧轮文本" });
        else resolveNewSnap = () => res({ ok: true, text: "看看苹果" });
      }),
    },
  });
  let draftRace = [];
  epRace.maybeTriggerSnapshot({
    turnGen: 1, frames: [{ localStart: 0, localEnd: 6400, int16: new Int16Array(6400), rms: 0.2 }],
    speechSeen: true, startAt: Date.now() - 800, now: Date.now(), lastVoicedSample: 1200,
    keyword: "旺财旺财", isCancelled: () => false, onDraft: d => draftRace.push(d),
  });
  epRace.reset();
  const startedNew = epRace.maybeTriggerSnapshot({
    turnGen: 2, frames: [{ localStart: 0, localEnd: 6400, int16: new Int16Array(6400), rms: 0.2 }],
    speechSeen: true, startAt: Date.now() - 800, now: Date.now(), lastVoicedSample: 1200,
    keyword: "旺财旺财", isCancelled: () => false, onDraft: d => draftRace.push(d),
  });
  assert.strictEqual(startedNew, true);
  resolveOldSnap();
  await new Promise(r => setImmediate(r));
  // 若旧轮错清了 inFlight，此处等待间隔后再次触发会违规并发发出第 2 份快照
  const dupStarted = epRace.maybeTriggerSnapshot({
    turnGen: 2, frames: [{ localStart: 0, localEnd: 12800, int16: new Int16Array(6400), rms: 0.2 }],
    speechSeen: true, startAt: Date.now() - 1600, now: Date.now() + 900, lastVoicedSample: 9600,
    keyword: "旺财旺财", isCancelled: () => false, onDraft: d => draftRace.push(d),
  });
  assert.strictEqual(dupStarted, false, "B-F7: 旧轮延迟完成不得破坏新轮 inFlight 单飞锁");
  resolveNewSnap();
  await new Promise(r => setImmediate(r));
  assert.strictEqual(JSON.stringify(draftRace), JSON.stringify(["看看苹果"]), "B-F7: 旧轮迟到草稿不得污染新轮");

  // 3) 气泡态启动后，默认 mode=live（且云端可用）命中唤醒词直接交接 Live；挂断回待命仍保留 mode=live；离线锁 cloud_direct_audio=false 严禁拉起 Live；smart 模式仍走 0ms listening + 耳标抢话
  W._resetForTest();
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 45));
  const ws0 = sockets[sockets.length - 1];
  const wk0 = worklets[worklets.length - 1];
  ws0.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(W.isPetMode(), true);
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.getConfig().mode, "live", "气泡态启动后必须保留 mode=live");
  assert.strictEqual(liveStarted, 0, "气泡态唤醒前绝不可自动启动 Live");

  const cfgFrames0 = ws0.sent.filter(x => typeof x === "string").map(x => JSON.parse(x)).filter(x => x.type === "config");
  const curEp0 = cfgFrames0.length ? Number(cfgFrames0[cfgFrames0.length - 1].epoch) : 0;
  wk0.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  ws0.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEp0 }) });
  assert.strictEqual(liveStarted, 1, "气泡态 mode=live 命中唤醒词必须直接拉起 Gemini Live");
  assert.strictEqual(W.getState(), "live_handoff", "气泡态直接交接 Live 后必须进入 live_handoff");

  // 挂断回退旺财悬浮待命，mode=live 不丢失
  liveOn = false;
  assert.strictEqual(W.resumeFromLive({ switchToWake: true, cooldownMs: 10 }), true);
  await new Promise(r => setTimeout(r, 45));
  const ws0After = sockets[sockets.length - 1];
  const wk0After = worklets[worklets.length - 1];
  ws0After.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 25));
  assert.strictEqual(W.isPetMode(), true, "挂断 Live 后必须回到旺财悬浮球");
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.getConfig().mode, "live", "挂断回退不得丢失 mode=live");

  // 离线隐私保护：cloud_direct_audio=false 时即使 mode=live 也严禁拉起 Live（需等过 resumeFromLive 900ms 冷却窗）
  await W.saveConfig({ cloud_direct_audio: false });
  await new Promise(r => setTimeout(r, 920));
  const cfgFramesOff = ws0After.sent.filter(x => typeof x === "string").map(x => JSON.parse(x)).filter(x => x.type === "config");
  const curEpOff = cfgFramesOff.length ? Number(cfgFramesOff[cfgFramesOff.length - 1].epoch) : 0;
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  ws0After.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEpOff }) });
  assert.strictEqual(liveStarted, 1, "cloud_direct_audio=false 时即使 mode=live 也不得拉起 Live");
  assert.strictEqual(W.getState(), "listening", "离线保护退回本地 0ms listening");

  // 恢复智能指令模式（关闭直传原声以走 local-transcribe + partial=1 + escalate_cloud）验证 ADR-0027 零退化
  byId["ai-wake-wave-cancel"].dispatch("click");
  await W.saveConfig({ mode: "smart", cloud_direct_audio: false });
  const cfgFramesSm = ws0After.sent.filter(x => typeof x === "string").map(x => JSON.parse(x)).filter(x => x.type === "config");
  const curEpSm = cfgFramesSm.length ? Number(cfgFramesSm[cfgFramesSm.length - 1].epoch) : 0;
  chimeStarts = 0;
  await new Promise(r => setTimeout(r, 700));
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  ws0After.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEpSm }) });
  assert.strictEqual(W.getState(), "listening", "smart 模式命中唤醒词必须 0ms 直入 listening");
  assert.strictEqual(liveStarted, 1, "smart 模式不得在 wake_hit 擅自拉起 Live");

  // 等 140ms 触发轻耳标音期间立刻抢话（首帧不得被静音丢弃）
  await new Promise(r => setTimeout(r, 150));
  assert(chimeStarts > 0, "停顿应并发轻耳标音");
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(950).buffer, rms: 0.25 } });
  assert(W.getState() === "listening", "耳标音期间抢话应保留全帧继续聆听");

  // 4) 气泡态静默上云：绝不弹开 #ai-mask，双行气泡展示原话+摘要与 ⏹停播按钮；点停播秒回 standby 且保留气泡摘要
  nextAsrPartial = "英伟达今天";
  nextAsrFinal = "英伟达今天为什么上涨";
  nextDispatchStatus = "escalate_cloud";
  streamBodyChunks = ['data: {"type":"delta","text":"英伟达受益于数据中心强劲需求，财报超预期。"}\n\n'];
  byId["ai-wake-wave-send"].dispatch("click");
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(byId["ai-mask"].hidden, true, "气泡态静默上云绝不可强弹 #ai-mask 大输入框");
  assert.strictEqual(byId["ai-wake-pet-heard"].hidden, false);
  assert(byId["ai-wake-pet-heard"].textContent.includes("英伟达今天为什么上涨"));
  assert(byId["ai-wake-pet-txt"].textContent.includes("英伟达受益于数据中心"));
  assert.strictEqual(ttsPlaying, true, "应正在外放朗读回复");
  W.syncAvoidance();
  assert.strictEqual(byId["ai-wake-pet-stop-tts"].hidden, false, "朗读期间必须展示 ⏹ 停播按钮");
  const ttsStoppedBefore = ttsStopped;
  byId["ai-wake-pet-stop-tts"].dispatch("click");
  assert.strictEqual(ttsStopped, ttsStoppedBefore + 1);
  assert.strictEqual(W.getState(), "standby", "点击停播必须立刻回到 standby");
  assert(byId["ai-wake-pet-txt"].textContent.includes("英伟达受益于数据中心"), "回 standby 后气泡摘要应保留可读");

  // 5) B-F1/C-F1: 云端流返回带 proposal_id 的真实 confirm_card 时必须展开面板并渲染确认卡操作按钮；B-F4 历史会话加载也必展开面板
  nextAsrFinal = "把苹果加入自选";
  byId["ai-log"].children = [];
  streamBodyChunks = ['data: {"type":"confirm_card","proposal_id":"prop_sse_1","title":"确认加入自选","detail":"AAPL"}\n\n'];
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "AAPL" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(byId["ai-mask"].hidden, false, "B-F1/C-F1: 云端流返回有效 proposal_id confirm_card 时必须立即展开面板");
  const lastTurn5 = byId["ai-log"].children[byId["ai-log"].children.length - 1];
  const cards5 = lastTurn5 && lastTurn5.querySelector(".ai-cards");
  assert(cards5 && cards5.children.length >= 1 && cards5.children[0].innerHTML.includes("prop_sse_1"), "B-F1/C-F1: 必须真正渲染含 proposal_id 按钮的确认卡片");
  assert.strictEqual(win.DeskAI.hasPendingConfirm(), true, "B-F1: 未处理确认卡期间 hasPendingConfirm 必须为真");
  assert.strictEqual(W.getState(), "paused", "B-F1: 待确认写操作卡片未处理期间语音唤醒必须立即暂停");
  await new Promise(r => setTimeout(r, 700));
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  ws0After.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEpSm }) });
  assert.strictEqual(W.getState(), "paused", "B-F1: 确认卡挂起期间严禁响应新唤醒词");
  byId["ai-drawer"].dispatch("click", {
    target: { closest: sel => (sel === "[data-ai-prop-cancel]" ? { closest: s => (s === ".ai-ccard" ? cards5.children[0] : null) } : null) },
  });
  assert.strictEqual(win.DeskAI.hasPendingConfirm(), false, "B-F1: 取消确认卡后必须清除待确认标记");
  assert.strictEqual(W.getState(), "standby", "B-F1: 确认卡取消完结后唤醒必须自动恢复 standby");
  // B-F4: 从收起消息面板态点击历史会话加载不抛 ReferenceError 且无条件展开 #ai-sheet
  byId["ai-sheet"].hidden = true;
  byId["ai-drawer"].dispatch("click", {
    target: { closest: sel => (sel === "[data-ai-sid]" ? { getAttribute: k => (k === "data-ai-sid" ? "sess_hist_1" : "gemini") } : null) },
  });
  assert.strictEqual(byId["ai-sheet"].hidden, false, "B-F4: 选择历史会话加载后必须无条件展开 #ai-sheet");

  // 5b) B-F3: 静默上云 SSE 返回 error+done（首包错误及部分 delta 后错误）绝不可回传 ok:true 吞错或朗读失败文本
  byId["ai-mask"].hidden = true;
  W.enterPetMode("", 0);
  for (const errChunks of [
    ['data: {"type":"error","error":"云端额度已耗尽"}\n\ndata: {"type":"done"}\n\n'],
    ['data: {"type":"delta","text":"半截残缺回答"}\n\ndata: {"type":"error","error":"上游流中断"}\n\ndata: {"type":"done"}\n\n'],
  ]) {
    streamBodyChunks = errChunks;
    nextAsrFinal = "帮我分析下市场";
    let spokeDuringErr = false;
    const origSpeakB3 = win.DeskAITts.speak;
    win.DeskAITts.speak = (t, o) => { spokeDuringErr = true; origSpeakB3(t, o); };
    await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
    await new Promise(r => setTimeout(r, 40));
    win.DeskAITts.speak = origSpeakB3;
    assert.strictEqual(spokeDuringErr, false, "B-F3: SSE 出错流严禁当作成功回答朗读");
    assert.strictEqual(byId["ai-wake-pet-bub"].classList.contains("is-err"), true, "B-F3: 气泡必须标红展示真实云端错误信息");
    assert(byId["ai-wake-pet-txt"].textContent.includes("云端额度") || byId["ai-wake-pet-txt"].textContent.includes("上游流中断"), "B-F3: 气泡必须显示实际错误文案");
  }

  // B-F2 (round-2): 展开面板下收到 delta -> error -> done 及延迟 rAF 时，残余文本绝不可覆盖错误提示
  W.exitPetMode(false);
  byId["ai-mask"].hidden = false;
  const rafQueueB2 = [];
  win.requestAnimationFrame = fn => rafQueueB2.push(fn);
  streamBodyChunks = ['data: {"type":"delta","text":"半截残缺错误前正文"}\n\ndata: {"type":"error","error":"面板上游流中断"}\n\ndata: {"type":"done"}\n\n'];
  win.DeskAI.sendPrompt("面板流式错误测试", false);
  await new Promise(r => setTimeout(r, 40));
  while (rafQueueB2.length) { const fn = rafQueueB2.shift(); fn(); }
  delete win.requestAnimationFrame;
  const errTurnDom = byId["ai-log"].children[byId["ai-log"].children.length - 1];
  const errBubHtml = errTurnDom && errTurnDom.querySelector(".ai-bub") ? errTurnDom.querySelector(".ai-bub").innerHTML : "";
  assert(errBubHtml.includes("lg-down") && errBubHtml.includes("面板上游流中断"), "B-F2: 展开面板收到 error 后必须显示真实错误信息");
  assert(!errBubHtml.includes("半截残缺错误前正文"), "B-F2: done 与延迟 requestAnimationFrame 绝不可覆盖错误提示");
  byId["ai-mask"].hidden = true;
  W.enterPetMode("", 0);

  // 5c) B-F5: 关闭提示音 (reply_enabled=false) 时不得启用 earconExcludeUntil，[120ms,380ms] 窗内轻声口令 (rms=0.045) 必须触发收音转写
  await W.saveConfig({ reply_enabled: false });
  await new Promise(r => setTimeout(r, 700)); // 越过冷却期
  const trBeforeB5 = transcribeReqs.length;
  nextAsrFinal = "看看持仓";
  nextDispatchStatus = "answered";
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  const cfgFramesB5 = ws0After.sent.filter(x => typeof x === "string").map(x => JSON.parse(x)).filter(x => x.type === "config");
  const curEpB5 = cfgFramesB5.length ? Number(cfgFramesB5[cfgFramesB5.length - 1].epoch) : curEpSm;
  ws0After.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEpB5 }) });
  await new Promise(r => setTimeout(r, 150));
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  // 不手点发送，等待 1650ms（大于 1400ms 静音断句、远小于 4500ms 无声退场）验证 VAD 自动截断送转写
  await new Promise(r => setTimeout(r, 1650));
  assert(transcribeReqs.length > trBeforeB5, "B-F5: reply_enabled=false 时 120-380ms 窗内轻声口令(rms=0.045) 必须置真 captureSpeechSeen 并自动触发转写");
  await W.saveConfig({ reply_enabled: true });
  await new Promise(r => setTimeout(r, 700));
  const chimeBeforeDyn = chimeStarts;
  const trBeforeDyn = transcribeReqs.length;
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(400).buffer, rms: 0.2 } });
  const cfgFramesDyn = ws0After.sent.filter(x => typeof x === "string").map(x => JSON.parse(x)).filter(x => x.type === "config");
  const curEpDyn = cfgFramesDyn.length ? Number(cfgFramesDyn[cfgFramesDyn.length - 1].epoch) : curEpSm;
  ws0After.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: curEpDyn }) });
  await new Promise(r => setTimeout(r, 40));
  await W.saveConfig({ reply_enabled: false });
  await new Promise(r => setTimeout(r, 110));
  assert.strictEqual(chimeStarts, chimeBeforeDyn, "B-F5: 120ms 等待窗内关闭提示音后绝不得播放耳标音");
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  wk0After.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(280).buffer, rms: 0.045 } });
  await new Promise(r => setTimeout(r, 1650));
  assert(transcribeReqs.length > trBeforeDyn, "B-F5: 120ms 内关闭提示音时不得虚设高阈值排除窗口，轻声口令(0.045)必须正常触发转写");
  await W.saveConfig({ reply_enabled: true });
  byId["ai-mask"].hidden = true;
  W.enterPetMode("", 0);

  // 6) F2: cloud_direct_audio=false 时说「打开即时聊天」必须拒绝并保留提示；开启后再允许拉起 Live 且挂断回气泡 standby
  nextAsrFinal = "打开即时聊天";
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 25));
  assert.strictEqual(liveStarted, 1, "F2: cloud_direct_audio=false 时口令「打开即时聊天」绝不可拉起 Live");
  assert.strictEqual(W.getState(), "standby", "F2: 拒绝后必须恢复待命");
  assert(byId["ai-wake-bar-text"].textContent.includes("关闭云端原声") || byId["ai-wake-pet-txt"].textContent.includes("关闭云端原声"), "F2: 拒绝时必须明确提示用户");
  await W.saveConfig({ cloud_direct_audio: true });
  const origSva6 = win.DeskAI.sendVoiceAudio;
  delete win.DeskAI.sendVoiceAudio;
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 30));
  win.DeskAI.sendVoiceAudio = origSva6;
  assert.strictEqual(liveStarted, 2, "口令「打开即时聊天」在授权开启后必须拉起 Gemini Live");
  assert.strictEqual(byId["ai-mask"].hidden, false, "进入即时聊天时应展开副驾面板");
  liveOn = false;
  W.resumeFromLive({ manualHangup: true, cooldownMs: 10 });
  await new Promise(r => setTimeout(r, 40));
  sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  assert.strictEqual(W.getState(), "standby");
  assert.strictEqual(W.isPetMode(), true);

  // 6b) F1 + F2(local-fast) + F3 + F4 专项回归
  // F1: GET wake-config 延迟与失败期间点击模式切换仅提交 patch，绝不覆写服务端 cloud_direct_audio=false；且加载前/失败后禁止语音开启 Live
  W._resetForTest();
  let getDelayResolve = null;
  const f1Puts = [];
  let f1LiveCalls = 0;
  const origStartLiveF1 = win.DeskAI.startGeminiLive;
  win.DeskAI.startGeminiLive = () => { f1LiveCalls += 1; liveOn = true; };
  win.fetch = (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config") && init && init.method === "PUT") {
      const b = JSON.parse(init.body || "{}"); f1Puts.push(b);
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: Object.assign({ keyword: "旺财旺财", mode: "smart", sensitivity: "mid", allow_cloud_escalate: false, cloud_direct_audio: false }, b) }) });
    }
    if (u.includes("/api/ai/wake-config")) {
      return new Promise(res => { getDelayResolve = () => res({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { config_version: 4, keyword: "旺财旺财", mode: "smart", sensitivity: "mid", allow_cloud_escalate: false, cloud_direct_audio: false, auto_start: false }, kws_status: { ok: true, ready: true } }) }); });
    }
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_f1" }) });
    if (u.includes("local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "打开即时聊天" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  const initDelayP = W.init({ autoStart: false });
  assert.strictEqual(W.handoffToGeminiLive({ fromVoicePhrase: true }), false, "F1: GET 未完成前语音交接 Live 必须 fail-closed 拦截");
  await W.saveConfig({ mode: "live" });
  assert(!Object.prototype.hasOwnProperty.call(f1Puts[0], "cloud_direct_audio"), "F1: saveConfig 不得夹带默认 cloud_direct_audio 覆盖服务端隐私配置");
  assert(!Object.prototype.hasOwnProperty.call(f1Puts[0], "allow_cloud_escalate"), "F1: saveConfig 不得夹带默认 allow_cloud_escalate");
  assert.strictEqual(W.getConfig().cloud_direct_audio, false);
  getDelayResolve();
  await initDelayP;
  // GET 失败场景同样 fail-closed
  W._resetForTest();
  win.fetch = (url) => String(url).includes("/api/ai/wake-config")
    ? Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ ok: false }) })
    : Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  await W.init({ autoStart: false });
  assert.strictEqual(W.handoffToGeminiLive({ fromWakeHit: true }), false, "F1: GET 失败后语音唤醒 Live 必须 fail-closed 拦截");
  assert.strictEqual(f1LiveCalls, 0);

  // F2 (local-fast): local-fast 提供商下直接唤醒与「打开即时聊天」口令均须拦截
  W._resetForTest();
  const origGetProvF2 = win.DeskAI.getActiveProvider;
  win.DeskAI.getActiveProvider = () => "local-fast";
  win.fetch = (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { config_version: 4, keyword: "旺财旺财", mode: "live", sensitivity: "mid", cloud_direct_audio: true, allow_cloud_escalate: true, auto_start: false }, kws_status: { ok: true, ready: true } }) });
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_f2" }) });
    if (u.includes("local-transcribe")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "打开即时聊天" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: false });
  await W.start();
  const wsF2 = sockets[sockets.length - 1], wkF2 = worklets[worklets.length - 1];
  wsF2.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  wkF2.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wsF2.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: 0 }) });
  assert.strictEqual(f1LiveCalls, 0, "F2: local-fast 下 wake_hit 不得启动 Live");
  assert.strictEqual(W.getState(), "listening");
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "NVDA" }, false);
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(f1LiveCalls, 0, "F2: local-fast 下「打开即时聊天」口令不得启动 Live");
  assert.strictEqual(W.getState(), "standby");
  win.DeskAI.getActiveProvider = origGetProvF2;

  // F3: 唤醒词后仅有 2 帧有声（不足 4 帧会播放提示音）+ 提示音期间抢话 1 帧，preBuffer 必须完整保留 [551,552,553]
  W._resetForTest();
  liveOn = false;
  win.fetch = (url) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { config_version: 4, keyword: "旺财旺财", mode: "live", sensitivity: "mid", reply_enabled: true, cloud_direct_audio: true, allow_cloud_escalate: true, auto_start: false }, kws_status: { ok: true, ready: true } }) });
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_f3" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  await W.init({ autoStart: false });
  await W.start();
  const wsF3 = sockets[sockets.length - 1], wkF3 = worklets[worklets.length - 1];
  wsF3.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  wkF3.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(500).buffer, rms: 0.2 } });
  wkF3.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(551).buffer, rms: 0.24 } });
  wkF3.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(552).buffer, rms: 0.24 } });
  wsF3.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", end_sample: 640, epoch: 0 }) });
  assert.strictEqual(W.getState(), "live_handoff");
  wkF3.port.onmessage({ data: { type: "pcm", buffer: new Int16Array(640).fill(553).buffer, rms: 0.23 } });
  const preF3 = W.consumeLivePreBuffer().map(b => new Int16Array(b)[0]);
  assert.strictEqual(JSON.stringify(preF3), "[551,552,553]", "F3: 1-3 个前置有声帧与提示音期间抢话帧不得被 220ms 静音丢弃: " + JSON.stringify(preF3));
  win.DeskAI.startGeminiLive = origStartLiveF1;

  // F4: 连续并发调用 saveConfig({ mode: "smart" }) 与 saveConfig({ sensitivity: "high" }) 严格串行补丁提交，绝不互相覆盖
  let serverF4 = { config_version: 4, keyword: "旺财旺财", mode: "live", sensitivity: "mid", cloud_direct_audio: true, allow_cloud_escalate: true };
  const f4PutPayloads = [];
  win.fetch = (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config") && init && init.method === "PUT") {
      const patch = JSON.parse(init.body || "{}");
      f4PutPayloads.push(patch);
      const delayMs = patch.mode ? 40 : 5;
      return new Promise(res => setTimeout(() => {
        serverF4 = Object.assign({}, serverF4, patch);
        res({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, config: Object.assign({}, serverF4) }) });
      }, delayMs));
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: Object.assign({}, serverF4), kws_status: { ok: true, ready: true } }) });
  };
  await W.init({ autoStart: false });
  await Promise.all([W.saveConfig({ mode: "smart" }), W.saveConfig({ sensitivity: "high" })]);
  assert.strictEqual(JSON.stringify(f4PutPayloads), JSON.stringify([{ mode: "smart" }, { sensitivity: "high" }]), "F4: saveConfig 必须仅提交 patch 并串行发送");
  assert.strictEqual(serverF4.mode, "smart", "F4: 服务端 mode=smart 不得被后续 sensitivity 修改覆盖");
  assert.strictEqual(serverF4.sensitivity, "high");
  assert.strictEqual(W.getConfig().mode, "smart");
  assert.strictEqual(W.getConfig().sensitivity, "high");

  // 7) 验证 startGeminiLive 遇 /api/ai/live-ticket 403 自动刷新 CSRF 重试（及刷新为空时正确报错不建连）
  W.stop();
  const origFetch7 = win.fetch;
  const origLa7 = win.DeskAILiveAudio;
  const liveSockets7 = [];
  const origWs7 = win.WebSocket;
  win.WebSocket = class FakeLiveWs {
    constructor(url) { this.url = url; this.readyState = 1; liveSockets7.push(this); }
    send() {} close() { this.readyState = 3; }
  };
  win.DeskAILiveAudio = {
    createSession: () => ({ unlockAudioContext: () => true, start: () => Promise.resolve({ mode: "worklet" }), stop() {}, setMuted() {}, enqueuePcm24k() {}, setOutputSampleRate() {}, clearPlayback() {}, drainPlayback() {} }),
    ensureBarDom() {}, updateMeters() {}, clearLoopTimers() {},
  };
  let ticketAttempt7 = 0, statusRefreshes7 = 0;
  win.fetch = (url) => {
    const u = String(url);
    if (u.includes("/api/ai/live-ticket")) {
      ticketAttempt7 += 1;
      return Promise.resolve(ticketAttempt7 === 1
        ? { ok: false, status: 403, json: () => Promise.resolve({ ok: false, error: "CSRF expired" }) }
        : { ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk_refreshed_1" }) });
    }
    if (u.includes("/api/ai/status")) {
      statusRefreshes7 += 1;
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, csrf_token: "fresh_tok_7" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  origStartLive();
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(statusRefreshes7, 1, "live-ticket 403 应刷新一次 CSRF");
  assert.strictEqual(ticketAttempt7, 2, "刷新 CSRF 后应自动重试 live-ticket");
  assert(liveSockets7.length === 1 && liveSockets7[0].url.includes("ticket=tk_refreshed_1"), "重试成功后必须携带新 ticket 建连");
  win.DeskAI.stopGeminiLive();
  // 刷新返回空 token 时必须中止建连，不得将 Response 对象拼进 ticket URL
  liveSockets7.length = 0;
  win.fetch = (url) => {
    const u = String(url);
    if (u.includes("/api/ai/live-ticket")) return Promise.resolve({ ok: false, status: 403, json: () => Promise.resolve({ ok: false, error: "CSRF expired" }) });
    if (u.includes("/api/ai/status")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, csrf_token: "" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };
  origStartLive();
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(liveSockets7.length, 0, "CSRF 刷新为空时绝不可携带无效 ticket 发起 WS 建连");
  win.fetch = origFetch7; win.DeskAILiveAudio = origLa7; win.WebSocket = origWs7;

  console.log("ADR0027_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ADR0027_VM_OK" in proc.stdout


def test_adr0029_cloud_native_direct_audio_lexicon_and_kws_only(engine, monkeypatch, tmp_path):
    """ADR-0029 全栈验证：316股股票词典 + AudioStreamEnvelope/Gemini直通 + SpaceX解析修复 + 18081 KWS-only + 前端1跳原声直通。"""
    import base64
    import importlib.util
    import os
    from contextlib import contextmanager
    from fastapi.testclient import TestClient
    from ibkr_engine import gemini_live, gemini_stream, voice_lexicon
    from ibkr_engine.company_names import load_company_names
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.voice_order.parser import _find_symbol, parse_voice_order
    from ibkr_engine.web.app import create_app

    # 1) 股票中英词典与 parser.py SpaceX / Space X / 斯佩斯X / CoreWeave / Palantir 解析修复
    tbl = load_company_names(Path(engine.cfg.company_names_path))
    for utt, want in (
        ("打开 SpaceX", "SPCX"),
        ("打开 Space X", "SPCX"),
        ("买入100股 SpaceX", "SPCX"),
        ("买入100股 Space X", "SPCX"),
        ("看看 space x 现价", "SPCX"),
        ("看看斯佩斯X", "SPCX"),
        ("看看 CoreWeave", "CRWV"),
        ("看看 Palantir", "PLTR"),
        ("买十股山地", "SNDK"),
    ):
        assert _find_symbol(utt, tbl, "") == want, (utt, _find_symbol(utt, tbl, ""))
    parsed_spx = parse_voice_order("限价180买入10股 Space X", names=tbl)
    assert parsed_spx["ok"] is True and parsed_spx["payload"]["symbol"] == "SPCX", parsed_spx

    lex_prompt = voice_lexicon.build_stock_voice_lexicon_prompt(engine, context={"page": "stock", "symbol": "SPCX"})
    assert "SPCX(" in lex_prompt and "SpaceX" in lex_prompt and "SNDK(" in lex_prompt and "闪迪" in lex_prompt
    assert "〖听写：" in lex_prompt and "〖追问补槽〗" in lex_prompt

    # 2) AudioStreamEnvelope 五类控制协议 + 分片跨边界剥离
    env_ok = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs1 = env_ok.feed("〖听写：旺财旺财，看看 SpaceX ") + env_ok.feed("现价〗\nSPCX 现价 185 美元。") + env_ok.finalize(has_tools=True, has_write_or_modal=False)
    assert {"type": "heard", "text": "看看 SpaceX 现价"} in evs1
    assert "".join(e["text"] for e in evs1 if e["type"] == "delta") == "SPCX 现价 185 美元。"

    env_live = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs_live = env_live.feed("〖听写：打开即时聊天〗") + env_live.finalize(has_tools=False, has_write_or_modal=False)
    assert {"type": "ui_action", "live_dialog": "start"} in evs_live

    env_neg = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs_neg = env_neg.feed("〖听写：不要打开即时聊天〗\n好的。") + env_neg.finalize(has_tools=False, has_write_or_modal=False)
    assert not any(e.get("live_dialog") == "start" for e in evs_neg)

    env_stop = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs_stop = env_stop.feed("〖听写：退下〗") + env_stop.finalize(has_tools=False, has_write_or_modal=False)
    assert {"type": "voice_ctrl", "action": "stop"} in evs_stop

    env_empty = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs_empty = env_empty.feed("〖听写：旺财旺财〗") + env_empty.finalize(has_tools=False, has_write_or_modal=False)
    assert {"type": "voice_ctrl", "action": "empty"} in evs_empty

    env_clar = voice_lexicon.AudioStreamEnvelope("旺财旺财")
    evs_clar = env_clar.feed("〖听写：买入英伟达〗\n请问买多少股？〖追问") + env_clar.feed("补槽〗") + env_clar.finalize(has_tools=False, has_write_or_modal=False)
    assert {"type": "voice_ctrl", "action": "need_clarify"} in evs_clar
    assert "〖追问补槽〗" not in "".join(e.get("text", "") for e in evs_clar if e["type"] == "delta")

    # 3) stream_gemini_ask 纯音频直通：自动注入股票词典、产出 heard + delta 并把校准原话落库 SQLite
    seen_req_bodies: list[dict] = []

    class _FakeResp:
        status_code = 200
        def iter_lines(self):
            yield 'data: {"candidates":[{"content":{"parts":[{"text":"〖听写：看看 SpaceX 现价〗\\nSPCX 现价 185 美元。"}]}}]}'
        def read(self):
            return b""

    class _FakeHttpxClient:
        def __init__(self, **_kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        @contextmanager
        def stream(self, _method, _url, **kw):
            seen_req_bodies.append(kw.get("json") or {})
            yield _FakeResp()

    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "test-gem-key-adr29")
    monkeypatch.setattr(gemini_live.httpx, "Client", _FakeHttpxClient)
    wav_raw = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 160
    sse_lines = list(
        gemini_stream.stream_gemini_ask(
            "",
            model_id="gemini-4-hydrogen",
            context={"page": "positions", "symbol": ""},
            audio={"mime_type": "audio/wav", "data": base64.b64encode(wav_raw).decode("ascii"), "bytes": len(wav_raw)},
            engine=engine,
        )
    )
    events = [json.loads(ln[5:].strip()) for ln in sse_lines if ln.startswith("data:")]
    assert any(e.get("type") == "heard" and e.get("text") == "看看 SpaceX 现价" for e in events), events
    assert any(e.get("type") == "delta" and "185" in e.get("text", "") for e in events), events
    assert seen_req_bodies and "SpaceX" in seen_req_bodies[0]["contents"][-1]["parts"][0]["text"]
    sid_ev = next(e["session_id"] for e in events if e.get("type") == "thread")
    msgs = engine.store.get_ai_session_messages(sid_ev, limit=10)
    assert any(m.get("role") == "user" and m.get("content") == "看看 SpaceX 现价" for m in msgs), msgs

    # 4) /api/voice-order/local-transcribe 在配置 Gemini Key 时自动走云端词典转写，免依赖 18081 1.7B
    async def _fake_gem_tr(_raw, **_kw):
        return {"ok": True, "text": "限价180买入10股 SpaceX", "model": "gemini-4-hydrogen", "cloud": True}

    monkeypatch.setattr(voice_lexicon, "transcribe_audio_via_gemini", _fake_gem_tr)
    client = TestClient(create_app(engine))
    tok = panel_csrf_token(engine)
    r_tr = client.post(
        "/api/voice-order/local-transcribe",
        headers={"X-CSRF-Token": tok, "Origin": "http://testserver"},
        files={"file": ("t.wav", wav_raw, "audio/wav")},
    )
    assert r_tr.status_code == 200 and r_tr.json().get("cloud") is True and "SpaceX" in r_tr.json().get("text", "")

    # 5) 18081 KWS-only 模式：跳过 1.7B MLX 模型加载，/health 返回 kws_only=True，/v1/audio/transcriptions 返回 503
    stt_path = Path(__file__).resolve().parents[1] / "scripts" / "local_stt_server.py"
    spec_s = importlib.util.spec_from_file_location("local_stt_server_adr0029_kws", str(stt_path))
    assert spec_s and spec_s.loader
    smod = importlib.util.module_from_spec(spec_s)
    spec_s.loader.exec_module(smod)
    kf = tmp_path / "local_ai.key"
    kf.write_text("valid-adr29-key-123456\n", encoding="utf-8")
    os.chmod(kf, 0o600)
    monkeypatch.setenv("IBKR_LOCAL_AI_KEY_FILE", str(kf))
    monkeypatch.setenv("IBKR_LOCAL_STT_KWS_ONLY", "1")
    asr_loaded: list[int] = []
    monkeypatch.setattr(smod, "_ensure_model", lambda: asr_loaded.append(1))
    monkeypatch.setattr(smod, "_ensure_kws", lambda: (object(), {"w"}))
    smod._KWS_SPOTTER = object()
    smod._warmup_on_boot()
    assert asr_loaded == [], "KWS-only 模式严禁加载 1.7B MLX 转写模型"
    sc = TestClient(smod.app)
    hdr_s = {"Authorization": "Bearer valid-adr29-key-123456"}
    rh = sc.get("/health", headers=hdr_s)
    assert rh.status_code == 200 and rh.json().get("kws_only") is True
    rt = sc.post("/v1/audio/transcriptions", headers=hdr_s, files={"file": ("a.wav", wav_raw, "audio/wav")})
    assert rt.status_code == 503 and rt.json().get("kws_only") is True

    # 6) 前端 Node VM：cloud_direct_audio=true 1 跳直传 /api/ai/stream，0 次 18081/18082 调用，heard/clarify/live/confirm_card 与 VoicePTT 全绿
    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const staticDir = process.argv[1];

function makeEl(id, tag) {
  const attrs = {}, cls = new Set(), listeners = {};
  const el = {
    id: id || "", tagName: (tag || "DIV").toUpperCase(), hidden: false, disabled: false, checked: false, value: "",
    textContent: "", innerHTML: "", style: {}, children: [], scrollTop: 0, scrollHeight: 0,
    classList: { add(...cs) { cs.forEach(c => cls.add(c)); }, remove(...cs) { cs.forEach(c => cls.delete(c)); }, toggle(c, f) { if (f === undefined) { if (cls.has(c)) cls.delete(c); else cls.add(c); } else if (f) cls.add(c); else cls.delete(c); }, contains(c) { return cls.has(c); } },
    setAttribute(k, v) { attrs[k] = String(v); }, getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; }, removeAttribute(k) { delete attrs[k]; },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); }, removeEventListener() {},
    dispatch(ev, payload) { (listeners[ev] || []).forEach(fn => fn(payload || { target: el, stopPropagation() {}, preventDefault() {} })); },
    appendChild(ch) { el.children.push(ch); return ch; }, removeChild(ch) { el.children = el.children.filter(x => x !== ch); return ch; },
    contains(o) { return o === el || el.children.includes(o); }, closest() { return null; },
    querySelector(sel) {
      if (sel === ".ai-status") return el._st || (el._st = makeEl("", "DIV"));
      if (sel === ".ai-tools") return el._tl || (el._tl = makeEl("", "DIV"));
      if (sel === ".ai-bub") return el._bb || (el._bb = makeEl("", "DIV"));
      if (sel === "[data-ai-speak]") return el._sp || (el._sp = makeEl("", "BUTTON"));
      if (sel === ".ai-cards") return el._cd || (el._cd = makeEl("", "DIV"));
      return null;
    },
    querySelectorAll() { return []; }, remove() { el.children = []; el._removed = true; }, focus() {},
    getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  return el;
}

const byId = {};
[
  "ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-live-bar", "ai-composer-shell",
  "ai-model-main", "ai-model-sub", "ai-model-menu", "ai-wake-pill", "ai-wake-toggle", "ai-wake-menu-btn",
  "ai-wake-label", "ai-wake-pop", "ai-wake-word", "ai-wake-pinyin", "ai-wake-reply", "ai-wake-followup",
  "ai-wake-autostart", "ai-wake-save", "ai-wake-err", "ai-wake-copy-cmd", "ai-wake-bar", "ai-wake-bar-text",
  "ai-wake-bar-cd", "ai-wake-bar-act", "ai-wake-wave", "ai-wake-wave-cancel", "ai-wake-wave-send",
  "ai-wake-pet", "ai-wake-pet-orb", "ai-wake-pet-bub", "ai-wake-pet-heard", "ai-wake-pet-txt", "ai-wake-pet-cd",
  "ai-wake-pet-acts", "ai-wake-pet-stop-tts", "ai-wake-pet-expand", "ai-wake-pet-off", "ai-wake-pet-live",
  "ai-wake-pet-min", "ai-wake-followup-exit", "otMask",
].forEach(id => { byId[id] = makeEl(id, "DIV"); });
byId["ai-mask"].hidden = true;
byId["ai-wake-pet"].hidden = true;
byId["ai-live-bar"].setAttribute("data-worklet-url", "/static/ai-live-worklet.js?v=1");

const sockets = [], worklets = [], streamReqs = [];
let localTranscribeCalls = 0, localDispatchCalls = 0, liveStarted = 0, liveOn = false, ttsPlaying = false;
let nextStreamChunks = [];

const win = {
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#positions" },
  isSecureContext: true, innerWidth: 1440, innerHeight: 900,
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  WebSocket: class { constructor(u) { this.url = u; this.readyState = 1; this.sent = []; sockets.push(this); } send(d) { this.sent.push(d); } close() { this.readyState = 3; } },
  AudioContext: class {
    constructor() { this.state = "running"; this.sampleRate = 16000; this.currentTime = 0; this.destination = {}; this.audioWorklet = { addModule: () => Promise.resolve() }; }
    resume() { return Promise.resolve(); } close() { return Promise.resolve(); }
    createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
    createGain() { return { gain: { value: 1, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, disconnect() {} }; }
    createOscillator() { return { type: "sine", frequency: { setValueAtTime() {} }, connect() {}, start() {}, stop() {} }; }
  },
  AudioWorkletNode: class { constructor() { this.port = { postMessage() {}, onmessage: null }; worklets.push(this); } connect() {} disconnect() {} },
  AbortController: global.AbortController, TextDecoder: global.TextDecoder, Buffer: global.Buffer,
  Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob, console,
  FormData: class { constructor() { this.fields = []; } append(k, v) { this.fields.push([k, v]); } },
  setTimeout, clearTimeout, setInterval, clearInterval,
  navigator: { permissions: { query: () => Promise.resolve({ state: "granted" }) }, mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {}, onended: null }], getAudioTracks: () => [{ stop() {}, onended: null }] }) } },
  DeskCore: { esc: s => String(s == null ? "" : s), csrfToken: () => "tok", pushEsc() {}, popEsc() {}, toast() {} },
  DeskAITts: { isPlaying: () => ttsPlaying, isAutoEnabled: () => true, unlockAudio() {}, stop() { ttsPlaying = false; }, speak(_t, o) { ttsPlaying = true; setTimeout(() => { ttsPlaying = false; if (o && o.onDone) o.onDone(); }, 25); } },
  DeskAIHistory: { refreshStatusMenu() {}, refreshHistoryMenu() {}, loadSessionMessages() {} },
  fetch: (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/wake-config")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { config_version: 3, keyword: "旺财旺财", mode: "smart", sensitivity: "mid", reply_enabled: true, followup_enabled: false, followup_sec: 8, allow_cloud_escalate: true, cloud_direct_audio: true, auto_start: true }, kws_status: { ok: true, ready: true } }) });
    }
    if (u.includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_adr29" }) });
    if (u.includes("/api/voice-order/local-transcribe")) { localTranscribeCalls += 1; return Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({ ok: false }) }); }
    if (u.includes("/api/voice-order/local-dispatch")) { localDispatchCalls += 1; return Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({ ok: false }) }); }
    if (u.includes("/api/ai/stream")) {
      streamReqs.push(JSON.parse(init.body || "{}"));
      let i = 0; const chunks = nextStreamChunks.slice();
      return Promise.resolve({ ok: true, status: 200, body: { getReader: () => ({ read: () => i < chunks.length ? Promise.resolve({ done: false, value: Buffer.from(chunks[i++]) }) : Promise.resolve({ done: true }) }) } });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
  addEventListener() {}, removeEventListener() {},
  document: { readyState: "complete", hidden: false, body: byId["ai-drawer"], getElementById: id => byId[id] || null, querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl("", tag), addEventListener() {}, removeEventListener() {} },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
["ai-chat.js", "ai-wake-audio.js", "ai-wake-endpoint.js", "ai-wake-ui.js", "ai-wake.js"].forEach(f => {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win);
});
win.DeskAI.startGeminiLive = () => { liveStarted += 1; liveOn = true; };
win.DeskAI.isLiveOn = () => liveOn;

(async () => {
  const W = win.DeskAIWake;
  W._resetForTest();
  await W.init({ autoStart: true });
  await new Promise(r => setTimeout(r, 40));
  const ws0 = sockets[sockets.length - 1];
  ws0.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  await new Promise(r => setTimeout(r, 25));

  // A) 正常直通：0 次 local-transcribe / local-dispatch，1 次 audio/wav 直达 /api/ai/stream，气泡显示校准原话与回复后回 standby
  nextStreamChunks = ['data: {"type":"heard","text":"看看 SpaceX 现价"}\n\ndata: {"type":"delta","text":"SPCX 现价 185 美元。"}\n\ndata: {"type":"done"}\n\n'];
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 60));
  assert.strictEqual(localTranscribeCalls, 0, "云端直通模式严禁调用 /api/voice-order/local-transcribe");
  assert.strictEqual(localDispatchCalls, 0, "云端直通模式严禁调用 /api/voice-order/local-dispatch");
  assert.strictEqual(streamReqs.length, 1);
  assert.strictEqual(streamReqs[0].audio && streamReqs[0].audio.mime_type, "audio/wav");
  assert(streamReqs[0].audio.data && streamReqs[0].audio.data.length > 20);
  assert(byId["ai-wake-pet-heard"].textContent.includes("SpaceX"));
  assert(byId["ai-wake-pet-txt"].textContent.includes("185"));
  assert.strictEqual(byId["ai-mask"].hidden, true);
  assert.strictEqual(W.getState(), "standby");

  // B) 缺参追问补槽：need_clarify 保持 followup 续听一轮
  nextStreamChunks = ['data: {"type":"heard","text":"买入英伟达"}\n\ndata: {"type":"delta","text":"请问买多少股，限价多少？"}\n\ndata: {"type":"voice_ctrl","action":"need_clarify"}\n\ndata: {"type":"done"}\n\n'];
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 60));
  assert.strictEqual(W.getState(), "followup", "云端追问补槽必须自动进入 followup 续听");

  // C) 说「退下」静默回 standby
  nextStreamChunks = ['data: {"type":"heard","text":"退下"}\n\ndata: {"type":"voice_ctrl","action":"stop"}\n\ndata: {"type":"done"}\n\n'];
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, true);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(W.getState(), "standby");

  // D) 收到 confirm_card 自动展开面板并立即暂停唤醒
  nextStreamChunks = ['data: {"type":"heard","text":"把 SpaceX 加入自选"}\n\ndata: {"type":"confirm_card","proposal_id":"prop_29","title":"加入自选","detail":"SPCX"}\n\ndata: {"type":"done"}\n\n'];
  await W._triggerTestTranscribeWithFrozenCtx({ page: "positions", symbol: "" }, false);
  await new Promise(r => setTimeout(r, 40));
  assert.strictEqual(byId["ai-mask"].hidden, false);
  assert.strictEqual(W.getState(), "paused");

  W.stop();
  console.log("ADR0029_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ADR0029_VM_OK" in proc.stdout


def test_adr0029_review_fixes_regression(tmp_path: Path, monkeypatch) -> None:
    """回归覆盖 L 级双盲审全部 9 项修复（B-F1..B-F9 / C-F1..C-F3）。"""
    import json
    import shutil
    import subprocess
    from types import SimpleNamespace
    import yaml

    from ibkr_engine.company_names import CompanyName
    from ibkr_engine.gemini_stream import stream_gemini_ask
    from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES
    from ibkr_engine.voice_lexicon import AudioStreamEnvelope, build_stock_voice_lexicon_prompt, is_voice_abort_phrase
    from ibkr_engine.voice_order.parser import parse_voice_order

    # 1) B-F1: 跨标的触发条件句必须识别主委托标的 TSLA 而非条件从句的苹果
    names = {
        "AAPL": CompanyName(zh="苹果", en="Apple"),
        "TSLA": CompanyName(zh="特斯拉", en="Tesla"),
    }
    parsed = parse_voice_order("当苹果涨到200，买入TSLA 10股限价150", names=names, default_symbol="NVDA")
    assert parsed.get("ok") is True and parsed["payload"]["symbol"] == "TSLA", f"B-F1 回归失败: {parsed}"
    assert parsed["payload"]["conditions"][0]["symbol"] == "AAPL"

    # 2) B-F2: 未收到 〖听写：...〗 且无正文/工具时，必须发射 error 而非 empty
    env_err = AudioStreamEnvelope()
    evs_err = env_err.finalize(has_tools=False, has_write_or_modal=False)
    assert env_err.ctrl_action == "error"
    assert any(e.get("type") == "error" for e in evs_err)
    assert not any(e.get("type") == "voice_ctrl" and e.get("action") == "empty" for e in evs_err)

    env_empty = AudioStreamEnvelope()
    env_empty.feed("〖听写：〗")
    evs_empty = env_empty.finalize(has_tools=False, has_write_or_modal=False)
    assert env_empty.ctrl_action == "empty"
    assert any(e.get("type") == "voice_ctrl" and e.get("action") == "empty" for e in evs_empty)

    # 3) B-F9: 独立「取消」触发 stop，但「取消挂单」绝不误判为 stop
    assert is_voice_abort_phrase("取消") is True
    assert is_voice_abort_phrase("先取消吧") is True
    assert is_voice_abort_phrase("取消挂单") is False
    assert is_voice_abort_phrase("取消英伟达的买单") is False
    env_cancel = AudioStreamEnvelope()
    env_cancel.feed("〖听写：取消〗")
    evs_cancel = env_cancel.finalize(has_tools=False, has_write_or_modal=False)
    assert env_cancel.ctrl_action == "stop"
    assert any(e.get("type") == "voice_ctrl" and e.get("action") == "stop" for e in evs_cancel)

    # 4) B-F7: 读取 stock_picks.json 经 load_stock_picks 返回的 rows 字段，且超过 60 个高优标的时余下标的（含非名录独有代码）仍进入全站名录
    picks_file = tmp_path / "stock_picks.json"
    picks_file.write_text(
        json.dumps({"stocks": [{"symbol": "RKLB"}, {"symbol": "ASTS"}, {"symbol": "ZZUNLISTED"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    names_file = tmp_path / "company_names_zh.yaml"
    many_names = {f"SYM{i:02d}": {"zh": f"测试股{i:02d}", "en": f"TestCo {i:02d}"} for i in range(70)}
    many_names["RKLB"] = {"zh": "火箭实验室", "en": "Rocket Lab"}
    names_file.write_text(yaml.safe_dump(many_names, allow_unicode=True), encoding="utf-8")
    fake_eng = SimpleNamespace(
        cfg=SimpleNamespace(stock_picks_path=picks_file, company_names_path=names_file, data_dir=tmp_path),
        broker=SimpleNamespace(
            positions=lambda: [SimpleNamespace(symbol=f"SYM{i:02d}") for i in range(65)],
            open_orders=lambda: [],
        ),
        watchlist=SimpleNamespace(symbols=lambda: []),
    )
    lex_prompt = build_stock_voice_lexicon_prompt(fake_eng, read_only=True)
    assert "RKLB" in lex_prompt, "B-F7: stock_picks.yaml 的 rows 字段必须进入词典"
    assert "ZZUNLISTED" in lex_prompt, "B-F7: 第 60 位后且不在名录中的选股池独有代码必须进入全站名录"
    assert "SYM62:测试股62" in lex_prompt, "B-F7: 超过 60 截断线的高优标的不得从全站名录消失"
    assert "只读追问窗口安全限制" in lex_prompt, "B-F5: read_only=True 必须注入只读提示约束"

    # 5) B-F5: stream_gemini_ask(read_only=True) 剥离 ACTION_TOOL_NAMES 声明、运行期拦截且禁止 need_clarify
    env_ro = AudioStreamEnvelope(read_only=True)
    env_ro.feed("〖听写：买入英伟达〗\n请重新唤醒旺财后再下单〖追问补槽〗")
    evs_ro = env_ro.finalize(has_tools=False, has_write_or_modal=False)
    assert env_ro.ctrl_action == ""
    assert not any(e.get("action") == "need_clarify" for e in evs_ro)

    captured_decls: list[str] = []
    exec_called: list[str] = []
    from ibkr_engine import gemini_live as _gl

    class _FakeResp:
        status_code = 200
        def __init__(self, lines: list[str]) -> None:
            self._lines = lines
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_lines(self): return iter(self._lines)

    step_idx = {"n": 0}
    class _FakeClient:
        def __init__(self, **_kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, _m, _u, **_kw):
            body = _kw.get("json") or {}
            if step_idx["n"] == 0:
                for d in ((body.get("tools") or [{}])[0].get("functionDeclarations") or []):
                    captured_decls.append(str(d.get("name") or ""))
                step_idx["n"] += 1
                payload = {"candidates": [{"content": {"parts": [{"functionCall": {"name": "prepare_order_preview", "args": {"symbol": "NVDA"}}}]}}]}
                return _FakeResp([f"data: {json.dumps(payload)}"])
            payload = {"candidates": [{"content": {"parts": [{"text": "〖听写：买入英伟达〗\n当前为只读追问窗，请重新唤醒旺财。〖追问补槽〗"}]}}]}
            return _FakeResp([f"data: {json.dumps(payload)}"])

    monkeypatch.setattr(_gl, "get_gemini_api_key", lambda: "AIzaFakeKey123456")
    monkeypatch.setattr(_gl, "_resolve_external_proxy", lambda: "")
    monkeypatch.setattr(_gl, "httpx", SimpleNamespace(Client=_FakeClient))
    monkeypatch.setattr(_gl, "_exec_tool_inproc", lambda *_a, **_kw: (exec_called.append("CALLED"), {"ok": True})[1])
    monkeypatch.setattr(_gl, "_persist_ai_turn", lambda *_a, **_kw: None)
    sse_out = list(
        stream_gemini_ask(
            "",
            audio={"mime_type": "audio/wav", "data": "UklGRg==", "bytes": 4},
            engine=fake_eng,
            read_only=True,
        )
    )
    assert captured_decls and not (set(captured_decls) & set(ACTION_TOOL_NAMES)), "B-F5: read_only=True 必须从 tools 中剥离所有写操作工具"
    assert exec_called == [], "B-F5: 即使模型幻觉调用写操作工具也必须在执行期被拦截"
    assert not any('"need_clarify"' in line for line in sse_out), "B-F5: read_only=True 不得发射 need_clarify"

    # 6) B-F8: local_ai_stack.sh 的 start 与 restart 分支在关闭本地意图时必须卸载 KeepAlive LaunchAgent
    stack_sh = (Path(__file__).resolve().parents[3] / "restart/engine/scripts/local_ai_stack.sh").read_text(encoding="utf-8")
    assert stack_sh.count('uninstall_launchd_one "$INTENT_LABEL"') >= 3, "B-F8: start/restart/install-launchd 均须卸载 INTENT_LABEL"

    # 7) B-F6 + C-F3: /api/voice-order/local-transcribe 在 cloud_direct_audio=False 或 provider=local-fast 时跳过云端转写
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from ibkr_engine.voice_wake import save_wake_config
    from ibkr_engine.web import routes_orders as _ro
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine import voice_lexicon as _vl, local_stt as _lstt

    cloud_tr_calls: list[int] = []
    local_tr_calls: list[int] = []

    async def _fake_cloud_tr(*_a, **_kw):
        cloud_tr_calls.append(1)
        return {"ok": True, "text": "cloud"}

    async def _fake_local_tr(*_a, **_kw):
        local_tr_calls.append(1)
        return {"ok": True, "text": "local"}

    _orig_cloud_tr = _vl.transcribe_audio_via_gemini
    monkeypatch.setenv("IBKR_VOICE_CLOUD_STT", "1")
    monkeypatch.setattr(_vl, "transcribe_audio_via_gemini", _fake_cloud_tr)
    monkeypatch.setattr(_lstt, "transcribe_local_audio", _fake_local_tr)
    if hasattr(_ro, "transcribe_local_audio"):
        monkeypatch.setattr(_ro, "transcribe_local_audio", _fake_local_tr)

    app_t = FastAPI()
    eng_t = SimpleNamespace(cfg=SimpleNamespace(data_dir=tmp_path, panel_auth="off", panel_host="127.0.0.1", panel_port=8787))
    _ro.register_orders_routes(app_t, eng_t, deny_panel_api=lambda _r: None, actor_of=lambda _r: "test", ip_of=lambda _r: "127.0.0.1")
    tc = TestClient(app_t)
    tok = panel_csrf_token(eng_t)
    # 7a) provider=local-fast 时即使 cloud_direct_audio=True 也必须走本地转写
    save_wake_config(tmp_path, {"cloud_direct_audio": True})
    r1 = tc.post(
        "/api/voice-order/local-transcribe",
        headers={"X-CSRF-Token": tok},
        files={"file": ("a.wav", b"RIFF1234WAVE", "audio/wav")},
        data={"provider": "local-fast"},
    )
    assert r1.status_code == 200 and r1.json().get("text") == "local"
    assert len(cloud_tr_calls) == 0 and len(local_tr_calls) == 1
    # 7b) cloud_direct_audio=False 时即使无 provider 也必须走本地转写
    save_wake_config(tmp_path, {"cloud_direct_audio": False})
    r2 = tc.post(
        "/api/voice-order/local-transcribe",
        headers={"X-CSRF-Token": tok},
        files={"file": ("a.wav", b"RIFF1234WAVE", "audio/wav")},
    )
    assert r2.status_code == 200 and r2.json().get("text") == "local"
    assert len(cloud_tr_calls) == 0 and len(local_tr_calls) == 2

    # 7c) transcribe_audio_via_gemini 对 gemini-4-hydrogen 必须发送合法的 thinkingLevel=LOW（绝非 MINIMAL）
    import asyncio as _asyncio
    import struct as _struct
    from ibkr_engine import voice_lexicon as _vl_mod

    tr_req_bodies: list[dict] = []

    class _FakeAsyncClient:
        def __init__(self, **_kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None):
            tr_req_bodies.append({"url": url, "json": json})
            return SimpleNamespace(
                status_code=200,
                text="",
                json=lambda: {"candidates": [{"content": {"parts": [{"text": "看看 SpaceX"}]}}]},
            )

    monkeypatch.setattr(_vl_mod.httpx, "AsyncClient", _FakeAsyncClient)
    pcm = b"\x00\x00" * 160
    wav = b"RIFF" + _struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + _struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) + b"data" + _struct.pack("<I", len(pcm)) + pcm
    tr_res = _asyncio.run(_orig_cloud_tr(wav, content_type="audio/wav", engine=fake_eng))
    assert tr_res.get("ok") is True and tr_res.get("text") == "看看 SpaceX"
    assert tr_req_bodies and "gemini-4-hydrogen" in tr_req_bodies[0]["url"]
    assert ((tr_req_bodies[0]["json"].get("generationConfig") or {}).get("thinkingConfig") or {}).get("thinkingLevel") == "LOW"

    # 8) B-F3/C-F2 + B-F4/C-F1 + B-F5 前端 Node VM 回归
    node = shutil.which("node")
    assert node, "需要 node 运行前端回归测试"
    js = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const staticDir = process.argv[1];
function makeEl(id, tag) {
  const el = {
    id, tagName: tag || "DIV", hidden: false, disabled: false, value: "", textContent: "", _inner: "",
    checked: false, style: {}, children: [], parentNode: null, attrs: {}, listeners: {},
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, toggle(c, f) { if (f === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); } else if (f) this._s.add(c); else this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k] || ""; },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    appendChild(c) { c.parentNode = el; el.children.push(c); return c; },
    removeChild(c) { el.children = el.children.filter(x => x !== c); return c; },
    closest(sel) { return sel === ("#" + el.id) ? el : null; },
    querySelector(sel) {
      if (sel === ".ai-bub" || sel === ".ai-status" || sel === ".ai-tools" || sel === ".ai-cards" || sel === "[data-ai-speak]") {
        const key = "_sub_" + sel; if (!el[key]) el[key] = makeEl("", "DIV"); return el[key];
      }
      return null;
    },
    querySelectorAll() { return []; }, remove() { el.children = []; }, focus() {},
    getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  Object.defineProperty(el, "innerHTML", { get() { return el._inner; }, set(v) { el._inner = String(v || ""); } });
  return el;
}
const byId = {};
[
  "ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-live-bar", "ai-composer-shell",
  "ai-model-main", "ai-model-sub", "ai-model-menu", "ai-wake-pill", "ai-wake-toggle", "ai-wake-menu-btn",
  "ai-wake-label", "ai-wake-pop", "ai-wake-word", "ai-wake-pinyin", "ai-wake-reply", "ai-wake-followup",
  "ai-wake-autostart", "ai-wake-save", "ai-wake-err", "ai-wake-copy-cmd", "ai-wake-bar", "ai-wake-bar-text",
  "ai-wake-bar-cd", "ai-wake-bar-act", "ai-wake-wave", "ai-wake-wave-cancel", "ai-wake-wave-send",
  "ai-wake-pet", "ai-wake-pet-orb", "ai-wake-pet-bub", "ai-wake-pet-heard", "ai-wake-pet-txt", "ai-wake-pet-cd",
  "ai-wake-pet-acts", "ai-wake-pet-stop-tts", "ai-wake-pet-expand", "ai-wake-pet-off", "ai-wake-pet-live",
  "ai-wake-pet-min", "ai-wake-followup-exit", "otMask",
].forEach(id => { byId[id] = makeEl(id, "DIV"); });
byId["ai-mask"].hidden = true;
byId["ai-wake-pet"].hidden = true;
byId["ai-live-bar"].setAttribute("data-worklet-url", "/static/ai-live-worklet.js?v=1");

const streamReqs = [];
let holdFirstStreamResolve = null;
const win = {
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#positions" },
  isSecureContext: true, innerWidth: 1440, innerHeight: 900,
  localStorage: { _m: { "desk.aiProvider": "codex" }, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  AbortController: global.AbortController, TextDecoder: global.TextDecoder, Buffer: global.Buffer,
  Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob, console,
  setTimeout, clearTimeout, setInterval, clearInterval,
  DeskCore: { esc: s => String(s == null ? "" : s), csrfToken: () => "tok", pushEsc() {}, popEsc() {}, toast() {} },
  DeskAITts: { isPlaying: () => false, isAutoEnabled: () => false, unlockAudio() {}, stop() {}, speak(_t, o) { if (o && o.onDone) o.onDone(); } },
  fetch: (url, init) => {
    const u = String(url);
    if (u.includes("/api/ai/stream")) {
      const body = JSON.parse(init.body || "{}");
      streamReqs.push(body);
      if (body.prompt === "hold-busy") {
        return new Promise((resolve, reject) => {
          holdFirstStreamResolve = resolve;
          if (init.signal) init.signal.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
        });
      }
      const chunks = ['data: {"type":"thread","session_id":"gm_voice_iso_1"}\n\ndata: {"type":"heard","text":"看英伟达"}\n\ndata: {"type":"delta","text":"NVDA 120"}\n\ndata: {"type":"done"}\n\n'];
      let i = 0;
      return Promise.resolve({ ok: true, status: 200, body: { getReader: () => ({ read: () => i < chunks.length ? Promise.resolve({ done: false, value: Buffer.from(chunks[i++]) }) : Promise.resolve({ done: true }) }) } });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, gemini_ready: true }) });
  },
  addEventListener() {}, removeEventListener() {},
  document: { readyState: "complete", hidden: false, body: byId["ai-drawer"], getElementById: id => byId[id] || null, querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl("", tag), addEventListener() {}, removeEventListener() {} },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
["ai-history.js", "ai-chat.js"].forEach(f => vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win));

(async () => {
  // B-F4 / C-F1: codex 模式下仍可用云端直连，且强制 provider=gemini-4-hydrogen、不污染 codex 会话
  assert.strictEqual(win.DeskAI.getActiveProvider(), "codex");
  assert.strictEqual(win.DeskAI.canUseCloudDirectAudio(true), true);
  win.DeskAIHistory._setGeminiReadyForTest(false);
  assert.strictEqual(win.DeskAI.canUseCloudDirectAudio(true), false, "C-F1: gemini_ready=false 时必须关闭云端直连");
  win.DeskAIHistory._setGeminiReadyForTest(true);

  // B-F3 / C-F2: busy=true 时调用 sendVoiceAudio 必须抢占旧流并成功发送新音频（不静默丢弃）
  win.DeskAI.sendPrompt("hold-busy", false);
  assert.strictEqual(win.DeskAI.isBusy(), true);
  let voiceDone = null;
  win.DeskAI.sendVoiceAudio({ mime_type: "audio/wav", data: "UklGRg==", bytes: 4 }, { page: "positions", symbol: "NVDA" }, {
    readOnly: true,
    onTurnDone: (res) => { voiceDone = res; },
  });
  await new Promise(r => setTimeout(r, 40));
  assert(streamReqs.length === 2, "B-F3/C-F2: busy 状态下 sendVoiceAudio 必须抢占并继续发起请求");
  assert.strictEqual(streamReqs[1].provider, "gemini-4-hydrogen", "B-F4: 语音直连必须显式锁定 gemini-4-hydrogen");
  assert.strictEqual(streamReqs[1].read_only, true, "B-F5: readOnly 选项必须透传 read_only=true");
  assert(voiceDone && voiceDone.ok === true, "B-F3: 抢占后的语音直连请求必须正常完成");
  assert.strictEqual(win.DeskAI.getActiveProvider(), "codex", "B-F4: 不得篡改用户当前选中的 codex provider");

  // 验证下一次 codex 请求未被 gm_voice_iso_1 污染
  win.DeskAI.sendPrompt("hello-codex", false);
  await new Promise(r => setTimeout(r, 30));
  assert.strictEqual(streamReqs[2].provider, "codex");
  assert.strictEqual(streamReqs[2].thread_id, "", "B-F4: voice-direct 线程 ID 不得污染 codex threadMap");

  console.log("ADR0029_FIXES_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ADR0029_FIXES_VM_OK" in proc.stdout


def test_adr0030_streaming_fastlane_security_parser_and_single_round(engine, monkeypatch, tmp_path):
    """ADR-0030 全栈验证：云端授权P0门禁 + /api/ai/transcribe-ws流式快车道/防串音/兜底 + 口语裸限价与偏离守卫 + 单轮短路 + 前端零TTS收口。"""
    import asyncio
    import base64
    from contextlib import contextmanager
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect
    from ibkr_engine import gemini_history, gemini_live, gemini_stream, voice_lexicon, voice_live_stt, voice_local_intent
    from ibkr_engine.company_names import load_company_names
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.voice_order.parser import parse_voice_order
    from ibkr_engine.voice_wake import save_wake_config
    from ibkr_engine.web.app import create_app

    # 1) 物理安全红线：voice_live_stt.py 与 voice_lexicon.py 严禁导入 trading.*
    import ast as _ast

    for mod_name in ("voice_live_stt.py", "voice_lexicon.py"):
        src_txt = (Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / mod_name).read_text(encoding="utf-8")
        for node in _ast.walk(_ast.parse(src_txt)):
            if isinstance(node, _ast.Import):
                assert not any("trading" in (a.name or "") for a in node.names)
            elif isinstance(node, _ast.ImportFrom):
                assert "trading" not in (node.module or "")

    # 2) customVocabulary 仅含代码/名称与交易术语（无数量/金额），且受 max_terms 约束
    vocab = voice_lexicon.build_stock_custom_vocabulary(engine, context={"page": "stock", "symbol": "SPCX"}, max_terms=64)
    assert "SPCX" in vocab and "SpaceX" in vocab and "限价" in vocab and len(vocab) <= 64
    assert voice_lexicon.normalize_voice_transcript("〖听写：旺财旺财，买入100股 Space X〗", "旺财旺财") == "买入100股 SpaceX"

    # 3) 口语裸限价精准提取 + 双裸数字拒猜 + 偏离超 15% 拦截 + 「最新价」强制实时 BBO
    tbl = load_company_names(Path(engine.cfg.company_names_path))
    p_bare = parse_voice_order("买100股SPCX，142", names=tbl)
    assert p_bare["ok"] is True and p_bare["payload"]["symbol"] == "SPCX" and p_bare["payload"]["limit_price"] == 142.0
    assert p_bare["payload"].get("_inferred_bare_limit") is True
    p_ambig = parse_voice_order("买100股SPCX 142 145", names=tbl)
    assert p_ambig["ok"] is False, "双裸数字歧义严禁乱猜限价"

    monkeypatch.setattr(voice_local_intent, "lookup_local_quote", lambda _e, _s: {"last": 140.0, "bid": 139.9, "ask": 140.1, "md_type": 1})
    r_dev = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="买100股SPCX，250"))
    assert r_dev["ok"] is False and "偏离参考价" in r_dev["message"]

    # 4) P0 云端授权统一门禁：关闭 cloud_direct_audio 或 local-fast 时零上游建连/外发
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyAdr30")
    save_wake_config(Path(engine.cfg.data_dir), {"cloud_direct_audio": False})
    tk0 = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with pytest.raises(WebSocketDisconnect) as exc_deny:
        with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk0}", headers={"Origin": "http://testserver"}):
            pass
    assert exc_deny.value.code == 4403

    save_wake_config(Path(engine.cfg.data_dir), {"cloud_direct_audio": True})
    tk_loc = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with pytest.raises(WebSocketDisconnect) as exc_loc:
        with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk_loc}&provider=local-fast", headers={"Origin": "http://testserver"}):
            pass
    assert exc_loc.value.code == 4403

    # 5) /api/ai/transcribe-ws 流式 PCM -> interim -> commit -> <5ms order_preview + cancel 销毁脏连接防串音 + 超时回落
    asyncio.run(voice_live_stt._WARM_POOL.clear_all())
    upstream_log: list[dict] = []

    class _FakeUpstreamTranscribeWs:
        def __init__(self, *, final_text: str = "旺财旺财，买100股SPCX，142", stall: bool = False):
            self.final_text = final_text
            self.stall = stall
            self.closed = False
            self.sent: list[dict] = []
            self._q: asyncio.Queue = asyncio.Queue()
            self._setup_sent = False

        async def send(self, data: str):
            obj = json.loads(data)
            self.sent.append(obj)
            if "setup" in obj:
                self._setup_sent = True
                await self._q.put(json.dumps({"setupComplete": {}}))
            elif (obj.get("realtimeInput") or {}).get("audio"):
                await self._q.put(json.dumps({"serverContent": {"interimInputTranscription": {"text": "买100股SPCX"}}}))
            elif (obj.get("realtimeInput") or {}).get("audioStreamEnd") and not self.stall:
                await self._q.put(json.dumps({"serverContent": {"inputTranscription": {"text": self.final_text}, "turnComplete": True}}))

        async def recv(self):
            return await self._q.get()

        async def close(self):
            self.closed = True
            await self._q.put(None)

        def __aiter__(self):
            return self

        async def __anext__(self):
            item = await self._q.get()
            if item is None:
                raise StopAsyncIteration
            return item

    fake_sockets: list[_FakeUpstreamTranscribeWs] = []

    async def _fake_ws_connect(_url, **_kw):
        ws_u = _FakeUpstreamTranscribeWs()
        fake_sockets.append(ws_u)
        upstream_log.append({"created": len(fake_sockets)})
        return ws_u

    monkeypatch.setattr(voice_live_stt.websockets, "connect", _fake_ws_connect)
    monkeypatch.setattr(
        voice_local_intent,
        "build_ai_order_preview",
        lambda _e, payload, **_kw: (
            {"ok": True, "preview_id": "prv_adr30_1", "preview_ref": "prv_adr30_1", "message": "已弹出下单预览"},
            {"type": "ui_action", "open_order_preview": {"preview_id": "prv_adr30_1", "symbol": payload["symbol"]}},
        ),
    )

    tk_ok = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk_ok}", headers={"Origin": "http://testserver"}) as ws_c:
        # 5a) cancel 销毁已推流上游连接，严禁串入下一轮
        ws_c.send_json({"type": "start", "turn_id": "t_cancel", "mode": "dispatch", "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_bytes(b"\x01\x02" * 640)
        ws_c.send_json({"type": "cancel", "turn_id": "t_cancel"})
        # 5b) 正式下单轮次：流式 PCM -> interim -> commit -> fast_done(order_preview)
        ws_c.send_json({"type": "start", "turn_id": "t_order", "mode": "dispatch", "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_bytes(b"\x03\x04" * 640)
        ws_c.send_json({"type": "commit", "turn_id": "t_order", "context": {"page": "stock", "symbol": "SPCX"}})
        seen_types = []
        fast_payload = None
        for _ in range(8):
            ev = ws_c.receive_json()
            seen_types.append(ev.get("type"))
            if ev.get("type") == "fast_done":
                fast_payload = ev
                break
        assert fast_payload is not None, seen_types
        assert fast_payload["heard"] == "买100股SPCX，142"
        assert fast_payload["result"]["ok"] is True and fast_payload["result"]["status"] == "order_preview"
        assert fast_payload["result"]["preview_id"] == "prv_adr30_1"
    assert all(s.closed for s in fake_sockets[:1]), "cancel 后的上游连接必须立即关闭销毁"

    # 6) gemini_stream.py 终态预览工具单轮短路：只调 1 次 :streamGenerateContent，零第 2 轮重复上传音频
    stream_calls = {"n": 0}

    class _FakeOneRoundResp:
        status_code = 200
        def iter_lines(self):
            yield 'data: {"candidates":[{"content":{"parts":[{"functionCall":{"name":"prepare_order_preview","args":{"symbol":"SPCX","side":"BUY","qty":100,"order_type":"LMT","limit_price":142,"note":"买100股SPCX，142"}}}]}}]}'
        def read(self):
            return b""

    class _FakeOneRoundClient:
        def __init__(self, **_kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        @contextmanager
        def stream(self, _m, _u, **_kw):
            stream_calls["n"] += 1
            yield _FakeOneRoundResp()

    broker = app.state.ai_broker
    monkeypatch.setattr(gemini_live.httpx, "Client", _FakeOneRoundClient)
    monkeypatch.setattr(
        gemini_live,
        "_exec_tool_inproc",
        lambda _e, _n, ab, rid, _fn, _fa: (
            ab.push_event(rid, {"type": "ui_action", "open_order_preview": {"preview_id": "prv_short_1"}}),
            {"ok": True, "preview_id": "prv_short_1", "message": "已弹出 SPCX 买入预览窗"},
        )[1],
    )
    wav_raw = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 160
    sse_short = list(
        gemini_stream.stream_gemini_ask(
            "",
            audio={"mime_type": "audio/wav", "data": base64.b64encode(wav_raw).decode("ascii"), "bytes": len(wav_raw)},
            engine=engine,
            action_broker=broker,
        )
    )
    evs_short = [json.loads(ln[5:].strip()) for ln in sse_short if ln.startswith("data:")]
    assert stream_calls["n"] == 1, f"终态预览工具必须单轮短路，实测调用次数={stream_calls['n']}"
    assert any(e.get("type") == "ui_action" and e.get("open_order_preview") for e in evs_short)
    assert any(e.get("type") == "heard" and "SPCX" in e.get("text", "") for e in evs_short)
    assert any(e.get("type") == "done" for e in evs_short)
    # 词典在 RAM 压缩后不留 6KB 副本
    compacted = gemini_history._compact_thread_for_ram([{"role": "user", "parts": [{"text": "【股票中英实体词典】...\n【原生语音直通协议】..."}]}])
    assert compacted[0]["parts"][0]["text"] == "[原生语音指令]"

    # 7) Node VM 回归：voice-stream-stt.js 实时字幕防修正词截断 + 弹窗零 TTS 阻塞（A2）
    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const staticDir = process.argv[1];
function makeEl(id, tag) {
  const el = {
    id, tagName: tag || "DIV", hidden: false, disabled: false, value: "", textContent: "", _inner: "",
    checked: false, style: {}, children: [], parentNode: null, attrs: {}, listeners: {},
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, toggle(c, f) { if (f === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); } else if (f) this._s.add(c); else this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k] || ""; },
    removeAttribute(k) { delete this.attrs[k]; }, addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    appendChild(c) { c.parentNode = el; el.children.push(c); return c; }, removeChild(c) { el.children = el.children.filter(x => x !== c); return c; },
    closest() { return null; }, querySelector(sel) { const k = "_q_" + sel; if (!el[k]) el[k] = makeEl("", "DIV"); return el[k]; },
    querySelectorAll() { return []; }, remove() {}, focus() {}, getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  Object.defineProperty(el, "innerHTML", { get() { return el._inner; }, set(v) { el._inner = String(v || ""); } });
  return el;
}
const byId = {};
["ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-live-bar", "ai-composer-shell", "ai-model-main", "ai-model-sub", "ai-model-menu", "otMask"].forEach(id => { byId[id] = makeEl(id, "DIV"); });
let ttsCalls = 0, chimeCalls = 0, modalOpened = 0;
const sockets = [];
const win = {
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#stock/SPCX" },
  isSecureContext: true, innerWidth: 1440, innerHeight: 900,
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  WebSocket: class { constructor(u) { this.url = u; this.readyState = 1; this.sent = []; sockets.push(this); setTimeout(() => { if (this.onopen) this.onopen(); }, 5); } send(d) { this.sent.push(d); } close() { this.readyState = 3; } },
  AbortController: global.AbortController, TextDecoder: global.TextDecoder, Buffer: global.Buffer,
  Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob, console,
  setTimeout, clearTimeout, setInterval, clearInterval,
  DeskCore: { esc: s => String(s == null ? "" : s), csrfToken: () => "tok", pushEsc() {}, popEsc() {}, toast() {} },
  DeskAIWakeAudio: { playChime() { chimeCalls += 1; return true; } },
  DeskAITts: { isPlaying: () => false, isAutoEnabled: () => true, unlockAudio() {}, stop() {}, speak(_t, o) { ttsCalls += 1; if (o && o.onDone) o.onDone(); } },
  OrderModal: { openPreview() { modalOpened += 1; } },
  fetch: (url) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk_vm_30", gemini_ready: true }) }),
  addEventListener() {}, removeEventListener() {},
  document: { readyState: "complete", hidden: false, body: byId["ai-drawer"], getElementById: id => byId[id] || null, querySelector: () => null, querySelectorAll: () => [], createElement: tag => makeEl("", tag), addEventListener() {}, removeEventListener() {} },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
["ai-chat.js", "voice-stream-stt.js"].forEach(f => vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), win));

(async () => {
  // A) 修正词悬尾检测
  assert.strictEqual(win.DeskAIVoiceStream.isCorrectionCue("买100股SPCX，不对"), true);
  assert.strictEqual(win.DeskAIVoiceStream.isCorrectionCue("买100股SPCX，限价142"), false);

  // B) applyFastVoiceDispatch 命中下单预览弹窗时 0 次 TTS、立即轻提示音收口（A2）
  let doneOut = null;
  win.DeskAI.applyFastVoiceDispatch("买100股SPCX，142", {
    ok: true, tier: "tier0", status: "order_preview", reply: "已弹出 SPCX 预览", preview_ref: "prv_1",
    panel_action: { open_order_preview: { preview_id: "prv_1" } },
  }, { page: "stock", symbol: "SPCX" }, { onTurnDone: (d) => { doneOut = d; } });
  assert(doneOut && doneOut.ok && doneOut.hasModal === true);
  assert.strictEqual(ttsCalls, 0, "A2: 下单核对弹窗弹出后严禁触发 TTS 拖尾阻塞");
  assert(chimeCalls >= 1, "A2: 下单弹窗应播放轻提示音收口");

  // C) DeskAIVoiceStream 推流 -> interim -> commit 闭环
  let gotInterim = "";
  const turn = win.DeskAIVoiceStream.beginTurn({ mode: "dispatch", context: { page: "stock", symbol: "SPCX" }, onInterim: t => { gotInterim = t; } });
  turn.pushPcm(new Int16Array(640));
  const pCommit = turn.commit({ context: { page: "stock", symbol: "SPCX" } });
  await new Promise(r => setTimeout(r, 25));
  const sock = sockets[sockets.length - 1];
  sock.onmessage({ data: JSON.stringify({ type: "interim", turn_id: turn.turnId, text: "买100股SPCX" }) });
  sock.onmessage({ data: JSON.stringify({ type: "fast_done", turn_id: turn.turnId, heard: "买100股SPCX，142", result: { ok: true, status: "order_preview" } }) });
  const cRes = await pCommit;
  assert.strictEqual(gotInterim, "买100股SPCX");
  assert(cRes && cRes.viaWs === true && cRes.type === "fast_done");
  win.DeskAIVoiceStream.close();
  console.log("ADR0030_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ADR0030_VM_OK" in proc.stdout


def test_adr0030_dual_review_fixes_regression(engine, monkeypatch):
    """回归覆盖 L 级双盲审核心加固项（B-F1/C-F1 兜底不丢结果、B-F7 冻结权限、B-F8/C-F5 无报价拒猜、B-F9 坏帧中止、B-F12 去重、B-F13 热股隔离）。"""
    import asyncio
    from fastapi.testclient import TestClient
    from ibkr_engine import gemini_live, voice_lexicon, voice_live_stt, voice_local_intent
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.voice_wake import save_wake_config
    from ibkr_engine.web.app import create_app

    # 1) B-F8 / C-F5：无本地参考价时裸数字限价 fail-closed，且票据入口 parse_voice_order_ticket 同步受保护
    monkeypatch.setattr(voice_local_intent, "lookup_local_quote", lambda _e, _s: None)
    r_noq = asyncio.run(voice_local_intent.dispatch_local_fixed_intent(engine, utterance="买100股SPCX，142"))
    assert r_noq["ok"] is False and "无有效参考价" in r_noq["message"]
    r_tk_noq = engine.parse_voice_order_ticket("买100股SPCX，142")
    assert r_tk_noq["ok"] is False and "无有效参考价" in r_tk_noq["message"]

    # 2) B-F13：IBKR_VOICE_VOCAB_HOT_ONLY=1 时，HTTP 降级词典提示词同样剔除私有持仓标的
    monkeypatch.setenv("IBKR_VOICE_VOCAB_HOT_ONLY", "1")
    monkeypatch.setattr(voice_lexicon, "_collect_priority_symbols", lambda *_a, **_kw: ["ZZPRIV"])
    hot_prompt = voice_lexicon.build_stock_voice_lexicon_prompt(engine, context={"page": "positions", "symbol": ""}, transcribe_only=True)
    assert "ZZPRIV" not in hot_prompt and "SPCX" in hot_prompt
    monkeypatch.delenv("IBKR_VOICE_VOCAB_HOT_ONLY", raising=False)

    # 3) B-F1/C-F1（上游 WS 异常自动回落 HTTP 并真实送达 fast_done）+ B-F7（权限/标的防篡改）+ B-F9（坏帧拒派）+ B-F12（turn_id 去重）
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyDualFix")
    save_wake_config(Path(engine.cfg.data_dir), {"cloud_direct_audio": True})
    asyncio.run(voice_live_stt._WARM_POOL.clear_all())
    asyncio.run(voice_live_stt._TURN_DEDUP.clear())

    async def _boom_ws(*_a, **_kw):
        raise RuntimeError("upstream_down")

    async def _ok_http_fb(*_a, **_kw):
        return {"ok": True, "text": "买100股SPCX，限价142", "model": "gemini-3.5-transcribe", "fallback": True}

    dispatch_cnt = {"n": 0}
    monkeypatch.setattr(voice_live_stt.websockets, "connect", _boom_ws)
    monkeypatch.setattr(voice_live_stt, "transcribe_pcm_fast_fallback", _ok_http_fb)
    monkeypatch.setattr(
        voice_local_intent,
        "build_ai_order_preview",
        lambda _e, payload, **_kw: (
            dispatch_cnt.__setitem__("n", dispatch_cnt["n"] + 1) or {"ok": True, "preview_id": "prv_fb_1", "preview_ref": "prv_fb_1", "message": "已弹出"},
            {"type": "ui_action", "open_order_preview": {"preview_id": "prv_fb_1", "symbol": payload["symbol"]}},
        ),
    )

    tk = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk}", headers={"Origin": "http://testserver"}) as ws_c:
        # 3a) 上游 WS 抛异常 -> 仍正常回落 HTTP 并返回 fast_done（B-F1/C-F1）
        ws_c.send_json({"type": "start", "turn_id": "t_fb_1", "mode": "dispatch", "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_bytes(b"\x01\x02" * 800)
        ws_c.send_json({"type": "commit", "turn_id": "t_fb_1", "context": {"page": "stock", "symbol": "SPCX"}})
        ev1 = ws_c.receive_json()
        ev2 = ws_c.receive_json()
        final_ev = ev2 if ev2.get("type") == "fast_done" else ev1
        assert final_ev.get("type") == "fast_done" and final_ev["result"]["preview_id"] == "prv_fb_1"
        assert dispatch_cnt["n"] == 1

        # 3b) B-F12：重复提交同一 turn_id 直接回放缓存结果，不二次触发 dispatch
        ws_c.send_json({"type": "start", "turn_id": "t_fb_1", "mode": "dispatch", "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_json({"type": "commit", "turn_id": "t_fb_1", "context": {"page": "stock", "symbol": "SPCX"}})
        ev_dup = ws_c.receive_json()
        assert ev_dup.get("type") == "fast_done" and dispatch_cnt["n"] == 1

        # 3c) B-F7：commit 阶段试图篡改标的或放宽 read_only 必须被 fatal_only 拦截
        ws_c.send_json({"type": "start", "turn_id": "t_tamper", "mode": "dispatch", "read_only": True, "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_json({"type": "commit", "turn_id": "t_tamper", "read_only": False, "context": {"page": "stock", "symbol": "SPCX"}})
        ev_t = ws_c.receive_json()
        assert ev_t.get("type") == "error" and ev_t.get("fatal_only") is True

        # 3d) B-F9：奇数字节坏帧作废整轮，commit 返回 fatal_only 错误禁止派发
        ws_c.send_json({"type": "start", "turn_id": "t_bad", "mode": "dispatch", "context": {"page": "stock", "symbol": "SPCX"}})
        ws_c.send_bytes(b"\x01\x02\x03")
        ws_c.send_json({"type": "commit", "turn_id": "t_bad", "context": {"page": "stock", "symbol": "SPCX"}})
        ev_b = ws_c.receive_json()
        assert ev_b.get("type") == "error" and ev_b.get("fatal_only") is True


def test_transcribe_live_generation_complete_and_wake_recovery_regression(engine, monkeypatch):
    """回归覆盖：1) Gemini Transcribe Live 真实 generationComplete/ACTIVITY_END 协议与 commit 前已完结竞态零超时直通；
    2) 前端 commit_timeout 发 cancel+重臂空闲回收、点报错气泡不退出宠物模式、AGC 底噪防 12s 假聆听失聪、KWS epoch 自愈。
    """
    import asyncio
    from fastapi.testclient import TestClient
    from ibkr_engine import gemini_live, voice_lexicon, voice_live_stt
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.voice_wake import save_wake_config
    from ibkr_engine.web.app import create_app

    # 1) 真实 Gemini Transcribe Live 报文（无 turnComplete / 无 finished:true，仅 generationComplete + ACTIVITY_END）
    #    与 commit 到达前上游 VAD 已提前发完转写的竞态，均须零超时、零 HTTP 回退直接返回 fast_done -> #stock/NVDA
    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    monkeypatch.setattr(gemini_live, "get_gemini_api_key", lambda: "AIzaFakeKeyGenComplete")
    save_wake_config(Path(engine.cfg.data_dir), {"cloud_direct_audio": True})
    asyncio.run(voice_live_stt._WARM_POOL.clear_all())
    asyncio.run(voice_live_stt._TURN_DEDUP.clear())

    fallback_called = {"n": 0}

    async def _forbid_http_fb(*_a, **_kw):
        fallback_called["n"] += 1
        return {"ok": False, "text": "", "error": "should_not_fallback"}

    monkeypatch.setattr(voice_live_stt, "transcribe_pcm_fast_fallback", _forbid_http_fb)
    monkeypatch.setattr(voice_live_stt, "UPSTREAM_FINAL_TIMEOUT_SEC", 1.2)

    mode_seq = ["after_end", "before_commit", "activity_end_first", "two_seg_direct_pcm"]

    class _RealWireTranscribeWs:
        def __init__(self, mode: str):
            self.mode = mode
            self.closed = False
            self._q: asyncio.Queue = asyncio.Queue()
            self._audio_cnt = 0

        async def send(self, data: str):
            obj = json.loads(data)
            if "setup" in obj:
                await self._q.put(json.dumps({"setupComplete": {}}))
            elif (obj.get("realtimeInput") or {}).get("audio"):
                self._audio_cnt += 1
                if self.mode in {"before_commit", "two_seg_direct_pcm"} and self._audio_cnt == 1:
                    await self._q.put(json.dumps({"serverContent": {}, "voiceActivity": {"type": "ACTIVITY_START"}}))
                    await self._q.put(json.dumps({"serverContent": {"inputTranscription": {"text": "打开股票 N V D A 。"}}}))
                    await self._q.put(json.dumps({"serverContent": {"generationComplete": True}}))
                    await self._q.put(json.dumps({"serverContent": {}, "voiceActivity": {"type": "ACTIVITY_END"}}))
            elif (obj.get("realtimeInput") or {}).get("audioStreamEnd"):
                if self.mode == "after_end":
                    await self._q.put(json.dumps({"serverContent": {"inputTranscription": {"text": "打开 N V D A 。"}}}))
                    await self._q.put(json.dumps({"serverContent": {"generationComplete": True}}))
                    await self._q.put(json.dumps({"serverContent": {}, "voiceActivity": {"type": "ACTIVITY_END"}}))
                elif self.mode == "activity_end_first":
                    # F2 回归：ACTIVITY_END 先于最终 inputTranscription + generationComplete 到达，不得早退
                    await self._q.put(json.dumps({"serverContent": {}, "voiceActivity": {"type": "ACTIVITY_END"}}))
                    await self._q.put(json.dumps({"serverContent": {"inputTranscription": {"text": "打开 S P C X 。"}}}))
                    await self._q.put(json.dumps({"serverContent": {"generationComplete": True}}))
                # two_seg_direct_pcm：二段音频直发后上游卡死无响应，不得复用旧段，须回退 HTTP 完整录音

        async def recv(self):
            return await self._q.get()

        async def close(self):
            self.closed = True
            await self._q.put(None)

        def __aiter__(self):
            return self

        async def __anext__(self):
            item = await self._q.get()
            if item is None:
                raise StopAsyncIteration
            return item

    async def _wire_ws_connect(_url, **_kw):
        m = mode_seq.pop(0) if mode_seq else "after_end"
        return _RealWireTranscribeWs(m)

    monkeypatch.setattr(voice_live_stt.websockets, "connect", _wire_ws_connect)
    # 词表默认容量升级，且逐字母拼读合并生效
    assert voice_lexicon.normalize_voice_transcript("打开 N V D A 。", "旺财旺财") == "打开 NVDA 。"
    assert voice_lexicon.normalize_voice_transcript("打开 S P C X", "旺财旺财") == "打开 SPCX"

    tk = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk}", headers={"Origin": "http://testserver"}) as ws_c:
        # 1a) audioStreamEnd 后收到 generationComplete + ACTIVITY_END（无 turnComplete）
        ws_c.send_json({"type": "start", "turn_id": "t_gc_1", "mode": "dispatch", "context": {"page": "positions", "symbol": ""}})
        ws_c.send_bytes(b"\x01\x02" * 640)
        ws_c.send_json({"type": "commit", "turn_id": "t_gc_1", "context": {"page": "positions", "symbol": ""}})
        got_1 = None
        for _ in range(8):
            ev = ws_c.receive_json()
            if ev.get("type") == "fast_done":
                got_1 = ev
                break
        assert got_1 is not None and got_1["result"]["ok"] is True
        assert got_1["result"]["panel_action"]["navigate"] == "#stock/NVDA"

        # 1b) commit 到达前上游 VAD 已提前发完 inputTranscription + generationComplete + ACTIVITY_END
        ws_c.send_json({"type": "start", "turn_id": "t_gc_2", "mode": "dispatch", "context": {"page": "positions", "symbol": ""}})
        ws_c.send_bytes(b"\x03\x04" * 640)
        import time as _t
        _t.sleep(0.08)
        ws_c.send_json({"type": "commit", "turn_id": "t_gc_2", "context": {"page": "positions", "symbol": ""}})
        got_2 = None
        for _ in range(8):
            ev = ws_c.receive_json()
            if ev.get("type") == "fast_done":
                got_2 = ev
                break
        assert got_2 is not None and got_2["result"]["ok"] is True
        assert got_2["result"]["panel_action"]["navigate"] == "#stock/NVDA"

        # 1c) F2 回归：ACTIVITY_END 先于最终 inputTranscription 到达，不得早退截断，须收到 SPCX
        ws_c.send_json({"type": "start", "turn_id": "t_gc_3", "mode": "dispatch", "context": {"page": "positions", "symbol": ""}})
        ws_c.send_bytes(b"\x01\x02" * 640)
        ws_c.send_json({"type": "commit", "turn_id": "t_gc_3", "context": {"page": "positions", "symbol": ""}})
        got_3 = None
        for _ in range(8):
            ev = ws_c.receive_json()
            if ev.get("type") == "fast_done":
                got_3 = ev
                break
        assert got_3 is not None and got_3["result"]["ok"] is True
        assert got_3["result"]["panel_action"]["navigate"] == "#stock/SPCX"
    assert fallback_called["n"] == 0, f"真实流式转写不应回退 HTTP，实测回退次数={fallback_called['n']}"

    # 1d) F3 回归：前段完结后用户继续直发二段 PCM，二段未完结即 commit 且上游卡死 -> 必须回退完整录音 HTTP（绝不截断只发第一段）
    monkeypatch.setattr(voice_live_stt, "UPSTREAM_FINAL_TIMEOUT_SEC", 0.25)
    async def _ok_two_seg_fb(*_a, **_kw):
        fallback_called["n"] += 1
        return {"ok": True, "text": "打开 AAPL", "model": "gemini-3.5-transcribe", "fallback": True}
    monkeypatch.setattr(voice_live_stt, "transcribe_pcm_fast_fallback", _ok_two_seg_fb)
    tk2 = client.post("/api/ai/live-ticket", json={}, headers={"Origin": "http://testserver", "X-CSRF-Token": csrf}).json()["ticket"]
    with client.websocket_connect(f"/api/ai/transcribe-ws?ticket={tk2}", headers={"Origin": "http://testserver"}) as ws_c2:
        ws_c2.send_json({"type": "start", "turn_id": "t_gc_4", "mode": "dispatch", "context": {"page": "positions", "symbol": ""}})
        ws_c2.send_bytes(b"\x01\x02" * 640)
        import time as _t2
        _t2.sleep(0.06)
        # 第二段 PCM 直发至已建连上游后立即 commit，且上游不再回 seg_done
        ws_c2.send_bytes(b"\x05\x06" * 640)
        ws_c2.send_json({"type": "commit", "turn_id": "t_gc_4", "context": {"page": "positions", "symbol": ""}})
        got_4 = None
        for _ in range(8):
            ev = ws_c2.receive_json()
            if ev.get("type") == "fast_done":
                got_4 = ev
                break
        assert got_4 is not None and got_4["result"]["panel_action"]["navigate"] == "#stock/AAPL"
    assert fallback_called["n"] == 1, "二段直发音频未完结时必须回退 HTTP 转写完整录音"

    # 2) Node VM 前端回归：commit_timeout 发 cancel、点报错气泡不退宠物模式、AGC 底噪防 12s 卡死、epoch 失步自愈
    node = shutil.which("node")
    assert node
    js = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const staticDir = process.argv[1];
const byId = {};
function makeEl(id, tag) {
  const el = {
    id, tagName: tag || "DIV", hidden: false, disabled: false, value: "", textContent: "", _inner: "",
    checked: false, style: {}, children: [], parentNode: null, attrs: {}, listeners: {},
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, toggle(c, f) { if (f === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); } else if (f) this._s.add(c); else this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k] || ""; },
    removeAttribute(k) { delete this.attrs[k]; }, addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    dispatch(t, ev) { (this.listeners[t] || []).forEach(fn => fn(ev || {})); },
    appendChild(c) { c.parentNode = el; el.children.push(c); return c; }, removeChild(c) { el.children = el.children.filter(x => x !== c); return c; },
    closest() { return null; }, querySelector(sel) { const k = "_q_" + sel; if (!el[k]) el[k] = makeEl("", "DIV"); return el[k]; },
    querySelectorAll() { return []; }, remove() {}, focus() {}, getBoundingClientRect() { return { left: 0, top: 0, right: 56, bottom: 56, width: 56, height: 56 }; },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return el._inner; },
    set(v) {
      el._inner = String(v || "");
      const re = /id="([^"]+)"/g;
      let m;
      while ((m = re.exec(el._inner))) { if (!byId[m[1]]) byId[m[1]] = makeEl(m[1], "DIV"); }
    },
  });
  return el;
}
["ai-mask", "ai-drawer", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-live-bar", "ai-composer-shell", "ai-dock", "otMask"].forEach(id => { byId[id] = makeEl(id, "DIV"); });
byId["ai-mask"].hidden = true;
const sockets = [];
class FakeWS {
  constructor(u) { this.url = u; this.readyState = 1; this.sent = []; sockets.push(this); setTimeout(() => { if (this.onopen) this.onopen(); }, 2); }
  send(d) { this.sent.push(d); }
  close() { this.readyState = 3; }
}
let petCollapsedCalls = [];
const win = {
  location: { hostname: "127.0.0.1", host: "127.0.0.1:8787", protocol: "http:", hash: "#positions" },
  isSecureContext: true, innerWidth: 1440, innerHeight: 900,
  localStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = String(v); }, removeItem(k) { delete this._m[k]; } },
  WebSocket: FakeWS,
  AudioContext: class { constructor() { this.state = "running"; this.sampleRate = 16000; this.currentTime = 0; } resume() { return Promise.resolve(); } close() { return Promise.resolve(); } createMediaStreamSource() { return { connect() {}, disconnect() {} }; } createGain() { return { gain: { value: 0 }, connect() {}, disconnect() {} }; } createScriptProcessor() { return { connect() {}, disconnect() {}, onaudioprocess: null }; } },
  navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getAudioTracks: () => [{ onended: null, stop() {} }], getTracks: () => [{ stop() {} }] }) }, permissions: { query: () => Promise.resolve({ state: "granted" }) } },
  AbortController: global.AbortController, TextDecoder: global.TextDecoder, Buffer: global.Buffer,
  Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView, Blob: global.Blob, console,
  setTimeout, clearTimeout, setInterval, clearInterval,
  DeskCore: { esc: s => String(s == null ? "" : s), csrfToken: () => "tok", pushEsc() {}, popEsc() {}, toast() {} },
  DeskAI: {
    getActiveProvider: () => "auto",
    canUseCloudDirectAudio: () => true,
    currentContext: () => ({ page: "positions", symbol: "" }),
    setPetCollapsed: (c, o) => petCollapsedCalls.push([c, o]),
    applyFastVoiceDispatch: () => {},
    sendPrompt: () => {},
    sendVoiceAudio: () => {},
    sendVoiceCommand: () => {},
    isBusy: () => false,
    isLiveOn: () => false,
    hasPendingConfirm: () => false,
    clearVoiceProbe: () => {},
  },
  DeskAILiveAudio: { _dsp: { StatefulDownsampler: class { push() { return []; } } } },
  DeskAITts: { isPlaying: () => false, stop() {} },
  fetch: (url) => {
    if (String(url).includes("/api/ai/wake-config")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, loopback_ok: true, config: { keyword: "旺财旺财", sensitivity: "mid", mode: "smart", reply_enabled: false, followup_enabled: false, cloud_direct_audio: true, auto_start: false }, kws_status: { ok: true, ready: true } }) });
    if (String(url).includes("/api/ai/wake-ticket")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "wk_vm_1" }) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, ticket: "tk_vm_1" }) });
  },
  addEventListener() {}, removeEventListener() {},
  document: {
    readyState: "complete", hidden: false, body: byId["ai-drawer"],
    getElementById: id => byId[id] || null,
    querySelector: () => null, querySelectorAll: () => [],
    createElement: tag => makeEl("", tag),
    addEventListener() {}, removeEventListener() {},
  },
};
win.window = win; win.globalThis = win;
vm.createContext(win);
["voice-stream-stt.js", "ai-wake-endpoint.js", "ai-wake-audio.js", "ai-wake-ui.js", "ai-wake.js"].forEach(f => {
  const code = fs.readFileSync(path.join(staticDir, f), "utf8");
  vm.runInContext(code.replace("var COMMIT_TIMEOUT_MS = 8500;", "var COMMIT_TIMEOUT_MS = 80;"), win);
});

(async () => {
  // A) DeskAIVoiceStream commit_timeout 必须发 cancel 并透传 heard
  const turn = win.DeskAIVoiceStream.beginTurn({ mode: "dispatch", context: { page: "positions", symbol: "" } });
  await new Promise(r => setTimeout(r, 15));
  const stSock = sockets[sockets.length - 1];
  stSock.onmessage({ data: JSON.stringify({ type: "interim", turn_id: turn.turnId, text: "打开 NVDA" }) });
  const cRes = await turn.commit({ context: { page: "positions", symbol: "" } });
  assert.strictEqual(cRes.viaWs, false);
  assert.strictEqual(cRes.commitSent, true);
  assert.strictEqual(cRes.heard, "打开 NVDA");
  assert(stSock.sent.some(x => typeof x === "string" && x.includes('"type":"cancel"') && x.includes(turn.turnId)), "commit_timeout 必须向后端发送 cancel");
  win.DeskAIVoiceStream.close();

  // B) 点击报错气泡不退出宠物模式（保持 petMode === true）
  await win.DeskAIWake.init({ autoStart: false });
  await win.DeskAIWake.start();
  const wkSock = sockets[sockets.length - 1];
  wkSock.onmessage({ data: JSON.stringify({ type: "ready", keyword: "旺财旺财", sensitivity: "mid" }) });
  win.DeskAIWake.enterPetMode("旺财待命中", 0);
  win.DeskAIWake.showPetBubble("语音识别响应超时，请重说", 4800, true);
  assert.strictEqual(win.DeskAIWake.isPetMode(), true);
  byId["ai-wake-pet-bub"].dispatch("click");
  assert.strictEqual(win.DeskAIWake.isPetMode(), true, "点击报错气泡绝不能隐藏旺财退出宠物模式");
  assert.strictEqual(win.DeskAIWake.getState(), "standby");

  // C) F4 回归：KWS epoch 严格单调——过期旧代 wake 绝不触发误唤醒或回退 wsEpoch，超时未收 reset_ok 时重发 reset 同步，收到 reset_ok 后新代正常唤醒
  const vmDate = vm.runInContext("Date", win);
  const origNow = vmDate.now;
  let fakeNow = origNow();
  vmDate.now = () => fakeNow;
  win.DeskAIWake.syncAvoidance();
  win.DeskAIWake._feedTestPcm(new Int16Array(640).buffer, 0.01);
  wkSock.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", epoch: 0, end_sample: 640 }) });
  assert.strictEqual(win.DeskAIWake.getState(), "listening");
  byId["ai-wake-wave-cancel"].dispatch("click");
  assert.strictEqual(win.DeskAIWake.getState(), "standby");
  const sentBefore = wkSock.sent.length;
  fakeNow += 2000;
  // 迟到的旧代 epoch=0 wake 必须被丢弃，同时触发单调递增的 reset(epoch=2)
  wkSock.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", epoch: 0, end_sample: 640 }) });
  assert.strictEqual(win.DeskAIWake.getState(), "standby", "过期旧代 wake 绝不能触发误唤醒");
  assert(wkSock.sent.slice(sentBefore).some(x => typeof x === "string" && x.includes('"type":"reset"') && x.includes('"epoch":2')), "epoch 失步超时应重发单调递增 reset");
  // 收到 reset_ok(epoch=2) 后，新代 wake(epoch=2) 正常进入 listening
  wkSock.onmessage({ data: JSON.stringify({ type: "reset_ok", epoch: 2 }) });
  wkSock.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", epoch: 2, end_sample: 640 }) });
  assert.strictEqual(win.DeskAIWake.getState(), "listening", "reset_ok 对齐后新代 wake 应正常进入 listening");

  // D) F5 & F7 回归：
  // D1) F5：前段峰值 0.18，后续用户仍以低音量(含起伏 0.035~0.062 或平稳 0.050 >= dynVad 0.045)连续拼读且字幕停滞 -> 绝不误切
  assert.strictEqual(
    win.DeskAIWakeAudio.isInterimStagnant({
      hasDraft: true, changedAt: fakeNow - 1800, lastSpeechAt: fakeNow - 100, now: fakeNow, startAt: fakeNow - 2400,
      recentRms: [0.035, 0.058, 0.042, 0.062, 0.038, 0.055, 0.044, 0.060, 0.036, 0.057, 0.041, 0.059, 0.039, 0.054, 0.045, 0.058],
      effVad: 0.045, peakRms: 0.18,
    }),
    false,
    "F5: 低音量起伏续说拼读期间不得被误切"
  );
  assert.strictEqual(
    win.DeskAIWakeAudio.isInterimStagnant({
      hasDraft: true, changedAt: fakeNow - 1800, lastSpeechAt: fakeNow - 80, now: fakeNow, startAt: fakeNow - 2400,
      recentRms: new Array(16).fill(0.05),
      effVad: 0.045, peakRms: 0.18,
    }),
    false,
    "F5: 平稳 0.050 持续有效语音拼读期间不得被误切"
  );
  // D2) F7：中等语音峰值(0.10) + AGC 抬升恒定底噪(0.032) + 无 interim 字幕 -> 仍应在 <2s 内识别稳定底噪并断句，不卡 12s
  const medBuf = new Int16Array(640).buffer;
  const humBuf = new Int16Array(640).buffer;
  for (let i = 0; i < 10; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(medBuf, 0.10); }
  for (let i = 0; i < 36; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(humBuf, 0.032); }
  await new Promise(r => setTimeout(r, 160));
  assert.notStrictEqual(win.DeskAIWake.getState(), "listening", "F7: 中等峰值+AGC 0.032 恒定底噪且无字幕时不得卡死在 listening");

  // E) 安静房间说完半截话（"打开"）停顿 1.2s（rms=0.002）绝不能被误判为平稳底噪截断
  assert.strictEqual(
    win.DeskAIWakeAudio.isInterimStagnant({
      hasDraft: true, changedAt: fakeNow - 1200, lastSpeechAt: fakeNow - 1200, now: fakeNow, startAt: fakeNow - 1800,
      recentRms: new Array(32).fill(0.002), effVad: 0.022, peakRms: 0.12, silMs: 2200,
    }),
    false,
    "安静房间半截话停顿 1.2s 绝不能误触发 steadyNoise 截断"
  );
  // F3: effVad=0.022 下连续 32 帧 0.020 环境音(低于 VAD 阈值)不得触发 steadyNoise，须遵守 2200ms 语义断句窗
  assert.strictEqual(
    win.DeskAIWakeAudio.isInterimStagnant({
      hasDraft: true, changedAt: fakeNow - 1280, lastSpeechAt: fakeNow - 1280, now: fakeNow, startAt: fakeNow - 1800,
      recentRms: new Array(32).fill(0.020), effVad: 0.022, peakRms: 0.12, silMs: 2200,
    }),
    false,
    "F3: 低于 effVad(0.022) 的 0.020 平稳静音不得绕过 2200ms 语义断句窗"
  );
  // E2) 刚唤醒后首 120ms 出现 2 帧尾音毛刺(rms=0.03)，随后安静思考 1.6s，必须保持 listening 等用户开口
  win.DeskAIWake.syncAvoidance();
  byId["ai-wake-wave-cancel"].dispatch("click");
  assert.strictEqual(win.DeskAIWake.getState(), "standby");
  const lastReset = wkSock.sent.filter(x => typeof x === "string" && x.includes('"type":"reset"')).map(x => JSON.parse(x)).pop();
  const nextEp = lastReset ? Number(lastReset.epoch) : 3;
  wkSock.onmessage({ data: JSON.stringify({ type: "reset_ok", epoch: nextEp }) });
  fakeNow += 1000;
  win.DeskAIWake._feedTestPcm(new Int16Array(640).buffer, 0.004);
  wkSock.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", epoch: nextEp, end_sample: 640 }) });
  assert.strictEqual(win.DeskAIWake.getState(), "listening");
  for (let i = 0; i < 2; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(medBuf, 0.030); }
  for (let i = 0; i < 40; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(humBuf, 0.002); }
  await new Promise(r => setTimeout(r, 160));
  assert.strictEqual(win.DeskAIWake.getState(), "listening", "唤醒尾音毛刺 + 安静思考 1.6s 不得提前按默认静音窗空指令早退");

  // F2: 真实监听定时器下，流式字幕返回未完词「打开」后安静停顿 2000ms（越过旧 1800ms draftFresh 上限）仍须保持 listening
  {
    win.DeskAIWake._feedTestPcm(new Int16Array(640).buffer, 0.004);
    byId["ai-wake-wave-cancel"].dispatch("click");
    const lastReset2 = wkSock.sent.filter(x => typeof x === "string" && x.includes('"type":"reset"')).map(x => JSON.parse(x)).pop();
    const nextEp2 = lastReset2 ? Number(lastReset2.epoch) : 4;
    wkSock.onmessage({ data: JSON.stringify({ type: "reset_ok", epoch: nextEp2 }) });
    fakeNow += 1000;
    wkSock.onmessage({ data: JSON.stringify({ type: "wake", keyword: "旺财旺财", epoch: nextEp2, end_sample: 640 }) });
    await new Promise(r => setTimeout(r, 30));
    const stSockF2 = sockets.filter(s => String(s.url).includes("/api/ai/transcribe-ws")).pop();
    assert(stSockF2, "F2: 应建立活跃的 transcribe-ws 连接");
    const startFrame = stSockF2.sent.filter(x => typeof x === "string" && x.includes('"type":"start"')).map(x => JSON.parse(x)).pop();
    assert(startFrame && startFrame.turn_id, "F2: 应发送 start 帧并带 turn_id");
    for (let i = 0; i < 6; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(medBuf, 0.08); }
    stSockF2.onmessage({ data: JSON.stringify({ type: "interim", turn_id: startFrame.turn_id, text: "打开" }) });
    for (let i = 0; i < 50; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(humBuf, 0.020); }
    await new Promise(r => setTimeout(r, 160));
    assert.strictEqual(win.DeskAIWake.getState(), "listening", "F2: 「打开」停顿 2000ms 且环境音 0.020 时仍须保持 listening（兑现 2200ms 窗口）");
    for (let i = 0; i < 4; i++) { fakeNow += 40; win.DeskAIWake._feedTestPcm(medBuf, 0.08); }
    await new Promise(r => setTimeout(r, 140));
    assert.strictEqual(win.DeskAIWake.getState(), "listening", "F2: 停顿 2000ms 后继续说话不得中断");
  }
  vmDate.now = origNow;
  win.DeskAIWake.stop();
  win.DeskAIVoiceStream.close();
  console.log("WAKE_RECOVERY_VM_OK");
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", js, str(STATIC)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "WAKE_RECOVERY_VM_OK" in proc.stdout







