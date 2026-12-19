"""SQLite WAL 一致性在线热备、校验、滚动清理与隔离恢复演练（叶子模块，零报单写入口）。"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import fnmatch
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import time
from typing import Any
import uuid

from ibkr_engine import __version__
from ibkr_engine.version_info import get_build_info

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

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
)

CONFIG_DIR_WHITELIST = (
    "order_rules.yaml",
    "watchlist_panel.json",
    "engine.yaml",
)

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


def is_forbidden_backup_file(path: Path) -> bool:
    """判断文件名是否命中密钥、令牌或 SQLite 临时 WAL/SHM 禁止备份规则。"""
    name = path.name.lower()
    for pat in FORBIDDEN_SECRET_PATTERNS:
        if fnmatch.fnmatch(name, pat.lower()):
            return True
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


def _read_manifest(snapshot_dir: Path) -> dict[str, Any]:
    mf_path = snapshot_dir / "manifest.json"
    if not mf_path.is_file():
        raise FileNotFoundError(f"缺少 manifest.json: {snapshot_dir}")
    data = json.loads(mf_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"manifest.json 格式或 schema_version 不合法: {snapshot_dir}")
    if not isinstance(data.get("files"), dict):
        raise ValueError(f"manifest.json 缺少合法 files 字段: {snapshot_dir}")
    return data


def _safe_child(root: Path, rel: str) -> Path:
    root_resolved = root.resolve()
    candidate = (root_resolved / rel).resolve()
    if not candidate.is_relative_to(root_resolved) or candidate == root_resolved:
        raise ValueError(f"检测到越界相对路径: {rel!r}")
    return candidate


def _copy_whitelisted_files(src_dir: Path, dst_dir: Path, names: tuple[str, ...]) -> list[Path]:
    copied: list[Path] = []
    if not src_dir.is_dir():
        return copied
    for name in names:
        src = src_dir / name
        if not src.is_file() or is_forbidden_backup_file(src):
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / name
        shutil.copy2(src, dst)
        copied.append(dst)
    return copied


def create_backup(
    data_dir: Path,
    config_dir: Path | None = None,
    *,
    backup_root: Path | None = None,
    tag: str = "manual",
    keep: int = 14,
    keep_pre_upgrade: int = 3,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """对 engine.db 执行 WAL 一致性在线热备，打包白名单配置并写入带 SHA-256 的清单。"""
    t0 = time.monotonic()
    data_dir = Path(data_dir)
    src_db = data_dir / "engine.db"
    if not src_db.is_file():
        raise FileNotFoundError(f"未找到数据库文件: {src_db}")

    root = Path(backup_root) if backup_root is not None else (data_dir / "backups" / "snapshots")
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
        src_conn = sqlite3.connect(str(src_db), timeout=15.0)
        dst_conn = sqlite3.connect(str(dst_db), timeout=15.0)
        try:
            src_conn.backup(dst_conn)
            dst_conn.commit()
        finally:
            dst_conn.close()
            src_conn.close()

        integrity = _integrity_check(dst_db)
        if integrity != "ok":
            raise RuntimeError(f"热备库 integrity_check 失败: {integrity}")

        _copy_whitelisted_files(data_dir, tmp_dir / "data_files", DATA_CONFIG_WHITELIST)
        if config_dir is not None:
            _copy_whitelisted_files(Path(config_dir), tmp_dir / "config_files", CONFIG_DIR_WHITELIST)

        files_meta: dict[str, dict[str, Any]] = {}
        for fpath in sorted(p for p in tmp_dir.rglob("*") if p.is_file()):
            if is_forbidden_backup_file(fpath):
                raise RuntimeError(f"备份目录误入禁止文件: {fpath.name}")
            rel = fpath.relative_to(tmp_dir).as_posix()
            sha, size = _sha256_file(fpath)
            files_meta[rel] = {"sha256": sha, "size": size}

        db_stats = _collect_db_stats(dst_db)
        git_sha = _resolve_git_sha(repo_root)
        manifest = {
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

    pruned = prune_backups(root, keep=keep, keep_pre_upgrade=keep_pre_upgrade)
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
    """按时间倒序列出 backup_root 下全部含合法 manifest.json 的快照。"""
    root = Path(backup_root)
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for entry in root.iterdir():
        if not entry.is_dir() or entry.name.startswith(".tmp-"):
            continue
        mf_path = entry / "manifest.json"
        if not mf_path.is_file():
            continue
        try:
            mf = _read_manifest(entry)
        except Exception:
            logger.warning("忽略损坏的备份清单: %s", entry, exc_info=True)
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
) -> list[str]:
    """滚动保留最新 keep 份快照，并额外保护最新 keep_pre_upgrade 份 pre-upgrade 快照。"""
    entries = list_backups(backup_root)
    protected: set[str] = {e["snapshot_name"] for e in entries[: max(0, keep)]}
    pre_upgrades = [e for e in entries if str(e.get("tag") or "").startswith("pre-upgrade")]
    protected.update(e["snapshot_name"] for e in pre_upgrades[: max(0, keep_pre_upgrade)])

    pruned: list[str] = []
    for entry in entries:
        name = entry["snapshot_name"]
        if name in protected:
            continue
        path = Path(entry["snapshot_dir"])
        if path.is_dir() and (path / "manifest.json").is_file():
            shutil.rmtree(path)
            pruned.append(name)
    return pruned


def verify_restore_backup(snapshot_dir: Path, *, target_dir: Path | None = None) -> dict[str, Any]:
    """校验快照完整性、防密钥混入，并在全新隔离目录模拟恢复与 EngineStore 可读性核验。"""
    t0 = time.monotonic()
    snap = Path(snapshot_dir)
    gaps: list[str] = []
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

    files_meta: dict[str, dict[str, Any]] = manifest["files"]
    expected_set = set(files_meta.keys())
    actual_set: set[str] = set()
    for fpath in sorted(p for p in snap.rglob("*") if p.is_file()):
        rel = fpath.relative_to(snap).as_posix()
        if rel == "manifest.json":
            continue
        if is_forbidden_backup_file(fpath):
            gaps.append(f"快照内存在禁止的敏感或临时文件: {rel}")
        actual_set.add(rel)

    for rel in sorted(actual_set - expected_set):
        gaps.append(f"快照内存在未登记的多余文件: {rel}")

    for rel, meta in sorted(files_meta.items()):
        try:
            fpath = _safe_child(snap, rel)
        except ValueError as exc:
            gaps.append(str(exc))
            continue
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

    actual_stats: dict[str, int | None] = {}
    if not gaps:
        ctx = nullcontext(str(target_dir)) if target_dir is not None else tempfile.TemporaryDirectory(prefix="ibkr_bkp_verify_")
        with ctx as dest_str:
            dest = Path(dest_str)
            dest.mkdir(parents=True, exist_ok=True)
            for rel in sorted(files_meta.keys()):
                src = _safe_child(snap, rel)
                dst = _safe_child(dest, rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

            restored_db = dest / "engine.db"
            integrity = _integrity_check(restored_db)
            if integrity != "ok":
                gaps.append(f"恢复库 integrity_check 异常: {integrity}")
            else:
                actual_stats = _collect_db_stats(restored_db)
                expected_stats = manifest.get("db_stats") or {}
                for tbl in CORE_TABLES:
                    if expected_stats.get(tbl) != actual_stats.get(tbl):
                        gaps.append(f"表 {tbl} 行数不一致: 期望 {expected_stats.get(tbl)} != 实际 {actual_stats.get(tbl)}")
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


def restore_backup(
    snapshot_dir: Path,
    target_data_dir: Path,
    *,
    target_config_dir: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """先完整校验快照，再原子恢复至目标数据目录（默认拒绝覆盖已有 engine.db）。"""
    t0 = time.monotonic()
    snap = Path(snapshot_dir)
    verify_res = verify_restore_backup(snap)
    if not verify_res.get("ok"):
        raise ValueError(f"快照校验未通过，拒绝恢复: {'; '.join(verify_res.get('gaps') or [])}")

    dst_data = Path(target_data_dir)
    dst_db = dst_data / "engine.db"
    if dst_db.exists() and not force:
        raise FileExistsError(f"目标数据库已存在且未指定 force=True: {dst_db}")

    dst_data.mkdir(parents=True, exist_ok=True)
    for sidecar in ("engine.db-wal", "engine.db-shm"):
        p = dst_data / sidecar
        if p.exists():
            p.unlink()

    tmp_db = dst_data / f".engine.db.restore-{uuid.uuid4().hex[:8]}"
    try:
        shutil.copy2(snap / "engine.db", tmp_db)
        os.replace(tmp_db, dst_db)
    except Exception:
        if tmp_db.exists():
            tmp_db.unlink()
        raise

    restored_files: list[str] = ["engine.db"]
    data_files_dir = snap / "data_files"
    if data_files_dir.is_dir():
        for src in sorted(p for p in data_files_dir.iterdir() if p.is_file()):
            if is_forbidden_backup_file(src):
                continue
            dst = dst_data / src.name
            tmp_f = dst_data / f".{src.name}.restore-{uuid.uuid4().hex[:6]}"
            shutil.copy2(src, tmp_f)
            os.replace(tmp_f, dst)
            restored_files.append(f"data_files/{src.name}")

    if target_config_dir is not None:
        cfg_files_dir = snap / "config_files"
        if cfg_files_dir.is_dir():
            dst_cfg = Path(target_config_dir)
            dst_cfg.mkdir(parents=True, exist_ok=True)
            for src in sorted(p for p in cfg_files_dir.iterdir() if p.is_file()):
                if is_forbidden_backup_file(src):
                    continue
                dst = dst_cfg / src.name
                tmp_f = dst_cfg / f".{src.name}.restore-{uuid.uuid4().hex[:6]}"
                shutil.copy2(src, tmp_f)
                os.replace(tmp_f, dst)
                restored_files.append(f"config_files/{src.name}")

    integrity = _integrity_check(dst_db)
    if integrity != "ok":
        raise RuntimeError(f"恢复后目标数据库 integrity_check 失败: {integrity}")

    return {
        "ok": True,
        "snapshot_dir": str(snap),
        "target_data_dir": str(dst_data),
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "restored_files": restored_files,
        "db_stats": _collect_db_stats(dst_db),
    }


def maybe_daily_backup(
    store: Any,
    data_dir: Path | None,
    config_dir: Path | None,
    day_et: str,
    *,
    keep: int = 14,
) -> dict[str, Any] | None:
    """盘后每个美东交易日仅执行一次在线热备；内存库或异常绝不阻塞引擎主循环。"""
    if store is None or data_dir is None or not day_et:
        return None
    db_path = Path(data_dir) / "engine.db"
    if not db_path.is_file():
        return None
    if store.get_meta("backup.last_daily_et", "") == day_et:
        return None
    try:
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
