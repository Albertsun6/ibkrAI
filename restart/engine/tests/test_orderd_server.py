"""下单程序主体，对着真 TCP 的假网关跑。每条都看两头：网关收到了几张，账上写了什么。"""

import multiprocessing as mp
import os
import signal
import time

import pytest
from fakegw import CANCEL, PLACE, Gw
from ibapi.client_utils import createPlaceOrderRequestProto
from ibapi.contract import Contract
from ibapi.order import Order
from ibapi.order_condition import PriceCondition
from ibapi.tag_value import TagValue

from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import server as S
from ibkr_engine.orderd.codec import pack, unpack
from ibkr_engine.orderd.ids import OrderIds
from ibkr_engine.orderd.ledger import Ledger

ctx = mp.get_context("spawn")


def one(price=1.0, qty=1, transmit: bool = True, ref="d1", **over):
    c, o = Contract(), Order()
    c.conId, c.symbol, c.secType, c.exchange, c.currency = 1, "ABCD", "STK", "SMART", "USD"
    o.action, o.orderType, o.totalQuantity, o.lmtPrice, o.transmit, o.orderRef = "BUY", "LMT", qty, price, transmit, ref
    vars(o).update(over)
    return c, o


def group(*orders, parent=None):
    return {"legs": [{"contract": pack(c), "order": pack(o), "parent": parent if i else None} for i, (c, o) in enumerate(orders)]}


def bracket():
    return group(one(transmit=False), one(2.0, transmit=False, action="SELL"), one(0.5, action="SELL"), parent=0)


class Rig:
    def __init__(self, tmp, gw, cid=71):
        self.tmp, self.gw, self.cid = tmp, gw, cid
        self.start()

    def start(self):
        self.led = Ledger(self.tmp / f"o{self.cid}.db")
        self.led.recover()
        self.srv = S.Server(self.led, OrderIds(self.tmp / "ids"), S.ManualRules("模拟盘", self.gw.port, self.cid, "paper"), self.gw.port, self.tmp / "s.json")
        self.n = 0
        return self

    def until(self, check, sec=5.0):
        end = time.monotonic() + sec
        while time.monotonic() < end and not check():
            self.srv.step(0.02)
        return check()

    def ready(self):
        assert self.until(lambda: self.srv.ready), self.srv.why
        return self

    def put(self, cmd, kind, body, ttl=10):
        self.led.put(cmd, "d1", kind, body, ttl)
        return self

    def done(self, cmd, sec=5.0):
        assert self.until(lambda: self.led.command(cmd)["state"] in (L.DONE, L.EXPIRED), sec), dict(self.led.command(cmd))
        return [x["state"] for x in self.led.legs(cmd)]

    def place(self, cmd="c1", body=None):
        return self.put(cmd, "place", body or group(one())).done(cmd)

    def oid(self, cmd="c1", idx=0):
        return self.led.legs(cmd)[idx]["order_id"]

    def close(self):
        self.srv._drop()
        self.srv.bell.close()
        self.led.close()


@pytest.fixture
def gw():
    g = Gw()
    yield g
    g.close()


@pytest.fixture
def rig(tmp_path, gw):
    r = Rig(tmp_path, gw).ready()
    yield r
    r.close()


def sent(gw, kind=PLACE):
    return [x for x in gw.got if x[1] == kind]


def test_codec_sends_the_same_bytes():
    c, o = one(orderType="LMT", algoStrategy="Adaptive", algoParams=[TagValue("adaptivePriority", "Normal")])
    cond = PriceCondition(0, 1, "SMART", True, 5.0)
    o.conditions.append(cond)
    back = unpack(pack(c)), unpack(pack(o))
    assert createPlaceOrderRequestProto(7, *back) == createPlaceOrderRequestProto(7, c, o)


def test_place_amend_cancel(rig, gw):
    assert rig.place() == [L.ACKED]
    oid = rig.oid()
    c, o = one(1.5, 2)
    for n, price in ((2, 1.5), (3, 1.6)):  # 连着改两次，两次都要发
        o.lmtPrice = price
        assert rig.put(f"c{n}", "amend", {"order_id": oid, "contract": pack(c), "order": pack(o)}).done(f"c{n}") == [L.ACKED]
    assert gw.book[71, oid].order.lmtPrice == 1.6 and len(sent(gw)) == 3
    assert rig.put("c4", "cancel", {"order_ids": [oid]}).done("c4") == [L.CANCELLED]
    assert rig.led.legs("c1")[0]["state"] == L.CANCELLED and not gw.live(71)


def test_bracket_is_linked_and_released(rig, gw):
    assert rig.place(body=bracket()) == [L.ACKED] * 3
    ids = [rig.oid(idx=i) for i in range(3)]
    assert ids == list(range(ids[0], ids[0] + 3)) and gw.live(71) == ids
    assert [gw.book[71, i].order.parentId for i in ids] == [0, ids[0], ids[0]]


