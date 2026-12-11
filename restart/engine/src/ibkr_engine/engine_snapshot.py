"""Engine 状态快照、持仓/成交/挂单/草稿视图拼装与增量缓存协作模块（纯只读序列化，绝不报单）。"""

from __future__ import annotations

import copy
import logging
import threading
from datetime import date, datetime

from ibkr_engine.account_cards import build_account_cards, card_catalog
from ibkr_engine.alarm_notices import alarm_message_view, panel_alarm_items, parse_alarm_message_id
from ibkr_engine.analytics import (
    cushion_threshold_phrase,
    daily_pnl_pct,
    greeks_summary,
    historical_periods,
    max_drawdown,
    nav_svg_points,
    severity_band,
    sharpe_ratio,
)
from ibkr_engine.clock import ET
from ibkr_engine.company_names import cached_company_names, contract_label, display_company_name, lookup_company
from ibkr_engine.constants import GREEKS_INSUFFICIENT, NAV_INSUFFICIENT, DraftState
from ibkr_engine.expected_range import position_range_fields, quote_range_fields
from ibkr_engine.fill_notices import notice_view
from ibkr_engine.fills import (
    CachedFillsList,
    default_fill_day,
    execution_from_row,
    merge_views,
    moment_of,
    on_exact_session,
    view_from_execution,
    view_from_row,
)
from ibkr_engine.grokbot import panel_grokbot_status
from ibkr_engine.listfmt import cost_amount, is_fresh
from ibkr_engine.models import AccountPnL, EngineStatus, Position, is_manual_order, order_source_zh
from ibkr_engine.position_protection import summarize_position_protection
from ibkr_engine.quote_display import apply_position_quote, positions_stamp_text
from ibkr_engine.state_machine import _parse_ts
from ibkr_engine.us_session import equity_trade_date, last_us_equity_session, session_status
from ibkr_engine.version_info import get_build_info

log = logging.getLogger("ibkr_engine")


