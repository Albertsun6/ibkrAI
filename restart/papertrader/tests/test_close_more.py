"""平仓补牢第二批：五个角度评审指出来的（2027-01-01）。看的都是假盈透那边真实的持仓和挂单。"""

from __future__ import annotations

import json
import random

import pytest
from fakeib import T0, Rig, plan
from ibapi.message import OUT
from test_close import EXECS, HELD, LIST, PID, Eye, bought, finished, flat, holding, told

from papertrader.runner import EDITABLE
from papertrader.store import Store

CANCEL, PLACE = int(OUT.CANCEL_ORDER), int(OUT.PLACE_ORDER)
BUSY = (2102, "Unable to modify this order as it is still being processed.")


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


class Slow:
    """盈透收到请求以后隔几秒才处理；没回音时像 App 那样断开，5 秒后再连。wait：哪一种隔几秒，可以给函数。"""

    def __init__(self, rig, **wait):
        self.rig, self.wait, self.queue, self.back, self.drops = rig, wait, [], None, 0
        self.receive, self.trade = rig.ib.receive, rig.ib.trade
        rig.ib.receive, rig.ib.trade, rig.settle = self.late, self.due, self.settle

    def late(self, mid, body, proto):
        wait = self.wait.get({HELD: "held", EXECS: "execs", LIST: "list", CANCEL: "cancel", PLACE: "place"}.get(mid), 0)
        if wait := wait() if callable(wait) else wait:
            self.queue.append((self.rig.ib.now + wait, self.rig.gw.client, (mid, body, proto)))
        else:
            self.receive(mid, body, proto)

    def due(self, price):
        now = self.rig.ib.now
        ready, self.queue = [x for x in self.queue if x[0] <= now], [x for x in self.queue if x[0] > now]
        for _, client, args in ready:
            if client is self.rig.gw.client:
                self.receive(*args)
        self.trade(price)

    def settle(self):
        rig = self.rig
        t, now = rig.t, rig.ib.now
        if self.back is not None:
            if now >= self.back:
                self.back = None
                rig.connect()
        elif t.ready and now - rig.asked >= 20:
            rig.asked = now
            rig.gw.refresh()
        if self.back is None and t.connected and rig.gw.stalled():
            rig.drop()
            self.drops, self.back = self.drops + 1, now + 5
        for _ in range(4):
            t.tick()
            t.flush()
            rig.gw.pump(0)


def sent(rig, kind):
    return len({x.orderId for x in rig.ib.sent if x.order.orderRef.endswith(kind)})


def mine(rig, kind):
    """手里这一档的止盈、止损、到点单。"""
    return next(x for x in rig.ib.book.values() if x.ref.endswith(kind) and x.parent and rig.ib.book[x.parent].state == "filled")


# ---------- 平时 ----------
@pytest.mark.parametrize("parts", [[10, 10, 10], [10], [30, 5, 40]])
def test_take_filling_in_pieces_never_enlarges_the_stop(rig, parts):
    """止盈一口气成交几笔，「成交了」比明细先到：盈透自己会把同组的改小，这时不许再去改。"""
    bought(rig)
    rig.wait(30, 100.6)
    before = len(rig.ib.sent)
    for q in parts:
        rig.ib.fill(mine(rig, "take"), q, 103.6)
    rig.gw.pump(0)
    assert len(rig.ib.sent) == before
    rig.ib.now += 1
    rig.gw.pump(0)
    rig.settle()
    rig.ib.trade(97.99)
    assert rig.ib.pos >= 0


def test_price_is_what_ib_says_when_a_change_is_in_doubt(rig):
    """止损 98 改 95，再改回 98 时说还在处理：程序不能以为已经是 98。"""
    def edit(stop):
        old = {k: rig.r.plan[k] for k in EDITABLE}
        assert rig.t.command(PID, "edit", token=json.dumps({**old, "held": rig.r.net, "stop_low": stop})) == ""
        rig.t.flush()
        rig.gw.pump(0)

    bought(rig)
    rig.wait(30, 100.6)
    edit(95.0)
    eye = Eye(rig).go(1)
    rig.ib.refuse_change["guard"] = BUSY
    edit(98.0)
    rig.ib.refuse_change.clear()
    eye.go(60)
    assert mine(rig, "guard").trigger == 98.0


