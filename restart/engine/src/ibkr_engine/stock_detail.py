"""个股详情页（#52 第一版，#81 走势图，#96 四时段）的数据拼装。只读：不发单、不改单、不撤单。

六块：顶部标题栏、当前行情、走势图（分时 / 五日 / 日周月季年 K / 分钟 K，均线与副图指标自算）、
我的持仓（正股、期权、挂单、成交、草稿，只看）、公司概况、选股评分与入选理由。

数据来源：
- 行情、日 K、合约资料：IB（broker.detail_*，按需请求，见 ib/detail_feed.py）。
- 持仓、挂单、成交、草稿：引擎快照（持仓和挂单与对应页同一份；成交是最近一个美股交易日）。
- 公司概况：选股名单 config/stock_picks.json、中文名对照 config/company_names_zh.yaml、
  可选的 config/company_profiles.json（scripts/fetch_sec_profiles.py 从 SEC EDGAR 生成）。
没有的数据不编造：公司概况显示「—」，其余区块显示「暂无」。
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.chart_math import (
    MAX_BARS_OUT,
    OVERLAYS,
    SUBS,
    bar_size_zh,
    daily_close_map,
    moving_average,
    prepare_series,
    prev_close_line,
    spec_for,
    views_public,
)
from ibkr_engine.clock import ET
from ibkr_engine.expected_range import chart_bands, range_view
from ibkr_engine.fill_notices import split_exec_id
from ibkr_engine.fills import moment_of, trading_day
from ibkr_engine.company_names import cached_company_names, lookup_company
from ibkr_engine.session_bands import extended_last, merge_session_bars, overnight_note, parse_trading_hours
from ibkr_engine.stock_dossier import build_stock_analysis, dossiers_path, load_stock_dossiers
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.models import _URL_SYMBOL, empty_detail_state, normalize_symbol
from ibkr_engine.us_session import equity_trade_date, rth_close_dt, session_status

log = logging.getLogger("ibkr_engine.stock_detail")

NONE_ZH = "暂无"
DASH = "—"
CHART_DAYS = 126  # 约半年交易日
TRANSLATED_TAG = "译文"

# 简介末尾的「来源：…」整段（同一行或单独一行）。有 description_source 时渲染前去掉，避免和「介绍来源」行重复。
_TRAILING_SOURCE = re.compile(r"(?:^|\s*\n\s*|\s+)来源：[^\n]*\s*$")
_HTTP_URL = re.compile(r"https?://\S+")
_SOURCE_PREFIX = re.compile(r"^来源：\s*")
_FILED_PAREN = re.compile(r"（\s*提交日\s*([^）]+?)\s*）")


def same_symbol(a: Any, b: Any) -> bool:
    na, nb = normalize_symbol(a), normalize_symbol(b)
    return bool(na) and na == nb


def chart_series(bars: list[dict[str, Any]], days: int = CHART_DAYS) -> list[dict[str, Any]]:
    """用全部日 K 算均线，再截最近 days 根，保证半年图的第一根就有 50 日均线。"""
    return prepare_series(bars, spec_for("day"), limit=days)


def profiles_path(stock_picks_path: Path | None) -> Path | None:
    if not stock_picks_path:
        return None
    return Path(stock_picks_path).with_name("company_profiles.json")


_profile_cache: dict[str, Any] = {"key": None, "data": {}}


def load_company_profiles(path: Path | None) -> dict[str, dict[str, Any]]:
    """SEC 公司资料（可选文件）。按 (path, st_ino, st_mtime_ns, st_size) 缓存并返回深拷贝；坏文件当作没有。"""
    if path is None:
        return {}
    p = Path(path)
    try:
        with p.open("r", encoding="utf-8") as fh:
            st = os.fstat(fh.fileno())
            cache_key = (str(p), st.st_ino, st.st_mtime_ns, st.st_size)
            if _profile_cache["key"] == cache_key:
                return copy.deepcopy(_profile_cache["data"])
            raw = json.load(fh)
    except (OSError, ValueError):
        if p.exists():
            log.warning("company_profiles.json 读不了")
        return {}
    data = raw.get("profiles") if isinstance(raw, dict) else None
    out: dict[str, dict[str, Any]] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            sym = normalize_symbol(key)
            if sym and isinstance(value, dict):
                out[sym] = value
    _profile_cache.update(key=cache_key, data=out)
    return copy.deepcopy(out)


def _find_pick(picks: dict[str, Any], symbol: str) -> dict[str, Any] | None:
    for row in picks.get("rows") or []:
        if same_symbol(row.get("symbol"), symbol):
            return row
    return None


def _strip_zh_suffix(name: str, zh: str) -> str:
    """选股名单的英文名写成「Apple Inc.（苹果）」，详情页拆开显示。"""
    if zh and name.endswith(f"（{zh}）"):
        return name[: -len(f"（{zh}）")].strip()
    return name


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _row(label: str, value: Any, *, tag: str = "", note: str = "", href: str = "", kind: str = "text", missing: str = NONE_ZH) -> dict[str, Any]:
    text = "" if value is None else str(value).strip()
    return {"label": label, "value": text or missing, "empty": not text, "tag": tag if text else "", "note": note, "href": href if text else "", "kind": kind}


def _description_body(description: Any, source: Any) -> str:
    """页面上的公司介绍。有 description_source 时去掉末尾「来源：…」，JSON 原文不动。"""
    text = "" if description is None else str(description).strip()
    if isinstance(source, dict) and text:
        text = _TRAILING_SOURCE.sub("", text).strip()
    return text


def _description_source_label(source: Any) -> str:
    """介绍来源的链接文字，例如「英伟达 2026 财年 10-K，提交日 2026-02-25」。缺了就返回空串。"""
    if not isinstance(source, dict):
        return ""
    text = str(source.get("text_zh") or source.get("text") or "")
    text = _HTTP_URL.sub("", text)
    text = _SOURCE_PREFIX.sub("", text.strip()).strip()
    text = _FILED_PAREN.sub(r"，提交日 \1", text)
    text = re.sub(r"[ \t]+", " ", text).strip(" ，")
    if text:
        return text
    fy = str(source.get("fiscal_year_zh") or "").strip()
    form = str(source.get("form") or "").strip()
    filed = str(source.get("filed") or "").strip()
    head = " ".join(part for part in (fy, form) if part)
    if head and filed:
        return f"{head}，提交日 {filed}"
    return head or (f"提交日 {filed}" if filed else "")


def _http_href(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith("https://") or text.startswith("http://"):
        return text
    return ""


def _fy_end_zh(raw: str) -> str:
    text = (raw or "").strip()
    if len(text) == 4 and text.isdigit():
        return f"{int(text[:2])} 月 {int(text[2:])} 日"
    return text


def _quote_ext_from_chart(chart: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    bars = chart.get("bars") or []
    if any(row.get("session") for row in bars):
        return extended_last(bars)
    return _extended_quote(state)


def _extended_quote(state: dict[str, Any], merged: list[dict] | None = None) -> dict[str, Any]:
    """夜盘 / 盘前 / 盘后最新价。当前图已经合并过就用那一份，否则用缓存里的扩展 K 线。"""
    if merged:
        return extended_last(merged)
    windows = parse_trading_hours(
        str(state.get("overnight_trading_hours") or ""),
        str(state.get("overnight_time_zone") or ""),
    )
    bars = merge_session_bars(state.get("ext_smart_bars") or [], state.get("ext_ovn_bars") or [], windows)
    return extended_last(bars)


def _quote_block(
    state: dict[str, Any],
    connected: bool,
    positions: list[dict],
    main_quote: Any,
    bars: list[dict],
    ext: dict[str, Any] | None = None,
) -> dict[str, Any]:
    q = dict(state.get("quote") or {})
    md = int(state.get("md_type") or 0)
    if not q and main_quote is not None and connected:
        # 引擎本来就订着的行情（持仓里的股票）。
        q = {
            "last": _num(getattr(main_quote, "last", None)) or None,
            "bid": _num(getattr(main_quote, "bid", None)) or None,
            "ask": _num(getattr(main_quote, "ask", None)) or None,
            "close": _num(getattr(main_quote, "close", None)) or None,
            "last_ts": int(getattr(main_quote, "last_ts", 0) or 0) or None,
        }
        q = {k: v for k, v in q.items() if v}
        if q:
            md = int(getattr(main_quote, "market_data_type", 1) or 1)
            if getattr(main_quote, "delayed", False) and md < 3:
                md = 3
    # 没连上时，缓存里的报价是旧的，不当行情显示。
    if not connected:
        q = {}
    has_price = any(q.get(k) for k in ("last", "bid", "ask", "close"))
    if has_price:
        if md == 2:
            status, status_zh = "frozen", "已休市"
        elif md in (3, 4):
            status, status_zh = "delayed", "延时"
        else:
            status, status_zh = "live", "实时"
    else:
        status, status_zh = "none", "无"
    last = q.get("last") if has_price else None
    price_note = ""
    if last is None and has_price:
        if bars and _num(bars[-1].get("close")):
            # 休市时 IB 的「收盘价」tick 是上上个交易日的；最近一根日 K 才是最新收盘。
            last = _num(bars[-1].get("close"))
            price_note = f"没有最新成交价（休市或还没开盘），显示最近一根日 K 的收盘价（{bars[-1].get('date')}）"
        else:
            last = q.get("close")
            if last is not None:
                price_note = "没有最新成交价，显示昨收"
    if last is None:
        stock_pos = next((p for p in positions if p.get("sec_type") == "STK" and _num(p.get("market_price"))), None)
        if stock_pos is not None:
            last = _num(stock_pos.get("market_price"))
            price_note = "没有行情，显示持仓里 IB 给的市价（约 3 分钟更新）" if connected else "未连接 IB Gateway，显示断开前持仓里的市价"
        elif bars:
            last = _num(bars[-1].get("close"))
            price_note = f"{'没有行情' if connected else '未连接 IB Gateway'}，显示最近一根日 K 的收盘价（{bars[-1].get('date')}）"
    prev = q.get("close") if has_price else None
    change = change_pct = None
    if last is not None and prev:
        change = last - prev
        change_pct = change / prev if prev else None
    hi52, lo52 = q.get("high_52w"), q.get("low_52w")
    hilo_src = "IB 行情"
    if (not hi52 or not lo52) and bars:
        highs = [b.get("high") for b in bars if b.get("high")]
        lows = [b.get("low") for b in bars if b.get("low")]
        if highs and lows:
            hi52 = hi52 or max(highs)
            lo52 = lo52 or min(lows)
            hilo_src = "按近一年日 K 算"
    vol = q.get("volume")
    avg_vol = q.get("avg_volume_90d")
    return {
        "status": status,
        "status_zh": status_zh,
        "stale": (not connected) or bool(price_note and "持仓" not in price_note),
        "last": last,
        "last_ts": int(q.get("last_ts") or 0) if has_price else None,
        "price_note": price_note,
        "change": change,
        "change_pct": change_pct,
        "prev_close": prev,
        "bid": q.get("bid") if has_price else None,
        "ask": q.get("ask") if has_price else None,
        "open": q.get("open") if has_price else None,
        "high": q.get("high") if has_price else None,
        "low": q.get("low") if has_price else None,
        # 实测（2026-10-04 峰哥账户）：行情 tick 的成交量已经是「股」，不用再 ×100；
        # 历史日 / 周 / 月 K 的成交量仍按 100 股一手换算（见 chart_math）。分钟线不再乘。
        "volume": vol if vol is not None and has_price else None,
        "avg_volume_90d": avg_vol if avg_vol is not None and has_price else None,
        "high_52w": hi52,
        "low_52w": lo52,
        "hilo_source": hilo_src if (hi52 and lo52) else "",
        "updated_at": state.get("quote_at") or "",
        "error": state.get("stream_error") or "",
        "source_zh": "IB 账户现有的行情权限，不另订付费数据",
        "ext_last": None if ext is None else ext.get("last"),
        "ext_session": "" if ext is None else (ext.get("session") or ""),
        "ext_session_zh": "夜盘" if ext is None else (ext.get("session_zh") or "夜盘"),
        "ext_time": "" if ext is None else (ext.get("time") or ""),
        "ext_date": "" if ext is None else str(ext.get("session_date") or "")[:10],
        # 圆心是昨收。详情流没有 IV 时，用引擎已经订着的行情（generic tick 106）。
        "expected_range": _expected_range(q if has_price else {}, main_quote if connected else None, last),
    }


def _merge_unified_quote(
    quote: dict[str, Any],
    engine: Any,
    sym: str,
    connected: bool,
) -> dict[str, Any] | None:
    """将全局统一报价（含逐笔 _on_tape、夜盘流与 _session_marks）合入个股详情报价，消除右栏与图表双轨分裂。"""
    if not connected or not callable(fn := getattr(engine, "unified_display_quote", None)):
        return None
    try:
        uq = fn(sym)
    except Exception:
        return None
    if not isinstance(uq, dict):
        return None
    u_last, u_label, u_src, u_day = _num(uq.get("last")), str(uq.get("label") or ""), str(uq.get("price_source") or ""), str(uq.get("price_date") or "")[:10]
    u_ts, q_ts = int(uq.get("last_ts") or 0), int(quote.get("last_ts") or 0)
    has_clock = getattr(engine, "clock", None) is not None
    sess_now = session_status(_engine_now_et(engine)) if has_clock else {}
    is_mkt_closed = bool(sess_now.get("closed")) if has_clock else False
    if u_src == "none" and q_ts > 0:
        done_rth = str(sess_now.get("completed_rth_date") or "")
        if done_rth and equity_trade_date(datetime.fromtimestamp(q_ts, tz=timezone.utc)).isoformat() < done_rth:
            quote.update({"last": None, "last_ts": None, "change": None, "change_pct": None, "stale": True, "price_source": "none", "status": "none", "status_zh": "无"})
            return uq
    live_session = (
        u_label in ("盘前", "盘中", "盘后", "夜盘")
        and u_src not in {"stale_cache", "stale_quote", "none"}
        and not bool(uq.get("stale"))
    )
    bar_beats_stale_rth = False
    if u_src in {"bar_close", "ib_close"} and u_last is not None and u_last > 0 and len(u_day) == 10:
        close_dt = None if q_ts <= 0 else rth_close_dt(u_day)
        bar_beats_stale_rth = is_mkt_closed or (q_ts <= 0) or (close_dt is not None and datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET) < close_dt)
    can_override = (
        u_last is not None and u_last > 0
        and ((live_session and (u_ts >= q_ts or q_ts <= 0)) or bar_beats_stale_rth or (is_mkt_closed and u_src in {"session", "verified_last"} and not bool(uq.get("stale"))) or quote.get("last") is None or bool(quote.get("price_note")))
    )
    u_prior = bool(uq.get("prior_close"))
    prior_override = u_prior or (u_src in {"stale_cache", "stale_quote"} and (q_ts <= 0 or bool(quote.get("price_note"))))
    if can_override:
        quote["last"] = u_last
        if u_ts > 0 and u_ts > q_ts:
            quote["last_ts"] = u_ts
        elif (bar_beats_stale_rth or prior_override) and u_ts <= 0:
            quote.pop("last_ts", None)
        if u_src:
            quote["price_source"] = u_src
        if u_day:
            quote["price_date"] = u_day
        if live_session or bar_beats_stale_rth or prior_override or is_mkt_closed:
            is_u_stale = bool(uq.get("stale", False))
            quote["price_note"], quote["stale"] = "", is_u_stale
            quote["status"], quote["status_zh"] = ("offline", "离线缓存") if is_u_stale else (("close", u_label or "收盘") if u_prior else (("delayed", "延时") if uq.get("delayed") else (("frozen", "已休市") if (uq.get("frozen") or is_mkt_closed) else ("live", "实时"))))
        quote["prior_close"] = u_prior
    u_prev = _num(uq.get("prev"))
    if u_prev is not None and u_prev > 0 and (live_session or bar_beats_stale_rth or (can_override and (prior_override or is_mkt_closed)) or not _num(quote.get("prev_close"))):
        quote["prev_close"] = u_prev
    cur_last, cur_prev = _num(quote.get("last")), _num(quote.get("prev_close"))
    if can_override and uq.get("chg") is None and (u_prior or u_src in {"stale_cache", "stale_quote", "none"}):
        quote["change"], quote["change_pct"] = None, None
    elif cur_last is not None and cur_prev and cur_prev > 0:
        quote["change"], quote["change_pct"] = cur_last - cur_prev, (cur_last - cur_prev) / cur_prev
    if cur_prev and cur_prev > 0 and isinstance((exp := quote.get("expected_range")), dict) and _num(exp.get("iv")):
        quote["expected_range"] = range_view(cur_prev, exp.get("iv"), cur_last)
    for src_k, dst_k in (("bid", "bid"), ("ask", "ask"), ("open", "open")):
        val = _num(uq.get(src_k))
        if val is not None and val > 0 and (live_session or quote.get(dst_k) is None):
            quote[dst_k] = val
    for src_k, dst_k, cmp_fn in (("high", "high", max), ("low", "low", min), ("vol", "volume", max)):
        u_val = _num(uq.get(src_k))
        if u_val is not None and u_val > 0:
            cur_val = _num(quote.get(dst_k))
            quote[dst_k] = u_val if (cur_val is None or (cmp_fn is min and cur_val <= 0)) else cmp_fn(cur_val, u_val)
    same_price_or_updated = can_override or (
        u_src not in {"bar_close", "ib_close"}
        and cur_last is not None
        and u_last is not None
        and abs(cur_last - u_last) < 1e-9
    )
    if same_price_or_updated:
        if uq.get("quote_ts"):
            quote["quote_ts"] = uq.get("quote_ts")
        if u_label:
            quote["display_label"] = u_label
    elif not can_override and q_ts > 0:
        if u_src in {"bar_close", "ib_close"} and (q_lbl := str(session_status(datetime.fromtimestamp(q_ts, tz=timezone.utc)).get("label") or "")):
            quote["display_label"] = q_lbl
        quote.setdefault("price_source", "session")
        quote.setdefault("price_date", datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET).date().isoformat())

    s_kind = str(sess_now.get("kind") or "")
    ext_cand = (("overnight", "夜盘", _num(uq.get("night"))) if (s_kind == "overnight" and _num(uq.get("night"))) else (("post", "盘后", _num(uq.get("post"))) if _num(uq.get("post")) else (("overnight", "夜盘", _num(uq.get("night"))) if _num(uq.get("night")) else (("pre", "盘前", _num(uq.get("pre"))) if (_num(uq.get("pre")) and not is_mkt_closed and s_kind == "pre") else None))))
    if ext_cand and ext_cand[2] and ext_cand[2] > 0:
        c_sess, c_zh, c_px = ext_cand
        rank, cur_ext_sess, cur_ext_date = {"": 0, "overnight": 1, "pre": 2, "post": 3}, str(quote.get("ext_session") or ""), str(quote.get("ext_date") or "")[:10]
        newer_day, same_day = bool(u_day and (not cur_ext_date or u_day > cur_ext_date)), (not u_day) or (not cur_ext_date) or (u_day == cur_ext_date)
        if quote.get("ext_last") is None or newer_day or (same_day and (rank.get(c_sess, 0) > rank.get(cur_ext_sess, 0) or (c_sess == cur_ext_sess and abs(float(quote.get("ext_last") or 0.0) - float(c_px)) > 1e-6))):
            q_dt = datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET) if q_ts > 0 else None
            next_t = q_dt.strftime("%H:%M") if (q_dt and session_status(q_dt).get("kind") == c_sess) else (str(quote.get("ext_time") or "") if (c_sess == cur_ext_sess and not newer_day) else "")
            quote.update({"ext_last": float(c_px), "ext_session": c_sess, "ext_session_zh": c_zh, "ext_time": next_t, **({"ext_date": u_day} if u_day else {})})
    return uq


def _expected_range(quote: dict[str, Any], main_quote: Any, last: Any) -> dict[str, Any]:
    iv = quote.get("implied_vol")
    if iv is None and main_quote is not None:
        iv = getattr(main_quote, "implied_vol", None)
    anchor = quote.get("close")
    if not anchor and main_quote is not None:
        anchor = getattr(main_quote, "close", None)
    return range_view(anchor, iv, last)


def _subscription_hint(error: str) -> str:
    low = (error or "").lower()
    if any(token in low for token in ("permission", "subscription", "162", "354", "10089", "10090", "未订阅", "权限")):
        return "常见原因是账户现有行情权限不含这一段历史数据。面板不会改用其他数据源。"
    return ""


def _fail_message(label: str, error: str) -> str:
    hint = _subscription_hint(error)
    text = f"{label}取不到：{error}。"
    return f"{text}{hint}" if hint else text


def _chart_block(
    state: dict[str, Any],
    connected: bool,
    view: str = "day",
    use_rth: int = 1,
    full: bool = False,
) -> dict[str, Any]:
    spec = spec_for(view)
    rth = spec.rth(use_rth)
    label = spec.label
    daily = state.get("bars") or []
    quote = state.get("quote") or {}
    fallback_prev = _num(quote.get("close")) if connected else None
    prev_map = daily_close_map(daily)
    common = {
        "view": spec.id,
        "style": spec.style,
        "label": label,
        "group": spec.group,
        "bar_size": spec.bar_size,
        "duration": spec.duration,
        "use_rth": rth,
        "views": views_public(),
        "overlays": list(OVERLAYS),
        "subs": list(SUBS),
        "note": spec.note,
        "overnight_note": "",
    }
    extended = rth == 0 and not spec.volume_lot
    ovn_note = ""
    if spec.id == "day":
        raw = daily
        series = prepare_series(
            raw,
            spec,
            prev_map=prev_map,
            fallback_prev=fallback_prev,
            limit=MAX_BARS_OUT if full else None,
        )
        fetched = state.get("bars_fetched_at") or ""
        fresh = bool(state.get("bars_fresh"))
        loading = bool(state.get("bars_loading"))
        error = state.get("bars_error") or ""
        wait = int(state.get("bars_wait_sec") or 0)
        disconnected_empty = "未连接 IB Gateway，也没有缓存的日 K。开盘连上后打开本页会自动取。"
    else:
        served = state.get("chart_view") or ""
        served_rth = state.get("chart_use_rth")
        served_rth = 1 if served_rth is None else int(served_rth)
        if served != spec.id or served_rth != rth:
            raw = []
            series = []
            fetched = ""
            fresh = False
            loading = True
            error = ""
            wait = int(state.get("chart_wait_sec") or 0)
        else:
            raw = list(state.get("chart_bars") or [])
            if extended:
                windows = parse_trading_hours(
                    str(state.get("overnight_trading_hours") or ""),
                    str(state.get("overnight_time_zone") or ""),
                )
                raw = merge_session_bars(raw, state.get("chart_overnight_bars") or [], windows)
                ovn_count = sum(1 for row in raw if row.get("session") == "overnight")
                ovn_note = overnight_note(
                    loading=bool(state.get("chart_overnight_loading")),
                    error=str(state.get("chart_overnight_error") or ""),
                    overnight_count=ovn_count,
                )
            series = prepare_series(raw, spec, prev_map=prev_map, fallback_prev=fallback_prev)
            fetched = state.get("chart_fetched_at") or ""
            fresh = bool(state.get("chart_fresh"))
            loading = bool(state.get("chart_loading"))
            error = state.get("chart_error") or ""
            wait = int(state.get("chart_wait_sec") or 0)
        disconnected_empty = f"未连接 IB Gateway，也没有缓存的{label}。开盘连上后打开本页会自动取。"
    if series:
        status = "ok"
        if error and not fresh:
            message = _fail_message(label, error) + " 下面仍是上次缓存。"
        elif fresh:
            message = ""
        elif not connected:
            message = f"未连接 IB Gateway，显示上次缓存的{label}"
        elif loading:
            message = f"正在向 IB 更新{label}，先显示缓存"
        else:
            message = f"缓存的{label}，稍后自动更新"
    elif not connected:
        status, message = "none", disconnected_empty
    elif error:
        status, message = "error", _fail_message(label, error)
    else:
        status = "loading"
        if wait:
            message = f"为遵守 IB 历史数据频率限制，约 {wait} 秒后再取{label}"
        elif loading:
            message = f"正在向 IB 取{label}…"
        else:
            message = f"正在向 IB 取{label}…"
    common["overnight_note"] = ovn_note
    if extended:
        rth_zh = "盘前、盘中、盘后（SMART，useRTH=0）和夜盘（OVERNIGHT，useRTH=0）"
    else:
        rth_zh = "常规交易时段"
    lot_zh = (
        f"{label}成交量按 IB 的 100 股一手换算成股数"
        if spec.volume_lot
        else f"{label}成交量按 IB 返回的股数显示（分钟线不再 ×100）"
    )
    size_zh = "由月 K 合并" if spec.rollup else bar_size_zh(spec.bar_size)
    if spec.id == "day" and series:
        range_zh = f"日 K · 近 1 年（{len(series)} 个交易日）" if full else f"日 K · 近半年（{len(series)} 个交易日）"
    elif series:
        range_zh = f"{label} · {size_zh} · {spec.duration_zh}（{len(series)} 根）"
    else:
        range_zh = f"{label} · {size_zh} · {spec.duration_zh}"
    return {
        **common,
        "status": status,
        "message": message,
        "bars": series,
        "days": len(series),
        "prev_close": prev_close_line(series),
        "range_zh": range_zh,
        "fetched_at": fetched,
        "error": error,
        "source_zh": (
            f"IB reqHistoricalData（TRADES，{spec.duration} / {spec.bar_size}，{rth_zh}）。"
            + (
                "季 K 按自然季合并这些月 K。没有月 K 时不补 K 线。"
                if spec.rollup == "quarter"
                else (
                    "年 K 按自然年合并这些月 K。没有月 K 时不补 K 线。"
                    if spec.rollup == "year"
                    else ""
                )
            )
            + "MA / EMA / BOLL / MACD / KDJ / RSI 按这些 K 线自算。"
            + (
                "分时均价只累计盘中 09:30–16:00。"
                if spec.style == "line" and extended
                else ("分时均价按这些 K 线自算。" if spec.style == "line" else "")
            )
        ),
        "volume_note": f"{lot_zh}。IB 历史数据过滤了大宗等成交，会比其他网站略低",
    }


def _stk_fills_for_symbol(
    snap: dict[str, Any],
    sym: str,
    *,
    today_only: bool = False,
) -> list[dict[str, Any]]:
    """提取指定标的的正股（STK）成交，按 exec_id 家族保留最高更正序号，严格过滤期权。"""
    raw_fills = snap.get("fills") or []
    default_day = str(snap.get("fills_default_day") or "")
    by_family: dict[str, tuple[int, dict[str, Any]]] = {}

    def _consider(item: dict[str, Any]) -> None:
        if not isinstance(item, dict) or not same_symbol(item.get("symbol"), sym):
            return
        sec = str(item.get("sec_type") or "STK").strip().upper()
        if sec != "STK" or item.get("expiry") or item.get("right") or (float(item.get("strike") or 0) > 0):
            return
        exec_id = str(item.get("exec_id") or "").strip()
        if not exec_id:
            exec_id = f"anon|{item.get('time') or ''}|{item.get('side') or ''}|{item.get('price') or 0}|{item.get('qty') or 0}"
        family, seq = split_exec_id(exec_id)
        prev = by_family.get(family)
        if prev is not None and prev[0] > seq:
            return
        date_et = str(item.get("date_et") or "")
        hm_et = str(item.get("hm_et") or "")
        hms_et = str(item.get("hms_et") or "")
        us_session = str(item.get("us_session") or "")
        if not date_et or not hm_et or not us_session:
            moment = moment_of(str(item.get("time") or item.get("time_sort") or ""), "")
            if moment is not None:
                m_et = (moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment).astimezone(ET)
                date_et = date_et or m_et.strftime("%Y-%m-%d")
                hm_et = hm_et or m_et.strftime("%H:%M")
                hms_et = hms_et or m_et.strftime("%H:%M:%S")
                us_session = us_session or trading_day(moment).isoformat()
        if today_only and default_day and us_session and us_session != default_day:
            return
        row = {
            "exec_id": exec_id,
            "ib_order_id": int(item.get("ib_order_id") or 0),
            "perm_id": int(item.get("perm_id") or 0),
            "symbol": sym,
            "sec_type": "STK",
            "side": str(item.get("side") or "").upper(),
            "qty": float(item.get("qty") or 0),
            "price": float(item.get("price") or 0),
            "time": str(item.get("time") or item.get("time_sort") or ""),
            "date_et": date_et,
            "hm_et": hm_et,
            "hms_et": hms_et,
            "us_session": us_session,
        }
        by_family[family] = (seq, row)

    if raw_fills:
        for f in raw_fills:
            _consider(f)
    else:
        for e in snap.get("executions_today") or []:
            _consider(e)

    out = [pair[1] for pair in by_family.values() if pair[1]["qty"] > 0 and pair[1]["price"] > 0]
    out.sort(key=lambda r: (r["date_et"], r["hms_et"], r["time"], r["exec_id"]))
    return out


def _holdings_block(snap: dict[str, Any], sym: str, *, include_all_fills: bool = True) -> dict[str, Any]:
    positions = [p for p in snap.get("positions") or [] if same_symbol(p.get("symbol"), sym)]
    stocks = [p for p in positions if (p.get("sec_type") or "STK") != "OPT"]
    options = [p for p in positions if (p.get("sec_type") or "") == "OPT"]
    orders = [o for o in snap.get("open_orders") or [] if same_symbol(o.get("symbol"), sym)]
    execs = [e for e in snap.get("executions_today") or [] if same_symbol(e.get("symbol"), sym)]
    fills = _stk_fills_for_symbol(snap, sym, today_only=not include_all_fills)
    drafts = [d for d in snap.get("drafts") or [] if same_symbol(d.get("symbol"), sym)]
    return {
        "stocks": stocks,
        "options": options,
        "orders": orders,
        "executions": execs,
        "fills": fills,
        "fills_complete": bool(include_all_fills),
        "drafts": drafts,
        "held": bool(stocks or options),
        "note": "图表支持查看持仓线、买卖成交与经二次确认的改撤单；草稿审批仍在「草稿」页。",
    }


def _company_block(
    sym: str,
    pick: dict[str, Any] | None,
    names_entry: Any,
    contract: dict[str, Any],
    profile: dict[str, Any] | None,
) -> dict[str, Any]:
    pick = pick or {}
    profile = profile or {}
    name_zh = pick.get("name_zh") or getattr(names_entry, "zh", "") or ""
    name_en = _strip_zh_suffix(pick.get("name") or "", pick.get("name_zh") or "")
    name_en = name_en or getattr(names_entry, "en", "") or contract.get("long_name") or profile.get("sec_name") or ""
    hq_zh = pick.get("headquarters_zh") or profile.get("headquarters_zh") or ""
    hq_en = pick.get("headquarters") or profile.get("headquarters") or ""
    full = profile.get("business_address") or ""
    cik = str(profile.get("cik") or "")
    sec_href = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}" if cik else ""
    ib_industry = " / ".join(x for x in (contract.get("industry"), contract.get("category"), contract.get("subcategory")) if x)
    source = profile.get("description_source")
    source_label = _description_source_label(source)
    source_href = _http_href(source.get("url") if isinstance(source, dict) else "")

    def row(*args: Any, **kwargs: Any) -> dict[str, Any]:
        kwargs.setdefault("missing", DASH)
        return _row(*args, **kwargs)

    rows = [
        row("中文名", name_zh),
        row("英文名", name_en),
        row("总部（中文）", hq_zh, tag=TRANSLATED_TAG),
        row("总部（英文）", hq_en),
        row("总部完整地址（SEC 登记，英文）", full),
        row("CEO（中文）", pick.get("ceo_zh") or profile.get("ceo_zh"), tag=TRANSLATED_TAG),
        row("CEO（英文）", pick.get("ceo") or profile.get("ceo")),
        row("板块 / 行业", pick.get("industry") or pick.get("sector")),
        row("IB 行业分类（英文）", ib_industry),
        row("主交易所", contract.get("primary_exchange")),
        row("SEC 行业代码", " ".join(x for x in (str(profile.get("sic") or ""), profile.get("sic_description") or "") if x)),
        row("财年结束", _fy_end_zh(str(profile.get("fiscal_year_end") or ""))),
        row("注册地", profile.get("state_of_incorporation")),
        row("SEC 档案", f"CIK {cik}" if cik else "", href=sec_href, kind="link"),
        row("公司介绍", _description_body(profile.get("description"), source), kind="long"),
        row("介绍来源", source_label, href=source_href, kind="link"),
    ]
    sources = []
    if pick:
        sources.append("选股名单 config/stock_picks.json（总部、CEO、行业）")
    if getattr(names_entry, "zh", "") or getattr(names_entry, "en", ""):
        sources.append("中文名对照 config/company_names_zh.yaml")
    if contract:
        sources.append("IB reqContractDetails（英文长名、行业分类、主交易所）")
    if profile:
        sources.append(f"SEC EDGAR（{profile.get('fetched_at') or '日期不详'} 取）")
    return {
        "rows": rows,
        "sources": sources,
        "translated_note": "标「译文」的中文是翻译的，以英文原文为准。",
    }


def _picks_block(pick: dict[str, Any] | None, picks: dict[str, Any]) -> dict[str, Any]:
    if not pick:
        return {
            "in_picks": False,
            "message": "不在当前选股名单里。" if picks.get("ok") else f"选股名单读不了：{picks.get('error') or '未知原因'}",
            "rows": [],
            "sources": [],
            "data_as_of": picks.get("data_as_of") or "",
        }
    score = pick.get("score_text") or ""
    if score == "—":
        score = ""
    rows = [
        _row("板块", pick.get("bucket")),
        _row("名单排名", pick.get("rank")),
        _row("流动性评分", score, note=pick.get("score_warn") or "", kind="score"),
        _row("日均成交额", pick.get("adv_usd") if pick.get("adv_usd") != "—" else ""),
        _row("日均成交股数", pick.get("avg_volume") if pick.get("avg_volume") != "—" else ""),
        _row("买卖点差", pick.get("spread_pct") if pick.get("spread_pct") != "—" else ""),
        _row("点差来源", pick.get("spread_source")),
        _row("总部", pick.get("headquarters_label") or pick.get("headquarters")),
        _row("入选理由", pick.get("reason"), kind="long"),
    ]
    return {
        "in_picks": True,
        "message": "",
        "rows": rows,
        "score_css": pick.get("score_css") or "",
        "sources": list(pick.get("sources") or []),
        "data_as_of": picks.get("data_as_of") or "",
    }


def build_stock_detail(
    engine: Any,
    raw_symbol: Any,
    chart: str = "day",
    use_rth: int = 1,
    full: bool = False,
    *,
    readonly_cache: bool = False,
) -> dict[str, Any]:
    sym = normalize_symbol(raw_symbol)
    view = spec_for(chart).id
    rth = 0 if int(use_rth) == 0 else 1
    if sym is None:
        return {"ok": False, "error": "代码不对"}
    cfg = engine.cfg
    snap = engine.snapshot()
    connected = bool(snap.get("status", {}).get("connected"))
    holdings = _holdings_block(snap, sym, include_all_fills=True)
    con_id = 0
    for p in holdings["stocks"]:
        if p.get("con_id"):
            con_id = int(p["con_id"])
            break
    if con_id == 0:
        watchlist_fn = getattr(engine, "watchlist_public", None)
        if callable(watchlist_fn):
            try:
                wl = watchlist_fn() or {}
                items = wl.get("items") if isinstance(wl, dict) else []
                matched_ids = {
                    int(item.get("con_id") or 0)
                    for item in (items or [])
                    if isinstance(item, dict)
                    and same_symbol(item.get("symbol"), sym)
                    and str(item.get("sec_type") or "STK").strip().upper() == "STK"
                    and int(item.get("con_id") or 0) > 0
                }
                if len(matched_ids) == 1:
                    con_id = next(iter(matched_ids))
            except Exception:
                pass
    broker = engine.broker
    try:
        if not readonly_cache:
            broker.detail_want(sym, con_id, chart=view, use_rth=rth)
        state = broker.detail_state(sym)
    except AttributeError:
        state = empty_detail_state(sym)
    except Exception:
        log.exception("取详情数据出错")
        state = empty_detail_state(sym)
    main_quote = None
    if connected:
        try:
            main_quote = next((q for q in broker.quotes() if same_symbol(q.symbol, sym)), None)
        except Exception:
            main_quote = None
    picks = load_stock_picks(cfg.stock_picks_path)
    pick = _find_pick(picks, sym)
    names = cached_company_names(getattr(cfg, "company_names_path", None))
    entry = lookup_company(sym, names)
    profile = load_company_profiles(profiles_path(cfg.stock_picks_path)).get(sym)
    contract = state.get("contract") or {}
    bars = state.get("bars") or []
    name_zh = (pick or {}).get("name_zh") or entry.zh or ""
    name_en = _strip_zh_suffix((pick or {}).get("name") or "", (pick or {}).get("name_zh") or "") or entry.en or contract.get("long_name") or ""
    held = holdings["held"]
    tags = []
    if pick:
        tags.append(f"选股 · {pick.get('bucket') or '未分组'}")
    else:
        tags.append("不在选股名单")
    if held:
        tags.append("持有")
    if holdings["orders"]:
        tags.append(f"挂单 {len(holdings['orders'])}")
    now = datetime.now(timezone.utc)
    chart = _chart_block(state, connected, view, rth, full=full)
    quote = _quote_block(state, connected, holdings["stocks"], main_quote, bars, _quote_ext_from_chart(chart, state))
    _merge_unified_quote(quote, engine, sym, connected)
    chart["live_price"] = None if quote.get("price_note") else _num(quote.get("last"))
    # 今日 ±1σ 只叠在分时上。其他周期不带这组价格，避免把日 K 的纵轴撑开。
    chart["bands"] = chart_bands(quote.get("expected_range")) if view == "intraday" else None

    from ibkr_engine.list_metrics import build_metrics, quote_facts_map, quote_lasts

    raw_quotes = []
    if connected:
        try:
            raw_quotes = list(broker.quotes() or [])
        except Exception:
            raw_quotes = []
    now_et = _engine_now_et(engine)
    lasts_map = quote_lasts(raw_quotes)
    qfacts_map = quote_facts_map(raw_quotes, now_et=now_et)
    live_px = _num(quote.get("last"))
    if live_px and live_px > 0:
        lasts_map[sym] = live_px
    metrics_payload = build_metrics(picks, cfg.data_dir, lasts=lasts_map, quote_facts=qfacts_map, moment=now, refresh=False, extra_symbols=[sym])
    metrics_map = {str(r.get("symbol") or ""): r for r in (metrics_payload.get("rows") or []) if r.get("symbol")}
    quotes_map: dict[str, dict[str, Any]] = {}
    for q_obj in raw_quotes:
        q_sym = normalize_symbol(getattr(q_obj, "symbol", None))
        if q_sym:
            q_last = _num(getattr(q_obj, "last", None))
            q_prev = _num(getattr(q_obj, "close", None))
            q_pct = ((q_last - q_prev) / q_prev * 100.0) if (q_last and q_prev and q_prev > 0) else None
            quotes_map[q_sym] = {"last": q_last, "pct": q_pct}
    if live_px and live_px > 0:
        cp_ratio = _num(quote.get("change_pct"))
        quotes_map[sym] = {
            "last": live_px,
            "pct": (cp_ratio * 100.0) if cp_ratio is not None else (quotes_map.get(sym) or {}).get("pct"),
        }

    from ibkr_engine.tech_analysis import extract_clean_rth_quote_ts, resolve_bars_at

    dossier = load_stock_dossiers(dossiers_path(cfg.stock_picks_path)).get(sym)
    daily_bars = state.get("bars") if isinstance(state.get("bars"), list) and state.get("bars") else []
    bars_at = resolve_bars_at(state)
    if not daily_bars:
        from ibkr_engine.ib.detail_feed import cache_dir_for
        from ibkr_engine.list_metrics import _read_disk

        disk_cached = _read_disk(cache_dir_for(cfg.data_dir), sym)
        daily_bars = disk_cached.get("completed_bars") or disk_cached.get("bars") or []
        bars_at = resolve_bars_at(disk_cached)
    ta_chart_bars = chart.get("bars")
    if view in _MIN_VIEW_STEP and isinstance(ta_chart_bars, list) and ta_chart_bars and live_px and live_px > 0:
        if extract_clean_rth_quote_ts(now_et=now_et, quote_block=quote) is not None:
            live_min = live_chart_bar(ta_chart_bars, live_px, now_et, view=view, use_rth=rth)
            if live_min is not None:
                row_min = {k: v for k, v in live_min.items() if k != "append"}
                ta_chart_bars = list(ta_chart_bars)
                if live_min.get("append"):
                    ta_chart_bars.append(row_min)
                else:
                    ta_chart_bars[-1] = row_min
    analysis = build_stock_analysis(
        symbol=sym, today_et=now_et.date(), dossier=dossier, metric_row=metrics_map.get(sym),
        live_price=live_px, daily_bars=daily_bars, pick=pick, picks=picks,
        metrics_map=metrics_map, quotes_map=quotes_map, quote_block=quote,
        now_et=now_et, bars_at=bars_at, chart_view=view, chart_bars=ta_chart_bars,
    )

    return {
        "ok": True,
        "symbol": sym,
        "title": f"{sym} 详情",
        "generated_at": now.isoformat(),
        "generated_at_et": now.astimezone(ET).strftime("%Y-%m-%d %H:%M"),
        "connected": connected,
        "connection_zh": "已连接 IB Gateway"
        if connected
        else "未连接 IB Gateway（周末或 Gateway 断开）：行情、持仓暂无；日 K 显示上次缓存（如有）",
        "readonly_zh": "只读页面：不能下单、改单、撤单",
        "header": {
            "symbol": sym,
            "name_zh": name_zh,
            "name_en": name_en,
            "tags": tags,
            "in_picks": bool(pick),
            "held": held,
        },
        "quote": quote,
        "chart": chart,
        "holdings": holdings,
        "company": _company_block(sym, pick, entry, contract, profile),
        "picks": _picks_block(pick, picks),
        "analysis": analysis,
    }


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
        # 日切停盘窗(20:00-21:00)与早收盘后一律禁补柱；周末/假日仅在夹具显式自带同日分钟线时允许盘中时段更新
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
    if int(use_rth) == 1 and not ("09:30" <= now_hm < "16:00"):
        return None
    # 严防单日分时跨交易日串柱：仅当末根归属同一交易日（或五日连续图 / 周末同日测试夹具）才允许合入
    same_session = (
        bar_sdate == trade_day
        or (view == "d5" and kind == "overnight")
        or (sess.get("closed") and today in (bar_date, bar_sdate))
    )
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
        "session": kind,
        "session_zh": str(sess.get("label") or ""),
        "session_date": trade_day,
        "append": True,
    }
    return _with_chg(bar, px)


def build_stock_push(
    engine: Any,
    raw_symbol: Any,
    chart: str = "day",
    use_rth: int = 1,
    full: bool = False,
) -> dict[str, Any] | None:
    """给 SSE event: stock 用的一小包。不含公司概况和选股。不发单。

    分时会把末根收盘改成当前成交价，页面不用等历史 K 线的 60 秒缓存。
    日 / 周 / 月只带行情，不改 K 线。
    """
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
        if same_symbol(p.get("symbol"), sym) and (p.get("sec_type") or "STK") != "OPT"
    ]
    main_quote = None
    if connected:
        try:
            main_quote = next((q for q in broker.quotes() if same_symbol(getattr(q, "symbol", None), sym)), None)
        except Exception:
            main_quote = None
    chart_block = _chart_block(state, connected, view, rth, full=full)
    quote = _quote_block(
        state,
        connected,
        stocks,
        main_quote,
        state.get("bars") or [],
        _quote_ext_from_chart(chart_block, state),
    )
    _merge_unified_quote(quote, engine, sym, connected)
    now_et = _engine_now_et(engine)
    sess = session_status(now_et)
    quote["session_kind"], quote["session_label"] = (kind := str(sess.get("kind") or "")), (sess_lbl := str(sess.get("label") or ""))
    quote["session_extended"] = bool(sess.get("extended") and not sess.get("closed"))
    bad_src = bool(quote.get("price_note") or quote.get("stale") or str(quote.get("price_source") or "") in {"stale_cache", "stale_quote", "none"})
    prior_close_src = str(quote.get("price_source") or "") in {"bar_close", "ib_close", "stale_cache", "stale_quote", "none"}
    unpaired_raw = bool((state.get("quote") or {}).get("_unpaired") and str(quote.get("price_source") or "") not in {"session", "verified_last"})
    trade_day, q_ts, q_day, q_lbl = str(sess.get("trade_date") or ""), int(quote.get("last_ts") or 0), str(quote.get("price_date") or "")[:10], str(quote.get("display_label") or quote.get("label") or "")
    q_sess = session_status(datetime.fromtimestamp(q_ts, tz=timezone.utc).astimezone(ET)) if q_ts > 0 else None
    same_sess = (not bad_src and not prior_close_src and not unpaired_raw) and ((str(q_sess.get("trade_date") or "") == trade_day and (str(q_sess.get("kind") or "") == kind or (view == "day" and str(q_sess.get("kind") or "") == "rth"))) if q_sess else ((not q_day or q_day == trade_day) and (not q_lbl or q_lbl == sess_lbl)))
    chart_block["live_price"] = _num(quote.get("last")) if same_sess else None
    if quote.get("quote_ts") is not None:
        chart_block["quote_ts"] = quote.get("quote_ts")
    if view == "intraday":
        chart_block["bands"] = chart_bands(quote.get("expected_range"))
    live_px = quote.get("last") if same_sess else None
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
    # 分钟级技术评估严格与 build_stock_detail 共享同一 RTH 新鲜实时价准入契约，阻断非新鲜/延迟报价合入 TA
    ta_chart_bars = chart_block.get("bars") if (live is None or view == "day" or push_rth_ts is not None) else raw_bars_before_live
    push_tech = build_stock_technical_bundle(symbol=sym, daily_bars=push_daily, bars_at=resolve_bars_at(state), now_et=now_et, live_price=_num(quote.get("last")), price_is_rth_live=push_rth_ts is not None, quote_ts=push_rth_ts, rvol=push_rvol, chart_view=view, chart_bars=ta_chart_bars, today_levels=push_tl) if (push_daily or chart_block.get("bars")) else None
    return {
        "symbol": sym, "chart_view": view, "use_rth": rth, "quote": quote,
        "holdings": _holdings_block(snap, sym, include_all_fills=False),
        "bars_rev": chart_block.get("fetched_at") or "", "chart_status": chart_block.get("status") or "",
        "live_bar": live, "chart": chart_block, "technical": push_tech,
    }
