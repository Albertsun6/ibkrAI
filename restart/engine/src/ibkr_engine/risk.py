"""风险检查。金额、股数、当天亏损上限已按峰哥 2026-10-04 的决定取消，不换新数字。

不通过的情况不再来自这些上限。调用方仍可拿逐项说明；说明里只保留规则草稿的每日张数。
"""

from __future__ import annotations

from ibkr_engine.config import EngineConfig
from ibkr_engine.models import OrderIntent, Position, RiskVerdict


def check_risk(
    intent: OrderIntent,
    positions: list[Position],
    daily_pnl: float,
    cfg: EngineConfig,
) -> RiskVerdict:
    """不再按单笔金额、单标的股数、单标的名义或当天亏损拦截。"""
    del positions, daily_pnl, cfg
    return RiskVerdict(ok=True, gate="ok", message="通过", notional_usd=intent.notional_usd)


def explain_risk(
    intent: OrderIntent,
    positions: list[Position],
    daily_pnl: float,
    cfg: EngineConfig,
    *,
    drafts_today: int = 0,
    max_drafts_per_day: int = 5,
) -> list[dict]:
    """规则草稿仍显示今天出了几张。对话草稿不走这道张数上限。"""
    del intent, positions, daily_pnl, cfg
    return [
        _line(
            "daily_draft_count",
            drafts_today < max_drafts_per_day,
            float(drafts_today),
            float(max_drafts_per_day),
            "今日规则草稿张数",
        )
    ]


def _line(gate: str, ok: bool, used: float, limit: float, label: str) -> dict:
    remaining = limit - used
    return {
        "gate": gate,
        "ok": ok,
        "label": label,
        "used": used,
        "limit": limit,
        "remaining": remaining,
        "message": f"{label} {used:,.2f} / 上限 {limit:,.2f}，还剩 {remaining:,.2f}",
    }
