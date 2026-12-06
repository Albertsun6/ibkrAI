#!/usr/bin/env python3
"""launchd entry: compute from US Eastern time, then run the named job if due."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fengge.config import ConfigStore
from fengge.db import init_db
from fengge.pipeline import dispatch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", help="overnight|preopen|premarket|macro|postopen|increment")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    store = ConfigStore()
    init_db(store.current().sqlite_path)
    result = dispatch(store, args.job, force=args.force, automated=True)
    print(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
