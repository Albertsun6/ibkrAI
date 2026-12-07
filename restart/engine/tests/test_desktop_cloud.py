"""云备份 HTTP 边界回归。所有邮箱、会话和分块均为测试数据。"""

import hashlib
import json
import sqlite3
from contextlib import closing
from uuid import uuid4

import httpx
import pytest

from ibkr_engine import desktop_cloud as cloud


URL = "https://example.supabase.co"
KEY = "sb_publishable_offline"
UID = "00000000-0000-4000-8000-000000000001"
DEVICE = "00000000-0000-4000-8000-000000000002"
PROFILE = "a" * 64
SESSION = {"user": {"id": UID, "email": "paper@example.invalid"}, "access_token": "fake-access",
           "refresh_token": "fake-refresh", "expires_at": 2000000000}


class FakeSupabase:
    def __init__(self):
        self.objects = {}
        self.rows = {}
        self.fail_read = False
        self.fail_prune = False
        self.lost_response = False
        self.auth_calls = []
        self.rpc = []

    def __call__(self, request):
        path, query, method = request.url.path, request.url.params, request.method
        assert request.headers["apikey"] == KEY
        assert request.url.host == "example.supabase.co"
        if path.startswith("/auth/"):
            self.auth_calls.append((path, json.loads(request.content), dict(query)))
            return httpx.Response(200, json={} if path.endswith("/otp") else SESSION)
        assert request.headers["Authorization"] == "Bearer fake-access"
        if path.startswith("/storage/"):
            if method == "DELETE":
                for key in json.loads(request.content)["prefixes"]:
                    assert key.startswith(UID + "/")
                    self.objects.pop(key, None)
                return httpx.Response(200, json=[])
            key = path.split(cloud.BUCKET + "/", 1)[1]
            assert key.startswith(UID + "/")
            if method == "POST":
                assert key not in self.objects and request.headers["x-upsert"] == "false"
                self.objects[key] = request.content
                return httpx.Response(200, json={"Key": key})
            assert "/authenticated/" in path
            return httpx.Response(200, content=b"damaged" if self.fail_read else self.objects[key])
        if path.endswith("/rpc/ibkr_retire_backup_snapshots"):
            self.rpc.append(json.loads(request.content))
            return httpx.Response(503 if self.fail_prune else 204)
        assert path == "/rest/v1/ibkr_backup_manifests"
        if method == "POST":
            row = json.loads(request.content)
            row.update(created_at=f"2026-12-07T10:00:00.{len(self.rows):06d}+00:00", retired_at=None)
            self.rows[row["id"]] = row
            if self.lost_response:
                raise httpx.ReadTimeout("测试中隐藏服务端响应")
            return httpx.Response(201)
        if method == "DELETE":
            old_id = query["id"][3:]
            assert self.rows[old_id]["retired_at"]
            del self.rows[old_id]
            return httpx.Response(204)
        assert query["owner_id"] == "eq." + UID
        rows = sorted(self.rows.values(), key=lambda row: (row["created_at"], row["id"]), reverse=True)
        for key, v in query.items():
            if v.startswith("eq."):
                rows = [r for r in rows if r[key] == v[3:]]
            if v == "is.null":
                rows = [r for r in rows if r[key] is None]
            if v == "not.is.null":
                rows = [r for r in rows if r[key] is not None]
        offset = int(query["offset"])
        return httpx.Response(200, json=rows[offset:offset + int(query["limit"])])


@pytest.fixture
def setup_cloud(tmp_path, monkeypatch):
    # 缩小块以便跨块测试，真实上限由独立 SQL 门禁检查。
    monkeypatch.setattr(cloud, "CHUNK_SIZE", 32)
    api = FakeSupabase()
    client = cloud.CloudClient(URL, KEY, device_id=DEVICE, transport=httpx.MockTransport(api))
    path = tmp_path / "archive"
    path.write_bytes(cloud.ARCHIVE_MAGIC + b"\x01" * 80)
    return api, client, path


