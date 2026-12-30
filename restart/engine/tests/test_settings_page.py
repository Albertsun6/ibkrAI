"""设置页：左边六类，每个框只归一类；旧网址转到新位置；AI 定位到别的类时先切过去。"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.ai_ui_catalog import FOCUS_BOX_CHOICES
from ibkr_engine.web.app import create_app

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
CATS = {"features", "trade", "account", "text", "system", "diag"}

SCRIPT = r"""
const fs = require("fs"), vm = require("vm");
const boxes = JSON.parse(process.argv[2]), opened = [], timers = [];
function node(cls) {
  const kids = {}, off = new Set();
  return { className: cls || "", attrs: {}, hidden: false, innerHTML: "", scrolled: 0, firstChild: null,
    setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; },
    insertBefore(el) { kids["." + el.className] = el; },
    querySelector(s) { return s === ".panel" ? (this.panel = this.panel || node("panel")) : kids[s] || null; },
    querySelectorAll() { return this.boxes || []; }, scrollIntoView() { this.scrolled += 1; },
    classList: { toggle(c, on) { on ? off.add(c) : off.delete(c); }, contains: (c) => off.has(c) } };
}
const byId = { "page-status": node(), "page-pacing": node(), "page-help": node() };
byId["page-status"].boxes = Object.keys(boxes).map((id) => {
  const b = node(); b.attrs["data-set"] = boxes[id]; b.closest = () => b; return (byId[id] = b);
});
const listeners = {};
const win = { location: { hash: process.argv[3] }, setTimeout: (fn) => timers.push(fn),
  document: { readyState: "complete", getElementById: (id) => byId[id] || null, createElement: () => node(), addEventListener() {} },
  addEventListener(n, fn) { listeners[n] = fn; },
  DeskBooksOverview: { openMargin: () => opened.push("margin") }, DeskSystemHub: { openDaily: () => opened.push("daily") } };
win.history = { replaceState(_a, _b, h) { win.location.hash = h; } };
win.window = win;
vm.createContext(win);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), win);
timers.forEach((fn) => fn());
if (process.argv[4]) win.SettingsPage.showBox(process.argv[4]);
const nav = (p) => (byId["page-" + p].querySelector(".set-nav").innerHTML.match(/class="on"[^>]*>([^<]+)/) || [])[1];
console.log(JSON.stringify({ hash: win.location.hash, opened, status: nav("status"), pacing: nav("pacing"), help: nav("help"),
  shown: Object.keys(boxes).filter((id) => !byId[id].classList.contains("set-off")), scrolled: Object.keys(boxes).filter((id) => byId[id].scrolled) }));
"""


def _boxes(engine) -> dict[str, str]:
    html = TestClient(create_app(engine)).get("/").text
    status = html.split('id="page-status"', 1)[1].split('id="page-help"', 1)[0]
    return dict(re.findall(r'<div class="grokbot-box" id="([\w-]+)" data-set="(\w+)"', status))


def _open(boxes: dict[str, str], hash_: str, box: str = "") -> dict:
    node = shutil.which("node")
    assert node
    out = subprocess.run([node, "-e", SCRIPT, str(STATIC / "settings-page.js"), json.dumps(boxes), hash_, box], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_every_box_has_a_category_and_every_category_opens(engine):
    boxes = _boxes(engine)
    status = TestClient(create_app(engine)).get("/").text.split('id="page-status"', 1)[1].split('id="page-help"', 1)[0]
    assert status.count('class="grokbot-box"') == len(boxes)
    assert set(boxes.values()) == CATS
    for cat in CATS:
        assert set(_open(boxes, f"#status?tab={cat}")["shown"]) == {k for k, v in boxes.items() if v == cat}


def test_old_addresses_land_on_new_places(engine):
    boxes = _boxes(engine)
    assert _open(boxes, "#risk")["hash"] == "#positions" and _open(boxes, "#risk")["opened"] == ["margin"]
    assert _open(boxes, "#reports")["hash"] == "#returns" and _open(boxes, "#reports")["opened"] == ["daily"]
    for old in ("#status", "#pacing", "#help?s=names"):
        assert _open(boxes, old)["hash"] == old
    got = _open(boxes, "#status")
    assert (got["status"], got["pacing"], got["help"]) == ("诊断", "诊断", "系统")


def test_ai_can_reach_every_box_from_another_category(engine):
    boxes = _boxes(engine)
    targets = {b for b in FOCUS_BOX_CHOICES if b not in {"presets-box", "version-box"}} | {"feature-settings-box"}
    assert targets <= set(boxes)
    for box in targets:
        got = _open(boxes, "#status?tab=" + ("trade" if boxes[box] != "trade" else "diag"), box)
        assert box in got["shown"] and got["scrolled"] == [box]
        assert got["hash"] == "#status?tab=" + boxes[box]


def test_packaged_install_adds_import_and_backup(engine, monkeypatch):
    from ibkr_engine.web.app import TEMPLATES

    assert "backup-box" not in _boxes(engine) and 'data-open-transfer="import"' not in TestClient(create_app(engine)).get("/").text
    monkeypatch.setitem(TEMPLATES.env.globals, "packaged", lambda: True)
    boxes = _boxes(engine)
    assert [k for k, v in boxes.items() if v == "system"] == ["version-info-box", "transfer-box", "backup-box"]
    assert 'data-open-transfer="import"' in TestClient(create_app(engine)).get("/").text
