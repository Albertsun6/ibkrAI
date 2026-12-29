"""盈亏：只看成交流水。先进先出，一买一卖配成一笔；一张单分几次成交的合成一笔，价格取平均。
所有笔加起来等于总盈亏。"""

from __future__ import annotations

from collections import deque
from typing import Any


def _blend(p: float, n: int, q: float, m: int) -> float:
    return p if p == q else (p * n + q * m) / (n + m)


def summary(fills: list[Any], last: float, mult: int, plan: dict[str, Any]) -> dict[str, Any]:
    lots: deque[list[Any]] = deque()  # [时间, 方向, 数量, 价格, 每股费用, 网格, 单号]
    trades: list[dict[str, Any]] = []
    for f in sorted(fills, key=lambda x: x.ts):
        q, each = f.qty, f.fee / f.qty
        while q and lots and lots[0][1] == -f.side:
            a = lots[0]
            n = min(q, a[2])
            net = (f.price - a[3]) * a[1] * n * mult - n * (each + a[4])
            both = (a[6], f.oid) if a[6] and f.oid else None
            same = next((t for t in trades if (t["both"] == both if both and t["both"] else t["open_ts"] == a[0] and t["open"] == a[3]
                         and t["close"] == f.price and t["why"] == f.kind and abs(t["close_ts"] - f.ts) < 60)), None)  # fmt: skip
            if same:
                same["open"], same["close"] = _blend(same["open"], same["qty"], a[3], n), _blend(same["close"], same["qty"], f.price, n)
                same["close_ts"] = f.ts
                same["qty"] += n
                same["net"] += net
            else:
                trades.append(dict(side=a[1], qty=n, open_ts=a[0], open=a[3], close_ts=f.ts, close=f.price, why=f.kind, grid=a[5], net=net, both=both))
            a[2] -= n
            q -= n
            if not a[2]:
                lots.popleft()
        if q:
            tail = lots[-1] if lots else None
            if tail and tail[1] == f.side and (tail[6] == f.oid if tail[6] and f.oid else tail[3] == f.price and f.ts - tail[0] < 60):
                tail[3] = _blend(tail[3], tail[2], f.price, q)
                tail[4] = (tail[4] * tail[2] + each * q) / (tail[2] + q)
                tail[2] += q
            else:
                lots.append([f.ts, f.side, q, f.price, each, f.grid, f.oid])
    pos = sum(a[1] * a[2] for a in lots)
    avg = sum(a[2] * a[3] for a in lots) / abs(pos) if pos else 0.0
    paid = sum(a[2] * a[4] for a in lots)
    floating = (last - avg) * pos * mult if pos and last else 0.0
    stop = plan["stop_low"] if pos > 0 else plan["stop_high"]
    return {
        "avg": round(avg, 4), "count": len(fills),
        "realized": round(sum(t["net"] for t in trades) - paid, 2), "floating": round(floating, 2),
        "at_stop": round((stop - avg) * pos * mult, 2) if pos else 0.0,
        "trades": [{k: round(v, 4) if k in ("open", "close") else round(v, 2) if k == "net" else v for k, v in t.items() if k != "both"} for t in trades],
        "lots": [{"side": a[1], "qty": a[2], "open_ts": a[0], "open": round(a[3], 4), "grid": a[5],
                  "net": round((last - a[3]) * a[1] * a[2] * mult, 2) if last else 0.0} for a in lots],
    }  # fmt: skip
