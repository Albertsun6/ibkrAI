"""平仓途中（2027-01-01 复评）：都用假盈透那边真实的持仓、挂单、发单来判。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from fakeib import T0, Rig, plan
from test_close import LIST, Eye, bought, finished, flat, told
from test_close_more import Slow, hide, sent

from papertrader.store import Store


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def test_hung_clock_after_hours_still_gets_a_stop(tmp_path):
    """截止在盘后，到点单撤单没回音：盘后它不会成交，手里的股不能因此一直没止损。"""
    start = int(datetime(2026, 1, 6, 21, 30, tzinfo=UTC).timestamp())  # 美东 16:30
    rig = Rig(Store(tmp_path), plans=[plan(start_ts=start, end_ts=start + 600)], start=start)
    bought(rig)
    rig.ib.hang = {"clock"}
    flat(rig)
    eye = Eye(rig).go(30)
    assert rig.covered() == 100
    eye.go(900)
    assert rig.covered() == 100 and eye.worst <= 15, eye.worst


def reason_last(rig, kind):
    """拒单：先说单子没了（Inactive），后说原因。"""
    place = rig.ib._place

    def late(r):
        ref = r.order.orderRef
        if not ref.endswith(kind) or r.orderId in rig.ib.book:
            return place(r)
        q = D(r.order.totalQuantity)
        rig.ib.say("orderStatus", r.orderId, "Inactive", D(0), q, 0.0, 9000 + r.orderId, 0, 0.0, rig.t.venue.client_id, "", 0.0)
        rig.ib.say("error", r.orderId, 0, 201, "Order rejected - reason:x", "")

    rig.ib._place = late
    return lambda: setattr(rig.ib, "_place", place)


def test_refused_close_with_the_reason_last_waits_before_trying_again(rig):
    """平仓单被拒，「没了」先到、原因后到：也要隔几秒再发，不能几秒里把 20 次用光。"""
    bought(rig)
    ok = reason_last(rig, "close")
    flat(rig)
    eye = Eye(rig).go(10)
    n = sent(rig, "close")
    ok()  # 十秒后盈透又收单了
    eye.go(60)
    assert n <= 4, n
    finished(rig)


@pytest.mark.parametrize("wait", [2, 3])
def test_trickling_stop_of_a_limit_close_is_not_pulled(rig, wait):
    """限价平时跌穿止损，止损分几秒成交、持仓先到、核对要两三秒：不许把正在成交的止损撤掉。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(5)
    Slow(rig, held=wait)
    rig.ib.cap = 30
    say, fill = rig.ib.say, rig.ib.fill

    def mixed(x, q, p):
        late = []
        rig.ib.say = lambda n, *a: say(n, *a) if n == "position" else late.append((n, a))
        fill(x, q, p)
        rig.ib.say = say
        for n, a in late:
            say(n, *a)

    rig.ib.fill = mixed
    stop = rig.live("stop")[0]
    eye.go(4, 97.9)  # 不撤的话 4 秒就卖完了
    assert stop.state == "filled" and rig.ib.pos == 0, (stop.state, rig.ib.pos, eye.seen[-4:])


