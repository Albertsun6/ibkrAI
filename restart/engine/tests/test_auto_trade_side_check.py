"""提交自动交易前先问盈透保证金够不够：不够、没问到都提交不了；绕过页面也存不进去。数据都是编的。"""

import json
import re
import shutil
import subprocess
import threading
from dataclasses import replace
from datetime import timedelta

import pytest
from fakegw import PLACE
from fastapi.testclient import TestClient
from test_auto_trade_monitor import STATIC, stage
from test_auto_trade_paper import item, priced
from test_margin_ask import NO_SHORT, OK, SHORT, Desk, sides

from ibkr_engine.clock import FrozenClock
from ibkr_engine.grid import auto_trade, paper
from ibkr_engine.grid.auto_trade import latest
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.orderd.ask import ask
from ibkr_engine.trading.side_check import check_sides
from ibkr_engine.web.app import create_app

BODY = {"symbol": "ABCD", "shares": 300, "low": 100, "high": 104}
SAID = "保证金不够，差 500 美元（要 10,500，有 10,000）"


@pytest.fixture
def world(engine, monkeypatch):
    """合天接着真的下单程序，下单程序接着假网关。"""
    desk = Desk(engine.cfg.data_dir)
    engine.cfg = replace(engine.cfg, ib_port=desk.gw.port, ib_client_id=71)
    monkeypatch.setattr(engine, "_resolve_one_stock", lambda s: ({"con_id": 77}, ""))
    monkeypatch.setattr(engine.broker._inner, "managed_accounts", lambda: ["DU0000000"])
    engine.desk_under_test = desk
    yield engine, desk
    desk.off()
    desk.gw.close()


def test_answer_for_the_box(world):
    engine, desk = world
    desk.gw.trial = lambda r: OK
    assert check_sides(engine, BODY) == {"ok": True, "state": "ok", "text": "", "notes": []}
    desk.gw.trial = lambda r: SHORT
    assert check_sides(engine, BODY) == {"ok": True, "state": "short", "text": SAID, "notes": []}
    desk.gw.trial = sides(OK, {**OK, "error": (201, NO_SHORT)})
    got = check_sides(engine, BODY)
    assert got["state"] == "ok" and len(got["notes"]) == 1 and got["notes"][0].startswith("盈透不让卖：") and "卖空" in got["notes"][0]
    desk.gw.trial = sides(OK, {"error": (201, NO_SHORT)})  # 没给数就按没问到，原因照写
    got = check_sides(engine, BODY)
    assert got["state"] == "unknown" and "卖空" in got["notes"][0]
    desk.gw.trial = lambda r: {**OK, "error": (110, "The price does not conform to the minimum price variation")}
    assert check_sides(engine, BODY)["notes"] == []
    assert not desk.gw.book


def test_no_stock_no_account_no_numbers(world, monkeypatch):
    engine, desk = world
    assert check_sides(engine, {**BODY, "low": 0})["ok"] is False
    monkeypatch.setattr(engine, "_resolve_one_stock", lambda s: (None, "x"))
    assert check_sides(engine, BODY)["state"] == "unknown"
    monkeypatch.setattr(engine, "_resolve_one_stock", lambda s: ({"con_id": 77}, ""))
    monkeypatch.setattr(engine.broker._inner, "managed_accounts", lambda: [])
    assert check_sides(engine, BODY)["state"] == "unknown" and not desk.gw.asked


def test_future_is_asked_with_the_real_month(world):
    engine, desk = world
    desk.gw.trial = lambda r: OK
    assert check_sides(engine, {"symbol": "MNQ", "shares": 3, "low": 20000, "high": 20100, "contract": "202609"})["state"] == "ok"
    assert {(r.contract.symbol, r.contract.secType, r.contract.lastTradeDateOrContractMonth) for r in desk.gw.asked} == {("MNQ", "FUT", "202609")}


