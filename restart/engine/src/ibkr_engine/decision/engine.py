"""策略信号到意向草稿的纯函数决策转换层（不触碰券商写接口）。"""

from __future__ import annotations

from ibkr_engine.clock import Clock, SystemClock
from ibkr_engine.models import OrderIntent, Position, Signal


def decide(
    signals: list[Signal],
    positions: list[Position],
    clock: Clock | None = None,
) -> list[OrderIntent]:
    """把目标仓位和现仓的差额写成意向单，并附上人能读的决策理由。"""
    clk = clock or SystemClock()
    day = clk.today_et().isoformat()
    by_symbol = {p.symbol: p for p in positions}
    intents: list[OrderIntent] = []
    for sig in signals:
        current = by_symbol.get(sig.symbol)
        current_qty = current.qty if current else 0.0
        delta = sig.target_qty - current_qty
        if abs(delta) < 1e-9:
            continue
        side = "BUY" if delta > 0 else "SELL"
        qty = abs(delta)
        # 示例策略：限价略偏离最新价，避免看起来像市价单。
        offset = 0.001
        limit = sig.last_price * (1.0 - offset) if side == "BUY" else sig.last_price * (1.0 + offset)
        limit = round(limit, 2)
        notional = qty * sig.last_price
        extra = " 这是示例，不是真实交易规则。" if sig.example else ""
        reason = (
            f"【{sig.strategy_id} / {sig.rule_id}】{sig.symbol} 最新价 {sig.last_price:.2f}。"
            f"{sig.note} 当前仓位 {current_qty:g}，目标 {sig.target_qty:g}，"
            f"差额 {delta:+g} → {side} {qty:g} @ {limit:.2f}（限价）。{extra}"
        )
        key = f"{sig.rule_id}:{day}:{side}:{int(round(qty))}:{int(round(sig.target_qty))}"
        intents.append(
            OrderIntent(
                idempotency_key=key,
                strategy_id=sig.strategy_id,
                rule_id=sig.rule_id,
                symbol=sig.symbol,
                con_id=sig.con_id,
                side=side,
                qty=qty,
                order_type="LMT",
                limit_price=limit,
                reason=reason.strip(),
                target_qty=sig.target_qty,
                current_qty=current_qty,
                notional_usd=notional,
                example=sig.example,
            )
        )
    return intents
