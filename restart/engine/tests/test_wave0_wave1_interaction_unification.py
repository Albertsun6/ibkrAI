"""Wave 0 (11 项 P0 缺陷修复) 与 Wave 1 (无遮挡 InspectorDock 与票据收敛) 自动化回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
TEMPLATES = WEB / "templates"


def test_wave0_static_contracts_and_cache_busting():
    html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    for js_name in ("theme.js", "fill-notices.js", "desk-longbridge.js", "desk.js", "desk-inspector.js"):
        assert f"/static/{js_name}?v={{{{ asset_v() }}}}" in html, f"缺少缓存版本号: {js_name}"
    assert "beforeinput" not in (STATIC / "desk-nav.js").read_text(encoding="utf-8")
    assert ".desk-body .banners { display: none !important; }" not in (STATIC / "desk.css").read_text(encoding="utf-8")
    assert ".desk-body .banners:empty { display: none; }" in (STATIC / "desk.css").read_text(encoding="utf-8")
    v7 = (STATIC / "order-ticket-v7.js").read_text(encoding="utf-8")
    for dup in ("当日 DAY", "撤前 GTC", "指定 GTD", "即成 IOC", "function slLmtInlineHtml", "function optionBoxHtml"):
        assert dup not in v7, f"order-ticket-v7.js 仍残留冗余: {dup}"
    assert 'data-st' in (STATIC / "desk-options.js").read_text(encoding="utf-8")
    assert 'data-stab' not in (STATIC / "desk-options.js").read_text(encoding="utf-8")


def test_wave0_voice_option_space_and_reading_page_guard():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const docListeners = {};
const bodyClasses = new Set();
const makeEl = (tag) => ({
  tagName: tag, hidden: true, value: "",
  classList: { contains: () => false, add() {}, remove() {}, toggle() {} },
  getAttribute: () => null, closest: () => null, focus() {},
});
const ctx = {
  window: {},
  document: {
    readyState: "complete",
    body: { classList: { contains: (c) => bodyClasses.has(c) } },
    getElementById: () => makeEl("DIV"),
    querySelector: () => null,
    addEventListener(type, fn) { (docListeners[type] = docListeners[type] || []).push(fn); },
  },
  navigator: { mediaDevices: { getUserMedia: () => new Promise(() => {}) } },
  MediaRecorder: function () {},
  localStorage: { getItem: () => null, setItem() {} },
  setTimeout, clearTimeout, setInterval, clearInterval, Date, Math, JSON, String, Number, Array, Object, Promise,
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

// 1) Option+Space (macOS produces U+00A0 with code Space & altKey true) must trigger & preventDefault
let prevented = false;
const optEv = { code: "Space", key: "\u00a0", altKey: true, ctrlKey: false, metaKey: false, shiftKey: false, isComposing: false, target: makeEl("TEXTAREA"), preventDefault() { prevented = true; } };
if (!ctx.VoicePTT.canTriggerOptionSpace(optEv)) throw new Error("Option+Space did not trigger");
(docListeners.keydown || []).forEach((fn) => fn(optEv));
if (!prevented || !ctx.VoicePTT.isActive()) throw new Error("Option+Space did not preventDefault or start recording");
ctx.VoicePTT.finish("cancel");

// 2) Bare Space on desk-legacy reading page must NOT trigger
bodyClasses.add("desk-legacy");
const bareEv = { code: "Space", key: " ", altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, isComposing: false, target: makeEl("DIV") };
if (ctx.VoicePTT.canTriggerSpaceKey(bareEv)) throw new Error("Bare Space triggered on desk-legacy reading page");

// 3) Bare Space on desktop canvas DIV still allowed (ADR-0009 compat)
bodyClasses.delete("desk-legacy");
if (!ctx.VoicePTT.canTriggerSpaceKey(bareEv)) throw new Error("Bare Space blocked on desktop canvas DIV");

// 4) 弹窗开着、焦点在空白处：空格不录音
ctx.document.querySelector = (sel) => (/dui-modal-mask|dialog\[open\]/.test(sel) ? {} : null);
if (ctx.VoicePTT.canTriggerSpaceKey(bareEv)) throw new Error("Bare Space triggered behind an open dialog");
console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC / "voice-ptt.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_wave0_cmd_keyboard_isolation_origin_back_and_ledger_nav():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
let curHash = "#positions";
const ctx = {
  window: { location: { get hash() { return curHash; }, set hash(v) { curHash = v.startsWith("#") ? v : "#" + v; } } },
  location: null,
  document: { getElementById: () => null, querySelector: () => null, addEventListener() {} },
  localStorage: { getItem: () => null, setItem() {} },
  String, Number, Array, Object, Math, JSON, Date, RegExp, encodeURIComponent,
};
ctx.location = ctx.window.location;
ctx.window.document = ctx.document;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

let opened = "";
let selected = "NVDA";
const bridge = {
  getCmd: () => ({ open: false, idx: 0, list: [] }),
  hashPage: () => curHash.replace(/^#/, "").split("/")[0],
  isListHash: (id) => id === "picks" || id === "desk",
  stockSymbol: () => (curHash.startsWith("#stock/") ? curHash.slice(7) : ""),
  getOriginHash: () => "positions",
  visibleRows: () => [{ symbol: "NVDA" }, { symbol: "AAPL" }],
  getSelected: () => selected,
  setSelected: (s) => { selected = s; },
  select: (s) => { selected = s; },
  openListedStock: (s) => { opened = s; },
  renderBody() {}, renderDetail() {}, openCmd() {}, closeCmd() {},
};

// On #positions, ArrowDown & Enter must NOT leak to picks list
ctx.window.DeskCmd.onKey({ key: "ArrowDown", target: { tagName: "DIV" }, preventDefault() {} }, bridge);
ctx.window.DeskCmd.onKey({ key: "Enter", target: { tagName: "DIV" }, preventDefault() {} }, bridge);
if (selected !== "NVDA" || opened !== "") throw new Error("Cross-page keyboard leak on #positions: " + selected + "/" + opened);

// On #stock/NVDA, Escape must return to originHash (#positions)
curHash = "#stock/NVDA";
ctx.window.DeskCmd.onKey({ key: "Escape", target: { tagName: "DIV" }, preventDefault() {} }, bridge);
if (curHash !== "#positions") throw new Error("Expected Escape to return to #positions, got " + curHash);

// 弹窗开着：按字母、上下键、Esc 都不动后面的页面
curHash = "#stock/NVDA";
ctx.document.querySelector = (sel) => (/dui-modal-mask|dialog\[open\]/.test(sel) ? {} : null);
["a", "ArrowDown", "Escape"].forEach((key) => {
  ctx.window.DeskCmd.onKey({ key, target: { tagName: "DIV" }, preventDefault() { throw new Error(key + " leaked behind an open dialog"); } }, bridge);
});
if (curHash !== "#stock/NVDA") throw new Error("Escape left the page behind an open dialog");
ctx.document.querySelector = () => null;
curHash = "#positions";

// LedgerPage nav tab toggles #history-panel
const histPanel = { hidden: false };
let hostClick = null;
const host = {
  innerHTML: "",
  addEventListener(n, fn) { if (n === "click") hostClick = fn; },
  querySelector: () => null,
};
const lCtx = {
  window: { addEventListener() {}, location: { hash: "#returns" } },
  location: { hash: "#returns" },
  localStorage: { getItem: () => null, setItem() {} },
  document: {
    readyState: "complete",
    getElementById: (id) => id === "ledger-root" ? host : (id === "history-panel" ? histPanel : null),
    addEventListener() {},
  },
  fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, config: {}, traders: {}, summary: {}, open_lots: [], fills: [], by_symbol: [] }) }),
  setTimeout, clearTimeout, Promise, Number, String, Object, Math, Date, JSON, isFinite, encodeURIComponent,
};
lCtx.window.document = lCtx.document;
vm.createContext(lCtx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), lCtx);
if (!lCtx.window.LedgerBoard || typeof lCtx.window.LedgerBoard.load !== "function") {
  throw new Error("Missing LedgerBoard compatibility alias");
}
setTimeout(() => {
  if (!histPanel.hidden) throw new Error("history-panel should be hidden on default pnl tab");
  hostClick({ target: { closest: (sel) => sel === "[data-lg-tab]" ? { getAttribute: () => "nav" } : null }, stopPropagation() {} });
  if (histPanel.hidden !== false) throw new Error("history-panel did not unhide on nav tab");
  console.log("ok");
}, 30);
"""
    proc = subprocess.run([node, "-e", script, str(STATIC / "desk-cmd.js"), str(STATIC / "ledger.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_wave1_inspector_dock_stale_preview_guard_amend_diff_and_manual_cancel():
    node = shutil.which("node")
    assert node
    from test_order_ticket_v6_redesign import _VM_DOM

    script = _VM_DOM + "\n" + "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "desk-inspector.js", "order-hub.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js", "order-ticket-form.js", "order-ticket.js", "desk-analysis.js")
    ) + r"""
(async () => {
  // 1) Setup #vList.on + #detail for InspectorDock in-place ticket mounting
  const vList = document.createElement("section");
  vList.id = "vList";
  vList.classList.add("on");
  const detail = document.createElement("aside");
  detail.id = "detail";
  detail.classList.add("on");
  const dh = document.createElement("div");
  dh.className = "dh";
  dh.id = "desk-detail-head";
  dh.innerHTML = window.DeskInspector.headerFooterHtml({ bid: 142.80, ask: 142.85, bid_size: 200, ask_size: 150 }, "quote");
  detail.appendChild(dh);
  vList.appendChild(detail);
  document.body.appendChild(vList);

  let modalOpenedFor = [];
  window.OrderModal = {
    openPreview(opts) { modalOpenedFor.push(opts && opts.payload && opts.payload.symbol); },
    openCancel(opts) { modalOpenedFor.push({ cancel: opts }); },
  };

  const previewResolvers = {};
  global.fetch = (url, opts) => {
    const u = String(url || "");
    if (u.includes("/api/order-ticket/context")) {
      const m = u.match(/symbol=([^&]+)/);
      const sym = m ? decodeURIComponent(m[1]) : "AAPL";
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({ ok: true, symbol: sym, last: 150, bid: 149.9, ask: 150.1, presets: { STK: { default_qty: 100 } }, open_orders: [] }),
      });
    }
    if (u.includes("/api/order-ticket/preview")) {
      const body = JSON.parse((opts && opts.body) || "{}");
      return new Promise((resolve) => { previewResolvers[body.symbol] = resolve; });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };

  // Open docked ticket on AAPL (must NOT open #global-order-drawer)
  const ctrl = window.OrderHub.openGlobalDrawer({ symbol: "AAPL", secType: "STK", action: "buy" });
  if (!ctrl) throw new Error("Docked ticket controller missing");
  if (!detail.classList.contains("is-ticket-mode")) throw new Error("detail did not enter is-ticket-mode");
  const floatDrawer = document.getElementById("global-order-drawer");
  if (floatDrawer && floatDrawer.classList.contains("on")) throw new Error("floating drawer should not open when dockable");
  if (!dh.innerHTML.includes("卖价") || !dh.innerHTML.includes("买价") || !dh.innerHTML.includes("142.80")) throw new Error("BBO strip missing");
  if (dh.innerHTML.includes("行情·盘口") || dh.innerHTML.includes("交易票据")) throw new Error("Old tab labels still present");

  // 2) Codex A->B stale preview discard test: submit AAPL -> switch to NVDA -> resolve late AAPL preview
  await new Promise((r) => setTimeout(r, 10));
  const submitBtn = detail.querySelector('[data-o="submit"]');
  if (submitBtn) submitBtn.click();
  await new Promise((r) => setTimeout(r, 5));
  window.DeskInspector.syncActiveSymbol("NVDA");
  if (previewResolvers.AAPL) {
    previewResolvers.AAPL({
      ok: true, status: 200,
      json: () => Promise.resolve({ ok: true, preview_id: "p_stale", sheet: { symbol: "AAPL", rows: [] }, canonical_payload: { symbol: "AAPL" } }),
    });
  }
  await new Promise((r) => setTimeout(r, 15));
  if (modalOpenedFor.includes("AAPL")) throw new Error("Stale AAPL preview opened modal after switching to NVDA!");

  // 3) Close docked ticket returns cleanly to quote mode
  window.DeskInspector.closeDockedTicket();
  if (detail.classList.contains("is-ticket-mode")) throw new Error("closeDockedTicket failed");

  // 4) OrderModal amend live diff + L1 cross-spread warning
  const fakeModal = document.createElement("div");
  fakeModal.innerHTML = '<div class="ot-amend-box"><input id="omAmendLmt" value="151.00"></div>';
  window.DeskInspector.bindAmendDiffAndSpread(fakeModal, { symbol: "AAPL", side: "BUY", limitPrice: 149.00, secType: "STK" });
  await new Promise((r) => setTimeout(r, 15));
  const diffTxt = fakeModal.querySelector("#omAmendLiveDiff").textContent;
  if (!diffTxt.includes("149.00 → 151.00") || !diffTxt.includes("穿过卖一")) {
    throw new Error("Missing amend diff or cross-spread warning: " + diffTxt);
  }

  // 5) DeskAnalysis #b-panel supports clientId=0 manual order cancel (order_id=0, perm_id=9901)
  const bTabs = document.createElement("div"); bTabs.id = "b-tabs";
  const bPanel = document.createElement("div"); bPanel.id = "b-panel";
  document.body.appendChild(bTabs); document.body.appendChild(bPanel);
  window.DeskPanel = {
    latestSnapshot: () => ({
      open_orders: [{ symbol: "NVDA", manual: true, client_id: 0, ib_order_id: 0, perm_id: 9901, side: "SELL", qty: 50, order_type: "LMT", limit_price: 155, status: "Submitted" }],
      executions_today: [],
    }),
  };
  window.DeskAnalysis.paintBottom("NVDA", { getBTab: () => "当前挂单" });
  if (!bPanel.innerHTML.includes('data-bact="cancel-order"') || !bPanel.innerHTML.includes('data-perm-id="9901"')) {
    throw new Error("#b-panel did not render cancel button for clientId=0 manual order: " + bPanel.innerHTML);
  }
  const cBtn = bPanel.querySelector('[data-bact="cancel-order"]');
  window.DeskAnalysis.handleBottomAction(cBtn, { getBTab: () => "当前挂单" });
  const lastCancel = modalOpenedFor.find((x) => x && x.cancel);
  if (!lastCancel || lastCancel.cancel.manual !== true || lastCancel.cancel.permId !== 9901) {
    throw new Error("handleBottomAction failed to pass manual permId=9901: " + JSON.stringify(modalOpenedFor));
  }

  process.stdout.write("ok\n");
})().catch((e) => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-"], input=script, capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_inspector_dock_layout_keepalive_manual_amend_and_exec_algos_backend(engine, fake, store, cfg, clock):
    """ADR-0016 后端全链路：TWS clientId=0 绑定改价、PMA/Adaptive 算法编码与硬互斥、2161 警告分类与预设。"""
    from fastapi.testclient import TestClient
    from ibkr_engine.models import ObservedOrder
    from ibkr_engine.order_presets import load_order_presets, save_order_presets
    from ibkr_engine.order_ticket import TicketMarket, prepare_ticket
    from ibkr_engine.trading.ib_error_zh import translate_ibkr_error
    from ibkr_engine.trading.order_ack import classify_order_error
    from ibkr_engine.trading.submit import SubmitPermit, _build_order
    from ibkr_engine.web.app import create_app

    # 1) 2161 警告归类与汉化
    assert classify_order_error(2161, "Limit price was capped", action="place") == "warning"
    kind2161, zh2161 = translate_ibkr_error("2161 Limit price was capped to meet regulatory price controls")
    assert kind2161 == "warning" and "价格管理算法" in zh2161

    # 2) order_presets 默认启用 GTC + STK 盘外 + use_price_mgmt_algo 并支持关闭/保存
    p0 = load_order_presets(cfg.data_dir)
    assert p0["STK"]["tif"] == "GTC" and p0["STK"]["outside_rth"] is True
    assert p0["OPT"]["tif"] == "GTC" and p0["OPT"]["outside_rth"] is False
    assert p0["STK"]["use_price_mgmt_algo"] is True and p0["OPT"]["use_price_mgmt_algo"] is True
    p1 = save_order_presets(cfg.data_dir, {"STK": {"use_price_mgmt_algo": False}})
    assert p1["STK"]["use_price_mgmt_algo"] is False and p1["OPT"]["use_price_mgmt_algo"] is True

    # 3) prepare_ticket + _build_order：PMA True/False 与 Adaptive 硬互斥
    mkt = TicketMarket(name="CoreWeave", last=46.91, bid=46.92, ask=46.94, con_id=777001)
    prep_pma, err = prepare_ticket(
        {"symbol": "CRWV", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 46.50, "tif": "DAY", "outside_rth": True, "use_price_mgmt_algo": True},
        mkt,
        now=clock.now_et(),
    )
    assert err == "" and prep_pma is not None and prep_pma.use_price_mgmt_algo is True
    assert any(r[0] == "价格管理" and r[1] == "开启" for r in prep_pma.sheet["rows"])

    prep_off, err_off = prepare_ticket(
        {"symbol": "CRWV", "side": "SELL", "qty": 100, "order_type": "LMT", "limit_price": 46.90, "tif": "DAY", "use_price_mgmt_algo": False},
        mkt,
        now=clock.now_et(),
    )
    assert err_off == "" and prep_off is not None and prep_off.use_price_mgmt_algo is False

    # Adaptive + outside_rth=True 必须硬拦截
    prep_bad, err_bad = prepare_ticket(
        {"symbol": "CRWV", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 46.90, "tif": "DAY", "outside_rth": True, "algo_strategy": "Adaptive", "adaptive_priority": "Patient"},
        mkt,
        now=clock.now_et(),
    )
    assert prep_bad is None and "盘外" in err_bad

    # Adaptive 正常盘中限价单
    prep_adap, err_adap = prepare_ticket(
        {"symbol": "CRWV", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 46.90, "tif": "DAY", "outside_rth": False, "algo_strategy": "Adaptive", "adaptive_priority": "Urgent", "use_price_mgmt_algo": True},
        mkt,
        now=clock.now_et(),
    )
    assert err_adap == "" and prep_adap is not None
    assert prep_adap.algo_strategy == "Adaptive" and prep_adap.adaptive_priority == "Urgent" and prep_adap.use_price_mgmt_algo is None
    assert "自适应限价（紧急）" in prep_adap.sheet["order_type_zh"]

    # 验证 _build_order 线协议字段编码
    from types import SimpleNamespace
    d_pma = SimpleNamespace(symbol="CRWV", con_id=777001, side="BUY", qty=100, order_type="LMT", limit_price=46.50, extra={"source": "ticket", "sec_type": "STK", "tif": "DAY", "outside_rth": True, "use_price_mgmt_algo": True})
    ib_pma = _build_order(d_pma, SubmitPermit("d1", "place", 1, True))
    assert ib_pma.usePriceMgmtAlgo is True and ib_pma.outsideRth is True

    d_pma_off = SimpleNamespace(symbol="CRWV", con_id=777001, side="SELL", qty=100, order_type="LMT", limit_price=46.90, extra={"source": "ticket", "sec_type": "STK", "tif": "DAY", "use_price_mgmt_algo": False})
    ib_pma_off = _build_order(d_pma_off, SubmitPermit("d2", "place", 2, True))
    assert ib_pma_off.usePriceMgmtAlgo is False

    d_adap = SimpleNamespace(symbol="CRWV", con_id=777001, side="BUY", qty=100, order_type="LMT", limit_price=46.90, extra={"source": "ticket", "sec_type": "STK", "tif": "DAY", "algo_strategy": "Adaptive", "adaptive_priority": "Patient", "use_price_mgmt_algo": True})
    ib_adap = _build_order(d_adap, SubmitPermit("d3", "place", 3, True))
    assert ib_adap.algoStrategy == "Adaptive" and ib_adap.algoParams and ib_adap.algoParams[0].tag == "adaptivePriority" and ib_adap.algoParams[0].value == "Patient"
    assert ib_adap.outsideRth is False and ib_adap.usePriceMgmtAlgo is None

    # 4) TWS clientId=0 手动单受控绑定改价全链路（令牌 + 价格校验 + 防篡改 + Error 326 Fail-Closed）
    engine.start()
    object.__setattr__(engine.cfg, "trading_enabled", True)
    fake.inject_open_order(ObservedOrder(ib_order_id=0, perm_id=9902, symbol="CRWV", con_id=777001, side="SELL", qty=200, filled=0, remaining=200, limit_price=52.00, status="Submitted", client_id=0, order_type="LMT", tif="GTC"))
    client = TestClient(create_app(engine))
    from ibkr_engine.order_preview import panel_csrf_token
    hdrs = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": panel_csrf_token(engine)}

    r_tok = client.post("/api/order-ticket/manual-order/9902/amend-token", json={"limit_price": 53.20}, headers=hdrs)
    assert r_tok.status_code == 200 and r_tok.json()["ok"] is True
    tok = r_tok.json()["token"]

    # 篡改价格必须被拒
    r_tamper = client.post("/api/order-ticket/manual-order/9902/amend", json={"confirmed": True, "confirm_token": tok, "limit_price": 55.00}, headers=hdrs)
    assert r_tamper.status_code == 400

    # 重新签发并正常改价
    tok2 = client.post("/api/order-ticket/manual-order/9902/amend-token", json={"limit_price": 53.20}, headers=hdrs).json()["token"]
    r_ok = client.post("/api/order-ticket/manual-order/9902/amend", json={"confirmed": True, "confirm_token": tok2, "limit_price": 53.20}, headers=hdrs)
    assert r_ok.status_code == 200 and r_ok.json()["ok"] is True
    amended = [o for o in fake.open_orders() if int(o.perm_id) == 9902][0]
    assert float(amended.limit_price) == 53.20

    # Error 326 必须 Fail-Closed
    fake.simulate_client0_error_326 = True
    tok3 = client.post("/api/order-ticket/manual-order/9902/amend-token", json={"limit_price": 54.00}, headers=hdrs).json()["token"]
    r_326 = client.post("/api/order-ticket/manual-order/9902/amend", json={"confirmed": True, "confirm_token": tok3, "limit_price": 54.00}, headers=hdrs)
    assert r_326.status_code == 409 and "326" in r_326.json()["message"]


def test_inspector_dock_keepalive_frameless_orders_and_algo_ui_in_node():
    """前端 Node VM 回归：保活秒切、分页按钮 DOM 稳定性、盘口持仓换位、无外框常驻挂单、TWS 改价、Codex 键位安全与算法互斥。"""
    node = shutil.which("node")
    assert node
    from test_order_ticket_v6_redesign import _VM_DOM

    script = _VM_DOM + "\n" + "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "desk-detail.js", "desk-inspector.js", "order-hub.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js", "order-ticket-form.js", "order-ticket.js")
    ) + r"""
(async () => {
  document.body.parentNode = document;
  const vList = document.createElement("section"); vList.id = "vList"; vList.classList.add("on");
  const detail = document.createElement("aside"); detail.id = "detail"; detail.classList.add("detail"); detail.classList.add("on");
  const dh = document.createElement("div"); dh.className = "dh"; dh.id = "desk-detail-head";
  detail.appendChild(dh); vList.appendChild(detail); document.body.appendChild(vList);

  let amendCalls = [], cancelCalls = [], ctxCalls = [];
  window.OrderModal = {
    openPreview() {},
    openCancel(o) { cancelCalls.push(o); },
    openAmend(o) { amendCalls.push(o); },
  };
  global.fetch = (url) => {
    const u = String(url || "");
    if (u.includes("/api/order-ticket/context")) {
      ctxCalls.push(u);
      return Promise.resolve({
        ok: true, status: 200,
        json: () => Promise.resolve({
          ok: true, symbol: "CRWV", last: 46.91, bid: 46.92, ask: 46.94,
          position: { qty: 400, avg: 50.87, pnl: -1584.4, sec_type: "STK", multiplier: 1 },
          types: [{ code: "LMT", label: "限价", enabled: true }, { code: "MKT", label: "市价", enabled: true }, { code: "STP LMT", label: "止损限价", enabled: true }],
          open_orders: [],
        }),
      });
    }
    if (u.includes("/api/order-ticket/presets")) {
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, presets: { STK: { default_qty: 100, order_type: "LMT", tif: "GTC", outside_rth: true, use_price_mgmt_algo: true }, OPT: { default_qty: 1, order_type: "LMT", tif: "GTC", outside_rth: false, use_price_mgmt_algo: true } } }) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
  };

  // 1) 顶部常驻无外框挂单（引擎单 + TWS clientId=0 单） + 换位头部同步
  const snapOrders = [
    { ib_order_id: 101, perm_id: 1001, symbol: "CRWV", side: "BUY", qty: 100, remaining: 100, limit_price: 45.50, order_type: "LMT", tif: "DAY", outside_rth: true, status: "Submitted", manual: false, draft_id: "drf_1", allowed_actions: { can_amend: true, can_cancel: true } },
    { ib_order_id: 0, perm_id: 9002, symbol: "CRWV", side: "SELL", qty: 200, remaining: 200, limit_price: 52.00, order_type: "LMT", tif: "GTC", outside_rth: false, status: "Submitted", manual: true, client_id: 0, draft_id: "", allowed_actions: { can_amend: false, can_cancel: false } },
  ];
  window.DeskInspector.onSnapshot({ open_orders: snapOrders });
  const posHtml = window.DeskDetail.holdingBadgeHtml("CRWV", [{ symbol: "CRWV", sec_type: "STK", qty: 400, avg_cost: 50.87, unrealized_pnl: -1584.4 }]);
  window.DeskInspector.syncHeader(dh, {
    symbol: "CRWV", topHtml: '<span class="n">CoreWeave</span>', pxText: "46.91", tone: "up",
    chHtml: '<span class="ch">+2.04</span>', quote: { bid: 46.92, ask: 46.94, bid_size: 100, ask_size: 100 },
    holdingHtml: posHtml, activeMode: "quote",
  });

  // 验证分页改名、无标题极简挂单、盘口与持仓换位（「总览」在最前）
  const tabBtns = [...dh.querySelectorAll("[data-insp-mode]")];
  if (tabBtns.map((b) => b.textContent).join("|") !== "总览|挂单|自动交易|行情") throw new Error("Tab names mismatch");
  if (dh.innerHTML.includes("ot-ord-hd")) throw new Error("Frameless orders must not render .ot-ord-hd header");
  if (!dh.querySelector('[data-dh-slot="bbo"]').innerHTML.includes("卖价") || !dh.querySelector('[data-dh-slot="pos"]').innerHTML.includes("400股")) {
    throw new Error("BBO and holding swap missing");
  }
  const twsAmendBtn = dh.querySelector('.dh-ord-slot [data-o="ordamend"][data-manual="1"]');
  if (!twsAmendBtn) throw new Error("TWS clientId=0 order missing amend button");

  // 2) 高频行情刷新绝不替换分页按钮 DOM 引用（防吞点击）
  const ticketTabRef = dh.querySelector('[data-insp-mode="ticket"]');
  window.DeskInspector.syncHeader(dh, {
    symbol: "CRWV", topHtml: '<span class="n">CoreWeave</span>', pxText: "47.05", tone: "up",
    chHtml: '<span class="ch">+2.18</span>', quote: { bid: 47.04, ask: 47.06, bid_size: 200, ask_size: 150 },
    holdingHtml: posHtml, activeMode: "quote",
  });
  if (dh.querySelector('[data-insp-mode="ticket"]') !== ticketTabRef) throw new Error("Mode bar button DOM was replaced on quote tick!");

  // 3) 点击卖价一键带入限价切入交易页，且不被延迟 /context 覆盖
  dh.querySelector('[data-bbo-pick="ask"]').click();
  await new Promise((r) => setTimeout(r, 15));
  if (!detail.classList.contains("is-ticket-mode")) throw new Error("Clicking ask did not open ticket tab");
  const lmtIn = detail.querySelector('input[data-f="lmt"]');
  if (!lmtIn || lmtIn.value !== "47.06") throw new Error("Ask limitPrice overwritten: " + (lmtIn && lmtIn.value));
  // 停靠模式下票据内部不得再渲染重复 .ot-ord-sec / .othead / 正股 .otpos
  const hostEl = detail.querySelector('[data-insp-ticket="1"]');
  if (hostEl.querySelector(".ot-ord-sec") || hostEl.querySelector(".othead") || hostEl.querySelector(".otpos")) {
    throw new Error("Docked ticket rendered duplicate header/pos/orders");
  }

  // 4) 保活秒切：改价格后切回行情再点交易，保留已填限价且未销毁实例；行情态切票不发 /context
  lmtIn.value = "44.88";
  lmtIn.dispatchEvent({ type: "input", bubbles: true, target: lmtIn });
  const nodeBefore = hostEl.querySelector("[data-order-ticket]");
  dh.querySelector('[data-insp-mode="quote"]').click();
  if (detail.classList.contains("is-ticket-mode")) throw new Error("Failed to switch back to quote tab");
  const ctxCountBeforeBrowse = ctxCalls.length;
  window.DeskInspector.syncActiveSymbol("NVDA");
  if (ctxCalls.length !== ctxCountBeforeBrowse) throw new Error("Quote-mode symbol browse fired /context!");
  window.DeskInspector.syncActiveSymbol("CRWV");
  // 重置回 CRWV 再点交易恢复
  const tNodeKeep = hostEl.querySelector("[data-order-ticket]");
  if (tNodeKeep.removeAttribute) tNodeKeep.removeAttribute("data-stale-sym");
  dh.querySelector('[data-insp-mode="ticket"]').click();
  if (hostEl.querySelector("[data-order-ticket]") !== nodeBefore) throw new Error("Ticket DOM destroyed instead of keep-alive");
  if (detail.querySelector('input[data-f="lmt"]').value !== "44.88") throw new Error("Keep-alive lost typed limit price");

  // 5) 算法互斥：默认勾选 PMA；切自适应限价后自动禁用盘外与 PMA；切平仓默认关 PMA
  const pmaChk = detail.querySelector('input[data-f="pma"]');
  if (!pmaChk || !pmaChk.checked) throw new Error("PMA should default checked on LMT");
  const typeSel = detail.querySelector('select[data-f="type"]');
  typeSel.value = "ADAPTIVE_LMT";
  typeSel.dispatchEvent({ type: "change", bubbles: true, target: typeSel });
  if (!detail.querySelector('select[data-f="sess"]').disabled || !detail.querySelector('input[data-f="pma"]').disabled) {
    throw new Error("Adaptive did not disable RTH and PMA");
  }
  if (!detail.querySelector('[data-o="aprio"][data-v="Patient"]')) throw new Error("Adaptive priority buttons missing");
  detail.querySelector('[data-o="close"]').click();
  if (detail.querySelector('input[data-f="pma"]').checked) throw new Error("Flatten mode should default PMA off");

  // 6) Codex 安全回归：数组翻转后按 data-ord-key 精准撤单 + 缺 client_id / 引擎拒撤拦截
  const st = { symbol: "CRWV", openOrders: [
    { perm_id: 101, symbol: "CRWV", qty: 1, manual: true, client_id: 0, order_type: "LMT" },
    { perm_id: 202, symbol: "CRWV", qty: 1, manual: true, client_id: 0, order_type: "LMT" },
  ] };
  const hOrd = window.IbkrTicketV7.openOrdersSectionHtml(st, (v) => String(v));
  const mKey = hOrd.match(/data-o="ordcancel" data-ord-key="([^"]+)"/);
  st.openOrders.reverse();
  window.IbkrTicketV7.dispatchOpenOrderAction(st, "ordcancel", mKey[1], () => {});
  if (!cancelCalls.length || cancelCalls[0].permId !== 101) throw new Error("Order reorder dispatched wrong permId!");
  const hMissingCid = window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: [{ perm_id: 303, symbol: "CRWV", qty: 1, manual: true, order_type: "LMT" }] }, String);
  if (hMissingCid.includes('data-o="ordcancel"') || hMissingCid.includes('data-o="ordamend"')) throw new Error("Manual order with missing client_id allowed action");
  const hDenyEng = window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: [{ perm_id: 404, ib_order_id: 44, symbol: "CRWV", qty: 1, manual: false, draft_id: "d4", allowed_actions: { can_cancel: false, can_amend: false } }] }, String);
  if (hDenyEng.includes('data-o="ordcancel"') || hDenyEng.includes('data-o="ordamend"')) throw new Error("Engine order with can_cancel=false allowed action");

  // 7) 0 笔挂单自动收起 + 右栏当日成交摘要条（BOT/SLD 中文化、排除期权 OPT 成交与展开收起）
  window.DeskInspector.onSnapshot({
    open_orders: [],
    executions_today: [
      { exec_id: "e1", symbol: "CRWV", sec_type: "STK", side: "BOT", qty: 300, price: 46.50, time: "2026-12-11T09:31:05-05:00" },
      { exec_id: "eopt", symbol: "CRWV", sec_type: "OPT", side: "BOT", qty: 2, price: 3.20, time: "2026-12-11T09:33:00-05:00" },
      { exec_id: "e2", symbol: "NVDA", sec_type: "STK", side: "SLD", qty: 50, price: 140.00, time: "2026-12-11T09:32:00-05:00" },
    ],
  });
  if (dh.querySelector('[data-dh-slot="orders"]').innerHTML !== "") throw new Error("Zero orders did not auto-collapse");
  const fillSlot = dh.querySelector('[data-dh-slot="fills"]');
  if (!fillSlot || !fillSlot.innerHTML.includes("当日成交") || !fillSlot.innerHTML.includes("买 300 @ 46.50") || fillSlot.innerHTML.includes("NVDA") || fillSlot.innerHTML.includes("3.20")) {
    throw new Error("Right pane fills summary missing or leaked OPT/other symbol: " + (fillSlot && fillSlot.innerHTML));
  }
  if (!fillSlot.innerHTML.includes('<div class="dh-fill-list num" hidden>')) throw new Error("Fills list should default collapsed");
  fillSlot.querySelector("[data-dh-fill-toggle]").click();
  if (fillSlot.innerHTML.includes('<div class="dh-fill-list num" hidden>')) throw new Error("Clicking fill toggle did not expand fills list");
  window.DeskInspector.onSnapshot({ executions_today: [] });
  if (fillSlot.innerHTML !== "") throw new Error("Zero fills did not auto-collapse");

  // 7.1) 括号单乱序归组：止盈子单在前、主单在后且共享 draft_id -> 主单置顶 + 子单缩进 + 折叠 + perm_id 优先 / client_id+order_id 兜底独立 data-ord-key
  const brkOrders = [
    { ib_order_id: 502, perm_id: 9502, parent_id: 501, leg_role: "take_profit", oca_group: "g1", symbol: "CRWV", side: "SELL", qty: 300, remaining: 300, limit_price: 51.20, order_type: "LMT", tif: "DAY", outside_rth: true, status: "PreSubmitted", manual: false, draft_id: "drf_brk", allowed_actions: { can_amend: true, can_cancel: true } },
    { ib_order_id: 501, perm_id: 9501, parent_id: 0, leg_role: "parent", child_order_ids: [502], oca_group: "g1", symbol: "CRWV", side: "BUY", qty: 300, remaining: 300, limit_price: 47.90, order_type: "LMT", tif: "DAY", outside_rth: true, status: "Submitted", manual: false, draft_id: "drf_brk", allowed_actions: { can_amend: true, can_cancel: true } },
  ];
  const brkHtml = window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: brkOrders }, (v) => Number(v).toFixed(2));
  const pPos = brkHtml.indexOf("is-parent");
  const cPos = brkHtml.indexOf("is-child");
  if (pPos < 0 || cPos < 0 || pPos > cPos || !brkHtml.includes("主单") || !brkHtml.includes("止盈") || brkHtml.includes("ot-ord-hd")) {
    throw new Error("Bracket hierarchy order or labels invalid: " + brkHtml);
  }
  if (!brkHtml.includes('data-ord-key="p_9501"') || !brkHtml.includes('data-ord-key="p_9502"')) {
    throw new Error("Bracket legs failed to produce distinct perm_id data-ord-key: " + brkHtml);
  }
  // 自动交易一组带三张：到点市价平仓那张没有价，不能当成止盈；进场成交后主单没了也一样
  const leg = (id, type, extra) => Object.assign({ ib_order_id: id, perm_id: 9600 + id, client_id: 77, parent_id: 601, oca_group: "g2", symbol: "CRWV", side: "SELL", qty: 10, remaining: 10, order_type: type, tif: "GTC", status: "PreSubmitted", manual: true }, extra);
  const autoLegs = [leg(604, "MKT", { order_ref: "AT1-1-clock" }), leg(602, "LMT", { limit_price: 51, order_ref: "AT1-1-take" }), leg(603, "STP LMT", { limit_price: 44, stop_price: 45, order_ref: "AT1-1-stop" })];
  const autoEntry = leg(601, "LMT", { parent_id: 0, oca_group: "", side: "BUY", limit_price: 48 });
  const roles = (list) => (window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: list }, String).match(/ot-ord-role[^>]*>[^<]+/g) || []).map((x) => x.split(">")[1]).join();
  if (roles([autoEntry, ...autoLegs]) !== "主单,止盈,止损,到点平仓" || roles(autoLegs) !== "OCA·止盈,OCA·止损,到点平仓") throw new Error("Auto-trade leg labels: " + roles([autoEntry, ...autoLegs]) + " / " + roles(autoLegs));
  const dupIdOrders = [
    { ib_order_id: 5, perm_id: 0, client_id: 71, symbol: "CRWV", side: "BUY", qty: 100, remaining: 100, limit_price: 45.0, order_type: "LMT", tif: "DAY", status: "Submitted", allowed_actions: { can_amend: true, can_cancel: true } },
    { ib_order_id: 5, perm_id: 0, client_id: 0, symbol: "CRWV", side: "SELL", qty: 100, remaining: 100, limit_price: 55.0, order_type: "LMT", tif: "DAY", status: "Submitted", manual: true, allowed_actions: { can_amend: false, can_cancel: false } },
  ];
  const dupHtml = window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: dupIdOrders }, (v) => Number(v).toFixed(2));
  if (!dupHtml.includes('data-ord-key="o_71_5"') || !dupHtml.includes('data-ord-key="o_0_5"')) {
    throw new Error("Same ib_order_id across client_ids collided: " + dupHtml);
  }
  window.IbkrTicketV7.toggleOrderGroupFold("brk_501");
  const brkFolded = window.IbkrTicketV7.openOrdersSectionHtml({ symbol: "CRWV", openOrders: brkOrders }, (v) => Number(v).toFixed(2));
  if (!brkFolded.includes('<div class="ot-ord-children" hidden>')) throw new Error("Bracket fold did not hide children");
  window.IbkrTicketV7.toggleOrderGroupFold("brk_501");

  // 8) 选股黑屏回归：CRDO 在 #detail 挂载后，#s-detail 接管导致 #detail 内票据销毁 -> 切回 #picks 后 enterTicketForSymbol("CRDO") 必须重建存活票据而非留黑屏
  window.OrderHub.openGlobalDrawer({ symbol: "CRDO", secType: "STK", action: "buy" });
  if (!detail.classList.contains("is-ticket-mode")) throw new Error("detail failed to enter ticket mode for CRDO");
  const vStock = document.createElement("section");
  vStock.id = "vStock";
  const sDetail = document.createElement("aside");
  sDetail.id = "s-detail";
  const sDh = document.createElement("div");
  sDh.className = "dh";
  sDh.innerHTML = window.DeskInspector.headerFooterHtml({ bid: 93.20, ask: 94.95, bid_size: 100, ask_size: 200 }, "quote");
  sDetail.appendChild(sDh);
  vStock.appendChild(sDetail);
  document.body.appendChild(vStock);
  vList.classList.remove("on");
  vStock.classList.add("on");
  window.DeskInspector.enterTicketForSymbol("CRDO", { force: true });
  const staleHost = detail.querySelector('[data-insp-ticket="1"]');
  if (detail.classList.contains("is-ticket-mode") || (staleHost && !staleHost.hidden)) {
    throw new Error("destroyOtherTickets left stale is-ticket-mode or visible empty host on #detail");
  }
  vStock.classList.remove("on");
  vList.classList.add("on");
  window.DeskInspector.enterTicketForSymbol("CRDO");
  const rebuiltTicket = detail.querySelector('[data-insp-ticket="1"] [data-order-ticket]');
  if (!rebuiltTicket || !window.IbkrOrderTicket.get(rebuiltTicket) || !detail.classList.contains("is-ticket-mode")) {
    throw new Error("enterTicketForSymbol failed to remount destroyed CRDO ticket on return to #vList");
  }

  // 9) DeskInspector 全局统一状态机：退回 quote 后切换股票保持 quote；显式切 ticket 后换股粘性跟随
  window.DeskInspector.closeDockedTicket();
  if (window.DeskInspector.getPreferredMode() !== "quote") throw new Error("closeDockedTicket did not reset preferredMode to quote");
  window.DeskInspector.syncInspectorForSymbol("NVDA");
  if (detail.classList.contains("is-ticket-mode")) throw new Error("syncInspectorForSymbol unexpectedly entered ticket mode while preferredMode=quote");
  window.OrderHub.openGlobalDrawer({ symbol: "NVDA", secType: "STK", action: "buy" });
  if (window.DeskInspector.getPreferredMode() !== "ticket" || !detail.classList.contains("is-ticket-mode")) {
    throw new Error("explicit openGlobalDrawer did not set preferredMode=ticket");
  }
  window.DeskInspector.syncInspectorForSymbol("SNDK");
  const stickyTicket = detail.querySelector('[data-insp-ticket="1"] [data-order-ticket]');
  if (!detail.classList.contains("is-ticket-mode") || !stickyTicket || stickyTicket.getAttribute("data-symbol") !== "SNDK") {
    throw new Error("syncInspectorForSymbol failed sticky follow to SNDK in ticket mode");
  }
  window.DeskInspector.closeDockedTicket();
  if (window.DeskInspector.getPreferredMode() !== "quote" || detail.classList.contains("is-ticket-mode")) {
    throw new Error("failed to return to quote mode after sticky test");
  }

  process.stdout.write("ok\n");
})().catch((e) => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([node, "-"], input=script, capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
