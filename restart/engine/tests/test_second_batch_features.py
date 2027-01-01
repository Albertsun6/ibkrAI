"""第二批功能清单专项回归测试：
1. 统一右侧滑出交易抽屉入口（顶部常驻「交易」、列表/详情/期权链均收口至 OrderHub.openGlobalDrawer）
2. 持仓与选股列表列宽压缩、去 US 前缀、中文简称优先与英文简称清洗、放大彩色 Logo、关注排序右移
3. 选股列表行点击自动展开右侧详情栏
4. 右侧详情栏顶部价格右侧补齐持仓三要素、移除顶部冗余时间与小分时图
5. 期权「高低选权」免填行权价自动测算（含 DTE 自动顺延与可选覆盖）
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

from ibkr_engine.company_names import load_company_names, short_company_name
from ibkr_engine.engine_options_range import analyze_intraday_option_range
from ibkr_engine.web.desk_boot import desk_boot

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
HTML = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
ORDER_HUB = (STATIC / "order-hub.js").read_text(encoding="utf-8")
DESK_BOOKS = (STATIC / "desk-books.js").read_text(encoding="utf-8")
DESK_OPTIONS = (STATIC / "desk-options.js").read_text(encoding="utf-8")
DESK_PICKS = (STATIC / "desk-picks-data.js").read_text(encoding="utf-8")
DESK_DETAIL = (STATIC / "desk-detail.js").read_text(encoding="utf-8")
DESK_STOCK_VIEW = (STATIC / "desk-stock-view.js").read_text(encoding="utf-8")
DESK_JS = (STATIC / "desk.js").read_text(encoding="utf-8")
DESK_LOGOS = (STATIC / "desk-logos.js").read_text(encoding="utf-8")
DESK_CSS = (STATIC / "desk.css").read_text(encoding="utf-8")
RANGE_JS = (STATIC / "desk-range-pricer.js").read_text(encoding="utf-8")


def test_unified_trade_drawer_entries():
    assert 'id="btn-quick-order"' not in HTML
    assert "return openGlobalDrawer(Object.assign({}, spec || {}));" in ORDER_HUB
    assert "function positionActions" not in DESK_BOOKS
    assert 't: "关注/排序"' in DESK_BOOKS
    assert 'data-book-act="close"' not in DESK_BOOKS
    assert 'data-book-act="oca"' in DESK_BOOKS
    assert "OrderHub.openGlobalDrawer(spec)" in DESK_BOOKS
    assert "data-picks-trade" not in DESK_PICKS
    assert "#books-detail-slot [data-order-ticket]" not in DESK_BOOKS
    assert "OrderHub.openGlobalDrawer(spec)" in DESK_OPTIONS
    assert "IbkrOrderTicket.mount" not in DESK_JS
    assert "IbkrOrderTicket.mount" not in DESK_STOCK_VIEW


def test_compact_columns_short_names_and_colorful_logos():
    table = load_company_names(ROOT / "config" / "company_names_zh.yaml")
    # 新增常见美股映射存在且未破坏既有条目
    assert table["PLTR"].zh == "帕兰提尔"
    assert table["HOOD"].zh == "罗宾汉"
    assert table["SMCI"].zh == "超微电脑"
    assert table["FUTU"].zh == "富途控股"

    # 中文简称去冗余后缀；无中文时英文去法律后缀
    assert short_company_name("IBKR", zh="盈透证券集团股份有限公司") == "盈透证券"
    assert short_company_name("TSLA", zh="特斯拉公司") == "特斯拉"
    assert short_company_name("GOOGL", zh="谷歌母公司 Alphabet") == "谷歌"
    assert short_company_name("COST", zh="开市客（好市多）") == "开市客"
    assert short_company_name("NVDA", raw="NVIDIA Corporation（英伟达）") == "英伟达"
    assert short_company_name("LITE", en="Lumentum Holdings Inc.") == "Lumentum"
    assert short_company_name("NBIS", en="Nebius Group N.V.") == "Nebius"

    boot = desk_boot(
        {
            "ok": True,
            "rows": [
                {"symbol": "NVDA", "display_name": "NVIDIA Corporation（英伟达）", "name_zh": "英伟达", "group": "AI"},
                {"symbol": "LITE", "display_name": "Lumentum Holdings Inc.", "name_zh": "", "name_en": "Lumentum Holdings Inc.", "group": "AI"},
            ],
            "groups": [{"bucket": "AI"}],
            "watchlist": [],
        }
    )
    by_sym = {r["symbol"]: r for r in boot["rows"]}
    assert by_sym["NVDA"]["name"] == "英伟达"
    assert by_sym["LITE"]["name"] == "Lumentum"

    # 列表去 US 前缀、表头精简为 代码 / 名称、关注排序移至最右侧、彩色放大 Logo
    assert '<span class="mk">US</span>' not in DESK_PICKS
    assert '<span class="mk">US</span>' not in DESK_BOOKS
    assert '{ k: "code", t: "代码"' in DESK_PICKS
    assert '{ k: "name", t: "名称"' in DESK_PICKS
    assert "LOGO_PALETTE" in DESK_LOGOS
    assert "--lg-bg:" in DESK_LOGOS
    assert "width: 22px;" in DESK_CSS and "height: 22px;" in DESK_CSS


def test_detail_holding_badge_and_trade_bar_in_node():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const ctx = { window: null, document: { addEventListener() {}, getElementById() { return null; } } };
ctx.window = ctx;
vm.createContext(ctx);
process.argv.slice(1).forEach((p) => { vm.runInContext(fs.readFileSync(p, "utf8"), ctx); });

// DeskCore.shortName
assert.strictEqual(ctx.DeskCore.shortName("NVIDIA Corporation（英伟达）", "NVDA"), "英伟达");
assert.strictEqual(ctx.DeskCore.shortName("盈透证券集团股份有限公司", "IBKR"), "盈透证券");
assert.strictEqual(ctx.DeskCore.shortName("Lumentum Holdings Inc.", "LITE"), "Lumentum");

// DeskDetail.holdingBadgeHtml & tradeBarHtml
const positions = [
  { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120.5, unrealized_pnl: 1525.0 },
  { symbol: "NVDA", sec_type: "OPT", qty: 2, avg_cost: 420.0, multiplier: 100, unrealized_pnl: 180.0 },
];
const badge = ctx.DeskDetail.holdingBadgeHtml("NVDA", positions);
assert(badge.includes("100股 +2期"), badge);
assert(badge.includes("$120.50"), badge);
assert(badge.includes("+$1,705") && !badge.includes("trunc-num"), badge);
const fracBadge = ctx.DeskDetail.holdingBadgeHtml("NVDA", [
  { symbol: "NVDA", sec_type: "STK", qty: 100, avg_cost: 120.5, unrealized_pnl: 1705.38 },
]);
assert(fracBadge.includes("+$1,705") && fracBadge.includes("trunc-num") && fracBadge.includes("精确值 +$1,705.38"), fracBadge);
assert.strictEqual(ctx.DeskDetail.holdingBadgeHtml("AAPL", positions), "");

const barHeld = ctx.DeskDetail.tradeBarHtml("NVDA", positions);
assert(barHeld.includes('data-trade-drawer="buy"'));
assert(barHeld.includes('data-trade-drawer="sell"'));
assert(barHeld.includes('data-trade-drawer="opt"'));
assert(barHeld.includes('data-trade-drawer="close"'));
assert(barHeld.includes('data-trade-drawer="oca"'));

const barFlat = ctx.DeskDetail.tradeBarHtml("AAPL", positions);
assert(!barFlat.includes('data-trade-drawer="close"'));

// DeskRangePricer 免填行权价自动优选界面
const calc = ctx.DeskRangePricer.inlineCalculatorHtml("NVDA", 130.0, {});
assert(calc.includes("免填行权价"));
assert(calc.includes("<details class=\"rp-adv\""));
assert(calc.includes('data-rp-f="strike"'));
assert(calc.includes("自动选权测算"));
console.log("BATCH2_NODE_OK");
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-core.js"), str(STATIC / "desk-detail.js"), str(STATIC / "desk-range-pricer.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "BATCH2_NODE_OK" in proc.stdout


def test_detail_removes_clock_and_mini_chart():
    assert 'id="desk-mini"' not in HTML
    assert "function paintListChart" not in DESK_JS
    assert "sessionLine(q)" not in DESK_JS.split("function renderDetail", 1)[1].split("function sessionLine", 1)[0]
    assert "sessionLine(q)" not in DESK_STOCK_VIEW


def test_range_pricer_auto_strike_and_dte_fallback():
    class FakeBroker:
        def option_chain_params(self, sym):
            # 模拟周四/周五：最近非 0DTE 到期日在 7 天后（大于默认 max_dte=5）
            return {"expirations": ["20261214"], "strikes": [98.0, 100.0, 102.0, 104.0, 106.0]}

        def option_chain_quotes(self, sym, exp, strikes, owner="", takeover=False):
            rows = []
            for st in strikes:
                rows.append(
                    {
                        "strike": st,
                        "call": {
                            "con_id": int(800000 + st * 10),
                            "bid": max(0.5, round(105.0 - st + 1.8, 2)),
                            "ask": max(0.6, round(105.0 - st + 2.0, 2)),
                            "mid": max(0.55, round(105.0 - st + 1.9, 2)),
                            "iv": 0.35,
                            "delta": 0.52,
                            "volume": 500,
                            "oi": 2000,
                        },
                        "put": {
                            "con_id": int(900000 + st * 10),
                            "bid": max(0.5, round(st - 99.0 + 1.6, 2)),
                            "ask": max(0.6, round(st - 99.0 + 1.8, 2)),
                            "mid": max(0.55, round(st - 99.0 + 1.7, 2)),
                            "iv": 0.35,
                            "delta": -0.48,
                            "volume": 500,
                            "oi": 2000,
                        },
                    }
                )
            return {"ok": True, "rows": rows}

    class FakeClock:
        def now_et(self):
            return datetime(2026, 12, 7, 10, 30, tzinfo=timezone.utc)

        def now_utc(self):
            return datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)

    rt = SimpleNamespace(
        broker=FakeBroker(),
        clock=FakeClock(),
        cfg=SimpleNamespace(quote_max_age_sec=120.0),
        store=None,
        _book_quote=lambda sym: SimpleNamespace(bid=101.9, ask=102.1, last=102.0, close=101.5, delayed=False, frozen=False, ts=None),
    )

    res = analyze_intraday_option_range(
        rt,
        {"symbol": "AAPL", "low_price": 100.0, "high_price": 105.0, "max_dte": 5, "include_0dte": False},
    )
    assert res["ok"] is True, res
    assert res["auto_strike"] is True
    assert res["recommended_strike"] is not None
    assert any("自动顺延" in note for note in (res.get("notes") or []))


def test_drawer_options_expiry_widechain_range_voice_and_cleanup():
    node = shutil.which("node")
    assert node

    # 1. 静态门禁：清除旧云端 SpeechRecognition、清除重复 selectContract、死代码与 #books-place 残余样式
    assert "SpeechRecognition" not in (STATIC / "order-ticket.js").read_text(encoding="utf-8")
    assert "gApi.selectContract" not in (STATIC / "desk-books.js").read_text(encoding="utf-8")
    assert "findVisibleInlineTicket" not in (STATIC / "order-hub.js").read_text(encoding="utf-8")
    assert "#books-place" not in (STATIC / "desk.css").read_text(encoding="utf-8")
    assert not (WEB / "templates" / "order_ticket.html").exists()
    assert "desk-range-pricer.js" in (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")

    # 2. DeskDetail.buildTradeDrawerSpec 精准路由纯期权持仓与正股持仓
    spec_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const ctx = { window: null, document: { addEventListener() {}, getElementById() { return null; } } };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);

const pureOptPos = [
  { symbol: "TSLA", sec_type: "OPT", expiry: "2026-12-18", strike: 360, right: "C", con_id: 99881, qty: 3, avg_cost: 620.0, multiplier: 100, unrealized_pnl: 240.0 }
];
const optCloseSpec = ctx.DeskDetail.buildTradeDrawerSpec("TSLA", "close", pureOptPos);
assert.strictEqual(optCloseSpec.secType, "OPT");
assert.strictEqual(optCloseSpec.expiry, "20261218");
assert.strictEqual(optCloseSpec.strike, 360);
assert.strictEqual(optCloseSpec.right, "C");
assert.strictEqual(optCloseSpec.conId, 99881);
assert.strictEqual(optCloseSpec.action, "close");
assert.strictEqual(optCloseSpec.position.qty, 3);
assert(Math.abs(optCloseSpec.position.avg - 6.2) < 1e-6);

const optOcaSpec = ctx.DeskDetail.buildTradeDrawerSpec("TSLA", "oca", pureOptPos);
assert.strictEqual(optOcaSpec.secType, "OPT");
assert.strictEqual(optOcaSpec.action, "oca");

const stkPos = [
  { symbol: "NVDA", sec_type: "STK", qty: 50, avg_cost: 120.0, unrealized_pnl: 300.0 },
  { symbol: "NVDA", sec_type: "OPT", expiry: "20261218", strike: 140, right: "C", qty: 1, avg_cost: 300.0, multiplier: 100, unrealized_pnl: 50.0 }
];
const stkCloseSpec = ctx.DeskDetail.buildTradeDrawerSpec("NVDA", "close", stkPos);
assert.strictEqual(stkCloseSpec.secType, "STK");
assert.strictEqual(stkCloseSpec.position.qty, 50);
console.log("SPEC_OK");
"""
    proc_spec = subprocess.run(
        [node, "-e", spec_script, str(STATIC / "desk-core.js"), str(STATIC / "desk-detail.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_spec.returncode == 0, (proc_spec.stdout or "") + (proc_spec.stderr or "")
    assert "SPEC_OK" in proc_spec.stdout

    # 3. 抽屉内期权到期日切换 + 跳宽屏期权链收起抽屉 + 高低选权免填行权价 + 语音唤起本机 VoicePTT
    ticket_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

class FakeEl {
  constructor(tag, attrs = {}) {
    this.tagName = String(tag || "div").toUpperCase();
    this.attributes = Object.assign({}, attrs);
    this.dataset = {};
    Object.keys(attrs).forEach((k) => {
      if (k.startsWith("data-")) {
        const camel = k.slice(5).replace(/-([a-z])/g, (_m, c) => c.toUpperCase());
        this.dataset[camel] = attrs[k];
      }
    });
    this.children = [];
    this.parentNode = null;
    this.listeners = {};
    this._innerHTML = "";
    this.value = attrs.value || "";
    this.disabled = false;
    this.checked = false;
    this.className = attrs.class || "";
  }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k.startsWith("data-")) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_m, c) => c.toUpperCase());
      this.dataset[camel] = String(v);
    }
  }
  appendChild(ch) { ch.parentNode = this; this.children.push(ch); return ch; }
  removeChild(ch) { const i = this.children.indexOf(ch); if (i >= 0) this.children.splice(i, 1); ch.parentNode = null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatchEvent(ev) {
    ev.target = ev.target || this;
    ev.preventDefault = ev.preventDefault || (() => {});
    (this.listeners[ev.type] || []).forEach((fn) => fn(ev));
  }
  set innerHTML(raw) {
    this._innerHTML = String(raw || "");
    this.children = [];
    // Minimal parser only for testing click/change targets via regex markers
  }
  get innerHTML() { return this._innerHTML; }
  querySelector(sel) {
    if (sel === "#ot-range-res" || sel === "[data-rp-calc]") return null;
    if (sel.startsWith("[data-o='")) {
      const val = sel.slice(9, -2);
      if (this._innerHTML.includes('data-o="' + val + '"')) {
        return new FakeEl("button", { "data-o": val });
      }
    }
    return null;
  }
  querySelectorAll() { return []; }
  closest(sel) { return sel === "[data-o]" && this.dataset.o ? this : null; }
}