# ---------- 盈透回话慢 ----------
@pytest.mark.parametrize("wait", [1, 1.5, 2, 3, 4])
def test_slow_answers_still_get_it_closed_without_going_round(rig, wait):
    """每一问一答都慢几秒：照样一分钟内平完，不会自己补了又撤、撤了又补。"""
    bought(rig)
    Slow(rig, list=wait, execs=wait, held=wait, cancel=wait, place=wait)
    flat(rig)
    eye = Eye(rig).go(60)
    finished(rig)
    assert sent(rig, "solo") <= 1 and sent(rig, "close") == 1 and eye.worst <= 2 * wait


@pytest.mark.parametrize("quiet", ["held", "execs", "list"])
def test_very_slow_check_waits_longer_each_time(rig, quiet):
    """核对每次要 12 秒：断开重来一次后多等一会，最后平得掉，不是每 15 秒断一次。"""
    bought(rig)
    slow = Slow(rig, **{quiet: 12})
    flat(rig)
    Eye(rig).go(200)
    finished(rig)
    assert slow.drops <= 2


@pytest.mark.parametrize("seed", range(60))
def test_random_delays(tmp_path, seed):
    """每一次来回各慢 0 到 4 秒，止盈撤单时零碎成交，平仓单也零碎成交。"""
    rnd = random.Random(seed)
    rig = Rig(Store(tmp_path))
    bought(rig)
    top = rnd.choice([1, 2, 4])
    Slow(rig, **{k: lambda: rnd.randint(0, top) for k in ("list", "execs", "held", "cancel", "place")})
    rig.ib.cap = rnd.choice([10**9, 20, 7])
    if rnd.random() < 0.5:
        rig.ib.fill(mine(rig, "take"), rnd.choice([10, 30]), 103.6)
    flat(rig, rnd.choice([0.0, 0.0, 100.5]))
    eye = Eye(rig).go(120)
    finished(rig)
    assert eye.worst <= 2 * top + 3, eye.worst


# ---------- 平仓单没了、撤不掉、一直被拒 ----------
@pytest.mark.parametrize("part", [0, 30])
@pytest.mark.parametrize("away", [1, 8, 40])
def test_close_order_gone_while_offline_is_noticed_at_once(rig, away, part):
    """断线时平仓单被撤了：重连后马上知道，重发或者补止损，不去改一张死单。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    close = rig.live("close")[0]
    rig.drop()
    if part:
        rig.ib.fill(close, part, 100.6)
    rig.ib.kill(close)
    rig.ib.now += away
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    for i in range(20):
        eye.go(1, round(100.6 - i * 0.02, 2))  # 价在动，以前会一直想改那张死单
    assert eye.worst <= 3
    rig.ib.cap = 10**9
    eye.go(20)
    finished(rig)


def test_refused_close_still_has_a_stop_afterwards(rig):
    """平仓单连着 20 次被拒，不再发：止损要补回来，并且说清楚。"""
    bought(rig)
    rig.ib.reject["close"] = (201, "Order rejected - reason:x")
    rig.ib.hang = {"take"}
    flat(rig)
    eye = Eye(rig).go(4)
    rig.ib.hang = set()
    eye.go(300)
    assert rig.covered() == 100 and eye.worst <= 3 and sent(rig, "close") == 20
    assert any("平不掉，请用盈透软件平" in x for x in told(rig))


def test_close_that_hangs_around_is_told(rig):
    """停牌：平仓单挂着一直不成交，过一分钟要提醒。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    Eye(rig).go(70)
    assert any("平了一分钟还没平完" in x for x in told(rig))


def test_no_price_keeps_the_stops(rig):
    """一个价都没有，算不出平仓价：止盈止损一张不撤。"""
    bought(rig)
    f = rig.t.feeds["ABCD"]
    f.bid = f.ask = f.last = 0.0
    flat(rig)
    for _ in range(20):
        rig.ib.now += 1
        rig.gw.pump(0)
        rig.settle()
    assert rig.covered() == 100 and all(rig.ib.book[i].ref.endswith("entry") for i in rig.ib.cancels)
    assert any("没有行情" in x for x in told(rig))


