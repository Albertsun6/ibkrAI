"""截止碰上停盘：提前 30 秒收工（需求单 2026-12-31）。计划都从 auto_trade.save 存下来，跟页面走同一条路；日期、价格全是编的。

假盈透盘外不成交市价单，停盘时什么都不成交。
"""

import math
from datetime import UTC, datetime
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest
from fakeib import FakeIB, Rig, plan

from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.paper import Paper
from papertrader.store import Store

ET = ZoneInfo("America/New_York")
STOP = int(datetime(2026, 1, 6, 20, 0, tzinfo=ET).timestamp())  # 周二美东 20:00
END = STOP - 30


def saved(tmp_path, start, end, **over):
    """和点「确认提交」存下来的一样。"""
    base = plan(**over)
    body = {k: base[k] for k in ("symbol", "strategy", "shares", "low", "high", "dev", "stop_low", "stop_high", "live")}
    conn = init_db(tmp_path / "engine.db")
    auto_trade.save(conn, tmp_path, datetime.fromtimestamp(start - 100, UTC), {**body, "start": start, "end": end}, paper=True)
    return conn, auto_trade.latest(conn)[0]


def ready(tmp_path, before=600, end=STOP, **over):
    """离停盘还有 before 秒时开始。"""
    conn, p = saved(tmp_path, STOP - before, end, **over)
    rig = Rig(Store(tmp_path), plans=[p], start=STOP - before)
    return conn, rig


def run(rig, until, price):
    """走到 until，每一步都看：没平成反方向，账对得上。"""
    was = rig.ib.pos
    while rig.ts < until:
        rig.bar(price(rig.ts) if callable(price) else price)
        assert rig.ib.pos * was >= 0 and abs(rig.ib.pos) <= abs(was), (rig.ts - STOP, rig.ib.pos)


def entries(rig):
    return sum(1 for r in rig.ib.sent if r.order.orderRef.endswith("-entry"))


def last_sell(rig):
    """最后一笔成交在停盘前几秒。"""
    at = datetime.strptime(rig.ib.execs[-1][5][:17], "%Y%m%d %H:%M:%S").replace(tzinfo=UTC).timestamp()
    return STOP - at


def test_flat_before_the_stop(tmp_path):
    _, rig = ready(tmp_path)
    rig.go()
    assert {x.gtd for x in rig.live("entry")} == {x.gat for x in rig.live("clock")} == {"20260107-00:59:30"}
    rig.bar(100.4)
    assert rig.ib.pos == 100
    run(rig, END - 5, 101.0)
    assert rig.ib.pos == 100 and rig.r.job is None  # 没到点不动
    run(rig, STOP, 101.0)
    assert rig.ib.pos == 0 and rig.r.state == "已结束" and not rig.ib.active()
    assert last_sell(rig) >= 20  # 到点马上发，不先等那张盘外不成交的市价单
    assert [x.ref.rsplit("-", 1)[-1] for x in rig.ib.book.values() if x.filled and x.side < 0] == ["close"]


@pytest.mark.parametrize("strategy", ["1", "2", "3"])
@pytest.mark.parametrize("what", ["", "断线", "改计划"])
def test_no_new_entries_after_the_cut(tmp_path, strategy, what):
    """收工以后价格再怎么来回，三套策略都不再有进场单；到点那会儿断线、再连上，或者截止改到停盘以后，也一样。"""
    conn, rig = ready(tmp_path, before=2400, end=STOP - 300 if what == "改计划" else STOP, strategy=strategy, shares=600)
    for k in range(60):
        rig.t.feeds["ABCD"].minutes.append([rig.start - 60 * (61 - k), 102, 102, 102, 102, 9000, 102.0])
    rig.go()
    swing = lambda ts: round(102 + 1.7 * math.sin(ts / 40), 2)  # noqa: E731
    if what == "改计划":
        while rig.ts < STOP - 600:
            rig.bar(swing(rig.ts))
        body = {**{k: rig.r.plan[k] for k in ("plan_id", "low", "high", "dev", "stop_low", "stop_high", "shares")}, "end": STOP + 1800}
        _, new = auto_trade.edited(conn, datetime.fromtimestamp(rig.ts, UTC), body)
        assert rig.r.edit(rig.t, new) == "" and new["end_ts"] == END
    while rig.ts < END - 5:
        rig.bar(swing(rig.ts))
    assert entries(rig) >= 6 and rig.r.fills and rig.live("entry")
    n = entries(rig)  # 到点前就开始数，发出去又马上撤的也算
    if what == "断线":
        rig.drop()
        while rig.ts < END + 10:
            rig.bar(swing(rig.ts))
        rig.connect()
    else:
        while rig.ts < END:
            rig.bar(swing(rig.ts))
    rig.bar(swing(rig.ts))
    assert not rig.live("entry")  # 离停盘还有二十几秒，进场单已经全撤
    while rig.ts < STOP + 60:
        rig.bar(swing(rig.ts))
    assert entries(rig) == n and not rig.live("entry")
    assert rig.ib.pos == 0 == rig.r.net and rig.r.state == "已结束"


