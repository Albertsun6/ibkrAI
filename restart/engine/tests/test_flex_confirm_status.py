"""Gateway 先记、Flex 确认：超期待核、以 Flex 为准、确认后锁定、令牌失效提醒。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from ibkr_engine.flex_confirm import flex_overdue_cutoff
from ibkr_engine.models import ObservedExecution
from ibkr_engine.trader_reports import build_subbook_report


def _ex(eid: str, day: int = 8, **kw) -> ObservedExecution:
    base = dict(symbol="TST", side="BOT", qty=100, price=10.0, commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK")
    base.update(kw)
    sym, side, qty, px = (base.pop(k) for k in ("symbol", "side", "qty", "price"))
    return ObservedExecution(eid, 1, sym, side, qty, px, datetime(2026, 12, day, 15, 0, tzinfo=timezone.utc), **base)


def _flex(eid: str, **kw) -> ObservedExecution:
    return _ex(eid, order_ref="flex", trade_date="2026-12-08", **kw)


def _row(engine, eid: str) -> dict:
    return next(dict(r) for r in engine.store.list_observed_executions() if r["exec_id"] == eid)


def _alarm_keys(engine) -> set[str]:
    engine._sync_panel_alarms()
    return {r["alarm_key"] for r in engine.store.list_alarm_notices() if r["alarm_key"].startswith("flex-")}


def test_confirmed_values_survive_gateway_replay(engine) -> None:
    engine.store.observe_execution(_ex("a", realized_pnl=5.0))
    engine.store.observe_execution(_flex("a", commission=1.2, realized_pnl=7.0))
    engine.store.observe_execution(_ex("a", commission=9.0, realized_pnl=5.0))
    assert (_row(engine, "a")["commission"], _row(engine, "a")["realized_pnl"]) == (1.2, 7.0)
    # 未确认前 Gateway 仍可更新
    engine.store.observe_execution(_ex("b", realized_pnl=5.0))
    engine.store.observe_execution(_ex("b", realized_pnl=6.0))
    assert _row(engine, "b")["realized_pnl"] == 6.0


def test_flex_overrides_qty_price_with_audit_but_gateway_does_not(engine) -> None:
    engine.store.observe_execution(_ex("a"))
    engine.store.observe_execution(_ex("a", qty=70, price=8.0))
    assert (_row(engine, "a")["qty"], _row(engine, "a")["price"]) == (100, 10.0)
    engine.store.observe_execution(_flex("a", qty=90, price=10.5))
    assert (_row(engine, "a")["qty"], _row(engine, "a")["price"]) == (90, 10.5)
    engine.store.observe_execution(_flex("a", qty=90, price=10.5))
    logs = [r for r in engine.store.list_audit(50) if r["action"] == "flex_override_execution"]
    assert len(logs) == 1 and "100" in str(logs[0]["detail"]) and "90" in str(logs[0]["detail"])


def test_overdue_cutoff_counts_sessions_not_calendar_days() -> None:
    assert flex_overdue_cutoff("2026-12-14") == "2026-12-09"  # 周一往前：周五、周四、周三
    assert flex_overdue_cutoff("") == ""


def test_report_marks_only_overdue_unconfirmed_as_needs_check(engine) -> None:
    for e in (_ex("old", 8), _ex("new", 10, symbol="NEW"), _ex("ok", 8, symbol="OKK", perm_id=7), _flex("fill", symbol="BKF")):
        engine.store.observe_execution(e)
    engine.store.observe_execution(_flex("ok", symbol="OKK"))
    rep = build_subbook_report(
        raw_executions=[dict(r) for r in engine.store.list_observed_executions()],
        manual_pairings=[], assignments={}, trader_config=None,
        start_str="2026-12-01", end_str="2026-12-31", coverage_from="2026-01-01", coverage_to="2026-12-14",
    )
    got = {f["symbol"]: (f["source_kind"], f["reconcile_zh"]) for f in rep["fills"]}
    assert got == {"TST": ("flex_missing", "待核"), "NEW": ("live_pending", "待结单"), "OKK": ("verified", "已对账"), "BKF": ("flex_backfill", "补齐")}


def test_alarms_raise_and_retire(engine, monkeypatch) -> None:
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    engine.store.observe_execution(_ex("fx", 8, symbol="USD", sec_type="CASH"))
    engine.store.set_meta("flex.coverage_to", "2026-12-14")
    assert _alarm_keys(engine) == set()  # 换汇不误报
    engine.store.observe_execution(_ex("old", 8))
    engine.store.set_meta("flex.last_result", "token")
    assert _alarm_keys(engine) == {"flex-token", "flex-overdue:2026-12-08"}
    engine.store.observe_execution(_flex("old"))
    engine.store.set_meta("flex.last_result", "ok")
    _alarm_keys(engine)
    assert _alarm_keys(engine) == set()
