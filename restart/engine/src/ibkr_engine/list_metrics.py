"""选股列表的长桥七列。

市净率、股息率、5 日涨幅、10 日涨幅、近半年、年初至今、所属行业。
只读已经落盘的日 K 和基本面缓存。没有的字段是 None，页面画「--」。

涨幅口径和演示页 mock.js 的 perf 一致：现价 ÷ 基准收盘 − 1。
5 日、10 日数交易日；近半年是 6 个自然月前最后一个交易日；
年初至今是去年最后一个交易日。基准日没到，就是 None。

现价优先用引擎里已经有的报价。没有报价时用日 K 最后一根收盘，
并且这根不计入基准。

日 K 的最后一根必须落在计价日，或计价日的上一个交易日。
更早的缓存整组涨幅都是 None，页面画「--」，不用旧收盘冒充近端涨幅。

市净率、股息率来自 Finnhub ``GET /stock/metric?metric=all`` 的本地缓存。
官方样例没有列出具体键。这里读 ``pbQuarterly``（没有则 ``pbAnnual``）
和 ``currentDividendYieldTTM``（没有则 ``dividendYieldIndicatedAnnual``）。
股息率按百分数存：2.60 表示 2.60%。板块指标样例里同一字段的中位数是 2.09。
密钥只走新闻模块已有的环境变量 / 钥匙串，不写进仓库，也不写进缓存。
"""

from __future__ import annotations

import json
import threading
import time
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from ibkr_engine import features
from ibkr_engine.atomic_json import atomic_write_json

from ibkr_engine.bar_freshness import bars_cover_returns
from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.news.fetch import finnhub_key, redact
from ibkr_engine.picks_volatility import (
    compute_cross_sectional_rs,
    compute_symbol_volatility,
    load_screening_config,
    resolve_adr_usd_cap,
)
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine.tech_analysis import (
    build_stock_technical_bundle,
    clear_tech_analysis_cache,
    extract_clean_rth_quote_ts,
)
from ibkr_engine.us_session import last_us_equity_session

MISSING = "--"
FUNDAMENTALS_FILE = "fundamentals_cache.json"
METRIC_URL = "https://finnhub.io/api/v1/stock/metric"
PROFILE_URL = "https://finnhub.io/api/v1/stock/profile2"
CACHE_MAX_AGE_SEC = 20 * 60 * 60
REQUEST_GAP_SEC = 1.05
PB_KEYS = ("pbQuarterly", "pbAnnual")
DY_KEYS = ("currentDividendYieldTTM", "dividendYieldIndicatedAnnual")

# 演示页列键和列宽。新面板按这个画；现有选股表用同一套键。
COLUMNS: tuple[dict[str, Any], ...] = (
    {"key": "pb", "label": "市净率", "width": 100},
    {"key": "dy", "label": "股息率", "width": 180},
    {"key": "r5", "label": "5 日涨幅", "width": 100},
    {"key": "r10", "label": "10 日涨幅", "width": 100},
    {"key": "r6m", "label": "近半年", "width": 100},
    {"key": "ytd", "label": "年初至今涨幅", "width": 120},
    {"key": "industry", "label": "所属行业", "width": 140},
)
RETURN_KEYS = ("r5", "r10", "r6m", "ytd")

_refresh_lock = threading.Lock()
_refreshing = False
_fundamentals_mem_cache: dict[str, tuple[int, int, dict[str, Any]]] = {}
_market_disk_mem_cache: dict[str, tuple[int, int, dict[str, Any]]] = {}


def clear_metrics_mem_cache() -> None:
    """人工触发手动扫描时清空基本面与日 K 内存缓存，确保立即读入最新磁盘数据。"""
    _fundamentals_mem_cache.clear()
    _market_disk_mem_cache.clear()
    clear_tech_analysis_cache()


