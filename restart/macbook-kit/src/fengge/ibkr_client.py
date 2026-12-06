"""Official IBKR access via ib_async against IB Gateway / TWS.

Client Portal Gateway can be swapped in later; this module talks TWS API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Protocol

from fengge.config import AppConfig
from fengge.models import Holding, NewsItem, ProposedOrder, Quote
from fengge.paper_only import (
    PAPER_HOST,
    PAPER_PORT,
    PaperOnlyViolation,
    check_accounts,
    check_host,
    check_order_account,
    check_port,
)


class IBKRClient(Protocol):
    def connect(self) -> None: ...
    def disconnect(self) -> None: ...
    def positions(self) -> list[Holding]: ...
    def quotes(self, symbols: list[str]) -> list[Quote]: ...
    def news(self) -> list[NewsItem]: ...
    def place_limit(self, order: ProposedOrder) -> tuple[str, float | None]: ...
    def cancel_all(self) -> int: ...


@dataclass
class MockIBKRClient:
    holdings: list[Holding] = field(default_factory=list)
    quote_map: dict[str, Quote] = field(default_factory=dict)
    news_items: list[NewsItem] = field(default_factory=list)
    placed: list[ProposedOrder] = field(default_factory=list)
    cancelled: int = 0
    paper: bool = True
    next_id: int = 1
    account: str = "DU0000000"

    def verify_paper(self) -> str:
        return self.account

    def connect(self) -> None:
        if not self.holdings:
            self.holdings = [
                Holding("AAPL", 80, 175.0, tag="长期"),
                Holding("TSLA", 40, 240.0, tag="波段"),
                Holding("SPY", 20, 520.0, tag="长期"),
            ]
        if not self.quote_map:
            now = datetime.now(timezone.utc).isoformat()
            self.quote_map = {
                "AAPL": Quote("AAPL", 189.4, 184.0, 2.93, now),
                "TSLA": Quote("TSLA", 248.2, 255.0, -2.67, now),
                "SPY": Quote("SPY", 571.1, 568.0, 0.55, now),
                "QQQ": Quote("QQQ", 492.0, 490.0, 0.41, now),
            }
        if not self.news_items:
            self.news_items = [
                NewsItem(
                    source="IBKR Briefing.com",
                    title="Apple raised to Buy, PT $220",
                    url="https://www.briefing.com/",
                    published_at=datetime.now(timezone.utc).isoformat(),
                    summary="Analyst upgrade on iPhone demand.",
                    symbols=["AAPL"],
                ),
                NewsItem(
                    source="IBKR DJ Brief",
                    title="Tesla delivery chatter overnight",
                    url="https://www.dowjones.com/",
                    published_at=datetime.now(timezone.utc).isoformat(),
                    summary="Mixed commentary on deliveries.",
                    symbols=["TSLA"],
                ),
            ]

    def disconnect(self) -> None:
        return

    def positions(self) -> list[Holding]:
        return list(self.holdings)

    def quotes(self, symbols: list[str]) -> list[Quote]:
        out = []
        for sym in symbols:
            if sym.upper() in self.quote_map:
                out.append(self.quote_map[sym.upper()])
        return out

    def news(self) -> list[NewsItem]:
        return list(self.news_items)

    def place_limit(self, order: ProposedOrder) -> tuple[str, float | None]:
        oid = f"MOCK-{self.next_id}"
        self.next_id += 1
        self.placed.append(order)
        return oid, order.limit_price

    def cancel_all(self) -> int:
        n = len(self.placed)
        self.cancelled += n
        self.placed.clear()
        return n


class LiveIBKRClient:
    """通过 ib_async 连本机 IB Gateway（模拟账户）。

    只连模拟账户（paper_only.py）：
    - 主机和端口写死为 127.0.0.1:4002，不读配置；
    - 连上后读 managedAccounts()，任何一个账户不是 DU 开头或是真实账户，立刻断开并抛 PaperOnlyViolation；
    - 每次下单前再读一次账户并核对，订单显式带上这个模拟账户号。
    """

    def __init__(self, cfg: AppConfig, ib_factory: Callable[[], Any] | None = None) -> None:
        self.cfg = cfg
        self._ib = None
        self._ib_factory = ib_factory
        self.account: str | None = None

    def _make_ib(self):
        if self._ib_factory is not None:
            return self._ib_factory()
        from ib_async import IB

        return IB()

    def connect(self) -> None:
        host = check_host(PAPER_HOST)
        port = check_port(PAPER_PORT)
        self._ib = self._make_ib()
        self._ib.connect(
            host,
            port,
            clientId=self.cfg.ibkr_client_id,
            timeout=self.cfg.ibkr_timeout_sec,
            readonly=False,
        )
        try:
            self.account = check_accounts(self._ib.managedAccounts())
        except PaperOnlyViolation:
            self._safe_disconnect()
            raise

    def _safe_disconnect(self) -> None:
        try:
            if self._ib is not None:
                self._ib.disconnect()
        finally:
            self._ib = None
            self.account = None

    def verify_paper(self) -> str:
        """下单前再核对一次：连接仍在、账户仍是同一个模拟账户。"""
        if self._ib is None or self.account is None:
            raise PaperOnlyViolation("还没有连上并确认模拟账户，拒绝下单")
        try:
            current = check_accounts(self._ib.managedAccounts())
            check_order_account(current, self.account)
        except PaperOnlyViolation:
            self._safe_disconnect()
            raise
        return current

    def disconnect(self) -> None:
        self._safe_disconnect()

    def positions(self) -> list[Holding]:
        assert self._ib is not None
        out: list[Holding] = []
        for pos in self._ib.positions(self.account or ""):
            c = pos.contract
            out.append(
                Holding(
                    symbol=c.symbol,
                    qty=float(pos.position),
                    avg_cost=float(pos.avgCost) if pos.avgCost is not None else None,
                    sec_type=c.secType,
                    expiry=getattr(c, "lastTradeDateOrContractMonth", None),
                    strike=getattr(c, "strike", None),
                    right=getattr(c, "right", None),
                )
            )
        return out

    def quotes(self, symbols: list[str]) -> list[Quote]:
        from ib_async import Stock

        assert self._ib is not None
        now = datetime.now(timezone.utc).isoformat()
        out: list[Quote] = []
        for sym in symbols:
            contract = Stock(sym, "SMART", "USD")
            self._ib.qualifyContracts(contract)
            ticker = self._ib.reqMktData(contract, "", True, False)
            self._ib.sleep(0.4)
            last = ticker.marketPrice()
            prev = ticker.close
            change = None
            if last and prev:
                change = (float(last) - float(prev)) / float(prev) * 100
            out.append(
                Quote(
                    symbol=sym.upper(),
                    last=float(last) if last == last and last is not None else None,
                    prev_close=float(prev) if prev is not None else None,
                    change_pct=change,
                    updated_at=now,
                )
            )
            self._ib.cancelMktData(contract)
        return out

    def news(self) -> list[NewsItem]:
        assert self._ib is not None
        items: list[NewsItem] = []
        try:
            providers = self._ib.reqNewsProviders()
            codes = "+".join(p.code for p in providers[:4]) if providers else ""
        except Exception:
            codes = ""
        try:
            headlines = self._ib.reqHistoricalNews(0, codes, "", "", 15) if codes else []
        except Exception:
            headlines = []
        for h in headlines or []:
            items.append(
                NewsItem(
                    source=getattr(h, "providerCode", "IBKR") or "IBKR",
                    title=getattr(h, "headline", "") or "",
                    url="",
                    published_at=str(getattr(h, "time", "") or ""),
                    summary="",
                    symbols=[],
                )
            )
        return items

    def place_limit(self, order: ProposedOrder) -> tuple[str, float | None]:
        from ib_async import LimitOrder, Option, Stock

        account = self.verify_paper()
        if order.is_option():
            contract = Option(
                order.symbol,
                (order.expiry or "").replace("-", ""),
                float(order.strike or 0),
                order.right or "C",
                "SMART",
                currency="USD",
                multiplier=str(int(order.multiplier or 100)),
            )
        else:
            contract = Stock(order.symbol, "SMART", "USD")
        self._ib.qualifyContracts(contract)
        lmt = LimitOrder(order.side, order.qty, order.limit_price)
        lmt.account = check_order_account(account, self.account)
        trade = self._ib.placeOrder(contract, lmt)
        self._ib.sleep(0.6)
        oid = str(getattr(trade.order, "orderId", "") or "")
        fill = None
        if trade.fills:
            fill = float(trade.fills[-1].execution.price)
        return oid, fill

    def cancel_all(self) -> int:
        """一键停止：撤掉模拟账户里所有未成交挂单（reqGlobalCancel），返回本连接看到的挂单数。"""
        self.verify_paper()
        open_trades = list(self._ib.openTrades())
        for trade in open_trades:
            self._ib.cancelOrder(trade.order)
        if hasattr(self._ib, "reqGlobalCancel"):
            self._ib.reqGlobalCancel()
        return len(open_trades)


# 不同进程用不同 clientId，避免同一个 clientId 同时连两次被 IB Gateway 拒绝。
CLIENT_ID_OFFSETS = {"executor": 0, "feed": 1, "bot": 2, "selfcheck": 3}


def make_ibkr(cfg: AppConfig, role: str = "executor") -> IBKRClient:
    if cfg.mock_ibkr:
        return MockIBKRClient()
    from copy import copy

    scoped = copy(cfg)
    scoped.ibkr_client_id = int(cfg.ibkr_client_id) + CLIENT_ID_OFFSETS.get(role, 0)
    return LiveIBKRClient(scoped)
