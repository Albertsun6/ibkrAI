"""ORB、VWAP、放量、回踩、阈值、去重、窗口。样本都在测试里，不访问网络。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from routines.spcx_open_monitor.alerts import collect_alerts
from routines.spcx_open_monitor.bars import Bar
from routines.spcx_open_monitor.config import load_config
from routines.spcx_open_monitor.indicators import build_facts, vwap_retest_bars, vwap_series, wilder_atr
from routines.spcx_open_monitor.monitor import build_outputs
from routines.spcx_open_monitor.run import main
from routines.spcx_open_monitor.session import in_monitor_window
from routines.spcx_open_monitor.tests.fixture import ET, at, bar, clock, daily_bars, minute_bars

BANNED = ("买入", "卖出", "应买", "应卖", "建议平仓", "建议买", "建议卖", "placeOrder", "create_order")


def _cfg():
    return load_config()


def _kinds(alerts):
    return {alert.kind for alert in alerts}


def test_default_thresholds_match_the_documented_values():
    cfg = _cfg()
    assert cfg.symbol == "SPCX"
    assert cfg.move_window_minutes == 5
    assert cfg.move_pct == 1.0
    assert cfg.volume_spike_lookback == 20
    assert cfg.volume_spike_multiple == 2.5
    assert cfg.volume_breakout_lookback == 20
    assert cfg.volume_breakout_multiple == 2.0
    assert cfg.orb_windows == (5, 15)
    assert cfg.range_atr_ratio == 1.0
    assert cfg.atr_period == 14
    assert "2026-07-03" in cfg.holidays


def test_sample_session_fires_move_orb_volume_and_range_once():
    cfg = _cfg()
    now = clock()
    facts = build_facts(cfg, now, minute_bars(), daily_bars())
    assert facts.previous_close == pytest.approx(100)
    assert facts.premarket[-1].at(ET).hour == 9 and facts.premarket[-1].at(ET).minute == 29
    five = next(orb for orb in facts.orbs if orb.minutes == 5)
    fifteen = next(orb for orb in facts.orbs if orb.minutes == 15)
    assert five.complete and five.high == pytest.approx(100) and five.low == pytest.approx(100)
    assert five.break_up is not None and five.break_up.close == pytest.approx(102)
    assert five.volume_breaks and five.volume_breaks[0].volume == 3000
    assert fifteen.complete and fifteen.high == pytest.approx(102)
    assert fifteen.break_up is None
    assert facts.atr == pytest.approx(2)
    alerts = collect_alerts(cfg, facts, now)
    keys = [alert.key for alert in alerts]
    assert len(keys) == len(set(keys))
    assert "move:up:2026-10-06:0935" in keys
    assert "orb:5:up" in keys
    assert any(key.startswith("orb_volume:5:") for key in keys)
    assert any(key.startswith("volume:") for key in keys)
    assert "range_atr:2026-10-06" in keys
    assert "orb:15:up" not in keys


def test_move_below_threshold_and_short_lookback_do_not_fire():
    cfg = replace(_cfg(), move_pct=10, volume_spike_multiple=100, volume_breakout_multiple=100, range_atr_ratio=100)
    facts = build_facts(cfg, clock(), minute_bars(), daily_bars())
    alerts = collect_alerts(cfg, facts, clock())
    assert "move" not in _kinds(alerts)
    assert "volume" not in _kinds(alerts)
    assert "orb_volume" not in _kinds(alerts)
    assert "range_atr" not in _kinds(alerts)
    assert "orb" in _kinds(alerts)


def test_orb_does_not_break_before_the_window_ends():
    cfg = _cfg()
    now = at(9, 33)
    bars = []
    cursor = at(8, 0)
    while cursor <= now:
        price = 110.0 if cursor.hour == 9 and cursor.minute == 32 else 100.0
        bars.append(bar(cursor.hour, cursor.minute, price))
        cursor += timedelta(minutes=1)
    facts = build_facts(cfg, now, bars, daily_bars())
    five = next(orb for orb in facts.orbs if orb.minutes == 5)
    assert five.complete is False
    assert five.break_up is None
    assert collect_alerts(cfg, facts, now) == [] or all(alert.kind != "orb" for alert in collect_alerts(cfg, facts, now))


def test_vwap_retest_needs_a_reclaim_and_can_span_two_bars():
    cfg = _cfg()
    bars = [
        bar(9, 30, 100, volume=100),
        bar(9, 31, 110, volume=100),
        bar(9, 32, 90, volume=100, low=90, high=90),
        bar(9, 33, 120, volume=100),
    ]
    # 09:32 收在下方，只是跌破；09:33 收回才算回踩。
    series = vwap_series(bars)
    found = vwap_retest_bars(bars, series)
    assert [item.at(ET).minute for item in found] == [33]
    now = at(9, 40)
    facts = build_facts(cfg, now, [bar(8, 0, 100)] + bars, daily_bars())
    alerts = collect_alerts(cfg, facts, now)
    assert sum(alert.kind == "vwap_retest" for alert in alerts) == 1


def test_same_bar_wick_through_vwap_counts_as_a_retest():
    bars = [
        bar(9, 30, 100, volume=100),
        bar(9, 31, 110, volume=100),
        bar(9, 32, 105, volume=100, low=90, high=105),
    ]
    found = vwap_retest_bars(bars, vwap_series(bars))
    assert [item.at(ET).minute for item in found] == [32]


def test_wilder_atr_uses_completed_days_only():
    daily = daily_bars(14)
    assert wilder_atr(daily, 14) == pytest.approx(2)
    extra = Bar(
        ts=datetime(2026, 10, 7, 9, 30, tzinfo=ET),
        open=100,
        high=110,
        low=90,
        close=100,
        volume=1,
    )
    # 多一根更大的波幅会把 ATR 拉高。14 根常量样本本身保持 2。
    assert wilder_atr(daily + [extra], 14) != pytest.approx(2)
    assert wilder_atr(daily_bars(13), 14) is None


def test_dedup_second_run_has_no_new_events_and_keeps_other_last_run_keys():
    cfg = _cfg()
    now = clock()
    last_run = {
        "status": "failed",
        "missing": ["close 2026-09-15: 示例"],
        "intraday_range": "2026-10-05T08:54:44Z",
        "intraday_range_status": "ok",
    }
    first = build_outputs(cfg, now, minute_bars(), daily_bars(), [], ["https://query1.example/SPCX"], {}, last_run)
    assert first["status"] == "ok"
    assert first["new_count"] >= 1
    merged = __import__("json").loads(first["files"]["state/last_run.json"])
    # #158 约定 B：顶层 status / missing 作废，写入时删掉；其它任务的键保留。
    assert "status" not in merged and "missing" not in merged
    assert merged["intraday_range"] == "2026-10-05T08:54:44Z"
    assert merged["tasks"]["spcx_open_monitor"]["status"] == "ok"
    assert merged["spcx_open_monitor"].endswith("Z")
    assert merged["spcx_open_monitor_status"] == "ok"
    report = first["files"]["reports/2026-10-06/spcx-open-monitor.md"]
    assert report.startswith("# SPCX 开盘监控")
    assert "top_status）：DELAYED" in report
    assert "YahooFinance_chart_v8" in report
    assert "本次失败的工具调用清单" in report
    assert "（无）" in report
    for word in BANNED:
        assert word not in report
    assert "正常" not in report
    seen = __import__("json").loads(first["files"]["state/spcx_open_monitor_seen.json"])
    second = build_outputs(cfg, now, minute_bars(), daily_bars(), [], [], seen, merged)
    assert second["new_count"] == 0
    assert "（无）" in second["files"]["reports/2026-10-06/spcx-open-monitor.md"].split("## 本次新触发")[1].split("##")[0]


def test_zero_premarket_volume_stays_a_price_report():
    cfg = _cfg()
    bars = []
    for item in minute_bars():
        local = item.at(ET)
        if local.hour < 9 or (local.hour == 9 and local.minute < 30):
            bars.append(bar(local.hour, local.minute, item.close, volume=0))
        else:
            bars.append(item)
    built = build_outputs(cfg, clock(), bars, daily_bars(), [], [], {}, {})
    assert built["status"] == "ok"
    text = built["files"]["reports/2026-10-06/spcx-open-monitor.md"]
    assert "盘前 1 分钟 K 线成交量为 0" in text
    assert "正式开盘后的 1 分钟成交量合计为 0" not in text
    assert "orb:5:up" in text


def test_missing_data_is_a_failed_inspection_and_does_not_emit_new_alerts():
    cfg = _cfg()
    built = build_outputs(cfg, clock(), [], [], ["Yahoo chart v8 1m: 超时"], [], {}, {})
    assert built["status"] == "failed"
    text = built["files"]["reports/2026-10-06/spcx-open-monitor.md"]
    assert text.startswith("# 巡检失败")
    assert "Yahoo chart v8 1m: 超时" in text
    assert "正常" not in text
    assert built["new_count"] == 0
    merged = __import__("json").loads(built["files"]["state/last_run.json"])
    assert "spcx_open_monitor" not in merged
    assert merged["spcx_open_monitor_status"] == "failed"


def test_failed_update_does_not_move_an_older_success_stamp():
    from routines.spcx_open_monitor.last_run import merge_last_run

    original = {"spcx_open_monitor": "2026-10-05T14:00:00Z", "status": "failed", "missing": ["keep"]}
    failed = merge_last_run(original, status="failed", at="2026-10-06T14:00:00Z", missing=["git push 失败"])
    assert failed["spcx_open_monitor"] == "2026-10-05T14:00:00Z"
    assert "status" not in failed and "missing" not in failed
    assert failed["tasks"]["spcx_open_monitor"]["status"] == "failed"
    assert failed["last_attempt_spcx_open_monitor_status"] == "failed"
    ok = merge_last_run(original, status="ok", at="2026-10-06T14:00:00Z", missing=[])
    rolled = merge_last_run(ok, status="failed", at="2026-10-06T14:00:00Z", missing=["回滚"])
    assert "spcx_open_monitor" not in rolled


def test_monitor_window_uses_new_york_time_for_both_dst_and_hkt():
    cfg = _cfg()
    assert in_monitor_window(cfg, datetime(2026, 10, 6, 8, 0, tzinfo=ET))
    assert in_monitor_window(cfg, datetime(2026, 10, 6, 10, 30, tzinfo=ET))
    assert not in_monitor_window(cfg, datetime(2026, 10, 6, 7, 59, tzinfo=ET))
    assert not in_monitor_window(cfg, datetime(2026, 10, 6, 10, 31, tzinfo=ET))
    assert not in_monitor_window(cfg, datetime(2026, 10, 10, 9, 0, tzinfo=ET))
    assert not in_monitor_window(cfg, datetime(2026, 7, 3, 9, 0, tzinfo=ET))
    hkt = ZoneInfo("Asia/Hong_Kong")
    assert in_monitor_window(cfg, datetime(2026, 10, 6, 20, 0, tzinfo=hkt))
    assert in_monitor_window(cfg, datetime(2026, 10, 6, 22, 30, tzinfo=hkt))
    assert not in_monitor_window(cfg, datetime(2026, 10, 6, 22, 31, tzinfo=hkt))
    # 2026-11-01 起是冬令时。11-02 08:00 ET = 21:00 HKT。
    assert in_monitor_window(cfg, datetime(2026, 11, 2, 8, 0, tzinfo=ET))
    assert in_monitor_window(cfg, datetime(2026, 11, 2, 21, 0, tzinfo=hkt))
    assert in_monitor_window(cfg, datetime(2026, 11, 2, 23, 30, tzinfo=hkt))
    assert not in_monitor_window(cfg, datetime(2026, 11, 2, 20, 0, tzinfo=hkt))


def test_outside_window_does_not_fetch(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("窗口外不应拉行情")

    monkeypatch.setattr("routines.spcx_open_monitor.run.fetch_minute_and_daily", boom)
    assert main(["--now", "2026-10-06T15:00:00Z"]) == 0


def test_python_sources_do_not_call_order_or_draft_apis():
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    banned = ("create_order", "placeOrder", "delete_order", "IBKR_ENGINE_GROKBOT", "create_order_instruction")
    for path in root.rglob("*.py"):
        if "tests" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for word in banned:
            assert word not in text, f"{path.name} 含有 {word}"
