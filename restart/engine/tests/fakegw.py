"""假的 IB Gateway：真的 TCP 服务，能同时接多个编号，各记各的单。账户、价格、数量全是编的。

只会下单、改单、撤单、查挂单、查已完成、查成交。盈透真实行为和文档不一致的地方，这里测不出来。
"""

from __future__ import annotations

import contextlib
import socket
import struct
import threading
import time
from decimal import Decimal
from typing import Any

from ibapi.common import PROTOBUF_MSG_ID
from ibapi.message import IN, OUT
from ibapi.protobuf import (
    CancelOrderRequest_pb2, CompletedOrder_pb2, CompletedOrdersEnd_pb2, ErrorMessage_pb2, ExecutionDetails_pb2, ExecutionDetailsEnd_pb2, ExecutionRequest_pb2,
    ManagedAccounts_pb2, NextValidId_pb2, OpenOrder_pb2, OpenOrdersEnd_pb2, OrderStatus_pb2, PlaceOrderRequest_pb2, Position_pb2, PositionEnd_pb2,
    StartApiRequest_pb2,
)

PLACE, CANCEL = int(OUT.PLACE_ORDER), int(OUT.CANCEL_ORDER)
ZH_ECHO = {"deltaNeutralOrderType": "无", "adjustedOrderType": "无", "shareholder": "非内部人士或大股东"}


def utc_now() -> str:
    return time.strftime("%Y%m%d-%H:%M:%S", time.gmtime())


def not_ascii(msg: Any, at: str = "") -> str:
    """报文里第一个带中文的字段，像真网关那样写出它在哪。"""
    for f, v in msg.ListFields():
        for x in v if isinstance(v, (list, tuple)) or hasattr(v, "add") else [v]:
            if isinstance(x, str) and not x.isascii():
                return at + f.name
            if hasattr(x, "ListFields") and (name := not_ascii(x, f"{at}{f.name}.")):
                return name
    return ""


