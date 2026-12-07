"""以两个券商账户、两位云用户和两个项目验证账本归属。全部使用临时目录。"""

import json
import shutil
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import pytest

from ibkr_engine.db import init_db
from ibkr_engine.desktop_archive import ARCHIVE_MAGIC, _decrypt, _encrypt, _key
from ibkr_engine.desktop_state import DesktopState

A, B = "a" * 64, "b" * 64
U1, U2 = str(uuid.UUID(int=1)), str(uuid.UUID(int=2))
E1, E2 = "one@example.invalid", "two@example.invalid"


class Keys(dict):
    def get(self, name):
        return super().get(name, "")

    def set(self, name, value):
        self[name] = value


class Cloud:
    def __init__(self, name="original"):
        self.url = f"https://{name}.supabase.co"
        self.records = []
        self.offline = False
        self.started = self.finish = None

    def verify_code(self, email, code):
        return {"user": {"id": {E1: U1, E2: U2}[email], "email": email}, "expires_at": 9999999999}

    def list_backups(self, session):
        return [row for row, owner, blob in self.records if owner == session["user"]["id"]]

    def upload(self, session, pid, path, *, mode, masked_account):
        if self.offline:
            raise OSError("测试断网")
        if self.started:
            self.started.set()
            assert self.finish.wait(5)
        blob = path.read_bytes()
        assert blob.startswith(ARCHIVE_MAGIC)
        row = {"id": str(uuid.uuid4()), "profile_id": pid, "mode": mode,
               "masked_account": masked_account, "size": len(blob)}
        self.records.append((row, session["user"]["id"], blob))
        return row

    def download(self, session, backup_id, path):
        row, owner, blob = next(r for r in self.records if r[0]["id"] == backup_id)
        assert row in self.list_backups(session)
        path.write_bytes(blob)


def open_account(state, pid=A, mode="paper", terminal="tws", port=7497):
    mask = "DU***01" if mode == "paper" else "U***02"
    state.set_probe(port, {"profile_id": pid, "masked_account": mask}, mode=mode, terminal=terminal)
    state.connect_probed(pid)
    state.restart = False
    state.settings["online"] = False
    state.data_dir.mkdir(parents=True, exist_ok=True)
    with closing(init_db(state.data_dir / "engine.db")) as db:
        db.execute("INSERT OR IGNORE INTO op_reports VALUES(1,?,'t','t')", (pid,))
        db.commit()
    return state.recovery()


def read_report(state):
    with closing(init_db(state.data_dir / "engine.db")) as db:
        return db.execute("SELECT name FROM op_reports").fetchone()[0]


def test_broker_identity_is_independent_of_terminal_and_daily_handles_both_ledgers(tmp_path):
    cloud = Cloud()
    s = DesktopState(tmp_path, keys=Keys(), cloud=cloud)
    code = open_account(s)
    directory = s.data_dir
    s.cloud_login(E1, "123456")
    assert not s.bind_cloud(A, E1, recovery_code=code)["pending"]
    assert open_account(s, A, "paper", "ibgateway", 4002) == code
    assert s.data_dir == directory and s.terminal == "ibgateway"
    second_code = open_account(s, B, "live", "tws", 7496)
    second_dir = s.data_dir
    assert directory != second_dir and second_dir.parent.parent.name == "live"
    assert s.bind_cloud(B, E1, recovery_code=second_code)["mode"] == "live"
    open_account(s, B, "live", "ibgateway", 4001)
    assert s.data_dir == second_dir and len(s.accounts()) == 2
    s.select_profile(A)
    assert s.data_dir == directory and s.settings["port"] == 4002 and s.terminal == "ibgateway"
    s.restart = False
    for profile in s.settings["profiles"].values():
        profile["last_backup"] = ""
    s.daily_backup()
    assert [(r["profile_id"], uid, r["mode"]) for r, uid, _ in cloud.records] == [
        (A, U1, "paper"), (B, U1, "live"), (A, U1, "paper"), (B, U1, "live")]
    with pytest.raises(ValueError):
        open_account(s, A, "live", "tws", 7496)


