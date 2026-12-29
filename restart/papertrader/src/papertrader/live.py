"""实盘单独的核对（ADR-0042）。发单仍走 guard.py 那一个出口，这里只多加条件，不替换那边的任何一条。

模拟盘用 guard.PAPER，两套不混：端口、客户端编号、账本、锁都各是各的。
每次启动只认用户在确认框里看过的那一条计划；计划改过一个字，指纹就对不上，要重新启动。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.grid.auto_trade import mark

PORTS = frozenset({4001, 7496})
CLIENT_ID = 77
MOST = 30  # 单条计划、单张单最多多少股。用户定的，写死
TESTED = Path.home() / ".ibkr-engine-paper" / "auto_trade" / "selftest_ok.json"


@dataclass(frozen=True)
class Live:
    account: str = field(repr=False)
    plan_id: str = ""
    mark: str = ""

    name = "live"
    label = "实盘"
    client_id = CLIENT_ID
    max_qty = {"STK": MOST}
    kinds = frozenset({1})  # 只用实时行情

    @property
    def ports(self) -> frozenset[int]:
        return PORTS

    def account_error(self, accounts: list[str]) -> str:
        if classify_accounts(accounts) != "live":
            return "登录的不是实盘账户"
        return "" if accounts == [self.account] else "登录的不是你设的那个账户"

    def wants(self, plan: dict[str, Any]) -> bool:
        return plan["plan_id"] == self.plan_id and mark(plan) == self.mark

    def plan_error(self, plan: dict[str, Any]) -> str:
        if not self.wants(plan):
            return "这条没有经你确认，要重新启动"
        if plan["strategy"] != "1":
            return "实盘只开放「区间」"
        if plan["shares"] > MOST:
            return f"实盘每条最多 {MOST} 股"
        return ""

    def entry_error(self, ledger: Any, po: Any) -> str:
        """进场单另外要过的。止盈、止损、平仓只减仓，不受这几条限制。"""
        r = ledger.runners[po.plan_id]
        if error := self.plan_error(r.plan):
            return error
        if any(x.running and x is not r for x in ledger.runners.values()):
            return "实盘同时只跑一条"
        return ledger.feed_error(r.plan["symbol"])


def selftest_error(code: str) -> str:
    """模拟盘自检要用同一版程序跑通过。"""
    try:
        ok = json.loads(TESTED.read_text(encoding="utf-8")).get("code") == code
    except (OSError, ValueError, AttributeError):
        ok = False
    return "" if ok else "这一版还没在模拟盘跑通自检，先跑 selftest.py"
