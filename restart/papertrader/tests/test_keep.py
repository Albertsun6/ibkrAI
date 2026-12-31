"""留仓：挂单全撤、股留着。看的是假盈透收到的报文和它那边剩下的单。

「找不到这张单其实还活着」「撤单不回话」「重新要一份持仓」都是假盈透的假设，真盈透要在模拟盘验证。
"""

import json
import time

import pytest
from fakeib import T0, FakeIB, Rig, plan
from papertrader import guard, keep, live
from papertrader.runner import EDITABLE
from papertrader.store import Store
from test_app import ask, put, world  # noqa: F401
from test_live import ME

from ibkr_engine.grid.auto_trade import mark

PID, END = "p" * 32, T0 + 7200
ALL = ("entry", "take", "guard", "clock", "stop", "solo")


class Kept:
    """点下留仓以后盯着：一张新单、改单都不许有，撤的只能是这条计划的。"""

    def __init__(self, rig, say=""):
        self.rig, self.n, self.c = rig, len(rig.ib.sent), len(rig.ib.cancels)
        assert rig.t.command(PID, "keep") == say
        rig.t.flush()

    def ok(self, ib=None):
        ib = ib or self.rig.ib
        assert len(ib.sent) == self.n and set(ib.cancels[self.c:]) <= set(self.rig.t.orders) & {r.orderId for r in ib.sent}  # 没发出去过的也不用撤
        return True


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def real(tmp_path, ib=None):
    """实盘那套规则。账号是编的。"""
    return Rig(Store(tmp_path, "live"), ib or FakeIB(accounts=ME, port=4001), port=4001, venue=live.Live(ME, lambda: {PID: mark(plan())}))


def view(rig):
    return rig.t.view()["plans"][PID]


def hold(rig, side=1):
    rig.go()
    rig.bar(100.4 if side > 0 else 103.6)
    rig.wait(20, 101.0 if side > 0 else 103.0)
    assert rig.ib.pos * side == rig.covered() >= 60
    return rig.ib.pos


def done(rig, n, note=""):
    v = view(rig)
    assert v["state"] == "已结束" and rig.ib.pos == n == v["pos"] and not rig.ib.active() and not [x for x in rig.ib.book.values() if x.state == "live"], v["note"]
    assert not note or v["note"] == note, v["note"]
    return True


# ---------- 正常：1、2、3 ----------
@pytest.mark.parametrize("strategy", ["1", "2"])
@pytest.mark.parametrize("side", [1, -1, 0])
@pytest.mark.parametrize("stop", [False, True])
def test_everything_goes_and_the_shares_stay(tmp_path, side, strategy, stop):
    rig = Rig(Store(tmp_path), plans=[plan(strategy=strategy)])
    n = hold(rig, side) if side else rig.go() or 0
    if stop and side:
        rig.t.command(PID, "hold")
        rig.settle()
    k = Kept(rig)
    rig.wait(15, 101.0)
    assert k.ok() and done(rig, n, {1: f"留仓 {n} 股", -1: f"留仓 空 {-n} 股", 0: "挂单已撤，手里没股"}[side])
    rig.wait(600, 97.0)  # 过了止损价、又回到挂单价，都不动
    rig.wait(60, 100.4)
    rig.ts = END - 10
    rig.wait(120, 101.0)
    assert k.ok() and rig.ib.pos == n


def test_half_filled_entry_with_both_kinds_of_stop(rig):
    """进场单成交 40 股，单独止损和附带止损都挂着：一次全撤，一张都不补。"""
    rig.go()
    rig.ib.cap, rig.ib.hang_cancel = 40, True
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.t.flush()
    rig.gw.pump(0)
    assert rig.ib.pos == 40 and rig.live("solo") and rig.live("guard")
    alive = {x.oid for x in rig.ib.book.values() if x.state == "live"}
    rig.ib.hang_cancel = False
    rig.ib.now += 6
    k = Kept(rig)
    assert set(rig.ib.cancels[k.c:]) >= {o for o in alive if not rig.t.orders[o].parent or rig.t.orders[rig.t.orders[o].parent].filled}
    rig.wait(15, 101.0)
    assert k.ok() and done(rig, 40, "留仓 40 股")


def test_cancels_go_out_all_at_once(rig):
    """不等前一张的回话：每一张活着的单都马上收到撤单。"""
    hold(rig)
    alive = {x.oid for x in rig.ib.book.values() if x.state == "live"}
    rig.ib.hang_cancel = True
    k = Kept(rig)
    assert set(rig.ib.cancels[k.c:]) == alive and view(rig)["note"].startswith(f"还有 {len(alive)} 张没撤掉")


def test_other_plans_and_hand_orders_stay(rig):
    hold(rig)
    rig.t.others[555] = {"con_id": 77, "client": 0}
    other = rig.t.add(plan(plan_id="q" * 32, num=2, symbol="WXYZ", start_ts=T0 + 90000), 78, "STK", 0.01)
    rig.t.orders[900] = type(next(iter(rig.t.orders.values())))(900, "q" * 32, "entry", "b0", 1, 10, 5.0, "HTAT2-900-entry", 78, state="live")
    k = Kept(rig)
    rig.wait(15, 101.0)
    assert k.ok() and 900 not in rig.ib.cancels and not other.kept and done(rig, 100)


# ---------- 排着队没发的 ----------
def test_queued_orders_and_changes_never_go_out(rig):
    hold(rig)
    b = next(o for o in rig.r.open(rig.t) if o.kind == "guard" and rig.t.orders[o.parent].filled)
    price = b.trigger
    rig.t.change(b, trigger=99.0, price=98.0)
    new = rig.t.new(rig.r, "solo", "b0", -1, 100, 97.0, trigger=98.0)
    rig.t.send(new)
    k = Kept(rig)
    assert k.ok() and new.done and new.oid not in rig.ib.cancels and b.trigger == price
    rig.wait(15, 101.0)
    assert done(rig, 100)


