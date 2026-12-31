"""v6 交易票据精简改造、全局参数门禁、试算/确认分流与状态页预设迁移回归测试。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.models import Position
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def test_backend_v6_ioc_close_outside_rth_oca_buffer_and_available_funds(engine, fake):
    """后端硬门禁：IOC 互斥组合拦截、平仓保留盘外、OCA 双边 sl_lmt 方向校验与 AvailableFunds 透传。"""
    fake._positions = [Position("AAPL", 265598, qty=100.0, avg_cost=175.0, market_price=190.0)]
    fake._account_extra = {"AvailableFunds": 38600.0, "BuyingPower": 180000.0}
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})

    ctx = client.get("/api/order-ticket/context?symbol=AAPL")
    assert ctx.status_code == 200
    assert ctx.json()["available_funds"] == 38600.0

    # 1) IOC 与盘外/触发单/括号单/条件单均强拦截
    for bad_payload in (
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "intent": "open", "qty": 10, "order_type": "LMT", "limit_price": 180.0, "tif": "IOC", "outside_rth": True},
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "intent": "open", "qty": 10, "order_type": "STP LMT", "stop_price": 185.0, "limit_price": 186.0, "tif": "IOC"},
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "intent": "open", "qty": 10, "order_type": "LMT", "limit_price": 180.0, "tif": "IOC", "take_profit": True, "take_profit_price": 200.0},
        {"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "intent": "open", "qty": 10, "order_type": "LMT", "limit_price": 180.0, "tif": "IOC", "conditions": [{"k": "px", "op": "ge", "v": 181.0}]},
    ):
        resp = client.post("/api/order-ticket/preview", json=bad_payload)
        assert resp.status_code == 400 or resp.json().get("ok") is False, f"应拦截非法 IOC 组合: {bad_payload}"

    # 2) 平仓正股 LMT 允许保留 outside_rth=True（不再被静默重置为 False）
    close_r = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "close",
            "qty": 10,
            "order_type": "LMT",
            "limit_price": 195.0,
            "tif": "DAY",
            "outside_rth": True,
        },
    )
    assert close_r.status_code == 200, close_r.text
    close_body = close_r.json()
    assert close_body["ok"] is True
    assert close_body["canonical_payload"]["outside_rth"] is True

    # 3) 双边 OCA stop_loss_limit 方向防护（多头平仓买入/卖出 & 空头买入平仓）
    bad_long_sl = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "oca_tp_sl",
            "qty": 10,
            "order_type": "OCA",
            "tif": "GTC",
            "take_profit": True,
            "take_profit_price": 210.0,
            "stop_loss": True,
            "stop_loss_price": 170.0,
            "stop_loss_limit": 175.0,
        },
    )
    assert bad_long_sl.status_code == 400 or bad_long_sl.json().get("ok") is False

    bad_short_sl = client.post(
        "/api/order-ticket/preview",
        json={
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "BUY",
            "intent": "oca_tp_sl",
            "qty": 10,
            "order_type": "OCA",
            "tif": "GTC",
            "take_profit": True,
            "take_profit_price": 170.0,
            "stop_loss": True,
            "stop_loss_price": 200.0,
            "stop_loss_limit": 195.0,
        },
    )
    assert bad_short_sl.status_code == 400 or bad_short_sl.json().get("ok") is False


def test_dashboard_status_presets_migration_and_cache_bust(engine):
    """#page-status 承载交易默认预设卡片，ticket 去掉齿轮，order-ticket-opt.js 带版本参数。"""
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    html = client.get("/").text
    assert 'id="order-presets-box"' in html
    assert 'id="preset-save-btn"' in html
    assert 'id="preset-reset-btn"' in html
    assert "presetstoggle" not in html
    assert re.search(r'order-ticket-opt\.js\?v=[^"\']+', html), "order-ticket-opt.js 须带 ?v= 版本参数"


