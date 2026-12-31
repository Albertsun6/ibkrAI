"""IbapiBroker 委托观察、成交回报与对账 Mixin（只读回调，不含报单边界）。"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

from ibapi.const import UNSET_INTEGER

from ibkr_engine.account_cards import ACCOUNT_NUMBER_TAGS, ACCOUNT_TEXT_TAGS
from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_HARD_CAP,
    ACCOUNT_SUMMARY_SOFT_CAP,
    ACCOUNT_SUMMARY_TAGS,
    MKT_DATA_DELAYED_FROZEN,
    MKT_DATA_FROZEN,
    MKT_DATA_LIVE,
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
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib.detail_feed import ib_symbol
from ibkr_engine.ib_time import parse_ib_time
from ibkr_engine.models import (
    AUTO_TRADE_CLIENT_IDS,
    AccountPnL,
    ObservedExecution,
    ObservedOrder,
    Position,
    Quote,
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
_BOOK_DENY = frozenset({354, 10089, 10090, 10092, 10167, 10186, 10189, 10197, 2152, 309, 310, 316, 317})


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) > 1e12:
        return None
    return number


def _parse_ib_time(raw: str | None) -> datetime | None:
    return parse_ib_time(raw)


def _ib_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) > 1e100:
        return None
    return number
from ibkr_engine.ib.ibapi_options_pool import _contract_option_fields

DEFAULT_EXECUTION_LOOKBACK_HOURS = 12.0
EXECUTION_FILTER_OVERLAP_SEC = 120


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
    oca_group = prev.oca_group if from_status else str(incoming.oca_group or "")
    oca_type = int(prev.oca_type or 0) if from_status else int(incoming.oca_type or 0)
    parent_id = int(prev.parent_id or 0) if from_status else int(incoming.parent_id or 0)
    avg_fill_price = incoming.avg_fill_price if incoming.avg_fill_price is not None else prev.avg_fill_price
    last_fill_price = incoming.last_fill_price if incoming.last_fill_price is not None else prev.last_fill_price
    why_held = incoming.why_held or prev.why_held
    outside_rth = bool(prev.outside_rth) if from_status else bool(incoming.outside_rth)
    include_early = bool(prev.include_early) if from_status else bool(incoming.include_early)
    ticket_owner_session = prev.ticket_owner_session if from_status else (incoming.ticket_owner_session or prev.ticket_owner_session)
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
        oca_type=oca_type,
        parent_id=parent_id,
        avg_fill_price=avg_fill_price,
        last_fill_price=last_fill_price,
        why_held=why_held,
        outside_rth=outside_rth,
        include_early=include_early,
        ticket_owner_session=ticket_owner_session,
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

def execution_filter_time(moment: datetime) -> str:
    """IB reqExecutions 的 time 字段。中间带横线的写法，盈透一律当 UTC（2026-12-31 模拟盘实测）。"""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y%m%d-%H:%M:%S")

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

def _execution_filter(since: datetime | None = None) -> Any:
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
        filt.time = execution_filter_time(since)
    return filt


class IbapiOrdersExecsMixin:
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
            mine = [(key, rec) for key, rec in self._orders.items() if int(rec.ib_order_id or 0) == oid and int(rec.client_id or 0) in (0, int(self.cfg.ib_client_id))]
            if mine:
                key, rec = max(mine, key=lambda kv: int(kv[1].client_id or 0))  # 编号对得上的先认，0 是还没到
                merged = replace(rec, reject_reason=reason)
                self._orders[key] = merged
                updated = (rec, merged)
                obs = self._order_observer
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
            tif=(raw_tif := str(getattr(order, "tif", "") or "")),
            oca_group=str(getattr(order, "ocaGroup", "") or ""),
            oca_type=int(getattr(order, "ocaType", 0) or 0),
            parent_id=int(getattr(order, "parentId", 0) or 0),
            outside_rth=bool(getattr(order, "outsideRth", False)),
            include_early=bool(
                getattr(order, "includeEarly", False)
                or getattr(order, "includeOvernight", False)
                or any(tok in raw_tif.upper() for tok in ("OVERNIGHT", "EARLY", "EPD", "ERL", "OND", "OVT"))
            ),
            ticket_owner_session=str(getattr(order_state, "ticketOwnerSession", "") or ""),
            conditions_summary=summarize_ib_conditions(order),
            conditions_raw=extract_ib_conditions(order),
            completed_time=comp_time,
            completed_status=comp_status,
            reject_reason=reject_reason,
        )

    def _on_open_order(self, order_id: int, contract: Any, order: Any, order_state: Any) -> None:
        if bool(getattr(order, "whatIf", False)):
            if int(getattr(order, "clientId", 0) or 0) not in AUTO_TRADE_CLIENT_IDS:
                self._store_what_if(int(order_id), order_state)
            return
        self.note_seen_order_id(order_id)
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
        if warn and int(order_id or 0) > 0 and int(merged.client_id or 0) in (0, int(self.cfg.ib_client_id)):
            self.note_order_message(int(order_id), warn)
        self._note_order_ack_status(
            int(order_id or 0),
            client_id=int(merged.client_id or 0),
            status=merged.status,
            limit_price=merged.limit_price,
            aux_price=merged.aux_price,
            qty=merged.qty,
        )
        self._notify_market_dirty(force=True)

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
        self._notify_market_dirty(force=True)

    def _on_completed_orders_end(self) -> None:
        with self._lock:
            if self._completed_orders_snapshot is None:
                return
            self._completed_orders = dict(self._completed_orders_snapshot)
            self._completed_orders_snapshot = None
            self._completed_orders_snapshot_seq = int(getattr(self, "_completed_orders_snapshot_seq", 0)) + 1

    def _on_open_order_end(self) -> None:
        vanished: list[ObservedOrder] = []
        with self._lock:
            if self._orders_snapshot is None:
                return
            keep = self._orders_snapshot
            vanished = [rec for key, rec in self._orders.items() if key not in keep]
            self._orders = {key: rec for key, rec in self._orders.items() if key in keep}
            self._orders_snapshot = None
            self._orders_snapshot_seq = int(getattr(self, "_orders_snapshot_seq", 0)) + 1
            obs = self._order_observer
        if callable(obs) and vanished:
            try:
                obs("vanished", vanished, None, False)
            except Exception:
                log.exception("order observer openOrderEnd 失败")
        if vanished:
            self._notify_market_dirty(force=True)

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
        self.note_seen_order_id(order_id)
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
            client_id=0 if client_id == UNSET_INTEGER else int(client_id or 0),  # 盈透没带编号，留着已知的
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
        self._note_order_ack_status(
            int(order_id or 0),
            client_id=int(merged.client_id or 0),
            status=merged.status,
            limit_price=merged.limit_price,
            aux_price=merged.aux_price,
            qty=merged.qty,
        )
        self._notify_market_dirty(force=True)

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
            rec = replace(rec, fx_rate_to_base=self._fx_rates.get(rec.currency, 1.0))
            self._execs[exec_id] = rec
            prev_origin = self._exec_origin.get(exec_id)
            if prev_origin != "live":
                self._exec_origin[exec_id] = "request" if from_request else "live"
            self._note_exec_watermark(rec.time)
            self._note_foreign_client(client_id)
        self._notify_market_dirty(force=True)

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

    def request_open_orders(self, now: float | None = None, force: bool = False) -> bool:
        """只发 reqAllOpenOrders。不发 reqOpenOrders / reqAutoOpenOrders，也不改 clientId。"""
        if not self.is_connected() or self._session is None:
            return False
        t = time.monotonic() if now is None else now
        with self._lock:
            fresh = self._orders_snapshot is None
            if fresh:
                self._orders_snapshot = set()
        sent = False
        try:
            sent = self._send("reqAllOpenOrders", now=t, skippable=not force)
        finally:
            if fresh and not sent:  # 没发出去就不会有回话，不能一直当成“正在同步”
                with self._lock:
                    self._orders_snapshot = None
        return sent

    def request_positions(self) -> bool:
        """让盈透把持仓整份再报一遍，报完 positions_fresh 为真。平仓算数量前用。上一份还没报完就不问，两份混在一起会把持仓误删。"""
        with self._lock:
            if self._positions_seen is None:
                self._positions_seen = set()
            elif time.monotonic() - self._positions_asked_at <= 10.0:
                return False
            self._positions_asked_at = time.monotonic()
        return bool(self._send("reqPositions", now=time.monotonic()))

    def positions_fresh(self) -> bool:
        with self._lock:
            return self._positions_seen is None

    def orders_pulling(self) -> bool:
        with self._lock:
            return self._orders_snapshot is not None

    def executions_seq(self) -> int:
        with self._lock:
            return self._execs_seq

    def request_completed_orders(self, now: float | None = None, force: bool = False) -> bool:
        """纯只读拉取当日已完成/已撤/未生效委托（含 TWS 手工单，apiOnly=False），绝不绑单。"""
        if not self.is_connected() or self._session is None:
            return False
        t = time.monotonic() if now is None else now
        with self._lock:
            fresh = self._completed_orders_snapshot is None
            if fresh:
                self._completed_orders_snapshot = {}
        sent = False
        try:
            sent = self._send("reqCompletedOrders", False, now=t, skippable=not force)
        finally:
            if fresh and not sent:
                with self._lock:
                    self._completed_orders_snapshot = None
        return sent

    def reconcile(
        self,
        now: float | None = None,
        force: bool = False,
        wall: datetime | None = None,
        full_replay: bool = False,
        bypass_dedup: bool = False,
    ) -> None:
        if not self.is_connected() or self._session is None:
            return
        t = time.monotonic() if now is None else now
        interval = float(self.cfg.reconcile_sec)
        gen = int(getattr(self, "_connect_gen", 0))
        last_gen = int(getattr(self, "_last_reconcile_gen", -1))
        exec_pending = bool(getattr(self, "_reconcile_exec_pending", False))
        if not force and not exec_pending and self._last_reconcile and last_gen == gen and (t - self._last_reconcile < interval):
            return
        if (
            force
            and not bypass_dedup
            and not full_replay
            and not exec_pending
            and self._last_reconcile
            and last_gen == gen
            and 0.0 <= (t - self._last_reconcile) < 2.0
        ):
            return
        if self._session is None:
            return
        open_sent = True
        if force or not exec_pending or not self._last_reconcile or last_gen != gen or (t - self._last_reconcile >= interval):
            open_sent = self.request_open_orders(now=t, force=force)
        if force or not self._last_completed_reconcile or (t - self._last_completed_reconcile >= 600.0):
            if self.request_completed_orders(now=t, force=force):
                self._last_completed_reconcile = t
        since = None
        if not full_replay and not bool(getattr(self.cfg, "executions_full_replay", False)):
            clock = wall if wall is not None else datetime.now(timezone.utc)
            lookback = float(getattr(self.cfg, "executions_lookback_hours", 24.0) or 24.0)
            since = execution_since(self._exec_watermark, now=clock, lookback_hours=lookback)
        sent = self._send(
            "reqExecutions",
            self._next_req(),
            _execution_filter(since),
            now=t,
            skippable=not force,
        )
        if sent:
            self._reconcile_exec_pending = False
            if since is None:
                log.info("reqExecutions 全量回放")
            else:
                log.info("reqExecutions 增量 since=%s UTC", execution_filter_time(since))
        else:
            self._reconcile_exec_pending = True
        if open_sent or sent:
            self._last_reconcile = t
            self._last_reconcile_gen = gen
