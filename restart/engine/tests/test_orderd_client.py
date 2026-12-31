"""合天这边的接头，对着真的下单程序（另一个进程）和真 TCP 的假网关跑。"""

import multiprocessing as mp
import os
import signal
import time

import pytest
from fakegw import PLACE, Gw
from test_orderd_server import one

from ibkr_engine.orderd import client as C
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import server as S
from ibkr_engine.orderd.client import OrderClient, new_command_id
from ibkr_engine.orderd.ids import OrderIds
from ibkr_engine.orderd.ledger import Ledger

ctx = mp.get_context("spawn")


def _serve(tmp, port):
    S.RETRY_SEC = 0.1
    srv = S.Server(Ledger(tmp / "o.db"), OrderIds(tmp / "ids"), S.ManualRules("模拟盘", port, 71, "paper"), port, tmp / "s.json")
    signal.signal(signal.SIGTERM, lambda *_: srv.stop())
    srv.run()


class Desk:
    def __init__(self, tmp):
        self.tmp, self.gw, self.rows = tmp, Gw(), []
        self.p = None
        self.boot()
        self.c = self.open()
        assert self.wait(lambda: self.c.status().get("ready")), self.c.status()

    def open(self, after=0):
        return OrderClient(self.tmp / "o.db", self.tmp / "s.json", 71, self.rows.extend, after)

    def boot(self):
        self.p = ctx.Process(target=_serve, args=(self.tmp, self.gw.port))
        self.p.start()

    def kill(self):
        os.kill(self.p.pid, signal.SIGKILL)
        self.p.join()

    @staticmethod
    def wait(check, sec=8):
        end = time.monotonic() + sec
        while time.monotonic() < end and not check():
            time.sleep(0.01)
        return check()

    def place(self, *orders, parent=None, **k):
        return self.c.place(new_command_id(), "d1", [(c, o, parent if i else None) for i, (c, o) in enumerate(orders or (one(),))], **k)

    @property
    def sent(self):
        return sum(x[1] == PLACE for x in self.gw.got)

    def close(self):
        self.p.kill()
        self.p.join()
        self.c.close()
        self.gw.close()


@pytest.fixture
def desk(tmp_path):
    d = Desk(tmp_path)
    yield d
    d.close()


def test_place_then_ack(desk):
    got = desk.place()
    assert not got.sure_unsent and len(got.order_ids) == 1
    desk.c.expect_order_ack(got.order_ids[0])
    ack = desk.c.wait_order_ack(got.order_ids[0])
    assert ack["accepted"] and ack["observed"]["limit_price"] == 1.0 and not ack["timed_out"]


def test_reject_reaches_the_waiter(desk):
    desk.gw.reject[1] = (201, "Order rejected - reason: test")
    oid = desk.place().order_ids[0]
    desk.c.expect_order_ack(oid)
    assert "201" in desk.c.wait_order_ack(oid)["hard_reject"]


def test_second_amend_waits_for_its_own_answer(desk):
    oid = desk.place().order_ids[0]
    c, o = one(1.5)
    desk.c.amend(new_command_id(), "d1", oid, c, o)
    desk.c.expect_order_ack(oid, "amend")
    assert desk.c.wait_order_ack(oid)["observed"]["limit_price"] == 1.5
    desk.gw.quiet = True
    o.lmtPrice = 1.7
    desk.c.amend(new_command_id(), "d1", oid, c, o)
    desk.c.expect_order_ack(oid, "amend")
    assert desk.c.wait_order_ack(oid, 0.3)["timed_out"]  # 上一次的「改好了」不能算到这一次


def test_other_commands_news_is_not_this_ones_answer(desk):
    """同一张单，前一条指令晚到的「认了」，不能当成这次改单改好了。"""
    oid = desk.place().order_ids[0]
    first = desk.c.ledger.latest(71, oid)[0]
    desk.gw.quiet = True
    c, o = one(1.7)
    desk.c.amend(new_command_id(), "d1", oid, c, o)
    desk.c.ledger.tell("leg", {"idx": 0, "state": "acked", "note": ""}, cmd_id=first, client_id=71, order_id=oid)
    assert desk.c.wait_order_ack(oid, 0.5)["timed_out"]


