"""EngineStore 成交回报观察、更正单去重与佣金回填 Mixin（从 state_machine.py 拆离）。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from ibkr_engine.constants import ALLOWED_TRANSITIONS, DraftState, TERMINAL_STATES
from ibkr_engine.db import transaction
from ibkr_engine.fill_notices import correction_seq, exec_family, exec_time_iso
from ibkr_engine.models import Draft, ObservedExecution, mask_account


class EngineExecutionsMixin:
    """成交回报落库、同单更正覆盖、佣金补齐与草稿成交状态推进。"""

    def list_observed_executions(self) -> list[sqlite3.Row]:
        return list(self.conn.execute("SELECT * FROM observed_executions").fetchall())

    def list_unconfirmed_executions(self) -> list[sqlite3.Row]:
        """尚未被 Flex 对账单确认的实时成交。换汇不进 Flex 成交导入，不算。"""
        return list(
            self.conn.execute(
                "SELECT * FROM observed_executions WHERE trade_date = '' AND LOWER(order_ref) != 'flex' AND sec_type != 'CASH'"
            ).fetchall()
        )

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
        draft = self._row_to_draft(unique[0])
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
        moved_owner = False
        with transaction(self.conn):
            self.conn.execute(
                f"UPDATE observed_executions SET {', '.join(sets)} WHERE exec_id = ?",
                params,
            )
            if hasattr(self, "_migrate_superseded_exec_owner_in_tx"):
                moved_owner = bool(self._migrate_superseded_exec_owner_in_tx(old_id, ex.exec_id))
        self._exec_method_rev += 1
        if moved_owner and hasattr(self, "_bump_ledger_rev"):
            self._bump_ledger_rev()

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
            if (int(getattr(ex, "perm_id", 0) or 0) > 0 or int(ex.ib_order_id or 0) > 0) and hasattr(self, "_inherit_sibling_order_owner"):
                self._inherit_sibling_order_owner(ex.exec_id)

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

        from_flex = str(getattr(ex, "order_ref", "") or "") == "flex"
        locked = bool(existing["trade_date"]) and not from_flex  # Flex 已确认：Gateway 重发只补空，不改佣金与盈亏
        for column in ("commission", "realized_pnl"):
            value = getattr(ex, column, None)
            if value is not None and not (locked and existing[column] is not None):
                put_if_changed(column, value)
        overridden: dict[str, list[float]] = {}
        if from_flex:
            old_sym = str(existing["symbol"] or "")
            if ex.sec_type == "OPT" and ex.symbol != old_sym.replace(" ", ""):  # 旧行存的是合约长代码；BRK B 不改成 BRKB
                put_if_changed("symbol", ex.symbol)
            for column in ("qty", "price"):
                value = float(getattr(ex, column) or 0)
                if (value > 0 or column == "price") and abs(value - float(existing[column] or 0)) > 1e-6:
                    overridden[column] = [float(existing[column] or 0), value]
                    put_if_changed(column, value)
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
            # 对账单的汇率为准；Gateway 给的只补还没有汇率的
            if abs(cur_fx - fx_in) > 1e-9 and (from_flex or cur_fx == 1.0):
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
            if "symbol = ?" in sets:
                self.conn.execute("UPDATE manual_match_groups SET symbol = ? WHERE symbol = ?", (ex.symbol, old_sym))
        self._exec_method_rev += 1
        if overridden:
            self.audit("system", "flex_override_execution", {"exec_id": ex.exec_id, "symbol": ex.symbol, **overridden})
        if int(getattr(ex, "perm_id", 0) or 0) > 0 and not int(existing["perm_id"] or 0) and hasattr(self, "_inherit_sibling_order_owner"):
            self._inherit_sibling_order_owner(where_id or ex.exec_id)
