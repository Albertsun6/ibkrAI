"""项目体检 Top 1 回归门禁：面板审计落库、异步路由非阻塞与 repo_pulse AST 精度守护。"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app


def _load_repo_pulse_module():
    repo_root = Path(__file__).resolve().parents[3]
    script = repo_root / ".agents" / "skills" / "project-optimize" / "scripts" / "repo_pulse.py"
    spec = importlib.util.spec_from_file_location("repo_pulse_mod", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_store_audit_accepts_dict_and_persists_heal_and_bookkeeping_audits(engine):
    engine.start()
    # 1) store.audit 传入 dict/list 须自动 JSON 序列化，不可抛 sqlite3.ProgrammingError
    engine.store.audit("tester", "system_upgrade", detail={"trigger": "manual", "to_version": "1.13.0"}, ip="127.0.0.1")
    rows = engine.store.list_audit(limit=20)
    up_rows = [r for r in rows if r["action"] == "system_upgrade"]
    assert up_rows, "system_upgrade 审计未落盘"
    assert json.loads(up_rows[0]["detail"])["trigger"] == "manual"
    assert up_rows[0]["ip"] == "127.0.0.1"

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)
    headers = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf,
    }

    # 2) /api/diagnostics/api-health/heal 须真实落库 api_health_heal 审计且携带 ip
    r_heal = client.post("/api/diagnostics/api-health/heal", json={"force_md": False}, headers=headers)
    assert r_heal.status_code == 200
    rows = engine.store.list_audit(limit=30)
    heal_rows = [r for r in rows if r["action"] == "api_health_heal"]
    assert heal_rows, "api_health_heal 审计被静默吞错丢失"
    assert heal_rows[0]["ip"] != ""

    # 3) routes_bookkeeping 写操作须调用真实 engine.store.audit 落库（非不存在的 record_panel_audit）
    r_person = client.post("/api/bookkeeping/people", json={"name": "审计测试员", "role": "成员"}, headers=headers)
    assert r_person.status_code == 200
    pid = r_person.json()["person"]["id"]
    r_entry = client.post(
        "/api/bookkeeping/entries",
        json={
            "entry_date": "2026-12-10",
            "kind": "expense",
            "category": "数据费",
            "person_id": pid,
            "currency": "USD",
            "raw_amount": 12.5,
            "note": "audit-check",
        },
        headers=headers,
    )
    assert r_entry.status_code == 200
    actions = {r["action"] for r in engine.store.list_audit(limit=50)}
    assert "bookkeeping.person_add" in actions
    assert "bookkeeping.entry_add" in actions


def test_async_routes_do_not_block_event_loop(engine, monkeypatch):
    engine.start()
    app = create_app(engine)
    csrf = panel_csrf_token(engine)
    headers = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "X-CSRF-Token": csrf,
    }

    called = {"flex": 0, "range": 0, "ai_ro": 0, "ai_disp": 0}

    def _slow_sync_flex(*_args, **_kwargs):
        called["flex"] += 1
        time.sleep(0.25)
        return {"ok": True, "skipped": True}

    def _slow_range_pricer(*_args, **_kwargs):
        called["range"] += 1
        time.sleep(0.25)
        return {"ok": True, "candidates": []}

    def _slow_ai_tool(*_args, **_kwargs):
        called["ai_ro"] += 1
        time.sleep(0.25)
        return {"ok": True, "branch": "readonly"}

    def _slow_ai_dispatch(*_args, **_kwargs):
        called["ai_disp"] += 1
        time.sleep(0.25)
        return {"ok": True, "branch": "dispatch"}

    monkeypatch.setattr(engine, "sync_flex_now", _slow_sync_flex)
    monkeypatch.setattr(engine, "analyze_intraday_option_range", _slow_range_pricer)
    monkeypatch.setattr("ibkr_engine.web.routes_ai.exec_ai_tool", _slow_ai_tool)
    monkeypatch.setattr(app.state.ai_broker, "dispatch", _slow_ai_dispatch)
    run_id, run_token = app.state.ai_broker.start_run(session_id="test-nonblock", provider="codex")

    async def _measure_max_loop_stall(coro_fn) -> tuple[float, httpx.Response]:
        max_gap = 0.0
        done = False

        async def _heartbeat():
            nonlocal max_gap
            last = time.perf_counter()
            while not done:
                await asyncio.sleep(0.02)
                now = time.perf_counter()
                max_gap = max(max_gap, now - last)
                last = now

        hb = asyncio.create_task(_heartbeat())
        await asyncio.sleep(0.01)
        try:
            resp = await coro_fn()
        finally:
            done = True
            await hb
        return max_gap, resp

    async def _run_checks():
        transport = httpx.ASGITransport(app=app)
        ai_headers = {
            "Content-Type": "application/json",
            "X-AI-Run-Id": run_id,
            "X-AI-Run-Token": run_token,
        }
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            r_flex = await _measure_max_loop_stall(
                lambda: ac.post(
                    "/api/ledger/sync-flex",
                    json={},
                    headers={**headers, "Content-Type": "application/json"},
                )
            )
            r_range = await _measure_max_loop_stall(
                lambda: ac.post(
                    "/api/options/range-pricer",
                    json={"symbol": "NVDA", "low": 100.0, "high": 120.0},
                    headers={**headers, "Content-Type": "application/json"},
                )
            )
            r_ai_ro = await _measure_max_loop_stall(
                lambda: ac.post(
                    "/api/ai/act",
                    json={"tool": "risk_and_alarms", "args": {}},
                    headers=ai_headers,
                )
            )
            r_ai_disp = await _measure_max_loop_stall(
                lambda: ac.post(
                    "/api/ai/act",
                    json={"tool": "option_range_strategy", "args": {"symbol": "NVDA"}},
                    headers=ai_headers,
                )
            )
        return r_flex, r_range, r_ai_ro, r_ai_disp

    (
        (gap_flex, resp_flex),
        (gap_range, resp_range),
        (gap_ai_ro, resp_ai_ro),
        (gap_ai_disp, resp_ai_disp),
    ) = asyncio.run(_run_checks())
    for label, resp in (
        ("sync-flex", resp_flex),
        ("range-pricer", resp_range),
        ("ai-readonly", resp_ai_ro),
        ("ai-dispatch", resp_ai_disp),
    ):
        assert resp.status_code == 200, f"{label} 返回非 200: {resp.status_code} {resp.text}"
        assert resp.json().get("ok") is True, f"{label} 响应 ok!=True: {resp.text}"
    assert resp_ai_ro.json().get("branch") == "readonly"
    assert resp_ai_disp.json().get("branch") == "dispatch"
    assert called["flex"] == 1 and called["range"] == 1 and called["ai_ro"] == 1 and called["ai_disp"] == 1
    assert gap_flex < 0.12, f"/api/ledger/sync-flex 阻塞主事件循环 {gap_flex:.3f}s"
    assert gap_range < 0.12, f"/api/options/range-pricer 阻塞主事件循环 {gap_range:.3f}s"
    assert gap_ai_ro < 0.12, f"/api/ai/act(readonly) 阻塞主事件循环 {gap_ai_ro:.3f}s"
    assert gap_ai_disp < 0.12, f"/api/ai/act(dispatch) 阻塞主事件循环 {gap_ai_disp:.3f}s"


def test_concurrent_manual_lot_pairing_prevents_over_allocation(engine):
    """两个并发平仓配对竞争同一笔开仓余量时，必须原子串行校验，最多一方保存成功且绝不超配。"""
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone
    import threading
    from ibkr_engine.models import ObservedExecution

    engine.start()
    app = create_app(engine)
    for eid, oid, side, qty, px, day in (
        ("CONC_O1", 101, "BOT", 50.0, 200.0, 20),
        ("CONC_O2", 102, "BOT", 50.0, 210.0, 21),
        ("CONC_C1", 103, "SLD", 50.0, 220.0, 22),
        ("CONC_C2", 104, "SLD", 50.0, 225.0, 23),
    ):
        engine.store.observe_execution(
            ObservedExecution(
                exec_id=eid,
                ib_order_id=oid,
                perm_id=oid,
                symbol="AAPL",
                side=side,
                qty=qty,
                price=px,
                time=datetime(2026, 11, day, 10, 0, tzinfo=timezone.utc),
                account="U1***99",
                realized_pnl=0.0,
                currency="USD",
            )
        )

    run_id, run_token = app.state.ai_broker.start_run(session_id="s-conc", provider="codex")
    ai_headers = {
        "Content-Type": "application/json",
        "X-AI-Run-Id": run_id,
        "X-AI-Run-Token": run_token,
    }
    barrier = threading.Barrier(2)

    def _submit(close_id: str) -> tuple[int, dict]:
        client = TestClient(app)
        barrier.wait(timeout=3.0)
        resp = client.post(
            "/api/ai/act",
            json={
                "tool": "manage_lot_pairing",
                "args": {
                    "op": "save",
                    "close_exec_id": close_id,
                    "allocations": [{"open_exec_id": "CONC_O1", "qty": 50.0}],
                },
            },
            headers=ai_headers,
        )
        return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_submit, "CONC_C1")
        f2 = pool.submit(_submit, "CONC_C2")
        r1 = f1.result(timeout=10.0)
        r2 = f2.result(timeout=10.0)

    ok_count = sum(1 for code, data in (r1, r2) if code == 200 and data.get("ok") is True)
    fail_count = sum(1 for code, data in (r1, r2) if code == 400 and data.get("ok") is False)
    assert ok_count == 1 and fail_count == 1, f"并发竞争同一开仓余量结果异常: r1={r1}, r2={r2}"
    o1_total = sum(
        float(row["qty"])
        for row in engine.store.list_manual_pairings()
        if row["open_exec_id"] == "CONC_O1"
    )
    assert o1_total == 50.0, f"发生并发超额分配: open_exec_id=CONC_O1 累计分配 {o1_total}"


def test_api_ai_act_rejects_run_revoked_while_queued_in_worker(engine, monkeypatch):
    """通过外层 verify_run 后若在工作线程排队期间被 finish_run 撤销，工作线程必须重验并拒绝对话动作。"""
    import threading

    engine.start()
    app = create_app(engine)
    broker = app.state.ai_broker
    run_id, run_token = broker.start_run(session_id="s-revoke", provider="codex")

    orig_verify = broker.verify_run
    worker_entered = threading.Event()
    revoked_done = threading.Event()
    verify_calls = {"n": 0}
    dispatch_calls = {"n": 0}

    def _wrapped_verify(rid: str, tok: str) -> bool:
        verify_calls["n"] += 1
        if verify_calls["n"] == 2:
            worker_entered.set()
            revoked_done.wait(timeout=3.0)
        return orig_verify(rid, tok)

    def _spy_dispatch(*_args, **_kwargs):
        dispatch_calls["n"] += 1
        return {"ok": True}

    monkeypatch.setattr(broker, "verify_run", _wrapped_verify)
    monkeypatch.setattr(broker, "dispatch", _spy_dispatch)

    def _revoker() -> None:
        assert worker_entered.wait(timeout=3.0)
        broker.finish_run(run_id)
        revoked_done.set()

    t = threading.Thread(target=_revoker, daemon=True)
    t.start()
    client = TestClient(app)
    resp = client.post(
        "/api/ai/act",
        json={"tool": "engine_control", "args": {"op": "pause"}},
        headers={
            "Content-Type": "application/json",
            "X-AI-Run-Id": run_id,
            "X-AI-Run-Token": run_token,
        },
    )
    t.join(timeout=3.0)
    assert resp.status_code == 403, f"排队撤销后未返回 403: {resp.status_code} {resp.text}"
    assert verify_calls["n"] == 2
    assert dispatch_calls["n"] == 0
    assert bool(engine.snapshot().get("paused")) is False


def test_repo_pulse_ast_false_positive_guards(tmp_path):
    rp = _load_repo_pulse_module()

    # 1) 平级 elif 链不虚增控制流嵌套深度
    elif_src = (
        "def f(x: int) -> int:\n"
        "    if x == 1:\n        return 1\n"
        + "".join(f"    elif x == {i}:\n        return {i}\n" for i in range(2, 12))
        + "    return 0\n"
    )
    ast_info = rp.analyze_python_ast("pkg/sample.py", elif_src)
    assert ast_info["deep_nested_funcs"] == [], f"平级 elif 被误判为深嵌套: {ast_info['deep_nested_funcs']}"

    # 2) if TYPE_CHECKING 仅类型导入不计入运行时循环依赖图；from pkg import submod 不连包根 __init__.py
    init_src = "from pkg import a\n"
    a_src = (
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from pkg import b\n"
        "from pkg import b_mod\n"
    )
    b_src = "from pkg import a\n"
    b_mod_src = "VAL = 1\n"
    file_texts = {
        "src/pkg/__init__.py": init_src,
        "src/pkg/a.py": a_src,
        "src/pkg/b.py": b_src,
        "src/pkg/b_mod.py": b_mod_src,
    }
    py_infos = {rel: rp.analyze_python_ast(rel, txt) for rel, txt in file_texts.items()}
    arch = rp.analyze_architecture(py_infos, file_texts)
    assert arch["circular_dependencies_count"] == 0, f"误报循环依赖: {arch['circular_dependencies']}"

    # 3) 测试函数调用同文件内含 assert 的 helper（如 _run_node）不误判为弱断言
    test_src = (
        "def _run_node(script: str) -> None:\n"
        "    assert script != ''\n\n"
        "def test_via_helper():\n"
        "    _run_node('ok')\n"
    )
    test_health, _ = rp.analyze_test_health(
        tmp_path,
        ["tests/test_sample_helper.py"],
        {"tests/test_sample_helper.py": test_src},
        [],
        [],
    )
    assert test_health["weak_test_candidates_count"] == 0, (
        f"同文件断言 helper 被误判为弱断言: {test_health['weak_test_candidates']}"
    )

    # 4) 函数体内延迟导入不误报为顶层冷启动循环依赖
    lazy_texts = {
        "src/pkg/x.py": "from pkg import y\n",
        "src/pkg/y.py": "def helper():\n    from pkg import x\n    return x\n",
    }
    lazy_infos = {rel: rp.analyze_python_ast(rel, txt) for rel, txt in lazy_texts.items()}
    lazy_arch = rp.analyze_architecture(lazy_infos, lazy_texts)
    assert lazy_arch["circular_dependencies_count"] == 0, (
        f"函数内延迟导入被误判为顶层循环依赖: {lazy_arch['circular_dependencies']}"
    )

    # 5) 纯 import try...except Exception 归入可选依赖（如 cursor_sdk 降级），但重新 raise 的强制依赖不剪枝
    opt_info = rp.analyze_python_ast(
        "src/pkg/opt.py",
        "def f():\n    try:\n        from cursor_sdk import Client\n    except Exception:\n        return None\n",
    )
    assert "cursor_sdk" in opt_info["optional_top_imports"]
    assert "cursor_sdk" not in opt_info["regular_top_imports"]

    hard_info = rp.analyze_python_ast(
        "src/pkg/hard.py",
        (
            "def f1():\n    try:\n        import hard_dep\n"
            "    except Exception as exc:\n        raise RuntimeError('missing') from exc\n\n"
            "def f2():\n    try:\n        import hard_dep2\n"
            "    except Exception:\n        raise\n"
        ),
    )
    assert {"hard_dep", "hard_dep2"} <= hard_info["regular_top_imports"]
    assert not ({"hard_dep", "hard_dep2"} & hard_info["optional_top_imports"])

    # 6) 子工程嵌套 vendor/ 目录识别（如 restart/engine/vendor/ibapi-10.50.02）
    (tmp_path / "restart" / "engine" / "vendor" / "ibapi-10.50.02" / "ibapi").mkdir(parents=True)
    (tmp_path / "restart" / "engine" / "vendor" / "ibapi-10.50.02" / "ibapi" / "__init__.py").write_text("", encoding="utf-8")
    assert "ibapi" in rp._discover_vendor_modules(tmp_path)

    # 7) CSS Token 仅对设计系统前缀告警，不把跨子工程普通 --bg 误报为违规
    cons = rp.analyze_consistency(
        ["static/desk-tokens.css", "a/app.css", "b/app.css", "static/bad.css"],
        {
            "static/desk-tokens.css": ":root { --c-bg: #000; }\n",
            "a/app.css": ":root { --bg: #111; }\n",
            "b/app.css": ":root { --bg: #222; }\n",
            "static/bad.css": ".x { --c-bg: #fff; }\n",
        },
    )
    bad_files = [item["file"] for item in cons["css_token_redeclarations"]]
    assert bad_files == ["static/bad.css"], f"CSS Token 检测误报或漏报: {cons['css_token_redeclarations']}"

    # 8) _adr_is_settled 仅解析状态元数据行，正文含 manage_draft 不误判为未定稿
    assert rp._adr_is_settled("---\nstatus: Accepted\n---\n\n正文提及 manage_draft(create)\n") is True
    assert rp._adr_is_settled("---\nstatus: Proposed\n---\n\n正文\n") is False


def test_repo_pulse_ast_match_and_trystar_support():
    import ast

    rp = _load_repo_pulse_module()

    # 1) Python 3.9+ 通用：普通 try/except 嵌套内层 ExceptHandler 重抛时不得误归为可选依赖
    base_src = """\