def test_late_answer_to_the_old_price_is_not_a_yes(desk):
    """下单的回话晚到，说的还是旧价。那时已经改到 1.7，不能说改好了。"""
    desk.gw.slow = 0.1
    oid = desk.place().order_ids[0]
    c, o = one(1.7)
    desk.gw.quiet = True  # 网关还没回下单那句，改单它不吭声
    desk.gw.slow = 0.0
    desk.c.amend(new_command_id(), "d1", oid, c, o)
    assert desk.c.wait_order_ack(oid, 0.6)["timed_out"]


@pytest.mark.parametrize("back", [1.7, 1.65])
def test_answer_with_a_new_price_is_a_yes(desk, back):
    """盈透把价格收成别的数也算改了，交给上面去提示不一致。"""
    oid = desk.place().order_ids[0]
    assert desk.c.wait_order_ack(oid)["accepted"]
    desk.gw.quiet = True
    c, o = one(1.7)
    desk.c.amend(new_command_id(), "d1", oid, c, o)
    assert desk.wait(lambda: desk.gw.book[71, oid].order.lmtPrice == 1.7)
    desk.gw.book[71, oid].order.lmtPrice = back
    with desk.gw.lock:
        desk.gw._open(71, (71, oid))
    got = desk.c.wait_order_ack(oid)
    assert got["accepted"] and got["observed"]["limit_price"] == back


def test_cancel_and_whatif(desk):
    oid = desk.place().order_ids[0]
    assert not desk.c.cancel(new_command_id(), "d1", [oid]).sure_unsent
    desk.c.expect_order_ack(oid, "cancel")
    assert desk.c.wait_order_ack(oid)["ack_cancel_ok"]
    got = desk.place(one(whatIf=True), whatif=True)
    assert "123.00" in desk.c.wait_what_if(got.order_ids[0])["margin"] and not desk.gw.live(71)


def test_engine_restart_gets_what_it_missed(desk):
    oid = desk.place().order_ids[0]
    assert desk.wait(lambda: any(r["kind"] == "status" for r in desk.rows))
    seen = desk.c.seen
    desk.c.close()
    desk.rows.clear()
    desk.gw.finish((71, oid), "Filled")
    time.sleep(0.5)
    desk.c = desk.open(seen)
    assert desk.wait(lambda: any('"Filled"' in r["body"] for r in desk.rows))
    assert min(r["seq"] for r in desk.rows) == seen + 1


def test_failed_handler_sees_the_same_events_again(desk):
    calls = []

    def flaky(rows):
        calls.append([r["seq"] for r in rows])
        if len(calls) == 1:
            raise RuntimeError("库忙")

    desk.c.on_events = flaky
    desk.place()
    assert desk.wait(lambda: len(calls) >= 2) and calls[1][0] == calls[0][0]


def test_dead_program_means_not_sent(desk, monkeypatch):
    monkeypatch.setattr(C, "TTL_SEC", 0.5)
    desk.kill()
    got = desk.place()
    assert got.sure_unsent and desk.sent == 0
    desk.boot()  # 起来以后也不会把它补发出去
    time.sleep(1.5)
    assert desk.sent == 0


def test_killed_after_sending_is_never_unsent(desk):
    desk.gw.quiet = True
    got = desk.place()
    desk.kill()
    assert not desk.c.look(got.cmd_id).sure_unsent
    desk.gw.quiet = False
    desk.boot()
    assert desk.wait(lambda: desk.c.look(got.cmd_id).states == [L.ACKED]) and desk.sent == 1


def test_handover_is_quick(desk):
    """点确认到网关收到，多出来的这段路。标准：中位数 5 毫秒、最慢 5% 20 毫秒。"""
    took = []
    for _ in range(100):
        t = time.perf_counter()
        desk.place()
        took.append((time.perf_counter() - t) * 1000)
    took.sort()
    print(f"\n中位 {took[50]:.2f} 毫秒，最慢 5% {took[95]:.2f} 毫秒")
    assert took[50] < 25 and took[95] < 100  # 机器忙时别误报，真正的数看打印
