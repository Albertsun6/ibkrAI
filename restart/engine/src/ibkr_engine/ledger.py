"""每日交易账本与绩效归因统计（纯只读聚合，不下单、不访问 IBKR）。

基于实盘成交流水（按 perm_id 合并拆单）与每日净值记录，输出：
- 总览指标（今日/累计已实现盈亏、浮动盈亏、佣金、胜率、盈亏比、盈利因子、最大回撤、夏普）
- 按交易日聚合的盈亏日历与每日合并买卖明细
- 按股票代码的盈亏归因排行
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if num == num else None


def _merge_fills(fills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 (美股交易日, 股票代码, 买卖方向, perm_id/order_id) 合并拆单成交。"""
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in fills or []:
        if not isinstance(row, dict):
            continue
        day = str(row.get("us_session") or str(row.get("time_hkt") or "")[:10] or "未知日期")
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        side = str(row.get("side") or "").strip().upper()
        perm = row.get("perm_id")
        oid = row.get("ib_order_id")
        if perm not in (None, "", 0, "0"):
            key_id = f"perm:{perm}"
        elif oid not in (None, "", 0, "0"):
            key_id = f"oid:{oid}"
        else:
            key_id = f"exec:{row.get('exec_id') or row.get('time') or ''}"
        groups[(day, sym, side, key_id)].append(row)

    merged: list[dict[str, Any]] = []
    for (day, sym, side, _key_id), rows in groups.items():
        rows_sorted = sorted(rows, key=lambda r: str(r.get("time_sort") or r.get("time") or ""), reverse=True)
        total_qty = sum(abs(_num(r.get("qty")) or 0.0) for r in rows)
        notional = sum(abs(_num(r.get("qty")) or 0.0) * (_num(r.get("price")) or 0.0) for r in rows)
        avg_price = (notional / total_qty) if total_qty > 0 else (_num(rows_sorted[0].get("price")) or 0.0)
        proceeds = sum(_num(r.get("proceeds")) or 0.0 for r in rows)
        commission = sum(_num(r.get("commission")) or 0.0 for r in rows)
        realized = sum(_num(r.get("realized_pnl")) or 0.0 for r in rows)
        side_zh = "买入" if side in {"BOT", "BUY"} else ("卖出" if side in {"SLD", "SELL"} else str(rows_sorted[0].get("side_zh") or side))
        merged.append(
            {
                "date": day,
                "time_hkt": str(rows_sorted[0].get("time_hkt") or ""),
                "time_sort": str(rows_sorted[0].get("time_sort") or rows_sorted[0].get("time") or ""),
                "symbol": sym,
                "side": side,
                "side_zh": side_zh,
                "qty": round(total_qty, 4),
                "avg_price": round(avg_price, 4),
                "amount": round(notional, 2),
                "proceeds": round(proceeds, 2),
                "commission": round(commission, 4),
                "realized_pnl": round(realized, 2),
                "net_pnl": round(realized - commission, 2),
                "fill_count": len(rows),
                "source_zh": str(rows_sorted[0].get("source_zh") or ""),
                "perm_id": rows_sorted[0].get("perm_id"),
            }
        )

    merged.sort(key=lambda r: (r["date"], r["time_sort"]), reverse=True)
    return merged


