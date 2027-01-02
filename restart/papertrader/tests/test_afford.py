"""保证金已改为仅提醒不拦截（ADR-0045）：开始前不再阻塞等待 whatIf 试算，真不够由盈透拒单报错。"""

from types import SimpleNamespace as NS

from fakeib import T0, Rig, plan
from papertrader.store import Store

from ibkr_engine.orderd.ask import Answer


def test_start_does_not_wait_or_block_on_margin_gate(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan()])
    called = []
    rig.t.afford.ask = lambda r, accounts: (called.append(1), Answer("short", "保证金不够"))[1]
    rig.go()
    assert rig.r.state == "运行" and len(rig.live("entry")) == 6 and not called
    assert rig.t.view()["plans"]["p" * 32]["doing"] == ""


def test_ibkr_margin_reject_is_surfaced_in_chinese(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan()])
    rig.ib.reject["entry"] = (
        201,
        "Order rejected - reason:YOUR EQUITY WITH LOAN VALUE [50000.00 USD] MUST EXCEED THE INITIAL MARGIN [50600.00 USD]",
    )
    rig.go()
    rig.wait(10, 102.0)
    assert "保证金不够，差 600 美元" in rig.r.holds.get("trouble", "")


def test_a_trial_order_is_not_someones_order(tmp_path):
    """下单程序在问的时候，盈透可能也报给我们看：不是别人的挂单，也不是没记过账的单，只记住用掉的号。"""
    rig = Rig(Store(tmp_path), plans=[plan()])
    n = rig.t.next_id
    trial = lambda oid, client: rig.gw.openOrder(oid, NS(conId=77), NS(clientId=client, permId=0, totalQuantity=300, whatIf=True), NS(status="PreSubmitted"))  # noqa: E731
    trial(n + 7, 31)
    trial(n + 8, rig.t.venue.client_id)
    rig.gw.pump(0)
    assert not rig.t.others and rig.t.next_id == n + 9 and not rig.t.orders
    rig.go()
    assert len(rig.live("entry")) == 6


def test_gives_up_cleanly_after_late_without_quotes(tmp_path):
    rig = Rig(Store(tmp_path), plans=[plan()])
    rig.drop()
    rig.ib.now = float(T0 + 130)
    rig.t.tick()
    assert rig.r.state == "没跑" and "没等到行情" in rig.r.note