def format_signed_pct(percent: float | None) -> str:
    """百分数点数。1.2 显示成 +1.20%，缺值是 --。和演示页 pctS 同一套符号。"""
    number = _finite(percent)
    if number is None:
        return MISSING
    rounded = round(number, 2)
    if rounded == 0:
        return "0.00%"
    sign = "+" if rounded > 0 else "-"
    return f"{sign}{abs(rounded):.2f}%"


def format_ratio(value: float | None) -> str:
    number = _finite(value)
    if number is None or number <= 0:
        return MISSING
    return f"{number:.2f}"


def format_yield_pct(percent: float | None) -> str:
    number = _finite(percent)
    if number is None or number < 0:
        return MISSING
    return f"{number:.2f}%"


def subtract_months(day: date, months: int) -> date:
    month = day.month - months
    year = day.year
    while month <= 0:
        month += 12
        year -= 1
    last = monthrange(year, month)[1]
    return date(year, month, min(day.day, last))


def period_returns(
    bars: list[dict[str, Any]] | None,
    *,
    last: float | None = None,
    as_of: date | None = None,
    daily_precomputed: list[dict[str, Any]] | None = None,
) -> dict[str, float | None]:
    """返回百分数点数。1.25 表示 +1.25%。不够天数的键是 None。"""
    empty = {key: None for key in RETURN_KEYS}
    daily = daily_precomputed if daily_precomputed is not None else _daily(bars)
    if not daily:
        return empty
    # 过期序列不算出一个看起来像近端涨幅的数。没传 as_of 时仍用最后一根当现价。
    if as_of is not None and not bars_cover_returns(daily, as_of):
        return empty
    price = _finite(last)
    if price is not None and price > 0 and as_of is not None:
        price_session = as_of
    else:
        price_session = _parse_day(daily[-1]["date"])
        price = _finite(daily[-1]["close"])
    if price is None or price <= 0 or price_session is None:
        return empty
    history = [row for row in daily if (_parse_day(row["date"]) or date.min) < price_session]
    out = dict(empty)
    out["r5"] = _trading_return(history, 5, price)
    out["r10"] = _trading_return(history, 10, price)
    out["r6m"] = _on_or_before(history, subtract_months(price_session, 6), price)
    out["ytd"] = _on_or_before(history, date(price_session.year, 1, 1) - timedelta(days=1), price)
    return out


# Finnhub /stock/metric。市值、股本、均量的单位是百万，这里换成股数或美元。
_EXTRA_METRIC_KEYS = {
    "pe": ("peTTM", "peBasicExclExtraTTM", "peNormalizedAnnual"),
    "eps": ("epsTTM", "epsBasicExclExtraItemsTTM"),
    "mcap_m": ("marketCapitalization",),
    "shares_m": ("shareOutstanding",),
    "high52": ("52WeekHigh",),
    "low52": ("52WeekLow",),
    "bps": ("bookValuePerShareQuarterly", "bookValuePerShareAnnual"),
    "avg_vol_m": ("10DayAverageTradingVolume",),
}


def parse_finnhub_extras(payload: Any) -> dict[str, float | None]:
    """市盈率、每股收益、市值、股本、52 周、每股净资产、10 日均量。没有的键是 None。"""
    empty = {
        "pe": None,
        "eps": None,
        "mcap": None,
        "shares": None,
        "high52": None,
        "low52": None,
        "bps": None,
        "avg_vol": None,
    }
    if not isinstance(payload, dict):
        return empty
    metric = payload.get("metric")
    if not isinstance(metric, dict):
        return empty
    pe = _first_number(metric, _EXTRA_METRIC_KEYS["pe"])
    if pe is not None and pe <= 0:
        pe = None
    eps = _first_number(metric, _EXTRA_METRIC_KEYS["eps"])
    high52 = _first_number(metric, _EXTRA_METRIC_KEYS["high52"])
    low52 = _first_number(metric, _EXTRA_METRIC_KEYS["low52"])
    bps = _first_number(metric, _EXTRA_METRIC_KEYS["bps"])
    mcap_m = _first_number(metric, _EXTRA_METRIC_KEYS["mcap_m"])
    shares_m = _first_number(metric, _EXTRA_METRIC_KEYS["shares_m"])
    avg_m = _first_number(metric, _EXTRA_METRIC_KEYS["avg_vol_m"])
    return {
        "pe": pe,
        "eps": eps,
        "mcap": None if mcap_m is None or mcap_m <= 0 else mcap_m * 1_000_000,
        "shares": None if shares_m is None or shares_m <= 0 else shares_m * 1_000_000,
        "high52": high52 if high52 and high52 > 0 else None,
        "low52": low52 if low52 and low52 > 0 else None,
        "bps": bps if bps and bps > 0 else None,
        "avg_vol": None if avg_m is None or avg_m <= 0 else avg_m * 1_000_000,
    }


