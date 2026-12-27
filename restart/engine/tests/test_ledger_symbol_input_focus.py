"""报告页代码框：重画会换掉输入框节点，焦点、光标与输入法拼写必须保住，否则后续字母会进全局搜索。"""

from __future__ import annotations

import subprocess
from pathlib import Path

LEDGER = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "ledger.js"

SCRIPT = r"""
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const doc = { activeElement: null, getElementById: (id) => (id === "ledger-root" ? host : null), addEventListener() {} };
function symInput() {
  return {
    value: "", selectionStart: 0, selectionEnd: 0,
    hasAttribute: (k) => k === "data-sb-sym", getAttribute: () => "1",
    focus() { doc.activeElement = this; },
    setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; },
  };
}
const handlers = {};
let box = symInput(), draws = 0;
const host = {
  addEventListener: (t, fn) => { (handlers[t] = handlers[t] || []).push(fn); },
  contains: (el) => el === box,
  querySelector: (q) => (q === "[data-sb-sym]" ? box : null),
  querySelectorAll: () => [],
  hasAttribute: () => false, setAttribute() {}, getAttribute: () => null,
};
// 与浏览器一致：换掉内容就是换掉节点，被换掉的节点失去焦点
Object.defineProperty(host, "innerHTML", { set() { if (doc.activeElement === box) doc.activeElement = null; box = symInput(); draws += 1; }, get: () => "" });
const timers = [];
const ui = new Proxy({}, { get: () => () => "" });
const win = { document: doc, location: { hash: "#returns" }, addEventListener() {}, DeskUI: ui,
  setTimeout: (fn) => timers.push(fn), clearTimeout: (id) => { if (id) timers[id - 1] = null; } };
win.window = win;
const urls = [];
win.fetch = (u) => { urls.push(String(u)); return new Promise(() => {}); };
Object.assign(win, { console, URLSearchParams, Date, Intl, Promise });
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), win);
const flush = () => timers.splice(0).forEach((fn) => fn && fn());
const fire = (type, extra) => (handlers[type] || []).forEach((fn) => fn(Object.assign({ type, target: box }, extra)));

const api = win.LedgerPage;
api.boot(); api.refresh();
assert.ok(handlers.input, "已绑定输入事件");

const first = box;
box.focus(); box.value = "N"; box.setSelectionRange(1, 1);
fire("input"); flush();
assert.notStrictEqual(box, first, "重画确实换了节点");
assert.strictEqual(doc.activeElement, box, "焦点回到新的代码框");
assert.strictEqual(box.selectionStart, 1, "光标位置不变");

doc.activeElement = null;
api.refresh();
assert.strictEqual(doc.activeElement, null, "没在输入时不抢焦点");

box.focus(); box.value = "nv";
const before = box, n = draws;
fire("compositionstart"); fire("input", { isComposing: true }); flush();
api.refresh();
assert.strictEqual(box, before, "拼写途中不换节点");
assert.strictEqual(draws, n);
fire("compositionend"); flush();
assert.ok(draws > n && doc.activeElement === box, "拼完重新加载且焦点还在");
assert.ok(urls[urls.length - 1].includes("symbol=NV"), urls[urls.length - 1]);
console.log("ok");
"""


def test_symbol_box_keeps_focus_caret_and_composition():
    res = subprocess.run(["node", "-e", SCRIPT, str(LEDGER)], capture_output=True, text=True, timeout=20)
    assert res.returncode == 0, res.stderr
