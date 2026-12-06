"""写持仓快照文件（原子写入，权限 600，不含账户号）。"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ACCOUNT_RE = re.compile(r"\b(U|DU|F|DF|I)\d{5,}\b")


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return ACCOUNT_RE.sub("[账户号已隐藏]", value)
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items() if k.lower() not in {"accountid", "account", "acctalias"}}
    return value


def build_snapshot(positions: list[dict[str, Any]], source: str, as_of: str | None, notes: list[str]) -> dict[str, Any]:
    return _scrub(
        {
            "schema": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": source,  # flex | manual | none
            "as_of": as_of,
            "positions": positions,
            "notes": notes,
        }
    )


def write_snapshot(path: Path, snap: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path
