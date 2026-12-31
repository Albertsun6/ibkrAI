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
        assert maybe_daily_backup(mem_store, None, None, "2026-12-18", sync=True) is None
        assert maybe_daily_backup(mem_store, tmp_path / "missing", None, "2026-12-18", sync=True) is None
    finally:
        mem_store.conn.close()

    data_dir = tmp_path / "data"
    store = _seed_store(data_dir)
    try:
        r1 = maybe_daily_backup(store, data_dir, None, "2026-12-18", sync=True)
        assert r1 is not None and r1["ok"] is True
        assert store.get_meta("backup.last_daily_et") == "2026-12-18"
        r2 = maybe_daily_backup(store, data_dir, None, "2026-12-18", sync=True)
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
    conn_chk = sqlite3.connect(str(restore_dir / "engine.db"))
    try:
        assert conn_chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn_chk.close()


def test_verify_refuses_nonempty_target_dir_preserving_prod_db(tmp_path: Path):
    """F1: verify 拒绝复用已有 engine.db 的非空目录，绝不覆盖生产库与 WAL。"""
    src_data = tmp_path / "src"
    prod_data = tmp_path / "prod"
    store = _seed_store(src_data)
    try:
        snap = create_backup(src_data, tag="f1")
    finally:
        store.conn.close()

    prod_data.mkdir()
    prod_db = prod_data / "engine.db"
    prod_wal = prod_data / "engine.db-wal"
    prod_db.write_bytes(b"prod-db-bytes")
    prod_wal.write_bytes(b"prod-wal-bytes")

    with pytest.raises(FileExistsError):
        verify_restore_backup(Path(snap["snapshot_dir"]), target_dir=prod_data)
    assert prod_db.read_bytes() == b"prod-db-bytes"
    assert prod_wal.read_bytes() == b"prod-wal-bytes"


def test_restore_rejects_running_engine_and_preserves_wal_on_failure(tmp_path: Path, monkeypatch):
    """F2/F10: 恢复与运行中引擎互斥；配置替换失败时全量回滚原库、WAL/SHM 与原配置。"""
    import hashlib
    import os
    from ibkr_engine.backup import engine_runtime_lock

    src_data = tmp_path / "src_data"
    src_cfg = tmp_path / "src_cfg"
    s = _seed_store(src_data, src_cfg)
    try:
        snap = create_backup(src_data, config_dir=src_cfg, tag="f2")
    finally:
        s.conn.close()

    target_data = tmp_path / "tgt_data"
    target_cfg = tmp_path / "tgt_cfg"
    target_data.mkdir()
    target_cfg.mkdir()
    # 建一个含未 checkpoint 已提交事务的 WAL 目标库 + 原配置
    orig_store = EngineStore.open(target_data / "engine.db")
    orig_store.set_meta("orig.wal", "keep_me")
    orig_store.conn.close()
    (target_data / "engine.db-wal").write_bytes(b"keep-wal-marker")
    orig_wal_bytes = (target_data / "engine.db-wal").read_bytes()
    orig_db_bytes = (target_data / "engine.db").read_bytes()
    (target_cfg / "order_rules.yaml").write_text("orig: true\n", encoding="utf-8")

    # 1) 引擎持有 engine.lock -> restore 必须拒绝
    with engine_runtime_lock(target_data):
        with pytest.raises(RuntimeError, match="引擎进程正在运行"):
            restore_backup(Path(snap["snapshot_dir"]), target_data, target_config_dir=target_cfg, force=True)

    # 2) F10：替换配置文件失败 -> 自动回滚已替换的 engine.db、WAL 和原配置
    real_replace = os.replace

    def _fail_on_cfg(src, dst):
        if Path(dst).name == "order_rules.yaml":
            raise OSError("simulated config write failure")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", _fail_on_cfg)
    with pytest.raises(OSError, match="simulated config write failure"):
        restore_backup(Path(snap["snapshot_dir"]), target_data, target_config_dir=target_cfg, force=True)
    monkeypatch.undo()

    assert hashlib.sha256((target_data / "engine.db").read_bytes()).digest() == hashlib.sha256(orig_db_bytes).digest()
    assert (target_data / "engine.db-wal").read_bytes() == orig_wal_bytes
    assert (target_cfg / "order_rules.yaml").read_text(encoding="utf-8") == "orig: true\n"


