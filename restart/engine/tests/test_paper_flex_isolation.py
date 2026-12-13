"""paper（模拟盘）模式代码级 Flex 硬隔离与启动脚本全链路端到端验证。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

import ibkr_engine.secrets as secrets_mod
from ibkr_engine.ai_actions import AIActionBroker
from ibkr_engine.ai_local_tools import execute_confirmed_proposal
from ibkr_engine.config import load_config
from ibkr_engine.flex import FlexClient
from ibkr_engine.models import AccountPnL
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

# 在 conftest autouse fixture 运行前保存真实水合函数引用，防止 spy 退化为空操作。
_REAL_HYDRATE_KEYCHAIN = secrets_mod.hydrate_keychain_into_environ


def _csrf_headers(engine) -> dict[str, str]:
    return {"Origin": "http://testserver", "X-CSRF-Token": panel_csrf_token(engine)}


def _install_keychain_spy(monkeypatch):
    seen: list[str] = []
    assert _REAL_HYDRATE_KEYCHAIN.__name__ == "hydrate_keychain_into_environ"

    def _fake_read_keychain(entry: str) -> str | None:
        seen.append(entry)
        if entry == "flex-token":
            return "kc-real-flex-token"
        if entry == "panel-token":
            return "kc-panel-token"
        if entry == "assistant-token":
            return "kc-assistant-token"
        return None

    monkeypatch.setattr("ibkr_engine.secrets.read_keychain", _fake_read_keychain)
    monkeypatch.setattr("ibkr_engine.config.hydrate_keychain_into_environ", _REAL_HYDRATE_KEYCHAIN)
    monkeypatch.setattr("ibkr_engine.secrets.hydrate_keychain_into_environ", _REAL_HYDRATE_KEYCHAIN)
    return seen


def test_paper_load_config_skips_keychain_flex_token_and_clears_flex_fields(tmp_path: Path, monkeypatch) -> None:
    seen = _install_keychain_spy(monkeypatch)
    yml = tmp_path / "engine.yaml"
    yml.write_text(
        "account:\n"
        "  mode: live\n"
        "flex:\n"
        "  query_id: '8880001'\n",
        encoding="utf-8",
    )
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "IBKR_ENGINE_FLEX_TOKEN=dotenv-flex-token\n"
        "IBKR_ENGINE_FLEX_QUERY_ID=9990001\n",
        encoding="utf-8",
    )

    # 1) paper 模式 + load_dotenv=True（即使 .env 与 yaml 含 Flex 配置）：绝不读取 Keychain flex-token，且清空 Flex 配置
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "1")
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "p")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    cfg_paper_dotenv = load_config(yml, data_dir=tmp_path / "d1", load_dotenv=True, dotenv_path=dotenv)
    assert cfg_paper_dotenv.is_paper is True
    assert cfg_paper_dotenv.flex_token == ""
    assert cfg_paper_dotenv.flex_query_id == ""
    assert "flex-token" not in seen

    # 2) paper 模式 + load_dotenv=False + 进程继承 env：同样跳过 Keychain 与忽略继承 Flex 凭据
    seen.clear()
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_FLEX_TOKEN", "inherited-token")
    monkeypatch.setenv("IBKR_ENGINE_FLEX_QUERY_ID", "7770001")
    cfg_paper_nodotenv = load_config(yml, data_dir=tmp_path / "d2", load_dotenv=False)
    assert cfg_paper_nodotenv.is_paper is True
    assert cfg_paper_nodotenv.flex_token == ""
    assert cfg_paper_nodotenv.flex_query_id == ""
    assert "flex-token" not in seen

    # 3) paper 模式且未设令牌 + load_dotenv=True：真实批量水合必须拉起允许的非 Flex 条目，同时跳过 flex-token
    seen.clear()
    for key in (
        "IBKR_ENGINE_FLEX_TOKEN",
        "IBKR_ENGINE_FLEX_QUERY_ID",
        "IBKR_ENGINE_PANEL_TOKEN",
        "IBKR_ENGINE_ASSISTANT_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("", encoding="utf-8")
    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "1")
    cfg_paper_clean = load_config(yml, data_dir=tmp_path / "d3", load_dotenv=True, dotenv_path=empty_env)
    assert "panel-token" in seen
    assert "assistant-token" in seen
    assert os.environ.get("IBKR_ENGINE_PANEL_TOKEN") == "kc-panel-token"
    assert cfg_paper_clean.panel_token == "kc-panel-token"
    assert cfg_paper_clean.flex_token == ""
    assert cfg_paper_clean.flex_query_id == ""
    assert "flex-token" not in seen
    assert "IBKR_ENGINE_FLEX_TOKEN" not in os.environ

    # 4) live 模式对照：双 live 时正常水合并读取 Keychain flex-token 与 query_id
    seen.clear()
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    cfg_live = load_config(yml, data_dir=tmp_path / "d4", load_dotenv=True, dotenv_path=empty_env)
    assert cfg_live.account_mode == "live"
    assert cfg_live.is_paper is False
    assert cfg_live.flex_token == "kc-real-flex-token"
    assert cfg_live.flex_query_id == "8880001"
    assert "flex-token" in seen


def test_run_paper_script_overrides_inherited_live_dirs_and_blocks_live_cli(tmp_path: Path) -> None:
    engine_root = Path(__file__).resolve().parents[1]
    script = engine_root / "scripts" / "run-paper.sh"
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    # CI 环境（如 GitHub Actions）无 .venv 目录，在隔离 HOME 中提供指向当前 Python 的可执行垫片，不削弱生产脚本校验。
    ci_venv_py = fake_home / "code" / "ibkrAI" / "restart" / "engine" / ".venv" / "bin" / "python"
    ci_venv_py.parent.mkdir(parents=True, exist_ok=True)
    ci_venv_py.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    ci_venv_py.chmod(0o755)

    env = dict(os.environ)
    env.update(
        {
            "HOME": str(fake_home),
            "IBKR_ENGINE_DATA_DIR": str(engine_root / "data"),
            "IBKR_ENGINE_LOG_DIR": str(engine_root / "data" / "logs"),
            "IBKR_ENGINE_RUN_PAPER_DRY_RUN": "1",
        }
    )
    proc = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    expected_paper_dir = str((fake_home / ".ibkr-engine-paper").resolve())
    assert f"IBKR_ENGINE_DATA_DIR={fake_home / '.ibkr-engine-paper'}" in proc.stdout
    assert "IBKR_ENGINE_LOG_DIR=\n" in proc.stdout
    assert f"TARGET_DATA_DIR={expected_paper_dir}" in proc.stdout

    # 显式传入实盘 --data-dir 必须被拒绝
    proc_live = subprocess.run(
        ["/bin/bash", str(script), "--data-dir", str(engine_root / "data")],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc_live.returncode == 2
    assert "不能指向实盘数据目录" in proc_live.stderr

    # 真实穿越 exec 行（不开启 DRY_RUN）：在 macOS Bash 3.2 set -u 下传入显式 --data-dir 与无参两种路径均不得报 unbound variable
    exec_env = dict(env)
    exec_env.pop("IBKR_ENGINE_RUN_PAPER_DRY_RUN", None)
    explicit_paper_dir = tmp_path / "explicit_paper"
    proc_exec_explicit = subprocess.run(
        ["/bin/bash", str(script), "--data-dir", str(explicit_paper_dir), "--help"],
        env=exec_env,
        capture_output=True,
        text=True,
    )
    assert proc_exec_explicit.returncode == 0, proc_exec_explicit.stderr
    assert "合天" in proc_exec_explicit.stdout

    proc_exec_default = subprocess.run(
        ["/bin/bash", str(script), "--help"],
        env=exec_env,
        capture_output=True,
        text=True,
    )
    assert proc_exec_default.returncode == 0, proc_exec_default.stderr
    assert "合天" in proc_exec_default.stdout


def test_paper_engine_blocks_flex_fetch_hydration_manual_sync_and_snapshot(engine, fake, monkeypatch) -> None:
    assert engine.cfg.is_paper is True

    # 模拟盘数据目录中混入历史库元数据、环境变量与 flex/last.xml
    engine.store.set_meta("flex.query_id", "1729877")
    engine.store.set_meta("flex.trade_confirm_query_id", "2888999")
    engine.store.set_meta("flex.last_result", "ok")
    engine.store.set_meta("flex.last_ok_at", "2026-12-10T00:00:00Z")
    engine.store.set_meta("flex.coverage_from", "2026-12-01")
    engine.store.set_meta("flex.coverage_to", "2026-12-10")
    engine.store.set_meta("flex.nav_count", "10")
    monkeypatch.setenv("IBKR_ENGINE_FLEX_TRADE_CONFIRM_QUERY_ID", "2888999")

    flex_dir = engine.cfg.data_dir / "flex"
    flex_dir.mkdir(parents=True, exist_ok=True)
    (flex_dir / "last.xml").write_text(
        """
        <FlexQueryResponse>
          <FlexStatements>
            <FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
              <Trades>
                <Trade ibExecID="leak_1" ibOrderID="101" symbol="NVDA" buySell="BUY" quantity="10"
                       tradePrice="130.0" ibCommission="-1.0" fifoPnlRealized="0" tradeDate="20261210"
                       dateTime="20261210;100000" assetCategory="STK" currency="USD" fxRateToBase="1" />
              </Trades>
              <CashTransactions>
                <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="AAPL" conid="265598"
                                 reportDate="20261208" settleDate="20261208" dateTime="20261208;093000"
                                 amount="25.00" currency="USD" fxRateToBase="1" actionID="9001"
                                 transactionID="TX_LEAK_DIV" description="AAPL CASH DIVIDEND" />
              </CashTransactions>
              <HardToBorrowDetails>
                <HardToBorrowDetail symbol="SNDK" valueDate="20261209" quantity="100" price="100"
                                    borrowFee="-5.0" borrowFeeRate="0.5" currency="USD" fxRateToBase="1" />
              </HardToBorrowDetails>
            </FlexStatement>
          </FlexStatements>
        </FlexQueryResponse>
        """,
        encoding="utf-8",
    )

    http_calls: list[str] = []

    def _forbid_http(req: httpx.Request) -> httpx.Response:
        http_calls.append(str(req.url))
        raise AssertionError(f"paper 模式禁止发起 Flex HTTP 请求: {req.url}")

    engine._flex_client = FlexClient(
        token="injected-token",
        query_id="1729877",
        poll_sec=0,
        http=httpx.Client(transport=httpx.MockTransport(_forbid_http)),
        sleep=lambda _s: None,
    )

    engine.start()
    # 1) 启动时不得回填 last.xml
    assert engine.store.list_observed_executions() == []
    assert engine.store.list_flex_dividends() == []
    assert engine.store.list_flex_borrow_fees() == []
    assert engine.store.get_meta("flex.subbook_v2_mtime", "") == ""

    # 2) 运行时查询号与拉取判定全部强制置空/关闭
    assert engine._flex_query_id() == ""
    assert engine._flex_trade_confirm_query_id() == ""
    assert engine._flex().configured() is False
    assert engine._should_fetch_flex() is False

    # 3) tick 与存在实时盈亏缺口时：仍可触发本地网关全量回放，但绝不发 Flex HTTP 请求
    reconcile_calls: list[tuple[bool, bool]] = []
    monkeypatch.setattr(
        fake,
        "reconcile",
        lambda now=None, force=False, full_replay=False, **_kw: reconcile_calls.append((force, full_replay)),
    )
    fake.set_pnl(AccountPnL(daily_pnl=500.0, unrealized_pnl=0.0, realized_pnl=500.0, net_liquidation=100500.0))
    engine.tick()
    assert reconcile_calls == [(True, True)]
    assert http_calls == []

    # 4) 手动 sync_flex_now 拒绝执行，不覆盖原 DB 元数据，不发 HTTP 请求
    res = engine.sync_flex_now("5556667", trade_confirm_query_id="6667778")
    assert res["ok"] is False
    assert res["disabled_in_paper"] is True
    assert res["kind"] == "paper_disabled"
    assert "模拟盘" in res["error"]
    assert engine.store.get_meta("flex.query_id") == "1729877"
    assert engine.store.get_meta("flex.trade_confirm_query_id") == "2888999"
    assert http_calls == []

    # 5) snapshot["flex"] 返回完全隔离的禁用态视图
    flex_snap = engine.snapshot()["flex"]
    assert flex_snap["enabled"] is False
    assert flex_snap["configured"] is False
    assert flex_snap["disabled_in_paper"] is True
    assert flex_snap["has_token"] is False
    assert flex_snap["query_id"] == ""
    assert flex_snap["trade_confirm_query_id"] == ""
    assert flex_snap["last_result"] == "disabled_paper"
    assert flex_snap["coverage_from"] == ""
    assert flex_snap["coverage_to"] == ""
    assert "模拟盘" in flex_snap["note"]


def test_paper_web_and_ai_sync_routes_enforce_flex_isolation(engine, fake, monkeypatch) -> None:
    engine.start()
    engine.store.set_meta("flex.query_id", "1729877")
    engine.store.set_meta("flex.trade_confirm_query_id", "2888999")
    engine.store.set_meta("flex.coverage_from", "2026-12-01")
    engine.store.set_meta("flex.coverage_to", "2026-12-10")
    engine.store.set_meta("flex.last_ok_at", "2026-12-10T22:00:00Z")
    engine.store.set_meta("flex.nav_count", "9")
    engine.store.set_meta("flex.tc_last_ok_at", "2026-12-10T22:05:00Z")
    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 1) POST /api/ledger/sync-flex -> HTTP 400 且透出顶层 error
    r_sync = client.post(
        "/api/ledger/sync-flex",
        json={"query_id": "5556667", "trade_confirm_query_id": "6667778"},
        headers=hdrs,
    )
    assert r_sync.status_code == 400
    sync_body = r_sync.json()
    assert sync_body["ok"] is False
    assert "模拟盘" in sync_body["error"]
    assert sync_body["sync"]["disabled_in_paper"] is True

    # 2) PUT /api/reports/traders/config：传非空 Flex Query ID -> HTTP 400 回滚
    r_put_fq = client.put(
        "/api/reports/traders/config",
        json={"flex_query_id": "999888", "partner_name": "不应保存"},
        headers=hdrs,
    )
    assert r_put_fq.status_code == 400
    assert "模拟盘" in r_put_fq.json()["error"]
    assert engine.store.get_meta("flex.query_id") == "1729877"

    r_put_tc = client.put(
        "/api/reports/traders/config",
        json={"trade_confirm_query_id": "777888"},
        headers=hdrs,
    )
    assert r_put_tc.status_code == 400
    assert "模拟盘" in r_put_tc.json()["error"]
    assert engine.store.get_meta("flex.trade_confirm_query_id") == "2888999"

    # 3) PUT /api/reports/traders/config：顺带空串仍可正常保存合作名称且不覆写 Flex meta
    r_put_ok = client.put(
        "/api/reports/traders/config",
        json={"flex_query_id": "", "trade_confirm_query_id": "", "partner_name": "模拟合作"},
        headers=hdrs,
    )
    assert r_put_ok.status_code == 200
    ok_body = r_put_ok.json()
    assert ok_body["ok"] is True
    names = {t["id"]: t["name"] for t in ok_body["config"]["traders"]}
    assert names["partner"] == "模拟合作"
    assert engine.store.get_meta("flex.query_id") == "1729877"

    # 4) /api/reports/subbook、/api/reports/pnl 与 /api/reports/pnl.csv 均清空残留 Flex 覆盖与同步态
    subbook = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-10").json()
    assert subbook["flex_meta"]["disabled_in_paper"] is True
    assert subbook["flex_meta"]["query_id"] == ""
    assert subbook["flex_meta"]["trade_confirm_query_id"] == ""
    assert subbook["flex_meta"]["coverage_from"] == ""
    assert subbook["flex_meta"]["coverage_to"] == ""
    assert subbook["flex_meta"]["last_ok_at"] == ""
    assert subbook["flex_meta"]["tc_last_ok_at"] == ""
    assert subbook["flex_meta"]["nav_count"] == 0

    pnl = client.get("/api/reports/pnl?start=2026-12-01&end=2026-12-10").json()
    assert pnl["flex_meta"]["disabled_in_paper"] is True
    assert pnl["flex_meta"]["coverage_from"] == ""
    assert pnl["flex_meta"]["coverage_to"] == ""
    assert pnl["flex_meta"]["last_ok_at"] == ""
    assert pnl["flex_meta"]["nav_count"] == 0
    assert pnl["trade_confirm_configured"] is False
    assert all(d["coverage"] != "covered" for d in pnl["days"])

    csv_resp = client.get("/api/reports/pnl.csv?start=2026-12-01&end=2026-12-10")
    assert csv_resp.status_code == 200

    # 5) AI 确认执行器、网关 sync_data 与 confirmation 卡片在连接/断线/异常三态下的行为
    gw = AIActionBroker()
    rid_confirm, _ = gw.start_run(require_confirm_for_writes=True)
    try:
        card_res = gw.dispatch(engine, rid_confirm, "manage_notices_and_sync", {"op": "sync_data"})
        assert card_res["requires_user_click"] is True
        assert "模拟盘模式已硬禁用 Flex" in card_res["confirm_card"]["detail"]
    finally:
        gw.finish_run(rid_confirm)

    ai_confirm_res = execute_confirmed_proposal(engine, "notices_sync_data", {})
    assert ai_confirm_res["ok"] is True
    assert ai_confirm_res["reconcile_ok"] is True
    assert ai_confirm_res["flex_sync"]["disabled_in_paper"] is True
    assert "模拟盘" in ai_confirm_res["message"]
    assert "禁用 Flex" in ai_confirm_res["message"]

    run_id, _tok = gw.start_run(require_confirm_for_writes=False)
    try:
        gw_res = gw.dispatch(engine, run_id, "manage_notices_and_sync", {"op": "sync_data"})
        assert gw_res["ok"] is True
        assert gw_res["reconcile_ok"] is True
        assert gw_res["flex_sync"]["disabled_in_paper"] is True
        assert "模拟盘" in gw_res["message"]

        # 断线态：无可用同步路径时必须明确返回 ok=False
        fake.disconnect()
        disc_confirm = execute_confirmed_proposal(engine, "notices_sync_data", {})
        assert disc_confirm["ok"] is False
        assert disc_confirm["reconcile_ok"] is False
        assert "未连接" in disc_confirm["error"]
        assert "ui_action" not in disc_confirm

        disc_gw = gw.dispatch(engine, run_id, "manage_notices_and_sync", {"op": "sync_data"})
        assert disc_gw["ok"] is False
        assert disc_gw["reconcile_ok"] is False
        assert "未连接" in disc_gw["error"]

        # 异常态：reconcile 抛异常时亦不得虚报成功
        fake.connect()

        def _boom_reconcile(*_a, **_kw):
            raise RuntimeError("gateway timeout")

        monkeypatch.setattr(fake, "reconcile", _boom_reconcile)
        err_confirm = execute_confirmed_proposal(engine, "notices_sync_data", {})
        assert err_confirm["ok"] is False
        assert err_confirm["reconcile_ok"] is False
        assert "gateway timeout" in err_confirm["error"]
        assert "禁用 Flex" in err_confirm["error"]

        err_gw = gw.dispatch(engine, run_id, "manage_notices_and_sync", {"op": "sync_data"})
        assert err_gw["ok"] is False
        assert err_gw["reconcile_ok"] is False
        assert "gateway timeout" in err_gw["error"]

        # AI 盈亏工具同样不得读取残留覆盖区间将空白日期标为 covered
        ai_pnl = gw.dispatch(engine, run_id, "pnl_and_pairings", {"start_date": "2026-12-01", "end_date": "2026-12-10"})
        assert ai_pnl["ok"] is True
        assert all(d["coverage"] != "covered" for d in ai_pnl["days"])
    finally:
        gw.finish_run(run_id)
