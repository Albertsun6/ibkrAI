"""从桌面 HTTP 入口覆盖首次打开、备份切换与账户隔离。"""

import asyncio
import re
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from ibkr_engine import desktop_app, desktop_state
from ibkr_engine.db import init_db
from ibkr_engine.desktop_archive import create_archive, new_recovery_code
from ibkr_engine.desktop_state import DesktopState


class Keys(dict):
    def get(self, name):
        return super().get(name, "")

    def set(self, name, value):
        self[name] = value


@pytest.fixture
def installation(tmp_path, monkeypatch):
    # desktop_environment 在独立进程内使用，在测试进程内还原其改动。
    monkeypatch.setattr(desktop_app.os, "environ", desktop_app.os.environ.copy())
    desktop_app.desktop_environment()
    state = DesktopState(tmp_path / "home", keys=Keys())
    app, engine, _, _ = desktop_app.build_app(state, "test-session")
    with TestClient(app, base_url="http://127.0.0.1:8788") as client:
        yield state, client
    engine.stop()
    engine.store.conn.close()


ORIGIN = {"origin": "http://127.0.0.1:8788", "x-hetian-settings": "1"}
PROFILE = "a" * 64


def enter(state, client):
    ticket = desktop_app.issue_ticket(state.root)
    result = client.post("/desktop/enter", headers=ORIGIN, json={"ticket": ticket})
    client.headers["x-hetian-view"] = client.get("/desktop/status").json()["view"]
    return result


def test_desktop_stops_panel_websocket_before_closing_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app.os, "environ", desktop_app.os.environ.copy())
    desktop_app.desktop_environment()
    state = DesktopState(tmp_path, keys=Keys())
    app, engine, _, _ = desktop_app.build_app(state, "test-session")
    hub = app.state.ws_hub

    async def wait_for_disconnect():
        async with asyncio.timeout(3):
            while hub.active_connection_count():
                await asyncio.sleep(0.01)

    try:
        with TestClient(app, base_url="http://127.0.0.1:8788") as client:
            enter(state, client)
            html = client.get("/").text
            view = client.headers["x-hetian-view"]
            streams = dict(re.findall(r'data-(ws|snapshot|stream)-path="([^"]+)"', html))
            assert streams == {"ws": "/api/ws/panel?hetian_view=" + view,
                               "snapshot": "/api/snapshot?hetian_view=" + view,
                               "stream": "/api/stream?hetian_view=" + view}
            for kind in ("stream", "snapshot"):
                assert client.get(streams[kind].replace(view, "old-view")).status_code == 409
            assert client.get(streams["snapshot"]).status_code == 200
            url = "ws://127.0.0.1:8788" + streams["ws"] + "&tab_id=local"
            with pytest.raises(WebSocketDisconnect) as refused:
                with client.websocket_connect(url.replace(view, "old-view"), headers=ORIGIN):
                    pytest.fail("旧账本页面仍可连接新面板")
            assert refused.value.code == 4403
            with client.websocket_connect(url, headers=ORIGIN) as ws:
                hello = ws.receive_json()
                assert hello["type"] == "hello" and hello["data"]["one_way_business"]
                assert ws.receive_json()["type"] == "snapshot"
                assert hub.has_active_tab("local")
                ws.close()
                ws.portal.call(wait_for_disconnect)
        # 同一进程随后可打开另一份账本。关闭 SQLite 前，旧的推送和延时任务须已退出。
        assert hub._stopping and hub._pump_task is None
        assert not hub.has_active_tab("local")
    finally:
        engine.stop()
        engine.store.conn.close()


def test_fresh_offline_window_and_protected_settings(installation):
    state, client = installation
    for path in ("/desktop/settings", "/desktop/status", "/api/snapshot"):
        assert client.get(path).status_code == 403
    ticket = desktop_app.issue_ticket(state.root)
    assert client.post("/desktop/enter", headers={**ORIGIN, "origin": "https://example.org"},
                       json={"ticket": ticket}).status_code == 403
    assert client.post("/desktop/enter", headers=ORIGIN, json={"ticket": ticket}).status_code == 200
    assert client.post("/desktop/enter", headers=ORIGIN, json={"ticket": ticket}).status_code == 403
    status = client.get("/desktop/status").json()
    assert not any(status[k] for k in ("bound", "online", "connected", "trading", "cloud_ready", "cloud_ai"))
    assert status["port"] == 7497
    assert client.post("/desktop/action/disconnect", headers={**ORIGIN, "x-hetian-view":"old-view"}, json={}).status_code == 409
    client.headers["x-hetian-view"] = status["view"]
    assert "本机设置" in client.get("/desktop/settings").text
    assert "/desktop/settings" in client.get("/").text
    assert client.get("/desktop/status", headers={"host": "example.org:8788"}).status_code == 403
    assert client.post("/desktop/action/disconnect", json={}).status_code == 403
    assert client.post("/desktop/action/disconnect", headers={**ORIGIN, "sec-fetch-site":"cross-site"},
                       json={}).status_code == 403
    assert client.post("/desktop/action/paper-trading", headers=ORIGIN, json={"confirmed":True}).status_code == 400


