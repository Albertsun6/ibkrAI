"""一开始就成交、又碰上停盘前平仓时的几种意外。价格、日期全是编的，看的都是假盈透那边真实的单和持仓。"""

import json
from types import SimpleNamespace as NS

import pytest
from fakeib import T0, Rig, plan
from test_app import world  # noqa: F401
from test_before_stop import END, STOP, entries, ready

from papertrader import guard
from papertrader.runner import Order, Runner
from papertrader.store import Store

PID = "p" * 32


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def partly(rig, price, cap=40):
    """开始就越过的几档，各只成交一部分。"""
    rig.ib.instant, rig.ib.cap = True, cap
    rig.go(price)
    side = 1 if price < 102 else -1
    assert rig.ib.pos and all(pos == cap * side and have == cap for pos, have in rig.by_book().values())
    return side


# ---------- 部分成交：单独的止损和整串带的止损不能并存 ----------
@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.parametrize("later", [0, 10, 30])
@pytest.mark.parametrize(("price", "stop"), [(100.0, 97.9), (100.3, 97.9), (103.7, 106.1), (104.0, 106.1)])
def test_gap_to_the_stop_after_a_partial_fill_never_reverses(rig, price, stop, later, offline):
    """只成交一部分，价格一下跳到止损：剩下的和止损一起成交，程序还没来得及动，也不能平成反方向。"""
    side = partly(rig, price)
    rig.wait(later, price)
    if offline:
        rig.drop()
    rig.ib.cap = 10**9
    for _ in range(4):  # 这几笔之间程序一句话都没说上
        rig.ib.trade(stop)
        assert rig.ib.pos * side >= 0, rig.ib.pos
    if offline:
        rig.connect()
    rig.gw.pump(0)
    rig.wait(30, stop)
    assert rig.ib.pos == 0 == rig.r.net


@pytest.mark.parametrize("cap", [1, 7, 40, 99])
@pytest.mark.parametrize("price", [100.3, 103.9])
def test_the_rest_keeps_waiting_and_fills_up(rig, price, cap):
    """撤掉重挂的剩余部分照样等着成交，加起来正好是原来的股数。"""
    side = partly(rig, price, cap)
    n = len(rig.by_book())
    rig.wait(30, price)
    rig.ib.cap = 10**9
    rig.wait(30, price)
    assert rig.by_book() == {k: (100 * side, 100) for k in rig.by_book()} and len(rig.by_book()) == n
    assert not rig.live("solo") and not rig.r.holds and len(rig.live("entry")) == 6 - n


def test_a_slow_drip_is_not_an_order_storm(rig, monkeypatch):
    """一股一股地成交，也不会把一分钟的次数用光；后来到手的并进原来那组，挂单不会越堆越多。"""
    monkeypatch.setattr(guard, "time", NS(monotonic=lambda: rig.ib.now))
    partly(rig, 100.0, 1)
    most = 0
    for _ in range(60):
        rig.wait(5, 100.0)
        most = max(most, sum(x.state == "live" and x.side < 0 for x in rig.ib.book.values()))
        assert rig.covered() == rig.ib.pos
    assert not rig.r.holds and rig.r.state == "运行" and rig.ib.pos == rig.r.net > 3 and most <= 21


@pytest.mark.parametrize("bad", [("stop",), ("take", "stop", "clock")])
def test_refused_growth_still_leaves_every_share_covered(rig, bad):
    """并进原来那组时改单被拒：差的几股马上另有止损护着，也不反复重试。"""
    partly(rig, 100.3, 40)
    rig.wait(5, 100.3)
    place = rig.ib._place

    def refuse(m):
        if m.orderId in rig.ib.book and m.order.orderRef.endswith(bad):
            return rig.ib.say("error", m.orderId, 0, 201, "no", "")
        place(m)

    rig.ib._place = refuse
    while rig.ib.pos == 40:
        rig.wait(5, 100.3)
    n = len(rig.ib.sent)
    for _ in range(8):
        assert rig.covered() == rig.ib.pos == 80
        rig.wait(5, 100.3)
    assert "改单被拒" in rig.r.holds["trouble"] and len(rig.ib.sent) - n <= 3


# ---------- 到点平仓 ----------
def test_a_rejected_take_does_not_hold_back_the_close(tmp_path):
    _, rig = ready(tmp_path)
    rig.go()
    rig.bar(100.4)
    while rig.ts < END - 5:
        rig.bar(101.0)
    rig.ib.now = float(END - 1)
    rig.ib.reject["take"] = (201, "no")
    rig.ib.kill(next(x for x in rig.live("take") if x.side < 0 and rig.ib.book[x.parent].state == "filled"))
    rig.gw.pump(0)
    rig.settle()
    assert "止盈单被拒" in rig.r.holds["trouble"] and rig.covered() == 100
    rig.ib.now = float(END)
    rig.settle()
    assert rig.live("close")  # 到点马上发，不用等拒单后的那 5 秒
    rig.ib.trade(101.0)
    assert rig.ib.pos == 0


