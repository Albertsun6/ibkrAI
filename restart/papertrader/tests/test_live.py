"""实盘的核对（ADR-0042）。全程假盈透，账号、价格、金额都是编的。判据是假盈透那头有没有收到下单报文。

每一道核对都有一条「只差这一样」的测试；test_every_check_matters 再把核对逐个拆掉，确认对应那条真的会失败。
"""

import fcntl
import json

import pytest
from fakeib import PLACE, Conn, FakeIB, Rig, plan
from test_guard import some, try_send, wrote

from ibkr_engine.db import init_db
from ibkr_engine.grid import paper as switch
from ibkr_engine.grid.auto_trade import mark
from papertrader import __main__ as app
from papertrader import guard, live
from papertrader.gateway import Gateway
from papertrader.store import Store
from papertrader.trader import DELAYED, Trader

ME = "U00000000"
P = plan(shares=3000, strategy="1")  # 比模拟盘的上限大：实盘不限多大


def venue(*plans, account=ME):
    seen = {p["plan_id"]: mark(p) for p in plans}
    return live.Live(account, lambda: seen)


def live_rig(folder, p=P, seen=None, account=ME, ib=None, port=4001, go=True):
    seen = seen or p
    folder.mkdir(exist_ok=True)
    rig = Rig(Store(folder, "live"), ib or FakeIB(accounts=ME, port=4001), plans=[p], port=port, venue=venue(seen, account=account))
    if go:
        rig.go()
    return rig


def test_runs_a_whole_plan(tmp_path):
    rig = live_rig(tmp_path)
    assert len(rig.live("entry")) == 6 and all(x.account == ME for x in rig.ib.book.values())
    rig.wait(20, 100.4)
    assert 0 < rig.ib.pos <= 3000
    assert rig.covered() == rig.ib.pos
    assert rig.t.command("p" * 32, "flat") == ""
    rig.wait(30, 100.4)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


# ---------- 只差一样，就一张都发不出 ----------
def silent(rig, why):
    rig.wait(30, 100.4)
    assert not wrote(rig.ib), "发出去了"
    told = " ".join([rig.gw.fatal, *(r.note for r in rig.t.runners.values())])
    assert why in told, told


def wrong_account(tmp_path):
    silent(live_rig(tmp_path, account="U002"), "不是你设的")


def paper_account(tmp_path):
    silent(live_rig(tmp_path, account="DU0000000", ib=FakeIB(accounts="DU0000000", port=4001)), "不是实盘账户")


def paper_port(tmp_path):
    silent(live_rig(tmp_path, port=4002, ib=FakeIB(accounts=ME, port=4002)), "端口")


def two_accounts(tmp_path):
    silent(live_rig(tmp_path, ib=FakeIB(accounts=ME + ",U003", port=4001)), "不是你设的")


def edited_after_confirm(tmp_path):
    silent(live_rig(tmp_path, {**P, "high": 104.5}, seen=P), "没有经你确认")


def delayed_quotes(tmp_path):
    rig = live_rig(tmp_path, go=False)
    rig.t.feeds["ABCD"].kind = DELAYED
    rig.go()
    silent(rig, "不是实时")


def holding_already(tmp_path):
    ib = FakeIB(accounts=ME, port=4001)
    ib.pos = 5
    silent(live_rig(tmp_path, ib=ib), "没清零")


ONE_OFF = [wrong_account, paper_account, paper_port, two_accounts, edited_after_confirm, delayed_quotes, holding_already]


@pytest.mark.parametrize("case", ONE_OFF, ids=lambda f: f.__name__)
def test_one_thing_wrong_sends_nothing(tmp_path, case):
    case(tmp_path)


# ---------- 出口自己也查一遍，不靠前面的流程 ----------
def exit_single_order(rig):
    """平仓单也不能超过确认过的股数。"""
    rig.r.pos["main"] = 4000
    return try_live(rig, rig.t.new(rig.r, "close", "main", -1, 3001, 100.0))


