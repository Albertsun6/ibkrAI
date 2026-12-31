"""首次配置向导（ADR-0038）。数据、密钥、账号全部虚构。"""

from __future__ import annotations

import json
import os
import socket
import struct
import threading
import time
from pathlib import Path

import httpx
from dataclasses import replace

import pytest
import yaml
from fastapi.testclient import TestClient

from helpers import write_user_settings as seed_user_yaml
from ibkr_engine import secrets
from ibkr_engine.account_ledger import remember_account
from ibkr_engine.config import load_config
from ibkr_engine.ib.gateway_probe import probe_gateway
from ibkr_engine.news import fetch
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.personal import prepare_personal_dir, setup_state, user_dir
from ibkr_engine.runtime import Engine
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


def test_fresh_install_is_asked_and_has_no_mode_or_trading_choice(fresh):
    data, engine, client = fresh
    assert 'id="setup-wizard" data-pending="1"' in client.get("/").text
    st = client.get("/api/setup").json()
    assert (st["pending"], st["step"], st["follow"], st["trading_enabled"]) == (True, "welcome", True, True)
    assert "mode" not in st["settings"] and st["account"]["state"] == "offline"
    assert 'id="account-badge"' in client.get("/").text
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
    st = client.get("/api/setup").json()
    assert (st["follow"], st["account"], st["trading_enabled"]) == (False, None, False) and "account-badge" not in page
    s = st["settings"]
    _put(client, "settings", {k: s[k] for k in ("terminal", "host", "port", "client_id", "timezone")})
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
        {"host": "127.0.0.1", "port": 4002, "client_id": 0},
        {"host": "127.0.0.1", "port": 8787, "client_id": 71},
        {"timezone": "Mars/Base"},
    ],
)
def test_bad_values_are_refused_before_writing(fresh, body):
    data, _, client = fresh
    before = (user_dir(data) / "engine.yaml").read_text(encoding="utf-8")
    assert _put(client, "settings", body, 400)["error"]
    assert (user_dir(data) / "engine.yaml").read_text(encoding="utf-8") == before


def test_mode_and_trading_cannot_be_set_from_the_page(fresh):
    data, _, client = fresh
    _put(client, "settings", {"mode": "live", "trading_enabled": False, "timezone": "Asia/Tokyo"})
    saved = yaml.safe_load((user_dir(data) / "engine.yaml").read_text(encoding="utf-8"))
    assert saved.pop("features")  # 新安装自带的功能默认值，见 test_features
    assert saved == {"web": {"display_timezone": "Asia/Tokyo"}}


def test_env_values_are_locked(fresh, monkeypatch):
    data, _, client = fresh
    monkeypatch.setenv("IBKR_ENGINE_IB_CLIENT_ID", "90")
    st = client.get("/api/setup").json()
    assert st["locked"]["client_id"] and not st["locked"]["port"]
    _put(client, "settings", {"host": "127.0.0.1", "port": 4002, "client_id": 55})
    assert load_config(data_dir=data, load_dotenv=False).ib_client_id == 90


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


def test_news_keys_are_used_without_restart_and_revive_a_stopped_source(fresh, fake_security):
    _, _, client = fresh
    fetch.reset_fetch_circuit_state()
    for source in ("finnhub-general", "finnhub-company", "polygon-news"):
        fetch._note_http_status(source, 401, {})
    r = _put(client, "secret", {"secrets": {"finnhub-api-key": FAKE_SECRET, "alpaca-api-key": "FAKE-ID-1", "alpaca-api-secret": "FAKE-SECRET-2"}})
    assert r["secrets"]["finnhub-api-key"]["configured"] and not r["restart_needed"]
    assert fetch.finnhub_key() == FAKE_SECRET and fetch.alpaca_keys() == ("FAKE-ID-1", "FAKE-SECRET-2")
    assert fetch._check_source_circuit("finnhub-general") is None and fetch._check_source_circuit("finnhub-company") is None
    assert fetch._check_source_circuit("polygon-news") == "disabled_401", "没换密钥的那家不能跟着恢复"
    fetch.reset_fetch_circuit_state()


