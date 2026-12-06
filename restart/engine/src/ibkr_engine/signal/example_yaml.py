"""示例策略：读 YAML 规则。不是峰哥的真实交易规则。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.models import Position, Quote, Signal


class ExampleYamlStrategy:
    """EXAMPLE ONLY。决策理由里会写明「这不是峰哥的真实交易规则」。"""

    example = True

    def __init__(self, path: Path) -> None:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ValueError(f"策略文件不是映射：{path}")
        meta = raw.get("meta") or {}
        self.id = str(meta.get("id") or "example_threshold")
        self.title = str(meta.get("title") or "示例策略")
        self.warning = str(meta.get("warning") or "本文件是示例，不是峰哥的真实交易规则。")
        self._universe = [_spec(u) for u in (raw.get("universe") or [])]
        self._rules = [r for r in (raw.get("rules") or []) if r.get("enabled", True)]

    def universe(self) -> list[ContractSpec]:
        return list(self._universe)

    def evaluate(
        self,
        quotes: dict[str, Quote],
        positions: dict[str, Position],
    ) -> list[Signal]:
        out: list[Signal] = []
        for rule in self._rules:
            symbol = str(rule.get("symbol") or "").upper()
            quote = quotes.get(symbol)
            if quote is None or quote.last <= 0:
                continue
            ref = float(rule.get("reference_price") or 0)
            if ref <= 0:
                continue
            cheap = ref * (1.0 - float(rule.get("buy_below_pct") or 0) / 100.0)
            rich = ref * (1.0 + float(rule.get("sell_above_pct") or 0) / 100.0)
            if quote.last <= cheap:
                target = float(rule.get("target_qty_when_cheap") or 0)
                band = "低于参考价"
            elif quote.last >= rich:
                target = float(rule.get("target_qty_when_rich") or 0)
                band = "高于参考价"
            else:
                target = float(rule.get("target_qty_inside_band") or 0)
                band = "落在区间内"
            pct = (quote.last / ref - 1.0) * 100.0
            note = (
                f"{band}：最新价 {quote.last:.2f}，参考价 {ref:.2f}，偏离 {pct:+.2f}%。"
                f"{self.warning}"
            )
            out.append(
                Signal(
                    strategy_id=self.id,
                    rule_id=str(rule.get("id") or f"EXAMPLE-{symbol}"),
                    symbol=symbol,
                    con_id=int(rule.get("con_id") or quote.con_id or 0),
                    target_qty=target,
                    last_price=quote.last,
                    note=note,
                    example=True,
                )
            )
        return out


def _spec(raw: Any) -> ContractSpec:
    return ContractSpec(
        symbol=str(raw.get("symbol") or "").upper(),
        con_id=int(raw.get("con_id") or 0),
        sec_type=str(raw.get("sec_type") or "STK"),
        exchange=str(raw.get("exchange") or "SMART"),
        currency=str(raw.get("currency") or "USD"),
    )
