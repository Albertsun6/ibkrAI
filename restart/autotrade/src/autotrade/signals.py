"""每分钟的箱子和趋势信号。第 i 个结果只用前 i 根已经走完的 1 分钟线。每根线的列：ts o h l c v wap。"""


def find_box(m, look=30, need=15, tol=0.2, still=10):
    """返回 (底, 顶) 或 None。"""
    w = m[-look:]
    if len(w) < need:
        return None
    hs, ls = [r[2] for r in w], [r[3] for r in w]
    top, bot = max(hs), min(ls)
    h = top - bot
    if h <= 0:
        return None
    if max(hs[-still:]) >= top and max(hs[:-still]) < top:
        return None
    if min(ls[-still:]) <= bot and min(ls[:-still]) > bot:
        return None
    last, n = 0, {1: 0, -1: 0}
    for hi, lo in zip(hs, ls):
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
    d = [r[4] - v for r, v in zip(m[-look:], vwap[-look:])]
    return 1 if min(d) > 0 else -1 if max(d) < 0 else 0


def shallow(m, look=30):
    """回调浅：区间内最大回撤不到区间高度三分之一，且最近 3 根创新高 / 新低。"""
    if len(m) < look:
        return 0
    w = m[-look:]
    top, bot = max(r[2] for r in w), min(r[3] for r in w)
    h = top - bot
    if h <= 0:
        return 0
    up = down = w[0][4]
    fall = rise = 0.0           # 收盘价从高点最多回落、从低点最多反弹多少
    for r in w:
        up, down = max(up, r[4]), min(down, r[4])
        fall, rise = max(fall, up - r[4]), max(rise, r[4] - down)
    if max(r[2] for r in w[-3:]) >= top and 0 < fall < h / 3:
        return 1
    if min(r[3] for r in w[-3:]) <= bot and 0 < rise < h / 3:
        return -1
    return 0


def vwaps(m):
    """每根线走完时，从第一根算起的成交均价。没有成交量时用收盘价。"""
    pv = v = 0.0
    out = []
    for r in m:
        pv += r[6] * r[5]
        v += r[5]
        out.append(pv / v if v > 0 else r[4])
    return out


def at(m, vwap):
    """最后一根走完那一刻的 (箱子, 均价信号, 回调信号)。"""
    return find_box(m), vwap_side(m, vwap), shallow(m)


def per_minute(sess):
    """{分钟结束时刻: (箱子, 均价信号, 回调信号)}，含窗口开始那一刻。"""
    m = sess.pre.tolist() + sess.mins.tolist()
    vwap = vwaps(m)
    out = {int(m[i - 1][0]) + 60: at(m[max(0, i - 30) : i], vwap[max(0, i - 30) : i]) for i in range(max(1, len(sess.pre)), len(m) + 1)}
    if n := sum(r[0] + 60 <= sess.start for r in m):  # 不是整分钟开始的，用开始前已经走完的，和真下单一样
        out[sess.start] = at(m[max(0, n - 30) : n], vwap[max(0, n - 30) : n])
    return out
