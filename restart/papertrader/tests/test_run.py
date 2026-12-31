"""一条计划从头跑到尾，中间出各种意外。每条都看假盈透那边真实的单和持仓，不看程序自己的说法。"""

import json
from decimal import Decimal

import pytest
from fakeib import T0, FakeIB, Rig, plan
from ibapi.message import OUT
from papertrader.store import Store


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def test_places_both_sides_with_stops(rig):
    rig.go()
    es, gs = rig.live("entry"), rig.live("guard")
    assert sorted(x.price for x in es) == [100.0, 100.2, 100.4, 103.6, 103.8, 104.0]
    assert len(gs) == 6 and {x.trigger for x in gs} == {98.0, 106.0}
    pair = {x.oid: x.price for x in es}
    assert sorted((pair[x.parent], x.price) for x in rig.live("take")) == [  # 止盈在对面同一档
        (100.0, 104.0), (100.2, 103.8), (100.4, 103.6), (103.6, 100.4), (103.8, 100.2), (104.0, 100.0)]
    cs = rig.live("clock")
    assert len(cs) == 6 and all(x.type == "MKT" and x.gat == "20260106-17:00:00" and x.tif == "GTC" for x in cs)
    for e in es:  # 三张一组，和进场单一起放行
        group = {x.oca for x in rig.ib.book.values() if x.parent == e.oid}
        assert len(group) == 1 and all(group)
    flags = [m.order.transmit for m in rig.ib.sent]
    assert flags == [False, False, False, True] * 6  # 最后一张才放行，进场单不会先单独生效
    assert len({x.oca for x in rig.ib.book.values() if x.oca}) == 6
    assert all(x.tif == "GTD" and x.gtd == "20260106-17:00:00" and x.rth for x in es)
    assert all(x.tif == "GTC" and x.type == "STP LMT" and x.parent for x in gs)
    assert not any(x.account != "DU0000001" for x in rig.ib.book.values())


@pytest.mark.parametrize("start", [104.1, 104.5, 107.0])  # 开始时现价在最高价外面、连止损都过了
def test_levels_already_passed_wait_until_price_comes_back(rig, start):
    rig.go(start)
    passed = [x for x in (103.6, 103.8, 104.0) if x <= start]
    assert rig.ib.pos == 0 and not rig.ib.execs
    assert sorted(x.price for x in rig.live("entry")) == sorted({100.0, 100.2, 100.4, 103.6, 103.8, 104.0} - set(passed))
    rig.wait(30, start)
    assert rig.ib.pos == 0 and rig.r.state == "运行"
    assert "回来再挂" in rig.t.view()["plans"]["p" * 32]["why"]
    rig.wait(10, 103.0)
    assert sorted(x.price for x in rig.live("entry")) == [100.0, 100.2, 100.4, 103.6, 103.8, 104.0]
    rig.wait(10, 103.7)
    assert rig.ib.pos == -100 == -rig.covered()
    assert "回来再挂" not in rig.t.view()["plans"]["p" * 32]["why"]


SELLS, BUYS = [103.6, 103.8, 104.0], [100.4, 100.2, 100.0]
START_AT = [(102.0, 0), (103.6, 1), (103.9, 2), (104.0, 3), (100.4, 1), (100.1, 2), (100.0, 3)]  # 现价、越过几档


def entries(rig):
    """发出去的进场单：（方向、价格、数量），发几次算几次。"""
    return sorted((m.order.action, m.order.lmtPrice, int(Decimal(m.order.totalQuantity))) for m in rig.ib.sent if m.order.orderRef.endswith("entry"))


def all_six(q=100):
    return sorted([("SELL", x, q) for x in SELLS] + [("BUY", x, q) for x in BUYS])


@pytest.mark.parametrize(("price", "passed"), START_AT)
def test_start_inside_the_range_places_every_level(rig, price, passed):
    """现价在最低最高之间，两头三档全挂，越过的马上按现价成交；每档成交的都有止损、止盈、到点平仓。"""
    rig.ib.instant = True
    rig.go(price)
    assert entries(rig) == all_six()
    side = 1 if price < 102 else -1
    books = [f"{'b' if side > 0 else 's'}{i}" for i in range(passed)]
    assert rig.by_book() == {k: (100 * side, 100) for k in books}
    assert [e[4] for e in rig.ib.execs] == [price] * passed  # 不会比档位价差
    works = {(rig.t.orders[x.oid].book, x.ref.rsplit("-", 1)[-1]): (x.trigger or x.price, x.qty) for x in rig.ib.active() if x.parent}
    goal, stop = (BUYS, 106.0) if side < 0 else (SELLS, 98.0)
    assert works == {(k, kind): (p, 100) for i, k in enumerate(books) for kind, p in (("take", goal[i]), ("guard", stop), ("clock", 0.0))}
    rig.wait(60, price)
    assert entries(rig) == all_six() and not rig.r.holds and rig.r.net == rig.ib.pos
    assert "回来再挂" not in rig.t.view()["plans"]["p" * 32]["why"]


@pytest.mark.parametrize("price", [103.9, 104.0])
def test_running_out_after_the_start_never_places_twice(rig, price):
    rig.ib.instant = True
    rig.go(price)
    for p in (104.6, 102.0, 104.6, 103.0):
        rig.wait(20, p)
    assert entries(rig) == all_six() and rig.by_book() == {k: (-100, 100) for k in ("s0", "s1", "s2")}


def test_running_out_before_the_start_places_once_when_back(rig):
    rig.ib.instant = True
    rig.go(104.5)
    rig.wait(30, 104.5)
    assert entries(rig) == [x for x in all_six() if x[0] == "BUY"] and not rig.ib.pos
    for p in (103.0, 104.6, 103.0):
        rig.wait(20, p)
    assert entries(rig) == all_six()


@pytest.mark.parametrize("cap", [1, 40, 99])
@pytest.mark.parametrize(("price", "passed"), [x for x in START_AT if x[1]])
def test_start_filled_in_part_is_covered_level_by_level(rig, price, passed, cap):
    rig.ib.instant, rig.ib.cap = True, cap
    seen = []
    trade = rig.ib.trade
    while rig.ts < T0:
        rig.bar(price)
    side = 1 if price < 102 else -1
    books = [f"{'b' if side > 0 else 's'}{i}" for i in range(passed)]
    assert rig.by_book() == {k: (cap * side, cap) for k in books}  # 附带的还没生效，由单独的止损护着
    rig.ib.trade = lambda p: (seen.append(rig.by_book()), trade(p))  # 之后每一步都查，一直到补满
    rig.wait(60, price)
    rig.ib.cap = 10**9
    rig.wait(60, price)
    assert seen and all(have == abs(pos) for one in seen for pos, have in one.values())  # 不少也不多
    assert rig.by_book() == {k: (100 * side, 100) for k in books}
    assert not rig.live("solo") and not rig.r.holds and len(rig.live("entry")) == 6 - passed


FIRST = [("execDetails", "position"), ("orderStatus",), ("position", "orderStatus", "execDetails"), ("openOrder", "position")]


@pytest.mark.parametrize("first", FIRST)
@pytest.mark.parametrize("cap", [40, 10**9])
@pytest.mark.parametrize("price", [103.9, 100.1])
def test_start_fill_messages_in_any_order(rig, price, cap, first):
    rig.ib.instant, rig.ib.cap, rig.ib.slow = True, cap, True
    rig.go(price)
    rig.ib.slow = False
    rig.ib.deliver(*first)
    rig.gw.pump(0)
    rig.settle()
    side, q = 1 if price < 102 else -1, min(cap, 100)
    want = {f"{'b' if side > 0 else 's'}{i}": (q * side, q) for i in range(2)}
    assert rig.by_book() == want and rig.r.net == rig.ib.pos == 2 * q * side
    rig.ib.cap = 10**9
    rig.wait(60, price)
    assert rig.by_book() == {k: (100 * side, 100) for k in want} and not rig.r.holds and len(rig.live("entry")) == 4


