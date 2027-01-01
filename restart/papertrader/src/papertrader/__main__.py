"""python -m papertrader --data-dir 目录 --port 4002。由合天在计划快开始时拉起（ADR-0043），都做完自己退出。

实盘多带一个 --live（ADR-0042）：只做用户逐条确认过的。
"""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import signal
import sys
import time
from pathlib import Path
from typing import Any

from ibkr_engine.grid import paper as switch
from ibkr_engine.orderd.place import Place
from papertrader import afford, guard, live
from papertrader.gateway import Gateway
from papertrader.runner import LATE
from papertrader.store import COMMAND_TTL, Store, replaced
from papertrader.trader import Trader, same_contract

log = logging.getLogger("papertrader")
EARLY = 900     # 开始前多久开始看行情
RETRY = 5       # 断线后隔多久再连
HELLO = 30      # 连上后多久没打招呼就断开重来
STUCK = 10      # 断线前要的那份挂单多久没回音，就不等了，断开重来
SNAPSHOT = 20   # 隔多久要一份全部挂单来核对
REASK = 10      # 查合约多久没回话就再查，断线时问的不会有回话
LINGER = 120    # 都做完后再守多久，等迟到的成交


class App:
    def __init__(self, store: Any, trader: Trader, gw: Any) -> None:
        self.store, self.t, self.gw = store, trader, gw
        self.asked: dict[str, float] = {}  # 正在查合约的，什么时候问的
        trader.latest = lambda p: next((x for x in store.plans() if x["plan_id"] == p["plan_id"]), None)
        self.next_connect = self.next_snapshot = self.next_plans = self.next_minds = 0.0
        self.quit = False
        self.idle = 0.0

    def plans(self) -> None:
        """把快开始的计划接进来。开始前改过的跟着改，删掉的去掉。"""
        now, t = self.t.now(), self.t
        rows = {p["plan_id"]: p for p in self.store.plans() if t.venue.wants(p)}
        for pid, r in list(t.runners.items()):
            if r.state == "待开":
                if pid not in rows or not same_contract(rows[pid], r.plan) or rows[pid]["start_ts"] > now + EARLY:
                    del t.runners[pid]
                else:
                    r.plan = rows[pid]
            elif not r.running and rows.get(pid, r.plan)["end_ts"] < now - 2 * 86400:  # 早就收工的只留成交，单子不用再记
                gone = {o.oid for o in r.mine(t)}
                t.orders = {k: v for k, v in t.orders.items() if k not in gone}
                t.seen = {k: v for k, v in t.seen.items() if v[0] not in gone}
        for pid, p in rows.items():
            if pid in t.runners or p["start_ts"] - EARLY > now:
                continue
            if now > p["start_ts"] + LATE:
                if pid in self.asked:
                    self._add(p, 0, "", 0.0, "盈透一直没回合约资料，没开始", self.asked[pid])
                continue
            at = time.monotonic()
            if at - self.asked.get(pid, -REASK) < REASK:
                continue
            self.asked[pid] = at
            self.gw.resolve(p, lambda con_id, kind, tick, error, p=p, at=at: self._add(p, con_id, kind, tick, error, at))
        live = {r.plan["symbol"]: r for r in t.runners.values() if r.state in ("待开", "运行")}
        for symbol, r in live.items():
            self.gw.watch(symbol, r.con_id, r.sec_type)
        for symbol in [s for s in self.gw.watching if s not in live]:
            self.gw.unwatch(symbol)
            t.feeds[symbol].forget()
        later = [p for pid, p in rows.items() if p["start_ts"] + LATE > now and pid not in t.runners]
        if not live and later and min(p["start_ts"] for p in later) > now + EARLY and replaced():  # 更新过了：以后的留给新版，快开始时合天会拉起来
            later = []
        self.idle = 0.0 if live or later else self.idle or now
        if self.idle and now - self.idle > LINGER:
            self.quit = True

    def _add(self, p: dict[str, Any], con_id: int, kind: str, tick: float, error: str, at: float) -> None:
        pid = p["plan_id"]
        last = self.asked.get(pid) == at
        if pid in self.t.runners or error and not last:  # 已经接进来了；或者后来又问过一次，前一次的报错不算
            return
        row = next((x for x in self.store.plans() if x["plan_id"] == pid), None)
        if row and not same_contract(row, p):  # 查的这几秒里换了标的，这份不算，马上重新查
            if last:
                del self.asked[pid]
            return
        self.asked.pop(pid, None)
        if not row:  # 查合约这几秒里被停掉了
            return
        r = self.t.add(p, con_id, kind or "STK", tick or 0.01)
        if error:
            r.state, r.note = "没跑", error

    def commands(self) -> None:
        for cid, at, plan_id, action, price, token in self.store.commands():
            if action == "keep":
                self._keep(cid, at, plan_id)
                continue
            if not self.store.claim(cid):
                continue
            if self.t.now() - at > COMMAND_TTL:
                said = "等太久了，没有执行"
            else:
                log.info("指令 %s %s %s", plan_id, action, price or "")
                said = self.t.command(plan_id, action, price, token)
            self.t.flush()
            self.store.save(self.t)  # 先落盘再回话：回了「办了」就算马上被杀，重启后也是办了的样子
            self.store.reply(cid, said)

    def _keep(self, cid: int, at: float, plan_id: str) -> None:
        """留仓：接指令、记标记、回话一起落盘，然后才撤单。中间被杀，要么已经算数，要么重启后接着办。"""
        late = self.t.now() - at > COMMAND_TTL
        if not self.t.ready and not late:  # 刚重启还没核对完。页面等不及会自己作废，不会过一会儿又做
            return
        r = self.t.runners.get(plan_id)
        was = r and r.kept
        try:
            with self.store.together():
                if not self.store.claim(cid):
                    return
                log.info("指令 %s keep", plan_id)
                said = "等太久了，没有执行" if late else self.t.command(plan_id, "keep")
                self.store.save(self.t)
                self.store.reply(cid, said)
        except BaseException:  # 没存成就是没留仓，页面别写成在留仓
            if r:
                r.kept = was
            raise
        self.t.flush()

    def _reset(self, now: float) -> None:
        self.gw.close()
        if self.t.connected:
            self.t.on_disconnected(own=True)
        self.next_connect = now + RETRY  # 等 Gateway 放掉这个编号，不然会说被占用

    def once(self, wait: float = 0.5) -> None:
        now = time.monotonic()
        if not self.gw.alive() and now >= self.next_connect:
            if self.t.connected:
                self.t.on_disconnected()
            self.next_connect = now + RETRY
            self.gw.connect()
        elif self.gw.alive() and not self.gw.up and now - self.gw.hello > HELLO:  # 连上了却一直不打招呼，断开重来
            self._reset(now)
        elif self.gw.alive() and self.gw.up and self.t.connected and not self.t.synced and now - self.gw.asked > (STUCK if self.gw.torn else self.gw.patience):  # 要的一直没给全
            self.gw.slips += self.gw._hurry()
            self._reset(now)
        self.gw.pump(wait)
        if self.gw.alive() and self.gw.up and self.t.connected and self.gw.stalled():  # 先看排着的回话，电脑睡醒时不算卡住
            self._reset(now)
        if self.gw.fatal:
            self.quit, self.t.error = True, self.gw.fatal
        self.commands()
        if self.t.ready:
            if now >= self.next_plans:
                self.next_plans = now + 2
                self.plans()
            if now >= self.next_snapshot:
                self.next_snapshot = now + SNAPSHOT
                self.gw.refresh()
        if self.t.venue.name == "live" and now >= self.next_minds:  # 没连上时也要报，页面靠它知道管着哪几条
            self.next_minds = now + 1
            self.t.minds = [p["plan_id"] for p in self.store.plans() if self.t.venue.wants(p)]
        self.t.tick()
        self.t.flush()
        self.store.save(self.t)
        self.store.publish({**self.t.view(), "stopped": self.quit})


