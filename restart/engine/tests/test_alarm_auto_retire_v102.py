"""v1.0.2 实盘告警自愈、IB 365 纳管、瞬态退役竞态与维护窗回归测试。"""

from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.clock import FrozenClock
from ibkr_engine.constants import (
    EVENT_API_ALARM,
    EVENT_CONNECTIVITY,
    EVENT_GATEWAY_FROZEN,
)
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.maintenance import default_windows, inspect_windows
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import AccountPnL, Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from helpers import enabled_example_strategy

ET = ZoneInfo("America/New_York")


class _RecordingSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def args_for(self, name: str) -> list[tuple]:
        return [args for n, args in self.calls if n == name]


def _make_live_style_engine(cfg, clock: FrozenClock, *, session: _RecordingSession | None = None):
    sess = session or _RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._connected = True
    broker._accounts = ["DU00000000"]
    broker._last_heartbeat = time.monotonic()
    broker._pnl = AccountPnL(daily_pnl=0.0, unrealized_pnl=0.0, realized_pnl=0.0, net_liquidation=100000.0, cushion=0.45)
    broker._quotes["AAPL"] = Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1)
    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    eng = Engine(
        cfg,
        store,
        SafeBroker(broker),
        enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"),
        notifier=WebhookNotifier("", ""),
        clock=clock,
    )
    return eng, broker, store, sess


def _et_utc(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=ET).astimezone(timezone.utc)