def test_snapshot_whitelist_blocks_data_files_engine_db_and_auto_update_overwrite(tmp_path: Path):
    """F3/F5: 拒绝 data_files/engine.db 等未授权路径；默认恢复不覆盖 auto_update.json。"""
    import hashlib

    data_dir = tmp_path / "data"
    store = _seed_store(data_dir)
    try:
        (data_dir / "auto_update.json").write_text('{"quarantined_shas":["old"]}', encoding="utf-8")
        snap = create_backup(data_dir, tag="f3f5")
    finally:
        store.conn.close()

    snap_dir = Path(snap["snapshot_dir"])
    # F5：修改现役 auto_update.json 模拟回退后写入新隔离记录，restore 不得覆盖它
    (data_dir / "auto_update.json").write_text('{"quarantined_shas":["bad_sha_123"]}', encoding="utf-8")
    restore_backup(snap_dir, data_dir, force=True)
    assert "bad_sha_123" in (data_dir / "auto_update.json").read_text(encoding="utf-8")

    # F3：向快照清单注入带合法哈希的 data_files/engine.db -> 必须被拦截
    rogue = snap_dir / "data_files" / "engine.db"
    rogue.write_bytes((snap_dir / "engine.db").read_bytes())
    mf = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    mf["files"]["data_files/engine.db"] = {
        "sha256": hashlib.sha256(rogue.read_bytes()).hexdigest(),
        "size": rogue.stat().st_size,
    }
    (snap_dir / "manifest.json").write_text(json.dumps(mf), encoding="utf-8")
    v = verify_restore_backup(snap_dir)
    assert v["ok"] is False
    assert any("未授权" in g for g in v["gaps"])
    with pytest.raises(ValueError, match="快照校验未通过"):
        restore_backup(snap_dir, tmp_path / "dst_f3", force=True)


def test_prune_ignores_foreign_dirs_and_validates_keep(tmp_path: Path):
    """F6/F8: prune 不误删非本工具目录；keep<1 与 keep_pre_upgrade<0 必须报错。"""
    data_dir = tmp_path / "data"
    broot = tmp_path / "mixed"
    store = _seed_store(data_dir)
    try:
        # 构造伪装成 schema_version=1 的外部项目目录（无 tool 标识且不符合命名正则）
        foreign = broot / "other-project-dir"
        foreign.mkdir(parents=True)
        (foreign / "manifest.json").write_text('{"schema_version":1,"files":{"a.txt":{}}}', encoding="utf-8")
        (foreign / "important.txt").write_text("do-not-delete", encoding="utf-8")

        with pytest.raises(ValueError, match="keep 必须 >= 1"):
            create_backup(data_dir, backup_root=broot, keep=0)
        with pytest.raises(ValueError, match="keep 必须 >= 1"):
            create_backup(data_dir, backup_root=broot, keep=-1)
        with pytest.raises(ValueError, match="keep_pre_upgrade 必须 >= 0"):
            create_backup(data_dir, backup_root=broot, keep=1, keep_pre_upgrade=-1)

        create_backup(data_dir, backup_root=broot, tag="k1", keep=1)
        create_backup(data_dir, backup_root=broot, tag="k2", keep=1)
    finally:
        store.conn.close()

    assert (foreign / "important.txt").read_text(encoding="utf-8") == "do-not-delete"
    assert len(list_backups(broot)) == 1


def test_backup_rejects_symlink_config_and_enforces_lock_deadline(tmp_path: Path):
    """F7/F9: 白名单文件为符号链接必须拒绝；源库持续独占写锁时必须在 deadline 内超时退出。"""
    import time

    data_dir = tmp_path / "data"
    cfg_dir = tmp_path / "cfg"
    store = _seed_store(data_dir, cfg_dir)
    try:
        # F7：将白名单 engine.yaml 替换为指向 .env 的符号链接
        (cfg_dir / "engine.yaml").unlink(missing_ok=True)
        (cfg_dir / "engine.yaml").symlink_to(data_dir / ".env")
        with pytest.raises(ValueError, match="符号链接"):
            create_backup(data_dir, config_dir=cfg_dir, tag="sym-attack")

        # F9：在 DELETE 日志模式下另一连接持有 EXCLUSIVE 锁 -> create_backup(timeout_sec=0.3) 必须快速超时退出
        lock_dir = tmp_path / "locked_data"
        lock_dir.mkdir()
        lock_db = lock_dir / "engine.db"
        setup_conn = sqlite3.connect(str(lock_db), isolation_level=None)
        try:
            setup_conn.execute("PRAGMA journal_mode=DELETE")
            setup_conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
            setup_conn.execute("INSERT INTO t VALUES (1)")
        finally:
            setup_conn.close()

        blocker = sqlite3.connect(str(lock_db), isolation_level=None)
        try:
            blocker.execute("BEGIN EXCLUSIVE")
            t0 = time.monotonic()
            with pytest.raises(TimeoutError):
                create_backup(lock_dir, tag="locked", timeout_sec=0.3)
            assert (time.monotonic() - t0) < 3.0
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()
    finally:
        store.conn.close()


