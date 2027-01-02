"""官方 ibapi 会话：流式订阅一次，几十秒对账一次。placeOrder 已被封死。

未成交单的键是 permId。orderId 为 0 的网页/App 手动单各自独立。
permId 还没分配的引擎单先按 clientId + orderId 暂存，拿到 permId 再合并。
"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

from ibkr_engine.account_cards import ACCOUNT_NUMBER_TAGS, ACCOUNT_TEXT_TAGS
from ibkr_engine.api_health import ApiHealthTracker, _is_hmds_connected_notice
from ibkr_engine.config import EngineConfig
from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_HARD_CAP,
    ACCOUNT_SUMMARY_SOFT_CAP,
    ACCOUNT_SUMMARY_TAGS,
    IB_ERR_ACCOUNT_SUMMARY_MAX,
    IB_ERR_CLIENTID_IN_USE,
    IB_ERR_CONNECTIVITY_LOST,
    IB_ERR_CONNECTIVITY_RESTORED_DATA_KEPT,
    IB_ERR_CONNECTIVITY_RESTORED_DATA_LOST,
    IB_ERR_DELAYED_SWITCH,
    IB_ERR_FARM_BROKEN,
    IB_ERR_FARM_OK,
    IB_ERR_MAX_TICKERS,
    IB_ERR_PACING,
    IB_ERR_READONLY_REJECT,
    IB_ERR_SECDEF_FARM_BROKEN,
    MKT_DATA_DELAYED_FROZEN,
    MKT_DATA_FROZEN,
    MKT_DATA_LIVE,
    SNAPSHOT_METHODS,
    TICK_ASK,
    TICK_ASK_SIZE,
    TICK_BID,
    TICK_BID_SIZE,
    TICK_CLOSE,
    TICK_DELAYED_ASK,
    TICK_DELAYED_ASK_SIZE,
    TICK_DELAYED_BID,
    TICK_DELAYED_BID_SIZE,
    TICK_DELAYED_CLOSE,
    TICK_DELAYED_HIGH,
    TICK_DELAYED_LAST,
    TICK_DELAYED_LAST_SIZE,
    TICK_DELAYED_LAST_TIMESTAMP,
    TICK_DELAYED_LOW,
    TICK_DELAYED_OPEN,
    TICK_DELAYED_VOLUME,
    TICK_HIGH,
    TICK_LAST,
    TICK_LAST_SIZE,
    TICK_LAST_TIMESTAMP,
    TICK_LOW,
    TICK_OPEN,
    TICK_OPTION_IMPLIED_VOL,
    TICK_VOLUME,
    UNDERLYING_IV_GENERIC_TICKS,
)
from ibkr_engine.expected_range import normalize_iv
from ibkr_engine.ib.allowlist import AllowlistedClient, assert_allowed
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib.detail_feed import DetailFeed, cache_dir_for, ib_symbol
from ibkr_engine.ib.gateway_freeze import GatewayFreezeDetector
from ibkr_engine.ib.pacing import RequestMonitor
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.ib.readonly import (
    apply_readonly_capability,
    evaluate_readonly,
    is_readonly_confirmation,
    parse_ib_error,
)
from ibkr_engine.ib.safe_client import install_ibapi_guard
from ibkr_engine.ib_time import parse_ib_time
from ibkr_engine.models import (
    AccountPnL,
    ObservedExecution,
    ObservedOrder,
    Position,
    Quote,
    ReadOnlyStatus,
    effective_quote_price,
    mask_account,
    order_storage_key,
)

from ibkr_engine.ib.ibapi_book_tape import IbapiBookTapeMixin, _matching_symbol_row
from ibkr_engine.ib.ibapi_errors_alarms import IbapiErrorsAlarmsMixin
from ibkr_engine.ib.ibapi_news import IbapiNewsMixin
from ibkr_engine.ib.ibapi_options_pool import IbapiOptionsPoolMixin, _contract_option_fields
from ibkr_engine.ib.ibapi_orders_execs import (
    IbapiOrdersExecsMixin,
    _execution_filter,
    _merge_order,
    execution_filter_time,
    execution_is_backfill,
    execution_since,
)
from ibkr_engine.ib.ibapi_portfolio import IbapiPortfolioMixin
from ibkr_engine.ib.ibapi_scanner import IbapiScannerMixin
from ibkr_engine.ib.ibapi_whatif_contracts import IbapiWhatIfContractsMixin

log = logging.getLogger("ibkr_engine.ib")

_DELAYED_TICKS = frozenset(
    {
        TICK_DELAYED_BID,
        TICK_DELAYED_ASK,
        TICK_DELAYED_LAST,
        TICK_DELAYED_CLOSE,
        TICK_DELAYED_HIGH,
        TICK_DELAYED_LOW,
        TICK_DELAYED_OPEN,
        TICK_DELAYED_VOLUME,
        TICK_DELAYED_BID_SIZE,
        TICK_DELAYED_ASK_SIZE,
        TICK_DELAYED_LAST_SIZE,
    }
)
# 10092：SMART 深度没把 isSmartDepth 设上，或这档深度订不到。和没权限一样，整块藏起来。
_BOOK_DENY = frozenset({354, 10089, 10090, 10092, 10167, 10186, 10189, 10197, 2152, 309, 310, 316, 317})


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) > 1e12:
        return None
    return number


def _parse_ib_time(raw: str) -> datetime | None:
    return parse_ib_time(raw)


def _ib_number(value: Any) -> float | None:
    """IB 未设置的 double 是一个极大值，不当成真实盈亏。"""
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or abs(number) >= 1e300:
        return None
    return number


# 空 ExecutionFilter 会让 Gateway 把缓存成交全部推回。30 秒对账一次时，大约几十条 execDetails 反复出现。
# 过滤器的 time 用 UTC，见 execution_filter_time。
EXECUTION_FILTER_OVERLAP_SEC = 120


class IbapiBroker(
    IbapiErrorsAlarmsMixin,
    IbapiPortfolioMixin,
    IbapiOrdersExecsMixin,
    IbapiOptionsPoolMixin,
    IbapiBookTapeMixin,
    IbapiWhatIfContractsMixin,
    IbapiScannerMixin,
    IbapiNewsMixin,
):
    def __init__(self, cfg: EngineConfig, session: Any | None = None) -> None:
        install_ibapi_guard()
        self.cfg = cfg
        self.monitor = RequestMonitor(cfg.pacing_per_sec, cfg.pacing_per_min)
        self.freeze_detector = GatewayFreezeDetector(cfg.ib_host, cfg.ib_port)
        self._saw_502_on_connect = False
        self._lock = threading.Lock()
        self._book_op_lock = threading.RLock()
        self._mkt_sub_op_lock = threading.RLock()
        self._quotes: dict[str, Quote] = {}
        self._positions: dict[str, Position] = {}
        self._orders: dict[str, ObservedOrder] = {}
        self._completed_orders: dict[str, ObservedOrder] = {}
        self._completed_orders_snapshot: dict[str, ObservedOrder] | None = None
        self._order_observer: Any = None
        self._market_observer: Any = None
        self._last_market_notify_mono = 0.0
        self._last_foreign_order_at = ""
        self._order_messages: dict[int, list[str]] = {}
        self._execs_seq = 0  # 成交拉完过几次
        self._execs: dict[str, ObservedExecution] = {}
        self._exec_origin: dict[str, str] = {}
        self._pending_commission: dict[str, dict[str, Any]] = {}
        self._accounts: list[str] = []
        self._pnl = AccountPnL(0.0, 0.0, 0.0, 0.0)
        # 概览新卡片用的账户数。按字段名留一份，和上面 9 项一样，不按币种分行。
        self._account_extra: dict[str, Any] = {}
        self._fx_rates: dict[str, float] = {}
        self._connected = False
        self._session_connected_once = False
        self._degraded = False
        self._us_mkt_degraded = False
        self._detail_deg_lock = threading.Lock()
        self._account_ready = False
        # 这一轮 reqPositions 报到的持仓。None 表示这轮已经读完。
        self._positions_seen: set[str] | None = None
        self._positions_asked_at = 0.0
        self._thread: threading.Thread | None = None
        self._last_heartbeat = 0.0
        self._last_heartbeat_sent = 0.0
        self._capability_requested = False
        self._readonly_confirmed = False
        self._raw_session = session
        self._session = AllowlistedClient(session) if session is not None else None
        self._req_id = 1000
        self._init_ib_news()
        self._clear_subscription_maps()
        self._watch_active = False
        self._watch_wanted: list[str] = []
        self._watch_contracts: dict[str, dict[str, Any]] = {}
        self._picks_active = False
        self._picks_wanted: list[str] = []
        self._index_active = False
        self._book_symbol = ""
        self._mkt_line_cap: int | None = None
        self._mkt_line_cap_ts: float | None = None
        self._session_marks: dict[str, dict[str, Any]] = {}
        self._session_marks_meta: dict[str, dict[str, Any]] = {}
        self._quote_commit_gen: dict[str, int] = {}
        self._day_open_qty: dict[int, tuple[str, float]] = {}
        self._mkt_data_type = MKT_DATA_FROZEN
        self._primary_ex = {}
        self._overnight_quotes: dict[str, Quote] = {}
        self._delayed_switched = False
        self._last_reconcile = 0.0
        self._last_reconcile_gen = -1
        self._connect_gen = 0
        self._reconcile_exec_pending = False
        self._last_completed_reconcile = 0.0
        self._exec_watermark: datetime | None = None
        self._orders_snapshot: set[str] | None = None
        self._orders_snapshot_seq: int = 0
        self._completed_orders_snapshot_seq: int = 0
        self._farm_down_since: dict[int, float] = {}
        self._mkt_farms_down: set[str] = set()
        self._secdef_farm_down_since: float | None = None
        self._socket_dead = False
        self._acct_updates_subscribed = False
        self._greeks_req: dict[int, int] = {}
        self._account_asof = ""
        # 个股详情页按需数据（#52）。缓存放 data_dir/market_cache，断线也能看上次的日 K。
        data_dir = getattr(cfg, "data_dir", None)
        self.api_health = ApiHealthTracker(data_dir)
        self.detail = DetailFeed(
            cache_dir_for(data_dir) if data_dir else None,
            secdef_healthy=lambda: self._secdef_farm_down_since is None,
            is_held_symbol=self._is_symbol_held,
        )
        self.detail.api_health = self.api_health
        self._chat_contracts: dict[int, dict[str, Any]] = {}
        self._symbol_search: dict[int, dict[str, Any]] = {}
        self._next_order_id: int | None = None
        self._order_id_floor: int = 0
        self._order_id_floor_fn: Any = None
        self._order_id_floor_failed: bool = False
        self._whatif_done: dict[int, dict[str, Any]] = {}
        self._whatif_events: dict[int, threading.Event] = {}
        self._whatif_warnings: dict[int, list[str]] = {}
        self._last_whatif_states: dict[int, dict[str, Any]] = {}
        self._order_ack_waiters: dict[int, dict[str, Any]] = {}
        self._suppressed_late_cancel_errors = 0
        self._init_opt_pool_state()
        self._init_scanner_state()
        self._detail_pending_cancels: set[int] = set()
        self._unsubscribed_354_until: dict[str, float] = {}
        self._mkt_resub_cooldown_until: dict[str, float] = {}

    def _clear_subscription_maps(self) -> None:
        self._positions_subscribed = False
        self._pnl_req_id: int | None = None
        self._acct_summary_req_id: int | None = None
        self._acct_summary_key: tuple[str, str] | None = None
        self._acct_summary_live = 0
        self._req_symbols: dict[int, str] = {}
        self._iv_extra: dict[str, int] = {}
        self._watch_owned: dict[str, int] = {}
        self._picks_owned: dict[str, int] = {}
        self._index_owned: dict[str, int] = {}
        self._book_depth_req: int | None = None
        # 深度 cancel 已发出、IB 还没用 310 确认名额放开。这段时间不能再订。
        self._book_depth_cancel_pending: int | None = None
        self._book_tape_req: int | None = None
        self._book_tape_gen: int = 0
        self._book_tape_reqs: dict[int, tuple[int, str, bool]] = {}
        self._book_backoff_until: dict[str, float] = {}
        self._book_req_cooldown_until: dict[str, float] = {}
        self._book_no_hist_symbols: set[str] = set()
        self._book_hist_keys: dict[tuple[int, str], dict[tuple[int, float, float, str], int]] = {}
        self._book_hist_max_ts: dict[tuple[int, str], int] = {}
        self._book_zombie_cancels: dict[int, float] = {}
        self._recent_cancelled_mkt: dict[int, tuple[float, str]] = {}
        self._book_bids: list[dict[str, float]] = []
        self._book_asks: list[dict[str, float]] = []
        self._book_ticks: list[dict[str, Any]] = []
        self._book_available = False
        self._book_reason = ""
        self._subscribed_specs: list[ContractSpec] = []
        self._acct_updates_subscribed = False
        self._greeks_req = {}
        self._greeks_model_seen: set[int] = set()
        self._pnl_single_by_con: dict[int, int] = {}
        self._pnl_single_by_req: dict[int, int] = {}
        self._overnight_req: dict[int, str] = {}
        self._overnight_by_symbol: dict[str, int] = {}
        self._md_by_req: dict[int, int] = {}
        self._req_trade_pending: dict[tuple[int, int, bool], dict[str, Any]] = {}
        self._opt_pool_key = None
        self._opt_pool_owner = ""
        self._opt_pool_touched = 0.0
        self._opt_pool_by_req = {}
        self._opt_pool_by_leg = {}
        self._opt_pool_quotes = {}
        self._opt_pending_cancels = set()
        self._opt_single_by_req = {}
        self._opt_single_by_leg = {}
        self._opt_single_quotes = {}
        self._opt_single_touched = {}
        self._opt_retired_reqs = {}
        self._opt_contract_neg_cache = {}
        self._detail_pending_cancels = set()
        self._clear_opt_oneshot_maps()
        if hasattr(self, "_clear_scanner_reqs"):
            self._clear_scanner_reqs()
        self._unsubscribed_354_until = {}
        self._mkt_resub_cooldown_until = {}
        self._degraded_mkt_reqs: set[int] = set()
        with getattr(self, "_detail_deg_lock", threading.Lock()):
            self._degraded_detail_reqs: set[int] = set()
        self._degraded_book_tape_req: int | None = None

    def _next_req(self) -> int:
        self._req_id += 1
        return self._req_id

    def _record_cancelled_mkt(self, req_id: int, method: str, now: float | None = None) -> None:
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._recent_cancelled_mkt[int(req_id)] = (t, method)
            if len(self._recent_cancelled_mkt) > 256:
                cutoff = t - 60.0
                self._recent_cancelled_mkt = {
                    k: v for k, v in self._recent_cancelled_mkt.items() if v[0] >= cutoff
                }

    def _consume_recent_cancel(self, req_id: int, now: float) -> str | None:
        with self._lock:
            hit = self._recent_cancelled_mkt.get(int(req_id))
            if hit is None:
                return None
            sent_at, method = hit
            if now - sent_at > 60.0:
                self._recent_cancelled_mkt.pop(int(req_id), None)
                return None
            return method

    def _send(self, method: str, *args: Any, now: float | None = None, skippable: bool = False) -> bool:
        assert_allowed(method)
        if self._session is None:
            return False
        if method not in {"connect", "disconnect", "run", "isConnected"}:
            if not self._connected or self._socket_dead:
                return False
        if not self.monitor.admit(method, now=now, skippable=skippable or method in SNAPSHOT_METHODS):
            return False
        if method in {"cancelMktData", "cancelTickByTickData", "cancelHistoricalData", "cancelScannerSubscription"} and args:
            try:
                self._record_cancelled_mkt(int(args[0]), method, now=now)
            except (TypeError, ValueError):
                pass
        getattr(self._session, method)(*args)
        return True

    def _make_session(self) -> Any:
        if self._raw_session is not None:
            return AllowlistedClient(self._raw_session)
        from ibapi.client import EClient
        from ibapi.wrapper import EWrapper

        broker = self

        class _Session(EWrapper, EClient):
            def __init__(self) -> None:
                EClient.__init__(self, self)
                broker._capability_requested = apply_readonly_capability(self)

            def nextValidId(self, orderId: int) -> None:  # noqa: N802
                with broker._lock:
                    first_handshake = not broker._session_connected_once
                    broker._session_connected_once = True
                if first_handshake:
                    broker._mark_connected()
                broker.note_next_valid_id(int(orderId))

            def managedAccounts(self, accountsList: str) -> None:  # noqa: N802
                accts = [a.strip() for a in (accountsList or "").split(",") if a.strip()]
                with broker._lock:
                    broker._accounts = accts
                if accts:
                    now = time.monotonic()
                    broker._open_pnl(now)
                    broker._open_account_updates(now)

            def tickPrice(self, reqId, tickType, price, attrib) -> None:  # noqa: N802
                if float(price or 0) > 0:
                    md_now = int(broker._md_by_req.get(int(reqId), 0) or broker._mkt_data_type or 0)
                    broker.api_health.note_stream_activity(is_live=(md_now == MKT_DATA_LIVE))
                if broker.detail.on_tick_price(int(reqId), int(tickType), price):
                    if float(price or 0) > 0:
                        with broker._detail_deg_lock:
                            broker._degraded_detail_reqs.discard(int(reqId))
                    broker._notify_market_dirty()
                    return
                if broker._on_opt_pool_tick(int(reqId), int(tickType), float(price or 0)):
                    return
                broker._on_tick(reqId, int(tickType), float(price or 0))

            def tickGeneric(self, reqId, tickType, value) -> None:  # noqa: N802
                if int(tickType) != TICK_OPTION_IMPLIED_VOL:
                    return
                if broker.detail.on_tick_price(int(reqId), int(tickType), value):
                    if float(value or 0) > 0:
                        with broker._detail_deg_lock:
                            broker._degraded_detail_reqs.discard(int(reqId))
                    broker._notify_market_dirty()
                    return
                broker._on_tick(int(reqId), int(tickType), float(value or 0))

            def tickString(self, reqId, tickType, value) -> None:  # noqa: N802
                if int(tickType) == TICK_LAST_TIMESTAMP and str(value or "").strip():
                    md_now = int(broker._md_by_req.get(int(reqId), 0) or broker._mkt_data_type or 0)
                    broker.api_health.note_stream_activity(is_live=(md_now == MKT_DATA_LIVE))
                if broker.detail.on_tick_string(int(reqId), int(tickType), value):
                    broker._notify_market_dirty()
                    return
                broker._on_tick_string(int(reqId), int(tickType), value)

            def tickSnapshotEnd(self, reqId) -> None:  # noqa: N802
                broker._on_snapshot_end(int(reqId))

            def tickSize(self, reqId, tickType, size) -> None:  # noqa: N802
                # 详情页用成交量、90 日均量。选股列表同时记下成交量和买卖盘量。
                # 10.50 的 size 是 Decimal，例如碎股成交量。
                if broker.detail.on_tick_size(int(reqId), int(tickType), size):
                    if ib_size(size) > 0:
                        with broker._detail_deg_lock:
                            broker._degraded_detail_reqs.discard(int(reqId))
                    broker._notify_market_dirty()
                    return
                sz = ib_size(size)
                if broker._on_opt_pool_size(int(reqId), int(tickType), sz):
                    return
                broker._on_size(int(reqId), int(tickType), sz)

            def updateMktDepth(self, reqId, position, operation, side, price, size) -> None:  # noqa: N802
                broker._on_depth(
                    int(reqId),
                    int(position),
                    int(operation),
                    int(side),
                    float(price or 0),
                    ib_size(size),
                )

            def updateMktDepthL2(  # noqa: N802
                self, reqId, position, marketMaker, operation, side, price, size, isSmartDepth
            ) -> None:
                # SMART 深度走 L2。size 在 10.50 是 Decimal。做市商名字不进面板。
                del marketMaker, isSmartDepth
                broker._on_depth(
                    int(reqId),
                    int(position),
                    int(operation),
                    int(side),
                    float(price or 0),
                    ib_size(size),
                )

            def tickByTickAllLast(  # noqa: N802
                self, reqId, tickType, time_, price, size, tickAttribLast, exchange, specialConditions
            ) -> None:
                if float(price or 0) > 0:
                    broker.api_health.note_stream_activity(is_live=(int(broker._mkt_data_type or 0) == MKT_DATA_LIVE))
                broker._on_tape(
                    int(reqId),
                    float(price or 0),
                    ib_size(size),
                    str(exchange or ""),
                    time_,
                    attrib=tickAttribLast,
                    special=str(specialConditions or ""),
                )

            def historicalTicksLast(self, reqId, ticks, done) -> None:  # noqa: N802
                broker._on_tape_hist(int(reqId), list(ticks or []), bool(done))

            def marketDataType(self, reqId, marketDataType) -> None:  # noqa: N802
                if broker.detail.on_market_data_type(int(reqId), int(marketDataType or 0)):
                    broker._notify_market_dirty()
                    return
                broker._on_market_data_type(int(reqId), int(marketDataType or 0))

            def historicalData(self, reqId, bar) -> None:  # noqa: N802
                broker.detail.on_hist_bar(int(reqId), bar)

            def historicalDataEnd(self, reqId, start, end) -> None:  # noqa: N802
                with broker._lock:
                    broker._farm_down_since.pop(2105, None)
                    broker.monitor.clear_alarm("farm-down-2105")
                active_detail = broker.detail.is_active_hist_req(int(reqId))
                if broker.detail.on_hist_end(int(reqId)):
                    broker._notify_market_dirty(force=active_detail)

            def contractDetails(self, reqId, contractDetails) -> None:  # noqa: N802
                if not broker.detail.on_contract_details(int(reqId), contractDetails):
                    broker._chat_contract_row(int(reqId), contractDetails)

            def contractDetailsEnd(self, reqId) -> None:  # noqa: N802
                if not broker.detail.on_contract_end(int(reqId)):
                    broker._chat_contract_end(int(reqId))

            def symbolSamples(self, reqId, contractDescriptions) -> None:  # noqa: N802
                broker._on_symbol_samples(int(reqId), contractDescriptions)

            def securityDefinitionOptionParameter(  # noqa: N802
                self,
                reqId,
                exchange,
                underlyingConId,
                tradingClass,
                multiplier,
                expirations,
                strikes,
            ) -> None:
                broker._on_opt_param(
                    int(reqId),
                    str(exchange or ""),
                    int(underlyingConId or 0),
                    str(tradingClass or ""),
                    str(multiplier or "100"),
                    list(expirations or []),
                    list(strikes or []),
                )

            def securityDefinitionOptionParameterEnd(self, reqId) -> None:  # noqa: N802
                broker._on_opt_param_end(int(reqId))

            def marketRule(self, marketRuleId, priceIncrements) -> None:  # noqa: N802
                broker._on_market_rule(int(marketRuleId), list(priceIncrements or []))

            def position(self, account, contract, pos, avgCost) -> None:
                # 10.50 的 pos 是 Decimal。3.5761 不能先被收成整数。
                broker._on_position(account, contract, ib_size(pos), float(avgCost or 0))

            def positionEnd(self) -> None:  # noqa: N802
                broker._on_position_end()
                broker._account_ready = True

            def accountSummaryEnd(self, reqId) -> None:  # noqa: N802
                broker._account_ready = True

            def openOrder(self, orderId, contract, order, orderState) -> None:  # noqa: N802
                broker._on_open_order(orderId, contract, order, orderState)

            def openOrderEnd(self) -> None:  # noqa: N802
                broker._on_open_order_end()

            def completedOrder(self, contract, order, orderState) -> None:  # noqa: N802
                broker._on_completed_order(contract, order, orderState)

            def completedOrdersEnd(self) -> None:  # noqa: N802
                broker._on_completed_orders_end()

            def orderStatus(  # noqa: N802
                self,
                orderId,
                status,
                filled,
                remaining,
                avgFillPrice,
                permId,
                parentId,
                lastFillPrice,
                clientId,
                whyHeld,
                mktCapPrice,
            ) -> None:
                broker._on_order_status(
                    orderId,
                    status,
                    ib_size(filled),
                    ib_size(remaining),
                    perm_id=int(permId or 0),
                    client_id=int(clientId or 0),
                    avg_fill_price=_ib_number(avgFillPrice),
                    last_fill_price=_ib_number(lastFillPrice),
                    why_held=str(whyHeld or "").strip(),
                    parent_id=int(parentId or 0),
                )

            def execDetails(self, reqId, contract, execution) -> None:  # noqa: N802
                broker._on_exec(contract, execution, from_request=execution_is_backfill(reqId))

            def execDetailsEnd(self, reqId) -> None:  # noqa: N802
                with broker._lock:
                    broker._execs_seq += 1

            def commissionReport(self, commissionReport) -> None:  # noqa: N802
                # 9.81 的回调名。10.50 改成 commissionAndFeesReport，这里留着以免旧包还在。
                broker._on_commission(commissionReport)

            def commissionAndFeesReport(self, commissionAndFeesReport) -> None:  # noqa: N802
                broker._on_commission(commissionAndFeesReport)

            def pnl(self, reqId, dailyPnL, unrealizedPnL, realizedPnL) -> None:
                with broker._lock:
                    broker._replace_pnl(
                        daily_pnl=float(dailyPnL or 0),
                        unrealized_pnl=float(unrealizedPnL or 0),
                        realized_pnl=float(realizedPnL or 0),
                    )

            def pnlSingle(self, reqId, pos, dailyPnL, unrealizedPnL, realizedPnL, value) -> None:  # noqa: N802
                broker._on_pnl_single(int(reqId), pos, dailyPnL, unrealizedPnL, realizedPnL, value)

            def accountSummary(self, reqId, account, tag, value, currency) -> None:  # noqa: N802
                broker._on_account_summary(str(tag or ""), value)

            def updatePortfolio(  # noqa: N802
                self,
                contract,
                position,
                marketPrice,
                marketValue,
                averageCost,
                unrealizedPNL,
                realizedPNL,
                accountName,
            ) -> None:
                broker._on_update_portfolio(
                    contract,
                    ib_size(position),
                    float(marketPrice or 0),
                    float(marketValue or 0),
                    float(averageCost or 0),
                    float(unrealizedPNL or 0),
                    str(accountName or ""),
                )

            def updateAccountValue(self, key, val, currency, accountName) -> None:  # noqa: N802
                if str(accountName or "").strip().endswith(("-C", "-F")):
                    return
                if key == "ExchangeRate":
                    broker._on_exchange_rate(str(currency or ""), val)
                    return
                broker._on_account_summary(str(key or ""), val)

            def updateAccountTime(self, timeStamp) -> None:  # noqa: N802
                broker._account_asof = str(timeStamp or "")

            def tickOptionComputation(  # noqa: N802
                self,
                reqId,
                tickType,
                tickAttrib,
                impliedVol,
                delta,
                optPrice,
                pvDividend,
                gamma,
                vega,
                theta,
                undPrice,
            ) -> None:
                if broker._on_opt_pool_greeks(int(reqId), int(tickType), impliedVol, delta, gamma, theta, vega, optPrice, undPrice):
                    return
                broker._on_option_greeks(int(reqId), delta, gamma, theta, vega, int(tickType))

            def currentTime(self, time_) -> None:  # noqa: N802
                broker._last_heartbeat = time.monotonic()

            def scannerData(self, reqId, rank, contractDetails, distance, benchmark, projection, legsStr) -> None:  # noqa: N802
                broker._on_scanner_data(int(reqId), int(rank), contractDetails, distance, benchmark, projection, legsStr)

            def scannerDataEnd(self, reqId) -> None:  # noqa: N802
                broker._on_scanner_data_end(int(reqId))

            def newsProviders(self, newsProviders) -> None:  # noqa: N802
                broker._on_ib_news_providers(newsProviders)

            def tickNews(self, tickerId, timeStamp, providerCode, articleId, headline, extraData) -> None:  # noqa: N802
                broker._on_ib_tick_news(int(tickerId), timeStamp, str(providerCode or ""), str(articleId or ""), str(headline or ""), str(extraData or ""))

            def historicalNews(self, requestId, time, providerCode, articleId, headline) -> None:  # noqa: N802
                broker._on_ib_historical_news(int(requestId), str(time or ""), str(providerCode or ""), str(articleId or ""), str(headline or ""))

            def historicalNewsEnd(self, requestId, hasMore) -> None:  # noqa: N802
                broker._on_ib_historical_news_end(int(requestId), bool(hasMore))

            def newsArticle(self, requestId, articleType, articleText) -> None:  # noqa: N802
                broker._on_ib_news_article(int(requestId), int(articleType or 0), str(articleText or ""))

            def error(self, *args, **kwargs) -> None:
                broker.on_ib_error(*args, **kwargs)

            def connectionClosed(self) -> None:  # noqa: N802
                broker._on_socket_dead()

        raw = _Session()
        self._raw_session = raw
        return AllowlistedClient(raw)

    def _on_socket_dead(self) -> None:
        self._connected = False
        self._session_connected_once = False
        self._socket_dead = True
        self._degraded = True
        self._us_mkt_degraded = True
        self._account_ready = False
        self._clear_subscription_maps()
        self._news_on_disconnect()
        self.detail.reset_requests()

    def _mark_connected(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        self._connect_gen = int(getattr(self, "_connect_gen", 0)) + 1
        self._reconcile_exec_pending = False
        with self._lock:
            self._session_connected_once = True
            self._orders_snapshot = set()
            self._completed_orders_snapshot = {}
            self._secdef_farm_down_since = None
            self._farm_down_since.clear()
            self._mkt_farms_down.clear()
            for farm_key in ("farm-down-2103", "farm-down-2105", "farm-down-2157"):
                self.monitor.clear_alarm(farm_key)
            self.monitor.clear_alarm("gateway-frozen")
            self.monitor.clear_alarm("err-1100", retire=False)
        self._opt_contract_neg_cache.clear()
        self._opt_expiry_catalog_cache.clear()
        self._mkt_line_cap = None
        self._mkt_line_cap_ts = None
        self._connected = True
        self._socket_dead = False
        self._degraded = False
        self._us_mkt_degraded = False
        self._last_heartbeat = t
        self.freeze_detector.note_connected(t)
        self.api_health.note_connected(t)
        raw_sess = getattr(self._session, "_inner", self._session)
        sv_fn = getattr(raw_sess, "serverVersion", None) if hasattr(type(raw_sess), "serverVersion") else None
        if callable(sv_fn):
            try:
                sv = int(sv_fn() or 0)
                if sv > 0:
                    self.api_health.note_handshake(sv)
            except Exception:
                pass
        # 类型 2：盘中仍是实时，收盘后给冻结数据，开盘自动回到实时。
        # 纸账户没有实时订阅时，354/10186 再切一次到类型 4（延时冻结），不切回 1。
        self._send("reqMarketDataType", MKT_DATA_FROZEN, now=t)
        self._mkt_data_type = MKT_DATA_FROZEN
        self._open_stream_subscriptions(t)
        self._news_on_connected(now=t)
        self.reconcile(now=t, force=True)

    def _open_stream_subscriptions(self, now: float) -> None:
        if not self._positions_subscribed:
            with self._lock:
                self._positions_seen = set()
                self._positions_asked_at = time.monotonic()
            if self._send("reqPositions", now=now):
                self._positions_subscribed = True
        self._open_pnl(now)
        self._open_account_summary(now)
        self._open_account_updates(now)
        self._sync_pnl_single(now)


    def _resubscribe_after_data_loss(self, now: float) -> None:
        specs = list(self._subscribed_specs)
        self._clear_subscription_maps()
        self._subscribed_specs = specs
        self._open_stream_subscriptions(now)
        if specs:
            self.subscribe(specs, now=now)
        self._sync_underlying_market_data(now)
        self._sync_pnl_single(now)
        if self._watch_active:
            self._sync_watchlist_market_data(now)
        if self._picks_active or self._index_active or self._book_symbol:
            self._sync_desk_market_data(now)
        self.reconcile(now=now, force=True, bypass_dedup=True)


    def connect(self) -> ReadOnlyStatus:
        install_ibapi_guard()
        self._clear_subscription_maps()
        self._news_on_disconnect()
        self.detail.reset_requests()
        self._account_ready = False
        self._session_connected_once = False
        with self._lock:
            self._accounts = []
        self._socket_dead = False
        self._saw_502_on_connect = False
        session = self._make_session()
        self._session = session
        self._capability_requested = apply_readonly_capability(
            getattr(session, "_inner", session)
        )
        session.connect(self.cfg.ib_host, self.cfg.ib_port, self.cfg.ib_view_client_id)
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=session.run, name="ibapi-loop", daemon=True)
            self._thread.start()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not self._connected:
            time.sleep(0.05)
        if not self._connected:
            try:
                session.disconnect()
            except Exception:
                log.exception("连接超时后断开失败")
            now = time.monotonic()
            if self.freeze_detector.note_connect_timeout(saw_502=self._saw_502_on_connect, now=now):
                backoff = self.freeze_detector.recommended_backoff_sec()
                self.monitor.note_error(
                    504,
                    key="gateway-frozen",
                    message=(
                        f"IB Gateway {self.cfg.ib_host}:{self.cfg.ib_port} TCP 可连但 API 握手无响应"
                        f"（疑似网关死锁假死），已进入 {backoff:.0f}s 低频退避并采样线程栈"
                    ),
                    now=now,
                )
                self.freeze_detector.maybe_send_sigquit(now=now)
            raise ConnectionError(f"连接 {self.cfg.ib_host}:{self.cfg.ib_port} 超时")
        return self.readonly_status()

    def disconnect(self) -> None:
        session = self._session
        live = bool(self._connected and not self._socket_dead)
        if session is not None and live:
            try:
                if self._acct_summary_req_id is not None:
                    self._send("cancelAccountSummary", self._acct_summary_req_id)
                if self._pnl_req_id is not None:
                    self._send("cancelPnL", self._pnl_req_id)
                for req_id in list(self._pnl_single_by_con.values()):
                    self._send("cancelPnLSingle", req_id)
                if self._positions_subscribed:
                    self._send("cancelPositions")
                if self._acct_updates_subscribed:
                    acct = ""
                    with self._lock:
                        if self._accounts:
                            acct = self._accounts[0]
                    if acct:
                        # ibapi 没有 cancelAccountUpdates。退订就是再调一次 reqAccountUpdates(False, account)。
                        self._send("reqAccountUpdates", False, acct)
                for req_id in (
                    list(self._req_symbols)
                    + list(self._greeks_req)
                    + list(self._overnight_req)
                    + list(self._opt_pool_by_req)
                    + list(self._opt_single_by_req)
                    + list(self._opt_oneshot_by_req)
                    + self.detail.open_stream_ids()
                ):
                    self._send("cancelMktData", req_id)
                for req_id in self.detail.open_hist_ids():
                    self._send("cancelHistoricalData", req_id)
                if self._book_tape_req is not None:
                    self._send("cancelTickByTickData", self._book_tape_req)
                if self._book_depth_req is not None and self._book_depth_cancel_pending != self._book_depth_req:
                    self._send("cancelMktDepth", self._book_depth_req, True)
            except Exception:
                log.exception("取消 IB 订阅时出错")
        self._connected = False
        self._session_connected_once = False
        if session is not None:
            try:
                session.disconnect()
            except Exception:
                log.exception("断开 IB 连接时出错")
        self._clear_subscription_maps()
        self._news_on_disconnect()
        self.detail.reset_requests()
        self._account_ready = False

    def is_connected(self) -> bool:
        return bool(self._connected and self._session is not None)

    def quotes(self) -> list[Quote]:
        with self._lock:
            return list(self._quotes.values())

    def ensure_quote(self, symbol: str, con_id: int = 0, timeout: float = 2.0) -> Quote | None:
        """确认前如果主行情里没有这只股票，向详情页那路临时订一次。"""
        found = self._match_quote(symbol, con_id)
        if found is not None and not found.delayed and int(found.market_data_type or 0) == 1 and found.last > 0:
            return found
        if not self.is_connected():
            return found
        self.detail_want(symbol, con_id)
        deadline = time.monotonic() + max(0.0, timeout)
        while time.monotonic() < deadline:
            self._pump_detail(time.monotonic())
            got = self._quote_from_detail(symbol, con_id)
            if got is not None and got.last > 0:
                return got
            time.sleep(0.05)
        return found or self._quote_from_detail(symbol, con_id)

    def _match_quote(self, symbol: str, con_id: int) -> Quote | None:
        for quote in self.quotes():
            if con_id and int(quote.con_id or 0) == int(con_id):
                return quote
            if quote.symbol == symbol and not con_id:
                return quote
        return None

    def _quote_from_detail(self, symbol: str, con_id: int) -> Quote | None:
        state = self.detail.state(symbol)
        state_con_id = int(state.get("con_id") or 0)
        if con_id and state_con_id != int(con_id):
            return None
        raw = state.get("quote") or {}
        last = float(raw.get("last") or 0)
        if last <= 0:
            return None
        md = int(state.get("md_type") or 0)
        if md <= 0:
            return None
        quote_at_raw = str(state.get("quote_at") or "").strip()
        ts: datetime | None = None
        if quote_at_raw:
            try:
                ts = datetime.fromisoformat(quote_at_raw)
            except ValueError:
                return None
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = datetime.now(timezone.utc)
        return Quote(
            symbol=symbol,
            con_id=state_con_id or int(con_id or 0),
            last=last,
            bid=float(raw.get("bid") or 0),
            ask=float(raw.get("ask") or 0),
            ts=ts,
            delayed=md in {3, 4},
            market_data_type=md,
        )

    def positions(self) -> list[Position]:
        with self._lock:
            self._revalue_positions_locked()
            nlv = float(self._pnl.net_liquidation or 0.0)
            out: list[Position] = []
            for pos in self._positions.values():
                weight = (pos.market_value / nlv) if nlv > 0 else None
                # 未实现盈亏百分比 = 未实现盈亏 / |averageCost × 数量|。
                # IB 的 averageCost 对期权已是每张成本（含乘数），这里不能再乘乘数；
                # 分母取绝对值，空头也是亏为负、赚为正，和 IBKR 网页一致。
                cost = abs(pos.avg_cost * pos.qty)
                pnl_pct = (pos.unrealized_pnl / cost) if cost > 1e-9 else None
                out.append(self._copy_pos(pos, weight_pct=weight, unrealized_pnl_pct=pnl_pct))
            out.sort(
                key=lambda p: (
                    p.symbol,
                    0 if p.sec_type == "STK" else 1,
                    p.expiry,
                    p.strike,
                    p.right,
                    p.con_id,
                )
            )
            return out

    def open_orders(self) -> list[ObservedOrder]:
        with self._lock:
            return list(self._orders.values())

    def open_orders_strict(self) -> tuple[list[ObservedOrder] | None, str]:
        """单锁原子读取活动挂单快照：未连接或快照同步中一律 fail-closed。

        单子一有变化就会重拉，通常不到一秒。正好撞上时等一下，不让人再点一次。
        """
        end = time.monotonic() + 1.5
        while self._connected and self._orders_snapshot is not None and time.monotonic() < end:
            time.sleep(0.02)
        with self._lock:
            if not (self._connected and self._session is not None):
                return None, "未连接 IB Gateway，拒绝操作（如遇紧急风险请使用面板一键全撤 reqGlobalCancel）"
            if self._orders_snapshot is not None:
                return None, "活动挂单快照正在同步中，请稍后再试（如遇紧急风险请使用面板一键全撤 reqGlobalCancel）"
            return list(self._orders.values()), ""

    def orders_snapshot_seq(self) -> int:
        with self._lock:
            return int(self._orders_snapshot_seq)

    def completed_orders_strict(self) -> tuple[list[ObservedOrder] | None, str]:
        with self._lock:
            if not (self._connected and self._session is not None):
                return None, "未连接 IB Gateway，无法读取已完成委托"
            if self._completed_orders_snapshot is not None:
                return None, "已完成委托快照正在同步中"
            return list(self._completed_orders.values()), ""

    def completed_orders(self) -> list[ObservedOrder]:
        with self._lock:
            return list(self._completed_orders.values())

    def executions(self) -> list[ObservedExecution]:
        with self._lock:
            return list(self._execs.values())

    def set_market_observer(self, fn: Any) -> None:
        self._market_observer = fn

    def _notify_market_dirty(self, *, force: bool = False) -> None:
        del force
        obs = getattr(self, "_market_observer", None)
        if not callable(obs):
            return
        try:
            obs()
        except Exception:
            pass

    def pnl(self) -> AccountPnL:
        with self._lock:
            return self._pnl

    def account_extra(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._account_extra)

    def heartbeat(self, now: float | None = None) -> bool:
        if not self.is_connected() or self._session is None:
            return False
        t = time.monotonic() if now is None else now
        interval = max(1.0, float(self.cfg.heartbeat_sec))
        if t - self._last_heartbeat_sent < 1.0:
            return (t - self._last_heartbeat) <= 2.0 * interval
        if t - self._last_heartbeat_sent >= interval:
            if self._send("reqCurrentTime", now=t):
                self._last_heartbeat_sent = t
        self._gc_option_chain_pool(t)
        self._flush_detail_pending_cancels(t)
        return (t - self._last_heartbeat) <= 2.0 * interval


    def _mkt_sub_guard_lock(self) -> threading.RLock:
        lock = getattr(self, "_mkt_sub_op_lock", None)
        if lock is None:
            lock = threading.RLock()
            self._mkt_sub_op_lock = lock
        return lock

    def subscribe(self, contracts: list[ContractSpec], now: float | None = None) -> None:
        if not self.is_connected() or self._session is None:
            return
        from ibapi.contract import Contract

        t = time.monotonic() if now is None else now
        with self._mkt_sub_guard_lock():
            with self._lock:
                self._subscribed_specs = list(contracts)
                already = set(self._req_symbols.values())
            for spec in contracts:
                with self._lock:
                    if spec.symbol in already:
                        continue
                    req_id = self._next_req()
                    self._req_symbols[req_id] = spec.symbol
                    already.add(spec.symbol)
                    if self._is_us_mkt_degraded_locked():
                        self._degraded_mkt_reqs.add(int(req_id))
                try:
                    c = Contract()
                    c.symbol = spec.symbol
                    c.conId = spec.con_id
                    c.secType = spec.sec_type
                    c.exchange = spec.exchange
                    c.currency = spec.currency
                except Exception:
                    c = spec
                spec_sent = False
                try:
                    spec_sent = bool(self._send("reqMktData", req_id, c, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=t))
                finally:
                    if not spec_sent:
                        with self._lock:
                            if self._req_symbols.get(req_id) == spec.symbol:
                                self._req_symbols.pop(req_id, None)
                            self._degraded_mkt_reqs.discard(int(req_id))
                            already.discard(spec.symbol)

    def request_refresh(self, now: float | None = None) -> None:
        """tick 可调用：补齐尚未打开的流，并在到期时对账。已打开的流不重发。"""
        if not self.is_connected():
            return
        t = time.monotonic() if now is None else now
        self._recover_degraded_streams(t)
        self._open_stream_subscriptions(t)
        with self._lock:
            missing_specs = bool(self._subscribed_specs) and any(
                s.symbol not in set(self._req_symbols.values()) for s in self._subscribed_specs
            )
        if missing_specs:
            self.subscribe(list(self._subscribed_specs), now=t)
        self._sync_pnl_single(t)
        self._sync_underlying_market_data(t)
        self._sync_watchlist_market_data(t)
        self._sync_desk_market_data(t)
        self.reconcile(now=t, force=False)
        self.check_farm_alarms(t)
        self._pump_detail(t)

    # ---- 个股详情页（#52）：只读按需数据 ----
    def detail_want(self, symbol: str, con_id: int = 0, chart: str = "day", use_rth: int = 1) -> None:
        """页面打开/轮询时调。真正发请求在 tick 线程的 request_refresh 里。"""
        self.detail.want(symbol, con_id, chart=chart, use_rth=use_rth)

    def queue_daily_bars(self, symbols: list[str]) -> None:
        """选股、关注、持仓缺的日 K。pump 里按历史数据节奏发，不订行情。"""
        self.detail.queue_daily_bars(symbols)

    def _is_symbol_held(self, symbol: str) -> bool:
        sym = str(symbol or "").strip().upper()
        with self._lock:
            return any(p.symbol.upper() == sym and abs(float(p.qty or 0)) > 0 for p in self._positions.values())

    def _flush_detail_pending_cancels(self, now: float | None = None) -> None:
        if not self.is_connected() or self._session is None or not self._detail_pending_cancels:
            return
        t = time.monotonic() if now is None else float(now)
        for req_id in list(self._detail_pending_cancels):
            if self._send("cancelMktData", req_id, now=t, skippable=False):
                self._detail_pending_cancels.discard(req_id)

    def detail_release(self, symbol: str = "") -> int:
        """离开个股页或退出登录：马上 cancelMktData，不等 90 秒超时。"""
        ids = self.detail.release(symbol or None)
        now = time.monotonic()
        for req_id in ids:
            with self._detail_deg_lock:
                self._degraded_detail_reqs.discard(int(req_id))
            if not self._send("cancelMktData", req_id, now=now, skippable=False):
                if self.is_connected() and self._session is not None:
                    self._detail_pending_cancels.add(int(req_id))
        return len(ids)

    def page_market_lines(self) -> dict:
        detail = len(self.detail.open_stream_ids())
        watch = len(self._watch_owned)
        picks = len(self._picks_owned)
        return {"detail": detail, "watchlist": watch, "picks": picks, "page": detail + watch + picks}

    def detail_state(self, symbol: str) -> dict:
        return self.detail.state(symbol)

    def _detail_contract(
        self, symbol: str, con_id: int = 0, exchange: str = "SMART", primary_exchange: str = ""
    ) -> Any:
        from ibapi.contract import Contract

        c = Contract()
        c.symbol = ib_symbol(symbol)
        c.secType = "STK"
        c.exchange = exchange or "SMART"
        c.currency = "USD"
        if primary_exchange:
            c.primaryExchange = primary_exchange
        # OVERNIGHT 不用 SMART 的 conId，交易所和 primaryExchange 按夜盘合约填。
        if con_id and (exchange or "SMART") != "OVERNIGHT":
            c.conId = int(con_id)
        return c

    def _pump_detail(self, now: float) -> None:
        self._flush_detail_pending_cancels(now)
        try:
            self.detail.pump(
                self._detail_send,
                self._next_req,
                self._detail_contract,
                now=now,
            )
        except Exception:
            log.exception("详情页数据请求出错")


    def request_stats(self, now: float | None = None) -> dict:
        return self.monitor.snapshot(now)

    def subscriptions_view(self) -> dict:
        return {
            "positions": self._positions_subscribed,
            "pnl_req_id": self._pnl_req_id,
            "account_summary_req_id": self._acct_summary_req_id,
            "account_summary_live": self._acct_summary_live,
            "account_updates": self._acct_updates_subscribed,
            "greeks": dict(self._greeks_req),
            "mkt_data": dict(self._req_symbols),
            "pnl_single": dict(self._pnl_single_by_con),
        }

    def account_asof(self) -> str:
        return self._account_asof

    def positions_ready(self) -> bool:
        """重连后持仓有没有读完。最多等 10 秒，盈透一直不回也不能挡住平仓。"""
        with self._lock:
            return self._positions_seen is None or time.monotonic() - self._positions_asked_at > 10.0

    def account_ready(self) -> bool:
        return bool(self._account_ready)

    def connectivity_state(self) -> str:
        if not self.is_connected():
            if self.freeze_detector.frozen:
                return "gateway_frozen"
            return "disconnected"
        with self._lock:
            if self._is_us_mkt_degraded_locked():
                return "degraded"
        return "ok"

    def readonly_status(self) -> ReadOnlyStatus:
        return evaluate_readonly(
            capability_requested=self._capability_requested,
            confirmed=self._readonly_confirmed,
        )

    def managed_accounts(self) -> list[str]:
        with self._lock:
            return list(self._accounts)

    def managed_accounts_masked(self) -> list[str]:
        with self._lock:
            return [mask_account(a) for a in self._accounts]
