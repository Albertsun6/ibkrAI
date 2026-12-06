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
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any

from ibkr_engine.account_cards import ACCOUNT_NUMBER_TAGS, ACCOUNT_TEXT_TAGS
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
    TICK_DELAYED_LOW,
    TICK_DELAYED_OPEN,
    TICK_DELAYED_VOLUME,
    TICK_HIGH,
    TICK_LAST,
    TICK_LAST_SIZE,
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


def _contract_option_fields(contract: Any) -> dict[str, Any]:
    raw_mult = getattr(contract, "multiplier", None) or ""
    try:
        mult = float(raw_mult) if raw_mult not in ("", None) else 0.0
    except (TypeError, ValueError):
        mult = 0.0
    sec = getattr(contract, "secType", "STK") or "STK"
    if mult <= 0:
        mult = 100.0 if sec == "OPT" else 1.0
    expiry = str(getattr(contract, "lastTradeDateOrContractMonth", "") or "")
    if len(expiry) >= 8 and expiry.isdigit():
        expiry = f"{expiry[:4]}-{expiry[4:6]}-{expiry[6:8]}"
    right = str(getattr(contract, "right", "") or "").upper()
    if right in {"C", "CALL"}:
        right = "CALL"
    elif right in {"P", "PUT"}:
        right = "PUT"
    return {
        "expiry": expiry,
        "strike": float(getattr(contract, "strike", 0) or 0),
        "right": right,
        "multiplier": mult,
        "local_symbol": str(getattr(contract, "localSymbol", "") or ""),
        "sec_type": sec,
    }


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


def _merge_order(prev: ObservedOrder | None, incoming: ObservedOrder, *, from_status: bool) -> ObservedOrder:
    """openOrder 补合约和价格，orderStatus 补状态和成交量。空字段不把已有内容擦掉。"""
    if prev is None:
        return incoming
    perm_id = int(incoming.perm_id or 0) or int(prev.perm_id or 0)
    if int(incoming.client_id or 0):
        client_id = int(incoming.client_id)
    else:
        client_id = int(prev.client_id or 0)
    if int(incoming.ib_order_id or 0):
        order_id = int(incoming.ib_order_id)
    else:
        order_id = int(prev.ib_order_id or 0)
    symbol = incoming.symbol or prev.symbol
    side = incoming.side or prev.side
    order_ref = incoming.order_ref or prev.order_ref
    con_id = int(incoming.con_id or 0) or int(prev.con_id or 0)
    account = incoming.account or prev.account
    sec_type = incoming.sec_type or prev.sec_type
    expiry = incoming.expiry or prev.expiry
    strike = float(incoming.strike or 0) or float(prev.strike or 0)
    right = incoming.right or prev.right
    multiplier = float(incoming.multiplier or 0) or float(prev.multiplier or 0)
    local_symbol = incoming.local_symbol or prev.local_symbol
    order_type = incoming.order_type or prev.order_type
    aux_price = incoming.aux_price if incoming.aux_price is not None else prev.aux_price
    tif = incoming.tif or prev.tif
    oca_group = incoming.oca_group or prev.oca_group
    parent_id = int(incoming.parent_id or 0) or int(prev.parent_id or 0)
    avg_fill_price = incoming.avg_fill_price if incoming.avg_fill_price is not None else prev.avg_fill_price
    last_fill_price = incoming.last_fill_price if incoming.last_fill_price is not None else prev.last_fill_price
    why_held = incoming.why_held or prev.why_held
    outside_rth = bool(prev.outside_rth) if from_status else bool(incoming.outside_rth)
    conditions_summary = prev.conditions_summary if from_status else str(incoming.conditions_summary or "")
    conditions_raw = list(prev.conditions_raw or []) if from_status else list(incoming.conditions_raw or [])
    completed_time = incoming.completed_time or prev.completed_time
    completed_status = incoming.completed_status or prev.completed_status
    reject_reason = incoming.reject_reason or prev.reject_reason
    if incoming.limit_price is not None:
        limit = incoming.limit_price
    else:
        limit = prev.limit_price
    if from_status:
        filled = float(incoming.filled)
        remaining = float(incoming.remaining)
        qty = float(prev.qty) if prev.qty else float(incoming.qty)
        status = incoming.status or prev.status
    else:
        filled = float(prev.filled)
        remaining = float(prev.remaining) if (prev.filled or prev.remaining) else float(incoming.remaining)
        qty = float(incoming.qty) if incoming.qty else float(prev.qty)
        status = incoming.status or prev.status
    return ObservedOrder(
        ib_order_id=order_id,
        symbol=symbol,
        side=side,
        qty=qty,
        filled=filled,
        remaining=remaining,
        limit_price=limit,
        status=status,
        order_ref=order_ref,
        con_id=con_id,
        account=account,
        perm_id=perm_id,
        client_id=client_id,
        sec_type=sec_type,
        expiry=expiry,
        strike=strike,
        right=right,
        multiplier=multiplier,
        local_symbol=local_symbol,
        order_type=order_type,
        aux_price=aux_price,
        tif=tif,
        oca_group=oca_group,
        parent_id=parent_id,
        avg_fill_price=avg_fill_price,
        last_fill_price=last_fill_price,
        why_held=why_held,
        outside_rth=outside_rth,
        conditions_summary=conditions_summary,
        conditions_raw=conditions_raw,
        completed_time=completed_time,
        completed_status=completed_status,
        reject_reason=reject_reason,
    )


def execution_is_backfill(req_id: Any) -> bool:
    """reqExecutions 的 reqId 从 0 起。实时 execDetails 的 reqId 是 -1。"""
    try:
        return int(req_id) >= 0
    except (TypeError, ValueError):
        return False


def _matching_symbol_row(desc: Any) -> dict[str, Any] | None:
    """reqMatchingSymbols 的一条结果。公司名在 contract.description。"""
    if isinstance(desc, dict):
        contract = desc.get("contract") or desc
        long_name = str(desc.get("long_name") or desc.get("description") or "")
    else:
        contract = getattr(desc, "contract", None) or desc
        long_name = ""
    if contract is None:
        return None
    if not long_name:
        long_name = str(getattr(contract, "description", "") or getattr(contract, "long_name", "") or "")
    try:
        con_id = int(getattr(contract, "conId", 0) or (contract.get("con_id") if isinstance(contract, dict) else 0) or 0)
    except (TypeError, ValueError):
        con_id = 0
    if isinstance(contract, dict):
        symbol = str(contract.get("symbol") or "")
        sec_type = str(contract.get("sec_type") or contract.get("secType") or "")
        currency = str(contract.get("currency") or "")
        primary = str(contract.get("primary_exchange") or contract.get("primaryExchange") or "")
        if not long_name:
            long_name = str(contract.get("long_name") or contract.get("description") or "")
        if not con_id:
            try:
                con_id = int(contract.get("con_id") or contract.get("conId") or 0)
            except (TypeError, ValueError):
                con_id = 0
    else:
        symbol = str(getattr(contract, "symbol", "") or "")
        sec_type = str(getattr(contract, "secType", "") or "")
        currency = str(getattr(contract, "currency", "") or "")
        primary = str(getattr(contract, "primaryExchange", "") or "")
    if not symbol:
        return None
    return {
        "con_id": con_id,
        "symbol": symbol,
        "sec_type": sec_type or "STK",
        "currency": currency,
        "primary_exchange": primary,
        "long_name": long_name.strip(),
    }


# 空 ExecutionFilter 会让 Gateway 把缓存成交全部推回。30 秒对账一次时，大约几十条 execDetails 反复出现。
# 过滤器的 time 不带时区，Gateway 按自己机器的当地时间比较，所以这里用 gateway_timezone 而不是 UTC。
EXECUTION_FILTER_OVERLAP_SEC = 120


def execution_filter_time(moment: datetime, zone: ZoneInfo) -> str:
    """IB reqExecutions 的 time 字段。yyyymmdd-hh:mm:ss，钟面是 Gateway 时区。"""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(zone).strftime("%Y%m%d-%H:%M:%S")


def gateway_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo((name or "").strip() or "Asia/Hong_Kong")
    except Exception:
        return ZoneInfo("Asia/Hong_Kong")


def execution_since(
    watermark: datetime | None,
    *,
    now: datetime,
    lookback_hours: float,
    overlap_sec: int = EXECUTION_FILTER_OVERLAP_SEC,
) -> datetime:
    """下一次要拉的最早成交时间。有水位就从水位再往前 overlap，避免边界上的一笔被滤掉。"""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    if watermark is None:
        hours = float(lookback_hours)
        if hours < 1:
            hours = 1.0
        return now - timedelta(hours=hours)
    if watermark.tzinfo is None:
        watermark = watermark.replace(tzinfo=timezone.utc)
    return watermark.astimezone(timezone.utc) - timedelta(seconds=overlap_sec)


def _execution_filter(since: datetime | None = None, zone: ZoneInfo | None = None) -> Any:
    try:
        from ibapi.execution import ExecutionFilter

        filt = ExecutionFilter()
    except ImportError:
        filt = type("ExecutionFilter", (), {})()
        filt.clientId = 0
        filt.acctCode = ""
        filt.time = ""
        filt.symbol = ""
        filt.secType = ""
        filt.exchange = ""
        filt.side = ""
    if since is not None:
        filt.time = execution_filter_time(since, zone or ZoneInfo("Asia/Hong_Kong"))
    return filt