@pytest.mark.parametrize("first", [1, 2, 3])
def test_trickling_close_is_not_pulled(rig, first):
    """一秒成交几股，每几笔就有一笔是持仓先到：平仓单留着，不反复撤了重发。"""
    bought(rig)
    Slow(rig, held=2)
    rig.ib.cap = 5
    say, fill, count = rig.ib.say, rig.ib.fill, [0]

    def mixed(x, q, p):
        count[0] += 1
        if count[0] % first:
            return fill(x, q, p)
        late = []
        rig.ib.say = lambda n, *a: say(n, *a) if n == "position" else late.append((n, a))
        fill(x, q, p)
        rig.ib.say = say
        for n, a in late:
            say(n, *a)

    rig.ib.fill = mixed
    flat(rig)
    Eye(rig).go(60)
    finished(rig)
    assert sent(rig, "close") == 1


def test_changing_a_limit_close_keeps_its_stop_until_the_old_one_is_gone(rig):
    """限价平改价，旧的那张撤单没回话：和它二选一的止损留着。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(5)
    rig.ib.hang = {"close"}
    flat(rig, 101.2)
    for _ in range(40):
        eye.go(1)
        assert rig.covered() == 100
    rig.ib.hang = set()
    eye.go(30)
    eye.go(5, 101.3)
    finished(rig)


# ---------- 止损不能多 ----------
def test_spare_stop_that_cannot_shrink_is_replaced(rig):
    """补的止损要改小，盈透一直说还在处理：撤了换一张，不会多卖。"""
    bought(rig)
    rig.ib.hang = {"take"}
    flat(rig)
    eye = Eye(rig).go(5)
    rig.ib.refuse_change["solo"] = BUSY
    rig.ib.fill(mine(rig, "take"), 30, 103.6)
    eye.go(40)
    assert rig.covered() == 70
    eye.go(2, 97.9)


@pytest.mark.parametrize("late", [["execDetails"], ["execDetails", "orderStatus"]])
def test_stop_of_a_just_filled_entry_counts(rig, late):
    """平仓撤进场单时它又成交满了，附带的止损就生效；只有持仓先说了，也要算上它，不能和补的一起卖。"""
    bought(rig)
    rig.ib.hang = {"entry"}
    flat(rig)
    entry = min((x for x in rig.live("entry") if x.side > 0), key=lambda x: abs(x.price - 100.6))
    eye = Eye(rig).go(1)
    rig.ib.fill(entry, 40, entry.price)
    eye.go(3)
    release = holding(rig, *late)
    rig.ib.silent = {EXECS}
    rig.ib.fill(entry, 60, entry.price)
    rig.ib.hang = set()
    eye.go(4)
    eye.go(2, 97.9)
    release()
    rig.ib.silent = set()
    eye.go(20, 97.9)
    finished(rig)


def test_clock_that_cannot_be_pulled_is_told_when_hands_are_empty(tmp_path):
    """到点单撤不掉，手里已经空了：拦不住，要提醒用户去撤。"""
    rig = Rig(Store(tmp_path), plans=[plan(end_ts=T0 + 90)])
    bought(rig)
    rig.ib.hang = {"clock"}
    flat(rig)
    eye = Eye(rig).go(6)
    eye.go(12, 97.9)
    assert rig.ib.pos == 0 and rig.r.running
    assert any("到点单还没撤掉" in x for x in told(rig))


# ---------- 只平一部分、收工 ----------
def grid(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan(strategy="3", shares=600, end_ts=T0 + 3600)])
    for k in range(60):
        rig.t.feeds["ABCD"].minutes.append([T0 - 60 * (61 - k), 102, 102, 102, 102, 9000, 102.0])
    rig.go()
    for p in (102.0, 101.6, 100.9, 100.4, 100.9, 101.5, 102.1, 102.3):
        rig.bar(p)
    return rig


@pytest.mark.parametrize("top", [102.6, 103.1])
def test_grid_is_closed_while_an_edge_holds_the_other_way(tmp_path, top):
    """一头拿着多的，网格卖空了几股：收网格以后整只还是多的，不算反方向，照收。"""
    rig = grid(tmp_path)
    rig.bar(top)
    short = {k for k, v in rig.r.pos.items() if v < 0 and k[0] == "g"}
    assert short and rig.r.net > 0
    while rig.ts < T0 + 3590:
        rig.bar(top - 0.02)
    assert not [k for k, v in rig.r.pos.items() if v and k[0] == "g"]
    assert not any("反方向" in x for x in told(rig))


def test_nothing_is_left_behind_when_a_list_missed_an_order(rig):
    """两头各 100 股（净 0），重连后头一份名单漏了一张到点单，接着点平仓：收工时外面不能还有单。"""
    bought(rig)
    entry = next(x for x in rig.live("entry") if x.side < 0 and x.price == 103.6)
    rig.ib.fill(entry, 100, 103.6)
    rig.gw.pump(0)
    eye = Eye(rig, 102.0)
    eye.look = lambda: None
    eye.go(20)
    clock = mine(rig, "clock")
    rig.drop()
    rig.ib.now += 8
    real, times = type(rig.ib).snapshot, []

    def once():
        times.append(1)
        was = clock.state
        clock.state = "hidden" if len(times) == 1 else was
        real(rig.ib)
        clock.state = was

    rig.ib.snapshot = once
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    eye.go(1)
    flat(rig)
    eye.go(60)
    assert rig.r.state == "已结束" and not rig.ib.active()


# ---------- 第二轮评审 ----------
def test_spare_stop_never_turns_the_whole_stock_over(rig):
    """多 40、空 100，只平空头：平了会反过来，不平；这时空头的止损没了，补的也不能让整只反过来。"""
    rig.go()
    low = max((x for x in rig.live("entry") if x.side > 0), key=lambda x: x.price)
    high = min((x for x in rig.live("entry") if x.side < 0), key=lambda x: x.price)
    rig.ib.fill(high, 100, high.price)
    rig.ib.fill(low, 40, low.price)
    rig.gw.pump(0)
    eye = Eye(rig, 102.0)
    eye.look = lambda: None
    eye.go(5)
    assert rig.ib.pos == -60 == rig.r.net
    rig.r.close("s")
    eye.go(3)
    for x in [x for x in rig.ib.active() if x.trigger and x.side > 0 and (not x.parent or rig.ib.book[x.parent].state == "filled")]:
        rig.ib.kill(x)
    eye.go(20)
    buy = sum(x.qty - x.filled for x in rig.ib.active() if x.trigger and x.side > 0 and not x.parent)
    assert 0 < buy <= 60


def test_stop_reported_between_two_bad_lists_is_still_there(rig):
    """两份名单都漏了同一张止损，中间盈透单独报过它还挂着：不能当它没了再补一张。"""
    bought(rig)
    rig.wait(30, 100.6)
    stop = mine(rig, "guard")
    o = rig.t.orders[stop.oid]
    rest = {x for x in rig.t.orders if x != stop.oid}
    rig.ib.silent = {LIST}
    rig.ib.now += 10
    rig.t.on_snapshot(rest, {}, rig.ib.now)
    assert o.missing
    asked = rig.ib.now
    rig.ib.now += 1
    rig.ib._open(stop)
    rig.gw.pump(0)
    rig.t.on_snapshot(rest, {}, asked)
    assert o.state == "live"


def test_change_asked_while_a_list_missed_the_order_is_still_made(rig):
    """名单漏报一次止损，用户正好改止损价：名单恢复后要接着改，不能记成已经改了。"""
    bought(rig)
    rig.wait(30, 100.6)
    stop = mine(rig, "guard")
    rig.t.orders[stop.oid].missing = True
    old = {k: rig.r.plan[k] for k in EDITABLE}
    assert rig.t.command(PID, "edit", token=json.dumps({**old, "held": rig.r.net, "stop_low": 98.5})) == ""
    rig.t.flush()
    rig.gw.pump(0)
    Eye(rig).go(40)
    assert mine(rig, "guard").trigger == 98.5


def test_limit_close_with_late_details_still_has_a_way_out(rig):
    """限价平仓成交了 30，持仓先到、明细一直不来，止损也没了：几秒内按少的数补上、提醒，明细来了就平完。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(5)
    say = rig.ib.say
    later = []
    rig.ib.say = lambda n, *a: later.append((n, a)) if n in ("execDetails", "orderStatus") else say(n, *a)
    rig.ib.fill(rig.live("close")[0], 30, 101.5)
    rig.gw.pump(0)
    for n, a in later:
        if n == "orderStatus":
            say(n, *a)
    rig.ib.say = lambda n, *a: None if n == "execDetails" else say(n, *a)  # 明细一直不来
    for x in [x for x in rig.ib.active() if x.trigger and not x.parent]:
        rig.ib.kill(x)
    eye.go(10)
    assert rig.covered() == 40 and any("还没核对完" in x for x in told(rig))
    rig.ib.say = say
    eye.go(30)
    assert rig.covered() == 70  # 限价还没到，止损补齐了
    eye.go(10, 101.6)
    finished(rig)


