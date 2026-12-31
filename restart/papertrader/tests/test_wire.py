"""真的走一遍网络握手：本机随机端口上开一个假的 Gateway，看连上、认账户、断线。"""

import json
import os
import signal
import socket
import struct
import threading
import time

import pytest
from fakeib import CANCEL, PLACE
from ibapi.message import OUT
from papertrader import __main__ as app
from papertrader import guard
from papertrader.gateway import Gateway
from papertrader.store import Store
from papertrader.trader import Trader

from ibkr_engine.db import init_db


class Server:
    def __init__(self, account: str) -> None:
        self.account, self.got = account, []
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    @staticmethod
    def frame(body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + body

    def run(self) -> None:
        self.c, _ = self.s.accept()
        buf = self.c.recv(4096)
        assert buf.startswith(b"API\0")
        self.c.sendall(self.frame(b"222\x0020260106 15:00:00 UTC\x00"))
        buf = b""
        while True:
            try:
                part = self.c.recv(4096)
            except OSError:
                return
            if not part:
                return
            buf += part
            while len(buf) >= 4 and len(buf) >= 4 + (n := struct.unpack(">I", buf[:4])[0]):
                mid = struct.unpack(">I", buf[4:8])[0] % 200
                buf = buf[4 + n :]
                self.got.append(mid)
                if mid == int(OUT.START_API):
                    self.c.sendall(self.frame(struct.pack(">I", 15) + b"1\x00" + self.account.encode() + b"\x00"))
                    self.c.sendall(self.frame(struct.pack(">I", 9) + b"1\x005\x00"))


def until(gw, check, sec=5.0):
    end = time.monotonic() + sec
    while time.monotonic() < end and not check():
        gw.pump(0.05)
    return check()


def boot(tmp_path, monkeypatch, account):
    srv = Server(account)
    monkeypatch.setattr(guard, "PAPER_PORTS", frozenset({srv.port}))
    t = Trader(Store(tmp_path))
    gw = t.gw = Gateway(t, srv.port)
    gw.connect()
    return srv, t, gw


def test_handshake_then_drop(tmp_path, monkeypatch):
    srv, t, gw = boot(tmp_path, monkeypatch, "DU0000001")
    assert until(gw, lambda: t.connected), gw.fatal
    assert t.next_id >= 5 and gw.client.identity_error() == ""
    want = {int(getattr(OUT, n)) for n in ("REQ_MARKET_DATA_TYPE", "REQ_ACCOUNT_SUMMARY", "REQ_POSITIONS", "REQ_ALL_OPEN_ORDERS")}  # 成交要等挂单给全了才要，见 Gateway._done
    assert until(gw, lambda: want <= set(srv.got)), srv.got
    assert not {PLACE, CANCEL} & set(srv.got) and not t.ready  # 没对完账之前不算准备好
    srv.c.shutdown(socket.SHUT_RDWR)
    srv.c.close()
    assert until(gw, lambda: not t.connected and not gw.alive())


@pytest.mark.parametrize("account", ["U0000001", "DU0000001,U0000001"])
def test_live_account_is_dropped_at_once(tmp_path, monkeypatch, account):
    srv, t, gw = boot(tmp_path, monkeypatch, account)
    assert until(gw, lambda: bool(gw.fatal)) and "不是模拟账户" in gw.fatal
    assert not t.connected and not gw.alive() and set(srv.got) <= {int(OUT.START_API)}


def test_nobody_home(tmp_path, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    monkeypatch.setattr(guard, "PAPER_PORTS", frozenset({port}))
    t = Trader(Store(tmp_path))
    gw = t.gw = Gateway(t, port)
    gw.connect()
    gw.pump(0.1)
    assert not gw.alive() and not t.connected


def status(tmp_path):
    return json.loads((tmp_path / "auto_trade/paper_status.json").read_text())


def test_main_runs_and_stops_on_signal(tmp_path, monkeypatch):
    """整个程序真的跑起来：连上、写状态、收到停止信号后干净退出。"""
    init_db(tmp_path / "engine.db").close()
    srv = Server("DU0000001")
    monkeypatch.setattr(guard, "PAPER_PORTS", frozenset({srv.port}))
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    threading.Timer(1.5, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    try:
        assert app.main(["--data-dir", str(tmp_path), "--port", str(srv.port)]) == 0
    finally:
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])
    assert int(OUT.REQ_POSITIONS) in srv.got and not {PLACE, CANCEL} & set(srv.got)
    assert status(tmp_path)["stopped"]


def test_main_quits_on_a_live_account(tmp_path, monkeypatch):
    init_db(tmp_path / "engine.db").close()
    srv = Server("U0000001")
    monkeypatch.setattr(guard, "PAPER_PORTS", frozenset({srv.port}))
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        assert app.main(["--data-dir", str(tmp_path), "--port", str(srv.port)]) == 5
    finally:
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])
    s = status(tmp_path)
    assert s["stopped"] and "不是模拟账户" in s["error"] and "U0000001" not in json.dumps(s)
