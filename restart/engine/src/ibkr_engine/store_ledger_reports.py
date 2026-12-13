"""EngineStore 账本缓存版本、净值/Flex 合并、操作报告、手动配对、双人分账与 AI 持久化 Mixin。"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.db import dumps, loads, transaction
from ibkr_engine.fill_notices import (
    correction_seq,
    exec_family,
    exec_time_iso,
    notice_is_fresh,
)
from ibkr_engine.models import ObservedExecution


_VALID_PERSON_ID_RE = re.compile(r"^(?:me|partner|p_[a-z0-9]{4,16})$")
_UTC_FMT = "%Y-%m-%dT%H:%M:%SZ"


def normalize_utc_iso(ts_or_date: str | datetime | None) -> str:
    """将日期或时间戳统一规范为 `YYYY-MM-DDTHH:MM:SSZ`，避免 `+00:00` 与 `Z` 字典序错乱。"""
    if isinstance(ts_or_date, datetime):
        dt = ts_or_date if ts_or_date.tzinfo else ts_or_date.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime(_UTC_FMT)
    raw = str(ts_or_date or "").strip()
    if not raw:
        return ""
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        y, m, d = int(raw[:4]), int(raw[5:7]), int(raw[8:10])
        return datetime(y, m, d, 0, 0, 0, tzinfo=ET).astimezone(timezone.utc).strftime(_UTC_FMT)
    if len(raw) == 8 and raw.isdigit():
        y, m, d = int(raw[:4]), int(raw[4:6]), int(raw[6:8])
        return datetime(y, m, d, 0, 0, 0, tzinfo=ET).astimezone(timezone.utc).strftime(_UTC_FMT)
    norm = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ET)
    return dt.astimezone(timezone.utc).strftime(_UTC_FMT)


class EngineLedgerReportsMixin:
    def executions_stamp(self) -> tuple[int, int, int]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._exec_checked_tc:
            return self._exec_stamp_cache
        row = self.conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(MAX(rowid), 0) AS m FROM observed_executions"
        ).fetchone()
        stamp = (self._exec_method_rev, int(row["n"] or 0), int(row["m"] or 0))
        self._exec_checked_tc = tc
        self._exec_stamp_cache = stamp
        return stamp

    def cached_observed_executions(self) -> tuple[dict[str, Any], ...]:
        stamp = self.executions_stamp()
        cached = self._exec_dicts_cache
        if cached is not None and cached[0] == stamp:
            return cached[1]
        rows = tuple(dict(r) for r in self.list_observed_executions())
        self._exec_dicts_cache = (stamp, rows)
        return rows

    def manual_pairings_stamp(self) -> tuple[int, int, int]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._pair_checked_tc:
            return self._pair_stamp_cache
        row = self.conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m FROM manual_lot_pairings"
        ).fetchone()
        stamp = (self._pair_method_rev, int(row["n"] or 0), int(row["m"] or 0))
        self._pair_checked_tc = tc
        self._pair_stamp_cache = stamp
        return stamp

    def nav_stamp(self) -> tuple[int, int, str, float]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._nav_checked_tc:
            return self._nav_stamp_cache
        row = self.conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(MAX(day_et), '') AS d FROM daily_nav"
        ).fetchone()
        last_nav = 0.0
        if row and row["d"]:
            last = self.conn.execute("SELECT nav FROM daily_nav WHERE day_et = ?", (row["d"],)).fetchone()
            if last is not None:
                last_nav = round(float(last["nav"] or 0.0), 2)
        stamp = (self._nav_method_rev, int(row["n"] or 0), str(row["d"] or ""), last_nav)
        self._nav_checked_tc = tc
        self._nav_stamp_cache = stamp
        return stamp

    def _bump_ledger_rev(self) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.seq', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = CAST(COALESCE(NULLIF(value, ''), '0') AS INTEGER) + 1"
            )
        self._trader_method_rev += 1
        self._trader_checked_tc = -1

    def trader_report_stamp(self) -> tuple[int, ...]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._trader_checked_tc:
            return self._trader_stamp_cache
        seq_row = self.conn.execute("SELECT value FROM engine_meta WHERE key = 'ledger.seq'").fetchone()
        seq = int(seq_row["value"] or 0) if seq_row and str(seq_row["value"] or "").isdigit() else 0
        counts = self.conn.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM ledger_owner_assignments) AS a, "
            "(SELECT COUNT(*) FROM bookkeeping_entries) AS b, "
            "(SELECT COUNT(*) FROM bookkeeping_people) AS p, "
            "(SELECT COUNT(*) FROM owner_default_history) AS h, "
            "(SELECT COUNT(*) FROM flex_borrow_fees) AS f, "
            "(SELECT COUNT(*) FROM flex_dividends) AS d, "
            "(SELECT COUNT(*) FROM flex_interest_vouchers) AS iv, "
            "(SELECT COUNT(*) FROM exec_trader_assignments) AS ea, "
            "(SELECT COUNT(*) FROM trader_settlements) AS ts"
        ).fetchone()
        stamp = (
            self._trader_method_rev,
            seq,
            int(counts["a"] or 0),
            int(counts["b"] or 0),
            int(counts["p"] or 0),
            int(counts["h"] or 0),
            int(counts["f"] or 0),
            int(counts["d"] or 0),
            int(counts["iv"] or 0),
            int(counts["ea"] or 0),
            int(counts["ts"] or 0),
        )
        self._trader_checked_tc = tc
        self._trader_stamp_cache = stamp
        return stamp

    def upsert_daily_nav(self, day_et: str, nav: float, daily_pnl: float = 0.0) -> None:
        if nav <= 0:
            return
        key = (day_et, round(float(nav), 4), round(float(daily_pnl), 4))
        if self._last_live_nav == key:
            return
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO daily_nav(day_et, nav, daily_pnl, recorded_at, source) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(day_et) DO UPDATE SET nav = excluded.nav, daily_pnl = excluded.daily_pnl, "
                "recorded_at = excluded.recorded_at, source = 'live'",
                (day_et, float(nav), float(daily_pnl), self._now(), "live"),
            )
        self._last_live_nav = key
        self._nav_method_rev += 1

    def merge_flex_nav(
        self,
        nav_rows: list[tuple[str, float]],
        flows: list[tuple[str, float]] | None = None,
    ) -> int:
        """写入 Flex 历史净值：已有 live 行不覆盖净值；出入金可更新。"""
        inserted = 0
        flow_map = {d: float(a) for d, a in (flows or [])}
        now = self._now()
        with transaction(self.conn):
            for day_et, nav in nav_rows:
                if nav <= 0:
                    continue
                dep = flow_map.get(day_et, 0.0)
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO daily_nav(day_et, nav, daily_pnl, recorded_at, source, deposits) "
                    "VALUES (?, ?, 0, ?, 'flex', ?)",
                    (day_et, float(nav), now, dep),
                )
                inserted += int(cur.rowcount or 0)
                if dep:
                    self.conn.execute(
                        "UPDATE daily_nav SET deposits = ? WHERE day_et = ?",
                        (dep, day_et),
                    )
            for day_et, amount in flow_map.items():
                self.conn.execute(
                    "INSERT INTO daily_cash_flow(day_et, amount, source) VALUES (?, ?, 'flex') "
                    "ON CONFLICT(day_et) DO UPDATE SET amount = excluded.amount, source = 'flex'",
                    (day_et, float(amount)),
                )
        self._last_live_nav = None
        self._nav_method_rev += 1
        return inserted

    def list_daily_nav(self) -> list[tuple[str, float, float]]:
        rows = self.conn.execute(
            "SELECT day_et, nav, daily_pnl FROM daily_nav ORDER BY day_et"
        ).fetchall()
        return [(r["day_et"], float(r["nav"]), float(r["daily_pnl"])) for r in rows]

    def list_daily_flows(self) -> list[tuple[str, float]]:
        rows = self.conn.execute(
            "SELECT day_et, amount FROM daily_cash_flow ORDER BY day_et"
        ).fetchall()
        if rows:
            return [(r["day_et"], float(r["amount"])) for r in rows]
        fallback = self.conn.execute(
            "SELECT day_et, deposits FROM daily_nav WHERE deposits != 0 ORDER BY day_et"
        ).fetchall()
        return [(r["day_et"], float(r["deposits"])) for r in fallback]

    def save_daily_report(self, day_et: str, markdown: str) -> bool:
        now = self._now()
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO daily_reports(day_et, markdown, created_at) VALUES (?, ?, ?)",
                (day_et, markdown, now),
            )
            if cur.rowcount == 1:
                return True
            if "- 净值：0.00\n" not in markdown:
                existing = self.conn.execute(
                    "SELECT markdown FROM daily_reports WHERE day_et = ?",
                    (day_et,),
                ).fetchone()
                if existing and (
                    "- 净值：0.00\n" in existing["markdown"]
                    or "保证金缓冲：None" in existing["markdown"]
                ):
                    self.conn.execute(
                        "UPDATE daily_reports SET markdown = ?, created_at = ? WHERE day_et = ?",
                        (markdown, now, day_et),
                    )
                    return True
            return False

    def get_daily_report(self, day_et: str) -> str:
        row = self.conn.execute(
            "SELECT markdown FROM daily_reports WHERE day_et = ?", (day_et,)
        ).fetchone()
        return row["markdown"] if row else ""

    def list_daily_reports(self) -> list[dict[str, str]]:
        rows = self.conn.execute(
            "SELECT day_et, created_at FROM daily_reports ORDER BY day_et DESC"
        ).fetchall()
        return [{"day_et": r["day_et"], "created_at": r["created_at"]} for r in rows]

    def list_op_reports(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT r.id, r.name, r.created_at, r.updated_at, COUNT(f.exec_id) AS fill_count "
            "FROM op_reports r LEFT JOIN op_report_fills f ON f.report_id = r.id "
            "GROUP BY r.id ORDER BY r.updated_at DESC, r.id DESC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "name": str(r["name"]),
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
                "fill_count": int(r["fill_count"] or 0),
            }
            for r in rows
        ]

    def get_op_report(self, report_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT id, name, created_at, updated_at FROM op_reports WHERE id = ?",
            (int(report_id),),
        ).fetchone()
        if row is None:
            return None
        fills = self.conn.execute(
            "SELECT exec_id FROM op_report_fills WHERE report_id = ? ORDER BY added_at ASC",
            (int(report_id),),
        ).fetchall()
        return {
            "id": int(row["id"]),
            "name": str(row["name"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
            "exec_ids": [str(f["exec_id"]) for f in fills],
        }

    def create_or_get_op_report(self, name: str) -> dict[str, Any]:
        clean = " ".join(str(name or "").split()).strip()
        if not clean:
            raise ValueError("报告名称不能为空")
        if len(clean) > 80:
            raise ValueError("报告名称过长（最多 80 字）")
        now = self._now()
        existing = self.conn.execute(
            "SELECT id, name, created_at, updated_at FROM op_reports WHERE name = ?",
            (clean,),
        ).fetchone()
        if existing is not None:
            return {
                "id": int(existing["id"]),
                "name": str(existing["name"]),
                "created_at": str(existing["created_at"]),
                "updated_at": str(existing["updated_at"]),
            }
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT INTO op_reports(name, created_at, updated_at) VALUES (?, ?, ?)",
                (clean, now, now),
            )
            rid = int(cur.lastrowid or 0)
        return {"id": rid, "name": clean, "created_at": now, "updated_at": now}

    def rename_op_report(self, report_id: int, new_name: str) -> dict[str, Any]:
        rid = int(report_id)
        rep = self.get_op_report(rid)
        if rep is None:
            raise ValueError("操作报告不存在")
        clean = " ".join(str(new_name or "").split()).strip()
        if not clean:
            raise ValueError("新报告名称不能为空")
        if len(clean) > 80:
            raise ValueError("报告名称过长（最多 80 字）")
        clash = self.conn.execute(
            "SELECT id FROM op_reports WHERE name = ? AND id != ?",
            (clean, rid),
        ).fetchone()
        if clash is not None:
            raise ValueError(f"已存在同名操作报告：{clean}")
        now = self._now()
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE op_reports SET name = ?, updated_at = ? WHERE id = ?",
                (clean, now, rid),
            )
        return {"id": rid, "old_name": rep["name"], "name": clean, "updated_at": now}

    def add_fills_to_op_report(self, report_id: int, exec_ids: list[str]) -> dict[str, Any]:
        rid = int(report_id)
        rep = self.get_op_report(rid)
        if rep is None:
            raise ValueError("操作报告不存在")
        now = self._now()
        added = 0
        with transaction(self.conn):
            for raw_id in exec_ids or []:
                eid = str(raw_id or "").strip()
                if not eid:
                    continue
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO op_report_fills(report_id, exec_id, added_at) VALUES (?, ?, ?)",
                    (rid, eid, now),
                )
                if cur.rowcount and cur.rowcount > 0:
                    added += 1
            self.conn.execute("UPDATE op_reports SET updated_at = ? WHERE id = ?", (now, rid))
        total = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM op_report_fills WHERE report_id = ?", (rid,)
            ).fetchone()[0]
        )
        return {"report_id": rid, "report_name": rep["name"], "added_count": added, "total_count": total}

    def remove_fill_from_op_report(self, report_id: int, exec_id: str) -> dict[str, Any]:
        rid = int(report_id)
        eid = str(exec_id or "").strip()
        res = self.remove_fills_from_op_report(rid, [eid] if eid else [])
        return {"report_id": rid, "exec_id": eid, "removed": res["removed_count"] > 0, "removed_count": res["removed_count"]}

    def remove_fills_from_op_report(self, report_id: int, exec_ids: list[str]) -> dict[str, Any]:
        rid = int(report_id)
        cleaned = [str(x or "").strip() for x in (exec_ids or []) if str(x or "").strip()]
        now = self._now()
        removed = 0
        with transaction(self.conn):
            for eid in cleaned:
                cur = self.conn.execute(
                    "DELETE FROM op_report_fills WHERE report_id = ? AND exec_id = ?",
                    (rid, eid),
                )
                removed += int(cur.rowcount or 0)
            self.conn.execute("UPDATE op_reports SET updated_at = ? WHERE id = ?", (now, rid))
        return {"report_id": rid, "removed_count": removed, "removed": removed > 0}

    def delete_op_report(self, report_id: int) -> bool:
        rid = int(report_id)
        with transaction(self.conn):
            self.conn.execute("DELETE FROM op_report_fills WHERE report_id = ?", (rid,))
            cur = self.conn.execute("DELETE FROM op_reports WHERE id = ?", (rid,))
        return bool(cur.rowcount and cur.rowcount > 0)

    def exec_report_map(self) -> dict[str, list[dict[str, Any]]]:
        rows = self.conn.execute(
            "SELECT f.exec_id, r.id, r.name FROM op_report_fills f "
            "JOIN op_reports r ON r.id = f.report_id ORDER BY r.name ASC"
        ).fetchall()
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            eid = str(r["exec_id"])
            out.setdefault(eid, []).append({"id": int(r["id"]), "name": str(r["name"])})
        return out

    def list_manual_pairings(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT account_key, contract_key, close_exec_id, open_exec_id, qty, updated_at "
            "FROM manual_lot_pairings ORDER BY id ASC"
        ).fetchall()
        return [
            {
                "account_key": str(r["account_key"]),
                "contract_key": str(r["contract_key"]),
                "close_exec_id": str(r["close_exec_id"]),
                "open_exec_id": str(r["open_exec_id"]),
                "qty": float(r["qty"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    def replace_manual_pairings_for_close(
        self,
        *,
        account_key: str,
        contract_key: str,
        close_exec_id: str,
        allocations: list[dict[str, Any]],
    ) -> None:
        cid = str(close_exec_id or "").strip()
        if not cid:
            raise ValueError("平仓成交标识不能为空")
        now = self._now()
        with transaction(self.conn):
            self.conn.execute("DELETE FROM manual_lot_pairings WHERE close_exec_id = ?", (cid,))
            for item in allocations:
                oid = str(item.get("open_exec_id") or "").strip()
                qty = float(item.get("qty") or 0.0)
                if not oid or qty <= 1e-9:
                    continue
                self.conn.execute(
                    "INSERT INTO manual_lot_pairings("
                    "account_key, contract_key, close_exec_id, open_exec_id, qty, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?)",
                    (account_key, contract_key, cid, oid, qty, now),
                )
        self._pair_method_rev += 1
        self._bump_ledger_rev()

    def reset_manual_pairings_for_close(self, close_exec_id: str) -> int:
        cid = str(close_exec_id or "").strip()
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM manual_lot_pairings WHERE close_exec_id = ?", (cid,))
        if cur.rowcount:
            self._pair_method_rev += 1
            self._bump_ledger_rev()
        return int(cur.rowcount or 0)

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
        }
        raw = loads(self.get_meta("trader.config", ""))
        if not raw:
            return default_cfg
        names = {"partner": "合作", "me": "我"}
        for item in raw.get("traders") or []:
            if isinstance(item, dict) and item.get("id") in names:
                nm = str(item.get("name") or "").strip()[:16]
                if nm:
                    names[item["id"]] = nm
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

    def ensure_ledger_v11_migrated(self) -> None:
        """幂等执行 ADR-0024 (v11) 账本迁移、基线备份与旧结算只读冻结。"""
        if getattr(self, "_v11_migrated_cache", False) and self.get_meta("ledger.v11_migrated", "") == "1":
            return
        if self.get_meta("ledger.v11_migrated", "") == "1":
            self._ensure_settlement_freeze_triggers()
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
                self._v11_migrated_cache = True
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
        self._v11_migrated_cache = True
        self._bump_ledger_rev()

    def _ensure_settlement_freeze_triggers_in_tx(self) -> None:
        # 逐条执行 DDL，绝不在嵌套 transaction() 内调 executescript（会隐式 COMMIT 销毁 SAVEPOINT！）
        for sql in (
            """
            CREATE TRIGGER IF NOT EXISTS trader_settlements_freeze_ins
            BEFORE INSERT ON trader_settlements
            WHEN EXISTS (SELECT 1 FROM engine_meta WHERE key = 'ledger.settlements_frozen' AND value = '1')
            BEGIN
                SELECT RAISE(ABORT, 'trader_settlements is frozen after v11 migration; write bookkeeping_entries(kind=payout)');
            END
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trader_settlements_freeze_upd
            BEFORE UPDATE ON trader_settlements
            WHEN EXISTS (SELECT 1 FROM engine_meta WHERE key = 'ledger.settlements_frozen' AND value = '1')
            BEGIN
                SELECT RAISE(ABORT, 'trader_settlements is frozen after v11 migration; write bookkeeping_entries(kind=payout)');
            END
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trader_settlements_freeze_del
            BEFORE DELETE ON trader_settlements
            WHEN EXISTS (SELECT 1 FROM engine_meta WHERE key = 'ledger.settlements_frozen' AND value = '1')
            BEGIN
                SELECT RAISE(ABORT, 'trader_settlements is frozen after v11 migration; write bookkeeping_entries(kind=payout)');
            END
            """,
        ):
            self.conn.execute(sql)

    def _ensure_settlement_freeze_triggers(self) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.settlements_frozen', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
            self._ensure_settlement_freeze_triggers_in_tx()

    def save_trader_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.ensure_ledger_v11_migrated()
        cur = self.get_trader_config()
        all_ids = self._all_owner_ids() | {"partner", "me"}
        active_ids = self._active_owner_ids() | {"partner", "me"}
        names = {t["id"]: t["name"] for t in cur["traders"]}
        if isinstance(patch.get("traders"), list):
            for item in patch["traders"]:
                if isinstance(item, dict) and item.get("id") in names:
                    nm = str(item.get("name") or "").strip()[:16]
                    if nm:
                        names[item["id"]] = nm
        if "partner_name" in patch and str(patch.get("partner_name") or "").strip():
            names["partner"] = str(patch["partner_name"]).strip()[:16]
        if "me_name" in patch and str(patch.get("me_name") or "").strip():
            names["me"] = str(patch["me_name"]).strip()[:16]
        now = self._now_utc_z()
        with transaction(self.conn):
            if patch.get("default_trader") in active_ids:
                cur["default_trader"] = patch["default_trader"]
                self.set_default_trade_person(str(patch["default_trader"]))
            if patch.get("default_view_trader") in (all_ids | {"all"}):
                cur["default_view_trader"] = patch["default_view_trader"]
            if patch.get("pre_start_trader") in all_ids:
                cur["pre_start_trader"] = patch["pre_start_trader"]
                self.record_owner_rule_history("default", str(patch["pre_start_trader"]), effective_from_ts="1900-01-01T00:00:00Z")
            if "coop_start_date" in patch:
                sd = str(patch.get("coop_start_date") or "").strip()[:10]
                if len(sd) == 10 and sd[4] == "-" and sd[7] == "-":
                    cur["coop_start_date"] = sd
            if isinstance(patch.get("symbol_defaults"), dict):
                cleaned: dict[str, str] = {}
                for k, v in patch["symbol_defaults"].items():
                    sk = str(k or "").strip().upper()
                    if sk and str(v) in active_ids:
                        cleaned[sk] = str(v)
                        self.record_owner_rule_history("symbol_default", str(v), symbol=sk, effective_from_ts=now)
                cur["symbol_defaults"] = cleaned
            if "symbol_default" in patch and isinstance(patch["symbol_default"], dict):
                sym = str(patch["symbol_default"].get("symbol") or "").strip().upper()
                tid = str(patch["symbol_default"].get("trader_id") or "").strip()
                if sym:
                    if tid in active_ids:
                        cur["symbol_defaults"][sym] = tid
                        self.record_owner_rule_history("symbol_default", tid, symbol=sym, effective_from_ts=now)
                    else:
                        cur["symbol_defaults"].pop(sym, None)
                        self.record_owner_rule_history("symbol_default", "", symbol=sym, effective_from_ts=now)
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
                    # 清理历史遗留的大小写键（如 OPT:CONID:123）避免旧键冲突
                    for old_k in [k for k in list(cur["position_overrides"].keys()) if str(k).upper() == sym.upper() and k != sym]:
                        cur["position_overrides"].pop(old_k, None)
                    if tid in all_ids:
                        cur["position_overrides"][sym] = tid
                    else:
                        cur["position_overrides"].pop(sym, None)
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
        if oid not in {"", "auto", "default"}:
            if not _VALID_PERSON_ID_RE.match(oid) or oid not in self._active_owner_ids():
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
            for tk, tid in cleaned:
                if oid in {"", "auto", "default"}:
                    cur = self.conn.execute(
                        "DELETE FROM ledger_owner_assignments WHERE target_kind = ? AND target_id = ?",
                        (tk, tid),
                    )
                    if tk == "exec":
                        self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (tid,))
                    changed += int(cur.rowcount or 0)
                else:
                    self.conn.execute(
                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                        "VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(target_kind, target_id) DO UPDATE SET owner_id = excluded.owner_id, updated_at = excluded.updated_at",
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
                "id": int(r["id"]),
                "effective_from_ts": str(r["effective_from_ts"]),
                "scope": str(r["rule_kind"]),
                "rule_kind": str(r["rule_kind"]),
                "symbol": str(r["rule_key"] or ""),
                "rule_key": str(r["rule_key"] or ""),
                "owner_id": str(r["owner_id"] or ""),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def record_owner_rule_history(
        self,
        scope: str,
        owner_id: str,
        *,
        symbol: str = "",
        effective_from_ts: str | None = None,
    ) -> None:
        self.ensure_ledger_v11_migrated()
        now = self._now_utc_z()
        eff = normalize_utc_iso(effective_from_ts) if effective_from_ts else now
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (eff, str(scope), str(symbol or "").strip().upper(), str(owner_id or "").strip(), now),
            )
        self._bump_ledger_rev()

    def get_default_trade_person(self) -> str:
        self.ensure_ledger_v11_migrated()
        row = self.conn.execute(
            "SELECT id FROM bookkeeping_people WHERE is_default = 1 AND active = 1 ORDER BY id ASC LIMIT 1"
        ).fetchone()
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
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                "VALUES (?, 'default', '', ?, ?)",
                (eff, pid, now),
            )
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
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
                "id": int(r["id"]),
                "entry_id": int(r["id"]),
                "legacy_settlement_id": int(r["legacy_settlement_id"]) if r["legacy_settlement_id"] is not None else None,
                "trader_id": str(r["person_id"]),
                "settle_date": str(r["entry_date"]),
                "amount_usd": float(r["amount_usd"]),
                "note": str(r["note"] or ""),
                "needs_review": bool(int(r["needs_review"] or 0)),
                "created_at": str(r["created_at"] or ""),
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
        return {
            "id": rid,
            "entry_id": rid,
            "trader_id": tid,
            "settle_date": sdate,
            "amount_usd": amt,
            "note": clean_note,
            "created_at": now,
        }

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

    def merge_flex_borrow_fees(self, fees: tuple | list) -> int:
        if not fees:
            return 0
        count = 0
        with transaction(self.conn):
            for bf in fees:
                self.conn.execute(
                    "INSERT INTO flex_borrow_fees("
                    "fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency, account_masked"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(fee_key) DO UPDATE SET fee_usd = excluded.fee_usd, fee_rate = excluded.fee_rate, "
                    "account_masked = COALESCE(NULLIF(excluded.account_masked, ''), flex_borrow_fees.account_masked)",
                    (
                        bf.fee_key,
                        bf.value_date,
                        bf.symbol,
                        int(bf.con_id or 0),
                        float(bf.quantity or 0.0),
                        float(bf.price or 0.0),
                        float(bf.fee_usd or 0.0),
                        float(bf.fee_rate or 0.0),
                        str(bf.currency or "USD"),
                        str(getattr(bf, "account_masked", "") or ""),
                    ),
                )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def list_flex_borrow_fees(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency, account_masked "
            "FROM flex_borrow_fees ORDER BY value_date ASC, symbol ASC"
        ).fetchall()
        return [
            {
                "fee_key": str(r["fee_key"]),
                "value_date": str(r["value_date"]),
                "symbol": str(r["symbol"]),
                "con_id": int(r["con_id"] or 0),
                "quantity": float(r["quantity"] or 0.0),
                "price": float(r["price"] or 0.0),
                "fee_usd": float(r["fee_usd"] or 0.0),
                "fee_rate": float(r["fee_rate"] or 0.0),
                "currency": str(r["currency"] or "USD"),
                "account_masked": str(r["account_masked"] or ""),
            }
            for r in rows
        ]

    def merge_flex_dividends(self, dividends: tuple | list, *, has_cash_tx_section: bool = False) -> int:
        if not dividends:
            return 0
        now = self._now_utc_z()
        count = 0
        with transaction(self.conn):
            for dv in dividends:
                dkey = str(dv.div_key)
                acct = str(getattr(dv, "account_masked", "") or "")
                sym = str(getattr(dv, "symbol", "") or "").upper()
                pay_d = str(getattr(dv, "pay_date", "") or "")
                rep_d = str(getattr(dv, "report_date", "") or "")
                tx_type = str(getattr(dv, "tx_type", "dividend") or "dividend")
                cat_zh = str(getattr(dv, "category_zh", "股息分红") or "股息分红")
                amt_usd = float(getattr(dv, "amount_usd", 0.0) or 0.0)
                raw_amt = float(getattr(dv, "raw_amount", amt_usd) or 0.0)
                ex_d = str(getattr(dv, "ex_date", "") or "")
                act_id = str(getattr(dv, "action_id", "") or "")
                lod = str(getattr(dv, "level_of_detail", "DETAIL") or "DETAIL")
                fx_val = getattr(dv, "fx_rate", 1.0)
                pend = 1 if bool(getattr(dv, "pending_reconcile", False)) else 0
                fp_key = str(getattr(dv, "fingerprint", "") or "")

                upgraded = False
                ccy_u = str(getattr(dv, "currency", "USD") or "USD").upper()
                desc_u = " ".join(str(getattr(dv, "description", "") or "").upper().split())
                if dkey.startswith("tx_"):
                    fp_cands = []
                    if fp_key:
                        fp_base = fp_key.rsplit("_", 1)[0] if fp_key.count("_") >= 2 else fp_key
                        siblings = self.conn.execute(
                            "SELECT div_key FROM flex_dividends WHERE div_key = ? OR div_key LIKE ?",
                            (fp_key, f"{fp_base}_%"),
                        ).fetchall()
                        if len(siblings) == 1:
                            fp_cands = [str(siblings[0]["div_key"])]
                        elif len(siblings) > 1:
                            # 同一指纹多次出现存在多条无 transactionID 记录，严禁瞎猜升级！
                            self.conn.execute(
                                "UPDATE flex_dividends SET pending_reconcile = 1, updated_at = ? WHERE div_key LIKE ?",
                                (now, f"{fp_base}_%"),
                            )
                    if not fp_cands and not (fp_key and len(self.conn.execute("SELECT 1 FROM flex_dividends WHERE div_key LIKE ?", (f"{(fp_key.rsplit('_', 1)[0] if fp_key.count('_') >= 2 else fp_key)}_%",)).fetchall()) > 1):
                        attr_rows = self.conn.execute(
                            "SELECT div_key, description FROM flex_dividends "
                            "WHERE div_key LIKE 'fp_%' AND account_masked = ? AND symbol = ? "
                            "AND (pay_date = ? OR report_date = ?) AND tx_type = ? "
                            "AND UPPER(currency) = ? AND ABS(raw_amount - ?) < 0.01",
                            (acct, sym, pay_d, rep_d, tx_type, ccy_u, raw_amt),
                        ).fetchall()
                        exact_desc = [
                            str(r["div_key"])
                            for r in attr_rows
                            if " ".join(str(r["description"] or "").upper().split()) == desc_u
                        ]
                        if len(exact_desc) == 1:
                            fp_cands = exact_desc
                        elif len(attr_rows) == 1 and not desc_u:
                            fp_cands = [str(attr_rows[0]["div_key"])]
                    if len(fp_cands) == 1:
                        old_k = fp_cands[0]
                        self.conn.execute(
                            "UPDATE flex_dividends SET div_key = ?, action_id = ?, "
                            "ex_date = COALESCE(NULLIF(ex_date, ''), ?), fx_rate = ?, amount_usd = ?, pending_reconcile = ?, "
                            "description = ?, level_of_detail = ?, updated_at = ? "
                            "WHERE div_key = ?",
                            (
                                dkey,
                                act_id,
                                ex_d,
                                fx_val,
                                amt_usd,
                                pend,
                                str(getattr(dv, "description", "") or ""),
                                lod,
                                now,
                                old_k,
                            ),
                        )
                        existing_assign = self.conn.execute(
                            "SELECT owner_id FROM ledger_owner_assignments WHERE target_kind = 'div' AND target_id = ?",
                            (old_k,),
                        ).fetchone()
                        if existing_assign is not None:
                            self.conn.execute(
                                "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                                "VALUES ('div', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                                (dkey, str(existing_assign["owner_id"]), now),
                            )
                            self.conn.execute(
                                "DELETE FROM ledger_owner_assignments WHERE target_kind = 'div' AND target_id = ?",
                                (old_k,),
                            )
                        upgraded = True

                if not upgraded:
                    self.conn.execute(
                        "INSERT INTO flex_dividends("
                        "div_key, action_id, pay_date, ex_date, report_date, symbol, con_id, tx_type, category_zh, "
                        "description, account_masked, currency, fx_rate, raw_amount, amount_usd, level_of_detail, pending_reconcile, source, updated_at"
                        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'flex', ?) "
                        "ON CONFLICT(div_key) DO UPDATE SET "
                        "ex_date = COALESCE(NULLIF(excluded.ex_date, ''), flex_dividends.ex_date), "
                        "pay_date = COALESCE(NULLIF(excluded.pay_date, ''), flex_dividends.pay_date), "
                        "fx_rate = excluded.fx_rate, amount_usd = excluded.amount_usd, pending_reconcile = excluded.pending_reconcile, "
                        "description = COALESCE(NULLIF(excluded.description, ''), flex_dividends.description), updated_at = excluded.updated_at",
                        (
                            dkey,
                            act_id,
                            pay_d,
                            ex_d,
                            rep_d,
                            sym,
                            int(getattr(dv, "con_id", 0) or 0),
                            tx_type,
                            cat_zh,
                            str(getattr(dv, "description", "") or ""),
                            acct,
                            ccy_u,
                            fx_val,
                            raw_amt,
                            amt_usd,
                            lod,
                            pend,
                            now,
                        ),
                    )
                anchor_d = pay_d or rep_d
                already_bound = self.conn.execute(
                    "SELECT 1 FROM bookkeeping_entries WHERE superseded_by_key = ? LIMIT 1", (dkey,)
                ).fetchone()
                if already_bound is None and anchor_d and sym and tx_type != "withholding_tax" and amt_usd > 0:
                    cands = self.conn.execute(
                        "SELECT id, person_id FROM bookkeeping_entries "
                        "WHERE kind = 'dividend' AND COALESCE(superseded_by_key, '') = '' "
                        "AND UPPER(TRIM(symbol)) = ? AND UPPER(TRIM(currency)) = ? "
                        "AND amount_usd > 0 AND ABS(amount_usd - ?) <= 0.05 "
                        "AND ABS(julianday(entry_date) - julianday(?)) <= 3",
                        (sym, ccy_u, amt_usd, anchor_d),
                    ).fetchall()
                    if len(cands) == 1:
                        from ibkr_engine.trader_reports import resolve_single_dividend_owner

                        resolved_owner = resolve_single_dividend_owner(
                            store=self,
                            div_key=dkey,
                            symbol=sym,
                            ex_date=ex_d,
                            pay_date=anchor_d,
                        )
                        if resolved_owner and str(cands[0]["person_id"] or "") == resolved_owner:
                            self.conn.execute(
                                "UPDATE bookkeeping_entries SET superseded_by_key = ?, updated_at = ? WHERE id = ?",
                                (dkey, now, int(cands[0]["id"])),
                            )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def list_flex_dividends(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT div_key, action_id, pay_date, ex_date, report_date, symbol, con_id, tx_type, category_zh, "
            "description, account_masked, currency, fx_rate, raw_amount, amount_usd, level_of_detail, pending_reconcile, source, updated_at "
            "FROM flex_dividends ORDER BY COALESCE(NULLIF(pay_date, ''), report_date) DESC, symbol ASC, div_key ASC"
        ).fetchall()
        return [
            {
                "div_key": str(r["div_key"]),
                "action_id": str(r["action_id"] or ""),
                "pay_date": str(r["pay_date"] or ""),
                "ex_date": str(r["ex_date"] or ""),
                "report_date": str(r["report_date"] or ""),
                "symbol": str(r["symbol"] or ""),
                "con_id": int(r["con_id"] or 0),
                "tx_type": str(r["tx_type"] or "dividend"),
                "category_zh": str(r["category_zh"] or "股息分红"),
                "description": str(r["description"] or ""),
                "account_masked": str(r["account_masked"] or ""),
                "currency": str(r["currency"] or "USD"),
                "fx_rate": float(r["fx_rate"]) if r["fx_rate"] is not None else None,
                "raw_amount": float(r["raw_amount"] or 0.0),
                "amount_usd": float(r["amount_usd"] or 0.0),
                "level_of_detail": str(r["level_of_detail"] or "DETAIL"),
                "pending_reconcile": bool(int(r["pending_reconcile"] or 0)),
                "source": str(r["source"] or "flex"),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def merge_flex_interest_vouchers(self, vouchers: tuple | list) -> int:
        if not vouchers:
            return 0
        now = self._now_utc_z()
        count = 0
        with transaction(self.conn):
            for v in vouchers:
                vkey = str(v.interest_key)
                acct = str(getattr(v, "account_masked", "") or "")
                ccy = str(getattr(v, "currency", "USD") or "USD").upper()
                fdate = str(getattr(v, "from_date", "") or "")
                tdate = str(getattr(v, "to_date", "") or "")
                pdate = str(getattr(v, "post_date", "") or tdate)
                is_per = 1 if bool(getattr(v, "is_period_accrual", True)) else 0
                pend = 1 if (bool(getattr(v, "pending_reconcile", False)) or not fdate or not tdate) else 0

                self.conn.execute(
                    "INSERT INTO flex_interest_vouchers("
                    "interest_key, from_date, to_date, post_date, account_masked, currency, interest_accrued, "
                    "accrual_reversal, ending_balance, amount_usd, is_period_accrual, pending_reconcile, superseded, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?) "
                    "ON CONFLICT(interest_key) DO UPDATE SET "
                    "from_date = excluded.from_date, to_date = excluded.to_date, post_date = excluded.post_date, "
                    "interest_accrued = excluded.interest_accrued, accrual_reversal = excluded.accrual_reversal, "
                    "ending_balance = excluded.ending_balance, amount_usd = excluded.amount_usd, "
                    "is_period_accrual = excluded.is_period_accrual, pending_reconcile = excluded.pending_reconcile, "
                    "superseded = 0, updated_at = excluded.updated_at",
                    (
                        vkey,
                        fdate,
                        tdate,
                        pdate,
                        acct,
                        ccy,
                        float(getattr(v, "interest_accrued", 0.0) or 0.0),
                        float(getattr(v, "accrual_reversal", 0.0) or 0.0),
                        float(getattr(v, "ending_balance", 0.0) or 0.0),
                        float(getattr(v, "amount_usd", 0.0) or 0.0),
                        is_per,
                        pend,
                        now,
                    ),
                )

                if fdate and tdate:
                    cur_pending = pend
                    cur_superseded = False
                    if is_per == 0:
                        covered_by_period = self.conn.execute(
                            "SELECT 1 FROM flex_interest_vouchers "
                            "WHERE superseded = 0 AND is_period_accrual = 1 AND account_masked = ? AND currency = ? "
                            "AND from_date != '' AND to_date != '' AND from_date <= ? AND to_date >= ? LIMIT 1",
                            (acct, ccy, fdate, tdate),
                        ).fetchone()
                        if covered_by_period is not None:
                            self.conn.execute(
                                "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                (now, vkey),
                            )
                            cur_superseded = True
                    if not cur_superseded:
                        peers = self.conn.execute(
                            "SELECT interest_key, from_date, to_date, pending_reconcile FROM flex_interest_vouchers "
                            "WHERE superseded = 0 AND account_masked = ? AND currency = ? AND is_period_accrual = ? AND interest_key != ?",
                            (acct, ccy, is_per, vkey),
                        ).fetchall()
                        overlap_pks: list[str] = []
                        superseded_pks: list[str] = []
                        for p in peers:
                            pk = str(p["interest_key"])
                            pf = str(p["from_date"] or "")
                            pt = str(p["to_date"] or "")
                            if not pf or not pt:
                                continue
                            if fdate <= pf and pt <= tdate:
                                superseded_pks.append(pk)
                            elif pf <= fdate and tdate <= pt:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                    (now, vkey),
                                )
                                cur_superseded = True
                                break
                            elif max(fdate, pf) <= min(tdate, pt):
                                overlap_pks.append(pk)
                                cur_pending = 1
                        if not cur_superseded:
                            for pk in superseded_pks:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                    (now, pk),
                                )
                                old_assign = self.conn.execute(
                                    "SELECT owner_id FROM ledger_owner_assignments WHERE target_kind = 'int' AND target_id = ?",
                                    (pk,),
                                ).fetchone()
                                if old_assign is not None:
                                    self.conn.execute(
                                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                                        "VALUES ('int', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                                        (vkey, str(old_assign["owner_id"]), now),
                                    )
                            for pk in overlap_pks:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET pending_reconcile = 1, updated_at = ? WHERE interest_key = ?",
                                    (now, pk),
                                )
                            self.conn.execute(
                                "UPDATE flex_interest_vouchers SET pending_reconcile = ?, updated_at = ? WHERE interest_key = ?",
                                (cur_pending, now, vkey),
                            )
                            if is_per == 1:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? "
                                    "WHERE superseded = 0 AND is_period_accrual = 0 AND account_masked = ? AND currency = ? "
                                    "AND from_date != '' AND to_date != '' AND from_date >= ? AND to_date <= ?",
                                    (now, acct, ccy, fdate, tdate),
                                )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def list_flex_interest_vouchers(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT interest_key, from_date, to_date, post_date, account_masked, currency, interest_accrued, "
            "accrual_reversal, ending_balance, amount_usd, is_period_accrual, pending_reconcile, superseded, updated_at "
            "FROM flex_interest_vouchers ORDER BY to_date DESC, from_date DESC, currency ASC"
        ).fetchall()
        return [
            {
                "interest_key": str(r["interest_key"]),
                "from_date": str(r["from_date"] or ""),
                "to_date": str(r["to_date"] or ""),
                "post_date": str(r["post_date"] or ""),
                "account_masked": str(r["account_masked"] or ""),
                "currency": str(r["currency"] or "USD"),
                "interest_accrued": float(r["interest_accrued"] or 0.0),
                "accrual_reversal": float(r["accrual_reversal"] or 0.0),
                "ending_balance": float(r["ending_balance"] or 0.0),
                "amount_usd": float(r["amount_usd"] or 0.0),
                "is_period_accrual": bool(int(r["is_period_accrual"] or 0)),
                "pending_reconcile": bool(int(r["pending_reconcile"] or 0)),
                "superseded": bool(int(r["superseded"] or 0)),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def get_interest_summary(self) -> dict[str, Any]:
        return loads(self.get_meta("flex.interest_summary", ""))

    def save_interest_summary(self, summary: dict[str, Any]) -> None:
        if not isinstance(summary, dict):
            return
        self.set_meta("flex.interest_summary", dumps(summary))
        self._bump_ledger_rev()

    def upsert_ai_session(self, session_id: str, provider: str, title: str = "", summary: str = "") -> None:
        from ibkr_engine import ai_store

        ai_store.upsert_ai_session(self.conn, self.clock, session_id, provider, title=title, summary=summary)

    def append_ai_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        provider: str = "",
        attachments_meta: list[dict[str, Any]] | None = None,
        tools: list[Any] | None = None,
        title_hint: str = "",
    ) -> None:
        from ibkr_engine import ai_store

        ai_store.append_ai_message(
            self.conn,
            self.clock,
            session_id,
            role,
            content,
            provider=provider,
            attachments_meta=attachments_meta,
            tools=tools,
            title_hint=title_hint,
        )

    def list_ai_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        from ibkr_engine import ai_store

        return ai_store.list_ai_sessions(self.conn, limit=limit)

    def get_ai_session_messages(self, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
        from ibkr_engine import ai_store

        return ai_store.get_ai_session_messages(self.conn, session_id, limit=limit)

    def record_ai_tool_audit(
        self,
        *,
        run_id: str,
        session_id: str = "",
        provider: str = "",
        tool_name: str,
        ok: bool,
        args_summary: Any = "",
        result_summary: Any = "",
    ) -> None:
        from ibkr_engine import ai_store

        ai_store.record_ai_tool_audit(
            self.conn,
            self.clock,
            run_id=run_id,
            session_id=session_id,
            provider=provider,
            tool_name=tool_name,
            ok=ok,
            args_summary=args_summary,
            result_summary=result_summary,
        )

    def list_ai_tool_audit(self, limit: int = 50) -> list[dict[str, Any]]:
        from ibkr_engine import ai_store

        return ai_store.list_ai_tool_audit(self.conn, limit=limit)

    def summarize_ai_tool_audit(self, *, limit: int = 50, window_limit: int = 500) -> dict[str, Any]:
        from ibkr_engine import ai_store

        return ai_store.summarize_ai_tool_audit(self.conn, limit=limit, window_limit=window_limit)
