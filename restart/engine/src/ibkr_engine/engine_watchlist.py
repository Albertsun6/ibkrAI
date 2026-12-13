"""Engine 关注列表、桌面行情线预算与选股报价协作模块（只读行情与本地待确认草稿，绝不报单）。"""

from __future__ import annotations

import logging
import time
from typing import Any

from ibkr_engine.company_names import cached_company_names, display_company_name, lookup_company

log = logging.getLogger("ibkr_engine")
DESK_LEASE_TTL_SEC = 75.0


class EngineWatchlistMixin:
    def watchlist_search(self, query: str) -> dict:
        """代码或公司名 → Gateway 合约列表。未连接或超时不返回可写入的身份。"""
        from ibkr_engine.watchlist_search import (
            DISCONNECTED,
            LOCAL_LOOKUP_CAP,
            SEARCH_TIMEOUT,
            merge_search_rows,
        )

        text = " ".join(str(query or "").split())
        if len(text) > 40:
            text = text[:40]
        if not text:
            return {"ok": True, "query": "", "rows": []}
        if not self.broker.is_connected():
            return {"ok": False, "error": DISCONNECTED, "query": text, "rows": []}
        ib_rows: list = []
        ib_error = ""
        fn = getattr(self.broker, "search_contracts", None)
        if callable(fn):
            try:
                looked = fn(text)
            except Exception:
                log.exception("关注搜索失败")
                looked = {"rows": [], "error": "empty"}
            if isinstance(looked, dict):
                ib_error = str(looked.get("error") or "")
                ib_rows = [row for row in (looked.get("rows") or []) if isinstance(row, dict)]
            elif looked:
                ib_rows = [row for row in looked if isinstance(row, dict)]
        if ib_error == "disconnected":
            return {"ok": False, "error": DISCONNECTED, "query": text, "rows": []}
        names = cached_company_names(self.cfg.company_names_path)
        extra = self._lookup_watch_candidates(text, names, ib_rows, limit=LOCAL_LOOKUP_CAP)
        rows = merge_search_rows(ib_rows, extra, names)
        if not rows and ib_error == "timeout":
            return {"ok": False, "error": SEARCH_TIMEOUT, "query": text, "rows": []}
        return {"ok": True, "query": text, "rows": rows}

    def watchlist_add(self, raw: str, *, con_id: int = 0, sec_type: str = "", auto_pick: bool = False) -> dict:
        from ibkr_engine.watchlist_panel import OPTION_ERROR, parse_watch_symbol
        from ibkr_engine.watchlist_search import DISCONNECTED, INVALID_CONTRACT, NEED_PICK, NOT_FOUND, is_us_equity

        symbol, err = parse_watch_symbol(raw)
        if err or not symbol:
            return {"ok": False, "error": err or "不是美股代码"}
        kind = str(sec_type or "STK").strip().upper()
        if kind != "STK":
            return {"ok": False, "error": OPTION_ERROR}
        try:
            wanted = int(con_id or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": INVALID_CONTRACT}
        if wanted < 0:
            return {"ok": False, "error": INVALID_CONTRACT}
        if not self.broker.is_connected():
            return {"ok": False, "error": DISCONNECTED}
        looked = self._chat_contracts(symbol)
        if str(looked.get("error") or "") == "disconnected":
            return {"ok": False, "error": DISCONNECTED}
        rows = []
        for row in looked.get("rows") or []:
            if not isinstance(row, dict) or not is_us_equity(row):
                continue
            try:
                cid = int(row.get("con_id") or 0)
            except (TypeError, ValueError):
                continue
            if cid <= 0:
                continue
            row_symbol, row_err = parse_watch_symbol(row.get("symbol") or symbol)
            if row_err or row_symbol != symbol:
                continue
            rows.append(row)
        if wanted:
            rows = [row for row in rows if int(row["con_id"]) == wanted]
            if len(rows) != 1:
                return {"ok": False, "error": INVALID_CONTRACT}
            picked = rows[0]
        elif len(rows) == 1:
            picked = rows[0]
        elif auto_pick and len(rows) > 1:
            ex_rank = {"NASDAQ": 0, "NYSE": 1, "ARCA": 2, "AMEX": 3, "BATS": 4, "IEX": 5}
            rows.sort(
                key=lambda r: (
                    ex_rank.get(str(r.get("primary_exchange") or "").strip().upper(), 99),
                    int(r.get("con_id") or 0),
                )
            )
            picked = rows[0]
        elif not rows:
            picked = None
            if auto_pick:
                for pos in self.broker.positions() or []:
                    if str(getattr(pos, "symbol", "") or "").strip().upper() == symbol and int(getattr(pos, "con_id", 0) or 0) > 0:
                        picked = {
                            "symbol": symbol,
                            "con_id": int(pos.con_id),
                            "primary_exchange": "",
                            "long_name": "",
                        }
                        break
            if picked is None:
                return {"ok": False, "error": NOT_FOUND}
        else:
            return {"ok": False, "error": NEED_PICK}
        contract = {
            "symbol": symbol,
            "sec_type": "STK",
            "con_id": int(picked["con_id"]),
            "primary_exchange": str(picked.get("primary_exchange") or ""),
            "long_name": str(picked.get("long_name") or ""),
        }
        result = self.watchlist.add_contract(contract, now=self.clock.now_utc())
        if result.get("ok"):
            self._sync_watchlist_quotes()
        result["watchlist"] = self.watchlist_public()
        return result

    def watchlist_remove(self, raw: str) -> dict:
        result = self.watchlist.remove(raw)
        if result.get("ok"):
            self._sync_watchlist_quotes()
        result["watchlist"] = self.watchlist_public()
        return result

    def watchlist_reorder(self, symbols: list) -> dict:
        result = self.watchlist.reorder(list(symbols or []))
        if result.get("ok"):
            result["watchlist"] = self.watchlist_public()
        return result

    def watchlist_toggle(self, raw: str) -> dict:
        symbol, err = self._watch_symbol(raw)
        if err or not symbol:
            return {"ok": False, "error": err or "不是美股代码"}
        if self.watchlist.contains(symbol):
            return self.watchlist_remove(symbol)
        return self.watchlist_add(symbol, auto_pick=True)

    def bind_ws_tab_probe(self, fn) -> None:
        self._ws_tab_probe = fn

    def _is_ws_tab_live(self, tab_id: str) -> bool:
        probe = getattr(self, "_ws_tab_probe", None)
        return bool(tab_id and callable(probe) and probe(tab_id))

    def _apply_desk_leases_state(self, leases: dict[str, dict[str, Any]]) -> None:
        live = list(leases.values())
        eff_active = any(v["active"] for v in live)
        eff_indices = any(v["indices"] for v in live)
        eff_symbols: list[str] = []
        if eff_active:
            for v in sorted(live, key=lambda item: float(item.get("first_ts") or item.get("ts") or 0.0)):
                for sym in v.get("symbols") or []:
                    if sym not in eff_symbols:
                        eff_symbols.append(sym)
                        if len(eff_symbols) >= 40:
                            break
                if len(eff_symbols) >= 40:
                    break
        book_candidates = [v for v in live if v.get("book")]
        eff_book = (
            str(max(book_candidates, key=lambda item: (float(item.get("book_ts") or 0.0), float(item.get("ts") or 0.0)))["book"])
            if book_candidates
            else ""
        )
        self._desk_picks_active = eff_active
        self._desk_symbols = eff_symbols
        self._desk_indices = eff_indices
        self._desk_book = eff_book
        fn = getattr(self.broker, "set_desk_market_data", None)
        if fn is not None:
            try:
                fn(
                    list(self._desk_symbols),
                    active=self._desk_picks_active,
                    indices=self._desk_indices,
                    book=self._desk_book,
                )
            except Exception:
                log.exception("选股页行情订阅失败")

    def prune_expired_leases(self) -> None:
        """定期清理超时失效的 HTTP 租约，避免僵尸页面永久占线；活跃 WS 标签页由连接与迟滞托管，不按 75s TTL 误删。"""
        now = time.monotonic()
        dleases: dict[str, dict[str, Any]] | None = getattr(self, "_desk_leases", None)
        if dleases:
            expired_d = [
                k
                for k, v in dleases.items()
                if now - float(v.get("ts") or 0.0) > DESK_LEASE_TTL_SEC and not self._is_ws_tab_live(k)
            ]
            if expired_d:
                for k in expired_d:
                    dleases.pop(k, None)
                self._apply_desk_leases_state(dleases)
        wleases: dict[str, float] | None = getattr(self, "_watchlist_leases", None)
        if wleases and any(
            now - float(ts or 0.0) > DESK_LEASE_TTL_SEC and not self._is_ws_tab_live(k)
            for k, ts in wleases.items()
        ):
            self._sync_watchlist_quotes()

    def set_desk_market_data(
        self,
        *,
        active: bool,
        symbols: list | None = None,
        indices: bool = False,
        book: str = "",
        tab_id: str = "",
        from_http: bool = False,
    ) -> dict:
        """选股页打开时订可见行。底栏指数单独开关。按 tab_id 租约合并多标签页，互不冲掉行情线与逐笔。"""
        from ibkr_engine.stock_detail import normalize_symbol

        cleaned: list[str] = []
        for raw in symbols or []:
            symbol = normalize_symbol(raw) or ""
            if symbol and symbol not in cleaned:
                cleaned.append(symbol)
        norm_book = (normalize_symbol(book) or "") if book else ""
        now = time.monotonic()
        tid = str(tab_id or "").strip()[:48] or "default"
        if from_http and not active and not indices and not norm_book:
            probe = getattr(self, "_ws_tab_probe", None)
            if callable(probe) and probe(tid):
                return {
                    "ok": True,
                    "active": bool(getattr(self, "_desk_picks_active", False)),
                    "indices": bool(getattr(self, "_desk_indices", False)),
                    "symbols": list(getattr(self, "_desk_symbols", [])),
                    "book": self.desk_book_view(norm_book or getattr(self, "_desk_book", "")),
                    "guarded": True,
                }
        leases: dict[str, dict[str, Any]] | None = getattr(self, "_desk_leases", None)
        if leases is None:
            leases = {}
            self._desk_leases = leases
        for k in [
            k
            for k, v in leases.items()
            if now - float(v.get("ts") or 0.0) > DESK_LEASE_TTL_SEC and not self._is_ws_tab_live(k)
        ]:
            leases.pop(k, None)
        if not active and not indices and not norm_book:
            leases.pop(tid, None)
        else:
            prev = leases.get(tid)
            prev_book = str((prev or {}).get("book") or "")
            first_ts = float((prev or {}).get("first_ts") or now)
            book_ts = float((prev or {}).get("book_ts") or now) if (prev and prev_book == norm_book and norm_book) else (now if norm_book else 0.0)
            leases[tid] = {
                "active": bool(active),
                "symbols": cleaned if active else [],
                "indices": bool(indices),
                "book": norm_book,
                "book_ts": book_ts,
                "first_ts": first_ts,
                "ts": now,
            }
        self._apply_desk_leases_state(leases)
        return {
            "ok": True,
            "active": self._desk_picks_active,
            "indices": self._desk_indices,
            "symbols": list(self._desk_symbols),
            "book": self.desk_book_view(norm_book or self._desk_book),
        }

    def _next_quote_ts_ms(self) -> int:
        now_ms = int(time.time() * 1000)
        prev = int(getattr(self, "_last_quote_ts_ms", 0) or 0)
        ts = now_ms if now_ms > prev else prev + 1
        self._last_quote_ts_ms = ts
        return ts

    def _is_quote_stream_stale(self, connected: bool) -> bool:
        if not connected:
            return True
        conn_fn = getattr(self.broker, "connectivity_state", None)
        if callable(conn_fn):
            try:
                state = str(conn_fn() or "ok")
                if state != "ok":
                    return True
            except Exception:
                pass
        return False

    def unified_display_quote(self, symbol: str) -> dict[str, Any] | None:
        """单只标的的全局统一报价口径，与 desk_quotes 100% 同源。"""
        from ibkr_engine.picks_market import (
            cached_bar_close,
            cached_close_on_date,
            cached_last_close_with_date,
            display_quote,
            lookup_marks,
        )
        from ibkr_engine.stock_detail import normalize_symbol
        from ibkr_engine.us_session import equity_trade_date, session_status

        sym = normalize_symbol(symbol) or ""
        if not sym:
            return None
        connected = bool(self.broker.is_connected())
        quotes = self._quotes_indexed()
        overnight = self._overnight_indexed()
        marks_fn = getattr(self.broker, "session_marks", None)
        marks_detail_fn = getattr(self.broker, "session_marks_detail", None)
        try:
            marks = marks_fn() if callable(marks_fn) else {}
        except Exception:
            marks = {}
        try:
            marks_detail = marks_detail_fn() if callable(marks_detail_fn) else {}
        except Exception:
            marks_detail = {}
        if not isinstance(marks, dict):
            marks = {}
        if not isinstance(marks_detail, dict):
            marks_detail = {}
        moment = self.clock.now_et()
        session = session_status(moment)
        stale = self._is_quote_stream_stale(connected)
        if stale:
            session = {**session, "stale": True}
        day = equity_trade_date(moment).isoformat()
        done_rth_day = str(session.get("completed_rth_date") or session.get("close_date") or "")
        prev_lookup_day = done_rth_day if (bool(session.get("closed")) and done_rth_day) else day
        bar_close, bar_date = cached_last_close_with_date(self.cfg.data_dir, sym)
        row = display_quote(
            symbol=sym,
            quote=quotes.get(sym),
            overnight=overnight.get(sym),
            session=session,
            marks=lookup_marks(marks, sym),
            bar_close=bar_close,
            bar_date=bar_date,
            marks_detail=lookup_marks(marks_detail, sym),
            completed_rth_close=cached_close_on_date(self.cfg.data_dir, sym, done_rth_day),
            prev_close=cached_bar_close(self.cfg.data_dir, sym, prev_lookup_day),
            bar_prev_close=cached_bar_close(self.cfg.data_dir, sym, bar_date) if bar_date else None,
            day=day,
            stale=stale,
        )
        row["quote_ts"] = self._next_quote_ts_ms()
        return row

    def desk_quotes(self, extra_symbols: list[str] | None = None, *, book_symbol: str | None = None) -> dict:
        """选股行和底栏指数。没有实时成交时严格校对已完成收盘与连接状态，严禁展示过期多日缓存。"""
        from ibkr_engine.picks_market import (
            INDEX_PROXIES,
            cached_bar_close,
            cached_close_on_date,
            cached_last_close_with_date,
            display_quote,
            index_rows,
            lookup_marks,
        )
        from ibkr_engine.stock_detail import normalize_symbol
        from ibkr_engine.us_session import equity_trade_date, session_status

        row_symbols: list[str] = list(self._desk_symbols)
        for raw in (extra_symbols or [])[:60]:
            sym = normalize_symbol(raw) or ""
            if sym and sym not in row_symbols:
                row_symbols.append(sym)
        symbols: list[str] = []
        for raw in row_symbols + [item[1] for item in INDEX_PROXIES]:
            if raw and raw not in symbols:
                symbols.append(raw)
        connected = bool(self.broker.is_connected())
        quotes = self._quotes_indexed()
        overnight = self._overnight_indexed()
        marks_fn = getattr(self.broker, "session_marks", None)
        marks_detail_fn = getattr(self.broker, "session_marks_detail", None)
        try:
            marks = marks_fn() if callable(marks_fn) else {}
        except Exception:
            marks = {}
        try:
            marks_detail = marks_detail_fn() if callable(marks_detail_fn) else {}
        except Exception:
            marks_detail = {}
        if not isinstance(marks, dict):
            marks = {}
        if not isinstance(marks_detail, dict):
            marks_detail = {}
        moment = self.clock.now_et()
        session = session_status(moment)
        stale = self._is_quote_stream_stale(connected)
        if stale:
            session = {**session, "stale": True}
        day = equity_trade_date(moment).isoformat()
        done_rth_day = str(session.get("completed_rth_date") or session.get("close_date") or "")
        prev_lookup_day = done_rth_day if (bool(session.get("closed")) and done_rth_day) else day
        quote_ts = self._next_quote_ts_ms()
        board: dict[str, dict] = {}
        for symbol in symbols:
            bar_close, bar_date = cached_last_close_with_date(self.cfg.data_dir, symbol)
            row = display_quote(
                symbol=symbol,
                quote=quotes.get(symbol),
                overnight=overnight.get(symbol),
                session=session,
                marks=lookup_marks(marks, symbol),
                bar_close=bar_close,
                bar_date=bar_date,
                marks_detail=lookup_marks(marks_detail, symbol),
                completed_rth_close=cached_close_on_date(self.cfg.data_dir, symbol, done_rth_day),
                prev_close=cached_bar_close(self.cfg.data_dir, symbol, prev_lookup_day),
                bar_prev_close=cached_bar_close(self.cfg.data_dir, symbol, bar_date) if bar_date else None,
                day=day,
                stale=stale,
            )
            row["quote_ts"] = quote_ts
            board[symbol] = row
        target_book = self._desk_book if book_symbol is None else str(book_symbol or "")
        return {
            "ok": True,
            "quote_ts": quote_ts,
            "session": session,
            "connected": connected,
            "stale": stale,
            "rows": [board[symbol] for symbol in row_symbols if symbol in board],
            "indices": index_rows(board, stale=stale),
            "book": self.desk_book_view(target_book),
        }

    def desk_book_view(self, symbol: str = "") -> dict:
        fn = getattr(self.broker, "book_view", None)
        if not callable(fn):
            return {"available": False, "reason": "行情包未返回盘口", "bids": [], "asks": [], "ticks": [], "pending": False}
        try:
            view = fn(symbol)
        except Exception:
            log.exception("盘口读取失败")
            return {"available": False, "reason": "盘口读取失败", "bids": [], "asks": [], "ticks": [], "pending": False}
        if not isinstance(view, dict):
            return {"available": False, "reason": "行情包未返回盘口", "bids": [], "asks": [], "ticks": [], "pending": False}
        view.setdefault("available", False)
        view.setdefault("bids", [])
        view.setdefault("asks", [])
        view.setdefault("ticks", [])
        return view

    def set_watchlist_page_active(self, active: bool, *, tab_id: str = "", from_http: bool = False) -> dict:
        """关注页打开时订 SMART。按 tab_id 合并多标签页租约，某标签页离开不误退另一标签页的关注流。不订夜盘。"""
        now = time.monotonic()
        tid = str(tab_id or "").strip()[:48] or "default"
        if from_http and not active:
            probe = getattr(self, "_ws_tab_probe", None)
            if callable(probe) and probe(tid):
                return {"ok": True, "active": bool(getattr(self, "_watchlist_page_active", False)), "guarded": True}
        leases: dict[str, float] | None = getattr(self, "_watchlist_leases", None)
        if leases is None:
            leases = {}
            self._watchlist_leases = leases
        for k in [
            k
            for k, ts in leases.items()
            if now - float(ts or 0.0) > DESK_LEASE_TTL_SEC and not self._is_ws_tab_live(k)
        ]:
            leases.pop(k, None)
        if active:
            leases[tid] = now
        else:
            leases.pop(tid, None)
        self._watchlist_page_active = bool(leases)
        self._sync_watchlist_quotes()
        return {"ok": True, "active": self._watchlist_page_active}

    def page_market_lines(self) -> dict:
        """页面自己订的行情线。持仓和策略宇宙的线不在这里。"""
        fn = getattr(self.broker, "page_market_lines", None)
        if not callable(fn):
            return {"detail": 0, "watchlist": 0, "picks": 0, "page": 0}
        raw = fn() or {}
        detail = int(raw.get("detail") or 0)
        watch = int(raw.get("watchlist") or 0)
        picks = int(raw.get("picks") or 0)
        return {"detail": detail, "watchlist": watch, "picks": picks, "page": detail + watch + picks}

    def release_detail_market_data(self, symbol: str = "") -> dict:
        """关掉个股页的行情线。symbol 为空则全部关掉。"""
        fn = getattr(self.broker, "detail_release", None)
        if callable(fn):
            fn(symbol)
        return self.page_market_lines()

    def release_page_market_data(self) -> dict:
        """退出登录或标签页关掉：关注页、选股页和个股页的行情线都退掉。"""
        leases = getattr(self, "_desk_leases", None)
        if isinstance(leases, dict):
            leases.clear()
        wleases = getattr(self, "_watchlist_leases", None)
        if isinstance(wleases, dict):
            wleases.clear()
        self.set_watchlist_page_active(False)
        self.set_desk_market_data(active=False, symbols=[], indices=False, book="")
        return self.release_detail_market_data("")

    def create_watchlist_draft(self, body: dict) -> dict:
        """关注页下单窗只写待确认草稿。不调用确认，不向 IB 报单。"""
        from ibkr_engine.order_policy import HOW_TO_PLACE_ZH, apply_order_policy
        from ibkr_engine.watchlist_panel import parse_watch_symbol

        body = body or {}
        symbol, err = parse_watch_symbol(body.get("symbol"))
        if err or not symbol:
            return {"ok": False, "error": err or "不是美股代码"}
        if not self.watchlist.contains(symbol):
            return {"ok": False, "error": "这只不在关注列表里"}
        side = str(body.get("side") or "").strip().upper()
        if side in {"买入"}:
            side = "BUY"
        if side in {"卖出"}:
            side = "SELL"
        if side not in {"BUY", "SELL"}:
            return {"ok": False, "error": "方向只能是买入或卖出"}
        order_type = str(body.get("order_type") or "LMT").strip().upper()
        if order_type in {"市价", "MKT"}:
            return {"ok": False, "error": "关注页草稿只收限价。市价不会生成草稿，也不会报单。"}
        if order_type not in {"LMT", "限价"}:
            return {"ok": False, "error": "关注页草稿只收限价"}
        try:
            qty = float(body.get("qty"))
            price = float(body.get("limit_price"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "数量和限价要是数字"}
        if qty <= 0 or price <= 0:
            return {"ok": False, "error": "数量和限价要大于 0"}
        stored = next((item for item in self.watchlist.items() if item["symbol"] == symbol), {})
        looked = self._chat_contracts(symbol)
        rows = list(looked.get("rows") or [])
        stock_rows = [
            row
            for row in rows
            if str(row.get("sec_type") or row.get("secType") or "STK").upper() in {"STK", ""}
        ]
        if rows and not stock_rows:
            return {"ok": False, "error": "关注页只收正股和 ETF，不收期权"}
        stored_con = int(stored.get("con_id") or 0)
        if stored_con:
            matched = [row for row in stock_rows if int(row.get("con_id") or 0) == stored_con]
            picked = matched[0] if matched else {}
        else:
            picked = stock_rows[0] if stock_rows else {}
        names = cached_company_names(self.cfg.company_names_path)
        entry = lookup_company(symbol, names)
        name = display_company_name(entry)
        quote = self._quotes_indexed().get(symbol)
        ref = 0.0
        if quote is not None:
            ref = float(getattr(quote, "last", 0) or 0) or float(getattr(quote, "close", 0) or 0)
        order = {
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "order_type": "LMT",
            "limit_price": price,
            "con_id": stored_con or int(picked.get("con_id") or 0),
            "name_zh": name,
            "long_name": str(stored.get("long_name") or picked.get("long_name") or name or ""),
            "primary_exchange": str(stored.get("primary_exchange") or picked.get("primary_exchange") or ""),
            "min_tick": float(picked.get("min_tick") or 0.01),
            "source": "watchlist",
            "strategy_id": "watchlist",
            "rule_id": "watchlist",
            "reference_price": ref or None,
            "reference_kind": "watchlist",
            "note": "来自关注页",
            "raw": f"关注页 {symbol} {side} {qty:g} 限价 {price:g}",
        }
        made = self._write_chat_draft(order, how_to=HOW_TO_PLACE_ZH, policy=apply_order_policy)
        if made:
            return {"ok": False, "error": made}
        draft = None
        for item in reversed(self.store.list_drafts()):
            extra = item.extra or {}
            if extra.get("source") == "watchlist" and item.symbol == symbol:
                draft = item
                break
        return {
            "ok": True,
            "draft_id": draft.id if draft else "",
            "state": draft.state.value if draft else "",
            "message": "已生成草稿，待确认。这一步没有向 IB 报单。",
            "notional": abs(qty) * price,
        }

    def watchlist_public(self) -> dict:
        from ibkr_engine.watchlist_panel import MAX_SYMBOLS
        from ibkr_engine.watchlist_quote import decorate_watch_quote, equity_session

        now = self.clock.now_utc()
        session = equity_session(now)
        names = cached_company_names(self.cfg.company_names_path)
        quotes = self._quotes_indexed()
        connected = bool(self.broker.is_connected())
        rows = []
        for item in self.watchlist.items():
            symbol = str(item["symbol"])
            entry = lookup_company(symbol, names)
            name = display_company_name(entry) or str(item.get("long_name") or "") or "—"
            view = decorate_watch_quote(
                quotes.get(symbol),
                session=session,
                connected=connected,
                now=now,
            )
            rows.append({**item, "name": name, "name_zh": entry.zh, "name_en": entry.en, **view})
        count = len(rows)
        return {
            "limit": MAX_SYMBOLS,
            "count": count,
            "full": count >= MAX_SYMBOLS,
            "active": self._watchlist_page_active,
            "session": session,
            "symbols": [row["symbol"] for row in rows],
            "rows": rows,
        }

    def _watch_symbol(self, raw: str) -> tuple[str | None, str]:
        from ibkr_engine.watchlist_panel import parse_watch_symbol

        return parse_watch_symbol(raw)

    def _lookup_watch_candidates(self, query: str, names: dict, ib_rows: list, *, limit: int) -> list:
        """名称表命中、但符号搜索还没返回的代码，再用合约资料核对。"""
        from ibkr_engine.watchlist_search import candidate_symbols, is_us_equity

        have = set()
        for row in ib_rows or []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or "").strip().upper().replace(" ", ".")
            if symbol:
                have.add(symbol)
        extra: list = []
        lookups = 0
        for symbol in candidate_symbols(query, names):
            if symbol in have:
                continue
            if lookups >= limit:
                break
            lookups += 1
            looked = self._chat_contracts(symbol)
            for row in looked.get("rows") or []:
                if isinstance(row, dict) and is_us_equity(row):
                    extra.append(row)
            have.add(symbol)
        return extra

    def _sync_watchlist_quotes(self) -> None:
        """页面开着才把关注代码交给行情订阅。加入或删除都会重算这一组。只订 SMART，不订夜盘。"""
        fn = getattr(self.broker, "set_watchlist_market_data", None)
        if fn is None:
            return
        wleases = getattr(self, "_watchlist_leases", None)
        if isinstance(wleases, dict) and wleases:
            now = time.monotonic()
            for k in [
                k
                for k, ts in wleases.items()
                if now - float(ts or 0.0) > DESK_LEASE_TTL_SEC and not self._is_ws_tab_live(k)
            ]:
                wleases.pop(k, None)
            self._watchlist_page_active = bool(wleases)
        active = bool(self._watchlist_page_active)
        items = self.watchlist.items() if active else []
        symbols = [str(item["symbol"]) for item in items]
        contracts = [
            {
                "symbol": str(item["symbol"]),
                "con_id": int(item.get("con_id") or 0),
                "sec_type": str(item.get("sec_type") or "STK"),
            }
            for item in items
        ]
        try:
            fn(symbols, active=active, contracts=contracts)
        except Exception:
            log.exception("关注页行情订阅失败")
