"""平仓后下单框要跟上：平完退回新单，只成交一部分就改成剩下的数量。"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from test_order_ticket_v6_redesign import _VM_DOM, STATIC

_FILES = (
    "desk-core.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js",
    "order-modal.js", "order-hub.js", "order-ticket-form.js", "order-ticket.js",
)

_JS = r"""
let push = null;
global.__PANEL_LIVE = { subscribeSnapshot(fn) { push = fn; return () => {}; } };
let pos = { qty: 10, avg: 20, pnl: 0, sec_type: "STK", multiplier: 1 };
const ok = (b) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(b) });
global.fetch = (url) => {
  const u = String(url);
  if (u.includes("/api/order-ticket/context")) return ok({ name: "ZZZ", last: 20, bid: 19.9, ask: 20.1, position: pos,
    trading_enabled: true, readonly: false, can_transmit: true,
    types: [{ code: "LMT", label: "限价", enabled: true }], tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }] });
  if (u.includes("/api/order-ticket/presets")) return ok({ ok: true, presets: {
    STK: { default_qty: 100, order_type: "LMT", tif: "GTC", outside_rth: true }, OPT: { default_qty: 1, order_type: "LMT", tif: "GTC" } } });
  return ok({ ok: true });
};
const root = document.createElement("div");
root.dataset.symbol = "ZZZ";
root.attrs.set("data-order-ticket", "");
document.body.appendChild(root);
"""

_RUN = r"""
const tick = () => new Promise((r) => setTimeout(r, 5));
const held = (q) => { pos = q ? Object.assign({}, pos, { qty: q }) : null; };
const see = () => { const s = root._orderTicket.getState(); return [s.intent, s.side, s.qty, s.tif, document.querySelector(".ot").innerHTML.includes("otqty-lock")]; };
(async () => {
  await tick();
  const out = {};
  document.querySelector("[data-o='close']").click();
  out.open = see();
  push({ positions: [{ symbol: "ZZZ", sec_type: "STK", qty: 10 }] }); await tick();
  out.same = see();
  held(4); push({ positions: [{ symbol: "ZZZ", sec_type: "STK", qty: 4 }] }); await tick();
  out.partial = see();
  held(LEFT); push({ positions: LEFT ? [{ symbol: "ZZZ", sec_type: "STK", qty: LEFT }] : [] }); await tick();
  out.done = see();
  process.stdout.write(JSON.stringify(out));
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.parametrize("left", [0, 0.5])
def test_ticket_follows_the_position_after_flatten(tmp_path, left):
    node = shutil.which("node")
    assert node
    bundle = "\n".join((STATIC / n).read_text(encoding="utf-8") for n in _FILES)
    script = tmp_path / "flat.js"
    script.write_text(_VM_DOM + _JS + bundle + _RUN.replace("LEFT", str(left)), encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["open"] == out["same"]
    assert out["open"][:3] == ["flatten", "sell", 10] and out["open"][4] is True
    assert out["partial"][:3] == ["flatten", "sell", 4] and out["partial"][4] is True
    assert out["done"] == ["open", "buy", 100, "GTC", False]
