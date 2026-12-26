"""记账（bookkeeping.js）与收益报告（ledger.js）弹窗接入 DeskCore LIFO Esc 栈、状态跃迁防重绘篡改、IME 229 及离页清栈测试。"""

from __future__ import annotations

import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def _run_node(code: str) -> str:
    res = subprocess.run(
        ["node", "-e", code, str(STATIC)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert res.returncode == 0, f"Node test failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    return res.stdout


def test_bookkeeping_and_ledger_esc_stack_lifo_ime_dialog_and_hashchange():
    out = _run_node(
        r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const staticDir = process.argv[1];

function makeEl(id, tag) {
  const listeners = {};
  const attrs = {};
  const cls = new Set();
  const el = {
    id: id || "",
    tagName: (tag || "DIV").toUpperCase(),
    hidden: false,
    innerHTML: "",
    textContent: "",
    className: "",
    style: {},
    classList: {
      add: (...c) => c.forEach((x) => cls.add(x)),
      remove: (...c) => c.forEach((x) => cls.delete(x)),
      contains: (x) => cls.has(x),
    },
    setAttribute: (k, v) => { attrs[k] = String(v); },
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    hasAttribute: (k) => k in attrs,
    addEventListener: (ev, fn, cap) => { (listeners[ev] = listeners[ev] || []).push({ fn, cap: !!cap }); },
    dispatchEvent: (ev) => {
      const list = (listeners[ev.type] || []).slice();
      for (const h of list) {
        if (ev._stopped) break;
        h.fn(ev);
      }
    },
    querySelector: () => null,
    querySelectorAll: () => [],
    closest: () => null,
    _listeners: listeners,
  };
  return el;
}

const docListeners = {};
const winListeners = {};
const elements = {
  "bookkeeping-root": makeEl("bookkeeping-root"),
  "ledger-root": makeEl("ledger-root"),
  "history-panel": makeEl("history-panel"),
};
let openDialogEl = null;

const doc = {
  body: makeEl("body", "BODY"),
  documentElement: makeEl("html", "HTML"),
  getElementById: (id) => elements[id] || null,
  querySelector: (sel) => (sel === "dialog[open]" ? openDialogEl : null),
  querySelectorAll: () => [],
  createElement: (tag) => makeEl("", tag),
  addEventListener: (ev, fn, cap) => { (docListeners[ev] = docListeners[ev] || []).push({ fn, cap: !!cap }); },
  dispatchKeydown: (ev) => {
    ev.type = "keydown";
    ev.preventDefault = () => { ev.defaultPrevented = true; };
    ev.stopImmediatePropagation = () => { ev._stopped = true; };
    const list = (docListeners.keydown || []).slice();
    for (const h of list.filter((x) => x.cap)) { if (ev._stopped) break; h.fn(ev); }
    for (const h of list.filter((x) => !x.cap)) { if (ev._stopped) break; h.fn(ev); }
  },
};

const win = {
  document: doc,
  location: { hash: "#bookkeeping", search: "", pathname: "/" },
  localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  sessionStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  addEventListener: (ev, fn) => { (winListeners[ev] = winListeners[ev] || []).push(fn); },
  dispatchEvent: (ev) => { (winListeners[ev.type] || []).forEach((fn) => fn(ev)); },
  setTimeout, clearTimeout, console, URLSearchParams, Date, Math, JSON, Object, Array, Number, String, Boolean, Promise,
  fetch: () => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({
      ok: true,
      people: [{ id: "me", name: "我", active: true, is_default: true }],
      entries: [],
      summary: {},
      round_trips: [{ round_trip_id: "rt1", symbol: "AAPL", linked_orders: [{ order_key: "ok1", symbol: "AAPL", fills: [] }] }],
      open_lots: [],
      fills: [{ order_key: "ok1", symbol: "AAPL", fills: [] }],
      cards: {},
      symbols: [],
      cutoff_date: "2026-12-14",
      earliest_date: "2026-01-01",
    }),
  }),
};
win.window = win;
win.globalThis = win;

vm.createContext(win);
for (const file of ["desk-core.js", "desk-ui.js", "owner-change.js", "ledger-detail.js", "bookkeeping.js", "ledger.js"]) {
  vm.runInContext(fs.readFileSync(path.join(staticDir, file), "utf8"), win, { filename: file });
}

// 1) Bookkeeping: 底层 ai-dock + 顶层记一笔弹窗 -> IME 229 / dialog[open] 不误关 -> Esc 先关弹窗再关 ai-dock
let aiDockClosed = 0;
win.DeskCore.pushEsc("ai-dock", () => { aiDockClosed += 1; });
const pf = win.BookkeepingPage.prefillEntry({ note: "测试费用", open_modal: true });
assert.strictEqual(pf.modal_open, true);
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, true);

