"""实盘怎么都发不出单。判据是假盈透那头有没有收到下单报文，不是程序自己怎么说。"""

import json
import fcntl
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fakeib import CANCEL, PLACE, T0, Conn, FakeIB, Rig, plan
from ibapi.client import EClient
from ibapi.message import OUT
from ibapi.order_cancel import OrderCancel

from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from papertrader import __main__ as app
from papertrader import guard
from papertrader.gateway import Gateway, contract_of, order_of
from papertrader.store import Store

SRC = Path(guard.__file__).parent
ENGINE = Path(__file__).resolve().parents[2] / "engine/src"


@pytest.fixture
def rig(tmp_path):
    r = Rig(Store(tmp_path))
    r.go()
    return r


def wrote(ib):
    return [m for m in ib.wire if m in (PLACE, CANCEL)]


def try_send(rig, o, **bad):
    """绕过记账和流程，直接拿着一张单去敲出口。"""
    x = order_of(o, "DU0000001", True)
    c = NS(**vars(contract_of(rig.r.plan)))
    c = contract_of(rig.r.plan)
    c.conId = 77
    for k, v in bad.items():
        setattr(c if k == "conId" else x, k, v)
    n = len(rig.ib.wire)
    with pytest.raises(guard.Refused) as e:
        rig.gw.client.placeOrder(o.oid, c, x)
    assert len(rig.ib.wire) == n
    return str(e.value)


# ---------- 连接 ----------
@pytest.mark.parametrize("host,port,cid", [("127.0.0.1", 4001, 75), ("127.0.0.1", 7496, 75), ("10.0.0.2", 4002, 75), ("127.0.0.1", 4002, 71)])
def test_refuses_to_connect(host, port, cid, monkeypatch):
    monkeypatch.setattr(EClient, "connect", lambda *a: pytest.fail("真去连了"))
    with pytest.raises(guard.Refused):
        guard.GuardedClient(None, None).connect(host, port, cid)


@pytest.mark.parametrize("accounts", ["U0000001", "DU0000001,U0000001", "DU0000001,DU0000002", "", "F0000001", "X1"])
def test_wrong_account_sends_nothing(tmp_path, accounts):
    rig = Rig(Store(tmp_path), FakeIB(accounts=accounts))
    for _ in range(3):
        rig.gw.hello -= 10
        rig.gw.pump(0.1)
    rig.go()
    rig.wait(30, 100.0)
    assert not wrote(rig.ib) and not rig.t.connected
    assert rig.gw.fatal or not rig.gw.up


def test_live_port_behind_a_paper_number(tmp_path):
    """自己记的是 4002，网线那头其实是 4001。"""
    rig = Rig(Store(tmp_path), FakeIB(port=4001))
    rig.go()
    assert not wrote(rig.ib) and "端口" in rig.gw.fatal


def test_account_changes_after_start(rig):
    rig.ib.wire.clear()
    o = some(rig)
    rig.gw.managedAccounts("U0000001")
    assert "不是模拟账户" in try_send(rig, o)  # 第一层就拦下，不靠后面那层
    rig.wait(30, 100.0)
    rig.t.command("p" * 32, "flat")
    rig.wait(30, 100.0)
    assert not wrote(rig.ib)


def test_port_swapped_after_start(rig):
    rig.ib.wire.clear()
    rig.gw.client.conn = Conn(rig.ib, 4001)
    rig.wait(30, 100.0)
    assert not wrote(rig.ib)


# ---------- 每一单 ----------
def some(rig, kind="entry", **over):
    o = next(o for o in rig.t.orders.values() if o.kind == kind)
    for k, v in over.items():
        setattr(o, k, v)
    return o


@pytest.mark.parametrize("bad", [{"account": "U0000001"}, {"account": ""}, {"action": "SELL"}, {"totalQuantity": 101}, {"orderType": "MKT"}, {"orderRef": "x"}, {"conId": 78}])
def test_order_must_match_the_book(rig, bad):
    assert "不一样" in try_send(rig, some(rig), **bad)


def test_unknown_order(rig):
    o = some(rig)
    o.oid = 999
    assert "没记过账" in try_send(rig, o)


def test_too_big_for_one_order(rig):
    rig.r.plan["shares"] = 10**6
    rig.t.account["NetLiquidation"] = 10**12
    assert "上限" in try_send(rig, some(rig, qty=2001))


