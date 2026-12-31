"""自动交易的「修改」弹框：和「新建」同一套弹框、同一个时间框；截止能下拉选、能手填、能跨天。数据都是编的。"""

import json
import shutil
import subprocess

import pytest
from test_auto_trade_monitor import STATIC, stage

# 计划昨晚 22:00 开始、今天 02:30 截止，现在 23:10；提交的内容从接口收
EDIT = """
  const at = (h, m, d = 0) => { const t = new Date(2030, 0, 10 + d, h, m); return t.getTime() / 1000; }, day = at(22, 0);
  vm.runInContext("Date.now = () => " + at(23, 10) * 1000, w);
  let box; const made = w.DeskUI.timeBox; w.DeskUI.timeBox = (o) => { if (o.id === "ate-end") box = o; return made(o); };
  const start = async (p = {}, r = {}) => {
    await open({ start_ts: day, end_ts: at(2, 30, 1), ...p }, r);
    routes["/api/auto-trade/plans"] = ((old) => (u, o) => ({ ...old(u, o), now: at(23, 10) }))(routes["/api/auto-trade/plans"]);
    await w.AutoTradePage.refresh(); await wait();
    dialog = null; w.AutoTradeRun.onClick({ target: { closest: (s) => s === "[data-atr-edit]" ? { getAttribute: () => "p1" } : null } });
    const q = ctx.plans()[0], v = { high: q.high, low: q.low, stop_high: q.stop_high, stop_low: q.stop_low, shares: q.shares, end: ctx.clock(q.end_ts, q.end_ts % 60 !== 0) };
    Object.keys(v).forEach((k) => { el("ate-" + k).value = String(v[k]); });
  };
  const send = async () => {
    const error = dialog.check(); if (error) return { error }; const got = [];
    routes["/api/auto-trade/paper"] = (u, o) => { if (o) got.push(o.json); return { ok: true, paper, runs: {} }; };
    dialog.onOk(); await wait(); return got[0]; };
"""


def test_box_is_the_same_kind_as_the_new_one():
    out = stage(EDIT + 'await start(); out.cls = dialog.cls; out.html = dialog.bodyHtml; out.tag = dialog.tag; out.pic = el("ate-pic").innerHTML; out.top = text("ate-top")')
    assert out["cls"] == "dui-lg is-fit" and '<div class="dui-plan"><div class="dui-rows">' in out["html"]
    assert 'class="dui-suggest is-time"' in out["html"] and "原来 02:30" in out["html"] and out["tag"] == ["实盘", True]
    assert "dui-levels" in out["pic"] and out["top"] == "101.00 持仓 100 均价 100.40"


def test_picture_follows_what_is_filled():
    out = stage(EDIT + """await start(); const show = () => { w.AutoTradeRun.poll(); return wait().then(() => el("ate-pic").innerHTML); };
      out.old = await show(); el("ate-high").value = "105"; out.wider = await show(); el("ate-high").value = "90"; out.wrong = await show()""")  # fmt: skip
    assert "104.00" in out["old"] and "105.00" in out["wider"] and "104.00" not in out["wider"]
    assert "<text" not in out["wrong"] and 'viewBox="0 0 420 392"' in out["wrong"]


def test_picked_and_typed_end_cross_midnight():
    out = stage(EDIT + """
      await start(); out.range = box.range(); out.want = [at(23, 10), day + 86400, at(2, 30, 1)];
      box.onPick(at(4, 0, 1)); out.shown = [el("ate-end").value, el("ate-next").innerHTML, text("ate-diff")]; out.picked = await send();
      await start(); el("ate-end").value = "0417"; out.typed = await send();
      await start(); el("ate-end").value = "23:45"; w.AutoTradeRun.poll(); await wait(); out.today = [el("ate-next").innerHTML, (await send()).end];
      await start(); el("ate-end").value = "25:00"; out.bad = await send();
      out.ends = [at(4, 0, 1), at(4, 17, 1), at(23, 45)]""")
    assert out["range"] == out["want"]
    assert out["shown"][:2] == ["04:00", "+1"] and "赚约" in out["shown"][2] and "亏约" in out["shown"][2]
    assert out["picked"] == {
        "plan_id": "p1", "action": "edit", "low": 100, "high": 104, "dev": 0.4, "stop_low": 98, "stop_high": 106, "end": out["ends"][0], "shares": 300,
    }  # fmt: skip
    assert out["typed"]["end"] == out["ends"][1] and out["today"] == ["", out["ends"][2]]
    assert out["bad"] == {"error": "截止时间没填对"}


