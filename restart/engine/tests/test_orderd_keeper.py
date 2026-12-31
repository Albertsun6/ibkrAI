"""真的把下单程序当独立进程拉起来：只开一份、死了重开、换了代码自己退、网关不吭声也不卡。"""

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fakegw import CANCEL, PLACE, Gw
from test_orderd_server import group, one

from ibkr_engine.orderd import __main__ as app
from ibkr_engine.orderd import keeper as K
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import place as P

SRC = Path(P.__file__).parents[2]
PAPER, LIVE = "DU" + "0" * 7, "U" + "0" * 7  # 编的


def wait(check, sec=12):
    end = time.monotonic() + sec
    while time.monotonic() < end and not check():
        time.sleep(0.05)
    return check()


class Box:
    """用一份拷贝出来的代码跑，好换掉它。端口是随机的，不是盈透默认那几个。"""

    def __init__(self, tmp, port):
        self.src, self.port = tmp / "src", port
        shutil.copytree(SRC / "ibkr_engine", self.src / "ibkr_engine", ignore=shutil.ignore_patterns("web", "__pycache__", "fixtures"))
        self.data, self.place, self.procs = tmp / "data", P.Place.of(tmp / "data", port, 71, "paper"), []

    def start(self, kind="paper"):
        self.place = P.Place.of(self.data, self.port, 71, kind)
        p = subprocess.Popen([sys.executable, "-m", "ibkr_engine.orderd", "--data-dir", str(self.data), "--port", str(self.port), "--client-id", "71", "--kind", kind],
                             env={**os.environ, "PYTHONPATH": str(self.src)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.procs.append(p)
        return p

    def status(self):
        return K.read_status(self.place.status)

    def close(self):
        for p in self.procs:
            p.kill()
            p.wait()


@pytest.fixture
def gw():
    g = Gw()
    yield g
    g.close()


@pytest.fixture
def box(tmp_path, gw):
    b = Box(tmp_path, gw.port)
    yield b
    b.close()


def test_only_one_and_quits_politely(box, gw):
    first = box.start()
    assert wait(lambda: box.status()["ready"]) and 71 in gw.conns
    assert box.start().wait(10) == app.ALREADY
    first.send_signal(signal.SIGTERM)
    assert first.wait(10) == 0 and wait(lambda: 71 not in gw.conns) and not box.status()["running"]
    assert PAPER.encode() not in first.stdout.read()


@pytest.mark.parametrize("how", ["changed", "deleted"])
def test_leaves_when_its_code_is_replaced(box, gw, how):
    """退回没有它的旧版时，得自己放号，旧合天才连得上 71。"""
    p = box.start()
    assert wait(lambda: box.status()["ready"])
    if how == "changed":
        (box.src / "ibkr_engine/orderd/wire.py").write_text("# 新的\n")
    else:
        shutil.rmtree(box.src / "ibkr_engine/orderd")
    assert p.wait(15) == 0 and wait(lambda: 71 not in gw.conns)


def sends(gw):
    return [x for x in gw.got if x[1] in (PLACE, CANCEL)]


def hand(place, cmd="c1"):
    led = L.Ledger(place.ledger)
    led.put(cmd, "d1", "place", group(one()), 30)
    return led


@pytest.mark.parametrize("kind,account", [("paper", PAPER), ("live", LIVE)])
def test_any_port_works_when_the_account_is_right(tmp_path, kind, account):
    gw = Gw(accounts=account)
    box = Box(tmp_path, gw.port)
    try:
        box.start(kind)
        assert wait(lambda: box.status()["ready"]) and box.status()["kind"] == kind
        led = hand(box.place)
        assert wait(lambda: [x["state"] for x in led.legs("c1")] == [L.ACKED]) and len(sends(gw)) == 1
    finally:
        box.close()
        gw.close()


@pytest.mark.parametrize("kind,account,says", [("paper", LIVE, "模拟盘"), ("live", PAPER, "实盘"), ("live", f"{PAPER},{LIVE}", "实盘"), ("live", "X", "实盘")])
def test_wrong_account_never_sends_whatever_the_port(tmp_path, kind, account, says):
    """端口不再说明是哪种账户，全靠登录的账号认。认不出、混着的也不发。"""
    gw = Gw(accounts=account)
    box = Box(tmp_path, gw.port)
    try:
        box.start(kind)
        assert wait(lambda: "登录的不是" in box.status()["why"]) and says in box.status()["why"]
        led = hand(box.place)
        assert wait(lambda: led.command("c1")["state"] in (L.DONE, L.EXPIRED)) and not sends(gw) and not box.status()["ready"]
    finally:
        box.close()
        gw.close()


@pytest.mark.parametrize("moved", [False, True], ids=["同一个账本", "换到另一个账本"])
def test_steps_aside_when_the_other_kind_is_asked_for(tmp_path, monkeypatch, moved):
    """新装的先按模拟盘启动，认出实盘才换。端口和编号一样，旧的不走，新的就起不来。"""
    gw = Gw(accounts=LIVE)
    box = Box(tmp_path, gw.port)
    monkeypatch.setattr(K, "ENGINE_ROOT", tmp_path)
    data = box.data
    if moved:
        data = box.data / "accounts" / "live"
        data.mkdir(parents=True)
        (data / P.SHARED_USER_MARK).write_text("")
    first, second = K.Keeper(box.data, gw.port, 71, "paper"), None
    try:
        assert wait(lambda: first.tick() or "登录的不是模拟盘" in first.status()["why"])
        second = K.Keeper(data, gw.port, 71, "live")  # 合天重启后换了账户
        assert wait(lambda: second.tick() or second.status()["ready"], 25) and second.status()["kind"] == "live"
        assert first.proc.wait(10) == 0  # 自己退的
    finally:
        for k in (first, second):
            if k and k.proc:
                k.proc.kill()
                k.proc.wait()
        gw.close()


def test_silent_gateway_does_not_freeze_it(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as s:  # 连得上，从来不说话
        b = Box(tmp_path, s.getsockname()[1])
        p = b.start()
        assert wait(lambda: b.status()["running"])
        time.sleep(7)  # 比「多久没动就算没在跑」长
        got = b.status()
        assert got["running"] and not got["ready"]
        p.send_signal(signal.SIGTERM)
        assert p.wait(10) == 0
        b.close()


def test_keeper_restarts_it(tmp_path, gw, monkeypatch):
    box = Box(tmp_path, gw.port)
    monkeypatch.setattr(K, "ENGINE_ROOT", tmp_path)
    monkeypatch.setattr(K, "fingerprint", lambda: K.read_status(box.place.status)["code"])
    k = K.Keeper(box.data, gw.port, 71, "paper")
    try:
        assert wait(lambda: k.tick() or k.status()["ready"]) and k.healthy()
        first = k.proc.pid
        os.kill(first, signal.SIGKILL)
        k.proc.wait()
        k.next = 0
        assert wait(lambda: k.tick() or (k.proc.pid != first and k.status()["ready"]))
        assert k.fails == 2  # 连着起不来就越隔越久
    finally:
        k.proc.kill()
        k.proc.wait()


def test_each_kind_keeps_its_own_book(tmp_path):
    """同一个端口先后登录两种账户：指令和没收尾的单都不能串。默认端口的老文件名不变。"""
    paper, live = (P.Place.of(tmp_path, 5000, 71, k) for k in ("paper", "live"))
    paper.folder.mkdir()
    L.Ledger(paper.ledger).put("c1", "d1", "wipe", {}, 30)
    assert L.Ledger(live.ledger).claim() is None and paper.lock != live.lock and paper.status != live.status
    assert paper.ids == live.ids and paper.kind_file == live.kind_file
    assert P.Place.of(tmp_path, 4001, 71, "live").ledger.name == "orders_4001_71.db" != P.Place.of(tmp_path, 4001, 71, "paper").ledger.name
    assert P.Place.of(tmp_path, 4002, 72, "paper").ledger.name == "orders_4002_72.db"


def test_comes_back_after_the_mark_is_overwritten(tmp_path, gw, monkeypatch):
    """第二个合天以另一种模式启动、改了标记又退出：自己能恢复。"""
    box = Box(tmp_path, gw.port)
    monkeypatch.setattr(K, "ENGINE_ROOT", tmp_path)
    k = K.Keeper(box.data, gw.port, 71, "paper")
    try:
        assert wait(lambda: k.tick() or k.status()["ready"])
        first = k.proc
        P.Place.of(box.data, gw.port, 71, "live").ask()
        assert first.wait(10) == 0
        k.next = 0
        assert wait(lambda: k.tick() or (k.proc is not first and k.status()["ready"]))
    finally:
        k.proc.kill()
        k.proc.wait()
