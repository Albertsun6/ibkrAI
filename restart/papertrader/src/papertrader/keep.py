"""留仓：这条计划的挂单全撤，股留着。撤完重新查一轮，对上了才算结束。

标记（Runner.kept）永久有效：断线、重启、过了截止、已经结束都还算数。有标记的计划只撤单、查单、记账，
不发新单、不改单、不平仓。发单出口（Trader.flush、guard.py）各再拦一道。
"""

from __future__ import annotations

from typing import Any

WAIT = 60  # 成交明细等多久没来就提醒
NAMES = {"entry": "进场单", "take": "止盈", "stop": "止损", "close": "到点单"}


def refuse(t: Any, r: Any) -> str:
    """现在能不能留仓。"""
    if r.job or r.rules.asked or any(o.book == "flat" for o in r.open(t)):
        return "正在平仓，不能留仓"
    if not t.ready:
        return "没连上盈透，现在不能留仓"
    if t.now() >= r.plan["end_ts"] - 30:
        return "快到截止时间了，来不及留仓"
    return ""


def accept(t: Any, r: Any) -> None:
    """记下标记。排着队还没发的一律不发了。撤单由 step 做。"""
    r.kept = {"at": t.now(), "was": r.net, "turn": 0, "asked": 0.0, "late": 0, "wait": 0.0, "done": None}
    r.rules.active, r.note = False, ""
    r.holds.pop("user", None)
    r.holds.pop("feed", None)
    for what, o in t.outbox:
        if what == "place" and o.plan_id == r.plan["plan_id"]:
            drop(t, o)


def drop(t: Any, o: Any) -> None:
    """这张不发了：新单当没有过，改单退回盈透那边的样子。"""
    if o.state == "new":
        t._unsent(o)
    else:
        t._undo(o)


def step(t: Any, r: Any) -> None:
    """没撤掉的接着撤（同一张 5 秒一次）；都有结果了，重新查一轮。"""
    k, left = r.kept, r.open(t)
    for o in left:
        if o.state != "dead" and not o.alien:
            t.cancel(o)
    k["wait"] = (k["wait"] or t.now()) if any(o.state == "dead" for o in left) else 0.0
    if left:
        k["turn"] = 0
    elif not k["turn"] and t.now() - k["asked"] >= 1:
        k["turn"], k["asked"] = t.gw.prove(), t.now()


def proved(t: Any, turn: int, alive: set[int], held: dict[int, int]) -> None:
    """查完一轮。alive：盈透那边还挂着的单号；held：合约 → 持仓。"""
    for r in t.runners.values():
        k = r.kept
        if not (k and r.running and 0 < k["turn"] <= turn):
            continue
        k["turn"] = 0
        moved = [o for o in r.mine(t) if o.perm and o.perm in t.others]  # 换了单号还挂着，撤不了
        for o in moved:
            o.state, o.alien = "live", True
        if back := [o for o in r.mine(t) if o.oid in alive]:  # 说撤了其实还在
            for o in back:
                o.qty = max(o.qty, o.filled + 1)  # 还在就是没做完
                o.state, o.ending, o.lost = "live", True, False  # 照样隔 5 秒才再撤，不然一来一回停不下来
            r.sync(t)
        elif not moved and not r.open(t):
            k["done"] = {"at": t.now(), "price": t.last(r.plan["symbol"]), "net": r.net, "held": held.get(r.con_id, 0)}
            r.state = "已结束"


def filled(r: Any, qty: int) -> None:
    """只记账。没结束的重新查一轮。"""
    r.kept["turn"] = 0
    if not r.running:
        r.kept["late"] += qty


def back(r: Any) -> None:
    """结束以后又冒出来一张活着的单：接着撤，不重新开跑。"""
    r.state, r.kept["done"], r.kept["turn"] = "运行", None, 0


# ---------- 给页面看的 ----------
def count(r: Any, n: int) -> str:
    return f"{'空 ' if n < 0 else ''}{abs(n):,} {'手' if r.sec_type == 'FUT' else '股'}"


def turned(r: Any) -> bool:
    return r.net * r.kept["was"] < 0


def left(t: Any, r: Any) -> str:
    """还有几张没撤掉。到点平仓单也算。"""
    work = r.open(t)
    if not work:
        return "核对中"
    said, n = "", sum(o.state == "dead" for o in work)  # 盈透说成交了，明细还没到
    if n:
        said = f"等 {n} 张的成交明细，账上 {count(r, r.net)}，盈透 {count(r, t.held.get(r.con_id, 0))}"
    if n == len(work):
        return said
    work = [o for o in work if o.state != "dead"]
    clocks, odd = sum(o.kind == "clock" for o in work), sum(o.alien for o in work)
    out = f"还有 {len(work)} 张没撤掉"
    if clocks:
        out += f"，到点单 {clocks} 张" + ("，可能被盈透平掉" if t.now() >= r.plan["end_ts"] else "")
    return out + (f"，{odd} 张和盈透对不上，没撤，请核对" if odd else "") + (f"，{said}" if said else "")


def alarm(t: Any, r: Any) -> str:
    """要弹提醒的。"""
    if turned(r):
        return f"留仓时反了方向，现在{'多 ' if r.net > 0 else ''}{count(r, r.net)}，请核对"
    if r.running and r.kept["wait"] and t.now() - r.kept["wait"] >= WAIT:
        return "留仓" + left(t, r) + "，请核对"
    if r.running and (any(o.alien for o in r.open(t)) or t.now() >= r.plan["end_ts"] and r.open(t)):
        return "留仓" + left(t, r)
    return ""


def result(r: Any) -> str:
    """结束时的一句话。"""
    k, end = r.kept, r.kept["done"]
    got: dict[str, int] = {}
    for f in r.fills:
        if f.ts >= int(k["at"]):
            got[f.kind] = got.get(f.kind, 0) + f.qty
    out = [f"{'反了方向，' if turned(r) else ''}留仓 {count(r, r.net)}" if r.net else "没留住" if k["was"] else "挂单已撤，手里没股"]
    out += [f"{NAMES.get(kind, kind)}成交 {count(r, n)}" + ("，被盈透平掉" if kind == "close" else "") for kind, n in got.items()]
    if end["held"] not in (r.net, end["net"]):
        out.append(f"盈透那边是 {count(r, end['held'])}，请核对")
    if k["late"]:
        out.append(f"结束后又成交 {count(r, k['late'])}，请核对")
    return "，".join(out)
