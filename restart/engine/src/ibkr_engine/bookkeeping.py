"""独立多人记账管理工具引擎（ADR-0019）：多人库管理、费用/分红/收入/结算记账与同期交易盈亏只读汇总。"""

from __future__ import annotations

import csv
import io
import math
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from ibkr_engine.atomic_json import safe_csv_cell
from ibkr_engine.db import transaction
from ibkr_engine.trade_time_analytics import ET, build_pnl_time_report, resolve_et_date_range

VALID_KINDS = frozenset({"expense", "dividend", "income", "payout"})
KIND_LABELS = {
    "expense": "费用",
    "dividend": "分红",
    "income": "收入",
    "payout": "结算",
}
VALID_PERSON_ID_RE = re.compile(r"^(?:me|partner|p_[a-z0-9]{4,16})$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_AMOUNT = 1_000_000_000.0
MAX_FX_RATE = 10_000.0


def _now_iso(store: Any) -> str:
    fn = getattr(store, "_now", None)
    if callable(fn):
        return str(fn())
    return datetime.now(timezone.utc).isoformat()


def _clean_text(raw: Any, max_len: int) -> str:
    text = str(raw or "").strip()
    text = re.sub(r"[\r\n\t]+", " ", text)
    return text[:max_len]


def ensure_seeded_people(store: Any) -> None:
    """幂等初始化内置人员（同步原 trader.config 中的「我」「合作」名称，不覆盖后续改名）。"""
    rows = store.conn.execute("SELECT id FROM bookkeeping_people").fetchall()
    existing = {str(r["id"]) for r in rows}
    if "me" in existing and "partner" in existing:
        return
    cfg = store.get_trader_config() if hasattr(store, "get_trader_config") else {}
    names = {"me": "我", "partner": "合作"}
    for t in cfg.get("traders") or ():
        if isinstance(t, dict) and t.get("id") in names and str(t.get("name") or "").strip():
            names[t["id"]] = str(t["name"]).strip()[:24]
    now = _now_iso(store)
    with transaction(store.conn):
        if "me" not in existing:
            store.conn.execute(
                "INSERT OR IGNORE INTO bookkeeping_people(id, name, role, active, sort_order, created_at, updated_at) "
                "VALUES (?, ?, ?, 1, 10, ?, ?)",
                ("me", names["me"], "主理", now, now),
            )
        if "partner" not in existing:
            store.conn.execute(
                "INSERT OR IGNORE INTO bookkeeping_people(id, name, role, active, sort_order, created_at, updated_at) "
                "VALUES (?, ?, ?, 1, 20, ?, ?)",
                ("partner", names["partner"], "合作", now, now),
            )


def list_people(store: Any, *, include_inactive: bool = True) -> list[dict[str, Any]]:
    ensure_seeded_people(store)
    sql = (
        "SELECT id, name, role, active, sort_order, created_at, updated_at "
        "FROM bookkeeping_people "
        + ("" if include_inactive else "WHERE active = 1 ")
        + "ORDER BY sort_order ASC, created_at ASC, id ASC"
    )
    rows = store.conn.execute(sql).fetchall()
    return [
        {
            "id": str(r["id"]),
            "name": str(r["name"]),
            "role": str(r["role"] or ""),
            "active": bool(int(r["active"] or 0)),
            "builtin": str(r["id"]) in {"me", "partner"},
            "created_at": str(r["created_at"] or ""),
            "updated_at": str(r["updated_at"] or ""),
        }
        for r in rows
    ]


def add_person(store: Any, name: str, role: str = "") -> dict[str, Any]:
    ensure_seeded_people(store)
    clean_name = _clean_text(name, 24)
    if not clean_name:
        raise ValueError("人员姓名不能为空")
    clean_role = _clean_text(role, 24)
    pid = "p_" + uuid.uuid4().hex[:8]
    now = _now_iso(store)
    with transaction(store.conn):
        store.conn.execute(
            "INSERT INTO bookkeeping_people(id, name, role, active, sort_order, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, 100, ?, ?)",
            (pid, clean_name, clean_role, now, now),
        )
    return {
        "id": pid,
        "name": clean_name,
        "role": clean_role,
        "active": True,
        "builtin": False,
        "created_at": now,
        "updated_at": now,
    }


def update_person(
    store: Any,
    person_id: str,
    *,
    name: str | None = None,
    role: str | None = None,
    active: bool | None = None,
) -> dict[str, Any]:
    ensure_seeded_people(store)
    pid = str(person_id or "").strip()
    if not VALID_PERSON_ID_RE.match(pid):
        raise ValueError("人员标识无效")
    row = store.conn.execute(
        "SELECT id, name, role, active, created_at, updated_at FROM bookkeeping_people WHERE id = ?",
        (pid,),
    ).fetchone()
    if row is None:
        raise KeyError("人员不存在")

    next_name = str(row["name"])
    if name is not None:
        cleaned = _clean_text(name, 24)
        if not cleaned:
            raise ValueError("人员姓名不能为空")
        next_name = cleaned
    next_role = str(row["role"] or "") if role is None else _clean_text(role, 24)
    next_active = bool(int(row["active"] or 0)) if active is None else bool(active)
    if pid == "me" and not next_active:
        raise ValueError("主理账号不可停用")

    now = _now_iso(store)
    with transaction(store.conn):
        store.conn.execute(
            "UPDATE bookkeeping_people SET name = ?, role = ?, active = ?, updated_at = ? WHERE id = ?",
            (next_name, next_role, 1 if next_active else 0, now, pid),
        )

    # 若停用了当前默认交易人，自动回退至首位启用人员（默认 me）
    if not next_active and hasattr(store, "get_default_trade_person") and store.get_default_trade_person() == pid:
        active_list = list_people(store, include_inactive=False)
        fallback = active_list[0]["id"] if active_list else "me"
        store.set_default_trade_person(fallback)

    return {
        "id": pid,
        "name": next_name,
        "role": next_role,
        "active": next_active,
        "builtin": pid in {"me", "partner"},
        "created_at": str(row["created_at"] or ""),
        "updated_at": now,
    }


def add_bookkeeping_entry(
    store: Any,
    *,
    entry_date: str,
    kind: str,
    category: str = "",
    person_id: str = "",
    symbol: str = "",
    currency: str = "USD",
    fx_rate: float = 1.0,
    raw_amount: float,
    note: str = "",
) -> dict[str, Any]:
    ensure_seeded_people(store)
    k = str(kind or "").strip().lower()
    if k not in VALID_KINDS:
        raise ValueError(f"不支持的记账类型：{kind}")

    edate = str(entry_date or "").strip()[:10]
    if not DATE_RE.match(edate):
        edate = datetime.now(ET).date().isoformat()
    else:
        try:
            date.fromisoformat(edate)
        except ValueError as exc:
            raise ValueError("记账日期格式无效") from exc

    pid = str(person_id or "").strip()
    if pid:
        if not VALID_PERSON_ID_RE.match(pid):
            raise ValueError("关联人员标识无效")
        found = store.conn.execute("SELECT id FROM bookkeeping_people WHERE id = ?", (pid,)).fetchone()
        if found is None:
            raise ValueError("关联人员不存在")

    try:
        raw_val = float(raw_amount)
    except (TypeError, ValueError) as exc:
        raise ValueError("金额必须是有效数字") from exc
    if not math.isfinite(raw_val) or raw_val < 0.005 or raw_val > MAX_AMOUNT:
        raise ValueError("金额须为大于 0 的有限数字且在合理范围内")

    try:
        fx = float(fx_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("汇率必须是有效数字") from exc
    if not math.isfinite(fx) or fx <= 0 or fx > MAX_FX_RATE:
        raise ValueError("汇率须为有限正数")

    ccy = _clean_text(currency, 8).upper() or "USD"
    if ccy == "USD":
        fx = 1.0
    base_abs = round(abs(raw_val) * fx, 2)
    if base_abs <= 0:
        raise ValueError("折算入账金额不能为 0")
    signed_usd = -base_abs if k == "expense" else base_abs

    cat = _clean_text(category, 24) or KIND_LABELS[k]
    sym = re.sub(r"[^A-Z0-9.\-]", "", str(symbol or "").strip().upper())[:16]
    clean_note = _clean_text(note, 160)
    now = _now_iso(store)

    with transaction(store.conn):
        cur = store.conn.execute(
            "INSERT INTO bookkeeping_entries("
            "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (edate, k, cat, pid, sym, ccy, fx, round(abs(raw_val), 4), signed_usd, clean_note, now, now),
        )
        rid = int(cur.lastrowid or 0)

    return {
        "id": rid,
        "entry_date": edate,
        "kind": k,
        "kind_zh": KIND_LABELS[k],
        "category": cat,
        "person_id": pid,
        "symbol": sym,
        "currency": ccy,
        "fx_rate": fx,
        "raw_amount": round(abs(raw_val), 4),
        "amount_usd": signed_usd,
        "note": clean_note,
        "created_at": now,
        "updated_at": now,
    }


def delete_bookkeeping_entry(store: Any, entry_id: int) -> bool:
    with transaction(store.conn):
        cur = store.conn.execute("DELETE FROM bookkeeping_entries WHERE id = ?", (int(entry_id),))
    return bool(cur.rowcount)


def list_bookkeeping_entries(store: Any) -> list[dict[str, Any]]:
    rows = store.conn.execute(
        "SELECT id, entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at "
        "FROM bookkeeping_entries ORDER BY entry_date DESC, id DESC"
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "entry_date": str(r["entry_date"]),
            "kind": str(r["kind"]),
            "kind_zh": KIND_LABELS.get(str(r["kind"]), str(r["kind"])),
            "category": str(r["category"] or ""),
            "person_id": str(r["person_id"] or ""),
            "symbol": str(r["symbol"] or ""),
            "currency": str(r["currency"] or "USD"),
            "fx_rate": float(r["fx_rate"] or 1.0),
            "raw_amount": float(r["raw_amount"] or 0.0),
            "amount_usd": float(r["amount_usd"] or 0.0),
            "note": str(r["note"] or ""),
            "created_at": str(r["created_at"] or ""),
            "updated_at": str(r["updated_at"] or ""),
        }
        for r in rows
    ]


def build_bookkeeping_summary(
    *,
    store: Any,
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    borrow_fees: list[dict[str, Any]] | None = None,
    preset: str = "",
    start_str: str = "",
    end_str: str = "",
    person_filter: str = "all",
    kind_filter: str = "all",
    query: str = "",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """独立记账总账：单向只读联动同期交易历史已实现盈亏，叠加手动费用/分红/收入与多人统计。"""
    people = list_people(store, include_inactive=True)
    people_names = {p["id"]: p["name"] for p in people}
    all_entries = list_bookkeeping_entries(store)

    now_et_day = (now_utc or datetime.now(timezone.utc)).astimezone(ET).date()
    cand_dates = [e["entry_date"] for e in all_entries if e["entry_date"]]
    for ex in raw_executions or ():
        d_raw = ex if isinstance(ex, dict) else {}
        td = str(d_raw.get("trade_date") or d_raw.get("exec_time") or "")[:10]
        if len(td) == 10 and td[4] == "-" and td[7] == "-":
            cand_dates.append(td)
    earliest = date.fromisoformat(min(cand_dates)) if cand_dates else now_et_day
    cutoff = max(now_et_day, date.fromisoformat(max(cand_dates))) if cand_dates else now_et_day
    start_iso, end_iso, resolved_preset = resolve_et_date_range(
        preset or ("month" if not start_str and not end_str else "custom"),
        start_str,
        end_str,
        cutoff_date=cutoff,
        earliest_date=earliest,
    )

    # 单向只读汇总同期交易历史已实现净盈亏（含自动借券费）
    pnl_rep = build_pnl_time_report(
        raw_executions=raw_executions,
        manual_pairings=manual_pairings,
        assignments=store.list_exec_trader_assignments() if hasattr(store, "list_exec_trader_assignments") else {},
        default_trader=store.get_default_trade_person() if hasattr(store, "get_default_trade_person") else "me",
        people=people,
        preset="custom",
        start_str=start_iso,
        end_str=end_iso,
        now_utc=now_utc,
    )
    trade_pnl_only = float((pnl_rep.get("summary") or {}).get("net_pnl_usd") or 0.0)
    borrow_in_range = sum(
        float(b.get("fee_usd") or 0.0)
        for b in (borrow_fees or ())
        if start_iso <= str(b.get("value_date") or "")[:10] <= end_iso
    )
    trade_realized_usd = round(trade_pnl_only + borrow_in_range, 2)

    range_entries = [e for e in all_entries if start_iso <= e["entry_date"] <= end_iso]
    for e in range_entries:
        pid = e["person_id"]
        e["person_name"] = "公共" if not pid else people_names.get(pid, f"已归档({pid})")

    div_income_usd = round(sum(e["amount_usd"] for e in range_entries if e["kind"] in {"dividend", "income"}), 2)
    expense_usd = round(sum(e["amount_usd"] for e in range_entries if e["kind"] == "expense"), 2)
    payout_usd = round(sum(e["amount_usd"] for e in range_entries if e["kind"] == "payout"), 2)
    combined_net_usd = round(trade_realized_usd + div_income_usd + expense_usd, 2)

    # 按人员汇总（含历史停用或未知人员，确保零丢失）
    p_stats: dict[str, dict[str, Any]] = {}
    for p in people:
        p_stats[p["id"]] = {
            "id": p["id"],
            "name": p["name"],
            "role": p["role"],
            "active": p["active"],
            "builtin": p["builtin"],
            "entry_count": 0,
            "expense_usd": 0.0,
            "dividend_income_usd": 0.0,
            "payout_usd": 0.0,
        }
    p_stats[""] = {
        "id": "",
        "name": "公共",
        "role": "",
        "active": True,
        "builtin": True,
        "entry_count": 0,
        "expense_usd": 0.0,
        "dividend_income_usd": 0.0,
        "payout_usd": 0.0,
    }
    cat_map: dict[str, float] = defaultdict(float)

    for e in range_entries:
        pid = e["person_id"]
        if pid not in p_stats:
            p_stats[pid] = {
                "id": pid,
                "name": f"已归档({pid})",
                "role": "",
                "active": False,
                "builtin": False,
                "entry_count": 0,
                "expense_usd": 0.0,
                "dividend_income_usd": 0.0,
                "payout_usd": 0.0,
            }
        b = p_stats[pid]
        b["entry_count"] += 1
        if e["kind"] == "expense":
            b["expense_usd"] = round(b["expense_usd"] + e["amount_usd"], 2)
            cat_map[e["category"]] = round(cat_map[e["category"]] + e["amount_usd"], 2)
        elif e["kind"] in {"dividend", "income"}:
            b["dividend_income_usd"] = round(b["dividend_income_usd"] + e["amount_usd"], 2)
            cat_map[e["category"]] = round(cat_map[e["category"]] + e["amount_usd"], 2)
        elif e["kind"] == "payout":
            b["payout_usd"] = round(b["payout_usd"] + e["amount_usd"], 2)

    pf = str(person_filter if person_filter is not None else "all").strip()
    kf = str(kind_filter or "all").strip().lower()
    q_up = str(query or "").strip().upper()
    filtered_entries = [
        e
        for e in range_entries
        if (pf == "all" or e["person_id"] == pf)
        and (kf in {"", "all"} or e["kind"] == kf)
        and (
            not q_up
            or q_up in (e["note"] or "").upper()
            or q_up in (e["category"] or "").upper()
            or q_up in (e["symbol"] or "").upper()
            or q_up in (e["person_name"] or "").upper()
        )
    ]

    by_person = [p_stats[p["id"]] for p in people]
    for pid, obj in p_stats.items():
        if pid and pid not in people_names:
            by_person.append(obj)
    if p_stats[""]["entry_count"] > 0:
        by_person.append(p_stats[""])

    by_category = [
        {"category": k, "amount_usd": v}
        for k, v in sorted(cat_map.items(), key=lambda kv: abs(kv[1]), reverse=True)
    ]

    return {
        "ok": True,
        "preset": resolved_preset,
        "start_date": start_iso,
        "end_date": end_iso,
        "cutoff_date": cutoff.isoformat(),
        "people": people,
        "summary": {
            "trade_realized_usd": trade_realized_usd,
            "dividend_income_usd": div_income_usd,
            "expense_usd": expense_usd,
            "payout_usd": payout_usd,
            "combined_net_usd": combined_net_usd,
        },
        "by_person": by_person,
        "by_category": by_category,
        "entries": filtered_entries,
    }


def export_bookkeeping_csv(summary: dict[str, Any]) -> str:
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    w.writerow(["日期", "类型", "分类", "人员", "股票", "原币", "原币金额", "汇率", "折算金额", "备注"])
    for e in summary.get("entries") or ():
        w.writerow(
            [
                safe_csv_cell(e.get("entry_date") or ""),
                safe_csv_cell(e.get("kind_zh") or ""),
                safe_csv_cell(e.get("category") or ""),
                safe_csv_cell(e.get("person_name") or ""),
                safe_csv_cell(e.get("symbol") or ""),
                safe_csv_cell(e.get("currency") or "USD"),
                f"{float(e.get('raw_amount') or 0):.2f}",
                f"{float(e.get('fx_rate') or 1):.4f}",
                f"{float(e.get('amount_usd') or 0):.2f}",
                safe_csv_cell(e.get("note") or ""),
            ]
        )
    return buf.getvalue()