@pytest.mark.parametrize("kind", ["close", "solo", "entry"])
def test_nothing_gets_past_the_exit(rig, kind):
    """以后谁忘了看留仓标记，把单排进队里：flush 拦一次；绕过 flush，guard 再拦一次。"""
    hold(rig)
    k = Kept(rig)
    o = rig.t.new(rig.r, kind, "flat" if kind == "close" else "b0" if kind == "solo" else "b1", 1 if kind == "entry" else -1, 100, 100.0)
    rig.t.send(o)
    rig.t.flush()
    assert k.ok() and o.done
    x = rig.t.new(rig.r, kind, o.book, o.side, 100, 100.0)
    with pytest.raises(guard.Refused, match="留仓"):
        rig.gw.place(x, rig.r)
    assert k.ok()


def test_the_flush_stop_alone_is_enough(rig, monkeypatch):
    hold(rig)
    k = Kept(rig)
    placed = []
    monkeypatch.setattr(rig.gw, "place", lambda o, *a, **b: placed.append(o))
    rig.t.send(rig.t.new(rig.r, "solo", "b0", -1, 100, 97.0, trigger=98.0))
    o = next(o for o in rig.r.open(rig.t) if o.kind == "take" and o.state == "live")
    o.ending = False
    rig.t.change(o, price=105.0)
    rig.t.flush()
    assert not placed and k.ok()


# ---------- 撤不掉：4、5 ----------
@pytest.mark.parametrize("how", ["hang", "unknown"])
@pytest.mark.parametrize("kind", ["entry", "take", "guard", "clock"])
def test_one_kind_does_not_go(rig, kind, how):
    """一种单不回话，或者说找不到、其实还在：不算结束，写出还剩几张，一直撤，能撤了才结束。"""
    hold(rig)
    getattr(rig.ib, how).add(kind)
    k = Kept(rig)
    rig.wait(60, 101.0)
    left = [x for x in rig.ib.book.values() if x.state == "live"]
    v = view(rig)
    assert left and v["state"] == "运行" and v["doing"] == "留仓中" and k.ok()
    if how == "hang":
        assert v["note"].startswith(f"还有 {len(left)} 张没撤掉") and ("到点单" in v["note"]) == (kind == "clock")
        assert max(rig.ib.cancels.count(x.oid) for x in left) > 5
    getattr(rig.ib, how).clear()
    rig.wait(30, 101.0)
    assert k.ok() and done(rig, 100, "留仓 100 股")


def test_page_lists_what_is_still_there(rig):
    """没撤掉的照样列在挂单里，不能写「没有」；到点单不列，另写几张。"""
    hold(rig)
    rig.ib.hang_cancel = True
    before = view(rig)["orders"]
    Kept(rig)
    rig.wait(10, 101.0)
    assert view(rig)["orders"] == before and len(before) >= 6 and "到点单" in view(rig)["note"]


def test_fill_after_not_found(rig):
    """说找不到的那张随后成交了：记下来，不平仓。"""
    hold(rig)
    rig.ib.unknown = {"take"}
    k = Kept(rig)
    rig.settle()
    assert view(rig)["state"] == "运行"
    rig.ib.trade(103.6)
    rig.wait(20, 101.0)
    assert k.ok() and done(rig, 0, "没留住，止盈成交 100 股")


def told(rig, qty):
    """这一轮问的持仓给全了。"""
    rig.gw.positionMulti(rig.gw.rid, "x", "", type("C", (), {"conId": 77}), qty, 0.0)
    rig.gw.positionMultiEnd(rig.gw.rid)


def test_not_done_until_a_fresh_look(rig):
    """都说撤了，还要重新查一轮挂单、成交、持仓。"""
    hold(rig)
    rig.ib.answers = False  # 成交、持仓问了没回话
    k = Kept(rig)
    rig.wait(30, 101.0)
    assert not rig.r.open(rig.t) and view(rig)["state"] == "运行" and view(rig)["note"] == "核对中"
    rig.wait(70, 101.0)  # 一直没给全就断开重来；重连上会给全
    assert k.ok() and done(rig, 100)


def test_an_old_answer_does_not_count(rig):
    """上一轮成交晚到的「给全了」，不能当这一轮的。"""
    hold(rig)
    rig.ib.answers = False
    Kept(rig)
    rig.settle()
    rid = rig.gw.rid
    rig.gw.execDetailsEnd(rid - 1)
    rig.gw.positionEnd()
    rig.gw.pump(0)
    assert view(rig)["state"] == "运行" and rig.gw.phase == "execs"
    rig.gw.execDetailsEnd(rid)
    rig.gw.pump(0)
    assert view(rig)["state"] == "运行"
    told(rig, 100)
    rig.gw.pump(0)
    assert view(rig)["state"] == "已结束"


def test_old_answer_never_reorders_for_other_plans(rig):
    """旧的那份成交晚到「给全了」，不能拿来给别的计划对账：成交明细还没到，会当成单子没了又补一张。"""
    hold(rig)
    rig.ib.answers = False
    rig.ib.now += 30
    rig.gw.refresh()
    rig.gw.pump(0)
    rid, seen = rig.gw.rid, []
    rig.t.on_snapshot = lambda *a: seen.append(a)
    rig.gw.execDetailsEnd(rid - 1)
    rig.gw.pump(0)
    assert rid and not seen
    rig.gw.execDetailsEnd(rid)
    rig.gw.pump(0)
    assert len(seen) == 1


def test_slow_answers_are_waited_for(rig):
    """盈透每次都过了 20 秒才给全：定时要的那份排在后面，不能把正在查的清掉，不然永远核对不完。"""
    hold(rig)
    rig.ib.answers = False
    k = Kept(rig)
    rig.settle()
    rid = rig.gw.rid
    rig.wait(45, 101.0)
    assert rid and rig.gw.rid == rid and not rig.gw.again
    rig.ib.answers = True
    rig.gw.execDetailsEnd(rid)
    rig.gw.pump(0)
    assert k.ok() and done(rig, 100)


