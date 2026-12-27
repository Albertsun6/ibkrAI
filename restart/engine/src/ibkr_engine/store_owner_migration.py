"""ADR-0024 (v11) 多归属账本幂等迁移、基线备份与旧结算只读冻结触发器（叶子模块，零循环导入）。"""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

from ibkr_engine.db import transaction
from ibkr_engine.owner_defaults import owner_defaults
from ibkr_engine.store_ledger_reports import _VALID_PERSON_ID_RE, normalize_utc_iso

logger = logging.getLogger(__name__)


def resolve_db_backups_dir(conn: Any) -> Path | None:
    try:
        rows = conn.execute("PRAGMA database_list").fetchall()
        for r in rows:
            if str(r["name"] or "") == "main":
                fpath = str(r["file"] or "").strip()
                if fpath and fpath != ":memory:":
                    return Path(fpath).resolve().parent / "backups"
    except Exception:
        logger.warning("解析数据库备份目录失败", exc_info=True)
        return None
    return None


def ensure_settlement_freeze_triggers_in_tx(conn: Any) -> None:
    """逐条执行 DDL，绝不在嵌套 transaction() 内调 executescript（会隐式 COMMIT 销毁 SAVEPOINT）。"""
    msg = "trader_settlements is frozen after v11 migration; write bookkeeping_entries(kind=payout)"
    for suffix, event in (("ins", "INSERT"), ("upd", "UPDATE"), ("del", "DELETE")):
        conn.execute(
            f"CREATE TRIGGER IF NOT EXISTS trader_settlements_freeze_{suffix} "
            f"BEFORE {event} ON trader_settlements "
            "WHEN EXISTS (SELECT 1 FROM engine_meta WHERE key = 'ledger.settlements_frozen' AND value = '1') "
            f"BEGIN SELECT RAISE(ABORT, '{msg}'); END"
        )


