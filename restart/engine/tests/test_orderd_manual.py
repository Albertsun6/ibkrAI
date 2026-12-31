"""一键全撤和 0 号改撤，对着真 TCP 的假网关跑。每条都看网关实际收到了什么。"""

import time

import pytest
from fakegw import CANCEL, PLACE, Gw
from ibapi.client_utils import createPlaceOrderRequestProto
from ibapi.message import OUT
from test_orderd_server import Rig, one

from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import manual_wire as M

WIPE, BIND = int(OUT.REQ_GLOBAL_CANCEL), int(OUT.REQ_OPEN_ORDERS)


@pytest.fixture
def gw():
    g = Gw()
    yield g
    g.close()


@pytest.fixture
def rig(tmp_path, gw, monkeypatch):
    monkeypatch.setattr(M, "STEP_SEC", 0.6)
    return Rig(tmp_path, gw).ready()


def hand(gw, oid, price=1.0, **over):
    return gw.by_hand(oid, createPlaceOrderRequestProto(oid, *one(price, **over)))


def zero(gw):
    return [x[1:] for x in gw.got if x[0] == 0]


def amend(perm, limit=2.0, **over):
    return {"con_id": 1, "perm_id": perm, "limit": limit, "stop": None, "qty": None, "expected": {"orig_limit_price": 1.0}, **over}


def cancel(*perms, con_id=1):
    return {"con_id": con_id, "perm_ids": list(perms)}


def free(rig, gw):
    return rig.until(lambda: 0 not in gw.conns)


def test_wipe_cancels_everyone(rig, gw):
    rig.place()
    hand(gw, 5)
    assert rig.put("w", "wipe", {}).done("w") == [L.ACKED]
    assert [x for x in gw.got if x[1] == WIPE] == [(71, WIPE, 0)] and "Submitted" not in gw.state.values()
    assert rig.until(lambda: rig.led.legs("c1")[0]["state"] == L.CANCELLED)


def test_zero_cancel_touches_only_the_named_ones(rig, gw):
    a, b, _keep = hand(gw, 5), hand(gw, 6), hand(gw, 7)
    assert rig.put("z", "zero_cancel", cancel(a, b)).done("z") == [L.CANCELLED] * 2
    assert zero(gw) == [(BIND, 0), (CANCEL, 5), (CANCEL, 6)] and gw.live(0) == [7]
    assert free(rig, gw) and not rig.led.command("z")["note"]


@pytest.mark.parametrize("body", [cancel(5, 99), cancel(5, con_id=2)])
def test_one_missing_means_none_cancelled(rig, gw, body):
    hand(gw, 5)
    assert rig.put("z", "zero_cancel", body).done("z") == []
    assert rig.led.surely_not_sent("z") and "找不到" in rig.led.command("z")["note"] and gw.live(0) == [5]


def test_cancel_stops_at_the_first_failure(rig, gw):
    a, b = hand(gw, 5), hand(gw, 6)
    real = gw.finish
    gw.finish = lambda key, st: gw.state.update({key: "Submitted"})  # 撤单没生效
    gw.error = lambda *a, e=gw.error: e(a[0], a[1], 10148, "cannot be cancelled") if a[2] == 202 else e(*a)
    assert rig.put("z", "zero_cancel", cancel(a, b)).done("z") == [L.REJECTED]
    assert "10148" in rig.led.command("z")["note"] and gw.live(0) == [5, 6]
    gw.finish = real


def test_linked_pair_second_already_gone(rig, gw):
    a, b = hand(gw, 5), hand(gw, 6)
    real = gw.finish

    def both(key, st):
        real(key, st)
        real((0, 6), st)

    gw.finish = both
    assert rig.put("z", "zero_cancel", cancel(a, b)).done("z") == [L.CANCELLED] * 2 and gw.live(0) == []


def test_filled_while_cancelling_is_not_a_cancel(rig, gw):
    a, b = hand(gw, 5), hand(gw, 6)
    real = gw.finish
    gw.finish = lambda key, st: real(key, "Filled")
    assert rig.put("z", "zero_cancel", cancel(a, b)).done("z") == [L.FILLED]
    assert "成交" in rig.led.command("z")["note"] and gw.live(0) == [6]