class EngineSnapshotMixin:
    def _nav_series(self) -> list[tuple[date, float]]:
        return [(date.fromisoformat(day), nav) for day, nav, _pnl in self.store.list_daily_nav()]

    def _flow_series(self) -> list[tuple[date, float]]:
        out: list[tuple[date, float]] = []
        for day, amount in self.store.list_daily_flows():
            try:
                out.append((date.fromisoformat(day), float(amount)))
            except ValueError:
                continue
        return out

    def _history_block(self) -> dict:
        today = self.clock.today_et()
        stamp = (self.store.nav_stamp(), today.isoformat())
        cached = getattr(self, "_history_block_cache", None)
        if cached is not None and cached[0] == stamp:
            return copy.deepcopy(cached[1])
        series = self._nav_series()
        block = {
            "periods": historical_periods(series, today, flows=self._flow_series()),
            "max_drawdown": max_drawdown(series),
            "sharpe": sharpe_ratio(series),
            "nav_points": nav_svg_points(series),
            "nav_days": len(series),
            "return_note": "金额 = 期末净值 − 期初净值 − 区间出入金；百分比 = 剔除出入金后的日收益链式相乘（TWR）",
        }
        self._history_block_cache = (stamp, block)
        return copy.deepcopy(block)

    def _severity(self, pnl: AccountPnL) -> str:
        return severity_band(
            pnl.highest_severity,
            pnl.cushion,
            self.cfg.cushion_yellow,
            self.cfg.cushion_orange,
            self.cfg.cushion_red,
        )

    def _fill_views(self) -> list[dict]:
        """库里的全部成交，再叠上还没写入的实时回报。按 execId 去重，带 O(1) 变更缓存。"""
        now = self.clock.now_et()
        engine_id = int(self.cfg.ib_client_id)
        exec_stamp = self.store.executions_stamp()
        fallback_day = last_us_equity_session(now).isoformat()
        stored_key = (exec_stamp, engine_id, fallback_day)
        stored_cache = getattr(self, "_stored_fills_cache", None)
        if stored_cache is not None and stored_cache[0] == stored_key:
            stored_by_id = stored_cache[1]
        else:
            stored_by_id = {}
            for row in self.store.list_observed_executions():
                view = view_from_row(row, engine_id, now)
                stored_by_id[view["exec_id"]] = view
            self._stored_fills_cache = (stored_key, stored_by_id)

        live_execs = list(self.broker.executions()) if self.broker.is_connected() else []
        live_stamp = tuple(
            (
                ex.exec_id,
                ex.qty,
                ex.price,
                getattr(ex, "commission", None),
                getattr(ex, "realized_pnl", None),
                int(getattr(ex, "perm_id", 0) or 0),
                int(ex.ib_order_id or 0),
                getattr(ex, "time", None),
            )
            for ex in live_execs
        )
        full_key = (stored_key, live_stamp)
        full_cache = getattr(self, "_full_fills_cache", None)
        if full_cache is not None and full_cache[0] == full_key:
            return full_cache[1]

        if live_execs:
            by_id = dict(stored_by_id)
            for ex in live_execs:
                view = view_from_execution(ex, engine_id, now)
                prev = by_id.get(ex.exec_id)
                by_id[ex.exec_id] = view if prev is None else merge_views(prev, view)
            rows = list(by_id.values())
        else:
            rows = list(stored_by_id.values())
        rows.sort(key=lambda item: item.get("time_sort") or "", reverse=True)
        wrapped = CachedFillsList(rows)
        self._full_fills_cache = (full_key, wrapped)
        return wrapped

    def _count_total_unread(self, views: list[dict], news_alerts: dict | None) -> int:
        alerts = (news_alerts.get("alerts") or []) if isinstance(news_alerts, dict) else []
        return sum(1 for item in views if not item.get("read")) + sum(1 for a in alerts if isinstance(a, dict) and not a.get("read"))

    def fill_notice_payload(self) -> dict:
        self._sync_panel_alarms()
        views = self._message_views()
        news_mon = getattr(self, "news_monitor", None)
        news_alerts = news_mon.alerts_snapshot() if news_mon is not None else None
        out = {"ok": True, "notices": views, "unread": self._count_total_unread(views, news_alerts)}
        if news_alerts is not None:
            out["news_alerts"] = news_alerts
        return out

    def mark_message_read(self, notice_id: str | None) -> None:
        news_mon = getattr(self, "news_monitor", None)
        if notice_id and str(notice_id).startswith("news:"):
            if news_mon is not None and hasattr(news_mon, "mark_alerts_read"):
                news_mon.mark_alerts_read(str(notice_id))
            return
        parsed = parse_alarm_message_id(notice_id or "")
        if parsed:
            self.store.mark_alarm_notices_read(parsed[0], parsed[1])
            return
        if notice_id:
            self.store.mark_fill_notices_read(notice_id)
            return
        self.store.mark_fill_notices_read(None)
        self.store.mark_alarm_notices_read(None)
        if news_mon is not None and hasattr(news_mon, "mark_alerts_read"):
            news_mon.mark_alerts_read(None)

    def clear_message(self, notice_id: str | None) -> None:
        news_mon = getattr(self, "news_monitor", None)
        if notice_id and str(notice_id).startswith("news:"):
            if news_mon is not None and hasattr(news_mon, "clear_alerts"):
                news_mon.clear_alerts(str(notice_id))
            return
        parsed = parse_alarm_message_id(notice_id or "")
        if parsed:
            self.store.dismiss_alarm_notices(parsed[0], parsed[1])
            return
        if notice_id:
            self.store.clear_fill_notices(notice_id)
            return
        self.store.clear_fill_notices(None)
        self.store.dismiss_alarm_notices(None)
        if news_mon is not None and hasattr(news_mon, "clear_alerts"):
            news_mon.clear_alerts(None)

    def _message_views(self) -> list[dict]:
        fills = self._fill_notice_views()
        alarms = [alarm_message_view(row) for row in self.store.list_alarm_notices()]
        pinned = [item for item in alarms if item.get("pinned")]
        rest = [item for item in alarms if not item.get("pinned")]
        return pinned + fills + rest

    def _cushion_phrase(self) -> str:
        return cushion_threshold_phrase(
            self.cfg.cushion_yellow,
            self.cfg.cushion_orange,
            self.cfg.cushion_red,
        )

    def _sync_panel_alarms(self) -> None:
        sync_lock = getattr(self, "_alarm_sync_lock", None)
        if sync_lock is None:
            sync_lock = threading.Lock()
            self._alarm_sync_lock = sync_lock
        with sync_lock:
            connected = bool(self.broker.is_connected())
            if connected:
                self._saw_connection = True
            retired_seq: dict[str, int] = {}
            cleared_edge_seq: dict[str, int] = {}
            retired: list[str] = []
            cleared_edges: list[str] = []
            snap_sync = getattr(self.broker, "snapshot_alarm_sync", None)
            ack_sync = getattr(self.broker, "ack_alarm_sync", None)
            use_atomic_sync = callable(snap_sync) and callable(ack_sync)
            if use_atomic_sync:
                try:
                    raw_alarms, retired_seq, cleared_edge_seq = snap_sync()
                    raw_alarms = list(raw_alarms or [])
                    retired = [str(key) for key in (retired_seq or {}) if key]
                    cleared_edges = [str(key) for key in (cleared_edge_seq or {}) if key]
                except Exception:
                    raw_alarms = []
                    use_atomic_sync = False
            if not use_atomic_sync:
                try:
                    raw_alarms = list(self._broker_field("ib_alarms", []) or [])
                except Exception:
                    raw_alarms = []
                take = getattr(self.broker, "take_retired_alarms", None)
                if callable(take):
                    try:
                        retired = [str(key) for key in (take() or []) if key]
                    except Exception:
                        retired = []
            pnl = self.broker.pnl() if connected else None
            level = self._severity(pnl) if pnl is not None else "unknown"
            cushion = None if pnl is None else pnl.cushion
            active = panel_alarm_items(
                raw_alarms,
                connected=connected,
                saw_connection=self._saw_connection,
                severity=level,
                cushion=cushion,
                phrase=self._cushion_phrase(),
            )
            tracker = getattr(self, "api_health", None)
            has_margin = level in {"yellow", "orange", "red"}
            if tracker is not None:
                tracker_items = tracker.alarm_items(has_engine_margin_alarm=has_margin, cushion=cushion)
                active.extend(tracker_items)
            active_keys = {str(item.get("key") or "") for item in active if isinstance(item, dict) and item.get("key")}
            known_retired = set(tracker.known_retired_unknown_keys()) if tracker is not None else set()
            auto_retirable = {
                "pacer_per_sec",
                "pacer_per_min",
                "pacer_backoff",
                "farm-down-2103",
                "farm-down-2105",
                "farm-down-2157",
                "gateway-frozen",
            }
            for row in self.store.list_alarm_notices():
                akey = str(row["alarm_key"] or "")
                if akey in known_retired:
                    retired.append(akey)
                elif akey == "ib-2148:cushion" and akey not in active_keys and (
                    has_margin or (cushion is not None and float(cushion) >= 0.105)
                ):
                    retired.append(akey)
                elif (
                    not bool(row["active"])
                    and akey not in active_keys
                    and (akey in auto_retirable or akey.startswith("scanner-cancel-"))
                ):
                    # 仅对具备数据库已恢复证据（active=0）且属于显式可自动退役白名单的残留瞬态项执行幂等清理。
                    retired.append(akey)
            self.store.sync_alarm_notices(active, retired, cleared_edges=cleared_edges)
            if use_atomic_sync:
                ack_sync(retired_seq, cleared_edge_seq)

    def _fill_notice_views(self) -> list[dict]:
        engine_id = int(self.cfg.ib_client_id)
        return [notice_view(row, engine_id) for row in self.store.list_fill_notices()]

    def _executions_today(self) -> list[dict[str, object]]:
        """当前活跃交易日（23×5 开市期按 equity_trade_date，休市期回退最近交易日）的成交。"""
        now_et = self.clock.now_et()
        session = equity_trade_date(now_et) if not session_status(now_et).get("closed") else last_us_equity_session(now_et)
        exec_stamp = self.store.executions_stamp()
        today_key = (exec_stamp, session.isoformat())
        today_cache = getattr(self, "_stored_today_execs_cache", None)
        if today_cache is not None and today_cache[0] == today_key:
            stored_today = today_cache[1]
        else:
            stored_today = []
            for row in self.store.list_observed_executions():
                moment = moment_of(str(row["exec_time"] or ""), str(row["at"] or ""))
                if moment is not None and on_exact_session(moment, session):
                    stored_today.append(execution_from_row(row))
            self._stored_today_execs_cache = (today_key, tuple(stored_today))
            stored_today = self._stored_today_execs_cache[1]

        out = []
        seen: set[str] = set()
        if self.broker.is_connected():
            for ex in self.broker.executions():
                when = ex.time
                if when is not None and when.tzinfo is None:
                    when = when.replace(tzinfo=ET)
                if on_exact_session(when, session):
                    out.append(ex)
                    seen.add(ex.exec_id)
        for ex in stored_today:
            if ex.exec_id not in seen:
                out.append(ex)
        return out

    def status(self) -> EngineStatus:
        counts = self.store.draft_counts()
        pnl = self.broker.pnl() if self.broker.is_connected() else AccountPnL(0.0, 0.0, 0.0)
        accounts = []
        try:
            accounts = self.broker.managed_accounts_masked()
        except Exception:
            accounts = []
        ro = self.broker.readonly_status()
        self._readonly = ro
        circuit = False
        quotes_delayed = False
        if self.broker.is_connected():
            try:
                quotes_delayed = any(getattr(q, "delayed", False) for q in self.broker.quotes()) or any(
                    getattr(p, "delayed", False) for p in self.broker.positions()
                )
            except Exception:
                quotes_delayed = False
        stats = self._broker_field("request_stats", {})
        alarms = self._broker_field("ib_alarms", [])
        account_ready = bool(self._broker_field("account_ready", True))
        connectivity = str(self._broker_field("connectivity_state", "disconnected" if not self.broker.is_connected() else "ok"))
        build = get_build_info()
        return EngineStatus(
            paused=self.store.is_paused(),
            connected=self.broker.is_connected(),
            account_mode=self.cfg.account_mode,
            account_mode_zh=self.cfg.account_mode_zh,
            ib_host=self.cfg.ib_host,
            ib_port=self.cfg.ib_port,
            account_masked=(accounts[0] if accounts else ""),
            last_heartbeat_utc=self._last_heartbeat_utc,
            daily_pnl=pnl.daily_pnl,
            circuit_open=circuit,
            draft_counts=counts,
            pending_confirm=int(counts.get("PENDING_CONFIRM", 0)),
            version=str(build.get("version") or ""),
            readonly=ro,
            readonly_warning=ro.warning,
            panel_auth=self.cfg.panel_auth,
            panel_access_zh=self.cfg.panel_access_zh,
            quotes_delayed=quotes_delayed,
            connectivity_state=connectivity,
            account_ready=account_ready,
            needs_owner_2fa=self._needs_owner_2fa,
            in_maintenance=self._in_maintenance,
            ib_alarms=list(alarms or []),
            request_stats=dict(stats or {}),
            api_health=self.api_health.summary() if getattr(self, "api_health", None) is not None else {},
            git_sha=str(build.get("git_sha") or ""),
            git_commit_date=str(build.get("git_commit_date") or ""),
            git_dirty=bool(build.get("git_dirty")),
            version_display=str(build.get("display") or ""),
        )

    def snapshot(self) -> dict:
        self._sync_panel_alarms()
        st = self.status()
        positions = self.broker.positions() if self.broker.is_connected() else []
        orders = self.broker.open_orders() if self.broker.is_connected() else []
        from ibkr_engine.order_history_store import amend_counts_by_order

        amend_counts = amend_counts_by_order(getattr(self.store, "conn", None))
        pnl = self.broker.pnl() if self.broker.is_connected() else AccountPnL(0.0, 0.0, 0.0)
        asof = str(self._broker_field("account_asof", "") or "")
        history = self._history_block()
        greeks = greeks_summary(positions)
        daily_pct = daily_pnl_pct(pnl.net_liquidation, pnl.daily_pnl)
        level = self._severity(pnl)
        flex = self._flex_snapshot()
        fills = self._fill_views()
        fills_day = default_fill_day(fills, self.clock.now_et())
        fill_notices = self._fill_notice_views()
        messages = self._message_views()
        stamps = {
            "account": {
                "source": "reqAccountSummary / updateAccountValue",
                "cadence": "约 3 分钟",
                "asof": asof,
                "updated_at": pnl.updated_at,
            },
            "pnl": {
                "source": "reqPnL",
                "cadence": "实时",
                "updated_at": pnl.updated_at,
            },
            "daily_pnl_pct": {
                "source": "自算 dailyPnL ÷ (NLV − dailyPnL)",
                "note": "近似上一交易日净值；当天出入金会偏差",
            },
            "positions": {
                "source": "updatePortfolio",
                "cadence": "约 3 分钟",
                "text": positions_stamp_text(session_status(self.clock.now_et()), self._latest_quote_ts()),
            },
            "orders": {
                "source": "reqAllOpenOrders + 实时 openOrder/orderStatus",
                "cadence": f"对账 {self.cfg.reconcile_sec:g} 秒兜底，手动单实时推送",
            },
            "executions": {
                "source": "observed_executions + reqExecutions",
                "cadence": (
                    f"成交页默认 {fills_day}"
                    f" · 对账 {self.cfg.reconcile_sec:g} 秒 + 实时写入"
                ),
            },
            "nav_curve": {
                "source": "Flex 按日净值 + 本地面板每日快照",
                "note": "金额已扣出入金；百分比为 TWR。最大回撤按净值曲线。",
            },
        }
        card_now = self.clock.now_utc()
        card_cushion = pnl.cushion
        all_drafts = self.store.list_drafts()

        def pub(draft: dict[str, object]) -> dict[str, object]:
            return _draft(draft, now=card_now, cfg=self.cfg, cushion=card_cushion)

        open_order_rows = self._open_order_rows(orders, amend_counts=amend_counts)
        return {
            "status": {
                "paused": st.paused,
                "connected": st.connected,
                "account_mode": st.account_mode,
                "account_mode_zh": st.account_mode_zh,
                "account_mode_banner": self.cfg.account_mode_banner,
                "ib_host": st.ib_host,
                "ib_port": st.ib_port,
                "account_masked": st.account_masked,
                "last_heartbeat_utc": st.last_heartbeat_utc,
                "daily_pnl": st.daily_pnl,
                "circuit_open": st.circuit_open,
                "pending_confirm": st.pending_confirm,
                "draft_counts": st.draft_counts,
                "version": st.version,
                "git_sha": st.git_sha,
                "git_commit_date": st.git_commit_date,
                "git_dirty": st.git_dirty,
                "version_display": st.version_display,
                "readonly_confirmed": st.readonly.confirmed,
                "readonly_warning": st.readonly_warning,
                "software_guard": True,
                "panel_auth": st.panel_auth,
                "panel_access_zh": st.panel_access_zh,
                "quotes_delayed": st.quotes_delayed,
                "connectivity_state": st.connectivity_state,
                "account_ready": st.account_ready,
                "needs_owner_2fa": st.needs_owner_2fa,
                "in_maintenance": st.in_maintenance,
                "ib_alarms": st.ib_alarms,
                "ib_alarm_hot": any(
                    isinstance(item, dict) and str(item.get("kind") or "") != "hint" and item.get("key") != "delayed-354"
                    for item in (st.ib_alarms or [])
                ),
                "request_stats": st.request_stats,
                "api_health": st.api_health,
                "values_trustworthy": bool(st.account_ready),
                "client_id": self.cfg.ib_client_id,
                "master_client_id": self.cfg.master_client_id,
                "severity_level": level,
                "grokbot": panel_grokbot_status(
                    self.cfg.grokbot_webhook_url,
                    self.cfg.grokbot_webhook_key,
                ),
            },
            "positions": self._position_views(
                positions,
                nlv=pnl.net_liquidation,
                open_orders=open_order_rows,
            ),
            "day_ranges": self._day_ranges(),
            "open_orders": open_order_rows,
            "executions_today": [_exec(e) for e in self._executions_today()],
            "fills": fills,
            "fills_default_day": fills_day,
            "fill_notices": fill_notices,
            "fill_notice_unread": sum(1 for item in fill_notices if not item.get("read")),
            "messages": messages,
            "message_unread": self._count_total_unread(
                messages,
                self.news_monitor.alerts_snapshot() if getattr(self, "news_monitor", None) is not None else None,
            ),
            "news_alerts": (
                self.news_monitor.alerts_snapshot()
                if getattr(self, "news_monitor", None) is not None
                else {"seeded": False, "seeded_epoch": 0, "alert_seq": 0, "active_tier": "free", "active_tier_zh": "免费实时", "active_sources": [], "folded_count": 0, "alerts": []}
            ),
            "cushion_thresholds": {
                "yellow": self.cfg.cushion_yellow,
                "orange": self.cfg.cushion_orange,
                "red": self.cfg.cushion_red,
                "phrase": self._cushion_phrase(),
            },
            "pnl": {
                "daily": pnl.daily_pnl,
                "daily_pct": daily_pct,
                "daily_pct_note": "当日盈亏 ÷ (净值 − 当日盈亏)，近似上一交易日净值；当天出入金会偏差",
                "unrealized": pnl.unrealized_pnl,
                "realized": pnl.realized_pnl,
                "net_liquidation": pnl.net_liquidation,
                "excess_liquidity": pnl.excess_liquidity,
                "init_margin": pnl.init_margin,
                "maint_margin": pnl.maint_margin,
                "cushion": pnl.cushion,
                "highest_severity": pnl.highest_severity,
                "severity_level": level,
                "updated_at": pnl.updated_at,
                "account_asof": asof,
            },
            "history": history,
            "greeks": greeks,
            "flex": flex,
            "reports": self.store.list_daily_reports(),
            "session": session_status(self.clock.now_et()),
            "stamps": stamps,
            "labels": {
                "insufficient": NAV_INSUFFICIENT,
                "greeks_insufficient": GREEKS_INSUFFICIENT,
            },
            "drafts": [pub(d) for d in all_drafts],
            "drafts_pending": [pub(d) for d in self._drafts_pending(all_drafts)],
            "drafts_open": [pub(d) for d in self._drafts_open(all_drafts)],
            "drafts_done_today": [pub(d) for d in self._drafts_done_today(all_drafts)],
            "ai_drafts": [pub(d) for d in self._ai_drafts(all_drafts)],
            "rules": self._rules_public(),
            "rules_banner": self._rules_banner(),
            "chat_notice": self.store.get_meta("chat_notice", ""),
            "confirm_notice": self.store.get_meta("confirm_notice", ""),
            "account_cards": build_account_cards(self._account_extra()),
            "account_card_catalog": card_catalog(),
            "watchlist": self.watchlist_public(),
        }

    def _account_extra(self) -> dict:
        extra = self._broker_field("account_extra", {}) or {}
        return extra if isinstance(extra, dict) else {}

    def stock_detail(self, symbol: str, chart: str = "day", use_rth: int = 1, full: bool = False) -> dict:
        """个股详情页（#52 / #81）。只读拼装，不发单。"""
        from ibkr_engine.stock_detail import build_stock_detail

        return build_stock_detail(self, symbol, chart=chart, use_rth=use_rth, full=full)

    def _rules_public(self) -> list:
        fn = getattr(self.strategy, "rules_public", None)
        if fn is None:
            return []
        try:
            return list(fn())
        except Exception:
            log.exception("读取规则列表失败")
            return []

    def _rules_banner(self) -> str:
        if getattr(self.strategy, "example", False):
            return ""
        rules = self._rules_public()
        if not any(bool(row.get("effective")) for row in rules):
            return "规则未启用"
        return ""

    def _open_order_rows(
        self,
        orders: list,
        *,
        amend_counts: tuple[dict[int, int], dict[int, int]] | None = None,
    ) -> list[dict]:
        action_store = getattr(self, "_order_action_previews", None)
        if action_store is not None:
            try:
                action_store.reconcile_pending_actions(orders)
            except Exception:
                pass
        rows: list[dict] = []
        for o in orders:
            row = self._order_row(o, amend_counts=amend_counts)
            if action_store is not None and not row.get("manual"):
                from ibkr_engine.trading.order_checks import order_identity_key

                pa = action_store.has_pending_action(order_identity_key(o), str(row.get("draft_id") or ""))
                if pa is not None:
                    row["pending_action"] = {
                        "op": pa["op"],
                        "status": pa["status"],
                        "order_id": pa["order_id"],
                    }
            rows.append(row)
        return rows

    def _order_row(
        self,
        order,
        *,
        amend_counts: tuple[dict[int, int], dict[int, int]] | None = None,
    ) -> dict:
        draft = self.store.match_open_order(
            order, now=self.clock.now_utc(), engine_client_id=self.cfg.ib_client_id
        )
        manual = is_manual_order(order, self.cfg.ib_client_id)
        from ibkr_engine.trading.bracket import children_need_cancel

        can_act = (
            not manual
            and draft is not None
            and (
                draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL}
                or (draft.state == DraftState.FILLED and children_need_cancel(draft))
            )
        )
        if draft is None:
            match_zh = "无对应草稿"
        else:
            match_zh = f"草稿 {draft.id[:8]}"
        warnings: list = []
        if int(order.ib_order_id or 0) > 0:
            warnings = self._order_warning_map().get(int(order.ib_order_id)) or []
        extra = dict(draft.extra or {}) if draft is not None else {}
        row = _ord(order, match_zh, warnings)
        row["source_zh"] = order_source_zh(order, self.cfg.ib_client_id)
        row["manual"] = manual
        row["draft_id"] = draft.id if can_act else ""
        row["can_act"] = can_act

        # 优先使用 IB openOrder 实际回报的合约与委托属性；仅缺失时才回退到对应腿或草稿，未知保留空值。
        leg_info: dict | None = None
        leg_role = ""
        if draft is not None:
            from ibkr_engine.trading.bracket import extra_leg, read_record, role_of_order_id

            rec = read_record(self.store.conn, draft)
            if rec and int(order.ib_order_id or 0):
                leg_role = role_of_order_id(self.store.conn, draft, int(order.ib_order_id))
                if leg_role in {"take_profit", "stop_loss"}:
                    leg_info = extra_leg(draft, leg_role)

        ib_sec = str(getattr(order, "sec_type", "") or "").upper()
        sec_type = ib_sec or (str(extra.get("sec_type") or "").upper() if draft is not None else "") or "STK"
        expiry = str(getattr(order, "expiry", "") or "") or (str(extra.get("expiry") or "") if draft is not None else "")
        strike = float(getattr(order, "strike", 0) or 0) or (float(extra.get("strike") or 0) if draft is not None else 0.0)
        right = str(getattr(order, "right", "") or "").upper()[:1] or (
            str(extra.get("right") or "").upper()[:1] if draft is not None else ""
        )
        raw_mult = float(getattr(order, "multiplier", 0) or 0)
        multiplier = raw_mult or (float(extra.get("multiplier") or 0) if draft is not None else (100.0 if sec_type == "OPT" else 1.0))
        local_sym = str(getattr(order, "local_symbol", "") or "") or (
            str(extra.get("local_symbol") or "") if draft is not None else ""
        )

        ib_otype = str(getattr(order, "order_type", "") or "").strip()
        leg_otype = str((leg_info or {}).get("order_type") or "").strip()
        draft_otype = str(draft.order_type or "").strip() if draft is not None and leg_role in {"", "parent"} else ""
        order_type = ib_otype or leg_otype or draft_otype

        ib_tif = str(getattr(order, "tif", "") or "").strip()
        tif = ib_tif or (str(extra.get("tif") or "").strip() if draft is not None else "")

        ib_aux = getattr(order, "aux_price", None)
        if ib_aux is not None and float(ib_aux) > 0:
            stop_price = float(ib_aux)
        elif leg_info and leg_info.get("stop_price") not in (None, ""):
            stop_price = float(leg_info["stop_price"])
        elif draft is not None and leg_role in {"", "parent"} and extra.get("stop_price") not in (None, ""):
            stop_price = float(extra["stop_price"])
        else:
            stop_price = None

        row["sec_type"] = sec_type
        row["expiry"] = expiry
        row["strike"] = strike
        row["right"] = right
        row["multiplier"] = multiplier
        row["local_symbol"] = local_sym
        row["contract_label"] = contract_label(order.symbol, sec_type, local_sym, expiry, strike, right)
        row["order_type"] = order_type
        row["stop_price"] = stop_price
        row["tif"] = tif
        row["oca_group"] = str(getattr(order, "oca_group", "") or "") or (
            str(extra.get("oca_group") or "") if draft is not None else ""
        )
        row["parent_id"] = int(getattr(order, "parent_id", 0) or 0)
        row["leg_role"] = leg_role
        row["notional_usd"] = float((leg_info or {}).get("notional_usd") or (draft.notional_usd if draft else 0) or 0)
        row["child_order_ids"] = extra.get("child_order_ids") or []
        from ibkr_engine.trading.order_checks import check_amend_qty_eligibility

        can_qty, qty_block = check_amend_qty_eligibility(draft=draft, live_order=order)
        if leg_role in {"take_profit", "stop_loss"}:
            can_qty, qty_block = False, "括号/OCA 关联单仅支持改价，改量请撤单重下防保护敞口错配"
        row["can_amend_qty"] = can_qty
        row["amend_qty_block_reason"] = qty_block
        row["draft_state"] = draft.state.value if draft is not None else ""
        if bool(getattr(order, "outside_rth", False)):
            row_rth = True
        elif leg_info is not None and "outside_rth" in leg_info:
            row_rth = bool(leg_info.get("outside_rth"))
        elif leg_role in {"take_profit", "stop_loss"} or int(getattr(order, "parent_id", 0) or 0) != 0:
            row_rth = bool(extra.get("outside_rth") if extra.get("oca_pair") else extra.get("child_outside_rth"))
        else:
            row_rth = bool(extra.get("outside_rth"))
        row["outside_rth"] = row_rth and sec_type != "OPT"
        if not row["conditions_summary"] and extra.get("conditions_zh"):
            row["conditions_summary"] = str(extra.get("conditions_zh") or "")
        if not row["reject_reason"] and extra.get("reject_reason"):
            row["reject_reason"] = str(extra.get("reject_reason") or "")
        row["partial_sent_warning"] = bool(extra.get("bracket_partial_sent") or extra.get("oca_partial_sent"))
        row["allowed_actions"] = _allowed_order_actions(
            manual=manual,
            can_act=can_act,
            order_type=order_type,
            draft_state=row["draft_state"],
            parent_id=row["parent_id"],
            oca_group=row["oca_group"],
            ib_order_id=int(row.get("ib_order_id") or 0),
        )
        if amend_counts is not None:
            by_perm, by_oid = amend_counts
            pid = int(row.get("perm_id") or 0)
            oid = int(row.get("ib_order_id") or 0)
            row["amend_count"] = int((by_perm.get(pid, 0) if pid > 0 else by_oid.get(oid, 0)) or 0)
        else:
            row["amend_count"] = 0
        return row

    def _order_warning_map(self) -> dict:
        fn = getattr(self.broker, "order_warnings", None)
        if not callable(fn):
            return {}
        try:
            raw = fn() or {}
        except Exception:
            return {}
        out: dict[int, list] = {}
        if not isinstance(raw, dict):
            return out
        for key, value in raw.items():
            try:
                order_id = int(key)
            except (TypeError, ValueError):
                continue
            texts = [str(item) for item in (value or []) if str(item).strip()]
            if texts:
                out[order_id] = texts
        return out

    def _remember_ib_warnings(self, draft, order_id: int) -> None:
        texts = self._order_warning_map().get(int(order_id or 0)) or []
        if draft is None or not texts:
            return
        extra = dict(draft.extra or {})
        old = [str(item) for item in (extra.get("ib_warnings") or [])]
        changed = False
        for text in texts:
            if text not in old:
                old.append(text)
                changed = True
        if not changed:
            return
        extra["ib_warnings"] = old
        self.store.set_extra(draft.id, extra)

    def _drafts_pending(self, drafts: list | None = None) -> list:
        source_list = drafts if drafts is not None else self.store.list_drafts()
        rows = []
        for draft in source_list:
            if draft.state not in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                continue
            if str((draft.extra or {}).get("source") or "") == "panel":
                continue
            rows.append(draft)
        return rows

    def _ai_drafts(self, drafts: list | None = None) -> list:
        """炒股小助写的草稿。待确认一直列着；其它状态只列今天处理过的。"""
        source_list = drafts if drafts is not None else self.store.list_drafts()
        today = self.clock.today_et().isoformat()
        rows = []
        for draft in source_list:
            extra = draft.extra or {}
            source = str(extra.get("source") or "")
            if source != "chat" and draft.strategy_id != "chat":
                continue
            if draft.state in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                rows.append(draft)
                continue
            stamp = _parse_ts(draft.updated_at) or _parse_ts(draft.created_at)
            if stamp is not None and stamp.astimezone(ET).date().isoformat() == today:
                rows.append(draft)
        return rows

    def _drafts_open(self, drafts: list | None = None) -> list:
        from ibkr_engine.trading.bracket import children_need_cancel

        source_list = drafts if drafts is not None else self.store.list_drafts()
        rows = []
        for draft in source_list:
            if draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL} and draft.ib_order_id:
                rows.append(draft)
            elif draft.state == DraftState.FILLED and children_need_cancel(draft):
                rows.append(draft)
        return rows

    def _drafts_done_today(self, drafts: list | None = None) -> list:
        source_list = drafts if drafts is not None else self.store.list_drafts()
        today = self.clock.today_et().isoformat()
        done = {
            DraftState.SUBMITTED,
            DraftState.PARTIAL_FILL,
            DraftState.FILLED,
            DraftState.CANCELLED,
            DraftState.VETOED,
            DraftState.EXPIRED,
        }
        from ibkr_engine.trading.bracket import children_need_cancel

        rows = []
        for draft in source_list:
            if draft.state not in done:
                continue
            if (draft.extra or {}).get("panel_audit_hidden"):
                continue
            if draft.state == DraftState.FILLED and children_need_cancel(draft):
                continue
            stamp = _parse_ts(draft.updated_at) or _parse_ts(draft.created_at)
            if stamp is not None and stamp.astimezone(ET).date().isoformat() == today:
                rows.append(draft)
        return rows

    def _quotes_indexed(self) -> dict:
        if not self.broker.is_connected():
            return {}
        try:
            quotes = list(self.broker.quotes())
        except Exception:
            return {}
        out: dict = {}
        for quote in quotes:
            sym = str(getattr(quote, "symbol", "") or "").strip().upper()
            if not sym:
                continue
            out[sym] = quote
            out[sym.replace(" ", ".")] = quote
            out[sym.replace(".", " ")] = quote
        return out

    def _day_ranges(self) -> dict:
        indexed = self._quotes_indexed()
        out = {}
        seen: set[int] = set()
        for quote in indexed.values():
            if id(quote) in seen:
                continue
            seen.add(id(quote))
            sym = str(getattr(quote, "symbol", "") or "").strip().upper().replace(" ", ".")
            if sym:
                out[sym] = quote_range_fields(quote)
        return out

    def _latest_quote_ts(self) -> datetime | None:
        latest: datetime | None = None
        for bucket in (self._quotes_indexed().values(), self._overnight_indexed().values()):
            for quote in bucket:
                stamp = getattr(quote, "ts", None)
                if not isinstance(stamp, datetime):
                    continue
                if latest is None or stamp > latest:
                    latest = stamp
        return latest

    def _overnight_indexed(self) -> dict:
        fn = getattr(self.broker, "overnight_quotes", None)
        if not callable(fn):
            return {}
        try:
            quotes = list(fn())
        except Exception:
            return {}
        out: dict = {}
        for quote in quotes:
            sym = str(getattr(quote, "symbol", "") or "").strip().upper()
            if sym:
                out[sym] = quote
        return out

    def _position_views(
        self,
        positions: list[Position],
        nlv: float = 0.0,
        open_orders: list[dict] | None = None,
    ) -> list[dict]:
        indexed = self._quotes_indexed()
        overnight = self._overnight_indexed()
        session = session_status(self.clock.now_et())
        connected = bool(self.broker.is_connected())
        active_orders = list(open_orders or [])
        stock_px: dict[str, float] = {}
        for pos in positions:
            if pos.sec_type == "OPT" or not pos.market_price or pos.market_price <= 0:
                continue
            stock_px[pos.symbol] = pos.market_price
        views = []
        for pos in positions:
            view = self._position_view(pos, nlv=nlv)
            quote = indexed.get(pos.symbol) or indexed.get(pos.symbol.replace(" ", ".")) or indexed.get(pos.symbol.replace(".", " "))
            view.update(position_range_fields(pos.sec_type, pos.market_price, quote, stock_px.get(pos.symbol)))
            apply_position_quote(
                view,
                quote,
                overnight.get(str(pos.symbol or "").upper()),
                session,
                connected=connected,
                nlv=nlv,
                cache=self._daily_cache,
                now=self.clock.now_et(),
            )
            prot = summarize_position_protection(pos, active_orders, connected=connected)
            view["protection"] = prot
            view["available_close_qty"] = prot["available_close_qty"]
            views.append(view)
        return views

    def _position_view(self, p: Position, nlv: float = 0.0) -> dict:
        view = _pos(p)
        table = cached_company_names(getattr(self.cfg, "company_names_path", None))
        entry = lookup_company(p.symbol, table)
        view["name_zh"] = entry.zh
        view["name_en"] = entry.en
        view["display_name"] = display_company_name(entry)
        view["long_name"] = entry.en
        view["cost_amount"] = cost_amount(p.avg_cost, p.qty)
        view["contract_label"] = contract_label(
            p.symbol, p.sec_type, p.local_symbol, p.expiry, p.strike, p.right
        )
        fresh = is_fresh(p.pnl_single_at)
        view["pnl_single_fresh"] = fresh
        if fresh and p.pnl_single_value is not None:
            view["market_value"] = p.pnl_single_value
            view["market_value_stale"] = False
            if nlv:
                view["weight_pct"] = p.pnl_single_value / float(nlv)
        else:
            view["market_value_stale"] = True
        if fresh and p.daily_pnl is not None:
            view["daily_pnl_stale"] = False
        else:
            view["daily_pnl_stale"] = True
        return view


