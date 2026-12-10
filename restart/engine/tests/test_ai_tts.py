"""AI 自然女声 TTS 路由与合成器回归测试（鉴权/CSRF、Gemini Aoede WAV/PCM 封装、edge-tts 回退、缓存）。"""

from __future__ import annotations

import asyncio
import base64
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ibkr_engine import ai_tts
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app


def test_ai_tts_route_requires_csrf_and_respects_local_fast(engine, monkeypatch):
    engine.start()
    client = TestClient(create_app(engine))
    called = []

    async def _boom(*args, **kwargs):
        called.append((args, kwargs))
        return {"ok": True, "audio": b"RIFF1234WAVE", "mime_type": "audio/wav", "provider": "gemini", "voice": "Aoede"}

    orig_synth = ai_tts.synthesize_female_tts
    monkeypatch.setattr(ai_tts, "synthesize_female_tts", _boom)

    # 1) 浏览器同源请求缺 CSRF 必须 403 且绝不发起外呼
    r403 = client.post("/api/ai/tts", json={"text": "测试播报"}, headers={"Origin": "http://testserver"})
    assert r403.status_code == 403
    assert called == []

    # 2) local-fast 纯离线模式传 allow_cloud=False
    tok = panel_csrf_token(engine)
    monkeypatch.setattr(ai_tts, "synthesize_female_tts", orig_synth)
    r_off = client.post(
        "/api/ai/tts",
        json={"text": "闪迪最新价 91.25 美元。", "provider": "local-fast"},
        headers={"X-CSRF-Token": tok, "Origin": "http://testserver"},
    )
    assert r_off.status_code == 200
    assert r_off.json()["ok"] is False and r_off.json()["fallback"] == "browser"


def test_ai_tts_gemini_aoede_pcm_wrap_cache_and_edge_fallback(engine, monkeypatch):
    ai_tts.clear_tts_cache()
    pcm_raw = b"\x00\x01" * 160
    b64_pcm = base64.b64encode(pcm_raw).decode("ascii")
    posts = []

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            posts.append((url, kwargs["json"]))
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "steps": [
                        {
                            "type": "model_output",
                            "content": [{"type": "audio", "mime_type": "audio/l16;rate=24000", "data": b64_pcm}],
                        }
                    ]
                },
            )

    monkeypatch.setattr(ai_tts, "get_gemini_api_key", lambda: "test-key")
    monkeypatch.setattr(ai_tts, "_resolve_external_proxy", lambda: None)
    monkeypatch.setattr(ai_tts.httpx, "AsyncClient", _MockClient)

    res1 = asyncio.run(ai_tts.synthesize_female_tts("**SNDK** 现价 $91.25。"))
    assert res1["ok"] is True
    assert res1["provider"] == "gemini-3.8-flash-lite-tts"
    assert res1["voice"] == "Aoede"
    assert res1["mime_type"] == "audio/wav"
    assert res1["audio"].startswith(b"RIFF") and b"WAVE" in res1["audio"][:16]
    assert posts[0][1]["store"] is False
    assert posts[0][1]["generation_config"]["speech_config"] == [{"voice": "Aoede"}]

    # 二次同文本命中 LRU 缓存，不重复外呼
    res2 = asyncio.run(ai_tts.synthesize_female_tts("**SNDK** 现价 $91.25。"))
    assert res2.get("cached") is True and len(posts) == 1

    # Gemini 失败时优雅回退 edge-tts 晓晓神经女声
    ai_tts.clear_tts_cache()
    monkeypatch.setattr(ai_tts, "get_gemini_api_key", lambda: "")

    async def _fake_edge(text: str, *, voice: str = ai_tts.DEFAULT_EDGE_TTS_VOICE, timeout_sec: float = 10.0):
        return {"ok": True, "audio": b"ID3FAKE_MP3", "mime_type": "audio/mpeg", "provider": "edge-tts", "voice": voice}

    monkeypatch.setattr(ai_tts, "_try_edge_tts", _fake_edge)
    engine.start()
    client = TestClient(create_app(engine))
    tok = panel_csrf_token(engine)
    r_mp3 = client.post(
        "/api/ai/tts",
        json={"text": "闪迪最新价 91.25 美元。", "provider": "auto"},
        headers={"X-CSRF-Token": tok, "Origin": "http://testserver"},
    )
    assert r_mp3.status_code == 200
    assert r_mp3.headers["content-type"].startswith("audio/mpeg")
    assert r_mp3.headers["x-tts-provider"] == "edge-tts"
    assert r_mp3.content == b"ID3FAKE_MP3"

    # 缓存容量升级至 48 条；且 edge-tts 回退音频绝不污染 Aoede 主键，Gemini 恢复后立即重新命中 Aoede
    assert ai_tts._CACHE_MAX_ITEMS == 48
    assert ("Aoede", "闪迪最新价 91.25 美元。") not in ai_tts._TTS_CACHE
    monkeypatch.setattr(ai_tts, "get_gemini_api_key", lambda: "test-key")
    res_recovered = asyncio.run(ai_tts.synthesize_female_tts("闪迪最新价 91.25 美元。"))
    assert res_recovered["ok"] is True
    assert res_recovered["voice"] == "Aoede"
    assert res_recovered["provider"] == "gemini-3.8-flash-lite-tts"
    assert ("Aoede", "闪迪最新价 91.25 美元。") in ai_tts._TTS_CACHE
