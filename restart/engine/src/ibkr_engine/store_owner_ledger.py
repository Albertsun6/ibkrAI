"""EngineStore 多人分账配置、v11 账本迁移、归属指派、规则历史与分润结算 Mixin。"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from ibkr_engine.db import dumps, loads, transaction
from ibkr_engine.store_ledger_reports import _VALID_PERSON_ID_RE, normalize_utc_iso

logger = logging.getLogger(__name__)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class EngineOwnerLedgerMixin:
    def get_trader_config(self) -> dict[str, Any]:
        default_cfg: dict[str, Any] = {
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
        raw = loads(self.get_meta("trader.config", ""))
        names = {"partner": "合作", "me": "我"}
        if raw:
            for item in raw.get("traders") or []:
                if isinstance(item, dict) and item.get("id") in names:
                    nm = str(item.get("name") or "").strip()[:16]
                    if nm:
                        names[item["id"]] = nm
        try:
            prows = self.conn.execute(
                "SELECT id, name FROM bookkeeping_people WHERE id IN ('partner', 'me')"
            ).fetchall()
            for r in prows:
                pid = str(r["id"] or "").strip()
                pnm = str(r["name"] or "").strip()[:16]
                if pid in names and pnm:
                    names[pid] = pnm
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc).lower():
                raise
        if not raw:
            default_cfg["traders"] = [
                {"id": "partner", "name": names["partner"]},
                {"id": "me", "name": names["me"]},
            ]
            return default_cfg
        def_trader = str(raw.get("default_trader") or "partner").strip()
        if not _VALID_PERSON_ID_RE.match(def_trader):
            def_trader = "partner"
        def_view = str(raw.get("default_view_trader") or "partner").strip()
        if def_view != "all" and not _VALID_PERSON_ID_RE.match(def_view):
            def_view = "partner"
        pre_trader = str(raw.get("pre_start_trader") or "me").strip()
        if not _VALID_PERSON_ID_RE.match(pre_trader):
            pre_trader = "me"
        start_str = str(raw.get("coop_start_date") or "2026-11-27").strip()[:10]
        if len(start_str) != 10:
            start_str = "2026-11-27"
        sym_defs: dict[str, str] = {}
        for k, v in (raw.get("symbol_defaults") or {}).items():
            sk = str(k or "").strip().upper()
            sv = str(v or "").strip()
            if sk and _VALID_PERSON_ID_RE.match(sv):
                sym_defs[sk] = sv
        pos_ovr: dict[str, str] = {}
        for k, v in (raw.get("position_overrides") or {}).items():
            sk = str(k or "").strip().upper()
            sv = str(v or "").strip()
            if sk and _VALID_PERSON_ID_RE.match(sv):
                pos_ovr[sk] = sv
        return {
            "traders": [
                {"id": "partner", "name": names["partner"]},
                {"id": "me", "name": names["me"]},
            ],
            "default_trader": def_trader,
            "default_view_trader": def_view,
            "coop_start_date": start_str,
            "pre_start_trader": pre_trader,
            "symbol_defaults": sym_defs,
            "position_overrides": pos_ovr,
        }

    def _db_backups_dir(self) -> Path | None:
        try:
            rows = self.conn.execute("PRAGMA database_list").fetchall()
            for r in rows:
                if str(r["name"] or "") == "main":
                    fpath = str(r["file"] or "").strip()
                    if fpath and fpath != ":memory:":
                        return Path(fpath).resolve().parent / "backups"
        except Exception:
            logger.warning("解析数据库备份目录失败", exc_info=True)
            return None
        return None

    def _now_utc_z(self) -> str:
        return normalize_utc_iso(self.clock.now_utc())

    def _active_owner_ids(self) -> set[str]:
        rows = self.conn.execute("SELECT id FROM bookkeeping_people WHERE active = 1").fetchall()
        return {str(r["id"]) for r in rows}

    def _all_owner_ids(self) -> set[str]:
        rows = self.conn.execute("SELECT id FROM bookkeeping_people").fetchall()
        return {str(r["id"]) for r in rows}

    def _in_outer_transaction(self) -> bool:
        raw_conn = getattr(self.conn, "_conn", self.conn)
        return bool(getattr(raw_conn, "in_transaction", False))

    def ensure_ledger_v11_migrated(self) -> None:
        """幂等执行 ADR-0024 (v11) 账本迁移、基线备份与旧结算只读冻结。"""
        if getattr(self, "_v11_migrated_cache", False):
            return
        if self.get_meta("ledger.v11_migrated", "") == "1":
            self._ensure_settlement_freeze_triggers()
            if not self._in_outer_transaction():
                self._v11_migrated_cache = True
            return

        bdir = self._db_backups_dir()
        if bdir is not None:
            bpath = bdir / "ledger_baseline_v11.json"
            if not bpath.exists():
                bdir.mkdir(parents=True, exist_ok=True)
                snap = {
                    "created_at": self._now_utc_z(),
                    "bookkeeping_people": [dict(r) for r in self.conn.execute("SELECT * FROM bookkeeping_people").fetchall()],
                    "bookkeeping_entries": [dict(r) for r in self.conn.execute("SELECT * FROM bookkeeping_entries").fetchall()],
                    "trader_settlements": [dict(r) for r in self.conn.execute("SELECT * FROM trader_settlements").fetchall()],
                    "exec_trader_assignments": [dict(r) for r in self.conn.execute("SELECT * FROM exec_trader_assignments").fetchall()],
                    "trader_config": self.get_meta("trader.config", ""),
                    "default_person": self.get_meta("trades.default_person", ""),
                }
                bpath.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")

        now = self._now_utc_z()
        cfg = self.get_trader_config()
        name_map = {str(t["id"]): str(t["name"]) for t in cfg.get("traders") or [] if isinstance(t, dict)}

        with transaction(self.conn):
            if self.get_meta("ledger.v11_migrated", "") == "1":
                return

            n_people = int(self.conn.execute("SELECT COUNT(*) FROM bookkeeping_people").fetchone()[0] or 0)
            if n_people == 0 and self.get_meta("bookkeeping.people_seeded", "") != "1":
                self.conn.executemany(
                    "INSERT INTO bookkeeping_people(id, name, role, active, is_default, row_version, sort_order, created_at, updated_at) "
                    "VALUES (?, ?, ?, 1, 0, 1, ?, ?, ?)",
                    [
                        ("me", name_map.get("me") or "我", "本人", 10, now, now),
                        ("partner", name_map.get("partner") or "合作", "合作方", 20, now, now),
                    ],
                )
                self.conn.execute(
                    "INSERT INTO engine_meta(key, value) VALUES ('bookkeeping.people_seeded', '1') "
                    "ON CONFLICT(key) DO UPDATE SET value = '1'"
                )

            all_people = self.conn.execute(
                "SELECT id, active, is_default FROM bookkeeping_people ORDER BY sort_order ASC, created_at ASC, id ASC"
            ).fetchall()
            active_ids = [str(r["id"]) for r in all_people if int(r["active"] or 0) == 1]
            all_ids = [str(r["id"]) for r in all_people]

            trades_def = str(self.get_meta("trades.default_person", "") or "").strip()
            cfg_def = str(cfg.get("default_trader") or "partner").strip()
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
                default_owner = all_ids[0] if all_ids else "partner"

            self.conn.execute("UPDATE bookkeeping_people SET is_default = 0")
            self.conn.execute("UPDATE bookkeeping_people SET is_default = 1 WHERE id = ?", (default_owner,))
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (default_owner,),
            )

            n_hist = int(self.conn.execute("SELECT COUNT(*) FROM owner_default_history").fetchone()[0] or 0)
            if n_hist == 0:
                pre_start_owner = str(cfg.get("pre_start_trader") or "me").strip()
                if pre_start_owner not in all_ids:
                    pre_start_owner = default_owner
                coop_date = str(cfg.get("coop_start_date") or "2026-11-27").strip()[:10]
                coop_utc = normalize_utc_iso(coop_date) or "2026-11-27T05:00:00Z"
                self.conn.execute(
                    "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                    "VALUES ('1900-01-01T00:00:00Z', 'default', '', ?, ?)",
                    (pre_start_owner, now),
                )
                coop_owner = cfg_def if cfg_def in all_ids else default_owner
                self.conn.execute(
                    "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                    "VALUES (?, 'default', '', ?, ?)",
                    (coop_utc, coop_owner, now),
                )
                if trades_def and trades_def in all_ids and trades_def != coop_owner:
                    self.conn.execute(
                        "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                        "VALUES (?, 'default', '', ?, ?)",
                        (max(now, coop_utc), trades_def, now),
                    )
                for sym, sym_owner in (cfg.get("symbol_defaults") or {}).items():
                    sk = str(sym or "").strip().upper()
                    so = str(sym_owner or "").strip()
                    if sk and so in all_ids:
                        self.conn.execute(
                            "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                            "VALUES ('1900-01-01T00:00:00Z', 'symbol_default', ?, ?, ?)",
                            (sk, so, now),
                        )

            old_exec_rows = self.conn.execute("SELECT exec_id, trader_id, updated_at FROM exec_trader_assignments").fetchall()
            for r in old_exec_rows:
                eid = str(r["exec_id"] or "").strip()
                tid = str(r["trader_id"] or "").strip()
                if eid and _VALID_PERSON_ID_RE.match(tid):
                    self.conn.execute(
                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                        "VALUES ('exec', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                        (eid, tid, str(r["updated_at"] or now)),
                    )

            batch_id = f"v11_{uuid.uuid4().hex[:8]}"
            empty_rows = self.conn.execute(
                "SELECT id, person_id, row_version FROM bookkeeping_entries WHERE TRIM(COALESCE(person_id, '')) = ''"
            ).fetchall()
            for r in empty_rows:
                rid = int(r["id"])
                rv = int(r["row_version"] or 1) + 1
                self.conn.execute(
                    "UPDATE bookkeeping_entries SET person_id = ?, row_version = ?, updated_at = ? WHERE id = ?",
                    (default_owner, rv, now, rid),
                )
                self.conn.execute(
                    "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                    "VALUES (?, ?, 'bookkeeping_entries', ?, ?, ?, ?, ?)",
                    (batch_id, now, str(rid), str(r["person_id"] or ""), default_owner, rv, '{"reason":"empty_person_id_backfill"}'),
                )

            old_settles = self.conn.execute(
                "SELECT id, trader_id, settle_date, amount_usd, note, created_at FROM trader_settlements ORDER BY id ASC"
            ).fetchall()
            for r in old_settles:
                sid = int(r["id"])
                exists = self.conn.execute(
                    "SELECT id FROM bookkeeping_entries WHERE legacy_settlement_id = ?", (sid,)
                ).fetchone()
                if exists is not None:
                    continue
                tid = str(r["trader_id"] or "").strip()
                if not tid or tid not in all_ids:
                    self.conn.execute(
                        "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                        "VALUES (?, ?, 'trader_settlements', ?, ?, ?, 1, ?)",
                        (batch_id, now, str(sid), tid, default_owner, '{"reason":"missing_or_unknown_trader"}'),
                    )
                    tid = default_owner
                sdate = str(r["settle_date"] or "").strip()[:10] or self.clock.today_et().isoformat()
                amt = float(r["amount_usd"] or 0.0)
                note = str(r["note"] or "").strip()[:120]
                created_at = str(r["created_at"] or now)
                clash = self.conn.execute(
                    "SELECT id FROM bookkeeping_entries "
                    "WHERE kind = 'payout' AND person_id = ? AND ABS(amount_usd - ?) < 0.01 "
                    "AND ABS(julianday(entry_date) - julianday(?)) <= 1",
                    (tid, amt, sdate),
                ).fetchone()
                needs_review = 1 if clash is not None else 0
                if needs_review and "疑似与人工录入重复" not in note:
                    note = (f"{note} [疑似与人工录入重复]" if note else "[疑似与人工录入重复]")[:120]
                self.conn.execute(
                    "INSERT INTO bookkeeping_entries("
                    "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, "
                    "note, created_at, updated_at, legacy_settlement_id, needs_review, row_version"
                    ") VALUES (?, 'payout', '利润分配', ?, '', 'USD', 1.0, ?, ?, ?, ?, ?, ?, ?, 1)",
                    (sdate, tid, abs(amt), amt, note, created_at, now, sid, needs_review),
                )
                if needs_review:
                    self.conn.execute(
                        "INSERT INTO owner_migration_log(batch_id, migrated_at, table_name, record_key, prev_owner_id, next_owner_id, post_row_version, snapshot_json) "
                        "VALUES (?, ?, 'trader_settlements', ?, ?, ?, 1, ?)",
                        (batch_id, now, str(sid), tid, tid, '{"reason":"suspected_duplicate_payout_flagged"}'),
                    )

            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.settlements_frozen', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
            self._ensure_settlement_freeze_triggers_in_tx()
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.v11_migrated', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
        if not self._in_outer_transaction():
            self._v11_migrated_cache = True
        self._bump_ledger_rev()

    def _ensure_settlement_freeze_triggers_in_tx(self) -> None:
        # 逐条执行 DDL，绝不在嵌套 transaction() 内调 executescript（会隐式 COMMIT 销毁 SAVEPOINT！）
        msg = "trader_settlements is frozen after v11 migration; write bookkeeping_entries(kind=payout)"
        for suffix, event in (("ins", "INSERT"), ("upd", "UPDATE"), ("del", "DELETE")):
            self.conn.execute(
                f"CREATE TRIGGER IF NOT EXISTS trader_settlements_freeze_{suffix} "
                f"BEFORE {event} ON trader_settlements "
                "WHEN EXISTS (SELECT 1 FROM engine_meta WHERE key = 'ledger.settlements_frozen' AND value = '1') "
                f"BEGIN SELECT RAISE(ABORT, '{msg}'); END"
            )

    def _ensure_settlement_freeze_triggers(self) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.settlements_frozen', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
            self._ensure_settlement_freeze_triggers_in_tx()

    def save_trader_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.ensure_ledger_v11_migrated()
        now = self._now_utc_z()
        with transaction(self.conn):
            cur = self.get_trader_config()
            raw_all = self._all_owner_ids()
            all_ids = raw_all if raw_all else {"partner", "me"}
            active_ids = self._active_owner_ids() if raw_all else {"partner", "me"}
            names = {t["id"]: t["name"] for t in cur["traders"]}
            renamed_ids: set[str] = set()
            if isinstance(patch.get("traders"), list):
                for item in patch["traders"]:
                    if isinstance(item, dict) and item.get("id") in names:
                        nm = str(item.get("name") or "").strip()[:16]
                        if nm and nm != names[item["id"]]:
                            names[item["id"]] = nm
                            renamed_ids.add(str(item["id"]))
            if "partner_name" in patch and str(patch.get("partner_name") or "").strip():
                nm_p = str(patch["partner_name"]).strip()[:16]
                if nm_p != names["partner"]:
                    names["partner"] = nm_p
                    renamed_ids.add("partner")
            if "me_name" in patch and str(patch.get("me_name") or "").strip():
                nm_m = str(patch["me_name"]).strip()[:16]
                if nm_m != names["me"]:
                    names["me"] = nm_m
                    renamed_ids.add("me")
            if "default_trader" in patch:
                dt = str(patch.get("default_trader") or "").strip()
                if dt:
                    if dt not in active_ids:
                        raise ValueError(f"默认归属不存在或已停用：{dt}")
                    cur["default_trader"] = dt
                    self.set_default_trade_person(dt)
            if patch.get("default_view_trader") in (all_ids | {"all"}):
                cur["default_view_trader"] = patch["default_view_trader"]
            if "pre_start_trader" in patch:
                pre_t = str(patch.get("pre_start_trader") or "").strip()
                if pre_t:
                    if pre_t not in all_ids:
                        raise ValueError(f"无效的合作前归属标识：{pre_t}")
                    cur["pre_start_trader"] = pre_t
                    upd_pre = self.conn.execute(
                        "UPDATE owner_default_history SET owner_id = ?, updated_at = ? "
                        "WHERE rule_kind = 'default' AND rule_key = '' AND effective_from_ts = '1900-01-01T00:00:00Z'",
                        (pre_t, now),
                    )
                    if not upd_pre.rowcount:
                        self.record_owner_rule_history("default", pre_t, effective_from_ts="1900-01-01T00:00:00Z")
            if "coop_start_date" in patch:
                sd = str(patch.get("coop_start_date") or "").strip()
                if not _ISO_DATE_RE.match(sd):
                    raise ValueError(f"非法的合作起始日：{sd}")
                try:
                    datetime.strptime(sd, "%Y-%m-%d")
                except ValueError as exc:
                    raise ValueError(f"非法的合作起始日：{sd}") from exc
                old_coop_utc = normalize_utc_iso(cur.get("coop_start_date") or "2026-11-27")
                new_coop_utc = normalize_utc_iso(sd)
                cur["coop_start_date"] = sd
                if new_coop_utc and new_coop_utc != old_coop_utc:
                    earliest = self.conn.execute(
                        "SELECT id, effective_from_ts FROM owner_default_history "
                        "WHERE rule_kind = 'default' AND rule_key = '' AND effective_from_ts > '1900-01-01T00:00:00Z' "
                        "ORDER BY effective_from_ts ASC, id ASC LIMIT 1"
                    ).fetchone()
                    if earliest is None:
                        self.conn.execute(
                            "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                            "VALUES (?, 'default', '', ?, ?)",
                            (new_coop_utc, str(cur.get("default_trader") or "partner"), now),
                        )
                    elif new_coop_utc < str(earliest["effective_from_ts"]):
                        self.conn.execute(
                            "UPDATE owner_default_history SET effective_from_ts = ?, updated_at = ? WHERE id = ?",
                            (new_coop_utc, now, int(earliest["id"])),
                        )
            if isinstance(patch.get("symbol_defaults"), dict):
                prev_syms = dict(cur.get("symbol_defaults") or {})
                cleaned: dict[str, str] = {}
                for k, v in patch["symbol_defaults"].items():
                    sk = str(k or "").strip().upper()
                    sv = str(v or "").strip()
                    if not sk or not sv:
                        continue
                    if sv not in active_ids:
                        raise ValueError(f"无效或已停用的归属标识：{sv}")
                    cleaned[sk] = sv
                    self.record_owner_rule_history("symbol_default", sv, symbol=sk, effective_from_ts=now)
                for removed_sym in set(prev_syms.keys()) - set(cleaned.keys()):
                    self.record_owner_rule_history("symbol_default", "", symbol=removed_sym, effective_from_ts=now)
                cur["symbol_defaults"] = cleaned
            if "symbol_default" in patch and isinstance(patch["symbol_default"], dict):
                sym = str(patch["symbol_default"].get("symbol") or "").strip().upper()
                tid = str(patch["symbol_default"].get("trader_id") or "").strip()
                if sym:
                    if tid in {"", "auto", "default"}:
                        cur["symbol_defaults"].pop(sym, None)
                        self.record_owner_rule_history("symbol_default", "", symbol=sym, effective_from_ts=now)
                    elif tid in active_ids:
                        cur["symbol_defaults"][sym] = tid
                        self.record_owner_rule_history("symbol_default", tid, symbol=sym, effective_from_ts=now)
                    else:
                        raise ValueError(f"无效或已停用的归属标识：{tid}")
            if isinstance(patch.get("position_overrides"), dict):
                cleaned_pos: dict[str, str] = {}
                for k, v in patch["position_overrides"].items():
                    sk = str(k or "").strip()
                    if sk and str(v) in all_ids:
                        cleaned_pos[sk] = str(v)
                cur["position_overrides"] = cleaned_pos
            if "position_override" in patch and isinstance(patch["position_override"], dict):
                sym = str(patch["position_override"].get("symbol") or "").strip()
                tid = str(patch["position_override"].get("trader_id") or "").strip()
                if sym:
                    cur.setdefault("position_overrides", {})
                    for old_k in [k for k in list(cur["position_overrides"].keys()) if str(k).upper() == sym.upper() and k != sym]:
                        cur["position_overrides"].pop(old_k, None)
                    if tid in all_ids:
                        cur["position_overrides"][sym] = tid
                    else:
                        cur["position_overrides"].pop(sym, None)
            for pid in sorted(renamed_ids):
                nm = names[pid]
                dup = self.conn.execute(
                    "SELECT id FROM bookkeeping_people WHERE LOWER(TRIM(name)) = LOWER(?) AND id != ?",
                    (nm, pid),
                ).fetchone()
                if dup is not None:
                    raise ValueError(f"已存在同名归属：{nm}")
                self.conn.execute(
                    "UPDATE bookkeeping_people SET name = ?, row_version = row_version + 1, updated_at = ? "
                    "WHERE id = ? AND name != ?",
                    (nm, now, pid, nm),
                )
            cur["traders"] = [
                {"id": "partner", "name": names["partner"]},
                {"id": "me", "name": names["me"]},
            ]
            self.set_meta("trader.config", dumps(cur))
            self._bump_ledger_rev()
        return cur

    def list_ledger_owner_assignments(self, target_kind: str | None = None) -> dict[Any, str]:
        self.ensure_ledger_v11_migrated()
        if target_kind:
            rows = self.conn.execute(
                "SELECT target_id, owner_id FROM ledger_owner_assignments WHERE target_kind = ?",
                (str(target_kind),),
            ).fetchall()
            return {
                str(r["target_id"]): str(r["owner_id"])
                for r in rows
                if _VALID_PERSON_ID_RE.match(str(r["owner_id"] or ""))
            }
        rows = self.conn.execute(
            "SELECT target_kind, target_id, owner_id FROM ledger_owner_assignments"
        ).fetchall()
        return {
            (str(r["target_kind"]), str(r["target_id"])): str(r["owner_id"])
            for r in rows
            if _VALID_PERSON_ID_RE.match(str(r["owner_id"] or ""))
        }

    def assign_ledger_owners(self, targets: list[tuple[str, str]] | list[dict[str, Any]], owner_id: str) -> int:
        self.ensure_ledger_v11_migrated()
        oid = str(owner_id or "").strip()
        is_reset = oid in {"", "auto", "default"}
        if not is_reset and not _VALID_PERSON_ID_RE.match(oid):
            raise ValueError(f"无效或已停用的归属标识：{oid}")
        cleaned: list[tuple[str, str]] = []
        valid_kinds = {"exec", "close_leg", "div", "bf", "int"}
        for item in targets or []:
            if isinstance(item, dict):
                tk = str(item.get("kind") or "").strip()
                tid = str(item.get("id") or "").strip()
            else:
                tk, tid = str(item[0] or "").strip(), str(item[1] or "").strip()
            if tk not in valid_kinds or not tid:
                raise ValueError(f"非法的归属指派目标：{tk}:{tid}")
            cleaned.append((tk, tid))
        if not cleaned:
            return 0
        now = self._now_utc_z()
        changed = 0
        with transaction(self.conn):
            if not is_reset and oid not in self._active_owner_ids():
                raise ValueError(f"无效或已停用的归属标识：{oid}")
            if not is_reset:
                split_cands = [(tk, tid) for tk, tid in cleaned if tk in {"div", "bf"}]
                if split_cands:
                    from ibkr_engine.trader_reports import find_split_shared_targets

                    if find_split_shared_targets(self, split_cands):
                        raise ValueError("跨多归属按持仓拆分的分红或借券费不支持单腿改属")
            for tk, tid in cleaned:
                if is_reset:
                    cur = self.conn.execute(
                        "DELETE FROM ledger_owner_assignments WHERE target_kind = ? AND target_id = ?",
                        (tk, tid),
                    )
                    if tk == "exec":
                        self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (tid,))
                    changed += int(cur.rowcount or 0)
                else:
                    self.conn.execute(
                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) "
                        "VALUES (?, ?, ?, ?, 1) "
                        "ON CONFLICT(target_kind, target_id) DO UPDATE SET "
                        "owner_id = excluded.owner_id, updated_at = excluded.updated_at, "
                        "row_version = ledger_owner_assignments.row_version + 1",
                        (tk, tid, oid, now),
                    )
                    if tk == "exec":
                        self.conn.execute(
                            "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                            "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                            (tid, oid, now),
                        )
                    changed += 1
        self._bump_ledger_rev()
        return changed

    def list_exec_trader_assignments(self) -> dict[str, str]:
        res = self.list_ledger_owner_assignments("exec")
        return {str(k): str(v) for k, v in res.items()}

    def assign_exec_traders(self, exec_ids: list[str], trader_id: str | None) -> int:
        cleaned = [("exec", str(x or "").strip()) for x in (exec_ids or []) if str(x or "").strip()]
        if not cleaned:
            return 0
        tid = str(trader_id or "").strip()
        if tid in {"", "auto", "default"}:
            return self.assign_ledger_owners(cleaned, "")
        return self.assign_ledger_owners(cleaned, tid)

    def get_owner_default_history(self) -> list[dict[str, Any]]:
        self.ensure_ledger_v11_migrated()
        rows = self.conn.execute(
            "SELECT id, effective_from_ts, rule_kind, rule_key, owner_id, updated_at "
            "FROM owner_default_history ORDER BY effective_from_ts ASC, id ASC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]), "effective_from_ts": str(r["effective_from_ts"]),
                "scope": str(r["rule_kind"]), "rule_kind": str(r["rule_kind"]),
                "symbol": str(r["rule_key"] or ""), "rule_key": str(r["rule_key"] or ""),
                "owner_id": str(r["owner_id"] or ""), "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def record_owner_rule_history(
        self, scope: str, owner_id: str, *, symbol: str = "", effective_from_ts: str | None = None,
    ) -> None:
        self.ensure_ledger_v11_migrated()
        now = self._now_utc_z()
        eff = normalize_utc_iso(effective_from_ts) if effective_from_ts else now
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) VALUES (?, ?, ?, ?, ?)",
                (eff, str(scope), str(symbol or "").strip().upper(), str(owner_id or "").strip(), now),
            )
        self._bump_ledger_rev()

    def get_default_trade_person(self) -> str:
        self.ensure_ledger_v11_migrated()
        row = self.conn.execute("SELECT id FROM bookkeeping_people WHERE is_default = 1 AND active = 1 ORDER BY id ASC LIMIT 1").fetchone()
        if row is not None and _VALID_PERSON_ID_RE.match(str(row["id"] or "")):
            return str(row["id"])
        raw = str(self.get_meta("trades.default_person", "") or "").strip()
        if _VALID_PERSON_ID_RE.match(raw):
            return raw
        return str(self.get_trader_config().get("default_trader") or "me")

    def set_default_trade_person(self, person_id: str, *, effective_from_ts: str | None = None) -> str:
        self.ensure_ledger_v11_migrated()
        pid = str(person_id or "").strip()
        if not _VALID_PERSON_ID_RE.match(pid):
            raise ValueError(f"无效的默认归属标识：{pid}")
        row = self.conn.execute("SELECT active FROM bookkeeping_people WHERE id = ?", (pid,)).fetchone()
        if row is None or int(row["active"] or 0) != 1:
            raise ValueError(f"默认归属不存在或已停用：{pid}")
        now = self._now_utc_z()
        eff = normalize_utc_iso(effective_from_ts) if effective_from_ts else now
        with transaction(self.conn):
            self.conn.execute("UPDATE bookkeeping_people SET is_default = 0")
            self.conn.execute("UPDATE bookkeeping_people SET is_default = 1, updated_at = ? WHERE id = ?", (now, pid))
            self.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) VALUES (?, 'default', '', ?, ?)",
                (eff, pid, now),
            )
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (pid,),
            )
        self._bump_ledger_rev()
        return pid

    def list_trader_settlements(self) -> list[dict[str, Any]]:
        self.ensure_ledger_v11_migrated()
        rows = self.conn.execute(
            "SELECT id, legacy_settlement_id, person_id, entry_date, amount_usd, note, created_at, needs_review "
            "FROM bookkeeping_entries WHERE kind = 'payout' ORDER BY entry_date DESC, id DESC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]), "entry_id": int(r["id"]),
                "legacy_settlement_id": int(r["legacy_settlement_id"]) if r["legacy_settlement_id"] is not None else None,
                "trader_id": str(r["person_id"]), "settle_date": str(r["entry_date"]),
                "amount_usd": float(r["amount_usd"]), "note": str(r["note"] or ""),
                "needs_review": bool(int(r["needs_review"] or 0)), "created_at": str(r["created_at"] or ""),
            }
            for r in rows
        ]

    def add_trader_settlement(self, trader_id: str, settle_date: str, amount_usd: float, note: str = "") -> dict[str, Any]:
        self.ensure_ledger_v11_migrated()
        tid = str(trader_id or "").strip()
        if tid not in self._active_owner_ids():
            raise ValueError("归属标识无效或已停用")
        sdate = str(settle_date or "").strip()[:10]
        if len(sdate) != 10:
            sdate = self.clock.today_et().isoformat()
        amt = float(amount_usd)
        if abs(amt) < 1e-9:
            raise ValueError("分润金额不能为 0")
        now = self._now_utc_z()
        clean_note = str(note or "").strip()[:120]
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT INTO bookkeeping_entries("
                "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, "
                "note, created_at, updated_at, row_version"
                ") VALUES (?, 'payout', '利润分配', ?, '', 'USD', 1.0, ?, ?, ?, ?, ?, 1)",
                (sdate, tid, abs(amt), amt, clean_note, now, now),
            )
            rid = int(cur.lastrowid or 0)
        self._bump_ledger_rev()
        return {"id": rid, "entry_id": rid, "trader_id": tid, "settle_date": sdate, "amount_usd": amt, "note": clean_note, "created_at": now}

    def delete_trader_settlement(self, settlement_id: int | str) -> bool:
        self.ensure_ledger_v11_migrated()
        raw_id = str(settlement_id or "").strip()
        if raw_id.startswith("legacy:"):
            sid = int(raw_id.split(":", 1)[1])
            with transaction(self.conn):
                cur = self.conn.execute(
                    "DELETE FROM bookkeeping_entries WHERE legacy_settlement_id = ? AND kind = 'payout'",
                    (sid,),
                )
        else:
            if raw_id.startswith("entry:"):
                sid = int(raw_id.split(":", 1)[1])
                legacy_fb = False
            else:
                sid = int(raw_id)
                legacy_fb = True
            with transaction(self.conn):
                cur = self.conn.execute(
                    "DELETE FROM bookkeeping_entries WHERE id = ? AND kind = 'payout'",
                    (sid,),
                )
                if not cur.rowcount and legacy_fb:
                    cur = self.conn.execute(
                        "DELETE FROM bookkeeping_entries WHERE legacy_settlement_id = ? AND kind = 'payout'",
                        (sid,),
                    )
        if cur.rowcount:
            self._bump_ledger_rev()
            return True
        return False