def _pos(p: Position) -> dict:
    return {
        "symbol": p.symbol,
        "con_id": p.con_id,
        "qty": p.qty,
        "avg_cost": p.avg_cost,
        "market_price": p.market_price,
        "market_value": p.market_value,
        "unrealized_pnl": p.unrealized_pnl,
        "unrealized_pnl_pct": p.unrealized_pnl_pct,
        "sec_type": p.sec_type,
        "delayed": bool(getattr(p, "delayed", False)),
        "price_source": getattr(p, "price_source", "last"),
        "expiry": p.expiry,
        "strike": p.strike,
        "right": p.right,
        "multiplier": p.multiplier,
        "local_symbol": p.local_symbol,
        "weight_pct": p.weight_pct,
        "delta": p.delta,
        "gamma": p.gamma,
        "theta": p.theta,
        "vega": p.vega,
        "updated_at": p.updated_at,
        "daily_pnl": p.daily_pnl,
        "daily_pnl_pct": p.daily_pnl_pct,
        "pnl_single_value": p.pnl_single_value,
        "pnl_single_at": p.pnl_single_at,
        "realized_day": getattr(p, "realized_day", None),
        "day_open_qty": getattr(p, "day_open_qty", None),
    }


def _exec(e) -> dict:
    when = e.time
    if isinstance(when, datetime):
        when = when.astimezone(ET).isoformat() if when.tzinfo else when.isoformat()
    return {
        "exec_id": e.exec_id,
        "ib_order_id": e.ib_order_id,
        "perm_id": int(getattr(e, "perm_id", 0) or 0),
        "client_id": int(getattr(e, "client_id", 0) or 0),
        "symbol": e.symbol,
        "side": e.side,
        "qty": e.qty,
        "price": e.price,
        "time": when,
        "con_id": e.con_id,
        "sec_type": str(getattr(e, "sec_type", "") or "").upper(),
    }


