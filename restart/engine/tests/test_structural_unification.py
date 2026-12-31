"""全软件结构化统一回归测试（DeskCore / DeskTable 六表 / atomic_json / CSV 安全 / 架构守门）。"""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.atomic_json import atomic_update_json, atomic_write_json, read_json_safe, safe_csv_cell
from ibkr_engine.fills import CachedFillsList
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.pnl_reports import _format_fills_csv, build_pnl_report
from ibkr_engine.table_config import DESK_TABLE_PAGES
from ibkr_engine.web.app import create_app
from ibkr_engine.web.push import SnapshotHub, parse_sse_block, sse_event_iter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"
WEB = SRC / "web"


def test_atomic_json_concurrent_updates_and_corruption_fallback(tmp_path: Path):
    target = tmp_path / "state.json"
    errors: list[Exception] = []

    def worker(idx: int) -> None:
        try:
            for step in range(15):
                def _upd(cur):
                    bag = dict(cur) if isinstance(cur, dict) else {}
                    bag[f"w{idx}_{step}"] = True
                    bag["count"] = int(bag.get("count", 0)) + 1
                    return bag

                atomic_update_json(target, _upd, default={})
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    data = read_json_safe(target, {})
    assert data["count"] == 90
    assert not list(tmp_path.glob("*.tmp"))

    # 损坏 JSON 安全回退
    target.write_text("{broken-json", encoding="utf-8")
    assert read_json_safe(target, {"fallback": 1}) == {"fallback": 1}

    # 原子覆写恢复
    atomic_write_json(target, {"ok": True}, fsync=True)
    assert read_json_safe(target, {}) == {"ok": True}


def test_backend_csv_formula_injection_protection():
    assert safe_csv_cell("=SUM(A1)") == "'=SUM(A1)"
    assert safe_csv_cell("@cmd") == "'@cmd"
    assert safe_csv_cell("+cmd|'/C calc'!A0") == "'+cmd|'/C calc'!A0"
    assert safe_csv_cell(" =CMD()") == "' =CMD()"
    assert safe_csv_cell("  +HYPERLINK(\"x\")") == "'  +HYPERLINK(\"x\")"
    assert safe_csv_cell("-123.45") == "-123.45"
    assert safe_csv_cell(" -123.45") == " -123.45"
    assert safe_csv_cell("+12.50%") == "+12.50%"

    csv_text = _format_fills_csv(
        [
            {
                "fills": [
                    {
                        "utc_date": "2026-12-01",
                        "utc_time": "15:00:00",
                        "symbol": "IBKR",
                        "contract_desc": "IBKR STK",
                        "sec_type": "STK",
                        "side": "BUY",
                        "side_zh": "买入",
                        "qty": 10,
                        "price": 75.0,
                        "multiplier": 1,
                        "currency": "USD",
                        "realized_pnl": 0.0,
                        "commission": 1.0,
                        "order_id_label": "101",
                        "exec_id": "E1",
                        "pairing": {"role": "open", "review_reason": "=HYPERLINK(\"http://evil\")"},
                        "reports": [{"name": "=CMD|'/C calc'!A0"}],
                    }
                ]
            }
        ]
    )
    assert "'=CMD|'/C calc'!A0" in csv_text
    assert "'=HYPERLINK(" in csv_text


def test_all_six_desk_table_pages_api_supported(engine):
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    expected_pages = {
        "positions",
        "picks",
        "orders",
        "screener",
        "ledger_attr",
        "ledger_pnl",
        "ledger_daily",
        "ledger_pos",
        "ledger_symbol",
        "ledger_fills",
        "bk_journal",
        "auto_trade",
        "order_archive",
        "order_fills",
        "news",
    }
    assert set(DESK_TABLE_PAGES) == expected_pages
    r0 = client.get("/api/desk-tables")
    assert r0.status_code == 200
    assert set(r0.json()["tables"].keys()) == set(DESK_TABLE_PAGES)

    for pid in ("orders", "screener", "ledger_attr", "ledger_pnl", "ledger_daily", "ledger_pos", "ledger_symbol", "ledger_fills", "bk_journal", "auto_trade", "order_archive", "order_fills", "news"):
        r_put = client.put(f"/api/desk-tables/{pid}", json={"preset": "compact", "hidden": ["comm"]})
        assert r_put.status_code == 200
        assert r_put.json()["config"]["preset"] == "compact"
        r_rst = client.post(f"/api/desk-tables/{pid}/reset")
        assert r_rst.status_code == 200
        assert r_rst.json()["config"]["preset"] == "standard"