@pytest.mark.parametrize("price", [103.9, 100.1])
def test_start_filled_then_offline(rig, price):
    """刚成交就断线，程序一条回话都没收到：止损在盈透那边已经生效，连上后账对得上。"""
    rig.ib.instant = rig.ib.slow = True
    rig.go(price)
    rig.drop()
    rig.ib.slow, rig.ib.late = False, []
    side = 1 if price < 102 else -1
    want = {f"{'b' if side > 0 else 's'}{i}": (100 * side, 100) for i in range(2)}
    assert rig.by_book() == want and rig.r.net == 0
    rig.connect()
    rig.wait(30, price)
    assert rig.by_book() == want and rig.r.net == rig.ib.pos == 200 * side and not rig.r.holds
    assert entries(rig) == all_six()


@pytest.mark.parametrize("price", [103.9, 100.1])
def test_start_filled_in_part_then_offline_is_covered_on_return(rig, price):
    """只成交一部分就断线：附带的止损要整张成交才生效，单独的那张要等连上才补得出去。"""
    rig.ib.instant, rig.ib.cap, rig.ib.slow = True, 40, True
    rig.go(price)
    rig.drop()
    rig.ib.slow, rig.ib.late = False, []
    side = 1 if price < 102 else -1
    books = [f"{'b' if side > 0 else 's'}{i}" for i in range(2)]
    assert rig.by_book() == {k: (40 * side, 0) for k in books}
    rig.connect()
    rig.settle()
    assert rig.by_book() == {k: (40 * side, 40) for k in books}


@pytest.mark.parametrize("cap", [40, 10**9])
@pytest.mark.parametrize("price", [103.9, 100.1])
def test_start_filled_but_stop_rejected(tmp_path, price, cap):
    """附带的止损被拒、进场单却已经成交：另补一张；补的也被拒就平掉。"""
    for again in (False, True):
        d = tmp_path / str(again)
        d.mkdir()
        ib = FakeIB()
        ib.instant, ib.cap = True, cap
        ib.reject["guard"] = (201, "no")
        if again:
            ib.reject["solo"] = ib.reject["stop"] = (201, "no")
        rig = Rig(Store(d), ib)
        rig.go(price)
        ib.cap = 10**9
        rig.wait(10, price)
        assert "止损单被拒" in rig.r.holds["trouble"] and not rig.live("entry")
        if not again:
            assert rig.by_book() and all(have == abs(pos) for pos, have in rig.by_book().values())
        rig.wait(60, price)
        if again:
            assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"
        else:
            assert rig.by_book() and all(have == abs(pos) for pos, have in rig.by_book().values())


@pytest.mark.parametrize(("trend", "short"), [(0, 140), (1, 70), (2, 0)])
def test_one_way_strategy_decides_before_placing(tmp_path, trend, short):
    """防单边：开始时已经一路往上，一个信号卖出那头只挂一半，两个就一张都不发，不能先发再撤。数和 autotrade 的测试一样。"""
    rig = Rig(Store(tmp_path), plans=[plan(strategy="3", shares=600)])
    for k in range(30):
        c = {0: 102.0, 1: 102.5}.get(trend, 102.0 + 0.05 * k - (0.1 if k == 15 else 0))
        rig.t.feeds["ABCD"].minutes.append([T0 - 60 * (31 - k), c, c + 0.01, c - 0.01, c, 9000, 102.0 if trend < 2 else 101.0])
    rig.ib.instant = True
    rig.go(103.9)
    at_first = [x for x in entries(rig) if x[1] in SELLS + BUYS]
    assert at_first == sorted([("SELL", x, short) for x in SELLS if short] + [("BUY", x, 140) for x in BUYS])
    held = {k: (-short, short) for k in ("s0", "s1")} if short else {}
    assert rig.by_book() == {**held, **({} if trend else {k: (-45, 45) for k in ("g3", "g4")})}  # 没有趋势才有格子，越过的也直接挂


def rising(n, end=T0):
    """到 end 为止走完的 n 根分钟线，一路往上，满 30 根就是两个信号。"""
    return [[end - 60 * (n - k), c, c + 0.01, c - 0.01, c, 9000, 101.0] for k in range(n) for c in [102.0 + 0.05 * k - (0.1 if k == 15 else 0)]]


@pytest.mark.parametrize("before", [False, True])
def test_one_way_strategy_never_waits_for_the_minutes_before(tmp_path, before):
    """拿不到开始前的行情就照挂，不等；行情晚到了，下一个整分钟照常判断：没成交的撤掉，手里的止损还在。"""
    rig = Rig(Store(tmp_path), plans=[plan(strategy="3", shares=600)])
    rig.ib.instant = True
    if before:
        rig.t.on_minutes("ABCD", rising(30))
    rig.go(103.9)
    ends = [x for x in entries(rig) if x[1] in SELLS + BUYS]
    if before:
        assert ends == [("BUY", x, 140) for x in sorted(BUYS)] and not rig.ib.execs
        return
    assert rig.r.state == "运行" and ends == all_six(140)
    held = {"s0": (-140, 140), "s1": (-140, 140)}
    assert rig.by_book() == {**held, "g3": (-45, 45), "g4": (-45, 45)} and 104.0 in [x.price for x in rig.live("entry")]
    rig.t.on_minutes("ABCD", rising(30))
    rig.wait(55, 103.9)
    assert not rig.r.rules.off[-1]
    rig.wait(65, 103.95)
    assert rig.r.rules.off[-1] and not [x for x in rig.live("entry") if x.side < 0 and x.price in SELLS]
    books = rig.by_book()
    assert books.pop("flat")[0] == 90 == -sum(books.pop(k)[0] for k in ("g3", "g4"))  # 格子收掉，手里的一起平了
    assert books == held and rig.r.net == rig.ib.pos == -280 and not rig.r.holds


def test_one_way_strategy_uses_the_latest_minute_when_it_starts_late(tmp_path):
    """开始时没连上，连上时又走完了一分钟，趋势刚好在这一分钟成形：按现在的看，不按提交那一刻的。"""
    rig = Rig(Store(tmp_path), plans=[plan(strategy="3", shares=600)])
    rig.ib.instant, rig.t.synced = True, False
    rig.t.on_minutes("ABCD", rising(30, T0 + 60))
    rig.go(103.9)
    rig.wait(60, 103.9)
    assert rig.r.state == "待开" and not rig.ib.sent
    rig.t.synced = True
    rig.bar(103.9)
    assert rig.r.state == "运行" and rig.r.rules.off[-1]
    assert not [x for x in entries(rig) if x[0] == "SELL" and x[1] in SELLS]


def test_passed_levels_come_back_even_after_other_side_fills(rig):
    rig.go(104.5)
    rig.bar(100.4)  # 一下子掉到买入价：买入成交，卖出那头照样挂上
    rig.wait(20, 100.6)
    assert rig.ib.pos == 100 == rig.covered()
    assert sorted(x.price for x in rig.live("entry") if x.side < 0) == [103.6, 103.8, 104.0]


def test_hold_also_covers_waiting_levels(rig):
    rig.go(104.5)
    rig.r.trouble("要核对")
    rig.wait(10, 103.0)
    assert not rig.live("entry")
    rig.t.command("p" * 32, "resume")
    rig.wait(10, 103.0)
    assert len(rig.live("entry")) == 6