def _ord(o, match_zh: str = "无对应草稿", warnings: list | None = None) -> dict:
    sec_type = str(getattr(o, "sec_type", "") or "").upper() or "STK"
    expiry = str(getattr(o, "expiry", "") or "")
    strike = float(getattr(o, "strike", 0) or 0)
    right = str(getattr(o, "right", "") or "").upper()[:1]
    local_sym = str(getattr(o, "local_symbol", "") or "")
    return {
        "ib_order_id": o.ib_order_id,
        "perm_id": int(getattr(o, "perm_id", 0) or 0),
        "client_id": int(getattr(o, "client_id", 0) or 0),
        "symbol": o.symbol,
        "side": o.side,
        "qty": o.qty,
        "filled": o.filled,
        "remaining": o.remaining,
        "limit_price": o.limit_price,
        "status": o.status,
        "con_id": getattr(o, "con_id", 0),
        "order_ref": getattr(o, "order_ref", "") or "",
        "match_zh": match_zh,
        "warnings": list(warnings or []),
        "source_zh": "",
        "manual": False,
        "draft_id": "",
        "can_act": False,
        "sec_type": sec_type,
        "expiry": expiry,
        "strike": strike,
        "right": right,
        "multiplier": float(getattr(o, "multiplier", 0) or (100.0 if sec_type == "OPT" else 1.0)),
        "local_symbol": local_sym,
        "contract_label": contract_label(o.symbol, sec_type, local_sym, expiry, strike, right),
        "order_type": str(getattr(o, "order_type", "") or ""),
        "stop_price": getattr(o, "aux_price", None),
        "tif": str(getattr(o, "tif", "") or ""),
        "oca_group": str(getattr(o, "oca_group", "") or ""),
        "parent_id": int(getattr(o, "parent_id", 0) or 0),
        "avg_fill_price": getattr(o, "avg_fill_price", None),
        "last_fill_price": getattr(o, "last_fill_price", None),
        "why_held": str(getattr(o, "why_held", "") or ""),
        "outside_rth": bool(getattr(o, "outside_rth", False)),
        "conditions_summary": str(getattr(o, "conditions_summary", "") or ""),
        "completed_time": str(getattr(o, "completed_time", "") or ""),
        "completed_status": str(getattr(o, "completed_status", "") or ""),
        "reject_reason": str(getattr(o, "reject_reason", "") or ""),
        "partial_sent_warning": False,
        "allowed_actions": {"can_amend": False, "can_cancel": False, "reason": "委托不可操作"},
        "notional_usd": 0,
    }


