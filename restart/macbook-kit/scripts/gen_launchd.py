#!/usr/bin/env python3
"""生成 launchd plist（绝对路径，全部在 ~/ai-stock 下）。

用法：python3 scripts/gen_launchd.py [--root /Users/operator/ai-stock] [--out launchd]
仓库里的 launchd/*.plist 就是用默认参数生成的；改了这里要重新生成并跑 tests/test_launchd.py。

定时简报的香港时间（夏令时）：07:30、16:00、20:00、数据日 20:40、22:00。
每个任务同时写了冬令时（美国 11 月 1 日后）晚一小时的时间点；scripts/run_scheduled.py 按美东时间判断，
冬夏各自只会有一个时间点真正执行，另一个会被判为 not_due / already_ran 跳过。
"""

from __future__ import annotations

import argparse
import plistlib
from pathlib import Path

DEFAULT_ROOT = "/Users/operator/ai-stock"
DEFAULT_HOME = "/Users/operator"

CALENDAR_JOBS = {
    "overnight": [(7, 30), (8, 30)],
    "preopen": [(16, 0), (17, 0)],
    "premarket": [(20, 0), (21, 0)],
    "macro": [(20, 40), (21, 40)],
    "postopen": [(22, 0), (23, 0)],
}


def base(label: str, root: str, home: str, args: list[str], log: str) -> dict:
    return {
        "Label": label,
        "ProgramArguments": args,
        "WorkingDirectory": root,
        "EnvironmentVariables": {
            "PATH": f"{home}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "PYTHONPATH": f"{root}/src",
            "PYTHONUNBUFFERED": "1",
            "LANG": "en_US.UTF-8",
        },
        "StandardOutPath": f"{root}/data/logs/{log}.out.log",
        "StandardErrorPath": f"{root}/data/logs/{log}.err.log",
    }


def build(root: str = DEFAULT_ROOT, home: str = DEFAULT_HOME) -> dict[str, dict]:
    py = f"{root}/.venv/bin/python"
    out: dict[str, dict] = {}
    for job, times in CALENDAR_JOBS.items():
        d = base(f"com.fengge.{job}", root, home, [py, f"{root}/scripts/run_scheduled.py", job], job)
        d["StartCalendarInterval"] = [{"Hour": h, "Minute": m} for h, m in times]
        out[job] = d
    inc = base("com.fengge.increment", root, home, [py, f"{root}/scripts/run_scheduled.py", "increment"], "increment")
    inc["StartInterval"] = 1800
    out["increment"] = inc
    chk = base("com.fengge.selfcheck", root, home, [py, f"{root}/scripts/run_selfcheck.py"], "selfcheck")
    chk["StartInterval"] = 900
    chk["RunAtLoad"] = True
    out["selfcheck"] = chk
    hold = base("com.fengge.holdings", root, home, [py, f"{root}/scripts/run_holdings.py"], "holdings")
    hold["StartCalendarInterval"] = [{"Hour": 6, "Minute": 45}, {"Hour": 15, "Minute": 30}]
    hold["RunAtLoad"] = True
    out["holdings"] = hold
    web = base("com.fengge.web", root, home, [py, f"{root}/scripts/run_web.py"], "web")
    web["RunAtLoad"] = True
    web["KeepAlive"] = True
    out["web"] = web
    tg = base("com.fengge.telegram", root, home, [py, f"{root}/scripts/run_telegram_bot.py"], "telegram")
    tg["RunAtLoad"] = True
    tg["KeepAlive"] = True
    tg["ThrottleInterval"] = 30
    out["telegram"] = tg
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--home", default=DEFAULT_HOME)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "launchd"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for job, d in build(a.root, a.home).items():
        path = out / f"{d['Label']}.plist"
        with path.open("wb") as fh:
            plistlib.dump(d, fh, sort_keys=False)
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