def listing_currency(profile: Any) -> str | None:
    """USD、其他货币，或还看不出来。

    Finnhub 的 ``/stock/metric`` 会把台积电美股 TSM 配上台股 2330 的新台币数字。
    profile2 若给出 TWD、或代码是 2330.TW，就不要把那些绝对价格当成美元。
    """
    if not isinstance(profile, dict):
        return None
    ticker = str(profile.get("ticker") or profile.get("symbol") or "").strip().upper()
    currency = str(profile.get("currency") or "").strip().upper()
    if ticker.endswith(".TW") or ticker.endswith(".TWO") or "2330" in ticker.split("."):
        return "TWD"
    if currency in {"TWD", "NTD"}:
        return "TWD"
    if currency:
        return currency
    return None


def merge_profile_listing(extras: dict[str, float | None], profile: Any) -> dict[str, float | None]:
    """美元档案用它的市值和股本。台股档案整组绝对价格丢掉，比率留下。"""
    out = dict(extras)
    currency = listing_currency(profile)
    out["listing_currency"] = currency or ""
    if currency == "TWD":
        for key in ("high52", "low52", "eps", "bps", "mcap", "shares"):
            out[key] = None
        return out
    if currency != "USD" or not isinstance(profile, dict):
        return out
    mcap_m = _finite(profile.get("marketCapitalization"))
    shares_m = _finite(profile.get("shareOutstanding"))
    if mcap_m is not None and mcap_m > 0:
        out["mcap"] = mcap_m * 1_000_000
    if shares_m is not None and shares_m > 0:
        out["shares"] = shares_m * 1_000_000
    return out


def fundamentals_from_payload(payload: Any) -> dict[str, float | None]:
    """metric 里的绝对数字，再用 profile 纠正上市货币。"""
    extras = parse_finnhub_extras(payload)
    profile = payload.get("profile") if isinstance(payload, dict) else None
    return merge_profile_listing(extras, profile)


def range_matches_usd_price(high: float | None, low: float | None, price: float | None) -> bool:
    """52 周高低如果整段落在美元现价外面很远，就是另一套货币。"""
    px = _finite(price)
    if px is None or px <= 0:
        return True
    hi = _finite(high)
    lo = _finite(low)
    if hi is None and lo is None:
        return True
    if hi is not None and hi < px * 0.98:
        return False
    floor = px * 1.5
    if hi is not None and lo is not None and lo > floor and hi > floor:
        return False
    if hi is not None and hi > px * 8 and (lo is None or lo > px * 2):
        return False
    return True


def _bar_last_close(bars: list[dict[str, Any]] | None) -> float | None:
    for row in reversed(list(bars or [])):
        if not isinstance(row, dict):
            continue
        close = _finite(row.get("close"))
        if close is not None and close > 0:
            return close
    return None


def bar_52w(bars: list[dict[str, Any]] | None) -> tuple[float | None, float | None]:
    """日 K 高低。选股缓存里的日 K 来自美股合约，单位是美元。"""
    highs: list[float] = []
    lows: list[float] = []
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        hi = _finite(row.get("high"))
        lo = _finite(row.get("low"))
        close = _finite(row.get("close"))
        if (hi is None or hi <= 0) and close is not None and close > 0:
            hi = close
        if (lo is None or lo <= 0) and close is not None and close > 0:
            lo = close
        if hi is not None and hi > 0:
            highs.append(hi)
        if lo is not None and lo > 0:
            lows.append(lo)
    if not highs or not lows:
        return None, None
    return max(highs), min(lows)


