"""拆股、合股：报表里有拆股记录时，把拆股那天还拿着的旧成交换成拆股后的股数和价格。

只换「拆股时还没平掉」的那一段；拆股前已经清仓的成交不动，手动配对和旧报告保持原样。
原始成交的股数、价格不改，倍数另存在 observed_executions.split_factor，配对时才乘。
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timezone
from typing import Any

from ibkr_engine.clock import ET

EPS = 1e-6
_RATIO_RE = re.compile(r"\bSPLIT\s+(\d+(?:\.\d+)?)\s+FOR\s+(\d+(?:\.\d+)?)", re.I)


@dataclass(frozen=True)
class StockSplit:
    symbol: str
    effective_at: str  # UTC ISO，这一刻之前的成交算拆股前
    ratio: float  # 1 拆 8 是 8，10 合 1 是 0.1

    @property
    def key(self) -> str:
        return f"{self.symbol}:{self.effective_at[:10]}:{self.ratio:g}"


def parse_split(attrs: dict[str, str]) -> StockSplit | None:
    """Flex 的 CorporateAction 行：FS 拆股、RS 合股，比例写在说明里（SPLIT 8 FOR 1）。别的公司行动不管。"""
    if (attrs.get("type") or "").strip().upper() not in {"FS", "RS"}:
        return None
    found = _RATIO_RE.search(f"{attrs.get('actionDescription', '')} {attrs.get('description', '')}")
    symbol = (attrs.get("symbol") or "").strip().upper().removesuffix(".OLD")
    raw = (attrs.get("dateTime") or attrs.get("reportDate") or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not found or not symbol or len(digits) < 8:
        return None
    new, old = float(found.group(1)), float(found.group(2))
    if new <= 0 or old <= 0 or new == old:
        return None
    try:
        day = datetime.strptime(digits[:8], "%Y%m%d").date()
        at = datetime.strptime(digits[8:14], "%H%M%S").time() if len(digits) >= 14 else time(0, 0)
    except ValueError:
        return None
    return StockSplit(symbol, datetime.combine(day, at, ET).astimezone(timezone.utc).isoformat(), new / old)


def carried_factors(fills: list[dict[str, Any]], splits: list[StockSplit]) -> dict[str, float]:
    """每笔成交要乘的倍数。fills 按时间排好，带 exec_id、account、symbol、currency、side、qty、at（UTC ISO）。"""
    by_symbol: dict[str, list[StockSplit]] = defaultdict(list)
    for sp in sorted(splits, key=lambda x: x.effective_at):
        by_symbol[sp.symbol].append(sp)
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for f in fills:
        if f["symbol"] in by_symbol:
            groups[(f["account"], f["symbol"], f["currency"])].append(f)
    out: dict[str, float] = {}
    for (_acct, symbol, _ccy), items in groups.items():
        pending = list(by_symbol[symbol])
        pos = 0.0
        held: list[str] = []
        flip: dict[str, tuple[float, float]] = {}  # 反手那笔：平掉的、新开的股数，拆股只乘新开的

        def apply_due(now: str) -> None:
            nonlocal pos
            while pending and pending[0].effective_at <= now:
                ratio = pending.pop(0).ratio
                if abs(pos) > EPS:
                    pos *= ratio
                    for eid in held:
                        if eid in flip:
                            closed, opened = flip[eid]
                            flip[eid] = (closed, opened * ratio)
                            out[eid] = out.get(eid, 1.0) * (closed + opened * ratio) / (closed + opened)
                        else:
                            out[eid] = out.get(eid, 1.0) * ratio

        for f in items:
            apply_due(f["at"])
            before = pos
            pos += f["qty"] if f["side"] in {"BOT", "BUY"} else -f["qty"]
            if abs(pos) <= EPS:
                pos, held = 0.0, []
            elif before * pos < 0:
                held = [f["exec_id"]]
                flip[f["exec_id"]] = (abs(before), abs(pos))
            else:
                held.append(f["exec_id"])
        apply_due("9999")
    return out


def save_splits(conn: Any, splits: tuple | list) -> bool:
    """存下拆股记录，并重算每笔成交的拆股倍数，返回有没有变。每次同步都重算：补进来的旧成交也要算到。"""
    from ibkr_engine.pnl_reports import _normalize_all_fills

    for sp in splits:
        conn.execute(
            "INSERT INTO flex_splits(split_key, symbol, effective_at, ratio) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(split_key) DO UPDATE SET effective_at = excluded.effective_at",
            (sp.key, sp.symbol, sp.effective_at, sp.ratio),
        )
    known = [StockSplit(r["symbol"], r["effective_at"], r["ratio"]) for r in conn.execute("SELECT * FROM flex_splits")]
    if not known:
        return False
    rows = conn.execute("SELECT * FROM observed_executions WHERE sec_type IN ('', 'STK')").fetchall()
    fills = [dict(f, at=f["utc_ts"]) for f in _normalize_all_fills([dict(r, split_factor=1.0) for r in rows]) if f["utc_ts"]]
    want = carried_factors(sorted(fills, key=lambda f: (f["at"], f["exec_id"])), known)
    stale = [r for r in rows if abs(float(r["split_factor"]) - want.get(str(r["exec_id"]), 1.0)) > 1e-9]
    for r in stale:
        conn.execute("UPDATE observed_executions SET split_factor = ? WHERE exec_id = ?", (want.get(str(r["exec_id"]), 1.0), r["exec_id"]))
    return bool(stale)
