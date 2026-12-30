"""每种标的的最小变动、成本和撮合步长；一条计划和它的行情。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np  # 只写类型用；下单程序那套环境里没有 numpy


@dataclass(frozen=True)
class Spec:
    symbol: str
    tick: float
    prec: int
    mult: int
    gmin: float  # 网格每格至少多宽，再窄不够付成本
    fee: float  # 每股 / 每手每边
    slip_stop: float
    slip_mkt: float
    hop: float  # 行情路径每步最大价差


SPCX = Spec("SPCX", 0.01, 2, 1, 0.05, 0.005, 0.03, 0.01, 0.10)
MNQ = Spec("MNQ", 0.25, 2, 2, 4.0, 0.62, 0.5, 0.25, 4.0)


@dataclass(frozen=True)
class Plan:
    day: object
    L: float
    H: float
    eL: float
    eH: float
    stop_low: float
    stop_high: float
    edge: int  # 两头每档几股
    cell: int  # 中间每格几股


@dataclass
class Session:
    start: int  # UTC 秒
    end: int
    step: int  # 执行线的秒数
    bars: np.ndarray  # 列：ts(起始秒) o h l c v
    pre: np.ndarray  # 开始前当天的 1 分钟线，列：ts o h l c v wap
    mins: np.ndarray  # 计划时段内的 1 分钟线，同上


def spec_for(symbol, price, dev):
    """SPCX 和 MNQ 用回测过的数；其他股票照 SPCX（约 150 美元）按股价折算，没有用旧数据核对过。"""
    if symbol == "MNQ":
        s = MNQ
    elif symbol == "SPCX":
        s = SPCX
    else:
        k = price / 150
        s = replace(
            SPCX, symbol=symbol, gmin=max(0.02, 0.05 * k), slip_stop=max(0.01, 0.03 * k), slip_mkt=max(0.01, 0.01 * k),
            hop=max(0.01, 0.10 * k),
        )  # fmt: skip
    return replace(s, hop=min(s.hop, max(s.tick, dev / 2)))  # 一步别跨过两档挂单


def lots(strategy, shares):
    """两头每档、中间每格各几股。和页面 auto-trade-math.js 的 lots 同一算法。

    网格四格里两格买、两格卖，不会同时拿着：跌到底是两头三档加两格，涨到顶也是，凑起来就是总股数。
    """
    if strategy == "1":
        return shares // 3, 0
    edge = shares * 14 // 51
    return edge, (shares - 3 * edge) // 2
