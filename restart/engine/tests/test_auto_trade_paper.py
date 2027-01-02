"""模拟盘下单程序的开关和传话：只在模拟账户能开，合天自己不发单，不照办要说原因。数据都是编的。"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from ibkr_engine.auto_updater import AutoUpdater
from ibkr_engine.clock import FrozenClock
from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.auto_trade import PlanError, latest, mark, session_error
from ibkr_engine.grid.paper import IDLE, TAKEN, Live, Paper, leftovers, read_account

SRC = Path(__file__).resolve().parents[1] / "src/ibkr_engine"
START = datetime(2026, 12, 29, 14, 0, tzinfo=UTC)  # 周二美东 9:00
PAPER = NS(is_paper=True, ib_port=4002, ib_client_id=31)


def item(symbol="ABCD", start=START, minutes=120, **more):
    ts = int(start.timestamp())
    return {"symbol": symbol, "start": ts, "end": ts + minutes * 60, "low": 100, "high": 104, "strategy": "1", "shares": 300, "dev": 0.4,
            "stop_low": 98, "stop_high": 106, "live": True, **more}  # fmt: skip


def priced(engine, monkeypatch, last=102.0):
    row = {"symbol": "ABCD", "last": last, "price_source": "session", "stale": False}
    monkeypatch.setattr(engine, "desk_quotes", lambda extra_symbols=None: {"rows": [row]})


def save(conn, tmp, body, paper=True):
    return auto_trade.save(conn, tmp, START - timedelta(hours=1), body, paper=paper)


def test_live_plan_only_on_paper(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    with pytest.raises(PlanError, match="还没开放"):
        save(conn, tmp_path, item(), paper=False)
    pid = save(conn, tmp_path, item())
    assert [p["live"] for p in latest(conn)] == [1]
    save(conn, tmp_path, {**item(live=False), "plan_id": pid}, paper=False)
    assert [p["live"] for p in latest(conn)] == [0]
    with pytest.raises(PlanError, match="6,000"):
        save(conn, tmp_path, item(shares=6003))


@pytest.mark.parametrize(
    ("symbol", "start", "minutes", "ok"),
    [
        ("ABCD", START, 120, True),
        ("ABCD", START.replace(hour=23), 120, True),            # 18:00–20:00
        ("ABCD", START.replace(hour=23), 150, False),           # 碰到 20:00–21:00
        ("ABCD", datetime(2026, 12, 30, 2, 0, tzinfo=UTC), 240, True),   # 夜盘 21:00–1:00
        ("ABCD", datetime(2027, 1, 2, 15, 0, tzinfo=UTC), 60, True),     # 周六 24/7 开放
        ("ABCD", datetime(2027, 1, 1, 15, 0, tzinfo=UTC), 60, False),    # 元旦
        ("MNQ", START.replace(hour=20), 120, True),
        ("MNQ", START.replace(hour=21, minute=30), 60, False),  # 碰到 17:00
        ("MNQ", datetime(2027, 1, 2, 15, 0, tzinfo=UTC), 60, False),
    ],
)  # fmt: skip
def test_hours(symbol, start, minutes, ok):
    ts = int(start.timestamp())
    assert (session_error({"symbol": symbol, "start_ts": ts, "end_ts": ts + minutes * 60}) == "") is ok


@pytest.mark.parametrize(
    ("start", "why"),
    [
        (datetime(2026, 12, 29, 23, 0, tzinfo=UTC), "香港时间 09:00–10:00 日切停盘，不开放跨时段"),   # 冬令时
        (datetime(2026, 7, 7, 22, 0, tzinfo=UTC), "香港时间 08:00–09:00 日切停盘，不开放跨时段"),     # 夏令时
        (datetime(2027, 1, 2, 15, 0, tzinfo=UTC), ""),                                                # 周六 24/7 开放
        (datetime(2027, 1, 1, 15, 0, tzinfo=UTC), "休市日、提前收盘后不开放"),
    ],
)  # fmt: skip
def test_closed_hours_are_told_in_hong_kong_time(start, why):
    ts = int(start.timestamp())
    assert session_error({"symbol": "ABCD", "start_ts": ts, "end_ts": ts + 150 * 60}) == why


@pytest.mark.parametrize("cfg", [NS(is_paper=False, ib_port=4002, ib_client_id=31), NS(is_paper=True, ib_port=4001, ib_client_id=31), NS(is_paper=False, ib_port=4001, ib_client_id=31), NS(is_paper=True, ib_port=7496, ib_client_id=31)])
def test_never_starts_off_paper(tmp_path, monkeypatch, cfg):
    monkeypatch.setattr("ibkr_engine.grid.paper.subprocess.Popen", lambda *a, **k: pytest.fail("启动了"))
    assert not Paper.ready(cfg)
    with pytest.raises(PlanError, match="模拟盘"):
        Paper(tmp_path).start(cfg)


FAKE = """
import json,os,sys,time,pathlib
d=pathlib.Path(sys.argv[1])/'auto_trade'
(d/'env.json').write_text(json.dumps(dict(os.environ)))
for _ in range(30):
    (d/'paper_status.json').write_text(json.dumps({'at':time.time(),'stopped':False,'connected':True,'plans':{}})); time.sleep(.1)
