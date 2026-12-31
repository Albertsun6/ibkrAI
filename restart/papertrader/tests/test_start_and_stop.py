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
    """一股一股地成交，也不会把一分钟的次数用光；隔的时间每次翻倍，挂单不会越堆越多。"""
    monkeypatch.setattr(guard, "time", NS(monotonic=lambda: rig.ib.now))
    partly(rig, 100.0, 1)
    most = 0
    for _ in range(60):
        rig.wait(5, 100.0)
        most = max(most, sum(x.state == "live" and x.side < 0 for x in rig.ib.book.values()))
        assert rig.covered() == rig.ib.pos
    assert not rig.r.holds and rig.r.state == "运行" and rig.ib.pos == rig.r.net > 3 and most <= 48


def test_no_extra_stops_when_the_rest_fills_before_the_cancel(rig):
    """撤单还没到，剩下的已经成交：附带的止损按整张算，不再多补，也不会反手。"""
    rig.go()
    rig.wait(5, 102.0)
    rig.ib.hang_cancel, rig.ib.cap = True, 40
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.settle()
    assert rig.ib.pos == 40 == rig.covered()
    rig.ib.hang_cancel, rig.ib.cap = False, 10**9
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.settle()
    assert rig.ib.pos == 100 == rig.covered()
    rig.ib.trade(97.9)
    assert rig.ib.pos == 200  # 另外两档照常买进，手里这 100 股只平一次


@pytest.mark.parametrize("kind", ["E", "GE"])
def test_the_rest_does_not_go_back_in_after_a_stop(tmp_path, kind):
    """只成交一部分，剩下的还没重挂就打了止损：行情线断着、规则没来得及收回，也不能再进场。"""
    grid = kind == "GE"
    rig = Rig(Store(tmp_path), plans=[plan(strategy="2", shares=600)] if grid else None)
    if grid:
        rig.go()
        rig.wait(70, 102.0)
        price = max(x.price for x in rig.live("entry") if rig.t.orders[x.oid].book[0] == "g" and x.side > 0)
        rig.ib.cap = 1
        rig.bar(price)
        assert any(k[0] == "g" and v for k, v in rig.r.pos.items())
    else:
        partly(rig, 100.0)
    rig.ib.cap = 10**9
    was = set(rig.ib.book)
    rig.ib.trade(97.9)
    rig.gw.pump(0)
    rig.ib.now += 20  # 没有新的行情线，规则一步没走
    for f in rig.t.feeds.values():
        f.bar_at = rig.ib.now
    rig.settle()
    fresh = [x for x in rig.ib.book.values() if x.oid not in was and x.ref.endswith("entry") and x.side > 0 and rig.t.orders[x.oid].book[0] == ("g" if grid else "b")]
    assert not fresh


def test_the_rest_waits_for_every_fill_message(rig):
    """撤单确认先到、最后几笔成交明细迟到很久：数清楚之前不重挂，加起来不超过计划。"""
    partly(rig, 100.4)
    e = next(o for o in rig.t.orders.values() if o.kind == "entry" and o.filled)
    e.ib_filled = 60
    rig.wait(60, 100.4)
    assert sum(o.want == e.want for o in rig.t.orders.values() if o.kind == "entry") == 1


def test_attached_orders_gone_with_our_cancel_are_not_counted_as_lost(rig):
    partly(rig, 100.0)
    rig.r.lost = []
    e = next(o for o in rig.t.orders.values() if o.kind == "entry" and o.filled)
    for x in [x for x in rig.r.mine(rig.t) if x.parent == e.oid]:
        rig.r.on_dead(rig.t, x, "")
    assert e.ending and not rig.r.lost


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


@pytest.mark.parametrize(("held_at", "traded_at", "can"), [(50, 40, 0), (40, 50, 100)])
def test_newer_of_position_and_fill_wins(rig, held_at, traded_at, can):
    """比的是成交发生的时间，不是收到的时间：别处平掉的 0 先到、旧成交后到，照 0 算；持仓给全以后才成交的，信自己的账。"""
    rig.go()
    r = rig.r
    rig.ib.now = float(T0 + held_at)
    rig.t.on_position(77, 0)
    rig.t.on_positions()
    rig.ib.now = float(T0 + 60)
    e = next(o for o in rig.t.orders.values() if o.kind == "entry" and o.side > 0)
    rig.t.on_exec(e.oid, "z1.01.01", 1, 100, 100.4, float(T0 + traded_at))
    rig.t.off_since[r.plan["plan_id"]] = 0.0
    assert rig.t.closable(r, 100) == can


def test_two_fills_in_one_second_with_only_the_first_position(tmp_path):
    """同一秒成交两档，持仓只报到第一笔：分两次也要平干净，不反手。"""
    _, rig = ready(tmp_path, before=50)
    rig.ib.instant = True
    real, told = rig.ib.positions, []
    rig.ib.positions = lambda: told or (told.append(1), real())
    rig.go(100.1)
    assert rig.ib.pos == 200 and rig.t.held[77] == 100
    while rig.ts < STOP:
        rig.bar(100.1)
        assert rig.ib.pos >= 0
    assert rig.ib.pos == 0 == rig.r.net


def test_fill_right_after_the_reconnect_positions_is_never_silent(tmp_path):
    """重连时持仓刚给全、同一秒又成交，之后持仓一直不来：不敢平，但停盘提醒必须在。"""
    _, rig = ready(tmp_path, before=50)
    rig.go()
    rig.drop()
    end = rig.gw.positionEnd

    def then_fill():
        end()
        rig.gw.positionEnd, rig.ib.lag_pos = end, True
        rig.ib.fill(next(x for x in rig.live("entry") if x.price == 100.4), 100, 100.4)

    rig.gw.positionEnd = then_fill
    rig.connect()
    while rig.ts < STOP:
        rig.bar(101.0)
    assert rig.ib.pos == 100 and "请核对" in rig.t._left(rig.r)


@pytest.mark.parametrize("status_late", [False, True])
def test_a_fill_during_the_cancel_never_buys_too_much(rig, status_late):
    """撤单途中又成交 20 股，成交明细（甚至状态）晚 30 秒才到：总数不超过计划。"""
    rig.go()
    rig.ib.cap, rig.ib.hang_cancel = 40, True
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.settle()
    e = next(x for x in rig.live("entry") if x.filled)
    say, late = rig.ib.say, []
    slow = ("execDetails", "commissionAndFeesReport")
    rig.ib.say = lambda n, *a: late.append((n, a)) if n in slow or status_late and n == "orderStatus" and a[0] == e.oid else say(n, *a)
    rig.ib.fill(e, 20, 100.4)
    rig.ib.kill(e)
    rig.ib.hang_cancel, rig.ib.cap = False, 10**9
    rig.wait(30, 100.4)
    rig.ib.say = say
    for n, a in late:
        say(n, *a)
    rig.wait(60, 100.4)
    assert rig.by_book()["b0"][0] <= 100 and rig.ib.pos == rig.r.net == rig.covered()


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