def run_ledger_v11_migration(store: Any) -> None:
    """幂等执行 ADR-0024 (v11) 账本迁移、基线备份与旧结算只读冻结。"""
    if getattr(store, "_v11_migrated_cache", False):
        return
    if store.get_meta("ledger.v11_migrated", "") == "1":
        store._ensure_settlement_freeze_triggers()
        if not store._in_outer_transaction():
            store._v11_migrated_cache = True
        return

    bdir = resolve_db_backups_dir(store.conn)
    if bdir is not None:
        bpath = bdir / "ledger_baseline_v11.json"
        if not bpath.exists():
            bdir.mkdir(parents=True, exist_ok=True)
            snap = {
                "created_at": store._now_utc_z(),
                "bookkeeping_people": [dict(r) for r in store.conn.execute("SELECT * FROM bookkeeping_people").fetchall()],
                "bookkeeping_entries": [dict(r) for r in store.conn.execute("SELECT * FROM bookkeeping_entries").fetchall()],
                "trader_settlements": [dict(r) for r in store.conn.execute("SELECT * FROM trader_settlements").fetchall()],
                "exec_trader_assignments": [dict(r) for r in store.conn.execute("SELECT * FROM exec_trader_assignments").fetchall()],
                "trader_config": store.get_meta("trader.config", ""),
                "default_person": store.get_meta("trades.default_person", ""),
            }
            bpath.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")

    now = store._now_utc_z()
    base = owner_defaults(store)
    cfg = store.get_trader_config()
    name_map = {str(t["id"]): str(t["name"]) for t in cfg.get("traders") or [] if isinstance(t, dict)}

    with transaction(store.conn):
        if store.get_meta("ledger.v11_migrated", "") == "1":
            return

        n_people = int(store.conn.execute("SELECT COUNT(*) FROM bookkeeping_people").fetchone()[0] or 0)
        if n_people == 0 and store.get_meta("bookkeeping.people_seeded", "") != "1":
            store.conn.executemany(
                "INSERT INTO bookkeeping_people(id, name, role, active, is_default, row_version, sort_order, created_at, updated_at) "
                "VALUES (?, ?, ?, 1, 0, 1, ?, ?, ?)",
                [(pid, name_map.get(pid) or name, role, order, now, now) for pid, name, role, order in base.people],
            )
            store.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('bookkeeping.people_seeded', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )

        all_people = store.conn.execute(
            "SELECT id, active, is_default FROM bookkeeping_people ORDER BY sort_order ASC, created_at ASC, id ASC"
        ).fetchall()
        active_ids = [str(r["id"]) for r in all_people if int(r["active"] or 0) == 1]
        all_ids = [str(r["id"]) for r in all_people]

        trades_def = str(store.get_meta("trades.default_person", "") or "").strip()
        cfg_def = str(cfg.get("default_trader") or base.default_trader).strip()
        cur_defaults = [str(r["id"]) for r in all_people if int(r["is_default"] or 0) == 1 and int(r["active"] or 0) == 1]
        if trades_def and trades_def in active_ids:
            default_owner = trades_def
        elif cur_defaults:
            default_owner = cur_defaults[0]
        elif cfg_def in active_ids:
            default_owner = cfg_def
        elif active_ids:
            default_owner = active_ids[0]
        else:
            default_owner = all_ids[0] if all_ids else base.default_trader

        store.conn.execute("UPDATE bookkeeping_people SET is_default = 0")
        store.conn.execute("UPDATE bookkeeping_people SET is_default = 1 WHERE id = ?", (default_owner,))
        store.conn.execute(
            "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (default_owner,),
        )

        n_hist = int(store.conn.execute("SELECT COUNT(*) FROM owner_default_history").fetchone()[0] or 0)
        if n_hist == 0:
            pre_start_owner = str(cfg.get("pre_start_trader") or base.pre_start_trader).strip()
            if pre_start_owner not in all_ids:
                pre_start_owner = default_owner
            coop_date = str(cfg.get("coop_start_date") or base.start_date).strip()[:10]
            coop_utc = normalize_utc_iso(coop_date) if coop_date else ""
            store.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                "VALUES ('1900-01-01T00:00:00Z', 'default', '', ?, ?)",
                (pre_start_owner, now),
            )
            coop_owner = cfg_def if cfg_def in all_ids else default_owner
            if coop_utc:
                store.conn.execute(
                    "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                    "VALUES (?, 'default', '', ?, ?)",
                    (coop_utc, coop_owner, now),
                )
            if trades_def and trades_def in all_ids and trades_def != coop_owner:
                store.conn.execute(
                    "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                    "VALUES (?, 'default', '', ?, ?)",
                    (max(now, coop_utc), trades_def, now),
                )
            for sym, sym_owner in (cfg.get("symbol_defaults") or {}).items():
                sk = str(sym or "").strip().upper()
                so = str(sym_owner or "").strip()
                if sk and so in all_ids:
                    store.conn.execute(
                        "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                        "VALUES ('1900-01-01T00:00:00Z', 'symbol_default', ?, ?, ?)",
                        (sk, so, now),
                    )

        old_exec_rows = store.conn.execute("SELECT exec_id, trader_id, updated_at FROM exec_trader_assignments").fetchall()
        for r in old_exec_rows:
            eid = str(r["exec_id"] or "").strip()
            tid = str(r["trader_id"] or "").strip()
            if eid and _VALID_PERSON_ID_RE.match(tid):
                store.conn.execute(
                    "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                    "VALUES ('exec', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                    (eid, tid, str(r["updated_at"] or now)),
                )

        batch_id = f"v11_{uuid.uuid4().hex[:8]}"
        empty_rows = store.conn.execute(
            "SELECT id, person_id, row_version FROM bookkeeping_entries WHERE TRIM(COALESCE(person_id, '')) = ''"
        ).fetchall()
        for r in empty_rows:
            rid = int(r["id"])
            rv = int(r["row_version"] or 1) + 1
            store.conn.execute(
                "UPDATE bookkeeping_entries SET person_id = ?, row_version = ?, updated_at = ? WHERE id = ?",
                (default_owner, rv, now, rid),
            )
            store.conn.execute(
                "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                "VALUES (?, ?, 'bookkeeping_entries', ?, ?, ?, ?, ?)",
                (batch_id, now, str(rid), str(r["person_id"] or ""), default_owner, rv, '{"reason":"empty_person_id_backfill"}'),
            )

        old_settles = store.conn.execute(
            "SELECT id, trader_id, settle_date, amount_usd, note, created_at FROM trader_settlements ORDER BY id ASC"
        ).fetchall()
        for r in old_settles:
            sid = int(r["id"])
            exists = store.conn.execute(
                "SELECT id FROM bookkeeping_entries WHERE legacy_settlement_id = ?", (sid,)
            ).fetchone()
            if exists is not None:
                continue
            tid = str(r["trader_id"] or "").strip()
            if not tid or tid not in all_ids:
                store.conn.execute(
                    "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                    "VALUES (?, ?, 'trader_settlements', ?, ?, ?, 1, ?)",
                    (batch_id, now, str(sid), tid, default_owner, '{"reason":"missing_or_unknown_trader"}'),
                )
                tid = default_owner
            sdate = str(r["settle_date"] or "").strip()[:10] or store.clock.today_et().isoformat()
            amt = float(r["amount_usd"] or 0.0)
            note = str(r["note"] or "").strip()[:120]
            created_at = str(r["created_at"] or now)
            clash = store.conn.execute(
                "SELECT id FROM bookkeeping_entries "
                "WHERE kind = 'payout' AND person_id = ? AND ABS(amount_usd - ?) < 0.01 "
                "AND ABS(julianday(entry_date) - julianday(?)) <= 1",
                (tid, amt, sdate),
            ).fetchone()
            needs_review = 1 if clash is not None else 0
            if needs_review and "疑似与人工录入重复" not in note:
                note = (f"{note} [疑似与人工录入重复]" if note else "[疑似与人工录入重复]")[:120]
            store.conn.execute(
                "INSERT INTO bookkeeping_entries("
                "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, "
                "note, created_at, updated_at, legacy_settlement_id, needs_review, row_version"
                ") VALUES (?, 'payout', '利润分配', ?, '', 'USD', 1.0, ?, ?, ?, ?, ?, ?, ?, 1)",
                (sdate, tid, abs(amt), amt, note, created_at, now, sid, needs_review),
            )
            if needs_review:
                store.conn.execute(
                    "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                    "VALUES (?, ?, 'trader_settlements', ?, ?, ?, 1, ?)",
                    (batch_id, now, str(sid), tid, tid, '{"reason":"suspected_duplicate_payout_flagged"}'),
                )

        store.conn.execute(
            "INSERT INTO engine_meta(key, value) VALUES ('ledger.settlements_frozen', '1') "
            "ON CONFLICT(key) DO UPDATE SET value = '1'"
        )
        ensure_settlement_freeze_triggers_in_tx(store.conn)
        store.conn.execute(
            "INSERT INTO engine_meta(key, value) VALUES ('ledger.v11_migrated', '1') "
            "ON CONFLICT(key) DO UPDATE SET value = '1'"
        )
    if not store._in_outer_transaction():
        store._v11_migrated_cache = True
    store._bump_ledger_rev()