def test_only_bound_paper_profile_can_be_backed_up(installation, monkeypatch):
    state, client = installation
    enter(state, client)
    result = {"profile_id":PROFILE, "masked_account":"DU•••01", "position_count":0}
    monkeypatch.setattr(desktop_app, "discover_account", lambda port, mode, terminal: result)
    assert client.post("/desktop/action/probe", headers=ORIGIN, json={"port":7497}).json()["result"]["profile_id"] == PROFILE
    assert client.post("/desktop/action/connect", headers=ORIGIN, json={"profile_id":"b"*64}).status_code == 400
    assert client.post("/desktop/export", headers=ORIGIN).status_code == 400
    assert client.post("/desktop/action/connect", headers=ORIGIN, json={"profile_id":PROFILE}).json()["restarting"]
    assert state.profile_id == PROFILE
    assert client.get("/api/snapshot").status_code == 503


def sample_archive(tmp_path, code):
    data = tmp_path / "source"
    data.mkdir()
    with closing(init_db(data / "engine.db")) as db:
        db.execute("INSERT INTO op_reports VALUES (7,'保留记录','t','t')")
        db.commit()
    (data / "picks_manual.json").write_text('{"members":["TEST"]}')
    path = tmp_path / "snap.hetian"
    create_archive(data, path, profile_id=PROFILE, mode="paper", recovery_code=code)
    return path


def test_restore_via_upload_keeps_old_generation_and_key_on_failure(tmp_path, installation, monkeypatch):
    state, client = installation
    enter(state, client)
    old_code = new_recovery_code()
    path = sample_archive(tmp_path, old_code)

    def restore(code):
        with path.open("rb") as fh:
            return client.post("/desktop/import", headers=ORIGIN, data={"code":code}, files={"archive":fh})

    assert restore(new_recovery_code()).status_code == 400 and not state.profile_id
    assert restore(old_code).status_code == 200
    assert state.profile_id == PROFILE and not state.settings["online"]
    original_dir = state.data_dir
    assert state.recovery() == old_code
    state.restart = False
    monkeypatch.setattr(state, "save", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        state.restore(path, old_code)
    assert state.data_dir == original_dir and state.recovery() == old_code
    assert original_dir.joinpath("picks_manual.json").is_file()


def test_ai_test_uses_synthetic_prompt_and_keychain_only(installation, monkeypatch):
    state, client = installation
    enter(state, client)
    requests = []
    class Response:
        status_code = 200
        def json(self):
            return {"candidates":[{"content":{}}]}
    class Transport:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *exc): pass
        def post(self, url, **kwargs):
            requests.append((url, kwargs))
            return Response()
    monkeypatch.setattr(desktop_state.httpx, "Client", Transport)
    value = "synthetic-input-for-local-test"
    assert client.post("/desktop/action/ai", headers=ORIGIN, json={"key":value,"allow":False}).status_code == 200
    url, call = requests[0]
    assert value not in url and call["headers"]["x-goog-api-key"] == value
    assert call["json"]["contents"] == [{"parts":[{"text":"Reply OK."}]}]
    assert value not in state.path.read_text() and value not in client.get("/desktop/status").text
    assert not desktop_app.os.environ["IBKR_ENGINE_GEMINI_API_KEY"]
    assert state.get_key("gemini") == value


def test_missing_confirmed_key_never_rotates_or_uploads(installation):
    state, _ = installation
    state.set_probe(7497, {"profile_id": PROFILE, "masked_account": "DU•••01"})
    state.connect_probed(PROFILE)
    state.restart = False
    original = state.recovery()
    state.confirm_recovery(original)
    state.keys.pop(state.key_name(PROFILE))
    with pytest.raises(ValueError, match="回填原码"):
        state.recovery()
    with pytest.raises(ValueError, match="不匹配"):
        state.confirm_recovery(new_recovery_code())
    assert not state.get_key(state.key_name(PROFILE))
    state.confirm_recovery(original)
    assert state.recovery() == original


def test_daily_recovers_after_database_error(installation, monkeypatch):
    import sqlite3
    state, _ = installation
    state.set_probe(7497, {"profile_id": PROFILE, "masked_account": "DU•••01"})
    state.connect_probed(PROFILE)
    state.restart = False
    state.cloud = object()
    state.profile["daily"] = True
    success = Mock(side_effect=[sqlite3.OperationalError("busy"), {"ok": True}])
    monkeypatch.setattr(state, "backup", success)
    state.daily_backup()
    assert state.profile["backup_error"]
    assert state.next_attempt > 0
    state.next_attempt = 0
    state.daily_backup()
    assert success.call_count == 2


