"""草稿状态机与 SQLite 持久化存储（委托、成交、告警、净值与分账配置）。"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ibkr_engine.clock import ET, Clock, SystemClock
from ibkr_engine.constants import (
    ALLOWED_TRANSITIONS,
    DEFAULT_CLIENT_ID,
    DRAFT_LIMIT_TOLERANCE,
    DraftState,
    TERMINAL_STATES,
)
from ibkr_engine.db import dumps, init_db, loads, transaction
from ibkr_engine.fill_notices import (
    correction_seq,
    exec_family,
    exec_time_iso,
    notice_is_fresh,
)
from ibkr_engine.models import Draft, ObservedExecution, ObservedOrder, OrderIntent, is_manual_order, mask_account


class IllegalTransition(RuntimeError):
    pass


def _row_to_draft(row: sqlite3.Row) -> Draft:
    return Draft(
        id=row["id"],
        idempotency_key=row["idempotency_key"],
        strategy_id=row["strategy_id"],
        rule_id=row["rule_id"],
        symbol=row["symbol"],
        con_id=int(row["con_id"]),
        side=row["side"],
        qty=float(row["qty"]),
        order_type=row["order_type"],
        limit_price=float(row["limit_price"]),
        reason=row["reason"],
        state=DraftState(row["state"]),
        target_qty=float(row["target_qty"]),
        current_qty=float(row["current_qty"]),
        notional_usd=float(row["notional_usd"]),
        filled_qty=float(row["filled_qty"]),
        avg_fill_price=float(row["avg_fill_price"]),
        ib_order_id=row["ib_order_id"],
        example=bool(row["example"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        extra=loads(row["extra_json"]),
    )


class EngineStore:
    def __init__(self, conn: sqlite3.Connection, clock: Clock | None = None) -> None:
        self.conn = conn
        self.clock = clock or SystemClock()
        self._token_lock = threading.RLock()
        self._exec_method_rev = 0
        self._exec_checked_tc = -1
        self._exec_stamp_cache: tuple[int, int, int] = (0, 0, 0)
        self._exec_dicts_cache: tuple[tuple[int, int, int], tuple[dict[str, Any], ...]] | None = None
        self._pair_method_rev = 0
        self._pair_checked_tc = -1
        self._pair_stamp_cache: tuple[int, int, int] = (0, 0, 0)
        self._nav_method_rev = 0
        self._nav_checked_tc = -1
        self._nav_stamp_cache: tuple[int, int, str, float] = (0, 0, "", 0.0)
        self._trader_method_rev = 0
        self._trader_checked_tc = -1
        self._trader_stamp_cache: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._last_live_nav: tuple[str, float, float] | None = None

    def _total_changes(self) -> int:
        try:
            return int(self.conn.total_changes)
        except Exception:
            return -1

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

    @classmethod
    def open(cls, sqlite_path, clock: Clock | None = None) -> EngineStore:
        return cls(init_db(sqlite_path), clock=clock)

    def _now(self) -> str:
        return self.clock.now_utc().isoformat()

    def get_meta(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM engine_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def is_paused(self) -> bool:
        return self.get_meta("paused", "0") == "1"

    def set_paused(self, paused: bool) -> None:
        self.set_meta("paused", "1" if paused else "0")

    def get_draft(self, draft_id: str) -> Draft | None:
        row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        return _row_to_draft(row) if row else None

    def drafts_by_order_id(self, order_id: int) -> list[Draft]:
        """主单号、止盈号、止损号都能对上这张草稿。同一行只算一次。"""
        try:
            rows = self.conn.execute(
                """
                SELECT * FROM drafts
                WHERE ib_order_id = ? OR parent_order_id = ?
                   OR take_profit_order_id = ? OR stop_loss_order_id = ?
                """,
                (order_id, order_id, order_id, order_id),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = self.conn.execute(
                "SELECT * FROM drafts WHERE ib_order_id = ?", (order_id,)
            ).fetchall()
        found: list[Draft] = []
        seen: set[str] = set()
        for row in rows:
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            found.append(_row_to_draft(row))
        return found

    def get_by_idempotency(self, key: str) -> Draft | None:
        row = self.conn.execute("SELECT * FROM drafts WHERE idempotency_key = ?", (key,)).fetchone()
        return _row_to_draft(row) if row else None

    def list_drafts(self) -> list[Draft]:
        rows = self.conn.execute("SELECT * FROM drafts ORDER BY created_at DESC").fetchall()
        return [_row_to_draft(r) for r in rows]

    def draft_counts(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT state, COUNT(*) AS n FROM drafts GROUP BY state").fetchall()
        return {r["state"]: int(r["n"]) for r in rows}

    def pending_drafts(self) -> list[Draft]:
        rows = self.conn.execute(
            "SELECT * FROM drafts WHERE state IN (?, ?) ORDER BY created_at",
            (DraftState.DRAFT.value, DraftState.PENDING_CONFIRM.value),
        ).fetchall()
        return [_row_to_draft(r) for r in rows]

    def claim_for_submit(self, draft_id: str) -> bool:
        """只有仍是待确认时，才能改成正在提交。两条同时来，只有一条成功。"""
        now = self._now()
        with transaction(self.conn):
            cur = self.conn.execute(
                "UPDATE drafts SET state = ?, updated_at = ? WHERE id = ? AND state = ?",
                (DraftState.SUBMITTING.value, now, draft_id, DraftState.PENDING_CONFIRM.value),
            )
            if cur.rowcount != 1:
                return False
            self.conn.execute(
                "INSERT INTO draft_transitions(draft_id, from_state, to_state, at, note) VALUES (?, ?, ?, ?, ?)",
                (draft_id, DraftState.PENDING_CONFIRM.value, DraftState.SUBMITTING.value, now, "claim"),
            )
            return True

    def claim_global_cancel_token(self, token: str, now: datetime) -> str:
        """在锁内原子读取并单次消费一键全撤令牌。"""
        if not token:
            return "缺少或已失效的一键全撤确认令牌，请重新点击确认"
        with self._token_lock:
            raw = self.get_meta("global_cancel_token", "")
            self.set_meta("global_cancel_token", "")
        if not raw:
            return "缺少或已失效的一键全撤确认令牌，请重新点击确认"
        try:
            saved = json.loads(raw)
        except json.JSONDecodeError:
            return "一键全撤令牌无效"
        exp = _parse_ts(str(saved.get("expires_at") or ""))
        if saved.get("token") != token or exp is None or exp <= now:
            return "一键全撤令牌已过期，请重新点击确认"
        return ""

    def release_submit_claim(self, draft_id: str, note: str) -> None:
        draft = self.get_draft(draft_id)
        if draft is None or draft.state != DraftState.SUBMITTING or draft.ib_order_id:
            return
        src = str((draft.extra or {}).get("source") or "").strip().lower()
        if src in {"ticket", "voice_ticket", "ai_preview", "panel"} and note != "whatIf 有警告":
            self.transition(draft_id, DraftState.CANCELLED, note)
            return
        self.transition(draft_id, DraftState.PENDING_CONFIRM, note)

    def recover_stuck_submits(self) -> int:
        """重启时，正在提交但还没有订单号的记录恢复。直连票据自动作废不留幽灵草稿。"""
        rows = self.conn.execute(
            "SELECT id, ib_order_id, extra_json FROM drafts WHERE state = ?",
            (DraftState.SUBMITTING.value,),
        ).fetchall()
        n = 0
        for row in rows:
            if row["ib_order_id"]:
                continue
            extra = loads(row["extra_json"]) if row["extra_json"] else {}
            src = str((extra or {}).get("source") or "").strip().lower()
            target = (
                DraftState.CANCELLED
                if src in {"ticket", "voice_ticket", "ai_preview", "panel"}
                else DraftState.PENDING_CONFIRM
            )
            note = "重启时没有订单号，直连提交自动作废" if target == DraftState.CANCELLED else "重启时没有订单号，回到待确认"
            self.transition(str(row["id"]), target, note)
            n += 1
        return n

    def transition(self, draft_id: str, to: DraftState, note: str = "", **fields: Any) -> Draft:
        with transaction(self.conn):
            return self._transition(draft_id, to, note, **fields)

    def _transition(self, draft_id: str, to: DraftState, note: str = "", **fields: Any) -> Draft:
        row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if row is None:
            raise KeyError(draft_id)
        current = DraftState(row["state"])
        if to == current and to != DraftState.PARTIAL_FILL:
            return _row_to_draft(row)
        allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
        if to not in allowed:
            raise IllegalTransition(f"{current.value} → {to.value} 非法")
        now = self._now()
        sets = ["state = ?", "updated_at = ?"]
        args: list[Any] = [to.value, now]
        for col, val in fields.items():
            sets.append(f"{col} = ?")
            args.append(val)
        args.append(draft_id)
        self.conn.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE id = ?", args)
        self.conn.execute(
            "INSERT INTO draft_transitions(draft_id, from_state, to_state, at, note) VALUES (?, ?, ?, ?, ?)",
            (draft_id, current.value, to.value, now, note),
        )
        updated = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        return _row_to_draft(updated)

    def create_draft(self, intent: OrderIntent) -> tuple[Draft, bool]:
        """按幂等键创建。已存在则返回旧草稿，created=False。"""
        existing = self.get_by_idempotency(intent.idempotency_key)
        if existing is not None:
            return existing, False
        now = self._now()
        draft_id = uuid.uuid4().hex
        with transaction(self.conn):
            try:
                self.conn.execute(
                    """
                    INSERT INTO drafts (
                        id, idempotency_key, strategy_id, rule_id, symbol, con_id, side, qty,
                        order_type, limit_price, reason, state, target_qty, current_qty,
                        notional_usd, example, created_at, updated_at, extra_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        draft_id,
                        intent.idempotency_key,
                        intent.strategy_id,
                        intent.rule_id,
                        intent.symbol,
                        intent.con_id,
                        intent.side,
                        intent.qty,
                        intent.order_type,
                        intent.limit_price,
                        intent.reason,
                        DraftState.DRAFT.value,
                        intent.target_qty,
                        intent.current_qty,
                        intent.notional_usd,
                        1 if intent.example else 0,
                        now,
                        now,
                        dumps(_intent_extra(intent)),
                    ),
                )
                self.conn.execute(
                    "INSERT INTO draft_transitions(draft_id, from_state, to_state, at, note) VALUES (?, ?, ?, ?, ?)",
                    (draft_id, "", DraftState.DRAFT.value, now, "created"),
                )
            except sqlite3.IntegrityError:
                pass
        again = self.get_by_idempotency(intent.idempotency_key)
        assert again is not None
        return again, again.id == draft_id and again.state == DraftState.DRAFT

    def publish_drafts(self) -> list[Draft]:
        published: list[Draft] = []
        for draft in self.pending_drafts():
            if draft.state == DraftState.DRAFT:
                published.append(self.transition(draft.id, DraftState.PENDING_CONFIRM, "publish"))
        return published

    def veto(self, draft_id: str, actor: str) -> Draft:
        return self.transition(draft_id, DraftState.VETOED, f"veto by {actor}")

    def transitions(self, draft_id: str) -> list[dict[str, str]]:
        rows = self.conn.execute(
            "SELECT from_state, to_state, at, note FROM draft_transitions WHERE draft_id = ? ORDER BY id",
            (draft_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def match_open_order(
        self,
        order: ObservedOrder,
        *,
        now: datetime | None = None,
        engine_client_id: int | None = None,
    ) -> Draft | None:
        """先看 orderRef 是否就是草稿号。引擎单还可以按订单号和合约模糊匹配。

        手动单（clientId 不是本引擎）不参与模糊匹配，也不按 orderId 去套草稿。
        orderId 为 0 的网页单如果走进模糊匹配，会把草稿的订单号写成 0。
        不按 symbol 匹配，避免期权和正股同名错配。
        """
        client = DEFAULT_CLIENT_ID if engine_client_id is None else int(engine_client_id)
        manual = is_manual_order(order, client)
        if order.order_ref:
            row = self.conn.execute(
                "SELECT * FROM drafts WHERE id = ? OR idempotency_key = ?",
                (order.order_ref, order.order_ref),
            ).fetchone()
            if row:
                return _row_to_draft(row)
        if manual:
            return None
        if order.ib_order_id:
            row = self.conn.execute("SELECT * FROM drafts WHERE ib_order_id = ?", (order.ib_order_id,)).fetchone()
            if row:
                return _row_to_draft(row)
        observed_at = now or self.clock.now_utc()
        if int(order.con_id or 0) <= 0:
            return None
        side = _normalize_side(order.side)
        candidates = []
        for draft in self.list_drafts():
            if draft.state not in {DraftState.PENDING_CONFIRM, DraftState.SUBMITTED, DraftState.PARTIAL_FILL}:
                continue
            if int(draft.con_id or 0) != int(order.con_id):
                continue
            if _normalize_side(draft.side) != side:
                continue
            if abs(draft.qty - order.qty) > 1e-6:
                continue
            if order.limit_price is not None and abs(draft.limit_price - float(order.limit_price)) > DRAFT_LIMIT_TOLERANCE:
                continue
            if not _within_match_window(draft, observed_at):
                continue
            candidates.append(draft)
        if not candidates:
            return None
        candidates.sort(key=lambda d: d.created_at)
        return candidates[0]

    def open_order_match_zh(
        self,
        order: ObservedOrder,
        *,
        now: datetime | None = None,
        engine_client_id: int | None = None,
    ) -> str:
        draft = self.match_open_order(order, now=now, engine_client_id=engine_client_id)
        if draft is None:
            return "无对应草稿"
        return f"草稿 {draft.id[:8]}"

    def replace_pending_terms(
        self,
        draft_id: str,
        *,
        qty: float,
        limit_price: float,
        notional_usd: float,
        extra: dict[str, Any],
    ) -> Draft:
        """改待确认草稿的数量、限价和金额。不改状态，也不报单。"""
        draft = self.get_draft(draft_id)
        if draft is None:
            raise KeyError(draft_id)
        if draft.state != DraftState.PENDING_CONFIRM:
            raise IllegalTransition(f"{draft.state.value} 不能改草稿字段")
        now = self._now()
        with transaction(self.conn):
            self.conn.execute(
                """
                UPDATE drafts
                   SET qty = ?, limit_price = ?, notional_usd = ?, extra_json = ?, updated_at = ?
                 WHERE id = ?
                """,
                (qty, limit_price, notional_usd, dumps(extra), now, draft_id),
            )
        updated = self.get_draft(draft_id)
        if updated is None:
            raise KeyError(draft_id)
        return updated

    def replace_order_page_fields(
        self,
        draft_id: str,
        *,
        symbol: str,
        con_id: int,
        side: str,
        qty: float,
        order_type: str,
        limit_price: float,
        notional_usd: float,
        extra: dict[str, Any],
    ) -> Draft:
        """下单页改完字段再确认。不改状态，也不报单。"""
        draft = self.get_draft(draft_id)
        if draft is None:
            raise KeyError(draft_id)
        if draft.state != DraftState.PENDING_CONFIRM:
            raise IllegalTransition(f"{draft.state.value} 不能改草稿字段")
        now = self._now()
        with transaction(self.conn):
            self.conn.execute(
                """
                UPDATE drafts
                   SET symbol = ?, con_id = ?, side = ?, qty = ?, order_type = ?,
                       limit_price = ?, notional_usd = ?, extra_json = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    symbol,
                    int(con_id),
                    side,
                    qty,
                    order_type,
                    limit_price,
                    notional_usd,
                    dumps(extra),
                    now,
                    draft_id,
                ),
            )
        updated = self.get_draft(draft_id)
        if updated is None:
            raise KeyError(draft_id)
        return updated

    def set_extra(self, draft_id: str, extra: dict[str, Any]) -> Draft:
        now = self._now()
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE drafts SET extra_json = ?, updated_at = ? WHERE id = ?",
                (dumps(extra), now, draft_id),
            )
        updated = self.get_draft(draft_id)
        if updated is None:
            raise KeyError(draft_id)
        return updated

    def expire_due(self) -> list[Draft]:
        """超过 15 分钟或自己的到期时间，待确认草稿作废。不补发。"""
        from ibkr_engine.trading.confirm_id import confirmation_deadline

        now = self.clock.now_utc()
        expired: list[Draft] = []
        for draft in self.pending_drafts():
            if confirmation_deadline(draft, now) > now:
                continue
            expired.append(self.transition(draft.id, DraftState.EXPIRED, "ttl"))
        return expired

    def snooze(self, draft_id: str, minutes: int) -> Draft:
        draft = self.get_draft(draft_id)
        if draft is None:
            raise KeyError(draft_id)
        if draft.state != DraftState.PENDING_CONFIRM:
            raise IllegalTransition(f"{draft.state.value} 不能延后")
        minutes = int(minutes)
        if minutes < 1 or minutes > 240:
            raise ValueError("延后分钟数只接受 1 到 240")
        from ibkr_engine.constants import CONFIRM_TTL_MIN

        now = self.clock.now_utc()
        created = _parse_ts(draft.created_at) or now
        hard_end = created + timedelta(minutes=CONFIRM_TTL_MIN)
        current = _parse_ts(str((draft.extra or {}).get("expires_at") or "")) or now
        base = current if current > now else now
        new_exp = base + timedelta(minutes=minutes)
        if new_exp > hard_end:
            raise ValueError("不能延过创建后 15 分钟")
        extra = dict(draft.extra or {})
        extra["expires_at"] = new_exp.isoformat()
        extra["snoozed_minutes"] = minutes
        extra["snoozed_at"] = now.isoformat()
        return self.set_extra(draft_id, extra)

    def mark_owner_placed(self, draft_id: str) -> Draft:
        """只改本地标记。状态仍是待确认，直到对账看见 IBKR 里的单。"""
        draft = self.get_draft(draft_id)
        if draft is None:
            raise KeyError(draft_id)
        if draft.state != DraftState.PENDING_CONFIRM:
            raise IllegalTransition(f"{draft.state.value} 不能标记已下单")
        extra = dict(draft.extra or {})
        extra["owner_marked_placed"] = True
        extra["owner_marked_at"] = self.clock.now_utc().isoformat()
        extra["owner_marked_zh"] = "峰哥标记已下单（只改本地状态，以对账看到的挂单为准）"
        return self.set_extra(draft_id, extra)

    def drafts_created_on(self, day_et: str) -> int:
        """规则草稿的当天张数。来源是对话的不计入。"""
        n = 0
        for draft in self.list_drafts():
            source = str((draft.extra or {}).get("source") or "")
            if source in {"chat", "panel"}:
                continue
            created = _parse_ts(draft.created_at)
            if created is None:
                continue
            if created.astimezone(ET).date().isoformat() == day_et:
                n += 1
        return n

    def latest_draft_for_rule(self, rule_id: str) -> Draft | None:
        row = self.conn.execute(
            "SELECT * FROM drafts WHERE rule_id = ? ORDER BY created_at DESC LIMIT 1",
            (rule_id,),
        ).fetchone()
        return _row_to_draft(row) if row else None

    def mark_pending_quotes_stale(self) -> int:
        n = 0
        for draft in self.pending_drafts():
            extra = dict(draft.extra or {})
            if extra.get("quote_stale"):
                continue
            extra["quote_stale"] = True
            extra["quote_stale_zh"] = "行情过期"
            self.set_extra(draft.id, extra)
            n += 1
        return n

    def observe_order(self, order: ObservedOrder, *, engine_client_id: int | None = None) -> Draft | None:
        client = DEFAULT_CLIENT_ID if engine_client_id is None else int(engine_client_id)
        draft = self.match_open_order(order, engine_client_id=client)
        if draft is None:
            return None
        # 手动单只用来显示「对应草稿」。不改草稿状态，也不把订单号写成 0。
        if is_manual_order(order, client):
            return draft
        from ibkr_engine.trading.bracket import CHILD_ROLES, note_observed_leg, read_record

        role = note_observed_leg(self, draft, order)
        if role in CHILD_ROLES:
            # 止盈、止损和主单共用草稿号。不能用子单的订单号盖掉主单，也不能因子单撤了就把整组标成已撤。
            return self.get_draft(draft.id)
        draft = self.get_draft(draft.id) or draft
        order_fields = _live_order_fields(order)
        if role == "parent":
            record = read_record(self.conn, draft)
            parent_id = int(record["parent"]["order_id"]) if record else 0
            if parent_id:
                order_fields["ib_order_id"] = parent_id
        status = (order.status or "").lower()
        cancelled = status in {"cancelled", "canceled", "apicancelled", "inactive"}
        if cancelled and draft.state not in TERMINAL_STATES:
            rej = str(getattr(order, "reject_reason", "") or "").strip()
            if rej:
                cur_extra = dict(draft.extra or {})
                cur_extra["reject_reason"] = rej
                self.set_extra(draft.id, cur_extra)
            return self.transition(
                draft.id,
                DraftState.CANCELLED,
                "observed inactive" if status == "inactive" else "observed cancel",
                **order_fields,
            )
        if draft.state == DraftState.PENDING_CONFIRM:
            draft = self.transition(
                draft.id,
                DraftState.SUBMITTED,
                f"observed ib_order_id={order.ib_order_id}",
                filled_qty=order.filled,
                **order_fields,
            )
        if order.filled + 1e-9 >= draft.qty and draft.state not in TERMINAL_STATES:
            return self.transition(
                draft.id,
                DraftState.FILLED,
                "observed full fill via orderStatus",
                filled_qty=order.filled,
                **order_fields,
            )
        if order.filled > 0 and draft.state == DraftState.SUBMITTED:
            return self.transition(
                draft.id,
                DraftState.PARTIAL_FILL,
                "observed partial via orderStatus",
                filled_qty=order.filled,
                **order_fields,
            )
        if order_fields and draft.ib_order_id != order_fields.get("ib_order_id"):
            if _bracket_id_would_be_clobbered(draft, order_fields.get("ib_order_id")):
                return self.get_draft(draft.id)
            with transaction(self.conn):
                self.conn.execute(
                    "UPDATE drafts SET ib_order_id = ?, updated_at = ? WHERE id = ?",
                    (order_fields["ib_order_id"], self._now(), draft.id),
                )
            return self.get_draft(draft.id)
        return self.get_draft(draft.id)

    def list_observed_executions(self) -> list[sqlite3.Row]:
        return list(self.conn.execute("SELECT * FROM observed_executions").fetchall())

    def observe_execution(
        self,
        ex: ObservedExecution,
        *,
        now: datetime | None = None,
        from_request: bool = False,
    ) -> Draft | None:
        existing = self.conn.execute(
            "SELECT * FROM observed_executions WHERE exec_id = ?", (ex.exec_id,)
        ).fetchone()
        updated: Draft | None = None
        if existing:
            # 同一 execId 再来只补佣金、permId、成交时间，不能把已成交数量再加一遍。
            self._touch_execution(ex, existing)
            kind = "touched"
        else:
            sibling = self._correction_sibling(ex.exec_id)
            if sibling is not None:
                kind = self._apply_correction(ex, sibling)
            else:
                updated = self._insert_new_execution(ex)
                kind = "inserted"
        if now is not None:
            self._sync_fill_notice(ex, now=now, kind=kind, from_request=from_request)
        return updated

    def _draft_for_execution(self, order_id: int) -> tuple[Draft | None, str]:
        """成交只按订单号认草稿。括号单的止盈、止损成交不计入主单已成交数量。"""
        if not order_id:
            return None, ""
        try:
            rows = self.conn.execute(
                """
                SELECT * FROM drafts
                WHERE ib_order_id = ? OR parent_order_id = ?
                   OR take_profit_order_id = ? OR stop_loss_order_id = ?
                """,
                (order_id, order_id, order_id, order_id),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = self.conn.execute(
                "SELECT * FROM drafts WHERE ib_order_id = ?", (order_id,)
            ).fetchall()
        unique: list[sqlite3.Row] = []
        seen: set[str] = set()
        for row in rows:
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            unique.append(row)
        if len(unique) != 1:
            return None, ""
        draft = _row_to_draft(unique[0])
        from ibkr_engine.trading.bracket import role_of_order_id

        return draft, role_of_order_id(self.conn, draft, int(order_id))

    def _insert_new_execution(self, ex: ObservedExecution) -> Draft | None:
        draft, role = self._draft_for_execution(int(ex.ib_order_id or 0))
        if draft is not None and role in {"take_profit", "stop_loss"}:
            self._insert_execution(ex, draft.id)
            return None
        updated = None
        if draft is not None:
            keep_id = int(draft.ib_order_id or ex.ib_order_id or 0) or None
            if draft.state == DraftState.PENDING_CONFIRM:
                draft = self.transition(
                    draft.id, DraftState.SUBMITTED, f"exec {ex.exec_id} first seen", ib_order_id=keep_id
                )
            prev_qty = draft.filled_qty
            prev_avg = draft.avg_fill_price
            new_qty = prev_qty + ex.qty
            new_avg = ((prev_avg * prev_qty) + (ex.price * ex.qty)) / new_qty if new_qty else 0.0
            note = f"exec {ex.exec_id} {ex.qty}@{ex.price}"
            dest = DraftState.FILLED if new_qty + 1e-9 >= draft.qty else DraftState.PARTIAL_FILL
            updated = self.transition(
                draft.id,
                dest,
                note,
                filled_qty=new_qty,
                avg_fill_price=new_avg,
                ib_order_id=keep_id,
            )
        self._insert_execution(ex, None if draft is None else draft.id)
        return updated

    def _correction_sibling(self, exec_id: str) -> sqlite3.Row | None:
        """同一笔成交的更正（末尾 .01 / .02）。没有这种后缀就不扫表。"""
        if correction_seq(exec_id) <= 0:
            return None
        family = exec_family(exec_id)
        best: sqlite3.Row | None = None
        best_rank = -1
        rows = self.conn.execute("SELECT * FROM observed_executions").fetchall()
        for row in rows:
            other = str(row["exec_id"])
            if other == exec_id or exec_family(other) != family:
                continue
            rank = correction_seq(other)
            if rank > best_rank:
                best = row
                best_rank = rank
        return best

    def _apply_correction(self, ex: ObservedExecution, sibling: sqlite3.Row) -> str:
        incoming = correction_seq(ex.exec_id)
        prior = correction_seq(str(sibling["exec_id"]))
        if incoming >= prior:
            self._supersede_execution(str(sibling["exec_id"]), ex)
            return "corrected"
        # 旧的更正晚到：不把价格和数量改回去，只补还没有的佣金。
        self._fill_missing_commission(ex, sibling)
        return "older"

    def _fill_missing_commission(self, ex: ObservedExecution, existing: sqlite3.Row) -> None:
        sets: list[str] = []
        params: list[Any] = []
        if getattr(ex, "commission", None) is not None and existing["commission"] is None:
            sets.append("commission = ?")
            params.append(ex.commission)
        if getattr(ex, "realized_pnl", None) is not None and existing["realized_pnl"] is None:
            sets.append("realized_pnl = ?")
            params.append(ex.realized_pnl)
        if getattr(ex, "currency", "") and not existing["currency"]:
            sets.append("currency = ?")
            params.append(ex.currency)
        if not sets:
            return
        params.append(str(existing["exec_id"]))
        with transaction(self.conn):
            self.conn.execute(
                f"UPDATE observed_executions SET {', '.join(sets)} WHERE exec_id = ?",
                params,
            )
        self._exec_method_rev += 1

    def _supersede_execution(self, old_id: str, ex: ObservedExecution) -> None:
        sets = ["exec_id = ?", "qty = ?", "price = ?"]
        params: list[Any] = [ex.exec_id, float(ex.qty or 0), float(ex.price or 0)]

        def put(column: str, value: Any) -> None:
            sets.append(f"{column} = ?")
            params.append(value)

        if ex.symbol:
            put("symbol", ex.symbol)
        if ex.side:
            put("side", ex.side)
        if getattr(ex, "commission", None) is not None:
            put("commission", ex.commission)
        if getattr(ex, "realized_pnl", None) is not None:
            put("realized_pnl", ex.realized_pnl)
        if getattr(ex, "currency", ""):
            put("currency", ex.currency)
        if getattr(ex, "exchange", ""):
            put("exchange", ex.exchange)
        stamped = exec_time_iso(ex.time)
        if stamped:
            put("exec_time", stamped)
        if int(getattr(ex, "perm_id", 0) or 0) > 0:
            put("perm_id", int(ex.perm_id))
        if getattr(ex, "client_known", True):
            put("client_id", int(getattr(ex, "client_id", 0) or 0))
            put("client_known", 1)
        if int(ex.ib_order_id or 0) > 0:
            put("ib_order_id", int(ex.ib_order_id))
        params.append(old_id)
        with transaction(self.conn):
            self.conn.execute(
                f"UPDATE observed_executions SET {', '.join(sets)} WHERE exec_id = ?",
                params,
            )
        self._exec_method_rev += 1

    def list_alarm_notices(self) -> list[sqlite3.Row]:
        return list(
            self.conn.execute(
                "SELECT * FROM alarm_notices WHERE dismissed_occurrence < occurrence "
                "ORDER BY active DESC, updated_at DESC, alarm_key"
            ).fetchall()
        )

    def sync_alarm_notices(self, active: list[dict], retire: list[str] | None = None) -> None:
        """按当前仍在发生的告警更新。retire 里的钥匙直接关掉，不再留在列表里。

        保证金档位换了或恢复正常时，旧档也走 retire：横幅以前会自己消失。
        断线消息不在 retire 里，重连后还留在列表里，直到峰哥关掉。
        """
        now = self._now()
        retire_set = {str(key) for key in (retire or []) if key}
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
                if (not was_active) and dismissed >= occurrence:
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

    def _execution_tuple(self, ex: ObservedExecution, draft_id: str | None) -> tuple:
        when = ex.time
        if isinstance(when, datetime):
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            exec_time = when.astimezone(timezone.utc).isoformat()
        else:
            exec_time = ""
        account = str(getattr(ex, "account", "") or "")
        if account and "***" not in account:
            account = mask_account(account)
        return (
            ex.exec_id,
            ex.ib_order_id,
            draft_id,
            ex.symbol,
            ex.side,
            ex.qty,
            ex.price,
            self._now(),
            int(getattr(ex, "perm_id", 0) or 0),
            int(getattr(ex, "client_id", 0) or 0),
            str(getattr(ex, "exchange", "") or ""),
            account,
            getattr(ex, "commission", None),
            getattr(ex, "realized_pnl", None),
            str(getattr(ex, "currency", "") or ""),
            float(getattr(ex, "multiplier", 1) or 1),
            str(getattr(ex, "sec_type", "") or ""),
            str(getattr(ex, "order_ref", "") or ""),
            exec_time,
            1 if getattr(ex, "client_known", True) else 0,
            int(getattr(ex, "con_id", 0) or 0),
            str(getattr(ex, "contract_desc", "") or ""),
            float(getattr(ex, "fx_rate_to_base", 1.0) or 1.0),
            str(getattr(ex, "trade_date", "") or ""),
        )

    def _insert_execution(self, ex: ObservedExecution, draft_id: str | None) -> None:
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO observed_executions("
                "exec_id, ib_order_id, draft_id, symbol, side, qty, price, at, perm_id, client_id, "
                "exchange, account_masked, commission, realized_pnl, currency, multiplier, sec_type, "
                "order_ref, exec_time, client_known, con_id, contract_desc, fx_rate_to_base, trade_date"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                self._execution_tuple(ex, draft_id),
            )
        if cur.rowcount:
            self._exec_method_rev += 1

    def _touch_execution(
        self,
        ex: ObservedExecution,
        existing: sqlite3.Row,
        where_id: str | None = None,
    ) -> None:
        sets: list[str] = []
        params: list[Any] = []

        def put_if_changed(column: str, value: Any) -> None:
            if existing[column] == value:
                return
            sets.append(f"{column} = ?")
            params.append(value)

        if getattr(ex, "commission", None) is not None:
            put_if_changed("commission", ex.commission)
        if getattr(ex, "realized_pnl", None) is not None:
            put_if_changed("realized_pnl", ex.realized_pnl)
        if getattr(ex, "exchange", ""):
            put_if_changed("exchange", ex.exchange)
        account = str(getattr(ex, "account", "") or "")
        if account:
            if "***" not in account:
                account = mask_account(account)
            put_if_changed("account_masked", account)
        if getattr(ex, "currency", ""):
            put_if_changed("currency", ex.currency)
        if getattr(ex, "sec_type", ""):
            put_if_changed("sec_type", ex.sec_type)
        ref_in = str(getattr(ex, "order_ref", "") or "")
        if ref_in and (ref_in != "flex" or not (existing["order_ref"] or "")):
            put_if_changed("order_ref", ref_in)
        mult = float(getattr(ex, "multiplier", 1) or 1)
        if mult != 1:
            put_if_changed("multiplier", mult)
        when = ex.time
        if isinstance(when, datetime) and not (existing["exec_time"] or ""):
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            put_if_changed("exec_time", when.astimezone(timezone.utc).isoformat())
        if int(getattr(ex, "perm_id", 0) or 0) > 0:
            put_if_changed("perm_id", int(ex.perm_id))
        if getattr(ex, "client_known", True):
            put_if_changed("client_id", int(getattr(ex, "client_id", 0) or 0))
            put_if_changed("client_known", 1)
        if int(ex.ib_order_id or 0) > 0 and not int(existing["ib_order_id"] or 0):
            put_if_changed("ib_order_id", int(ex.ib_order_id))
        if int(getattr(ex, "con_id", 0) or 0) > 0:
            put_if_changed("con_id", int(ex.con_id))
        if getattr(ex, "contract_desc", ""):
            put_if_changed("contract_desc", str(ex.contract_desc))
        fx_in = float(getattr(ex, "fx_rate_to_base", 1.0) or 1.0)
        if fx_in > 0 and abs(fx_in - 1.0) > 1e-9:
            try:
                cur_fx = float(existing["fx_rate_to_base"] or 1.0)
            except Exception:
                cur_fx = 1.0
            if abs(cur_fx - fx_in) > 1e-9:
                sets.append("fx_rate_to_base = ?")
                params.append(fx_in)
        td_in = str(getattr(ex, "trade_date", "") or "").strip()
        if td_in:
            try:
                cur_td = str(existing["trade_date"] or "")
            except Exception:
                cur_td = ""
            if cur_td != td_in:
                sets.append("trade_date = ?")
                params.append(td_in)
        if not sets:
            return
        params.append(where_id or ex.exec_id)
        with transaction(self.conn):
            self.conn.execute(
                f"UPDATE observed_executions SET {', '.join(sets)} WHERE exec_id = ?",
                params,
            )
        self._exec_method_rev += 1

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

    def audit(self, actor: str, action: str, detail: str = "", ip: str = "") -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO panel_audit(at, actor, action, detail, ip) VALUES (?, ?, ?, ?, ?)",
                (self._now(), actor, action, detail, ip),
            )

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT at, actor, action, detail, ip FROM panel_audit ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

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
        return {str(r["exec_id"]): str(r["trader_id"]) for r in rows if r["trader_id"] in {"partner", "me"}}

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
            elif tid in {"partner", "me"}:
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


def _bracket_id_would_be_clobbered(draft: Draft, new_id: Any) -> bool:
    """子单回报不能把草稿上的主单号写成止盈或止损的订单号。"""
    from ibkr_engine.trading.bracket import is_bracket_draft

    if not is_bracket_draft(draft):
        return False
    try:
        incoming = int(new_id or 0)
    except (TypeError, ValueError):
        return False
    if incoming <= 0:
        return False
    extra = draft.extra or {}
    children: set[int] = set()
    for item in extra.get("child_order_ids") or []:
        try:
            number = int(item or 0)
        except (TypeError, ValueError):
            continue
        if number > 0:
            children.add(number)
    raw = extra.get("bracket_ids")
    parent = 0
    if isinstance(raw, dict):
        for role, bucket in (("take_profit", children), ("stop_loss", children)):
            item = raw.get(role)
            if isinstance(item, dict):
                try:
                    number = int(item.get("order_id") or 0)
                except (TypeError, ValueError):
                    number = 0
                if number > 0:
                    bucket.add(number)
        item = raw.get("parent")
        if isinstance(item, dict):
            try:
                parent = int(item.get("order_id") or 0)
            except (TypeError, ValueError):
                parent = 0
    if incoming in children:
        return True
    if parent and incoming != parent:
        return True
    return False


def _live_order_fields(order: ObservedOrder) -> dict[str, Any]:
    """orderId 为 0 的手动单不能写进草稿。"""
    if int(order.ib_order_id or 0) <= 0:
        return {}
    return {"ib_order_id": int(order.ib_order_id)}


def _parse_ts(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _within_match_window(draft: Draft, now: datetime) -> bool:
    created = _parse_ts(draft.created_at)
    if created is None:
        return False
    moment = _parse_ts(now.isoformat()) or now
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    expires = _parse_ts(str((draft.extra or {}).get("expires_at") or ""))
    if expires is None:
        expires = created + timedelta(hours=24)
    return created - timedelta(seconds=5) <= moment <= expires + timedelta(seconds=5)


def _intent_extra(intent: OrderIntent) -> dict[str, Any]:
    extra = dict(intent.extra or {})
    extra.setdefault("tif", intent.tif)
    extra.setdefault("outside_rth", intent.outside_rth)
    extra.setdefault("sec_type", intent.sec_type)
    extra.setdefault("expires_at", intent.expires_at)
    extra.setdefault("multiplier", intent.multiplier)
    extra.setdefault("expiry", intent.expiry)
    extra.setdefault("strike", intent.strike)
    extra.setdefault("right", intent.right)
    return extra


def _normalize_side(side: str) -> str:
    s = (side or "").upper()
    if s in {"BOT", "BUY"}:
        return "BUY"
    if s in {"SLD", "SELL"}:
        return "SELL"
    return s
