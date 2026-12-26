"""归属修改的影响预览、改前记录与撤销（ADR-0036 补充）：预览只在内存账本副本上试算，绝不写真账本。"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Any

from ibkr_engine.db import SerializedConnection, transaction

EPS = 1e-6


def snapshot_owner_state(store: Any) -> dict[tuple[str, str], str]:
    """当前全部归属指派：键为 (来源, 主键)，值为归属人。"""
    out: dict[tuple[str, str], str] = {}
    conn = store.conn
    for r in conn.execute("SELECT target_kind, target_id, owner_id FROM ledger_owner_assignments").fetchall():
        out[(str(r["target_kind"]), str(r["target_id"]))] = str(r["owner_id"])
    for r in conn.execute("SELECT exec_id, trader_id FROM exec_trader_assignments").fetchall():
        out[("exec_legacy", str(r["exec_id"]))] = str(r["trader_id"])
    for r in conn.execute("SELECT match_id, owner_id FROM manual_match_groups").fetchall():
        out[("manual_match", str(r["match_id"]))] = str(r["owner_id"])
    for r in conn.execute("SELECT id, person_id FROM bookkeeping_entries").fetchall():
        out[("bk", str(r["id"]))] = str(r["person_id"])
    for key, owner in (store.get_trader_config().get("position_overrides") or {}).items():
        out[("pos", str(key))] = str(owner)
    return out


def record_owner_change_in_tx(store: Any, before: dict[tuple[str, str], str], owner_id: str, now_iso: str) -> int | None:
    """在改属事务内记下每一项的改前 / 改后归属，返回可用于撤销的编号；没有实际变化返回 None。"""
    after = snapshot_owner_state(store)
    changes = [
        {"kind": k[0], "id": k[1], "before": before.get(k), "after": after.get(k)}
        for k in sorted(before.keys() | after.keys())
        if before.get(k) != after.get(k)
    ]
    if not changes:
        return None
    cur = store.conn.execute(
        "INSERT INTO owner_change_log(at, owner_id, changes_json) VALUES (?, ?, ?)",
        (now_iso, owner_id, json.dumps(changes, ensure_ascii=False)),
    )
    return int(cur.lastrowid)


def _restore_one(store: Any, kind: str, tid: str, owner: str | None, now_iso: str) -> None:
    conn = store.conn
    if kind == "pos":
        store.save_trader_config({"position_override": {"symbol": tid, "trader_id": owner or ""}})
    elif kind == "manual_match":
        store.update_manual_match_group_owner_in_tx(tid, owner, now_iso)
    elif kind == "bk":
        conn.execute(
            "UPDATE bookkeeping_entries SET person_id = ?, row_version = row_version + 1, updated_at = ? WHERE id = ?",
            (owner, now_iso, int(tid)),
        )
    elif kind == "exec_legacy":
        if owner is None:
            conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (tid,))
        else:
            conn.execute(
                "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                (tid, owner, now_iso),
            )
    elif owner is None:
        conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = ? AND target_id = ?", (kind, tid))
    else:
        conn.execute(
            "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) VALUES (?, ?, ?, ?, 1) "
            "ON CONFLICT(target_kind, target_id) DO UPDATE SET owner_id = excluded.owner_id, updated_at = excluded.updated_at, "
            "row_version = ledger_owner_assignments.row_version + 1",
            (kind, tid, owner, now_iso),
        )


def undo_owner_change(store: Any, change_id: int) -> dict[str, Any]:
    """把一次改属整批恢复到改前；其中任何一项之后又被改过则整批拒绝，不覆盖后来的修改。"""
    now = store._now_utc_z()
    with transaction(store.conn):
        row = store.conn.execute("SELECT changes_json, undone_at FROM owner_change_log WHERE id = ?", (int(change_id),)).fetchone()
        if row is None:
            raise ValueError("找不到这次归属修改")
        if row["undone_at"]:
            raise ValueError("这次修改已经撤销过")
        changes = json.loads(row["changes_json"])
        current = snapshot_owner_state(store)
        if any(current.get((c["kind"], c["id"])) != c["after"] for c in changes):
            raise ValueError("之后又改过其中的归属，不能撤销")
        known = {str(r["id"]) for r in store.conn.execute("SELECT id FROM bookkeeping_people").fetchall()}
        if any(c["before"] and c["before"] not in known for c in changes):
            raise ValueError("原归属已被删除，不能撤销")
        for c in changes:
            _restore_one(store, c["kind"], c["id"], c["before"], now)
        store.conn.execute("UPDATE owner_change_log SET undone_at = ? WHERE id = ?", (now, int(change_id)))
        store._bump_ledger_rev()
    return {"ok": True, "change_id": int(change_id), "restored_count": len(changes)}


def _scratch_store(store: Any) -> Any:
    """真账本的内存副本；试算完即丢。"""
    mem = sqlite3.connect(":memory:", check_same_thread=False)
    mem.row_factory = sqlite3.Row
    with store.conn.lock:
        store.conn._conn.backup(mem)
    return type(store)(SerializedConnection(mem), clock=store.clock)


def _report(store: Any, raw_executions: Any, positions: list[Any], coverage_to: str) -> dict[str, Any]:
    from ibkr_engine.bookkeeping import list_people
    from ibkr_engine.trader_reports import build_subbook_report

    return build_subbook_report(
        raw_executions=raw_executions,
        manual_pairings=store.list_manual_pairings(),
        manual_match_groups=store.list_manual_match_groups(),
        assignments=store.list_ledger_owner_assignments(),
        trader_config=store.get_trader_config(),
        borrow_fees=store.list_flex_borrow_fees(),
        flex_dividends=store.list_flex_dividends(),
        people=list_people(store, include_inactive=True),
        default_history=store.get_owner_default_history(),
        default_owner=store.get_default_trade_person(),
        live_positions=positions,
        start_str="2000-01-01",
        trader_filter="all",
        coverage_to=coverage_to,
    )


def round_trip_row_key(rt: dict[str, Any]) -> str:
    """已实现行去掉归属后的稳定标识：改属前后是同一行。"""
    parts = str(rt["round_trip_id"]).split("|")
    return "|".join(parts[:4] + parts[5:])


def _diff_rows(before: list[dict], after: list[dict], key_fn: Any, pnl_field: str, owner_id: str) -> list[dict[str, Any]]:
    def index(rows: list[dict]) -> tuple[dict, dict]:
        shares: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
        meta: dict[str, dict] = {}
        for r in rows:
            k = key_fn(r)
            meta[k] = r
            cell = shares[k][str(r["trader_id"])]
            cell[0] += float(r.get("qty") or 0.0)
            cell[1] += float(r.get(pnl_field) or 0.0)
        return shares, meta

    b_sh, b_meta = index(before)
    a_sh, a_meta = index(after)
    out: list[dict[str, Any]] = []
    for k in b_sh.keys() | a_sh.keys():
        b, a = b_sh.get(k, {}), a_sh.get(k, {})
        if all(abs(b.get(t, (0.0, 0.0))[0] - a.get(t, (0.0, 0.0))[0]) <= EPS for t in set(b) | set(a)):
            continue
        r = a_meta.get(k) or b_meta[k]
        b_to, a_to = b.get(owner_id, (0.0, 0.0)), a.get(owner_id, (0.0, 0.0))
        moved = abs(a_to[0] - b_to[0])
        total = sum(v[0] for v in a.values())
        out.append(
            {
                "key": k,
                "trade_date": r.get("trade_date") or "",
                "symbol": r["symbol"],
                "direction_zh": r.get("direction_zh") or "",
                "qty": moved,
                "total_qty": total,
                "partial": len(a) > 1,
                "from_owners": sorted(t for t in b if t != owner_id),
                "pnl_usd": a_to[1] - b_to[1],
            }
        )
    out.sort(key=lambda x: (x["trade_date"], x["symbol"], x["key"]), reverse=True)
    return out


def preview_owner_change(
    store: Any,
    *,
    targets: list[dict[str, Any]],
    owner_id: str,
    raw_executions: Any,
    live_positions: list[Any] | None = None,
    coverage_to: str = "",
) -> dict[str, Any]:
    """试算一次改属会动到哪些已实现行、未平持仓与各人合计；校验失败与真正保存时抛同样的错。"""
    from ibkr_engine.bookkeeping import batch_update_entry_owners

    positions = list(live_positions or ())
    scratch = _scratch_store(store)
    try:
        before = _report(scratch, raw_executions, positions, coverage_to)
        res = batch_update_entry_owners(scratch, targets=targets, owner_id=owner_id, raw_executions=raw_executions)
        after = _report(scratch, raw_executions, positions, coverage_to)
    finally:
        scratch.conn.close()

    oid = res["owner_id"]
    names = {str(o["id"]): str(o["name"]) for o in after["owners"]}
    rows = _diff_rows(before["round_trips"], after["round_trips"], round_trip_row_key, "net_pnl_usd", oid)
    lots = _diff_rows(before["open_lots"], after["open_lots"], lambda x: str(x["lot_key"]).rsplit("|", 1)[0], "unrealized_pnl_usd", oid)
    for r in rows + lots:
        r["from_names"] = [names.get(t, t) for t in r.pop("from_owners")]

    def totals(rep: dict[str, Any], field: str) -> dict[str, float]:
        return {str(o["id"]): float(o.get(field) or 0.0) for o in rep["owners"]}

    b_net, a_net = totals(before, "trade_net_pnl_usd"), totals(after, "trade_net_pnl_usd")
    b_fee, a_fee = totals(before, "borrow_fee_usd"), totals(after, "borrow_fee_usd")
    b_div, a_div = totals(before, "dividend_usd"), totals(after, "dividend_usd")
    owners = [
        {"id": t, "name": names.get(t, t), "before_usd": b_net.get(t, 0.0), "after_usd": a_net.get(t, 0.0)}
        for t in names
        if abs(a_net.get(t, 0.0) - b_net.get(t, 0.0)) > 0.005
    ]
    return {
        "ok": True,
        "owner_id": oid,
        "owner_name": res["owner_name"],
        "rows": rows,
        "lots": lots,
        "owners": owners,
        "fees_change": any(abs(a_fee.get(t, 0.0) - b_fee.get(t, 0.0)) > 0.005 or abs(a_div.get(t, 0.0) - b_div.get(t, 0.0)) > 0.005 for t in names),
    }
