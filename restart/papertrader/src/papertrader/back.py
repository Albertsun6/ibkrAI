"""断线恢复后检查一遍，再提醒用户（用户 2026-12-31 定）。断线期间不加任何处理。

只看、只记，不发单、不撤单、不平仓；补止损、对不上就停，照旧由 Runner 和 Trader 做。
断线那一刻在跑的每条计划记一份 Runner.away，跟着账一起存，重开也接得上。连上后查三样：这段时间成交了什么、
持仓对不对得上、手里每一股有没有止损。查完存一条提醒，合天来取。查到一半又断了，就并进下一次。
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from papertrader.keep import count

log = logging.getLogger("papertrader")
LIMIT = 90      # 连上后最多查多久
QUIET = 45      # 平时每 20 秒就要一次挂单，这么久没收到盈透的消息，就是断了或者电脑睡着了
WAKE = 120      # 睡醒后这么久之内说断线，从睡着前算起


def heard(t: Any) -> None:
    """收到盈透一条消息。在读取线程里叫。"""
    now = t.now()
    if t.heard and now - t.heard > QUIET:
        t.gap = (t.heard, now)
    t.heard = now


def lost(t: Any) -> None:
    """断线了，或者刚连上才发现断过。已经记着的不重记。"""
    (slept, woke), t.gap = t.gap, (0.0, 0.0)  # 一段睡眠只算一次
    asleep = slept and t.now() - woke < WAKE
    was, t.heard = t.heard, t.now() if t.heard else 0.0  # 断的这段记过了，后面来的消息不再当成又睡了一觉
    for r in t.runners.values():
        if r.running and r.away is None:  # 没连上过就是刚重开，用上次存下来的
            n = sum(f.got < woke for f in r.fills) if asleep else len(r.fills)  # 睡醒后先到的成交，也是断的这段里的
            r.away = {"since": (slept if asleep else was) if t.connected else r.heard, "fills": n, "back": 0.0, "due": 0.0, "bare": 0, "odd": [], "told": False}


def returned(t: Any) -> None:
    """连上了。自己断开重来的不算新的一次，接着原来的 90 秒。"""
    lost(t)
    t.stops = {}
    for r in t.runners.values():
        a = r.away
        if a and (not a["back"] or t.connected and r.running):
            a["back"], a["due"] = t.now(), t.now() + LIMIT


def broke(t: Any, own: bool) -> None:
    lost(t)
    for r in t.runners.values():
        if r.away and t.connected and not own:
            r.away["back"] = 0.0


def synced(t: Any) -> None:
    """要的都到齐了，程序还没动手补：先记下恢复时有几股没有止损。"""
    for r in t.runners.values():
        if a := r.away:
            a["bare"] = max(a["bare"], bare(t, r))
            if a["told"]:  # 说过「没做完」以后才到齐，重新查
                a["due"] = t.now() + LIMIT


def reported(t: Any, o: Any, total: int) -> None:
    """盈透亲口说这张单活着，一共 total 股。"""
    for box in (t.stops, t.listing):
        box[o.oid] = total


def unsure(t: Any, oid: int) -> None:
    for box in (t.stops, t.listing):
        box.pop(oid, None)


def sure(t: Any, o: Any) -> int:
    """这张止损确认能护住几股：这次连上后盈透报过，已经生效，也没在撤。"""
    if not o.trigger or o.done or o.ending or o.state != "live" or o.parent and t.orders[o.parent].left:
        return 0
    return max(0, min(o.left, t.stops.get(o.oid, 0) - o.sold))


def bare(t: Any, r: Any) -> int:
    """手里还有几股没有确认的止损。留仓的本来就没有，不算。"""
    if r.kept:
        return 0
    work = [o for o in r.open(t) if o.trigger]
    parts = {key: (n, {key}) for key, n in r.pos.items()}
    if r.job:  # 正在平的那几本账合在一起平
        what = r.books(r.job.what)
        parts = {k: v for k, v in parts.items() if k not in what} | {"flat": (sum(r.pos[k] for k in what), {*what, "flat"})}
    return sum(max(0, abs(n) - sum(sure(t, o) for o in work if o.book in books and o.side * n < 0)) for n, books in parts.values())


def check(t: Any) -> None:
    """每一拍看一次。查清楚了、或者时间到了，就存一条提醒。"""
    done = []
    for r in t.runners.values():
        a = r.away
        if not a or not a["back"]:
            continue
        late = t.now() > a["due"]
        if not t.ready:
            if late and not a["told"]:
                done.append((r, {**a, "told": True}, True, f"{gone(r, a)}，检查没做完，请看盈透"))
            continue
        short, off = bare(t, r), t.held.get(r.con_id, 0) != r.net
        vague = any(o.ib_filled > o.filled for o in r.mine(t))
        asked = not r.kept and any(o.trigger and o.before is not None and not o.ending for o in r.open(t))  # 止损改过，盈透还没认
        busy = bool(r.job) and not r.job.price or vague or asked or short or off and not any("持仓对不上" in x for x in a["odd"])
        if busy and not late:
            continue
        done.append((r, None, *words(r, a, short, off, vague, bool(busy))))
    if done:
        tell(t, done)


def words(r: Any, a: dict[str, Any], short: int, off: bool, vague: bool, busy: bool) -> tuple[bool, str]:
    """（要不要醒目，说什么）。"""
    odd = [x if r.flat and not off else x.replace("，已平掉", "，正在平") for x in a["odd"]]
    seen = any("持仓对不上" in x for x in odd)
    if off != seen:
        odd.append("持仓对不上" if off else "后来对上了")
    if short:
        odd.append(f"{count(r, short)}没有确认到止损")
    elif a["bare"] and not any("止损挂不上" in x for x in odd):
        odd.append(f"恢复时 {count(r, a['bare'])}没有止损" + ("，已平掉" if r.flat and not off else "" if r.kept or busy else "，已补上"))
    if vague:
        odd.append("成交明细没到齐，请核对")
    if busy:
        odd.append("检查没做完，请看盈透")
    n = len(r.fills) - a["fills"]
    out = [gone(r, a), *odd] + ([f"成交 {n} 笔"] if n else [] if vague or any("更正过成交" in x for x in odd) else ["没有成交"])
    longs, shorts = (sum(max(0, v * s) for v in r.pos.values()) for s in (1, -1))
    if longs and shorts:
        out.append(f"持有 {count(r, longs)}、{count(r, -shorts)}")
    elif r.net:
        out.append(f"持有 {count(r, r.net)}")
    elif n:
        out.append("手里没股")
    if r.kept:
        out.append("留仓中" if r.running else "已留仓")
    elif not r.running:
        out.append("已收工")
    elif (longs or shorts) and not (short or busy or off):
        out.append("平仓单挂着，止损齐" if r.job else "止损齐")
    return bool(odd), "，".join(out)


def gone(r: Any, a: dict[str, Any]) -> str:
    n = round(a["back"] - a["since"])
    if not a["since"] or n < 0:
        said = "断过线，断了多久不清楚"
    elif n < 60:
        said = f"断线 {n} 秒"
    else:
        m = round(n / 60)
        said = f"断线 {m} 分钟" if m < 60 else f"断线 {m // 60} 小时" + (f" {m % 60} 分钟" if m % 60 else "")
    return f"AT{r.plan['num']} {said}，已恢复"


def tell(t: Any, done: list[tuple]) -> None:
    """提醒和账一起落盘：中间被杀，要么已经说过，要么重开后接着查。没存进去就当没说过，下一拍再来。"""
    was = [(r, r.away) for r, *_ in done]
    for r, after, *_ in done:
        r.away = after
    try:
        with t.store.together():
            t.store.save(t)
            for r, _, bad, text in done:
                t.store.tell(t.now(), r.plan["num"], bad, text)
    except sqlite3.Error:
        log.exception("提醒没存进去")
        for r, a in was:
            r.away = a
        return
    for *_, text in done:
        log.info("%s", text)
