"""合并 state/last_run.json。

#158 的约定 B 已在 main 上（docs/last_run.md）：权威记录是 tasks.spcx_open_monitor，
平铺键是镜像，每次写入删掉顶层 status / missing。合并逻辑直接用
scripts/update_last_run.py 的 apply_update，不整文件覆盖。
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from scripts.update_last_run import apply_update

TASK = "spcx_open_monitor"


def is_failed(status: str) -> bool:
    return status == "failed" or status.startswith("failed_") or status.startswith("failed ")


def normalize_at(value: str) -> str:
    text = value.strip()
    if text.endswith("Z"):
        parsed = datetime.fromisoformat(text[:-1] + "+00:00")
    else:
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("时间必须带时区")
    utc = parsed.astimezone(timezone.utc).replace(microsecond=0)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def merge_last_run(
    data: dict,
    *,
    status: str,
    at: str,
    missing: list[str],
    extra: dict | None = None,
) -> dict:
    if not isinstance(data, dict):
        raise ValueError("last_run.json 必须是对象")
    for key in extra or {}:
        if key == TASK or key.startswith(f"{TASK}_status") or key.startswith(f"{TASK}_missing"):
            raise ValueError(f"extra 不得包含 {key}")
    return apply_update(copy.deepcopy(data), TASK, status, at, list(missing), dict(extra or {}))


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} 必须是 JSON 对象")
    return raw


def dump_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