def test_last_stop_stays_when_limit_close_gives_up(rig):
    """限价平仓第 20 次被拒以后，已经挂着的止损留着，不撤了重来。"""
    bought(rig)
    rig.ib.reject["close"] = (201, "Order rejected - reason:x")
    flat(rig, 101.5)
    eye = Eye(rig)
    while rig.r.job.tried < 20:
        eye.go(1)
    eye.go(3)
    rig.ib.reject["solo"] = (201, "Order rejected - reason:x")
    eye.go(60)
    assert rig.covered() == 100 and any("平不掉" in x for x in told(rig))


def test_five_busy_answers_far_apart_still_stop_and_tell(rig):
    """每次改止损都说还在处理，隔 66 秒才重试一次：也要数到 5 次停手提醒。"""
    bought(rig)
    rig.wait(30, 100.6)
    o = rig.t.orders[mine(rig, "guard").oid]
    for i in range(5):
        o.before, o.unsure = {}, 0
        rig.t.on_error(o.oid, *BUSY)
        rig.ib.now += 66
    assert o.busy == 5 and any("改了 5 次都没成" in x for x in rig.r.holds.values())


def test_clock_that_did_not_fill_outside_hours_does_not_block_the_stop(tmp_path):
    """到点单撤不掉，过了截止也没成交（盘外）：不能一直算它会平，止损要补回来。"""
    rig = Rig(Store(tmp_path), plans=[plan(end_ts=T0 + 60)])
    bought(rig)
    rig.ib.hang = {"clock"}
    rig.ib.reject["close"] = (201, "x")
    flat(rig)
    trade = rig.ib.trade
    clock = mine(rig, "clock")

    def quiet(p):
        was, clock.state = clock.state, "hidden"
        trade(p)
        clock.state = was

    rig.ib.trade = quiet
    eye = Eye(rig)
    while rig.ib.now < T0 + 60 + 45:
        eye.go(1)
    assert rig.ib.pos == 100 == rig.covered()