@pytest.mark.parametrize(
    ("trial", "word"),
    [(lambda r: SHORT, SAID), (sides(OK, SHORT), SAID), (sides(OK, {"need": 9000.0}), "没问到盈透"), (lambda r: OK, "")],
    ids=["不够", "卖不够", "缺数", "够"],
)
def test_straight_to_the_api_is_checked_too(world, monkeypatch, trial, word):
    engine, desk = world
    monkeypatch.setattr(engine.auto_trade_paper, "ready", lambda cfg: True)
    woken = []
    monkeypatch.setattr(engine.auto_trade_paper, "wake", lambda *a: woken.append(1))
    priced(engine, monkeypatch)
    desk.gw.trial = trial
    from test_auto_trade_paper import START

    engine.clock = FrozenClock(START)
    client = TestClient(create_app(engine))
    res = client.post("/api/auto-trade/plans", json={**item(), "now": True, "book": "paper", "enough": True, "state": "ok"}, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert res.status_code == (400 if word else 200) and word in res.json().get("error", "")
    assert len(latest(engine.store.conn)) == len(woken) == (0 if word else 1)
    assert desk.gw.asked and not desk.gw.book and all(r.order.whatIf for r in desk.gw.asked)


def test_dry_run_plans_do_not_ask(world, monkeypatch):
    from test_auto_trade_paper import START

    engine, desk = world
    priced(engine, monkeypatch)
    engine.clock = FrozenClock(START)
    client = TestClient(create_app(engine))
    res = client.post("/api/auto-trade/plans", json={**item(live=False), "now": True}, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert res.status_code == 200 and not any(x[1] == PLACE for x in desk.gw.got)


def test_it_may_have_started_while_asking(world, monkeypatch):
    """改一条快开始的：问盈透的那几秒里它开始了，就不能再改。"""
    from datetime import timedelta

    from test_auto_trade_paper import START, save

    engine, desk = world
    monkeypatch.setattr(engine.auto_trade_paper, "ready", lambda cfg: True)
    pid = save(engine.store.conn, engine.cfg.data_dir, item())
    engine.clock = FrozenClock(START - timedelta(seconds=1))
    desk.gw.trial = lambda r: setattr(engine, "clock", FrozenClock(START + timedelta(seconds=1))) or OK
    client = TestClient(create_app(engine))
    res = client.post("/api/auto-trade/plans", json=item(plan_id=pid, shares=30, book="paper"), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert res.status_code == 400 and "已经开始" in res.json()["error"] and latest(engine.store.conn)[0]["shares"] == 300


# ---------- 确认框 ----------
BOX = """
      await open({}, {});
      routes["/api/picks/quotes"] = () => ({ ok: true, rows: [{ symbol: "ABCD", last: 102, price_source: "session" }] });
      const replies = %s; let hold = null, asks = 0;
      routes["/api/auto-trade/check"] = (u, o) => { out.sent = o.json; const r = replies[Math.min(asks++, replies.length - 1)]; return new Promise((go) => { hold = () => go(r); }); };
      el("at-high").value = "104"; el("at-low").value = "100"; el("at-shares").value = "30"; el("at-strategy").value = "1";
      w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 30, live: %s, now: true, ai: true });
      await wait();
      out.asking = { text: text("at-check"), held: dialog.held };
      if (hold) hold(); await wait();
      out.first = { text: text("at-check").replace("&nbsp;", "").trim(), held: dialog.held, cls: el("at-check").className, asks };
      if (el("at-check").innerHTML.includes("data-at-again")) {
        el("at-check").onclick({ target: { closest: () => true } }); await wait();
        out.again = { text: text("at-check"), held: dialog.held };
        hold(); await wait(); out.second = { text: text("at-check").replace("&nbsp;", "").trim(), held: dialog.held };
      }
      out.box = dialog.bodyHtml.includes('id="at-check"')"""
FINE = {"ok": True, "state": "ok", "text": "", "notes": []}


def box(*replies, live="true"):
    return stage(BOX % (json.dumps(replies, ensure_ascii=False).replace("%", "%%"), live))


def test_box_is_locked_until_there_is_enough():
    out = box(FINE)
    assert out["sent"] == {"symbol": "ABCD", "shares": 30, "low": 100, "high": 104}
    assert out["asking"] == {"text": "正在算保证金…", "held": True}
    assert out["first"] == {"text": "", "held": False, "cls": "dui-muted", "asks": 1}


def test_box_stays_locked_when_short():
    out = box({"ok": True, "state": "short", "text": SAID, "notes": []})
    assert out["first"] == {"text": SAID, "held": True, "cls": "dui-warn-text", "asks": 1} and "again" not in out


@pytest.mark.parametrize("reply", [{"ok": True, "state": "unknown", "text": "没问到盈透", "notes": []}, {"ok": False, "error": "网络异常"}, {}])
def test_box_offers_a_retry_when_not_answered(reply):
    out = box(reply, FINE)
    assert out["first"]["held"] and out["first"]["text"] == "没问到盈透 重试"
    assert out["again"] == {"text": "正在算保证金…", "held": True} and out["second"] == {"text": "", "held": False}


def test_other_refusals_only_remind():
    out = box({**FINE, "notes": ["盈透不让卖：不能卖空"]})
    assert out["first"]["text"] == "盈透不让卖：不能卖空" and out["first"]["held"] is False and out["first"]["cls"] == "dui-warn-text"


def test_dry_run_box_is_not_locked():
    out = box(FINE, live="false")
    assert out["first"]["held"] is False and out["first"]["asks"] == 0 and out["box"] is False


def test_the_real_confirm_button_is_locked():
    """组件库里那个确认框：锁着时按钮是灰的；AI 弹的先锁一秒，一秒到了还没问完也不能放开。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    script = r"""
      const fs = require("fs"), vm = require("vm"), timers = [], out = {};
      const ok = { disabled: false, textContent: "", focus() { out.focus = "ok"; } }, no = { focus() { out.focus = "no"; } };
      const div = { style: {}, addEventListener() {}, remove() {}, querySelector: (q) => q.includes("yes") ? ok : no };
      const w = { setTimeout: (f) => timers.push(f), console, DeskCore: { esc: String, pushEsc() {}, popEsc() {}, toast() {} } };
      w.window = w; w.globalThis = w; w.document = { createElement: () => div, getElementById: () => null, body: { appendChild() {} }, addEventListener() {} };
      vm.createContext(w);
      for (const f of ["desk-ui", "desk-ui-plan"]) vm.runInContext(fs.readFileSync(process.argv[1] + "/" + f + ".js", "utf8"), w);
      const box = w.DeskUI.confirm({ title: "t", bodyHtml: "", okLabel: "确认提交", hold: true, ai: true, onOk() {} });
      out.html = div.innerHTML; box.hold(true); timers.forEach((f) => f()); out.after_second = ok.disabled; box.hold(false); out.free = ok.disabled; box.hold(true); out.again = ok.disabled;
      timers.length = 0; const two = w.DeskUI.confirm({ title: "t", bodyHtml: "", okLabel: "确认提交", hold: true, ai: true, onOk() {} });
      two.hold(false); out.still_reading = ok.disabled; timers.forEach((f) => f()); out.read = ok.disabled;
      w.DeskUI.confirm({ title: "t", bodyHtml: "", okLabel: "好", onOk() {} }); out.plain = div.innerHTML;
      console.log(JSON.stringify(out));"""
    done = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True, check=True)
    out = json.loads(done.stdout)
    button = lambda html: re.search(r"<button[^>]*data-dui-yes[^>]*>", html)[0]  # noqa: E731
    assert " disabled" in button(out["html"]) and " disabled" not in button(out["plain"])
    assert (out["after_second"], out["free"], out["again"], out["still_reading"], out["read"]) == (True, False, True, True, False)


def test_waiting_for_the_answer_does_not_hold_other_requests(world):
    """问盈透时别的请求照常。"""
    engine, desk = world
    desk.gw.trial = lambda r: None
    done = []
    t = threading.Thread(target=lambda: done.append(check_sides(engine, BODY)))
    t.start()
    assert engine.store.conn.execute("SELECT 1").fetchone()[0] == 1 and not done
    desk.gw.kick()
    t.join(12)
    assert done[0]["state"] == "unknown"


# ---------- 盘中改 ----------
@pytest.fixture
def running(world, monkeypatch):
    """一条在跑的计划。改的指令本来要交给下单程序，这里只记下交了什么。"""
    engine, desk = world
    now = engine.clock.now_utc()
    monkeypatch.setattr(auto_trade, "session_error", lambda plan: "")
    base = item(start=now - timedelta(minutes=10))
    pid = auto_trade.save(engine.store.conn, engine.cfg.data_dir, now - timedelta(hours=1), base, paper=True)
    sent, plans = [], {}
    monkeypatch.setattr(engine.auto_trade_paper, "ask", lambda *a, **k: sent.append(json.loads(k["token"])))
    monkeypatch.setattr(engine.auto_trade_paper, "status", lambda: {"running": True, "connected": True, "error": "", "code": paper.code(), "plans": plans})
    client, old = TestClient(create_app(engine)), latest(engine.store.conn)[0]

    def change(**over):
        body = {"plan_id": pid, "action": "edit", "end": old["end_ts"], **{k: old[k] for k in ("low", "high", "dev", "stop_low", "stop_high", "shares")}, **over}
        return client.post("/api/auto-trade/paper/act", json=body, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    return engine, desk, old, sent, change, lambda pos: plans.update({pid: {"state": "运行", "pos": pos}})


MORE = [lambda p: {"shares": p["shares"] * 2}, lambda p: {"high": p["high"] + 0.5}, lambda p: {"low": p["low"] - 0.5}, lambda p: {"dev": p["dev"] / 2}, lambda p: {"end": p["end_ts"] + 600}]


@pytest.mark.parametrize("over", MORE)
@pytest.mark.parametrize(("trial", "word"), [(SHORT, SAID), (None, "没问到盈透")])
def test_a_bigger_change_is_refused_and_nothing_moves(running, over, trial, word, monkeypatch):
    engine, desk, old, sent, change, _ = running
    monkeypatch.setattr("ibkr_engine.trading.side_check.ask", lambda *a, **k: ask(*a, **k, wait=0.8))
    desk.gw.trial = lambda r: trial
    res = change(**over(old))
    assert res.status_code == 400 and word in res.json()["error"], res.text
    assert not sent and latest(engine.store.conn)[0] == old and not desk.gw.book


@pytest.mark.parametrize("over", MORE)
def test_a_bigger_change_goes_through_when_there_is_enough(running, over):
    engine, desk, old, sent, change, _ = running
    desk.gw.trial = lambda r: OK
    assert change(**over(old)).status_code == 200 and len(sent) == 1 and len(desk.gw.asked) == 2


@pytest.mark.parametrize("over", [lambda p: {"shares": p["shares"] // 2}, lambda p: {"end": p["end_ts"] - 600}, lambda p: {"stop_low": p["stop_low"] - 0.5}])
def test_a_smaller_change_is_not_asked(running, over):
    engine, desk, old, sent, change, _ = running
    desk.gw.trial = lambda r: SHORT
    assert change(**over(old)).status_code == 200 and len(sent) == 1 and not desk.gw.asked


@pytest.mark.parametrize(("pos", "asked"), [(0, {"BUY": 600, "SELL": 600}), (300, {"BUY": 300, "SELL": 900}), (-300, {"BUY": 900, "SELL": 300}), (600, {"SELL": 1200})])
def test_what_is_already_held_is_not_asked_twice(running, pos, asked):
    """盈透的数里已经有手里的，只问离最多做到的还差多少。"""
    engine, desk, old, sent, change, held = running
    held(pos)
    desk.gw.trial = lambda r: OK
    assert change(shares=600).status_code == 200
    assert {r.order.action: int(r.order.totalQuantity) for r in desk.gw.asked} == asked


def test_compared_with_what_is_really_running(running):
    """上次减股数，下单程序照办了、合天没记上：再加回来也算加，要问。"""
    engine, desk, old, sent, change, _ = running
    really = {k: old[k] for k in auto_trade.CHANGEABLE} | {"shares": old["shares"] // 2}
    engine.auto_trade_paper.status()["plans"][old["plan_id"]] = {"state": "运行", "pos": 0, "plan": really}
    desk.gw.trial = lambda r: SHORT
    res = change(shares=old["shares"] - 30)
    assert res.status_code == 400 and SAID in res.json()["error"] and not sent


def test_the_old_program_is_not_given_new_work(running, monkeypatch):
    engine, desk, old, sent, change, _ = running
    desk.gw.trial = lambda r: OK
    monkeypatch.setattr(engine.auto_trade_paper, "outdated", lambda: True)
    res = change(shares=old["shares"] * 2)
    assert res.status_code == 400 and "刚更新" in res.json()["error"] and not sent and not desk.gw.asked


def test_held_goes_along_with_the_change(running):
    engine, desk, old, sent, change, held = running
    held(30)
    desk.gw.trial = lambda r: OK
    assert change(shares=old["shares"] * 2).status_code == 200 and sent[0]["held"] == 30
    assert change(shares=old["shares"] // 2).status_code in (200, 400) and "held" not in sent[-1]


def test_status_that_is_a_beat_behind_does_not_skip_the_question(running):
    """连着改两次：账上已经是减过的，状态还是减之前的。再加回来，照样要问。"""
    engine, desk, old, sent, change, _ = running
    conn, now = engine.store.conn, engine.clock.now_utc()
    before = {k: old[k] for k in auto_trade.CHANGEABLE}
    auto_trade.record(conn, now, {**old, "shares": old["shares"] // 2})
    engine.auto_trade_paper.status()["plans"][old["plan_id"]] = {"state": "运行", "pos": 0, "plan": before}
    desk.gw.trial = lambda r: SHORT
    res = change(shares=old["shares"] - 30)
    assert res.status_code == 400 and SAID in res.json()["error"] and not sent
