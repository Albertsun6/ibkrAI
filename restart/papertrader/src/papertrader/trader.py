"""总管：记账、行情、对账、用户的指令。不直接碰网络，网络由 gateway.Gateway 做；测试时换成假的。"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ibkr_engine.grid.auto_trade import halted, session_error
from ibkr_engine.grid.paper import IDLE
from ibkr_engine.us_session import session_status
from papertrader import back, closing, guard, keep
from papertrader.afford import Gate
from papertrader.pnl import summary
from papertrader.runner import EDITABLE, GIVE_UP, LATE, NAMES, STUBBORN, TRIES, Fill, Order, Runner, cross_price

log = logging.getLogger("papertrader")
DELAYED = 3         # 盈透的延迟行情，晚 10 到 15 分钟，只在模拟盘用
STALE = 15          # 行情多久没动静算过期
CUSHION_STOP, CUSHION_BACK, CUSHION_FLAT = 0.10, 0.15, 0.05
GONE_STATES = ("Cancelled", "ApiCancelled", "Inactive")
QUIET = {202, 10147, 135, 161, 10148, 399, 404}  # 撤单的回话和提示，不是拒单
TEAR_WAIT = 3       # 撤掉没改成的到点单后，等几秒看同组的有没有跟着没
APART = 2           # 平仓时，两份名单隔多久都没有它，才算没了
GIVE = 30           # 名单里没有、撤单也没回话的平仓单，等多久才算没了：真没了的话盈透会马上回「找不到」
OFF_WAIT = 5        # 持仓和盈透对不上，忍几秒（成交和持仓的消息不是同时到）


def reason(code: int, text: str) -> str:
    """盈透给的原因，给人看。保证金不够的说清差多少，中文、英文界面都认。"""
    sums = re.findall(r"\[([\d.,]+) ([A-Z]{3})\]", text)
    if len(sums) == 2 and sums[0][1] == sums[1][1] and ("保证金" in text or "margin" in text.lower()):
        have, need = (float(x.replace(",", "")) for x, _ in sums)
        if need > have:
            unit = "美元" if sums[0][1] == "USD" else sums[0][1]
            return f"保证金不够，差 {need - have:,.0f} {unit}（要 {need:,.0f}，有 {have:,.0f}）"
    return f"{code} {text}"[:120]


@dataclass
class Feed:
    con_id: int = 0
    sec_type: str = "STK"
    tick: float = 0.01
    minutes: list[list[float]] = field(default_factory=list)  # ts o h l c v wap
    recent: list[tuple[float, float, float, float]] = field(default_factory=list)  # 近 35 分钟的 5 秒线：ts h l v
    last: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    kind: int = 0       # 1 实时，3 延迟；其余不算
    bar_at: float = 0.0
    error: str = ""
    quote_error: str = ""
    points: list[float] = field(default_factory=list)
    times: list[int] = field(default_factory=list)  # 和 points 一一对应
    trades: list[float] = field(default_factory=list)  # 延迟行情没有现成的 5 秒线，用这几秒的成交价拼
    price: float = 0.0
    tick_at: float = 0.0
    made: int = 0       # 拼到哪一根

    def forget(self) -> None:
        """退订了：留着的分钟线和报价会过时，下次再做这只时不能用。"""
        self.minutes, self.trades, self.bid, self.ask, self.price = [], [], 0.0, 0.0, 0.0

    def quote(self, kind: str, price: float, now: float) -> None:
        self.tick_at = now
        if kind != "trade":
            setattr(self, kind, price)
        elif price:
            self.price = price
            self.trades.append(price)


def same_contract(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """还是不是同一个合约。期货换月也算换了。"""
    return (a["symbol"], a.get("contract") or "") == (b["symbol"], b.get("contract") or "")


class Trader:
    def __init__(self, store: Any, clock: Any = time.time, venue: Any = guard.PAPER) -> None:
        self.store, self.now, self.venue = store, clock, venue
        self.gw: Any = None
        self.runners: dict[str, Runner] = {}
        self.orders: dict[int, Order] = {}
        self.seen: dict[str, tuple[int, int]] = {}      # 成交编号 → (单号, 数量)
        self.next_id = 1
        self.renumber_until = 0.0                       # 单号撞了，等新号，先不发
        self.renumbers: list[float] = []
        self.feeds: dict[str, Feed] = {}
        self.held: dict[int, int] = {}                  # 盈透那边的持仓：合约 → 数量
        self.asked = 0.0        # 上次为漏报的单再要名单是什么时候
        self.span: dict[int, tuple[int, int]] = {}      # 持仓减去自己的净成交，上次核对准以后报来过的最小、最大
        self.told: dict[int, float] = {}                # 收到持仓是什么时候
        self.traded: dict[int, float] = {}              # 最近一笔成交发生在什么时候
        self.others: dict[int, dict[str, Any]] = {}     # 盈透那边不是自己的挂单：永久编号 → 合约、来源
        self.account: dict[str, float] = {}
        self.connected = False
        self.synced = False                             # 连上后对过账了
        self.error = ""
        self.outbox: list[tuple[str, Order]] = []
        self.off_since: dict[str, float] = {}
        self.heard = 0.0                                # 最近一次收到盈透的消息
        self.gap = (0.0, 0.0)                           # 最近一次很久没消息：从什么时候到什么时候
        self.stops: dict[int, int] = {}                 # 这次连上后盈透报过还活着的单 → 一共几股
        self.listing: dict[int, int] = {}               # 正在要的这一份挂单里的
        self.minds: list[str] = []                      # 实盘：现在管着哪几条
        self.epoch = 0                                  # 第几次连上，断线前问来的不能再用
        self.afford = Gate(self)
        self.latest: Callable[[dict[str, Any]], dict[str, Any] | None] = lambda p: p  # 这条计划现在的样子，没了就是 None，App 接上

    # ---------- 给 Runner 和 guard 用的 ----------
    @property
    def ready(self) -> bool:
        return self.connected and self.synced

    def last(self, symbol: str) -> float:
        f = self.feeds.get(symbol)
        return f.last if f and self.now() - f.bar_at < STALE else 0.0

    def feed_error(self, symbol: str) -> str:
        f = self.feeds.get(symbol) or Feed()
        if any(r.ats and r.running and r.plan["symbol"] == symbol for r in self.runners.values()) and f.kind != 1:
            return "24/7 实时行情中断，当前无服务器端止损保护"
        if self.now() - f.bar_at >= STALE:
            return "行情没动静"
        if f.kind not in self.venue.kinds:
            return "行情不是实时的" if f.kind == DELAYED else "拿不到行情"
        return ""

    def frozen(self, r: Runner) -> str:
        """实盘拿不到现价时：不凭旧价发新单，已经挂在盈透的都留着。返回原因。"""
        if not self.venue.keeps:
            return ""
        return self.feed_error(r.plan["symbol"]) if self.ready else "断线"

    def max_qty(self, r: Runner) -> int:
        return self.venue.most(r.plan, r.sec_type)

    def pos_of(self, o: Order) -> int:
        r = self.runners[o.plan_id]
        if o.book == "flat":
            return sum(r.pos.get(k, 0) for k in r.books(r.job.what if r.job else "all"))
        return r.pos.get(o.book, 0)

    def net_liq(self) -> float:
        return self.account.get("NetLiquidation", 0.0)

    def _value(self, r: Runner, qty: int, price: float) -> float:
        return abs(qty) * price * (2 if r.sec_type == "FUT" else 1)

    def taken(self, r: Runner, side: int, skip: int = 0) -> int:
        """这个方向已经占了多少股：手里的，加上还挂着的进场单。"""
        return sum(max(0, v * side) for v in r.pos.values()) + sum(x.left for x in r.open(self) if x.kind == "entry" and x.side == side and x.oid != skip)

    def room_error(self, o: Order) -> str:
        """进场单：不超过计划的股数，全部计划加起来不超过净值的 2 倍。"""
        r = self.runners[o.plan_id]
        if not r.running or r.holds or r.job:
            return "现在不开新仓"
        if self.now() >= r.plan["end_ts"]:
            return "已经到截止时间"
        if self.taken(r, o.side, o.oid) + o.left > r.plan["shares"]:
            return "超过这条计划的股数"
        nav = self.net_liq()
        if nav <= 0:
            return "还不知道账户净值"
        if self.venue.name == "live":
            return ""  # 用户 2026-12-29 定：做多大由确认框里的数说了算，够不够由盈透判断
        total = 0.0
        for x in self.runners.values():
            if not x.running:
                continue
            up = down = 0.0
            for q in x.pos.values():
                v = self._value(x, q, self.last(x.plan["symbol"]) or x.plan["high"])
                up, down = (up + v, down) if q > 0 else (up, down + v)
            for y in x.open(self):
                if y.kind == "entry":
                    v = self._value(x, y.left, y.price)
                    up, down = (up + v, down) if y.side > 0 else (up, down + v)
            total += max(up, down)  # 两个方向不会同时占着，按大的那头算
        if total > nav * guard.MAX_LEVERAGE:
            return "总仓位会超过净值的 2 倍"
        return ""

    def new(self, r: Runner, kind: str, book: str, side: int, qty: int, price: float, **more: Any) -> Order:
        oid = self.next_id
        self.next_id += 1
        ref = f"HTAT{r.plan['num']}-{oid}-{kind}"
        o = Order(oid, r.plan["plan_id"], kind, book, side, int(qty), price, ref, r.con_id, born=self.now(), changed=self.now(), size=int(qty), **more)
        o.rev = r.rev
        self.orders[oid] = o
        return o

    def send(self, *orders: Order) -> None:
        self.outbox.extend(("place", o) for o in orders)

    def change(self, o: Order, **new: Any) -> None:
        if o.ending or o.blocked(self.now()) or o.state != "live" or all(getattr(o, k) == v for k, v in new.items()):
            return
        if was := {k: getattr(o, k) for k in new if k != "qty"}:  # 数量以盈透报回来的为准
            o.before = {**was, **(o.before or {}), **{k: v for k, v in was.items() if k in ("until", "after")}}  # 时间是确认过一次才改下一次的
            if o.retimed and new.keys() & {"until", "after"}:
                o.seen = 0
        elif o.before is None:
            o.before = {}
        for k, v in new.items():
            setattr(o, k, int(v) if k == "qty" else v)
        o.changed = o.amended = self.now()
        if new.keys() & {"until", "after"}:
            o.timed = self.now()
        self.outbox.append(("place", o))

    def crowded(self) -> bool:
        """这一秒发得够多了，新的进场单（一组四张）下一拍再挂。网格开始时几格一起挂、一起成交，不分开一下能有八十多条。"""
        return self.gw.client.recent() + len(self.outbox) + 4 > guard.CROWD

    def cancel(self, o: Order) -> None:
        if o.done or o.ending and (self.now() - o.asked < 5 or o.unfound) or o.state == "dead" and self.runners[o.plan_id].job:
            return
        o.ending, o.asked = True, self.now()
        self.outbox.append(("cancel", o))

    def closable(self, r: Runner, net: int) -> int:
        """盈透那边同方向实际有多少。成交以后持仓消息还没来过，信自己的账。"""
        have = self.held.get(r.con_id, 0)
        if have == r.net or self.told.get(r.con_id, 0.0) < self.traded.get(r.con_id, 0.0) or self.now() - self.off_since.get(r.plan["plan_id"], self.now()) < OFF_WAIT:
            return abs(net)
        return min(abs(net), abs(have)) if have * net > 0 else 0

    def late(self, symbol: str) -> bool:
        f = self.feeds.get(symbol)
        return f is not None and f.kind == DELAYED

    def cross(self, r: Runner, side: int, wider: int = 0) -> float:
        f = self.feeds.get(r.plan["symbol"])
        old = f is not None and (f.kind == DELAYED or self.now() - f.bar_at >= STALE)  # 行情停了，报价也是旧的
        return cross_price(side, f.bid, f.ask, f.last, r.tick, old, wider) if f else 0.0

    def flush(self) -> None:
        """先把账落盘，再真的发。这样发出去的每一张单，重启后都认得。"""
        for _ in range(10):
            if not self.outbox:
                return
            box, self.outbox = self.outbox, []
            self.store.save(self)
            for what, o in box:
                r = self.runners[o.plan_id]
                if what == "cancel" and r.kept and o.alien:
                    continue
                if what == "place" and r.kept:
                    keep.drop(self, o)
                    continue
                if what == "place" and o.kind == "entry" and o.state == "new" and (r.holds or r.job or self.frozen(r)):  # 排队时刚好停了开仓
                    self._unsent(o)
                    continue
                try:
                    if what == "cancel":
                        self.gw.cancel(o)
                    elif not o.done and o.state != "dead":
                        self.gw.place(o, r, transmit=not o.chained)
                except guard.Refused as exc:
                    log.warning("没发：%s %s", o.ref, exc)
                    if what == "place" and o.state == "new":
                        self._unsent_group(o)
                        r.hold_off(self, o)
                    elif what == "place" and o.retimed:
                        self._not_moved(o, str(exc), self.gw.alive())  # 刚断线的不算被拒，连上再改
                        continue
                    elif what == "place":
                        self._undo(o)
                    if not r.kept:  # 留仓只有撤单，断线时没撤成，连上接着撤
                        r.trouble(str(exc))
        self.store.save(self)

    @staticmethod
    def _undo(o: Order) -> None:
        """改单没成，盈透那边还是原来的。"""
        for k, v in (o.before or {}).items():
            setattr(o, k, v)
        o.before, o.refused = None, True

    def _not_moved(self, o: Order, why: str, final: bool = True) -> None:
        """截止时间没改成，盈透那边还是旧的。final：不再试，由 Runner 撤掉换新的，不用停开新仓。"""
        log.warning("%s 截止没改成：%s", o.ref, why)
        self.store.log(o.oid, "not_moved", {"ref": o.ref, "end": o.until or o.after, "why": why, "final": final})
        self._undo(o)
        o.refused, o.stuck, o.rev = False, self.now() if final else 0.0, -1
        if o.parent:
            self.orders[o.parent].rev = -1  # 整组重新看一遍

    def _renumber(self) -> bool:
        """问盈透要新号。一分钟里换了好几次还撞，就不是这个原因，照被拒处理。"""
        now = self.now()
        if now >= self.renumber_until:
            self.renumbers = [x for x in self.renumbers if now - x < 60]
            if len(self.renumbers) >= 5:
                return False
            self.renumbers.append(now)
            self.renumber_until = now + 2
            self.gw.fresh_id()
        return True

    def on_next_id(self, next_id: int) -> None:
        self.next_id, self.renumber_until = max(self.next_id, next_id), 0.0

    def saw_id(self, oid: int) -> None:
        """别的程序用过的单号，新单号要比它大。高出太多的当坏数。"""
        self.next_id = max(self.next_id, oid + 1 if oid < self.next_id + 10_000 else 0)

    def _unsent_group(self, o: Order) -> None:
        self._unsent(self.orders[o.parent] if o.parent else o)
        if o.parent:  # 进场单已经交过去、还没放行，撤掉
            self.orders[o.parent].state, self.orders[o.parent].ending = "new", False
            self.cancel(self.orders[o.parent])

    def _unsent(self, o: Order) -> None:
        for x in (o, *(g for g in self.orders.values() if g.parent == o.oid)):
            x.state, x.ending = "dead", True

    # ---------- 盈透来的消息 ----------
    def on_connected(self, next_id: int) -> None:
        back.returned(self)
        self.connected, self.synced, self.error, self.epoch = True, False, "", self.epoch + 1
        log.info("连上了 Gateway")
        for r in self.runners.values():
            if r.kept:
                r.kept["turn"] = 0  # 上一条连接、上次运行查的不算
            closing.doubt(self, r, 0)
        for o in self.orders.values():
            o.pulled, o.asked = 0.0, 0.0 if o.ending else o.asked  # 撤单可能没送到：重新撤，重新计时
            o.unfound, o.unsure, o.heard = 0, 0, 0.0  # 连上先全部查一遍，上次等的那一轮不会再来了。missing 留着：断线前后两份名单都没有，就是没了
        self.span.clear()
        self.next_id = max(self.next_id, next_id)

    def on_disconnected(self, why: str = "", own: bool = False) -> None:
        """own：对账卡住，自己断开重来的。"""
        back.broke(self, own)
        if self.connected:
            log.warning("断线：%s", why or "和 Gateway 断开了")
        self.connected = self.synced = False
        self.error = why or "和 Gateway 断开了"
        for f in self.feeds.values():
            f.bar_at, f.bid, f.ask, f.price = 0.0, 0.0, 0.0, 0.0
            f.trades.clear()

    def on_order(self, oid: int, status: str, filled: int, qty: int = 0, trigger: float = 0.0, price: float = 0.0, group: str = "", perm: int = 0, why: str = "", end: int = 0, total: int = 0) -> None:
        o = self.orders.get(oid)
        if o is None:
            return
        o.perm, o.why = o.perm or perm, o.why or why  # 永久编号认第一次的，对不上的见 odd
        if status != o.status:
            o.status = status
            gone = {"by": "合天" if o.ending else "盈透或别处", "why": o.why} if status in GONE_STATES else {}
            self.store.log(oid, "status", {"ref": o.ref, "perm": o.perm, "status": status, "filled": filled, **gone})
        if status == "PendingCancel":  # 别处在撤，不能再当止损还在
            back.unsure(self, oid)
        if filled > o.ib_filled:
            o.ib_filled, o.changed = filled, self.now()
        o.group = group or o.group
        r = self.runners[o.plan_id]
        if r.kept:
            o.qty = max(o.qty, qty, total)  # 账上的数可能比盈透小（刚改小被拒、部分成交时报小的），按小的算会当成做完、漏撤
        if status in (("PreSubmitted", "Submitted", "PendingSubmit", "PendingCancel") if r.kept else ("PreSubmitted", "Submitted")) and o.state == "dead" and (o.lost or r.kept) and o.filled < o.qty:  # 没回音的单又冒出来了
            log.warning("%s 晚到了", o.ref)
            o.state, o.lost, o.ending = "live", False, bool(r.kept) and o.ending
            if r.kept:
                if not r.running:
                    keep.back(r)
            elif not o.parent:  # 附带的留给 _protect 决定留不留
                self.cancel(o)
        elif status in ("PreSubmitted", "Submitted") and o.state != "dead":
            back.reported(self, o, qty or total)
            if o.state == "new":
                log.info("%s 盈透收下了 %s", o.ref, status)
            o.state, o.heard, o.missing = "live", self.now(), False
            if qty and not o.ending and (o.unsure or self.now() - o.changed > 1):
                o.shrunk = self.now() if qty < o.qty else o.shrunk
                o.qty = qty  # 同一组的另一张成交后，盈透会自己改数量
            if qty and o.unsure and not o.after and price:  # 改没改成说不准的，价也以盈透报的为准，再和计划比
                o.price, o.trigger = price, trigger
            self._heard(o, end)
            blind = o.after and not end and not o.seen and not (o.parent and self.orders[o.parent].left)  # 手里的到点单读不出时间：没报错就当改好了
            if qty and o.before is not None and self.now() - (o.timed if o.retimed else o.amended) > 5 and (blind or not o.moving and (o.after or abs(price - o.price) + abs(trigger - o.trigger) < 1e-6)):
                o.before, o.busy = None, int(bool(o.busy) and self.held.get(o.con_id, 0) != r.net)  # 盈透那边已经是改过的样子，以后再报错就和这次改单无关；持仓还对不上的先别改大
        elif status in GONE_STATES and o.state == "dead":
            o.unlisted = False
        elif status in GONE_STATES:
            self._dead(o, o.why)
        self.runners[o.plan_id].sync(self)

    def _heard(self, o: Order, end: int) -> None:
        """盈透回报的截止时间，只管我们改过的单。"""
        was, sure = o.moving, bool(o.seen) and not o.moving and o.seen == (o.until or o.after)
        if not end or not (o.retimed or o.seen):
            return
        o.seen = end
        if was and not o.moving:  # 刚确认，观察期从这时算
            o.timed = self.now()
        elif sure and end != (o.until or o.after):  # 确认过又变回去了
            self._not_moved(o, "盈透那边的时间又变了")

    def on_error(self, oid: int, code: int, text: str) -> None:
        o = self.orders.get(oid)
        if o is None:
            return
        self.store.log(oid, "error", {"ref": o.ref, "perm": o.perm, "code": code, "text": text})
        why = reason(code, text)
        if o.retimed and not o.moving and self.now() - o.timed > 5:
            o.before = None  # 截止早改好了，这个错和它无关
        if code == 202 and o.kind == "entry" and not o.ending and re.search(r"(?:reason:|原因：)[\s:：]*[^\s:：]", text):  # Gateway 是中文界面时写「原因：」
            o.why = o.why or why
        if o.done:
            if o.state == "dead" and not o.ending and code not in QUIET and not 2100 <= code < 2200 or code == 202 and o.why == why:
                self._late_why(o, why)
        elif code in (10147, 135) and self.runners[o.plan_id].kept:  # 留仓时不当它没了，看过挂单列表才算
            self.gw.refresh(later=True)
        elif code in (10147, 135) and self.runners[o.plan_id].job or code in (10147, 135, 10148) and o.missing:  # 找不到不等于撤掉了，可能刚成交、消息还没到，重新查一轮再定
            o.unfound = self.gw.prove()
            if self.runners[o.plan_id].job:
                closing.doubt(self, self.runners[o.plan_id], o.unfound)
        elif code in (202, 10147, 135):         # 撤掉了 / 本来就不在了
            self._dead(o, o.why)
        elif code in (104, 161, 10148):         # 改不了、撤不了，多半是刚成交，等成交消息
            log.info("%s 改不了或撤不了 %s %s", o.ref, code, text)
        elif o.retimed and o.state == "live" and (code == 2102 or code not in (399, 404) and not 2100 <= code < 2200):
            end = o.until or o.after
            again, o.tried, o.again = code == 2102 and o.tried != end, end, self.now() + 2
            self._not_moved(o, why, not again)
            self.runners[o.plan_id].sync(self)
        elif code == 2102 and o.state == "live" and o.before is not None and not o.ending:
            self._busy(o)
        elif code in (399, 404, 2109, 2161) or 2100 <= code < 2200:
            log.info("%s 提示 %s %s", o.ref, code, text)
        elif code == 103 and o.state == "new" and self._renumber():  # 单号被手动下的单用过了，这张没进去，换号重发
            self._unsent_group(o)
        elif o.state == "new":
            o.why = o.why or why
            self._dead(o, o.why)
        elif o.before is None:                  # 没改过它，是盈透收下以后又出的事
            log.warning("%s 出错 %s", o.ref, why)
            o.why = why
            self.runners[o.plan_id].trouble(f"{NAMES[o.kind]}单出错：{why}")
        else:                                   # 改单没成，原来的单还在
            log.warning("%s 改单被拒 %s %s", o.ref, code, text)
            self._undo(o)
            self.runners[o.plan_id].trouble(f"改单被拒，点「恢复」再改一次：{code} {text}"[:120])

    def _busy(self, o: Order) -> None:
        """盈透还在处理上一次，这次没改。退回去，重新查一轮，再按那时的数量和计划重算，不照原样重发。"""
        self._undo(o)
        o.refused, o.rev, o.busy, o.again = False, -1, o.busy + 1, self.now() + 2
        o.unsure = self.gw.prove()
        closing.doubt(self, self.runners[o.plan_id], o.unsure)
        log.warning("%s 没改成，盈透还在处理上一次（第 %s 次）", o.ref, o.busy)
        if o.busy >= STUBBORN:
            o.refused = True
            r = self.runners[o.plan_id]
            r.trouble(f"{NAMES[o.kind]}单改了 {STUBBORN} 次都没成，" + ("撤了重来" if r.job else "点「恢复」再试"))

    def _late_why(self, o: Order, why: str) -> None:
        """盈透先说单子没了、后说原因。进场单和还没生效的附带单要补上，别的只记日志。"""
        r = self.runners[o.plan_id]
        log.warning("%s 的原因：%s", o.ref, why)
        o.why = why
        if r.running and (o.kind == "entry" or o.parent and not self.orders[o.parent].filled):
            r.on_dead(self, o, why)
        elif r.running and r.job and o.book == "flat":
            r.trouble(f"{NAMES[o.kind]}单被拒：{why}")

    def who(self, o: Order) -> str:
        """这张单是为什么撤的，写进日志。"""
        r = self.runners[o.plan_id]
        if r.job:
            return r.note or "平仓"
        return "用户点了停止" if "user" in r.holds else r.holds.get("trouble") or r.holds.get("feed") or "调整挂单"

    def _dead(self, o: Order, why: str) -> None:
        mine, o.state = o.ending, "dead"
        if o.stuck:
            o.again = self.now() + TEAR_WAIT
        if not mine and (why or o.kind == "entry"):
            log.warning("%s 没了：%s", o.ref, why or "盈透没给原因")
        r = self.runners[o.plan_id]
        if not mine and o.filled < o.qty and r.running:
            r.on_dead(self, o, why)
        else:
            r.sync(self)

    def on_position(self, con_id: int, qty: int, sure: bool = False) -> None:
        """sure：刚核对准的。平时推来的可能是旧的，分不清算没算进刚才的成交，几次的都记着。"""
        off = qty - self.swing(con_id)
        lo, hi = self.span.get(con_id, (off, off))
        if sure or self.now() - self.told.get(con_id, 0.0) > OFF_WAIT and not any(r.job for r in self.runners.values() if r.con_id == con_id):
            lo = hi = off
        self.held[con_id], self.told[con_id], self.span[con_id] = qty, self.now(), (min(lo, off), max(hi, off))

    def swing(self, con_id: int) -> int:
        """自己的单在这只上一共净成交了多少，盈透说了、明细没到的也算。"""
        return sum(o.side * o.sold for o in self.orders.values() if o.con_id == con_id)

    def have(self, con_id: int, side: int) -> int:
        """side 方向上至少还有多少：报过的持仓加上那以后自己又成交的，取最少的。持仓先到、成交后到时会少算，见 closing.room。"""
        lo, hi = self.span.get(con_id, (0, 0))
        return (lo if side > 0 else hi) + self.swing(con_id) if con_id in self.span else 0

    def on_positions(self) -> None:
        """持仓给全了，没提到的就是没有。"""
        for r in self.runners.values():
            self.told[r.con_id] = self.now()
            if r.con_id not in self.held:
                self.span[r.con_id] = (-self.swing(r.con_id),) * 2

    def on_exec(self, oid: int, exec_id: str, side: int, qty: int, price: float, ts: float) -> None:
        if exec_id in self.seen:
            return
        o = self.orders.get(oid)
        if o is None:
            return
        r = self.runners[o.plan_id]
        stem = exec_id.rsplit(".", 1)[0]
        if any(k.rsplit(".", 1)[0] == stem for k in self.seen):
            r.trouble("盈透更正过成交，请核对")
            self.seen[exec_id] = (oid, qty)
            return
        self.seen[exec_id] = (oid, qty)
        self.traded[r.con_id] = max(self.traded.get(r.con_id, 0.0), ts)
        kind = {"solo": "stop", "guard": "stop", "clock": "close"}.get(o.kind, o.kind)
        f = Fill(ts, exec_id, side, qty, price, kind, o.book.startswith("g"), oid=o.oid, got=self.now())
        r.on_fill(self, o, f)

    def on_fee(self, exec_id: str, fee: float) -> None:
        for r in self.runners.values():
            for f in r.fills:
                if f.exec_id == exec_id:
                    f.fee = fee

    def on_snapshot(self, mine: set[int], others: dict[int, dict[str, Any]], at: float = 0.0) -> None:
        """盈透那边在 at 这一刻的全部挂单。自己账上有、那边没有的，算结束。"""
        self.others, at, self.stops = others, at or self.now(), dict(self.listing)
        for o in list(self.orders.values()):
            if o.alien and o.perm in others and self.runners[o.plan_id].kept:  # 换了单号，还挂着
                continue
            r, sure = self.runners[o.plan_id], bool(o.unfound) and self.gw.round >= o.unfound
            closes = bool(r.job) and not r.kept
            over = not r.running and not r.kept
            if (closes or over) and o.state == "dead" and o.unlisted and o.oid in self.gw.alive_ids:  # 以前的名单漏报了，其实还在
                o.state, o.ending, o.lost, o.unlisted = "live", False, False, False
                if over:  # 已经收工，没人管它了
                    self.store.tell(self.now(), r.plan["num"], True, f"AT{r.plan['num']} 收工后盈透还挂着一张{NAMES[o.kind]}单，正在撤，请核对")
            if over and o.state == "live" and o.oid in self.gw.alive_ids:
                self.cancel(o)
            if o.oid in mine:
                o.missing, o.pulled = False, 0.0
            elif not o.done and o.state == "live" and closes and not sure and not o.missing:  # 平仓时，光凭一份名单里没有不算没了：再查一轮
                if at > o.heard:  # 看盈透最近什么时候报过它，不看自己什么时候改过它：改一张早就没了的单，不能证明它还在
                    o.missing, o.missed = True, at
                    closing.doubt(self, r, self.gw.prove())
            elif not o.done and o.state == "live" and o.missing and not sure and (not o.pulled or at - o.pulled < GIVE if o.kind == "close" else 0 <= at - o.missed < APART):  # 前后脚的两份会一起漏，隔一会儿再要一份才算（tick 里）
                pass
            elif not o.done and o.state != "dead" and (sure or o.missing or at - o.changed > 5):
                o.unlisted, o.lost = True, o.state == "new"
                if o.lost:
                    log.warning("%s 发出去没回音", o.ref)
                    if closes and o.kind == "close":  # 先让止损补上，隔一会儿再发，越隔越久
                        r.job.losses += 1
                        r.job.retry_at = self.now() + min(60, 5 * 2 ** (r.job.losses - 1))
                    if o.kind == "entry" or o.book == "flat":
                        self.outbox.append(("cancel", o))
                self._dead(o, "盈透没回音" if o.lost and o.kind == "entry" else o.why if sure else "")
            if o.missing and o.kind == "close" and o.state == "live":  # 先撤：还在就撤掉，不在盈透会说找不到，都比光看名单准。两张平仓单都成交就反手了
                o.pulled = o.pulled or self.now()
                self.cancel(o)
            if sure:
                o.unfound = 0
        for x in others.values():
            if x["client"] == self.venue.client_id:
                for r in self.runners.values():
                    if r.running and r.con_id == x["con_id"]:
                        r.trouble("盈透那边有一张没记过账的单，请核对")

    def odd(self, oid: int, perm: int, con_id: int = 0) -> bool:
        """单号对得上、永久编号或合约对不上的：留仓时不碰它。"""
        o = self.orders[oid]
        if perm and o.perm and perm != o.perm or con_id and con_id != o.con_id:
            o.alien = True
        return o.alien and bool(self.runners[o.plan_id].kept)

    def on_proof(self, turn: int, alive: set[int], held: dict[int, int]) -> None:
        keep.proved(self, turn, alive, held)
        for o in self.orders.values():
            if o.unsure and turn >= o.unsure:
                o.unsure = 0
                if self.told.get(o.con_id, 0.0) < self.gw.held_at:  # 持仓的推送可能丢了，以刚问来的为准
                    self.on_position(o.con_id, held.get(o.con_id, 0))
        closing.proved(self, turn, held)

    def on_synced(self) -> None:
        """要的都到齐了。刚连上那次持仓是重新问来的，和账上不一样就是真不一样，不用再等几秒。"""
        fresh, self.synced = not self.synced, True
        if fresh:
            back.synced(self)
        for r in self.runners.values():
            just = any(abs(self.now() - f.ts) < OFF_WAIT for f in r.fills)  # 同步这几秒里刚成交的，持仓可能晚一步到
            if fresh and not just and self.held.get(r.con_id, 0) != r.net:
                self.off_since[r.plan["plan_id"]] = self.now() - OFF_WAIT - 1
            r.sync(self)

    # ---------- 行情 ----------
    def on_minutes(self, symbol: str, rows: list[list[float]]) -> None:
        f = self.feeds[symbol]
        first = rows[-1][0] if rows else 0
        f.minutes = rows + [m for m in f.minutes if m[0] > first]

    def on_trade_tick(self, symbol: str, price: float) -> None:
        """实时逐笔成交价到达时，立即检查 ATS 本机止损（防止同一根 5 秒线内穿价回弹漏触发）。"""
        for r in self.runners.values():
            if r.ats and r.running and r.plan["symbol"] == symbol:
                r._check_ats_stops(self, price, price)
                r._trigger_ats_scopes(self)
                r.sync(self)

    def on_bar(self, symbol: str, ts: int, o: float, h: float, lo: float, c: float, v: float, wap: float) -> None:
        """一根 5 秒线，ts 是起始时刻。"""
        f, end, v = self.feeds[symbol], ts + 5, max(0.0, v)
        f.last, f.bar_at, f.error, f.made = c, self.now(), "", max(f.made, end)
        f.trades.clear()
        minute = ts // 60 * 60
        if f.minutes and f.minutes[-1][0] == minute:
            m = f.minutes[-1]
            pv = m[6] * m[5] + wap * v
            m[2], m[3], m[4], m[5] = max(m[2], h), min(m[3], lo), c, m[5] + v
            m[6] = pv / m[5] if m[5] > 0 else c
        elif not f.minutes or f.minutes[-1][0] < minute:
            f.minutes.append([minute, o, h, lo, c, v, wap])
        f.recent = [x for x in f.recent if x[0] > ts - 35 * 60] + [(ts, h, lo, v)]
        if end % 60 == 0:
            f.points, f.times = (f.points + [c])[-160:], (f.times + [end])[-160:]
        for r in self.runners.values():
            if r.plan["symbol"] != symbol:
                continue
            closed = [m for m in f.minutes if m[0] + 60 <= end]
            if r.state == "待开" and end >= r.plan["start_ts"]:
                self._start(r, closed, c)  # 晚了一会儿才开始的，趋势看到现在为止
            elif r.running:
                if r.ats and f.kind == 1 and ts >= getattr(r, "edited_at", 0.0):
                    r._check_ats_stops(self, lo, h)
                if self.venue.brakes:
                    self._jump(r, f)
                r.step(self, end, h, lo, c, closed)

    def _delayed_bars(self) -> None:
        """延迟行情或 24/7 时段无 5 秒线时，用实时报价/成交拼成 5 秒线；15 秒没新报价就不拼。"""
        now = self.now()
        end = int(now) // 5 * 5
        ats = bool(session_status(datetime.fromtimestamp(now, UTC))["ats_only"])
        for symbol, f in self.feeds.items():
            if end <= f.made or now - f.tick_at >= STALE:
                continue
            has_ats = any(r.ats and r.running and r.plan["symbol"] == symbol for r in self.runners.values())
            if f.kind == DELAYED:
                if has_ats:
                    f.trades.clear()
                    continue  # ATS 无服务器端止损，绝不向其喂延迟行情
                if not f.price:
                    continue
                f.made, got, f.trades = end, f.trades or [f.price], []
                self.on_bar(symbol, end - 5, got[0], max(got), min(got), got[-1], 0.0, got[-1])
            elif (
                (ats or has_ats)
                and self.connected
                and f.sec_type == "STK"
                and not f.quote_error
                and f.kind == 1
                and now - f.bar_at >= 5
            ):
                got = list(f.trades)
                if not got:
                    mid = (f.bid + f.ask) / 2 if f.bid > 0 and f.ask > 0 else 0.0
                    px = f.price
                    if px > 0 and f.bid > 0 and f.ask > 0 and f.ask >= f.bid:
                        px = min(max(px, f.bid), f.ask)
                    px = px or mid
                    if px <= 0:
                        continue
                    got = [px]
                f.made, f.trades = end, []
                self.on_bar(symbol, end - 5, got[0], max(got), min(got), got[-1], 0.0, got[-1])

    def _jump(self, r: Runner, f: Feed) -> None:
        """5 分钟走完整个区间宽度，且成交量是前半小时平均的 3 倍以上：停开新仓。"""
        ts = f.recent[-1][0]
        near = [x for x in f.recent if x[0] > ts - 300]
        old = [x for x in f.recent if x[0] <= ts - 300]
        if len(old) < 60:
            return
        wide = max(x[1] for x in near) - min(x[2] for x in near)
        usual = sum(x[3] for x in old) / len(old)
        if wide >= r.plan["high"] - r.plan["low"] and sum(x[3] for x in near) / len(near) >= 3 * usual > 0:
            r.trouble("急涨急跌")

    # ---------- 开始前的检查 ----------
    def add(self, plan: dict[str, Any], con_id: int, sec_type: str, tick: float) -> Runner:
        r = Runner(dict(plan), con_id, sec_type, tick)
        self.runners[plan["plan_id"]] = r
        self.feeds.setdefault(plan["symbol"], Feed()).__dict__.update(con_id=con_id, sec_type=sec_type, tick=tick)
        return r

    @staticmethod
    def feed_for(r: Runner) -> Feed:
        return Feed(con_id=r.con_id, sec_type=r.sec_type, tick=r.tick)

    def start_error(self, r: Runner) -> str:
        p, f = r.plan, self.feeds[r.plan["symbol"]]
        if error := session_error(p):
            return error
        if not self.ready:
            return "开始时没连上 Gateway"
        if f.kind not in self.venue.kinds:
            return "行情不是实时的，不做" if f.kind == DELAYED else "拿不到行情，不做"
        if r.ats and f.kind != 1:
            return "24/7 时段需要实时行情才能保护止损，延迟行情不做"
        if error := self.venue.plan_error(p):
            return error
        n = self.held.get(r.con_id, 0)
        w = [x for x in self.others.values() if x["con_id"] == r.con_id]
        if n or w:
            return f"没清零：手里 {n}，挂单 {len(w)} 张"
        if any(x.running and x.con_id == r.con_id for x in self.runners.values()):
            return "同一只已经有一条在跑"
        nav = self.net_liq()
        if nav <= 0:
            return "还不知道账户净值"
        if self._cushion() < CUSHION_BACK:
            return "保证金余量不够"
        third = p["shares"] // 3
        if third > self.max_qty(r):
            return f"数量太大，每档不能超过 {self.max_qty(r):,}"
        if self.venue.name != "live" and self._value(r, p["shares"], p["high"]) > nav * guard.MAX_LEVERAGE:
            return "数量太大，超过净值的 2 倍"
        return ""

    def _start(self, r: Runner, minutes: list, price: float) -> None:
        now, row = self.now(), self.latest(r.plan)
        if row is not None:  # 计划两秒才看一次，开始前最后改的在这里跟上
            if not same_contract(row, r.plan):  # 换了标的，由 App 重新接
                return
            r.plan = row
            if row["start_ts"] > now:
                return
        late = now > r.plan["start_ts"] + LATE
        error = "已取消" if row is None else "过了开始时间，没有启动" if late else self.start_error(r)
        if error == "开始时没连上 Gateway" and now <= r.plan["start_ts"] + LATE:
            return
        if error:
            r.state, r.note = "没跑", error
            return
        r.begin(self, minutes, price)

    def _cushion(self) -> float:
        if not self.venue.brakes:
            return 1.0
        nav = self.net_liq()
        return self.account.get("ExcessLiquidity", 0.0) / nav if nav > 0 else 1.0

    # ---------- 每秒 ----------
    def tick(self) -> None:
        now, cushion = self.now(), self._cushion()
        self._delayed_bars()
        if self.ready and abs(now - self.asked) >= APART and any(o.missing and abs(now - o.missed) >= APART and not o.done and o.state == "live" for o in self.orders.values()):
            self.asked = now
            self.gw.refresh(later=True)
        for r in self.runners.values():
            if r.state == "待开" and now > r.plan["start_ts"] + LATE and (row := self.latest(r.plan)) and same_contract(row, r.plan):
                r.plan = row  # 断线时推迟过的，不算过了时间
            if r.state == "待开" and now > r.plan["start_ts"] + LATE:
                r.state, r.note = "没跑", self.feeds[r.plan["symbol"]].error or "过了开始时间，没等到行情"
            if not r.running:
                continue
            if self.ready:
                r.heard = self.heard
            if r.kept:
                r.sync(self)
                continue
            why = self.feed_error(r.plan["symbol"]) if self.ready else "断线"
            if why and not self.venue.keeps:
                r.holds["feed"] = why
            else:
                r.holds.pop("feed", None)
            if self.ready:
                self._compare(r)
                if cushion < CUSHION_FLAT:
                    if not (r.job and r.job.what == "all" and not r.job.price):
                        r.note = "保证金不够，已平掉"
                        r.rules.active = False
                        r.close("all")
                elif cushion < CUSHION_STOP:
                    r.trouble("保证金余量低于 10%")
            r.beat(self)
        self.flush()  # 要发的先发，存提醒可能要等库
        try:
            back.check(self)
        except Exception:  # noqa: BLE001  只是提醒，出错不能连累管单子
            log.exception("恢复后的检查出错")
            for r in self.runners.values():
                r.away = None

    def _compare(self, r: Runner) -> None:
        pid = r.plan["plan_id"]
        if self.held.get(r.con_id, 0) == r.net:
            self.off_since.pop(pid, None)
        elif self.now() - self.off_since.setdefault(pid, self.now()) > OFF_WAIT:
            have = self.held.get(r.con_id, 0)
            over = 0 if r.kept else abs(r.net) - max(0, have * (1 if r.net > 0 else -1))  # 止损触发时会多卖出去的
            r.trouble(f"持仓对不上：程序 {r.net}，盈透 {have}" + (f"，止损比持仓多 {over:,} {'手' if r.sec_type == 'FUT' else '股'}" if over > 0 else ""))

    # ---------- 用户的指令 ----------
    def command(self, plan_id: str, action: str, price: float = 0.0, token: str = "") -> str:
        """返回空字符串表示照办，否则是不能办的原因。"""
        r = self.runners.get(plan_id)
        if r is not None and r.state == "待开" and action == "hold":  # 还没开始就停，一张都不挂
            r.state, r.note = "没跑", "已停止"
            return ""
        if r is None or not r.running:
            return IDLE
        if r.kept:
            return "已经留仓了"
        if action == "keep":
            if error := keep.refuse(self, r):
                return error
            keep.accept(self, r)
        elif action == "hold":
            r.holds["user"] = "已停止"
        elif action == "resume":
            if r.job:
                return "正在平仓，不能恢复"
            if self._cushion() < CUSHION_BACK:
                return "保证金余量还不够，不能恢复"
            if self.held.get(r.con_id, 0) != r.net:
                return "持仓和盈透还对不上，不能恢复"
            r.holds.pop("user", None)
            r.holds.pop("trouble", None)
            r.lost.clear()
            for o in r.open(self):
                if o.refused:
                    o.refused, o.rev, o.busy = False, -1, 0
        elif action == "edit":
            new = json.loads(token)  # 合天已经查过填得对不对
            new.pop("held", None)  # 兼容旧调用方
            if set(new) != EDITABLE:
                return "指令不对"
            plan = {**r.plan, **new}
            if error := self.venue.plan_error(plan) or session_error(plan) or r.edit(self, plan):
                return error
        elif action == "flat":
            if price:
                f = self.feeds[r.plan["symbol"]]
                if not f.last or abs(price / f.last - 1) > 0.2:
                    return "限价离现价太远"
                if r.flat:
                    price = 0.0
            r.rules.active = False
            r.note = ""
            r.close("all", price)
        else:
            return "不认识的指令"
        r.sync(self)
        return ""

    # ---------- 给页面看的 ----------
    def view(self) -> dict[str, Any]:
        return {
            "at": self.now(), "connected": self.ready, "error": self.error, "minds": self.minds,
            "plans": {pid: self._view(r) for pid, r in self.runners.items()},
        }  # fmt: skip

    def _left(self, r: Runner) -> str:
        """收工时手里还剩多少、止损还在不在。没剩、或还没到收工就是空的。"""
        if r.kept:
            return "留仓" + keep.left(self, r) if r.running else ""
        if not r.running or not (r.job and r.job.what == "all" or self.now() >= r.plan["end_ts"]):
            return ""
        n = self.closable(r, r.net) if self.ready else abs(r.net)
        unit = "手" if r.sec_type == "FUT" else "股"
        if not n:  # 盈透说没有、自己的账上还有：不敢平，但不能不吭声
            return f"账上还有 {abs(r.net):,} {unit}，盈透那边没有，请核对" if r.net else ""
        stops = [o for o in r.open(self) if o.trigger and o.side * r.net < 0 and not (o.parent and self.orders[o.parent].left)]
        kept = sum(o.left for o in stops if o.state == "live" and not o.ending)
        how = "止损还在" if kept >= n else f"只有 {kept:,} {unit}有止损" if kept else "止损在撤，还没确认" if any(o.ending for o in stops) else "止损已经撤了"
        return f"还剩 {n:,} {unit}没平，{'' if self.ready else '断线前'}{how}"

    def _view(self, r: Runner) -> dict[str, Any]:
        f = self.feeds.get(r.plan["symbol"], Feed())
        orders: dict[tuple, int] = {}
        nos: dict[tuple, int] = {}
        guards = {o.parent: o.trigger for o in r.open(self) if o.kind == "guard"}
        for o in r.open(self):
            if o.ending and not r.kept or o.kind == "clock" or (o.parent and not self.orders[o.parent].filled):
                continue
            kind = {"guard": "stop", "solo": "stop"}.get(o.kind, o.kind)
            key = (o.trigger or o.price, o.side, kind)
            orders[key] = orders.get(key, 0) + o.left
            nos.setdefault(key, o.oid)
        doing = ""
        if r.job:
            doing = "核对中" if r.job.phase == "check" else "撤单中" if r.job.phase == "cancel" else f"平仓中 {r.job.price:.2f}" if r.job.price else "平仓中"
        elif "user" in r.holds:
            doing = "已停止"
        elif r.holds:
            doing = "暂停开仓"
        alone = r.holds.get("trouble") or r.holds.get("feed") or (f"{gone}，已挂的单还在" if r.running and (gone := self.frozen(r)) else "") or ("行情是延迟的" if f.kind == DELAYED else "")
        passed = r.running and r.rules is not None and (r.rules.waits or (any(w.parked and not w.is_closed for w in r.rules.wants.values()) and not self.frozen(r)))
        if passed and not doing:
            alone = "，".join(x for x in (alone, "价格已越过，回来再挂") if x)
        left = self._left(r)
        stuck = bool(left and r.job and r.job.tried >= TRIES and not any(o.kind == "close" for o in r.open(self)))  # 试完了，程序不会再发，提醒一直留着
        is_halted = halted(r.plan["symbol"], self.now()) or (
            not r.ats and r.sec_type == "STK" and bool(session_status(datetime.fromtimestamp(self.now(), UTC))["ats_only"])
        )
        halt = "" if not left or self.now() < r.plan["end_ts"] else f"停盘了，{left}" if is_halted else left if stuck else ""
        note = GIVE_UP if stuck else r.note
        if halt and (odd := r.holds.get("trouble", "")) and odd != note:
            halt += f"，{odd}"
        end, last = (r.kept or {}).get("done"), f.last
        if r.kept:
            doing, halt, last = "留仓中", keep.alarm(self, r), end["price"] if end else last
            alone, note = r.holds.get("trouble", ""), keep.result(r) if end else keep.left(self, r)
            note = "" if note in halt else note  # 提醒里写过的不再写一遍
        return {
            "kept": bool(r.kept), "unpriced": bool(end and r.net and not last),
            "num": r.plan["num"], "left": left, "halt": halt, "stuck": stuck,
            "state": r.state, "doing": doing, "why": halt or alone, "note": note, "pos": r.net, "held": "user" in r.holds or "trouble" in r.holds, "edit": True, "plan": {k: r.plan[k] for k in EDITABLE},
            "last": last, "bid": f.bid, "ask": f.ask, "points": f.points, "times": f.times, "feed_error": f.error,
            "orders": [{"price": k[0], "side": k[1], "kind": k[2], "qty": q, "no": nos[k], "stop": guards.get(nos[k], 0.0)} for k, q in sorted(orders.items())],
            **summary(r.fills, last, 2 if r.sec_type == "FUT" else 1, r.plan),
        }  # fmt: skip


__all__ = ["Feed", "Trader"]
