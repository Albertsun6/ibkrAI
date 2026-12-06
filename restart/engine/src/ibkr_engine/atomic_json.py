"""统一 JSON 原子持久化与 CSV 安全转义基础设施。

全仓库所有 JSON 状态文件（列配置、自选、手工选股、指标缓存、报价快照）均走本模块：
- 按规范化路径加线程锁，消除并发 read-modify-write 覆盖；
- 同目录独立临时文件（mkstemp）+ os.replace 原子替换，崩溃或异常自动清理临时文件；
- 统一 CSV 公式注入防护（与前端 DeskTable.exportCsv 同口径）。
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

_LOCK_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.Lock] = {}
_NUM_RE = re.compile(r"^[+-]?\d+(,\d{3})*(\.\d+)?%?$")


def _path_lock(path: Path) -> threading.Lock:
    key = str(Path(path).resolve(strict=False))
    with _LOCK_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _PATH_LOCKS[key] = lock
        return lock


def read_json_safe(path: Path, default: Any = None) -> Any:
    """安全读取 UTF-8 JSON；缺失或损坏时返回 default，不抛异常。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return default


def _write_unlocked(path: Path, data: Any, *, indent: int | None = 2, fsync: bool = False) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=indent)
    if indent is not None:
        text += "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            if fsync:
                os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, data: Any, *, indent: int | None = 2, fsync: bool = False) -> None:
    """带路径级线程锁的原子 JSON 写入。"""
    with _path_lock(path):
        _write_unlocked(path, data, indent=indent, fsync=fsync)


def atomic_update_json(
    path: Path,
    updater: Callable[[Any], Any],
    *,
    default: Any = None,
    indent: int | None = 2,
    fsync: bool = False,
) -> Any:
    """在路径级线程锁保护下完成 read → update → atomic write，返回更新后的完整对象。"""
    with _path_lock(path):
        current = read_json_safe(path, default)
        updated = updater(current)
        _write_unlocked(path, updated, indent=indent, fsync=fsync)
        return updated


def safe_csv_cell(val: Any) -> Any:
    """防护 Excel/Numbers CSV 公式注入（含前导空白后的 =, @, tab, CR 及非纯数字 +/- 前缀，保留原值）。"""
    if not isinstance(val, str) or not val:
        return val
    trimmed = val.lstrip(" \t\r\n")
    first = val[0]
    if first in ("=", "@", "\t", "\r") or (trimmed and trimmed[0] in ("=", "@")):
        return "'" + val
    if (first in ("+", "-") and not _NUM_RE.match(val)) or (
        trimmed and trimmed[0] in ("+", "-") and not _NUM_RE.match(trimmed)
    ):
        return "'" + val
    return val
