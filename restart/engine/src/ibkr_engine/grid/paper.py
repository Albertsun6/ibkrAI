"""模拟盘下单程序的开关和传话：启动、停止、读它写的状态、把用户点的按钮记给它。

下单程序在 restart/papertrader，单独一个进程，自己核对端口和账户（ADR-0041）。合天这边不发单，
也不加载它的代码；只有当前是模拟账户、连的是模拟端口时才肯启动。
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from ibkr_engine.config import ENGINE_ROOT
from ibkr_engine.grid.auto_trade import PlanError

HOME = ENGINE_ROOT.parent / "papertrader" / "src"
RULES = ENGINE_ROOT.parent / "autotrade" / "src"
PORTS = frozenset({4002, 7497})
FRESH = 10  # 状态多少秒没更新算没在跑
ACTIONS = ("pause", "unpause", "hold", "resume", "flat")


class Paper:
    def __init__(self, data_dir: Path | str) -> None:
        self.folder = Path(data_dir) / "auto_trade"
        self.proc: subprocess.Popen | None = None

    @staticmethod
    def ready(cfg: Any) -> bool:
        return bool(cfg.is_paper) and int(cfg.ib_port) in PORTS and (HOME / "papertrader").is_dir()

    def status(self) -> dict[str, Any]:
        try:
            raw = json.loads((self.folder / "paper_status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        running = not raw.get("stopped", True) and time.time() - float(raw.get("at") or 0) < FRESH
        if self.proc is not None:
            self.proc.poll()  # 收掉已经退出的子进程
        return {"running": running, "connected": running and bool(raw.get("connected")), "error": str(raw.get("error") or ""), "plans": raw.get("plans") or {}}

    def start(self, cfg: Any) -> None:
        if not self.ready(cfg):
            raise PlanError("只有连着模拟盘时才能启动")
        if self.status()["running"]:
            raise PlanError("已经在跑了")
        self.folder.mkdir(parents=True, exist_ok=True)
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TZ") if k in os.environ}
        env["PYTHONPATH"] = os.pathsep.join(map(str, (HOME, RULES, ENGINE_ROOT / "src")))
        with open(self.folder / "paper.log", "ab") as out:
            self.proc = subprocess.Popen(  # noqa: S603  合天升级重启时它接着跑
                self.command(cfg), stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True, close_fds=True,
            )  # fmt: skip
        for _ in range(50):
            time.sleep(0.1)
            if self.proc.poll() is not None:
                raise PlanError("已经有一个在跑了" if self.proc.returncode == 3 else self.status()["error"] or "没启动成")
            if self.status()["running"]:
                return
        raise PlanError("启动了但没有反应，请看 auto_trade/paper.log")

    def command(self, cfg: Any) -> list[str]:
        return [sys.executable, "-m", "papertrader", "--data-dir", str(self.folder.parent), "--port", str(int(cfg.ib_port))]

    def ask(self, action: str, plan_id: str = "", price: float = 0.0, token: str = "", actor: str = "") -> None:
        """记一条指令，等它回话。没照办就把原因抛给用户看。"""
        if not self.status()["running"]:
            raise PlanError("下单程序没在跑，请用盈透软件处理")
        with closing(sqlite3.connect(self.folder / "paper.db", timeout=5, isolation_level=None)) as conn:
            cid = conn.execute(
                "INSERT INTO commands (at, plan_id, action, price, token, actor) VALUES (?,?,?,?,?,?)",
                (time.time(), plan_id, action, price, token, actor),
            ).lastrowid
            for _ in range(60):
                time.sleep(0.1)
                [reply] = conn.execute("SELECT reply FROM commands WHERE id = ?", (cid,)).fetchone()
                if reply is not None:
                    if reply:
                        raise PlanError(reply)
                    return
        raise PlanError("下单程序没有回话，请看盈透软件里有没有照办")


def leftovers(broker: Any, symbol: str) -> dict[str, int]:
    """开始前这只要清零：手里有多少、挂着几张单。股票和期货本身，不算期权。"""
    kind = "FUT" if symbol == "MNQ" else "STK"
    same = lambda x: x.symbol.replace(" ", ".") == symbol and (x.sec_type or "STK") == kind  # noqa: E731
    return {
        "pos": int(sum(p.qty for p in broker.positions() or [] if same(p))),
        "orders": sum(1 for o in broker.open_orders() or [] if same(o) and o.remaining > 0),
    }
