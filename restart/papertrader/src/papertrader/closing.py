"""平仓三步（需求单 2026-12-31）：先和盈透核对 → 撤保护单 → 都确认撤了，才按核对过的数平。

- 核对就是 gateway.prove：从此刻起重新要一轮挂单、成交、持仓。没收齐之前止盈、止损、到点单一张不动。
- 核对完以后又有成交、或者持仓变了，发单前再核对一轮；外面有一张没了结的平仓单，就不发第二张。
- 不管停在哪一步，手里有股、止损不够、外面又没有平仓单，满 2 秒就补一张单独的止损（solo，记在 flat 账上）。
- 说不准的时候宁可少挂（用户 2027-01-01 定）：不会反手，可能有几股短时没止损。所以几种算法取最小的；
  没确认撤掉的止损、没了结的平仓单都算它还在；核对完就不用再猜。
"""

from __future__ import annotations

from typing import Any

from papertrader import keep

COVER = 2           # 没有止损多久就补一张；没动静多久就去查
SLOW = 5            # 一步卡了多久就提醒
STALE = 30          # 平仓单多久没确认就撤了重来
DUE = 10            # 离到点单生效还剩几秒，就当它会成交
RECHECK = 10        # 对不上时隔多久再核对一次
TRIES = 20          # 补的止损最多发几次
NO_ANSWER = "和盈透还没核对完，先不平"
NO_CANCEL = "撤单没确认，等着，先不平仓"
NO_SHARES = "盈透那边没有这些股，没有平，请自己核对"
CROSSES = "平掉这一部分，整只会变成反方向，没有平，请自己核对"
NO_STOP = "止损一直挂不上，请用盈透软件处理"
NO_ECHO = "平仓单发出去了，盈透没确认，等着"
OFF = "持仓和盈透对不上，只平对得上的"
NOTES = (NO_ANSWER, NO_CANCEL, NO_SHARES, CROSSES, NO_STOP, NO_ECHO)


def work(t: Any, r: Any) -> None:
    j, now = r.job, t.now()
    books = r.books(j.what)
    j.since = j.since or now
    mine = [o for o in r.open(t) if j.what == "all" or o.book[0] == j.what[0] or o.book == "flat"]  # 这一边还没成交的进场单也算
    net = sum(r.pos.get(k, 0) for k in books)
    if net == 0:
        for o in mine:
            t.cancel(o)
        if mine:
            look_again(t, r, mine)
            return _slow(t, r, j.since, NO_CANCEL)
        r.note = "" if r.note in NOTES else r.note
        return r._closed(t, books)
    _cover(t, r, net, mine)
    entries = [o for o in mine if o.kind == "entry"]
    for o in entries:
        t.cancel(o)
    if j.phase == "check":
        if entries:
            look_again(t, r, entries)
            return _slow(t, r, j.since, NO_CANCEL)
        if not _proved(t, r):
            return _slow(t, r, j.since, NO_ANSWER)
        if _crosses(t, r, net):  # 保护单还在，先别动
            look_again(t, r, every=RECHECK)
            return _say(t, r, CROSSES)
        j.phase, j.since = "cancel", now
    if j.phase == "close" and any(o.book != "flat" for o in mine):  # 以为没了的保护单又列出来了，先撤干净
        j.phase, j.since = "cancel", now
    if j.phase == "cancel":
        old = [o for o in mine if not spare(o)]
        for o in old:
            t.cancel(o)
        if old:
            look_again(t, r, old)
            return _slow(t, r, j.since, NO_CANCEL)
        j.phase, j.since = "close", now
    r._flatten(t, net, [o for o in mine if o.book == "flat" and not spare(o)])


def spare(o: Any) -> bool:
    """平仓途中补的那张止损。"""
    return o.kind == "solo" and o.book == "flat"


# ---------- 核对 ----------
def _ask(t: Any, r: Any) -> None:
    r.job.turn, r.job.asked, r.job.proof, r.job.swing = t.gw.prove(rush=True), t.now(), None, t.swing(r.con_id)


