"""验证在线快照、恢复边界和旧安装迁移；全部数据均在测试临时目录。"""

import base64
import io
import json
import secrets
import sqlite3
import zipfile
from contextlib import closing

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ibkr_engine.db import init_db
from ibkr_engine.desktop_archive import (
    ARCHIVE_MAGIC, ArchiveError, create_archive, import_legacy, new_recovery_code, restore_archive,
)

PROFILE = "1" * 64
SECRET = "sensitive-confirmation-value"
AI_TEXT = "这是一段仅本机保留的会话"
WHEN = "2026-12-01T10:00:00+00:00"


def add_draft(db, identity, state, extra):
    db.execute(
        "INSERT INTO drafts(id,idempotency_key,strategy_id,rule_id,symbol,con_id,side,qty,order_type,"
        "limit_price,reason,state,target_qty,current_qty,notional_usd,created_at,updated_at,extra_json) "
        "VALUES(?,?,'demo','rule','TEST',1,'BUY',1,'LMT',1,'测试',?,1,0,1,?,?,?)",
        (identity, "dedup-" + identity, state, WHEN, WHEN, json.dumps(extra)),
    )


@pytest.fixture
def source(tmp_path):
    base = tmp_path / "source"
    base.mkdir()
    init_db(base / "engine.db").close()
    writer = sqlite3.connect(base / "engine.db")
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("INSERT INTO daily_nav(day_et,nav,recorded_at) VALUES('2026-12-01',1234,?)", (WHEN,))
    writer.execute("INSERT INTO daily_reports VALUES('2026-12-01','日记',?)", (WHEN,))
    writer.execute("INSERT INTO op_reports VALUES(4,'手工报告',?,?)", (WHEN, WHEN))
    writer.execute("INSERT INTO op_report_fills VALUES(4,'execution',?)", (WHEN,))
    writer.execute("INSERT INTO ai_sessions VALUES('s','demo','会话','',?,?)", (WHEN, WHEN))
    writer.execute("INSERT INTO ai_messages(session_id,role,content,created_at) VALUES('s','user',?,?)",
                   (AI_TEXT, WHEN))
    writer.execute("INSERT INTO engine_meta VALUES('global_cancel_token',?)", (SECRET,))
    writer.execute("INSERT INTO engine_meta VALUES('chat_pending',?)", (SECRET,))
    writer.execute("INSERT INTO outbound_events VALUES('same-key','draft.pending_confirm',?,?,NULL)",
                   (SECRET, WHEN))
    add_draft(writer, "pending", "PENDING_CONFIRM", {"confirm_token": SECRET})
    add_draft(writer, "uncertain", "SUBMITTING", {"bracket_ids": {"parent": {"order_id": 26}}})
    add_draft(writer, "typed-leg", "SUBMITTING", {})
    writer.execute("UPDATE drafts SET stop_loss_order_id=27 WHERE id='typed-leg'")
    add_draft(writer, "completed", "FILLED", {"contract_desc": "history"})
    writer.commit()
    (base / "picks_manual.json").write_text('{"members":[]}')
    (base / ".env").write_text(SECRET)
    (base / "panel_csrf_token.txt").write_text(SECRET)
    (base / "flex").mkdir()
    (base / "flex" / "last.xml").write_text('<Flex accountId="DU00000000"/>')
    try:
        yield base
    finally:
        writer.close()


def make_archive(source, tmp_path, **options):
    path = tmp_path / "data.backup"
    code = new_recovery_code()
    create_archive(source, path, profile_id=PROFILE, mode="paper", recovery_code=code, **options)
    return path, code


