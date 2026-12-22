"""网格策略与回测：手算例子、不偷看未来、账目平衡。"""

from __future__ import annotations

import random
from datetime import date

import pytest

from ibkr_engine.grid.backtest import Config, Costs, daily_edge, past_range, run, summary
from ibkr_engine.grid.bars_store import Bar
from ibkr_engine.grid.strategy import GridDay, GridParams, grid_lines

D = [date(2026, 12, 14 + i) for i in range(5)]
FREE = Costs(market_slippage_bps=0, sell_fee_bps=0)


def bar(i: int, o: float, h: float, lo: float, c: float) -> Bar:
    return Bar(1_800_000_000 + i * 60, o, h, lo, c, 1.0)


def fixed(lower, upper):
    return lambda _d, _p: (lower, upper)


def walk(seed: int, n: int, price: float = 100.0) -> list[Bar]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        c = round(price * (1 + rng.gauss(0, 0.0015)), 2)
        out.append(bar(i + seed * 1000, price, max(price, c) + 0.03, min(price, c) - 0.03, c))
        price = c
    return out


def test_lines_are_geometric():
    lines = grid_lines(100, 121, 2)
    assert lines == [100, 110, 121]
    with pytest.raises(ValueError):
        grid_lines(100, 100.02, 10)


def test_hand_computed_round_trip():
    # 线 100 / 110 / 121，每格 11000 元。开盘 115，只在下方挂单。
    # 第 2 根跌到 109：110 买 100 股。第 3 根涨到 122：121 卖出。毛利 100 × 11 = 1100。
    # 佣金两笔各 max(1, 100 × 0.005) = 1。
    bars = [bar(0, 115, 116, 111, 112), bar(1, 112, 112, 109, 111), bar(2, 111, 122, 111, 120)]
    cfg = Config(GridParams(levels=2, start_mode="below_only"), capital=22_000, costs=FREE)
    res = run({D[0]: bars}, fixed(100, 121), cfg)
    assert [(t.side, t.price, t.shares) for t in res.trades] == [("BUY", 110, 100), ("SELL", 121, 100)]
    assert res.round_trips == 1
    assert res.equity[-1] == pytest.approx(22_000 + 1100 - 2)


def test_touch_is_not_a_fill_and_no_same_bar_round_trip():
    cfg = Config(GridParams(levels=2, start_mode="below_only"), capital=22_000, costs=FREE)
    # 最低价正好等于买单价：不成交
    res = run({D[0]: [bar(0, 115, 115, 110, 112)]}, fixed(100, 121), cfg)
    assert res.trades == []
    # 同一根 K 线既跌破 110 又涨过 121：只认买入，卖单从下一根才有；收盘平仓
    res = run({D[0]: [bar(0, 115, 122, 109, 115)]}, fixed(100, 121), cfg)
    assert [(t.side, t.kind) for t in res.trades] == [("BUY", "grid"), ("SELL", "exit")]


def test_gap_through_the_limit_fills_at_the_open():
    # 第一天在 110 买到 100 股留过夜；第二天跳空开在 130，高于最高卖价 121，应按 130 卖
    cfg = Config(GridParams(levels=2, start_mode="below_only"), capital=22_000, flat_at_close=False, costs=FREE)
    days = {D[0]: [bar(0, 115, 115, 109, 112)], D[1]: [bar(100, 130, 131, 129, 130)]}
    res = run(days, fixed(100, 121), cfg)
    assert [(t.side, t.price) for t in res.trades] == [("BUY", 110), ("SELL", 130)]


def test_breakouts():
    p = GridParams(levels=2, start_mode="immediate", breakout_bars=2)
    up = GridDay(100, 121, 22_000, p)
    assert up.start(105) == 100  # 110 那格先建底仓
    assert up.on_close(122) == 0
    assert up.on_close(122) == -100 and up.halted and up.orders() == []
    down = GridDay(100, 121, 22_000, p)
    down.start(105)
    down.on_close(99)
    down.on_close(99)
    # 跌破后不再买，持仓保留，仍可卖
    assert down.shares == 100 and [o.side for o in down.orders()] == ["SELL"]


def test_near_limits_open_orders():
    g = GridDay(90, 110, 100_000, GridParams(levels=20, start_mode="immediate"))
    g.start(100)
    sides = [o.side for o in g.orders()]
    assert sides.count("BUY") == 3 and sides.count("SELL") == 3


def test_carried_shares_are_all_adopted():
    for price in (95.0, 100.0, 120.0):
        g = GridDay(90, 110, 100_000, GridParams(), carried=137)
        g.start(price)
        assert g.shares >= 137 and g._carried == 0


@pytest.mark.parametrize("flat", [True, False])
@pytest.mark.parametrize("mode", ["immediate", "below_only", "lower_half"])
def test_no_lookahead_and_books_balance(mode, flat):
    days = {d: walk(i + 1, 120) for i, d in enumerate(D)}
    cfg = Config(GridParams(start_mode=mode), flat_at_close=flat)
    full = run(days, past_range(2), cfg)
    assert full.trades
    # 截掉最后一天的后半段，截断点之前的成交必须一字不差
    cut_ts = days[D[-1]][60].ts
    cut = run({**days, D[-1]: days[D[-1]][:60]}, past_range(2), cfg)
    before = lambda r: [t for t in r.trades if t.ts < cut_ts and not (t.kind == "exit" and t.ts == days[D[-1]][59].ts)]  # noqa: E731
    assert before(cut) == before(full)
    # 从成交流水独立重算现金和持仓
    cash, shares = cfg.capital, 0
    for t in full.trades:
        sign = 1 if t.side == "BUY" else -1
        cash -= sign * t.price * t.shares + t.fee
        shares += sign * t.shares
        assert shares >= 0 and cash >= -1e-6
    assert (shares, cash) == (full.shares, pytest.approx(full.cash))
    if flat:
        assert shares == 0


def test_edge_is_zero_for_plain_holding():
    # 单边缓涨：上半格的底仓从头拿到尾，没有网格来回，超额应当只剩两笔佣金
    prices = [100 + i * 0.01 for i in range(100)]
    bars = [bar(i, p, p, p, p) for i, p in enumerate(prices)]
    cfg = Config(GridParams(levels=2, start_mode="immediate"), costs=FREE)
    res = run({D[0]: bars}, fixed(99, 105), cfg)
    assert [t.kind for t in res.trades] == ["base", "exit"]
    edge, same = daily_edge(res, {D[0]: bars}, cfg)
    assert same > 0.004
    fees = sum(t.fee for t in res.trades) / cfg.capital
    assert sum(edge) == pytest.approx(-fees, abs=1e-4)
    assert summary(res, {D[0]: bars}, cfg)["round_trips"] == 0