def exit_total(rig):
    """手里的加挂着的，不超过确认过的股数。"""
    rig.r.pos["main"] = 1
    return try_live(rig, some(rig, side=1))


def exit_edited(rig):
    rig.r.plan["low"] = 99.0
    return try_live(rig, some(rig))


def exit_delayed(rig):
    rig.t.feeds["ABCD"].kind = DELAYED
    return try_live(rig, some(rig))


def exit_stale(rig):
    rig.ib.now += 20
    return try_live(rig, some(rig))


def exit_account(rig):
    rig.gw.managedAccounts("U002")
    return try_live(rig, some(rig))


def exit_port(rig):
    rig.gw.client.conn = Conn(rig.ib, 4002)
    return try_live(rig, some(rig))


def exit_client(rig):
    rig.gw.client.clientId = 75
    return try_live(rig, some(rig))


def try_live(rig, o):
    return try_send(rig, o, account=ME)


EXIT = {exit_single_order: "超过上限", exit_total: "超过这条计划", exit_edited: "没有经你确认", exit_delayed: "不是实时",
        exit_stale: "没动静", exit_account: "不是你设的", exit_port: "端口", exit_client: "编号"}  # fmt: skip


@pytest.mark.parametrize("case", EXIT, ids=lambda f: f.__name__)
def test_the_exit_checks_again(tmp_path, case):
    assert EXIT[case] in case(live_rig(tmp_path))


# ---------- 逐个拆掉核对，对应的测试必须失败 ----------
def no(*_a, **_k):
    return ""


def drop_account(m):
    m.setattr(live.Live, "account_error", no)


def drop_mine(m):
    m.setattr(live.Live, "account_error", lambda self, a: "" if live.classify_accounts(a) == "live" else "登录的不是实盘账户")


def drop_kind(m):
    m.setattr(live.Live, "account_error", lambda self, a: "" if a == [self.account] else "登录的不是你设的那个账户")


def drop_ports(m):
    m.setattr(live, "PORTS", frozenset({4001, 4002, 7496, 7497}))


def drop_wire_port(m):
    m.setattr(guard.GuardedClient, "peer_port", lambda self: self.port)


def drop_single(m):
    m.setattr(live.Live, "most", lambda *a: 10**6)


def drop_seen(m):
    m.setattr(live.Live, "wants", lambda self, p: True)


def drop_entry(m):
    m.setattr(live.Live, "entry_error", no)


def drop_quotes(m):
    m.setattr(live.Live, "kinds", frozenset({1, 3}))


def drop_feed(m):
    m.setattr(Trader, "feed_error", no)


def drop_room(m):
    m.setattr(Trader, "room_error", no)


def drop_identity(m):
    m.setattr(guard.GuardedClient, "identity_error", no)


REMOVED = [
    (drop_account, wrong_account), (drop_mine, wrong_account), (drop_mine, exit_account), (drop_kind, paper_account), (drop_ports, paper_port), (drop_wire_port, exit_port),
    (drop_single, exit_single_order), (drop_seen, edited_after_confirm), (drop_seen, exit_edited), (drop_entry, exit_delayed), (drop_quotes, delayed_quotes),
    (drop_quotes, exit_delayed), (drop_feed, exit_stale), (drop_room, exit_total), (drop_identity, exit_client),
]  # fmt: skip


@pytest.mark.parametrize("drop,case", REMOVED, ids=lambda f: f.__name__)
def test_every_check_matters(tmp_path, monkeypatch, drop, case):
    with monkeypatch.context() as m:
        drop(m)
        with pytest.raises((pytest.fail.Exception, AssertionError)):  # 没拦下，或是靠别的核对才拦下
            if case in EXIT:
                assert EXIT[case] in case(live_rig(tmp_path))
            else:
                case(tmp_path)


