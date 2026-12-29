"""一条计划：把规则想要的单（Want）变成盈透那边真的单（Order），并保证手里的每一股都有止损。

做法是「对着目标补差」：每来一件事就重新比一遍，缺什么补什么，多什么撤什么。所以漏了一步、
重启过、盈透自己撤了单，下一遍都会补回来。

- 进场单（entry）和它附带的止损（guard）一起交给盈透，整张成交后止损自动生效。
- 只成交了一部分时，附带的止损还没生效，先补一张单独的（solo）。
- 规则挂出止盈后，止盈（take）和同样数量的止损（stop）配成二选一：一边成交多少，另一边就少多少。
  配好并被盈透收下以后，才撤掉前面的 guard / solo。中间宁可多一张，不能少一张。
- 平仓（job）：停开新仓 → 撤单 → 等确认 → 重新数 → 按数出来的平 → 数到 0 才算完。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from autotrade.rules import B, S, Rules
from autotrade.signals import at, vwaps
from autotrade.spec import Plan, lots, spec_for

LATE = 120          # 过了开始时间多久就不再启动
CANCEL_WAIT = 15    # 撤单多久没确认就提醒
REPRICE = 3         # 平仓单多久没成交就改价
STOP_WAIT = 5       # 过了止损价多久还没平掉，就改由程序平
BARE_WAIT = 15      # 手里有股票没有止损，最多忍多久
SLACK = 0.01        # 止损限价单的限价比触发价再让 1%
ECHO = 2            # 二选一的另一边由盈透自动改数量，等它几秒
NAMES = {"entry": "进场", "guard": "止损", "solo": "止损", "stop": "止损", "take": "止盈", "close": "平仓"}


@dataclass
class Order:
    oid: int
    plan_id: str
    kind: str
    book: str           # main 两头；g1、g2… 网格的每一格；flat 平仓时合在一起
    side: int
    qty: int
    price: float
    ref: str
    con_id: int
    trigger: float = 0.0
    parent: int = 0
    oca: str = ""
    want: int = 0       # 对应规则的哪张单
    until: int = 0      # 进场单到这个时间自动作废
    filled: int = 0
    ib_filled: int = 0  # 盈透说成交了多少，成交明细可能晚一步到
    state: str = "new"  # new 刚发 / live 盈透收下了 / dead 结束
    ending: bool = False
    changed: float = 0.0
    asked: float = 0.0  # 上次要求撤单的时间
    born: float = 0.0
    lost: bool = False  # 发出去没回音，先当没有；万一又冒出来要认得

    @property
    def type(self) -> str:
        return "STP LMT" if self.trigger else "LMT"

    @property
    def left(self) -> int:
        return self.qty - self.filled

    @property
    def done(self) -> bool:
        return self.filled >= self.qty or (self.state == "dead" and self.filled >= self.ib_filled)


@dataclass
class Want:
    client_order_id: int
    side: int
    quantity: int
    price: float
    role: tuple
    book: str
    trigger: float = 0.0
    got: int = 0
    stopped: int = 0    # 和它配对的止损成交了多少
    cancelled: bool = False
    parked: bool = False
    is_pending_cancel: bool = False

    @property
    def is_closed(self) -> bool:
        return self.cancelled or self.got >= self.quantity

    @property
    def left(self) -> int:
        return max(0, self.quantity - self.got - self.stopped)


class LiveRules(Rules):
    """规则要挂的单先记成 Want，真的挂由 Runner 做。"""

    def __init__(self, spec: Any, round_: dict, version: int) -> None:
        self.setup(spec, [round_], version)
        self.wants: dict[int, Want] = {}
        self.n = 0
        self.cells = 0
        self.asked: list[str] = []

    filled = staticmethod(lambda o: o.got)
    size = staticmethod(lambda o: o.quantity)

    def _want(self, side: int, q: int, p: float, role: tuple, trigger: float = 0.0) -> Want:
        book = "main"
        if role[0] in ("GE", "GX"):
            cell = role[1]
            if not getattr(cell, "key", ""):
                self.cells += 1
                cell.key = f"g{self.cells}"
                cell.stop = self.grid["bot"] - self.grid["g"] if cell.d == B else self.grid["top"] + self.grid["g"]
            book = cell.key
        self.n += 1
        w = Want(self.n, side, q, round(self.px(p), 4), role, book, round(self.px(trigger), 4) if trigger else 0.0)
        self.wants[self.n] = w
        return self.remember(w, role)

    late = False                    # 行情是延迟的

    def main(self, hi, lo, c):
        # 看到的价比真实的晚 10 多分钟，可能还是进场以前的，不能拿它判断「已经赚了一半」去挪止损
        if self.late and self.pos:
            hi = lo = c = self.cost
        super().main(hi, lo, c)

    def do_limit(self, side, q, p, role):
        return self._want(side, q, p, role)

    def do_stop(self, side, q, p, role):
        return self._want(side, q, 0.0, role, p)

    def do_resize(self, w, q, trigger=None):
        w.quantity = q
        if trigger is not None:
            w.trigger = round(self.px(trigger), 4)

    def do_cancel(self, w):
        w.cancelled = True

    def do_cancel_all(self):
        for w in self.wants.values():
            w.cancelled = True
        self.asked.append("all")

    def do_market(self, side, q, role):
        self.asked.append("grid" if role[0] == "GF" else "all")


@dataclass
class Job:
    what: str                       # all 全部 / grid 只收网格 / main 只收两头
    price: float = 0.0              # 0 按市价
    phase: str = "cancel"           # cancel → close
    since: float = 0.0
    tried: int = 0
    wider: int = 0                  # 行情延迟时改过几次价，每次再放宽一点


@dataclass
class Fill:
    ts: float
    exec_id: str
    side: int
    qty: int
    price: float
    kind: str
    grid: bool
    fee: float = 0.0


@dataclass
class Runner:
    plan: dict[str, Any]
    con_id: int
    sec_type: str
    tick: float
    state: str = "待开"             # 待开 / 运行 / 已结束 / 没跑
    note: str = ""
    holds: dict[str, str] = field(default_factory=dict)   # 为什么不开新仓：user / feed / trouble
    pauses: dict[str, float] = field(default_factory=dict)  # 开着平仓框的页面 → 到期时间
    pos: dict[str, int] = field(default_factory=dict)
    rules: LiveRules | None = None
    job: Job | None = None
    fills: list[Fill] = field(default_factory=list)
    past_stop: dict[str, float] = field(default_factory=dict)
    bare_since: float = 0.0
    retry_at: float = 0.0           # 盈透拒了保护单或平仓单，隔几秒再发
    lost: list[float] = field(default_factory=list)  # 没让撤却没了的保护单，太多就停

    # ---------- 基本数 ----------
    @property
    def net(self) -> int:
        return sum(self.pos.values())

    @property
    def flat(self) -> bool:
        return not any(self.pos.values())

    @property
    def running(self) -> bool:
        return self.state == "运行"

    @property
    def spec(self) -> Any:
        return spec_for(self.plan["symbol"], self.plan["low"], self.plan["dev"])

    def mine(self, t: Any) -> list[Order]:
        return [o for o in t.orders.values() if o.plan_id == self.plan["plan_id"]]

    def open(self, t: Any) -> list[Order]:
        return [o for o in self.mine(t) if not o.done]

    def books(self, what: str) -> list[str]:
        keys = set(self.pos) | {"main"}
        return sorted(keys if what == "all" else [k for k in keys if (k == "main") == (what == "main")])

    def trouble(self, text: str) -> None:
        self.holds.setdefault("trouble", text)

    # ---------- 开始、走一步、成交 ----------
    def begin(self, t: Any, minutes: list, price: float) -> None:
        p = self.plan
        edge, cell = lots(p["strategy"], p["shares"])
        plan = Plan(p["day"], p["low"], p["high"], p["dev"], p["dev"], p["stop_low"], p["stop_high"], edge, cell)
        round_ = {"plan": plan, "start": p["start_ts"], "end": p["end_ts"], "sig": {}}
        self.rules = LiveRules(self.spec, round_, int(p["strategy"]))
        self.rules.k = 0
        self.signal(p["start_ts"], minutes)
        self.state = "运行"
        self.rules.begin(price)
        self.sync(t)

    def signal(self, ts: int, minutes: list) -> None:
        r = self.rules
        if r is not None and r.ver > 1 and minutes:
            r.rounds[0]["sig"] = {ts: at(minutes[-30:], vwaps(minutes)[-30:])}

    def step(self, t: Any, ts: int, hi: float, lo: float, c: float, minutes: list) -> None:
        if not self.running or self.rules is None or not self.rules.active:
            return
        if ts % 60 == 0:
            self.signal(ts, minutes)
        self.rules.late = t.late(self.plan["symbol"])
        self.rules.step(ts, True, hi, lo, c)
        self.sync(t)

    def on_fill(self, t: Any, o: Order, f: Fill) -> None:
        o.filled += f.qty
        o.changed = t.now()
        self.fills.append(f)
        r = self.rules
        w = r.wants.get(o.want) if r else None
        if o.book == "flat":
            self._settle_flat(o.side * f.qty, f)
        else:
            self.pos[o.book] = self.pos.get(o.book, 0) + o.side * f.qty
            if w is not None and o.kind in ("entry", "take"):
                w.got += f.qty
            elif w is not None and o.kind == "stop":
                w.stopped += f.qty
            if r is not None and r.active:
                self._tell(o, w, f)
        if self.state == "已结束" and self.net:  # 收工以后才到的成交
            self.state = "运行"
            self.trouble("收工后又成交，正在平掉")
            self.close("all")
        self.sync(t)

    def _tell(self, o: Order, w: Want | None, f: Fill) -> None:
        r = self.rules
        try:
            if o.kind in ("entry", "take") and w is not None:
                r.fill(w.role, o.side, f.qty, f.price)
            elif o.book == "main":
                if r.stp is not None:
                    r.stp.got += f.qty
                r.fill(("S",), o.side, f.qty, f.price)
            else:
                cell = next((x.role[1] for x in r.wants.values() if x.book == o.book), None)
                r.fill(("GS",), o.side, f.qty, f.price)
                if cell is not None:
                    cell.pos += o.side * f.qty
                    cell.todo = 0
        except AssertionError as exc:  # 两头几乎同时成交之类，规则没法往下走：全部平掉
            self.note = f"{exc}，全部平掉"
            r.active = False
            self.close("all")

    def _settle_flat(self, signed: int, f: Fill) -> None:
        """平仓单的成交冲到各本账上：先冲同方向的。"""
        what = self.job.what if self.job else "all"
        for key in self.books(what):
            have = self.pos.get(key, 0)
            if signed and have * signed < 0:
                n = min(abs(have), abs(signed)) * (1 if signed > 0 else -1)
                self.pos[key] = have + n
                signed -= n
        if signed:  # 平过头，记在两头那本，对账会报
            self.pos["main"] = self.pos.get("main", 0) + signed
            self.trouble("平仓多平了")

    # ---------- 用户的动作 ----------
    def close(self, what: str, price: float = 0.0) -> None:
        if self.job and self.job.what == "all" and what != "all":
            return
        self.job = Job(what, price)

    # ---------- 对着目标补差 ----------
    def sync(self, t: Any) -> None:
        if not self.running or self.rules is None or not t.ready:
            return
        r = self.rules
        for what in r.asked:
            self.close(what)
        r.asked.clear()
        if self.job:
            self._work(t)
            return
        if "user" in self.holds and self.flat:
            self.note = "不开仓，手里已空"
            r.active = False
            self.close("all")
            return self._work(t)
        self._entries(t)
        bare = 0
        for key in self.books("all"):
            bare += self._protect(t, key)
        self._watch(t, bare)

    def _entries(self, t: Any) -> None:
        held, frozen = bool(self.holds or self.pauses), bool(t.frozen(self))  # frozen：没有现价，不发新的，已挂的留着
        now, last = t.now(), t.last(self.plan["symbol"])
        work = {o.want: o for o in self.open(t) if o.kind == "entry"}
        for w in list(self.rules.wants.values()):
            if w.role[0] not in ("E", "GE"):
                continue
            o = work.get(w.client_order_id)
            if (held or (frozen and o is None)) and not w.is_closed:
                w.parked = True
            if w.parked and not held and not frozen and last and (last > w.price if w.side == B else last < w.price):
                w.parked = False  # 价格回到该在的一边了，才重新挂
            go = not w.is_closed and not w.parked
            if o is not None:
                if not go or o.left != w.quantity - w.got:
                    t.cancel(o)
            elif go and self.plan["end_ts"] - now > 5:
                q = w.quantity - w.got
                stop = self.rules.stop_px[w.side] if w.book == "main" else w.role[1].stop
                e = t.new(self, "entry", w.book, w.side, q, w.price, want=w.client_order_id, until=self.plan["end_ts"])
                g = t.new(self, "guard", w.book, -w.side, q, self._slack(-w.side, stop), trigger=self._r(stop), parent=e.oid)
                t.send(e, g)

    def _r(self, p: float) -> float:
        return round(round(p / self.tick) * self.tick, 4)

    def _slack(self, side: int, trigger: float) -> float:
        return self._r(trigger * (1 + SLACK * side))

    def _stop_price(self, key: str) -> float:
        r = self.rules
        if key != "main":
            return self._r(next(w.role[1].stop for w in r.wants.values() if w.book == key))
        if r.stp is not None and not r.stp.cancelled and r.stp.trigger:
            return r.stp.trigger
        return self._r(r.stop_px[B if self.pos[key] > 0 else S])

    def _protect(self, t: Any, key: str) -> int:
        """给一本账配止盈和止损。返回还有几股没有止损。"""
        held = self.pos.get(key, 0)
        parents = t.orders
        stops: list[Order] = []
        for o in self.open(t):
            if o.book != key or o.kind not in ("guard", "solo", "stop", "take"):
                continue
            if o.kind == "guard":
                e = parents[o.parent]
                if not e.done:
                    continue
                if e.filled < e.qty:  # 进场单半路撤了，附带的止损数量不对，换一张
                    t.cancel(o)
                    continue
            if not held:
                t.cancel(o)
            elif o.kind != "take":
                stops.append(o)
        if not held:
            return 0
        s, room, now = (1 if held > 0 else -1), abs(held), t.now()
        trigger = self._stop_price(key)
        pairs: dict[int, int] = {}
        for w in self.rules.wants.values():
            if w.book == key and w.role[0] in ("T", "GX") and not w.cancelled and w.side == -s:
                pairs[w.client_order_id] = min(w.left, room)
                room -= pairs[w.client_order_id]
        legs = {(o.kind, o.want): o for o in self.open(t) if o.book == key and o.kind in ("stop", "take")}
        for (kind, wid), o in legs.items():
            q = pairs.get(wid, 0)
            other = legs.get(("take" if kind == "stop" else "stop", wid))
            if not q:
                t.cancel(o)
            elif o.left != q and not (other is not None and now - other.changed < ECHO and other.filled):
                t.change(o, qty=o.filled + q)
        wait = now < self.retry_at
        for wid, q in pairs.items():
            if not q or wait:
                continue
            w = self.rules.wants[wid]
            oca = f"{self.plan['plan_id'][:8]}-{key}-{wid}"
            if ("stop", wid) not in legs:
                o = t.new(self, "stop", key, -s, q, self._slack(-s, trigger), trigger=trigger, want=wid, oca=oca)
                stops.append(o)
                t.send(o)
            if ("take", wid) not in legs:
                t.send(t.new(self, "take", key, -s, q, w.price, want=wid, oca=oca))
        for o in stops:
            if not o.ending and o.trigger != trigger:
                t.change(o, trigger=trigger, price=self._slack(-s, trigger))
        good = [o for o in stops if not o.ending and not o.done]
        short = abs(held) - sum(o.left for o in good)
        most = t.max_qty(self)
        while short > 0 and not wait:
            o = t.new(self, "solo", key, -s, min(short, most), self._slack(-s, trigger), trigger=trigger)
            t.send(o)
            short -= o.qty
        # 多出来的：只有确认盈透收下的才算数，先撤单独的，再撤附带的
        extra = sum(o.left for o in good if o.state == "live") - abs(held)
        for o in sorted((x for x in good if x.kind in ("solo", "guard") and x.state == "live"), key=lambda x: x.kind != "solo"):
            if extra <= 0:
                break
            if o.left <= extra:
                extra -= o.left
                t.cancel(o)
            else:
                t.change(o, qty=o.qty - extra)
                extra = 0
        return max(0, abs(held) - sum(o.left for o in good if o.state == "live"))

    def _watch(self, t: Any, bare: int) -> None:
        """止损没挂上、或过了止损价还没平掉，由程序接手。"""
        now, last = t.now(), t.last(self.plan["symbol"])
        self.bare_since = (self.bare_since or now) if bare else 0.0
        if bare and now - self.bare_since > BARE_WAIT:
            self.trouble("止损挂不上，已平掉")
            return self.close("all")
        if t.late(self.plan["symbol"]):  # 旧价说「过了止损价」不算数，止损由盈透按真实价触发
            self.past_stop.clear()
            return
        for key in self.books("all"):
            held = self.pos.get(key, 0)
            gone = held and last and (last - self._stop_price(key)) * held < 0
            if not gone:
                self.past_stop.pop(key, None)
            elif now - self.past_stop.setdefault(key, now) > STOP_WAIT:
                self.past_stop.pop(key)
                self.close("main" if key == "main" else "grid")

    # ---------- 平仓 ----------
    def _work(self, t: Any) -> None:
        j, now = self.job, t.now()
        books = self.books(j.what)
        j.since = j.since or now
        mine = [o for o in self.open(t) if j.what == "all" or o.book in books or o.book == "flat"]
        if j.phase == "cancel":
            for o in mine:
                t.cancel(o)
            if mine:
                if now - j.since > CANCEL_WAIT:
                    self.note = "撤单没确认，等着，先不平仓"
                return
            self.note = "" if self.note.startswith("撤单没确认") else self.note
            j.phase = "close"
        net = sum(self.pos.get(k, 0) for k in books)
        if net == 0:
            for o in mine:
                t.cancel(o)
            if mine:
                return
            return self._closed(t, books)
        side = -1 if net > 0 else 1
        room = t.closable(self, net)  # 盈透那边真有多少，免得平成反方向
        if room < abs(net):
            self.trouble("持仓和盈透对不上，只平对得上的")
            if not room:
                self.note = "盈透那边没有这些股，没有平，请自己核对"
                return
        live = [o for o in mine if o.kind == "close"]
        if now < self.retry_at:
            return
        if sum(o.left for o in live) > room:
            for o in live:
                t.cancel(o)
            return
        if j.price:  # 限价平：和止损二选一
            self._limit_close(t, side, room, live)
        elif live:
            for o in live:
                if o.state != "live" or o.ending or now - o.changed <= REPRICE:
                    continue
                j.wider += 1
                if (p := t.cross(self, side, j.wider)) and p != o.price:
                    t.change(o, price=p)
        elif p := t.cross(self, side, j.wider):
            j.tried += 1
            if j.tried > 20:
                self.note = "平不掉，请用盈透软件平"
                self.trouble(self.note)
                return
            most = t.max_qty(self)
            t.send(t.new(self, "close", "flat", side, min(room, most), p))

    def _limit_close(self, t: Any, side: int, room: int, live: list[Order]) -> None:
        n = self.plan["plan_id"][:8]
        most = t.max_qty(self)
        trigger = self._r(self.plan["stop_low"] if side < 0 else self.plan["stop_high"])
        have = sum(o.left for o in live)
        if have < room and not any(o.state == "new" for o in live):
            q, oca = min(room - have, most), f"{n}-flat-{len(self.mine(t))}"
            t.send(t.new(self, "stop", "flat", side, q, self._slack(side, trigger), trigger=trigger, oca=oca))
            t.send(t.new(self, "close", "flat", side, q, self._r(self.job.price), oca=oca))
        last = t.last(self.plan["symbol"])
        gone = last and (last - trigger) * side > 0
        if not gone:
            self.past_stop.pop("flat", None)
        elif t.now() - self.past_stop.setdefault("flat", t.now()) > STOP_WAIT:
            self.past_stop.pop("flat")
            self.close("all")

    def _closed(self, t: Any, books: list[str]) -> None:
        what, r = self.job.what, self.rules
        for k in books:
            self.pos[k] = 0
        self.job = None
        if what == "all":
            self.state = "已结束"
            r.active = False
        elif what == "grid":
            r.gpos, r.grid = 0, None
            for w in r.wants.values():
                if w.role[0] in ("GE", "GX"):
                    w.cancelled = True
        else:  # 两头被程序平掉，等于打到止损
            r.pos, r.hit_stop, r.dirty = 0, True, True
            for w in r.wants.values():
                if w.role[0] in ("T", "S") or (w.role[0] == "E" and w.side == r.side):
                    w.cancelled = True
        if self.running:
            self.sync(t)

    def on_dead(self, t: Any, o: Order, why: str) -> None:
        """不是我们撤的，盈透那边却没了（拒单、过期、被别人撤）。"""
        now = t.now()
        if o.kind == "entry":
            if now < self.plan["end_ts"] - 5:
                self.trouble(f"进场单没了：{why}" if why else "进场单被撤了")
        elif o.kind != "guard" or t.orders[o.parent].filled:
            self.lost = [x for x in self.lost if now - x < 60] + [now]
            if why:  # 二选一的另一边成交后，这边自动撤掉是正常的，没有原因
                self.retry_at = now + 5
                self.trouble(f"{NAMES[o.kind]}单被拒：{why}")
            elif len(self.lost) > 10:
                self.trouble("止盈止损单反复被撤")
        self.sync(t)

    # ---------- 计时 ----------
    def beat(self, t: Any) -> None:
        now = t.now()
        self.pauses = {k: v for k, v in self.pauses.items() if v > now}
        if not self.running:
            return
        if now >= self.plan["end_ts"] and not (self.job and self.job.what == "all" and not self.job.price):
            self.rules.active = False
            self.note = self.note or "到点收工"
            self.close("all")
        self.sync(t)


def cross_price(side: int, bid: float, ask: float, last: float, tick: float, delayed: bool = False, wider: int = 0) -> float:
    """平仓单的限价：越过对手价 0.5%，等于市价，但不会成交在离谱的价上。没有报价或报价是延迟的，放宽到 2%；
    延迟的报价可能已经离真实价很远，没成交就每次再放宽 2%，最多 10%。"""
    base = ask if side > 0 else bid
    wide = 0.02 * (1 + min(wider, 4)) if delayed else 0.005 if base > 0 else 0.02
    base = base if base > 0 else last
    if base <= 0 or not math.isfinite(base):
        return 0.0
    return round(round(base * (1 + wide * side) / tick) * tick, 4)
