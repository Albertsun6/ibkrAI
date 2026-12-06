#!/usr/bin/env python3
"""把一次 routine 的结果合并进 state/last_run.json。

约定 B（2026-10-05，跟踪 #155 / #151）：

- 权威记录是 ``tasks.<任务名>``。``status`` 是该任务最近一次尝试的结果，
  ``last_success`` 是该任务上次非 failed 完成的时间。
- 顶层 ``status`` / ``missing`` 不是总状态。每次写入都会删掉这两个键。
- 平铺键是镜像：``<任务>`` = last_success，``<任务>_status`` = 最近一次尝试的 status。
- ``failed`` 不推进 last_success。同一次运行先写成成功、push 失败后用同一个 ``--at``
  再写成 failed 时，退回 ``previous_success``。

没有单独的读取总开关。要看新闻成没成，读 ``tasks.intraday_news.status``，
不要读顶层 ``status``。
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

TASK_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ISO_UTC = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
RESERVED_TASK_NAMES = frozenset({"status", "missing", "tasks", "previous_success"})
SEED_TASKS = ("premarket", "intraday", "close")


def is_failed(status: str) -> bool:
    return status == "failed" or status.startswith("failed_") or status.startswith("failed ")


def valid_task_name(name: str) -> bool:
    return bool(TASK_NAME.fullmatch(name)) and name not in RESERVED_TASK_NAMES


def looks_like_iso(value: object) -> bool:
    return isinstance(value, str) and bool(ISO_UTC.fullmatch(value.strip()))


def normalize_at(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("时间必须是字符串")
    text = value.strip()
    if not ISO_UTC.fullmatch(text):
        raise ValueError(f"时间必须是带时区的 ISO8601：{value}")
    if text.endswith("Z"):
        parsed = datetime.fromisoformat(text[:-1] + "+00:00")
    else:
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("时间必须带时区")
    utc = parsed.astimezone(timezone.utc).replace(microsecond=0)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def task_names_from_flat(data: dict) -> set[str]:
    names: set[str] = set()
    for key in data:
        if not isinstance(key, str):
            continue
        if key.startswith("last_attempt_"):
            rest = key[len("last_attempt_") :]
            if rest.endswith("_status"):
                rest = rest[: -len("_status")]
            if valid_task_name(rest):
                names.add(rest)
        elif key.endswith("_status") and not key.startswith("last_attempt_"):
            rest = key[: -len("_status")]
            if valid_task_name(rest):
                names.add(rest)
    for seed in SEED_TASKS:
        if looks_like_iso(data.get(seed)):
            names.add(seed)
    return names


def _string_or_none(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None


def task_from_flat(data: dict, name: str) -> dict:
    entry: dict = {}
    if looks_like_iso(data.get(name)):
        entry["last_success"] = data[name].strip()
    attempt = data.get(f"last_attempt_{name}")
    if looks_like_iso(attempt):
        entry["last_attempt"] = attempt.strip()
    elif "last_success" in entry:
        entry["last_attempt"] = entry["last_success"]
    status = _string_or_none(data.get(f"last_attempt_{name}_status"))
    if status is None:
        status = _string_or_none(data.get(f"{name}_status"))
    if status is not None:
        entry["status"] = status
    missing = data.get(f"{name}_missing")
    if isinstance(missing, list):
        entry["missing"] = list(missing)
    elif isinstance(data.get(f"{name}_failed"), list) and data[f"{name}_failed"]:
        # 新闻任务把缺失写在 `<任务>_failed`，不是 `<任务>_missing`。
        entry["missing"] = list(data[f"{name}_failed"])
    return entry


def _legacy_item_matches(text: str, name: str) -> bool:
    return text == name or text.startswith(name + " ") or text.startswith(name + ":")


def assign_legacy_missing(tasks: dict, legacy_missing: list) -> list:
    unmatched = []
    names = sorted((n for n in tasks if valid_task_name(n)), key=len, reverse=True)
    for item in legacy_missing:
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        matched = next((name for name in names if _legacy_item_matches(text, name)), None)
        if matched is None:
            unmatched.append(item)
            continue
        entry = tasks[matched]
        current = list(entry.get("missing") or [])
        if item not in current:
            current.append(item)
        entry["missing"] = current
    return unmatched


def order_data(data: dict) -> dict:
    ordered = {}
    if "tasks" in data:
        ordered["tasks"] = data["tasks"]
    for key, value in data.items():
        if key != "tasks":
            ordered[key] = value
    return ordered


def migrate(data: dict) -> dict:
    """把平铺键收成 tasks，并去掉顶层 status / missing。不发明缺失的 status。"""
    if not isinstance(data, dict):
        raise ValueError("last_run.json 必须是 JSON 对象")
    data = copy.deepcopy(data)
    raw_tasks = data.get("tasks")
    if raw_tasks is None:
        tasks: dict = {}
    elif isinstance(raw_tasks, dict):
        tasks = raw_tasks
    else:
        raise ValueError("tasks 必须是对象")

    for name in sorted(task_names_from_flat(data) | set(tasks)):
        if not valid_task_name(name):
            continue
        current = tasks.get(name)
        if not isinstance(current, dict):
            current = {}
        built = task_from_flat(data, name)
        for key, value in built.items():
            if key not in current or current.get(key) in (None, "", []):
                if value in (None, "", []):
                    continue
                current[key] = value
        if current:
            tasks[name] = current

    legacy_missing = data.get("missing")
    unmatched: list = []
    if isinstance(legacy_missing, list) and legacy_missing:
        unmatched = assign_legacy_missing(tasks, legacy_missing)

    data["tasks"] = tasks
    data.pop("status", None)
    data.pop("missing", None)
    if unmatched:
        retired = list(data.get("retired_top_level_missing") or [])
        for item in unmatched:
            if item not in retired:
                retired.append(item)
        data["retired_top_level_missing"] = retired
    return order_data(data)


def _check_extra(extra: dict, task: str) -> None:
    if not isinstance(extra, dict):
        raise ValueError("extra 必须是 JSON 对象")
    banned_prefix = (
        task,
        f"{task}_status",
        f"{task}_missing",
        f"last_attempt_{task}",
        f"last_attempt_{task}_status",
    )
    for key in extra:
        if key in {"status", "missing", "tasks"} or key in banned_prefix:
            raise ValueError(f"extra 不得包含 {key}，状态请用 --status / --missing")
        if key == "previous_success" or key.startswith("last_attempt_"):
            raise ValueError(f"extra 不得包含 {key}")


def apply_update(
    data: dict,
    task: str,
    status: str,
    at: str,
    missing: list[str] | None = None,
    extra: dict | None = None,
) -> dict:
    if not valid_task_name(task):
        raise ValueError(f"任务名不合法：{task}")
    if not isinstance(status, str) or not status.strip():
        raise ValueError("status 必须是非空字符串")
    status = status.strip()
    at = normalize_at(at)
    items = list(missing or [])
    for item in items:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("missing 项必须是非空字符串")
    extra = extra or {}
    _check_extra(extra, task)

    data = migrate(data)
    entry = dict(data["tasks"].get(task) or {})
    entry["last_attempt"] = at
    entry["status"] = status
    entry["missing"] = items

    if is_failed(status):
        if entry.get("last_success") == at:
            previous = entry.get("previous_success")
            if isinstance(previous, str) and previous:
                entry["last_success"] = previous
            else:
                entry.pop("last_success", None)
    else:
        current_success = entry.get("last_success")
        if isinstance(current_success, str) and current_success != at:
            entry["previous_success"] = current_success
        entry["last_success"] = at

    data["tasks"][task] = entry
    if entry.get("last_success"):
        data[task] = entry["last_success"]
    elif data.get(task) == at:
        data.pop(task, None)

    data[f"{task}_status"] = status
    data[f"last_attempt_{task}"] = at
    data[f"last_attempt_{task}_status"] = status
    data[f"{task}_missing"] = items
    for key, value in extra.items():
        data[key] = value
    data.pop("status", None)
    data.pop("missing", None)
    return order_data(data)


def load_file(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{path} 是空文件")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path} 必须是 JSON 对象")
    return data


def save_file(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, path)


def parse_extra(raw: str | None) -> dict:
    if raw is None or raw.strip() == "":
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("--extra 必须是 JSON 对象")
    return data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="按约定 B 合并 state/last_run.json")
    parser.add_argument("--file", default="state/last_run.json", help="last_run.json 路径")
    parser.add_argument("--migrate", action="store_true", help="只收拢旧字段，不记一次新运行")
    parser.add_argument("--task", help="任务名，例如 intraday_news、close、premarket")
    parser.add_argument("--status", help="该任务最近一次尝试的结果，例如 ok、failed、ok_partial_edgar")
    parser.add_argument("--at", help="本次尝试的 UTC 时间，ISO8601，必须带时区")
    parser.add_argument("--missing", action="append", default=[], help="缺失项，可重复")
    parser.add_argument("--extra", help="要合并进顶层的 JSON 对象，不能带 status/missing/tasks")
    parser.add_argument("--dry-run", action="store_true", help="只打印结果，不写文件")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    path = Path(args.file)
    try:
        data = load_file(path)
        if args.migrate:
            if args.task or args.status or args.at or args.missing or args.extra:
                raise ValueError("--migrate 不和 --task/--status/--at/--missing/--extra 一起用")
            updated = migrate(data)
        else:
            if not args.task or not args.status or not args.at:
                raise ValueError("写入需要 --task、--status、--at")
            updated = apply_update(
                data,
                args.task,
                args.status,
                args.at,
                args.missing,
                parse_extra(args.extra),
            )
    except (ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.dry_run:
        print(json.dumps(updated, ensure_ascii=False, indent=2))
        return 0
    save_file(path, updated)
    task_view = updated.get("tasks", {})
    if args.migrate:
        summary = {name: entry.get("status") for name, entry in task_view.items() if isinstance(entry, dict)}
        print(json.dumps({"migrated": summary}, ensure_ascii=False))
    else:
        print(json.dumps(task_view.get(args.task), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
