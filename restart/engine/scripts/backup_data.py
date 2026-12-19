#!/usr/bin/env python3
"""合天 SQLite 在线热备、清单查看、完整性核验与隔离恢复演练 CLI。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from ibkr_engine.backup import (
    create_backup,
    list_backups,
    restore_backup,
    verify_restore_backup,
)


def _emit(payload: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if isinstance(payload, list):
        if not payload:
            print("（无备份快照）")
            return
        for item in payload:
            print(
                f"{item['snapshot_name']} | v{item['app_version']} ({item['git_sha'] or '-'}) "
                f"| tag={item['tag']} | files={item['file_count']} | {item['created_at']}"
            )
        return
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合天 SQLite 热备与隔离恢复演练工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create", help="创建 WAL 一致性在线热备快照")
    p_create.add_argument("--data-dir", required=True, type=Path)
    p_create.add_argument("--config-dir", type=Path, default=None)
    p_create.add_argument("--backup-root", type=Path, default=None)
    p_create.add_argument("--tag", default="manual")
    p_create.add_argument("--keep", type=int, default=14)
    p_create.add_argument("--keep-pre-upgrade", type=int, default=3)
    p_create.add_argument("--json", action="store_true")

    p_verify = sub.add_parser("verify", help="在隔离临时目录校验并模拟恢复指定快照")
    p_verify.add_argument("snapshot_dir", type=Path)
    p_verify.add_argument("--target-dir", type=Path, default=None)
    p_verify.add_argument("--json", action="store_true")

    p_list = sub.add_parser("list", help="列出备份目录下的全部有效快照")
    p_list.add_argument("--backup-root", required=True, type=Path)
    p_list.add_argument("--json", action="store_true")

    p_restore = sub.add_parser("restore", help="校验并将快照恢复到目标目录")
    p_restore.add_argument("snapshot_dir", type=Path)
    p_restore.add_argument("--target-data-dir", required=True, type=Path)
    p_restore.add_argument("--target-config-dir", type=Path, default=None)
    p_restore.add_argument("--force", action="store_true")
    p_restore.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "create":
            res = create_backup(
                args.data_dir,
                config_dir=args.config_dir,
                backup_root=args.backup_root,
                tag=args.tag,
                keep=args.keep,
                keep_pre_upgrade=args.keep_pre_upgrade,
            )
            _emit(res, as_json=args.json)
            return 0
        if args.cmd == "verify":
            res = verify_restore_backup(args.snapshot_dir, target_dir=args.target_dir)
            _emit(res, as_json=args.json)
            return 0 if res.get("ok") else 1
        if args.cmd == "list":
            res = list_backups(args.backup_root)
            _emit(res, as_json=args.json)
            return 0
        if args.cmd == "restore":
            res = restore_backup(
                args.snapshot_dir,
                args.target_data_dir,
                target_config_dir=args.target_config_dir,
                force=args.force,
            )
            _emit(res, as_json=args.json)
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
