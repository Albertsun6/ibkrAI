from __future__ import annotations

from ibkr_engine.models import OrderIntent, Position
from ibkr_engine.risk import check_risk, explain_risk


def _intent(**kwargs) -> OrderIntent:
    base = dict(
        idempotency_key="k",
        strategy_id="example_threshold",
        rule_id="EXAMPLE-AAPL-BAND",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=10,
        order_type="LMT",
        limit_price=190,
        reason="test",
        target_qty=10,
        current_qty=0,
        notional_usd=1900,
        example=True,
    )
    base.update(kwargs)
    return OrderIntent(**base)


def test_large_notional_is_not_blocked(cfg):
    intent = _intent(notional_usd=20000, qty=100, target_qty=100)
    verdict = check_risk(intent, [], 0.0, cfg)
    assert verdict.ok
    assert verdict.gate == "ok"


def test_large_share_count_is_not_blocked(cfg):
    intent = _intent(target_qty=800, qty=800, notional_usd=1000)
    verdict = check_risk(intent, [], 0.0, cfg)
    assert verdict.ok


def test_large_position_notional_is_not_blocked(cfg):
    pos = [Position("AAPL", 265598, qty=0, market_price=200)]
    intent = _intent(target_qty=400, qty=400, notional_usd=80000)
    verdict = check_risk(intent, pos, 0.0, cfg)
    assert verdict.ok


def test_daily_loss_is_not_blocked(cfg):
    verdict = check_risk(_intent(), [], -3000.0, cfg)
    assert verdict.ok
    worse = check_risk(_intent(), [], -99999.0, cfg)
    assert worse.ok


def test_explain_risk_has_no_dollar_caps(cfg):
    rows = explain_risk(_intent(notional_usd=80000, target_qty=800), [], -3000.0, cfg, drafts_today=1)
    gates = {row["gate"] for row in rows}
    assert "single_order" not in gates
    assert "position_qty" not in gates
    assert "position_notional" not in gates
    assert "daily_loss" not in gates
    assert "daily_draft_count" in gates
