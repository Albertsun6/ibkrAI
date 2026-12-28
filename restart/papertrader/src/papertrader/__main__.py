"""python -m papertrader --data-dir 目录 --port 4002。由合天的「启动」按钮拉起，不会自己启动。"""

from __future__ import annotations

import argparse
import fcntl
import logging
import signal
import sys
import time
from pathlib import Path
from typing import Any

from papertrader import guard
from papertrader.gateway import Gateway
from papertrader.store import COMMAND_TTL, Store
from papertrader.trader import Trader

log = logging.getLogger("papertrader")
EARLY = 900     # 开始前多久开始看行情
RETRY = 5       # 断线后隔多久再连
SNAPSHOT = 20   # 隔多久要一份全部挂单来核对


class App:
    def __init__(self, store: Any, trader: Trader, gw: Any) -> None:
        self.store, self.t, self.gw = store, trader, gw
        self.asked: set[str] = set()
        self.next_connect = self.next_snapshot = self.next_plans = 0.0
        self.quit = False

    def plans(self) -> None:
        """把快开始的计划接进来。开始前改过的跟着改，删掉的去掉。"""
        now, t = self.t.now(), self.t
        rows = {p["plan_id"]: p for p in self.store.plans()}
        for pid, r in list(t.runners.items()):
            if r.state == "待开":
                if pid not in rows or rows[pid]["symbol"] != r.plan["symbol"] or rows[pid]["start_ts"] > now + EARLY:
                    del t.runners[pid]
                else:
                    r.plan = rows[pid]
            elif not r.running and rows.get(pid, r.plan)["end_ts"] < now - 2 * 86400:  # 早就收工的只留成交，单子不用再记
                gone = {o.oid for o in r.mine(t)}
                t.orders = {k: v for k, v in t.orders.items() if k not in gone}
                t.seen = {k: v for k, v in t.seen.items() if v[0] not in gone}
        for pid, p in rows.items():
            if pid in t.runners or pid in self.asked or not p["start_ts"] - EARLY <= now <= p["start_ts"] + 60:
                continue
            self.asked.add(pid)
            self.gw.resolve(p, lambda con_id, kind, tick, error, p=p: self._add(p, con_id, kind, tick, error))
        live = {r.plan["symbol"]: r for r in t.runners.values() if r.state in ("待开", "运行")}
        for symbol, r in live.items():
            self.gw.watch(symbol, r.con_id, r.sec_type)
        for symbol in [s for s in self.gw.watching if s not in live]:
            self.gw.unwatch(symbol)

    def _add(self, p: dict[str, Any], con_id: int, kind: str, tick: float, error: str) -> None:
        self.asked.discard(p["plan_id"])
        r = self.t.add(p, con_id, kind or "STK", tick or 0.01)
        if error:
            r.state, r.note = "没跑", error

    def commands(self) -> None:
        for cid, at, plan_id, action, price, token in self.store.commands():
            if self.t.now() - at > COMMAND_TTL:
                self.store.reply(cid, "等太久了，没有执行")
            elif action == "quit":
                if self.t.busy():
                    self.store.reply(cid, "还有计划在跑，先平仓再停")
                else:
                    self.quit = True
                    self.store.reply(cid, "")
            else:
                log.info("指令 %s %s %s", plan_id, action, price or "")
                self.store.reply(cid, self.t.command(plan_id, action, price, token))
            self.t.flush()

    def once(self, wait: float = 0.5) -> None:
        now = time.monotonic()
        if not self.gw.alive() and now >= self.next_connect:
            if self.t.connected:
                self.t.on_disconnected()
            self.next_connect = now + RETRY
            self.gw.connect()
        self.gw.pump(wait)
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
        self.t.tick()
        self.t.flush()
        self.store.save(self.t)
        self.store.publish({**self.t.view(), "stopped": self.quit})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--port", type=int, required=True)
    args = ap.parse_args(argv)
    if args.port not in guard.PAPER_PORTS:
        print(f"{args.port} 不是模拟盘端口，不启动", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("ibapi").setLevel(logging.ERROR)  # 它的日志会写出账户号
    store = Store(args.data_dir)
    lock = open(store.folder / "paper.lock", "w")  # noqa: SIM115  进程活着就一直占着
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("已经有一个在跑", file=sys.stderr)
        return 3
    trader = Trader(store)
    try:
        store.load(trader)
    except Exception as exc:  # noqa: BLE001  读不出来就不能接着管
        store.publish({**trader.view(), "stopped": True, "error": f"上次的记录读不出来（{exc}）。先在盈透软件里看看有没有没平的"})
        log.exception("上次的记录读不出来")
        return 4
    for r in trader.runners.values():
        trader.feeds.setdefault(r.plan["symbol"], type(trader).feed_for(r))
    gw = trader.gw = Gateway(trader, args.port)
    app = App(store, trader, gw)
    signal.signal(signal.SIGTERM, lambda *_: setattr(app, "quit", True))
    signal.signal(signal.SIGINT, lambda *_: setattr(app, "quit", True))
    try:
        while not app.quit:
            app.once()
    except Exception as exc:
        log.exception("出错停了")
        store.publish({**trader.view(), "stopped": True, "error": f"下单程序出错停了（{exc}）。止损还在盈透，可以再点启动接着管"[:200]})
        raise
    finally:
        gw.close()
    store.publish({**trader.view(), "stopped": True})
    return 5 if gw.fatal else 0


if __name__ == "__main__":
    raise SystemExit(main())