def test_desk_core_and_unified_tables_in_node():
    node = shutil.which("node")
    assert node
    js_files = sorted((WEB / "static").glob("*.js"))
    assert len(js_files) >= 36
    for js_path in js_files:
        subprocess.run([node, "--check", str(js_path)], check=True)

    script = r"""
const fs = require("fs");
const vm = require("vm");
const docListeners = {};
const ls = {};
const closed = [];
let hash = "#positions";

const window = {
  location: { get hash() { return hash; }, set hash(v) { hash = v.startsWith("#") ? v : "#" + v; } },
  document: {
    readyState: "complete",
    body: { appendChild() {} },
    getElementById() { return null; },
    querySelector() { return null; },
    addEventListener(name, fn) { (docListeners[name] = docListeners[name] || []).push(fn); },
  },
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, tables: {} }); } }); },
  setTimeout() { return 1; },
  clearTimeout() {},
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
};
window.window = window;
window.location = window.location;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), window);

const DC = window.DeskCore;
const DT = window.DeskTable;
if (!DC || !DT) throw new Error("missing DeskCore or DeskTable");

// 1) 5-char HTML escape including single quote
const escaped = DC.esc(`<a title="x" data-k='y'>&`);
if (escaped !== "&lt;a title=&quot;x&quot; data-k=&#39;y&#39;&gt;&amp;") throw new Error("bad esc: " + escaped);

// 2) Financial formatting & symbol cleaning
if (DC.cleanSymbol(" brk b ") !== "BRK.B") throw new Error("cleanSymbol failed");
if (DC.fmtQty(3.9862) !== "3.9862" || DC.fmtQty(10.0) !== "10") throw new Error("fmtQty failed");
if (DC.fmtMoney(-1234.5, true, true) !== "-$1,234.50") throw new Error("fmtMoney failed");
if (DC.fmtPct(0.1234, true, true) !== "+12.34%") throw new Error("fmtPct failed");
if (DC.fmtFixed(1234.5, 2) !== "1234.50" || DC.fmtVol(150000000, "股") !== "1.50 亿股") throw new Error("fmtFixed/fmtVol failed");

// 3) LIFO Esc stack closes topmost overlay only & ignores IME composing
DC.pushEsc("bottom", () => closed.push("bottom"));
DC.pushEsc("top", () => closed.push("top"));
const escFn = docListeners.keydown[0];
escFn({ key: "Escape", isComposing: true, preventDefault() {}, stopImmediatePropagation() {} });
if (closed.length !== 0) throw new Error("IME composing Escape should not close overlay");
escFn({ key: "Escape", preventDefault() {}, stopImmediatePropagation() {} });
if (closed.join(",") !== "top") throw new Error("expected top closed first, got " + closed.join(","));
escFn({ key: "Escape", preventDefault() {}, stopImmediatePropagation() {} });
if (closed.join(",") !== "top,bottom") throw new Error("expected bottom closed second, got " + closed.join(","));

// 4) bindSymbolRows dblclick navigation
const handlers = {};
const fakeBox = { addEventListener(n, fn) { handlers[n] = fn; } };
DC.bindSymbolRows(fakeBox);
handlers.dblclick({
  target: {
    closest(sel) {
      if (sel.indexOf("button") >= 0) return null;
      if (sel === "tr[data-symbol]") return { classList: { contains() { return false; } }, getAttribute() { return "NVDA"; } };
      return null;
    }
  }
});
if (hash !== "#stock/NVDA") throw new Error("expected #stock/NVDA, got " + hash);

console.log("ok");
"""
    proc = subprocess.run(
        [node, "-e", script, str(WEB / "static" / "desk-core.js"), str(WEB / "static" / "desk-table.js")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_architecture_invariants_across_repo():
    # 1) 全站 JS 中的 function esc(...) 均需委托 DeskCore 或包含单引号 &#39; 转义
    for js_file in sorted((WEB / "static").glob("*.js")):
        text = js_file.read_text(encoding="utf-8")
        for m in re.finditer(r"function esc\([^)]*\)\s*\{[^}]+\}", text):
            body = m.group(0)
            assert "DeskCore.esc" in body or "&#39;" in body, f"{js_file.name} esc() 缺少单引号转义: {body}"

    # 2) 后端不再手写固定 .tmp 文件覆盖
    for py_file in sorted(SRC.glob("*.py")):
        if py_file.name == "atomic_json.py":
            continue
        text = py_file.read_text(encoding="utf-8")
        assert '.with_suffix(path.suffix + ".tmp")' not in text, f"{py_file.name} 仍手写 .tmp"
        assert '.with_suffix(".json.tmp")' not in text, f"{py_file.name} 仍手写 .json.tmp"
        assert '.with_suffix(self.path.suffix + ".tmp")' not in text, f"{py_file.name} 仍手写 .tmp"

    # 3) desk.css 字体硬编码守门不变 & 前后端模块化体量守门 + 去重复弹层守门
    desk_css = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
    tpl_html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    routes_orders = (WEB / "routes_orders.py").read_text(encoding="utf-8")
    assert "font-size: 11px" not in desk_css
    assert "font-size: 12px" not in desk_css
    assert desk_css.count("font-size: 10px") == 1
    ot_css = (WEB / "static" / "order-ticket.css").read_text(encoding="utf-8")
    assert "font-size: 11px" not in ot_css
    assert "font-size: 12px" not in ot_css
    assert not re.search(r"#[dD]97706|#[bB]45309", ot_css), "order-ticket.css 禁止硬编码琥珀告警色 Hex"
    # 3.0) 全站 CSS 主题 Token 单一真源守门：除 desk-tokens.css 外禁止在任何选择器重声明 --c-* / --fs-* / --fw-* / --lb-*
    css_token_re = re.compile(r"(?<![A-Za-z0-9_-])--(?:c|fs|fw|lb)-[A-Za-z0-9_-]*\s*:")
    for css_path in sorted((WEB / "static").glob("*.css")):
        if css_path.name == "desk-tokens.css":
            continue
        assert not css_token_re.search(css_path.read_text(encoding="utf-8")), f"{css_path.name} 违规重声明基础主题 Token"
    assert len((WEB / "static" / "desk.js").read_text(encoding="utf-8").splitlines()) < 1390
    assert len((WEB / "static" / "order-ticket.js").read_text(encoding="utf-8").splitlines()) < 960
    assert len((SRC / "runtime.py").read_text(encoding="utf-8").splitlines()) < 2100
    assert len((SRC / "ib" / "ibapi_session.py").read_text(encoding="utf-8").splitlines()) < 1260
    assert len((SRC / "state_machine.py").read_text(encoding="utf-8").splitlines()) < 845
    assert len((SRC / "order_action_preview.py").read_text(encoding="utf-8").splitlines()) < 1685
    assert len((WEB / "app.py").read_text(encoding="utf-8").splitlines()) < 480

    # 3.1) 其余超千行大文件与新建子模块单向棘轮上限（防止 AI 上下文黑洞继续膨胀）
    ratchet_limits = {
        WEB / "static" / "list-table.js": 2700,
        WEB / "static" / "desk-books.js": 2130,
        WEB / "static" / "desk-books-orders.js": 850,
        WEB / "static" / "desk-chart.js": 2210,
        WEB / "static" / "stock-detail.js": 1360,
        WEB / "static" / "stock-detail-chart.js": 1000,
        WEB / "static" / "ai-chat.js": 1930,
        WEB / "static" / "ai-wake.js": 1350,
        WEB / "static" / "ai-wake-ui.js": 850,
        WEB / "static" / "ai-wake-audio.js": 600,
        WEB / "static" / "ai-wake-endpoint.js": 200,
        WEB / "static" / "desk-screener-data.js": 250,
        WEB / "static" / "desk-table.js": 1155,
        WEB / "static" / "desk-table-modal.js": 460,
        WEB / "static" / "panel-render.js": 1130,
        WEB / "static" / "ledger.js": 1115,
        WEB / "static" / "order-modal.js": 760,
        WEB / "static" / "order-modal-views.js": 635,
        WEB / "static" / "order-ticket-form.js": 260,
        WEB / "static" / "order-ticket-v7.js": 500,
        WEB / "static" / "order-ticket-opt.js": 700,
        WEB / "static" / "desk-ui.css": 1200,
        WEB / "static" / "app.css": 1190,
        WEB / "templates" / "dashboard.html": 1120,
        WEB / "static" / "desk-grid.js": 1085,
        WEB / "routes_orders.py": 1035,
        SRC / "runtime.py": 1780,
        SRC / "engine_ticket_facade.py": 325,
        SRC / "engine_chat_draft.py": 440,
        WEB / "middleware.py": 160,
        SRC / "ib" / "ibapi_errors_alarms.py": 390,
        SRC / "ib" / "ibapi_options_pool.py": 1950,
        SRC / "ib" / "ibapi_portfolio.py": 1415,
        SRC / "ib" / "ibapi_book_tape.py": 1270,
        SRC / "trading" / "submit.py": 1950,
        SRC / "trading" / "flatten_max.py": 700,
        SRC / "trading" / "locks.py": 70,
        SRC / "ib" / "detail_feed.py": 1830,
        SRC / "engine_order_ticket.py": 1360,
        SRC / "engine_ticket_queries.py": 250,
        SRC / "engine_option_chain.py": 400,
        SRC / "web" / "pages" / "lists.py": 1720,
        SRC / "order_ticket.py": 1690,
        SRC / "order_history_store.py": 1120,
        SRC / "order_archive_query.py": 450,
        SRC / "store_executions.py": 405,
        SRC / "store_ledger_reports.py": 480,
        SRC / "store_owner_ledger.py": 720,
        SRC / "store_flex_vouchers.py": 460,
        SRC / "ai_store.py": 650,
        WEB / "static" / "desk.css": 4000,
        WEB / "static" / "desk-chart-trading.js": 1100,
        SRC / "stock_detail.py": 990,
        SRC / "stock_detail_live.py": 360,
        SRC / "gemini_live.py": 940,
        SRC / "gemini_stream.py": 400,
        SRC / "engine_snapshot.py": 1170,
        SRC / "ai_actions.py": 1065,
        SRC / "ai_tools_core.py": 1120,
        SRC / "ai_tier0.py": 1105,
        SRC / "ai_ui_catalog.py": 1095,
        SRC / "pnl_reports.py": 1030,
        SRC / "voice_local_intent.py": 1880,
        SRC / "voice_order" / "safety.py": 120,
        SRC / "voice_slot_probing.py": 1050,
        SRC / "trader_reports.py": 1805,
        SRC / "tech_analysis.py": 1240,
        SRC / "bookkeeping.py": 1215,
    }
    for fpath, limit in ratchet_limits.items():
        actual = len(fpath.read_text(encoding="utf-8").splitlines())
        assert actual < limit, f"{fpath.name} 行数 {actual} 超过单向棘轮上限 {limit}"

    # 3a) Mixin 拆解方法名互不静默覆盖守门（动态读取 __bases__，防止新拆 Mixin 漏检）
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.runtime import Engine
    from ibkr_engine.state_machine import EngineStore

    def _own_methods(cls) -> set[str]:
        return {k for k, v in cls.__dict__.items() if callable(v) and not k.startswith("__")}

    ib_mixins = [c for c in IbapiBroker.__bases__ if c is not object and "Mixin" in c.__name__]
    assert len(ib_mixins) >= 8, f"IbapiBroker 拆解 Mixin 数量异常: {ib_mixins}"
    for i, a in enumerate(ib_mixins):
        for b in ib_mixins[i + 1 :]:
            overlap = _own_methods(a) & _own_methods(b)
            assert not overlap, f"{a.__name__} 与 {b.__name__} 存在同名方法冲突: {overlap}"

    engine_mixins = [c for c in Engine.__bases__ if c is not object and "Mixin" in c.__name__]
    assert len(engine_mixins) >= 4, f"Engine 拆解 Mixin 数量异常: {engine_mixins}"
    for i, a in enumerate(engine_mixins):
        for b in engine_mixins[i + 1 :]:
            eng_overlap = _own_methods(a) & _own_methods(b)
            assert not eng_overlap, f"{a.__name__} 与 {b.__name__} 存在同名方法冲突: {eng_overlap}"

    store_mixins = [c for c in EngineStore.__bases__ if c is not object]
    assert len(store_mixins) >= 6, f"EngineStore 拆解 Mixin 数量异常: {store_mixins}"
    for i, a in enumerate(store_mixins):
        for b in store_mixins[i + 1 :]:
            store_overlap = _own_methods(a) & _own_methods(b)
            assert not store_overlap, f"{a.__name__} 与 {b.__name__} 存在同名方法冲突: {store_overlap}"
    assert 'id="confirm-dialog"' not in tpl_html
    assert 'id="watchlist-ticket"' not in tpl_html
    assert '@app.post("/actions/place-order")' not in routes_orders

    # 3b) ADR 架构决策索引完整性守门（仓库内全部编号 ADR 须登记于 docs/adr/README.md）
    repo_root = ROOT.parents[1]
    adr_dir = repo_root / "docs" / "adr"
    if adr_dir.is_dir():
        adr_readme = (adr_dir / "README.md").read_text(encoding="utf-8")
        numbered_adrs = sorted(p.name for p in adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md"))
        assert len(numbered_adrs) >= 8
        for adr_name in numbered_adrs:
            assert adr_name in adr_readme, f"docs/adr/README.md 遗漏登记 ADR: {adr_name}"

    # 3c) AI 代码索引与核心链路活地图零漂移守门 & 常驻规则体积预算锁（防常驻上下文膨胀反噬 Token）
    code_index_script = repo_root / "scripts" / "code_index.py"
    if code_index_script.is_file():
        sync_proc = subprocess.run(
            [sys.executable, str(code_index_script), "--root", str(repo_root), "sync", "--check"],
            capture_output=True,
            text=True,
        )
        assert sync_proc.returncode == 0, sync_proc.stderr or sync_proc.stdout
        flow_proc = subprocess.run(
            [sys.executable, str(code_index_script), "--root", str(repo_root), "check-flows"],
            capture_output=True,
            text=True,
        )
        assert flow_proc.returncode == 0, flow_proc.stderr or flow_proc.stdout
    rules_dir = repo_root / ".agents" / "rules"
    if rules_dir.is_dir():
        rules_lines = sum(
            len(p.read_text(encoding="utf-8").splitlines()) for p in sorted(rules_dir.glob("*.md"))
        )
        assert rules_lines < 160, f".agents/rules/*.md 总行数 {rules_lines} 超过常驻上下文预算上限 160"

    # 4) 所有 HTML 模板引用的 /static/ 资源文件必须在 web/static/ 真实存在，避免页面 404
    for tpl_path in sorted((WEB / "templates").glob("*.html")):
        t_text = tpl_path.read_text(encoding="utf-8")
        for m in re.finditer(r'(?:src|href)=["\'](/static/[^"\'?#]+)', t_text):
            rel = m.group(1)
            if "{" in rel:
                continue
            disk_path = WEB / rel.lstrip("/")
            assert disk_path.is_file(), f"{tpl_path.name} 引用了不存在的静态资源: {rel}"


def test_all_mutating_order_and_action_routes_enforce_csrf_and_origin(engine):
    engine.start()
    client = TestClient(create_app(engine))
    same_origin = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    json_routes = [
        ("POST", "/api/order-ticket/preview"),
        ("POST", "/api/order-ticket/commit"),
        ("POST", "/api/order-ticket/whatif"),
        ("POST", "/api/order-ticket/max-qty"),
        ("POST", "/api/order-ticket/manual-order/12345/cancel-token"),
        ("POST", "/api/order-ticket/manual-order/12345/cancel"),
        ("POST", "/api/order-ticket/manual-order/12345/amend-token"),
        ("POST", "/api/order-ticket/manual-order/12345/amend"),
        ("POST", "/api/order-ticket/preview-record/prv_fake/dismiss"),
        ("POST", "/api/order-ticket/action-preview/apv_fake/dismiss"),
        ("POST", "/api/order-ticket/action-preview/apv_fake/commit"),
        ("PUT", "/api/order-ticket/presets"),
        ("POST", "/api/order-ticket/presets/reset"),
        ("POST", "/api/order-ticket/confirm-token/fake-draft"),
        ("POST", "/api/order-ticket/draft/fake-draft/confirm"),
        ("POST", "/api/order-ticket/draft/fake-draft/veto"),
        ("POST", "/api/order-ticket/order/fake-order/cancel"),
        ("POST", "/api/order-ticket/order/fake-order/amend"),
        ("POST", "/api/orders/refresh"),
        ("POST", "/api/orders/global-cancel"),
        ("POST", "/api/voice-order/parse"),
        ("POST", "/api/voice-order/local-transcribe"),
        ("POST", "/api/voice-order/local-dispatch"),
        ("POST", "/api/options/range-preview"),
        ("POST", "/api/ai/live-ticket"),
        ("POST", "/api/ai/stream"),
        ("POST", "/api/ai/confirm-proposal"),
        ("POST", "/api/diagnostics/api-health/heal"),
        ("PUT", "/api/system/update/settings"),
        ("POST", "/api/system/update/check"),
        ("POST", "/api/system/update/auto-boot"),
        ("POST", "/api/system/update/apply"),
        ("POST", "/api/bookkeeping/entries"),
        ("DELETE", "/api/bookkeeping/entries/99999"),
        ("POST", "/api/bookkeeping/people"),
        ("PUT", "/api/bookkeeping/people/me"),
        ("PUT", "/api/prompts/override"),
        ("POST", "/api/prompts/reset"),
        ("POST", "/api/prompts/ibkr-rules"),
        ("POST", "/api/prompts/untranslated/clear"),
        ("POST", "/api/ai/tts"),
        # 批次 4B：存量面板 JSON 写路由（traders 1 + ledger 9 + diagnostics 2 + options 1 + desk 16）
        ("PUT", "/api/reports/traders/config"),
        ("POST", "/api/ledger/sync-fills"),
        ("POST", "/api/ledger/sync-flex"),
        ("POST", "/api/reports/ops/add"),
        ("POST", "/api/reports/ops/99999/remove"),
        ("POST", "/api/reports/ops/99999/rename"),
        ("DELETE", "/api/reports/ops/99999"),
        ("POST", "/api/reports/pairings/E1/preview"),
        ("POST", "/api/reports/pairings/E1"),
        ("POST", "/api/reports/pairings/E1/reset"),
        ("POST", "/api/reports/manual-matches/preview"),
        ("POST", "/api/reports/manual-matches"),
        ("DELETE", "/api/reports/manual-matches/mm_fake"),
        ("POST", "/api/reports/manual-matches/reset"),
        ("POST", "/api/fill-notices/read"),
        ("POST", "/api/fill-notices/clear"),
        ("POST", "/api/options/chain/release"),
        ("DELETE", "/api/stock/watch"),
        ("POST", "/api/picks/groups"),
        ("POST", "/api/picks/presence"),
        ("PUT", "/api/picks/screening-config"),
        ("POST", "/api/picks/screening-config/reset"),
        ("POST", "/api/picks/scan"),
        ("POST", "/api/picks/universe-scan"),
        ("PUT", "/api/list-columns/picks"),
        ("POST", "/api/list-columns/picks/reset"),
        ("PUT", "/api/desk-tables/picks"),
        ("POST", "/api/desk-tables/picks/reset"),
        ("POST", "/api/watchlist"),
        ("POST", "/api/watchlist/remove"),
        ("POST", "/api/watchlist/reorder"),
        ("POST", "/api/watchlist/toggle"),
        ("POST", "/api/watchlist/presence"),
        # PR-4a 补齐漏检写路由 CSRF 回归
        ("PUT", "/api/ai/wake-config"),
        ("POST", "/api/ai/wake-ticket"),
        ("POST", "/api/bookkeeping/entries/batch-owner"),
        ("DELETE", "/api/bookkeeping/people/p_fake"),
        ("PUT", "/api/bookkeeping/default-owner"),
    ]
    for method, path in json_routes:
        req_kwargs = {"content": b'{"symbol":"AAPL"}'} if method == "DELETE" else {"json": {"symbol": "AAPL"}}
        resp = client.request(
            method,
            path,
            headers={**same_origin, "Content-Type": "application/json"},
            **req_kwargs,
        )
        assert resp.status_code == 403, f"{method} {path} did not reject missing X-CSRF-Token: {resp.status_code}"
        cross_resp = client.request(
            method,
            path,
            headers={"Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site", "Content-Type": "application/json"},
            **req_kwargs,
        )
        assert cross_resp.status_code == 403, f"{method} {path} did not reject cross-origin request: {cross_resp.status_code}"

    # 新增 action-preview 路由即使无 Origin/Referer/Sec-Fetch-Site 头也必须无条件校验 X-CSRF-Token
    for strict_path in (
        "/api/order-ticket/preview-record/prv_fake/dismiss",
        "/api/order-ticket/action-preview/apv_fake/dismiss",
        "/api/order-ticket/action-preview/apv_fake/commit",
        "/api/voice-order/local-transcribe",
        "/api/voice-order/local-dispatch",
        "/api/diagnostics/api-health/heal",
        "/api/system/update/check",
        "/api/system/update/auto-boot",
        "/api/system/update/apply",
        "/api/order-ticket/max-qty",
        "/api/order-ticket/manual-order/12345/cancel-token",
        "/api/order-ticket/manual-order/12345/cancel",
        "/api/bookkeeping/entries",
        "/api/bookkeeping/people",
        "/api/prompts/reset",
        "/api/prompts/ibkr-rules",
        "/api/prompts/untranslated/clear",
    ):
        resp_no_hdr = client.post(
            strict_path,
            json={"confirmed": True},
            headers={"Content-Type": "application/json"},
        )
        assert resp_no_hdr.status_code == 403, f"strict CSRF missed without Origin headers: {strict_path}"

    for strict_method, strict_path in (
        ("PUT", "/api/ai/wake-config"),
        ("POST", "/api/ai/wake-ticket"),
        ("POST", "/api/bookkeeping/entries/batch-owner"),
        ("DELETE", "/api/bookkeeping/people/p_fake"),
        ("PUT", "/api/bookkeeping/default-owner"),
    ):
        req_kwargs = {"content": b'{"confirmed":true}'} if strict_method == "DELETE" else {"json": {"confirmed": True}}
        resp_no_hdr = client.request(
            strict_method,
            strict_path,
            headers={"Content-Type": "application/json"},
            **req_kwargs,
        )
        assert resp_no_hdr.status_code == 403, f"strict CSRF missed without Origin headers: {strict_method} {strict_path}"

    form_routes = [
        "/actions/pause",
        "/actions/resume",
    ]
    for path in form_routes:
        resp = client.post(path, data={"text": "x"}, headers=same_origin, follow_redirects=False)
        assert resp.status_code == 403, f"POST {path} did not reject missing form csrf_token: {resp.status_code}"
        resp_bare = client.post(path, data={"text": "x"}, follow_redirects=False)
        assert resp_bare.status_code == 403, f"POST {path} did not reject bare form without Origin/csrf_token: {resp_bare.status_code}"

    # 运行时真实路由表 + 全子目录 AST 路由级绑定守门（WBS 7.2.1 零分层差异防回流）
    import ast
    from fastapi.routing import APIRoute

    app = create_app(engine)
    # 精确 (method, path) 退役路由 0 残留与保留路由白名单守门（Batch 1 共 20 条 + Batch 2 共 6 条）
    registered = {
        (m.upper(), r.path)
        for r in app.routes
        if isinstance(r, APIRoute)
        for m in (r.methods or ())
    }
    retired_batch1 = {
        ("GET", "/api/trades/history.csv"),
        ("GET", "/api/trades/history"),
        ("POST", "/api/trades/assign-trader"),
        ("POST", "/api/reports/traders/assign"),
        ("POST", "/api/reports/traders/settlements"),
        ("DELETE", "/api/reports/traders/settlements/{settlement_id}"),
        ("GET", "/api/ledger"),
        ("GET", "/api/reports/pnl.csv"),
        ("GET", "/api/reports/pnl"),
        ("GET", "/api/reports/{day_et}"),
        ("GET", "/api/list-columns"),
        ("DELETE", "/api/watchlist/{symbol}"),
        ("GET", "/api/order-ticket/status"),
        ("POST", "/api/watchlist/draft"),
        ("POST", "/api/voice-order/transcribe"),
        ("POST", "/actions/chat"),
        ("GET", "/api/order-form"),
        ("GET", "/actions/confirm-token/{draft_id}"),
        ("POST", "/actions/confirm-cancel/{draft_id}"),
        ("POST", "/actions/confirm-amend/{draft_id}"),
    }
    retired_batch2 = {
        ("GET", "/order-ticket"),
        ("POST", "/actions/veto/{draft_id}"),
        ("POST", "/actions/snooze/{draft_id}"),
        ("POST", "/actions/draft-fields/{draft_id}"),
        ("POST", "/actions/confirm/{draft_id}"),
        ("POST", "/actions/mark-placed/{draft_id}"),
    }
    still_present = (retired_batch1 | retired_batch2) & registered
    assert not still_present, f"Batch 1/2 退役路由残留未下线: {sorted(still_present)}"
    for dead_file in (
        WEB / "templates" / "order_ticket.html",
        WEB / "static" / "draft-card.js",
        WEB / "static" / "order-page.js",
    ):
        assert not dead_file.exists(), f"Batch 2 孤儿前端文件未物理清理: {dead_file.name}"
    must_keep = {
        ("PUT", "/api/list-columns/{page_id}"),
        ("POST", "/api/list-columns/{page_id}/reset"),
        ("GET", "/api/reports/subbook"),
        ("GET", "/api/reports/fills.csv"),
        ("POST", "/api/bookkeeping/entries/batch-owner"),
        ("POST", "/api/order-ticket/confirm-token/{draft_id}"),
        ("POST", "/api/order-ticket/draft/{draft_id}/confirm"),
        ("POST", "/api/order-ticket/draft/{draft_id}/veto"),
        ("POST", "/api/order-ticket/order/{draft_id}/cancel"),
        ("POST", "/api/order-ticket/order/{draft_id}/amend"),
        ("POST", "/api/orders/global-cancel"),
        ("POST", "/api/ai/act"),
        ("GET", "/picks"),
        ("GET", "/reports"),
        ("GET", "/reports/{day_et}"),
        ("POST", "/actions/pause"),
        ("POST", "/actions/resume"),
        ("GET", "/api/market-lines"),
        ("GET", "/api/news/push"),
        ("POST", "/assistant/v1/command"),
    }
    missing_keep = must_keep - registered
    assert not missing_keep, f"关键现行/外部契约路由被误删: {sorted(missing_keep)}"
    client = TestClient(app)
    valid_csrf = panel_csrf_token(engine)
    for b2_method, b2_path in (
        ("GET", "/order-ticket"),
        ("POST", "/actions/veto/fake-draft"),
        ("POST", "/actions/snooze/fake-draft"),
        ("POST", "/actions/draft-fields/fake-draft"),
        ("POST", "/actions/confirm/fake-draft"),
        ("POST", "/actions/mark-placed/fake-draft"),
    ):
        r_dead = client.request(
            b2_method,
            b2_path,
            headers={"X-CSRF-Token": valid_csrf, "Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r_dead.status_code == 404, f"Batch 2 退役路由未返回 404: {b2_method} {b2_path} -> {r_dead.status_code}"

    runtime_mutating: set[tuple[str, str]] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for m in sorted(route.methods or set()):
            m_up = m.upper()
            if m_up in {"POST", "PUT", "DELETE", "PATCH"}:
                runtime_mutating.add((m_up, route.path))

    allow_body_owners: set[tuple[str, str]] = set()
    allow_form_owners: set[tuple[str, str]] = set()
    for py_path in sorted(WEB.rglob("*.py")):
        text = py_path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(py_path))

        class _GuardVisitor(ast.NodeVisitor):
            def __init__(self, fname: str) -> None:
                self.fname = fname
                self.stack: list[str] = []

            def visit_FunctionDef(self, n: ast.FunctionDef) -> None:
                self.stack.append(n.name)
                self.generic_visit(n)
                self.stack.pop()

            def visit_AsyncFunctionDef(self, n: ast.AsyncFunctionDef) -> None:
                self.stack.append(n.name)
                self.generic_visit(n)
                self.stack.pop()

            def visit_Call(self, n: ast.Call) -> None:
                fn_name = (
                    n.func.id
                    if isinstance(n.func, ast.Name)
                    else (n.func.attr if isinstance(n.func, ast.Attribute) else "")
                )
                if self.fname != "http_helpers.py" and fn_name == "csrf_headers_error":
                    raise AssertionError(f"{self.fname} 必须统一经 guard_panel_write 而非直调 csrf_headers_error")
                if fn_name in {"guard_panel_write", "csrf_headers_error"}:
                    for kw in n.keywords:
                        if kw.arg == "strict_csrf" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                            raise AssertionError(f"{self.fname} 禁止回流 strict_csrf=False")
                if self.fname != "http_helpers.py" and fn_name == "guard_panel_write":
                    owner = self.stack[-1] if self.stack else "<module>"
                    for kw in n.keywords:
                        if kw.arg == "allow_body_token" and not (
                            isinstance(kw.value, ast.Constant) and kw.value.value is False
                        ):
                            allow_body_owners.add((self.fname, owner))
                        if kw.arg == "allow_form_token" and not (
                            isinstance(kw.value, ast.Constant) and kw.value.value is False
                        ):
                            allow_form_owners.add((self.fname, owner))
                self.generic_visit(n)

        _GuardVisitor(py_path.name).visit(tree)

    assert allow_body_owners == {
        ("routes_desk.py", "api_picks_presence"),
        ("routes_desk.py", "api_watchlist_presence"),
        ("routes_options.py", "api_options_chain_release"),
    }, f"allow_body_token 仅允许绑定在 3 条 sendBeacon 离页路由函数: {allow_body_owners}"
    assert allow_form_owners == {
        ("app.py", "_sec_action"),
    }, f"allow_form_token 仅允许绑定在 /actions/* 表单守卫: {allow_form_owners}"

    independent_auth_whitelist = {("POST", "/assistant/v1/command"), ("POST", "/api/ai/act")}
    beacon_paths = {"/api/picks/presence", "/api/watchlist/presence", "/api/options/chain/release"}
    panel_mutating = sorted(
        (m, p) for (m, p) in runtime_mutating if (m, p) not in independent_auth_whitelist
    )
    assert len(panel_mutating) >= 70, f"运行时扫描到的面板写路由数量异常偏低: {len(panel_mutating)}"
    for method, raw_path in panel_mutating:
        concrete_path = re.sub(r"\{[^}]+\}", "12345", raw_path)
        if raw_path.startswith("/actions/"):
            r_bare = client.request(method, concrete_path, data={"text": "x"}, follow_redirects=False)
        else:
            r_bare = client.request(
                method,
                concrete_path,
                content=b'{"symbol":"AAPL"}',
                headers={"Content-Type": "application/json"},
                follow_redirects=False,
            )
        assert r_bare.status_code == 403, (
            f"无 Origin/CSRF 裸请求未被无条件拦截: {method} {raw_path} -> {r_bare.status_code}"
        )
        # 反向门禁：非 sendBeacon、非 /actions/* 标准 API 即使在 JSON body 传入合法 csrf_token，缺 X-CSRF-Token 头也必须 403
        if not raw_path.startswith("/actions/") and raw_path not in beacon_paths:
            r_body_only = client.request(
                method,
                concrete_path,
                content=f'{{"symbol":"AAPL","csrf_token":"{valid_csrf}"}}'.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                follow_redirects=False,
            )
            assert r_body_only.status_code == 403, (
                f"标准 API 写路由严禁接受仅 body csrf_token 绕过 X-CSRF-Token 头: {method} {raw_path} -> {r_body_only.status_code}"
            )


def test_selective_gzip_and_static_cache_headers(engine):
    engine.start()
    client = TestClient(create_app(engine))
    r_snap = client.get("/api/snapshot", headers={"Accept-Encoding": "gzip"})
    assert r_snap.status_code == 200
    assert r_snap.headers.get("content-encoding") == "gzip"
    assert isinstance(r_snap.json(), dict)

    r_static = client.get("/static/desk.js")
    assert r_static.status_code == 200
    assert r_static.headers.get("cache-control") == "no-cache"
    assert r_static.headers.get("etag")


def test_sse_delta_omits_unchanged_fills_and_panel_live_restores():
    node = shutil.which("node")
    assert node
    fills = CachedFillsList([{"day": "2026-12-01", "fills": [{"exec_id": "E1", "symbol": "IBKR", "qty": 10}]}])

    class _DummyEngine:
        def __init__(self):
            self.seq = 0

        def snapshot(self):
            self.seq += 1
            return {"positions": [{"symbol": "IBKR", "seq": self.seq}], "fills": fills}

    hub = SnapshotHub(_DummyEngine())

    async def _collect():
        frames = []
        done = False

        def _disc():
            return done

        agen = sse_event_iter(hub, is_disconnected=_disc, ping_sec=60, poll_sec=0.01)
        frames.append(parse_sse_block(await agen.__anext__()))  # hello
        frames.append(parse_sse_block(await agen.__anext__()))  # initial snapshot (full fills)
        hub.publish_if_changed()
        frames.append(parse_sse_block(await agen.__anext__()))  # delta snapshot (fills omitted)
        done = True
        await agen.aclose()
        return frames

    hello, first_snap, second_snap = asyncio.run(_collect())
    assert hello["event"] == "hello"
    assert first_snap["event"] == "snapshot"
    assert len(first_snap["data"]["fills"]) == 1
    assert not first_snap["data"].get("fills_omitted")
    assert second_snap["event"] == "snapshot"
    assert second_snap["data"].get("fills_omitted") is True
    assert "fills" not in second_snap["data"]

    script = r"""
const fs = require("fs");
const vm = require("vm");
let esInstance = null;
const snaps = [];
const ctx = {
  document: { body: { dataset: {} } },
  EventSource: function(url) {
    this.url = url;
    this.listeners = {};
    this.addEventListener = (k, fn) => { this.listeners[k] = fn; };
    this.close = () => {};
    esInstance = this;
  },
  setInterval() { return 1; },
  clearInterval() {},
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const conn = ctx.PanelLive.connect({ onSnapshot(s) { snaps.push(s); } });
esInstance.listeners.snapshot({ data: JSON.stringify({ positions: [1], fills: [{ day: "2026-12-01" }] }) });
esInstance.listeners.snapshot({ data: JSON.stringify({ positions: [2], fills_omitted: true }) });
if (snaps.length !== 2) throw new Error("expected 2 snaps");
if (!Array.isArray(snaps[1].fills) || snaps[1].fills.length !== 1 || snaps[1].fills[0].day !== "2026-12-01") {
  throw new Error("PanelLive did not restore omitted fills");
}
conn.stop();
console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(WEB / "static" / "panel-live.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_store_stamps_and_pnl_report_memoization(engine):
    store = engine.store
    s0 = store.executions_stamp()
    p0 = store.manual_pairings_stamp()
    n0 = store.nav_stamp()
    # 重复读取不产生额外写事务，stamp 保持稳定
    assert store.executions_stamp() == s0
    assert store.manual_pairings_stamp() == p0
    assert store.nav_stamp() == n0

    # 空变化 upsert_daily_nav 不触发重复写
    store.upsert_daily_nav("2026-12-01", 100000.0)
    n1 = store.nav_stamp()
    assert n1 != n0
    changes_before = store.conn.total_changes
    store.upsert_daily_nav("2026-12-01", 100000.0)
    assert store.conn.total_changes == changes_before
    assert store.nav_stamp() == n1

    # pnl_reports cache_key 命中一致性
    r1 = build_pnl_report(
        raw_executions=[],
        nav_rows=[],
        flow_rows=[],
        report_map={},
        start_str="2026-12-01",
        end_str="2026-12-05",
        cache_key=("t", 1),
    )
    r2 = build_pnl_report(
        raw_executions=[],
        nav_rows=[],
        flow_rows=[],
        report_map={},
        start_str="2026-12-01",
        end_str="2026-12-05",
        cache_key=("t", 1),
    )
    assert r1["ok"] is True
    assert r1["twr"] == r2["twr"]
    assert r1["trade_stats"] == r2["trade_stats"]


def test_snapshot_hub_empty_subscribers_skips_and_csv_filename_sanitized(engine):
    calls = {"n": 0}

    class _CountEngine:
        def snapshot(self):
            calls["n"] += 1
            return {"positions": []}

    hub = SnapshotHub(_CountEngine())
    assert hub.publish_if_changed() is False
    assert calls["n"] == 0

    from ibkr_engine.local_llm import _LOCAL_THREADS, _LOCAL_THREADS_MAX, _save_local_thread

    _LOCAL_THREADS.clear()
    for idx in range(_LOCAL_THREADS_MAX + 5):
        _save_local_thread(f"t-{idx}", [{"role": "user", "content": str(idx)}])
    assert len(_LOCAL_THREADS) == _LOCAL_THREADS_MAX
    _LOCAL_THREADS.clear()

    engine.start()
    client = TestClient(create_app(engine))
    resp = client.get("/api/reports/subbook.csv", params={"start": '2026-12-01";evil', "end": "2026-12-07\r\nX"})
    assert resp.status_code == 200
    disp = resp.headers.get("content-disposition", "")
    assert "attachment; filename=" in disp and '";evil' not in disp
    assert "\r" not in disp and "\n" not in disp


def test_ai_prompt_catalog_bidirectional_capability_gate(engine):
    """能力与用户指令库同源 CI 硬门禁：正向 100% 覆盖、反向零僵尸、写操作强制 fill 禁止一键直发。"""
    from ibkr_engine import ai_prompt_catalog, ai_tier0, mcp_readonly

    payload = ai_prompt_catalog.get_ai_prompt_catalog_payload()
    cats = {c["id"] for c in payload["categories"]}
    items = payload["items"]
    assert items, "ai_prompt_catalog 不能为空"

    real_tools = {t["name"] for t in mcp_readonly.TOOLS}
    real_tier0 = set(ai_tier0.TIER0_KINDS)
    mutating_actions = set(mcp_readonly.ACTION_TOOL_NAMES) - set(mcp_readonly.PURE_UI_TOOL_NAMES)

    seen_ids: set[str] = set()
    covered_tools: set[str] = set()
    covered_tier0: set[str] = set()
    for it in items:
        pid = it["id"]
        assert pid and pid not in seen_ids, f"重复或空的指令 ID: {pid!r}"
        seen_ids.add(pid)
        assert it["category"] in cats and it["category"] != "all", f"非法分类: {it}"
        assert it["action_mode"] in {"send", "fill"}, f"非法 action_mode: {it}"
        tpl = str(it.get("template") or "").strip()
        assert tpl, f"空指令模板: {it}"
        # 占位符仅允许 {SYM}
        placeholders = set(re.findall(r"\{([^}]+)\}", tpl))
        assert placeholders <= {"SYM"}, f"不支持的占位符 {placeholders}: {it}"

        ctype = it["capability_type"]
        cid = it["capability_id"]
        if ctype == "tool":
            assert cid in real_tools, f"反向防僵尸门禁拦截：指令库引用了不存在的工具 {cid!r}"
            covered_tools.add(cid)
            if cid in mutating_actions:
                assert it["action_mode"] == "fill", f"写操作工具 {cid!r} 必须强制 action_mode='fill'，严禁一键直发"
        elif ctype == "tier0":
            assert cid in real_tier0, f"反向防僵尸门禁拦截：指令库引用了不存在的 Tier-0 类型 {cid!r}"
            covered_tier0.add(cid)
        elif ctype == "ui_control":
            assert it["action_mode"] == "fill", f"自动派生界面操控条目 {cid!r} 必须强制 action_mode='fill'"
        else:
            raise AssertionError(f"非法 capability_type: {ctype!r}")

    missing_tools = sorted(real_tools - covered_tools)
    missing_tier0 = sorted(real_tier0 - covered_tier0)
    assert not missing_tools, f"正向全覆盖门禁拦截：新增工具未在 ai_prompt_catalog.py 补齐指令示例: {missing_tools}"
    assert not missing_tier0, f"正向全覆盖门禁拦截：新增 Tier-0 能力未在 ai_prompt_catalog.py 补齐指令示例: {missing_tier0}"

    # ADR-0025：交互控件存量未分类 ID 快照门禁（新增未分类控件必须为 ∅）
    repo_root = ROOT.parent.parent
    audit_proc = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "audit_ai_ui_coverage.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=20,
        cwd=str(repo_root),
    )
    assert audit_proc.returncode == 0, f"AI-UI 控件覆盖门禁失败:\n{audit_proc.stdout}\n{audit_proc.stderr}"

    # /api/ai/status 必须下发同源 prompt_catalog（含 21 项 UI_CONTROL_CATALOG 自动派生）且静态模板含新控件
    engine.start()
    client = TestClient(create_app(engine))
    st = client.get("/api/ai/status").json()
    assert isinstance(st.get("prompt_catalog"), dict)
    from ibkr_engine import ai_ui_catalog

    api_items = st["prompt_catalog"]["items"]
    ui_items = [it for it in api_items if it.get("capability_type") == "ui_control"]
    exported_ui_ids = {it["capability_id"] for it in ui_items}
    expected_ui_ids = set(ai_ui_catalog.ALL_ACTION_IDS)
    assert exported_ui_ids == expected_ui_ids, f"UI_CONTROL_CATALOG 自动派生不一致: 缺失={expected_ui_ids - exported_ui_ids} 多余={exported_ui_ids - expected_ui_ids}"
    assert all(it.get("action_mode") == "fill" for it in ui_items), "ui_control 派生条目标题非自然语句，必须强制 fill"
    assert len(api_items) == len(items)
    summary = st["prompt_catalog"].get("summary") or {}
    assert summary.get("auto_registered") is True
    assert summary.get("protocol") == "function_calling"
    assert summary.get("unique_capabilities") == len(real_tools) + len(real_tier0) + len(expected_ui_ids)
    tpl_html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert 'id="ai-quick"' not in tpl_html
    assert 'id="ai-prompts-btn"' in tpl_html
    assert 'id="ai-dock-prompts"' in tpl_html
    assert 'id="ai-dock-close"' in tpl_html
    assert 'id="ai-prompts-panel"' in tpl_html
    assert 'id="ai-tts-btn"' in tpl_html
    # 5) 定向语音静默（Proactive Audio + 低敏 VAD）与纯界面免强弹回归门禁
    from ibkr_engine.ai_tools_core import build_system_prompt
    from ibkr_engine.gemini_live import _is_proactivity_or_vad_unsupported

    live_sys = build_system_prompt("live")
    assert "Proactive Audio" in live_sys and "保持完全沉默" in live_sys
    assert _is_proactivity_or_vad_unsupported("Unknown name 'proactivity' at 'setup'") is True
    assert _is_proactivity_or_vad_unsupported("api key invalid") is False
    gl_src = (SRC / "gemini_live.py").read_text(encoding="utf-8")
    assert '"proactiveAudio": True' in gl_src and '"START_SENSITIVITY_LOW"' in gl_src and '"END_SENSITIVITY_LOW"' in gl_src
    chat_src = (WEB / "static" / "ai-chat.js").read_text(encoding="utf-8")
    assert "var PURE_UI_TOOLS = { ui_navigate: 1, ui_control: 1 };" in chat_src
    assert 'ev.target.closest("#ai-dock-close")' in chat_src
    assert 'ev.target.closest("#ai-dock-prompts")' in chat_src
    assert "schedulePetReturn" in chat_src
    wake_ui_src = (WEB / "static" / "ai-wake-ui.js").read_text(encoding="utf-8")
    assert "if (minBtn) minBtn.hidden = true;" not in wake_ui_src
    # 6) F4 回归：关闭 IBKR_AI_UI_CONTROL_ENABLED 后，能力库同步隐藏 ui 分类且统计对齐 active_tools()
    import os as _os
    prev_uc = _os.environ.get("IBKR_AI_UI_CONTROL_ENABLED")
    try:
        _os.environ["IBKR_AI_UI_CONTROL_ENABLED"] = "0"
        off_payload = ai_prompt_catalog.get_ai_prompt_catalog_payload()
        assert not any(c["id"] == "ui" for c in off_payload["categories"])
        assert not any(it.get("capability_type") == "ui_control" or it.get("capability_id") == "ui_control" for it in off_payload["items"])
        assert off_payload["summary"]["ui_control_count"] == 0
    finally:
        if prev_uc is None: _os.environ.pop("IBKR_AI_UI_CONTROL_ENABLED", None)
        else: _os.environ["IBKR_AI_UI_CONTROL_ENABLED"] = prev_uc
    # 7) F3/F5/F6 回归：跨轮次回收校验、1007 压缩降级保留 Proactive Audio、off 态 minBtn 可见且走 summonPetStandby
    wake_src = (WEB / "static" / "ai-wake.js").read_text(encoding="utf-8")
    assert 'if (state === "off") summonPetStandby();' in wake_src
    assert "okSeq === streamReqSeq" in chat_src and "ccSeq === streamReqSeq" in chat_src
    assert "((True, True), (False, True), (True, False), (False, False))" in gl_src
    assert "if (res.status === \"ignored\" && res.voice_ctrl === \"empty\")" in chat_src


def test_docs_html_single_source_and_no_obsolete_board(tmp_path: Path):
    """文档单源构建与防漂移 CI 硬门禁：禁回流 hetian-function-board.html、校验单源 HTML 一致性与内嵌 JS/锚点完整性。"""
    repo_root = ROOT.parent.parent
    if not (repo_root / ".gitignore").is_file() or not (repo_root / "docs").is_dir():
        pytest.skip("独立部署目录无仓库根文档体系")
    builder = repo_root / "scripts" / "build_docs_html.py"
    assert builder.is_file(), "完整仓库缺失单源文档构建脚本 scripts/build_docs_html.py"

    docs_dir = repo_root / "docs"
    assert not (docs_dir / "hetian-function-board.html").exists(), "过时冗余看板 hetian-function-board.html 不得回流"

    # 1) 活文档零 hetian-function-board.html 残留引用
    scan_targets = [repo_root / "PROJECT.md", repo_root / "TODO.md"]
    scan_targets.extend(sorted(docs_dir.glob("*.md")))
    scan_targets.extend(sorted(docs_dir.glob("*.html")))
    for path in scan_targets:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert "hetian-function-board.html" not in text, f"{path.name} 仍残留过时看板链接"

    # 2) 单源构建 --check 必须字节级一致
    proc = subprocess.run(
        [sys.executable, str(builder), "--root", str(repo_root), "--check"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, f"docs/hetian-manual.html 已漂移:\n{proc.stdout}\n{proc.stderr}"

    # 3) 校验两个离线 HTML 文档内嵌 <script> 语法零错误，且 hetian-manual.html 页内锚点 100% 命中
    node = shutil.which("node")
    assert node
    for html_name in ("hetian-manual.html", "hetian-business-archimate.html"):
        html_text = (docs_dir / html_name).read_text(encoding="utf-8")
        scripts = re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", html_text)
        assert scripts, f"{html_name} 缺少内嵌脚本"
        for idx, js_body in enumerate(scripts):
            js_tmp = tmp_path / f"{html_name}.{idx}.js"
            js_tmp.write_text(js_body, encoding="utf-8")
            chk = subprocess.run([node, "--check", str(js_tmp)], capture_output=True, text=True)
            assert chk.returncode == 0, f"{html_name} 内嵌 JS 语法错误:\n{chk.stderr}"

    manual_text = (docs_dir / "hetian-manual.html").read_text(encoding="utf-8")
    all_id_list = re.findall(r'\bid="([^"]+)"', manual_text)
    dup_ids = sorted({i for i in all_id_list if all_id_list.count(i) > 1})
    assert not dup_ids, f"docs/hetian-manual.html 存在重复 id: {dup_ids}"
    all_ids = set(all_id_list)
    missing_anchors = sorted({h for h in re.findall(r'href="#([^"]+)"', manual_text) if h not in all_ids})
    assert not missing_anchors, f"docs/hetian-manual.html 存在悬空页内锚点: {missing_anchors}"
    # 运维命令代码块物理隔离守门：干跑预览绝不与安装/重启/卸载共用同一复制目标
    pre_blocks = re.findall(r'<pre id="code-blk-\d+">([\s\S]*?)</pre>', manual_text)
    assert pre_blocks, "docs/hetian-manual.html 缺少命令代码块"
    for blk in pre_blocks:
        if "install-launchd.sh --dry-run" in blk:
            assert "uninstall.sh" not in blk, "干跑预览命令不得与 uninstall.sh 共用复制框"
            assert "launchctl kickstart" not in blk, "干跑预览命令不得与热重启命令共用复制框"
            assert re.search(r"install-launchd\.sh(?!\s+--dry-run)", blk) is None, "干跑预览不得与正式安装共用复制框"

    # 4) tmp_path 夹具验证：--write / --check / 漂移拦截 / 行内代码转义与跨文档锚点改写
    fx = tmp_path / "repo"
    (fx / "docs").mkdir(parents=True)
    (fx / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    (fx / "docs" / "合天功能规格_WBS.md").write_text(
        "# WBS\n\n> 更新日期：2026-12-13\n\n## 1. 模块 1 · 选股\n\n"
        "- 示例脱敏 `U2***08` 与 `<1s` 延迟；操作见 [操作手册](合天操作手册.md#51-测试小节)。\n",
        encoding="utf-8",
    )
    (fx / "docs" / "合天操作手册.md").write_text(
        "# SOP\n\n> 版本日期：2026-12-13\n\n## 五、核心操作\n\n### 5.1 测试小节\n\n```bash\necho ok\n```\n",
        encoding="utf-8",
    )
    p_w = subprocess.run([sys.executable, str(builder), "--root", str(fx), "--write"], capture_output=True, text=True)
    assert p_w.returncode == 0, p_w.stderr
    p_c = subprocess.run([sys.executable, str(builder), "--root", str(fx), "--check"], capture_output=True, text=True)
    assert p_c.returncode == 0, p_c.stderr
    built = (fx / "docs" / "hetian-manual.html").read_text(encoding="utf-8")
    assert "<code>U2***08</code>" in built
    assert "<code>&lt;1s</code>" in built
    assert 'href="#51-测试小节"' in built and 'id="51-测试小节"' in built

    # 修改源 Markdown 未重编必须触发 --check 失败
    (fx / "docs" / "合天操作手册.md").write_text(
        "# SOP\n\n> 版本日期：2026-12-13\n\n## 五、核心操作\n\n### 5.1 测试小节\n\n新增漂移正文。\n",
        encoding="utf-8",
    )
    p_drift = subprocess.run([sys.executable, str(builder), "--root", str(fx), "--check"], capture_output=True, text=True)
    assert p_drift.returncode == 1


def test_static_js_forbids_wrong_csrf_meta_selector():
    """全站静态 JS 必须使用权威 meta[name="ibkr-csrf"]，严禁误写不存在的 meta[name="csrf-token"]。"""
    offenders: list[str] = []
    for js_path in sorted((WEB / "static").glob("*.js")):
        txt = js_path.read_text(encoding="utf-8")
        if 'meta[name="csrf-token"]' in txt or "meta[name='csrf-token']" in txt:
            offenders.append(js_path.name)
    assert not offenders, f"存在错误 CSRF meta 选择器 meta[name=\"csrf-token\"]: {offenders}"


def _collect_top_level_imports(tree) -> list[tuple[int, str, list[str]]]:
    import ast

    def _is_type_checking(test: ast.expr) -> bool:
        if isinstance(test, ast.Name):
            return test.id == "TYPE_CHECKING"
        if isinstance(test, ast.Attribute):
            return test.attr == "TYPE_CHECKING"
        return False

    _try_types = (ast.Try, *((ast.TryStar,) if hasattr(ast, "TryStar") else ()))
    _match_types = (ast.Match,) if hasattr(ast, "Match") else ()
    imports: list[tuple[int, str, list[str]]] = []

    def _collect_top(stmts: list[ast.stmt], out: list[tuple[int, str, list[str]]]) -> None:
        for node in stmts:
            if isinstance(node, ast.Import):
                for a in node.names:
                    out.append((0, a.name, []))
            elif isinstance(node, ast.ImportFrom):
                out.append((node.level, node.module or "", [a.name for a in node.names if a.name != "*"]))
            elif isinstance(node, ast.ClassDef):
                _collect_top(node.body, out)
            elif isinstance(node, _try_types):
                _collect_top(node.body, out)
                for h in node.handlers:
                    _collect_top(h.body, out)
                _collect_top(node.orelse, out)
                _collect_top(node.finalbody, out)
            elif _match_types and isinstance(node, _match_types):
                for case in node.cases:
                    _collect_top(case.body, out)
            elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                if isinstance(node, ast.If) and _is_type_checking(node.test):
                    if node.orelse:
                        _collect_top(node.orelse, out)
                    continue
                _collect_top(node.body, out)
                orelse = getattr(node, "orelse", None)
                if orelse:
                    _collect_top(orelse, out)

    _collect_top(tree.body, imports)
    return imports


def test_top_level_import_collector_covers_match_and_trystar():
    import ast

    # 1) Python 3.9+ 基础 try/except/else/finally 与 TYPE_CHECKING/延迟导入过滤
    base_src = """\
from typing import TYPE_CHECKING

try:
    import pkg_try_body
except ImportError:
    import pkg_try_handler
else:
    import pkg_try_else
finally:
    import pkg_try_finally
    if TYPE_CHECKING:
        import pkg_tc_in_try
    def _lazy_in_try():
        import pkg_lazy_in_try
"""
    base_got = {(lvl, mod, tuple(names)) for lvl, mod, names in _collect_top_level_imports(ast.parse(base_src))}
    assert (0, "pkg_try_body", ()) in base_got
    assert (0, "pkg_try_handler", ()) in base_got
    assert (0, "pkg_try_else", ()) in base_got
    assert (0, "pkg_try_finally", ()) in base_got
    assert (0, "pkg_tc_in_try", ()) not in base_got
    assert (0, "pkg_lazy_in_try", ()) not in base_got

    # 2) Python 3.10+ match/case
    if hasattr(ast, "Match"):
        match_src = """\
from typing import TYPE_CHECKING

match MODE:
    case "a":
        import pkg_match_a
    case "b":
        from . import pkg_match_b
    case _:
        if TYPE_CHECKING:
            import pkg_tc_in_match
        def _lazy_in_match():
            import pkg_lazy_in_match
"""
        match_got = {(lvl, mod, tuple(names)) for lvl, mod, names in _collect_top_level_imports(ast.parse(match_src))}
        assert (0, "pkg_match_a", ()) in match_got
        assert (1, "", ("pkg_match_b",)) in match_got
        assert (0, "pkg_tc_in_match", ()) not in match_got
        assert (0, "pkg_lazy_in_match", ()) not in match_got

    # 3) Python 3.11+ try...except*
    if hasattr(ast, "TryStar"):
        trystar_src = """\
try:
    import pkg_trystar_body
except* ValueError:
    from pkg_trystar_handler import item
else:
    import pkg_trystar_else
finally:
    import pkg_trystar_finally
    def _lazy_in_trystar():
        import pkg_lazy_in_trystar
"""
        star_got = {(lvl, mod, tuple(names)) for lvl, mod, names in _collect_top_level_imports(ast.parse(trystar_src))}
        assert (0, "pkg_trystar_body", ()) in star_got
        assert (0, "pkg_trystar_handler", ("item",)) in star_got
        assert (0, "pkg_trystar_else", ()) in star_got
        assert (0, "pkg_trystar_finally", ()) in star_got
        assert (0, "pkg_lazy_in_trystar", ()) not in star_got


def test_top_level_imports_have_zero_circular_dependencies():
    """锁死 ibkr_engine 包模块顶层 import 零循环依赖（排除 TYPE_CHECKING 与函数内延迟导入）。"""
    import ast

    mod_files: dict[str, Path] = {}
    for py_path in sorted(SRC.rglob("*.py")):
        rel_parts = list(py_path.relative_to(SRC.parent).parts)
        if rel_parts[-1] == "__init__.py":
            rel_parts = rel_parts[:-1]
        else:
            rel_parts[-1] = Path(rel_parts[-1]).stem
        mod_files[".".join(rel_parts)] = py_path

    known = set(mod_files.keys())
    adj: dict[str, set[str]] = {m: set() for m in known}

    for src_mod, py_path in mod_files.items():
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        imports = _collect_top_level_imports(tree)
        is_init = py_path.name == "__init__.py"
        pkg_parts = src_mod.split(".") if is_init else src_mod.split(".")[:-1]
        for level, mod, names in imports:
            cands: list[str] = []
            if level > 0:
                up = level - 1
                if up <= len(pkg_parts):
                    base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else list(pkg_parts)
                    base = ".".join(base_parts)
                    if mod:
                        full = f"{base}.{mod}" if base else mod
                        sub_hits = [f"{full}.{n}" for n in names if f"{full}.{n}" in known]
                        cands.extend(sub_hits)
                        if not names or len(sub_hits) < len(names):
                            cands.append(full)
                    else:
                        cands.extend(f"{base}.{n}" if base else n for n in names)
            elif mod:
                sub_hits = [f"{mod}.{n}" for n in names if f"{mod}.{n}" in known]
                cands.extend(sub_hits)
                if not names or len(sub_hits) < len(names):
                    cands.append(mod)
            for cand in cands:
                target = cand
                while target and target not in known and "." in target:
                    target = target.rsplit(".", 1)[0]
                if target in known and target != src_mod:
                    adj[src_mod].add(target)

    idx_c = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def _strongconnect(v: str) -> None:
        nonlocal idx_c
        indices[v] = lowlink[v] = idx_c
        idx_c += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(adj.get(v, ())):
            if w not in indices:
                _strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) >= 2:
                sccs.append(sorted(comp))

    for node in sorted(known):
        if node not in indices:
            _strongconnect(node)
    assert not sccs, f"检测到 ibkr_engine 顶层模块级循环依赖环: {sccs}"


def test_flow_map_and_arch_doc_drift_gate_catches_mutations(tmp_path):
    """验证 scripts/code_index.py check-flows 对符号改名、删路由、ADR 水位落后与超 200 行均红灯拦截。"""
    import importlib.util

    repo_root = ROOT.parents[1]
    script_path = repo_root / "scripts" / "code_index.py"
    spec = importlib.util.spec_from_file_location("ibkr_code_index_gate_mod", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)

    idx = mod.build_index(repo_root, mode="full")
    flow_src = (repo_root / "docs" / "FLOW_MAP.md").read_text(encoding="utf-8")
    arch_src = (repo_root / "docs" / "现行架构.md").read_text(encoding="utf-8")

    # 基线绿灯
    base_errs, _ = mod.check_flows(idx)
    assert not base_errs, f"基线 FLOW_MAP 校验失败: {base_errs}"

    # 1) 符号改名/不存在 -> 红灯
    bad_sym_flow = tmp_path / "flow_bad_sym.md"
    bad_sym_flow.write_text(
        flow_src.replace("::submit_confirmed_draft", "::submit_confirmed_draft_REMOVED", 1),
        encoding="utf-8",
    )
    errs_sym, _ = mod.check_flows(idx, flow_map_path=bad_sym_flow)
    assert any("submit_confirmed_draft_REMOVED" in e for e in errs_sym), errs_sym

    # 2) HTTP/WS 路由删除/改名 -> 红灯
    bad_route_flow = tmp_path / "flow_bad_route.md"
    bad_route_flow.write_text(
        flow_src.replace("WEBSOCKET /api/ws/panel", "WEBSOCKET /api/ws/panel_REMOVED", 1),
        encoding="utf-8",
    )
    errs_route, _ = mod.check_flows(idx, flow_map_path=bad_route_flow)
    assert any("/api/ws/panel_REMOVED" in e for e in errs_route), errs_route

    # 3) ADR 水位上限落后 -> 双文档各自红灯
    old_flow = tmp_path / "flow_old_adr.md"
    old_flow.write_text(re.sub(r"ADR-\d{4}", "ADR-0029", flow_src, count=1), encoding="utf-8")
    errs_f_adr, _ = mod.check_flows(idx, flow_map_path=old_flow)
    assert any("docs/FLOW_MAP.md" in e and "ADR 水位上限" in e for e in errs_f_adr), errs_f_adr

    old_arch = tmp_path / "arch_old_adr.md"
    old_arch.write_text(re.sub(r"ADR 水位上限：`?ADR-\d{4}`?", "ADR 水位上限：`ADR-0029`", arch_src, count=1), encoding="utf-8")
    errs_a_adr, _ = mod.check_flows(idx, arch_doc_path=old_arch)
    assert any("docs/现行架构.md" in e and "ADR 水位上限" in e for e in errs_a_adr), errs_a_adr

    # 4) FLOW_MAP.md 超过 200 行 -> 红灯
    long_flow = tmp_path / "flow_too_long.md"
    long_flow.write_text(flow_src + ("\n" * 160), encoding="utf-8")
    errs_len, _ = mod.check_flows(idx, flow_map_path=long_flow)
    assert any("超过上限 200" in e for e in errs_len), errs_len

    # 5) 空 ADR 索引 fail-closed -> 红灯（F1）
    empty_adr_idx = mod.RepoIndex(
        root=idx.root,
        modules=idx.modules,
        routes=idx.routes,
        tables=idx.tables,
        adrs=[],
    )
    errs_no_adr, _ = mod.check_flows(empty_adr_idx)
    assert any("未找到任何编号 ADR" in e for e in errs_no_adr), errs_no_adr

    # 6) 中文文件路径改名/失效 -> 红灯（F2）
    bad_zh_file = tmp_path / "flow_bad_zh_file.md"
    bad_zh_file.write_text(flow_src.replace("`docs/现行架构.md`", "`docs/现行架构旧版.md`", 1), encoding="utf-8")
    errs_zh, _ = mod.check_flows(idx, flow_map_path=bad_zh_file)
    assert any("docs/现行架构旧版.md" in e for e in errs_zh), errs_zh

    # 7) 非法方法拼写（WEBSOCEKT）与未注册合法方法（HEAD） -> 红灯（F4）
    bad_typo_verb = tmp_path / "flow_bad_verb_typo.md"
    bad_typo_verb.write_text(flow_src.replace("WEBSOCKET /api/ws/panel", "WEBSOCEKT /api/ws/panel", 1), encoding="utf-8")
    errs_typo, _ = mod.check_flows(idx, flow_map_path=bad_typo_verb)
    assert any("WEBSOCEKT" in e for e in errs_typo), errs_typo

    bad_head_verb = tmp_path / "flow_bad_verb_head.md"
    bad_head_verb.write_text(flow_src.replace("POST /api/order-ticket/commit", "HEAD /api/order-ticket/commit", 1), encoding="utf-8")
    errs_head, _ = mod.check_flows(idx, flow_map_path=bad_head_verb)
    assert any("HEAD /api/order-ticket/commit" in e for e in errs_head), errs_head

    # 8) 跨模块同名路由常量与导入别名必须按 AST 导入来源解析（F3）
    mini_root = tmp_path / "mini_repo"
    pkg_dir = mini_root / "restart" / "engine" / "src" / "ibkr_engine" / "web"
    pkg_dir.mkdir(parents=True)
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    (pkg_dir / "mod_a.py").write_text('PATH_X = "/api/from-a"\n', encoding="utf-8")
    (pkg_dir / "mod_z.py").write_text('PATH_X = "/api/from-z"\n', encoding="utf-8")
    (pkg_dir / "routes_demo.py").write_text(
        "from ibkr_engine.web.mod_a import PATH_X as ALIAS_X\n"
        "from . import mod_z as mz\n"
        "@app.get(ALIAS_X)\n"
        "def h1():\n"
        "    return 1\n"
        "@app.post(mz.PATH_X)\n"
        "def h2():\n"
        "    return 2\n",
        encoding="utf-8",
    )
    mini_idx = mod.build_index(mini_root, mode="full")
    mini_routes = {(r.method, r.path) for r in mini_idx.routes}
    assert ("GET", "/api/from-a") in mini_routes, mini_routes
    assert ("GET", "/api/from-z") not in mini_routes, mini_routes
    assert ("POST", "/api/from-z") in mini_routes, mini_routes





