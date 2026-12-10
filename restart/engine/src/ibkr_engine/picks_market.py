"""选股页行情：只订 SMART，离开页面退订。盘口另算，权限不够就空着。

不下单。指数用已经能订的 ETF（DIA / QQQ / SPY），不另找指数合约。
新开的行情线有上限，持仓和策略宇宙已经占着的线不重复订，也不因为离开选股被取消。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ibkr_engine.ib.detail_feed import cache_dir_for
from ibkr_engine.stock_detail import normalize_symbol

# 和关注页一样只订 SMART。新开的线不超过这个数，避免把 IB 行情行数打满。
PICKS_LINE_BUDGET = 40
# 底栏订的是这三只 ETF。标签就用代码，不写成道指 / 纳指 / 标普。
INDEX_PROXIES: tuple[tuple[str, str], ...] = (
    ("DIA", "DIA"),
    ("QQQ", "QQQ"),
    ("SPY", "SPY"),
)
_SESSION_KEY = {"pre": "pre", "rth": "rth", "post": "post", "overnight": "overnight"}
_SESSION_LABEL = {"pre": "盘前", "rth": "盘中", "post": "盘后", "overnight": "夜盘"}
# 当前时段还没有成交时，用今天更早时段的价，不要退回昨收。
_EARLIER = {
    "overnight": (),
    "pre": ("overnight",),
    "rth": ("pre", "overnight"),
    "post": ("rth", "pre", "overnight"),
}


def _symbol_keys(symbol: str) -> list[str]:
    text = str(symbol or "").strip().upper()
    keys: list[str] = []
    for item in (text, text.replace(".", " "), text.replace(" ", ".")):
        if item and item not in keys:
            keys.append(item)
    norm = normalize_symbol(text)
    if norm and norm not in keys:
        keys.append(norm)
    return keys


def lookup_marks(marks: dict[str, Any] | None, symbol: str) -> dict[str, Any]:
    """BRK.B 和 BRK B 是同一只。时段价存在哪一种写法下都能读到。"""
    if not isinstance(marks, dict):
        return {}
    for key in _symbol_keys(symbol):
        row = marks.get(key)
        if isinstance(row, dict):
            return row
    return {}


def _norm_set(symbols: set[str] | list[str]) -> set[str]:
    out: set[str] = set()
    for raw in symbols:
        sym = normalize_symbol(raw) or ""
        if sym:
            out.add(sym)
    return out


def plan_picks_market_data(
    *,
    active: bool,
    wanted: list[str],
    already: set[str],
    owned: set[str],
    keep: set[str],
    budget: int = PICKS_LINE_BUDGET,
) -> dict[str, Any]:
    """选股页行情线。形状和 plan_watch_market_data 一样，多一个 deferred。

    subscribe 只含还没订上、而且落在本次预算里的代码。
    超出预算的代码放进 deferred，这一轮不发 reqMktData。
    active 为假时不订新的，并取消只属于选股页的线。
    already / owned / keep 里的 BRK B 与 BRK.B 算同一条线，避免再开一路订不上的代码。
    """
    ordered: list[str] = []
    if active:
        for raw in wanted:
            symbol = normalize_symbol(raw) or ""
            if symbol and symbol not in ordered:
                ordered.append(symbol)
    already = _norm_set(already)
    owned = _norm_set(owned)
    keep = _norm_set(keep)
    cap = max(0, int(budget))
    capped: list[str] = []
    deferred: list[str] = []
    fresh = 0
    for symbol in ordered:
        if symbol in already or symbol in owned:
            capped.append(symbol)
            continue
        if fresh >= cap:
            deferred.append(symbol)
            continue
        capped.append(symbol)
        fresh += 1
    want = set(capped)
    cancel = [symbol for symbol in owned if symbol not in want and symbol not in keep]
    release = [symbol for symbol in owned if symbol not in want and symbol in keep]
    subscribe = [symbol for symbol in capped if symbol not in already and symbol not in owned]
    return {
        "exchange": "SMART",
        "sec_type": "STK",
        "subscribe": subscribe,
        "cancel": cancel,
        "release": release,
        "deferred": deferred,
        "budget": cap,
    }


def plan_index_market_data(
    *,
    active: bool,
    already: set[str],
    owned: set[str],
    keep: set[str],
    budget: int | None = None,
) -> dict[str, Any]:
    """底栏三只 ETF。离开面板时取消只为底栏订的线。预算再被行情线数上限卡住。"""
    wanted = [symbol for _label, symbol in INDEX_PROXIES] if active else []
    cap = len(INDEX_PROXIES) if budget is None else max(0, min(len(INDEX_PROXIES), int(budget)))
    return plan_picks_market_data(
        active=active,
        wanted=wanted,
        already=already,
        owned=owned,
        keep=keep,
        budget=cap,
    )


def session_marks_for_day(marks: dict[str, Any] | None, day: str) -> dict[str, float]:
    """只留当天记下的时段价。没有日期、或日期不是今天的，整份丢掉。

    订阅后回推的上一笔不进这里。换交易日留下的昨天盘后价也不进这里。
    """
    if not isinstance(marks, dict) or not day:
        return {}
    if str(marks.get("_day") or "") != day:
        return {}
    out: dict[str, float] = {}
    for key in ("pre", "rth", "post", "overnight"):
        price = _px(marks.get(key))
        if price > 0:
            out[key] = price
    return out


def book_error_hides(code: int, message: str = "") -> bool:
    """盘口请求的错误要整块藏起来，不能一直等。

    10092 是 SMART 深度没开 isSmartDepth，或这档深度订不到。10190 是逐笔并发上限。
    """
    try:
        number = int(code)
    except (TypeError, ValueError):
        number = 0
    if number in {354, 10089, 10090, 10092, 10167, 10186, 10189, 10190, 10197, 2152, 309, 310, 316, 317}:
        return True
    text = str(message or "").lower()
    return "permission" in text or "subscription" in text or "deep market" in text or "10092" in text


def tape_day_and_clock(when: Any) -> tuple[str, str]:
    """返回美东 (YYYY-MM-DD, HH:MM:SS)。"""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    et = ZoneInfo("America/New_York")
    if isinstance(when, datetime):
        moment = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        local = moment.astimezone(et)
        return local.date().isoformat(), local.strftime("%H:%M:%S")
    try:
        number = float(when)
    except (TypeError, ValueError):
        return "", ""
    if number <= 0:
        return "", ""
    if number > 1e12:
        number = number / 1000.0
    local = datetime.fromtimestamp(number, tz=timezone.utc).astimezone(et)
    return local.date().isoformat(), local.strftime("%H:%M:%S")


def tape_clock(when: Any) -> str:
    """逐笔时间用美东。IB 给的是 Unix 秒，不是已经格式化好的钟点。"""
    _day, clock = tape_day_and_clock(when)
    return clock


def classify_tape_direction(
    price: float,
    *,
    bid: float = 0.0,
    ask: float = 0.0,
    allow_quote: bool = False,
    realtime: bool = True,
    prev_price: float | None = None,
    prev_dir: str = "N",
) -> str:
    """仅当 realtime 且证据明确时判别买盘(B)/卖盘(S)；延时或证据不足统一归 N。"""
    if not realtime or price <= 0:
        return "N"
    if allow_quote and bid > 0 and ask > 0 and bid <= ask:
        if price >= ask - 1e-9:
            return "B"
        if price <= bid + 1e-9:
            return "S"
        if bid < ask - 1e-9:
            return "N"
    if prev_price is not None and prev_price > 0:
        if price > prev_price + 1e-9:
            return "B"
        if price < prev_price - 1e-9:
            return "S"
        if prev_dir in {"B", "S"}:
            return prev_dir
    return "N"


def _move(price: float | None, base: float | None) -> tuple[float | None, float | None]:
    if price is None or base is None or base <= 0:
        return None, None
    chg = price - base
    return chg, (chg / base) * 100.0


def display_quote(
    *,
    symbol: str,
    quote: Any,
    overnight: Any,
    session: dict[str, Any],
    marks: dict[str, Any] | None,
    bar_close: float | None,
    day: str = "",
    prev_close: float | None = None,
    stale: bool = False,
) -> dict[str, Any]:
    """一行报价。涨跌相对昨收。

    昨收先用 quote.close。没有这笔时用上一交易日的日 K 收盘（prev_close）。
    bar_close 是最近一根日 K，可以是当天，只在没有现价时拿来显示，不当昨收。
    没有可靠昨收时涨跌留空，页面显示 --。
    盘前、盘后、夜盘三列只放各自时段的成交。没有就是空，不拿现价配别的时段标签。
    盘前涨跌相对昨收。盘后和夜盘相对当日盘中收盘；没有当日收盘，涨跌留空。
    当前时段没有成交时，主价格用最近收盘，不把别的时段的价当成现在的价。
    行情过期时不把主价格标成盘中。
    """
    kind = str((session or {}).get("kind") or "")
    prev = _px(getattr(quote, "close", 0) if quote is not None else 0)
    if prev <= 0:
        prev = _px(prev_close)
    stored = session_marks_for_day(marks, day)
    slot = _SESSION_KEY.get(kind)
    pre = stored.get("pre")
    post = stored.get("post")
    night = stored.get("overnight")
    rth = stored.get("rth")
    price = 0.0
    label = ""
    current = {"pre": pre, "rth": rth, "post": post, "overnight": night}.get(slot or "")
    if current:
        price, label = current, _SESSION_LABEL[slot]
    else:
        for key in _EARLIER.get(slot or "", ()):
            earlier = {"pre": pre, "rth": rth, "post": post, "overnight": night}.get(key)
            if earlier:
                price, label = earlier, _SESSION_LABEL[key]
                break
    shown = _px(bar_close)
    if price <= 0 and shown > 0:
        price, label = shown, "收盘"
    elif price <= 0 and prev > 0:
        price, label = prev, "收盘"
    if stale and label == "盘中":
        label = ""
    chg = None
    pct = None
    if price > 0 and prev > 0:
        chg = price - prev
        pct = (chg / prev) * 100.0
    close_base_post = rth if rth else (shown if kind in {"post", "pause"} and shown > 0 else None)
    close_base_night = rth if rth else (prev if prev > 0 else None)
    pre_chg, pre_pct = _move(pre, prev if prev > 0 else None)
    post_chg, post_pct = _move(post, close_base_post)
    night_chg, night_pct = _move(night, close_base_night)
    vol = _px(getattr(quote, "volume", 0) if quote is not None else 0)
    last_px = price if price > 0 else 0.0
    amt = (vol * last_px) if vol > 0 and last_px > 0 else 0.0
    delayed = bool(getattr(quote, "delayed", False)) if quote is not None else False
    md = int(getattr(quote, "market_data_type", 0) or 0) if quote is not None else 0
    raw_iv = getattr(quote, "implied_vol", None) if quote is not None else None
    from ibkr_engine.expected_range import normalize_iv

    norm_iv = normalize_iv(raw_iv)
    iv_pct = round(norm_iv * 100.0, 2) if norm_iv is not None else None
    # overnight 参数留给已经分开存的夜盘报价。没写进当天标记的，不拿来填夜盘列。
    _ = overnight
    return {
        "symbol": symbol,
        "last": last_px or None,
        "chg": chg,
        "pct": pct,
        "vol": vol or None,
        "amt": amt or None,
        "high": _or_none(getattr(quote, "high", 0) if quote is not None else 0),
        "low": _or_none(getattr(quote, "low", 0) if quote is not None else 0),
        "open": _or_none(getattr(quote, "open", 0) if quote is not None else 0),
        "prev": prev or None,
        "label": label,
        "pre": pre,
        "post": post,
        "night": night,
        "rth": rth,
        "pre_chg": pre_chg,
        "pre_pct": pre_pct,
        "post_chg": post_chg,
        "post_pct": post_pct,
        "night_chg": night_chg,
        "night_pct": night_pct,
        "pre_label": "盘前" if pre else "",
        "post_label": "盘后" if post else "",
        "night_label": "夜盘" if night else "",
        "rth_label": "盘中" if rth else "",
        "bid": _or_none(getattr(quote, "bid", 0) if quote is not None else 0),
        "ask": _or_none(getattr(quote, "ask", 0) if quote is not None else 0),
        "bid_size": _or_none(getattr(quote, "bid_size", 0) if quote is not None else 0),
        "ask_size": _or_none(getattr(quote, "ask_size", 0) if quote is not None else 0),
        "iv": iv_pct,
        "delayed": delayed or md in (3, 4),
        "stale": bool(stale),
    }


def _daily_rows(data_dir: Path | str | None, symbol: str) -> list[dict[str, Any]]:
    """日 K 缓存里的 bars（复用 list_metrics 的 mtime 内存缓存）。没有文件或读不了就是空。不向 IB 发请求。"""
    if not data_dir or not symbol:
        return []
    from ibkr_engine.list_metrics import _read_disk

    bars = _read_disk(cache_dir_for(data_dir), symbol).get("bars")
    if not isinstance(bars, list):
        return []
    return [row for row in bars if isinstance(row, dict)]


def _bar_day(row: dict[str, Any]) -> str:
    """日 K 的日历日。YYYY-MM-DD 或 YYYYMMDD。对不上就空，不当昨收。"""
    raw = str(row.get("date") or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-" and raw[5:7].isdigit() and raw[8:10].isdigit():
        return raw[:10]
    if len(raw) >= 8 and raw[:8].isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return ""


def cached_last_close(data_dir: Path | str | None, symbol: str) -> float | None:
    """最近一根日 K 收盘，可以是当天。只用于没有现价时的显示价，不当昨收。"""
    for row in reversed(_daily_rows(data_dir, symbol)):
        close = _px(row.get("close"))
        if close > 0:
            return close
    return None


def cached_bar_close(data_dir: Path | str | None, symbol: str, day: str = "") -> float | None:
    """上一交易日收盘。day 当天和更晚的 bar 不当昨收。没有更早的收盘就是 None。"""
    cutoff = str(day or "").strip()[:10]
    if len(cutoff) != 10 or cutoff[4] != "-" or cutoff[7] != "-":
        return None
    best_day = ""
    best_close: float | None = None
    for row in _daily_rows(data_dir, symbol):
        stamp = _bar_day(row)
        close = _px(row.get("close"))
        if not stamp or close <= 0 or stamp >= cutoff:
            continue
        if stamp >= best_day:
            best_day = stamp
            best_close = close
    return best_close


def index_rows(board: dict[str, dict[str, Any]], *, stale: bool = False) -> list[dict[str, Any]]:
    """底栏 DIA / QQQ / SPY。行情过期时涨跌留空，页面显示 --，不写说明。"""
    rows = []
    for label, symbol in INDEX_PROXIES:
        row = dict(board.get(symbol) or {})
        row["key"] = label
        row["symbol"] = symbol
        if stale:
            row["stale"] = True
            row["chg"] = None
            row["pct"] = None
            if row.get("label") == "盘中":
                row["label"] = ""
        rows.append(row)
    return rows


def _px(value: Any) -> float:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number <= 0 or number >= 1e300:
        return 0.0
    return number


def _or_none(value: Any) -> float | None:
    number = _px(value)
    return number if number > 0 else None
