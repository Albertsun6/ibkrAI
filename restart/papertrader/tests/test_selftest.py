"""自检脚本：对着假盈透走一遍；出岔子时要先平干净再报没通过。"""

import sys
from pathlib import Path

import pytest
from fakeib import Rig, plan
from papertrader.store import CODE, Store
from test_run import delayed

sys.path.insert(0, str(Path(__file__).parents[1]))
import selftest  # noqa: E402


def drive(tmp_path, prices, breaks=None, lag=0, trio=False):
    p = plan(low=100.0, high=104.0, stop_low=60.0, stop_high=140.0)
    rig, said, sent, path = Rig(Store(tmp_path), plans=[p]), [], [], iter(prices)

    def broker():
        live = [x for x in rig.ib.book.values() if x.state in ("live", "held")]
        return {
            "pos": rig.ib.pos, "orders": len(live), "entries": sum(x.ref.endswith("entry") for x in live),
            "stops": sum(x.qty - x.filled for x in live if x.trigger),
            "rows": [{"oid": x.oid, "kind": x.ref.rsplit("-", 1)[-1], "side": x.side, "qty": x.qty, "parent": x.parent, "oca": x.oca} for x in live],
            "execs": {e[1]: rig.ib.book[e[0]].ref.rsplit("-", 1)[-1] for e in rig.ib.execs},
        }  # fmt: skip

    def act(action, price=0.0):
        sent.append(action)
        if breaks == action and sent.count(action) == 1:
            return None  # 指令丢了
        assert rig.t.command(p["plan_id"], action, price) == ""

    past = []

    def sleep(_):
        past.append(next(path, 100.6))
        if lag:  # 程序看到的是 lag 步以前的价，盈透按真实价撮合
            delayed(rig, past[max(0, len(past) - 1 - lag)], real=past[-1])
        else:
            rig.bar(past[-1])

    if lag:
        rig.gw.watch("ABCD", 77, "STK")
        rig.gw.marketDataType(rig.gw.watching["ABCD"][0], 3)

    run = lambda: rig.t.view()["plans"][p["plan_id"]]  # noqa: E731
    if trio:
        return rig, said, sent, lambda: selftest.trio_steps(run, act, broker, sleep, said.append, lambda: p["end_ts"] - rig.ib.now)
    return rig, said, sent, lambda: selftest.steps(run, act, broker, sleep, said.append)


def test_walks_through_every_button(tmp_path, monkeypatch):
    rig, said, sent, go = drive(tmp_path, [102.0] * 14 + [100.4])
    go()
    assert sent == ["hold", "resume", "flat", "flat"] and len(said) == 6 and all(x.startswith("通过") for x in said)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


@pytest.mark.parametrize("real", [100.4, 99.0, 103.7, 105.0])
def test_works_when_the_program_sees_old_prices(tmp_path, real):
    rig, said, sent, go = drive(tmp_path, [102.0] * 14 + [real] * 500, lag=120)
    go()
    assert sent[:2] == ["hold", "resume"] and sent[-1] == "flat" and all(x.startswith("通过") for x in said)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


@pytest.mark.parametrize("broken", ["hold", "resume"])
def test_a_step_that_fails_is_reported_after_flattening(tmp_path, broken):
    rig, said, sent, go = drive(tmp_path, [102.0] * 14 + [100.4], broken)
    with pytest.raises(selftest.Failed):
        go()
    assert sent[-1] == "flat" and rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


UP = [102.0] * 14 + [100.4] * 6 + [103.6] * 6 + [102.0] * 5000


def test_trio_all_three_checks(tmp_path):
    rig, said, sent, go = drive(tmp_path, UP, trio=True)
    assert go() == [] and not sent and len(said) == 5 and all(x.startswith("通过") for x in said)
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_trio_says_what_it_could_not_test(tmp_path):
    rig, said, sent, go = drive(tmp_path, [102.0] * 6000, trio=True)
    assert len(go()) == 3
    rig, said, sent, go = drive(tmp_path / "b", [102.0] * 14 + [100.2] * 6 + [102.0] * 6000, trio=True)
    assert go() == ["一张成交、另外两张撤掉"]


