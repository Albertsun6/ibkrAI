"""用 1 分钟 K 线回放单日网格。

成交口径（FreeMoney ADR-0009）：最低价严格低于买单价才算买到，最高价严格高于卖单价
才算卖出，都按挂单价成交；开盘就已越过挂单价时按开盘价成交（限价单只会更优）。挂单在每根 K 线开始前就定好，所以同一根里不会先买后卖同一格。
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import NamedTuple

from ibkr_engine.grid.bars_store import Bar
from ibkr_engine.grid.strategy import GridDay, GridParams
from ibkr_engine.order_ticket import estimated_commission

# 给定这一天和此前各天的日线，返回 (下沿, 上沿)；None 表示当天不做。
Bounds = Callable[[date, "list[Daily]"], "tuple[float, float] | None"]


class Daily(NamedTuple):
    day: date
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Costs:
    # 市价动作（底仓、清仓）的滑点；限价单按挂单价成交，不加滑点。
    market_slippage_bps: float = 2.0
    # 卖出时的监管费，近似值。
    sell_fee_bps: float = 0.3


@dataclass(frozen=True)
class Config:
    params: GridParams = field(default_factory=GridParams)
    capital: float = 50_000.0
    flat_at_close: bool = True
    costs: Costs = field(default_factory=Costs)


class Trade(NamedTuple):
    ts: int
    side: str
    kind: str  # grid | base | exit
    price: float
    shares: int
    fee: float


@dataclass
class Result:
    capital: float
    trades: list[Trade] = field(default_factory=list)
    days: list[date] = field(default_factory=list)
    equity: list[float] = field(default_factory=list)  # 每个交易日收盘后的净值
    exposure: list[float] = field(default_factory=list)  # 每日平均持仓市值 / 本金
    max_drawdown: float = 0.0
    cash: float = 0.0
    shares: int = 0
    traded_days: int = 0
    round_trips: int = 0


def to_daily(days: dict[date, list[Bar]]) -> list[Daily]:
    return [Daily(d, b[0].open, max(x.high for x in b), min(x.low for x in b), b[-1].close) for d, b in days.items()]


def past_range(lookback: int = 5, mult: float = 1.0) -> Bounds:
    """可实际执行：以昨收为中心，宽度 = 过去几天平均日内波幅 × 倍数。只用开盘前已知的数据。"""

    def bounds(_day: date, past: list[Daily]) -> tuple[float, float] | None:
        if len(past) < lookback:
            return None
        width = mult * sum((d.high - d.low) / d.close for d in past[-lookback:]) / lookback
        mid = past[-1].close
        return mid * (1 - width / 2), mid * (1 + width / 2)

    return bounds


def noisy_truth(actual: list[Daily], error: float, seed: int = 7) -> Bounds:
    """用到当天真实高低点，只能衡量「判断要多准」，不是策略收益。

    error 是误差占当天真实波幅的比例；上下沿各自独立偏移，方向随机。
    """
    truth = {d.day: d for d in actual}

    def bounds(day: date, _past: list[Daily]) -> tuple[float, float] | None:
        d = truth[day]
        rng = random.Random(f"{seed}:{day}")
        width = d.high - d.low
        lower = d.low + width * error * rng.uniform(-1, 1)
        upper = d.high + width * error * rng.uniform(-1, 1)
        return (lower, upper) if upper > lower * 1.001 else None

    return bounds


def run(days: dict[date, list[Bar]], bounds: Bounds, cfg: Config, trade_from: date | None = None) -> Result:
    """逐日回放。trade_from 之前的日子只用来提供历史波幅，不交易。"""
    res = Result(capital=cfg.capital, cash=cfg.capital)
    past: list[Daily] = []
    peak = cfg.capital
    slip = cfg.costs.market_slippage_bps / 1e4

    def book(ts: int, side: str, kind: str, price: float, shares: int) -> None:
        fee = estimated_commission(shares, price)
        if side == "SELL":
            fee += shares * price * cfg.costs.sell_fee_bps / 1e4
        sign = 1 if side == "BUY" else -1
        res.cash -= sign * shares * price + fee
        res.shares += sign * shares
        res.trades.append(Trade(ts, side, kind, price, shares, fee))

    def market(ts: int, shares: int, price: float, kind: str) -> None:
        if shares:
            book(ts, "BUY" if shares > 0 else "SELL", kind, price * (1 + slip if shares > 0 else 1 - slip), abs(shares))

    for daily, bars in zip(to_daily(days), days.values()):
        if trade_from and daily.day < trade_from:
            past.append(daily)
            continue
        zone = bounds(daily.day, past)
        grid = None
        held_value = 0.0
        if zone:
            # 预算不超过当前净值，亏了不加杠杆。
            budget = min(cfg.capital, res.cash + res.shares * bars[0].open)
            grid = GridDay(*zone, budget, cfg.params, carried=res.shares)
            market(bars[0].ts, grid.start(bars[0].open), bars[0].open, "base")
            res.traded_days += 1
            orders = grid.orders()
        for bar in bars:
            if grid:
                hit = False
                for o in orders:
                    if o.side == "BUY" and bar.low < o.price:
                        if res.cash < o.shares * o.price * 1.001 + 1:
                            continue  # 隔夜持仓占用了现金，买不起就跳过
                        book(bar.ts, "BUY", "grid", min(o.price, bar.open), o.shares)
                    elif o.side == "SELL" and bar.high > o.price:
                        book(bar.ts, "SELL", "grid", max(o.price, bar.open), o.shares)
                        res.round_trips += 1
                    else:
                        continue
                    grid.on_fill(o)
                    hit = True
                before = grid.price
                action = grid.on_close(bar.close)
                market(bar.ts, action, bar.close, "base" if action > 0 else "exit")
                if hit or action or before != bar.close:
                    orders = grid.orders()
            value = res.shares * bar.close
            held_value += value
            equity = res.cash + value
            peak = max(peak, equity)
            res.max_drawdown = max(res.max_drawdown, 1 - equity / peak)
        if cfg.flat_at_close:
            market(bars[-1].ts, -res.shares, bars[-1].close, "exit")
        res.days.append(daily.day)
        res.equity.append(res.cash + res.shares * bars[-1].close)
        res.exposure.append(held_value / len(bars) / cfg.capital)
        past.append(daily)
    return res


def t_stat(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    mean = sum(xs) / len(xs)
    var = sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)
    return mean / (var / len(xs)) ** 0.5 if var else 0.0


def daily_edge(res: Result, days: dict[date, list[Bar]], cfg: Config) -> tuple[list[float], float]:
    """每天相对「全程保持同样平均仓位」的超额（占本金），以及那个对照的总收益。

    网格平时只有一部分资金在股票里。直接和满仓持有比，涨市里吃亏、跌市里占便宜，
    都不是网格的功劳；这个对照把涨跌本身扣掉。
    """
    daily = {d.day: d for d in to_daily(days)}
    order = list(daily)
    steps = []
    for day in res.days:
        i = order.index(day)
        base = daily[day].open if cfg.flat_at_close or i == 0 else daily[order[i - 1]].close
        steps.append(daily[day].close / base - 1)
    pnl = [b - a for a, b in zip([res.capital, *res.equity], res.equity)]
    avg = sum(res.exposure) / len(res.exposure)
    same = [avg * step for step in steps]
    return [p / res.capital - q for p, q in zip(pnl, same)], sum(same)


def summary(res: Result, days: dict[date, list[Bar]], cfg: Config) -> dict[str, float]:
    """收益都以初始本金为分母，不复利。"""
    edge, same = daily_edge(res, days, cfg)
    return {
        "return": res.equity[-1] / res.capital - 1,
        "buy_hold": days[res.days[-1]][-1].close / days[res.days[0]][0].open - 1,
        "same_exposure": same,
        "edge": sum(edge),
        "edge_t": t_stat(edge),
        "max_drawdown": res.max_drawdown,
        "avg_exposure": sum(res.exposure) / len(res.exposure),
        "round_trips": res.round_trips,
        "trades": len(res.trades),
        "fees": sum(t.fee for t in res.trades) / res.capital,
        "days": res.traded_days,
    }
