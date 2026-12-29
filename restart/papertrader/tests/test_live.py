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
from papertrader.store import CODE, Store
from papertrader.trader import DELAYED, Trader

ME = "U00000000"
P = plan(shares=30)


def live_rig(folder, p=P, seen=None, account=ME, ib=None, port=4001, go=True):
    seen = seen or p
    folder.mkdir(exist_ok=True)
    rig = Rig(Store(folder, "live"), ib or FakeIB(accounts=ME, port=4001), plans=[p], port=port, venue=live.Live(account, seen["plan_id"], mark(seen)))
    if go:
        rig.go()
    return rig


def test_runs_a_whole_plan(tmp_path):
    rig = live_rig(tmp_path)
    assert len(rig.live("entry")) == 6 and all(x.account == ME for x in rig.ib.book.values())
    rig.wait(20, 100.4)
    assert 0 < rig.ib.pos <= 30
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


def too_many_shares(tmp_path):
    silent(live_rig(tmp_path, plan(shares=33), ib=FakeIB(accounts=ME, port=4001)), "30 股")


def other_strategy(tmp_path):
    silent(live_rig(tmp_path, plan(shares=30, strategy="2")), "区间")


def edited_after_confirm(tmp_path):
    silent(live_rig(tmp_path, plan(shares=30, high=104.5), seen=P), "没有经你确认")


def not_enough_cash(tmp_path):
    ib = FakeIB(accounts=ME, port=4001)
    ib.cash = 30 * 104 - 1  # 净值有 10 万，美元现金不够
    silent(live_rig(tmp_path, ib=ib), "现金不够")


def delayed_quotes(tmp_path):
    rig = live_rig(tmp_path, go=False)
    rig.t.feeds["ABCD"].kind = DELAYED
    rig.go()
    silent(rig, "不是实时")


def holding_already(tmp_path):
    ib = FakeIB(accounts=ME, port=4001)
    ib.pos = 5
    silent(live_rig(tmp_path, ib=ib), "没清零")


ONE_OFF = [wrong_account, paper_account, paper_port, two_accounts, too_many_shares, other_strategy, edited_after_confirm, not_enough_cash, delayed_quotes, holding_already]


@pytest.mark.parametrize("case", ONE_OFF, ids=lambda f: f.__name__)
def test_one_thing_wrong_sends_nothing(tmp_path, case):
    case(tmp_path)


# ---------- 出口自己也查一遍，不靠前面的流程 ----------
def exit_shares(rig):
    rig.r.plan["shares"] = 33
    object.__setattr__(rig.t.venue, "mark", mark(rig.r.plan))
    return try_live(rig, some(rig))


def exit_single_order(rig):
    """平仓单也不能超过 30：账上有 40 股时，31 股的平仓单发不出。"""
    rig.r.pos["main"] = 40
    return try_live(rig, rig.t.new(rig.r, "close", "main", -1, 31, 100.0))


def exit_strategy(rig):
    rig.r.plan["strategy"] = "2"
    object.__setattr__(rig.t.venue, "mark", mark(rig.r.plan))
    return try_live(rig, some(rig))


def exit_edited(rig):
    rig.r.plan["low"] = 99.0
    return try_live(rig, some(rig))


def exit_two_running(rig):
    b = rig.t.add(plan(plan_id="q" * 32, symbol="WXYZ", shares=30), 78, "STK", 0.01)
    b.state = "运行"
    return try_live(rig, some(rig))


def exit_delayed(rig):
    rig.t.feeds["ABCD"].kind = DELAYED
    return try_live(rig, some(rig))


def exit_stale(rig):
    rig.ib.now += 20
    return try_live(rig, some(rig))


def exit_cash(rig):
    rig.r.cash = 2000.0
    return try_live(rig, some(rig))


def exit_cash_negative(rig):
    rig.t.account["CashBalance"] = -1.0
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


EXIT = {exit_shares: "30 股", exit_single_order: "超过上限", exit_strategy: "区间", exit_edited: "没有经你确认", exit_two_running: "只跑一条", exit_delayed: "不是实时",
        exit_stale: "没动静", exit_cash: "现金", exit_cash_negative: "现金", exit_account: "不是你设的", exit_port: "端口", exit_client: "编号"}  # fmt: skip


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


def drop_shares(m):
    m.setattr(live, "MOST", 10**6)