def test_explicit_binding_survives_network_failure_and_wrong_logins(tmp_path):
    keys, original = Keys(), Cloud()
    s = DesktopState(tmp_path, keys=keys, cloud=original)
    code = open_account(s)
    s.cloud_login(E1, "123456")
    with pytest.raises(ValueError):
        s.backup()
    with pytest.raises(ValueError):
        s.bind_cloud(B, E1)
    with pytest.raises(ValueError):
        s.bind_cloud(A, E2)
    original.offline = True
    assert s.bind_cloud(A, E1, recovery_code=code)["pending"]
    s = DesktopState(tmp_path, keys=keys, cloud=original)
    assert s.binding_status()["matches"] and s.profile["daily"] and not original.records
    s.cloud_logout()
    s.cloud_login(E2, "234567")
    for fn in (s.backup, lambda: s.bind_cloud(A, E2), lambda: s.backup_options(
            daily=True, include_ai=False, include_reports=False)):
        with pytest.raises(ValueError, match="其他云"):
            fn()
    s.daily_backup()
    assert s.profile["daily"] and s.binding_status()["uid"] == U1 and not original.records
    other = Cloud("alternative")
    s.cloud = other
    s.cloud_login(E1, "123456")
    with pytest.raises(ValueError, match="其他云"):
        s.backup()
    with pytest.raises(ValueError, match="其他云"):
        s.bind_cloud(A, E1)
    s.cloud = original
    original.offline = False
    s.cloud_login(E1, "123456")
    s.daily_backup()
    assert [owner for _, owner, _ in original.records] == [U1]
    assert not other.records


def test_switching_login_cannot_redirect_an_upload_in_progress(tmp_path):
    cloud = Cloud()
    s = DesktopState(tmp_path, keys=Keys(), cloud=cloud)
    code = open_account(s)
    s.cloud_login(E1, "123456")
    s.bind_cloud(A, E1, recovery_code=code)
    cloud.started, cloud.finish = Event(), Event()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(s.backup)
        assert cloud.started.wait(5)
        second = pool.submit(s.cloud_login, E2, "234567")
        cloud.finish.set()
        assert first.result(timeout=5)["profile_id"] == A
        second.result(timeout=5)
    assert all(owner == U1 for _, owner, _ in cloud.records)
    with pytest.raises(ValueError, match="其他云"):
        s.backup()


def test_restore_other_owned_ledger_and_rollback_never_move_binding(tmp_path):
    cloud = Cloud()
    s = DesktopState(tmp_path / "first", keys=Keys(), cloud=cloud)
    code = open_account(s, B, "live", "ibgateway", 4001)
    s.cloud_login(E1, "123456")
    record = s.bind_cloud(B, E1, recovery_code=code)
    local = tmp_path / "portable.hetian"
    s.export(local)
    d = DesktopState(tmp_path / "second", keys=Keys(), cloud=cloud)
    open_account(d)
    original_a = d.data_dir
    d.cloud_login(E2, "234567")
    with pytest.raises(ValueError, match="其他云"):
        d.restore(local, code, expected_profile_id=B)
    assert d.profile_id == A and d.data_dir == original_a and read_report(d) == A
    assert not d.list_backups()
    d.cloud_login(E1, "123456")
    with pytest.raises(ValueError, match="不匹配"):
        d.restore_cloud(record["id"], code)
    d.restore_cloud(record["id"], code, expected_profile_id=B)
    assert d.mode == "live" and d.terminal == "ibgateway" and d.settings["port"] == 4001
    assert d.binding_status()["uid"] == U1 and read_report(d) == B
    d.restart = False
    d.restore(local, code)
    d.restart = False
    d.rollback()
    assert d.binding_status()["matches"] and read_report(d) == B
    d.select_profile(A)
    assert d.data_dir == original_a and read_report(d) == A
    offline = DesktopState(tmp_path / "offline", keys=Keys(), cloud=Cloud("other"))
    offline.restore(local, code)
    assert offline.binding_status()["project"] == cloud.url and read_report(offline) == B
    offline.cloud_login(E1, "123456")
    with pytest.raises(ValueError, match="其他云"):
        offline.backup()