def test_late_news_cannot_undo_a_fill(rig, gw):
    rig.place()
    key = (71, rig.oid())
    gw.finish(key, "Filled")
    assert rig.until(lambda: rig.led.legs("c1")[0]["state"] == L.FILLED)
    gw.status(71, key, "Submitted", 0)
    rig.until(lambda: False, 0.3)
    leg = rig.led.legs("c1")[0]
    assert (leg["state"], leg["filled"]) == (L.FILLED, 1)


def test_reject_reason_reaches_the_ledger(rig, gw):
    gw.reject[1] = (201, "Order rejected - reason: test")
    assert rig.place() == [L.REJECTED]
    assert "201" in rig.led.legs("c1")[0]["note"] and not rig.led.surely_not_sent("c1")
    assert any(e["kind"] == "error" and e["cmd_id"] == "c1" for e in rig.led.events_after(0))


def test_whatif_does_not_leave_an_order(rig, gw):
    c, o = one(whatIf=True)
    assert rig.put("w", "whatif", group((c, o))).done("w") == [L.ACKED]
    assert not gw.live(71) and any(e["kind"] == "whatif" and "123" in e["body"] for e in rig.led.events_after(0))


def test_silence_becomes_unsure_never_resent(rig, gw, monkeypatch):
    monkeypatch.setattr(S, "ANSWER_SEC", 0.3)
    gw.quiet = True
    assert rig.place() == [L.UNSURE]
    rig.until(lambda: False, 0.5)
    assert len(sent(gw)) == 1 and not rig.led.surely_not_sent("c1")


def test_drop_after_sending_is_found_again(rig, gw, monkeypatch):
    monkeypatch.setattr(S, "RETRY_SEC", 0.1)
    gw.cut_after = 1
    rig.put("c1", "place", group(one()))
    assert rig.until(lambda: rig.led.legs("c1") and rig.led.legs("c1")[0]["state"] == L.ACKED)  # 重连对账找到了
    assert len(sent(gw)) == 1


def test_half_bracket_is_cleared_not_released(rig, gw, monkeypatch):
    """第二张发之前断了：最后一张没放行，主单不能留着。"""
    monkeypatch.setattr(S, "RETRY_SEC", 0.1)
    real, calls = rig.srv._send, []

    def cut(*a, **k):
        calls.append(a)
        if len(calls) == 2:
            rig.srv.client.disconnect()
        return real(*a, **k)

    monkeypatch.setattr(rig.srv, "_send", cut)
    rig.put("c1", "place", bracket())
    assert rig.until(lambda: rig.led.legs("c1") and rig.led.legs("c1")[0]["state"] == L.CANCELLED)
    assert [x["state"] for x in rig.led.legs("c1")] == [L.CANCELLED, L.NOT_SENT]
    assert not gw.live(71) and len(sent(gw)) == 1 and len(sent(gw, CANCEL)) == 1
    assert any(e["kind"] == "half" for e in rig.led.events_after(0))


def test_two_legs_with_one_rejected_keeps_the_other(rig, gw):
    gw.reject[2] = (103, "Duplicate order id")
    pair = group(one(ocaGroup="g", action="SELL"), one(0.5, ocaGroup="g", action="SELL"))
    assert rig.place(body=pair) == [L.ACKED, L.REJECTED]
    rig.until(lambda: False, 0.2)
    assert len(gw.live(71)) == 1 and len(sent(gw)) == 2  # 不撤、不重发，账上看得出只成了一张


def test_offline_refuses_at_once(tmp_path, gw):
    gw.close()
    r = Rig(tmp_path, gw)
    assert r.place() == [] and r.led.surely_not_sent("c1")
    r.close()


def test_wrong_account_never_sends(tmp_path):
    g = Gw("U00000000")
    r = Rig(tmp_path, g)
    assert r.place() == [] and r.led.surely_not_sent("c1") and not sent(g)
    r.close(), g.close()


def test_same_number_of_another_client_is_not_mine(rig, gw, tmp_path):
    """自动交易的同号单成交、撤掉，手动这张不受影响。"""
    rig.place()
    oid = rig.oid()
    key = (75, oid)
    gw.book[key], gw.state[key] = gw.book[71, oid], "Submitted"
    gw.status(71, key, "Filled", 1)
    gw.status(71, key, "Cancelled", 0)
    rig.until(lambda: False, 0.3)
    assert rig.led.legs("c1")[0]["state"] == L.ACKED
    assert sum(e["kind"] == "look" and e["client_id"] == 75 for e in rig.led.events_after(0)) == 2


