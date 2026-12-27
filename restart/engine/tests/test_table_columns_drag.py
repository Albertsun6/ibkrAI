"""公共表格：操作列（关注/排序）可换位、可调宽；每列都有存过的宽度时不再撑满整行。"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ibkr_engine.table_config import DESK_TABLE_PAGES

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"


def test_auto_trade_columns_are_saved_on_server():
    assert "auto_trade" in DESK_TABLE_PAGES


def test_act_column_moves_and_resizes():
    node = shutil.which("node")
    if not node:
        pytest.skip("没有 node")
    script = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const win = { localStorage: { getItem() { return null; }, setItem() {} }, document: { addEventListener() {} }, addEventListener() {}, removeEventListener() {},
  setTimeout() { return 1; }, clearTimeout() {} };
win.window = win;
vm.createContext(win);
["desk-core.js", "desk-table.js"].forEach((f) => vm.runInContext(fs.readFileSync(path.join(process.argv[1], f), "utf8"), win, { filename: f }));
const DT = win.DeskTable;
const schema = { columns: [{ k: "a", t: "A", w: 80, stk: 1 }, { k: "b", t: "B", w: 90 }, { k: "c", t: "C", w: 100 }] };
const act = { k: "act", t: "关注/排序", w: 88, html() { return "*"; } };
const keys = (h) => [...h.matchAll(/data-k="(\w+)"/g)].map((m) => m[1]).join(",");
function head(st) {
  const el = { style: {} };
  const html = DT.renderHeaderHtml(DT.visibleColumns(schema.columns, st), st, {}, { tableEl: el, rightCol: act });
  const body = DT.renderBodyHtml([{}], DT.visibleColumns(schema.columns, st), st, { rightCol: act, renderCell() { return ""; } });
  assert.strictEqual(keys(html), keys(body), "表头和表体列序一致");
  return { keys: keys(html), style: el.style, html };
}
DT.register("t1", schema);
let h = head(DT.getState("t1", schema));
assert.strictEqual(h.keys, "a,b,c,act");
assert(h.html.includes('data-k="act" data-dt-drag-th="1"') && h.style.minWidth === "");

// 换到 b 前面；固定列始终在最左
h = head(DT.setState("t1", { order: ["a", "act", "b", "c"] }, schema));
assert.strictEqual(h.keys, "a,act,b,c");
assert.strictEqual(head(DT.setState("t1", { order: ["act", "a", "b", "c"] }, schema)).keys, "a,act,b,c");

// 列设置弹框改顺序时不带操作列，位次要留住
DT.setState("t1", { order: ["a", "act", "b", "c"] }, schema);
assert.strictEqual(head(DT.setState("t1", { order: ["a", "c", "b"] }, schema)).keys, "a,act,c,b");

// 只有一部分列有宽度时仍撑满；全有了就按存下的宽度画
assert.strictEqual(head(DT.setState("t1", { widths: { b: 120 } }, schema)).style.minWidth, "");
h = head(DT.setState("t1", { widths: { a: 80, b: 120, c: 100, act: 150 } }, schema));
assert.strictEqual(h.style.width, "450px");
assert.strictEqual(h.style.minWidth, "0");
assert.strictEqual(head(DT.resetState("t1", schema)).keys, "a,b,c,act");
"""
    subprocess.run([node, "-e", script, str(STATIC)], check=True)