def test_typed_end_is_tidied_and_a_wrong_one_is_left_to_be_fixed():
    out = stage(EDIT + """const on = {}; el("dui-confirm").addEventListener = (n, f) => { on[n] = f; }; await start();
      out.seen = ["0417", "9:05", "25:00"].map((v) => { const t = { id: "ate-end", value: v }; on.change({ target: t }); return t.value; })""")
    assert out["seen"] == ["04:17", "09:05", "25:00"]


def test_end_hint_does_not_depend_on_the_other_boxes():
    """最高还空着时改截止，「+1」和下拉里选中的也要跟着；没填对就不写。"""
    out = stage(EDIT + """await start(); out.first = /id="ate-end"[^>]*value="([^"]*)"/.exec(dialog.bodyHtml)[1];
      el("ate-high").value = ""; box.onPick(at(23, 30)); out.today = [el("ate-next").innerHTML, box.range()[2] === at(23, 30), dialog.check()];
      box.onPick(at(1, 0, 1)); out.next = el("ate-next").innerHTML; el("ate-end").value = "25:00"; w.AutoTradeRun.poll(); await wait(); out.bad = el("ate-next").innerHTML""")
    assert out == {"first": "02:30", "today": ["", True, "最高要大于最低"], "next": "+1", "bad": ""}


def test_grid_plan_can_still_only_move_the_end():
    out = stage(EDIT + 'await start({ strategy: "2" }); out.html = dialog.bodyHtml; box.onPick(at(3, 0, 1)); el("ate-high").value = "110"; out.sent = await send(); out.end = at(3, 0, 1)')
    locked = [k for k in ("high", "low", "stop_high", "stop_low", "shares", "end") if " disabled" in out["html"].split(f'id="ate-{k}"')[1].split(">")[0]]
    assert locked == ["high", "low", "stop_high", "stop_low", "shares"]
    assert (out["sent"]["high"], out["sent"]["end"]) == (104, out["end"])


def test_time_box_opens_picks_and_closes():
    """点开从下一个整点半点往后排，选中一个就收起并交出去；离开框也收起。"""
    exe = shutil.which("node")
    if not exe:
        pytest.skip("本机没有 node")
    code = """
      const on = {}, list = { innerHTML: "", querySelector: () => null }, input = { id: "t", select() { this.selected = true; }, closest: () => null };
      globalThis.window = globalThis; globalThis.document = { addEventListener: (n, f) => (on[n] = on[n] || []).push(f), getElementById: (id) => id === "t-list" ? list : null };
      globalThis.DeskUI = { esc: String, input: () => "" };
      require(%s);
      const fire = (n, target) => on[n].forEach((f) => f({ target, preventDefault() {} })), at = (h, m) => new Date(2030, 0, 10, h, m).getTime() / 1000, got = [], out = {};
      DeskUI.timeBox({ id: "t", range: () => [at(9, 40), at(11, 0), at(10, 30)], onPick: (ts) => got.push(ts) });
      fire("click", input); out.rows = [...list.innerHTML.matchAll(/class="([^"]*)" data-dui-time="\\d+"[^>]*><b>([\\d:]+)/g)].map((m) => [m[2], m[1]]);
      const row = { getAttribute: () => String(at(10, 0)), closest: () => ({ querySelector: () => input }) };
      fire("click", { closest: (s) => s === "[data-dui-time]" ? row : null }); out.picked = got[0] === at(10, 0) && list.innerHTML === "";
      fire("click", input); const opened = !!list.innerHTML; fire("focusout", input); out.left = opened && list.innerHTML === "";
      out.parsed = ["2130", "9:05", "21：30", "24:00", "9:60", "x"].map(DeskUI.parseTime);
      console.log(JSON.stringify(out));""" % json.dumps(str(STATIC / "desk-ui-plan.js"))
    done = subprocess.run([exe, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-1500:]
    assert json.loads(done.stdout) == {
        "rows": [["10:00", ""], ["10:30", "is-on"], ["11:00", ""]], "picked": True, "left": True, "parsed": ["21:30", "09:05", "21:30", "", "", ""],
    }  # fmt: skip


def test_new_and_edit_share_one_time_box():
    form, run = ((STATIC / f"auto-trade-{n}.js").read_text(encoding="utf-8") for n in ("form", "run"))
    for js in (form, run):
        assert "DeskUI.parseTime(" in js and ".timeBox({" in js and "dui-suggest is-time" not in js and "1800) * 1800 + 1800" not in js