def test_ordinary_timeout_does_not_make_the_next_close_wait_longer(rig):
    """平时的核对超时过，不该让下一次平仓头一回就等 20 秒。"""
    bought(rig)
    rig.ib.silent = {HELD}
    rig.gw.prove()
    rig.ib.now += 61
    assert rig.gw.stalled() and rig.gw.slips == 0
    rig.r.close("all")
    assert rig.gw.patience == 10


def hide(rig, x, times):
    """接下来几份名单漏掉这张单。"""
    real, left = type(rig.ib).snapshot, [times]

    def snapshot():
        was = x.state
        if left[0] and was == "live":
            left[0] -= 1
            x.state = "hidden"
        real(rig.ib)
        x.state = was

    rig.ib.snapshot = snapshot


@pytest.mark.parametrize("hang", [False, True])
@pytest.mark.parametrize("times", [1, 2, 3, 12])
@pytest.mark.parametrize("away, wait", [(3, 2), (8, 4), (30, 10)])
def test_close_missed_by_lists_back_to_back_is_not_sent_twice(rig, away, wait, times, hang):
    """重连后几份名单都漏了平仓单：它其实还在，先撤掉再发，不能两张都成交。撤单不回话时也一样。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    close = rig.live("close")[0]
    rig.drop()
    rig.ib.now += away
    rig.ts = int(rig.ib.now) // 5 * 5
    hide(rig, close, times)
    rig.ib.hang = {"close"} if hang else set()
    rig.connect()
    eye.go(wait, 100.0)
    rig.ib.cap = 10**9
    eye.go(20, 100.3)
    finished(rig)


def test_stop_missed_by_lists_back_to_back_is_not_doubled_in_normal_times(rig):
    bought(rig)
    rig.wait(30, 100.6)
    hide(rig, mine(rig, "guard"), 2)
    rig.ib.now += 10
    rig.gw.refresh()
    eye = Eye(rig)
    for _ in range(40):
        eye.go(1)
        assert rig.covered() == 100


@pytest.mark.parametrize("times", [2, 3, 4])
def test_stop_missed_by_lists_apart_is_never_doubled(rig, times):
    """平时隔几秒的几份名单都漏了止损，其实它还在：先撤掉再补，不能两张都挂着。"""
    bought(rig)
    rig.wait(30, 100.6)
    was = mine(rig, "guard")
    hide(rig, was, times)
    rig.ib.now += 10
    rig.gw.refresh()
    eye, over = Eye(rig), 0
    for _ in range(40):
        eye.go(1)
        assert rig.covered() >= 100
        over += rig.covered() > 100
    assert rig.covered() == 100 and not over, over


@pytest.mark.parametrize("back", [0, 60, 600])
def test_close_order_gone_is_noticed_even_if_the_clock_went_back(rig, back):
    """断线时平仓单被撤，电脑时钟又往回校了：不能等时钟追上才发现。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    rig.drop()
    rig.ib.kill(rig.live("close")[0])
    for o in rig.t.orders.values():
        o.heard += back  # 等于时钟往回拨
    rig.ib.now += 8
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    eye.go(10)
    assert eye.worst <= 5