const fetchedUrls = [];
const closedDrawers = [];
const wideChainCalls = [];
const voiceCalls = [];

const rootEl = new FakeEl("div", { "data-order-ticket": "", "data-symbol": "AAPL", "data-editable-symbol": "1", "data-drawer": "1" });
const doc = {
  readyState: "complete",
  hidden: false,
  body: new FakeEl("body"),
  addEventListener() {},
  removeEventListener() {},
  createElement(tag) { return new FakeEl(tag); },
  querySelector(sel) { return sel === 'meta[name="ibkr-csrf"]' ? { getAttribute() { return "tok"; } } : null; },
  querySelectorAll(sel) { return sel === "[data-order-ticket]" ? [rootEl] : []; },
  getElementById() { return null; },
};

const ctx = {
  console,
  setTimeout,
  clearTimeout,
  setInterval() { return 1; },
  clearInterval() {},
  CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
  document: doc,
  navigator: {},
  fetch(url) {
    fetchedUrls.push(String(url));
    if (String(url).includes("/api/order-ticket/context")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, name: "苹果", last: 220, bid: 219.9, ask: 220.1, types: [{ code: "LMT", label: "限价", enabled: true }], tifs: [{ id: "DAY", enabled: true }], trading_enabled: true, readonly: false }) });
    }
    if (String(url).includes("/api/options/chain")) {
      const exp = String(url).includes("expiry=20261224") ? "20261224" : "20261218";
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, selected_expiry: exp, expirations: [{ value: "20261218", label: "12-18" }, { value: "20261224", label: "12-24" }], rows: [{ strike: 220, call: { bid: 3.1, ask: 3.3 }, put: { bid: 2.9, ask: 3.1 } }] }) });
    }
    if (String(url).includes("/api/order-ticket/presets")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, presets: { STK: { default_qty: 100, order_type: "LMT", tif: "DAY" }, OPT: { default_qty: 1, order_type: "LMT", tif: "DAY", price_mode: "mid" } } }) });
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) });
  },
  OrderHub: { closeGlobalDrawer() { closedDrawers.push(true); } },
  DeskOptions: { openStockChain(sym, opts) { wideChainCalls.push({ sym, opts }); } },
  VoicePTT: { start(opts) { voiceCalls.push(opts); } },
};
ctx.window = ctx;
vm.createContext(ctx);
process.argv.slice(1).forEach((p) => { vm.runInContext(fs.readFileSync(p, "utf8"), ctx); });