def live_venue(store: Store, port: int) -> live.Live:
    """实盘启动前要齐的几样，缺一样就抛 Refused。"""
    if not switch.LIVE_OPEN:
        raise guard.Refused("实盘还没开放")
    if port not in live.PORTS:
        raise guard.Refused(f"{port} 不是实盘端口")
    account = switch.read_account(store.dir)
    if not account:
        raise guard.Refused("还没设实盘账号")
    return live.Live(account, store.confirmed)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--desk", type=int, default=0, help="手动下单程序的编号，开始前请它代问保证金；没给就问不到，不会开始")
    args = ap.parse_args(argv)
    if not args.live and args.port not in guard.PAPER_PORTS:
        print(f"{args.port} 不是模拟盘端口，不启动", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("ibapi").setLevel(logging.ERROR)  # 它的日志会写出账户号
    name = "live" if args.live else "paper"
    store = Store(args.data_dir, name)
    lock = open(store.folder / f"{name}.lock", "w")  # noqa: SIM115  进程活着就一直占着
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("已经有一个在跑", file=sys.stderr)
        return 3
    venue: Any = guard.PAPER
    if args.live:
        try:
            venue = live_venue(store, args.port)
        except guard.Refused as exc:
            return _refuse(store, str(exc), 2)
    trader = Trader(store, venue=venue)
    try:
        store.load(trader)
    except Exception as exc:  # noqa: BLE001  读不出来就不能接着管
        log.exception("上次的记录读不出来")
        return _refuse(store, f"上次的记录读不出来（{exc}）。先在盈透软件里看看有没有没平的", 4)
    for r in trader.runners.values():
        trader.feeds.setdefault(r.plan["symbol"], type(trader).feed_for(r))
    gw = trader.gw = Gateway(trader, args.port)
    app = App(store, trader, gw)
    if args.desk:
        trader.afford.ask = afford.asker(Place.of(args.data_dir, args.port, args.desk, name))
    signal.signal(signal.SIGTERM, lambda *_: setattr(app, "quit", True))
    signal.signal(signal.SIGINT, lambda *_: setattr(app, "quit", True))
    try:
        while not app.quit:
            app.once()
    except Exception as exc:
        log.exception("出错停了")
        store.publish({**trader.view(), "stopped": True, "error": f"下单程序出错停了（{exc}）。合天会再拉起来接着管"[:200]})
        raise
    finally:
        gw.close()
    store.publish({**trader.view(), "stopped": True})
    return 5 if gw.fatal else 0


def _refuse(store: Store, why: str, code: int) -> int:
    try:  # 上次管着哪几条要留着，合天靠它知道还有没做完的，会提醒、会再试
        plans = json.loads((store.folder / f"{store.name}_status.json").read_text(encoding="utf-8"))["plans"]
    except (OSError, ValueError, KeyError):
        plans = {}
    store.publish({"at": time.time(), "connected": False, "plans": plans, "stopped": True, "error": why})
    return code


if __name__ == "__main__":
    raise SystemExit(main())