def align_fundamentals_usd(
    fund: dict[str, Any] | None,
    usd_price: float | None,
    bars: list[dict[str, Any]] | None = None,
    *,
    precomputed_52w: tuple[float | None, float | None] | None = None,
) -> dict[str, Any]:
    """绝对价格必须和美股美元现价同一口径。对不上就丢掉，比率保留。

    52 周改用美元日 K。每股收益在原值被丢掉、且市盈率还在时，用美元现价 ÷ 市盈率。
    市值除以现价大过 800 亿股，当成把新台币市值配到了美元价格上。
    """
    out = dict(fund or {})
    price = _finite(usd_price)
    if price is not None and price <= 0:
        price = None
    if not range_matches_usd_price(out.get("high52"), out.get("low52"), price):
        for key in ("high52", "low52", "eps", "bps"):
            out[key] = None
        if out.get("listing_currency") != "USD":
            out["mcap"] = None
            out["shares"] = None
    mcap = _finite(out.get("mcap"))
    if price is not None and mcap is not None and mcap > 0 and mcap / price > 8e10:
        out["mcap"] = None
        out["shares"] = None
    hi, lo = precomputed_52w if precomputed_52w is not None else bar_52w(bars)
    if _finite(out.get("high52")) is None and hi is not None:
        out["high52"] = hi
    if _finite(out.get("low52")) is None and lo is not None:
        out["low52"] = lo
    pe = _finite(out.get("pe"))
    if _finite(out.get("eps")) is None and pe is not None and pe > 0 and price is not None:
        out["eps"] = price / pe
    return out


def parse_finnhub_metric(payload: Any) -> tuple[float | None, float | None]:
    """(市净率, 股息率百分数)。键不在、不是数、或超出合理范围时是 None。"""
    if not isinstance(payload, dict):
        return None, None
    metric = payload.get("metric")
    if not isinstance(metric, dict):
        return None, None
    pb = _first_number(metric, PB_KEYS)
    if pb is not None and pb <= 0:
        pb = None
    dy = _first_number(metric, DY_KEYS)
    if dy is not None and (dy < 0 or dy > 100):
        dy = None
    return pb, dy


def resolve_industry(row: dict[str, Any] | None, contract: dict[str, Any] | None) -> tuple[str, str]:
    """中文行业优先。没有时用合约详情里的 industry。返回 (文字, 来源)。"""
    row = row or {}
    text = str(row.get("industry") or row.get("sector") or "").strip()
    if text:
        return text, "stock_picks"
    if isinstance(contract, dict):
        ib = str(contract.get("industry") or "").strip()
        if ib:
            return ib, "ib_contract"
    return "", ""


def fundamentals_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / FUNDAMENTALS_FILE


