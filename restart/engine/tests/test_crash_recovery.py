from __future__ import annotations

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.models import ObservedOrder
from helpers import enabled_example_strategy


def test_restart_does_not_duplicate_drafts(cfg, fake, clock):
    store1 = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng1 = Engine(cfg, store1, SafeBroker(fake), enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"), WebhookNotifier("", ""), clock)
    eng1.start()
    eng1.tick()
    drafts = store1.list_drafts()
    assert len(drafts) == 1
    first_id = drafts[0].id
    assert drafts[0].state == DraftState.PENDING_CONFIRM

    store2 = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng2 = Engine(cfg, store2, SafeBroker(fake), enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"), WebhookNotifier("", ""), clock)
    eng2.start()
    eng2.tick()
    again = store2.list_drafts()
    assert len(again) == 1
    assert again[0].id == first_id
    assert again[0].state == DraftState.PENDING_CONFIRM


def test_crash_between_draft_and_publish(cfg, clock, fake):
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    from ibkr_engine.decision.engine import decide
    from ibkr_engine.models import Signal

    sig = Signal("example_threshold", "EXAMPLE-AAPL-BAND", "AAPL", 265598, 10, 190, "x", True)
    intent = decide([sig], [], clock)[0]
    draft, created = store.create_draft(intent)
    assert created and draft.state == DraftState.DRAFT

    store2 = EngineStore.open(cfg.sqlite_path, clock=clock)
    published = store2.publish_drafts()
    assert len(published) == 1
    assert published[0].id == draft.id
    assert published[0].state == DraftState.PENDING_CONFIRM


def test_observe_after_restart(cfg, fake, clock):
    store1 = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng1 = Engine(cfg, store1, SafeBroker(fake), enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"), WebhookNotifier("", ""), clock)
    eng1.start()
    eng1.tick()
    draft = store1.list_drafts()[0]
    store1.conn.close()

    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=9,
            symbol=draft.symbol,
            side=draft.side,
            qty=draft.qty,
            filled=0,
            remaining=draft.qty,
            limit_price=draft.limit_price,
            status="Submitted",
            order_ref=draft.id,
            client_id=71,
        )
    )
    store2 = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng2 = Engine(cfg, store2, SafeBroker(fake), enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"), WebhookNotifier("", ""), clock)
    fake._connected = True
    eng2.tick()
    d2 = store2.get_draft(draft.id)
    assert d2 is not None
    assert d2.state == DraftState.SUBMITTED
    assert d2.ib_order_id == 9


def test_event_not_resent_after_restart(cfg, clock):
    store1 = EngineStore.open(cfg.sqlite_path, clock=clock)
    first = store1.record_event("draft:abc", "draft.pending_confirm", {"draft_id": "abc"})
    store1.mark_event_delivered("draft:abc")
    assert first
    store2 = EngineStore.open(cfg.sqlite_path, clock=clock)
    second = store2.record_event("draft:abc", "draft.pending_confirm", {"draft_id": "abc"})
    assert second is False
