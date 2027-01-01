"""挂单级可折叠交易历史与美东时段最佳时间盈亏分析引擎（ADR-0019，严格只读纯计算）。

核心口径：
1. 交易历史（#trades）：严格按券商同一笔挂单（account + perm_id / account + date_et + ib_order_id）
   收起分批成交，同日不同挂单绝不跨单合并；时间统一转换 America/New_York 美东时间；统计笔数按挂单计。
2. 盈亏与最佳时间（#returns）：先按 (account, contract_key) 全历史隔离配对，反手单严取 close_qty，
   区分真实成交时刻与日期回退，排除无精确时刻与非 USD 标的出美股时段排名并在 meta 披露；
   兼容 23×5 周日夜盘归周一、夏令时与半日市 13:00 ET 早收盘；盈利与亏损严格分开列示。
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ibkr_engine.atomic_json import safe_csv_cell
from ibkr_engine.flex_confirm import flex_status_fields
from ibkr_engine.lot_pairing import EPS, compute_lot_pairings
from ibkr_engine.pnl_reports import _normalize_all_fills
from ibkr_engine.position_lots import fill_fx_rate, known_fx_rates
from ibkr_engine.trader_reports import resolve_trader_id, split_pending_rpnl_by_lot
from ibkr_engine.us_session import equity_trade_date, is_early_close

ET = ZoneInfo("America/New_York")

SESSION_ORDER: tuple[tuple[str, str, str], ...] = (
    ("pre", "盘前", "04:00–09:30"),
    ("open_1h", "开盘", "09:30–10:30"),
    ("midday", "盘中", "10:30–15:00"),
    ("power_hour", "尾盘", "15:00–16:00"),
    ("after", "盘后", "16:00–20:00"),
    ("overnight", "夜盘", "20:00–04:00"),
)
SESSION_LABEL_MAP = {k: lbl for k, lbl, _ in SESSION_ORDER}
WEEKDAY_LABELS = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五"}


ROLLING_PRESETS = frozenset({"7d", "30d", "week", "ytd"})  # 从今天往回数的，给 AI 用
DATE_PRESETS = ROLLING_PRESETS | {"today", "month", "quarter", "all", "custom"}
SIDE_WORDS = {"BUY": "BOT", "SELL": "SLD"}
SESSION_GROUPS = {"rth": frozenset({"open_1h", "midday", "power_hour"}), "post": frozenset({"after"})}


def _parse_iso_date(raw: str | None) -> date | None:
    text = str(raw or "").strip()[:10]
    if len(text) != 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_utc_datetime(raw_ts: str | None) -> datetime | None:
    text = str(raw_ts or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def resolve_et_date_range(
    preset: str | None,
    start_str: str | None,
    end_str: str | None,
    *,
    cutoff_date: date,
    earliest_date: date | None = None,
    today: date | None = None,
) -> tuple[str, str, str]:
    """解析美东日期快筛（today / month / quarter / all / custom，和从今天往回数的 7d / 30d / week / ytd）。"""
    p = str(preset or "").strip().lower()
    if p in ROLLING_PRESETS:
        now = today or cutoff_date
        start = {
            "7d": now - timedelta(days=6),
            "30d": now - timedelta(days=29),
            "week": now - timedelta(days=now.weekday()),
            "ytd": date(now.year, 1, 1),
        }[p]
        return start.isoformat(), max(now, cutoff_date).isoformat(), p  # 夜盘、周末的成交记在下一个交易日，也要算进来
    if p == "today":
        iso = cutoff_date.isoformat()
        return iso, iso, "today"
    if p == "month":
        return cutoff_date.replace(day=1).isoformat(), cutoff_date.isoformat(), "month"
    if p == "quarter":
        q_month = ((cutoff_date.month - 1) // 3) * 3 + 1
        return date(cutoff_date.year, q_month, 1).isoformat(), cutoff_date.isoformat(), "quarter"
    if p == "all":
        start_d = earliest_date if (earliest_date and earliest_date <= cutoff_date) else cutoff_date.replace(day=1)
        return start_d.isoformat(), cutoff_date.isoformat(), "all"

    s_d = _parse_iso_date(start_str)
    e_d = _parse_iso_date(end_str)
    if s_d and e_d:
        if s_d > e_d:
            s_d, e_d = e_d, s_d
        return s_d.isoformat(), e_d.isoformat(), "custom"
    if s_d:
        end_v = max(s_d, cutoff_date)
        return s_d.isoformat(), end_v.isoformat(), "custom"
    if e_d:
        start_v = min(e_d, earliest_date or e_d)
        return start_v.isoformat(), e_d.isoformat(), "custom"
    return cutoff_date.replace(day=1).isoformat(), cutoff_date.isoformat(), "month"


def classify_et_session(utc_dt: datetime) -> str:
    """按美国东部时间（含半日市 13:00 ET 早收盘）归类美股 6 大交易时段。"""
    et_dt = utc_dt.astimezone(ET)
    mins = et_dt.hour * 60 + et_dt.minute
    if mins >= 20 * 60 or mins < 4 * 60:
        return "overnight"
    if mins < 9 * 60 + 30:
        return "pre"
    if mins < 10 * 60 + 30:
        return "open_1h"
    early = is_early_close(et_dt.date())
    close_mins = 13 * 60 if early else 16 * 60
    power_start = close_mins - 60
    if mins < power_start:
        return "midday"
    if mins < close_mins:
        return "power_hour"
    return "after"


def _has_exact_fill_time(raw_row: dict[str, Any] | None, utc_dt: datetime | None) -> bool:
    if utc_dt is None:
        return False
    if raw_row is None:
        return True
    if raw_row.get("has_exact_time") is False:
        return False
    exec_time = str(raw_row.get("exec_time") or "").strip()
    if not exec_time:
        return False
    exec_id = str(raw_row.get("exec_id") or "").strip()
    if exec_id.startswith("flex:"):
        et_dt = utc_dt.astimezone(ET)
        # Flex 仅日期回退在 _parse_flex_datetime_iso 中固定合成 16:00:00 ET
        if et_dt.hour == 16 and et_dt.minute == 0 and et_dt.second == 0:
            parts = exec_id.split(":")
            if len(parts) >= 3 and len(parts[2]) <= 10:
                return False
    return True


def _symbol_hit(query: str, symbol: str, name_zh: str) -> bool:
    """「=NVDA」只认这一只，不带等号的是包含。和分账页同一个写法。"""
    q, sym = str(query or "").strip().upper(), symbol.upper()
    if q.startswith("="):
        return not q[1:].strip() or sym == q[1:].strip()
    return not q or q in sym or q in (name_zh or "").upper()


def _order_group_key(fill: dict[str, Any], date_et: str) -> str:
    okey = str(fill.get("order_key") or "").strip()
    if okey:
        return okey
    acct = str(fill.get("account") or "default")
    perm_id = int(fill.get("perm_id") or 0)
    ib_oid = int(fill.get("ib_order_id") or 0)
    if perm_id > 0:
        return f"{acct}|perm:{perm_id}"
    if ib_oid > 0:
        return f"{acct}|ord:{date_et}:{ib_oid}"
    return f"{acct}|exec:{fill['exec_id']}"


def _prepare_enriched_fills(
    raw_executions: list[Any] | tuple[Any, ...],
    assignments: dict[Any, str],
    default_trader: str,
    people_names: dict[str, str],
    name_lookup: dict[str, str],
    *,
    default_history: list[dict[str, Any]] | None = None,
    trader_config: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    eff_cfg = (
        dict(trader_config)
        if trader_config is not None
        else {"default_trader": default_trader, "pre_start_trader": default_trader}
    )
    raw_by_id: dict[str, dict[str, Any]] = {}
    for item in raw_executions or ():
        d = dict(item) if not isinstance(item, dict) else item
        eid = str(d.get("exec_id") or "").strip()
        if eid:
            raw_by_id[eid] = d

    norm = _normalize_all_fills(list(raw_executions or ()))
    known_fx = known_fx_rates(raw_by_id.values())
    enriched: list[dict[str, Any]] = []
    by_exec_id: dict[str, dict[str, Any]] = {}
    for f in norm:
        eid = f["exec_id"]
        raw = raw_by_id.get(eid)
        utc_dt = _parse_utc_datetime(f.get("utc_ts"))
        exact_time = _has_exact_fill_time(raw, utc_dt)
        raw_td = str((raw or {}).get("trade_date") or "").strip()[:10]
        if utc_dt is not None:
            et_dt = utc_dt.astimezone(ET)
            date_et = raw_td if len(raw_td) == 10 else equity_trade_date(utc_dt).isoformat()
            hm_et = et_dt.strftime("%H:%M") if exact_time else ""
            hms_et = et_dt.strftime("%H:%M:%S") if exact_time else ""
            dt_et = et_dt.strftime("%Y-%m-%d %H:%M") if exact_time else date_et
            dt_sec_et = et_dt.strftime("%Y-%m-%d %H:%M:%S") if exact_time else date_et
            hour_et = et_dt.hour if exact_time else None
            sess = classify_et_session(utc_dt) if exact_time else ""
            trade_day_obj = _parse_iso_date(date_et) or equity_trade_date(utc_dt)
            weekday_et = trade_day_obj.isoweekday()
        else:
            date_et = raw_td if len(raw_td) == 10 else str(f.get("utc_date") or "")[:10]
            hm_et = ""
            hms_et = ""
            dt_et = date_et
            dt_sec_et = date_et
            hour_et = None
            sess = ""
            td_obj = _parse_iso_date(date_et)
            weekday_et = td_obj.isoweekday() if td_obj else 0

        ccy = str(f.get("currency") or "USD").upper() or "USD"
        fx = fill_fx_rate(ccy, (raw or {}).get("fx_rate_to_base"), known_fx)
        mult = float(f.get("multiplier") or 1.0) or 1.0
        qty = float(f.get("qty") or 0.0)
        price = float(f.get("price") or 0.0)
        gross_ccy = abs(qty) * price * mult
        comm_ccy = abs(float(f.get("commission") or 0.0))
        rpnl_raw = f.get("realized_pnl")
        rpnl_usd = (float(rpnl_raw) * fx) if rpnl_raw is not None else None

        sym_u = str(f.get("symbol") or "").upper()
        ef = dict(f)
        ef.update(
            {
                "utc_dt": utc_dt,
                "has_exact_time": exact_time,
                "date_et": date_et,
                "trade_date": date_et,
                "hm_et": hm_et,
                "hms_et": hms_et,
                "datetime_et": dt_et,
                "datetime_sec_et": dt_sec_et,
                "hour_et": hour_et,
                "session": sess,
                "weekday_et": weekday_et,
                "currency": ccy,
                "fx_rate": fx,
                "gross_ccy": gross_ccy,
                "gross_usd": gross_ccy * fx,
                "comm_ccy": comm_ccy,
                "comm_usd": comm_ccy * fx,
                "broker_rpnl_usd": rpnl_usd,
                "reconciled": flex_status_fields(raw or {}, date_et, "")["reconciled"],
                "order_group_key": _order_group_key(f, date_et),
                "name_zh": name_lookup.get(sym_u, ""),
                "exchange": str((raw or {}).get("exchange") or f.get("exchange") or "").strip(),
            }
        )
        enriched.append(ef)
        by_exec_id[eid] = ef

    from ibkr_engine.store_owner_ledger import resolve_whole_order_owners
    from ibkr_engine.trader_reports import _resolve_from_default_history

    order_owners = resolve_whole_order_owners(
        enriched,
        assignments,
        resolve_default_fn=lambda f0: _resolve_from_default_history(
            symbol=str(f0.get("symbol") or "").upper(),
            trade_date=str(f0.get("date_et") or ""),
            utc_ts=str(f0.get("utc_ts") or ""),
            cfg=eff_cfg,
            default_history=default_history,
            default_owner=default_trader,
        ),
    )
    for ef in enriched:
        own = order_owners[str(ef.get("order_key") or ef["exec_id"])]
        eff_tid = own["trader_id"] or default_trader
        close_tid = own["close_trader_id"] or eff_tid
        t_name = people_names.get(eff_tid) or (f"已归档({eff_tid})" if eff_tid else "")
        close_t_name = people_names.get(close_tid) or (f"已归档({close_tid})" if close_tid else "")
        ef["manual_trader_id"] = eff_tid if own["is_manual_trader"] else ""
        ef["trader_id"] = eff_tid
        ef["trader_name"] = t_name
        ef["close_trader_id"] = close_tid
        ef["close_trader_name"] = close_t_name or t_name
        ef["is_manual_close_trader"] = bool(own["is_manual_close_trader"])
        ef["owner_conflict"] = bool(own.get("owner_conflict"))
    return enriched, by_exec_id


def build_trades_history(
    *,
    raw_executions: list[Any] | tuple[Any, ...],
    assignments: dict[Any, str],
    default_trader: str,
    people: list[dict[str, Any]],
    name_lookup: dict[str, str] | None = None,
    preset: str = "",
    start_str: str = "",
    end_str: str = "",
    session_filter: str = "all",
    time_from: str = "",
    time_to: str = "",
    side_filter: str = "all",
    trader_filter: str = "all",
    symbol_filter: str = "",
    now_utc: datetime | None = None,
    default_history: list[dict[str, Any]] | None = None,
    trader_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构造极简挂单级可折叠交易历史（#trades 专用：零盈亏列、仅美东时间、笔数按挂单计）。"""
    people_names = {str(p["id"]): str(p["name"]) for p in people if p.get("id")}
    nl = name_lookup or {}
    enriched, _ = _prepare_enriched_fills(
        raw_executions,
        assignments,
        default_trader,
        people_names,
        nl,
        default_history=default_history,
        trader_config=trader_config,
    )

    all_dates = sorted({ef["date_et"] for ef in enriched if ef["date_et"]})
    now_et_day = (now_utc or datetime.now(timezone.utc)).astimezone(ET).date()
    cutoff = _parse_iso_date(all_dates[-1]) if all_dates else now_et_day
    if cutoff is None:
        cutoff = now_et_day
    earliest = _parse_iso_date(all_dates[0]) if all_dates else cutoff
    start_iso, end_iso, resolved_preset = resolve_et_date_range(
        preset or ("month" if not start_str and not end_str else "custom"),
        start_str,
        end_str,
        cutoff_date=cutoff,
        earliest_date=earliest,
        today=now_et_day,
    )

    # 严格按同一笔挂单聚合分批成交
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        grouped[ef["order_group_key"]].append(ef)

    orders_all: list[dict[str, Any]] = []
    for okey, items in grouped.items():
        items_s = sorted(items, key=lambda x: (str(x.get("utc_ts") or ""), str(x["exec_id"])))
        first, last = items_s[0], items_s[-1]
        tot_qty = sum(float(x["qty"]) for x in items_s)
        avg_px = (
            sum(float(x["qty"]) * float(x["price"]) for x in items_s) / tot_qty
            if tot_qty > EPS
            else float(first["price"])
        )
        tot_amt_ccy = sum(float(x["gross_ccy"]) for x in items_s)
        tot_amt_usd = sum(float(x["gross_usd"]) for x in items_s)
        tot_fee_ccy = sum(float(x["comm_ccy"]) for x in items_s)
        tot_fee_usd = sum(float(x["comm_usd"]) for x in items_s)
        exchanges = sorted({x["exchange"] for x in items_s if x["exchange"]})
        exch_label = exchanges[0] if len(exchanges) == 1 else ("SMART" if exchanges else "")
        manual_tids = [x["manual_trader_id"] for x in items_s if x["manual_trader_id"]]
        manual_tid = manual_tids[-1] if manual_tids else ""
        eff_tid = manual_tid or last["trader_id"]
        t_name = people_names.get(eff_tid) or (f"已归档({eff_tid})" if eff_tid else "")

        child_fills = [
            {
                "exec_id": x["exec_id"],
                "qty": float(x["qty"]),
                "price": float(x["price"]),
                "amount": float(x["gross_ccy"]),
                "amount_usd": float(x["gross_usd"]),
                "fee": float(x["comm_ccy"]),
                "fee_usd": float(x["comm_usd"]),
                "datetime_et": x["datetime_sec_et"],
                "time_et": x["hms_et"] or x["hm_et"],
                "exchange": x["exchange"],
            }
            for x in items_s
        ]

        orders_all.append(
            {
                "order_key": okey,
                "symbol": first["symbol"],
                "name_zh": first["name_zh"],
                "sec_type": first["sec_type"],
                "currency": first["currency"],
                "side": first["side"],
                "side_zh": "买入" if first["side"] == "BOT" else "卖出",
                "qty": tot_qty,
                "avg_price": avg_px,
                "amount": tot_amt_ccy,
                "amount_usd": tot_amt_usd,
                "fee": tot_fee_ccy,
                "fee_usd": tot_fee_usd,
                "date_et": last["date_et"],
                "time_et": last["hm_et"],
                "datetime_et": last["datetime_et"],
                "sort_ts": str(last.get("utc_ts") or ""),
                "session": last["session"],
                "exchange": exch_label,
                "fill_count": len(items_s),
                "exec_ids": [x["exec_id"] for x in items_s],
                "manual_trader_id": manual_tid,
                "trader_id": eff_tid,
                "trader_name": t_name,
                "fills": child_fills,
            }
        )

    orders_all.sort(key=lambda o: (o["date_et"], o["sort_ts"], o["order_key"]), reverse=True)

    sess_q = str(session_filter or "all").strip().lower()
    side_q = str(side_filter or "all").strip().upper()
    side_q = SIDE_WORDS.get(side_q, side_q)
    trader_q = str(trader_filter or "all").strip()
    tf = str(time_from or "").strip()[:5]
    tt = str(time_to or "").strip()[:5]

    filtered: list[dict[str, Any]] = []
    for o in orders_all:
        if o["date_et"] and not (start_iso <= o["date_et"] <= end_iso):
            continue
        if side_q in {"BOT", "SLD"} and o["side"] != side_q:
            continue
        if trader_q and trader_q != "all" and o["trader_id"] != trader_q:
            continue
        if not _symbol_hit(symbol_filter, o["symbol"], o["name_zh"]):
            continue
        if sess_q == "custom":
            hm = o["time_et"]
            if not hm:
                continue
            if tf and hm < tf:
                continue
            if tt and hm > tt:
                continue
        elif sess_q and sess_q != "all":
            if o["session"] not in SESSION_GROUPS.get(sess_q, {sess_q}):
                continue
        else:
            if tf or tt:
                hm = o["time_et"]
                if not hm:
                    continue
                if tf and hm < tf:
                    continue
                if tt and hm > tt:
                    continue
        filtered.append(o)

    stats = {
        "order_count": len(filtered),
        "buy_count": sum(o["side"] == "BOT" for o in filtered),
        "sell_count": sum(o["side"] == "SLD" for o in filtered),
        "fill_count": sum(int(o["fill_count"]) for o in filtered),
        "total_qty": sum(float(o["qty"]) for o in filtered),
        "total_amount_usd": sum(float(o["amount_usd"]) for o in filtered),
        "total_fee_usd": sum(float(o["fee_usd"]) for o in filtered),
    }

    return {
        "ok": True,
        "preset": resolved_preset,
        "start_date": start_iso,
        "end_date": end_iso,
        "cutoff_date": cutoff.isoformat(),
        "earliest_date": earliest.isoformat() if earliest else start_iso,
        "default_trader": default_trader,
        "people": people,
        "stats": stats,
        "orders": filtered,
    }