class Gw:
    def __init__(self, accounts: str = "DU0000000", next_id: int = 1) -> None:
        self.accounts, self.next_id = accounts, next_id
        self.lock = threading.RLock()
        self.conns: dict[int, socket.socket] = {}
        self.book: dict[tuple[int, int], Any] = {}   # (编号, 单号) → 请求；state 另记
        self.state: dict[tuple[int, int], str] = {}
        self.filled: dict[tuple[int, int], int] = {}
        self.done: list[tuple[int, int]] = []
        self.execs: list[tuple[int, int, int]] = []
        self.exec_at: dict[tuple[int, int, int], str] = {}  # UTC
        self.got: list[tuple[int, int, int]] = []    # (编号, 动作, 单号)，按到达先后
        self.positions: dict[int, tuple[str, float]] = {}  # 合约号 → (代码, 股数)
        self.slow = 0.0                              # 收到下单后隔多久才回话
        self.quiet = False                           # 收了不回话
        self.lump = 0.0                              # 每次读之前等一会儿，几张单会一起读到
        self.cut_after = 0                           # 收到第几张下单后断线
        self.reject: dict[int, tuple[int, str]] = {} # 第几张下单 → 报错
        self.places = 0
        self.trial: Any = None                       # 试算怎么答：收到请求 → {need, have, error, error_first}；返回 None 就不吭声
        self.asked: list[Any] = []                   # 收到的试算
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.s.shutdown(socket.SHUT_RDWR)  # Linux 上光关掉，正等着的那次还会再接一条
        self.s.close()
        self.kick()

    def kick(self) -> None:
        with self.lock:
            for c in self.conns.values():
                with contextlib.suppress(OSError):
                    c.shutdown(socket.SHUT_RDWR)
            self.conns.clear()

    def _accept(self) -> None:
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c: socket.socket) -> None:
        cid, buf = -1, b""
        with contextlib.suppress(OSError):
            c.recv(4096)
            hello = b"222\x0020260106 15:00:00 UTC\x00"
            c.sendall(struct.pack(">I", len(hello)) + hello)
            while time.sleep(self.lump) or (part := c.recv(65536)):
                buf += part
                while len(buf) >= 4 and len(buf) >= 4 + (n := struct.unpack(">I", buf[:4])[0]):
                    mid, body, buf = struct.unpack(">I", buf[4:8])[0], buf[8 : 4 + n], buf[4 + n :]
                    with self.lock:
                        cid = self._handle(c, cid, mid % PROTOBUF_MSG_ID, body, mid > PROTOBUF_MSG_ID)
        with self.lock:
            if self.conns.get(cid) is c:
                del self.conns[cid]
        c.close()

    def _handle(self, c: socket.socket, cid: int, mid: int, body: bytes, proto: bool) -> int:
        if mid == int(OUT.START_API):
            if proto:
                r = StartApiRequest_pb2.StartApiRequest()
                r.ParseFromString(body)
                cid = r.clientId
            else:
                cid = int(body.split(b"\0")[1])
            if cid in self.conns:
                self._raw(c, IN.ERR_MSG, ErrorMessage_pb2.ErrorMessage(id=-1, errorCode=326, errorMsg="client id is already in use"))
                raise OSError("326")
            self.conns[cid] = c
            self._raw(c, IN.MANAGED_ACCTS, ManagedAccounts_pb2.ManagedAccounts(accountsList=self.accounts))
            self._raw(c, IN.NEXT_VALID_ID, NextValidId_pb2.NextValidId(orderId=self.next_id))
        elif mid == PLACE:
            r = PlaceOrderRequest_pb2.PlaceOrderRequest()
            r.ParseFromString(body)
            self._place(c, cid, r)
        elif mid == CANCEL:
            r = CancelOrderRequest_pb2.CancelOrderRequest()
            r.ParseFromString(body)
            self.got.append((cid, CANCEL, r.orderId))
            key = (cid, r.orderId)
            if self.quiet:
                return cid
            if self.state.get(key) not in ("Submitted", "held"):
                self.error(cid, r.orderId, 10147, "OrderId that needs to be cancelled is not found.")
            else:
                self.finish(key, "Cancelled")
                self.error(cid, r.orderId, 202, "Order Canceled - reason:")
        elif mid == int(OUT.REQ_GLOBAL_CANCEL):
            self.got.append((cid, mid, 0))
            for key in [k for k, st in self.state.items() if st == "Submitted"]:
                self.finish(key, "Cancelled")
        elif mid == int(OUT.REQ_OPEN_ORDERS):
            self.got.append((cid, mid, 0))
            for key, st in list(self.state.items()):
                if key[0] == cid and st == "Submitted":
                    self._open(cid, key)
            self.say(cid, IN.OPEN_ORDER_END, OpenOrdersEnd_pb2.OpenOrdersEnd())
        elif mid == int(OUT.REQ_ALL_OPEN_ORDERS):
            for key, st in self.state.items():
                if st == "Submitted":
                    self._open(cid, key)
            self.say(cid, IN.OPEN_ORDER_END, OpenOrdersEnd_pb2.OpenOrdersEnd())
        elif mid == int(OUT.REQ_COMPLETED_ORDERS):
            for key in self.done:
                m = CompletedOrder_pb2.CompletedOrder()
                m.contract.CopyFrom(self.book[key].contract)
                m.order.CopyFrom(self.book[key].order)
                m.order.permId = self.perm(key)
                m.order.filledQuantity = str(self.filled.get(key, 0))
                m.orderState.status = self.state[key]
                self.say(cid, IN.COMPLETED_ORDER, m)
            self.say(cid, IN.COMPLETED_ORDERS_END, CompletedOrdersEnd_pb2.CompletedOrdersEnd())
        elif mid == int(OUT.REQ_EXECUTIONS):
            r = ExecutionRequest_pb2.ExecutionRequest()
            r.ParseFromString(body)
            for e in self.execs:  # 过滤时间按 UTC 比，真盈透就是这样
                if self.exec_at.setdefault(e, utc_now()) >= r.executionFilter.time:
                    self._exec(cid, e)
            self.say(cid, IN.EXECUTION_DATA_END, ExecutionDetailsEnd_pb2.ExecutionDetailsEnd(reqId=1))
        elif mid == int(OUT.REQ_POSITIONS):
            for con, (symbol, qty) in self.positions.items():
                m = Position_pb2.Position(account=self.accounts, position=str(qty), avgCost=100.0)
                m.contract.conId, m.contract.symbol, m.contract.secType, m.contract.currency = con, symbol, "STK", "USD"
                self.say(cid, IN.POSITION_DATA, m)
            self.say(cid, IN.POSITION_END, PositionEnd_pb2.PositionEnd())
        return cid

    @staticmethod
    def perm(key: tuple[int, int]) -> int:
        return key[0] * 1_000_000 + key[1]

    def _place(self, c: socket.socket, cid: int, r: Any) -> None:
        self.places += 1
        self.got.append((cid, PLACE, r.orderId))
        key = (cid, r.orderId)
        if name := not_ascii(r):
            self.error(cid, r.orderId, 10363, f"字段PlaceOrderRequest.{name}中包含非ASCII符号。")
            return
        if self.places in self.reject:
            self.error(cid, r.orderId, *self.reject[self.places])
            return
        if r.order.whatIf:
            self.asked.append(r)
            if self.trial is not None:
                return self._answer(cid, r, self.trial(r))
            m = OpenOrder_pb2.OpenOrder(orderId=r.orderId)
            m.contract.CopyFrom(r.contract)
            m.order.CopyFrom(r.order)
            m.order.clientId = cid
            m.orderState.status, m.orderState.initMarginAfter = "PreSubmitted", 123.0
            self.say(cid, IN.OPEN_ORDER, m)
            return
        self.book[key] = r
        if self.state.get(key) != "Submitted":
            self.state[key] = "Submitted" if r.order.transmit else "held"
        if r.order.transmit and r.order.parentId:
            for k, x in self.book.items():
                if k[0] == cid and self.state[k] == "held" and r.order.parentId in (k[1], x.order.parentId):
                    self.state[k] = "Submitted"
                    if not self.quiet:
                        self._open(cid, k)
        if self.places == self.cut_after:
            c.shutdown(socket.SHUT_RDWR)
            raise OSError("断了")  # 后面的就算已经读进来，也不能再认
        if not self.quiet and self.state[key] == "Submitted":
            time.sleep(self.slow)
            self._open(cid, key)

    def _answer(self, cid: int, r: Any, a: dict[str, Any] | None) -> None:
        """照真盈透的顺序答试算：先给数字，紧接着才说不让做。error_first 是反过来。"""
        if a is None:
            return
        m = OpenOrder_pb2.OpenOrder(orderId=r.orderId)
        m.contract.CopyFrom(r.contract)
        m.order.CopyFrom(r.order)
        m.order.clientId, m.orderState.status = cid, "PreSubmitted"
        for name, value in (
            ("initMarginBefore", a.get("before")),
            ("initMarginChange", a.get("change")),
            ("equityWithLoanBefore", a.get("have_before")),
            ("initMarginAfter", a.get("need")),
            ("equityWithLoanAfter", a.get("have")),
            ("marginCurrency", a.get("unit")),
        ):
            if value is not None:
                setattr(m.orderState, name, value)
        has_num = any(a.get(k) is not None for k in ("need", "have", "before", "change", "have_before"))
        steps = [lambda: self.say(cid, IN.OPEN_ORDER, m)] if has_num else []
        if a.get("error"):
            steps.insert(0 if a.get("error_first") else len(steps), lambda: self.error(cid, r.orderId, *a["error"]))
        for step in steps:
            step()

    def by_hand(self, oid: int, req: Any) -> int:
        """用户在盈透软件里手动挂一张，归 0 号。返回永久编号。"""
        self.book[0, oid], self.state[0, oid] = req, "Submitted"
        return self.perm((0, oid))

    # ---------- 说话 ----------
    def _raw(self, c: socket.socket, mid: int, msg: Any) -> None:
        body = struct.pack(">I", int(mid) + PROTOBUF_MSG_ID) + msg.SerializeToString()
        with contextlib.suppress(OSError):
            c.sendall(struct.pack(">I", len(body)) + body)

    def say(self, cid: int, mid: int, msg: Any) -> None:
        if cid in self.conns:
            self._raw(self.conns[cid], mid, msg)

    def error(self, cid: int, oid: int, code: int, text: str) -> None:
        self.say(cid, IN.ERR_MSG, ErrorMessage_pb2.ErrorMessage(id=oid, errorCode=code, errorMsg=text))

    def status(self, to: int, key: tuple[int, int], status: str, filled: int) -> None:
        self.say(to, IN.ORDER_STATUS, OrderStatus_pb2.OrderStatus(orderId=key[1], status=status, filled=str(filled), remaining="0", permId=self.perm(key), clientId=key[0]))

    def _open(self, to: int, key: tuple[int, int]) -> None:
        m = OpenOrder_pb2.OpenOrder(orderId=key[1])
        m.contract.CopyFrom(self.book[key].contract)
        m.order.CopyFrom(self.book[key].order)
        m.order.clientId, m.order.permId = key[0], self.perm(key)
        m.orderState.status = self.state[key]
        for name, text in ZH_ECHO.items():  # 中文网关把「没填」回成中文，2026-12-31 模拟盘实测
            if not getattr(m.order, name):
                setattr(m.order, name, text)
        self.say(to, IN.OPEN_ORDER, m)
        self.status(to, key, self.state[key], self.filled.get(key, 0))

    def _exec(self, to: int, e: tuple[int, int, int]) -> None:
        m = ExecutionDetails_pb2.ExecutionDetails(reqId=-1)
        m.contract.CopyFrom(self.book[e[:2]].contract)
        m.execution.clientId, m.execution.orderId, m.execution.execId = e[0], e[1], f"e{e[0]}.{e[1]}"
        m.execution.shares = m.execution.cumQty = str(e[2])
        m.execution.side = "SLD" if self.book[e[:2]].order.action == "SELL" else "BOT"
        m.execution.permId = self.perm(e[:2])
        if e in self.exec_at:
            m.execution.time = self.exec_at[e].replace("-", " ") + " UTC"
        self.say(to, IN.EXECUTION_DATA, m)

    def finish(self, key: tuple[int, int], status: str) -> None:
        with self.lock:
            self.state[key] = status
            self.done.append(key)
            if status == "Filled":
                self.filled[key] = int(Decimal(self.book[key].order.totalQuantity))
                self.execs.append((*key, self.filled[key]))
                self.exec_at[self.execs[-1]] = utc_now()
                self._exec(key[0], self.execs[-1])
            self.status(key[0], key, status, self.filled.get(key, 0))

    def live(self, cid: int) -> list[int]:
        return sorted(k[1] for k, s in self.state.items() if k[0] == cid and s == "Submitted")