def test_order_still_out_after_finishing_is_pulled_and_told(rig):
    """收工以后名单里又冒出自己以为没了的止损：撤掉，提醒。"""
    bought(rig)
    stop = mine(rig, "guard")
    flat(rig)
    Eye(rig).go(10)
    finished(rig)
    stop.state = "live"
    o = rig.t.orders[stop.oid]
    o.state, o.unlisted = "dead", True
    rig.ib.now += 25
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.t.flush()
    rig.gw.pump(0)
    assert not rig.ib.active() and any("收工后盈透还挂着一张止损单" in x for x in told(rig))


def test_limit_close_stuck_on_its_stop_is_told(rig):
    """限价平仓单没了，剩下的止损撤单没回话：要提醒，不能一直写着平仓中。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(3)
    rig.ib.kill(rig.live("close")[0])
    rig.ib.hang = {"stop"}
    eye.go(20)
    assert rig.covered() == 100 and any("撤单没确认" in x for x in told(rig))


@pytest.mark.parametrize("quiet", [0, 1, 3])
def test_stop_gone_while_offline_is_put_back_soon(rig, quiet):
    """断线时止损被撤了：重连后几秒内补回来；接着要的名单不回音，也只多等一次断开重来。"""
    bought(rig)
    rig.wait(30, 100.6)
    slow = Slow(rig)
    eye = Eye(rig)
    rig.drop()
    rig.ib.kill(mine(rig, "guard"))
    rig.ib.now += 8
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    receive, left = rig.ib.receive, [quiet]

    def lost(mid, body, proto):
        if mid == LIST and left[0]:
            left[0] -= 1
            return
        receive(mid, body, proto)

    rig.ib.receive = lost
    for _ in range(60):
        eye.go(1)
    assert rig.covered() == 100 and eye.worst <= (5 if not quiet else 20 * quiet), (eye.worst, slow.drops)


def test_whole_group_gone_while_offline_gets_a_new_name(rig):
    """断线时止盈、止损、到点单都被撤了：等查清了整组换个名字重挂，不往旧组里补。"""
    bought(rig)
    rig.wait(30, 100.6)
    old = {mine(rig, k).oca for k in ("take", "guard", "clock")}
    rig.drop()
    for k in ("take", "guard", "clock"):
        rig.ib.kill(mine(rig, k))
    rig.ib.now += 8
    rig.ts = int(rig.ib.now) // 5 * 5
    rig.connect()
    before = len(rig.ib.sent)
    eye = Eye(rig).go(10)
    new = [x.order for x in rig.ib.sent[before:] if x.order.orderRef.endswith(("take", "stop", "guard", "clock")) and not x.order.parentId]
    assert rig.covered() == 100 and eye.worst <= 4 and not rig.r.holds
    assert new and not {x.ocaGroup for x in new} & old


def test_busy_change_waits_only_ten_seconds_for_a_lost_answer(rig):
    """没在平仓时，改单说还在处理、接着的核对没回音：10 秒就断开重来。"""
    bought(rig)
    rig.wait(30, 100.6)
    o = rig.t.orders[mine(rig, "guard").oid]
    rig.ib.silent = {LIST}
    o.before = {}
    rig.t.on_error(o.oid, *BUSY)
    rig.ib.now += 11
    assert rig.gw.stalled()