# ---------- 行情断了、变成延迟、断线：已挂的都留着 ----------
def lose(rig, how):
    if how == "delayed":
        rig.gw.watch("ABCD", 77, "STK")
        rig.gw.marketDataType(rig.gw.watching["ABCD"][0], DELAYED)
        rig.gw.pump(0)
    elif how == "stale":
        rig.ib.now += 20
    else:
        rig.drop()
    for _ in range(3):
        rig.settle()


@pytest.mark.parametrize("held", [False, True])
@pytest.mark.parametrize("how", ["delayed", "stale", "offline"])
def test_resting_orders_stay_when_quotes_are_lost(tmp_path, how, held):
    rig = live_rig(tmp_path)
    if held:
        rig.wait(10, 100.4)
        assert rig.ib.pos > 0 and rig.live("take")
    before = {x.oid: (x.price, x.trigger, x.qty) for x in rig.ib.book.values() if x.state == "live"}
    n = len(wrote(rig.ib))
    lose(rig, how)
    after = {x.oid: (x.price, x.trigger, x.qty) for x in rig.ib.book.values() if x.state == "live"}
    assert before and after == before and len(wrote(rig.ib)) == n, "动了已经挂着的单"
    assert "已挂的单还在" in rig.t.view()["plans"]["p" * 32]["why"] and "trouble" not in rig.r.holds


def test_paper_still_pulls_entries_when_quotes_are_lost(tmp_path):
    rig = Rig(Store(tmp_path))
    rig.go()
    lose(rig, "stale")
    assert not rig.live("entry") and rig.r.holds["feed"]


def test_no_new_entry_on_an_old_price_until_quotes_return(tmp_path):
    rig = live_rig(tmp_path)
    x = rig.live("entry")[0]
    lose(rig, "stale")
    rig.t.orders[x.oid].ending = True  # 少了一张，行情没回来不补
    rig.ib.kill(x)
    rig.gw.pump(0)
    n = len(rig.ib.sent)
    for _ in range(5):
        rig.settle()
    assert len(rig.ib.sent) == n and "trouble" not in rig.r.holds
    rig.ts = int(rig.ib.now)
    rig.wait(10, 102.0)
    assert len(rig.live("entry")) == 6


def test_fills_while_offline_are_reconciled(tmp_path):
    """断线时成交：盈透那边止损照样在；连上先对账，再撤另一头、挂止盈。"""
    rig = live_rig(tmp_path)
    lose(rig, "offline")
    rig.ib.trade(100.4)
    held = rig.ib.pos
    assert held > 0 and rig.covered() == held and rig.r.net == 0
    rig.connect()
    rig.wait(20, 100.6)
    assert rig.r.net == rig.ib.pos == held and rig.covered() == held and rig.live("take")


def test_stop_hit_while_offline(tmp_path):
    rig = live_rig(tmp_path)
    lose(rig, "offline")
    for price in (100.4, 97.9):
        rig.ib.trade(price)
    rig.connect()
    rig.wait(30, 97.9)
    assert rig.ib.pos == rig.r.net and rig.covered() == abs(rig.ib.pos)


def test_delayed_ticks_are_ignored(tmp_path):
    rig = live_rig(tmp_path)
    rig.gw.watch("ABCD", 77, "STK")
    rid, f = rig.gw.watching["ABCD"][0], rig.t.feeds["ABCD"]
    f.bid = f.ask = 1.0
    for kind in (66, 67, 68):
        rig.gw.tickPrice(rid, kind, 55.0, None)
    rig.gw.pump(0)
    assert (f.bid, f.ask, f.price) == (1.0, 1.0, 0.0)


