"""个股详情磁盘缓存读写、过期清理、只读日 K 加载与主上市合约筛选（从 detail_feed.py 抽离，零循环导入）。"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.ib.decimals import ib_size

log = logging.getLogger("ibkr_engine.ib.detail")

BAR_SIZE = "1 day"
DURATION = "1 Y"
WHAT_TO_SHOW = "TRADES"
INTRADAY_STAMP_REV = 3

_US_PRIMARY = frozenset({
    "NYSE", "NASDAQ", "NASDAQ.NMS", "NMS", "ISLAND", "ARCA", "NYSEARCA", "AMEX", "NYSEMKT", "BATS", "BZX", "BYX",
    "BATY", "IEX", "PHLX", "CBOE", "PEARL", "MEMX", "EDGX", "EDGA", "BEX", "DRCTEDGE", "EDGEA", "NYSENAT", "NSX",
})
_SHARE_TYPES = frozenset({"", "COMMON", "ETF", "ADR", "REIT", "LP", "PARTNERSHIP", "LTD PART", "LTD", "UNIT"})
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

HIST_YAHOO_NOTE = (
    "日 K 只读 market_cache 里详情页已经落下的 bars（1 day / 1 Y）。"
    "本接口不向 IB 发 reqHistoricalData，也不请求 Yahoo。"
    "文件没有、日 K 为空，或请求的日期不在缓存跨度里时，fallback 为 yahoo："
    "区间日报把 Yahoo 日 K 当作指定源，不要写成引擎故障后的临时替代。"
)


def _num_val(value: Any) -> float | None:
    number = ib_size(value, default=None)
    if number is None or number < 0:
        return None
    return number


def choose_listed_contract(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """多个合约里挑美元、美国主交易所上的股份或合伙单位。"""

    def key(row: dict[str, Any]) -> tuple[bool, bool, bool]:
        currency = str(row.get("currency") or "")
        primary = str(row.get("primary_exchange") or "").upper()
        stock_type = str(row.get("stock_type") or "").strip().upper()
        weak_exchange = primary in {"", "PINK", "VALUE"} or primary not in _US_PRIMARY
        return (currency != "USD", stock_type not in _SHARE_TYPES, weak_exchange)

    return sorted(rows, key=key)[0]


def _contract_row(details: Any) -> dict[str, Any]:
    c = getattr(details, "contract", None)
    return {
        "con_id": int(getattr(c, "conId", 0) or 0),
        "symbol": str(getattr(c, "symbol", "") or ""),
        "currency": str(getattr(c, "currency", "") or ""),
        "primary_exchange": str(getattr(c, "primaryExchange", "") or ""),
        "exchange": str(getattr(c, "exchange", "") or ""),
        "long_name": str(getattr(details, "longName", "") or ""),
        "industry": str(getattr(details, "industry", "") or ""),
        "category": str(getattr(details, "category", "") or ""),
        "subcategory": str(getattr(details, "subcategory", "") or ""),
        "stock_type": str(getattr(details, "stockType", "") or ""),
        "time_zone": str(getattr(details, "timeZoneId", "") or ""),
        "trading_hours": str(getattr(details, "tradingHours", "") or ""),
        "valid_exchanges": str(getattr(details, "validExchanges", "") or ""),
        "min_tick": _num_val(getattr(details, "minTick", None)),
    }


def load_symbol_disk_cache(
    path: Path | None,
    st: Any,
    *,
    extra_cls: Any,
    keep_cached_extra: Any,
    rth_value: Any,
    api_health: Any = None,
    wall: float = 0.0,
) -> None:
    if path is None or not path.is_file():
        return
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("详情缓存读不了：%s", path.name)
        return
    if not st.bars and isinstance(raw.get("bars"), list):
        st.bars = [r for r in raw["bars"] if isinstance(r, dict) and r.get("date")]
        st.bars_at = float(raw.get("bars_at") or 0.0)
    if not st.iv_bars and isinstance(raw.get("iv_bars"), list):
        st.iv_bars = [r for r in raw["iv_bars"] if isinstance(r, dict) and r.get("date")]
        st.iv_bars_at = float(raw.get("iv_bars_at") or 0.0)
    try:
        stamp_rev = int(raw.get("intraday_stamp_rev") or 0)
    except (TypeError, ValueError):
        stamp_rev = 0
    extras = raw.get("extras")
    if isinstance(extras, dict):
        for key, item in extras.items():
            if not isinstance(item, dict) or str(key).endswith("|ovn") or key in st.extras and st.extras[key].bars:
                continue
            if not keep_cached_extra(item, stamp_rev):
                continue
            bars = [r for r in item.get("bars") or [] if isinstance(r, dict) and r.get("date")]
            if not bars:
                continue
            ex = st.extras.get(key) or extra_cls(key, str(item.get("bar_size") or ""), str(item.get("duration") or ""), rth_value(item.get("use_rth"), 1), str(item.get("label") or key))
            ex.bar_size = str(item.get("bar_size") or ex.bar_size)
            ex.duration = str(item.get("duration") or ex.duration)
            ex.use_rth = rth_value(item.get("use_rth"), ex.use_rth)
            ex.label = str(item.get("label") or ex.label)
            ex.bars = bars
            ex.bars_at = float(item.get("bars_at") or 0.0)
            st.extras[key] = ex
    if not st.contract and isinstance(raw.get("contract"), dict):
        st.contract = dict(raw["contract"])
        st.contract_at = float(raw.get("contract_at") or 0.0)
        if api_health is not None:
            try:
                chk = api_health.inspect_contract_schedule(st.symbol, str(st.contract.get("trading_hours") or ""), fetched_at=st.contract_at, from_cache=True, now_wall=wall)
                if chk.get("stale_cache"):
                    st.contract_at = 0.0
            except Exception:
                pass
        if not st.con_id:
            st.con_id = int(st.contract.get("con_id") or 0)
    if not st.ovn_contract and isinstance(raw.get("overnight_contract"), dict):
        st.ovn_contract = dict(raw["overnight_contract"])
        st.ovn_contract_at = float(raw.get("overnight_contract_at") or 0.0)
    st.no_sec_def_at = float(raw.get("no_sec_def_at") or 0.0)
    st.no_sec_def_con_id = int(raw.get("no_sec_def_con_id") or 0)


def purge_disk_contract_caches(cache_dir: Path | None, api_health: Any, wall: float) -> int:
    purged = 0
    if cache_dir is None or not cache_dir.is_dir() or api_health is None:
        return 0
    for path in cache_dir.glob("*.json"):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict):
            continue
        contract = raw.get("contract")
        cat = float(raw.get("contract_at") or 0.0)
        if not isinstance(contract, dict) or cat <= 0:
            continue
        sym = str(raw.get("symbol") or path.stem)
        chk = api_health.inspect_contract_schedule(sym, str(contract.get("trading_hours") or ""), fetched_at=cat, from_cache=True, now_wall=wall)
        if chk.get("stale_cache"):
            raw["contract_at"] = 0.0
            try:
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, path)
                purged += 1
            except OSError:
                pass
    return purged


def save_symbol_disk_cache(path: Path | None, st: Any, *, stamp_rev: int = INTRADAY_STAMP_REV) -> None:
    if path is None:
        return
    data = {
        "symbol": st.symbol,
        "intraday_stamp_rev": stamp_rev,
        "bars": st.bars,
        "bars_at": st.bars_at,
        "iv_bars": st.iv_bars,
        "iv_bars_at": st.iv_bars_at,
        "contract": st.contract,
        "contract_at": st.contract_at,
        "overnight_contract": st.ovn_contract,
        "overnight_contract_at": st.ovn_contract_at,
        "no_sec_def_at": st.no_sec_def_at,
        "no_sec_def_con_id": st.no_sec_def_con_id,
        "extras": {
            key: {
                "bars": ex.bars,
                "bars_at": ex.bars_at,
                "bar_size": ex.bar_size,
                "duration": ex.duration,
                "use_rth": ex.use_rth,
                "label": ex.label,
            }
            for key, ex in st.extras.items()
            if ex.bars
        },
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        log.warning("详情缓存写不了：%s", path.name)


def _day_text(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return ""
    if not _DAY.match(text):
        return None
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return None
    return text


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


def _daily_bar(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    day = _day_text(row.get("date"))
    if not day:
        return None
    close = _finite(row.get("close"))
    if close is None:
        return None
    return {
        "date": day,
        "open": _finite(row.get("open")),
        "high": _finite(row.get("high")),
        "low": _finite(row.get("low")),
        "close": close,
        "volume": _finite(row.get("volume")),
    }


def _stamp_iso(stamp: float) -> str:
    if not stamp:
        return ""
    try:
        return datetime.fromtimestamp(float(stamp), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return ""


def read_cached_daily_bars(
    cache_dir: Path | str,
    symbol: str,
    *,
    start: str = "",
    end: str = "",
) -> dict[str, Any]:
    """只读详情页已经写入的日 K（不向 Gateway 请求历史数据）。"""
    from ibkr_engine.models import normalize_symbol

    start_day = _day_text(start)
    end_day = _day_text(end)
    base = {
        "symbol": "",
        "sec_type": "STK",
        "bar_size": BAR_SIZE,
        "duration": DURATION,
        "what_to_show": WHAT_TO_SHOW,
        "source": "market_cache",
        "cache_file": "",
        "cached": False,
        "bars_at": 0.0,
        "bars_at_utc": "",
        "start": start_day or "",
        "end": end_day or "",
        "span": {"first": "", "last": ""},
        "count": 0,
        "bars": [],
        "fallback": "yahoo",
        "note": HIST_YAHOO_NOTE,
    }
    if start_day is None or end_day is None:
        return {**base, "ok": False, "error": "start 和 end 要用 YYYY-MM-DD", "fallback": ""}
    if start_day and end_day and start_day > end_day:
        return {**base, "ok": False, "error": "start 晚于 end", "fallback": ""}
    sym = normalize_symbol(symbol)
    if not sym:
        return {**base, "ok": False, "error": "缺少或无法识别的代码", "fallback": ""}
    safe = re.sub(r"[^A-Z0-9]+", "_", sym.replace(".", " "))
    path = Path(cache_dir) / f"{safe}.json"
    base["symbol"] = sym
    base["cache_file"] = path.name
    if not path.is_file():
        return {**base, "ok": True}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {**base, "ok": False, "error": "market_cache 读不了"}
    if not isinstance(raw, dict):
        return {**base, "ok": False, "error": "market_cache 格式不对"}
    stored = [_daily_bar(row) for row in raw.get("bars") or []]
    daily = [row for row in stored if row is not None]
    daily.sort(key=lambda row: row["date"])
    stamp = _finite(raw.get("bars_at")) or 0.0
    span_first = daily[0]["date"] if daily else ""
    span_last = daily[-1]["date"] if daily else ""
    shown = [
        row
        for row in daily
        if (not start_day or row["date"] >= start_day) and (not end_day or row["date"] <= end_day)
    ]
    return {
        **base,
        "ok": True,
        "cached": True,
        "bars_at": stamp,
        "bars_at_utc": _stamp_iso(stamp),
        "span": {"first": span_first, "last": span_last},
        "count": len(shown),
        "bars": shown,
        "fallback": "" if shown else "yahoo",
    }
