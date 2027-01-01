"""平仓补牢（需求单 2026-12-31）：平仓时不反手、不长时间没止损、不重复平。看的都是假盈透那边真实的持仓和挂单。"""

from __future__ import annotations

import random
from decimal import Decimal as D

import pytest
from fakeib import Rig
from ibapi.message import OUT

from papertrader.store import Store

PID = "p" * 32
HELD, EXECS, LIST = int(OUT.REQ_POSITIONS_MULTI), int(OUT.REQ_EXECUTIONS), int(OUT.REQ_ALL_OPEN_ORDERS)


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


class Eye:
    """一秒一秒地走，每一步都看：有没有反手、没有止损又没在平的时间最长几秒。"""

    def __init__(self, rig, price=100.6, owned=0):
        self.rig, self.price, self.owned = rig, price, owned  # owned：用户自己另外的，不归程序管
        self.bare = self.worst = 0
        self.seen = []
        self.sign = 1  # 都是买进的

    def look(self):
        ib = self.rig.ib
        pos = ib.pos - self.owned
        self.seen.append(pos)
        assert pos * self.sign >= 0, f"反手了：{self.seen[-5:]}"
        closing = sum(x.qty - x.filled for x in ib.active() if x.ref.endswith("close"))
        self.bare = self.bare + 1 if pos and self.rig.covered() + closing < abs(pos) else 0
        self.worst = max(self.worst, self.bare)

    def go(self, sec, price=None):
        self.price = price or self.price
        rig = self.rig
        for _ in range(sec):
            rig.ib.now += 1
            rig.ib.trade(self.price)
            rig.gw.pump(0)
            f = rig.t.feeds["ABCD"]
            f.bid, f.ask = self.price - 0.01, self.price + 0.01
            if int(rig.ib.now) % 5 == 0:
                rig.ts = int(rig.ib.now)
                if rig.t.connected:
                    rig.t.on_bar("ABCD", rig.ts - 5, *[self.price] * 4, 1000, self.price)
            rig.settle()
            self.look()
        return self


def bought(rig, n=100):
    """买入 100 股，止盈、止损、到点单都生效了。"""
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    assert rig.ib.pos == n == rig.covered()


def flat(rig, price=0.0):
    assert rig.t.command(PID, "flat", price) == ""
    rig.t.flush()
    rig.gw.pump(0)


def finished(rig):
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束" and rig.r.net == 0


def told(rig):
    return [x for (x,) in rig.store.conn.execute("SELECT body FROM told ORDER BY id")]


# ---------- 现在线上就有的问题 ----------
@pytest.mark.parametrize("wait", [0, 2, 10])
@pytest.mark.parametrize("sold", [40, 100])
@pytest.mark.parametrize("price", [0.0, 101.5])
def test_sold_by_hand_just_before_closing(rig, sold, wait, price):
    bought(rig)
    rig.ib.pos -= sold  # 用户在盈透软件里卖掉，持仓消息随后到
    rig.ib.positions()
    eye = Eye(rig).go(wait)
    flat(rig, price)
    eye.go(15)
    eye.go(15, 101.6)
    assert rig.ib.pos == 0
    eye.go(20, 97.0)
    assert rig.ib.pos == 0 and not rig.ib.active()


@pytest.mark.parametrize("first", [True, False])
def test_sold_by_hand_and_the_message_comes_late(rig, first):
    """持仓消息比点平仓还晚到：要靠平仓前自己去问。"""
    bought(rig)
    rig.ib.pos -= 40
    eye = Eye(rig)
    flat(rig)
    if first:
        rig.ib.positions()
    eye.go(20)
    assert rig.ib.pos == 0 and not rig.ib.active()
    assert [x for x in told(rig) if "盈透那边没有这些股" in x and "还有 40 股，止损 0 股" in x]  # 账上多出来的 40 股不平，只提醒


@pytest.mark.parametrize("together", [False, True])
@pytest.mark.parametrize("kind", ["take", "guard", "clock", "entry"])
def test_a_cancel_that_is_never_answered(rig, kind, together):
    bought(rig)
    rig.ib.oca_all = together
    rig.ib.hang = {kind}
    flat(rig)
    eye = Eye(rig).go(30)
    assert eye.worst <= 3, eye.worst
    if kind != "entry":  # 没回话的进场单照样会成交，另外的事
        eye.go(10, 97.5)  # 跌穿止损：补的止损要管用，也不能多卖
        assert rig.ib.pos == 0
    rig.ib.hang = set()
    eye.go(30, 100.6)
    finished(rig)


def test_filled_but_told_not_found(rig):
    """止盈已经成交，成交消息还没到，撤单却回「找不到这张单」：不能当成撤掉了再卖一遍。"""
    bought(rig)
    rig.ib.no_trace = True
    rig.ib.mute = True
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    rig.ib.fill(take, take.qty, take.price)
    rig.ib.mute = False
    eye = Eye(rig, 103.0)
    flat(rig)
    eye.go(20)
    finished(rig)


def test_change_told_still_processing_is_not_taken_as_done(rig):
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    rig.ib.refuse_change["guard"] = (2102, "Unable to modify this order as it is still being processed.")
    rig.t.command(PID, "edit", token='{"low": 100.0, "high": 104.0, "dev": 0.4, "stop_low": 97.0, "stop_high": 106.0, "shares": 300, "end_ts": %d}' % rig.r.plan["end_ts"])
    eye = Eye(rig).go(3)
    assert rig.ib.book[o.oid].trigger == 98.0
    del rig.ib.refuse_change["guard"]
    eye.go(10)
    assert rig.ib.book[o.oid].trigger == 97.0 and not rig.r.holds


def test_error_goes_to_the_order_even_when_a_question_has_the_same_number(rig):
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    assert all(n > 100_000_000 for n in rig.gw.asking)  # 两种编号分开两段
    rig.gw.asking[o.oid] = ("quote", "ABCD")
    rig.gw.error(o.oid, 0, 201, "Order rejected - reason:x", "")
    rig.gw.pump(0)
    assert "止损" in rig.r.holds.get("trouble", "")


