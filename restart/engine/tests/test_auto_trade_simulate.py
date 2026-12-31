"""自动交易的事后模拟：什么时候取数、取哪段、失败怎么办、页面看到什么。假客户端，不连 Gateway；数据都是编的。"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade, simulate
from ibkr_engine.grid.bars_store import Bar
from ibkr_engine.grid.download import HistoryError
from ibkr_engine.runtime import Engine

START = datetime(2026, 11, 10, 13, 30, tzinfo=UTC)  # 美东 8:30
END = START + timedelta(hours=3)


def plan(**kw):
    return {
        "plan_id": "a1", "num": 1, "symbol": "SPCX", "contract": "", "start_ts": int(START.timestamp()), "end_ts": int(END.timestamp()),
        "strategy": "1", "shares": 300, **kw,
    }  # fmt: skip


class Client:
    """按请求的截止和时长返回合成 K 线，多给一点窗口外的，看会不会被裁掉。"""

    def __init__(self, error=None):
        self.asked, self.error, self.closed = [], error, False

    def connect(self):
        pass

    def disconnect(self):
        self.closed = True

    def history(self, contract, end, duration, size, *, rth):
        self.asked.append((contract, end, duration, size, rth))
        if self.error:
            raise self.error
        n, unit = duration.split()
        step = 60 if size == "1 min" else 5
        until = int(end.timestamp())
        return [Bar(t, 1, 2, 0.5, 1.5, 10, 1.2) for t in range(until - int(n) * (86400 if unit == "D" else 1) - step, until + step, step)]


def test_fetches_only_the_window_and_the_day_before_it():
    client, waits = Client(), []
    job = simulate.fetch_job(client, plan(), waits.append)
    ts = [b[0] for b in job["bars"]]
    assert ts == list(range(int(START.timestamp()), int(END.timestamp()), 5))
    assert job["minutes"][0][0] == int(datetime(2026, 11, 10, 4, tzinfo=ET).timestamp())
    assert job["minutes"][-1][0] == int(END.timestamp()) - 60
    # 三小时分两次取，每次之间都歇一下；盘前也要，所以不限常规时段
    assert [a[2:] for a in client.asked] == [("3 D", "1 min", False), ("7200 S", "5 secs", False), ("3600 S", "5 secs", False)]
    assert waits == [simulate.GAP] * 2


def test_contracts():
    stock, future = simulate._contract(plan(symbol="BRK.B")), simulate._contract(plan(symbol="MNQ", contract="202612"))
    assert (stock.symbol, stock.secType, stock.exchange) == ("BRK B", "STK", "SMART")
    assert (future.secType, future.exchange, future.lastTradeDateOrContractMonth) == ("FUT", "CME", "202612")


def test_day_open_before_the_first_print_goes_back_a_day():
    at = lambda d, h: int(datetime(2026, 11, d, h, tzinfo=ET).timestamp())  # noqa: E731
    assert simulate.day_open("SPCX", at(10, 2)) == at(9, 4)
    assert simulate.day_open("MNQ", at(10, 2)) == at(9, 18)
    assert simulate.day_open("MNQ", at(10, 19)) == at(10, 18)


@pytest.mark.parametrize("code, text, empty", [(200, "没有合约", True), (162, "query returned no data", True), (162, "pacing violation", False), (-1, "超时", False)])
def test_no_data_is_final_but_failures_retry(code, text, empty):
    client = Client(HistoryError(code, text))
    if empty:
        assert simulate.fetch_job(client, plan(), lambda s: None)["bars"] == []
    else:
        with pytest.raises(HistoryError):
            simulate.fetch_job(client, plan(), lambda s: None)


@pytest.fixture()
def sim(tmp_path, monkeypatch):
    monkeypatch.setattr(simulate, "GAP", 0)
    monkeypatch.setattr(simulate, "installed", lambda: True)
    monkeypatch.setattr(simulate, "compute", lambda folder, plan_id: {"low": 1.0, "high": 2.0, "strategies": {"1": {"net": 5.0}}})
    client = Client()
    monkeypatch.setattr(simulate, "HistoryClient", lambda *a: client)
    s = simulate.Simulator(tmp_path, "127.0.0.1", 1)
    s.client = client
    return s


@pytest.fixture()
def conn(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    item = dict(symbol="SPCX", start=int(START.timestamp()), end=int(END.timestamp()), low=150, high=154.5, strategy="1", shares=300, dev=0.5,
                stop_low=149, stop_high=155.5)  # fmt: skip
    auto_trade.save(conn, tmp_path, START - timedelta(hours=1), item)
    yield conn
    conn.close()


def test_runs_once_after_the_deadline(sim, conn, tmp_path):
    assert not sim.kick(conn, END + timedelta(seconds=60))  # 刚截止，最后几根还没齐
    assert sim.kick(conn, END + timedelta(minutes=4))
    sim._thread.join(5)
    assert sim.client.closed and sim.error == ""
    [p] = auto_trade.page_data(conn, tmp_path, END + timedelta(minutes=5))["plans"]
    assert p["result"]["strategies"]["1"]["net"] == 5.0
    assert not sim.kick(conn, END + timedelta(minutes=6))


def test_failure_is_shown_and_waits_before_retrying(sim, conn, tmp_path):
    sim.client.error = HistoryError(-1, "等待历史数据超时")
    late = END + timedelta(minutes=4)
    assert sim.kick(conn, late)
    sim._thread.join(5)
    assert "取不到行情" in sim.error and auto_trade.results(tmp_path) == {}
    assert not sim.kick(conn, late)
    sim._next, sim.client.error = 0.0, None
    assert sim.kick(conn, late)
    sim._thread.join(5)
    assert sim.error == "" and len(auto_trade.results(tmp_path)) == 1


def test_one_bad_plan_does_not_block_the_next(sim, monkeypatch, tmp_path):
    def compute(folder, plan_id):
        if plan_id == "a1":
            raise RuntimeError("算不出")
        return {"net": 1}

    monkeypatch.setattr(simulate, "compute", compute)
    sim.run([plan(), plan(plan_id="b2", num=2)])
    done = auto_trade.results(tmp_path)
    assert done == {"a1": {"skipped": True, "note": "没算出来：算不出"}, "b2": {"net": 1}} and sim.error == ""


def test_incomplete_bars_are_fetched_again_a_few_times(sim, monkeypatch, tmp_path):
    monkeypatch.setattr(simulate, "compute", lambda folder, plan_id: {"skipped": True, "note": "行情只有 40%"})
    for left in range(simulate.TRIES - 1, 0, -1):
        sim.run([plan()])
        assert "40%" in sim.error and auto_trade.results(tmp_path) == {}, left
    sim.run([plan()])
    assert sim.error == "" and auto_trade.results(tmp_path)["a1"]["skipped"]
    assert len([a for a in sim.client.asked if a[3] == "1 min"]) == simulate.TRIES  # 每次都重新取


def test_not_installed_never_connects(sim, conn, monkeypatch):
    monkeypatch.setattr(simulate, "installed", lambda: False)
    assert not sim.kick(conn, END + timedelta(hours=1))


def test_engine_skips_the_fake_broker():
    """演示和测试用的假 broker 不能触发去连真的 Gateway。"""
    calls = []
    fake = SimpleNamespace(broker=SimpleNamespace(), auto_trade_sim=SimpleNamespace(kick=lambda *a: calls.append(a)))
    Engine._run_auto_trade_sim(fake)
    assert calls == []


def test_compute_reports_the_last_error_line(tmp_path, monkeypatch):
    prog = tmp_path / "python"
    prog.write_text("#!/bin/sh\necho 'boom' >&2\nexit 1\n")
    prog.chmod(0o755)
    monkeypatch.setattr(simulate, "PYTHON", prog)
    with pytest.raises(RuntimeError, match="boom"):
        simulate.compute(tmp_path, "a1")
    prog.write_text("#!/bin/sh\necho '{\"net\": 1}' > \"$4\"\n")
    assert simulate.compute(tmp_path, "a1") == {"net": 1}
    assert not (tmp_path / "a1.out.json").exists()


@pytest.mark.skipif(not simulate.installed(), reason="没装模拟程序（restart/autotrade 的环境）")
def test_end_to_end_with_the_real_simulator(tmp_path):
    """真的调一次模拟程序：先跌穿最低价买齐，再涨过最高价卖完，每股平均赚 3.5；同价又反手卖空，到截止按 154.6 平，亏 180。"""
    path = [152 - 2.1 * i / 60 for i in range(60)] + [149.9 + 4.7 * i / 60 for i in range(60)] + [154.6] * 61  # 每分钟一个价
    rows = [[int(START.timestamp()) + 60 * i, a, max(a, b), min(a, b), b, 1000] for i, (a, b) in enumerate(zip(path, path[1:], strict=False))]
    job = {"plan": plan(day="2026-11-10", low=150.0, high=154.5, dev=1.0, stop_low=149.0, stop_high=155.5), "step": 60,
           "bars": rows, "minutes": [[*r, r[4]] for r in rows]}  # fmt: skip
    simulate._write(tmp_path / "a1.json", job)
    out = simulate.compute(Path(tmp_path), "a1")
    assert out["strategies"]["1"]["net"] == pytest.approx(300 * 3.5 - 180 - 9, abs=6)
    assert sum(t["qty"] for t in out["trades"] if t["side"] == 1) == 300 == sum(t["qty"] for t in out["trades"] if t["side"] == -1)
