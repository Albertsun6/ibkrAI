"""首次配置向导（ADR-0038）。数据、密钥、账号全部虚构。"""

from __future__ import annotations

import json
import os
import socket
import struct
import threading
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from helpers import write_user_settings as seed_user_yaml
from ibkr_engine import secrets
from ibkr_engine.config import load_config
from ibkr_engine.ib.gateway_probe import probe_gateway
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.personal import prepare_personal_dir, set_live_view_confirmed, setup_state, user_dir
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app

FAKE_SECRET = "FAKE-SECRET-0123456789"


@pytest.fixture
def clean_env(env_tokens, monkeypatch):
    monkeypatch.delenv("IBKR_ENGINE_ACCOUNT_MODE")
    monkeypatch.setenv("TZ", "Europe/London")
    monkeypatch.setenv(secrets.KEYCHAIN_LOADED_ENV, "")


def _open(data: Path, fake, clock):
    engine = Engine.from_config(load_config(data_dir=data, load_dotenv=False), broker=fake, clock=clock)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    return engine, client


@pytest.fixture
def fresh(tmp_path, clean_env, fake, clock):
    data = tmp_path / "data"
    assert prepare_personal_dir(data) == "fresh"
    engine, client = _open(data, fake, clock)
    return data, engine, client


def _put(client, path, body, code=200):
    r = client.put(f"/api/setup/{path}", json=body)
    assert r.status_code == code, r.text
    return r.json()


# ---------- 新用户、老用户 ----------


def test_fresh_install_is_asked_and_defaults_are_safe(fresh):
    data, engine, client = fresh
    assert 'id="setup-wizard" data-pending="1"' in client.get("/").text
    st = client.get("/api/setup").json()
    assert (st["pending"], st["step"], st["settings"]["mode"], st["trading_enabled"]) == (True, "welcome", "paper", False)
    assert st["settings"]["timezone"] == "Europe/London" and not st["restart_needed"]
    assert 'data-local-label="伦敦"' in client.get("/").text


def test_progress_survives_and_done_stops_the_wizard(fresh, fake, clock):
    data, engine, client = fresh
    _put(client, "progress", {"step": "timezone"})
    assert prepare_personal_dir(data) == "ready"
    _, again = _open(data, fake, clock)
    assert again.get("/api/setup").json()["step"] == "timezone"
    _put(again, "progress", {"done": True})
    assert "data-pending" not in again.get("/").text
    _put(client, "progress", {"step": "bogus"}, 400)


def test_old_install_is_never_asked_and_files_stay_identical(tmp_path, clean_env, fake, clock):
    data = tmp_path / "data"
    seed_user_yaml(data, "# 手写注释\naccount:\n  client_id: 88\n")
    (user_dir(data) / ".layout.json").write_text('{"version": 1, "origin": "migrated"}', encoding="utf-8")
    before = {p.name: p.read_bytes() for p in user_dir(data).iterdir()}
    _, client = _open(data, fake, clock)
    page = client.get("/").text
    assert "data-pending" not in page and 'data-local-tz="Asia/Hong_Kong"' in page and 'data-local-label="香港"' in page
    s = client.get("/api/setup").json()["settings"]
    _put(client, "settings", {k: s[k] for k in ("mode", "terminal", "host", "port", "client_id", "timezone")})
    _put(client, "progress", {"step": "finish", "done": True})
    assert {p.name: p.read_bytes() for p in user_dir(data).iterdir()} == before


# ---------- 设置 ----------


def test_connection_settings_apply_after_restart(fresh):
    data, engine, client = fresh
    st = _put(client, "settings", {"terminal": "tws", "host": "127.0.0.1", "port": 7497, "client_id": 72, "timezone": "Asia/Tokyo"})
    assert st["restart_needed"]
    cfg = load_config(data_dir=data, load_dotenv=False)
    assert (cfg.ib_terminal, cfg.ib_port, cfg.ib_client_id, cfg.master_client_id, cfg.display_timezone) == ("tws", 7497, 72, 72, "Asia/Tokyo")


