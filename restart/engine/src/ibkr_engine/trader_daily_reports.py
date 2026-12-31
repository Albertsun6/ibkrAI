"""多归属分账报告按日统计、区间交易量增强与 daily.csv 导出（ADR-0024）。"""

from __future__ import annotations

import csv
import io
from typing import Any

from ibkr_engine.atomic_json import safe_csv_cell

_VOLUME_KEYS: tuple[str, ...] = (
    "first_active_date",
    "last_active_date",
    "active_days",
    "order_count",
    "raw_fill_count",
    "buy_qty",
    "sell_qty",
    "total_qty",
    "buy_notional_usd",
    "sell_notional_usd",
    "total_notional_usd",
    "total_comm_usd",
)


def _is_non_cash_fill(fill: dict[str, Any]) -> bool:
    return str(fill.get("sec_type") or "").upper() != "CASH"


def _raw_fill_count(fill: dict[str, Any]) -> int:
    fc = fill.get("fill_count")
    if fc is not None:
        return max(1, int(fc))
    eids = fill.get("exec_ids")
    if isinstance(eids, (list, tuple)) and eids:
        return len(eids)
    return 1


def _order_dedup_key(fill: dict[str, Any]) -> str:
    raw_k = str(fill.get("raw_order_key") or "").strip()
    if raw_k:
        return raw_k
    return str(fill.get("order_key") or "").strip()


def _fmt_csv_qty(val: float) -> str:
    s = f"{float(val or 0.0):.6f}".rstrip("0").rstrip(".")
    return s if s and s != "-0" else "0"


def _compute_volume_stats(fills: list[dict[str, Any]]) -> dict[str, Any]:
    dates: set[str] = set()
    order_keys: set[str] = set()
    raw_fill_count = 0
    buy_qty = 0.0
    sell_qty = 0.0
    buy_notional = 0.0
    sell_notional = 0.0
    total_comm = 0.0

    for idx, f in enumerate(fills):
        td = str(f.get("trade_date") or "")[:10]
        if td:
            dates.add(td)
        ok = _order_dedup_key(f) or f"__row_{idx}"
        order_keys.add(ok)
        raw_fill_count += _raw_fill_count(f)
        qty = abs(float(f.get("qty") or 0.0))
        notional = abs(float(f.get("amount_usd") or 0.0))
        side = str(f.get("side") or "").upper()
        if side == "BOT":
            buy_qty += qty
            buy_notional += notional
        else:
            sell_qty += qty
            sell_notional += notional
        total_comm += abs(float(f.get("comm_usd") or 0.0))

    sorted_dates = sorted(dates)
    return {
        "first_active_date": sorted_dates[0] if sorted_dates else "",
        "last_active_date": sorted_dates[-1] if sorted_dates else "",
        "active_days": len(sorted_dates),
        "order_count": len(order_keys),
        "raw_fill_count": raw_fill_count,
        "buy_qty": round(buy_qty, 6),
        "sell_qty": round(sell_qty, 6),
        "total_qty": round(buy_qty + sell_qty, 6),
        "buy_notional_usd": round(buy_notional, 2),
        "sell_notional_usd": round(sell_notional, 2),
        "total_notional_usd": round(buy_notional + sell_notional, 2),
        "total_comm_usd": round(total_comm, 2),
    }


def _format_symbols_summary(symbols: list[str]) -> str:
    if not symbols:
        return ""
    if len(symbols) <= 3:
        return " · ".join(symbols)
    return f"{' · '.join(symbols[:3])} +{len(symbols) - 3}"