def test_cold_start_retires_legacy_365_and_transient_db_rows_but_keeps_1100_and_real_unknown(cfg, clock):
    now_iso = clock.now_utc().isoformat()
    old_iso = "2026-12-07T18:21:28+00:00"
    (cfg.data_dir / "api_anomalies.json").write_text(
        json.dumps(
            {
                "updated_at": old_iso,
                "anomalies": [
                    {
                        "key": "ib:365:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "365",
                        "count": 4,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "No scanner subscription found for ticker id:1064",
                    },
                    {
                        "key": "ib:162:AAPL",
                        "source": "ibkr",
                        "category": "pacing_or_cap",
                        "severity": "warn",
                        "code": "162",
                        "symbol": "AAPL",
                        "count": 2,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "HMDS query returned no data",
                    },
                    {
                        "key": "ib:2148:global",
                        "source": "ibkr",
                        "category": "margin_notice",
                        "severity": "warn",
                        "code": "2148",
                        "count": 1,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "Margin Cushion below 10%",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    store = EngineStore.open(cfg.sqlite_path, clock=clock)
    seed_rows = [
        ("api-unknown:365", "alarm", 365, "捕获未知 API 错误码 365", 1, 1, 0),
        ("pacer_per_sec", "alarm", 0, "超过每秒预算 40", 2, 0, 1),
        ("farm-down-2103", "alarm", 2103, "行情农场 2103 已中断超过 300s", 4, 0, 3),
        ("scanner-cancel-1099", "alarm", 100, "Scanner 退订 req=1099 受限流排队", 1, 0, 0),
        ("err-1100", "severe", 1100, "与 IBKR 的连接丢失（1100）", 1, 0, 0),
    ]
    for key, kind, code, msg, occ, act, dism in seed_rows:
        store.conn.execute(
            "INSERT INTO alarm_notices("
            "alarm_key, kind, code, message, occurrence, active, dismissed_occurrence, created_at, updated_at, read_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            (key, kind, code, msg, occ, act, dism, now_iso, now_iso),
        )
    store.conn.commit()
    store.conn.close()

    eng, broker, store, _ = _make_live_style_engine(cfg, clock)
    # 冷启动同步两次
    eng._sync_panel_alarms()
    eng._sync_panel_alarms()

    summary = broker.api_health.summary()
    assert summary["status"] == "ok"
    assert summary["unknown_code_count"] == 0
    anom_by_key = {a["key"]: a for a in broker.api_health.snapshot()["anomalies"]}
    assert anom_by_key["ib:365:global"]["category"] == "pacing_or_cap"
    assert anom_by_key["ib:365:global"]["severity"] == "hint"
    assert "ib:162:AAPL" in anom_by_key
    assert "ib:2148:global" in anom_by_key

    visible_keys = {str(r["alarm_key"]) for r in store.list_alarm_notices()}
    assert "api-unknown:365" not in visible_keys
    assert "pacer_per_sec" not in visible_keys
    assert "farm-down-2103" not in visible_keys
    assert "scanner-cancel-1099" not in visible_keys
    assert "err-1100" in visible_keys

    # 若仍有真实未登记未知码 99777，api_health 必须维持 degraded
    unk_dir = cfg.data_dir / "with_unknown"
    unk_dir.mkdir()
    (unk_dir / "api_anomalies.json").write_text(
        json.dumps(
            {
                "updated_at": now_iso,
                "anomalies": [
                    {
                        "key": "ib:99777:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "99777",
                        "count": 1,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "Genuine unknown code",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    tracker_unk = ApiHealthTracker(unk_dir)
    assert tracker_unk.summary()["status"] == "degraded"
    assert tracker_unk.summary()["unknown_code_count"] == 1


def test_365_suppression_distinguishes_scanner_cancel_active_scanner_and_hist_cancel(cfg, clock):
    eng, broker, _store, sess = _make_live_style_engine(cfg, clock)
    now = time.monotonic()

    # 1) 主动 cancelScannerSubscription 后迟到 365：精准抑制，不进 api_health
    rid_scan = 2001
    assert broker._send("cancelScannerSubscription", rid_scan, now=now)
    before = broker._suppressed_late_cancel_errors
    broker.on_ib_error(rid_scan, 365, "No scanner subscription found for ticker id:2001")
    assert broker._suppressed_late_cancel_errors == before + 1
    assert broker.api_health.snapshot()["anomalies"] == []

    # 2) cancelHistoricalData 不得误抑制 365（且不得假报成历史撤单）
    rid_hist = 2002
    assert broker._send("cancelHistoricalData", rid_hist, now=now)
    before_hist = broker._suppressed_late_cancel_errors
    broker.on_ib_error(rid_hist, 365, "Unexpected scanner mismatch")
    assert broker._suppressed_late_cancel_errors == before_hist
    assert any(a["code"] == "365" for a in broker.api_health.snapshot()["anomalies"])

    # 3) 活跃 scanner 在收到网关终止性错误 365 时：保留错误分发、标 closed=True、finally 不再发送 cancelScannerSubscription
    orig_send = broker._send

    def _inject_active_365(method, *args, **kwargs):
        ok = orig_send(method, *args, **kwargs)
        if method == "reqScannerSubscription" and args:
            rid = int(args[0])
            broker.on_ib_error(rid, 365, "Scanner rejected upstream")
        return ok

    broker._send = _inject_active_365
    before_cancels = sess.count("cancelScannerSubscription")
    res = broker.scanner_snapshot(scan_codes=["HOT_BY_VOLUME"], cooldown_sec=0.0)
    assert res["ok"] is False
    assert "365" in res["scans"]["HOT_BY_VOLUME"]["error"]
    assert sess.count("cancelScannerSubscription") == before_cancels
    broker._send = orig_send

    # 4) _drain_pending_scanner_cancels() 与 _clear_scanner_reqs() 均自动清理 scanner-cancel-{rid}
    broker.monitor.note_error(100, key="scanner-cancel-3001", message="排队")
    broker._pending_scanner_cancels.add(3001)
    assert broker._drain_pending_scanner_cancels() == 0
    assert "scanner-cancel-3001" in set(broker.take_retired_alarms())

    broker.monitor.note_error(100, key="scanner-cancel-3002", message="排队")
    broker._pending_scanner_cancels.add(3002)
    broker._clear_scanner_reqs()
    assert "scanner-cancel-3002" in set(broker.take_retired_alarms())


def test_alarm_recurrence_race_retry_and_1100_lifecycle(cfg, clock):
    eng, broker, store, _ = _make_live_style_engine(cfg, clock)
    now = time.monotonic()

    # 1) farm-down 恢复后立即二次复发（在两次 _sync_panel_alarms 之间），新告警不得被旧 retire 吞掉
    broker._farm_down_since[2105] = now - 400.0
    broker.check_farm_alarms(now=now)
    eng._sync_panel_alarms()
    row_f = next(r for r in store.list_alarm_notices() if r["alarm_key"] == "farm-down-2105")
    assert bool(row_f["active"]) is True

    # 用户关闭第一轮 farm-down，随后恢复并立即复发
    eng.clear_message("alarm:farm-down-2105:1")
    broker.on_ib_error(-1, 2106, "HMDS OK")
    broker._farm_down_since[2105] = now - 400.0
    broker.check_farm_alarms(now=now + 1.0)
    eng._sync_panel_alarms()
    row_f2 = next(r for r in store.list_alarm_notices() if r["alarm_key"] == "farm-down-2105")
    assert int(row_f2["occurrence"]) == 2
    assert bool(row_f2["active"]) is True
    assert row_f2["read_at"] is None

    # 2) DB 提交失败时不得消费 _retired_seq，下一轮恢复后成功退役
    broker.on_ib_error(-1, 2106, "HMDS OK")
    orig_sync = store.sync_alarm_notices

    def _fail_once(*args, **kwargs):
        raise RuntimeError("sqlite busy")

    store.sync_alarm_notices = _fail_once
    with pytest.raises(RuntimeError, match="sqlite busy"):
        eng._sync_panel_alarms()
    assert "farm-down-2105" in broker.monitor._retired_seq
    store.sync_alarm_notices = orig_sync
    eng._sync_panel_alarms()
    assert all(r["alarm_key"] != "farm-down-2105" for r in store.list_alarm_notices())

    # 3) 真实 IbapiBroker 触发 1100：kind="severe" 且 pinned=True；重连保留列表；同窗口关闭后二次断线仍能重弹
    broker.on_ib_error(-1, 1100, "Connectivity between IB and TWS has been lost")
    payload = eng.fill_notice_payload()
    n1100 = next(n for n in payload["notices"] if str(n["id"]).startswith("alarm:err-1100:"))
    assert n1100["pinned"] is True
    assert n1100["severe"] is True

    # 先测 1102 正常恢复（未二次断线）：列表保留 err-1100 但 pinned=False（active=0）
    eng.api_health.record_external_anomaly("ibkr_stream", "STREAM_SILENT_STALL", "无 Tick", severity="alarm")
    eng.api_health.note_354_and_should_escalate(9001, "NVDA", now_mono=now + 2.0)
    broker.on_ib_error(-1, 1102, "Connectivity restored - data maintained")
    payload_after_1102 = eng.fill_notice_payload()
    n1100_after = next(n for n in payload_after_1102["notices"] if str(n["id"]).startswith("alarm:err-1100:"))
    assert n1100_after["pinned"] is False
    # 1102 只标 1100 已恢复，不误清活跃 STREAM_SILENT_STALL 或 354 计数
    assert eng.api_health.summary()["active_alarm_count"] == 1
    assert len(eng.api_health._recent_354) == 1

    # 关闭后，1102 恢复边沿 + 二次 1100 全发生在两次同步之间 -> 必须推进 occurrence=2 且未读
    eng.clear_message(n1100_after["id"])
    broker.on_ib_error(-1, 1100, "Lost again")
    broker.on_ib_error(-1, 1101, "Restored data lost")
    broker.on_ib_error(-1, 1100, "Lost third time")
    payload_recur = eng.fill_notice_payload()
    n1100_recur = next(n for n in payload_recur["notices"] if str(n["id"]).startswith("alarm:err-1100:"))
    assert n1100_recur["id"] == "alarm:err-1100:2"
    assert n1100_recur["pinned"] is True
    assert n1100_recur["read"] is False

    # 4) _mark_connected() 清理 err-1100（retire=False），且同一会话重复 nextValidId 不重复触发 _mark_connected()
    mark_calls = 0
    orig_mark = broker._mark_connected

    def _counting_mark(*args, **kwargs):
        nonlocal mark_calls
        mark_calls += 1
        return orig_mark(*args, **kwargs)

    broker._mark_connected = _counting_mark
    broker._raw_session = None
    wrapper = broker._make_session()._inner
    broker._session_connected_once = False
    wrapper.nextValidId(1)
    wrapper.nextValidId(2)
    assert mark_calls == 1
    assert "err-1100" not in {a.get("key") for a in broker.ib_alarms()}
    assert any(r["alarm_key"] == "err-1100" for r in store.list_alarm_notices())


def test_maintenance_window_boundaries_and_flush_alarm_dedup_on_exit_and_recurrence(cfg, tmp_path):
    windows = default_windows()
    # ET 冬令时（2026-12-08）与夏令时（2026-07-15）边界
    assert inspect_windows(_et_utc(2026, 12, 8, 23, 59), windows)["in_window"] is False
    assert inspect_windows(_et_utc(2026, 12, 8, 0, 0), windows)["in_window"] is True
    assert inspect_windows(_et_utc(2026, 12, 8, 0, 8), windows)["in_window"] is True
    assert inspect_windows(_et_utc(2026, 12, 8, 1, 44), windows)["in_window"] is True
    assert inspect_windows(_et_utc(2026, 12, 8, 1, 45), windows)["in_window"] is False
    assert inspect_windows(_et_utc(2026, 7, 15, 0, 0), windows)["in_window"] is True
    assert inspect_windows(_et_utc(2026, 7, 15, 1, 45), windows)["in_window"] is False
    # 周日 01:00 ET 与 weekly_2fa 重叠
    sun = inspect_windows(_et_utc(2026, 12, 6, 1, 0), windows)
    assert sun["in_window"] is True and sun["needs_owner_2fa"] is True

    # 窗内 00:08 ET 静默 1100 与 farm-down-2103，出窗 01:45 ET 仍活跃则补报一次
    clock = FrozenClock(_et_utc(2026, 12, 8, 0, 8))
    eng, broker, store, _ = _make_live_style_engine(cfg, clock)
    alarms_box = [
        {"key": "err-1100", "code": 1100, "message": "连接丢失", "kind": "severe"},
        {"key": "farm-down-2103", "code": 2103, "message": "农场中断"},
        {"key": "gateway-frozen", "code": 504, "message": "网关假死"},
    ]
    eng.broker.ib_alarms = lambda: list(alarms_box)

    eng._in_maintenance = True
    eng._flush_ib_alarms()
    events_in_win = [r["event_type"] for r in store.conn.execute("SELECT event_type FROM outbound_events")]
    assert events_in_win == [EVENT_GATEWAY_FROZEN]

    # 出窗至 01:45 ET，1100 与 farm-down-2103 仍活跃 -> 补报各一次（不再被旧 bug 吞掉）
    clock.instant = _et_utc(2026, 12, 8, 1, 45)
    eng._in_maintenance = False
    eng._flush_ib_alarms()
    eng._flush_ib_alarms()  # 同轮不重复推送
    events_exit = [r["event_type"] for r in store.conn.execute("SELECT event_type FROM outbound_events")]
    assert events_exit.count(EVENT_CONNECTIVITY) == 1
    assert events_exit.count(EVENT_API_ALARM) == 1

    # 恢复后同日再次复发（10:00 ET）-> 必须正常推送第二轮
    alarms_box.clear()
    eng._flush_ib_alarms()
    clock.instant = _et_utc(2026, 12, 8, 10, 0)
    alarms_box.append({"key": "err-1100", "code": 1100, "message": "盘中二次断线", "kind": "severe"})
    eng._flush_ib_alarms()
    events_after = [r["event_type"] for r in store.conn.execute("SELECT event_type FROM outbound_events")]
    assert events_after.count(EVENT_CONNECTIVITY) == 2

    # 若在维护窗内就已恢复，出窗时不再误报
    sub_dir = tmp_path / "eng2"
    sub_dir.mkdir(parents=True, exist_ok=True)
    cfg2 = replace(cfg, data_dir=sub_dir, sqlite_path=sub_dir / "engine.db", log_dir=sub_dir / "logs")
    clock2 = FrozenClock(_et_utc(2026, 12, 9, 0, 8))
    eng2, _, store2, _ = _make_live_style_engine(cfg2, clock2)
    box2 = [{"key": "farm-down-2105", "code": 2105, "message": "短暂中断"}]
    eng2.broker.ib_alarms = lambda: list(box2)
    eng2._in_maintenance = True
    eng2._flush_ib_alarms()
    box2.clear()
    clock2.instant = _et_utc(2026, 12, 9, 1, 45)
    eng2._in_maintenance = False
    eng2._flush_ib_alarms()
    assert store2.conn.execute("SELECT COUNT(*) FROM outbound_events").fetchone()[0] == 0


def test_cold_start_migrates_165_hmds_connected_and_10326_oca_amend_to_ok(cfg):
    old_iso = "2026-12-11T13:56:56+00:00"
    (cfg.data_dir / "api_anomalies.json").write_text(
        json.dumps(
            {
                "updated_at": old_iso,
                "anomalies": [
                    {
                        "key": "ib:165:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "165",
                        "req_id": 1074,
                        "count": 2,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "历史市场数据服务查询消息:HMDS server connection was successful.",
                    },
                    {
                        "key": "ib:10326:global",
                        "source": "ibkr",
                        "category": "unknown_new_code",
                        "severity": "alarm",
                        "code": "10326",
                        "req_id": 35,
                        "count": 1,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "不允许一取消全（OCA）分组修改。",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    tracker = ApiHealthTracker(cfg.data_dir)
    snap = tracker.snapshot()
    by_key = {row["key"]: row for row in snap["anomalies"]}

    # 1) 165 连接成功通知自动剔除；10326 自动迁移为已知规则拒单（warn）
    assert "ib:165:global" not in by_key
    assert "ib:10326:global" in by_key
    assert by_key["ib:10326:global"]["category"] == "exchange_rule_reject"
    assert by_key["ib:10326:global"]["severity"] == "warn"
    assert snap["summary"]["unknown_code_count"] == 0
    assert snap["summary"]["status"] == "ok"

    # 2) 重启自动退役键包含 api-unknown:165 与 api-unknown:10326
    retired = set(tracker.known_retired_unknown_keys())
    assert {"api-unknown:165", "api-unknown:10326"}.issubset(retired)

    # 3) 实时收到 165 成功通知直接忽略；非成功类 165 归为 connectivity/hint 而非 unknown_new_code
    assert (
        tracker.record_ib_error(
            165,
            "Historical Market Data Service query message:HMDS server connection was successful.",
            req_id=1075,
        )
        is None
    )
    hmds_disc = tracker.record_ib_error(
        165,
        "Historical Market Data Service query message:HMDS server disconnect occurred.",
        req_id=1076,
    )
    assert hmds_disc is not None
    assert hmds_disc["category"] == "connectivity"
    assert hmds_disc["severity"] == "hint"
    assert tracker.summary()["unknown_code_count"] == 0
    assert tracker.summary()["status"] == "ok"
