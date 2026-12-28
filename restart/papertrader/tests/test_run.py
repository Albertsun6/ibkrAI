"""一条计划从头跑到尾，中间出各种意外。每条都看假盈透那边真实的单和持仓，不看程序自己的说法。"""

import pytest
from fakeib import T0, FakeIB, Rig, plan
from papertrader.store import Store


@pytest.fixture
def rig(tmp_path):
    return Rig(Store(tmp_path))


def test_places_both_sides_with_stops(rig):
    rig.go()
    es, gs = rig.live("entry"), rig.live("guard")
    assert sorted(x.price for x in es) == [100.0, 100.2, 100.4, 103.6, 103.8, 104.0]
    assert len(gs) == 6 and {x.trigger for x in gs} == {98.0, 106.0}
    assert all(x.tif == "GTD" and x.gtd == "20260106-17:00:00" and x.rth for x in es)
    assert all(x.tif == "GTC" and x.type == "STP LMT" and x.parent for x in gs)
    assert not any(x.account != "DU0000001" for x in rig.ib.book.values())


@pytest.mark.parametrize("start", [103.9, 104.5, 107.0])  # 越过两档、越过三档、连止损都过了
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


def test_passed_levels_stay_away_after_other_side_fills(rig):
    rig.go(104.5)
    rig.bar(100.4)  # 一下子掉到买入价：先成交买入，卖出那头不能再挂
    rig.wait(20, 100.6)
    assert rig.ib.pos == 100 == rig.covered() and not [x for x in rig.live("entry") if x.side < 0]


def test_hold_also_covers_waiting_levels(rig):
    rig.go(104.5)
    rig.t.command("p" * 32, "pause", token="a")
    rig.wait(10, 103.0)
    assert not rig.live("entry")
    rig.t.command("p" * 32, "unpause", token="a")
    rig.wait(10, 103.0)
    assert len(rig.live("entry")) == 6


def test_round_trip_ends_flat(rig):
    rig.go()
    rig.bar(100.4)
    assert rig.ib.pos == 100 and not [x for x in rig.live("entry") if x.side < 0]  # 一头成交，另一头撤掉
    rig.wait(10, 100.6)
    assert rig.ib.pos == 100 == rig.covered()
    assert sum(x.qty for x in rig.live("take")) == 100
    rig.wait(10, 104.1)
    assert rig.ib.pos == 0 and rig.r.net == 0 and not rig.ib.active()
    v = rig.t.view()["plans"]["p" * 32]
    assert v["realized"] > 300 and v["count"] == len(rig.ib.execs)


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
    assert len(rig.ib.held_back) == 12 and not rig.ib.book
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
    assert len(ib.sent) <= 12 and not ib.active()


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


def test_exit_rejected_stops_opening(rig):
    rig.go()
    rig.ib.reject["take"] = (201, "no")
    rig.bar(100.4)
    rig.wait(3, 100.6)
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
    assert len(rig.ib.execs) == len(rig.r.fills) and len(rig.ib.sent) > n
    assert not [x for x in rig.live("entry") if x.side < 0]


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
    b.wait(15, 104.1)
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


def test_pause_lease_expires(rig):
    rig.go()
    rig.t.command("p" * 32, "pause", token="a")
    rig.settle()
    assert not rig.live("entry")
    rig.wait(35, 102.0)
    assert len(rig.live("entry")) == 6


def test_hold_keeps_exits_and_resume(rig):
    rig.go()
    rig.bar(100.4)
    rig.bar(100.6)
    rig.t.command("p" * 32, "hold")
    rig.wait(10, 100.6)
    assert not rig.live("entry") and rig.live("take") and rig.covered() == 100
    assert rig.t.command("p" * 32, "resume") == ""
    rig.wait(10, 100.6)
    assert len(rig.live("entry")) == 2  # 同一头剩下的两档挂回来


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
    """一根线扫过两头：最后必须是空仓，不能两边都留着。"""
    rig.go()
    rig.ib.hang_cancel = True
    rig.ib.trade(100.4)
    rig.ib.trade(103.6)
    rig.gw.pump(0)
    rig.ib.hang_cancel = False
    rig.wait(40, 102.0)
    assert rig.ib.pos == 0 and rig.r.net == 0 and not rig.ib.active()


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
    rig.bar(102.0)  # 格子在开始后第一根 5 秒线挂出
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
