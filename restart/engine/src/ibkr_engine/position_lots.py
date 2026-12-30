"""把券商持仓按未平的成交批次分给归属人，供报告的「未实现」用。金额都是持仓原币，换美元由报告做。"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

DEFAULT_FX = {"USD": 1.0, "HKD": 0.1282}
QTY_TOL = 1e-6
PENDING_REASON = "成交和持仓数量对不上"


def latest_fx_rates(fills: Iterable[dict[str, Any]]) -> dict[str, float]:
    """每种货币最近一次成交的汇率。没有真实汇率的货币不在里面，页面显示「--」，不当 1。"""
    rates = dict(DEFAULT_FX)
    foreign = [f for f in fills if f["currency"] != "USD"]
    for f in sorted(foreign, key=lambda x: str(x.get("utc_ts") or "")):
        fx = float(f.get("fx_rate") or 0.0)
        if fx > 0 and fx not in (1.0, DEFAULT_FX.get(f["currency"])):  # 这两个是没有汇率时填的
            rates[f["currency"]] = fx
    return rates


def known_fx_rates(raw_rows: Iterable[Any]) -> dict[str, float]:
    """从成交原始行取每种货币最近的真实汇率。"""
    return latest_fx_rates(
        {"currency": str(r["currency"] or "USD").strip().upper() or "USD", "fx_rate": r["fx_rate_to_base"], "utc_ts": r["exec_time"]}
        for r in map(dict, raw_rows)
        if "fx_rate_to_base" in r and "currency" in r and "exec_time" in r
    )


def stored_fx_rates(conn: Any) -> dict[str, float]:
    return known_fx_rates(conn.execute("SELECT currency, fx_rate_to_base, exec_time FROM observed_executions WHERE currency NOT IN ('', 'USD')"))


def fill_fx_rate(currency: str, rate: Any, known: dict[str, float]) -> float:
    """一笔成交换美元的汇率。还没对账的成交没有汇率（存的是 1），用这种货币最近一次的真实汇率。"""
    if currency == "USD":
        return 1.0
    try:
        fx = float(rate or 0.0)
    except (TypeError, ValueError):
        fx = 0.0
    return fx if fx > 0 and abs(fx - 1.0) > 1e-9 else known.get(currency, 1.0)


def split_position(
    pos: dict[str, Any],
    lots: list[dict[str, Any]],
    *,
    live_cost: float,
    override_owner: str,
    fallback_owner: str,
    manual_acks: Iterable[tuple[str, str]],
) -> tuple[list[dict[str, Any]], str]:
    """返回（按归属和批次切开的持仓, 待核原因）。

    批次比持仓多，或按批次算剩下的股数几乎没成本（多半拆过股），就不硬配：整笔用券商的数量和成本。
    批次比持仓少但说得通（更早的买入没导入），多出来的部分归默认归属，数字照旧，只标待核。
    """
    raw_qty = float(pos["qty"])
    qty = abs(raw_qty)
    long_ = raw_qty > 0
    px = float(pos.get("market_price") or 0.0)
    unreal = float(pos.get("unrealized_pnl") or 0.0)
    is_stock = pos["sec_type"] == "STK"
    mult = 1.0 if is_stock else (float(pos.get("multiplier") or 1.0) or 1.0)

    def from_position(owner: str, part: float) -> dict[str, Any]:
        return {"trader_id": owner, "qty": part, "cost": live_cost, "unreal": unreal * (part / qty), "exec_id": "", "trade_date": "", "has_unmatched": True}

    if not lots:
        return [from_position(fallback_owner, qty)], ""
    same = [x for x in lots if x["direction"] == ("long" if long_ else "short")]
    gap = qty - sum(float(x["qty"]) for x in same)
    rest_cost = live_cost * qty - sum(float(x["qty"]) * float(x["price"]) for x in same)
    if not same or gap < -QTY_TOL or (gap > QTY_TOL and rest_cost < 0.05 * live_cost * gap):
        owners = {x["trader_id"] for x in lots}
        owner = override_owner or (owners.pop() if len(owners) == 1 else fallback_owner)
        return [from_position(owner, qty)], PENDING_REASON

    slices: list[dict[str, Any]] = []
    for lot in same:
        part = float(lot["qty"])
        if px > 0 and (str(lot.get("account") or "default"), pos["contract_key"]) in manual_acks:
            lot_mult = 1.0 if is_stock else float(lot.get("multiplier") or mult)
            diff = px - float(lot["price"])
            lot_unreal = (diff if long_ else -diff) * part * lot_mult - float(lot.get("open_comm_usd") or 0.0) / float(lot.get("fx_rate") or 1.0)
        else:
            lot_unreal = unreal * (part / qty)
        slices.append(
            {
                "trader_id": lot["trader_id"], "qty": part, "cost": float(lot["price"]), "unreal": lot_unreal,
                "exec_id": lot["exec_id"], "trade_date": lot["trade_date"],
                "owner_conflict": bool(lot.get("owner_conflict")), "conflict_reason": str(lot.get("conflict_reason") or ""),
            }
        )
    if gap <= QTY_TOL:
        return slices, ""
    return [*slices, from_position(fallback_owner, gap)], PENDING_REASON
