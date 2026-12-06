"""ibapi 10.x 把股数、成交量、盘口数量改成 Decimal。

JSON 不认识 Decimal。这里收成 float：3.5761 保持 3.5761，空值和未设置的哨兵收成默认值。
未设置的哨兵是 Decimal(2**127 - 1)，float 之后大约 1.7e38，不能当成真实数量。
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Any

# 大于这个绝对值就当 IB 的未设置哨兵，不当成股数或成交量。
_UNSET_ABS = Decimal("1e18")


def ib_size(value: Any, default: float | None = 0.0) -> float | None:
    """Decimal / int / float → float。空、非数字、非有限、哨兵 → default。"""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        if not value.is_finite() or abs(value) >= _UNSET_ABS:
            return default
        return float(value)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number) or abs(number) >= float(_UNSET_ABS):
        return default
    return number
