#!/usr/bin/env python3
"""将 glossary.json 同步嵌入 desk-core.js 的 GLOSSARY 区块并校验一致性。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

GLOSSARY_START = "/* GLOSSARY:START */"
GLOSSARY_END = "/* GLOSSARY:END */"
BLOCK_RE = re.compile(
    re.escape(GLOSSARY_START) + r"[\s\S]*?" + re.escape(GLOSSARY_END),
    re.MULTILINE,
)


def _render_block(repo_root: Path) -> str:
    src_dir = repo_root / "restart" / "engine" / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from ibkr_engine.glossary import export_frontend_payload, validate_account_cards_alignment

    mismatches = validate_account_cards_alignment()
    if mismatches:
        raise ValueError("account_cards 与 glossary.json 不一致: " + "; ".join(mismatches))
    payload = export_frontend_payload()
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{GLOSSARY_START}\n  var GLOSSARY_DATA = {encoded};\n  {GLOSSARY_END}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同步或校验前端 SSOT 名词字典。")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="将名词字典写回 desk-core.js")
    mode.add_argument("--check", action="store_true", help="校验 desk-core.js 是否与 glossary.json 一致")
    parser.add_argument("--root", default="", help="仓库根目录（默认自动定位）")
    args = parser.parse_args(argv)

    repo_root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    desk_core_path = repo_root / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static" / "desk-core.js"
    if not desk_core_path.is_file():
        print(f"missing target file: {desk_core_path}", file=sys.stderr)
        return 1

    text = desk_core_path.read_text(encoding="utf-8")
    match = BLOCK_RE.search(text)
    if not match:
        print(f"missing {GLOSSARY_START} ... {GLOSSARY_END} markers in {desk_core_path}", file=sys.stderr)
        return 1

    try:
        expected = _render_block(repo_root)
    except Exception as exc:
        print(f"glossary validation failed: {exc}", file=sys.stderr)
        return 1

    current = match.group(0)
    if args.check:
        if current != expected:
            print(
                "desk-core.js GLOSSARY block is out of sync with glossary.json; run: python3 scripts/sync_glossary.py --write",
                file=sys.stderr,
            )
            return 1
        return 0

    if current != expected:
        updated = text[: match.start()] + expected + text[match.end() :]
        desk_core_path.write_text(updated, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