def test_more_than_the_plan(rig):
    assert "超过这条计划" in try_send(rig, some(rig, qty=101))


def test_more_than_twice_net_value(rig):
    rig.t.account["NetLiquidation"] = 15000
    assert "2 倍" in try_send(rig, some(rig))


def test_net_value_unknown(rig):
    rig.t.account.clear()
    assert "净值" in try_send(rig, some(rig))


def test_paused_or_late(rig):
    rig.r.holds["user"] = "x"
    assert "不开新仓" in try_send(rig, some(rig))
    rig.r.holds.clear()
    rig.ib.now = T0 + 7200
    assert "截止" in try_send(rig, some(rig))


def test_rate_limit_spares_stops(rig):
    import time

    rig.gw.client._sent.extend([time.monotonic()] * 60)
    assert "一分钟" in try_send(rig, some(rig))
    rig.ib.trade(100.4)
    rig.gw.pump(0)
    rig.gw.client._sent.extend([time.monotonic()] * 60)
    n = len(rig.ib.sent)
    rig.t.command("p" * 32, "flat")
    rig.wait(20, 100.4)
    assert len(rig.ib.sent) > n and rig.ib.pos == 0


def test_entries_wait_when_busy_but_exits_never_do(tmp_path):
    """这一秒发得多了，新的进场单等下一拍，一张不少；止损、平仓、撤单照发。"""
    rig = Rig(Store(tmp_path), plans=[plan(strategy="2", shares=600)])
    rig.crowd = guard.CROWD
    rig.go()
    assert rig.r.running and not rig.ib.sent
    rig.crowd = guard.CROWD - 8  # 一次只够两组
    rig.t.tick()
    rig.t.flush()
    assert len(rig.ib.sent) == 8
    rig.wait(30, 102.0)
    assert len(rig.live("entry")) == 10
    rig.wait(10, 100.4)
    rig.crowd = guard.CROWD
    n = rig.ib.pos
    assert n and rig.covered() == n
    assert rig.t.command("p" * 32, "flat") == ""
    rig.wait(20, 100.4)
    assert rig.ib.pos == 0 and not rig.ib.active()


def test_messages_are_counted_for_one_second(rig, monkeypatch):
    clock, client = [1000.0], rig.gw.client
    monkeypatch.setattr(guard.time, "monotonic", lambda: clock[0])
    client._wrote.clear()
    for _ in range(7):
        client.reqIds(-1)
    count = lambda: guard.GuardedClient.recent(client)  # noqa: E731
    assert count() == 7
    clock[0] += 0.9
    client.reqIds(-1)
    assert count() == 8
    clock[0] += 0.2
    assert count() == 1


def test_closing_order_cannot_open(rig):
    for kind in ("take", "solo", "stop", "close"):
        assert "反手" in try_send(rig, _as(rig, kind))
    rig.r.pos["b0"] = 50
    assert "反手" in try_send(rig, _as(rig, "solo", side=-1, qty=51))
    assert "反手" in try_send(rig, _as(rig, "solo", side=1, qty=10))


def _as(rig, kind, **over):
    o = rig.t.new(rig.r, kind, "b0", over.get("side", 1), over.get("qty", 10), 100.0)
    return o


def test_market_order_only_at_the_deadline(rig):
    """市价单只有一种：带着截止时间、到点才生效的那张。"""
    o = _as(rig, "clock", side=-1)
    rig.r.pos["b0"] = 50
    assert "不一样" in try_send(rig, o, orderType="MKT")  # 没写到点时间的，账上就不是市价单
    o.after = T0 + 60
    assert "到截止时间" in try_send(rig, o)
    o.after = T0 + 7200
    assert "到截止时间" in try_send(rig, o, goodAfterTime="")
    o.kind = "close"
    assert "到截止时间" in try_send(rig, o)


@pytest.mark.parametrize("kind", ["guard", "take", "clock"])
def test_attached_orders_must_fit_their_entry(rig, kind):
    g = some(rig, kind)
    assert "对不上" in try_send(rig, g, parentId=0)
    g.qty = 101
    assert "对不上" in try_send(rig, g)