def test_preexisting_owner_requires_positive_original_project_evidence(tmp_path):
    s = DesktopState(tmp_path / "desktop", keys=Keys(), cloud=Cloud("other"))
    code = open_account(s)
    s.profile.update(cloud_owner=U1, code_saved=True, daily=True)
    s.save()
    s.cloud_login(E1, "123456")
    assert s.binding_status()["legacy"]
    with pytest.raises(ValueError, match="缺少原云项目"):
        s.bind_cloud(A, E1)
    local = tmp_path / "old-owner.hetian"
    s.export(local)
    recreated = DesktopState(tmp_path / "next", keys=Keys(), cloud=Cloud())
    recreated.restore(local, code)
    assert recreated.binding_status()["legacy"] and recreated.binding_status()["uid"] == U1
    recreated.restart = False
    recreated.cloud_login(E2, "234567")
    with pytest.raises(ValueError, match="其他云"):
        recreated.bind_cloud(A, E2)
    recreated.cloud_login(E1, "123456")
    old = {"id": str(uuid.uuid4()), "profile_id": A, "mode": "paper", "size": local.stat().st_size}
    recreated.cloud.records.append((old, U1, local.read_bytes()))
    assert not recreated.bind_cloud(A, E1)["pending"]
    assert recreated.binding_status()["matches"] and not recreated.binding_status()["legacy"]


def test_database_identity_survives_copy_as_legacy_source(tmp_path):
    cloud = Cloud()
    source = DesktopState(tmp_path / "source", keys=Keys(), cloud=cloud)
    code = open_account(source, B, "live", "tws", 7496)
    source.initialize_ledger()
    source.cloud_login(E1, "123456")
    source.bind_cloud(B, E1, recovery_code=code)
    target = DesktopState(tmp_path / "target", keys=Keys(), cloud=cloud)
    open_account(target)
    target.initialize_ledger()
    target.cloud_login(E2, "234567")
    with pytest.raises(ValueError):
        target.migrate(str(source.data_dir))
    assert target.profile_id == A and read_report(target) == A
    shutil.copyfile(source.data_dir / "engine.db", target.data_dir / "engine.db")
    assert target.runtime_directory() != target.data_dir and target.recovery_problem


def test_v1_file_keeps_unknown_project_until_cloud_proof(tmp_path):
    s = DesktopState(tmp_path / "first", keys=Keys(), cloud=Cloud())
    code = open_account(s)
    s.confirm_recovery(code)
    archive = tmp_path / "old.hetian"
    s.export(archive)
    src, dest = tmp_path / "base.zip", tmp_path / "v1.zip"
    _decrypt(archive, src, _key(code))
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dest, "w") as zout:
        meta = json.loads(zin.read("manifest.json"))
        for k in ("owner_unverified", "cloud_binding", "terminal", "masked_account"):
            meta.pop(k)
        meta["version"] = 1
        zout.writestr("manifest.json", json.dumps(meta))
        for name in meta["sha256"]:
            zout.writestr(name, zin.read(name))
    with archive.open("wb") as out:
        _encrypt(dest, out, _key(code))
    d = DesktopState(tmp_path / "next", keys=Keys(), cloud=Cloud("other"))
    d.restore(archive, code)
    assert d.mode == "paper" and d.binding_status()["legacy"]
    d.cloud_login(E2, "234567")
    with pytest.raises(ValueError, match="缺少原云项目"):
        d.bind_cloud(A, E2)


