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
_SESSION_KEY = {
    "pre": "pre",
    "rth": "rth",
    "post": "post",
    "overnight": "overnight",
    "weekend_24_7": "overnight",
    "early": "overnight",
}
_SESSION_LABEL = {
    "pre": "盘前",
    "rth": "盘中",
    "post": "盘后",
    "overnight": "夜盘",
    "weekend_24_7": "24/7·周末",
    "early": "24/7·夜盘",
}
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


_UNSET_BAR_PREV = object()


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
    bar_date: str = "",
    marks_detail: dict[str, Any] | None = None,
    completed_rth_close: float | None = None,
    bar_prev_close: Any = _UNSET_BAR_PREV,
) -> dict[str, Any]:
    """一行报价。严格区分实盘成交、已完成常规收盘、IB前收与过期日 K 缓存，绝不拿旧缓存误导。"""
    from datetime import datetime, timezone

    from ibkr_engine.clock import ET
    from ibkr_engine.us_session import completed_rth_date, equity_trade_date, is_completed_daily_bar, matches_session, rth_close_dt, session_status

    kind = str((session or {}).get("kind") or "")
    closed_session = bool((session or {}).get("closed"))
    is_rth_open = kind == "rth"
    prior_close = False
    required_rth_day = str((session or {}).get("completed_rth_date") or (session or {}).get("close_date") or "")
    ib_close = _px(getattr(quote, "close", 0) if quote is not None else 0)
    close_epoch_pre = int(getattr(quote, "close_ts", 0) or 0) if quote is not None else 0
    req_close_dt_pre = rth_close_dt(required_rth_day) if required_rth_day else None
    ib_close_prior_ts = bool(ib_close > 0 and req_close_dt_pre is not None and 0 < close_epoch_pre < int(req_close_dt_pre.timestamp()))
    prev = ib_close if ib_close > 0 else _px(prev_close)
    stored = session_marks_for_day(marks, day)
    prev_stored: dict[str, float] = {}
    if (kind in {"overnight", "weekend_24_7", "early", "pause"} or closed_session) and required_rth_day and required_rth_day != day:
        prev_stored = session_marks_for_day(marks, required_rth_day)
        prev_day_meta = (marks_detail or {}).get("prev_day") if isinstance(marks_detail, dict) else None
        if isinstance(prev_day_meta, dict) and str(prev_day_meta.get("day") or "") == required_rth_day:
            p_slots = prev_day_meta.get("slots")
            if isinstance(p_slots, dict):
                for sk in ("pre", "rth", "post"):
                    if sk not in prev_stored:
                        sv = p_slots.get(sk)
                        if isinstance(sv, (tuple, list)) and len(sv) >= 1 and _px(sv[0]) > 0:
                            prev_stored[sk] = _px(sv[0])

    meta_day = str((marks_detail or {}).get("_day") or "") if isinstance(marks_detail, dict) else ""
    detail_slots = (marks_detail or {}).get("slots") if isinstance(marks_detail, dict) else {}
    detail_slot_md = (marks_detail or {}).get("slot_md") if isinstance(marks_detail, dict) else {}
    if not isinstance(detail_slots, dict):
        detail_slots = {}
    if not isinstance(detail_slot_md, dict):
        detail_slot_md = {}

    def _slot_ts(key: str) -> int:
        if not meta_day or meta_day == day:
            item = detail_slots.get(key)
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                try:
                    return int(item[1] or 0)
                except (TypeError, ValueError):
                    return 0
        if (kind in {"overnight", "weekend_24_7", "early", "pause"} or closed_session) and required_rth_day and key in ("pre", "rth", "post"):
            if meta_day == required_rth_day:
                item = detail_slots.get(key)
                if isinstance(item, (tuple, list)) and len(item) >= 2:
                    try:
                        return int(item[1] or 0)
                    except (TypeError, ValueError):
                        return 0
            prev_day_meta = (marks_detail or {}).get("prev_day") if isinstance(marks_detail, dict) else None
            if isinstance(prev_day_meta, dict) and str(prev_day_meta.get("day") or "") == required_rth_day:
                item = (prev_day_meta.get("slots") or {}).get(key)
                if isinstance(item, (tuple, list)) and len(item) >= 2:
                    try:
                        return int(item[1] or 0)
                    except (TypeError, ValueError):
                        return 0
        return 0

    def _slot_md(key: str) -> int:
        try:
            if not meta_day or meta_day == day:
                val = int(detail_slot_md.get(key) or 0)
                if val > 0:
                    return val
            if (kind in {"overnight", "weekend_24_7", "early", "pause"} or closed_session) and required_rth_day and key in ("pre", "rth", "post"):
                if meta_day == required_rth_day:
                    val = int(detail_slot_md.get(key) or 0)
                    if val > 0:
                        return val
                prev_day_meta = (marks_detail or {}).get("prev_day") if isinstance(marks_detail, dict) else None
                if isinstance(prev_day_meta, dict) and str(prev_day_meta.get("day") or "") == required_rth_day:
                    return int((prev_day_meta.get("slot_md") or {}).get(key) or 0)
        except (TypeError, ValueError):
            pass
        return 0

    def _et_date_for(ts_sec: int, fallback: str) -> str:
        if ts_sec > 0:
            try:
                return datetime.fromtimestamp(ts_sec, tz=timezone.utc).astimezone(ET).date().isoformat()
            except Exception:
                pass
        return fallback

    slot = _SESSION_KEY.get(kind)
    pre = stored.get("pre") or prev_stored.get("pre")
    post = stored.get("post") or prev_stored.get("post")
    night = stored.get("overnight")
    night_session = slot == "overnight"
    if night_session and night and not matches_session(_slot_ts("overnight"), kind, day):
        night = None
    rth = stored.get("rth") or prev_stored.get("rth")
    price = 0.0
    label = ""
    last_ts = 0
    price_date = ""
    price_source = "none"
    chosen_md = 0
    shown = _px(bar_close)
    clean_bar_date = str(bar_date or "").strip()[:10]
    fresh_rth_bar = _px(completed_rth_close)
    if fresh_rth_bar <= 0 and shown > 0 and clean_bar_date and required_rth_day and clean_bar_date == required_rth_day:
        fresh_rth_bar = shown
    bar_is_fresh = fresh_rth_bar > 0

    lv_px = 0.0
    lv_ts = 0
    lv_day = ""
    lv_kind = ""
    lv_md = 0
    lv_trade_dt_et: datetime | None = None
    lv_trade_et_day = ""
    lv_post_filled = False
    lv_pre_filled = False
    if not stale:
        lv = (marks_detail or {}).get("last_verified") if isinstance(marks_detail, dict) else None
        lv_px = _px(lv.get("price")) if isinstance(lv, dict) else 0.0
        lv_ts = int(lv.get("ts") or 0) if isinstance(lv, dict) else 0
        lv_day = str(lv.get("day") or "") if isinstance(lv, dict) else ""
        lv_kind = str(lv.get("kind") or "") if isinstance(lv, dict) else ""
        lv_md = int(lv.get("md_type") or 0) if isinstance(lv, dict) else 0
        if night_session and lv_px and not matches_session(lv_ts, kind, day):
            # 同一交易日的旧缓存不应遮住本段刚到的成交。
            if not lv_ts or matches_session(int(getattr(quote, "last_ts", 0) or 0), kind, day):
                lv_px = 0.0
        if lv_px <= 0 and quote is not None:
            q_last = _px(getattr(quote, "last", 0))
            q_ts = int(getattr(quote, "last_ts", 0) or 0)
            if q_last > 0 and q_ts > 0:
                trade_dt = datetime.fromtimestamp(q_ts, tz=timezone.utc)
                lv_px = q_last
                lv_ts = q_ts
                lv_day = equity_trade_date(trade_dt).isoformat()
                lv_kind = str(session_status(trade_dt).get("kind") or "")
                lv_md = int(getattr(quote, "market_data_type", 0) or 0)
        if lv_px > 0 and lv_ts > 0:
            lv_trade_dt_et = datetime.fromtimestamp(lv_ts, tz=timezone.utc).astimezone(ET)
            lv_trade_et_day = lv_trade_dt_et.date().isoformat()
            if night_session:
                actual = session_status(lv_trade_dt_et)
                lv_kind, lv_day = actual["kind"], actual["trade_date"]
                if (lv_kind, lv_day) not in ((kind, day), ("post", required_rth_day)):
                    lv_px = 0.0
            post_target_day = required_rth_day if (closed_session or kind in {"overnight", "weekend_24_7", "early"}) else (day if kind == "post" else "")
            if lv_px > 0 and lv_kind == "post" and not post and post_target_day and (lv_day == post_target_day or lv_trade_et_day == post_target_day):
                post = lv_px
                lv_post_filled = True
            elif lv_px > 0 and lv_kind == "pre" and not pre and kind == "pre" and (lv_day == day or lv_trade_et_day == day):
                pre = lv_px
                lv_pre_filled = True

    current = {"pre": pre, "rth": rth, "post": post, "overnight": night}.get(slot or "")
    if current and not closed_session:
        price, label = current, _SESSION_LABEL.get(kind) or _SESSION_LABEL[slot]
        last_ts = _slot_ts(slot or "")
        chosen_md = _slot_md(slot or "")
        from_lv = (slot == "post" and lv_post_filled) or (slot == "pre" and lv_pre_filled)
        if from_lv and last_ts <= 0 and lv_ts > 0:
            last_ts = lv_ts
            chosen_md = chosen_md or lv_md
            price_date = lv_trade_et_day or lv_day or day
            price_source = "verified_last"
        else:
            if slot == "overnight" and chosen_md <= 0 and overnight is not None:
                chosen_md = int(getattr(overnight, "market_data_type", 0) or 0)
            price_date = _et_date_for(last_ts, day)
            price_source = "session"
    elif kind in {"post", "overnight", "weekend_24_7", "early", "pause", "early_close"}:
        # 仅常规夜盘尚无当段成交时沿用盘后价；周末/早夜盘/停盘时段无新成交时主列优先已完成常规收盘
        if kind == "overnight" and post:
            price, label = post, _SESSION_LABEL["post"]
            last_ts = _slot_ts("post")
            chosen_md = _slot_md("post")
            if lv_post_filled and last_ts <= 0 and lv_ts > 0:
                last_ts = lv_ts
                chosen_md = chosen_md or lv_md
                price_date = lv_trade_et_day or lv_day or required_rth_day or day
                price_source = "verified_last"
            else:
                fallback_d = required_rth_day if (not stored.get("post") and required_rth_day) else day
                price_date = _et_date_for(last_ts, fallback_d)
                price_source = "session"
    elif not closed_session:
        for key in _EARLIER.get(slot or "", ()):
            earlier = {"pre": pre, "rth": rth, "post": post, "overnight": night}.get(key)
            if earlier:
                price, label = earlier, _SESSION_LABEL[key]
                last_ts = _slot_ts(key)
                chosen_md = _slot_md(key)
                fallback_d = required_rth_day if (key in prev_stored and not stored.get(key) and required_rth_day) else day
                price_date = _et_date_for(last_ts, fallback_d)
                price_source = "session"
                break

    raw_close_ts = int(getattr(quote, "close_ts", 0) or 0) if quote is not None else 0
    close_epoch = raw_close_ts
    if close_epoch <= 0:
        raw_quote_ts = getattr(quote, "ts", None) if quote is not None else None
        if raw_quote_ts is not None:
            try:
                qt = raw_quote_ts if raw_quote_ts.tzinfo else raw_quote_ts.replace(tzinfo=timezone.utc)
                close_epoch = int(qt.timestamp())
            except Exception:
                close_epoch = 0
    req_close_dt = rth_close_dt(required_rth_day) if required_rth_day else None
    q_ts_day = ""
    if close_epoch > 0:
        c_done = completed_rth_date(datetime.fromtimestamp(close_epoch, tz=timezone.utc))
        q_ts_day = c_done.isoformat() if c_done is not None else ""
    supplied_prev = _px(prev_close)
    has_pib_flip = False
    if isinstance(marks_detail, dict):
        p_ib = marks_detail.get("prev_ib_close")
        if isinstance(p_ib, (tuple, list)) and len(p_ib) >= 1:
            p_ib_px = _px(p_ib[0])
            p_ib_ts = int(p_ib[1] or 0) if len(p_ib) >= 2 else 0
            p_ib_day = str(p_ib[2] or "") if len(p_ib) >= 3 else ""
            day_ok = (p_ib_day == required_rth_day) if (p_ib_day and required_rth_day) else (
                p_ib_ts <= 0 or req_close_dt is None or p_ib_ts < int(req_close_dt.timestamp())
            )
            if p_ib_px > 0 and day_ok:
                supplied_prev = p_ib_px
                has_pib_flip = ib_close > 0 and abs(ib_close - p_ib_px) > 1e-6
    unconfirmed_early_close = (
        not has_pib_flip
        and not bar_is_fresh
        and req_close_dt is not None
        and close_epoch > 0
        and close_epoch < int(req_close_dt.timestamp()) + 900
    )
    ib_close_fresh = ib_close > 0 and (
        close_epoch <= 0
        or req_close_dt is None
        or (close_epoch >= int(req_close_dt.timestamp()) and not unconfirmed_early_close)
    )
    rth_px = _px(rth)
    ib_close_is_prior = supplied_prev > 0 and abs(ib_close - supplied_prev) < 1e-6 and (
        (rth_px > 0 and abs(rth_px - ib_close) > 1e-6)
        or (not has_pib_flip and not (fresh_rth_bar > 0 and abs(fresh_rth_bar - ib_close) < 1e-6))
    )
    verified_ib_close = (
        not stale
        and ib_close_fresh
        and close_epoch > 0
        and not ib_close_is_prior
        and not (rth_px > 0 and not has_pib_flip and not bar_is_fresh)
    )
    has_completed_rth_close = bar_is_fresh or verified_ib_close

    if price <= 0 and not stale and not closed_session:
        if lv_px > 0 and lv_ts > 0 and lv_trade_dt_et is not None and not (kind in {"weekend_24_7", "early"} and lv_kind == "post"):
            check_close_dt = req_close_dt if has_completed_rth_close else None
            after_close_beat = check_close_dt is None or lv_trade_dt_et >= check_close_dt
            min_trade_day = (day or required_rth_day) if is_rth_open else required_rth_day
            if after_close_beat and (not min_trade_day or lv_day >= min_trade_day or lv_trade_et_day >= min_trade_day):
                price = lv_px
                last_ts = lv_ts
                chosen_md = lv_md
                price_date = lv_trade_et_day or lv_day
                label = _SESSION_LABEL.get(lv_kind, "盘外" if lv_kind == "pause" else "")
                price_source = "verified_last"

    if price <= 0 and bar_is_fresh and not (stale and is_rth_open):
        price = fresh_rth_bar
        price_date = required_rth_day or clean_bar_date
        if is_rth_open:
            label = f"{price_date[5:]} 收盘" if len(price_date) >= 10 else "收盘"
            prior_close = True
        else:
            label = "收盘"
        price_source = "bar_close"
    elif price <= 0 and verified_ib_close:
        price = ib_close
        price_date = required_rth_day
        if is_rth_open:
            label = f"{price_date[5:]} 收盘" if len(price_date) >= 10 else "收盘"
            prior_close = True
        else:
            label = "收盘"
        price_source = "ib_close"
    elif price <= 0 and (kind in {"post", "overnight", "weekend_24_7", "early", "pause", "early_close"} or closed_session):
        fallback_keys = ("rth",) if closed_session else ("rth", "pre")
        for key in fallback_keys:
            earlier = {"rth": rth, "pre": pre}.get(key)
            if earlier:
                price = earlier
                # 普通盘中末笔兜底必须保留真实时段标签与时间戳，不得冒充官方收盘
                label = _SESSION_LABEL[key]
                last_ts = _slot_ts(key)
                chosen_md = _slot_md(key)
                fallback_d = required_rth_day if (key in prev_stored and not stored.get(key) and required_rth_day) else day
                price_date = _et_date_for(last_ts, fallback_d)
                price_source = "session"
                break
    if price <= 0 and not stale and ib_close_fresh and not ib_close_is_prior:
        price = ib_close
        price_date = required_rth_day
        if is_rth_open:
            label = f"{price_date[5:]} 收盘" if len(price_date) >= 10 else "收盘"
            prior_close = True
        else:
            label = "收盘"
        price_source = "ib_close"
    elif price <= 0 and not stale and (closed_session or kind in {"weekend_24_7", "early"}):
        # 停盘且无任何常规收盘源时，才兜底显示已验证的盘后/末笔成交，保留真实时段标签与时间戳
        if post:
            price, label = post, _SESSION_LABEL["post"]
            last_ts = _slot_ts("post")
            chosen_md = _slot_md("post")
            if lv_post_filled and last_ts <= 0 and lv_ts > 0:
                last_ts = lv_ts
                chosen_md = chosen_md or lv_md
                price_date = lv_trade_et_day or lv_day or required_rth_day or day
                price_source = "verified_last"
            else:
                fallback_d = required_rth_day if (not stored.get("post") and required_rth_day) else day
                price_date = _et_date_for(last_ts, fallback_d)
                price_source = "session"
        elif lv_px > 0 and lv_ts > 0 and lv_trade_dt_et is not None:
            if not required_rth_day or lv_day >= required_rth_day or lv_trade_et_day >= required_rth_day:
                price = lv_px
                last_ts = lv_ts
                chosen_md = lv_md
                price_date = lv_trade_et_day or lv_day
                label = _SESSION_LABEL.get(lv_kind, "盘外" if lv_kind == "pause" else "")
                price_source = "verified_last"
    elif price <= 0 and stale:
        if shown > 0:
            eff_bar_day = clean_bar_date or required_rth_day
            price = shown
            label = f"{eff_bar_day[5:]} 收盘" if len(eff_bar_day) >= 10 else "收盘"
            price_date = eff_bar_day
            price_source = "stale_cache"
            if is_rth_open:
                prior_close = True
        elif ib_close > 0:
            price = ib_close
            stale_q_day = q_ts_day if (q_ts_day and (not required_rth_day or q_ts_day <= required_rth_day)) else ""
            eff_stale_day = stale_q_day or required_rth_day
            if ((stale_q_day and stale_q_day != required_rth_day) or is_rth_open) and len(eff_stale_day) >= 10:
                label = f"{eff_stale_day[5:]} 收盘"
            else:
                label = "收盘"
            if is_rth_open:
                prior_close = True
            price_date = eff_stale_day
            price_source = "stale_quote"

    if stale and label == "盘中":
        label = ""

    if (
        not prior_close
        and ib_close > 0
        and supplied_prev > 0
        and abs(ib_close - supplied_prev) > 1e-6
        and (
            (
                fresh_rth_bar > 0
                and abs(ib_close - fresh_rth_bar) < 1e-6
                and (required_rth_day == day or kind in {"post", "early_close"} or price_source in {"bar_close", "ib_close"})
            )
            or (price_source in {"bar_close", "ib_close"} and abs(ib_close - price) < 1e-6)
            or (verified_ib_close and kind in {"post", "early_close"})
        )
    ):
        prev = supplied_prev

    prev_rth_info = (marks_detail or {}).get("prev_rth") if isinstance(marks_detail, dict) else None
    prev_rth_px = 0.0
    if isinstance(prev_rth_info, dict) and (not required_rth_day or str(prev_rth_info.get("day") or "") == required_rth_day):
        prev_rth_px = _px(prev_rth_info.get("price"))
    confirmed_ib_close = verified_ib_close and (has_pib_flip or bar_is_fresh)
    rth_close_ref = (
        fresh_rth_bar
        or (ib_close if confirmed_ib_close else 0.0)
        or _px(rth)
        or prev_rth_px
        or (ib_close if verified_ib_close else 0.0)
    )

    eff_prev = prev
    if label == "盘后" and price_source in {"session", "verified_last"}:
        # 盘后主列与 post_pct 严格共用常规收盘基准：缺当日收盘时涨跌留空，绝不拿前一交易日收盘错算
        eff_prev = rth_close_ref if rth_close_ref > 0 else (_px(rth) if rth else 0.0)
    elif (kind in {"overnight", "weekend_24_7", "early"} or label in {"夜盘", "24/7·周末", "24/7·夜盘", "盘外"}) and rth_close_ref > 0 and price_source in {"session", "verified_last"}:
        eff_prev = rth_close_ref
    elif (
        required_rth_day
        and required_rth_day != day
        and price_source in {"session", "verified_last"}
        and not (closed_session and label == "收盘")
        and (ib_close_prior_ts or eff_prev <= 0 or (close_epoch_pre > 0 and fresh_rth_bar > 0 and not has_pib_flip))
    ):
        verified_prior = fresh_rth_bar or (_px(bar_close) if bar_is_fresh else 0.0) or _px(prev_close)
        if verified_prior > 0:
            eff_prev = verified_prior
    if prior_close:
        if fresh_rth_bar > 0:
            eff_prev = fresh_rth_bar
        elif eff_prev <= 0 and price > 0:
            eff_prev = price
    elif bar_prev_close is not _UNSET_BAR_PREV and price_source == "bar_close":
        bp = _px(bar_prev_close)
        if bp > 0 and (not clean_bar_date or not price_date or clean_bar_date == price_date):
            eff_prev = bp
        elif ib_close <= 0 or ib_close_is_prior:
            eff_prev = bp
    if (
        not prior_close
        and (price_source in {"bar_close", "ib_close"} or (closed_session and label == "收盘"))
        and price > 0
        and abs(eff_prev - price) < 1e-6
        and supplied_prev > 0
        and abs(supplied_prev - price) > 1e-6
    ):
        eff_prev = supplied_prev

    chg = None
    pct = None
    if price > 0 and eff_prev > 0 and not prior_close and price_source not in {"stale_cache", "stale_quote", "none"}:
        chg = price - eff_prev
        pct = (chg / eff_prev) * 100.0
    close_base_post = rth_close_ref if rth_close_ref > 0 else (rth if rth else None)
    close_base_night = (
        rth_close_ref
        if rth_close_ref > 0
        else (rth if rth else (ib_close if ib_close > 0 else (_px(prev_close) if _px(prev_close) > 0 else None)))
    )
    pre_base = eff_prev if (required_rth_day and required_rth_day != day and eff_prev > 0) else prev
    pre_chg, pre_pct = _move(pre, pre_base if (pre_base > 0 and stored.get("pre")) else None)
    post_chg, post_pct = _move(post, close_base_post)
    night_chg, night_pct = _move(night, close_base_night)
    vol = _px(getattr(quote, "volume", 0) if quote is not None else 0)
    last_px = price if price > 0 else 0.0
    amt = (vol * last_px) if vol > 0 and last_px > 0 else 0.0
    delayed = bool(getattr(quote, "delayed", False)) if quote is not None else False
    md = int(getattr(quote, "market_data_type", 0) or 0) if quote is not None else 0
    eff_mark_md = chosen_md if chosen_md > 0 else md
    is_delayed = (eff_mark_md in (3, 4)) or (delayed and chosen_md not in (1, 2))
    is_frozen = (eff_mark_md == 2) and not is_delayed and price_source not in {"bar_close", "stale_cache", "none"}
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
        "prev": eff_prev or None,
        "label": label,
        "last_ts": last_ts or None,
        "price_date": price_date,
        "price_source": price_source,
        "prior_close": bool(prior_close),
        "frozen": bool(is_frozen),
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
        "delayed": is_delayed,
        "stale": bool(stale),
    }