def test_new_numbers_go_above_what_others_used(rig, gw):
    rig.place()
    key = (75, 500)
    gw.book[key], gw.state[key] = gw.book[71, rig.oid()], "Submitted"
    gw._open(71, key)
    rig.until(lambda: rig.srv.seen == 500)
    rig.place("c2")
    assert rig.oid("c2") == 501


def test_taken_client_id_waits_and_gets_in(tmp_path, gw, monkeypatch):
    monkeypatch.setattr(S, "RETRY_SEC", 0.1)
    first = Rig(tmp_path / "a", gw).ready()
    second = Rig(tmp_path / "b", gw)
    assert second.until(lambda: "占着" in second.srv.why)
    first.close()
    second.ready().close()


def test_leaves_when_code_is_swapped(rig):
    rig.srv.current, rig.srv.looked_at = lambda: False, 0.0
    assert rig.until(lambda: rig.srv.leaving)
    rig.led.put("c9", "d1", "place", group(one()), 10)
    rig.until(lambda: False, 0.2)
    assert rig.led.command("c9")["state"] == L.WAITING


# ---------- 真进程，真的杀 ----------
def _serve(tmp, port, stop_at):
    """跑真的下单程序，到指定时刻把自己杀掉。"""
    led = Ledger(tmp / "o71.db")
    srv = S.Server(led, OrderIds(tmp / "ids"), S.ManualRules("模拟盘", port, 71, "paper"), port, tmp / "s.json")

    def die(*_a, **_k):
        os.kill(os.getpid(), signal.SIGKILL)

    n = [0]
    if stop_at == "claimed":
        srv._place = die
    elif stop_at == "written":  # 记了「正在发」，还没发
        srv.rules.place_error = die
    elif stop_at.startswith("sent"):  # 第几张发完，还没记「已发」
        real, at = led.leg, int(stop_at[4:])

        def leg(cmd, idx, state, *a, **k):
            if state == L.SENT:
                n[0] += 1
                if n[0] == at:
                    time.sleep(0.1)
                    die()
            return real(cmd, idx, state, *a, **k)

        led.leg = leg
    elif stop_at == "answered":  # 有回话，还没记
        srv._status_of = die
    srv.run()


@pytest.mark.parametrize(
    ("stop_at", "got", "alive", "states"),
    [
        ("claimed", 0, 0, []),
        ("written", 0, 0, [L.CANCELLED]),        # 没放行能证明，清一遍，网关说没有这张
        ("sent1", 1, 0, [L.CANCELLED]),
        ("sent2", 2, 0, [L.CANCELLED] * 2),
        ("sent3", 3, 3, [L.ACKED] * 3),          # 其实全发了，对账找回来
        ("answered", 3, 3, [L.ACKED] * 3),
    ],
)
def test_killed_midway(tmp_path, gw, stop_at, got, alive, states):
    led = Ledger(tmp_path / "o71.db")
    led.put("c1", "d1", "place", bracket(), 30)
    p = ctx.Process(target=_serve, args=(tmp_path, gw.port, stop_at))
    p.start()
    p.join(20)
    assert p.exitcode == -signal.SIGKILL
    assert led.command("c1")["state"] == L.TAKEN and not led.surely_not_sent("c1")
    end = time.monotonic() + 5
    while 71 in gw.conns and time.monotonic() < end:  # 等网关也知道它没了
        time.sleep(0.01)
    r = Rig(tmp_path, gw).ready()
    r.done("c1")
    r.until(lambda: [x["state"] for x in led.legs("c1")] == states, 3)
    assert [x["state"] for x in led.legs("c1")] == states
    assert len(sent(gw)) == got and len(gw.live(71)) == alive  # 重启后一张都没补发
    assert led.surely_not_sent("c1") == (stop_at == "claimed")
    r.close()


@pytest.mark.parametrize("amended", [False, True])
def test_half_bracket_is_cleared_even_when_parent_was_echoed(rig, gw, monkeypatch, amended):
    """主单先被盈透认了再断线，重连后也要清；本人改过的已经放行，不能撤。"""
    real, calls = rig.srv._send, []

    def cut(*a, **k):
        calls.append(a)
        if len(calls) == 2:
            rig.srv.box.put(("status", 71, calls[0][2], 999, "PreSubmitted", 0.0))
            rig.srv.client.disconnect()
        return real(*a, **k)

    monkeypatch.setattr(rig.srv, "_send", cut)
    monkeypatch.setattr(S, "RETRY_SEC", 1.0 if amended else 0.1)
    rig.put("c1", "place", bracket())
    if amended:
        assert rig.until(lambda: len(rig.led.legs("c1")) == 2 and rig.led.legs("c1")[0]["state"] == L.ACKED)
        rig.led.db.execute("INSERT INTO commands(cmd_id, draft_id, kind, body, state, created_at, expires_at, updated_at) VALUES ('m', 'd', 'amend', '{}', 'done', 1, 1, 1)")
        rig.led.db.execute("INSERT INTO legs(cmd_id, idx, client_id, order_id, state, updated_at) VALUES ('m', 0, 71, ?, 'acked', 1)", (calls[0][2],))
        assert rig.until(lambda: sum(e["kind"] == "ready" for e in rig.led.events_after(0)) == 2)  # 重连并对完账了
        assert not sent(gw, CANCEL)
    else:
        assert rig.until(lambda: rig.led.legs("c1")[0]["state"] == L.CANCELLED if rig.led.legs("c1") else False)
        assert [x["state"] for x in rig.led.legs("c1")] == [L.CANCELLED, L.NOT_SENT] and len(sent(gw, CANCEL)) == 1


