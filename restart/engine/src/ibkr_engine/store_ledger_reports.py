"""EngineStore 账本缓存版本、净值/Flex 合并、操作报告、手动配对、双人分账与 AI 持久化 Mixin。"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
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

    def trader_report_stamp(self) -> tuple[int, int, int, int]:
        tc = self._total_changes()
        if tc >= 0 and tc == self._trader_checked_tc:
            return self._trader_stamp_cache
        n_assign = int(self.conn.execute("SELECT COUNT(*) FROM exec_trader_assignments").fetchone()[0] or 0)
        n_settle = int(self.conn.execute("SELECT COUNT(*) FROM trader_settlements").fetchone()[0] or 0)
        n_borrow = int(self.conn.execute("SELECT COUNT(*) FROM flex_borrow_fees").fetchone()[0] or 0)
        stamp = (self._trader_method_rev, n_assign, n_settle, n_borrow)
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

    def reset_manual_pairings_for_close(self, close_exec_id: str) -> int:
        cid = str(close_exec_id or "").strip()
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM manual_lot_pairings WHERE close_exec_id = ?", (cid,))
        if cur.rowcount:
            self._pair_method_rev += 1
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
        def_trader = raw.get("default_trader") if raw.get("default_trader") in {"partner", "me"} else "partner"
        def_view = raw.get("default_view_trader") if raw.get("default_view_trader") in {"partner", "me", "all"} else "partner"
        pre_trader = raw.get("pre_start_trader") if raw.get("pre_start_trader") in {"partner", "me"} else "me"
        start_str = str(raw.get("coop_start_date") or "2026-11-27").strip()[:10]
        if len(start_str) != 10:
            start_str = "2026-11-27"
        sym_defs: dict[str, str] = {}
        for k, v in (raw.get("symbol_defaults") or {}).items():
            sk = str(k or "").strip().upper()
            if sk and v in {"partner", "me"}:
                sym_defs[sk] = v
        pos_ovr: dict[str, str] = {}
        for k, v in (raw.get("position_overrides") or {}).items():
            sk = str(k or "").strip().upper()
            if sk and v in {"partner", "me"}:
                pos_ovr[sk] = v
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

    def save_trader_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        cur = self.get_trader_config()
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
        if patch.get("default_trader") in {"partner", "me"}:
            cur["default_trader"] = patch["default_trader"]
        if patch.get("default_view_trader") in {"partner", "me", "all"}:
            cur["default_view_trader"] = patch["default_view_trader"]
        if patch.get("pre_start_trader") in {"partner", "me"}:
            cur["pre_start_trader"] = patch["pre_start_trader"]
        if "coop_start_date" in patch:
            sd = str(patch.get("coop_start_date") or "").strip()[:10]
            if len(sd) == 10 and sd[4] == "-" and sd[7] == "-":
                cur["coop_start_date"] = sd
        if isinstance(patch.get("symbol_defaults"), dict):
            cleaned: dict[str, str] = {}
            for k, v in patch["symbol_defaults"].items():
                sk = str(k or "").strip().upper()
                if sk and v in {"partner", "me"}:
                    cleaned[sk] = v
            cur["symbol_defaults"] = cleaned
        if "symbol_default" in patch and isinstance(patch["symbol_default"], dict):
            sym = str(patch["symbol_default"].get("symbol") or "").strip().upper()
            tid = str(patch["symbol_default"].get("trader_id") or "").strip()
            if sym:
                if tid in {"partner", "me"}:
                    cur["symbol_defaults"][sym] = tid
                else:
                    cur["symbol_defaults"].pop(sym, None)
        if isinstance(patch.get("position_overrides"), dict):
            cleaned_pos: dict[str, str] = {}
            for k, v in patch["position_overrides"].items():
                sk = str(k or "").strip().upper()
                if sk and v in {"partner", "me"}:
                    cleaned_pos[sk] = v
            cur["position_overrides"] = cleaned_pos
        if "position_override" in patch and isinstance(patch["position_override"], dict):
            sym = str(patch["position_override"].get("symbol") or "").strip().upper()
            tid = str(patch["position_override"].get("trader_id") or "").strip()
            if sym:
                cur.setdefault("position_overrides", {})
                if tid in {"partner", "me"}:
                    cur["position_overrides"][sym] = tid
                else:
                    cur["position_overrides"].pop(sym, None)
        cur["traders"] = [
            {"id": "partner", "name": names["partner"]},
            {"id": "me", "name": names["me"]},
        ]
        self.set_meta("trader.config", dumps(cur))
        self._trader_method_rev += 1
        return cur

    def list_exec_trader_assignments(self) -> dict[str, str]:
        rows = self.conn.execute("SELECT exec_id, trader_id FROM exec_trader_assignments").fetchall()
        return {
            str(r["exec_id"]): str(r["trader_id"])
            for r in rows
            if _VALID_PERSON_ID_RE.match(str(r["trader_id"] or ""))
        }

    def assign_exec_traders(self, exec_ids: list[str], trader_id: str | None) -> int:
        cleaned = [str(x or "").strip() for x in (exec_ids or []) if str(x or "").strip()]
        if not cleaned:
            return 0
        tid = str(trader_id or "").strip()
        now = self._now()
        changed = 0
        with transaction(self.conn):
            if tid in {"", "auto", "default"}:
                for eid in cleaned:
                    cur = self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (eid,))
                    changed += int(cur.rowcount or 0)
            elif _VALID_PERSON_ID_RE.match(tid):
                for eid in cleaned:
                    self.conn.execute(
                        "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                        (eid, tid, now),
                    )
                    changed += 1
            else:
                raise ValueError(f"不支持的操盘人标识：{tid}")
        self._trader_method_rev += 1
        return changed

    def get_default_trade_person(self) -> str:
        raw = str(self.get_meta("trades.default_person", "") or "").strip()
        if _VALID_PERSON_ID_RE.match(raw):
            return raw
        return str(self.get_trader_config().get("default_trader") or "me")

    def set_default_trade_person(self, person_id: str) -> str:
        pid = str(person_id or "").strip()
        if not _VALID_PERSON_ID_RE.match(pid):
            raise ValueError(f"无效的默认交易人标识：{pid}")
        self.set_meta("trades.default_person", pid)
        self._trader_method_rev += 1
        return pid

    def list_trader_settlements(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, trader_id, settle_date, amount_usd, note, created_at "
            "FROM trader_settlements ORDER BY settle_date DESC, id DESC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "trader_id": str(r["trader_id"]),
                "settle_date": str(r["settle_date"]),
                "amount_usd": float(r["amount_usd"]),
                "note": str(r["note"] or ""),
                "created_at": str(r["created_at"] or ""),
            }
            for r in rows
        ]

    def add_trader_settlement(self, trader_id: str, settle_date: str, amount_usd: float, note: str = "") -> dict[str, Any]:
        tid = str(trader_id or "").strip()
        if tid not in {"partner", "me"}:
            raise ValueError("操盘人标识无效")
        sdate = str(settle_date or "").strip()[:10]
        if len(sdate) != 10:
            sdate = self.clock.today_et().isoformat()
        amt = float(amount_usd)
        if abs(amt) < 1e-9:
            raise ValueError("结算金额不能为 0")
        now = self._now()
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT INTO trader_settlements(trader_id, settle_date, amount_usd, note, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (tid, sdate, amt, str(note or "").strip()[:120], now),
            )
            rid = int(cur.lastrowid or 0)
        self._trader_method_rev += 1
        return {
            "id": rid,
            "trader_id": tid,
            "settle_date": sdate,
            "amount_usd": amt,
            "note": str(note or "").strip()[:120],
            "created_at": now,
        }

    def delete_trader_settlement(self, settlement_id: int) -> bool:
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM trader_settlements WHERE id = ?", (int(settlement_id),))
        if cur.rowcount:
            self._trader_method_rev += 1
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
                    "fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(fee_key) DO UPDATE SET fee_usd = excluded.fee_usd, fee_rate = excluded.fee_rate",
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
                    ),
                )
                count += 1
        if count:
            self._trader_method_rev += 1
        return count

    def list_flex_borrow_fees(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency "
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
            }
            for r in rows
        ]

    def get_interest_summary(self) -> dict[str, Any]:
        return loads(self.get_meta("flex.interest_summary", ""))

    def save_interest_summary(self, summary: dict[str, Any]) -> None:
        if not isinstance(summary, dict):
            return
        self.set_meta("flex.interest_summary", dumps(summary))
        self._trader_method_rev += 1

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
