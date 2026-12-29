"""后台的活互相不拖累：拉对账单不占心跳，一步出错后面照做，备份不缺自动交易的账。"""

import logging
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from ibkr_engine.backup import create_backup, restore_backup, verify_restore_backup
from ibkr_engine.grid.paper import Paper
from ibkr_engine.logging_setup import setup_logging
from ibkr_engine.state_machine import EngineStore


def test_slow_statement_does_not_hold_the_heartbeat(engine, monkeypatch):
    go, asked = threading.Event(), []

    class Slow:
        def fetch(self):
            asked.append(threading.current_thread().name)
            go.wait(5)
            raise RuntimeError("done")

    monkeypatch.setattr(engine, "_flex_blocked_in_paper", lambda: False)
    monkeypatch.setattr(engine, "_should_fetch_flex", lambda: True)
    monkeypatch.setattr(engine, "_flex", lambda: Slow())
    timer = threading.Timer(1.5, go.set)
    timer.start()
    t0 = time.monotonic()
    engine._maybe_fetch_flex()
    engine._maybe_fetch_flex()  # 上一次还没回来，不再开一个
    took = time.monotonic() - t0
    go.set()
    timer.cancel()
    engine._flex_thread.join(5)
    assert took < 1 and asked == ["flex-fetch"]
    assert engine.store.get_meta("flex.last_result") == "error"


def test_one_bad_step_does_not_stop_the_rest(engine, monkeypatch):
    done = []

    def bad(*_):
        raise RuntimeError("坏了")

    engine.tick()
    monkeypatch.setattr(engine, "_maybe_backup", lambda: done.append("backup"))
    monkeypatch.setattr(engine, "_observe", bad)
    monkeypatch.setattr(engine, "_persist_nav", bad)
    monkeypatch.setattr(engine, "_emit_panel_alerts", bad)
    monkeypatch.setattr(engine, "_maybe_daily_report", lambda *a: done.append("report"))
    monkeypatch.setattr(engine, "_issue_drafts", lambda *a: done.append("drafts"))
    bad.__name__ = "bad"
    with pytest.raises(RuntimeError, match="心跳没做全"):  # 升级后的新版坏了，要能看出来
        engine.tick()
    assert done == ["backup", "report"]  # 订单没对清楚，不起新草稿


def test_backup_runs_while_gateway_is_away(engine, monkeypatch):
    done = []
    monkeypatch.setattr(engine, "_maybe_backup", lambda: done.append(1))
    monkeypatch.setattr(engine, "_connect", lambda: None)
    engine.tick()
    assert done == [1]


def book(path: Path, text: str) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE book (data TEXT)")
    conn.execute("INSERT INTO book VALUES (?)", (text,))
    return conn


def read(path: Path) -> str:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT data FROM book").fetchone()[0]
    finally:
        conn.close()


def test_backup_has_the_auto_trade_books_and_page_settings(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    store = EngineStore.open(data / "engine.db")
    conn = book(data / "auto_trade/live.db", "旧账")  # 开着的库，最新的一笔还在 WAL 里
    (data / "auto_trade/live_account").write_text("X")
    names = ("order_presets.json", "list_columns.json", "prompts_override.json", "screening_config.json")
    for name in names:
        (data / name).write_text("{}", encoding="utf-8")
    snap = Path(create_backup(data)["snapshot_dir"])
    store.conn.close()
    assert read(snap / "auto_trade/live.db") == "旧账"
    assert {p.name for p in (snap / "data_files").iterdir()} >= set(names)
    assert not list(snap.rglob("live_account"))  # 实盘账号不进备份
    assert verify_restore_backup(snap)["ok"]

    fresh = tmp_path / "new"
    got = restore_backup(snap, fresh)
    assert read(fresh / "auto_trade/live.db") == "旧账" and got["kept_files"] == []

    conn.execute("UPDATE book SET data = '新账'")
    conn.close()
    got = restore_backup(snap, data, force=True)
    assert read(data / "auto_trade/live.db") == "新账" and got["kept_files"] == ["auto_trade/live.db"]  # 有更新的就不盖

    (snap / "auto_trade/live.db").write_bytes(b"broken")
    assert not verify_restore_backup(snap)["ok"]


def test_background_stderr_keeps_only_warnings(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stderr.isatty", lambda: False, raising=False)
    logger = setup_logging(tmp_path, name="ibkr_engine_test_quiet")
    levels = {type(h).__name__: h.level for h in logger.handlers}
    assert levels == {"TimedRotatingFileHandler": logging.NOTSET, "StreamHandler": logging.WARNING}


def test_program_log_does_not_grow_forever(tmp_path, monkeypatch):
    program = Paper(tmp_path)
    program.folder.mkdir()
    log = program.folder / "paper.log"
    log.write_bytes(b"x" * 5_000_001)

    class Proc:
        def poll(self):
            return 1

        returncode = 1

    monkeypatch.setattr(Paper, "ready", staticmethod(lambda cfg: True))
    monkeypatch.setattr(Paper, "command", lambda self, cfg: ["true"])
    monkeypatch.setattr("ibkr_engine.grid.paper.subprocess.Popen", lambda *a, **k: Proc())
    monkeypatch.setattr("ibkr_engine.grid.paper.time.sleep", lambda s: None)
    try:
        program.start(None)
    except Exception:  # noqa: BLE001  假进程起不来，只看日志换没换
        pass
    assert log.stat().st_size == 0 and (program.folder / "paper.log.1").stat().st_size == 5_000_001
