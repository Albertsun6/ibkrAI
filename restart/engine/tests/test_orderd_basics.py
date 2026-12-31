"""下单程序的三块底子：领单号、指令表、整条写出。跨程序的用真进程，网络用真 TCP。"""

import multiprocessing as mp
import os
import signal
import socket
import struct
import threading
import time

import pytest
from ibapi.common import PROTOBUF_MSG_ID
from ibapi.contract import Contract
from ibapi.message import OUT
from ibapi.order import Order
from ibapi.order_cancel import OrderCancel
from ibapi.wrapper import EWrapper

from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import wire
from ibkr_engine.orderd.ids import MAX_JUMP, NoLock, OrderIds
from ibkr_engine.orderd.ledger import Ledger, SameIdOtherBody

ctx = mp.get_context("spawn")


# ---------- 领单号 ----------
def _take_many(path, rounds, out):
    ids = OrderIds(path)
    got = []
    for _ in range(rounds):
        with ids.group(5) as t:
            got.append([t.take(), t.take(), t.take()])
    out.put(got)


def test_ids_never_collide_across_processes(tmp_path):
    out = ctx.Queue()
    ps = [ctx.Process(target=_take_many, args=(tmp_path / "n", 200, out)) for _ in range(2)]
    [p.start() for p in ps]
    groups = [g for _ in ps for g in out.get(timeout=30)]
    [p.join() for p in ps]
    assert len({i for g in groups for i in g}) == 1200
    assert all(g == list(range(g[0], g[0] + 3)) for g in groups)  # 一组连着，没被插队


def _hold(path, ready):
    with OrderIds(path).group(10) as t:
        t.take()
        ready.set()
        time.sleep(60)


def test_ids_survive_a_killed_holder(tmp_path):
    ready = ctx.Event()
    p = ctx.Process(target=_hold, args=(tmp_path / "n", ready))
    p.start()
    assert ready.wait(20)
    with OrderIds(tmp_path / "n", wait_sec=0.1, must_lock=False).group(50) as t:  # 自动：止损不能被拖住
        assert t.take() == 50
    with pytest.raises(NoLock), OrderIds(tmp_path / "n", wait_sec=0.1).group(50):  # 手动：不发
        pass
    os.kill(p.pid, signal.SIGKILL)
    p.join()
    with OrderIds(tmp_path / "n").group(11) as t:
        assert t.take() == 11


@pytest.mark.parametrize("junk", [b"abc", b"", b"\xff\xfe"])
def test_ids_ignore_a_broken_file(tmp_path, junk):
    (tmp_path / "n").write_bytes(junk)
    with OrderIds(tmp_path / "n").group(7) as t:
        assert t.take() == 7
    with OrderIds(tmp_path / "n").group(3) as t:
        assert t.take() == 8


def test_ids_do_not_follow_a_wild_jump(tmp_path):
    (tmp_path / "n").write_text(str(7 + MAX_JUMP + 1))
    with OrderIds(tmp_path / "n").group(7) as t:
        assert t.take() == 7


# ---------- 指令表 ----------
class Now:
    t = 1000.0

    def __call__(self):
        return self.t


def test_same_id_runs_once_and_must_match(tmp_path):
    led = Ledger(tmp_path / "o.db")
    assert led.put("c1", "d1", "place", {"q": 1}, 10)
    assert not led.put("c1", "d1", "place", {"q": 1}, 10)
    with pytest.raises(SameIdOtherBody):
        led.put("c1", "d1", "place", {"q": 2}, 10)
    assert led.claim()["cmd_id"] == "c1" and led.claim() is None


def test_expired_is_never_taken(tmp_path):
    now = Now()
    led = Ledger(tmp_path / "o.db", now)
    led.put("c1", "d1", "place", {}, 10)
    now.t += 10
    assert led.claim() is None
    assert led.command("c1")["state"] == L.EXPIRED and led.surely_not_sent("c1") and not led.void("c1")


def _claim_each(path, rounds, gun, out):
    led = Ledger(path)
    got = []
    for _ in range(rounds):
        gun.wait(20)
        if (c := led.claim()) is not None:
            got.append(c["cmd_id"])
        gun.wait(20)
    out.put(got)


def test_claim_and_void_race_has_one_winner(tmp_path):
    led, rounds = Ledger(tmp_path / "o.db"), 300
    gun, out = ctx.Barrier(2), ctx.Queue()
    p = ctx.Process(target=_claim_each, args=(tmp_path / "o.db", rounds, gun, out))
    p.start()
    voided = set()
    for i in range(rounds):  # 每条都两边同时抢
        led.put(f"c{i}", "d", "place", {}, 60)
        gun.wait(20)
        if i % 3 == 0:  # 电脑忙时总是同一边快，让它几次
            time.sleep(0.002)
        if led.void(f"c{i}"):
            voided.add(f"c{i}")
        gun.wait(20)
    taken = set(out.get(timeout=30))
    p.join()
    assert not voided & taken and len(voided) + len(taken) == rounds
    assert voided and taken  # 两边都抢到过，才算真的比过


