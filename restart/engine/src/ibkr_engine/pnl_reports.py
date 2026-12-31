"""盈亏报告、标的归因与命名操作报告核心引擎（严格只读、全精度计算、原币分加、严格按券商订单 ID 合并）。

核心口径：
1. 默认显示「近一周」：截至最新完整日度绩效日，向前取含截止日在内的连续 7 个自然日。
2. 账户收益率（TWR）：基于 Flex daily_nav + daily_cash_flow 日频链乘；休市无估值无流量显示「—」，
   有流量缺估值或缺少首日前基准日时显示「数据不足」。
3. 已实现盈亏：取 IBKR 逐笔成交 realized_pnl，以 UTC 成交日期归集，按原币（USD/HKD 等）分别加总，
   沿用券商费用口径不重复扣佣，全程保留原始精度；佣金与配对价差单独分列展示。
4. 订单合并：同一账户内仅按可核实券商订单标识（perm_id / ib_order_id）合并；同秒/同价/同标的
   绝不替代订单标识；无有效订单标识逐笔独立展示。跨 UTC 日期成交时，每日行只汇总当天部分。
5. 命名操作报告：同一成交可入多份报告、单报告内按 exec_id 去重；部分选中订单时显示「已选 X / Y 笔」，
   仅汇总已选成交；不套用账户 TWR。
"""

from __future__ import annotations

import csv
import io
import math
import threading
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ibkr_engine.atomic_json import safe_csv_cell

from ibkr_engine.fill_notices import exec_family
from ibkr_engine.lot_pairing import compute_lot_pairings, contract_key_for_fill, option_under_stock, validate_and_preview_manual_pairing

_PAIRING_CACHE_LOCK = threading.Lock()
_PAIRING_CACHE: OrderedDict[tuple, tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[date]]] = OrderedDict()
_PAIRING_CACHE_MAX = 4


def _resolve_fills_and_pairings(
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    cache_key: tuple | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[date]]:
    if cache_key is not None:
        with _PAIRING_CACHE_LOCK:
            hit = _PAIRING_CACHE.get(cache_key)
            if hit is not None:
                _PAIRING_CACHE.move_to_end(cache_key)
                return hit
    fills = _normalize_all_fills(list(raw_executions or []))
    pairing_map = compute_lot_pairings(fills, manual_pairings, manual_match_groups=manual_match_groups)
    fill_days = sorted({d for d in (_parse_iso_date(f["utc_date"]) for f in fills) if d is not None})
    result = (fills, pairing_map, fill_days)
    if cache_key is not None:
        with _PAIRING_CACHE_LOCK:
            _PAIRING_CACHE[cache_key] = result
            _PAIRING_CACHE.move_to_end(cache_key)
            while len(_PAIRING_CACHE) > _PAIRING_CACHE_MAX:
                _PAIRING_CACHE.popitem(last=False)
    return result