@pytest.mark.parametrize("bad", [
    {"alpaca-api-key": "FAKE-ID-1"},
    {"alpaca-api-secret": "FAKE-SECRET-2"},
    {"webhook-url": "http://hook.test/abc"},
    {"webhook-url": "https:///no-host"},
    {"webhook-url": "https://hook.test:port/"},
    {"finnhub-api-key": ["not", "text"]},
    {"panel-token": FAKE_SECRET},
])
def test_one_bad_secret_means_nothing_is_saved(fresh, fake_security, bad):
    _, _, client = fresh
    _put(client, "secret", {"secrets": {"benzinga-api-key": FAKE_SECRET, **bad}}, 400)
    _put(client, "secret", {"secrets": []}, 400)
    assert fake_security[0] == {}


def test_push_address_is_kept_secret_and_used_after_restart(fresh, fake_security, fake, clock, caplog):
    data, engine, client = fresh
    url = "https://hook.test/services/PRIVATE-PATH"
    assert _put(client, "secret", {"secrets": {"webhook-url": url, "webhook-secret": FAKE_SECRET}})["restart_needed"]
    assert "PRIVATE-PATH" not in client.get("/api/setup").text + client.get("/api/snapshot").text
    os.environ.pop("IBKR_ENGINE_WEBHOOK_URL")
    engine.store.conn.close()
    again, client = _open(data, fake, clock)
    assert (again.notifier.url, again.notifier.secret) == (url, FAKE_SECRET), "只剩钥匙串时，重启也要读得到"
    assert not client.get("/api/setup").json()["restart_needed"]
    seen = []
    again.notifier._client = httpx.Client(transport=httpx.MockTransport(lambda req: seen.append(req) or httpx.Response(404)))
    assert again.notifier.send("ib.execution", {"symbol": "FAKE"}) is False
    assert str(seen[0].url) == url and seen[0].headers["X-Engine-Signature"]
    assert "404" in caplog.text and "PRIVATE-PATH" not in caplog.text


def test_flex_queries_are_for_the_live_ledger_only(fresh, fake, clock):
    data, engine, client = fresh
    _put(client, "flex-queries", {"query_id": "123456"}, 400)
    remember_account(data, "live")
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
        (_says(_msg("15", "1", "DU000,U000")), "", "account_unknown"),
        (_says(_msg("15", "1", "U000")), "", "ok"),
        (_says(_msg("15", "1", "DU000")), "", "ok"),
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


def test_seeing_quotes_is_not_the_same_as_being_able_to_order(fresh, fake, monkeypatch):
    """合天连着、下单程序没起来：不能报一切正常。合天没连上时，用只看不发的编号去试。"""
    from types import SimpleNamespace

    _, engine, client = fresh
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, ib_view_client_id=81))
    ask = {"host": "127.0.0.1", "port": engine.cfg.ib_port, "client_id": engine.cfg.ib_client_id}
    monkeypatch.setattr(fake, "is_connected", lambda: True)
    assert "一切正常" in client.post("/api/setup/test-connection", json=ask).json()["title"]
    engine.order_desk = SimpleNamespace(client=SimpleNamespace(guard_error=lambda kind: "下单程序没在运行"), alarms=list)
    got = client.post("/api/setup/test-connection", json=ask).json()
    assert "不能下单" in got["title"] and got["hint"] == "下单程序没在运行"
    engine.order_desk = None
    monkeypatch.setattr("ibkr_engine.order_desk.wanted", lambda cfg, broker: True)  # 该有却没接上
    got = client.post("/api/setup/test-connection", json=ask).json()
    assert "不能下单" in got["title"] and "没接上" in got["hint"]
    monkeypatch.setattr(fake, "is_connected", lambda: False)
    dialed = []
    monkeypatch.setattr("ibkr_engine.web.routes_setup.probe_gateway", lambda *a, **k: dialed.append(a[2]) or {"ok": True})
    client.post("/api/setup/test-connection", json=ask)
    assert dialed == [81]


def test_read_only_is_asked_only_when_connected(fresh, fake, monkeypatch):
    _, engine, client = fresh
    asked = []
    monkeypatch.setattr("ibkr_engine.web.routes_setup.read_only_checked", lambda host, port: asked.append((host, port)) or True)
    monkeypatch.setattr(fake, "is_connected", lambda: False)
    assert client.post("/api/setup/read-only", json={}).json() == {"ok": True, "read_only": None} and not asked
    monkeypatch.setattr(fake, "is_connected", lambda: True)
    assert client.post("/api/setup/read-only", json={}).json() == {"ok": True, "read_only": True}
    assert asked == [(engine.cfg.ib_host, engine.cfg.ib_port)]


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
