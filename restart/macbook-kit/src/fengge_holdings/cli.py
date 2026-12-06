"""独立进程入口：拉 Flex 持仓报表（没配就读手动录入），写 data/holdings/snapshot.json。

用法（在 ~/ai-stock 下）：.venv/bin/python scripts/run_holdings.py [--manual-only]
凭证：环境变量 FENGGE_FLEX_TOKEN / FENGGE_FLEX_QUERY_ID，或 secrets/flex.json（权限必须 600）：
  {"token": "", "query_id": ""}   ← 现在先空着
"""

from __future__ import annotations

import argparse
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fengge_holdings.flex import FlexClient, FlexError, parse_open_positions
from fengge_holdings.manual import ensure_template, load_manual
from fengge_holdings.snapshot import build_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parents[2]
HOLDINGS_DIR = ROOT / "data" / "holdings"
SNAPSHOT = HOLDINGS_DIR / "snapshot.json"
MANUAL = HOLDINGS_DIR / "manual_holdings.csv"
SECRETS = ROOT / "secrets" / "flex.json"


def load_flex_credentials(path: Path = SECRETS, env=None) -> tuple[str, str] | None:
    env = os.environ if env is None else env
    token, qid = (env.get("FENGGE_FLEX_TOKEN") or "").strip(), (env.get("FENGGE_FLEX_QUERY_ID") or "").strip()
    if token and qid:
        return token, qid
    if not path.exists():
        return None
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise PermissionError(f"{path} 权限必须是 600")
    data = json.loads(path.read_text(encoding="utf-8") or "{}")
    token, qid = str(data.get("token") or "").strip(), str(data.get("query_id") or "").strip()
    return (token, qid) if token and qid else None


def run(*, root: Path = ROOT, manual_only: bool = False, transport=None, sleep=None, env=None) -> dict:
    holdings_dir = root / "data" / "holdings"
    snapshot_path = holdings_dir / "snapshot.json"
    manual_path = holdings_dir / "manual_holdings.csv"
    ensure_template(manual_path)
    notes: list[str] = []
    creds = None
    if not manual_only:
        try:
            creds = load_flex_credentials(root / "secrets" / "flex.json", env=env)
        except PermissionError as exc:
            notes.append(str(exc))
    if creds:
        try:
            kwargs = {"transport": transport}
            if sleep is not None:
                kwargs["sleep"] = sleep
            xml_text = FlexClient(creds[0], creds[1], **kwargs).fetch_positions_xml()
            positions, as_of = parse_open_positions(xml_text)
            snap = build_snapshot(positions, "flex", as_of, notes + ["来自 IBKR Flex 报表（前一交易日收盘）"])
            write_snapshot(snapshot_path, snap)
            return snap
        except (FlexError, Exception) as exc:  # noqa: BLE001 - 失败就退回手动录入
            notes.append(f"Flex 拉取失败，改用手动录入：{exc}")
    elif not manual_only:
        notes.append("Flex token / query id 还没配置，使用手动录入")
    manual = load_manual(manual_path)
    if manual:
        mtime = datetime.fromtimestamp(manual_path.stat().st_mtime, tz=timezone.utc).astimezone(ZoneInfo("Asia/Hong_Kong"))
        snap = build_snapshot(manual, "manual", None, notes + [f"手动录入（文件更新于 {mtime:%Y-%m-%d %H:%M} 香港时间）"])
    else:
        snap = build_snapshot([], "none", None, notes + ["没有持仓数据：Flex 未配置，手动录入文件为空"])
    write_snapshot(snapshot_path, snap)
    return snap


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="只读：生成真实持仓快照")
    parser.add_argument("--manual-only", action="store_true")
    args = parser.parse_args(argv)
    snap = run(manual_only=args.manual_only)
    print(json.dumps({"source": snap["source"], "positions": len(snap["positions"]), "notes": snap["notes"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
