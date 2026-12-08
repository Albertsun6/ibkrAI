"""全站总额字段整数截断、右上角微圆点角标、悬停精确值与存量配置迁移回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from ibkr_engine.table_config import CURRENT_TRUNC_V, load_desk_tables, normalize_desk_table, save_desk_table

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def test_table_config_migrates_legacy_positions_trunc_int_and_preserves_v2_toggle(tmp_path: Path):
    path = tmp_path / "desk_tables.json"
    # 1) 旧版落盘（无 trunc_v 且 trunc_int=false）应平滑迁移为默认开启 trunc_int=True
    path.write_text(
        json.dumps({"positions": {"order": ["symbol", "mv"], "hidden": [], "widths": {}, "preset": "standard", "trunc_int": False, "group_by": "flat", "hide_locked": True}}),
        encoding="utf-8",
    )
    loaded = load_desk_tables(path)
    assert loaded["positions"]["trunc_int"] is True
    assert loaded["positions"]["trunc_v"] == CURRENT_TRUNC_V

    # 2) 升级后用户显式关闭（带 trunc_v=2, trunc_int=False）必须持久化保留 False
    saved = save_desk_table(path, "positions", {"trunc_int": False, "trunc_v": CURRENT_TRUNC_V})
    assert saved["trunc_int"] is False
    assert load_desk_tables(path)["positions"]["trunc_int"] is False

    # 3) 其他页面仍默认 False
    assert normalize_desk_table("orders", {})["trunc_int"] is False


def test_trunc_money_precision_dom_stability_and_generalization_in_node():
    node = shutil.which("node")
    assert node, "需要 node 运行前端回归脚本"
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

// 构建轻量 DOM 以校验 patchTableBody 原地节点复用与 #tipx 实时同步
function makeNode(tag, text) {
  const n = {
    nodeType: tag === "#text" ? 3 : 1,
    tagName: tag === "#text" ? "" : tag.toUpperCase(),
    _attrs: {},
    _text: text || "",
    childNodes: [],
    parentNode: null,
    classList: {
      add(c) { const s = new Set((n.className || "").split(/\s+/).filter(Boolean)); s.add(c); n.className = [...s].join(" "); },
      remove(c) { const s = new Set((n.className || "").split(/\s+/).filter(Boolean)); s.delete(c); n.className = [...s].join(" "); },
      contains(c) { return (n.className || "").split(/\s+/).includes(c); },
    },
    get attributes() { return Object.keys(n._attrs).map((name) => ({ name, value: n._attrs[name] })); },
    setAttribute(k, v) { n._attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(n._attrs, k) ? n._attrs[k] : null; },
    removeAttribute(k) { delete n._attrs[k]; },
    get className() { return n._attrs.class || ""; },
    set className(v) { if (v) n._attrs.class = String(v); else delete n._attrs.class; },
    get children() { return n.childNodes.filter((c) => c.nodeType === 1); },
    get firstChild() { return n.childNodes[0] || null; },
    get nodeValue() { return n._text; },
    set nodeValue(v) { n._text = String(v); },
    get textContent() { return n.nodeType === 3 ? n._text : n.childNodes.map((c) => c.textContent).join(""); },
    set textContent(v) {
      if (n.nodeType === 3) { n._text = String(v); return; }
      n.childNodes = [];
      const t = makeNode("#text", String(v));
      t.parentNode = n;
      n.childNodes.push(t);
    },
    appendChild(c) { c.parentNode = n; n.childNodes.push(c); return c; },
    insertBefore(c, ref) {
      const idx = n.childNodes.indexOf(c);
      if (idx >= 0) n.childNodes.splice(idx, 1);
      c.parentNode = n;
      const rIdx = ref ? n.childNodes.indexOf(ref) : -1;
      if (rIdx >= 0) n.childNodes.splice(rIdx, 0, c);
      else n.childNodes.push(c);
      return c;
    },
    removeChild(c) { const i = n.childNodes.indexOf(c); if (i >= 0) n.childNodes.splice(i, 1); c.parentNode = null; },
    get innerHTML() {
      return n.childNodes.map((c) => {
        if (c.nodeType === 3) return c._text;
        const attrs = Object.keys(c._attrs).map((k) => ` ${k}="${c._attrs[k]}"`).join("");
        return `<${c.tagName.toLowerCase()}${attrs}>${c.innerHTML}</${c.tagName.toLowerCase()}>`;
      }).join("");
    },
    set innerHTML(html) {
      n.childNodes = [];
      // 极简解析 tr/td/span
      const str = String(html || "");
      const stack = [n];
      const re = /<\/?([a-zA-Z0-9]+)([^>]*)>|([^<]+)/g;
      let m;
      while ((m = re.exec(str))) {
        if (m[3] != null) {
          const t = makeNode("#text", m[3]);
          stack[stack.length - 1].appendChild(t);
        } else if (m[0].startsWith("</")) {
          if (stack.length > 1) stack.pop();
        } else {
          const el = makeNode(m[1]);
          const attrRe = /([a-zA-Z0-9_-]+)="([^"]*)"/g;
          let am;
          while ((am = attrRe.exec(m[2] || ""))) el.setAttribute(am[1], am[2]);
          stack[stack.length - 1].appendChild(el);
          stack.push(el);
        }
      }
    },
  };
  return n;
}

const tipx = makeNode("div");
tipx.setAttribute("id", "tipx");
tipx.className = "tipx on";

const w = {
  window: null,
  document: {
    readyState: "complete",
    addEventListener() {},
    getElementById(id) { return id === "tipx" ? tipx : null; },
    createElement(tag) { return makeNode(tag); },
    querySelector() { return null; },
  },
  localStorage: { _m: {}, getItem(k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; }, setItem(k, v) { this._m[k] = String(v); } },
  setTimeout, clearTimeout,
};
w.window = w;
vm.createContext(w);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), w); // desk-core.js
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), w); // desk-table.js
vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), w); // desk-books-orders.js

const DC = w.DeskCore;
const DT = w.DeskTable;
const DO = w.DeskOrdersHelper;

// 1) 核心浮点与截断边界
assert.deepEqual(
  DC.fmtTruncMoneyParts(45999.9999999999, { trunc: true, signed: false }),
  { shown: "46,000", exact: "46,000.00", hasFrac: false, tone: "up", whole: 46000 }
);
assert.deepEqual(
  DC.fmtTruncMoneyParts(46100.0, { trunc: true, signed: false }),
  { shown: "46,100", exact: "46,100.00", hasFrac: false, tone: "up", whole: 46100 }
);
const pFrac = DC.fmtTruncMoneyParts(54594.06, { trunc: true, signed: false });
assert.strictEqual(pFrac.shown, "54,594");
assert.strictEqual(pFrac.exact, "54,594.06");
assert.strictEqual(pFrac.hasFrac, true);

const pSubCent = DC.fmtTruncMoneyParts(1.999, { trunc: true, signed: true });
assert.strictEqual(pSubCent.shown, "+1");
assert.strictEqual(pSubCent.exact, "+1.999");
assert.strictEqual(pSubCent.hasFrac, true);

const pNegZero = DC.fmtTruncMoneyParts(-0.45, { trunc: true, signed: true });
assert.strictEqual(pNegZero.shown, "0");
assert.strictEqual(pNegZero.exact, "-0.45");
assert.strictEqual(pNegZero.hasFrac, true);
assert.strictEqual(pNegZero.tone, "");
const negZeroHtml = DC.fmtTruncMoneyHtml(-0.45, { trunc: true, signed: true, cls: "num", autoTone: true });
assert(!negZeroHtml.includes("down") && negZeroHtml.includes(">0</span>") && negZeroHtml.includes('data-tip="精确值 -0.45"'), negZeroHtml);

// 2) fmtQty 修复 -0 漏洞
assert(DT.fmtQty(-0.45, true).html.includes(">0</span>"), DT.fmtQty(-0.45, true).html);

// 3) patchTableBody 单层 span 原位更新，保留 DOM 引用、闪烁类并实时更新 #tipx
const tbody = makeNode("tbody");
const row1 = `<tr data-row-key="STK|NVDA"><td>${DC.fmtTruncMoneyHtml(-3710.03, { trunc: true, signed: true, cls: "num", autoTone: true })}</td></tr>`;
DC.patchTableBody(tbody, row1);
const td0 = tbody.children[0].children[0];
const span0 = td0.children[0];
td0.classList.add("td-flash-down");
tipx._for = span0;
tipx.textContent = span0.getAttribute("data-tip");

const row2 = `<tr data-row-key="STK|NVDA"><td>${DC.fmtTruncMoneyHtml(-3715.80, { trunc: true, signed: true, cls: "num", autoTone: true })}</td></tr>`;
DC.patchTableBody(tbody, row2);
assert.strictEqual(tbody.children[0].children[0].children[0], span0, "span node must be reused in-place");
assert.strictEqual(span0.textContent, "-3,715");
assert.strictEqual(span0.getAttribute("data-tip"), "精确值 -3,715.80");
assert.strictEqual(tipx.textContent, "精确值 -3,715.80", "live tooltip must stay in sync");
assert(td0.classList.contains("td-flash-down"), "flash class must be preserved");

// 4) 实时成交明细：成交额与已实现盈亏截断带角标，成交均价与手续费保持 2 位小数
const fillsHtml = DO.fillsBodyHtml([
  { exec_id: "e1", symbol: "NVDA", side_zh: "卖出", qty: 100, price: 135.42, proceeds: 13542.65, commission: 1.05, realized_pnl: 892.34, exchange: "NASDAQ", order_id_zh: "101", source_zh: "合天" },
], "");
assert(fillsHtml.includes("135.42"), "price must keep 2 decimals: " + fillsHtml);
assert(fillsHtml.includes("1.05"), "commission must keep 2 decimals: " + fillsHtml);
assert(fillsHtml.includes('data-tip="精确值 13,542.65">13,542</span>'), "proceeds should truncate with dot: " + fillsHtml);
assert(fillsHtml.includes('data-tip="精确值 +892.34">+892</span>'), "realized_pnl should truncate with dot: " + fillsHtml);

// 5) desk-table.js 旧 localStorage trunc_v 缺失平滑迁移
w.localStorage.setItem("desk.tbl:positions", JSON.stringify({ order: [], hidden: [], widths: {}, preset: "standard", trunc_int: false, group_by: "flat", hide_locked: true }));
const posSchema = { columns: [{ k: "symbol" }, { k: "mv" }], presets: [{ id: "standard", columns: ["symbol", "mv"] }] };
assert.strictEqual(DT.getState("positions", posSchema).trunc_int, true, "legacy localStorage trunc_int=false should migrate to true");
DT.setState("positions", { trunc_int: false, trunc_v: 2 }, posSchema);
assert.strictEqual(DT.getState("positions", posSchema).trunc_int, false, "v2 explicit false should persist");

console.log("TRUNC_TOTAL_AMOUNTS_OK");
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-core.js"), str(STATIC / "desk-table.js"), str(STATIC / "desk-books-orders.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "TRUNC_TOTAL_AMOUNTS_OK" in proc.stdout