def load_fundamentals(path: Path | str) -> dict[str, Any]:
    p = Path(path)
    key = str(p)
    try:
        st = p.stat()
    except OSError:
        return {"fetched_at": "", "symbols": {}}
    cached = _fundamentals_mem_cache.get(key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {"fetched_at": "", "symbols": {}}
    if not isinstance(raw, dict):
        return {"fetched_at": "", "symbols": {}}
    symbols = raw.get("symbols")
    if not isinstance(symbols, dict):
        symbols = {}
    parsed = {"fetched_at": str(raw.get("fetched_at") or ""), "symbols": symbols}
    _fundamentals_mem_cache[key] = (st.st_mtime_ns, st.st_size, parsed)
    return parsed


def cache_is_fresh(cached: dict[str, Any], symbols: list[str], now: datetime) -> bool:
    stamp = _parse_stamp(cached.get("fetched_at"))
    if stamp is None:
        return False
    if (now - stamp).total_seconds() > CACHE_MAX_AGE_SEC:
        return False
    stored = cached.get("symbols") or {}
    return all(sym in stored for sym in symbols)


def refresh_fundamentals(
    symbols: list[str],
    path: Path | str,
    fetch: Callable[[str], Any],
    now: datetime,
    *,
    gap_sec: float = REQUEST_GAP_SEC,
) -> dict[str, Any]:
    """逐只拉基本面并原子写入。单只失败保留上一份成功值。fetch 不得把密钥写进返回值。"""
    previous = load_fundamentals(path)
    stored = dict(previous.get("symbols") or {})
    ordered = []
    seen = set()
    for raw in symbols:
        sym = normalize_symbol(raw) or ""
        if not sym or sym in seen:
            continue
        seen.add(sym)
        ordered.append(sym)
    for index, sym in enumerate(ordered):
        if index and gap_sec > 0:
            time.sleep(gap_sec)
        try:
            payload = fetch(sym)
            error = ""
        except Exception as exc:
            payload = None
            error = redact(exc)
        pb, dy = parse_finnhub_metric(payload)
        extras = fundamentals_from_payload(payload)
        prior = stored.get(sym) if isinstance(stored.get(sym), dict) else {}
        prior_has_number = _finite(prior.get("pb")) is not None or _finite(prior.get("dy")) is not None
        if pb is None and dy is None and prior_has_number and not any(extras.values()):
            continue
        stored[sym] = {"pb": pb, "dy": dy, "error": error, **extras}
    body = {
        "fetched_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "finnhub:/stock/metric",
        "symbols": stored,
    }
    _write_json(Path(path), body)
    return body


def maybe_start_refresh(symbols: list[str], data_dir: Path | str, now: datetime | None = None) -> bool:
    """有密钥且缓存过期时，后台拉一次。页面不等待。没有密钥、或选股功能关着，返回 False。"""
    if not features.on("picks"):
        return False
    key = finnhub_key()
    if not key:
        return False
    moment = now or datetime.now(timezone.utc)
    path = fundamentals_path(data_dir)
    cached = load_fundamentals(path)
    wanted = []
    seen = set()
    for raw in symbols:
        sym = normalize_symbol(raw) or ""
        if sym and sym not in seen:
            seen.add(sym)
            wanted.append(sym)
    if not wanted or cache_is_fresh(cached, wanted, moment):
        return False
    global _refreshing
    with _refresh_lock:
        if _refreshing:
            return False
        _refreshing = True

    def run() -> None:
        global _refreshing
        try:
            import httpx

            def fetch(sym: str) -> Any:
                with httpx.Client(timeout=8.0) as client:
                    response = client.get(
                        METRIC_URL,
                        params={"symbol": sym, "metric": "all", "token": key},
                        headers={"Accept": "application/json"},
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        payload = {}
                    try:
                        profile_response = client.get(
                            PROFILE_URL,
                            params={"symbol": sym, "token": key},
                            headers={"Accept": "application/json"},
                        )
                        if profile_response.status_code == 200:
                            profile = profile_response.json()
                            if isinstance(profile, dict):
                                payload = dict(payload)
                                payload["profile"] = profile
                    except Exception:
                        pass
                return payload

            refresh_fundamentals(wanted, path, fetch, datetime.now(timezone.utc))
        except Exception:
            return
        finally:
            with _refresh_lock:
                _refreshing = False

    threading.Thread(target=run, name="picks-fundamentals", daemon=True).start()
    return True


def build_metrics(
    picks: dict[str, Any] | None,
    data_dir: Path | str,
    *,
    lasts: dict[str, float] | None = None,
    quote_facts: dict[str, dict[str, float | None]] | None = None,
    moment: datetime | None = None,
    refresh: bool = False,
    extra_symbols: list[str] | None = None,
    config_path: Path | str | None = None,
) -> dict[str, Any]:
    """给选股行补七列，并返回新面板用的 JSON。不改选股文件。

    extra_symbols 是关注、持仓、手动分组里不在选股文件中的代码。
    它们只参与这份 JSON，方便同一套涨幅列读 market_cache。
    """
    picks = picks or {}
    rows = list(picks.get("rows") or []) if picks.get("ok") else []
    watch = list(picks.get("watchlist") or []) if picks.get("ok") else []
    by_symbol: dict[str, dict[str, Any]] = {}
    for row in rows + watch:
        if isinstance(row, dict):
            sym = normalize_symbol(row.get("symbol")) or ""
            if sym and sym not in by_symbol:
                by_symbol[sym] = row
    for raw in extra_symbols or []:
        sym = normalize_symbol(raw) or ""
        if sym and sym not in by_symbol:
            by_symbol[sym] = {"symbol": sym}
    symbols = list(by_symbol)
    now = moment or datetime.now(timezone.utc)
    if refresh:
        maybe_start_refresh(symbols, data_dir, now)
    cached = load_fundamentals(fundamentals_path(data_dir))
    fundamentals = cached.get("symbols") or {}
    cache_dir = cache_dir_for(data_dir)
    as_of = last_us_equity_session(now)
    lasts = lasts or {}
    qfacts = quote_facts or {}
    payload_rows = []
    rs_raw_map: dict[str, float | None] = {}
    for sym, row in by_symbol.items():
        disk = _read_disk(cache_dir, sym)
        last = _finite(lasts.get(sym))
        qf = qfacts.get(sym) if isinstance(qfacts.get(sym), dict) else {}
        returns = period_returns(disk["bars"], last=last, as_of=as_of, daily_precomputed=disk.get("daily"))
        industry, industry_source = resolve_industry(row, disk["contract"])
        raw_fund = fundamentals.get(sym) if isinstance(fundamentals.get(sym), dict) else {}
        usd_price = last if last is not None and last > 0 else disk.get("last_close")
        fund = align_fundamentals_usd(raw_fund, usd_price, disk["bars"], precomputed_52w=disk.get("bar_52w"))
        mcap_val, shares_val, mcap_source = resolve_adr_usd_cap(
            sym,
            _finite(fund.get("mcap")),
            _finite(fund.get("shares")),
            usd_price,
            row=row,
        )
        vol_info = compute_symbol_volatility(
            disk["bars"],
            ref_price=usd_price,
            as_of=as_of,
            moment=now,
            live_vol=_finite(qf.get("vol")),
            live_iv=qf.get("iv"),
            iv_bars=disk.get("iv_bars"),
            row=row,
        )
        rs_raw_map[sym] = vol_info["rs_raw"]
        rth_live_ts = qf.get("quote_ts") if qf.get("rth_live") else None
        rth_live_px = _finite(qf.get("rth_live_price")) if qf.get("rth_live") else None
        tech_bundle = build_stock_technical_bundle(
            symbol=sym,
            daily_bars=disk.get("completed_bars") or disk["bars"],
            bars_at=float(disk.get("bars_at") or 0.0),
            now_et=now,
            live_price=rth_live_px if rth_live_px is not None else last,
            price_is_rth_live=bool(qf.get("rth_live")),
            quote_ts=int(rth_live_ts) if rth_live_ts else None,
            rvol=vol_info["rvol"],
        )
        ta_day = tech_bundle.get("daily") or {}
        pb = _finite(fund.get("pb"))
        dy = _finite(fund.get("dy"))
        if pb is not None and pb <= 0:
            pb = None
        if dy is not None and dy < 0:
            dy = None
        price_source = "quote" if last is not None and last > 0 else ("bar_close" if disk["bars"] else "")
        hq = str(row.get("headquarters_zh") or row.get("headquarters") or "").strip()
        ceo = str(row.get("ceo_zh") or row.get("ceo_label") or row.get("ceo") or "").strip()
        sector = str(row.get("sector") or "").strip()
        grp = str(row.get("bucket") or row.get("group") or "").strip()
        item = {
            "symbol": sym,
            "pb": pb,
            "dy": dy,
            "pe": _finite(fund.get("pe")),
            "eps": _finite(fund.get("eps")),
            "mcap": mcap_val,
            "shares": shares_val,
            "high52": _finite(fund.get("high52")),
            "low52": _finite(fund.get("low52")),
            "bps": _finite(fund.get("bps")),
            "avg_vol": _finite(fund.get("avg_vol")),
            "sector": sector,
            "hq": hq,
            "ceo": ceo,
            "grp": grp,
            "r5": returns["r5"],
            "r10": returns["r10"],
            "r6m": returns["r6m"],
            "ytd": returns["ytd"],
            "industry": industry,
            "liq_score": vol_info["liq_score"],
            "adv_usd": vol_info["adv_usd"],
            "spread_pct": vol_info["spread_pct"],
            "spread_src": vol_info["spread_src"],
            "adr20": vol_info["adr20"],
            "atr20": vol_info["atr20"],
            "rvol": vol_info["rvol"],
            "rs": None,
            "iv": vol_info["iv"],
            "iv_rank": vol_info["iv_rank"],
            "iv_pct": vol_info["iv_pct"],
            "tech_score": ta_day.get("score"),
            "tech_rating": ta_day.get("rating"),
            "tech_rating_code": ta_day.get("rating_code"),
            "tech_regime": ta_day.get("regime"),
            "tech_regime_zh": ta_day.get("regime_zh"),
            "rsi14": ta_day.get("rsi14"),
            "boll_pb": ta_day.get("boll_pb"),
            "boll_bw": ta_day.get("boll_bw"),
            "boll_bw_rank": ta_day.get("boll_bw_rank"),
            "tech_defense_px": (ta_day.get("defense_level") or {}).get("price") if isinstance(ta_day.get("defense_level"), dict) else None,
            "tech_basis": ta_day.get("inputs_basis"),
            "sources": {
                "pb": "finnhub" if pb is not None else "",
                "dy": "finnhub" if dy is not None else "",
                "mcap": mcap_source or ("finnhub" if mcap_val is not None else ""),
                "r5": "market_cache" if returns["r5"] is not None else "",
                "r10": "market_cache" if returns["r10"] is not None else "",
                "r6m": "market_cache" if returns["r6m"] is not None else "",
                "ytd": "market_cache" if returns["ytd"] is not None else "",
                "industry": industry_source,
                "price": price_source,
                "spread": vol_info["spread_src"],
            },
        }
        payload_rows.append(item)
        _write_row(row, item)
    rs_scores = compute_cross_sectional_rs(rs_raw_map)
    for item in payload_rows:
        item["rs"] = rs_scores.get(item["symbol"])
    return {
        "ok": bool(picks.get("ok")),
        "error": "" if picks.get("ok") else str(picks.get("error") or ""),
        "as_of": as_of.isoformat(),
        "columns": [dict(col) for col in COLUMNS],
        "rows": payload_rows,
        "fundamentals_cached_at": str(cached.get("fetched_at") or ""),
        "screening": load_screening_config(data_dir, config_path),
    }


def quote_lasts(quotes: Any) -> dict[str, float]:
    """已经订上的行情。不新发请求。"""
    out: dict[str, float] = {}
    try:
        items = list(quotes or [])
    except TypeError:
        return out
    for quote in items:
        sym = normalize_symbol(getattr(quote, "symbol", None)) or ""
        last = _finite(getattr(quote, "last", None))
        if sym and last is not None and last > 0:
            out[sym] = last
    return out


def quote_facts_map(quotes: Any, *, now_et: datetime | None = None) -> dict[str, dict[str, Any]]:
    """提取内存中已订阅报价的成交量、期权 IV 与当日常规盘新鲜标记（不新发请求）。"""
    out: dict[str, dict[str, Any]] = {}
    try:
        items = list(quotes or [])
    except TypeError:
        return out
    for quote in items:
        sym = normalize_symbol(getattr(quote, "symbol", None)) or ""
        if not sym:
            continue
        vol = _finite(getattr(quote, "volume", None))
        iv = _finite(getattr(quote, "implied_vol", None))
        q_ts = extract_clean_rth_quote_ts(now_et=now_et, quote_obj=quote)
        rth_live = q_ts is not None
        live_px = _finite(getattr(quote, "last", None)) if rth_live else None
        if (vol is not None and vol > 0) or (iv is not None and iv > 0) or rth_live:
            out[sym] = {
                "vol": vol if vol and vol > 0 else None,
                "iv": iv if iv and iv > 0 else None,
                "rth_live": rth_live,
                "quote_ts": q_ts,
                "rth_live_price": live_px,
            }
    return out


def _write_row(row: dict[str, Any], item: dict[str, Any]) -> None:
    for key in ("pb", "dy", *RETURN_KEYS):
        row[key] = item[key]
    if item["industry"]:
        row["industry"] = item["industry"]
    elif not str(row.get("industry") or "").strip():
        row["industry"] = ""


def _trading_return(history: list[dict[str, Any]], sessions: int, price: float) -> float | None:
    if len(history) < sessions:
        return None
    base = _finite(history[-sessions]["close"])
    if base is None or base <= 0:
        return None
    return round((price / base - 1) * 100, 6)


def _on_or_before(history: list[dict[str, Any]], target: date, price: float) -> float | None:
    chosen = None
    for row in history:
        day = _parse_day(row["date"])
        if day is not None and day <= target:
            chosen = row
    if chosen is None:
        return None
    base = _finite(chosen["close"])
    if base is None or base <= 0:
        return None
    return round((price / base - 1) * 100, 6)


def _daily(bars: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out = []
    seen = set()
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        day = _parse_day(row.get("date"))
        close = _finite(row.get("close"))
        if day is None or close is None or close <= 0 or day.isoformat() in seen:
            continue
        seen.add(day.isoformat())
        out.append({"date": day.isoformat(), "close": close})
    out.sort(key=lambda row: row["date"])
    return out


def _read_disk(cache_dir: Path, symbol: str) -> dict[str, Any]:
    path = market_cache_file(cache_dir, symbol)
    key = str(path)
    try:
        st = path.stat()
    except OSError:
        return {"bars": [], "iv_bars": [], "contract": {}, "daily": [], "bar_52w": (None, None), "last_close": None}
    cached = _market_disk_mem_cache.get(key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {"bars": [], "iv_bars": [], "contract": {}, "daily": [], "bar_52w": (None, None), "last_close": None}
    if not isinstance(raw, dict):
        return {"bars": [], "iv_bars": [], "contract": {}, "daily": [], "bar_52w": (None, None), "last_close": None}
    bars = raw.get("bars") if isinstance(raw.get("bars"), list) else []
    iv_bars = raw.get("iv_bars") if isinstance(raw.get("iv_bars"), list) else []
    contract = raw.get("contract") if isinstance(raw.get("contract"), dict) else {}
    try:
        bars_at = float(raw.get("bars_at") or 0.0)
    except (TypeError, ValueError):
        bars_at = 0.0
    from ibkr_engine.us_session import is_completed_daily_bar

    completed_bars = [
        row for row in bars
        if isinstance(row, dict)
        and (day_o := _parse_day(row.get("date"))) is not None
        and is_completed_daily_bar(day_o.isoformat(), bars_at)
    ]
    parsed = {
        "bars": bars,
        "completed_bars": completed_bars,
        "bars_at": bars_at,
        "iv_bars": iv_bars,
        "contract": contract,
        "daily": _daily(completed_bars),
        "bar_52w": bar_52w(bars),
        "last_close": _bar_last_close(completed_bars),
    }
    if len(_market_disk_mem_cache) > 512:
        _market_disk_mem_cache.clear()
    _market_disk_mem_cache[key] = (st.st_mtime_ns, st.st_size, parsed)
    return parsed


def _first_number(metric: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        number = _finite(metric.get(key))
        if number is not None:
            return number
    return None


def _finite(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) >= 1e300:
        return None
    return number


def _parse_day(value: Any) -> date | None:
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_stamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _write_json(path: Path, body: dict[str, Any]) -> None:
    atomic_write_json(path, body)
