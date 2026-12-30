"""导出导入：加密、密钥去处、老安装搬到安装版后认得出账户。数据和密钥全部虚构。"""
from __future__ import annotations

import io
import os
from pathlib import Path
import sqlite3
import zipfile

from fastapi.testclient import TestClient
import pytest

from ibkr_engine import transfer
from ibkr_engine.ai_ui_catalog import match_tier0_ui_control
from ibkr_engine.config import load_config
from ibkr_engine.db import init_db
from ibkr_engine.packaged import BASE_ENV, Layout, PackagedError, archive, boot
from ibkr_engine.personal import read_user_settings, setup_state
from ibkr_engine.secrets import KEYCHAIN_MAP
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.web.app import create_app

PW = "fake-pass-123"
FAKE = {"flex-token": "fakeflextoken001", "gemini-api-key": "fakegeminikey001", "panel-token": "fakepaneltoken01"}


@pytest.fixture
def old_mac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """从仓库运行的老安装：实盘、端口、对账单编号都写在环境变量里，没有向导标记。"""
    data = tmp_path / "old"
    (data / "user").mkdir(parents=True)
    (data / "user" / ".layout.json").write_text('{"version": 1, "origin": "migrated"}')
    (data / "user" / "engine.yaml").write_text("account:\n  mode: live\nrisk:\n  cushion_red: 0.07\n")
    store = EngineStore(init_db(data / "engine.db"))
    store.set_meta("test.note", "虚构")
    (data / "auto_trade").mkdir()
    (data / "auto_trade" / "live_account").write_text("U00000000")
    (data / "auto_update.json").write_text("{}")
    for entry, env in KEYCHAIN_MAP.items():
        monkeypatch.delenv(env, raising=False)
    for name, value in {"ACCOUNT_MODE": "live", "IB_PORT": "4001", "IB_CLIENT_ID": "33", "FLEX_QUERY_ID": "111111", "FLEX_TRADE_CONFIRM_QUERY_ID": "222222"}.items():
        monkeypatch.setenv("IBKR_ENGINE_" + name, value)
    monkeypatch.setattr(transfer, "read_keychain", FAKE.get)
    monkeypatch.setattr("ibkr_engine.secrets.read_keychain", FAKE.get)
    return load_config(data_dir=data, load_dotenv=False)


