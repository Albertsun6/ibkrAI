from __future__ import annotations

from datetime import date, datetime

from fengge.timeutil import (
    ET,
    HKT,
    MarketCalendar,
    fire_datetimes,
    hkt_offset_hours,
    hkt_times_for_both_offsets,
    increment_interval_minutes,
    job_due,
    should_run_scheduled,
)


def test_hkt_offset_edt_vs_est():
    edt = datetime(2026, 10, 15, 8, 0, tzinfo=ET)
    est = datetime(2026, 11, 15, 8, 0, tzinfo=ET)
    assert hkt_offset_hours(edt) == 12
    assert hkt_offset_hours(est) == 13


def test_premarket_shifts_one_hour_after_dst_ends():
    _, hkt_edt = fire_datetimes("premarket", date(2026, 10, 15))
    _, hkt_est = fire_datetimes("premarket", date(2026, 11, 15))
    assert hkt_edt.hour == 20 and hkt_edt.minute == 0
    assert hkt_est.hour == 21 and hkt_est.minute == 0


def test_overnight_and_postopen_shift():
    _, over_edt = fire_datetimes("overnight", date(2026, 10, 15))
    _, over_est = fire_datetimes("overnight", date(2026, 11, 15))
    assert (over_edt.astimezone(HKT).hour, over_edt.minute) == (7, 30) or over_edt.hour == 19
    assert over_edt.astimezone(HKT).strftime("%H:%M") == "07:30"
    assert over_est.astimezone(HKT).strftime("%H:%M") == "08:30"
    _, post_edt = fire_datetimes("postopen", date(2026, 10, 15))
    _, post_est = fire_datetimes("postopen", date(2026, 11, 15))
    assert post_edt.astimezone(HKT).strftime("%H:%M") == "22:00"
    assert post_est.astimezone(HKT).strftime("%H:%M") == "23:00"


def test_launchd_clocks_cover_both_offsets():
    clocks = hkt_times_for_both_offsets("premarket")
    assert any(t.hour == 20 and t.minute == 0 for t in clocks)
    assert any(t.hour == 21 and t.minute == 0 for t in clocks)


def test_job_due_uses_eastern():
    now = datetime(2026, 10, 15, 8, 3, tzinfo=ET)
    assert job_due("premarket", now) is True
    assert job_due("postopen", now) is False


def test_macro_only_on_calendar_days():
    now = datetime(2026, 10, 14, 8, 42, tzinfo=ET)
    assert should_run_scheduled("macro", now, macro_dates={date(2026, 10, 14)}) is True
    assert should_run_scheduled("macro", now, macro_dates={date(2026, 10, 15)}) is False


def test_weekend_skips_intraday_jobs():
    saturday_premarket = datetime(2026, 10, 17, 8, 0, tzinfo=ET)
    assert should_run_scheduled("premarket", saturday_premarket) is False


def test_overnight_weekend_rules_match_plan_4_3():
    # 美东周五 19:30 = 香港周六 07:30：照常发
    assert should_run_scheduled("overnight", datetime(2026, 10, 16, 19, 32, tzinfo=ET)) is True
    # 美东周六 19:30 = 香港周日 07:30：不发（起步包原来会发，已修正）
    assert should_run_scheduled("overnight", datetime(2026, 10, 17, 19, 32, tzinfo=ET)) is False
    # 美东周日 19:30 = 香港周一 07:30：发「周末摘要」（起步包原来不发，已修正）
    sunday = datetime(2026, 10, 18, 19, 32, tzinfo=ET)
    assert should_run_scheduled("overnight", sunday) is True
    from fengge.timeutil import briefing_label

    assert briefing_label("overnight", sunday) == "周末摘要"
    assert briefing_label("overnight", datetime(2026, 10, 19, 19, 32, tzinfo=ET)) == "隔夜摘要"


def test_holiday_skips_session_jobs():
    cal = MarketCalendar(full_closes={date(2026, 11, 26)}, early_closes=set())
    thanksgiving = datetime(2026, 11, 26, 8, 0, tzinfo=ET)
    assert should_run_scheduled("premarket", thanksgiving, calendar=cal) is False


def test_increment_30_during_rth_night_window():
    # 11:00 ET Wednesday in October = 23:00 HKT, after 22:00 postopen, regular hours
    now = datetime(2026, 10, 14, 11, 0, tzinfo=ET)
    assert increment_interval_minutes(now) == 30


def test_increment_60_after_hours_night_window():
    # 17:00 ET = 05:00 HKT next calendar day, still before overnight 07:30
    now = datetime(2026, 10, 14, 17, 0, tzinfo=ET)
    assert increment_interval_minutes(now) == 60


def test_increment_60_day_window():
    # 20:00 HKT DST = 08:00 ET, wait that's premarket.
    # Day window is 07:30-16:00 HKT = 19:30 ET prev ... 04:00 ET
    now = datetime(2026, 10, 15, 2, 0, tzinfo=ET)  # 14:00 HKT
    assert increment_interval_minutes(now) == 60
