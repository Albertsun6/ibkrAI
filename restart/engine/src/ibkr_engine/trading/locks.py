"""按合约维度的进程内串行互斥锁（叶子模块，零业务依赖，用于打破循环依赖）。"""

from __future__ import annotations

import threading
from typing import Any

_CONTRACT_LOCKS_GUARD = threading.Lock()
_CONTRACT_LOCKS: dict[tuple[str, int, str], threading.Lock] = {}


def _contract_lock(account_mode: str, con_id: int, symbol: str) -> threading.Lock:
    key = (str(account_mode or "paper").lower(), int(con_id or 0), str(symbol or "").upper())
    with _CONTRACT_LOCKS_GUARD:
        lk = _CONTRACT_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _CONTRACT_LOCKS[key] = lk
        return lk


def flatten_contract_lock(rt: Any, prepared: Any) -> threading.Lock:
    """供 order_ticket_commit 在整段先撤后平 + 发单临界区持有的按合约串行锁。"""
    acc_mode = str(getattr(rt.cfg, "account_mode", "paper") or "paper")
    return _contract_lock(acc_mode, int(getattr(prepared, "con_id", 0) or 0), str(getattr(prepared, "symbol", "") or ""))
