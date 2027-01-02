"""假的盈透。只换掉网络那一层：下单程序照常把报文编码出来，这里解开、撮合、按盈透的回调回话。

账户、价格、数量全是编的。规则按盈透文档写：附带单等主单整张成交才生效；同一组（类型 2）一张成交多少，
另外几张减多少；止损限价单到价后变成限价单；到点平仓单到时间才按市价成交。盈透真实行为和文档不一致的地方，这里测不出来。
2026-12-29 在模拟盘看到并照做：附带单的组名会被盈透换成它自己的，改单时报旧组名就拒绝（10326）；主单成交一部分时，
附带单报出来的数量先跟着变小，整张成交后晚一步才报回整数。
改截止时间那部分（原单上改 goodTillDate、goodAfterTime，回报里带不带、什么写法，到时间作废）全是假设，没在真盈透上核实。
"""

from __future__ import annotations

import struct
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace as NS
from typing import Any
from zoneinfo import ZoneInfo

from ibapi.client import EClient
from ibapi.message import OUT
from ibapi.protobuf import CancelOrderRequest_pb2, ExecutionRequest_pb2, PlaceOrderRequest_pb2, PositionsMultiRequest_pb2

from ibkr_engine.orderd.ask import Answer
from ibkr_engine.us_session import session_status
from papertrader import guard
from papertrader.gateway import Gateway
from papertrader.trader import Feed, Trader

PLACE, CANCEL = int(OUT.PLACE_ORDER), int(OUT.CANCEL_ORDER)
T0 = int(datetime(2026, 1, 6, 15, 0, tzinfo=UTC).timestamp())  # 周二美东 10:00


def plan(**over: Any) -> dict[str, Any]:
    return {
        "plan_id": "p" * 32, "num": 1, "day": "2026-01-06", "symbol": "ABCD", "contract": "", "live": True, "strategy": "1", "shares": 300,
        "start_ts": T0, "end_ts": T0 + 7200, "low": 100.0, "high": 104.0, "dev": 0.4, "stop_low": 98.0, "stop_high": 106.0, **over,
    }  # fmt: skip


class Conn:
    def __init__(self, ib: "FakeIB", port: int) -> None:
        self.ib, self.up = ib, True
        self.socket = NS(getpeername=lambda: ("127.0.0.1", port))

    def isConnected(self) -> bool:  # noqa: N802
        return self.up

    def disconnect(self) -> None:
        self.up = False

    def sendMsg(self, raw: bytes) -> None:  # noqa: N802
        size, mid = struct.unpack(">II", raw[:8])
        assert size == len(raw) - 4
        self.ib.receive(mid % 200, raw[8:], proto=mid > 200)


