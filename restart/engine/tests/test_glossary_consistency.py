"""全局统一精简名词库（SSOT Glossary）同步、Node VM 字典一致性、语义纠偏与来源归属回归测试。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine import glossary, order_history_store
from ibkr_engine.models import DraftState, ObservedOrder, OrderIntent
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
SRC = ROOT / "src" / "ibkr_engine"
WEB = SRC / "web"
STATIC = WEB / "static"


def _strip_js_comments(src: str) -> str:
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", src)
    return re.sub(r"(^|[^\S\r\n:])//[^\n]*", r"\1", no_block)


def _strip_html_comments_and_help(html: str) -> str:
    cleaned = re.sub(r"<!--[\s\S]*?-->", "", html)
    return re.sub(
        r'<section class="page page-help"[\s\S]*?</section>\s*</section>',
        "",
        cleaned,
    )


def test_sync_glossary_check_and_backend_api(engine):
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "sync_glossary.py"), "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout

    data = glossary.load_glossary()
    assert set(data["domains"]) == {
        "account",
        "market",
        "position",
        "order_ticket",
        "options_risk",
        "order_lifecycle",
        "ledger_report",
        "nav_system",
    }
    for key, entry in data["terms"].items():
        assert {"label", "short", "domain", "kind", "max_len", "deprecated"} <= set(entry), key
        assert entry["domain"] in data["domains"], key

    assert glossary.validate_account_cards_alignment() == []
    assert glossary.t("account.excess_liquidity") == "距强平"
    assert glossary.t("account.excess_liquidity", short=True) == "距强平"
    assert glossary.t("account.cushion", short=True) == "缓冲"
    assert glossary.order_status_zh("Submitted") == "已报"
    assert glossary.order_status_zh("ApiPending") == "待提交"
    assert glossary.order_status_zh("ApiCancelled") == "已撤单"
    assert glossary.order_status_zh("Rejected") == "已拒单"
    assert glossary.order_type_zh("STP") == "止损市价"
    assert glossary.order_type_zh("TRAIL LIMIT") == "追踪止损限价"
    assert glossary.order_type_zh("TRAIL LIMIT", short=True) == "追踪止损限"
    assert glossary.order_type_zh("移动止损限价") == "追踪止损限价"
    assert glossary.order_source_zh("panel") == "面板"
    assert glossary.order_source_zh("ai") == "AI"
    assert glossary.order_source_zh("voice") == "语音"
    assert glossary.order_source_zh("external_tws") == "外部"
    assert glossary.tif_zh("GTC") == "撤前有效"

    engine.start()
    client = TestClient(create_app(engine))
    page = client.get("/")
    assert page.status_code == 200
    for expected in ("绩效报告 →", "API 契约监测", "自愈同步", "AI 路由审计"):
        assert expected in page.text


def test_desk_glossary_in_node_vm_matches_ssot():
    node = shutil.which("node")
    assert node
    payload = glossary.export_frontend_payload()
    raw_glossary = glossary.load_glossary()

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const payload = JSON.parse(process.argv[2]);
const raw = JSON.parse(process.argv[3]);

const ctx = {
  window: null,
  document: { readyState: "complete", addEventListener() {}, getElementById() { return null; }, querySelector() { return null; } },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

const G = ctx.window.DeskGlossary;
assert(G && ctx.window.DeskCore && ctx.window.DeskCore.glossary === G, "DeskGlossary must match DeskCore.glossary");
assert.strictEqual(G.hash, payload.hash);
assert.strictEqual(G.t("nonexistent.key", "默认"), "默认");
assert.strictEqual(G.s("account.cushion", ""), "缓冲");
assert.strictEqual(G.s("account.excess_liquidity", ""), "距强平");

for (const [k, entry] of Object.entries(raw.terms)) {
  assert.strictEqual(G.t(k, ""), entry.label, "t mismatch for " + k);
  assert.strictEqual(G.s(k, ""), entry.short || entry.label, "s mismatch for " + k);
}
for (const [code, entry] of Object.entries(raw.maps.order_status)) {
  assert.strictEqual(G.orderStatus(code), entry.label);
  assert.strictEqual(G.orderStatus(code.toLowerCase()), entry.label);
}
for (const [code, entry] of Object.entries(raw.maps.order_type)) {
  assert.strictEqual(G.orderType(code, false), entry.label);
  assert.strictEqual(G.orderType(code, true), entry.short || entry.label);
  for (const alias of (entry.aliases || [])) {
    assert.strictEqual(G.orderType(alias, false), entry.label);
    assert.strictEqual(G.orderType(alias, true), entry.short || entry.label);
  }
}
for (const [src, entry] of Object.entries(raw.maps.order_source)) {
  assert.strictEqual(G.orderSource(src), entry.label);
}
for (const [code, entry] of Object.entries(raw.maps.tif)) {
  assert.strictEqual(G.tif(code), entry.label);
  assert.strictEqual(G.tif(code.toLowerCase()), entry.label);
}
console.log("GLOSSARY_VM_OK");
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC / "desk-core.js"),
            json.dumps(payload, ensure_ascii=False),
            json.dumps(raw_glossary, ensure_ascii=False),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "GLOSSARY_VM_OK" in proc.stdout


def test_desk_books_overview_excess_liquidity_semantics_and_orders_ui():
    node = shutil.which("node")
    assert node

    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const els = {};
const ls = {};
function mkCls(node) {
  const s = new Set();
  return {
    add(...a) { a.forEach((x) => s.add(x)); node.className = Array.from(s).join(" "); },
    remove(...a) { a.forEach((x) => s.delete(x)); node.className = Array.from(s).join(" "); },
    toggle(x, on) { if (on === undefined) { if (s.has(x)) s.delete(x); else s.add(x); } else if (on) s.add(x); else s.delete(x); node.className = Array.from(s).join(" "); },
    contains(x) { return s.has(x); },
  };
}
function el(id) {
  if (!els[id]) {
    const n = {
      id, textContent: "", innerHTML: "", value: "", hidden: false, style: {}, attrs: {}, children: [],
      addEventListener() {},
      setAttribute(k, v) { this.attrs[k] = String(v); },
      getAttribute(k) { return this.attrs[k] || null; },
      appendChild(c) { this.children.push(c); },
      querySelector() { return null; },
      querySelectorAll() { return []; },
    };
    n.classList = mkCls(n);
    els[id] = n;
  }
  return els[id];
}

el("list-rows-positions").textContent = JSON.stringify([
  { symbol: "NVDA", sec_type: "STK", qty: 10, avg_cost: 120, market_price: 130, market_value: 1300, unrealized_pnl: 100, unrealized_pnl_pct: 0.08, daily_pnl: 20, weight_pct: 0.5, display_name: "英伟达" },
]);
el("books-pnl-json").textContent = JSON.stringify({
  net_liquidation: 50000, daily: 120, daily_pct: 0.0024, unrealized: 100, realized: 20,
  excess_liquidity: 22345.67, init_margin: 8000, maint_margin: 6000, cushion: 0.45,
});
el("books-orders").textContent = JSON.stringify([
  { ib_order_id: 101, perm_id: 9001, symbol: "NVDA", side: "BUY", order_type: "STP", qty: 10, filled: 0, remaining: 10, limit_price: 0, stop_price: 125, status: "Submitted", source_zh: "面板", draft_id: "d1", can_act: true },
  { ib_order_id: 102, perm_id: 9002, symbol: "AAPL", side: "SELL", order_type: "TRAIL LIMIT", qty: 5, filled: 0, remaining: 5, limit_price: 190, stop_price: 191, status: "PreSubmitted", source_zh: "AI", draft_id: "d2", can_act: true },
]);
["vBooks", "books-th", "books-tb", "books-title", "books-tabs", "books-q", "pos-overview", "books-cols", "books-csv", "books-side-btn", "books-side", "books-detail-slot", "books-split"].forEach(el);

const w = {
  location: { hash: "#positions" },
  document: {
    readyState: "complete",
    hidden: false,
    documentElement: { classList: mkCls({}) },
    body: { appendChild() {} },
    getElementById(id) { return els[id] || null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  },
  navigator: {},
  fetch() { return Promise.resolve({ ok: true, json() { return Promise.resolve({ ok: true, rows: [], tables: {} }); } }); },
  setTimeout() { return 1; },
  clearTimeout() {},
  setInterval() { return 1; },
  clearInterval() {},
  addEventListener() {},
  AbortController: class { constructor() { this.signal = {}; } abort() {} },
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
};
w.window = w;
vm.createContext(w);
for (const file of process.argv.slice(1)) {
  vm.runInContext(fs.readFileSync(file, "utf8"), w);
}

// 1) 持仓概览展开与折叠态：excess_liquidity -> 距强平，cushion -> 缓冲，绝不出现可用资金/安全垫
w.DeskBooks.open("positions");
const ovCompact = el("pos-overview").innerHTML;
assert(ovCompact.includes("pos-ov-mini") && ovCompact.includes('aria-expanded="false"'), ovCompact);
assert(ovCompact.includes("距强平") && ovCompact.includes("缓冲"), ovCompact);
assert(!ovCompact.includes("可用资金") && !ovCompact.includes("安全垫"), ovCompact);
w.DeskTable.applyPreset("positions", "risk", w.DeskBooks.posSchema);
assert(el("books-th").innerHTML.includes(">DTE<") && !el("books-th").innerHTML.includes("离到期天数"), el("books-th").innerHTML);

// 2) 订单工作台：纯中文状态筛选、纯中文订单状态列(含 title 原码)、标准订单类型、精简行按钮
w.DeskBooks.open("orders");
const tabsHtml = el("books-tabs").innerHTML;
assert(tabsHtml.includes("全账户撤单") && !tabsHtml.includes("一键全撤 · 全账户"), tabsHtml);
assert(tabsHtml.includes('title="Submitted"') && !tabsHtml.includes("Submitted · 已报"), tabsHtml);
const ordBody = el("books-tb").innerHTML;
assert(ordBody.includes('title="Submitted">已报</span>'), ordBody);
assert(ordBody.includes('title="PreSubmitted">预提交</span>'), ordBody);
assert(ordBody.includes("止损市价") && ordBody.includes("追踪止损限价"), ordBody);
assert(ordBody.includes(">撤单</button>") && ordBody.includes(">改价</button>"), ordBody);
assert(!ordBody.includes("确认撤单") && !ordBody.includes("确认改价"), ordBody);

const arcTabs = w.DeskOrdersHelper.ordersTabsHtml([], [], "archive", "", 0, "");
assert(arcTabs.includes(">全部归档<") && arcTabs.includes(">已成交<") && arcTabs.includes(">AI<") && arcTabs.includes(">面板<") && arcTabs.includes(">外部<"), arcTabs);
const fillsHead = w.DeskOrdersHelper.fillsHeadHtml();
assert(fillsHead.includes(">佣金<") && !fillsHead.includes("手续费"), fillsHead);
const fillsTabs = w.DeskOrdersHelper.ordersTabsHtml([], [], "fills", "", 0, "");
assert(fillsTabs.includes("绩效报告 →") && !fillsTabs.includes("绩效分账与完整成交"), fillsTabs);

console.log("BOOKS_GLOSSARY_OK");
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC / "page-lifecycle.js"),
            str(STATIC / "desk-core.js"),
            str(STATIC / "desk-table.js"),
            str(STATIC / "desk-ui.js"),
            str(STATIC / "desk-books-overview.js"),
            str(STATIC / "desk-books-orders.js"),
            str(STATIC / "desk-books.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "BOOKS_GLOSSARY_OK" in proc.stdout


def test_migrated_ui_files_block_deprecated_terms():
    js_banned = {
        "desk-books.js": [
            "确认撤单",
            "确认改价",
            "安全垫",
            "可用资金",
            "今日盈亏",
            "离到期天数",
            "总额仅显示整数",
            "隐藏未解禁股",
            "移动止损限价",
            "止损单",
            "手续费",
        ],
        "desk-books-orders.js": [
            "Submitted · 已报",
            "PreSubmitted · 预提交",
            "PendingSubmit · 待提交",
            "PendingCancel · 待撤",
            "Inactive · 未生效",
            "Partial · 部分成交",
            "已成交 Filled",
            "已撤单 Cancelled",
            "未生效/拒单 Inactive",
            "一键全撤 · 全账户",
            "AI 发起",
            "面板手工",
            "外部 TWS",
            "手续费",
            "绩效分账与完整成交",
        ],
        "desk-options.js": [
            "视口差分热流",
            "高低点选权",
            "更低行权",
            "更高行权",
            "回到平值",
        ],
        "desk-range-pricer.js": [
            "高低选权(免填行权价)",
            "带入交易抽屉",
            "双向正股触发联单 (预览)",
            "立即买+止盈止损括号 (预览)",
        ],
        "desk-analysis.js": [
            "今日预期波动带",
            "多重支撑阻力位阶梯",
            "当日新闻全景",
            "多空客观事实对照卡",
            "带入高低选权",
        ],
        "order-ticket.js": [
            "高低选权",
            "移动止损限价",
            "恢复默认平仓",
            "剩余流动",
            "预览买入",
            "预览卖出",
            "预览止盈止损",
        ],
        "order-ticket-form.js": [
            "高低选权",
            "移动止损限价",
            "恢复默认平仓",
            "剩余流动",
            "预览买入",
            "预览卖出",
            "预览止盈止损",
        ],
        "order-ticket-opt.js": [
            "高低选权",
            "剩余流动",
            "全平",
        ],
        "order-modal.js": [
            "净清算/含贷资产",
            "买入下单预览",
            "卖出下单预览",
        ],
        "order-modal-views.js": [
            "净清算/含贷资产",
            "买入下单预览",
            "卖出下单预览",
        ],
        "status-audit.js": [
            "高低选权",
        ],
    }
    for fname, terms in js_banned.items():
        cleaned = _strip_js_comments((STATIC / fname).read_text(encoding="utf-8"))
        for bad in terms:
            assert bad not in cleaned, f"{fname} 存在废弃分裂词: {bad}"

    tpl_cleaned = _strip_html_comments_and_help((WEB / "templates" / "dashboard.html").read_text(encoding="utf-8"))
    for bad in (
        "绩效账本（盈亏与回撤）",
        "API 协议契约与异常监测",
        "一键自愈重同步",
        "AI 工具调用与 Auto 路由审计",
    ):
        assert bad not in tpl_cleaned, f"dashboard.html 存在废弃词: {bad}"

    hist_src = (SRC / "order_history_store.py").read_text(encoding="utf-8")
    for bad in ('"面板手工"', '"外部 (TWS/App)"'):
        assert bad not in hist_src, f"order_history_store.py 仍含旧来源字面量: {bad}"


def test_order_history_archive_source_creation_priority(engine, store, clock):
    cid = engine.cfg.ib_client_id

    # 1) 单元直测 _classify_archive_source：面板创建 + AI 后续改撤必须归为 panel
    kind, zh, note = order_history_store._classify_archive_source(
        client_id=cid,
        engine_client_id=cid,
        first_source="engine_submit",
        last_source="ai_cancel",
        draft_id="d_panel_1",
        draft_extra={"source": "ticket"},
        submit_params=[
            {"_action": "place", "source": "ticket"},
            {"_action": "cancel", "source": "ai_action_preview", "ai_initiated": True, "ai_note": "AI 协助撤单"},
        ],
    )
    assert (kind, zh, note) == ("panel", "面板", "AI 协助撤单")

    # broker_completed 路径（无 first_source / last_source）同样按创建渠道归 panel
    kind2, zh2, _ = order_history_store._classify_archive_source(
        client_id=cid,
        engine_client_id=cid,
        first_source="",
        last_source="",
        draft_id="d_panel_1",
        draft_extra={"source": "ticket"},
        submit_params=[
            {"_action": "place", "source": "ticket"},
            {"_action": "cancel", "source": "ai_action_preview", "ai_initiated": True},
        ],
    )
    assert (kind2, zh2) == ("panel", "面板")

    # AI 创建 + 面板改撤归 ai；外部 client_id 归 external_tws
    assert order_history_store._classify_archive_source(
        client_id=cid,
        engine_client_id=cid,
        first_source="ai_submit",
        last_source="engine_cancel",
        draft_id="d_ai_1",
        draft_extra={"source": "ai_preview", "ai_initiated": True},
        submit_params=[{"_action": "place", "source": "ai_preview", "ai_initiated": True}],
    )[:2] == ("ai", "AI")
    assert order_history_store._classify_archive_source(
        client_id=0,
        engine_client_id=cid,
        first_source="",
        last_source="",
        draft_id="",
        draft_extra=None,
        submit_params=[],
    ) == ("external_tws", "外部", "")

    # 2) SQLite 端到端 query_orders_archive 回归：面板创建 + AI 撤单不误入 AI 筛选
    t0 = clock.now_utc()
    d_panel, _ = store.create_draft(
        OrderIntent(
            idempotency_key="panel-created-ai-cancelled",
            strategy_id="ticket",
            rule_id="ticket",
            symbol="MSFT",
            con_id=272093,
            side="BUY",
            qty=5,
            order_type="LMT",
            limit_price=410.0,
            reason="panel",
            target_qty=5,
            current_qty=0,
            notional_usd=2050.0,
            extra={"source": "ticket", "ai_initiated": False},
        )
    )
    store.conn.execute(
        "INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (d_panel.id, t0.isoformat(), "panel", "panel", "place", json.dumps({"source": "ticket"}), 8101, "Submitted", ""),
    )
    store.conn.execute(
        "INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            d_panel.id,
            (t0 + timedelta(seconds=5)).isoformat(),
            "panel",
            "panel",
            "cancel",
            json.dumps({"source": "ai_action_preview", "ai_initiated": True, "ai_note": "AI 辅助撤单"}),
            8101,
            "Cancelled",
            "",
        ),
    )
    order_history_store.record_order_delta(
        store.conn,
        prev=None,
        merged=ObservedOrder(ib_order_id=8101, perm_id=98101, client_id=cid, order_ref=d_panel.id, symbol="MSFT", side="BUY", qty=5, filled=0, remaining=5, limit_price=410.0, status="Submitted"),
        engine_client_id=cid,
        at_iso=(t0 + timedelta(seconds=1)).isoformat(),
    )
    order_history_store.record_order_delta(
        store.conn,
        prev=ObservedOrder(ib_order_id=8101, perm_id=98101, client_id=cid, order_ref=d_panel.id, symbol="MSFT", side="BUY", qty=5, filled=0, remaining=5, limit_price=410.0, status="Submitted"),
        merged=ObservedOrder(ib_order_id=8101, perm_id=98101, client_id=cid, order_ref=d_panel.id, symbol="MSFT", side="BUY", qty=5, filled=0, remaining=5, limit_price=410.0, status="Cancelled"),
        engine_client_id=cid,
        at_iso=(t0 + timedelta(seconds=6)).isoformat(),
    )
    store.conn.commit()

    panel_rows = order_history_store.query_orders_archive(store.conn, symbol="MSFT", source="panel", engine_client_id=cid)
    ai_rows = order_history_store.query_orders_archive(store.conn, symbol="MSFT", source="ai", engine_client_id=cid)
    assert len(panel_rows) == 1
    assert panel_rows[0]["source_kind"] == "panel"
    assert panel_rows[0]["source_zh"] == "面板"
    assert ai_rows == []