try:
    import hard_nested_try
except Exception:
    try:
        fallback()
    except RuntimeError:
        raise
"""
    base_info = rp.analyze_python_ast("src/pkg/base_try.py", base_src)
    assert base_info["syntax_error"] is None
    assert "hard_nested_try" in base_info["regular_top_imports"]
    assert "hard_nested_try" not in base_info["optional_top_imports"]

    # 2) Python 3.10+：match/case 顶层导入、嵌套函数与平级多 case 深度不虚增
    if hasattr(ast, "Match"):
        match_src = """\
from typing import TYPE_CHECKING

match MODE:
    case "a":
        import mod_in_match
    case "b":
        from pkg import sub_in_match
    case "c":
        if TYPE_CHECKING:
            from pkg import only_tc
    case _:
        def lazy_fn():
            import lazy_only
            return lazy_only

def flat_match(x: int) -> int:
    match x:
        case 1:
            return 1
        case 2:
            return 2
        case 3:
            return 3
        case 4:
            return 4
        case 5:
            return 5
        case 6:
            return 6
        case 7:
            return 7
        case _:
            return 0
"""
        match_info = rp.analyze_python_ast("src/pkg/modern_match.py", match_src)
        assert match_info["syntax_error"] is None
        top_mods = {(lvl, mod, tuple(names)) for lvl, mod, names in match_info["top_full_imports"]}
        assert (0, "mod_in_match", ()) in top_mods
        assert (0, "pkg", ("sub_in_match",)) in top_mods
        assert (0, "pkg", ("only_tc",)) not in top_mods
        assert (0, "lazy_only", ()) not in top_mods
        assert any(mod == "lazy_only" for _, mod, _ in match_info["full_imports"])
        assert "mod_in_match" in match_info["regular_top_imports"]
        assert "pkg" in match_info["regular_top_imports"]
        assert "only_tc" not in match_info["regular_top_imports"]
        assert {f["function"] for f in match_info["funcs"]} == {"lazy_fn", "flat_match"}
        assert match_info["total_funcs"] == 2
        assert match_info["deep_nested_funcs"] == []

    # 3) Python 3.11+：try...except* 可选/强制导入、宽泛静默吞错与 match+TryStar 5 层深嵌套
    if hasattr(ast, "TryStar"):
        trystar_src = """\