class IbapiBroker:
    def __init__(self, cfg: EngineConfig, session: Any | None = None) -> None:
        install_ibapi_guard()
        self.cfg = cfg
        self.monitor = RequestMonitor(cfg.pacing_per_sec, cfg.pacing_per_min)
        self._lock = threading.Lock()
        self._quotes: dict[str, Quote] = {}
        self._positions: dict[str, Position] = {}
        self._orders: dict[str, ObservedOrder] = {}
        self._completed_orders: dict[str, ObservedOrder] = {}
        self._completed_orders_snapshot: dict[str, ObservedOrder] | None = None
        self._order_observer: Any = None
        self._last_foreign_order_at = ""
        self._order_messages: dict[int, list[str]] = {}
        self._execs: dict[str, ObservedExecution] = {}
        self._exec_origin: dict[str, str] = {}
        self._pending_commission: dict[str, dict[str, Any]] = {}
        self._accounts: list[str] = []
        self._pnl = AccountPnL(0.0, 0.0, 0.0, 0.0)
        # 概览新卡片用的账户数。按字段名留一份，和上面 9 项一样，不按币种分行。
        self._account_extra: dict[str, Any] = {}
        self._connected = False
        self._degraded = False
        self._account_ready = False
        self._thread: threading.Thread | None = None
        self._last_heartbeat = 0.0
        self._last_heartbeat_sent = 0.0
        self._capability_requested = False
        self._readonly_confirmed = False
        self._raw_session = session
        self._session = AllowlistedClient(session) if session is not None else None
        self._req_id = 1000
        self._clear_subscription_maps()
        self._watch_active = False
        self._watch_wanted: list[str] = []
        self._watch_contracts: dict[str, dict[str, Any]] = {}
        self._picks_active = False
        self._picks_wanted: list[str] = []
        self._index_active = False
        self._book_symbol = ""
        self._mkt_line_cap: int | None = None
        self._session_marks: dict[str, dict[str, Any]] = {}
        self._snap_open: set[int] = set()
        self._snap_last: dict[str, float] = {}
        self._day_open_qty: dict[int, tuple[str, float]] = {}
        self._mkt_data_type = MKT_DATA_FROZEN
        self._primary_ex = {}
        self._overnight_quotes: dict[str, Quote] = {}
        self._delayed_switched = False
        self._last_reconcile = 0.0
        self._last_completed_reconcile = 0.0
        self._exec_watermark: datetime | None = None
        self._orders_snapshot: set[str] | None = None
        self._farm_down_since: dict[int, float] = {}
        self._socket_dead = False
        self._acct_updates_subscribed = False
        self._greeks_req: dict[int, int] = {}
        self._account_asof = ""
        # 个股详情页按需数据（#52）。缓存放 data_dir/market_cache，断线也能看上次的日 K。
        data_dir = getattr(cfg, "data_dir", None)
        self.detail = DetailFeed(cache_dir_for(data_dir) if data_dir else None)
        self._chat_contracts: dict[int, dict[str, Any]] = {}
        self._symbol_search: dict[int, dict[str, Any]] = {}
        self._next_order_id: int | None = None
        self._whatif_done: dict[int, dict[str, Any]] = {}
        self._whatif_events: dict[int, threading.Event] = {}
        self._last_whatif_states: dict[int, dict[str, Any]] = {}
        self._suppressed_late_cancel_errors = 0
        # 单腿期权链参数、合约、市场规则缓存、单所有权 32 路链池与 4 路单腿临时池。
        self._opt_params_pending: dict[int, dict[str, Any]] = {}
        self._opt_params_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._opt_contract_cache: dict[tuple[str, str, float, str, int], tuple[float, dict[str, Any]]] = {}
        self._market_rules_pending: dict[int, dict[str, Any]] = {}
        self._market_rules_cache: dict[int, list[tuple[float, float]]] = {}
        self._opt_pool_key: tuple[str, str] | None = None
        self._opt_pool_owner: str = ""
        self._opt_pool_touched = 0.0
        self._opt_pool_by_req: dict[int, tuple[float, str]] = {}
        self._opt_pool_by_leg: dict[tuple[float, str], int] = {}
        self._opt_pool_quotes: dict[tuple[float, str], dict[str, Any]] = {}
        self._opt_pending_cancels: set[int] = set()
        self._opt_single_by_req: dict[int, tuple[str, str, float, str]] = {}
        self._opt_single_by_leg: dict[tuple[str, str, float, str], int] = {}
        self._opt_single_quotes: dict[tuple[str, str, float, str], dict[str, Any]] = {}
        self._opt_single_touched: dict[tuple[str, str, float, str], float] = {}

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
        self._recent_cancelled_mkt: dict[int, tuple[float, str]] = {}
        self._book_bids: list[dict[str, float]] = []
        self._book_asks: list[dict[str, float]] = []
        self._book_ticks: list[dict[str, Any]] = []
        self._book_available = False
        self._book_reason = ""
        self._subscribed_specs: list[ContractSpec] = []
        self._acct_updates_subscribed = False
        self._greeks_req = {}
        self._pnl_single_by_con: dict[int, int] = {}
        self._pnl_single_by_req: dict[int, int] = {}
        self._overnight_req: dict[int, str] = {}
        self._overnight_by_symbol: dict[str, int] = {}
        self._md_by_req: dict[int, int] = {}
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
        if method in {"cancelMktData", "cancelTickByTickData"} and args:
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
                if broker.detail.on_tick_price(int(reqId), int(tickType), price):
                    return
                if broker._on_opt_pool_tick(int(reqId), int(tickType), float(price or 0)):
                    return
                broker._on_tick(reqId, int(tickType), float(price or 0))

            def tickGeneric(self, reqId, tickType, value) -> None:  # noqa: N802
                if int(tickType) != TICK_OPTION_IMPLIED_VOL:
                    return
                if broker.detail.on_tick_price(int(reqId), int(tickType), value):
                    return
                broker._on_tick(int(reqId), int(tickType), float(value or 0))

            def tickSnapshotEnd(self, reqId) -> None:  # noqa: N802
                broker._on_snapshot_end(int(reqId))

            def tickSize(self, reqId, tickType, size) -> None:  # noqa: N802
                # 详情页用成交量、90 日均量。选股列表同时记下成交量和买卖盘量。
                # 10.50 的 size 是 Decimal，例如碎股成交量。
                broker.detail.on_tick_size(int(reqId), int(tickType), size)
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
                    return
                broker._on_market_data_type(int(reqId), int(marketDataType or 0))

            def historicalData(self, reqId, bar) -> None:  # noqa: N802
                broker.detail.on_hist_bar(int(reqId), bar)

            def historicalDataEnd(self, reqId, start, end) -> None:  # noqa: N802
                broker.detail.on_hist_end(int(reqId))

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
                if broker._on_opt_pool_greeks(int(reqId), int(tickType), impliedVol, delta, gamma, theta, vega):
                    return
                broker._on_option_greeks(int(reqId), delta, gamma, theta, vega)

            def currentTime(self, time_) -> None:  # noqa: N802
                broker._last_heartbeat = time.monotonic()

            def error(self, *args, **kwargs) -> None:
                broker.on_ib_error(*args, **kwargs)

            def connectionClosed(self) -> None:  # noqa: N802
                broker._on_socket_dead()

        raw = _Session()
        self._raw_session = raw
        return AllowlistedClient(raw)

    def _on_socket_dead(self) -> None:
        self._connected = False
        self._socket_dead = True
        self._degraded = True
        self._account_ready = False
        self._clear_subscription_maps()
        self.detail.reset_requests()

    def _mark_connected(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        self._connected = True
        self._socket_dead = False
        self._degraded = False
        self._last_heartbeat = t
        # 类型 2：盘中仍是实时，收盘后给冻结数据，开盘自动回到实时。
        # 纸账户没有实时订阅时，354/10186 再切一次到类型 4（延时冻结），不切回 1。
        self._send("reqMarketDataType", MKT_DATA_FROZEN, now=t)
        self._mkt_data_type = MKT_DATA_FROZEN
        self._open_stream_subscriptions(t)
        self.reconcile(now=t, force=True)

    def note_next_valid_id(self, order_id: int) -> None:
        """只往大了调。重连时 Gateway 给了更大的号才覆盖。"""
        with self._lock:
            if self._next_order_id is None or int(order_id) > self._next_order_id:
                self._next_order_id = int(order_id)

    def take_order_id(self) -> int | None:
        with self._lock:
            if self._next_order_id is None:
                return None
            current = self._next_order_id
            self._next_order_id += 1
            return current

    def expect_what_if(self, order_id: int) -> None:
        with self._lock:
            self._whatif_events.setdefault(int(order_id), threading.Event())

    def wait_what_if(self, order_id: int, timeout: float = 8.0) -> dict[str, Any] | None:
        oid = int(order_id)
        try:
            with self._lock:
                done = self._whatif_done.get(oid)
                if done is not None:
                    return done
                event = self._whatif_events.setdefault(oid, threading.Event())
            event.wait(timeout)
            with self._lock:
                return self._whatif_done.get(oid)
        finally:
            with self._lock:
                self._whatif_events.pop(oid, None)
                self._whatif_done.pop(oid, None)

    def note_order_message(self, order_id: int, text: str) -> None:
        """原样留下 IB 返回的警告或拒单说明，不改写、不丢。"""
        cleaned = (text or "").strip()
        if order_id <= 0 or not cleaned:
            return
        with self._lock:
            bucket = self._order_messages.setdefault(int(order_id), [])
            if cleaned not in bucket:
                bucket.append(cleaned)

    def order_warnings(self) -> dict[int, list[str]]:
        with self._lock:
            return {key: list(value) for key, value in self._order_messages.items()}

    def _store_what_if(self, order_id: int, order_state: Any) -> None:
        warnings: list[str] = []
        warn = str(getattr(order_state, "warningText", "") or "").strip()
        reject = str(getattr(order_state, "rejectReason", "") or "").strip()
        if warn:
            warnings.append(warn)
        def _clean_state_num(attr: str) -> str | None:
            value = getattr(order_state, attr, None)
            if value in (None, ""):
                return None
            sval = str(value).strip()
            if not sval or "1.7976931348623157" in sval:
                return None
            try:
                fval = float(sval)
                if not math.isfinite(fval) or abs(fval) >= 1e100:
                    return None
                return f"{fval:.2f}"
            except (TypeError, ValueError):
                return sval

        margin_states: dict[str, Any] = {}
        for key, b_attr, c_attr, a_attr in (
            ("init_margin", "initMarginBefore", "initMarginChange", "initMarginAfter"),
            ("maint_margin", "maintMarginBefore", "maintMarginChange", "maintMarginAfter"),
            ("equity_with_loan", "equityWithLoanBefore", "equityWithLoanChange", "equityWithLoanAfter"),
        ):
            before_v = _clean_state_num(b_attr)
            change_v = _clean_state_num(c_attr)
            after_v = _clean_state_num(a_attr)
            if any(v is not None for v in (before_v, change_v, after_v)):
                margin_states[key] = {"before": before_v, "change": change_v, "after": after_v}
        comm_v = _clean_state_num("commissionAndFees") or _clean_state_num("commission")
        if comm_v is not None:
            margin_states["commission"] = comm_v
        parts: list[str] = []
        for candidates in (
            (("初始保证金变化", "initMarginChange"), ("初始保证金(估)", "initMarginAfter")),
            (("维持保证金变化", "maintMarginChange"), ("维持保证金(估)", "maintMarginAfter")),
            (("佣金", "commissionAndFees"), ("佣金", "commission")),
        ):
            chosen_label = ""
            chosen = None
            for label, attr in candidates:
                chosen = _clean_state_num(attr)
                if chosen is not None:
                    chosen_label = label
                    break
            if chosen is not None:
                parts.append(f"{chosen_label} {chosen}")
        result = {
            "warnings": warnings,
            "margin": "；".join(parts) if parts else "拿不到",
            "margin_states": margin_states,
            "reject": reject,
        }
        with self._lock:
            self._whatif_done[int(order_id)] = result
            states_map = getattr(self, "_last_whatif_states", None)
            if isinstance(states_map, dict):
                states_map[int(order_id)] = dict(margin_states)
                if len(states_map) > 64:
                    for old_id in list(states_map.keys())[:-32]:
                        states_map.pop(old_id, None)
            if len(self._whatif_done) > 64:
                for old_id in list(self._whatif_done.keys())[:-32]:
                    self._whatif_done.pop(old_id, None)
                    self._whatif_events.pop(old_id, None)
            event = self._whatif_events.get(int(order_id))
            if event is not None:
                event.set()

    def what_if_states(self, order_id: int) -> dict[str, Any]:
        with self._lock:
            return dict(self._last_whatif_states.get(int(order_id)) or {})

    def contract_choices(self, symbol: str, timeout: float = 5.0) -> dict:
        """查一只股票的合约。多个结果都返回，不自动挑。没连上就 error=disconnected。"""
        if not self.is_connected() or self._session is None:
            return {"rows": [], "error": "disconnected"}
        from ibapi.contract import Contract

        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._chat_contracts[req] = box
        contract = Contract()
        contract.symbol = (symbol or "").upper()
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        if not self._send("reqContractDetails", req, contract):
            with self._lock:
                self._chat_contracts.pop(req, None)
            return {"rows": [], "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._chat_contracts.pop(req, box)
        rows = list(done.get("rows") or [])
        if not rows:
            return {"rows": [], "error": str(done.get("error") or "empty")}
        return {"rows": rows, "error": ""}

    def _chat_contract_row(self, req_id: int, details: Any) -> None:
        contract = getattr(details, "contract", None)
        raw_exchs = [tok.strip().upper() for tok in str(getattr(details, "validExchanges", "") or "").split(",")]
        raw_rules = [tok.strip() for tok in str(getattr(details, "marketRuleIds", "") or "").split(",")]
        rule_by_exch: dict[str, int] = {}
        rule_ids: list[int] = []
        for idx, tok in enumerate(raw_rules):
            if tok.isdigit():
                rid = int(tok)
                if idx < len(raw_exchs) and raw_exchs[idx]:
                    rule_by_exch[raw_exchs[idx]] = rid
                if rid not in rule_ids:
                    rule_ids.append(rid)
        smart_rule_id = rule_by_exch.get("SMART") or (rule_ids[0] if rule_ids else 0)
        if smart_rule_id:
            rule_ids = [smart_rule_id] + [r for r in rule_ids if r != smart_rule_id]
        row = {
            "con_id": int(getattr(contract, "conId", 0) or 0),
            "symbol": str(getattr(contract, "symbol", "") or ""),
            "currency": str(getattr(contract, "currency", "") or ""),
            "primary_exchange": str(getattr(contract, "primaryExchange", "") or ""),
            "sec_type": str(getattr(contract, "secType", "") or "STK"),
            "expiry": str(getattr(contract, "lastTradeDateOrContractMonth", "") or ""),
            "strike": float(getattr(contract, "strike", 0) or 0),
            "right": str(getattr(contract, "right", "") or ""),
            "multiplier": int(float(getattr(contract, "multiplier", 1) or 1)),
            "trading_class": str(getattr(contract, "tradingClass", "") or ""),
            "local_symbol": str(getattr(contract, "localSymbol", "") or ""),
            "long_name": str(getattr(details, "longName", "") or ""),
            "stock_type": str(getattr(details, "stockType", "") or ""),
            "min_tick": float(getattr(details, "minTick", 0) or 0) or 0.01,
            "smart_rule_id": smart_rule_id,
            "rule_by_exch": rule_by_exch,
            "market_rule_ids": rule_ids,
        }
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return
            box["rows"].append(row)

    def _chat_contract_end(self, req_id: int) -> None:
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return
            box["event"].set()

    def _chat_contract_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._chat_contracts.get(int(req_id))
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error"] = "empty"
            box["event"].set()
            return True

    def on_ib_error(self, *args: Any, **kwargs: Any) -> None:
        req_id, code, message = parse_ib_error(*args, **kwargs)
        now = time.monotonic()
        if is_readonly_confirmation(code, message):
            first = False
            with self._lock:
                if not self._readonly_confirmed:
                    self._readonly_confirmed = True
                    first = True
            self.monitor.note_error(code, key="readonly-321", message=f"321 只读确认：{message}")
            if first:
                log.info("Read-Only API 已确认（error %s req=%s）：%s", code, req_id, message)
            return
        if req_id is not None and req_id >= 0 and self._symbol_search_error(int(req_id), code, message):
            return
        if req_id is not None and req_id >= 0 and self._opt_param_error(int(req_id), code, message):
            return
        if req_id is not None and req_id >= 0 and self._chat_contract_error(int(req_id), code, message):
            return
        if self._note_book_error(req_id, code, message, now=now):
            self.monitor.note_error(code, key=f"book-{code}", message=f"盘口 req={req_id}：{message}")
            return
        if req_id is not None and req_id >= 0:
            handled, label = self.detail.on_error_with_label(req_id, code, message)
            if handled:
                tag = label or f"req={req_id}"
                self.monitor.note_error(
                    code,
                    key=f"detail-{code}",
                    message=f"详情页请求 {tag} req={req_id}：{message}",
                    detail_label=label,
                )
                log.info("详情页请求 %s req=%s code=%s %s", label or "-", req_id, code, message)
                return
        if code == IB_ERR_ACCOUNT_SUMMARY_MAX:
            self._acct_summary_live = max(self._acct_summary_live, ACCOUNT_SUMMARY_HARD_CAP)
            self.monitor.note_error(322, key="err-322", message=message)
            log.warning("ibapi error req=%s code=322 %s", req_id, message)
            return
        if code == IB_ERR_PACING:
            self.monitor.note_error(100, key="err-100", message=message)
            log.warning("ibapi pacing 100：%s", message)
            return
        if code == IB_ERR_MAX_TICKERS and req_id is not None and int(req_id) > 0:
            if self._release_page_market_line(int(req_id)) or self._release_opt_market_line(int(req_id)):
                self.monitor.note_error(101, key="err-101", message=message or "行情线数已满")
                log.warning("行情线数已满，退回行情订阅 req=%s %s", req_id, message)
                return
        if req_id is not None and int(req_id) > 0 and self._opt_pool_error(int(req_id), code, message):
            return
        if code == IB_ERR_CLIENTID_IN_USE:
            self.monitor.note_error(326, key="err-326", message="clientId 已被占用，不会轮换 id")
            log.error("clientId=%s 已被占用（326）。不会改 id，退避后重试。", self.cfg.ib_client_id)
            self.monitor.backoff_until = now + max(self.cfg.reconnect_initial_sec, 5.0)
            return
        if code == IB_ERR_CONNECTIVITY_LOST:
            self._degraded = True
            self.monitor.note_error(1100, key="err-1100", message="与 IBKR 的连接丢失（1100）")
            log.warning("1100 连接丢失，进入降级")
            return
        if code == IB_ERR_CONNECTIVITY_RESTORED_DATA_LOST:
            self._degraded = False
            self.monitor.clear_alarm("err-1100")
            log.warning("1101 连接恢复但数据丢失，重订流并对账")
            self._resubscribe_after_data_loss(now)
            return
        if code == IB_ERR_CONNECTIVITY_RESTORED_DATA_KEPT:
            self._degraded = False
            self.monitor.clear_alarm("err-1100")
            log.info("1102 连接恢复且数据仍在，不重订行情，补拉未成交单")
            self.request_open_orders(now=now, force=True)
            return
        if code in IB_ERR_FARM_OK:
            self._farm_down_since.pop(code - 1, None)
            log.info("ibapi farm ok code=%s %s", code, message)
            return
        if code in IB_ERR_FARM_BROKEN:
            self._farm_down_since.setdefault(code, now)
            log.warning("ibapi farm broken code=%s %s", code, message)
            return
        if code in IB_ERR_DELAYED_SWITCH:
            self._switch_delayed_once(now, message)
            return
        if code == IB_ERR_READONLY_REJECT:
            self.monitor.note_error(321, key="err-321-other", message=message)
            log.info("ibapi error req=%s code=321 %s", req_id, message)
            return
        if code in (300, 10168) and req_id is not None and int(req_id) > 0:
            cancelled_method = self._consume_recent_cancel(int(req_id), now)
            if cancelled_method is not None:
                self._suppressed_late_cancel_errors += 1
                log.debug(
                    "忽略已取消行情的迟到回报 req=%s method=%s code=%s count=%s",
                    req_id,
                    cancelled_method,
                    code,
                    self._suppressed_late_cancel_errors,
                )
                return
        if req_id is not None and int(req_id) > 0 and (message or "").strip():
            err_txt = f"{code} {message}".strip()
            self.note_order_message(int(req_id), err_txt)
            if int(code) in {201, 202} or 200 <= int(code) < 300:
                self._attach_order_reject(int(req_id), err_txt)
        log.warning("ibapi error req=%s code=%s %s", req_id, code, message)

    def check_farm_alarms(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        limit = float(self.cfg.farm_down_alarm_sec)
        for code, since in list(self._farm_down_since.items()):
            if t - since >= limit:
                self.monitor.note_error(
                    code,
                    key=f"farm-down-{code}",
                    message=f"行情农场 {code} 已中断超过 {limit:.0f}s",
                )

    def _switch_delayed_once(self, now: float, message: str) -> None:
        if self._delayed_switched:
            return
        self._delayed_switched = True
        self.monitor.note_error(354, key="delayed-354", message=f"无实时权限，改用延时冻结：{message}", kind="hint")
        self._send("reqMarketDataType", MKT_DATA_DELAYED_FROZEN, now=now)
        self._mkt_data_type = MKT_DATA_DELAYED_FROZEN

    def _open_stream_subscriptions(self, now: float) -> None:
        if not self._positions_subscribed:
            if self._send("reqPositions", now=now):
                self._positions_subscribed = True
        self._open_pnl(now)
        self._open_account_summary(now)
        self._open_account_updates(now)
        self._sync_pnl_single(now)

    def _open_pnl(self, now: float) -> None:
        if self._pnl_req_id is not None:
            return
        acct = ""
        with self._lock:
            if self._accounts:
                acct = self._accounts[0]
        if not acct:
            return
        req_id = self._next_req()
        if self._send("reqPnL", req_id, acct, "", now=now):
            self._pnl_req_id = req_id

    def _sync_pnl_single(self, now: float | None = None) -> None:
        """每个持仓一条 reqPnLSingle。已订过的不重发。持仓消失才 cancel。"""
        if not self._connected or self._socket_dead or self._session is None:
            return
        t = time.monotonic() if now is None else now
        with self._lock:
            acct = self._accounts[0] if self._accounts else ""
            wanted = {int(pos.con_id) for pos in self._positions.values() if int(pos.con_id or 0) > 0}
            current = dict(self._pnl_single_by_con)
        if not acct:
            return
        for con_id, req_id in current.items():
            if con_id in wanted:
                continue
            if self._send("cancelPnLSingle", req_id, now=t):
                self._pnl_single_by_con.pop(con_id, None)
                self._pnl_single_by_req.pop(req_id, None)
        for con_id in sorted(wanted):
            if con_id in self._pnl_single_by_con:
                continue
            req_id = self._next_req()
            # modelCode 留空。账户号只放在出站参数里，不写日志。
            if not self._send("reqPnLSingle", req_id, acct, "", int(con_id), now=t):
                break
            self._pnl_single_by_con[con_id] = req_id
            self._pnl_single_by_req[req_id] = con_id

    def _on_pnl_single(self, req_id: int, pos: Any, daily: Any, unrealized: Any, realized: Any, value: Any) -> None:
        con_id = self._pnl_single_by_req.get(int(req_id))
        if not con_id:
            return
        daily_n = _ib_number(daily)
        unreal_n = _ib_number(unrealized)
        value_n = _ib_number(value)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for key, prev in list(self._positions.items()):
                if int(prev.con_id or 0) != int(con_id):
                    continue
                fields: dict[str, Any] = {"pnl_single_at": now_iso}
                if daily_n is not None:
                    fields["daily_pnl"] = daily_n
                if unreal_n is not None:
                    fields["unrealized_pnl"] = unreal_n
                if value_n is not None:
                    fields["pnl_single_value"] = value_n
                realized_n = _ib_number(realized)
                if realized_n is not None:
                    fields["realized_day"] = realized_n
                fields["day_open_qty"] = self._day_open_qty_locked(int(con_id), float(prev.qty or 0))
                self._positions[key] = self._copy_pos(prev, **fields)

    def _open_account_updates(self, now: float) -> None:
        if self._acct_updates_subscribed:
            return
        acct = ""
        with self._lock:
            if self._accounts:
                acct = self._accounts[0]
        if not acct:
            return
        if self._send("reqAccountUpdates", True, acct, now=now):
            self._acct_updates_subscribed = True

    def _open_account_summary(self, now: float) -> None:
        key = ("All", ACCOUNT_SUMMARY_TAGS)
        if self._acct_summary_req_id is not None and self._acct_summary_key == key:
            return
        if self._acct_summary_live >= ACCOUNT_SUMMARY_HARD_CAP:
            self.monitor.note_error(
                322,
                key="acct-summary-hard",
                message="账户摘要已达硬上限 2，拒绝再开",
            )
            return
        replacing = self._acct_summary_req_id is not None
        if replacing and self._connected and not self._socket_dead:
            self._send("cancelAccountSummary", self._acct_summary_req_id, now=now)
            self._acct_summary_live = max(0, self._acct_summary_live - 1)
            self._acct_summary_req_id = None
        elif (not replacing) and self._acct_summary_live >= ACCOUNT_SUMMARY_SOFT_CAP:
            self.monitor.note_error(
                322,
                key="acct-summary-cap",
                message="账户摘要已有 1 路长订阅，拒绝再开",
            )
            return
        if self._acct_summary_live >= ACCOUNT_SUMMARY_SOFT_CAP:
            self.monitor.note_error(
                322,
                key="acct-summary-cap",
                message="账户摘要已有 1 路长订阅，拒绝再开",
            )
            return
        req_id = self._next_req()
        if self._send("reqAccountSummary", req_id, "All", ACCOUNT_SUMMARY_TAGS, now=now):
            self._acct_summary_req_id = req_id
            self._acct_summary_key = key
            self._acct_summary_live += 1

    def _resubscribe_after_data_loss(self, now: float) -> None:
        specs = list(self._subscribed_specs)
        self._clear_subscription_maps()
        self._subscribed_specs = specs
        self._open_stream_subscriptions(now)
        if specs:
            self.subscribe(specs, now=now)
        self._sync_underlying_market_data(now)
        self._sync_pnl_single(now)
        self.reconcile(now=now, force=True)

    def fallback_delayed_market_data(self) -> None:
        return

    def _on_market_data_type(self, req_id: int, md_type: int) -> None:
        if md_type <= 0:
            return
        delayed = md_type in (3, 4)
        with self._lock:
            self._mkt_data_type = md_type
            self._md_by_req[int(req_id)] = md_type
            if req_id in self._overnight_req:
                symbol = self._overnight_req[req_id]
                prev = self._overnight_quotes.get(symbol)
                if prev is not None:
                    self._overnight_quotes[symbol] = replace(prev, delayed=delayed, market_data_type=md_type)
                return
            if int(req_id) in self._opt_pool_by_req:
                leg = self._opt_pool_by_req[int(req_id)]
                slot = self._opt_pool_quotes.setdefault(leg, {})
                slot["md_type"] = md_type
                if delayed:
                    slot["delayed"] = True
                return
            if int(req_id) in self._opt_single_by_req:
                sleg = self._opt_single_by_req[int(req_id)]
                slot = self._opt_single_quotes.setdefault(sleg, {})
                slot["md_type"] = md_type
                if delayed:
                    slot["delayed"] = True
                return
            symbol = self._req_symbols.get(int(req_id))
            if symbol and symbol in self._quotes:
                self._quotes[symbol] = replace(self._quotes[symbol], delayed=delayed, market_data_type=md_type)
                self._revalue_positions_locked()
                return
            # 对不上请求号时，只有延时才把已有报价标成延时。冻结不标成延时。
            if not delayed:
                return
            for sym, quote in list(self._quotes.items()):
                self._quotes[sym] = replace(quote, delayed=True, market_data_type=md_type)
            self._revalue_positions_locked()

    def _replace_pnl(self, **fields: Any) -> None:
        pnl = self._pnl
        now = datetime.now(timezone.utc).isoformat()
        nlv = float(fields.get("net_liquidation", pnl.net_liquidation))
        ex_liq = float(fields.get("excess_liquidity", pnl.excess_liquidity))
        init_m = float(fields.get("init_margin", pnl.init_margin))
        maint_m = float(fields.get("maint_margin", pnl.maint_margin))
        cush = fields.get("cushion", pnl.cushion)
        if maint_m > 0 and nlv > 0 and 0 <= ex_liq < nlv * 0.999:
            if cush is None or float(cush) >= 0.9999:
                cush = round(ex_liq / nlv, 6)
        self._pnl = AccountPnL(
            daily_pnl=float(fields.get("daily_pnl", pnl.daily_pnl)),
            unrealized_pnl=float(fields.get("unrealized_pnl", pnl.unrealized_pnl)),
            realized_pnl=float(fields.get("realized_pnl", pnl.realized_pnl)),
            net_liquidation=nlv,
            excess_liquidity=ex_liq,
            init_margin=init_m,
            maint_margin=maint_m,
            cushion=cush,
            highest_severity=str(fields.get("highest_severity", pnl.highest_severity) or ""),
            updated_at=now,
        )

    def _on_account_summary(self, tag: str, value: Any) -> None:
        if tag == "AccountReady":
            self._account_ready = str(value).lower() not in {"false", "0", "n"}
            return
        if tag == "HighestSeverity":
            with self._lock:
                self._replace_pnl(highest_severity=str(value or ""))
            return
        if tag in ACCOUNT_TEXT_TAGS:
            text = str(value if value is not None else "").strip()
            if text:
                with self._lock:
                    self._account_extra[tag] = text
            return
        number = _finite(value)
        if number is None:
            return
        with self._lock:
            if tag == "NetLiquidation":
                self._replace_pnl(net_liquidation=number)
            elif tag == "DailyPnL":
                self._replace_pnl(daily_pnl=number)
            elif tag == "UnrealizedPnL":
                self._replace_pnl(unrealized_pnl=number)
            elif tag == "RealizedPnL":
                self._replace_pnl(realized_pnl=number)
            elif tag == "ExcessLiquidity":
                self._replace_pnl(excess_liquidity=number)
            elif tag == "InitMarginReq":
                self._replace_pnl(init_margin=number)
            elif tag == "MaintMarginReq":
                self._replace_pnl(maint_margin=number)
            elif tag == "Cushion":
                from ibkr_engine.analytics import parse_cushion

                self._replace_pnl(cushion=parse_cushion(number))
            elif tag in ACCOUNT_NUMBER_TAGS:
                self._account_extra[tag] = number

    def _on_tick(self, req_id: int, tick_type: int, price: float) -> None:
        if int(tick_type) == TICK_OPTION_IMPLIED_VOL:
            self._set_implied_vol(req_id, price)
            return
        delayed_tick = tick_type in _DELAYED_TICKS
        if price <= 0 and not delayed_tick:
            return
        with self._lock:
            if req_id in self._overnight_req:
                self._store_overnight_tick_locked(req_id, tick_type, price, delayed_tick)
                return
            symbol = self._req_symbols.get(req_id)
            if not symbol:
                return
            prev = self._quotes.get(symbol)
            last = prev.last if prev else 0.0
            bid = prev.bid if prev else 0.0
            ask = prev.ask if prev else 0.0
            close = prev.close if prev else 0.0
            opened = prev.open if prev else 0.0
            high = prev.high if prev else 0.0
            low = prev.low if prev else 0.0
            con_id = prev.con_id if prev else 0
            md_type = self._md_by_req.get(req_id)
            if md_type is None:
                md_type = prev.market_data_type if prev else self._mkt_data_type
            if delayed_tick:
                delayed = True
                if int(md_type) < 3:
                    md_type = 3
            else:
                delayed = int(md_type) in (3, 4)
            if tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                last = price
            elif tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0:
                bid = price
            elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
                ask = price
            elif tick_type in (TICK_CLOSE, TICK_DELAYED_CLOSE) and price > 0:
                close = price
            elif tick_type in (TICK_OPEN, TICK_DELAYED_OPEN) and price > 0:
                opened = price
            elif tick_type in (TICK_HIGH, TICK_DELAYED_HIGH) and price > 0:
                high = price
            elif tick_type in (TICK_LOW, TICK_DELAYED_LOW) and price > 0:
                low = price
            if last <= 0 and (bid > 0 or ask > 0):
                last = bid or ask
            base = prev or Quote(symbol, con_id, 0.0)
            self._quotes[symbol] = replace(
                base,
                symbol=symbol,
                con_id=con_id or base.con_id,
                last=last,
                bid=bid,
                ask=ask,
                close=close,
                open=opened,
                high=high,
                low=low,
                ts=datetime.now(timezone.utc),
                delayed=delayed,
                market_data_type=md_type,
            )
            if tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                self._stamp_session_locked(symbol, price, req_id=req_id)
            self._revalue_positions_locked()

    def _store_overnight_tick_locked(self, req_id: int, tick_type: int, price: float, delayed_tick: bool) -> None:
        """夜盘和 SMART 分开存。不写进持仓现价，避免夜盘 last 盖住盘中收盘。"""
        symbol = self._overnight_req.get(req_id) or ""
        if not symbol:
            return
        prev = self._overnight_quotes.get(symbol)
        last = prev.last if prev else 0.0
        bid = prev.bid if prev else 0.0
        ask = prev.ask if prev else 0.0
        close = prev.close if prev else 0.0
        md_type = self._md_by_req.get(req_id)
        if md_type is None:
            md_type = prev.market_data_type if prev else self._mkt_data_type
        if delayed_tick:
            delayed = True
            if int(md_type) < 3:
                md_type = 3
        else:
            delayed = int(md_type) in (3, 4)
        if tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
            last = price
        elif tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0:
            bid = price
        elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
            ask = price
        elif tick_type in (TICK_CLOSE, TICK_DELAYED_CLOSE) and price > 0:
            close = price
        base = prev or Quote(symbol, 0, 0.0)
        self._overnight_quotes[symbol] = replace(
            base,
            symbol=symbol,
            last=last,
            bid=bid,
            ask=ask,
            close=close,
            ts=datetime.now(timezone.utc),
            delayed=delayed,
            market_data_type=int(md_type or 0),
        )
        if tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
            self._stamp_session_locked(symbol, price, slot="overnight", req_id=req_id)

    def _on_snapshot_end(self, req_id: int) -> None:
        with self._lock:
            self._snap_open.discard(int(req_id))

    def _day_open_qty_locked(self, con_id: int, qty: float) -> float:
        """当天第一次看见的数量。之后数量变小，就是减过仓。调用时已经拿着锁。"""
        from zoneinfo import ZoneInfo

        day = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        row = self._day_open_qty.get(int(con_id))
        if row is None or row[0] != day:
            self._day_open_qty[int(con_id)] = (day, float(qty))
            return float(qty)
        return float(row[1])

    def _stamp_session_locked(self, symbol: str, price: float, slot: str = "", req_id: int | None = None) -> None:
        """只把快照结束之后的成交记进当前时段。

        刚订阅时 IB 会先回推上一笔成交。那一笔不属于现在这个时段，也不许留到第二天当主价。
        交易日一变，这份记录清空。
        """
        if price <= 0 or not symbol:
            return
        from zoneinfo import ZoneInfo

        from ibkr_engine.us_session import session_status

        day = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        box = self._session_marks.setdefault(symbol, {})
        if str(box.get("_day") or "") != day:
            box.clear()
            box["_day"] = day
            self._snap_last.pop(symbol, None)
        live = req_id is None or int(req_id) not in self._snap_open
        if not live:
            seen = self._snap_last.get(symbol)
            if seen is None or abs(float(seen) - float(price)) <= 1e-9:
                self._snap_last[symbol] = float(price)
                return
            if req_id is not None:
                self._snap_open.discard(int(req_id))
        key = slot
        if not key:
            kind = str(session_status(datetime.now(timezone.utc))["kind"])
            key = {"pre": "pre", "rth": "rth", "post": "post", "overnight": "overnight"}.get(kind, "")
        if not key:
            return
        box[key] = float(price)

    def session_marks(self) -> dict[str, dict[str, float]]:
        with self._lock:
            return {symbol: dict(row) for symbol, row in self._session_marks.items()}

    def _on_size(self, req_id: int, tick_type: int, size: float) -> None:
        if size < 0:
            return
        field = ""
        if tick_type in (TICK_VOLUME, TICK_DELAYED_VOLUME):
            field = "volume"
        elif tick_type in (TICK_BID_SIZE, TICK_DELAYED_BID_SIZE):
            field = "bid_size"
        elif tick_type in (TICK_ASK_SIZE, TICK_DELAYED_ASK_SIZE):
            field = "ask_size"
        if not field or size <= 0:
            return
        with self._lock:
            symbol = self._req_symbols.get(req_id) or self._overnight_req.get(req_id) or ""
            if not symbol:
                return
            bucket = self._overnight_quotes if req_id in self._overnight_req else self._quotes
            prev = bucket.get(symbol)
            base = prev or Quote(symbol, 0, 0.0)
            bucket[symbol] = replace(base, **{field: float(size), "ts": datetime.now(timezone.utc)})

    def overnight_quotes(self) -> list[Quote]:
        with self._lock:
            return list(self._overnight_quotes.values())

    def _note_listing(self, contract: Any) -> None:
        symbol = str(getattr(contract, "symbol", "") or "")
        if not symbol:
            return
        primary = str(getattr(contract, "primaryExchange", "") or "").strip()
        exchange = str(getattr(contract, "exchange", "") or "").strip()
        chosen = primary or (exchange if exchange not in {"", "SMART", "OVERNIGHT"} else "")
        if chosen:
            self._primary_ex[symbol] = chosen

    def _set_implied_vol(self, req_id: int, price: float) -> None:
        """tick 24。0 或非法清掉，避免盘前留下一个过期的非零 IV 还显示成区间。"""
        iv = normalize_iv(price)
        with self._lock:
            symbol = self._req_symbols.get(req_id)
            if not symbol:
                return
            prev = self._quotes.get(symbol)
            now = datetime.now(timezone.utc)
            if prev is None:
                if iv is None:
                    return
                self._quotes[symbol] = Quote(symbol, 0, 0.0, implied_vol=iv, ts=now)
                return
            self._quotes[symbol] = replace(prev, implied_vol=iv, ts=now)

    def _revalue_positions_locked(self) -> None:
        for key, pos in list(self._positions.items()):
            if pos.sec_type == "OPT" and pos.price_source == "portfolio" and pos.market_price > 0:
                continue
            quote = self._quotes.get(pos.symbol)
            if quote and quote.con_id and pos.con_id and quote.con_id != pos.con_id:
                continue
            if pos.sec_type == "OPT":
                continue
            px, src, delayed = effective_quote_price(quote)
            if px <= 0:
                continue
            self._positions[key] = self._copy_pos(
                pos,
                market_price=px,
                market_value=px * pos.qty * (pos.multiplier or 1.0),
                # IB averageCost 已含乘数（期权是每张成本），成本 = avg_cost × 数量，不能再乘乘数。
                unrealized_pnl=px * pos.qty * (pos.multiplier or 1.0) - pos.avg_cost * pos.qty
                if px and pos.avg_cost
                else pos.unrealized_pnl,
                delayed=delayed,
                price_source=src,
            )

    def _copy_pos(self, pos: Position, **fields: Any) -> Position:
        data = {
            "symbol": pos.symbol,
            "con_id": pos.con_id,
            "qty": pos.qty,
            "avg_cost": pos.avg_cost,
            "market_price": pos.market_price,
            "market_value": pos.market_value,
            "unrealized_pnl": pos.unrealized_pnl,
            "account": pos.account,
            "sec_type": pos.sec_type,
            "currency": pos.currency,
            "delayed": pos.delayed,
            "price_source": pos.price_source,
            "expiry": pos.expiry,
            "strike": pos.strike,
            "right": pos.right,
            "multiplier": pos.multiplier,
            "local_symbol": pos.local_symbol,
            "weight_pct": pos.weight_pct,
            "unrealized_pnl_pct": pos.unrealized_pnl_pct,
            "delta": pos.delta,
            "gamma": pos.gamma,
            "theta": pos.theta,
            "vega": pos.vega,
            "updated_at": pos.updated_at,
            "daily_pnl": pos.daily_pnl,
            "daily_pnl_pct": pos.daily_pnl_pct,
            "pnl_single_value": pos.pnl_single_value,
            "pnl_single_at": pos.pnl_single_at,
            "realized_day": pos.realized_day,
            "day_open_qty": pos.day_open_qty,
        }
        data.update(fields)
        return Position(**data)

    def _on_update_portfolio(
        self,
        contract: Any,
        qty: float,
        market_price: float,
        market_value: float,
        avg_cost: float,
        unrealized_pnl: float,
        account: str,
    ) -> None:
        symbol = getattr(contract, "symbol", "") or ""
        con_id = int(getattr(contract, "conId", 0) or 0)
        extra = _contract_option_fields(contract)
        self._note_listing(contract)
        key = f"{symbol}:{con_id}"
        now = datetime.now(timezone.utc).isoformat()
        removed = False
        with self._lock:
            prev = self._positions.get(key)
            if qty == 0:
                self._positions.pop(key, None)
                removed = True
            else:
                delayed = bool(prev.delayed) if prev else self._mkt_data_type in (3, 4)
                self._positions[key] = Position(
                    symbol=symbol,
                    con_id=con_id,
                    qty=qty,
                    avg_cost=avg_cost,
                    market_price=market_price,
                    market_value=market_value,
                    unrealized_pnl=unrealized_pnl,
                    account=mask_account(account),
                    sec_type=extra["sec_type"],
                    currency=getattr(contract, "currency", "USD") or "USD",
                    delayed=delayed,
                    price_source="portfolio",
                    expiry=extra["expiry"],
                    strike=extra["strike"],
                    right=extra["right"],
                    multiplier=extra["multiplier"],
                    local_symbol=extra["local_symbol"],
                    delta=prev.delta if prev else None,
                    gamma=prev.gamma if prev else None,
                    theta=prev.theta if prev else None,
                    vega=prev.vega if prev else None,
                    updated_at=now,
                    daily_pnl=prev.daily_pnl if prev else None,
                    daily_pnl_pct=prev.daily_pnl_pct if prev else None,
                    pnl_single_value=prev.pnl_single_value if prev else None,
                    pnl_single_at=prev.pnl_single_at if prev else "",
                    realized_day=prev.realized_day if prev else None,
                    day_open_qty=self._day_open_qty_locked(con_id, qty),
                )
        if removed:
            self._sync_pnl_single()
            return
        if extra["sec_type"] == "OPT":
            self._maybe_subscribe_greeks(con_id, contract)
        self._sync_pnl_single()

    def _maybe_subscribe_greeks(self, con_id: int, contract: Any) -> None:
        if con_id in self._greeks_req.values():
            return
        cap = int(getattr(self.cfg, "greeks_max_subs", 12) or 12)
        if len(self._greeks_req) >= cap:
            return
        if not self.is_connected():
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return

        req_id = self._next_req()
        try:
            c = Contract()
            c.symbol = getattr(contract, "symbol", "") or ""
            c.conId = con_id
            c.secType = "OPT"
            c.exchange = getattr(contract, "exchange", "") or "SMART"
            c.currency = getattr(contract, "currency", "USD") or "USD"
            c.lastTradeDateOrContractMonth = getattr(contract, "lastTradeDateOrContractMonth", "") or ""
            c.strike = float(getattr(contract, "strike", 0) or 0)
            c.right = getattr(contract, "right", "") or ""
            c.multiplier = str(getattr(contract, "multiplier", "") or "")
        except Exception:
            c = contract
        if self._send("reqMktData", req_id, c, "", False, False, []):
            self._greeks_req[req_id] = con_id

    def _on_option_greeks(self, req_id: int, delta: Any, gamma: Any, theta: Any, vega: Any) -> None:
        con_id = self._greeks_req.get(req_id)
        if not con_id:
            return
        with self._lock:
            for key, pos in list(self._positions.items()):
                if pos.con_id != con_id:
                    continue
                self._positions[key] = self._copy_pos(
                    pos,
                    delta=_finite(delta),
                    gamma=_finite(gamma),
                    theta=_finite(theta),
                    vega=_finite(vega),
                )
                break

    def _on_position(self, account: str, contract: Any, qty: float, avg_cost: float) -> None:
        symbol = getattr(contract, "symbol", "") or ""
        con_id = int(getattr(contract, "conId", 0) or 0)
        extra = _contract_option_fields(contract)
        self._note_listing(contract)
        currency = getattr(contract, "currency", "USD") or "USD"
        now = datetime.now(timezone.utc).isoformat()
        key = f"{symbol}:{con_id}"
        with self._lock:
            prev = self._positions.get(key)
            if qty == 0:
                self._positions.pop(key, None)
            else:
                quote = self._quotes.get(symbol) if extra["sec_type"] != "OPT" else None
                px, src, delayed = effective_quote_price(quote)
                if prev and prev.price_source == "portfolio" and prev.market_price > 0:
                    px, src, delayed = prev.market_price, prev.price_source, prev.delayed
                market_price = px if px else (prev.market_price if prev else 0.0)
                market_value = (px * qty * extra["multiplier"]) if px else (prev.market_value if prev else 0.0)
                unrealized = (
                    # avg_cost 已含乘数：盈亏 = 市值 − avg_cost × 数量。
                    px * qty * extra["multiplier"] - avg_cost * qty
                    if px and avg_cost
                    else (prev.unrealized_pnl if prev else 0.0)
                )
                self._positions[key] = Position(
                    symbol=symbol,
                    con_id=con_id,
                    qty=qty,
                    avg_cost=avg_cost,
                    market_price=market_price,
                    market_value=market_value,
                    unrealized_pnl=unrealized,
                    account=mask_account(account),
                    sec_type=extra["sec_type"],
                    currency=currency,
                    delayed=delayed,
                    price_source=src,
                    expiry=extra["expiry"] or (prev.expiry if prev else ""),
                    strike=extra["strike"] or (prev.strike if prev else 0.0),
                    right=extra["right"] or (prev.right if prev else ""),
                    multiplier=extra["multiplier"],
                    local_symbol=extra["local_symbol"] or (prev.local_symbol if prev else ""),
                    delta=prev.delta if prev else None,
                    gamma=prev.gamma if prev else None,
                    theta=prev.theta if prev else None,
                    vega=prev.vega if prev else None,
                    updated_at=now,
                    daily_pnl=prev.daily_pnl if prev else None,
                    daily_pnl_pct=prev.daily_pnl_pct if prev else None,
                    pnl_single_value=prev.pnl_single_value if prev else None,
                    pnl_single_at=prev.pnl_single_at if prev else "",
                    realized_day=prev.realized_day if prev else None,
                    day_open_qty=self._day_open_qty_locked(con_id, qty),
                )
        self._sync_pnl_single()

    def last_foreign_order_at(self) -> str:
        """最近一次收到非本引擎 client 的订单或成交回调。空字符串表示还没有。"""
        return self._last_foreign_order_at

    def _note_foreign_client(self, client_id: int) -> None:
        if int(client_id) == int(self.cfg.ib_client_id):
            return
        self._last_foreign_order_at = datetime.now(timezone.utc).isoformat()

    def set_order_observer(self, fn: Any) -> None:
        with self._lock:
            self._order_observer = fn

    def _remember_order_with_prev(
        self, incoming: ObservedOrder, *, from_status: bool, in_snapshot: bool
    ) -> tuple[ObservedOrder | None, ObservedOrder]:
        """按 permId 放入并返回 (合并前快照, 合并后快照)。permId 为 0 时先用 clientId+orderId，稍后合并。"""
        perm_id = int(incoming.perm_id or 0)
        client_id = int(incoming.client_id or 0)
        order_id = int(incoming.ib_order_id or 0)
        tmp_key = order_storage_key(0, client_id, order_id)
        key = order_storage_key(perm_id, client_id, order_id)
        prev = self._orders.get(key)
        if perm_id > 0:
            staged = self._orders.pop(tmp_key, None)
            if client_id:
                staged = staged or self._orders.pop(order_storage_key(0, 0, order_id), None)
            if staged is not None and prev is not None:
                prev = _merge_order(staged, prev, from_status=True)
            elif prev is None:
                prev = staged
        elif prev is None:
            prev = self._orders.get(tmp_key)
        merged = _merge_order(prev, incoming, from_status=from_status)
        store_key = order_storage_key(int(merged.perm_id or 0), int(merged.client_id or 0), int(merged.ib_order_id or 0))
        if store_key != tmp_key:
            self._orders.pop(tmp_key, None)
        self._orders[store_key] = merged
        if in_snapshot and self._orders_snapshot is not None:
            self._orders_snapshot.add(store_key)
            self._orders_snapshot.discard(tmp_key)
        return prev, merged

    def _remember_order(self, incoming: ObservedOrder, *, from_status: bool, in_snapshot: bool) -> ObservedOrder:
        """按 permId 放入。permId 还是 0 时用 clientId+orderId，稍后合并。"""
        _prev, merged = self._remember_order_with_prev(incoming, from_status=from_status, in_snapshot=in_snapshot)
        return merged

    def _attach_order_reject(self, order_id: int, reason: str) -> None:
        oid = int(order_id or 0)
        if oid <= 0 or not reason:
            return
        updated: tuple[ObservedOrder, ObservedOrder] | None = None
        obs = None
        with self._lock:
            for key, rec in list(self._orders.items()):
                if int(rec.ib_order_id or 0) == oid:
                    merged = replace(rec, reject_reason=reason)
                    self._orders[key] = merged
                    updated = (rec, merged)
                    obs = self._order_observer
                    break
        if updated is not None and callable(obs):
            try:
                obs("delta", updated[0], updated[1], False)
            except Exception:
                log.exception("order observer reject 失败")

    def _build_observed_order(self, order_id: int, contract: Any, order: Any, order_state: Any, *, completed: bool = False) -> ObservedOrder:
        from ibkr_engine.trading.conditions import extract_ib_conditions, summarize_ib_conditions

        symbol = getattr(contract, "symbol", "") or ""
        con_id = int(getattr(contract, "conId", 0) or 0)
        extra = _contract_option_fields(contract)
        side = getattr(order, "action", "") or ""
        qty = ib_size(getattr(order, "totalQuantity", 0))
        filled = ib_size(getattr(order, "filledQuantity", 0)) if completed else 0.0
        if completed and filled > qty and filled > 0:
            qty = filled
        remaining = max(0.0, qty - filled) if completed else qty
        limit = _ib_number(getattr(order, "lmtPrice", None))
        if limit == 0:
            limit = None
        aux_px = _ib_number(getattr(order, "auxPrice", None))
        if aux_px is not None and aux_px <= 0:
            aux_px = None
        ref = getattr(order, "orderRef", "") or ""
        comp_status = str(getattr(order_state, "completedStatus", "") or "").strip()
        comp_time = str(getattr(order_state, "completedTime", "") or "").strip()
        status = str(getattr(order_state, "status", "") or "").strip() or comp_status
        if completed and not status:
            status = "Filled" if filled > 0 else "Completed"
        reject_reason = str(getattr(order_state, "rejectReason", "") or "").strip()
        if not reject_reason and status.lower() == "inactive":
            reject_reason = str(getattr(order_state, "warningText", "") or comp_status or "").strip()
        return ObservedOrder(
            ib_order_id=int(order_id or 0),
            symbol=symbol,
            side=side,
            qty=qty,
            filled=filled,
            remaining=remaining,
            limit_price=limit,
            status=status,
            order_ref=ref,
            con_id=con_id,
            account=mask_account(getattr(order, "account", "")),
            perm_id=int(getattr(order, "permId", 0) or 0),
            client_id=int(getattr(order, "clientId", 0) or 0),
            sec_type=str(extra["sec_type"] or "STK"),
            expiry=str(extra["expiry"] or ""),
            strike=float(extra["strike"] or 0.0),
            right=str(extra["right"] or "")[:1],
            multiplier=float(extra["multiplier"] or (100.0 if extra["sec_type"] == "OPT" else 1.0)),
            local_symbol=str(extra["local_symbol"] or ""),
            order_type=str(getattr(order, "orderType", "") or ""),
            aux_price=aux_px,
            tif=str(getattr(order, "tif", "") or ""),
            oca_group=str(getattr(order, "ocaGroup", "") or ""),
            parent_id=int(getattr(order, "parentId", 0) or 0),
            outside_rth=bool(getattr(order, "outsideRth", False)),
            conditions_summary=summarize_ib_conditions(order),
            conditions_raw=extract_ib_conditions(order),
            completed_time=comp_time,
            completed_status=comp_status,
            reject_reason=reject_reason,
        )

    def _on_open_order(self, order_id: int, contract: Any, order: Any, order_state: Any) -> None:
        if bool(getattr(order, "whatIf", False)):
            self._store_what_if(int(order_id), order_state)
            return
        incoming = self._build_observed_order(order_id, contract, order, order_state, completed=False)
        with self._lock:
            in_snapshot = self._orders_snapshot is not None
            prev, merged = self._remember_order_with_prev(incoming, from_status=False, in_snapshot=in_snapshot)
            self._note_foreign_client(int(merged.client_id or 0))
            obs = self._order_observer
        if callable(obs):
            try:
                obs("delta", prev, merged, False)
            except Exception:
                log.exception("order observer openOrder 失败")
        log.info(
            "openOrder permId=%s clientId=%s symbol=%s status=%s",
            int(merged.perm_id or 0),
            int(merged.client_id or 0),
            merged.symbol,
            merged.status,
        )
        warn = str(getattr(order_state, "warningText", "") or "").strip()
        if warn and int(order_id or 0) > 0:
            self.note_order_message(int(order_id), warn)

    def _on_completed_order(self, contract: Any, order: Any, order_state: Any) -> None:
        oid = int(getattr(order, "orderId", 0) or 0)
        rec = self._build_observed_order(oid, contract, order, order_state, completed=True)
        key = order_storage_key(int(rec.perm_id or 0), int(rec.client_id or 0), int(rec.ib_order_id or 0))
        with self._lock:
            if self._completed_orders_snapshot is None:
                self._completed_orders_snapshot = {}
            self._completed_orders_snapshot[key] = rec
            self._completed_orders[key] = rec
            self._note_foreign_client(int(rec.client_id or 0))
            obs = self._order_observer
        if callable(obs):
            try:
                obs("completed", None, rec, False)
            except Exception:
                log.exception("order observer completedOrder 失败")

    def _on_completed_orders_end(self) -> None:
        with self._lock:
            if self._completed_orders_snapshot is None:
                return
            self._completed_orders = dict(self._completed_orders_snapshot)
            self._completed_orders_snapshot = None

    def _on_open_order_end(self) -> None:
        vanished: list[ObservedOrder] = []
        with self._lock:
            if self._orders_snapshot is None:
                return
            keep = self._orders_snapshot
            vanished = [rec for key, rec in self._orders.items() if key not in keep]
            self._orders = {key: rec for key, rec in self._orders.items() if key in keep}
            self._orders_snapshot = None
            obs = self._order_observer
        if callable(obs) and vanished:
            try:
                obs("vanished", vanished, None, False)
            except Exception:
                log.exception("order observer openOrderEnd 失败")

    def _on_order_status(
        self,
        order_id: int,
        status: str,
        filled: float,
        remaining: float,
        perm_id: int = 0,
        client_id: int = 0,
        avg_fill_price: float | None = None,
        last_fill_price: float | None = None,
        why_held: str = "",
        parent_id: int = 0,
    ) -> None:
        incoming = ObservedOrder(
            ib_order_id=int(order_id or 0),
            symbol="",
            side="",
            qty=float(filled or 0) + float(remaining or 0),
            filled=float(filled or 0),
            remaining=float(remaining or 0),
            limit_price=None,
            status=status or "",
            perm_id=int(perm_id or 0),
            client_id=int(client_id or 0),
            avg_fill_price=avg_fill_price if (avg_fill_price is not None and avg_fill_price > 0) else None,
            last_fill_price=last_fill_price if (last_fill_price is not None and last_fill_price > 0) else None,
            why_held=str(why_held or "").strip(),
            parent_id=int(parent_id or 0),
        )
        with self._lock:
            # 快照进行中时，只有 openOrder 才算「这次快照里有这张单」。
            # 未经请求的 orderStatus 在快照之外立刻留下，面板下一次推送就能看到。
            prev, merged = self._remember_order_with_prev(incoming, from_status=True, in_snapshot=False)
            self._note_foreign_client(int(merged.client_id or 0))
            obs = self._order_observer
        if callable(obs):
            try:
                obs("delta", prev, merged, True)
            except Exception:
                log.exception("order observer orderStatus 失败")
        log.info(
            "orderStatus permId=%s clientId=%s symbol=%s status=%s",
            int(merged.perm_id or 0),
            int(merged.client_id or 0),
            merged.symbol,
            merged.status,
        )

    def _on_exec(self, contract: Any, execution: Any, from_request: bool = False) -> None:
        exec_id = str(getattr(execution, "execId", "") or "")
        if not exec_id:
            return
        symbol = getattr(contract, "symbol", "") or getattr(execution, "symbol", "") or ""
        perm_id = int(getattr(execution, "permId", 0) or 0)
        client_id = int(getattr(execution, "clientId", 0) or 0)
        raw_mult = getattr(contract, "multiplier", None)
        try:
            multiplier = float(raw_mult)
        except (TypeError, ValueError):
            multiplier = 1.0
        if multiplier <= 0:
            multiplier = 1.0
        rec = ObservedExecution(
            exec_id=exec_id,
            ib_order_id=int(getattr(execution, "orderId", 0) or 0),
            symbol=symbol,
            side=str(getattr(execution, "side", "") or ""),
            qty=ib_size(getattr(execution, "shares", 0)),
            price=float(getattr(execution, "price", 0) or 0),
            time=_parse_ib_time(str(getattr(execution, "time", "") or "")),
            con_id=int(getattr(contract, "conId", 0) or 0),
            perm_id=perm_id,
            client_id=client_id,
            exchange=str(getattr(execution, "exchange", "") or ""),
            account=mask_account(str(getattr(execution, "acctNumber", "") or "")),
            currency=str(getattr(contract, "currency", "") or ""),
            multiplier=multiplier,
            sec_type=str(getattr(contract, "secType", "") or ""),
            order_ref=str(getattr(execution, "orderRef", "") or ""),
            client_known=True,
        )
        with self._lock:
            pending = self._pending_commission.pop(exec_id, None)
            if pending:
                rec = replace(
                    rec,
                    commission=pending.get("commission"),
                    realized_pnl=pending.get("realized_pnl"),
                    currency=str(pending.get("currency") or rec.currency),
                )
            self._execs[exec_id] = rec
            prev_origin = self._exec_origin.get(exec_id)
            if prev_origin != "live":
                self._exec_origin[exec_id] = "request" if from_request else "live"
            self._note_exec_watermark(rec.time)
            self._note_foreign_client(client_id)

    def _note_exec_watermark(self, when: datetime | None) -> None:
        """只往前走。调用方已经拿着 self._lock。"""
        if not isinstance(when, datetime):
            return
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        when = when.astimezone(timezone.utc)
        prev = self._exec_watermark
        if prev is None or when > prev:
            self._exec_watermark = when

    def execution_from_request(self, exec_id: str) -> bool:
        with self._lock:
            return self._exec_origin.get(str(exec_id)) == "request"

    def _on_commission(self, report: Any) -> None:
        exec_id = str(getattr(report, "execId", "") or "")
        if not exec_id:
            return
        commission = _ib_number(getattr(report, "commission", None))
        if commission is None:
            commission = _ib_number(getattr(report, "commissionAndFees", None))
        realized = _ib_number(getattr(report, "realizedPNL", None))
        currency = str(getattr(report, "currency", "") or "")
        with self._lock:
            existing = self._execs.get(exec_id)
            if existing is None:
                self._pending_commission[exec_id] = {
                    "commission": commission,
                    "realized_pnl": realized,
                    "currency": currency,
                }
                return
            self._execs[exec_id] = replace(
                existing,
                commission=existing.commission if commission is None else commission,
                realized_pnl=existing.realized_pnl if realized is None else realized,
                currency=currency or existing.currency,
            )

    def connect(self) -> ReadOnlyStatus:
        install_ibapi_guard()
        self._clear_subscription_maps()
        self.detail.reset_requests()
        self._account_ready = False
        self._socket_dead = False
        session = self._make_session()
        self._session = session
        self._capability_requested = apply_readonly_capability(
            getattr(session, "_inner", session)
        )
        session.connect(self.cfg.ib_host, self.cfg.ib_port, self.cfg.ib_client_id)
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
                    + self.detail.open_stream_ids()
                ):
                    self._send("cancelMktData", req_id)
                for req_id in self.detail.open_hist_ids():
                    self._send("cancelHistoricalData", req_id)
            except Exception:
                log.exception("取消 IB 订阅时出错")
        self._connected = False
        if session is not None:
            try:
                session.disconnect()
            except Exception:
                log.exception("断开 IB 连接时出错")
        self._clear_subscription_maps()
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

    def completed_orders(self) -> list[ObservedOrder]:
        with self._lock:
            return list(self._completed_orders.values())

    def executions(self) -> list[ObservedExecution]:
        with self._lock:
            return list(self._execs.values())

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
        return (t - self._last_heartbeat) <= 2.0 * interval

    # ---- 单腿期权链骨架、合约、市场规则与受控 32 路行情池 ----
    def _on_opt_param(
        self,
        req_id: int,
        exchange: str,
        underlying_con_id: int,
        trading_class: str,
        multiplier: str,
        expirations: list[str],
        strikes: list[float],
    ) -> None:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is None:
                return
            box["rows"].append(
                {
                    "exchange": exchange.upper(),
                    "underlying_con_id": underlying_con_id,
                    "trading_class": trading_class,
                    "multiplier": multiplier,
                    "expirations": [str(x) for x in expirations],
                    "strikes": [float(x) for x in strikes],
                }
            )

    def _on_opt_param_end(self, req_id: int) -> None:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is not None:
                box["event"].set()

    def _opt_param_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._opt_params_pending.get(req_id)
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error"] = str(message or f"error {code}")
            box["event"].set()
            return True

    def option_chain_params(self, symbol: str, underlying_con_id: int = 0, timeout: float = 6.0) -> dict:
        sym = ib_symbol(symbol)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_params_cache.get(sym)
            if cached and now - cached[0] < 600.0:
                return dict(cached[1])
        if not self.is_connected() or self._session is None:
            return {"symbol": sym, "expirations": [], "strikes": [], "error": "disconnected"}
        con_id = int(underlying_con_id or 0)
        if not con_id:
            looked = self.contract_choices(sym, timeout=min(timeout, 5.0))
            rows = [r for r in (looked.get("rows") or []) if int(r.get("con_id") or 0) > 0]
            if rows:
                con_id = int(rows[0]["con_id"])
        if not con_id:
            return {"symbol": sym, "expirations": [], "strikes": [], "error": f"查不到 {sym} 正股合约"}
        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._opt_params_pending[req] = box
        if not self._send("reqSecDefOptParams", req, sym, "", "STK", con_id):
            with self._lock:
                self._opt_params_pending.pop(req, None)
            return {"symbol": sym, "expirations": [], "strikes": [], "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._opt_params_pending.pop(req, box)
        raw_rows = list(done.get("rows") or [])
        std_rows = [r for r in raw_rows if str(r.get("multiplier") or "100") == "100"]
        candidates = std_rows or raw_rows
        smart_rows = [r for r in candidates if r.get("exchange") == "SMART"]
        base_rows = smart_rows or candidates
        exact_rows = [r for r in base_rows if r.get("trading_class") == sym]
        picked = exact_rows or base_rows
        if not picked:
            return {
                "symbol": sym,
                "underlying_con_id": con_id,
                "expirations": [],
                "strikes": [],
                "error": str(done.get("error") or "empty"),
            }
        exps: set[str] = set()
        strikes: set[float] = set()
        trading_class = sym
        for item in picked:
            if item.get("trading_class") == sym:
                trading_class = sym
            elif trading_class == sym and item.get("trading_class"):
                trading_class = str(item["trading_class"])
            exps.update(item.get("expirations") or [])
            strikes.update(item.get("strikes") or [])
        result = {
            "symbol": sym,
            "underlying_con_id": con_id,
            "trading_class": trading_class,
            "multiplier": 100,
            "expirations": sorted(exps),
            "strikes": sorted(strikes),
            "error": "",
        }
        with self._lock:
            self._opt_params_cache[sym] = (time.monotonic(), dict(result))
        return result

    def resolve_option_contract(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        exchange: str = "SMART",
        timeout: float = 6.0,
        con_id: int = 0,
    ) -> dict:
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        r = str(right or "").strip().upper()[:1]
        st = round(float(strike), 4)
        want_cid = int(con_id or 0)
        key = (sym, exp, st, r, want_cid)
        now = time.monotonic()
        with self._lock:
            cached = self._opt_contract_cache.get(key)
            if cached and now - cached[0] < 3600.0:
                return {"ok": True, "contract": dict(cached[1]), "error": ""}
        if not self.is_connected() or self._session is None:
            return {"ok": False, "error": "disconnected"}
        from ibapi.contract import Contract

        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._chat_contracts[req] = box
        contract = Contract()
        contract.symbol = sym
        contract.secType = "OPT"
        contract.lastTradeDateOrContractMonth = exp
        contract.strike = float(strike)
        contract.right = r
        contract.exchange = exchange or "SMART"
        contract.currency = "USD"
        if want_cid > 0:
            contract.conId = want_cid
        else:
            contract.multiplier = "100"
        if not self._send("reqContractDetails", req, contract):
            with self._lock:
                self._chat_contracts.pop(req, None)
            return {"ok": False, "error": "disconnected"}
        box["event"].wait(timeout)
        with self._lock:
            done = self._chat_contracts.pop(req, box)
        rows = [item for item in (done.get("rows") or []) if int(item.get("con_id") or 0) > 0]
        if not rows:
            return {"ok": False, "error": f"查不到 {sym} {exp} {strike:g}{r} 期权合约"}
        picked = None
        if want_cid > 0:
            by_cid = [row for row in rows if int(row.get("con_id") or 0) == want_cid]
            if not by_cid:
                return {
                    "ok": False,
                    "error": f"指定的期权合约 conId={want_cid} 与 {sym} {exp} {strike:g}{r} 不匹配",
                }
            picked = by_cid[0]
        else:
            distinct_cids = {int(row["con_id"]) for row in rows}
            if len(distinct_cids) == 1:
                picked = rows[0]
            else:
                exact = [
                    row
                    for row in rows
                    if int(row.get("multiplier") or 100) == 100
                    and (not row.get("trading_class") or row.get("trading_class") == sym)
                ]
                if len({int(row["con_id"]) for row in exact}) == 1 and exact:
                    picked = exact[0]
                else:
                    seen_cids: set[int] = set()
                    choices: list[dict[str, Any]] = []
                    for row in rows:
                        cid = int(row.get("con_id") or 0)
                        if cid <= 0 or cid in seen_cids:
                            continue
                        seen_cids.add(cid)
                        choices.append(
                            {
                                "con_id": cid,
                                "symbol": sym,
                                "sec_type": "OPT",
                                "expiry": str(row.get("expiry") or exp),
                                "strike": float(row.get("strike") or strike),
                                "right": str(row.get("right") or r),
                                "multiplier": int(row.get("multiplier") or 100),
                                "trading_class": str(row.get("trading_class") or ""),
                                "local_symbol": str(row.get("local_symbol") or ""),
                                "min_tick": float(row.get("min_tick") or 0.01),
                            }
                        )
                    return {
                        "ok": False,
                        "ambiguous": True,
                        "choices": choices,
                        "error": f"存在多个 {sym} {exp} {strike:g}{r} 期权合约（含调整合约），请指定具体合约 conId",
                    }
        picked.setdefault("penny_pilot", float(picked.get("min_tick") or 0.01) <= 0.01 + 1e-9)
        with self._lock:
            self._opt_contract_cache[key] = (time.monotonic(), dict(picked))
        return {"ok": True, "contract": dict(picked), "error": ""}

    def _on_market_rule(self, rule_id: int, increments: list[Any]) -> None:
        parsed: list[tuple[float, float]] = []
        for item in increments:
            low = float(getattr(item, "lowEdge", 0) or 0)
            inc = float(getattr(item, "increment", 0) or 0)
            if inc > 0:
                parsed.append((low, inc))
        parsed.sort(key=lambda pair: pair[0])
        with self._lock:
            if parsed:
                self._market_rules_cache[rule_id] = parsed
            box = self._market_rules_pending.get(rule_id)
            if box is not None:
                box["rows"] = parsed
                box["event"].set()

    def market_rule_increments(self, rule_id: int, timeout: float = 3.0) -> list[tuple[float, float]]:
        rid = int(rule_id or 0)
        if rid <= 0:
            return []
        with self._lock:
            cached = self._market_rules_cache.get(rid)
            if cached is not None:
                return list(cached)
        if not self.is_connected() or self._session is None:
            return []
        box: dict[str, Any] = {"rows": [], "event": threading.Event()}
        with self._lock:
            self._market_rules_pending[rid] = box
        if not self._send("reqMarketRule", rid):
            with self._lock:
                self._market_rules_pending.pop(rid, None)
            return []
        box["event"].wait(timeout)
        with self._lock:
            done = self._market_rules_pending.pop(rid, box)
        return list(done.get("rows") or [])

    def _cancel_opt_reqs(self, req_ids: list[int], *, now: float | None = None) -> None:
        if not req_ids:
            return
        t = time.monotonic() if now is None else float(now)
        retry: list[int] = []
        for req_id in req_ids:
            rid = int(req_id)
            sent = False
            try:
                sent = bool(self._send("cancelMktData", rid, now=t, skippable=True))
            except Exception:
                sent = False
            if not sent and self.is_connected() and self._session is not None:
                retry.append(rid)
        if retry:
            with self._lock:
                self._opt_pending_cancels.update(retry)

    def _flush_opt_pending_cancels(self, now: float | None = None) -> None:
        if not self.is_connected() or self._session is None:
            return
        with self._lock:
            pending = list(self._opt_pending_cancels)
            self._opt_pending_cancels.clear()
        if pending:
            self._cancel_opt_reqs(pending, now=now)

    def release_option_chain_pool(self, owner: str = "") -> int:
        want_owner = str(owner or "").strip()
        with self._lock:
            if want_owner and self._opt_pool_owner and want_owner != self._opt_pool_owner:
                return 0
            req_ids = list(self._opt_pool_by_req.keys())
            self._opt_pool_by_req.clear()
            self._opt_pool_by_leg.clear()
            self._opt_pool_quotes.clear()
            self._opt_pool_key = None
            self._opt_pool_owner = ""
            self._opt_pool_touched = 0.0
        self._cancel_opt_reqs(req_ids)
        return len(req_ids)

    def _release_opt_market_line(self, req_id: int) -> bool:
        with self._lock:
            rid = int(req_id)
            leg = self._opt_pool_by_req.pop(rid, None)
            if leg is not None:
                self._opt_pool_by_leg.pop(leg, None)
                self._opt_pool_quotes.pop(leg, None)
                return True
            sleg = self._opt_single_by_req.pop(rid, None)
            if sleg is not None:
                self._opt_single_by_leg.pop(sleg, None)
                self._opt_single_quotes.pop(sleg, None)
                self._opt_single_touched.pop(sleg, None)
                return True
            return False

    def _opt_pool_error(self, req_id: int, code: int, message: str) -> bool:
        rid = int(req_id)
        num = int(code)
        with self._lock:
            slot = None
            leg = self._opt_pool_by_req.get(rid)
            if leg is not None:
                slot = self._opt_pool_quotes.setdefault(leg, {})
            else:
                sleg = self._opt_single_by_req.get(rid)
                if sleg is not None:
                    slot = self._opt_single_quotes.setdefault(sleg, {})
            if slot is None:
                return False
            if num in {354, 10167, 10186}:
                slot["delayed"] = True
                slot["md_type"] = 3
                return True
            if num in {200, 300, 10089, 10090, 10168, 10197}:
                slot["error"] = str(message or f"error {num}")
                return True
            return False

    def _gc_option_chain_pool(self, now: float) -> None:
        self._flush_opt_pending_cancels(now)
        with self._lock:
            active = bool(self._opt_pool_by_req)
            idle = now - self._opt_pool_touched if self._opt_pool_touched else 0.0
            single_expired = [
                sleg for sleg, touched in self._opt_single_touched.items() if now - touched > 60.0
            ]
            single_reqs: list[int] = []
            for sleg in single_expired:
                rid = self._opt_single_by_leg.pop(sleg, None)
                if rid is not None:
                    self._opt_single_by_req.pop(rid, None)
                    single_reqs.append(rid)
                self._opt_single_quotes.pop(sleg, None)
                self._opt_single_touched.pop(sleg, None)
        if active and idle > 60.0:
            self.release_option_chain_pool()
        self._cancel_opt_reqs(single_reqs, now=now)

    def _opt_slot_for_req_locked(self, req_id: int) -> tuple[dict[str, Any] | None, str]:
        leg = self._opt_pool_by_req.get(req_id)
        if leg is not None:
            return self._opt_pool_quotes.setdefault(leg, {}), str(leg[1])
        sleg = self._opt_single_by_req.get(req_id)
        if sleg is not None:
            return self._opt_single_quotes.setdefault(sleg, {}), str(sleg[3])
        return None, ""

    def _on_opt_pool_tick(self, req_id: int, tick_type: int, price: float) -> bool:
        with self._lock:
            slot, _right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            if tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0:
                slot["bid"] = price
            elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
                slot["ask"] = price
            elif tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                slot["last"] = price
            if tick_type in (TICK_DELAYED_BID, TICK_DELAYED_ASK, TICK_DELAYED_LAST):
                slot["delayed"] = True
                if int(slot.get("md_type") or 0) < 3:
                    slot["md_type"] = 3
            elif "md_type" not in slot:
                slot["md_type"] = int(self._mkt_data_type or 1)
            if price > 0:
                slot["updated_at"] = datetime.now(timezone.utc).isoformat()
            return True

    def _on_opt_pool_size(self, req_id: int, tick_type: int, size: float) -> bool:
        with self._lock:
            slot, right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            if size < 0:
                return True
            if tick_type in (TICK_VOLUME, TICK_DELAYED_VOLUME) or (right == "C" and tick_type == 29) or (right == "P" and tick_type == 30):
                slot["volume"] = int(round(size))
            elif (right == "C" and tick_type == 27) or (right == "P" and tick_type == 28):
                slot["oi"] = int(round(size))
            return True

    def _on_opt_pool_greeks(
        self,
        req_id: int,
        tick_type: int,
        iv: Any,
        delta: Any,
        gamma: Any,
        theta: Any,
        vega: Any,
    ) -> bool:
        with self._lock:
            slot, _right = self._opt_slot_for_req_locked(req_id)
            if slot is None:
                return False
            # 优先使用 tick 13（Model Option Computation），其他仅在无模型值时补位。
            if tick_type == 13 or "delta" not in slot:
                if _finite(iv) is not None:
                    slot["iv"] = _finite(iv)
                if _finite(delta) is not None:
                    slot["delta"] = _finite(delta)
                if _finite(gamma) is not None:
                    slot["gamma"] = _finite(gamma)
                if _finite(theta) is not None:
                    slot["theta"] = _finite(theta)
                if _finite(vega) is not None:
                    slot["vega"] = _finite(vega)
                slot["updated_at"] = datetime.now(timezone.utc).isoformat()
            return True

    def option_chain_quotes(
        self,
        symbol: str,
        expiry: str,
        strikes: list[float],
        timeout: float = 2.5,
        owner: str = "",
        takeover: bool = True,
    ) -> dict:
        if not self.is_connected() or self._session is None:
            return {"rows": [], "md_type": 0, "error": "disconnected"}
        from ibapi.contract import Contract

        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        want_owner = str(owner or "").strip()
        # 严格限制最多 16 个行权价 × Call/Put = 32 条行情线，严防撑爆 100 路配额。
        sliced = [round(float(s), 4) for s in strikes[:16]]
        key = (sym, exp)
        now = time.monotonic()

        stale_reqs: list[int] = []
        with self._lock:
            if not takeover and want_owner and self._opt_pool_owner and want_owner != self._opt_pool_owner:
                if self._opt_pool_touched and now - self._opt_pool_touched < 10.0:
                    return {"rows": [], "md_type": int(self._mkt_data_type or 1), "owner_conflict": True, "error": ""}
            if self._opt_pool_key != key:
                stale_reqs.extend(self._opt_pool_by_req.keys())
                self._opt_pool_by_req.clear()
                self._opt_pool_by_leg.clear()
                self._opt_pool_quotes.clear()
                self._opt_pool_key = key
            if want_owner:
                self._opt_pool_owner = want_owner
            self._opt_pool_touched = now
            want_legs = {(st, r) for st in sliced for r in ("C", "P")}
            stale = [leg for leg in list(self._opt_pool_by_leg.keys()) if leg not in want_legs]
            for leg in stale:
                rid = self._opt_pool_by_leg.pop(leg, None)
                if rid is not None:
                    self._opt_pool_by_req.pop(rid, None)
                    stale_reqs.append(rid)
                self._opt_pool_quotes.pop(leg, None)
        self._cancel_opt_reqs(stale_reqs, now=now)

        newly_opened = 0
        for st in sliced:
            for r in ("C", "P"):
                leg = (st, r)
                with self._lock:
                    if leg in self._opt_pool_by_leg:
                        continue
                req = self._next_req()
                c = Contract()
                c.symbol = sym
                c.secType = "OPT"
                c.lastTradeDateOrContractMonth = exp
                c.strike = float(st)
                c.right = r
                c.exchange = "SMART"
                c.currency = "USD"
                c.multiplier = "100"
                with self._lock:
                    self._opt_pool_by_req[req] = leg
                    self._opt_pool_by_leg[leg] = req
                    self._opt_pool_quotes.setdefault(leg, {})
                if self._send("reqMktData", req, c, "100,101", False, False, []):
                    newly_opened += 1
                else:
                    with self._lock:
                        self._opt_pool_by_req.pop(req, None)
                        self._opt_pool_by_leg.pop(leg, None)
        if newly_opened > 0 and timeout > 0 and sliced:
            deadline = time.monotonic() + min(1.0, float(timeout))
            target_ready = max(1, len(sliced))
            while time.monotonic() < deadline:
                with self._lock:
                    ready = sum(
                        1
                        for st in sliced
                        for r in ("C", "P")
                        if (self._opt_pool_quotes.get((st, r)) or {}).get("bid")
                        and (self._opt_pool_quotes.get((st, r)) or {}).get("ask")
                    )
                if ready >= target_ready:
                    break
                time.sleep(0.05)
        rows: list[dict[str, Any]] = []
        with self._lock:
            md_type = int(self._mkt_data_type or 1)
            for st in sliced:
                c_q = dict(self._opt_pool_quotes.get((st, "C")) or {})
                p_q = dict(self._opt_pool_quotes.get((st, "P")) or {})
                if c_q.get("delayed") or p_q.get("delayed"):
                    md_type = 3
                rows.append({"strike": st, "call": c_q, "put": p_q})
        return {"rows": rows, "md_type": md_type, "error": ""}

    def option_single_quote(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        *,
        con_id: int = 0,
        timeout: float = 1.2,
    ) -> dict:
        """读取单腿期权报价：若命中活跃链池则直接读且不撤他档，否则使用 LRU<=4 路的独立单腿池。"""
        if not self.is_connected() or self._session is None:
            return {"ok": False, "quote": {}, "md_type": 0, "error": "disconnected"}
        from ibapi.contract import Contract

        self._flush_opt_pending_cancels()
        sym = ib_symbol(symbol)
        exp = str(expiry or "").replace("-", "").strip()
        r = str(right or "").strip().upper()[:1]
        st = round(float(strike or 0), 4)
        if not sym or not exp or r not in {"C", "P"} or st <= 0:
            return {"ok": False, "quote": {}, "md_type": 0, "error": "invalid-option"}

        now = time.monotonic()
        with self._lock:
            if self._opt_pool_key == (sym, exp) and (st, r) in self._opt_pool_by_leg:
                self._opt_pool_touched = now
                slot = dict(self._opt_pool_quotes.get((st, r)) or {})
                md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 1))
                return {"ok": True, "quote": slot, "md_type": md, "source": "chain_pool", "error": str(slot.get("error") or "")}

        sleg = (sym, exp, st, r)
        evict_reqs: list[int] = []
        need_sub = False
        with self._lock:
            self._opt_single_touched[sleg] = now
            if sleg not in self._opt_single_by_leg:
                while len(self._opt_single_by_leg) >= 4:
                    oldest = min(self._opt_single_touched.items(), key=lambda kv: kv[1])[0]
                    if oldest == sleg:
                        break
                    old_rid = self._opt_single_by_leg.pop(oldest, None)
                    if old_rid is not None:
                        self._opt_single_by_req.pop(old_rid, None)
                        evict_reqs.append(old_rid)
                    self._opt_single_quotes.pop(oldest, None)
                    self._opt_single_touched.pop(oldest, None)
                need_sub = True
        self._cancel_opt_reqs(evict_reqs, now=now)

        if need_sub:
            req = self._next_req()
            c = Contract()
            c.symbol = sym
            c.secType = "OPT"
            c.lastTradeDateOrContractMonth = exp
            c.strike = float(st)
            c.right = r
            c.exchange = "SMART"
            c.currency = "USD"
            if int(con_id or 0) > 0:
                c.conId = int(con_id)
            else:
                c.multiplier = "100"
            with self._lock:
                self._opt_single_by_req[req] = sleg
                self._opt_single_by_leg[sleg] = req
                self._opt_single_quotes.setdefault(sleg, {})
            if self._send("reqMktData", req, c, "100,101", False, False, [], now=now):
                if timeout > 0:
                    deadline = time.monotonic() + float(timeout)
                    while time.monotonic() < deadline:
                        with self._lock:
                            slot = self._opt_single_quotes.get(sleg) or {}
                            if slot.get("error") or (float(slot.get("bid") or 0) > 0 and float(slot.get("ask") or 0) > 0) or float(slot.get("last") or 0) > 0:
                                break
                        time.sleep(0.05)
            else:
                with self._lock:
                    self._opt_single_by_req.pop(req, None)
                    self._opt_single_by_leg.pop(sleg, None)

        with self._lock:
            slot = dict(self._opt_single_quotes.get(sleg) or {})
            md = int(slot.get("md_type") or (3 if slot.get("delayed") else self._mkt_data_type or 1))
        return {"ok": True, "quote": slot, "md_type": md, "source": "single_pool", "error": str(slot.get("error") or "")}

    def _sync_underlying_market_data(self, now: float) -> None:
        """持仓标的如果还没在行情订阅里，用同一路 reqMktData 补上，并带 generic tick 106。

        策略宇宙里已经订过的代码不重复订。期权行订的是标的股票，不拿期权合约的 conId。
        持仓没了、又不是策略宇宙里的，才 cancel。
        """
        if not self.is_connected() or self._session is None:
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return
        with self._lock:
            held: dict[str, Position] = {}
            for pos in self._positions.values():
                if not pos.symbol:
                    continue
                prev = held.get(pos.symbol)
                if prev is None or (prev.sec_type == "OPT" and pos.sec_type != "OPT"):
                    held[pos.symbol] = pos
            strategy = {spec.symbol for spec in self._subscribed_specs}
            have = set(self._req_symbols.values())
            extra = dict(self._iv_extra)
        for symbol, req_id in list(extra.items()):
            if symbol in held or symbol in strategy:
                continue
            if self._send("cancelMktData", req_id, now=now):
                self._iv_extra.pop(symbol, None)
                if self._req_symbols.get(req_id) == symbol:
                    self._req_symbols.pop(req_id, None)
        for symbol, pos in held.items():
            if symbol in have or symbol in self._iv_extra:
                continue
            req_id = self._next_req()
            c = Contract()
            c.symbol = symbol
            c.exchange = "SMART"
            c.currency = pos.currency or "USD"
            if pos.sec_type == "OPT":
                c.secType = "STK"
            else:
                c.secType = pos.sec_type or "STK"
                if pos.con_id:
                    c.conId = int(pos.con_id)
            if self._send("reqMktData", req_id, c, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=now):
                self._req_symbols[req_id] = symbol
                self._iv_extra[symbol] = req_id
        self._sync_overnight_market_data(now)

    def _sync_overnight_market_data(self, now: float) -> None:
        """每只正股持仓另订一路 OVERNIGHT。期权不订。已订过的不重发。"""
        if not self.is_connected() or self._session is None:
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return
        with self._lock:
            wanted: dict[str, str] = {}
            for pos in self._positions.values():
                if pos.sec_type != "STK" or not pos.symbol:
                    continue
                wanted[pos.symbol] = pos.currency or "USD"
            current = dict(self._overnight_by_symbol)
            primary = dict(self._primary_ex)
        for symbol, req_id in list(current.items()):
            if symbol in wanted:
                continue
            if self._send("cancelMktData", req_id, now=now):
                self._overnight_by_symbol.pop(symbol, None)
                if self._overnight_req.get(req_id) == symbol:
                    self._overnight_req.pop(req_id, None)
        for symbol, currency in wanted.items():
            if symbol in self._overnight_by_symbol:
                continue
            req_id = self._next_req()
            contract = Contract()
            contract.symbol = symbol
            contract.secType = "STK"
            contract.exchange = "OVERNIGHT"
            contract.currency = currency or "USD"
            listed = primary.get(symbol) or ""
            if listed:
                contract.primaryExchange = listed
            if self._send("reqMktData", req_id, contract, "", False, False, [], now=now):
                self._overnight_req[req_id] = symbol
                self._overnight_by_symbol[symbol] = req_id

    def search_contracts(self, pattern: str, timeout: float = 3.0) -> dict:
        """IB Gateway 符号搜索（reqMatchingSymbols）。和 TWS 合约搜索同一条只读请求。"""
        text = " ".join(str(pattern or "").split())
        if not text:
            return {"rows": [], "error": ""}
        if len(text) > 40:
            text = text[:40]
        if not self.is_connected() or self._session is None:
            return {"rows": [], "error": "disconnected"}
        req = self._next_req()
        box: dict[str, Any] = {"rows": [], "event": threading.Event(), "error": ""}
        with self._lock:
            self._symbol_search[req] = box
        if not self._send("reqMatchingSymbols", req, text):
            with self._lock:
                self._symbol_search.pop(req, None)
            if self.is_connected():
                return {"rows": [], "error": "empty"}
            return {"rows": [], "error": "disconnected"}
        finished = box["event"].wait(timeout)
        with self._lock:
            done = self._symbol_search.pop(req, box)
        rows = list(done.get("rows") or [])
        if rows:
            return {"rows": rows, "error": ""}
        if not finished:
            return {"rows": [], "error": "timeout"}
        return {"rows": [], "error": str(done.get("error") or "empty")}

    def _on_symbol_samples(self, req_id: int, descriptions: Any) -> None:
        rows: list[dict[str, Any]] = []
        for desc in list(descriptions or []):
            row = _matching_symbol_row(desc)
            if row is not None:
                rows.append(row)
        with self._lock:
            box = self._symbol_search.get(int(req_id))
            if box is None:
                return
            box["rows"] = rows
            box["event"].set()

    def _symbol_search_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._symbol_search.get(int(req_id))
            if box is None:
                return False
            if int(code) >= 2000:
                return True
            box["error"] = "empty"
            box["event"].set()
            return True

    def set_watchlist_market_data(
        self, symbols: list[str], *, active: bool, contracts: list[dict[str, Any]] | None = None
    ) -> None:
        """关注页要盯的正股。只订 SMART。active 为假时取消仅属于关注页的线。不订 OVERNIGHT。"""
        self._watch_active = bool(active)
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper()
            if text and text not in cleaned:
                cleaned.append(text)
        self._watch_wanted = cleaned
        mapped: dict[str, dict[str, Any]] = {}
        if active:
            for item in contracts or []:
                if not isinstance(item, dict):
                    continue
                sym = str(item.get("symbol") or "").strip().upper()
                if not sym:
                    continue
                try:
                    con_id = int(item.get("con_id") or 0)
                except (TypeError, ValueError):
                    con_id = 0
                mapped[sym] = {"symbol": sym, "con_id": con_id, "sec_type": "STK"}
        self._watch_contracts = mapped
        self._sync_watchlist_market_data(time.monotonic())

    def _sync_watchlist_market_data(self, now: float) -> None:
        from ibkr_engine.watchlist_panel import plan_watch_market_data

        with self._lock:
            held = {pos.symbol for pos in self._positions.values() if pos.symbol}
            strategy = {spec.symbol for spec in self._subscribed_specs}
            already = set(self._req_symbols.values())
            owned = set(self._watch_owned)
        plan = plan_watch_market_data(
            active=self._watch_active,
            wanted=self._watch_wanted,
            already=already,
            owned=owned,
            keep=held | strategy,
        )
        for symbol in plan["cancel"]:
            req_id = self._watch_owned.get(symbol)
            if req_id is None:
                continue
            if self._send("cancelMktData", req_id, now=now):
                self._watch_owned.pop(symbol, None)
                if self._req_symbols.get(req_id) == symbol:
                    self._req_symbols.pop(req_id, None)
        for symbol in plan["release"]:
            self._watch_owned.pop(symbol, None)
        if not self.is_connected() or self._session is None:
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return
        for symbol in plan["subscribe"]:
            req_id = self._next_req()
            contract = Contract()
            contract.symbol = ib_symbol(symbol)
            contract.secType = plan["sec_type"]
            contract.exchange = plan["exchange"]
            contract.currency = "USD"
            meta = self._watch_contracts.get(symbol) or self._watch_contracts.get(ib_symbol(symbol)) or {}
            try:
                con_id = int(meta.get("con_id") or 0)
            except (TypeError, ValueError):
                con_id = 0
            if con_id > 0:
                contract.conId = con_id
            if self._send("reqMktData", req_id, contract, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=now):
                self._req_symbols[req_id] = symbol
                self._watch_owned[symbol] = req_id

    def set_desk_market_data(
        self,
        symbols: list[str],
        *,
        active: bool,
        indices: bool,
        book: str = "",
    ) -> None:
        """选股页可见行订 SMART。底栏三只 ETF 单独记。book 最多一只，只给逐笔。深度不再订。"""
        self._picks_active = bool(active)
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper().replace(" ", ".")
            if text and text not in cleaned:
                cleaned.append(text)
        self._picks_wanted = cleaned
        self._index_active = bool(indices)
        book_symbol = str(book or "").strip().upper().replace(" ", ".")
        if book_symbol != self._book_symbol:
            self._book_symbol = book_symbol
            self._cancel_book(time.monotonic())
        self._sync_desk_market_data(time.monotonic())

    def book_view(self, symbol: str = "") -> dict[str, Any]:
        want = str(symbol or self._book_symbol or "").strip().upper()
        with self._lock:
            if want and want != self._book_symbol:
                return {"available": False, "reason": "", "bids": [], "asks": [], "ticks": [], "pending": False}
            return {
                "symbol": self._book_symbol,
                "available": bool(self._book_available and (self._book_bids or self._book_asks or self._book_ticks)),
                "pending": bool(self._book_symbol) and not self._book_reason and not self._book_available,
                "reason": self._book_reason,
                "bids": list(self._book_bids),
                "asks": list(self._book_asks),
                "ticks": list(self._book_ticks),
            }

    def _page_line_budget(self, already: set[str]) -> int:
        """选股新开的线不超过 40，也不超过账户行情线数上限剩下的空位。

        上限只在 IB 回 101 之后才知道。深度摆盘不占这里。
        """
        from ibkr_engine.picks_market import PICKS_LINE_BUDGET, _norm_set

        room = PICKS_LINE_BUDGET
        cap = self._mkt_line_cap
        if cap is not None:
            room = max(0, int(cap) - len(_norm_set(already)))
        return min(PICKS_LINE_BUDGET, room)

    def _release_page_market_line(self, req_id: int) -> bool:
        """101 拒绝的选股/关注/底栏线从占用里拿掉，免得空占名额、页面一直停在收盘。"""
        with self._lock:
            if int(req_id) in self._opt_pool_by_req:
                leg = self._opt_pool_by_req[int(req_id)]
                slot = self._opt_pool_quotes.setdefault(leg, {})
                slot["md_type"] = md_type
                if delayed:
                    slot["delayed"] = True
                return
            if int(req_id) in self._opt_single_by_req:
                sleg = self._opt_single_by_req[int(req_id)]
                slot = self._opt_single_quotes.setdefault(sleg, {})
                slot["md_type"] = md_type
                if delayed:
                    slot["delayed"] = True
                return
            symbol = self._req_symbols.get(int(req_id))
            if not symbol:
                return False
            owned_maps = (self._picks_owned, self._index_owned, self._watch_owned)
            hit = any(owned.get(symbol) == int(req_id) for owned in owned_maps)
            if not hit:
                return False
            self._req_symbols.pop(int(req_id), None)
            self._snap_open.discard(int(req_id))
            for owned in owned_maps:
                if owned.get(symbol) == int(req_id):
                    owned.pop(symbol, None)
            self._mkt_line_cap = len(self._req_symbols)
        return True

    def _sync_desk_market_data(self, now: float) -> None:
        from ibkr_engine.picks_market import plan_index_market_data, plan_picks_market_data

        with self._lock:
            held = {pos.symbol for pos in self._positions.values() if pos.symbol}
            strategy = {spec.symbol for spec in self._subscribed_specs}
            already = set(self._req_symbols.values())
            picks_owned = set(self._picks_owned)
            index_owned = set(self._index_owned)
        keep = held | strategy | index_owned | set(self._watch_owned)
        picks_plan = plan_picks_market_data(
            active=self._picks_active,
            wanted=self._picks_wanted,
            already=already,
            owned=picks_owned,
            keep=keep,
            budget=self._page_line_budget(already),
        )
        self._apply_symbol_plan(picks_plan, self._picks_owned, now)
        with self._lock:
            already = set(self._req_symbols.values())
        index_keep = held | strategy | set(self._picks_owned) | set(self._watch_owned)
        index_plan = plan_index_market_data(
            active=self._index_active,
            already=already,
            owned=set(self._index_owned),
            keep=index_keep,
            budget=self._page_line_budget(already),
        )
        self._apply_symbol_plan(index_plan, self._index_owned, now)
        self._sync_book(now)

    def _apply_symbol_plan(self, plan: dict[str, Any], owned: dict[str, int], now: float) -> None:
        for symbol in plan["cancel"]:
            req_id = owned.get(symbol)
            if req_id is None:
                continue
            if self._send("cancelMktData", req_id, now=now):
                owned.pop(symbol, None)
                self._snap_open.discard(req_id)
                if self._req_symbols.get(req_id) == symbol:
                    self._req_symbols.pop(req_id, None)
        for symbol in plan["release"]:
            owned.pop(symbol, None)
        if not self.is_connected() or self._session is None:
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            return
        for symbol in plan["subscribe"]:
            req_id = self._next_req()
            contract = Contract()
            contract.symbol = ib_symbol(symbol)
            contract.secType = plan["sec_type"]
            contract.exchange = plan["exchange"]
            contract.currency = "USD"
            generic_ticks = (
                UNDERLYING_IV_GENERIC_TICKS
                if plan["sec_type"] == "STK" and plan["exchange"] == "SMART"
                else ""
            )
            if self._send("reqMktData", req_id, contract, generic_ticks, False, False, [], now=now):
                self._req_symbols[req_id] = symbol
                owned[symbol] = req_id
                self._snap_open.add(req_id)

    def _sync_book(self, now: float) -> None:
        """逐笔只订 book 里的那一只。深度摆盘已关闭，这里不发 reqMktDepth。

        旧订阅如果还在，先按 isSmartDepth=True 取消一次。IB 同时最多 3 条深度，
        取消和订阅的标志不一致时名额不会放开，换股再订就会 309。310 是「找不到这条订阅」。
        """
        symbol = self._book_symbol
        if not symbol or not self.is_connected() or self._session is None:
            self._cancel_book(now)
            return
        self._cancel_depth(now)
        if self._book_tape_req is not None:
            return
        if now < self._book_backoff_until.get(symbol, 0.0):
            return
        if now < self._book_req_cooldown_until.get(symbol, 0.0):
            return
        try:
            from ibapi.contract import Contract
        except ImportError:
            self._book_reason = "行情库不可用"
            return
        contract = Contract()
        contract.symbol = ib_symbol(symbol)
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        tape_id = self._next_req()
        use_hist = symbol not in self._book_no_hist_symbols
        num_ticks = 20 if use_hist else 0
        with self._lock:
            self._book_tape_gen += 1
            gen = self._book_tape_gen
            self._book_tape_req = tape_id
            self._book_tape_reqs[tape_id] = (gen, symbol, use_hist)
        tape_ok = self._send("reqTickByTickData", tape_id, contract, "AllLast", num_ticks, False, now=now)
        if not tape_ok:
            with self._lock:
                if self._book_tape_req == tape_id:
                    self._book_tape_req = None
                self._book_tape_reqs.pop(tape_id, None)
            self._book_available = False
            self._book_reason = "逐笔请求未发出"
            return
        self._book_req_cooldown_until[symbol] = now + 15.0

    def _request_depth(self, contract: Any, now: float) -> bool:
        """深度默认不走这里。选股同步不会调用。

        同一时间最多一只。上一只还占着名额，或者 cancel 还没被 310 确认，直接拒绝。
        """
        if self._book_depth_req is not None or self._book_depth_cancel_pending is not None:
            return False
        if not self.is_connected() or self._session is None:
            return False
        depth_id = self._next_req()
        if not self._send("reqMktDepth", depth_id, contract, 5, True, [], now=now):
            return False
        self._book_depth_req = depth_id
        return True

    def _cancel_depth(self, now: float) -> None:
        """按订阅时的 isSmartDepth=True 取消。标志写成 False 时 IB 回 310，名额仍占着。

        只发一次。请求号留到 310，避免换股时把「已经发出取消」当成「名额已经空出来」。
        """
        req_id = self._book_depth_req
        if req_id is None:
            return
        if self._book_depth_cancel_pending != req_id:
            if self._send("cancelMktDepth", req_id, True, now=now):
                self._book_depth_cancel_pending = req_id
        self._book_bids = []
        self._book_asks = []

    def _confirm_depth_gone(self, req_id: int) -> None:
        if self._book_depth_req == req_id:
            self._book_depth_req = None
        if self._book_depth_cancel_pending == req_id:
            self._book_depth_cancel_pending = None
        self._book_bids = []
        self._book_asks = []

    def _cancel_book(self, now: float) -> None:
        self._cancel_depth(now)
        with self._lock:
            req_id = self._book_tape_req
            self._book_tape_gen += 1
            self._book_tape_req = None
            self._book_ticks = []
            self._book_available = False
            if not self._book_symbol:
                self._book_reason = ""
        if req_id is not None:
            self._send("cancelTickByTickData", req_id, now=now)

    def _on_depth(self, req_id: int, position: int, operation: int, side: int, price: float, size: float) -> None:
        if req_id != self._book_depth_req or price <= 0:
            return
        book = self._book_bids if side == 1 else self._book_asks
        if operation == 2:
            if 0 <= position < len(book):
                book.pop(position)
        elif operation == 0:
            book.insert(position, {"price": price, "size": size})
        else:
            while len(book) <= position:
                book.append({"price": 0.0, "size": 0.0})
            book[position] = {"price": price, "size": size}
        del book[10:]
        self._book_available = True
        self._book_reason = ""

    @staticmethod
    def _tape_ts_sec(when: Any) -> int:
        if isinstance(when, datetime):
            return int(when.timestamp())
        try:
            n = float(when)
        except (TypeError, ValueError):
            return 0
        if n > 1e12:
            n /= 1000.0
        return int(n) if n > 0 else 0

    def _tape_realtime_and_bbo_locked(self, symbol: str) -> tuple[bool, float, float, bool]:
        quote = self._quotes.get(symbol)
        if quote is not None:
            md_type = int(getattr(quote, "market_data_type", 0) or self._mkt_data_type)
            realtime = (not bool(getattr(quote, "delayed", False))) and (md_type == MKT_DATA_LIVE)
            if not realtime:
                return False, 0.0, 0.0, False
            ts = getattr(quote, "ts", None)
            fresh = False
            if isinstance(ts, datetime):
                moment = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
                fresh = abs((datetime.now(timezone.utc) - moment).total_seconds()) < 1.0
            return True, float(getattr(quote, "bid", 0.0) or 0.0), float(getattr(quote, "ask", 0.0) or 0.0), fresh
        return int(self._mkt_data_type) == MKT_DATA_LIVE, 0.0, 0.0, False

    def _on_tape_hist(self, req_id: int, ticks: list[Any], done: bool) -> None:
        from ibkr_engine.picks_market import classify_tape_direction, tape_day_and_clock

        with self._lock:
            meta = self._book_tape_reqs.get(int(req_id))
            if not meta:
                return
            gen, sym, _use_hist = meta
            if gen != self._book_tape_gen or sym != self._book_symbol or int(req_id) != self._book_tape_req:
                return
            realtime, _bid, _ask, _fresh = self._tape_realtime_and_bbo_locked(sym)
            hist_bag = self._book_hist_keys.setdefault((gen, sym), {})
            max_ts = self._book_hist_max_ts.get((gen, sym), 0)
            parsed: list[dict[str, Any]] = []
            for raw in ticks or []:
                price = float(getattr(raw, "price", 0.0) or 0.0)
                if price <= 0:
                    continue
                size = ib_size(getattr(raw, "size", 0))
                ex = str(getattr(raw, "exchange", "") or "")
                when = getattr(raw, "time", 0)
                attrib = getattr(raw, "tickAttribLast", None)
                special = str(getattr(raw, "specialConditions", "") or "")
                unreported = bool(getattr(attrib, "unreported", False))
                past_limit = bool(getattr(attrib, "pastLimit", False))
                regular = (not unreported) and (not past_limit)
                day, text = tape_day_and_clock(when)
                ts_sec = self._tape_ts_sec(when)
                parsed.append(
                    {
                        "day": day,
                        "t": text,
                        "ts": ts_sec,
                        "px": price,
                        "q": size,
                        "ex": ex,
                        "regular": regular,
                        "unreported": unreported,
                        "past_limit": past_limit,
                        "cond": special,
                    }
                )
                key = (ts_sec, round(price, 4), round(size, 4), ex)
                hist_bag[key] = hist_bag.get(key, 0) + 1
                if ts_sec > max_ts:
                    max_ts = ts_sec
            self._book_hist_max_ts[(gen, sym)] = max_ts
            prev_by_day: dict[str, tuple[float, str]] = {}
            for item in parsed:
                if item["regular"]:
                    prev_px, prev_dir = prev_by_day.get(item["day"], (None, "N"))
                    d = classify_tape_direction(
                        item["px"],
                        allow_quote=False,
                        realtime=realtime,
                        prev_price=prev_px,
                        prev_dir=prev_dir,
                    )
                    prev_by_day[item["day"]] = (item["px"], d)
                else:
                    d = "N"
                item["dir"] = d
            for item in parsed:
                self._book_ticks.insert(0, item)
            del self._book_ticks[60:]
            if self._book_ticks:
                self._book_available = True
                self._book_reason = ""
            elif done:
                self._book_reason = ""

    def _on_tape(
        self,
        req_id: int,
        price: float,
        size: float,
        exchange: str,
        when: Any,
        *,
        attrib: Any = None,
        special: str = "",
    ) -> None:
        if price <= 0:
            return
        from ibkr_engine.picks_market import classify_tape_direction, tape_day_and_clock

        day, text = tape_day_and_clock(when)
        ts_sec = self._tape_ts_sec(when)
        unreported = bool(getattr(attrib, "unreported", False))
        past_limit = bool(getattr(attrib, "pastLimit", False))
        regular = (not unreported) and (not past_limit)

        with self._lock:
            meta = self._book_tape_reqs.get(int(req_id))
            if meta:
                gen, sym, _ = meta
                if gen != self._book_tape_gen or sym != self._book_symbol or req_id != self._book_tape_req:
                    return
            elif req_id != self._book_tape_req:
                return
            else:
                gen = self._book_tape_gen
                sym = self._book_symbol

            # 仅跳过回补边界内（ts <= hist_max_ts）与 historicalTicksLast 重叠的同指纹首包，不误删实时连续同秒同价成交。
            hist_max = self._book_hist_max_ts.get((gen, sym), 0)
            if hist_max > 0 and ts_sec <= hist_max:
                bag = self._book_hist_keys.get((gen, sym))
                key = (ts_sec, round(price, 4), round(size, 4), exchange)
                if bag and bag.get(key, 0) > 0:
                    bag[key] -= 1
                    return

            realtime, bid, ask, fresh = self._tape_realtime_and_bbo_locked(sym)
            prev_px = None
            prev_dir = "N"
            if regular:
                for row in self._book_ticks:
                    if row.get("regular", True) and (not day or not row.get("day") or row.get("day") == day):
                        prev_px = float(row.get("px") or 0) or None
                        prev_dir = str(row.get("dir") or "N")
                        break
            direction = (
                classify_tape_direction(
                    price,
                    bid=bid,
                    ask=ask,
                    allow_quote=fresh,
                    realtime=realtime,
                    prev_price=prev_px,
                    prev_dir=prev_dir,
                )
                if regular
                else "N"
            )
            self._book_ticks.insert(
                0,
                {
                    "day": day,
                    "t": text,
                    "ts": ts_sec,
                    "px": price,
                    "q": size,
                    "ex": exchange,
                    "dir": direction,
                    "regular": regular,
                    "unreported": unreported,
                    "past_limit": past_limit,
                    "cond": special,
                },
            )
            del self._book_ticks[60:]
            self._book_available = True
            self._book_reason = ""

    def _note_book_error(
        self, req_id: int | None, code: int, message: str, *, now: float | None = None
    ) -> bool:
        if req_id is None:
            return False
        try:
            number = int(code)
        except (TypeError, ValueError):
            number = 0
        if req_id == self._book_depth_req or req_id == self._book_depth_cancel_pending:
            # 310：这条深度订阅 IB 已经没有了，名额可以视为放开。309：这次请求被拒绝，并没有占住名额。
            if number == 310:
                self._confirm_depth_gone(int(req_id))
                return True
            if number == 309 and req_id == self._book_depth_req and self._book_depth_cancel_pending != req_id:
                self._book_depth_req = None
                self._book_bids = []
                self._book_asks = []
                return True
            return True
        meta = self._book_tape_reqs.get(int(req_id))
        if req_id != self._book_tape_req and not meta:
            return False
        sym = meta[1] if meta else self._book_symbol
        used_hist = meta[2] if meta else False
        if meta and (meta[0] != self._book_tape_gen or sym != self._book_symbol):
            return True
        if number == 321 and used_hist and sym not in self._book_no_hist_symbols:
            self._book_no_hist_symbols.add(sym)
            self._book_req_cooldown_until.pop(sym, None)
            self._book_tape_req = None
            t = time.monotonic() if now is None else float(now)
            self._sync_book(t)
            return True
        from ibkr_engine.picks_market import book_error_hides

        self._book_available = False
        self._book_reason = message or "逐笔不可用"
        hides = book_error_hides(code, message)
        if hides:
            self._book_reason = message or "没有逐笔权限"
        terminal = hides or number in {200, 354, 10089, 10090, 10187, 10189, 10190, 10197}
        if terminal:
            self._book_tape_req = None
            if sym:
                t = time.monotonic() if now is None else float(now)
                cooldown = 60.0 if number == 10197 else 300.0
                self._book_backoff_until[sym] = t + cooldown
        return True

    def subscribe(self, contracts: list[ContractSpec], now: float | None = None) -> None:
        if not self.is_connected() or self._session is None:
            return
        from ibapi.contract import Contract

        t = time.monotonic() if now is None else now
        self._subscribed_specs = list(contracts)
        already = set(self._req_symbols.values())
        for spec in contracts:
            if spec.symbol in already:
                continue
            req_id = self._next_req()
            self._req_symbols[req_id] = spec.symbol
            try:
                c = Contract()
                c.symbol = spec.symbol
                c.conId = spec.con_id
                c.secType = spec.sec_type
                c.exchange = spec.exchange
                c.currency = spec.currency
            except Exception:
                c = spec
            self._send("reqMktData", req_id, c, UNDERLYING_IV_GENERIC_TICKS, False, False, [], now=t)
            already.add(spec.symbol)

    def request_refresh(self, now: float | None = None) -> None:
        """tick 可调用：补齐尚未打开的流，并在到期时对账。已打开的流不重发。"""
        if not self.is_connected():
            return
        t = time.monotonic() if now is None else now
        self._open_stream_subscriptions(t)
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

    def detail_release(self, symbol: str = "") -> int:
        """离开个股页或退出登录：马上 cancelMktData，不等 90 秒超时。"""
        ids = self.detail.release(symbol or None)
        now = time.monotonic()
        for req_id in ids:
            self._send("cancelMktData", req_id, now=now)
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
        try:
            self.detail.pump(
                lambda method, *args, now=None: self._send(method, *args, now=now),
                self._next_req,
                self._detail_contract,
                now=now,
            )
        except Exception:
            log.exception("详情页数据请求出错")

    def request_open_orders(self, now: float | None = None, force: bool = False) -> bool:
        """只发 reqAllOpenOrders。不发 reqOpenOrders / reqAutoOpenOrders，也不改 clientId。"""
        if not self.is_connected() or self._session is None:
            return False
        t = time.monotonic() if now is None else now
        with self._lock:
            if self._orders_snapshot is None:
                self._orders_snapshot = set()
        return self._send("reqAllOpenOrders", now=t, skippable=not force)

    def request_completed_orders(self, now: float | None = None, force: bool = False) -> bool:
        """纯只读拉取当日已完成/已撤/未生效委托（含 TWS 手工单，apiOnly=False），绝不绑单。"""
        if not self.is_connected() or self._session is None:
            return False
        t = time.monotonic() if now is None else now
        with self._lock:
            if self._completed_orders_snapshot is None:
                self._completed_orders_snapshot = {}
        return self._send("reqCompletedOrders", False, now=t, skippable=not force)

    def reconcile(
        self,
        now: float | None = None,
        force: bool = False,
        wall: datetime | None = None,
        full_replay: bool = False,
    ) -> None:
        if not self.is_connected() or self._session is None:
            return
        t = time.monotonic() if now is None else now
        interval = float(self.cfg.reconcile_sec)
        if not force and self._last_reconcile and t - self._last_reconcile < interval:
            return
        if self._session is None:
            return
        self.request_open_orders(now=t, force=force)
        if force or not self._last_completed_reconcile or (t - self._last_completed_reconcile >= 600.0):
            if self.request_completed_orders(now=t, force=force):
                self._last_completed_reconcile = t
        since = None
        zone = gateway_zone(str(getattr(self.cfg, "gateway_timezone", "") or ""))
        if not full_replay and not bool(getattr(self.cfg, "executions_full_replay", False)):
            clock = wall if wall is not None else datetime.now(timezone.utc)
            lookback = float(getattr(self.cfg, "executions_lookback_hours", 24.0) or 24.0)
            since = execution_since(self._exec_watermark, now=clock, lookback_hours=lookback)
        sent = self._send(
            "reqExecutions",
            self._next_req(),
            _execution_filter(since, zone),
            now=t,
            skippable=not force,
        )
        if sent:
            if since is None:
                log.info("reqExecutions 全量回放")
            else:
                log.info("reqExecutions 增量 since=%s", execution_filter_time(since, zone))
        self._last_reconcile = t

    def request_stats(self, now: float | None = None) -> dict:
        return self.monitor.snapshot(now)

    def ib_alarms(self) -> list[dict]:
        return self.monitor.active_alarms()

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

    def account_ready(self) -> bool:
        return bool(self._account_ready)

    def connectivity_state(self) -> str:
        if not self.is_connected():
            return "disconnected"
        if self._degraded:
            return "degraded"
        return "ok"

    def readonly_status(self) -> ReadOnlyStatus:
        return evaluate_readonly(
            capability_requested=self._capability_requested,
            confirmed=self._readonly_confirmed,
        )

    def managed_accounts_masked(self) -> list[str]:
        with self._lock:
            return [mask_account(a) for a in self._accounts]
