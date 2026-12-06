"""改动 3：心跳告警 / 自检（注入假的检查函数）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fakes import FakeRunner, FakeTelegram
from fengge.catchup import claim, record_missed
from fengge.db import kv_set
from fengge.healthcheck import report, run_checks
from fengge.notify import MacOSNotifier, TelegramNotifier, WebNotifier
from fengge.telegram import TelegramAPI, TelegramCredentials
from fengge.timeutil import ET

GB = 1024**3


def checks(cfg, **kw):
    base = dict(
        now=datetime(2026, 10, 6, 12, 0, tzinfo=ET),
        port_check=lambda h, p: True,
        http_check=lambda url: True,
        disk_free_bytes=lambda p: 100 * GB,
        claude_exists=lambda p: True,
        telegram_configured=lambda: False,
    )
    base.update(kw)
    return run_checks(cfg, **base)


def fill_today(cfg):
    # 当天已跑的排班都记为 ran，避免「到点没跑」干扰
    for job, hh, mm in (("overnight", 19, 30), ("preopen", 4, 0), ("premarket", 8, 0), ("postopen", 10, 0)):
        for day in (5, 6):
            claim(cfg.sqlite_path, job, datetime(2026, 10, day, hh, mm, tzinfo=ET), status="ran")


def test_all_healthy(store):
    cfg = store.current()
    fill_today(cfg)
    res = checks(cfg)
    assert res.healthy, res.problems


def test_detects_each_problem(store):
    cfg = store.update({"mock_claude": False})
    fill_today(cfg)
    record_missed(cfg.sqlite_path, "macro", datetime(2026, 10, 6, 8, 40, tzinfo=ET))
    res = checks(cfg, port_check=lambda h, p: False, http_check=lambda u: False,
                 disk_free_bytes=lambda p: 2 * GB, claude_exists=lambda p: False)
    text = "\n".join(res.problems)
    assert "4002" in text
    assert "漏发：macro" in text and "香港时间" in text
    assert "网页进程" in text
    assert "磁盘剩余 2.0 GB" in text
    assert "/Users/operator/.local/bin/claude" in text


def test_port_check_targets_paper_port(store):
    seen = []
    checks(store.current(), port_check=lambda h, p: seen.append((h, p)) or True)
    assert seen == [("127.0.0.1", 4002)]


def test_job_not_run_20_minutes_after_due(store):
    cfg = store.current()
    res = checks(cfg, now=datetime(2026, 10, 6, 8, 25, tzinfo=ET))
    assert any("到点 20 分钟还没跑：premarket" in p for p in res.problems)


def test_stuck_running_job(store):
    cfg = store.current()
    fill_today(cfg)
    claim(cfg.sqlite_path, "macro", datetime(2026, 10, 6, 8, 40, tzinfo=ET), status="running")
    # created_at 是真实当前时间；把 now 设在 40 分钟之后
    res = run_checks(cfg, now=datetime.now(timezone.utc) + timedelta(minutes=40), port_check=lambda h, p: True,
                     http_check=lambda u: True, disk_free_bytes=lambda p: 100 * GB, telegram_configured=lambda: False)
    assert any("卡住" in p for p in res.problems)


def test_telegram_bot_liveness(store):
    cfg = store.current()
    fill_today(cfg)
    now = datetime(2026, 10, 6, 12, 0, tzinfo=ET)
    res = checks(cfg, telegram_configured=lambda: True)
    assert any("Telegram 机器人" in p for p in res.problems)
    kv_set(cfg.sqlite_path, "telegram_last_poll", (now - timedelta(minutes=2)).isoformat())
    assert checks(cfg, telegram_configured=lambda: True).healthy


def test_report_only_pushes_on_change(store):
    cfg = store.current()
    fake = FakeTelegram()
    n = TelegramNotifier(TelegramAPI("T", transport=fake), TelegramCredentials("T", 1), WebNotifier(cfg.sqlite_path),
                         MacOSNotifier(runner=FakeRunner(), force_available=True))
    fill_today(cfg)
    bad = checks(cfg, port_check=lambda h, p: False)
    assert report(cfg, bad, n) == "alert"
    assert report(cfg, bad, n) == "unchanged"
    assert len(fake.sent()) == 1 and "IB Gateway" in fake.sent()[0]["text"]
    good = checks(cfg)
    assert report(cfg, good, n) == "recovered"
    assert report(cfg, good, n) == "unchanged"
    assert len(fake.sent()) == 2


def test_external_heartbeat_off_by_default(store):
    cfg = store.current()
    assert cfg.heartbeat_enabled is False
    pinged = []
    fill_today(cfg)
    report(cfg, checks(cfg), WebNotifier(cfg.sqlite_path), heartbeat_get=pinged.append)
    assert pinged == []
    cfg = store.update({"heartbeat_enabled": True, "heartbeat_url": "https://hc.example/ping/abc"})
    report(cfg, checks(cfg), WebNotifier(cfg.sqlite_path), heartbeat_get=pinged.append)
    assert pinged == ["https://hc.example/ping/abc"]
    # 有问题时不发心跳（让外部服务超时报警）
    report(cfg, checks(cfg, port_check=lambda h, p: False), WebNotifier(cfg.sqlite_path), heartbeat_get=pinged.append)
    assert pinged == ["https://hc.example/ping/abc"]
