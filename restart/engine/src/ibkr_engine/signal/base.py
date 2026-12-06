from __future__ import annotations

from typing import Protocol

from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.models import Position, Quote, Signal


class Strategy(Protocol):
    id: str
    example: bool

    def universe(self) -> list[ContractSpec]: ...

    def evaluate(
        self,
        quotes: dict[str, Quote],
        positions: dict[str, Position],
    ) -> list[Signal]: ...