@pytest.mark.parametrize(
    "body",
    [
        {"host": "10.0.0.5", "port": 4002, "client_id": 71},
        {"host": "127.0.0.1.evil.test", "port": 4002, "client_id": 71},
        {"host": "127.0.0.1", "port": 22, "client_id": 71},
        {"host": "127.0.0.1", "port": 4001, "client_id": 71},
        {"host": "127.0.0.1", "port": 4002, "client_id": 0},
        {"host": "127.0.0.1", "port": 8787, "client_id": 71},
        {"timezone": "Mars/Base"},
        {"mode": "LIVE"},
        {"mode": "live"},
        {"mode": "live", "confirm": "好"},
    ],
)
def test_bad_values_are_refused_before_writing(fresh, body):
    data, _, client = fresh
    assert _put(client, "settings", body, 400)["error"]
    assert not (user_dir(data) / "engine.yaml").exists()
    assert load_config(data_dir=data, load_dotenv=False).account_mode == "paper"


def test_env_values_are_locked(fresh, monkeypatch):
    data, _, client = fresh
    monkeypatch.setenv("IBKR_ENGINE_IB_CLIENT_ID", "90")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    st = client.get("/api/setup").json()
    assert st["locked"]["client_id"] and st["locked"]["mode"] and not st["locked"]["port"]
    _put(client, "settings", {"mode": "live", "confirm": "只看实盘"}, 400)
    set_live_view_confirmed(data, True)
    seed_user_yaml(data)
    assert load_config(data_dir=data, load_dotenv=False).account_mode == "paper", "环境变量写了模拟盘，网页确认不算数"


# ---------- 实盘只看 ----------


def test_live_view_needs_both_files(tmp_path, clean_env):
    seed_user_yaml(tmp_path)
    assert load_config(data_dir=tmp_path, load_dotenv=False).account_mode == "paper"
    (user_dir(tmp_path) / "engine.yaml").unlink()
    set_live_view_confirmed(tmp_path, True)
    assert load_config(data_dir=tmp_path, load_dotenv=False).account_mode == "paper"


def test_live_view_can_go_back_to_paper(fresh):
    data, _, client = fresh
    st = _put(client, "settings", {"mode": "live", "confirm": "只看实盘"})
    assert (st["settings"]["mode"], st["settings"]["port"], st["settings"]["live_view_only"]) == ("live", 4001, True)
    st = _put(client, "settings", {"mode": "paper"})
    assert (st["settings"]["mode"], st["settings"]["port"]) == ("paper", 4002)
    assert not (user_dir(data) / ".live_view.json").exists()


def test_mode_cannot_switch_once_the_ledger_has_records(fresh):
    data, engine, client = fresh
    assert client.get("/api/setup").json()["switch_problem"] == ""
    _put(client, "settings", {"mode": "live", "confirm": "只看实盘"})
    engine.store.upsert_daily_nav("2026-01-05", 1000.0, 0.0)
    assert _put(client, "settings", {"mode": "paper"})["settings"]["mode"] == "paper", "还没重启，换回现在的模式不受限"
    body = _put(client, "settings", {"mode": "live", "confirm": "只看实盘"}, 400)
    assert "已经有模拟盘的净值或成交" in body["error"]
    assert client.get("/api/setup").json()["settings"]["mode"] == "paper"
    assert not (user_dir(data) / ".live_view.json").exists()


@pytest.mark.parametrize("env_live", [False, True])
def test_live_view_cannot_place_even_with_trading_switch_on(fresh, env_live, monkeypatch, fake, clock):
    """同一张草稿、同样的确认：网页打开的实盘下不了单；环境变量写了 live 的能下（对照组）。"""
    from test_confirmed_submit import MockGateway, _arm_quote, _engine, _pending, _voice

    data, _, client = fresh
    _put(client, "settings", {"mode": "live", "confirm": "只看实盘"})
    monkeypatch.setenv("IBKR_ENGINE_TRADING_ENABLED", "true")
    if env_live:
        monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    cfg = load_config(data_dir=data, load_dotenv=False)
    assert (cfg.account_mode, cfg.trading_enabled, cfg.live_view_only) == ("live", env_live, not env_live)
    store = EngineStore.open(data / "submit.db", clock=clock)
    gateway = MockGateway()
    engine = _engine(cfg, store, clock, gateway, fake, enabled=cfg.trading_enabled)
    _arm_quote(fake, clock)
    draft = _pending(store, clock)
    result = engine.confirm_and_submit(draft.id, _voice(draft, clock))
    if env_live:
        assert result["status"] == "submitted" and gateway.calls
    else:
        assert result["status"] == "disabled" and gateway.calls == []


# ---------- 写接口的门 ----------


