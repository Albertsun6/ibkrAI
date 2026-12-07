"""期权合约目录归并、ATM 向外成对排序与美股期权常规交易时段辅助模块（ADR-0013）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def order_strikes_atm_outward(strikes: list[float], ref_price: float = 0.0) -> list[float]:
    """按距参考价（ATM / 中心价 / 中位数）由近及远排序，保证限流或满线截断时优先保住 ATM。"""
    cleaned = [round(float(s), 4) for s in (strikes or [])]
    if len(cleaned) <= 1:
        return cleaned
    try:
        anchor = float(ref_price or 0.0)
    except (TypeError, ValueError):
        anchor = 0.0
    if anchor <= 0.0:
        ordered = sorted(cleaned)
        anchor = ordered[len(ordered) // 2]
    return sorted(cleaned, key=lambda st: (abs(st - anchor), st))


def is_us_option_rth(now_et: datetime) -> bool:
    """判断美东时间是否处于美股股票期权常规交易时段（含周末、美股节假日与半日提前收盘）。"""
    from ibkr_engine.option_range_pricer import remaining_session_minutes

    mins = now_et.hour * 60 + now_et.minute
    if mins < 9 * 60 + 30:
        return False
    return remaining_session_minutes(now_et, now_et.date()) > 0.0


def option_session_meta(now_et: datetime) -> dict[str, Any]:
    """返回美股期权时段元信息，用于顶栏状态与休市提示。"""
    opened = is_us_option_rth(now_et)
    return {
        "market_open": opened,
        "session_label_zh": "盘中交易" if opened else "期权休市 · 冻结参考",
    }


def select_option_series(raw_rows: list[dict[str, Any]], symbol: str) -> dict[str, Any]:
    """保留全部合法 SMART 标准系列（不丢弃周权/非同名 tradingClass），并按到期日映射候选行权价。"""
    sym = str(symbol or "").strip().upper()
    if not raw_rows:
        return {
            "trading_class": sym,
            "multiplier": 100,
            "expirations": [],
            "strikes": [],
            "series_by_expiry": {},
        }
    std_rows = [r for r in raw_rows if str(r.get("multiplier") or "100") == "100"]
    candidates = std_rows or raw_rows
    smart_rows = [r for r in candidates if str(r.get("exchange") or "").upper() == "SMART"]
    picked = smart_rows or candidates

    exps: set[str] = set()
    strikes: set[float] = set()
    by_exp: dict[str, dict[str, Any]] = {}
    trading_class = sym
    saw_exact = False
    chosen_mult = 100
    for item in picked:
        tc = str(item.get("trading_class") or sym).strip() or sym
        raw_mult = str(item.get("multiplier") or "100").strip()
        try:
            mult_val = int(float(raw_mult)) if raw_mult else 100
        except (TypeError, ValueError):
            mult_val = 100
        if tc == sym:
            trading_class = sym
            saw_exact = True
            chosen_mult = mult_val
        elif not saw_exact:
            trading_class = tc
            chosen_mult = mult_val
        item_exps = [str(x).replace("-", "").strip() for x in (item.get("expirations") or []) if str(x).strip()]
        item_strikes = [round(float(x), 4) for x in (item.get("strikes") or [])]
        exps.update(item_exps)
        strikes.update(item_strikes)
        for exp in item_exps:
            bucket = by_exp.setdefault(exp, {"strikes": set(), "trading_classes": [], "trading_class": tc})
            bucket["strikes"].update(item_strikes)
            if tc not in bucket["trading_classes"]:
                bucket["trading_classes"].append(tc)
            if tc == sym:
                bucket["trading_class"] = sym

    series_by_expiry = {
        exp: {
            "strikes": sorted(b["strikes"]),
            "trading_class": b["trading_class"],
            "trading_classes": list(b["trading_classes"]),
        }
        for exp, b in by_exp.items()
    }
    return {
        "trading_class": trading_class,
        "multiplier": chosen_mult,
        "expirations": sorted(exps),
        "strikes": sorted(strikes),
        "series_by_expiry": series_by_expiry,
    }


def pick_canonical_option_contracts(
    rows: list[dict[str, Any]],
    symbol: str,
    expiry: str,
    *,
    underlying_con_id: int = 0,
) -> dict[str, Any]:
    """将单到期日 reqContractDetails 完整回包归并为精确 (strike, right) -> contract 真值目录。"""
    sym = str(symbol or "").strip().upper()
    exp = str(expiry or "").replace("-", "").strip()
    grouped: dict[tuple[float, str], list[dict[str, Any]]] = {}
    for row in rows or []:
        cid = int(row.get("con_id") or 0)
        if cid <= 0:
            continue
        r_raw = str(row.get("right") or "").strip().upper()[:1]
        if r_raw not in {"C", "P"}:
            continue
        st = round(float(row.get("strike") or 0.0), 4)
        if st <= 0:
            continue
        row_exp = str(row.get("expiry") or exp).replace("-", "").strip()
        if exp and row_exp and row_exp != exp:
            continue
        item = dict(row)
        item["con_id"] = cid
        item["symbol"] = str(row.get("symbol") or sym).upper()
        item["sec_type"] = "OPT"
        item["expiry"] = row_exp or exp
        item["strike"] = st
        item["right"] = r_raw
        item["multiplier"] = int(row.get("multiplier") or 100)
        item.setdefault("penny_pilot", float(item.get("min_tick") or 0.01) <= 0.01 + 1e-9)
        grouped.setdefault((st, r_raw), []).append(item)

    contracts: dict[tuple[float, str], dict[str, Any]] = {}
    ambiguous: dict[tuple[float, str], list[dict[str, Any]]] = {}
    all_strikes: set[float] = set()
    for leg_key, cands in grouped.items():
        all_strikes.add(leg_key[0])
        by_cid: dict[int, dict[str, Any]] = {}
        for item in cands:
            by_cid.setdefault(int(item["con_id"]), item)
        uniq = list(by_cid.values())
        if len(uniq) == 1:
            contracts[leg_key] = uniq[0]
            continue
        std = [x for x in uniq if int(x.get("multiplier") or 100) == 100]
        if len(std) == 1:
            contracts[leg_key] = std[0]
            continue
        pool = std or uniq
        exact = [x for x in pool if not x.get("trading_class") or str(x.get("trading_class")).upper() == sym]
        if len(exact) == 1:
            contracts[leg_key] = exact[0]
            continue
        if underlying_con_id > 0:
            by_und = [x for x in (exact or pool) if int(x.get("under_con_id") or 0) == int(underlying_con_id)]
            if len(by_und) == 1:
                contracts[leg_key] = by_und[0]
                continue
        ambiguous[leg_key] = pool

    return {
        "ok": bool(all_strikes),
        "verified": bool(all_strikes),
        "symbol": sym,
        "expiry": exp,
        "strikes": sorted(all_strikes),
        "contracts": contracts,
        "ambiguous": ambiguous,
    }