def test_delayed_price_does_not_turn_a_limit_close_into_a_market_one(tmp_path):
    from test_run import delayed

    rig = Rig(Store(tmp_path))
    rig.gw.watch("ABCD", 77, "STK")
    rid = rig.gw.watching["ABCD"][0]
    rig.gw.marketDataType(rid, 3)
    delayed(rig, 102.0, 70)
    delayed(rig, 100.4, 10)
    assert rig.ib.pos == 100
    delayed(rig, 100.6, 5)
    flat(rig, 101.5)
    delayed(rig, 97.0, 30, real=100.6)  # 延迟的价低过止损，真实价没有
    assert rig.r.job.price == 101.5 and rig.ib.pos == 100 and rig.covered() == 100
    rig.gw.marketDataType(rid, 1)  # 切回实时，新价还没来
    rig.gw.pump(0)
    for _ in range(8):
        rig.ib.now += 1
        rig.settle()
    assert rig.r.job.price == 101.5 and rig.ib.pos == 100



# ---------- 核对收不齐、撤到一半又变了 ----------
@pytest.mark.parametrize("quiet", [LIST, EXECS, HELD])
def test_nothing_is_pulled_until_the_check_is_complete(rig, quiet):
    """核对一直没收齐：止盈、止损、到点单一张不动，提醒一次；收齐了自动接着平。"""
    bought(rig)
    rig.wait(20, 100.6)
    was = {x.oid for x in rig.ib.active() if not x.ref.endswith("entry")}
    rig.ib.silent = {quiet}
    flat(rig)
    eye = Eye(rig).go(9)
    assert was <= {x.oid for x in rig.ib.active()} and rig.covered() == 100 and eye.worst == 0
    assert [x for x in told(rig) if "平仓卡住" in x and "还有 100 股，止损 100 股" in x] and len(told(rig)) == 1
    assert rig.t.view()["plans"][PID]["doing"] == "核对中"
    eye.go(20)  # 满 10 秒断开重连，重新要
    assert rig.covered() == 100 and rig.ib.pos == 100
    rig.ib.silent = set()
    eye.go(80)  # 重连后头一次对账最多等 60 秒，这期间止损都还在
    finished(rig)


@pytest.mark.parametrize("quiet", [False, True])
def test_take_fills_partly_while_the_exits_are_pulled(rig, quiet):
    """撤保护单时止盈成交了 30 股，随后核对又不回：补上止损，只按剩下的平。"""
    bought(rig)
    rig.ib.hang = {"take"}
    flat(rig)
    eye = Eye(rig).go(1)
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    if quiet:
        rig.ib.silent = {HELD}
    rig.ib.fill(take, 30, take.price)
    rig.ib.hang = set()
    eye.go(8)
    if quiet:
        assert rig.ib.pos == 70 == rig.covered()
        rig.ib.silent = set()
    eye.go(30)
    assert eye.worst <= 3
    finished(rig)


def test_entry_fills_partly_while_it_is_pulled(rig):
    bought(rig)
    rig.ib.hang = {"entry"}
    flat(rig)
    eye = Eye(rig).go(1)
    e = next(x for x in rig.live("entry") if x.side > 0)
    rig.ib.fill(e, 40, e.price)
    eye.go(4)
    assert rig.ib.pos == 140 == rig.covered()
    rig.ib.hang = set()
    eye.go(30)
    assert eye.worst <= 3
    finished(rig)


def test_hung_take_fills_partly_after_the_spare_stop(rig):
    """补了止损以后，没回话的止盈只成交一部分：补的那张跟着减，不多卖。"""
    bought(rig)
    rig.ib.hang = {"take"}
    flat(rig)
    eye = Eye(rig).go(5)
    assert [x.qty for x in rig.live("solo")] == [100]
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    rig.ib.fill(take, 30, take.price)
    eye.go(3)
    assert [x.qty for x in rig.live("solo")] == [70] and rig.ib.pos == 70
    rig.ib.hang = set()
    eye.go(30)
    finished(rig)


def test_closing_one_side_never_flips_the_whole_stock(rig):
    """手里多 40、空 100：只平空的那边要买 100，整只会变成多 40，所以不平，止损都留着。"""
    rig.go()
    rig.wait(20, 103.6)
    rig.ib.cap = 40
    rig.ib.fill(next(x for x in rig.live("entry") if x.side > 0), 40, 100.4)
    rig.gw.pump(0)
    rig.ib.cap = 10**9
    rig.wait(10, 103.5)
    assert rig.ib.pos == -60 and rig.r.net == -60
    rig.r.close("s")
    rig.wait(30, 103.5)
    assert rig.ib.pos == -60 and "反方向" in rig.r.note and any("反方向" in x for x in told(rig))
    got = rig.by_book()
    assert got["s0"] == (-100, 100) and got["b0"] == (40, 40)
    assert rig.t.command(PID, "flat") == ""  # 全平还是能平
    rig.wait(20, 103.5)
    finished(rig)


def test_mismatch_says_how_much_the_stop_would_oversell(rig):
    bought(rig)
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    rig.wait(15, 100.6)
    assert rig.r.holds["trouble"] == "持仓对不上：程序 100，盈透 60，止损比持仓多 40 股" and rig.covered() == 100


def test_gives_up_after_five_still_processing(rig):
    bought(rig)
    rig.ib.refuse_change["guard"] = (2102, "still being processed")
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    plan = '{"low": 100.0, "high": 104.0, "dev": 0.4, "stop_low": 97.0, "stop_high": 106.0, "shares": 300, "end_ts": %d}' % rig.r.plan["end_ts"]
    assert rig.t.command(PID, "edit", token=plan) == ""
    sent = len(rig.ib.sent)
    Eye(rig).go(60)
    tries = [x for x in rig.ib.sent[sent:] if x.orderId == o.oid]
    assert len(tries) == 5 and "没成" in rig.r.holds["trouble"] and rig.covered() == 100
    rig.ib.refuse_change.clear()
    assert rig.t.command(PID, "resume") == ""
    Eye(rig).go(10)
    assert rig.ib.book[o.oid].trigger == 97.0


