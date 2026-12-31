"""EngineStore 账本缓存版本、每日净值/出入金、每日报告、操作报告与手动批次配对 Mixin。"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.db import transaction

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

    def manual_pairings_stamp(self) -> tuple[int, int, int, int, int]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._pair_checked_tc:
            return self._pair_stamp_cache
        row = self.conn.execute(
            "SELECT (SELECT COUNT(*) FROM manual_lot_pairings) AS n, "
            "(SELECT COALESCE(MAX(id), 0) FROM manual_lot_pairings) AS m, "
            "(SELECT COUNT(*) FROM manual_match_groups) AS gn, "
            "(SELECT COALESCE(MAX(id), 0) FROM manual_match_legs) AS lm"
        ).fetchone()
        stamp = (self._pair_method_rev, int(row["n"] or 0), int(row["m"] or 0), int(row["gn"] or 0), int(row["lm"] or 0))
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
        """写入 Flex 历史净值。盈透的收盘数比面板自己记的准（面板关着时会停在半天），以它为准。"""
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
                self.conn.execute(
                    "UPDATE daily_nav SET nav = ?, source = 'flex' WHERE day_et = ? AND nav <> ?",
                    (float(nav), day_et, float(nav)),
                )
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
        from ibkr_engine.row_numbers import number_page_rows

        nos = number_page_rows(self, "RP", [r["day_et"] for r in reversed(rows)])
        return [{"no": nos[r["day_et"]], "day_et": r["day_et"], "created_at": r["created_at"]} for r in rows]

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

    def _write_manual_pairings_in_tx(
        self, *, account_key: str, contract_key: str, close_exec_id: str, allocations: list[dict[str, Any]]
    ) -> None:
        now = self._now()
        self.conn.execute("DELETE FROM manual_lot_pairings WHERE close_exec_id = ?", (close_exec_id,))
        for item in allocations:
            oid, qty = str(item.get("open_exec_id") or "").strip(), float(item.get("qty") or 0.0)
            if not oid or qty <= 1e-9:
                continue
            self.conn.execute(
                "INSERT INTO manual_lot_pairings(account_key, contract_key, close_exec_id, open_exec_id, qty, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (account_key, contract_key, close_exec_id, oid, qty, now),
            )

    def replace_manual_pairings_for_close(
        self, *, account_key: str, contract_key: str, close_exec_id: str, allocations: list[dict[str, Any]]
    ) -> None:
        cid = str(close_exec_id or "").strip()
        if not cid:
            raise ValueError("平仓成交标识不能为空")
        with transaction(self.conn):
            self._write_manual_pairings_in_tx(
                account_key=account_key, contract_key=contract_key, close_exec_id=cid, allocations=allocations
            )
            self._pair_method_rev += 1
            self._bump_ledger_rev()

    def save_validated_manual_pairings(self, *, close_exec_id: str, allocations: list[dict[str, Any]]) -> dict[str, Any]:
        """在同一连接互斥锁与写事务内读取最新成交/人工配对、执行全局冲突校验并原子落盘。"""
        from ibkr_engine.pnl_reports import preview_fill_manual_pairing

        cid = str(close_exec_id or "").strip()
        if not cid:
            return {"ok": False, "error": "缺少平仓成交标识 close_exec_id"}
        with transaction(self.conn):
            raw_execs = [dict(r) for r in self.list_observed_executions()]
            groups = self.list_manual_match_groups() if hasattr(self, "list_manual_match_groups") else []
            pv = preview_fill_manual_pairing(
                raw_executions=raw_execs,
                manual_pairings=self.list_manual_pairings(),
                close_exec_id=cid,
                allocations=allocations,
                manual_match_groups=groups,
            )
            if not pv.get("ok"):
                return pv
            self._write_manual_pairings_in_tx(
                account_key=pv["account_key"], contract_key=pv["contract_key"], close_exec_id=cid, allocations=pv["allocations"]
            )
            self._pair_method_rev += 1
            self._bump_ledger_rev()
        return {"ok": True, "saved": True, "preview": pv}

    def reset_manual_pairings_for_close(self, close_exec_id: str) -> int:
        cid = str(close_exec_id or "").strip()
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM manual_lot_pairings WHERE close_exec_id = ?", (cid,))
        if cur.rowcount:
            self._pair_method_rev += 1
            self._bump_ledger_rev()
        return int(cur.rowcount or 0)
