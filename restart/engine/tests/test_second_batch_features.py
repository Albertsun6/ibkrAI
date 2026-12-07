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
    assert 'id="btn-quick-order"' in HTML
    assert "<span>交易</span>" in HTML
    assert "return openGlobalDrawer(Object.assign({}, spec || {}));" in ORDER_HUB
    assert 'data-book-act="opt"' in DESK_BOOKS
    assert 'data-picks-trade="opt"' in DESK_PICKS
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
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), ctx);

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
assert(badge.includes("+$1,705.00"), badge);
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
    assert "desk-range-pricer.js" in (WEB / "templates" / "order_ticket.html").read_text(encoding="utf-8")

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
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), ctx);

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

  // 点击语音：关闭全局抽屉并调用 VoicePTT.start
  otNode.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "vtoggle" }) });
  assert.strictEqual(closedDrawers.length, 2);
  assert.strictEqual(voiceCalls.length, 1);
  assert.strictEqual(voiceCalls[0].viaKey, false);
  assert.strictEqual(voiceCalls[0].symbol, "AAPL");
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
            str(STATIC / "order-ticket.js"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_ticket.returncode == 0, (proc_ticket.stdout or "") + (proc_ticket.stderr or "")
    assert "TICKET_FLOW_OK" in proc_ticket.stdout