_VM_DOM = r"""
class FakeList {
  constructor(el) { this.el = el; this._set = new Set(); }
  _sync(str) { this._set = new Set(String(str || "").split(/\s+/).filter(Boolean)); }
  add(...names) { names.forEach((n) => this._set.add(n)); this.el._className = [...this._set].join(" "); }
  remove(...names) { names.forEach((n) => this._set.delete(n)); this.el._className = [...this._set].join(" "); }
  toggle(n, f) { const on = f !== undefined ? !!f : !this._set.has(n); on ? this._set.add(n) : this._set.delete(n); this.el._className = [...this._set].join(" "); }
  contains(n) { return this._set.has(n); }
}
function parseAttrs(s) {
  const m = new Map();
  s.replace(/([a-zA-Z0-9_:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g, (_, k, a, b, c) => {
    m.set(k, a ?? b ?? c ?? "");
  });
  return m;
}
function toCamel(k) { return k.replace(/-([a-z])/g, (_, c) => c.toUpperCase()); }
class Node {
  constructor(tag) {
    this.tagName = String(tag || "DIV").toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attrs = new Map();
    this.listeners = {};
    this._className = "";
    this.classList = new FakeList(this);
    this._data = {};
    this.dataset = new Proxy(this._data, {
      get: (t, p) => t[p],
      set: (t, p, v) => { t[p] = String(v); return true; },
    });
    this.style = {};
    this.id = "";
    this.type = "";
    this.value = "";
    this.disabled = false;
    this.checked = false;
    this.selected = false;
    this._text = "";
  }
  get className() { return this._className; }
  set className(v) { this._className = String(v || ""); this.classList._sync(v); }
  get options() {
    const out = [];
    const walk = (n) => {
      for (const ch of n.children) {
        if (ch.tagName === "OPTION") out.push(ch);
        else walk(ch);
      }
    };
    walk(this);
    return out;
  }
  get textContent() { return this._text || this.children.map((c) => c.textContent).join(""); }
  set textContent(v) { this._text = String(v ?? ""); this.children = []; }
  get innerHTML() { return this._rawHtml || this.textContent; }
  set innerHTML(html) {
    this._rawHtml = String(html || "");
    this.children = [];
    this._text = "";
    const tokRe = /<!--[\s\S]*?-->|<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)([^>]*)>|([^<]+)/g;
    const stack = [this];
    const voidTags = new Set(["INPUT", "BR", "HR"]);
    let m;
    while ((m = tokRe.exec(this._rawHtml)) !== null) {
      if (m[0].startsWith("<!--")) continue;
      if (m[1]) {
        if (stack.length > 1) stack.pop();
      } else if (m[2]) {
        const el = new Node(m[2]);
        const am = parseAttrs(m[3] || "");
        for (const [k, v] of am.entries()) {
          el.attrs.set(k, v);
          if (k === "class") el.className = v;
          else if (k === "id") el.id = v;
          else if (k === "type") el.type = v;
          else if (k === "value") el.value = v;
          else if (k === "disabled") el.disabled = true;
          else if (k === "checked") el.checked = true;
          else if (k === "selected") { el.selected = true; }
          else if (k.startsWith("data-")) el._data[toCamel(k.slice(5))] = v;
        }
        const cur = stack[stack.length - 1];
        cur.appendChild(el);
        if (el.tagName === "OPTION" && el.selected) {
          let p = el.parentNode;
          while (p && p.tagName !== "SELECT") p = p.parentNode;
          if (p) p.value = el.attrs.has("value") ? el.attrs.get("value") : el.textContent;
        }
        if (!voidTags.has(el.tagName)) stack.push(el);
      } else if (m[4]) {
        const cur = stack[stack.length - 1];
        cur._text += m[4];
        if (cur.tagName === "OPTION" && !cur.attrs.has("value")) cur.value = cur._text;
        if (cur.tagName === "OPTION" && cur.selected) {
          let p = cur.parentNode;
          while (p && p.tagName !== "SELECT") p = p.parentNode;
          if (p) p.value = cur.attrs.has("value") ? cur.attrs.get("value") : cur._text;
        }
      }
    }
  }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); return c; }
  setAttribute(k, v) {
    this.attrs.set(k, String(v));
    if (k === "id") this.id = String(v);
    if (k === "class") this.className = String(v);
    if (k.startsWith("data-")) this._data[toCamel(k.slice(5))] = String(v);
  }
  getAttribute(k) { return this.attrs.has(k) ? this.attrs.get(k) : null; }
  addEventListener(type, fn) { (this.listeners[type] || (this.listeners[type] = [])).push(fn); }
  removeEventListener(type, fn) {
    const arr = this.listeners[type] || [];
    const idx = arr.indexOf(fn);
    if (idx >= 0) arr.splice(idx, 1);
  }
  dispatchEvent(e) {
    e.target = e.target || this;
    let cur = this;
    while (cur) {
      if (typeof cur["on" + e.type] === "function") cur["on" + e.type](e);
      for (const fn of cur.listeners[e.type] || []) fn(e);
      if (!e.bubbles) break;
      cur = cur.parentNode;
    }
    return true;
  }
  click() { this.dispatchEvent({ type: "click", bubbles: true, detail: 1, preventDefault() {}, stopPropagation() {} }); }
  focus() {}
  _matchSingle(part) {
    const m = part.match(/^([a-z0-9]+)?((?:\.[a-zA-Z0-9_-]+|#[a-zA-Z0-9_-]+|\[[^\]]+\])*)$/i);
    if (!m) return false;
    if (m[1] && this.tagName !== m[1].toUpperCase()) return false;
    let ok = true;
    (m[2] || "").replace(/(\.[a-zA-Z0-9_-]+|#[a-zA-Z0-9_-]+|\[[^\]]+\])/g, (tok) => {
      if (tok.startsWith(".")) { if (!this.classList.contains(tok.slice(1))) ok = false; }
      else if (tok.startsWith("#")) { if (this.id !== tok.slice(1)) ok = false; }
      else {
        const am = tok.slice(1, -1).match(/^([a-zA-Z0-9_-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]*)))?$/);
        if (!am) ok = false;
        else {
          const k = am[1], want = am[2] ?? am[3] ?? am[4];
          const has = this.attrs.has(k) || (k.startsWith("data-") && toCamel(k.slice(5)) in this._data);
          const actual = k.startsWith("data-") ? this._data[toCamel(k.slice(5))] : this.attrs.get(k);
          if (!has || (want !== undefined && actual !== want)) ok = false;
        }
      }
    });
    return ok;
  }
  _match(sel) {
    for (const part of String(sel).split(",").map((s) => s.trim())) {
      const chain = part.split(/\s+/).filter(Boolean);
      if (!chain.length || !this._matchSingle(chain[chain.length - 1])) continue;
      let cur = this.parentNode, idx = chain.length - 2;
      while (idx >= 0 && cur) {
        if (cur._matchSingle && cur._matchSingle(chain[idx])) idx -= 1;
        cur = cur.parentNode;
      }
      if (idx < 0) return true;
    }
    return false;
  }
  closest(sel) { let c = this; while (c) { if (c._match && c._match(sel)) return c; c = c.parentNode; } return null; }
  querySelectorAll(sel) {
    const out = [];
    const walk = (n) => { for (const ch of n.children) { if (ch._match(sel)) out.push(ch); walk(ch); } };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}
const document = {
  readyState: "complete",
  body: new Node("body"),
  listeners: {},
  createElement: (t) => new Node(t),
  getElementById: (id) => document.body.querySelector("#" + id),
  querySelector: (s) => document.body.querySelector(s),
  querySelectorAll: (s) => document.body.querySelectorAll(s),
  addEventListener(t, fn) { (this.listeners[t] || (this.listeners[t] = [])).push(fn); },
  removeEventListener() {},
};
global.document = document;
global.window = global;
"""


