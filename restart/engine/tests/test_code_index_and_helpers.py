"""代码定位引擎 scripts/code_index.py、Web 公共辅助 http_helpers.py 与 DeskCore 扩展专项单测。"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.http_helpers import (
    csv_attachment_response,
    guard_panel_write,
    read_json_dict,
    require_json_dict,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CODE_INDEX = REPO_ROOT / "scripts" / "code_index.py"
STATIC_DIR = REPO_ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static"


def _run_index(*args: str, root: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CODE_INDEX), "--root", str(root), *args],
        capture_output=True,
        text=True,
    )


def test_code_index_locate_outline_impact_and_sync_speed():
    t0 = time.perf_counter()
    p_sync = _run_index("sync", "--check")
    elapsed = time.perf_counter() - t0
    assert p_sync.returncode == 0, p_sync.stderr or p_sync.stdout
    assert elapsed < 2.0, f"code_index sync --check took too long: {elapsed:.2f}s"

    # 1) locate: 路由、SQLite 表、Python 类、前端导出
    p_route = _run_index("locate", "/api/options/range-pricer")
    assert p_route.returncode == 0
    assert "routes_options.py:" in p_route.stdout
    assert "/Users/" not in p_route.stdout

    p_tbl = _run_index("locate", "order_change_log")
    assert p_tbl.returncode == 0
    assert "[TABLE]" in p_tbl.stdout and "db.py:" in p_tbl.stdout

    p_cls = _run_index("locate", "OrderPreviewStore")
    assert p_cls.returncode == 0
    assert "order_preview.py:" in p_cls.stdout

    p_js = _run_index("locate", "DeskTable")
    assert p_js.returncode == 0
    assert "desk-table.js" in p_js.stdout

    # 2) outline: Python 与 JS 精确行号骨架
    p_py_out = _run_index("outline", "restart/engine/src/ibkr_engine/web/http_helpers.py")
    assert p_py_out.returncode == 0
    assert "guard_panel_write" in p_py_out.stdout and "(L" in p_py_out.stdout

    p_js_out = _run_index("outline", "restart/engine/src/ibkr_engine/web/static/desk-core.js")
    assert p_js_out.returncode == 0
    assert "window.DeskCore" in p_js_out.stdout
    assert "loadJson" in p_js_out.stdout and "readScriptJson" in p_js_out.stdout

    # 3) impact: 反向单测映射与动态路由前缀匹配
    p_imp = _run_index("impact", "restart/engine/src/ibkr_engine/web/http_helpers.py")
    assert p_imp.returncode == 0
    assert "routes_orders.py" in p_imp.stdout
    assert "test_code_index_and_helpers.py" in p_imp.stdout

    # 4) Codex 审计回归：from ibkr_engine import submod 展开、api_route、动态路由前端、JS 嵌套函数大纲、越界路径拦截、ADR 状态
    p_imp_opt = _run_index("impact", "restart/engine/src/ibkr_engine/engine_options_range.py")
    assert p_imp_opt.returncode == 0
    assert "engine_ticket_facade.py" in p_imp_opt.stdout

    p_imp_desk = _run_index("impact", "restart/engine/src/ibkr_engine/web/routes_desk.py")
    assert p_imp_desk.returncode == 0
    assert "list-table.js" in p_imp_desk.stdout

    p_asst = _run_index("locate", "/assistant/v1/command")
    assert p_asst.returncode == 0
    assert "routes_assistant.py:" in p_asst.stdout

    p_ot_out = _run_index("outline", "restart/engine/src/ibkr_engine/web/static/order-ticket.js")
    assert p_ot_out.returncode == 0
    m_mount = re.search(r"`mount\([^)]*\)` \(L(\d+)-(\d+)\)", p_ot_out.stdout)
    assert m_mount is not None and int(m_mount.group(2)) > 900, p_ot_out.stdout

    p_outside = _run_index("outline", "../outside.py")
    assert p_outside.returncode == 1

    code_map_text = (REPO_ROOT / ".agents" / "CODE_MAP.md").read_text(encoding="utf-8")
    assert "0003-ai-copilot-multi-engine-and-auto-routing.md` [Superseded by ADR-0004]" in code_map_text
    assert "0010-us-equity-23x5-and-api-contract-watchdog.md` [Accepted]" in code_map_text


def test_code_index_sync_check_detects_drift(tmp_path: Path):
    src = tmp_path / "restart" / "engine" / "src" / "ibkr_engine"
    src.mkdir(parents=True)
    (src / "sample.py").write_text('"""样例模块。"""\ndef ping():\n    return 1\n', encoding="utf-8")
    cmap = tmp_path / ".agents" / "CODE_MAP.md"
    cmap.parent.mkdir(parents=True)
    cmap.write_text("# Map\n\n<!-- AUTO-GENERATED:START -->\n<!-- AUTO-GENERATED:END -->\n", encoding="utf-8")

    p_fail = _run_index("sync", "--check", root=tmp_path)
    assert p_fail.returncode == 1
    assert "sync --write" in p_fail.stderr

    p_write = _run_index("sync", "--write", root=tmp_path)
    assert p_write.returncode == 0
    assert "sample.py" in cmap.read_text(encoding="utf-8")

    p_ok = _run_index("sync", "--check", root=tmp_path)
    assert p_ok.returncode == 0


def test_http_helpers_json_csrf_and_csv(engine):
    app = FastAPI()
    expected_csrf = panel_csrf_token(engine)

    @app.post("/t/soft")
    async def _soft(request: Request):
        return {"body": await read_json_dict(request)}

    @app.post("/t/req")
    async def _req(request: Request):
        body, err = await require_json_dict(request, err_key="message", err_msg="坏 JSON")
        if err is not None:
            return err
        return {"ok": True, "body": body}

    @app.post("/t/strict")
    async def _strict(request: Request):
        err = guard_panel_write(request, engine, require_json=True, csrf_err_key="error")
        if err is not None:
            return err
        return {"ok": True}

    @app.post("/t/beacon")
    async def _beacon(request: Request):
        body = await read_json_dict(request)
        err = guard_panel_write(
            request,
            engine,
            require_json=False,
            body_token=str(body.get("csrf_token") or ""),
            allow_body_token=True,
        )
        if err is not None:
            return err
        return {"ok": True}

    @app.post("/t/no-body-allow")
    async def _no_body_allow(request: Request):
        body = await read_json_dict(request)
        err = guard_panel_write(
            request,
            engine,
            require_json=False,
            body_token=str(body.get("csrf_token") or ""),
        )
        if err is not None:
            return err
        return {"ok": True}

    @app.post("/t/form")
    async def _form(request: Request):
        form = await request.form()
        err = guard_panel_write(
            request,
            engine,
            require_json=False,
            form_token=str(form.get("csrf_token") or ""),
            allow_form_token=True,
        )
        if err is not None:
            return err
        return {"ok": True}

    @app.get("/t/csv")
    def _csv():
        return csv_attachment_response("a,b\n1,2\n", "demo.csv")

    client = TestClient(app)

    # read_json_dict 容错空体、非 dict、损坏 JSON、非 UTF-8 字节，但绝不吞掉 ClientDisconnect
    assert client.post("/t/soft", content=b"").json() == {"body": {}}
    assert client.post("/t/soft", content=b"{bad").json() == {"body": {}}
    assert client.post("/t/soft", content=json.dumps({"owner": "tab-B"}).encode("utf-16")).json() == {"body": {}}
    assert client.post("/t/soft", json=[1, 2]).json() == {"body": {}}
    assert client.post("/t/soft", json={"x": 1}).json() == {"body": {"x": 1}}

    async def _disconnected():
        return {"type": "http.disconnect"}

    with pytest.raises(ClientDisconnect):
        asyncio.run(read_json_dict(Request({"type": "http"}, _disconnected)))

    # require_json_dict 严格返回 400 + 自定义 err_key
    r_bad = client.post("/t/req", content=b"{bad", headers={"Content-Type": "application/json"})
    assert r_bad.status_code == 400 and r_bad.json() == {"ok": False, "message": "坏 JSON"}
    r_list = client.post("/t/req", json=[1, 2])
    assert r_list.status_code == 400
    assert client.post("/t/req", json={"a": 2}).json() == {"ok": True, "body": {"a": 2}}

    # guard_panel_write(strict_csrf=True) 拦截非 JSON(415)、缺 CSRF(403)、跨站 Origin(403)，合法 token 放行(200)
    assert client.post("/t/strict", content="x", headers={"Content-Type": "text/plain"}).status_code == 415
    r_no_csrf = client.post("/t/strict", json={"a": 1})
    assert r_no_csrf.status_code == 403 and "error" in r_no_csrf.json()
    r_cross = client.post(
        "/t/strict",
        json={"a": 1},
        headers={"Origin": "http://evil.example", "X-CSRF-Token": expected_csrf},
    )
    assert r_cross.status_code == 403
    r_ok = client.post(
        "/t/strict",
        json={"a": 1},
        headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": expected_csrf},
    )
    assert r_ok.status_code == 200 and r_ok.json() == {"ok": True}

    # 未显式开启 allow_body_token 时，仅传 body_token 仍必须 403
    assert client.post("/t/no-body-allow", json={"csrf_token": expected_csrf}).status_code == 403
    # 开启 allow_body_token 后：无 Origin 且无令牌仍 403，合法 body_token 放行 200
    assert client.post("/t/beacon", json={}).status_code == 403
    assert client.post("/t/beacon", json={"csrf_token": expected_csrf}).status_code == 200
    # 非 ASCII 令牌（body / form / 多来源冲突）必须稳定返回 403 而绝不抛 TypeError 500
    assert client.post("/t/beacon", json={"csrf_token": "中文令牌"}).status_code == 403
    assert client.post("/t/beacon", json={"csrf_token": "中文令牌"}, headers={"X-CSRF-Token": expected_csrf}).status_code == 403
    assert client.post("/t/form", data={"csrf_token": "中文令牌"}).status_code == 403
    assert client.post("/t/form", data={"csrf_token": "中文令牌"}, headers={"X-CSRF-Token": expected_csrf}).status_code == 403
    assert client.post("/t/form", data={"csrf_token": expected_csrf}).status_code == 200

    # csv_attachment_response
    r_csv = client.get("/t/csv")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert 'filename="demo.csv"' in r_csv.headers["content-disposition"]
    assert r_csv.text == "a,b\n1,2\n"


def test_desk_core_storage_and_script_json_in_node():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const store = {};
let failQuota = false;
const dom = {
  "boot-ok": { textContent: '{"rows":[1,2]}' },
  "boot-bad": { textContent: '{broken' },
};
const window = {
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem(k, v) { if (failQuota) throw new Error("QuotaExceededError"); store[k] = String(v); },
  },
  document: {
    readyState: "complete",
    getElementById(id) { return dom[id] || null; },
    querySelector() { return null; },
    addEventListener() {},
  },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const DC = window.DeskCore;
if (!DC.saveJson("k1", { a: 3 })) throw new Error("saveJson failed");
if (DC.loadJson("k1", null).a !== 3) throw new Error("loadJson failed");
failQuota = true;
if (!DC.saveJson("k1", { a: 9 })) throw new Error("saveJson quota fallback failed");
if (DC.loadJson("k1", null).a !== 9) throw new Error("loadJson returned stale localStorage after quota failure");
failQuota = false;
if (DC.loadJson("missing", "fb") !== "fb") throw new Error("loadJson fallback failed");
if (DC.readScriptJson("boot-ok", {}).rows.length !== 2) throw new Error("readScriptJson ok failed");
if (DC.readScriptJson("boot-bad", "fb") !== "fb") throw new Error("readScriptJson bad failed");
if (DC.readScriptJson("boot-none", "fb") !== "fb") throw new Error("readScriptJson none failed");
console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC_DIR / "desk-core.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
