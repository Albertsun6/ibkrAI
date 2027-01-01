"""主循环：从合天的库里接计划、听指令、断线重连、停得下来。"""

import time

import pytest
from fakeib import T0, Rig, plan
from papertrader import __main__ as main
from papertrader import store
from papertrader.__main__ import App
from papertrader.store import Store

from ibkr_engine.db import init_db
from ibkr_engine.grid.auto_trade import FIELDS


def put(conn, **over):
    p = {**plan(), "own": 0, "live": 1, **over}
    conn.execute(f"INSERT INTO grid_window_forecasts ({', '.join(FIELDS)}, cancelled, created_at, actor) VALUES ({','.join('?' * len(FIELDS))}, ?, '', '')",
                 (*(p[k] for k in FIELDS), over.get("cancelled", 0)))  # fmt: skip
    conn.commit()
    return p


@pytest.fixture
def world(tmp_path, monkeypatch):
    conn = init_db(tmp_path / "engine.db")
    rig = Rig(Store(tmp_path), plans=[])
    app = App(rig.store, rig.t, rig.gw)
    app.next_connect = 0
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: then(77, "STK", 0.01, ""))
    monkeypatch.setattr(rig.gw, "watch", lambda s, *_: rig.gw.watching.setdefault(s, [1, 2, 3]) and None)
    monkeypatch.setattr(rig.gw, "unwatch", lambda s: rig.gw.watching.pop(s, None))
    monkeypatch.setattr(rig.gw, "connect", rig.connect)

    def turn(n=1):
        for _ in range(n):
            app.next_plans = 0
            app.once(0)

    return conn, rig, app, turn


def ask(rig, action, price=0.0, at=None):
    c = rig.store.conn
    cid = c.execute("INSERT INTO commands (at, plan_id, action, price) VALUES (?,?,?,?)", (at or rig.ib.now, "p" * 32, action, price)).lastrowid
    return lambda: c.execute("SELECT reply FROM commands WHERE id=?", (cid,)).fetchone()[0]


def test_only_live_plans_and_edits_before_start(world):
    conn, rig, app, turn = world
    put(conn, live=0, plan_id="s" * 32)
    put(conn)
    turn()
    assert list(rig.t.runners) == ["p" * 32] and "ABCD" in rig.gw.watching
    put(conn, shares=600)
    turn()
    assert rig.r.plan["shares"] == 600
    put(conn, cancelled=1)
    turn()
    assert not rig.t.runners and not rig.gw.watching


def test_far_or_late_plans_are_not_picked_up(world):
    conn, rig, app, turn = world
    put(conn, start_ts=T0 + 3600, end_ts=T0 + 7200)
    turn()
    assert not rig.t.runners
    put(conn, start_ts=T0 - 600, end_ts=T0 + 7200)  # 程序启动晚了，已经开始 9 分钟
    turn()
    assert not rig.t.runners


@pytest.mark.parametrize(("late", "taken"), [(120, True), (121, False)])
def test_restarted_within_the_two_minutes_still_picks_it_up(world, late, taken):
    """等保证金的那两分钟里程序断过、又拉起来：还接着办。"""
    conn, rig, app, turn = world
    rig.ib.now = float(T0)
    put(conn, start_ts=T0 - late, end_ts=T0 + 7200)
    turn()
    assert bool(rig.t.runners) is taken


def test_lost_contract_answer_is_asked_again(world, monkeypatch):
    """查合约时断线，回话丢了：重连后再问一次，计划照常接进来。晚到的第二份回话不顶掉已经接进来的。"""
    conn, rig, app, turn = world
    asked = []
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: asked.append(then))
    put(conn)
    turn(5)
    assert len(asked) == 1  # 没到时候不重复问
    rig.drop()
    app.next_connect = 0
    turn(3)
    assert rig.t.ready and not rig.t.runners
    app.asked["p" * 32] -= main.REASK
    turn(3)
    assert len(asked) == 2
    asked[0](0, "", 0.0, "找不到这只")  # 前一次的报错晚到，不算
    assert not rig.t.runners
    asked[1](77, "STK", 0.01, "")
    r = rig.r
    r.state = "运行"
    asked[0](88, "STK", 0.01, "")
    assert rig.r is r and r.con_id == 77 and r.state == "运行"
    turn(2)
    assert len(asked) == 2


