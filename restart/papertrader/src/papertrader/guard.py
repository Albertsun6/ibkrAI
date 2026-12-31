"""唯一的下单出口。每发一单、每撤一单都在这里核对，对不上就抛 Refused，什么都不发。

核对放在两层：placeOrder / cancelOrder 先查身份和限额；真正往网络写的 sendMsg 再看一次通行证，
别的写法绕不过去。撤销全部挂单、绑定手动单、行权这些接口一律不通。

默认是模拟盘（PAPER，ADR-0041）。实盘的核对另写在 live.py（ADR-0042），只有带着用户确认过的计划启动时才用。

合天的总锁（ibkr_engine.ib.safe_client）在这个进程里照样装着，谁直接调用盈透的下单接口都会被它拦下。
只有这个文件在自己的核对全部通过之后，才用锁里存着的原始方法发单。这是 ADR-0041 开的那一个出口。
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any

from ibapi.client import EClient
from ibapi.common import PROTOBUF_MSG_ID
from ibapi.message import OUT

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.ib.safe_client import install_ibapi_guard

install_ibapi_guard()

HOST = "127.0.0.1"
PAPER_PORTS = frozenset({4002, 7497})
CLIENT_ID = 75
MAX_QTY = {"STK": 2000, "FUT": 10}
PER_MINUTE = 60
PER_SECOND = 40         # 盈透每秒最多收 50 条，超了可能被断开；留点余量
MAX_LEVERAGE = 2.0

WRITES = {int(OUT.PLACE_ORDER), int(OUT.CANCEL_ORDER)}
NEVER = {int(getattr(OUT, n)) for n in ("REQ_GLOBAL_CANCEL", "EXERCISE_OPTIONS", "REPLACE_FA", "REQ_AUTO_OPEN_ORDERS")}


class Refused(RuntimeError):
    """没发出去。文字直接给人看。"""


class Paper:
    """模拟盘的核对。"""

    name = "paper"
    label = "模拟盘"
    client_id = CLIENT_ID
    kinds = frozenset({1, 3})  # 没订阅实时行情时，模拟盘可以用延迟的
    keeps = False           # 行情断了就撤进场单
    brakes = True           # 急涨急跌、保证金余量不够时自己停

    @property
    def ports(self) -> frozenset[int]:
        return PAPER_PORTS

    def account_error(self, accounts: list[str]) -> str:
        return "" if classify_accounts(accounts) == "paper" else "登录的不是模拟账户"

    def most(self, plan: dict[str, Any], sec_type: str) -> int:
        return MAX_QTY.get(sec_type, 0)

    def wants(self, plan: dict[str, Any]) -> bool:
        return True

    def plan_error(self, plan: dict[str, Any]) -> str:
        return ""

    def entry_error(self, ledger: Any, po: Any) -> str:
        return ""


PAPER = Paper()


class GuardedClient(EClient):
    def __init__(self, wrapper: Any, ledger: Any, venue: Any = PAPER) -> None:
        EClient.__init__(self, wrapper)
        self.venue = venue
        self.ledger = ledger  # 见 trader.Trader：orders、pos_of、room_error、net_liq
        self.accounts: list[str] = []
        self._pass = 0
        self._sent: deque[float] = deque()
        self._wrote: deque[float] = deque(maxlen=PER_SECOND)

    # ---------- 身份 ----------
    def connect(self, host: str, port: int, clientId: int) -> None:  # noqa: N803
        if host != HOST or port not in self.venue.ports:
            raise Refused(f"{host}:{port} 不是本机的{self.venue.label}端口，不连")
        if clientId != self.venue.client_id:
            raise Refused("客户端编号不对，不连")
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
        if self.port not in self.venue.ports or self.peer_port() != self.port:
            return f"连的不是{self.venue.label}端口"
        if self.clientId != self.venue.client_id:
            return "客户端编号不对"
        if not self.accounts:
            return "还没认出是哪个账户"
        if error := self.venue.account_error(self.accounts):
            return error
        if len(self.accounts) != 1:
            return "登录了不止一个账户，分不清用哪个"
        return ""

    # ---------- 下单和撤单 ----------
    def placeOrder(self, orderId: int, contract: Any, order: Any) -> None:  # noqa: N802, N803
        error = self.identity_error() or self._order_error(orderId, contract, order)
        if error:
            raise Refused(error)
        self._through(int(OUT.PLACE_ORDER), lambda: EClient.placeOrder._original(self, orderId, contract, order))

    def cancelOrder(self, orderId: int, orderCancel: Any) -> None:  # noqa: N802, N803
        error = self.identity_error()
        if not error and orderId not in self.ledger.orders:
            error = "不是自己下的单，不撤"
        elif not error and self.ledger.orders[orderId].alien and self.ledger.runners[self.ledger.orders[orderId].plan_id].kept:
            error = "和盈透对不上的单，不撤"
        if error:
            raise Refused(error)
        self._through(int(OUT.CANCEL_ORDER), lambda: EClient.cancelOrder._original(self, orderId, orderCancel))

    def _order_error(self, oid: int, contract: Any, order: Any) -> str:
        po = self.ledger.orders.get(oid)
        if po is None:
            return "没记过账的单，不发"
        if self.ledger.runners[po.plan_id].kept:
            return "这条已经留仓，不再发单"
        side = {"BUY": 1, "SELL": -1}.get(order.action, 0)
        same = (
            order.account == self.accounts[0] and order.orderRef == po.ref and contract.conId == po.con_id and po.con_id > 0
            and side == po.side and int(order.totalQuantity) == po.qty and order.orderType == po.type
        )  # fmt: skip
        if not same:
            return "要发的单和账上记的不一样"
        if po.type not in ("LMT", "STP LMT") and not (po.kind == "clock" and order.goodAfterTime and po.after == self.ledger.runners[po.plan_id].plan["end_ts"]):
            return "市价单只能是到截止时间平仓的那张"
        left = po.qty - po.filled
        if not 0 < left <= self.venue.most(self.ledger.runners[po.plan_id].plan, contract.secType):
            return f"单笔数量 {left} 超过上限"
        if po.parent:
            parent = self.ledger.orders.get(po.parent)
            if po.kind not in ("take", "guard", "clock") or parent is None or parent.kind != "entry" or parent.side == side or po.qty > parent.qty or order.parentId != po.parent:
                return "附带的单和进场单对不上"
            return ""
        if po.kind in ("entry", "take"):
            now = time.monotonic()
            while self._sent and now - self._sent[0] >= 60:
                self._sent.popleft()
            if len(self._sent) >= PER_MINUTE:
                return f"一分钟内下单超过 {PER_MINUTE} 次"
        if po.kind == "entry":
            error = self.venue.entry_error(self.ledger, po) or self.ledger.room_error(po)
            if error:
                return error
        else:  # 止盈、止损、平仓：只能减仓，不能反手
            held = self.ledger.pos_of(po)
            if held * side >= 0 or left > abs(held):
                return "这张单会反手，不发"
        if po.kind in ("entry", "take"):
            self._sent.append(now)
        return ""

    # ---------- 最底层 ----------
    def _through(self, msg_id: int, send: Any) -> None:
        self._pass = msg_id
        try:
            send()
        finally:
            self._pass = 0

    def _gate(self, msg_id: int) -> None:
        base = int(msg_id) - (PROTOBUF_MSG_ID if int(msg_id) > PROTOBUF_MSG_ID else 0)
        if base in NEVER or (base in WRITES and self._pass != base):
            raise Refused(f"接口 {base} 不许用")
        if base in WRITES and (error := self.identity_error()):
            raise Refused(error)

    def _pace(self) -> None:
        """这一秒发得太多就等一下再发，次序不变。开始时几档一起成交，一下能有八十多条。"""
        if len(self._wrote) == PER_SECOND and (rest := self._wrote[0] + 1 - time.monotonic()) > 0:
            time.sleep(rest)
        self._wrote.append(time.monotonic())

    def sendMsg(self, msgId: int, msg: str) -> None:  # noqa: N802, N803
        self._gate(msgId)
        self._pace()
        super().sendMsg(msgId, msg)

    def sendMsgProtoBuf(self, msgId: int, msg: bytes) -> None:  # noqa: N802, N803
        self._gate(msgId)
        self._pace()
        super().sendMsgProtoBuf(msgId, msg)
