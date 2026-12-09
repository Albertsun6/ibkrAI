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
        for name in ("desk-core.js", "desk-inspector.js", "order-hub.js", "order-ticket-opt.js", "order-ticket-v7.js", "order-ticket.js", "desk-analysis.js")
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
  if (!dh.innerHTML.includes("买一") || !dh.innerHTML.includes("142.80")) throw new Error("BBO strip missing");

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
