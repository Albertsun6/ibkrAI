"""裁判：只看引擎的成交流水，重算盈亏和成本，再把一买一卖配成一笔。不引用策略代码。"""

from collections import deque


def settle(spec, fills, engine_pnl):
    """fills: [(秒, 角色, 方向, 数量, 价格)]。毛利必须等于引擎账户变化（引擎每笔按分取整，容差每笔 1 美分）。"""
    gross, qty, cost, paired = 0.0, {"main": 0, "grid": 0}, 0.0, []
    open_ = {"main": deque(), "grid": deque()}
    for ts, tag, side, q, px in fills:
        k = "grid" if tag[0] == "G" else "main"
        slip = spec.slip_stop if tag == "S" else spec.slip_mkt if tag in ("X", "GF") else 0.0
        each = spec.fee + slip * spec.mult
        gross -= side * q * px * spec.mult
        qty[k] += side * q
        cost += q * each
        book = open_[k]
        while q and book and book[0][1] == -side:  # 先进先出
            lot = book[0]
            n = min(q, lot[2])
            net = (px - lot[3]) * lot[1] * n * spec.mult - n * (each + lot[4])
            paired.append(dict(grid=k == "grid", side=lot[1], qty=n, open_ts=lot[0], open=lot[3], close_ts=ts, close=px,
                               why=tag, net=net))  # fmt: skip
            lot[2] -= n
            q -= n
            if not lot[2]:
                book.popleft()
        if q:
            book.append([ts, side, q, px, each])
    assert qty == {"main": 0, "grid": 0}, qty
    assert abs(gross - engine_pnl) <= 0.05 + 0.01 * len(fills), f"裁判 {gross} 与引擎 {engine_pnl} 对不上"
    net = gross - cost
    assert abs(sum(t["net"] for t in paired) - net) < 0.01, "逐笔加起来和总数对不上"
    trades = []
    for t in paired:  # 同一价格一分钟内分几次成交的合成一笔
        same = next((x for x in trades if all(x[k] == t[k] for k in ("grid", "side", "open", "close", "why"))
                     and t["open_ts"] - x["open_ts"] < 60 and t["close_ts"] - x["close_ts"] < 60), None)  # fmt: skip
        if same:
            same["qty"] += t["qty"]
            same["net"] += t["net"]
        else:
            trades.append(t)
    return dict(gross=gross, net=net, cost=cost, trades=trades)
