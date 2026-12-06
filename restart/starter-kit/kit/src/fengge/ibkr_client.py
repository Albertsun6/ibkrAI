"""Official IBKR access via ib_async against IB Gateway / TWS.

Client Portal Gateway can be swapped in later; this module talks TWS API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from fengge.config import AppConfig
from fengge.models import Holding, NewsItem, ProposedOrder, Quote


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
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self._ib = None

    def connect(self) -> None:
        from ib_async import IB

        self._ib = IB()
        self._ib.connect(
            self.cfg.ibkr_host,
            self.cfg.ibkr_port,
            clientId=self.cfg.ibkr_client_id,
            timeout=self.cfg.ibkr_timeout_sec,
            readonly=False,
        )

    def disconnect(self) -> None:
        if self._ib:
            self._ib.disconnect()

    def positions(self) -> list[Holding]:
        assert self._ib is not None
        out: list[Holding] = []
        for pos in self._ib.positions(self.cfg.ibkr_account or ""):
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

        assert self._ib is not None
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
        trade = self._ib.placeOrder(
            contract,
            LimitOrder(order.side, order.qty, order.limit_price),
        )
        self._ib.sleep(0.6)
        oid = str(getattr(trade.order, "orderId", "") or "")
        fill = None
        if trade.fills:
            fill = float(trade.fills[-1].execution.price)
        return oid, fill

    def cancel_all(self) -> int:
        assert self._ib is not None
        open_trades = list(self._ib.openTrades())
        for trade in open_trades:
            self._ib.cancelOrder(trade.order)
        return len(open_trades)


def make_ibkr(cfg: AppConfig) -> IBKRClient:
    if cfg.mock_ibkr:
        return MockIBKRClient()
    return LiveIBKRClient(cfg)
