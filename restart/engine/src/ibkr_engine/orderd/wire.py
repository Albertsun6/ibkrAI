"""公共发送层：手动和自动都从这里把单送到盈透。

只管两件事：
- 发之前核对端口、编号、账户，再过各自的规则；最底层两个出口都要通行证，别的写法绕不过去。
- 说清楚发没发出去。ibapi 写网络可能只写出一半，出错还会吞掉，所以这里自己整条写，自己记结果。

结果只有三种：正常返回 = 整条写出去了；NotSent = 肯定没发；Unsure = 说不清，已断开连接，调用方不许重发。
"""

from __future__ import annotations

import types
from collections.abc import Callable
from typing import Any

from ibapi.client import EClient
from ibapi.common import PROTOBUF_MSG_ID
from ibapi.message import OUT
from ibapi.order_cancel import OrderCancel

from ibkr_engine.ib.safe_client import install_ibapi_guard

install_ibapi_guard()

HOST = "127.0.0.1"
PLACE, CANCEL = int(OUT.PLACE_ORDER), int(OUT.CANCEL_ORDER)
GLOBAL_CANCEL, BIND = int(OUT.REQ_GLOBAL_CANCEL), int(OUT.REQ_OPEN_ORDERS)
WRITES = frozenset({PLACE, CANCEL, GLOBAL_CANCEL, BIND})
NEVER = frozenset(int(getattr(OUT, n)) for n in ("EXERCISE_OPTIONS", "REPLACE_FA", "REQ_AUTO_OPEN_ORDERS"))


class NotSent(RuntimeError):
    """肯定没发出去。文字直接给人看。"""


class Unsure(RuntimeError):
    """写到一半出错，发没发出去说不清。"""


class Rules:
    """一条连接的规则。手动、自动各写各的，互不放宽。"""

    label = ""
    ports: frozenset[int] = frozenset()
    client_id = -1
    allowed: frozenset[int] = frozenset({PLACE, CANCEL})

    def account_error(self, accounts: list[str]) -> str:
        return "没写账户规则"

    def place_error(self, order_id: int, contract: Any, order: Any) -> str:
        return "没写下单规则"

    def cancel_error(self, order_id: int) -> str:
        return "没写撤单规则"


class WireClient(EClient):
    def __init__(self, wrapper: Any, rules: Rules) -> None:
        EClient.__init__(self, wrapper)
        self.rules = rules
        self.accounts: list[str] = []
        self._pass = 0
        self._wrote = False
        self._broke: Exception | None = None

    # ---------- 身份 ----------
    def connect(self, host: str, port: int, clientId: int) -> None:  # noqa: N803
        if host != HOST or port not in self.rules.ports:
            raise NotSent(f"{host}:{port} 不是本机的{self.rules.label}端口，不连")
        if clientId != self.rules.client_id:
            raise NotSent("客户端编号不对，不连")
        self.accounts = []
        super().connect(host, port, clientId)

    def peer_port(self) -> int:
        """网线那头实际是哪个端口，不信自己记的。"""
        try:
            return int(self.conn.socket.getpeername()[1])
        except (AttributeError, OSError, IndexError, TypeError):
            return 0

    def identity_error(self) -> str:
        if not self.isConnected():
            return "没连上 Gateway"
        if self.port not in self.rules.ports or self.peer_port() != self.port:
            return f"连的不是{self.rules.label}端口"
        if self.clientId != self.rules.client_id:
            return "客户端编号不对"
        if not self.accounts:
            return "还没认出是哪个账户"
        return self.rules.account_error(self.accounts)

    # ---------- 下单和撤单 ----------
    def placeOrder(self, orderId: int, contract: Any, order: Any) -> None:  # noqa: N802, N803
        if error := self.identity_error() or self.rules.place_error(orderId, contract, order):
            raise NotSent(error)
        self.through(PLACE, lambda: EClient.placeOrder._original(self, orderId, contract, order))

    def cancelOrder(self, orderId: int, orderCancel: Any) -> None:  # noqa: N802, N803
        if error := self.identity_error() or self.rules.cancel_error(orderId):
            raise NotSent(error)
        self.through(CANCEL, lambda: EClient.cancelOrder._original(self, orderId, orderCancel))

    def place(self, order_id: int, contract: Any, order: Any) -> None:
        self.placeOrder(order_id, contract, order)

    def cancel(self, order_id: int) -> None:
        self.cancelOrder(order_id, OrderCancel())

    # ---------- 最底层 ----------
    def through(self, msg_id: int, send: Callable[[], None]) -> None:
        """拿着通行证发一条，发完说清结果。"""
        self._pass, self._wrote, self._broke = msg_id, False, None
        try:
            send()
        except NotSent:
            raise
        except Exception as exc:  # 还没写就出错的，肯定没发；写坏了的下面处理
            if self._broke is None and not self._wrote:
                raise NotSent(f"这张单盈透接口不收：{exc}") from exc
            self._broke = self._broke or exc
        finally:
            self._pass = 0
        if self._broke is not None:
            self.disconnect()  # 半条报文留在线上，后面的都会错位
            raise Unsure(f"发到一半断了：{self._broke}")
        if not self._wrote:
            raise NotSent("盈透接口没有发出这一条")

    def _gate(self, msg_id: int) -> None:
        base = int(msg_id) - (PROTOBUF_MSG_ID if int(msg_id) > PROTOBUF_MSG_ID else 0)
        if base in NEVER or base in WRITES and (base not in self.rules.allowed or self._pass != base):
            raise NotSent(f"接口 {base} 不许用")
        if base in WRITES and (error := self.identity_error()):
            raise NotSent(error)

    def _whole(self) -> None:
        """换掉 ibapi 只写一次的发送。连接对象每次连都是新的，所以每次发之前看一眼。"""
        conn = self.conn
        if conn is not None and getattr(conn, "whole_for", None) is not self:
            conn.whole_for = self
            conn.sendMsg = types.MethodType(_send_whole, conn)

    def sendMsg(self, msgId: int, msg: str) -> None:  # noqa: N802, N803
        self._gate(msgId)
        self._whole()
        super().sendMsg(msgId, msg)

    def sendMsgProtoBuf(self, msgId: int, msg: bytes) -> None:  # noqa: N802, N803
        self._gate(msgId)
        self._whole()
        super().sendMsgProtoBuf(msgId, msg)


def _send_whole(conn: Any, msg: bytes) -> int:
    client = conn.whole_for
    with conn.lock:
        if conn.socket is None:
            return 0
        try:
            conn.socket.sendall(msg)
        except OSError as exc:
            client._broke = exc
            raise
        client._wrote = True
    return len(msg)