def test_old_news_cannot_undo_a_fill(tmp_path):
    led = Ledger(tmp_path / "o.db")
    led.put("c1", "d1", "place", {}, 10)
    led.claim()
    led.sending("c1", 0, 71, 5)
    assert led.leg("c1", 0, L.SENT) and led.leg("c1", 0, L.FILLED, perm_id=9, filled=10)
    assert not led.leg("c1", 0, L.ACKED, filled=4) and not led.leg("c1", 0, L.CANCELLED)
    leg = led.legs("c1")[0]
    assert (leg["state"], leg["filled"], leg["perm_id"]) == (L.FILLED, 10, 9)


def test_restart_tells_unsent_from_unsure(tmp_path):
    led = Ledger(tmp_path / "o.db")
    for n in ("early", "half", "waiting"):
        led.put(n, n, "place", {}, 60)
    led.claim(), led.claim()
    led.sending("half", 0, 71, 5)
    assert not led.surely_not_sent("early") and not led.surely_not_sent("waiting")
    led.close()
    led = Ledger(tmp_path / "o.db")
    assert led.recover() == ["half"]
    assert led.surely_not_sent("early") and not led.surely_not_sent("half")
    assert led.legs("half")[0]["state"] == L.UNSURE and led.busy()
    assert led.command("waiting")["state"] == L.WAITING


# ---------- 整条写出 ----------
class Rules(wire.Rules):
    label, client_id = "测试", 61

    def __init__(self, port):
        self.ports = frozenset({port})

    def account_error(self, accounts):
        return "" if accounts == ["DU0000000"] else "账户不对"

    def place_error(self, oid, contract, order):
        return ""

    def cancel_error(self, oid):
        return ""


class Gate:
    """只会握手的假网关。stuck 之后不再读，写的那头迟早堵住。"""

    def __init__(self):
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port, self.got, self.stuck = self.s.getsockname()[1], [], False
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        self.c, _ = self.s.accept()
        self.c.recv(4096)
        hello = b"222\x0020260106 15:00:00 UTC\x00"
        self.c.sendall(struct.pack(">I", len(hello)) + hello)
        buf = b""
        while not self.stuck:
            try:
                part = self.c.recv(65536)
            except OSError:
                return
            if not part:
                return
            buf += part
            while len(buf) >= 4 and len(buf) >= 4 + (n := struct.unpack(">I", buf[:4])[0]):
                self.got.append(struct.unpack(">I", buf[4:8])[0] % PROTOBUF_MSG_ID)
                buf = buf[4 + n :]


@pytest.fixture
def linked():
    gate = Gate()
    client = wire.WireClient(EWrapper(), Rules(gate.port))
    client.connect("127.0.0.1", gate.port, 61)
    client.accounts = ["DU0000000"]
    assert _wait(lambda: gate.got == [int(OUT.START_API)])
    yield gate, client
    client.disconnect()


def _order(ref=""):
    c, o = Contract(), Order()
    c.conId, o.action, o.orderType, o.totalQuantity, o.lmtPrice, o.orderRef = 1, "BUY", "LMT", 1, 1.0, ref
    return c, o


def _wait(check):
    end = time.monotonic() + 5
    while time.monotonic() < end and not check():
        time.sleep(0.01)
    return check()


def test_place_and_cancel_reach_the_other_end(linked):
    gate, client = linked
    client.placeOrder(5, *_order())
    client.cancelOrder(5, OrderCancel())
    assert _wait(lambda: gate.got[-2:] == [wire.PLACE, wire.CANCEL]), gate.got


def test_half_written_is_unsure_and_drops_the_line(linked):
    gate, client = linked
    gate.stuck = True
    client.cancelOrder(5, OrderCancel())  # 让对方从读里出来，之后就不读了
    with pytest.raises(wire.Unsure):
        client.placeOrder(6, *_order("x" * 20_000_000))
    assert not client.isConnected()
    with pytest.raises(wire.NotSent):
        client.placeOrder(7, *_order())


def test_swallowed_error_is_not_success(linked):
    _, client = linked
    contract, order = _order()
    order.totalQuantity = object()  # 编码就失败，ibapi 只回调报错
    with pytest.raises(Exception) as got:
        client.placeOrder(5, contract, order)
    assert not isinstance(got.value, wire.Unsure)


