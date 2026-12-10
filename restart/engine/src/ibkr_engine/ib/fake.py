"""测试用假 IB 客户端。不连网、不报单。placeOrder 仍抛错。"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.ib.readonly import evaluate_readonly
from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.models import (
    AccountPnL,
    ObservedExecution,
    ObservedOrder,
    Position,
    Quote,
    ReadOnlyStatus,
    mask_account,
)


class FakeBroker:
    def __init__(
        self,
        *,
        quotes: list[Quote] | None = None,
        positions: list[Position] | None = None,
        open_orders: list[ObservedOrder] | None = None,
        executions: list[ObservedExecution] | None = None,
        pnl: AccountPnL | None = None,
        accounts: list[str] | None = None,
        readonly_confirmed: bool = False,
        capability_requested: bool = True,
    ) -> None:
        self._quotes = list(quotes or [])
        self._positions = list(positions or [])
        self._open_orders = list(open_orders or [])
        self._completed_orders: list[ObservedOrder] = []
        self._order_observer: Any = None
        self._executions = list(executions or [])
        self._requested_execs: set[str] = set()
        self._pnl = pnl or AccountPnL(0.0, 0.0, 0.0, 0.0)
        self._account_extra: dict = {}
        self._accounts = list(accounts or ["U00000000"])
        self._connected = False
        self._fail_connect = False
        self._heartbeat_ok = True
        self._readonly_confirmed = readonly_confirmed
        self._capability_requested = capability_requested
        self._subscribed: list[ContractSpec] = []
        self.refresh_calls = 0
        # 个股详情页（#52）假数据：symbol -> detail_state 字典。没设的代码返回空状态。
        self._detail: dict[str, dict] = {}
        self.detail_wanted: list[str] = []
        self._detail_lines: set[str] = set()
        self._contract_choices: dict[str, list[dict]] = {}
        self._option_chains: dict[str, dict] = {}
        self._option_contracts: dict[tuple[str, str, float, str], dict] = {}
        self._option_contracts_by_con: dict[int, dict] = {}
        self._option_multi_contracts: dict[tuple[str, str, float, str], list[dict]] = {}
        self._option_quotes: dict[tuple[str, str], dict] = {}
        self._market_rules: dict[int, list[tuple[float, float]]] = {}
        self._option_pool_cancels: list[int] = []
        self._opt_pool_owner: str = ""
        self._opt_pool_sub_calls: list[dict] = []
        self._opt_single_sub_calls: list[dict] = []
        self._search_catalog: list[dict] = []
        self._scanner_results: dict[str, list[str]] = {}
        self.scanner_calls: list[dict] = []
        self.reconcile_calls = 0
        self.open_order_refresh_calls = 0
        self.completed_order_refresh_calls = 0
        self._last_foreign_order_at = ""
        self.connect_calls = 0
        self.disconnect_calls = 0
        self.watchlist_md_calls: list[dict] = []
        self._watch_active = False
        self._watch_symbols: list[str] = []
        self.desk_md_calls: list[dict] = []
        self._desk_active = False
        self._desk_symbols: list[str] = []
        self._desk_indices = False
        self._desk_book = ""
        self._book_ticks_by_sym: dict[str, list[dict]] = {}
        self._book_reason_by_sym: dict[str, str] = {}
        self._stats = {
            "per_method_total": {},
            "per_method_last_minute": {},
            "per_sec_budget": 40,
            "per_min_budget": 120,
            "msgs_last_second": 0,
            "msgs_last_minute": 0,
            "skip_snapshots": False,
            "error_counts": {},
            "alarms": [],
        }

    def fail_next_connect(self) -> None:
        self._fail_connect = True

    def set_quotes(self, quotes: list[Quote]) -> None:
        self._quotes = list(quotes)

    def set_contract_choices(self, symbol: str, rows: list[dict]) -> None:
        self._contract_choices[(symbol or "").upper()] = list(rows)

    def set_search_catalog(self, rows: list[dict]) -> None:
        """测试里的 Gateway 符号搜索结果。按代码或公司名子串匹配。"""
        self._search_catalog = [dict(row) for row in rows or [] if isinstance(row, dict)]

    def search_contracts(self, pattern: str) -> dict:
        if not self._connected:
            return {"rows": [], "error": "disconnected"}
        needle = str(pattern or "").strip().lower()
        if not needle:
            return {"rows": [], "error": ""}
        rows = []
        for row in self._search_catalog:
            symbol = str(row.get("symbol") or "").lower()
            long_name = str(row.get("long_name") or row.get("description") or "").lower()
            name = str(row.get("name") or "").lower()
            if symbol.startswith(needle) or needle in long_name or needle in name:
                rows.append(dict(row))
        return {"rows": rows, "error": ""}

    def ensure_quote(self, symbol: str, con_id: int = 0, timeout: float = 2.0):
        for quote in self._quotes:
            if con_id and int(quote.con_id or 0) == int(con_id):
                return quote
            if quote.symbol == symbol:
                return quote
        return None

    def contract_choices(self, symbol: str) -> dict:
        """测试用。没单独设置时，用已有行情里的合约号，当成唯一结果。"""
        sym = (symbol or "").upper()
        if sym in self._contract_choices:
            return {"rows": list(self._contract_choices[sym]), "error": ""}
        rows = []
        seen: set[int] = set()
        for quote in self._quotes:
            if str(quote.symbol).upper() != sym or not quote.con_id or quote.con_id in seen:
                continue
            seen.add(int(quote.con_id))
            rows.append(
                {
                    "con_id": int(quote.con_id),
                    "symbol": quote.symbol,
                    "long_name": quote.symbol,
                    "primary_exchange": "NASDAQ",
                    "currency": "USD",
                    "min_tick": 0.01,
                }
            )
        return {"rows": rows, "error": ""}

    def set_positions(self, positions: list[Position]) -> None:
        self._positions = list(positions)

    def set_pnl(self, pnl: AccountPnL) -> None:
        self._pnl = pnl

    def set_order_observer(self, fn: Any) -> None:
        self._order_observer = fn

    def inject_open_order(self, order: ObservedOrder) -> None:
        def _same(old: ObservedOrder) -> bool:
            if int(getattr(order, "perm_id", 0) or 0) > 0:
                return int(getattr(old, "perm_id", 0) or 0) == int(order.perm_id)
            if int(order.ib_order_id or 0) == 0:
                return (
                    int(old.ib_order_id or 0) == 0
                    and int(getattr(old, "perm_id", 0) or 0) == 0
                    and int(getattr(old, "client_id", 0) or 0) == int(getattr(order, "client_id", 0) or 0)
                )
            return int(old.ib_order_id or 0) == int(order.ib_order_id) and int(getattr(old, "perm_id", 0) or 0) == int(
                getattr(order, "perm_id", 0) or 0
            )

        prev = next((old for old in self._open_orders if _same(old)), None)
        self._open_orders = [old for old in self._open_orders if not _same(old)]
        self._open_orders.append(order)
        if callable(self._order_observer):
            self._order_observer("delta", prev, order, False)

    def inject_completed_order(self, order: ObservedOrder) -> None:
        def _same(old: ObservedOrder) -> bool:
            if int(getattr(order, "perm_id", 0) or 0) > 0:
                return int(getattr(old, "perm_id", 0) or 0) == int(order.perm_id)
            return int(old.ib_order_id or 0) == int(order.ib_order_id or 0) and int(getattr(old, "client_id", 0) or 0) == int(
                getattr(order, "client_id", 0) or 0
            )

        self._completed_orders = [old for old in self._completed_orders if not _same(old)]
        self._completed_orders.append(order)
        if callable(self._order_observer):
            self._order_observer("completed", None, order, False)

    def inject_execution(self, execution: ObservedExecution) -> None:
        self._executions = [e for e in self._executions if e.exec_id != execution.exec_id]
        self._executions.append(execution)

    def mark_execution_from_request(self, exec_id: str) -> None:
        self._requested_execs.add(str(exec_id))

    def execution_from_request(self, exec_id: str) -> bool:
        return str(exec_id) in self._requested_execs

    def drop_open_order(self, ib_order_id: int) -> None:
        vanished = [o for o in self._open_orders if o.ib_order_id == ib_order_id]
        self._open_orders = [o for o in self._open_orders if o.ib_order_id != ib_order_id]
        if callable(self._order_observer) and vanished:
            self._order_observer("vanished", vanished, None, False)

    def set_readonly(self, *, confirmed: bool, capability_requested: bool = True) -> None:
        self._readonly_confirmed = confirmed
        self._capability_requested = capability_requested

    def placeOrder(self, *args, **kwargs) -> None:
        raise OrderSubmitForbidden("placeOrder")

    def connect(self) -> ReadOnlyStatus:
        self.connect_calls += 1
        if self._fail_connect:
            self._fail_connect = False
            self._connected = False
            raise ConnectionError("假客户端按测试要求拒绝连接")
        self._connected = True
        return self.readonly_status()

    def disconnect(self) -> None:
        self.disconnect_calls += 1
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def quotes(self) -> list[Quote]:
        return list(self._quotes)

    def positions(self) -> list[Position]:
        return list(self._positions)

    def open_orders(self) -> list[ObservedOrder]:
        return list(self._open_orders)

    def completed_orders(self) -> list[ObservedOrder]:
        return list(self._completed_orders)

    def request_completed_orders(self, now: float | None = None, force: bool = False) -> bool:
        if not self._connected:
            return False
        self.completed_order_refresh_calls += 1
        return True

    def executions(self) -> list[ObservedExecution]:
        return list(self._executions)

    def pnl(self) -> AccountPnL:
        return self._pnl

    def account_extra(self) -> dict:
        return dict(self._account_extra)

    def set_account_extra(self, values: dict) -> None:
        self._account_extra = {str(key): value for key, value in dict(values).items()}

    def heartbeat(self) -> bool:
        return self._connected and self._heartbeat_ok

    def subscribe(self, contracts: list[ContractSpec]) -> None:
        self._subscribed = list(contracts)

    def set_desk_market_data(
        self, symbols: list[str], *, active: bool, indices: bool = False, book: str = ""
    ) -> None:
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper()
            if text and text not in cleaned:
                cleaned.append(text)
        self._desk_active = bool(active)
        self._desk_symbols = cleaned if active else []
        self._desk_indices = bool(indices)
        self._desk_book = str(book or "").strip().upper() if book else ""
        self.desk_md_calls.append(
            {
                "symbols": list(self._desk_symbols),
                "active": bool(active),
                "indices": bool(indices),
                "book": self._desk_book,
                "exchange": "SMART",
            }
        )

    def inject_book_ticks(self, symbol: str, ticks: list[dict], *, reason: str = "") -> None:
        sym = str(symbol or "").strip().upper()
        if not sym:
            return
        self._book_ticks_by_sym[sym] = [dict(t) for t in (ticks or [])]
        self._book_reason_by_sym[sym] = str(reason or "")

    def book_view(self, symbol: str = "") -> dict:
        target = str(symbol or self._desk_book or "").strip().upper()
        ticks = list(self._book_ticks_by_sym.get(target) or []) if target and target == self._desk_book else []
        reason = self._book_reason_by_sym.get(target, "") if target else ""
        return {
            "symbol": target,
            "available": bool(ticks),
            "pending": False,
            "reason": reason or ("" if ticks else "行情包未返回盘口"),
            "bids": [],
            "asks": [],
            "ticks": ticks,
        }

    def session_marks(self) -> dict:
        return {}

    def set_watchlist_market_data(self, symbols: list[str], *, active: bool, contracts: list | None = None) -> None:
        """测试里记下关注页要订的代码。交易所固定 SMART，不接受夜盘。"""
        cleaned: list[str] = []
        for raw in symbols or []:
            text = str(raw or "").strip().upper()
            if text and text not in cleaned:
                cleaned.append(text)
        kept: list[dict] = []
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
            kept.append({"symbol": sym, "con_id": con_id, "sec_type": str(item.get("sec_type") or "STK")})
        self._watch_active = bool(active)
        self._watch_symbols = cleaned if active else []
        self.watchlist_md_calls.append(
            {
                "symbols": list(self._watch_symbols),
                "active": bool(active),
                "exchange": "SMART",
                "contracts": kept if active else [],
            }
        )

    def request_refresh(self) -> None:
        self.refresh_calls += 1

    def reconcile(self, now: float | None = None, force: bool = False) -> None:
        self.reconcile_calls += 1

    def request_open_orders(self, now: float | None = None, force: bool = False) -> bool:
        self.open_order_refresh_calls += 1
        return True

    def last_foreign_order_at(self) -> str:
        return self._last_foreign_order_at

    def readonly_status(self) -> ReadOnlyStatus:
        return evaluate_readonly(
            capability_requested=self._capability_requested,
            confirmed=self._readonly_confirmed,
        )

    def managed_accounts_masked(self) -> list[str]:
        return [mask_account(a) for a in self._accounts]

    def request_stats(self) -> dict:
        return dict(self._stats)

    def ib_alarms(self) -> list:
        return list(self._stats.get("alarms") or [])

    def subscriptions_view(self) -> dict:
        return {
            "positions": False,
            "pnl_req_id": None,
            "account_summary_req_id": None,
            "account_summary_live": 0,
            "account_updates": False,
            "greeks": {},
            "mkt_data": {},
        }

    def account_ready(self) -> bool:
        return True

    def account_asof(self) -> str:
        return ""

    def connectivity_state(self) -> str:
        return "ok" if self._connected else "disconnected"

    def now_quote(self, symbol: str, last: float, con_id: int = 0) -> None:
        q = Quote(symbol=symbol, con_id=con_id, last=last, bid=last - 0.01, ask=last + 0.01, close=last, ts=datetime.now(timezone.utc))
        self._quotes = [x for x in self._quotes if x.symbol != symbol] + [q]

    # ---- 个股详情页（#52）----
    def set_detail(self, symbol: str, **fields) -> None:
        key = symbol.strip().upper().replace(".", " ")
        base = empty_detail_state(key)
        base.update(fields)
        self._detail[key] = base

    def detail_want(self, symbol: str, con_id: int = 0, chart: str = "day", use_rth: int = 1) -> None:
        self.detail_wanted.append(symbol)
        key = str(symbol or "").strip().upper().replace(".", " ")
        if key:
            self._detail_lines.add(key)

    def detail_release(self, symbol: str = "") -> int:
        """离开详情页或退出登录时，这只的行情线马上消失。空字符串表示全部。"""
        if symbol:
            key = str(symbol).strip().upper().replace(".", " ")
            had = key in self._detail_lines
            self._detail_lines.discard(key)
            return 1 if had else 0
        count = len(self._detail_lines)
        self._detail_lines.clear()
        return count

    def page_market_lines(self) -> dict:
        detail = len(self._detail_lines)
        watch = len(self._watch_symbols) if self._watch_active else 0
        picks = len(self._desk_symbols) if self._desk_active else 0
        return {"detail": detail, "watchlist": watch, "picks": picks, "page": detail + watch + picks}

    def detail_state(self, symbol: str) -> dict:
        key = symbol.strip().upper().replace(".", " ")
        return dict(self._detail.get(key) or empty_detail_state(key))

    # ---- 单腿期权链测试桩 ----
    def set_option_chain(
        self,
        symbol: str,
        *,
        expirations: list[str],
        strikes: list[float],
        underlying_con_id: int = 0,
        trading_class: str = "",
        multiplier: int = 100,
    ) -> None:
        sym = (symbol or "").upper()
        self._option_chains[sym] = {
            "symbol": sym,
            "underlying_con_id": int(underlying_con_id or 0),
            "trading_class": trading_class or sym,
            "multiplier": int(multiplier or 100),
            "expirations": sorted(str(e) for e in expirations),
            "strikes": sorted(float(s) for s in strikes),
            "error": "",
        }

    def option_chain_params(self, symbol: str, underlying_con_id: int = 0, timeout: float = 6.0) -> dict:
        if not self._connected:
            return {"expirations": [], "strikes": [], "error": "disconnected"}
        sym = (symbol or "").upper()
        hit = self._option_chains.get(sym)
        if hit is not None:
            return dict(hit)
        return {"symbol": sym, "expirations": [], "strikes": [], "error": "empty"}

    def set_option_contracts(self, rows: list[dict]) -> None:
        for row in rows:
            sym = str(row.get("symbol") or "").upper()
            exp = str(row.get("expiry") or "")
            strike = round(float(row.get("strike") or 0), 4)
            right = str(row.get("right") or "").upper()[:1]
            self._option_contracts[(sym, exp, strike, right)] = dict(row)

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
        if not self._connected:
            return {"ok": False, "error": "disconnected"}
        sym = (symbol or "").upper()
        exp = str(expiry or "").replace("-", "")
        r = str(right or "").upper()[:1]
        want_con = int(con_id or 0)
        key = (sym, exp, round(float(strike), 4), r)
        if want_con > 0 and want_con in self._option_contracts_by_con:
            matched = dict(self._option_contracts_by_con[want_con])
            if (
                str(matched.get("symbol") or sym).upper() == sym
                and str(matched.get("expiry") or exp).replace("-", "") == exp
                and abs(float(matched.get("strike") or strike) - float(strike)) <= 1e-4
                and str(matched.get("right") or r).upper()[:1] == r
            ):
                return {"ok": True, "contract": matched, "error": ""}
            return {"ok": False, "error": f"指定的期权合约 conId={want_con} 与 {sym} {exp} {strike:g}{r} 不匹配"}
        multi = self._option_multi_contracts.get(key) or []
        if multi and want_con <= 0:
            return {
                "ok": False,
                "ambiguous": True,
                "choices": [dict(c) for c in multi],
                "error": f"{sym} {exp} {strike:g}{r} 命中 {len(multi)} 个期权合约，请指定 conId / tradingClass",
            }
        if multi and want_con > 0:
            for item in multi:
                if int(item.get("con_id") or 0) == want_con:
                    return {"ok": True, "contract": dict(item), "error": ""}
            return {"ok": False, "error": f"指定的期权合约 conId={want_con} 与 {sym} {exp} {strike:g}{r} 不匹配"}
        hit = self._option_contracts.get(key)
        if hit is not None:
            if want_con > 0 and int(hit.get("con_id") or 0) not in (0, want_con):
                return {"ok": False, "error": f"指定的期权合约 conId={want_con} 与 {sym} {exp} {strike:g}{r} 不匹配"}
            return {"ok": True, "contract": dict(hit), "error": ""}
        chain = self._option_chains.get(sym)
        if chain and exp in chain["expirations"] and any(abs(s - float(strike)) < 1e-4 for s in chain["strikes"]):
            fake_con = abs(hash((sym, exp, round(float(strike), 2), r))) % 900_000_000 + 100_000_000
            return {
                "ok": True,
                "contract": {
                    "con_id": fake_con,
                    "symbol": sym,
                    "sec_type": "OPT",
                    "expiry": exp,
                    "strike": float(strike),
                    "right": r,
                    "multiplier": int(chain.get("multiplier") or 100),
                    "trading_class": str(chain.get("trading_class") or sym),
                    "local_symbol": f"{sym} {exp[2:]}{r}{int(round(float(strike) * 1000)):08d}",
                    "exchange": exchange or "SMART",
                    "currency": "USD",
                    "min_tick": 0.01,
                    "penny_pilot": True,
                    "market_rule_ids": [],
                    "smart_rule_id": 0,
                    "rule_by_exch": {},
                },
                "error": "",
            }
        return {"ok": False, "error": f"查不到 {sym} {exp} {strike:g}{r} 期权合约"}

    def set_option_quotes(self, symbol: str, expiry: str, rows: list[dict], *, md_type: int = 1) -> None:
        self._option_quotes[((symbol or "").upper(), str(expiry or "").replace("-", ""))] = {
            "rows": [dict(r) for r in rows],
            "md_type": int(md_type),
            "quote_at": datetime.now(timezone.utc).isoformat(),
        }

    def option_chain_quotes(
        self,
        symbol: str,
        expiry: str,
        strikes: list[float],
        timeout: float = 2.5,
        owner: str = "",
        takeover: bool = True,
        one_shot: bool = False,
        max_strikes: int = 16,
    ) -> dict:
        if not self._connected:
            return {"rows": [], "md_type": 0, "error": "disconnected"}
        owner_key = str(owner or "").strip()
        if not one_shot and owner_key and self._opt_pool_owner and self._opt_pool_owner != owner_key and not takeover:
            return {
                "rows": [],
                "md_type": 0,
                "owner_conflict": True,
                "owner": self._opt_pool_owner,
                "error": "期权链行情被主视图占用",
            }
        if not one_shot and owner_key and (takeover or not self._opt_pool_owner):
            self._opt_pool_owner = owner_key
        sym = (symbol or "").upper()
        exp = str(expiry or "").replace("-", "")
        cap = max(4, min(16, int(max_strikes or 16)))
        sliced = list(strikes or [])[:cap]
        self._opt_pool_sub_calls.append(
            {
                "symbol": sym,
                "expiry": exp,
                "strikes": [float(s) for s in sliced],
                "owner": owner_key,
                "takeover": bool(takeover),
                "one_shot": bool(one_shot),
            }
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        data = self._option_quotes.get((sym, exp))
        if data is not None:
            quote_ts = str(data.get("quote_at") or now_iso)
            want = {round(float(s), 4) for s in sliced} if sliced else None
            rows = []
            for r in data["rows"]:
                if want is not None and round(float(r.get("strike") or 0), 4) not in want:
                    continue
                item = dict(r)
                for sk in ("call", "put"):
                    if isinstance(item.get(sk), dict):
                        leg = dict(item[sk])
                        if leg.get("bid") and leg.get("ask"):
                            leg.setdefault("quote_status", "ok")
                            leg.setdefault("quote_at", quote_ts)
                        else:
                            leg.setdefault("quote_status", "none")
                            leg.setdefault("quote_at", "")
                        item[sk] = leg
                rows.append(item)
            return {
                "rows": rows,
                "md_type": data["md_type"],
                "owner": "" if one_shot else self._opt_pool_owner,
                "one_shot": bool(one_shot),
                "quote_at": quote_ts,
                "fetched_at": now_iso,
                "error": "",
            }
        return {
            "rows": [],
            "md_type": 1,
            "owner": "" if one_shot else self._opt_pool_owner,
            "one_shot": bool(one_shot),
            "fetched_at": now_iso,
            "error": "",
        }

    def release_option_chain_pool(self, owner: str = "") -> int:
        owner_key = str(owner or "").strip()
        if owner_key and self._opt_pool_owner and self._opt_pool_owner != owner_key:
            return 0
        self._opt_pool_owner = ""
        self._option_pool_cancels.append(1)
        return 1

    def option_single_quote(
        self,
        symbol: str,
        expiry: str,
        strike: float,
        right: str,
        *,
        con_id: int = 0,
        timeout: float = 1.2,
        one_shot: bool = False,
    ) -> dict:
        if not self._connected:
            return {"ok": False, "quote": {}, "md_type": 0, "error": "disconnected"}
        sym = (symbol or "").upper()
        exp = str(expiry or "").replace("-", "")
        r = "P" if str(right or "").upper().startswith("P") else "C"
        st = float(strike or 0.0)
        self._opt_single_sub_calls.append(
            {
                "symbol": sym,
                "expiry": exp,
                "strike": st,
                "right": r,
                "con_id": int(con_id or 0),
                "one_shot": bool(one_shot),
            }
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        data = self._option_quotes.get((sym, exp))
        if data is None:
            return {"ok": False, "quote": {}, "md_type": 0, "fetched_at": now_iso, "error": "no quote"}
        prefix = "call" if r == "C" else "put"
        for row in data.get("rows") or []:
            if abs(float(row.get("strike") or 0) - st) < 1e-4:
                leg = dict(row.get(prefix) or {})
                bid = float(leg.get("bid") if "bid" in leg else row.get(f"{prefix}_bid") or 0.0)
                ask = float(leg.get("ask") if "ask" in leg else row.get(f"{prefix}_ask") or 0.0)
                last = float(leg.get("last") if "last" in leg else row.get(f"{prefix}_last") or 0.0)
                mid = round((bid + ask) / 2.0, 4) if bid > 0 and ask > 0 else 0.0
                md_type = int(leg.get("md_type") or data.get("md_type") or 1)
                q_status = "ok" if (bid > 0 and ask > 0) else ("partial" if (bid > 0 or ask > 0 or last > 0) else "none")
                q_at = str(leg.get("quote_at") or (now_iso if q_status != "none" else ""))
                slot = {
                    "con_id": int(con_id or leg.get("con_id") or row.get(f"{prefix}_con_id") or 0),
                    "bid": bid,
                    "ask": ask,
                    "last": last,
                    "mid": mid,
                    "iv": float(leg.get("iv") or row.get(f"{prefix}_iv") or 0.0),
                    "delta": float(leg.get("delta") or row.get(f"{prefix}_delta") or 0.0),
                    "gamma": float(leg.get("gamma") or row.get(f"{prefix}_gamma") or 0.0),
                    "theta": float(leg.get("theta") or row.get(f"{prefix}_theta") or 0.0),
                    "vega": float(leg.get("vega") or row.get(f"{prefix}_vega") or 0.0),
                    "volume": float(leg.get("volume") or row.get(f"{prefix}_volume") or 0.0),
                    "oi": float(leg.get("oi") or row.get(f"{prefix}_oi") or 0.0),
                    "md_type": md_type,
                    "delayed": md_type == 3,
                    "quote_at": q_at,
                    "quote_status": q_status,
                }
                return {
                    "ok": True,
                    "quote": slot,
                    "md_type": md_type,
                    "source": "oneshot" if one_shot else "single_pool",
                    "quote_at": q_at,
                    "quote_status": q_status,
                    "fetched_at": now_iso,
                    "error": "",
                }
        return {"ok": False, "quote": {}, "md_type": int(data.get("md_type") or 1), "fetched_at": now_iso, "error": "strike not found"}

    def market_rule_increments(self, rule_id: int, timeout: float = 3.0) -> list[tuple[float, float]]:
        return list(self._market_rules.get(int(rule_id), []))

    def what_if_states(self, order_id: int) -> dict[str, Any]:
        return {}

    def set_scanner_results(self, by_code: dict[str, list[str]]) -> None:
        self._scanner_results = {str(k).upper(): [str(s).upper() for s in (v or [])] for k, v in (by_code or {}).items()}

    def scanner_snapshot(
        self,
        scan_codes: list[str] | tuple[str, ...] | None = None,
        *,
        min_mcap_usd: float = 10_000_000_000.0,
        above_price: float = 10.0,
        above_volume: int = 500_000,
        rows_per_scan: int = 50,
        timeout_sec: float = 3.0,
        cooldown_sec: float = 5.0,
    ) -> dict[str, Any]:
        from ibkr_engine.ib.ibapi_scanner import SCANNER_CHANNELS, SCANNER_LABELS

        if not self._connected:
            return {
                "ok": False,
                "status": "disconnected",
                "hits": {},
                "scans": {},
                "error": "IB Gateway 未连接",
                "scanned_at": "",
                "cached": False,
            }
        codes = [c for c in (scan_codes or [k for k, _ in SCANNER_CHANNELS]) if c in SCANNER_LABELS][:4]
        self.scanner_calls.append({"codes": codes, "min_mcap_usd": min_mcap_usd, "rows_per_scan": rows_per_scan})
        hits: dict[str, dict[str, Any]] = {}
        scans: dict[str, dict[str, Any]] = {}
        for code in codes:
            label = SCANNER_LABELS[code]
            syms = list(self._scanner_results.get(code) or [])[: min(50, int(rows_per_scan))]
            scans[code] = {"label": label, "count": len(syms), "done": True, "error": ""}
            for idx, sym in enumerate(syms, start=1):
                slot = hits.setdefault(sym, {"tags": [], "ranks": {}, "company": ""})
                if label not in slot["tags"]:
                    slot["tags"].append(label)
                slot["ranks"][code] = idx
        return {
            "ok": True,
            "status": "ok",
            "hits": hits,
            "scans": scans,
            "error": "",
            "scanned_at": "2026-12-07 10:30:00 ET",
            "cached": False,
        }

    def inject_fake_tick_news(self, item: dict[str, Any], *, tier: str = "free", code: str = "BRFG") -> None:
        buf = getattr(self, "_fake_ib_news_queue", None)
        if buf is None:
            buf = []
            self._fake_ib_news_queue = buf
        self._fake_ib_news_tier = tier
        self._fake_ib_news_code = code
        buf.append(dict(item))

    def drain_ib_news(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        buf = list(getattr(self, "_fake_ib_news_queue", None) or [])
        self._fake_ib_news_queue = []
        tier = str(getattr(self, "_fake_ib_news_tier", "idle") or "idle")
        code = str(getattr(self, "_fake_ib_news_code", "") or "")
        return buf, {
            "tier": tier if self._connected else "idle",
            "active_codes": [code] if (self._connected and code) else [],
            "authorized_codes": [code] if code else [],
            "degraded": {},
            "dropped": 0,
        }


def empty_detail_state(symbol: str) -> dict:
    return {
        "symbol": symbol,
        "con_id": 0,
        "contract": {},
        "contract_fetched_at": "",
        "contract_loading": False,
        "contract_error": "",
        "bars": [],
        "bars_fetched_at": "",
        "bars_fresh": False,
        "bars_loading": False,
        "bars_error": "",
        "bars_wait_sec": 0,
        "chart_view": "",
        "chart_use_rth": 1,
        "chart_bars": [],
        "chart_fetched_at": "",
        "chart_fresh": False,
        "chart_loading": False,
        "chart_error": "",
        "chart_wait_sec": 0,
        "quote": {},
        "quote_at": "",
        "md_type": 0,
        "md_type_zh": "",
        "streaming": False,
        "stream_error": "",
    }


def fake_daily_bars(start_price: float, days: int = 252, end: date | None = None, seed: int = 7) -> list[dict]:
    """确定性的假日 K（只跳过周末），测试和截图用。"""
    end = end or date(2026, 10, 2)
    out: list[dict] = []
    day = end
    dates: list[date] = []
    while len(dates) < days:
        if day.weekday() < 5:
            dates.append(day)
        day -= timedelta(days=1)
    dates.reverse()
    price = float(start_price)
    for i, d in enumerate(dates):
        drift = math.sin((i + seed) / 9.0) * 0.012 + math.cos((i * 3 + seed) / 17.0) * 0.008 + 0.0006
        open_ = price
        close = max(0.5, price * (1 + drift))
        high = max(open_, close) * (1 + 0.004 + abs(math.sin(i + seed)) * 0.008)
        low = min(open_, close) * (1 - 0.004 - abs(math.cos(i * 2 + seed)) * 0.008)
        vol = 30_000_000 * (1 + 0.5 * abs(math.sin((i + seed) / 5.0)))
        out.append(
            {
                "date": d.isoformat(),
                "open": round(open_, 2),
                "high": round(high, 2),
                "low": round(low, 2),
                "close": round(close, 2),
                "volume": round(vol),
            }
        )
        price = close
    return out
