"""借券费：盈透会改已经出过的借券费，同一天同一只股票以最新一次报表为准。"""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def drop_revised_borrow_fees(conn: Any, fees: tuple | list) -> None:
    """编号里带金额，改了金额就是新编号，不删旧行会算两遍。改过的归属跟到新行。"""
    by_day: dict[tuple[str, str], set[str]] = defaultdict(set)
    for bf in fees:
        by_day[(bf.value_date, bf.symbol)].add(bf.fee_key)
    for (day, symbol), keys in by_day.items():
        old = [str(r["fee_key"]) for r in conn.execute("SELECT fee_key FROM flex_borrow_fees WHERE value_date = ? AND symbol = ?", (day, symbol))]
        fresh = sorted(keys - set(old))
        for i, key in enumerate(k for k in old if k not in keys):
            if i < len(fresh):
                conn.execute("UPDATE OR IGNORE ledger_owner_assignments SET target_id = ? WHERE target_kind = 'bf' AND target_id = ?", (fresh[i], key))
            conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = 'bf' AND target_id = ?", (key,))
            conn.execute("DELETE FROM flex_borrow_fees WHERE fee_key = ?", (key,))
