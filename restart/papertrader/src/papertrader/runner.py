"""一条计划：把规则想要的单（Want）变成盈透那边真的单（Order），并保证手里的每一股都有止损。

做法是「对着目标补差」：每来一件事就重新比一遍，缺什么补什么，多什么撤什么。所以漏了一步、
重启过、盈透自己撤了单，下一遍都会补回来。

- 每张进场单（entry）带三张单一起交给盈透：止盈（take）、止损（guard）、到点按市价平（clock）。
  整张成交后三张才生效，配成一组：一张成交多少，另外两张就少多少。程序断了它们照样管用。
- 只成交了一部分时，附带的三张还没生效，先补一张单独的止损（solo），同时撤掉没成交的：留着它，它一补满，
  附带的止损也生效，两份止损一起成交就平成反方向了。撤完给到手的另配一组，剩下的隔一会儿重新挂一串。
- 一张进场单一本账（两头 b0–b2、s0–s2，网格每格 g1、g2…），互不相干。
- 盘中改计划（edit）：还没成交的进场单撤掉，按新的整串重挂；手里的那些，止盈、止损、到点平仓都在原单上改，不撤。
- 只改截止时间：没成交的也在原单上改（进场单的作废时间、到点平仓单的生效时间），盈透回报的时间对上了才算改好；
  没改成的一组退回撤了重挂。手里的到点平仓单没改成，就撤掉它另补一张。
- 到截止时间先等盈透那边的到点单，没平干净的由程序平。股票的市价单盘外不成交，盘外到点直接由程序平。
- 平仓（job）：停开新仓 → 和盈透核对 → 撤保护单 → 等确认 → 按核对过的数平 → 数到 0 才算完，见 closing.py。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from autotrade.rules import B, S, Rules
from autotrade.signals import at, vwaps
from autotrade.spec import Plan, lots, spec_for
from ibkr_engine.clock import UTC
from ibkr_engine.grid.auto_trade import next_stop
from ibkr_engine.us_session import session_status
from papertrader import closing, keep

LATE = 120          # 过了开始时间多久就不再启动
GIVE_UP = closing.GIVE_UP
TRIES = 20          # 平仓单最多发几次
REPRICE = 3         # 平仓单多久没成交就改价
STOP_WAIT = 5       # 过了止损价多久还没平掉，就改由程序平
BARE_WAIT = 15      # 手里有股票没有止损，最多忍多久
SLACK = 0.01        # 止损限价单的限价比触发价再让 1%
ECHO = 10           # 进场单或同组的一张成交后，另外几张的数量由盈透自己调，等它几秒再说
AGAIN = 15          # 只成交一部分的进场单撤掉后，剩下的隔这么久再挂，之后每次翻倍，免得一股一股成交时越挂越多
STUBBORN = 5        # 改单连着几次说还在处理，就不再试
GRACE = 10          # 到截止时间后，等盈透那边的到点单几秒
MOVE_WAIT = 10      # 改截止多久没确认就算没改成；离旧截止只剩这么久也不再等
TRIO = {"stop": "stop", "guard": "stop", "take": "take", "clock": "clock"}  # 一组三张
EDITABLE = {"low", "high", "dev", "stop_low", "stop_high", "shares", "end_ts"}  # 盘中能改的
GONE = "进场单被撤了，盈透没给原因"
NAMES = {"entry": "进场", "guard": "止损", "solo": "止损", "stop": "止损", "take": "止盈", "clock": "到点平仓", "close": "平仓"}


@dataclass
class Order:
    oid: int
    plan_id: str
    kind: str
    book: str           # b0–b2 买入三档，s0–s2 卖出三档；g1、g2… 网格的每一格；flat 平仓时合在一起
    side: int
    qty: int
    price: float
    ref: str
    con_id: int
    trigger: float = 0.0
    parent: int = 0
    oca: str = ""
    group: str = ""     # 盈透给这一组改的名字，再改这张单时要报它
    want: int = 0       # 对应规则的哪张单
    until: int = 0      # 进场单到这个时间自动作废
    after: int = 0      # 到点平仓单从这个时间起生效
    size: int = 0       # 刚发时的数量，qty 之后会改
    filled: int = 0
    ib_filled: int = 0  # 盈透说成交了多少，成交明细可能晚一步到
    state: str = "new"  # new 刚发 / live 盈透收下了 / dead 结束
    ending: bool = False
    changed: float = 0.0
    amended: float = 0.0  # 上次改单的时间
    timed: float = 0.0  # 上次改截止的时间，盈透确认后是确认的时间
    tried: int = 0      # 盈透说还在处理，已经为这个截止多试过一次
    asked: float = 0.0  # 上次要求撤单的时间
    born: float = 0.0
    rev: int = 0        # 按第几版计划挂的
    before: dict[str, Any] | None = None  # 刚改过什么，被拒了退回去
    refused: bool = False  # 改单被拒过，点恢复再改一次
    lost: bool = False  # 发出去没回音，先当没有；万一又冒出来要认得
    perm: int = 0       # 盈透的永久单号，和盈透客户端里对得上
    status: str = ""    # 盈透最近报的状态
    why: str = ""       # 盈透给的拒单原因
    seen: int = 0       # 盈透回报的截止时间，改截止以后重新等；读不出来是 0
    stuck: float = 0.0  # 改截止没改成、要撤掉，从什么时候起
    unlisted: bool = False  # 只因为挂单列表里没有才当它没了，盈透没亲口说
    missing: bool = False   # 平仓时上一份挂单列表里没有它，再查一轮还没有才当没了
    pulled: float = 0.0  # 名单里没有它、在这条连接上去撤它，从什么时候起
    unfound: int = 0    # 撤它时盈透说找不到，第几次核对完才算数
    unsure: int = 0     # 改它时盈透说还在处理，第几次核对完才知道现在是什么样
    busy: int = 0       # 连着几次说还在处理
    missed: float = 0.0  # 头一份没有它的名单是什么时候要的
    heard: float = 0.0  # 盈透最近一次报它还挂着
    shrunk: float = 0.0  # 盈透自己把数量改小，是什么时候
    alien: bool = False  # 单号是我们的，盈透那边的永久编号或合约却对不上
    again: float = 0.0  # 盈透说还在处理，到这个时间再改一次；撤掉以后，到这个时间再补
    early: bool = False  # 24/7 时段订单：只发 LMT + DAY + includeEarly，不带服务器端止损/到点单

    @property
    def type(self) -> str:
        return "MKT" if self.after else "STP LMT" if self.trigger else "LMT"

    @property
    def left(self) -> int:
        return self.qty - self.filled

    @property
    def sold(self) -> int:
        """成交了多少，盈透说了、明细还没到的也算。"""
        return max(self.filled, self.ib_filled)

    @property
    def retimed(self) -> bool:
        """刚改过截止时间，还没过观察期。"""
        return bool(self.before and self.before.keys() & {"until", "after"})

    @property
    def moving(self) -> bool:
        """改了截止时间，盈透还没回报成新的。"""
        return self.retimed and self.seen != (self.until or self.after)

    def blocked(self, now: float) -> bool:
        """改它时盈透说还在处理：没查清楚、没隔够时间、或者试够了，先不改。"""
        return bool(self.unsure) or self.missing or self.busy >= STUBBORN or self.busy > 0 and now < self.again

    @property
    def chained(self) -> bool:
        """进场单和附带的几张要一起放行：前几张先压着，到最后一张（到点平仓）才放。"""
        return not self.early and self.state == "new" and (self.kind == "entry" or bool(self.parent) and self.kind != "clock")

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
    got: int = 0
    cancelled: bool = False
    parked: bool = False
    is_pending_cancel: bool = False

    @property
    def is_closed(self) -> bool:
        return self.cancelled or self.got >= self.quantity


class LiveRules(Rules):
    """规则要挂的单先记成 Want，真的挂由 Runner 做。只记进场单；止盈止损由 Runner 按手里的数量配。"""

    def __init__(self, spec: Any, round_: dict, version: int) -> None:
        self.setup(spec, [round_], version)
        self.wants: dict[int, Want] = {}
        self.n = 0
        self.cells = 0
        self.asked: list[str] = []

    filled = staticmethod(lambda o: o.got)
    size = staticmethod(lambda o: o.quantity)

    def _want(self, side: int, q: int, p: float, role: tuple) -> Want:
        self.n += 1
        w = Want(self.n, side, q, round(self.px(p), 4), role, "")
        if role[0] == "E":
            w.book = f"{'b' if role[1] == B else 's'}{role[2]}"
        elif role[0] == "GE":
            cell = role[1]
            if not getattr(cell, "key", ""):
                self.cells += 1
                cell.key = f"g{self.cells}"
                cell.stop = self.grid["bot"] - self.grid["g"] if cell.d == B else self.grid["top"] + self.grid["g"]
            w.book = cell.key
        if w.book:
            self.wants[self.n] = w
        return self.remember(w, role)

    def levels(self, key: str, side: int) -> tuple[float, float]:
        """一本账的止损价和止盈价。"""
        if key.startswith("g"):
            cell = next(w.role[1] for w in self.wants.values() if w.book == key)
            return cell.stop, cell.hi if cell.d == B else cell.lo
        return self.stop_px[side], self.ent_px[-side][int(key[1])]

    def amend(self, plan: Plan, end: int, keep: Any = ()) -> None:
        """盘中改了计划。两头的价、止损换成新的；一点都没成交的档换成新的数量，已经成交的不动。keep：只改截止、单子留着的。"""
        self.p, self.base, self.mid = plan, plan.edge, (plan.L + plan.H) / 2
        self.r.update(plan=plan, end=end)
        self.ent_px = {B: [plan.L + plan.eL, plan.L + plan.eL / 2, plan.L], S: [plan.H - plan.eH, plan.H - plan.eH / 2, plan.H]}
        self.stop_px = {B: plan.stop_low, S: plan.stop_high}
        for w in self.wants.values():
            if w.is_closed or w.client_order_id in keep:
                continue
            w.parked = True  # 改什么都要撤了重挂；已经被越过的，等价格回来再挂
            if w.role[0] == "E":
                w.price = round(self.px(self.ent_px[w.side][w.role[2]]), 4)
                w.quantity = w.quantity if w.got else int(plan.edge * self.frac[w.side])

    def do_limit(self, side, q, p, role):
        return self._want(side, q, p, role)

    def do_stop(self, side, q, p, role):
        return self._want(side, q, p, role)

    def do_resize(self, w, q):
        w.quantity = q

    def do_cancel(self, w):
        w.cancelled = True

    def do_cancel_all(self):
        for w in self.wants.values():
            w.cancelled = True

    def do_market(self, side, q, role):
        if role[0] == "GF":
            self.asked.append("grid")

    def finish(self):
        super().finish()
        self.asked.clear()  # 到截止时间手里的由 Runner.beat 平


@dataclass
class Job:
    what: str                       # all 全部 / grid 只收网格 / b、s 只收买入、卖出那一头
    price: float = 0.0              # 0 按市价
    phase: str = "check"            # check 核对 → cancel 撤保护单 → close 平
    since: float = 0.0              # 这一步从什么时候开始
    tried: int = 0
    wider: int = 0                  # 行情延迟时改过几次价，每次再放宽一点
    retry_at: float = 0.0           # 盈透拒了平仓单，隔几秒再发
    turn: int = 0                   # 正在等第几次核对
    asked: float = 0.0              # 最近一次核对是什么时候要的
    proof: tuple[int, int] | None = None  # 核对完那一刻的（账上，盈透持仓），变了就不能用
    vague: int = 0                  # 核对完还说不清，连着几轮了
    bare: float = 0.0               # 从什么时候起没有止损
    cover_at: float = 0.0           # 盈透拒了补的止损，隔几秒再补
    covers: int = 0                 # 补过几次止损
    swing: int = 0                  # 要核对那一刻，自己的单一共净成交了多少
    hazy: float = 0.0               # 从什么时候起，外面的平仓单看着比手里的多
    losses: int = 0                 # 平仓单发出去没回音、查了也没有，有过几次
    begun: float = 0.0              # 从什么时候开始平
    many: float = 0.0               # 止损总数从什么时候起比手里的多
    pulls: int = 0                  # 补的止损撤过几轮了
    gap: float = 0.0                # 撤单都有了回话、手里还有补的止损没撤，从什么时候起
    pull: float = 0.0               # 为了发平仓单，从什么时候起在撤补的止损
    told: dict[str, tuple[str, float]] = field(default_factory=dict)  # 提醒过什么：原因 → 原话、时间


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
    oid: int = 0  # 哪张单成交的；早先的记录没有
    got: float = 0.0  # 程序什么时候收到的


@dataclass
class Runner:
    plan: dict[str, Any]
    con_id: int
    sec_type: str
    tick: float
    state: str = "待开"             # 待开 / 运行 / 已结束 / 没跑
    note: str = ""
    holds: dict[str, str] = field(default_factory=dict)   # 为什么不开新仓：user / feed / trouble
    pos: dict[str, int] = field(default_factory=dict)
    rules: LiveRules | None = None
    job: Job | None = None
    fills: list[Fill] = field(default_factory=list)
    past_stop: dict[str, float] = field(default_factory=dict)
    bare_since: float = 0.0
    retry_at: float = 0.0           # 盈透拒了保护单，隔几秒再发
    rev: int = 0                    # 盘中改过几次
    lost: list[float] = field(default_factory=list)  # 没让撤却没了的保护单，太多就停
    only_end: bool = False          # 最近一次只改了截止时间
    kept: dict[str, Any] | None = None  # 用户点了留仓，见 keep.py。永久有效
    heard: float = 0.0              # 最近一次收到盈透的消息，见 back.py
    away: dict[str, Any] | None = None  # 断过线、还没查完
    edited_at: float = 0.0          # 最近一次改过止损/档位的时间，避免收线时用旧低/高点追溯触发新止损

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
    def ats(self) -> bool:
        """在 24/7 时段（周末或美东 20:00–21:00）启动的正股计划：只发 DAY + 24/7 限价单，止损由程序盯盘平仓。"""
        return self.sec_type == "STK" and bool(session_status(datetime.fromtimestamp(self.plan["start_ts"], UTC))["ats_only"])

    @property
    def spec(self) -> Any:
        return spec_for(self.plan["symbol"], self.plan["low"], self.plan["dev"])

    def mine(self, t: Any) -> list[Order]:
        return [o for o in t.orders.values() if o.plan_id == self.plan["plan_id"]]

    def open(self, t: Any) -> list[Order]:
        return [o for o in self.mine(t) if not o.done]

    def books(self, what: str) -> list[str]:
        return sorted(k for k in self.pos if what == "all" or k[0] == what[0])

    def trouble(self, text: str) -> None:
        self.holds.setdefault("trouble", text)
        if self.away and text not in self.away["odd"]:
            self.away["odd"].append(text)

    # ---------- 开始、走一步、成交 ----------
    @staticmethod
    def shape(p: dict[str, Any]) -> Plan:
        edge, cell = lots(p["strategy"], p["shares"])
        return Plan(p["day"], p["low"], p["high"], p["dev"], p["dev"], p["stop_low"], p["stop_high"], edge, cell)

    def begin(self, t: Any, minutes: list, price: float) -> None:
        p, now = self.plan, max(self.plan["start_ts"], int(t.now()))  # 晚了才开始的，剩多少时间按现在算
        round_ = {"plan": self.shape(p), "start": p["start_ts"], "end": p["end_ts"], "sig": {}}
        self.rules = LiveRules(self.spec, round_, int(p["strategy"]))
        self.rules.k = 0
        self.signal(now, minutes)
        self.state = "运行"
        self.rules.begin(price, now)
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
        self.rules.step(ts, True, hi, lo, c)
        self.sync(t)

    def on_fill(self, t: Any, o: Order, f: Fill) -> None:
        o.filled += f.qty
        o.changed = t.now()
        if o.kind == "entry" and o.done:  # 分几笔买齐的，附带的几张之前报小过，现在都按整张生效；不等盈透报回来，免得多补止损
            for x in self.mine(t):
                if x.parent == o.oid and not x.filled and not x.done:
                    x.qty, x.changed = x.size, t.now()
        self.fills.append(f)
        r = self.rules
        w = r.wants.get(o.want) if r else None
        if o.book == "flat":
            self._settle_flat(o.side * f.qty, f)
        else:
            self.pos[o.book] = self.pos.get(o.book, 0) + o.side * f.qty
            if w is not None:
                w.got += f.qty
            if r is not None and r.active:
                self._tell(o, w, f)
        if self.kept:
            keep.filled(self, f.qty)
        elif self.state == "已结束" and self.net:  # 收工以后才到的成交
            self.state = "运行"
            self.trouble("收工后又成交，正在平掉")
            self.close("all")
        self.sync(t)

    def _tell(self, o: Order, w: Want | None, f: Fill) -> None:
        r = self.rules
        try:
            if w is not None:
                r.fill(w.role, o.side, f.qty, f.price)
            elif o.book.startswith("g"):
                cell = next(x.role[1] for x in r.wants.values() if x.book == o.book)
                r.fill(("GX" if o.kind in ("take", "clock") else "GS", cell), o.side, f.qty, f.price)
                cell.todo = 0
            else:
                role = {"take": "T", "clock": "C"}.get(o.kind, "S")
                r.fill((role, B if o.book[0] == "b" else S, int(o.book[1])), o.side, f.qty, f.price)
        except AssertionError as exc:  # 平过头之类，规则没法往下走：全部平掉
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
        if signed:  # 平过头，记下来，对账会报
            key = "b0" if signed > 0 else "s0"
            self.pos[key] = self.pos.get(key, 0) + signed
            self.trouble("平仓多平了")

    def hold_off(self, t: Any, o: Order) -> None:
        """这张单被拒了，同一类的隔几秒再发。平仓单和保护单各算各的，止盈被拒不能拖住平仓。"""
        if self.job and o.book == "flat" and o.kind == "solo":
            self.job.cover_at = t.now() + 5
            return
        who = self.job if self.job and o.book == "flat" else self
        who.retry_at = max(who.retry_at, t.now() + 5)  # 已经推得更远的不拉回来

    # ---------- 用户的动作 ----------
    def close(self, what: str, price: float = 0.0) -> None:
        if self.kept or self.job and self.job.what == "all" and what != "all":
            return
        self.job, self.bare_since = Job(what, price), 0.0

    def edit(self, t: Any, plan: dict[str, Any]) -> str:
        """换成改过的计划，单子由 sync 跟上。不能改就返回原因，什么都不动。"""
        now, last, old = t.now(), t.last(self.plan["symbol"]), self.plan
        if self.job or not self.rules.active:
            return "正在平仓，不能改"
        if not t.ready:
            return "没连上盈透，现在不能改"
        if now >= old["end_ts"] - 30:
            return "快到截止时间了，来不及改"
        if plan["end_ts"] < now + 60:
            return "截止要晚于现在"
        moved = any(plan[k] != old[k] for k in EDITABLE - {"end_ts"})
        if moved and old["strategy"] != "1":
            return "这套策略盘中只能改截止时间"
        if plan["shares"] // 3 > t.max_qty(self) and t.venue.name != "live":
            return f"数量太大，每档不能超过 {t.max_qty(self):,}"
        if moved and not last:
            return "没有现价，现在不能改"
        for key, held in self.pos.items():
            if moved and held and (last - (plan["stop_low"] if held > 0 else plan["stop_high"])) * held <= 0:
                return "现价已经过了新的止损，要平就点平仓"
        self.plan = {**plan, "most": max(plan["shares"], old.get("most", old["shares"]))}  # 改小以后，手里原来那些的止盈止损、平仓仍按原来的数量放行；新开仓只看 shares
        keep = () if moved else {o.want for o in self.open(t) if o.kind == "entry" and not o.ending and not o.filled}
        self.rules.amend(self.shape(plan), plan["end_ts"], keep)
        self.only_end = not moved
        if moved:
            self.edited_at = now
        self.rev += 1
        self.past_stop.clear()
        return ""

    # ---------- 对着目标补差 ----------
    def sync(self, t: Any) -> None:
        if self.kept and self.running and t.ready:
            return keep.step(t, self)
        if not self.running or self.rules is None or not t.ready or t.now() < t.renumber_until:
            return
        r = self.rules
        for what in list(r.asked):
            if self.job and what != "all" and self.job.what not in (what, "all"):
                continue  # 正在平另一部分，平完再说，不然成交会冲到别的账上
            self.close(what)
            r.asked.remove(what)
        if self.job:
            if self.job.what != "all":  # 只平一部分：别的账照样要有止损
                rest = set(self.books("all")) - set(self.books(self.job.what))
                if self.holds:  # 已经停了开仓，没成交的进场单都撤
                    for o in self.open(t):
                        if o.kind == "entry":
                            t.cancel(o)
                self._watch(t, sum(self._protect(t, key) for key in sorted(rest)), rest)
            closing.work(t, self)
            return
        if "user" in self.holds and self.flat:
            self.note = "已停止，手里已空"
            r.active = False
            self.close("all")
            return closing.work(t, self)
        self._entries(t)
        bare = 0
        for key in self.books("all"):
            bare += self._protect(t, key)
        self._watch(t, bare, self.books("all"))

    def _entries(self, t: Any) -> None:
        held, frozen = bool(self.holds), bool(t.frozen(self))  # frozen：没有现价，不发新的，已挂的留着
        now, last = t.now(), t.last(self.plan["symbol"])
        work = {o.want: o for o in self.open(t) if o.kind == "entry"}
        stuck = {o.parent or o.oid for o in self.open(t) if (o.parent or o.kind == "entry") and self._stuck(t, o)}
        for w in list(self.rules.wants.values()):
            if w.role[0] not in ("E", "GE"):
                continue
            o = work.get(w.client_order_id)
            if (held or (frozen and o is None)) and not w.is_closed:
                w.parked = True
            if w.parked and not held and not frozen and last and (last > w.price if w.side == B else last < w.price):
                w.parked = False  # 价格回到该在的一边了，才重新挂
            if o is None and not w.is_closed and t.taken(self, w.side) + w.quantity - w.got > self.plan["shares"]:
                w.parked = True  # 盘中把股数改小了，手里已经占满，腾出来再挂
            if o is not None and o.oid in stuck:  # 截止没改成，撤了重挂；价格已经越过的等它回来
                w.parked = True
            go = not w.is_closed and not w.parked
            if o is not None:
                if not go or o.left != w.quantity - w.got or self._outdated(t, o, w):
                    t.cancel(o)
            elif go and self.plan["end_ts"] - now > 5 and not self._resting(t, w) and not t.crowded():
                q = w.quantity - w.got
                stop, goal = self.rules.levels(w.book, w.side)
                if self.ats:
                    e = t.new(self, "entry", w.book, w.side, q, w.price, want=w.client_order_id, early=True)
                    t.send(e)
                else:
                    e = t.new(self, "entry", w.book, w.side, q, w.price, want=w.client_order_id, until=self.plan["end_ts"])
                    t.send(e, *self._trio(t, w.book, w.side, q, stop, goal, parent=e.oid))

    def _resting(self, t: Any, w: Want) -> bool:
        """这张先不（重新）挂：刚打过止损、规则还没来得及收回；或者只成交一部分，还没隔够时间。"""
        r = self.rules
        old = [x for x in self.mine(t) if x.want == w.client_order_id and x.filled]
        return (r.off[w.side] if w.role[0] == "E" else r.broke) or bool(old) and t.now() - max(x.asked for x in old) < AGAIN * 2 ** (len(old) - 1)

    def _outdated(self, t: Any, o: Order, w: Want) -> bool:
        """改过计划后，这张进场单或它带的几张还是老的。"""
        if o.rev == self.rev:
            return False
        stop, goal = self.rules.levels(w.book, w.side)
        kids = [x for x in self.mine(t) if x.parent == o.oid]
        clock = next((x for x in kids if x.kind == "clock" and not x.done), None)
        if self.only_end and clock and not o.ending and o.price == w.price and all(not self._new_terms(x, stop, goal) for x in kids if x.kind != "clock"):
            if not t.frozen(self):
                self._shift(t, o, clock)
                return False
            if self.plan["end_ts"] >= o.until:  # 没有现价时出口不让改进场单，刚重连的几秒也是。往后改的等行情来了再改，旧的截止更早，不碍事
                return False
        same = o.price == w.price and (self.ats or o.until == self.plan["end_ts"]) and all(not self._new_terms(x, stop, goal) for x in kids) and not any(x.moving for x in (o, *kids))
        if same:
            o.rev = self.rev
        return not same

    def _shift(self, t: Any, e: Order, clock: Order) -> None:
        """只改截止：在原单上改，一次动一张。进场单的作废时间始终不晚于到点平仓的生效时间，不然刚买就被平掉。"""
        end = self.plan["end_ts"]
        if e.moving or clock.moving:
            return
        for o in (clock, e) if end > clock.after else (e, clock):
            if (o.until or o.after) != end:
                return self._retime(t, o)
        e.rev = self.rev

    def _retime(self, t: Any, o: Order, **more: Any) -> None:
        if t.now() >= o.again:
            t.change(o, **{"until" if o.until else "after": self.plan["end_ts"]}, **more)

    def _stuck(self, t: Any, o: Order) -> bool:
        """改截止没改成：被拒、等太久没确认，或者旧的到点平仓马上要生效了。手里的到点单读不出时间时不算：撤它可能连带丢掉止损。
        等不到确认的在这里记成没改成，之后一直算，免得撤到一半又当没事。"""
        end, now = self.plan["end_ts"], t.now()
        waiting = o.kind == "entry" or bool(o.parent and t.orders[o.parent].left)
        had = o.before["after"] if o.moving and o.after else o.after
        if not o.stuck and (o.moving and now - o.timed > MOVE_WAIT and (waiting or o.seen) or 0 < had < end and had - now < MOVE_WAIT):
            o.stuck = now
            t.store.log(o.oid, "not_moved", {"ref": o.ref, "end": end, "why": "没等到确认"})
        return o.stuck

    def _expected(self, t: Any, e: Order, why: str) -> bool:
        """这组没成交的没了是意料之中：没改成、正要撤掉重挂；或者没来得及改，到了盈透那边的旧截止。提早几秒没了的，盈透给了原因就不算。别的都算意外。"""
        due = e.before["until"] if e.moving else e.until
        return due < self.plan["end_ts"] and t.now() >= due - (0 if why else 5) or any(x.stuck for x in self.mine(t) if e.oid in (x.oid, x.parent))

    def _torn(self, t: Any, oca: str) -> bool:
        """这组里没改成的到点单正在撤、或刚撤掉几秒，盈透可能把同组的一起撤了。一直撤不掉的不算，止损不能一直等它。"""
        return any(x.stuck and x.oca == oca and (t.now() < x.again if x.done else t.now() - x.stuck <= 5) for x in self.mine(t))

    def _new_terms(self, o: Order, stop: float, goal: float) -> dict[str, Any]:
        """止盈、止损、到点平仓要改成什么；一样就是空的。"""
        trigger = self._r(stop)
        want = {"take": {"price": self._r(goal)}, "clock": {"after": self.plan["end_ts"]}}.get(o.kind, {"trigger": trigger, "price": self._slack(o.side, trigger)})
        return {k: v for k, v in want.items() if getattr(o, k) != v}

    def _trio(self, t: Any, key: str, side: int, q: int, stop: float, goal: float, parent: int = 0, oca: str = "", skip: Any = ()) -> list[Order]:
        """给 side 方向的 q 股配一组：止盈、止损、到点平仓。skip 是已经有的。"""
        oca = oca or f"{self.plan['plan_id'][:8]}-{key}-{t.next_id}"
        trigger, more = self._r(stop), {"parent": parent, "oca": oca}
        out = []
        if "take" not in skip:
            out.append(t.new(self, "take", key, -side, q, self._r(goal), **more))
        if "stop" not in skip:
            out.append(t.new(self, "guard" if parent else "stop", key, -side, q, self._slack(-side, trigger), trigger=trigger, **more))
        if "clock" not in skip and t.now() < self.plan["end_ts"] - 1:
            out.append(t.new(self, "clock", key, -side, q, 0.0, after=self.plan["end_ts"], **more))
        return out

    def _r(self, p: float) -> float:
        return round(round(p / self.tick) * self.tick, 4)

    def _slack(self, side: int, trigger: float) -> float:
        return self._r(trigger * (1 + SLACK * side))

    def _protect(self, t: Any, key: str) -> int:
        """让一本账里手上的每一股都有止盈、止损、到点平仓。返回还有几股没有止损。"""
        if self.ats:
            return self._protect_ats(t, key)
        held, now = self.pos.get(key, 0), t.now()
        groups: dict[str, list[Order]] = {}     # 一组三张，做完的也算在内
        work: list[Order] = []                  # 现在挂着、能生效的
        partial: list[Order] = []               # 只成交了一部分、还挂着的进场单
        leaving: dict[int, int] = {}            # 半路撤了的进场单 → 它的附带单还没撤掉，占着几股
        for o in self.mine(t):
            if o.book != key:
                continue
            if o.kind == "entry":
                if o.filled and not o.done:
                    partial.append(o)
                continue
            if o.kind not in TRIO and o.kind != "solo":
                continue
            if o.parent:
                e = t.orders[o.parent]
                if not e.done:
                    continue
                if e.filled < e.qty:  # 进场单半路撤了，附带的数量不对，另配一组
                    if not o.done:
                        t.cancel(o)
                        leaving[e.oid] = e.filled - sum(x.filled for x in self.mine(t) if x.parent == e.oid)
                    continue
            if o.oca:
                groups.setdefault(o.oca, []).append(o)
            if not o.done:
                work.append(o)
        if not held:
            for o in work:
                t.cancel(o)
            return 0
        for o in work:  # 撤单没回话（可能断线时丢了），隔 5 秒再撤，不然两份止损一直都在
            if o.ending:
                t.cancel(o)
        s, room = (1 if held > 0 else -1), abs(held)
        stop, goal = self.rules.levels(key, s)
        wait = now < self.retry_at
        for o in partial:  # 剩下的由 _entries 另挂一串
            t.cancel(o)
        groups = {k: xs for k, xs in groups.items() if any(not x.done for x in xs)}  # 整组都没了的，换个组名重新配：旧组名可能不能再用
        sizes: dict[str, int] = {}
        for oca, xs in groups.items():
            sizes[oca] = min(room, max(0, max(x.size for x in xs) - sum(x.filled for x in xs)))
            room -= sizes[oca]
        room -= sum(o.filled for o in partial) + sum(leaving.values())  # 旧的撤掉之前不配新的，免得两张都成交；这几股先由单独的止损护着
        hushed = 0  # 这几股的止损刚被连带撤掉，等同组的都没了马上整组重配；先补一张单独的，会有一瞬间两份止损，一起成交就反了
        stops = [o for o in work if o.kind == "solo" or TRIO[o.kind] == "stop"]
        vague = any(o.unsure or o.busy and t.held.get(self.con_id, 0) != self.net for o in work)  # 改单没说清、持仓也对不上：先不加、不改大
        caps: dict[str, int] = {}  # 每组真正还能护住几股：同组的说成交了、数量还没报小的，按小的算
        for oca, q in sizes.items():
            have = {TRIO[o.kind]: o for o in work if o.oca == oca}
            sure = max(x.size for x in groups[oca]) - sum(x.sold for x in groups[oca])  # 盈透说成交了、明细还没到的也扣掉
            caps[oca] = max(0, sure)
            for o in have.values():
                near = [x for x in groups[oca] if x is not o and x.sold] + ([t.orders[o.parent]] if o.parent else [])  # 盈透说成交了就算，明细可能还在后面
                echo = now - o.shrunk < ECHO or any(now - x.changed < ECHO for x in near)
                if not q or o.kind == "clock" and self._stuck(t, o):
                    t.cancel(o)
                elif o.blocked(now):
                    continue
                elif o.moving and now - o.timed <= MOVE_WAIT:
                    continue
                elif o.kind == "clock" and o.after != self.plan["end_ts"]:  # 不等 echo：止盈一直零碎成交时，会拖到旧的截止
                    if (n := min(o.qty - o.sold, q, sure)) > 0:  # 数量只许往小改，改大了到点会平过头
                        self._retime(t, o, qty=o.sold + n)
                elif o.kind == "clock" and o.seen and now >= o.after:  # 到点了，盈透正在成交它
                    continue
                elif o.kind == "clock" and o.seen and 0 < min(q, sure) < o.qty - o.sold and (now - o.changed > 5 or all(now - x.changed > 2 for x in near)):  # 改时间时正好有成交在路上，数量会偏大，看出来就改小；成交不断的，隔 5 秒改一次
                    t.change(o, qty=o.sold + min(q, sure))
                elif not echo and o.state == "live" and not o.ending:
                    new_terms = {}
                    if o.rev != self.rev:  # 盘中改过计划，在原单上改
                        new_terms, o.rev = self._new_terms(o, stop, goal), self.rev
                    n = o.sold + min(q, sure)  # 同组的成交了、明细还没到的先扣掉，不改回去
                    n = min(o.qty, n) if vague else n
                    if sure > 0 and (o.qty != n or new_terms):
                        t.change(o, qty=n, **new_terms)
            torn = self._torn(t, oca)
            if torn and "stop" not in have:
                hushed += q
                for o in have.values():
                    t.cancel(o)
            if min(q, sure) > 0 and not wait and not torn and not any(o.ending or o.missing for o in have.values()):  # 有正在撤的，等撤完换个组名重新配；止损先补单独的
                new = self._trio(t, key, s, q, stop, goal, oca=oca, skip=have)
                for o in new:
                    o.group = next((x.group for x in groups[oca] if x.group), "")
                    o.qty = o.size = min(q, sure)  # 止盈成交了、明细还没到的先扣掉，才不会平过头
                stops += [o for o in new if o.kind == "stop"]
                t.send(*new)
        if room > 0 and not wait:
            new = self._trio(t, key, s, room, stop, goal)
            stops += [o for o in new if o.kind == "stop"]
            t.send(*new)
        good = [o for o in stops if not o.ending and not o.done]
        for o in good:
            if o.kind == "solo" and o.state == "live" and o.rev != self.rev and not o.blocked(now):
                o.rev = self.rev
                t.change(o, **self._new_terms(o, stop, goal))
        room = abs(held) - sum(o.sold - o.filled for o in self.mine(t) if o.book == key and o.kind != "entry")  # 说成交了、明细没到的，股已经不在了
        works = lambda o: min(o.qty - o.sold, caps.get(o.oca, o.qty))  # noqa: E731
        short, trigger, most = room - sum(works(o) for o in good) - hushed, self._r(stop), t.max_qty(self)
        while short > 0 and not wait and not vague:
            o = t.new(self, "solo", key, -s, min(short, most), self._slack(-s, trigger), trigger=trigger)
            t.send(o)
            short -= o.qty
        # 多出来的单独止损：另外的止损确认盈透收下了才撤
        extra = sum(works(o) for o in good if o.state == "live") - room
        for o in [x for x in good if x.kind == "solo" and x.state == "live"]:
            if extra <= 0:
                break
            if o.left <= extra:
                extra -= o.left
                t.cancel(o)
            else:
                t.change(o, qty=o.qty - extra)
                extra = 0
        return max(0, room - sum(works(o) for o in good if o.state == "live"))

    def _protect_ats(self, t: Any, key: str) -> int:
        """24/7 时段：盈透不支持服务器端止损和 GTC/GTD，只挂独立 DAY + 24/7 限价止盈单；止损由 _watch 盯盘触发平仓。"""
        held, now = self.pos.get(key, 0), t.now()
        work: list[Order] = []
        partial: list[Order] = []
        for o in self.mine(t):
            if o.book != key:
                continue
            if o.kind == "entry":
                if o.filled and not o.done:
                    partial.append(o)
                continue
            if o.kind == "take" and not o.done:
                work.append(o)
        if not held:
            for o in work:
                t.cancel(o)
            return 0
        for o in work:
            if o.ending:
                t.cancel(o)
        for o in partial:
            t.cancel(o)
        s = 1 if held > 0 else -1
        _, goal = self.rules.levels(key, s)
        price = self._r(goal)
        ending_take = sum(max(0, o.qty - o.sold) for o in work if o.ending)
        room = max(0, abs(held) - sum(o.sold - o.filled for o in self.mine(t) if o.book == key and o.kind != "entry") - ending_take)
        live = [o for o in work if not o.ending]
        for o in live[1:]:
            t.cancel(o)
        if live:
            o = live[0]
            n = o.sold + room
            if room <= 0:
                t.cancel(o)
            elif o.state == "live" and not o.blocked(now) and (o.qty != n or o.price != price):
                o.rev = self.rev
                t.change(o, qty=n, price=price)
        elif room > 0 and now >= self.retry_at:
            t.send(t.new(self, "take", key, -s, room, price, early=True))
        return 0

    def _bare(self, t: Any, bare: int) -> bool:
        """有 bare 股没有止损，太久了就全部平掉。"""
        self.bare_since = (self.bare_since or t.now()) if bare else 0.0
        if not bare or t.now() - self.bare_since <= BARE_WAIT:
            return False
        self.trouble("止损挂不上，已平掉")
        self.close("all")
        return True

    def _check_ats_stops(self, t: Any, lo: float, hi: float) -> None:
        """ATS 无服务器端止损：逐笔及按 K 线高低点锁存止损触发（-1.0），回弹不清除。"""
        if not self.ats or not self.running or self.kept or t.late(self.plan["symbol"]):
            return
        for key, held in sorted(self.pos.items()):
            if not held:
                continue
            stop = self.rules.levels(key, B if held > 0 else S)[0]
            px = lo if held > 0 else hi
            if px > 0 and (px - stop) * held <= 0:
                self.past_stop[key] = -1.0
        if self.job and self.job.price and self.net:
            side = -1 if self.net > 0 else 1
            trigger = self._r(self.plan["stop_low"] if side < 0 else self.plan["stop_high"])
            px = lo if side < 0 else hi
            if px > 0 and (px - trigger) * side >= 0:
                self.past_stop["flat"] = -1.0

    def _trigger_ats_scopes(self, t: Any) -> None:
        """按 b/s/grid 去重汇总触发范围，避免同方向多档同时破位误升级为 all。"""
        if self.past_stop.get("flat") == -1.0:
            self.past_stop.pop("flat", None)
            if self.job and self.job.price:
                self.close("all")
            return
        hits = [k for k, v in self.past_stop.items() if v == -1.0 and self.pos.get(k, 0)]
        if not hits:
            return
        scopes = {"grid" if k[0] == "g" else k[0] for k in hits}
        for k in hits:
            self.past_stop.pop(k, None)
        if self.job:
            if self.job.what != "all" and (len(scopes) > 1 or any(sc != self.job.what for sc in scopes)):
                self.close("all")
        else:
            self.close("all" if len(scopes) > 1 else next(iter(scopes)))

    def _watch(self, t: Any, bare: int, books: Any) -> None:
        """止损没挂上、或过了止损价还没平掉，由程序接手。正在平另一部分时，就一起全平。"""
        now, last = t.now(), t.last(self.plan["symbol"])
        if self._bare(t, bare):
            return
        if self.ats:
            if t.late(self.plan["symbol"]):
                self.trouble("24/7 实时行情中断，暂停开新仓，当前无服务器端止损保护")
                return
            if last > 0:
                self._check_ats_stops(t, last, last)
            self._trigger_ats_scopes(t)
            return
        if t.late(self.plan["symbol"]):  # 旧价说「过了止损价」不算数，止损由盈透按真实价触发
            self.past_stop.clear()
            return
        scopes: set[str] = set()
        for key in sorted(books):
            held = self.pos.get(key, 0)
            gone = held and last and (last - self.rules.levels(key, B if held > 0 else S)[0]) * held < 0
            if not gone:
                self.past_stop.pop(key, None)
            elif now - self.past_stop.setdefault(key, now) > STOP_WAIT:
                self.past_stop.pop(key)
                scopes.add("grid" if key[0] == "g" else key[0])
        if scopes:
            if self.job:
                if self.job.what != "all" and (len(scopes) > 1 or any(sc != self.job.what for sc in scopes)):
                    self.close("all")
            else:
                self.close("all" if len(scopes) > 1 else next(iter(scopes)))

    # ---------- 平仓 ----------
    def _flatten(self, t: Any, net: int, flat: list[Order]) -> None:
        """保护单都撤干净了，发平仓单、盯着它成交。flat：已经发出去的平仓单和它的止损。"""
        j, now = self.job, t.now()
        side = -1 if net > 0 else 1
        room = closing.room(t, self, net)  # 盈透那边真有多少，免得平成反方向
        live = [o for o in flat if o.kind == "close"]
        if live and closing.too_many(t, self, net, live):
            return closing.look_again(t, self, flat)
        if any(o.sold for o in live):  # 有进展就不算一次次白发
            j.tried = 0
        if silent := [o for o in live if o.state != "live" or o.ending]:  # 发出去、撤了没回音，马上去查
            closing.look_again(t, self, silent)
            closing.silent(t, self, silent)
        elif self.note == closing.NO_ECHO:
            self.note = ""
        if j.price and not self.ats and live and self._bare(t, max(0, room - sum(x.left for x in flat if x.kind == "stop" and x.state == "live" and not x.ending))):
            return
        if now < j.retry_at:
            return
        if j.price:  # 限价平：和止损二选一
            if j.tried >= TRIES and not live:  # 试够了，剩下的止损留着
                return closing.give_up(t, self)
            if lone := [o for o in flat if o.oca not in {x.oca for x in live}]:  # 限价那张没了，剩下的止损先撤掉再重新配
                for o in lone:
                    t.cancel(o)
                j.pull = j.pull or now
                closing.look_again(t, self, lone)
                return closing._slow(t, self, j.pull, closing.NO_CANCEL)
            self._limit_close(t, net, side, room, live)
        elif live:
            for o in live:
                if o.busy >= STUBBORN:  # 一直改不动，撤了换一张
                    t.cancel(o)
                if o.state != "live" or o.ending or now - o.changed <= REPRICE:
                    continue
                j.wider += 1
                if (p := t.cross(self, side, j.wider)) and p != o.price:
                    t.change(o, price=p)
        elif p := t.cross(self, side, j.wider):
            if j.tried >= TRIES:
                return closing.give_up(t, self)
            if closing.clear(t, self, net):
                j.tried += 1
                t.send(t.new(self, "close", "flat", side, min(closing.room(t, self, net), t.max_qty(self)), p, early=self.ats))

    def _limit_close(self, t: Any, net: int, side: int, room: int, live: list[Order]) -> None:
        n = self.plan["plan_id"][:8]
        most = t.max_qty(self)
        trigger = self._r(self.plan["stop_low"] if side < 0 else self.plan["stop_high"])
        have = sum(o.left for o in live)
        if self.ats:
            if (have < room or not live) and not any(o.state == "new" for o in live) and self.job.tried >= TRIES:
                closing.give_up(t, self)
            elif (have < room or not live) and not any(o.state == "new" for o in live) and closing.clear(t, self, net):
                self.job.tried += 1
                q = min(closing.room(t, self, net) - have, most)
                t.send(t.new(self, "close", "flat", side, q, self._r(self.job.price), early=True))
            last = t.last(self.plan["symbol"])
            if not t.late(self.plan["symbol"]):
                if last > 0:
                    self._check_ats_stops(t, last, last)
                if self.past_stop.get("flat") == -1.0:
                    self.past_stop.pop("flat", None)
                    self.close("all")
            return
        for o in live:  # 同组的止损没了，补一张。没给原因的多等几秒，可能是限价那张刚成交、消息还没到
            stops = [x for x in self.mine(t) if x.oca == o.oca and x.kind == "stop"]
            sure = stops and stops[-1].why or self.bare_since and t.now() - self.bare_since > ECHO
            if o.state == "live" and not o.ending and o.ib_filled <= o.filled and stops and sure and all(x.state == "dead" and not x.filled for x in stops) and closing.ready(t, self):
                t.send(t.new(self, "stop", "flat", side, o.left, self._slack(side, trigger), trigger=trigger, oca=o.oca, group=o.group))
        if (have < room or not live) and not any(o.state == "new" for o in live) and self.job.tried >= TRIES:
            closing.give_up(t, self)
        elif (have < room or not live) and not any(o.state == "new" for o in live) and closing.clear(t, self, net):
            self.job.tried += 1
            q, oca = min(closing.room(t, self, net) - have, most), f"{n}-flat-{len(self.mine(t))}"
            t.send(t.new(self, "stop", "flat", side, q, self._slack(side, trigger), trigger=trigger, oca=oca))
            t.send(t.new(self, "close", "flat", side, q, self._r(self.job.price), oca=oca))
        last = t.last(self.plan["symbol"])
        gone = live and last and (last - trigger) * side > 0 and not t.late(self.plan["symbol"])  # 旧价说「过了止损价」不算数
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
        else:  # 这一头被程序平掉，等于打到止损
            side = B if what == "b" else S
            r.off[side] = True
            r.drop(side)
            for g in r.legs[side]:
                g.n = 0
        if self.running:
            self.sync(t)

    def on_dead(self, t: Any, o: Order, why: str) -> None:
        """不是我们撤的，盈透那边却没了（拒单、过期、被别人撤）。"""
        if self.kept:
            return self.sync(t)
        now = t.now()
        if self.job and (closing.spare(o) or o.kind == "close" and not o.sold):  # 平仓单、平仓途中补的止损没了，给没给原因都隔几秒再发
            self.hold_off(t, o)
            if why:
                self.trouble(f"{NAMES[o.kind]}单被拒：{why}")
            return self.sync(t)
        e = o if o.kind == "entry" else t.orders.get(o.parent)
        if e and not e.filled and self._expected(t, e, why):  # 这一组重新挂，不停开新仓
            if o is not e:
                e.stuck = now
            elif (w := self.rules.wants.get(o.want)) and not any(x.want == o.want and x.kind == "entry" for x in self.open(t)):  # 原因晚到时，新的可能已经挂上了
                w.parked = True
            return self.sync(t)
        if why and self.holds.get("trouble") == GONE and (o.kind == "entry" or o.parent and not t.orders[o.parent].filled):  # 原因晚到一步，补上
            del self.holds["trouble"]
        if o.kind == "entry":
            if now < self.plan["end_ts"] - 5:
                self.trouble(f"进场单没了：{why}" if why else GONE)
        elif o.parent and not t.orders[o.parent].filled:
            e = t.orders[o.parent]
            if why:  # 进场单没有它护着，不能让它自己成交
                self.trouble(f"{NAMES[o.kind]}单被拒：{why}")
            elif not e.ending and not e.done and now < self.plan["end_ts"] - 5:  # 没给原因也一样；进场单自己也没了的，原因随后补上
                self.trouble(GONE)
        elif why or not (o.parent and t.orders[o.parent].ending and t.orders[o.parent].left):  # 进场单是我们撤的，附带的跟着没了是正常的
            if not why and self._torn(t, o.oca):  # 撤没改成的到点单时，盈透把同组的一起撤了
                return self.sync(t)
            self.lost = [x for x in self.lost if now - x < 60] + [now]
            if why:  # 同一组的另一张成交后，这张自动撤掉是正常的，没有原因
                self.hold_off(t, o)
                self.trouble(f"{NAMES[o.kind]}单被拒：{why}")
            elif len(self.lost) > 10:
                self.trouble("止盈止损单反复被撤")
        self.sync(t)

    # ---------- 计时 ----------
    def beat(self, t: Any) -> None:
        now = t.now()
        if not self.running:
            return
        if now >= self.plan["end_ts"] and not (self.job and self.job.what == "all" and not self.job.price) and not self._clocks_at_work(t):
            self.rules.active = False
            self.note = self.note or "到点收工"
            self.close("all")
        self.sync(t)

    def _clocks_at_work(self, t: Any) -> bool:
        """刚到截止时间：盈透那边的到点单够平掉手里的，就先等它们几秒，免得两边同时平。"""
        end = self.plan["end_ts"]
        if not t.ready or self.flat or t.now() >= end + min(GRACE, (next_stop(self.plan["symbol"], end) - end) / 2):  # 停盘前至少留一半时间给程序自己平
            return False
        rth = lambda ts: session_status(datetime.fromtimestamp(ts, UTC))["kind"] == "rth"  # noqa: E731
        if self.sec_type == "STK" and not rth(end - 1) and not rth(end + GRACE):  # 盘外不成交市价单，等也白等；挨着开盘、收盘的那几秒可能成交，照等
            return False
        ready = {k: 0 for k in self.pos}
        for o in self.open(t):
            if o.kind == "clock" and o.state == "live" and not o.ending and o.after == end and not o.moving and not (o.parent and t.orders[o.parent].left):
                ready[o.book] += o.left
        return all(ready[k] >= abs(v) for k, v in self.pos.items())


def cross_price(side: int, bid: float, ask: float, last: float, tick: float, delayed: bool = False, wider: int = 0) -> float:
    """平仓单的限价：越过对手价 0.5%，等于市价，但不会成交在离谱的价上。没有报价或报价是延迟的，放宽到 2%；
    延迟的报价可能已经离真实价很远，没成交就每次再放宽 2%，最多 10%。"""
    base = ask if side > 0 else bid
    wide = 0.02 * (1 + min(wider, 4)) if delayed else 0.005 if base > 0 else 0.02
    base = base if base > 0 else last
    if base <= 0 or not math.isfinite(base):
        return 0.0
    return round(round(base * (1 + wide * side) / tick) * tick, 4)
