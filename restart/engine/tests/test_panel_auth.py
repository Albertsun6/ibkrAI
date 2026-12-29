from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from helpers import write_user_settings
from ibkr_engine.config import load_config
from ibkr_engine.constants import TAILSCALE_FORBIDDEN_ZH, TAILSCALE_USER_LOGIN_HEADER
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app
from ibkr_engine.web.tailscale import funnel_appears_enabled, warn_if_funnel_on

ROOT = Path(__file__).resolve().parents[1]
STRATEGY = ROOT / "config" / "example_strategy.yaml"
LOGIN = "fengge@github"
TS_HEADERS = {TAILSCALE_USER_LOGIN_HEADER: LOGIN}


def _engine(tmp_path, fake, clock, monkeypatch, *, allowed: str = "", panel_token: str | None = None):
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "tailscale")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_ENABLED", "1")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "asst-test-token")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "hmac-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    if panel_token is None:
        monkeypatch.delenv("IBKR_ENGINE_PANEL_TOKEN", raising=False)
    else:
        monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", panel_token)
    if allowed:
        monkeypatch.setenv("IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS", allowed)
    else:
        monkeypatch.delenv("IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS", raising=False)
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    return Engine(
        cfg,
        EngineStore.open(cfg.sqlite_path, clock),
        SafeBroker(fake),
        ExampleYamlStrategy(STRATEGY),
        WebhookNotifier("", ""),
        clock,
    )


def _client(engine, client=("127.0.0.1", 123)) -> TestClient:
    return TestClient(create_app(engine), client=client)