# ---------- 两边分开 ----------
def test_books_and_numbers_are_separate(tmp_path):
    a, b = Rig(Store(tmp_path)), live_rig(tmp_path)
    a.go()
    assert a.t.venue.client_id != b.t.venue.client_id
    assert {"paper.db", "live.db"} <= {p.name for p in (tmp_path / "auto_trade").iterdir()}
    again = Trader(Store(tmp_path, "live"), venue=b.t.venue)
    again.store.load(again)
    assert again.runners["p" * 32].plan["shares"] == 3000 and a.r.plan["shares"] == 300
    # 模拟盘那边编号 75 的单和成交，实盘这边不认
    from decimal import Decimal
    from types import SimpleNamespace as NS

    n = len(b.t.seen)
    b.gw.execDetails(-1, None, NS(clientId=75, orderId=1, execId="z.1", side="BOT", shares=Decimal(10), price=1.0, time=""))
    b.gw.pump(0)
    assert len(b.t.seen) == n


def test_paper_program_cannot_use_a_live_account_or_port(tmp_path):
    rig = Rig(Store(tmp_path), FakeIB(accounts=ME, port=4001), port=4001)
    rig.go()
    assert not wrote(rig.ib)


# ---------- 启动 ----------
@pytest.fixture
def ready(tmp_path, monkeypatch):
    """都齐；真去连网就算失败。"""
    monkeypatch.setattr(Gateway, "connect", lambda *a: (_ for _ in ()).throw(ConnectionAbortedError("到了连网这一步")))
    monkeypatch.setattr(switch, "LIVE_OPEN", True)
    switch.write_account(tmp_path, ME)
    init_db(tmp_path / "engine.db")
    return tmp_path


def start(folder, port="4001"):
    code = app.main(["--data-dir", str(folder), "--port", port, "--live"])
    return code, json.loads((folder / "auto_trade/live_status.json").read_text())["error"]


def test_starts_when_everything_is_ready(ready):
    with pytest.raises(ConnectionAbortedError):
        start(ready)


@pytest.mark.parametrize("miss,why", [("open", "还没开放"), ("port", "不是实盘端口"), ("account", "账号")])
def test_will_not_start_when_one_is_missing(ready, monkeypatch, miss, why):
    if miss == "open":
        monkeypatch.setattr(switch, "LIVE_OPEN", False)
    elif miss == "account":
        (ready / "auto_trade/live_account").unlink()
    code, error = start(ready, "4002" if miss == "port" else "4001")
    assert code == 2 and why in error


def test_second_live_copy_will_not_start(ready):
    with open(ready / "auto_trade/live.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert app.main(["--data-dir", str(ready), "--port", "4001", "--live"]) == 3


def test_account_file_is_private_and_never_shown(ready):
    path = ready / "auto_trade/live_account"
    assert path.stat().st_mode & 0o777 == 0o600
    assert ME not in repr(venue(P))
    for bad in ("DU0000000", "", "abc", "U1,U2"):
        with pytest.raises(Exception, match="账号不对"):
            switch.write_account(ready, bad)
    assert switch.read_account(ready) == ME


def test_account_never_logged(tmp_path, caplog):
    caplog.set_level("DEBUG")
    rig = live_rig(tmp_path)
    rig.wait(20, 100.4)
    rig.store.publish(rig.t.view())
    assert ME not in caplog.text and ME not in (rig.store.folder / "live_status.json").read_text()
    rows = rig.store.conn.execute("SELECT body FROM sent").fetchall()
    assert rows and ME not in str(rows)


# ---------- 主循环：只做确认过的，都做完自己走 ----------
@pytest.fixture
def world(tmp_path, monkeypatch):
    from test_app import put

    conn = init_db(tmp_path / "engine.db")
    put(conn, shares=3000)
    put(conn, shares=300, plan_id="q" * 32, num=2, symbol="WXYZ")
    store = Store(tmp_path, "live")
    rig = Rig(store, FakeIB(accounts=ME, port=4001), plans=[], port=4001, venue=live.Live(ME, store.confirmed))
    a = app.App(rig.store, rig.t, rig.gw)
    con = {"ABCD": 77, "WXYZ": 78}
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: then(con[p["symbol"]], "STK", 0.01, ""))
    monkeypatch.setattr(rig.gw, "watch", lambda s, *_: rig.gw.watching.setdefault(s, [1, 2, 3]) and None)
    monkeypatch.setattr(rig.gw, "unwatch", lambda s: rig.gw.watching.pop(s, None))

    def confirm(pid):
        p = next(p for p in store.plans() if p["plan_id"] == pid)
        store.conn.execute("INSERT OR REPLACE INTO confirmed (plan_id, mark, at) VALUES (?,?,0)", (pid, mark(p)))

    def turn():
        a.next_plans = a.next_minds = 0
        a.once(0)

    return conn, rig, a, turn, put, confirm


