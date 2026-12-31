"""到点开始前先问保证金（ADR-0042 第 2 节）。判据是假盈透那头有没有收到下单报文。金额、价格全是编的。"""

import threading
import time
from types import SimpleNamespace as NS

import pytest
from fakeib import PLACE, T0, Rig, plan
from papertrader.afford import UNASKED, Gate, _thread
from papertrader.store import Store

from ibkr_engine.orderd.ask import Answer

SHORT = Answer("short", "保证金不够，差 500 美元（要 10,500，有 10,000）")
OK, UNKNOWN = Answer("ok"), Answer("unknown", "没问到盈透")
Q = "q" * 32


class Asked:
    """问了还没回话的排在 box 里，测试说什么时候回、回什么。"""

    def __init__(self, rig):
        self.rig, self.box, self.plans, self.say = rig, [], [], OK
        rig.t.afford.spawn, rig.t.afford.ask = self.box.append, self._ask

    def _ask(self, r, accounts):
        self.plans.append(dict(r.plan))
        return self.say(r) if callable(self.say) else self.say

    def reply(self, say, n=0):
        self.say = say
        self.box.pop(n)()
        self.rig.t.tick()
        self.rig.t.flush()
        self.rig.gw.pump(0)


def rigged(tmp_path, *plans, **k):
    rig = Rig(Store(tmp_path), plans=list(plans) or None, **k)
    return rig, Asked(rig)


def second(rig, **over):
    r = rig.t.add(plan(plan_id=Q, num=2, symbol="WXYZ", **over), 78, "STK", 0.01)
    rig.t.feeds["WXYZ"].kind = 1
    return r


def silent(rig):
    return PLACE not in rig.ib.wire


def told(rig):
    return [tuple(x) for x in rig.store.conn.execute("SELECT num, bad, body FROM told")]


