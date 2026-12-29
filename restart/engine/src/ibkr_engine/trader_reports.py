"""多归属分账报告核心引擎（ADR-0024 v11）：整户 FIFO 先核算、多归属动态分账、借券/分红/利息同源对齐。

核心铁律：
1. 交易日统一按美东交易日（trade_date）：优先取 Flex 官方 tradeDate；实时成交按 America/New_York 推算
   （周末顺延至周一，美东 20:00 及之后夜盘顺延至下一美股工作日）。
2. 全美金（USD）统一折算：非 USD 成交按 Flex fxRateToBase 折算为 USD（HKD 缺省兜底 0.1282）。
3. 切归属绝不改变总账（恒等式保证）：
   - 先在整户层按 (account_key, contract_key) 统一完成全局跨日 FIFO 配对；
   - 仅当单笔成交属于真实平仓（cqty_pair > EPS 或 券商回报非零 realized_pnl）才计入已实现，含 0 盈亏真实平仓；
   - 反手成交按 close_qty / open_qty 拆分平仓腿 (close_leg) 与开仓腿 (exec)，按数量等比切分佣金与归属。
   - 归属人（含已停用但有历史成员）决定盈亏归属，sum(owners) 永远 100% 恒等于账户合计。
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
from ibkr_engine.flex_confirm import flex_overdue_cutoff, flex_status_fields
from ibkr_engine.gifted_stock import take_out_gift_fills, take_out_gift_positions
from ibkr_engine.lot_pairing import EPS, _simulate_contract, contract_key_for_fill, order_contract_fills
from ibkr_engine.owner_defaults import SOLO_DEFAULTS
from ibkr_engine.pnl_reports import _normalize_all_fills
from ibkr_engine.store_ledger_reports import _VALID_PERSON_ID_RE, normalize_utc_iso

ET = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")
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
    """优先使用 Flex trade_date；否则委托 us_session.equity_trade_date 按 23×5 规则推算（自动跳过节假日）。"""
    from ibkr_engine.us_session import equity_trade_date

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
        return equity_trade_date(dt).isoformat()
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
        "traders": SOLO_DEFAULTS.catalog,
        "default_trader": SOLO_DEFAULTS.default_trader,
        "default_view_trader": SOLO_DEFAULTS.default_view_trader,
        "coop_start_date": SOLO_DEFAULTS.start_date,
        "pre_start_trader": SOLO_DEFAULTS.pre_start_trader,
        "symbol_defaults": {},
        "position_overrides": {},
        "self_symbols": list(SOLO_DEFAULTS.self_symbols), "gifted_stocks": {},
    }
    if not isinstance(cfg, dict):
        return base
    out = dict(base)
    out.update({k: v for k, v in cfg.items() if k in base and v is not None})
    return out


def _build_owner_catalog(
    people: list[dict[str, Any]] | None,
    cfg: dict[str, Any],
    default_owner_id: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str], str]:
    """构建完整归属名录（含停用历史归属），确保 sum(owners) 恒等于合计。"""
    catalog: list[dict[str, Any]] = []
    seen: set[str] = set()
    names: dict[str, str] = SOLO_DEFAULTS.names
    for item in cfg.get("traders") or []:
        if isinstance(item, dict) and str(item.get("id") or "") and str(item.get("name") or "").strip():
            names[str(item["id"])] = str(item["name"]).strip()

    if people:
        for p in people:
            pid = str(p.get("id") or "").strip()
            if not pid or pid in seen:
                continue
            seen.add(pid)
            nm = str(p.get("name") or "").strip() or names.get(pid, pid)
            names[pid] = nm
            catalog.append(
                {
                    "id": pid,
                    "name": nm,
                    "role": str(p.get("role") or ""),
                    "active": bool(p.get("active", True)),
                    "is_default": bool(p.get("is_default", False)),
                    "builtin": bool(p.get("builtin", pid in {"me", "partner"})),
                }
            )
    else:
        for item in cfg.get("traders") or []:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            if not pid or pid in seen:
                continue
            seen.add(pid)
            nm = str(item.get("name") or "").strip() or pid
            names[pid] = nm
            catalog.append(
                {
                    "id": pid,
                    "name": nm,
                    "role": "",
                    "active": True,
                    "is_default": pid == cfg.get("default_trader", "me"),
                    "builtin": pid in {"me", "partner"},
                }
            )

    def_id = str(default_owner_id or "").strip()
    if not def_id or def_id not in seen:
        def_cands = [o["id"] for o in catalog if o["is_default"] and o["active"]]
        if def_cands:
            def_id = def_cands[0]
        else:
            cfg_def = str(cfg.get("default_trader") or "me")
            def_id = cfg_def if cfg_def in seen else (catalog[0]["id"] if catalog else "me")

    return catalog, names, def_id


def _lookup_assignment(assignments: dict[Any, str], exec_id: str, leg_kind: str = "exec") -> str | None:
    if not assignments:
        return None
    from ibkr_engine.fill_notices import exec_family

    fam = exec_family(exec_id)
    if leg_kind == "close_leg":
        for cand in (("close_leg", exec_id), ("close_leg", fam) if fam else None):
            val = assignments.get(cand) if cand is not None else None
            if val and _VALID_PERSON_ID_RE.match(str(val)):
                return str(val)
    for cand in (("exec", exec_id), exec_id, ("exec", fam) if fam else None, fam or None):
        val = assignments.get(cand) if cand is not None else None
        if val and _VALID_PERSON_ID_RE.match(str(val)):
            return str(val)
    return None


def _resolve_from_default_history(
    *,
    symbol: str,
    trade_date: str,
    utc_ts: str,
    cfg: dict[str, Any],
    default_history: list[dict[str, Any]] | None,
    default_owner: str,
) -> str:
    coop_start = str(cfg.get("coop_start_date") or "")
    pre_trader = str(cfg.get("pre_start_trader") or "me")
    if not _VALID_PERSON_ID_RE.match(pre_trader):
        pre_trader = "me"
    sym_u = str(symbol or "").upper()
    ts_utc = ""
    if utc_ts:
        try:
            ts_utc = normalize_utc_iso(utc_ts)
        except Exception:
            ts_utc = ""
    if not ts_utc and trade_date:
        try:
            ts_utc = normalize_utc_iso(trade_date)
        except Exception:
            ts_utc = ""

    if default_history:
        # 1) 标的专属规则（按生效时间戳取最近一条，空白表示清除覆盖）
        sym_rule_owner: str | None = None
        for h in default_history:
            rk = str(h.get("rule_kind") or h.get("scope") or "")
            rsym = str(h.get("rule_key") or h.get("symbol") or "").upper()
            eff = str(h.get("effective_from_ts") or "")
            if rk == "symbol_default" and rsym == sym_u and (not ts_utc or eff <= ts_utc):
                sym_rule_owner = str(h.get("owner_id") or "").strip()
        if sym_rule_owner and _VALID_PERSON_ID_RE.match(sym_rule_owner):
            return sym_rule_owner

        if sym_u in (cfg.get("self_symbols") or ()) and not (sym_rule_owner == ""):
            return "me"

        # 1.5) 合作起始日前区间恒走合作前默认归属（往返调整 coop_start_date 时无需删除历史默认变更记录）
        coop_utc = normalize_utc_iso(coop_start) if coop_start else ""
        if (trade_date and coop_start and trade_date < coop_start) or (ts_utc and coop_utc and ts_utc < coop_utc):
            return pre_trader

        # 2) 按成交/记账时刻有效默认归属（不随未来改默认而回溯篡改历史！）
        hist_default: str | None = None
        for h in default_history:
            rk = str(h.get("rule_kind") or h.get("scope") or "")
            eff = str(h.get("effective_from_ts") or "")
            oid = str(h.get("owner_id") or "").strip()
            if rk == "default" and _VALID_PERSON_ID_RE.match(oid) and (not ts_utc or eff <= ts_utc):
                hist_default = oid
        if hist_default:
            return hist_default

    if trade_date and coop_start and trade_date < coop_start:
        return pre_trader
    sym_def = (cfg.get("symbol_defaults") or {}).get(sym_u)
    if sym_def and _VALID_PERSON_ID_RE.match(str(sym_def)):
        return str(sym_def)
    if sym_u in (cfg.get("self_symbols") or ()):
        return "me"
    def_trader = str(cfg.get("default_trader") or default_owner or "me")
    return def_trader if _VALID_PERSON_ID_RE.match(def_trader) else "me"


def resolve_trader_id(
    *,
    exec_id: str,
    symbol: str,
    trade_date: str,
    assignments: dict[Any, str],
    cfg: dict[str, Any],
    utc_ts: str = "",
    leg_kind: str = "exec",
    default_history: list[dict[str, Any]] | None = None,
    default_owner: str = "me",
) -> tuple[str, bool]:
    explicit = _lookup_assignment(assignments, exec_id, leg_kind=leg_kind)
    if explicit:
        return explicit, True
    resolved = _resolve_from_default_history(
        symbol=symbol,
        trade_date=trade_date,
        utc_ts=utc_ts,
        cfg=cfg,
        default_history=default_history,
        default_owner=default_owner,
    )
    return resolved, False


def _enrich_fills_with_traders(
    fills: list[dict[str, Any]],
    raw_by_id: dict[str, dict[str, Any]],
    assignments: dict[Any, str],
    cfg: dict[str, Any],
    names: dict[str, str],
    *,
    default_history: list[dict[str, Any]] | None = None,
    default_owner: str = "me",
    overdue_cutoff: str = "",
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """为标准化成交补齐美东交易日、汇率折算、默认/显式归属与对账状态。"""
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
        ef["contract_key"] = contract_key_for_fill(ef)

        ef.update(flex_status_fields(raw, ef["trade_date"], overdue_cutoff))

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

    from ibkr_engine.store_owner_ledger import resolve_whole_order_owners

    order_owners = resolve_whole_order_owners(
        enriched,
        assignments,
        resolve_default_fn=lambda f0: _resolve_from_default_history(
            symbol=f0["symbol"],
            trade_date=f0["trade_date"],
            utc_ts=str(f0.get("utc_ts") or ""),
            cfg=cfg,
            default_history=default_history,
            default_owner=default_owner,
        ),
    )
    for ef in enriched:
        own = order_owners[str(ef.get("order_key") or ef["exec_id"])]
        c_ids = list(own.get("conflict_owners") or ())
        c_reason = (f"同单历史归属冲突（{' / '.join(names.get(c, c) for c in c_ids)}），请确认整单归属") if own.get("owner_conflict") else ""
        ef["trader_id"] = own["trader_id"]
        ef["trader_name"] = names.get(own["trader_id"], own["trader_id"])
        ef["is_manual_trader"] = bool(own["is_manual_trader"])
        ef["close_trader_id"] = own["close_trader_id"]
        ef["close_trader_name"] = names.get(own["close_trader_id"], own["close_trader_id"])
        ef["is_manual_close_trader"] = bool(own["is_manual_close_trader"])
        ef["owner_conflict"], ef["conflict_owners"], ef["conflict_reason"] = bool(own.get("owner_conflict")), c_ids, c_reason
    return enriched, by_exec_id


def _fill_leg_status(ef: dict[str, Any], pairing_map: dict[str, dict[str, Any]]) -> tuple[str, str]:
    pinfo = pairing_map.get(ef["exec_id"]) or {}
    cqty = float(pinfo.get("close_qty") or 0.0)
    oqty = float(pinfo.get("open_qty") or 0.0)
    rem = float(pinfo.get("remaining_open_qty") or 0.0)
    consumed_open = max(0.0, oqty - rem) if oqty > EPS else 0.0
    rpnl = ef.get("broker_rpnl_usd")
    has_closed = (cqty > EPS) or (consumed_open > EPS) or (rpnl is not None and abs(float(rpnl)) > 1e-9)
    has_open_rem = rem > EPS
    if has_closed and has_open_rem:
        return "partial", "已平仓 · 持仓中"
    if has_closed:
        return "closed", "已平仓"
    if has_open_rem or oqty > EPS:
        return "open", "持仓中"
    return "none", "—"


def _build_close_round_trips(
    enriched: list[dict[str, Any]],
    by_exec_id: dict[str, dict[str, Any]],
    pairing_map: dict[str, dict[str, Any]],
    names: dict[str, str],
    merged_fills_by_exec: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """甄别真实平仓（含人工匹配组、反手平仓腿与 0 盈亏平仓）并按原始平仓挂单逐单展示（同一挂单多笔成交合一，不同挂单不合并）。"""
    from ibkr_engine.manual_matching import (
        build_close_fill_records,
        index_order_owner_effects,
        index_order_quantities,
        resolve_round_trip_owner_targets,
        resolve_round_trip_switch_targets,
    )

    close_fill_records = build_close_fill_records(enriched, by_exec_id, pairing_map, names)
    order_eids, close_owner_effect = index_order_owner_effects(by_exec_id, pairing_map, close_fill_records)
    order_index = index_order_quantities(by_exec_id, pairing_map)

    grouped: dict[tuple[str, str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for rec in close_fill_records:
        grouped[(rec["trade_date"], rec["symbol"], rec["sec_type"], rec["direction"], rec["trader_id"], str(rec["order_key"]))].append(rec)

    round_trips: list[dict[str, Any]] = []
    for (td, sym, st, direction, tid, close_ok), items in grouped.items():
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
        sw_targets, sw_eids = resolve_round_trip_switch_targets(items_sorted, by_exec_id, order_index)
        mm_ids: list[str] = []
        for x in items_sorted:
            mid = str(x.get("manual_match_id") or "")
            if mid and mid not in mm_ids:
                mm_ids.append(mid)
        has_pending = any(x["pairing_flag"] == "pending_reconcile" for x in items_sorted)

        # 收集非截断完整关联挂单（开仓挂单 + 平仓挂单），标注人工匹配组与拆单匹配股数
        linked_seen: dict[tuple[str, str, str], dict[str, Any]] = {}
        linked_orders: list[dict[str, Any]] = []
        for x in items_sorted:
            mid = str(x.get("manual_match_id") or "")
            open_qmap = x.get("open_qty_by_eid") or {}
            for oeid in x["open_eids"]:
                mo = merged_fills_by_exec.get(oeid)
                key = ("open", mo["order_key"] if mo else oeid, mid)
                oq_add = float(open_qmap.get(oeid) or 0.0)
                if key not in linked_seen and mo is not None:
                    if mid:
                        lo_targets = [{"kind": "manual_match", "id": mid}]
                        leg_tk = "manual_match"
                        leg_tid = x["trader_id"]
                        leg_tname = x["trader_name"]
                    else:
                        lo_targets = [{"kind": "exec", "id": eid} for eid in (mo.get("exec_ids") or ())]
                        leg_tk = "exec"
                        leg_tid = mo.get("trader_id") or ""
                        leg_tname = mo.get("trader_name") or ""
                    entry = dict(
                        mo,
                        leg_role="open",
                        leg_role_zh="开仓",
                        leg_target_kind=leg_tk,
                        leg_trader_id=leg_tid,
                        leg_trader_name=leg_tname,
                        leg_switch_targets=lo_targets,
                        manual_match_id=mid,
                        matched_qty=oq_add if oq_add > EPS else None,
                    )
                    linked_seen[key] = entry
                    linked_orders.append(entry)
                elif key in linked_seen and oq_add > EPS:
                    linked_seen[key]["matched_qty"] = float(linked_seen[key].get("matched_qty") or 0.0) + oq_add
        for x in items_sorted:
            mid = str(x.get("manual_match_id") or "")
            mo = merged_fills_by_exec.get(x["exec_id"])
            key = ("close", mo["order_key"] if mo else x["exec_id"], mid)
            if key not in linked_seen and mo is not None:
                if mid:
                    lo_targets = [{"kind": "manual_match", "id": mid}]
                    leg_tk = "manual_match"
                else:
                    lo_targets = [{"kind": x["target_kind"], "id": eid} for eid in (mo.get("exec_ids") or ())]
                    leg_tk = x["target_kind"]
                entry = dict(
                    mo,
                    leg_role="close",
                    leg_role_zh="平仓",
                    leg_target_kind=leg_tk,
                    leg_trader_id=x["trader_id"] if mid else (mo.get("trader_id") or ""),
                    leg_trader_name=x["trader_name"] if mid else (mo.get("trader_name") or ""),
                    leg_switch_targets=lo_targets,
                    manual_match_id=mid,
                    matched_qty=float(x["qty"]),
                    owner_effect=close_owner_effect.get(close_ok, "none"),
                )
                linked_seen[key] = entry
                linked_orders.append(entry)
            elif key in linked_seen:
                linked_seen[key]["matched_qty"] = float(linked_seen[key].get("matched_qty") or 0.0) + float(x["qty"])
        linked_orders.sort(key=lambda lo: (lo.get("trade_date", ""), lo.get("sort_ts", ""), lo.get("order_key", "")))

        rt_id = f"{td}|{sym}|{st}|{direction}|{tid}|{close_ok}"
        round_trips.append(
            {
                "round_trip_id": rt_id,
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
                "buy_avg_price": open_px_avg if direction == "long" else close_px_avg,
                "sell_avg_price": close_px_avg if direction == "long" else open_px_avg,
                "comm_usd": tot_comm,
                "net_pnl_usd": tot_pnl,
                "ret_pct": (tot_pnl / cost_usd) if cost_usd > EPS else None,
                "fill_count": len(items_sorted),
                "close_exec_ids": eids,
                "switch_exec_ids": sw_eids,
                "switch_targets": sw_targets,
                "owner_targets": sw_targets or resolve_round_trip_owner_targets(items_sorted, by_exec_id, order_eids),
                "linked_orders": linked_orders,
                "pairing_flag": "pending_reconcile" if has_pending else "ok",
                "owner_conflict": any(bool(x.get("owner_conflict")) for x in items_sorted),
                "conflict_reason": next((str(x.get("conflict_reason") or "") for x in items_sorted if x.get("owner_conflict")), ""),
                "has_manual_match": bool(mm_ids),
                "manual_match_ids": mm_ids,
                "currency": first["currency"],
                "fx_rate": first["fx_rate"],
            }
        )
    round_trips.sort(key=lambda r: (r["trade_date"], r["sort_ts"], r["symbol"]), reverse=True)
    return round_trips


def _short_owners_on_value_date(
    short_intervals_by_sym: dict[str, list[dict[str, Any]]],
    symbol: str,
    value_date: str,
) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    sym_u = str(symbol or "").upper()
    vdate = str(value_date or "")[:10]
    if not vdate or not sym_u:
        return out
    for iv in short_intervals_by_sym.get(sym_u, ()):
        if iv["open_date"] <= vdate <= iv["close_date"]:
            qty = float(iv["qty"])
            if qty > EPS:
                out[iv["trader_id"]] += qty
    return out


def _long_owners_on_ex_date(
    long_intervals_by_sym: dict[str, list[dict[str, Any]]],
    symbol: str,
    ex_date: str,
) -> dict[str, float]:
    """统计除息日开盘前仍持有多头仓位的归属分布（open_date < ex_date <= close_date）。"""
    out: dict[str, float] = defaultdict(float)
    sym_u = str(symbol or "").upper()
    ex_d = str(ex_date or "")[:10]
    if not ex_d or not sym_u:
        return out
    for iv in long_intervals_by_sym.get(sym_u, ()):
        if iv["open_date"] < ex_d <= iv["close_date"]:
            qty = float(iv["qty"])
            if qty > EPS:
                out[iv["trader_id"]] += qty
    return out


def _allocate_borrow_fees(
    borrow_fees: list[dict[str, Any]] | None,
    short_intervals_by_sym: dict[str, list[dict[str, Any]]],
    cfg: dict[str, Any],
    assignments: dict[Any, str],
    default_history: list[dict[str, Any]] | None,
    default_owner: str,
) -> list[dict[str, Any]]:
    """按 value_date 当日卖空持仓比例分配借券费，支持显式覆写 ('bf', fee_key)。"""
    allocated: list[dict[str, Any]] = []
    for bf in borrow_fees or ():
        vdate = str(bf.get("value_date") or "")[:10]
        sym = str(bf.get("symbol") or "").upper()
        fkey = str(bf.get("fee_key") or "").strip()
        fee_usd = float(bf.get("fee_usd") or 0.0)
        if not vdate or not sym or abs(fee_usd) <= 1e-9:
            continue

        short_qty_by_trader = _short_owners_on_value_date(short_intervals_by_sym, sym, vdate)
        active_owners = [tid for tid, sq in short_qty_by_trader.items() if sq > EPS]
        is_shared = len(active_owners) > 1

        explicit = assignments.get(("bf", fkey)) if fkey else None
        if not is_shared and explicit and _VALID_PERSON_ID_RE.match(str(explicit)):
            allocated.append(
                {
                    "fee_key": fkey,
                    "value_date": vdate,
                    "symbol": sym,
                    "trader_id": str(explicit),
                    "fee_usd": fee_usd,
                    "is_split_shared": False,
                }
            )
            continue

        tot_sq = sum(short_qty_by_trader.values())
        if tot_sq > EPS:
            for tid, sq in short_qty_by_trader.items():
                if sq > EPS:
                    allocated.append(
                        {
                            "fee_key": fkey,
                            "value_date": vdate,
                            "symbol": sym,
                            "trader_id": tid,
                            "fee_usd": fee_usd * (sq / tot_sq),
                            "is_split_shared": is_shared,
                        }
                    )
        else:
            fb_tid = _resolve_from_default_history(
                symbol=sym,
                trade_date=vdate,
                utc_ts="",
                cfg=cfg,
                default_history=default_history,
                default_owner=default_owner,
            )
            allocated.append(
                {
                    "fee_key": fkey,
                    "value_date": vdate,
                    "symbol": sym,
                    "trader_id": fb_tid,
                    "fee_usd": fee_usd,
                    "is_split_shared": False,
                }
            )
    return allocated


def _round_cents_largest_remainder(shares: list[tuple[str, float]], total_usd: float) -> dict[str, float]:
    tot_cents = int(round(float(total_usd) * 100.0))
    if not shares:
        return {}
    weight_sum = sum(w for _, w in shares)
    if weight_sum <= EPS:
        return {shares[0][0]: round(tot_cents / 100.0, 2)}
    exact = [(tid, tot_cents * (w / weight_sum)) for tid, w in shares]
    floors = [(tid, int(val)) for tid, val in exact]
    rem = tot_cents - sum(c for _, c in floors)
    by_frac = sorted(
        [(idx, exact[idx][1] - floors[idx][1]) for idx in range(len(exact))],
        key=lambda x: (-x[1], exact[x[0]][0]),
    )
    step = 1 if rem >= 0 else -1
    for i in range(abs(rem)):
        idx = by_frac[i % len(by_frac)][0]
        floors[idx] = (floors[idx][0], floors[idx][1] + step)
    out: dict[str, float] = {}
    for tid, cents in floors:
        out[tid] = round(out.get(tid, 0.0) + cents / 100.0, 2)
    return out


def _allocate_flex_dividends(
    flex_dividends: list[dict[str, Any]] | None,
    long_intervals_by_sym: dict[str, list[dict[str, Any]]],
    cfg: dict[str, Any],
    assignments: dict[Any, str],
    default_history: list[dict[str, Any]] | None,
    default_owner: str,
) -> list[dict[str, Any]]:
    """按除息日（exDate 前一日收盘仍持有：open_date < exDate <= close_date）FIFO 多头份额分摊股息；无 exDate 或无实盘持仓按默认规则归属。"""
    out: list[dict[str, Any]] = []
    for dv in flex_dividends or ():
        dkey = str(dv.get("div_key") or "").strip()
        sym = str(dv.get("symbol") or "").upper()
        ex_d = str(dv.get("ex_date") or "").strip()[:10]
        pay_d = str(dv.get("pay_date") or dv.get("report_date") or "").strip()[:10]
        amt = float(dv.get("amount_usd") or 0.0)
        if not dkey or abs(amt) < 1e-9:
            continue

        long_by_trader = _long_owners_on_ex_date(long_intervals_by_sym, sym, ex_d) if ex_d else defaultdict(float)
        active_owners = [tid for tid, lq in long_by_trader.items() if lq > EPS]
        is_shared = len(active_owners) > 1

        explicit = assignments.get(("div", dkey))
        if not is_shared and explicit and _VALID_PERSON_ID_RE.match(str(explicit)):
            out.append(dict(dv, trader_id=str(explicit), amount_usd=round(amt, 2), entry_date=pay_d or ex_d, is_split_shared=False))
            continue

        tot_lq = sum(long_by_trader.values())
        if ex_d and tot_lq > EPS:
            split = _round_cents_largest_remainder(sorted(long_by_trader.items()), amt)
            emitted = [(tid, part_usd) for tid, part_usd in split.items() if abs(part_usd) >= 0.01 or len(split) == 1]
            for tid, part_usd in emitted:
                out.append(dict(dv, trader_id=tid, amount_usd=part_usd, entry_date=pay_d or ex_d, is_split_shared=is_shared))
        else:
            fb_tid = _resolve_from_default_history(
                symbol=sym,
                trade_date=pay_d or ex_d,
                utc_ts="",
                cfg=cfg,
                default_history=default_history,
                default_owner=default_owner,
            )
            out.append(dict(dv, trader_id=fb_tid, amount_usd=round(amt, 2), entry_date=pay_d or ex_d, is_split_shared=False))
    return out


def _simulate_intervals_from_store(store: Any) -> dict[str, Any]:
    cached_fn = getattr(store, "cached_observed_executions", None)
    raw_execs = cached_fn() if callable(cached_fn) else [dict(r) for r in store.list_observed_executions()]
    mm_groups = store.list_manual_match_groups() if hasattr(store, "list_manual_match_groups") else None
    return _simulate_all_subbooks(
        raw_execs,
        store.list_manual_pairings(),
        store.list_ledger_owner_assignments(),
        store.get_trader_config(),
        None,
        default_history=store.get_owner_default_history(),
        default_owner=store.get_default_trade_person(),
        manual_match_groups=mm_groups,
    )


def build_dividend_owner_context(store: Any) -> dict[str, Any]:
    """一次性预计算批量 Flex 股息归属判定所需的全表 FIFO 区间与配置上下文，消除循环内 N+1 重算。"""
    return {
        "assignments": store.list_ledger_owner_assignments(),
        "cfg": store.get_trader_config(),
        "default_history": store.get_owner_default_history(),
        "default_owner": store.get_default_trade_person(),
        "sim": _simulate_intervals_from_store(store),
    }


def resolve_single_dividend_owner(
    store: Any,
    *,
    div_key: str,
    symbol: str,
    ex_date: str = "",
    pay_date: str = "",
    precomputed: dict[str, Any] | None = None,
) -> str:
    """判定 Flex 股息是否唯一归属单一成员；多归属按持仓拆分的股息返回空串以避免误吞并手工分红。"""
    ctx = precomputed if precomputed is not None else build_dividend_owner_context(store)
    assignments = ctx["assignments"]
    cfg = ctx["cfg"]
    default_history = ctx["default_history"]
    default_owner = ctx["default_owner"]
    sym = str(symbol or "").strip().upper()
    ex_d = str(ex_date or "").strip()[:10]
    pay_d = str(pay_date or "").strip()[:10]

    sim = ctx["sim"]
    if ex_d and sym:
        owners = _long_owners_on_ex_date(sim.get("long_intervals_by_sym") or {}, sym, ex_d)
        active = [tid for tid, qty in owners.items() if qty > EPS]
        if len(active) > 1:
            return ""
        if len(active) == 1:
            explicit = assignments.get(("div", str(div_key or "").strip()))
            if explicit and _VALID_PERSON_ID_RE.match(str(explicit)):
                return str(explicit)
            return active[0]

    explicit = assignments.get(("div", str(div_key or "").strip()))
    if explicit and _VALID_PERSON_ID_RE.match(str(explicit)):
        return str(explicit)
    return _resolve_from_default_history(
        symbol=sym,
        trade_date=pay_d or ex_d,
        utc_ts="",
        cfg=cfg,
        default_history=default_history,
        default_owner=default_owner,
    )


def find_split_shared_targets(store: Any, items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """检查批量改属目标中属于多归属按持仓拆分的 (div/bf) 记录。"""
    div_targets = {tid for tk, tid in items if tk == "div" and tid}
    bf_targets = {tid for tk, tid in items if tk == "bf" and tid}
    if not div_targets and not bf_targets:
        return []
    sim = _simulate_intervals_from_store(store)
    long_iv = sim.get("long_intervals_by_sym") or {}
    short_iv = sim.get("short_intervals_by_sym") or {}
    div_map = {str(d.get("div_key") or "").strip(): d for d in store.list_flex_dividends()} if div_targets else {}
    bf_map = {str(b.get("fee_key") or "").strip(): b for b in store.list_flex_borrow_fees()} if bf_targets else {}

    blocked: list[tuple[str, str]] = []
    for tk, tid in items:
        if tk == "div":
            dv = div_map.get(tid)
            if dv:
                ex_d = str(dv.get("ex_date") or "").strip()[:10]
                sym = str(dv.get("symbol") or "").upper()
                owners = _long_owners_on_ex_date(long_iv, sym, ex_d) if ex_d else {}
                if sum(1 for q in owners.values() if q > EPS) > 1:
                    blocked.append((tk, tid))
        elif tk == "bf":
            bf = bf_map.get(tid)
            if bf:
                vdate = str(bf.get("value_date") or "")[:10]
                sym = str(bf.get("symbol") or "").upper()
                owners = _short_owners_on_value_date(short_iv, sym, vdate)
                if sum(1 for q in owners.values() if q > EPS) > 1:
                    blocked.append((tk, tid))
    return blocked


def _merge_order_fills_view(
    enriched: list[dict[str, Any]],
    names: dict[str, str],
    pairing_map: dict[str, dict[str, Any]],
    exec_mm_owner: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """按 (trade_date, order_key, trader_id) 合并成交记录供核账与弹窗展示，并映射 position_status。"""
    mm_map = exec_mm_owner or {}
    order_fill_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        mm_inf = mm_map.get(ef["exec_id"])
        eff_tid = str(mm_inf["owner_id"]) if mm_inf else ef["trader_id"]
        order_fill_groups[(ef["trade_date"], ef["order_key"], eff_tid)].append(ef)

    merged_fills: list[dict[str, Any]] = []
    by_exec: dict[str, dict[str, Any]] = {}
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
        open_x = sorted((x for x in items_s if not x["reconciled"]), key=lambda x: x["source_kind"])  # flex_missing 优先
        if open_x:
            rec_ok, skind, szh, rzh = False, open_x[0]["source_kind"], open_x[0]["source_zh"], open_x[0]["reconcile_zh"]
        elif all(x.get("source_kind") == "flex_backfill" for x in items_s):
            rec_ok, skind, szh, rzh = True, "flex_backfill", "Flex补齐", "补齐"
        else:
            rec_ok, skind, szh, rzh = True, "verified", "已对账", "已对账"

        statuses = {_fill_leg_status(x, pairing_map)[0] for x in items_s}
        if "partial" in statuses or ("closed" in statuses and "open" in statuses):
            pstat, pstat_zh = "partial", "已平仓 · 持仓中"
        elif "open" in statuses:
            pstat, pstat_zh = "open", "持仓中"
        elif "closed" in statuses:
            pstat, pstat_zh = "closed", "已平仓"
        else:
            pstat, pstat_zh = "none", "—"

        fills_detail = []
        sw_targets: list[dict[str, str]] = []
        sw_seen: set[tuple[str, str]] = set()
        for x in items_s:
            pst, pst_zh = _fill_leg_status(x, pairing_map)
            mm_inf = mm_map.get(x["exec_id"])
            x_tid = str(mm_inf["owner_id"]) if mm_inf else x["trader_id"]
            x_mids = list(mm_inf.get("match_ids") or ()) if mm_inf else []
            if x_mids:
                for mid in x_mids:
                    if ("manual_match", mid) not in sw_seen:
                        sw_seen.add(("manual_match", mid))
                        sw_targets.append({"kind": "manual_match", "id": mid})
            elif ("exec", x["exec_id"]) not in sw_seen:
                sw_seen.add(("exec", x["exec_id"]))
                sw_targets.append({"kind": "exec", "id": x["exec_id"]})
            fills_detail.append(
                {
                    "exec_id": x["exec_id"],
                    "trade_date": x["trade_date"],
                    "time_hkt": x.get("time_hkt") or "",
                    "utc_ts": x.get("utc_ts") or "",
                    "symbol": x["symbol"],
                    "side": x["side"],
                    "side_zh": "买入" if x["side"] == "BOT" else "卖出",
                    "qty": float(x["qty"]),
                    "price": float(x["price"]),
                    "comm_usd": float(x["comm_usd"]),
                    "broker_rpnl_usd": x["broker_rpnl_usd"],
                    "source_kind": x["source_kind"],
                    "source_zh": x["source_zh"],
                    "reconcile_zh": x["reconcile_zh"],
                    "trader_id": x_tid,
                    "trader_name": names.get(x_tid, x_tid),
                    "target_kind": "manual_match" if x_mids else "exec",
                    "target_id": ",".join(x_mids) if x_mids else x["exec_id"],
                    "position_status": pst,
                    "position_status_zh": pst_zh,
                }
            )

        obj = {
            "order_key": f"{td}|{okey}|{tid}",
            "raw_order_key": okey,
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
            "reconcile_zh": rzh,
            "position_status": pstat,
            "position_status_zh": pstat_zh,
            "trader_id": tid,
            "trader_name": names.get(tid, tid),
            "is_manual_trader": any(bool(x.get("is_manual_trader")) for x in items_s),
            "owner_conflict": any(bool(x.get("owner_conflict")) for x in items_s),
            "conflict_owners": list(first.get("conflict_owners") or ()),
            "conflict_reason": str(first.get("conflict_reason") or ""),
            "switch_targets": sw_targets,
            "fill_count": len(items_s),
            "exec_ids": [x["exec_id"] for x in items_s],
            "fills_detail": fills_detail,
        }
        merged_fills.append(obj)
        for eid in obj["exec_ids"]:
            by_exec[eid] = obj
    merged_fills.sort(key=lambda x: (x["trade_date"], x["sort_ts"], x["symbol"]), reverse=True)
    return merged_fills, by_exec


def _simulate_all_subbooks(
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    assignments: dict[Any, str],
    cfg: dict[str, Any],
    borrow_fees: list[dict[str, Any]] | None,
    cache_key: tuple | None = None,
    *,
    default_history: list[dict[str, Any]] | None = None,
    people: list[dict[str, Any]] | None = None,
    default_owner: str | None = None,
    flex_dividends: list[dict[str, Any]] | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
    overdue_cutoff: str = "",
) -> dict[str, Any]:
    if cache_key is not None:
        with _SUBBOOK_CACHE_LOCK:
            hit = _SUBBOOK_CACHE.get(cache_key)
            if hit is not None:
                _SUBBOOK_CACHE.move_to_end(cache_key)
                return hit

    catalog, names, eff_default_owner = _build_owner_catalog(people, cfg, default_owner)

    raw_by_id: dict[str, dict[str, Any]] = {}
    for r in raw_executions or ():
        d = dict(r) if not isinstance(r, dict) else r
        eid = str(d.get("exec_id") or "").strip()
        if eid:
            raw_by_id[eid] = d

    fills = _normalize_all_fills(list(raw_executions or ()))
    enriched, by_exec_id = _enrich_fills_with_traders(
        fills,
        raw_by_id,
        assignments,
        cfg,
        names,
        default_history=default_history,
        default_owner=eff_default_owner,
        overdue_cutoff=overdue_cutoff,
    )
    enriched, gift = take_out_gift_fills(enriched, by_exec_id, cfg)

    from ibkr_engine.manual_matching import (
        build_exec_manual_owner_map,
        group_manual_matches_by_ack,
        simulate_contract_with_manual_groups,
    )

    manual_by_ack: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for rule in manual_pairings or ():
        cid = str(rule.get("close_exec_id") or "").strip()
        cf = by_exec_id.get(cid)
        if cf is not None:
            manual_by_ack[(str(cf.get("account") or "default"), cf["contract_key"])].append(dict(rule))

    mm_groups_by_ack = group_manual_matches_by_ack(by_exec_id, manual_match_groups)

    by_ack: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        by_ack[(str(ef.get("account") or "default"), ef["contract_key"])].append(ef)

    pairing_map: dict[str, dict[str, Any]] = {}
    manual_acks: set[tuple[str, str]] = set()
    for ack, items in by_ack.items():
        ordered = order_contract_fills(items)
        res = simulate_contract_with_manual_groups(
            ordered, manual_by_ack.get(ack, []), mm_groups_by_ack.get(ack, []), with_candidates=False
        )
        if any(bool(v.get("contract_open_lots_changed")) for v in res.values()):
            manual_acks.add(ack)
        pairing_map.update(res)

    open_lots_all: list[dict[str, Any]] = []
    short_intervals_by_sym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    long_intervals_by_sym: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        pinfo = pairing_map.get(ef["exec_id"]) or {}
        rem = float(pinfo.get("remaining_open_qty") or 0.0)
        oqty = float(pinfo.get("open_qty") or 0.0)
        if rem > EPS and oqty > EPS:
            ef_q = float(ef.get("qty") or 0.0)
            open_lots_all.append(
                {
                    "exec_id": ef["exec_id"],
                    "account": str(ef.get("account") or "default"),
                    "contract_key": ef["contract_key"],
                    "con_id": int(ef.get("con_id") or 0),
                    "symbol": ef["symbol"],
                    "sec_type": ef["sec_type"],
                    "currency": ef["currency"],
                    "fx_rate": float(ef.get("fx_rate") or 1.0),
                    "multiplier": float(ef.get("multiplier") or 1.0),
                    "trader_id": ef["trader_id"],
                    "trader_name": ef["trader_name"],
                    "is_manual_trader": bool(ef.get("is_manual_trader")),
                    "owner_conflict": bool(ef.get("owner_conflict")),
                    "conflict_reason": str(ef.get("conflict_reason") or ""),
                    "side": ef["side"],
                    "direction": "long" if ef["side"] == "BOT" else "short",
                    "trade_date": ef["trade_date"],
                    "qty": rem,
                    "price": float(ef["price"]),
                    "open_comm_usd": float(ef.get("comm_usd") or 0.0) * (rem / ef_q) if ef_q > EPS else 0.0,
                }
            )
            if ef["side"] == "SLD":
                short_intervals_by_sym[ef["symbol"]].append(
                    {"trader_id": ef["trader_id"], "open_date": ef["trade_date"], "close_date": "9999-12-31", "qty": rem}
                )
            else:
                long_intervals_by_sym[ef["symbol"]].append(
                    {"trader_id": ef["trader_id"], "open_date": ef["trade_date"], "close_date": "9999-12-31", "qty": rem}
                )
        for pair in pinfo.get("close_pairings") or ():
            of = by_exec_id.get(pair["open_exec_id"])
            od = of["trade_date"] if of else pair.get("open_date", "")
            pq = float(pair.get("qty") or 0.0)
            if pq <= EPS:
                continue
            if pair.get("direction") == "short":
                s_owner = str(pair.get("match_owner_id") or (of["trader_id"] if of else ef["close_trader_id"]))
                short_intervals_by_sym[ef["symbol"]].append(
                    {"trader_id": s_owner, "open_date": od, "close_date": ef["trade_date"], "qty": pq}
                )
            elif pair.get("direction") == "long":
                lot_owner = str(pair.get("match_owner_id") or (of["trader_id"] if of else ef["close_trader_id"]))
                long_intervals_by_sym[ef["symbol"]].append(
                    {"trader_id": lot_owner, "open_date": od, "close_date": ef["trade_date"], "qty": pq}
                )

    exec_mm_owner = build_exec_manual_owner_map(by_exec_id, manual_match_groups)
    merged_fills, merged_by_exec = _merge_order_fills_view(enriched, names, pairing_map, exec_mm_owner)
    round_trips = _build_close_round_trips(enriched, by_exec_id, pairing_map, names, merged_by_exec)
    allocated_borrows = _allocate_borrow_fees(borrow_fees, short_intervals_by_sym, cfg, assignments, default_history, eff_default_owner)
    allocated_dividends = _allocate_flex_dividends(flex_dividends, long_intervals_by_sym, cfg, assignments, default_history, eff_default_owner)
    all_trade_dates = sorted({ef["trade_date"] for ef in enriched if ef["trade_date"]})

    # 反向索引：每笔成交关联的 round_trip_id
    rt_by_exec: dict[str, list[str]] = defaultdict(list)
    for rt in round_trips:
        for eid in rt.get("close_exec_ids") or ():
            rt_by_exec[eid].append(rt["round_trip_id"])
        for lo in rt.get("linked_orders") or ():
            for oeid in lo.get("exec_ids") or ():
                rt_by_exec[oeid].append(rt["round_trip_id"])
    for mf in merged_fills:
        ids = []
        seen_ids = set()
        for eid in mf.get("exec_ids") or ():
            for rid in rt_by_exec.get(eid, ()):
                if rid not in seen_ids:
                    seen_ids.add(rid)
                    ids.append(rid)
        mf["linked_round_trip_ids"] = ids

    result = {
        "enriched": enriched,
        "round_trips": round_trips,
        "merged_fills": merged_fills,
        "merged_by_exec": merged_by_exec,
        "open_lots": open_lots_all,
        "long_intervals_by_sym": dict(long_intervals_by_sym),
        "short_intervals_by_sym": dict(short_intervals_by_sym),
        "allocated_borrows": allocated_borrows,
        "allocated_dividends": allocated_dividends,
        "all_trade_dates": all_trade_dates,
        "owner_catalog": catalog,
        "owner_names": names,
        "default_owner": eff_default_owner,
        "manual_acks": manual_acks, "gift": gift,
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
    assignments: dict[Any, str],
    trader_config: dict[str, Any] | None,
    settlements: list[dict[str, Any]] | None = None,
    borrow_fees: list[dict[str, Any]] | None = None,
    interest_summary: dict[str, Any] | None = None,
    interest_vouchers: list[dict[str, Any]] | None = None,
    flex_dividends: list[dict[str, Any]] | None = None,
    people: list[dict[str, Any]] | None = None,
    default_history: list[dict[str, Any]] | None = None,
    default_owner: str | None = None,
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
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = _default_trader_cfg(trader_config)
    coop_start = str(cfg.get("coop_start_date") or "")
    cutoff_day = flex_overdue_cutoff(coverage_to)
    sim = _simulate_all_subbooks(
        overdue_cutoff=cutoff_day,
        raw_executions=raw_executions,
        manual_pairings=manual_pairings,
        assignments=assignments,
        cfg=cfg,
        borrow_fees=borrow_fees,
        cache_key=None if cache_key is None else (cache_key, cutoff_day),
        default_history=default_history,
        people=people,
        default_owner=default_owner,
        flex_dividends=flex_dividends,
        manual_match_groups=manual_match_groups,
    )

    catalog: list[dict[str, Any]] = [dict(o) for o in sim["owner_catalog"]]
    names: dict[str, str] = dict(sim["owner_names"])
    eff_default_owner: str = sim["default_owner"]
    known_owner_ids = {o["id"] for o in catalog}

    all_rts: list[dict[str, Any]] = sim["round_trips"]
    all_borrows: list[dict[str, Any]] = sim["allocated_borrows"]
    all_divs: list[dict[str, Any]] = sim["allocated_dividends"]
    all_dates: list[str] = sim["all_trade_dates"]
    merged_by_exec: dict[str, dict[str, Any]] = sim["merged_by_exec"]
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

    tf_clean = str(trader_filter or "").strip()
    if tf_clean == "all" or tf_clean in known_owner_ids:
        active_trader = tf_clean
    else:
        dv = str(cfg.get("default_view_trader") or "all")
        active_trader = dv if (dv == "all" or dv in known_owner_ids) else eff_default_owner
    sym_clean = str(symbol_filter or "").strip().upper()
    nl = name_lookup or {}
    sym_exact = False
    if sym_clean.startswith("="):
        sym_exact = True
        sym_clean = sym_clean[1:].strip()

    def _match_sym(sym: str) -> bool:
        if not sym_clean:
            return True
        su = str(sym or "").upper()
        if sym_exact:
            return su == sym_clean
        if sym_clean in su:
            return True
        zh = str(nl.get(su, "") or "").upper()
        return bool(zh and sym_clean in zh)

    # 1. 实盘持仓未实现浮盈浮亏归因与关联开仓挂单
    pos_ovr = cfg.get("position_overrides") or {}
    pos_ovr_upper = {str(k).upper(): v for k, v in pos_ovr.items()}
    sym_defs = cfg.get("symbol_defaults") or {}

    pos_by_ck: dict[str, dict[str, Any]] = {}
    for p in take_out_gift_positions(live_positions, sim):
        pd = dict(p) if isinstance(p, dict) else {
            "symbol": getattr(p, "symbol", ""),
            "sec_type": getattr(p, "sec_type", "STK"),
            "con_id": getattr(p, "con_id", 0),
            "currency": getattr(p, "currency", "USD"),
            "contract_desc": getattr(p, "contract_desc", "") or getattr(p, "local_symbol", ""),
            "local_symbol": getattr(p, "local_symbol", ""),
            "expiry": getattr(p, "expiry", ""),
            "strike": getattr(p, "strike", 0.0),
            "right": getattr(p, "right", ""),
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
        sec_t = str(pd.get("sec_type") or "STK").strip().upper() or "STK"
        ccy_p = str(pd.get("currency") or "USD").strip().upper() or "USD"
        con_p = int(pd.get("con_id") or 0)
        desc_p = str(pd.get("contract_desc") or pd.get("local_symbol") or "").strip()
        if not desc_p and sec_t != "STK":
            exp_p = str(pd.get("expiry") or "").strip()
            strike_p = str(pd.get("strike") or "").strip()
            right_p = str(pd.get("right") or "").strip()
            desc_p = f"{sym} {exp_p} {strike_p}{right_p}".strip() if (exp_p or strike_p or right_p) else f"{sym} ({sec_t})"
        ck = contract_key_for_fill({
            "symbol": sym,
            "sec_type": sec_t,
            "currency": ccy_p,
            "con_id": con_p,
            "contract_desc": desc_p or sym,
        })
        pd["symbol"] = sym
        pd["sec_type"] = sec_t
        pd["currency"] = ccy_p
        pd["con_id"] = con_p
        pd["contract_key"] = ck
        pos_by_ck[ck] = pd

    open_lots_out: list[dict[str, Any]] = []
    unreal_by_trader: dict[str, float] = defaultdict(float)
    unreal_by_sym: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    open_qty_by_sym: dict[str, float] = defaultdict(float)

    lots_grouped_ck: dict[str, list[dict[str, Any]]] = defaultdict(list)
    lots_grouped_sym_type: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    pos_sym_type_counts: dict[tuple[str, str], int] = defaultdict(int)
    for pd in pos_by_ck.values():
        pos_sym_type_counts[(pd["symbol"], pd["sec_type"])] += 1
    for lot in sim["open_lots"]:
        l_ck = str(lot.get("contract_key") or contract_key_for_fill(lot))
        lots_grouped_ck[l_ck].append(lot)
        lots_grouped_sym_type[(lot["symbol"], str(lot.get("sec_type") or "STK").upper())].append(lot)

    for ck, pd in pos_by_ck.items():
        sym = pd["symbol"]
        sec_t = pd["sec_type"]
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
        ovr_raw = pos_ovr.get(ck) or pos_ovr_upper.get(ck.upper()) or pos_ovr.get(sym) or pos_ovr_upper.get(sym.upper())
        fb_tid = (
            str(ovr_raw)
            if ovr_raw and _VALID_PERSON_ID_RE.match(str(ovr_raw))
            else _resolve_from_default_history(
                symbol=sym,
                trade_date=cutoff.isoformat(),
                utc_ts="",
                cfg=cfg,
                default_history=default_history,
                default_owner=eff_default_owner,
            )
        )

        ck_lots = lots_grouped_ck.get(ck) or []
        if not ck_lots and pos_sym_type_counts[(sym, sec_t)] == 1:
            pd_con = int(pd.get("con_id") or 0)
            ck_lots = [
                x for x in (lots_grouped_sym_type.get((sym, sec_t)) or ())
                if pd_con == 0 or int(x.get("con_id") or 0) in (0, pd_con)
            ]
        matched_lots = [x for x in ck_lots if x.get("direction") == live_dir]
        lot_qty_sum = sum(float(x["qty"]) for x in matched_lots)
        manual_acks_set = sim.get("manual_acks") or ()
        eff_mult = 1.0 if sec_t == "STK" else mult
        slices: list[dict[str, Any]] = []
        if matched_lots and lot_qty_sum > EPS:
            if lot_qty_sum >= live_qty - EPS:
                scale = live_qty / lot_qty_sum
                for lot in matched_lots:
                    eff_tid = lot["trader_id"]
                    q_part = float(lot["qty"]) * scale
                    lot_has_manual = (str(lot.get("account") or "default"), ck) in manual_acks_set
                    if lot_has_manual and live_px > EPS:
                        lm = 1.0 if sec_t == "STK" else float(lot.get("multiplier") or eff_mult or 1.0)
                        lfx = float(lot.get("fx_rate") or 1.0)
                        lcomm = float(lot.get("open_comm_usd") or 0.0) * scale
                        u_part = ((live_px - float(lot["price"])) if live_dir == "long" else (float(lot["price"]) - live_px)) * q_part * lm * lfx - lcomm
                    else:
                        u_part = live_unreal * (float(lot["qty"]) / lot_qty_sum)
                    slices.append(
                        {"trader_id": eff_tid, "qty": q_part, "cost": float(lot["price"]), "unreal": u_part, "exec_id": lot["exec_id"], "trade_date": lot["trade_date"], "owner_conflict": bool(lot.get("owner_conflict")), "conflict_reason": str(lot.get("conflict_reason") or "")}
                    )
            else:
                for lot in matched_lots:
                    eff_tid = lot["trader_id"]
                    q_part = float(lot["qty"])
                    lot_has_manual = (str(lot.get("account") or "default"), ck) in manual_acks_set
                    if lot_has_manual and live_px > EPS:
                        lm = 1.0 if sec_t == "STK" else float(lot.get("multiplier") or eff_mult or 1.0)
                        lfx = float(lot.get("fx_rate") or 1.0)
                        lcomm = float(lot.get("open_comm_usd") or 0.0)
                        u_part = ((live_px - float(lot["price"])) if live_dir == "long" else (float(lot["price"]) - live_px)) * q_part * lm * lfx - lcomm
                    else:
                        u_part = live_unreal * (q_part / live_qty)
                    slices.append(
                        {"trader_id": eff_tid, "qty": q_part, "cost": float(lot["price"]), "unreal": u_part, "exec_id": lot["exec_id"], "trade_date": lot["trade_date"], "owner_conflict": bool(lot.get("owner_conflict")), "conflict_reason": str(lot.get("conflict_reason") or "")}
                    )
                rem_q = live_qty - lot_qty_sum
                slices.append({"trader_id": fb_tid, "qty": rem_q, "cost": live_cost, "unreal": live_unreal * (rem_q / live_qty), "exec_id": "", "trade_date": "", "has_unmatched": True})
        else:
            slices.append({"trader_id": fb_tid, "qty": live_qty, "cost": live_cost, "unreal": live_unreal, "exec_id": "", "trade_date": "", "has_unmatched": True})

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
            has_unmatched_slice = any(x.get("has_unmatched") for x in items)
            sw_targets = [{"kind": "exec", "id": eid} for eid in eids]
            if has_unmatched_slice:
                sw_targets.append({"kind": "pos", "id": ck})
            tdates = sorted({x["trade_date"] for x in items if x.get("trade_date")})
            tdate_str = tdates[-1] if tdates else ""

            linked_orders: list[dict[str, Any]] = []
            seen_lo: set[str] = set()
            for eid in eids:
                mo = merged_by_exec.get(eid)
                if mo is not None and mo["order_key"] not in seen_lo:
                    seen_lo.add(mo["order_key"])
                    lo_targets = [{"kind": "exec", "id": xid} for xid in (mo.get("exec_ids") or ())]
                    linked_orders.append(dict(mo, leg_role="open", leg_role_zh="建仓", leg_target_kind="exec", leg_switch_targets=lo_targets))
            linked_orders.sort(key=lambda lo: (lo.get("trade_date", ""), lo.get("sort_ts", "")))

            unreal_by_trader[tid] += u_sum
            unreal_by_sym[sym]["all"] += u_sum
            unreal_by_sym[sym][tid] += u_sum
            open_qty_by_sym[sym] += q_sum * (-1.0 if live_dir == "short" else 1.0)
            known_owner_ids.add(tid)
            if tid not in names:
                names[tid] = tid
            open_lots_out.append(
                {
                    "lot_key": f"{ck}|{live_dir}|{tid}",
                    "contract_key": ck,
                    "sec_type": sec_t,
                    "exec_id": eids[0] if eids else "",
                    "exec_ids": eids,
                    "switch_targets": sw_targets,
                    "linked_orders": linked_orders,
                    "trade_date": tdate_str,
                    "symbol": sym,
                    "name_zh": nl.get(sym, ""),
                    "direction": live_dir,
                    "direction_zh": live_dir_zh,
                    "trader_id": tid,
                    "trader_name": names.get(tid, tid),
                    "owner_conflict": any(bool(x.get("owner_conflict")) for x in items),
                    "conflict_reason": next((str(x.get("conflict_reason") or "") for x in items if x.get("owner_conflict")), ""),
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

    # 2. 统一已分配分润（排除待复核重复项）
    settle_list = list(settlements or ())
    settled_by_trader: dict[str, float] = defaultdict(float)
    for s in settle_list:
        if s.get("needs_review"):
            continue
        tid = str(s.get("trader_id") or "").strip()
        if tid:
            settled_by_trader[tid] += float(s.get("amount_usd") or 0.0)

    cum_since_coop: dict[str, float] = defaultdict(float)
    for rt in all_rts:
        if rt["trade_date"] >= coop_start:
            cum_since_coop[rt["trader_id"]] += float(rt["net_pnl_usd"])
    for bf in all_borrows:
        if bf["value_date"] >= coop_start:
            cum_since_coop[bf["trader_id"]] += float(bf["fee_usd"])

    # 3. 融资利息凭证（优先新凭证表，严格过滤待复核重叠期间以免重复/错配，兜底旧 summary）
    has_voucher_ledger = bool(interest_vouchers)
    active_vouchers = [v for v in (interest_vouchers or ()) if not v.get("superseded") and not v.get("pending_reconcile")]
    pending_vouchers = [v for v in (interest_vouchers or ()) if not v.get("superseded") and v.get("pending_reconcile")]
    pending_mi_usd = 0.0
    for pv in pending_vouchers:
        v_end = str(pv.get("to_date") or pv.get("post_date") or "")[:10]
        if v_end and not (start_iso <= v_end <= end_iso):
            continue
        pending_mi_usd += float(pv.get("amount_usd") or 0.0)
    int_by_trader: dict[str, float] = defaultdict(float)
    if has_voucher_ledger:
        mi_usd = 0.0
        for v in active_vouchers:
            vkey = str(v.get("interest_key") or "")
            v_end = str(v.get("to_date") or v.get("post_date") or "")[:10]
            if v_end and not (start_iso <= v_end <= end_iso):
                continue
            v_amt = float(v.get("amount_usd") or 0.0)
            mi_usd += v_amt
            explicit = assignments.get(("int", vkey))
            tid = str(explicit) if (explicit and _VALID_PERSON_ID_RE.match(str(explicit))) else (
                "me" if "me" in known_owner_ids else eff_default_owner
            )
            int_by_trader[tid] += v_amt
    else:
        int_raw = interest_summary or {}
        mi_usd = float(int_raw.get("net_usd") or 0.0)
        int_by_trader["me" if "me" in known_owner_ids else eff_default_owner] = mi_usd
    margin_interest = {
        "net_usd": mi_usd,
        "pending_interest_usd": round(pending_mi_usd, 2),
        "trader_id": "me",
        "trader_name": names.get("me", "我"),
        "from_date": str((interest_summary or {}).get("from_date") or ""),
        "to_date": str((interest_summary or {}).get("to_date") or ""),
    }

    win_rts_all = [rt for rt in all_rts if start_iso <= rt["trade_date"] <= end_iso and _match_sym(rt["symbol"])]
    win_borrows_all = [bf for bf in all_borrows if start_iso <= bf["value_date"] <= end_iso and _match_sym(bf["symbol"])]
    win_divs_all = [
        dv
        for dv in all_divs
        if start_iso <= str(dv.get("entry_date") or dv.get("pay_date") or dv.get("report_date") or "")[:10] <= end_iso
        and _match_sym(dv.get("symbol", ""))
    ]

    # 补充流水里出现的已停用/历史归属 ID
    for r in win_rts_all:
        known_owner_ids.add(r["trader_id"])
    for b in win_borrows_all:
        known_owner_ids.add(b["trader_id"])
    for d in win_divs_all:
        known_owner_ids.add(d["trader_id"])
    for tid in set(settled_by_trader) | set(cum_since_coop):
        if tid:
            known_owner_ids.add(tid)

    ordered_owner_ids = [o["id"] for o in catalog]
    for tid in sorted(known_owner_ids):
        if tid not in ordered_owner_ids:
            ordered_owner_ids.append(tid)
            catalog.append({"id": tid, "name": names.get(tid, tid), "role": "", "active": False, "is_default": False, "builtin": tid in {"me", "partner"}})

    def _build_card(tid: str) -> dict[str, Any]:
        rts = win_rts_all if tid == "all" else [r for r in win_rts_all if r["trader_id"] == tid]
        bfs = win_borrows_all if tid == "all" else [b for b in win_borrows_all if b["trader_id"] == tid]
        dvs = win_divs_all if tid == "all" else [d for d in win_divs_all if d["trader_id"] == tid]
        trade_net = sum(float(r["net_pnl_usd"]) for r in rts)
        borrow_sum = sum(float(b["fee_usd"]) for b in bfs)
        div_sum = sum(float(d["amount_usd"]) for d in dvs)
        total_net = trade_net + borrow_sum
        mi_part = mi_usd if tid == "all" else int_by_trader.get(tid, 0.0)
        wins = sum(1 for r in rts if float(r["net_pnl_usd"]) > 1e-9)
        losses = sum(1 for r in rts if float(r["net_pnl_usd"]) < -1e-9)
        win_rate = round(wins / (wins + losses) * 100.0, 1) if (wins + losses) > 0 else None
        unreal = sum(unreal_by_trader.values()) if tid == "all" else unreal_by_trader.get(tid, 0.0)
        out = {
            "trader_id": tid,
            "name": "合计" if tid == "all" else names.get(tid, tid),
            "trade_net_pnl_usd": trade_net,
            "borrow_fee_usd": borrow_sum,
            "dividend_usd": div_sum,
            "margin_interest_usd": mi_part,
            "net_pnl_usd": total_net,
            "net_after_interest_usd": total_net + mi_part + div_sum,
            "trade_count": len(rts),
            "win_rate_pct": win_rate,
            "unrealized_pnl_usd": unreal,
        }
        if tid != "all":
            cum_net = cum_since_coop.get(tid, 0.0)
            settled = settled_by_trader.get(tid, 0.0)
            out["cum_since_coop_usd"] = cum_net
            out["settled_usd"] = settled
            out["unsettled_usd"] = cum_net - settled
        return out

    cards: dict[str, dict[str, Any]] = {"all": _build_card("all")}
    owners_out: list[dict[str, Any]] = []
    for o in catalog:
        c = _build_card(o["id"])
        cards[o["id"]] = c
        owners_out.append({**o, **c})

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

    # 4. 按股票汇总（动态归属字典，含笔数/胜率/总盈利/总亏损/总盈亏供「个股」图表与统一表格使用）
    sym_bucket: dict[str, dict[str, Any]] = {}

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
                "unrealized_pnl_usd": unreal_by_sym[s].get("all", 0.0),
                "partner_unreal_usd": unreal_by_sym[s].get("partner", 0.0),
                "me_unreal_usd": unreal_by_sym[s].get("me", 0.0),
                "by_owner_pnl": defaultdict(float),
                "by_owner_total_pnl": defaultdict(float),
                "trade_count": 0,
                "closed_count": 0,
                "win_count": 0,
                "loss_count": 0,
                "gross_win_usd": 0.0,
                "gross_loss_usd": 0.0,
                "open_qty": open_qty_by_sym.get(s, 0.0),
                "default_trader": sym_defs.get(s, ""),
            },
        )

    for rt in view_rts:
        b = _ensure_sym_bucket(rt["symbol"])
        val = float(rt["net_pnl_usd"])
        b["net_pnl_usd"] += val
        b["by_owner_pnl"][rt["trader_id"]] += val
        b["by_owner_total_pnl"][rt["trader_id"]] += val
        if rt["trader_id"] == "partner":
            b["partner_pnl_usd"] += val
        elif rt["trader_id"] == "me":
            b["me_pnl_usd"] += val
        b["trade_count"] += 1
        b["closed_count"] += 1
        if val > 1e-9:
            b["win_count"] += 1
            b["gross_win_usd"] += val
        elif val < -1e-9:
            b["loss_count"] += 1
            b["gross_loss_usd"] += val
    view_borrows = (
        win_borrows_all
        if active_trader == "all"
        else [bf for bf in win_borrows_all if bf["trader_id"] == active_trader]
    )
    for bf in view_borrows:
        b = _ensure_sym_bucket(bf["symbol"])
        fee = float(bf["fee_usd"])
        b["borrow_fee_usd"] += fee
        b["net_pnl_usd"] += fee
        b["by_owner_pnl"][bf["trader_id"]] += fee
        b["by_owner_total_pnl"][bf["trader_id"]] += fee
        if bf["trader_id"] == "partner":
            b["partner_pnl_usd"] += fee
        elif bf["trader_id"] == "me":
            b["me_pnl_usd"] += fee
    for lot in view_open_lots:
        b = _ensure_sym_bucket(lot["symbol"])
        uval = float(lot.get("unrealized_pnl_usd") or 0.0)
        b["by_owner_total_pnl"][lot["trader_id"]] += uval
    for b in sym_bucket.values():
        b["by_owner_pnl"] = {k: round(v, 2) for k, v in b["by_owner_pnl"].items()}
        b["by_owner_total_pnl"] = {k: round(v, 2) for k, v in b["by_owner_total_pnl"].items()}
        b["unrealized_pnl_usd"] = round(
            sum(
                float(lot.get("unrealized_pnl_usd") or 0.0)
                for lot in view_open_lots
                if lot["symbol"] == b["symbol"]
            ),
            2,
        )
        b["total_pnl_usd"] = round(float(b["net_pnl_usd"]) + float(b["unrealized_pnl_usd"]), 2)
        decided = int(b["win_count"]) + int(b["loss_count"])
        b["win_rate_pct"] = round(b["win_count"] / decided * 100.0, 1) if decided > 0 else None
        b["owners_summary"] = " · ".join(
            f"{names.get(oid, oid)} {amt:+.2f}"
            for oid, amt in sorted(b["by_owner_total_pnl"].items(), key=lambda kv: abs(kv[1]), reverse=True)
        )

    by_symbol = sorted(
        sym_bucket.values(),
        key=lambda x: (abs(x["net_pnl_usd"]) + abs(x["unrealized_pnl_usd"])),
        reverse=True,
    )

    reconcile: dict[str, Any] = {"ok": True, "has_gap": False, "gap_usd": 0.0, "date": ""}
    if broker_daily_realized_usd is not None and all_dates:
        latest_day = all_dates[-1]
        local_day_usd = sum(
            float(ef["broker_rpnl_usd"])
            for ef in (*sim["enriched"], *sim["gift"]["sales"])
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

    from ibkr_engine.trader_daily_reports import enrich_cards_and_build_daily

    by_day, daily_totals = enrich_cards_and_build_daily(
        cards=cards, owners_out=owners_out, win_fills_all=win_fills_all,
        view_fills=view_fills, view_rts=view_rts, view_borrows=view_borrows,
    )

    return {
        "ok": True,
        "config": cfg,
        "people": catalog,
        "default_owner": eff_default_owner,
        "active_trader": active_trader,
        "start_date": start_iso,
        "end_date": end_iso,
        "default_start": default_start.isoformat(),
        "cutoff_date": cutoff.isoformat(),
        "earliest_date": all_dates[0] if all_dates else start_iso,
        "symbol_filter": sym_clean,
        "account": {"net_liquidation_usd": net_liquidation_usd, "daily_pnl_usd": daily_pnl_usd},
        "cards": cards,
        "owners": owners_out,
        "margin_interest": margin_interest,
        "reconcile": reconcile,
        "owner_conflict_count": len({f["raw_order_key"] for f in win_fills_all if f.get("owner_conflict")}),
        "round_trips": view_rts_out,
        "fills": view_fills_out,
        "open_lots": view_open_lots, "gift_sales": sim["gift"]["sales"],
        "open_summary": open_summary,
        "by_symbol": by_symbol,
        "by_day": by_day,
        "daily_totals": daily_totals,
        "settlements": settle_list,
        "allocated_dividends": win_divs_all,
        "allocated_borrows": win_borrows_all,
        "flex_meta": {"coverage_from": coverage_from, "coverage_to": coverage_to},
    }


def export_subbook_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["编号", "日期", "股票", "名称", "买均价", "卖均价", "数量", "佣金", "盈亏", "归属"])
    for rt in report.get("round_trips") or ():
        b_px = f"{rt['buy_avg_price']:.2f}" if rt.get("buy_avg_price") is not None else ""
        s_px = f"{rt['sell_avg_price']:.2f}" if rt.get("sell_avg_price") is not None else ""
        row = [
            rt.get("no", ""), rt.get("trade_date", ""),
            rt.get("symbol", ""),
            rt.get("name_zh", ""),
            b_px,
            s_px,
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
    writer.writerow(["编号", "美东交易日", "时间(香港)", "股票", "名称", "方向", "数量", "成交价", "成交额", "佣金", "券商盈亏", "来源", "归属", "状态"])
    for fl in report.get("fills") or ():
        rpnl = "" if fl.get("broker_rpnl_usd") is None else f"{float(fl['broker_rpnl_usd']):.2f}"
        row = [
            fl.get("no", ""), fl.get("trade_date", ""),
            fl.get("time_hkt", ""),
            fl.get("symbol", ""),
            fl.get("name_zh", ""),
            fl.get("side_zh", ""),
            f"{fl.get('qty', 0):g}",
            f"{float(fl.get('avg_price') or 0.0):.2f}",
            f"{float(fl.get('amount_usd') or 0.0):.2f}",
            f"{-abs(float(fl.get('comm_usd') or 0.0)):.2f}",
            rpnl,
            fl.get("reconcile_zh") or fl.get("source_zh", ""),
            fl.get("trader_name", ""),
            fl.get("position_status_zh", "—"),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])
    return "\ufeff" + buf.getvalue()


def export_positions_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["编号", "股票", "名称", "方向", "数量", "成本价", "现价", "市值", "浮盈", "浮盈%", "开仓日", "来源", "归属"])
    for lot in report.get("open_lots") or ():
        upct = "" if lot.get("unrealized_pct") is None else f"{float(lot['unrealized_pct']):.2f}%"
        row = [
            lot.get("no", ""), lot.get("symbol", ""),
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


def export_symbols_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["编号", "股票", "名称", "平仓笔数", "胜率", "总盈利", "总亏损", "借券费", "已实现", "未实现", "总盈亏", "归属分布"])
    for s in report.get("by_symbol") or ():
        wr = "" if s.get("win_rate_pct") is None else f"{float(s['win_rate_pct']):.1f}%"
        tot = float(s["total_pnl_usd"]) if s.get("total_pnl_usd") is not None else (float(s.get("net_pnl_usd") or 0.0) + float(s.get("unrealized_pnl_usd") or 0.0))
        row = [
            s.get("no", ""), s.get("symbol", ""),
            s.get("name_zh", ""),
            str(s.get("closed_count") if s.get("closed_count") is not None else s.get("trade_count", 0)),
            wr,
            f"{float(s.get('gross_win_usd') or 0.0):.2f}",
            f"{float(s.get('gross_loss_usd') or 0.0):.2f}",
            f"{float(s.get('borrow_fee_usd') or 0.0):.2f}",
            f"{float(s.get('net_pnl_usd') or 0.0):.2f}",
            f"{float(s.get('unrealized_pnl_usd') or 0.0):.2f}",
            f"{tot:.2f}",
            s.get("owners_summary", ""),
        ]
        writer.writerow([safe_csv_cell(x) for x in row])
    return "\ufeff" + buf.getvalue()
