"""平仓的整股数量。"""

from __future__ import annotations

import math
from typing import Any

FRACTION_ONLY = "不足 1 股，合天平不了碎股，请到盈透平"


def whole_shares(qty: Any) -> float:
    """平仓只按整股，碎股留下。四舍五入会多平，变成反向开仓。"""
    return float(math.floor(abs(float(qty or 0)) + 1e-6))