def test_shrunk_by_the_group_while_a_change_is_refused(rig):
    """改止损时盈透说还在处理，同组的止盈又成交 30 股：重查以后按 70 股改，不改回 100。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    rig.ib.refuse_change["guard"] = (2102, "still being processed")
    rig.t.command(PID, "edit", token='{"low": 100.0, "high": 104.0, "dev": 0.4, "stop_low": 97.0, "stop_high": 106.0, "shares": 300, "end_ts": %d}' % rig.r.plan["end_ts"])
    eye = Eye(rig).go(1)
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    rig.ib.fill(take, 30, take.price)
    rig.ib.refuse_change.clear()
    eye.go(15)
    x = rig.ib.book[o.oid]
    assert (x.qty - x.filled, x.trigger) == (70, 97.0) and rig.ib.pos == 70 == rig.covered()


@pytest.mark.parametrize("seed", range(200))
def test_random_order_of_messages_with_real_fills(tmp_path, seed):
    """再搅一遍：多头空头、只平一头、平仓前后止损止盈真的成交、几种消息各自晚到、名单漏报。

    手动成交只在平仓前做完并且已经报过来；平仓单发出去以后的拦不住，不在这里搅。"""
    rnd, side = random.Random(seed), 1 if seed % 2 else -1
    rig = Rig(Store(tmp_path))
    rig.go()
    rig.bar(100.4 if side > 0 else 103.6)
    here = 100.6 if side > 0 else 103.4
    rig.bar(here)
    assert abs(rig.ib.pos) == 100 == rig.covered()
    if rnd.random() < 0.3:
        rig.ib.pos -= side * rnd.choice([30, 60])
        rig.ib.positions()
        rig.gw.pump(0)
    eye = Eye(rig, here)
    eye.sign, say, connect = side, rig.ib.say, rig.connect
    rig.connect = lambda: (rig.ib.silent.clear(), connect())  # 核对没回音会断开重连，新连接是通的
    started = False
    for _ in range(rnd.randint(3, 7)):
        late = sum(rnd.sample([["execDetails"], ["orderStatus"], ["position"]], rnd.choice([0, 1, 1, 2])), [])
        rig.ib.say = say
        release = holding(rig, *late)
        rig.ib.silent = {rnd.choice([EXECS, HELD])} if "execDetails" in late or rnd.random() < 0.2 else set()
        rig.ib.hang = set(rnd.sample(["guard", "clock", "close"], rnd.randint(0, 1)))
        rig.ib.cap = rnd.choice([10**9, 10, 7, 0])
        if not started and rnd.random() < 0.6:
            started = True
            if rnd.random() < 0.3:
                rig.r.close("b" if side > 0 else "s")
            else:
                flat(rig, rnd.choice([0.0, here + side]))
        for _ in range(rnd.randint(1, 4)):
            if rnd.random() < 0.35 and (xs := [x for x in rig.ib.active() if x.side == -side and x.ref.rsplit("-", 1)[-1] in ("take", "guard", "solo", "stop", "close")]):
                x = rnd.choice(xs)
                rig.ib.fill(x, min(rnd.choice([5, 20, 100]), x.qty - x.filled, abs(rig.ib.pos)), here)
                rig.gw.pump(0)
                eye.look()
            eye.go(1)
        release()
        rig.gw.pump(0)
    rig.ib.say, rig.ib.hang, rig.ib.silent, rig.ib.cap = say, set(), set(), 10**9
    if rig.r.running and not started:
        flat(rig)
    eye.go(60)
    if rig.r.running:
        flat(rig)
    eye.go(60)
    assert rig.ib.pos == 0 and not rig.ib.active()
    assert eye.worst <= 20, eye.worst  # 核对 10 秒没回音才断开重连，这期间说不准的股不补止损


@pytest.mark.parametrize("seed", range(200))
def test_random_trouble_never_reverses_or_leaves_it_bare(rig, seed):
    """随便搅：手动卖、撤单不回话、核对收不齐、零碎成交、断线。没回话的止盈可能和补的止损一起成交，这个风险用户接受了，不在这里搅。"""
    rnd = random.Random(seed)
    bought(rig)
    sold = rnd.choice([0, 0, 40, 100])
    rig.ib.pos -= sold
    late = rnd.random() < 0.5
    if sold and not late:
        rig.ib.positions()
    eye = Eye(rig, rnd.choice([100.6, 101.0])).go(rnd.choice([0, 1, 3, 12]))
    rig.ib.oca_all, rig.ib.no_trace = rnd.choice([False, True, "止损先"]), rnd.random() < 0.5
    flat(rig, rnd.choice([0.0, 101.5]))
    if sold and late:
        rig.ib.positions()
    for _ in range(rnd.randint(1, 5)):
        rig.ib.hang = set(rnd.sample(["guard", "clock", "entry", "solo", "close", "stop"], rnd.randint(0, 2)))
        rig.ib.silent = set(rnd.sample([LIST, EXECS, HELD], rnd.choice([0, 0, 1])))
        rig.ib.cap = rnd.choice([10**9, 10, 0])
        rig.ib.lose = set(rnd.choice([[], [], [], ["close"]]))
        late = rnd.sample([["execDetails"], ["position", "positionEnd"], ["openOrder", "openOrderEnd"]], rnd.choice([0, 0, 1, 2]))  # 一份名单不会先说「给全了」再给内容
        release = holding(rig, *sum(late, []))
        if rnd.random() < 0.15:
            rig.drop()
            rig.connect()
        eye.go(rnd.randint(1, 12), round(rnd.uniform(100.5, 101.4), 2))
        release()
    rig.ib.hang, rig.ib.silent, rig.ib.lose, rig.ib.cap = set(), set(), set(), 10**9
    eye.go(90)
    eye.go(10, 101.6)
    assert rig.ib.pos == 0 and not rig.ib.active()
    assert eye.worst <= 3, eye.worst


# ---------- Codex 2027-01-01 审出来的 ----------
def holding(rig, *names):
    """这几种消息先扣着，返回放行的函数。"""
    say, late = rig.ib.say, []
    rig.ib.say = lambda n, *a: late.append((n, a)) if n in names else say(n, *a)

    def release():
        rig.ib.say = say
        for n, a in late:
            say(n, *a)

    return release


def test_position_pushed_during_the_check_beats_the_older_answer(rig):
    """核对答了 100，紧接着推来剩 60：这一轮作废重查，不按 100 平。"""
    bought(rig)
    release = holding(rig, "positionMultiEnd")
    flat(rig)
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    release()
    Eye(rig).go(20)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_last_exit_not_found_waits_for_a_whole_new_check(rig):
    """最后一张保护单报「找不到」：挂单和成交齐了还不够，持仓也要重新给。"""
    bought(rig)
    rig.ib.no_trace, rig.ib.hang = True, {"take"}
    flat(rig)
    eye = Eye(rig).go(1)
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    rig.ib.silent = {HELD}
    release = holding(rig, "execDetails", "orderStatus", "openOrder")
    rig.ib.fill(take, take.qty, take.price)
    rig.gw.error(take.oid, 0, 10147, "OrderId that needs to be cancelled is not found.", "")
    eye.go(3)
    release()
    rig.ib.silent = set()
    eye.go(90)
    finished(rig)


@pytest.mark.parametrize("lag", [4, 15])
def test_stop_said_filled_is_not_replaced(rig, lag):
    """止损已报成交、明细和持仓晚到：不再补一张。"""
    bought(rig)
    rig.ib.hang = {"take", "clock", "guard"}
    flat(rig)
    eye = Eye(rig).go(1)
    stop = next(x for x in rig.ib.active() if x.trigger and x.ref.endswith("guard") and rig.ib.book[x.parent].state == "filled")
    release = holding(rig, "execDetails", "position", "positionEnd")
    rig.ib.silent = {HELD, EXECS}
    rig.ib.fill(stop, stop.qty, 98.0)
    rig.ib.hang = set()
    eye.go(lag)
    assert not rig.live("solo")
    release()
    rig.ib.silent = set()
    eye.go(90)
    finished(rig)


@pytest.mark.parametrize("busy", [False, True])
def test_late_details_never_enlarge_the_stop(rig, busy):
    """平时：止盈报了成交 30 股、明细没到，盈透已把止损减成 70：不改回 100，也不另补。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    take = next(x for x in rig.ib.active() if x.ref.endswith("take") and rig.ib.book[x.parent].state == "filled")
    release = holding(rig, "execDetails")
    rig.ib.silent = {EXECS}
    if busy:
        rig.ib.refuse_change["guard"] = (2102, "still being processed")
        rig.t.change(rig.t.orders[o.oid], trigger=97.9)
        rig.t.flush()
    rig.ib.fill(take, 30, take.price)
    rig.ib.refuse_change.clear()
    for _ in range(12):
        rig.bar(100.6)
        assert rig.covered() == 70, rig.covered()
    release()
    rig.ib.silent = set()
    rig.wait(90, 100.6)
    assert rig.covered() == 70 == rig.ib.pos == rig.r.net


