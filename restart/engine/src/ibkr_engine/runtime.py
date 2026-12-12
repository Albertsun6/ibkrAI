"""合天主引擎运行时：连接守护、风控状态机、快照与下单安全编排。"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import date, timedelta
from pathlib import Path

from ibkr_engine.analytics import (
    cushion_threshold_phrase,
    daily_pnl_pct,
    daily_report_markdown,
    greeks_summary,
    historical_periods,
    max_drawdown,
    nav_svg_points,
    severity_band,
    sharpe_ratio,
)
from ibkr_engine.clock import Clock, SystemClock
from ibkr_engine.company_names import cached_company_names
from ibkr_engine.config import EngineConfig
from ibkr_engine.constants import (
    EVENT_API_ALARM,
    EVENT_CIRCUIT,
    EVENT_CLIENTID_IN_USE,
    EVENT_CONNECTIVITY,
    EVENT_DISCONNECT,
    EVENT_DRAFT_CANCELLED,
    EVENT_DRAFT_EXPIRED,
    EVENT_DRAFT_FILLED,
    EVENT_DRAFT_MATCHED,
    EVENT_DRAFT_PARTIAL,
    EVENT_DRAFT_PENDING,
    EVENT_DRAFT_REJECTED,
    EVENT_DRAFT_SUBMITTED,
    EVENT_DRAFT_WARNING,
    EVENT_GATEWAY_FROZEN,
    EVENT_MARGIN_CUSHION,
    EVENT_OPTION_EXPIRY,
    EVENT_PAUSED,
    EVENT_RECONNECT,
    EVENT_RESUMED,
    EVENT_RISK_GATE,
    EVENT_TRADE_ALERT,
    EVENT_VETOED,
    GREEKS_INSUFFICIENT,
    NAV_INSUFFICIENT,
    OPEN_ORDERS_REFRESH_GAP_SEC,
    DraftState,
)
from ibkr_engine.engine_flex import EngineFlexMixin
from ibkr_engine.engine_snapshot import EngineSnapshotMixin, _draft
from ibkr_engine.engine_watchlist import EngineWatchlistMixin
from ibkr_engine.flex import FlexClient
from ibkr_engine.decision.engine import decide
from ibkr_engine.ib.fake import FakeBroker
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.maintenance import default_windows, inspect_windows
from ibkr_engine.ib.protocol import Broker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import AccountPnL, OrderIntent, Position, Quote
from ibkr_engine.quote_display import DailyPnlCache
from ibkr_engine.us_session import last_us_equity_session
from ibkr_engine.grokbot import (
    GrokBotNotifier,
    draft_event_payload,
    emit_grok,
    flush_grok,
    panel_grokbot_status,
)
from ibkr_engine.notify import WebhookNotifier, emit, flush_undelivered
from ibkr_engine.risk import check_risk, explain_risk
from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
from ibkr_engine.signal.order_rules import load_strategy, quote_is_fresh
from ibkr_engine.state_machine import EngineStore, IllegalTransition, _parse_ts

log = logging.getLogger("ibkr_engine")


def make_broker(cfg: EngineConfig, broker: Broker | None = None) -> SafeBroker:
    if broker is not None:
        return SafeBroker(broker)
    if os.environ.get("IBKR_ENGINE_BROKER", "").lower() == "fake":
        return SafeBroker(FakeBroker())
    return SafeBroker(IbapiBroker(cfg))


class Engine(EngineFlexMixin, EngineWatchlistMixin, EngineSnapshotMixin):
    def __init__(
        self,
        cfg: EngineConfig,
        store: EngineStore,
        broker: SafeBroker,
        strategy: ExampleYamlStrategy,
        notifier: WebhookNotifier | None = None,
        clock: Clock | None = None,
        flex_client: FlexClient | None = None,
        grokbot: GrokBotNotifier | None = None,
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.broker = broker
        self.order_client = None
        self.strategy = strategy
        self.notifier = notifier
        self.grokbot = grokbot if grokbot is not None else GrokBotNotifier(
            cfg.grokbot_webhook_url,
            cfg.grokbot_webhook_key,
            header_name=cfg.grokbot_header_name,
            header_template=cfg.grokbot_header_template,
        )
        self.clock = clock or SystemClock()
        from ibkr_engine.api_health import ApiHealthTracker

        self.api_health = getattr(self.broker, "api_health", None) or ApiHealthTracker(cfg.data_dir)
        self._daily_cache = DailyPnlCache(Path(cfg.data_dir) / "daily_pnl_cache.json")
        self._flex_client = flex_client
        self._last_heartbeat_utc: str | None = None
        self._readonly = broker.readonly_status()
        self._backoff = cfg.reconnect_initial_sec
        self._stop = False
        self._windows = default_windows(cfg.gateway_restart_window)
        self._in_maintenance = False
        self._needs_owner_2fa = False
        self._emitted_alarm_keys: set[str] = set()
        self._alarm_emit_seq: dict[str, int] = {}
        self._alarm_sync_lock = threading.Lock()
        self._saw_connection = False
        self._open_orders_refresh_mono = 0.0
        self._maint_hb_silent_since: float | None = None
        self.chat_model = None
        from ibkr_engine.watchlist_panel import PanelWatchlist

        self.watchlist = PanelWatchlist(cfg.watchlist_panel_path)
        self._watchlist_page_active = False
        self._desk_picks_active = False
        self._desk_symbols: list[str] = []
        self._desk_indices = False
        self._desk_book = ""
        from ibkr_engine.order_preview import OrderPreviewStore, panel_csrf_token

        from ibkr_engine import prompts
        prompts.bind_data_dir(cfg.data_dir)
        self._order_previews = OrderPreviewStore(clock=self.clock)
        self._panel_csrf_token = panel_csrf_token(self)
        self._install_order_observer()

    def _on_broker_order_event(self, kind: str, arg1: Any, arg2: Any = None, from_status: bool = False) -> None:
        from ibkr_engine.order_history_store import handle_broker_order_event

        handle_broker_order_event(
            self.store,
            int(self.cfg.ib_client_id),
            kind,
            arg1,
            arg2,
            from_status=from_status,
            at_iso=self.clock.now_utc().isoformat(),
        )

    def _install_order_observer(self) -> None:
        setter = getattr(self.broker, "set_order_observer", None)
        if callable(setter):
            setter(self._on_broker_order_event)

    @classmethod
    def from_config(
        cls,
        cfg: EngineConfig,
        *,
        broker: Broker | None = None,
        clock: Clock | None = None,
        notifier: WebhookNotifier | None = None,
    ) -> Engine:
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        cfg.log_dir.mkdir(parents=True, exist_ok=True)
        store = EngineStore.open(cfg.sqlite_path, clock=clock)
        strat = load_strategy(cfg.strategy_yaml)
        hook = notifier
        if hook is None:
            hook = WebhookNotifier(cfg.webhook_url, cfg.webhook_secret)
        return cls(cfg, store, make_broker(cfg, broker), strat, hook, clock=clock)

    def start(self) -> None:
        try:
            self.store.recover_stuck_submits()
        except Exception:
            log.exception("恢复卡在正在提交的草稿失败")
        self._connect()
        if self.broker.is_connected():
            try:
                self.broker.subscribe(self.strategy.universe())
            except Exception:
                log.exception("订阅行情失败")
        flush_undelivered(self.store, self.notifier)
        flush_grok(self.store, self.grokbot)
        self._hydrate_local_flex_if_needed()
        self._announce_readonly()
        self._start_news_monitor()
        from ibkr_engine.web.tailscale import warn_if_funnel_on

        warn_if_funnel_on(panel_auth=self.cfg.panel_auth)

    def _start_news_monitor(self) -> None:
        if getattr(self, "news_monitor", None) is None:
            from ibkr_engine.news.monitor import NewsMonitor
            from ibkr_engine.news.service import universe_from_engine

            drain_fn = getattr(self.broker, "drain_ib_news", None)
            self.news_monitor = NewsMonitor(
                self.cfg.data_dir,
                get_readonly_universe=lambda: universe_from_engine(self),
                drain_ib_news=drain_fn if callable(drain_fn) else None,
            )
        if not isinstance(self.broker, FakeBroker):
            self.news_monitor.start()

    def stop(self) -> None:
        self._stop = True
        if getattr(self, "news_monitor", None) is not None:
            try:
                self.news_monitor.stop()
            except Exception:
                pass
        try:
            self.broker.disconnect()
        except Exception:
            log.exception("断开失败")

    def _connect(self) -> None:
        self._install_order_observer()
        try:
            status = self.broker.connect()
            self._readonly = status
            self._backoff = self.cfg.reconnect_initial_sec
            if self.broker.is_connected():
                self._saw_connection = True
            self._last_heartbeat_utc = self.clock.now_utc().isoformat()
            emit(
                self.store,
                self.notifier,
                f"reconnect:{self.clock.today_et().isoformat()}:{int(time.time())}",
                EVENT_RECONNECT,
                {"mode": self.cfg.account_mode, "port": self.cfg.ib_port},
            )
        except Exception:
            log.exception("连接 IB 失败")
            self._readonly = self.broker.readonly_status()
            emit(
                self.store,
                self.notifier,
                f"disconnect:{self.clock.today_et().isoformat()}:{int(time.time())}",
                EVENT_DISCONNECT,
                {"mode": self.cfg.account_mode, "port": self.cfg.ib_port},
            )

    def _announce_readonly(self) -> None:
        log.info("只读状态：%s", self._readonly.warning)

    def pause(self, actor: str, ip: str = "") -> None:
        self.store.set_paused(True)
        self.store.audit(actor, "pause", ip=ip)
        emit(self.store, self.notifier, f"pause:{self.clock.now_utc().isoformat()}", EVENT_PAUSED, {"actor": actor})

    def resume(self, actor: str, ip: str = "") -> None:
        self.store.set_paused(False)
        self.store.audit(actor, "resume", ip=ip)
        emit(self.store, self.notifier, f"resume:{self.clock.now_utc().isoformat()}", EVENT_RESUMED, {"actor": actor})

    def snooze(self, draft_id: str, minutes: int, actor: str, ip: str = "") -> None:
        self.store.snooze(draft_id, minutes)
        self.store.audit(actor, "snooze", detail=f"{draft_id}:{minutes}", ip=ip)

    def _quote_for_draft(self, draft: dict[str, object]) -> Quote | None:
        extra = getattr(draft, "extra", None) or {}
        sec_type = str(extra.get("sec_type") or "").upper()
        quote = self._quote_from_book(draft)
        if quote is not None:
            return quote
        if sec_type == "OPT":
            single_fn = getattr(self.broker, "option_single_quote", None)
            if callable(single_fn):
                try:
                    raw = single_fn(
                        draft.symbol,
                        str(extra.get("expiry") or ""),
                        float(extra.get("strike") or 0.0),
                        str(extra.get("right") or ""),
                        con_id=int(getattr(draft, "con_id", 0) or 0),
                    )
                    if isinstance(raw, dict) and raw.get("ok"):
                        from ibkr_engine.models import Quote

                        slot = raw.get("quote") if isinstance(raw.get("quote"), dict) else raw
                        bid = float(slot.get("bid") or 0.0)
                        ask = float(slot.get("ask") or 0.0)
                        last = float(slot.get("last") or 0.0)
                        mid = float(slot.get("mid") or (round((bid + ask) / 2.0, 4) if bid > 0 and ask > 0 else 0.0))
                        return Quote(
                            symbol=draft.symbol,
                            con_id=int(getattr(draft, "con_id", 0) or slot.get("con_id") or 0),
                            last=last or mid,
                            bid=bid,
                            ask=ask,
                            delayed=int(raw.get("md_type") or slot.get("md_type") or 1) in {3, 4} or bool(slot.get("delayed")),
                            market_data_type=int(raw.get("md_type") or slot.get("md_type") or 1),
                            implied_vol=float(slot.get("iv") or 0.0) or None,
                        )
                except Exception:
                    log.exception("期权单腿按需行情失败 %s", getattr(draft, "symbol", ""))
            return None
        fn = getattr(self.broker, "ensure_quote", None)
        if not callable(fn):
            return None
        try:
            return fn(draft.symbol, int(draft.con_id or 0))
        except Exception:
            log.exception("按需行情失败 %s", getattr(draft, "symbol", ""))
            return None

    def _quote_from_book(self, draft: dict[str, object]) -> Quote | None:
        try:
            quotes = list(self.broker.quotes())
        except Exception:
            return None
        extra = getattr(draft, "extra", None) or {}
        sec_type = str(extra.get("sec_type") or "").upper()
        want_con = int(getattr(draft, "con_id", 0) or 0)
        for quote in quotes:
            if quote.con_id and want_con and int(quote.con_id) == want_con:
                return quote
        if sec_type == "OPT" or want_con > 0:
            return None
        for quote in quotes:
            if quote.symbol == draft.symbol and not quote.con_id:
                return quote
        return None

    def issue_confirm_token(self, draft_id: str, *, action: str = "submit", limit_price: float | None = None, stop_price: float | None = None, amend_qty: int | None = None, order_id: int | str = "", risk_digest: str = "", target_ids: list[int] | None = None) -> tuple[str, str]:
        from ibkr_engine.trading.confirm_token import issue_confirm_token

        draft = self.store.get_draft(draft_id)
        if draft is None:
            return "", "没有这张草稿"
        action = (action or "submit").strip().lower()
        if action not in {"submit", "cancel", "amend"}:
            return "", "未知确认动作"
        if action == "submit" and draft.state != DraftState.PENDING_CONFIRM:
            return "", f"只有待峰哥确认的草稿可以取下单令牌，当前是{draft.state_zh}"
        if action == "submit":
            from ibkr_engine.trading.confirm_id import confirmation_deadline

            moment = self.clock.now_utc()
            if confirmation_deadline(draft, moment) <= moment:
                return "", "草稿已超过 15 分钟或已到过期时间，作废，需要重新确认"
            if not risk_digest:
                risk_digest = str((draft.extra or {}).get("pending_risk_digest") or "")
        from ibkr_engine.trading.bracket import children_need_cancel, read_record

        bracket_op = action in {"cancel", "amend"} and draft.state == DraftState.FILLED and children_need_cancel(draft)
        if action in {"cancel", "amend"} and draft.state not in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL} and not bracket_op:
            return "", "只能撤或改已经提交、还没全成的单"
        if action == "amend":
            try:
                limit_price = float(limit_price)
            except (TypeError, ValueError):
                return "", "改单需要新限价"
            if limit_price <= 0:
                return "", "新限价必须大于 0"
            if stop_price not in (None, ""):
                try:
                    stop_price = float(stop_price)
                except (TypeError, ValueError):
                    return "", "止损触发价格式无效"
                if stop_price <= 0:
                    return "", "止损触发价必须大于 0"
            else:
                stop_price = None
            record = read_record(self.store.conn, draft)
            is_multileg = bool(
                record is not None
                and (
                    (draft.extra or {}).get("oca_pair")
                    or sum(
                        1
                        for r in ("parent", "take_profit", "stop_loss")
                        if int((record.get(r) or {}).get("order_id") or 0) > 0
                    )
                    > 1
                )
            )
            if is_multileg:
                try:
                    want_oid = int(order_id or 0)
                except (TypeError, ValueError):
                    want_oid = 0
                if want_oid <= 0:
                    return "", "多腿/OCA 改单必须指定要修改的订单号 order_id"
                matched_active = False
                for r in ("parent", "take_profit", "stop_loss"):
                    leg = record.get(r) or {}
                    if int(leg.get("order_id") or 0) == want_oid:
                        st = str(leg.get("status") or "").lower()
                        if st not in {"filled", "cancelled", "apicancelled", "inactive"}:
                            matched_active = True
                        break
                if not matched_active:
                    return "", f"订单号 {want_oid} 不是可改价的活动子腿"
            elif order_id not in (None, "", 0, "0"):
                try:
                    want_oid = int(order_id)
                except (TypeError, ValueError):
                    want_oid = 0
                if want_oid > 0 and int(draft.ib_order_id or 0) > 0 and want_oid != int(draft.ib_order_id):
                    return "", f"订单号 {want_oid} 与该单不匹配"
            if amend_qty not in (None, ""):
                from ibkr_engine.trading.order_checks import check_amend_qty_eligibility, validate_amend_total_qty
                can_q, q_blk = check_amend_qty_eligibility(draft=draft, record=record)
                amend_qty, q_err = validate_amend_total_qty(amend_qty, orig_qty=float(draft.qty), filled_qty=float(draft.filled_qty or 0), can_amend_qty=can_q, block_reason=q_blk)
                if q_err:
                    return "", q_err
        token = issue_confirm_token(self.store, draft, self.clock.now_utc(), action=action, limit_price=limit_price, stop_price=stop_price, amend_qty=amend_qty, order_id=order_id, risk_digest=risk_digest, target_ids=target_ids)
        self.store.audit("panel", "confirm_token", detail=f"{action}:{draft_id}")
        return token, ""

    def _positions_and_pnl(self) -> tuple[list[Position], AccountPnL | None]:
        try:
            positions = self.broker.positions() if self.broker.is_connected() else []
        except Exception:
            positions = []
        try:
            pnl = self.broker.pnl().daily_pnl if self.broker.is_connected() else 0.0
        except Exception:
            pnl = 0.0
        return positions, pnl

    def _announce_submit(self, outcome, draft_id: str) -> None:
        draft = self.store.get_draft(draft_id)
        if draft is None:
            return
        if outcome.status == "submitted":
            event = EVENT_DRAFT_SUBMITTED
        elif outcome.status == "warning":
            event = EVENT_DRAFT_WARNING
        elif outcome.status == "cancelled":
            event = EVENT_DRAFT_CANCELLED
        elif outcome.status in {"rejected", "disabled"}:
            event = EVENT_DRAFT_REJECTED
        elif outcome.status == "amended":
            event = EVENT_DRAFT_SUBMITTED
        else:
            return
        payload = draft_event_payload(event, draft, self._panel_url())
        payload["status"] = outcome.status
        payload["message"] = outcome.message
        payload["ib_order_id"] = outcome.order_id
        payload["margin"] = str(getattr(outcome, "margin", "") or "")
        payload["warnings"] = list(getattr(outcome, "warnings", None) or [])
        emit_grok(self.store, self.grokbot, f"grokbot:{event}:{draft.id}:{outcome.status}:{outcome.message}", event, payload)

    def accept_chat_sentence(self, text: str, *, actor: str = "") -> str:
        """把一句话收成待确认草稿。不调用报单。"""
        import json

        from ibkr_engine.chat.service import handle_sentence
        from ibkr_engine.company_names import cached_company_names
        from ibkr_engine.order_policy import HOW_TO_PLACE_ZH, apply_order_policy

        raw_pending = self.store.get_meta("chat_pending", "")
        pending = None
        if raw_pending:
            try:
                loaded = json.loads(raw_pending)
            except json.JSONDecodeError:
                loaded = None
            if isinstance(loaded, dict):
                pending = loaded
        result = handle_sentence(
            text,
            pending,
            names=cached_company_names(self.cfg.company_names_path),
            price_of=self._chat_last,
            contracts_of=self._chat_contracts,
            model=self.chat_model,
            reference_of=self._chat_reference,
        )
        follow = result.get("pending")
        self.store.set_meta("chat_pending", json.dumps(follow, ensure_ascii=False) if follow else "")
        message = str(result.get("message") or "")
        if result.get("kind") == "draft" and isinstance(result.get("order"), dict):
            made = self._write_chat_draft(result["order"], how_to=HOW_TO_PLACE_ZH, policy=apply_order_policy)
            if made:
                message = made
        self.store.set_meta("chat_notice", message)
        self.store.audit(actor or "panel", "chat", detail=message[:500])
        return message

    def _chat_last(self, symbol: str) -> float | None:
        want = (symbol or "").upper()
        try:
            quotes = self.broker.quotes()
        except Exception:
            return None
        for quote in quotes:
            if str(getattr(quote, "symbol", "")).upper() != want:
                continue
            last = float(getattr(quote, "last", 0) or 0)
            if last > 0:
                return last
            bid = float(getattr(quote, "bid", 0) or 0)
            ask = float(getattr(quote, "ask", 0) or 0)
            if bid > 0 and ask > 0:
                return (bid + ask) / 2
        return None

    def _book_quote(self, symbol: str):
        want = (symbol or "").upper()
        try:
            quotes = self.broker.quotes()
        except Exception:
            return None
        for quote in quotes:
            if str(getattr(quote, "symbol", "")).upper() == want:
                return quote
        return None

    def _cached_daily_bars(self, symbol: str) -> list:
        """只读详情页已经缓存的日线。不新发 reqHistoricalData。"""
        fn = getattr(self.broker, "detail_state", None)
        if not callable(fn):
            return []
        try:
            state = fn(symbol) or {}
        except Exception:
            log.exception("读日线缓存失败 %s", symbol)
            return []
        bars = state.get("bars") if isinstance(state, dict) else None
        return list(bars) if isinstance(bars, list) else []

    def _detail_snapshot(self, symbol: str):
        """详情页行情字典里的 close / last。没有时间戳，不当实时现价。"""
        fn = getattr(self.broker, "detail_state", None)
        if not callable(fn):
            return None
        try:
            state = fn(symbol) or {}
        except Exception:
            return None
        raw = state.get("quote") if isinstance(state, dict) else None
        if not isinstance(raw, dict):
            return None
        last = float(raw.get("last") or 0)
        close = float(raw.get("close") or 0)
        prev = float(raw.get("prev_close") or raw.get("prevClose") or 0)
        if last <= 0 and close <= 0 and prev <= 0:
            return None
        from types import SimpleNamespace

        return SimpleNamespace(
            symbol=symbol,
            last=last,
            close=close,
            prev_close=prev,
            ts=None,
            delayed=True,
            market_data_type=3,
        )

    def _chat_reference(self, symbol: str):
        """括号单参考价。快照没有收盘、前收、最后一笔时，才用缓存日线。"""
        from ibkr_engine.chat.checks import resolve_reference_price

        quote = self._book_quote(symbol)
        has_price = False
        if quote is not None:
            has_price = any(float(getattr(quote, name, 0) or 0) > 0 for name in ("last", "close", "prev_close"))
        if not has_price:
            quote = self._detail_snapshot(symbol) or quote
        return resolve_reference_price(
            quote,
            self._cached_daily_bars(symbol),
            now=self.clock.now_utc(),
            max_age_sec=float(self.cfg.quote_max_age_sec),
        )

    def _chat_contracts(self, symbol: str) -> dict:
        fn = getattr(self.broker, "contract_choices", None)
        if fn is None:
            return {"rows": [], "error": "empty"}
        try:
            looked = fn(symbol)
        except Exception:
            log.exception("查合约失败 %s", symbol)
            return {"rows": [], "error": "empty"}
        if isinstance(looked, dict):
            return looked
        return {"rows": list(looked or []), "error": ""}

    def _write_chat_draft(self, order: dict, *, how_to: str, policy) -> str:
        import uuid

        from ibkr_engine.models import OrderIntent

        qty = float(order["qty"])
        legs = list(order.get("legs") or [])
        if len(legs) >= 2:
            return self._write_bracket_draft(order, legs, how_to=how_to, policy=policy)
        spec = {
            "symbol": order["symbol"],
            "sec_type": "STK",
            "exchange": "SMART",
            "currency": "USD",
            "order_type": order["order_type"],
            "tif": "DAY",
            "stop_price": order.get("stop_price"),
            "protective_stop": order["order_type"] == "STP LMT",
        }
        checked = policy(spec, now=self.clock.now_utc(), qty=qty, raw_limit=float(order["limit_price"]))
        if not checked.ok:
            return "；".join(checked.errors) + "。没有草稿。"
        notional = abs(qty) * float(checked.limit_price)
        note = str(order.get("note") or "")
        name = str(order.get("name_zh") or order.get("long_name") or "")
        side_zh = "买入" if order["side"] == "BUY" else "卖出"
        kind_zh = "止损限价" if checked.order_type == "STP LMT" else "限价"
        preview = (
            f"{name + ' ' if name else ''}{order['symbol']} {side_zh} {qty:g} 股 {kind_zh} "
            f"{checked.limit_price:.2f}"
        )
        if checked.stop_price:
            preview += f"，触发价 {checked.stop_price:g}"
        preview += f"，预计金额 {notional:,.2f}"
        if note:
            preview += f"。{note}"
        if order.get("reference_zh"):
            preview += f"。{order['reference_zh']}"
        naked = bool(order.get("no_bracket")) and str(order.get("side") or "") == "BUY"
        if naked:
            from ibkr_engine.chat.parse import NAKED_BUY_ZH, NAKED_MAX_LOSS_ZH

            preview += f"。{NAKED_BUY_ZH}。{NAKED_MAX_LOSS_ZH}"
        extra = {
            "source": str(order.get("source") or "chat"),
            "sentence": str(order.get("raw") or ""),
            "tif": checked.tif,
            "outside_rth": False,
            "sec_type": "STK",
            "stop_price": checked.stop_price,
            "name_zh": name,
            "preview_zh": preview,
            "how_to_zh": how_to,
            "gap_warning_zh": checked.gap_warning_zh,
            "primary_exchange": order.get("primary_exchange") or "",
            "long_name": order.get("long_name") or "",
            "min_tick": order.get("min_tick") or 0.01,
            "exchange": "SMART",
            "currency": "USD",
            "reference_zh": str(order.get("reference_zh") or ""),
            "reference_kind": str(order.get("reference_kind") or ""),
            "reference_price": order.get("reference_price"),
        }
        if naked:
            from ibkr_engine.chat.parse import NAKED_MAX_LOSS_ZH

            extra["no_bracket"] = True
            extra["max_loss_zh"] = NAKED_MAX_LOSS_ZH
        self._stamp_chat_expiry(extra, order)
        origin = str(order.get("source") or "chat")
        intent = OrderIntent(
            idempotency_key=f"{origin}:{uuid.uuid4().hex}",
            strategy_id=str(order.get("strategy_id") or "chat"),
            rule_id=str(order.get("rule_id") or "chat"),
            symbol=str(order["symbol"]),
            con_id=int(order["con_id"]),
            side=str(order["side"]),
            qty=qty,
            order_type=checked.order_type,
            limit_price=float(checked.limit_price),
            reason=preview,
            target_qty=qty,
            current_qty=0.0,
            notional_usd=notional,
            example=False,
            tif=checked.tif,
            sec_type="STK",
            expires_at=str(extra.get("expires_at") or ""),
            extra=extra,
        )
        draft, created = self.store.create_draft(intent)
        if created and draft.state == DraftState.DRAFT:
            published = self.store.transition(draft.id, DraftState.PENDING_CONFIRM, "chat")
            self._grok(EVENT_DRAFT_PENDING, published)
        return ""

    def _stamp_chat_expiry(self, extra: dict, order: dict) -> None:
        """对话草稿 15 分钟作废，并记下用来比较偏离的参考价。"""
        from ibkr_engine.constants import CONFIRM_TTL_MIN

        expires = (self.clock.now_utc() + timedelta(minutes=CONFIRM_TTL_MIN)).isoformat()
        extra["expires_at"] = expires
        ref = order.get("reference_price")
        try:
            last = float(ref) if ref not in (None, "") else 0.0
        except (TypeError, ValueError):
            last = 0.0
        if last > 0 and not (extra.get("quote") or {}).get("last"):
            extra["quote"] = {
                "last": last,
                "ts": self.clock.now_utc().isoformat(),
                "delayed": False,
                "source": str(order.get("reference_kind") or ""),
            }

    def _write_bracket_draft(self, order: dict, legs: list, *, how_to: str, policy) -> str:
        import uuid

        from ibkr_engine.models import OrderIntent

        labels = {"parent": "买入", "take_profit": "止盈卖出", "stop": "止损卖出"}
        checked_legs = []
        cnt_zh = "一组两张单" if len(legs) == 2 else ("一组三张单" if len(legs) == 3 else f"一组 {len(legs)} 张单")
        lines = [f"{order.get('name_zh') or order['symbol']} {order['symbol']} {cnt_zh}，确认一次："]
        gap = ""
        for leg in legs:
            spec = {
                "symbol": order["symbol"],
                "sec_type": "STK",
                "exchange": "SMART",
                "currency": "USD",
                "order_type": leg["order_type"],
                "tif": "DAY",
                "stop_price": leg.get("stop_price"),
                "protective_stop": leg["order_type"] == "STP LMT",
            }
            checked = policy(spec, now=self.clock.now_utc(), qty=float(leg["qty"]), raw_limit=float(leg["limit_price"]))
            if not checked.ok:
                return "；".join(checked.errors) + "。没有草稿。"
            notional = abs(float(leg["qty"])) * float(checked.limit_price)
            stored = {
                "role": leg["role"],
                "side": leg["side"],
                "order_type": checked.order_type,
                "qty": float(leg["qty"]),
                "limit_price": float(checked.limit_price),
                "stop_price": checked.stop_price,
                "notional_usd": notional,
            }
            checked_legs.append(stored)
            kind = "止损限价" if checked.order_type == "STP LMT" else "限价"
            line = f"{labels.get(leg['role'], leg['role'])} {leg['qty']:g} 股 {kind} {checked.limit_price:.2f}"
            if checked.stop_price:
                line += f"，触发价 {checked.stop_price:g}"
            line += f"，预计金额 {notional:,.2f}"
            lines.append(line)
            if checked.gap_warning_zh:
                gap = checked.gap_warning_zh
        if order.get("note"):
            lines.append(str(order["note"]))
        if order.get("reference_zh"):
            lines.append(str(order["reference_zh"]))
        has_tp = any(leg.get("role") == "take_profit" for leg in checked_legs)
        has_sl = any(leg.get("role") in {"stop", "stop_loss"} for leg in checked_legs)
        if has_tp and has_sl:
            lines.append("父单成交后止盈和止损才生效。一张成交，另一张自动撤销。")
        elif has_tp:
            lines.append("父单成交后止盈单才生效。")
        else:
            lines.append("父单成交后止损单才生效。")
        preview = "\n".join(lines)
        parent = checked_legs[0]
        name = str(order.get("name_zh") or order.get("long_name") or "")
        extra = {
            "source": "chat",
            "sentence": str(order.get("raw") or ""),
            "tif": "DAY",
            "outside_rth": False,
            "sec_type": "STK",
            "stop_price": None,
            "name_zh": name,
            "preview_zh": preview,
            "how_to_zh": how_to,
            "gap_warning_zh": gap,
            "primary_exchange": order.get("primary_exchange") or "",
            "long_name": order.get("long_name") or "",
            "min_tick": order.get("min_tick") or 0.01,
            "exchange": "SMART",
            "currency": "USD",
            "bracket": True,
            "legs": checked_legs,
            "reference_zh": str(order.get("reference_zh") or ""),
            "reference_kind": str(order.get("reference_kind") or ""),
            "reference_price": order.get("reference_price"),
        }
        self._stamp_chat_expiry(extra, order)
        intent = OrderIntent(
            idempotency_key=f"chat:{uuid.uuid4().hex}",
            strategy_id="chat",
            rule_id="chat",
            symbol=str(order["symbol"]),
            con_id=int(order["con_id"]),
            side="BUY",
            qty=float(parent["qty"]),
            order_type="LMT",
            limit_price=float(parent["limit_price"]),
            reason=preview,
            target_qty=float(parent["qty"]),
            current_qty=0.0,
            notional_usd=float(parent["notional_usd"]),
            example=False,
            tif="DAY",
            sec_type="STK",
            expires_at=str(extra.get("expires_at") or ""),
            extra=extra,
        )
        draft, created = self.store.create_draft(intent)
        if created and draft.state == DraftState.DRAFT:
            published = self.store.transition(draft.id, DraftState.PENDING_CONFIRM, "chat")
            self._grok(EVENT_DRAFT_PENDING, published)
        return ""

    def confirm_and_submit(self, draft_id: str, credential: dict, *, ack_warnings: bool = False) -> dict:
        from ibkr_engine.trading.order_ack import finalize_place_ack
        from ibkr_engine.trading.submit import _CONFIRM_LOCK

        if not _CONFIRM_LOCK.acquire(timeout=30):
            return {"ok": False, "status": "rejected", "message": "正在提交，不会重复下单", "order_id": None, "warnings": [], "margin": "", "need_ack": False}
        res_meta: dict = {}
        try:
            res = self._confirm_and_submit(draft_id, credential, ack_warnings=ack_warnings, _meta_out=res_meta)
        finally:
            _CONFIRM_LOCK.release()
        oid = int(res.get("order_id") or 0)
        if res.get("ok") and res.get("status") == "submitted" and oid > 0:
            res = finalize_place_ack(
                self.order_client or self.broker,
                self.store,
                draft_id=str(res_meta.get("draft_id") or draft_id),
                order_id=oid,
                actor=str(credential.get("actor") or ""),
                channel=str(credential.get("channel") or ""),
                outcome_dict=res,
            )
        return res

    def _cushion_now(self) -> float | None:
        try:
            return self.broker.pnl().cushion
        except Exception:
            return None

    def _resolved_pending(self, draft_id: str, credential: dict):
        from ibkr_engine.trading.confirm_id import confirm_identifier, resolve_confirm_draft

        ident = confirm_identifier(credential, draft_id)
        return resolve_confirm_draft(self.store, ident)

    def _expired_block(self, draft_id: str, credential: dict) -> dict | None:
        from ibkr_engine.constants import DraftState
        from ibkr_engine.trading.confirm_id import confirmation_deadline

        draft, _err = self._resolved_pending(draft_id, credential)
        if draft is None or draft.state != DraftState.PENDING_CONFIRM:
            return None
        moment = self.clock.now_utc()
        if confirmation_deadline(draft, moment) > moment:
            return None
        return {
            "ok": False,
            "status": "rejected",
            "message": "草稿已超过 15 分钟或已到过期时间，作废，需要重新确认",
            "order_id": None,
            "warnings": [],
            "margin": "",
            "need_ack": False,
        }

    def _over_limit_block(self, draft_id: str, credential: dict) -> dict | None:
        """超过硬限制必须再确认一次。没有「不再询问」。不放宽提交时的拒绝。"""
        from ibkr_engine.draft_card import HARD_LIMIT_NOTE, ack_over_limit, dont_ask_error, hard_limit_reasons

        asked = dont_ask_error(credential)
        if asked:
            return {
                "ok": False,
                "status": "rejected",
                "message": asked,
                "order_id": None,
                "warnings": [],
                "margin": "",
                "need_ack": False,
            }
        draft, _err = self._resolved_pending(draft_id, credential)
        if draft is None:
            return None
        reasons = hard_limit_reasons(draft, cfg=self.cfg, cushion=self._cushion_now())
        if not reasons or ack_over_limit(credential):
            return None
        detail = "；".join(reasons)
        return {
            "ok": False,
            "status": "rejected",
            "message": f"超过硬限制：{detail}。需要再确认一次。没有不再询问。{HARD_LIMIT_NOTE}",
            "order_id": None,
            "warnings": [],
            "margin": "",
            "need_ack": False,
            "need_over_limit_ack": True,
        }

    def revise_draft_fields(self, draft_id: str, updates: dict, actor: str, ip: str = "") -> str:
        """改待确认卡片上的数量或价格，并把改过的字段标成峰哥改过。不报单。"""
        from ibkr_engine.draft_card import apply_field_edits

        draft = self.store.get_draft(draft_id)
        if draft is None:
            return "没有这张草稿"
        changed, message = apply_field_edits(draft, updates, now=self.clock.now_utc())
        if changed is None or not changed.get("changed"):
            self.store.audit(actor, "draft_fields", detail=f"{draft_id}:{message}", ip=ip)
            return message
        self.store.replace_pending_terms(
            draft.id,
            qty=float(changed["qty"]),
            limit_price=float(changed["limit_price"]),
            notional_usd=float(changed["notional_usd"]),
            extra=dict(changed["extra"]),
        )
        self.store.audit(actor, "draft_fields", detail=f"{draft_id}:{message}", ip=ip)
        return message

    def _confirm_and_submit(
        self,
        draft_id: str,
        credential: dict,
        *,
        ack_warnings: bool = False,
        _meta_out: dict | None = None,
    ) -> dict:
        from ibkr_engine.trading.submit import submit_confirmed_draft

        expired = self._expired_block(draft_id, credential)
        if expired is not None:
            self.store.audit(
                str(credential.get("actor") or ""),
                "confirm_submit",
                detail=f"{draft_id}:{expired.get('status')}:{expired.get('message')}",
            )
            return expired
        blocked = self._over_limit_block(draft_id, credential)
        if blocked is not None:
            self.store.audit(
                str(credential.get("actor") or ""),
                "confirm_submit",
                detail=f"{draft_id}:{blocked.get('status')}:{blocked.get('message')}",
            )
            return blocked
        draft = self.store.get_draft(draft_id)
        if draft is None:
            from ibkr_engine.trading.confirm_id import confirm_identifier, resolve_confirm_draft

            ident = confirm_identifier(credential, draft_id)
            draft, _err = resolve_confirm_draft(self.store, ident)
        quote = self._quote_for_draft(draft) if draft else None
        positions, daily = self._positions_and_pnl()
        outcome = submit_confirmed_draft(
            self.store,
            self.cfg,
            self.order_client or self.broker,
            draft_id,
            credential,
            quote=quote,
            positions=positions,
            daily_pnl=daily,
            ack_warnings=ack_warnings,
        )
        if outcome.ok and draft is not None and _meta_out is not None:
            _meta_out.update(dict(getattr(outcome, "meta", None) or {"draft_id": draft.id}))
        elif _meta_out is not None and getattr(outcome, "meta", None):
            _meta_out.update(dict(outcome.meta))
        if outcome.ok and draft is not None:
            src_id = str((draft.extra or {}).get("source_draft_id") or "").strip()
            if src_id and src_id != draft.id:
                old = self.store.get_draft(src_id)
                if old is not None and old.state in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                    try:
                        self.store.transition(old.id, DraftState.VETOED, f"superseded:{draft.id}")
                    except Exception:
                        pass
        self.store.audit(
            str(credential.get("actor") or ""),
            "confirm_submit",
            detail=f"{draft_id}:{outcome.status}:{outcome.message}",
        )
        self._announce_submit(outcome, draft_id)
        return _outcome_dict(outcome)

    def refresh_open_orders(self) -> dict:
        """面板「立即刷新」。触发 reqAllOpenOrders 与 reqCompletedOrders，5 秒内最多一次。"""
        now = time.monotonic()
        if self._open_orders_refresh_mono and now - self._open_orders_refresh_mono < OPEN_ORDERS_REFRESH_GAP_SEC:
            return {"ok": False, "error": "5 秒内只能刷新一次", "status": 429}
        if not self.broker.is_connected():
            return {"ok": False, "error": "未连接 IB Gateway，没法刷新订单", "status": 409}
        fn = getattr(self.broker, "request_open_orders", None)
        if not callable(fn):
            return {"ok": False, "error": "当前连接不能刷新订单", "status": 409}
        self._open_orders_refresh_mono = now
        sent = fn(force=True)
        if sent is False:
            return {"ok": False, "error": "这次刷新没有发出去", "status": 409}
        comp_fn = getattr(self.broker, "request_completed_orders", None)
        if callable(comp_fn):
            try:
                comp_fn(force=True)
            except Exception:
                log.exception("刷新已完成订单 reqCompletedOrders 失败")
        return {"ok": True, "message": "已向 Gateway 请求最新活动委托与已完成订单"}

    def _resolve_action_lock_key(self, draft_id: str, credential: dict) -> tuple[Any | None, str]:
        from ibkr_engine.trading.confirm_id import confirm_identifier, resolve_confirm_draft

        ident = confirm_identifier(credential, draft_id)
        draft, _ = resolve_confirm_draft(self.store, ident)
        if draft is not None:
            return draft, draft.id
        return self.store.get_draft(draft_id), str(ident or draft_id or "").strip()

    def confirm_cancel(
        self,
        draft_id: str,
        credential: dict,
        *,
        expected_targets: list[int] | None = None,
        fail_closed_book: bool = False,
        audit_meta: dict | None = None,
        already_locked: bool = False,
    ) -> dict:
        from ibkr_engine.trading.order_checks import release_draft_action, try_acquire_draft_action
        from ibkr_engine.trading.submit import cancel_confirmed_order

        _, lock_key = self._resolve_action_lock_key(draft_id, credential)
        acquired = False
        if not already_locked and lock_key:
            acquired = try_acquire_draft_action(lock_key)
            if not acquired:
                return {
                    "ok": False,
                    "status": "conflict",
                    "status_code": 409,
                    "message": "该委托正在执行改单或撤单，请勿并发重复操作",
                    "order_id": None,
                    "warnings": [],
                    "margin": "",
                    "need_ack": False,
                }
        client_handle = self.order_client or self.broker
        track_ack = callable(getattr(client_handle, "wait_order_ack", None))
        outcome_meta: dict = {}
        try:
            outcome = cancel_confirmed_order(
                self.store,
                self.cfg,
                client_handle,
                draft_id,
                credential,
                book=self.broker,
                expected_targets=expected_targets,
                fail_closed_book=fail_closed_book,
                audit_meta=audit_meta,
                defer_transition=track_ack,
            )
            outcome_meta = dict(getattr(outcome, "meta", None) or {})
            self.store.audit(str(credential.get("actor") or ""), "confirm_cancel", detail=f"{draft_id}:{outcome.status}")
            res = _outcome_dict(outcome)
        finally:
            if acquired:
                release_draft_action(lock_key)
        if track_ack:
            from types import SimpleNamespace
            from ibkr_engine.trading.order_ack import finalize_cancel_ack

            res = finalize_cancel_ack(
                client_handle,
                self.store,
                draft_id=str(outcome_meta.get("draft_id") or lock_key or draft_id),
                order_id=int(res.get("order_id") or 0),
                actor=str(credential.get("actor") or ""),
                channel=str(credential.get("channel") or ""),
                outcome_dict=res,
                targets=outcome_meta.get("targets"),
                parent_filled=bool(outcome_meta.get("parent_filled")),
                parent_id=int(outcome_meta.get("parent_id") or 0),
            )
            self._announce_submit(
                SimpleNamespace(
                    status=res.get("status"),
                    message=res.get("message"),
                    warnings=res.get("warnings") or [],
                    order_id=res.get("order_id"),
                    margin=res.get("margin") or "",
                ),
                str(outcome_meta.get("draft_id") or draft_id),
            )
        else:
            self._announce_submit(outcome, draft_id)
        return res

    def confirm_amend(self, draft_id: str, credential: dict, limit_price: float, *, stop_price: float | None = None, amend_qty: int | None = None, expected_order_id: int | None = None, expected_leg_role: str | None = None, expected_live_order: object | None = None, fail_closed_book: bool = False, audit_meta: dict | None = None, already_locked: bool = False) -> dict:
        from ibkr_engine.trading.order_checks import release_draft_action, try_acquire_draft_action
        from ibkr_engine.trading.submit import amend_confirmed_order

        draft, lock_key = self._resolve_action_lock_key(draft_id, credential)
        acquired = False
        if not already_locked and lock_key:
            acquired = try_acquire_draft_action(lock_key)
            if not acquired:
                return {
                    "ok": False,
                    "status": "conflict",
                    "status_code": 409,
                    "message": "该委托正在执行改单或撤单，请勿并发重复操作",
                    "order_id": None,
                    "warnings": [],
                    "margin": "",
                    "need_ack": False,
                }
        client_handle = self.order_client or self.broker
        track_ack = callable(getattr(client_handle, "wait_order_ack", None))
        prev_extra = dict(draft.extra or {}) if draft is not None else None
        outcome_meta: dict = {}
        try:
            quote = self._quote_for_draft(draft) if draft else None
            positions, daily = self._positions_and_pnl()
            outcome = amend_confirmed_order(
                self.store,
                self.cfg,
                client_handle,
                draft_id,
                credential,
                limit_price=limit_price,
                stop_price=stop_price,
                amend_qty=amend_qty,
                quote=quote,
                positions=positions,
                daily_pnl=daily,
                book=self.broker,
                expected_order_id=expected_order_id,
                expected_leg_role=expected_leg_role,
                expected_live_order=expected_live_order,
                fail_closed_book=fail_closed_book,
                audit_meta=audit_meta,
            )
            outcome_meta = dict(getattr(outcome, "meta", None) or {})
            self.store.audit(str(credential.get("actor") or ""), "confirm_amend", detail=f"{draft_id}:{outcome.status}")
            res = _outcome_dict(outcome)
        finally:
            if acquired:
                release_draft_action(lock_key)
        if track_ack:
            from types import SimpleNamespace
            from ibkr_engine.trading.order_ack import finalize_amend_ack

            res = finalize_amend_ack(
                client_handle,
                self.store,
                draft_id=str(outcome_meta.get("draft_id") or (draft.id if draft is not None else draft_id)),
                order_id=int(res.get("order_id") or 0),
                actor=str(credential.get("actor") or ""),
                outcome_dict=res,
                prev_extra=prev_extra,
                expected_limit=outcome_meta.get("limit_price"),
                expected_stop=outcome_meta.get("stop_price"),
                prev_qty=outcome_meta.get("prev_qty") if outcome_meta.get("qty") is not None else None,
                prev_notional=outcome_meta.get("prev_notional") if outcome_meta.get("qty") is not None else None,
            )
            self._announce_submit(
                SimpleNamespace(
                    status=res.get("status"),
                    message=res.get("message"),
                    warnings=res.get("warnings") or [],
                    order_id=res.get("order_id"),
                    margin=res.get("margin") or "",
                ),
                str(outcome_meta.get("draft_id") or (draft.id if draft is not None else draft_id)),
            )
        else:
            self._announce_submit(outcome, draft_id)
        if res.get("ok"):
            if str(credential.get("channel") or "") == "panel" and not audit_meta:
                from ibkr_engine.trading.order_checks import patch_broker_open_order_after_amend
                patch_broker_open_order_after_amend(self, order_id=int(res.get("order_id") or 0), client_id=int(getattr(self.cfg, "ib_client_id", 0) or 0), limit_price=outcome_meta.get("limit_price"), stop_price=outcome_meta.get("stop_price"), qty=outcome_meta.get("qty"))
            if outcome_meta.get("qty") is not None:
                res["qty"] = outcome_meta.get("qty")
            res["limit_price"] = outcome_meta.get("limit_price")
            res["stop_price"] = outcome_meta.get("stop_price")
        return res

    def mark_owner_placed(self, draft_id: str, actor: str, ip: str = "") -> None:
        self.store.mark_owner_placed(draft_id)
        self.store.audit(actor, "mark_placed", detail=draft_id, ip=ip)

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
    ) -> dict:
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.order_ticket_preview(
            self,
            raw,
            ai_initiated=ai_initiated,
            ai_run_id=ai_run_id,
            draft_id=draft_id,
            require_realtime_bbo=require_realtime_bbo,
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
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.option_chain_view(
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
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.release_option_chain(self, owner=owner)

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
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.sync_option_chain_viewport(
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
        from ibkr_engine import engine_order_ticket as _eot
        return _eot.build_option_chain_push(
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

        broker_completed = (
            self.broker.completed_orders()
            if self.broker.is_connected() and hasattr(self.broker, "completed_orders")
            else None
        )
        return {
            "ok": True,
            "rows": query_orders_archive(
                self.store.conn,
                symbol=symbol,
                status=status,
                source=source,
                limit=limit,
                broker_completed=broker_completed,
                engine_client_id=int(getattr(self.cfg, "ib_client_id", 0) or 0),
            ),
        }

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

    def _resolve_one_stock(self, symbol: str) -> tuple[dict | None, str]:
        looked = self._chat_contracts(symbol)
        rows = []
        for row in (looked or {}).get("rows") or []:
            if not isinstance(row, dict):
                continue
            if int(row.get("con_id") or 0) <= 0:
                continue
            sec = str(row.get("sec_type") or "STK").upper()
            if sec not in {"STK", ""}:
                continue
            rows.append(row)
        if len(rows) == 1:
            return rows[0], ""
        if not rows:
            return None, f"没有找到 {symbol} 的股票合约，拒绝下单"
        return None, f"{symbol} 对上了多只合约，拒绝下单"

    def _confirm_order_page_click(self, draft_id: str, actor: str, *, ack_warnings: bool, ack_over_limit: bool) -> dict:
        token, err = self.issue_confirm_token(draft_id, action="submit")
        if err:
            return {"ok": False, "status": "rejected", "message": err, "order_id": None, "draft_id": draft_id}
        credential = {
            "draft_id": draft_id,
            "channel": "panel",
            "confirmed_at": self.clock.now_utc().isoformat(),
            "actor": actor or "panel",
            "utterance": "",
            "confirm_token": token,
            "ack_over_limit": "1" if ack_over_limit else "0",
        }
        outcome = self.confirm_and_submit(draft_id, credential, ack_warnings=ack_warnings)
        outcome["draft_id"] = draft_id
        return outcome

    def _retire_failed_panel_audit(self, draft_id: str, outcome: dict) -> None:
        """直连下单未成交且无需风险二次确认时，自动作废，不在待确认表留幽灵草稿。"""
        if outcome.get("ok"):
            return
        message = str(outcome.get("message") or "")
        if outcome.get("need_ack") or outcome.get("need_over_limit_ack") or "超过硬限制" in message:
            return
        draft = self.store.get_draft(draft_id)
        if draft is None:
            return
        src = str((draft.extra or {}).get("source") or "").strip().lower()
        if src not in {"panel", "ticket", "voice_ticket", "ai_preview"}:
            return
        extra = dict(draft.extra or {})
        extra["panel_audit_hidden"] = True
        self.store.set_extra(draft_id, extra)
        draft = self.store.get_draft(draft_id)
        if draft is None:
            return
        if draft.state == DraftState.SUBMITTING:
            self.store.release_submit_claim(draft_id, "直连下单未发出")
            draft = self.store.get_draft(draft_id)
        if draft is not None and draft.state == DraftState.PENDING_CONFIRM:
            self.store.transition(draft.id, DraftState.CANCELLED, "直连下单未发出")

    def veto(self, draft_id: str, actor: str, ip: str = "") -> None:
        draft = self.store.veto(draft_id, actor)
        self.store.audit(actor, "veto", detail=draft_id, ip=ip)
        emit(
            self.store,
            self.notifier,
            f"veto:{draft.id}",
            EVENT_VETOED,
            {"draft_id": draft.id, "symbol": draft.symbol, "actor": actor},
        )

    def _maintenance_info(self) -> dict:
        info = inspect_windows(self.clock.now_et(), self._windows)
        self._needs_owner_2fa = bool(info.get("needs_owner_2fa"))
        return info

    def _after_maintenance(self) -> None:
        log.info("维护窗结束，重连并对账")
        if not self.broker.is_connected():
            self._connect()
            if self.broker.is_connected():
                try:
                    self.broker.subscribe(self.strategy.universe())
                except Exception:
                    log.exception("维护窗后订阅失败")
            return
        try:
            self.broker.reconcile(force=True)
        except Exception:
            log.exception("维护窗后对账失败")

    def _flush_ib_alarms(self) -> None:
        try:
            alarms = list(self.broker.ib_alarms() or [])
        except Exception:
            log.warning("读取 broker.ib_alarms 失败，跳过本轮告警冲刷", exc_info=True)
            return
        active_keys = {
            str(alarm.get("key") or "")
            for alarm in alarms
            if isinstance(alarm, dict) and alarm.get("key")
        }
        # 告警恢复退出 active 后允许后续再次复发时重新推送，不再永久封口。
        self._emitted_alarm_keys.intersection_update(active_keys)
        today = self.clock.today_et().isoformat()
        for alarm in alarms:
            if not isinstance(alarm, dict):
                continue
            key = str(alarm.get("key") or "")
            if not key or key in self._emitted_alarm_keys:
                continue
            code = alarm.get("code")
            event = EVENT_API_ALARM
            if key == "gateway-frozen":
                event = EVENT_GATEWAY_FROZEN
            elif code == 326:
                event = EVENT_CLIENTID_IN_USE
            elif code in (1100, 1101, 1102):
                event = EVENT_CONNECTIVITY
            if self._in_maintenance and (
                event in {EVENT_CONNECTIVITY, EVENT_DISCONNECT} or key.startswith("farm-down-")
            ):
                continue
            ep = self._alarm_emit_seq.get(key, 0) + 1
            self._alarm_emit_seq[key] = ep
            self._emitted_alarm_keys.add(key)
            event_key = f"ib-alarm:{today}:{key}" if ep == 1 else f"ib-alarm:{today}:{key}:{ep}"
            emit(
                self.store,
                self.notifier,
                event_key,
                event,
                {"message": alarm.get("message", ""), "code": code, "key": key},
            )

    def _broker_field(self, name: str, default):
        try:
            value = getattr(self.broker, name)
        except Exception:
            return default
        if callable(value):
            try:
                return value()
            except Exception:
                return default
        return value

    def tick(self) -> None:
        # 先作废过期草稿。断线、暂停、睡醒都走这里，超过 TTL 的不补发。
        self._expire_drafts()
        maint = self._maintenance_info()
        in_window = bool(maint.get("in_window"))
        leaving = self._in_maintenance and not in_window
        self._in_maintenance = in_window
        if leaving:
            self._after_maintenance()

        if not self.broker.is_connected():
            freeze = getattr(self.broker, "freeze_detector", None)
            if freeze is not None and freeze.should_skip_connect():
                self._flush_ib_alarms()
                self._maybe_fetch_flex()
                return
            if in_window:
                try:
                    status = self.broker.connect()
                    self._readonly = status
                    self.broker.subscribe(self.strategy.universe())
                    if hasattr(self.broker, "reconcile"):
                        self.broker.reconcile(now=time.monotonic(), force=True)
                except Exception:
                    log.info("维护窗内未连上 Gateway（%s），不告警", maint.get("reason") or "maintenance")
                    self._flush_ib_alarms()
                self._maybe_fetch_flex()
                return
            self._connect()
            if freeze is not None and freeze.frozen:
                self._backoff = max(self._backoff, freeze.recommended_backoff_sec())
                self._flush_ib_alarms()
            else:
                self._backoff = min(self._backoff * 2, self.cfg.reconnect_max_sec)
            if not self.broker.is_connected():
                self._maybe_fetch_flex()
                return
            try:
                self.broker.subscribe(self.strategy.universe())
                if hasattr(self.broker, "reconcile"):
                    self.broker.reconcile(now=time.monotonic(), force=True)
            except Exception:
                log.exception("重连后订阅或对账失败")

        if not self.broker.heartbeat():
            if in_window:
                from ibkr_engine.us_session import session_status

                if (
                    "daily" in (maint.get("kinds") or [])
                    and not maint.get("needs_owner_2fa")
                    and not session_status(self.clock.now_et()).get("closed")
                ):
                    log.info("夜盘维护窗（00:15–01:45 ET）心跳超时：抑制外部告警并主动快速重连")
                    self._maint_hb_silent_since = None
                    try:
                        self.broker.disconnect()
                    except Exception:
                        pass
                    self._backoff = min(self._backoff, 5.0)
                    self._maybe_fetch_flex()
                    return
                now_mono = time.monotonic()
                if not maint.get("needs_owner_2fa"):
                    if self._maint_hb_silent_since is None:
                        self._maint_hb_silent_since = now_mono
                    elif now_mono - self._maint_hb_silent_since >= 90.0:
                        log.warning("维护窗内心跳静默超过 90s，主动断开重握手验证网关活性")
                        self._maint_hb_silent_since = None
                        try:
                            self.broker.disconnect()
                        except Exception:
                            pass
                        self._maybe_fetch_flex()
                        return
                log.info("维护窗内心跳无回复，暂停掉线判定")
            else:
                self._maint_hb_silent_since = None
                log.warning("心跳失败，准备重连")
                emit(
                    self.store,
                    self.notifier,
                    f"disconnect-hb:{self.clock.today_et().isoformat()}:{int(time.time())}",
                    EVENT_DISCONNECT,
                    {"reason": "heartbeat"},
                )
                try:
                    self.broker.disconnect()
                except Exception:
                    pass
                self._maybe_fetch_flex()
                return
        else:
            self._maint_hb_silent_since = None
        self._last_heartbeat_utc = self.clock.now_utc().isoformat()

        self._queue_daily_bars()
        try:
            self.broker.request_refresh()
        except Exception:
            log.exception("刷新账户快照失败")
        self.prune_expired_leases()
        self._sync_watchlist_quotes()

        self._flush_ib_alarms()

        from ibkr_engine.us_session import session_status

        if self.api_health.check_stream_liveness(
            connected=True,
            session_closed=bool(session_status(self.clock.now_et()).get("closed")),
            in_maintenance=in_window,
            active_stream_count=len(self.broker.quotes()),
        ):
            reconcile = getattr(self.broker, "reconcile", None)
            if callable(reconcile):
                try:
                    reconcile(force=True)
                except Exception:
                    log.warning("流静默自愈触发对账失败", exc_info=True)

        quotes = {q.symbol: q for q in self.broker.quotes()}
        positions = self.broker.positions()
        pnl = self.broker.pnl()
        self._observe()
        self._persist_nav(pnl)
        self._maybe_fetch_flex()
        self._emit_panel_alerts(pnl, positions)
        try:
            self._sync_panel_alarms()
        except Exception:
            log.warning("同步面板告警失败", exc_info=True)
        self._maybe_daily_report(pnl, positions)

        if self.store.is_paused():
            return

        self._issue_drafts(quotes, positions, pnl)

    def list_bar_symbols(self) -> list[str]:
        """选股、关注、持仓要有日 K 的代码。页面算涨幅和回填队列用同一份。"""
        from ibkr_engine.daily_backfill import collect_bar_symbols
        from ibkr_engine.picks_manual import load_members, manual_path
        from ibkr_engine.stock_picks import load_stock_picks

        try:
            watch = self.watchlist.items()
        except Exception:
            watch = []
        try:
            positions = self.broker.positions() if self.broker.is_connected() else []
        except Exception:
            positions = []
        return collect_bar_symbols(
            load_stock_picks(self.cfg.stock_picks_path),
            watch,
            positions,
            load_members(manual_path(self.cfg.data_dir)),
        )

    def _queue_daily_bars(self) -> None:
        """缺日 K 的代码交给 broker。没连上、或这层客户端没有这个方法，就跳过。"""
        queue = getattr(self.broker, "queue_daily_bars", None)
        if queue is None:
            return
        try:
            connected = bool(self.broker.is_connected())
        except Exception:
            return
        if not connected:
            return
        from ibkr_engine.daily_backfill import symbols_missing_bars
        from ibkr_engine.us_session import last_us_equity_session

        syms = self.list_bar_symbols()
        as_of = last_us_equity_session(self.clock.now_et())
        sig = (as_of, tuple(syms))
        now_mono = time.monotonic()
        prev_sig, prev_ts = getattr(self, "_daily_bars_check_state", (None, 0.0))
        if prev_sig == sig and (now_mono - prev_ts) < 60.0:
            return
        self._daily_bars_check_state = (sig, now_mono)

        missing = symbols_missing_bars(self.cfg.data_dir, syms, as_of)
        if missing:
            try:
                queue(missing)
            except Exception:
                log.exception("日 K 回填排队失败")

    def _panel_url(self) -> str:
        base = (self.cfg.panel_public_url or f"http://{self.cfg.panel_host}:{self.cfg.panel_port}").rstrip("/")
        if "#drafts" in base:
            return base
        return base + "/#drafts"

    def _grok(self, event: str, draft) -> None:
        payload = draft_event_payload(event, draft, self._panel_url())
        emit_grok(self.store, self.grokbot, f"grokbot:{event}:{draft.id}", event, payload)

    def _expire_drafts(self) -> None:
        for draft in self.store.expire_due():
            log.info("草稿过期 %s %s", draft.id, draft.symbol)
            self._grok(EVENT_DRAFT_EXPIRED, draft)

    def _fresh_quote_list(self) -> list[Quote]:
        now = self.clock.now_utc()
        fresh: list[Quote] = []
        stale = False
        try:
            raw = list(self.broker.quotes())
        except Exception:
            log.warning("读取 broker.quotes 失败，本轮视为无新鲜行情", exc_info=True)
            return []
        for quote in raw:
            if quote_is_fresh(quote, now, self.cfg.quote_max_age_sec):
                fresh.append(quote)
            else:
                stale = True
        if stale or (raw and not fresh):
            self.store.mark_pending_quotes_stale()
        return fresh

    def _issue_drafts(self, quotes: dict, positions: list[Position], pnl: AccountPnL) -> None:
        if getattr(self.strategy, "requires_fresh_quotes", False) and not self.broker.is_connected():
            log.info("未连接，不出新草稿")
            return
        builder = getattr(self.strategy, "build_intents", None)
        if builder is not None:
            fresh = self._fresh_quote_list()
            if not fresh:
                log.info("行情过期或没有行情，不出新草稿")
                return
            intents = builder(
                fresh,
                positions,
                clock=self.clock,
                daily_pnl=pnl.daily_pnl,
                cfg=self.cfg,
                store=self.store,
            )
        else:
            signals = self.strategy.evaluate(quotes, {p.symbol: p for p in positions})
            intents = decide(signals, positions, clock=self.clock)
        self._commit_intents(intents, positions, pnl.daily_pnl)

    def _commit_intents(self, intents: list[OrderIntent], positions: list[Position], daily_pnl: float) -> None:
        today = self.clock.today_et().isoformat()
        now = self.clock.now_utc()
        for intent in intents:
            if self.store.drafts_created_on(today) >= int(self.cfg.max_drafts_per_day):
                log.warning("今日草稿已达上限 %s，不再出新草稿", self.cfg.max_drafts_per_day)
                break
            cooldown = int((intent.extra or {}).get("cooldown_sec") or self.cfg.draft_cooldown_sec)
            last = self.store.latest_draft_for_rule(intent.rule_id)
            if last is not None and cooldown > 0:
                created = _parse_ts(last.created_at)
                if created is not None and (now - created).total_seconds() < cooldown:
                    if last.idempotency_key != intent.idempotency_key:
                        log.info("规则 %s 冷却中，跳过", intent.rule_id)
                        continue
            verdict = check_risk(intent, positions, daily_pnl, self.cfg)
            if not verdict.ok:
                log.warning("风险门拦截 %s %s", verdict.gate, verdict.message)
                key = f"risk:{today}:{intent.rule_id}:{verdict.gate}"
                event = EVENT_CIRCUIT if verdict.gate == "daily_loss" else EVENT_RISK_GATE
                emit(
                    self.store,
                    self.notifier,
                    key,
                    event,
                    {
                        "gate": verdict.gate,
                        "message": verdict.message,
                        "symbol": intent.symbol,
                        "rule_id": intent.rule_id,
                    },
                )
                continue
            lines = explain_risk(
                intent,
                positions,
                daily_pnl,
                self.cfg,
                drafts_today=self.store.drafts_created_on(today),
                max_drafts_per_day=int(self.cfg.max_drafts_per_day),
            )
            extra = dict(intent.extra or {})
            extra["risk_checks"] = lines
            intent = OrderIntent(
                idempotency_key=intent.idempotency_key,
                strategy_id=intent.strategy_id,
                rule_id=intent.rule_id,
                symbol=intent.symbol,
                con_id=intent.con_id,
                side=intent.side,
                qty=intent.qty,
                order_type=intent.order_type,
                limit_price=intent.limit_price,
                reason=intent.reason,
                target_qty=intent.target_qty,
                current_qty=intent.current_qty,
                notional_usd=intent.notional_usd,
                example=intent.example,
                tif=intent.tif,
                outside_rth=intent.outside_rth,
                sec_type=intent.sec_type,
                expires_at=intent.expires_at,
                multiplier=intent.multiplier,
                expiry=intent.expiry,
                strike=intent.strike,
                right=intent.right,
                extra=extra,
            )
            draft, created = self.store.create_draft(intent)
            if created and draft.state == DraftState.DRAFT:
                published = self.store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
                self._grok(EVENT_DRAFT_PENDING, published)
            elif draft.state == DraftState.DRAFT:
                # 崩溃后可能停在 DRAFT。过期单不补发。
                self.store.publish_drafts()

    def _persist_nav(self, pnl: AccountPnL) -> None:
        if pnl.net_liquidation <= 0:
            return
        self.store.upsert_daily_nav(
            self.clock.today_et().isoformat(),
            pnl.net_liquidation,
            pnl.daily_pnl,
        )

    def _after_report_time(self) -> bool:
        now = self.clock.now_et()
        raw = self.cfg.daily_report_after_et or "16:00"
        try:
            hh_s, mm_s = raw.split(":", 1)
            threshold = (int(hh_s), int(mm_s[:2]))
        except (TypeError, ValueError):
            threshold = (16, 0)
        return (now.hour, now.minute) >= threshold

    def _emit_panel_alerts(self, pnl: AccountPnL, positions: list[Position]) -> None:
        today = self.clock.today_et().isoformat()
        level = self._severity(pnl)
        if level in {"yellow", "orange", "red"}:
            emit(
                self.store,
                self.notifier,
                f"cushion:{level}:{today}",
                EVENT_MARGIN_CUSHION,
                {
                    "level": level,
                    "cushion": pnl.cushion,
                    "excess_liquidity": pnl.excess_liquidity,
                    "net_liquidation": pnl.net_liquidation,
                },
            )
        for ex in self._executions_today():
            emit(
                self.store,
                self.notifier,
                f"trade:{ex.exec_id}",
                EVENT_TRADE_ALERT,
                {
                    "exec_id": ex.exec_id,
                    "symbol": ex.symbol,
                    "side": ex.side,
                    "qty": ex.qty,
                    "price": ex.price,
                },
            )
        days = int(self.cfg.option_expiry_alert_days or 3)
        today_d = self.clock.today_et()
        for pos in positions:
            if pos.sec_type != "OPT" or not pos.expiry:
                continue
            try:
                exp = date.fromisoformat(pos.expiry[:10])
            except ValueError:
                continue
            left = (exp - today_d).days
            if 0 <= left <= days:
                emit(
                    self.store,
                    self.notifier,
                    f"expiry:{pos.con_id}:{pos.expiry}:{today}",
                    EVENT_OPTION_EXPIRY,
                    {
                        "symbol": pos.symbol,
                        "con_id": pos.con_id,
                        "expiry": pos.expiry,
                        "days": left,
                    },
                )

    def _maybe_daily_report(self, pnl: AccountPnL, positions: list[Position]) -> None:
        if not self._after_report_time():
            return
        day = self.clock.today_et().isoformat()
        md = daily_report_markdown(
            day_et=day,
            pnl=pnl,
            positions=positions,
            executions=self._executions_today(),
            history=self._history_block(),
        )
        self.store.save_daily_report(day, md)

    def _observe(self) -> None:
        for order in self.broker.open_orders():
            before = self.store.match_open_order(order, engine_client_id=self.cfg.ib_client_id)
            prev = before.state if before is not None else None
            try:
                updated = self.store.observe_order(order, engine_client_id=self.cfg.ib_client_id)
            except IllegalTransition:
                log.exception("观察订单状态转移失败 ib_order_id=%s", order.ib_order_id)
                continue
            if updated is not None:
                self._remember_ib_warnings(updated, int(order.ib_order_id))
                updated = self.store.get_draft(updated.id) or updated
            if (
                updated is not None
                and prev == DraftState.PENDING_CONFIRM
                and updated.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}
            ):
                self._grok(EVENT_DRAFT_MATCHED, updated)
            if updated is not None and prev != updated.state:
                if updated.state == DraftState.PARTIAL_FILL:
                    self._grok(EVENT_DRAFT_PARTIAL, updated)
                elif updated.state == DraftState.FILLED:
                    self._grok(EVENT_DRAFT_FILLED, updated)
        for ex in self.broker.executions():
            try:
                ask = getattr(self.broker, "execution_from_request", None)
                from_request = bool(ask(ex.exec_id)) if callable(ask) else False
                self.store.observe_execution(
                    ex,
                    now=self.clock.now_utc(),
                    from_request=from_request,
                    engine_client_id=self.cfg.ib_client_id,
                )
            except IllegalTransition:
                log.exception("观察成交状态转移失败 exec=%s", ex.exec_id)


def _outcome_dict(outcome) -> dict:
    return {
        "ok": outcome.ok,
        "status": outcome.status,
        "message": outcome.message,
        "order_id": outcome.order_id,
        "warnings": outcome.warnings or [],
        "margin": outcome.margin,
        "need_ack": outcome.need_ack,
    }
