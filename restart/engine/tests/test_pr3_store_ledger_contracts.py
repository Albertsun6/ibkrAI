"""PR-3 (ROI #3) 分账契约修复、Flex 写锁消峰与二级索引专项回归测试。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.bookkeeping import add_bookkeeping_entry, update_person
from ibkr_engine.models import ObservedExecution
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

# 这组用例测的是两人分账，用拆分前老库的默认值。
pytestmark = pytest.mark.usefixtures("two_person_ledger")


def test_pr3_t1_coop_start_date_and_pre_start_trader_sync_history(engine) -> None:
    """T1: 修改 coop_start_date 前移/后移与 pre_start_trader 必须实时同步 owner_default_history 并立即生效。"""
    engine.store.ensure_ledger_v11_migrated()
    engine.store.observe_execution(
        ObservedExecution(
            "ex_aug", 101, "NVDA", "BOT", 10, 120.0,
            datetime(2026, 8, 15, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-08-15",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            "ex_nov", 102, "NVDA", "BOT", 10, 130.0,
            datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-11-30",
        )
    )

    app = create_app(engine)
    client = TestClient(app)

    def _owners() -> dict[str, str]:
        rep = client.get("/api/reports/subbook?start=2026-01-01&end=2026-12-31&trader=all").json()
        return {f["trade_date"]: f["trader_id"] for f in rep["fills"]}

    # 初始：coop_start_date=2026-11-27, pre_start_trader=me, default_trader=partner
    assert _owners() == {"2026-08-15": "me", "2026-11-30": "partner"}

    # 前移合作起始日至 2026-07-01：08-15 成交立即归 partner
    engine.store.save_trader_config({"coop_start_date": "2026-07-01"})
    assert _owners() == {"2026-08-15": "partner", "2026-11-30": "partner"}

    # 后移合作起始日至 2026-12-10：两笔成交均落入合作前区间，归 pre_start_trader (me)
    engine.store.save_trader_config({"coop_start_date": "2026-12-10"})
    assert _owners() == {"2026-08-15": "me", "2026-11-30": "me"}

    # 修改 pre_start_trader 为 partner 且不堆积重复 1900-01-01 历史行
    engine.store.save_trader_config({"pre_start_trader": "partner"})
    assert _owners() == {"2026-08-15": "partner", "2026-11-30": "partner"}
    baseline_rows = [
        h for h in engine.store.get_owner_default_history()
        if h["rule_kind"] == "default" and h["effective_from_ts"] == "1900-01-01T00:00:00Z"
    ]
    assert len(baseline_rows) == 1
    assert baseline_rows[0]["owner_id"] == "partner"

    # 非法日历日期拦截
    with pytest.raises(ValueError, match="非法的分账起始日"):
        engine.store.save_trader_config({"coop_start_date": "2026-02-30"})


def test_pr3_t2_deactivated_partner_blocked_and_name_bidirectional_sync(engine) -> None:
    """T2: 已停用 partner 严禁越权绑定默认归属或标的默认；名称变更在 trader.config 与 bookkeeping_people 双向同步并拦重名。"""
    engine.store.ensure_ledger_v11_migrated()
    engine.store.save_trader_config({"symbol_default": {"symbol": "NVDA", "trader_id": "me"}})
    update_person(engine.store, "partner", active=False, successor_id="me")

    with pytest.raises(ValueError, match="默认归属不存在或已停用"):
        engine.store.save_trader_config({"default_trader": "partner"})
    with pytest.raises(ValueError, match="无效或已停用的归属标识"):
        engine.store.save_trader_config({"symbol_default": {"symbol": "NVDA", "trader_id": "partner"}})
    with pytest.raises(ValueError, match="无效或已停用的归属标识"):
        engine.store.save_trader_config({"symbol_defaults": {"AAPL": "partner"}})
    # 失败调用绝不得静默清空既有 NVDA -> me 规则
    assert engine.store.get_trader_config()["symbol_defaults"].get("NVDA") == "me"

    # 恢复启用后测试名称双向同步与重名拦截
    update_person(engine.store, "partner", active=True)
    engine.store.save_trader_config({"partner_name": "老张"})
    row_p = engine.store.conn.execute("SELECT name FROM bookkeeping_people WHERE id = 'partner'").fetchone()
    assert row_p is not None and row_p["name"] == "老张"

    update_person(engine.store, "me", name="主理人")
    traders_map = {t["id"]: t["name"] for t in engine.store.get_trader_config()["traders"]}
    assert traders_map["me"] == "主理人"
    assert traders_map["partner"] == "老张"

    with pytest.raises(ValueError, match="已存在同名归属"):
        engine.store.save_trader_config({"partner_name": "主理人"})


def test_pr3_t3_assign_ledger_owners_split_guard_and_row_version_increment(engine) -> None:
    """T3: assign_ledger_owners 与 /api/reports/traders/assign 统一拦拆分股息改属，且冲突更新递增 row_version。"""
    engine.store.ensure_ledger_v11_migrated()
    engine.store.observe_execution(
        ObservedExecution(
            "ibm_p", 201, "IBM", "BOT", 100, 180.0,
            datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            "ibm_m", 202, "IBM", "BOT", 50, 180.0,
            datetime(2026, 12, 1, 15, 5, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01",
        )
    )
    engine.store.assign_ledger_owners([("exec", "ibm_p")], "partner")
    engine.store.assign_ledger_owners([("exec", "ibm_m")], "me")
    engine.store.merge_flex_dividends(
        [
            SimpleNamespace(
                div_key="tx_ibm_shared", action_id="act1", pay_date="2026-12-10", ex_date="2026-12-03",
                report_date="2026-12-10", symbol="IBM", con_id=8314, tx_type="dividend",
                category_zh="股息分红", description="IBM DIV", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=150.0, amount_usd=150.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="",
            )
        ]
    )

    with pytest.raises(ValueError, match="不支持单腿改属"):
        engine.store.assign_ledger_owners([("div", "tx_ibm_shared")], "me")

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    assert client.post(
        "/api/reports/traders/assign",
        json={"targets": [{"kind": "div", "id": "tx_ibm_shared"}], "trader_id": "me"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).status_code == 404
    resp = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "div", "id": "tx_ibm_shared"}], "owner_id": "me"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert resp.status_code == 400
    assert "不支持单腿改属" in resp.json()["error"]

    # 单归属目标连续两次指派，row_version 必须由 1 递增为 2（须先观测成交以确认整单范围）
    engine.store.observe_execution(
        ObservedExecution(
            "ex_single_ver", 299, "IBM", "BOT", 10, 180.0,
            datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01",
        )
    )
    engine.store.assign_ledger_owners([("exec", "ex_single_ver")], "me")
    v1 = engine.store.conn.execute(
        "SELECT row_version FROM ledger_owner_assignments WHERE target_kind = 'exec' AND target_id = 'ex_single_ver'"
    ).fetchone()["row_version"]
    assert int(v1) == 1
    engine.store.assign_ledger_owners([("exec", "ex_single_ver")], "partner")
    v2 = engine.store.conn.execute(
        "SELECT row_version FROM ledger_owner_assignments WHERE target_kind = 'exec' AND target_id = 'ex_single_ver'"
    ).fetchone()["row_version"]
    assert int(v2) == 2


def test_pr3_t4_v11_cache_short_circuit_and_single_fifo_precompute(engine, monkeypatch) -> None:
    """T4: _v11_migrated_cache 真正内存短路零查 meta；merge_flex_dividends 批量合并仅执行 1 次 FIFO 且兼容 fp->tx 归属迁移。"""
    from ibkr_engine import trader_reports

    engine.store.ensure_ledger_v11_migrated()
    orig_get_meta = engine.store.get_meta
    v11_meta_reads = 0

    def _counting_get_meta(key: str, default: str = "") -> str:
        nonlocal v11_meta_reads
        if key == "ledger.v11_migrated":
            v11_meta_reads += 1
        return orig_get_meta(key, default)

    monkeypatch.setattr(engine.store, "get_meta", _counting_get_meta)
    engine.store.list_ledger_owner_assignments()
    engine.store.get_owner_default_history()
    engine.store.get_default_trade_person()
    assert v11_meta_reads == 0

    # 预置 2 条 AAPL 手工分红记账（归属 me）与 1 条 fp_* 股息（显式归属 me）
    add_bookkeeping_entry(
        engine.store, entry_date="2026-12-05", kind="dividend", category="股息分红",
        person_id="me", symbol="AAPL", currency="USD", fx_rate=1.0, raw_amount=25.0, note="手工分红1",
    )
    add_bookkeeping_entry(
        engine.store, entry_date="2026-12-08", kind="dividend", category="股息分红",
        person_id="me", symbol="AAPL", currency="USD", fx_rate=1.0, raw_amount=30.0, note="手工分红2",
    )
    engine.store.merge_flex_dividends(
        [
            SimpleNamespace(
                div_key="fp_aapl_1", action_id="", pay_date="2026-12-05", ex_date="2026-12-02",
                report_date="2026-12-05", symbol="AAPL", con_id=265598, tx_type="dividend",
                category_zh="股息分红", description="AAPL CASH DIV", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=25.0, amount_usd=25.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="",
            )
        ]
    )
    engine.store.assign_ledger_owners([("div", "fp_aapl_1")], "me")
    engine.store.assign_ledger_owners([("div", "tx_aapl_2")], "me")

    fifo_calls = 0
    orig_sim = trader_reports._simulate_intervals_from_store

    def _counting_sim(store):
        nonlocal fifo_calls
        fifo_calls += 1
        return orig_sim(store)

    monkeypatch.setattr(trader_reports, "_simulate_intervals_from_store", _counting_sim)

    engine.store.merge_flex_dividends(
        [
            SimpleNamespace(
                div_key="tx_aapl_1", action_id="a1", pay_date="2026-12-05", ex_date="2026-12-02",
                report_date="2026-12-05", symbol="AAPL", con_id=265598, tx_type="dividend",
                category_zh="股息分红", description="AAPL CASH DIV", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=25.0, amount_usd=25.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="fp_aapl_1",
            ),
            SimpleNamespace(
                div_key="tx_aapl_2", action_id="a2", pay_date="2026-12-08", ex_date="2026-12-04",
                report_date="2026-12-08", symbol="AAPL", con_id=265598, tx_type="dividend",
                category_zh="股息分红", description="AAPL CASH DIV 2", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=30.0, amount_usd=30.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="",
            ),
        ]
    )
    assert fifo_calls == 1, f"批量合并多条匹配手工分红的股息最多只允许执行 1 次 FIFO，实际 {fifo_calls}"
    assigns = engine.store.list_ledger_owner_assignments("div")
    assert assigns.get("tx_aapl_1") == "me" and "fp_aapl_1" not in assigns
    sup_keys = {
        str(r["superseded_by_key"])
        for r in engine.store.conn.execute(
            "SELECT superseded_by_key FROM bookkeeping_entries WHERE kind = 'dividend'"
        ).fetchall()
    }
    assert {"tx_aapl_1", "tx_aapl_2"}.issubset(sup_keys)


def test_pr3_t5_db_secondary_indexes_present(engine) -> None:
    """T5: db.py 新增 4 条 Flex 与记账二级索引必须全部创建生效。"""
    idx_names = {
        str(r["name"])
        for r in engine.store.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index'"
        ).fetchall()
    }
    expected = {
        "idx_bk_superseded",
        "idx_bk_kind_sym",
        "idx_flex_div_acct_sym",
        "idx_flex_int_lookup",
    }
    assert expected.issubset(idx_names), f"缺失二级索引: {expected - idx_names}"


def test_pr3_round1_f1_old_db_migration_without_superseded_col(tmp_path) -> None:
    """F1 回归：缺少 superseded_by_key 列的旧版 bookkeeping_entries 数据库升级 init_db 必须成功且补齐索引。"""
    import sqlite3
    from ibkr_engine.db import init_db

    db_path = tmp_path / "legacy_v10.db"
    raw = sqlite3.connect(str(db_path))
    raw.execute(
        "CREATE TABLE bookkeeping_entries ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, entry_date TEXT NOT NULL, kind TEXT NOT NULL, "
        "category TEXT NOT NULL DEFAULT '', person_id TEXT NOT NULL DEFAULT '', symbol TEXT NOT NULL DEFAULT '', "
        "currency TEXT NOT NULL DEFAULT 'USD', fx_rate REAL NOT NULL DEFAULT 1.0, raw_amount REAL NOT NULL DEFAULT 0, "
        "amount_usd REAL NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    raw.commit()
    raw.close()

    conn = init_db(db_path)
    try:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(bookkeeping_entries)").fetchall()}
        assert "superseded_by_key" in cols
        idxs = {str(r["name"]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert "idx_bk_superseded" in idxs
    finally:
        conn.close()


def test_pr3_round1_f2_f3_f4_f5_f7_f8_regressions(engine, monkeypatch) -> None:
    """F2/F3/F4/F5/F7/F8 回归：嵌套回滚不污染 v11 缓存、往返调整合作起始日保留中间默认变更、fp->tx 迁移 superseded_by_key、非缺表数据库异常向上抛出、非法日期格式拦截、路由组合请求原子回滚。"""
    import sqlite3
    from ibkr_engine.db import transaction

    # F2: 外层事务回滚时，绝不得将 _v11_migrated_cache 置为 True
    engine.store._v11_migrated_cache = False
    engine.store.conn.execute("DELETE FROM engine_meta WHERE key = 'ledger.v11_migrated'")
    engine.store.conn.commit()
    with pytest.raises(RuntimeError, match="boom"):
        with transaction(engine.store.conn):
            engine.store.ensure_ledger_v11_migrated()
            raise RuntimeError("boom")
    assert not getattr(engine.store, "_v11_migrated_cache", False)
    assert engine.store.get_meta("ledger.v11_migrated", "") != "1"
    engine.store.ensure_ledger_v11_migrated()
    assert getattr(engine.store, "_v11_migrated_cache", False) is True

    # F3: 合作开始后修改默认归属，再后移 coop_start_date 并恢复原日期，历史分账必须完整还原
    engine.store.observe_execution(
        ObservedExecution(
            "f3_e1", 301, "MSFT", "BOT", 10, 400.0,
            datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01",
        )
    )
    engine.store.set_default_trade_person("me", effective_from_ts="2026-12-05T15:00:00Z")
    engine.store.observe_execution(
        ObservedExecution(
            "f3_e2", 302, "MSFT", "BOT", 10, 410.0,
            datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-08",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            "f3_e3", 303, "MSFT", "BOT", 10, 420.0,
            datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-20",
        )
    )
    app = create_app(engine)
    client = TestClient(app)

    def _msft_owners() -> dict[str, str]:
        rep = client.get("/api/reports/subbook?start=2026-11-01&end=2026-12-31&trader=all").json()
        return {f["trade_date"]: f["trader_id"] for f in rep["fills"] if f["symbol"] == "MSFT"}

    assert _msft_owners() == {"2026-12-01": "partner", "2026-12-08": "me", "2026-12-20": "me"}
    # 后移合作起始日至 12-15 并将合作前默认设为 partner：12-01/12-08 归 partner，但 12-20 仍严格归当前有效默认 me（R2-P0-NEW-1）
    engine.store.save_trader_config({"coop_start_date": "2026-12-15", "pre_start_trader": "partner"})
    assert _msft_owners() == {"2026-12-01": "partner", "2026-12-08": "partner", "2026-12-20": "me"}
    # 恢复原合作起始日 11-27 与合作前默认 me：三笔成交历史分账无损还原
    engine.store.save_trader_config({"coop_start_date": "2026-11-27", "pre_start_trader": "me"})
    assert _msft_owners() == {"2026-12-01": "partner", "2026-12-08": "me", "2026-12-20": "me"}

    # F4: fp_* 已绑定手工分红 1 后新增同条件手工分红 2，升级 tx_* 时只迁移旧绑定、不得吞并第 2 条
    b1 = add_bookkeeping_entry(
        engine.store, entry_date="2026-12-06", kind="dividend", category="股息分红",
        person_id="me", symbol="ORCL", currency="USD", fx_rate=1.0, raw_amount=40.0, note="ORCL手工1",
    )
    engine.store.merge_flex_dividends(
        [
            SimpleNamespace(
                div_key="fp_orcl_1", action_id="", pay_date="2026-12-06", ex_date="2026-12-01",
                report_date="2026-12-06", symbol="ORCL", con_id=1001, tx_type="dividend",
                category_zh="股息分红", description="ORCL DIV", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=40.0, amount_usd=40.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="",
            )
        ]
    )
    b2 = add_bookkeeping_entry(
        engine.store, entry_date="2026-12-06", kind="dividend", category="股息分红",
        person_id="me", symbol="ORCL", currency="USD", fx_rate=1.0, raw_amount=40.0, note="ORCL手工2",
    )
    engine.store.merge_flex_dividends(
        [
            SimpleNamespace(
                div_key="tx_orcl_1", action_id="o1", pay_date="2026-12-06", ex_date="2026-12-01",
                report_date="2026-12-06", symbol="ORCL", con_id=1001, tx_type="dividend",
                category_zh="股息分红", description="ORCL DIV", account_masked="U***1",
                currency="USD", fx_rate=1.0, raw_amount=40.0, amount_usd=40.0,
                level_of_detail="DETAIL", pending_reconcile=False, fingerprint="fp_orcl_1",
            )
        ]
    )
    sup_map = {
        int(r["id"]): str(r["superseded_by_key"] or "")
        for r in engine.store.conn.execute(
            "SELECT id, superseded_by_key FROM bookkeeping_entries WHERE id IN (?, ?)", (b1["id"], b2["id"])
        ).fetchall()
    }
    assert sup_map[b1["id"]] == "tx_orcl_1"
    assert sup_map[b2["id"]] == ""

    # F5: 非缺表的 sqlite3.OperationalError（如 database is locked）绝不得被静默吞掉
    orig_exec = engine.store.conn.execute

    def _boom_exec(sql, *args, **kwargs):
        if "SELECT id, name FROM bookkeeping_people" in str(sql):
            raise sqlite3.OperationalError("database is locked")
        return orig_exec(sql, *args, **kwargs)

    monkeypatch.setattr(engine.store.conn, "execute", _boom_exec)
    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        engine.store.get_trader_config()
    monkeypatch.setattr(engine.store.conn, "execute", orig_exec)

    # F7: 非法格式或带尾缀的 coop_start_date 必须抛出 ValueError
    for bad_date in ("2026/02/28", "2026-2-8", "2026-02-28abc", ""):
        with pytest.raises(ValueError, match="非法的分账起始日"):
            engine.store.save_trader_config({"coop_start_date": bad_date})

    # F8: 组合请求失败时整批回滚（flex.query_id 与 assign 均不得落盘；切至 live 验证事务原子性）
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    csrf = panel_csrf_token(engine)
    update_person(engine.store, "partner", active=False, successor_id="me")
    prev_fqid = engine.store.get_meta("flex.query_id", "")
    r_cfg = client.put(
        "/api/reports/traders/config",
        json={"flex_query_id": "999888", "default_trader": "partner"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_cfg.status_code == 400
    assert engine.store.get_meta("flex.query_id", "") == prev_fqid

    r_asg = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={
            "targets": [{"kind": "exec", "id": "f8_rollback_exec"}],
            "owner_id": "partner",
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_asg.status_code == 400
    assert "f8_rollback_exec" not in engine.store.list_ledger_owner_assignments("exec")

