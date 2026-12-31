"""已截止计划那一段的 1 分钟 K 线：存在 <数据目录>/auto_trade_bars/，以后看这条计划都从这里画。

盈透给看盘的 1 分钟线只有约一周，所以截止后单独取一次存下来。只读历史行情，不发单，也不动用户正在看的周期。
"""

from __future__ import annotations

import json
import logging
import threading
import time
from bisect import bisect_left
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ibkr_engine.chart_math import prepare_series, spec_for
from ibkr_engine.clock import ET, UTC
from ibkr_engine.grid import simulate
from ibkr_engine.grid.auto_trade import latest
from ibkr_engine.grid.bars_store import session_close
from ibkr_engine.grid.download import HistoryClient, HistoryError
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.session_bands import merge_session_bars
from ibkr_engine.us_session import last_us_equity_session

log = logging.getLogger(__name__)
FOLDER = "auto_trade_bars"
CLIENT_ID = 76
PAD = 900  # 开始前、截止后各多留 15 分钟
LEAD = 60  # 前面再多存 60 根，图一开头就有均线
STEPS = {"intraday": 60, "1min": 60, "5min": 300, "15min": 900}  # 能看的周期 → 一根几秒
LOST = (326, 502, 504, 1100)  # 没连上，这一轮不用再问别的计划
LIVE_KEY = spec_for("1min").key(0)  # 看盘那边 1 分钟线的键


def _file(data_dir: Path | str, plan_id: str) -> Path:
    return Path(data_dir) / FOLDER / f"{plan_id}.json"


def _cut(rows: list[list[Any]], plan: dict[str, Any]) -> list[list[Any]]:
    """只留这一段，前面多带 LEAD 根。这一段里一根都没有就是空。"""
    at = [r[0] for r in rows]
    first, stop = bisect_left(at, plan["start_ts"] - PAD), bisect_left(at, plan["end_ts"] + PAD)
    return rows[max(0, first - LEAD) : stop] if first < stop else []


