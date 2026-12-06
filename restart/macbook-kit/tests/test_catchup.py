"""改动 2：睡眠补跑（有效期内补发并注明原定时间，过期只记一条漏发）。"""

from __future__ import annotations

from datetime import datetime, timedelta

from fengge.catchup import VALIDITY_MINUTES, claim, decide
from fengge.db import session
from fengge.ibkr_client import MockIBKRClient
from fengge.models import ProposedOrder
from fengge.notify import WebNotifier
from fengge.orders import execute_due, propose_and_guard
from fengge.pipeline import dispatch
from fengge.timeutil import ET


def et(y, m, d, hh, mm):
    return datetime(2026, m, d, hh, mm, tzinfo=ET) if y is None else datetime(y, m, d, hh, mm, tzinfo=ET)


# 2026-10-06 是周二（美东夏令时，香港 = 美东 + 12 小时）
TUE = (2026, 10, 6)


def run(store, job, now):
    notifier = WebNotifier(store.current().sqlite_path)
    return dispatch(store, job, now=now, notifier=notifier, client=MockIBKRClient())


def runs(store):
    with session(store.current().sqlite_path) as conn:
        return [dict(r) for r in conn.execute("SELECT job, fire_at, status FROM schedule_runs ORDER BY id")]


def briefing_titles(store):
    with session(store.current().sqlite_path) as conn:
        return [r["title"] for r in conn.execute("SELECT title FROM briefings ORDER BY id")]


def test_validity_table_matches_docs():
    # 与 CHANGES.md / catchup.py 文档一致
    assert VALIDITY_MINUTES == {"overnight": 510, "preopen": 240, "premarket": 90, "macro": 50, "postopen": 90}


def test_on_time_run_and_no_duplicate(store):
    out = run(store, "premarket", et(*TUE, 8, 3))
    assert out["ok"] and out["schedule"]["status"] == "ran"
    assert "补发" not in out["results"][0]["title"]
    again = run(store, "premarket", et(*TUE, 8, 5))
    assert again["skipped"] == "already_ran"
    assert [r["status"] for r in runs(store)] == ["ran"]


def test_late_run_is_marked_with_original_time(store):
    out = run(store, "premarket", et(*TUE, 9, 0))  # 醒来晚了 60 分钟，仍在 90 分钟有效期内
    assert out["schedule"]["status"] == "late"
    title = out["results"][0]["title"]
    assert "补发，原定 20:00 香港时间" in title
    with session(store.current().sqlite_path) as conn:
        body = conn.execute("SELECT body FROM briefings WHERE id = ?", (out["results"][0]["briefing_id"],)).fetchone()["body"]
    assert body.startswith("【补发，原定 20:00 香港时间】")


def test_expired_only_records_one_missed(store):
    out = run(store, "premarket", et(*TUE, 9, 45))  # 105 分钟，已过有效期（开盘后）
    assert out["skipped"] == "missed"
    assert briefing_titles(store) == []
    again = run(store, "premarket", et(*TUE, 10, 0))
    assert again["skipped"] == "already_ran"
    assert [r["status"] for r in runs(store)] == ["missed"]


def test_decide_kinds(store):
    cfg = store.current()
    assert decide("premarket", et(*TUE, 7, 59), cfg).kind in {"missed", "none"}  # 当天还没到点，看的是前一天
    assert decide("premarket", et(*TUE, 8, 1), cfg).kind == "on_time"
    assert decide("premarket", et(*TUE, 8, 30), cfg).kind == "late"
    assert decide("premarket", et(*TUE, 9, 31), cfg).kind == "missed"
    assert decide("postopen", et(*TUE, 11, 29), cfg).kind == "late"
    assert decide("postopen", et(*TUE, 11, 31), cfg).kind == "missed"


def test_overnight_weekend_schedule(store):
    cfg = store.current()
    # 美东周六晚（香港周日早）不发
    assert decide("overnight", et(2026, 10, 10, 19, 35), cfg).kind in {"none", "missed"}
    assert decide("overnight", et(2026, 10, 10, 19, 35), cfg).fire_at != et(2026, 10, 10, 19, 30)
    # 美东周五晚、周日晚都发
    assert decide("overnight", et(2026, 10, 9, 19, 35), cfg).kind == "on_time"
    assert decide("overnight", et(2026, 10, 11, 19, 35), cfg).kind == "on_time"


def test_sunday_catchup_keeps_weekend_label(store):
    out = run(store, "overnight", et(2026, 10, 11, 21, 0))  # 周日 19:30 的周末摘要，晚 90 分钟补发
    assert out["schedule"]["status"] == "late"
    assert out["results"][0]["title"].startswith("周末摘要")
    assert "原定 07:30 香港时间" in out["results"][0]["title"]


def test_claim_is_a_lock(store):
    cfg = store.current()
    fire = et(*TUE, 8, 0)
    assert claim(cfg.sqlite_path, "premarket", fire) is True
    assert claim(cfg.sqlite_path, "premarket", fire) is False


def test_increment_catches_up_and_sweeps(store):
    # 周一 19:30 美东（香港周二 07:30）的隔夜摘要错过了；周一 23:00 美东醒来，增量检查顺便补发
    now = et(2026, 10, 5, 23, 0)
    out = run(store, "increment", now)
    catch = out.get("catchup") or []
    assert [c["schedule"]["job"] for c in catch] == ["overnight"]
    assert "补发，原定 07:30 香港时间" in catch[0]["results"][0]["title"]
    missed_jobs = {j for j, _ in out.get("missed", [])}
    assert {"preopen", "premarket", "postopen"} <= missed_jobs
    # 再跑一次不会重复补发或重复记漏发
    out2 = run(store, "increment", now + timedelta(minutes=30))
    assert not out2.get("catchup") and not out2.get("missed")
    statuses = [r["status"] for r in runs(store)]
    assert statuses.count("late") == 1


def test_stale_review_orders_expire_after_sleep(store):
    notifier = WebNotifier(store.current().sqlite_path)
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "t"), notifier)
    client = MockIBKRClient()
    deadline = datetime.fromisoformat(rec["review_until"])
    out = execute_due(store, client, notifier, now=deadline + timedelta(minutes=11))
    assert out == [] and client.placed == []
    with session(store.current().sqlite_path) as conn:
        st = conn.execute("SELECT status FROM pending_orders WHERE id = ?", (rec["id"],)).fetchone()["status"]
    assert st == "expired"


def test_review_order_within_grace_still_executes(store):
    notifier = WebNotifier(store.current().sqlite_path)
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "t"), notifier)
    client = MockIBKRClient()
    deadline = datetime.fromisoformat(rec["review_until"])
    assert execute_due(store, client, notifier, now=deadline + timedelta(minutes=2)) == [rec["id"]]
