from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

Side = Literal["BUY", "SELL"]
AssetType = Literal["stock", "option"]
OrderStatus = Literal[
    "proposed",
    "blocked",
    "pending_review",
    "cancelled",
    "modified",
    "submitted",
    "filled",
    "rejected",
]


@dataclass
class NewsItem:
    source: str
    title: str
    url: str = ""
    published_at: str = ""
    summary: str = ""
    content_hash: str = ""
    symbols: list[str] = field(default_factory=list)
    score: float = 0.0
    first_seen: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Quote:
    symbol: str
    last: float | None = None
    prev_close: float | None = None
    change_pct: float | None = None
    updated_at: str = ""


@dataclass
class Holding:
    symbol: str
    qty: float
    avg_cost: float | None = None
    sec_type: str = "STK"
    expiry: str | None = None
    strike: float | None = None
    right: str | None = None
    tag: str = "长期"


@dataclass
class ProposedOrder:
    symbol: str
    side: Side
    qty: float
    limit_price: float
    reason: str
    asset_type: AssetType = "stock"
    expiry: str | None = None
    strike: float | None = None
    right: str | None = None
    multiplier: float = 1.0
    order_type: str = "LMT"

    def underlying(self) -> str:
        return self.symbol.upper()

    def is_option(self) -> bool:
        return self.asset_type == "option"

    def is_same_day_option(self, today: date) -> bool:
        if not self.is_option() or not self.expiry:
            return False
        return date.fromisoformat(self.expiry) == today

    def notional_usd(self) -> float:
        """Stocks: qty * limit. Options: premium (limit * qty * multiplier)."""
        if self.is_option():
            return abs(self.qty) * abs(self.limit_price) * (self.multiplier or 100)
        return abs(self.qty) * abs(self.limit_price)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ProposedOrder":
        asset = str(raw.get("asset_type") or raw.get("sec_type") or "stock").lower()
        if asset in {"opt", "option"}:
            asset = "option"
        else:
            asset = "stock"
        side = str(raw.get("side", "BUY")).upper()
        if side not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        multiplier = float(raw.get("multiplier") or (100 if asset == "option" else 1))
        return cls(
            symbol=str(raw["symbol"]).upper(),
            side=side,  # type: ignore[arg-type]
            qty=float(raw["qty"]),
            limit_price=float(raw["limit_price"]),
            reason=str(raw.get("reason") or ""),
            asset_type=asset,  # type: ignore[arg-type]
            expiry=raw.get("expiry"),
            strike=float(raw["strike"]) if raw.get("strike") not in (None, "") else None,
            right=raw.get("right"),
            multiplier=multiplier,
            order_type=str(raw.get("order_type") or "LMT").upper(),
        )


@dataclass
class GuardDecision:
    allowed: bool
    reason: str = ""
    notional_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UsageSnapshot:
    window_5h_invocations: int = 0
    window_5h_tokens: int = 0
    week_invocations: int = 0
    week_tokens: int = 0
    warn: bool = False
    hard_capped: bool = False
    warn_reasons: list[str] = field(default_factory=list)
    hard_reasons: list[str] = field(default_factory=list)
    as_of: str = ""


@dataclass
class BriefingResult:
    kind: str
    title: str
    body: str
    orders: list[ProposedOrder] = field(default_factory=list)
    raw: str = ""
    estimated_tokens: int = 0
