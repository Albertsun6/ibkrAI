"""#217 昨收不用当天日 K。#218 行情过期时价格变灰、连接点变红，指数涨跌是 --。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.models import Quote

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
DESK = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
LONG = WEB / "static" / "desk-longbridge.js"


def _write_bars(data_dir: Path, symbol: str, bars: list[dict]) -> None:
    path = market_cache_file(cache_dir_for(data_dir), symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"bars": bars}), encoding="utf-8")


def test_disconnected_quotes_use_prior_close_and_blank_indices(engine, fake, clock):
    clock.instant = datetime(2026, 10, 8, 14, 0, tzinfo=timezone.utc)
    day = "2026-10-08"
    prior = [
        {"date": "2026-10-07", "close": 10},
        {"date": day, "close": 10.5},
    ]
    _write_bars(engine.cfg.data_dir, "NOK", prior)
    _write_bars(
        engine.cfg.data_dir,
        "DIA",
        [{"date": "2026-10-07", "close": 400}, {"date": day, "close": 450}],
    )
    _write_bars(engine.cfg.data_dir, "QQQ", [{"date": day, "close": 480}])
    _write_bars(
        engine.cfg.data_dir,
        "SPY",
        [{"date": "2026-10-07", "close": 550}, {"date": day, "close": 560}],
    )
    fake._connected = False
    fake.session_marks = lambda: {
        "NOK": {"_day": day, "rth": 10.8},
        "DIA": {"_day": day, "rth": 450},
        "QQQ": {"_day": day, "rth": 480},
        "SPY": {"_day": day, "rth": 560},
    }
    engine.set_desk_market_data(active=True, symbols=["NOK"], indices=True)
    body = engine.desk_quotes()
    assert body["connected"] is False
    assert body["stale"] is True
    assert body["session"]["stale"] is True
    assert body["session"]["label"] == "盘中"
    nok = body["rows"][0]
    assert nok["symbol"] == "NOK"
    assert nok["last"] == 10.8
    assert nok["prev"] == 10
    assert nok["label"] == ""
    assert nok["stale"] is True
    assert nok["pct"] == pytest_approx((10.8 - 10) / 10 * 100)
    by_key = {row["key"]: row for row in body["indices"]}
    assert list(by_key) == ["DIA", "QQQ", "SPY"]
    for key in ("DIA", "QQQ", "SPY"):
        row = by_key[key]
        assert row["stale"] is True
        assert row["pct"] is None
        assert row["chg"] is None
        assert row["label"] != "盘中"
        assert "行情" not in str(row)
    assert by_key["DIA"]["last"] == 450
    assert by_key["DIA"]["prev"] == 400
    assert by_key["QQQ"]["prev"] is None
    assert by_key["SPY"]["prev"] == 550

    fake._connected = True
    fake.set_quotes([Quote("NOK", 1, last=11, close=10.2)])
    fake.session_marks = lambda: {"NOK": {"_day": day, "rth": 11}}
    live = engine.desk_quotes()
    assert live["connected"] is True
    assert live["stale"] is False
    assert live["session"].get("stale") is not True
    fresh = live["rows"][0]
    assert fresh["prev"] == 10.2
    assert fresh["label"] == "盘中"
    assert fresh["pct"] == pytest_approx((11 - 10.2) / 10.2 * 100)
    assert live["indices"][0]["pct"] is not None or live["indices"][0]["last"] is None or live["indices"][0].get("prior_close") is True


def test_status_bar_grays_price_and_turns_the_dot_red():
    assert ".statusbar .dot.off { background: var(--c-down); }" in CSS
    pull = DESK.split("function pullQuotes", 1)[1].split("function flashCell", 1)[0]
    assert 'setAttribute("data-connected", "0")' in pull
    assert "body.connected === false" in pull
    assert "body.stale === true" in pull
    status = DESK.split("function renderStatus()", 1)[1].split("function loadMetrics", 1)[0]
    assert "美股" not in status
    assert "行情过期" not in status
    assert "未连接" not in status
    assert "断线" not in status
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(WEB / "static" / "desk.js")], check=True)
    subprocess.run([node, "--check", str(LONG)], check=True)
    proc = subprocess.run([node, "-e", _NODE, str(WEB / "static" / "desk.js"), str(LONG)], capture_output=True, text=True)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def pytest_approx(value):
    import pytest

    return pytest.approx(value, rel=1e-4)


_NODE = r"""
const fs = require("fs");
const vm = require("vm");
const els = {};
function el(id) {
  if (!els[id]) els[id] = {
    id: id,
    innerHTML: "",
    textContent: "",
    attrs: {},
    getAttribute(name) { return this.attrs[name] == null ? null : this.attrs[name]; },
    setAttribute(name, value) { this.attrs[name] = String(value); },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } }
  };
  return els[id];
}
el("desk-status").setAttribute("data-connected", "0");
const sandbox = {
  document: {
    readyState: "loading",
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    getElementById(id) { return els[id] || null; },
    addEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; }
  },
  localStorage: { getItem() { return null; }, setItem() {} },
  location: { hash: "", pathname: "/" },
  navigator: { sendBeacon() { return false; } },
  console: console,
  setTimeout() { return 1; },
  clearTimeout() {},
  setInterval() { return 1; },
  clearInterval() {},
  fetch() { return Promise.resolve({ ok: false, json() { return Promise.resolve(null); } }); },
  __DESK_TEST: true
};
sandbox.window = sandbox;
vm.createContext(sandbox);
const path = require("path");
const staticDir = path.dirname(process.argv[1]);
["desk-picks-data.js", "desk-detail.js", "desk-grid.js", "desk-nav.js", "desk-cmd.js", "desk-stock-view.js"].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), sandbox, { filename: f });
});
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), sandbox, { filename: "desk.js" });
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), sandbox, { filename: "desk-longbridge.js" });
const panel = sandbox.DeskPanel;
const lb = sandbox.DeskLongbridge;
if (!panel || !panel.renderStatus || !panel.priceTone || !lb) throw new Error("missing exports");
if (panel.priceTone({ stale: true, pct: 1.2, label: "盘中" }) !== "dly") throw new Error("stale tone");
if (panel.priceTone({ pct: 1.2 }) !== "up") throw new Error("up tone");
if (panel.priceTone({ delayed: true, pct: -1 }) !== "down dly") throw new Error("delayed tone");
panel.setIndices([
  { key: "DIA", symbol: "DIA", last: 450, pct: 0.02, label: "盘中", stale: true },
  { key: "QQQ", symbol: "QQQ", last: 480, pct: null, chg: null, label: "", stale: true },
  { key: "SPY", symbol: "SPY", last: 560, pct: 1.1, label: "盘中", stale: true }
]);
panel.renderStatus();
const down = els["desk-status"].innerHTML;
["美东", "香港", "dot off"].forEach(function (bit) {
  if (down.indexOf(bit) < 0) throw new Error("missing " + bit + " in " + down);
});
["美股", "DIA", "QQQ", "SPY", "盘中", "行情过期", "未连接", "断线"].forEach(function (bit) {
  if (down.indexOf(bit) >= 0) throw new Error("unexpected " + bit + " in " + down);
});
els["desk-status"].setAttribute("data-connected", "1");
panel.renderStatus();
const up = els["desk-status"].innerHTML;
if (up.indexOf("美东") < 0 || up.indexOf("香港") < 0) throw new Error("clocks missing " + up);
if (up.indexOf("dot off") >= 0) throw new Error("dot still off " + up);
["美股", "DIA", "QQQ", "SPY"].forEach(function (bit) {
  if (up.indexOf(bit) >= 0) throw new Error("unexpected index " + bit + " in " + up);
});
const staleSess = lb.sessionHtml({ label: "盘中", stale: true }, { et: "10:39", label: "盘中", stale: true });
if (staleSess.indexOf("盘中") >= 0) throw new Error("session label " + staleSess);
if (staleSess.indexOf("10:39 美东") < 0) throw new Error("clock " + staleSess);
["行情过期", "未连接", "断线"].forEach(function (bit) {
  if (staleSess.indexOf(bit) >= 0) throw new Error("note " + bit);
});
const liveSess = lb.sessionHtml({ label: "盘中" }, { et: "10:39" });
if (liveSess.indexOf("盘中") < 0 || liveSess.indexOf("10:39 美东") < 0) throw new Error("live session " + liveSess);
console.log("ok");
"""