def _prev_close(data_dir: Path | str, plan: dict[str, Any]) -> float | None:
    """开始那天的昨收，图左边那列涨跌用。日线里没有、或当时还没收盘就空着。"""
    start = datetime.fromtimestamp(plan["start_ts"], ET)
    day = last_us_equity_session(start - timedelta(days=0 if start.hour >= 20 else 1))  # 晚 8 点后算下一个交易日
    try:
        raw = json.loads(market_cache_file(cache_dir_for(data_dir), plan["symbol"]).read_text(encoding="utf-8"))
        if datetime.fromtimestamp(float(raw["bars_at"]), UTC) < session_close(day) + timedelta(minutes=15):
            return None
        return next((float(b["close"]) for b in raw["bars"] if str(b["date"])[:10] == day.isoformat()), None)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def saved(data_dir: Path | str, plan_id: str) -> dict[str, Any] | None:
    try:
        raw = json.loads(_file(data_dir, plan_id).read_text(encoding="utf-8"))
        return raw if raw["bars"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def recent(data_dir: Path | str, state: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any] | None:
    """还没存下时，先用看盘那边已经取到的 1 分钟线。开头不在里面就不画，免得少一截。"""
    rows = []
    for b in (state.get("cached_series") or {}).get(LIVE_KEY) or []:
        if b.get("ts"):
            at = datetime.strptime(b["ts"], "%Y-%m-%d %H:%M").replace(tzinfo=ET)
            rows.append([int(at.timestamp()), *(b.get(k) for k in ("open", "high", "low", "close", "volume", "wap"))])
    if not rows or rows[0][0] > plan["start_ts"]:
        return None
    bars = _cut(rows, plan)
    return {"bars": bars, "prev_close": _prev_close(data_dir, plan)} if bars else None


def _rolled(rows: list[list[Any]], step: int) -> list[list[Any]]:
    """1 分钟并成 5 分、15 分。"""
    out: list[list[Any]] = []
    for t, o, h, low, c, v, wap in rows:
        t -= t % step
        v = v or 0
        if not out or out[-1][0] != t:
            out.append([t, o, h, low, c, v, wap])
            continue
        last = out[-1]
        if last[6] and wap and last[5] + v:
            last[6] = (last[6] * last[5] + wap * v) / (last[5] + v)
        last[2], last[3], last[4], last[5] = max(last[2], h), min(last[3], low), c, last[5] + v
    return out


def chart(got: dict[str, Any], plan: dict[str, Any], view: str) -> dict[str, Any]:
    """画图要的样子，和个股页同一套字段；每根多一个 t（秒），给竖线和盈亏曲线对时间。"""
    spec, step = spec_for(view), STEPS[view]
    rows, when = [], {}
    for t, o, h, low, c, v, wap in _rolled(got["bars"], step):
        at = datetime.fromtimestamp(t, ET)
        row = {"date": f"{at:%Y-%m-%d}", "time": f"{at:%H:%M}", "ts": f"{at:%Y-%m-%d %H:%M}", "open": o, "high": h, "low": low, "close": c, "volume": v}
        rows.append({**row, "wap": wap} if wap else row)
        when[row["ts"]] = t
    series = [{**b, "t": when[b["ts"]]} for b in prepare_series(merge_session_bars(rows, []), spec)]
    return {
        "view": spec.id, "style": spec.style, "step": step, "prev_close": got.get("prev_close"), "live_price": None,
        "bars": [b for b in series if b["t"] + step > plan["start_ts"] - PAD],
    }  # fmt: skip


class BarKeeper:
    """每次心跳问一下有没有截止满 15 分钟、还没存的计划；有就在后台线程里一条条取。新的先取。"""

    def __init__(self, data_dir: Path | str, host: str, port: int) -> None:
        self.data_dir, self.host, self.port = Path(data_dir), host, port
        self._thread: threading.Thread | None = None
        self._next = 0.0
        self._tries: dict[str, int] = {}

    def pending(self, conn: Any, now: datetime) -> list[dict[str, Any]]:
        due = now.timestamp() - PAD - simulate.SETTLE
        return [
            p for p in latest(conn)
            if p["symbol"] != "MNQ" and p["shares"] and p["end_ts"] <= due and self._tries.get(p["plan_id"], 0) < simulate.TRIES and not _file(self.data_dir, p["plan_id"]).exists()
        ]  # fmt: skip

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def kick(self, conn: Any, now: datetime) -> bool:
        if time.monotonic() < self._next or self.running():
            return False
        todo = self.pending(conn, now)
        if not todo:
            return False
        self._thread = threading.Thread(target=self.run, args=(todo,), name="auto-trade-bars", daemon=True)
        self._thread.start()
        return True

    def run(self, todo: list[dict[str, Any]]) -> None:
        client = HistoryClient(self.host, self.port, CLIENT_ID)
        try:
            client.connect()
            for i, plan in enumerate(todo):
                if i:
                    time.sleep(simulate.GAP)
                if not self._keep(client, plan):
                    self._next = time.monotonic() + simulate.RETRY
        except Exception:  # 没连上之类，不算这条的次数，过会儿再来
            log.warning("已截止计划的 K 线没存成", exc_info=True)
            self._next = time.monotonic() + simulate.RETRY
        finally:
            client.disconnect()

    def _keep(self, client: Any, plan: dict[str, Any]) -> bool:
        try:
            got = client.history(simulate._contract(plan), datetime.fromtimestamp(plan["end_ts"] + PAD, UTC), "3 D", "1 min", rth=False)
        except HistoryError as exc:
            if exc.code in LOST:
                raise
            log.warning("AT%s 的 K 线没取到：%s", plan["num"], exc)
            if not (exc.code == 200 or (exc.code == 162 and "no data" in str(exc).lower())):
                return False  # 超时、请求太密之类，不算次数，也不挡后面的计划
            got = []
        bars = _cut([list(b[:7]) for b in got], plan)
        tries = self._tries[plan["plan_id"]] = self._tries.get(plan["plan_id"], 0) + 1
        if not bars or (bars[-1][0] + 60 < plan["end_ts"] and tries < simulate.TRIES):  # 没到截止那一刻，可能是盈透还没补齐
            return False
        path = _file(self.data_dir, plan["plan_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        simulate._write(path, {"bars": bars, "prev_close": _prev_close(self.data_dir, plan)})
        return True
