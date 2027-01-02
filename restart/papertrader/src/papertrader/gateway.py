"""和盈透 Gateway 的连接。收到的消息排进队列，由主循环一条条处理；发单只走 guard.GuardedClient。"""

from __future__ import annotations

import logging
import queue
import threading
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from ibapi.contract import Contract
from ibapi.execution import ExecutionFilter
from ibapi.order import Order as IbOrder
from ibapi.order_cancel import OrderCancel
from ibapi.wrapper import EWrapper

from ibkr_engine.grid.simulate import day_open
from ibkr_engine.ib.readonly import parse_ib_error
from ibkr_engine.ib_time import parse_ib_time
from papertrader import back, guard

log = logging.getLogger("papertrader")
SYNC = {"positions", "account", "execs", "orders"}
LOST = 60       # 要了多久还没给全，当作丢了
RUSH = 10       # 有计划在平仓、有单子要查清时，只等这么久；断开重来还不行，下次等两倍，最多到 LOST
ASKS = 900_000_000  # 查询编号从这里起，和单号分开两段，报错才不会送错地方
TAGS = "NetLiquidation,ExcessLiquidity"


def contract_of(plan: dict[str, Any]) -> Contract:
    c = Contract()
    c.symbol, c.currency = plan["symbol"].replace(".", " "), "USD"
    if plan["symbol"] == "MNQ":
        c.secType, c.exchange, c.lastTradeDateOrContractMonth = "FUT", "CME", plan["contract"]
    else:
        c.secType, c.exchange = "STK", "SMART"
    return c


