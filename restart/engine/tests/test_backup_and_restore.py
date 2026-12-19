"""SQLite WAL 在线热备、密钥硬排除、完整性校验、隔离恢复演练与 CLI 专项测试。"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from ibkr_engine.backup import (
    create_backup,
    is_forbidden_backup_file,
    list_backups,
    maybe_daily_backup,
    prune_backups,
    restore_backup,
    verify_restore_backup,
)
from ibkr_engine.models import ObservedExecution, OrderIntent
from ibkr_engine.state_machine import EngineStore

ENGINE_ROOT = Path(__file__).resolve().parents[1]
CLI_SCRIPT = ENGINE_ROOT / "scripts" / "backup_data.py"


def _seed_store(data_dir: Path, config_dir: Path | None = None) -> EngineStore:
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "engine.db"
    store = EngineStore.open(db_path)

    intent = OrderIntent(
        idempotency_key="idem-bkp-001",
        strategy_id="test_strat",
        rule_id="rule-1",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=10,
        order_type="LMT",
        limit_price=215.5,
        reason="热备验证草稿",
        target_qty=10,
        current_qty=0,
        notional_usd=2155.0,
    )
    store.create_draft(intent)
    store.observe_execution(
        ObservedExecution(
            exec_id="00001234.6789abcd.01.01",
            ib_order_id=101,
            symbol="AAPL",
            side="BOT",
            qty=10.0,
            price=215.25,
            time=datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc),
            con_id=265598,
            client_id=71,
            account="DU00000000",
            commission=1.02,
            currency="USD",
            sec_type="STK",
        ),
        engine_client_id=71,
    )
    store.save_daily_report("2026-12-18", "# 日报\n- 净值样例 100000\n")
    store.audit("panel", "test_action", detail={"ok": True}, ip="127.0.0.1")
    store.set_meta("custom.marker", "v1")
    store.conn.execute(
        "INSERT INTO bookkeeping_entries(id, entry_date, kind, person_id, currency, amount_usd, note, row_version, created_at, updated_at) "
        "VALUES (1, '2026-12-18', 'deposit', 'fengge', 'USD', 10000.0, '测试入金', 1, '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z')"
    )
    store.conn.commit()

    # 写入非密钥配置白名单文件与禁止备份的敏感文件
    (data_dir / "picks_manual.json").write_text('{"symbols":["AAPL"]}', encoding="utf-8")
    (data_dir / "desk_tables.json").write_text('{"v":1}', encoding="utf-8")
    (data_dir / ".env").write_text("IBKR_ENGINE_PANEL_TOKEN=secret\n", encoding="utf-8")
    (data_dir / "panel_csrf_token.txt").write_text("csrf-secret", encoding="utf-8")
    (data_dir / "api_secret.json").write_text('{"k":"v"}', encoding="utf-8")
    (data_dir / "private_key.pem").write_text("pem-data", encoding="utf-8")
    (data_dir / "upgrade.lock").write_text("", encoding="utf-8")

    if config_dir is not None:
        config_dir.mkdir(parents=True, exist_ok=True)
        (config_dir / "order_rules.yaml").write_text("rules: []\n", encoding="utf-8")
        (config_dir / "watchlist_panel.json").write_text('{"symbols":["MSFT"]}', encoding="utf-8")
        (config_dir / "token.yaml").write_text("bad: true\n", encoding="utf-8")

    return store


def test_wal_live_backup_manifest_and_secret_exclusion(tmp_path: Path):
    data_dir = tmp_path / "data"
    config_dir = tmp_path / "config"
    store = _seed_store(data_dir, config_dir)
    try:
        # 故意在 WAL 模式下保留未 checkpoint 的活跃写入事务提交，测试在线热备一致性
        store.set_meta("wal.active", "committed_in_wal")
        res = create_backup(data_dir, config_dir=config_dir, tag="wal-test")
    finally:
        store.conn.close()

    assert res["ok"] is True
    snap_dir = Path(res["snapshot_dir"])
    assert snap_dir.is_dir()
    mf = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    assert mf["schema_version"] == 1
    assert mf["tag"] == "wal-test"
    assert mf["db_stats"]["drafts"] == 1
    assert mf["db_stats"]["observed_executions"] == 1
    assert mf["db_stats"]["daily_reports"] == 1
    assert mf["db_stats"]["bookkeeping_entries"] == 1
    assert "engine.db" in mf["files"]
    assert "data_files/picks_manual.json" in mf["files"]
    assert "config_files/order_rules.yaml" in mf["files"]
    assert "config_files/watchlist_panel.json" in mf["files"]

    # 敏感文件与 WAL/SHM 绝对不能出现在快照目录内
    all_names = {p.name for p in snap_dir.rglob("*") if p.is_file()}
    for forbidden in (".env", "panel_csrf_token.txt", "api_secret.json", "private_key.pem", "upgrade.lock", "token.yaml", "engine.db-wal", "engine.db-shm"):
        assert forbidden not in all_names
    assert is_forbidden_backup_file(Path(".env"))
    assert is_forbidden_backup_file(Path("panel_csrf_token.txt"))
    assert is_forbidden_backup_file(Path("engine.db-wal"))
    assert not is_forbidden_backup_file(Path("order_rules.yaml"))

    v = verify_restore_backup(snap_dir)
    assert v["ok"] is True, v["gaps"]
    assert v["gaps"] == []
    assert v["db_stats"]["observed_executions"] == 1


def test_verify_detects_tampered_file_and_forbidden_injection(tmp_path: Path):
    data_dir = tmp_path / "data"
    store = _seed_store(data_dir)
    try:
        res = create_backup(data_dir, tag="tamper")
    finally:
        store.conn.close()

    snap_dir = Path(res["snapshot_dir"])
    (snap_dir / "data_files" / "picks_manual.json").write_text('{"symbols":["TAMPERED"]}', encoding="utf-8")
    v1 = verify_restore_backup(snap_dir)
    assert v1["ok"] is False
    assert any("校验和不匹配" in g for g in v1["gaps"])
    with pytest.raises(ValueError, match="快照校验未通过"):
        restore_backup(snap_dir, tmp_path / "restore_bad")

    # 恢复原文件但注入禁止的敏感文件
    (snap_dir / ".env").write_text("LEAK=1", encoding="utf-8")
    v2 = verify_restore_backup(snap_dir)
    assert v2["ok"] is False
    assert any("禁止" in g for g in v2["gaps"])


def test_restore_cleans_stale_wal_and_handles_duplicate_execution_idempotently(tmp_path: Path):
    data_dir = tmp_path / "src_data"
    cfg_dir = tmp_path / "src_cfg"
    store = _seed_store(data_dir, cfg_dir)
    try:
        res = create_backup(data_dir, config_dir=cfg_dir, tag="drill")
    finally:
        store.conn.close()

    snap_dir = Path(res["snapshot_dir"])
    target_data = tmp_path / "restore_data"
    target_cfg = tmp_path / "restore_cfg"
    target_data.mkdir(parents=True)
    # 预置旧脏库与残留 WAL/SHM
    (target_data / "engine.db").write_bytes(b"corrupt")
    (target_data / "engine.db-wal").write_bytes(b"stale-wal")
    (target_data / "engine.db-shm").write_bytes(b"stale-shm")

    with pytest.raises(FileExistsError):
        restore_backup(snap_dir, target_data, force=False)

    rest = restore_backup(snap_dir, target_data, target_config_dir=target_cfg, force=True)
    assert rest["ok"] is True
    assert not (target_data / "engine.db-wal").exists()
    assert not (target_data / "engine.db-shm").exists()
    assert (target_cfg / "order_rules.yaml").is_file()
    assert (target_data / "picks_manual.json").is_file()

    # 模拟断线重连后收到重复成交回报，验证幂等不重复入账
    rstore = EngineStore.open(target_data / "engine.db")
    try:
        assert len(rstore.list_drafts()) == 1
        assert len(rstore.list_observed_executions()) == 1
        assert rstore.get_meta("custom.marker") == "v1"
        rstore.observe_execution(
            ObservedExecution(
                exec_id="00001234.6789abcd.01.01",
                ib_order_id=101,
                symbol="AAPL",
                side="BOT",
                qty=10.0,
                price=215.25,
                time=datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc),
                con_id=265598,
                client_id=71,
                account="DU00000000",
                commission=1.02,
                currency="USD",
                sec_type="STK",
            ),
            engine_client_id=71,
        )
        assert len(rstore.list_observed_executions()) == 1
        bk_rows = rstore.conn.execute("SELECT amount_usd FROM bookkeeping_entries WHERE id=1").fetchall()
        assert len(bk_rows) == 1 and float(bk_rows[0][0]) == 10000.0
    finally:
        rstore.conn.close()


def test_prune_backups_protects_pre_upgrade_snapshots(tmp_path: Path):
    data_dir = tmp_path / "data"
    broot = tmp_path / "snaps"
    store = _seed_store(data_dir)
    try:
        s_pre1 = create_backup(data_dir, backup_root=broot, tag="pre-upgrade-aaa", keep=50)
        s_pre2 = create_backup(data_dir, backup_root=broot, tag="pre-upgrade-bbb", keep=50)
        daily_names = []
        for i in range(4):
            r = create_backup(data_dir, backup_root=broot, tag=f"daily-{i}", keep=50)
            daily_names.append(r["snapshot_name"])
    finally:
        store.conn.close()

    # 只留最新 2 份常规快照，但额外保护最新 2 份 pre-upgrade 快照
    pruned = prune_backups(broot, keep=2, keep_pre_upgrade=2)
    remaining = {item["snapshot_name"] for item in list_backups(broot)}
    assert s_pre1["snapshot_name"] in remaining
    assert s_pre2["snapshot_name"] in remaining
    assert daily_names[-1] in remaining
    assert daily_names[-2] in remaining
    assert daily_names[0] in pruned
    assert daily_names[1] in pruned


def test_maybe_daily_backup_idempotent_and_skips_memory_db(tmp_path: Path):
    mem_conn = sqlite3.connect(":memory:")
    mem_conn.row_factory = sqlite3.Row
    mem_conn.execute("CREATE TABLE engine_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    mem_store = EngineStore(mem_conn)
    try:
        assert maybe_daily_backup(mem_store, None, None, "2026-12-18") is None
        assert maybe_daily_backup(mem_store, tmp_path / "missing", None, "2026-12-18") is None
    finally:
        mem_store.conn.close()

    data_dir = tmp_path / "data"
    store = _seed_store(data_dir)
    try:
        r1 = maybe_daily_backup(store, data_dir, None, "2026-12-18")
        assert r1 is not None and r1["ok"] is True
        assert store.get_meta("backup.last_daily_et") == "2026-12-18"
        r2 = maybe_daily_backup(store, data_dir, None, "2026-12-18")
        assert r2 is None
        assert len(list_backups(data_dir / "backups" / "snapshots")) == 1
    finally:
        store.conn.close()


def test_backup_data_cli_end_to_end(tmp_path: Path):
    data_dir = tmp_path / "data"
    cfg_dir = tmp_path / "cfg"
    broot = tmp_path / "snaps"
    store = _seed_store(data_dir, cfg_dir)
    store.conn.close()

    env = {"PYTHONPATH": str(ENGINE_ROOT / "src")}

    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI_SCRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    p_create = _run("create", "--data-dir", str(data_dir), "--config-dir", str(cfg_dir), "--backup-root", str(broot), "--tag", "cli", "--json")
    assert p_create.returncode == 0, p_create.stderr
    created = json.loads(p_create.stdout)
    snap_dir = created["snapshot_dir"]

    p_list = _run("list", "--backup-root", str(broot), "--json")
    assert p_list.returncode == 0, p_list.stderr
    assert len(json.loads(p_list.stdout)) == 1

    p_verify = _run("verify", snap_dir, "--json")
    assert p_verify.returncode == 0, p_verify.stderr
    assert json.loads(p_verify.stdout)["ok"] is True

    restore_dir = tmp_path / "restored"
    p_rest = _run("restore", snap_dir, "--target-data-dir", str(restore_dir), "--json")
    assert p_rest.returncode == 0, p_rest.stderr
    assert (restore_dir / "engine.db").is_file()

    # 默认拒绝覆盖已有数据库
    p_refuse = _run("restore", snap_dir, "--target-data-dir", str(restore_dir), "--json")
    assert p_refuse.returncode != 0
    assert "force" in p_refuse.stderr

    # --force 放行覆盖
    p_force = _run("restore", snap_dir, "--target-data-dir", str(restore_dir), "--force", "--json")
    assert p_force.returncode == 0, p_force.stderr
    assert sqlite3.connect(str(restore_dir / "engine.db")).execute("PRAGMA integrity_check").fetchone()[0] == "ok"
