"""状态页 AI 工具/Auto 路由审计摘要、api_health 瞬态消警与 ws_panel 停机清理回归测试。"""

from __future__ import annotations

import asyncio
import gc
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ibkr_engine import codex_ai, gemini_live, local_llm
from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app
from ibkr_engine.web.ws_panel import PanelWsDeps, PanelWsHub

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"


def test_api_health_transient_stall_auto_resolves_and_unknown_stays_degraded(tmp_path):
    now_utc = datetime.now(timezone.utc)
    old_iso = (now_utc - timedelta(hours=2)).isoformat()
    recent_iso = (now_utc - timedelta(minutes=2)).isoformat()

    # 1) 磁盘残留 >30 分钟前的 STREAM_SILENT_STALL：不再把 status 卡在 watch
    anom_path = tmp_path / "api_anomalies.json"
    anom_path.write_text(
        json.dumps(
            {
                "updated_at": old_iso,
                "anomalies": [
                    {
                        "key": "ibkr_stream:STREAM_SILENT_STALL:global",
                        "source": "ibkr_stream",
                        "category": "external_contract",
                        "severity": "alarm",
                        "code": "STREAM_SILENT_STALL",
                        "count": 1,
                        "first_at": old_iso,
                        "last_at": old_iso,
                        "sample_message": "活跃交易时段连续超过 300 秒无任何 Tick 更新",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    tracker_old = ApiHealthTracker(tmp_path)
    assert tracker_old.summary()["status"] == "ok"
    assert tracker_old.summary()["active_alarm_count"] == 0

    # 2) 新近触发 STREAM_SILENT_STALL -> status == watch；收到活跃 Tick / 重连 / 一键自愈后自动恢复 ok 且保留记录
    tracker = ApiHealthTracker(tmp_path / "live")
    tracker.record_external_anomaly(
        "ibkr_stream",
        "STREAM_SILENT_STALL",
        "活跃交易时段已订阅 8 路行情流但连续超过 300 秒无任何 Tick 更新",
        severity="alarm",
    )
    assert tracker.summary()["status"] == "watch"
    assert tracker.summary()["active_alarm_count"] == 1

    tracker.note_stream_activity(is_live=True, now_mono=200.0)
    assert tracker.summary()["status"] == "ok"
    assert tracker.summary()["active_alarm_count"] == 0
    stall_rec = next(r for r in tracker.snapshot()["anomalies"] if r["code"] == "STREAM_SILENT_STALL")
    assert stall_rec.get("resolved_at")
    assert "恢复" in stall_rec.get("resolution_zh", "")

    # 3) 再次复发清除 resolved_at 并回到 watch；随后 note_connected 或 record_heal 同样消警
    tracker.record_external_anomaly(
        "ibkr_stream",
        "STREAM_SILENT_STALL",
        "再次检测到 300 秒无 Tick",
        severity="alarm",
    )
    assert tracker.summary()["status"] == "watch"
    tracker.note_connected(now_mono=300.0)
    assert tracker.summary()["status"] == "ok"

    tracker.record_external_anomaly(
        "ibkr_stream",
        "STREAM_SILENT_STALL",
        "第三次检测到 300 秒无 Tick",
        severity="alarm",
    )
    assert tracker.summary()["status"] == "watch"
    tracker.record_heal(["触发强制对账"], actor="panel")
    assert tracker.summary()["status"] == "ok"

    # 4) 未知错误码 unknown_new_code 即使超过 2 小时依然保持 degraded
    anom_unk = tmp_path / "unk" / "api_anomalies.json"
    anom_unk.parent.mkdir(parents=True, exist_ok=True)
    anom_unk.write_text(
        json.dumps(
            {
                "updated_at": recent_iso,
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
                        "sample_message": "Unknown upstream code",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    tracker_unk = ApiHealthTracker(anom_unk.parent)
    assert tracker_unk.summary()["status"] == "degraded"
    assert tracker_unk.summary()["unknown_code_count"] == 1


def test_ws_panel_stop_and_stopping_unregister_leave_no_unawaited_coroutine():
    class _DummyCfg:
        panel_auth = "none"

    deps = PanelWsDeps(
        cfg=_DummyCfg(),
        snapshot=lambda: {"positions": []},
        desk_quotes=lambda syms=None: {},
        set_desk_market_data=lambda **kw: {},
        set_watchlist_page_active=lambda *a, **kw: {},
        detail_want=lambda *a, **kw: None,
        detail_release=lambda sym: None,
        build_stock_push=lambda *a, **kw: None,
        is_http_detail_watching=lambda sym: False,
        normalize_symbol=lambda s: str(s or "").upper(),
    )
    hub = PanelWsHub(deps, disconnect_debounce_sec=3.0)
    runtime_errors: list[BaseException] = []

    async def _run():
        loop = asyncio.get_running_loop()
        orig_handler = loop.get_exception_handler()

        def _cap_handler(lp, ctx):
            exc = ctx.get("exception")
            if exc is not None:
                runtime_errors.append(exc)
            if orig_handler:
                orig_handler(lp, ctx)

        loop.set_exception_handler(_cap_handler)
        hub.ensure_started()
        c1 = hub.register_connection(None, tab_id="tab_shutdown_1")
        await hub.unregister_connection(c1)
        assert "tab_shutdown_1" in hub._pending_cleanup
        await hub.stop()
        assert not hub._pending_cleanup

        # stop 之后再注销连接不再派发新的延迟协程
        c2 = hub.register_connection(None, tab_id="tab_shutdown_2")
        await hub.unregister_connection(c2)
        assert not hub._pending_cleanup

    asyncio.run(_run())
    gc.collect()
    assert runtime_errors == []


def test_auto_route_audit_persisted_and_summarized_on_audit_endpoint(engine, monkeypatch):
    from ibkr_engine.web import routes_ai

    engine.start()
    app = create_app(engine)
    client = TestClient(app)

    monkeypatch.setattr(
        local_llm,
        "local_llm_status",
        lambda *a, **kw: {"ok": True, "ready": True, "models": ["qwen2.5-14b-instruct"]},
    )
    monkeypatch.setattr(gemini_live, "gemini_live_configured", lambda: True)
    monkeypatch.setattr(codex_ai, "codex_status", lambda: {"codex_found": False, "auth_present": False})

    # 1) 本地成功 + 2) 本地报错回退云端 + 3) Tier-0 快车道命中
    def _fake_local_stream(prompt, **kw):
        if "报错" in prompt:
            yield 'data: {"type":"error","error":"local model busy"}\n\n'
            return
        yield 'data: {"type":"delta","text":"已打开持仓"}\n\n'
        yield 'data: {"type":"done"}\n\n'

    monkeypatch.setattr(local_llm, "stream_local_llm_ask", _fake_local_stream)
    monkeypatch.setattr(
        gemini_live,
        "stream_gemini_ask",
        lambda prompt, **kw: iter(['data: {"type":"delta","text":"云端回退完成"}\n\n', 'data: {"type":"done"}\n\n']),
    )

    hdrs = {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "X-CSRF-Token": panel_csrf_token(engine),
    }
    r1 = client.post("/api/ai/stream", json={"prompt": "看看持仓", "provider": "auto"}, headers=hdrs)
    assert r1.status_code == 200
    r2 = client.post("/api/ai/stream", json={"prompt": "看看挂单报错测试", "provider": "auto"}, headers=hdrs)
    assert r2.status_code == 200 and "云端回退完成" in r2.text
    r3 = client.post("/api/ai/stream", json={"prompt": "打开持仓", "provider": "auto"}, headers=hdrs)
    assert r3.status_code == 200

    # 普通工具调用（含一条失败与账户脱敏校验）
    fake_acct = "DU" + "00000000"
    rid, tok = app.state.ai_broker.start_run(session_id="audit_s1", provider="gemini-4-hydrogen")
    engine.store.record_ai_tool_audit(
        run_id=rid,
        session_id="audit_s1",
        provider="gemini-4-hydrogen",
        tool_name="account_overview",
        ok=True,
        args_summary={"account": fake_acct},
        result_summary={"ok": True},
    )
    engine.store.record_ai_tool_audit(
        run_id=rid,
        session_id="audit_s1",
        provider="models/gemini-4-live",
        tool_name="prepare_order_preview",
        ok=False,
        args_summary={"symbol": "NVDA"},
        result_summary={"error": "行情缺失"},
    )
    engine.store.append_ai_message(
        "audit_s1",
        "user",
        "看看账户",
        provider="gemini-4-hydrogen",
    )
    engine.store.append_ai_message(
        "audit_s1",
        "assistant",
        "已查询账户",
        provider="gemini-4-hydrogen",
    )

    resp = client.get("/api/ai/audit?limit=50")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert isinstance(body["items"], list) and len(body["items"]) >= 5

    summary = body["summary"]
    tools = summary["tools"]
    routing = summary["routing"]
    assert tools["total"] == 3  # Tier-0 ui_navigate + account_overview + prepare_order_preview
    assert tools["ok"] == 2
    assert tools["fail"] == 1
    assert tools["ok_rate_pct"] == 66.7
    assert routing["auto_total"] == 4  # local + (local + fallback cloud) + tier0
    assert routing["local_count"] == 2
    assert routing["cloud_count"] == 1
    assert routing["tier0_count"] == 1
    assert routing["fallback_count"] == 1
    assert routing["turns_by_lane"]["total"] >= 1
    assert routing["turns_by_lane"]["cloud"] >= 1
    assert fake_acct not in json.dumps(body, ensure_ascii=False)
    assert any(rt["fallback"] and rt["reason"] == "local_error_fallback_cloud" for rt in summary["recent_routes"])


def test_status_audit_and_panel_render_in_node_vm():
    node = shutil.which("node")
    assert node

    script = r"""
const fs = require("fs");
const vm = require("vm");

function mkEl(id) {
  return {
    id,
    textContent: "",
    innerHTML: "",
    disabled: false,
    hidden: false,
    className: "",
    dataset: {},
    classList: {
      _set: new Set(id === "page-status" ? ["page", "page-status", "is-active"] : []),
      contains(c) { return this._set.has(c); },
      toggle(c, on) { if (on) this._set.add(c); else this._set.delete(c); },
      add(c) { this._set.add(c); },
      remove(c) { this._set.delete(c); },
    },
    attributes: {},
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] || ""; },
    addEventListener() {},
    querySelectorAll() { return []; },
  };
}

const ids = [
  "page-status", "api-health-box", "api-health-badge", "api-health-meta",
  "api-health-msg", "api-health-list", "api-health-heal-btn",
  "ai-audit-box", "ai-audit-badge", "ai-audit-meta", "ai-audit-lanes",
  "ai-audit-list", "ai-audit-refresh-btn"
];
const els = {};
ids.forEach((id) => { els[id] = mkEl(id); });
const tabTools = mkEl("tab-tools");
tabTools.setAttribute("data-audit-tab", "tools");
const tabRoutes = mkEl("tab-routes");
tabRoutes.setAttribute("data-audit-tab", "routes");
els["ai-audit-box"].querySelectorAll = () => [tabTools, tabRoutes];

const fetches = [];
const window = {
  location: { hash: "#status" },
  document: {
    readyState: "complete",
    body: { getAttribute() { return "status"; } },
    documentElement: { getAttribute() { return "status"; } },
    getElementById(id) { return els[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  fetch(url) {
    fetches.push(url);
    return Promise.resolve({
      ok: true,
      json() {
        if (url.includes("/api/diagnostics/api-health")) {
          return Promise.resolve({
            ok: true,
            drifts: [],
            anomalies: [
              { code: "STREAM_SILENT_STALL", count: 1, severity: "alarm", sample_message: "断流测试", resolved_at: "2026-12-07T14:00:00Z", resolution_zh: "行情流已恢复" }
            ]
          });
        }
        return Promise.resolve({ ok: true, items: [], summary: { tools: {}, routing: {} } });
      }
    });
  },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), window);

window.StatusAudit.render({
  ok: true,
  items: [],
  summary: {
    tools: {
      total: 2, total_all: 2, ok: 1, fail: 1, ok_rate_pct: 50,
      top_tools: [{ tool_name: "account_overview", count: 2, fail: 0 }]
    },
    routing: {
      auto_total: 3, auto_total_all: 3, local_count: 1, cloud_count: 1, tier0_count: 1, fallback_count: 1,
      turns_by_lane: { total: 4, tier0: 1, local: 1, cloud: 2, live: 0, codex: 0 }
    },
    recent_tools: [
      { id: 1, lane: "cloud", tool_name: "stock_decision_board", ok: true, args_summary: "{\"symbol\":\"'NVDA'\"}", created_at: "2026-12-07T14:10:00Z" }
    ],
    recent_routes: [
      { id: 2, lane: "cloud", target: "gemini", reason_zh: "本地报错回退云端", fallback: true, pinned_cloud: true, provider: "gemini-4-hydrogen", created_at: "2026-12-07T14:11:00Z" }
    ]
  }
});

if (!els["ai-audit-badge"].textContent.includes("有失败")) throw new Error("badge mismatch");
if (!els["ai-audit-meta"].textContent.includes("Auto 路由：3")) throw new Error("meta mismatch");
if (!els["ai-audit-list"].innerHTML.includes("&#39;NVDA&#39;")) throw new Error("esc single quote failed");

window.PanelRender.refreshStatusDiagnostics(true);
Promise.resolve().then(() => Promise.resolve()).then(() => {
  if (!fetches.some((u) => u.includes("/api/diagnostics/api-health"))) {
    throw new Error("refreshStatusDiagnostics did not fetch api-health");
  }
  if (!els["api-health-list"].innerHTML.includes("已恢复")) {
    throw new Error("resolved badge missing");
  }
  console.log("ok");
});
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC / "desk-core.js"),
            str(STATIC / "panel-render.js"),
            str(STATIC / "status-audit.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
