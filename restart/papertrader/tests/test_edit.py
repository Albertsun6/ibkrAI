"""盘中改计划：没成交的换新的挂，手里的在原单上改。看的是假盈透那边真实的单，不是程序自己的说法。"""

import json
import time
from datetime import UTC, datetime
from types import SimpleNamespace as NS

import pytest
from fakeib import T0, FakeIB, Rig, plan

from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.auto_trade import PlanError, latest
from ibkr_engine.grid.paper import Live
from papertrader import live
from papertrader.__main__ import App
from papertrader.runner import EDITABLE
from papertrader.store import Store

PID = "p" * 32
ME = "U00000000"
NEW = {"low": 99.0, "high": 105.0, "dev": 0.6, "stop_low": 97.0, "stop_high": 107.0, "shares": 150, "end_ts": T0 + 3600}


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def edit(rig, **over):
    old = {k: rig.r.plan[k] for k in EDITABLE}
    return rig.t.command(PID, "edit", token=json.dumps({**old, "held": rig.r.net, **over}))


def ends(rig, kind):
    return {x.gat or x.gtd for x in rig.live(kind)}


def test_waiting_orders_are_all_replaced(rig):
    rig.go()
    assert edit(rig, **NEW) == ""
    rig.wait(10, 102.0)
    assert sorted((x.price, x.qty) for x in rig.live("entry")) == [(p, 50) for p in (99.0, 99.3, 99.6, 104.4, 104.7, 105.0)]
    assert {x.trigger for x in rig.live("guard")} == {97.0, 107.0}
    assert ends(rig, "entry") == ends(rig, "clock") == {"20260106-16:00:00"}
    assert len(rig.live("take")) == len(rig.live("clock")) == 6 and not rig.r.holds


