"""IbapiBroker 账户盈亏、净值摘要、Tick/夜盘行情与持仓重估 Mixin（只读，不含报单边界）。"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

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
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib.detail_feed import ib_symbol
from ibkr_engine.ib_time import parse_ib_time, parse_unix_ts_sec
from ibkr_engine.models import (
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
        TICK_DELAYED_LAST_TIMESTAMP,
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


class IbapiPortfolioMixin:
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
        self._notify_market_dirty()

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

    def fallback_delayed_market_data(self) -> None:
        return

    def _on_market_data_type(self, req_id: int, md_type: int) -> None:
        if md_type <= 0:
            return
        req_i = int(req_id)
        md_val = int(md_type)
        delayed = md_val in (3, 4)
        notify = False
        with self._lock:
            prev_req_md = int(self._md_by_req.get(req_i, 0) or 0)
            self._md_by_req[req_i] = md_val
            prev_obj = (
                self._overnight_quotes.get(self._overnight_req[req_i])
                if req_i in self._overnight_req
                else self._quotes.get(self._req_symbols.get(req_i, ""))
            )
            eff_prev_md = prev_req_md or (int(prev_obj.market_data_type or 0) if prev_obj is not None else 0) or int(self._mkt_data_type or 0)
            if eff_prev_md > 0 and eff_prev_md != md_val:
                self._clear_pending_for_req_locked(req_i)
            elif md_val == 1:
                pending = getattr(self, "_req_trade_pending", None)
                if pending:
                    for key in [k for k, v in list(pending.items()) if len(k) >= 3 and int(k[1]) == req_i and (bool(k[2]) or int(v.get("price_md") or 0) in (2, 3, 4))]:
                        pending.pop(key, None)
            if req_i in self._overnight_req:
                symbol = self._overnight_req[req_i]
                prev = self._overnight_quotes.get(symbol)
                if md_val == 1:
                    self._scrub_nonlive_marks_locked(symbol)
                if prev is not None:
                    if prev.market_data_type in (2, 3, 4) and md_val == 1:
                        drop_ovn_c = prev.market_data_type in (3, 4)
                        self._overnight_quotes[symbol] = replace(
                            prev,
                            last=0.0,
                            last_ts=0,
                            bid=0.0,
                            ask=0.0,
                            bid_size=0.0,
                            ask_size=0.0,
                            close=0.0 if drop_ovn_c else prev.close,
                            close_ts=0 if drop_ovn_c else prev.close_ts,
                            delayed=False,
                            market_data_type=1,
                        )
                    else:
                        self._overnight_quotes[symbol] = replace(prev, delayed=delayed, market_data_type=md_val)
                notify = True
            else:
                opt_slot, _opt_right = self._opt_slot_for_req_locked(req_i)
                if opt_slot is not None:
                    opt_slot["md_type"] = md_val
                    if delayed:
                        opt_slot["delayed"] = True
                    notify = True
                else:
                    symbol = self._req_symbols.get(req_i)
                    if symbol:
                        if md_val == 1:
                            self._scrub_nonlive_marks_locked(symbol)
                        prev_q = self._quotes.get(symbol)
                        if prev_q is not None:
                            trade_mds = getattr(self, "_trade_md_by_sym", None) or {}
                            bid_mds = getattr(self, "_bid_md_by_sym", None) or {}
                            ask_mds = getattr(self, "_ask_md_by_sym", None) or {}
                            close_mds = getattr(self, "_close_md_by_sym", None) or {}
                            trade_md = int(trade_mds.get(symbol, prev_q.market_data_type) or 0)
                            bid_md = int(bid_mds.get(symbol, prev_q.market_data_type) or 0)
                            ask_md = int(ask_mds.get(symbol, prev_q.market_data_type) or 0)
                            close_md = int(close_mds.get(symbol, prev_q.market_data_type) or 0)
                            if md_val == 1:
                                drop_last = prev_q.last > 0 and (trade_md in (2, 3, 4) or int(prev_q.last_ts or 0) <= 0)
                                drop_bid = prev_q.bid > 0 and bid_md in (2, 3, 4)
                                drop_ask = prev_q.ask > 0 and ask_md in (2, 3, 4)
                                drop_close = prev_q.close > 0 and close_md in (3, 4)
                                updates: dict[str, Any] = {"delayed": False, "market_data_type": 1}
                                if drop_last:
                                    updates["last"] = 0.0
                                    updates["last_ts"] = 0
                                    trade_mds.pop(symbol, None)
                                    commit_gens = getattr(self, "_quote_commit_gen", None)
                                    if isinstance(commit_gens, dict):
                                        commit_gens.pop(symbol, None)
                                if drop_bid:
                                    updates["bid"] = 0.0
                                    updates["bid_size"] = 0.0
                                    bid_mds.pop(symbol, None)
                                if drop_ask:
                                    updates["ask"] = 0.0
                                    updates["ask_size"] = 0.0
                                    ask_mds.pop(symbol, None)
                                if drop_close:
                                    updates["close"] = 0.0
                                    updates["close_ts"] = 0
                                    close_mds.pop(symbol, None)
                                self._quotes[symbol] = replace(prev_q, **updates)
                            else:
                                self._quotes[symbol] = replace(prev_q, delayed=delayed, market_data_type=md_val)
                            self._revalue_positions_locked()
                        notify = True
        if notify:
            self._notify_market_dirty()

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

    def _on_exchange_rate(self, currency: str, value: Any) -> None:
        """盈透给的外币兑美元汇率。成交常比汇率先到，到了就补给还没有汇率的成交。"""
        rate = _finite(value)
        if currency in ("", "BASE", "USD") or rate is None or rate <= 0:
            return
        with self._lock:
            self._fx_rates[currency] = rate
            for exec_id, rec in self._execs.items():
                if rec.currency == currency and rec.fx_rate_to_base == 1.0:
                    self._execs[exec_id] = replace(rec, fx_rate_to_base=rate)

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
        self._notify_market_dirty()

    def _clear_pending_for_req_locked(self, req_id: int) -> None:
        pending = getattr(self, "_req_trade_pending", None)
        if not pending:
            return
        rid = int(req_id)
        for key in [k for k in pending if len(k) >= 2 and int(k[1]) == rid]:
            pending.pop(key, None)

    def _resolve_req_md_locked(
        self, req_id: int, prev: Quote | None, delayed_tick: bool
    ) -> tuple[int, bool]:
        md_type = self._md_by_req.get(int(req_id))
        if md_type is None:
            md_type = prev.market_data_type if prev else self._mkt_data_type
        md_val = int(md_type or 0)
        if delayed_tick:
            if md_val < 3:
                md_val = 3
            return md_val, True
        return md_val, md_val in (3, 4)

    def _commit_trade_locked(
        self,
        symbol: str,
        price: float,
        *,
        trade_ts: int,
        source: str,
        md_type: int | None = None,
        delayed: bool | None = None,
        update_hl: bool = False,
    ) -> bool:
        """统一成交提交：同连接代次严格单调守卫，防无时间戳或迟到旧包覆盖最新成交。"""
        if price <= 0 or not symbol:
            return False
        gen = int(getattr(self, "_connect_gen", 0) or 0)
        commit_gens = getattr(self, "_quote_commit_gen", None)
        if commit_gens is None:
            commit_gens = {}
            self._quote_commit_gen = commit_gens
        prev = self._quotes.get(symbol)
        prev_ts = int(getattr(prev, "last_ts", 0) or 0)
        prev_gen = int(commit_gens.get(symbol, -1))
        ts_val = int(trade_ts or 0)
        if prev is not None and prev.last > 0 and prev_gen == gen:
            if ts_val > 0 and prev_ts > 0 and ts_val < prev_ts:
                return False
            if ts_val <= 0 and prev_ts > 0:
                return False
        eff_md = int(md_type) if md_type is not None and int(md_type) > 0 else (
            int(prev.market_data_type) if prev else int(self._mkt_data_type or 1)
        )
        eff_delayed = bool(delayed) if delayed is not None else (
            bool(prev.delayed) if prev else eff_md in (3, 4)
        )
        base = prev or Quote(symbol, 0, 0.0, market_data_type=eff_md, delayed=eff_delayed)
        next_ts = ts_val if ts_val > 0 else (prev_ts if prev_gen == gen else 0)
        next_high = max(base.high, float(price)) if (update_hl and base.high > 0) else base.high
        next_low = min(base.low, float(price)) if (update_hl and base.low > 0) else base.low
        close_ts = self._preserve_close_ts(prev)
        self._quotes[symbol] = replace(
            base,
            symbol=symbol,
            last=float(price),
            last_ts=next_ts,
            close_ts=close_ts,
            high=next_high,
            low=next_low,
            ts=datetime.now(timezone.utc),
            delayed=eff_delayed,
            market_data_type=eff_md,
        )
        commit_gens[symbol] = gen
        trade_mds = getattr(self, "_trade_md_by_sym", None)
        if trade_mds is None:
            trade_mds = {}
            self._trade_md_by_sym = trade_mds
        trade_mds[symbol] = eff_md
        if ts_val > 0:
            self._stamp_session_locked(
                symbol,
                float(price),
                trade_ts=ts_val,
                md_type=eff_md,
                delayed=eff_delayed,
            )
        return True

    def _on_tick(self, req_id: int, tick_type: int, price: float) -> None:
        if int(tick_type) == TICK_OPTION_IMPLIED_VOL:
            if price > 0:
                with self._lock:
                    self._degraded_mkt_reqs.discard(int(req_id))
            self._set_implied_vol(req_id, price)
            return
        delayed_tick = tick_type in _DELAYED_TICKS
        if price <= 0 and not delayed_tick:
            return
        changed = False
        with self._lock:
            if req_id in self._overnight_req:
                self._store_overnight_tick_locked(req_id, tick_type, price, delayed_tick)
                return
            symbol = self._req_symbols.get(req_id)
            if not symbol:
                return
            if price > 0:
                self._degraded_mkt_reqs.discard(int(req_id))
            prev = self._quotes.get(symbol)
            md_type, delayed = self._resolve_req_md_locked(req_id, prev, delayed_tick)
            if tick_type in (TICK_LAST, TICK_DELAYED_LAST) and price > 0:
                gen = int(getattr(self, "_connect_gen", 0) or 0)
                pending = getattr(self, "_req_trade_pending", None)
                if pending is None:
                    pending = {}
                    self._req_trade_pending = pending
                pend = pending.setdefault((gen, int(req_id), bool(delayed_tick)), {})
                now_mono = time.monotonic()
                cand_ts = int(pend.get("ts") or 0)
                ts_age = now_mono - float(pend.get("ts_mono") or 0.0)
                prev_ts = int(getattr(prev, "last_ts", 0) or 0)
                commit_gens = getattr(self, "_quote_commit_gen", None) or {}
                prev_gen = int(commit_gens.get(symbol, -1))
                cand_stale = (
                    prev is not None and prev.last > 0 and prev_gen == gen and prev_ts > 0 and cand_ts < prev_ts
                )
                if cand_ts > 0 and ts_age <= 5.0 and not cand_stale:
                    pend.pop("ts", None)
                    pend.pop("ts_mono", None)
                    pend.pop("price", None)
                    pend.pop("price_mono", None)
                    pend.pop("stale_touched", None)
                    pend.pop("stale_ts_mono", None)
                    changed = self._commit_trade_locked(
                        symbol,
                        float(price),
                        trade_ts=cand_ts,
                        source="tick",
                        md_type=md_type,
                        delayed=delayed,
                    )
                    if changed:
                        pend["committed_price"] = float(price)
                        pend["committed_ts"] = cand_ts
                elif pend.get("stale_ts_mono") and (now_mono - float(pend.get("stale_ts_mono") or 0.0)) <= 5.0:
                    pend.pop("stale_ts_mono", None)
                    pend.pop("price", None)
                    pend.pop("price_mono", None)
                    pend.pop("committed_price", None)
                    pend.pop("committed_ts", None)
                else:
                    pend["price"] = float(price)
                    pend["price_mono"] = now_mono
                    pend["price_md"] = int(md_type or 0)
                    pend.pop("stale_touched", None)
                    pend.pop("ts", None)
                    pend.pop("ts_mono", None)
                    pend.pop("committed_price", None)
                    pend.pop("committed_ts", None)
                    changed = self._commit_trade_locked(
                        symbol,
                        float(price),
                        trade_ts=0,
                        source="tick_unverified",
                        md_type=md_type,
                        delayed=delayed,
                    )
            else:
                last = prev.last if prev else 0.0
                bid = prev.bid if prev else 0.0
                ask = prev.ask if prev else 0.0
                close = prev.close if prev else 0.0
                opened = prev.open if prev else 0.0
                high = prev.high if prev else 0.0
                low = prev.low if prev else 0.0
                con_id = prev.con_id if prev else 0
                close_ts = self._preserve_close_ts(prev)
                if tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0:
                    bid = price
                    b_mds = getattr(self, "_bid_md_by_sym", None)
                    if b_mds is None:
                        b_mds = {}
                        self._bid_md_by_sym = b_mds
                    b_mds[symbol] = 3 if tick_type == TICK_DELAYED_BID else md_type
                    changed = True
                elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
                    ask = price
                    a_mds = getattr(self, "_ask_md_by_sym", None)
                    if a_mds is None:
                        a_mds = {}
                        self._ask_md_by_sym = a_mds
                    a_mds[symbol] = 3 if tick_type == TICK_DELAYED_ASK else md_type
                    changed = True
                elif tick_type in (TICK_CLOSE, TICK_DELAYED_CLOSE) and price > 0:
                    old_close = float(prev.close) if prev is not None else 0.0
                    old_cts = int(getattr(prev, "close_ts", 0) or 0) if prev is not None else 0
                    same_close = prev is not None and abs(old_close - float(price)) < 1e-9 and old_cts > 0
                    now_ts = int(datetime.now(timezone.utc).timestamp())
                    if not same_close and old_close > 0:
                        from ibkr_engine.clock import ET
                        from ibkr_engine.us_session import completed_rth_date, equity_trade_date, rth_close_dt

                        now_et_dt = datetime.fromtimestamp(now_ts, tz=timezone.utc).astimezone(ET)
                        done_d = completed_rth_date(now_et_dt)
                        done_day_str = done_d.isoformat() if done_d else equity_trade_date(now_et_dt).isoformat()
                        close_gate = rth_close_dt(done_day_str)
                        meta_map = getattr(self, "_session_marks_meta", None)
                        old_pib = meta_map.get(symbol, {}).get("prev_ib_close") if isinstance(meta_map, dict) else None
                        old_pib_day = str(old_pib[2] or "") if isinstance(old_pib, (tuple, list)) and len(old_pib) >= 3 else ""
                        if old_cts <= 0 or (
                            close_gate is not None
                            and now_ts >= int(close_gate.timestamp())
                            and (old_cts < int(close_gate.timestamp()) or old_pib_day != done_day_str)
                        ):
                            if meta_map is None:
                                meta_map = {}
                                self._session_marks_meta = meta_map
                            old_c_mds = getattr(self, "_close_md_by_sym", None) or {}
                            old_c_md = int(old_c_mds.get(symbol, prev.market_data_type if prev else 0) or 0)
                            sym_meta = meta_map.setdefault(symbol, {})
                            sym_meta["prev_ib_close"] = (old_close, old_cts, done_day_str)
                            sym_meta["prev_ib_close_md"] = old_c_md
                    close = price
                    close_ts = old_cts if same_close else now_ts
                    c_mds = getattr(self, "_close_md_by_sym", None)
                    if c_mds is None:
                        c_mds = {}
                        self._close_md_by_sym = c_mds
                    c_mds[symbol] = 3 if tick_type == TICK_DELAYED_CLOSE else md_type
                    changed = not same_close
                elif tick_type in (TICK_OPEN, TICK_DELAYED_OPEN) and price > 0:
                    opened = price
                    changed = True
                elif tick_type in (TICK_HIGH, TICK_DELAYED_HIGH) and price > 0:
                    high = price
                    changed = True
                elif tick_type in (TICK_LOW, TICK_DELAYED_LOW) and price > 0:
                    low = price
                    changed = True
                if changed or prev is None:
                    base = prev or Quote(symbol, con_id, 0.0)
                    trade_mds = getattr(self, "_trade_md_by_sym", None) or {}
                    bid_mds = getattr(self, "_bid_md_by_sym", None) or {}
                    ask_mds = getattr(self, "_ask_md_by_sym", None) or {}
                    close_mds = getattr(self, "_close_md_by_sym", None) or {}
                    t_md = int(trade_mds.get(symbol, prev.market_data_type if prev else 0) or 0)
                    b_md = int(bid_mds.get(symbol, prev.market_data_type if prev else 0) or 0)
                    a_md = int(ask_mds.get(symbol, prev.market_data_type if prev else 0) or 0)
                    c_md = int(close_mds.get(symbol, prev.market_data_type if prev else 0) or 0)
                    non_live_trade = last > 0 and t_md in (2, 3, 4) and md_type == 1
                    non_live_bbo = last <= 0 and ((bid > 0 and b_md in (2, 3, 4)) or (ask > 0 and a_md in (2, 3, 4))) and md_type == 1
                    non_live_close = last <= 0 and bid <= 0 and ask <= 0 and close > 0 and c_md in (3, 4) and md_type == 1
                    eff_md = (
                        t_md
                        if non_live_trade
                        else (
                            (b_md if (bid > 0 and b_md in (3, 4)) else (a_md if (ask > 0 and a_md in (3, 4)) else (b_md or a_md)))
                            if non_live_bbo
                            else (c_md if non_live_close else md_type)
                        )
                    )
                    eff_d = (eff_md in (3, 4)) if (non_live_trade or non_live_bbo or non_live_close) else delayed
                    received = datetime.now(timezone.utc)
                    if tick_type in (TICK_BID, TICK_ASK) and price > 0:
                        if getattr(self, "_bbo_ts", None) is None:
                            self._bbo_ts = {}
                        self._bbo_ts[symbol] = received
                    bid_ts, ask_ts = base.bid_ts, base.ask_ts
                    if tick_type in (TICK_BID, TICK_DELAYED_BID):
                        bid_ts = int(received.timestamp()) if tick_type == TICK_BID and md_type == 1 and price > 0 else 0
                    if tick_type in (TICK_ASK, TICK_DELAYED_ASK):
                        ask_ts = int(received.timestamp()) if tick_type == TICK_ASK and md_type == 1 and price > 0 else 0
                    self._quotes[symbol] = replace(
                        base,
                        symbol=symbol,
                        con_id=con_id or base.con_id,
                        last=last,
                        bid=bid,
                        ask=ask,
                        close=close,
                        close_ts=close_ts,
                        open=opened,
                        high=high,
                        low=low,
                        bid_ts=bid_ts,
                        ask_ts=ask_ts,
                        ts=received,
                        delayed=eff_d,
                        market_data_type=eff_md,
                    )
                    changed = True
            if changed:
                self._revalue_positions_locked()
        if changed:
            self._notify_market_dirty()

    def _on_tick_string(self, req_id: int, tick_type: int, value: Any) -> None:
        tt = int(tick_type)
        if tt not in (TICK_LAST_TIMESTAMP, TICK_DELAYED_LAST_TIMESTAMP):
            return
        ts_sec = parse_unix_ts_sec(value)
        delayed_tick = tt == TICK_DELAYED_LAST_TIMESTAMP
        if ts_sec <= 0:
            if str(value or "").strip():
                with self._lock:
                    gen = int(getattr(self, "_connect_gen", 0) or 0)
                    pending = getattr(self, "_req_trade_pending", None)
                    if pending is None:
                        pending = {}
                        self._req_trade_pending = pending
                    pend = pending.setdefault((gen, int(req_id), delayed_tick), {})
                    had_px = float(pend.pop("price", 0.0) or 0.0) > 0
                    pend.pop("price_mono", None)
                    pend.pop("price_md", None)
                    if not had_px:
                        pend["stale_ts_mono"] = time.monotonic()
            return
        changed = False
        with self._lock:
            is_ovn = int(req_id) in self._overnight_req
            symbol = (self._overnight_req.get(int(req_id)) if is_ovn else self._req_symbols.get(int(req_id))) or ""
            if not symbol:
                return
            prev = (self._overnight_quotes if is_ovn else self._quotes).get(symbol)
            md_type, delayed = self._resolve_req_md_locked(int(req_id), prev, delayed_tick)
            gen = int(getattr(self, "_connect_gen", 0) or 0)
            pending = getattr(self, "_req_trade_pending", None)
            if pending is None:
                pending = {}
                self._req_trade_pending = pending
            pend = pending.setdefault((gen, int(req_id), delayed_tick), {})
            now_mono = time.monotonic()
            prev_ts = int(getattr(prev, "last_ts", 0) or 0)
            commit_map = getattr(self, "_ovn_commit_gen" if is_ovn else "_quote_commit_gen", None) or {}
            prev_gen = int(commit_map.get(symbol, -1))
            stale_against_committed = (
                prev is not None and prev.last > 0 and prev_gen == gen and prev_ts > 0 and ts_sec < prev_ts
            )
            if stale_against_committed:
                had_px = float(pend.pop("price", 0.0) or 0.0) > 0
                pend.pop("price_mono", None)
                pend.pop("price_md", None)
                pend.pop("stale_touched", None)
                valid_pts = int(pend.get("ts") or 0) > prev_ts and (now_mono - float(pend.get("ts_mono") or 0.0)) <= 5.0
                if not had_px and not valid_pts:
                    pend["stale_ts_mono"] = now_mono
                return
            pend_px = float(pend.pop("price", 0.0) or 0.0)
            px_age = now_mono - float(pend.pop("price_mono", 0.0) or 0.0)
            pend.pop("stale_touched", None)
            if pend_px > 0 and px_age <= 5.0:
                pend.pop("ts", None)
                pend.pop("ts_mono", None)
                pend.pop("stale_ts_mono", None)
                if is_ovn:
                    changed = self._commit_overnight_trade_locked(symbol, int(req_id), pend_px, ts_sec, md_type, delayed)
                else:
                    changed = self._commit_trade_locked(
                        symbol,
                        pend_px,
                        trade_ts=ts_sec,
                        source="tick",
                        md_type=md_type,
                        delayed=delayed,
                    )
                if changed:
                    pend["committed_price"] = pend_px
                    pend["committed_ts"] = ts_sec
            elif not stale_against_committed:
                committed_px = float(pend.get("committed_price") or 0.0)
                committed_ts = int(pend.get("committed_ts") or 0)
                same_unadvanced = (
                    committed_px > 0
                    and prev is not None
                    and abs(float(prev.last) - committed_px) < 1e-9
                    and prev_ts == committed_ts
                    and ts_sec > prev_ts
                )
                if same_unadvanced:
                    if is_ovn:
                        changed = self._commit_overnight_trade_locked(symbol, int(req_id), committed_px, ts_sec, md_type, delayed)
                    else:
                        changed = self._commit_trade_locked(
                            symbol,
                            committed_px,
                            trade_ts=ts_sec,
                            source="tick_same_px",
                            md_type=md_type,
                            delayed=delayed,
                        )
                    if changed:
                        pend["committed_ts"] = ts_sec
                        pend["ts"] = ts_sec
                        pend["ts_mono"] = now_mono
                        pend.pop("stale_ts_mono", None)
                elif ts_sec >= int(pend.get("ts") or 0):
                    pend["ts"] = ts_sec
                    pend["ts_mono"] = now_mono
                    pend.pop("stale_ts_mono", None)
            if changed:
                self._revalue_positions_locked()
        if changed:
            self._notify_market_dirty()

    def _commit_overnight_trade_locked(
        self, symbol: str, req_id: int, price: float, trade_ts: int, md_type: int, delayed: bool
    ) -> bool:
        if price <= 0 or not symbol or trade_ts <= 0:
            return False
        prev = self._overnight_quotes.get(symbol)
        gen = int(getattr(self, "_connect_gen", 0) or 0)
        commit_gens = getattr(self, "_ovn_commit_gen", None)
        if commit_gens is None:
            commit_gens = {}
            self._ovn_commit_gen = commit_gens
        prev_ts = int(getattr(prev, "last_ts", 0) or 0) if prev is not None else 0
        if prev is not None and prev.last > 0 and int(commit_gens.get(symbol, -1)) == gen and prev_ts > 0 and trade_ts < prev_ts:
            return False
        base = prev or Quote(symbol, 0, 0.0)
        self._overnight_quotes[symbol] = replace(
            base,
            symbol=symbol,
            last=float(price),
            last_ts=int(trade_ts),
            ts=datetime.now(timezone.utc),
            delayed=delayed,
            market_data_type=int(md_type or 0),
        )
        commit_gens[symbol] = gen
        self._stamp_session_locked(
            symbol, float(price), slot="overnight", req_id=req_id, trade_ts=int(trade_ts), md_type=int(md_type or 0), delayed=delayed
        )
        return True

    def _store_overnight_tick_locked(self, req_id: int, tick_type: int, price: float, delayed_tick: bool) -> None:
        """夜盘和 SMART 分开存。按真实 45/88 时间戳提交并归属交易日，严禁用收到时间伪造过时成交。"""
        symbol = self._overnight_req.get(req_id) or ""
        if not symbol:
            return
        prev = self._overnight_quotes.get(symbol)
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
            gen = int(getattr(self, "_connect_gen", 0) or 0)
            pending = getattr(self, "_req_trade_pending", None)
            if pending is None:
                pending = {}
                self._req_trade_pending = pending
            pend = pending.setdefault((gen, int(req_id), bool(delayed_tick)), {})
            now_mono = time.monotonic()
            cand_ts = int(pend.get("ts") or 0)
            ts_age = now_mono - float(pend.get("ts_mono") or 0.0)
            prev_ts = int(getattr(prev, "last_ts", 0) or 0) if prev is not None else 0
            commit_gens = getattr(self, "_ovn_commit_gen", None) or {}
            cand_stale = prev is not None and prev.last > 0 and int(commit_gens.get(symbol, -1)) == gen and prev_ts > 0 and cand_ts < prev_ts
            if cand_ts > 0 and ts_age <= 5.0 and not cand_stale:
                pend.pop("ts", None); pend.pop("ts_mono", None); pend.pop("price", None); pend.pop("price_mono", None); pend.pop("stale_touched", None); pend.pop("stale_ts_mono", None)
                if self._commit_overnight_trade_locked(symbol, int(req_id), float(price), cand_ts, int(md_type or 0), delayed):
                    pend["committed_price"] = float(price)
                    pend["committed_ts"] = cand_ts
            elif pend.get("stale_ts_mono") and (now_mono - float(pend.get("stale_ts_mono") or 0.0)) <= 5.0:
                pend.pop("stale_ts_mono", None); pend.pop("price", None); pend.pop("price_mono", None); pend.pop("committed_price", None); pend.pop("committed_ts", None)
            else:
                pend["price"] = float(price)
                pend["price_mono"] = now_mono
                pend["price_md"] = int(md_type or 0)
                pend.pop("stale_touched", None); pend.pop("ts", None); pend.pop("ts_mono", None); pend.pop("committed_price", None); pend.pop("committed_ts", None)
                if prev is None or int(prev.last_ts or 0) <= 0:
                    base = prev or Quote(symbol, 0, 0.0)
                    self._overnight_quotes[symbol] = replace(
                        base, symbol=symbol, last=float(price), last_ts=0, ts=datetime.now(timezone.utc), delayed=delayed, market_data_type=int(md_type or 0)
                    )
            return
        bid = price if (tick_type in (TICK_BID, TICK_DELAYED_BID) and price > 0) else (prev.bid if prev else 0.0)
        ask = price if (tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0) else (prev.ask if prev else 0.0)
        close = price if (tick_type in (TICK_CLOSE, TICK_DELAYED_CLOSE) and price > 0) else (prev.close if prev else 0.0)
        base = prev or Quote(symbol, 0, 0.0)
        self._overnight_quotes[symbol] = replace(
            base,
            symbol=symbol,
            bid=bid,
            ask=ask,
            close=close,
            ts=datetime.now(timezone.utc),
            delayed=delayed,
            market_data_type=int(md_type or 0),
        )

    def _on_snapshot_end(self, req_id: int) -> None:
        return

    def _day_open_qty_locked(self, con_id: int, qty: float) -> float:
        """当天第一次看见的数量。之后数量变小，就是减过仓。调用时已经拿着锁。"""
        from zoneinfo import ZoneInfo

        day = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        row = self._day_open_qty.get(int(con_id))
        if row is None or row[0] != day:
            self._day_open_qty[int(con_id)] = (day, float(qty))
            return float(qty)
        return float(row[1])

    def _stamp_session_locked(
        self,
        symbol: str,
        price: float,
        slot: str = "",
        req_id: int | None = None,
        trade_ts: int = 0,
        md_type: int = 0,
        delayed: bool = False,
    ) -> None:
        """按真实成交时间戳记录当前交易日与对应时段价（跨日与同槽位严格单调，绝不回滚）。"""
        del req_id
        if price <= 0 or not symbol:
            return
        from ibkr_engine.us_session import equity_trade_date, session_status

        ts_val = int(trade_ts or 0)
        if ts_val <= 0:
            return
        trade_dt = datetime.fromtimestamp(ts_val, tz=timezone.utc)
        t_day = equity_trade_date(trade_dt).isoformat()
        t_kind = str(session_status(trade_dt).get("kind") or "")
        derived_slot = {
            "pre": "pre",
            "rth": "rth",
            "post": "post",
            "overnight": "overnight",
            "weekend_24_7": "overnight",
            "early": "overnight",
        }.get(t_kind, "")
        eff_slot = slot or derived_slot

        meta_map = getattr(self, "_session_marks_meta", None)
        if meta_map is None:
            meta_map = {}
            self._session_marks_meta = meta_map
        meta = meta_map.setdefault(symbol, {})
        box = self._session_marks.setdefault(symbol, {})
        existing_day = str(meta.get("_day") or box.get("_day") or "")
        if not existing_day or t_day > existing_day:
            old_slots = meta.get("slots") if isinstance(meta.get("slots"), dict) else {}
            old_slot_md = meta.get("slot_md") if isinstance(meta.get("slot_md"), dict) else {}
            prev_slots: dict[str, tuple[float, int]] = {}
            prev_slot_md: dict[str, int] = {}
            for sk in ("pre", "rth", "post"):
                sv = old_slots.get(sk)
                if isinstance(sv, (tuple, list)) and len(sv) >= 2 and float(sv[0] or 0) > 0:
                    prev_slots[sk] = (float(sv[0]), int(sv[1] or 0))
                    prev_slot_md[sk] = int(old_slot_md.get(sk) or 0)
                elif box.get(sk) and float(box.get(sk) or 0) > 0:
                    prev_slots[sk] = (float(box[sk]), 0)
                    prev_slot_md[sk] = int(old_slot_md.get(sk) or 0)
            if existing_day and prev_slots:
                meta["prev_day"] = {"day": existing_day, "slots": prev_slots, "slot_md": prev_slot_md}
            old_rth = prev_slots.get("rth")
            if old_rth and existing_day:
                meta["prev_rth"] = {
                    "day": existing_day,
                    "price": float(old_rth[0]),
                    "ts": int(old_rth[1]),
                    "md_type": int(prev_slot_md.get("rth") or 0),
                }
            box.clear()
            box["_day"] = t_day
            meta["_day"] = t_day
            meta["slots"] = {}
            meta["slot_md"] = {}
        if t_day == str(meta.get("_day") or "") and eff_slot:
            slots = meta.setdefault("slots", {})
            prev_slot_ts = int((slots.get(eff_slot) or (0.0, 0))[1] or 0)
            if ts_val >= prev_slot_ts:
                slots[eff_slot] = (float(price), ts_val)
                meta.setdefault("slot_md", {})[eff_slot] = int(md_type or 0)
                box[eff_slot] = float(price)

        prev_lv = meta.get("last_verified")
        prev_lv_ts = int(prev_lv.get("ts") or 0) if isinstance(prev_lv, dict) else 0
        if ts_val >= prev_lv_ts:
            meta["last_verified"] = {
                "price": float(price),
                "ts": ts_val,
                "day": t_day,
                "slot": eff_slot,
                "kind": t_kind,
                "md_type": int(md_type or 0),
                "delayed": bool(delayed),
            }

    def _scrub_nonlive_marks_locked(self, symbol: str) -> None:
        """切到 live 行情时清掉冻结/延时写下的时段价、跨日 prev_day/prev_rth 与 last_verified，防列表残留伪 live。"""
        meta = getattr(self, "_session_marks_meta", {}).get(symbol)
        box = self._session_marks.get(symbol)
        if isinstance(meta, dict):
            slot_md = meta.get("slot_md") if isinstance(meta.get("slot_md"), dict) else {}
            slots = meta.get("slots") if isinstance(meta.get("slots"), dict) else {}
            for sk in [k for k, m in list(slot_md.items()) if int(m or 0) in (2, 3, 4)]:
                slots.pop(sk, None)
                slot_md.pop(sk, None)
                if isinstance(box, dict):
                    box.pop(sk, None)
            pd = meta.get("prev_day")
            if isinstance(pd, dict):
                pd_slots = pd.get("slots") if isinstance(pd.get("slots"), dict) else {}
                pd_smd = pd.get("slot_md") if isinstance(pd.get("slot_md"), dict) else {}
                for sk in [k for k, m in list(pd_smd.items()) if int(m or 0) in (2, 3, 4)]:
                    pd_slots.pop(sk, None)
                    pd_smd.pop(sk, None)
                if not pd_slots:
                    meta.pop("prev_day", None)
            pr = meta.get("prev_rth")
            if isinstance(pr, dict) and int(pr.get("md_type") or 0) in (2, 3, 4):
                meta.pop("prev_rth", None)
            lv = meta.get("last_verified")
            if isinstance(lv, dict) and int(lv.get("md_type") or 0) in (2, 3, 4):
                meta.pop("last_verified", None)
            if int(meta.get("prev_ib_close_md") or 0) in (2, 3, 4):
                meta.pop("prev_ib_close", None)
                meta.pop("prev_ib_close_md", None)

    def session_marks(self) -> dict[str, dict[str, float]]:
        with self._lock:
            return {symbol: dict(row) for symbol, row in self._session_marks.items()}

    def _preserve_close_ts(self, prev: Quote | None) -> int:
        close_ts = int(getattr(prev, "close_ts", 0) or 0) if prev is not None else 0
        if close_ts <= 0 and prev is not None and prev.close > 0 and prev.ts is not None:
            try:
                pt = prev.ts if prev.ts.tzinfo else prev.ts.replace(tzinfo=timezone.utc)
                close_ts = int(pt.timestamp())
            except Exception:
                close_ts = 0
        return close_ts

    def session_marks_detail(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            out: dict[str, dict[str, Any]] = {}
            for symbol, meta in getattr(self, "_session_marks_meta", {}).items():
                slots = meta.get("slots") or {}
                lv = meta.get("last_verified")
                pr = meta.get("prev_rth")
                pd = meta.get("prev_day")
                pd_out = None
                if isinstance(pd, dict):
                    pd_slots = pd.get("slots") or {}
                    pd_smd = pd.get("slot_md") or {}
                    pd_out = {
                        "day": str(pd.get("day") or ""),
                        "slots": {k: (float(v[0]), int(v[1])) for k, v in pd_slots.items() if isinstance(v, (tuple, list)) and len(v) >= 2},
                        "slot_md": {k: int(v or 0) for k, v in pd_smd.items()},
                    }
                pib = meta.get("prev_ib_close")
                out[symbol] = {
                    "_day": str(meta.get("_day") or ""),
                    "slots": {k: (float(v[0]), int(v[1])) for k, v in slots.items()},
                    "slot_md": {k: int(v or 0) for k, v in (meta.get("slot_md") or {}).items()},
                    "last_verified": dict(lv) if isinstance(lv, dict) else None,
                    "prev_rth": dict(pr) if isinstance(pr, dict) else None,
                    "prev_day": pd_out,
                    "prev_ib_close": (
                        (float(pib[0]), int(pib[1]), str(pib[2]))
                        if isinstance(pib, (tuple, list)) and len(pib) >= 3
                        else ((float(pib[0]), int(pib[1])) if isinstance(pib, (tuple, list)) and len(pib) >= 2 else None)
                    ),
                }
            return out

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
        delayed_tick = tick_type in (TICK_DELAYED_VOLUME, TICK_DELAYED_BID_SIZE, TICK_DELAYED_ASK_SIZE)
        with self._lock:
            symbol = self._req_symbols.get(req_id) or self._overnight_req.get(req_id) or ""
            if not symbol:
                return
            is_ovn = req_id in self._overnight_req
            if not is_ovn:
                self._degraded_mkt_reqs.discard(int(req_id))
            bucket = self._overnight_quotes if is_ovn else self._quotes
            prev = bucket.get(symbol)
            if prev is None:
                eff_md, eff_d = self._resolve_req_md_locked(req_id, None, delayed_tick)
                base = Quote(symbol, 0, 0.0, market_data_type=eff_md, delayed=eff_d)
            else:
                base = prev
            bucket[symbol] = replace(base, **{field: float(size), "close_ts": self._preserve_close_ts(prev), "ts": datetime.now(timezone.utc)})
        self._notify_market_dirty()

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
            if price > 0:
                self._degraded_mkt_reqs.discard(int(req_id))
            prev = self._quotes.get(symbol)
            now = datetime.now(timezone.utc)
            if prev is None:
                if iv is None:
                    return
                eff_md, eff_d = self._resolve_req_md_locked(req_id, None, False)
                self._quotes[symbol] = Quote(symbol, 0, 0.0, implied_vol=iv, ts=now, market_data_type=eff_md, delayed=eff_d)
                return
            self._quotes[symbol] = replace(prev, implied_vol=iv, close_ts=self._preserve_close_ts(prev), ts=now)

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
                if quote is not None and pos.price_source not in {"", "none", "portfolio"}:
                    self._positions[key] = self._copy_pos(
                        pos, market_price=0.0, market_value=0.0, unrealized_pnl=0.0, delayed=False, price_source="none"
                    )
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
            if getattr(self, "_positions_seen", None) is not None:
                self._positions_seen.add(key)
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
            self._notify_market_dirty(force=True)
            return
        if extra["sec_type"] == "OPT":
            self._maybe_subscribe_greeks(con_id, contract)
        self._sync_pnl_single()
        self._notify_market_dirty()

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

    def _on_option_greeks(
        self,
        req_id: int,
        delta: Any,
        gamma: Any,
        theta: Any,
        vega: Any,
        tick_type: int = 13,
    ) -> None:
        con_id = self._greeks_req.get(req_id)
        if not con_id:
            return
        is_model = int(tick_type) in (13, 83)
        d_v = _finite(delta)
        g_v = _finite(gamma)
        t_v = _finite(theta)
        v_v = _finite(vega)
        if d_v is None and g_v is None and t_v is None and v_v is None:
            return
        with self._lock:
            seen_model = getattr(self, "_greeks_model_seen", None)
            if not isinstance(seen_model, set):
                seen_model = set()
                self._greeks_model_seen = seen_model
            for key, pos in list(self._positions.items()):
                if pos.con_id != con_id:
                    continue
                if (not is_model) and (con_id in seen_model or pos.delta is not None):
                    break
                self._positions[key] = self._copy_pos(
                    pos,
                    delta=d_v if d_v is not None else pos.delta,
                    gamma=g_v if g_v is not None else pos.gamma,
                    theta=t_v if t_v is not None else pos.theta,
                    vega=v_v if v_v is not None else pos.vega,
                )
                if is_model:
                    seen_model.add(con_id)
                break

    def _on_position_end(self) -> None:
        """盈透只报现在还有的持仓：断线期间平掉的不会补报 0，这轮没报到的就删掉。"""
        with self._lock:
            seen, self._positions_seen = self._positions_seen, None
            gone = [] if seen is None else [k for k in self._positions if k not in seen]
            for key in gone:
                self._positions.pop(key, None)
        if gone:
            log.info("重连后有 %d 个持仓盈透没再报到，已从持仓里去掉", len(gone))
            self._sync_pnl_single()
            self._notify_market_dirty(force=True)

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
            if getattr(self, "_positions_seen", None) is not None:
                self._positions_seen.add(key)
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
        self._notify_market_dirty()
