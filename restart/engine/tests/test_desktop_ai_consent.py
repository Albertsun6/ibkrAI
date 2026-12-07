"""桌面撤销或重发相同密钥时，旧的文字和实时语音会话不能继续外发。"""

import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from ibkr_engine import gemini_live
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app
from test_ai_live_audio_pipeline import _FakeGws


@pytest.mark.parametrize("reenable", [False, True])
def test_inflight_text_request_cannot_use_previous_consent(monkeypatch, reenable):
    key = "synthetic-consent-marker"
    monkeypatch.setenv("IBKR_ENGINE_DESKTOP", "1")
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", key)
    monkeypatch.setattr(gemini_live, "_resolve_external_proxy", lambda: None)
    posted = []
    original = httpx.Client

    def reply(request):
        posted.append(request.method)
        return httpx.Response(200, text='data: {"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}\n\n')

    monkeypatch.setattr(gemini_live.httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(reply), **kw))
    stream = gemini_live.stream_gemini_ask("合成的测试文本")
    next(stream)
    gemini_live.set_desktop_gemini_authorization("")
    if reenable:
        gemini_live.set_desktop_gemini_authorization(key)
    messages = [json.loads(item.removeprefix("data: ")) for item in stream]
    assert any("授权已改变" in item.get("error", "") for item in messages)
    assert not posted


def test_audio_sends_no_packets_after_revocation(engine, monkeypatch):
    key = "synthetic-voice-marker"
    monkeypatch.setenv("IBKR_ENGINE_DESKTOP", "1")
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", key)
    monkeypatch.setattr(gemini_live, "_resolve_external_proxy", lambda: None)
    monkeypatch.setattr(gemini_live, "resolve_live_model", AsyncMock(return_value="models/gemini-4-live"))
    upstream = _FakeGws()
    monkeypatch.setattr(gemini_live.websockets, "connect", AsyncMock(return_value=upstream))
    with TestClient(create_app(engine)) as client:
        ticket = client.post("/api/ai/live-ticket", json={}, headers={
            "Origin": "http://testserver", "X-CSRF-Token": panel_csrf_token(engine),
        }).json()["ticket"]
        with client.websocket_connect(f"/api/ai/live-ws?ticket={ticket}&audio=bin",
                                      headers={"Origin": "http://testserver"}) as ws:
            assert ws.receive_json()["type"] == "ready"
            gemini_live.set_desktop_gemini_authorization("")
            ws.send_bytes(b"\x00\x00" * 32)
            assert "授权已改变" in ws.receive_json()["error"]
    assert len(upstream.sent) == 1 and "setup" in upstream.sent[0]
    assert upstream.closed


def test_desktop_disabled_key_does_not_read_other_cli_or_keychain(monkeypatch):
    from ibkr_engine import secrets as store

    monkeypatch.setenv("IBKR_ENGINE_DESKTOP", "1")
    monkeypatch.delenv("IBKR_ENGINE_GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-cli-only")
    monkeypatch.setattr(store, "read_keychain", lambda *args: pytest.fail("不能访问旧钥匙串"))
    assert not gemini_live.get_gemini_api_key()
    monkeypatch.delenv("IBKR_ENGINE_DESKTOP")
    assert gemini_live.get_gemini_api_key() == "synthetic-cli-only"


def test_disabling_existing_verified_key_works_offline(tmp_path, monkeypatch):
    from ibkr_engine.desktop_state import DesktopState
    from test_desktop_app import Keys

    monkeypatch.setenv("IBKR_ENGINE_DESKTOP", "1")
    monkeypatch.setenv("IBKR_ENGINE_GEMINI_API_KEY", "synthetic-active-key")
    monkeypatch.setattr(httpx, "Client", lambda *args, **kw: pytest.fail("关闭授权不可依赖网络"))
    keys = Keys(gemini="synthetic-active-key")
    state = DesktopState(tmp_path, keys=keys)
    state.settings.update(cloud_ai=True, gemini_verified=True)
    state.configure_ai("", allow_account_data=False)
    assert state.get_key("gemini") and not state.settings["cloud_ai"]
    assert not json.loads(state.path.read_text())["cloud_ai"]
    assert not gemini_live.get_gemini_api_key()