def test_answer_for_the_old_symbol_is_dropped(world, monkeypatch):
    """查合约那几秒里换了标的：旧标的的回话不算，新标的马上重新查。"""
    conn, rig, app, turn = world
    asked = []
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: asked.append((p["symbol"], then)))
    put(conn)
    turn()
    conn.execute("UPDATE grid_window_forecasts SET symbol='WXYZ'")
    conn.commit()
    asked[0][1](77, "STK", 0.01, "")
    assert not rig.t.runners
    turn()
    assert [s for s, _ in asked] == ["ABCD", "WXYZ"]
    asked[1][1](88, "STK", 0.01, "")
    assert rig.r.con_id == 88 and rig.r.plan["symbol"] == "WXYZ"


def test_never_answered_says_so(world, monkeypatch):
    conn, rig, app, turn = world
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: None)
    p = put(conn)
    turn()
    rig.ib.now = float(p["start_ts"] + main.LATE + 1)
    turn()
    assert rig.r.state == "没跑" and "没回合约资料" in rig.r.note and not app.asked


def test_contract_answer_from_before_a_reconnect_is_ignored(world):
    """断线前问的合约，重连后回话才轮到处理：不算，也不能让程序出错退出。"""
    _, rig, _, _ = world
    rig.gw.asking.pop(999999, None)
    rig.gw._resolved(999999)


def test_commands(world):
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    late = ask(rig, "flat", at=rig.ib.now - 100)
    hold = ask(rig, "hold")
    turn()
    assert "没有执行" in late() and hold() == ""
    assert not app.quit and not rig.live("entry")


def test_old_minutes_are_dropped_when_the_stock_is_done(world):
    """这只做完退订后，留着的分钟线会过时，下次再做不能拿来看趋势；还在做的不清。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].minutes = [[T0 - 60, 102, 102, 102, 102, 1, 102.0]]
    turn()
    assert rig.t.feeds["ABCD"].minutes
    rig.t.runners["p" * 32].state = "已结束"
    turn()
    assert "ABCD" not in rig.gw.watching and rig.t.feeds["ABCD"].minutes == []


def test_stop_before_it_starts(world):
    """接手了还没开始就点停止：一张都不挂，也不会再接一次。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    stop = ask(rig, "hold")
    turn()
    assert stop() == "" and rig.r.state == "没跑" and rig.r.note == "已停止"
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    turn(3)
    assert rig.r.state == "没跑" and not rig.live("entry")


def test_dropped_while_looking_up_the_contract(world, monkeypatch):
    conn, rig, app, turn = world
    late = []
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: late.append(then))
    put(conn)
    turn()
    put(conn, cancelled=1)
    late[0](77, "STK", 0.01, "")
    assert not rig.t.runners


def test_reconnects_by_itself(world):
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    rig.drop()
    app.next_connect = time.monotonic() + 60
    turn()
    assert not rig.t.ready
    app.next_connect = 0
    turn()
    assert rig.t.ready


def test_shared_rules_count_as_code():
    names = {p.name for p in store.SOURCES}
    assert {"runner.py", "guard.py", "rules.py", "signals.py", "spec.py"} <= names


def test_code_change_pauses_running_plans(tmp_path, monkeypatch):
    a = Rig(Store(tmp_path))
    a.go()
    monkeypatch.setattr("papertrader.store.CODE", "new")
    b = Rig(Store(tmp_path), a.ib)
    assert "更新过" in b.r.holds["trouble"]
    b.ts = a.ts
    b.wait(10, 102.0)
    assert not b.live("entry")
    assert b.t.command("p" * 32, "resume") == ""


def test_paper_leaves_when_nothing_is_left(world):
    """都做完就自己退出；还有没到时间的就等着。"""
    conn, rig, app, turn = world
    put(conn, start_ts=T0 + 3600, end_ts=T0 + 7200)
    turn()
    rig.ib.now += 1000
    turn()
    assert not app.quit
    rig.ib.now = T0 + 3600 + 1000  # 错过了开始时间
    turn()
    rig.ib.now += 121
    turn()
    assert app.quit


@pytest.mark.parametrize("new_code", [True, False])
def test_old_program_leaves_when_only_later_plans_remain(world, monkeypatch, new_code):
    """更新过、手上没活、只剩明天的：退出，留给新版。没更新过的照旧守着。"""
    conn, rig, app, turn = world
    put(conn, start_ts=T0 + 86400, end_ts=T0 + 90000)
    monkeypatch.setattr("papertrader.__main__.replaced", lambda: new_code)
    turn()
    rig.ib.now += 200
    turn()
    assert app.quit is new_code


def test_old_program_stays_for_one_about_to_start(world, monkeypatch):
    conn, rig, app, turn = world
    put(conn)
    monkeypatch.setattr("papertrader.__main__.replaced", lambda: True)
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: None)  # 合约还没查回来
    turn()
    rig.ib.now += 30
    turn()
    assert not app.quit and not app.idle


