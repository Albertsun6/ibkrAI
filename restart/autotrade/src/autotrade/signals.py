"""每分钟的箱子和趋势信号。第 i 个结果只用前 i 根已经走完的 1 分钟线。"""
import numpy as np


def find_box(m, look=30, need=15, tol=0.2, still=10):
    """返回 (底, 顶) 或 None。m 的列：ts o h l c v wap。"""
    w = m[-look:]
    if len(w) < need:
        return None
    top, bot = w[:, 2].max(), w[:, 3].min()
    h = top - bot
    if h <= 0:
        return None
    if w[-still:, 2].max() >= top and w[:-still, 2].max() < top:
        return None
    if w[-still:, 3].min() <= bot and w[:-still, 3].min() > bot:
        return None
    last, n = 0, {1: 0, -1: 0}
    for hi, lo in zip(w[:, 2], w[:, 3]):
        t = 1 if hi >= top - tol * h else 0
        b = -1 if lo <= bot + tol * h else 0
        if t and b:
            continue            # 一根线同时碰两头，看不出先后，不算
        s = t or b
        if s and s != last:
            n[s] += 1
            last = s
    return (float(bot), float(top)) if n[1] >= 2 and n[-1] >= 2 else None


def vwap_side(m, vwap, look=30):
    """最近 30 根收盘都在当时均价同一侧：+1 / -1，否则 0。"""
    if len(m) < look:
        return 0
    d = m[-look:, 4] - vwap[-look:]
    return 1 if (d > 0).all() else -1 if (d < 0).all() else 0


def shallow(m, look=30):
    """回调浅：区间内最大回撤不到区间高度三分之一，且最近 3 根创新高 / 新低。"""
    if len(m) < look:
        return 0
    w = m[-look:]
    h = w[:, 2].max() - w[:, 3].min()
    if h <= 0:
        return 0
    c = w[:, 4]
    if w[-3:, 2].max() >= w[:, 2].max():
        if 0 < (np.maximum.accumulate(c) - c).max() < h / 3:
            return 1
    if w[-3:, 3].min() <= w[:, 3].min():
        if 0 < (c - np.minimum.accumulate(c)).max() < h / 3:
            return -1
    return 0


def per_minute(sess):
    """{分钟结束时刻: (箱子, 均价信号, 回调信号)}，含窗口开始那一刻。"""
    m = np.vstack([sess.pre, sess.mins])
    if not len(m):
        return {}
    pv, v = np.cumsum(m[:, 6] * m[:, 5]), np.cumsum(m[:, 5])
    vwap = np.where(v > 0, pv / np.maximum(v, 1e-9), m[:, 4])
    out = {}
    for i in range(max(1, len(sess.pre)), len(m) + 1):
        t = int(m[i - 1, 0]) + 60
        out[t] = (find_box(m[:i]), vwap_side(m[:i], vwap[:i]), shallow(m[:i]))
    return out
