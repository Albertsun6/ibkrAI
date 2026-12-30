"""状态页展示 Grok Bot webhook URL，不展示密钥。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.grokbot import GROKBOT_URL_HINT
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
SECRET = "zzGroKKeyAlpha99zzGroKKeyOmega"
URL = "https://grokbot.example/hooks/ibkr-drafts"


def _status_block(html: str) -> str:
    return html[html.index('id="grokbot-box"') : html.index('id="api-health-box"')]


def _open(engine):
    engine.start()
    client = TestClient(create_app(engine))
    return client


def test_status_page_unconfigured_shows_hint(engine):
    client = _open(engine)
    page = client.get("/")
    assert page.status_code == 200
    block = _status_block(page.text)
    assert 'id="grokbot-box"' in block
    assert 'id="grokbot-configured">未配置<' in block
    assert 'id="grokbot-url">未配置<' in block
    assert 'id="grokbot-key">未配置<' in block
    assert GROKBOT_URL_HINT not in block
    assert 'id="grokbot-hint"' not in block
    assert GROKBOT_URL_HINT in page.text[page.text.index('id="help-status"') :]

    snap = client.get("/api/snapshot").json()
    view = snap["status"]["grokbot"]
    assert view["configured"] is False
    assert view["url"] == ""
    assert view["url_zh"] == "未配置"
    assert view["key_configured"] is False
    assert view["hint"] == GROKBOT_URL_HINT


def test_status_page_shows_full_url_and_hides_key(engine):
    engine.cfg = replace(engine.cfg, grokbot_webhook_url=URL, grokbot_webhook_key=SECRET)
    client = _open(engine)
    page = client.get("/").text
    block = _status_block(page)
    assert 'id="grokbot-configured">已配置<' in block
    assert f'id="grokbot-url">{URL}<' in block
    assert 'id="grokbot-key">已配置<' in block
    assert "未配置" not in block
    assert 'id="grokbot-hint"' not in block
    assert "ibkr-engine.grokbot-webhook-url" not in block
    assert SECRET not in page
    assert "zzGroKKeyAlpha" not in page
    assert "zzGroKKeyOmega" not in page

    snap = client.get("/api/snapshot").json()
    blob = json.dumps(snap, ensure_ascii=False)
    view = snap["status"]["grokbot"]
    assert view["url"] == URL
    assert view["configured"] is True
    assert view["key_configured"] is True
    assert view["hint"] == ""
    assert SECRET not in blob
    assert "zzGroKKeyAlpha" not in blob
    assert "zzGroKKeyOmega" not in blob
    assert "grokbot_webhook_key" not in blob

    headers = {"Authorization": "Bearer asst-test-token"}
    status = client.post("/assistant/v1/command", headers=headers, json={"cmd": "status"})
    assert status.status_code == 200
    body = json.dumps(status.json(), ensure_ascii=False)
    assert URL in body
    assert SECRET not in body
    assert "zzGroKKeyAlpha" not in body
    assert status.json()["grokbot"]["key_configured_zh"] == "已配置"


def test_status_page_key_only_and_url_only(engine):
    engine.cfg = replace(engine.cfg, grokbot_webhook_url="  ", grokbot_webhook_key=SECRET)
    client = _open(engine)
    page = client.get("/").text
    block = _status_block(page)
    assert 'id="grokbot-configured">未配置<' in block
    assert 'id="grokbot-url">未配置<' in block
    assert 'id="grokbot-key">已配置<' in block
    assert GROKBOT_URL_HINT not in block
    assert SECRET not in page
    assert "zzGroKKeyAlpha" not in page
    assert "zzGroKKeyOmega" not in page

    engine.cfg = replace(engine.cfg, grokbot_webhook_url=URL, grokbot_webhook_key="  ")
    client = _open(engine)
    page = client.get("/").text
    block = _status_block(page)
    assert 'id="grokbot-configured">已配置<' in block
    assert f'id="grokbot-url">{URL}<' in block
    assert 'id="grokbot-key">未配置<' in block
    assert SECRET not in page


def test_status_page_escapes_url(engine):
    raw = "https://grokbot.example/hook?q=<b>&x=1"
    engine.cfg = replace(engine.cfg, grokbot_webhook_url=raw, grokbot_webhook_key="")
    client = _open(engine)
    page = client.get("/").text
    block = _status_block(page)
    assert "https://grokbot.example/hook?q=&lt;b&gt;&amp;x=1" in block
    assert "<b>" not in block
    snap = client.get("/api/snapshot").json()
    assert snap["status"]["grokbot"]["url"] == raw


def test_panel_sources_do_not_print_the_key_field():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    js = (WEB / "static" / "panel-render.js").read_text(encoding="utf-8")
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert "grokbot_webhook_key" not in html
    assert "grokbot_webhook_key" not in js
    assert "function renderGrokbot" in js
    assert "key_configured_zh" in js
    assert "renderGrokbot(snap)" in js
    assert ".grokbot-box h3" in css
    assert ".page-status.is-active, .page-status .panel.grow { overflow: auto; }" in css
    assert "font-size: 13px" in css.split(".grokbot-box h3", 1)[1].split("}", 1)[0]
    assert "var(--muted)" in css.split(".grokbot-box h3", 1)[1].split("}", 1)[0]
    assert "--green: #7dbe7a" in css
    assert "--red: #e06a5c" in css