def test_order_missing_from_one_list_is_not_replaced(rig):
    """有一份挂单漏报了限价平仓那一对，下一份又有：不再发第二对。"""
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(12)
    pair = {x.oid for x in rig.ib.active()}
    assert len(pair) == 2
    say = rig.ib.say
    rig.ib.say = lambda n, *a: None if n == "openOrder" else say(n, *a)
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.ib.say = say
    eye.go(30)
    assert len([x for x in rig.ib.active() if x.ref.endswith("close")]) <= 1 and rig.covered() <= 100
    eye.go(15, 101.6)
    eye.go(10, 97.0)
    finished(rig)


def test_close_without_an_echo_is_not_protection(rig):
    """平仓单发出去没回音：查清它真的不在了才补止损，不会两张一起成交。"""
    bought(rig)
    rig.ib.lose = {"close"}
    flat(rig)
    solos = lambda: [x for x in rig.ib.sent if x.order.orderRef.endswith("solo")]  # noqa: E731
    eye = Eye(rig).go(5)
    assert not solos()
    eye.go(7)
    assert eye.worst <= 10 and solos()
    rig.ib.lose = set()
    eye.go(60)
    finished(rig)


def test_refused_spare_stop_is_not_sent_over_and_over(rig):
    bought(rig)
    rig.ib.hang = {"take"}
    rig.ib.reject["solo"] = (201, "no")
    flat(rig)
    Eye(rig).go(20)
    assert 1 <= len([x for x in rig.ib.sent if x.order.orderRef.endswith("solo")]) <= 5
    assert "止损" in rig.r.holds["trouble"]


def test_still_processing_survives_a_restart(tmp_path):
    a = Rig(Store(tmp_path))
    bought(a)
    o = next(o for o in a.t.orders.values() if o.kind == "guard" and a.ib.book[o.parent].state == "filled")
    o.unsure, o.unfound, o.rev = 37, 37, -1
    a.store.save(a.t)
    a.drop()
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    b.wait(30, 100.6)
    x = b.t.orders[o.oid]
    assert not x.unsure and not x.unfound
    b.t.change(x, trigger=97.5)
    b.t.flush()
    b.gw.pump(0)
    assert b.ib.book[x.oid].trigger == 97.5


def test_spare_stop_never_covers_shares_that_are_already_gone(rig):
    """在别处卖了 40，平仓单又卖掉 60，持仓消息晚到：账上还有 40，但不能给它补止损；补错了的也要撤干净。"""
    bought(rig)
    rig.ib.pos = 60
    rig.ib.positions()
    flat(rig)
    eye = Eye(rig).go(1)
    release = holding(rig, "position", "positionEnd")
    rig.ib.silent = {HELD}
    eye.go(8)
    assert rig.ib.pos == 0 and not rig.live("solo")
    release()
    rig.ib.silent = set()
    eye.go(90)
    assert rig.ib.pos == 0 and not rig.ib.active()


@pytest.mark.parametrize("phase", ["cancel", "close"])
def test_close_from_an_older_version_starts_with_the_check(tmp_path, phase, monkeypatch):
    from papertrader import store as st

    a = Rig(Store(tmp_path))
    bought(a)
    a.r.close("all")
    for k in ("turn", "asked", "proof", "vague", "bare", "told"):
        a.r.job.__dict__.pop(k, None)
    a.r.job.phase = phase
    a.store.save(a.t)
    a.drop()
    a.ib.pos = 60
    monkeypatch.setattr(st, "CODE", "new")
    seen, pull, early = len(a.ib.wire), a.ib._cancel, []
    a.ib._cancel = lambda oid: (early.append(a.ib.book[oid].ref) if HELD not in a.ib.wire[seen:] else None, pull(oid))
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    Eye(b).go(30)
    assert not [x for x in early if not x.endswith("entry")]  # 先核对，再撤保护单
    assert b.ib.pos == 0 and not b.ib.active()


