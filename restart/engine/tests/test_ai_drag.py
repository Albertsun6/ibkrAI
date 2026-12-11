from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"


def test_ai_drag_template_and_css_hooks():
    tpl = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    css = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
    drag_css = (WEB / "static" / "ai-drag.css").read_text(encoding="utf-8")

    assert '/static/ai-drag.css?v={{ asset_v() }}' in tpl
    assert '/static/ai-drag.js?v={{ asset_v() }}' in tpl
    assert tpl.index('/static/ai-drag.js?v={{ asset_v() }}') < tpl.index('/static/ai-chat.js?v={{ asset_v() }}')
    assert 'id="ai-drag-grip"' in tpl
    assert '<div class="ai-h" title="按住拖动位置（双击还原）">' in tpl
    for d in ("n", "s", "w", "e", "nw", "ne", "sw", "se"):
        assert f'data-ai-rz="{d}"' in tpl

    assert ".ai-drag-grip" in drag_css
    assert ".ai-rz" in drag_css
    assert '.ai-mask[data-ai-layout="floating"] .ai-mmenu.is-below' in drag_css
    assert 'body:has(#global-order-drawer.on) .ai-mask[data-ai-layout="floating"]:not(.is-moved):not(.is-resized)' in css


def test_ai_drag_behavior_node_vm():
    node = shutil.which("node")
    assert node, "缺少 node 运行时"
    ai_drag_js = WEB / "static" / "ai-drag.js"
    ai_chat_js = WEB / "static" / "ai-chat.js"

    script = r"""
const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

function makeClassList(initial) {
  const set = new Set(initial || []);
  return {
    add: (...cs) => cs.forEach(c => set.add(c)),
    remove: (...cs) => cs.forEach(c => set.delete(c)),
    toggle: (c, force) => {
      const next = force == null ? !set.has(c) : !!force;
      if (next) set.add(c); else set.delete(c);
      return next;
    },
    contains: c => set.has(c),
  };
}

function makeNode(opts) {
  const o = opts || {};
  const attrs = Object.assign({}, o.attrs || {});
  if (o.id) attrs.id = o.id;
  const classes = o.className ? String(o.className).split(/\s+/).filter(Boolean) : [];
  const listeners = {};
  const node = {
    id: o.id || "",
    tagName: o.tagName || "DIV",
    hidden: !!o.hidden,
    value: "",
    textContent: "",
    style: {},
    children: [],
    parentElement: null,
    parentNode: null,
    classList: makeClassList(classes),
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    appendChild(c) { c.parentElement = this; c.parentNode = this; this.children.push(c); return c; },
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    removeEventListener(type, fn) {
      if (!listeners[type]) return;
      listeners[type] = listeners[type].filter(f => f !== fn);
    },
    dispatch(ev) {
      const e = Object.assign({
        target: this,
        defaultPrevented: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() {},
      }, ev || {});
      let cur = this;
      while (cur) {
        const list = (cur._listeners && cur._listeners[e.type]) || [];
        list.slice().forEach(fn => fn(e));
        cur = cur.parentElement;
      }
      return e;
    },
    _listeners: listeners,
    setPointerCapture(pid) { this._captured = pid; },
    releasePointerCapture(pid) { if (this._captured === pid) this._captured = null; },
    matches(sel) {
      const parts = String(sel).split(",").map(s => s.trim()).filter(Boolean);
      return parts.some(p => {
        if (p.startsWith("#")) return this.id === p.slice(1);
        if (p.startsWith(".")) return this.classList.contains(p.slice(1));
        if (p.startsWith("[data-ai-rz]")) return Object.prototype.hasOwnProperty.call(attrs, "data-ai-rz");
        if (p.startsWith("[role='")) {
          const m = p.match(/^\[role=['"]([^'"]+)['"]\]$/);
          return m ? attrs.role === m[1] : false;
        }
        return this.tagName === p.toUpperCase();
      });
    },
    closest(sel) {
      let cur = this;
      while (cur) {
        if (cur.matches && cur.matches(sel)) return cur;
        cur = cur.parentElement;
      }
      return null;
    },
    querySelector(sel) {
      if (sel === "#ai-live-status") return null;
      return null;
    },
    querySelectorAll() { return []; },
    getBoundingClientRect() {
      if (typeof o.rectFn === "function") return o.rectFn(this);
      return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
    },
    focus() {},
    scrollTop: 0,
    scrollHeight: 0,
  };
  return node;
}

function createHarness(opts) {
  const cfg = opts || {};
  const vp = { w: cfg.vw || 1280, h: cfg.vh || 800 };
  const ls = Object.assign({}, cfg.initialStorage || {});
  const winListeners = {};
  const toasts = [];
  const sheetHidden = cfg.sheetHidden !== undefined ? cfg.sheetHidden : false;
  const maskHidden = cfg.maskHidden !== undefined ? cfg.maskHidden : false;
  const DOCK_H = 60;

  function sheetMetrics() {
    if (sheetEl.hidden) return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
    const m = boxMetrics(maskEl);
    const sh = sheetEl.style.height && sheetEl.style.height !== "auto"
      ? parseFloat(sheetEl.style.height)
      : (maskEl.classList.contains("is-wide") ? 500 : 360);
    return { left: m.left, top: m.top, right: m.right, bottom: m.top + sh, width: m.width, height: sh };
  }

  function boxMetrics(el) {
    if (el.hidden) return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
    const cssMaxW = Math.max(120, vp.w - 24);
    const rawW = el.style.width && el.style.width !== "auto"
      ? parseFloat(el.style.width)
      : (el.classList.contains("is-wide") ? 700 : 440);
    const w = Math.min(rawW, cssMaxW);
    const sh = sheetEl.hidden
      ? 0
      : (sheetEl.style.height && sheetEl.style.height !== "auto"
          ? parseFloat(sheetEl.style.height)
          : (el.classList.contains("is-wide") ? 500 : 360));
    const h = sh + DOCK_H;
    const left = (el.style.left && el.style.left !== "auto") ? parseFloat(el.style.left) : (vp.w - 16 - w);
    const bottom = (el.style.bottom && el.style.bottom !== "auto") ? parseFloat(el.style.bottom) : 34;
    const top = vp.h - bottom - h;
    return { left, top, right: left + w, bottom: vp.h - bottom, width: w, height: h };
  }

  const maskEl = makeNode({
    id: "ai-mask",
    tagName: "DIV",
    hidden: maskHidden,
    attrs: { "data-ai-layout": cfg.layout || "floating" },
    rectFn: boxMetrics,
  });
  const drawerEl = makeNode({ id: "ai-drawer", tagName: "ASIDE" });
  const sheetEl = makeNode({ id: "ai-sheet", tagName: "DIV", hidden: sheetHidden, rectFn: sheetMetrics });
  const headerEl = makeNode({ id: "ai-h", tagName: "DIV", className: "ai-h" });
  const titleEl = makeNode({ id: "ai-htitle", tagName: "SPAN", className: "ai-htitle" });
  const wideBtn = makeNode({ id: "ai-wide", tagName: "BUTTON", className: "ai-hbtn" });
  const logEl = makeNode({ id: "ai-log", tagName: "DIV", className: "ai-b" });
  const dockEl = makeNode({
    id: "ai-dock",
    tagName: "DIV",
    className: "ai-dock",
    rectFn: () => ({ left: 0, top: 0, right: 440, bottom: DOCK_H, width: 440, height: DOCK_H }),
  });
  const liveBarEl = makeNode({ id: "ai-live-bar", tagName: "DIV", className: "ai-live-bar", hidden: true });
  const liveStopBtn = makeNode({ id: "ai-live-stop", tagName: "BUTTON" });
  const gripBtn = makeNode({ id: "ai-drag-grip", tagName: "BUTTON", className: "ai-drag-grip" });
  const qEl = makeNode({ id: "ai-q", tagName: "TEXTAREA" });
  const modelWrap = makeNode({
    id: "ai-mwrap",
    tagName: "DIV",
    className: "ai-mwrap",
    rectFn: () => {
      const m = boxMetrics(maskEl);
      return { left: m.left + 32, top: cfg.modelWrapTop != null ? cfg.modelWrapTop : (vp.h - 70), right: m.left + 120, bottom: vp.h - 36, width: 88, height: 34 };
    },
  });
  const modelBtn = makeNode({ id: "ai-model-btn", tagName: "BUTTON", className: "ai-mbtn" });
  const modelMenu = makeNode({ id: "ai-model-menu", tagName: "DIV", className: "ai-mmenu", hidden: true });
  const modelMain = makeNode({ id: "ai-model-main", tagName: "SPAN" });
  const modelSub = makeNode({ id: "ai-model-sub", tagName: "SPAN" });
  const sendBtn = makeNode({ id: "ai-send", tagName: "BUTTON" });

  const rzHandles = {};
  ["n", "s", "w", "e", "nw", "ne", "sw", "se"].forEach(d => {
    rzHandles[d] = makeNode({ id: "ai-rz-" + d, tagName: "DIV", className: "ai-rz ai-rz-" + d, attrs: { "data-ai-rz": d } });
  });

  maskEl.appendChild(drawerEl);
  Object.keys(rzHandles).forEach(d => maskEl.appendChild(rzHandles[d]));
  drawerEl.appendChild(sheetEl);
  sheetEl.appendChild(headerEl);
  headerEl.appendChild(titleEl);
  headerEl.appendChild(wideBtn);
  sheetEl.appendChild(logEl);
  drawerEl.appendChild(dockEl);
  dockEl.appendChild(liveBarEl);
  liveBarEl.appendChild(liveStopBtn);
  dockEl.appendChild(gripBtn);
  dockEl.appendChild(qEl);
  dockEl.appendChild(modelWrap);
  modelWrap.appendChild(modelBtn);
  modelWrap.appendChild(modelMenu);
  dockEl.appendChild(sendBtn);

  const byId = {
    "ai-mask": maskEl,
    "ai-drawer": drawerEl,
    "ai-sheet": sheetEl,
    "ai-log": logEl,
    "ai-dock": dockEl,
    "ai-live-bar": liveBarEl,
    "ai-drag-grip": gripBtn,
    "ai-q": qEl,
    "ai-wide": wideBtn,
    "ai-model-btn": modelBtn,
    "ai-model-menu": modelMenu,
    "ai-model-main": modelMain,
    "ai-model-sub": modelSub,
    "ai-send": sendBtn,
  };

  let roCallback = null;
  const win = {
    innerWidth: vp.w,
    innerHeight: vp.h,
    location: { hash: "#positions", host: "127.0.0.1:8787", protocol: "http:" },
    DeskCore: {
      esc: v => String(v == null ? "" : v),
      pushEsc: () => {},
      popEsc: () => {},
      toast: (msg, kind) => toasts.push({ msg: String(msg), kind }),
    },
    localStorage: {
      getItem: k => Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null,
      setItem: (k, v) => {
        if (cfg.throwOnSet) throw new Error("QuotaExceededError");
        ls[k] = String(v);
      },
      removeItem: k => {
        if (cfg.throwOnRemove) throw new Error("SecurityError");
        delete ls[k];
      },
    },
    document: {
      readyState: "complete",
      documentElement: { clientWidth: vp.w, clientHeight: vp.h },
      getElementById: id => byId[id] || null,
      querySelector: sel => sel === 'meta[name="ibkr-csrf"]' ? { getAttribute: () => "csrf" } : null,
      querySelectorAll: () => [],
      createElement: tag => makeNode({ tagName: tag }),
      addEventListener: () => {},
    },
    ResizeObserver: function (cb) {
      roCallback = cb;
      this.observe = () => {};
      this.disconnect = () => {};
    },
    addEventListener(type, fn) { (winListeners[type] = winListeners[type] || []).push(fn); },
    removeEventListener(type, fn) {
      if (!winListeners[type]) return;
      winListeners[type] = winListeners[type].filter(f => f !== fn);
    },
    dispatchWindow(ev) {
      const e = Object.assign({}, ev || {});
      (winListeners[e.type] || []).slice().forEach(fn => fn(e));
    },
    setViewport(nw, nh) {
      vp.w = nw;
      vp.h = nh;
      win.innerWidth = nw;
      win.innerHeight = nh;
      win.document.documentElement.clientWidth = nw;
      win.document.documentElement.clientHeight = nh;
      win.dispatchWindow({ type: "resize" });
    },
    fetch: () => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, sessions: [] }) }),
    requestAnimationFrame: fn => fn(),
  };
  win.window = win;
  vm.createContext(win);
  vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);
  vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), win);

  return {
    win, vp, ls, toasts, maskEl, drawerEl, sheetEl, headerEl, titleEl, wideBtn,
    liveBarEl, liveStopBtn, gripBtn, modelBtn, modelMenu, rzHandles,
    triggerResizeObserver: () => { if (roCallback) roCallback([]); },
  };
}

// 1) 展开态按住 .ai-h 非按钮区拖动
{
  const h = createHarness();
  const rect0 = h.maskEl.getBoundingClientRect();
  const down = h.titleEl.dispatch({ type: "pointerdown", pointerId: 1, button: 0, clientX: 900, clientY: 400 });
  assert.strictEqual(down.defaultPrevented, true);
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), false);
  h.win.dispatchWindow({ type: "pointermove", pointerId: 1, clientX: 700, clientY: 250 });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), true);
  assert.strictEqual(h.maskEl.classList.contains("is-moved"), true);
  assert.strictEqual(h.maskEl.style.left, (rect0.left - 200) + "px");
  assert.strictEqual(h.maskEl.style.bottom, (34 + 150) + "px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 1, clientX: 700, clientY: 250 });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), false);
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiPos"]), { left: 624, bottom: 184 });
}

// 2) 点击 .ai-h 内按钮 (#ai-wide) 不触发拖动
{
  const h = createHarness();
  h.wideBtn.dispatch({ type: "pointerdown", pointerId: 2, button: 0, clientX: 1100, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 2, clientX: 900, clientY: 300 });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), false);
  assert.strictEqual(h.maskEl.classList.contains("is-moved"), false);
}

// 3) 收起态 (#ai-sheet hidden) 拖动 #ai-drag-grip 正常工作
{
  const h = createHarness({ sheetHidden: true });
  h.gripBtn.dispatch({ type: "pointerdown", pointerId: 3, button: 0, clientX: 840, clientY: 740 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 3, clientX: 540, clientY: 540 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 3, clientX: 540, clientY: 540 });
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiPos"]), { left: 524, bottom: 234 });
}

// 4) 拖动四边严格钳位
{
  const h = createHarness({ vw: 1280, vh: 800, sheetHidden: false });
  h.headerEl.dispatch({ type: "pointerdown", pointerId: 4, button: 0, clientX: 900, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 4, clientX: -2000, clientY: -2000 });
  assert.strictEqual(h.maskEl.style.left, "8px");
  assert.strictEqual(h.maskEl.style.bottom, (800 - 420 - 8) + "px");
  h.win.dispatchWindow({ type: "pointermove", pointerId: 4, clientX: 4000, clientY: 4000 });
  assert.strictEqual(h.maskEl.style.left, (1280 - 440 - 8) + "px");
  assert.strictEqual(h.maskEl.style.bottom, "8px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 4 });
}

// 5) 停靠靠顶/靠右后展开 sheet 与切宽阅自动重钳位，收起后回到原停靠位
{
  const h = createHarness({
    vw: 1280,
    vh: 800,
    sheetHidden: true,
    initialStorage: { "desk.aiPos": JSON.stringify({ left: 820, bottom: 700 }) },
  });
  h.win.DeskAI.showSheet(true);
  assert.strictEqual(h.maskEl.style.bottom, "372px");
  h.win.DeskAI.toggleWide(true);
  assert.strictEqual(h.maskEl.style.left, "572px");
  assert.strictEqual(h.maskEl.style.bottom, "232px");
  h.win.DeskAI.showSheet(false);
  assert.strictEqual(h.maskEl.style.left, "820px");
  assert.strictEqual(h.maskEl.style.bottom, "700px");
}

// 6) 隐藏态初始化不在 0x0 误钳位，打开后 onOpen 正确恢复并钳位
{
  const h = createHarness({
    vw: 1280,
    vh: 800,
    maskHidden: true,
    initialStorage: { "desk.aiPos": JSON.stringify({ left: 2000, bottom: 180 }) },
  });
  assert.strictEqual(h.maskEl.style.left, undefined);
  h.maskEl.hidden = false;
  h.win.DeskAI.onOpen();
  assert.strictEqual(h.maskEl.style.left, (1280 - 440 - 8) + "px");
  assert.strictEqual(h.maskEl.style.bottom, "180px");
}

// 7) window.blur 正常结束交互
{
  const h = createHarness();
  h.titleEl.dispatch({ type: "pointerdown", pointerId: 8, button: 0, clientX: 900, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 8, clientX: 860, clientY: 380 });
  h.win.dispatchWindow({ type: "blur" });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), false);
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiPos"]), { left: 784, bottom: 54 });
}

// 8) 微抖 < 3px 不触发拖动或缩放也不写 localStorage
{
  const h = createHarness();
  h.gripBtn.dispatch({ type: "pointerdown", pointerId: 9, button: 0, clientX: 840, clientY: 740 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 9, clientX: 842, clientY: 738 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 9, clientX: 842, clientY: 738 });
  assert.strictEqual(h.maskEl.classList.contains("is-moved"), false);
  assert.strictEqual(h.ls["desk.aiPos"], undefined);
}

// 9) 非悬浮模式忽略拖动与缩放
{
  const h = createHarness({ layout: "docked" });
  h.titleEl.dispatch({ type: "pointerdown", pointerId: 10, button: 0, clientX: 900, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 10, clientX: 700, clientY: 300 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 10, clientX: 700, clientY: 300 });
  assert.strictEqual(h.maskEl.classList.contains("is-moved"), false);
}

// 10) [F5] 贴近顶部时 floating 下模型菜单加 .is-below，docked 下不加 .is-below
{
  const hFloat = createHarness({ layout: "floating", modelWrapTop: 120 });
  hFloat.modelBtn.dispatch({ type: "click" });
  assert.strictEqual(hFloat.modelMenu.classList.contains("is-below"), true);

  const hDock = createHarness({ layout: "docked", modelWrapTop: 120 });
  hDock.modelBtn.dispatch({ type: "click" });
  assert.strictEqual(hDock.modelMenu.classList.contains("is-below"), false);
}

// 11) nw 角自由缩放：宽度与 sheet 高度增大，right 与 bottom 钉死
{
  const h = createHarness();
  h.rzHandles.nw.dispatch({ type: "pointerdown", pointerId: 11, button: 0, clientX: 824, clientY: 346 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 11, clientX: 724, clientY: 246 });
  assert.strictEqual(h.maskEl.style.width, "540px");
  assert.strictEqual(h.sheetEl.style.height, "460px");
  assert.strictEqual(h.maskEl.style.left, "724px");
  assert.strictEqual(h.maskEl.style.bottom, "34px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 11, clientX: 724, clientY: 246 });
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiSize"]), { width: 540, height: 460 });
}

// 12) se 角自由缩放并拖过底边
{
  const h = createHarness({
    vw: 1280,
    vh: 800,
    initialStorage: { "desk.aiPos": JSON.stringify({ left: 100, bottom: 200 }) },
  });
  h.rzHandles.se.dispatch({ type: "pointerdown", pointerId: 12, button: 0, clientX: 540, clientY: 600 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 12, clientX: 640, clientY: 950 });
  assert.strictEqual(h.maskEl.style.left, "100px");
  assert.strictEqual(h.maskEl.style.width, "540px");
  assert.strictEqual(h.sheetEl.style.height, "552px");
  assert.strictEqual(h.maskEl.style.bottom, "8px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 12 });
}

// 13) 缩到极小值严格钳位在 MIN_W=340 与 MIN_SHEET_H=180
{
  const h = createHarness();
  h.rzHandles.nw.dispatch({ type: "pointerdown", pointerId: 13, button: 0, clientX: 824, clientY: 346 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 13, clientX: 1200, clientY: 700 });
  assert.strictEqual(h.maskEl.style.width, "340px");
  assert.strictEqual(h.sheetEl.style.height, "180px");
  assert.strictEqual(h.maskEl.style.left, (1264 - 340) + "px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 13 });
}

// 14) 收起态 (#ai-sheet hidden) 仅允许 w/e 调宽，n/s 忽略
{
  const h = createHarness({ sheetHidden: true });
  h.rzHandles.n.dispatch({ type: "pointerdown", pointerId: 14, button: 0, clientX: 900, clientY: 700 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 14, clientX: 900, clientY: 500 });
  assert.strictEqual(h.maskEl.classList.contains("is-resizing"), false);

  h.rzHandles.w.dispatch({ type: "pointerdown", pointerId: 15, button: 0, clientX: 824, clientY: 740 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 15, clientX: 744, clientY: 740 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 15 });
  assert.strictEqual(h.maskEl.style.width, "520px");
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiSize"]), { width: 520, height: null });
}

// 15) [F4] 宽阅仅在 floating 清除自定义尺寸；docked 切宽阅保留 desk.aiSize
{
  const h = createHarness({
    initialStorage: {
      "desk.aiPos": JSON.stringify({ left: 160, bottom: 120 }),
      "desk.aiSize": JSON.stringify({ width: 620, height: 480 }),
    },
  });
  h.win.DeskAI.showSheet(false);
  assert.strictEqual(h.win.DeskAIDrag.isResized(), true);
  h.win.DeskAI.showSheet(true);
  h.wideBtn.dispatch({ type: "click" });
  assert.strictEqual(h.ls["desk.aiSize"], undefined);

  const hDock = createHarness({
    layout: "docked",
    initialStorage: { "desk.aiSize": JSON.stringify({ width: 620, height: 480 }) },
  });
  hDock.wideBtn.dispatch({ type: "click" });
  assert.deepStrictEqual(JSON.parse(hDock.ls["desk.aiSize"]), { width: 620, height: 480 });
}

// 16) 双击缩放手柄仅还原大小保留位置；双击标题栏同时还原位置与大小
{
  const h = createHarness({
    initialStorage: {
      "desk.aiPos": JSON.stringify({ left: 160, bottom: 120 }),
      "desk.aiSize": JSON.stringify({ width: 620, height: 480 }),
    },
  });
  h.rzHandles.nw.dispatch({ type: "dblclick" });
  assert.strictEqual(h.maskEl.style.width, "");
  assert.strictEqual(h.ls["desk.aiSize"], undefined);
  assert.strictEqual(h.maskEl.style.left, "160px");

  h.headerEl.dispatch({ type: "dblclick" });
  assert.strictEqual(h.maskEl.style.left, "");
  assert.strictEqual(h.ls["desk.aiPos"], undefined);
}

// 17) [F1] localStorage setItem / removeItem 抛错时不崩溃，保留当前效果并提示用户
{
  const hSetErr = createHarness({ throwOnSet: true });
  hSetErr.titleEl.dispatch({ type: "pointerdown", pointerId: 21, button: 0, clientX: 900, clientY: 400 });
  hSetErr.win.dispatchWindow({ type: "pointermove", pointerId: 21, clientX: 760, clientY: 300 });
  hSetErr.win.dispatchWindow({ type: "pointerup", pointerId: 21, clientX: 760, clientY: 300 });
  assert.strictEqual(hSetErr.maskEl.classList.contains("is-moved"), true);
  assert.strictEqual(hSetErr.toasts.length >= 1, true);
  assert.strictEqual(hSetErr.toasts[0].kind, "warn");

  const hRmErr = createHarness({
    throwOnRemove: true,
    initialStorage: { "desk.aiPos": JSON.stringify({ left: 160, bottom: 120 }) },
  });
  hRmErr.headerEl.dispatch({ type: "dblclick" });
  assert.strictEqual(hRmErr.maskEl.style.left, "");
  assert.strictEqual(hRmErr.toasts.length >= 1, true);
}

// 18) [F2] 多指/多按键交错按下：已有 activeOp 时忽略新 pointerId，直到原 pointerId 抬起
{
  const h = createHarness();
  h.titleEl.dispatch({ type: "pointerdown", pointerId: 31, button: 0, clientX: 900, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 31, clientX: 750, clientY: 320 }); // dx=-150, dy=-80
  // 第二指轻点另一个手柄并立刻抬起
  h.rzHandles.w.dispatch({ type: "pointerdown", pointerId: 32, button: 0, clientX: 674, clientY: 350 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 32, clientX: 674, clientY: 350 });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), true);
  // 第一指继续拖动并抬起，最终保存第一指的完整位置
  h.win.dispatchWindow({ type: "pointermove", pointerId: 31, clientX: 700, clientY: 280 });
  h.win.dispatchWindow({ type: "pointerup", pointerId: 31, clientX: 700, clientY: 280 });
  assert.strictEqual(h.maskEl.classList.contains("is-dragging"), false);
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiPos"]), { left: 624, bottom: 154 });
}

// 19) [F3] 320px 极窄视口下从西侧 (.ai-rz-w) 缩放：右边缘钉死，左边缘 >= 8，宽度与 CSS 上限一致
{
  const h = createHarness({ vw: 320, vh: 700 }); // cssCap = 296, left = 320 - 16 - 296 = 8, right = 304
  const rect0 = h.maskEl.getBoundingClientRect();
  assert.strictEqual(rect0.width, 296);
  assert.strictEqual(rect0.right, 304);
  h.rzHandles.w.dispatch({ type: "pointerdown", pointerId: 41, button: 0, clientX: 8, clientY: 500 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 41, clientX: 90, clientY: 500 }); // 向右收窄 82px
  const rect1 = h.maskEl.getBoundingClientRect();
  assert.strictEqual(rect1.width, 214);
  assert.strictEqual(rect1.right, 304); // 右边缘钉死
  assert.strictEqual(rect1.left >= 8, true);
  h.win.dispatchWindow({ type: "pointermove", pointerId: 41, clientX: -120, clientY: 500 }); // 试图向左扩穿视口
  const rect2 = h.maskEl.getBoundingClientRect();
  assert.strictEqual(rect2.width, 296);
  assert.strictEqual(rect2.left, 8);
  assert.strictEqual(rect2.right, 304);
  h.win.dispatchWindow({ type: "pointerup", pointerId: 41 });
  assert.deepStrictEqual(JSON.parse(h.ls["desk.aiSize"]), { width: 296, height: null });
}

// 20) [F6] 首次拖动期间浏览器视口缩小，继续向右移动并松手不会拖出新视口或保存越界坐标
{
  const h = createHarness({ vw: 1280, vh: 800 });
  h.titleEl.dispatch({ type: "pointerdown", pointerId: 51, button: 0, clientX: 900, clientY: 400 });
  h.win.dispatchWindow({ type: "pointermove", pointerId: 51, clientX: 920, clientY: 400 });
  h.win.setViewport(900, 800); // 拖动途中视口缩窄至 900 -> maxLeft = 900 - 440 - 8 = 452
  h.win.dispatchWindow({ type: "pointermove", pointerId: 51, clientX: 1100, clientY: 400 });
  assert.strictEqual(h.maskEl.style.left, "452px");
  h.win.dispatchWindow({ type: "pointerup", pointerId: 51, clientX: 1100, clientY: 400 });
  assert.strictEqual(JSON.parse(h.ls["desk.aiPos"]).left <= 452, true);
}

console.log("ai_drag_vm_ok");
"""
    proc = subprocess.run([node, "-e", script, str(ai_drag_js), str(ai_chat_js)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ai_drag_vm_ok" in proc.stdout
