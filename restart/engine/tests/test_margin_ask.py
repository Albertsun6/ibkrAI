"""开始前问保证金够不够：真的下单程序、真的 TCP 假网关。金额、账户、价格全是编的。"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fakegw import PLACE, Gw
from ibapi.contract import Contract
from test_orderd_server import group, one

from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import server as S
from ibkr_engine.orderd.ask import account_tag, ask, stock
from ibkr_engine.orderd.client import read_status
from ibkr_engine.orderd.ids import OrderIds
from ibkr_engine.orderd.place import Place

ZH = "指令被拒绝 - 原因:我们无法接受您的定单。您的可用资金不足。可用的净值 [10000.00 USD] 不足初始保证金 [10500.00 USD]"
EN = "Order rejected - reason:YOUR ORDER IS NOT ACCEPTED. PREVIOUS DAY EQUITY WITH LOAN VALUE [10000.00 USD] MUST EXCEED THE INITIAL MARGIN [10500.00 USD]"
NO_SHORT = "Order rejected - reason:Short sale not allowed in this account"


class Desk:
    """在跑的下单程序。"""

    def __init__(self, tmp, accounts="DU0000000", kind="paper"):
        self.gw = Gw(accounts)
        self.place = Place.of(tmp, self.gw.port, 71, kind)
        self.srv = None
        self.boot()

    def boot(self):
        self.srv = S.Server(L.Ledger(self.place.ledger), OrderIds(self.place.ids), S.ManualRules("模拟盘", self.gw.port, 71, self.place.kind), self.gw.port, self.place.status)
        self.thread = threading.Thread(target=self.srv.run, daemon=True)
        self.thread.start()
        end = time.monotonic() + 6
        while not (self.srv.ready and read_status(self.place.status)["ready"]) and time.monotonic() < end:  # 提问看的是状态文件，它比 ready 晚写一步
            time.sleep(0.02)
        assert self.srv.ready and read_status(self.place.status)["ready"], self.srv.why

    def off(self):
        self.srv.stop()
        self.thread.join(5)

    def ask(self, shares=300, wait=1.5, who=("DU0000000",)):
        return ask(self.place, stock("ABCD", 77), shares, 100.0, 104.0, accounts=list(who), wait=wait)


@pytest.fixture
def desk(tmp_path):
    d = Desk(tmp_path)
    yield d
    d.off()
    d.gw.close()


def sides(buy, sell):
    return lambda r: buy if r.order.action == "BUY" else sell


OK = {"need": 9000.0, "have": 10000.0}
SHORT = {"need": 10500.0, "have": 10000.0, "error": (201, ZH)}


def nothing_sent(gw):
    """盈透那头没有真单：收到的全是试算，一张都没挂上。"""
    return not gw.book and all(r.order.whatIf for r in gw.asked) and len(gw.asked) == sum(x[1] == PLACE for x in gw.got)


# ---------- 够不够 ----------
def test_both_sides_asked_with_the_whole_size(desk):
    desk.gw.trial = lambda r: OK
    got = desk.ask()
    assert (got.state, got.text) == ("ok", "")
    assert sorted((r.order.action, int(r.order.totalQuantity), r.order.lmtPrice) for r in desk.gw.asked) == [("BUY", 300, 100.0), ("SELL", 300, 104.0)]
    assert nothing_sent(desk.gw)


@pytest.mark.parametrize("text", [ZH, EN])
@pytest.mark.parametrize("error_first", [False, True])
def test_numbers_decide_whatever_comes_first(desk, text, error_first):
    desk.gw.trial = lambda r: {**SHORT, "error": (201, text), "error_first": error_first}
    got = desk.ask()
    assert (got.state, got.text) == ("short", "保证金不够，差 500 美元（要 10,500，有 10,000）")
    assert nothing_sent(desk.gw)


@pytest.mark.parametrize("bad", ["BUY", "SELL"])
def test_one_side_short_is_short(desk, bad):
    desk.gw.trial = lambda r: SHORT if r.order.action == bad else OK
    assert desk.ask().state == "short"


@pytest.mark.parametrize(("need", "state"), [(10000.0, "ok"), (10000.01, "short"), (9999.99, "ok")])
def test_equal_is_enough_and_one_cent_over_is_not(desk, need, state):
    desk.gw.trial = lambda r: {"need": need, "have": 10000.0}
    got = desk.ask()
    assert got.state == state and (state == "ok" or "差 0.01 美元" in got.text)


@pytest.mark.parametrize(
    "bad",
    [
        None, {"need": 9000.0}, {"have": 10000.0}, {"need": 1.7976931348623157e308, "have": 10000.0}, {"need": 9000.0, "have": float("inf")},
        {"need": float("nan"), "have": 10000.0}, {"need": 0.0, "have": 10000.0}, {"error": (201, NO_SHORT)},
    ],
)  # fmt: skip
def test_missing_or_odd_numbers_are_not_an_answer(desk, bad):
    """一边答全了、另一边缺数，也算没问到。"""
    desk.gw.trial = sides(OK, bad)
    got = desk.ask()
    assert got.state == "unknown" and "没问到盈透" in got.text and nothing_sent(desk.gw)


def test_a_refusal_that_is_not_about_money_only_reminds(desk):
    desk.gw.trial = sides(OK, {**OK, "error": (201, NO_SHORT)})
    got = desk.ask()
    assert got.state == "ok" and [name for name, _ in got.refused] == ["卖"] and "Short sale" in got.refused[0][1]


def test_other_currency_is_named(desk):
    desk.gw.trial = lambda r: {"need": 10500.0, "have": 10000.0, "unit": "HKD"}
    assert desk.ask().text == "保证金不够，差 500 HKD（要 10,500，有 10,000）"


# ---------- 问不到 ----------
def test_desk_not_running_or_other_account(desk):
    desk.gw.trial = lambda r: OK
    assert desk.ask(who=["DU00000000"]).state == "unknown" and not desk.gw.asked  # 登录的不是同一个账户
    assert ask(Place.of(desk.place.folder.parent, desk.gw.port, 71, "live"), stock("ABCD", 77), 300, 100.0, 104.0, accounts=[], wait=1).state == "unknown"
    desk.off()
    t0 = time.monotonic()
    assert desk.ask().state == "unknown" and time.monotonic() - t0 < 1  # 没开就不干等
    assert not desk.gw.asked


def test_cut_off_while_waiting(desk):
    desk.gw.trial = lambda r: None
    threading.Timer(0.4, desk.gw.kick).start()
    t0 = time.monotonic()
    assert desk.ask(wait=8).state == "unknown" and time.monotonic() - t0 < 4


def test_an_old_answer_is_not_taken_for_a_new_one(desk):
    """上一次没等到的，晚到了也不算到这一次头上。"""
    late = []
    desk.gw.trial = lambda r: late.append(r)
    assert desk.ask(wait=0.8).state == "unknown"
    desk.gw.trial = lambda r: [desk.gw._answer(71, x, OK) for x in late] and None
    assert desk.ask(wait=0.8).state == "unknown"


def test_not_taken_in_time_is_called_off(desk):
    """没人领的指令要作废，过后也不会再发。"""
    desk.srv.leaving, desk.srv.waiting = False, {}
    held = threading.Event()
    desk.srv._work, work = held.wait, desk.srv._work
    assert desk.ask(wait=0.6).state == "unknown"
    desk.srv._work = work
    held.set()
    time.sleep(1.2)
    assert not desk.gw.asked


# ---------- 说是试算就得真是试算 ----------
@pytest.mark.parametrize("flag", [False, None, 0, 1, "true"])
def test_a_trial_without_the_flag_is_never_sent(desk, flag):
    led = L.Ledger(desk.place.ledger)
    led.put("w", "d", "whatif", group(one(), one(whatIf=flag)) if flag is False else group(one(whatIf=flag)), 5)
    end = time.monotonic() + 3
    while led.command("w")["state"] != L.DONE and time.monotonic() < end:
        time.sleep(0.02)
    assert led.surely_not_sent("w") and "试算" in led.command("w")["note"] and not desk.gw.got
    led.close()


def test_a_trial_group_with_one_real_order_sends_none(desk):
    led = L.Ledger(desk.place.ledger)
    led.put("w", "d", "whatif", group(one(whatIf=True), one()), 5)
    led.put("p", "d", "place", group(one(), one(whatIf=True)), 5)
    end = time.monotonic() + 3
    while any(led.command(c)["state"] != L.DONE for c in "wp") and time.monotonic() < end:
        time.sleep(0.02)
    assert led.surely_not_sent("w") and led.surely_not_sent("p") and not desk.gw.got
    led.close()


def test_the_exit_checks_the_flag_again(desk):
    """领指令那道拆掉，出口照样拦。改单也不能带着试算标记。"""
    rules = desk.srv.rules
    for trial, flag in ((True, False), (False, True), (True, 1), (False, None)):
        rules.now, rules.trial = 5, trial
        c, o = one(whatIf=flag)
        with pytest.raises(S.wire.NotSent, match="试算"):
            desk.srv.client.place(5, c, o)
    rules.now, rules.trial = 0, False
    assert not desk.gw.got


def test_account_is_not_written_in_the_ledger(desk):
    desk.gw.trial = lambda r: OK
    desk.ask()
    led = L.Ledger(desk.place.ledger)
    assert all("DU0000000" not in r["body"] for r in led.db.execute("SELECT body FROM commands"))
    assert account_tag(["du0000000"]) == account_tag(["DU0000000 "])
    led.close()


def test_a_future_goes_out_with_its_own_month(desk):
    desk.gw.trial = lambda r: OK
    c = Contract()
    c.symbol, c.secType, c.exchange, c.currency, c.lastTradeDateOrContractMonth = "MNQ", "FUT", "CME", "USD", "202609"
    assert ask(desk.place, c, 3, 20000.1, 20100.1, tick=0.25, accounts=[], wait=2).state == "ok"
    assert {(r.contract.secType, r.contract.lastTradeDateOrContractMonth, r.order.lmtPrice) for r in desk.gw.asked} == {("FUT", "202609", 20000.0), ("FUT", "202609", 20100.0)}


# ---------- 自动交易程序那一头 ----------
@pytest.mark.parametrize(("say", "state"), [(OK, "ok"), (SHORT, "short"), (None, "unknown")])
def test_the_auto_trade_program_asks_through_the_same_desk(desk, monkeypatch, say, state):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "papertrader/src"))
    from papertrader import afford

    monkeypatch.setattr(afford, "ask", lambda *a, **k: ask(*a, **k, wait=1.5))
    desk.gw.trial = lambda r: say
    plan = {"symbol": "ABCD", "contract": "", "shares": 300, "low": 100.0, "high": 104.0}
    got = afford.asker(desk.place)(type("R", (), {"plan": plan, "con_id": 77, "sec_type": "STK", "tick": 0.01}), ["DU0000000"])
    assert got.state == state and {(r.contract.conId, r.contract.secType) for r in desk.gw.asked} == {(77, "STK")}
    assert nothing_sent(desk.gw)


# ---------- 回话认得准不准 ----------
def test_someone_elses_answer_is_not_ours(desk):
    """别的程序在问，单号碰巧一样，数字很好看：不是回给我们的。"""

    def other(r):
        r.order.clientId = 72
        with desk.gw.lock:
            desk.gw.conns[72] = desk.gw.conns[71]
        desk.gw._answer(72, r, OK)

    desk.gw.trial = other
    assert desk.ask().state == "unknown" and len(desk.gw.asked) == 2


def test_numbers_from_before_the_line_dropped_do_not_count(desk):
    """断了以后，队里还排着断线前的数字，不算。"""
    kept = []
    real = desk.srv._on_open
    desk.srv._on_open = lambda *a: kept.append(a)
    desk.gw.trial = lambda r: OK
    box = []
    t = threading.Thread(target=lambda: box.append(desk.ask(wait=3)))
    t.start()
    end = time.monotonic() + 2
    while len(kept) < 2 and time.monotonic() < end:
        time.sleep(0.02)
    assert len(kept) == 2
    desk.srv._on_open = real
    desk.srv.box.put(("closed",))
    for a in kept:
        desk.srv.box.put(("open", *a))
    t.join(5)
    assert box[0].state == "unknown"


@pytest.mark.parametrize("first", [{"error": (201, ZH)}, {"need": 9000.0}])
@pytest.mark.parametrize(("then", "state"), [(OK, "ok"), ({"need": 10500.0, "have": 10000.0}, "short")])
def test_numbers_that_come_a_second_later_still_count(desk, first, then, state):
    """先拒绝、或先给半份，过一秒才给全：按给全的算。"""

    def say(r):
        threading.Timer(1.0, desk.gw._answer, (71, r, then)).start()
        return first

    desk.gw.trial = say
    assert desk.ask(wait=6).state == state and nothing_sent(desk.gw)


def test_numbers_across_a_break_at_their_end_are_not_put_together(desk):
    """买的答了，盈透那头断了又好，卖的才答：两个不能拼。"""

    def say(r):
        if r.order.action == "BUY":
            return OK
        desk.gw.error(71, -1, 1100, "Connectivity between IB and Trader Workstation has been lost.")
        desk.gw.error(71, -1, 1102, "Connectivity has been restored - data maintained.")
        return OK

    desk.gw.trial = say
    assert desk.ask(wait=2).state == "unknown"
    desk.gw.trial = lambda r: OK
    assert desk.ask().state == "ok"  # 好了以后重新问，照常