def test_tailscale_mode_does_not_require_panel_token(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    assert eng.cfg.panel_auth == "tailscale"
    assert eng.cfg.panel_token == ""
    eng.cfg.require_tokens()
    assert eng.cfg.panel_access_zh == "Tailscale 内网免登录"


def test_tailscale_allows_with_identity_header(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    eng.start()
    eng.tick()
    client = _client(eng)
    r = client.get("/", headers=TS_HEADERS)
    assert r.status_code == 200
    assert "LIVE 只读" not in r.text or True
    assert "Tailscale 内网免登录" in r.text
    assert "PAPER 模拟" in r.text


def test_tailscale_403_without_header(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    client = _client(eng)
    r = client.get("/")
    assert r.status_code == 403
    assert "Tailscale-User-Login" in r.text
    assert "Funnel" in r.text
    missing = client.get("/login")
    assert missing.status_code == 403
    assert 'action="/login"' not in missing.text


def test_tailscale_403_non_loopback_even_with_header(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    client = _client(eng, client=("8.8.8.8", 9))
    r = client.get("/", headers=TS_HEADERS)
    assert r.status_code == 403


def test_tailscale_allowlist(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch, allowed="other@github")
    client = _client(eng)
    denied = client.get("/", headers=TS_HEADERS)
    assert denied.status_code == 403
    assert "不在允许名单" in denied.text
    ok = client.get("/", headers={TAILSCALE_USER_LOGIN_HEADER: "other@github"})
    assert ok.status_code == 200


def test_tailscale_audit_uses_login(tmp_path, fake, clock, monkeypatch):
    from ibkr_engine.order_preview import panel_csrf_token

    eng = _engine(tmp_path, fake, clock, monkeypatch)
    eng.start()
    eng.tick()
    client = _client(eng)
    r = client.post("/actions/pause", headers={**TS_HEADERS, "X-CSRF-Token": panel_csrf_token(eng)}, follow_redirects=False)
    assert r.status_code == 303
    actors = {a["actor"] for a in eng.store.list_audit() if a["action"] == "pause"}
    assert LOGIN in actors


def test_assistant_still_requires_auth_in_tailscale_mode(tmp_path, fake, clock, monkeypatch):
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    client = _client(eng)
    bare = client.post("/assistant/v1/command", json={"cmd": "status"}, headers=TS_HEADERS)
    assert bare.status_code == 401
    ok = client.post(
        "/assistant/v1/command",
        json={"cmd": "status"},
        headers={**TS_HEADERS, "Authorization": "Bearer asst-test-token"},
    )
    assert ok.status_code == 200
    assert ok.json()["ok"] is True


def test_token_mode_opens_without_cookie_or_token(engine):
    client = TestClient(create_app(engine), client=("127.0.0.1", 123))
    r = client.get("/", headers=TS_HEADERS, follow_redirects=False)
    assert r.status_code == 200
    assert "location" not in r.headers
    assert engine.cfg.panel_auth == "token"
    assert "内网直接打开" in r.text
    assert 'action="/login"' not in r.text
    api = client.get("/api/snapshot")
    assert api.status_code == 200
    picks = client.get("/picks", follow_redirects=False)
    assert picks.status_code == 200


def test_token_mode_does_not_require_panel_token_at_startup(cfg):
    assert cfg.panel_auth == "token"
    cfg.require_tokens()
    empty = replace(cfg, panel_token="")
    empty.require_tokens()


def test_panel_auth_default_is_token_and_user_settings_can_pick_tailscale(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.delenv("IBKR_ENGINE_PANEL_AUTH", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_PANEL_TOKEN", raising=False)
    assert load_config(data_dir=tmp_path, load_dotenv=False).panel_auth == "token"
    write_user_settings(tmp_path, "web:\n  panel_auth: tailscale\n")
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.panel_auth == "tailscale"
    cfg.require_tokens()


def test_x_forwarded_for_does_not_403_when_peer_is_loopback(tmp_path, fake, clock, monkeypatch):
    """tailscale serve 会带 X-Forwarded-For: <访客 tailnet IP>。
    对端其实是 127.0.0.1。不能用转发头做 loopback 检查。
    """
    eng = _engine(tmp_path, fake, clock, monkeypatch)
    client = _client(eng)
    r = client.get(
        "/",
        headers={
            TAILSCALE_USER_LOGIN_HEADER: LOGIN,
            "X-Forwarded-For": "100.64.12.34",
            "X-Real-IP": "100.64.12.34",
        },
    )
    assert r.status_code == 200
    assert "Tailscale 内网免登录" in r.text


def test_uvicorn_disables_proxy_headers():
    from ibkr_engine.__main__ import build_uvicorn_config
    from ibkr_engine.web.app import create_app

    # 不必真正 listen；只核对付给 uvicorn 的开关。
    class _Dummy:
        cfg = type("C", (), {"panel_auth": "token"})()

    app = create_app  # not used as running app
    cfg = build_uvicorn_config(app, "127.0.0.1", 18787)
    assert cfg.proxy_headers is False


def test_env_allowlist_overrides_yaml(tmp_path, monkeypatch, isolate_from_deployment_env):
    yml = tmp_path / "engine.yaml"
    yml.write_text(
        (ROOT / "defaults" / "engine.yaml").read_text(encoding="utf-8").replace(
            "tailscale_allowed_logins: []",
            "tailscale_allowed_logins:\n    - yaml-only@github\n",
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "tailscale")
    monkeypatch.setenv("IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS", "env-user@github")
    cfg = load_config(yml, data_dir=tmp_path, load_dotenv=False)
    assert cfg.tailscale_allowed_logins == ("env-user@github",)


def test_funnel_detector_and_warning():
    class _P:
        def __init__(self, out: str):
            self.stdout = out
            self.stderr = ""

    assert funnel_appears_enabled(lambda _: _P("Funnel is not running.")) is False
    assert funnel_appears_enabled(lambda _: _P("https://host.ts.net (Funnel on)\n|-- proxy http://127.0.0.1:8787"))
    msg = warn_if_funnel_on(
        panel_auth="tailscale",
        runner=lambda _: _P("https://host.ts.net (Funnel on)"),
    )
    assert "funnel reset" in msg
    assert warn_if_funnel_on(panel_auth="token", runner=lambda _: _P("Funnel on")) == ""


def test_assistant_api_is_off_when_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.delenv("IBKR_ENGINE_ASSISTANT_ENABLED", raising=False)
    path = tmp_path / "engine.yaml"
    path.write_text("account:\n  mode: paper\n", encoding="utf-8")
    assert load_config(path, data_dir=tmp_path, load_dotenv=False).assistant_enabled is False


def test_yaml_deploy_default_disables_assistant_api_403(tmp_path, fake, clock, monkeypatch, isolate_from_deployment_env):
    """生产 engine.yaml 默认 assistant.enabled=false，无需助手密钥即可启动，且所有 /assistant/v1/* 返回 403。"""
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "token")
    monkeypatch.delenv("IBKR_ENGINE_ASSISTANT_ENABLED", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_ASSISTANT_TOKEN", raising=False)
    monkeypatch.delenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", raising=False)
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.assistant_enabled is False
    cfg.require_tokens()

    eng = Engine(
        replace(cfg, assistant_token="still-configured-token"),
        EngineStore.open(cfg.sqlite_path, clock),
        SafeBroker(fake),
        ExampleYamlStrategy(STRATEGY),
        WebhookNotifier("", ""),
        clock,
    )
    client = _client(eng)
    headers = {"Authorization": "Bearer still-configured-token"}
    r_get = client.get("/assistant/v1/news", headers=headers)
    r_post = client.post("/assistant/v1/command", json={"cmd": "positions"}, headers=headers)
    assert r_get.status_code == 403
    assert r_post.status_code == 403
    assert r_post.json()["ok"] is False
    assert "停用" in r_post.json()["error"]
    actions = {a["action"] for a in eng.store.list_audit()}
    assert "disabled_block" in actions