def test_late_list_end_after_giving_up(rig):
    """挂单列表给到一半就没下文：不在同一条连接上再问，断开重来，旧的「给全了」配不上新名单。"""
    hold(rig)
    rig.ib.hang, rig.ib.unknown = set(), {"take"}
    k = Kept(rig)
    rig.gw.fresh()
    rig.ib.snapshot, real_one = lambda: None, rig.ib.snapshot
    n = rig.gw.prove()
    rig.ts += 65
    rig.ib.now = float(rig.ts)
    rig.gw.refresh()
    assert rig.gw.stalled() and rig.gw.turn == n  # 没有再发一份
    rig.ib.snapshot, rig.ib.unknown = real_one, set()
    rig.wait(60, 101.0)
    assert k.ok() and done(rig, 100)


def test_book_says_fewer_than_the_broker(rig):
    """账上改小了、盈透没改：成交到账上那个数还没做完，剩下的要接着撤，不然会把留下的股卖掉。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    o = rig.t.orders[x.oid]
    rig.ib.refuse_change = {"take": (201, "no")}
    rig.t.change(o, qty=60)
    rig.t.flush()
    rig.ib.hang = {"take"}
    k = Kept(rig)
    assert o.qty == 60 and x.qty == 100
    rig.ib.fill(x, 60, x.price)
    rig.gw.pump(0)
    rig.ib.hang = set()
    rig.wait(60, 101.0)
    assert k.ok() and x.state == "dead" and rig.ib.pos == 40 and view(rig)["state"] == "已结束"


def test_book_got_smaller_when_partly_filled(rig):
    """进场单分两次成交，止盈账上记的是头一次的数；回「找不到」其实还在。成交到那个数以后也要接着撤。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    o = rig.t.orders[x.oid]
    o.qty = 40
    rig.ib.unknown = {"take"}
    k = Kept(rig)
    rig.ib.fill(x, 40, x.price)
    rig.gw.pump(0)
    rig.ib.unknown = set()
    rig.wait(60, 101.0)
    assert k.ok() and x.state == "dead" and rig.ib.pos == 60 and view(rig)["state"] == "已结束"


def test_fill_details_never_come(rig):
    """盈透说成交了、明细一直不来：写在等明细和两边的股数，一分钟后提醒，不写「没撤掉」。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    k = Kept(rig)
    rig.gw.orderStatus(x.oid, "Cancelled", 40, 60, 0.0, 9000 + x.oid, 0, 0.0, rig.t.venue.client_id, "", 0.0)
    rig.gw.pump(0)
    rig.wait(5, 101.0)
    v = view(rig)
    assert v["state"] == "运行" and v["note"].startswith("等 1 张的成交明细，账上 100 股") and not v["halt"]
    rig.wait(65, 101.0)
    assert "成交明细" in view(rig)["halt"] and "没撤掉" not in view(rig)["halt"] and "请核对" in view(rig)["halt"] and not view(rig)["note"] and k.ok()


def test_details_short_of_what_the_broker_filled(rig):
    """账上 60、盈透成交了 100，明细只来了 60：不能当做完，要等剩下的 40。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    rig.t.orders[x.oid].qty = 60
    k = Kept(rig)
    rig.gw.orderStatus(x.oid, "Filled", 100, 0, 0.0, 9000 + x.oid, 0, 0.0, rig.t.venue.client_id, "", 0.0)
    rig.t.on_exec(x.oid, "part.01.01", -1, 60, 103.6, rig.ib.now)
    rig.gw.pump(0)
    rig.wait(30, 101.0)
    assert view(rig)["state"] == "运行" and "成交明细" in view(rig)["note"] + view(rig)["halt"]
    rig.t.on_exec(x.oid, "rest.01.01", -1, 40, 103.6, rig.ib.now)
    rig.wait(10, 101.0)
    assert k.ok() and rig.r.net == 0 and view(rig)["state"] == "已结束"