"""


def test_start_hands_over_no_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "x")
    p = Paper(tmp_path)
    assert p.command(PAPER)[1:] == ["-m", "papertrader", "--data-dir", str(tmp_path), "--port", "4002", "--desk", "31"]
    monkeypatch.setattr(p, "command", lambda cfg: [sys.executable, "-c", FAKE, str(tmp_path)])
    p.start(PAPER)
    try:
        assert p.status()["running"] and p.status()["connected"]
        env = json.loads((tmp_path / "auto_trade/env.json").read_text())
        assert "SOME_API_KEY" not in env and not [k for k in env if k.startswith("IBKR_ENGINE")]
        with pytest.raises(PlanError, match="已经在跑"):
            p.start(PAPER)
    finally:
        p.proc.kill()
        p.proc.wait()


def test_exit_reason_reaches_the_user(tmp_path, monkeypatch):
    p = Paper(tmp_path)
    monkeypatch.setattr(p, "command", lambda cfg: [sys.executable, "-c", "raise SystemExit(3)"])
    with pytest.raises(PlanError, match="已经有一个"):
        p.start(PAPER)


def test_ask_waits_for_the_reply(tmp_path):
    p = Paper(tmp_path)
    with pytest.raises(PlanError, match="没在跑"):
        p.ask("flat", "x")
    p.folder.mkdir()
    (p.folder / "paper_status.json").write_text(json.dumps({"at": time.time(), "stopped": False}))
    import sqlite3

    db = sqlite3.connect(p.folder / "paper.db", isolation_level=None, check_same_thread=False)
    db.execute("CREATE TABLE commands (id INTEGER PRIMARY KEY, at REAL, plan_id TEXT, action TEXT, price REAL, token TEXT, actor TEXT, reply TEXT)")

    def answer(text):
        time.sleep(0.2)
        db.execute("UPDATE commands SET reply=? WHERE reply IS NULL", (text,))

    for text in ("", "限价离现价太远"):
        t = threading.Thread(target=answer, args=(text,))
        t.start()
        if text:
            with pytest.raises(PlanError, match="太远"):
                p.ask("flat", "x", 9.0)
        else:
            p.ask("flat", "x")
        t.join()
    assert db.execute("SELECT action, price FROM commands").fetchall() == [("flat", 0.0), ("flat", 9.0)]


@pytest.mark.parametrize("running,state,reply,dropped,error", [
    (False, None, None, True, ""),            # 程序还没起来
    (True, None, IDLE, True, ""),             # 起来了，还没接手
    (True, "待开", "", False, ""),             # 接手了，交给它停
    (True, "运行", "", False, ""),
    (True, "运行", "别的原因", False, "别的原因"),
    (False, "运行", None, False, "自动重开"),   # 做到一半退了，手里可能有持仓，不能当没做过
    (True, "已结束", IDLE, False, "已经结束"),
])  # fmt: skip
def test_stop_drops_only_what_nobody_took(tmp_path, monkeypatch, running, state, reply, dropped, error):
    p, gone = Paper(tmp_path), []
    monkeypatch.setattr(p, "status", lambda: {"running": running, "plans": {"x": {"state": state}} if state else {}})

    def answer(action, plan_id, actor=""):
        assert (action, plan_id) == ("hold", "x")
        if reply:
            raise PlanError(reply)

    monkeypatch.setattr(p, "ask", answer if running else lambda *a, **k: pytest.fail("没在跑还去问"))
    if error:
        with pytest.raises(PlanError, match=error):
            p.stop("x", lambda: gone.append(1))
    else:
        p.stop("x", lambda: gone.append(1))
    assert bool(gone) is dropped


def test_drop_after_the_start(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    save(conn, tmp_path, item())
    pid = latest(conn)[0]["plan_id"]
    late = START + timedelta(minutes=1)
    with pytest.raises(PlanError, match="已经开始"):
        auto_trade.cancel(conn, late, pid)
    with pytest.raises(PlanError, match="已经结束"):
        auto_trade.drop(conn, START + timedelta(hours=3), pid)
    auto_trade.drop(conn, late, pid)
    assert latest(conn) == []


def test_confirm_boxes_come_from_the_kit():
    """自动交易的确认框一律用组件库的 DeskUI.confirm，不自己拿弹窗壳拼；只有填表的那个框用 modal。"""
    for path in (SRC / "web/static").glob("auto-trade*.js"):
        text = path.read_text(encoding="utf-8")
        assert text.count(".modal(") == (1 if path.name in ("auto-trade-form.js", "auto-trade-guide.js") else 0), path.name
    assert (SRC / "web/static/auto-trade-run.js").read_text(encoding="utf-8").count("DeskUI.confirm(") == 1


def test_leftovers_ignore_options_and_done_orders():
    pos = [NS(symbol="BRK B", sec_type="STK", qty=5), NS(symbol="BRK B", sec_type="OPT", qty=1), NS(symbol="ABCD", sec_type="STK", qty=9)]
    orders = [NS(symbol="BRK B", sec_type="STK", remaining=3), NS(symbol="BRK B", sec_type="STK", remaining=0)]
    broker = NS(positions=lambda: pos, open_orders=lambda: orders)
    assert leftovers(broker, "BRK.B") == {"pos": 5, "orders": 1}
    assert leftovers(broker, "ZZZZ") == {"pos": 0, "orders": 0}


def test_ai_cannot_press_the_buttons():
    """停止、留仓、平仓都标了不许 AI 点；提交等于同意下单，AI 的工具里没有这几个接口，确认框也只认鼠标和触控。"""
    js = (SRC / "web/static/auto-trade-run.js").read_text(encoding="utf-8")
    assert 'ATTR = \' data-ai-exempt="destructive"\'' in js
    for line in js.splitlines():
        if re.search(r"attr: .*data-atr-(hold|flat|edit|keep)", line):
            assert "ATTR" in line, line
    for path in (*SRC.glob("ai_*.py"), *SRC.glob("voice_*.py")):
        text = path.read_text(encoding="utf-8")
        assert "auto-trade/paper" not in text and "auto-trade/plans" not in text, path.name
    ui = (SRC / "web/static/desk-ui-plan.js").read_text(encoding="utf-8")
    assert "if (yes && !ev.detail) return" in ui and 'data-dui-yes="1" data-ai-exempt="destructive"' in ui


def test_real_command_loads_and_refuses_a_live_port(tmp_path, monkeypatch):
    """用真的启动命令和环境跑一次：代码都加载得到，端口不对就退出，不连任何网关。"""
    p = Paper(tmp_path)
    real = Paper.command
    monkeypatch.setattr(p, "command", lambda cfg: real(p, NS(ib_port=1, ib_client_id=31)))
    with pytest.raises(PlanError):
        p.start(PAPER)
    assert p.proc.returncode == 2, (p.folder / "paper.log").read_text()
    assert "Traceback" not in (p.folder / "paper.log").read_text()


@pytest.fixture
def web(engine, monkeypatch):
    from starlette.testclient import TestClient

    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.web.app import create_app

    monkeypatch.setattr("ibkr_engine.grid.paper.subprocess.Popen", lambda *a, **k: pytest.fail("启动了"))
    return TestClient(create_app(engine)), {"X-CSRF-Token": panel_csrf_token(engine)}


@pytest.mark.parametrize("name", ["paper/act", "plans", "check"])
def test_buttons_need_csrf(web, name):
    assert web[0].post(f"/api/auto-trade/{name}", json={}).status_code == 403


def test_live_engine_refuses_over_http(engine, web, monkeypatch):
    client, headers = web
    monkeypatch.setattr(engine.auto_trade_paper, "ready", lambda cfg: Paper.ready(NS(is_paper=False, ib_port=4001, ib_client_id=31)))
    assert client.get("/api/auto-trade/plans").json()["paper"]["ready"] is False
    priced(engine, monkeypatch)
    res = client.post("/api/auto-trade/plans", json={**item(start=engine.clock.now_utc()), "now": True}, headers=headers)
    assert res.status_code == 400 and "还没开放" in res.json()["error"]


@pytest.mark.parametrize("body", [{"action": "quit"}, {"action": "buy"}, {"action": "flat", "price": -1}, {"action": "flat", "price": "9"}])
def test_bad_commands_are_refused(web, monkeypatch, engine, body):
    monkeypatch.setattr(engine.auto_trade_paper, "ask", lambda *a, **k: pytest.fail("传过去了"))
    assert web[0].post("/api/auto-trade/paper/act", json=body, headers=web[1]).status_code == 400


# ---------- 实盘（ADR-0042） ----------
REAL = NS(is_paper=False, ib_port=4001, ib_client_id=31)


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr("ibkr_engine.grid.paper.LIVE_OPEN", True)


def test_keep_goes_through(web, monkeypatch, engine):
    """留仓的指令原样转给下单程序。"""
    got = []
    monkeypatch.setattr(engine.auto_trade_paper, "ask", lambda *a, **k: got.append(a) or "")
    web[0].post("/api/auto-trade/paper/act", json={"plan_id": "p1", "action": "keep"}, headers=web[1])
    assert len(got) == 1 and "keep" in got[0]


def test_live_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.grid.paper.LIVE_OPEN", False)
    assert not Live.ready(REAL)
    with pytest.raises(PlanError, match="连着实盘"):
        Live(tmp_path).set_account(REAL, ["U00000000"])


@pytest.mark.parametrize("cfg", [NS(is_paper=True, ib_port=4001, ib_client_id=31), NS(is_paper=False, ib_port=4002, ib_client_id=31), NS(is_paper=False, ib_port=7497, ib_client_id=31), PAPER])
def test_live_never_starts_off_the_live_account(one, opened, started, cfg):
    p, plan = one
    p.approve(plan)
    assert Live.ready(REAL) and not Live.ready(cfg)
    with pytest.raises(PlanError, match="连着实盘"):
        p.set_account(cfg, ["U00000000"])
    assert not p.wake(cfg, [plan], plan["start_ts"]) and not started


def test_real_plan_has_no_size_or_strategy_limit(tmp_path):
    """用户 2026-12-29 定：实盘多大、用哪套由确认框里定；模拟盘的上限不动。"""
    conn = init_db(tmp_path / "engine.db")
    put = lambda **k: auto_trade.save(conn, tmp_path, START - timedelta(hours=1), item(**k), **({} if "paper" in k else {"real": True}))  # noqa: E731
    assert put(shares=60000) and put(shares=300, strategy="3") and put(symbol="MNQ", shares=60)
    with pytest.raises(PlanError, match="6,000"):
        save(conn, tmp_path, item(shares=6003))


@pytest.fixture
def one(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    auto_trade.save(conn, tmp_path, START - timedelta(hours=1), item(), real=True)
    return Live(tmp_path), latest(conn)[0]


def rows(p):
    import sqlite3

    db = p.folder / "live.db"
    return sqlite3.connect(db).execute("SELECT plan_id, mark FROM confirmed").fetchall() if db.exists() else []


@pytest.fixture
def started(monkeypatch):
    """记下拉起过谁，不真的起进程；后台那一步当场做完。"""
    ran = []
    monkeypatch.setattr(Paper, "start", lambda self, cfg: ran.append(self.name))
    monkeypatch.setattr("ibkr_engine.grid.paper.threading", NS(Lock=threading.Lock, Thread=lambda target, **_: NS(start=target)))
    return ran


def test_live_does_only_the_plan_the_user_confirmed(one, opened, started):
    p, plan = one
    at = plan["start_ts"]
    assert not p.wants(plan) and not p.wake(REAL, [plan], at)
    p.approve(plan, "me")
    assert rows(p) == [(plan["plan_id"], auto_trade.mark(plan))]
    assert not p.wants({**plan, "high": plan["high"] + 0.5}) and not p.wake(REAL, [{**plan, "shares": 600}], at)
    assert not started
    assert p.wake(REAL, [plan], at) and started == ["live"]
    with pytest.raises(PlanError, match="不是实盘"):
        p.approve({**plan, "live": 0})


def test_account_is_the_one_logged_in(one, monkeypatch, opened):
    """用户 2026-12-29 定：账号不用填，提交时记下网关登录的那个。"""
    p, _ = one
    for accounts, why in (([], "还没读到"), (["U00000000", "U002"], "好几个"), (["DU0000000"], "不是实盘")):
        with pytest.raises(PlanError, match=why):
            p.set_account(REAL, accounts)
    assert not read_account(p.folder.parent)
    p.set_account(REAL, ["U00000000"])
    assert read_account(p.folder.parent) == "U00000000"
    assert "U00000000" not in " ".join(p.command(REAL)) and p.command(REAL)[-1] == "--live"
    monkeypatch.setattr(p, "status", lambda: {"running": True})
    p.set_account(REAL, ["U00000000"])
    with pytest.raises(PlanError, match="另一个账户"):
        p.set_account(REAL, ["U002"])


@pytest.mark.parametrize("ago, ok", [(-901, False), (-900, True), (0, True), (120, True), (121, False)])
def test_wakes_only_around_the_start(tmp_path, started, ago, ok):
    plan = {"plan_id": "p", "live": 1, "start_ts": 10_000}
    assert Paper(tmp_path).wake(PAPER, [plan], 10_000 + ago) is ok and bool(started) is ok
    assert not Paper(tmp_path).wake(PAPER, [{**plan, "live": 0}], 10_000)


def test_wakes_again_for_a_half_done_plan(tmp_path, monkeypatch, started):
    """做到一半程序没了：不看开始时间，拉起来接着管；在跑就不再起；连着起不来就越隔越久。"""
    clock = [1000.0]
    monkeypatch.setattr("ibkr_engine.grid.paper.time.monotonic", lambda: clock[0])
    p = Paper(tmp_path)
    p.folder.mkdir()
    put = lambda **k: (p.folder / "paper_status.json").write_text(json.dumps({"at": time.time(), "stopped": True, "plans": {"x": {"state": "运行"}}, **k}))  # noqa: E731
    put(stopped=False)
    assert not p.wake(PAPER, [], 0)
    put()
    assert p.wake(PAPER, [], 0) and not p.wake(PAPER, [], 0)
    clock[0] += 16
    assert p.wake(PAPER, [], 0)
    clock[0] += 16
    assert not p.wake(PAPER, [], 0)
    clock[0] += 15
    assert p.wake(PAPER, [], 0) and len(started) == 3
    clock[0] += 1000
    put(plans={"x": {"state": "已结束"}})
    assert not p.wake(PAPER, [], 0)


def test_why_it_did_not_start_reaches_the_page(tmp_path, monkeypatch, started):
    p = Paper(tmp_path)

    def bad(cfg):
        raise PlanError("起不来")

    monkeypatch.setattr(p, "start", bad)
    assert p.wake(PAPER, [{"plan_id": "p", "live": 1, "start_ts": 100}], 100) and p.status()["error"] == "起不来"


def test_live_over_http(engine, web, monkeypatch, opened, started):
    """连着实盘时提交一次就算确认；读不到登录的账户先拦下、什么都不存；账号不回给页面。"""
    client, headers = web
    monkeypatch.setattr(type(engine.cfg), "is_paper", property(lambda self: False))
    monkeypatch.setattr(engine.auto_trade_live, "ready", lambda cfg: True)
    priced(engine, monkeypatch)
    start = engine.clock.now_utc().replace(hour=15, minute=0, second=0, microsecond=0)
    while session_error({"symbol": "ABCD", "start_ts": int(start.timestamp()), "end_ts": int(start.timestamp()) + 7200}):
        start += timedelta(days=1)
    engine.clock = FrozenClock(start)
    woken = []
    monkeypatch.setattr(engine.auto_trade_live, "wake", lambda cfg, plans, ts: woken.append([p["plan_id"] for p in plans if p["live"]]))
    send = lambda **b: client.post("/api/auto-trade/plans", json={**item(start=start, shares=300), "now": True, **b}, headers=headers)  # noqa: E731
    page = lambda: client.get("/api/auto-trade/plans").json()  # noqa: E731
    logged = []
    monkeypatch.setattr(engine.broker._inner, "managed_accounts", lambda: logged)
    monkeypatch.setattr("ibkr_engine.web.routes_auto_trade.check_sides", lambda *a: {"ok": True, "state": "ok", "text": "", "notes": []})  # 保证金另测
    assert send(book="live").status_code == 400 and not page()["plans"]
    logged.append("U00000000")
    for old in ({"book": "paper"}, {}):  # 页面是连模拟盘时打开的，或升级前的旧页面
        res = send(**old)
        assert res.status_code == 400 and "连的是实盘" in res.json()["error"] and not page()["plans"]
    assert send(book="live").status_code == 200
    [p] = page()["plans"]
    assert p["sure"] is True and page()["paper"]["real"] is True and woken == [[p["plan_id"]]] and not started  # 马上去叫下单程序
    assert send(live=False).status_code == 200 and [x["sure"] for x in page()["plans"] if x["live"]] == [True]
    assert "U00000000" not in client.get("/api/auto-trade/plans").text


def test_real_command_for_live_refuses_without_an_account(tmp_path):
    """用真的启动命令跑一次实盘程序：没设账号就在连盈透之前退出，原因传得回来。"""
    p = Live(tmp_path)
    with pytest.raises(PlanError, match="还没设实盘账号"):
        Paper.start(NS(**{k: getattr(p, k) for k in ("folder", "status", "command", "label", "name")}, proc=None, ready=lambda cfg: True), REAL)


# ---------- 盘中改 ----------
@pytest.fixture
def running(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    return conn, save(conn, tmp_path, item())


def test_edit_a_running_plan(running):
    conn, pid = running
    now, end = START + timedelta(minutes=30), int(START.timestamp()) + 5400
    with pytest.raises(PlanError, match="已经开始"):  # 普通的保存还是不让改
        auto_trade.cancel(conn, now, pid)
    old, new = auto_trade.edited(conn, now, {**item(high=105, stop_high=108), "plan_id": pid, "end": end + 0.0, "strategy": "3", "symbol": "ZZZZ"})
    assert latest(conn)[0]["high"] == 104  # 下单程序照办之前不存
    assert (new["high"], new["end_ts"], new["strategy"], new["symbol"], new["num"]) == (105, end, "1", "ABCD", old["num"])
    auto_trade.record(conn, now, new)
    [p] = auto_trade.page_data(conn, "x", now)["plans"]
    assert p["high"] == 105 and [c[0] for c in p["edits"][-1]["changes"]] == ["high", "stop_high", "end_ts"]


@pytest.mark.parametrize(
    ("over", "minutes", "why"),
    [
        ({}, 30, "还没改"), ({"high": 105}, -5, "没在跑"), ({"high": 105}, 121, "没在跑"), ({"high": 99}, 30, "小于最高"),
        ({"shares": 100}, 30, "3 的倍数"), ({"stop_low": 101}, 30, "低于最低价"), ({"end": int(START.timestamp()) + 1800}, 30, "晚于现在"),
        ({"end": "x"}, 30, "晚于现在"), ({"shares": 6003}, 30, "6,000"), ({"plan_id": "zz"}, 30, "找不到"),
    ],
)  # fmt: skip
def test_bad_edits(running, over, minutes, why):
    conn, pid = running
    with pytest.raises(PlanError, match=why):
        auto_trade.edited(conn, START + timedelta(minutes=minutes), {**item(), "plan_id": pid, **over})


def test_unanswered_edit_is_withdrawn(tmp_path, monkeypatch):
    """没等到回话就作废，不能过一会儿又偷偷改了。"""
    import sqlite3

    p = Paper(tmp_path)
    p.folder.mkdir()
    db = sqlite3.connect(p.folder / "paper.db", isolation_level=None)
    db.execute("CREATE TABLE commands (id INTEGER PRIMARY KEY, at REAL, plan_id TEXT, action TEXT, price REAL, token TEXT, actor TEXT, reply TEXT)")
    monkeypatch.setattr(p, "status", lambda: {"running": True})
    monkeypatch.setattr("ibkr_engine.grid.paper.time", NS(time=time.time, sleep=lambda _: None))
    new = {**item(), "plan_id": "x", "end_ts": 1}
    with pytest.raises(PlanError, match="没有改"):
        p.edit(new, new, lambda: pytest.fail("存了"))
    assert db.execute("SELECT count(*) FROM commands WHERE reply IS NULL").fetchone() == (0,)


def test_unsure_edit_keeps_both_confirmed(tmp_path, monkeypatch):
    """程序接下了却没回话：不说「没改」，两份都还算确认过；同时来第二次修改直接回绝。"""
    p = Live(tmp_path)
    old, new = ({**item(), "plan_id": "x", "end_ts": e} for e in (1, 2))
    monkeypatch.setattr("ibkr_engine.grid.paper.mark", lambda plan: f"m{plan['end_ts']}")
    p.approve(old)
    db = sqlite3.connect(p.folder / "live.db", isolation_level=None)
    db.execute("CREATE TABLE commands (id INTEGER PRIMARY KEY, at REAL, plan_id TEXT, action TEXT, price REAL, token TEXT, actor TEXT, reply TEXT)")
    monkeypatch.setattr(p, "status", lambda: {"running": True})

    def taken(_):
        db.execute("UPDATE commands SET reply=? WHERE reply IS NULL", (TAKEN,))
        with pytest.raises(PlanError, match="上一次修改还没做完"):
            p.edit(old, new, lambda: None)

    monkeypatch.setattr("ibkr_engine.grid.paper.time", NS(time=time.time, sleep=taken))
    with pytest.raises(PlanError, match="有没有照办"):
        p.edit(old, new, lambda: pytest.fail("存了"))
    assert p.wants(old) and p.wants(new)
    # 说不准那次其实改成了。再改一次被拒绝，正在跑的那份不能丢
    third = {**new, "end_ts": 3}
    monkeypatch.setattr(p, "ask", lambda *a, **k: (_ for _ in ()).throw(PlanError("现价已经过了新的止损")))
    with pytest.raises(PlanError, match="止损"):
        p.edit(old, third, lambda: None)
    assert p.wants(old) and p.wants(new) and not p.wants(third)
    monkeypatch.setattr(p, "ask", lambda *a, **k: None)
    p.edit(old, third, lambda: None)
    assert not p.wants(old) and not p.wants(new) and p.wants(third)


@pytest.mark.parametrize(("stopped", "state", "says"), [(True, "运行", True), (False, "运行", False), (True, "已结束", False)])
def test_stopped_program_shows_in_the_alarm_list(engine, stopped, state, says):
    p = engine.auto_trade_paper
    p.folder.mkdir(parents=True, exist_ok=True)
    path = p.folder / "paper_status.json"
    path.write_text(json.dumps({"at": time.time(), "stopped": stopped, "plans": {"x": {"state": state}}}))
    active = lambda: [r["alarm_key"] for r in engine.store.list_alarm_notices() if r["active"]]  # noqa: E731
    engine.snapshot()
    assert ("auto-trade:paper" in active()) is says
    path.write_text(json.dumps({"at": time.time(), "stopped": False, "plans": {}}))
    engine._snapshot_cache = None
    engine.snapshot()
    assert "auto-trade:paper" not in active()


def test_each_leftover_is_told_even_after_the_last_notice_was_closed(engine):
    """一条的提醒关掉了，它试完放弃、或另一条也没平掉，都要再弹；平完了自己消失。"""
    p = engine.auto_trade_paper
    p.folder.mkdir(parents=True, exist_ok=True)

    def shown(**plans):
        rows = {k: {"state": "运行", "num": int(k[1:]), "halt": "停盘了，还剩 9 股没平", "stuck": v, "note": "到点收工"} for k, v in plans.items()}
        (p.folder / "paper_status.json").write_text(json.dumps({"at": time.time(), "stopped": False, "plans": rows}))
        engine._snapshot_cache = None
        engine.snapshot()
        return [r["alarm_key"] for r in engine.store.list_alarm_notices() if r["alarm_key"].startswith("auto-trade")]

    assert shown(p1=False) == ["auto-trade:paper:1:halt"]
    engine.store.dismiss_alarm_notices("auto-trade:paper:1:halt")
    assert shown(p1=False) == []
    assert shown(p1=True) == ["auto-trade:paper:1:stuck"]
    engine.store.dismiss_alarm_notices("auto-trade:paper:1:stuck")
    assert shown(p1=True, p2=True) == ["auto-trade:paper:2:stuck"]
    shown()
    assert shown() == []


def test_back_online_notice_stays_until_closed(engine):
    """断线恢复后的提醒：程序停着、合天晚开也读得到；每条只弹一次，关掉的不再弹，没关的不自动收回。"""
    p = engine.auto_trade_paper
    p.folder.mkdir(parents=True, exist_ok=True)
    assert p.told() == []  # 还没跑过
    db = sqlite3.connect(p.folder / "paper.db")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE book (id INTEGER)")
    db.commit()
    assert p.told() == []  # 旧版的库
    db.execute("CREATE TABLE told (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, num INTEGER NOT NULL, bad INTEGER NOT NULL, body TEXT NOT NULL)")
    db.executemany("INSERT INTO told (at, num, bad, body) VALUES (?,?,?,?)", [(100.5, 7, 0, "AT7 断线 32 分钟，已恢复，没有成交"), (100.5, 8, 1, "AT8 断线 32 分钟，已恢复，持仓对不上")])
    db.commit()
    db.close()  # 程序退出，日志文件也没了
    assert not (p.folder / "paper.db-wal").exists()

    def shown():
        engine._snapshot_cache = None
        engine.snapshot()
        return {v["text"]: v for v in engine.fill_notice_payload()["notices"] if "auto-back" in v["id"]}

    first = shown()
    assert set(first) == {"自动交易 AT8 断线 32 分钟，已恢复，持仓对不上", "自动交易 AT7 断线 32 分钟，已恢复，没有成交"}
    ok, bad = (next(v for k, v in first.items() if n in k) for n in ("AT7", "AT8"))
    assert ok["hint"] and not ok["severe"] and bad["severe"]
    engine.clear_message(ok["id"])
    (p.folder / "paper_status.json").write_text(json.dumps({"at": time.time(), "stopped": False, "plans": {}}))
    for _ in range(3):
        assert len(shown()) == 1
    (p.folder / "paper.db").unlink()  # 库没了，没关的还在，关掉的不回来
    assert len(shown()) == 1
    engine.clear_message(bad["id"])
    assert shown() == {}


def test_edit_over_http(engine, web, monkeypatch):
    client, headers = web
    now = engine.clock.now_utc()
    monkeypatch.setattr(auto_trade, "session_error", lambda plan: "")
    pid = auto_trade.save(engine.store.conn, engine.cfg.data_dir, now - timedelta(hours=1), item(start=now - timedelta(minutes=10)), paper=True)
    sent = []
    monkeypatch.setattr(engine.auto_trade_paper, "ask", lambda *a, **k: sent.append((a, json.loads(k["token"]))))
    monkeypatch.setattr("ibkr_engine.web.routes_auto_trade.check_sides", lambda *a: {"ok": True, "state": "ok", "text": "", "notes": []})  # 保证金另测
    body = {**item(start=now, high=105), "plan_id": pid, "action": "edit"}
    assert client.post("/api/auto-trade/paper/act", json=body).status_code == 403
    assert client.post("/api/auto-trade/paper/act", json=body, headers=headers).status_code == 200
    assert sent[0][0] == ("edit", pid) and sent[0][1]["high"] == 105 and latest(engine.store.conn)[0]["high"] == 105


def test_fills_and_orders_say_auto_trade():
    from ibkr_engine.models import AUTO_TRADE_CLIENT_IDS, fill_source_zh, order_source_zh

    trader = SRC.parents[2] / "papertrader/src/papertrader"
    if trader.is_dir():
        ids = {int(re.search(r"^CLIENT_ID = (\d+)", (trader / f).read_text(), re.M)[1]) for f in ("guard.py", "live.py")}
        assert ids == set(AUTO_TRADE_CLIENT_IDS)
    assert [fill_source_zh(c, True, 71) for c in (71, 77, 75, 0)] == ["引擎单", "自动交易", "自动交易", "手动单"]
    assert fill_source_zh(77, False, 71) == "" and order_source_zh(NS(client_id=77), 71) == "自动交易"


def test_page_edit_button():
    js = (SRC / "web/static/auto-trade-run.js").read_text(encoding="utf-8")
    [line] = [x for x in js.splitlines() if re.search(r"attr: .*data-atr-edit", x)] or [""]
    assert "data-atr-edit" in line
    assert 'period = "1min"' in (SRC / "web/static/auto-trade.js").read_text(encoding="utf-8")  # 监控页一打开是 1 分（用户平常看的）


# ---------- 在跑或快开始时不升级 ----------
@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize(("state", "running", "minutes", "busy"), [
    (None, False, -30, False),      # 还早
    (None, False, -10, True),       # 快开始了，程序马上要被拉起来
    ("待开", True, -10, True),
    ("运行", True, 30, True),
    ("运行", False, 30, True),      # 做到一半退了，正等着重开
    ("运行", True, 125, True),      # 过了截止还没平干净
    ("运行", False, 125, False),    # 起不来又过了截止：要能升级，才修得好
    ("已结束", True, 30, False),
    ("没跑", True, 30, False),
])  # fmt: skip
def test_no_upgrade_while_a_plan_runs(engine, monkeypatch, live, state, running, minutes, busy):
    pid = auto_trade.save(engine.store.conn, engine.cfg.data_dir, START - timedelta(hours=1), item(), paper=True)
    program = engine.auto_trade_live if live else engine.auto_trade_paper
    folder = program.folder
    folder.mkdir(parents=True, exist_ok=True)
    if live:
        monkeypatch.setattr(type(engine.cfg), "is_paper", property(lambda self: False))
        with closing(sqlite3.connect(folder / "live.db")) as db, db:
            db.execute("CREATE TABLE confirmed (plan_id TEXT, mark TEXT)")
            db.execute("INSERT INTO confirmed VALUES (?, ?)", (pid, mark(latest(engine.store.conn)[0])))
    plans = {pid: {"state": state}} if state else {}
    (folder / f"{program.name}_status.json").write_text(json.dumps({"at": time.time(), "stopped": not running, "plans": plans}))
    engine.clock = NS(now_utc=lambda: START + timedelta(minutes=minutes))
    got, why = AutoUpdater(data_dir=engine.cfg.data_dir).check_trading_busy(engine)
    assert got is busy and ("AT1" in why) is busy


def test_upgrade_waits_when_plans_cannot_be_read(engine, monkeypatch):
    monkeypatch.setattr(auto_trade, "latest", lambda conn: 1 / 0)
    assert AutoUpdater(data_dir=engine.cfg.data_dir).check_trading_busy(engine)[0] is True


def test_live_page_cannot_submit_to_paper(engine, web, monkeypatch):
    client, headers = web
    monkeypatch.setattr(engine.auto_trade_paper, "ready", lambda cfg: True)
    res = client.post("/api/auto-trade/plans", json=item(book="live"), headers=headers)
    assert res.status_code == 400 and "连的是模拟盘" in res.json()["error"]
    assert not latest(engine.store.conn)


# ---------- 外来域名（DNS 重绑定） ----------
@pytest.mark.parametrize(("host", "status"), [
    ("evil.example:8787", 403), ("127.0.0.1.evil.example", 403), ("evil.ts.net.example", 403),
    ("127.0.0.1:8787", 200), ("localhost:8787", 200), ("[::1]:8787", 200), ("mymac", 200), ("mymac.tail0.ts.net", 200), ("desk.example.com", 200),
])  # fmt: skip
def test_only_known_hosts(engine, web, host, status):
    from dataclasses import replace

    from starlette.websockets import WebSocketDisconnect

    engine.cfg = replace(engine.cfg, panel_public_url="https://desk.example.com/")
    client, _ = web
    assert client.get("/api/auto-trade/plans", headers={"host": host}).status_code == status
    assert client.get("/assistant/v1/none", headers={"host": host}).status_code != 403
    if status == 403:
        with pytest.raises(WebSocketDisconnect) as closed, client.websocket_connect("/api/ws/panel", headers={"host": host}):
            pass
        assert closed.value.code == 4403 and closed.value.reason == "host"