def test_a_late_position_report_does_not_stop_the_close(tmp_path):
    """成交回报到了，持仓回报一直不来：按自己的成交平，不能当成盈透那边没有。"""
    _, rig = ready(tmp_path, before=50)
    rig.ib.instant = rig.ib.lag_pos = True
    rig.go(100.1)
    assert rig.ib.pos == 200 and rig.t.held.get(77, 0) == 0
    while rig.ts < STOP:
        rig.bar(100.1)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


def test_closed_elsewhere_is_still_not_closed_again(tmp_path):
    """在别处平掉的，盈透会报 0：不能照自己的账再平一遍。"""
    _, rig = ready(tmp_path)
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    rig.ib.pos = 0
    rig.ib.positions()
    while rig.ts < STOP - 5:
        rig.bar(101.0)
        assert rig.ib.pos == 0
    assert not rig.live("close")


@pytest.mark.parametrize(("lead", "waits"), [(30, 10), (12, 6), (10, 5)])
def test_waiting_for_the_broker_leaves_half_the_time(lead, waits):
    from ibkr_engine.grid.auto_trade import next_stop

    stop = next_stop("MNQ", T0)
    p = plan(symbol="MNQ", end_ts=stop - lead)
    r = Runner(p, 77, "FUT", 0.25, state="运行", pos={"b0": 3})
    o = Order(1, p["plan_id"], "clock", "b0", -1, 3, 0.0, "x", 77, after=stop - lead, state="live")
    at = [s for s in range(1, 15) if r._clocks_at_work(NS(ready=True, now=lambda s=s: stop - lead + float(s), orders={1: o}))]
    assert at == list(range(1, waits))


def test_a_late_start_counts_the_time_really_left(tmp_path):
    """晚了一分钟才开始，离截止只剩十来秒：格子不再开。"""
    _, rig = ready(tmp_path, before=110, strategy="2", shares=600)
    for k in range(60):
        rig.t.feeds["ABCD"].minutes.append([rig.start - 60 * (61 - k), 102, 102, 102, 102, 9000, 102.0])
    rig.t.synced = False
    rig.go()
    while rig.ts < END - 15:
        rig.bar(102.0)
    rig.t.synced = True
    while rig.ts < END:
        rig.bar(102.0)
    assert rig.r.rules is not None and rig.r.rules.st["boxes"] == 0
    assert entries(rig) == 6


# ---------- 退订再订 ----------
def test_nothing_old_is_left_for_the_next_plan(world):  # noqa: F811
    from test_app import put

    conn, rig, _, turn = world
    put(conn)
    turn()
    f = rig.t.feeds["ABCD"]
    f.bid, f.ask, f.price, f.trades = 101.0, 101.1, 101.0, [101.0]
    turn()
    assert f.bid == 101.0  # 还在做，不清
    rig.t.runners[PID].state = "已结束"
    turn()
    assert (f.bid, f.ask, f.price, f.trades) == (0, 0, 0, [])


def test_answers_to_an_old_request_are_ignored(rig):
    c = rig.gw.client
    c.reqMktData = c.reqRealTimeBars = c.reqHistoricalData = c.cancelMktData = c.cancelRealTimeBars = lambda *a: None
    f = rig.t.feeds["ABCD"]
    rig.gw.watch("ABCD", 77, "STK")
    old = rig.gw.watching["ABCD"]
    rig.gw.unwatch("ABCD")
    rig.gw.watch("ABCD", 77, "STK")
    new = rig.gw.watching["ABCD"]
    row = lambda c: [T0 - 180, c, c, c, c, 1, c]  # noqa: E731
    rig.gw.rows = {new[2]: [row(102.0)], old[2]: [row(90.0)]}
    rig.gw._minutes(new[2])
    rig.gw._minutes(old[2])
    rig.gw._tick(old[0], "bid", 90.0)
    rig.gw._error(old[2], 162, "cancelled")
    assert [m[4] for m in f.minutes] == [102.0] and f.bid == 0 and not f.error


# ---------- 改计划 ----------
@pytest.mark.parametrize("change", [{"end_ts": T0 + 3600}, {"stop_low": 97.0}, {"stop_low": 97.0, "end_ts": T0 + 3600}])
def test_any_edit_makes_passed_levels_wait(rig, change):
    """买入 100.4 只成交了 40 股，现价还在 100.3：只改截止、止损，剩下 60 股也要等价格回来。"""
    partly(rig, 100.3)
    keep = {k: rig.r.plan[k] for k in ("low", "high", "dev", "stop_low", "stop_high", "shares", "end_ts")}
    assert rig.t.command(PID, "edit", token=json.dumps({**keep, **change})) == ""
    rig.ib.cap = 10**9
    rig.wait(60, 100.3)
    assert rig.ib.pos == 40 == rig.covered() and len(rig.live("entry")) == 5
    rig.wait(10, 100.6)
    assert (100.4, 60) in [(x.price, x.qty) for x in rig.live("entry")]
    rig.wait(10, 100.3)
    assert rig.ib.pos == 100 == rig.covered()