def test_wal_snapshot_privacy_and_no_replay(source, tmp_path):
    assert (source / "engine.db-wal").stat().st_size > 0
    path, code = make_archive(source, tmp_path)
    assert path.read_bytes().startswith(ARCHIVE_MAGIC)
    assert not zipfile.is_zipfile(path)
    assert path.stat().st_mode & 0o077 == 0
    dest = tmp_path / "restored"
    dest.mkdir()
    result = restore_archive(path, dest, expected_profile_id=PROFILE, recovery_code=code.lower())
    assert result["profile_id"] == PROFILE and result["mode"] == "paper"
    assert {p.name for p in dest.iterdir()} == {"engine.db", "picks_manual.json"}
    assert json.loads((dest / "picks_manual.json").read_text()) == {"members": []}
    with closing(sqlite3.connect(dest / "engine.db")) as db:
        assert db.execute("SELECT nav FROM daily_nav").fetchone() == (1234,)
        assert db.execute("SELECT state,idempotency_key FROM drafts WHERE id='pending'").fetchone() == (
            "EXPIRED", "dedup-pending")
        assert db.execute("SELECT state,ib_order_id FROM drafts WHERE id='uncertain'").fetchone() == (
            "SUBMITTED", 26)
        assert db.execute("SELECT state,ib_order_id FROM drafts WHERE id='typed-leg'").fetchone() == (
            "SUBMITTED", 27)
        assert db.execute("SELECT state FROM drafts WHERE id='completed'").fetchone() == ("FILLED",)
        assert db.execute("SELECT COUNT(*) FROM draft_transitions").fetchone() == (3,)
        meta = dict(db.execute("SELECT key,value FROM engine_meta"))
        assert set(meta) == {"paused", "desktop.ledger"} and meta["paused"] == "1"
        assert json.loads(meta["desktop.ledger"])["profile_id"] == PROFILE
        assert db.execute("SELECT COUNT(*) FROM outbound_events WHERE delivered_at IS NULL").fetchone() == (0,)
        assert db.execute("SELECT event_key FROM outbound_events").fetchone() == ("same-key",)
        assert db.execute("SELECT COUNT(*) FROM ai_sessions").fetchone() == (0,)
        assert db.execute("SELECT name,exec_id FROM op_reports JOIN op_report_fills ON id=report_id").fetchone() == (
            "手工报告", "execution")
        assert db.execute("SELECT markdown FROM daily_reports").fetchone() == ("日记",)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    raw = (dest / "engine.db").read_bytes()
    assert SECRET.encode() not in raw and AI_TEXT.encode() not in raw
    with closing(sqlite3.connect(source / "engine.db")) as db:
        assert db.execute("SELECT state FROM drafts WHERE id='pending'").fetchone() == ("PENDING_CONFIRM",)
        assert db.execute("SELECT value FROM engine_meta WHERE key='global_cancel_token'").fetchone() == (SECRET,)


def test_optional_ai_and_flex(source, tmp_path):
    (source / "desktop_prefs.json").write_text('{"desk.watch":["TEST"]}')
    path, code = make_archive(source, tmp_path, include_ai=True, include_reports=True)
    dest = tmp_path / "destination"
    dest.mkdir()
    assert restore_archive(path, dest, recovery_code=code)["include_reports"] is True
    with closing(sqlite3.connect(dest / "engine.db")) as db:
        assert db.execute("SELECT content FROM ai_messages").fetchone() == (AI_TEXT,)
    assert (dest / "flex" / "last.xml").is_file()
    assert "DU00000000" not in (dest / "flex" / "last.xml").read_text()
    assert json.loads((dest / "desktop_prefs.json").read_text()) == {"desk.watch": ["TEST"]}


def test_off_device_payload_is_already_sanitized(source, tmp_path):
    path, code = make_archive(source, tmp_path)
    key = base64.b32decode(code.replace("-", "") + "====")
    raw = path.read_bytes()[len(ARCHIVE_MAGIC):]
    plain = AESGCM(key).decrypt(raw[:12], raw[12:], ARCHIVE_MAGIC)
    with zipfile.ZipFile(io.BytesIO(plain)) as archive:
        assert set(archive.namelist()) == {"engine.db", "manifest.json", "picks_manual.json"}
        snapshot = archive.read("engine.db")
        assert SECRET.encode() not in snapshot
        assert AI_TEXT.encode() not in snapshot

    unsafe = io.BytesIO()
    with zipfile.ZipFile(unsafe, "w") as archive:
        for name in ("manifest.json", "engine.db", "../unexpected"):
            archive.writestr(name, b"{}")
    nonce = secrets.token_bytes(12)
    path.write_bytes(ARCHIVE_MAGIC + nonce + AESGCM(key).encrypt(nonce, unsafe.getvalue(), ARCHIVE_MAGIC))
    dest = tmp_path / "isolated"
    dest.mkdir()
    with pytest.raises(ArchiveError, match="清单"):
        restore_archive(path, dest, recovery_code=code)
    assert not list(dest.iterdir()) and not (tmp_path / "unexpected").exists()


@pytest.mark.parametrize("failure", ["wrong-account", "wrong-code", "corrupt", "truncated", "wrong-format"])
def test_restore_failure_keeps_staging_empty(source, tmp_path, failure):
    path, code = make_archive(source, tmp_path)
    expected = PROFILE
    if failure == "wrong-account":
        expected = "2" * 64
    elif failure == "wrong-code":
        code = new_recovery_code()
    elif failure == "corrupt":
        raw = bytearray(path.read_bytes())
        raw[-18] ^= 1
        path.write_bytes(raw)
    elif failure == "truncated":
        path.write_bytes(ARCHIVE_MAGIC)
    else:
        path.write_bytes(b"unknown")
    dest = tmp_path / "staging"
    dest.mkdir()
    with pytest.raises(ArchiveError):
        restore_archive(path, dest, recovery_code=code, expected_profile_id=expected)
    assert not list(dest.iterdir())