@pytest.mark.parametrize("bad, why", [("no_group", "没配齐"), ("no_clock", "没配齐"), ("left_over", "没撤干净"), ("clock_dead", "程序补平")])
def test_trio_catches_a_broker_that_behaves_differently(tmp_path, monkeypatch, bad, why):
    """盈透的做法和我们想的不一样时，自检要报出来，并且平干净。"""
    rig, said, sent, go = drive(tmp_path, UP, trio=True)
    ask, wrap = selftest.whole, {"no_group": lambda x: {**x, "oca": ""}, "no_clock": lambda x: x}
    if bad == "clock_dead":
        trade = rig.ib.trade
        monkeypatch.setattr(rig.ib, "trade", lambda price: [setattr(x, "gat", "9") for x in rig.ib.book.values() if x.type == "MKT"] and None or trade(price))
    else:
        def seen(b):
            rows = [wrap.get(bad, lambda x: x)(x) for x in b["rows"] if bad != "no_clock" or x["kind"] != "clock"]
            if bad == "left_over" and "take" in b["execs"].values():
                rows.append({"oid": 1, "kind": "guard", "side": 1, "qty": 100, "parent": 0, "oca": "old"})
            return ask({**b, "rows": rows})
        monkeypatch.setattr(selftest, "whole", seen)
    with pytest.raises(selftest.Failed, match=why):
        go()
    assert rig.ib.pos == 0 and not rig.ib.active() and rig.r.state == "已结束"


def test_nothing_happens_without_typing_start(tmp_path, monkeypatch, capsys):
    """没输入「开始」就不建计划、不传指令。"""
    from ibkr_engine.grid import auto_trade
    from ibkr_engine.grid.paper import Paper

    monkeypatch.setattr(Paper, "status", lambda _: {"connected": True, "running": True, "error": "", "code": CODE, "plans": {"a": {"state": "已结束", "last": 20000.0}}})
    monkeypatch.setattr(Paper, "ask", lambda *_, **__: pytest.fail("传了指令"))
    monkeypatch.setattr(Paper, "start", lambda *_: pytest.fail("启动了"))
    monkeypatch.setattr(auto_trade, "save", lambda *_, **__: pytest.fail("建了计划"))
    monkeypatch.setattr(selftest, "read_broker", lambda: {"pos": 0, "entries": 0, "stops": 0, "orders": 0})
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert selftest.main() == 1 and "没有开始" in capsys.readouterr().out


def test_refuses_an_old_program(monkeypatch, capsys):
    from ibkr_engine.grid.paper import Paper

    monkeypatch.setattr(Paper, "status", lambda _: {"connected": True, "running": True, "code": "old", "plans": {}})
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("问了"))
    assert selftest.main() == 2 and "旧版" in capsys.readouterr().out


@pytest.mark.parametrize("long", [selftest.LONG, selftest.TRIO_LONG])
def test_plan_passes_the_real_checks(tmp_path, long):
    from datetime import UTC, datetime

    from ibkr_engine.db import init_db
    from ibkr_engine.grid import auto_trade

    now = datetime(2026, 1, 6, 15, 0, tzinfo=UTC)
    p = selftest.make_plan(20000.13, now.timestamp())
    p["end"] = p["start"] + long
    assert auto_trade.save(init_db(tmp_path / "e.db"), tmp_path, now, p, "t", paper=True)


def test_one_silence_from_the_broker_is_not_a_failure():
    answers = [selftest.Failed("盈透没有回话"), selftest.Failed("盈透没有回话"), {"pos": 0}]

    def read():
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    assert selftest.ask_broker(read, lambda _: None) == {"pos": 0}
    answers[:] = [selftest.Failed("盈透没有回话")] * 3
    with pytest.raises(selftest.Failed):
        selftest.ask_broker(read, lambda _: None)