@pytest.mark.parametrize("change", [{"cancelled": 1}, {"live": 0}])
def test_dropped_in_the_last_two_seconds(world, change):
    """程序两秒看一次计划。刚好在开始前删掉、改成推演的，也不能开跑。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    put(conn, **change)
    rig.go()
    assert rig.r.state == "没跑" and rig.r.note == "已取消" and not rig.live("entry")


def test_silent_gateway_is_dropped_and_tried_again(world, monkeypatch):
    """连上了却一直不打招呼：断开重来，不能一直占着。"""
    conn, rig, app, turn = world
    shut = []
    monkeypatch.setattr(rig.gw, "close", lambda: shut.append(1))
    rig.gw.up, rig.gw.hello = False, time.monotonic() - 10
    turn()
    assert not shut
    rig.gw.hello -= 30
    turn()
    assert shut


@pytest.mark.parametrize(("change", "state"), [({"shares": 30}, "运行"), ({"start_ts": T0 + 600}, "待开")])
def test_changed_in_the_last_two_seconds(world, change, state):
    """刚好在开始前改了股数或推迟了：按改过的做。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    put(conn, **change)
    rig.go()
    assert rig.r.state == state and all(x.qty <= 10 for x in rig.live("entry"))


def test_saved_before_it_says_done(world, monkeypatch):
    """先落盘再回话。回了话马上被杀，重启后也是办了的样子。"""
    conn, rig, app, turn = world
    order = []
    monkeypatch.setattr(app.store, "commands", lambda: [(1, rig.t.now(), "x", "hold", 0.0, "")])
    monkeypatch.setattr(app.store, "claim", lambda cid: True)
    monkeypatch.setattr(app.store, "save", lambda t: order.append("save"))
    monkeypatch.setattr(app.store, "reply", lambda *a: order.append("reply"))
    app.commands()
    assert order == ["save", "reply"]


@pytest.mark.parametrize("why", ["没打招呼", "没给全"])
def test_reset_really_reconnects(world, monkeypatch, why):
    """断开重来：等几秒就要连回来，不能每圈都把时间往后推。"""
    conn, rig, app, turn = world
    monkeypatch.setattr(rig.gw, "close", lambda: setattr(rig.gw.client.conn, "up", False))
    if why == "没打招呼":
        rig.gw.up, rig.gw.hello = False, time.monotonic() - 40
    else:
        rig.t.synced, rig.gw.asked = False, time.monotonic() - 70
    turn()
    assert not rig.gw.alive()
    due = app.next_connect
    turn(3)
    assert app.next_connect == due and not rig.gw.alive()
    app.next_connect = 0
    turn(2)
    assert rig.gw.alive() and rig.t.ready


def test_list_lost_in_a_break_does_not_blind_it_for_a_minute(world, monkeypatch):
    conn, rig, app, turn = world
    shut = []
    monkeypatch.setattr(rig.gw, "close", lambda: shut.append(1))
    rig.gw.phase, rig.gw.since = "orders", rig.ib.now  # 断的时候正等着一份
    rig.gw.error(-1, 1100, "lost")
    rig.gw.error(-1, 1102, "restored")
    rig.gw.pump(0)
    assert not rig.t.synced and rig.gw.torn
    rig.gw.asked -= 11
    turn()
    assert shut and not rig.t.connected


def test_leftovers_after_a_reset_do_nothing(world):
    """断开重来的那一圈，排着的「给全了」不再当真，不然会往断了的连接上发单。"""
    conn, rig, app, turn = world
    rig.gw.missing, rig.t.synced = {"execs"}, False
    rig.gw.phase, rig.gw.asked = "execs", time.monotonic() - 70
    rig.gw.execDetailsEnd(rig.ib.asked_execs)
    app.next_connect = time.monotonic() + 60
    turn()
    assert not rig.t.ready


def test_put_off_while_disconnected(world):
    """断线时把开始时间推迟：原来的时间到了，不算「过了开始时间」。"""
    conn, rig, app, turn = world
    put(conn)
    turn()
    put(conn, start_ts=T0 + 600)
    rig.ib.now = T0 + 200.0
    rig.t.tick()
    assert rig.r.state == "待开" and rig.r.plan["start_ts"] == T0 + 600


def test_futures_month_change_is_a_new_contract(world):
    conn, rig, app, turn = world
    put(conn, symbol="MNQ", contract="202612")
    turn()
    first = rig.r
    put(conn, symbol="MNQ", contract="202703")
    turn()
    assert rig.r is not first and rig.r.plan["contract"] == "202703"
