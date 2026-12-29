"""融资利息：只认报表里真实扣款、入账的行（ADR-0024 2026-12-30 修订）。每日计提只留底，不算费用。"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Collection
from datetime import date, timedelta
from typing import Any

from ibkr_engine.store_ledger_reports import _VALID_PERSON_ID_RE

NO_CHARGE_NOTE = "报表里没有利息扣款"
_CASH_TYPES = {"broker interest paid", "broker interest received"}


def is_interest_cash(raw_type: str, level_of_detail: str, description: str) -> bool:
    """盈透把每月借券费也记成 Broker Interest Paid；借券费已按每日明细入账，这里跳过，免得算两遍。"""
    return (
        raw_type.strip().lower() in _CASH_TYPES
        and "SUMMARY" not in level_of_detail.upper()
        and "BORROW" not in description.upper()
    )


def interest_cash_key(tx_id: str, parts: tuple[str, ...], seen: Counter[str]) -> str:
    if tx_id:
        return f"tx_{tx_id}"
    fp = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]
    seen[fp] += 1
    return f"fp_{fp}_{seen[fp]}"


def interest_charges(
    vouchers: list[dict[str, Any]] | None,
    assignments: dict[tuple[str, str], str] | None,
    people: Collection[str],
    default_owner: str,
) -> list[dict[str, Any]]:
    """真实利息行，带归属和入账日。报告页和记账页共用。"""
    fallback = "me" if "me" in people else default_owner
    out = []
    for v in vouchers or ():
        if v.get("source") != "cash":
            continue
        owner = str((assignments or {}).get(("int", v["interest_key"])) or "")
        out.append(dict(v, trader_id=owner if _VALID_PERSON_ID_RE.match(owner) else fallback, entry_date=v["post_date"]))
    return out


def _inherited_owner(conn: Any, account: str, post_date: str) -> str:
    """以前给计提凭证改过归属的，对应月份的扣款沿用。扣款在次月初，所以看上个月到入账日；归属不一致就不猜。"""
    posted = date.fromisoformat(post_date)
    month_start = (posted.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
    rows = conn.execute(
        "SELECT DISTINCT a.owner_id FROM flex_interest_vouchers v JOIN ledger_owner_assignments a "
        "ON a.target_kind = 'int' AND a.target_id = v.interest_key "
        "WHERE v.source = 'accrual' AND v.superseded = 0 AND v.account_masked = ? AND v.from_date <= ? AND v.to_date >= ?",
        (account, post_date, month_start),
    ).fetchall()
    return str(rows[0]["owner_id"]) if len(rows) == 1 else ""


def save_interest_cash(conn: Any, v: Any, now: str) -> None:
    """存一条真实扣款：按交易号去重；同一笔先没有交易号、后来有了，也只留一条。"""
    old = conn.execute(
        "SELECT interest_key FROM flex_interest_vouchers WHERE source = 'cash' AND interest_key != ? AND account_masked = ? "
        "AND post_date = ? AND currency = ? AND ABS(raw_amount - ?) < 0.000001 AND description = ? "
        "AND (interest_key LIKE 'fp!_%' ESCAPE '!') = ? LIMIT 1",
        (v.interest_key, v.account_masked, v.post_date, v.currency, v.raw_amount, v.description, int(v.interest_key.startswith("tx_"))),
    ).fetchone()
    if old is not None and v.interest_key.startswith("fp_"):
        return
    known = conn.execute("SELECT 1 FROM flex_interest_vouchers WHERE interest_key = ?", (v.interest_key,)).fetchone()
    if old is not None and known is None:
        conn.execute("UPDATE flex_interest_vouchers SET interest_key = ? WHERE interest_key = ?", (v.interest_key, old["interest_key"]))
        conn.execute(
            "UPDATE ledger_owner_assignments SET target_id = ? WHERE target_kind = 'int' AND target_id = ?",
            (v.interest_key, old["interest_key"]),
        )
    elif known is None and (owner := _inherited_owner(conn, v.account_masked, v.post_date)):
        conn.execute(
            "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) VALUES ('int', ?, ?, ?) "
            "ON CONFLICT(target_kind, target_id) DO NOTHING",
            (v.interest_key, owner, now),
        )
    conn.execute(
        "INSERT INTO flex_interest_vouchers(interest_key, from_date, to_date, post_date, account_masked, currency, amount_usd, "
        "is_period_accrual, pending_reconcile, updated_at, source, description, fx_rate, raw_amount) "
        "VALUES (?, '', '', ?, ?, ?, ?, 0, ?, ?, 'cash', ?, ?, ?) "
        "ON CONFLICT(interest_key) DO UPDATE SET post_date = excluded.post_date, currency = excluded.currency, "
        "amount_usd = excluded.amount_usd, pending_reconcile = excluded.pending_reconcile, updated_at = excluded.updated_at, "
        "description = excluded.description, fx_rate = excluded.fx_rate, raw_amount = excluded.raw_amount "
        "WHERE excluded.pending_reconcile <= flex_interest_vouchers.pending_reconcile",
        (v.interest_key, v.post_date, v.account_masked, v.currency, v.amount_usd, int(v.fx_rate is None), now, v.description, v.fx_rate, v.raw_amount),
    )