def stamp(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d-%H:%M:%S")


def order_of(o: Any, account: str, transmit: bool, server_version: int = 228) -> IbOrder:
    x = IbOrder()
    x.account, x.orderRef, x.transmit = account, o.ref, transmit
    x.action = "BUY" if o.side > 0 else "SELL"
    x.totalQuantity, x.orderType = Decimal(o.qty), o.type
    if not o.after:
        x.lmtPrice = o.price
    x.outsideRth = True
    if getattr(o, "early", False):
        x.tif = "DAY"
        if 0 < server_version < 228:
            x.includeOvernight = True
        else:
            x.includeEarly = True
        return x
    x.tif = "GTC"  # 止盈、止损、到点平仓要活过程序断线
    if o.trigger:
        x.auxPrice = o.trigger
    if o.until:
        x.tif, x.goodTillDate = "GTD", stamp(o.until)
    if o.after:
        x.goodAfterTime = stamp(o.after)
    if o.parent:
        x.parentId = o.parent
    if o.oca:
        x.ocaGroup, x.ocaType = o.group or o.oca, 2  # 一张成交多少，另外两张减多少，同一时间只有一张在市场上
    return x


def _end(text: str) -> int:
    """盈透回报的截止时间。没写时区的不猜，算读不出来。"""
    at = parse_ib_time(text) if "-" in text or len(text.split()) > 2 else None
    return int(at.timestamp()) if at else 0


def _set(v: Any) -> float:
    """没填的价格，盈透给的是一个极大的数。"""
    return float(v) if abs(float(v)) < 1e100 else 0.0


def exec_ts(text: str) -> float:
    at = parse_ib_time(str(text))
    return at.timestamp() if at else time.time()


class Gateway(EWrapper):
    """对外：connect、place、cancel、watch、refresh。收到的事通过 pump() 交给 Trader。"""

    def __init__(self, trader: Any, port: int) -> None:
        EWrapper.__init__(self)
        self.t, self.port = trader, port
        self.inbox: queue.Queue = queue.Queue()
        self.client = guard.GuardedClient(self, trader, trader.venue)
        self.fatal = ""
        self.contracts: dict[int, Contract] = {}
        self.req = ASKS
        self.asking: dict[int, tuple[str, Any]] = {}
        self.missing: set[str] = set()
        self.phase = ""         # 正在查的这一轮等什么：orders 挂单、execs 成交、held 持仓；空的是没在查
        self.rid = 0            # 等的那份成交、持仓的编号
        self.since = 0.0        # 这一步从什么时候开始等
        self.held_at = 0.0      # 这一轮的持仓是什么时候要的
        self.listed_at = 0.0    # 这一轮的挂单是什么时候要的
        self.again = self.torn = False  # 查完再查一轮；挂单给到一半断过线，这份不能用
        self.asked = 0.0
        self.summary = 0
        self.mine: set[int] = set()
        self.alive_ids: set[int] = set()  # 上面那些里真的还挂着的
        self.turn = self.round = 0  # 留仓要到第几次；正在查的这一轮从第几次开始
        self.proved = 0         # 已经查完到第几次
        self.slips = 0          # 连着几次没等齐、断开重来
        self.held: dict[int, int] = {}  # 这一轮问来的持仓
        self.others: dict[int, dict[str, Any]] = {}
        self.found: dict[int, list[Any]] = {}
        self.rows: dict[int, list[list[float]]] = {}
        self.watching: dict[str, list[int]] = {}
        self.up = False
        self.hello = 0.0

    # ---------- 主循环这边 ----------
    def pump(self, wait: float) -> None:
        """处理排着的消息，最多等 wait 秒。每条处理完就把要发的单发掉。"""
        end = time.monotonic() + wait
        while True:
            try:
                fn, args = self.inbox.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                return
            fn(*args)
            self.t.flush()

    def _put(self, fn: Any, *args: Any) -> None:
        if fn not in (self._closed, self._error):  # 说断线的、本机自己报的错，不算盈透的消息
            back.heard(self.t)
        self.inbox.put((fn, args))

    def connect(self) -> None:
        self.client = guard.GuardedClient(self, self.t, self.t.venue)
        self.up, self.watching, self.asking = False, {}, {}
        self.missing, self.hello = set(SYNC), time.monotonic()
        self.fresh()
        self.client.connect(guard.HOST, self.port, self.t.venue.client_id)
        if self.client.isConnected():
            threading.Thread(target=self.client.run, name="ib-reader", daemon=True).start()

    def fresh(self) -> None:
        """新连接：上一条连接没查完的都不算。"""
        self.phase, self.rid, self.again, self.torn = "", 0, False, False
        self.proved = self.turn  # 断线前要的不算，Runner 会重新要

    def alive(self) -> bool:
        return self.client.isConnected()

    def close(self) -> None:
        self.up = False  # 还排着的旧消息不再当真
        self.client.disconnect()

    def _next(self, what: str, key: Any = None) -> int:
        self.req += 1
        self.asking[self.req] = (what, key)
        return self.req

    def _hello(self, next_id: int) -> None:
        if not self.alive():  # 刚打完招呼就断了，等重连
            return
        if error := self.client.identity_error():
            if not self.client.accounts and time.monotonic() - self.hello < 5:  # 账号的消息可能晚一步到
                time.sleep(0.1)
                return self._put(self._hello, next_id)
            self.fatal = error
            self.client.disconnect()
            return
        self.up = True
        self.t.held.clear()  # 盈透只报手里有的，断线时平掉的不会再提，旧数不能留
        self.t.on_connected(next_id)
        self.summary = 0
        self._ask_all()

    def _ask_all(self) -> None:
        c, self.asked = self.client, time.monotonic()
        c.reqMarketDataType(max(self.t.venue.kinds))  # 3：有实时就给实时，没订阅就给延迟（只有模拟盘）；1：只要实时
        if self.summary:
            c.cancelAccountSummary(self.summary)
        self.summary = self._next("account")
        c.reqAccountSummary(self.summary, "All", TAGS)
        c.reqPositions()
        if self.phase == "orders":  # 断线前要的那份可能缺了一截，等它给全了丢掉再问
            self.again = self.torn = True
        else:
            self._round()

    def refresh(self, later: bool = False) -> None:
        """查一轮：全部挂单，再是成交明细。只看，不绑定别人的单。

        挂单的回话不带编号，所以一轮查完才查下一轮，不然上一份的「给全了」会配上刚清空的名单，把活着的单全当成没了。
        正在查就不再要；later 是要在此刻以后重新查的，查完这一轮接着查。
        """
        if not self.phase:
            self._round()
        elif later:
            self.again = True

    def _round(self) -> None:
        self.again = self.torn = False
        self._wait("orders")
        self.round, self.listed_at = self.turn, self.since
        self.mine, self.alive_ids, self.others, self.held = set(), set(), {}, {}
        self.t.listing = {}
        self.client.reqAllOpenOrders()

    def _wait(self, phase: str) -> int:
        """开始等这一步。挂单以外的都带编号，以前那份晚到的不算。"""
        self.phase, self.since = phase, self.t.now()
        if phase == "held":
            self.held_at = self.since
        self.rid = self._next(phase) if phase in ("execs", "held") else 0
        return self.rid

    def prove(self) -> int:
        """留仓撤完后、平仓前后，从现在起重新查一轮挂单、成交、持仓，给全了叫 Trader.on_proof。返回这是第几次。"""
        self.turn += 1
        self.refresh(later=True)
        return self.turn

    def stalled(self) -> bool:
        """有一步一直没给全。同一条连接上再问，会和旧的回话混在一起，要断开重来。"""
        late = bool(self.phase) and self.t.now() - self.since > self.patience
        self.slips += late and self._hurry()
        return late

    @property
    def patience(self) -> float:
        return min(LOST, RUSH * 2**self.slips) if self._hurry() else LOST

    def _closing(self) -> bool:
        return any(r.job and r.running and not r.kept for r in self.t.runners.values())

    def _hurry(self) -> bool:
        """有计划在平仓、有单子要查清，等着用。平时的超时不算进它的次数。"""
        return self._closing() or any((o.missing or o.unsure) and not o.done and o.state == "live" for o in self.t.orders.values())

    def _done(self, what: str, rid: int = 0) -> None:
        if not self.up or what in ("orders", "execs", "held") and (what != self.phase or rid != self.rid):  # 上一条连接、上一份晚到的
            return
        if what == "orders" and self.torn:
            return self._round()
        first = what in self.missing
        self.missing.discard(what)
        if what == "orders":  # 刚成交的单已经不在挂单里。再要一份成交，看过了才对账，不然会当成被撤、重复平仓
            self.missing.add("execs")
            f = ExecutionFilter()
            f.clientId = self.t.venue.client_id
            self.client.reqExecutions(self._wait("execs"), f)
        elif what == "execs":
            self.t.on_snapshot(self.mine, self.others, self.listed_at)
            if self.round > self.proved:
                self.client.reqPositionsMulti(self._wait("held"), self.client.accounts[0], "")
            else:
                self._wait("")
                self.slips = self.slips if self._closing() else 0
        elif what == "held":
            self.client.cancelPositionsMulti(rid)
            self._wait("")
            self.proved, self.slips = self.round, 0
            self.t.on_proof(self.round, self.alive_ids, self.held)
        if first and not self.missing:
            self.t.on_synced()
        if not self.phase and self.again:
            self._round()

    def fresh_id(self) -> None:
        self.client.reqIds(-1)

    def place(self, o: Any, r: Any, transmit: bool = True) -> None:
        c = Contract()
        c.conId, c.symbol, c.secType, c.currency = r.con_id, r.plan["symbol"].replace(".", " "), r.sec_type, "USD"
        c.exchange = "CME" if r.sec_type == "FUT" else "SMART"
        account = self.client.accounts[0] if self.client.accounts else ""
        x = order_of(o, account, transmit, self.client.serverVersion())
        self.t.store.log(o.oid, "place", {"ref": o.ref, "side": x.action, "qty": o.qty, "type": o.type, "price": o.price, "trigger": o.trigger, "filled": o.filled, "end": o.until or o.after})
        self.client.placeOrder(o.oid, c, x)

    def cancel(self, o: Any) -> None:
        self.t.store.log(o.oid, "cancel", {"ref": o.ref, "perm": o.perm, "by": self.t.who(o)})
        self.client.cancelOrder(o.oid, OrderCancel())

    def resolve(self, plan: dict[str, Any], then: Any) -> None:
        """查合约编号和最小变动。then(编号, 类型, 最小变动, 出错说明)。"""
        self.client.reqContractDetails(self._next("contract", then), contract_of(plan))

    def watch(self, symbol: str, con_id: int, sec_type: str) -> None:
        if symbol in self.watching:
            return
        c = Contract()
        c.conId, c.exchange = con_id, "CME" if sec_type == "FUT" else "SMART"
        ids = [self._next(k, symbol) for k in ("quote", "bars", "minutes")]
        self.watching[symbol] = ids
        self.client.reqMktData(ids[0], c, "", False, False, [])
        self.client.reqRealTimeBars(ids[1], c, 5, "TRADES", False, [])
        self.client.reqHistoricalData(ids[2], c, "", "2 D", "1 min", "TRADES", 0, 2, False, [])

    def unwatch(self, symbol: str) -> None:
        ids = self.watching.pop(symbol, None)
        self.asking.update((i, ("old", "")) for i in ids or ())  # 晚到的回话不再当真；号留着，免得被认成单号
        if ids and self.alive():
            self.client.cancelMktData(ids[0])
            self.client.cancelRealTimeBars(ids[1])

    # ---------- 盈透那边来的，在读取线程里，只排队 ----------
    def managedAccounts(self, accountsList: str) -> None:  # noqa: N802, N803
        self.client.accounts = [a.strip().upper() for a in accountsList.split(",") if a.strip()]

    def nextValidId(self, orderId: int) -> None:  # noqa: N802, N803
        self._put(self.t.on_next_id if self.up else self._hello, orderId)


    def connectionClosed(self) -> None:  # noqa: N802
        self._put(self._closed)

    def _closed(self) -> None:
        if not self.alive():  # 已经重新连上的，是上一条连接晚到的消息
            self.t.on_disconnected()

    def error(self, *args: Any, **kwargs: Any) -> None:
        self._put(self._error, *parse_ib_error(*args, **kwargs))

    def _masked(self, text: str) -> str:
        """盈透的话要写进日志和页面，去掉账户号。"""
        for account in self.client.accounts:
            text = text.replace(account, "***")
        return text

    def _error(self, rid: int, code: int, text: str) -> None:
        text = self._masked(text)
        if code == 326:
            self.fatal = f"客户端编号 {self.t.venue.client_id} 被占用，可能已经有一个在跑"
            self.client.disconnect()
        elif code == 1100:
            self.t.on_disconnected("Gateway 和盈透断开了")
        elif code in (1101, 1102) and self.up:
            for symbol in list(self.watching):
                self.unwatch(symbol)
            self.missing |= set(SYNC)  # 断的时候在别处平掉的，持仓不重新要就一直是旧数
            self.t.held.clear()
            self.t.on_connected(self.t.next_id)
            self._ask_all()
        elif rid in self.t.orders:
            self.t.on_error(rid, code, text)
        elif rid in self.asking:
            what, key = self.asking[rid]
            if what == "contract":
                key(0, "", 0.0, f"找不到这只：{text}"[:120])
            elif what in ("execs", "held"):
                log.warning("核对时盈透报错 %s %s", code, text)
            elif what in ("quote", "bars", "minutes") and not 2100 <= code < 2200 and key in self.t.feeds:
                msg = f"行情：{code} {text}"[:120]
                if what == "quote":
                    self.t.feeds[key].quote_error = msg
                self.t.feeds[key].error = msg
                log.warning("%s 行情 %s %s", key, code, text)
        elif code not in (2104, 2106, 2107, 2108, 2119, 2158):
            log.info("盈透 %s %s %s", rid, code, text)

    def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802, N803
        if getattr(order, "whatIf", False):  # 只是有人在问保证金，不是挂单
            return self._put(self.t.saw_id, int(orderId))
        self._put(self._open_order, int(orderId), int(order.clientId), int(order.permId), int(contract.conId),
                  int(order.totalQuantity), _set(order.auxPrice), _set(order.lmtPrice), str(orderState.status), str(order.ocaGroup or ""), str(orderState.rejectReason or ""),
                  str(order.goodTillDate or ""), str(order.goodAfterTime or ""))  # fmt: skip

    def _open_order(self, oid: int, client: int, perm: int, con_id: int, qty: int, trigger: float, price: float, status: str, group: str, why: str, gtd: str = "", gat: str = "") -> None:
        self.t.saw_id(oid)
        if client == self.t.venue.client_id and oid in self.t.orders:
            self.mine.add(oid)
            if status not in ("Cancelled", "ApiCancelled", "Filled"):
                self.alive_ids.add(oid)
            if self.t.odd(oid, perm, con_id):
                return
            o = self.t.orders[oid]
            text = gat if o.after else gtd
            if o.moving:  # 改过截止的，盈透回的原话留一份
                self.t.store.log(oid, "end", {"ref": o.ref, "want": o.until or o.after, "got": text, "status": status})
            self.t.on_order(oid, status, 0, qty, trigger, price, group, perm, self._masked(why), _end(text))
        elif status not in ("Cancelled", "ApiCancelled", "Filled", "Inactive"):
            self.others[perm or -oid] = {"con_id": con_id, "client": client}

    def openOrderEnd(self) -> None:  # noqa: N802
        self._put(self._done, "orders")

    def orderStatus(self, orderId, status, filled, remaining, avgFillPrice, permId, parentId, lastFillPrice, clientId, whyHeld, mktCapPrice) -> None:  # noqa: N802, N803
        if clientId == self.t.venue.client_id:
            self._put(self._status, int(orderId), str(status), int(filled), int(permId), int(remaining))

    def _status(self, oid: int, status: str, filled: int, perm: int, left: int) -> None:
        if oid not in self.t.orders or not self.t.odd(oid, perm):
            self.t.on_order(oid, status, filled, perm=perm, total=filled + left)

    def execDetails(self, reqId, contract, execution) -> None:  # noqa: N802, N803
        e = execution
        if int(e.clientId) == self.t.venue.client_id:
            side = 1 if str(e.side).upper() in ("BOT", "BUY") else -1
            self._put(self._exec, int(e.permId or 0), int(contract.conId), int(e.orderId), str(e.execId), side, int(e.shares), float(e.price), exec_ts(e.time))

    def _exec(self, perm: int, con_id: int, oid: int, *more: Any) -> None:
        if oid in self.t.orders and self.t.odd(oid, perm, con_id):
            return self.t.runners[self.t.orders[oid].plan_id].trouble("有一笔成交和盈透对不上，没记账，请核对")
        self.t.on_exec(oid, *more)

    def execDetailsEnd(self, reqId) -> None:  # noqa: N802, N803
        self._put(self._done, "execs", int(reqId))

    def commissionAndFeesReport(self, report) -> None:  # noqa: N802, N803
        fee = float(report.commissionAndFees)
        if 0 <= fee < 1e6:
            self._put(self.t.on_fee, str(report.execId), fee)

    def position(self, account, contract, position, avgCost) -> None:  # noqa: N803
        self._put(self.t.on_position, int(contract.conId), int(position))

    def positionEnd(self) -> None:  # noqa: N802
        self._put(self.t.on_positions)
        self._put(self._done, "positions")

    def positionMulti(self, reqId, account, modelCode, contract, pos, avgCost) -> None:  # noqa: N802, N803
        self._put(self._held, int(reqId), int(contract.conId), int(pos))

    def _held(self, rid: int, con_id: int, qty: int) -> None:
        if self.phase == "held" and rid == self.rid:
            self.held[con_id] = qty

    def positionMultiEnd(self, reqId) -> None:  # noqa: N802, N803
        self._put(self._done, "held", int(reqId))

    def accountSummary(self, reqId, account, tag, value, currency) -> None:  # noqa: N802, N803
        try:
            self._put(self.t.account.__setitem__, str(tag), float(value))
        except ValueError:
            pass

    def accountSummaryEnd(self, reqId) -> None:  # noqa: N802, N803
        self._put(self._done, "account")

    def contractDetails(self, reqId, contractDetails) -> None:  # noqa: N802, N803
        self.found.setdefault(reqId, []).append(contractDetails)

    def contractDetailsEnd(self, reqId) -> None:  # noqa: N802, N803
        self._put(self._resolved, reqId)

    def _resolved(self, rid: int) -> None:
        got = {d.contract.conId: d for d in self.found.pop(rid, [])}
        ask = self.asking.pop(rid, None)
        if not ask:  # 断线前问的，重连后才轮到，不算
            return None
        then = ask[1]
        if len(got) != 1:
            return then(0, "", 0.0, "找不到这只" if not got else "对应不止一只，分不清")
        d = next(iter(got.values()))
        tick = 0.25 if d.contract.symbol == "MNQ" else max(0.01, float(d.minTick or 0.01))
        then(int(d.contract.conId), str(d.contract.secType), tick, "")

    def _symbol(self, rid: int) -> str:
        return self.asking.get(rid, ("", ""))[1]

    def marketDataType(self, reqId, marketDataType) -> None:  # noqa: N802, N803
        self._put(self._kind, reqId, int(marketDataType))

    def _kind(self, rid: int, kind: int) -> None:
        if f := self.t.feeds.get(self._symbol(rid)):
            if f.kind != kind:
                f.trades.clear()
                if f.kind == 3:  # 离开延迟行情时清掉旧延迟价，避免经 0 再切回 1 后残留
                    f.bar_at = f.bid = f.ask = f.price = 0.0
                f.kind = kind

    def tickPrice(self, reqId, tickType, price, attrib) -> None:  # noqa: N802, N803
        t = int(tickType)
        if t > 4 and 3 not in self.t.venue.kinds:  # 66–68 是延迟的，实盘不看
            return
        if kind := {1: "bid", 2: "ask", 4: "trade", 66: "bid", 67: "ask", 68: "trade"}.get(t):
            self._put(self._tick, reqId, kind, float(price), 1 if t <= 4 else 3)

    def _tick(self, rid: int, kind: str, price: float, md_kind: int = 0) -> None:
        symbol = self._symbol(rid)
        if f := self.t.feeds.get(symbol):
            if price > 0 and md_kind == 1:
                if f.kind == 0:
                    f.kind = 1
                f.quote_error = ""
            f.quote(kind, max(0.0, price), self.t.now())
            if kind == "trade" and price > 0 and md_kind == 1 and f.kind == 1:
                self.t.on_trade_tick(symbol, price)

    def realtimeBar(self, reqId, time, open_, high, low, close, volume, wap, count) -> None:  # noqa: A002, N802, N803
        self._put(self._bar, reqId, int(time), *(float(x) for x in (open_, high, low, close, volume, wap)))

    def _bar(self, rid: int, *bar: Any) -> None:
        if (symbol := self._symbol(rid)) in self.t.feeds:
            self.t.on_bar(symbol, *bar)

    def historicalData(self, reqId, bar) -> None:  # noqa: N802, N803
        self.rows.setdefault(reqId, []).append([int(bar.date), *(float(x) for x in (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.wap))])

    def historicalDataEnd(self, reqId, start, end) -> None:  # noqa: N802, N803
        self._put(self._minutes, reqId)

    def _minutes(self, rid: int) -> None:
        symbol, now = self._symbol(rid), self.t.now()
        since = day_open(symbol, int(now))
        rows = [r for r in self.rows.pop(rid, []) if r[0] >= since and r[0] + 60 <= now]
        if symbol in self.t.feeds:
            self.t.on_minutes(symbol, rows)
