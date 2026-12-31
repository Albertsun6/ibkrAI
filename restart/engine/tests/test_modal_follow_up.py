"""下单页的两处小地方：确认框跟着核对结果变；右栏的下单分页不放挂单行。"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"
RUN = """
const [src, snaps] = [process.argv[1], JSON.parse(process.argv[2])];
let fn = null, off = 0;
const root = { __PANEL_LIVE: { subscribeSnapshot(f) { fn = f; return () => { off += 1; }; } } };
const followUp = new Function("root", "modalEpoch", src + "; return followUp;")(root, 1);
const box = { textContent: "说不清" }, btn = { textContent: "正在核对" }, edit = { style: {} };
followUp("d1", box, btn, edit, Number(process.argv[3]));
snaps.forEach((d) => fn({ drafts: [{ id: "other", state: "CANCELLED" }, { id: "d1", ...d }] }));
console.log(JSON.stringify([box.textContent, btn.textContent, off, edit.style.display]));
"""
HELD = {"state": "SUBMITTED", "unsure": True}


@pytest.mark.parametrize("snaps,epoch,want", [
    ([HELD], 1, ["说不清", "正在核对", 0]),
    ([HELD, {"state": "CANCELLED", "filled_qty": 0}], 1, ["核对完了：没生效，可以重新下单", "没生效", 1]),
    ([HELD, {"state": "SUBMITTED"}], 1, ["核对完了：已挂上", "已核对", 1]),
    ([{"state": "CANCELLED", "filled_qty": 1, "state_zh": "撤单"}], 1, ["核对完了：撤单", "已核对", 1]),
    ([{"state": "CANCELLED", "filled_qty": 0}], 0, ["说不清", "正在核对", 1]),
])  # fmt: skip
def test_modal_follows_the_check(snaps, epoch, want):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    src = re.search(r"  function followUp\(.*?\n  }\n", (WEB / "order-modal.js").read_text(encoding="utf-8"), re.S).group(0)
    p = subprocess.run(["node", "-e", RUN, src, json.dumps(snaps), str(epoch)], capture_output=True, text=True, timeout=20)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout) == [*want, "none"]


@pytest.mark.parametrize("docked,added", [("1", 0), ("", 1)])
def test_orders_row_never_flashes_in_the_docked_ticket(docked, added):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    run = """
const w = { document: { createElement: () => ({ set innerHTML(v) { this.firstChild = v; } }) } }; let added = 0;
w.window = w; w.globalThis = w; global.window = w; global.document = w.document;
new Function("window", "globalThis", require("fs").readFileSync(process.argv[1], "utf8")).call(w, w, w);
const el = { closest: () => (process.argv[2] ? {} : null), querySelector: () => null, appendChild() { added += 1; } };
w.IbkrTicketV7.patchOpenOrdersDom(el, { symbol: "ABCD", openOrders: [{ ib_order_id: 9, symbol: "ABCD", side: "BUY", qty: 1, limit_price: 10 }] }, String);
console.log(added);
"""
    p = subprocess.run(["node", "-e", run, str(WEB / "order-ticket-v7.js"), docked], capture_output=True, text=True, timeout=20)
    assert p.returncode == 0, p.stderr
    assert int(p.stdout) == added