def test_ticket_v6_ui_interactions_and_trial_submit_separation(tmp_path):
    """Node VM 完整验证 v6 布局顺序、单点平仓、TIF 全时段互斥、试算/确认分流与 liveQuote 截断保护。"""
    node = shutil.which("node")
    assert node
    bundle = "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js", "order-modal.js", "order-hub.js", "order-ticket-form.js", "order-ticket.js")
    )
    js = _VM_DOM + r"""
const calls = [];
let ctxState = {
  name: "SanDisk", last: 87.87, bid: 87.85, ask: 87.90, chg: -1.73, pct: -1.93,
  position: { qty: 600, avg: 97.17, pnl: -5580, sec_type: "STK", multiplier: 1 },
  trading_enabled: true, readonly: false, can_transmit: true,
  account_mode: "live", account_mode_zh: "实盘", paper_account_error: "",
  net_liquidation: 120000, excess_liquidity: 1964.2, buying_power: 180000, available_funds: 4120.8,
  types: [
    { code: "LMT", label: "限价", enabled: true },
    { code: "STP", label: "止损市价", enabled: true },
    { code: "STP LMT", label: "止损限价", enabled: true },
    { code: "OCA", label: "止盈止损", enabled: true },
  ],
  tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }, { id: "IOC", enabled: true }],
};
global.fetch = (url, opts) => {
  const u = String(url);
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  calls.push({ u, body });
  if (u.indexOf("/api/order-ticket/context") >= 0) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(ctxState) });
  }
  if (u.indexOf("/api/order-ticket/presets") >= 0) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, presets: { STK: { default_qty: 100, order_type: "LMT", tif: "GTC", outside_rth: true, use_price_mgmt_algo: true }, OPT: { default_qty: 1, order_type: "LMT", tif: "GTC", outside_rth: false, price_mode: "mid", use_price_mgmt_algo: true } } }) });
  }
  if (u.indexOf("/api/order-ticket/preview-record/") >= 0) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, preview_id: "prv_ro", readonly: false, can_transmit: false, account_mode: "live", account_mode_zh: "实盘", paper_account_error: "", sheet: { side: "BUY", rows: [["标的", "SNDK"]] }, canonical_payload: { symbol: "SNDK" } }) });
  }
  if (u.indexOf("/api/order-ticket/whatif") >= 0) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, margin_states: { init_margin: { before: "$0", change: "+$100", after: "$100" }, maint_margin: { before: "$0", change: "+$90", after: "$90" }, equity_with_loan: { before: "$120k", change: "0", after: "$120k" }, commission: "$1.00" }, warnings: [] }) });
  }
  if (u.indexOf("/api/order-ticket/preview") >= 0) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, preview_id: "prv_v6_1", sheet: { side: (body && body.side) || "BUY", rows: [["标的", "SNDK"], ["数量", String((body && body.qty) || 100)]] }, canonical_payload: body || {} }) });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
};
const root = document.createElement("div");
root.dataset.symbol = "SNDK";
root.attrs.set("data-order-ticket", "");
document.body.appendChild(root);
""" + bundle + r"""
const tick = () => new Promise((r) => setTimeout(r, 0));
const q = (s) => document.querySelector(s);
const qa = (s) => document.querySelectorAll(s);
(async () => {
  await tick(); await tick();
  // 1) 无 live 红标、无齿轮、正股隐藏区间选权、持仓摘要在买卖上方
  const hasLivePill = !!q(".otbar .otenv.live");
  const hasGear = !!q("[data-o='presetstoggle']");
  const stkHasRange = !!q("[data-o='rangetoggle']");
  const htmlStr = q(".ot").innerHTML;
  const posBeforeTrade = htmlStr.indexOf('class="otpos"') < htmlStr.indexOf('class="trade');

  // 2) 选中买入 -> 输入 qty=5 + blur change -> 单次点击平仓立即变为 600 且切换为卖
  q("[data-o='side'][data-v='buy']").click();
  const tifDefault = q("[data-f='tif']").value + (q("[data-f='sess']").value === "extended" ? "_EXT" : "_RTH");
  const qtyIn = q("input[data-f='qty']");
  qtyIn.value = "5";
  qtyIn.dispatchEvent({ type: "input", bubbles: true, target: qtyIn });
  qtyIn.dispatchEvent({ type: "change", bubbles: true, target: qtyIn });
  q("[data-o='close']").click();
  const afterCloseQty = q("input[data-f='qty']").value;
  const afterCloseSide = root._orderTicket.getState().side;
  const hasModeBanner = !!q(".otmode");

  // 3) 止盈止损在卖出关闭方向切换 OCA 且支持保护限价编辑与清空 conds
  q("[data-o='side'][data-v='sell']").click();
  const closeHtml = q(".ot").innerHTML;
  const attAfterTif = closeHtml.indexOf('ot-att-bar') > 0 && closeHtml.indexOf('data-f="tif"') > 0 && closeHtml.indexOf('ot-att-bar') > closeHtml.indexOf('data-f="tif"');
  q("[data-o='tpslToggle']").click();
  const ocaEntered = root._orderTicket.getState().type === "OCA";
  q("[data-o='togglesllmt']").click();
  q("[data-o='slbuf'][data-v='1']").click();
  const slLmtBufEdited = root._orderTicket.getState().slLmt < root._orderTicket.getState().slPx;

  // 4) 切回买入 -> 试算弹窗无提交按钮，提交弹窗有确认提交
  q("[data-o='side'][data-v='buy']").click();
  q("[data-o='tpslToggle']").click();
  const bracketBufferSet = root._orderTicket.getState().slLmt < root._orderTicket.getState().slPx;
  const submitLabel = q("[data-o='submit']").textContent;
  const previewLabel = q("[data-o='preview']").textContent;
  q("[data-o='preview']").click();
  await tick(); await tick();
  const trialTitle = q("#otMask .otdh span").textContent;
  const trialHasOk = !!q("#otMask [data-m='ok']");
  const eqLoanChanged = q("#otWhatIfVal").innerHTML.indexOf("含贷权益") >= 0 && q("#otWhatIfVal").innerHTML.indexOf("净清算/含贷资产") < 0;
  q("#otMask [data-m='no']").click();
  await tick();

  q("[data-o='submit']").click();
  await tick(); await tick();
  const submitModalTitle = q("#otMask [data-m='ok']").textContent;
  const submitHasOk = !!q("#otMask [data-m='ok']");
  q("#otMask [data-m='no']").click();
  await tick();

  // 5) patchLiveQuoteDom 保持 trunc-num 截断节点结构（4,120.80 / 878.70 均带截断微圆点）
  const bpHasTrunc = !!q(".otfoot-r .trunc-num");
  const patchTotKeepTrunc = (() => {
    window.IbkrOptionTicket.patchLiveQuoteDom(q(".ot"), Object.assign(root._orderTicket.getState(), { last: 87.87, lmt: 87.87, qty: 10 }), (v) => Number(v).toFixed(2), (v) => v > 0 ? "up" : "", (v) => Number(v).toFixed(2), () => 87.87, (amt, s, suf) => window.DeskCore.fmtTruncMoneyHtml(amt, { trunc: true, signed: !!s, suffix: suf || "", tipPrefix: "精确值 " }));
    const tn = q("[data-d='tot'] .trunc-num");
    return !!(tn && tn.getAttribute("data-tip") && tn.getAttribute("data-tip").indexOf("878.70") >= 0);
  })();

  // 6) 期权下展示区间选权，正股禁止勾选但关闭 trading_enabled 时禁用试算且 modal 跳过 whatif
  q("[data-o='sec'][data-v='OPT']").click();
  await tick(); await tick();
  const optHasRange = !!q("[data-o='rangetoggle']");
  const callsBeforeRo = calls.length;
  window.OrderHub.openPreview({ previewId: "prv_ro" });
  await tick(); await tick();
  const roWhatifCount = calls.slice(callsBeforeRo).filter((c) => c.u.indexOf("/whatif") >= 0).length;
  const roOkDisabled = !!q("#otMask [data-m='ok']").disabled;
  q("#otMask [data-m='no']").click();

  ctxState = Object.assign({}, ctxState, { trading_enabled: false, readonly: true });
  q("[data-o='sec'][data-v='STK']").click();
  await tick(); await tick();
  const noAmberBanner = q(".ot").innerHTML.indexOf("交易开关未打开") < 0;
  const previewDisabledOnRo = !!q("[data-o='preview']").disabled;

  process.stdout.write(JSON.stringify({
    hasLivePill, hasGear, stkHasRange, posBeforeTrade, tifDefault,
    afterCloseQty, afterCloseSide, hasModeBanner, attAfterTif,
    ocaEntered, slLmtBufEdited, bracketBufferSet, submitLabel, previewLabel,
    trialTitle, trialHasOk, eqLoanChanged, submitModalTitle, submitHasOk,
    bpHasTrunc, patchTotKeepTrunc,
    optHasRange, roWhatifCount, roOkDisabled, noAmberBanner, previewDisabledOnRo,
  }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    script = tmp_path / "ticket_v6_test.js"
    script.write_text(js, encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    out = json.loads(proc.stdout)
    assert out == {
        "hasLivePill": False,
        "hasGear": False,
        "stkHasRange": False,
        "posBeforeTrade": True,
        "tifDefault": "GTC_EXT",
        "afterCloseQty": "600",
        "afterCloseSide": "sell",
        "hasModeBanner": False,
        "attAfterTif": True,
        "ocaEntered": True,
        "slLmtBufEdited": True,
        "bracketBufferSet": True,
        "submitLabel": "提交",
        "previewLabel": "试算",
        "trialTitle": "保证金与佣金试算（不发单）",
        "trialHasOk": False,
        "eqLoanChanged": True,
        "submitModalTitle": "确认买入",
        "submitHasOk": True,
        "bpHasTrunc": True,
        "patchTotKeepTrunc": True,
        "optHasRange": True,
        "roWhatifCount": 0,
        "roOkDisabled": True,
        "noAmberBanner": True,
        "previewDisabledOnRo": True,
    }
