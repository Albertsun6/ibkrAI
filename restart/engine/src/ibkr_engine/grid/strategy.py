"""单日网格的策略内核：纯状态机，不碰行情来源，也不下单。

回测和将来的实盘共用这一份。调用方负责把挂单送出去，再把成交和收盘价喂回来。

一格 = 低价线买、高一条线卖。每格要么空仓（可挂买单），要么持仓（可挂卖单）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, NamedTuple

StartMode = Literal["immediate", "below_only", "lower_half"]
Side = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class GridParams:
    levels: int = 10
    start_mode: StartMode = "lower_half"
    # 只挂离现价最近的几格，与下单方案一致。
    near: int = 3
    # 有效破位：连续几根 1 分钟收盘在界外。
    breakout_bars: int = 5


class Order(NamedTuple):
    cell: int
    side: Side
    price: float
    shares: int


def grid_lines(lower: float, upper: float, levels: int) -> list[float]:
    """等比切分，返回 levels + 1 条线，取整到美分。"""
    if not 0 < lower < upper:
        raise ValueError("下沿必须大于 0 且小于上沿")
    ratio = (upper / lower) ** (1 / levels)
    lines = [round(lower * ratio**i, 2) for i in range(levels + 1)]
    if any(a >= b for a, b in zip(lines, lines[1:])):
        raise ValueError("区间太窄，相邻两格价格相同")
    return lines


class GridDay:
    """一个交易日的网格。"""

    def __init__(self, lower: float, upper: float, capital: float, params: GridParams, carried: int = 0) -> None:
        self.params = params
        self.lines = grid_lines(lower, upper, params.levels)
        per_cell = capital / params.levels
        self.size = [int(per_cell // self.lines[i]) for i in range(params.levels)]
        self.held = [0] * params.levels
        self.price: float | None = None
        self.started = False
        self.buying = True
        self.halted = False
        self._carried = carried
        self._below = 0
        self._above = 0

    @property
    def shares(self) -> int:
        return sum(self.held) + self._carried

    def start(self, price: float) -> int:
        """喂入第一个价格。返回要按市价买入的底仓股数。"""
        self.price = price
        self._adopt(price)
        return self._try_start(price)

    def _adopt(self, price: float) -> None:
        """接管隔夜持仓：摊到现价以上的格子；没有这样的格子就放最高一格。"""
        if not self._carried:
            return
        cells = [i for i in range(self.params.levels) if self.lines[i] > price] or [self.params.levels - 1]
        base, extra = divmod(self._carried, len(cells))
        for k, i in enumerate(cells):
            self.held[i] = base + (1 if k < extra else 0)
        self._carried = 0

    def _try_start(self, price: float) -> int:
        if self.started or self.halted:
            return 0
        lo, hi = self.lines[0], self.lines[-1]
        mode = self.params.start_mode
        if mode == "lower_half" and not lo <= price <= (lo + hi) / 2:
            return 0
        self.started = True
        if mode == "below_only" or not lo <= price <= hi:
            return 0
        bought = 0
        for i in range(self.params.levels):
            if self.lines[i] > price and self.held[i] < self.size[i]:
                bought += self.size[i] - self.held[i]
                self.held[i] = self.size[i]
        return bought

    def orders(self) -> list[Order]:
        """当前应挂的限价单。"""
        if self.halted or self.price is None:
            return []
        out: list[Order] = []
        near = self.params.near
        if self.started and self.buying:
            cells = [i for i in range(self.params.levels) if not self.held[i] and self.size[i] and self.lines[i] < self.price]
            out += [Order(i, "BUY", self.lines[i], self.size[i]) for i in cells[-near:]]
        cells = [i for i in range(self.params.levels) if self.held[i]]
        out += [Order(i, "SELL", self.lines[i + 1], self.held[i]) for i in cells[:near]]
        return out

    def on_fill(self, order: Order) -> None:
        self.held[order.cell] = order.shares if order.side == "BUY" else 0

    def on_close(self, price: float) -> int:
        """喂入一根 K 线的收盘价。返回要按市价成交的股数：正数买底仓，负数清仓。"""
        self.price = price
        if self.halted:
            return 0
        self._below = self._below + 1 if price < self.lines[0] else 0
        self._above = self._above + 1 if price > self.lines[-1] else 0
        if self._below >= self.params.breakout_bars:
            self.buying = False
        if self._above >= self.params.breakout_bars:
            self.halted = True
            sold = self.shares
            self.held = [0] * self.params.levels
            return -sold
        return self._try_start(price) if self.buying else 0