_NON_AMENDABLE_TYPES = frozenset({"MKT", "MOC", "MIT", "STP", "TRAIL", "TRAIL LIMIT"})


def _allowed_order_actions(
    *,
    manual: bool,
    can_act: bool,
    order_type: str,
    draft_state: str,
    parent_id: int,
    oca_group: str,
    ib_order_id: int,
) -> dict[str, Any]:
    if manual:
        msg = "TWS/App 手工单只读（请到 IBKR 处理）"
        return {"can_amend": False, "can_cancel": False, "reason": msg, "amend_reason": msg, "cancel_reason": msg}
    if not can_act:
        msg = "当前委托不可由本面板操作"
        return {"can_amend": False, "can_cancel": False, "reason": msg, "amend_reason": msg, "cancel_reason": msg}
    otype = str(order_type or "LMT").strip().upper()
    if otype in _NON_AMENDABLE_TYPES:
        msg = f"{otype} 委托不支持改价，请撤单重下"
        return {"can_amend": False, "can_cancel": True, "reason": msg, "amend_reason": msg, "cancel_reason": ""}
    is_child_leg = int(parent_id or 0) > 0 or bool(str(oca_group or "").strip())
    if str(draft_state or "").upper() == "FILLED" and not (is_child_leg and int(ib_order_id or 0) > 0):
        msg = "主单已成交"
        return {"can_amend": False, "can_cancel": True, "reason": msg, "amend_reason": msg, "cancel_reason": ""}
    return {"can_amend": True, "can_cancel": True, "reason": "", "amend_reason": "", "cancel_reason": ""}


