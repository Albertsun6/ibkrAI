"""只改截止时间：没成交的单在原单上改，不撤不新挂；没改成的退回撤了重挂。看的是假盈透收到的报文和它那边的单。

「盈透肯在原单上改时间、回报里带时间、过点作废」是假盈透的假设，真盈透要在模拟盘验证。
"""

import json
import random
from datetime import UTC, datetime

import pytest
from fakeib import CANCEL, T0, FakeIB, Rig, plan
from papertrader import live
from papertrader.runner import EDITABLE
from papertrader.store import Store
from test_live import ME

from ibkr_engine.grid.auto_trade import mark

PID = "p" * 32
OLD, LATE, SOON = T0 + 7200, T0 + 9000, T0 + 600
STAMP = {OLD: "20260106-17:00:00", LATE: "20260106-17:30:00", SOON: "20260106-15:10:00"}


BAD: list[tuple] = []


@pytest.fixture(autouse=True)
def never_early():
    """发单时的报错会被 ibapi 接住，当场断言不会红：先记下，测试完了再看。"""
    BAD.clear()
    yield
    assert not BAD


@pytest.fixture
def rig(tmp_path):
    return watched(Rig(Store(tmp_path)))


def watched(rig):
    """每收到一张单都查：进场单的作废时间不晚于它那张到点平仓的生效时间，不然刚买就会被平掉。"""
    place = rig.ib._place

    def check(r):
        place(r)
        for c in rig.ib.book.values():
            if c.gat and c.state == "live" and rig.ib.book[c.parent].state == "live" if c.parent else False:
                if rig.ib.book[c.parent].gtd > c.gat:
                    BAD.append((c.oid, rig.ib.book[c.parent].gtd, c.gat))

    rig.ib._place = check
    return rig


def real(tmp_path, ib=None):
    """实盘那套规则：断线、行情没了，已经挂着的都留着。模拟盘会撤，测不到断线后接着改。账号是编的。"""
    store = Store(tmp_path, "live")
    marks = " ".join(mark(plan(end_ts=e)) for e in (OLD, LATE, SOON))
    return watched(Rig(store, ib or FakeIB(accounts=ME, port=4001), port=4001, venue=live.Live(ME, lambda: {PID: marks})))


def edit(rig, **over):
    return rig.t.command(PID, "edit", token=json.dumps({**{k: rig.r.plan[k] for k in EDITABLE}, "held": rig.r.net, **over}))


def ends(rig, *kinds):
    return {x.gat or x.gtd for k in kinds for x in rig.live(k)}


def ids(rig, *kinds):
    return {x.oid for k in kinds or ("entry", "take", "guard", "clock") for x in rig.live(k)}


def kinds(rig, since):
    return [r.order.orderRef.rsplit("-", 1)[1] for r in rig.ib.sent[since:]]


def said(rig, what):
    return [json.loads(b) for (b,) in rig.store.conn.execute("SELECT body FROM sent WHERE what=?", (what,))]


