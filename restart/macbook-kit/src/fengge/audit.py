from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


def append_audit(path: Path, message: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"{stamp} {message}\n")