def test_one_waits_for_details_while_another_hangs(rig):
    """一张等成交明细、另一张撤不掉：分开写，等明细的到一分钟照样提醒。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    rig.ib.hang = {"clock"}
    k, n = Kept(rig), len(rig.live("clock"))
    rig.gw.orderStatus(x.oid, "Cancelled", 40, 60, 0.0, 9000 + x.oid, 0, 0.0, rig.t.venue.client_id, "", 0.0)
    rig.gw.pump(0)
    rig.wait(70, 101.0)
    v = view(rig)
    assert k.ok() and f"还有 {n} 张没撤掉" in v["halt"] and "等 1 张的成交明细" in v["halt"] and "请核对" in v["halt"]


def test_list_from_before_the_break_is_thrown_away(rig):
    """挂单给到一半闪断：这份可能缺了一截，给全了也不能用，要重新问。"""
    hold(rig)
    rig.gw.fresh()
    rig.ib.snapshot, snap = lambda: None, rig.ib.snapshot
    rig.gw.refresh()
    rig.gw.error(-1, 1102, "restored")
    rig.gw.pump(0)
    seen = []
    rig.t.on_snapshot = lambda *a: seen.append(a)
    rig.gw.openOrderEnd()
    rig.gw.pump(0)
    assert not seen and rig.gw.phase == "orders"
    snap()
    rig.gw.pump(0)
    assert len(seen) == 1 and len(seen[0][0]) > 3


def test_app_starts_over_when_stalled(world):  # noqa: F811
    conn, rig, app, turn = world
    turn()
    rig.gw.phase, rig.gw.rid, rig.gw.since = "execs", -5, rig.ib.now - 61
    old = rig.gw.client
    turn()
    app.next_connect = 0
    turn(2)
    assert rig.gw.client is not old and rig.t.ready and not rig.gw.stalled()


def test_stalled_while_the_broker_is_away(world):  # noqa: F811
    """盈透那头断了（1100），没给全是正常的：不重连本机的 Gateway，不然会当成又连上了。"""
    conn, rig, app, turn = world
    turn()
    rig.gw.phase, rig.gw.rid, rig.gw.since = "execs", -5, rig.ib.now - 61
    old = rig.gw.client
    rig.gw.error(-1, 1100, "lost")
    app.next_connect = 0
    turn(3)
    assert rig.gw.client is old and rig.gw.alive() and not rig.t.connected


def test_dropped_right_before_the_cancel(rig):
    """撤单时正好断线：连上接着撤，不留着一句「没连上」。"""
    hold(rig)
    assert rig.t.command(PID, "keep") == ""
    rig.drop()
    rig.t.flush()
    assert not rig.r.holds
    rig.connect()
    rig.wait(30, 101.0)
    assert done(rig, 100) and not view(rig)["why"]


@pytest.mark.parametrize("says", ["PendingCancel", "Inactive"])
def test_said_cancelled_but_still_listed(rig, says):
    """回了「已撤」，挂单列表里却还在：以列表为准，隔 5 秒再撤，不刷屏。"""
    hold(rig)
    x = rig.live("take")[0]
    rig.ib.hang = {"take"}
    rig.ib.says.update((y.oid, says) for y in rig.live("take"))
    k = Kept(rig)
    rig.settle()
    for _ in range(12):
        for y in rig.live("take"):
            rig.gw.error(y.oid, 0, 202, "Order Canceled", "")
        rig.wait(5, 101.0)
        assert view(rig)["state"] == "运行"
    assert k.ok() and 3 <= rig.ib.cancels.count(x.oid) <= 14
    rig.ib.hang, rig.ib.says = set(), {}
    rig.wait(60, 101.0)
    assert k.ok() and done(rig, 100)


def test_asked_again_while_waiting_for_positions(rig):
    """等持仓的时候又要了一轮：这一轮查完接着查下一轮，不能就此没下文。"""
    hold(rig)
    rig.ib.answers = False
    k = Kept(rig)
    rig.settle()
    rig.gw.execDetailsEnd(rig.gw.rid)
    rig.gw.pump(0)
    assert rig.gw.phase == "held"
    rig.r.kept["turn"] = 0  # 中间有动静
    rig.wait(5, 101.0)
    assert rig.gw.again and rig.gw.turn == 2
    rig.ib.answers = True
    told(rig, 100)
    rig.gw.pump(0)
    rig.wait(10, 101.0)
    assert k.ok() and done(rig, 100)


def test_old_positions_do_not_count(rig):
    """以前问的持仓晚到，不能当这一轮的；别的计划的持仓不受影响。"""
    hold(rig)
    rig.t.held[78] = 90
    rig.ib.answers = False
    Kept(rig)
    rig.settle()
    rig.gw.execDetailsEnd(rig.gw.rid)
    rig.gw.positionEnd()
    rig.gw.positionMulti(rig.gw.rid - 1, "x", "", type("C", (), {"conId": 77}), 40, 0.0)
    rig.gw.positionMultiEnd(rig.gw.rid - 1)
    rig.gw.pump(0)
    assert rig.gw.phase == "held" and view(rig)["state"] == "运行"
    rig.gw.positionMultiEnd(rig.gw.rid)  # 这一轮说手里没有
    rig.gw.pump(0)
    assert view(rig)["note"] == "留仓 100 股，盈透那边是 0 股，请核对" and rig.t.held[78] == 90


@pytest.mark.parametrize("keep", [True, False])
def test_lost_list_starts_over_on_a_new_connection(rig, keep):
    """挂单列表 60 秒没给全：谁都不能在同一条连接上再问，旧的「给全了」会配上空名单，把别的计划活着的平仓单当没了。"""
    hold(rig)
    rig.ib.hang = {"take"}
    if keep:
        Kept(rig)
        rig.settle()
    rig.gw.fresh()
    rig.ib.snapshot, real_one, asked = lambda: asked.append(1), rig.ib.snapshot, []
    rig.gw.refresh()
    rig.ib.now += 61
    rig.gw.refresh()
    rig.gw.refresh(later=True)
    assert len(asked) == 1 and rig.gw.stalled()
    rig.ib.snapshot = real_one


def test_slow_lists_still_finish(rig):
    """挂单每 25 秒才给全、「找不到」一直催：每一份都用上，不会一份份丢掉、永远对不了账。"""
    hold(rig)
    rig.gw.fresh()
    seen, real_one = [], rig.t.on_snapshot
    rig.t.on_snapshot = lambda *a: (seen.append(a), real_one(*a))
    rig.ib.snapshot, snap = lambda: None, rig.ib.snapshot
    for _ in range(4):
        rig.gw.refresh()
        for _ in range(5):
            rig.gw.refresh(later=True)
            rig.wait(5, 101.0)
        snap()
        rig.gw.pump(0)
    assert len(seen) == 4 and not rig.r.holds


def test_each_wait_has_its_own_clock(rig):
    """成交等 40 秒、持仓等 25 秒：每一步各算各的，不因为加起来过了 60 秒就断线。"""
    hold(rig)
    rig.ib.answers = False
    k, drops = Kept(rig), []
    rig.drop, real_one = lambda: drops.append(1), rig.drop
    rig.settle()
    rig.wait(40, 101.0)
    rig.gw.execDetailsEnd(rig.gw.rid)
    rig.gw.pump(0)
    rig.wait(25, 101.0)
    told(rig, 100)
    rig.gw.pump(0)
    assert not drops and k.ok() and done(rig, 100)


def test_list_misses_one_then_shows_it_again(rig):
    """有一份列表漏了它，后来又以「正在撤」冒出来：照样当没撤掉、接着撤；已经结束的也一样。"""
    hold(rig)
    x = rig.live("clock")[0]
    rig.ib.hang = {"take"}
    k = Kept(rig)
    rig.settle()
    assert rig.t.orders[x.oid].state == "dead"
    x.state = "live"
    rig.ib.says[x.oid] = "PendingCancel"
    rig.ib.hang = {"take", "clock"}
    n = rig.ib.cancels.count(x.oid)
    rig.wait(60, 101.0)
    assert k.ok() and rig.ib.cancels.count(x.oid) >= n + 5 and "到点单" in view(rig)["note"]
    rig.ib.hang, rig.ib.says = set(), {}
    rig.wait(60, 101.0)
    assert done(rig, 100)
    x.state = "live"
    rig.ib.says[x.oid] = "PendingCancel"
    rig.wait(30, 101.0)
    assert k.ok() and x.state == "dead" and done(rig, 100)


def test_perm_was_wrong_before_keep(rig):
    """点之前就报过一次对不上的永久编号：认第一次的，不能被盖掉，不然换了单号还挂着的那张找不到。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    was = rig.t.orders[x.oid].perm
    rig.gw.orderStatus(x.oid, "Submitted", 0, 100, 0.0, 4242, 0, 0.0, rig.t.venue.client_id, "", 0.0)
    rig.gw.pump(0)
    assert was and rig.t.orders[x.oid].perm == was
    k = Kept(rig)
    moved = type(x)(**{**vars(x), "oid": 7000, "state": "live"})
    x.state = "dead"
    rig.ib.book[7000], rig.ib.perm[7000] = moved, was
    rig.wait(60, 101.0)
    assert k.ok() and view(rig)["state"] == "运行" and "对不上" in view(rig)["halt"]


