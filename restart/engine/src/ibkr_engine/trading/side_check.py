"""自动交易保证金试算与可买/可卖上限探测：仅做提示和展示，不锁按钮、不拦提交。"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.grid.auto_trade import mnq_contract
from ibkr_engine.orderd.ask import ASKED, account_tag, ask, future, probe_most, stock
from ibkr_engine.orderd.place import Place
from ibkr_engine.trading.flatten_max import _to_float, clean_symbol
from ibkr_engine.trading.ib_error_zh import translate_ibkr_error

# 价格离现价远、不合最小价位，是挂单价的事，和账户没关系。
_PRICE_ONLY = {"price_band", "tick_size"}
_MOST_CACHE_LOCK = threading.Lock()
_MOST_CACHE: dict[tuple, tuple[float, dict[str, Any]]] = {}
_MOST_CACHE_TTL_SEC = 3.0


def check_sides(rt: Any, raw: dict[str, Any], held: int = 0) -> dict[str, Any]:
    """``state``：ok 够 / short 不够 / unknown 没问到；``text`` 是后两种给人看的话。

    ``held`` 是盘中改时手里已有的。``notes`` 是盈透不让做、但和保证金无关的，只提醒：不能做空、没权限这类。
    """
    symbol = clean_symbol(raw.get("symbol"))
    qty, low, high, start = (_to_float(raw.get(k)) or 0.0 for k in ("shares", "low", "high", "start_ts"))
    if not symbol or qty < 1 or low <= 0 or high <= low:
        return {"ok": False, "state": "unknown", "text": "数据不全", "notes": []}
    unknown = {"ok": True, "state": "unknown", "text": ASKED, "notes": []}
    if symbol == "MNQ":
        day = (datetime.fromtimestamp(start, UTC) if start else rt.clock.now_utc()).astimezone(ET).date()
        contract, tick = future(symbol, str(raw.get("contract") or mnq_contract(day))), 0.25
    else:
        row, _err = rt._resolve_one_stock(symbol)
        if not row:
            return unknown
        contract, tick = stock(symbol, int(row.get("con_id") or 0)), 0.01
    accounts = [str(a) for a in rt.broker.managed_accounts() or []]
    if not account_tag(accounts):
        return unknown
    place = Place.of(rt.cfg.data_dir, rt.cfg.ib_port, rt.cfg.ib_client_id, rt.cfg.account_mode)
    got = ask(place, contract, int(qty), low, high, tick=tick, accounts=accounts, held=held)
    notes = []
    for name, why in got.refused:
        kind, zh = translate_ibkr_error(why)
        if got.state != "ok" or kind not in _PRICE_ONLY:
            notes.append(f"盈透不让{name}：{zh}")
    return {"ok": True, "state": got.state, "text": got.text, "notes": notes}


def probe_most_sides(rt: Any, raw: dict[str, Any]) -> dict[str, Any]:
    """用适中股数对买、卖两端各做一次 whatIf 试算，返回真实可买/可卖股数与保证金率。"""
    empty: dict[str, Any] = {
        "ok": True,
        "source": "unavailable",
        "buy": None,
        "sell": None,
        "buy_source": "unavailable",
        "sell_source": "unavailable",
        "buy_margin_pct": None,
        "sell_margin_pct": None,
        "buy_delta_kind": "unknown",
        "sell_delta_kind": "unknown",
        "short_restricted": False,
        "avail": None,
        "short_by": 0.0,
        "notes": [],
    }
    symbol = clean_symbol(raw.get("symbol"))
    last = _to_float(raw.get("last")) or 0.0
    low = _to_float(raw.get("low")) or last
    high = _to_float(raw.get("high")) or last
    start = _to_float(raw.get("start_ts")) or 0.0
    if not symbol or low <= 0 or high <= 0:
        return empty
    if high < low:
        low, high = high, low
    accounts = [str(a) for a in rt.broker.managed_accounts() or []]
    who = account_tag(accounts)
    if not who:
        return empty
    ref_px = max((low + high) / 2.0, last, 1.0)
    probe_qty = 1 if symbol == "MNQ" else max(10, min(100, int(10000 / ref_px)))
    raw_bq = raw.get("buy_qty")
    raw_sq = raw.get("sell_qty")
    bq_f = _to_float(raw_bq)
    sq_f = _to_float(raw_sq)
    buy_qty = max(0, int(bq_f)) if raw_bq is not None and bq_f is not None else probe_qty
    sell_qty = max(0, int(sq_f)) if raw_sq is not None and sq_f is not None else probe_qty
    bypass_cache = bool(raw.get("bypass_cache"))
    con_id_hint = int(raw.get("con_id") or 0)
    pos_sign_hint = int(raw.get("pos_sign") or 0)
    cache_key = (
        who,
        str(getattr(rt.cfg, "account_mode", "paper") or "paper"),
        int(getattr(rt.cfg, "ib_port", 0) or 0),
        symbol,
        con_id_hint,
        pos_sign_hint,
        round(low, 2),
        round(high, 2),
        buy_qty,
        sell_qty,
    )
    now_m = time.monotonic()
    if not bypass_cache:
        with _MOST_CACHE_LOCK:
            hit = _MOST_CACHE.get(cache_key)
            if hit is not None and now_m - hit[0] <= _MOST_CACHE_TTL_SEC:
                return {**hit[1], "notes": list(hit[1]["notes"])}
    if symbol == "MNQ":
        day = (datetime.fromtimestamp(start, UTC) if start else rt.clock.now_utc()).astimezone(ET).date()
        contract, tick = future(symbol, str(raw.get("contract") or mnq_contract(day))), 0.25
    else:
        row, _err = rt._resolve_one_stock(symbol)
        if not row:
            return empty
        contract, tick = stock(symbol, int(row.get("con_id") or 0)), 0.01
    place = Place.of(rt.cfg.data_dir, rt.cfg.ib_port, rt.cfg.ib_client_id, rt.cfg.account_mode)
    got = probe_most(
        place,
        contract,
        low,
        high,
        probe_qty=probe_qty,
        buy_qty=buy_qty,
        sell_qty=sell_qty,
        tick=tick,
        accounts=accounts,
    )
    sell = got["sell"]
    sell_source = got.get("sell_source", "unavailable")
    buy_source = got.get("buy_source", "unavailable")
    short_restricted = False
    notes: list[str] = []
    for name, why in got.get("refused") or ():
        kind, zh = translate_ibkr_error(why)
        low_why = str(why).lower()
        if kind in _PRICE_ONLY or "initial margin" in low_why or "equity with loan" in low_why or "保证金" in str(why):
            continue
        if name == "卖" and kind == "short_restricted":
            short_restricted = True
            sell = 0
            sell_source = "ibkr"
        notes.append(f"盈透不让{name}：{zh}")
    res = {
        "ok": True,
        "source": "ibkr" if (buy_source == "ibkr" or sell_source == "ibkr") else "unavailable",
        "buy": got["buy"],
        "sell": sell,
        "buy_source": buy_source,
        "sell_source": sell_source,
        "buy_margin_pct": got["buy_margin_pct"],
        "sell_margin_pct": got["sell_margin_pct"],
        "buy_delta_kind": got.get("buy_delta_kind", "unknown"),
        "sell_delta_kind": got.get("sell_delta_kind", "unknown"),
        "short_restricted": short_restricted,
        "avail": got["avail"],
        "short_by": got["short_by"],
        "notes": notes,
    }
    if res["source"] == "ibkr" and not bypass_cache:
        with _MOST_CACHE_LOCK:
            if len(_MOST_CACHE) > 64:
                _MOST_CACHE.clear()
            _MOST_CACHE[cache_key] = (now_m, {**res, "notes": list(notes)})
    return res
