"""手动录入持仓（Flex 还没配好或失败时的兜底）。

文件：data/holdings/manual_holdings.csv（UTF-8，第一行是表头），列：
symbol,asset_type,qty,expiry,strike,right,multiplier,avg_cost,note
- asset_type：stock 或 option
- 期权：symbol 写标的代码（如 TSLA），expiry 写 YYYY-MM-DD，right 写 P 或 C，qty 卖出为负数
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

TEMPLATE = (
    "symbol,asset_type,qty,expiry,strike,right,multiplier,avg_cost,note\n"
    "# 示例（以 # 开头的行会被忽略）：\n"
    "# TSLA,stock,100,,,,1,240,长期\n"
    "# TSLA,option,-2,2026-10-16,220,P,100,3.5,卖出 put\n"
)


def _f(v: str | None) -> float | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def load_manual(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    out: list[dict[str, Any]] = []
    for row in csv.DictReader(lines):
        symbol = (row.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        asset = (row.get("asset_type") or "stock").strip().lower()
        asset = "option" if asset in {"option", "opt"} else "stock"
        out.append(
            {
                "symbol": symbol,
                "underlying": symbol,
                "asset_type": asset,
                "qty": _f(row.get("qty")) or 0.0,
                "multiplier": _f(row.get("multiplier")) or (100.0 if asset == "option" else 1.0),
                "expiry": (row.get("expiry") or "").strip() or None,
                "strike": _f(row.get("strike")),
                "right": ((row.get("right") or "").strip().upper()[:1] or None),
                "mark_price": None,
                "cost_basis_price": _f(row.get("avg_cost")),
                "currency": "USD",
                "note": (row.get("note") or "").strip(),
            }
        )
    return out


def ensure_template(path: Path) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEMPLATE, encoding="utf-8")
