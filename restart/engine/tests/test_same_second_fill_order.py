"""同一秒成交的开平顺序：exec_id 不代表先后，仓位归类不得因此永久偏移。"""

from __future__ import annotations

import pytest

from ibkr_engine.lot_pairing import compute_lot_pairings


def _f(eid: str, ts: str, side: str, qty: float, px: float, rpnl: float = 0.0) -> dict:
    return {
        "exec_id": eid, "account": "A", "sec_type": "STK", "symbol": "FLIP", "currency": "USD", "contract_desc": "FLIP",
        "side": side, "side_zh": "买入" if side == "BOT" else "卖出", "qty": qty, "price": px, "realized_pnl": rpnl, "commission": 0.0, "multiplier": 1.0,
        "utc_ts": f"2026-10-08T{ts}+00:00", "utc_date": "2026-10-08", "utc_time": ts,
    }


# 持多 1，同一秒卖出 1（纯开仓）+ 99（平 1 反手 98）；exec_id 把开仓片段排在前面
FLIP = [
    _f("a1", "10:00:00", "BOT", 1, 160.0),
    _f("b1", "11:00:00", "SLD", 1, 161.0),
    _f("b2", "11:00:00", "SLD", 99, 161.0, 1.0),
    _f("c1", "12:00:00", "BOT", 99, 160.0, 99.0),
    _f("d1", "13:00:00", "BOT", 10, 150.0),
    _f("d2", "14:00:00", "SLD", 10, 151.0, 10.0),
]
# 持多 251，同一秒 4 笔平仓共 350：反手的是 115 那笔，不得把最后一笔当成期初缺口
BURST = [
    _f("a1", "10:00:00", "BOT", 251, 160.0),
    _f("b1", "11:00:00", "SLD", 100, 161.0, 100.0),
    _f("b2", "11:00:00", "SLD", 36, 161.0, 36.0),
    _f("b3", "11:00:00", "SLD", 115, 161.0, 16.0),
    _f("b4", "11:00:00", "SLD", 99, 161.0, 99.0),
    _f("c1", "12:00:00", "BOT", 99, 160.0, 99.0),
]


@pytest.mark.parametrize("fills", [FLIP, BURST])
def test_same_second_flip_keeps_position_and_leaves_no_gap(fills: list[dict]) -> None:
    out = compute_lot_pairings(fills)
    assert sum(s["unmatched_close_qty"] for s in out.values()) == 0
    assert out["c1"]["close_qty"] == 99 and out["c1"]["open_qty"] == 0
    for s in out.values():
        if s["close_qty"] > 0:
            assert s["spread_pnl_total"] == pytest.approx(s["realized_pnl"])


def test_real_prehistory_gap_is_still_flagged() -> None:
    """账本里确实没有开仓记录时，仍须报缺口。"""
    out = compute_lot_pairings([_f("b1", "11:00:00", "SLD", 60, 161.0, 5.0), _f("b2", "11:00:00", "SLD", 40, 161.0, 5.0)])
    assert out["b1"]["unmatched_close_qty"] == 60 and out["b2"]["unmatched_close_qty"] == 40