def look_again(t: Any, r: Any, waiting: Any = (), every: float = COVER) -> None:
    """等着回话的单迟迟没动静，也许早就没了、成交了：重新查一轮。从最近一次发出去算起，不从上次核对算。"""
    j = r.job
    if not j.turn and t.now() - max([j.asked, j.since, *(max(o.asked, o.born) for o in waiting)]) >= every:
        _ask(t, r)


def _now(t: Any, r: Any) -> tuple[int, int, int]:
    return r.net, t.held.get(r.con_id, 0), t.swing(r.con_id)


def _proved(t: Any, r: Any) -> bool:
    """核对过，而且从那以后没有新成交、持仓没变。没有就去要。"""
    j = r.job
    if j.proof == _now(t, r):
        return True
    if not j.turn and not (j.vague and t.now() - j.asked < min(j.vague, 5)):
        _ask(t, r)
    return False


def ready(t: Any, r: Any) -> bool:
    """刚核对过，可以发一张；用过就作废。"""
    if not _proved(t, r):
        return False
    r.job.proof = None
    return True


def doubt(t: Any, r: Any, turn: int) -> None:
    """有一张单说不清还在不在：以前核对的都不算，等第 turn 次的挂单、成交、持仓全齐。"""
    if r.job:
        r.job.turn, r.job.proof, r.job.asked, r.job.swing = turn, None, t.now(), t.swing(r.con_id)


def proved(t: Any, turn: int, held: dict[int, int]) -> None:
    """查完一轮。held：合约 → 持仓，没列出的是 0。"""
    for r in t.runners.values():
        j = r.job
        if not (j and r.running and 0 < j.turn <= turn):
            continue
        j.turn, have = 0, held.get(r.con_id, 0)
        newer = t.told.get(r.con_id, 0.0) >= t.gw.held_at and t.held.get(r.con_id, 0) != have  # 问的时候又推来了新的持仓
        moved = t.swing(r.con_id) != j.swing  # 问的时候自己又有成交，这份持仓算没算进去说不准
        late = any(o.ib_filled > o.filled for o in r.mine(t))  # 盈透说成交了，明细却没给
        j.vague = j.vague + 1 if newer or moved or late else 0  # 说不清的，隔一秒再要一轮，连着说不清就隔久一点
        if not newer and not moved:
            t.on_position(r.con_id, have, sure=not late)
        j.proof = None if j.vague else _now(t, r)
        r.sync(t)


def room(t: Any, r: Any, net: int) -> int:
    """这一部分最多能平几股。账上的、盈透报的、盈透报的再算上那以后自己的成交，取最小的；方向相反就是 0。
    持仓先到、成交后到时会少算，核对完就准了。"""
    s, what = 1 if net > 0 else -1, r.job.what
    gone = sum(o.sold - o.filled for o in r.mine(t) if o.kind != "entry" and o.side == -s and (what == "all" or o.book[0] == what[0] or o.book == "flat"))  # 说平掉了、明细还没到的
    have = min(t.held.get(r.con_id, 0) * s, t.have(r.con_id, s) * s)
    return max(0, min(abs(net) - gone, have, have - (r.net - net) * s))


def _crosses(t: Any, r: Any, net: int) -> bool:
    """手里多空都有，只平一部分：平完整只股票会反过来。"""
    have, s = t.held.get(r.con_id, 0), 1 if net > 0 else -1
    return (r.net - net) * s < 0 and have * s < min(abs(net), (have - (r.net - net)) * s)


def too_many(t: Any, r: Any, net: int, live: list[Any]) -> bool:
    """外面的平仓单比手里的多。消息先后不齐时也会这样，先核对；核对完还是多、或者等了 2 秒，就撤。"""
    j = r.job
    if sum(o.qty - o.sold for o in live) <= room(t, r, net):
        j.hazy = 0.0
        return False
    j.hazy = j.hazy or t.now()
    if _proved(t, r):
        r.trouble(OFF)
    elif t.now() - j.hazy < COVER:
        return True
    for o in r.open(t):
        if o.book == "flat":
            t.cancel(o)
    return True


