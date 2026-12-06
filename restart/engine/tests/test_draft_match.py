"""F2：按 con_id 匹配。TSLA 手工单和同名期权不得配到另一张草稿。"""

from __future__ import annotations

from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedOrder, OrderIntent


def _intent(**kwargs) -> OrderIntent:
    base = dict(
        idempotency_key="k-tsla",
        strategy_id="owner_rules",
        rule_id="R1",
        symbol="TSLA",
        con_id=111,
        side="SELL",
        qty=1,
        order_type="LMT",
        limit_price=11.0,
        reason="测试草稿",
        target_qty=0,
        current_qty=1,
        notional_usd=11.0,
        example=False,
    )
    base.update(kwargs)
    return OrderIntent(**base)


def _pending(store, intent: OrderIntent):
    draft, _ = store.create_draft(intent)
    return store.transition(draft.id, DraftState.PENDING_CONFIRM, "publish")


def test_tsla_presubmitted_manual_has_no_draft(store):
    """账户里原有的 TSLA SELL 1 @11.0 PreSubmitted，没有对应草稿。"""
    order = ObservedOrder(
        ib_order_id=77,
        symbol="TSLA",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=11.0,
        status="PreSubmitted",
        con_id=0,
    )
    assert store.match_open_order(order) is None
    assert store.open_order_match_zh(order) == "无对应草稿"
    assert store.observe_order(order) is None


def test_option_does_not_match_stock_with_same_symbol(store):
    stock = _pending(store, _intent())
    option_order = ObservedOrder(
        ib_order_id=88,
        symbol="TSLA",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=11.0,
        status="PreSubmitted",
        con_id=222,
    )
    assert store.match_open_order(option_order) is None
    assert store.open_order_match_zh(option_order) == "无对应草稿"
    assert store.get_draft(stock.id).state == DraftState.PENDING_CONFIRM
    same = ObservedOrder(
        ib_order_id=89,
        symbol="TSLA",
        side="SELL",
        qty=1,
        filled=0,
        remaining=1,
        limit_price=11.0,
        status="Submitted",
        con_id=111,
        client_id=71,
    )
    matched = store.observe_order(same)
    assert matched is not None
    assert matched.id == stock.id
    assert matched.state == DraftState.SUBMITTED
    assert store.open_order_match_zh(same) != "无对应草稿"
