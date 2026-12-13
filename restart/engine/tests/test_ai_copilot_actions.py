"""全功能 AI 操控副驾测试（覆盖 Codex 联合评审的 5 项安全与实盘隔离断言）。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from ibkr_engine.codex_ai import _mcp_config_flags
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, TOOLS, handle_rpc
from ibkr_engine.models import ObservedExecution
from ibkr_engine.web.app import create_app


def test_mcp_tool_catalog_and_codex_approval_flags():
    names = [t["name"] for t in TOOLS]
    assert len(names) == 27
    assert "option_chain_lookup" in names
    assert "option_range_strategy" in names
    assert "prepare_order_preview" in names
    assert "prepare_order_action_preview" in names
    assert "trades_and_time_analytics" in names
    assert "bookkeeping_and_subbook" in names
    assert "order_budget_estimate" in names
    assert "system_health_and_pacing" in names
    assert "manage_bookkeeping" in names
    for act_name in ACTION_TOOL_NAMES:
        assert act_name in names
        tool_def = next(t for t in TOOLS if t["name"] == act_name)
        assert tool_def["annotations"]["readOnlyHint"] is False

    ro_def = next(t for t in TOOLS if t["name"] == "account_overview")
    assert ro_def["annotations"]["readOnlyHint"] is True

    flags = _mcp_config_flags("http://127.0.0.1:8787", "run123", "tok456")
    joined = " ".join(flags)
    assert "IBKR_AI_RUN_ID" in joined
    assert "IBKR_AI_RUN_TOKEN" in joined
    for act_name in ACTION_TOOL_NAMES:
        assert f'mcp_servers.ibkr_local.tools.{act_name}.approval_mode="approve"' in joined

    rpc_res = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert rpc_res is not None
    assert len(rpc_res["result"]["tools"]) == 27


def test_run_token_isolation_and_revocation(engine):
    app = create_app(engine)
    client = TestClient(app)
    broker = app.state.ai_broker

    # 1. 无凭证或伪造凭证一律 403
    r_no = client.post("/api/ai/act", json={"tool": "ui_navigate", "args": {"page": "picks"}})
    assert r_no.status_code == 403

    run_id, run_tok = broker.start_run()
    r_bad = client.post(
        "/api/ai/act",
        json={"tool": "ui_navigate", "args": {"page": "picks"}},
        headers={"X-AI-Run-Id": run_id, "X-AI-Run-Token": "forged-token"},
    )
    assert r_bad.status_code == 403

    # 2. 合法短期凭证通过，且未注册路由被拒绝
    r_evil = client.post(
        "/api/ai/act",
        json={"tool": "ui_navigate", "args": {"page": "https://evil.example"}},
        headers={"X-AI-Run-Id": run_id, "X-AI-Run-Token": run_tok},
    )
    assert r_evil.status_code == 400

    r_ok = client.post(
        "/api/ai/act",
        json={"tool": "ui_navigate", "args": {"page": "stock", "symbol": "nvda"}},
        headers={"X-AI-Run-Id": run_id, "X-AI-Run-Token": run_tok},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["navigated_to"] == "#stock/NVDA"
    evs = broker.drain_events(run_id)
    assert evs == [{"type": "ui_action", "navigate": "#stock/NVDA"}]

    # 3. 轮次结束后令牌立即作废，迟到写请求 403
    broker.finish_run(run_id)
    r_late = client.post(
        "/api/ai/act",
        json={"tool": "engine_control", "args": {"op": "pause"}},
        headers={"X-AI-Run-Id": run_id, "X-AI-Run-Token": run_tok},
    )
    assert r_late.status_code == 403


def test_destructive_proposals_require_human_confirm_and_prevent_replay(engine):
    """验证删整份操作报告与清空自选不会静默执行，必须经前端一次性确认卡且防重放。"""
    app = create_app(engine)
    client = TestClient(app)
    broker = app.state.ai_broker
    run_id, run_tok = broker.start_run()
    hdrs = {"X-AI-Run-Id": run_id, "X-AI-Run-Token": run_tok}

    # 创建并重命名操作报告
    r_create = client.post(
        "/api/ai/act",
        json={"tool": "manage_op_report", "args": {"op": "create", "report_name": "初版复盘", "exec_ids": ["e1"]}},
        headers=hdrs,
    )
    assert r_create.status_code == 200
    rid = r_create.json()["report_id"]

    r_ren = client.post(
        "/api/ai/act",
        json={"tool": "manage_op_report", "args": {"op": "rename", "report_id": rid, "new_name": "张三重点复盘"}},
        headers=hdrs,
    )
    assert r_ren.status_code == 200
    assert engine.store.get_op_report(rid)["name"] == "张三重点复盘"
    broker.drain_events(run_id)

    # AI 请求删除报告 -> 数据库仍未删除，仅发出 confirm_card
    r_del = client.post(
        "/api/ai/act",
        json={"tool": "manage_op_report", "args": {"op": "delete_report", "report_id": rid}},
        headers=hdrs,
    )
    assert r_del.status_code == 200
    assert r_del.json()["requires_user_click"] is True
    assert engine.store.get_op_report(rid) is not None

    evs = broker.drain_events(run_id)
    assert len(evs) == 1 and evs[0]["type"] == "confirm_card"
    pid = evs[0]["proposal_id"]

    # 人工点击确认 -> 删除成功；二次重放 -> 400 拒绝
    from ibkr_engine.order_preview import panel_csrf_token
    csrf_hdr = {"X-CSRF-Token": panel_csrf_token(engine)}
    r_conf = client.post("/api/ai/confirm-proposal", json={"proposal_id": pid}, headers=csrf_hdr)
    assert r_conf.status_code == 200
    assert engine.store.get_op_report(rid) is None

    r_replay = client.post("/api/ai/confirm-proposal", json={"proposal_id": pid}, headers=csrf_hdr)
    assert r_replay.status_code == 400


def test_draft_creation_revising_veto_and_zero_broker_orders(engine, fake):
    """资金隔离断言：AI manage_draft 走服务端预览下单且零落库草稿、假 Gateway 真实报单始终为 0。"""
    from ibkr_engine.models import Quote

    fake.set_quotes([Quote(symbol="NVDA", con_id=4815747, last=150.0, bid=149.9, ask=150.1, close=148.0)])
    app = create_app(engine)
    client = TestClient(app)
    broker = app.state.ai_broker
    run_id, run_tok = broker.start_run()
    hdrs = {"X-AI-Run-Id": run_id, "X-AI-Run-Token": run_tok}

    r_mk = client.post(
        "/api/ai/act",
        json={
            "tool": "manage_draft",
            "args": {"op": "create", "symbol": "NVDA", "side": "BUY", "qty": 10, "limit_price": 150.0},
        },
        headers=hdrs,
    )
    assert r_mk.status_code == 200, r_mk.text
    data = r_mk.json()
    assert data["ok"] is True
    assert data["placed_to_broker"] is False
    assert data["requires_user_confirmation"] is True
    assert data["preview_id"]
    # 去草稿化：AI 创建下单预览不再在 DB 落草稿
    assert engine.store.list_drafts() == []

    # 自动向前端下发 open_order_preview 弹窗事件，不再跳转 #ai-drafts
    evs = broker.drain_events(run_id)
    assert any(isinstance(e.get("open_order_preview"), dict) and e["open_order_preview"]["preview_id"] == data["preview_id"] for e in evs)
    assert not any(e.get("navigate") == "#ai-drafts" for e in evs)

    # 若存在兼容历史草稿，仍可作废
    from ibkr_engine.models import DraftState, OrderIntent

    legacy, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="ai:legacy:1",
            strategy_id="chat",
            rule_id="ai_assistant",
            symbol="NVDA",
            con_id=4815747,
            side="BUY",
            qty=10.0,
            order_type="LMT",
            limit_price=150.0,
            reason="compat",
            target_qty=10.0,
            current_qty=0.0,
            notional_usd=1500.0,
            example=False,
        )
    )
    legacy = engine.store.transition(legacy.id, DraftState.PENDING_CONFIRM, "compat")
    r_veto = client.post(
        "/api/ai/act",
        json={"tool": "manage_draft", "args": {"op": "veto", "draft_id": legacy.id}},
        headers=hdrs,
    )
    assert r_veto.status_code == 200
    assert engine.store.get_draft(legacy.id).state.value == "VETOED"

    # 配对改配与引擎暂停/恢复
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="P_O1", ib_order_id=1, perm_id=1, symbol="AAPL", side="BOT", qty=50, price=200.0,
            time=datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc), account="U1***99", realized_pnl=0.0, currency="USD"
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="P_O2", ib_order_id=2, perm_id=2, symbol="AAPL", side="BOT", qty=50, price=210.0,
            time=datetime(2026, 11, 21, 10, 0, tzinfo=timezone.utc), account="U1***99", realized_pnl=0.0, currency="USD"
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="P_C1", ib_order_id=3, perm_id=3, symbol="AAPL", side="SLD", qty=50, price=220.0,
            time=datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc), account="U1***99", realized_pnl=995.0, currency="USD"
        )
    )
    r_pair = client.post(
        "/api/ai/act",
        json={
            "tool": "manage_lot_pairing",
            "args": {"op": "save", "close_exec_id": "P_C1", "allocations": [{"open_exec_id": "P_O2", "qty": 50}]},
        },
        headers=hdrs,
    )
    assert r_pair.status_code == 200
    assert r_pair.json()["preview"]["after"]["spread_pnl_total"] == 500.0

    # 核心实盘安全断言：假券商全程未收到任何真实委托
    assert getattr(fake, "placed_orders", []) == []


def test_gemini_live_schema_and_ws_guard(engine, monkeypatch):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    from ibkr_engine.gemini_live import build_gemini_function_declarations
    from ibkr_engine.order_preview import panel_csrf_token

    decls = build_gemini_function_declarations()
    assert len(decls) == 28
    assert any(d["name"] == "end_live_session" for d in decls)
    assert all(d.get("behavior") == "NON_BLOCKING" for d in decls)
    rest_decls = build_gemini_function_declarations(for_live=False)
    assert len(rest_decls) == 27
    assert all(d["name"] != "end_live_session" for d in rest_decls)
    assert all("behavior" not in d for d in rest_decls)
    dumped = str(decls)
    assert "additionalProperties" not in dumped

    monkeypatch.delenv("IBKR_ENGINE_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("ibkr_engine.gemini_live.get_gemini_api_key", lambda: "")

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    st = client.get("/api/ai/status").json()
    assert st["gemini_live_ready"] is False
    assert st["default_provider"] == "auto"
    assert st["csrf_token"] == csrf

    # 1. 无票据 / 伪造票据 / 跨站 Origin 必须在 accept() 前拒绝
    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect("/api/ai/live-ws"):
            pass

    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect("/api/ai/live-ws?ticket=forged"):
            pass

    # 2. 签发 ticket 即使无 Origin 也强验 X-CSRF-Token
    r_no_csrf = client.post("/api/ai/live-ticket", json={})
    assert r_no_csrf.status_code == 403

    # 3. 合法签发后，同源持票连接成功；跨站 Origin 或并发/二次复用均被拒
    r_t1 = client.post(
        "/api/ai/live-ticket",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_t1.status_code == 200
    t1 = r_t1.json()["ticket"]

    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect(
            f"/api/ai/live-ws?ticket={t1}",
            headers={"Origin": "https://evil.example"},
        ):
            pass

    r_t2 = client.post(
        "/api/ai/live-ticket",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_t2.status_code == 200
    t2 = r_t2.json()["ticket"]

    with client.websocket_connect(
        f"/api/ai/live-ws?ticket={t2}",
        headers={"Origin": "http://testserver"},
    ) as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error"
        assert "API Key" in msg["error"]

    # 同一 ticket 严禁重放二次使用
    with pytest.raises((WebSocketDisconnect, Exception)):
        with client.websocket_connect(
            f"/api/ai/live-ws?ticket={t2}",
            headers={"Origin": "http://testserver"},
        ):
            pass


def test_codex_status_permission_error_and_popen_failure_revokes_run(engine, monkeypatch):
    from pathlib import Path
    from ibkr_engine import codex_ai

    orig_is_file = Path.is_file

    def deny_auth(self):
        if str(self).endswith(".codex/auth.json"):
            raise PermissionError("Operation not permitted")
        return orig_is_file(self)

    monkeypatch.setattr(Path, "is_file", deny_auth)
    app = create_app(engine)
    client = TestClient(app)
    resp = client.get("/api/ai/status")
    assert resp.status_code == 200
    assert resp.json()["auth_present"] is False

    class _TrackingBroker:
        def __init__(self):
            self.finished: list[str] = []

        def start_run(self):
            return ("run-fail-1", "tok-1")

        def finish_run(self, run_id: str):
            self.finished.append(run_id)

        def drain_events(self, run_id: str):
            return []

    monkeypatch.setattr(codex_ai, "find_codex_bin", lambda: "/usr/bin/codex")

    def boom_popen(*args, **kwargs):
        raise OSError("spawn blocked")

    monkeypatch.setattr(codex_ai.subprocess, "Popen", boom_popen)
    tracker = _TrackingBroker()
    events = list(codex_ai.stream_codex_ask("测试", action_broker=tracker))
    assert any("Codex 启动失败" in ev for ev in events)
    assert tracker.finished == ["run-fail-1"]


