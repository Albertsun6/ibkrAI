"""峰哥确认的 9 条挂单默认规则。原第 8 条已删除，这里不测强制平仓。"""

from __future__ import annotations

from datetime import datetime, timezone

from ibkr_engine.order_policy import (
    GAP_WARNING_ZH,
    GTC_REMINDER_ZH,
    HOW_TO_PLACE_ZH,
    MARGIN_UNAVAILABLE_ZH,
    apply_order_policy,
    option_tick,
    round_option_limit,
    vwra_block_reason,
)

NOW = datetime(2026, 10, 5, 9, 0, tzinfo=timezone.utc)  # 伦敦 10:00 BST，周一


def _spec(**kwargs):
    base = {
        "symbol": "AAPL",
        "sec_type": "STK",
        "exchange": "SMART",
        "currency": "USD",
        "order_type": "LMT",
        "tif": "DAY",
        "outside_rth": False,
        "overnight": False,
        "protective_stop": False,
    }
    base.update(kwargs)
    return base


def test_rule_limit_only_no_market():
    bad = apply_order_policy(_spec(order_type="MKT"), now=NOW, qty=1, raw_limit=10)
    assert not bad.ok
    assert any("市价" in err for err in bad.errors)
    good = apply_order_policy(_spec(), now=NOW, qty=2, raw_limit=10.004)
    assert good.ok
    assert good.order_type == "LMT"
    assert good.limit_price == 10.0


def test_rule_option_limit_and_tick():
    assert option_tick(1.2, penny_pilot=True) == 0.01
    assert option_tick(3.0, penny_pilot=True) == 0.05
    assert option_tick(2.5, penny_pilot=False) == 0.05
    assert option_tick(3.0, penny_pilot=False) == 0.10
    assert round_option_limit(1.234, penny_pilot=True) == 1.23
    assert round_option_limit(3.13, penny_pilot=True) == 3.15
    assert round_option_limit(3.14, penny_pilot=False) == 3.10
    market = apply_order_policy(
        _spec(sec_type="OPT", order_type="MKT", multiplier=100),
        now=NOW,
        qty=1,
        raw_limit=1.23,
    )
    assert not market.ok
    stop = apply_order_policy(
        _spec(sec_type="OPT", order_type="STP", multiplier=100),
        now=NOW,
        qty=1,
        raw_limit=1.23,
    )
    assert not stop.ok
    ok = apply_order_policy(
        _spec(sec_type="OPT", multiplier=100, penny_pilot=False),
        now=NOW,
        qty=1,
        raw_limit=3.14,
    )
    assert ok.ok
    assert ok.order_type == "LMT"
    assert ok.limit_price == 3.10
    assert abs(ok.notional - 3.10 * 100) < 1e-6


def test_rule_tif_day_unless_explicit_gtc():
    default = apply_order_policy(_spec(), now=NOW, qty=1, raw_limit=10)
    assert default.tif == "DAY"
    assert default.gtc_reminder_zh == ""
    omitted = apply_order_policy({k: v for k, v in _spec().items() if k != "tif"}, now=NOW, qty=1, raw_limit=10)
    assert omitted.tif == "DAY"
    gtc = apply_order_policy(_spec(tif="GTC"), now=NOW, qty=1, raw_limit=10)
    assert gtc.ok
    assert gtc.tif == "GTC"
    assert "季度末" in gtc.gtc_reminder_zh
    assert "90 天" in gtc.gtc_reminder_zh
    assert "拆股" in gtc.gtc_reminder_zh
    assert "派息" in gtc.gtc_reminder_zh
    assert "改单" in gtc.gtc_reminder_zh
    assert gtc.gtc_reminder_zh == GTC_REMINDER_ZH


