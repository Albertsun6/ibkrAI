#!/usr/bin/env python3
"""只读持仓快照入口（独立进程）。不 import fengge，只 import fengge_holdings。"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fengge_holdings.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