def test_round_trip_ends_flat(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    assert rig.ib.pos == 100 == rig.covered() and len(rig.live("entry")) == 5  # 别的照挂
    rig.wait(10, 103.7)  # 103.6 止盈 100，同价的卖出进场单也成交，反过来空 100
    assert rig.ib.pos == -100 == -rig.covered() == rig.r.net
    rig.wait(10, 100.3)  # 空的那张在 100.4 止盈；没买到的 100.2、100.0 还挂着
    assert rig.ib.pos == 0 == rig.r.net
    assert sorted(x.price for x in rig.live("entry")) == [100.0, 100.2, 103.8, 104.0]
    v = rig.t.view()["plans"]["p" * 32]
    assert v["realized"] == pytest.approx(2 * 3.2 * 100 - 4) and v["count"] == len(rig.ib.execs) == 4


def test_nothing_moves_past_the_middle(rig):
    """过了中间价：止损不挪，没成交的也不撤。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(60, 103.0)
    assert {x.trigger for x in rig.ib.active() if x.trigger} == {98.0} and rig.covered() == 100
    assert sorted(x.price for x in rig.live("entry")) == [100.0, 100.2, 103.6, 103.8, 104.0]


def test_everything_works_while_the_program_is_gone(rig):
    """成交、止盈、到点平仓都在盈透那边，程序断着也照样走完。"""
    rig.go()
    rig.drop()
    for q in (100.4, 100.1, 103.65, 102.0):  # 买两档；103.6 那档止盈，又空一档
        rig.ib.trade(q)
    assert rig.ib.pos == 0 and rig.covered() == 0
    longs = [x for x in rig.ib.active() if x.trigger and x.side < 0]
    shorts = [x for x in rig.ib.active() if x.trigger and x.side > 0]
    assert sum(x.qty for x in longs) == sum(x.qty for x in shorts) == 100
    rig.ib.now = T0 + 7201.0
    rig.ib.trade(102.0)
    assert rig.ib.pos == 0 and not [x for x in rig.ib.active() if not x.ref.endswith("entry")]


@pytest.mark.parametrize("late", [False, True])
def test_half_filled_then_offline_never_reverses(rig, late):
    """只买到一半时断线，剩下的后来成交、又涨到止盈价：最多卖掉手里的。late：撤单还没撤成就断了。"""
    rig.go()
    rig.ib.hang_cancel = late
    rig.ib.cap = 40
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.settle()
    rig.drop()
    rig.ib.cap = 10**9
    rig.ib.trade(100.4)
    assert rig.ib.pos == (100 if late else 40)
    rig.ib.trade(103.59)
    rig.ib.trade(103.6)
    entry = -100  # 卖出的 103.6 进场单也成交
    assert rig.ib.pos == entry
    rig.connect()
    rig.wait(20, 103.0)
    assert rig.ib.pos == rig.r.net == -100 == -rig.covered()


def test_half_filled_at_the_target_sells_what_it_has(rig):
    rig.go()
    rig.ib.cap = 40
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.ib.cap = 10**9
    rig.wait(15, 103.59)
    assert rig.ib.pos == 40 == rig.covered()
    rig.wait(20, 103.7)
    assert rig.r.pos["b0"] == 0


def test_stop_hit_then_other_side(rig):
    rig.go()
    rig.bar(100.0)
    rig.bar(100.1)
    assert rig.ib.pos == 300 == rig.covered()
    rig.wait(10, 97.9)
    assert rig.ib.pos == 0
    assert {x.side for x in rig.live("entry")} == {-1}  # 只剩另一头


def test_gap_through_stop_is_chased(rig):
    rig.go()
    rig.bar(100.0)
    rig.bar(100.1)
    rig.wait(30, 95.0)  # 跳过止损的限价，止损单成交不了
    assert rig.ib.pos == 0
    assert any(x.ref.endswith("close") for x in rig.ib.book.values())


def test_partial_fill_gets_its_own_stop(rig):
    rig.go()
    rig.ib.cap = 40
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    assert rig.ib.pos == 40 == rig.covered()
    rig.wait(60, 100.4)
    assert rig.ib.pos == 100 == rig.covered()


@pytest.mark.parametrize("cap", [1, 7, 33, 99])
def test_never_uncovered_and_never_reversed(tmp_path, cap):
    rig = Rig(Store(tmp_path))
    rig.go()
    rig.ib.cap = cap
    for i, p in enumerate([100.4, 100.2, 100.5, 101.9, 102.3, 103.6, 103.7, 104.1, 103.5, 101, 99.5, 97.9, 97.9, 97.9, 103.6, 106.2] * 6):
        rig.bar(p)
        assert abs(rig.ib.pos) <= 300, i
        assert rig.r.net == rig.ib.pos, i
        if 98.2 < p < 105.8 and rig.r.job is None:
            assert rig.covered() >= abs(rig.ib.pos), (i, p)
    rig.ib.cap = 10**9
    while rig.ts < T0 + 7260:
        rig.bar(102.0)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_deadline_flattens(rig):
    rig.go()
    rig.bar(100.4)
    while rig.ts < T0 + 7230:
        rig.bar(101.0)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"
    assert rig.t.view()["plans"]["p" * 32]["pos"] == 0


def test_deadline_is_done_by_the_broker_first(rig):
    """到截止时间盈透那边的到点单先平，程序不再另发平仓单；到点单没动静才由程序平。"""
    rig.go()
    rig.bar(100.4)
    while rig.ts < T0 + 7230:
        rig.bar(101.0)
    assert [x.ref.rsplit("-", 1)[-1] for x in rig.ib.book.values() if x.filled and x.side < 0] == ["clock"]


def test_deadline_program_steps_in_when_the_broker_does_not(rig):
    rig.go()
    rig.bar(100.4)
    for x in rig.live("clock"):
        x.gat = "29990101-00:00:00"
    while rig.ts < T0 + 7240:
        rig.bar(101.0)
    assert [x.ref.rsplit("-", 1)[-1] for x in rig.ib.book.values() if x.filled and x.side < 0] == ["close"]
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_entry_rejected_stops_opening(rig):
    rig.go()
    rig.ib.reject["entry"] = (201, "Order rejected")
    rig.bar(97.0)
    rig.r.holds.clear()
    n = len(rig.ib.sent)
    rig.bar(100.0)
    rig.wait(60, 101.0)
    assert len(rig.ib.sent) - n < 20  # 不会一直重发


def test_silent_orders_are_cancelled_if_they_show_up_later(rig):
    rig.ib.swallow = True
    rig.go()
    rig.wait(30, 102.0)
    assert "盈透没回音" in rig.r.holds["trouble"]
    assert len(rig.ib.held_back) == 24 and not rig.ib.book
    rig.ib.swallow = False
    for r in rig.ib.held_back:  # 过了一阵全冒出来
        rig.ib._place(r)
    assert len(rig.live("entry")) == 6
    rig.wait(10, 102.0)
    assert not rig.live("entry") and not rig.live("guard")


def test_silent_order_that_fills_late_is_still_covered(rig):
    rig.ib.swallow = True
    rig.go()
    rig.wait(30, 102.0)
    rig.ib.swallow = False
    for r in rig.ib.held_back:
        rig.ib._place(r)
    rig.ib.trade(99.0)  # 还没来得及撤就成交了
    rig.wait(30, 101.0)
    assert rig.ib.pos and rig.r.net == rig.ib.pos and rig.covered() == abs(rig.ib.pos)
    assert not rig.live("entry")


def test_reject_at_start_shows_reason(tmp_path):
    ib = FakeIB()
    ib.reject["entry"] = (201, "Order rejected - reason:margin")
    rig = Rig(Store(tmp_path), ib)
    rig.go()
    rig.wait(60, 102.0)
    assert "被拒" in rig.r.holds["trouble"] or "没了" in rig.r.holds["trouble"]
    assert len(ib.sent) <= 24 and not ib.active()


def gone(rig, oid, status="Inactive"):
    rig.ib.book[oid].state = "dead"
    rig.ib.say("orderStatus", oid, status, Decimal(0), Decimal(100), 0.0, 9000 + oid, 0, 0.0, rig.t.venue.client_id, "", 0.0)


def rejected(rig, oid, code=201, text="Order rejected - reason:margin"):
    rig.ib.say("error", oid, 0, code, text, "")


def logged(rig, what):
    return [json.loads(b) for (b,) in rig.store.conn.execute("SELECT body FROM sent WHERE what = ? ORDER BY rowid", (what,))]


@pytest.mark.parametrize("known", [False, True])  # 盈透先说过「收下了」没有
@pytest.mark.parametrize("status", ["Inactive", "Cancelled", "ApiCancelled"])
@pytest.mark.parametrize("reason_first", [True, False])
@pytest.mark.parametrize("oid", [1, 3])  # 进场单、它带的止损
def test_reason_is_kept_whichever_comes_first(rig, known, status, reason_first, oid):
    """盈透可能先说单子没了、后说原因，也可能反过来。"""
    rig.go()
    if not known:
        rig.t.orders[oid].state = "new"
    steps = [lambda: rejected(rig, oid), lambda: gone(rig, oid, status)]
    for step in steps if reason_first else steps[::-1]:
        step()
        rig.gw.pump(0)
    assert "201 Order rejected - reason:margin" in rig.r.holds["trouble"]
    rig.wait(10, 102.0)
    assert not rig.live("entry")


def test_reason_inside_a_cancel_message_is_kept(rig):
    rig.go()
    gone(rig, 1, "Cancelled")
    rejected(rig, 1, 202, "Order Canceled - reason:Not enough shares to short")
    rig.gw.pump(0)
    assert "Not enough shares to short" in rig.r.holds["trouble"]


# 2026-12-31 实盘原话，金额是编的。同一句话，盈透有时用 202 说，有时用 201 说
ZH = ("委托单被取消 - 原因：:我们无法接受您的委托单。如执行这项委托单，您的可用资金将不足以应对账户保证金要求的变动。"
      "要获得想要的持仓，您可用于贷款的资产净值[50010.71 USD]必须大于新的总初始保证金[50203.97 USD]。")
EN = ("Order Canceled - reason:YOUR ORDER IS NOT ACCEPTED. IN ORDER TO OBTAIN THE DESIRED POSITION YOUR EQUITY WITH LOAN VALUE "
      "[50010.71 USD] MUST EXCEED THE INITIAL MARGIN [50203.97 USD]")


@pytest.mark.parametrize("text", [ZH, EN])
@pytest.mark.parametrize("code", [201, 202])
@pytest.mark.parametrize("reason_first", [True, False])
def test_short_of_margin_says_how_much(rig, text, code, reason_first):
    rig.go()
    steps = [lambda: rejected(rig, 1, code, text), lambda: gone(rig, 1, "Cancelled")]
    for step in steps if reason_first else steps[::-1]:
        step()
        rig.gw.pump(0)
    assert rig.r.holds["trouble"].endswith("保证金不够，差 193 美元（要 50,204，有 50,011）")
    rig.wait(10, 102.0)
    assert not rig.live("entry")


def test_other_chinese_reason_is_kept(rig):
    rig.go()
    gone(rig, 1, "Cancelled")
    rejected(rig, 1, 202, "委托单被取消 - 原因：:没有足够的股票可供卖空")
    rig.gw.pump(0)
    assert "没有足够的股票可供卖空" in rig.r.holds["trouble"]


@pytest.mark.parametrize("empty", ["Order Canceled - reason:", "委托单被取消 - 原因：", "委托单被取消 - 原因：:"])
def test_no_reason_is_said_plainly(rig, empty):
    rig.go()
    gone(rig, 1, "Cancelled")
    rejected(rig, 1, 202, empty)
    rejected(rig, 1, 10148, "cannot be cancelled")
    rig.gw.pump(0)
    assert rig.r.holds["trouble"] == "进场单被撤了，盈透没给原因"


def test_every_step_of_an_order_is_logged(rig):
    """每张单：发出、盈透报的状态、报错、为什么撤，都查得到。账户号不能写进去。"""
    rig.go()
    rejected(rig, 1, text=f"rejected for {rig.ib.accounts}")
    gone(rig, 1)
    rig.wait(10, 102.0)
    assert len(logged(rig, "place")) == 24
    assert {"ref": "HTAT1-5-entry", "perm": 9005, "status": "Submitted", "filled": 0} in logged(rig, "status")
    assert [(e["code"], e["text"]) for e in logged(rig, "error") if e["ref"] == "HTAT1-1-entry"] == [(201, "rejected for ***")]
    ends = {e["ref"]: e["by"] for e in logged(rig, "status") if "by" in e}
    assert ends["HTAT1-1-entry"] == "盈透或别处" and ends["HTAT1-5-entry"] == "合天"
    assert all("201" in e["by"] and e["perm"] for e in logged(rig, "cancel") if e["ref"].endswith("entry"))
    assert rig.ib.accounts not in str(rig.store.conn.execute("SELECT body FROM sent").fetchall()) + str(rig.r.holds)


def test_same_group_cancel_is_not_a_reject(rig):
    """止盈成交后，同组的止损被盈透自动撤掉，是正常的，不能停开仓。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    rig.bar(104.0)
    rig.wait(30, 102.0)
    assert not rig.r.holds and [f for f in rig.r.fills if f.kind == "take"]


def test_stop_rejected_flattens(rig):
    rig.go()
    rig.ib.cap = 40
    rig.ib.reject["solo"] = rig.ib.reject["stop"] = (201, "no")
    for x in rig.ib.book.values():
        if x.ref.endswith("guard"):
            x.state = "dead"  # 盈透那边附带的止损也没了
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.wait(60, 100.5)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"
    assert "止损" in rig.r.holds["trouble"]


@pytest.mark.parametrize("kind", ["guard", "take", "clock"])
def test_entry_is_pulled_when_an_attached_order_is_rejected(tmp_path, kind):
    """附带的被拒，进场单就缺一样保护，不能留着。"""
    ib = FakeIB()
    ib.reject[kind] = (201, "no")
    rig = Rig(Store(tmp_path), ib)
    rig.go()
    rig.wait(10, 102.0)
    assert "单被拒" in rig.r.holds["trouble"] and not rig.live("entry") and rig.ib.pos == 0


def test_entry_filled_in_pieces_leaves_the_group_alone(rig):
    """2026-12-29 模拟盘实况：进场单几笔才买齐，附带单的数量盈透自己会调回来，不能抢着去改。剩下的去撤，没撤成就买齐了。"""
    rig.go()
    rig.wait(5, 102.0)
    rig.ib.cap, rig.ib.hang_cancel = 60, True
    rig.wait(5, 100.4)
    rig.ib.hang_cancel = False
    rig.wait(5, 100.4)
    rig.ib.cap = 10**9
    rig.wait(10, 101.6)
    assert not rig.r.holds.get("trouble") and rig.ib.pos == 100
    assert len(rig.live("entry")) == 5 and rig.covered() == 100
    ids = [m.orderId for m in rig.ib.sent if not m.order.orderRef.endswith("solo")]
    assert len(ids) == len(set(ids)) == 24  # 六串各四张，一张都没改过
    rig.wait(60, 101.6)
    assert not rig.live("solo") and rig.covered() == 100


def test_group_is_changed_under_the_name_the_broker_gave_it(rig):
    """盈透迟迟没调回来，才由程序改；要报盈透给的组名，报旧的会被拒。"""
    rig.go()
    rig.wait(5, 100.4)
    rig.wait(10, 101.6)
    take = next(x for x in rig.live("take") if rig.ib.book[x.parent].state == "filled")
    take.qty = 40
    rig.wait(60, 101.6)
    assert take.oid in [m.orderId for m in rig.ib.sent[24:]]
    assert rig.ib.book[take.oid].qty == 100 and not rig.r.holds.get("trouble")


def test_exit_rejected_stops_opening(rig):
    rig.go()
    rig.ib.reject["take"] = (201, "no")
    x = next(x for x in rig.live("take") if x.side < 0 and x.price == 103.6)
    rig.bar(100.4)
    rig.ib.kill(x)  # 止盈没了，重挂又被拒
    rig.gw.pump(0)
    rig.wait(5, 100.6)
    assert "止盈单被拒" in rig.r.holds["trouble"] and rig.ib.pos == 100
    assert not rig.live("entry")  # 不再开新仓，止损还在
    assert rig.live("solo") or rig.live("stop") or rig.live("guard")


def test_disconnect_and_catch_up(rig):
    rig.go()
    rig.drop()
    rig.ib.trade(100.2)  # 断线时成交了两档，附带的止损在盈透那边生效
    assert rig.ib.pos == 200 == rig.covered()
    rig.settle()
    assert rig.r.net == 0 and rig.r.holds["feed"] == "断线"
    n = len(rig.ib.sent)
    rig.connect()
    rig.bar(100.5)
    assert rig.r.net == 200 == rig.covered() and "feed" not in rig.r.holds
    rig.wait(10, 100.6)
    assert len(rig.ib.execs) == len(rig.r.fills) and len(rig.ib.sent) >= n
    assert len([x for x in rig.live("entry") if x.side < 0]) == 3


def test_restart_takes_over(tmp_path):
    a = Rig(Store(tmp_path))
    a.go()
    a.bar(100.4)
    a.bar(100.6)
    before = {x.oid for x in a.ib.active()}
    a.drop()
    a.ib.trade(100.2)  # 程序不在的时候又成交一档
    b = Rig(Store(tmp_path), a.ib)
    b.ts = a.ts
    b.ib.now = float(a.ts)
    assert b.r.net == b.ib.pos == 200
    b.bar(100.6)
    b.bar(100.6)
    assert b.covered() == 200 and before & {x.oid for x in b.ib.active()}
    b.wait(15, 103.5)
    assert b.ib.pos == 200 and b.t.command("p" * 32, "flat") == ""
    b.wait(15, 103.5)
    assert b.ib.pos == 0 and not b.ib.active()


def test_crash_between_save_and_send(tmp_path):
    a = Rig(Store(tmp_path))
    a.go()
    ids = [x.oid for x in a.live("entry")]
    a.ib.book = {k: v for k, v in a.ib.book.items() if k != ids[0] and v.parent != ids[0]}  # 记了账、没真的发出去
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts + 10, float(a.ts + 10)
    b.settle()
    assert b.t.orders[ids[0]].done
    assert len(b.ib.book) == len(set(b.ib.book))


def test_stale_quotes_pull_entries_then_resume(rig):
    rig.go()
    rig.ib.now += 20
    rig.settle()
    assert not rig.live("entry") and rig.r.holds["feed"] == "行情没动静"
    rig.ts += 20
    rig.wait(10, 102.0)
    assert len(rig.live("entry")) == 6 and not rig.r.holds


@pytest.mark.parametrize("kind", [0, 2, 4])
def test_frozen_or_missing_quotes_never_start(tmp_path, kind):
    rig = Rig(Store(tmp_path))
    rig.t.feeds["ABCD"].kind = kind
    rig.go()
    assert rig.r.state == "没跑" and "拿不到行情" in rig.r.note and not rig.ib.sent


def delayed(rig, price, sec=5, quiet=False, real=None):
    """盈透只给延迟报价，没有 5 秒线。"""
    rid = next(iter(rig.gw.watching.values()))[0]
    for _ in range(sec // 5):
        rig.ib.trade(real or price)
        if not quiet:
            for t, p in ((66, price - 0.01), (67, price + 0.01), (68, price)):
                rig.gw.tickPrice(rid, t, p, None)
        rig.gw.pump(0)
        rig.ts += 5
        rig.ib.now = float(rig.ts)
        rig.settle()


def test_delayed_quotes_run_a_whole_round(tmp_path):
    rig = Rig(Store(tmp_path))
    rig.gw.watch("ABCD", 77, "STK")
    rig.gw.marketDataType(rig.gw.watching["ABCD"][0], 3)
    delayed(rig, 102.0, 70)
    assert rig.r.state == "运行" and len(rig.live("entry")) == 6
    assert "延迟" in rig.t.view()["plans"]["p" * 32]["why"]
    delayed(rig, 100.4)
    assert rig.ib.pos == 100 and rig.covered() == 100
    delayed(rig, 100.4, 20, quiet=True)
    assert not rig.live("entry") and rig.r.holds["feed"] == "行情没动静" and rig.covered() == 100
    delayed(rig, 100.6, 10)
    assert rig.live("entry") and not rig.r.holds
    assert rig.t.command("p" * 32, "flat") == ""
    delayed(rig, 100.6, 15)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_old_quotes_never_move_the_stop_or_close(tmp_path):
    """真实价刚成交进场，延迟的价还停在别处：不挪止损，也不当成过了止损去平仓。"""
    for old in (103.0, 97.0):  # 越过中点的旧价、低过止损的旧价
        rig = Rig(Store(tmp_path / str(old)))
        rig.gw.watch("ABCD", 77, "STK")
        rig.gw.marketDataType(rig.gw.watching["ABCD"][0], 3)
        delayed(rig, 102.0, 70)
        rig.ib.trade(100.4)
        rig.gw.pump(0)
        rig.settle()
        held, before = rig.ib.pos, {o.trigger for o in rig.live("stop") + rig.live("guard") if o.side < 0}
        assert held > 0 and before
        delayed(rig, old, 60, real=100.6)
        assert rig.ib.pos == held and rig.covered() == held
        assert {o.trigger for o in rig.live("stop") + rig.live("guard") if o.side < 0} == before


@pytest.mark.parametrize("real", [96.0, 92.0])
def test_flat_reaches_the_real_price_when_quotes_are_old(tmp_path, real):
    """旧价停在 100.6，真实价已经跌了 5%、9%：平仓单一步步放宽，直到平掉。"""
    rig = Rig(Store(tmp_path), plans=[plan(stop_low=80.0)])
    rig.gw.watch("ABCD", 77, "STK")
    rig.gw.marketDataType(rig.gw.watching["ABCD"][0], 3)
    delayed(rig, 102.0, 70)
    delayed(rig, 100.4, 10)
    assert rig.ib.pos == 100
    assert rig.t.command("p" * 32, "flat") == ""
    delayed(rig, 100.6, 60, real=real)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_not_clean_never_starts(tmp_path):
    ib = FakeIB()
    ib.pos = 50
    rig = Rig(Store(tmp_path), ib)
    rig.go()
    assert rig.r.state == "没跑" and "没清零" in rig.r.note and not ib.sent


def test_manual_trade_stops_opening_and_is_left_alone(rig):
    rig.go()
    rig.bar(100.4)
    rig.ib.pos += 500  # 用户自己又买了 500
    rig.ib.positions()
    rig.gw.pump(0)
    rig.wait(15, 100.6)
    assert "持仓对不上" in rig.r.holds["trouble"] and not rig.live("entry")
    assert rig.t.command("p" * 32, "flat") == ""
    rig.wait(20, 100.6)
    assert rig.ib.pos == 500 and rig.r.state == "已结束"  # 只平自己的 100


def test_manual_sell_never_reversed(rig):
    rig.go()
    rig.bar(100.4)
    rig.ib.pos = 0  # 用户自己在别处卖掉了
    rig.ib.positions()
    rig.gw.pump(0)
    rig.wait(15, 100.6)
    rig.t.command("p" * 32, "flat")
    rig.wait(30, 100.6)
    assert rig.ib.pos == 0


def test_flat_waits_for_cancel_confirmation(rig):
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    rig.ib.hang_cancel = True
    rig.t.command("p" * 32, "flat")
    rig.wait(30, 100.6)
    assert rig.ib.pos == 100 and not [x for x in rig.ib.book.values() if x.ref.endswith("close")]
    assert "没确认" in rig.r.note
    rig.ib.hang_cancel = False
    rig.wait(20, 100.6)
    assert rig.ib.pos == 0 and rig.r.state == "已结束" and not rig.ib.active()


def test_fill_during_cancel_is_counted(rig):
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    rig.ib.hang_cancel = True
    rig.t.command("p" * 32, "flat")
    rig.settle()
    rig.ib.trade(100.2)  # 撤单路上又成交一档
    rig.ib.hang_cancel = False
    rig.wait(30, 100.6)
    assert rig.ib.pos == 0 and rig.r.net == 0 and not rig.ib.active()


def test_limit_flat_keeps_stop_then_market(rig):
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    assert rig.t.command("p" * 32, "flat", 200.0) == "限价离现价太远"
    assert rig.t.command("p" * 32, "flat", 101.5) == ""
    rig.wait(20, 100.6)
    assert [x.price for x in rig.live("close")] == [101.5] and rig.covered() == 100
    assert rig.t.command("p" * 32, "flat", 101.2) == ""
    rig.wait(20, 100.6)
    assert [x.price for x in rig.live("close")] == [101.2] and rig.covered() == 100
    assert rig.t.command("p" * 32, "flat") == ""
    rig.wait(20, 100.6)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


def test_hold_keeps_exits_and_resume(rig):
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    rig.t.command("p" * 32, "hold")
    rig.wait(10, 100.6)
    assert not rig.live("entry") and rig.live("take") and rig.covered() == 100
    assert rig.t.command("p" * 32, "resume") == ""
    rig.wait(10, 100.6)
    assert len(rig.live("entry")) == 5  # 没成交的五档挂回来


def test_low_cushion(rig):
    rig.go()
    rig.bar(100.4)
    rig.t.account["ExcessLiquidity"] = 8000
    rig.settle()
    assert "10%" in rig.r.holds["trouble"] and rig.ib.pos == 100
    assert "保证金" in rig.t.command("p" * 32, "resume")
    rig.t.account["ExcessLiquidity"] = 4000
    rig.wait(15, 100.6)
    assert rig.ib.pos == 0


def test_both_sides_fill_at_once(rig):
    """一根线扫过两头：各走各的，买的止盈、卖的刚进场，账和盈透一致，都有止损。"""
    rig.go()
    rig.ib.trade(100.4)
    rig.ib.trade(103.6)
    rig.gw.pump(0)
    rig.wait(40, 102.0)
    assert rig.r.pos == {"b0": 0, "s0": -100} and rig.ib.pos == -100 == -rig.covered()


def test_fast_market_stops_opening(rig):
    rig.go()
    rig.wait(900, 102.0)
    rig.bar(98.5, high=102.6, v=90000)
    for _ in range(59):
        rig.bar(98.5, v=9000)
    assert "trouble" in rig.r.holds and not rig.live("entry")


def test_foreign_and_unknown_orders(rig):
    rig.go()
    rig.t.on_snapshot({o.oid for o in rig.t.orders.values()}, {5: {"con_id": 77, "client": 75}})
    assert "没记过账" in rig.r.holds["trouble"]


def test_grid_runs_and_ends_flat(tmp_path):
    p = plan(strategy="2", shares=600)
    rig = Rig(Store(tmp_path), plans=[p])
    path = [102.0, 102.2, 102.4, 102.6, 102.4, 102.2, 102.0, 101.8, 101.6, 101.4, 101.6, 101.8]
    for k in range(60):  # 先走出一段来回震荡
        rig.t.feeds["ABCD"].minutes.append([T0 - 60 * (61 - k), 102, 102.6, 101.4, path[k % 12], 9000, 102.0])
    rig.go()
    for i in range(1300):
        rig.bar(path[i // 4 % 12])
        assert abs(rig.ib.pos) <= 600 and rig.r.net == rig.ib.pos
        if rig.r.job is None:
            assert rig.covered() >= abs(rig.ib.pos), i
    assert any(f.grid for f in rig.r.fills)
    while rig.ts < T0 + 7260:
        rig.bar(102.0)
    assert rig.ib.pos == 0 and not rig.ib.active()
    assert sum(t["net"] for t in rig.t.view()["plans"]["p" * 32]["trades"]) == pytest.approx(
        sum(-f.side * f.qty * f.price - f.fee for f in rig.r.fills), abs=0.5)  # fmt: skip


def grid_rig(tmp_path, strategy="2"):
    p = plan(strategy=strategy, shares=600)
    rig = Rig(Store(tmp_path), plans=[p])
    for k in range(60):
        rig.t.feeds["ABCD"].minutes.append([T0 - 60 * (61 - k), 102, 102, 102, 102, 9000, 102.0])
    rig.go()
    rig.bar(102.0)
    return rig


def cells(rig):
    return [round(x.price, 2) for x in rig.live("entry") if x.price not in (100.0, 100.2, 100.4, 103.6, 103.8, 104.0)]


def test_fixed_grid_is_on_the_lines_with_stops_at_the_plan_stop(tmp_path):
    rig = grid_rig(tmp_path)
    assert sorted(cells(rig)) == [100.93, 101.47, 102.53, 103.07]
    assert {x.trigger for x in rig.live("guard")} == {98.0, 106.0}


@pytest.mark.parametrize("stop", [98.0, 97.9, 106.0, 106.1])
@pytest.mark.parametrize("restart", [False, True])
def test_grid_does_not_reopen_after_a_stop(tmp_path, stop, restart):
    """正好碰到止损价也算：盈透那边碰到就触发，规则不能当没发生。"""
    rig = grid_rig(tmp_path)
    for q in ([101.4, 100.9] if stop < 102 else [102.6, 103.1]):
        rig.bar(q)
    assert abs(rig.ib.pos) == 90
    rig.bar(stop)
    rig.wait(20, stop)
    if restart:
        old = rig
        old.drop()
        rig = Rig(Store(tmp_path), old.ib, plans=[])
        rig.ts, rig.ib.now = old.ts, float(old.ts)
    n = len(rig.r.fills)
    rig.wait(180, 102.0)
    assert not cells(rig) and not any(f.grid and f.kind == "entry" for f in rig.r.fills[n:])
    assert rig.r.net == rig.ib.pos and rig.r.rules.gpos == 0


def test_page_gets_a_time_for_every_point(rig):
    rig.go()
    rig.wait(180, 102.0)
    v = next(iter(rig.t.view()["plans"].values()))
    assert len(v["times"]) == len(v["points"]) > 3
    assert v["times"][-1] == rig.ts // 60 * 60
    assert {b - a for a, b in zip(v["times"], v["times"][1:], strict=False)} == {60}


@pytest.mark.parametrize("out", [97.5, 106.5])
def test_grid_stays_off_when_the_stop_was_passed_while_it_was_closed(tmp_path, out):
    """防单边：网格先因趋势收掉，价格冲过止损价再回来，也不再开格。"""
    rig = grid_rig(tmp_path, "3")
    assert len(cells(rig)) == 4
    rig.r.rules.grid_close()
    rig.r.sync(rig.t)
    rig.settle()
    rig.bar(out)
    rig.wait(180, 102.0)
    assert not cells(rig)


def test_grid_reopens_after_a_trend_without_a_stop(tmp_path):
    rig = grid_rig(tmp_path, "3")
    rig.r.rules.grid_close()
    rig.r.sync(rig.t)
    rig.settle()
    assert not cells(rig)
    rig.wait(180, 102.0)
    assert len(cells(rig)) == 4


@pytest.mark.parametrize("first", ["orders", "execs"])
def test_stopped_out_while_offline_is_not_a_missing_order(rig, first):
    """断线时买进又打到止损：重连后账要对上，不当成单子被撤，另一头照常挂着。"""
    receive = rig.ib.receive

    def reply(mid, body, proto):  # 成交明细先到，还是挂单先到，都要一样
        if first == "execs" and mid == int(OUT.REQ_EXECUTIONS):
            for e in rig.ib.execs:
                rig.ib._exec(e)
            rig.ib.say("execDetailsEnd", rig.ib.asked_execs)
        receive(mid, body, proto)

    rig.ib.receive = reply
    rig.go()
    rig.bar(100.4)
    assert rig.t.held[77] == rig.r.net == 100
    rig.drop()
    for price in (100.2, 99.0, 97.9, 97.8):
        rig.ib.trade(price)
    assert rig.ib.pos == 0
    rig.connect()
    rig.wait(30, 101.0)
    assert rig.r.net == 0 and not rig.r.holds and rig.t.held.get(77, 0) == 0
    assert sorted(x.price for x in rig.live("entry") if x.side < 0) == [103.6, 103.8, 104.0]


def test_blip_right_after_connecting_still_waits_for_positions(rig):
    """刚连上、持仓还没报过来，Gateway 和盈透又闪断一下：没收到持仓就不算对过账。"""
    rig.gw.missing, rig.t.synced, rig.ib.answers = {"positions", "account", "execs", "orders"}, False, False
    rig.gw.error(-1, 1102, "restored")
    rig.gw.pump(0)
    rig.gw.execDetailsEnd(rig.ib.asked_execs)
    rig.gw.pump(0)
    assert not rig.t.ready
    rig.gw.positionEnd()
    rig.gw.accountSummaryEnd(1)
    rig.gw.pump(0)
    assert rig.t.ready


# ---------- 2026-12-31 复评时补的 ----------
def bought(rig):
    """手里 100 股，止盈止损都挂好。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 100.6)
    assert rig.ib.pos == 100 == rig.covered()


@pytest.mark.parametrize("left", [0, 60])
@pytest.mark.parametrize("price", [0.0, 101.5])
def test_sold_elsewhere_while_closing_never_reverses(rig, left, price):
    """平仓单挂着的时候，用户在别处又卖了：多出来的平仓单和止损都要撤，价格走到哪都不反手。"""
    bought(rig)
    rig.ib.cap = 0  # 平仓单先不成交
    assert rig.t.command("p" * 32, "flat", price) == ""
    rig.wait(10, 100.6)
    rig.ib.pos = left
    rig.ib.positions()
    rig.wait(30, 100.6)
    assert sum(x.qty for x in rig.live("close")) == left
    assert sum(x.qty for x in rig.live("stop")) == (left if price else 0)
    rig.ib.cap = 10**9
    for p in (102.0, 97.0, 97.0):
        rig.wait(10, p)
        assert rig.ib.pos in (0, left)
    assert rig.ib.pos == 0


def test_limit_flat_gets_its_stop_back_after_a_reject(rig):
    bought(rig)
    rig.ib.reject["stop"] = (201, "Order rejected - reason:x")
    assert rig.t.command("p" * 32, "flat", 101.5) == ""
    rig.wait(10, 100.6)
    assert rig.live("close") and not rig.live("stop")
    del rig.ib.reject["stop"]
    rig.wait(10, 100.6)
    assert [x.qty for x in rig.live("stop")] == [100] == [x.qty for x in rig.live("close")]
    rig.wait(10, 97.5)
    assert rig.ib.pos == 0


def test_fill_that_is_reported_late_is_not_taken_for_a_missing_order(rig):
    """止盈刚成交、消息还没到，这时核对挂单：不能当成单子没了又配一组，那样会卖两遍。"""
    bought(rig)
    rig.ib.mute = True
    rig.ib.trade(103.6)
    assert rig.ib.pos == -100  # 100 股止盈卖掉，同价的卖出进场单也成交
    rig.ib.mute = False
    rig.ib.positions()
    sent = len(rig.ib.sent)
    rig.gw.refresh()
    rig.gw.pump(0)
    sells = [r for r in rig.ib.sent[sent:] if r.order.action == "SELL" and not r.order.parentId]
    assert not sells and rig.r.net == -100
    rig.wait(30, 103.5)
    assert rig.ib.pos == -100 == rig.r.net and "trouble" not in rig.r.holds


def test_waits_for_old_attached_orders_before_new_ones(rig):
    """进场单成交一半被撤：它带的几张还没撤掉时不配新的止盈，只用单独的止损护着。"""
    rig.go()
    rig.ib.cap, rig.ib.hang_cancel = 40, True
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    entry = next(x for x in rig.live("entry") if x.filled)
    rig.ib.cap = 0
    rig.ib.kill(entry)
    rig.gw.pump(0)
    rig.wait(10, 100.6)
    own = [x for x in rig.live("take") if not x.parent]
    assert not own and sum(x.qty for x in rig.live("solo")) == 40
    rig.ib.hang_cancel = False
    rig.wait(15, 100.6)
    assert [x.qty for x in rig.live("take") if not x.parent] == [40] and rig.covered() == 40


@pytest.mark.parametrize("code", [1101, 1102])
def test_position_is_asked_again_after_a_break(rig, code):
    """Gateway 和盈透断了又通：断的时候在手机上平掉的，要重新问，不能照旧数去平。"""
    bought(rig)
    rig.gw.error(-1, 1100, "lost")
    rig.gw.pump(0)
    rig.ib.pos = 0
    rig.gw.error(-1, code, "restored")
    rig.gw.pump(0)
    assert rig.t.ready and rig.t.held.get(77, 0) == 0
    rig.t.command("p" * 32, "flat")
    rig.wait(30, 100.6)
    assert rig.ib.pos == 0


def test_entry_is_pulled_when_its_stop_vanishes_without_a_reason(rig):
    rig.go()
    guard = rig.live("guard")[0]
    entry = guard.parent
    guard.state = "dead"
    rig.ib.say("orderStatus", guard.oid, "Cancelled", Decimal(0), Decimal(0), 0.0, 0, 0, 0.0, 75, "", 0.0)
    rig.gw.pump(0)
    rig.settle()
    assert rig.ib.book[entry].state == "dead" and "trouble" in rig.r.holds


def test_change_that_meets_a_fill_is_not_a_reject(rig):
    bought(rig)
    take = next(o for o in rig.t.orders.values() if o.kind == "take" and o.state == "live" and rig.ib.book[o.parent].state == "filled")
    rig.t.on_error(take.oid, 104, "Cannot modify a filled order")
    assert "trouble" not in rig.r.holds


def test_old_connection_saying_goodbye_late(rig):
    rig.go()
    rig.gw.connectionClosed()
    rig.gw.pump(0)
    assert rig.t.ready


def test_other_books_are_still_covered_while_one_is_closing(rig):
    rig.go()
    rig.wait(20, 103.6)
    assert rig.ib.pos == -100
    rig.ib.hang_cancel = True
    rig.r.close("s")
    rig.ib.cap = 40
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.settle()
    assert rig.r.job.what == "s" and rig.r.pos["b0"] == 40
    assert [(x.side, x.qty) for x in rig.live("solo")] == [(-1, 40)]


# ---------- 2026-12-31 第二轮复评时补的 ----------
def test_overlapping_lists_do_not_kill_live_orders(rig):
    """上一份挂单还没给全又要一份：不能拿清空了的名单说活着的单都没了，再配一套出来。"""
    bought(rig)
    sent = len(rig.ib.sent)
    rig.ib.slow = True
    rig.gw.refresh()
    rig.gw.refresh()
    rig.gw.openOrderEnd()  # 第一份的「给全了」先到，它的单子还没到第二份
    rig.gw.execDetailsEnd(rig.ib.asked_execs)
    rig.gw.pump(0)
    rig.ib.slow = False
    rig.ib.deliver()
    rig.gw.pump(0)
    rig.settle()
    assert len(rig.ib.sent) == sent and rig.covered() == 100 and not rig.r.holds


def test_lost_list_is_asked_again(rig):
    rig.go()
    rig.ib.mute = True
    rig.gw.refresh()
    rig.ib.mute = False
    rig.ib.now += 61
    assert rig.gw.stalled()  # 断开重来，不在同一条连接上再问
    rig.settle()
    assert rig.t.ready and not rig.gw.phase


def test_stop_while_one_side_is_closing_pulls_the_other_entries(rig):
    rig.go()
    rig.wait(20, 103.6)
    rig.ib.cap = 0
    rig.r.close("s")
    rig.wait(5, 103.6)
    assert {x.side for x in rig.live("entry")} == {1}  # 正在平的这一边，没成交的进场单一起撤
    rig.t.command("p" * 32, "hold")
    rig.wait(5, 103.6)
    assert not rig.live("entry")


def test_stop_that_cannot_fill_is_taken_over_while_the_other_side_closes(rig):
    """正在平卖出那边，买入那边跌穿止损又没成交：也要接手，一起全平。"""
    rig.go()
    rig.wait(20, 103.6)
    rig.r.close("s")
    rig.ib.cap = 0
    rig.settle()
    rig.r.pos["b0"] = 40
    rig.wait(15, 90.0)
    assert rig.r.job.what == "all"


def test_fill_during_resync_is_not_a_mismatch(rig):
    """重连那几秒里刚好成交，持仓晚一步到：不算对不上。"""
    bought(rig)
    rig.gw.error(-1, 1100, "lost")
    rig.gw.pump(0)
    rig.ib.lag_pos, rig.ib.answers = True, False
    rig.gw.error(-1, 1102, "restored")
    rig.gw.pump(0)
    rig.ib.positions()
    rig.ib.say("positionEnd")
    rig.ib.say("accountSummaryEnd", 1)
    rig.ib.trade(103.6)
    rig.ib.say("execDetailsEnd", rig.ib.asked_execs)
    rig.gw.pump(0)
    rig.settle()
    assert rig.t.ready and rig.t.held[77] != rig.r.net
    rig.ib.positions()
    rig.wait(15, 103.5)
    assert "trouble" not in rig.r.holds


def test_oversize_close_is_pulled_even_while_cooling_down(rig):
    bought(rig)
    rig.ib.cap = 0
    rig.t.command("p" * 32, "flat", 101.5)
    rig.wait(5, 100.6)
    rig.r.job.retry_at = rig.ib.now + 60
    rig.t.off_since[rig.r.plan["plan_id"]] = rig.ib.now - 60
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    rig.settle()
    assert not rig.live("close") and not rig.live("stop")


@pytest.mark.parametrize("cap", [0, 20])
def test_limit_flat_without_a_stop_turns_into_a_plain_close(rig, cap):
    """限价平仓的止损一直挂不上，不能一直裸着；成交过一部分的也一样。"""
    bought(rig)
    rig.ib.reject["stop"] = (201, "Order rejected - reason:x")
    rig.ib.cap = cap
    rig.t.command("p" * 32, "flat", 100.7)
    rig.wait(5, 100.7)
    rig.ib.cap = 0
    rig.wait(35, 100.6)
    assert not rig.r.job.price
    rig.ib.cap = 10**9
    rig.wait(15, 100.6)
    assert rig.ib.pos == 0


def test_stop_cancelled_by_hand_is_put_back_on_a_limit_flat(rig):
    bought(rig)
    rig.ib.cap = 0
    rig.t.command("p" * 32, "flat", 101.5)
    rig.wait(5, 100.6)
    rig.ib.kill(rig.live("stop")[0])
    rig.wait(15, 100.6)
    assert [x.qty for x in rig.live("stop")] == [100] and rig.r.job.price == 101.5


def test_old_change_is_forgotten_once_accepted(rig):
    """早就改成了的单，后来部分成交又报错：不能退回改之前的价。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "take" and o.state == "live" and rig.ib.book[o.parent].state == "filled")
    rig.t.change(o, price=104.0)
    rig.wait(30, 100.6)
    assert o.before is None
    o.changed = rig.ib.now
    rig.t.on_error(o.oid, 201, "Order rejected - reason:x")
    assert o.price == 104.0


def test_slow_reject_still_rolls_back(rig):
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "take" and o.state == "live" and rig.ib.book[o.parent].state == "filled")
    was, rig.ib.swallow = o.price, True
    rig.t.change(o, price=104.0)
    rig.wait(40, 100.6)
    rig.t.on_error(o.oid, 201, "Order rejected - reason:x")
    assert o.price == was and o.refused


def test_hello_after_a_drop_is_not_fatal(rig):
    rig.gw.client.conn.up, rig.gw.up = False, False
    rig.gw.hello -= 60
    rig.gw._put(rig.gw._hello, 1)
    rig.gw.pump(0)
    assert not rig.gw.fatal


def test_order_echo_without_a_trigger_counts_as_accepted(rig):
    """限价单没有触发价，盈透给的是一个极大的数，要当成没填。"""
    bought(rig)
    o = next(o for o in rig.t.orders.values() if o.kind == "take" and o.state == "live" and rig.ib.book[o.parent].state == "filled")
    rig.t.change(o, price=104.0)
    rig.settle()
    rig.ib.now += 6
    rig.ib.book[o.oid].trigger = 1.7976931348623157e308
    rig.ib._open(rig.ib.book[o.oid])
    rig.gw.pump(0)
    assert o.before is None


def test_filled_limit_flat_is_not_given_another_stop(rig):
    """止损被拒过一次、补上了。限价那张成交时止损自动撤掉，成交消息晚一步：不能再补一张反手的。"""
    bought(rig)
    rig.ib.reject["stop"] = (201, "Order rejected - reason:x")
    rig.ib.cap = 0
    rig.t.command("p" * 32, "flat", 101.5)
    rig.wait(5, 100.6)
    del rig.ib.reject["stop"]
    rig.wait(10, 100.6)
    [stop] = rig.live("stop")
    sent = len(rig.ib.sent)
    rig.ib.kill(stop)
    rig.gw.pump(0)
    rig.settle()
    assert len(rig.ib.sent) == sent


def test_limit_flat_starts_its_own_clock(rig):
    """之前裸着的计时不算到新点的限价平仓头上。"""
    bought(rig)
    rig.ib.cap = 0
    rig.r.bare_since = rig.ib.now - 60
    rig.r.close("all", 101.5)
    assert rig.r.bare_since == 0


def test_limit_flat_with_both_refused_turns_into_a_plain_close(rig):
    bought(rig)
    for kind in ("stop", "close"):
        rig.ib.reject[kind] = (201, "Order rejected - reason:x")
    rig.t.command("p" * 32, "flat", 101.5)
    rig.wait(40, 100.6)
    assert not rig.r.job.price


def test_grid_waits_until_the_side_is_closed(rig):
    """正在平买入那边，网格又要收工：等平完再来，成交不会冲到别的账上。"""
    bought(rig)
    rig.ib.cap = 0
    rig.r.close("b")
    rig.settle()
    rig.r.rules.asked.append("grid")
    rig.settle()
    assert rig.r.job.what == "b" and rig.r.rules.asked == ["grid"]
    rig.ib.cap = 10**9
    rig.wait(20, 100.6)
    assert rig.ib.pos == 0 == rig.r.net and not rig.r.rules.asked


def test_times_with_a_dash_are_utc():
    from datetime import UTC, datetime

    from papertrader.gateway import exec_ts

    want = datetime(2026, 12, 31, 14, 30, 5, tzinfo=UTC).timestamp()
    assert exec_ts("20261231-14:30:05") == want == exec_ts("20261231 09:30:05 US/Eastern")


def test_old_mismatch_clock_does_not_survive_a_reconnect(rig):
    bought(rig)
    rig.t.off_since["p" * 32] = rig.ib.now - 60
    rig.drop()
    rig.connect()
    rig.settle()
    assert "p" * 32 not in rig.t.off_since


def test_real_mismatch_is_remembered_across_a_quick_reconnect(rig):
    """在别处卖了一半，程序又平掉剩下的；几秒内闪断重连。盈透那边已经是 0，不能照账上剩的再卖出去反手。"""
    bought(rig)
    rig.ib.pos = 60
    rig.ib.positions()
    rig.gw.pump(0)
    rig.wait(10, 100.6)
    rig.t.command("p" * 32, "flat")
    for _ in range(6):
        rig.settle()
    rig.ib.trade(100.6)
    rig.gw.pump(0)
    assert rig.ib.pos == 0 and rig.r.net == 40
    rig.gw.error(-1, 1100, "lost")
    rig.gw.error(-1, 1102, "restored")
    rig.gw.pump(0)
    rig.wait(20, 100.6)
    assert rig.ib.pos == 0


def test_ids_used_by_hand_orders_are_skipped(rig):
    """手动单用了更大的号，自己的新单号要跟上，不然盈透报重复。"""
    rig.go()
    n = rig.t.next_id
    rig.gw._open_order(n + 50, 0, 999, 1, 1, 0.0, 1.0, "Submitted", "", "")
    assert rig.t.next_id == n + 51
    rig.gw.nextValidId(n + 90)
    rig.gw.pump(0)
    assert rig.t.next_id == n + 90


@pytest.mark.parametrize("when", ["start", "running", "stuck"])
def test_id_used_by_a_hand_order_is_replaced_without_pausing(rig, when):
    """手动下单用掉了后面的号：换号重发，不停开仓、不多挂；一直撞才停下来等人。"""
    if when == "running":
        rig.go()
        rig.wait(10, 102.0)
    rig.ib.taken = 10**6 if when == "stuck" else rig.t.next_id + 40
    if when == "stuck":
        rig.ib.fresh = 5
    if when != "running":
        rig.go()
        rig.wait(90, 102.0)
        if when == "stuck":
            assert "Duplicate" in rig.r.holds["trouble"] and not rig.live("entry")
            assert len(rig.ib.sent) < 200
            return
    else:
        rig.wait(30, 100.4)  # 成交一档，之后要补挂和护住的都用新号
    rig.wait(30, 101.6)
    assert not rig.r.holds and len(rig.live("entry")) + (rig.ib.pos != 0) == 6
    assert rig.covered() == abs(rig.ib.pos)
