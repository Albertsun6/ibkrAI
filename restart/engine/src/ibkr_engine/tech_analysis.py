"""状态自适应技术分析与涨跌评估纯计算引擎（布林带 · RSI · 均线趋势 · MACD/量能）。

严格只读：
1. 复用 chart_math 基础算子（BOLL/RSI/MACD/MA），保证卡片数字与图表画线 100% 同源。
2. 零网络 I/O、零新增 IBKR 订阅、绝不触碰任何报单/改撤入口。
3. 仅在美东当日常规盘（RTH）且报价为新鲜实时（IB md_type=1）成交价时合成末根日 K，盘外/延迟/冻结一律回退已完成日 K。
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.chart_math import bollinger, macd, moving_average, rsi, spec_for
from ibkr_engine.us_session import bars_missed_close, is_completed_daily_bar, rth_close_dt, session_status

ET = ZoneInfo("America/New_York")

_MINUTE_VIEWS: frozenset[str] = frozenset(
    {"intraday", "d5", "1min", "2min", "3min", "5min", "10min", "15min", "30min", "60min"}
)
_MINUTE_TA_MAX_BARS = 260
RESONANCE_VIEWS: frozenset[str] = _MINUTE_VIEWS | frozenset({"week", "month"})
BOARD_CHART_WHITELIST: frozenset[str] = frozenset({"day"}) | RESONANCE_VIEWS
TECH_SORT_FIELDS: frozenset[str] = frozenset({"tech_score", "rsi14", "boll_pb", "boll_bw_rank"})
_BAD_QUOTE_SOURCES: frozenset[str] = frozenset({"stale_cache", "stale_quote", "none", "bar_close", "ib_close", "position"})
_BAD_QUOTE_STATUS: frozenset[str] = frozenset({"frozen", "delayed", "offline", "none"})
_DEFAULT_MAX_QUOTE_AGE_SEC = 900.0
_FUTURE_SKEW_SEC = 5.0
_VIEW_LABELS: dict[str, str] = {
    "day": "日 K",
    "week": "周 K",
    "month": "月 K",
    "intraday": "分时",
    "d5": "五日",
    "1min": "1 分",
    "2min": "2 分",
    "3min": "3 分",
    "5min": "5 分",
    "10min": "10 分",
    "15min": "15 分",
    "30min": "30 分",
    "60min": "1 小时",
}
_CACHE_LOCK = threading.Lock()
_COMPLETED_TA_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_COMPLETED_TA_CACHE_MAX = 1024


def clear_tech_analysis_cache() -> None:
    with _CACHE_LOCK:
        _COMPLETED_TA_CACHE.clear()


def _num(val: Any) -> float | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _round_opt(val: float | None, digits: int = 2) -> float | None:
    return None if val is None else round(val, digits)


def _to_et(moment: datetime | None) -> datetime:
    if moment is None:
        return datetime.now(ET)
    return moment.astimezone(ET) if moment.tzinfo else moment.replace(tzinfo=ET)


def resolve_bars_at(state: dict[str, Any] | None) -> float:
    """统一提取日 K 抓取时间戳（epoch 秒），兼容数值型 bars_at 与 ISO 字符串 bars_fetched_at。"""
    if not isinstance(state, dict):
        return 0.0
    raw_num = _num(state.get("bars_at"))
    if raw_num is not None and raw_num > 0:
        return float(raw_num)
    iso_s = str(state.get("bars_fetched_at") or "").strip()
    if not iso_s:
        return 0.0
    try:
        dt = datetime.fromisoformat(iso_s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return float(dt.timestamp())
    except ValueError:
        return 0.0


def extract_clean_rth_quote_ts(
    *,
    now_et: datetime | None = None,
    quote_obj: Any = None,
    quote_block: dict[str, Any] | None = None,
    max_age_sec: float = _DEFAULT_MAX_QUOTE_AGE_SEC,
) -> int | None:
    """校验报价是否为美东当日常规盘（RTH）新鲜实时成交价（IB md_type=1），通过返回成交时间戳，否则 None。"""
    et = _to_et(now_et)
    sess = session_status(et)
    if sess.get("closed") or sess.get("kind") != "rth":
        return None
    trade_day = str(sess.get("trade_date") or "")
    now_ts = et.timestamp()
    age_lim = max(1.0, float(max_age_sec or _DEFAULT_MAX_QUOTE_AGE_SEC))

    def _valid_ts(q_ts: int) -> int | None:
        if q_ts <= 0:
            return None
        if q_ts > now_ts + _FUTURE_SKEW_SEC:
            return None
        if now_ts - q_ts > age_lim:
            return None
        q_et = datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET)
        q_sess = session_status(q_et)
        if str(q_sess.get("trade_date") or "") != trade_day or str(q_sess.get("kind") or "") != "rth":
            return None
        return q_ts

    if quote_block is not None:
        px = _num(quote_block.get("last"))
        if px is None or px <= 0:
            return None
        if quote_block.get("price_note") or quote_block.get("stale") or quote_block.get("delayed") or quote_block.get("frozen"):
            return None
        if str(quote_block.get("status") or "").strip().lower() in _BAD_QUOTE_STATUS:
            return None
        md_raw = quote_block.get("md_type") if quote_block.get("md_type") is not None else quote_block.get("market_data_type")
        if md_raw is not None and int(_num(md_raw) or 1) != 1:
            return None
        src = str(quote_block.get("price_source") or "").strip().lower()
        if src in _BAD_QUOTE_SOURCES:
            return None
        q_ts = int(_num(quote_block.get("last_ts")) or 0)
        return _valid_ts(q_ts)

    if quote_obj is not None:
        px = _num(getattr(quote_obj, "last", None))
        if px is None or px <= 0:
            return None
        if getattr(quote_obj, "delayed", False) or getattr(quote_obj, "stale", False) or getattr(quote_obj, "frozen", False):
            return None
        md_type = getattr(quote_obj, "market_data_type", 1)
        if md_type is not None and int(_num(md_type) or 1) != 1:
            return None
        q_ts = int(_num(getattr(quote_obj, "last_ts", None)) or 0)
        return _valid_ts(q_ts)

    return None


def is_clean_rth_live_quote(
    *,
    now_et: datetime | None = None,
    quote_obj: Any = None,
    quote_block: dict[str, Any] | None = None,
    max_age_sec: float = _DEFAULT_MAX_QUOTE_AGE_SEC,
) -> bool:
    """判定报价是否为美东当日常规盘（RTH）新鲜实时成交价，阻断盘外/延时/冻结/陈旧/未来价污染。"""
    return (
        extract_clean_rth_quote_ts(
            now_et=now_et,
            quote_obj=quote_obj,
            quote_block=quote_block,
            max_age_sec=max_age_sec,
        )
        is not None
    )


def _clean_bars_copy(raw_bars: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_day: dict[str, dict[str, Any]] = {}
    for row in raw_bars or []:
        if not isinstance(row, dict):
            continue
        day_s = str(row.get("date") or "").strip()[:10]
        close = _num(row.get("close"))
        if len(day_s) != 10 or close is None or close <= 0:
            continue
        hi = _num(row.get("high"))
        lo = _num(row.get("low"))
        op = _num(row.get("open"))
        vol = _num(row.get("volume"))
        by_day[day_s] = {
            "date": day_s,
            "open": op if (op is not None and op > 0) else close,
            "high": hi if (hi is not None and hi > 0) else close,
            "low": lo if (lo is not None and lo > 0) else close,
            "close": close,
            "volume": vol if (vol is not None and vol >= 0) else 0.0,
        }
    return [by_day[d] for d in sorted(by_day)]


def prepare_daily_bars_for_ta(
    raw_bars: list[dict[str, Any]] | None,
    *,
    bars_at: float = 0.0,
    now_et: datetime | None = None,
    live_price: float | None = None,
    price_is_rth_live: bool = False,
    quote_ts: int | None = None,
) -> tuple[list[dict[str, Any]], int, str, str]:
    """返回 (bars_copy, completed_count, inputs_basis, as_of)。绝不原地修改入参。"""
    et = _to_et(now_et)
    sess = session_status(et)
    trade_day = str(sess.get("trade_date") or "")
    rth_not_closed = str(sess.get("kind") or "") in {"overnight", "pre", "rth"} and not sess.get("closed")
    try:
        bat = float(bars_at or 0.0)
    except (TypeError, ValueError):
        bat = 0.0

    cleaned = _clean_bars_copy(raw_bars)
    completed: list[dict[str, Any]] = []
    for bar in cleaned:
        day_s = bar["date"]
        if not is_completed_daily_bar(day_s, bat):
            continue
        if rth_not_closed and trade_day and day_s >= trade_day:
            continue
        completed.append(dict(bar))

    c_count = len(completed)
    px = _num(live_price)
    if price_is_rth_live and px is not None and px > 0 and trade_day:
        out = [dict(b) for b in completed]
        if out and out[-1]["date"] == trade_day:
            tail = out[-1]
            tail["close"] = px
            tail["high"] = max(float(tail["high"]), px)
            tail["low"] = min(float(tail["low"]), px)
            c_count = max(0, len(out) - 1)
        else:
            out.append({"date": trade_day, "open": px, "high": px, "low": px, "close": px, "volume": 0.0})
        if quote_ts and int(quote_ts) > 0:
            as_of_dt = datetime.fromtimestamp(int(quote_ts), tz=timezone.utc).astimezone(ET)
        else:
            as_of_dt = et
        return out, c_count, "rth_live", as_of_dt.strftime("%Y-%m-%d %H:%M ET")

    as_of = f"{completed[-1]['date']} 收盘" if completed else ""
    return completed, c_count, "completed_daily", as_of


def _filter_rth_minute_bars(bars: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """严格按美股日历（含早收盘日 13:00）与 session 标签过滤分钟 K 线，剔除盘前/盘后/夜盘噪音。"""
    out: list[dict[str, Any]] = []
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        close = _num(row.get("close"))
        if close is None or close <= 0:
            continue
        sess = str(row.get("session") or "").strip().lower()
        if sess and sess != "rth":
            continue
        day_s = str(row.get("session_date") or row.get("date") or "").strip()[:10]
        tm = str(row.get("time") or "").strip()[:5]
        if len(tm) == 5 and ":" in tm:
            close_hm = "16:00"
            if len(day_s) == 10:
                close_dt = rth_close_dt(day_s)
                if close_dt is not None:
                    close_hm = close_dt.strftime("%H:%M")
            if tm < "09:30" or tm >= close_hm:
                continue
        hi = _num(row.get("high"))
        lo = _num(row.get("low"))
        op = _num(row.get("open"))
        out.append(
            {
                "date": str(row.get("date") or "")[:10],
                "time": str(row.get("time") or ""),
                "open": op if (op is not None and op > 0) else close,
                "high": hi if (hi is not None and hi > 0) else close,
                "low": lo if (lo is not None and lo > 0) else close,
                "close": close,
                "volume": _num(row.get("volume")) or 0.0,
            }
        )
    return out


def detect_confirmed_rsi_divergence(
    bars: list[dict[str, Any]],
    rsi14: list[float | None],
    completed_count: int,
) -> tuple[str, str]:
    """仅基于已完成收盘 K 线的已确认局部拐点（左右各 >= 2 根）检测顶/底背离，杜绝盘中闪烁。"""
    n = min(len(bars), len(rsi14), max(0, int(completed_count)))
    if n < 22:
        return "none", "无"
    start = max(2, n - 32)
    lows = [float(_num(bars[i].get("low")) or _num(bars[i].get("close")) or 0.0) for i in range(n)]
    highs = [float(_num(bars[i].get("high")) or _num(bars[i].get("close")) or 0.0) for i in range(n)]
    closes = [float(_num(bars[i].get("close")) or 0.0) for i in range(n)]

    piv_lows: list[int] = []
    piv_highs: list[int] = []
    for j in range(start, n - 2):
        if rsi14[j] is None:
            continue
        if lows[j] <= min(lows[j - 2], lows[j - 1], lows[j + 1], lows[j + 2]):
            piv_lows.append(j)
        if highs[j] >= max(highs[j - 2], highs[j - 1], highs[j + 1], highs[j + 2]):
            piv_highs.append(j)

    if len(piv_lows) >= 2:
        p2 = piv_lows[-1]
        if (n - 1) - p2 <= 6:
            for p1 in reversed(piv_lows[:-1]):
                if p2 - p1 >= 4:
                    r1, r2 = rsi14[p1], rsi14[p2]
                    if r1 is not None and r2 is not None:
                        px1 = min(lows[p1], closes[p1])
                        px2 = min(lows[p2], closes[p2])
                        if px2 < px1 * 0.998 and r2 >= r1 + 2.5 and r1 < 38.0:
                            return "bullish", "已确认底背离"
                    break

    if len(piv_highs) >= 2:
        p2 = piv_highs[-1]
        if (n - 1) - p2 <= 6:
            for p1 in reversed(piv_highs[:-1]):
                if p2 - p1 >= 4:
                    r1, r2 = rsi14[p1], rsi14[p2]
                    if r1 is not None and r2 is not None:
                        px1 = max(highs[p1], closes[p1])
                        px2 = max(highs[p2], closes[p2])
                        if px2 > px1 * 1.002 and r2 <= r1 - 2.5 and r1 > 65.0:
                            return "bearish", "已确认顶背离"
                    break

    return "none", "无"


def _rating_of(score: int) -> tuple[str, str]:
    if score >= 75:
        return "strong_bull", "强势偏多"
    if score >= 58:
        return "bull", "温和偏多"
    if score >= 43:
        return "neutral", "多空均衡"
    if score >= 26:
        return "bear", "偏空承压"
    return "strong_bear", "弱势看空"


def _build_levels(
    *,
    score: int,
    close: float,
    boll_up: float | None,
    boll_mid: float | None,
    boll_dn: float | None,
    today_levels: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    def _mk(label: str, desc: str, px: float | None, kind: str) -> dict[str, Any] | None:
        if px is None or px <= 0 or close <= 0:
            return None
        return {
            "label": label,
            "desc": desc,
            "price": round(px, 2),
            "dist_pct": round((px / close - 1.0) * 100.0, 2),
            "kind": kind,
        }

    ladder = (today_levels or {}).get("ladder") if isinstance(today_levels, dict) else None
    near_res = None
    if isinstance(ladder, list):
        for lv in ladder:
            if isinstance(lv, dict) and lv.get("kind") == "resistance":
                p = _num(lv.get("price"))
                if p is not None and p > close and (near_res is None or p < near_res[0]):
                    near_res = (p, str(lv.get("label") or lv.get("tag") or "阻力位"))

    if score >= 58:
        defense = _mk("多头防守位", "MA20 / 布林中轨（跌破转弱）", boll_mid, "support")
        if boll_up is not None and boll_up > close:
            upper = _mk("短线压制位", "布林上轨", boll_up, "resistance")
        elif near_res is not None:
            upper = _mk("上沿扩展参考", near_res[1], near_res[0], "resistance")
        else:
            upper = _mk("布林上轨参考", "布林上轨（已站上）", boll_up, "resistance")
        return defense, upper

    if score <= 42:
        defense = _mk("空头转强需站稳", "MA20 / 布林中轨", boll_mid, "resistance")
        upper = _mk("下方支撑参考", "布林下轨", boll_dn, "support")
        return defense, upper

    defense = _mk("区间下沿防守", "布林下轨", boll_dn, "support")
    upper = _mk("区间上沿突破", "布林上轨", boll_up, "resistance")
    return defense, upper


def evaluate_bars_ta(
    bars: list[dict[str, Any]] | None,
    *,
    completed_count: int | None = None,
    rvol: float | None = None,
    timeframe: str = "day",
    inputs_basis: str = "completed_daily",
    as_of: str = "",
    today_levels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """对单周期 K 线序列执行状态自适应四维技术分析。"""
    rows = [b for b in (bars or []) if isinstance(b, dict) and _num(b.get("close")) is not None and float(b["close"]) > 0]
    tf_label = _VIEW_LABELS.get(timeframe, timeframe)
    if len(rows) < 20:
        return {
            "ok": False,
            "status": "insufficient_bars",
            "timeframe": timeframe,
            "timeframe_zh": tf_label,
            "bar_count": len(rows),
            "score": None,
            "rating": None,
            "rating_code": None,
            "regime": "insufficient_bars",
            "regime_zh": "数据不足",
            "rsi14": None,
            "rsi6": None,
            "rsi_state_zh": "历史 K 线不足 20 根",
            "divergence": "none",
            "divergence_zh": "无",
            "boll_pb": None,
            "boll_bw": None,
            "boll_bw_rank": None,
            "boll_up": None,
            "boll_mid": None,
            "boll_dn": None,
            "ma_summary_zh": "",
            "macd_summary_zh": "",
            "rvol": _round_opt(_num(rvol), 2),
            "factors": [],
            "defense_level": None,
            "upper_level": None,
            "inputs_basis": inputs_basis,
            "as_of": as_of,
        }

    closes = [float(r["close"]) for r in rows]
    highs = [float(_num(r.get("high")) or r["close"]) for r in rows]
    close = closes[-1]
    prev_close = closes[-2]
    bar_open = _num(rows[-1].get("open"))
    is_intraday_tf = str(timeframe or "").strip().lower() in _MINUTE_VIEWS
    ma5_l = moving_average(closes, 5)
    ma20_l = moving_average(closes, 20)
    ma50_l = moving_average(closes, 50)
    boll_mid_l, boll_up_l, boll_dn_l = bollinger(closes, 20, 2.0)
    rsi14_l = rsi(closes, 14)
    rsi6_l = rsi(closes, 6)
    _, _, macd_hist_l = macd(closes, 12, 26, 9)

    ma5, ma20, ma50 = ma5_l[-1], ma20_l[-1], ma50_l[-1]
    b_mid, b_up, b_dn = boll_mid_l[-1], boll_up_l[-1], boll_dn_l[-1]
    cur_rsi14, prev_rsi14 = rsi14_l[-1], rsi14_l[-2]
    cur_rsi6 = rsi6_l[-1]
    prev_rsi6 = rsi6_l[-2] if len(rsi6_l) >= 2 else None

    bw_series: list[float] = []
    for m_v, u_v, d_v in zip(boll_mid_l, boll_up_l, boll_dn_l):
        if m_v is not None and u_v is not None and d_v is not None and m_v > 0:
            bw_series.append((u_v - d_v) / m_v * 100.0)

    is_flat = b_up is not None and b_dn is not None and abs(b_up - b_dn) < 1e-12
    band_w: float | None = (b_up - b_dn) if (not is_flat and b_up is not None and b_dn is not None and b_up > b_dn) else None
    if is_flat or b_up is None or b_dn is None or b_mid is None or b_mid <= 0:
        boll_pb: float | None = None
        boll_bw = 0.0 if is_flat else None
    else:
        boll_pb = round((close - b_dn) / (b_up - b_dn), 4)
        boll_bw = round((b_up - b_dn) / b_mid * 100.0, 2)
    prev_up = boll_up_l[-2] if len(boll_up_l) >= 2 else None
    prev_dn = boll_dn_l[-2] if len(boll_dn_l) >= 2 else None
    prev_pb: float | None = (
        (prev_close - prev_dn) / (prev_up - prev_dn)
        if (prev_up is not None and prev_dn is not None and abs(prev_up - prev_dn) > 1e-12)
        else None
    )

    boll_bw_rank: float | None = None
    prior_squeeze = False
    if bw_series and len(bw_series) >= 30:
        win = bw_series[-120:]
        cur_bw_raw = bw_series[-1]
        boll_bw_rank = round(sum(1 for x in win if x <= cur_bw_raw) / len(win) * 100.0, 1)
        for back in range(1, min(6, len(bw_series))):
            sub = bw_series[:-back]
            if len(sub) >= 30:
                swin = sub[-120:]
                rk = sum(1 for x in swin if x <= sub[-1]) / len(swin) * 100.0
                if rk <= 18.0:
                    prior_squeeze = True
                    break

    c_cnt = len(rows) if completed_count is None else max(0, min(len(rows), int(completed_count)))
    div_code, div_zh = detect_confirmed_rsi_divergence(rows, rsi14_l, c_cnt)

    # 盘中短敏回撤与 RSI 高位回落检测：严格锁定在分钟/分时且按当日交易日截断，防止隔夜跳空与日 K 漂移
    # 同日最高回吐窗口取含末柱共 5 根 (len-5..len-1)；RSI 历史峰值窗口取末柱之前 5 根 (len-6..len-2)
    cur_day_s = str(rows[-1].get("date") or "").strip()[:10]
    day_start = len(rows) - 1
    peak_start = len(rows) - 1
    if is_intraday_tf:
        hi_bound = max(0, len(rows) - 5)
        while day_start > hi_bound:
            prev_d = str(rows[day_start - 1].get("date") or "").strip()[:10]
            if cur_day_s and prev_d and prev_d != cur_day_s:
                break
            day_start -= 1
        pk_bound = max(0, len(rows) - 6)
        while peak_start > pk_bound:
            prev_d = str(rows[peak_start - 1].get("date") or "").strip()[:10]
            if cur_day_s and prev_d and prev_d != cur_day_s:
                break
            peak_start -= 1
    same_day_len = len(rows) - day_start
    same_day_prev_close = closes[-2] if (is_intraday_tf and same_day_len >= 2) else None
    intraday_bearish = bool(
        is_intraday_tf
        and (
            (bar_open is not None and close < bar_open)
            or (same_day_prev_close is not None and close < same_day_prev_close)
        )
    )
    r6_peak = (
        max((rsi6_l[k] for k in range(peak_start, len(rows) - 1) if rsi6_l[k] is not None), default=None)
        if is_intraday_tf
        else None
    )
    r14_peak = (
        max((rsi14_l[k] for k in range(peak_start, len(rows) - 1) if rsi14_l[k] is not None), default=None)
        if is_intraday_tf
        else None
    )
    falling2 = bool(is_intraday_tf and same_day_len >= 3 and closes[-1] < closes[-2] < closes[-3])
    prev_below_ma5 = bool(is_intraday_tf and same_day_len >= 2 and ma5_l[-2] is not None and closes[-2] < ma5_l[-2])
    same_day_hi = max(highs[day_start:]) if is_intraday_tf else None
    retrace_in_band: float | None = (
        max(0.0, (same_day_hi - close) / band_w)
        if (is_intraday_tf and same_day_hi is not None and band_w is not None and band_w > 0)
        else None
    )
    pb_falling = bool(is_intraday_tf and boll_pb is not None and prev_pb is not None and boll_pb < prev_pb and intraday_bearish)
    below_ma5 = ma5 is not None and close < ma5
    ma5_meaningful_break = bool(
        is_intraday_tf
        and below_ma5
        and (
            (band_w is not None and band_w > 0 and (ma5 - close) >= 0.08 * band_w)
            or prev_below_ma5
            or falling2
            or (cur_rsi6 is not None and cur_rsi6 < 48.0)
        )
    )
    r6_rollover = bool(
        is_intraday_tf
        and r6_peak is not None
        and cur_rsi6 is not None
        and r6_peak >= 75.0
        and cur_rsi6 <= r6_peak - 12.0
        and prev_rsi6 is not None
        and cur_rsi6 < prev_rsi6
    )
    r14_rollover = bool(
        is_intraday_tf
        and r14_peak is not None
        and cur_rsi14 is not None
        and r14_peak >= 68.0
        and cur_rsi14 <= r14_peak - 5.0
        and prev_rsi14 is not None
        and cur_rsi14 < prev_rsi14
    )
    active_pullback = bool(
        is_intraday_tf
        and (
            (ma5_meaningful_break and (intraday_bearish or falling2 or (cur_rsi6 is not None and cur_rsi6 < 48.0)))
            or ((r6_rollover or r14_rollover) and intraday_bearish)
            or (
                retrace_in_band is not None
                and ((falling2 and retrace_in_band >= 0.40) or (intraday_bearish and retrace_in_band >= 0.45))
            )
        )
    )

    # 第 1 层：市场状态门禁（区分确认放量突破、缺量突破、分钟急跌回落与缩量假突破）
    ma20_prev5 = ma20_l[-5] if len(ma20_l) >= 5 else None
    ma20_slope_pct = ((ma20 - ma20_prev5) / ma20_prev5 * 100.0) if (ma20 and ma20_prev5 and ma20_prev5 > 0) else 0.0
    rv = _num(rvol)
    vol_confirmed = rv is not None and rv >= 1.2
    vol_weak = rv is not None and rv < 1.2
    brk_up_ok = (not is_intraday_tf) or (
        not active_pullback
        and (same_day_prev_close is None or close >= same_day_prev_close)
        and (bar_open is None or close >= bar_open)
    )
    brk_dn_ok = (not is_intraday_tf) or (
        (same_day_prev_close is None or close <= same_day_prev_close)
        and (bar_open is None or close <= bar_open)
    )
    intraday_failed_brk_up = False
    intraday_paused_brk_down = False

    if is_flat:
        regime, regime_zh = "range", "区间震荡"
    elif prior_squeeze and boll_pb is not None and boll_pb > 1.0 and not vol_weak:
        if brk_up_ok:
            regime = "squeeze_breakout_up"
            regime_zh = "收口放量上破" if vol_confirmed else "收口上破"
        else:
            intraday_failed_brk_up = True
            regime, regime_zh = "range", "高位回落"
    elif prior_squeeze and boll_pb is not None and boll_pb < 0.0 and not vol_weak and brk_dn_ok:
        regime = "squeeze_breakout_down"
        regime_zh = "收口放量下破" if vol_confirmed else "收口下破"
    elif prior_squeeze and boll_pb is not None and (boll_pb > 1.0 or boll_pb < 0.0) and vol_weak:
        regime, regime_zh = "range", "突破量能不足"
    elif boll_bw_rank is not None and boll_bw_rank <= 15.0 and (boll_pb is None or 0.0 <= boll_pb <= 1.0):
        regime, regime_zh = "squeeze", "布林收口待变盘"
    elif ma20 is not None and close > ma20 and (ma50 is None or ma20 >= ma50 * 0.998) and ma20_slope_pct > 0.12:
        if active_pullback:
            regime = "range"
            regime_zh = (
                "高位回落"
                if (r6_rollover or r14_rollover or (retrace_in_band is not None and retrace_in_band >= 0.40))
                else "多头回踩"
            )
        else:
            regime, regime_zh = "trend_up", "多头趋势"
    elif ma20 is not None and close < ma20 and (ma50 is None or ma20 <= ma50 * 1.002) and ma20_slope_pct < -0.12:
        regime, regime_zh = "trend_down", "空头趋势"
    else:
        if prior_squeeze and boll_pb is not None and boll_pb < 0.0 and not vol_weak and not brk_dn_ok:
            intraday_paused_brk_down = True
        regime = "range"
        regime_zh = (
            "高位回落"
            if (is_intraday_tf and (((r6_rollover or r14_rollover) and intraday_bearish) or intraday_failed_brk_up))
            else "区间震荡"
        )

    # 第 2 层：四维状态自适应打分
    ma_parts: list[float] = []
    if ma5 is not None:
        ma_parts.append(1.0 if close > ma5 else (-1.0 if close < ma5 else 0.0))
    if ma20 is not None:
        ma_parts.append(1.0 if close > ma20 else (-1.0 if close < ma20 else 0.0))
    if ma20 is not None and ma50 is not None:
        ma_parts.append(1.0 if ma20 > ma50 else (-1.0 if ma20 < ma50 else 0.0))
    s_ma = (sum(ma_parts) / len(ma_parts) * 0.7 + _clamp(ma20_slope_pct / 2.5, -0.3, 0.3)) if ma_parts else 0.0
    if regime == "squeeze":
        s_ma *= 0.25
    elif is_intraday_tf and s_ma > 0 and (
        regime_zh in {"高位回落", "多头回踩"}
        or (ma5_meaningful_break and retrace_in_band is not None and retrace_in_band >= 0.45)
    ):
        # 仅衰减正向滞后均线贡献，严禁把负向 s_ma 乘小数而变相抬高空头得分
        s_ma *= 0.45
    s_ma = _clamp(s_ma, -1.0, 1.0)

    if ma5 and ma20 and ma50 and close > ma5 > ma20 > ma50:
        ma_zh = "MA5 > MA20 > MA50 多头排列"
    elif ma5 and ma20 and ma50 and close < ma5 < ma20 < ma50:
        ma_zh = "MA5 < MA20 < MA50 空头排列"
    elif ma20 and close > ma20:
        ma_zh = "站上 MA20 中轨"
    elif ma20 and close < ma20:
        ma_zh = "承压于 MA20 下方"
    else:
        ma_zh = "均线走平缠绕"

    # 2) 布林通道（0.25）
    if boll_pb is None:
        s_boll = 0.0
    elif regime == "squeeze":
        s_boll = 0.0
    elif regime == "squeeze_breakout_up":
        s_boll = (1.0 if (rv is not None and rv >= 1.4) else 0.90) if vol_confirmed else 0.55
    elif regime == "squeeze_breakout_down":
        s_boll = (-1.0 if (rv is not None and rv >= 1.4) else -0.90) if vol_confirmed else -0.55
    elif prior_squeeze and vol_weak and boll_pb > 1.0:
        s_boll = 0.15
    elif prior_squeeze and vol_weak and boll_pb < 0.0:
        s_boll = -0.15
    elif regime == "trend_up":
        if 0.55 <= boll_pb <= 1.05:
            s_boll = 0.50 + 0.25 * min(1.0, (boll_pb - 0.55) / 0.5)
        elif boll_pb > 1.05:
            s_boll = 0.10 if (rv is not None and rv < 0.85) else 0.65
        elif 0.38 <= boll_pb < 0.55:
            s_boll = 0.30
        else:
            s_boll = -0.25
        if pb_falling:
            s_boll = min(s_boll, 0.10 if boll_pb < 0.55 else 0.15)
    elif regime == "trend_down":
        if boll_pb <= 0.45:
            s_boll = -0.50 - 0.30 * min(1.0, (0.45 - boll_pb) / 0.5)
        elif boll_pb > 0.65:
            s_boll = 0.20
        else:
            s_boll = -0.25
    else:
        if intraday_paused_brk_down:
            s_boll = -0.15
        elif is_intraday_tf and regime_zh in {"高位回落", "多头回踩"} and intraday_bearish:
            s_boll = -0.45 if pb_falling else -0.20
        elif boll_pb <= 0.15:
            s_boll = 0.55 if close >= prev_close else -0.10
        elif boll_pb >= 0.85:
            s_boll = -0.50 if close <= prev_close else 0.05
        else:
            s_boll = _clamp((boll_pb - 0.5) * 0.4, -0.25, 0.25)

    # 3) RSI 动量与背离（0.25）：始终保留 chart_math.rsi 原值；分钟/分时启用 RSI(6) 主导 + RSI(14) 压舱共振双轨模型
    rsi_val = 50.0 if cur_rsi14 is None else float(cur_rsi14)
    rsi_rising = prev_rsi14 is not None and rsi_val > float(prev_rsi14) + 0.8
    rsi_falling = prev_rsi14 is not None and rsi_val < float(prev_rsi14) - 0.8
    rsi14_state_zh = "多空均衡"
    if cur_rsi14 is None:
        s_rsi14 = 0.0
    elif rsi_val < 28.0:
        if div_code == "bullish" or (rsi_rising and regime != "trend_down"):
            s_rsi14 = 0.65 if div_code == "bullish" else 0.45
            rsi14_state_zh = "超卖拐头企稳"
        else:
            s_rsi14 = -0.70 if regime == "trend_down" else -0.55
            rsi14_state_zh = "极弱阴跌（未拐头）"
    elif rsi_val > 78.0:
        if div_code == "bearish" or rsi_falling:
            s_rsi14 = -0.65 if div_code == "bearish" else -0.45
            rsi14_state_zh = "高位衰竭预警"
        elif regime in {"trend_up", "squeeze_breakout_up"}:
            s_rsi14 = 0.40
            rsi14_state_zh = "多头强势钝化"
        else:
            s_rsi14 = -0.20
            rsi14_state_zh = "短线超买偏热"
    elif 55.0 <= rsi_val <= 78.0:
        s_rsi14 = 0.30 + 0.35 * ((rsi_val - 55.0) / 23.0)
        if cur_rsi6 is not None and cur_rsi6 > rsi_val:
            s_rsi14 += 0.15
        if is_intraday_tf and rsi_falling and intraday_bearish:
            s_rsi14 = min(s_rsi14, 0.10)
            rsi14_state_zh = "高位回踩"
        else:
            rsi14_state_zh = "多头强势区"
    elif 28.0 <= rsi_val <= 45.0:
        s_rsi14 = -0.30 - 0.30 * ((45.0 - rsi_val) / 17.0)
        if cur_rsi6 is not None and cur_rsi6 < rsi_val:
            s_rsi14 -= 0.15
        rsi14_state_zh = "弱势承压区"
    else:
        s_rsi14 = (rsi_val - 50.0) / 20.0
        rsi14_state_zh = "中性整固"
    if r14_rollover and intraday_bearish and div_code != "bullish" and not (cur_rsi14 is not None and cur_rsi14 < 28.0 and rsi_rising):
        s_rsi14 = min(s_rsi14, -0.35)
        rsi14_state_zh = "高位回落转弱"

    if is_intraday_tf and cur_rsi6 is not None:
        rsi_mode = "dual_intraday"
        r6 = float(cur_rsi6)
        r6_rising = prev_rsi6 is not None and r6 > float(prev_rsi6) + 1.5
        r6_falling = prev_rsi6 is not None and r6 < float(prev_rsi6) - 1.5
        if r6 < 20.0:
            if div_code == "bullish" or (r6_rising and regime != "trend_down"):
                s_rsi6 = 0.65 if div_code == "bullish" else 0.50
                r6_lbl = "RSI6超卖拐头"
            else:
                s_rsi6 = -0.70 if regime == "trend_down" else -0.50
                r6_lbl = "RSI6极弱下探"
        elif r6 > 82.0:
            if div_code == "bearish" or r6_falling:
                s_rsi6 = -0.65 if div_code == "bearish" else -0.45
                r6_lbl = "RSI6高位回落"
            elif regime in {"trend_up", "squeeze_breakout_up"}:
                s_rsi6 = 0.45
                r6_lbl = "RSI6强势钝化"
            else:
                s_rsi6 = -0.25
                r6_lbl = "RSI6短线过热"
        elif 58.0 <= r6 <= 82.0:
            s_rsi6 = 0.35 + 0.40 * ((r6 - 58.0) / 24.0)
            if r6_falling and intraday_bearish:
                s_rsi6 = min(s_rsi6, 0.10)
                r6_lbl = "RSI6高区回踩"
            else:
                r6_lbl = "RSI6短线强势"
        elif 20.0 <= r6 <= 42.0:
            s_rsi6 = -0.35 - 0.35 * ((42.0 - r6) / 22.0)
            r6_lbl = "RSI6短线偏弱"
        else:
            s_rsi6 = (r6 - 50.0) / 16.0
            r6_lbl = "RSI6中性"
        if r6_rollover and intraday_bearish and div_code != "bullish" and not (r6 < 20.0 and r6_rising):
            s_rsi6 = min(s_rsi6, -0.40)
            r6_lbl = "RSI6高位回落"

        s_rsi = 0.70 * s_rsi6 + 0.30 * s_rsi14
        if s_rsi6 >= 0.25 and s_rsi14 >= 0.20:
            s_rsi += 0.10
            rsi_state_zh = "双轨偏多共振"
        elif s_rsi6 <= -0.25 and s_rsi14 <= -0.20:
            s_rsi -= 0.10
            rsi_state_zh = "双轨偏空共振"
        elif (s_rsi6 >= 0.25 and s_rsi14 <= -0.20) or (s_rsi6 <= -0.25 and s_rsi14 >= 0.20):
            s_rsi *= 0.65
            rsi_state_zh = f"{r6_lbl}（与RSI14分歧）"
        else:
            rsi_state_zh = f"{r6_lbl} · {rsi14_state_zh}"
    else:
        rsi_mode = "dual_daily"
        s_rsi = s_rsi14
        rsi_state_zh = rsi14_state_zh

    if div_code == "bullish":
        s_rsi = _clamp(s_rsi + 0.40, -1.0, 1.0)
    elif div_code == "bearish":
        s_rsi = _clamp(s_rsi - 0.40, -1.0, 1.0)
    if regime == "squeeze":
        s_rsi *= 0.35
    if is_flat:
        s_rsi *= 0.25
        rsi_state_zh = "横盘无波动"
    s_rsi = _clamp(s_rsi, -1.0, 1.0)

    # 4) MACD 与量能确认（0.15）
    h0 = macd_hist_l[-1]
    h1 = macd_hist_l[-2] if len(macd_hist_l) >= 2 else None
    s_macd = 0.0
    macd_zh = "动能平稳"
    if h0 is not None:
        if h0 > 0:
            expanding = h1 is not None and h0 > h1
            s_macd = 0.65 if expanding else (0.10 if active_pullback else 0.30)
            macd_zh = "红柱放大" if expanding else "红柱收敛"
        elif h0 < 0:
            expanding = h1 is not None and h0 < h1
            s_macd = -0.65 if expanding else -0.30
            macd_zh = "绿柱放大" if expanding else "绿柱缩短"
    if rv is not None and rv > 0:
        base_dir = s_ma + s_boll
        if base_dir > 0.25 and rv >= 1.2:
            s_macd = _clamp(s_macd + 0.35, -1.0, 1.0)
        elif base_dir < -0.25 and rv >= 1.2:
            s_macd = _clamp(s_macd - 0.35, -1.0, 1.0)
        elif rv < 0.75:
            s_macd *= 0.65
    if regime == "squeeze":
        s_macd *= 0.30

    weighted: list[tuple[str, float, float]] = [
        ("均线趋势(35%)", 0.35, s_ma),
        ("布林通道(25%)", 0.25, s_boll),
        ("RSI动量(25%)", 0.25, s_rsi),
        ("MACD·量能(15%)", 0.15, s_macd),
    ]
    w_sum = sum(w for _, w, _ in weighted)
    composite = sum(w * s for _, w, s in weighted) / w_sum if w_sum > 0 else 0.0
    score = int(round(_clamp(50.0 + 45.0 * composite, 5.0, 95.0)))
    rating_code, rating_zh = _rating_of(score)

    defense_lv, upper_lv = _build_levels(
        score=score,
        close=close,
        boll_up=b_up,
        boll_mid=b_mid,
        boll_dn=b_dn,
        today_levels=today_levels,
    )

    factors = [
        {"k": k, "v": int(round(w * s * 100.0)), "score": int(round(50.0 + 45.0 * s))}
        for k, w, s in weighted
    ]

    return {
        "ok": True,
        "status": "ok",
        "timeframe": timeframe,
        "timeframe_zh": tf_label,
        "bar_count": len(rows),
        "score": score,
        "rating": rating_zh,
        "rating_code": rating_code,
        "regime": regime,
        "regime_zh": regime_zh,
        "rsi14": cur_rsi14,
        "rsi6": cur_rsi6,
        "rsi_mode": rsi_mode,
        "rsi_state_zh": rsi_state_zh,
        "divergence": div_code,
        "divergence_zh": div_zh,
        "boll_pb": boll_pb,
        "boll_bw": boll_bw,
        "boll_bw_rank": boll_bw_rank,
        "boll_up": b_up,
        "boll_mid": b_mid,
        "boll_dn": b_dn,
        "ma_summary_zh": ma_zh,
        "macd_summary_zh": macd_zh,
        "rvol": _round_opt(rv, 2),
        "factors": factors,
        "defense_level": defense_lv,
        "upper_level": upper_lv,
        "inputs_basis": inputs_basis,
        "as_of": as_of,
    }


def _bars_digest(bars: list[dict[str, Any]]) -> str:
    h = hashlib.blake2b(digest_size=8)
    for b in bars:
        h.update(f"{b.get('date')}|{b.get('open')}|{b.get('high')}|{b.get('low')}|{b.get('close')};".encode("utf-8"))
    return h.hexdigest()


def cached_completed_daily_ta(
    symbol: str,
    completed_bars: list[dict[str, Any]],
    *,
    rvol: float | None = None,
) -> dict[str, Any]:
    """线程安全 LRU 缓存已完成日 K 评估：键含全序列内容指纹，防历史回补命中旧值。"""
    n = len(completed_bars)
    last_d = str(completed_bars[-1].get("date") or "") if n else ""
    rv_key = round(float(rvol), 2) if (_num(rvol) is not None) else None
    key = (symbol, n, _bars_digest(completed_bars), rv_key)
    with _CACHE_LOCK:
        hit = _COMPLETED_TA_CACHE.get(key)
        if hit is not None:
            _COMPLETED_TA_CACHE.move_to_end(key)
            return dict(hit)
    res = evaluate_bars_ta(
        completed_bars,
        completed_count=n,
        rvol=rvol,
        timeframe="day",
        inputs_basis="completed_daily",
        as_of=f"{last_d} 收盘" if last_d else "",
    )
    with _CACHE_LOCK:
        _COMPLETED_TA_CACHE[key] = res
        _COMPLETED_TA_CACHE.move_to_end(key)
        while len(_COMPLETED_TA_CACHE) > _COMPLETED_TA_CACHE_MAX:
            _COMPLETED_TA_CACHE.popitem(last=False)
    return dict(res)


def _format_tf_as_of(bar: dict[str, Any], is_minute: bool) -> str:
    d_str = str(bar.get("date") or "").strip()
    t_str = str(bar.get("time") or "").strip()
    if is_minute and d_str and t_str:
        return f"{d_str} {t_str}"
    return d_str or t_str


def _eval_timeframe_bars(
    bars: list[dict[str, Any]] | None,
    view: str,
    *,
    live_basis: bool,
) -> dict[str, Any] | None:
    if view not in RESONANCE_VIEWS or not bars:
        return None
    is_min = view in _MINUTE_VIEWS
    tf_bars = _filter_rth_minute_bars(bars) if is_min else _clean_bars_copy(bars)
    if is_min and len(tf_bars) > _MINUTE_TA_MAX_BARS:
        tf_bars = tf_bars[-_MINUTE_TA_MAX_BARS:]
    if len(tf_bars) < 20:
        return None
    basis = ("rth_bars" if is_min else "chart_bars") if live_basis else ("cached_rth_bars" if is_min else "cached_chart_bars")
    return evaluate_bars_ta(
        tf_bars,
        completed_count=max(0, len(tf_bars) - 1),
        rvol=None,
        timeframe=view,
        inputs_basis=basis,
        as_of=_format_tf_as_of(tf_bars[-1], is_min),
    )


def _compute_resonance(daily: dict[str, Any], active: dict[str, Any] | None) -> dict[str, Any] | None:
    if not daily.get("ok") or not active or not active.get("ok"):
        return None
    ds = daily.get("score")
    ts = active.get("score")
    if ds is None or ts is None:
        return None
    tf_zh = active.get("timeframe_zh") or active.get("timeframe") or ""
    if ds >= 58 and ts >= 58:
        return {"code": "aligned_bull", "label_zh": "共振偏多", "summary_zh": f"日 K 与 {tf_zh} 多头共振"}
    if ds <= 42 and ts <= 42:
        return {"code": "aligned_bear", "label_zh": "共振偏空", "summary_zh": f"日 K 与 {tf_zh} 空头共振"}
    if ds >= 58 and ts <= 42:
        return {"code": "diverge_bull_short_bear", "label_zh": "日多短空", "summary_zh": f"日线偏多但 {tf_zh} 转弱，谨防回踩"}
    if ds <= 42 and ts >= 58:
        return {"code": "diverge_bear_short_bull", "label_zh": "日空短多", "summary_zh": f"日线偏空、{tf_zh} 仅属超跌反抽观察"}
    return {"code": "neutral_mix", "label_zh": "周期均衡", "summary_zh": f"日 K 与 {tf_zh} 维持震荡均衡"}


def build_stock_technical_bundle(
    *,
    symbol: str,
    daily_bars: list[dict[str, Any]] | None,
    bars_at: float = 0.0,
    now_et: datetime | None = None,
    live_price: float | None = None,
    price_is_rth_live: bool = False,
    quote_ts: int | None = None,
    rvol: float | None = None,
    chart_view: str = "day",
    chart_bars: list[dict[str, Any]] | None = None,
    today_levels: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """拼装个股完整技术分析数据包：日 K 主方向 + 可选当前周期共振。"""
    bars, c_cnt, basis, as_of = prepare_daily_bars_for_ta(
        daily_bars,
        bars_at=bars_at,
        now_et=now_et,
        live_price=live_price,
        price_is_rth_live=price_is_rth_live,
        quote_ts=quote_ts,
    )
    if basis == "completed_daily" and today_levels is None:
        daily_ta = cached_completed_daily_ta(symbol, bars, rvol=rvol)
    else:
        daily_ta = evaluate_bars_ta(
            bars,
            completed_count=c_cnt,
            rvol=rvol,
            timeframe="day",
            inputs_basis=basis,
            as_of=as_of,
            today_levels=today_levels,
        )

    view = str(chart_view or "day").strip().lower()
    active_ta = _eval_timeframe_bars(chart_bars, view, live_basis=True)

    resonance = _compute_resonance(daily_ta, active_ta)
    return {
        "symbol": symbol,
        "chart_view": view,
        "chart_view_zh": _VIEW_LABELS.get(view, view),
        "daily": daily_ta,
        "active_timeframe": active_ta,
        "resonance": resonance,
    }


def _lookup_cached_series_bars(state: dict[str, Any], raw_view: str, now_et: datetime) -> list[dict[str, Any]]:
    if not isinstance(state, dict):
        return []
    spec = spec_for(raw_view)
    cached_map = state.get("cached_series")
    fetched_map = state.get("cached_series_at") or {}
    if isinstance(cached_map, dict):
        for use_rth in (1, 0):
            key = spec.key(use_rth)
            bars = cached_map.get(key)
            if isinstance(bars, list) and bars and not bars_missed_close(str(fetched_map.get(key) or ""), now_et):
                return bars
    if str(state.get("chart_view") or "").strip().lower() == spec.id:
        cb = state.get("chart_bars")
        if isinstance(cb, list) and cb and not bars_missed_close(str(state.get("chart_fetched_at") or ""), now_et):
            return cb
    return []


def enrich_board_with_cached_chart(
    engine: Any,
    symbol: str,
    detail_data: dict[str, Any],
    requested_chart: Any,
) -> dict[str, Any]:
    """AI stock_decision_board 可选多周期共振扩展：严格白名单且只读内存缓存，绝不调用 detail_want。"""
    raw = str(requested_chart or "").strip().lower()
    if not raw or raw == "day":
        return detail_data
    if raw not in BOARD_CHART_WHITELIST:
        return {"ok": False, "error": f"不支持的 chart 周期: {raw}（允许: {', '.join(sorted(BOARD_CHART_WHITELIST))}）"}
    analysis = detail_data.get("analysis")
    if not isinstance(analysis, dict):
        return detail_data
    tech = analysis.get("technical")
    if not isinstance(tech, dict) or not isinstance(tech.get("daily"), dict):
        return detail_data
    from ibkr_engine.stock_detail_live import _engine_now_et

    broker = getattr(engine, "broker", None)
    cached_bars: list[dict[str, Any]] = []
    if broker is not None:
        try:
            cached_bars = _lookup_cached_series_bars(broker.detail_state(symbol) or {}, raw, _engine_now_et(engine))
        except Exception:
            cached_bars = []
    active_ta = _eval_timeframe_bars(cached_bars, raw, live_basis=False)
    if active_ta is not None:
        tech = dict(tech)
        tech["chart_view"] = raw
        tech["chart_view_zh"] = _VIEW_LABELS.get(raw, raw)
        tech["active_timeframe"] = active_ta
        tech["resonance"] = _compute_resonance(tech["daily"], active_ta)
        tech["requested_chart_cached"] = True
        analysis = dict(analysis)
        analysis["technical"] = tech
        detail_data = dict(detail_data)
        detail_data["analysis"] = analysis
        return detail_data
    tech = dict(tech)
    tech["active_timeframe"] = None
    tech["resonance"] = None
    tech["requested_chart_cached"] = False
    analysis = dict(analysis)
    analysis["technical"] = tech
    detail_data = dict(detail_data)
    detail_data["analysis"] = analysis
    return detail_data


def build_readonly_stock_board(engine: Any, raw_symbol: Any, requested_chart: Any = None) -> dict[str, Any]:
    """直调与 MCP 共享的只读决策看板入口：先校验周期白名单，严禁调用 detail_want 或改活动订阅。"""
    from ibkr_engine.stock_detail import build_stock_detail, normalize_symbol

    sym = normalize_symbol(str(raw_symbol or "")) or ""
    if not sym:
        return {"ok": False, "error": "缺少合法股票代码 symbol"}
    raw = str(requested_chart or "").strip().lower()
    if raw and raw not in BOARD_CHART_WHITELIST:
        return {"ok": False, "error": f"不支持的 chart 周期: {raw}（允许: {', '.join(sorted(BOARD_CHART_WHITELIST))}）"}
    data = build_stock_detail(engine, sym, chart="day", readonly_cache=True)
    if not data.get("ok"):
        return data
    enriched = enrich_board_with_cached_chart(engine, sym, data, raw or "day")
    if enriched.get("ok") is False:
        return enriched
    return {
        "ok": True,
        "symbol": enriched.get("symbol") or sym,
        "connected": enriched.get("connected"),
        "header": enriched.get("header"),
        "quote": enriched.get("quote"),
        "holdings": enriched.get("holdings"),
        "analysis": enriched.get("analysis"),
    }


def parse_tech_screener_filters(a: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """解析 picks_screener_rank 的技术面筛选参数。返回 (filters, error)。"""
    out: dict[str, Any] = {}
    for k, lo, hi in (
        ("min_tech_score", 0.0, 100.0),
        ("max_tech_score", 0.0, 100.0),
        ("min_rsi", 0.0, 100.0),
        ("max_rsi", 0.0, 100.0),
    ):
        if a.get(k) not in (None, ""):
            val = _num(a.get(k))
            if val is None or val < lo or val > hi:
                return None, f"参数 {k} 必须为 {int(lo)}–{int(hi)} 之间的有限数字"
            out[k] = val
    if a.get("boll_squeeze_only") not in (None, "", False):
        if not isinstance(a.get("boll_squeeze_only"), bool):
            return None, "参数 boll_squeeze_only 必须为布尔值"
        out["boll_squeeze_only"] = True
    return out, None


def row_passes_tech_filters(row: dict[str, Any], filters: dict[str, Any]) -> bool:
    if not filters:
        return True
    ts = _num(row.get("tech_score"))
    r14 = _num(row.get("rsi14"))
    bwr = _num(row.get("boll_bw_rank"))
    if "min_tech_score" in filters and (ts is None or ts < filters["min_tech_score"]):
        return False
    if "max_tech_score" in filters and (ts is None or ts > filters["max_tech_score"]):
        return False
    if "min_rsi" in filters and (r14 is None or r14 < filters["min_rsi"]):
        return False
    if "max_rsi" in filters and (r14 is None or r14 > filters["max_rsi"]):
        return False
    if filters.get("boll_squeeze_only"):
        reg = str(row.get("tech_regime") or "")
        if reg not in {"squeeze", "squeeze_breakout_up", "squeeze_breakout_down"} and (bwr is None or bwr > 15.0):
            return False
    return True
