"""自动交易：记预测（标的、起止时间、最高最低价），要模拟时再选一套策略、填资金、偏差和止损。

现在只记录，不下单，也不生成草稿。开始前可改可撤，开始那一刻锁定；每次改动都留底。
任何美股都能记预测；能选策略的只有用户放进回测清单的标的。模拟还没接上，接上后结果文件放数据目录，这里只读。
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import transaction
from ibkr_engine.grid.bars_store import session_close
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.us_session import is_us_equity_session
from ibkr_engine.watchlist_panel import parse_watch_symbol

DEFAULT_TESTED = {"SPCX": 0.5, "MNQ": 20.0}  # 回测清单：标的 → 默认偏差
TESTED_KEY = "auto_trade_symbols"
STRATEGIES = (("1", "第一版", "做两头"), ("2", "第二版", "两头加网格"), ("3", "第三版", "再加停手与缩量"))
RESULTS = "auto_trade_results.json"
FIELDS = (
    "plan_id", "day", "symbol", "contract", "start_ts", "end_ts", "low", "high",
    "strategy", "capital", "dev", "stop_low", "stop_high",
)  # fmt: skip
SHORTEST, LONGEST, AHEAD = 30 * 60, 24 * 3600, 14 * 86400


class PlanError(ValueError):
    """填写有误，文字直接给人看。"""


def default_start(symbol: str, now: datetime) -> datetime:
    """新计划默认的开始时刻：MNQ 北京 15:30（全年 UTC 7:30），股票美东 8:30。都默认两小时。"""
    at = time(7, 30, tzinfo=UTC) if symbol == "MNQ" else time(8, 30, tzinfo=ET)
    day = now.astimezone(at.tzinfo).date()
    while True:
        start = datetime.combine(day, at).astimezone(UTC)
        if start > now and is_us_equity_session(day):
            return start
        day += timedelta(days=1)


def mnq_contract(day: date) -> str:
    """当天该看哪张季度合约，到期前 8 天换到下一张。"""
    year, month = day.year, (day.month + 2) // 3 * 3
    while True:
        first = date(year, month, 1)
        expiry = first + timedelta(days=(4 - first.weekday()) % 7 + 14)  # 第三个周五
        while not is_us_equity_session(expiry):
            expiry -= timedelta(days=1)
        if day < expiry - timedelta(days=8):
            return f"{year}{month:02d}"
        year, month = (year + 1, 3) if month == 12 else (year, month + 3)


def last_close(data_dir: Path | str, symbol: str) -> float | None:
    """合天已落盘的最近一个走完的日线收盘价，只用来拦明显填错的价格。"""
    try:
        raw = json.loads(market_cache_file(cache_dir_for(data_dir), symbol).read_text(encoding="utf-8"))
        fetched = datetime.fromtimestamp(float(raw["bars_at"]), UTC)
        done = [
            float(b["close"])
            for b in raw["bars"]
            if fetched >= session_close(date.fromisoformat(str(b["date"])[:10])) + timedelta(minutes=15)
        ]
        return done[-1] if done else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _number(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise PlanError(f"{label}不是数字") from None
    if not math.isfinite(number) or number < 0:
        raise PlanError(f"{label}不能是负数")
    return round(number, 2)


def _symbol(raw: Any) -> str:
    symbol, error = parse_watch_symbol(raw)
    if symbol is None:
        raise PlanError(error)
    if not symbol[0].isalpha():
        raise PlanError("只支持美股和 MNQ")
    return symbol


def listed_symbols(store: Any) -> dict[str, float]:
    """回测清单，用户自己增减；没改过就是默认的两个。"""
    raw = store.get_meta(TESTED_KEY)
    return json.loads(raw) if raw else dict(DEFAULT_TESTED)


def save_tested(store: Any, rows: Any) -> None:
    out: dict[str, float] = {}
    for row in rows if isinstance(rows, list) else []:
        row = row if isinstance(row, dict) else {}
        symbol = _symbol(row.get("symbol"))
        if symbol in out:
            raise PlanError(f"{symbol} 重复了")
        out[symbol] = _number(row.get("dev"), f"{symbol} 的默认偏差")
        if not out[symbol]:
            raise PlanError(f"{symbol} 的默认偏差要大于 0")
    if not out:
        raise PlanError("至少留一个标的")
    if len(out) > 30:
        raise PlanError("最多 30 个标的")
    store.set_meta(TESTED_KEY, json.dumps(out))


def _simulation(item: dict[str, Any], symbol: str, low: float, high: float, tested: dict[str, float]) -> dict[str, Any]:
    """策略那一半。没选策略就是纯预测，全部留空。"""
    strategy = str(item.get("strategy") or "")
    if not strategy:
        return {"strategy": "", "capital": 0.0, "dev": 0.0, "stop_low": 0.0, "stop_high": 0.0}
    if strategy not in {key for key, _, _ in STRATEGIES}:
        raise PlanError("没有这套策略")
    if symbol not in tested:
        raise PlanError(f"{symbol} 不在回测清单里，先加进去才能选策略")
    capital, dev = _number(item.get("capital"), "资金"), _number(item.get("dev"), "偏差")
    if symbol == "MNQ" and (capital % 3 or not 0 < capital <= 300):
        raise PlanError("MNQ 按手数填，要是 3 的倍数，最多 300 手")
    if not 0 < capital <= 100_000_000:
        raise PlanError("资金要大于 0，也别填得太大")
    if not dev:
        raise PlanError("偏差要大于 0")
    stop_low, stop_high = _number(item.get("stop_low"), "下方止损价"), _number(item.get("stop_high"), "上方止损价")
    if not low * 0.5 < stop_low < low:
        raise PlanError("下方止损价要低于最低价，也别离得太远")
    if not high < stop_high < high * 1.5:
        raise PlanError("上方止损价要高于最高价，也别离得太远")
    return {"strategy": strategy, "capital": capital, "dev": dev, "stop_low": stop_low, "stop_high": stop_high}


def _editable(conn: Any, now: datetime, plan_id: str) -> dict[str, Any]:
    plan = next((p for p in latest(conn) if p["plan_id"] == plan_id), None)
    if plan is None:
        raise PlanError("找不到这条计划，请刷新页面")
    if plan["start_ts"] <= now.timestamp():
        raise PlanError("这条计划已经开始，不能再改或撤销")
    return plan


def _insert(conn: Any, now: datetime, actor: str, plan: dict[str, Any], cancelled: int = 0) -> None:
    conn.execute(
        f"INSERT INTO grid_window_forecasts ({', '.join(FIELDS)}, cancelled, created_at, actor)"
        f" VALUES ({','.join('?' * (len(FIELDS) + 3))})",
        (*(plan[k] for k in FIELDS), cancelled, now.astimezone(UTC).isoformat(timespec="seconds"), actor),
    )


def save(
    conn: Any, data_dir: Path | str, now: datetime, item: dict[str, Any], tested: dict[str, float], actor: str = ""
) -> str:
    """新建一条，或改一条还没开始的（带 plan_id）。返回 plan_id。"""
    symbol = _symbol(item.get("symbol"))
    plan_id = str(item.get("plan_id") or "")
    start, end = item.get("start"), item.get("end")
    if type(start) is not int or type(end) is not int:
        raise PlanError("开始和截止时间都要填")
    ts = now.timestamp()
    if start <= ts:
        raise PlanError("开始时间已经过了，要填还没到的时间")
    if start > ts + AHEAD:
        raise PlanError("开始时间最多提前 14 天填")
    if not SHORTEST <= end - start <= LONGEST:
        raise PlanError("截止要晚于开始，时长在 30 分钟到 24 小时之间")
    low, high = _number(item.get("low"), "最低价"), _number(item.get("high"), "最高价")
    if not 0 < low < high:
        raise PlanError("最低价要大于 0，并且小于最高价")
    if high > low * 1.5:
        raise PlanError("最高价和最低价差得太远，请检查是否填错")
    close = last_close(data_dir, symbol) if symbol != "MNQ" else None
    if close and not (close * 0.5 < low and high < close * 1.5):
        raise PlanError(f"离最近收盘价 {close:.2f} 太远，请检查是否填错")
    day = datetime.fromtimestamp(start, ET).date()
    plan = {
        "plan_id": plan_id or uuid.uuid4().hex, "day": day.isoformat(), "symbol": symbol,
        "contract": mnq_contract(day) if symbol == "MNQ" else "", "start_ts": start, "end_ts": end,
        "low": low, "high": high, **_simulation(item, symbol, low, high, tested),
    }  # fmt: skip
    with transaction(conn):
        if plan_id:
            _editable(conn, now, plan_id)
        for other in latest(conn):
            same = other["symbol"] == symbol and other["plan_id"] != plan_id
            if same and other["start_ts"] < end and start < other["end_ts"]:
                raise PlanError(f"{symbol} 在这段时间已经有一条了，请改原来那条")
        _insert(conn, now, actor, plan)
    return plan["plan_id"]


def cancel(conn: Any, now: datetime, plan_id: str, actor: str = "") -> None:
    with transaction(conn):
        _insert(conn, now, actor, _editable(conn, now, plan_id), cancelled=1)


def latest(conn: Any) -> list[dict[str, Any]]:
    """每条最后一次填的值，撤销的不算，新的在前。开始后写不进来，所以最后一次就是定稿。"""
    cur = conn.execute(
        f"SELECT {', '.join(FIELDS)}, created_at FROM grid_window_forecasts WHERE cancelled=0"
        " AND id IN (SELECT MAX(id) FROM grid_window_forecasts GROUP BY plan_id) ORDER BY start_ts DESC, id DESC"
    )
    return [dict(zip((*FIELDS, "created_at"), tuple(r), strict=True)) for r in cur.fetchall()]


def results(data_dir: Path | str) -> dict[str, Any]:
    try:
        raw = json.loads((Path(data_dir) / RESULTS).read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def page_data(conn: Any, data_dir: Path | str, now: datetime, tested: dict[str, float]) -> dict[str, Any]:
    done, ts = results(data_dir), now.timestamp()
    plans = latest(conn)
    for p in plans:
        p["state"] = "未开始" if ts < p["start_ts"] else "进行中" if ts < p["end_ts"] else "已结束"
        p["result"] = done.get(p["plan_id"]) if p["state"] == "已结束" else None
    mnq = default_start("MNQ", now)
    return {
        "plans": plans,
        "strategies": STRATEGIES,
        "tested": tested,
        "starts": {"MNQ": int(mnq.timestamp()), "": int(default_start("", now).timestamp())},
        "mnq_contract": mnq_contract(mnq.astimezone(ET).date()),
    }
