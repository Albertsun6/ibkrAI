"""实盘单独的核对（ADR-0042）。发单仍走 guard.py 那一个出口，这里只管实盘和模拟盘不一样的地方。

模拟盘用 guard.PAPER，两套不混：端口、客户端编号、账本、锁都各是各的。
不限制做多大：股数、金额由用户在提交时的确认框里定。这里只保证发出去的就是用户确认过的那一份。
计划改过一个字，指纹就对不上，要重新确认。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ibkr_engine.account_ledger import classify_accounts
from ibkr_engine.grid.auto_trade import mark

PORTS = frozenset({4001, 7496})
CLIENT_ID = 77


@dataclass(frozen=True)
class Live:
    account: str = field(repr=False)
    confirmed: Callable[[], dict[str, str]] = field(repr=False)  # 用户确认过的：计划编号 → 指纹

    name = "live"
    label = "实盘"
    client_id = CLIENT_ID
    kinds = frozenset({1})  # 只用实时行情
    keeps = True            # 行情断了，已挂的单留着
    brakes = False          # 急涨急跌、保证金余量不管，用户 2026-12-29 定的

    @property
    def ports(self) -> frozenset[int]:
        return PORTS

    def account_error(self, accounts: list[str]) -> str:
        if classify_accounts(accounts) != "live":
            return "登录的不是实盘账户"
        return "" if accounts == [self.account] else "登录的不是你设的那个账户"

    def most(self, plan: dict[str, Any], sec_type: str) -> int:
        """单张单最多多少：确认过的股数。"""
        return int(plan.get("most", plan["shares"]))

    def wants(self, plan: dict[str, Any]) -> bool:
        return mark(plan) in self.confirmed().get(plan["plan_id"], "").split()  # 盘中改的那几秒，改前改后两份都算

    def plan_error(self, plan: dict[str, Any]) -> str:
        return "" if self.wants(plan) else "这条没有经你确认，要重新提交"

    def entry_error(self, ledger: Any, po: Any) -> str:
        """进场单另外要过的。止盈、止损、平仓只减仓，不受这几条限制。"""
        plan = ledger.runners[po.plan_id].plan
        return self.plan_error(plan) or ledger.feed_error(plan["symbol"])