def test_verified_roundtrip_and_ambiguous_commit(setup_cloud, tmp_path):
    api, client, path = setup_cloud
    api.lost_response = True
    info = client.upload(SESSION, PROFILE, path)
    assert info["date"] == "2026-12-07" and info["profile_id"] == PROFILE
    assert info["device_id"] == DEVICE and info["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert info["chunk_count"] == 3 and len(api.objects) == 3
    assert api.rpc == [{"p_profile_id": PROFILE, "p_device_id": DEVICE}]
    assert client.list_backups(SESSION) == [info]
    out = tmp_path / "restored"
    client.download(SESSION, info["id"], out)
    assert out.read_bytes() == path.read_bytes()


def test_failed_upload_preserves_success_and_partial_cleanup(setup_cloud):
    api, client, path = setup_cloud
    previous = client.upload(SESSION, PROFILE, path)
    old_objects = api.objects.copy()
    api.fail_read = True
    with pytest.raises(cloud.CloudError, match="分块读回"):
        client.upload(SESSION, PROFILE, path)
    assert api.objects == old_objects and client.list_backups(SESSION) == [previous]
    assert len(api.rpc) == 1


def test_corrupt_download_never_replaces_existing_file(setup_cloud, tmp_path):
    api, client, path = setup_cloud
    info = client.upload(SESSION, PROFILE, path)
    key = next(k for k in api.objects if k.endswith("00001"))
    api.objects[key] = b"?" * len(api.objects[key])
    destination = tmp_path / "previous"
    destination.write_bytes(b"old copy")
    with pytest.raises(cloud.CloudError, match="完整性"):
        client.download(SESSION, info["id"], destination)
    assert destination.read_bytes() == b"old copy"
    assert not list(tmp_path.glob(".ibkr-download-*"))


def test_prune_only_own_profile_device_and_retry(setup_cloud):
    api, client, path = setup_cloud
    old = client.upload(SESSION, PROFILE, path)
    other = client.upload(SESSION, PROFILE, path, device_id=str(uuid4()))
    for i in [old["id"], other["id"]]:
        api.rows[i]["retired_at"] = "2026-12-07T22:00:00Z"
    api.fail_prune = True
    assert client.upload(SESSION, PROFILE, path)["cleanup_pending"]
    assert old["id"] in api.rows
    api.fail_prune = False
    client.upload(SESSION, PROFILE, path)
    assert old["id"] not in api.rows and other["id"] in api.rows
    assert not any(old["id"] in k for k in api.objects)
    assert any(other["id"] in k for k in api.objects)


def test_email_otp_and_refresh(setup_cloud):
    api, client, _ = setup_cloud
    client.request_code(SESSION["user"]["email"])
    session = client.verify_code(SESSION["user"]["email"], "123456")
    assert client.refresh(session) == SESSION
    assert api.auth_calls[0][1]["create_user"] is False
    assert api.auth_calls[1][1]["type"] == "email"
    assert api.auth_calls[2][2]["grant_type"] == "refresh_token"
    with pytest.raises(cloud.CloudError):
        client.verify_code(SESSION["user"]["email"], "")


@pytest.mark.parametrize(("action", "body", "status", "expected"), [
    ("verify", {"error_code": "otp_expired"}, 403, "验证码无效或已过期"),
    ("request", {"code": "otp_disabled"}, 422, "首次登录"),
    ("request", {"error_code": "signup_disabled"}, 422, "邀请"),
    ("request", {"error_code": "email_address_not_authorized"}, 400, "自定义 SMTP"),
    ("request", {"message": "private-provider-error"}, 500, "发信记录"),
])
def test_email_failure_gives_specific_next_step_without_disclosing_provider_detail(action, body, status, expected):
    client = cloud.CloudClient(URL, KEY, transport=httpx.MockTransport(
        lambda req: httpx.Response(status, json={**body, "private_detail": "private-provider-error"})))
    with pytest.raises(cloud.CloudError, match=expected) as failure:
        if action == "request":
            client.request_code(SESSION["user"]["email"])
        else:
            client.verify_code(SESSION["user"]["email"], "01234567")
    assert failure.value.status_code == status
    assert "private-provider-error" not in str(failure.value)


def test_new_and_old_cloud_manifest_account_labels(setup_cloud):
    api, client, path = setup_cloud
    current = client.upload(SESSION, PROFILE, path, mode="live", masked_account="U1***67")
    assert current["mode"] == "live" and current["masked_account"] == "U***67"
    assert client.list_backups(SESSION)[0]["masked_account"] == "U***67"
    previous = api.rows[current["id"]]
    del previous["mode"], previous["masked_account"]
    old = client.list_backups(SESSION)[0]
    assert old["mode"] == "paper" and old["masked_account"] == ""
    with pytest.raises(cloud.CloudError, match="已隐藏"):
        client.upload(SESSION, PROFILE, path, mode="paper", masked_account="DU00000000")
    assert len(api.rows) == 1


@pytest.mark.parametrize("url,key", [
    ("http://example.supabase.co", KEY), ("https://example.supabase.co@not-cloud.invalid", KEY),
    ("https://example.supabase.co/login", KEY), (URL, "sb_secret_only_for_servers"),
    ("https://example.supabase.co.invalid", KEY), (URL, "legacy-privileged-token"),
])
def test_reject_untrusted_endpoint_or_privileged_key(url, key):
    with pytest.raises(cloud.CloudError):
        cloud.CloudClient(url, key)


def test_rejects_plaintext_and_unsafe_identifiers(setup_cloud, tmp_path):
    api, client, path = setup_cloud
    path.write_bytes(b"SQLite format 3\x00")
    with pytest.raises(cloud.CloudError, match="已加密"):
        client.upload(SESSION, PROFILE, path)
    with pytest.raises(cloud.CloudError):
        client.upload(SESSION, "../another-user", path)
    with pytest.raises(cloud.CloudError):
        client.download(SESSION, "../another-user", tmp_path / "backup")
    assert api.objects == {} and api.rows == {}


def test_two_installations_restore_committed_wallet_and_preferences(tmp_path):
    from ibkr_engine.db import init_db
    from ibkr_engine.desktop_archive import ArchiveError, new_recovery_code
    from ibkr_engine.desktop_state import DesktopState

    class TestKeys(dict):
        def get(self, name):
            return super().get(name, "")

        def set(self, name, value):
            self[name] = value

    backend = FakeSupabase()

    def installation(name, keys):
        state = DesktopState(tmp_path / name, keys=keys)
        state.cloud = cloud.CloudClient(URL, KEY, device_id=state.settings["device_id"],
                                       transport=httpx.MockTransport(backend))
        return state

    source = installation("源电脑", TestKeys())
    source.set_probe(7497, {"profile_id": PROFILE, "masked_account": "DU••••01"})
    source.connect_probed(PROFILE)
    source.data_dir.mkdir(parents=True)
    init_db(source.data_dir / "engine.db").close()
    preference = '{"members":["TEST"]}'
    (source.data_dir / "picks_manual.json").write_text(preference)
    desk = {"desk.watch": ["TEST"], "desk.gCells": ["TEST"], "desk.scr": {"sectors": ["科技"]}}
    (source.data_dir / "desktop_prefs.json").write_text(json.dumps(desk))
    recovery = source.recovery()
    source.confirm_recovery(recovery)
    source.cloud_login(SESSION["user"]["email"], "123456")
    source.bind_cloud(PROFILE, SESSION["user"]["email"])
    with closing(sqlite3.connect(source.data_dir / "engine.db")) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO op_reports VALUES(1,'已提交的报告','t','t')")
        writer.execute("INSERT INTO op_report_fills VALUES(1,'成交一','t')")
        writer.execute("INSERT INTO outbound_events VALUES('event','draft.pending_confirm','{}','t',NULL)")
        writer.commit()
        writer.execute("INSERT INTO op_reports VALUES(2,'未提交的报告','t','t')")
        writer.execute("INSERT INTO op_report_fills VALUES(2,'成交二','t')")
        snap = source.backup()
        writer.rollback()

    assert all("已提交的报告".encode() not in content for content in backend.objects.values())
    dest_keys = TestKeys()
    dest = installation("新电脑", dest_keys)
    assert dest.settings["device_id"] != source.settings["device_id"]
    dest.cloud_login(SESSION["user"]["email"], "654321")
    assert dest.list_backups()[0]["id"] == snap["id"]
    with pytest.raises(ArchiveError):
        dest.restore_cloud(snap["id"], new_recovery_code())
    assert not dest.profile_id

    # 重开再恢复同一备份。报告、归属和待发送队列应保持相同。
    for _ in range(2):
        dest = installation("新电脑", dest_keys)
        dest.restore_cloud(snap["id"], recovery)
        assert dest.profile_id == PROFILE
        assert dest.settings["online"] is False and not dest.trade_this_session
        assert dest.data_dir.joinpath("picks_manual.json").read_text() == preference
        assert json.loads((dest.data_dir / "desktop_prefs.json").read_text()) == desk
        with closing(sqlite3.connect(dest.data_dir / "engine.db")) as restored:
            assert restored.execute("SELECT id,name FROM op_reports").fetchall() == [(1, "已提交的报告")]
            assert restored.execute("SELECT report_id,exec_id FROM op_report_fills").fetchall() == [(1, "成交一")]
            assert restored.execute("SELECT count(*) FROM outbound_events WHERE delivered_at IS NULL").fetchone() == (0,)
            assert restored.execute("PRAGMA foreign_key_check").fetchall() == []