# ---------- 别的路 ----------
def test_no_way_around(rig):
    c, n = rig.gw.client, len(rig.ib.wire)
    for what in ("REQ_GLOBAL_CANCEL", "EXERCISE_OPTIONS", "REPLACE_FA", "REQ_AUTO_OPEN_ORDERS", "PLACE_ORDER", "CANCEL_ORDER"):
        for mid in (int(getattr(OUT, what)), int(getattr(OUT, what)) + 200):
            with pytest.raises(guard.Refused):
                c.sendMsg(mid, "x")
            with pytest.raises(guard.Refused):
                c.sendMsgProtoBuf(mid, b"x")
    with pytest.raises(OrderSubmitForbidden):
        EClient.placeOrder(c, 1, None, None)
    with pytest.raises(OrderSubmitForbidden):
        EClient.cancelOrder(c, 1, OrderCancel())
    with pytest.raises(OrderSubmitForbidden):
        c.reqGlobalCancel(OrderCancel())
    with pytest.raises(guard.Refused):
        c.cancelOrder(999, OrderCancel())  # 不是自己的单
    assert len(rig.ib.wire) == n


def test_last_gate_checks_again(rig):
    """placeOrder 查完、真正写网络之前账户变了，也发不出去。"""
    c, n = rig.gw.client, len(rig.ib.wire)
    c._pass = PLACE
    c.accounts = ["U0000001"]
    with pytest.raises(guard.Refused):
        c.sendMsgProtoBuf(PLACE + 200, b"x")
    c.accounts = ["DU0000001"]
    c.conn = Conn(rig.ib, 4001)
    with pytest.raises(guard.Refused):
        c.sendMsgProtoBuf(PLACE + 200, b"x")
    assert len(rig.ib.wire) == n


def test_client_number_taken(tmp_path):
    rig = Rig(Store(tmp_path))
    rig.gw.error(-1, 0, 326, "client id in use", "")
    rig.gw.pump(0)
    assert "占用" in rig.gw.fatal and not rig.gw.alive()


# ---------- 启动 ----------
@pytest.mark.parametrize("port", ["4001", "7496", "0"])
def test_will_not_start_on_live_port(tmp_path, port, monkeypatch):
    monkeypatch.setattr(Gateway, "connect", lambda *a: pytest.fail("真去连了"))
    assert app.main(["--data-dir", str(tmp_path), "--port", port]) == 2


def test_second_copy_will_not_start(tmp_path, monkeypatch):
    monkeypatch.setattr(Gateway, "connect", lambda *a: pytest.fail("真去连了"))
    s = Store(tmp_path)
    with open(s.folder / "paper.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert app.main(["--data-dir", str(tmp_path), "--port", "4002"]) == 3


def test_unreadable_book_will_not_start(tmp_path, monkeypatch):
    monkeypatch.setattr(Gateway, "connect", lambda *a: pytest.fail("真去连了"))
    Store(tmp_path).conn.execute("INSERT INTO book VALUES (1, 0, x'00')")
    path = tmp_path / "auto_trade/paper_status.json"
    path.write_text(json.dumps({"plans": {"x": {"state": "运行"}}}))
    assert app.main(["--data-dir", str(tmp_path), "--port", "4002"]) == 4
    assert json.loads(path.read_text())["plans"] == {"x": {"state": "运行"}}  # 合天靠它知道还有没做完的


# ---------- 源码 ----------
def test_one_exit_in_the_source():
    for path in SRC.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        hits = set(re.findall(r"\b(placeOrder|cancelOrder|reqGlobalCancel|placeOrderProtoBuf|cancelOrderProtoBuf)\s*\(", text))
        allowed = {"placeOrder", "cancelOrder"} if path.name in ("guard.py", "gateway.py") else set()
        assert hits <= allowed, path.name
        assert ("_original" in text) == (path.name == "guard.py"), path.name
        assert "socket.socket" not in text and "conn.sendMsg" not in text and ".sendall(" not in text, path.name
        assert "GuardedClient(" not in text or path.name in ("guard.py", "gateway.py"), path.name


def test_engine_never_loads_it():
    for path in ENGINE.rglob("*.py"):
        assert not re.search(r"^\s*(from|import) papertrader", path.read_text(encoding="utf-8"), re.M), path.name


def test_account_never_logged(rig, caplog, tmp_path):
    caplog.set_level("DEBUG", logger="papertrader")
    rig.wait(20, 100.4)
    rig.t.store.publish(rig.t.view())
    assert "DU0000001" not in caplog.text
    assert "DU0000001" not in (rig.t.store.folder / "paper_status.json").read_text()
    assert plan()["plan_id"] in (rig.t.store.folder / "paper_status.json").read_text()
