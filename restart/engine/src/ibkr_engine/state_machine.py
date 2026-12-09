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
from ibkr_engine.store_ledger_reports import EngineLedgerReportsMixin
from ibkr_engine.store_notices_events import EngineNoticesEventsMixin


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


class EngineStore(EngineNoticesEventsMixin, EngineLedgerReportsMixin):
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

    def record_pending_order_id(self, draft_id: str, order_id: int) -> None:
        """Write-Ahead：在 placeOrder 发送前先行持久化即将使用的 ib_order_id。"""
        oid = int(order_id or 0)
        if oid <= 0:
            return
        now = self._now()
        with transaction(self.conn):
            self.conn.execute(
                "UPDATE drafts SET ib_order_id = ?, updated_at = ? WHERE id = ? AND state = ? AND ib_order_id IS NULL",
                (oid, now, draft_id, DraftState.SUBMITTING.value),
            )

    def release_submit_claim(self, draft_id: str, note: str, *, clear_oid: int | None = None) -> None:
        draft = self.get_draft(draft_id)
        if draft is None or draft.state != DraftState.SUBMITTING:
            return
        if draft.ib_order_id:
            if clear_oid is None or int(draft.ib_order_id) != int(clear_oid):
                return
            with transaction(self.conn):
                self.conn.execute(
                    "UPDATE drafts SET ib_order_id = NULL, updated_at = ? WHERE id = ? AND state = ?",
                    (self._now(), draft_id, DraftState.SUBMITTING.value),
                )
        src = str((draft.extra or {}).get("source") or "").strip().lower()
        if src in {"ticket", "voice_ticket", "ai_preview", "panel"} and note != "whatIf 有警告":
            self.transition(draft_id, DraftState.CANCELLED, note)
            return
        self.transition(draft_id, DraftState.PENDING_CONFIRM, note)

    def recover_stuck_submits(self) -> int:
        """重启时恢复处于 SUBMITTING 的记录：已有订单号转 SUBMITTED 待对账，无单号直连作废。"""
        rows = self.conn.execute(
            "SELECT id, ib_order_id, extra_json FROM drafts WHERE state = ?",
            (DraftState.SUBMITTING.value,),
        ).fetchall()
        n = 0
        for row in rows:
            extra = loads(row["extra_json"]) if row["extra_json"] else {}
            if row["ib_order_id"]:
                oid = int(row["ib_order_id"])
                upd_extra = dict(extra or {})
                upd_extra["reconcile_required"] = True
                self.set_extra(str(row["id"]), upd_extra)
                self.transition(
                    str(row["id"]),
                    DraftState.SUBMITTED,
                    "重启恢复时已有 ib_order_id，转已报待对账",
                    ib_order_id=oid,
                )
                n += 1
                continue
            # 若重启前已 Write-Ahead 登记了任意腿单号，禁止作废为 CANCELLED（防券商侧孤儿活单），转为 SUBMITTED 待对账
            reg_ids: list[int] = []
            b_ids = extra.get("bracket_ids") if isinstance(extra, dict) else None
            if isinstance(b_ids, dict):
                for r in ("parent", "take_profit", "stop_loss"):
                    oid = int(((b_ids.get(r) or {}).get("order_id")) or 0)
                    if oid > 0:
                        reg_ids.append(oid)
            for cid in (extra.get("child_order_ids") or []) if isinstance(extra, dict) else []:
                try:
                    cid_i = int(cid or 0)
                    if cid_i > 0 and cid_i not in reg_ids:
                        reg_ids.append(cid_i)
                except (TypeError, ValueError):
                    pass
            if reg_ids:
                upd_extra = dict(extra or {})
                upd_extra["reconcile_required"] = True
                self.set_extra(str(row["id"]), upd_extra)
                self.transition(
                    str(row["id"]),
                    DraftState.SUBMITTED,
                    "重启时已登记腿单号，转已报待对账（防孤儿活单）",
                    ib_order_id=reg_ids[0],
                )
                n += 1
                continue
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
            matched = self.drafts_by_order_id(int(order.ib_order_id))
            if matched:
                return matched[0]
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

    def set_draft_qty(self, draft_id: str, qty: float, notional_usd: float) -> Draft:
        with transaction(self.conn):
            self.conn.execute("UPDATE drafts SET qty = ?, notional_usd = ?, updated_at = ? WHERE id = ?", (float(qty), float(notional_usd), self._now(), draft_id))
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
        from ibkr_engine.trading.bracket import CHILD_ROLES, note_observed_leg, read_record, reconcile_oca_pair_state

        role = note_observed_leg(self, draft, order)
        if role in CHILD_ROLES:
            if bool((draft.extra or {}).get("oca_pair")):
                return reconcile_oca_pair_state(self, self.get_draft(draft.id) or draft, last_order=order)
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
        if draft.state in {DraftState.PENDING_CONFIRM, DraftState.SUBMITTING}:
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
        engine_client_id: int | None = None,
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
                updated = self._insert_new_execution(ex, engine_client_id=engine_client_id)
                kind = "inserted"
        if now is not None:
            self._sync_fill_notice(ex, now=now, kind=kind, from_request=from_request)
        return updated

    def _draft_for_execution(
        self,
        order_id: int,
        *,
        exec_client_id: int = 0,
        client_known: bool = False,
        engine_client_id: int | None = None,
    ) -> tuple[Draft | None, str]:
        """成交按订单号与引擎 client_id 认草稿。异源 clientId 与子腿成交绝不污染主单。"""
        if not order_id:
            return None, ""
        if engine_client_id is not None and client_known and int(exec_client_id or 0) != int(engine_client_id):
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

    def _insert_new_execution(
        self,
        ex: ObservedExecution,
        *,
        engine_client_id: int | None = None,
    ) -> Draft | None:
        draft, role = self._draft_for_execution(
            int(ex.ib_order_id or 0),
            exec_client_id=int(getattr(ex, "client_id", 0) or 0),
            client_known=bool(getattr(ex, "client_known", False)),
            engine_client_id=engine_client_id,
        )
        if draft is not None and role in {"take_profit", "stop_loss"}:
            self._insert_execution(ex, draft.id)
            if bool((draft.extra or {}).get("oca_pair")):
                from ibkr_engine.trading.bracket import reconcile_oca_pair_state

                return reconcile_oca_pair_state(self, self.get_draft(draft.id) or draft)
            return None
        self._insert_execution(ex, None if draft is None else draft.id)
        if draft is None:
            return None
        keep_id = int(draft.ib_order_id or ex.ib_order_id or 0) or None
        if draft.state in {DraftState.PENDING_CONFIRM, DraftState.SUBMITTING}:
            draft = self.transition(
                draft.id, DraftState.SUBMITTED, f"exec {ex.exec_id} first seen", ib_order_id=keep_id
            )
        target_oid = int(keep_id or 0)
        agg = self.conn.execute(
            """
            SELECT COALESCE(SUM(qty), 0) AS sq, COALESCE(SUM(qty * price), 0) AS notional
            FROM observed_executions
            WHERE draft_id = ? AND (? = 0 OR ib_order_id = ?)
            """,
            (draft.id, target_oid, target_oid),
        ).fetchone()
        agg_qty = float(agg["sq"] or 0.0) if agg else 0.0
        agg_notional = float(agg["notional"] or 0.0) if agg else 0.0
        new_qty = max(float(draft.filled_qty or 0.0), agg_qty)
        new_avg = (agg_notional / agg_qty) if agg_qty > 0 else float(ex.price or draft.avg_fill_price or 0.0)
        if draft.state in TERMINAL_STATES:
            if new_qty > float(draft.filled_qty or 0.0) + 1e-9 or (
                new_avg > 0 and abs(new_avg - float(draft.avg_fill_price or 0.0)) > 1e-6
            ):
                with transaction(self.conn):
                    self.conn.execute(
                        "UPDATE drafts SET filled_qty = ?, avg_fill_price = ?, updated_at = ? WHERE id = ?",
                        (new_qty, new_avg, self._now(), draft.id),
                    )
            return self.get_draft(draft.id)
        note = f"exec {ex.exec_id} {ex.qty}@{ex.price}"
        dest = DraftState.FILLED if new_qty + 1e-9 >= draft.qty else DraftState.PARTIAL_FILL
        if dest not in ALLOWED_TRANSITIONS.get(draft.state, frozenset()):
            return self.get_draft(draft.id)
        return self.transition(
            draft.id,
            dest,
            note,
            filled_qty=new_qty,
            avg_fill_price=new_avg,
            ib_order_id=keep_id,
        )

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