# ---------- 第二轮审出来的 ----------
def test_position_answer_older_than_a_fill_is_not_used(rig):
    """核对答了 60，给全以前平仓单又卖掉 60，持仓推送晚到：不能当还有 40。"""
    bought(rig)
    rig.ib.pos = 60
    rig.ib.positions()
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    close = next(x for x in rig.ib.active() if x.ref.endswith("close"))
    release = holding(rig, "positionMultiEnd", "position", "positionEnd")
    rig.r.job.turn = 0
    from papertrader import closing

    closing._ask(rig.t, rig.r)
    rig.t.flush()
    rig.gw.pump(0)
    rig.ib.fill(close, 60, close.price)
    rig.ib.cap = 10**9
    eye.go(3)
    release()
    eye.go(30)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_two_stops_one_filled_and_the_real_position_smaller(rig):
    """账上 100、实际 60，两张止损各 60、40：40 那张撤掉、60 那张报成交而明细没到，不再补。"""
    bought(rig)
    rig.ib.hang = {"take", "clock", "guard"}
    flat(rig)
    eye = Eye(rig).go(1)
    stop = next(x for x in rig.ib.active() if x.ref.endswith("guard") and rig.ib.book[x.parent].state == "filled")
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    release = holding(rig, "execDetails", "position", "positionEnd")
    rig.ib.silent = {HELD, EXECS}
    stop.qty = 60
    rig.ib._open(stop)
    rig.gw.pump(0)
    rig.ib.fill(stop, 60, 98.0)
    eye.go(8)
    assert not rig.live("solo")
    release()
    rig.ib.hang, rig.ib.silent = set(), set()
    eye.go(90)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_last_exit_missing_from_an_ordinary_list_does_not_close_at_once(rig):
    """撤最后一张保护单时，平常那份名单漏报了它：旧的核对不能接着用。"""
    bought(rig)
    rig.ib.hang = {"guard"}
    flat(rig)
    eye = Eye(rig).go(6)
    say, ends = rig.ib.say, []

    def once(n, *a):  # 只有这一份漏报
        if n == "openOrderEnd":
            ends.append(1)
        if n != "openOrder" or ends:
            say(n, *a)

    rig.ib.say = once
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.ib.say = say
    assert not [x for x in rig.ib.sent if x.order.orderRef.endswith("close")]
    eye.go(10)
    assert not [x for x in rig.ib.sent if x.order.orderRef.endswith("close")] and rig.covered() == 100
    rig.ib.hang = set()
    eye.go(40)
    finished(rig)


def test_stop_missing_from_one_list_is_not_added_twice(rig):
    bought(rig)
    flat(rig, 101.5)
    eye = Eye(rig).go(8)
    stop = rig.live("stop")[0].oid
    say = rig.ib.say
    rig.ib.say = lambda n, *a: None if n in ("openOrder", "orderStatus") and a[0] == stop else say(n, *a)
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.ib.say = say
    eye.go(40)
    assert rig.covered() == 100 and rig.t.orders[stop].state == "live"
    eye.go(20, 101.6)
    finished(rig)


def test_close_without_an_echo_is_looked_for_at_once(rig):
    """平仓单盈透收了、回报晚到：几秒内就去查挂单，不等 20 秒一次的那份。"""
    bought(rig)
    rig.ib.cap = 0
    rig.asked = rig.ib.now + 1000  # 平时那份先不问
    say = rig.ib.say
    close = lambda oid: oid in rig.ib.book and rig.ib.book[oid].ref.endswith("close")  # noqa: E731
    rig.ib.say = lambda n, *a: None if n in ("openOrder", "orderStatus") and close(a[0]) else say(n, *a)
    flat(rig)
    eye = Eye(rig).go(2)
    rig.ib.say = say
    eye.go(4)
    assert len(rig.live("close")) == 1 and not rig.live("solo")
    rig.ib.cap = 10**9
    eye.go(10)
    finished(rig)


@pytest.mark.parametrize("quiet_first", [False, True])
def test_spare_stop_gives_up_after_enough_tries(rig, quiet_first):
    bought(rig)
    rig.ib.hang = {"take"}
    if quiet_first:
        place = rig.ib._place

        def drop(r):
            if r.order.orderRef.endswith("solo"):
                rig.ib.say("orderStatus", r.orderId, "Inactive", D(0), D(0), 0.0, 0, 0, 0.0, rig.t.venue.client_id, "", 0.0)
                return rig.ib.say("error", r.orderId, 0, 201, "no", "")
            return place(r)

        rig.ib._place = drop
    else:
        rig.ib.reject["solo"] = (201, "no")
    flat(rig)
    eye = Eye(rig).go(20)
    solos = lambda: len([x for x in rig.ib.sent if x.order.orderRef.endswith("solo")])  # noqa: E731
    assert 1 <= solos() <= 5
    eye.go(200)
    assert solos() == 20 and "止损一直挂不上" in rig.r.note and any("止损一直挂不上" in x for x in told(rig))


def test_slow_checks_still_get_it_closed(rig):
    """每轮核对要 2.5 秒：不能补止损、撤止损、再核对，转来转去一直不平。"""
    bought(rig)
    receive, queue = rig.ib.receive, []
    rig.ib.receive = lambda mid, body, proto: queue.append((rig.ib.now + 2.5, mid, body, proto)) if mid == HELD else receive(mid, body, proto)
    flat(rig)
    eye = Eye(rig)
    for _ in range(40):
        eye.go(1)
        for x in [q for q in queue if q[0] <= rig.ib.now]:
            queue.remove(x)
            receive(*x[1:])
        rig.settle()
    finished(rig)