def export_trades_history_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    w.writerow(["标的", "方向", "数量", "时间(美东)", "成交价", "成交额", "费用", "分批笔数", "交易人", "交易所"])
    for o in report.get("orders") or ():
        w.writerow(
            [
                safe_csv_cell(o.get("symbol") or ""),
                safe_csv_cell(o.get("side_zh") or ""),
                f"{float(o.get('qty') or 0):g}",
                safe_csv_cell(o.get("datetime_et") or ""),
                f"{float(o.get('avg_price') or 0):.4f}",
                f"{float(o.get('amount_usd') or 0):.2f}",
                f"{float(o.get('fee_usd') or 0):.2f}",
                str(int(o.get("fill_count") or 1)),
                safe_csv_cell(o.get("trader_name") or ""),
                safe_csv_cell(o.get("exchange") or ""),
            ]
        )
    return buf.getvalue()


def _summarize_pnl_bucket(items: list[dict[str, Any]]) -> dict[str, Any]:
    wins = [x for x in items if float(x["net_pnl_usd"]) > 1e-9]
    losses = [x for x in items if float(x["net_pnl_usd"]) < -1e-9]
    gross_win = sum(float(x["net_pnl_usd"]) for x in wins)
    gross_loss = sum(float(x["net_pnl_usd"]) for x in losses)
    net = sum(float(x["net_pnl_usd"]) for x in items)
    fee = sum(float(x["comm_usd"]) for x in items)
    cnt = len(items)
    win_rate = round(len(wins) / cnt * 100.0, 1) if cnt > 0 else None
    pf = round(gross_win / abs(gross_loss), 2) if abs(gross_loss) > 1e-9 else None
    return {
        "closed_count": cnt,
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate_pct": win_rate,
        "gross_win_usd": gross_win,
        "gross_loss_usd": gross_loss,
        "net_pnl_usd": net,
        "avg_pnl_usd": (net / cnt) if cnt > 0 else 0.0,
        "fee_usd": fee,
        "profit_factor": pf,
    }


