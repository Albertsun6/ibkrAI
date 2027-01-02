"""持仓页没有实时价时的显示：时段、来源、盘外价、休市变灰、周末当日盈亏。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from ibkr_engine.chat.checks import resolve_reference_price
from ibkr_engine.models import Quote
from ibkr_engine.quote_display import (
    DAILY_PNL_PCT_TITLE,
    DAILY_PNL_TITLE,
    DailyPnlCache,
    apply_position_quote,
    positions_stamp_text,
)
from ibkr_engine.trading.submit import _realtime_reason
from ibkr_engine.us_session import session_status
from ibkr_engine.web.pages.lists import LIST_COLUMNS

ET = ZoneInfo("America/New_York")


def _at(year, month, day, hour, minute) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=ET)


def test_session_badge_covers_the_seven_labels():
    assert session_status(_at(2026, 10, 5, 8, 0))["label"] == "盘前"
    assert session_status(_at(2026, 10, 5, 10, 0))["label"] == "盘中"
    post = session_status(_at(2026, 10, 5, 16, 30))
    assert post["label"] == "盘后"
    assert post["clock"] == "美东 16:30 · 香港 04:30"
    assert post["show_ext"] is True
    assert post["closed"] is False
    assert session_status(_at(2026, 10, 5, 21, 0))["label"] == "夜盘"
    pause = session_status(_at(2026, 10, 5, 20, 30))
    assert pause["label"] == "24/7·夜盘"
    assert pause["kind"] == "early"
    assert pause["closed"] is False and pause["ats_only"] is True
    assert session_status(_at(2026, 10, 4, 19, 0))["label"] == "24/7·周末"
    assert session_status(_at(2026, 10, 4, 20, 30))["label"] == "24/7·周末"
    assert session_status(_at(2026, 10, 4, 21, 0))["label"] == "夜盘"
    assert session_status(_at(2026, 10, 2, 21, 0))["label"] == "24/7·周末"
    assert session_status(_at(2026, 10, 2, 2, 0))["label"] == "夜盘"
    assert session_status(_at(2026, 12, 26, 12, 0))["label"] == "24/7·周末"
    assert session_status(_at(2026, 12, 25, 12, 0))["label"] == "休市·假日"
    holiday = session_status(_at(2026, 11, 26, 11, 0))
    assert holiday["label"] == "休市·假日"
    assert holiday["closed"] is True
    assert session_status(_at(2026, 11, 27, 14, 0))["label"] == "盘后"
    early = session_status(_at(2026, 11, 27, 17, 0))
    assert early["label"] == "早收盘"
    assert early["closed"] is True
    assert early["show_ext"] is True
    assert session_status(_at(2026, 11, 27, 10, 0))["label"] == "盘中"
    winter = session_status(_at(2026, 12, 1, 16, 5))
    assert winter["clock"] == "美东 16:05 · 香港 05:05"
    assert "session" not in winter["label"]


def test_extended_price_reprices_market_value_and_keeps_rth_close():
    view = {
        "sec_type": "STK",
        "symbol": "AAPL",
        "con_id": 1,
        "qty": 10,
        "multiplier": 1,
        "avg_cost": 100,
        "market_price": 123.45,
        "market_value": 1234.5,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": 20.0,
        "pnl_single_value": 1200.0,
        "pnl_single_at": "2026-10-05T20:00:00+00:00",
    }
    quote = Quote("AAPL", 1, last=123.45, close=122.0, market_data_type=1, ts=_at(2026, 10, 5, 16, 30))
    session = session_status(_at(2026, 10, 5, 16, 30))
    apply_position_quote(view, quote, None, session, connected=True, nlv=10000, cache=None, now=_at(2026, 10, 5, 16, 30))
    assert view["market_price"] == 123.45
    assert view["market_value"] == 1234.5
    # IB 市值 1200 对应 120，盘外 123.45，当日盈亏补上差额。
    assert view["daily_pnl"] == 20.0 + (123.45 - 120.0) * 10
    assert view["market_value_stale"] is False
    assert "报价时间" in view["price_title"]
    assert "HKT" in view["price_title"]


def test_overnight_uses_overnight_quote_not_smart_last():
    view = {
        "sec_type": "STK",
        "symbol": "AAPL",
        "con_id": 1,
        "qty": 2,
        "multiplier": 1,
        "avg_cost": 100,
        "market_price": 50,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": 1,
        "pnl_single_value": 100,
    }
    smart = Quote("AAPL", 1, last=50, close=40, market_data_type=1)
    night = Quote("AAPL", 1, last=42, market_data_type=1)
    session = session_status(_at(2026, 10, 5, 21, 0))
    apply_position_quote(view, smart, night, session, connected=True, nlv=0, cache=None, now=_at(2026, 10, 5, 21, 0))
    assert view["market_price"] == 50
    assert view["ext_text"].startswith("夜盘 42.00")
    assert view["market_value"] == 84


def test_option_outside_rth_is_close_mark_and_ignores_bid_ask():
    view = {
        "sec_type": "OPT",
        "symbol": "AAPL",
        "con_id": 9,
        "qty": 1,
        "multiplier": 100,
        "avg_cost": 250,
        "market_price": 1.2,
        "market_value": 120,
        "price_source": "portfolio",
        "delayed": False,
        "updated_at": "2026-10-05T20:00:00+00:00",
        "unrealized_pnl": -130,
        "market_value_stale": False,
        "daily_pnl": 1.0,
        "daily_pnl_stale": False,
    }
    quote = Quote("AAPL", 9, last=0, bid=0.01, ask=9, market_data_type=1)
    session = session_status(_at(2026, 10, 5, 16, 30))
    apply_position_quote(view, quote, None, session, connected=True, nlv=0, cache=None, now=_at(2026, 10, 5, 16, 30))
    assert view["price_label"] == "收盘估值"
    assert view["market_price"] == 1.2
    assert view["market_value"] == 120
    assert "ext_text" not in view
    assert view["market_value_stale"] is False
    assert view["daily_pnl_stale"] is False


def test_closed_market_grays_like_stale_and_weekend_keeps_last_daily(tmp_path):
    cache = DailyPnlCache(tmp_path / "daily_pnl_cache.json")
    friday = _at(2026, 10, 2, 15, 0)
    view = {
        "sec_type": "STK",
        "symbol": "AAPL",
        "con_id": 7,
        "qty": 1,
        "multiplier": 1,
        "avg_cost": 10,
        "market_price": 11,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": 3.5,
        "daily_pnl_pct": 0.02,
        "pnl_single_value": 11,
    }
    apply_position_quote(
        view,
        Quote("AAPL", 7, last=11, close=10, market_data_type=1),
        None,
        session_status(friday),
        connected=True,
        nlv=0,
        cache=cache,
        now=friday,
    )
    weekend = _at(2026, 10, 3, 12, 0)
    later = {
        "sec_type": "STK",
        "symbol": "AAPL",
        "con_id": 7,
        "qty": 1,
        "multiplier": 1,
        "avg_cost": 10,
        "market_price": 11,
        "delayed": False,
        "price_source": "close",
        "daily_pnl": 0,
        "pnl_single_value": 11,
    }
    apply_position_quote(
        later,
        Quote("AAPL", 7, last=0, close=11, market_data_type=2),
        None,
        session_status(weekend),
        connected=True,
        nlv=0,
        cache=DailyPnlCache(tmp_path / "daily_pnl_cache.json"),
        now=weekend,
    )
    assert later["daily_pnl"] == 3.5
    assert later["daily_pnl_pct"] == pytest.approx(0.1)
    # 24/7 正常周末正股无新成交时保留周五缓存日盈亏且不按休市置灰；法定假日与期权周末仍置灰
    assert later["daily_pnl_stale"] is False
    assert later["market_value_stale"] is False
    assert "上一交易日（周五）" in later["stale_hint"]
    assert later["price_label"] == "收盘"

    opt_weekend = {
        "sec_type": "OPT",
        "symbol": "AAPL",
        "con_id": 70,
        "qty": 1,
        "multiplier": 100,
        "avg_cost": 2.0,
        "market_price": 2.5,
        "delayed": False,
        "price_source": "portfolio",
        "daily_pnl": 0,
    }
    apply_position_quote(
        opt_weekend,
        None,
        None,
        session_status(weekend),
        connected=True,
        nlv=0,
        cache=None,
        now=weekend,
    )
    assert opt_weekend["daily_pnl_stale"] is True
    assert opt_weekend["market_value_stale"] is True


def test_reset_after_2355_does_not_overwrite_friday_cache(tmp_path):
    cache = DailyPnlCache(tmp_path / "daily_pnl_cache.json")
    view = {
        "sec_type": "STK",
        "symbol": "AAPL",
        "con_id": 7,
        "qty": 1,
        "multiplier": 1,
        "avg_cost": 10,
        "market_price": 11,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": 0,
        "pnl_single_value": 11,
    }
    late = _at(2026, 10, 2, 23, 56)
    apply_position_quote(
        view,
        Quote("AAPL", 7, last=11, close=11),
        None,
        session_status(late),
        connected=True,
        nlv=0,
        cache=cache,
        now=late,
    )
    assert cache.get(7) is None


def test_early_reset_on_holiday_eve_keeps_the_whole_day(tmp_path):
    """IB 在假日前一晚 23:55 之前就清零，之后报的只是盘后那一小段。"""
    cache = DailyPnlCache(tmp_path / "daily_pnl_cache.json")
    for now, daily in ((_at(2026, 12, 31, 19, 54), -600.0), (_at(2026, 12, 31, 21, 0), -80.0)):
        view = {"sec_type": "STK", "symbol": "AAPL", "con_id": 7, "qty": 1, "multiplier": 1, "avg_cost": 10,
                "market_price": 11, "delayed": False, "price_source": "close", "daily_pnl": daily, "pnl_single_value": 11}
        apply_position_quote(view, Quote("AAPL", 7, last=11, close=11), None, session_status(now), connected=True, nlv=0, cache=cache, now=now)
    assert view["daily_pnl"] == -600.0 and cache.get(7)["daily_pnl"] == -600.0


def test_column_titles_and_stamp_and_frozen_reference():
    positions = {col["key"]: col for col in LIST_COLUMNS["positions"]}
    assert positions["daily_pnl"]["title"] == DAILY_PNL_TITLE
    assert "23:55" in positions["daily_pnl"]["title"]
    assert "11:55" in positions["daily_pnl"]["title"]
    assert "12:55" in positions["daily_pnl"]["title"]
    assert positions["daily_pnl_pct"]["title"] == DAILY_PNL_PCT_TITLE
    assert "昨收" in positions["daily_pnl_pct"]["title"]
    assert positions["daily_pnl_pct"]["label"] == "日涨跌%"
    text = positions_stamp_text(session_status(_at(2026, 10, 3, 12, 0)), None)
    assert "24/7·周末价另列" in text
    assert "期权为 IB 估值" in text
    assert "24/7·周末价另列" in positions_stamp_text(session_status(_at(2026, 12, 26, 12, 0)), None)
    hol_text = positions_stamp_text(session_status(_at(2026, 11, 26, 12, 0)), None)
    assert "16:00 ET 收盘" in hol_text
    now = _at(2026, 10, 5, 10, 0)
    frozen = Quote("AAPL", 1, last=10, close=9, market_data_type=2, delayed=False, ts=now)
    ref = resolve_reference_price(frozen, None, now=now, max_age_sec=120)
    assert ref is not None and ref.kind != "live"
    assert "冻结" in _realtime_reason(frozen)
    assert "延时" not in _realtime_reason(frozen)
    delayed = Quote("AAPL", 1, last=10, market_data_type=4, delayed=True, ts=now)
    assert "延时" in _realtime_reason(delayed)
    assert "不是实时价" in _realtime_reason(delayed)


def test_premarket_change_uses_previous_close_not_last():
    """盘前 last 常常写进 market_price。涨跌必须相对 quote.close，不能变成 +0.0%。"""
    view = {
        "sec_type": "STK",
        "symbol": "NOK",
        "con_id": 1,
        "qty": 1,
        "multiplier": 1,
        "avg_cost": 10,
        "market_price": 10.35,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": 1.0,
        "pnl_single_value": 10.35,
    }
    quote = Quote("NOK", 1, last=10.35, close=10.62, market_data_type=1, ts=_at(2026, 10, 8, 8, 0))
    session = session_status(_at(2026, 10, 8, 8, 0))
    apply_position_quote(view, quote, None, session, connected=True, nlv=0, cache=None, now=_at(2026, 10, 8, 8, 0))
    assert session["label"] == "盘前"
    assert view["price_label"] == "盘前"
    assert "10.35" in view["ext_text"]
    assert "-2.5%" in view["ext_text"]
    assert "+0.0%" not in view["ext_text"]
    assert view["ext_css"] == "pnl-down"


def test_reduced_to_one_share_day_pct_follows_price_not_pnl_ratio():
    """大仓减到剩 1 股时，日涨跌% 用（现价 − 昨收）÷ 昨收。

    市值 166、当日盈亏 -220 若拿盈亏去除以（市值 − 盈亏），会得到大约 −57%。
    价格只从 170 到 166，百分比不能再是那个数。盈亏拆成持仓部分和当日已实现，并标含当日卖出。
    """
    from ibkr_engine.listfmt import daily_pnl_fraction

    fake = daily_pnl_fraction(-220, 166)
    assert fake == pytest.approx(-220 / (166 - (-220)))
    view = {
        "sec_type": "STK",
        "symbol": "SPCX",
        "con_id": 9,
        "qty": 1,
        "multiplier": 1,
        "avg_cost": 166,
        "market_price": 166,
        "market_value": 166,
        "delayed": False,
        "price_source": "last",
        "daily_pnl": -220.0,
        "pnl_single_value": 166.0,
        "day_open_qty": 100,
    }
    quote = Quote("SPCX", 9, last=166, close=170, market_data_type=1)
    apply_position_quote(
        view,
        quote,
        None,
        session_status(_at(2026, 10, 8, 10, 0)),
        connected=True,
        nlv=1000,
        cache=None,
        now=_at(2026, 10, 8, 10, 0),
    )
    assert view["daily_pnl"] == -220.0
    assert view["daily_pnl_pct"] == pytest.approx((166 - 170) / 170)
    assert view["daily_pnl_pct"] != pytest.approx(fake)
    assert abs(view["daily_pnl_pct"]) < 0.2
    assert view["daily_position_pnl"] == pytest.approx((166 - 170) * 1)
    assert view["daily_realized_pnl"] == pytest.approx(-220 - view["daily_position_pnl"])
    assert view["daily_sold"] is True


def test_price_cell_is_one_number():
    from ibkr_engine.web.pages.lists import _price_html

    plain = _price_html(
        {
            "market_price": 122,
            "delayed": False,
            "price_label": "收盘",
            "ext_text": "盘后 123.45 +1.2%",
        },
        "market_price",
    )
    assert plain == "122.00"
    delayed = _price_html({"market_price": 10, "delayed": True}, "market_price")
    assert delayed == '10.00 <span class="pill warn">延时</span>'
    assert "收盘" not in plain and "盘后" not in plain and "夜盘" not in plain


def test_older_session_daily_is_not_last_session(tmp_path):
    """上个交易日没开合天，缓存里是更早的数，休市时不能当成上个交易日的。"""
    def row(seen):
        cache = DailyPnlCache(tmp_path / f"{seen}.json")
        cache.remember(7, session_date=seen, weekday="四", daily_pnl=-60.0, daily_pnl_pct=None, symbol="AAPL")
        now = _at(2027, 1, 1, 12, 0)
        view = {"sec_type": "STK", "symbol": "AAPL", "con_id": 7, "qty": 1, "multiplier": 1, "avg_cost": 10,
                "market_price": 11, "delayed": False, "price_source": "close", "daily_pnl": 0.0, "pnl_single_value": 11}
        apply_position_quote(view, Quote("AAPL", 7, last=11, close=11), None, session_status(now), connected=True, nlv=0, cache=cache, now=now)
        return view.get("daily_pnl_prev"), view["daily_pnl"]

    assert row("2026-12-31") == (-60.0, -60.0)
    assert row("2026-12-30") == (None, 0.0)
