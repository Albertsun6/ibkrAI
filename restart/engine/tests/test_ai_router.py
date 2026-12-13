"""AI Auto 确定性本地/云端路由器、受限工具沙箱、CSRF 与 SSE 流式隔离测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from ibkr_engine import local_llm
from ibkr_engine.ai_router import AUTO_LOCAL_ALLOWED_TOOLS, route_ai_provider
from ibkr_engine.mcp_readonly import TOOLS
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app


def _ready_local(model: str = "qwen2.5-14b-instruct") -> dict:
    return {"ok": True, "ready": True, "models": [model]}


def _offline_local() -> dict:
    return {"ok": True, "ready": False, "models": []}


def test_auto_local_allowed_tools_strictly_subset_of_mcp_and_excludes_writes():
    all_tool_names = {t["name"] for t in TOOLS}
    assert AUTO_LOCAL_ALLOWED_TOOLS <= all_tool_names
    # ADR-0022/0025：高敏系统开关 engine_control 严禁进入 Auto 本地白名单；其余 26 项日常受控工具纳入并受按域动态裁剪与确认卡门禁约束
    assert "engine_control" not in AUTO_LOCAL_ALLOWED_TOOLS
    assert len(AUTO_LOCAL_ALLOWED_TOOLS) == 26


def test_route_ai_provider_all_decision_branches():
    # 1. 本地就绪 + 日常查数/切页/自选/期权试算/下单改撤预览 -> 优先走本地并按业务域动态裁剪 <= 9 个工具
    for q in (
        "打开持仓页",
        "切到自选",
        "看下 NVDA 现价",
        "账户净值多少",
        "查看今日新闻",
        "查看挂单",
        "帮我买 100 股 NVDA 限价 135",
        "平仓 AAPL",
        "改价到 145",
        "看下期权链",
        "测算 NVDA 高低点选权策略",
        "查看近一周盈亏报告",
        "查看多人记账汇总",
        "估算限价 120 买 100 股 NVDA 成本",
    ):
        res = route_ai_provider(q, local_status=_ready_local(), gemini_ready=True, codex_ready=True)
        assert res["ok"] is True, q
        assert res["target"] == "local", q
        assert res["provider"] == "local:qwen2.5-14b-instruct", q
        assert res["reason"] == "local_domain_tools", q
        assert res["pinned_cloud"] is False, q
        assert 1 <= len(res["allowed_tools"]) <= 9, (q, res["allowed_tools"])
        assert set(res["allowed_tools"]) <= AUTO_LOCAL_ALLOWED_TOOLS, q

    # default local-model 别名保持 local-llm
    res_def = route_ai_provider("看看持仓", local_status=_ready_local("local-model"))
    assert res_def["provider"] == "local-llm"
    assert res_def["target"] == "local"

    # 2. pinned_cloud=True 时，哪怕极短跟进句或纯看盘句也必须锁定云端不降级
    for follow_up in ("好的", "确认", "就这个", "打开持仓页"):
        res = route_ai_provider(
            follow_up,
            local_status=_ready_local(),
            gemini_ready=True,
            codex_ready=True,
            pinned_cloud=True,
        )
        assert res["ok"] is True
        assert res["target"] == "gemini"
        assert res["provider"] == "gemini-3-flash-preview"
        assert res["reason"] == "pinned_cloud_thread"
        assert res["pinned_cloud"] is True

    # 3. 主观深度分析 / 投资建议 / 引擎开关 / 多动作串联 / 超长句严格锁定云端
    cn_cloud_cases = [
        "帮我分析要不要买 NVDA",
        "分析为什么今天下跌",
        "怎么看保证金风险",
        "给一个美股宏观估值逻辑建议",
        "暂停策略引擎自动生成草稿",
        "先买 100 股 NVDA 然后再把 TSLA 加入自选",
    ]
    for q in cn_cloud_cases:
        res = route_ai_provider(q, local_status=_ready_local(), gemini_ready=True, codex_ready=True)
        assert res["ok"] is True, q
        assert res["target"] == "gemini", q
        assert res["pinned_cloud"] is True, q

    en_cloud_cases = [
        "why did NVDA drop today",
        "should i buy AAPL now",
        "compare NVDA and AMD valuation thesis",
    ]
    for q in en_cloud_cases:
        res = route_ai_provider(q, local_status=_ready_local(), gemini_ready=True, codex_ready=True)
        assert res["ok"] is True, q
        assert res["target"] == "gemini", q
        assert res["pinned_cloud"] is True, q

    long_read = "看看持仓" + "啊" * 165
    assert len(long_read) > 160
    res_long = route_ai_provider(long_read, local_status=_ready_local(), gemini_ready=True, codex_ready=True)
    assert res_long["target"] == "gemini"
    assert res_long["reason"] == "prompt_too_long"
    assert res_long["pinned_cloud"] is True

    # 6. 本地未就绪（ready=False 或 models=[]）时本地合法句回退云端并锁定云端线程
    for bad_loc in (None, _offline_local(), {"ready": True, "models": []}):
        res_fb = route_ai_provider("看看持仓", local_status=bad_loc, gemini_ready=True, codex_ready=True)
        assert res_fb["ok"] is True
        assert res_fb["target"] == "gemini"
        assert res_fb["reason"] == "local_offline_fallback_cloud"
        assert res_fb["pinned_cloud"] is True

    # 7. 云端回退顺序：preferred_cloud="codex" / gemini 缺失回退 codex
    res_codex_pref = route_ai_provider(
        "分析 NVDA",
        local_status=_ready_local(),
        gemini_ready=True,
        codex_ready=True,
        preferred_cloud="codex",
    )
    assert res_codex_pref["provider"] == "codex"
    assert res_codex_pref["target"] == "codex"

    res_codex_fb = route_ai_provider(
        "分析 NVDA",
        local_status=_ready_local(),
        gemini_ready=False,
        codex_ready=True,
    )
    assert res_codex_fb["provider"] == "codex"
    assert res_codex_fb["target"] == "codex"

    # 8. 无本地且无云端 -> ok=False；云端深度分析指令在无云端时即使本地在线也不能泄露给本地
    res_none = route_ai_provider("看看持仓", local_status=_offline_local(), gemini_ready=False, codex_ready=False)
    assert res_none["ok"] is False
    assert "本地模型未就绪且未配置可用云端引擎" in res_none["error"]

    res_no_cloud_trade = route_ai_provider("帮我分析要不要买 NVDA", local_status=_ready_local(), gemini_ready=False, codex_ready=False)
    assert res_no_cloud_trade["ok"] is False


def test_local_llm_enforces_allowed_tools_schema_and_blocks_unauthorized_calls(engine, monkeypatch):
    # 1. Schema 严格按传入白名单（如账户域裁剪集）过滤，未授权工具不可见
    subset = {"account_overview", "picks_and_watchlist", "ui_navigate"}
    filtered = local_llm.build_openai_tools(allowed_tools=subset)
    names = {item["function"]["name"] for item in filtered}
    assert names == subset
    assert "prepare_order_preview" not in names
    assert "engine_control" not in names

    captured_requests: list[dict] = []
    exec_calls: list[tuple[str, object]] = []
    orig_exec = local_llm._exec_tool_inproc

    def _spy_exec(eng, news_svc, broker, run_id, fname, fargs):
        exec_calls.append((fname, broker))
        return orig_exec(eng, news_svc, broker, run_id, fname, fargs)

    monkeypatch.setattr(local_llm, "_exec_tool_inproc", _spy_exec)

    calls = {"n": 0}

    class _FakeResp:
        def __init__(self, body: dict):
            self.status_code = 200
            self._body = body
            self.text = json.dumps(body, ensure_ascii=False)

        def json(self):
            return self._body

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            captured_requests.append(json)
            calls["n"] += 1
            if calls["n"] == 1:
                # 越权尝试调用 prepare_order_preview、manage_draft，同时混入允许的 account_overview 与 ui_navigate
                return _FakeResp(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "tc_bad_1",
                                            "type": "function",
                                            "function": {
                                                "name": "prepare_order_preview",
                                                "arguments": '{"symbol":"NVDA","side":"BUY","qty":10,"limit_price":140}',
                                            },
                                        },
                                        {
                                            "id": "tc_bad_2",
                                            "type": "function",
                                            "function": {
                                                "name": "manage_draft",
                                                "arguments": '{"op":"create","symbol":"NVDA","side":"BUY","qty":10,"limit_price":140}',
                                            },
                                        },
                                        {
                                            "id": "tc_ok_read",
                                            "type": "function",
                                            "function": {"name": "account_overview", "arguments": "{}"},
                                        },
                                        {
                                            "id": "tc_ok_picks",
                                            "type": "function",
                                            "function": {"name": "picks_and_watchlist", "arguments": "{}"},
                                        },
                                        {
                                            "id": "tc_ok_nav",
                                            "type": "function",
                                            "function": {"name": "ui_navigate", "arguments": '{"page":"positions"}'},
                                        },
                                    ],
                                }
                            }
                        ]
                    }
                )
            return _FakeResp({"choices": [{"message": {"role": "assistant", "content": "已读取持仓并切回持仓页。"}}]})

    monkeypatch.setattr(local_llm.httpx, "Client", _FakeClient)

    from ibkr_engine.ai_actions import AIActionBroker

    broker = AIActionBroker()
    sse_events = list(
        local_llm.stream_local_llm_ask(
            "看看持仓并切到持仓页",
            engine=engine,
            action_broker=broker,
            allowed_tools=subset,
        )
    )
    joined = "".join(sse_events)

    # 下发给 llama-server 的 tools 声明严格等于裁剪子集
    sent_tool_names = {t["function"]["name"] for t in captured_requests[0]["tools"]}
    assert sent_tool_names == subset

    # 未授权工具从未进入 _exec_tool_inproc，也未创建草稿或预览弹窗
    called_names = [name for name, _ in exec_calls]
    assert "prepare_order_preview" not in called_names
    assert "manage_draft" not in called_names
    assert called_names == ["account_overview", "picks_and_watchlist", "ui_navigate"]

    # 授权工具均以 require_confirm_for_writes=True 的本地受控 broker 传入
    for _name, passed_broker in exec_calls:
        assert passed_broker is broker

    # 工具拒绝回传给模型明确错误文案
    second_msgs = captured_requests[1]["messages"]
    tool_msgs = {m["tool_call_id"]: json.loads(m["content"]) for m in second_msgs if m.get("role") == "tool"}
    assert tool_msgs["tc_bad_1"]["ok"] is False
    assert "Auto 模式下本地模型无权调用 prepare_order_preview" in tool_msgs["tc_bad_1"]["error"]
    assert tool_msgs["tc_bad_2"]["ok"] is False
    assert "Auto 模式下本地模型无权调用 manage_draft" in tool_msgs["tc_bad_2"]["error"]
    assert tool_msgs["tc_ok_picks"]["ok"] is True

    assert '"open_order_preview"' not in joined
    assert '"navigate": "#positions"' in joined
    assert engine.store.list_drafts() == []


def test_ai_stream_status_validation_csrf_and_auto_routing(engine, monkeypatch):
    from ibkr_engine import codex_ai, gemini_live

    app = create_app(engine)
    client = TestClient(app)
    csrf = panel_csrf_token(engine)

    # 1. /api/ai/status 暴露 auto_routing
    st_resp = client.get("/api/ai/status")
    assert st_resp.status_code == 200
    st_json = st_resp.json()
    assert st_json["auto_routing"]["supported"] is True
    assert st_json["auto_routing"]["local_allowed_tools"] == sorted(AUTO_LOCAL_ALLOWED_TOOLS)

    # 2. 未知 provider 必须返回 400（禁止静默回退 Codex）
    for bad_prov in ("gpt-4o", "claude", "local:", ""):
        r_bad = client.post(
            "/api/ai/stream",
            json={"prompt": "hi", "provider": bad_prov},
            headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
        )
        assert r_bad.status_code == 400
        assert r_bad.json()["ok"] is False

    # 3. 浏览器 Origin 缺少/错误 X-CSRF-Token 一律 403；正确 token 放行
    r_no_csrf = client.post(
        "/api/ai/stream",
        json={"prompt": "hi", "provider": "codex"},
        headers={"Origin": "http://testserver"},
    )
    assert r_no_csrf.status_code == 403

    r_prop_no_csrf = client.post(
        "/api/ai/confirm-proposal",
        json={"proposal_id": "missing"},
        headers={"Origin": "http://testserver"},
    )
    assert r_prop_no_csrf.status_code == 403

    r_cross_origin = client.post(
        "/api/ai/stream",
        json={"prompt": "hi", "provider": "codex"},
        headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf},
    )
    assert r_cross_origin.status_code == 403

    # 4. provider="auto"：先发 route 事件再发 thread/message，且按 target 隔离 auto_threads
    seen_calls: list[dict] = []
    monkeypatch.setattr(local_llm, "local_llm_status", lambda **kw: _ready_local("qwen2.5-7b"))
    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: True)
    monkeypatch.setattr(codex_ai, "codex_status", lambda: {"ok": True, "codex_found": True, "auth_present": True})

    def _fake_local_stream(prompt, **kwargs):
        seen_calls.append({"target": "local", "thread_id": kwargs.get("thread_id"), "allowed_tools": kwargs.get("allowed_tools")})
        yield local_llm._sse_json({"type": "thread", "thread_id": "lc_new_1"})
        yield local_llm._sse_json({"type": "message", "text": "本地持仓结果"})
        yield local_llm._sse_json({"type": "done"})

    def _fake_gemini_stream(prompt, **kwargs):
        seen_calls.append({"target": "gemini", "thread_id": kwargs.get("thread_id"), "model_id": kwargs.get("model_id")})
        yield gemini_live._sse_json({"type": "thread", "thread_id": "gm_new_2"})
        yield gemini_live._sse_json({"type": "message", "text": "云端分析结果"})
        yield gemini_live._sse_json({"type": "done"})

    monkeypatch.setattr(local_llm, "stream_local_llm_ask", _fake_local_stream)
    monkeypatch.setattr(gemini_live, "stream_gemini_ask", _fake_gemini_stream)

    def _parse_events(resp_text: str) -> list[dict]:
        out = []
        for blk in resp_text.split("\n\n"):
            s = blk.strip()
            if s.startswith("data:"):
                out.append(json.loads(s[5:].strip()))
        return out

    r_loc = client.post(
        "/api/ai/stream",
        json={
            "prompt": "看看持仓",
            "provider": "auto",
            "auto_threads": {"local": "lc_old", "gemini": "gm_old", "codex": "cdx_old"},
            "auto_pinned_cloud": False,
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_loc.status_code == 200
    evs_loc = _parse_events(r_loc.text)
    assert evs_loc[0]["type"] == "route"
    assert evs_loc[0]["target"] == "local"
    assert evs_loc[0]["pinned_cloud"] is False
    assert evs_loc[1]["type"] == "thread"
    assert seen_calls[-1]["thread_id"] == "lc_old"
    assert 1 <= len(seen_calls[-1]["allowed_tools"]) <= 9
    assert set(seen_calls[-1]["allowed_tools"]) <= AUTO_LOCAL_ALLOWED_TOOLS

    r_cld = client.post(
        "/api/ai/stream",
        json={
            "prompt": "帮我深度分析要不要买 NVDA",
            "provider": "auto",
            "auto_threads": {"local": "lc_old", "gemini": "gm_old", "codex": "cdx_old"},
            "auto_pinned_cloud": False,
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_cld.status_code == 200
    evs_cld = _parse_events(r_cld.text)
    assert evs_cld[0]["type"] == "route"
    assert evs_cld[0]["target"] == "gemini"
    assert evs_cld[0]["pinned_cloud"] is True
    assert evs_cld[1]["type"] == "thread"
    assert seen_calls[-1]["thread_id"] == "gm_old"

    # 5. pre-first-token 本地连接异常自动无缝回退云端（使用 gemini thread）
    seen_calls.clear()

    def _fail_before_delta(prompt, **kwargs):
        seen_calls.append({"target": "local_fail_pre", "thread_id": kwargs.get("thread_id")})
        yield local_llm._sse_json({"type": "thread", "thread_id": "lc_tmp"})
        yield local_llm._sse_json({"type": "status", "text": "连接本地..."})
        yield local_llm._sse_json({"type": "error", "error": "connect refused"})
        yield local_llm._sse_json({"type": "done"})

    monkeypatch.setattr(local_llm, "stream_local_llm_ask", _fail_before_delta)
    r_fb = client.post(
        "/api/ai/stream",
        json={
            "prompt": "看看持仓",
            "provider": "auto",
            "auto_threads": {"local": "lc_old", "gemini": "gm_old"},
            "auto_pinned_cloud": False,
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_fb.status_code == 200
    evs_fb = _parse_events(r_fb.text)
    route_evs = [e for e in evs_fb if e.get("type") == "route"]
    assert len(route_evs) == 2
    assert route_evs[0]["target"] == "local"
    assert route_evs[1]["target"] == "gemini"
    assert route_evs[1]["reason"] == "local_error_fallback_cloud"
    assert route_evs[1]["pinned_cloud"] is True
    assert any(e.get("type") == "message" and e.get("text") == "云端分析结果" for e in evs_fb)
    assert seen_calls[-1]["target"] == "gemini"
    assert seen_calls[-1]["thread_id"] == "gm_old"

    # 6. 已输出 message 或 tool_done 后发生错误绝不重放至云端
    seen_calls.clear()

    def _fail_after_delta(prompt, **kwargs):
        seen_calls.append({"target": "local_fail_post"})
        yield local_llm._sse_json({"type": "thread", "thread_id": "lc_tmp"})
        yield local_llm._sse_json({"type": "message", "text": "半截回答"})
        yield local_llm._sse_json({"type": "error", "error": "midstream crash"})
        yield local_llm._sse_json({"type": "done"})

    monkeypatch.setattr(local_llm, "stream_local_llm_ask", _fail_after_delta)
    r_no_replay = client.post(
        "/api/ai/stream",
        json={"prompt": "看看持仓", "provider": "auto", "auto_threads": {"local": "lc_old", "gemini": "gm_old"}},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    evs_no_replay = _parse_events(r_no_replay.text)
    assert [e for e in evs_no_replay if e.get("type") == "route"] == [
        {"type": "route", "provider": "local:qwen2.5-7b", "target": "local", "reason": "local_domain_tools", "pinned_cloud": False}
    ]
    assert any(e.get("type") == "error" and "midstream crash" in e.get("error", "") for e in evs_no_replay)
    assert len(seen_calls) == 1

    seen_calls.clear()

    def _fail_after_tool(prompt, **kwargs):
        seen_calls.append({"target": "local_fail_after_tool"})
        yield local_llm._sse_json({"type": "tool_done", "tool": "account_overview", "label": "账户净值与持仓"})
        yield local_llm._sse_json({"type": "error", "error": "post-tool crash"})
        yield local_llm._sse_json({"type": "done"})

    monkeypatch.setattr(local_llm, "stream_local_llm_ask", _fail_after_tool)
    r_no_replay_tool = client.post(
        "/api/ai/stream",
        json={"prompt": "看看持仓", "provider": "auto", "auto_threads": {"local": "lc_old", "gemini": "gm_old"}},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    evs_no_replay_tool = _parse_events(r_no_replay_tool.text)
    assert len([e for e in evs_no_replay_tool if e.get("type") == "route"]) == 1
    assert len(seen_calls) == 1

    # 6b. preferred_cloud="codex" 时精准传回 auto_threads["codex"]
    seen_calls.clear()

    def _fake_codex_stream(prompt, **kwargs):
        seen_calls.append({"target": "codex", "thread_id": kwargs.get("thread_id")})
        yield codex_ai._sse({"type": "thread", "thread_id": "cdx_new_1"})
        yield codex_ai._sse({"type": "message", "text": "Codex 深度投研"})
        yield codex_ai._sse({"type": "done"})

    monkeypatch.setattr(codex_ai, "stream_codex_ask", _fake_codex_stream)
    r_cdx = client.post(
        "/api/ai/stream",
        json={
            "prompt": "分析 NVDA 财报风险",
            "provider": "auto",
            "preferred_cloud": "codex",
            "auto_threads": {"local": "lc_old", "gemini": "gm_old", "codex": "cdx_old"},
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_cdx.status_code == 200
    assert seen_calls == [{"target": "codex", "thread_id": "cdx_old"}]

    # 7. 全离线返回 503
    monkeypatch.setattr(local_llm, "local_llm_status", lambda **kw: _offline_local())
    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: False)
    monkeypatch.setattr(codex_ai, "codex_status", lambda: {"ok": False, "codex_found": False, "auth_present": False})
    r_503 = client.post(
        "/api/ai/stream",
        json={"prompt": "看看持仓", "provider": "auto"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert r_503.status_code == 503
    assert r_503.json()["ok"] is False


def test_frontend_auto_router_html_and_ai_chat_vm():
    node = shutil.which("node")
    assert node
    web_dir = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
    tpl = (web_dir / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert 'data-ai-prov="auto"' in tpl
    assert "智能路由" in tpl

    ai_js = web_dir / "static" / "ai-chat.js"
    subprocess.run([node, "--check", str(ai_js)], check=True)

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function makeEl(tag, id) {
  return {
    tagName: tag || "DIV",
    id: id || "",
    className: "",
    children: [],
    style: {},
    attrs: {},
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _innerHTML: "",
    classList: {
      _set: new Set(),
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
      toggle(c, on) { if (on) this._set.add(c); else this._set.delete(c); },
      contains(c) { return this._set.has(c); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    appendChild(ch) { this.children.push(ch); return ch; },
    remove() {},
    addEventListener(n, fn) { (this._ev = this._ev || {})[n] = fn; },
    closest() { return null; },
    querySelector(sel) {
      if (sel === ".ai-status") return this._status || (this._status = makeEl("DIV"));
      if (sel === ".ai-tools") return this._tools || (this._tools = makeEl("DIV"));
      if (sel === ".ai-bub") return this._bub || (this._bub = makeEl("DIV"));
      if (sel === "[data-ai-speak]") return this._spk || (this._spk = makeEl("BUTTON"));
      if (sel === ".ai-cards") return this._cards || (this._cards = makeEl("DIV"));
      return null;
    },
    querySelectorAll() { return []; },
    get lastElementChild() { return this.children[this.children.length - 1] || null; },
    get innerHTML() { return this._innerHTML; },
    set innerHTML(v) { this._innerHTML = String(v); if (!v) this.children = []; },
  };
}

const byId = {
  "ai-drawer": makeEl("ASIDE", "ai-drawer"),
  "ai-log": makeEl("DIV", "ai-log"),
  "ai-q": makeEl("TEXTAREA", "ai-q"),
  "ai-model-main": makeEl("SPAN", "ai-model-main"),
  "ai-model-sub": makeEl("SPAN", "ai-model-sub"),
  "ai-model-menu": makeEl("DIV", "ai-model-menu"),
  "ai-send": makeEl("BUTTON", "ai-send"),
};
const autoOpt = makeEl("BUTTON");
autoOpt.setAttribute("data-ai-prov", "auto");
byId["ai-model-menu"].querySelectorAll = () => [autoOpt];

const fetchCalls = [];
let nextSseQueue = [];

function sseBody(events) {
  const txt = events.map(e => "data: " + JSON.stringify(e) + "\n\n").join("");
  let sent = false;
  return {
    getReader() {
      return {
        read() {
          if (sent) return Promise.resolve({ done: true });
          sent = true;
          return Promise.resolve({ done: false, value: new TextEncoder().encode(txt) });
        }
      };
    }
  };
}

const ls = { "desk.aiProvider": "auto" };
const window = {
  location: { hash: "#positions", host: "127.0.0.1:8787", protocol: "http:" },
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
  document: {
    readyState: "complete",
    getElementById(id) { return byId[id] || null; },
    querySelector(sel) {
      if (sel === 'meta[name="ibkr-csrf"]') return { getAttribute() { return "csrf_tok_123"; } };
      return null;
    },
    createElement(tag) { return makeEl(tag); },
    addEventListener() {},
  },
  AbortController: function() { this.signal = {}; this.abort = () => {}; },
  TextDecoder: TextDecoder,
  Event: function(n) { this.type = n; },
  dispatchEvent() {},
  addEventListener() {},
  fetch(url, opts) {
    fetchCalls.push({ url, headers: opts.headers, body: JSON.parse(opts.body) });
    const next = nextSseQueue.shift();
    if (typeof next === "function") return next(opts);
    return Promise.resolve({ ok: true, status: 200, body: sseBody(next || []) });
  },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);

async function run() {
  // 1) UI 显示智能路由（无中英叠词 Auto 后缀）
  assert.strictEqual(byId["ai-model-main"].textContent, "智能路由");
  assert.strictEqual(byId["ai-model-sub"].textContent, "");

  // 2) 第一轮本地只读路由 + thread 记录 + route pill 保留在消息上方
  nextSseQueue.push([
    { type: "route", provider: "local:qwen", target: "local", reason: "local_fast_read_nav", pinned_cloud: false },
    { type: "thread", thread_id: "lc_t1" },
    { type: "message", text: "持仓净值 100k" },
    { type: "done" },
  ]);
  window.DeskAI.sendPrompt("看看持仓", false);
  await new Promise(r => setTimeout(r, 20));

  assert.strictEqual(fetchCalls[0].headers["X-CSRF-Token"], "csrf_tok_123");
  assert.strictEqual(fetchCalls[0].body.provider, "auto");
  assert.strictEqual(fetchCalls[0].body.auto_pinned_cloud, false);
  const bot1 = byId["ai-log"].children[1];
  assert(bot1._bub.innerHTML.includes("ai-route-pill"));
  assert(bot1._bub.innerHTML.includes("本地模型"));
  assert(bot1._bub.innerHTML.includes("持仓净值 100k"));

  // 3) 第二轮云端路由：传回 auto_threads.local=lc_t1，且接收云端 thread 到 auto_threads.gemini，并置 autoPinnedCloud=true
  nextSseQueue.push([
    { type: "route", provider: "gemini-3-flash-preview", target: "gemini", reason: "cloud_only_trigger", pinned_cloud: true },
    { type: "thread", thread_id: "gm_t2" },
    { type: "message", text: "已生成下单预览" },
    { type: "done" },
  ]);
  window.DeskAI.sendPrompt("买 10 股 NVDA", false);
  await new Promise(r => setTimeout(r, 20));

  assert.strictEqual(fetchCalls[1].body.auto_threads.local, "lc_t1");
  assert.strictEqual(fetchCalls[1].body.auto_threads.gemini, "");

  // 4) 第三轮跟进短句确认自动带上 auto_pinned_cloud=true 与双边各自 thread
  nextSseQueue.push([
    { type: "route", provider: "gemini-3-flash-preview", target: "gemini", reason: "pinned_cloud_thread", pinned_cloud: true },
    { type: "done" },
  ]);
  window.DeskAI.sendPrompt("好的", false);
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(fetchCalls[2].body.auto_pinned_cloud, true);
  assert.strictEqual(fetchCalls[2].body.auto_threads.local, "lc_t1");
  assert.strictEqual(fetchCalls[2].body.auto_threads.gemini, "gm_t2");

  // 5) 开启新对话彻底清零 auto_threads 与 auto_pinned_cloud，且旧请求迟到回调不污染新会话
  let resolveStale;
  nextSseQueue.push(() => new Promise(res => { resolveStale = res; }));
  window.DeskAI.sendPrompt("买 5 股 AAPL", false);
  window.DeskAI.resetChat();
  resolveStale({
    ok: true,
    status: 200,
    body: sseBody([
      { type: "route", provider: "gemini-3-flash-preview", target: "gemini", reason: "cloud_only_trigger", pinned_cloud: true },
      { type: "thread", thread_id: "gm_stale_leak" },
      { type: "done" },
    ]),
  });
  await new Promise(r => setTimeout(r, 20));
  nextSseQueue.push([{ type: "done" }]);
  window.DeskAI.sendPrompt("看看持仓", false);
  await new Promise(r => setTimeout(r, 20));
  assert.strictEqual(fetchCalls[4].body.auto_pinned_cloud, false);
  assert.deepStrictEqual(fetchCalls[4].body.auto_threads, { local: "", gemini: "", codex: "" });

  console.log("ok");
}

run().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", script, str(ai_js)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_find_llama_server_falls_back_to_homebrew_paths(monkeypatch):
    monkeypatch.setattr(local_llm.shutil, "which", lambda _cmd: None)
    monkeypatch.setattr(
        local_llm,
        "_LLAMA_SERVER_FALLBACK_PATHS",
        ("/nonexistent/llama-server", "/opt/homebrew/bin/llama-server"),
    )
    monkeypatch.setattr(local_llm.os.path, "isfile", lambda p: p == "/opt/homebrew/bin/llama-server")
    monkeypatch.setattr(local_llm.os, "access", lambda p, mode: p == "/opt/homebrew/bin/llama-server")

    assert local_llm._find_llama_server() == "/opt/homebrew/bin/llama-server"
    st = local_llm.local_llm_status(probe_timeout=0.05)
    assert st["llama_server_found"] is True
