"""自动交易的事后模拟：计划截止后取这段时间的真实行情，交给单独的模拟程序算，结果写进数据目录。

模拟程序在 restart/autotrade，有自己的一套环境（NautilusTrader），不连盈透；这里只读取行情，不发单。
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.config import ENGINE_ROOT
from ibkr_engine.grid.auto_trade import RESULTS, latest, results
from ibkr_engine.grid.download import HistoryClient, HistoryError

log = logging.getLogger(__name__)
PYTHON = ENGINE_ROOT.parent / "autotrade" / ".venv" / "bin" / "python"
CLIENT_ID = 74
SETTLE = 180  # 截止后等几分钟，让盈透把最后几根 K 线补齐
RETRY = 600  # 没算成隔多久再试
TRIES = 3  # 行情不全时最多取几次，可能是盈透那边一时没给
STEP, CHUNK = 5, 7200  # 5 秒线，一次最多要两小时
GAP = 11.0  # 两次请求至少隔几秒，免得挤占看盘的历史数据额度


def installed() -> bool:
    return PYTHON.exists()


def day_open(symbol: str, start_ts: int) -> int:
    """当天行情从哪算起：股票美东 4:00，MNQ 前一天 18:00。均价和箱子从这里开始数。"""
    start = datetime.fromtimestamp(start_ts, ET)
    begin = start.replace(hour=18 if symbol == "MNQ" else 4, minute=0, second=0, microsecond=0)
    return int((begin if begin <= start else begin - timedelta(days=1)).timestamp())


def _contract(plan: dict[str, Any]) -> Any:
    from ibapi.contract import Contract

    c = Contract()
    c.symbol, c.currency = plan["symbol"].replace(".", " "), "USD"
    if plan["symbol"] == "MNQ":
        c.secType, c.exchange, c.lastTradeDateOrContractMonth, c.includeExpired = "FUT", "CME", plan["contract"], True
    else:
        c.secType, c.exchange = "STK", "SMART"
    return c


def fetch_job(client: Any, plan: dict[str, Any], sleep: Any = time.sleep) -> dict[str, Any]:
    """取这条计划要的行情：时段内的 5 秒线，加当天开始到截止的 1 分钟线。"""
    contract, start, end = _contract(plan), plan["start_ts"], plan["end_ts"]

    def ask(until: int, duration: str, size: str) -> list[Any]:
        try:
            return client.history(contract, datetime.fromtimestamp(until, UTC), duration, size, rth=False)
        except HistoryError as exc:
            if exc.code == 200 or (exc.code == 162 and "no data" in str(exc).lower()):
                return []  # 没有行情，由模拟程序写明缺多少
            raise

    since = day_open(plan["symbol"], start)
    minutes = [list(b[:7]) for b in ask(end, "3 D", "1 min") if since <= b.ts < end]
    bars: dict[int, list[Any]] = {}
    until = end
    while until > start:
        sleep(GAP)
        span = min(CHUNK, until - start)
        bars.update({b.ts: list(b[:6]) for b in ask(until, f"{span} S", f"{STEP} secs") if start <= b.ts < end})
        until -= span
    return {"plan": plan, "step": STEP, "bars": [bars[t] for t in sorted(bars)], "minutes": minutes}


def compute(folder: Path, plan_id: str) -> dict[str, Any]:
    out = folder / f"{plan_id}.out.json"
    try:
        proc = subprocess.run(
            [str(PYTHON), "-m", "autotrade.simulate", str(folder / f"{plan_id}.json"), str(out)],
            capture_output=True, text=True, timeout=600, check=False,
            env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")},
        )  # fmt: skip
        if proc.returncode:
            raise RuntimeError((proc.stderr.strip().splitlines() or ["没有报错信息"])[-1][:200])
        return json.loads(out.read_text(encoding="utf-8"))
    finally:
        out.unlink(missing_ok=True)


class Simulator:
    """每次心跳问一下有没有刚截止、还没算的计划；有就在后台线程里一条条算。"""

    def __init__(self, data_dir: Path | str, host: str, port: int) -> None:
        self.data_dir, self.host, self.port = Path(data_dir), host, port
        self.error = ""
        self._thread: threading.Thread | None = None
        self._next = 0.0
        self._tries: dict[str, int] = {}

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def pending(self, conn: Any, now: datetime) -> list[dict[str, Any]]:
        done = results(self.data_dir)
        return [p for p in reversed(latest(conn)) if p["shares"] and p["end_ts"] + SETTLE <= now.timestamp() and p["plan_id"] not in done]

    def kick(self, conn: Any, now: datetime) -> bool:
        if time.monotonic() < self._next or self.running() or not installed():
            return False
        todo = self.pending(conn, now)
        if not todo:
            return False
        self._thread = threading.Thread(target=self.run, args=(todo,), name="auto-trade-sim", daemon=True)
        self._thread.start()
        return True

    def run(self, todo: list[dict[str, Any]]) -> None:
        folder = self.data_dir / "auto_trade"
        client, error = None, ""
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for plan in todo:
                job = folder / f"{plan['plan_id']}.json"
                if not job.exists():  # 行情取过就留着，算的那步出错不用重取
                    if client is None:
                        client = HistoryClient(self.host, self.port, CLIENT_ID)
                        client.connect()
                    else:
                        time.sleep(GAP)
                    _write(job, fetch_job(client, plan))
                try:
                    result = compute(folder, plan["plan_id"])
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:  # 行情一样，重算也一样，不再试
                    log.warning("AT%s 的模拟没算成", plan["num"], exc_info=True)
                    result = {"skipped": True, "note": f"没算出来：{exc}"[:200]}
                else:
                    tries = self._tries[plan["plan_id"]] = self._tries.get(plan["plan_id"], 0) + 1
                    if result.get("skipped") and tries < TRIES:
                        job.unlink()
                        error = f"AT{plan['num']} {result['note']}"
                        continue
                self._save(plan["plan_id"], result)
        except Exception as exc:  # 后台线程，什么错都要让页面看得到
            log.warning("取不到模拟要用的行情", exc_info=True)
            error = f"取不到行情 {exc}"
        finally:
            if client is not None:
                client.disconnect()
            self.error = error[:200]
            if error:
                self._next = time.monotonic() + RETRY

    def _save(self, plan_id: str, result: dict[str, Any]) -> None:
        _write(self.data_dir / RESULTS, {**results(self.data_dir), plan_id: result})


def _write(path: Path, value: Any) -> None:
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    part.replace(path)