def test_normal_stop_is_not_changed_until_the_busy_one_is_explained(rig):
    """平时：改止损说还在处理，止损被同组成交减成 70，止盈的成交还没报：不补 30，也不改回 100。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    take = next(x for x in rig.ib.active() if x.ref.endswith("take") and rig.ib.book[x.parent].state == "filled")
    rig.ib.refuse_change["guard"] = (2102, "still being processed")
    rig.t.change(o, trigger=97.9)
    rig.t.flush()
    say, late = rig.ib.say, []
    mine = lambda n, a: n == "execDetails" or n in ("orderStatus", "openOrder") and a[0] == take.oid  # noqa: E731
    rig.ib.say = lambda n, *a: late.append((n, a)) if mine(n, a) else say(n, *a)
    rig.ib.missed = {"e0002.01.01"}
    rig.ib.fill(take, 30, take.price)
    rig.ib.refuse_change.clear()
    for _ in range(8):
        rig.ib.now += 1
        rig.settle()
        assert rig.covered() == 70, rig.covered()
    rig.ib.say, rig.ib.missed = say, set()
    for n, a in late:
        say(n, *a)
    rig.wait(60, 100.6)
    assert rig.covered() == 70 == rig.r.net


def test_no_empty_orders_while_details_are_missing(rig):
    """止盈全成交、明细没到、同组都撤了：不生成 0 股的单。"""
    bought(rig)
    release = holding(rig, "execDetails")
    rig.ib.silent = {EXECS}
    take = next(x for x in rig.ib.active() if x.ref.endswith("take") and rig.ib.book[x.parent].state == "filled")
    rig.ib.fill(take, 100, take.price)
    n = len(rig.t.orders)
    for _ in range(30):
        rig.ib.now += 0.2
        rig.settle()
    assert len(rig.t.orders) == n
    release()


@pytest.mark.parametrize("first", ["position", "orderStatus"])
def test_partial_close_is_left_working_whichever_message_comes_first(rig, first):
    """平仓单先成交 10 股：持仓先到还是成交先到都一样，不撤了重来，也不说对不上。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    close = next(x for x in rig.ib.active() if x.ref.endswith("close"))
    say, late = rig.ib.say, []
    rig.ib.say = lambda n, *a: (say if n.startswith(first) else lambda *x: late.append(x))(n, *a)
    rig.ib.fill(close, 10, close.price)
    rig.ib.say = say
    for x in late:
        say(*x)
    rig.gw.pump(0)
    rig.settle()
    assert rig.t.have(77, 1) == 90 and close.state == "live" and not [x for x in rig.r.holds.values() if "对不上" in x]
    rig.ib.cap = 10**9
    eye.go(5)
    finished(rig)
    assert len([x for x in rig.ib.book.values() if x.ref.endswith("close")]) == 1