def test_nothing_goes_around_the_gate(linked):
    gate, client = linked
    before = list(gate.got)
    for name in ("PLACE_ORDER", "CANCEL_ORDER", "REQ_GLOBAL_CANCEL", "REQ_OPEN_ORDERS", "EXERCISE_OPTIONS", "REQ_AUTO_OPEN_ORDERS"):
        mid = int(getattr(OUT, name))
        with pytest.raises(wire.NotSent):
            client.sendMsg(mid, "")
        with pytest.raises(wire.NotSent):
            client.sendMsgProtoBuf(mid + PROTOBUF_MSG_ID, b"")
    with pytest.raises(wire.NotSent):
        client.through(wire.GLOBAL_CANCEL, lambda: client.sendMsg(wire.GLOBAL_CANCEL, ""))
    client.accounts = ["U00000000"]
    with pytest.raises(wire.NotSent):
        client.placeOrder(5, *_order())
    time.sleep(0.1)
    assert gate.got == before


def test_wrong_port_or_number_never_connects():
    client = wire.WireClient(EWrapper(), Rules(1))
    for host, port, cid in (("127.0.0.1", 2, 61), ("127.0.0.1", 1, 62), ("example.com", 1, 61)):
        with pytest.raises(wire.NotSent):
            client.connect(host, port, cid)


def test_prune_keeps_what_still_matters(tmp_path):
    now = [0.0]
    led = Ledger(tmp_path / "o.db", clock=lambda: now[0])
    for i, end in enumerate([L.FILLED, L.ACKED, L.UNSURE, L.CANCELLED, L.FILLED]):
        led.put(f"c{i}", "d", "place", {}, 10)
        led.claim()
        led.sending(f"c{i}", 0, 71, 10 + i)
        led.leg(f"c{i}", 0, end)
        led.finish(f"c{i}")
        led.tell("status", {}, order_id=10 + i)
    now[0] = 40 * 86400.0
    led.prune()
    left = [r["cmd_id"] for r in led.db.execute("SELECT cmd_id FROM commands ORDER BY n")]
    assert left == ["c1", "c2", "c4"] and led.events_after(0) == [] and led.max_order_id(71) == 14  # 还挂着的、说不清的、单号最大的


def test_fingerprint_covers_everything_it_imports():
    """下单程序直接引用的合天代码都要算进指纹，不然改了它，跑着的还是旧的。"""
    import ast

    from ibkr_engine.orderd import place

    used = set()
    for path in place.HERE.glob("*.py"):
        if path.name in {"client.py", "keeper.py"}:  # 合天这边用的
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{a.name}" for a in node.names] if node.module == "ibkr_engine" else [node.module or ""]
            used |= {n.removeprefix("ibkr_engine.").replace(".", "/") for n in names if n.startswith("ibkr_engine.") and "orderd" not in n}
    # 总锁两边都装；packaged 只用来看现在该用哪个版本
    assert used <= {*(x.removesuffix(".py") for x in place.ALSO), "ib/safe_client", "packaged"}


def test_quits_when_the_book_is_swapped(tmp_path, monkeypatch):
    """从备份恢复会换掉账本文件，手里那份就不能再写了。"""
    from ibkr_engine.orderd import __main__ as main
    from ibkr_engine.orderd.place import Place

    seen, book = [], Place.of(tmp_path, 4002, 72, "paper").ledger

    class Fake:
        def __init__(self, *a):
            self.current = a[5]

        def run(self):
            seen.append(self.current())
            book.with_suffix(".new").write_bytes(book.read_bytes())
            book.with_suffix(".new").replace(book)
            seen.append(self.current())

        def stop(self):
            pass

    monkeypatch.setattr(main, "Server", Fake)
    monkeypatch.setattr(main.signal, "signal", lambda *a: None)
    main.main(["--data-dir", str(tmp_path), "--port", "4002", "--client-id", "72", "--kind", "paper"])
    assert seen == [True, False]


def test_many_threads_share_one_ledger(tmp_path):
    """界面、听消息的线程同时用一份账，谁写的谁马上查得到，也不会说成别人的。"""
    led, bad, stop = Ledger(tmp_path / "o.db"), [], threading.Event()

    def look():
        while not stop.is_set():
            led.command("0-0")
            led.latest(71, 1)

    def write(n):
        try:
            for i in range(60):
                key = f"{n}-{i}"
                if not led.put(key, "d", "place", {"n": key}, 60) or led.command(key)["cmd_id"] != key or not led.void(key):
                    bad.append(key)
        except Exception as exc:  # noqa: BLE001
            bad.append(repr(exc))

    lookers = [threading.Thread(target=look) for _ in range(3)]
    writers = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    for t in lookers + writers:
        t.start()
    for t in writers:
        t.join()
    stop.set()
    for t in lookers:
        t.join()
    led.close()
    assert bad == []
