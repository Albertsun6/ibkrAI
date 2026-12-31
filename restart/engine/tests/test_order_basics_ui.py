"""三个弹框和新单里的小毛病：期权写全是哪张合约；改止损触发价时，保护限价跟着走，不丢缓冲。"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from test_order_ticket_v6_redesign import _VM_DOM, STATIC

FILES = (
    "desk-core.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js",
    "order-modal.js", "desk-inspector.js", "order-hub.js", "order-ticket-form.js", "order-ticket.js",
)
HEAD = r"""
let ctx = { name: "", last: 100, bid: 99.9, ask: 100.1, position: null, trading_enabled: true, readonly: false, can_transmit: true,
  account_mode: "paper", types: ["LMT", "STP LMT", "OCA"].map((c) => ({ code: c, label: c, enabled: true })),
  tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }] };
const answer = (x) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(x) });
global.fetch = (url) => answer(String(url).includes("/context") ? ctx : { ok: true });
const box = document.createElement("div");
box.dataset.symbol = "NVDA";
document.body.appendChild(box);
"""
TAIL = r"""
const tick = () => new Promise((r) => setTimeout(r, 0));
const q = (s) => document.querySelector(s);
const type = (el, v) => { el.value = String(v); el.dispatchEvent({ type: "input", bubbles: true, target: el }); };
const say = (x) => console.log(JSON.stringify(x));
async function ticket(extra) {
  Object.assign(ctx, extra || {});
  global.IbkrOrderTicket.mount(box);
  await tick(); await tick();
  return () => box._orderTicket.getState();
}
(async () => {
"""


def run(tmp_path, body):
    js = _VM_DOM + HEAD + "\n".join((STATIC / f).read_text(encoding="utf-8") for f in FILES) + TAIL + body + "\n})().catch((e) => { console.error(e); process.exit(1); });"
    path = tmp_path / "t.js"
    path.write_text(js, encoding="utf-8")
    got = subprocess.run([shutil.which("node"), str(path)], capture_output=True, text=True, timeout=20, check=False)
    assert got.returncode == 0, got.stderr[-2000:]
    return json.loads(got.stdout.strip().splitlines()[-1])


OPT = '{ symbol: "NVDA", name: "NVIDIA", sec_type: "OPT", expiry: "20270115", strike: 200.0, right: "P", side: "SELL", qty: 1, order_type: "LMT", price_zh: "2.10", tif: "DAY", rows: [["标的", "x"], ["数量", "1"]]%s }'
ROW = '{ draftId: "d1", orderId: "7", symbol: "NVDA", side: "SELL", qty: 1, orderType: "LMT", limitPrice: 2.1, secType: "OPT", expiry: "2027-01-15", strike: "200.0", right: "P" }'


@pytest.mark.parametrize("call", [
    f"openPreview({{ previewId: 'p', payload: {{}}, sheet: {OPT % ''} }})",
    f"openPreview({{ previewId: 'p', payload: {{}}, sheet: {OPT % ', intent: "flatten"'} }})",
    f"openPreview({{ previewId: 'p', payload: {{}}, sheet: {OPT % ', intent: "oca_tp_sl"'} }})",
    f"openAmend({ROW})", f"openCancel({ROW})", f"openRuleDraftConfirm({ROW})",
], ids=["新单", "平仓", "止盈止损", "改价", "撤单", "草稿"])  # fmt: skip
def test_option_dialogs_say_which_contract(tmp_path, call):
    text = run(tmp_path, f'global.OrderModal.{call}; say(q("#otMask").innerHTML);')
    assert "NVDA 2027-01-15 200 Put" in text


def test_stock_dialog_keeps_plain_symbol(tmp_path):
    sheet = '{ symbol: "NVDA", name: "NVIDIA", sec_type: "STK", side: "BUY", qty: 1, order_type: "LMT", price_zh: "100", tif: "DAY", rows: [] }'
    text = run(tmp_path, f'global.OrderModal.openPreview({{ previewId: "p", payload: {{}}, sheet: {sheet} }}); say(q("#otMask").innerHTML);')
    assert '<span class="dlg-sym">NVDA</span><span class="dlg-name">NVIDIA</span>' in text


@pytest.mark.parametrize("side,trigger,sign", [("buy", 95, -1), ("sell", 105, 1)])
@pytest.mark.parametrize("how", ["typed", "stepped"])
def test_new_order_stop_keeps_its_gap(tmp_path, side, trigger, sign, how):
    """逐字输入时中间会经过 9、1 这种数，缓冲也不能丢。"""
    act = {
        "typed": f'for (const v of "{trigger}".split("").map((_, i, a) => a.slice(0, i + 1).join(""))) type(q("input[data-f=\'slPx\']"), v);',
        "stepped": 'for (let i = 0; i < 3; i++) q("[data-o=\'inc\'][data-f=\'slPx\']").click();',
    }[how]
    before, after = run(tmp_path, f"""
      const st = await ticket();
      q("[data-o='side'][data-v='{side}']").click();
      q("[data-o='tpslToggle']").click();
      const a = [st().slPx, st().slLmt];
      {act}
      say([a, [st().slPx, st().slLmt]]);""")
    assert before[0] != after[0] and (how == "stepped" or after[0] == trigger)
    assert (before[1] - before[0]) * sign > 0.01
    assert after[1] - after[0] == pytest.approx(before[1] - before[0], abs=0.011)


@pytest.mark.parametrize("held,trigger,sign", [(100, 90, -1), (-100, 110, 1)])
def test_position_stop_keeps_the_picked_gap(tmp_path, held, trigger, sign):
    """给持仓挂止损：选了 1% 缓冲再改触发价，限价还在触发价的正确一边。"""
    got = run(tmp_path, f"""
      const st = await ticket({{ position: {{ qty: {held}, avg: 100, pnl: 0, sec_type: "STK", multiplier: 1 }} }});
      q("[data-o='side'][data-v='{"sell" if held > 0 else "buy"}']").click();
      q("[data-o='tpslToggle']").click();
      const zero = st().slLmt - st().slPx;
      q("[data-o='togglesllmt']").click();
      q("[data-o='slbuf'][data-v='1']").click();
      const gap = st().slLmt - st().slPx;
      type(q("input[data-f='slPx']"), {trigger});
      say([zero, gap, st().slPx, st().slLmt]);""")
    zero, gap, stop, limit = got
    assert zero == 0 and gap * sign > 0.9 and stop == trigger
    assert limit - stop == pytest.approx(gap, abs=0.011)


def test_hand_typed_limit_is_left_alone(tmp_path):
    assert run(tmp_path, """
      const st = await ticket();
      q("[data-o='side'][data-v='buy']").click();
      q("[data-o='tpslToggle']").click();
      q("[data-o='togglesllmt']").click();
      type(q("input[data-f='slLmt']"), 90);
      type(q("input[data-f='slPx']"), 95);
      say(st().slLmt);""") == 90


STOP = '{ draftId: "d1", orderId: "7", symbol: "NVDA", side: "SELL", qty: 5, orderType: "%s", limitPrice: 97.5, stopPrice: 98%s }'
AMEND = 'const lmt = () => Number(q("#omAmendLmt").value), stop = () => q("#omAmendStop");'


def amend(tmp_path, extra="", kind="STP LMT", act="say(lmt());"):
    return run(tmp_path, f"{AMEND} global.OrderModal.openAmend({STOP % (kind, extra)}); {act}")


def test_amend_stop_moves_the_limit_with_it(tmp_path):
    assert amend(tmp_path, act="type(stop(), 9); type(stop(), 95); say(lmt());") == 94.5
    assert amend(tmp_path, act="type(stop(), 99); say(lmt());") == 98.5


def test_dragged_stop_opens_with_the_gap_kept(tmp_path):
    assert amend(tmp_path, ", nextStopPrice: 96") == 95.5
    assert amend(tmp_path, ", nextStopPrice: 96", act="type(stop(), 95); say(lmt());") == 94.5


def test_amend_option_gap_never_shrinks(tmp_path):
    for side, limit, trigger, want in (("SELL", 2.92, 3.10, 3.0), ("BUY", 3.06, 3.10, 3.2), ("SELL", 2.92, 2.80, 2.73)):
        row = f'{{ draftId: "d1", orderId: "7", symbol: "NVDA", secType: "OPT", side: "{side}", qty: 1, orderType: "STP LMT", limitPrice: {limit}, stopPrice: 2.99 }}'
        assert run(tmp_path, f"{AMEND} global.OrderModal.openAmend({row}); type(stop(), {trigger}); say(lmt());") == want


def test_amend_leaves_the_limit_when_told_otherwise(tmp_path):
    assert amend(tmp_path, act='type(q("#omAmendLmt"), 94); type(stop(), 95); say(lmt());') == 94
    assert amend(tmp_path, act='type(q("#omAmendLmt"), 96); type(q("#omAmendLmt"), 97.5); type(stop(), 99); say(lmt());') == 97.5
    press = """global.Event = function (type) { this.type = type; }; const press = (kind, delta) => { const b = { getAttribute: (k) => (k === "data-amend-step" ? kind : String(delta)) };
      document.getElementById("otMask").onclick({ target: { closest: (s) => (s === "[data-amend-step]" ? b : null) } }); };"""
    assert amend(tmp_path, act=f'{press} press("stop", 0.05); say(lmt());') == 97.55
    assert amend(tmp_path, act=f'{press} press("lmt", -0.05); press("stop", 0.05); say(lmt());') == 97.45
    assert amend(tmp_path, kind="LIT", act="type(stop(), 95); say(lmt());") == 97.5


ORDER = {
    "symbol": "NVDA", "side": "SELL", "qty": 1, "order_type": "STP LMT", "limit_price": 2.0, "stop_price": 2.1, "sec_type": "OPT", "expiry": "20270115",
    "strike": 200.0, "right": "P", "can_act": True, "draft_id": "d1", "ib_order_id": 7, "draft_state": "SUBMITTED",
}


def test_list_buttons_carry_the_contract_and_trigger():
    """挂单列表的按钮带不全，弹框就写不全、限价也跟不了。两份写法都要有。"""
    from ibkr_engine.web.pages.lists import _order_actions

    html = _order_actions(ORDER)
    for want in ('data-stop-price="2.1"', 'data-sec-type="OPT"', 'data-expiry="20270115"', 'data-strike="200.0"', 'data-right="P"'):
        assert html.count(want) == 2
    js = (STATIC / "list-table.js").read_text(encoding="utf-8")
    part = js[js.index("function orderActionsHtml") :][:1800]
    assert all(f'data-{x}="' in part for x in ("stop-price", "sec-type", "expiry", "strike", "right"))
