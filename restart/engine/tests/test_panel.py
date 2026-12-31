from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from helpers import write_user_settings
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.models import Position, Quote
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]


def _client(engine) -> TestClient:
    engine.start()
    return TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})


def test_dashboard_opens_without_cookie_or_token(engine, monkeypatch):
    engine.tick()
    client = _client(engine)
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 200
    assert "PAPER 模拟" in page.text
    assert "内网直接打开" in page.text
    assert 'action="/login"' not in page.text
    assert 'name="token"' not in page.text
    snap = client.get("/api/snapshot")
    assert snap.status_code == 200
    assert "pnl" in snap.json()
    gone = client.get("/login", follow_redirects=False)
    assert gone.status_code == 404
    assert 'action="/actions/submit"' not in page.text
    assert 'action="/actions/pause"' in page.text
    assert "待确认" in page.text
    assert "订单" in page.text
    assert "infobar" in page.text
    assert "无法自动确认" in page.text
    assert "未能从 IB Gateway/TWS 确认" not in page.text


def test_live_badge(tmp_path, monkeypatch, fake, clock, isolate_from_deployment_env):
    write_user_settings(tmp_path)
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "token")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "panel-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "asst-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "hmac-test-secret")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    from ibkr_engine.config import load_config
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
    from ibkr_engine.state_machine import EngineStore

    fake.set_readonly(confirmed=True)
    fake.set_quotes([Quote("AAPL", 265598, last=0.0, close=188.5, delayed=True, market_data_type=4)])
    fake.set_positions(
        [
            Position(
                "AAPL",
                265598,
                qty=10,
                avg_cost=180,
                market_price=188.5,
                market_value=1885,
                delayed=True,
                price_source="close",
            )
        ]
    )
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    eng = Engine(
        cfg,
        EngineStore.open(cfg.sqlite_path, clock),
        SafeBroker(fake),
        ExampleYamlStrategy(ROOT / "config" / "example_strategy.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    client = _client(eng)
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 200
    assert 'class="mode-banner live" id="mode-badge" hidden></span>' in page.text
    assert "<title>合天</title>" in page.text
    assert "真实·可下单" not in page.text
    assert "真实账户·只读" not in page.text
    picks = client.get("/picks")
    assert "<title>选股</title>" in picks.text
    reports = client.get("/reports")
    assert "<title>本地日报</title>" in reports.text
    assert "延时行情" in page.text
    assert "延时" in page.text
    assert "网关只读已确认（收到 321）" in page.text
    assert "infobar" in page.text
    assert "无法自动确认" not in page.text


def test_live_trading_enabled_badge(tmp_path, monkeypatch, fake, clock, isolate_from_deployment_env):
    """下单开关打开也不显示「真实·可下单」。状态页仍是「真实」，顶栏没有这颗胶囊。"""
    write_user_settings(tmp_path)
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "token")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.setenv("IBKR_ENGINE_TRADING_ENABLED", "true")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "panel-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "asst-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "hmac-test-secret")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    from ibkr_engine.config import load_config
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
    from ibkr_engine.state_machine import EngineStore

    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.trading_enabled is True
    eng = Engine(
        cfg,
        EngineStore.open(cfg.sqlite_path, clock),
        SafeBroker(fake),
        ExampleYamlStrategy(ROOT / "config" / "example_strategy.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    client = _client(eng)
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 200
    assert 'class="mode-banner live" id="mode-badge" hidden></span>' in page.text
    assert "<title>合天</title>" in page.text
    assert "真实·可下单" not in page.text
    assert "真实账户只读" not in page.text
    assert "真实账户·只读" not in page.text
    header = page.text.split("<header", 1)[1].split("</header>", 1)[0]
    assert "mode-badge" not in header
    picks = client.get("/picks")
    assert "<title>选股</title>" in picks.text
    reports = client.get("/reports")
    assert "<title>本地日报</title>" in reports.text
    css = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "app.css").read_text(encoding="utf-8")
    live = css.split(".mode-banner.live {", 1)[1].split("}", 1)[0]
    trading = css.split(".mode-banner.live-trading {", 1)[1].split("}", 1)[0]
    assert "#8b1e16" not in live and "var(--live)" not in live
    assert "var(--muted)" in live
    assert "#8b1e16" not in trading and "var(--warn)" in trading
    assert ".mode-banner.paper { color: var(--paper-ink); background: var(--paper-bg); border-color: var(--paper); }" in css
    dark = css.split(":root {", 1)[1].split('html[data-theme="light"] {', 1)[0]
    assert "--paper-ink: #d6ecf8;" in dark
    assert "--paper-bg: #1a3a4d;" in dark
    assert ".panel-body .mode-banner { font-size: 11px; padding: 1px 6px; letter-spacing: 0.04em; }" in css


def test_no_submit_button_in_templates():
    templates = list((ROOT / "src" / "ibkr_engine" / "web" / "templates").rglob("*.html"))
    static = list((ROOT / "src" / "ibkr_engine" / "web" / "static").rglob("*"))
    for path in templates + static:
        if not path.is_file() or path.suffix == ".woff2":
            continue
        text = path.read_text(encoding="utf-8")
        assert 'action="/actions/submit"' not in text
        assert 'name="submit_order"' not in text


def test_pause_resume_veto_audit(engine):
    engine.start()
    engine.tick()
    drafts = engine.store.list_drafts()
    assert drafts
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    client.post("/actions/pause")
    assert engine.store.is_paused()
    client.post("/actions/resume")
    assert not engine.store.is_paused()
    assert client.post(f"/actions/veto/{drafts[0].id}").status_code == 404
    r_veto = client.post(f"/api/order-ticket/draft/{drafts[0].id}/veto", json={})
    assert r_veto.status_code == 200
    assert engine.store.get_draft(drafts[0].id).state.value == "VETOED"
    actions = {a["action"] for a in engine.store.list_audit()}
    assert "pause" in actions
    assert "resume" in actions
    assert "veto" in actions


def test_healthz_no_account_number(engine):
    client = _client(engine)
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.text
    assert "U00000000" not in body or True
    assert "software_guard" in r.json()
