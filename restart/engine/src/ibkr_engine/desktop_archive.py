"""桌面模拟盘的加密快照。快照只包含本地业务数据，恢复在独立目录完成。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from ibkr_engine.db import SCHEMA, init_db
from ibkr_engine.flex import redact_account_ids

ARCHIVE_MAGIC = b"IBKRAI-BACKUP\x01"
_BLOCK = 256 * 1024
_DB = "engine.db"
_FLEX = "flex/last.xml"
_JSON_FILES = (
    "picks_manual.json", "order_presets.json", "list_columns.json",
    "desk_tables.json", "screening_config.json", "watchlist_panel.json", "desktop_prefs.json",
)
_META = (
    "trader.config", "flex.interest_summary", "flex.coverage_from",
    "flex.coverage_to", "flex.last_ok_at", "flex.nav_count", "flex.trade_count",
    "desktop.ledger",
)


class ArchiveError(ValueError):
    """可直接呈现在本机面板上的归档错误。"""


def new_recovery_code() -> str:
    text = base64.b32encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def _key(code: str) -> bytes:
    text = "".join(code.split()).replace("-", "").upper()
    if not re.fullmatch("[A-Z2-7]{52}", text):
        raise ArchiveError("恢复码格式无效，请检查完整的恢复码")
    try:
        key = base64.b32decode(text + "====")
    except binascii.Error as exc:
        raise ArchiveError("恢复码格式无效") from exc
    if base64.b32encode(key).decode("ascii").rstrip("=") != text:
        raise ArchiveError("恢复码末尾字符无效")
    return key


def _identity(profile_id: str, mode: str) -> None:
    if mode not in ("paper", "live") or not isinstance(profile_id, str) or not re.fullmatch("[0-9a-f]{64}", profile_id):
        raise ArchiveError("快照的账户或模式无效")


def validated_binding(value: dict | None) -> dict | None:
    """空项目只表示早期数据中尚待证明归属的 UID，不能作为上传授权。"""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ArchiveError("云归属格式无效")
    project = value.get("project", "")
    email = value.get("email", "")
    if (not isinstance(project, str) or (project and not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", project))
            or not isinstance(email, str) or len(email) > 254 or any(ch.isspace() for ch in email)):
        raise ArchiveError("云归属信息无效")
    try:
        uid = str(uuid.UUID(str(value["uid"])))
    except (KeyError, ValueError) as exc:
        raise ArchiveError("云用户编号无效") from exc
    return {"project": project, "uid": uid, "email": email}


def ledger_metadata(db_path: Path) -> dict:
    if not db_path.exists():
        return {}
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT value FROM engine_meta WHERE key='desktop.ledger'").fetchone()
    if not row:
        return {}
    value = json.loads(row[0])
    if not isinstance(value, dict):
        raise ArchiveError("账本归属标记无效")
    _identity(value.get("profile_id"), value.get("mode"))
    value["cloud_binding"] = validated_binding(value.get("cloud_binding"))
    return value


def stamp_ledger(db_path: Path, profile_id: str, mode: str, binding: dict | None, *, owner_unverified: bool = False) -> None:
    """保留数据库本身的身份，防止通过旧目录迁移把已绑定账本导入另一人名下。"""
    _identity(profile_id, mode)
    prior = ledger_metadata(db_path)
    owner = validated_binding(binding)
    if prior and (prior["profile_id"] != profile_id or prior["mode"] != mode):
        raise ArchiveError("数据库属于另一个券商账户或模式")
    if existing := prior.get("cloud_binding"):
        if not owner or owner["uid"] != existing["uid"] or (existing["project"] and owner["project"] != existing["project"]):
            raise ArchiveError("数据库的云归属与目标账本不一致")
    record = {"profile_id": profile_id, "mode": mode, "cloud_binding": owner,
              "owner_unverified": not (owner and owner["project"]) and bool(owner_unverified or prior.get("owner_unverified"))}
    if prior == record:
        return
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("INSERT OR REPLACE INTO engine_meta(key,value) VALUES('desktop.ledger',?)", (json.dumps(record),))


def _file(path: Path, root: Path) -> bool:
    """可选项可以缺失，但用户目录内的符号链接不可随归档跨出目录。"""
    for candidate in (path, *path.parents):
        if candidate.is_symlink():
            raise ArchiveError("归档数据目录中存在符号链接")
        if candidate == root:
            break
    if not path.exists():
        return False
    if not path.is_file():
        raise ArchiveError("归档数据项必须是普通文件")
    return True


def _check_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA user_version").fetchone()[0] != 0:
        raise ArchiveError("此版本无法读取该数据库版本")
    # 旧版本可以缺列、缺表。未知表或字段可能保存新凭据，交由匹配版本处理。
    catalog = conn.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'").fetchall()
    with closing(sqlite3.connect(":memory:")) as template:
        template.executescript(SCHEMA)
        allowed = {row[0] for row in template.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        tables = set()
        for kind, name, sql in catalog:
            if kind == "index":
                continue
            if kind != "table" or name not in allowed or "VIRTUAL TABLE" in sql.upper():
                raise ArchiveError("数据库结构与此版本不兼容")
            tables.add(name)
            fields = f'PRAGMA table_xinfo("{name}")'
            if {r[1] for r in conn.execute(fields)} - {r[1] for r in template.execute(fields)}:
                raise ArchiveError("数据库包含此版本未知的字段")
    if not {"drafts", "draft_transitions", "engine_meta", "outbound_events"} <= tables:
        raise ArchiveError("所选数据库不是支持的引擎数据库")


def _check_database(conn: sqlite3.Connection) -> None:
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ArchiveError("数据库完整性校验失败")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ArchiveError("数据库存在无效关联")


def _freeze_drafts(conn: sqlite3.Connection, now: str) -> None:
    # 对已报单保留关联供只读对账；丢失本地确认凭据绝不代表券商已撤单。
    rows = conn.execute("SELECT id, state, ib_order_id, extra_json, parent_order_id, "
                        "take_profit_order_id, stop_loss_order_id FROM drafts")
    for draft_id, state, order_id, raw, parent_id, profit_id, stop_id in rows:
        extra = json.loads(raw)
        if not isinstance(extra, dict):
            raise ArchiveError("草稿附加数据无效")
        safe = {k: v for k, v in extra.items() if not k.startswith("confirm_token")}
        target = state
        if state in ("DRAFT", "PENDING_CONFIRM", "SUBMITTING"):
            target = "EXPIRED"
            if state == "SUBMITTING":
                safe["reconcile_required"] = True
                legs = [item.get("order_id") for item in (extra.get("bracket_ids") or {}).values()
                        if isinstance(item, dict)]
                ids = [order_id, parent_id, profit_id, stop_id, *legs, *(extra.get("child_order_ids") or [])]
                order_id = next((int(n) for n in ids if str(n).isdigit() and int(n) > 0), None)
                if order_id:
                    target = "SUBMITTED"
            conn.execute(
                "INSERT INTO draft_transitions(draft_id,from_state,to_state,at,note) VALUES(?,?,?,?,?)",
                (draft_id, state, target, now, "归档隔离旧操作，券商订单状态须重新核对"),
            )
        if safe != extra or state != target:
            conn.execute("UPDATE drafts SET state=?, ib_order_id=?, extra_json=? WHERE id=?",
                         (target, order_id, json.dumps(safe, ensure_ascii=False), draft_id))


def _snapshot(source: Path, dest: Path, include_ai: bool) -> None:
    if not _file(source, source.parent):
        raise ArchiveError("找不到引擎数据库 engine.db")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(dest)) as target:
            src.backup(target, pages=256)
            _check_schema(target)
    # 只迁移临时副本。原库及其 WAL 可继续由旧引擎使用。
    init_db(dest).close()
    with closing(sqlite3.connect(dest)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA secure_delete=ON")
        with conn:
            _freeze_drafts(conn, datetime.now(timezone.utc).isoformat())
            conn.execute("DELETE FROM replay_nonces")
            marks = ",".join("?" for _ in _META)
            conn.execute(f"DELETE FROM engine_meta WHERE key NOT IN ({marks})", _META)
            conn.execute("INSERT OR REPLACE INTO engine_meta VALUES('paused','1')")
            conn.execute("UPDATE outbound_events SET payload_json='{}', "
                         "delivered_at=COALESCE(delivered_at,'suppressed-by-restore')")
            if not include_ai:
                for table in ("ai_messages", "ai_sessions", "ai_tool_audit"):
                    conn.execute(f"DELETE FROM {table}")
        conn.execute("VACUUM")
        _check_database(conn)


def _collect(source: Path, target: Path, *, include_ai: bool, include_reports: bool,
             watchlist_path: Path | None = None) -> None:
    inputs = {name: source / name for name in _JSON_FILES}
    if watchlist_path is not None:
        inputs["watchlist_panel.json"] = watchlist_path
    if include_reports:
        inputs[_FLEX] = source / _FLEX

    def signature() -> dict:
        observed = {}
        for name, path in inputs.items():
            if _file(path, source if path.is_relative_to(source) else path.parent):
                stat = path.stat()
                observed[name] = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
        return observed

    before = signature()
    _snapshot(source / _DB, target / _DB, include_ai)
    for name in before:
        if name == _FLEX:
            (target / "flex").mkdir()
            text = inputs[name].read_text(encoding="utf-8")
            (target / name).write_text(redact_account_ids(text), encoding="utf-8")
        else:
            raw = inputs[name].read_bytes()
            parsed = json.loads(raw)
            if name == "desktop_prefs.json":
                from ibkr_engine.desktop_prefs import validated_preferences

                raw = json.dumps(validated_preferences(parsed), ensure_ascii=False).encode("utf-8")
            elif not isinstance(parsed, (dict, list)):
                raise ArchiveError(f"偏好文件格式无效：{name}")
            (target / name).write_bytes(raw)
    if signature() != before:
        raise ArchiveError("备份期间数据文件发生变化，请重试")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(_BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def _encrypt(plain: Path, output, key: bytes) -> None:
    nonce = secrets.token_bytes(12)
    cipher = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    cipher.authenticate_additional_data(ARCHIVE_MAGIC)
    output.write(ARCHIVE_MAGIC + nonce)
    with plain.open("rb") as stream:
        for block in iter(lambda: stream.read(_BLOCK), b""):
            output.write(cipher.update(block))
    output.write(cipher.finalize() + cipher.tag)


def _decrypt(source: Path, plain: Path, key: bytes) -> None:
    with source.open("rb") as stream, plain.open("xb") as output:
        if stream.read(len(ARCHIVE_MAGIC)) != ARCHIVE_MAGIC:
            raise ArchiveError("快照格式或版本不受支持")
        nonce = stream.read(12)
        offset = stream.tell()
        remaining = os.fstat(stream.fileno()).st_size - offset - 16
        if len(nonce) != 12 or remaining <= 0:
            raise ArchiveError("快照不完整")
        stream.seek(-16, os.SEEK_END)
        cipher = Cipher(algorithms.AES(key), modes.GCM(nonce, stream.read(16))).decryptor()
        cipher.authenticate_additional_data(ARCHIVE_MAGIC)
        stream.seek(offset)
        while remaining:
            block = stream.read(min(_BLOCK, remaining))
            if not block:
                raise ArchiveError("快照读取中断")
            remaining -= len(block)
            output.write(cipher.update(block))
        try:
            output.write(cipher.finalize())
        except InvalidTag as exc:
            raise ArchiveError("恢复码不匹配或快照校验失败") from exc


@contextmanager
def _staging(path: Path) -> Iterator[Path]:
    if path.is_symlink() or not path.is_dir() or any(path.iterdir()):
        raise ArchiveError("恢复需要独立的空目录")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        ready = Path(tmp) / "ready"
        ready.mkdir(mode=0o700)
        yield ready
        os.replace(ready, path)


def create_archive(data_dir: Path, destination: Path, *, profile_id: str, mode: str,
                   recovery_code: str, include_ai: bool = False, include_reports: bool = False,
                   binding: dict | None = None, terminal: str = "tws", masked_account: str = "",
                   owner_unverified: bool = False) -> None:
    """生成一份带账户绑定的加密快照。替换同名快照前先完整写盘。"""
    _identity(profile_id, mode)
    binding = validated_binding(binding)
    if terminal not in ("tws", "ibgateway") or not _safe_mask(masked_account):
        raise ArchiveError("终端或账户掩码无效")
    key = _key(recovery_code)
    if destination.is_symlink():
        raise ArchiveError("备份目标不能是符号链接")
    if destination.exists():
        with destination.open("rb") as existing:
            if existing.read(len(ARCHIVE_MAGIC)) != ARCHIVE_MAGIC:
                raise ArchiveError("备份目标已有其他文件")
    # 用户可以把目标设在云盘目录。该目录只能出现密文，明文快照留在系统临时目录。
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        files = work / "data"
        files.mkdir()
        _collect(data_dir, files, include_ai=include_ai, include_reports=include_reports)
        stamp_ledger(files / _DB, profile_id, mode, binding, owner_unverified=owner_unverified)
        sums = {}
        with zipfile.ZipFile(work / "payload", "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in (_DB, *_JSON_FILES, _FLEX):
                path = files / name
                if path.exists():
                    archive.write(path, name)
                    sums[name] = _digest(path)
            manifest = {"version": 2, "profile_id": profile_id, "mode": mode, "terminal": terminal,
                        "masked_account": masked_account, "cloud_binding": binding, "owner_unverified": owner_unverified,
                        "created_at": datetime.now(timezone.utc).isoformat(), "sha256": sums,
                        "include_ai": include_ai, "include_reports": include_reports}
            archive.writestr("manifest.json", json.dumps(manifest))
        with tempfile.TemporaryDirectory(dir=destination.parent) as publish:
            cipher = Path(publish) / "archive"
            with cipher.open("xb") as output:
                os.chmod(cipher, 0o600)
                _encrypt(work / "payload", output, key)
                output.flush()
                os.fsync(output.fileno())
            os.replace(cipher, destination)


def _safe_mask(value: object) -> bool:
    return isinstance(value, str) and (not value or bool(re.fullmatch(r"[A-Za-z0-9]*[*•…]+[A-Za-z0-9]{0,2}", value)))


def _unpack(archive: zipfile.ZipFile, target: Path, expected: str | None) -> dict:
    members = archive.infolist()
    names = {m.filename for m in members}
    if (len(names) != len(members) or not {_DB, "manifest.json"} <= names
            or names - {_DB, *_JSON_FILES, _FLEX, "manifest.json"}
            or archive.getinfo("manifest.json").file_size > 8192):
        raise ArchiveError("快照文件清单无效")
    manifest = json.loads(archive.read("manifest.json"))
    if not isinstance(manifest, dict) or manifest.get("version") not in (1, 2):
        raise ArchiveError("不支持此快照版本")
    _identity(manifest.get("profile_id"), manifest.get("mode"))
    if manifest["version"] == 1:
        if manifest["mode"] != "paper":
            raise ArchiveError("旧版快照仅支持模拟账户")
        manifest.update(cloud_binding=None, owner_unverified=True, masked_account="", terminal="tws")
    else:
        if (not {"cloud_binding", "owner_unverified", "terminal", "masked_account"} <= manifest.keys()
                or type(manifest["owner_unverified"]) is not bool or manifest["terminal"] not in ("tws", "ibgateway")
                or not _safe_mask(manifest["masked_account"])):
            raise ArchiveError("快照的归属或终端信息不完整")
        manifest["cloud_binding"] = validated_binding(manifest["cloud_binding"])
    if expected is not None and manifest["profile_id"] != expected:
        raise ArchiveError("快照所属账户与当前绑定账户不匹配")
    sums = manifest.get("sha256")
    if not isinstance(sums, dict) or set(sums) != names - {"manifest.json"}:
        raise ArchiveError("快照校验清单无效")
    if sum(m.file_size for m in members) > shutil.disk_usage(target).free:
        raise ArchiveError("磁盘空间不足以恢复快照")
    for name, digest in sums.items():
        path = target / name
        path.parent.mkdir(exist_ok=True)
        with archive.open(name) as src, path.open("xb") as dst:
            shutil.copyfileobj(src, dst, length=_BLOCK)
        if _digest(path) != digest:
            raise ArchiveError("快照文件校验失败")
    return manifest


def restore_archive(source: Path, staging_dir: Path, *, recovery_code: str,
                    expected_profile_id: str | None = None) -> dict:
    """验证整份密文后再解析清单；出现错误时不发布任何恢复文件。"""
    key = _key(recovery_code)
    with _staging(staging_dir) as ready:
        work = ready.parent
        plain = work / "payload"
        _decrypt(source, plain, key)
        unpacked = work / "unpacked"
        unpacked.mkdir()
        try:
            with zipfile.ZipFile(plain) as archive:
                manifest = _unpack(archive, unpacked, expected_profile_id)
            _collect(unpacked, ready, include_ai=manifest.get("include_ai") is True,
                     include_reports=manifest.get("include_reports") is True)
        except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, sqlite3.DatabaseError) as exc:
            raise ArchiveError("快照的数据库、配置或清单损坏") from exc
    return manifest


def import_legacy(source_dir: Path, staging_dir: Path, *, watchlist_path: Path | None = None) -> None:
    """把旧安装的数据迁入已核对的模拟账户，保留本机既有会话和报表。"""
    data = source_dir
    if not (data / _DB).is_file() and (data / "data" / _DB).is_file():
        data = source_dir / "data"
        if watchlist_path is None:
            watchlist_path = source_dir / "config" / "watchlist_panel.json"
    with _staging(staging_dir) as ready:
        _collect(data, ready, include_ai=True, include_reports=True, watchlist_path=watchlist_path)
