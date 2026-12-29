"""自检脚本：对着假盈透走一遍；出岔子时要先平干净再报没通过。"""

import sys
from pathlib import Path

import pytest
from fakeib import Rig, plan
from papertrader.store import CODE, Store
from test_run import delayed

sys.path.insert(0, str(Path(__file__).parents[1]))
import selftest  # noqa: E402


def drive(tmp_path, prices, breaks=None, lag=0):
    p = plan(low=100.0, high=104.0, stop_low=60.0, stop_high=140.0)
    rig, said, sent, path = Rig(Store(tmp_path), plans=[p]), [], [], iter(prices)

    def broker():
        live = [x for x in rig.ib.book.values() if x.state in ("live", "held")]
        return {
            "pos": rig.ib.pos, "orders": len(live), "entries": sum(x.ref.endswith("entry") for x in live),
            "stops": sum(x.qty - x.filled for x in live if x.trigger),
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


def test_nothing_happens_without_typing_start(tmp_path, monkeypatch, capsys):
    """没输入「开始」就不建计划、不传指令。"""
    from ibkr_engine.grid import auto_trade
    from ibkr_engine.grid.paper import Paper

    monkeypatch.setattr(Paper, "status", lambda _: {"connected": True, "running": True, "error": "", "code": CODE, "plans": {"a": {"state": "已结束", "last": 20000.0}}})
    monkeypatch.setattr(Paper, "ask", lambda *_, **__: pytest.fail("传了指令"))
    monkeypatch.setattr(auto_trade, "save", lambda *_, **__: pytest.fail("建了计划"))
    monkeypatch.setattr(selftest, "read_broker", lambda: {"pos": 0, "entries": 0, "stops": 0, "orders": 0})
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert selftest.main() == 1 and "没有开始" in capsys.readouterr().out


@pytest.mark.parametrize("passed", [True, False])
def test_only_a_full_pass_is_recorded(tmp_path, monkeypatch, passed):
    """跑通才记下版本号，实盘启动时要看它。没跑通、程序是旧版都不记。"""
    from ibkr_engine.db import init_db
    from ibkr_engine.grid.paper import Paper

    from papertrader import live

    (tmp_path / "auto_trade").mkdir()
    init_db(tmp_path / "engine.db")
    state = {"connected": True, "code": CODE, "plans": {"a": {"state": "已结束", "last": 20000.0}}}
    monkeypatch.setattr(selftest, "DATA", tmp_path)
    monkeypatch.setattr(live, "TESTED", tmp_path / "auto_trade/selftest_ok.json")
    monkeypatch.setattr(Paper, "status", lambda _: state)
    monkeypatch.setattr(selftest, "read_broker", lambda: {"pos": 0, "entries": 0, "stops": 0, "orders": 0})
    monkeypatch.setattr("builtins.input", lambda text: "开始" if "开始" in text else "")
    monkeypatch.setattr("ibkr_engine.grid.auto_trade.save", lambda *_, **__: "a")

    def steps(*_):
        if not passed:
            raise selftest.Failed("x")
        state["plans"]["a"].update(realized=0.0, count=1)

    monkeypatch.setattr(selftest, "steps", steps)
    assert live.selftest_error(CODE)
    assert selftest.main() == (0 if passed else 1)
    assert (live.selftest_error(CODE) == "") is passed and live.selftest_error("别的版本")
    state["code"] = "old"
    assert selftest.main() == 2


def test_plan_passes_the_real_checks(tmp_path):
    from datetime import UTC, datetime

    from ibkr_engine.db import init_db
    from ibkr_engine.grid import auto_trade

    now = datetime(2026, 1, 6, 15, 0, tzinfo=UTC)
    p = selftest.make_plan(20000.13, now.timestamp())
    assert auto_trade.save(init_db(tmp_path / "e.db"), tmp_path, now, p, "t", paper=True)