def _num(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        n = float(val)
    except (TypeError, ValueError):
        return None
    return n if n == n else None


def _parse_iso_date(raw: str | None) -> date | None:
    text = str(raw or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_utc_dt(row: dict[str, Any]) -> datetime | None:
    for key in ("exec_time", "time_sort", "time", "at"):
        raw = str(row.get(key) or "").strip()
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _compute_order_key(
    acct: str, perm_id: int, ib_order_id: int, exec_id: str,
    *, contract_key: str = "", side: str = "", trade_date: str = "", client_tag: str = "",
) -> tuple[str, str, bool]:
    scope = f"{acct}|{contract_key}|{side}" if contract_key else acct
    if perm_id > 0:
        return f"{scope}|perm:{perm_id}", str(perm_id), True
    if ib_order_id > 0 and trade_date:
        return f"{scope}|oid:{trade_date}:{client_tag}{ib_order_id}", str(ib_order_id), True
    return f"{scope}|exec:{exec_family(exec_id) or exec_id}", "", False


def _normalize_fill(raw: Any) -> dict[str, Any] | None:
    row = dict(raw) if not isinstance(raw, dict) else raw
    exec_id = str(row.get("exec_id") or "").strip()
    symbol = str(row.get("symbol") or "").strip().upper()
    if not exec_id or not symbol:
        return None
    sec_type = str(row.get("sec_type") or "STK").strip().upper() or "STK"
    if sec_type == "CASH":
        return None
    dt_utc = _parse_utc_dt(row)
    utc_date = dt_utc.date().isoformat() if dt_utc else str(row.get("us_session") or "")[:10]
    from ibkr_engine.us_session import equity_trade_date

    us_trade_date = (
        str(row.get("trade_date") or "").strip()[:10]
        or (equity_trade_date(dt_utc).isoformat() if dt_utc else str(row.get("us_session") or "")[:10])
    )
    utc_time = dt_utc.strftime("%H:%M:%S") if dt_utc else ""
    utc_ts = dt_utc.isoformat() if dt_utc else ""
    side_raw = str(row.get("side") or "").strip().upper()
    side = "BOT" if side_raw in {"BOT", "BUY"} else ("SLD" if side_raw in {"SLD", "SELL"} else side_raw)
    side_zh = "买入" if side == "BOT" else ("卖出" if side == "SLD" else side)
    split = (_num(row.get("split_factor")) or 1.0) if sec_type == "STK" else 1.0
    qty, price = abs(_num(row.get("qty")) or 0.0) * split, (_num(row.get("price")) or 0.0) / split
    rpnl = _num(row.get("realized_pnl"))
    comm_raw = _num(row.get("commission"))
    comm = abs(comm_raw) if comm_raw is not None else None
    ccy = str(row.get("currency") or "USD").strip().upper() or "USD"
    mult = _num(row.get("multiplier")) or 1.0
    acct = str(row.get("account_masked") or row.get("account") or "").strip() or "default"
    perm_id, ib_order_id, con_id = int(row.get("perm_id") or 0), int(row.get("ib_order_id") or 0), int(row.get("con_id") or 0)
    cid_val, cknown = int(row.get("client_id") or 0), bool(int(row.get("client_known") or 0))
    oref = str(row.get("order_ref") or "").strip().lower()
    ctag = f"c{cid_val}:" if (cknown and cid_val > 0 and oref != "flex") else ""
    contract_desc = str(row.get("contract_desc") or "").strip()
    symbol, contract_desc = option_under_stock(sec_type, symbol, contract_desc)
    ck = contract_key_for_fill({"symbol": symbol, "sec_type": sec_type, "currency": ccy, "con_id": con_id, "contract_desc": contract_desc or symbol})
    exec_dt_utc = _parse_utc_dt({k: row.get(k) for k in ("exec_time", "time_sort", "time")})
    order_date = (
        str(row.get("trade_date") or "").strip()[:10]
        or (equity_trade_date(exec_dt_utc).isoformat() if exec_dt_utc else str(row.get("us_session") or "")[:10])
    )
    order_key, order_id_label, has_order_id = _compute_order_key(acct, perm_id, ib_order_id, exec_id, contract_key=ck, side=side, trade_date=order_date, client_tag=ctag)

    return {
        "exec_id": exec_id, "account": acct, "symbol": symbol, "sec_type": sec_type, "con_id": con_id, "contract_key": ck,
        "contract_desc": contract_desc or (f"{symbol} ({sec_type})" if sec_type != "STK" else symbol),
        "side": side, "side_zh": side_zh, "qty": qty, "price": price, "split_factor": split, "realized_pnl": rpnl, "commission": comm,
        "currency": ccy, "multiplier": mult, "utc_date": utc_date, "trade_date": us_trade_date, "order_date": order_date, "utc_time": utc_time, "utc_ts": utc_ts,
        "perm_id": perm_id, "ib_order_id": ib_order_id, "client_id": cid_val, "client_known": cknown, "client_tag": ctag,
        "order_key": order_key, "order_id_label": order_id_label, "has_order_id": has_order_id, "exchange": str(row.get("exchange") or ""),
    }


def _normalize_all_fills(raw_executions: list[Any]) -> list[dict[str, Any]]:
    """标准化全量成交，并在单账户场景下自动对齐 Flex 缺省账户与同单 perm_id/ib_order_id。"""
    fills = [f for f in (_normalize_fill(r) for r in (raw_executions or [])) if f is not None]
    if not fills:
        return fills

    # 1. 单账户场景下，将历史 Flex 导入的无账户成交（"default"）对齐到唯一实盘脱敏账户，保证跨源配对连通；
    #    若存在多个显式账户（如 A1 / A2），严格保持各账户独立隔离。
    explicit_accts = {f["account"] for f in fills if f["account"] and f["account"] != "default"}
    if len(explicit_accts) == 1:
        sole_acct = next(iter(explicit_accts))
        for f in fills:
            if f["account"] == "default":
                f["account"] = sole_acct

    # 2. 同账户同合约同方向同日内若实盘回报同时携带 perm_id 与 ib_order_id，建立唯一映射供 Flex 同单拆单复用
    oid_td: dict[tuple[str, str, str, str, int], set[int]] = defaultdict(set)
    oid_utc: dict[tuple[str, str, str, str, int], set[int]] = defaultdict(set)
    oid_cids: dict[tuple[str, str, str, str, int], set[int]] = defaultdict(set)
    for f in fills:
        if f["perm_id"] > 0 and f["ib_order_id"] > 0:
            if f["order_date"]:
                k_td = (f["account"], f["contract_key"], f["side"], f["order_date"], f["ib_order_id"])
                oid_td[k_td].add(f["perm_id"])
                if f.get("client_known") and int(f.get("client_id") or 0) > 0:
                    oid_cids[k_td].add(int(f["client_id"]))

    for f in fills:
        eff_perm = f["perm_id"]
        if eff_perm <= 0 and f["ib_order_id"] > 0 and f["order_date"]:
            k_td = (f["account"], f["contract_key"], f["side"], f["order_date"], f["ib_order_id"])
            mapped = oid_td.get(k_td)
            fcid = int(f.get("client_id") or 0) if f.get("client_known") else 0
            known_cids = oid_cids.get(k_td) or set()
            cid_ok = (fcid <= 0) or (not known_cids) or (fcid in known_cids)
            if mapped and len(mapped) == 1 and cid_ok:
                eff_perm = next(iter(mapped))
        okey, olabel, has_oid = _compute_order_key(f["account"], eff_perm, f["ib_order_id"], f["exec_id"], contract_key=f["contract_key"], side=f["side"], trade_date=f["order_date"], client_tag=str(f.get("client_tag") or ""))
        f["order_key"], f["order_id_label"], f["has_order_id"] = okey, olabel, has_oid

    return fills


def _sum_by_ccy(fills: list[dict[str, Any]], field: str = "realized_pnl") -> dict[str, float]:
    totals: dict[str, float] = {}
    for f in fills:
        val = f.get(field)
        if val is None:
            continue
        ccy = f["currency"]
        totals[ccy] = totals.get(ccy, 0.0) + float(val)
    return {k: totals[k] for k in sorted(totals.keys())}


def _sum_spread_by_ccy(fills: list[dict[str, Any]], pairing_map: dict[str, dict[str, Any]]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for f in fills:
        p = pairing_map.get(f["exec_id"])
        if not p or p.get("spread_pnl_total") is None:
            continue
        ccy = f["currency"]
        totals[ccy] = totals.get(ccy, 0.0) + float(p["spread_pnl_total"])
    return {k: totals[k] for k in sorted(totals.keys())}


def _summarize_fill_pairing(pinfo: dict[str, Any] | None) -> dict[str, Any]:
    if not pinfo:
        return {
            "role": "open",
            "open_qty": 0.0,
            "close_qty": 0.0,
            "remaining_open_qty": 0.0,
            "unmatched_close_qty": 0.0,
            "needs_review": False,
            "review_reason": "",
            "has_manual": False,
            "spread_pnl_total": None,
            "close_pairings": [],
            "open_pairings": [],
        }
    return {
        "role": pinfo["role"],
        "open_qty": pinfo["open_qty"],
        "close_qty": pinfo["close_qty"],
        "remaining_open_qty": pinfo["remaining_open_qty"],
        "unmatched_close_qty": pinfo["unmatched_close_qty"],
        "needs_review": pinfo["needs_review"],
        "review_reason": pinfo["review_reason"],
        "has_manual": pinfo["has_manual"],
        "spread_pnl_total": pinfo["spread_pnl_total"],
        "close_pairings": pinfo["close_pairings"],
        "open_pairings": pinfo["open_pairings"],
    }


def _merge_orders_for_fills(
    fills: list[dict[str, Any]],
    *,
    report_map: dict[str, list[dict[str, Any]]] | None = None,
    total_order_counts: dict[str, int] | None = None,
    pairing_map: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """严格按 broker order_key 合并订单（保留全精度，最后显示再舍入）。"""
    rmap = report_map or {}
    pmap = pairing_map or {}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in fills:
        groups[f["order_key"]].append(f)

    orders: list[dict[str, Any]] = []
    for okey, items in groups.items():
        items_sorted = sorted(items, key=lambda x: (x["utc_ts"], x["exec_id"]))
        first = items_sorted[0]
        last = items_sorted[-1]
        total_qty = sum(x["qty"] for x in items_sorted)
        raw_px_notional = sum(x["qty"] * x["price"] for x in items_sorted)
        avg_price = (raw_px_notional / total_qty) if total_qty > 0 else first["price"]
        contract_notional = sum(x["qty"] * x["price"] * float(x.get("multiplier") or 1.0) for x in items_sorted)

        has_any_rpnl = any(x["realized_pnl"] is not None for x in items_sorted)
        realized_sum = (
            sum(float(x["realized_pnl"]) for x in items_sorted if x["realized_pnl"] is not None)
            if has_any_rpnl
            else None
        )
        has_any_comm = any(x.get("commission") is not None for x in items_sorted)
        comm_sum = (
            sum(float(x["commission"]) for x in items_sorted if x.get("commission") is not None)
            if has_any_comm
            else None
        )

        t0 = first["utc_time"]
        t1 = last["utc_time"]
        time_label = t0 if (not t1 or t0 == t1) else f"{t0}–{t1}"

        enriched_fills = []
        has_any_spread = False
        spread_sum = 0.0
        has_manual = False
        needs_review = False
        close_qty_sum = 0.0
        for x in items_sorted:
            ef = dict(x)
            ef["reports"] = rmap.get(x["exec_id"], [])
            p_sum = _summarize_fill_pairing(pmap.get(x["exec_id"]))
            ef["pairing"] = p_sum
            if p_sum["spread_pnl_total"] is not None:
                has_any_spread = True
                spread_sum += float(p_sum["spread_pnl_total"])
            if p_sum["has_manual"]:
                has_manual = True
            if p_sum["needs_review"]:
                needs_review = True
            close_qty_sum += float(p_sum["close_qty"] or 0.0)
            enriched_fills.append(ef)

        total_in_order = (total_order_counts or {}).get(okey, len(items_sorted))
        orders.append(
            {
                "order_key": okey,
                "order_id_label": first["order_id_label"],
                "has_order_id": first["has_order_id"],
                "utc_date": first["utc_date"],
                "time_label": time_label,
                "sort_ts": last["utc_ts"],
                "symbol": first["symbol"],
                "sec_type": first["sec_type"],
                "contract_desc": first["contract_desc"],
                "side": first["side"],
                "side_zh": first["side_zh"],
                "qty": total_qty,
                "avg_price": avg_price,
                "notional": contract_notional,
                "currency": first["currency"],
                "realized_pnl": realized_sum,
                "commission": comm_sum,
                "spread_pnl_total": spread_sum if has_any_spread else None,
                "close_qty": close_qty_sum,
                "has_manual": has_manual,
                "needs_review": needs_review,
                "fill_count": len(items_sorted),
                "total_order_fills": total_in_order,
                "is_partial_selection": len(items_sorted) < total_in_order,
                "exec_ids": [x["exec_id"] for x in items_sorted],
                "fills": enriched_fills,
            }
        )

    orders.sort(key=lambda o: (o["sort_ts"], o["order_key"]), reverse=True)
    return orders


def _build_trade_stats(
    orders: list[dict[str, Any]],
    fills: list[dict[str, Any]],
    pairing_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """计算区间或操作报告内的平仓胜率、按原币分列的盈亏比/盈利因子及待核对配对计数。"""
    closed_orders = [
        o for o in orders if o.get("realized_pnl") is not None and abs(float(o["realized_pnl"])) > 1e-9
    ]
    win_orders = [o for o in closed_orders if float(o["realized_pnl"]) > 0]
    loss_orders = [o for o in closed_orders if float(o["realized_pnl"]) < 0]
    win_rate_pct = round(len(win_orders) / len(closed_orders) * 100.0, 1) if closed_orders else None

    by_ccy_orders: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for o in closed_orders:
        by_ccy_orders[o["currency"]].append(o)

    by_ccy: dict[str, dict[str, Any]] = {}
    for ccy in sorted(by_ccy_orders.keys()):
        c_list = by_ccy_orders[ccy]
        wins = [float(o["realized_pnl"]) for o in c_list if float(o["realized_pnl"]) > 0]
        losses = [float(o["realized_pnl"]) for o in c_list if float(o["realized_pnl"]) < 0]
        g_win = sum(wins)
        g_loss = abs(sum(losses))
        avg_win = (g_win / len(wins)) if wins else None
        avg_loss = (-g_loss / len(losses)) if losses else None
        pf = round(g_win / g_loss, 2) if (g_win > 0 and g_loss > 0) else None
        payoff = round(avg_win / abs(avg_loss), 2) if (avg_win and avg_loss and abs(avg_loss) > 0) else None
        by_ccy[ccy] = {
            "closed_orders": len(c_list),
            "win_orders": len(wins),
            "loss_orders": len(losses),
            "win_rate_pct": round(len(wins) / len(c_list) * 100.0, 1) if c_list else None,
            "gross_win": round(g_win, 2),
            "gross_loss": round(-g_loss, 2),
            "avg_win": round(avg_win, 2) if avg_win is not None else None,
            "avg_loss": round(avg_loss, 2) if avg_loss is not None else None,
            "profit_factor": pf,
            "payoff_ratio": payoff,
        }

    needs_review_count = 0
    manual_paired_count = 0
    for f in fills:
        p = pairing_map.get(f["exec_id"])
        if not p:
            continue
        if p.get("needs_review"):
            needs_review_count += 1
        if p.get("has_manual"):
            manual_paired_count += 1

    return {
        "order_count": len(orders),
        "buy_order_count": sum(1 for o in orders if o["side"] == "BOT"),
        "sell_order_count": sum(1 for o in orders if o["side"] == "SLD"),
        "closed_orders": len(closed_orders),
        "win_orders": len(win_orders),
        "loss_orders": len(loss_orders),
        "win_rate_pct": win_rate_pct,
        "needs_review_count": needs_review_count,
        "manual_paired_count": manual_paired_count,
        "by_ccy": by_ccy,
    }


def _build_symbol_attribution(
    *,
    window_fills: list[dict[str, Any]],
    all_fills: list[dict[str, Any]],
    pairing_map: dict[str, dict[str, Any]],
    name_lookup: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """按 (symbol, sec_type, currency) 聚合区间标的归因（原币独立，绝不混币相加）。"""
    nmap = name_lookup or {}
    # 统计全历史当前仍未平仓的开仓批次余量
    open_lot_by_key: dict[tuple[str, str, str], float] = defaultdict(float)
    for f in all_fills:
        p = pairing_map.get(f["exec_id"])
        if p and float(p.get("remaining_open_qty") or 0.0) > 1e-9:
            open_lot_by_key[(f["symbol"], f["sec_type"], f["currency"])] += float(p["remaining_open_qty"])

    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for f in window_fills:
        grouped[(f["symbol"], f["sec_type"], f["currency"])].append(f)

    rows: list[dict[str, Any]] = []
    for (sym, sec_type, ccy), items in grouped.items():
        orders = _merge_orders_for_fills(items, pairing_map=pairing_map)
        buy_qty = sum(x["qty"] for x in items if x["side"] == "BOT")
        sell_qty = sum(x["qty"] for x in items if x["side"] == "SLD")
        buy_amt = sum(x["qty"] * x["price"] * float(x.get("multiplier") or 1.0) for x in items if x["side"] == "BOT")
        sell_amt = sum(x["qty"] * x["price"] * float(x.get("multiplier") or 1.0) for x in items if x["side"] == "SLD")

        has_rpnl = any(x["realized_pnl"] is not None for x in items)
        rpnl_sum = sum(float(x["realized_pnl"]) for x in items if x["realized_pnl"] is not None) if has_rpnl else None
        has_comm = any(x.get("commission") is not None for x in items)
        comm_sum = sum(float(x["commission"]) for x in items if x.get("commission") is not None) if has_comm else None

        has_spread = False
        spread_sum = 0.0
        review_cnt = 0
        manual_cnt = 0
        for x in items:
            p = pairing_map.get(x["exec_id"])
            if not p:
                continue
            if p.get("spread_pnl_total") is not None:
                has_spread = True
                spread_sum += float(p["spread_pnl_total"])
            if p.get("needs_review"):
                review_cnt += 1
            if p.get("has_manual"):
                manual_cnt += 1

        closed_ords = [o for o in orders if o["realized_pnl"] is not None and abs(float(o["realized_pnl"])) > 1e-9]
        win_ords = sum(1 for o in closed_ords if float(o["realized_pnl"]) > 0)
        loss_ords = sum(1 for o in closed_ords if float(o["realized_pnl"]) < 0)
        win_rate = round(win_ords / len(closed_ords) * 100.0, 1) if closed_ords else None

        rows.append(
            {
                "symbol": sym,
                "name_zh": nmap.get(sym, ""),
                "sec_type": sec_type,
                "currency": ccy,
                "order_count": len(orders),
                "fill_count": len(items),
                "buy_qty": round(buy_qty, 4),
                "sell_qty": round(sell_qty, 4),
                "buy_amount": round(buy_amt, 2),
                "sell_amount": round(sell_amt, 2),
                "turnover": round(buy_amt + sell_amt, 2),
                "realized_pnl": rpnl_sum,
                "commission": comm_sum,
                "spread_pnl_total": spread_sum if has_spread else None,
                "closed_orders": len(closed_ords),
                "win_orders": win_ords,
                "loss_orders": loss_ords,
                "win_rate_pct": win_rate,
                "open_lot_qty": round(open_lot_by_key.get((sym, sec_type, ccy), 0.0), 4),
                "needs_review_count": review_cnt,
                "manual_paired_count": manual_cnt,
            }
        )

    rows.sort(
        key=lambda r: (
            abs(float(r["realized_pnl"])) if r["realized_pnl"] is not None else -1.0,
            float(r["turnover"]),
        ),
        reverse=True,
    )
    return rows


def _build_cum_twr_factors(
    nav_map: dict[date, float],
    flow_map: dict[date, float],
    all_nav_days: list[date],
) -> tuple[dict[date, float], dict[date, float | None], set[date]]:
    """构造全历史累计收益因子 cum_factor[d] = ∏(1 + r_t) 与无效日集合。"""
    cum_factor: dict[date, float] = {}
    daily_ret: dict[date, float | None] = {}
    invalid_days: set[date] = set()
    prev_nav: float | None = None
    factor = 1.0
    for d in sorted(set(all_nav_days) | set(flow_map.keys())):
        nav = nav_map.get(d)
        flow = flow_map.get(d, 0.0)
        if nav is None:
            if abs(flow) > 1e-9:
                invalid_days.add(d)
            continue
        if prev_nav is None:
            cum_factor[d] = 1.0
            daily_ret[d] = None
            prev_nav = nav
            continue
        denom = prev_nav + flow
        if denom <= 0:
            invalid_days.add(d)
            daily_ret[d] = None
            prev_nav = nav
            continue
        r = (nav / denom) - 1.0
        factor *= 1.0 + r
        cum_factor[d] = factor
        daily_ret[d] = r
        prev_nav = nav
    return cum_factor, daily_ret, invalid_days


def _build_twr_window_metrics(
    *,
    in_end_days: list[date],
    cum_factor: dict[date, float],
    daily_ret: dict[date, float | None],
    nav_map: dict[date, float],
    flow_map: dict[date, float],
    base_f: float | None,
    prior_days: list[date],
    period_ok: bool,
    has_invalid_in_window: bool,
) -> tuple[list[dict[str, Any]], float | None, float | None]:
    """构造区间净值曲线序列、最大回撤与年化夏普（rf=0，年化 √252）。"""
    series: list[dict[str, Any]] = []
    peak_f = base_f if (prior_days and base_f and base_f > 0) else None
    max_dd = 0.0
    has_dd = False
    valid_rets: list[float] = []
    for d in in_end_days:
        cf = cum_factor[d]
        r_val = daily_ret.get(d)
        if r_val is not None:
            valid_rets.append(r_val)
        if peak_f is None or cf > peak_f:
            peak_f = cf
        if peak_f and peak_f > 0:
            dd = (cf / peak_f) - 1.0
            if dd < max_dd:
                max_dd = dd
            has_dd = True
        cum_twr = (
            ((cf / base_f) - 1.0)
            if (period_ok and not has_invalid_in_window and base_f and base_f > 0)
            else None
        )
        series.append(
            {
                "date": d.isoformat(),
                "nav": round(nav_map[d], 2),
                "flow": round(flow_map.get(d, 0.0), 2),
                "daily_twr": None if has_invalid_in_window else r_val,
                "cum_twr": cum_twr,
            }
        )

    sharpe_val: float | None = None
    if period_ok and len(valid_rets) >= 5:
        mean_r = sum(valid_rets) / len(valid_rets)
        var_r = sum((x - mean_r) ** 2 for x in valid_rets) / (len(valid_rets) - 1)
        std_r = math.sqrt(var_r)
        if std_r > 1e-12:
            sharpe_val = round((mean_r / std_r) * math.sqrt(252.0), 2)
    max_drawdown = round(max_dd, 6) if (period_ok and has_dd and len(in_end_days) >= 2) else None
    return series, max_drawdown, sharpe_val


def compute_twr_series(
    nav_rows: list[tuple[date, float]],
    flow_rows: list[tuple[date, float]],
    start_day: date,
    end_day: date,
) -> dict[str, Any]:
    """按 IBKR 白皮书口径计算日频与区间链式 TWR，以及区间净值曲线、最大回撤与年化夏普。"""
    nav_map = {d: float(n) for d, n in nav_rows if n and float(n) > 0}
    flow_map: dict[date, float] = defaultdict(float)
    for d, a in flow_rows:
        if a:
            flow_map[d] += float(a)

    all_nav_days = sorted(nav_map.keys())
    if not all_nav_days:
        return {
            "ok": False,
            "label": "数据不足",
            "period_twr": None,
            "daily_twr": {},
            "cutoff_date": None,
            "series": [],
            "max_drawdown": None,
            "sharpe": None,
        }

    cum_factor, daily_ret, invalid_days = _build_cum_twr_factors(nav_map, flow_map, all_nav_days)
    prior_days = [d for d in sorted(cum_factor.keys()) if d < start_day]
    in_end_days = [d for d in sorted(cum_factor.keys()) if start_day <= d <= end_day]
    has_invalid_in_window = any(start_day <= d <= end_day for d in invalid_days)

    base_f = cum_factor[prior_days[-1]] if prior_days else (cum_factor[in_end_days[0]] if in_end_days else None)
    if not prior_days or not in_end_days or has_invalid_in_window:
        period_ok = False
        period_twr = None
        period_label = "数据不足"
    else:
        end_f = cum_factor[in_end_days[-1]]
        period_twr = (end_f / base_f) - 1.0 if (base_f and base_f > 0) else None
        period_ok = period_twr is not None
        period_label = "" if period_ok else "数据不足"

    daily_out = {d.isoformat(): daily_ret.get(d) for d in in_end_days}
    series, max_drawdown, sharpe_val = _build_twr_window_metrics(
        in_end_days=in_end_days,
        cum_factor=cum_factor,
        daily_ret=daily_ret,
        nav_map=nav_map,
        flow_map=flow_map,
        base_f=base_f,
        prior_days=prior_days,
        period_ok=period_ok,
        has_invalid_in_window=has_invalid_in_window,
    )
    return {
        "ok": period_ok,
        "label": period_label,
        "period_twr": period_twr,
        "daily_twr": daily_out,
        "cutoff_date": all_nav_days[-1].isoformat(),
        "series": series,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe_val,
    }


def account_return(
    nav_rows: list[tuple[date, float]], flow_rows: list[tuple[date, float]], start_iso: str, end_iso: str
) -> dict[str, Any]:
    """报告页的账户收益率：转入转出不算在内。开始日早于第一条净值时，从第一条净值算起。"""
    start, end = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
    nav_days = [d for d, n in nav_rows if n and float(n) > 0]
    if nav_days:
        start = max(start, min(nav_days) + timedelta(days=1))
    twr = compute_twr_series(nav_rows, flow_rows, start, end)
    pct, dd = (None if v is None else round(v * 100, 2) for v in (twr["period_twr"], twr["max_drawdown"]))
    return {"pct": pct, "max_drawdown_pct": dd, "start": start.isoformat(), "end": end.isoformat()}


def _build_daily_pnl_rows(
    *,
    fills: list[dict[str, Any]],
    req_start: date,
    req_end: date,
    sym_clean: str,
    twr: dict[str, Any],
    report_map: dict[str, list[dict[str, Any]]],
    pairing_map: dict[str, dict[str, Any]],
    cov_from: date | None,
    cov_to: date | None,
    now_utc_day: date,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, int], dict[str, float]]:
    """按区间过滤成交并构造倒序逐日行与全品种对账统计。"""
    all_window_fills: list[dict[str, Any]] = []
    by_day_fills: dict[str, list[dict[str, Any]]] = defaultdict(list)
    window_fills: list[dict[str, Any]] = []
    by_day_all_usd_rpnl: dict[str, float] = defaultdict(float)
    by_day_all_count: dict[str, int] = defaultdict(int)

    for f in fills:
        fd = _parse_iso_date(f["utc_date"])
        if fd is not None and req_start <= fd <= req_end:
            all_window_fills.append(f)
            by_day_all_count[f["utc_date"]] += 1
            if f["currency"] == "USD" and f.get("realized_pnl") is not None:
                by_day_all_usd_rpnl[f["utc_date"]] += float(f["realized_pnl"])
            if not sym_clean or f["symbol"] == sym_clean:
                by_day_fills[f["utc_date"]].append(f)
                window_fills.append(f)

    days_out: list[dict[str, Any]] = []
    all_window_orders: list[dict[str, Any]] = []
    cur = req_end
    while cur >= req_start:
        d_iso = cur.isoformat()
        day_fills = by_day_fills.get(d_iso, [])
        orders = _merge_orders_for_fills(day_fills, report_map=report_map, pairing_map=pairing_map)
        all_window_orders.extend(orders)
        raw_day_cnt = by_day_all_count.get(d_iso, 0)
        if cov_from and cov_to and cov_from <= cur <= cov_to:
            coverage = "covered"
        elif cur == now_utc_day or (raw_day_cnt > 0 and cur > (cov_to or date(1970, 1, 1))):
            coverage = "live"
        elif raw_day_cnt > 0:
            coverage = "covered"
        else:
            coverage = "missing"
        days_out.append(
            {
                "date": d_iso,
                "daily_twr": twr["daily_twr"].get(d_iso),
                "realized_by_ccy": _sum_by_ccy(day_fills, "realized_pnl"),
                "commission_by_ccy": _sum_by_ccy(day_fills, "commission"),
                "spread_by_ccy": _sum_spread_by_ccy(day_fills, pairing_map),
                "fill_count": len(day_fills),
                "order_count": len(orders),
                "needs_review": any(o["needs_review"] for o in orders),
                "coverage": coverage,
                "orders": orders,
            }
        )
        cur -= timedelta(days=1)
    return days_out, all_window_orders, window_fills, all_window_fills, by_day_all_count, by_day_all_usd_rpnl


def _reconcile_live_broker_pnl(
    days_out: list[dict[str, Any]],
    by_day_all_count: dict[str, int],
    by_day_all_usd_rpnl: dict[str, float],
    broker_daily_realized_usd: float | None,
) -> dict[str, Any]:
    """用最近实时交易日全品种本地已实现盈亏与券商当日已实现盈亏对账。"""
    if broker_daily_realized_usd is None or abs(float(broker_daily_realized_usd)) <= 1e-6:
        return {"has_gap": False}
    live_days = [d for d in days_out if d["coverage"] == "live"]
    target_day = next(
        (d for d in live_days if by_day_all_count.get(d["date"], 0) > 0),
        live_days[0] if live_days else None,
    )
    if target_day is None:
        return {"has_gap": False}
    local_usd = float(by_day_all_usd_rpnl.get(target_day["date"], 0.0))
    gap_usd = float(broker_daily_realized_usd) - local_usd
    if abs(gap_usd) < 1.0:
        return {"has_gap": False}
    live_reconcile = {
        "has_gap": True,
        "date": target_day["date"],
        "broker_usd": float(broker_daily_realized_usd),
        "local_usd": local_usd,
        "gap_usd": gap_usd,
    }
    target_day["live_gap"] = live_reconcile
    return live_reconcile


def build_pnl_report(
    *,
    raw_executions: list[Any] | tuple[Any, ...],
    nav_rows: list[tuple[date, float]],
    flow_rows: list[tuple[date, float]],
    report_map: dict[str, list[dict[str, Any]]],
    manual_pairings: list[dict[str, Any]] | None = None,
    start_str: str | None = None,
    end_str: str | None = None,
    symbol_filter: str | None = None,
    name_lookup: dict[str, str] | None = None,
    coverage_from: str = "",
    coverage_to: str = "",
    today_utc: date | None = None,
    broker_daily_realized_usd: float | None = None,
    cache_key: tuple | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    now_utc_day = today_utc or datetime.now(timezone.utc).date()
    fills, pairing_map, fill_days = _resolve_fills_and_pairings(
        raw_executions, manual_pairings, cache_key=cache_key, manual_match_groups=manual_match_groups
    )
    nav_days = sorted({d for d, n in (nav_rows or []) if n and float(n) > 0})
    cutoff = nav_days[-1] if nav_days else (fill_days[-1] if fill_days else now_utc_day)

    default_end = cutoff
    default_start = cutoff - timedelta(days=6)
    req_start = _parse_iso_date(start_str) or default_start
    req_end = _parse_iso_date(end_str) or default_end
    if req_start > req_end:
        req_start, req_end = req_end, req_start

    sym_clean = str(symbol_filter or "").strip().upper()
    twr = compute_twr_series(nav_rows or [], flow_rows or [], req_start, req_end)
    days_out, all_window_orders, window_fills, all_window_fills, by_day_all_count, by_day_all_usd_rpnl = (
        _build_daily_pnl_rows(
            fills=fills,
            req_start=req_start,
            req_end=req_end,
            sym_clean=sym_clean,
            twr=twr,
            report_map=report_map,
            pairing_map=pairing_map,
            cov_from=_parse_iso_date(coverage_from),
            cov_to=_parse_iso_date(coverage_to),
            now_utc_day=now_utc_day,
        )
    )
    live_reconcile = _reconcile_live_broker_pnl(
        days_out, by_day_all_count, by_day_all_usd_rpnl, broker_daily_realized_usd
    )
    trade_stats = _build_trade_stats(all_window_orders, window_fills, pairing_map)
    by_symbol = _build_symbol_attribution(
        window_fills=all_window_fills,
        all_fills=fills,
        pairing_map=pairing_map,
        name_lookup=name_lookup,
    )
    return {
        "ok": True,
        "start_date": req_start.isoformat(),
        "end_date": req_end.isoformat(),
        "default_start": default_start.isoformat(),
        "default_end": default_end.isoformat(),
        "cutoff_date": cutoff.isoformat(),
        "symbol_filter": sym_clean,
        "twr": {
            "ok": twr["ok"],
            "value": twr["period_twr"],
            "label": twr["label"],
            "max_drawdown": twr["max_drawdown"],
            "sharpe": twr["sharpe"],
        },
        "nav_series": twr["series"],
        "realized_by_ccy": _sum_by_ccy(window_fills, "realized_pnl"),
        "commission_by_ccy": _sum_by_ccy(window_fills, "commission"),
        "spread_by_ccy": _sum_spread_by_ccy(window_fills, pairing_map),
        "total_fill_count": len(window_fills),
        "total_order_count": len(all_window_orders),
        "active_day_count": sum(1 for d in days_out if d["fill_count"] > 0),
        "trade_stats": trade_stats,
        "by_symbol": by_symbol,
        "live_reconcile": live_reconcile,
        "days": days_out,
    }


def build_op_report_detail(
    *,
    report: dict[str, Any],
    raw_executions: list[Any] | tuple[Any, ...],
    report_map: dict[str, list[dict[str, Any]]],
    manual_pairings: list[dict[str, Any]] | None = None,
    name_lookup: dict[str, str] | None = None,
    cache_key: tuple | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    all_fills, pairing_map, _fill_days = _resolve_fills_and_pairings(
        raw_executions, manual_pairings, cache_key=cache_key, manual_match_groups=manual_match_groups
    )
    total_order_counts: dict[str, int] = defaultdict(int)
    for f in all_fills:
        total_order_counts[f["order_key"]] += 1

    wanted = set(report.get("exec_ids") or [])
    selected_fills = [f for f in all_fills if f["exec_id"] in wanted]
    orders = _merge_orders_for_fills(
        selected_fills,
        report_map=report_map,
        total_order_counts=total_order_counts,
        pairing_map=pairing_map,
    )
    trade_stats = _build_trade_stats(orders, selected_fills, pairing_map)
    by_symbol = _build_symbol_attribution(
        window_fills=selected_fills,
        all_fills=all_fills,
        pairing_map=pairing_map,
        name_lookup=name_lookup,
    )
    return {
        "ok": True,
        "report": {
            "id": report["id"],
            "name": report["name"],
            "created_at": report["created_at"],
            "updated_at": report["updated_at"],
            "fill_count": len(selected_fills),
            "order_count": len(orders),
        },
        "realized_by_ccy": _sum_by_ccy(selected_fills, "realized_pnl"),
        "commission_by_ccy": _sum_by_ccy(selected_fills, "commission"),
        "spread_by_ccy": _sum_spread_by_ccy(selected_fills, pairing_map),
        "trade_stats": trade_stats,
        "by_symbol": by_symbol,
        "orders": orders,
    }


def get_fill_pairing_detail(
    *,
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    exec_id: str,
    cache_key: tuple | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    _all_fills, pairing_map, _fill_days = _resolve_fills_and_pairings(
        raw_executions, manual_pairings, cache_key=cache_key, manual_match_groups=manual_match_groups
    )
    return pairing_map.get(str(exec_id or "").strip())


def preview_fill_manual_pairing(
    *,
    raw_executions: list[Any],
    manual_pairings: list[dict[str, Any]] | None,
    close_exec_id: str,
    allocations: list[dict[str, Any]],
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    all_fills = _normalize_all_fills(raw_executions or [])
    return validate_and_preview_manual_pairing(
        fills=all_fills,
        existing_manual_rules=manual_pairings or [],
        close_exec_id=close_exec_id,
        proposed_allocations=allocations,
        existing_manual_groups=manual_match_groups,
    )


def _format_fills_csv(orders: list[dict[str, Any]]) -> str:
    """将合并订单及其底层成交导出为带 UTF-8 BOM 的复盘对账 CSV（兼容 Excel/Numbers 直接打开）。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "UTC日期",
            "UTC时间",
            "代码",
            "合约描述",
            "资产类型",
            "方向",
            "数量",
            "成交价",
            "成交额",
            "币种",
            "券商已实现盈亏",
            "佣金",
            "配对角色",
            "配对价差盈亏(未计费用)",
            "配对模式",
            "待核对原因",
            "开仓来源明细",
            "券商订单号",
            "成交ID(exec_id)",
            "已归入操作报告",
        ]
    )
    role_map = {"open": "开仓", "close": "平仓", "split": "平仓并反手开仓"}
    for o in orders:
        for f in o.get("fills") or []:
            p = f.get("pairing") or {}
            c_pairs = p.get("close_pairings") or []
            pair_desc = "; ".join(
                f"{cp['open_date']}@{cp['open_price']:g}×{cp['qty']:g}({cp['mode_zh']})" for cp in c_pairs
            )
            mode_str = "手动" if p.get("has_manual") else ("自动FIFO" if c_pairs else "—")
            rep_names = "; ".join(str(r.get("name") or "") for r in (f.get("reports") or []))
            notional = float(f["qty"]) * float(f["price"]) * float(f.get("multiplier") or 1.0)
            writer.writerow(
                [
                    safe_csv_cell(x)
                    for x in [
                        f.get("utc_date") or "",
                        f.get("utc_time") or "",
                        f.get("symbol") or "",
                        f.get("contract_desc") or "",
                        f.get("sec_type") or "STK",
                        f.get("side_zh") or f.get("side") or "",
                        f"{float(f['qty']):g}",
                        f"{float(f['price']):.4f}".rstrip("0").rstrip("."),
                        f"{notional:.2f}",
                        f.get("currency") or "USD",
                        f"{float(f['realized_pnl']):.2f}" if f.get("realized_pnl") is not None else "",
                        f"{float(f['commission']):.4f}".rstrip("0").rstrip(".") if f.get("commission") is not None else "",
                        role_map.get(str(p.get("role") or "open"), str(p.get("role") or "")),
                        f"{float(p['spread_pnl_total']):.2f}" if p.get("spread_pnl_total") is not None else "",
                        mode_str,
                        p.get("review_reason") or "",
                        pair_desc,
                        f.get("order_id_label") or "",
                        f.get("exec_id") or "",
                        rep_names,
                    ]
                ]
            )
    return buf.getvalue()


def export_pnl_csv(**kwargs: Any) -> str:
    rep = build_pnl_report(**kwargs)
    all_orders: list[dict[str, Any]] = []
    for d in rep.get("days") or []:
        all_orders.extend(d.get("orders") or [])
    return _format_fills_csv(all_orders)


def export_op_report_csv(**kwargs: Any) -> str:
    det = build_op_report_detail(**kwargs)
    return _format_fills_csv(det.get("orders") or [])
