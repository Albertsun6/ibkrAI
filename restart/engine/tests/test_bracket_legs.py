"""括号单订单号被子单盖掉之后，按记录撤单只会撤到止损。这里用假客户端把那条路钉住。"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.constants import DEFAULT_CLIENT_ID, DraftState
from ibkr_engine.db import init_db
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import ObservedExecution, ObservedOrder, OrderIntent, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trading.bracket import backfill_bracket_columns
from ibkr_engine.web.app import create_app


class MockGateway:
    def __init__(self):
        self.calls = []
        self.warnings = []
        self.margin = "初始保证金 +120，维持 +90"
        self.what_if_result = None
        self._next_id = 91000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        current = self._next_id
        self._next_id += 1
        return current

    def _place(self, order_id, contract, order):
        order.sent_id = order_id
        self.calls.append(order)
        if order.whatIf:
            self.what_if_result = {"margin": self.margin, "warnings": [], "reject": ""}

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", order_id, manual))


def _engine(cfg, store, clock, gateway, fake):
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.order_rules import OrderRulesStrategy

    live = replace(cfg, trading_enabled=True)
    root = Path(__file__).resolve().parents[1]
    eng = Engine(
        live,
        store,
        SafeBroker(fake),
        OrderRulesStrategy(root / "config" / "order_rules.yaml"),
        WebhookNotifier("", ""),
        clock,
    )
    eng.order_client = gateway
    return eng


def _pending_bracket(store, clock):
    legs = [
        {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 1, "limit_price": 100, "stop_price": None, "notional_usd": 100},
        {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 1, "limit_price": 110, "stop_price": None, "notional_usd": 110},
        {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 1, "limit_price": 90, "stop_price": 95, "notional_usd": 90},
    ]
    extra = {
        "tif": "DAY",
        "outside_rth": False,
        "sec_type": "STK",
        "expires_at": (clock.now_utc() + timedelta(minutes=20)).isoformat(),
        "multiplier": 1,
        "quote": {"bid": 99.9, "ask": 100.1, "last": 100.0, "ts": clock.now_utc().isoformat(), "delayed": False},
        "bracket": True,
        "legs": legs,
    }
    intent = OrderIntent(
        idempotency_key="bracket-ids",
        strategy_id="owner_rules",
        rule_id="R1",
        symbol="NVDA",
        con_id=4815747,
        side="BUY",
        qty=1,
        order_type="LMT",
        limit_price=100.0,
        reason="括号单",
        target_qty=1,
        current_qty=0,
        notional_usd=100.0,
        example=False,
        tif="DAY",
        sec_type="STK",
        expires_at=extra["expires_at"],
        extra=extra,
    )
    draft, _ = store.create_draft(intent)
    return store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")


def _voice(draft, clock, utterance="可以", **overrides):
    extra = draft.extra or {}
    body = {
        "draft_id": draft.id,
        "channel": "voice",
        "confirmed_at": clock.now_utc().isoformat(),
        "actor": "assistant",
        "utterance": utterance,
        "symbol": draft.symbol,
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "limit_price": draft.limit_price,
        "tif": extra.get("tif") or "DAY",
        "notional": draft.notional_usd,
        "legs": extra.get("legs"),
    }
    body.update(overrides)
    return body


def _arm(fake, clock):
    fake.set_quotes([Quote("NVDA", 4815747, last=100.0, bid=99.9, ask=100.1, ts=clock.now_utc())])
    fake._connected = True


def _leg(draft, *, oid, perm, side, status, limit, filled=0.0):
    qty = 1.0
    return ObservedOrder(
        ib_order_id=oid,
        symbol=draft.symbol,
        side=side,
        qty=qty,
        filled=filled,
        remaining=max(qty - filled, 0),
        limit_price=limit,
        status=status,
        order_ref=draft.id,
        con_id=draft.con_id,
        perm_id=perm,
        client_id=DEFAULT_CLIENT_ID,
    )


def _submit(cfg, store, clock, fake):
    gateway = MockGateway()
    eng = _engine(cfg, store, clock, gateway, fake)
    draft = _pending_bracket(store, clock)
    _arm(fake, clock)
    result = eng.confirm_and_submit(draft.id, _voice(draft, clock))
    assert result["status"] == "submitted"
    saved = store.get_draft(draft.id)
    ids = (saved.extra or {})["bracket_ids"]
    parent = int(ids["parent"]["order_id"])
    take = int(ids["take_profit"]["order_id"])
    stop = int(ids["stop_loss"]["order_id"])
    assert saved.ib_order_id == parent
    assert parent != take != stop
    return eng, gateway, saved, parent, take, stop


def _watch(fake, draft, parent, take, stop, *, parent_status="Submitted", parent_filled=0.0):
    fake.inject_open_order(_leg(draft, oid=parent, perm=501, side="BUY", status=parent_status, limit=100, filled=parent_filled))
    fake.inject_open_order(_leg(draft, oid=take, perm=502, side="SELL", status="Submitted", limit=110))
    fake.inject_open_order(_leg(draft, oid=stop, perm=503, side="SELL", status="Submitted", limit=90))


def _new_cancels(gateway, before):
    return [call[1] for call in gateway.calls[before:] if isinstance(call, tuple) and call[0] == "cancel"]


def test_child_status_does_not_overwrite_parent_id(cfg, store, clock, fake):
    eng, _gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, take, stop)
    eng._observe()
    saved = store.get_draft(draft.id)
    assert saved.ib_order_id == parent
    assert saved.state == DraftState.SUBMITTED
    ids = saved.extra["bracket_ids"]
    assert ids["parent"]["perm_id"] == 501
    assert ids["take_profit"]["order_id"] == take and ids["take_profit"]["perm_id"] == 502
    assert ids["stop_loss"]["order_id"] == stop and ids["stop_loss"]["perm_id"] == 503
    row = store.conn.execute(
        """
        SELECT parent_order_id, parent_perm_id, take_profit_order_id, take_profit_perm_id,
               stop_loss_order_id, stop_loss_perm_id
        FROM drafts WHERE id = ?
        """,
        (draft.id,),
    ).fetchone()
    assert row["parent_order_id"] == parent and row["parent_perm_id"] == 501
    assert row["take_profit_order_id"] == take and row["take_profit_perm_id"] == 502
    assert row["stop_loss_order_id"] == stop and row["stop_loss_perm_id"] == 503
    fake.inject_open_order(_leg(draft, oid=stop, perm=503, side="SELL", status="Cancelled", limit=90))
    eng._observe()
    after = store.get_draft(draft.id)
    assert after.state == DraftState.SUBMITTED
    assert after.ib_order_id == parent


def test_cancel_by_record_cancels_parent_then_children_still_open(cfg, store, clock, fake):
    eng, gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, take, stop)
    eng._observe()
    before = len(gateway.calls)
    result = eng.confirm_cancel(draft.id, _voice(store.get_draft(draft.id), clock, "撤掉"))
    assert result["status"] == "cancelled"
    assert result["order_id"] == parent
    cancelled = _new_cancels(gateway, before)
    assert cancelled[0] == parent
    assert take in cancelled and stop in cancelled
    assert "只撤" not in result["message"]
    saved = store.get_draft(draft.id)
    assert saved.state == DraftState.CANCELLED
    assert saved.ib_order_id == parent


def test_cancel_by_stop_order_id_still_cancels_the_whole_bracket(cfg, store, clock, fake):
    eng, gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, take, stop)
    eng._observe()
    cred = _voice(store.get_draft(draft.id), clock, "撤掉")
    cred["draft_id"] = str(stop)
    before = len(gateway.calls)
    result = eng.confirm_cancel(str(stop), cred)
    assert result["status"] == "cancelled"
    cancelled = _new_cancels(gateway, before)
    assert parent in cancelled and take in cancelled and stop in cancelled
    assert store.get_draft(draft.id).ib_order_id == parent


def test_cancel_after_parent_filled_cancels_remaining_children(cfg, store, clock, fake):
    eng, gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, take, stop, parent_status="Filled", parent_filled=1)
    eng._observe()
    saved = store.get_draft(draft.id)
    assert saved.state == DraftState.FILLED
    assert saved.ib_order_id == parent
    before = len(gateway.calls)
    result = eng.confirm_cancel(draft.id, _voice(saved, clock, "撤掉"))
    assert result["status"] == "cancelled"
    assert "已成交" in result["message"]
    cancelled = _new_cancels(gateway, before)
    assert cancelled == [take, stop]
    assert parent not in cancelled
    assert store.get_draft(draft.id).state == DraftState.FILLED


def test_amend_targets_parent_not_the_stop(cfg, store, clock, fake):
    eng, gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, take, stop)
    eng._observe()
    cred = _voice(store.get_draft(draft.id), clock, "改价", limit_price=101, notional=101)
    result = eng.confirm_amend(draft.id, cred, 101)
    assert result["status"] == "amended"
    assert result["order_id"] == parent
    amended = [call for call in gateway.calls if not isinstance(call, tuple) and not call.whatIf and call.lmtPrice == 101]
    assert amended[-1].sent_id == parent
    assert amended[-1].action == "BUY"
    assert amended[-1].sent_id != stop


def test_amend_stop_uses_the_stop_order_id(cfg, store, clock, fake):
    eng, gateway, draft, parent, _take, stop = _submit(cfg, store, clock, fake)
    _watch(fake, draft, parent, _take, stop)
    eng._observe()
    cred = _voice(
        store.get_draft(draft.id),
        clock,
        "改止损",
        limit_price=89,
        notional=89,
        side="SELL",
        order_type="STP LMT",
    )
    cred["leg"] = "stop_loss"
    result = eng.confirm_amend(draft.id, cred, 89)
    assert result["status"] == "amended"
    assert result["order_id"] == stop
    amended = [call for call in gateway.calls if not isinstance(call, tuple) and not call.whatIf and call.lmtPrice == 89]
    assert amended[-1].sent_id == stop
    assert amended[-1].action == "SELL"
    assert amended[-1].orderType == "STP LMT"
    assert amended[-1].parentId == parent
    assert store.get_draft(draft.id).ib_order_id == parent


def test_child_fill_does_not_add_to_the_parent_qty(cfg, store, clock, fake):
    eng, _gateway, draft, parent, take, stop = _submit(cfg, store, clock, fake)
    eng.store.observe_execution(
        ObservedExecution(
            exec_id="tp-1",
            ib_order_id=take,
            symbol="NVDA",
            side="SLD",
            qty=1,
            price=110,
            con_id=draft.con_id,
            client_id=DEFAULT_CLIENT_ID,
            order_ref=draft.id,
        )
    )
    mid = store.get_draft(draft.id)
    assert mid.filled_qty == 0
    assert mid.state == DraftState.SUBMITTED
    assert mid.ib_order_id == parent
    eng.store.observe_execution(
        ObservedExecution(
            exec_id="parent-1",
            ib_order_id=parent,
            symbol="NVDA",
            side="BOT",
            qty=1,
            price=100,
            con_id=draft.con_id,
            client_id=DEFAULT_CLIENT_ID,
            order_ref=draft.id,
        )
    )
    done = store.get_draft(draft.id)
    assert done.filled_qty == 1
    assert done.state == DraftState.FILLED
    assert done.ib_order_id == parent
    assert stop != parent


def test_old_rows_stay_readable_and_overwritten_parent_is_restored(cfg, tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE drafts (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT NOT NULL UNIQUE,
            strategy_id TEXT NOT NULL,
            rule_id TEXT NOT NULL,
            symbol TEXT NOT NULL,
            con_id INTEGER NOT NULL,
            side TEXT NOT NULL,
            qty REAL NOT NULL,
            order_type TEXT NOT NULL,
            limit_price REAL NOT NULL,
            reason TEXT NOT NULL,
            state TEXT NOT NULL,
            target_qty REAL NOT NULL,
            current_qty REAL NOT NULL,
            notional_usd REAL NOT NULL,
            filled_qty REAL NOT NULL DEFAULT 0,
            avg_fill_price REAL NOT NULL DEFAULT 0,
            ib_order_id INTEGER,
            example INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            extra_json TEXT NOT NULL DEFAULT '{}'
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE submit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            draft_id TEXT NOT NULL,
            at TEXT NOT NULL,
            actor TEXT NOT NULL,
            channel TEXT NOT NULL,
            action TEXT NOT NULL,
            params_json TEXT NOT NULL,
            ib_order_id INTEGER,
            status TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        INSERT INTO drafts (
            id, idempotency_key, strategy_id, rule_id, symbol, con_id, side, qty,
            order_type, limit_price, reason, state, target_qty, current_qty,
            notional_usd, example, created_at, updated_at, extra_json, ib_order_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "plain",
            "plain-1",
            "chat",
            "chat",
            "MSFT",
            1,
            "BUY",
            1,
            "LMT",
            10,
            "普通单",
            "SUBMITTED",
            1,
            0,
            10,
            0,
            "2026-10-01T00:00:00+00:00",
            "2026-10-01T00:00:00+00:00",
            "{}",
            42,
        ),
    )
    conn.execute(
        """
        INSERT INTO drafts (
            id, idempotency_key, strategy_id, rule_id, symbol, con_id, side, qty,
            order_type, limit_price, reason, state, target_qty, current_qty,
            notional_usd, example, created_at, updated_at, extra_json, ib_order_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "br",
            "br-1",
            "chat",
            "chat",
            "NVDA",
            2,
            "BUY",
            1,
            "LMT",
            100,
            "被盖掉的括号单",
            "SUBMITTED",
            1,
            0,
            100,
            0,
            "2026-10-01T00:00:00+00:00",
            "2026-10-01T00:00:00+00:00",
            '{"bracket": true, "child_order_ids": [202, 203]}',
            203,
        ),
    )
    conn.execute(
        """
        INSERT INTO submit_log (draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail)
        VALUES ('br', '2026-10-01T00:00:00+00:00', 'assistant', 'voice', 'place', '{}', 201, 'Submitted', '')
        """
    )
    conn.commit()
    conn.close()
    opened = init_db(path)
    store = EngineStore(opened)
    plain = store.get_draft("plain")
    assert plain is not None
    assert plain.symbol == "MSFT"
    assert plain.ib_order_id == 42
    assert plain.state == DraftState.SUBMITTED
    bracket = store.get_draft("br")
    assert bracket is not None
    assert bracket.symbol == "NVDA"
    assert bracket.ib_order_id == 201
    row = opened.execute(
        "SELECT parent_order_id, take_profit_order_id, stop_loss_order_id FROM drafts WHERE id = 'br'"
    ).fetchone()
    assert row["parent_order_id"] == 201
    assert row["take_profit_order_id"] == 202
    assert row["stop_loss_order_id"] == 203
    again = opened.execute("SELECT parent_order_id FROM drafts WHERE id = 'plain'").fetchone()
    assert again["parent_order_id"] is None
    backfill_bracket_columns(opened)
    assert store.get_draft("plain").ib_order_id == 42