try:
    import opt_star
except* ImportError:
    pass

try:
    import hard_star
except* Exception as eg:
    match eg.message:
        case _:
            raise

def silent_trystar():
    try:
        work()
    except* Exception:
        pass

def deep_modern(x: int, items: list[int]) -> int:
    match x:
        case 1:
            try:
                if items:
                    for it in items:
                        while it > 0:
                            it -= 1
            except* ValueError:
                pass
    return 0
"""
        star_info = rp.analyze_python_ast("src/pkg/modern_trystar.py", trystar_src)
        assert star_info["syntax_error"] is None
        assert "opt_star" in star_info["optional_top_imports"]
        assert "opt_star" not in star_info["regular_top_imports"]
        assert "hard_star" in star_info["regular_top_imports"]
        assert "hard_star" not in star_info["optional_top_imports"]
        assert len(star_info["broad_silent_except_lines"]) == 1
        deep_by_name = {d["function"]: d["depth"] for d in star_info["deep_nested_funcs"]}
        assert deep_by_name.get("deep_modern") == 5


def test_ai_navigation_and_tier0_support_new_adr0019_routes(engine):
    from ibkr_engine.ai_actions import validate_ui_route
    from ibkr_engine.ai_tier0 import _NON_TICKER_WORDS, match_tier0_command

    assert validate_ui_route("trades") == ("#trades", None)
    assert validate_ui_route("bookkeeping") == ("#bookkeeping", None)
    assert validate_ui_route("screener") == ("#screener", None)
    assert validate_ui_route("returns", tab="best_time") == ("#returns?tab=best_time", None)
    assert validate_ui_route("returns", tab="fills") == ("#returns?tab=fills", None)
    assert validate_ui_route("ops") == ("#returns?tab=fills", None)
    assert validate_ui_route("returns", tab="ops") == ("#returns?tab=fills", None)

    for word in ("TRADES", "BOOKKEEPING", "SCREENER"):
        assert word in _NON_TICKER_WORDS

    cases = [
        ("打开交易历史", "#trades"),
        ("打开多人记账", "#bookkeeping"),
        ("切到选股器", "#screener"),
        ("打开最佳时间", "#returns?tab=best_time"),
        ("#bookkeeping", "#bookkeeping"),
    ]
    for prompt, expected_route in cases:
        m = match_tier0_command(prompt)
        assert m is not None and m.tool_name == "ui_navigate", f"未命中 Tier-0 导航: {prompt}"
        assert m.target == expected_route, f"{prompt} -> {m.target} (期望 {expected_route})"


def test_snapshot_amend_counts_indexes_and_stamp_cache(engine):
    from ibkr_engine.order_history_store import amend_counts_by_order

    idx_names = {
        r["name"]
        for r in engine.store.conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    }
    assert "idx_ocl_event_id" in idx_names
    assert "idx_submit_action_oid" in idx_names

    bp1, bo1 = amend_counts_by_order(engine.store.conn)
    bp2, bo2 = amend_counts_by_order(engine.store.conn)
    assert bp1 == bp2 == {} and bo1 == bo2 == {}

    engine.store.conn.execute(
        "INSERT INTO order_change_log(at, perm_id, client_id, ib_order_id, draft_id, symbol, event_type, field) "
        "VALUES ('2026-12-10T10:00:00Z', 9001, 71, 501, 'd1', 'NVDA', 'amended', 'lmtPrice')"
    )
    engine.store.conn.execute(
        "INSERT INTO order_change_log(at, perm_id, client_id, ib_order_id, draft_id, symbol, event_type, field) "
        "VALUES ('2026-12-10T10:01:00Z', 0, 71, 502, 'd2', 'AAPL', 'amended', 'lmtPrice')"
    )
    engine.store.conn.commit()
    bp3, bo3 = amend_counts_by_order(engine.store.conn)
    assert bp3.get(9001) == 1
    assert bo3.get(502) == 1


def test_frontend_desk_ui_error_state_and_ime_esc_guards():
    static = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    assert "errorBlock" in (static / "desk-ui.js").read_text(encoding="utf-8")
    for fname in ("bookkeeping.js", "trades-history.js", "ledger-time.js"):
        txt = (static / fname).read_text(encoding="utf-8")
        assert "state.error" in txt, f"{fname} 缺少 state.error 错误态跟踪"
        assert "U.errorBlock" in txt, f"{fname} 未复用公共组件 DeskUI.errorBlock"
    wl_txt = (static / "watchlist.js").read_text(encoding="utf-8")
    assert "event.isComposing || event.keyCode === 229" in wl_txt
    css_txt = (static / "desk.css").read_text(encoding="utf-8")
    assert ".lg-tbl th.num" in css_txt and ".lg-tbl td.num" in css_txt


def test_top3_returns_and_screener_two_row_compact_top_panel():
    import shutil
    import subprocess

    node = shutil.which("node")
    assert node
    static = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const staticDir = process.argv[1];
const makeEl = (id) => ({
  id,
  innerHTML: "",
  hidden: false,
  value: "",
  style: {},
  _listeners: {},
  addEventListener(ev, fn) { this._listeners[ev] = fn; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
});

const hostLedger = makeEl("ledger-root");
const histPanel = makeEl("history-panel");
const scrEl = makeEl("scr");
const els = { "ledger-root": hostLedger, "history-panel": histPanel, "scr": scrEl };

const fakeSubbook = {
  ok: true,
  active_trader: "partner",
  start_date: "2026-11-27",
  end_date: "2026-12-10",
  cutoff_date: "2026-12-10",
  earliest_date: "2026-11-01",
  config: { coop_start_date: "2026-11-27", partner_name: "合作", me_name: "我" },
  account: { net_liquidation_usd: 125000, daily_pnl_usd: 1850 },
  cards: {
    partner: { trader_id: "partner", name: "合作", net_pnl_usd: 898.8, trade_count: 1, win_rate_pct: 100, unrealized_pnl_usd: 452.34, unsettled_usd: 898.8 },
    me: { trader_id: "me", name: "我", net_pnl_usd: 497, trade_count: 1, win_rate_pct: 100, unrealized_pnl_usd: 0 },
    all: { trader_id: "all", name: "账户合计", net_pnl_usd: 1395.8, trade_count: 2, win_rate_pct: 100, unrealized_pnl_usd: 452.34 },
  },
  margin_interest: { net_usd: -7 },
  reconcile: { ok: true, has_gap: false, gap_usd: 0 },
  round_trips: [],
  open_lots: [],
  fills: [],
  by_symbol: [],
  settlements: [],
};

const fakePnlTime = {
  ok: true,
  start_date: "2026-11-27",
  end_date: "2026-12-10",
  people: [{ id: "partner", name: "合作", active: true }, { id: "me", name: "我", active: true }],
  summary: { gross_win_usd: 1200, gross_loss_usd: -300, fee_usd: 12.5, net_pnl_usd: 900, win_rate_pct: 66.7, closed_count: 3 },
  pnl_rows: [],
  by_symbol: [],
  time_analytics: {
    by_session: [{ id: "open_1h", label: "开盘", range_et: "09:30-10:30", closed_count: 2, win_rate_pct: 100, gross_win_usd: 1200, gross_loss_usd: 0, net_pnl_usd: 1200 }],
    by_hour: [],
    meta: { eligible_count: 3, excluded_no_time_count: 0, excluded_non_us_count: 0 }
  }
};

const ctx = {
  window: {},
  location: { hash: "#returns" },
  localStorage: { getItem: () => null, setItem: () => {} },
  document: {
    readyState: "complete",
    getElementById: (id) => els[id] || null,
    createElement: () => makeEl(""),
    addEventListener: () => {},
    querySelector: () => null,
    querySelectorAll: () => [],
  },
  fetch: (url) => Promise.resolve({
    ok: true,
    json: () => Promise.resolve(url.indexOf("pnl-time") >= 0 ? fakePnlTime : fakeSubbook),
  }),
  setTimeout,
  clearTimeout,
  Promise, Number, String, Object, Math, Date, JSON, isFinite, encodeURIComponent, console,
};
ctx.window = ctx;
ctx.globalThis = ctx;

for (const fn of ["desk-core.js", "desk-ui.js", "ledger-time.js", "ledger.js", "desk-grid.js"]) {
  vm.runInNewContext(fs.readFileSync(path.join(staticDir, fn), "utf-8"), ctx);
}

setTimeout(() => {
  const countRows = (html) => (html.match(/class="dui-top-row"/g) || []).length;
  // 1) #returns 常规 pnl 页签：严格 2 行顶栏，无旧三卡片，按 ADR-0024 v11 挂全部归属/时段/同步控件
  const pnlHtml = hostLedger.innerHTML;
  if (countRows(pnlHtml) !== 2) throw new Error("returns pnl top rows != 2: " + countRows(pnlHtml));
  if (pnlHtml.includes("sb-cards")) throw new Error("returns still renders legacy sb-cards");
  for (const attr of ["data-sb-owner", "data-sb-session", "data-sb-sync", "data-sb-sync-flex"]) {
    if (!pnlHtml.includes(attr)) throw new Error("returns missing control: " + attr);
  }
  if (pnlHtml.includes("USD") || pnlHtml.includes("$")) throw new Error("returns contains redundant currency");

  // 2) #returns?tab=best_time：严格 2 行顶栏（消除双顶栏堆叠）
  ctx.LedgerTimeView._state.data = fakePnlTime;
  hostLedger._listeners.click({
    target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "best_time" } : null },
    stopPropagation: () => {},
  });
  const btHtml = hostLedger.innerHTML;
  if (countRows(btHtml) !== 2) throw new Error("returns best_time top rows != 2 (double topbar!): " + countRows(btHtml));
  if (!btHtml.includes("data-lt-basis")) throw new Error("returns best_time missing inline basis switch");
  // 子表刷新并不会重绘外层页头，切换口径时必须同步更新选中态。
  for (const basis of ["exit", "entry", "exit"]) {
    hostLedger._listeners.click({
      target: { closest: sel => sel === "[data-lt-basis]" ? { getAttribute: () => basis } : null }
    });
    const button = hostLedger.innerHTML.split('data-lt-basis="' + basis + '"')[1].split(">")[0];
    if (!button.includes('class="is-on"') || !button.includes('aria-pressed="true"')) {
      throw new Error("stale embedded time basis: " + basis);
    }
  }

  // 3) #screener 默认态：严格 2 行顶栏，默认收起 4x2 高级区间网格
  const sState = { source: "picks", preset: 0, sectors: [], cap: ["100", ""], pe: ["", ""], dy: ["", ""], adr20: ["3", ""], ivr: ["", ""], spread: ["", "0.25"], rs: ["", ""], liq: ["6", ""], page: 0 };
  const scrCtx = {
    rows: [{ symbol: "NVDA", name: "英伟达", group: "半导体" }],
    metrics: {}, quotes: {},
    getScrState: () => sState,
    getScreeningCfg: () => ({ min_mcap_yi_usd: 100, mega_mcap_yi_usd: 2000, min_adr20_pct: 3, max_spread_pct: 2.5, min_liquidity_score: 6 }),
    derived: () => null, fmtNum: (v, d) => Number(v).toFixed(d), fmtPct: () => "--", fVol: () => "--", priceTone: () => "",
  };
  ctx.DeskGrid.renderScreener(scrCtx);
  const scrHtml0 = scrEl.innerHTML;
  if (countRows(scrHtml0) !== 2) throw new Error("screener default top rows != 2: " + countRows(scrHtml0));
  if (scrHtml0.includes("dui-adv-grid")) throw new Error("screener should collapse adv grid by default");
  if (!scrHtml0.includes('data-s="adv"')) throw new Error("screener missing adv toggle");

  // 4) #screener 展开高级区间：渲染 4x2 网格且含全部 8 组 data-r
  scrEl._advOpen = true;
  ctx.DeskGrid.renderScreener(scrCtx);
  const scrHtml1 = scrEl.innerHTML;
  if (!scrHtml1.includes("dui-adv-grid")) throw new Error("screener adv grid not rendered when open");
  for (const rk of ["cap", "adr20", "ivr", "spread", "rs", "liq", "pe", "dy"]) {
    if (!scrHtml1.includes('data-r="' + rk + '"')) throw new Error("screener adv missing range: " + rk);
  }
  console.log("TOP3_OK");
  process.exit(0);
}, 50);
"""
    proc = subprocess.run([node, "-e", script, str(static)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0 and "TOP3_OK" in (proc.stdout or ""), (proc.stdout or "") + (proc.stderr or "")


def test_top4b_sendbeacon_body_token_and_upgrade_draining_guard(engine, monkeypatch):
    from fastapi.testclient import TestClient
    from ibkr_engine import auto_updater
    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.web.app import create_app

    engine.start()
    client = TestClient(create_app(engine))
    tok = panel_csrf_token(engine)
    same_origin = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}

    # 1) sendBeacon 离页释放携带 Origin + JSON body csrf_token（无 X-CSRF-Token 头）应放行 200
    for path, payload in (
        ("/api/picks/presence", {"active": False, "symbols": [], "indices": False, "csrf_token": tok}),
        ("/api/watchlist/presence", {"active": False, "csrf_token": tok}),
        ("/api/options/chain/release", {"owner": "tab1_chain_tab", "csrf_token": tok}),
    ):
        r_ok = client.post(path, json=payload, headers=same_origin)
        assert r_ok.status_code == 200, f"sendBeacon body_token 应放行: {path} -> {r_ok.status_code} {r_ok.text}"
        r_bad = client.post(path, json={**payload, "csrf_token": "wrong-tok"}, headers=same_origin)
        assert r_bad.status_code == 403, f"错误 body_token 应 403: {path}"

    # 2) 升级排空期间：普通写路由与新增订阅 presence 返回 503；纯释放路由返回 200
    monkeypatch.setattr(auto_updater, "is_upgrade_draining", lambda: True)
    hdr_csrf = {**same_origin, "X-CSRF-Token": tok}

    r_wl = client.post("/api/watchlist/toggle", json={"symbol": "AAPL"}, headers=hdr_csrf)
    assert r_wl.status_code == 503 and r_wl.json().get("upgrading") is True
    r_sync = client.post("/api/ledger/sync-fills", headers=hdr_csrf)
    assert r_sync.status_code == 503
    # picks/presence 新增订阅（active=True 或带 symbols/indices）在排空期应拦截 503
    r_sub = client.post("/api/picks/presence", json={"active": False, "symbols": ["NVDA"], "indices": True, "csrf_token": tok}, headers=same_origin)
    assert r_sub.status_code == 503

    # 纯离页释放路由在排空期应放行 200
    r_rel1 = client.post("/api/picks/presence", json={"active": False, "symbols": [], "indices": False, "csrf_token": tok}, headers=same_origin)
    assert r_rel1.status_code == 200
    r_rel2 = client.post("/api/watchlist/presence", json={"active": False, "csrf_token": tok}, headers=same_origin)
    assert r_rel2.status_code == 200
    r_rel3 = client.delete("/api/stock/watch?symbol=AAPL", headers=hdr_csrf)
    assert r_rel3.status_code == 200
    r_rel4 = client.post("/api/options/chain/release", json={"owner": "tab1_chain_tab", "csrf_token": tok}, headers=same_origin)
    assert r_rel4.status_code == 200