def _daily_disk(data_dir: Path | str | None, symbol: str) -> tuple[list[dict[str, Any]], float]:
    """读取日 K 缓存 bars 与抓取时间戳 bars_at。"""
    if not data_dir or not symbol:
        return [], 0.0
    from ibkr_engine.list_metrics import _read_disk

    raw = _read_disk(cache_dir_for(data_dir), symbol)
    bars = raw.get("bars")
    if not isinstance(bars, list):
        return [], 0.0
    try:
        bars_at = float(raw.get("bars_at") or 0.0)
    except (TypeError, ValueError):
        bars_at = 0.0
    return [row for row in bars if isinstance(row, dict)], bars_at


def _daily_rows(data_dir: Path | str | None, symbol: str) -> list[dict[str, Any]]:
    """日 K 缓存里的 bars（复用 list_metrics 的 mtime 内存缓存）。没有文件或读不了就是空。不向 IB 发请求。"""
    rows, _ = _daily_disk(data_dir, symbol)
    return rows


def _is_completed_daily_bar(day_s: str, bars_at: float) -> bool:
    """委托 us_session.is_completed_daily_bar，拦截收盘前抓到的未完成日 K 快照。"""
    from ibkr_engine.us_session import is_completed_daily_bar

    return is_completed_daily_bar(day_s, bars_at)