def test_moving_the_end_goes_through_the_same_sum(tmp_path):
    conn, rig = ready(tmp_path, end=STOP - 300)
    rig.go()
    rig.bar(100.4)
    p = rig.r.plan
    body = {**{k: p[k] for k in ("plan_id", "low", "high", "dev", "stop_low", "stop_high", "shares")}, "end": STOP + 1800}
    _, new = auto_trade.edited(conn, datetime.fromtimestamp(rig.ts, UTC), body)
    assert new["end_ts"] == END
    assert rig.r.edit(rig.t, new) == ""
    run(rig, END - 5, 101.0)
    assert {x.gat for x in rig.live("clock")} == {"20260107-00:59:30"} and rig.ib.pos == 100
    n = entries(rig)
    run(rig, STOP + 30, 101.0)
    assert rig.ib.pos == 0 and entries(rig) == n


@pytest.mark.parametrize("what", ["成交", "平一部分", "撤单没回话", "断线"])
def test_trouble_at_the_cut_never_reverses(tmp_path, what):
    _, rig = ready(tmp_path)
    rig.go()
    rig.bar(100.4)
    run(rig, END - 5, 101.0)
    if what == "成交":  # 到点那一刻又买进一档
        rig.ts, rig.ib.now = END, float(END)
        rig.ib.trade(100.2)
        assert rig.ib.pos == 200
        rig.gw.pump(0)
    elif what == "平一部分":
        rig.ib.cap = 30
    elif what == "撤单没回话":
        rig.ib.hang_cancel = True
    else:
        rig.drop()
    run(rig, END + 10, 101.0)
    if what == "平一部分":
        assert 0 < rig.ib.pos < 100 and rig.r.net == rig.ib.pos
    rig.ib.hang_cancel = False
    if what == "断线":
        assert rig.ib.pos == 100 == rig.covered()  # 断着的时候止损没动
        rig.connect()
    run(rig, STOP, 101.0)
    assert rig.ib.pos == 0 == rig.r.net and rig.r.state == "已结束" and not rig.ib.active()


def told(rig, tmp_path):
    rig.store.publish({**rig.t.view(), "at": 9e12, "stopped": False})
    return [a["message"] for a in Paper(tmp_path).alarms()]


def leftover(tmp_path, **over):
    """一股都没平掉，停盘了。"""
    _, rig = ready(tmp_path, **over)
    rig.go()
    rig.bar(100.4)
    run(rig, END - 5, 101.0)
    rig.ib.cap = 0
    run(rig, STOP - 5, 101.0)
    assert told(rig, tmp_path) == []  # 还没停盘，正在平，不吵
    return rig


def view(rig):
    return rig.t.view()["plans"][rig.r.plan["plan_id"]]


def test_leftover_at_the_stop_is_told_and_finished_later(tmp_path):
    rig = leftover(tmp_path)
    rig.ib.cap = 40
    rig.bar(101.0)
    left = rig.ib.pos
    assert 0 < left < 100
    run(rig, STOP + 20, 101.0)
    assert rig.ib.pos == left and view(rig)["why"] == f"停盘了，还剩 {left} 股没平，止损已经撤了"
    assert told(rig, tmp_path) == [f"自动交易 AT1 停盘了，还剩 {left} 股没平，止损已经撤了"]
    ts, ib = rig.ts, rig.ib
    rig.drop()
    again = Rig(Store(tmp_path), ib, plans=[], start=ts + 60)  # 程序重开
    again.bar(101.0)
    assert view(again)["halt"].startswith(f"停盘了，还剩 {left} 股没平")
    ib.cap = 10**9
    again.ts = STOP + 3600  # 21:00 又开了
    ib.now = float(again.ts)
    run(again, again.ts + 60, 101.0)
    assert ib.pos == 0 and again.r.state == "已结束" and told(again, tmp_path) == []


def test_leftover_says_so_when_it_gives_up(tmp_path):
    rig = leftover(tmp_path)
    rig.ib.reject["close"] = (201, "no")
    for x in rig.live("close"):
        rig.ib.kill(x)
    run(rig, STOP + 200, 101.0)
    [text] = told(rig, tmp_path)
    assert "停盘了，还剩 100 股没平" in text and "请用盈透软件平" in text
    n = len(rig.ib.sent)
    rig.ts = STOP + 3600  # 21:00 又开了，程序不再试，提醒还得留着
    rig.ib.now = float(rig.ts)
    rig.bar(101.0)
    [text] = told(rig, tmp_path)
    assert len(rig.ib.sent) == n and text.startswith("自动交易 AT1 还剩 100 股没平") and "请用盈透软件平" in text


