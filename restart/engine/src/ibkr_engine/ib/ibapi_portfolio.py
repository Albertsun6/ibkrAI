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
        delayed = md_type in (3, 4)
        notify = False
        with self._lock:
            self._md_by_req[int(req_id)] = md_type
            if req_id in self._overnight_req:
                symbol = self._overnight_req[req_id]
                prev = self._overnight_quotes.get(symbol)
                if prev is not None:
                    self._overnight_quotes[symbol] = replace(prev, delayed=delayed, market_data_type=md_type)
                return
            opt_slot, _opt_right = self._opt_slot_for_req_locked(int(req_id))
            if opt_slot is not None:
                opt_slot["md_type"] = md_type
                if delayed:
                    opt_slot["delayed"] = True
                notify = True
            else:
                self._mkt_data_type = md_type
        if notify:
            self._notify_market_dirty()
            os_entry = getattr(self, "_opt_oneshot_by_req", {}).get(int(req_id))
            if os_entry is not None:
                os_entry["slot"]["md_type"] = md_type
                if delayed:
                    os_entry["slot"]["delayed"] = True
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
        self._notify_market_dirty()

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
                if tick_type == TICK_BID:
                    bbo_map = getattr(self, "_bbo_ts", None)
                    if bbo_map is None:
                        bbo_map = {}
                        self._bbo_ts = bbo_map
                    bbo_map[symbol] = datetime.now(timezone.utc)
            elif tick_type in (TICK_ASK, TICK_DELAYED_ASK) and price > 0:
                ask = price
                if tick_type == TICK_ASK:
                    bbo_map = getattr(self, "_bbo_ts", None)
                    if bbo_map is None:
                        bbo_map = {}
                        self._bbo_ts = bbo_map
                    bbo_map[symbol] = datetime.now(timezone.utc)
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
        self._notify_market_dirty()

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
        from ibkr_engine.us_session import equity_trade_date, session_status

        now_utc = datetime.now(timezone.utc)
        day = equity_trade_date(now_utc).isoformat()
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
        self._notify_market_dirty()