class FakeIB:
    def __init__(self, accounts: str = "DU0000001", port: int = 4002) -> None:
        self.accounts, self.port = accounts, port
        self.wire: list[int] = []           # 每条真发出去的报文编号
        self.sent: list[Any] = []           # 真发出去的下单报文
        self.book: dict[int, NS] = {}
        self.pos = 0
        self.price = 102.0
        self.execs: list[tuple] = []
        self.asked_execs = 1                # 最近一次问成交的编号
        self.mute = False                   # 网断了：盈透照常撮合，程序收不到
        self.hang_cancel = self.lag_pos = self.slow = False
        self.late: list[tuple] = []
        self.swallow = False                # Gateway 收了单却不吭声
        self.held_back: list[Any] = []
        self.reject: dict[str, tuple[int, str]] = {}   # 单子种类 → 拒单
        self.refuse_change: dict[str, tuple[int, str]] = {}  # 只拒修改，不拒新单
        self.deaf: set[str] = set()         # 收了修改，不改也不吭声
        self.zone = "utc"                   # 回报里的时间怎么写：utc 横线 / us 带时区 / bare 没时区 / none 没有
        self.oca_all = False                # 撤一张，同组的全撤，这个组名也不能再用；"止损先"：止损的回报先到
        self.spent: set[str] = set()
        self.cancels: list[int] = []        # 收到的撤单
        self.hang: set[str] = set()         # 这几种撤单不回话，单子还活着
        self.unknown: set[str] = set()      # 这几种撤单回「找不到这张单」，其实还活着
        self.missed: set[str] = set()       # 成交明细里漏掉的成交编号
        self.silent: set[int] = set()       # 收到了不回话的请求
        self.lose: set[str] = set()         # 这几种新单半路丢了，不收也不吭声
        self.no_trace = False               # 撤一张已经了结的，说「找不到这张单」
        self.says: dict[int, str] = {}      # 挂单列表里把这张单报成什么状态
        self.perm: dict[int, int] = {}      # 永久编号和我们记的不一样的
        self.taken = self.fresh = 0         # 别的程序用到的号；问新号时答什么（0 = 照实答）
        self.answers = False                # 连上那一次由 answer_all 一起给，之后随问随答
        self.gw: Gateway | None = None
        self.now = float(T0)
        self.cap = 10**9                    # 一次最多成交多少
        self.instant = False                # 发出去就能成交的，一收下就按当时的价成交，不等下一个价
        self.grown: list[NS] = []           # 主单整张成交后，还没报回整数的附带单

    # ---------- 网络那头 ----------
    def receive(self, mid: int, body: bytes, proto: bool) -> None:
        self.wire.append(mid)
        if mid in self.silent:
            return
        if mid == PLACE:
            assert proto
            r = PlaceOrderRequest_pb2.PlaceOrderRequest()
            r.ParseFromString(body)
            self.sent.append(r)
            if self.swallow:
                return self.held_back.append(r)
            self._place(r)
        elif mid == CANCEL:
            r = CancelOrderRequest_pb2.CancelOrderRequest()
            r.ParseFromString(body)
            self.cancels.append(r.orderId)
            self._cancel(r.orderId)
        elif mid == int(OUT.REQ_IDS):
            self.say("nextValidId", self.fresh or max(self.taken, *self.book, 0) + 1)
        elif mid == int(OUT.REQ_ALL_OPEN_ORDERS):
            self.snapshot()
        elif mid == int(OUT.REQ_EXECUTIONS):
            q = ExecutionRequest_pb2.ExecutionRequest()
            q.ParseFromString(body)
            self.asked_execs = q.reqId
            if self.answers:
                for e in self.execs:
                    if e[1] not in self.missed:
                        self._exec(e)
                self.say("execDetailsEnd", q.reqId)
        elif mid == int(OUT.REQ_POSITIONS) and self.answers:
            if self.pos:
                self.positions()
            self.say("positionEnd")
        elif mid == int(OUT.REQ_POSITIONS_MULTI) and self.answers:  # 假设：和 reqPositions 一样只报手里有的
            q = PositionsMultiRequest_pb2.PositionsMultiRequest()
            q.ParseFromString(body)
            if self.pos:
                self.say("positionMulti", q.reqId, q.account, "", NS(conId=77), self.pos, 0.0)
            self.say("positionMultiEnd", q.reqId)
        elif mid == int(OUT.REQ_ACCOUNT_SUMMARY) and self.answers:
            self.say("accountSummaryEnd", 1)

    def say(self, name: str, *args: Any) -> None:
        if self.slow:
            self.late.append((name, args))
        elif not self.mute:
            getattr(self.gw, name)(*args)

    def deliver(self, *first: str) -> None:
        """迟到的消息一次送到。first：哪几种先到，同一种之间的先后不变。"""
        box, self.late = self.late, []
        box.sort(key=lambda m: first.index(m[0]) if m[0] in first else len(first))
        for name, args in box:
            getattr(self.gw, name)(*args)

    def _place(self, r: Any) -> None:
        o, old = r.order, self.book.get(r.orderId)
        x = NS(oid=r.orderId, side=1 if o.action == "BUY" else -1, qty=int(Decimal(o.totalQuantity)), type=o.orderType, price=o.lmtPrice,
               trigger=o.auxPrice, parent=o.parentId, oca=o.ocaGroup, ref=o.orderRef, transmit=o.transmit, filled=0, hit=False,
               state="held", con=r.contract.conId, tif=o.tif, gtd=o.goodTillDate, gat=o.goodAfterTime, rth=o.outsideRth, account=o.account,
               inc_early=bool(getattr(o, "includeEarly", False)), inc_overnight=bool(getattr(o, "includeOvernight", False)),
               early=bool(getattr(o, "includeEarly", False) or getattr(o, "includeOvernight", False)))  # fmt: skip
        kind = x.ref.rsplit("-", 1)[-1]
        if x.early and (x.type != "LMT" or x.tif != "DAY"):
            return self.say("error", x.oid, 0, 10052, f"Invalid time in force: {x.tif}", "")
        if old is None and x.oid <= self.taken:  # 别的程序用过更大的号
            return self.say("error", x.oid, 0, 103, "Duplicate order id", "")
        if kind in self.lose and old is None:
            return None
        if kind in self.reject:
            code, text = self.reject[kind]
            return self.say("error", x.oid, 0, code, text, "")
        if x.parent and x.parent not in self.book:
            return self.say("error", x.oid, 0, 10006, "Missing parent order.", "")
        if x.oca in self.spent:
            return self.say("error", x.oid, 0, 201, "Order rejected - reason:OCA group is already filled", "")
        if old is not None:
            if old.state not in ("dead", "filled") and kind in self.deaf:
                return None
            if old.state not in ("dead", "filled") and kind in self.refuse_change:
                return self.say("error", x.oid, 0, *self.refuse_change[kind], "")
            if old.state in ("dead", "filled"):
                return self.say("error", x.oid, 0, 104, "Cannot modify a filled order", "")
            if x.oca != old.oca:
                return self.say("error", x.oid, 0, 10326, "OCA group revision is not allowed.", "")
            x.filled, x.hit, x.state = old.filled, old.hit, old.state
            if x.qty <= x.filled:  # 改到比已成交的还少：就算成交完了
                x.state = "filled"
        self.book[x.oid] = x
        if x.transmit and x.state == "held":
            for y in self.book.values():  # 最后一张放行，整串一起生效
                if y.state == "held" and (y.oid in (x.oid, x.parent) or x.parent and y.parent == x.parent):
                    y.state = "live"
        for y in self.book.values():
            if y.state == "live" and y.parent and y.oca:
                y.oca = str(720000000 + y.parent)
        for y in list(self.book.values()):
            if y.state == "live" and (y is x or x.parent and (y.oid == x.parent or y.parent == x.parent)):
                self._open(y)
        x = self.book.get(x.parent, x)
        if self.instant and old is None and o.transmit and x.type == "LMT" and x.state == "live" and (x.price - self.price) * x.side >= -1e-9:
            self.fill(x, min(self.cap, x.qty - x.filled), self.price)

    def _cancel(self, oid: int) -> None:
        x = self.book.get(oid)
        if self.no_trace and x is not None and x.state in ("dead", "filled"):
            return self.say("error", oid, 0, 10147, "OrderId that needs to be cancelled is not found.", "")
        if x is None or x.state in ("dead", "filled"):
            return self.say("error", oid, 0, 10148, "OrderId that needs to be cancelled cannot be cancelled", "")
        kind = x.ref.rsplit("-", 1)[-1]
        if kind in self.unknown:
            return self.say("error", oid, 0, 10147, "OrderId that needs to be cancelled is not found.", "")
        if not self.hang_cancel and kind not in self.hang:
            self.kill(x)
            if self.oca_all and x.oca and (not x.parent or self.book[x.parent].state == "filled"):
                self.spent.add(x.oca)
                for y in sorted(self.book.values(), key=lambda y: -y.oid if self.oca_all == "止损先" else y.oid):
                    if y.oca == x.oca and y.state == "live":
                        self.kill(y)

    def kill(self, x: NS, code: int = 202) -> None:
        x.state = "dead"
        self.say("orderStatus", x.oid, "Cancelled", Decimal(x.filled), Decimal(0), 0.0, 0, 0, 0.0, self.gw.t.venue.client_id, "", 0.0)
        self.say("error", x.oid, 0, code, "Order Canceled - reason:", "")
        for y in self.book.values():
            if y.parent == x.oid and y.state == "live" and not x.filled:
                self.kill(y)

    def _open(self, x: NS, qty: int = 0) -> None:
        s = self.says.get(x.oid) or ("Submitted" if not x.trigger else "PreSubmitted")
        self.say("openOrder", x.oid, NS(conId=x.con), NS(clientId=self.gw.t.venue.client_id, permId=self.perm.get(x.oid, 9000 + x.oid), totalQuantity=Decimal(qty or x.qty),
                 ocaGroup=x.oca, auxPrice=x.trigger, lmtPrice=x.price, goodTillDate=self.said(x.gtd), goodAfterTime=self.said(x.gat)), NS(status=s, rejectReason=""))  # fmt: skip
        self.say("orderStatus", x.oid, s, Decimal(x.filled), Decimal(x.qty - x.filled), 0.0, 0, x.parent, 0.0, self.gw.t.venue.client_id, "", 0.0)

    def said(self, text: str) -> str:
        if not text or self.zone in ("utc", "none"):
            return text if self.zone == "utc" else ""
        at = datetime.strptime(text, "%Y%m%d-%H:%M:%S").replace(tzinfo=UTC).astimezone(ZoneInfo("America/New_York"))
        return at.strftime("%Y%m%d %H:%M:%S") + (" US/Eastern" if self.zone == "us" else "")

    # ---------- 撮合 ----------
    def active(self) -> list[NS]:
        return [x for x in self.book.values() if x.state == "live" and (not x.parent or self.book[x.parent].state == "filled")]

    def trade(self, price: float) -> None:
        self.price = price
        for x in list(self.book.values()):  # 过了 goodTillDate 就作废，那一秒里还能成交
            if x.state == "live" and x.gtd and datetime.fromtimestamp(self.now, UTC).strftime("%Y%m%d-%H:%M:%S") > x.gtd:
                self.kill(x)
        s = session_status(datetime.fromtimestamp(self.now, UTC))  # 停盘不撮合；24/7 时段仅撮合 DAY+24/7 限价单
        if s["closed"]:
            return
        ats_only = bool(s["ats_only"])
        grown, self.grown = self.grown, []
        for x in grown:
            if x.state == "live":
                self._open(x)
        for x in list(self.active()):
            if x.state != "live" or (ats_only and not (x.early and x.type == "LMT" and x.tif == "DAY")):
                continue
            if x.type == "MKT":
                if s["kind"] == "rth" and datetime.fromtimestamp(self.now, UTC).strftime("%Y%m%d-%H:%M:%S") >= x.gat:
                    self.fill(x, min(self.cap, x.qty - x.filled), price)
                continue
            if x.trigger and not x.hit:
                x.hit = (price - x.trigger) * x.side >= 0
            if (not x.trigger or x.hit) and (x.price - price) * x.side >= -1e-9:
                self.fill(x, min(self.cap, x.qty - x.filled), x.price if not x.trigger else price)

    def fill(self, x: NS, q: int, price: float) -> None:
        if q <= 0:
            return
        x.filled += q
        self.pos += x.side * q
        done = x.filled >= x.qty
        x.state = "filled" if done else x.state
        n = len(self.execs) + 1
        at = datetime.fromtimestamp(self.now, UTC).strftime("%Y%m%d-%H:%M:%S UTC").replace("-", " ", 1)
        self.execs.append((x.oid, f"e{n:04d}.01.01", "BOT" if x.side > 0 else "SLD", q, price, at))
        self.say("orderStatus", x.oid, "Filled" if done else "Submitted", Decimal(x.filled), Decimal(x.qty - x.filled), price, 0, 0, price, self.gw.t.venue.client_id, "", 0.0)  # fmt: skip
        self._exec(self.execs[-1])
        if not self.lag_pos:
            self.positions()
        for y in list(self.book.values()):
            if y.parent == x.oid and y.state == "live":
                if not done:
                    self._open(y, x.filled)
                elif x.filled > q:
                    self.grown.append(y)
        for y in list(self.book.values()):
            if x.oca and y.oca == x.oca and y is not x and y.state == "live":
                y.qty -= q
                if y.qty - y.filled <= 0:
                    self.kill(y)
                else:
                    self._open(y)

    def _exec(self, e: tuple) -> None:
        oid, eid, side, q, price, at = e
        self.say("execDetails", -1, NS(conId=77), NS(clientId=self.gw.t.venue.client_id, permId=self.perm.get(oid, 9000 + oid), orderId=oid, execId=eid, side=side, shares=Decimal(q), price=price, time=at))
        self.say("commissionAndFeesReport", NS(execId=eid, commissionAndFees=1.0))

    def positions(self) -> None:
        self.say("position", "x", NS(conId=77), Decimal(self.pos), 0.0)

    def answer_all(self) -> None:
        """连上以后程序要的那几样，一次给全。"""
        for tag, v in (("NetLiquidation", "100000"), ("ExcessLiquidity", str(self.excess))):
            self.say("accountSummary", 1, "x", tag, v, "USD")
        self.say("accountSummaryEnd", 1)
        if self.gw.t.venue.name == "live":
            self.say("accountSummary", 2, "x", "CashBalance", str(self.cash), "USD")
        if self.pos:  # 真盈透刚连上时只报手里有的
            self.positions()
        self.say("positionEnd")
        for e in self.execs:
            self._exec(e)
        self.say("execDetailsEnd", self.asked_execs)
        self.snapshot()

    excess = 90000
    cash = 5000

    def snapshot(self) -> None:
        for x in self.book.values():
            if x.state in ("live", "held"):
                self._open(x)
        self.say("openOrderEnd")


