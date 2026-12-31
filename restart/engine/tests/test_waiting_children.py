"""主单一股都没成交时，附带的止盈止损还没生效，不占现有持仓。页面和下单校验用同一个判断。"""

import pytest

from ibkr_engine.models import ObservedOrder, Position
from ibkr_engine.order_ticket import available_close_qty_from_orders
from ibkr_engine.position_protection import summarize_position_protection


def order(oid, side, qty=1.0, *, filled=0.0, status="Submitted", **over):
    base = dict(ib_order_id=oid, symbol="ABCD", side=side, qty=qty, filled=filled, remaining=qty - filled, limit_price=1.0, status=status, con_id=1, client_id=71, sec_type="STK")
    return ObservedOrder(**{**base, **over})


def group(parent=None, *, enter="BUY", qty=1.0, **over):
    leave = "SELL" if enter == "BUY" else "BUY"
    kids = [order(n, leave, qty, status="PreSubmitted", parent_id=6, oca_group="g", order_type=kind, **over) for n, kind in ((7, "LMT"), (8, "STP LMT"))]
    return [*([parent] if parent else []), *kids]


def both(pos_qty, orders):
    """两处各算一遍，必须一样。"""
    avail, blockers = available_close_qty_from_orders(pos_qty, orders, symbol="ABCD", con_id=1)
    seen = summarize_position_protection(Position("ABCD", 1, pos_qty), orders)
    assert seen["available_close_qty"] == avail
    return avail, blockers, seen


@pytest.mark.parametrize("enter,held", [("BUY", 1.0), ("SELL", -1.0)])
def test_unfilled_parent_leaves_the_position_free(enter, held):
    avail, blockers, seen = both(held, group(order(6, enter), enter=enter))
    assert avail == 1 and not blockers
    assert seen["status"] == "none" and seen["reserved_close_qty"] == 0  # 也别说成已经有保护


@pytest.mark.parametrize("parent", [
    order(6, "BUY", 2.0, filled=1.0),                 # 成交了一部分：拿不准，照旧算占用
    order(6, "BUY", 2.0, filled=2.0, status="Filled"),
    order(6, "BUY", 2.0, remaining=0.0),              # 还没报剩余多少
    order(6, "BUY", 2.0, client_id=75),               # 别的程序的同号单
    order(6, "BUY", 2.0, client_id=0),
    order(6, "SELL", 2.0),                            # 主单也是平仓方向，不是进场
    order(6, "BUY", 2.0, con_id=2),                   # 主单是别的合约
    None,                                             # 主单看不到
])
def test_anything_unclear_still_counts(parent):
    avail, blockers, _ = both(2.0, group(parent, qty=2.0))
    assert avail == 0 and {7, 8} <= {b["order_id"] for b in blockers}


def test_only_the_waiting_group_is_left_out():
    own = [order(20, "SELL", oca_group="own"), order(21, "SELL", oca_group="own", order_type="STP LMT")]
    avail, blockers, _ = both(2.0, [*group(order(6, "BUY")), *own])
    assert avail == 1 and {b["order_id"] for b in blockers} == {20, 21}
