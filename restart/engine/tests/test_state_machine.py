from __future__ import annotations

import pytest

from ibkr_engine.constants import DraftState
from ibkr_engine.decision.engine import decide
from ibkr_engine.models import ObservedExecution, ObservedOrder, Position, Quote, Signal
from ibkr_engine.state_machine import IllegalTransition


def _signal(target=10.0, last=190.0) -> Signal:
    return Signal(
        strategy_id="example_threshold",
        rule_id="EXAMPLE-AAPL-BAND",
        symbol="AAPL",
        con_id=265598,
        target_qty=target,
        last_price=last,
        note="示例",
        example=True,
    )


def test_full_lifecycle(store, clock):
    intents = decide([_signal()], [], clock)
    draft, created = store.create_draft(intents[0])
    assert created
    assert draft.state == DraftState.DRAFT
    draft = store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")
    assert draft.state_zh == "待峰哥确认"
    observed = ObservedOrder(
        ib_order_id=42,
        symbol="AAPL",
        side="BUY",
        qty=draft.qty,
        filled=0,
        remaining=draft.qty,
        limit_price=draft.limit_price,
        status="Submitted",
        order_ref=draft.id,
        client_id=71,
    )
    draft = store.observe_order(observed)
    assert draft.state == DraftState.SUBMITTED
    draft = store.observe_execution(
        ObservedExecution("ex1", 42, "AAPL", "BOT", draft.qty / 2, 190.0)
    )
    assert draft.state == DraftState.PARTIAL_FILL
    draft = store.observe_execution(
        ObservedExecution("ex2", 42, "AAPL", "BOT", draft.qty / 2, 190.1)
    )
    assert draft.state == DraftState.FILLED
    assert draft.state_zh == "全成"


def test_veto_from_pending(store, clock):
    intents = decide([_signal()], [], clock)
    draft, _ = store.create_draft(intents[0])
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "p")
    vetoed = store.veto(draft.id, "fengge")
    assert vetoed.state == DraftState.VETOED
    assert vetoed.state_zh == "否决"


def test_illegal_transition(store, clock):
    intents = decide([_signal()], [], clock)
    draft, _ = store.create_draft(intents[0])
    store.transition(draft.id, DraftState.PENDING_CONFIRM, "p")
    store.transition(draft.id, DraftState.VETOED, "v")
    with pytest.raises(IllegalTransition):
        store.transition(draft.id, DraftState.SUBMITTED, "no")


def test_idempotent_create(store, clock):
    intents = decide([_signal()], [Position("AAPL", 265598, 0)], clock)
    a, c1 = store.create_draft(intents[0])
    b, c2 = store.create_draft(intents[0])
    assert c1 and not c2
    assert a.id == b.id
    assert len(store.list_drafts()) == 1