(async () => {
  await new Promise((r) => setTimeout(r, 15));
  const otNode = rootEl.children[0];
  // 切到 OPT：即使加载了 IbkrOptionTicket，也必须渲染到期日下拉框并拉小链
  otNode.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "sec", "data-v": "OPT" }) });
  await new Promise((r) => setTimeout(r, 15));
  assert(otNode.innerHTML.includes('data-f="optExpiry"'), "missing optExpiry select when IbkrOptionTicket is loaded");
  assert(otNode.innerHTML.includes('value="20261224"'), "missing second expiry option");
  assert(fetchedUrls.some((u) => u.includes("/api/options/chain?symbol=AAPL")), "did not fetch option chain on OPT switch");

  // 切换到期日 20261224
  const expSel = new FakeEl("select", { "data-f": "optExpiry", value: "20261224" });
  expSel.tagName = "SELECT";
  otNode.dispatchEvent({ type: "change", target: expSel });
  await new Promise((r) => setTimeout(r, 15));
  assert(fetchedUrls.some((u) => u.includes("expiry=20261224")), "changing optExpiry did not reload chain");

  // 展开高低选权：复用 DeskRangePricer（免填行权价 + ot-range-res）
  otNode.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "rangetoggle" }) });
  assert(otNode.innerHTML.includes("免填行权价"), "drawer range calculator did not reuse DeskRangePricer");
  assert(otNode.innerHTML.includes('id="ot-range-res"'), "drawer range host id mismatch");
  assert(!otNode.innerHTML.includes('id="oc-range-res"'), "drawer range conflicted with wide chain id");

  // 点击宽屏期权链：先关闭全局抽屉再跳宽屏链
  otNode.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "openwidechain" }) });
  assert.strictEqual(closedDrawers.length, 1);
  assert.strictEqual(wideChainCalls.length, 1);
  assert.strictEqual(wideChainCalls[0].sym, "AAPL");
  assert.strictEqual(wideChainCalls[0].opts.expiry, "20261224");

  // 点击语音：展开票据内置本机录音语音栏（含 vmic 按钮与口令输入框）
  otNode.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "vtoggle" }) });
  assert(otNode.innerHTML.includes('data-o="vmic"'), "voice bar missing local mic button");
  assert(otNode.innerHTML.includes('data-f="voiceText"'), "voice bar missing text input");
  console.log("TICKET_FLOW_OK");
})();
"""
    proc_ticket = subprocess.run(
        [
            node,
            "-e",
            ticket_script,
            str(STATIC / "order-ticket-opt.js"),
            str(STATIC / "desk-range-pricer.js"),
            str(STATIC / "order-ticket-form.js"),
            str(STATIC / "order-ticket.js"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_ticket.returncode == 0, (proc_ticket.stdout or "") + (proc_ticket.stderr or "")
    assert "TICKET_FLOW_OK" in proc_ticket.stdout


def test_misc_polish_batch_layout_quotes_overview_and_right_pane_context():
    # 1) 顶栏已移除 #acct-head 与残留 #books-top-slot；#vBooks 与 #vList 同构采用 .titlebar > .tl-row + .tb-row
    topbar = HTML.split('<div class="topbar">', 1)[1].split("<header", 1)[0]
    assert 'id="acct-head"' not in HTML
    assert 'id="books-top-slot"' not in topbar
    vbooks = HTML.split('id="vBooks"', 1)[1].split('<div class="shell">', 1)[0]
    assert 'class="tl-row" id="books-top-slot"' in vbooks
    assert 'id="books-title"' in vbooks
    assert 'id="books-q"' in vbooks
    assert 'id="books-cols"' in vbooks and 'id="books-csv"' in vbooks and 'id="books-side-btn"' in vbooks

    # 2) 收起态组合概览样式为严格单行，无 11px/12px 门禁违规
    assert "flex-wrap: nowrap" in DESK_CSS
    assert "font-size: 11px" not in DESK_CSS
    assert "font-size: 12px" not in DESK_CSS
    assert DESK_CSS.count("font-size: 10px") == 1

    # 3) Node vm 实测：#positions 详情实时同步不被 SSE watchlist.rows 冲掉 + mergeStockDetailPayload 不覆盖夜盘价且 change_pct*100 + 概览收起整数无小数 + DeskAI.currentContext 读取右侧详情股
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

// A) DeskDetail.mergeStockDetailPayload: 不覆盖已有夜盘价 + change_pct 乘 100
{
  const w = { window: null, document: { getElementById() { return null; } } };
  w.window = w;
  vm.createContext(w);
  vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), w);
  const quotes = {
    CRWV: { symbol: "CRWV", last: 46.87, chg: -1.07, pct: -2.23, label: "夜盘", stale: false },
    AAPL: { symbol: "AAPL", last: 180.0, chg: 0, pct: 0, label: "收盘", stale: false },
  };
  const ctx = {
    getStockDetails() { return {}; },
    getQuotes() { return quotes; },
    getMetrics() { return {}; },
    onStockMerged() {},
  };
  w.DeskDetail.mergeStockDetailPayload("CRWV", { quote: { last: 47.08, change: -0.86, change_pct: -0.0179, prev_close: 47.94 } }, ctx);
  assert.strictEqual(quotes.CRWV.last, 46.87, "live overnight price should not be overwritten by /api/stock");
  assert.strictEqual(quotes.CRWV.pct, -2.23, "live overnight pct should not be overwritten");
  w.DeskDetail.mergeStockDetailPayload("AAPL", { quote: { last: 182.5, change: 2.5, change_pct: 0.0139, prev_close: 180.0 } }, ctx);
  assert.strictEqual(quotes.AAPL.last, 182.5);
  assert(Math.abs(quotes.AAPL.pct - 1.39) < 1e-6, "change_pct fraction must convert to percentage points, got " + quotes.AAPL.pct);
}

// B) DeskFollow.applyFollowList 在非选股页不调用 syncPresence；DeskBooks 概览收起单行精简且无小数位
{
  let syncCalls = 0;
  const w = {
    window: null,
    document: { getElementById() { return null; }, querySelector() { return null; } },
  };
  w.window = w;
  vm.createContext(w);
  vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), w);
  const state = { symbols: [], rowsMap: {}, loaded: false, ghostOrder: [] };
  w.DeskFollow.applyFollowList(state, ["NVDA"], [{ symbol: "NVDA", name: "英伟达" }], {
    stockSymbol() { return ""; },
    getQuotes() { return {}; },
    isListHash(p) { return p === "picks"; },
    hashPage() { return "positions"; },
    getGroup() { return "关注"; },
    getGridOn() { return false; },
    renderTabs() {},
    renderBody() {},
    syncPresence() { syncCalls += 1; },
  });
  assert.strictEqual(syncCalls, 0, "applyFollowList on #positions must not call syncPresence");
}

// C) DeskBooks 概览精简词条 + 收起整数无小数 + 持仓无交易列 + syncLines 后立刻 pullQuotes
{
  const elements = {};
  const posts = [];
  const quoteUpdates = [];
  function el(id) {
    if (!elements[id]) {
      elements[id] = {
        id, textContent: "", innerHTML: "", value: "", hidden: id === "books-top-slot",
        style: {}, attrs: {}, listeners: {},
        classList: {
          _s: new Set(),
          add(c) { this._s.add(c); },
          remove(c) { this._s.delete(c); },
          contains(c) { return this._s.has(c); },
        },
        addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
        setAttribute(k, v) { this.attrs[k] = String(v); },
        getAttribute(k) { return this.attrs[k] || null; },
      };
    }
    return elements[id];
  }
  el("list-rows-positions").textContent = JSON.stringify([
    { symbol: "CRWV", sec_type: "STK", qty: 600, avg_cost: 50.87, market_price: 47.04, market_value: 28224, unrealized_pnl: -2299.44, unrealized_pnl_pct: -0.0753, daily_pnl: -539.99, daily_pnl_pct: -0.0188, weight_pct: 0.36, display_name: "CoreWeave" }
  ]);
  el("books-pnl-json").textContent = JSON.stringify({
    net_liquidation: 77912.68, daily: -539.99, daily_pct: -0.0188, unrealized: -2299.44, realized: 0, excess_liquidity: 45123.77, init_margin: 12345.67, maint_margin: 10234.56, cushion: 0.58
  });
  ["books-th", "books-tb", "books-title", "books-tabs", "books-q", "pos-overview", "books-cols", "books-csv", "books-side-btn", "books-side", "books-detail-slot", "books-split", "books-top-slot"].forEach(el);
  const w = {
    window: null,
    location: { hash: "#positions" },
    document: { readyState: "complete", hidden: false, getElementById(id) { return elements[id] || null; }, addEventListener() {} },
    navigator: {},
    localStorage: { getItem(k) { return k === "desk.posOvCollapsed" ? "1" : null; }, setItem() {} },
    setTimeout() { return 1; },
    clearTimeout() {},
    setInterval() { return 1; },
    clearInterval() {},
    addEventListener() {},
    AbortController: class { constructor() { this.signal = {}; } abort() {} },
    DeskPanel: {
      mountSharedDetail() {},
      restoreSharedDetail() {},
      updateSharedDetailQuote(sym, q) { quoteUpdates.push({ sym, q }); },
      updateSharedDetailBook() {},
    },
    fetch(url, opts) {
      if (String(url).includes("/api/picks/presence")) {
        posts.push(JSON.parse((opts && opts.body) || "{}"));
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) });
      }
      if (String(url).includes("/api/picks/quotes")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ rows: [{ symbol: "CRWV", last: 46.87, chg: -1.07, pct: -2.23, label: "夜盘" }] }) });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) });
    },
  };
  w.window = w;
  vm.createContext(w);
  vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), w);
  vm.runInContext(fs.readFileSync(process.argv[4].replace("desk-books.js", "desk-ui.js"), "utf8"), w);
  vm.runInContext(fs.readFileSync(process.argv[4].replace("desk-books.js", "desk-books-overview.js"), "utf8"), w);
  vm.runInContext(fs.readFileSync(process.argv[4].replace("desk-books.js", "desk-books-orders.js"), "utf8"), w);
  vm.runInContext(fs.readFileSync(process.argv[4], "utf8"), w);
  w.DeskBooks.open("positions");
  assert.strictEqual(el("books-top-slot").hidden, false, "top slot should be visible on #positions");
  assert.strictEqual(el("books-title").textContent, "持仓");
  const ov = el("pos-overview").innerHTML;
  assert(ov.includes("净值") && ov.includes("当日盈亏") && ov.includes("未实现") && ov.includes("已实现") && ov.includes("距强平"), "overview labels not simplified: " + ov);
  assert(ov.includes("$77,912") && ov.includes("trunc-num") && !ov.includes("$77,912.68</b>"), "collapsed overview should truncate cents with corner dot: " + ov);
  assert(ov.includes("精确值 $77,912.68"), "overview should preserve exact amount in hover data-tip: " + ov);
  assert(el("books-th").innerHTML.includes('data-k="act"') && el("books-th").innerHTML.includes("关注/排序") && !el("books-th").innerHTML.includes("交易") && !el("books-th").innerHTML.replace(/<t[hd] data-k="no"[^>]*>/g, "").includes("stk"), "positions header should have unlocked columns and trailing 关注/排序 column");
  w.DeskBooks.onQuotes({ rows: [{ symbol: "CRWV", last: 46.87, chg: -1.07, pct: -2.23, label: "夜盘" }] });
  assert(el("books-tb").innerHTML.includes("46.87 夜盘"), "positions should render unified session label on 最新价: " + el("books-tb").innerHTML);
  w.DeskBooks.close({ keepLines: false });
  assert.strictEqual(el("books-top-slot").hidden, true, "top slot should hide when leaving books");
}

// D) DeskAI.currentContext 读取 DeskPanel.rightPaneSymbol
{
  const w = {
    window: null,
    location: { hash: "#positions" },
    document: { getElementById() { return null; }, addEventListener() {}, querySelector() { return null; }, readyState: "complete" },
    localStorage: { getItem() { return null; }, setItem() {} },
    DeskPanel: { rightPaneSymbol() { return "CRWV"; } },
  };
  w.window = w;
  vm.createContext(w);
  vm.runInContext(fs.readFileSync(process.argv[5], "utf8"), w);
  const ctx = w.DeskAI.currentContext();
  assert.strictEqual(ctx.page, "positions");
  assert.strictEqual(ctx.symbol, "CRWV");
}

console.log("MISC_POLISH_OK");
"""
    proc = subprocess.run(
        [
            node,
            "-e",
            script,
            str(STATIC / "desk-detail.js"),
            str(STATIC / "desk-follow.js"),
            str(STATIC / "page-lifecycle.js"),
            str(STATIC / "desk-books.js"),
            str(STATIC / "ai-chat.js"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "MISC_POLISH_OK" in proc.stdout


def test_csrf_persistence_auto_refresh_and_ptt_auto_default(tmp_path):
    import os
    from ibkr_engine.order_preview import panel_csrf_token

    # 1) 同一 data_dir 跨新引擎实例持久化同一 CSRF 令牌，权限 0600
    eng1 = SimpleNamespace(cfg=SimpleNamespace(data_dir=tmp_path))
    eng2 = SimpleNamespace(cfg=SimpleNamespace(data_dir=tmp_path))
    t1 = panel_csrf_token(eng1)
    t2 = panel_csrf_token(eng2)
    assert t1 == t2 and len(t1) >= 24
    tok_file = tmp_path / "panel_csrf_token.txt"
    assert tok_file.exists()
    assert (os.stat(tok_file).st_mode & 0o777) == 0o600

    # 2) 前端默认智能路由 + 403 CSRF 自动刷新重试 + PTT 松手填入后回车走 /local-dispatch (allow_cloud_escalate: true)
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const byId = {};
function mk(tag, id) {
  const cls = new Set();
  const el = {
    tagName: tag, id: id || "", hidden: false, value: "", textContent: "", innerHTML: "",
    style: {}, children: [], attrs: {},
    classList: { add(c) { cls.add(c); }, remove(c) { cls.delete(c); }, toggle(c, on) { if (on) cls.add(c); else cls.delete(c); }, contains(c) { return cls.has(c); } },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k] || null; },
    appendChild(ch) { ch.parentNode = this; this.children.push(ch); return ch; },
    removeChild(ch) { this.children = this.children.filter((x) => x !== ch); },
    querySelector(sel) {
      if (sel === ".ai-status") return this._st || (this._st = mk("DIV"));
      if (sel === ".ai-bub") return this._bub || (this._bub = mk("DIV"));
      if (sel === ".ai-cards") return this._cards || (this._cards = mk("DIV"));
      if (sel === "[data-ai-speak]") return this._spk || (this._spk = mk("BUTTON"));
      return null;
    },
    querySelectorAll() { return []; },
    addEventListener() {},
    focus() { this.focused = true; },
    setSelectionRange() {},
    getContext() { return { clearRect() {}, fillRect() {}, fillStyle: "" }; },
  };
  if (id) byId[id] = el;
  return el;
}
["ai-drawer", "ai-mask", "ai-sheet", "ai-log", "ai-q", "ai-send", "ai-model-main", "ai-model-sub", "ai-model-menu", "ai-composer-shell", "ai-composer", "ai-wave-pill", "ai-ptt-wave", "ai-ptt-time", "ai-mic", "ai-attach"].forEach((id) => mk(id === "ai-q" ? "TEXTAREA" : "DIV", id));
byId["ai-mask"].hidden = true;
byId["ai-sheet"].hidden = true;
byId["ai-wave-pill"].hidden = true;

let csrfVal = "stale_csrf_token_old";
const metaEl = {
  getAttribute(k) { return k === "content" ? csrfVal : null; },
  setAttribute(k, v) { if (k === "content") csrfVal = String(v); },
};
const calls = [];
let transcribeCount = 0;
const ls = { "desk.aiProvider": "gemini-4-hydrogen" };
const w = {
  window: null,
  location: { hash: "#positions", host: "127.0.0.1:8787", protocol: "http:" },
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
  DeskPanel: { rightPaneSymbol() { return "CRWV"; } },
  DeskCore: { esc: (v) => String(v == null ? "" : v), pushEsc() {}, popEsc() {} },
  FormData: function () { this.append = () => {}; },
  Blob: function () { this.size = 256; this.type = "audio/webm"; },
  MediaRecorder: function () {
    this.state = "recording";
    this.mimeType = "audio/webm";
    this.start = () => {};
    this.stop = () => { this.state = "inactive"; if (this.onstop) this.onstop(); };
    setTimeout(() => { if (this.ondataavailable) this.ondataavailable({ data: { size: 128 } }); }, 1);
  },
  navigator: { mediaDevices: { getUserMedia: () => Promise.resolve({ getTracks: () => [{ stop() {} }] }) } },
  document: {
    readyState: "complete",
    hidden: false,
    getElementById: (id) => byId[id] || null,
    querySelector: (sel) => sel === 'meta[name="ibkr-csrf"]' ? metaEl : null,
    querySelectorAll: () => [],
    createElement: (tag) => mk(tag),
    addEventListener() {},
  },
  addEventListener() {},
  setTimeout, clearTimeout, setInterval, clearInterval,
  fetch(url, opts) {
    const u = String(url);
    const hdrs = (opts && opts.headers) || {};
    calls.push({ url: u, csrf: hdrs["X-CSRF-Token"] || "", body: opts && typeof opts.body === "string" ? JSON.parse(opts.body) : null });
    if (u.includes("/api/ai/status")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, default_provider: "auto", csrf_token: "fresh_csrf_token_new" }) });
    }
    if (u.includes("/api/voice-order/local-transcribe")) {
      transcribeCount += 1;
      if (transcribeCount === 1) {
        return Promise.resolve({ ok: false, status: 403, json: () => Promise.resolve({ ok: false, message: "CSRF 校验失败，请刷新页面后重试" }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, text: "限价 47 买入 10 股" }) });
    }
    if (u.includes("/api/voice-order/local-dispatch")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, tier: "tier0", status: "order_preview", message: "已弹窗核对 CRWV" }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  },
};
w.window = w;
w.globalThis = w;
vm.createContext(w);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), w);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), w);

