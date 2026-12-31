"""安装版的备份：整个数据目录打成一个 zip，拷到哪台电脑都能恢复。

- 数据库用 SQLite 在线备份，面板开着也能备。两种账户的账本都在里面。
- 密钥只在钥匙串里，不进备份：按文件名排除一遍，写进 zip 之前再按内容查一遍。
- 恢复先解到旁边核对，全部对上才换进去；原来的数据留一份在 data.before-restore。
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from typing import Any, BinaryIO, Iterable
import zipfile
import zlib

from ibkr_engine import __version__
from ibkr_engine.backup import is_forbidden_backup_file
from ibkr_engine.packaged import PackagedError, version_key

TOOL = "hetian-backup"
FORMAT = 1
MANIFEST = "manifest.json"
# 能重新下载或只对本机有用的，不进备份。
SKIP_DIRS = ("backups", "logs", "market_cache")
# 恢复时从原来的数据里带过来，免得开着的页面突然失效、老快照不见。
CARRY_OVER = ("backups", "panel_csrf_token.txt")
KEEP = {"auto": 14, "before-upgrade": 3, "before-restore": 3}
KIND_ZH = {"auto": "每天自动", "manual": "手动", "before-upgrade": "升级前", "before-restore": "恢复前", "imported": "从文件导入"}
MAX_BYTES = 4 * 1024**3
_NAME = re.compile(r"hetian-backup-(\d{8})-(\d{6})-(auto|manual|before-upgrade|before-restore|imported)(?:-\d+)?\.zip")


def _data_files(data: Path) -> list[Path]:
    found = []
    for folder, dirs, names in os.walk(data):
        here = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (here / d).is_symlink())
        for name in sorted(names):
            path = here / name
            if path.is_symlink() or not path.is_file() or is_forbidden_backup_file(path) or ".tmp" in name:
                continue
            found.append(path)
    return found


def known_secrets() -> list[bytes]:
    """这台电脑上合天用到的密钥原文，只用来核对备份里没有它们。"""
    from ibkr_engine.secrets import KEYCHAIN_MAP, read_keychain

    values = {(os.environ.get(env) or "").strip() or (read_keychain(entry) or "") for entry, env in KEYCHAIN_MAP.items()}
    values |= {(os.environ.get(env) or "").strip() for env in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}  # 也认的两个别名
    return [v.encode() for v in values if len(v) >= 8]


def _contains(path: Path, needles: Iterable[bytes]) -> bool:
    raw = path.read_bytes()
    return any(n in raw for n in needles)


def _copy_db(src: Path, dest: Path) -> None:
    source = sqlite3.connect(src, timeout=15)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise PackagedError(f"数据库 {src.name} 检查没通过，没有备份。")
    finally:
        target.close()
        source.close()


def _sha(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def create(data: Path, backups: Path, kind: str) -> Path:
    backups.mkdir(parents=True, exist_ok=True)
    os.chmod(backups, 0o700)
    for stale in backups.glob(".making-*"):
        shutil.rmtree(stale, ignore_errors=True)
    secrets = known_secrets()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = backups / f"hetian-backup-{stamp}-{kind}.zip"
    serial = 1
    while dest.exists():
        serial += 1
        dest = backups / f"hetian-backup-{stamp}-{kind}-{serial}.zip"
    with tempfile.TemporaryDirectory(prefix=".making-", dir=backups) as tmp:
        files: dict[str, dict[str, Any]] = {}
        left_out: list[str] = []
        part = Path(tmp) / "backup.zip"
        copy = Path(tmp) / "copy"
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in _data_files(data):
                rel = path.relative_to(data).as_posix()
                try:
                    _copy_db(path, copy) if path.suffix == ".db" else shutil.copyfile(path, copy)
                except FileNotFoundError:
                    continue  # 刚好被面板换掉的临时文件
                if secrets and _contains(copy, secrets):
                    if path.name == "engine.db":
                        raise PackagedError("账本里出现了密钥原文，为免泄露没有备份。请检查备注或消息里是不是粘贴过密钥。")
                    left_out.append(rel)
                else:
                    files[rel] = {"sha256": _sha(copy), "size": copy.stat().st_size}
                    zf.write(copy, f"data/{rel}")
                copy.unlink()
            manifest = {
                "tool": TOOL, "format": FORMAT, "kind": kind, "app_version": __version__,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "files": files, "left_out": left_out,
            }
            zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        os.chmod(part, 0o600)
        with part.open("rb") as fh:
            os.fsync(fh.fileno())
        os.replace(part, dest)
    prune(backups)
    return dest


def listing(backups: Path) -> list[dict[str, Any]]:
    """新的在前。按文件名识别，不是合天的文件不管。"""
    items = []
    for path in backups.glob("hetian-backup-*.zip"):
        m = _NAME.fullmatch(path.name)
        if m and path.is_file() and not path.is_symlink():
            when = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
            items.append({
                "name": path.name, "kind": m.group(3), "kind_zh": KIND_ZH[m.group(3)],
                "created_at": when.strftime("%Y-%m-%d %H:%M"), "size": path.stat().st_size,
            })
    return sorted(items, key=lambda x: x["name"][14:29], reverse=True)


def prune(backups: Path) -> None:
    """只清自动产生的。手动备份和导入的从不自动删。"""
    items = listing(backups)
    for kind, keep in KEEP.items():
        for old in [i for i in items if i["kind"] == kind][keep:]:
            (backups / old["name"]).unlink(missing_ok=True)


def find(backups: Path, name: str) -> Path:
    path = backups / str(name)
    if not _NAME.fullmatch(str(name)) or path.is_symlink() or not path.is_file():
        raise PackagedError("找不到这份备份，请刷新页面再试。")
    return path


def _read_manifest(zf: zipfile.ZipFile) -> dict[str, Any]:
    try:
        manifest = json.loads(zf.read(MANIFEST))
        good = manifest["tool"] == TOOL and isinstance(manifest["files"], dict)
    except (KeyError, ValueError, TypeError):
        good = False
    if not good:
        raise PackagedError("这不是合天的备份文件。")
    if manifest.get("format") != FORMAT or version_key(manifest["app_version"]) > version_key(__version__):
        raise PackagedError("这份备份来自更新的版本。请先把合天升级到最新，再恢复。")
    return manifest


def _extract(archive: Path, dest: Path) -> dict[str, Any]:
    """逐个文件核对校验值。多一个、少一个、对不上、想写到外面去，都拒绝。"""
    try:
        with zipfile.ZipFile(archive) as zf:
            manifest = _read_manifest(zf)
            files = manifest["files"]
            names = [n for n in zf.namelist() if n != MANIFEST]
            if len(names) != len(files) or set(names) != {f"data/{rel}" for rel in files}:
                raise PackagedError("备份文件不完整，没有恢复。")
            if sum(i.file_size for i in zf.infolist()) > MAX_BYTES:
                raise PackagedError("备份文件大得不正常，没有恢复。")
            root = dest.resolve()
            for rel, meta in files.items():
                target = (root / rel).resolve()
                if not target.is_relative_to(root) or target == root or is_forbidden_backup_file(target):
                    raise PackagedError("备份文件里有不该出现的内容，没有恢复。")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(f"data/{rel}") as src, target.open("xb") as out:
                    shutil.copyfileobj(src, out)
                if _sha(target) != meta["sha256"]:
                    raise PackagedError("备份文件已经损坏，没有恢复。")
    except PackagedError:
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, KeyError, TypeError, ValueError) as exc:
        raise PackagedError("备份文件打不开或已经损坏，没有恢复。") from exc
    return manifest


def verify(archive: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="hetian-verify-") as tmp:
        return _extract(archive, Path(tmp))


def import_file(src: BinaryIO, backups: Path) -> Path:
    """把使用者选的备份文件收进备份目录。先核对，不对就不留。"""
    backups.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".making-", dir=backups) as tmp:
        part = Path(tmp) / "import.zip"
        with part.open("wb") as out:
            shutil.copyfileobj(src, out)
        verify(part)
        os.chmod(part, 0o600)
        dest = backups / f"hetian-backup-{datetime.now():%Y%m%d-%H%M%S}-imported.zip"
        os.replace(part, dest)
    return dest


def _aside(data: Path) -> Path:
    return data.with_name("data.before-restore")


def recover_interrupted_swap(data: Path) -> None:
    """换数据换到一半断电：旧数据已挪开、新数据还没到位，就把旧的放回来。只在有没做完的恢复时调用。"""
    if not data.exists() and _aside(data).is_dir():
        os.replace(_aside(data), data)
    shutil.rmtree(data.with_name("data.restoring"), ignore_errors=True)


def restore(archive: Path, data: Path) -> None:
    """面板没在运行时才能调用（boot.py 拿着锁）。失败时原来的数据不动。"""
    staging, aside = data.with_name("data.restoring"), _aside(data)
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(mode=0o700)
    try:
        _extract(archive, staging)
        for name in CARRY_OVER:
            old = data / name
            if old.is_dir():
                shutil.copytree(old, staging / name)
            elif old.is_file():
                shutil.copy2(old, staging / name)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if data.exists():
        shutil.rmtree(aside, ignore_errors=True)
        os.replace(data, aside)
    os.replace(staging, data)