def test_legacy_and_existing_destination_are_preserved(source, tmp_path):
    dest = tmp_path / "staging"
    dest.mkdir()
    watchlist = tmp_path / "watchlist-old.json"
    watchlist.write_text('{"groups":[]}')
    import_legacy(source, dest, watchlist_path=watchlist)
    assert (dest / "watchlist_panel.json").read_text() == watchlist.read_text()
    assert not (dest / ".env").exists()
    with closing(sqlite3.connect(dest / "engine.db")) as db:
        assert db.execute("SELECT value FROM engine_meta WHERE key='paused'").fetchone() == ("1",)
        assert db.execute("SELECT state FROM drafts WHERE id='pending'").fetchone() == ("EXPIRED",)
        assert db.execute("SELECT content FROM ai_messages").fetchone() == (AI_TEXT,)
    with pytest.raises(ArchiveError, match="空目录"):
        import_legacy(source, dest)


def test_incompatible_schema_and_unsafe_paths_preserve_previous_backup(source, tmp_path):
    path, code = make_archive(source, tmp_path)
    previous = path.read_bytes()
    with closing(sqlite3.connect(source / "engine.db")) as db:
        db.execute("CREATE TABLE future_secret(data TEXT)")
        db.commit()
    with pytest.raises(ArchiveError, match="不兼容"):
        create_archive(source, path, profile_id=PROFILE, mode="paper", recovery_code=code)
    assert path.read_bytes() == previous
    with pytest.raises(ArchiveError, match="模式"):
        create_archive(source, path, profile_id=PROFILE, mode="invalid", recovery_code=code)
    with pytest.raises(ArchiveError, match="其他文件"):
        create_archive(source, source / "engine.db", profile_id=PROFILE, mode="paper", recovery_code=code)


def test_does_not_follow_preferences_symlink(source, tmp_path):
    path = source / "screening_config.json"
    path.symlink_to(source / ".env")
    with pytest.raises(ArchiveError, match="符号链接"):
        make_archive(source, tmp_path)
    assert not (tmp_path / "data.backup").exists()


def test_desktop_preferences_reject_unknown_private_fields(source, tmp_path):
    (source / "desktop_prefs.json").write_text('{"desk.watch":["TEST"], "password":"private"}')
    with pytest.raises(ValueError):
        make_archive(source, tmp_path)
    assert not (tmp_path / "data.backup").exists()


def test_business_preferences_round_trip_while_user_configs_and_machine_files_stay_local(source, tmp_path):
    from ibkr_engine.list_layout import save_layout, load_layouts
    from ibkr_engine.order_presets import save_order_presets, load_order_presets
    from ibkr_engine.table_config import save_desk_table, load_desk_tables
    from ibkr_engine.watchlist_panel import PanelWatchlist

    watch = PanelWatchlist(source / "watchlist_panel.json")
    assert watch.add_contract({"symbol": "TEST", "con_id": 90001, "sec_type": "STK"})["ok"]
    save_layout(source / "list_columns.json", "positions", {"order": ["symbol", "qty"], "hidden": ["qty"]})
    save_order_presets(source, {"STK": {"default_qty": 17}})
    save_desk_table(source / "desk_tables.json", "positions", {"trunc_int": True})
    for name in (".claude/settings.json", ".codex/config.toml", "settings.json", "cloud.json",
                 "logs/engine.log", "market_cache/TEST.json", "api_anomalies.json"):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SECRET)
    archive, code = make_archive(source, tmp_path)
    dest = tmp_path / "restored"
    dest.mkdir()
    restore_archive(archive, dest, recovery_code=code, expected_profile_id=PROFILE)
    assert PanelWatchlist(dest / "watchlist_panel.json").symbols() == ["TEST"]
    assert load_order_presets(dest)["STK"]["default_qty"] == 17
    assert load_desk_tables(dest / "desk_tables.json")["positions"]["trunc_int"] is True
    assert load_layouts(dest / "list_columns.json")["positions"]["hidden"] == ["qty"]
    assert {p.name for p in dest.iterdir()} == {
        "engine.db", "picks_manual.json", "watchlist_panel.json", "list_columns.json", "order_presets.json", "desk_tables.json"
    }
