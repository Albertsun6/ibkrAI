"""本机桌面安装的资料目录、钥匙串引用与备份操作。源码部署沿用原入口。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from ibkr_engine.config import ENGINE_ROOT
from ibkr_engine.desktop_archive import (
    ArchiveError, create_archive, import_legacy, ledger_metadata, new_recovery_code, restore_archive,
    stamp_ledger, validated_binding,
)
from ibkr_engine.desktop_cloud import CloudClient
from ibkr_engine.desktop_keys import Keychain
from ibkr_engine.gemini_live import GEMINI_MODELS_URL, set_desktop_gemini_authorization

PROFILE_ID = re.compile(r"[0-9a-f]{64}")
PORTS = {("paper", "tws"): 7497, ("live", "tws"): 7496, ("paper", "ibgateway"): 4002, ("live", "ibgateway"): 4001}


def synchronized(fn):
    @wraps(fn)
    def locked(self, *args, **kwargs):
        with self.lock:
            return fn(self, *args, **kwargs)
    return locked


def merge_binding(first, other):
    """历史版本可补齐项目，但已知的 UID 和项目永不能被另一本资料覆盖。"""
    first, other = validated_binding(first), validated_binding(other)
    if not first or not other:
        return first or other
    if first["uid"] != other["uid"] or (first["project"] and other["project"] and first["project"] != other["project"]):
        raise ValueError("此账本已绑定其他云用户或项目")
    return first if first["project"] else other


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} 格式错误")
    return value


def _private_json(path: Path, value: dict) -> None:
    """原子发布时权限就是 0600，现有自定义父目录可保留其原权限。"""
    tmp = path.with_name(f".{path.name}.{uuid.uuid4()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _uuid_valid(value) -> bool:
    try:
        return isinstance(value, str) and value == str(uuid.UUID(value))
    except ValueError:
        return False


def _usable_profile(pid: str, profile) -> bool:
    if not PROFILE_ID.fullmatch(pid) or not isinstance(profile, dict) or not _uuid_valid(profile.get("generation")):
        return False
    mode, terminal = profile.get("mode", "paper"), profile.get("terminal", "tws")
    if not isinstance(mode, str) or not isinstance(terminal, str) or (mode, terminal) not in PORTS:
        return False
    try:
        known = validated_binding(profile.get("cloud_binding"))
        if profile.get("cloud_owner"):
            merge_binding(known, {"uid": profile["cloud_owner"], "project": profile.get("cloud_project", "")})
    except ValueError:
        return False
    return True


def _private_directory(path: Path, root: Path, *, existing_only: bool = False) -> None:
    for candidate in (path, *path.parents):
        if candidate == root:
            break
        if candidate.is_symlink():
            raise ValueError("专用资料目录不能是符号链接")
    if existing_only and not path.exists():
        return
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)


class DesktopState:
    def __init__(self, root: Path, *, keys=None, cloud=None):
        self.root = root
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = root / "settings.json"
        self.lock = threading.RLock()
        self.restart = False
        self.trade_this_session = False
        self.probe: dict = {}
        self.probed_at = 0.0
        self.error = ""
        self.next_attempt = 0.0
        self._next_by_profile = {}
        self.recovery_problem = ""
        self._rescue_view = None
        self._load_settings()
        # 旧安装可能有多个曾经使用过的账本。只收紧已登记账本自己的目录。
        for pid in self.settings["profiles"]:
            try:
                _private_directory(self.profile_root(pid), self.root, existing_only=True)
            except (OSError, ValueError):
                self.error = self.error or "部分已登记账本目录无法设为私有。请检查其位置和本机权限。"
        self.keys = keys if keys is not None else Keychain(self.settings["device_id"])
        self.cloud = cloud
        if not cloud:
            for path in [root / "cloud.json", ENGINE_ROOT / "config" / "desktop-cloud.json"]:
                if path.is_file():
                    try:
                        params = read_object(path)
                        self.cloud = CloudClient(params["url"], params["publishable_key"], device_id=self.settings["device_id"])
                    except (KeyError, ValueError):
                        self.error = "云备份配置格式有误，请联系提供安装包的人。"
                    break
        self.assistant = secrets.token_urlsafe(32)
        try:
            stored = self.keys.get("assistant")
            if stored:
                self.assistant = stored
            else:
                self.keys.set("assistant", self.assistant)
        except ValueError:
            self.error = "登录钥匙串暂不可用。本地面板可用，请解锁后重开以启用密钥和云备份。"

    def save(self) -> None:
        _private_json(self.path, self.settings)

    def _load_settings(self) -> None:
        if self.path.is_symlink():
            raise ValueError("本机设置必须使用普通文件")
        fresh = {"version": 1, "device_id": str(uuid.uuid4()), "profiles": {}, "port": 7497}
        if not self.path.exists():
            self.settings = fresh
            self.save()
            return
        try:
            raw = read_object(self.path)
        except (ValueError, UnicodeError):
            raw = None
        if raw and raw.get("version") != 1 and ("version" in raw or not {"device_id", "profiles"}.intersection(raw)):
            raise ValueError("此设置文件需要匹配的合天版本")
        self.settings = dict(raw) if raw is not None else fresh
        self.settings["version"] = 1
        if not _uuid_valid(self.settings.get("device_id")):
            self.settings["device_id"] = fresh["device_id"]
        profiles = self.settings.get("profiles")
        self.settings["profiles"] = {}
        for pid, profile in profiles.items() if isinstance(profiles, dict) else ():
            if not _usable_profile(pid, profile):
                continue
            p = dict(profile)
            default = PORTS[p.get("mode", "paper"), p.get("terminal", "tws")]
            port = p.get("port", default)
            if type(port) is not int or not 1 <= port <= 65535 or (port in PORTS.values() and port != default):
                p["port"] = default
            client = p.get("client_id", 71)
            if type(client) is not int or not 1 <= client <= 2147483647:
                p["client_id"] = 71
            if "previous_generation" in p and not _uuid_valid(p["previous_generation"]):
                p.pop("previous_generation")
            for flag in ("first_open", "daily", "code_saved", "include_ai", "include_reports"):
                if flag in p and type(p[flag]) is not bool:
                    p[flag] = False
            self.settings["profiles"][pid] = p
        pid = self.settings.get("active_profile")
        if pid is not None and (not isinstance(pid, str) or pid not in self.settings["profiles"]):
            self.settings.pop("active_profile")
        default = PORTS[self.mode, self.terminal]
        port = self.settings.get("port")
        if type(port) is not int or not 1 <= port <= 65535 or (port in PORTS.values() and port != default):
            self.settings["port"] = self.profile.get("port", default)
        for flag in ("online", "cloud_ai"):
            if flag in self.settings and type(self.settings[flag]) is not bool:
                self.settings[flag] = False
        if raw is not None and self.settings == raw:
            self.path.chmod(0o600)
            return
        # 只隔离坏引用，保留仍可用的账户、设备身份以及所有原有资料目录。
        damaged = self.root / ("settings-unreadable-" + str(uuid.uuid4()) + ".json")
        damaged.touch(mode=0o600, exist_ok=False)
        shutil.copyfile(self.path, damaged)
        self.settings["online"] = False
        self.error = "本机设置损坏，已保留原设置及账户目录。可选择仍有效的账本，或从备份恢复。"
        self.save()

    @property
    def profile_id(self) -> str:
        return self.settings.get("active_profile", "")

    @property
    def profile(self) -> dict:
        return self.settings["profiles"].get(self.profile_id, {})

    @property
    def mode(self) -> str:
        return self.profile.get("mode", "paper")

    @property
    def terminal(self) -> str:
        return self.profile.get("terminal", "tws")

    def accounts(self) -> list[dict]:
        return [{"profile_id": pid, "mode": p.get("mode", "paper"), "terminal": p.get("terminal", "tws"),
                 "masked_account": p.get("masked_account", ""), "active": pid == self.profile_id}
                for pid, p in self.settings["profiles"].items()]

    def profile_root(self, profile_id: str, mode: str | None = None) -> Path:
        saved = self.settings["profiles"].get(profile_id)
        existing = saved.get("mode", "paper") if saved is not None else None
        mode = mode or existing or "paper"
        if not PROFILE_ID.fullmatch(profile_id) or mode not in ("paper", "live") or (existing and existing != mode):
            raise ValueError("账户资料编号无效")
        return self.root / "profiles" / mode / profile_id

    def _directory(self, pid: str) -> Path:
        return self.profile_root(pid) / str(uuid.UUID(self.settings["profiles"][pid]["generation"]))

    @property
    def data_dir(self) -> Path:
        if not self.profile_id:
            return self.root / "unbound"
        return self._directory(self.profile_id)

    def runtime_directory(self) -> Path:
        self.recovery_problem = ""
        data = self.data_dir
        db_path = data / "engine.db"
        try:
            for item in (db_path, *db_path.parents):
                if item == self.root:
                    break
                if item.is_symlink():
                    raise ValueError("资料目录不能指向其他位置")
            if db_path.exists():
                with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
                    if db.execute("PRAGMA quick_check(1)").fetchall() != [("ok",)]:
                        raise ValueError("数据库完整性检查失败")
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='drafts'").fetchone():
                        raise ValueError("数据库结构缺失")
                if self.profile_id:
                    record = ledger_metadata(db_path)
                    if record and (record["profile_id"] != self.profile_id or record["mode"] != self.mode):
                        raise ValueError("数据库属于另一券商账户或模式")
                    merge_binding(self._binding(self.profile_id), record.get("cloud_binding"))
            elif self.profile_id and not self.profile.get("first_open"):
                raise ValueError("原有数据库文件缺失")
            if self.profile_id:
                _private_directory(self.profile_root(self.profile_id), self.root)
            _private_directory(data, self.root)
            return data
        except (OSError, ValueError, sqlite3.DatabaseError):
            self.recovery_problem = "本地账本缺失或不可读。已暂停 TWS 与备份，请从云端或加密文件恢复。"
            self.trade_this_session = False
            if self._rescue_view is None:
                self._rescue_view = TemporaryDirectory(prefix="hetian-recovery-view-")
            return Path(self._rescue_view.name)

    @synchronized
    def initialize_ledger(self) -> None:
        if not self.profile_id or self.recovery_problem:
            return
        db = self.data_dir / "engine.db"
        record = ledger_metadata(db)
        owner = merge_binding(self._binding(self.profile_id), record.get("cloud_binding"))
        uncertain = bool(record.get("owner_unverified") or self.profile.get("owner_unverified"))
        stamp_ledger(db, self.profile_id, self.mode, owner, owner_unverified=uncertain)
        if owner:
            self._persist_binding(self.profile_id, self.mode, owner)
        if uncertain and not self.profile.get("owner_unverified") and not (owner and owner["project"]):
            self.profile["owner_unverified"] = True
            self.save()

    def require_profile(self) -> None:
        if not self.profile_id:
            raise ValueError("请先绑定券商账户，或从备份恢复账本。")

    def get_key(self, name: str) -> str:
        return self.keys.get(name)

    @synchronized
    def set_probe(self, port: int, result: dict, *, mode: str | None = None, terminal: str | None = None, client_id: int = 71) -> None:
        if type(client_id) is not int or not 1 <= client_id <= 2147483647:
            raise ValueError("API 客户端编号须为正整数")
        mode = mode or result.get("mode", "paper")
        terminal = terminal or result.get("terminal", "tws")
        if ((mode, terminal) not in PORTS or result.get("mode", mode) != mode
                or result.get("terminal", terminal) != terminal):
            raise ValueError("探测结果与选择的终端或账户模式不一致")
        from ibkr_engine.desktop_tws import validate_connection
        validate_connection(port, mode, terminal)
        if not PROFILE_ID.fullmatch(result.get("profile_id", "")):
            raise ValueError("未返回可绑定的券商账户")
        self.probe = {**result, "port": port, "mode": mode, "terminal": terminal, "client_id": client_id}
        self.probed_at = time.monotonic()

    @synchronized
    def connect_probed(self, profile_id: str) -> None:
        if self.recovery_problem and self.profile_id == profile_id:
            raise ValueError(self.recovery_problem)
        if self.probe.get("profile_id") != profile_id or time.monotonic() - self.probed_at > 120:
            raise ValueError("探测结果已过期，请重新探测券商账户")
        self.profile_root(profile_id, self.probe["mode"])
        profile = self.settings["profiles"].setdefault(profile_id, {"generation": str(uuid.uuid4()), "first_open": True})
        profile.update({k: self.probe[k] for k in ("masked_account", "mode", "terminal", "port", "client_id")})
        self.settings.update(active_profile=profile_id, port=self.probe["port"], online=True)
        self.trade_this_session = False
        self.probe.clear()
        self.next_attempt = 0
        self.save()
        self.restart = True

    @synchronized
    def select_profile(self, profile_id: str) -> None:
        if profile_id not in self.settings["profiles"]:
            raise ValueError("此设备没有该账本")
        self.profile_root(profile_id)
        self.settings.update(active_profile=profile_id, online=False)
        self.settings["port"] = self.profile.get("port", PORTS[self.mode, self.terminal])
        self.trade_this_session = False
        self.probe.clear()
        self.next_attempt = 0
        self.save()
        self.restart = True

    @synchronized
    def disconnect(self) -> None:
        self.settings["online"] = False
        self.trade_this_session = False
        self.save()
        self.restart = True

    @property
    def session_key(self) -> str:
        project = getattr(self.cloud, "url", "")
        return "cloud-session-" + hashlib.sha256(project.encode()).hexdigest()[:20]

    @synchronized
    def _session(self) -> dict:
        if not self.cloud:
            raise ValueError("此安装尚未配置托管云服务，可先使用本地加密导出。")
        raw = self.keys.get(self.session_key)
        if not raw:
            raise ValueError("请先使用邮箱验证码登录云备份。")
        session = json.loads(raw)
        if session.get("expires_at", 0) < time.time() + 120:
            session = self.cloud.refresh(session)
            self.keys.set(self.session_key, json.dumps(session))
        return session

    def _local_session(self) -> dict:
        if not self.cloud:
            return {}
        raw = self.keys.get(self.session_key)
        return json.loads(raw) if raw else {}

    def _identity(self, session: dict) -> dict:
        user = session.get("user") or {}
        return validated_binding({"project": self.cloud.url, "uid": user.get("id"), "email": user.get("email", "")})

    def _binding(self, pid: str, mode: str | None = None) -> dict | None:
        p = self.settings["profiles"].get(pid, {})
        known = p.get("cloud_binding")
        if p.get("cloud_owner"):
            known = merge_binding(known, {"uid": p["cloud_owner"], "project": p.get("cloud_project", "")})
        marker = self.profile_root(pid, mode) / "cloud-binding.json"
        if marker.exists():
            known = merge_binding(known, read_object(marker))
        return validated_binding(known)

    def _persist_binding(self, pid: str, mode: str, binding: dict) -> dict:
        merged = merge_binding(self._binding(pid, mode), binding)
        marker = self.profile_root(pid, mode) / "cloud-binding.json"
        if not marker.is_file() or read_object(marker) != merged:
            _private_directory(marker.parent, self.root)
            _private_json(marker, merged)
        return merged

    def binding_status(self) -> dict:
        known = self._binding(self.profile_id) if self.profile_id else None
        match = False
        if known and self.cloud:
            try:
                session = self._local_session()
                match = bool(session and known["project"] == self.cloud.url and known["uid"] == self._identity(session)["uid"])
            except (ValueError, KeyError):
                pass
        p = known or {}
        legacy = bool((known and not known["project"]) or self.profile.get("owner_unverified"))
        return {"bound": bool(known), "uid": p.get("uid", ""), "project": p.get("project", ""),
                "email": p.get("email", ""), "matches": match, "legacy": legacy}

    def _prove_legacy(self, pid: str, session: dict) -> None:
        # 共同持有人可能有相同的券商账户编号。还须用本账本的恢复码认证原项目中的快照。
        for row in self.cloud.list_backups(session):
            if row["profile_id"] != pid or row.get("mode", "paper") != self.mode:
                continue
            with TemporaryDirectory(prefix="hetian-verify-backup-") as tmp:
                archive = Path(tmp) / "account.hetian"
                self.cloud.download(session, row["id"], archive)
                staged = Path(tmp) / "verified"
                staged.mkdir(mode=0o700)
                try:
                    meta = restore_archive(archive, staged, recovery_code=self.recovery(pid), expected_profile_id=pid)
                except ArchiveError:
                    continue
                if meta["mode"] == self.mode:
                    merge_binding(meta.get("cloud_binding"), self._identity(session))
                    return
        raise ValueError("旧账本缺少原云项目中可用本账本恢复码验证的备份。请登录原项目的原云账户，或从该项目已有备份恢复。")

    @synchronized
    def bind_cloud(self, profile_id: str, email: str, *, recovery_code: str | None = None) -> dict:
        self.require_profile()
        if profile_id != self.profile_id or self.recovery_problem:
            raise ValueError("只能为当前完好的券商账本确认云归属")
        if not self.cloud or not (session := self._local_session()):
            raise ValueError("请先用邮箱验证码登录云服务")
        identity = self._identity(session)
        if not email.strip() or identity["email"].casefold() != email.strip().casefold():
            raise ValueError("确认邮箱必须与当前已验证的云邮箱一致")
        known = self._binding(profile_id)
        merge_binding(known, identity)
        if recovery_code:
            self.confirm_recovery(recovery_code)
        if not self.profile.get("code_saved"):
            raise ValueError("请先另存并核对账本的恢复码")
        if (known and not known["project"]) or self.profile.get("owner_unverified"):
            self._prove_legacy(profile_id, self._session())
        stamp_ledger(self.data_dir / "engine.db", profile_id, self.mode, identity)
        owner = self._persist_binding(profile_id, self.mode, identity)
        self.profile.update(cloud_binding=owner, daily=True, options_saved=True, owner_unverified=False)
        self.next_attempt = 0
        self.save()
        try:
            result = self.backup()
        except (OSError, ValueError, sqlite3.DatabaseError, httpx.HTTPError) as exc:
            self.profile["backup_error"] = "归属已保存，首次云备份待重试。"
            self.save()
            return {"pending": True, "message": self.profile["backup_error"] + str(exc)}
        return {**result, "pending": False, "message": "已绑定当前账本并完成首次备份。"}

    @synchronized
    def cloud_login(self, email: str, code: str) -> None:
        if not self.cloud:
            raise ValueError("尚未配置云服务")
        session = self.cloud.verify_code(email, code)
        if self._identity(session)["email"].casefold() != email.strip().casefold():
            raise ValueError("验证码返回的身份与邮箱不一致")
        self.keys.set(self.session_key, json.dumps(session))
        self.next_attempt = 0
        self._next_by_profile.clear()

    @synchronized
    def cloud_logout(self) -> None:
        self.keys.set(self.session_key, "")

    def key_name(self, profile_id: str, generation: str | None = None) -> str:
        if generation is None:
            generation = self.settings["profiles"][profile_id]["generation"]
        return f"recovery-{profile_id}-{generation}"

    @staticmethod
    def fingerprint(code: str) -> str:
        canonical = "".join(code.split()).replace("-", "").upper()
        return hashlib.sha256(canonical.encode()).hexdigest()

    @synchronized
    def recovery(self, profile_id: str | None = None) -> str:
        pid = profile_id or self.profile_id
        if pid not in self.settings["profiles"]:
            raise ValueError("请先选择券商账本")
        profile = self.settings["profiles"][pid]
        name = self.key_name(pid)
        code = self.get_key(name)
        expected = profile.get("recovery_fingerprint")
        if expected or profile.get("code_saved"):
            if not code or (expected and not secrets.compare_digest(self.fingerprint(code), expected)):
                raise ValueError("钥匙串中缺少已核对的恢复码。请回填原码再备份。")
        elif not code:
            code = new_recovery_code()
            self.keys.set(name, code)
        return code

    @synchronized
    def confirm_recovery(self, code: str) -> None:
        self.require_profile()
        expected = self.profile.get("recovery_fingerprint")
        if not expected:
            saved = self.get_key(self.key_name(self.profile_id))
            if not saved:
                raise ValueError("请先显示并保存本机恢复码")
            expected = self.fingerprint(saved)
        if not secrets.compare_digest(self.fingerprint(code), expected):
            raise ValueError("恢复码与当前资料不匹配")
        self.keys.set(self.key_name(self.profile_id), code.strip())
        self.profile.update(code_saved=True, recovery_fingerprint=expected)
        self.save()

    @synchronized
    def export(self, path: Path, *, profile_id: str | None = None) -> None:
        pid = profile_id or self.profile_id
        if pid not in self.settings["profiles"]:
            raise ValueError("请先选择券商账本")
        profile = self.settings["profiles"][pid]
        if pid == self.profile_id and self.recovery_problem:
            raise ValueError(self.recovery_problem)
        if not profile.get("code_saved"):
            raise ValueError("请先保存并核对本机恢复码。")
        create_archive(self._directory(pid), path, mode=profile.get("mode", "paper"), profile_id=pid,
                       recovery_code=self.recovery(pid), include_ai=profile.get("include_ai", False),
                       include_reports=profile.get("include_reports", False), binding=self._binding(pid),
                       terminal=profile.get("terminal", "tws"), masked_account=profile.get("masked_account", ""),
                       owner_unverified=profile.get("owner_unverified", False))

    @synchronized
    def backup(self, *, profile_id: str | None = None) -> dict:
        pid = profile_id or self.profile_id
        if pid not in self.settings["profiles"]:
            raise ValueError("请先选择券商账本")
        profile = self.settings["profiles"][pid]
        session = self._session()
        self._require_owner(pid, session)
        with TemporaryDirectory(prefix="hetian-export-") as tmp:
            path = Path(tmp) / "account.hetian"
            self.export(path, profile_id=pid)
            session = self._session()
            self._require_owner(pid, session)
            result = self.cloud.upload(session, pid, path, mode=profile.get("mode", "paper"),
                                       masked_account=profile.get("masked_account", ""))
        profile["last_backup"] = datetime.now(timezone.utc).isoformat()
        profile["last_backup_size"] = result.get("size", 0)
        profile["backup_error"] = ""
        self.save()
        return result

    def _require_owner(self, pid: str, session: dict) -> None:
        known = self._binding(pid)
        if not known or not known["project"] or self.settings["profiles"][pid].get("owner_unverified"):
            raise ValueError("请先明确绑定该券商账本的云项目和邮箱")
        merge_binding(known, self._identity(session))

    def daily_backup(self) -> None:
        if not self.lock.acquire(blocking=False):
            return
        try:
            if self.restart or not self.cloud:
                return
            for pid, profile in self.settings["profiles"].items():
                active = pid == self.profile_id
                retry = self.next_attempt if active else self._next_by_profile.get(pid, 0)
                if not profile.get("daily") or (active and self.recovery_problem) or time.monotonic() < retry:
                    continue
                try:
                    last = profile.get("last_backup")
                    if last and datetime.now(timezone.utc) - datetime.fromisoformat(last) < timedelta(days=1):
                        continue
                    retry = time.monotonic() + 900
                    if active:
                        self.next_attempt = retry
                        self.backup()
                    else:
                        self._next_by_profile[pid] = retry
                        self.backup(profile_id=pid)
                except (OSError, ValueError, sqlite3.DatabaseError, httpx.HTTPError):
                    profile["backup_error"] = "最近一次自动备份失败。请检查原云账号、网络和空间，应用会重试。"
                    self.save()
        finally:
            self.lock.release()

    @synchronized
    def backup_options(self, *, daily: bool, include_ai: bool, include_reports: bool) -> None:
        self.require_profile()
        if self._binding(self.profile_id) and self._local_session():
            self._require_owner(self.profile_id, self._local_session())
        if daily:
            self._require_owner(self.profile_id, self._session())
            if not self.profile.get("code_saved"):
                raise ValueError("请先保存恢复码")
        self.profile.update(daily=daily, include_ai=include_ai, include_reports=include_reports,
                            options_saved=True)
        self.next_attempt = 0
        self.save()

    @synchronized
    def list_backups(self) -> list[dict]:
        session = self._session()
        return self.cloud.list_backups(session)

    def _check_offline(self) -> None:
        if (self.settings.get("online") and not self.recovery_problem) or self.restart:
            raise ValueError("请先断开 TWS，再恢复或迁入资料。")

    def _activate_staged(self, staged: Path, profile_id: str, *, mode: str, terminal: str,
                         masked: str = "", binding: dict | None = None, owner_unverified: bool = False,
                         recovery_code: str = "", known_fingerprint: str = "") -> None:
        parent = self.profile_root(profile_id, mode)
        # 永久归属属于账户，不随资料目录、恢复码或连接终端轮换。
        owner = merge_binding(self._binding(profile_id, mode), binding)
        archived = ledger_metadata(staged / "engine.db")
        owner = merge_binding(owner, archived.get("cloud_binding"))
        owner_unverified = bool(owner_unverified or archived.get("owner_unverified"))
        if owner and (session := self._local_session()):
            merge_binding(owner, self._identity(session))
        stamp_ledger(staged / "engine.db", profile_id, mode, owner, owner_unverified=owner_unverified)
        _private_directory(parent, self.root)
        if owner:
            self._persist_binding(profile_id, mode, owner)
        generation = str(uuid.uuid4())
        if recovery_code:
            self.keys.set(self.key_name(profile_id, generation), recovery_code)
        staged.rename(parent / generation)
        # 最后原子写入指针。进程在此前退出时，原资料仍是活动版本。
        old = self.settings
        config = json.loads(json.dumps(old))
        profile = config["profiles"].setdefault(profile_id, {})
        if "generation" in profile:
            profile["previous_generation"] = profile["generation"]
            profile["previous_code_saved"] = profile.get("code_saved", False)
            profile["previous_fingerprint"] = profile.get("recovery_fingerprint", "")
        profile.update(generation=generation, first_open=False, daily=False, code_saved=bool(recovery_code),
                       recovery_fingerprint=self.fingerprint(recovery_code) if recovery_code else known_fingerprint,
                       backup_error="", last_backup="", last_backup_size=0, mode=mode, cloud_binding=owner)
        profile["owner_unverified"] = not (owner and owner["project"]) and (owner_unverified or profile.get("owner_unverified", False))
        profile.setdefault("terminal", terminal)
        profile.setdefault("port", PORTS[mode, profile["terminal"]])
        if masked:
            profile["masked_account"] = masked
        config.update(active_profile=profile_id, port=profile["port"], online=False)
        self.settings = config
        try:
            self.save()
        except Exception:
            self.settings = old
            raise
        self.trade_this_session = False
        self.probe.clear()
        self.next_attempt = 0
        self.restart = True

    @synchronized
    def restore(self, path: Path, code: str, *, expected_profile_id: str | None = None) -> None:
        self._restore(path, code, expected_profile_id=expected_profile_id)

    def _restore(self, path: Path, code: str, *, expected_profile_id: str | None = None,
                 cloud_session: dict | None = None, row: dict | None = None) -> None:
        self._check_offline()
        with TemporaryDirectory(dir=self.root, prefix="还原-") as tmp:
            staged = Path(tmp) / "data"
            staged.mkdir(mode=0o700)
            expected = expected_profile_id or self.profile_id or None
            meta = restore_archive(path, staged, recovery_code=code, expected_profile_id=expected)
            profile_id = meta["profile_id"]
            if row and (row["profile_id"] != profile_id or row.get("mode", "paper") != meta["mode"]):
                raise ValueError("云备份清单与已解密账本的身份不匹配")
            owner = merge_binding(self._binding(profile_id, meta["mode"]), meta.get("cloud_binding"))
            if cloud_session:
                # 下载来自已认证账户的私有目录，也是旧格式唯一可靠的云项目证据。
                owner = merge_binding(owner, self._identity(cloud_session))
            elif owner and (session := self._local_session()):
                merge_binding(owner, self._identity(session))
            self._activate_staged(staged, profile_id, mode=meta["mode"], terminal=meta["terminal"],
                                  masked=meta["masked_account"] or (row or {}).get("masked_account", ""),
                                  binding=owner, owner_unverified=meta.get("owner_unverified", False),
                                  recovery_code=code.strip())

    @synchronized
    def restore_cloud(self, backup_id: str, code: str, *, expected_profile_id: str | None = None) -> None:
        self._check_offline()
        session = self._session()
        records = self.cloud.list_backups(session)
        row = next((r for r in records if r["id"] == backup_id), None)
        expected = expected_profile_id or self.profile_id
        if not row or (expected and row["profile_id"] != expected):
            raise ValueError("云账号或指定券商账本与所选备份不匹配")
        with TemporaryDirectory(prefix="hetian-download-") as tmp:
            path = Path(tmp) / "account.hetian"
            self.cloud.download(session, backup_id, path)
            self._restore(path, code, expected_profile_id=expected_profile_id, cloud_session=session, row=row)

    @synchronized
    def migrate(self, source: str) -> None:
        self.require_profile()
        self._check_offline()
        src = Path(source).expanduser().resolve(strict=True)
        if not src.is_dir() or src.is_relative_to(self.root.resolve()):
            raise ValueError("请选择原源码部署的 data 目录")
        with TemporaryDirectory(dir=self.root, prefix="迁入-") as tmp:
            staged = Path(tmp) / "data"
            staged.mkdir(mode=0o700)
            watch = src.parent / "config" / "watchlist_panel.json"
            import_legacy(src, staged, watchlist_path=watch if watch.is_file() else None)
            self._activate_staged(staged, self.profile_id, mode=self.mode, terminal=self.terminal)

    @synchronized
    def rollback(self) -> None:
        self.require_profile()
        self._check_offline()
        previous = self.profile.get("previous_generation")
        if not previous or not (self.profile_root(self.profile_id) / str(uuid.UUID(previous)) / "engine.db").is_file():
            raise ValueError("没有可切回的旧目录")
        expected = self.profile.get("previous_fingerprint", "")
        original = self.profile_root(self.profile_id) / str(uuid.UUID(previous))
        # 切回旧目录同样属于还原。保留原本，重新检查数据并冻结旧授权与外发队列。
        code = self.keys.get(self.key_name(self.profile_id, previous)) if self.profile.get("previous_code_saved") else ""
        with TemporaryDirectory(dir=self.root, prefix="切回-") as tmp:
            staged = Path(tmp) / "data"
            staged.mkdir(mode=0o700)
            import_legacy(original, staged)
            self._activate_staged(staged, self.profile_id, mode=self.mode, terminal=self.terminal,
                                  recovery_code=code, known_fingerprint=expected)

    def configure_ai(self, key: str, *, allow_account_data: bool) -> None:
        if not allow_account_data:
            set_desktop_gemini_authorization("")
            if self.settings.get("cloud_ai"):
                self.settings["cloud_ai"] = False
                self.save()
            if not key and self.settings.get("gemini_verified"):
                return
        if key and (len(key) > 512 or any(ch.isspace() for ch in key)):
            raise ValueError("Gemini 密钥格式不正确")
        key = key or self.keys.get("gemini")
        if not key:
            raise ValueError("请先填写自己的 Gemini 密钥")
        try:
            with httpx.Client(timeout=12) as client:
                response = client.post(f"{GEMINI_MODELS_URL}/gemini-4-hydrogen:generateContent",
                    headers={"x-goog-api-key": key},
                    json={"contents": [{"parts": [{"text": "Reply OK."}]}], "generationConfig": {"maxOutputTokens": 32}})
            if response.status_code != 200 or not response.json().get("candidates"):
                raise ValueError(f"Gemini 验证失败（HTTP {response.status_code}），请检查模型权限、配额与密钥。")
        except httpx.HTTPError as exc:
            raise ValueError("无法连接 Gemini，请检查网络。") from exc
        self.keys.set("gemini", key)
        self.settings["gemini_verified"] = True
        self.settings["cloud_ai"] = allow_account_data
        set_desktop_gemini_authorization(key if allow_account_data else "")
        self.save()

    def remove_ai(self) -> None:
        set_desktop_gemini_authorization("")
        self.settings.update(gemini_verified=False, cloud_ai=False)
        self.save()
        self.keys.set("gemini", "")