def test_giving_up_without_a_quote_is_still_told(tmp_path):
    """第 20 张也没了、接着没报价：不用等下一次报价才说。"""
    rig = leftover(tmp_path)
    rig.r.job.tried = 20
    for x in rig.live("close"):
        rig.ib.kill(x)
    rig.t.feeds["ABCD"].bid = rig.t.feeds["ABCD"].ask = rig.t.feeds["ABCD"].last = 0
    rig.gw.pump(0)
    assert rig.r.job.tried == 20 and "请用盈透软件平" in told(rig, tmp_path)[0]


def test_giving_up_is_told_even_if_the_first_notice_was_closed(tmp_path):
    """「停盘了还剩」关掉以后，「请用盈透软件平」要另外弹出来。"""
    rig = leftover(tmp_path)
    rig.bar(101.0)
    rig.bar(101.0)
    told(rig, tmp_path)
    [first] = Paper(tmp_path).alarms()
    rig.r.job.tried = 21
    for x in rig.live("close"):
        rig.ib.kill(x)
    rig.gw.pump(0)
    told(rig, tmp_path)
    [second] = Paper(tmp_path).alarms()
    assert first["key"] == "auto-trade:paper:1:halt" and second["key"] == "auto-trade:paper:1:stuck"


def test_leftover_tells_the_truth_about_stops(tmp_path):
    """撤单没回话、断线时止损还没撤掉，不能说撤了。"""
    _, rig = ready(tmp_path)
    rig.go()
    rig.bar(100.4)
    run(rig, END - 5, 101.0)
    rig.ib.hang_cancel = True
    run(rig, STOP + 5, 101.0)
    assert "止损在撤，还没确认" in told(rig, tmp_path)[0]
    _, rig = ready(tmp_path / "b")
    rig.go()
    rig.bar(100.4)
    run(rig, END - 5, 101.0)
    rig.drop()
    run(rig, STOP + 5, 101.0)
    assert told(rig, tmp_path / "b") == ["自动交易 AT1 停盘了，还剩 100 股没平，断线前止损还在"]


def test_program_stopped_while_flattening_does_not_claim_a_stop(tmp_path):
    rig = leftover(tmp_path)
    rig.store.publish({**rig.t.view(), "stopped": True})
    [alarm] = Paper(tmp_path).alarms()
    assert "还剩 100 股没平，止损已经撤了" in alarm["message"] and "还在盈透" not in alarm["message"]


def test_early_close_is_done_by_the_broker(tmp_path):
    """提前收盘日 13:00 停盘，12:59:30 还在盘中：照旧先等盈透那张到点单。"""
    stop = int(datetime(2026, 11, 27, 13, 0, tzinfo=ET).timestamp())
    _, p = saved(tmp_path, stop - 600, stop + 3600)
    rig = Rig(Store(tmp_path), FakeIB(), plans=[p], start=stop - 600)
    rig.go()
    rig.bar(100.4)
    while rig.ts < stop:
        rig.bar(101.0)
    assert p["end_ts"] == stop - 30 and rig.ib.pos == 0 and rig.r.state == "已结束"
    assert [x.ref.rsplit("-", 1)[-1] for x in rig.ib.book.values() if x.filled and x.side < 0] == ["clock"]


def test_futures_still_wait_for_the_broker():
    """期货的市价单夜里也成交，到点照旧先等它。"""
    from papertrader.runner import Order, Runner

    p = plan(symbol="MNQ", end_ts=END)
    for kind, waits in (("FUT", True), ("STK", False)):
        r = Runner(p, 77, kind, 0.25, state="运行", pos={"b0": 3})
        o = Order(1, p["plan_id"], "clock", "b0", -1, 3, 0.0, "x", 77, after=END, state="live")
        assert r._clocks_at_work(NS(ready=True, now=lambda: END + 1.0, orders={1: o})) is waits


@pytest.mark.parametrize("clock", [(15, 59, 55), (16, 0, 0), (9, 30, 0), (9, 29, 55)])
def test_ending_next_to_the_open_or_close_still_waits(clock):
    """挨着开盘、收盘的那几秒，盈透那张单可能已经在成交：照旧等满，免得两边同时平。"""
    from papertrader.runner import Order, Runner

    end = int(datetime(2026, 1, 6, *clock, tzinfo=ET).timestamp())
    p = plan(end_ts=end)
    r = Runner(p, 77, "STK", 0.01, state="运行", pos={"b0": 100})
    o = Order(1, p["plan_id"], "clock", "b0", -1, 100, 0.0, "x", 77, after=end, state="live")
    waits = [r._clocks_at_work(NS(ready=True, now=lambda s=s: end + s, orders={1: o})) for s in (1.0, 6.0, 9.0, 10.0)]
    assert waits == [True, True, True, False]
