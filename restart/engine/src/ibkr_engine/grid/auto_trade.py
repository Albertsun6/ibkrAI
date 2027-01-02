"""自动交易：记下标的、起止时间和预测的最高最低价，选一套策略、填股数，按设置算出容差和止损。

这里不下单，也不生成草稿。live=1 的计划由下单程序做：连着模拟盘时是模拟盘（paper.py、ADR-0041），
连着实盘时是实盘（ADR-0042，没开放前保存会拒绝）。开始前可改可撤，开始那一刻锁定；每次改动都留底。
截止后由 simulate.py 算模拟，结果文件放数据目录，这里只读。
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import transaction
from ibkr_engine.grid.bars_store import session_close
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.us_session import HKT, is_early_close, is_us_equity_session, session_status
from ibkr_engine.watchlist_panel import parse_watch_symbol

STRATEGIES = (
    ("1", "区间", "靠近最低价买，靠近最高价卖"),
    ("2", "网格", "再在中间分几格来回做"),
    ("3", "防单边", "网格的基础上，一路往一个方向走时减量或停手"),
)
RESULTS = "auto_trade_results.json"
SETTINGS_KEY = "auto_trade_settings"
# tol 容差，占区间的百分比；stop 止损算法；ratio 固定止损的盈亏比；floor 旧设置，已不用；lead 停盘前几秒开始平仓
DEFAULT_SETTINGS = {"tol": 12.5, "stop": "fixed", "ratio": 3.0, "floor": 2.0, "lead": 30}
FIELDS = (
    "plan_id", "num", "day", "symbol", "contract", "start_ts", "end_ts", "low", "high",
    "strategy", "live", "shares", "dev", "stop_low", "stop_high", "own",
)  # fmt: skip
SHOWN_EDITS = ("symbol", "high", "low", "stop_high", "stop_low", "start_ts", "end_ts", "shares", "strategy")
LONGEST, AHEAD = 24 * 3600, 14 * 86400
MOST_EACH = {"MNQ": 10}  # 真下单时单笔最多几手 / 几股
MOST_EACH_STOCK = 2000


CHANGED = "停盘前平仓的时间和确认框里的不一样，刷新页面再提交"


class PlanError(ValueError):
    """填写有误，文字直接给人看。"""


def mark(plan: dict[str, Any]) -> str:
    """一条计划的指纹。实盘确认时记下它，之后改过一个字就对不上。"""
    return hashlib.sha256(json.dumps([plan.get(k) for k in FIELDS]).encode()).hexdigest()[:16]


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


def settings(store: Any) -> dict[str, Any]:
    raw = store.get_meta(SETTINGS_KEY)
    return {**DEFAULT_SETTINGS, **(json.loads(raw) if raw else {})}


def save_settings(store: Any, body: dict[str, Any]) -> None:
    """只影响之后新建或改了高低点的，已存的不变。"""
    tol = _number(body.get("tol"), "容差")
    if not 0 < tol < 25:
        raise PlanError("容差要在 0 到 25 之间")
    if body.get("stop") not in ("fixed", "levels"):
        raise PlanError("止损只能选固定或微调")
    top = math.floor((1 - tol / 100) / (tol / 200) * 10 - 1) / 10  # 再大止损就落到最低价里面了
    out: dict[str, Any] = {"tol": tol, "stop": body["stop"]}
    for key, label in (("ratio", "盈亏比"), ("floor", "最低盈亏比")):
        out[key] = _number(body.get(key), label)
        if not 0 < out[key] <= top:
            raise PlanError(f"{label}要在 0 到 {top:g} 之间")
    lead = _number(body.get("lead", settings(store)["lead"]), "提前平仓")  # 没带的是旧页面，不动它
    if not 10 <= lead <= 600 or lead % 1:
        raise PlanError("提前平仓要在 10 到 600 秒之间，填整数")
    out["lead"] = int(lead)
    store.set_meta(SETTINGS_KEY, json.dumps(out))


def _simulation(item: dict[str, Any], symbol: str, low: float, high: float) -> dict[str, Any]:
    """策略、股数、容差和止损。"""
    strategy = str(item.get("strategy") or "")
    if strategy not in {key for key, _, _ in STRATEGIES}:
        raise PlanError("先选一套策略")
    unit, most = ("手", 300) if symbol == "MNQ" else ("股", 1_000_000)
    shares = _number(item.get("shares"), "数量")
    if shares <= 0 or shares % 3:
        raise PlanError("数量要是 3 的倍数，因为分三档挂单")
    if shares > most:
        raise PlanError(f"数量最多 {most:,} {unit}")
    if strategy != "1" and shares < 15:
        raise PlanError(f"这套策略要多分几格，至少 15 {unit}")
    dev = _number(item.get("dev"), "容差")
    if not 0 < dev <= (high - low) / 4 + 0.01:
        raise PlanError("容差要大于 0，不超过区间的四分之一")
    stop_low, stop_high = _number(item.get("stop_low"), "下方止损价"), _number(item.get("stop_high"), "上方止损价")
    if not low * 0.5 < stop_low < low:
        raise PlanError("下方止损价要低于最低价，也别离得太远")
    if not high < stop_high < high * 1.5:
        raise PlanError("上方止损价要高于最高价，也别离得太远")
    return {"strategy": strategy, "shares": int(shares), "dev": dev, "stop_low": stop_low, "stop_high": stop_high}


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


def _rollover(at: datetime) -> bool:
    """美东交易日 20:00 日切：盘后结束转入下一交易日 24/7，当日单到期、23×5 挂单停撮合。"""
    local = at.astimezone(ET)
    return local.hour == 20 and is_us_equity_session(local.date()) and not is_early_close(local.date())


@lru_cache(maxsize=4096)
def _halt(mnq: bool, hour: int) -> str:
    """这个整点起的一小时停不停盘，停就返回原因。停盘和恢复都在整点，所以一小时看一次就够。"""
    at = datetime.fromtimestamp(hour * 3600, UTC)
    if mnq:
        s = session_status(at, for_orders=True)
        local = at.astimezone(ET)
        h, day = local.hour, local.weekday()
        if h == 17 or day == 5 or (day == 4 and h > 17) or (day == 6 and h < 18) or s["kind"] == "holiday":
            return "这段时间里 MNQ 会停盘"
    else:
        s = session_status(at)
        local = at.astimezone(ET)
        if s["closed"] or (is_early_close(local.date()) and 13 <= local.hour < 20):
            return "休市日、提前收盘后不开放"
    return ""


def _stops_at(mnq: bool, hour: int) -> str:
    """hour * 3600 这一刻是不是一段连续可跑窗口的终点（休市，或美股交易日 20:00 日切）。"""
    if _halt(mnq, hour - 1):
        return ""
    if why := _halt(mnq, hour):
        return why
    if not mnq and _rollover(datetime.fromtimestamp(hour * 3600, UTC)):
        at = datetime.fromtimestamp(hour * 3600, UTC)
        a, b = (at.astimezone(ET).replace(hour=h, minute=0).astimezone(HKT) for h in (20, 21))
        return f"香港时间 {a:%H:%M}–{b:%H:%M} 日切停盘，不开放跨时段"
    return ""


def halted(symbol: str, ts: float) -> bool:
    return bool(_halt(symbol == "MNQ", int(ts // 3600)))


def next_stop(symbol: str, ts: float) -> int:
    """ts 之后第一次停盘或日切截断的时刻。"""
    mnq, hour = symbol == "MNQ", int(ts // 3600) + 1
    while not _stops_at(mnq, hour):
        hour += 1
    return hour * 3600


def cut(symbol: str, start: int, end: int, lead: int, was: int = 0) -> int:
    """实际截止：碰上停盘就提前 lead 秒。was 是这条原来的截止，没动过就不跟着新设置变。"""
    stop = next_stop(symbol, start)
    return end if end == was and end < stop else min(end, stop - lead)


def session_error(plan: dict[str, Any]) -> str:
    """这段时间能不能真下单。股票已放开周末/夜间 24/7，但仍不跨休市与 20:00 日切；期货不跨 17:00–18:00 停盘。"""
    mnq, start, stop = plan["symbol"] == "MNQ", plan["start_ts"], next_stop(plan["symbol"], plan["start_ts"])
    return _halt(mnq, start // 3600) or (_stops_at(mnq, stop // 3600) if stop < plan["end_ts"] else "")


_OLD_PRICE = ("", "none", "bar_close", "ib_close", "stale_cache", "stale_quote")  # 只有收盘价或断线前的价，和 auto-trade.js 的 isOld 一样


def check_new(item: dict[str, Any], quote: dict[str, Any] | None, plans: list[dict[str, Any]]) -> None:
    """新建的只能从现在开始，而且现价要在最低最高之间（等于也行）。改以前建好、还没开始的不看现价，开始时间不能动。"""
    if not item.get("now"):
        if item.get("plan_id"):
            old = next((p for p in plans if p["plan_id"] == item["plan_id"]), None)
            if old and item.get("start") != old["start_ts"]:
                raise PlanError("开始时间不能改")
            return
        raise PlanError("只能从现在开始，刷新页面再提交")
    low, high = _number(item.get("low"), "最低价"), _number(item.get("high"), "最高价")
    q = quote or {}
    last = q.get("last")
    if not last or last <= 0 or q.get("stale") or (q.get("price_source") or "") in _OLD_PRICE:
        raise PlanError("没拿到现价，不能挂")
    last = round(last, 2)
    if last > high:
        raise PlanError(f"现价 {last:.2f} 高过最高价 {high:.2f}，不能挂")
    if last < low:
        raise PlanError(f"现价 {last:.2f} 低过最低价 {low:.2f}，不能挂")


def save(conn: Any, data_dir: Path | str, now: datetime, item: dict[str, Any], actor: str = "", paper: bool = False, real: bool = False, lead: int = 30, shown: bool = False) -> str:
    """新建一条，或改一条还没开始的（带 plan_id），查过就存。返回 plan_id。"""
    return store(conn, now, prepare(conn, data_dir, now, item, paper, real, lead, shown), actor)


def store(conn: Any, now: datetime, plan: dict[str, Any], actor: str = "") -> str:
    """存 prepare 查过的那份。中间问过保证金的，now 要重新取：可能已经过了开始时间。"""
    with transaction(conn):
        if plan["plan_id"]:
            plan["num"] = _editable(conn, now, plan["plan_id"])["num"]
        else:  # 编号建好就固定，删掉的也占号
            plan["plan_id"] = uuid.uuid4().hex
            plan["num"] = conn.execute("SELECT COALESCE(MAX(num), 0) + 1 FROM grid_window_forecasts").fetchone()[0]
        _insert(conn, now, actor, plan)
    return plan["plan_id"]


def prepare(conn: Any, data_dir: Path | str, now: datetime, item: dict[str, Any], paper: bool = False, real: bool = False, lead: int = 30, shown: bool = False) -> dict[str, Any]:
    """查填得对不对，算好要存的那份，先不存。paper：现在连着模拟盘，可以存成真下单的；real：现在连着实盘。

    截止碰上停盘就提前 lead 秒；shown：截止是确认框里给用户看过的，算出来不一样就不收。"""
    live = bool(item.get("live"))
    if live and not (paper or real):
        raise PlanError("实盘还没开放，先用推演")
    symbol = _symbol(item.get("symbol"))
    plan_id = str(item.get("plan_id") or "")
    ts = now.timestamp()
    start, end = item.get("start"), item.get("end")
    if item.get("now"):  # 提交就开始
        start = int(ts)
    if type(start) is not int or type(end) is not int:
        raise PlanError("开始和截止时间都要填")
    if start <= ts and not item.get("now"):
        raise PlanError("这条已经开始了，去监控页改" if plan_id else "开始时间已经过了")
    if start > ts + AHEAD:
        raise PlanError("开始时间最多提前 14 天填")
    if not 0 < end - start <= LONGEST:
        raise PlanError("截止要晚于开始，最长 24 小时")
    asked, was = end, next((p["end_ts"] for p in latest(conn) if p["plan_id"] == plan_id and p["symbol"] == symbol), 0) if plan_id else 0
    end = cut(symbol, start, end, lead, was)
    if end <= start:
        raise PlanError(f"香港时间 {datetime.fromtimestamp(next_stop(symbol, start), HKT):%H:%M} 停盘，现在不能开始")
    if shown and end != asked:
        raise PlanError(CHANGED)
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
        "plan_id": plan_id, "day": day.isoformat(), "symbol": symbol,
        "contract": mnq_contract(day) if symbol == "MNQ" else "", "start_ts": start, "end_ts": end,
        "low": low, "high": high, "live": int(live), "own": int(bool(item.get("own"))), **_simulation(item, symbol, low, high),
    }  # fmt: skip
    if live:
        if error := session_error(plan):
            raise PlanError(error)
        most = MOST_EACH.get(symbol, MOST_EACH_STOCK)
        if not real and plan["shares"] // 3 > most:  # 实盘不设上限，用户在确认框里定
            raise PlanError(f"真下单时数量最多 {most * 3:,}")
    if plan_id:
        _editable(conn, now, plan_id)
    return plan


CHANGEABLE = ("low", "high", "dev", "stop_low", "stop_high", "shares", "end_ts")  # 开始后能改的，和 papertrader/runner.py 一样


def edited(conn: Any, now: datetime, item: dict[str, Any], real: bool = False, lead: int = 30, shown: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    """改一条正在跑的：返回原来的和改后的，先不存，下单程序照办了再用 record 存。lead、shown 和 save 一样。"""
    old = next((p for p in latest(conn) if p["plan_id"] == item.get("plan_id")), None)
    ts = now.timestamp()
    if old is None or not old["live"]:
        raise PlanError("找不到这条计划，请刷新页面")
    if not old["start_ts"] <= ts < old["end_ts"]:
        raise PlanError("这条没在跑，不能这样改")
    low, high, end = _number(item.get("low"), "最低价"), _number(item.get("high"), "最高价"), item.get("end")
    if not 0 < low < high <= low * 1.5:
        raise PlanError("最低价要小于最高价，也别差得太远")
    if type(end) not in (int, float) or not ts + 60 <= end <= old["start_ts"] + LONGEST:
        raise PlanError("截止要晚于现在，从开始算最长 24 小时")
    asked, end = end, cut(old["symbol"], old["start_ts"], int(end), lead, old["end_ts"])
    if end < ts + 60:
        raise PlanError("快停盘了，来不及改")
    if shown and end != asked:
        raise PlanError(CHANGED)
    new = {**old, "low": low, "high": high, "end_ts": end, **_simulation({**item, "strategy": old["strategy"]}, old["symbol"], low, high)}
    if all(new[k] == old[k] for k in CHANGEABLE):
        raise PlanError("还没改")
    if error := session_error(new):
        raise PlanError(error)
    most = MOST_EACH.get(old["symbol"], MOST_EACH_STOCK)
    if not real and new["shares"] // 3 > most:
        raise PlanError(f"真下单时数量最多 {most * 3:,}")
    return old, new


def costs_more(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """这次改动要不要先问保证金：加股数、改高低价或容差、延后截止都要；减股数、提前截止、只改止损不用。"""
    return new["shares"] > old["shares"] or new["end_ts"] > old["end_ts"] or any(new[k] != old[k] for k in ("low", "high", "dev"))


def record(conn: Any, now: datetime, plan: dict[str, Any], actor: str = "") -> None:
    with transaction(conn):
        _insert(conn, now, actor, plan)


def cancel(conn: Any, now: datetime, plan_id: str, actor: str = "") -> None:
    with transaction(conn):
        _insert(conn, now, actor, _editable(conn, now, plan_id), cancelled=1)


def drop(conn: Any, now: datetime, plan_id: str, actor: str = "") -> None:
    """到了时间但下单程序还没接手的，停掉就是撤销。接没接手由调用的人先问过程序。"""
    plan = next((p for p in latest(conn) if p["plan_id"] == plan_id), None)
    if plan is None:
        raise PlanError("找不到这条计划，请刷新页面")
    if not plan["live"] or plan["end_ts"] <= now.timestamp():
        raise PlanError("这条已经结束了")
    with transaction(conn):
        _insert(conn, now, actor, plan, cancelled=1)


def latest(conn: Any) -> list[dict[str, Any]]:
    """每条最后一次填的值，撤销的不算，新的在前。开始后写不进来，所以最后一次就是定稿。"""
    cur = conn.execute(
        f"SELECT {', '.join(FIELDS)}, created_at FROM grid_window_forecasts WHERE cancelled=0"
        " AND id IN (SELECT MAX(id) FROM grid_window_forecasts GROUP BY plan_id) ORDER BY start_ts DESC, id DESC"
    )
    return [dict(zip((*FIELDS, "created_at"), tuple(r), strict=True)) for r in cur.fetchall()]


def edits(conn: Any) -> dict[str, list[dict[str, Any]]]:
    """每条的保存记录，旧的在前；changes 是和上一次比改了什么：[字段, 原来, 现在]。"""
    cur = conn.execute(f"SELECT {', '.join(FIELDS)}, created_at FROM grid_window_forecasts WHERE cancelled=0 ORDER BY id")
    out: dict[str, list[dict[str, Any]]] = {}
    prev: dict[str, dict[str, Any]] = {}
    for raw in cur.fetchall():
        row = dict(zip((*FIELDS, "created_at"), tuple(raw), strict=True))
        old = prev.get(row["plan_id"])
        changes = [[k, old[k], row[k]] for k in SHOWN_EDITS if old[k] != row[k]] if old else []
        if not old or changes:
            out.setdefault(row["plan_id"], []).append({"at": row["created_at"], "changes": changes})
        prev[row["plan_id"]] = row
    return out


def results(data_dir: Path | str) -> dict[str, Any]:
    try:
        raw = json.loads((Path(data_dir) / RESULTS).read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def page_data(conn: Any, data_dir: Path | str, now: datetime) -> dict[str, Any]:
    done, ts = results(data_dir), now.timestamp()
    plans, log = latest(conn), edits(conn)
    for p in plans:
        p["state"] = "待开" if ts < p["start_ts"] else "进行中" if ts < p["end_ts"] else "已结束"
        p["result"] = done.get(p["plan_id"]) if p["state"] == "已结束" else None
        p["edits"] = log[p["plan_id"]]
    mnq = default_start("MNQ", now)
    stops: dict[str, list[int]] = {}  # 往后每次停盘的时刻，确认框按它写什么时候开始平仓
    for symbol in ("", "MNQ"):
        at, stops[symbol] = ts, []
        while at < ts + AHEAD + LONGEST:
            at = next_stop(symbol, at)
            stops[symbol].append(at)
    return {
        "stops": stops,
        "plans": plans,
        "strategies": STRATEGIES,
        "mnq_contract": mnq_contract(mnq.astimezone(ET).date()),
        "now": int(ts),
    }