def test_only_confirmed_plans_and_leaves_when_all_done(world):
    conn, rig, a, turn, _, confirm = world
    confirm("p" * 32)
    turn()
    assert list(rig.t.runners) == ["p" * 32] == rig.t.minds and not a.quit
    confirm("q" * 32)  # 跑着的时候再确认一条，同一个程序接着管
    turn()
    assert set(rig.t.runners) == {"p" * 32, "q" * 32} == set(rig.t.minds)
    for f in rig.t.feeds.values():
        f.kind = 1
    rig.go()
    turn()
    assert {x.con for x in rig.live("entry")} == {77, 78} and not a.quit
    for pid in rig.t.runners:
        rig.t.command(pid, "flat")
    rig.wait(20, 102.0)
    turn()
    assert all(r.state == "已结束" for r in rig.t.runners.values()) and not a.quit
    rig.ib.now += app.LINGER + 1
    turn()
    assert a.quit


def test_editing_after_confirm_needs_a_new_confirm(world):
    conn, rig, a, turn, put, confirm = world
    confirm("p" * 32)
    turn()
    put(conn, shares=3300)
    turn()
    assert not rig.t.runners and not rig.t.minds
    rig.go()
    turn()
    assert PLACE not in rig.ib.wire
    confirm("p" * 32)
    turn()
    assert rig.t.minds == ["p" * 32]


def test_stopping_cancels_confirmations(world):
    conn, rig, a, turn, _, confirm = world
    confirm("p" * 32)
    turn()
    rig.store.conn.execute("INSERT INTO commands (at, plan_id, action) VALUES (?, '', 'quit')", (rig.ib.now,))
    turn()
    assert a.quit and rig.store.confirmed() == {}


def test_restart_after_a_crash_keeps_managing(world):
    conn, rig, a, turn, _, confirm = world
    confirm("p" * 32)
    turn()
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    rig.wait(10, 100.4)
    held = rig.ib.pos
    b = Rig(Store(rig.store.dir, "live"), rig.ib, plans=[], port=4001, venue=rig.t.venue)
    b.ts, b.ib.now = rig.ts, float(rig.ts)
    b.wait(10, 100.4)
    assert held and b.r.net == held and b.covered() == held


def test_low_margin_and_fast_market_do_not_stop_live(tmp_path):
    """用户 2026-12-29 定：实盘不管保证金余量和急涨急跌。同样的行情，模拟盘会停（test_run.py）。"""
    rig = live_rig(tmp_path)
    rig.wait(900, 102.0)
    rig.t.account["ExcessLiquidity"] = 100
    rig.bar(98.5, high=102.6, v=90000)
    held = rig.ib.pos
    rig.settle()
    assert held and rig.ib.pos == held and not rig.r.holds and rig.covered() == held
    fresh = live_rig(tmp_path / "b", go=False)
    fresh.t.account["ExcessLiquidity"] = 100
    fresh.go()
    assert fresh.r.running and fresh.live("entry")


def test_ports_never_overlap():
    assert not live.PORTS & guard.PAPER_PORTS and live.CLIENT_ID != guard.CLIENT_ID
