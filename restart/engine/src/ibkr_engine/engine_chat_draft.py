"""自然语言对话下单草稿与股票合约/参考价解析 Mixin（从 runtime.py 拆出）。

仅产出待确认草稿（PENDING_CONFIRM）与只读参考价查询，绝不调用 placeOrder/transmit/reqGlobalCancel。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from types import SimpleNamespace

from ibkr_engine.constants import EVENT_DRAFT_PENDING
from ibkr_engine.models import DraftState, OrderIntent

log = logging.getLogger("ibkr_engine")


class EngineChatDraftMixin:
    def accept_chat_sentence(self, text: str, *, actor: str = "") -> str:
        """把一句话收成待确认草稿。不调用报单。"""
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