def test_whole_trip_to_a_new_mac(old_mac, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blob = transfer.export_bytes(old_mac, PW)
    assert not any(v.encode() in blob for v in FAKE.values()) and b"SQLite" not in blob
    for key in [k for k in os.environ if k.startswith("IBKR_ENGINE_") and k != "IBKR_ENGINE_LOAD_DOTENV"]:
        monkeypatch.delenv(key)

    layout = Layout(tmp_path / "new")
    secrets, name = transfer.take_in(PW, blob, layout.backups)
    assert secrets == {k: v for k, v in FAKE.items() if k != "panel-token"}
    inside = zipfile.ZipFile(layout.backups / name)
    assert not any("auto_trade" in n or "auto_update" in n for n in inside.namelist())
    assert not any(v.encode() in inside.read(n) for v in FAKE.values() for n in inside.namelist())

    archive.restore(archive.find(layout.backups, name), layout.data)
    cfg = load_config(data_dir=layout.data, load_dotenv=False)
    assert (cfg.follow_account, cfg.account_mode, cfg.ib_port, cfg.ib_client_id, cfg.flex_query_id) == (True, "live", 4001, 33, "111111")
    assert cfg.cushion_red == 0.07 and "mode" not in read_user_settings(layout.data)["account"]
    assert setup_state(layout.data) == {"status": "pending", "step": "gateway", "moved": True, "account": "live"}
    meta = dict(sqlite3.connect(layout.data / "engine.db").execute("SELECT key, value FROM engine_meta"))
    assert (meta["account.kind"], meta["flex.trade_confirm_query_id"], meta["test.note"]) == ("live", "222222", "虚构")


def test_export_leaves_the_old_mac_alone(old_mac) -> None:
    before = {p: p.read_bytes() for p in Path(old_mac.data_dir).rglob("*") if p.is_file() and not p.name.endswith(("-shm", "-wal"))}
    transfer.export_bytes(old_mac, PW)
    assert all(p.read_bytes() == raw for p, raw in before.items())


def test_wrong_password_and_damaged_file_are_refused() -> None:
    blob = transfer.seal(PW, {}, b"zip")
    assert transfer.unseal(PW, blob) == ({}, b"zip")
    for password, bad in ((PW + "x", blob), (PW, blob[:-1] + bytes([blob[-1] ^ 1]))):
        with pytest.raises(PackagedError, match="密码不对"):
            transfer.unseal(password, bad)
    with pytest.raises(PackagedError, match="不是合天"):
        transfer.unseal(PW, b"PK\x03\x04" + b"0" * 80)
    with pytest.raises(PackagedError, match="至少"):
        transfer.seal("short", {}, b"zip")


def test_saved_on_desktop_or_home_when_desktop_is_blocked(tmp_path: Path) -> None:
    assert transfer.save(b"x", tmp_path).parent == tmp_path
    (tmp_path / "Desktop").mkdir()
    path = transfer.save(b"x", tmp_path)
    assert path.parent.name == "Desktop" and path.stat().st_mode & 0o777 == 0o600


def _csrf(client: TestClient) -> dict[str, str]:
    import re

    html = client.get("/").text
    return {"X-CSRF-Token": re.search(r'name="ibkr-csrf" content="([^"]+)"', html).group(1), "Origin": "http://testserver"}


def test_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, engine, store) -> None:
    monkeypatch.setattr(transfer, "read_keychain", FAKE.get)
    monkeypatch.setattr("ibkr_engine.secrets.read_keychain", FAKE.get)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    (tmp_path / "Desktop").mkdir()
    with TestClient(create_app(engine)) as client:
        head = _csrf(client)
        assert client.post("/api/transfer/export", json={"password": PW}).status_code == 403
        assert client.post("/api/transfer/export", json={"password": "x"}, headers=head).status_code == 400
        res = client.post("/api/transfer/export", json={"password": PW}, headers=head).json()
        assert res["ok"] and res["folder"] == "桌面"
        assert client.post("/api/transfer/import", headers=head).status_code in {404, 405}
    saved = tmp_path / "Desktop" / res["name"]
    logged = str([tuple(r) for r in store.conn.execute("SELECT * FROM panel_audit")])
    assert "transfer.export" in logged
    assert PW not in logged

    monkeypatch.setenv(BASE_ENV, str(tmp_path / "base"))
    kept: dict[str, str] = {}
    asked: list[str] = []
    monkeypatch.setattr("ibkr_engine.web.routes_transfer.save_secret", kept.__setitem__)
    monkeypatch.setattr(boot, "request_restore", lambda _layout, name: asked.append(name))
    monkeypatch.setattr(engine.auto_updater, "switch", lambda _engine, work: work(), raising=False)
    with TestClient(create_app(engine)) as client:
        head = _csrf(client)

        def send(password: str):
            return client.post("/api/transfer/import", data={"password": password}, files={"file": ("a.hetian", io.BytesIO(saved.read_bytes()))}, headers=head)

        assert send("wrong-password").status_code == 400 and not kept and not asked
        assert send(PW).json()["ok"]
    assert kept["flex-token"] == FAKE["flex-token"] and "panel-token" not in kept
    assert len(asked) == 1


@pytest.mark.parametrize(("say", "want"), [
    ("导出", "export"), ("我要导出", "export"), ("帮我导出数据", "export"), ("导入", "import"), ("导入备份文件", "import"),
    ("导出持仓", None), ("导出csv", None),
])
def test_saying_it_only_opens_the_window(say: str, want: str | None) -> None:
    hit = match_tier0_ui_control(say)
    assert (hit and hit[:2]) == (("transfer.open", {"direction": want}) if want else None)
