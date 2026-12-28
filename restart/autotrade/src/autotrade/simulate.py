"""事后模拟一条计划：python -m autotrade.simulate 输入.json 输出.json

输入是计划和这段时间的真实行情，由合天取好；这里不联网。先高后低、先低后高各跑一遍，取净盈亏较差的一遍。
"""

import json
import sys

import numpy as np

from autotrade.referee import settle
from autotrade.runner import Market
from autotrade.signals import per_minute
from autotrade.spec import Plan, Session, lots, spec_for

FULL = 0.9  # 行情至少要有九成


def simulate(spec, sess, plan, version):
    sig = per_minute(sess) if version > 1 else {}
    runs = []
    for path in ("HL", "LH"):
        info, fills, pnl = Market(spec, sess, path).run(plan, sig, version)
        runs.append({**settle(spec, fills, pnl), "info": info})
    return min(runs, key=lambda r: r["net"])


def run_job(job):
    p, step = job["plan"], job["step"]
    start, end = p["start_ts"], p["end_ts"]
    bars = np.array([b[:6] for b in job["bars"] if start <= b[0] < end], float).reshape(-1, 6)
    mins = np.array(job["minutes"], float).reshape(-1, 7)
    pre, mins = mins[mins[:, 0] < start], mins[(mins[:, 0] >= start) & (mins[:, 0] < end)]
    have = min(len(bars) * step, len(mins) * 60) / (end - start)
    if have < FULL:
        return {"skipped": True, "note": f"这段时间的行情只有 {have:.0%}，不模拟"}
    out = {"low": float(bars[:, 3].min()), "high": float(bars[:, 2].max())}
    out["points"] = [round(float(c), 2) for c in bars[:: max(1, len(bars) // 150), 4]] + [round(float(bars[-1, 4]), 2)]  # 页面画走势用
    edge, cell = lots(p["strategy"], p["shares"])
    plan = Plan(p["day"], p["low"], p["high"], p["dev"], p["dev"], p["stop_low"], p["stop_high"], edge, cell)
    r = simulate(spec_for(p["symbol"], p["low"], p["dev"]), Session(start, end, step, bars, pre, mins), plan, int(p["strategy"]))
    out["strategies"] = {p["strategy"]: {k: round(r[k], 2) for k in ("net", "gross", "cost")}}
    out["trades"] = [{**t, "net": round(t["net"], 2), "open": round(t["open"], 2), "close": round(t["close"], 2)} for t in r["trades"]]
    return out


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        job = json.load(f)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(run_job(job), f)


if __name__ == "__main__":
    main()