def drop_single(m):
    m.setattr(live.Live, "max_qty", {"STK": 10**6})


def drop_strategy(m):
    m.setattr(live.Live, "plan_error", lambda self, p: "" if p["shares"] <= 30 else "实盘每条最多 30 股")


def drop_seen(m):
    m.setattr(live.Live, "wants", lambda self, p: True)


def drop_entry(m):
    m.setattr(live.Live, "entry_error", no)


def drop_quotes(m):
    m.setattr(live.Live, "kinds", frozenset({1, 3}))


def drop_feed(m):
    m.setattr(Trader, "feed_error", no)


def drop_cash(m):
    m.setattr(Trader, "cash", lambda self: 10.0**9)


def drop_room(m):
    m.setattr(Trader, "room_error", no)


def drop_identity(m):
    m.setattr(guard.GuardedClient, "identity_error", no)


REMOVED = [
    (drop_account, wrong_account), (drop_mine, wrong_account), (drop_mine, exit_account), (drop_kind, paper_account), (drop_ports, paper_port), (drop_wire_port, exit_port),
    (drop_shares, too_many_shares), (drop_shares, exit_shares), (drop_single, exit_single_order), (drop_strategy, other_strategy), (drop_strategy, exit_strategy),
    (drop_seen, edited_after_confirm), (drop_seen, exit_edited), (drop_entry, exit_two_running), (drop_entry, exit_shares), (drop_quotes, delayed_quotes), (drop_quotes, exit_delayed),
    (drop_feed, exit_stale), (drop_cash, not_enough_cash), (drop_cash, exit_cash_negative), (drop_room, exit_cash), (drop_identity, exit_client),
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


# ---------- 行情断了、变成延迟 ----------
@pytest.mark.parametrize("how", ["delayed", "stale"])
def test_quotes_lost_stops_new_entries_and_keeps_stops(tmp_path, how):
    rig = live_rig(tmp_path)
    rig.wait(10, 100.4)
    held = rig.ib.pos
    assert held > 0
    if how == "delayed":
        rig.gw.watch("ABCD", 77, "STK")
        rig.gw.marketDataType(rig.gw.watching["ABCD"][0], DELAYED)
        rig.wait(10, 100.6)
    else:
        rig.ib.now += 20
        rig.settle()
    assert not rig.live("entry") and rig.covered() == rig.ib.pos == held
    assert "行情" in rig.r.holds["feed"]


def test_delayed_ticks_are_ignored(tmp_path):
    rig = live_rig(tmp_path)
    rig.gw.watch("ABCD", 77, "STK")
    rid, f = rig.gw.watching["ABCD"][0], rig.t.feeds["ABCD"]
    f.bid = f.ask = 1.0
    for kind in (66, 67, 68):
        rig.gw.tickPrice(rid, kind, 55.0, None)
    rig.gw.pump(0)
    assert (f.bid, f.ask, f.price) == (1.0, 1.0, 0.0)


def test_only_dollars_count_as_cash(tmp_path):
    rig = live_rig(tmp_path)
    rig.gw.accountSummary(2, "x", "CashBalance", "999999", "HKD")
    rig.gw.pump(0)
    assert rig.t.cash() == 5000


# ---------- 两边分开 ----------
def test_books_and_numbers_are_separate(tmp_path):
    a, b = Rig(Store(tmp_path)), live_rig(tmp_path)
    a.go()
    assert a.t.venue.client_id != b.t.venue.client_id
    assert {"paper.db", "live.db"} <= {p.name for p in (tmp_path / "auto_trade").iterdir()}
    again = Trader(Store(tmp_path, "live"), venue=b.t.venue)
    again.store.load(again)
    assert again.runners["p" * 32].plan["shares"] == 30 and a.r.plan["shares"] == 300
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
    """四样都齐；真去连网就算失败。"""
    monkeypatch.setattr(Gateway, "connect", lambda *a: (_ for _ in ()).throw(ConnectionAbortedError("到了连网这一步")))
    monkeypatch.setattr(switch, "LIVE_OPEN", True)
    monkeypatch.setattr(live, "TESTED", tmp_path / "ok.json")
    (tmp_path / "ok.json").write_text(json.dumps({"code": CODE}))
    switch.write_account(tmp_path, ME)
    init_db(tmp_path / "engine.db")
    return tmp_path


def start(folder, port="4001", what="p" * 32 + ":x"):
    code = app.main(["--data-dir", str(folder), "--port", port, "--live", what])
    return code, json.loads((folder / "auto_trade/live_status.json").read_text())["error"]


def test_starts_when_everything_is_ready(ready):
    with pytest.raises(ConnectionAbortedError):
        start(ready)


@pytest.mark.parametrize("miss,why", [("open", "还没开放"), ("port", "不是实盘端口"), ("tested", "自检"), ("old", "自检"), ("account", "账号")])
def test_will_not_start_when_one_is_missing(ready, monkeypatch, miss, why):
    if miss == "open":
        monkeypatch.setattr(switch, "LIVE_OPEN", False)
    elif miss == "tested":
        (ready / "ok.json").unlink()
    elif miss == "old":
        (ready / "ok.json").write_text(json.dumps({"code": "old"}))
    elif miss == "account":
        (ready / "auto_trade/live_account").unlink()
    code, error = start(ready, "4002" if miss == "port" else "4001")
    assert code == 2 and why in error


def test_second_live_copy_will_not_start(ready):
    with open(ready / "auto_trade/live.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert app.main(["--data-dir", str(ready), "--port", "4001", "--live", "a:b"]) == 3


def test_unfinished_plan_blocks_another(ready):
    rig = live_rig(ready)
    rig.t.store.save(rig.t)
    code, error = start(ready, what="q" * 32 + ":x")
    assert code == 6 and "还没做完" in error


def test_account_file_is_private_and_never_shown(ready):
    path = ready / "auto_trade/live_account"
    assert path.stat().st_mode & 0o777 == 0o600
    assert ME not in repr(live.Live(ME, "a", "b"))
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


# ---------- 主循环：只做那一条，做完自己走 ----------
@pytest.fixture
def world(tmp_path, monkeypatch):
    from test_app import put

    conn = init_db(tmp_path / "engine.db")
    put(conn, shares=30)
    put(conn, shares=30, plan_id="q" * 32, num=2)
    seen = next(p for p in Store(tmp_path, "live").plans() if p["plan_id"] == "p" * 32)
    rig = Rig(Store(tmp_path, "live"), FakeIB(accounts=ME, port=4001), plans=[], port=4001, venue=live.Live(ME, seen["plan_id"], mark(seen)))
    a = app.App(rig.store, rig.t, rig.gw)
    monkeypatch.setattr(rig.gw, "resolve", lambda p, then: then(77, "STK", 0.01, ""))
    monkeypatch.setattr(rig.gw, "watch", lambda s, *_: rig.gw.watching.setdefault(s, [1, 2, 3]) and None)
    monkeypatch.setattr(rig.gw, "unwatch", lambda s: rig.gw.watching.pop(s, None))

    def turn(n=1):
        for _ in range(n):
            a.next_plans = 0
            a.once(0)

    return conn, rig, a, turn, put


def test_only_the_confirmed_plan_and_leaves_when_done(world):
    conn, rig, a, turn, _ = world
    turn()
    assert list(rig.t.runners) == ["p" * 32] and not a.quit
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    turn()
    assert rig.live("entry") and not a.quit
    rig.t.command("p" * 32, "flat")
    rig.wait(20, 102.0)
    turn()
    assert rig.r.state == "已结束" and not a.quit
    rig.ib.now += app.LINGER + 1
    turn()
    assert a.quit


def test_editing_after_start_needs_a_new_start(world):
    conn, rig, a, turn, put = world
    turn()
    put(conn, shares=30, high=104.5)
    turn()
    assert a.quit and "重新启动" in rig.t.error and PLACE not in rig.ib.wire


def test_restart_after_a_crash_keeps_managing(world):
    conn, rig, a, turn, _ = world
    turn()
    rig.t.feeds["ABCD"].kind = 1
    rig.go()
    rig.wait(10, 100.4)
    held = rig.ib.pos
    b = Rig(Store(rig.store.dir, "live"), rig.ib, plans=[], port=4001, venue=rig.t.venue)
    b.ts, b.ib.now = rig.ts, float(rig.ts)
    b.wait(10, 100.4)
    assert held and b.r.net == held and b.covered() == held


def test_ports_never_overlap():
    assert not live.PORTS & guard.PAPER_PORTS and live.CLIENT_ID != guard.CLIENT_ID
    assert switch.LIVE_OPEN is False, "ADR-0042 用户还没确认"