def build_ledger(snapshot: dict[str, Any] | None) -> dict[str, Any]:
    snap = snapshot if isinstance(snapshot, dict) else {}
    fills = snap.get("fills") if isinstance(snap.get("fills"), list) else []
    pnl = snap.get("pnl") if isinstance(snap.get("pnl"), dict) else {}
    history = snap.get("history") if isinstance(snap.get("history"), dict) else {}

    trades = _merge_fills(fills)

    # 盈亏统计（针对已实现盈亏非 0 的平仓笔）
    closed = [t for t in trades if abs(t["realized_pnl"]) > 1e-6]
    wins = [t["realized_pnl"] for t in closed if t["realized_pnl"] > 0]
    losses = [t["realized_pnl"] for t in closed if t["realized_pnl"] < 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    win_rate_pct = round(len(wins) / len(closed) * 100.0, 1) if closed else None
    avg_win = round(gross_win / len(wins), 2) if wins else None
    avg_loss = round(-gross_loss / len(losses), 2) if losses else None
    profit_factor = round(gross_win / gross_loss, 2) if (gross_loss > 0 and gross_win > 0) else None
    payoff_ratio = round((avg_win / abs(avg_loss)), 2) if (avg_win and avg_loss and abs(avg_loss) > 0) else None

    total_realized = round(sum(t["realized_pnl"] for t in trades), 2)
    total_commission = round(sum(t["commission"] for t in trades), 2)
    net_realized = round(total_realized - total_commission, 2)
    buy_count = sum(1 for t in trades if t["side"] in {"BOT", "BUY"})
    sell_count = sum(1 for t in trades if t["side"] in {"SLD", "SELL"})

    # 按交易日聚合
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by_day[t["date"]].append(t)

    daily: list[dict[str, Any]] = []
    for day in sorted(by_day.keys(), reverse=True):
        day_trades = by_day[day]
        day_realized = round(sum(t["realized_pnl"] for t in day_trades), 2)
        day_comm = round(sum(t["commission"] for t in day_trades), 2)
        day_buy_amt = round(sum(t["amount"] for t in day_trades if t["side"] in {"BOT", "BUY"}), 2)
        day_sell_amt = round(sum(t["amount"] for t in day_trades if t["side"] in {"SLD", "SELL"}), 2)
        daily.append(
            {
                "date": day,
                "trade_count": len(day_trades),
                "buy_count": sum(1 for t in day_trades if t["side"] in {"BOT", "BUY"}),
                "sell_count": sum(1 for t in day_trades if t["side"] in {"SLD", "SELL"}),
                "buy_amount": day_buy_amt,
                "sell_amount": day_sell_amt,
                "realized_pnl": day_realized,
                "commission": day_comm,
                "net_pnl": round(day_realized - day_comm, 2),
                "trades": day_trades,
            }
        )

    # 按标的归因
    by_sym_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by_sym_map[t["symbol"]].append(t)

    by_symbol: list[dict[str, Any]] = []
    for sym, sym_trades in by_sym_map.items():
        b_qty = sum(t["qty"] for t in sym_trades if t["side"] in {"BOT", "BUY"})
        s_qty = sum(t["qty"] for t in sym_trades if t["side"] in {"SLD", "SELL"})
        b_amt = sum(t["amount"] for t in sym_trades if t["side"] in {"BOT", "BUY"})
        s_amt = sum(t["amount"] for t in sym_trades if t["side"] in {"SLD", "SELL"})
        s_real = round(sum(t["realized_pnl"] for t in sym_trades), 2)
        s_comm = round(sum(t["commission"] for t in sym_trades), 2)
        by_symbol.append(
            {
                "symbol": sym,
                "trade_count": len(sym_trades),
                "buy_qty": round(b_qty, 4),
                "sell_qty": round(s_qty, 4),
                "buy_amount": round(b_amt, 2),
                "sell_amount": round(s_amt, 2),
                "realized_pnl": s_real,
                "commission": s_comm,
                "net_pnl": round(s_real - s_comm, 2),
                "win_trades": sum(1 for t in sym_trades if t["realized_pnl"] > 1e-6),
                "loss_trades": sum(1 for t in sym_trades if t["realized_pnl"] < -1e-6),
            }
        )
    by_symbol.sort(key=lambda r: (abs(r["realized_pnl"]), r["buy_amount"] + r["sell_amount"]), reverse=True)

    # 回撤与夏普（复用 analytics / history）
    md = history.get("max_drawdown") if isinstance(history.get("max_drawdown"), dict) else {}
    sh = history.get("sharpe") if isinstance(history.get("sharpe"), dict) else {}
    max_dd_pct = round(float(md["pct"]) * 100.0, 2) if (md.get("ok") and _num(md.get("pct")) is not None) else None
    sharpe_val = round(float(sh["value"]), 2) if (sh.get("ok") and _num(sh.get("value")) is not None) else None

    daily_pnl_val = _num(pnl.get("daily"))
    daily_pct_raw = _num(pnl.get("daily_pct"))
    unrealized_val = _num(pnl.get("unrealized"))
    account_realized_val = _num(pnl.get("realized"))
    nav_val = _num(pnl.get("net_liquidation"))
    excess_liq_val = _num(pnl.get("excess_liquidity"))
    cushion_val = _num(pnl.get("cushion"))
    flex = snap.get("flex") if isinstance(snap.get("flex"), dict) else {}
    positions = snap.get("positions") if isinstance(snap.get("positions"), list) else []

    gap_usd = (
        round(account_realized_val - total_realized, 2)
        if account_realized_val is not None
        else None
    )
    has_gap = bool(gap_usd is not None and abs(gap_usd) >= 1.0)

    return {
        "ok": True,
        "summary": {
            "net_liquidation": round(nav_val, 2) if nav_val is not None else None,
            "daily_pnl": round(daily_pnl_val, 2) if daily_pnl_val is not None else None,
            "daily_pct": round(daily_pct_raw * 100.0, 2) if daily_pct_raw is not None else None,
            "unrealized_pnl": round(unrealized_val, 2) if unrealized_val is not None else None,
            "account_realized_pnl": round(account_realized_val, 2) if account_realized_val is not None else None,
            "excess_liquidity": round(excess_liq_val, 2) if excess_liq_val is not None else None,
            "cushion_pct": round(cushion_val * 100.0, 1) if cushion_val is not None else None,
            "position_count": len(positions),
            "total_realized_pnl": total_realized,
            "total_commission": total_commission,
            "net_realized_pnl": net_realized,
            "trade_count": len(trades),
            "raw_fill_count": len(fills),
            "buy_count": buy_count,
            "sell_count": sell_count,
            "closed_trades": len(closed),
            "win_trades": len(wins),
            "loss_trades": len(losses),
            "win_rate_pct": win_rate_pct,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "profit_factor": profit_factor,
            "payoff_ratio": payoff_ratio,
            "max_drawdown_pct": max_dd_pct,
            "sharpe": sharpe_val,
        },
        "reconcile": {
            "account_realized_pnl": round(account_realized_val, 2) if account_realized_val is not None else None,
            "fills_realized_pnl": total_realized,
            "gap_usd": gap_usd,
            "has_gap": has_gap,
            "flex_configured": bool(flex.get("configured")),
            "flex_has_token": bool(flex.get("has_token")),
            "flex_note": str(flex.get("note") or ""),
        },
        "daily": daily,
        "by_symbol": by_symbol,
        "trades": trades,
        "raw_fills": fills,
    }