async function run() {
  // 旧默认 gemini-4-hydrogen 自动迁移为智能路由 auto（去 Auto 叠词）
  assert.strictEqual(byId["ai-model-main"].textContent, "智能路由");
  assert.strictEqual(byId["ai-model-sub"].textContent, "");
  assert.strictEqual(ls["desk.aiProvider"], "auto");

  // 触发 PTT 录音并松手填入：首请求 403 -> 自动拉 /api/ai/status 刷新 meta -> 重试成功填入
  w.MediaRecorder.isTypeSupported = () => true;
  w.VoicePTT.start({ viaKey: true });
  await new Promise((r) => setTimeout(r, 230));
  w.VoicePTT.finish("paste");
  await new Promise((r) => setTimeout(r, 40));

  assert.strictEqual(csrfVal, "fresh_csrf_token_new", "CSRF meta should auto-refresh on 403");
  assert.strictEqual(transcribeCount, 2, "transcribe should transparently retry once after CSRF refresh");
  assert.strictEqual(byId["ai-q"].value, "限价 47 买入 10 股");

  // 回车发送 -> 在默认智能路由下优先走 /local-dispatch 且 allow_cloud_escalate=true 并携带右侧栏 CRWV
  w.DeskAI.sendPrompt(byId["ai-q"].value, false);
  await new Promise((r) => setTimeout(r, 30));
  const disp = calls.find((c) => c.url.includes("/api/voice-order/local-dispatch"));
  assert(disp, "PTT pasted text on Enter should route to /local-dispatch");
  assert.strictEqual(disp.csrf, "fresh_csrf_token_new");
  assert.strictEqual(disp.body.allow_cloud_escalate, true);
  assert.strictEqual(disp.body.context.symbol, "CRWV");
  console.log("CSRF_AND_PTT_AUTO_OK");
}
run().catch((e) => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "ai-chat.js"), str(STATIC / "voice-ptt.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "CSRF_AND_PTT_AUTO_OK" in proc.stdout