def enrich_cards_and_build_daily(
    *,
    cards: dict[str, dict[str, Any]],
    owners_out: list[dict[str, Any]],
    win_fills_all: list[dict[str, Any]],
    view_fills: list[dict[str, Any]],
    view_rts: list[dict[str, Any]],
    view_borrows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """补齐 cards / owners_out 的区间交易量指标，并返回 (by_day 降序列表, 同源未舍入合计 daily_totals)。"""
    stock_fills_all = [f for f in win_fills_all if _is_non_cash_fill(f)]
    stock_view_fills = [f for f in view_fills if _is_non_cash_fill(f)]

    for tid, card in cards.items():
        subset = stock_fills_all if tid == "all" else [f for f in stock_fills_all if f.get("trader_id") == tid]
        card.update(_compute_volume_stats(subset))

    for owner_row in owners_out:
        tid = str(owner_row.get("trader_id") or owner_row.get("id") or "")
        card = cards.get(tid)
        if card is not None:
            for k in _VOLUME_KEYS:
                owner_row[k] = card[k]

    day_buckets: dict[str, dict[str, Any]] = {}
    all_order_keys: set[str] = set()
    all_syms: set[str] = set()
    tot_raw = 0
    tot_closed = 0
    tot_bqty = 0.0
    tot_sqty = 0.0
    tot_bnot = 0.0
    tot_snot = 0.0
    tot_comm = 0.0
    tot_bf = 0.0
    tot_trade_pnl = 0.0

    def _ensure_day(td: str) -> dict[str, Any]:
        return day_buckets.setdefault(
            td,
            {
                "trade_date": td,
                "order_keys": set(),
                "raw_fill_count": 0,
                "closed_count": 0,
                "buy_qty": 0.0,
                "sell_qty": 0.0,
                "buy_notional_usd": 0.0,
                "sell_notional_usd": 0.0,
                "comm_usd": 0.0,
                "borrow_fee_usd": 0.0,
                "trade_net_pnl_usd": 0.0,
                "symbols_set": set(),
            },
        )

    for idx, f in enumerate(stock_view_fills):
        td = str(f.get("trade_date") or "")[:10]
        if not td:
            continue
        b = _ensure_day(td)
        ok = _order_dedup_key(f) or f"__vrow_{idx}"
        b["order_keys"].add(ok)
        all_order_keys.add(ok)
        rfc = _raw_fill_count(f)
        b["raw_fill_count"] += rfc
        tot_raw += rfc
        qty = abs(float(f.get("qty") or 0.0))
        notional = abs(float(f.get("amount_usd") or 0.0))
        if str(f.get("side") or "").upper() == "BOT":
            b["buy_qty"] += qty
            b["buy_notional_usd"] += notional
            tot_bqty += qty
            tot_bnot += notional
        else:
            b["sell_qty"] += qty
            b["sell_notional_usd"] += notional
            tot_sqty += qty
            tot_snot += notional
        c = abs(float(f.get("comm_usd") or 0.0))
        b["comm_usd"] += c
        tot_comm += c
        sym = str(f.get("symbol") or "").strip().upper()
        if sym:
            b["symbols_set"].add(sym)
            all_syms.add(sym)

    for rt in view_rts:
        td = str(rt.get("trade_date") or "")[:10]
        if not td:
            continue
        b = _ensure_day(td)
        b["closed_count"] += 1
        tot_closed += 1
        val = float(rt.get("net_pnl_usd") or 0.0)
        b["trade_net_pnl_usd"] += val
        tot_trade_pnl += val
        sym = str(rt.get("symbol") or "").strip().upper()
        if sym:
            b["symbols_set"].add(sym)
            all_syms.add(sym)

    # 借券费独立展示，仅附着到已有交易日且不混入股票已实现净盈亏（与顶栏 trade_net_pnl_usd 严密同口径）
    for bf in view_borrows:
        fee = float(bf.get("fee_usd") or 0.0)
        tot_bf += fee
        td = str(bf.get("value_date") or "")[:10]
        if td and td in day_buckets:
            day_buckets[td]["borrow_fee_usd"] += fee

    # 先按时间正序累计未舍入股票已实现盈亏，再降序输出（最新日期在前）
    sorted_dates = sorted(day_buckets.keys())
    by_day: list[dict[str, Any]] = []
    running_cum = 0.0
    for td in sorted_dates:
        b = day_buckets[td]
        day_net = b["trade_net_pnl_usd"]
        running_cum += day_net
        syms = sorted(b["symbols_set"])
        by_day.append(
            {
                "trade_date": td,
                "order_count": len(b["order_keys"]),
                "raw_fill_count": b["raw_fill_count"],
                "closed_count": b["closed_count"],
                "buy_qty": round(b["buy_qty"], 6),
                "sell_qty": round(b["sell_qty"], 6),
                "total_qty": round(b["buy_qty"] + b["sell_qty"], 6),
                "buy_notional_usd": round(b["buy_notional_usd"], 2),
                "sell_notional_usd": round(b["sell_notional_usd"], 2),
                "total_notional_usd": round(b["buy_notional_usd"] + b["sell_notional_usd"], 2),
                "comm_usd": round(b["comm_usd"], 2),
                "borrow_fee_usd": round(b["borrow_fee_usd"], 2),
                "net_pnl_usd": round(day_net, 2),
                "cum_net_pnl_usd": round(running_cum, 2),
                "symbols": syms,
                "symbols_summary": _format_symbols_summary(syms),
            }
        )

    by_day.sort(key=lambda r: r["trade_date"], reverse=True)
    daily_totals = {
        "active_days": len(sorted_dates),
        "first_active_date": sorted_dates[0] if sorted_dates else "",
        "last_active_date": sorted_dates[-1] if sorted_dates else "",
        "order_count": len(all_order_keys),
        "raw_fill_count": tot_raw,
        "closed_count": tot_closed,
        "buy_qty": round(tot_bqty, 6),
        "sell_qty": round(tot_sqty, 6),
        "total_qty": round(tot_bqty + tot_sqty, 6),
        "buy_notional_usd": round(tot_bnot, 2),
        "sell_notional_usd": round(tot_snot, 2),
        "total_notional_usd": round(tot_bnot + tot_snot, 2),
        "comm_usd": round(tot_comm, 2),
        "borrow_fee_usd": round(tot_bf, 2),
        "net_pnl_usd": round(tot_trade_pnl, 2),
        "cum_net_pnl_usd": round(running_cum, 2),
        "symbol_count": len(all_syms),
    }
    return by_day, daily_totals


def export_daily_csv(report: dict[str, Any]) -> str:
    """导出「按日」统计视图 CSV（通用支持全部/单归属，消费同源 daily_totals，含防注入与 Excel UTF-8 BOM）。"""
    buf = io.StringIO()
    writer = csv.writer(buf)
    active_tid = str(report.get("active_trader") or "all")
    cards = report.get("cards") or {}
    if active_tid == "all":
        owner_label = "全部归属"
    else:
        owner_label = str((cards.get(active_tid) or {}).get("name") or active_tid)

    writer.writerow(
        [
            "编号",
            "归属范围",
            "美东交易日",
            "委托笔数",
            "底层拆单",
            "平仓闭环",
            "买入股数",
            "卖出股数",
            "总股数",
            "买入成交额(USD)",
            "卖出成交额(USD)",
            "总成交额(USD)",
            "佣金(USD)",
            "借券费(USD)",
            "当日盈亏(USD)",
            "累计盈亏(USD)",
            "交易股票",
        ]
    )
    rows = list(report.get("by_day") or [])
    for r in rows:
        row = [
            r.get("no", ""),
            owner_label,
            r.get("trade_date", ""),
            int(r.get("order_count") or 0),
            int(r.get("raw_fill_count") or 0),
            int(r.get("closed_count") or 0),
            _fmt_csv_qty(float(r.get("buy_qty") or 0.0)),
            _fmt_csv_qty(float(r.get("sell_qty") or 0.0)),
            _fmt_csv_qty(float(r.get("total_qty") or 0.0)),
            f"{float(r.get('buy_notional_usd') or 0.0):.2f}",
            f"{float(r.get('sell_notional_usd') or 0.0):.2f}",
            f"{float(r.get('total_notional_usd') or 0.0):.2f}",
            f"{float(r.get('comm_usd') or 0.0):.2f}",
            f"{float(r.get('borrow_fee_usd') or 0.0):.2f}",
            f"{float(r.get('net_pnl_usd') or 0.0):.2f}",
            f"{float(r.get('cum_net_pnl_usd') or 0.0):.2f}",
            r.get("symbols_summary", ""),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])

    if rows:
        tot = report.get("daily_totals")
        if isinstance(tot, dict) and tot:
            days_cnt = int(tot.get("active_days") or len(rows))
            first_d = str(tot.get("first_active_date") or "")
            last_d = str(tot.get("last_active_date") or "")
            span_lbl = f" · {first_d} ~ {last_d}" if (first_d and last_d) else ""
            tot_row = [
                "",
                owner_label,
                f"合计（{days_cnt} 日{span_lbl}）",
                int(tot.get("order_count") or 0),
                int(tot.get("raw_fill_count") or 0),
                int(tot.get("closed_count") or 0),
                _fmt_csv_qty(float(tot.get("buy_qty") or 0.0)),
                _fmt_csv_qty(float(tot.get("sell_qty") or 0.0)),
                _fmt_csv_qty(float(tot.get("total_qty") or 0.0)),
                f"{float(tot.get('buy_notional_usd') or 0.0):.2f}",
                f"{float(tot.get('sell_notional_usd') or 0.0):.2f}",
                f"{float(tot.get('total_notional_usd') or 0.0):.2f}",
                f"{float(tot.get('comm_usd') or 0.0):.2f}",
                f"{float(tot.get('borrow_fee_usd') or 0.0):.2f}",
                f"{float(tot.get('net_pnl_usd') or 0.0):.2f}",
                f"{float(tot.get('cum_net_pnl_usd') or 0.0):.2f}",
                f"{int(tot.get('symbol_count') or 0)} 个标的",
            ]
        else:
            dates_sorted = sorted(str(r.get("trade_date") or "") for r in rows if r.get("trade_date"))
            span_lbl = f" · {dates_sorted[0]} ~ {dates_sorted[-1]}" if dates_sorted else ""
            tot_bqty = sum(float(r.get("buy_qty") or 0.0) for r in rows)
            tot_sqty = sum(float(r.get("sell_qty") or 0.0) for r in rows)
            tot_bnot = sum(float(r.get("buy_notional_usd") or 0.0) for r in rows)
            tot_snot = sum(float(r.get("sell_notional_usd") or 0.0) for r in rows)
            tot_pnl = sum(float(r.get("net_pnl_usd") or 0.0) for r in rows)
            all_syms = sorted({s for r in rows for s in (r.get("symbols") or [])})
            tot_row = [
                "",
                owner_label,
                f"合计（{len(rows)} 日{span_lbl}）",
                sum(int(r.get("order_count") or 0) for r in rows),
                sum(int(r.get("raw_fill_count") or 0) for r in rows),
                sum(int(r.get("closed_count") or 0) for r in rows),
                _fmt_csv_qty(tot_bqty),
                _fmt_csv_qty(tot_sqty),
                _fmt_csv_qty(tot_bqty + tot_sqty),
                f"{tot_bnot:.2f}",
                f"{tot_snot:.2f}",
                f"{(tot_bnot + tot_snot):.2f}",
                f"{sum(float(r.get('comm_usd') or 0.0) for r in rows):.2f}",
                f"{sum(float(r.get('borrow_fee_usd') or 0.0) for r in rows):.2f}",
                f"{tot_pnl:.2f}",
                f"{tot_pnl:.2f}",
                f"{len(all_syms)} 个标的",
            ]
        writer.writerow([safe_csv_cell(x) for x in tot_row])
    return "\ufeff" + buf.getvalue()