def silent(t: Any, r: Any, orders: list[Any]) -> None:
    """平仓单发出去，盈透一直不说收下：提醒，太久就撤了重来。"""
    late = [o for o in orders if o.state == "new" and t.now() - o.born > SLOW]
    if late:
        _say(t, r, NO_ECHO)
    for o in late:
        if t.now() - o.born > STALE:
            t.cancel(o)


def clear(t: Any, r: Any, net: int) -> bool:
    """能不能发平仓单：核对过、手里真有、补的止损也确认撤了。"""
    if not _proved(t, r):
        _slow(t, r, r.job.asked, NO_ANSWER)
        return False
    if _crosses(t, r, net):
        look_again(t, r, every=RECHECK)
        _say(t, r, CROSSES)
        return False
    if room(t, r, net) < abs(net):
        r.trouble(OFF)
    if not room(t, r, net):
        look_again(t, r, every=RECHECK)
        _say(t, r, NO_SHARES)
        return False
    extra = [o for o in r.open(t) if spare(o)]
    for o in extra:
        t.cancel(o)
    if extra:
        look_again(t, r, extra)
        return False
    r.note = "" if r.note in NOTES else r.note
    r.job.proof = None  # 一次核对只发一张，要再发就再核对
    return True


# ---------- 止损不能断 ----------
def _cover(t: Any, r: Any, net: int, mine: list[Any]) -> None:
    j, now, side = r.job, t.now(), -1 if net > 0 else 1
    stops = [o for o in mine if o.state != "dead" and o.trigger and o.side == side and not (o.parent and t.orders[o.parent].left)]
    lack = room(t, r, net) - sum(max(0, o.qty - o.sold) for o in stops)
    lack -= sum(max(0, o.qty - o.sold) for o in mine if o.kind == "clock" and o.state != "dead" and o.side == side and now >= o.after - DUE and not (o.parent and t.orders[o.parent].left))  # 没撤掉的到点单马上要成交，不能再和止损一起卖
    closes = [o for o in mine if o.kind == "close" and o.state != "dead"]  # 没回音的、撤了没确认的也可能成交，不能再补止损
    if any(o.state == "live" and not o.ending for o in closes):
        for o in stops:
            if spare(o):
                t.cancel(o)
    for o in [x for x in stops if spare(x) and x.ending]:  # 撤了没回话的接着撤
        t.cancel(o)
    for o in [x for x in stops if spare(x) and x.state == "live" and not x.ending]:  # 手里的变少了，补的跟着减
        if lack >= 0:
            break
        if o.qty - o.sold <= -lack:
            lack += o.qty - o.sold
            t.cancel(o)
        else:
            t.change(o, qty=o.qty + lack)
            lack = 0
    if lack <= 0 or closes:
        j.bare = 0.0
        return
    j.bare = j.bare or now
    if now - j.bare < COVER or now < j.cover_at:
        return
    if j.covers >= TRIES:
        return _say(t, r, NO_STOP)
    j.covers, j.bare = j.covers + 1, 0.0
    trigger = r._r(r.plan["stop_low"] if side < 0 else r.plan["stop_high"])
    o = t.new(r, "solo", "flat", side, min(lack, t.max_qty(r)), r._slack(side, trigger), trigger=trigger)
    t.send(o)
    mine.append(o)


# ---------- 提醒 ----------
def _slow(t: Any, r: Any, since: float, why: str) -> None:
    if t.now() - since > SLOW:
        _say(t, r, why)


def _say(t: Any, r: Any, why: str) -> None:
    """卡住了：页面上写着，右上角每种原因提醒一次。"""
    r.note = NO_STOP if NO_STOP in r.job.told else why  # 没有止损最要紧，别的不盖掉它
    if why in r.job.told:
        return
    r.job.told = (*r.job.told, why)
    r.note = why
    stops = sum(o.left for o in r.open(t) if o.trigger and o.state == "live" and not (o.parent and t.orders[o.parent].left))
    unsure = any(o.trigger and o.ending for o in r.open(t))
    t.store.tell(t.now(), r.plan["num"], True, f"AT{r.plan['num']} 平仓卡住：{why}，账上还有 {keep.count(r, r.net)}，止损{'不确定' if unsure else ' ' + keep.count(r, stops)}")