def build_pnl_time_report(
    *,
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    assignments: dict[Any, str],
    default_trader: str,
    people: list[dict[str, Any]],
    name_lookup: dict[str, str] | None = None,
    preset: str = "",
    start_str: str = "",
    end_str: str = "",
    trader_filter: str = "all",
    symbol_filter: str = "",
    time_basis: str = "entry",
    now_utc: datetime | None = None,
    default_history: list[dict[str, Any]] | None = None,
    trader_config: dict[str, Any] | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
    only_execs: set[str] | None = None,
) -> dict[str, Any]:
    """构造报告页专用「盈利/亏损分开统计 + 美东最佳交易时间分析」（按账户与合约严格隔离配对）。"""
    people_names = {str(p["id"]): str(p["name"]) for p in people if p.get("id")}
    nl = name_lookup or {}
    enriched, by_exec_id = _prepare_enriched_fills(
        raw_executions,
        assignments,
        default_trader,
        people_names,
        nl,
        default_history=default_history,
        trader_config=trader_config,
    )
    pairing_map = compute_lot_pairings(enriched, manual_pairings, manual_match_groups=manual_match_groups)
    split_pending_rpnl_by_lot(enriched, by_exec_id, pairing_map)

    all_dates = sorted({ef["date_et"] for ef in enriched if ef["date_et"]})
    now_et_day = (now_utc or datetime.now(timezone.utc)).astimezone(ET).date()
    cutoff = _parse_iso_date(all_dates[-1]) if all_dates else now_et_day
    if cutoff is None:
        cutoff = now_et_day
    earliest = _parse_iso_date(all_dates[0]) if all_dates else cutoff
    start_iso, end_iso, resolved_preset = resolve_et_date_range(
        preset or ("month" if not start_str and not end_str else "custom"),
        start_str,
        end_str,
        cutoff_date=cutoff,
        earliest_date=earliest,
        today=now_et_day,
    )

    # 提取逐笔真实平仓事件（兼容人工匹配组、role=split 反手单与保本平仓，不误判缺历史开仓买单）
    closed_events: list[dict[str, Any]] = []
    for ef in enriched:
        pinfo = pairing_map.get(ef["exec_id"]) or {}
        cqty = float(pinfo.get("close_qty") or 0.0)
        oqty = float(pinfo.get("open_qty") or 0.0)
        rpnl = ef["broker_rpnl_usd"]
        has_nonzero_broker = rpnl is not None and abs(rpnl) > 1e-9
        contract_has_manual = bool(pinfo.get("contract_has_manual"))
        if cqty <= EPS and not has_nonzero_broker:
            continue

        total_qty = float(ef["qty"] or 0.0)
        if total_qty <= EPS:
            continue
        if pinfo.get("close_leg_price"):
            ef = dict(ef, price=pinfo["close_leg_price"])
        fx = ef["fx_rate"] or 1.0
        mult = float(ef.get("multiplier") or 1.0) or 1.0
        all_pairs = list(pinfo.get("close_pairings") or ())
        mg_pairs = [p for p in all_pairs if p.get("mode") == "manual_group"]
        res_pairs = [p for p in all_pairs if p.get("mode") != "manual_group"]

        mg_buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        mg_qty_sum = 0.0
        for p in mg_pairs:
            pq = float(p.get("qty") or 0.0)
            if pq <= EPS:
                continue
            mg_qty_sum += pq
            mg_buckets[(str(p.get("match_id") or ""), str(p.get("direction") or ""), str(p.get("match_owner_id") or ef["trader_id"]))].append(p)
        for (_mid, pdir, moid), plist in mg_buckets.items():
            mq = sum(float(p["qty"]) for p in plist)
            open_comm = 0.0
            open_px_w_mg = 0.0
            first_open_ef: dict[str, Any] | None = None
            spread_usd = 0.0
            for p in plist:
                pq = float(p["qty"])
                open_px_w_mg += pq * float(p["open_price"])
                of = by_exec_id.get(str(p["open_exec_id"]))
                if of is not None:
                    if first_open_ef is None or str(of.get("utc_ts") or "") < str(first_open_ef.get("utc_ts") or ""):
                        first_open_ef = of
                    if float(of["qty"]) > EPS:
                        open_comm += float(of["comm_usd"]) * (pq / float(of["qty"]))
                spread_usd += float(p.get("spread_pnl") or 0.0) * fx
            c_comm = float(ef["comm_usd"]) * (mq / total_qty)
            mg_net = spread_usd - open_comm - c_comm
            mg_dir = pdir or ("long" if ef["side"] == "SLD" else "short")
            mg_entry_has_time = bool(first_open_ef and first_open_ef.get("has_exact_time"))
            mg_exit_has_time = bool(ef.get("has_exact_time"))
            mg_hold_sec = None
            if mg_entry_has_time and mg_exit_has_time and first_open_ef["utc_dt"] and ef["utc_dt"]:
                d_s = int((ef["utc_dt"] - first_open_ef["utc_dt"]).total_seconds())
                if d_s >= 0:
                    mg_hold_sec = d_s
            closed_events.append(
                {
                    "exec_id": ef["exec_id"],
                    "order_key": ef["order_group_key"],
                    "date_et": ef["date_et"],
                    "datetime_et": ef["datetime_et"],
                    "sort_ts": str(ef.get("utc_ts") or ""),
                    "symbol": ef["symbol"],
                    "name_zh": ef["name_zh"],
                    "currency": ef["currency"],
                    "direction": mg_dir,
                    "direction_zh": "多" if mg_dir == "long" else "空",
                    "qty": mq,
                    "split_open_qty": 0.0,
                    "open_px": (open_px_w_mg / mq) if mq > EPS else None,
                    "close_px": float(ef["price"]),
                    "comm_usd": c_comm + open_comm,
                    "net_pnl_usd": mg_net,
                    "win_usd": mg_net if mg_net > 1e-9 else 0.0,
                    "loss_usd": mg_net if mg_net < -1e-9 else 0.0,
                    "trader_id": moid,
                    "trader_name": people_names.get(moid, moid),
                    "open_coverage": 1.0,
                    "entry_has_time": mg_entry_has_time,
                    "exit_has_time": mg_exit_has_time,
                    "entry_session": first_open_ef["session"] if mg_entry_has_time and first_open_ef else "",
                    "exit_session": ef["session"] if mg_exit_has_time else "",
                    "entry_hour_et": first_open_ef["hour_et"] if mg_entry_has_time and first_open_ef else None,
                    "exit_hour_et": ef["hour_et"] if mg_exit_has_time else None,
                    "entry_weekday": first_open_ef["weekday_et"] if first_open_ef else ef["weekday_et"],
                    "exit_weekday": ef["weekday_et"],
                    "hold_sec": mg_hold_sec,
                }
            )

        res_cqty = max(0.0, cqty - mg_qty_sum)
        if res_cqty <= EPS and (contract_has_manual or mg_qty_sum > EPS or not has_nonzero_broker):
            continue
        close_qty = res_cqty if res_cqty > EPS else total_qty
        if close_qty <= EPS:
            continue
        direction = "long" if ef["side"] == "SLD" else "short"
        close_comm_share = float(ef["comm_usd"]) * (close_qty / total_qty)

        matched_qty = 0.0
        open_px_w = 0.0
        open_comm_alloc = 0.0
        spread_usd_sum = 0.0
        first_open_ef = None
        for pair in res_pairs:
            pq = float(pair.get("qty") or 0.0)
            if pq <= EPS:
                continue
            of = by_exec_id.get(str(pair["open_exec_id"]))
            if first_open_ef is None and of is not None:
                first_open_ef = of
            elif of is not None and first_open_ef is not None:
                if str(of.get("utc_ts") or "") < str(first_open_ef.get("utc_ts") or ""):
                    first_open_ef = of
            matched_qty += pq
            open_px_w += pq * float(pair["open_price"])
            spread_usd_sum += float(pair.get("spread_pnl") or 0.0) * fx
            if of is not None and float(of["qty"]) > EPS:
                open_comm_alloc += float(of["comm_usd"]) * (pq / float(of["qty"]))

        orig_gap = float(pinfo.get("orig_unmatched_close_qty") or 0.0)
        orig_gap_rpnl = pinfo.get("orig_gap_rpnl_native")
        resolved_gap_rpnl = pinfo.get("resolved_gap_rpnl_native")
        unmatched_c = float(pinfo.get("unmatched_close_qty") or 0.0)
        if contract_has_manual and matched_qty >= close_qty - 1e-6 and unmatched_c <= EPS:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm_share
        elif contract_has_manual and unmatched_c > EPS and resolved_gap_rpnl is not None:
            matched_close_comm = close_comm_share * (matched_qty / close_qty) if close_qty > EPS else 0.0
            net_pnl_usd = (spread_usd_sum - open_comm_alloc - matched_close_comm) + float(resolved_gap_rpnl) * fx
        elif contract_has_manual and unmatched_c > EPS and orig_gap > EPS and orig_gap_rpnl is not None:
            gap_ratio = min(1.0, unmatched_c / orig_gap)
            matched_close_comm = close_comm_share * (matched_qty / close_qty) if close_qty > EPS else 0.0
            net_pnl_usd = (spread_usd_sum - open_comm_alloc - matched_close_comm) + float(orig_gap_rpnl) * fx * gap_ratio
        elif has_nonzero_broker and not contract_has_manual:
            net_pnl_usd = float(rpnl)
            if max(0.0, close_qty - matched_qty) > EPS:
                denom = close_qty * mult * fx
                if denom > EPS:
                    implied = (
                        float(ef["price"]) - ((net_pnl_usd + close_comm_share) / denom)
                        if direction == "long"
                        else float(ef["price"]) + ((net_pnl_usd + close_comm_share) / denom)
                    )
                    if implied > 0:
                        open_px_w = close_qty * implied
        elif rpnl is not None and abs(rpnl) <= 1e-9 and matched_qty > EPS:
            net_pnl_usd = 0.0
        else:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm_share

        res_gap_usd = (float(resolved_gap_rpnl) * fx) if resolved_gap_rpnl is not None else None
        orig_gap_usd = (
            float(orig_gap_rpnl) * fx * min(1.0, unmatched_c / orig_gap)
            if (orig_gap > EPS and orig_gap_rpnl is not None)
            else None
        )
        from ibkr_engine.manual_matching import allocate_residual_close_slices

        slices = allocate_residual_close_slices(
            ef=ef,
            by_exec_id=by_exec_id,
            res_pairs=res_pairs,
            leg_qty=close_qty,
            close_comm=close_comm_share,
            leg_net_pnl_usd=net_pnl_usd,
            leg_comm_display=close_comm_share + open_comm_alloc,
            direction=direction,
            mult=mult,
            fx=fx,
            resolved_gap_rpnl_usd=res_gap_usd,
            orig_gap_rpnl_usd=orig_gap_usd,
        )
        exit_has_time = bool(ef.get("has_exact_time"))
        for sl in slices:
            sl_qty = float(sl["qty"])
            sl_net = float(sl["net_pnl_usd"])
            sl_tid = str(sl["trader_id"])
            sl_tname = people_names.get(sl_tid) or (f"已归档({sl_tid})" if sl_tid else "")
            sl_open_ef = sl["first_open_ef"]
            sl_cov = min(1.0, float(sl["matched_qty"]) / sl_qty) if sl_qty > EPS else 0.0
            entry_has_time = bool(sl_open_ef and sl_open_ef.get("has_exact_time"))
            hold_sec = None
            if entry_has_time and exit_has_time and sl_open_ef["utc_dt"] and ef["utc_dt"]:
                diff = int((ef["utc_dt"] - sl_open_ef["utc_dt"]).total_seconds())
                if diff >= 0:
                    hold_sec = diff
            closed_events.append(
                {
                    "exec_id": ef["exec_id"],
                    "order_key": ef["order_group_key"],
                    "date_et": ef["date_et"],
                    "datetime_et": ef["datetime_et"],
                    "sort_ts": str(ef.get("utc_ts") or ""),
                    "symbol": ef["symbol"],
                    "name_zh": ef["name_zh"],
                    "currency": ef["currency"],
                    "direction": direction,
                    "direction_zh": "多" if direction == "long" else "空",
                    "qty": sl_qty,
                    "split_open_qty": oqty if pinfo.get("role") == "split" else 0.0,
                    "open_px": sl["open_px"],
                    "close_px": float(ef["price"]),
                    "comm_usd": float(sl["comm_usd"]),
                    "net_pnl_usd": sl_net,
                    "win_usd": sl_net if sl_net > 1e-9 else 0.0,
                    "loss_usd": sl_net if sl_net < -1e-9 else 0.0,
                    "trader_id": sl_tid,
                    "trader_name": sl_tname,
                    "open_coverage": round(sl_cov, 4),
                    "entry_has_time": entry_has_time,
                    "exit_has_time": exit_has_time,
                    "entry_session": sl_open_ef["session"] if entry_has_time and sl_open_ef else "",
                    "exit_session": ef["session"] if exit_has_time else "",
                    "entry_hour_et": sl_open_ef["hour_et"] if entry_has_time and sl_open_ef else None,
                    "exit_hour_et": ef["hour_et"] if exit_has_time else None,
                    "entry_weekday": sl_open_ef["weekday_et"] if sl_open_ef else ef["weekday_et"],
                    "exit_weekday": ef["weekday_et"],
                    "hold_sec": hold_sec,
                }
            )

    trader_q = str(trader_filter or "all").strip()
    basis = "exit" if str(time_basis or "").strip().lower() == "exit" else "entry"

    win_events = [
        ev
        for ev in closed_events
        if (not ev["date_et"] or start_iso <= ev["date_et"] <= end_iso)
        and (trader_q in {"", "all"} or ev["trader_id"] == trader_q)
        and _symbol_hit(symbol_filter, ev["symbol"], ev["name_zh"])
        and (only_execs is None or ev["exec_id"] in only_execs)
    ]
    win_events.sort(key=lambda x: (x["date_et"], x["sort_ts"], x["exec_id"]), reverse=True)

    summary = _summarize_pnl_bucket(win_events)

    # 按股票汇总（盈利与亏损分开）
    sym_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in win_events:
        sym_map[ev["symbol"]].append(ev)
    by_symbol = []
    for sym, items in sym_map.items():
        st = _summarize_pnl_bucket(items)
        by_symbol.append(
            {
                "symbol": sym,
                "name_zh": nl.get(sym, ""),
                "closed_count": st["closed_count"],
                "win_usd": st["gross_win_usd"],
                "loss_usd": st["gross_loss_usd"],
                "fee_usd": st["fee_usd"],
                "net_pnl_usd": st["net_pnl_usd"],
                "win_rate_pct": st["win_rate_pct"],
            }
        )
    by_symbol.sort(key=lambda x: abs(float(x["net_pnl_usd"])), reverse=True)

    # 最佳时间分析（排除非美股与无精确时刻，并在 meta 透明披露）
    excluded_non_us = 0
    excluded_no_time = 0
    eligible: list[dict[str, Any]] = []
    for ev in win_events:
        if ev["currency"] != "USD":
            excluded_non_us += 1
            continue
        has_t = ev["entry_has_time"] if basis == "entry" else ev["exit_has_time"]
        if not has_t:
            excluded_no_time += 1
            continue
        eligible.append(ev)

    sess_key = "entry_session" if basis == "entry" else "exit_session"
    hour_key = "entry_hour_et" if basis == "entry" else "exit_hour_et"
    wd_key = "entry_weekday" if basis == "entry" else "exit_weekday"

    by_session = []
    for sid, slbl, srange in SESSION_ORDER:
        bucket = [ev for ev in eligible if ev[sess_key] == sid]
        st = _summarize_pnl_bucket(bucket)
        by_session.append({"id": sid, "label": slbl, "range_et": srange, **st})

    by_hour = []
    hour_groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ev in eligible:
        hr = ev[hour_key]
        if hr is not None:
            hour_groups[int(hr)].append(ev)
    for hr in sorted(hour_groups.keys()):
        st = _summarize_pnl_bucket(hour_groups[hr])
        by_hour.append({"hour_et": hr, "label": f"{hr:02d}:00–{hr:02d}:59", **st})

    by_weekday = []
    for wd in (1, 2, 3, 4, 5):
        bucket = [ev for ev in eligible if ev[wd_key] == wd]
        st = _summarize_pnl_bucket(bucket)
        by_weekday.append({"weekday": wd, "label": WEEKDAY_LABELS[wd], **st})

    def best(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        cand = [s for s in rows if s["closed_count"] >= 2] or [s for s in rows if s["closed_count"] > 0]
        return max(cand, key=lambda x: x["net_pnl_usd"]) if cand else None

    best_sess = best(by_session)
    cand_worst = [s for s in by_session if s["closed_count"] > 0 and s["net_pnl_usd"] < -1e-9]
    worst_sess = min(cand_worst, key=lambda x: x["net_pnl_usd"]) if cand_worst else None

    return {
        "ok": True,
        "preset": resolved_preset,
        "start_date": start_iso,
        "end_date": end_iso,
        "cutoff_date": cutoff.isoformat(),
        "earliest_date": earliest.isoformat() if earliest else start_iso,
        "time_basis": basis,
        "people": people,
        "summary": summary,
        "pnl_rows": win_events,
        "by_symbol": by_symbol,
        "time_analytics": {
            "basis": basis,
            "best_session": best_sess,
            "best_hour": best(by_hour),
            "worst_session": worst_sess,
            "by_session": by_session,
            "by_hour": by_hour,
            "by_weekday": by_weekday,
            "meta": {
                "eligible_count": len(eligible),
                "excluded_no_time_count": excluded_no_time,
                "excluded_non_us_count": excluded_non_us,
            },
        },
    }
