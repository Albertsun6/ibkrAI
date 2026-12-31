"""下单程序的开关和传话：到时间把它拉起来、读它写的状态、把用户点的按钮记给它。

用户在页面上确认提交过的计划，快到开始时间时自动拉起程序；做到一半退出的也会再拉起来接着管（ADR-0043）。

下单程序在 restart/papertrader，单独一个进程，自己核对端口和账户（ADR-0041）。合天这边不发单，
也不加载它的代码；只有当前是模拟账户、连的是模拟端口时才肯启动。
实盘（Live，ADR-0042）是另一个进程、另一套文件，用户逐条确认才做。LIVE_OPEN 是总开关。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.config import ENGINE_ROOT
from ibkr_engine.grid.auto_trade import CHANGEABLE, PlanError, mark

log = logging.getLogger(__name__)

HOME = ENGINE_ROOT.parent / "papertrader" / "src"
RULES = ENGINE_ROOT.parent / "autotrade" / "src"
PORTS = frozenset({4002, 7497})
LIVE_PORTS = frozenset({4001, 7496})
LIVE_OPEN = True  # ADR-0042：用户 2026-12-29 同意打开。改回 False 就只剩模拟盘
CONFIRMED = "CREATE TABLE IF NOT EXISTS confirmed (plan_id TEXT PRIMARY KEY, mark TEXT NOT NULL, at REAL NOT NULL, actor TEXT NOT NULL DEFAULT '')"  # 和 papertrader/store.py 一样
ACCOUNT = "live_account"  # 用户自己设的实盘账号，只在本机数据目录里
LOG_MAX = 5_000_000
FRESH = 10  # 状态多少秒没更新算没在跑
EARLY, LATE = 900, 120  # 开始前多久拉起来；过了开始时间多久就不再为它拉，和 papertrader/runner.py 的 LATE 一样
IDLE = "这条没在跑"  # 下单程序对不归它管、或已经收工的那条的回话，和 papertrader/trader.py 一样
TAKEN = "处理中"  # 下单程序接下了指令、还没办完
ACTIONS = ("hold", "resume", "flat", "keep")


class Unsure(PlanError):
    """下单程序接了指令却没回话，不知道照办了没有。"""


def read_account(data_dir: Path | str) -> str:
    try:
        text = (Path(data_dir) / "auto_trade" / ACCOUNT).read_text(encoding="utf-8").strip().upper()
    except OSError:
        return ""
    return text if classify_accounts([text]) == "live" else ""


def write_account(data_dir: Path | str, text: str) -> None:
    account = text.strip().upper()
    if classify_accounts([account]) != "live":
        raise PlanError("登录的不是实盘账户")
    path = Path(data_dir) / "auto_trade" / ACCOUNT
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(account)


def code() -> str:
    """硬盘上下单程序的代码指纹，算法和 papertrader/store.py 的 CODE 一样。"""
    files = [*sorted((HOME / "papertrader").glob("*.py")), *(RULES / "autotrade" / f"{m}.py" for m in ("rules", "signals", "spec"))]
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()


class Paper:
    name = "paper"
    label = "模拟盘"

    def __init__(self, data_dir: Path | str) -> None:
        self.folder = Path(data_dir) / "auto_trade"
        self.proc: subprocess.Popen | None = None
        self.trouble = ""  # 上一次没拉起来的原因，给页面看
        self._waking = threading.Lock()
        self._editing = threading.Lock()
        self._next = self._since = 0.0
        self._fails = 0

    @staticmethod
    def ready(cfg: Any) -> bool:
        return bool(cfg.is_paper) and int(cfg.ib_port) in PORTS and (HOME / "papertrader").is_dir()

    def status(self) -> dict[str, Any]:
        try:
            raw = json.loads((self.folder / f"{self.name}_status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        running = not raw.get("stopped", True) and time.time() - float(raw.get("at") or 0) < FRESH
        if self.proc is not None:
            self.proc.poll()  # 收掉已经退出的子进程
        return {"running": running, "connected": running and bool(raw.get("connected")), "error": "" if running else str(raw.get("error") or self.trouble), "plans": raw.get("plans") or {}, "code": str(raw.get("code") or ""), "minds": raw.get("minds") or []}

    def outdated(self) -> bool:
        """在跑的下单程序是不是更新前的老版。老版开始前不问保证金。"""
        now = self.status()
        return now["running"] and now["code"] != code()

    def alarms(self) -> list[dict[str, Any]]:
        """有计划没做完程序却停了、拉不起来、或者停盘了还没平完：放进右上角的提醒。"""
        status = self.status()
        if status["running"]:
            return [  # 每条计划、每个阶段各用各的编号，前一条关掉了，后一条照样弹
                {"key": f"auto-trade:{self.name}:{r['num']}:{'stuck' if r.get('stuck') else 'halt'}", "code": 0, "kind": "severe",
                 "message": f"自动交易 AT{r['num']} {r['halt']}" + ("" if r.get("note") in (None, "", "到点收工") else f"，{r['note']}")}
                for r in status["plans"].values() if r.get("halt")
            ]  # fmt: skip
        half = any(r.get("state") == "运行" for r in status["plans"].values())
        if not half and not (self.trouble and time.monotonic() < self._next):
            return []
        left = "；".join(f"AT{r.get('num')} {r['left']}" for r in status["plans"].values() if r.get("state") == "运行" and r.get("left"))
        what = "自动交易程序停了，正在自动重开，" + (left or "已挂的止损还在盈透") if half else "自动交易程序没启动成，在重试"
        return [{"key": f"auto-trade:{self.name}", "code": 0, "kind": "severe", "message": what + (f"。{status['error']}" if status["error"] else "")}]

    def told(self) -> list[dict[str, Any]]:
        """断线恢复后查出来的，每条只弹一次，用户关掉才消失。程序停着也读得到。"""
        try:
            with closing(sqlite3.connect(f"file:{self.folder / self.name}.db?mode=ro", uri=True, timeout=1)) as conn:
                rows = conn.execute("SELECT id, at, num, bad, body FROM told ORDER BY id DESC LIMIT 5000").fetchall()
        except sqlite3.OperationalError:  # 还没跑过，或者是旧版的库
            return []
        return [{"key": f"auto-back:{self.name}:{num}:{int(at)}:{i}", "code": 0, "kind": "severe" if bad else "hint", "message": f"自动交易 {body}"} for i, at, num, bad, body in rows]

    def wants(self, plan: dict[str, Any]) -> bool:
        """这条归不归它做。"""
        return bool(plan["live"])

    def holding(self, plans: list[dict[str, Any]], now: float) -> str:
        """哪条计划在跑或快开始，这时候不能升级；没有就是空。下单程序起不来又过了截止的不算，不然修好它的新版也装不上。"""
        status = self.status()
        for p in plans:
            state = (status["plans"].get(p["plan_id"]) or {}).get("state")
            if state == "运行" and (status["running"] or now < p["end_ts"]):
                return f"自动交易 AT{p['num']} 在跑"
            if state in (None, "待开") and p["start_ts"] - EARLY <= now <= p["start_ts"] + LATE and self.wants(p):
                return f"自动交易 AT{p['num']} 快开始了"
        return ""

    def wake(self, cfg: Any, plans: list[dict[str, Any]], now: float) -> bool:
        """有计划快开始，或者有做到一半的，而程序没在跑，就在后台拉起来。连着没拉起来就越隔越久再试。"""
        if not self.ready(cfg):
            return False
        status, tick = self.status(), time.monotonic()
        if status["running"]:
            if tick - self._since > 60:
                self._fails = 0
            return False
        half = any(r.get("state") == "运行" for r in status["plans"].values())
        if not half and not any(p["start_ts"] - EARLY <= now <= p["start_ts"] + LATE and self.wants(p) for p in plans):
            return False
        if tick < self._next or not self._waking.acquire(blocking=False):
            return False
        self._since, self._next = tick, tick + min(300, 15 * 2**self._fails)
        self._fails = min(self._fails + 1, 5)

        if half:
            log.warning("%s下单程序停了，还有计划没做完，重新拉起来", self.label)

        def run() -> None:
            try:
                self.start(cfg)
                self.trouble = ""
            except Exception as exc:  # noqa: BLE001  原因留给页面，下一轮再试
                self.trouble = str(exc)
                log.warning("%s下单程序没拉起来：%s", self.label, exc)
            finally:
                self._waking.release()

        threading.Thread(target=run, name=f"auto-trade-{self.name}", daemon=True).start()
        return True

    def start(self, cfg: Any) -> None:
        if not self.ready(cfg):
            raise PlanError(f"只有连着{self.label}时才能下单")
        if self.status()["running"]:
            raise PlanError("已经在跑了")
        self.folder.mkdir(parents=True, exist_ok=True)
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TZ") if k in os.environ}
        env["PYTHONPATH"] = os.pathsep.join(map(str, (HOME, RULES, ENGINE_ROOT / "src")))
        path = self.folder / f"{self.name}.log"
        if path.exists() and path.stat().st_size > LOG_MAX:
            path.replace(path.with_suffix(".log.1"))  # 只留上一份
        with open(path, "ab") as out:
            self.proc = subprocess.Popen(  # noqa: S603  合天升级重启时它接着跑
                self.command(cfg), stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True, close_fds=True,
            )  # fmt: skip
        for _ in range(50):
            time.sleep(0.1)
            if self.proc.poll() is not None:
                raise PlanError("已经有一个在跑了" if self.proc.returncode == 3 else self.status()["error"] or "没启动成")
            if self.status()["running"]:
                return
        raise PlanError("启动了但没有反应，请看 auto_trade/" + self.name + ".log")

    def command(self, cfg: Any) -> list[str]:
        return [sys.executable, "-m", "papertrader", "--data-dir", str(self.folder.parent), "--port", str(int(cfg.ib_port)), "--desk", str(int(cfg.ib_client_id))]

    def ask(self, action: str, plan_id: str = "", price: float = 0.0, token: str = "", actor: str = "") -> None:
        """记一条指令，等它回话。没照办就把原因抛给用户看。"""
        if not self.status()["running"]:
            raise PlanError("下单程序没在跑，请用盈透软件处理")
        with closing(sqlite3.connect(self.folder / f"{self.name}.db", timeout=5, isolation_level=None)) as conn:
            cid = conn.execute(
                "INSERT INTO commands (at, plan_id, action, price, token, actor) VALUES (?,?,?,?,?,?)",
                (time.time(), plan_id, action, price, token, actor),
            ).lastrowid
            for i in range(300):  # 接下了的多等一会儿；6 秒还没接的作废，不让它过一会儿又做
                time.sleep(0.1)
                [reply] = conn.execute("SELECT reply FROM commands WHERE id = ?", (cid,)).fetchone()
                if reply is not None and reply != TAKEN:
                    if reply:
                        raise PlanError(reply)
                    return
                if i >= 59 and reply is None and conn.execute("UPDATE commands SET reply = ? WHERE id = ? AND reply IS NULL", ("没来得及，作废", cid)).rowcount:
                    raise PlanError("下单程序没有回话，没有改" if action == "edit" else "下单程序没有回话，没有照办，再点一次")
        raise Unsure("下单程序没有回话，请看盈透软件里有没有照办")

    def edit(self, old: dict[str, Any], new: dict[str, Any], record: Any, actor: str = "", held: int | None = None) -> None:
        """盘中改计划。下单程序照办了才由 record 存下来。held 是问保证金时手里有多少，照办前变了就不改。"""
        if not self._editing.acquire(blocking=False):
            raise PlanError("上一次修改还没做完，过几秒再改")
        try:
            self._edit(old, new, record, actor, held)
        finally:
            self._editing.release()

    def _edit(self, old: dict[str, Any], new: dict[str, Any], record: Any, actor: str, held: int | None) -> None:
        self.ask("edit", new["plan_id"], token=json.dumps({k: new[k] for k in CHANGEABLE} | ({} if held is None else {"held": held})), actor=actor)
        record()


    def stop(self, plan_id: str, drop: Any, actor: str = "") -> None:
        """停止。程序管着就让它停；还没接手的，由 drop 把这条撤销，程序接手前会再看一眼。"""
        status = self.status()
        if status["running"]:
            try:
                return self.ask("hold", plan_id, actor=actor)
            except PlanError as exc:
                if str(exc) != IDLE:
                    raise
        state = (self.status()["plans"].get(plan_id) or {}).get("state")
        if state == "运行":
            raise PlanError("下单程序正在自动重开，过几秒再点一次")
        if state not in (None, "待开"):
            raise PlanError("这条已经结束了")
        drop()


class Live(Paper):
    """实盘。用户提交时在确认框里逐条确认，下单程序只做确认过的；同一个程序可以管几条。"""

    name = "live"
    label = "实盘"

    @staticmethod
    def ready(cfg: Any) -> bool:
        return LIVE_OPEN and not cfg.is_paper and int(cfg.ib_port) in LIVE_PORTS and (HOME / "papertrader").is_dir()

    def wants(self, plan: dict[str, Any]) -> bool:
        """用户确认过，而且之后一个字没改。"""
        return mark(plan) in self.marks(plan["plan_id"])

    def marks(self, plan_id: str) -> tuple[str, ...]:
        """确认过的指纹。正在改、或说不准改没改成时有好几份。"""
        try:
            with closing(sqlite3.connect(f"file:{self.folder / 'live.db'}?mode=ro", uri=True, timeout=5)) as conn:
                row = conn.execute("SELECT mark FROM confirmed WHERE plan_id = ?", (plan_id,)).fetchone()
        except sqlite3.OperationalError:  # 还没确认过任何一条
            return ()
        return tuple(row[0].split()) if row else ()

    def set_account(self, cfg: Any, accounts: list[str]) -> None:
        """存计划之前先过这一关：连着实盘，并记下现在登录的账户，下单程序只往它发单。"""
        if not self.ready(cfg):
            raise PlanError("只有连着实盘时才能下单")
        data_dir = self.folder.parent
        if len(accounts) != 1:
            raise PlanError("登录的实盘里有好几个账户，还不支持" if accounts else "还没读到登录的账户，等连上盈透再提交")
        account = accounts[0].strip().upper()
        if account != read_account(data_dir):
            if self.status()["running"]:
                raise PlanError("还有另一个账户的计划在跑，结束后再提交")
            write_account(data_dir, account)

    def _edit(self, old: dict[str, Any], new: dict[str, Any], record: Any, actor: str, held: int | None) -> None:
        was = self.marks(new["plan_id"])
        self.approve(new, actor, old, was)  # 改的那几秒改前改后都算确认过的，中途断了也接得上。上次说不准改没改成的那份也留着
        try:
            super()._edit(old, new, record, actor, held)
        except Unsure:  # 说不准改了没有：两份都留着算确认过的，改没改都接得上
            raise
        except PlanError:
            self.approve(old, actor, was=was)
            raise
        self.approve(new, actor)

    def approve(self, plan: dict[str, Any], actor: str = "", also: dict[str, Any] | None = None, was: tuple[str, ...] = ()) -> None:
        """记下用户确认的就是这一份。只能由用户点确认框的那个请求走到这里。"""
        if not plan["live"]:
            raise PlanError("这条不是实盘计划")
        self.folder.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.folder / "live.db", timeout=5, isolation_level=None)) as conn:
            conn.execute(CONFIRMED)
            conn.execute("INSERT OR REPLACE INTO confirmed (plan_id, mark, at, actor) VALUES (?,?,?,?)", (plan["plan_id"], " ".join(dict.fromkeys([*was, *(mark(p) for p in (also, plan) if p)])), time.time(), actor))

    def command(self, cfg: Any) -> list[str]:
        return [*super().command(cfg), "--live"]


def leftovers(broker: Any, symbol: str) -> dict[str, int]:
    """开始前这只要清零：手里有多少、挂着几张单。股票和期货本身，不算期权。"""
    kind = "FUT" if symbol == "MNQ" else "STK"
    same = lambda x: x.symbol.replace(" ", ".") == symbol and (x.sec_type or "STK") == kind  # noqa: E731
    return {
        "pos": int(sum(p.qty for p in broker.positions() or [] if same(p))),
        "orders": sum(1 for o in broker.open_orders() or [] if same(o) and o.remaining > 0),
    }
