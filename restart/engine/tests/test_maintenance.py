from __future__ import annotations

from datetime import datetime, timezone

from ibkr_engine.ib.maintenance import default_windows, inspect_windows


def test_default_windows_daily_saturday_sunday_and_gateway():
    windows = default_windows("23:50-00:10")
    kinds = {w.kind for w in windows}
    assert kinds == {"daily", "saturday", "weekly_2fa", "gateway_restart"}

    sat = datetime(2026, 10, 3, 4, 30, tzinfo=timezone.utc)  # 00:30 ET
    info = inspect_windows(sat, windows)
    assert info["in_window"] is True
    assert "saturday" in info["kinds"]
    assert info["needs_owner_2fa"] is False

    sun = datetime(2026, 10, 4, 5, 0, tzinfo=timezone.utc)  # 01:00 ET
    info = inspect_windows(sun, windows)
    assert info["needs_owner_2fa"] is True
    assert "weekly_2fa" in info["kinds"]

    mid = datetime(2026, 10, 5, 14, 0, tzinfo=timezone.utc)  # 周一 10:00 ET
    info = inspect_windows(mid, windows)
    assert info["in_window"] is False
    assert info["needs_owner_2fa"] is False

    wrap = datetime(2026, 10, 6, 3, 55, tzinfo=timezone.utc)  # 周二 23:55 ET
    info = inspect_windows(wrap, default_windows("23:50-00:10"))
    assert info["in_window"] is True
    assert "gateway_restart" in info["kinds"]
