"""模拟盘下单程序的开关和传话：只在模拟账户能开，合天自己不发单，不照办要说原因。数据都是编的。"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.auto_trade import PlanError, latest, session_error
from ibkr_engine.grid.paper import Live, Paper, leftovers

SRC = Path(__file__).resolve().parents[1] / "src/ibkr_engine"
START = datetime(2026, 12, 29, 14, 0, tzinfo=UTC)  # 周二美东 9:00
PAPER = NS(is_paper=True, ib_port=4002)


def item(symbol="ABCD", start=START, minutes=120, **more):
    ts = int(start.timestamp())
    return {"symbol": symbol, "start": ts, "end": ts + minutes * 60, "low": 100, "high": 104, "strategy": "1", "shares": 300, "dev": 0.4,
            "stop_low": 98, "stop_high": 106, "live": True, **more}  # fmt: skip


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
        ("ABCD", datetime(2027, 1, 2, 15, 0, tzinfo=UTC), 60, False),    # 周六
        ("ABCD", datetime(2027, 1, 1, 15, 0, tzinfo=UTC), 60, False),    # 元旦
        ("MNQ", START.replace(hour=20), 120, True),
        ("MNQ", START.replace(hour=21, minute=30), 60, False),  # 碰到 17:00
        ("MNQ", datetime(2027, 1, 2, 15, 0, tzinfo=UTC), 60, False),
    ],
)  # fmt: skip
def test_hours(symbol, start, minutes, ok):
    ts = int(start.timestamp())
    assert (session_error({"symbol": symbol, "start_ts": ts, "end_ts": ts + minutes * 60}) == "") is ok


@pytest.mark.parametrize("cfg", [NS(is_paper=False, ib_port=4002), NS(is_paper=True, ib_port=4001), NS(is_paper=False, ib_port=4001), NS(is_paper=True, ib_port=7496)])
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
    assert p.command(PAPER)[1:] == ["-m", "papertrader", "--data-dir", str(tmp_path), "--port", "4002"]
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


def test_leftovers_ignore_options_and_done_orders():
    pos = [NS(symbol="BRK B", sec_type="STK", qty=5), NS(symbol="BRK B", sec_type="OPT", qty=1), NS(symbol="ABCD", sec_type="STK", qty=9)]
    orders = [NS(symbol="BRK B", sec_type="STK", remaining=3), NS(symbol="BRK B", sec_type="STK", remaining=0)]
    broker = NS(positions=lambda: pos, open_orders=lambda: orders)
    assert leftovers(broker, "BRK.B") == {"pos": 5, "orders": 1}
    assert leftovers(broker, "ZZZZ") == {"pos": 0, "orders": 0}


def test_ai_cannot_press_the_buttons():
    """启动、停止、不开仓、平仓都标了不许 AI 点；AI 的工具里也没有这几个接口。"""
    js = (SRC / "web/static/auto-trade-run.js").read_text(encoding="utf-8")
    assert 'ATTR = \' data-ai-exempt="destructive"\'' in js
    for line in js.splitlines():
        if re.search(r"attr: .*data-atr-(start|stop|hold|flat|go)", line):
            assert "ATTR" in line, line
    for path in (*SRC.glob("ai_*.py"), *SRC.glob("voice_*.py")):
        assert "auto-trade/paper" not in path.read_text(encoding="utf-8"), path.name


def test_real_command_loads_and_refuses_a_live_port(tmp_path, monkeypatch):
    """用真的启动命令和环境跑一次：代码都加载得到，端口不对就退出，不连任何网关。"""
    p = Paper(tmp_path)
    real = Paper.command
    monkeypatch.setattr(p, "command", lambda cfg: real(p, NS(ib_port=1)))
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


@pytest.mark.parametrize("name", ["start", "stop", "act"])
def test_buttons_need_csrf(web, name):
    assert web[0].post(f"/api/auto-trade/paper/{name}", json={}).status_code == 403


def test_live_engine_refuses_over_http(engine, web, monkeypatch):
    client, headers = web
    monkeypatch.setattr(engine.auto_trade_paper, "ready", lambda cfg: Paper.ready(NS(is_paper=False, ib_port=4001)))
    assert client.get("/api/auto-trade/plans").json()["paper"]["ready"] is False
    res = client.post("/api/auto-trade/paper/start", json={}, headers=headers)
    assert res.status_code == 400 and "模拟盘" in res.json()["error"]
    start = engine.clock.now_utc() + timedelta(hours=1)
    res = client.post("/api/auto-trade/plans", json=item(start=start.replace(minute=0, second=0, microsecond=0)), headers=headers)
    assert res.status_code == 400 and "还没开放" in res.json()["error"]


@pytest.mark.parametrize("body", [{"action": "quit"}, {"action": "buy"}, {"action": "flat", "price": -1}, {"action": "flat", "price": "9"}])
def test_bad_commands_are_refused(web, monkeypatch, engine, body):
    monkeypatch.setattr(engine.auto_trade_paper, "ask", lambda *a, **k: pytest.fail("传过去了"))
    assert web[0].post("/api/auto-trade/paper/act", json=body, headers=web[1]).status_code == 400


# ---------- 实盘（ADR-0042） ----------
REAL = NS(is_paper=False, ib_port=4001)


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr("ibkr_engine.grid.paper.LIVE_OPEN", True)


def test_live_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.grid.paper.LIVE_OPEN", False)
    assert not Live.ready(REAL)
    with pytest.raises(PlanError, match="连着实盘"):
        Live(tmp_path).confirm(REAL, {"live": 1}, "x")


@pytest.mark.parametrize("cfg", [NS(is_paper=True, ib_port=4001), NS(is_paper=False, ib_port=4002), NS(is_paper=False, ib_port=7497), PAPER])
def test_live_never_starts_off_the_live_account(tmp_path, monkeypatch, opened, cfg):
    monkeypatch.setattr("ibkr_engine.grid.paper.subprocess.Popen", lambda *a, **k: pytest.fail("启动了"))
    assert Live.ready(REAL) and not Live.ready(cfg)
    with pytest.raises(PlanError, match="连着实盘"):
        Live(tmp_path).confirm(cfg, {"live": 1}, "x")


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


def test_live_confirms_exactly_the_plan_that_was_shown(one, monkeypatch, opened):
    p, plan = one
    ran, seen = [], auto_trade.mark(plan)
    monkeypatch.setattr(p, "start", lambda cfg: ran.append(p.command(cfg)))
    for bad, why in (((plan, seen), "实盘账号"), ((plan, seen, "DU0000000"), "账号不对"), (({**plan, "high": 104.5}, seen, "U00000000"), "刚改过"),
                     ((None, seen, "U00000000"), "找不到"), (({**plan, "live": 0}, seen, "U00000000"), "找不到")):  # fmt: skip
        with pytest.raises(PlanError, match=why):
            p.confirm(REAL, *bad)
    assert not ran and not rows(p)
    p.confirm(REAL, plan, seen, "u00000000")
    assert ran[0][-1] == "--live" and "U00000000" not in " ".join(ran[0]) and rows(p) == [(plan["plan_id"], seen)]
    p.confirm(REAL, plan, seen)  # 账号设过一次就不用再填
    assert len(ran) == 2


def test_confirming_another_while_running(one, monkeypatch, opened):
    """已经在跑：不另起一个，等它说接到了；没接到要报出来，不能当成启动了。"""
    p, plan = one
    seen, minds = auto_trade.mark(plan), [plan["plan_id"]]
    monkeypatch.setattr(p, "start", lambda cfg: pytest.fail("又起了一个"))
    from ibkr_engine.grid.paper import write_account

    write_account(p.folder.parent, "U00000000")
    monkeypatch.setattr(p, "status", lambda: {"running": True, "minds": minds})
    monkeypatch.setattr("ibkr_engine.grid.paper.time.sleep", lambda _: None)
    p.confirm(REAL, plan, seen)
    with pytest.raises(PlanError, match="先停止"):
        p.confirm(REAL, plan, seen, "U002")
    minds.clear()
    with pytest.raises(PlanError, match="没有接到"):
        p.confirm(REAL, plan, seen)


def test_live_over_http(engine, web, monkeypatch, opened):
    """连着实盘时：页面拿到「实盘」和「设没设账号」，拿不到账号本身；启动要带着指纹。"""
    client, headers = web
    monkeypatch.setattr(type(engine.cfg), "is_paper", property(lambda self: False))
    monkeypatch.setattr(engine.auto_trade_live, "ready", lambda cfg: True)
    ran = []
    monkeypatch.setattr(engine.auto_trade_live, "start", lambda cfg: ran.append(1))
    monkeypatch.setattr(engine.auto_trade_paper, "start", lambda cfg: pytest.fail("启动了模拟盘的"))
    start = (engine.clock.now_utc() + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
    while session_error({"symbol": "ABCD", "start_ts": int(start.timestamp()), "end_ts": int(start.timestamp()) + 7200}):
        start += timedelta(days=1)
    made = client.post("/api/auto-trade/plans", json=item(start=start, shares=300), headers=headers)
    assert made.status_code == 200, made.text
    page = client.get("/api/auto-trade/plans").json()
    assert page["paper"]["real"] is True and page["paper"]["account"] is False
    p = page["plans"][0]
    go = lambda **b: client.post("/api/auto-trade/paper/start", json=b, headers=headers)  # noqa: E731
    assert go().status_code == 400 and go(plan_id=p["plan_id"], mark="x", account="U00000000").status_code == 400 and not ran
    assert go(plan_id=p["plan_id"], mark=p["mark"], account="U00000000").status_code == 200 and ran == [1]
    after = client.get("/api/auto-trade/plans").text
    assert '"account":true' in after and "U00000000" not in after


def test_real_command_for_live_refuses_without_an_account(tmp_path):
    """用真的启动命令跑一次实盘程序：没设账号就在连盈透之前退出，原因传得回来。"""
    p = Live(tmp_path)
    with pytest.raises(PlanError, match="还没设实盘账号"):
        Paper.start(NS(**{k: getattr(p, k) for k in ("folder", "status", "command", "label", "name")}, proc=None, ready=lambda cfg: True), REAL)
