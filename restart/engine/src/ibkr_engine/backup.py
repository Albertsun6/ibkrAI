"""SQLite WAL 一致性在线热备、校验、滚动清理与隔离恢复演练（叶子模块，零报单写入口）。"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import contextlib
import errno
import fcntl
import fnmatch
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
import threading
import time
from typing import Any, Iterator
import uuid

from ibkr_engine import __version__
from ibkr_engine.personal import LAYOUT_FILE, PERSONAL_FILES, user_dir
from ibkr_engine.version_info import get_build_info

logger = logging.getLogger(__name__)

BACKUP_TOOL_ID = "ibkr-engine-backup"
SCHEMA_VERSION = 1
RESTORE_MARKER_NAME = ".restore_in_progress"

FORBIDDEN_SECRET_PATTERNS = (
    ".env",
    "*.env",
    "*.env.*",
    ".env.*",
    "panel_csrf_token.txt",
    "*secret*",
    "*token*",
    "*key*",
    "*.pem",
    "*.p12",
    "upgrade.lock",
    "engine.lock",
    ".restore.lock",
    RESTORE_MARKER_NAME,
    "*.db-wal",
    "*.db-shm",
    "*.sqlite-wal",
    "*.sqlite-shm",
)

DATA_CONFIG_WHITELIST = (
    "desk_tables.json",
    "picks_manual.json",
    "wake_config.json",
    "news_push.json",
    "auto_update.json",
    "order_presets.json",
    "list_columns.json",
    "prompts_override.json",
    "screening_config.json",
)

# 自动交易下单程序的账本（<数据目录>/auto_trade/）。恢复时目标已经有的不盖：那份更新，手里有没有仓位以它为准。
AUTO_TRADE_WHITELIST = ("live.db", "paper.db")

# 手动单的账本（<数据目录>/orderd/orders_<端口>_<编号>.db）。同样不盖目标已有的；恢复出来的指令早就过期，不会再发。
_ORDERD_BOOK = re.compile(r"^orders_\d+_\d+(_paper|_live)?\.db$")

UPDATER_STATE_REL = "data_files/auto_update.json"

CONFIG_DIR_WHITELIST = (
    "order_rules.yaml",
    "watchlist_panel.json",
    "engine.yaml",
)

# 个人目录（数据目录/user/）。带上布局标记，恢复后不会被误判成拆分前的老安装。
USER_DIR_WHITELIST = ("engine.yaml", *PERSONAL_FILES, LAYOUT_FILE)

CORE_TABLES = (
    "drafts",
    "observed_executions",
    "daily_reports",
    "bookkeeping_people",
    "bookkeeping_entries",
    "panel_audit",
    "engine_meta",
)

_SAFE_TAG_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_SNAPSHOT_DIR_RE = re.compile(r"^\d{8}T\d{6}Z-[A-Za-z0-9_.-]{1,48}-[0-9a-f]{4}$")
_DAILY_BACKUP_LOCK = threading.Lock()


def is_forbidden_backup_file(path: Path) -> bool:
    """判断文件名是否命中密钥、令牌、锁文件或 SQLite 临时 WAL/SHM 禁止规则。"""
    name = path.name.lower()
    for pat in FORBIDDEN_SECRET_PATTERNS:
        if fnmatch.fnmatch(name, pat.lower()):
            return True
    return False


def _is_allowed_snapshot_rel(rel: str) -> bool:
    """严格白名单：仅允许根 engine.db 与三组授权配置目录的一级白名单文件。"""
    if rel == "engine.db":
        return True
    parts = rel.split("/")
    if len(parts) != 2:
        return False
    prefix, name = parts
    if prefix == "data_files":
        return name in DATA_CONFIG_WHITELIST
    if prefix == "config_files":
        return name in CONFIG_DIR_WHITELIST
    if prefix == "user_files":
        return name in USER_DIR_WHITELIST
    if prefix == "auto_trade":
        return name in AUTO_TRADE_WHITELIST
    if prefix == "orderd":
        return bool(_ORDERD_BOOK.match(name))
    return False


def _sanitize_tag(tag: str) -> str:
    cleaned = _SAFE_TAG_RE.sub("-", (tag or "manual").strip()).strip("-._")
    return cleaned[:48] or "manual"


def _sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def _integrity_check(db_path: Path) -> str:
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return str(row[0]) if row else "empty"
    finally:
        conn.close()


def _collect_db_stats(db_path: Path) -> dict[str, int | None]:
    stats: dict[str, int | None] = {}
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        tables = {
            str(r[0])
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        for tbl in CORE_TABLES:
            if tbl in tables:
                stats[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0])
            else:
                stats[tbl] = None
    finally:
        conn.close()
    return stats


def _resolve_git_sha(repo_root: Path | None) -> str:
    try:
        info = get_build_info(repo_root=repo_root)
        return str(info.get("git_sha") or "")
    except Exception:
        return ""


def _read_manifest(snapshot_dir: Path, *, require_owned_dir: bool = False) -> dict[str, Any]:
    if snapshot_dir.is_symlink() or not snapshot_dir.is_dir():
        raise ValueError(f"快照目录不存在或为符号链接: {snapshot_dir}")
    if require_owned_dir and not _SNAPSHOT_DIR_RE.match(snapshot_dir.name):
        raise ValueError(f"目录命名不属于本工具快照格式: {snapshot_dir.name}")
    mf_path = snapshot_dir / "manifest.json"
    if mf_path.is_symlink() or not mf_path.is_file():
        raise FileNotFoundError(f"缺少合法 manifest.json: {snapshot_dir}")
    data = json.loads(mf_path.read_text(encoding="utf-8"))
    if (
        not isinstance(data, dict)
        or data.get("tool") != BACKUP_TOOL_ID
        or data.get("schema_version") != SCHEMA_VERSION
    ):
        raise ValueError(f"manifest.json 非本工具生成或 schema_version 不合法: {snapshot_dir}")
    files = data.get("files")
    if not isinstance(files, dict) or "engine.db" not in files:
        raise ValueError(f"manifest.json 缺少合法 files 或 engine.db 条目: {snapshot_dir}")
    return data


def _safe_child(root: Path, rel: str) -> Path:
    if not rel or rel.startswith("/") or "\\" in rel:
        raise ValueError(f"检测到非法相对路径: {rel!r}")
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"检测到越界相对路径: {rel!r}")
    root_resolved = root.resolve()
    cur = root_resolved
    for part in parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"检测到符号链接路径组件: {rel!r}")
    candidate = cur.resolve()
    if not candidate.is_relative_to(root_resolved) or candidate == root_resolved:
        raise ValueError(f"检测到越界相对路径: {rel!r}")
    return candidate


def _copy_whitelisted_files(src_dir: Path, dst_dir: Path, names: tuple[str, ...]) -> list[Path]:
    copied: list[Path] = []
    if not src_dir.is_dir():
        return copied
    src_root = src_dir.resolve()
    for name in names:
        src = src_dir / name
        if src.is_symlink():
            raise ValueError(f"拒绝备份符号链接文件: {src.name}")
        if not src.exists():
            continue
        if not src.is_file():
            raise ValueError(f"白名单路径不是普通文件: {src.name}")
        if is_forbidden_backup_file(src):
            raise ValueError(f"拒绝备份禁止文件: {src.name}")
        resolved = src.resolve()
        if not resolved.is_relative_to(src_root):
            raise ValueError(f"拒绝备份目录外文件: {src.name}")
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / name
        shutil.copy2(resolved, dst)
        copied.append(dst)
    return copied


def _open_regular_lock_fd(path: Path, *, create: bool) -> int | None:
    """以 O_NOFOLLOW + S_ISREG 安全打开锁文件，彻底防止符号链接截断生产库。"""
    if path.is_symlink():
        raise ValueError(f"锁文件不得为符号链接: {path}")
    flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    if create:
        flags |= os.O_CREAT
    try:
        fd = os.open(str(path), flags, 0o600)
    except FileNotFoundError:
        if not create:
            return None
        raise
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"锁文件不得为符号链接: {path}") from exc
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"锁路径不是普通文件: {path}")
    except Exception:
        os.close(fd)
        raise
    return fd


def _check_restore_marker_absent(data_dir: Path, *, action: str) -> None:
    marker = data_dir / RESTORE_MARKER_NAME
    if marker.is_symlink() or marker.exists():
        rb_hint = "（未知）"
        if marker.is_file() and not marker.is_symlink():
            try:
                info = json.loads(marker.read_text(encoding="utf-8"))
                if isinstance(info, dict) and info.get("rollback_dir"):
                    rb_hint = str(info["rollback_dir"])
            except Exception:
                pass
        raise RuntimeError(
            f"检测到上次数据库恢复中断（存在 {marker}），为防旧 WAL 页面混入已拒绝{action}；"
            f"请核查回退目录 {rb_hint} 或重新执行完整 restore --force"
        )


def _fsync_dir_best_effort(path: Path) -> None:
    try:
        dfd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


def _write_restore_marker(dst_data: Path, *, snapshot_dir: Path, rollback_dir: Path) -> Path:
    marker = dst_data / RESTORE_MARKER_NAME
    if marker.is_symlink():
        raise ValueError(f"恢复标记不得为符号链接: {marker}")
    payload = json.dumps(
        {
            "started_at": datetime.now(timezone.utc).isoformat(),
            "snapshot_dir": str(snapshot_dir),
            "rollback_dir": str(rollback_dir),
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    tmp_path = dst_data / f".{RESTORE_MARKER_NAME}.{uuid.uuid4().hex[:8]}"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(str(tmp_path), flags, 0o600)
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp_path, marker)
    _fsync_dir_best_effort(dst_data)
    return marker


@contextmanager
def engine_runtime_lock(data_dir: Path) -> Iterator[None]:
    """引擎进程级互斥锁（供 __main__.py 持有，防软链截断并拦截中断恢复态启动）。"""
    d = Path(data_dir)
    if d.is_symlink():
        raise ValueError(f"数据目录不得为符号链接: {d}")
    d.mkdir(parents=True, exist_ok=True)
    _check_restore_marker_absent(d, action="启动引擎")
    lock_path = d / "engine.lock"
    fd = _open_regular_lock_fd(lock_path, create=True)
    assert fd is not None
    locked = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except BlockingIOError as exc:
            raise RuntimeError(f"检测到另一个引擎进程正在占用数据目录: {d}") from exc
        _check_restore_marker_absent(d, action="启动引擎")
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, str(os.getpid()).encode("utf-8"))
        os.fsync(fd)
        yield
    finally:
        try:
            if locked:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


@contextmanager
def _try_exclusive_lock(path: Path, busy_msg: str, *, create: bool = True) -> Iterator[None]:
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    fd = _open_regular_lock_fd(path, create=create)
    if fd is None:
        yield
        return
    locked = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except BlockingIOError as exc:
            raise RuntimeError(busy_msg) from exc
        yield
    finally:
        try:
            if locked:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _hot_copy(src_db: Path, dst_db: Path, deadline: float, timeout_sec: float) -> None:
    """正在用的库也能抄出一份一致的，抄完检查一遍。"""
    busy_ms = max(50, min(500, int(timeout_sec * 1000)))
    src_conn = sqlite3.connect(str(src_db), timeout=busy_ms / 1000.0)
    dst_conn = sqlite3.connect(str(dst_db), timeout=busy_ms / 1000.0)
    try:
        src_conn.execute(f"PRAGMA busy_timeout={busy_ms}")

        def _progress(_status: int, _remaining: int, _total: int) -> None:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"在线热备超过截止时间 ({timeout_sec}s)，可能存在持续写锁争用")

        # 先探测是否可获取共享快照读取，避免 SQLITE_BUSY 在 C 层无进度回调空转
        try:
            src_conn.execute("BEGIN")
            src_conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
            src_conn.rollback()
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                raise TimeoutError(f"在线热备等待源库锁超时 ({timeout_sec}s): {exc}") from exc
            raise

        src_conn.backup(dst_conn, pages=64, progress=_progress, sleep=0.05)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    integrity = _integrity_check(dst_db)
    if integrity != "ok":
        raise RuntimeError(f"热备库 integrity_check 失败: {integrity}")


def create_backup(
    data_dir: Path,
    config_dir: Path | None = None,
    *,
    backup_root: Path | None = None,
    tag: str = "manual",
    keep: int = 14,
    keep_pre_upgrade: int = 3,
    timeout_sec: float = 15.0,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """对 engine.db 执行带总截止时间的 WAL 一致性在线热备，并写入带工具标识与 SHA-256 的清单。"""
    if isinstance(keep, bool) or int(keep) < 1:
        raise ValueError(f"keep 必须 >= 1，实际为 {keep!r}")
    if isinstance(keep_pre_upgrade, bool) or int(keep_pre_upgrade) < 0:
        raise ValueError(f"keep_pre_upgrade 必须 >= 0，实际为 {keep_pre_upgrade!r}")
    if timeout_sec <= 0:
        raise ValueError(f"timeout_sec 必须 > 0，实际为 {timeout_sec!r}")
    keep = int(keep)
    keep_pre_upgrade = int(keep_pre_upgrade)

    t0 = time.monotonic()
    deadline = t0 + float(timeout_sec)
    data_dir = Path(data_dir)
    _check_restore_marker_absent(data_dir, action="创建备份")
    src_db = data_dir / "engine.db"
    if src_db.is_symlink() or not src_db.is_file():
        raise FileNotFoundError(f"未找到合法数据库普通文件: {src_db}")

    root = Path(backup_root) if backup_root is not None else (data_dir / "backups" / "snapshots")
    if root.is_symlink():
        raise ValueError(f"backup_root 不得为符号链接: {root}")
    root.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    ts_slug = now.strftime("%Y%m%dT%H%M%SZ")
    safe_tag = _sanitize_tag(tag)
    rand4 = uuid.uuid4().hex[:4]
    final_name = f"{ts_slug}-{safe_tag}-{rand4}"
    final_dir = root / final_name
    tmp_dir = root / f".tmp-{final_name}"
    tmp_dir.mkdir(parents=True, exist_ok=False)

    try:
        dst_db = tmp_dir / "engine.db"
        _hot_copy(src_db, dst_db, deadline, timeout_sec)
        books = [data_dir / "auto_trade" / name for name in AUTO_TRADE_WHITELIST]
        books += sorted(p for p in (data_dir / "orderd").glob("orders_*.db") if _ORDERD_BOOK.match(p.name))
        for book in books:
            if book.is_symlink():
                raise ValueError(f"拒绝备份符号链接文件: {book.name}")
            if book.is_file():
                (tmp_dir / book.parent.name).mkdir(exist_ok=True)
                _hot_copy(book, tmp_dir / book.parent.name / book.name, deadline, timeout_sec)

        _copy_whitelisted_files(data_dir, tmp_dir / "data_files", DATA_CONFIG_WHITELIST)
        _copy_whitelisted_files(user_dir(data_dir), tmp_dir / "user_files", USER_DIR_WHITELIST)
        if config_dir is not None:
            _copy_whitelisted_files(Path(config_dir), tmp_dir / "config_files", CONFIG_DIR_WHITELIST)

        files_meta: dict[str, dict[str, Any]] = {}
        for fpath in sorted(p for p in tmp_dir.rglob("*") if p.is_file()):
            rel = fpath.relative_to(tmp_dir).as_posix()
            if is_forbidden_backup_file(fpath) or not _is_allowed_snapshot_rel(rel):
                raise RuntimeError(f"备份目录误入未授权文件: {rel}")
            sha, size = _sha256_file(fpath)
            files_meta[rel] = {"sha256": sha, "size": size}

        db_stats = _collect_db_stats(dst_db)
        git_sha = _resolve_git_sha(repo_root)
        manifest = {
            "tool": BACKUP_TOOL_ID,
            "schema_version": SCHEMA_VERSION,
            "created_at": now.isoformat(),
            "tag": safe_tag,
            "app_version": __version__,
            "git_sha": git_sha,
            "db_stats": db_stats,
            "files": files_meta,
        }
        (tmp_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(tmp_dir, final_dir)
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    pruned = prune_backups(
        root,
        keep=keep,
        keep_pre_upgrade=keep_pre_upgrade,
        protect_names={final_name},
    )
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
    return {
        "ok": True,
        "snapshot_dir": str(final_dir),
        "snapshot_name": final_name,
        "tag": safe_tag,
        "app_version": __version__,
        "git_sha": git_sha,
        "elapsed_ms": elapsed_ms,
        "db_stats": db_stats,
        "file_count": len(files_meta),
        "pruned": pruned,
    }


def list_backups(backup_root: Path) -> list[dict[str, Any]]:
    """按时间倒序列出 backup_root 下全部属于本工具管理且命名合规的快照。"""
    root = Path(backup_root)
    if root.is_symlink() or not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for entry in root.iterdir():
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith(".tmp-"):
            continue
        if not _SNAPSHOT_DIR_RE.match(entry.name):
            continue
        mf_path = entry / "manifest.json"
        if mf_path.is_symlink() or not mf_path.is_file():
            continue
        try:
            mf = _read_manifest(entry, require_owned_dir=True)
        except Exception:
            logger.warning("忽略非本工具或损坏的备份清单: %s", entry, exc_info=True)
            continue
        items.append(
            {
                "snapshot_dir": str(entry),
                "snapshot_name": entry.name,
                "created_at": str(mf.get("created_at") or ""),
                "tag": str(mf.get("tag") or ""),
                "app_version": str(mf.get("app_version") or ""),
                "git_sha": str(mf.get("git_sha") or ""),
                "file_count": len(mf.get("files") or {}),
                "db_stats": mf.get("db_stats") or {},
            }
        )
    items.sort(key=lambda x: (x["created_at"], x["snapshot_name"]), reverse=True)
    return items


def prune_backups(
    backup_root: Path,
    *,
    keep: int = 14,
    keep_pre_upgrade: int = 3,
    protect_names: set[str] | None = None,
) -> list[str]:
    """滚动保留最新 keep 份快照，并额外保护最新 keep_pre_upgrade 份 pre-upgrade 快照。"""
    if isinstance(keep, bool) or int(keep) < 1:
        raise ValueError(f"keep 必须 >= 1，实际为 {keep!r}")
    if isinstance(keep_pre_upgrade, bool) or int(keep_pre_upgrade) < 0:
        raise ValueError(f"keep_pre_upgrade 必须 >= 0，实际为 {keep_pre_upgrade!r}")
    keep = int(keep)
    keep_pre_upgrade = int(keep_pre_upgrade)

    entries = list_backups(backup_root)
    protected: set[str] = {e["snapshot_name"] for e in entries[:keep]}
    pre_upgrades = [e for e in entries if str(e.get("tag") or "").startswith("pre-upgrade")]
    protected.update(e["snapshot_name"] for e in pre_upgrades[:keep_pre_upgrade])
    if protect_names:
        protected.update(protect_names)

    pruned: list[str] = []
    for entry in entries:
        name = entry["snapshot_name"]
        if name in protected:
            continue
        path = Path(entry["snapshot_dir"])
        if path.is_symlink() or not path.is_dir() or not _SNAPSHOT_DIR_RE.match(path.name):
            continue
        try:
            _read_manifest(path, require_owned_dir=True)
        except Exception:
            continue
        shutil.rmtree(path)
        pruned.append(name)
    return pruned


def _validate_manifest_entries(snap: Path, manifest: dict[str, Any]) -> list[str]:
    gaps: list[str] = []
    files_meta: dict[str, dict[str, Any]] = manifest["files"]
    expected_set = set(files_meta.keys())
    actual_set: set[str] = set()
    seen_targets: set[Path] = set()

    for fpath in sorted(p for p in snap.rglob("*")):
        if fpath.is_symlink():
            rel = fpath.relative_to(snap).as_posix()
            gaps.append(f"快照内存在符号链接: {rel}")
            continue
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(snap).as_posix()
        if rel == "manifest.json":
            continue
        if is_forbidden_backup_file(fpath):
            gaps.append(f"快照内存在禁止的敏感或临时文件: {rel}")
        elif not _is_allowed_snapshot_rel(rel):
            gaps.append(f"快照内存在未授权路径: {rel}")
        actual_set.add(rel)

    for rel in sorted(actual_set - expected_set):
        gaps.append(f"快照内存在未登记的多余文件: {rel}")

    for rel, meta in sorted(files_meta.items()):
        if not _is_allowed_snapshot_rel(rel):
            gaps.append(f"清单包含未授权路径: {rel}")
            continue
        try:
            fpath = _safe_child(snap, rel)
        except ValueError as exc:
            gaps.append(str(exc))
            continue
        if fpath in seen_targets:
            gaps.append(f"清单存在重复目标路径别名: {rel}")
            continue
        seen_targets.add(fpath)
        if not fpath.is_file():
            gaps.append(f"缺失文件: {rel}")
            continue
        if is_forbidden_backup_file(fpath):
            gaps.append(f"清单包含禁止文件: {rel}")
            continue
        sha, size = _sha256_file(fpath)
        if not isinstance(meta, dict) or size != meta.get("size") or sha != meta.get("sha256"):
            gaps.append(f"文件校验和不匹配: {rel}")

    if "engine.db" not in files_meta:
        gaps.append("清单缺少 engine.db")
    return gaps


def _verify_db_stats_match(db_path: Path, expected_stats: dict[str, Any]) -> tuple[dict[str, int | None], list[str]]:
    actual = _collect_db_stats(db_path)
    gaps: list[str] = []
    for tbl in CORE_TABLES:
        if expected_stats.get(tbl) != actual.get(tbl):
            gaps.append(f"表 {tbl} 行数不一致: 期望 {expected_stats.get(tbl)} != 实际 {actual.get(tbl)}")
    return actual, gaps


def verify_restore_backup(snapshot_dir: Path, *, target_dir: Path | None = None) -> dict[str, Any]:
    """校验快照完整性与路径白名单，并始终在独占新建临时目录中模拟恢复与可读性核验。"""
    t0 = time.monotonic()
    snap = Path(snapshot_dir)
    if target_dir is not None:
        td = Path(target_dir)
        if td.is_symlink():
            raise ValueError(f"校验目标目录不得为符号链接: {td}")
        if td.exists():
            if not td.is_dir():
                raise ValueError(f"校验目标路径不是目录: {td}")
            if any(td.iterdir()):
                raise FileExistsError(f"verify 拒绝复用非空目录以防覆盖已有数据: {td}")
        else:
            td.mkdir(parents=True, exist_ok=True)
        parent_dir: str | None = str(td)
    else:
        parent_dir = None

    try:
        manifest = _read_manifest(snap)
    except Exception as exc:
        return {
            "ok": False,
            "snapshot_dir": str(snap),
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
            "gaps": [f"清单无效: {exc}"],
            "db_stats": {},
        }

    gaps = _validate_manifest_entries(snap, manifest)
    actual_stats: dict[str, int | None] = {}
    if not gaps:
        files_meta: dict[str, dict[str, Any]] = manifest["files"]
        with tempfile.TemporaryDirectory(prefix="ibkr_bkp_verify_", dir=parent_dir) as dest_str:
            dest = Path(dest_str)
            for rel in sorted(files_meta.keys()):
                src = _safe_child(snap, rel)
                dst = _safe_child(dest, rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

            restored_db = dest / "engine.db"
            for rel in sorted(files_meta):
                if rel.startswith(("auto_trade/", "orderd/")) and (bad := _integrity_check(dest / rel)) != "ok":
                    gaps.append(f"{rel} integrity_check 异常: {bad}")
            integrity = _integrity_check(restored_db)
            if integrity != "ok":
                gaps.append(f"恢复库 integrity_check 异常: {integrity}")
            else:
                actual_stats, stat_gaps = _verify_db_stats_match(restored_db, manifest.get("db_stats") or {})
                gaps.extend(stat_gaps)
                try:
                    from ibkr_engine.state_machine import EngineStore

                    store = EngineStore.open(restored_db)
                    try:
                        store.list_drafts()
                        store.get_meta("backup.last_daily_et", "")
                        store.list_audit(limit=5)
                    finally:
                        store.conn.close()
                except Exception as exc:
                    gaps.append(f"EngineStore 打开恢复库失败: {exc}")

    return {
        "ok": len(gaps) == 0,
        "snapshot_dir": str(snap),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "gaps": gaps,
        "db_stats": actual_stats,
    }


def _restore_rollback_entries(
    swapped: list[tuple[Path, Path | None]],
    removed_sidecars: list[tuple[Path, Path]],
) -> bool:
    ok = True
    for dst, backup_copy in reversed(swapped):
        try:
            if backup_copy is not None and backup_copy.is_file():
                tmp_rb = dst.parent / f".rb-{uuid.uuid4().hex[:6]}-{dst.name}"
                shutil.copy2(backup_copy, tmp_rb)
                os.replace(tmp_rb, dst)
            elif dst.exists():
                dst.unlink()
        except Exception:
            ok = False
            logger.exception("恢复回滚失败: %s", dst)
    for orig_sidecar, backup_copy in reversed(removed_sidecars):
        try:
            if backup_copy.is_file():
                shutil.copy2(backup_copy, orig_sidecar)
        except Exception:
            ok = False
            logger.exception("回滚 WAL/SHM 失败: %s", orig_sidecar)
    return ok


def restore_backup(
    snapshot_dir: Path,
    target_data_dir: Path,
    *,
    target_config_dir: Path | None = None,
    force: bool = False,
    include_updater_state: bool = False,
) -> dict[str, Any]:
    """先完整校验与全部暂存，确认引擎离线互斥后保留原库/WAL 回退副本并执行多文件切换。

    注：执行恢复前请确保对应数据目录的 ibkr-engine 进程已停止。
    """
    t0 = time.monotonic()
    snap = Path(snapshot_dir)
    verify_res = verify_restore_backup(snap)
    if not verify_res.get("ok"):
        raise ValueError(f"快照校验未通过，拒绝恢复: {'; '.join(verify_res.get('gaps') or [])}")

    manifest = _read_manifest(snap)
    dst_data = Path(target_data_dir)
    if dst_data.is_symlink():
        raise ValueError(f"目标数据目录不得为符号链接: {dst_data}")
    if dst_data.exists() and not dst_data.is_dir():
        raise ValueError(f"目标数据路径不是目录: {dst_data}")
    if target_config_dir is not None:
        dst_cfg_check = Path(target_config_dir)
        if dst_cfg_check.is_symlink():
            raise ValueError(f"目标配置目录不得为符号链接: {dst_cfg_check}")
        if dst_cfg_check.exists() and not dst_cfg_check.is_dir():
            raise ValueError(f"目标配置路径不是目录: {dst_cfg_check}")

    dst_data.mkdir(parents=True, exist_ok=True)
    with (
        _try_exclusive_lock(
            dst_data / "engine.lock",
            f"检测到引擎进程正在运行并占用 {dst_data}，请先停止引擎后再恢复",
            create=False,
        ),
        _try_exclusive_lock(
            dst_data / "upgrade.lock",
            f"检测到自动升级任务正在运行并占用 {dst_data}，请稍后再恢复",
            create=False,
        ),
        _try_exclusive_lock(
            dst_data / ".restore.lock",
            f"检测到另一恢复任务正在运行并占用 {dst_data}",
            create=True,
        ),
    ):
        dst_db = dst_data / "engine.db"
        marker_path = dst_data / RESTORE_MARKER_NAME
        if marker_path.is_symlink():
            raise ValueError(f"恢复标记不得为符号链接: {marker_path}")
        had_prior_marker = marker_path.exists()
        if had_prior_marker and not force:
            raise FileExistsError(f"检测到上次恢复未完成标记 {marker_path}，请核查后使用 force=True 重新完整恢复")
        if dst_db.is_symlink():
            raise ValueError(f"目标数据库路径不得为符号链接: {dst_db}")
        if dst_db.exists() and not force:
            raise FileExistsError(f"目标数据库已存在且未指定 force=True: {dst_db}")
        if dst_db.exists() and not dst_db.is_file():
            raise ValueError(f"目标数据库路径不是普通文件: {dst_db}")

        # 规划所有目标文件并执行严格白名单与冲突预检
        planned: list[tuple[str, Path, Path]] = [("engine.db", _safe_child(snap, "engine.db"), dst_db)]
        seen_dst: set[Path] = {dst_db.resolve()}
        kept: list[str] = []

        for rel in sorted(manifest["files"].keys()):
            if rel == "engine.db":
                continue
            if rel == UPDATER_STATE_REL and not include_updater_state:
                continue
            if not _is_allowed_snapshot_rel(rel):
                raise ValueError(f"清单包含未授权路径: {rel}")
            prefix, name = rel.split("/", 1)
            if prefix == "data_files":
                dst = dst_data / name
            elif prefix == "config_files":
                if target_config_dir is None:
                    continue
                dst_cfg = Path(target_config_dir)
                dst_cfg.mkdir(parents=True, exist_ok=True)
                dst = dst_cfg / name
            elif prefix == "user_files":
                dst_user = user_dir(dst_data)
                if dst_user.is_symlink():
                    raise ValueError(f"目标个人目录不得为符号链接: {dst_user}")
                dst_user.mkdir(parents=True, exist_ok=True)
                dst = dst_user / name
            elif prefix in {"auto_trade", "orderd"}:
                dst = dst_data / prefix / name
                if any(p.exists() or p.is_symlink() for p in (dst, dst.with_name(name + "-wal"))):
                    kept.append(rel)
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
            else:
                raise ValueError(f"清单包含未知前缀: {rel}")
            if dst.is_symlink():
                raise ValueError(f"目标文件不得为符号链接: {dst}")
            if dst.exists() and not dst.is_file():
                raise ValueError(f"目标路径已存在且不是普通文件: {dst}")
            resolved_dst = dst.resolve()
            if resolved_dst in seen_dst:
                raise ValueError(f"检测到重复恢复目标路径: {rel}")
            seen_dst.add(resolved_dst)
            planned.append((rel, _safe_child(snap, rel), dst))

        # 阶段 1：全部暂存并复验数据库（不删除/覆盖任何现有目标文件）
        staged: list[tuple[str, Path, Path]] = []
        rollback_dir: Path | None = None
        swapped: list[tuple[Path, Path | None]] = []
        removed_sidecars: list[tuple[Path, Path]] = []
        try:
            for rel, src, dst in planned:
                tmp_stage = dst.parent / f".{dst.name}.restore-{uuid.uuid4().hex[:8]}"
                shutil.copy2(src, tmp_stage)
                if rel.startswith("orderd/"):  # 恢复出来的指令一律不发
                    with contextlib.closing(sqlite3.connect(tmp_stage)) as db, db:
                        db.execute("UPDATE commands SET state='void', note='从备份恢复，不发' WHERE state='waiting'")
                staged.append((rel, tmp_stage, dst))

            staged_db = staged[0][1]
            integrity = _integrity_check(staged_db)
            if integrity != "ok":
                raise RuntimeError(f"暂存恢复库 integrity_check 失败: {integrity}")
            _, stat_gaps = _verify_db_stats_match(staged_db, manifest.get("db_stats") or {})
            if stat_gaps:
                raise ValueError(f"暂存恢复库统计与清单不符: {'; '.join(stat_gaps)}")

            # 阶段 2：先完整备份现有原库、WAL/SHM 与待覆盖配置至 pre-restore 回退目录
            ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            rollback_dir = dst_data / "backups" / f"pre-restore-{ts_slug}-{uuid.uuid4().hex[:4]}"
            rollback_copies: dict[Path, Path] = {}
            sidecar_copies: list[tuple[Path, Path]] = []
            for _, _, dst in staged:
                if dst.exists():
                    rollback_dir.mkdir(parents=True, exist_ok=True)
                    rb_copy = rollback_dir / f"{len(rollback_copies)}-{dst.name}"
                    shutil.copy2(dst, rb_copy)
                    rollback_copies[dst] = rb_copy
            for sidecar_name in ("engine.db-wal", "engine.db-shm"):
                sc = dst_data / sidecar_name
                if sc.exists() and sc.is_file() and not sc.is_symlink():
                    rollback_dir.mkdir(parents=True, exist_ok=True)
                    sc_copy = rollback_dir / sidecar_name
                    shutil.copy2(sc, sc_copy)
                    sidecar_copies.append((sc, sc_copy))

            # 阶段 3：先写并 fsync 恢复中断标记，再先删旧 WAL/SHM，随后原子切换新库与配置
            wrote_marker = False
            _write_restore_marker(dst_data, snapshot_dir=snap, rollback_dir=rollback_dir)
            wrote_marker = True
            for sc, sc_copy in sidecar_copies:
                if sc.exists():
                    sc.unlink()
                    removed_sidecars.append((sc, sc_copy))
            _fsync_dir_best_effort(dst_data)

            for rel, tmp_stage, dst in staged:
                os.replace(tmp_stage, dst)
                swapped.append((dst, rollback_copies.get(dst)))
            _fsync_dir_best_effort(dst_data)

            final_integrity = _integrity_check(dst_db)
            if final_integrity != "ok":
                raise RuntimeError(f"恢复后目标数据库 integrity_check 失败: {final_integrity}")
            final_stats, final_gaps = _verify_db_stats_match(dst_db, manifest.get("db_stats") or {})
            if final_gaps:
                raise RuntimeError(f"恢复后目标数据库统计不一致: {'; '.join(final_gaps)}")
            marker_path.unlink(missing_ok=True)
            _fsync_dir_best_effort(dst_data)
        except Exception:
            rollback_ok = True
            if swapped or removed_sidecars:
                rollback_ok = _restore_rollback_entries(swapped, removed_sidecars)
            if rollback_ok and not had_prior_marker and locals().get("wrote_marker"):
                try:
                    marker_path.unlink(missing_ok=True)
                    _fsync_dir_best_effort(dst_data)
                except OSError:
                    pass
            raise
        finally:
            for _, tmp_stage, _ in staged:
                if tmp_stage.exists():
                    try:
                        tmp_stage.unlink()
                    except OSError:
                        pass

    return {
        "ok": True,
        "snapshot_dir": str(snap),
        "target_data_dir": str(dst_data),
        "rollback_dir": str(rollback_dir) if rollback_dir and rollback_dir.is_dir() else "",
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "restored_files": [rel for rel, _, _ in planned],
        "kept_files": kept,
        "db_stats": final_stats,
    }


def maybe_daily_backup(
    store: Any,
    data_dir: Path | None,
    config_dir: Path | None,
    day_et: str,
    *,
    keep: int = 14,
    sync: bool = False,
) -> dict[str, Any] | None:
    """盘后每个美东交易日仅执行一次在线热备；默认后台线程执行不阻塞主循环。"""
    if store is None or data_dir is None or not day_et or os.environ.get("HETIAN_BASE"):
        return None  # 安装包版由 packaged/ 每天整份备份，不重复做
    db_path = Path(data_dir) / "engine.db"
    if not db_path.is_file():
        return None
    if store.get_meta("backup.last_daily_et", "") == day_et:
        return None

    def _run_job() -> dict[str, Any] | None:
        if not _DAILY_BACKUP_LOCK.acquire(blocking=False):
            return None
        try:
            if store.get_meta("backup.last_daily_et", "") == day_et:
                return None
            res = create_backup(
                Path(data_dir),
                config_dir=Path(config_dir) if config_dir is not None else None,
                tag=f"daily-{day_et}",
                keep=keep,
            )
            store.set_meta("backup.last_daily_et", day_et)
            return res
        except Exception:
            logger.warning("每日自动热备失败（不阻塞引擎主循环）day=%s", day_et, exc_info=True)
            return None
        finally:
            _DAILY_BACKUP_LOCK.release()

    if sync:
        return _run_job()
    t = threading.Thread(target=_run_job, name=f"daily-backup-{day_et}", daemon=True)
    t.start()
    return {"ok": True, "scheduled": True, "day_et": day_et}