def test_rule_outside_rth_limit_family_only_and_not_for_options():
    plain = apply_order_policy(_spec(), now=NOW, qty=1, raw_limit=10)
    assert plain.outside_rth is False
    lmt = apply_order_policy(_spec(outside_rth=True), now=NOW, qty=1, raw_limit=10)
    assert lmt.ok and lmt.outside_rth is True
    stp_lmt = apply_order_policy(
        _spec(outside_rth=True, order_type="STP LMT", protective_stop=True, stop_price=9),
        now=NOW,
        qty=1,
        raw_limit=8.5,
    )
    assert stp_lmt.ok and stp_lmt.order_type == "STP LMT"
    opt = apply_order_policy(
        _spec(sec_type="OPT", outside_rth=True, multiplier=100),
        now=NOW,
        qty=1,
        raw_limit=1.2,
    )
    assert not opt.ok
    assert any("期权不允许盘前盘后" in err for err in opt.errors)


def test_rule_overnight_only_when_explicit():
    sneaky = apply_order_policy(_spec(tif="OVT"), now=NOW, qty=1, raw_limit=10)
    assert not sneaky.ok
    overnight = apply_order_policy(_spec(overnight=True, tif="GTC"), now=NOW, qty=1, raw_limit=10)
    assert not overnight.ok or overnight.tif == "OVT"
    assert any("不能 GTC" in err or overnight.tif == "OVT" for err in overnight.errors + [""])
    # 显式隔夜 + GTC 必须失败；显式隔夜 + 限价则收成 OVT。
    assert any("不能 GTC" in err for err in overnight.errors)
    ok = apply_order_policy(_spec(overnight=True), now=NOW, qty=1, raw_limit=10)
    assert ok.ok
    assert ok.order_type == "LMT"
    assert ok.tif == "OVT"


def test_rule_preview_fields_and_margin_unavailable():
    result = apply_order_policy(_spec(), now=NOW, qty=3, raw_limit=10)
    assert result.ok
    assert "数量 3" in result.preview_zh
    assert "价格 10.00" in result.preview_zh
    assert "预估金额" in result.preview_zh
    assert MARGIN_UNAVAILABLE_ZH in result.preview_zh
    assert result.margin_zh == "拿不到"
    assert result.how_to_zh == HOW_TO_PLACE_ZH
    assert "经 Gateway 下单" in result.how_to_zh


def test_rule_no_bypass_or_suppress():
    blocked = apply_order_policy(
        _spec(suppress_confirmations=True, bypass_precautions=True),
        now=NOW,
        qty=1,
        raw_limit=10,
    )
    assert not blocked.ok
    assert any("屏蔽" in err or "绕过" in err for err in blocked.errors)


def test_rule_protective_stop_is_stop_limit_with_gap_warning():
    stp = apply_order_policy(_spec(order_type="STP", stop_price=9), now=NOW, qty=1, raw_limit=9)
    assert not stp.ok
    assert any("不用 STP" in err for err in stp.errors)
    ok = apply_order_policy(
        _spec(order_type="STP LMT", protective_stop=True, stop_price=9.5),
        now=NOW,
        qty=1,
        raw_limit=9.2,
    )
    assert ok.ok
    assert ok.order_type == "STP LMT"
    assert ok.gap_warning_zh == GAP_WARNING_ZH
    assert "不成交" in ok.gap_warning_zh


def test_rule_vwra_only_during_london_lse_usd_limit():
    saturday = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)
    closed = vwra_block_reason(
        symbol="VWRA", exchange="LSE", currency="USD", order_type="LMT", tif="DAY", now=saturday
    )
    assert "伦敦" in closed
    night = datetime(2026, 10, 5, 2, 0, tzinfo=timezone.utc)  # 伦敦 03:00
    assert vwra_block_reason(
        symbol="VWRA", exchange="LSE", currency="USD", order_type="LMT", tif="DAY", now=night
    )
    assert (
        vwra_block_reason(
            symbol="VWRA", exchange="LSE", currency="USD", order_type="LMT", tif="DAY", now=NOW
        )
        == ""
    )
    wrong_ccy = vwra_block_reason(
        symbol="VWRA", exchange="LSE", currency="GBP", order_type="LMT", tif="DAY", now=NOW
    )
    assert "USD" in wrong_ccy
    market = vwra_block_reason(
        symbol="VWRA", exchange="LSE", currency="USD", order_type="MKT", tif="DAY", now=NOW
    )
    assert "限价" in market
    other = vwra_block_reason(
        symbol="AAPL", exchange="SMART", currency="USD", order_type="LMT", tif="DAY", now=saturday
    )
    assert other == ""