class Rig:
    """假盈透 + 真的 Gateway、guard、Trader。时间由测试拨。"""

    def __init__(self, store: Any, ib: FakeIB | None = None, plans: list[dict] | None = None, port: int = 4002, venue: Any = guard.PAPER, start: int = T0) -> None:
        self.ib = ib or FakeIB()
        self.store = store
        self.t = Trader(store, lambda: self.ib.now, venue)
        self.port, self.asked = port, 0.0
        self.crowd = -1000
        self.start = start
        self.ts = start - 60
        self.ib.now = float(self.ts)
        store.load(self.t)
        for r in self.t.runners.values():
            self.t.feeds.setdefault(r.plan["symbol"], Trader.feed_for(r))
        self.gw = self.t.gw = Gateway(self.t, port)
        self.t.afford.spawn, self.t.afford.ask = lambda go: go(), lambda r, accounts: Answer("ok")  # 默认当场答够，保证金另测
        self.ib.gw = self.gw
        self.connect()
        for p in plans if plans is not None else [plan()]:
            if p["plan_id"] not in self.t.runners:
                self.t.add(p, 77, "STK", 0.01)
        for f in self.t.feeds.values():
            f.kind = 1

    def connect(self) -> None:
        c = self.gw.client = guard.GuardedClient(self.gw, self.t, self.t.venue)
        c.conn, c.port, c.clientId, c.serverVersion_ = Conn(self.ib, self.ib.port), self.port, self.t.venue.client_id, 228
        c.setConnState(EClient.CONNECTED)
        c.recent = lambda: self.crowd  # 测试里一秒走几百秒的行情，默认不排队；排队另测
        self.gw.fresh()
        self.gw.up, self.gw.missing = False, {"positions", "account", "execs", "orders"}
        self.ib.mute = self.ib.answers = False
        self.gw.managedAccounts(self.ib.accounts)
        self.gw.nextValidId(1)
        self.gw.pump(0)
        if self.gw.up:
            self.ib.answers = True
            self.ib.answer_all()
            self.gw.pump(0)

    def drop(self) -> None:
        self.gw.client.conn.up = False
        self.t.on_disconnected()
        self.ib.mute = True

    def bar(self, price: float, high: float = 0, low: float = 0, v: float = 1000) -> None:
        """过 5 秒：先撮合，再收到这根 5 秒线。"""
        for p in [x for x in (low, high) if x] + [price]:
            self.ib.trade(p)
            self.gw.pump(0)
        for f in self.t.feeds.values():
            f.bid, f.ask = price - 0.01, price + 0.01
        self.ts += 5
        self.ib.now = float(self.ts)
        if self.t.connected:
            for s in self.t.feeds:
                self.t.on_bar(s, self.ts - 5, price, high or price, low or price, price, v, price)
        self.settle()

    def quote(self, bid: float | None = None, ask: float | None = None, last: float | None = None) -> None:
        """过 5 秒，只来 tickPrice（无 5 秒线）：模拟 24/7 周末/夜盘真实推送。"""
        px = last if last is not None else ((bid + ask) / 2 if bid and ask else self.ib.price)
        self.ib.trade(px)
        self.gw.pump(0)
        self.ts += 5
        self.ib.now = float(self.ts)
        if self.t.connected:
            for s, f in self.t.feeds.items():
                rid = self.gw.watching.get(s, [0])[0]
                if bid is not None:
                    self.gw._tick(rid, "bid", bid, 1) if rid else f.quote("bid", bid, self.ib.now)
                if ask is not None:
                    self.gw._tick(rid, "ask", ask, 1) if rid else f.quote("ask", ask, self.ib.now)
                if last is not None:
                    self.gw._tick(rid, "trade", last, 1) if rid else f.quote("trade", last, self.ib.now)
        self.settle()

    def settle(self) -> None:
        if self.t.ready and self.ib.now - self.asked >= 20:  # 和 __main__.App 一样定时要一份全部挂单
            self.asked = self.ib.now
            self.gw.refresh()
        if self.gw.stalled():  # 也和 App 一样：一直没给全，断开重来
            self.drop()
            self.connect()
        for _ in range(4):
            self.t.tick()
            self.t.flush()
            self.gw.pump(0)

    def go(self, price: float = 102.0) -> None:
        """走到开始，挂出六档。"""
        while self.ts < self.start:
            self.bar(price)

    def wait(self, sec: int, price: float) -> None:
        for _ in range(sec // 5):
            self.bar(price)

    @property
    def r(self) -> Any:
        return next(iter(self.t.runners.values()))

    def live(self, kind: str) -> list[NS]:
        return [x for x in self.ib.book.values() if x.state == "live" and x.ref.endswith(kind)]

    def covered(self) -> int:
        """盈透那边现在真能生效的止损一共多少股（二选一算止损那张）。"""
        return sum(x.qty - x.filled for x in self.ib.active() if x.trigger and x.side * self.ib.pos < 0)

    def by_book(self) -> dict[str, tuple[int, int]]:
        """按盈透那边的成交和单子，一档一档数：手里几股、真能生效的止损几股。手里没有却留着止损的也列出来。"""
        out: dict[str, list[int]] = {}
        for oid, _, side, q, *_ in self.ib.execs:
            out.setdefault(self.t.orders[oid].book, [0, 0])[0] += q if side == "BOT" else -q
        for x in self.ib.active():
            key = self.t.orders[x.oid].book
            if x.trigger:
                have = out.setdefault(key, [0, 0])
                have[1] += (x.qty - x.filled) * (1 if x.side * have[0] <= 0 else -1)  # 方向反了的算负数
        return {k: (v[0], v[1]) for k, v in out.items() if v[0] or v[1]}


__all__ = ["CANCEL", "PLACE", "T0", "FakeIB", "Feed", "Rig", "plan"]