@pytest.mark.parametrize(
    "method,path",
    [("PUT", "settings"), ("PUT", "secret"), ("PUT", "progress"), ("PUT", "flex-queries"), ("POST", "test-connection"), ("POST", "restart")],
)
def test_writes_need_csrf_and_same_origin(fresh, method, path):
    _, engine, client = fresh
    bare = TestClient(client.app)
    assert bare.request(method, f"/api/setup/{path}", json={}).status_code == 403
    evil = {"X-CSRF-Token": panel_csrf_token(engine), "Origin": "https://evil.test"}
    assert bare.request(method, f"/api/setup/{path}", json={}, headers=evil).status_code == 403


# ---------- 密钥 ----------


@pytest.fixture
def fake_security(monkeypatch, tmp_path):
    """假的 security 命令：记下参数，存在内存里。"""
    vault: dict[str, str] = {}
    argvs: list[list[str]] = []

    class Done:
        def __init__(self, code=0, out=""):
            self.returncode, self.stdout, self.stderr = code, out, ""

    def run(argv, **kw):
        argvs.append(list(argv))
        if argv[1] == "-i":
            words = kw["input"].split()
            vault[words[words.index("-s") + 1]] = bytes.fromhex(words[words.index("-X") + 1]).decode()
            return Done()
        name = argv[argv.index("-s") + 1]
        return Done(0, vault[name] + "\n") if name in vault else Done(44)

    def read(entry):
        return vault.get(f"ibkr-engine.{entry}")

    monkeypatch.setattr(secrets, "_keychain_available", lambda: True)
    monkeypatch.setattr(secrets.subprocess, "run", run)
    monkeypatch.setattr(secrets, "read_keychain", read)
    return vault, argvs


def test_secret_only_reaches_the_keychain(fresh, fake_security, caplog):
    data, engine, client = fresh
    vault, argvs = fake_security
    r = client.put("/api/setup/secret", json={"name": "gemini-api-key", "value": FAKE_SECRET})
    assert r.status_code == 200 and r.json()["secrets"]["gemini-api-key"] == {"configured": True, "source": "keychain"}
    assert vault == {"ibkr-engine.gemini-api-key": FAKE_SECRET}
    assert not any(FAKE_SECRET in a or FAKE_SECRET.encode().hex() in a for argv in argvs for a in argv), "密钥不能进命令行参数"
    seen = r.text + client.get("/api/setup").text + client.get("/").text + caplog.text + json.dumps(engine.store.list_audit(50), default=str)
    assert FAKE_SECRET not in seen
    engine.store.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for path in data.rglob("*"):
        assert not path.is_file() or FAKE_SECRET.encode() not in path.read_bytes(), path
    assert os.environ["IBKR_ENGINE_GEMINI_API_KEY"] == FAKE_SECRET


def test_failed_keychain_write_is_reported_without_the_secret(fresh, fake_security, monkeypatch, caplog):
    _, _, client = fresh
    monkeypatch.setattr(secrets, "read_keychain", lambda entry: None)
    r = client.put("/api/setup/secret", json={"name": "gemini-api-key", "value": FAKE_SECRET})
    assert r.status_code == 400 and "写入钥匙串失败" in r.json()["error"] and FAKE_SECRET not in r.text
    for name, value in (("no-such-entry", FAKE_SECRET), ("flex-token", FAKE_SECRET * 1000), ("flex-token", FAKE_SECRET + "\n二行")):
        r = client.put("/api/setup/secret", json={"name": name, "value": value})
        assert r.status_code == 400 and FAKE_SECRET not in r.text
    seen = caplog.text.lower()
    assert FAKE_SECRET.lower() not in seen and FAKE_SECRET.encode().hex() not in seen


def test_without_keychain_nothing_is_stored(fresh):
    data, _, client = fresh
    assert "没有 macOS 钥匙串" in client.get("/api/setup").json()["secret_problem"]
    r = client.put("/api/setup/secret", json={"name": "flex-token", "value": FAKE_SECRET})
    assert r.status_code == 400
    assert not any(FAKE_SECRET.encode() in p.read_bytes() for p in data.rglob("*") if p.is_file())


def test_env_secret_is_reported_and_not_overwritten(fresh, fake_security, monkeypatch):
    _, _, client = fresh
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_SECRET)
    assert client.get("/api/setup").json()["secrets"]["gemini-api-key"]["source"] == "env"
    _put(client, "secret", {"name": "gemini-api-key", "value": "ANOTHER-FAKE-KEY"}, 400)
    _put(client, "secret", {"name": "panel-token", "value": "ANOTHER-FAKE-KEY"}, 400)
    assert fake_security[0] == {}


