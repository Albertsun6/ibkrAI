"""赠股：券商送的股票不是交易所得，不进交易盈亏；卖出所得记「其他收入」。

配置 ``gifted_stocks``：{代码: 赠送股数}。赠股的分红再投资（DRIP）碎股自动并入赠股。
同一只股票自己买卖的部分照常算：卖出先平自己买入的，超出的才算卖赠股，且最多卖完赠股为止。
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from ibkr_engine.lot_pairing import EPS

DRIP_EXCHANGES = frozenset({"IBDRIPUS"})
# IBKR 碎股最多 4 位小数，再小的差额只是浮点误差
_QTY_TOL = 5e-5
_POS_FIELDS = (
    "symbol", "sec_type", "con_id", "currency", "contract_desc", "local_symbol", "expiry", "strike",
    "right", "qty", "avg_cost", "market_price", "unrealized_pnl", "multiplier",
)


def clean_gifted_stocks(raw: Any) -> dict[str, float]:
    """校验配置；股数必须是正数。"""
    out: dict[str, float] = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        sym = str(k or "").strip().upper()
        if not sym:
            continue
        try:
            qty = float(v)
        except (TypeError, ValueError):
            qty = math.nan
        if not math.isfinite(qty) or qty <= 0:
            raise ValueError(f"赠股 {sym} 的股数需为正数")
        out[sym] = qty
    return out


def take_out_gift_fills(
    enriched: list[dict[str, Any]], by_exec_id: dict[str, dict[str, Any]], cfg: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """从已标准化的成交里拿走赠股部分。返回（剩余成交，{sales: 卖赠股明细, left: 剩余赠股}）。"""
    from ibkr_engine.lot_pairing import order_contract_fills

    left = dict(cfg.get("gifted_stocks") or {})
    sales: list[dict[str, Any]] = []
    if not left:
        return enriched, {"sales": sales, "left": left}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        if ef["symbol"] in left and ef["sec_type"] == "STK":
            groups[ef["symbol"]].append(ef)
    replaced: dict[str, dict[str, Any] | None] = {}
    for sym, items in groups.items():
        own = 0.0
        for ef in order_contract_fills(items):
            qty = float(ef["qty"])
            if ef["side"] == "BOT":
                if str(ef.get("exchange") or "").upper() in DRIP_EXCHANGES:
                    left[sym] += qty
                    replaced[ef["exec_id"]] = None
                else:
                    own += qty
                continue
            gift_q = min(max(0.0, qty - max(0.0, own)), left[sym])
            own -= qty - gift_q
            if gift_q <= _QTY_TOL:
                continue
            left[sym] -= gift_q
            part = gift_q / qty
            fx = float(ef.get("fx_rate") or 1.0)
            sales.append(
                dict(ef, qty=gift_q, amount_usd=gift_q * float(ef["price"]) * fx - float(ef.get("comm_usd") or 0.0) * part)
            )
            if qty - gift_q <= _QTY_TOL:
                replaced[ef["exec_id"]] = None
                continue
            # 一张卖单里既有自己的也有赠的：券商的已实现按整单算，拆开后不能再用，改由配对价差计算
            rest = dict(ef, qty=qty - gift_q, realized_pnl=None, broker_rpnl_usd=None, comm_usd=float(ef.get("comm_usd") or 0.0) * (1 - part))
            if ef.get("commission") is not None:
                rest["commission"] = float(ef["commission"]) * (1 - part)
            replaced[ef["exec_id"]] = rest
    kept: list[dict[str, Any]] = []
    for ef in enriched:
        new = replaced.get(ef["exec_id"], ef)
        if new is None:
            by_exec_id.pop(ef["exec_id"], None)
            continue
        by_exec_id[ef["exec_id"]] = new
        kept.append(new)
    return kept, {"sales": sales, "left": left}


def without_gifts(fills: list[dict[str, Any]], store: Any) -> list[dict[str, Any]]:
    """人工匹配用的成交：和报告一样先拿走赠股，不然配好的一回到报告就失效。"""
    from ibkr_engine.trader_reports import _default_trader_cfg

    cfg = _default_trader_cfg(store.get_trader_config() if hasattr(store, "get_trader_config") else None)
    return take_out_gift_fills(fills, {f["exec_id"]: f for f in fills}, cfg)[0]


def take_out_gift_positions(positions: Any, sim: dict[str, Any]) -> list[Any]:
    """从券商持仓里减去剩余赠股；全是赠股就整行去掉。"""
    left = sim["gift"]["left"]
    out: list[Any] = []
    for p in positions or ():
        get = p.get if isinstance(p, dict) else lambda k, d=None, _p=p: getattr(_p, k, d)
        sym = str(get("symbol") or "").strip().upper()
        qty = float(get("qty") or 0.0)
        gift_q = left.get(sym, 0.0)
        if gift_q <= _QTY_TOL or qty <= 0 or str(get("sec_type") or "STK").strip().upper() != "STK":
            out.append(p)
            continue
        rest = qty - gift_q
        if rest <= _QTY_TOL:
            continue
        pd = dict(p) if isinstance(p, dict) else {k: get(k) for k in _POS_FIELDS if get(k) is not None}
        lots = [x for x in sim["open_lots"] if x["symbol"] == sym and x["sec_type"] == "STK" and x["direction"] == "long"]
        px = float(get("market_price") or 0.0)
        if px > EPS and abs(sum(float(x["qty"]) for x in lots) - rest) <= _QTY_TOL:
            # 券商均价混了赠股成本，剩下的按自己买入的价格算
            unreal = sum((px - float(x["price"])) * float(x["qty"]) - float(x["open_comm_usd"]) / float(x["fx_rate"]) for x in lots)
        else:
            unreal = float(get("unrealized_pnl") or 0.0) * rest / qty
        out.append(dict(pd, qty=rest, unrealized_pnl=unreal))
    return out


def gift_income_entries(report: dict[str, Any]) -> list[dict[str, Any]]:
    """卖赠股的净收款，按记账分录的形状给记账页汇总；只读，不入库。"""
    return [
        {
            "id": f"gift:{s['exec_id']}",
            "auto": True,
            "entry_date": s["trade_date"],
            "kind": "income",
            "category": "其他收入",
            "person_id": s["trader_id"],
            "symbol": s["symbol"],
            "currency": s["currency"],
            "fx_rate": float(s.get("fx_rate") or 1.0),
            "raw_amount": abs(s["amount_usd"]),
            "amount_usd": round(s["amount_usd"], 2),
            "note": f"卖出赠股 {s['qty']:g} 股 · 成交价 {float(s['price']):g}（已扣佣金）",
        }
        for s in report.get("gift_sales") or ()
    ]
