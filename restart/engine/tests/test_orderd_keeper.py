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
from fakegw import Gw

from ibkr_engine.orderd import __main__ as app
from ibkr_engine.orderd import keeper as K
from ibkr_engine.orderd import place as P

SRC = Path(P.__file__).parents[2]


def wait(check, sec=12):
    end = time.monotonic() + sec
    while time.monotonic() < end and not check():
        time.sleep(0.05)
    return check()


class Box:
    """用一份拷贝出来的代码跑，好换掉它；端口表也改成假网关的。"""

    def __init__(self, tmp, port):
        self.src, self.port = tmp / "src", port
        shutil.copytree(SRC / "ibkr_engine", self.src / "ibkr_engine", ignore=shutil.ignore_patterns("web", "__pycache__", "fixtures"))
        place = self.src / "ibkr_engine/orderd/place.py"
        place.write_text(place.read_text().replace("frozenset({4002, 7497})", f"frozenset({{{port}}})"))
        self.data, self.place, self.procs = tmp / "data", P.Place.of(tmp / "data", port, 71), []

    def start(self, kind="paper"):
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
    assert b"DU0000000" not in first.stdout.read()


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


def test_wrong_port_for_the_kind_does_not_start(box, gw):
    assert box.start("live").wait(10) == 2 and not gw.conns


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
    monkeypatch.setitem(K.PORTS, "paper", frozenset({gw.port}))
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