# ---------- 问到了 ----------
def test_waits_for_the_answer_then_starts_at_once(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    rig.wait(20, 102.0)
    assert silent(rig) and rig.r.state == "待开" and len(a.box) == 1
    assert rig.t.view()["plans"]["p" * 32]["doing"] == "正在算保证金"
    a.reply(OK)  # 没有新的 5 秒线
    assert rig.r.state == "运行" and len(rig.live("entry")) == 6
    assert not rig.t.view()["plans"]["p" * 32]["doing"] and not told(rig)


def test_short_never_starts_and_says_how_much(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(SHORT)
    rig.wait(60, 102.0)
    assert silent(rig) and (rig.r.state, rig.r.note) == ("没跑", SHORT.text)
    assert told(rig) == [(1, 1, "AT1 没跑：" + SHORT.text)] and not a.box


def test_whole_plan_is_asked(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(OK)
    assert [(p["shares"], p["low"], p["high"]) for p in a.plans] == [(300, 100.0, 104.0)]


def test_new_orders_use_ids_after_the_trial(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(Answer("ok", order_id=500))
    assert min(rig.ib.book) == 501


# ---------- 没问到 ----------
def test_unknown_asks_again_then_gives_up_after_two_minutes(tmp_path):
    rig, a = rigged(tmp_path)
    rig.t.afford.spawn, a.say = (lambda go: go()), UNKNOWN
    rig.go()
    rig.wait(120, 102.0)
    assert rig.r.state == "待开" and 20 <= len(a.plans) <= 41
    rig.wait(5, 102.0)
    assert silent(rig) and (rig.r.state, rig.r.note) == ("没跑", UNASKED)
    assert told(rig) == [(1, 1, "AT1 没跑：" + UNASKED)]  # 右上角提醒，只说一次


def test_unknown_then_enough_starts(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(UNKNOWN)
    assert silent(rig) and not a.box  # 隔几秒才再问
    rig.wait(5, 102.0)
    a.reply(OK)
    assert len(rig.live("entry")) == 6


def test_no_answer_at_all_gives_up(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    rig.wait(125, 102.0)
    assert silent(rig) and (rig.r.state, rig.r.note) == ("没跑", UNASKED)
    assert told(rig) == [(1, 1, "AT1 没跑：" + UNASKED)]  # 右上角提醒，只说一次
    a.reply(OK)  # 过了时间才回话
    rig.wait(10, 102.0)
    assert silent(rig) and rig.r.state == "没跑"


@pytest.mark.parametrize("ask", [None, lambda r, accounts: 1 / 0])
def test_nobody_to_ask_or_a_crash_is_not_a_yes(tmp_path, ask):
    rig, a = rigged(tmp_path)
    rig.t.afford.ask, rig.t.afford.spawn = ask or Gate(rig.t).ask, lambda go: go()
    rig.go()
    rig.wait(125, 102.0)
    assert silent(rig) and rig.r.note == UNASKED


@pytest.mark.parametrize(("p", "left"), [
    (plan(), 120),
    (plan(end_ts=T0 + 60), 55),
    (plan(start_ts=T0 + 10 * 3600 - 60, end_ts=T0 + 10 * 3600 + 600), 55),  # 美东 20:00 停盘
])  # fmt: skip
def test_does_not_wait_past_the_end_or_the_halt(tmp_path, p, left):
    rig, a = rigged(tmp_path, p)
    r = rig.r
    assert rig.t.afford.until(r) == p["start_ts"] + 120  # 还没问过的照旧
    rig.t.afford.tried.add(p["plan_id"])
    assert rig.t.afford.until(r) == p["start_ts"] + left


def test_gives_up_before_the_end(tmp_path):
    rig, a = rigged(tmp_path, plan(end_ts=T0 + 60))
    rig.go()
    rig.wait(60, 102.0)
    assert silent(rig) and (rig.r.state, rig.r.note) == ("没跑", UNASKED)
    assert told(rig) == [(1, 1, "AT1 没跑：" + UNASKED)]  # 右上角提醒，只说一次


# ---------- 等的时候变了 ----------
def edited(rig):
    new = {**rig.r.plan, "shares": 600}
    rig.t.latest = lambda p: new


def dropped(rig):
    rig.drop()
    rig.connect()


def other_account(rig):
    rig.gw.client.accounts = ["DU00000000"]


def other_contract(rig):
    rig.r.con_id = 79


@pytest.mark.parametrize("change", [edited, dropped, other_account, other_contract])
def test_an_answer_to_the_old_question_does_not_start_it(tmp_path, change):
    rig, a = rigged(tmp_path)
    rig.go()
    change(rig)
    rig.wait(5, 102.0)
    a.reply(OK)
    assert silent(rig) and rig.r.state == "待开" and len(a.box) == 1  # 重新问了
    a.reply(SHORT)
    assert silent(rig) and rig.r.note == SHORT.text


def test_edited_plan_is_asked_with_the_new_size(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    edited(rig)
    a.reply(OK)
    assert silent(rig)
    a.reply(OK)
    assert [p["shares"] for p in a.plans] == [300, 600] and sum(x.qty for x in rig.live("entry")) == 1200


def test_cancelled_while_waiting(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    rig.t.latest = lambda p: None
    a.reply(OK)
    assert silent(rig) and rig.r.note == "已取消"


def test_stopped_while_waiting(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    assert rig.t.command("p" * 32, "hold") == ""
    a.reply(OK)
    rig.wait(10, 102.0)
    assert silent(rig) and rig.r.note == "已停止"


def test_someone_else_took_a_position_while_waiting(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    rig.t.held[77] = 5
    a.reply(OK)
    assert silent(rig) and "没清零" in rig.r.note


def test_no_start_while_the_line_is_down(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    rig.drop()
    a.reply(OK)
    assert silent(rig) and rig.r.state == "待开"


def test_quotes_gone_while_waiting(tmp_path):
    """回话来的时候没行情，不开始；行情回来时那份回话太旧，重新问。"""
    rig, a = rigged(tmp_path)
    rig.go()
    rig.ib.now += 30
    a.reply(OK)
    assert silent(rig) and rig.r.state == "待开"
    rig.ts, rig.ib.now = rig.ts + 45, rig.ib.now + 15
    rig.bar(102.0)
    assert silent(rig) and len(a.box) == 1


def test_gave_up_with_the_line_down_is_told_too(tmp_path):
    """在问的时候断线，一直没好：过了两分钟也要提醒，只说一次。"""
    rig, a = rigged(tmp_path)
    rig.go()
    rig.drop()
    rig.ib.now += 130
    for _ in range(3):
        rig.t.tick()
    assert (rig.r.state, rig.r.note) == ("没跑", UNASKED) and told(rig) == [(1, 1, "AT1 没跑：" + UNASKED)]


def test_restart_asks_again(tmp_path):
    rig, a = rigged(tmp_path)
    rig.go()
    a.box.clear()
    rig.store.save(rig.t)
    again = Rig(Store(tmp_path), rig.ib, plans=[], start=T0)
    b = Asked(again)
    again.ts, again.ib.now = T0, float(T0)
    for f in again.t.feeds.values():
        f.kind = 1
    again.bar(102.0)
    assert silent(again) and len(b.box) == 1
    b.reply(OK)
    assert len(again.live("entry")) == 6


# ---------- 几条同时开始 ----------
def money(rig):
    """能用 10,000，每条要 6,000；已经挂出去的那条占着。"""

    def say(r):
        used = 6000 * len({x.con for x in rig.ib.book.values() if x.state == "live"})
        return OK if used + 6000 <= 10000 else Answer("short", "保证金不够，差 2,000 美元（要 12,000，有 10,000）")

    return say


def test_two_at_once_only_one_fits(tmp_path):
    rig, a = rigged(tmp_path)
    two = second(rig)
    rig.go()
    assert len(a.box) == 1  # 一次只问一条
    a.reply(money(rig))
    assert rig.r.state == "运行" and two.state == "待开"
    rig.settle()
    a.reply(money(rig))
    assert {x.con for x in rig.ib.book.values()} == {77} and (two.state, two.note) == ("没跑", "保证金不够，差 2,000 美元（要 12,000，有 10,000）")
    assert [x[0] for x in told(rig)] == [2]


def test_second_waits_until_the_first_is_all_taken(tmp_path):
    rig, a = rigged(tmp_path)
    second(rig)
    rig.go()
    rig.ib.swallow = True
    a.reply(OK)
    rig.wait(10, 102.0)
    assert rig.r.state == "运行" and rig.ib.sent and not a.box  # 盈透还没说收下
    rig.ib.swallow = False
    back, rig.ib.held_back = rig.ib.held_back, []
    for x in back:
        rig.ib._place(x)
    rig.gw.pump(0)
    rig.settle()
    assert len(a.box) == 1


def test_second_goes_on_when_the_first_cannot(tmp_path):
    rig, a = rigged(tmp_path)
    two = second(rig, start_ts=T0 + 60)
    rig.go()
    a.reply(SHORT)
    rig.wait(60, 102.0)
    a.reply(OK, -1)
    assert rig.r.state == "没跑" and two.state == "运行"


def test_one_that_gets_no_answer_does_not_drag_the_other_down(tmp_path):
    """同一秒开始，前一条一直没问到：后一条照样轮得到，前一条过几秒还会再问。"""
    rig, a = rigged(tmp_path)
    two = second(rig)
    rig.t.afford.spawn, a.say = (lambda go: go()), lambda r: UNKNOWN if r.plan["plan_id"] != Q else OK
    rig.go()
    rig.wait(20, 102.0)
    assert two.state == "运行" and rig.r.state == "待开"
    assert sum(p["plan_id"] != Q for p in a.plans) > 1
    rig.settle()
    a.say = OK
    rig.wait(10, 102.0)
    assert rig.r.state == "运行"


def test_a_replaced_order_counts_only_when_the_new_one_is_taken(tmp_path):
    """前一条撤了重挂：旧单收下过不算，要等新单收下，才问后一条。"""
    rig, a = rigged(tmp_path)
    second(rig, start_ts=T0 + 60)
    rig.go()
    a.reply(OK)
    rig.wait(50, 102.0)
    rig.ib.swallow = True
    for o in [o for o in rig.r.open(rig.t) if o.kind == "entry"]:
        rig.t.cancel(o)
        o.state, o.ending = "dead", False
    rig.wait(10, 102.0)
    assert not a.box and not rig.r.holds and any(o.state == "new" for o in rig.r.open(rig.t))
    rig.ib.swallow = False
    back, rig.ib.held_back = rig.ib.held_back, []
    for x in back:
        rig.ib._place(x)
    rig.gw.pump(0)
    rig.settle()
    assert len(a.box) == 1


def test_a_side_that_will_not_be_hung_again_is_not_waited_for(tmp_path):
    """前一条打过止损、那一头本来就不再挂：后一条不用等它。"""
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(OK)
    rig.settle()
    for o in [o for o in rig.r.open(rig.t) if o.kind == "entry" and o.side > 0]:
        rig.t.cancel(o)
    rig.r.rules.off[1] = True
    rig.settle()
    assert len(rig.live("entry")) == 3 and any(w.role[0] == "E" and w.side > 0 and not w.is_closed for w in rig.r.rules.wants.values())
    assert rig.t.afford._settled(rig.r)


def test_three_waiting_take_turns(tmp_path):
    """三条都一直没问到，第三条的行情每次都晚一步到：也不能一次都轮不上。"""
    rig, a = rigged(tmp_path)
    second(rig)
    rig.t.add(plan(plan_id="z" * 32, num=3, symbol="LMNO"), 79, "STK", 0.01)
    rig.t.feeds["LMNO"].kind = 1
    rig.go()
    a.say = UNKNOWN
    for _ in range(20):
        rig.ib.now += 5
        while a.box:
            a.box.pop(0)()
        for symbol in ("ABCD", "WXYZ", "", "LMNO", ""):  # 空的是主循环转一圈
            if symbol:
                rig.t.on_bar(symbol, int(rig.ib.now) - 5, 102.0, 102.0, 102.0, 102.0, 1000, 102.0)
            else:
                rig.t.tick()
    times = [sum(p["plan_id"] == pid for p in a.plans) for pid in ("p" * 32, Q, "z" * 32)]
    assert min(times) >= 5 and max(times) - min(times) <= 1


def test_orders_on_the_way_out_or_in_are_waited_for(tmp_path):
    """有一张在撤、或者刚发还没收下，就不算挂好，哪怕那一头已经不再挂新的。"""
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(OK)
    rig.settle()
    assert rig.t.afford._settled(rig.r)
    rig.r.rules.off[1] = True
    o = next(o for o in rig.r.open(rig.t) if o.kind == "entry" and o.side > 0)
    o.ending = True
    assert not rig.t.afford._settled(rig.r)
    o.ending, o.state = False, "new"
    assert not rig.t.afford._settled(rig.r)


def test_closing_one_side_does_not_hold_the_others_back(tmp_path):
    """只平一部分，另一头的单还好好挂着：后一条不用等它平完。"""
    rig, a = rigged(tmp_path)
    rig.go()
    a.reply(OK)
    rig.settle()
    rig.r.job = NS(what="E1")
    assert rig.t.afford._settled(rig.r)
    rig.r.job = NS(what="all")
    assert not rig.t.afford._settled(rig.r)


def test_others_keep_trading_while_one_waits(tmp_path):
    """一条的试算一直不回话：另一条照常成交、补止损、平仓。用真的另一条线。"""
    rig, a = rigged(tmp_path)
    rig.t.afford.spawn, a.say = (lambda go: go()), OK
    two = second(rig, start_ts=T0 + 60)
    rig.go()
    gate = threading.Event()
    rig.t.afford.spawn, rig.t.afford.ask = _thread, lambda r, accounts: gate.wait(20) and OK
    try:
        began = time.monotonic()
        rig.wait(80, 102.0)
        assert two.state == "待开"
        rig.wait(20, 100.4)
        assert rig.ib.pos > 0 and rig.covered() == rig.ib.pos
        assert rig.t.command("p" * 32, "flat") == ""
        rig.wait(20, 100.4)
        assert rig.ib.pos == 0 and rig.r.state == "已结束" and two.state == "待开"
        assert time.monotonic() - began < 15 and {x.con for x in rig.ib.book.values()} == {77}
    finally:
        gate.set()


# ---------- 看到别人的试算 ----------
def test_a_trial_order_is_not_someones_order(tmp_path):
    """下单程序在问的时候，盈透可能也报给我们看：不是别人的挂单，也不是没记过账的单，只记住用掉的号。"""
    rig, a = rigged(tmp_path)
    n = rig.t.next_id
    trial = lambda oid, client: rig.gw.openOrder(oid, NS(conId=77), NS(clientId=client, permId=0, totalQuantity=300, whatIf=True), NS(status="PreSubmitted"))  # noqa: E731
    trial(n + 7, 31)
    trial(n + 8, rig.t.venue.client_id)
    rig.gw.pump(0)
    assert not rig.t.others and rig.t.next_id == n + 9 and not rig.t.orders
    rig.go()
    a.reply(OK)
    assert len(rig.live("entry")) == 6


