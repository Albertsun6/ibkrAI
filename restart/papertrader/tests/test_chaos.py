"""随机乱来：部分成交、消息迟到、撤单卡住、拒单、断线、重启混在一起，看假盈透那边的真实持仓。"""

import math
import random

import pytest
from fakeib import T0, FakeIB, Rig, plan
from papertrader.live import Live
from papertrader.store import Store

from ibkr_engine.grid.auto_trade import mark


def wave(sec: float) -> float:
    return 0.6 * math.sin(sec / 720 * 2 * math.pi)


def chaos(path, seed: int, strategy: str, user: bool = False, live: bool = False) -> Rig:
    rnd, hand = random.Random(seed), random.Random(seed + 1000)
    flat_at = T0 + hand.randint(200, 1500)
    shares = 3000 if live else {"1": 300, "2": 600, "3": 600}[strategy]
    p = plan(strategy=strategy, shares=shares, end_ts=T0 + 1800)
    more = {"port": 4001, "venue": Live("U00000000", lambda: {p["plan_id"]: mark(p)})} if live else {}
    book = lambda: Store(path, "live" if live else "paper")  # noqa: E731
    rig = Rig(book(), FakeIB("U00000000", 4001) if live else None, plans=[p], **more)
    ib = rig.ib
    for k in range(60):
        c = 102 + wave(k * 60)
        rig.t.feeds["ABCD"].minutes.append([T0 - 60 * (61 - k), c, c + 0.05, c - 0.05, c, 9000, 102.0])
    px, down, wild = 102.0, 0, 0.0
    while rig.ts < T0 + 1800:
        if rig.ts >= T0:
            x = rnd.random()
            ib.cap = rnd.choice([1, 13, 60, 10**9, 10**9])
            ib.hang_cancel = x < 0.05
            ib.slow = not down and 0.05 <= x < 0.15
            ib.reject = {rnd.choice(["entry", "take", "stop", "solo", "close"]): (201, "no")} if 0.15 <= x < 0.18 else {}
            if not down and 0.18 <= x < 0.19:
                rig.drop()
                down = rnd.randint(1, 8)
            elif not down and 0.19 <= x < 0.2:  # 进程没了再起来
                ib.deliver()
                rig.drop()
                ts, minutes = rig.ts, rig.t.feeds["ABCD"].minutes
                rig = Rig(book(), ib, **more)
                rig.ts, ib.now = ts, float(ts)
                rig.t.on_minutes("ABCD", minutes)  # 真的连上后会重新下载
            elif down:
                down -= 1
                if not down:
                    rig.connect()
            if rig.r.running and "trouble" in rig.r.holds and rnd.random() < 0.1:
                rig.t.command(p["plan_id"], "resume")
        if user and rig.r.running and not down:  # 人在旁边乱点
            if hand.random() < 0.06:
                rig.t.command(p["plan_id"], hand.choice(["pause", "unpause", "resume", "resume"]), token="a")
            if hand.random() < 0.02 and rig.r.net:
                rig.t.command(p["plan_id"], "hold")
            if rig.ts >= flat_at:
                limit = round(px + hand.choice([-0.3, 0.3]), 2) if hand.random() < 0.3 else 0.0
                rig.t.command(p["plan_id"], "flat", limit)
        wild = wild * 0.98 + rnd.gauss(0, 0.05 if strategy != "1" and rig.ts < T0 + 1200 else 0.3)  # 前面来回震荡，后面乱走
        px = min(107.0, max(97.0, 102 + wave(rig.ts - T0) + wild))
        rig.bar(round(px, 2))
        if ib.late:
            ib.slow = False
            ib.deliver()
            rig.gw.pump(0)
        assert abs(ib.pos) <= shares, f"{seed} 仓位 {ib.pos}"
    if down:
        rig.connect()
    ib.cap, ib.hang_cancel, ib.reject, ib.slow = 10**9, False, {}, False
    rig.wait(120, round(px, 2))
    return rig


@pytest.mark.parametrize("strategy", ["1", "2", "3"])
@pytest.mark.parametrize("seed", range(12))
def test_ends_flat_whatever_happens(tmp_path, seed, strategy):
    rig = chaos(tmp_path, seed, strategy)
    assert rig.ib.pos == 0 == rig.r.net, (rig.r.state, rig.r.note, rig.r.holds)
    assert not [x for x in rig.ib.book.values() if x.state in ("live", "held")]
    assert rig.r.state == "已结束"
    assert sum(f.qty for f in rig.r.fills) == sum(e[3] for e in rig.ib.execs)


@pytest.mark.parametrize("strategy", ["1", "2", "3"])
@pytest.mark.parametrize("seed", range(12))
def test_ends_flat_whatever_the_user_clicks(tmp_path, seed, strategy):
    rig = chaos(tmp_path, seed, strategy, user=True)
    assert rig.ib.pos == 0 == rig.r.net, (rig.r.state, rig.r.note, rig.r.holds)
    assert not [x for x in rig.ib.book.values() if x.state in ("live", "held")]
    assert rig.r.state == "已结束"
    assert sum(f.qty for f in rig.r.fills) == sum(e[3] for e in rig.ib.execs)


@pytest.mark.parametrize("user", [False, True])
@pytest.mark.parametrize("seed", range(12))
def test_live_never_holds_more_than_confirmed_and_ends_flat(tmp_path, seed, user):
    """实盘那套核对下同样乱来：断线时单子留着，任何时候不超过确认过的股数，最后全空。"""
    rig = chaos(tmp_path, seed, "1", user, live=True)
    assert rig.ib.sent and rig.ib.pos == 0 == rig.r.net, (rig.r.state, rig.r.note, rig.r.holds)
    assert not [x for x in rig.ib.book.values() if x.state in ("live", "held")] and rig.r.state == "已结束"