def _draft(d, *, now=None, cfg=None, cushion=None) -> dict:
    extra = dict(d.extra or {})
    payload = {
        "id": d.id,
        "strategy_id": d.strategy_id,
        "rule_id": d.rule_id,
        "symbol": d.symbol,
        "con_id": d.con_id,
        "side": d.side,
        "qty": d.qty,
        "limit_price": d.limit_price,
        "order_type": d.order_type,
        "state": d.state.value,
        "state_zh": d.state_zh,
        "reason": d.reason,
        "filled_qty": d.filled_qty,
        "avg_fill_price": d.avg_fill_price,
        "notional_usd": d.notional_usd,
        "example": d.example,
        "created_at": d.created_at,
        "updated_at": d.updated_at,
        "ib_order_id": d.ib_order_id,
        "tif": extra.get("tif") or "DAY",
        "outside_rth": bool(extra.get("outside_rth")),
        "sec_type": extra.get("sec_type") or "STK",
        "expiry": extra.get("expiry") or "",
        "strike": extra.get("strike") or 0,
        "right": extra.get("right") or "",
        "multiplier": extra.get("multiplier") or 1,
        "quote": extra.get("quote") or {},
        "risk_checks": extra.get("risk_checks") or [],
        "expires_at": extra.get("expires_at") or "",
        "margin_impact_zh": extra.get("margin_impact_zh") or "拿不到",
        "preview_zh": extra.get("preview_zh") or "",
        "how_to_zh": extra.get("how_to_zh") or "",
        "gtc_reminder_zh": extra.get("gtc_reminder_zh") or "",
        "gap_warning_zh": extra.get("gap_warning_zh") or "",
        "quote_stale": bool(extra.get("quote_stale")),
        "quote_stale_zh": extra.get("quote_stale_zh") or "",
        "owner_marked_placed": bool(extra.get("owner_marked_placed")),
        "owner_marked_zh": extra.get("owner_marked_zh") or "",
        "copy_line": extra.get("copy_line") or "",
        "source": extra.get("source") or "",
        "name_zh": extra.get("name_zh") or "",
        "stop_price": extra.get("stop_price"),
        "whatif_warnings": extra.get("whatif_warnings") or [],
        "whatif_margin": extra.get("whatif_margin") or "",
        "ib_warnings": extra.get("ib_warnings") or [],
        "legs": extra.get("legs") or [],
        "child_order_ids": extra.get("child_order_ids") or [],
        "bracket_ids": extra.get("bracket_ids") or {},
        "no_bracket": bool(extra.get("no_bracket")),
        "max_loss_zh": extra.get("max_loss_zh") or "",
    }
    if now is not None and cfg is not None:
        from ibkr_engine.draft_card import enrich_public_draft

        enrich_public_draft(payload, d, now=now, cfg=cfg, cushion=cushion)
    return payload