def test_locked_optional_ai_key_does_not_prevent_offline_start(installation, monkeypatch):
    state, _ = installation
    state.settings["cloud_ai"] = True
    monkeypatch.setattr(state, "get_key", Mock(side_effect=ValueError("钥匙串已锁定")))
    app, engine, _, _ = desktop_app.build_app(state, "new-session")
    try:
        assert app and not desktop_app.os.environ["IBKR_ENGINE_GEMINI_API_KEY"]
        assert state.settings["cloud_ai"] and "钥匙串" in state.error
    finally:
        engine.stop()
        engine.store.conn.close()


def test_switch_back_keeps_previous_code_and_freezes_old_queue(tmp_path, installation):
    state, _ = installation
    original_code = new_recovery_code()
    first = sample_archive(tmp_path, original_code)
    state.restore(first, original_code)
    state.restart = False
    with closing(init_db(state.data_dir / "engine.db")) as conn:
        conn.execute("INSERT INTO outbound_events VALUES('old','event','{}','t',NULL)")
        conn.commit()
    other_code = new_recovery_code()
    other = tmp_path / "other.hetian"
    create_archive(tmp_path / "source", other, profile_id=PROFILE, mode="paper", recovery_code=other_code)
    state.restore(other, other_code)
    assert state.recovery() == other_code
    state.restart = False
    state.rollback()
    assert state.recovery() == original_code
    with closing(init_db(state.data_dir / "engine.db")) as conn:
        assert conn.execute("SELECT count(*) FROM outbound_events WHERE delivered_at IS NULL").fetchone()[0] == 0


@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_lost_database_still_opens_recovery_and_never_backs_up_blank(tmp_path, installation, damage):
    state, _ = installation
    code = new_recovery_code()
    archive = sample_archive(tmp_path, code)
    state.restore(archive, code)
    state.restart = False
    state.settings["online"] = True
    state.profile["daily"] = True
    broken = state.data_dir / "engine.db"
    if damage == "missing":
        broken.unlink()
    else:
        broken.write_bytes(b"broken sqlite")
    state.cloud = Mock(url="https://fixture.supabase.co")
    app, engine, broker, _ = desktop_app.build_app(state, "recovery-view")
    try:
        assert state.recovery_problem and isinstance(broker, desktop_app.OfflinePaperBroker)
        assert engine.cfg.data_dir != state.data_dir and not engine.cfg.trading_enabled
        state.daily_backup()
        state.cloud.upload.assert_not_called()
        with pytest.raises(ValueError, match="本地账本"):
            state.export(tmp_path / "empty.hetian")
        if damage == "missing":
            assert not broken.exists()
        else:
            assert broken.read_bytes() == b"broken sqlite"
        with TestClient(app, base_url="http://127.0.0.1:8788") as c:
            enter(state, c)
            assert c.get("/desktop/status").json()["recovery_problem"]
            with archive.open("rb") as fh:
                assert c.post("/desktop/import", headers=ORIGIN, data={"code":code}, files={"archive":fh}).status_code == 200
        assert state.runtime_directory() == state.data_dir and not state.recovery_problem
    finally:
        engine.stop()
        engine.store.conn.close()


@pytest.mark.parametrize(("mode","terminal","port"), [
    ("paper","tws",7497),("live","tws",7496),("paper","ibgateway",4002),("live","ibgateway",4001),
])
def test_desktop_runtime_uses_verified_environment(installation, mode, terminal, port):
    from ibkr_engine.desktop_tws import _BoundCallbacks, account_profile
    from test_desktop_tws import CallbackRecorder
    state, _ = installation
    account = "DU00000000" if mode == "paper" else "U00000000"
    pid = account_profile(account, mode)[1]
    state.set_probe(port, {"profile_id":pid, "masked_account":"U***00"}, mode=mode, terminal=terminal)
    state.connect_probed(pid)
    state.restart = False
    app, engine, broker, _ = desktop_app.build_app(state, "isolated")
    try:
        assert (engine.cfg.account_mode, engine.cfg.ib_terminal, engine.cfg.ib_port) == (mode, terminal, port)
        assert not engine.cfg.trading_enabled
        gate = broker._gate = _BoundCallbacks(broker, CallbackRecorder())
        gate.managedAccounts(account); gate.nextValidId(1); gate.positionEnd(); gate.openOrderEnd()
        with TestClient(app, base_url="http://127.0.0.1:8788") as client:
            enter(state, client)
            cmd = {"confirmed":True,"profile_id":pid,"mode":mode,"session_id":broker.trading_session_id}
            route = "/desktop/action/enable-trading"
            if mode == "live":
                assert client.post(route,headers=ORIGIN,json=cmd).status_code == 400
                cmd["live_confirmation"]="启用实盘"
            assert client.post(route,headers=ORIGIN,json={**cmd,"session_id":"stale"}).status_code==400
            assert client.post(route,headers=ORIGIN,json=cmd).status_code==200
            assert engine.cfg.trading_enabled and broker.session_trading_enabled and not state.restart
            gate.retire()
            assert not engine.cfg.trading_enabled and not broker.session_trading_enabled
            assert client.post(route,headers=ORIGIN,json=cmd).status_code==400
    finally:
        engine.stop()
        engine.store.conn.close()