// 重复 paint() 不得破坏栈状态
win.BookkeepingPage.render();
// 中文输入法组词态 Esc 不得关闭弹窗
doc.dispatchKeydown({ key: "Escape", isComposing: true, keyCode: 229 });
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, true);
// 原生 <dialog open> 存在时让路不关闭
openDialogEl = { open: true };
doc.dispatchKeydown({ key: "Escape", isComposing: false, keyCode: 27 });
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, true);
openDialogEl = null;

// 正常第 1 次 Esc：只关记一笔弹窗，不动底层 ai-dock
doc.dispatchKeydown({ key: "Escape", isComposing: false, keyCode: 27 });
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, false);
assert.strictEqual(aiDockClosed, 0);

// hashchange 离页自动清栈：重新打开弹窗后切去 #orders，应自动关窗并出栈
win.BookkeepingPage.prefillEntry({ note: "离页测试", open_modal: true });
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, true);
win.location.hash = "#orders";
win.dispatchEvent({ type: "hashchange" });
assert.strictEqual(win.BookkeepingPage._state.addModalOpen, false);

// 此时按 Esc 应直接关底层 ai-dock（证明 bookkeeping-add-modal 已干净出栈）
doc.dispatchKeydown({ key: "Escape", isComposing: false, keyCode: 27 });
assert.strictEqual(aiDockClosed, 1);

// 2) Ledger: 验证源码已移除私自冒泡 Escape 监听，并测试 4 层 LIFO（ai-dock -> ledger-detail -> ledger-fills-modal -> desk-col-modal）且重复 paint() 不改层级
const ledgerSrc = fs.readFileSync(path.join(staticDir, "ledger.js"), "utf8");
assert(!ledgerSrc.includes('ev.key === "Escape"'), "ledger.js 不得保留私自 keydown Escape 监听");

(async () => {
  win.location.hash = "#returns";
  await win.LedgerPage.refresh();
  let dock2 = 0, colModalClosed = 0;
  win.DeskCore.pushEsc("ai-dock", () => { dock2 += 1; });

  // 模拟点击打开已实现详情 (ledger-detail)
  const clickHost = (attr, val) => {
    const fakeBtn = { getAttribute: (k) => (k === attr ? val : null), hasAttribute: () => false, closest: (s) => (s === `[${attr}]` ? fakeBtn : null) };
    elements["ledger-root"].dispatchEvent({ type: "click", target: fakeBtn, stopPropagation: () => {} });
  };
  clickHost("data-lg-rt", "rt1");
  // 再点关联挂单打开拆单弹窗 (ledger-fills-modal)
  clickHost("data-ld-open-order", "ok1");
  // 期间底层异步刷新重复调用 refresh() 触发重绘，不得把 ledger-detail 顶到顶层
  await win.LedgerPage.refresh();
  // 再叠加第 4 层列设置弹窗
  win.DeskCore.pushEsc("desk-col-modal", () => { colModalClosed += 1; });

  // 第 1 次 Esc -> 仅关 desk-col-modal
  doc.dispatchKeydown({ key: "Escape", keyCode: 27 });
  assert.strictEqual(colModalClosed, 1);
  assert.strictEqual(dock2, 0);
  // 第 2 次 Esc -> 仅关 ledger-fills-modal（弹窗消失，仍停留在详情子层）
  doc.dispatchKeydown({ key: "Escape", keyCode: 27 });
  assert.strictEqual(dock2, 0);
  // 第 3 次 Esc -> 退出 ledger-detail 回到报告主表
  doc.dispatchKeydown({ key: "Escape", keyCode: 27 });
  assert.strictEqual(dock2, 0);
  // 第 4 次 Esc -> 关底层 ai-dock
  doc.dispatchKeydown({ key: "Escape", keyCode: 27 });
  assert.strictEqual(dock2, 1);

  console.log("OK_BK_LEDGER_ESC_LIFO");
})().catch((e) => { console.error(e); process.exit(1); });
"""
    )
    assert "OK_BK_LEDGER_ESC_LIFO" in out