def test_zero_amend_changes_price_only(rig, gw):
    perm = hand(gw, 5, tif="GTC", outsideRth=True)
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == [L.ACKED]
    o = gw.book[0, 5].order
    assert (o.lmtPrice, o.tif, o.outsideRth, float(o.totalQuantity)) == (2.0, "GTC", True, 1) and gw.live(0) == [5]


def test_amend_refuses_when_it_changed_outside(rig, gw):
    perm = hand(gw, 5, price=1.3)
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == []
    assert rig.led.surely_not_sent("z") and "变动" in rig.led.command("z")["note"] and zero(gw) == [(BIND, 0)]


def test_amend_rejected(rig, gw):
    perm = hand(gw, 5)
    gw.reject[1] = (201, "Order rejected - reason: test")
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == [L.REJECTED]


def test_silence_is_unsure_not_unsent(rig, gw):
    perm = hand(gw, 5)
    gw.quiet = True
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == [L.UNSURE]
    assert not rig.led.surely_not_sent("z") and (PLACE, 5) in zero(gw)


def test_zero_taken_by_someone_else(rig, gw):
    perm = hand(gw, 5)
    gw.conns[0] = gw.conns[71]
    assert rig.put("z", "zero_cancel", cancel(perm)).done("z") == []
    assert "占着" in rig.led.command("z")["note"] and rig.led.surely_not_sent("z")
    del gw.conns[0]


def test_one_at_a_time_and_others_keep_going(rig, gw):
    a, b = hand(gw, 5), hand(gw, 6)
    gw.quiet = True
    rig.put("z1", "zero_cancel", cancel(a)).put("z2", "zero_cancel", cancel(b))
    assert rig.done("z2") == [] and "过几秒" in rig.led.command("z2")["note"]
    gw.quiet = False
    assert rig.place() == [L.ACKED]
    rig.done("z1")


def test_same_number_under_71_is_not_mixed_up(rig, gw):
    rig.place()
    perm = hand(gw, rig.oid())
    assert rig.put("z", "zero_cancel", cancel(perm)).done("z") == [L.CANCELLED]
    assert rig.led.legs("c1")[0]["state"] == L.ACKED and gw.live(71) == [rig.oid()]


def test_expired_before_sending(rig, gw, monkeypatch):
    perm = hand(gw, 5)
    real = M.ZeroJob._target
    monkeypatch.setattr(M.ZeroJob, "_target", lambda s, p: (time.sleep(0.5), real(s, p))[1])
    assert rig.put("z", "zero_cancel", cancel(perm), ttl=0.4).done("z") == [] and gw.live(0) == [5]


def test_zero_rules_never_send_what_was_not_recorded(gw):
    rules = M.ZeroRules("模拟盘", gw.port, "paper")
    for oid in (0, 5, -3):
        assert rules.place_error(oid, None, None) and rules.cancel_error(oid)


@pytest.mark.parametrize(("flag", "ok"), [(False, True), (True, False), (None, False)])
def test_zero_rules_refuse_a_trial_flag(gw, flag, ok):
    rules = M.ZeroRules("模拟盘", gw.port, "paper")
    rules.now = 5
    assert bool(rules.place_error(5, None, type("O", (), {"whatIf": flag}))) is not ok


def test_chinese_gateway_echo_is_cleaned_before_resending(rig, gw):
    """中文网关把没填的字段回成中文，原样发回会被 10363 拒。条件、止损、组别这些要留着。"""
    perm = hand(gw, 5, tif="GTC", ocaGroup="g", ocaType=1, orderRef="keep-me", account="DU0000000", orderType="STP LMT", auxPrice=1.1)
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == [L.ACKED], rig.led.command("z")["note"]
    o = gw.book[0, 5].order
    assert (o.lmtPrice, o.auxPrice, o.tif, o.ocaGroup, o.orderRef, o.account) == (2.0, 1.1, "GTC", "g", "keep-me", "DU0000000")
    assert not (o.deltaNeutralOrderType or o.adjustedOrderType or o.shareholder)


@pytest.mark.parametrize("over", [{"orderRef": "我的单"}, {"adjustedOrderType": "止损"}])
def test_other_chinese_text_is_never_dropped_silently(rig, gw, over):
    perm = hand(gw, 5, **over)
    assert rig.put("z", "zero_amend", amend(perm)).done("z") == []
    assert next(iter(over)) in rig.led.command("z")["note"] and zero(gw) == [(BIND, 0)] and rig.led.surely_not_sent("z")