def test_filled_leg_keeps_how_many(rig, gw):
    """盈透先回挂单说「已成交」、再回数量，数量不能记成 0。"""
    rig.put("c1", "place", group(one()))
    assert rig.until(lambda: rig.led.legs("c1") and rig.led.legs("c1")[0]["state"] == L.ACKED)
    oid = rig.led.legs("c1")[0]["order_id"]
    gw.state[71, oid] = "Filled"
    gw._open(71, (71, oid))
    assert rig.until(lambda: rig.led.legs("c1")[0]["state"] == L.FILLED)
    assert rig.led.legs("c1")[0]["filled"] == float(gw.book[71, oid].order.totalQuantity)


@pytest.mark.parametrize("touched", [False, True])
def test_half_group_with_one_amended_leg_is_left_alone(rig, touched):
    """三张发了两张。本人改过其中一张，整组都不能再清。"""
    rig.led.put("h", "d1", "place", bracket(), 0)  # 已过期，正在跑的程序不会去领
    for i in (0, 1):
        rig.led.sending("h", i, 71, 500 + i)
        rig.led.leg("h", i, L.ACKED)
    if touched:
        rig.led.put("m", "d1", "amend", {}, 0)
        rig.led.sending("m", 0, 71, 500)
        rig.led.leg("m", 0, L.ACKED)
    assert rig.led.halves() == ([] if touched else ["h"])


@pytest.mark.parametrize("seen_in", ["成交", "已完成"])
def test_part_filled_then_cancelled_while_offline_keeps_the_count(rig, gw, monkeypatch, seen_in):
    """断线那会儿成交了 4 股又被撤。账上记成 0 股，页面就会说没生效、可以重下。"""
    monkeypatch.setattr(S, "RETRY_SEC", 0.3)
    rig.put("c1", "place", group(one(qty=10)))
    assert rig.until(lambda: rig.led.legs("c1") and rig.led.legs("c1")[0]["state"] == L.ACKED)
    key = (71, rig.led.legs("c1")[0]["order_id"])
    counts = []
    real = rig.srv._mark
    monkeypatch.setattr(rig.srv, "_mark", lambda leg, state, *a: (real(leg, state, *a), counts.append((state, rig.led.legs("c1")[0]["filled"]))))
    gw.kick()
    gw.state[key] = "Cancelled"
    gw.done.append(key)
    if seen_in == "成交":
        gw.execs.append((*key, 4))
    else:
        gw.filled[key] = 4
    assert rig.until(lambda: rig.led.legs("c1")[0]["state"] == L.CANCELLED)
    assert next(n for state, n in counts if state == L.CANCELLED) == 4  # 记「已撤」那一刻数量就得在


@pytest.mark.parametrize("filled", [0, 4])
def test_half_group_with_a_fill_is_left_alone(rig, monkeypatch, filled):
    """已经成交过，说明放行了，不能当没生效清掉。"""
    tried = []
    monkeypatch.setattr(rig.srv.client, "cancel", tried.append)
    rig.led.put("h", "d1", "place", bracket(), 0)  # 已过期，正在跑的程序不会去领
    rig.led.sending("h", 0, 71, 500)
    rig.led.leg("h", 0, L.ACKED, filled=filled)
    rig.srv._half("h", bracket())
    assert tried == ([] if filled else [500])


def test_one_failed_cancel_does_not_stop_the_rest(rig, monkeypatch):
    tried = []

    def cancel(oid):
        tried.append(oid)
        if oid == 5:
            raise S.wire.NotSent("x")

    monkeypatch.setattr(rig.srv.client, "cancel", cancel)
    rig.put("x", "cancel", {"order_ids": [5, 6]})
    assert rig.until(lambda: tried == [5, 6])
    assert rig.until(lambda: len(rig.led.legs("x")) == 2 and rig.led.legs("x")[0]["state"] == L.NOT_SENT)
