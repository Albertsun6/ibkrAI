"""合天主引擎票据、改撤预览、期权链与归档门面 Mixin（从 runtime.py 抽离）。"""

from __future__ import annotations

from ibkr_engine.engine_snapshot import _draft


class EngineTicketFacadeMixin:
    """委托 engine_order_ticket / order_action_preview / engine_option_chain / engine_options_range 的薄门面。"""

    def order_form_public(self, draft_id: str) -> dict | None:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_form_public(self, draft_id, _draft)

    def order_ticket_status(self) -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_status(self)

    def _ticket_position(
        self,
        symbol: str,
        *,
        sec_type: str = "STK",
        expiry: str = "",
        strike: float = 0.0,
        right: str = "",
        con_id: int = 0,
    ):
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.ticket_position(
            self,
            symbol,
            sec_type=sec_type,
            expiry=expiry,
            strike=strike,
            right=right,
            con_id=con_id,
        )

    def _resolve_stock_con_id_for_cond(self, symbol: str) -> tuple[int, str]:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.resolve_stock_con_id_for_cond(self, symbol)

    def _prepare_order_ticket(self, raw: dict):
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.prepare_order_ticket(self, raw)

    def order_ticket_context(
        self,
        symbol: str,
        *,
        sec_type: str = "STK",
        expiry: str = "",
        strike: float = 0.0,
        right: str = "",
        con_id: int = 0,
        one_shot: bool = False,
    ) -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_context(
            self,
            symbol,
            sec_type=sec_type,
            expiry=expiry,
            strike=strike,
            right=right,
            con_id=con_id,
            one_shot=one_shot,
        )

    def order_ticket_preview(
        self,
        raw: dict,
        *,
        ai_initiated: bool = False,
        ai_run_id: str = "",
        draft_id: str = "",
        require_realtime_bbo: bool = False,
        replace_ai_run: bool = False,
        replace_preview_id: str = "",
    ) -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_preview(
            self,
            raw,
            ai_initiated=ai_initiated,
            ai_run_id=ai_run_id,
            draft_id=draft_id,
            require_realtime_bbo=require_realtime_bbo,
            replace_ai_run=replace_ai_run,
            replace_preview_id=replace_preview_id,
        )

    def order_preview_public(self, preview_id: str) -> dict | None:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_preview_public(self, preview_id)

    def dismiss_order_preview(self, preview_id: str) -> bool:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.dismiss_order_preview(self, preview_id)

    def order_action_preview(
        self,
        raw: dict,
        *,
        ai_initiated: bool = False,
        ai_run_id: str = "",
    ) -> dict:
        from ibkr_engine import order_action_preview as _oap
        return _oap.create_order_action_preview(self, raw, ai_initiated=ai_initiated, ai_run_id=ai_run_id)

    def order_action_preview_public(self, preview_id: str, *, actor: str = "") -> dict | None:
        from ibkr_engine import order_action_preview as _oap
        return _oap.order_action_preview_public(self, preview_id, actor=actor)

    def dismiss_order_action_preview(self, preview_id: str, *, actor: str = "") -> bool:
        from ibkr_engine import order_action_preview as _oap
        return _oap.dismiss_order_action_preview(self, preview_id, actor=actor)

    def commit_order_action_preview(
        self,
        preview_id: str,
        *,
        actor: str,
        confirmed: bool,
    ) -> dict:
        from ibkr_engine import order_action_preview as _oap
        return _oap.commit_order_action_preview(self, preview_id, actor=actor, confirmed=confirmed)

    def order_ticket_commit(
        self,
        raw: dict,
        *,
        actor: str,
        confirmed: bool,
        ack_over_limit: bool = False,
        ack_warnings: bool = False,
        client_nonce: str = "",
        preview_id: str = "",
        ai_initiated: bool = False,
    ) -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_commit(
            self,
            raw,
            actor=actor,
            confirmed=confirmed,
            ack_over_limit=ack_over_limit,
            ack_warnings=ack_warnings,
            client_nonce=client_nonce,
            preview_id=preview_id,
            ai_initiated=ai_initiated,
        )

    def _write_ticket_draft(self, prepared, *, skip_whatif: bool = True, client_nonce: str = ""):
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.write_ticket_draft(self, prepared, skip_whatif=skip_whatif, client_nonce=client_nonce)

    def order_ticket_whatif(self, raw: dict, *, actor: str = "panel") -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_whatif(self, raw, actor=actor)

    def option_chain_view(
        self,
        symbol: str,
        expiry: str = "",
        *,
        center_strike: float = 0.0,
        owner: str = "",
        takeover: bool = True,
        strict_expiry: bool = False,
        window: int = 16,
        one_shot: bool = False,
    ) -> dict:
        from ibkr_engine import engine_option_chain as _eoc
        return _eoc.option_chain_view(
            self,
            symbol,
            expiry=expiry,
            center_strike=center_strike,
            owner=owner,
            takeover=takeover,
            strict_expiry=strict_expiry,
            window=window,
            one_shot=one_shot,
        )

    def release_option_chain(self, owner: str = "") -> dict:
        from ibkr_engine import engine_option_chain as _eoc
        return _eoc.release_option_chain(self, owner=owner)

    def sync_option_chain_viewport(
        self,
        *,
        tab_id: str,
        symbol: str,
        expiry: str = "",
        center_strike: float = 0.0,
        window: int = 10,
        takeover: bool = True,
    ) -> dict:
        from ibkr_engine import engine_option_chain as _eoc
        return _eoc.sync_option_chain_viewport(
            self,
            tab_id=tab_id,
            symbol=symbol,
            expiry=expiry,
            center_strike=center_strike,
            window=window,
            takeover=takeover,
        )

    def build_option_chain_push(
        self,
        *,
        tab_id: str,
        symbol: str,
        expiry: str = "",
        center_strike: float = 0.0,
        window: int = 10,
    ) -> dict | None:
        from ibkr_engine import engine_option_chain as _eoc
        return _eoc.build_option_chain_push(
            self,
            tab_id=tab_id,
            symbol=symbol,
            expiry=expiry,
            center_strike=center_strike,
            window=window,
        )

    def order_history(self, *, perm_id: int = 0, ib_order_id: int = 0, draft_id: str = "", symbol: str = "") -> dict:
        from ibkr_engine.order_history_store import query_order_history

        return query_order_history(
            self.store.conn,
            perm_id=perm_id,
            ib_order_id=ib_order_id,
            draft_id=draft_id,
            symbol=symbol,
        )

    def orders_archive(self, *, symbol: str = "", status: str = "", source: str = "", limit: int = 200) -> dict:
        from ibkr_engine.order_history_store import query_orders_archive
        from ibkr_engine.row_numbers import number_orders

        broker_completed = (
            self.broker.completed_orders()
            if self.broker.is_connected() and hasattr(self.broker, "completed_orders")
            else None
        )
        rows = query_orders_archive(
            self.store.conn,
            symbol=symbol,
            status=status,
            source=source,
            limit=limit,
            broker_completed=broker_completed,
            engine_client_id=int(getattr(self.cfg, "ib_client_id", 0) or 0),
        )
        number_orders(self.store, rows, oldest_last=True)
        return {"ok": True, "rows": rows}

    def orders_archive_csv(self, *, symbol: str = "", status: str = "", source: str = "", limit: int = 500) -> str:
        from ibkr_engine.order_history_store import render_orders_archive_csv

        data = self.orders_archive(symbol=symbol, status=status, source=source, limit=limit)
        return render_orders_archive_csv(list(data.get("rows") or []))

    def issue_global_cancel_token(self) -> str:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.issue_global_cancel_token(self)

    def confirm_global_cancel(self, token: str, *, actor: str = "panel", channel: str = "panel") -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.confirm_global_cancel(self, token, actor=actor, channel=channel)

    def parse_voice_order_ticket(self, text: str, *, default_symbol: str = "") -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.parse_voice_order_ticket(self, text, default_symbol=default_symbol)

    def analyze_intraday_option_range(self, raw: dict) -> dict:
        from ibkr_engine import engine_options_range as _eor
        return _eor.analyze_intraday_option_range(self, raw)

    def preview_range_order(self, raw: dict, *, ai_initiated: bool = False, ai_run_id: str = "") -> dict:
        from ibkr_engine import engine_options_range as _eor
        return _eor.preview_range_order(self, raw, ai_initiated=ai_initiated, ai_run_id=ai_run_id)