def _bar_day(row: dict[str, Any]) -> str:
    """日 K 的日历日。YYYY-MM-DD 或 YYYYMMDD。对不上就空，不当昨收。"""
    raw = str(row.get("date") or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-" and raw[5:7].isdigit() and raw[8:10].isdigit():
        return raw[:10]
    if len(raw) >= 8 and raw[:8].isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return ""


def cached_last_close_with_date(data_dir: Path | str | None, symbol: str) -> tuple[float | None, str]:
    """最近一根已完成日 K 收盘及其日期 (close, YYYY-MM-DD)。盘中未收完快照跳过，无有效返回 (None, '')。"""
    rows, bars_at = _daily_disk(data_dir, symbol)
    for row in reversed(rows):
        day_s = _bar_day(row)
        close = _px(row.get("close"))
        if close > 0 and _is_completed_daily_bar(day_s, bars_at):
            return close, day_s
    return None, ""


def cached_close_on_date(data_dir: Path | str | None, symbol: str, target_day: str) -> float | None:
    """精确匹配指定交易日 target_day 的已完成日 K 收盘。盘中未收完或日期不符返回 None。"""
    want = str(target_day or "").strip()[:10]
    if len(want) != 10 or want[4] != "-" or want[7] != "-":
        return None
    rows, bars_at = _daily_disk(data_dir, symbol)
    if not _is_completed_daily_bar(want, bars_at):
        return None
    for row in reversed(rows):
        if _bar_day(row) == want:
            close = _px(row.get("close"))
            if close > 0:
                return close
    return None


def cached_last_close(data_dir: Path | str | None, symbol: str) -> float | None:
    """最近一根日 K 收盘，可以是当天。只用于没有现价时的显示价，不当昨收。"""
    close, _day = cached_last_close_with_date(data_dir, symbol)
    return close


def cached_bar_close(data_dir: Path | str | None, symbol: str, day: str = "") -> float | None:
    """上一交易日收盘。day 当天和更晚、或盘中未收完快照不作昨收。没有更早的收盘就是 None。"""
    cutoff = str(day or "").strip()[:10]
    if len(cutoff) != 10 or cutoff[4] != "-" or cutoff[7] != "-":
        return None
    best_day = ""
    best_close: float | None = None
    rows, bars_at = _daily_disk(data_dir, symbol)
    for row in rows:
        stamp = _bar_day(row)
        close = _px(row.get("close"))
        if not stamp or close <= 0 or stamp >= cutoff or not _is_completed_daily_bar(stamp, bars_at):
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
