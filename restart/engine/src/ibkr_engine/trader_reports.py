"""双人分账报告核心引擎（我 / 合作）：整户真账先核算、切归属不改总账、借券费按卖空分配、融资利息单列。

核心铁律：
1. 交易日统一按美东交易日（trade_date）：优先取 Flex 官方 tradeDate；实时成交按 America/New_York 推算
   （周末顺延至周一，美东 20:00 及之后夜盘顺延至下一美股工作日）。
2. 全美金（USD）统一折算：非 USD 成交按 Flex fxRateToBase 折算为 USD（HKD 缺省兜底 0.1282）。
3. 切归属绝不改变总账（恒等式保证）：
   - 先在整户层统一完成买卖配对，并严格以 IBKR 券商已实现盈亏（realized_pnl × fx_rate）为准锚定每笔平仓净盈亏；
   - 仅当单笔成交属于真实平仓（券商回报非零 realized_pnl，或无券商回报时的明确平仓）才计入已实现；
     带有 realized_pnl == 0 的普通买入开仓绝不因缺历史买单而被错算为「平空」。
   - 操盘人归属（合作 / 我）只决定该笔真实盈亏归谁，因此「合作 + 我」永远 100% 恒等于账户合计。
4. 同日同标的同操盘人的平仓成交自动合并为一行，展示加权买均价 → 卖均价、数量、佣金、净盈亏与一键切换归属。
5. 借券费（HardToBorrow）按 value_date 当日卖空持仓归属；融资利息（InterestAccruals）单独列示。
"""

from __future__ import annotations

import csv
import io
import threading
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.atomic_json import safe_csv_cell
from ibkr_engine.lot_pairing import EPS, _simulate_contract, contract_key_for_fill
from ibkr_engine.pnl_reports import _normalize_all_fills

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
SELF_DEFAULT_SYMBOLS = frozenset({"IBKR"})
_DEFAULT_FX = {"USD": 1.0, "HKD": 0.1282}

_SUBBOOK_CACHE_LOCK = threading.Lock()
_SUBBOOK_CACHE: OrderedDict[tuple, dict[str, Any]] = OrderedDict()
_SUBBOOK_CACHE_MAX = 4


