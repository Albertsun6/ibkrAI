"""自动交易提交前，问盈透整条计划的保证金够不够。只问不发单；不够、没问到都不让提交。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ibkr_engine.clock import ET, UTC
from ibkr_engine.grid.auto_trade import mnq_contract
from ibkr_engine.orderd.ask import ASKED, account_tag, ask, future, stock
from ibkr_engine.orderd.place import Place
from ibkr_engine.trading.flatten_max import _to_float, clean_symbol
from ibkr_engine.trading.ib_error_zh import translate_ibkr_error

# 价格离现价远、不合最小价位，是挂单价的事，和账户没关系。
_PRICE_ONLY = {"price_band", "tick_size"}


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