def test_stop_is_not_enlarged_when_the_check_says_fewer(rig):
    """改止损说还在处理，盈透把它报成 70；核对回来持仓也是 70、推送丢了：不改回 100。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "guard" and rig.ib.book[o.parent].state == "filled")
    rig.ib.refuse_change["guard"] = (2102, "still being processed")
    rig.t.change(o, trigger=97.9)
    rig.t.flush()
    rig.ib.book[o.oid].qty = 70
    rig.ib.pos = 70
    rig.ib.refuse_change.clear()
    n = len(rig.ib.sent)
    for _ in range(4):
        rig.ib.now += 1
        rig.settle()
    assert all(int(float(x.order.totalQuantity)) <= 70 for x in rig.ib.sent[n:] if x.order.orderRef.endswith("guard"))
    assert rig.covered() == 70


def test_close_that_cannot_be_repriced_is_replaced(rig):
    """平仓单一直改不动：换一张，不会停在旧价上。"""
    bought(rig)
    rig.ib.cap = 0
    rig.ib.refuse_change["close"] = (2102, "still being processed")
    flat(rig)
    eye = Eye(rig)
    for i in range(60):
        eye.go(1, 100.6 - i * 0.01)
    closes = [x for x in rig.ib.book.values() if x.ref.endswith("close")]
    assert len(closes) >= 2 and sum(x.state == "live" for x in closes) <= 1
    rig.ib.cap = 10**9
    eye.go(40)
    finished(rig)


# ---------- 第三轮审出来的 ----------
def quiet_sale(rig, qty):
    """用户在别处卖掉，持仓推送先到。"""
    rig.ib.pos -= qty
    rig.ib.positions()
    rig.gw.pump(0)


def test_user_sells_then_we_sell_the_rest(rig):
    """手动卖 40 的持仓先到，平仓单随后卖出 60：已经空了，不再补止损，也不再平。"""
    bought(rig)
    rig.ib.cap = 0
    flat(rig)
    eye = Eye(rig).go(2)
    rig.ib.lag_pos = True
    quiet_sale(rig, 40)
    close = next(x for x in rig.ib.active() if x.ref.endswith("close"))
    close.qty = 60
    rig.ib.fill(close, 60, close.price)
    rig.ib.cap = 10**9
    eye.go(40)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_dead_stop_with_missing_details_is_replaced(rig):
    """止损成交 30 就被撤了，成交明细一直不来：剩下 70 有别的止损。"""
    bought(rig)
    rig.ib.hang = {"take", "clock"}
    stop = next(x for x in rig.ib.active() if x.ref.endswith("guard") and rig.ib.book[x.parent].state == "filled")
    flat(rig)
    release = holding(rig, "execDetails")
    rig.ib.silent = {EXECS}
    rig.ib.fill(stop, 30, 98.0)
    rig.ib.kill(stop)
    eye = Eye(rig).go(8)
    assert rig.covered() == 70 == rig.ib.pos and eye.worst <= 4
    rig.ib.hang, rig.ib.silent = set(), set()
    release()
    eye.go(90)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_unlisted_stop_is_not_doubled_while_checking_takes_long(rig):
    """撤单途中名单漏了那张止损，重新核对又慢：原来那张还在，不再补一张。"""
    bought(rig)
    rig.ib.hang = {"guard"}
    flat(rig)
    eye = Eye(rig).go(6)
    say, ends = rig.ib.say, []

    def once(n, *a):
        if n == "openOrderEnd":
            ends.append(1)
        if n != "openOrder" or ends:
            say(n, *a)

    rig.ib.say = once
    rig.ib.silent = {HELD}
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.ib.say = say
    eye.go(5)
    assert rig.covered() == 100
    rig.ib.hang, rig.ib.silent = set(), set()
    eye.go(60)
    finished(rig)


# ---------- 宁可少挂（用户 2027-01-01 定） ----------
def test_position_first_and_no_answer_is_bare_only_until_the_reconnect(rig):
    """撤保护单时止损卖掉 50：持仓先到、成交晚到，核对又没回音。宁可先不补，但断开重连后马上补齐、平完。"""
    bought(rig)
    rig.ib.hang = {"take", "clock"}
    flat(rig)
    eye = Eye(rig)
    stop = next(x for x in rig.t.orders.values() if x.kind == "guard" and rig.ib.book[x.parent].state == "filled")
    rig.ib.book[stop.oid].state = "live"
    release = holding(rig, "execDetails", "orderStatus")
    rig.ib.silent = {HELD, EXECS}
    rig.ib.cap = 0
    rig.ib.fill(rig.ib.book[stop.oid], 50, 98.0)
    rig.ib.kill(rig.ib.book[stop.oid])
    eye.go(3)
    release()
    connect = rig.connect
    rig.connect = lambda: (rig.ib.silent.clear(), connect())
    eye.go(15)
    assert rig.covered() == 50 == rig.ib.pos and eye.worst <= 15
    rig.ib.hang, rig.ib.cap = set(), 10**9
    eye.go(40)
    finished(rig)


def test_an_old_missing_stop_does_not_block_the_cover(rig):
    """以前有张止损被名单漏报过：平仓时该补的照补。"""
    bought(rig)
    old = rig.t.new(rig.r, "solo", "b0", -1, 100, 97.0, trigger=98.0)
    old.state, old.ending, old.unlisted = "dead", True, True
    rig.ib.hang = {"take"}
    rig.ib.silent = {HELD}
    flat(rig)
    rig.ib.silent = set()
    eye = Eye(rig).go(8)
    assert eye.worst <= 3 and rig.covered() == 100


def test_limit_close_asks_again_when_the_count_looks_short(rig):
    """限价平仓，持仓先到、成交后到，少算了：马上核对，不等 20 秒一次的那份。"""
    bought(rig)
    rig.ib.hang = {"take"}
    flat(rig, 101.5)
    eye = Eye(rig).go(4)
    solo = rig.live("solo")[0]
    release = holding(rig, "execDetails", "orderStatus", "openOrder")
    rig.ib.fill(solo, 65, 98.0)
    rig.gw.pump(0)
    release()
    rig.asked = rig.ib.now + 1000
    rig.ib.hang = set()
    eye.go(12)
    assert eye.worst <= 5 and len(rig.live("close")) == 1 and rig.covered() == 35
    eye.go(10, 101.6)
    finished(rig)


def test_partly_bought_is_covered_at_once_whichever_comes_first(rig):
    """平时只买到 40 股，持仓先到、成交后到：止损照样马上补，平仓的改动不影响这里。"""
    rig.go()
    rig.ib.cap = 0
    entry = max((x for x in rig.live("entry") if x.side > 0), key=lambda x: x.price)
    release = holding(rig, "execDetails", "orderStatus")
    rig.ib.fill(entry, 40, entry.price)
    rig.gw.pump(0)
    release()
    eye = Eye(rig, 101.0).go(4)
    assert rig.covered() == 40 == rig.ib.pos and eye.worst <= 2


@pytest.mark.parametrize("steps, want", [
    ([], 100),
    ([("推", 60)], 60),                                 # 用户在别处卖了 40
    ([("推", 60), ("成交", 60)], 0),                    # 又被自己的单卖掉 60：账上还有 40，其实空了
    ([("成交", 30), ("推", 70)], 70),                   # 平常的先后
    ([("推", 70), ("成交", 30)], 40),                   # 持仓先到：分不清，按少的算，核对完才是 70
    ([("推", 70), ("成交", 30), ("核对", 70)], 70),
    ([("推", 130), ("报", 30)], 70),                    # 用户自己另有 30 股；说成交了、明细没到的也算没了
    ([("推", 100), ("买", 40)], 100),                   # 买到 40 的成交晚到：持仓里算没算进去说不准，按 100
    ([("推", 0)], 0),
    ([("推", -40)], 0),
])  # fmt: skip
@pytest.mark.parametrize("side", [1, -1])
def test_when_unsure_the_smaller_number_counts(tmp_path, side, steps, want):
    from papertrader import closing

    rig = Rig(Store(tmp_path))
    rig.go()
    rig.bar(100.4 if side > 0 else 103.6)
    r, t = rig.r, rig.t
    assert r.net == 100 * side == t.held[77]
    r.close("all")
    o = next(x for x in t.orders.values() if x.kind == "guard" and not t.orders[x.parent].left)
    for what, n in steps:
        if what in ("推", "核对"):
            t.on_position(77, n * side, sure=what == "核对")
        elif what == "买":
            e = next(x for x in t.orders.values() if x.kind == "entry" and x.side == side and not x.filled)
            e.filled, r.pos[e.book] = n, n * side
        else:
            o.ib_filled += n
            if what == "成交":
                o.filled += n
                r.pos[o.book] -= n * side
    assert closing.room(t, r, r.net) == want


def test_sold_out_without_a_position_message_gets_no_new_stop(rig):
    """用户卖了 40，自己的止损又卖掉 60，之后持仓消息和核对都没来：账上写着 40，盈透上次报 60，其实空了。不补止损。"""
    bought(rig)
    rig.ib.hang = {"take", "clock"}
    rig.ib.pos = 60
    rig.ib.positions()
    flat(rig)
    eye = Eye(rig)
    stop = next(x for x in rig.ib.book.values() if x.ref.endswith("guard") and rig.ib.book[x.parent].state == "filled")
    stop.state, rig.ib.silent, rig.ib.lag_pos, rig.ib.cap = "live", {HELD}, True, 0
    rig.ib.fill(stop, 60, 98.0)
    rig.ib.kill(stop)
    eye.go(8)
    assert rig.ib.pos == 0 and not [x for x in rig.ib.sent if x.order.orderRef.endswith("solo")]


# ---------- Codex 第五轮审出来的 ----------
def held_stop(rig, kind="guard"):
    return next(x for x in rig.ib.book.values() if x.ref.endswith(kind) and x.parent and rig.ib.book[x.parent].state == "filled")


def test_hung_clock_and_spare_stop_never_both_sell(rig):
    """到点单撤不掉、补了止损：到截止时间两张会一起卖，快到点时补的那张要先撤。"""
    bought(rig)
    rig.ib.hang = {"clock"}
    flat(rig)
    eye = Eye(rig).go(10)
    assert rig.covered() == 100
    rig.ib.cap = 0
    rig.ib.now = rig.r.plan["end_ts"] - 20
    eye.go(19)
    rig.ib.cap = 10**9
    eye.go(20, 97.5)
    assert rig.ib.pos == 0 and not [x for x in rig.ib.active() if x.ref.endswith("solo")]


def test_late_position_in_the_middle_does_not_bring_shares_back(rig):
    """手动卖 40（已报 60），止损分两次各卖 30，第一次的持仓 30 晚到：其实空了，不补止损。"""
    bought(rig)
    rig.ib.hang = {"take", "clock"}
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    flat(rig)
    eye = Eye(rig)
    stop = held_stop(rig)
    stop.state, rig.ib.silent, rig.ib.lag_pos, rig.ib.cap = "live", {HELD}, True, 0
    rig.ib.fill(stop, 30, 98.0)
    rig.ib.fill(stop, 30, 98.0)
    rig.ib.kill(stop)
    rig.gw.pump(0)
    rig.settle()
    rig.t.on_position(77, 30)
    eye.go(8)
    assert rig.ib.pos == 0 and not [x for x in rig.ib.sent if x.order.orderRef.endswith("solo")]


def test_close_order_an_old_version_lost_is_found_again(tmp_path, monkeypatch):
    """旧版把还挂着的平仓单当没了，升级后名单里有它：认回来，不发第二张。"""
    from papertrader import store as st

    a = Rig(Store(tmp_path))
    bought(a)
    a.ib.cap = 0
    flat(a)
    Eye(a).go(5)
    o = a.t.orders[a.live("close")[0].oid]
    o.state, o.unlisted = "dead", False
    a.store.save(a.t)
    a.drop()
    monkeypatch.setattr(st, "CODE", "new")
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    eye = Eye(b)
    for _ in range(20):  # 认回来、撤掉、再重新平，外面一直最多一张
        eye.go(1)
        assert len(b.live("close")) <= 1
    assert b.ib.book[o.oid].state != "live"
    b.ib.cap = 10**9
    eye.go(30)
    assert b.ib.pos == 0 and not b.ib.active()


def test_close_listed_but_never_confirmed_is_told(rig):
    """平仓单一直 PendingSubmit：名单里有它，就是不说收下。要提醒，不能一声不吭。"""
    bought(rig)
    say = rig.ib.say

    def pending(n, *a):
        if n == "orderStatus" and a[0] in rig.ib.book and rig.ib.book[a[0]].ref.endswith("close"):
            a = (a[0], "PendingSubmit", *a[2:])
        if n == "openOrder" and rig.ib.book[a[0]].ref.endswith("close"):
            a[3].status = "PendingSubmit"
        say(n, *a)

    rig.ib.say, rig.ib.cap = pending, 0
    flat(rig)
    eye = Eye(rig).go(25)
    assert len([x for x in rig.ib.sent if x.order.orderRef.endswith("close")]) == 1
    assert any("平仓单发出去了" in x for x in told(rig)), told(rig)
    eye.go(30)  # 太久没确认：撤了重来，外面最多一张
    assert len(rig.live("close")) <= 1
    rig.ib.say, rig.ib.cap = say, 10**9
    eye.go(40)
    finished(rig)


def test_limit_close_refused_gives_up_after_enough_tries(rig):
    """限价平仓一直被拒：有次数上限，停下来以后止损还在，也提醒了。"""
    bought(rig)
    rig.ib.reject["close"] = (201, "no")
    flat(rig, 101.5)
    eye = Eye(rig).go(400)
    sent = len([x for x in rig.ib.sent if x.order.orderRef.endswith("close")])
    assert sent <= 20 and "平不掉" in rig.r.note
    eye.go(10)
    assert rig.covered() == 100


def test_spare_stop_is_not_sent_again_in_the_same_second(rig):
    """补的止损刚发就被撤掉，没听到「收下了」：重新等 2 秒，不会一瞬间补了撤、撤了补。"""
    bought(rig)
    rig.ib.hang = {"take", "clock"}
    flat(rig)
    eye = Eye(rig).go(1)
    rig.ib.now += 2
    while rig.r.job.covers == 0:
        rig.ib.now += 0.5
        rig.r.sync(rig.t)
    for _ in range(5):
        o = next(x for x in reversed(rig.t.orders.values()) if x.kind == "solo")
        o.ending = True
        rig.t._dead(o, "")
    assert rig.r.job.covers == 1
    rig.ib.hang = set()
    eye.go(30)
    finished(rig)


def test_one_bad_list_does_not_double_a_stop_in_normal_times(rig):
    """平时：一份名单漏报了止损，下一份又有：不当它没了，不再补一张（别的计划平仓时会多要几次名单）。"""
    bought(rig)
    stop = held_stop(rig)
    say = rig.ib.say
    rig.ib.now += 10
    ends = []

    def once(n, *a):  # 只有第一份漏报
        if n == "openOrderEnd":
            ends.append(1)
        if ends or n not in ("openOrder", "orderStatus") or a[0] != stop.oid:
            say(n, *a)

    rig.ib.say = once
    rig.gw.refresh()
    rig.gw.pump(0)
    rig.ib.say = say
    eye = Eye(rig)
    for _ in range(60):
        eye.go(1)
        assert rig.covered() == 100
    assert rig.t.orders[stop.oid].state == "live" and not rig.r.holds


def test_stop_really_gone_is_still_replaced_in_normal_times(rig):
    """平时：止损真的没了（盈透没说，名单里一直没有）：照样补上，也就晚一份名单。"""
    bought(rig)
    stop = held_stop(rig)
    rig.ib.now += 10
    rig.settle()
    stop.state = "gone"
    eye = Eye(rig).go(40)
    assert rig.covered() == 100 and eye.worst <= 25


def test_stop_is_not_enlarged_after_the_retry_works(rig):
    """改止损先被说还在处理，同组成交 30、明细晚到，再改成功以后：还是 70，不放大到 100。"""
    bought(rig)
    o = rig.t.orders[held_stop(rig).oid]
    rig.ib.refuse_change["guard"] = (2102, "still being processed")
    rig.t.command(PID, "edit", token='{"low": 100.0, "high": 104.0, "dev": 0.4, "stop_low": 97.0, "stop_high": 106.0, "shares": 300, "end_ts": %d}' % rig.r.plan["end_ts"])
    rig.ib.book[o.oid].qty = rig.ib.pos = 70
    rig.ib.positions()
    rig.t.flush()
    rig.gw.pump(0)
    assert o.busy == 1 and o.qty == 70
    rig.ib.refuse_change.clear()
    for _ in range(20):
        rig.ib.now += 1
        rig.gw.pump(0)
        rig.settle()
        rig.ib._open(rig.ib.book[o.oid])
        rig.gw.pump(0)
        rig.settle()
        assert rig.ib.book[o.oid].qty <= 70, rig.ib.book[o.oid].qty
    assert rig.ib.book[o.oid].trigger == 97.0
