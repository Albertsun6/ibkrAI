"""组合概览的净值走势：只给近 30 个有记录的日子，出入金只给这段时间里的。"""

from fastapi.testclient import TestClient

from ibkr_engine.web.app import create_app


def test_nav_history_keeps_the_last_30_days(engine) -> None:
    for i in range(1, 32):
        engine.store.upsert_daily_nav(f"2026-10-{i:02d}", 1000.0 + i)
    engine.store.upsert_daily_nav("2026-11-01", 2000.0)
    with engine.store.conn:
        engine.store.conn.execute("UPDATE daily_nav SET deposits = 50 WHERE day_et = '2026-10-01'")
        engine.store.conn.execute("UPDATE daily_nav SET deposits = 700 WHERE day_et = '2026-10-20'")
    out = TestClient(create_app(engine)).get("/api/nav-history").json()
    assert len(out["days"]) == 30
    assert out["days"][0] == ["2026-10-03", 1003.0] and out["days"][-1] == ["2026-11-01", 2000.0]
    assert out["flows"] == [["2026-10-20", 700.0]]


def test_nav_history_marks_weekday_holidays(engine) -> None:
    for day in ("2026-12-31", "2027-01-01", "2027-01-02", "2027-01-04"):
        engine.store.upsert_daily_nav(day, 1000.0 + int(day[-2:]))
    assert TestClient(create_app(engine)).get("/api/nav-history").json()["holidays"] == ["2027-01-01"]
