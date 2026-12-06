#!/usr/bin/env python3
"""launchd 每 15 分钟：自检 IB Gateway、定时任务、网页进程、磁盘等，异常推送。"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fengge.config import ConfigStore  # noqa: E402
from fengge.db import init_db  # noqa: E402
from fengge.healthcheck import report, run_checks  # noqa: E402
from fengge.notify import build_notifier  # noqa: E402


def main() -> int:
    store = ConfigStore()
    cfg = store.current()
    init_db(cfg.sqlite_path)
    res = run_checks(cfg)
    outcome = report(cfg, res, build_notifier(cfg))
    print({"healthy": res.healthy, "problems": res.problems, "push": outcome})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