def test_another_holders_snapshot_of_same_broker_account_is_not_owner_proof(tmp_path):
    original = DesktopState(tmp_path / "original", keys=Keys(), cloud=Cloud())
    code = open_account(original)
    original.confirm_recovery(code)
    original.profile["owner_unverified"] = True
    original.save()
    other = DesktopState(tmp_path / "other", keys=Keys(), cloud=original.cloud)
    other_code = open_account(other)
    other.cloud_login(E2, "123456")
    other.bind_cloud(A, E2, recovery_code=other_code)
    original.cloud_login(E2, "123456")
    with pytest.raises(ValueError, match="原云项目"):
        original.bind_cloud(A, E2, recovery_code=code)
    assert len(original.cloud.records) == 1
    assert original.binding_status()["legacy"] and not original.binding_status()["bound"]


def test_private_paths_do_not_change_existing_support_parent_or_embed_credentials(tmp_path):
    support = tmp_path / "shared-parent"
    support.mkdir(mode=0o755)
    support.chmod(0o755)
    state = DesktopState(support, keys=Keys(), cloud=Cloud())
    code = open_account(state)
    state.runtime_directory()
    state.initialize_ledger()
    state.cloud_login(E1, "654321")
    state.keys.set("gemini", "synthetic-api-key-for-private-storage-test")
    state.bind_cloud(A, E1, recovery_code=code)
    marker = state.profile_root(A) / "cloud-binding.json"
    assert support.stat().st_mode & 0o777 == 0o755
    for item in (state.path, marker):
        assert item.stat().st_mode & 0o777 == 0o600
        text = item.read_text()
        assert code not in text and "synthetic-api-key-for-private-storage-test" not in text
        assert "654321" not in text
    for directory in (state.data_dir, state.profile_root(A)):
        assert directory.stat().st_mode & 0o777 == 0o700
    assert E1 in state.path.read_text()  # 已绑定的邮箱是本机配置元数据，设置文件由当前用户独占。
    open_account(state, B, "live", "tws", 7496)
    for pid in (A, B):
        state.profile_root(pid).chmod(0o755)  # 旧安装可能将专用账户目录建成可遍历。
    DesktopState(support, keys=state.keys, cloud=state.cloud)
    assert support.stat().st_mode & 0o777 == 0o755
    assert all(state.profile_root(pid).stat().st_mode & 0o777 == 0o700 for pid in (A, B))


def test_partial_settings_corruption_keeps_valid_ledgers_and_original_file(tmp_path):
    keys = Keys()
    state = DesktopState(tmp_path, keys=keys, cloud=Cloud())
    open_account(state, A)
    healthy_dir = state.data_dir
    open_account(state, B, "live", "ibgateway", 4001)
    damaged_dir = state.data_dir
    installation_id = state.settings["device_id"]
    state.profile["generation"] = "unusable"
    state.settings["online"] = True
    state.save()
    original = state.path.read_bytes()
    again = DesktopState(tmp_path, keys=keys, cloud=Cloud())
    assert again.error and not again.profile_id and again.settings["online"] is False
    assert again.settings["device_id"] == installation_id
    preserved = list(tmp_path.glob("settings-unreadable-*.json"))
    assert len(preserved) == 1 and preserved[0].read_bytes() == original
    assert preserved[0].stat().st_mode & 0o777 == 0o600 and damaged_dir.joinpath("engine.db").exists()
    assert again.accounts()[0]["profile_id"] == A
    again.select_profile(A)
    assert again.runtime_directory() == healthy_dir and read_report(again) == A


def test_invalid_profile_map_does_not_break_recovery_or_rewrite_future_versions(tmp_path):
    state = DesktopState(tmp_path, keys=Keys(), cloud=Cloud())
    state.settings.update(profiles=[], active_profile=A)
    state.save()
    clean = DesktopState(tmp_path, keys=Keys(), cloud=Cloud())
    assert clean.accounts() == [] and clean.runtime_directory() == tmp_path / "unbound"
    assert "损坏" in clean.error
    future = '{"version":99,"future":"保留内容"}'
    clean.path.write_text(future)
    with pytest.raises(ValueError, match="版本"):
        DesktopState(tmp_path, keys=Keys(), cloud=Cloud())
    assert clean.path.read_text() == future