def _parse_iso_date(raw: str | None) -> date | None:
    text = str(raw or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def infer_us_trade_date(row: dict[str, Any]) -> str:
    """优先使用 Flex trade_date；否则从 exec_time 按美东交易日（20:00 ET 夜盘顺延下一工作日）推算。"""
    td = str(row.get("trade_date") or "").strip()[:10]
    if len(td) == 10 and _parse_iso_date(td) is not None:
        return td
    for key in ("utc_ts", "exec_time", "time_sort", "time", "at"):
        raw = str(row.get(key) or "").strip()
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_et = dt.astimezone(ET)
        d = dt_et.date()
        wd = d.weekday()
        if wd == 5:
            d = d + timedelta(days=2)
        elif wd == 6:
            d = d + timedelta(days=1)
        elif dt_et.hour >= 20:
            d = d + timedelta(days=3 if wd == 4 else 1)
        return d.isoformat()
    return str(row.get("utc_date") or "")[:10]


def _fx_rate_for_fill(row: dict[str, Any]) -> float:
    ccy = str(row.get("currency") or "USD").strip().upper() or "USD"
    if ccy == "USD":
        return 1.0
    try:
        fx = float(row.get("fx_rate_to_base") or 0.0)
    except (TypeError, ValueError):
        fx = 0.0
    if fx > 0 and abs(fx - 1.0) > 1e-9:
        return fx
    return _DEFAULT_FX.get(ccy, 1.0)


def _default_trader_cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    base = {
        "traders": [
            {"id": "partner", "name": "合作"},
            {"id": "me", "name": "我"},
        ],
        "default_trader": "partner",
        "default_view_trader": "partner",
        "coop_start_date": "2026-11-27",
        "pre_start_trader": "me",
        "symbol_defaults": {},
        "position_overrides": {},
    }
    if not isinstance(cfg, dict):
        return base
    out = dict(base)
    out.update({k: v for k, v in cfg.items() if k in base and v is not None})
    return out


def _trader_name_map(cfg: dict[str, Any]) -> dict[str, str]:
    names = {"partner": "合作", "me": "我"}
    for item in cfg.get("traders") or []:
        if isinstance(item, dict) and item.get("id") in names and str(item.get("name") or "").strip():
            names[item["id"]] = str(item["name"]).strip()
    return names


def resolve_trader_id(
    *,
    exec_id: str,
    symbol: str,
    trade_date: str,
    assignments: dict[str, str],
    cfg: dict[str, Any],
) -> tuple[str, bool]:
    explicit = assignments.get(exec_id)
    if explicit in {"partner", "me"}:
        return explicit, True
    coop_start = str(cfg.get("coop_start_date") or "2026-11-27")
    pre_trader = cfg.get("pre_start_trader") if cfg.get("pre_start_trader") in {"partner", "me"} else "me"
    if trade_date and coop_start and trade_date < coop_start:
        return pre_trader, False
    sym_u = str(symbol or "").upper()
    sym_def = (cfg.get("symbol_defaults") or {}).get(sym_u)
    if sym_def in {"partner", "me"}:
        return sym_def, False
    if sym_u in SELF_DEFAULT_SYMBOLS:
        return "me", False
    def_trader = cfg.get("default_trader") if cfg.get("default_trader") in {"partner", "me"} else "partner"
    return def_trader, False


def _enrich_fills_with_traders(
    fills: list[dict[str, Any]],
    raw_by_id: dict[str, dict[str, Any]],
    assignments: dict[str, str],
    cfg: dict[str, Any],
    names: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """为标准化成交补齐美东交易日、汇率折算、归属人及来源状态。"""
    enriched: list[dict[str, Any]] = []
    by_exec_id: dict[str, dict[str, Any]] = {}
    for f in fills:
        raw = raw_by_id.get(f["exec_id"]) or {}
        ef = dict(f)
        ef["trade_date"] = infer_us_trade_date(
            {
                "trade_date": raw.get("trade_date") or "",
                "utc_ts": ef.get("utc_ts") or "",
                "exec_time": raw.get("exec_time") or "",
                "utc_date": ef.get("utc_date") or "",
            }
        )
        fx = _fx_rate_for_fill({"currency": ef["currency"], "fx_rate_to_base": raw.get("fx_rate_to_base")})
        ef["fx_rate"] = fx
        ef["comm_usd"] = (float(ef["commission"]) * fx) if ef.get("commission") is not None else 0.0
        ef["broker_rpnl_usd"] = (float(ef["realized_pnl"]) * fx) if ef.get("realized_pnl") is not None else None
        tid, is_man = resolve_trader_id(
            exec_id=ef["exec_id"],
            symbol=ef["symbol"],
            trade_date=ef["trade_date"],
            assignments=assignments,
            cfg=cfg,
        )
        ef["trader_id"] = tid
        ef["trader_name"] = names.get(tid, tid)
        ef["is_manual_trader"] = is_man
        ef["contract_key"] = contract_key_for_fill(ef)
        has_flex_td = bool(str(raw.get("trade_date") or "").strip())
        is_flex_only = str(raw.get("order_ref") or "").strip().lower() == "flex"
        if is_flex_only:
            ef["reconciled"], ef["source_kind"], ef["source_zh"] = True, "flex_backfill", "Flex补齐"
        elif has_flex_td:
            ef["reconciled"], ef["source_kind"], ef["source_zh"] = True, "verified", "已对账"
        else:
            ef["reconciled"], ef["source_kind"], ef["source_zh"] = False, "live_pending", "实时·待核"
        time_hkt = ""
        if ef.get("utc_ts"):
            try:
                dt_u = datetime.fromisoformat(str(ef["utc_ts"]).replace("Z", "+00:00"))
                if dt_u.tzinfo is None:
                    dt_u = dt_u.replace(tzinfo=timezone.utc)
                time_hkt = dt_u.astimezone(HKT).strftime("%m-%d %H:%M:%S")
            except ValueError:
                time_hkt = ""
        ef["time_hkt"] = time_hkt
        enriched.append(ef)
        by_exec_id[ef["exec_id"]] = ef
    return enriched, by_exec_id


def _build_close_round_trips(
    enriched: list[dict[str, Any]],
    by_exec_id: dict[str, dict[str, Any]],
    pairing_map: dict[str, dict[str, Any]],
    names: dict[str, str],
) -> list[dict[str, Any]]:
    """甄别真实平仓成交并按 (trade_date, symbol, sec_type, direction, trader_id) 合并交易行。"""
    close_fill_records: list[dict[str, Any]] = []
    for ef in enriched:
        pinfo = pairing_map.get(ef["exec_id"]) or {}
        rpnl = ef["broker_rpnl_usd"]
        has_nonzero_broker = rpnl is not None and abs(rpnl) > 1e-9
        cqty_pair = float(pinfo.get("close_qty") or 0.0)
        if rpnl is not None and not has_nonzero_broker:
            continue
        if not has_nonzero_broker and cqty_pair <= EPS:
            continue
        qty = float(ef["qty"] or 0.0)
        if qty <= EPS:
            continue

        direction = "long" if ef["side"] == "SLD" else "short"
        mult = float(ef.get("multiplier") or 1.0)
        fx = ef["fx_rate"] or 1.0
        close_comm = float(ef["comm_usd"])
        open_comm_alloc = 0.0
        matched_qty = 0.0
        open_px_weighted = 0.0
        spread_usd_sum = 0.0
        for pair in pinfo.get("close_pairings") or ():
            pq = float(pair.get("qty") or 0.0)
            if pq <= EPS:
                continue
            of = by_exec_id.get(str(pair["open_exec_id"]))
            matched_qty += pq
            open_px_weighted += pq * float(pair["open_price"])
            spread_usd_sum += float(pair.get("spread_pnl") or 0.0) * fx
            if of is not None and float(of["qty"]) > EPS:
                open_comm_alloc += float(of["comm_usd"]) * (pq / float(of["qty"]))

        if has_nonzero_broker:
            net_pnl_usd = float(rpnl)
            if max(0.0, qty - matched_qty) > EPS:
                denom = qty * mult * fx
                if denom > EPS:
                    implied_all = (
                        float(ef["price"]) - ((net_pnl_usd + close_comm) / denom)
                        if direction == "long"
                        else float(ef["price"]) + ((net_pnl_usd + close_comm) / denom)
                    )
                    if implied_all > 0:
                        open_px_weighted = qty * implied_all
        else:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm

        close_fill_records.append(
            {
                "exec_id": ef["exec_id"],
                "order_key": ef["order_key"],
                "trade_date": ef["trade_date"],
                "sort_ts": ef["utc_ts"],
                "symbol": ef["symbol"],
                "sec_type": ef["sec_type"],
                "trader_id": ef["trader_id"],
                "trader_name": ef["trader_name"],
                "direction": direction,
                "qty": qty,
                "open_px": (open_px_weighted / qty) if open_px_weighted > EPS else None,
                "close_px": float(ef["price"]),
                "comm_usd": close_comm + open_comm_alloc,
                "net_pnl_usd": net_pnl_usd,
                "multiplier": mult,
                "fx_rate": fx,
                "currency": ef["currency"],
            }
        )

    grouped: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for rec in close_fill_records:
        grouped[(rec["trade_date"], rec["symbol"], rec["sec_type"], rec["direction"], rec["trader_id"])].append(rec)

    round_trips: list[dict[str, Any]] = []
    for (td, sym, st, direction, tid), items in grouped.items():
        items_sorted = sorted(items, key=lambda x: (x["sort_ts"], x["exec_id"]))
        tot_qty = sum(x["qty"] for x in items_sorted)
        close_px_avg = sum(x["qty"] * x["close_px"] for x in items_sorted) / tot_qty if tot_qty > EPS else 0.0
        open_w = sum(x["qty"] * x["open_px"] for x in items_sorted if x["open_px"] is not None)
        open_q = sum(x["qty"] for x in items_sorted if x["open_px"] is not None)
        open_px_avg = (open_w / open_q) if open_q > EPS else None
        tot_comm = sum(x["comm_usd"] for x in items_sorted)
        tot_pnl = sum(x["net_pnl_usd"] for x in items_sorted)
        first, last = items_sorted[0], items_sorted[-1]
        cost_usd = (tot_qty * open_px_avg * first["multiplier"] * first["fx_rate"]) if open_px_avg else 0.0
        eids = [x["exec_id"] for x in items_sorted]
        round_trips.append(
            {
                "round_trip_id": f"{td}|{sym}|{st}|{direction}|{tid}",
                "trade_date": td,
                "sort_ts": last["sort_ts"],
                "symbol": sym,
                "sec_type": st,
                "trader_id": tid,
                "trader_name": names.get(tid, tid),
                "direction": direction,
                "direction_zh": "多" if direction == "long" else "空",
                "qty": tot_qty,
                "open_avg_price": open_px_avg,
                "close_avg_price": close_px_avg,
                "comm_usd": tot_comm,
                "net_pnl_usd": tot_pnl,
                "ret_pct": (tot_pnl / cost_usd) if cost_usd > EPS else None,
                "fill_count": len(items_sorted),
                "close_exec_ids": eids,
                "switch_exec_ids": eids,
                "currency": first["currency"],
                "fx_rate": first["fx_rate"],
            }
        )
    round_trips.sort(key=lambda r: (r["trade_date"], r["sort_ts"], r["symbol"]), reverse=True)
    return round_trips


def _allocate_borrow_fees(
    borrow_fees: list[dict[str, Any]] | None,
    short_intervals_by_sym: dict[str, list[dict[str, Any]]],
    cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """按 value_date 当日卖空持仓比例分配借券费。"""
    allocated: list[dict[str, Any]] = []
    coop_start = str(cfg.get("coop_start_date") or "2026-11-27")
    pre_trader = cfg.get("pre_start_trader") if cfg.get("pre_start_trader") in {"partner", "me"} else "me"
    def_trader = cfg.get("default_trader") if cfg.get("default_trader") in {"partner", "me"} else "partner"
    sym_defs = cfg.get("symbol_defaults") or {}

    for bf in borrow_fees or ():
        vdate = str(bf.get("value_date") or "")[:10]
        sym = str(bf.get("symbol") or "").upper()
        fee_usd = float(bf.get("fee_usd") or 0.0)
        if not vdate or not sym or abs(fee_usd) <= 1e-9:
            continue
        short_qty_by_trader: dict[str, float] = defaultdict(float)
        for iv in short_intervals_by_sym.get(sym, ()):
            if iv["open_date"] <= vdate <= iv["close_date"]:
                short_qty_by_trader[iv["trader_id"]] += float(iv["qty"])
        tot_sq = sum(short_qty_by_trader.values())
        if tot_sq > EPS:
            for tid, sq in short_qty_by_trader.items():
                if sq > EPS:
                    allocated.append({"value_date": vdate, "symbol": sym, "trader_id": tid, "fee_usd": fee_usd * (sq / tot_sq)})
        else:
            fb_tid = pre_trader if vdate < coop_start else sym_defs.get(sym, def_trader)
            allocated.append({"value_date": vdate, "symbol": sym, "trader_id": fb_tid, "fee_usd": fee_usd})
    return allocated


def _merge_order_fills_view(
    enriched: list[dict[str, Any]],
    names: dict[str, str],
) -> list[dict[str, Any]]:
    """按 (trade_date, order_key, trader_id) 合并成交记录供核账视图展示。"""
    order_fill_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        order_fill_groups[(ef["trade_date"], ef["order_key"], ef["trader_id"])].append(ef)

    merged_fills: list[dict[str, Any]] = []
    for (td, okey, tid), items in order_fill_groups.items():
        items_s = sorted(items, key=lambda x: (x["utc_ts"], x["exec_id"]))
        first, last = items_s[0], items_s[-1]
        tot_qty = sum(float(x["qty"]) for x in items_s)
        avg_px = sum(float(x["qty"]) * float(x["price"]) for x in items_s) / tot_qty if tot_qty > EPS else float(first["price"])
        mult = float(first.get("multiplier") or 1.0)
        fx = float(first.get("fx_rate") or 1.0)
        amt_usd = tot_qty * avg_px * mult * fx
        if first["side"] == "BOT":
            amt_usd = -amt_usd
        comm_usd = sum(float(x["comm_usd"]) for x in items_s)
        rpnls = [float(x["broker_rpnl_usd"]) for x in items_s if x["broker_rpnl_usd"] is not None]
        rpnl_usd = sum(rpnls) if rpnls else None
        if any(not x.get("reconciled") for x in items_s):
            rec_ok, skind, szh = False, "live_pending", "实时·待核"
        elif all(x.get("source_kind") == "flex_backfill" for x in items_s):
            rec_ok, skind, szh = True, "flex_backfill", "Flex补齐"
        else:
            rec_ok, skind, szh = True, "verified", "已对账"
        merged_fills.append(
            {
                "order_key": f"{td}|{okey}|{tid}",
                "trade_date": td,
                "time_hkt": last.get("time_hkt") or "",
                "sort_ts": last.get("utc_ts") or "",
                "symbol": first["symbol"],
                "sec_type": first["sec_type"],
                "side": first["side"],
                "side_zh": "买入" if first["side"] == "BOT" else "卖出",
                "qty": tot_qty,
                "avg_price": avg_px,
                "amount_usd": amt_usd,
                "comm_usd": comm_usd,
                "broker_rpnl_usd": rpnl_usd,
                "reconciled": rec_ok,
                "source_kind": skind,
                "source_zh": szh,
                "trader_id": tid,
                "trader_name": names.get(tid, tid),
                "fill_count": len(items_s),
                "exec_ids": [x["exec_id"] for x in items_s],
            }
        )
    merged_fills.sort(key=lambda x: (x["trade_date"], x["sort_ts"], x["symbol"]), reverse=True)
    return merged_fills


def _simulate_all_subbooks(
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    assignments: dict[str, str],
    cfg: dict[str, Any],
    borrow_fees: list[dict[str, Any]] | None,
    cache_key: tuple | None = None,
) -> dict[str, Any]:
    if cache_key is not None:
        with _SUBBOOK_CACHE_LOCK:
            hit = _SUBBOOK_CACHE.get(cache_key)
            if hit is not None:
                _SUBBOOK_CACHE.move_to_end(cache_key)
                return hit

    raw_by_id: dict[str, dict[str, Any]] = {}
    for r in raw_executions or ():
        d = dict(r) if not isinstance(r, dict) else r
        eid = str(d.get("exec_id") or "").strip()
        if eid:
            raw_by_id[eid] = d

    fills = _normalize_all_fills(list(raw_executions or ()))
    names = _trader_name_map(cfg)
    enriched, by_exec_id = _enrich_fills_with_traders(fills, raw_by_id, assignments, cfg, names)

    # 1. 整户按 contract_key 统一配对（只为推算参考开仓价与空头区间，绝不因切换归属人导致总账跳变）
    manual_by_ck: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rule in manual_pairings or ():
        cid = str(rule.get("close_exec_id") or "").strip()
        cf = by_exec_id.get(cid)
        if cf is not None:
            manual_by_ck[cf["contract_key"]].append(dict(rule))

    by_ck: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        by_ck[ef["contract_key"]].append(ef)

    pairing_map: dict[str, dict[str, Any]] = {}
    for ck, items in by_ck.items():
        ordered = sorted(items, key=lambda x: (x["utc_ts"], x["exec_id"]))
        res, _err = _simulate_contract(ordered, manual_by_ck.get(ck, []), strict_manual=False)
        pairing_map.update(res)

    # 2. 收集未平仓开仓批次与空头借券区间
    open_lots_all: list[dict[str, Any]] = []
    short_intervals_by_sym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        pinfo = pairing_map.get(ef["exec_id"]) or {}
        rem = float(pinfo.get("remaining_open_qty") or 0.0)
        if rem > EPS:
            open_lots_all.append(
                {
                    "exec_id": ef["exec_id"],
                    "symbol": ef["symbol"],
                    "sec_type": ef["sec_type"],
                    "trader_id": ef["trader_id"],
                    "trader_name": ef["trader_name"],
                    "is_manual_trader": bool(ef.get("is_manual_trader")),
                    "side": ef["side"],
                    "direction": "long" if ef["side"] == "BOT" else "short",
                    "trade_date": ef["trade_date"],
                    "qty": rem,
                    "price": float(ef["price"]),
                }
            )
            if ef["side"] == "SLD":
                short_intervals_by_sym[ef["symbol"]].append(
                    {"trader_id": ef["trader_id"], "open_date": ef["trade_date"], "close_date": "9999-12-31", "qty": rem}
                )
        for pair in pinfo.get("close_pairings") or ():
            if pair.get("direction") == "short":
                of = by_exec_id.get(pair["open_exec_id"])
                short_intervals_by_sym[ef["symbol"]].append(
                    {
                        "trader_id": ef["trader_id"],
                        "open_date": of["trade_date"] if of else pair.get("open_date", ""),
                        "close_date": ef["trade_date"],
                        "qty": float(pair.get("qty") or 0.0),
                    }
                )

    round_trips = _build_close_round_trips(enriched, by_exec_id, pairing_map, names)
    allocated_borrows = _allocate_borrow_fees(borrow_fees, short_intervals_by_sym, cfg)
    all_trade_dates = sorted({ef["trade_date"] for ef in enriched if ef["trade_date"]})
    merged_fills = _merge_order_fills_view(enriched, names)

    result = {
        "enriched": enriched,
        "round_trips": round_trips,
        "merged_fills": merged_fills,
        "open_lots": open_lots_all,
        "allocated_borrows": allocated_borrows,
        "all_trade_dates": all_trade_dates,
    }
    if cache_key is not None:
        with _SUBBOOK_CACHE_LOCK:
            _SUBBOOK_CACHE[cache_key] = result
            _SUBBOOK_CACHE.move_to_end(cache_key)
            while len(_SUBBOOK_CACHE) > _SUBBOOK_CACHE_MAX:
                _SUBBOOK_CACHE.popitem(last=False)
    return result


def build_subbook_report(
    *,
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    assignments: dict[str, str],
    trader_config: dict[str, Any] | None,
    settlements: list[dict[str, Any]] | None = None,
    borrow_fees: list[dict[str, Any]] | None = None,
    interest_summary: dict[str, Any] | None = None,
    live_positions: list[Any] | None = None,
    nav_rows: list[tuple[date, float]] | None = None,
    flow_rows: list[tuple[date, float]] | None = None,
    start_str: str | None = None,
    end_str: str | None = None,
    trader_filter: str | None = None,
    symbol_filter: str | None = None,
    name_lookup: dict[str, str] | None = None,
    coverage_from: str = "",
    coverage_to: str = "",
    broker_daily_realized_usd: float | None = None,
    net_liquidation_usd: float | None = None,
    daily_pnl_usd: float | None = None,
    cache_key: tuple | None = None,
) -> dict[str, Any]:
    cfg = _default_trader_cfg(trader_config)
    names = _trader_name_map(cfg)
    coop_start = str(cfg.get("coop_start_date") or "2026-11-27")
    sim = _simulate_all_subbooks(
        raw_executions=raw_executions,
        manual_pairings=manual_pairings,
        assignments=assignments,
        cfg=cfg,
        borrow_fees=borrow_fees,
        cache_key=cache_key,
    )

    all_rts: list[dict[str, Any]] = sim["round_trips"]
    all_borrows: list[dict[str, Any]] = sim["allocated_borrows"]
    all_dates: list[str] = sim["all_trade_dates"]
    nav_list = list(nav_rows or ())

    cand_ends: list[date] = []
    if all_dates:
        d_last = _parse_iso_date(all_dates[-1])
        if d_last:
            cand_ends.append(d_last)
    if nav_list:
        cand_ends.append(max(d for d, _ in nav_list))
    cov_to_d = _parse_iso_date(coverage_to)
    if cov_to_d:
        cand_ends.append(cov_to_d)
    cutoff = max(cand_ends) if cand_ends else datetime.now(ET).date()

    coop_d = _parse_iso_date(coop_start) or (cutoff - timedelta(days=6))
    default_start = coop_d if coop_d <= cutoff else (cutoff - timedelta(days=6))
    req_start = _parse_iso_date(start_str) or default_start
    req_end = _parse_iso_date(end_str) or cutoff
    if req_start > req_end:
        req_start, req_end = req_end, req_start
    start_iso = req_start.isoformat()
    end_iso = req_end.isoformat()

    active_trader = (
        trader_filter
        if trader_filter in {"partner", "me", "all"}
        else cfg.get("default_view_trader", "partner")
    )
    sym_clean = str(symbol_filter or "").strip().upper()
    nl = name_lookup or {}

    def _match_sym(sym: str) -> bool:
        if not sym_clean:
            return True
        su = str(sym or "").upper()
        if sym_clean in su:
            return True
        zh = str(nl.get(su, "") or "").upper()
        return bool(zh and sym_clean in zh)

    # 1. 实盘持仓独立核算浮盈浮亏（IBKR 默认归「我」，支持含无成交记录持仓在内的一键切换归属）
    pos_ovr = cfg.get("position_overrides") or {}
    sym_defs = cfg.get("symbol_defaults") or {}
    def_trader = cfg.get("default_trader") if cfg.get("default_trader") in {"partner", "me"} else "partner"

    pos_by_sym: dict[str, dict[str, Any]] = {}
    for p in live_positions or ():
        pd = p if isinstance(p, dict) else {
            "symbol": getattr(p, "symbol", ""),
            "sec_type": getattr(p, "sec_type", "STK"),
            "qty": getattr(p, "qty", 0.0),
            "avg_cost": getattr(p, "avg_cost", 0.0),
            "market_price": getattr(p, "market_price", 0.0),
            "unrealized_pnl": getattr(p, "unrealized_pnl", 0.0),
            "multiplier": getattr(p, "multiplier", 1.0),
        }
        sym = str(pd.get("symbol") or "").strip().upper()
        if not sym:
            continue
        raw_q = float(pd.get("qty") or 0.0)
        if abs(raw_q) <= EPS:
            continue
        pos_by_sym[sym] = pd

    open_lots_out: list[dict[str, Any]] = []
    unreal_by_trader: dict[str, float] = {"partner": 0.0, "me": 0.0}
    unreal_by_sym: dict[str, dict[str, float]] = defaultdict(lambda: {"all": 0.0, "partner": 0.0, "me": 0.0})
    open_qty_by_sym: dict[str, float] = defaultdict(float)

    lots_grouped_sym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for lot in sim["open_lots"]:
        if lot["symbol"] in pos_by_sym:
            lots_grouped_sym[lot["symbol"]].append(lot)

    for sym, pd in pos_by_sym.items():
        raw_qty = float(pd.get("qty") or 0.0)
        live_qty = abs(raw_qty)
        if live_qty <= EPS:
            continue
        live_dir = "short" if raw_qty < 0 else "long"
        live_dir_zh = "空" if live_dir == "short" else "多"
        live_unreal = float(pd.get("unrealized_pnl") or 0.0)
        live_px = float(pd.get("market_price") or 0.0)
        live_cost = float(pd.get("avg_cost") or 0.0)
        mult = float(pd.get("multiplier") or 1.0) or 1.0
        fb_tid = (
            pos_ovr.get(sym)
            if pos_ovr.get(sym) in {"partner", "me"}
            else (
                sym_defs.get(sym)
                if sym_defs.get(sym) in {"partner", "me"}
                else ("me" if sym in SELF_DEFAULT_SYMBOLS else def_trader)
            )
        )

        matched_lots = [x for x in (lots_grouped_sym.get(sym) or ()) if x.get("direction") == live_dir]
        lot_qty_sum = sum(float(x["qty"]) for x in matched_lots)
        slices: list[dict[str, Any]] = []
        if matched_lots and lot_qty_sum > EPS:
            if lot_qty_sum >= live_qty - EPS:
                scale = live_qty / lot_qty_sum
                for lot in matched_lots:
                    eff_tid = (
                        lot["trader_id"]
                        if lot.get("is_manual_trader") or pos_ovr.get(sym) not in {"partner", "me"}
                        else pos_ovr[sym]
                    )
                    q_part = float(lot["qty"]) * scale
                    u_part = live_unreal * (float(lot["qty"]) / lot_qty_sum)
                    slices.append(
                        {
                            "trader_id": eff_tid,
                            "qty": q_part,
                            "cost": float(lot["price"]),
                            "unreal": u_part,
                            "exec_id": lot["exec_id"],
                            "trade_date": lot["trade_date"],
                        }
                    )
            else:
                for lot in matched_lots:
                    eff_tid = (
                        lot["trader_id"]
                        if lot.get("is_manual_trader") or pos_ovr.get(sym) not in {"partner", "me"}
                        else pos_ovr[sym]
                    )
                    q_part = float(lot["qty"])
                    u_part = live_unreal * (q_part / live_qty)
                    slices.append(
                        {
                            "trader_id": eff_tid,
                            "qty": q_part,
                            "cost": float(lot["price"]),
                            "unreal": u_part,
                            "exec_id": lot["exec_id"],
                            "trade_date": lot["trade_date"],
                        }
                    )
                rem_q = live_qty - lot_qty_sum
                slices.append(
                    {
                        "trader_id": fb_tid,
                        "qty": rem_q,
                        "cost": live_cost,
                        "unreal": live_unreal * (rem_q / live_qty),
                        "exec_id": "",
                        "trade_date": "",
                    }
                )
        else:
            slices.append(
                {
                    "trader_id": fb_tid,
                    "qty": live_qty,
                    "cost": live_cost,
                    "unreal": live_unreal,
                    "exec_id": "",
                    "trade_date": "",
                }
            )

        by_tid: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for sl in slices:
            by_tid[sl["trader_id"]].append(sl)

        for tid, items in by_tid.items():
            q_sum = sum(float(x["qty"]) for x in items)
            if q_sum <= EPS:
                continue
            u_sum = sum(float(x["unreal"]) for x in items)
            c_w = sum(float(x["qty"]) * float(x["cost"]) for x in items)
            c_avg = (c_w / q_sum) if q_sum > EPS else live_cost
            mv_usd = q_sum * live_px * mult * (-1.0 if live_dir == "short" else 1.0)
            cost_basis = q_sum * c_avg * mult
            u_pct = (u_sum / cost_basis * 100.0) if cost_basis > EPS else None
            eids = [x["exec_id"] for x in items if x.get("exec_id")]
            tdates = sorted({x["trade_date"] for x in items if x.get("trade_date")})
            tdate_str = tdates[-1] if tdates else ""

            unreal_by_trader[tid] += u_sum
            unreal_by_sym[sym]["all"] += u_sum
            unreal_by_sym[sym][tid] += u_sum
            open_qty_by_sym[sym] += q_sum * (-1.0 if live_dir == "short" else 1.0)
            open_lots_out.append(
                {
                    "lot_key": f"{sym}|{live_dir}|{tid}",
                    "exec_id": eids[0] if eids else "",
                    "exec_ids": eids,
                    "trade_date": tdate_str,
                    "symbol": sym,
                    "name_zh": nl.get(sym, ""),
                    "direction": live_dir,
                    "direction_zh": live_dir_zh,
                    "trader_id": tid,
                    "trader_name": names.get(tid, tid),
                    "qty": q_sum,
                    "cost_price": c_avg,
                    "market_price": live_px,
                    "market_value_usd": mv_usd,
                    "unrealized_pnl_usd": u_sum,
                    "unrealized_pct": u_pct,
                    "source_zh": "成交配对" if eids else "实盘持仓",
                }
            )

    open_lots_out.sort(key=lambda x: abs(float(x.get("unrealized_pnl_usd") or 0.0)), reverse=True)

    # 2. 结算台账与累计待结
    settle_list = list(settlements or ())
    settled_by_trader: dict[str, float] = {"partner": 0.0, "me": 0.0}
    for s in settle_list:
        tid = s.get("trader_id")
        if tid in settled_by_trader:
            settled_by_trader[tid] += float(s.get("amount_usd") or 0.0)

    cum_since_coop: dict[str, float] = {"partner": 0.0, "me": 0.0}
    for rt in all_rts:
        if rt["trade_date"] >= coop_start and rt["trader_id"] in cum_since_coop:
            cum_since_coop[rt["trader_id"]] += float(rt["net_pnl_usd"])
    for bf in all_borrows:
        if bf["value_date"] >= coop_start and bf["trader_id"] in cum_since_coop:
            cum_since_coop[bf["trader_id"]] += float(bf["fee_usd"])

    # 3. 区间切片與融资利息（融资利息归「我」单独列示，不改变交易盈亏恒等式）
    int_raw = interest_summary or {}
    mi_usd = float(int_raw.get("net_usd") or 0.0)
    margin_interest = {
        "net_usd": mi_usd,
        "trader_id": "me",
        "trader_name": names.get("me", "我"),
        "from_date": str(int_raw.get("from_date") or ""),
        "to_date": str(int_raw.get("to_date") or ""),
    }

    win_rts_all = [rt for rt in all_rts if start_iso <= rt["trade_date"] <= end_iso and _match_sym(rt["symbol"])]
    win_borrows_all = [bf for bf in all_borrows if start_iso <= bf["value_date"] <= end_iso and _match_sym(bf["symbol"])]

    def _build_card(tid: str) -> dict[str, Any]:
        rts = win_rts_all if tid == "all" else [r for r in win_rts_all if r["trader_id"] == tid]
        bfs = win_borrows_all if tid == "all" else [b for b in win_borrows_all if b["trader_id"] == tid]
        trade_net = sum(float(r["net_pnl_usd"]) for r in rts)
        borrow_sum = sum(float(b["fee_usd"]) for b in bfs)
        total_net = trade_net + borrow_sum
        mi_part = mi_usd if tid in {"me", "all"} else 0.0
        wins = sum(1 for r in rts if float(r["net_pnl_usd"]) > 1e-9)
        losses = sum(1 for r in rts if float(r["net_pnl_usd"]) < -1e-9)
        win_rate = round(wins / (wins + losses) * 100.0, 1) if (wins + losses) > 0 else None
        unreal = (unreal_by_trader["partner"] + unreal_by_trader["me"]) if tid == "all" else unreal_by_trader.get(tid, 0.0)
        out = {
            "trader_id": tid,
            "name": "合计" if tid == "all" else names.get(tid, tid),
            "trade_net_pnl_usd": trade_net,
            "borrow_fee_usd": borrow_sum,
            "margin_interest_usd": mi_part,
            "net_pnl_usd": total_net,
            "net_after_interest_usd": total_net + mi_part,
            "trade_count": len(rts),
            "win_rate_pct": win_rate,
            "unrealized_pnl_usd": unreal,
        }
        if tid in {"partner", "me"}:
            cum_net = cum_since_coop[tid]
            settled = settled_by_trader[tid]
            out["cum_since_coop_usd"] = cum_net
            out["settled_usd"] = settled
            out["unsettled_usd"] = cum_net - settled
        return out

    cards = {"partner": _build_card("partner"), "me": _build_card("me"), "all": _build_card("all")}

    view_rts = win_rts_all if active_trader == "all" else [r for r in win_rts_all if r["trader_id"] == active_trader]
    view_rts_out = [dict(r, name_zh=nl.get(r["symbol"], "")) for r in view_rts]
    matched_open_lots = [x for x in open_lots_out if _match_sym(x["symbol"])]
    view_open_lots = (
        matched_open_lots if active_trader == "all" else [x for x in matched_open_lots if x["trader_id"] == active_trader]
    )
    win_fills_all = [
        fl for fl in sim["merged_fills"] if start_iso <= fl["trade_date"] <= end_iso and _match_sym(fl["symbol"])
    ]
    view_fills = win_fills_all if active_trader == "all" else [f for f in win_fills_all if f["trader_id"] == active_trader]
    view_fills_out = [dict(f, name_zh=nl.get(f["symbol"], "")) for f in view_fills]

    # 4. 按股票汇总（覆盖区间已实现 + 当前未平仓持仓）
    def _ensure_sym_bucket(s: str) -> dict[str, Any]:
        return sym_bucket.setdefault(
            s,
            {
                "symbol": s,
                "name_zh": nl.get(s, ""),
                "net_pnl_usd": 0.0,
                "partner_pnl_usd": 0.0,
                "me_pnl_usd": 0.0,
                "borrow_fee_usd": 0.0,
                "unrealized_pnl_usd": unreal_by_sym[s]["all"],
                "partner_unreal_usd": unreal_by_sym[s]["partner"],
                "me_unreal_usd": unreal_by_sym[s]["me"],
                "trade_count": 0,
                "open_qty": open_qty_by_sym.get(s, 0.0),
                "default_trader": sym_defs.get(s, ""),
            },
        )

    sym_bucket: dict[str, dict[str, Any]] = {}
    for rt in win_rts_all:
        b = _ensure_sym_bucket(rt["symbol"])
        val = float(rt["net_pnl_usd"])
        b["net_pnl_usd"] += val
        if rt["trader_id"] == "partner":
            b["partner_pnl_usd"] += val
        else:
            b["me_pnl_usd"] += val
        b["trade_count"] += 1
    for bf in win_borrows_all:
        b = _ensure_sym_bucket(bf["symbol"])
        fee = float(bf["fee_usd"])
        b["borrow_fee_usd"] += fee
        b["net_pnl_usd"] += fee
        if bf["trader_id"] == "partner":
            b["partner_pnl_usd"] += fee
        else:
            b["me_pnl_usd"] += fee
    for lot in matched_open_lots:
        _ensure_sym_bucket(lot["symbol"])

    by_symbol = sorted(
        sym_bucket.values(),
        key=lambda x: (abs(x["net_pnl_usd"]) + abs(x["unrealized_pnl_usd"])),
        reverse=True,
    )

    # 5. 总账核对灯
    reconcile: dict[str, Any] = {"ok": True, "has_gap": False, "gap_usd": 0.0, "date": ""}
    if broker_daily_realized_usd is not None and all_dates:
        latest_day = all_dates[-1]
        local_day_usd = sum(
            float(ef["broker_rpnl_usd"])
            for ef in sim["enriched"]
            if ef["trade_date"] == latest_day and ef["broker_rpnl_usd"] is not None
        )
        gap = float(broker_daily_realized_usd) - local_day_usd
        reconcile = {
            "ok": abs(gap) < 2.0,
            "has_gap": abs(gap) >= 2.0,
            "date": latest_day,
            "gap_usd": gap,
            "broker_daily_realized_usd": float(broker_daily_realized_usd),
            "local_daily_realized_usd": local_day_usd,
        }

    open_summary = {
        "total_count": len(open_lots_out),
        "view_count": len(view_open_lots),
        "market_value_usd": sum(float(x.get("market_value_usd") or 0.0) for x in view_open_lots),
        "unrealized_pnl_usd": sum(float(x.get("unrealized_pnl_usd") or 0.0) for x in view_open_lots),
    }

    return {
        "ok": True,
        "config": cfg,
        "active_trader": active_trader,
        "start_date": start_iso,
        "end_date": end_iso,
        "default_start": default_start.isoformat(),
        "cutoff_date": cutoff.isoformat(),
        "earliest_date": all_dates[0] if all_dates else start_iso,
        "symbol_filter": sym_clean,
        "account": {"net_liquidation_usd": net_liquidation_usd, "daily_pnl_usd": daily_pnl_usd},
        "cards": cards,
        "margin_interest": margin_interest,
        "reconcile": reconcile,
        "round_trips": view_rts_out,
        "fills": view_fills_out,
        "open_lots": view_open_lots,
        "open_summary": open_summary,
        "by_symbol": by_symbol,
        "settlements": settle_list,
        "flex_meta": {"coverage_from": coverage_from, "coverage_to": coverage_to},
    }


def export_subbook_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["日期", "股票", "名称", "买均价", "卖均价", "数量", "佣金", "盈亏", "归属"])
    for rt in report.get("round_trips") or ():
        o_px = f"{rt['open_avg_price']:.2f}" if rt.get("open_avg_price") is not None else ""
        c_px = f"{rt['close_avg_price']:.2f}" if rt.get("close_avg_price") is not None else ""
        row = [
            rt.get("trade_date", ""),
            rt.get("symbol", ""),
            rt.get("name_zh", ""),
            o_px,
            c_px,
            f"{rt.get('qty', 0):g}",
            f"{-abs(float(rt.get('comm_usd') or 0.0)):.2f}",
            f"{float(rt.get('net_pnl_usd') or 0.0):.2f}",
            rt.get("trader_name", ""),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])
    return "\ufeff" + buf.getvalue()


def export_fills_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["美东交易日", "时间(香港)", "股票", "名称", "方向", "数量", "成交价", "成交额", "佣金", "券商盈亏", "来源", "归属"])
    for fl in report.get("fills") or ():
        rpnl = "" if fl.get("broker_rpnl_usd") is None else f"{float(fl['broker_rpnl_usd']):.2f}"
        row = [
            fl.get("trade_date", ""),
            fl.get("time_hkt", ""),
            fl.get("symbol", ""),
            fl.get("name_zh", ""),
            fl.get("side_zh", ""),
            f"{fl.get('qty', 0):g}",
            f"{float(fl.get('avg_price') or 0.0):.2f}",
            f"{float(fl.get('amount_usd') or 0.0):.2f}",
            f"{-abs(float(fl.get('comm_usd') or 0.0)):.2f}",
            rpnl,
            fl.get("source_zh", ""),
            fl.get("trader_name", ""),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])
    return "\ufeff" + buf.getvalue()


def export_positions_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["股票", "名称", "方向", "数量", "成本价", "现价", "市值", "浮盈", "浮盈%", "开仓日", "来源", "归属"])
    for lot in report.get("open_lots") or ():
        upct = "" if lot.get("unrealized_pct") is None else f"{float(lot['unrealized_pct']):.2f}%"
        row = [
            lot.get("symbol", ""),
            lot.get("name_zh", ""),
            lot.get("direction_zh", "多"),
            f"{lot.get('qty', 0):g}",
            f"{float(lot.get('cost_price') or 0.0):.2f}",
            f"{float(lot.get('market_price') or 0.0):.2f}",
            f"{float(lot.get('market_value_usd') or 0.0):.2f}",
            f"{float(lot.get('unrealized_pnl_usd') or 0.0):.2f}",
            upct,
            lot.get("trade_date", ""),
            lot.get("source_zh", ""),
            lot.get("trader_name", ""),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])
    return "\ufeff" + buf.getvalue()
