"""到点开始前，请手动下单程序代问盈透：整条计划的保证金够不够（ADR-0042 第 2 节）。

- 问在另一条线里，主循环不等它，别的计划的成交、止损、平仓照常办。这个程序自己不发试算。
- 一次只办一条：前一条的进场单盈透都收下了、或者它没跑成，才问下一条，免得两条都以为钱够。
  没问到的那条一张单都没发，先让后面的问，过几秒再轮到它。
- 回话只认问的那一份：计划改过、断过线、换了账户或合约，都重新问。只记在内存里，重启也重新问。
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ibkr_engine.grid.auto_trade import mark, next_stop
from ibkr_engine.orderd.ask import Answer, ask, future, stock
from ibkr_engine.orderd.place import Place

log = logging.getLogger("papertrader")
LATE = 120          # 过了开始时间多久就不再启动，和 runner.LATE 一样
AGAIN = 3           # 没问到，隔几秒再问
FRESH = 10          # 回话放了这么久还没用上，就重新问
LEAST = 5           # 离截止、停盘只剩这么久就不再等
UNASKED = "没问到保证金够不够"


@dataclass
class Question:
    key: tuple
    answer: Answer | None = None
    at: float = 0.0


def asker(place: Place) -> Callable[[Any, list[str]], Answer]:
    def go(r: Any, accounts: list[str]) -> Answer:
        p = r.plan
        c = future(p["symbol"], p["contract"]) if r.sec_type == "FUT" else stock(p["symbol"], r.con_id)
        c.conId = r.con_id
        return ask(place, c, p["shares"], p["low"], p["high"], tick=r.tick, accounts=accounts)

    return go


def _thread(go: Callable[[], None]) -> None:
    threading.Thread(target=go, name="margin", daemon=True).start()


class Gate:
    def __init__(self, t: Any) -> None:
        self.t = t
        self.ask: Callable[[Any, list[str]], Answer] = lambda r, accounts: Answer("unknown")  # App 接上
        self.spawn = _thread    # 测试里换成当场办
        self.turn = ""          # 正在问哪条
        self.q: Question | None = None
        self.again: dict[str, float] = {}  # 没问到的，几时再问
        self.last: dict[str, int] = {}     # 上次问的是第几个。等着的里头，最久没问的先问
        self.count = 0
        self.tried: set[str] = set()  # 到了该问的时候、还没开始的

    def check(self, r: Any) -> str | None:
        """能开始是空字符串；不够是原因；还在问、还没轮到是 None。"""
        pid, now = r.plan["plan_id"], self.t.now()
        self.tried.add(pid)
        if self._others_turn(r):
            return None
        if self.turn != pid:
            self.turn, self.q = pid, None
        key = (mark(r.plan), r.con_id, self.t.epoch, tuple(self.t.gw.client.accounts))
        if self.q is None or self.q.key != key or self.q.answer is not None and now - self.q.at > FRESH:
            if now < self.again.get(pid, 0.0) or self._someone_first(r):
                return None
            self.count += 1
            self.last[pid] = self.count
            self.q = self._put(key, r)
        if self.q.answer is None:
            return None
        got, self.q = self.q.answer, None
        self.t.saw_id(got.order_id)
        log.info("AT%s 保证金：%s %s", r.plan["num"], got.state, got.text)
        if got.state == "ok":
            self.tried.discard(pid)
            return ""
        if got.state == "short":
            return got.text
        self.again[pid] = now + AGAIN
        return None

    def _put(self, key: tuple, r: Any) -> Question:
        q, ask_it, accounts = Question(key), self.ask, list(self.t.gw.client.accounts)
        r = type("Asked", (), {"plan": dict(r.plan), "con_id": r.con_id, "sec_type": r.sec_type, "tick": r.tick})  # 问的是现在这一份，之后改了不跟着变

        def go() -> None:
            try:
                got = ask_it(r, accounts)
            except Exception:  # noqa: BLE001  问不成就是没问到，不能连累别的计划
                log.exception("问保证金出错")
                got = Answer("unknown")
            q.at = self.t.now()
            q.answer = got

        self.spawn(go)
        return q

    def refuse(self, r: Any, why: str) -> None:
        """钱不够、或一直没问到，这条不开始，右上角提醒。"""
        r.state, r.note = "没跑", why
        with self.t.store.together():
            self.t.store.save(self.t)
            self.t.store.tell(self.t.now(), r.plan["num"], True, f"AT{r.plan['num']} 没跑：{why}")

    def tick(self) -> None:
        """回话到了、轮到下一条了，马上接着办，不等下一根 5 秒线。"""
        for r in list(self.t.runners.values()):
            f = self.t.feeds[r.plan["symbol"]]
            if r.state != "待开" or r.plan["plan_id"] not in self.tried or not f.recent or self.t.feed_error(r.plan["symbol"]):
                continue
            end = f.recent[-1][0] + 5
            self.t._start(r, [m for m in f.minutes if m[0] + 60 <= end], f.last)

    # ---------- 等到什么时候 ----------
    def until(self, r: Any) -> float:
        p = r.plan
        late = p["start_ts"] + LATE
        return min(late, p["end_ts"] - LEAST, next_stop(p["symbol"], p["start_ts"]) - LEAST) if p["plan_id"] in self.tried else late

    def unasked(self, r: Any) -> str:
        return UNASKED if r.plan["plan_id"] in self.tried else ""

    # ---------- 轮到谁 ----------
    def _others_turn(self, r: Any) -> bool:
        t, now = self.t, self.t.now()
        for x in t.runners.values():
            if x is r:
                continue
            if x.running and not self._settled(x):
                return True
            if x.state == "待开" and x.plan["plan_id"] == self.turn and self.q and x.plan["start_ts"] <= now and not t.feed_error(x.plan["symbol"]):
                return True
        return False

    def _someone_first(self, r: Any) -> bool:
        """有别的到点了、在等着问，而且比这条更久没轮到。"""
        t, now, mine = self.t, self.t.now(), self.last.get(r.plan["plan_id"], 0)
        for x in t.runners.values():
            pid = x.plan["plan_id"]
            if x is r or x.state != "待开" or pid not in self.tried or x.plan["start_ts"] > now or now < self.again.get(pid, 0.0):
                continue
            if self.last.get(pid, 0) < mine and not t.feed_error(x.plan["symbol"]):
                return True
        return False

    def _settled(self, x: Any) -> bool:
        """这条要挂的进场单，盈透都收下了；停了开仓的，进场单都撤完了。撤了重挂的只看新的那张；眼下本来就不挂的不用等。"""
        mine = [o for o in x.mine(self.t) if o.kind == "entry"]
        if x.holds or x.job and x.job.what == "all" or x.kept or x.rules is None:
            return all(o.done for o in mine)
        if any(not o.done and (o.ending or o.state == "new" or not (o.status or o.filled)) for o in mine):  # 有在撤的、还没收下的
            return False
        if x.job:  # 只平一部分，这会儿不挂新的
            return True
        got = {o.want for o in mine if not o.done}
        return all(w.is_closed or w.parked or w.client_order_id in got or x._resting(self.t, w) for w in x.rules.wants.values() if w.role[0] in ("E", "GE"))