def hold_100(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    assert rig.ib.pos == 100 == rig.covered()


# ---------- 正常 ----------
@pytest.mark.parametrize("zone", ["utc", "us"])
@pytest.mark.parametrize("end", [LATE, SOON])
@pytest.mark.parametrize("strategy", ["1", "2"])
def test_same_orders_new_time(tmp_path, strategy, end, zone):
    rig = watched(Rig(Store(tmp_path), plans=[plan(strategy=strategy)]))
    rig.ib.zone = zone
    rig.go()
    rig.wait(120, 102.0)  # 网格的四格也挂出来
    before, sent, wire = ids(rig), len(rig.ib.sent), len(rig.ib.wire)
    n = len(rig.live("entry"))
    assert n >= 4 and edit(rig, end_ts=end) == ""
    rig.wait(30, 102.0)
    assert ids(rig) == before and CANCEL not in rig.ib.wire[wire:]
    assert ends(rig, "entry", "clock") == {STAMP[end]}
    first, second = ("clock", "entry") if end == LATE else ("entry", "clock")
    assert sorted(kinds(rig, sent)) == sorted([first, second] * n)  # 止盈、止损一条都不发
    for e in rig.live("entry"):
        mine = [r.order for r in rig.ib.sent[sent:] if e.oid in (r.orderId, r.order.parentId)]
        assert [o.orderRef.rsplit("-", 1)[1] for o in mine] == [first, second]
        clock = next(o for o in mine if o.goodAfterTime)
        assert all(o.transmit for o in mine) and clock.parentId == e.oid and clock.ocaGroup == str(720000000 + e.oid) and clock.ocaType == 2
    assert not rig.r.holds and not said(rig, "not_moved")


def test_earlier_holds_even_if_we_drop(rig):
    rig.go()
    assert edit(rig, end_ts=SOON) == ""
    rig.wait(10, 102.0)
    rig.drop()
    rig.wait(SOON - T0 + 60, 102.0)
    rig.wait(20, 100.0)
    assert rig.ib.pos == 0 and not rig.live("entry")


def test_later_holds_even_if_we_drop(rig):
    hold_100(rig)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(10, 101.0)
    rig.drop()
    rig.wait(OLD - T0 + 120, 101.0)
    assert rig.ib.pos == 100 == rig.covered()
    rig.wait(LATE - OLD, 101.0)
    assert rig.ib.pos == 0


def test_price_sitting_on_the_level_keeps_its_place(rig):
    """价格正贴着挂单价、还没轮到成交：这时最不能撤。"""
    rig.go()
    rig.ib.cap = 0
    rig.bar(100.4)
    before, wire = ids(rig), len(rig.ib.wire)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(30, 100.4)
    assert ids(rig) == before and CANCEL not in rig.ib.wire[wire:]


def test_price_or_shares_changed_still_replaces(rig):
    rig.go()
    before = ids(rig, "entry")
    assert edit(rig, end_ts=LATE, shares=150) == ""
    rig.wait(20, 102.0)
    assert not before & ids(rig, "entry") and len(rig.live("entry")) == 6
    before = ids(rig, "entry")
    assert edit(rig, end_ts=SOON, stop_high=106.5) == ""  # 只动了卖出那头的止损，买入那头的截止也照旧撤了重挂
    rig.wait(20, 102.0)
    assert not before & ids(rig, "entry") and ends(rig, "entry", "clock") == {STAMP[SOON]}


# ---------- 盈透不肯 ----------
@pytest.mark.parametrize("end", [LATE, SOON])
@pytest.mark.parametrize("kind", ["entry", "clock"])
@pytest.mark.parametrize("no", [(201, "no"), (105, "Order being modified does not match original order."), (2102, "still being processed")])
def test_refused_falls_back_once(rig, no, kind, end):
    rig.go()
    before = ids(rig, "entry")
    rig.ib.refuse_change[kind] = no
    assert edit(rig, end_ts=end) == ""
    rig.wait(20, 102.0)
    assert len(rig.live("entry")) == 6 and not before & ids(rig, "entry")
    assert ends(rig, "entry", "clock") == {STAMP[end]} and len(rig.live("clock")) == 6
    assert not rig.r.holds and said(rig, "not_moved")
    sent = len(rig.ib.sent)
    rig.wait(60, 102.0)
    assert len(rig.ib.sent) == sent  # 不反复去撞


@pytest.mark.parametrize("kind", ["entry", "clock"])
def test_still_processing_is_tried_again(rig, kind):
    rig.go()
    before = ids(rig)
    rig.ib.refuse_change[kind] = (2102, "still being processed")
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    rig.gw.pump(0)
    if kind == "entry":
        rig.settle()
    assert said(rig, "error") and ends(rig, kind) == {STAMP[OLD]}
    rig.ib.refuse_change.clear()
    rig.wait(20, 102.0)
    assert ids(rig) == before and ends(rig, "entry", "clock") == {STAMP[LATE]} and not rig.r.holds


@pytest.mark.parametrize("end", [LATE, SOON])
@pytest.mark.parametrize("kind", ["entry", "clock"])
def test_silence_is_not_a_yes(rig, kind, end):
    """收了修改，不改也不吭声：没有报错不等于改好了。"""
    rig.go()
    rig.ib.deaf = {kind}
    before = ids(rig, "entry")
    assert edit(rig, end_ts=end) == ""
    rig.wait(5, 102.0)
    assert ids(rig, "entry") == before
    rig.wait(30, 102.0)
    assert not before & ids(rig, "entry") and ends(rig, "entry", "clock") == {STAMP[end]} and not rig.r.holds


def test_refused_a_little_late(rig):
    """先回报了新的时间，几秒后又说不行。"""
    rig.go()
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    e = rig.live("entry")[0]
    e.gtd = STAMP[OLD]
    rig.gw.error(e.oid, 0, 201, "no", "")
    rig.wait(20, 102.0)
    assert e.state == "dead" and len(rig.live("entry")) == 6 and ends(rig, "entry", "clock") == {STAMP[LATE]} and not rig.r.holds


def test_fallback_waits_for_a_passed_level(rig):
    rig.go()
    rig.ib.cap, rig.ib.refuse_change["entry"] = 0, (201, "no")
    rig.bar(100.4)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(20, 100.3)
    assert sorted(x.price for x in rig.live("entry") if x.side > 0) == [100.0, 100.2]
    rig.wait(10, 101.0)
    assert sorted(x.price for x in rig.live("entry") if x.side > 0) == [100.0, 100.2, 100.4]


# ---------- 回报里读不出时间 ----------
@pytest.mark.parametrize("zone", ["none", "bare"])
def test_unreadable_time(rig, zone):
    """没成交的退回撤了重挂；手里的到点单照旧当改好了，不去撤它。"""
    hold_100(rig)
    rig.ib.zone = zone
    held = {x.oid for x in rig.ib.active() if x.gat}
    before = ids(rig, "entry")
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(40, 101.0)
    assert not before & ids(rig, "entry") and ends(rig, "entry", "clock") == {STAMP[LATE]}
    assert held <= ids(rig, "clock") and rig.covered() == 100 and not rig.r.holds
    sent = len(rig.ib.sent)
    rig.wait(60, 101.0)
    assert len(rig.ib.sent) == sent


# ---------- 手里已有持仓 ----------
@pytest.mark.parametrize("how", ["refuse", "deaf"])
@pytest.mark.parametrize("oca_all", [False, True, "止损先"])
def test_held_clock_never_fires_at_the_old_time(rig, how, oca_all):
    hold_100(rig)
    rig.ib.oca_all = oca_all
    old = {x.oid for x in rig.ib.active() if x.gat}
    if how == "refuse":
        rig.ib.refuse_change["clock"] = (201, "no")
    else:
        rig.ib.deaf = {"clock"}
    assert edit(rig, end_ts=LATE) == ""
    for _ in range(12):
        rig.bar(101.0)
        assert rig.ib.pos == 100 == rig.covered()
    assert not old & ids(rig, "clock") and {x.gat for x in rig.ib.active() if x.gat} == {STAMP[LATE]}
    assert not rig.r.holds and sorted(x.type for x in rig.ib.active() if x.side < 0 and rig.t.orders[x.oid].book == "b0") == ["LMT", "MKT", "STP LMT"]
    rig.drop()
    rig.wait(OLD - T0 + 60, 101.0)
    assert rig.ib.pos == 100 == rig.covered()


def test_editing_again_and_again_with_oca_all(rig):
    """三档都在手里，盈透每次都不肯改、撤一张又同组全撤：不算「止盈止损单反复被撤」。"""
    rig.go()
    rig.ib.oca_all = True
    rig.ib.refuse_change["clock"] = (201, "no")
    rig.bar(100.0)
    rig.wait(20, 101.0)
    assert rig.ib.pos == 300
    for end in (LATE, LATE + 60, LATE + 120, LATE + 180):
        assert edit(rig, end_ts=end) == ""
        rig.wait(15, 101.0)
        assert rig.ib.pos == 300 == rig.covered() and not rig.r.holds, end


def test_trickling_profit_does_not_hold_it_up(rig):
    """止盈每 5 秒成交一股，改截止也要马上发出去，不能拖到旧的截止。"""
    hold_100(rig)
    rig.wait(OLD - 60 - rig.ts, 101.0)
    rig.ib.cap = 1
    rig.bar(103.6)
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    left = rig.r.pos["b0"]
    assert 0 < left < 100
    held = [x for x in rig.ib.active() if x.gat and x.side < 0]
    assert [(x.gat, x.qty - x.filled) for x in held] == [(STAMP[LATE], left)]
    for _ in range(20):
        rig.bar(103.6)
    assert rig.r.pos["b0"] > 0 and rig.r.net == rig.ib.pos


def test_new_deadline_does_not_wait_for_an_unmoved_clock(rig):
    hold_100(rig)
    o = next(o for o in rig.r.open(rig.t) if o.kind == "clock" and rig.t.orders[o.parent].filled)
    rig.r.plan["end_ts"] = int(rig.ib.now)
    assert o.after == OLD and not rig.r._clocks_at_work(rig.t)
    o.after = rig.r.plan["end_ts"]
    assert rig.r._clocks_at_work(rig.t)


# ---------- 途中成交 ----------
@pytest.mark.parametrize("deaf", [set(), {"clock"}, {"entry"}])
@pytest.mark.parametrize("cap", [40, 10**9])
@pytest.mark.parametrize("end", [LATE, SOON])
def test_filled_halfway(rig, end, cap, deaf):
    rig.go()
    rig.ib.deaf, rig.ib.cap = deaf, cap
    assert edit(rig, end_ts=end) == ""
    rig.t.flush()
    rig.ib.trade(100.4)  # 改到一半，盈透那边成交了，消息还没来
    rig.gw.pump(0)
    rig.ib.cap = 10**9
    got = rig.ib.pos
    for _ in range(12):
        rig.bar(101.0)
        assert rig.ib.pos == got == rig.covered() == rig.r.net
    assert got == min(cap, 100) and not rig.r.holds
    assert ends(rig, "clock", "entry") == {STAMP[end]}
    rig.wait(end - rig.ts - 5, 101.0)
    assert rig.ib.pos == got
    rig.wait(30, 101.0)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


# ---------- 评审找出来的 ----------
@pytest.mark.parametrize("after", [0, 5, 10, 20])
@pytest.mark.parametrize("kind", ["entry", "clock", "guard"])
@pytest.mark.parametrize("why", ["", "margin"])
def test_cancelled_elsewhere_still_stops(rig, after, kind, why):
    """改完截止不久，有人在盈透软件里撤了一张、或盈透带着原因撤了：照旧停开新仓，不能自己又挂回去。"""
    rig.go()
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    rig.wait(after, 102.0)
    x = rig.live(kind)[0]
    if why:
        x.state = "dead"
        rig.gw.error(x.oid, 0, 201, "Order rejected - reason:margin", "")
        rig.gw.orderStatus(x.oid, "Cancelled", 0, 0, 0.0, 0, 0, 0.0, 75, "", 0.0)
    else:
        rig.ib.kill(x)
    rig.wait(20, 102.0)
    if why and after <= 5 and kind != "guard":  # 刚改完就被拒，算这次没改成
        assert len(rig.live("entry")) == 6
    else:
        assert "trouble" in rig.r.holds and not rig.live("entry")


def test_cancelled_elsewhere_without_quotes(tmp_path):
    rig = real(tmp_path)
    rig.go()
    rig.ib.now += 20
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    rig.ib.kill(rig.live("entry")[0])
    rig.settle()
    assert "trouble" in rig.r.holds


@pytest.mark.parametrize("oca_all", [True, "止损先"])
@pytest.mark.parametrize("step", range(16))
def test_price_hits_the_stop_while_swapping_the_clock(rig, oca_all, step):
    """换到点单、同组连带撤掉的那一下，消息一条一条到，价格在任何一步穿过止损，都不能平过头。"""
    hold_100(rig)
    assert rig.t.command(PID, "hold") == ""
    rig.settle()
    rig.ib.oca_all, rig.ib.refuse_change["clock"] = oca_all, (201, "no")
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    for _ in range(step):
        if rig.gw.inbox.empty():
            break
        fn, args = rig.gw.inbox.get_nowait()
        fn(*args)
        rig.t.flush()
    rig.ib.trade(97.9)
    assert rig.ib.pos in (0, 100)
    rig.wait(30, 97.9)
    assert rig.ib.pos == 0


def test_shares_on_the_way_when_the_clock_moves(rig):
    """止盈成交 30 股、明细只到了 10 股时改截止：到点单不能改大，断线到点也不平过头。"""
    hold_100(rig)
    take = next(x for x in rig.ib.active() if x.ref.endswith("take"))
    rig.ib.cap = 10
    rig.ib.trade(103.6)
    rig.gw.pump(0)
    rig.ib.slow, rig.ib.cap = True, 20
    rig.ib.trade(103.6)
    late, rig.ib.late, rig.ib.slow = rig.ib.late, [], False
    for name, args in late:
        if name == "orderStatus" and args[0] == take.oid:
            getattr(rig.gw, name)(*args)
    rig.gw.pump(0)
    held = rig.r.pos["b0"]
    assert edit(rig, end_ts=LATE) == ""  # 取消保证金硬拦截后往后改也不再因等重算拦截
    rig.t.flush()
    rig.gw.pump(0)
    clock_late = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    assert clock_late.gat == STAMP[LATE] and clock_late.qty - clock_late.filled == 70
    assert edit(rig, end_ts=SOON, held=None) == ""  # 往前改同样不能改大到点单
    rig.t.flush()
    clock = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    assert held == 90 and clock.gat == STAMP[SOON] and clock.qty - clock.filled == 70


def test_too_big_clock_shrinks_before_the_deadline(rig):
    """盈透一声没吭就又成交了几股，改时间时数量偏大：止盈一直零碎成交也要改回来。"""
    hold_100(rig)
    rig.ib.cap = 1
    rig.bar(103.6)
    rig.ib.slow = True
    rig.ib.cap = 3
    rig.ib.trade(103.6)
    assert edit(rig, end_ts=SOON) == ""
    rig.t.flush()
    rig.ib.slow = False
    rig.ib.deliver()
    rig.gw.pump(0)
    rig.ib.cap = 1
    low = 100
    for _ in range(6):
        rig.bar(103.6)
        clock = next(x for x in rig.ib.active() if x.gat and rig.t.orders[x.oid].book == "b0")
        low = min(low, clock.qty - clock.filled - rig.r.pos["b0"])
    assert low == 0 == clock.qty - clock.filled - rig.r.pos["b0"]


def test_warns_again_after_a_swap(rig):
    """换过到点单的那组，后来止损反复被别处撤掉，照样要停下来提醒。"""
    hold_100(rig)
    rig.ib.refuse_change["clock"] = (201, "no")
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(20, 101.0)
    assert not rig.r.holds
    for _ in range(12):
        rig.ib.kill(next(x for x in rig.ib.active() if x.trigger and x.side < 0))
        rig.settle()
    assert "反复被撤" in rig.r.holds["trouble"]


def test_reason_arrives_after_it_is_back(tmp_path):
    """旧截止到了作废，已经重新挂上，原因才到：新挂的不受影响。"""
    rig = real(tmp_path)
    rig.go()
    rig.ib.deaf = {"entry"}
    rig.wait(OLD - 60 - rig.ts, 102.0)
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    e = rig.live("entry")[0]
    rig.drop()
    rig.wait(120, 102.0)
    rig.connect()
    rig.wait(30, 102.0)
    before = ids(rig, "entry")
    assert len(before) == 6 and e.oid not in before and not rig.t.orders[e.oid].ending
    rig.ib.cap = 0
    rig.bar(e.price)  # 价格正贴着这一档
    rig.gw.error(e.oid, 0, 202, "Order Canceled - reason:expired", "")
    rig.settle()
    assert ids(rig, "entry") == before and not rig.r.holds


@pytest.mark.parametrize("kind", ["entry", "clock"])
@pytest.mark.parametrize("end", [LATE, SOON])
def test_still_processing_after_a_yes(tmp_path, kind, end):
    """先回报成新的时间，又说 2102 没改：两秒后再改一次，单号不变。盈透那边的时间是测试拨回去的，不查先后。"""
    rig = Rig(Store(tmp_path))
    rig.go()
    before = ids(rig)
    assert edit(rig, end_ts=end) == ""
    rig.settle()
    for x in rig.live(kind):
        setattr(x, "gtd" if kind == "entry" else "gat", STAMP[OLD])
        rig.gw.error(x.oid, 0, 2102, "still being processed", "")
    rig.wait(15, 102.0)
    assert ids(rig) == before and ends(rig, "entry", "clock") == {STAMP[end]} and not rig.r.holds
    again = LATE + 300 if end == LATE else SOON + 60  # 再改一次又遇到一回，还是先重试，不是直接撤
    assert edit(rig, end_ts=again) == ""
    rig.ib.refuse_change["clock"] = (2102, "still being processed")
    rig.t.flush()
    rig.gw.pump(0)
    rig.t.flush()
    rig.gw.pump(0)
    rig.ib.refuse_change.clear()
    rig.wait(15, 102.0)
    assert ids(rig) == before and len(ends(rig, "entry", "clock")) == 1


def test_changes_back_later(rig):
    """确认过、过了一阵又回报旧时间：不能当没看见。"""
    hold_100(rig)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(40, 101.0)
    for x in rig.ib.book.values():
        if x.state == "live" and x.gat:
            x.gat = STAMP[OLD]
    rig.wait(40, 101.0)
    assert ends(rig, "clock") == {STAMP[LATE]} and rig.covered() == 100 and not rig.r.holds


def test_error_long_after_is_a_new_one(rig):
    """早就改好了，后来的错误和改截止无关：照旧停开新仓。"""
    rig.go()
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    rig.ib.now += 7
    rig.gw.error(rig.live("entry")[0].oid, 0, 201, "margin", "")
    rig.gw.pump(0)
    assert "margin" in rig.r.holds["trouble"]


# ---------- 第二轮评审 ----------
def status_first(rig, price, cap):
    """成交了一部分：状态先到，成交明细压在手里还给测试。"""
    rig.ib.slow, rig.ib.cap = True, cap
    rig.ib.trade(price)
    late, rig.ib.late, rig.ib.slow, rig.ib.cap = rig.ib.late, [], False, 0
    for name, args in late:
        if name in ("orderStatus", "openOrder"):
            getattr(rig.gw, name)(*args)
    return [m for m in late if m[0] not in ("orderStatus", "openOrder")]


def beat(rig, sec=1.0):
    """盈透每条回话要过一拍才到，两边谁也不等谁。"""
    rig.ib.slow = True
    rig.t.tick()
    rig.t.flush()
    rig.gw.pump(0)
    rig.ib.now += sec
    rig.ib.slow = False
    rig.ib.deliver()


@pytest.mark.parametrize("no", [None, (201, "no"), (105, "x"), (2102, "w")])
@pytest.mark.parametrize("cap", [40, 60])
def test_clock_fills_in_pieces_at_the_deadline(rig, cap, no):
    """到点单分几次成交，状态比明细先到：它正在成交就不去改它，更不能另发平仓单平成反方向。"""
    hold_100(rig)
    assert edit(rig, end_ts=SOON) == ""
    rig.wait(SOON - 5 - rig.ts, 101.0)
    if no:
        rig.ib.refuse_change["clock"] = no
    sent, rig.ib.cap = len(rig.ib.sent), cap
    for _ in range(10):
        rig.bar(101.0)
        assert rig.ib.pos >= 0
    assert rig.ib.pos == 0 and "clock" not in kinds(rig, sent)


def test_clock_is_left_alone_once_it_is_due(rig):
    """到点以后，数量看着偏大也不改：盈透正在成交它。"""
    hold_100(rig)
    assert edit(rig, end_ts=SOON) == ""
    rig.wait(SOON - 5 - rig.ts, 101.0)
    sent, rig.ib.cap = len(rig.ib.sent), 0
    rig.ib.now = SOON + 1.0
    x = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    x.qty += 5
    rig.ib._open(x)
    rig.gw.pump(0)
    rig.t.tick()
    rig.t.flush()
    assert "clock" not in kinds(rig, sent)


def test_profit_reported_before_its_details(rig):
    """止盈成交 40 股、明细晚到：到点单不能在 60 和 100 之间来回改。"""
    hold_100(rig)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(60, 101.0)
    clock, sent = next(x.oid for x in rig.ib.active() if x.gat and x.side < 0), len(rig.ib.sent)
    late = status_first(rig, 103.6, 40)
    for _ in range(30):
        beat(rig, 0.1)
    assert {int(r.order.totalQuantity) for r in rig.ib.sent[sent:] if r.orderId == clock} <= {60} and len(rig.ib.sent) - sent < 6
    for name, args in late:
        getattr(rig.gw, name)(*args)
    rig.wait(20, 101.0)
    x = rig.ib.book[clock]
    assert x.state == "live" and x.qty - x.filled == 60 == rig.covered() == rig.r.pos["b0"]


def test_new_clock_leaves_out_shares_on_the_way(rig):
    """换新的到点单时，止盈已经成交 40 股、明细还没到：新的只挂 60 股。"""
    hold_100(rig)
    rig.ib.refuse_change["clock"] = (201, "no")
    status_first(rig, 103.6, 40)
    old = next(x.oid for x in rig.ib.active() if x.gat and x.side < 0)
    assert edit(rig, end_ts=LATE) == ""
    for _ in range(12):
        beat(rig)
    x = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    assert x.oid != old and x.gat == STAMP[LATE] and x.qty - x.filled == 60


def test_too_big_clock_shrinks_while_filling_every_second(rig):
    """止盈每秒成交一股、一直不停：偏大的到点单照样要改小。"""
    hold_100(rig)
    clock = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(20, 101.0)
    rig.ib.cap, low = 1, 9
    for i in range(20):
        if i == 3:
            rig.ib.book[clock.oid].qty += 5  # 盈透那边比手里多出 5 股
        rig.ib.trade(103.6)
        rig.gw.pump(0)
        rig.ib.now += 1
        rig.t.tick()
        rig.t.flush()
        rig.gw.pump(0)
        x = rig.ib.book[clock.oid]
        low = min(low, x.qty - x.filled - rig.r.pos["b0"]) if i > 5 else 9
    assert low == 0 < rig.r.pos["b0"]


@pytest.mark.parametrize("first", ["stop", "clock"])
def test_stop_comes_back_when_a_cancel_is_never_answered(rig, first):
    """撤单一直没回音时，止损不能一直等它；也不能用还有单正在撤的旧组名补。"""
    hold_100(rig)
    rig.ib.refuse_change["clock"], rig.ib.hang_cancel = (201, "no"), True
    old = {x.ref.rsplit("-", 1)[1]: x for x in rig.ib.active() if x.side < 0}
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    rig.ib.kill(old["guard"])
    rig.gw.pump(0)
    if first == "clock":
        rig.t.flush()
        rig.ib.kill(old["clock"])
    sent = len(rig.ib.sent)
    rig.wait(10, 101.0)
    assert rig.covered() == 100 == rig.ib.pos and not rig.r.job and not rig.r.holds
    assert not [r for r in rig.ib.sent[sent:] if r.order.ocaGroup and r.order.ocaGroup == old["take"].oca]


def test_waits_a_moment_before_reusing_the_group(rig):
    """旧到点单撤掉的消息先到，同组的过一会才跟着没：这几秒不往旧组里补单，补了会被拒。"""
    hold_100(rig)
    rig.ib.refuse_change["clock"], rig.ib.hang_cancel = (201, "no"), True
    old = {x.ref.rsplit("-", 1)[1]: x for x in rig.ib.active() if x.side < 0}
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    sent = len(rig.ib.sent)
    rig.ib.kill(old["clock"])
    rig.settle()
    assert not kinds(rig, sent)
    rig.ib.spent.add(old["take"].oca)
    rig.ib.kill(old["take"])
    rig.ib.kill(old["guard"])
    rig.ib.hang_cancel = False
    rig.wait(10, 101.0)
    assert rig.covered() == 100 == rig.ib.pos and {x.gat for x in rig.ib.active() if x.gat} == {STAMP[LATE]} and not rig.r.holds


def test_still_processing_only_tries_once_more(tmp_path):
    """每次都先说改好了、又说 2102 没改：同一个截止只多试一次，再不行就换新的。"""
    rig = Rig(Store(tmp_path))
    hold_100(rig)
    old = next(x for x in rig.ib.active() if x.gat and x.side < 0).oid
    sent = len(rig.ib.sent)
    assert edit(rig, end_ts=LATE) == ""
    for _ in range(6):
        rig.settle()
        x = rig.ib.book[old]
        if x.state == "live" and x.gat == STAMP[LATE]:
            x.gat = STAMP[OLD]
            rig.gw.error(old, 0, 2102, "still being processed", "")
        rig.bar(101.0)
    rig.wait(10, 101.0)
    assert len([r for r in rig.ib.sent[sent:] if r.orderId == old]) == 2 and rig.ib.book[old].state == "dead"
    assert {x.gat for x in rig.ib.active() if x.gat} == {STAMP[LATE]} and rig.covered() == 100 and not rig.r.holds


def test_quantity_refused_later_is_not_about_the_time(rig):
    """截止早改好了，后来改数量被拒：是真的被拒，照旧停开新仓。"""
    hold_100(rig)
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    clock = next(x.oid for x in rig.ib.active() if x.gat and x.side < 0)
    rig.ib.now += 6
    rig.ib.refuse_change["clock"] = (201, "margin")
    rig.t.change(rig.t.orders[clock], qty=90)
    rig.t.flush()
    rig.gw.pump(0)
    assert "margin" in rig.r.holds["trouble"] and rig.ib.book[clock].state == "live"


def test_grace_starts_when_it_is_confirmed(tmp_path):
    """确认晚到 8 秒，再过 3 秒又说没改成：还在观察期里，换新的，不停开新仓。"""
    rig = Rig(Store(tmp_path))
    rig.go()
    rig.ib.deaf = {"clock"}
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    rig.ib.now += 8
    rig.ib.deaf = set()
    x = rig.live("clock")[0]
    x.gat = STAMP[LATE]
    rig.ib._open(x)
    rig.gw.pump(0)
    rig.ib.now += 3
    rig.gw.error(x.oid, 0, 201, "no", "")
    rig.gw.pump(0)
    assert rig.t.orders[x.oid].stuck and not rig.r.holds


@pytest.mark.parametrize("why", ["", "margin"])
def test_refusal_just_before_the_old_deadline(tmp_path, why):
    """旧截止前 3 秒进场单没了：没原因算到点作废，盈透说了是保证金不够就要停下来提醒。"""
    rig = real(tmp_path)
    rig.go()
    rig.wait(OLD - 60 - rig.ts, 102.0)
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()  # 到点单先改
    for f in rig.t.feeds.values():
        f.bar_at = 0.0  # 行情没了，进场单先不改
    rig.gw.pump(0)
    e = rig.live("entry")[0]
    rig.ib.now = OLD - 3.0
    rig.t.tick()
    rig.t.flush()
    o = rig.t.orders[e.oid]
    assert o.until == OLD and not o.ending and e.state == "live"
    rig.gw.orderStatus(e.oid, "Cancelled", 0, 100, 0.0, 0, 0, 0.0, rig.t.venue.client_id, "", 0.0) if not why else rig.gw.error(e.oid, 0, 202, f"Order Canceled - reason:{why}", "")
    rig.gw.pump(0)
    assert ("margin" in rig.r.holds.get("trouble", "")) == bool(why)


def test_old_time_then_no_time(rig):
    """先回报的是旧时间，后来的回报读不出时间：不能当改好了。"""
    hold_100(rig)
    rig.ib.deaf = {"clock"}
    old = next(x for x in rig.ib.active() if x.gat and x.side < 0)
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    rig.ib._open(old)
    rig.gw.pump(0)
    rig.ib.zone = "none"
    rig.ib.now += 7
    rig.ib._open(old)
    rig.gw.pump(0)
    rig.wait(20, 101.0)
    assert old.state == "dead" and {x.gat for x in rig.ib.active() if x.gat} == {STAMP[LATE]} and rig.covered() == 100


def test_second_edit_refused_goes_back_to_the_first(rig):
    """连改两次、第二次被拒：退回的是第一次的时间，不是最早的。"""
    rig.go()
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    e = rig.t.orders[rig.live("entry")[0].oid]
    assert e.until == LATE == e.seen
    assert edit(rig, end_ts=SOON) == ""
    assert e.before["until"] == LATE


# ---------- 断线、重启 ----------
@pytest.mark.parametrize("restart", [False, True])
def test_old_deadline_passes_while_away(tmp_path, restart):
    """只改好到点单就断了，进场单在旧截止作废：回来重新挂上，不算意外撤单。"""
    a = real(tmp_path)
    a.go()
    a.ib.deaf = {"entry"}
    a.wait(OLD - 60 - a.ts, 102.0)
    assert edit(a, end_ts=LATE) == ""
    a.settle()
    a.drop()
    a.wait(120, 102.0)
    assert not a.live("entry")
    a.ib.deaf = set()
    b = a
    if restart:
        b = real(tmp_path, a.ib)
        b.ts, b.ib.now = a.ts, float(a.ts)
    else:
        a.connect()
    b.wait(30, 102.0)
    assert len(b.live("entry")) == 6 and ends(b, "entry", "clock") == {STAMP[LATE]} and not b.r.holds


@pytest.mark.parametrize("lost", [True, False])
@pytest.mark.parametrize("restart", [True, False])
@pytest.mark.parametrize("end", [LATE, SOON])
def test_dropped_right_after_sending(tmp_path, end, restart, lost):
    """发出去就断了：回来看盈透那边到底改没改。"""
    a = real(tmp_path)
    a.go()
    before = ids(a, "entry")
    a.ib.deaf, a.ib.mute = ({"entry", "clock"} if lost else set()), True
    assert edit(a, end_ts=end) == ""
    a.t.flush()
    a.drop()
    a.ib.deaf = set()
    a.wait(30, 102.0)
    b = a
    if restart:
        b = real(tmp_path, a.ib)
        b.ts, b.ib.now = a.ts, float(a.ts)
    else:
        a.connect()
    b.wait(30, 102.0)
    assert len(b.live("entry")) == 6 and ends(b, "entry", "clock") == {STAMP[end]} and not b.r.holds
    if lost or end == LATE:  # 往前改、只改好一半的，重连那几秒没有现价，直接撤了重挂
        assert (before == ids(b, "entry")) is not lost


def test_line_already_dead_when_sending(tmp_path):
    """连接已断、程序还不知道：不算被拒，连上再改。"""
    rig = real(tmp_path)
    rig.go()
    before = ids(rig)
    rig.gw.client.conn.up = False
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    rig.drop()
    rig.connect()
    rig.wait(20, 102.0)
    assert ids(rig) == before and ends(rig, "entry", "clock") == {STAMP[LATE]} and not rig.r.holds


# ---------- 连着改、改到一半别的事来了 ----------
@pytest.mark.parametrize("ends_", [(LATE, SOON), (SOON, LATE), (LATE, OLD), (LATE, OLD + 600), (SOON, OLD, LATE)])
@pytest.mark.parametrize("gap", [1, 2])
def test_twice_in_a_row(rig, ends_, gap):
    rig.go()
    before = ids(rig)
    for end in ends_:
        assert edit(rig, end_ts=end) == ""
        rig.t.flush()  # 每条指令办完就发，见 __main__.App.commands
        if gap == 2:
            rig.gw.pump(0)
    rig.wait(30, 102.0)
    assert ids(rig) == before and len({*ends(rig, "entry", "clock")}) == 1 and not rig.r.holds
    o = next(o for o in rig.r.open(rig.t) if o.kind == "entry")
    assert o.until == ends_[-1] and o.seen in (0, o.until)  # 0：一次都没发出去就改回来了


def test_then_the_price_changes(rig):
    rig.go()
    before = ids(rig, "entry")
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    assert edit(rig, low=99.0, stop_low=97.0) == ""
    rig.wait(30, 102.0)
    assert not before & ids(rig, "entry") and ends(rig, "entry", "clock") == {STAMP[LATE]}
    assert min(x.price for x in rig.live("entry")) == 99.0 and {x.trigger for x in rig.live("guard")} == {97.0, 106.0}


@pytest.mark.parametrize("action", ["hold", "flat"])
def test_then_stopped(rig, action):
    hold_100(rig)
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    assert rig.t.command(PID, action) == ""
    rig.wait(30, 101.0)
    assert not rig.live("entry") and rig.ib.pos == (100 if action == "hold" else 0) == rig.covered()


@pytest.mark.parametrize("end", [LATE, SOON])
def test_quotes_stop_right_after(tmp_path, end):
    """实盘：改截止排着队，行情正好没了。盈透那边还活着的单，不能被记成没了。"""
    rig = real(tmp_path)
    rig.go()
    assert len(rig.live("entry")) == 6
    assert edit(rig, end_ts=end) == ""
    rig.ib.now += 20
    rig.ts += 20
    for _ in range(3):
        rig.t.flush()
        rig.gw.pump(0)
        rig.t.tick()
    known = {o.oid for o in rig.r.open(rig.t)}
    assert ids(rig) <= known
    rig.settle()
    assert end == LATE or not rig.live("entry")  # 往前改的，行情没回来也要先撤，不能活过新截止
    rig.wait(30, 102.0)
    assert len(rig.live("entry")) == 6 and ends(rig, "entry", "clock") == {STAMP[end]}


def test_no_quotes_and_earlier(tmp_path):
    """没有现价又往前改：在原单上改不了，马上撤，不能活过新截止。"""
    rig = real(tmp_path)
    rig.go()
    rig.ib.now += 20
    assert edit(rig, end_ts=SOON) == ""
    rig.settle()
    assert not rig.live("entry") and not rig.r.holds


def test_held_clock_waits_for_the_first_answer(rig):
    """手里的到点单连着改两次：第一次有了回音才发第二次，不然被拒时不知道盈透那边是哪个时间。"""
    hold_100(rig)
    clock = next(o for o in rig.r.open(rig.t) if o.kind == "clock" and o.book == "b0")
    assert edit(rig, end_ts=LATE) == ""
    rig.t.flush()
    sent = len([x for x in rig.ib.sent if x.orderId == clock.oid])
    assert edit(rig, end_ts=LATE + 60) == ""
    rig.t.flush()
    assert len([x for x in rig.ib.sent if x.orderId == clock.oid]) == sent and clock.before["after"] == OLD
    rig.wait(15, 101.0)
    assert clock.after == clock.seen == LATE + 60 and rig.live("clock") and not rig.r.holds


def test_no_quotes_until_the_old_deadline(tmp_path):
    """没有现价，改不了进场单，拖到旧截止前 10 秒：撤掉，不能让它这时成交、马上又被旧的到点单平掉。"""
    rig = real(tmp_path)
    rig.go()
    rig.wait(OLD - 60 - rig.ts, 102.0)
    before = ids(rig)
    rig.ib.now += 20
    assert edit(rig, end_ts=LATE) == ""
    rig.settle()
    assert ids(rig) == before
    rig.ib.now = OLD - 8.0
    rig.settle()
    assert not rig.live("entry") and not rig.r.holds


def test_old_books_still_load(tmp_path):
    a = Rig(Store(tmp_path))
    hold_100(a)
    for o in a.t.orders.values():
        for k in ("seen", "stuck", "again"):
            o.__dict__.pop(k)
    a.r.__dict__.pop("only_end")
    a.store.save(a.t)
    a.drop()
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    b.wait(10, 101.0)
    before = ids(b)
    assert edit(b, end_ts=LATE) == ""
    b.wait(20, 101.0)
    assert ids(b) == before and ends(b, "entry", "clock") == {STAMP[LATE]}


def test_what_the_broker_said_is_kept(rig):
    rig.ib.zone = "us"
    rig.go()
    assert edit(rig, end_ts=LATE) == ""
    rig.wait(20, 102.0)
    assert {x["got"] for x in said(rig, "end")} >= {"20260106 12:30:00 US/Eastern"}
    assert {x["end"] for x in said(rig, "place") if "clock" in x["ref"]} == {OLD, LATE}


# ---------- 乱来 ----------
@pytest.mark.parametrize("seed", range(12))
def test_anything_can_go_wrong(tmp_path, seed):
    """随机改截止、随机不肯改、不吭声、断线、零碎成交：到最后的截止之前不被平掉，持仓都有止损，最后清零。"""
    rnd = random.Random(seed)
    rig = watched(Rig(Store(tmp_path)))
    rig.go()
    end, down, bare = OLD, 0, 0
    while rig.ts < T0 + 1500:
        rig.ib.refuse_change = {k: rnd.choice([(201, "no"), (2102, "wait")]) for k in ("entry", "clock") if rnd.random() < 0.2}
        rig.ib.deaf = {k for k in ("entry", "clock") if rnd.random() < 0.2}
        rig.ib.cap = rnd.choice([7, 40, 10**9])
        rig.ib.oca_all = rnd.random() < 0.3
        if down:
            down -= 1
            if not down:
                rig.connect()
        elif rnd.random() < 0.05:
            rig.drop()
            down = 3
        elif rnd.random() < 0.2:
            end = T0 + 1500 + 60 * rnd.randint(2, 60)
            assert edit(rig, end_ts=end) == ""
        rig.bar(rnd.choice([101.0, 102.0, 103.0, 100.4, 103.6]))
        assert rig.r.net == rig.ib.pos or down
        bare = 0 if down or rig.covered() >= abs(rig.ib.pos) else bare + 1
        assert bare <= 1  # 最多一根线（5 秒）没有止损
        assert not any(k == "close" for k in kinds(rig, 0)), rig.r.holds
        assert not [e for e in rig.ib.execs if rig.t.orders[e[0]].kind == "clock"]
    rig.ib.refuse_change, rig.ib.deaf, rig.ib.oca_all, rig.ib.cap = {}, set(), False, 10**9
    if down:
        rig.connect()
    rig.wait(60, 102.0)
    at = datetime.fromtimestamp(end, UTC).strftime("%Y%m%d-%H:%M:%S")
    assert rig.covered() == abs(rig.ib.pos) and ends(rig, "clock", "entry") <= {at} and (rig.live("clock") or rig.r.holds)
    rig.wait(end - rig.ts + 60, 102.0)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"