def test_naked_buy_preview_says_no_bracket_and_uncapped_loss(engine):
    message = engine.accept_chat_sentence("买入 AAPL 1 股 限价 180 无止盈止损", actor="fengge")
    assert "无止盈止损" in message
    assert "最大亏损：不封顶，没有上限" in message
    assert "AAPL" in message
    assert "买入" in message
    assert "预计金额" in message
    drafts = [d for d in engine.store.list_drafts() if (d.extra or {}).get("source") == "chat"]
    assert len(drafts) == 1
    draft = drafts[0]
    assert draft.state == DraftState.PENDING_CONFIRM
    assert not (draft.extra or {}).get("legs")
    preview = (draft.extra or {}).get("preview_zh") or ""
    assert "无止盈止损" in preview
    assert "最大亏损：不封顶，没有上限" in preview
    assert "AAPL" in preview and "买入" in preview and "限价" in preview and "预计金额" in preview
    client = TestClient(create_app(engine))
    snap = client.get("/api/snapshot").json()
    row = next(item for item in snap["drafts_pending"] if item["id"] == draft.id)
    assert "无止盈止损" in row["preview_zh"]
    assert "不封顶" in row["preview_zh"]
    outcome = engine.confirm_and_submit(
        draft.id,
        {
            "draft_id": draft.id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": "fengge",
            "utterance": "",
        },
    )
    assert outcome["status"] == "disabled"
    assert engine.store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
