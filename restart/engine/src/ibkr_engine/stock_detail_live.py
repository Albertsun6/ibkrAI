"""个股详情实时分时/K 线合入与 SSE event: stock 增量推送拼装（只读，从 stock_detail.py 拆出）。"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from ibkr_engine.chart_math import spec_for
from ibkr_engine.clock import ET
from ibkr_engine.expected_range import chart_bands
from ibkr_engine.models import normalize_symbol
from ibkr_engine.us_session import equity_trade_date, session_status

log = logging.getLogger("ibkr_engine.stock_detail")


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _engine_now_et(engine: Any) -> datetime:
    clock = getattr(engine, "clock", None)
    now_et = getattr(clock, "now_et", None)
    if callable(now_et):
        try:
            moment = now_et()
        except Exception:
            moment = None
        if isinstance(moment, datetime):
            return moment.astimezone(ET) if moment.tzinfo else moment.replace(tzinfo=ET)
    return datetime.now(ET)


def _with_chg(bar: dict[str, Any], px: float) -> dict[str, Any]:
    ref = _num(bar.get("ref"))
    if ref:
        bar["chg"] = round(px - ref, 4)
        bar["chg_pct"] = (px - ref) / ref
    return bar


def live_intraday_bar(
    series: list[dict[str, Any]],
    last: Any,
    now_et: datetime,
    use_rth: int = 0,
) -> dict[str, Any] | None:
    """把成交价写进今天这根分时。分钟变了就补一根。不改入参。

    不是当天的线不动，避免休市时改写上一交易日。返回值带 append，调用方自己决定要不要写回序列。
    """
    if not series:
        return None
    px = _num(last)
    if px is None or px <= 0:
        return None
    last_bar = series[-1]
    if not isinstance(last_bar, dict):
        return None
    et_moment = now_et.astimezone(ET) if now_et.tzinfo else now_et.replace(tzinfo=ET)
    today = et_moment.date().isoformat()
    stamps = {
        str(last_bar.get("date") or "")[:10],
        str(last_bar.get("session_date") or "")[:10],
    }
    stamps.discard("")
    if today not in stamps:
        return None
    now_hm = et_moment.strftime("%H:%M")
    if int(use_rth) == 1 and not ("09:30" <= now_hm < "16:00"):
        return None
    if str(last_bar.get("time") or "") == now_hm:
        bar = dict(last_bar)
        bar["close"] = px
        hi = _num(bar.get("high"))
        lo = _num(bar.get("low"))
        bar["high"] = px if hi is None else max(hi, px)
        bar["low"] = px if lo is None else min(lo, px)
        bar["append"] = False
        return _with_chg(bar, px)
    last_key = (str(last_bar.get("date") or "")[:10], str(last_bar.get("time") or ""))
    if last_key >= (today, now_hm):
        return None
    bar = {
        "date": today,
        "time": now_hm,
        "ts": f"{today} {now_hm}",
        "open": px,
        "high": px,
        "low": px,
        "close": px,
        "volume": 0,
        "avg": last_bar.get("avg"),
        "ref": last_bar.get("ref"),
        "session": last_bar.get("session") or "",
        "session_zh": last_bar.get("session_zh") or "",
        "session_date": str(last_bar.get("session_date") or today)[:10],
        "append": True,
    }
    return _with_chg(bar, px)


_MIN_VIEW_STEP: dict[str, int] = {
    "intraday": 1,
    "d5": 1,
    "1min": 1,
    "2min": 2,
    "3min": 3,
    "5min": 5,
    "10min": 10,
    "15min": 15,
    "30min": 30,
    "60min": 60,
}


def live_chart_bar(
    series: list[dict[str, Any]],
    last: Any,
    now_et: datetime,
    view: str = "intraday",
    use_rth: int = 0,
) -> dict[str, Any] | None:
    """按周期与美东交易日将实时成交价合入末根 K 线（支持分时/5日/分钟K/日K），严格防御休市与跨日串柱。"""
    if not series:
        return None
    px = _num(last)
    if px is None or px <= 0:
        return None
    last_bar = series[-1]
    if not isinstance(last_bar, dict):
        return None
    et_moment = now_et.astimezone(ET) if now_et.tzinfo else now_et.replace(tzinfo=ET)
    sess = session_status(et_moment)
    kind = str(sess.get("kind") or "")
    trade_day = equity_trade_date(et_moment).isoformat()
    today = et_moment.date().isoformat()
    bar_sdate = str(last_bar.get("session_date") or last_bar.get("date") or "")[:10]
    bar_date = str(last_bar.get("date") or "")[:10]
    if sess.get("closed"):
        if kind in ("pause", "early_close") or today not in (bar_date, bar_sdate):
            return None
        if not ("09:30" <= et_moment.strftime("%H:%M") < "16:00"):
            return None
    if view == "day":
        if kind != "rth":
            return None
        if bar_date != trade_day:
            return None
        bar = dict(last_bar)
        bar["close"] = px
        hi = _num(bar.get("high"))
        lo = _num(bar.get("low"))
        bar["high"] = px if hi is None else max(hi, px)
        bar["low"] = px if lo is None else min(lo, px)
        bar["append"] = False
        return _with_chg(bar, px)
    step = _MIN_VIEW_STEP.get(view)
    if not step:
        return None
    now_hm = et_moment.strftime("%H:%M")
    if int(use_rth) == 1 and ((not sess.get("closed") and kind != "rth") or not ("09:30" <= now_hm < "16:00")):
        return None
    same_session = (bar_sdate == trade_day) or (view == "d5" and kind == "overnight") or (bool(sess.get("closed")) and today in (bar_date, bar_sdate))
    if not same_session:
        return None
    total_min = et_moment.hour * 60 + et_moment.minute
    bmin = (total_min // step) * step
    bucket_hm = f"{bmin // 60:02d}:{bmin % 60:02d}"
    last_key = (bar_date, str(last_bar.get("time") or ""))
    cur_key = (today, bucket_hm)
    if last_key == cur_key:
        bar = dict(last_bar)
        bar["close"] = px
        hi = _num(bar.get("high"))
        lo = _num(bar.get("low"))
        bar["high"] = px if hi is None else max(hi, px)
        bar["low"] = px if lo is None else min(lo, px)
        bar["append"] = False
        return _with_chg(bar, px)
    if last_key > cur_key:
        return None
    bar = {
        "date": today,
        "time": bucket_hm,
        "ts": f"{today} {bucket_hm}",
        "open": px,
        "high": px,
        "low": px,
        "close": px,
        "volume": 0,
        "avg": last_bar.get("avg"),
        "ref": last_bar.get("ref"),
        "session": "overnight" if kind in {"weekend_24_7", "early"} else kind,
        "session_zh": str(sess.get("label") or ""),
        "session_date": trade_day,
        "append": True,
    }
    return _with_chg(bar, px)


def resolve_chart_live_meta(
    quote: dict[str, Any],
    now_et: datetime,
    view: str,
    *,
    require_same_session: bool = True,
    unpaired_raw: bool = False,
) -> dict[str, Any]:
    """统一解析图表实时现价、来源时段标签与时间戳，供 HTTP 首屏与 WS/SSE 推送同源使用。"""
    et_moment = now_et.astimezone(ET) if now_et.tzinfo else now_et.replace(tzinfo=ET)
    sess = session_status(et_moment)
    kind, sess_lbl, trade_day = str(sess.get("kind") or ""), str(sess.get("label") or ""), str(sess.get("trade_date") or "")
    p_src = str(quote.get("price_source") or "")
    bad_src = bool(quote.get("price_note") or quote.get("stale") or p_src in {"stale_cache", "stale_quote", "none"})
    prior_close_src = p_src in {"bar_close", "ib_close", "stale_cache", "stale_quote", "none"}
    q_ts, q_day = int(quote.get("last_ts") or 0), str(quote.get("price_date") or "")[:10]
    q_lbl = str(quote.get("display_label") or quote.get("label") or "")
    q_sess = session_status(datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET)) if q_ts > 0 else None
    same_sess = (not bad_src and not prior_close_src and not unpaired_raw) and (
        (str(q_sess.get("trade_date") or "") == trade_day and (str(q_sess.get("kind") or "") == kind or (view == "day" and str(q_sess.get("kind") or "") == "rth")))
        if q_sess else ((not q_day or q_day == trade_day) and (not q_lbl or q_lbl == sess_lbl))
    )
    px = _num(quote.get("last"))
    px = px if (px is not None and px > 0) else None
    live_price = px if (not bad_src and not prior_close_src and (same_sess if require_same_session else True)) else None
    live_sess = str(q_sess.get("kind") or "") if q_sess else kind
    fallback_lbl = str(q_sess.get("label") or "") if q_sess else sess_lbl
    live_label = ""
    if live_price is not None:
        cands = (quote.get("display_label"), quote.get("ext_session_zh"), quote.get("session_label"), fallback_lbl) if not q_sess else (quote.get("display_label"), quote.get("ext_session_zh"), fallback_lbl)
        live_label = next((t for t in (str(c or "").strip() for c in cands) if t and not t.endswith("收盘")), "")
    return {
        "live_price": live_price, "live_price_label": live_label,
        "live_price_session": live_sess if live_price is not None else "",
        "quote_ts": quote.get("quote_ts"), "same_sess": same_sess,
        "sess": sess, "kind": kind, "sess_lbl": sess_lbl, "trade_day": trade_day, "q_day": q_day,
    }


def build_stock_push(
    engine: Any,
    raw_symbol: Any,
    chart: str = "day",
    use_rth: int = 1,
    full: bool = False,
) -> dict[str, Any] | None:
    """给 SSE event: stock 用的一小包。不含公司概况和选股。不发单。"""
    from ibkr_engine import stock_detail as _sd

    sym = normalize_symbol(raw_symbol)
    if sym is None:
        return None
    view = spec_for(chart).id
    rth = 0 if int(use_rth) == 0 else 1
    try:
        snap = engine.snapshot()
    except Exception:
        log.exception("个股推送读快照失败")
        return None
    connected = bool((snap.get("status") or {}).get("connected"))
    broker = getattr(engine, "broker", None)
    if broker is None:
        return None
    try:
        state = broker.detail_state(sym)
    except Exception:
        log.exception("个股推送读详情失败")
        return None
    stocks = [
        p
        for p in (snap.get("positions") or [])
        if _sd.same_symbol(p.get("symbol"), sym) and (p.get("sec_type") or "STK") != "OPT"
    ]
    main_quote = None
    if connected:
        try:
            main_quote = next((q for q in broker.quotes() if _sd.same_symbol(getattr(q, "symbol", None), sym)), None)
        except Exception:
            main_quote = None
    chart_block = _sd._chart_block(state, connected, view, rth, full=full, moment=_engine_now_et(engine))
    quote = _sd._quote_block(
        state,
        connected,
        stocks,
        main_quote,
        state.get("bars") or [],
        _sd._quote_ext_from_chart(chart_block, state),
    )
    _sd._merge_unified_quote(quote, engine, sym, connected)
    now_et = _engine_now_et(engine)
    unpaired_raw = bool((state.get("quote") or {}).get("_unpaired") and str(quote.get("price_source") or "") not in {"session", "verified_last"})
    live_meta = resolve_chart_live_meta(quote, now_et, view, require_same_session=True, unpaired_raw=unpaired_raw)
    sess, kind, sess_lbl = live_meta["sess"], live_meta["kind"], live_meta["sess_lbl"]
    trade_day, q_day, same_sess = live_meta["trade_day"], live_meta["q_day"], live_meta["same_sess"]
    quote["session_kind"], quote["session_label"] = kind, sess_lbl
    quote["session_extended"] = bool(sess.get("extended") and not sess.get("closed"))
    chart_block["live_price"] = live_meta["live_price"]
    chart_block["live_price_label"] = live_meta["live_price_label"]
    chart_block["live_price_session"] = live_meta["live_price_session"]
    if live_meta["quote_ts"] is not None:
        chart_block["quote_ts"] = live_meta["quote_ts"]
    if view == "intraday":
        chart_block["bands"] = chart_bands(quote.get("expected_range"))
    live_px = live_meta["live_price"]
    if live_px is None and rth == 0 and quote["session_extended"] and str(quote.get("ext_session") or "") == kind:
        ext_px, ext_day, bars_now = _num(quote.get("ext_last")), str(quote.get("ext_date") or "")[:10], chart_block.get("bars") or []
        if ext_px and bars_now and (not ext_day or ext_day == trade_day) and (not q_day or q_day == trade_day) and str(bars_now[-1].get("session_date") or bars_now[-1].get("date") or "")[:10] == trade_day and str(bars_now[-1].get("session") or "") == kind:
            live_px = ext_px
    raw_bars_before_live = list(chart_block.get("bars") or [])
    live = live_chart_bar(raw_bars_before_live, live_px, now_et, view=view, use_rth=rth) if (view in _MIN_VIEW_STEP or view == "day") else None
    if live is not None and chart_block.get("bars"):
        row = {k: v for k, v in live.items() if k != "append"}
        if live.get("append"):
            chart_block["bars"].append(row)
        else:
            chart_block["bars"][-1] = row
    from ibkr_engine.picks_volatility import clean_ohlcv_bars, compute_rvol
    from ibkr_engine.stock_dossier import build_intraday_levels
    from ibkr_engine.tech_analysis import build_stock_technical_bundle, extract_clean_rth_quote_ts, resolve_bars_at

    push_daily = state.get("bars") or []
    push_rth_ts = extract_clean_rth_quote_ts(now_et=now_et, quote_block=quote)
    push_rvol = compute_rvol(clean_ohlcv_bars(push_daily), as_of=now_et.date(), moment=now_et, live_vol=_num(quote.get("volume"))) if push_daily else None
    push_tl = build_intraday_levels(quote=quote, daily_bars=push_daily, ipo_price=None, ref_trade_date=equity_trade_date(now_et)) if push_daily else None
    ta_chart_bars = chart_block.get("bars") if (live is None or view == "day" or push_rth_ts is not None) else raw_bars_before_live
    if chart_block["stale_until"]:
        ta_chart_bars = None
    push_tech = build_stock_technical_bundle(symbol=sym, daily_bars=push_daily, bars_at=resolve_bars_at(state), now_et=now_et, live_price=_num(quote.get("last")), price_is_rth_live=push_rth_ts is not None, quote_ts=push_rth_ts, rvol=push_rvol, chart_view=view, chart_bars=ta_chart_bars, today_levels=push_tl) if (push_daily or chart_block.get("bars")) else None
    holdings_block = _sd._holdings_block(snap, sym, include_all_fills=False)
    if isinstance(holdings_block, dict):
        if snap.get("snapshot_seq") is not None:
            holdings_block["snapshot_seq"] = snap.get("snapshot_seq")
        if snap.get("snapshot_epoch") is not None:
            holdings_block["snapshot_epoch"] = snap.get("snapshot_epoch")
    return {
        "symbol": sym, "chart_view": view, "use_rth": rth, "quote": quote,
        "holdings": holdings_block,
        "bars_rev": chart_block.get("bars_rev") or chart_block.get("fetched_at") or "", "chart_status": chart_block.get("status") or "",
        "live_bar": live, "chart": chart_block, "technical": push_tech,
    }