def test_held_shares_are_changed_in_place_and_never_uncovered(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    mine = {x.ref: x.oid for k in ("take", "guard", "clock") for x in rig.live(k) if rig.ib.book[x.parent].state == "filled"}
    assert len(mine) == 3 and rig.covered() == 100
    assert edit(rig, **NEW) == ""
    for _ in range(4):
        rig.bar(101.0)
        assert rig.covered() == 100 == rig.ib.pos
    kept = {ref: rig.ib.book[oid] for ref, oid in mine.items()}
    assert all(x.state == "live" and x.qty == 100 for x in kept.values())  # 还是那三张，数量没动
    by = {ref.rsplit("-", 1)[1]: x for ref, x in kept.items()}
    assert by["take"].price == 104.4 and by["guard"].trigger == 97.0 and by["clock"].gat == "20260106-16:00:00"
    assert sorted(x.price for x in rig.live("entry")) == [99.3, 104.4, 104.7, 105.0]  # 买过的那档不再买；改成 150 股后手里 100，只够再挂一档
    assert not rig.r.holds and not rig.live("solo") and not rig.live("stop")


def test_only_the_deadline(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    assert edit(rig, end_ts=T0 + 600) == ""
    rig.wait(10, 101.0)
    assert ends(rig, "clock") == ends(rig, "entry") == {"20260106-15:10:00"}
    rig.wait(600, 101.0)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_later_deadline_keeps_going(rig):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    assert edit(rig, end_ts=T0 + 9000) == ""
    rig.wait(7300, 101.0)
    assert rig.ib.pos == 100 == rig.covered() and rig.r.state == "运行"
    rig.wait(1800, 101.0)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


def test_half_filled_entry(rig):
    rig.go()
    rig.ib.cap = 40
    rig.bar(100.4)
    rig.ib.cap = 10**9
    rig.wait(5, 101.0)
    assert rig.ib.pos == 40
    assert edit(rig, **NEW) == ""
    rig.wait(20, 101.0)
    assert rig.ib.pos == 40 == rig.covered()
    assert {x.trigger for x in rig.ib.active() if x.trigger and x.side < 0} == {97.0}
    assert (99.6, 60) in [(x.price, x.qty) for x in rig.live("entry")]  # 剩下的按原来的数量补完


def test_level_already_passed_waits(rig):
    rig.go()
    assert edit(rig, low=102.4, high=106.0, stop_low=101.0, stop_high=108.0) == ""  # 三档买入都在现价上面
    rig.wait(20, 102.0)
    assert rig.ib.pos == 0 and not [x for x in rig.live("entry") if x.side > 0]
    rig.wait(10, 103.0)
    assert sorted(x.price for x in rig.live("entry") if x.side > 0) == [102.4, 102.6, 102.8]


def test_broker_says_no(rig):
    """改止损被拒：原来的止损还在，账上也退回原价，不再开新仓。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    rig.ib.reject["guard"] = (201, "no")
    assert edit(rig, stop_low=97.0) == ""
    rig.wait(20, 101.0)
    assert rig.covered() == 100 and "改单被拒" in rig.r.holds["trouble"]
    held = [o for o in rig.r.open(rig.t) if o.kind == "guard" and rig.t.orders[o.parent].filled]
    assert [o.trigger for o in held] == [98.0] == [rig.ib.book[o.oid].trigger for o in held]
    sent = len(rig.ib.sent)
    rig.wait(60, 101.0)
    assert len(rig.ib.sent) == sent  # 不反复去撞
    rig.ib.reject.clear()
    assert rig.t.command(PID, "resume") == ""
    rig.wait(20, 101.0)
    assert [rig.ib.book[o.oid].trigger for o in held] == [97.0] and rig.covered() == 100 and not rig.r.holds


def test_old_records_survive_a_refusal(rig):
    """更新前存下的单子没有新加的几项，被拒时也不能把程序带崩。"""
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    for o in rig.t.orders.values():
        for k in ("rev", "before", "refused"):
            o.__dict__.pop(k, None)
    rig.r.__dict__.pop("rev", None)
    o = next(o for o in rig.r.open(rig.t) if o.kind == "guard" and rig.t.orders[o.parent].filled)
    rig.t.on_error(o.oid, 201, "no")
    assert "止损单出错：201 no" in rig.r.holds["trouble"]
    assert rig.t.command(PID, "resume") == "" and edit(rig, stop_low=97.0) == ""
    rig.wait(20, 101.0)
    assert rig.ib.book[o.oid].trigger == 97.0


@pytest.mark.parametrize(
    ("over", "why"),
    [({"end_ts": T0 + 30}, "晚于现在"), ({"stop_low": 101.5, "low": 101.8}, "新的止损"), ({"end_ts": T0 + 86400}, "不开放")],
)
def test_refused_edits_change_nothing(rig, over, why):
    rig.go()
    rig.bar(100.4)
    rig.wait(20, 101.0)
    before, sent = dict(rig.r.plan), len(rig.ib.sent)
    assert why in edit(rig, **over)
    rig.wait(20, 101.0)
    assert rig.r.plan == before and len(rig.ib.sent) == sent


def test_not_while_closing_or_offline(rig):
    rig.go()
    rig.bar(100.4)
    rig.drop()
    assert "没连上" in edit(rig, end_ts=T0 + 600)
    rig.connect()
    rig.ib.hang_cancel = True
    rig.t.command(PID, "flat")
    assert "正在平仓" in edit(rig, end_ts=T0 + 600)


def test_grid_only_changes_the_deadline(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan(strategy="2")])
    rig.go()
    assert "只能改截止" in edit(rig, high=105.0)
    assert edit(rig, end_ts=T0 + 3600) == ""
    rig.wait(20, 102.0)
    assert ends(rig, "entry") == {"20260106-16:00:00"}


def test_restart_after_edit(tmp_path):
    a = Rig(Store(tmp_path))
    a.go()
    a.bar(100.4)
    a.wait(20, 101.0)
    edit(a, **NEW)
    a.wait(10, 101.0)
    a.drop()
    b = Rig(Store(tmp_path), a.ib)
    b.ts, b.ib.now = a.ts, float(a.ts)
    sent = len(b.ib.sent)
    b.wait(30, 101.0)
    assert b.r.plan["low"] == 99.0 and b.covered() == 100 and len(b.ib.sent) == sent


@pytest.mark.parametrize("cap", [7, 30, 10**9])
def test_edit_at_any_moment_never_reverses(tmp_path, cap):
    """在每一根线上都改一次，价格来回走：持仓永远有止损、不超过计划，最后清零。"""
    path = [102, 100.4, 100.2, 101, 103.6, 104, 102, 99.9, 100.6, 103.5, 104.1, 102]
    for when in range(1, len(path)):
        d = tmp_path / f"{cap}-{when}"
        d.mkdir()
        rig = Rig(Store(d))
        rig.ib.cap = cap
        rig.go()
        for i, p in enumerate(path * 2):
            if i == when:
                edit(rig, low=100.1, high=103.9, stop_low=98.5, stop_high=105.5, shares=150, end_ts=T0 + 900)
            rig.wait(15, p)
            assert abs(rig.ib.pos) <= 300 and rig.r.net == rig.ib.pos
            if rig.ib.pos and rig.r.running and not rig.r.job:
                assert rig.covered() >= abs(rig.ib.pos), (when, i)
        rig.wait(900, 102.0)
        assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_lone_stop_moves_too(rig):
    """只买到一部分时补的那张止损：进场单还没撤掉的那几秒，它也要先改到新价。"""
    rig.go()
    rig.ib.cap, rig.ib.hang_cancel = 40, True
    rig.bar(100.4)
    rig.ib.cap = 10**9
    rig.wait(5, 101.0)
    assert [x.trigger for x in rig.live("solo")] == [98.0]
    assert edit(rig, stop_low=97.0) == ""
    rig.wait(5, 101.0)
    assert [x.trigger for x in rig.live("solo")] == [97.0] and rig.covered() == 40


# ---------- 实盘：从页面一直到单子 ----------
def on_page(tmp_path):
    """合天那边的开关，和它对着的下单程序，用同一个数据目录。"""
    conn = init_db(tmp_path / "engine.db")
    body = {"symbol": "ABCD", "start": T0, "end": T0 + 7200, "low": 100, "high": 104, "strategy": "1", "shares": 300, "dev": 0.4, "stop_low": 98, "stop_high": 106, "live": True}
    auto_trade.save(conn, tmp_path, at(T0 - 3600), body, real=True)
    p = latest(conn)[0]
    page = Live(tmp_path)
    page.approve(p)
    store = Store(tmp_path, "live")
    rig = Rig(store, FakeIB(accounts=ME, port=4001), plans=[p], port=4001, venue=live.Live(ME, store.confirmed))
    rig.go()
    return conn, page, rig, p, body


def at(ts):
    return datetime.fromtimestamp(ts, UTC)


def press(page, rig, old, new, record, monkeypatch):
    """页面等回话的时候，下单程序照常转。"""
    app = App(rig.store, rig.t, rig.gw)
    monkeypatch.setattr(page, "status", lambda: {"running": True})
    monkeypatch.setattr("papertrader.__main__.COMMAND_TTL", 1e18)
    monkeypatch.setattr("ibkr_engine.grid.paper.time", NS(time=time.time, sleep=lambda _: app.commands()))
    page.edit(old, new, record)


def test_from_the_page_to_the_broker(tmp_path, monkeypatch):
    conn, page, rig, p, body = on_page(tmp_path)
    rig.bar(100.4)
    rig.wait(20, 101.0)
    now = at(T0 + 60)
    old, new = auto_trade.edited(conn, now, {**body, "plan_id": p["plan_id"], "shares": 60, "stop_low": 97, "end": T0 + 3600.0}, True)
    press(page, rig, old, new, lambda: auto_trade.record(conn, now, new), monkeypatch)
    rig.wait(20, 101.0)
    assert not rig.r.holds and rig.covered() == 100 == rig.ib.pos  # 股数改小了，手里的 100 股还是 100 股
    assert {(x.side, x.qty) for x in rig.live("entry")} == {(-1, 20)}  # 手里已经超过 60 股，不再加买；卖出那边照挂
    assert not rig.r.holds and {x.trigger for x in rig.ib.active() if x.trigger and x.side < 0} == {97.0}
    saved = latest(conn)[0]
    assert (saved["shares"], saved["end_ts"]) == (60, T0 + 3600) and page.wants(saved) and not page.wants(old)
    assert rig.t.venue.wants(saved)
    rig.wait(10, 103.6)  # 止盈照常成交，同价的卖出是新数量
    assert rig.ib.pos == -20 and not rig.r.holds


def test_refused_on_the_way(tmp_path, monkeypatch):
    conn, page, rig, p, body = on_page(tmp_path)
    rig.t.command(p["plan_id"], "flat")
    old, new = auto_trade.edited(conn, at(T0 + 60), {**body, "plan_id": p["plan_id"], "shares": 60}, True)
    with pytest.raises(PlanError, match="正在平仓"):
        press(page, rig, old, new, lambda: pytest.fail("存了"), monkeypatch)
    assert page.wants(old) and not page.wants(new) and latest(conn)[0]["shares"] == 300


def test_a_fill_while_asking_calls_the_edit_off(tmp_path, monkeypatch):
    """问保证金时手里没有，照办前成交了：问的数不对了，不改，原来的不动。"""
    conn, page, rig, p, body = on_page(tmp_path)
    rig.bar(100.4)
    rig.wait(20, 101.0)
    assert rig.r.net
    was = dict(rig.r.plan)
    old, new = auto_trade.edited(conn, at(T0 + 60), {**body, "plan_id": p["plan_id"], "shares": 600}, True)
    monkeypatch.setattr(page, "edit", lambda o, n, record, held=0: type(page).edit(page, o, n, record, held=held))
    with pytest.raises(PlanError, match="保证金要重新算"):
        press(page, rig, old, new, lambda: pytest.fail("存了"), monkeypatch)
    assert rig.r.plan == was and latest(conn)[0]["shares"] == 300 and page.wants(old) and not page.wants(new)
    monkeypatch.setattr(page, "edit", lambda o, n, record: type(page).edit(page, o, n, record, held=rig.r.net))
    press(page, rig, old, new, lambda: None, monkeypatch)
    assert rig.r.plan["shares"] == 600


def test_an_edit_that_needs_more_must_say_what_was_asked(rig):
    """合天手里是老的一份，以为是减、不用问：其实比正在跑的多，下单程序不收。"""
    rig.go()
    assert edit(rig, shares=150) == ""
    old = {k: rig.r.plan[k] for k in EDITABLE}
    for more in ({"shares": 240}, {"high": old["high"] + 0.5}, {"end_ts": old["end_ts"] + 60}):
        assert "重新算" in rig.t.command(PID, "edit", token=json.dumps({**old, **more})) and {k: rig.r.plan[k] for k in EDITABLE} == old
    assert rig.t.command(PID, "edit", token=json.dumps({**old, "shares": 120})) == ""


def test_a_fill_whose_details_are_late_calls_the_edit_off(rig):
    """盈透说成交了、明细还没到：账上看着还是没有，也不能按没有算。"""
    rig.go()
    o = next(o for o in rig.r.open(rig.t) if o.kind == "entry" and o.side > 0)
    rig.t.on_order(o.oid, "Submitted", 30)
    assert rig.r.net == 0 and "刚有成交" in edit(rig, shares=600) and rig.r.plan["shares"] == 300


def test_page_and_program_agree_on_the_version_and_the_wait():
    from papertrader.runner import LATE
    from papertrader.store import CODE

    from ibkr_engine.grid import paper

    assert paper.code() == CODE and paper.LATE == LATE


def test_claimed_or_withdrawn_never_both(tmp_path):
    """页面作废的指令，程序接不到；程序接下的，页面作废不掉，也不会执行第二遍。"""
    store = Store(tmp_path, "live")
    put = "INSERT INTO commands (at, plan_id, action) VALUES (0, 'x', 'edit')"
    void = "UPDATE commands SET reply='作废' WHERE id=? AND reply IS NULL"
    first, second = store.conn.execute(put).lastrowid, store.conn.execute(put).lastrowid
    assert store.conn.execute(void, (first,)).rowcount == 1 and not store.claim(first)
    assert store.claim(second) and store.conn.execute(void, (second,)).rowcount == 0
    assert not store.claim(second) and store.commands() == []


def test_both_sides_agree_on_what_can_change():
    assert set(auto_trade.CHANGEABLE) == EDITABLE


def test_passed_levels_after_an_edit_say_so(rig):
    rig.go()
    assert edit(rig, low=102.5, high=108.0, stop_low=100.0, stop_high=110.0) == ""  # 买入价都改到现价上面了
    rig.wait(10, 102.0)
    assert not [x for x in rig.live("entry") if x.side > 0] and rig.ib.pos == 0
    assert "回来再挂" in rig.t.view()["plans"][PID]["why"]
    rig.wait(10, 105.0)
    assert len([x for x in rig.live("entry") if x.side > 0]) == 3
    assert "回来再挂" not in rig.t.view()["plans"][PID]["why"]