def test_lock_files_reject_symlinks_without_truncating_db(tmp_path: Path):
    """R2-P0-NEW-1: engine.lock / .restore.lock 为指向 engine.db 的符号链接时必须拒绝且不截断生产库。"""
    from ibkr_engine.backup import engine_runtime_lock

    src_dir = tmp_path / "src"
    store = _seed_store(src_dir)
    try:
        snap = create_backup(src_dir, tag="r2p0-1")
    finally:
        store.conn.close()

    data_dir = tmp_path / "prod"
    data_dir.mkdir()
    db_file = data_dir / "engine.db"
    db_file.write_bytes(b"PROTECTED-PROD-DB-CONTENT-1234567890")
    orig_bytes = db_file.read_bytes()

    # 1) engine.lock 指向 engine.db -> 启动锁必须报错且原库字节零损
    (data_dir / "engine.lock").symlink_to(db_file)
    with pytest.raises(ValueError, match="符号链接"):
        with engine_runtime_lock(data_dir):
            pass
    assert db_file.read_bytes() == orig_bytes
    (data_dir / "engine.lock").unlink()

    # 2) .restore.lock 指向 engine.db -> 恢复必须报错且原库字节零损
    (data_dir / ".restore.lock").symlink_to(db_file)
    with pytest.raises(ValueError, match="符号链接"):
        restore_backup(Path(snap["snapshot_dir"]), data_dir, force=True)
    assert db_file.read_bytes() == orig_bytes


def test_interrupted_restore_marker_blocks_startup_and_prevents_stale_wal_mix(tmp_path: Path, monkeypatch):
    """R2-P0-NEW-2: 切换库前已删除旧 WAL 并写入 .restore_in_progress；中断标记存在时阻断启动与备份。"""
    import os
    from ibkr_engine.backup import RESTORE_MARKER_NAME, engine_runtime_lock

    src_data = tmp_path / "src"
    store = _seed_store(src_data)
    try:
        snap = create_backup(src_data, tag="r2p0-2")
    finally:
        store.conn.close()

    tgt_data = tmp_path / "tgt"
    tgt_data.mkdir()
    old_store = EngineStore.open(tgt_data / "engine.db")
    old_store.set_meta("old.phase", "before")
    old_store.conn.close()
    (tgt_data / "engine.db-wal").write_bytes(b"stale-wal-pages")

    # 1) 验证 os.replace 切换 engine.db 发生瞬间，旧 WAL 已被先行删除且 .restore_in_progress 已落盘
    real_replace = os.replace
    observed: dict[str, bool] = {}

    def _spy_replace(src, dst):
        if Path(dst) == (tgt_data / "engine.db"):
            observed["wal_exists_during_db_swap"] = (tgt_data / "engine.db-wal").exists()
            observed["marker_exists_during_db_swap"] = (tgt_data / RESTORE_MARKER_NAME).is_file()
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", _spy_replace)
    restore_backup(Path(snap["snapshot_dir"]), tgt_data, force=True)
    monkeypatch.undo()

    assert observed["wal_exists_during_db_swap"] is False
    assert observed["marker_exists_during_db_swap"] is True
    assert not (tgt_data / RESTORE_MARKER_NAME).exists()

    # 2) 模拟进程在切换后断电遗留 .restore_in_progress -> 引擎启动与热备均 Fail-Closed 拒绝
    marker = tgt_data / RESTORE_MARKER_NAME
    marker.write_text('{"rollback_dir":"/tmp/rb-demo"}', encoding="utf-8")
    with pytest.raises(RuntimeError, match="恢复中断"):
        with engine_runtime_lock(tgt_data):
            pass
    with pytest.raises(RuntimeError, match="恢复中断"):
        create_backup(tgt_data, tag="should-fail")
    with pytest.raises(FileExistsError, match="force=True"):
        restore_backup(Path(snap["snapshot_dir"]), tgt_data, force=False)

    # 3) 执行完整 restore --force 完成后，标记清除且引擎可正常获取启动锁
    res = restore_backup(Path(snap["snapshot_dir"]), tgt_data, force=True)
    assert res["ok"] is True
    assert not marker.exists()
    with engine_runtime_lock(tgt_data):
        assert (tgt_data / "engine.lock").is_file()


def test_restored_order_commands_are_never_sent(tmp_path: Path):
    from ibkr_engine.orderd.ledger import Ledger

    data_dir = tmp_path / "data"
    store = _seed_store(data_dir)
    book = Ledger(data_dir / "orderd" / "orders_4002_72.db")
    book.put("w", "global", "wipe", {}, 3600)
    try:
        snap = create_backup(data_dir, tag="orderd")["snapshot_dir"]
    finally:
        store.conn.close()
        book.close()
    restore_backup(Path(snap), tmp_path / "new")
    back = Ledger(tmp_path / "new" / "orderd" / "orders_4002_72.db")
    assert back.command("w")["state"] == "void" and back.claim() is None
    back.close()
