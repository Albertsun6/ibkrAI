"""断线恢复后检查一遍再提醒。每条都拿提醒里写的和假盈透那边真实的成交、持仓、止损比。数字全是编的。"""

import pickle
import random
import re
import sqlite3

import pytest
import test_chaos
from fakeib import T0, FakeIB, Rig, plan
from test_app import put, world  # noqa: F401
from test_edit import edit

from ibkr_engine.grid.auto_trade import mark
from ibkr_engine.grid.paper import Paper
from papertrader import back
from papertrader.live import Live
from papertrader.runner import Job
from papertrader.store import Store

PID = "p" * 32


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def said(rig):
    return [body for (body,) in rig.store.conn.execute("SELECT body FROM told ORDER BY id")]


def bad(rig):
    return [bool(b) for (b,) in rig.store.conn.execute("SELECT bad FROM told ORDER BY id")]


def away(rig, sec, *prices):
    """断开 sec 秒，盈透那边照样按 prices 走。"""
    rig.drop()
    for p in prices:
        rig.ib.trade(p)
    beat(rig, sec)


def beat(rig, sec):
    """过几秒，没有行情。"""
    for _ in range(max(1, sec // 5)):
        rig.ts += min(5, sec)
        rig.ib.now = float(rig.ts)
        rig.settle()


def reopen(rig, tmp_path, sec=0):
    """下单程序没了，过一会儿重开。"""
    old = rig
    old.drop()
    ts = old.ts + sec
    old.ib.now = float(ts)
    new = Rig.__new__(Rig)
    init = old.ib
    Rig.__init__(new, Store(tmp_path), init, plans=[], start=ts + 60)
    new.ts, new.start = ts, T0
    init.now = float(ts)
    return new


# ---------- 没事 ----------
def test_nothing_happened(rig):
    rig.go()
    rig.wait(60, 102.0)
    away(rig, 1920)
    assert said(rig) == []
    rig.connect()
    rig.settle()
    assert said(rig) == ["AT1 断线 32 分钟，已恢复，没有成交"] and bad(rig) == [False]
    rig.wait(300, 102.0)  # 平时每 20 秒的核对不弹
    assert len(said(rig)) == 1 and rig.r.away is None


def test_a_few_seconds_also_counts(rig):
    rig.go()
    rig.wait(60, 102.0)
    away(rig, 5)
    rig.connect()
    rig.settle()
    [text] = said(rig)
    assert re.fullmatch(r"AT1 断线 \d+ 秒，已恢复，没有成交", text) and int(text.split()[2]) <= 25


@pytest.mark.parametrize(("prices", "text"), [
    ((100.4,), "成交 1 笔，持有 100 股，止损齐"),
    ((103.8,), "成交 2 笔，持有 空 200 股，止损齐"),
    ((100.4, 103.59), "成交 1 笔，持有 100 股，止损齐"),
    ((100.4, 97.9, 97.9), "成交 6 笔，手里没股"),        # 三档都买进，再打到止损
    ((100.0, 97.9), "成交 6 笔，手里没股"),
])  # fmt: skip
def test_whole_fills_while_away(rig, prices, text):
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 300, *prices)
    want = len(rig.ib.execs), rig.ib.pos, rig.covered()
    rig.connect()
    rig.settle()
    [got] = said(rig)
    assert got == f"AT1 断线 5 分钟，已恢复，{text}" and bad(rig) == [False]
    assert f"成交 {want[0]} 笔" in got and (want[1] == 0) == ("手里没股" in got) and want[2] == abs(want[1])


def test_fills_before_the_break_are_not_counted(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 100.6)
    away(rig, 60, 100.2)
    rig.connect()
    rig.settle()
    assert said(rig) == ["AT1 断线 1 分钟，已恢复，成交 1 笔，持有 200 股，止损齐"]


def test_deadline_passed_while_away(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    rig.drop()
    rig.ts = T0 + 7300
    rig.ib.now = float(rig.ts)
    rig.ib.trade(101.0)
    assert rig.ib.pos == 0
    rig.connect()
    rig.wait(30, 101.0)
    assert rig.r.state == "已结束" and len(said(rig)) == 1 and said(rig)[0].endswith("已恢复，成交 1 笔，手里没股，已收工") and bad(rig) == [False]


def test_closed_by_the_program_after_coming_back(tmp_path):
    """到点单没成交，连上后由程序平：等平完再说，中间没止损的那一会儿也写上。"""
    rig = Rig(Store(tmp_path))
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    rig.drop()
    rig.ts = T0 + 7300
    rig.ib.now = float(rig.ts)
    rig.connect()
    rig.wait(60, 101.0)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"
    assert len(said(rig)) == 1 and "手里没股，已收工" in said(rig)[0]


# ---------- 有事 ----------
def test_part_filled_while_away_had_no_stop(rig):
    rig.go()
    rig.wait(30, 102.0)
    rig.ib.cap = 40
    away(rig, 300, 100.4)
    assert rig.ib.pos == 40 and rig.covered() == 0
    rig.ib.cap = 10**9
    rig.connect()
    rig.settle()
    assert rig.covered() == 40
    assert said(rig) == ["AT1 断线 5 分钟，已恢复，恢复时 40 股没有止损，已补上，成交 1 笔，持有 40 股，止损齐"] and bad(rig) == [True]


def test_stop_rejected_is_never_called_fine(rig):
    rig.go()
    rig.wait(30, 102.0)
    rig.ib.cap = 40
    away(rig, 60, 100.4)
    rig.ib.cap = 10**9
    rig.ib.reject["solo"] = rig.ib.reject["stop"] = (201, "no")
    rig.connect()
    rig.wait(100, 100.6)
    [text] = said(rig)
    assert "止损齐" not in text and "止损挂不上，已平掉" in text and rig.ib.pos == 0 and bad(rig) == [True]


def test_swallowed_stop_runs_out_the_clock(rig, monkeypatch):
    """补的止损盈透一直不回话：90 秒到了照实说没确认到，不说齐。"""
    monkeypatch.setattr("papertrader.runner.BARE_WAIT", 10**9)
    rig.go()
    rig.wait(30, 102.0)
    rig.ib.cap = 40
    away(rig, 60, 100.4)
    rig.ib.cap, place = 10**9, rig.ib._place
    rig.ib._place = lambda r: None if r.order.orderRef.endswith(("solo", "stop")) else place(r)
    rig.connect()
    for k in range(20):
        rig.bar(100.6)
        assert said(rig) == [] or k >= 17
    [text] = said(rig)
    assert "40 股没有确认到止损" in text and "检查没做完，请看盈透" in text and "止损齐" not in text and bad(rig) == [True]


def test_changed_stop_waits_for_the_broker(rig):
    """改大了还没确认的止损，只按盈透报过的那么多算。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    [stop] = [o for o in rig.t.orders.values() if o.kind == "guard" and o.book == "b0"]
    assert back.sure(rig.t, stop) == 100
    rig.t.stops[stop.oid] = 60
    assert back.sure(rig.t, stop) == 60 and back.bare(rig.t, rig.r) == 40
    stop.ending = True
    assert back.bare(rig.t, rig.r) == 100


def test_position_differs(rig):
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 60, 100.4)
    rig.ib.pos = 0  # 在别处卖掉了
    rig.connect()
    rig.settle()
    [text] = said(rig)
    assert "持仓对不上：程序 100，盈透 0" in text and bad(rig) == [True] and "止损齐" not in text


def test_more_at_the_broker_is_not_called_covered(rig):
    """盈透那边比程序多：程序记着的都有止损，多出来的没有，不能说齐。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    away(rig, 60)
    rig.ib.pos = 160
    rig.connect()
    rig.wait(100, 100.6)
    [text] = said(rig)
    assert "持仓对不上" in text and "止损齐" not in text and bad(rig) == [True]


def test_changed_stop_not_confirmed_is_not_called_covered(rig):
    """断线前改过止损价，盈透没认：不说齐，到时间写没做完。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    rig.ib.deaf = {o.ref.rsplit("-", 1)[-1] for o in rig.t.orders.values() if o.trigger}
    assert edit(rig, stop_low=97.0) == ""
    rig.wait(5, 100.6)
    away(rig, 60)
    rig.connect()
    rig.wait(120, 100.6)
    changed = [o for o in rig.r.open(rig.t) if o.trigger and o.before is not None]
    [text] = said(rig)
    assert changed and "检查没做完，请看盈透" in text and "止损齐" not in text and bad(rig) == [True]


def test_one_side_closing_does_not_cover_the_other(rig):
    """只平一头：多 100、空 80 只有 20 股止损，不能拿净额抵掉。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    r = rig.r
    assert back.bare(rig.t, r) == 0
    r.pos["s0"] = -80
    assert back.bare(rig.t, r) == 80
    r.job = Job("b")
    assert "b0" in r.books("b") and "s0" not in r.books("b")
    assert back.bare(rig.t, r) == 80


def test_details_missing_waits_then_says_so(rig):
    """盈透说成交了，成交明细一直没来。"""
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 60, 100.4)
    rig.ib.missed.add(rig.ib.execs[0][1])
    exec_, rig.ib._exec = rig.ib._exec, lambda e: None
    for x in rig.ib.book.values():
        if x.oid == rig.ib.execs[0][0]:
            rig.t.orders[x.oid].ib_filled = 100
    rig.connect()
    rig.wait(85, 100.6)
    assert not [x for x in said(rig) if "没有成交" in x and "请" not in x and "没了" not in x and "对不上" not in x]
    rig.ib._exec = exec_
    rig.wait(30, 100.6)
    assert len(said(rig)) == 1 and bad(rig) == [True]


def test_no_answers_at_all(world, monkeypatch):  # noqa: F811
    """连上了，要的一直不给：90 秒说一次「没做完」，不停重连也只说一次；后来齐了再说结果。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    clock = [1000.0]
    monkeypatch.setattr("papertrader.__main__.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("papertrader.gateway.time.monotonic", lambda: clock[0])
    app.next_connect = app.next_plans = app.next_snapshot = 0
    rig.go()
    rig.wait(30, 102.0)
    assert rig.r.running
    rig.drop()
    answer, snap = rig.ib.answer_all, rig.ib.snapshot
    rig.ib.answer_all = rig.ib.snapshot = lambda: None
    for _ in range(80):
        clock[0] += 5
        rig.ts += 5
        rig.ib.now = float(rig.ts)
        rig.ib.answers = False
        app.once(0)
    assert len(said(rig)) == 1 and "检查没做完，请看盈透" in said(rig)[0] and "没有成交" not in said(rig)[0] and bad(rig) == [True]
    rig.ib.answer_all, rig.ib.snapshot = answer, snap
    for _ in range(30):
        clock[0] += 5
        rig.ts += 5
        rig.ib.now = float(rig.ts)
        app.once(0)
    assert len(said(rig)) == 2 and said(rig)[1].endswith("没有成交") and bad(rig) == [True, False]


# ---------- 接着断、重开 ----------
def test_broken_again_while_checking_is_one_notice(rig):
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 300, 100.4)
    place = rig.ib._place
    rig.ib.cap = 40
    rig.ib.trade(100.2)  # 只成交一部分，连上要补止损，补的不回话，检查就停在那
    rig.ib._place = lambda r: None if r.order.orderRef.endswith(("solo", "stop")) else place(r)
    rig.connect()
    rig.settle()
    assert said(rig) == []
    rig.ib._place, rig.ib.cap = place, 10**9
    away(rig, 10, 100.0)
    rig.connect()
    rig.wait(40, 100.6)
    [text] = said(rig)
    n = len([e for e in rig.ib.execs])
    assert text.startswith("AT1 断线 5 分钟") and f"成交 {n} 笔" in text and "恢复时 40 股没有止损，已补上" in text


def test_each_break_has_its_own_notice(rig, tmp_path):
    rig.go()
    rig.wait(30, 102.0)
    for _ in range(3):
        away(rig, 60)
        rig.connect()
        rig.settle()
    got = Paper(tmp_path).told()
    assert len(said(rig)) == 3 == len({x["key"] for x in got}) and {x["kind"] for x in got} == {"hint"}


def test_program_reopened(rig, tmp_path):
    rig.go()
    rig.wait(60, 102.0)
    rig.store.save(rig.t)
    new = reopen(rig, tmp_path, 600)
    new.settle()
    assert said(new) == ["AT1 断线 10 分钟，已恢复，没有成交"]
    new.wait(60, 102.0)
    assert len(said(new)) == 1


def test_killed_while_checking(rig, tmp_path):
    rig.go()
    rig.wait(60, 102.0)
    away(rig, 60, 100.4)
    rig.ib.slow = True  # 连上了，回话还没到就被杀
    rig.connect()
    rig.store.save(rig.t)
    rig.ib.slow, rig.ib.late = False, []
    new = reopen(rig, tmp_path, 240)
    new.settle()
    assert said(new) == ["AT1 断线 5 分钟，已恢复，成交 1 笔，持有 100 股，止损齐"]


def test_book_from_the_old_version(rig, tmp_path):
    """旧版存的账没有这几个字段：照样读得出来，不知道断了多久就直说。新版存的，旧版也还认得那五样。"""
    rig.go()
    rig.wait(30, 102.0)
    for r in rig.t.runners.values():
        del r.__dict__["heard"], r.__dict__["away"]
    rig.store.save(rig.t)
    rig.store.conn.execute("DROP TABLE told")
    assert Paper(tmp_path).told() == []
    new = reopen(rig, tmp_path, 600)
    new.settle()
    assert said(new) == ["AT1 断过线，断了多久不清楚，已恢复，没有成交"]
    assert len(pickle.loads(new.store.conn.execute("SELECT data FROM book").fetchone()[0])) == 5


def test_asleep_counts_even_if_the_log_says_seconds(rig):
    """电脑睡了 32 分钟，醒来先收到几条旧消息，过几秒才说断线、又马上恢复。"""
    rig.go()
    rig.wait(60, 102.0)
    rig.ts += 1920
    rig.ib.now = float(rig.ts)
    rig.gw.tickPrice(1, 1, 102.0, None)
    rig.ts += 3
    rig.ib.now = float(rig.ts)
    rig.gw.error(-1, 0, 1100, "lost", "")
    rig.gw.pump(0)
    rig.ts += 7
    rig.ib.now = float(rig.ts)
    rig.gw.error(-1, 0, 1102, "back", "")
    rig.gw.pump(0)
    rig.ib.answer_all()
    rig.gw.pump(0)
    rig.settle()
    assert said(rig) == ["AT1 断线 32 分钟，已恢复，没有成交"]


def test_fill_heard_before_the_break_is_said_still_counts(rig):
    """睡醒后成交的消息先到，说断线的后到：这笔也是断的这段里的。"""
    rig.go()
    rig.wait(60, 102.0)
    rig.ts += 1920
    rig.ib.now = float(rig.ts)
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.gw.error(-1, 0, 1102, "back", "")
    rig.gw.pump(0)
    rig.ib.answer_all()
    rig.gw.pump(0)
    rig.settle()
    [text] = said(rig)
    assert text.startswith("AT1 断线 32 分钟") and "成交 1 笔" in text and "没有成交" not in text


def test_one_sleep_is_counted_once(rig):
    """睡醒报过 32 分钟，紧接着又断 10 秒：第二条只说 10 秒左右。"""
    test_asleep_counts_even_if_the_log_says_seconds(rig)
    rig.wait(20, 102.0)
    away(rig, 10)
    rig.connect()
    rig.settle()
    assert len(said(rig)) == 2 and re.match(r"AT1 断线 1\d 秒", said(rig)[1])


def test_recovery_heard_first_after_sleep(rig):
    """睡醒先说恢复、后来别的消息，再断 10 秒：第二条不能又说 32 分钟。平常断久了也一样。"""
    rig.go()
    rig.wait(60, 102.0)
    rig.ts += 1920
    rig.ib.now = float(rig.ts)
    rig.gw.error(-1, 0, 1102, "back", "")
    rig.gw.pump(0)
    rig.ib.answer_all()
    rig.gw.pump(0)
    rig.settle()
    for sec in (10, 1200, 10):
        rig.wait(20, 102.0)
        away(rig, sec)
        rig.connect()
        rig.settle()
    assert [re.search(r"断线 (\d+ \S)", x)[1][-1] for x in said(rig)] == ["分", "秒", "分", "秒"]


def test_stop_being_cancelled_elsewhere_is_not_covered(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    [stop] = [o for o in rig.t.orders.values() if o.kind == "guard" and o.book == "b0"]
    assert back.bare(rig.t, rig.r) == 0
    rig.t.on_order(stop.oid, "PendingCancel", 0)
    assert back.bare(rig.t, rig.r) == 100


def test_words_never_contradict(rig):
    rig.go()
    rig.wait(30, 102.0)
    a = {"since": 1.0, "fills": 0, "back": 61.0, "due": 0.0, "bare": 20, "odd": ["盈透更正过成交，请核对"], "told": False}
    bad_, text = back.words(rig.r, a, 0, True, False, True)
    assert bad_ and "没有成交" not in text and "已平掉" not in text and "持仓对不上" in text


def test_notice_not_saved_is_tried_again(tmp_path, monkeypatch):
    """库一时写不进：下一拍补上。几条一起存，不会存一半。"""
    rig = Rig(Store(tmp_path))
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 60)
    tell, times = rig.store.tell, []

    def broken(at, num, bad_, body):
        times.append(body)
        if len(times) in (1, 2, 4):
            raise sqlite3.OperationalError("database is locked")
        tell(at, num, bad_, body)

    monkeypatch.setattr(rig.store, "tell", broken)
    rig.connect()
    rig.settle()
    rig.wait(30, 102.0)
    assert len(said(rig)) == 1 and len(times) == 3 and rig.r.away is None and rig.r.running
    rig.r.away = was = {"since": 1.0}
    times[:] = [1, 2]
    back.tell(rig.t, [(rig.r, None, False, "甲"), (rig.r, None, False, "乙")])
    assert len(said(rig)) == 1 and rig.r.away == was


def test_only_running_plans(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan(), plan(plan_id="q" * 32, num=2, start_ts=T0 + 3600)])
    rig.wait(30, 102.0)
    away(rig, 60)
    rig.connect()
    rig.settle()
    assert said(rig) == []
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 60)
    rig.connect()
    rig.settle()
    assert [x[:3] for x in said(rig)] == ["AT1"]


def test_kept_plan_never_claims_stops(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(10, 100.6)
    rig.ib.hang_cancel = True
    assert rig.t.command(PID, "keep") == ""
    rig.settle()
    assert rig.r.running and rig.r.kept
    away(rig, 60)
    rig.ib.hang_cancel = False
    rig.connect()
    rig.settle()
    [text] = said(rig)
    assert "留仓" in text and "止损" not in text and "持有 100 股" in text


def test_a_bug_here_never_stops_the_program(rig, monkeypatch):
    rig.go()
    rig.wait(30, 102.0)
    away(rig, 60, 100.4)
    monkeypatch.setattr(back, "words", lambda *a: 1 / 0)
    rig.connect()
    rig.wait(30, 100.6)
    assert rig.r.running and rig.covered() == 100 and rig.r.away is None


# ---------- 不新增任何下单动作 ----------
def history(path, seed, strategy, live):
    rig = test_chaos.chaos(path, seed, strategy, live=live)
    sent = [(m.orderId, m.order.orderRef, m.order.action, str(m.order.totalQuantity), m.order.lmtPrice, m.order.auxPrice) for m in rig.ib.sent]
    return rig, sent, list(rig.ib.cancels), list(rig.ib.execs), list(rig.ib.wire)


@pytest.mark.parametrize(("seed", "strategy", "live"), [(s, k, False) for s in (3, 4) for k in "123"] + [(s, "1", True) for s in (3, 4)])
def test_orders_are_the_same_with_and_without(tmp_path, monkeypatch, seed, strategy, live):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    settle = Rig.settle
    monkeypatch.setattr(Rig, "settle", lambda self: (settle(self), self.store.save(self.t)))  # 真程序每一拍都存账，重开时读到的才一样
    rig, *with_ = history(tmp_path / "a", seed, strategy, live)
    texts = said(rig)
    for name in ("lost", "returned", "broke", "synced", "check"):
        monkeypatch.setattr(back, name, lambda *a: None)
    other, *without = history(tmp_path / "b", seed, strategy, live)
    assert with_ == without and said(other) == []
    assert all("AT1 " in x for x in texts)


@pytest.mark.parametrize("seed", range(40))
def test_the_notice_matches_the_broker(tmp_path, seed):
    """随机走一段再断，断的时候也随机走；提醒里的笔数、股数、止损和假盈透那边逐条对。"""
    rnd = random.Random(seed)
    live = seed % 2
    p = plan(strategy=rnd.choice("123"), shares=600)
    more = {"port": 4001, "venue": Live("U00000000", lambda: {PID: mark(p)})} if live else {}
    rig = Rig(Store(tmp_path, "live" if live else "paper"), FakeIB("U00000000", 4001) if live else None, plans=[p], **more)
    rig.ib.instant = True
    px = rnd.uniform(100, 104)
    rig.go(round(px, 2))
    for _ in range(4):
        for _ in range(rnd.randint(8, 20)):
            px = min(105.5, max(98.5, px + rnd.gauss(0, 0.3)))
            rig.bar(round(px, 2))
        n, k = len(rig.r.fills), len(said(rig))
        if not rig.r.running:
            break
        rig.drop()
        rig.ib.cap = rnd.choice([20, 10**9])
        for _ in range(rnd.randint(1, 10)):
            px = min(107, max(97, px + rnd.gauss(0, 0.5)))
            rig.ib.trade(round(px, 2))
            beat(rig, 5)
        rig.ib.cap = 10**9
        rig.connect()
        for _ in range(22):  # 一有提醒就停，和那一刻的盈透比
            rig.settle()
            if len(said(rig)) > k:
                break
            rig.bar(round(px, 2))
        new = said(rig)[k:]
        assert len(new) == 1
        got = new[0]
        done = len(rig.ib.execs) - n
        assert (f"成交 {done} 笔" in got) if done else "没有成交" in got, (got, done)
        books = rig.by_book()
        flat = books.pop("flat", (0, 0))[0]
        if "止损齐" in got:
            assert rig.r.job is None and (rig.ib.pos or "、" in got) and (flat or all(have >= abs(q) for q, have in books.values())), (got, books)
        if rig.ib.pos and "、" not in got:
            assert f"{abs(rig.ib.pos)} 股" in got and ("空" in got) == (rig.ib.pos < 0), (got, rig.ib.pos)
        if not rig.ib.pos and "、" not in got:
            assert "持有" not in got