def test_limit_leg_gone_and_its_stop_cannot_be_pulled_is_told(rig):
    """限价那张没了，和它二选一的止损撤单没回音：一直平不掉要提醒。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(5)
    rig.ib.hang = {"stop"}
    rig.ib.kill(rig.live("close")[0])
    eye.go(120, 101.6)
    assert any("平仓卡住" in x for x in told(rig))


def test_old_stalls_do_not_make_closing_wait_a_minute(rig):
    """平时有过三次挂单没给全（都重连好了）：平仓时核对没回音，还是 10 秒就断开重来，不是等一分钟。"""
    bought(rig)
    drop, drops = rig.drop, []
    rig.drop = lambda: (drops.append(rig.ib.now), drop())
    for _ in range(3):
        was = len(drops)
        rig.ib.silent = {LIST}
        for _ in range(200):
            rig.ib.now += 1
            rig.settle()
            if len(drops) > was:
                break
        rig.ib.silent = set()
        rig.ts = int(rig.ib.now) // 5 * 5
        Eye(rig).go(30)
    drops.clear()
    rig.ib.silent = {LIST}
    flat(rig)
    at = rig.ib.now
    Eye(rig).go(70)
    assert drops and drops[0] - at <= 15, [x - at for x in drops]


def deaf_to(rig, oid):
    """只有这一张的撤单没回音，别的照常。"""
    cancel = rig.ib._cancel
    rig.ib._cancel = lambda i: None if i == oid else cancel(i)
    return lambda: setattr(rig.ib, "_cancel", cancel)


@pytest.mark.parametrize("part", [40, 90])
def test_one_hung_spare_stop_does_not_leave_the_rest_bare(rig, part):
    """撤进场单时它又成交了一部分，补了一张小止损；后来这张撤单没回音：其余的股要一直有止损，不能补了又撤。"""
    bought(rig)
    rig.ib.hang = {"entry"}
    flat(rig)
    eye = Eye(rig).go(1)
    entry = min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - 100.6))
    rig.ib.fill(entry, part, entry.price)
    rig.gw.pump(0)
    eye.go(4)
    solo = rig.live("solo")[0]
    assert solo.qty == part and rig.covered() == 100 + part
    answer = deaf_to(rig, solo.oid)
    rig.ib.hang = set()
    eye.go(6)
    was, bare = sent(rig, "solo"), 0
    for _ in range(60):
        eye.go(1)
        bare += rig.covered() < rig.ib.pos
    answer()
    eye.go(30)
    assert sent(rig, "solo") - was <= 2 and bare <= 3, (sent(rig, "solo") - was, bare)


def test_no_cancel_answered_and_a_partly_filled_entry_completes(rig):
    """所有撤单都没回音：进场单先成交一部分（补了止损）、又成交满（附带的止损也生效），两份止损不能一起卖。"""
    bought(rig)
    rig.ib.hang_cancel = True
    flat(rig)
    eye = Eye(rig).go(1)
    entry = min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - 100.6))
    rig.ib.fill(entry, 40, entry.price)
    rig.gw.pump(0)
    eye.go(5)
    rig.ib.fill(entry, 60, entry.price)
    rig.gw.pump(0)
    eye.go(30)
    assert rig.covered() <= rig.ib.pos == 200, (rig.covered(), rig.ib.pos)
    eye.go(3, 97.9)


@pytest.mark.parametrize("step", [0.3, 0.5])
def test_entry_fills_on_the_way_down_while_its_cancel_hangs(rig, step):
    """只有进场单的撤单没回音，成交薄（一秒 10 股），价格几秒跌到止损：补的止损卖过的股，附带的止损不能再卖一遍。"""
    bought(rig)
    rig.ib.hang = {"entry"}
    flat(rig)
    eye = Eye(rig).go(3)
    rig.ib.cap, p, over = 10, 100.5, 0
    for _ in range(40):
        p = max(97.9, p - step)
        try:
            eye.go(1, round(p, 2))
        except AssertionError:
            pytest.fail(f"反手 {rig.ib.pos}，之前止损比持仓多了 {over} 秒")
        over = over + 1 if rig.covered() > rig.ib.pos else 0


@pytest.mark.parametrize("dead_for", [0, 7, 40])
@pytest.mark.parametrize("slow", [0, 2, 3, 4, 6, 12])
def test_slow_cancels_do_not_keep_it_from_closing(rig, slow, dead_for):
    """撤单都要 slow 秒才处理，头一张补的止损再多哑一阵：不能补了撤、撤了补，一直平不掉。"""
    bought(rig)
    entry = min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - 100.6))
    s = Slow(rig, cancel=3)
    flat(rig)
    eye = Eye(rig).go(1)
    rig.ib.fill(entry, 40, entry.price)
    rig.gw.pump(0)
    while not rig.live("solo"):
        eye.go(1)
    s.wait = {"cancel": slow}
    dead, cancel, until = rig.live("solo")[0].oid, rig.ib._cancel, rig.ib.now + dead_for
    rig.ib._cancel = lambda i: None if i == dead and rig.ib.now < until else cancel(i)
    for _ in range(dead_for + 60):
        eye.go(1)
        if rig.ib.pos == 0:
            break
    assert rig.ib.pos == 0 and eye.worst <= 4 and sent(rig, "solo") <= 5, (rig.ib.pos, eye.worst, sent(rig, "solo"))


def test_cancel_lost_in_a_drop_is_sent_again(rig):
    """平时撤多出来的单独止损时正好断线，撤单丢了：重连后要再撤，不能两份止损一直都在。"""
    bought(rig)
    t, o = rig.t, None
    entry = min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - 100.6))
    rig.ib.hang = {"solo"}
    eye = Eye(rig)
    rig.ib.fill(entry, 30, entry.price)  # 进场单成交一部分：先补一张单独的，撤了进场单再另配一组
    rig.gw.pump(0)
    for _ in range(20):
        eye.go(1)
        o = next((x for x in t.orders.values() if x.kind == "solo" and x.ending and x.state == "live"), None)
        if o:
            break
    assert o, "没碰到要撤的单独止损"
    rig.ib.hang = set()
    rig.drop()
    rig.ib.now += 5
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    eye.go(15)
    assert rig.covered() == rig.ib.pos == 130, (rig.covered(), rig.ib.pos)


def near(rig, here=100.6):
    return min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - here))


@pytest.mark.parametrize("hang", [True, False])
def test_entry_filled_before_its_details_keeps_the_good_stop(rig, hang):
    """平仓时一张进场单刚好成交满，明细一直没来：手里原有 100 股的止损不许撤。"""
    bought(rig)
    e, say, bad = near(rig), rig.ib.say, f"e{len(rig.ib.execs) + 1:04d}.01.01"
    rig.ib.missed = {bad}
    rig.ib.say = lambda n, *a: None if n == "execDetails" and a[2].execId == bad else say(n, *a)
    if hang:
        rig.ib.hang = {"entry"}
        flat(rig)
        eye = Eye(rig).go(1)
        rig.ib.fill(e, 100, e.price)
        rig.gw.pump(0)
    else:
        cancel = rig.ib._cancel
        rig.ib._cancel = lambda i: (rig.ib.fill(e, 100, e.price) if i == e.oid and e.state == "live" else None, cancel(i))
        flat(rig)
        eye = Eye(rig)
    for _ in range(60):
        eye.go(1)
        assert rig.covered() >= 100


def test_shares_bought_by_hand_do_not_pull_the_good_stop(rig):
    """自己又买了 100 股再点平仓，进场单撤单没回音：程序那 100 股的止损不许撤。"""
    bought(rig)
    rig.ib.pos += 100
    rig.ib.positions()
    rig.gw.pump(0)
    rig.ib.hang = {"entry"}
    flat(rig)
    eye = Eye(rig)
    for _ in range(60):
        eye.go(1)
        assert rig.covered() >= 100


def test_close_without_an_answer_waits_longer_each_time(rig):
    """平仓单每次都没回音：越隔越久再发，不能把 20 次很快用光。"""
    bought(rig)
    rig.ib.lose = {"close"}
    flat(rig)
    eye = Eye(rig).go(240)
    rig.ib.lose = set()
    eye.go(120)
    assert rig.ib.pos == 0, (sent(rig, "close"), told(rig)[-1:])


@pytest.mark.parametrize("place, cancel", [(3, 0), (3, 1), (3, 2), (4, 2)])
def test_receipts_slower_than_cancels_still_closes(rig, place, cancel):
    """收单的回话比撤单慢：补的止损撤起来有快有慢，也要平得掉，不能一直补了撤、撤了补。"""
    bought(rig)
    e = near(rig)
    rig.ib.hang = {"entry"}
    flat(rig)
    eye = Eye(rig).go(1)
    rig.ib.fill(e, 40, e.price)
    rig.gw.pump(0)
    Slow(rig, place=place, cancel=cancel)
    eye.go(3)
    rig.ib.fill(e, 30, e.price)
    rig.gw.pump(0)
    rig.ib.hang = set()
    eye.go(120)
    assert rig.ib.pos == 0, (rig.ib.pos, sent(rig, "solo"), told(rig)[-1:])
