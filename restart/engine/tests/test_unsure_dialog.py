"""「说不清的单」弹窗：真的加载页面脚本，点一遍撤单和已处理。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"
RUN = r"""
const fs = require("fs"), vm = require("vm"), out = { calls: [], toasts: [], html: [], asked: [] };
const on = {}, box = {};
let answers = JSON.parse(process.argv[2]);
const el = { set innerHTML(v) { out.html.push(v); }, addEventListener(t, f) { box[t] = f; }, remove() { out.closed = true; }, setAttribute() {}, querySelector: () => null, querySelectorAll: () => [], style: {}, classList: { toggle() {}, add() {}, remove() {} } };
const root = { getAttribute: () => null, setAttribute() {}, querySelector: () => null, querySelectorAll: () => [], appendChild() {}, classList: { toggle() {} } };
const w = {
  DeskCore: { esc: String, csrfToken: () => "t", pushEsc() {}, popEsc() {}, toast: (m, k) => out.toasts.push([m, k]),
    apiJson(url, o) { out.calls.push([url, o || null]); return Promise.resolve(answers.shift()); } },
  DeskUI: { modal: (o) => o.title + o.bodyHtml, button: (o) => "<button " + o.attr + ">" + o.label + "</button>", confirm(o) { out.asked.push(o.title); o.onOk(); } },
  fetch: () => new Promise(() => {}), setTimeout, clearTimeout, setInterval() {}, addEventListener() {},
};
w.document = { readyState: "complete", createElement: () => el, body: { appendChild() {} }, getElementById: (id) => (id === "fill-notices" ? root : null), querySelector: () => null, querySelectorAll: () => [], addEventListener(t, f) { (on[t] = on[t] || []).push(f); } };
w.window = w; w.global = w; w.globalThis = w; w.console = console;
vm.createContext(w);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), w);
const hit = (sel, attrs) => ({ closest: (s) => (s === sel ? { getAttribute: (k) => attrs[k] } : null), hasAttribute: () => false, getAttribute: () => null });
(async () => {
  const open = hit("[data-unsure-open]", {});
  on.click.forEach((f) => f({ target: open, preventDefault() {}, stopPropagation() {} }));
  await new Promise((r) => setTimeout(r, 10));
  if (process.argv[3] && box.click) box.click({ target: hit("[data-unsure]", { "data-i": "0", "data-unsure": process.argv[3] }) });
  await new Promise((r) => setTimeout(r, 10));
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""
ROW = {"cmd_id": "c1", "idx": 0, "order_id": 9, "symbol": "ABCD", "side": "BUY", "qty": 5, "price": 10}


def go(answers, how=""):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    p = subprocess.run(["node", "-e", RUN, str(WEB / "fill-notices.js"), json.dumps(answers), how], capture_output=True, text=True, timeout=20)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


@pytest.mark.parametrize("how,title", [("cancel", "撤单"), ("done", "已处理")])
def test_each_way_out_sends_what_was_picked(how, title):
    got = go([{"ok": True, "rows": [ROW]}, {"ok": True, "message": "好了"}, {"ok": True, "rows": []}], how)
    assert got["calls"][1] == ["/api/order-desk/unsure", {"method": "POST", "json": {"cmd_id": "c1", "idx": 0, "how": how}}]
    assert "ABCD" in got["html"][0] and got["asked"] == [title] and got["toasts"] == [["好了", "ok"]] and got["closed"]


def test_failure_is_said_out_loud():
    assert go([{"ok": False, "error": "网络异常"}])["toasts"] == [["网络异常", "warn"]]
    got = go([{"ok": True, "rows": [ROW]}, {"ok": False, "message": "盈透没回话"}, {"ok": True, "rows": [ROW]}], "cancel")
    assert got["toasts"] == [["盈透没回话", "warn"]] and not got.get("closed")
