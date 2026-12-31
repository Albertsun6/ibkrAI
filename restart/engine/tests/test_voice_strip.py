"""按住空格说话的小条：回答写进去、读完自己收、追问留着、下单时让位。"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "src/ibkr_engine/web/static"

HARNESS = r"""
let now = 0, seq = 0; const timers = new Map();
Date.now = () => now;
global.setTimeout = (fn, ms) => { timers.set(++seq, { fn, at: now + ms }); return seq; };
global.setInterval = (fn, ms) => { timers.set(++seq, { fn, at: now + ms, every: ms }); return seq; };
global.clearTimeout = global.clearInterval = (id) => timers.delete(id);
function pass(ms) {
  const end = now + ms;
  for (;;) {
    const next = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
    if (!next) break;
    const [id, t] = next; now = t.at;
    if (t.every) t.at += t.every; else timers.delete(id);
    t.fn();
  }
  now = end;
}
const byId = {};
function node() {
  const parts = {}, on = {};
  return { style: {}, hidden: false, textContent: "", className: "",
    set id(v) { byId[v] = this; }, set innerHTML(v) {},
    addEventListener(n, fn) { on[n] = fn; }, fire(n, ev) { on[n](ev || {}); },
    querySelector(s) { return parts[s] = parts[s] || node(); } };
}
global.document = { getElementById: (id) => byId[id] || null, createElement: node, body: { appendChild() {} } };
const log = [];
global.DeskAI = { stopSpeaking() { log.push("quiet"); }, clearVoiceProbe() { log.push("probe"); } };
require(process.argv[1]);
const S = global.VoiceStrip, el = () => byId["voice-strip"], text = () => el().querySelector('[data-vs="text"]').textContent;
const out = {};
"""


def _run(body: str) -> dict:
    if not shutil.which("node"):
        pytest.skip("没有 node")
    code = HARNESS + body + "\nconsole.log(JSON.stringify(out));"
    done = subprocess.run(["node", "-e", code, str(STATIC / "voice-strip.js")], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_answer_shows_then_hides_by_itself():
    out = _run("""
const t = S.begin(); out.rec = el().className; t.thinking(); out.wait = text();
t.heard('苹果多少钱'); t.answer('**AAPL** 现价 `244.10`。'); out.text = text(); t.done({ reply: '**AAPL** 现价 244.10。' });
pass(5200); out.still = !el().hidden; pass(100); out.gone = el().hidden;
""")
    assert out == {"rec": "voice-strip is-rec", "wait": "在想…", "text": "AAPL 现价 244.10。", "still": True, "gone": True}


def test_only_a_moving_mouse_keeps_it_open():
    out = _run("""
let t = S.begin(); t.done({ reply: '好' }); el().fire('mousemove', { movementX: 0, movementY: 0 }); pass(6000); out.popped_under = el().hidden;
t = S.begin(); t.done({ reply: '好' }); el().fire('mousemove', { movementX: 3, movementY: 0 }); pass(60000); out.held = !el().hidden;
el().fire('mouseleave'); pass(1600); out.left = el().hidden;
""")
    assert out == {"popped_under": True, "held": True, "left": True}


def test_question_stays_and_forgets_the_order_when_closed():
    out = _run("""
const t = S.begin(); t.done({ reply: '多少钱买？', needClarify: true }); pass(50000);
out.stays = !el().hidden && el().className.includes('is-ask') && !log.includes('probe'); pass(11000); out.gone = el().hidden; out.probe = log.includes('probe');
""")
    assert out == {"stays": True, "gone": True, "probe": True}


def test_next_press_keeps_the_question_and_drops_late_answers():
    out = _run("""
const a = S.begin(); a.done({ reply: '多少钱买？', needClarify: true }); const b = S.begin(); out.probe = log.includes('probe');
a.answer('迟到的'); out.text = text(); b.done({ hasModal: true, reply: '已填好' }); out.gone = el().hidden;
""")
    assert out == {"probe": False, "text": "", "gone": True}


def test_failure_is_shown_and_open_dialog_wins():
    out = _run("""
out.alone = S.wanted(); byId['ai-mask'] = { hidden: false }; byId['ai-sheet'] = { hidden: false }; out.open = S.wanted(); byId['ai-sheet'].hidden = true; out.bar = S.wanted();
delete byId['ai-mask']; const t = S.begin(); t.done({ ok: false, error: '没听清' }); out.err = [el().className, text()]; pass(6100); out.gone = el().hidden;
""")
    assert out == {"alone": True, "open": False, "bar": True, "err": ["voice-strip is-card is-err", "没听清"], "gone": True}
