"""面板第 8 页和炒股小助只读拉取。"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.order_rules import OrderRulesStrategy
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_drafts_page_markup_and_inactive_banner(cfg, fake, clock):
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = Engine(
        cfg,
        store,
        SafeBroker(fake),
        OrderRulesStrategy(ROOT / "config" / "order_rules.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    eng.start()
    eng.tick()
    assert store.list_drafts() == []
    client = TestClient(create_app(eng))
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="page-drafts"' in page.text
    assert 'href="#drafts"' in page.text
    assert "规则未启用" in page.text
    assert "否决" in page.text
    assert "延后" in page.text
    assert "我已下单" in page.text
    assert 'action="/actions/submit"' not in page.text
    html = (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html").read_text(encoding="utf-8")
    js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "dashboard.js").read_text(encoding="utf-8")
    assert '"drafts"' in js
    assert "全部草稿（含决策理由）" in html


def test_pending_drafts_api_is_readonly(engine):
    engine.start()
    engine.tick()
    client = TestClient(create_app(engine))
    headers = {"Authorization": "Bearer asst-test-token"}
    got = client.get("/assistant/v1/pending-drafts", headers=headers)
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True
    assert body["drafts"]
    blob = got.text
    assert "U00000000" not in blob
    denied = client.get("/assistant/v1/pending-drafts")
    assert denied.status_code == 401
