"""EngineStore 告警通知、成交通知、事件投递、Nonce 与面板审计持久化 Mixin。"""

from __future__ import annotations

import json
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


class EngineNoticesEventsMixin:
    def list_alarm_notices(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                "SELECT * FROM alarm_notices WHERE dismissed_occurrence < occurrence "
                "ORDER BY active DESC, updated_at DESC, alarm_key"
            ).fetchall()
        )

    def sync_alarm_notices(
        self,
        active: list[dict],
        retire: list[str] | None = None,
        *,
        cleared_edges: list[str] | None = None,
    ) -> None:
        """按当前仍在发生的告警更新。retire 里的钥匙直接关掉，不再留在列表里。

        保证金档位换了或恢复正常时，旧档也走 retire：横幅以前会自己消失。
        断线消息不在 retire 里，重连后还留在列表里，直到峰哥关掉；若同周期内发生过恢复边沿再复发，需推进轮次。
        """
        now = self._now()
        retire_set = {str(key) for key in (retire or []) if key}
        cleared_edge_set = {str(key) for key in (cleared_edges or []) if key}
        by_key = {}
        for item in active or []:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "")
            if not key or key in retire_set:
                continue
            by_key[key] = item
        margin_live = {key for key in by_key if key.startswith("margin:")}
        rows = {
            str(row["alarm_key"]): row
            for row in self.conn.execute("SELECT * FROM alarm_notices").fetchall()
        }
        for key in rows:
            if key.startswith("margin:") and key not in margin_live:
                retire_set.add(key)
        live_or_retired = set(by_key) | retire_set
        needs_write = False
        for key in retire_set:
            row = rows.get(key)
            if row is not None and (bool(row["active"]) or int(row["dismissed_occurrence"]) != int(row["occurrence"])):
                needs_write = True
                break
        if not needs_write:
            for key, item in by_key.items():
                row = rows.get(key)
                if row is None:
                    needs_write = True
                    break
                message = str(item.get("message") or "")
                kind = str(item.get("kind") or "alarm")
                code = int(item.get("code") or 0)
                if (
                    not bool(row["active"])
                    or str(row["kind"]) != kind
                    or int(row["code"]) != code
                    or str(row["message"]) != message
                    or (key in cleared_edge_set and int(row["dismissed_occurrence"]) >= int(row["occurrence"]))
                ):
                    needs_write = True
                    break
        if not needs_write:
            for key, row in rows.items():
                if key not in live_or_retired and bool(row["active"]):
                    needs_write = True
                    break
        if not needs_write:
            return
        with transaction(self.conn):
            for key in retire_set:
                row = rows.get(key)
                if row is None:
                    continue
                self.conn.execute(
                    "UPDATE alarm_notices SET active = 0, dismissed_occurrence = occurrence, "
                    "updated_at = ? WHERE alarm_key = ?",
                    (now, key),
                )
            for key, item in by_key.items():
                row = rows.get(key)
                message = str(item.get("message") or "")
                kind = str(item.get("kind") or "alarm")
                code = int(item.get("code") or 0)
                if row is None:
                    self.conn.execute(
                        "INSERT INTO alarm_notices("
                        "alarm_key, kind, code, message, occurrence, active, dismissed_occurrence, "
                        "created_at, updated_at, read_at"
                        ") VALUES (?, ?, ?, ?, 1, 1, 0, ?, ?, NULL)",
                        (key, kind, code, message, now, now),
                    )
                    continue
                occurrence = int(row["occurrence"])
                dismissed = int(row["dismissed_occurrence"])
                was_active = bool(row["active"])
                if ((not was_active) or (key in cleared_edge_set)) and dismissed >= occurrence:
                    occurrence += 1
                    self.conn.execute(
                        "UPDATE alarm_notices SET kind = ?, code = ?, message = ?, occurrence = ?, "
                        "active = 1, read_at = NULL, updated_at = ? WHERE alarm_key = ?",
                        (kind, code, message, occurrence, now, key),
                    )
                    continue
                if was_active and str(row["kind"]) == kind and int(row["code"]) == code and str(row["message"]) == message:
                    continue
                self.conn.execute(
                    "UPDATE alarm_notices SET kind = ?, code = ?, message = ?, active = 1, "
                    "updated_at = ? WHERE alarm_key = ?",
                    (kind, code, message, now, key),
                )
            for key, row in rows.items():
                if key in live_or_retired or not bool(row["active"]):
                    continue
                self.conn.execute(
                    "UPDATE alarm_notices SET active = 0, updated_at = ? WHERE alarm_key = ?",
                    (now, key),
                )

    def keep_alarm_notices(self, items: list[dict]) -> None:
        """只发生一次的事：没见过的存进列表，一直留到用户关掉。关掉的不再弹，也不跟着条件自动收回。"""
        if not items:
            return
        marks = ",".join("?" * len(items))
        seen = {row[0] for row in self.conn.execute(f"SELECT alarm_key FROM alarm_notices WHERE alarm_key IN ({marks})", [x["key"] for x in items])}
        if not (new := [x for x in items if x["key"] not in seen]):
            return
        now = self._now()
        with transaction(self.conn):
            self.conn.executemany(
                "INSERT OR IGNORE INTO alarm_notices(alarm_key, kind, code, message, occurrence, active, dismissed_occurrence, created_at, updated_at, read_at) "
                "VALUES (?, ?, ?, ?, 1, 0, 0, ?, ?, NULL)",
                [(x["key"], x["kind"], x["code"], x["message"], now, now) for x in reversed(new)],
            )

    def mark_alarm_notices_read(self, alarm_key: str | None = None, occurrence: int | None = None) -> int:
        now = self._now()
        with transaction(self.conn):
            if alarm_key:
                cur = self.conn.execute(
                    "UPDATE alarm_notices SET read_at = ? "
                    "WHERE alarm_key = ? AND dismissed_occurrence < occurrence "
                    "AND read_at IS NULL AND (? IS NULL OR occurrence = ?)",
                    (now, alarm_key, occurrence, occurrence),
                )
            else:
                cur = self.conn.execute(
                    "UPDATE alarm_notices SET read_at = ? "
                    "WHERE dismissed_occurrence < occurrence AND read_at IS NULL",
                    (now,),
                )
            return int(cur.rowcount)

    def dismiss_alarm_notices(self, alarm_key: str | None = None, occurrence: int | None = None) -> int:
        now = self._now()
        with transaction(self.conn):
            if alarm_key:
                cur = self.conn.execute(
                    "UPDATE alarm_notices SET dismissed_occurrence = occurrence, "
                    "read_at = COALESCE(read_at, ?), updated_at = ? "
                    "WHERE alarm_key = ? AND dismissed_occurrence < occurrence "
                    "AND (? IS NULL OR occurrence = ?)",
                    (now, now, alarm_key, occurrence, occurrence),
                )
            else:
                cur = self.conn.execute(
                    "UPDATE alarm_notices SET dismissed_occurrence = occurrence, "
                    "read_at = COALESCE(read_at, ?), updated_at = ? "
                    "WHERE dismissed_occurrence < occurrence",
                    (now, now),
                )
            return int(cur.rowcount)

    def list_fill_notices(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                "SELECT * FROM fill_notices WHERE cleared_at IS NULL ORDER BY created_at DESC, notice_key"
            ).fetchall()
        )

    def mark_fill_notices_read(self, notice_key: str | None = None) -> int:
        now = self._now()
        with transaction(self.conn):
            if notice_key:
                cur = self.conn.execute(
                    "UPDATE fill_notices SET read_at = ? "
                    "WHERE notice_key = ? AND read_at IS NULL AND cleared_at IS NULL",
                    (now, notice_key),
                )
            else:
                cur = self.conn.execute(
                    "UPDATE fill_notices SET read_at = ? WHERE read_at IS NULL AND cleared_at IS NULL",
                    (now,),
                )
            return int(cur.rowcount)

    def clear_fill_notices(self, notice_key: str | None = None) -> int:
        """从列表拿掉。行还留着，同一笔成交不会再弹一次。"""
        now = self._now()
        with transaction(self.conn):
            if notice_key:
                cur = self.conn.execute(
                    "UPDATE fill_notices SET cleared_at = ?, read_at = COALESCE(read_at, ?) "
                    "WHERE notice_key = ? AND cleared_at IS NULL",
                    (now, now, notice_key),
                )
            else:
                cur = self.conn.execute(
                    "UPDATE fill_notices SET cleared_at = ?, read_at = COALESCE(read_at, ?) "
                    "WHERE cleared_at IS NULL",
                    (now, now),
                )
            return int(cur.rowcount)

    def mark_fill_notices_read_keys(self, notice_keys: list[str]) -> int:
        """单事务按冻结 notice_key 集合批量标记已读，避免影响后续新到达的成交提醒。"""
        keys = [str(k).strip() for k in (notice_keys or []) if str(k).strip()]
        if not keys:
            return 0
        now = self._now()
        placeholders = ",".join("?" for _ in keys)
        with transaction(self.conn):
            cur = self.conn.execute(
                f"UPDATE fill_notices SET read_at = ? "
                f"WHERE notice_key IN ({placeholders}) AND read_at IS NULL AND cleared_at IS NULL",
                (now, *keys),
            )
            return int(cur.rowcount)

    def clear_fill_notices_keys(self, notice_keys: list[str]) -> int:
        """单事务按冻结 notice_key 集合批量归档清空提醒气泡，避免误清后续新到提醒。"""
        keys = [str(k).strip() for k in (notice_keys or []) if str(k).strip()]
        if not keys:
            return 0
        now = self._now()
        placeholders = ",".join("?" for _ in keys)
        with transaction(self.conn):
            cur = self.conn.execute(
                f"UPDATE fill_notices SET cleared_at = ?, read_at = COALESCE(read_at, ?) "
                f"WHERE notice_key IN ({placeholders}) AND cleared_at IS NULL",
                (now, now, *keys),
            )
            return int(cur.rowcount)

    def _sync_fill_notice(self, ex: ObservedExecution, *, now: datetime, kind: str, from_request: bool) -> None:
        key = exec_family(ex.exec_id)
        if not key:
            return
        row = self.conn.execute("SELECT * FROM fill_notices WHERE notice_key = ?", (key,)).fetchone()
        if row is None:
            if kind != "inserted":
                return
            if not notice_is_fresh(ex.time, now, from_request=from_request):
                return
            self._insert_notice(key, ex)
            return
        self._update_notice(row, ex, kind)

    def _insert_notice(self, key: str, ex: ObservedExecution) -> None:
        stamp = self._now()
        with transaction(self.conn):
            self.conn.execute(
                "INSERT OR IGNORE INTO fill_notices("
                "notice_key, exec_id, symbol, side, qty, price, exec_time, client_id, client_known, "
                "commission, realized_pnl, currency, created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    key,
                    ex.exec_id,
                    ex.symbol or "",
                    ex.side or "",
                    float(ex.qty or 0),
                    float(ex.price or 0),
                    exec_time_iso(ex.time),
                    int(getattr(ex, "client_id", 0) or 0),
                    1 if getattr(ex, "client_known", True) else 0,
                    getattr(ex, "commission", None),
                    getattr(ex, "realized_pnl", None),
                    str(getattr(ex, "currency", "") or ""),
                    stamp,
                    stamp,
                ),
            )

    def _update_notice(self, row: sqlite3.Row, ex: ObservedExecution, kind: str) -> None:
        incoming = correction_seq(ex.exec_id)
        stored = correction_seq(str(row["exec_id"]))
        newer = kind != "older" and incoming >= stored
        sets = ["updated_at = ?"]
        params: list[Any] = [self._now()]

        def put(column: str, value: Any) -> None:
            sets.append(f"{column} = ?")
            params.append(value)

        if newer:
            put("exec_id", ex.exec_id)
            if ex.symbol:
                put("symbol", ex.symbol)
            if ex.side:
                put("side", ex.side)
            put("qty", float(ex.qty or 0))
            put("price", float(ex.price or 0))
            stamped = exec_time_iso(ex.time)
            if stamped:
                put("exec_time", stamped)
            if getattr(ex, "client_known", True):
                put("client_id", int(getattr(ex, "client_id", 0) or 0))
                put("client_known", 1)
        if getattr(ex, "commission", None) is not None and (newer or row["commission"] is None):
            put("commission", ex.commission)
        if getattr(ex, "realized_pnl", None) is not None and (newer or row["realized_pnl"] is None):
            put("realized_pnl", ex.realized_pnl)
        if getattr(ex, "currency", "") and (newer or not row["currency"]):
            put("currency", ex.currency)
        if len(sets) == 1:
            return
        params.append(str(row["notice_key"]))
        with transaction(self.conn):
            self.conn.execute(
                f"UPDATE fill_notices SET {', '.join(sets)} WHERE notice_key = ?",
                params,
            )

    def record_event(self, event_key: str, event_type: str, payload: dict[str, Any]) -> bool:
        """True = 新事件（需要发送）；False = 已有记录（重启后不重复发）。"""
        now = self._now()
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO outbound_events(event_key, event_type, payload_json, created_at) VALUES (?, ?, ?, ?)",
                (event_key, event_type, dumps(payload), now),
            )
            return cur.rowcount == 1

    def mark_event_delivered(self, event_key: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE outbound_events SET delivered_at = ? WHERE event_key = ?",
                (self._now(), event_key),
            )

    def undelivered_events(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                "SELECT * FROM outbound_events WHERE delivered_at IS NULL ORDER BY created_at"
            ).fetchall()
        )

    def remember_nonce(self, nonce: str, ts: int) -> bool:
        """True = 新 nonce；False = 重放。"""
        with transaction(self.conn):
            try:
                self.conn.execute("INSERT INTO replay_nonces(nonce, ts) VALUES (?, ?)", (nonce, ts))
            except sqlite3.IntegrityError:
                return False
        return True

    def audit(self, actor: str, action: str, detail: str | dict[str, Any] | list[Any] = "", ip: str = "") -> None:
        if isinstance(detail, (dict, list)):
            detail_str = json.dumps(detail, ensure_ascii=False, sort_keys=True)
        else:
            detail_str = "" if detail is None else str(detail)
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO panel_audit(at, actor, action, detail, ip) VALUES (?, ?, ?, ?, ?)",
                (self._now(), actor, action, detail_str, ip),
            )

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT at, actor, action, detail, ip FROM panel_audit ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