def test_flex_queries_stay_off_in_paper(fresh):
    _, engine, client = fresh
    _put(client, "flex-queries", {"query_id": "123456"}, 400)
    _put(client, "settings", {"mode": "live", "confirm": "只看实盘"})
    assert _put(client, "flex-queries", {"query_id": "123456"})["flex"]["query_id"] == "123456"
    _put(client, "flex-queries", {"query_id": "12ab"}, 400)


# ---------- 测试连接 ----------


def _msg(*fields: str) -> bytes:
    raw = ("\0".join(fields) + "\0").encode()
    return struct.pack("!I", len(raw)) + raw


def _gateway(reply):
    """假 Gateway。reply(conn) 决定怎么回应。返回端口。"""
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        conn, _ = srv.accept()
        with conn, srv:
            reply(conn)

    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def _says(*frames: bytes):
    def reply(conn):
        assert conn.recv(4) == b"API\0"
        size = struct.unpack("!I", conn.recv(4))[0]
        assert conn.recv(size) == b"v100..176"
        conn.sendall(_msg("176", "20261227 10:00:00 GMT"))
        size = struct.unpack("!I", conn.recv(4))[0]
        assert conn.recv(size) == b"71\x002\x0077\x00\x00"
        for frame in frames:
            conn.sendall(frame)
        time.sleep(0.05)

    return reply


ERR_326 = _msg("4", "2", "-1", "326", "Unable to connect as the client id is already in use.")


@pytest.mark.parametrize(
    "reply,mode,code",
    [
        (_says(_msg("9", "1", "5"), _msg("15", "1", "DU000")), "paper", "ok"),
        (_says(_msg("15", "1", "U000")), "paper", "account_mismatch"),
        (_says(_msg("15", "1", "U000,")), "live", "ok"),
        (_says(_msg("15", "1", "DU000,U000")), "paper", "account_mismatch"),
        (_says(ERR_326), "paper", "client_id_in_use"),
        (_says(_msg("15", "1", "")), "paper", "no_account"),
        (lambda c: c.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n"), "paper", "not_ib"),
        (lambda c: c.recv(64), "paper", "closed"),
        (lambda c: time.sleep(1.5), "paper", "no_reply"),
    ],
)
def test_probe_outcomes(reply, mode, code):
    res = probe_gateway("127.0.0.1", _gateway(reply), 77, mode=mode, timeout=0.8)
    assert res["code"] == code and res["passed"] is (code == "ok")
    assert "U000" not in json.dumps(res), "不返回账号"
    assert res["title"] and (res["passed"] or res["hint"])


def test_probe_refused_and_other_hosts():
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    assert probe_gateway("127.0.0.1", port, 77, mode="paper")["code"] == "refused"
    with pytest.raises(ValueError):
        probe_gateway("192.0.2.1", 4002, 77, mode="paper")


def test_probe_endpoint_never_dials_other_hosts_and_is_limited(fresh, monkeypatch):
    _, _, client = fresh
    dialed = []
    monkeypatch.setattr("ibkr_engine.web.routes_setup.probe_gateway", lambda *a, **k: dialed.append(a) or {"ok": True})
    for host in ("192.0.2.1", "localhost.evil.test", "", "0.0.0.0", "127.0.0.1@evil.test"):
        assert client.post("/api/setup/test-connection", json={"host": host, "port": 4002, "client_id": 77}).status_code == 400
    assert dialed == []
    codes = [client.post("/api/setup/test-connection", json={"host": "127.0.0.1", "port": 4002, "client_id": 77}).status_code for _ in range(14)]
    assert codes.count(200) == 12 and codes[-1] == 400


# ---------- 重启 ----------


def test_restart_waits_for_orders(fresh, monkeypatch):
    _, engine, client = fresh
    assert client.post("/api/setup/restart", json={}).status_code == 400  # 没有重启通道
    calls = []
    engine.auto_updater.bind_restart_callback(lambda: calls.append(1))
    monkeypatch.setattr(engine.auto_updater, "check_trading_busy", lambda e: (True, "有单在途"))
    assert client.post("/api/setup/restart", json={}).status_code == 400
    monkeypatch.setattr(engine.auto_updater, "check_trading_busy", lambda e: (False, ""))
    assert client.post("/api/setup/restart", json={}).json()["old_boot_id"]
    time.sleep(0.6)
    assert calls == [1]
