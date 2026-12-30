"""向导里的旺财：只填不存；密钥不外发；模型乱答时只留认得出的。"""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

from ibkr_engine import setup_assist
from tests.test_setup_wizard import FAKE_SECRET, clean_env, fresh  # noqa: F401

STATIC = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"


@pytest.fixture
def gemini(monkeypatch):
    """假的 Gemini：记下收到什么，按 replies 依次回答。"""
    seen, replies = [], []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = replies.pop(0)
        if status == 200:
            body = {"candidates": [{"content": {"parts": [{"text": body if isinstance(body, str) else json.dumps(body)}]}}]}
        return httpx.Response(status, json=body)

    real = httpx.AsyncClient
    monkeypatch.setattr(setup_assist.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), headers=kw["headers"]))
    monkeypatch.setattr(setup_assist.gemini_live, "get_gemini_api_key", lambda: FAKE_SECRET)
    return seen, replies


def _ask(client, status=200, **body):
    res = client.post("/api/setup/assist", json=body)
    assert res.status_code == status, res.text
    return res.json()


def test_fills_but_saves_nothing(fresh, gemini):
    _, _, client = fresh
    seen, replies = gemini
    before = client.get("/api/setup").json()
    replies.append((200, {"heard": "x", "reply": "", "fill": {
        "terminal": "tws", "account": "live", "timezone": "Asia/Shanghai", "features": {"grid": True, "nope": True, "ai": "yes"},
        "me": " 小王 ", "people": ["小李", "小李", "", 3, "长" * 30], "host": "192.0.2.1", "gemini-api-key": "abc"}}))
    out = _ask(client, step="gateway", text="用 TWS 登录实盘，人在上海", form={"terminal": "ibgateway"})
    assert out["heard"] == "用 TWS 登录实盘，人在上海"
    assert out["fill"] == {"settings": {"terminal": "tws", "port": 7496, "timezone": "Asia/Shanghai"}, "features": {"grid": True}, "me": "小王", "people": ["小李"]}
    after = client.get("/api/setup").json()
    assert (after["settings"], after["features"]) == (before["settings"], before["features"])
    sent = seen[0].content.decode()
    assert FAKE_SECRET not in sent and FAKE_SECRET not in str(seen[0].url) and "U000" not in sent


@pytest.mark.parametrize("raw", [None, [], {"port": 22}, {"port": "8787"}, {"port": "４００１"}, {"timezone": "Mars/One"}, {"features": ["ai"]}, {"terminal": "excel"}, {"people": "小李"}])
def test_nonsense_is_dropped(fresh, gemini, raw):
    _, _, client = fresh
    gemini[1].append((200, {"heard": "", "reply": "", "fill": raw}))
    assert _ask(client, step="gateway", text="随便")["fill"] == {"settings": {}, "features": {}, "me": "", "people": []}


def test_locked_items_are_not_filled(fresh, gemini, monkeypatch):
    _, _, client = fresh
    monkeypatch.setenv("IBKR_ENGINE_IB_PORT", "4002")
    monkeypatch.setenv("IBKR_ENGINE_FEATURE_GRID", "0")
    gemini[1].append((200, {"heard": "", "reply": "", "fill": {"account": "live", "features": {"grid": True}}}))
    fill = _ask(client, step="gateway", text="实盘，打开自动交易")["fill"]
    assert fill["settings"] == {} and fill["features"] == {}


@pytest.mark.parametrize("text", ["密钥是 AIzaFAKE0123456789abcdefghijk", "https://example.test/hook", "x" * 401])
def test_secrets_never_leave(fresh, gemini, caplog, text):
    _, _, client = fresh
    assert _ask(client, 400, step="push", text=text)["error"]
    assert not gemini[0] and text not in caplog.text


def test_audio_goes_in_one_call(fresh, gemini):
    _, _, client = fresh
    blob = base64.b64encode(b"\x1a\x45\xdf\xa3" + b"\0" * 4000).decode()
    gemini[1].append((200, {"heard": "下一步", "fill": {}, "reply": ""}))
    assert _ask(client, step="gateway", audio=blob, mime="audio/webm;codecs=opus")["heard"] == "下一步"
    assert json.loads(gemini[0][0].content)["contents"][0]["parts"][-1]["inlineData"] == {"mimeType": "audio/webm", "data": blob}
    for bad in ("", "!!", base64.b64encode(b"nope" * 999).decode()):
        _ask(client, 400, step="gateway", audio=bad)


def test_failures_are_plain_words(fresh, gemini, monkeypatch):
    _, _, client = fresh
    replies = gemini[1]
    replies += [(400, {"error": {"message": "API key not valid"}})]
    assert "密钥" in _ask(client, 400, text="你好")["error"]
    replies += [(503, {}), (200, {"heard": "", "fill": {}, "reply": "可以"})]
    assert _ask(client, text="你好")["reply"] == "可以"
    replies += [(429, {}), (429, {})]
    assert "等一会儿" in _ask(client, 400, text="你好")["error"]
    replies += [(200, "不是 JSON"), (200, "[]")]
    assert "再试一次" in _ask(client, 400, text="你好")["error"]
    monkeypatch.setattr(setup_assist.gemini_live, "get_gemini_api_key", lambda: "")
    assert "密钥" in _ask(client, 400, text="你好")["error"]


@pytest.mark.skipif(not shutil.which("node"), reason="没有 node")
def test_only_whole_phrases_move_the_wizard():
    """「下一步」「确认」只认整句，夹在别的话里不算；跟模型怎么答无关。"""
    said = ["下一步", "好，下一步。", "继续", "跳过", "上一步", "确认", "确认是实盘吗", "下一步是什么", "不要下一步", "确认下单"]
    code = "globalThis.window=globalThis;require(%s);console.log(JSON.stringify(%s.map(SetupAssist.order)))" % (json.dumps(str(STATIC / "setup-assist.js")), json.dumps(said))
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == ["next", "next", "next", "skip", "back", "confirm", "", "", "", ""]