def test_status_alone_tells_the_real_size(rig):
    """账上 60、盈透 100，成交 60 后只来了「还剩 40」：不等下一份列表就接着撤。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    o = rig.t.orders[x.oid]
    o.qty, rig.ib.hang = 60, {"take", "clock"}
    Kept(rig)
    rig.gw.orderStatus(x.oid, "Submitted", 60, 40, 0.0, 9000 + x.oid, 0, 0.0, rig.t.venue.client_id, "", 0.0)
    rig.t.on_exec(x.oid, "part.01.01", -1, 60, 103.6, rig.ib.now)
    rig.gw.pump(0)
    assert o.qty == 100 and o in rig.r.open(rig.t)


def test_asked_twice_and_the_disk_fails(world, monkeypatch):  # noqa: F811
    """已经在留仓，重复的指令没存成：还是在留仓。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    hold(rig)
    rig.ib.hang = {"take"}
    ask(rig, "keep")
    turn()
    assert rig.r.kept
    ask(rig, "keep")
    monkeypatch.setattr(rig.store, "reply", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        app.commands()
    assert rig.r.kept and rig.t.view()["plans"][PID]["kept"]


def test_same_order_under_a_new_number(rig):
    """单号换了、永久编号还是那个：我们撤不了，不能说结束，要提醒。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    k = Kept(rig)
    moved = type(x)(**{**vars(x), "oid": 7000, "state": "live"})
    rig.ib.book[7000], rig.ib.perm[7000] = moved, 9000 + x.oid
    rig.wait(60, 101.0)
    v = view(rig)
    assert k.ok() and v["state"] == "运行" and "1 张和盈透对不上" in v["halt"] and 7000 not in rig.ib.cancels
    seen, real_one = [], rig.t.on_snapshot
    rig.t.on_snapshot = lambda *a: (real_one(*a), seen.append(rig.t.orders[x.oid].state))
    rig.wait(60, 101.0)
    assert len(seen) >= 2 and set(seen) == {"live"}  # 每来一份列表，提醒都还在，不一闪一闪
    moved.state = "dead"
    rig.wait(60, 101.0)
    assert k.ok() and done(rig, 100)


def test_not_found_is_tried_again_while_another_hangs(rig):
    """一张回「找不到」、另一张不回话：两张都算没撤掉，都接着撤。"""
    hold(rig)
    rig.ib.unknown, rig.ib.hang = {"clock"}, {"take"}
    k = Kept(rig)
    n = len(rig.live("clock"))
    rig.wait(60, 101.0)
    x = rig.live("clock")[0]
    assert k.ok() and f"到点单 {n} 张" in view(rig)["note"] and rig.ib.cancels.count(x.oid) >= 8


def test_fill_of_someone_elses_order(rig):
    """单号一样、其实是另一张单的成交：不记到这条账上，提醒。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    k = Kept(rig)
    rig.gw.execDetails(-1, type("C", (), {"conId": 999}), type("E", (), dict(clientId=rig.t.venue.client_id, permId=4242, orderId=x.oid, execId="zz.01.01", side="SLD", shares=100, price=5.0, time="20260106 15:30:00 UTC")))
    rig.gw.pump(0)
    assert rig.r.net == 100 and "对不上" in rig.r.holds["trouble"] and k.ok()


def test_parent_that_does_not_match_is_not_cancelled(rig):
    """子单晚到的撞号错误会顺手撤父单：父单对不上的不能撤，出口也拦。"""
    hold(rig)
    e = rig.live("entry")[0]
    rig.ib.hang_cancel = True
    Kept(rig)
    n = rig.ib.cancels.count(e.oid)
    rig.t.orders[e.oid].alien = True
    kid = next(o for o in rig.t.orders.values() if o.parent == e.oid)
    kid.state = "new"
    rig.gw.error(kid.oid, 0, 103, "Duplicate order id", "")
    rig.gw.pump(0)
    assert rig.ib.cancels.count(e.oid) == n and not rig.r.holds
    with pytest.raises(guard.Refused):
        rig.gw.cancel(rig.t.orders[e.oid])


def test_still_listed_while_being_cancelled(rig):
    """撤单回「找不到」，挂单列表里却还有它、状态是正在撤：不算撤掉，隔 5 秒再撤。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    rig.ib.unknown, rig.ib.says[x.oid] = {"take"}, "PendingCancel"
    k = Kept(rig)
    for _ in range(40):
        rig.t.tick()
        rig.t.flush()
        rig.gw.pump(0)
        rig.ib.now += 0.5
    assert view(rig)["state"] == "运行" and rig.t.orders[x.oid].state == "live" and 2 <= rig.ib.cancels.count(x.oid) <= 5
    rig.ib.unknown, rig.ib.says = set(), {}
    rig.wait(60, 101.0)
    assert k.ok() and done(rig, 100)


def test_fill_during_the_look_starts_a_new_one(rig):
    """正在核对时又来一笔成交：这一轮不算，重新查。"""
    hold(rig)
    rig.ib.answers = False
    Kept(rig)
    rig.settle()
    rig.gw.execDetailsEnd(rig.gw.rid)
    rig.gw.pump(0)
    assert rig.gw.phase == "held"
    x = next(o for o in rig.t.orders.values() if o.kind == "take" and o.book == "b0")
    rig.t.on_exec(x.oid, "late.01.01", -1, 40, 103.6, rig.ib.now)
    told(rig, 100)
    rig.gw.pump(0)
    assert rig.r.net == 60 and view(rig)["state"] == "运行"


def test_dropped_during_the_look(rig):
    """核对到一半断线：连上马上重新查，不用干等。"""
    hold(rig)
    rig.ib.answers = False
    k = Kept(rig)
    rig.settle()
    assert rig.r.kept["turn"]
    rig.drop()
    rig.gw.fresh()  # 和 Gateway.connect 一样
    rig.connect()
    rig.wait(15, 101.0)
    assert k.ok() and done(rig, 100)


def test_killed_elsewhere_while_keeping(rig):
    """留仓中，单子在别处没了也算没了：不提醒「进场单没了」，也不停在那。"""
    hold(rig)
    rig.ib.hang_cancel = True
    k = Kept(rig)
    x = rig.live("entry")[0]
    rig.t.orders[x.oid].ending = False  # 就像撤单还没发出去，它先没了
    rig.ib.kill(x)
    rig.gw.pump(0)
    assert not rig.r.holds
    rig.ib.hang_cancel = False
    rig.wait(15, 101.0)
    assert k.ok() and done(rig, 100, "留仓 100 股") and not rig.r.holds


def test_missed_fill_turns_up_in_the_look(rig):
    """撤单途中成交了，明细没推过来：查成交那一步补上，再查一轮才结束。"""
    hold(rig)
    rig.ib.hang = {"take"}
    k = Kept(rig)
    rig.ib.mute = True
    rig.ib.cap = 40
    rig.ib.trade(103.6)
    rig.ib.mute, rig.ib.hang = False, set()
    rig.wait(30, 101.0)
    assert k.ok() and done(rig, 60, "留仓 60 股，止盈成交 40 股")


def test_perm_does_not_match(rig):
    """单号是我们的，永久编号对不上：不撤它，提醒；它没了才结束。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    rig.ib.perm[x.oid] = 4242
    rig.gw.refresh()
    rig.gw.pump(0)
    k = Kept(rig)
    rig.wait(30, 101.0)
    v = view(rig)
    assert x.oid not in rig.ib.cancels and v["state"] == "运行" and "1 张和盈透对不上" in v["halt"] and k.ok()
    rig.gw.orderStatus(x.oid, "Cancelled", 0, 100, 0.0, 4242, 0, 0.0, rig.t.venue.client_id, "", 0.0)  # 那是另一张单的消息
    rig.gw.pump(0)
    assert "1 张和盈透对不上" in view(rig)["halt"] and not [1 for (b,) in rig.store.conn.execute("SELECT body FROM sent WHERE oid=? AND what='status'", (x.oid,)) if "Cancelled" in b]
    x.state = "dead"  # 用户自己处理掉了
    rig.wait(60, 101.0)
    assert k.ok() and done(rig, 100)


def test_perm_mismatch_changes_nothing_without_keep(rig):
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    rig.ib.perm[x.oid] = 4242
    rig.wait(60, 101.0)
    y = next(o for o in rig.r.open(rig.t) if o.kind == "entry")
    assert rig.t.odd(y.oid, 777) is False  # 不留仓就不拦它的消息
    assert not rig.r.holds and rig.t.command(PID, "flat") == ""
    rig.wait(30, 101.0)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


# ---------- 途中、结束后成交：6、8 ----------
def test_late_fill_after_it_is_over(rig):
    hold(rig)
    rig.ib.slow = True
    rig.ib.cap = 20
    rig.ib.trade(103.6)
    late, rig.ib.late, rig.ib.slow = rig.ib.late, [], False
    rig.ib.missed = {e[1] for e in rig.ib.execs[1:]}  # 止盈和卖出那一档各 20 股
    for e in rig.ib.execs[1:]:
        rig.ib.book[e[0]].filled = 0  # 撤单的回话里也没提成交了几股
    k = Kept(rig)
    rig.wait(20, 101.0)
    assert view(rig)["state"] == "已结束" and view(rig)["pos"] == 100 and "盈透那边是 60 股" in view(rig)["note"]
    was = view(rig)["realized"]
    for name, args in late:
        if name in ("execDetails", "commissionAndFeesReport"):
            getattr(rig.gw, name)(*args)
    rig.gw.pump(0)
    rig.wait(60, 101.0)
    v = view(rig)
    assert k.ok() and done(rig, 60) and v["realized"] != was and "结束后又成交 40 股" in v["note"] and "盈透那边" not in v["note"]


def test_order_shows_up_again_after_it_is_over(rig):
    """结束以后盈透那边又冒出来一张活着的：接着撤，不重新开跑。"""
    hold(rig)
    x = next(x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0")
    k = Kept(rig)
    rig.wait(15, 101.0)
    assert view(rig)["state"] == "已结束"
    x.state, x.qty, rig.ib.hang = "live", 100, {"take"}
    rig.gw.refresh()
    rig.gw.pump(0)
    assert view(rig)["state"] == "运行" and view(rig)["note"] == "还有 1 张没撤掉"
    rig.ib.hang = set()
    rig.wait(30, 101.0)
    assert k.ok() and x.state == "dead" and done(rig, 100)


def test_clock_wins(rig):
    """截止前点了留仓，到点单没撤掉、先成交了：写明被盈透平掉，不写留仓成功。"""
    hold(rig)
    rig.wait(END - 60 - rig.ts, 101.0)
    rig.ib.hang_cancel = True
    k = Kept(rig)
    rig.wait(50, 101.0)
    assert "可能" not in view(rig)["note"] and not view(rig)["halt"]
    rig.ts = END - 5
    rig.ib.cap = 0
    rig.wait(10, 101.0)
    assert "可能被盈透平掉" in view(rig)["halt"] and not view(rig)["note"]  # 同一句不写两遍
    rig.ib.cap = 10**9
    rig.wait(10, 101.0)
    rig.ib.hang_cancel = False
    rig.wait(40, 101.0)
    assert k.ok() and done(rig, 0, "没留住，到点单成交 100 股，被盈透平掉")


def test_turned_around(rig):
    """两种止损都撤不掉、都成交了，反了方向：马上提醒，不自己买卖。"""
    rig.go()
    rig.ib.cap, rig.ib.hang_cancel = 40, True
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.t.flush()
    rig.gw.pump(0)
    k = Kept(rig)
    rig.ib.cap = 1000
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.ib.hang_cancel, rig.ib.hang = False, {"guard", "solo"}
    rig.wait(10, 100.6)
    rig.wait(10, 97.9)
    assert rig.ib.pos < 0 and "反了方向" in view(rig)["halt"]
    rig.wait(30, 101.0)
    assert k.ok() and rig.ib.pos < 0 and "反了方向" in view(rig)["note"] and view(rig)["state"] == "已结束"


# ---------- 断线、跨截止、重启：7 ----------
@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("live_", [False, True])
def test_dropped_across_the_deadline(tmp_path, restart, live_):
    a = real(tmp_path) if live_ else Rig(Store(tmp_path))
    hold(a)
    a.wait(END - 60 - a.ts, 101.0)
    a.ib.hang_cancel = True
    k = Kept(a)
    a.store.save(a.t)
    a.drop()
    a.ib.hang_cancel = False
    for x in a.live("clock"):
        x.state = "dead"  # 到点单撤掉了，回话没收到
    a.wait(120, 101.0)
    b = a
    if restart:
        b = real(tmp_path, a.ib) if live_ else Rig(Store(tmp_path), a.ib)
        b.ts, b.ib.now = a.ts, float(a.ts)
    else:
        a.connect()
    b.wait(60, 101.0)
    assert k.ok(b.ib) and done(b, 100, "留仓 100 股")


@pytest.mark.parametrize("n", [0, 1, 7])
def test_killed_halfway_through_the_cancels(tmp_path, n):
    a = Rig(Store(tmp_path))
    hold(a)
    real_cancel = a.gw.cancel
    left = [n]

    def cancel(o):
        if not left[0]:
            raise KeyboardInterrupt
        left[0] -= 1
        real_cancel(o)

    a.gw.cancel = cancel
    sent = len(a.ib.sent)
    with pytest.raises(KeyboardInterrupt):
        assert a.t.command(PID, "keep") == ""
        a.t.flush()
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    b.wait(30, 101.0)
    assert len(b.ib.sent) == sent and done(b, 100)


def test_upgraded_halfway(tmp_path, monkeypatch):
    """程序换了版本再起来：不停在「核对后再恢复」，接着撤。"""
    a = Rig(Store(tmp_path))
    hold(a)
    a.ib.hang_cancel = True
    k = Kept(a)
    a.store.save(a.t)
    monkeypatch.setattr("papertrader.store.CODE", "new")
    a.ib.hang_cancel = False
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    b.wait(30, 101.0)
    assert k.ok(b.ib) and done(b, 100) and not b.r.holds


@pytest.mark.parametrize("where", ["claim", "command", "save", "reply"])
def test_killed_while_taking_the_order(world, monkeypatch, where):  # noqa: F811
    """接指令到存账之间被杀：要么没接、重启后接着办，要么已经算数，不会接了又丢。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    hold(rig)
    sent, reply = len(rig.ib.sent), ask(rig, "keep")
    owner = rig.t if where == "command" else rig.store
    real_one = getattr(owner, where)

    def boom(*a, **b):
        out = real_one(*a, **b)
        if where != "save" or a[0].runners[PID].kept:
            raise KeyboardInterrupt
        return out

    monkeypatch.setattr(owner, where, boom)
    with pytest.raises(KeyboardInterrupt):
        app.once(0)
    assert reply() is None and not rig.r.kept  # 没存成，页面不能写成在留仓
    rig.store.conn.close()
    b = Rig(Store(rig.store.dir), rig.ib, plans=[])
    b.ts, b.ib.now = rig.ts, float(rig.ts)
    again = type(app)(b.store, b.t, b.gw)
    again.next_plans = again.next_connect = time.monotonic() + 999
    b.t.synced = False
    again.commands()
    assert b.store.commands()  # 还没核对完，先不接，也不说不行
    b.t.synced = True
    for _ in range(20):
        again.once(0)
        b.ib.now += 1
    assert b.store.conn.execute("SELECT reply FROM commands").fetchall() == [("",)] and len(b.ib.sent) == sent and done(b, 100)


def test_too_old_to_do(world):  # noqa: F811
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    reply = ask(rig, "keep", at=rig.ib.now - 100)
    turn()
    assert "没有执行" in reply() and not rig.r.kept


def test_saved_before_the_first_cancel(rig):
    hold(rig)
    seen = []
    real_cancel = rig.gw.cancel
    rig.gw.cancel = lambda o: (seen.append(bool(Rig(Store(rig.store.dir), FakeIB()).r.kept)) if not seen else None, real_cancel(o))
    rig.t.command(PID, "keep")
    rig.t.flush()
    assert seen == [True]


# ---------- 什么时候不能点 ----------
def test_when_it_is_refused(rig):
    hold(rig)
    rig.t.synced = False
    assert "没连上" in rig.t.command(PID, "keep")
    rig.t.synced = True
    rig.ib.now = END - 30.0
    assert "来不及" in rig.t.command(PID, "keep")
    rig.ib.now = END - 31.0
    rig.r.rules.asked.append("grid")
    assert "正在平仓" in rig.t.command(PID, "keep")
    rig.r.rules.asked.clear()
    for what in ("all", "grid", "b"):
        rig.r.job = None
        rig.r.close(what)
        assert "正在平仓" in rig.t.command(PID, "keep")
    rig.r.job = None
    assert not rig.r.kept and rig.t.command(PID, "keep") == ""


@pytest.mark.parametrize("action", ["hold", "resume", "flat", "edit", "keep"])
def test_no_way_back(rig, action):
    hold(rig)
    rig.ib.hang = {"take"}
    k = Kept(rig)
    token = json.dumps({**{x: rig.r.plan[x] for x in EDITABLE}, "end_ts": END + 600})
    assert rig.t.command(PID, action, token=token) == "已经留仓了"
    rig.wait(20, 101.0)
    rig.ib.hang = set()
    rig.wait(20, 101.0)
    assert k.ok() and done(rig, 100) and rig.t.command(PID, action, token=token)


def test_not_started_yet(rig):
    assert rig.t.command(PID, "keep") and not rig.r.kept


# ---------- 各处自动动作（评审第三节） ----------
AUTO = {
    "保证金不够": lambda rig: rig.t.account.update(ExcessLiquidity=1.0),
    "行情停了": lambda rig: [setattr(f, "kind", 0) for f in rig.t.feeds.values()],
    "规则要收网格": lambda rig: rig.r.rules.asked.append("grid"),
    "有人叫它平仓": lambda rig: rig.r.close("all"),
    "过了截止": lambda rig: rig.r.beat(rig.t),
    "规则又活了": lambda rig: setattr(rig.r.rules, "active", True),
    "持仓对不上": lambda rig: rig.t.held.update({77: 60}),
    "单号撞了": lambda rig: rig.gw.error(max(rig.t.orders), 0, 103, "Duplicate order id", ""),
    "没有止损太久": lambda rig: setattr(rig.r, "bare_since", 1.0),
}


@pytest.mark.parametrize("why", AUTO)
@pytest.mark.parametrize("over", [False, True])
def test_nothing_starts_by_itself(rig, why, over):
    hold(rig)
    rig.ib.hang_cancel = True
    k = Kept(rig)
    if over:
        rig.ib.hang_cancel = False
        rig.wait(15, 101.0)
    AUTO[why](rig)
    rig.wait(30, 97.5) if over else rig.wait(30, 101.0)
    rig.wait(60, 100.4) if over else rig.wait(60, 101.0)
    rig.ib.hang_cancel = False
    rig.wait(40, 101.0)
    assert k.ok() and done(rig, 100) and not rig.r.job and (why == "单号撞了" or not rig.r.holds)


# ---------- 结束以后：9、10 ----------
def test_sold_some_by_hand(rig):
    hold(rig)
    rig.ib.pos = 40
    rig.ib.positions()
    rig.gw.pump(0)
    k = Kept(rig)
    rig.wait(15, 101.0)
    assert k.ok() and view(rig)["state"] == "已结束" and view(rig)["note"] == "留仓 100 股，盈透那边是 40 股，请核对"


def test_pnl_stays(rig):
    hold(rig)
    Kept(rig)
    rig.wait(15, 101.0)
    a = view(rig)
    assert a["floating"] == 60.0 and a["last"] == 101.0 and not a["unpriced"]
    rig.wait(30, 103.0)
    rig.store.save(rig.t)
    b = Rig(Store(rig.store.dir), rig.ib)
    for v in (view(rig), view(b)):
        assert (v["floating"], v["realized"], v["last"], v["lots"], v["note"]) == (60.0, a["realized"], 101.0, a["lots"], a["note"])
    rig.gw.commissionAndFeesReport(type("R", (), {"execId": rig.r.fills[0].exec_id, "commissionAndFees": 3.0}))
    rig.gw.pump(0)
    assert view(rig)["realized"] == a["realized"] - 2.0 and view(rig)["floating"] == 60.0


def test_no_price_when_it_ends(tmp_path):
    rig = real(tmp_path)
    hold(rig)
    rig.ib.now += 20
    k = Kept(rig)
    for _ in range(4):
        rig.settle()
    v = view(rig)
    assert v["state"] == "已结束" and v["unpriced"] and k.ok()
    rig.wait(20, 103.0)
    assert view(rig)["unpriced"] and view(rig)["floating"] == 0.0


def test_next_plan_waits_for_a_flat_account(rig):
    hold(rig)
    Kept(rig)
    rig.wait(15, 101.0)
    r = rig.t.add(plan(plan_id="q" * 32, num=2, start_ts=rig.ts + 60), 77, "STK", 0.01)
    assert "没清零" in rig.t.start_error(r)


def test_old_books_have_no_mark(tmp_path):
    a = Rig(Store(tmp_path))
    hold(a)
    del a.r.__dict__["kept"]
    for o in a.t.orders.values():
        del o.__dict__["alien"]
    a.store.save(a.t)
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    b.wait(20, 101.0)
    assert not b.r.kept and b.covered() == 100 and keep.refuse(b.t, b.r) == ""
