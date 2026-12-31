"""从确认到草稿收尾，整条走一遍：真的合天引擎、真的只读连接、真的下单程序，对着假网关。"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fakegw import CANCEL, PLACE, Gw
from ibapi.message import OUT
from test_submit_failclosed_and_reconcile import _make_pending, _panel_cred

from ibkr_engine import order_desk
from ibkr_engine.clock import SystemClock
from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import Quote
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.orderd import keeper as K
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd import server as S
from ibkr_engine.orderd.ids import OrderIds
from ibkr_engine.orderd.place import Place
from ibkr_engine.runtime import Engine
from ibkr_engine.trading import handover

NVDA, ME, EYE = 4815747, 72, 82
LEGS = [
    {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 5, "limit_price": 100, "stop_price": None, "notional_usd": 500},
    {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 5, "limit_price": 110, "stop_price": None, "notional_usd": 550},
    {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 5, "limit_price": 90, "stop_price": 95, "notional_usd": 450},
]


def until(check, sec=6.0):
    end = time.monotonic() + sec
    while time.monotonic() < end and not check():
        time.sleep(0.02)
    return check()


class Desk:
    """一套合天。boot 是下单程序，open 是合天，两个能分开停。"""

    def __init__(self, cfg, store, clock, gw):
        self.gw, self.store, self.clock = gw, store, clock
        self.cfg = replace(cfg, trading_enabled=True, ib_port=gw.port, ib_client_id=ME, ib_view_client_id=EYE)
        self.srv = self.eng = None

    def boot(self):
        place = Place.of(self.cfg.data_dir, self.gw.port, ME, "paper")
        self.srv = S.Server(L.Ledger(place.ledger), OrderIds(place.ids), S.ManualRules("模拟盘", self.gw.port, ME, "paper"), self.gw.port, place.status)
        self.thread = threading.Thread(target=self.srv.run, daemon=True)
        self.thread.start()
        return self

    def open(self, startup=False):
        self.eng = eng = Engine(self.cfg, self.store, SafeBroker(IbapiBroker(self.cfg)), None, WebhookNotifier("", ""), self.clock)
        eng._open_order_desk()
        assert eng.order_desk is not None
        eng.broker.connect()
        eng.broker.request_refresh()
        eng._quote_for_draft = lambda d: Quote("NVDA", NVDA, last=100.0, bid=99.9, ask=100.1, ts=self.clock.now_utc(), delayed=False)
        assert until(lambda: eng.order_client.status()["ready"]) and until(eng.order_desk.fresh)
        return self

    def shut(self):
        """合天没了，下单程序还在。"""
        self.eng.order_desk.close()
        self.eng.broker.disconnect()
        assert until(lambda: EYE not in self.gw.conns)  # Linux 上网关最多晚 1 秒才知道

    def off(self):
        self.srv.stop()
        self.thread.join(5)

    def draft(self, **extra):
        return _make_pending(self.store, self.clock, key=str(time.monotonic()), extra={"expires_at": (self.clock.now_utc() + timedelta(minutes=20)).isoformat(), **extra})

    def go(self, draft):
        return self.eng.confirm_and_submit(draft.id, _panel_cred(self.store, draft, self.clock))

    def at(self, draft):
        return self.store.get_draft(draft.id)

    def sent(self, kind=PLACE, cid=ME):
        return [x[2] for x in self.gw.got if x[0] == cid and x[1] == kind]


@pytest.fixture
def gw(monkeypatch):
    g = Gw(next_id=1000)
    monkeypatch.setattr(K.Keeper, "tick", lambda self: None)
    monkeypatch.setattr(order_desk, "PULL_GAP_SEC", 0.02)
    yield g
    g.close()


@pytest.fixture
def desk(cfg, store, clock, gw):
    d = Desk(cfg, store, clock, gw).boot().open()
    yield d
    d.shut()
    d.off()


def test_single_goes_out_once_under_the_trading_number(desk):
    d = desk.draft()
    out = desk.go(d)
    assert out["ok"] and out["ack_state"] == "accepted", out
    assert desk.sent() == [out["order_id"]] and not desk.sent(cid=EYE)
    got = desk.at(d)
    assert got.state == DraftState.SUBMITTED and got.ib_order_id == out["order_id"] and not handover.waiting_for_ids(got)
    assert until(lambda: [(o.client_id, o.ib_order_id) for o in desk.eng.broker.open_orders()] == [(ME, out["order_id"])])


def test_bracket_keeps_parent_link_and_transmits_last(desk):
    d = desk.draft(bracket=True, legs=LEGS)
    out = desk.go(d)
    assert out["ok"], out
    a, b, c = desk.sent()
    orders = [desk.gw.book[ME, x].order for x in (a, b, c)]
    assert [o.parentId for o in orders] == [0, a, a] and [o.transmit for o in orders] == [False, False, True]
    assert orders[1].ocaGroup == orders[2].ocaGroup != "" and {o.orderRef for o in orders} == {d.id}
    assert desk.gw.live(ME) == [a, b, c] and desk.at(d).ib_order_id == a


def test_pair_goes_out_as_two_linked(desk):
    d = desk.draft(oca_pair=True, legs=[LEGS[1], LEGS[2]])
    out = desk.go(d)
    assert out["ok"], out
    orders = [desk.gw.book[ME, x].order for x in desk.sent()]
    assert len(orders) == 2 and orders[0].ocaGroup == orders[1].ocaGroup != "" and [o.ocaType for o in orders] == [1, 1]


def test_fill_reaches_the_draft_without_a_pull(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    desk.eng.order_desk.fresh = lambda *a: True  # 只靠下单程序的消息
    desk.gw.finish((ME, oid), "Filled")
    assert until(lambda: desk.at(d).state == DraftState.FILLED)


@pytest.mark.parametrize("end", ["Filled", "Cancelled"])
def test_news_that_beats_the_submit_is_kept(desk, monkeypatch, end):
    """盈透回得太快：草稿还写着「正在提交」，单已经到头了。"""
    real = handover.fill_order_ids

    def slow(store, draft_id, ids):
        got = real(store, draft_id, ids)
        desk.gw.finish((ME, ids[0]), end)
        time.sleep(0.3)
        return got

    monkeypatch.setattr(handover, "fill_order_ids", slow)
    d = desk.draft()
    desk.go(d)
    assert until(lambda: desk.eng._observe() or desk.at(d).state == DraftState[end.upper()])


def test_outside_cancel_reaches_the_draft(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    desk.gw.finish((ME, oid), "Cancelled")
    assert until(lambda: desk.at(d).state == DraftState.CANCELLED)


def test_reject_says_why_and_frees_nothing_twice(desk):
    desk.gw.reject[1] = (201, "Order rejected - reason: test")
    d = desk.draft()
    out = desk.go(d)
    assert not out["ok"] and "test" in str(out), out
    assert until(lambda: desk.at(d).state == DraftState.CANCELLED) and len(desk.sent()) == 1


def test_cancel_and_amend_use_the_same_number(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    assert until(lambda: desk.eng.broker.open_orders())
    cred = _panel_cred(desk.store, desk.at(d), desk.clock, action="amend", limit_price=99.0, order_id=str(oid))
    out = desk.eng.confirm_amend(d.id, cred, 99.0)
    assert out["ok"], out
    assert desk.gw.book[ME, oid].order.lmtPrice == 99.0 and desk.sent() == [oid, oid]
    assert until(lambda: [o.limit_price for o in desk.eng.broker.open_orders()] == [99.0])
    out = desk.eng.confirm_cancel(d.id, _panel_cred(desk.store, desk.at(d), desk.clock, action="cancel"))
    assert out["ok"], out
    assert desk.sent(CANCEL) == [oid] and until(lambda: desk.at(d).state == DraftState.CANCELLED)


def test_wipe_goes_through(desk):
    desk.go(desk.draft())
    from ibkr_engine.engine_order_ticket import confirm_global_cancel, issue_global_cancel_token

    out = confirm_global_cancel(desk.eng, issue_global_cancel_token(desk.eng))
    assert out["ok"], out
    assert desk.sent(int(OUT.REQ_GLOBAL_CANCEL)) == [0] and desk.gw.live(ME) == []


def test_no_order_program_means_no_order(desk):
    desk.off()
    d = desk.draft()
    out = desk.go(d)
    assert not out["ok"] and desk.sent() == [], out
    assert desk.at(d).ib_order_id is None
    desk.boot()


def test_silence_waits_and_is_never_resent(desk):
    desk.gw.quiet = True
    d = desk.draft()
    desk.go(d)
    assert desk.at(d).state == DraftState.SUBMITTED and (desk.at(d).extra or {}).get("reconcile_required")
    desk.eng._observe()
    again = desk.go(d) if desk.at(d).state == DraftState.PENDING_CONFIRM else {"ok": False}
    assert not again["ok"] and len(desk.sent()) == 1


@pytest.mark.parametrize("extra", [{}, {"bracket": True, "legs": LEGS}])
def test_engine_dies_after_handing_over(desk, monkeypatch, extra):
    """单发出去了，合天还没记下单号就没了。重开后凭指令号补回来，不重发。"""

    class Dead(BaseException):
        pass

    def die(*a, **k):
        raise Dead

    d = desk.draft(**extra)
    with monkeypatch.context() as mp:
        mp.setattr(handover, "fill_order_ids", die)
        mp.setattr("ibkr_engine.trading.submit.handover.fill_order_ids", die, raising=False)
        with pytest.raises(Dead):
            desk.go(d)
    assert until(lambda: len(desk.sent()) == len(extra.get("legs") or [1]))
    sent = desk.sent()
    assert desk.at(d).ib_order_id is None and desk.at(d).state == DraftState.SUBMITTING
    desk.shut()
    desk.gw.finish((ME, sent[0]), "Filled")  # 合天不在的时候成交了
    desk.open()
    desk.eng.order_desk.settle(startup=True)
    assert desk.at(d).ib_order_id == sent[0] and desk.sent() == sent
    assert until(lambda: desk.eng._observe() or desk.at(d).state == DraftState.FILLED)


@pytest.mark.parametrize("sent", [True, False])
def test_source_draft_follows_after_a_crash(desk, monkeypatch, sent):
    """从别的草稿来的单，交出去后合天崩了：原来那张要作废，不能再点一次；没发成的要放开。"""

    class Dead(BaseException):
        pass

    def die(*a, **k):
        raise Dead

    src = desk.draft()
    d = desk.draft(source_draft_id=src.id)
    if not sent:
        desk.store.set_extra(src.id, {**(desk.at(src).extra or {}), "frozen_by_reconcile_draft": d.id})
        monkeypatch.setattr(desk.eng.order_client.ledger, "put", die)
    with monkeypatch.context() as mp:
        mp.setattr(handover, "fill_order_ids", die)
        with pytest.raises(Dead):
            desk.go(d)
    desk.shut()
    desk.open()
    desk.eng.order_desk.settle(startup=True)
    assert len(desk.sent()) == sent
    assert (desk.at(src).state == DraftState.VETOED) == sent and "frozen_by_reconcile_draft" not in desk.at(src).extra


def test_second_leg_of_a_pair_counts_its_fill_after_a_crash(desk, monkeypatch):
    """二选一：合天崩着的时候第二张成交了 3 股，然后两张都撤了。这 3 股要记上。"""

    class Dead(BaseException):
        pass

    def die(*a, **k):
        raise Dead

    d = desk.draft(oca_pair=True, legs=[LEGS[1], LEGS[2]])
    with monkeypatch.context() as mp:
        mp.setattr(handover, "fill_order_ids", die)
        with pytest.raises(Dead):
            desk.go(d)
    led, cmd = desk.eng.order_client.ledger, desk.at(d).extra["order_cmd"]["id"]
    assert until(lambda: [x["state"] for x in led.legs(cmd)] == ["acked", "acked"])
    led.db.execute("UPDATE legs SET state='cancelled', filled=CASE idx WHEN 1 THEN 3 ELSE 0 END WHERE cmd_id=?", (cmd,))
    handover._settle_one(desk.store, led, desk.at(d), True)
    assert desk.at(d).state == DraftState.CANCELLED and desk.at(d).filled_qty == 3


def test_engine_dies_before_writing(desk, monkeypatch):
    class Dead(BaseException):
        pass

    def die(*a, **k):
        raise Dead

    d = desk.draft()
    with monkeypatch.context() as mp:
        mp.setattr(desk.eng.order_client.ledger, "put", die)
        with pytest.raises(Dead):
            desk.go(d)
    desk.shut()
    desk.open()
    desk.eng.order_desk.settle(startup=True)
    assert desk.sent() == [] and desk.at(d).state != DraftState.SUBMITTING and desk.at(d).ib_order_id is None


def test_news_while_engine_is_off_is_not_lost(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    desk.shut()
    desk.gw.finish((ME, oid), "Cancelled")
    time.sleep(0.3)
    desk.open()
    assert until(lambda: desk.at(d).state == DraftState.CANCELLED)


def test_same_number_of_auto_trade_is_left_alone(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    desk.gw.book[75, oid], desk.gw.state[75, oid] = desk.gw.book[ME, oid], "Submitted"
    desk.gw.finish((75, oid), "Filled")
    desk.eng.order_desk.fresh()
    desk.eng._observe()
    assert desk.at(d).state == DraftState.SUBMITTED


# ---------- 平仓 ----------
def flat(desk, qty=10, meanwhile=None):
    """手里有仓、挂着一张自己的卖单和一张盈透里手动挂的单。撤完再算该平多少。"""
    from types import SimpleNamespace

    from ibapi.client_utils import createPlaceOrderRequestProto
    from test_orderd_server import one

    from ibkr_engine.trading.flatten_max import attach_flatten_preview_orders, orchestrate_flatten_pre_submit

    gw = desk.gw
    mine = desk.go(desk.draft())["order_id"]
    gw.book[ME, mine].order.action = "SELL"
    hand = gw.by_hand(5, createPlaceOrderRequestProto(5, *one(action="SELL", totalQuantity=3)))
    gw.book[0, 5].contract.conId, gw.book[0, 5].contract.symbol = NVDA, "NVDA"
    assert desk.eng.order_desk.fresh() and len(desk.eng.broker.open_orders()) == 2 and hand
    t = SimpleNamespace(symbol="NVDA", con_id=NVDA, side="SELL", qty=float(qty), limit_price=99.0, notional=0.0, commission=None, sec_type="STK",
                        expiry="", strike=0.0, right="", multiplier=1.0, quote_last=100.0, sheet={})  # fmt: skip
    assert attach_flatten_preview_orders(desk.eng, t) == ""
    if meanwhile:
        meanwhile(mine)
    return orchestrate_flatten_pre_submit(desk.eng, t, {"expected_cancel_keys": t.expected_cancel_keys}, actor="panel")


@pytest.fixture
def held(cfg, store, clock, gw):
    gw.positions[NVDA] = ("NVDA", 10)
    d = Desk(replace(cfg, gateway_timezone="Asia/Hong_Kong"), store, clock, gw).boot().open()
    yield d
    d.shut()
    d.off()


def test_flatten_clears_both_kinds_then_sells_all(held):
    done, early = flat(held)
    assert early is None and done.qty == 10 and held.gw.live(ME) == held.gw.live(0) == []


def test_flatten_counts_what_filled_while_cancelling(held):
    """撤手动单那会儿它成交了，这里停下，不按撤单前的数量平。"""
    real = held.gw.finish

    def finish(key, status):
        real(key, "Filled" if key[0] == 0 else status)

    held.gw.finish = finish
    done, early = flat(held)
    assert done is None and not early["ok"] and "成交" in early["message"]


def test_flatten_asks_for_positions_again(held):
    """平仓之前就成交了 4 股，成交已经看到，持仓还是旧的。"""
    held.gw.positions[NVDA] = ("NVDA", 6)
    assert sum(p.qty for p in held.eng.broker.positions()) == 10
    done, early = flat(held)
    assert early is None and done.qty == 6


def test_flatten_never_says_flat_while_shares_remain(held):
    """平仓之前卖了 6 股：持仓已经是 4，成交要去问才看得到。不能减两遍，说成已经平清。"""
    held.gw.positions[NVDA] = ("NVDA", 4)
    held.eng.broker.request_positions()
    assert until(lambda: sum(p.qty for p in held.eng.broker.positions()) == 4)
    done, early = flat(held, meanwhile=lambda oid: held.gw.execs.append((ME, oid, 6)))
    assert early is None and done.qty == 4


def test_flatten_stops_when_fills_and_position_disagree(held):
    real = held.gw.finish

    def finish(key, status):
        real(key, status)
        if key[0] == ME:
            held.gw.execs.append((*key, 10))

    held.gw.finish = finish
    done, early = flat(held)
    assert done is None and not early["ok"] and "对不上" in early["message"] and "请重新挂上" in early["message"]


def test_positions_are_not_asked_twice_at_once(held):
    b = held.eng.broker._inner
    b._positions_seen, b._positions_asked_at = set(), time.monotonic()  # 上一份还没报完
    assert not b.request_positions() and not held.eng.order_desk.fresh(1.0, positions=True)
    assert len(b.positions()) == 1


def test_flatten_stops_when_another_order_shows_up(held):
    """撤单那会儿自动交易又挂了一张。"""
    from ibapi.client_utils import createPlaceOrderRequestProto
    from test_orderd_server import one

    real = held.gw.finish

    def finish(key, status):
        real(key, status)
        if key[0] == 0:
            held.gw.book[75, 9] = createPlaceOrderRequestProto(9, *one(action="SELL", totalQuantity=3))
            held.gw.book[75, 9].contract.conId, held.gw.book[75, 9].contract.symbol = NVDA, "NVDA"
            held.gw.state[75, 9] = "Submitted"

    held.gw.finish = finish
    done, early = flat(held)
    assert done is None and not early["ok"] and "多了别的挂单" in early["message"] and held.gw.live(75) == [9]


def test_flatten_subtracts_fills_the_position_has_not_shown(held):
    held.eng.broker._inner._note_exec_watermark(datetime.now(timezone.utc))  # 今天已经有过成交，之后只问新的

    def leak(oid):  # 自己那张先成交了 5 股再被撤，持仓那边还没更新
        real = held.gw.finish

        def finish(key, status):
            real(key, status)
            if key == (ME, oid):
                held.gw.execs.append((ME, oid, 5))

        held.gw.finish = finish

    done, early = flat(held, meanwhile=leak)
    assert early is None and done.qty == 5


def test_flatten_touches_nothing_when_it_cannot_line_up_first(held, monkeypatch):
    done, early = flat(held, meanwhile=lambda _: monkeypatch.setattr(held.eng.order_desk, "fresh", lambda *a, **k: False))
    assert done is None and "挂单都还在" in early["message"] and len(held.gw.live(ME)) == len(held.gw.live(0)) == 1


def test_flatten_stops_when_fills_are_not_all_in(held, monkeypatch):
    real, n = held.eng.order_desk.fresh, []
    second_fails = lambda *a, **k: n.append(1) or (len(n) == 1 and real(*a, **k))  # noqa: E731
    done, early = flat(held, meanwhile=lambda _: monkeypatch.setattr(held.eng.order_desk, "fresh", second_fails))
    assert done is None and "没有发" in early["message"] and "请重新挂上" in early["message"]
    monkeypatch.setattr(order_desk, "QUIET_SEC", 0.0)
    assert any("NVDA 平仓停在一半" in a["message"] for a in held.eng.order_desk.alarms())


# ---------- 下单程序不对劲时，每个入口都不发 ----------
def _ways(desk, d, oid):
    from ibkr_engine.engine_order_ticket import confirm_global_cancel, issue_global_cancel_token
    from ibkr_engine.trading import submit

    eng, clock, store = desk.eng, desk.clock, desk.store
    new = desk.draft()
    bind = {"book": eng.broker, "draft_id": "x", "actor": "panel", "target_con_id": NVDA}
    return {
        "下单": lambda: desk.go(new),
        "改单": lambda: eng.confirm_amend(d.id, _panel_cred(store, desk.at(d), clock, action="amend", limit_price=99.0, order_id=str(oid)), 99.0),
        "撤单": lambda: eng.confirm_cancel(d.id, _panel_cred(store, desk.at(d), clock, action="cancel")),
        "全撤": lambda: confirm_global_cancel(eng, issue_global_cancel_token(eng)),
        "平仓撤单": lambda: submit.execute_panel_bind_cancel(store, eng.cfg, eng.order_client, engine_targets=[(oid, d.id)], manual_perm_ids=[5], **bind),
        "手动单改价": lambda: submit.execute_panel_bind_amend(store, eng.cfg, eng.order_client, perm_id=5, order_type="LMT", limit_price=2.0, stop_price=None, **bind),
    }


@pytest.mark.parametrize("way", ["下单", "改单", "撤单", "全撤", "平仓撤单", "手动单改价"])
@pytest.mark.parametrize("bad", ["缺", "旧", "不是这个账本"])
def test_every_way_refuses(desk, monkeypatch, way, bad):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    go = _ways(desk, d, oid)[way]
    path, before = desk.eng.order_client.status_path, len(desk.gw.got)
    good = json.loads(path.read_text())
    other = desk.cfg.data_dir / "other.json"
    if bad != "缺":
        other.write_text(json.dumps({**good, **({"at": time.time() - 60} if bad == "旧" else {"kind": "live"})}))
    monkeypatch.setattr(desk.eng.order_client, "status_path", other)
    out = go()
    assert not out["ok"], out
    assert [x for x in desk.gw.got[before:] if x[0] in (0, ME)] == [] and desk.gw.live(ME) == [oid]


@pytest.mark.parametrize("lump", [0, 0.1])
def test_cut_in_the_middle_of_a_group(desk, lump):
    """发到第二张断线：整组没放行，不重发，也不说成功。lump：三张都写进网线了才断，写的时候不报错。"""
    desk.gw.lump = lump
    desk.gw.cut_after = 2
    d = desk.draft(bracket=True, legs=LEGS)
    out = desk.go(d)
    assert not out["ok"], out
    assert out["status"] in ("partial_rejected", "reconcile_required") and desk.at(d).extra["reconcile_required"]
    assert desk.gw.live(ME) == [] and len(desk.sent()) == 2
    assert not desk.go(desk.at(d))["ok"] and len(desk.sent()) == 2
    assert desk.at(d).state != DraftState.PENDING_CONFIRM or not handover.waiting_for_ids(desk.at(d))


def test_amend_stop_is_not_sent_when_rounding_eats_the_gap(desk):
    d = desk.draft(bracket=True, legs=LEGS)
    assert desk.go(d)["ok"]
    stop = desk.sent()[-1]

    def amend(limit):
        cred = _panel_cred(desk.store, desk.at(d), desk.clock, action="amend", limit_price=limit, stop_price=96.0, order_id=str(stop))
        return desk.eng.confirm_amend(d.id, cred, limit, stop_price=96.0)

    out = amend(95.996)
    assert not out["ok"] and "没有缓冲" in out["message"] and len(desk.sent()) == 3
    assert amend(91.0)["ok"] and (desk.gw.book[ME, stop].order.lmtPrice, desk.gw.book[ME, stop].order.auxPrice) == (91.0, 96.0)


def test_amend_only_the_limit_up_to_the_trigger(desk):
    """只改限价、不传触发价，改到和触发价一样：是用户自己要的，照发。"""
    d = desk.draft(bracket=True, legs=LEGS)
    assert desk.go(d)["ok"]
    stop = desk.sent()[-1]
    trigger = desk.gw.book[ME, stop].order.auxPrice
    out = desk.eng.confirm_amend(d.id, _panel_cred(desk.store, desk.at(d), desk.clock, action="amend", limit_price=trigger, order_id=str(stop)), trigger)
    assert out["ok"], out
    assert (desk.gw.book[ME, stop].order.lmtPrice, desk.gw.book[ME, stop].order.auxPrice) == (trigger, trigger)


def test_amend_into_a_dead_line_is_not_a_yes(desk):
    d = desk.draft()
    oid = desk.go(d)["order_id"]
    desk.eng._observe()
    desk.gw.lump, desk.gw.cut_after = 0.1, 2
    out = desk.eng.confirm_amend(d.id, _panel_cred(desk.store, desk.at(d), desk.clock, action="amend", limit_price=99.0, order_id=str(oid)), 99.0)
    assert out["order_id"] == oid and "说不清" in out["message"], out


def test_each_fill_reaches_the_books(cfg, store, clock, gw):
    """合天自己收不到推送，全靠去问。问的时间写错时区，第二笔起就问不到了。"""
    d = Desk(replace(cfg, gateway_timezone="Asia/Hong_Kong"), store, clock, gw).boot().open()
    try:
        for n in (1, 2):
            draft = d.draft()
            oid = d.go(draft)["order_id"]
            gw.finish((ME, oid), "Filled")
            assert until(lambda n=n: len(d.eng.broker.executions()) == n), f"第 {n} 笔没拉到"
            d.eng.clock = SystemClock()  # 成交时间是真的现在，两分钟内才提醒
            d.eng._observe()
            d.eng.clock = clock
            assert len(store.list_observed_executions()) == n and len(store.list_fill_notices()) == n
            assert d.at(draft).state == DraftState.FILLED
    finally:
        d.shut()
        d.off()


# ---------- 说不清的单，本人来收尾 ----------
@pytest.fixture
def foggy(desk):
    """单其实到了盈透，只是没回话。"""
    desk.gw.quiet = True
    d = desk.draft()
    desk.go(d)
    for cmd in list(desk.srv.waiting):  # 不干等那 10 秒
        desk.srv.waiting[cmd] = 0.0
    assert until(lambda: desk.eng.order_desk.unsure())
    return d, desk.eng.order_desk.unsure()[0]


def test_unsure_is_shown_and_can_be_cancelled_by_number(desk, foggy):
    d, row = foggy
    assert (row["symbol"], row["side"], row["qty"], row["price"]) == ("NVDA", "BUY", 5, 100)
    assert any("说不清" in a["message"] and "NVDA" in a["message"] for a in desk.eng.order_desk.alarms())
    desk.gw.quiet = False
    out = desk.eng.order_desk.clear_unsure(row["cmd_id"], row["idx"], "cancel", "panel")
    assert out["ok"], out
    assert desk.sent(CANCEL) == [row["order_id"]] and until(lambda: not desk.eng.order_desk.unsure())
    assert until(lambda: desk.eng._observe() or desk.at(d).state == DraftState.CANCELLED)


def test_owner_says_it_is_dealt_with(desk, foggy):
    d, row = foggy
    assert desk.eng.order_desk.clear_unsure(row["cmd_id"], row["idx"], "done", "panel")["ok"]
    assert desk.eng.order_desk.unsure() == [] and desk.at(d).state == DraftState.CANCELLED and desk.sent(CANCEL) == []


def test_backup_keeps_the_order_book_and_never_overwrites(desk, tmp_path):
    from ibkr_engine.backup import create_backup, restore_backup

    desk.go(desk.draft())
    create_backup(desk.cfg.data_dir, backup_root=tmp_path / "bk", tag="t")
    snap = next((tmp_path / "bk").glob("*-t-*"))
    rel = f"orderd/{desk.eng.order_client.path.name}"
    assert rel.endswith("_paper.db")  # 不是默认端口，文件名带账户种类，备份也要认得
    book = L.Ledger(snap / rel)
    assert book.max_order_id(ME) == desk.sent()[0]
    book.close()
    fresh, busy = tmp_path / "a", tmp_path / "b"
    (busy / "orderd").mkdir(parents=True)
    (busy / rel).write_bytes(b"newer")
    for to in (fresh, busy):
        restore_backup(snap, to, force=True)
    assert (fresh / rel).stat().st_size > 1000 and (busy / rel).read_bytes() == b"newer"


def test_marked_dealt_with_but_it_was_alive(desk, foggy):
    """标成已处理，其实还挂着，后来成交了：不报错、挂单里看得到、成交以盈透为准。"""
    d, row = foggy
    assert desk.eng.order_desk.clear_unsure(row["cmd_id"], row["idx"], "done", "panel")["ok"]
    desk.gw.quiet = False
    assert desk.eng.order_desk.fresh()
    desk.eng._observe()
    assert [(o.client_id, o.ib_order_id) for o in desk.eng.broker.open_orders()] == [(ME, row["order_id"])]
    desk.gw.finish((ME, row["order_id"]), "Filled")
    assert desk.eng.order_desk.fresh()
    desk.eng._observe()
    assert not desk.eng.broker.open_orders()
    assert [r["state"] for r in desk.eng.order_client.ledger.legs(row["cmd_id"])] == [L.FILLED]


def test_unsure_routes(desk, foggy):
    from fastapi.testclient import TestClient

    from ibkr_engine.order_preview import panel_csrf_token
    from ibkr_engine.web.app import create_app

    _, row = foggy
    c, url = TestClient(create_app(desk.eng)), "/api/order-desk/unsure"
    ask = {"cmd_id": row["cmd_id"], "idx": row["idx"], "how": "done"}
    assert c.get(url).json()["rows"][0]["order_id"] == row["order_id"]
    assert c.post(url, json=ask).status_code == 403
    c.headers["X-CSRF-Token"] = panel_csrf_token(desk.eng)
    assert c.post(url, json=ask, headers={"Origin": "https://evil.test"}).status_code == 403
    for bad in ({"idx": None}, {"idx": "0"}, {"how": "x"}, {"how": []}):
        assert c.post(url, json={**ask, **bad}).status_code == 400
    assert desk.eng.order_desk.unsure()
    assert c.post(url, json=ask).json()["ok"] and c.get(url).json()["rows"] == []


def test_upgrade_waits_for_the_new_order_program(desk, monkeypatch):
    k = desk.eng.order_desk.keeper
    monkeypatch.setattr(k, "status", lambda: {"running": True, "code": "old"})
    assert not desk.eng.desk_healthy()
    monkeypatch.setattr(k, "status", lambda: {"running": True, "code": K.fingerprint()})
    assert desk.eng.desk_healthy()
    monkeypatch.setattr(k, "status", lambda: {"running": False, "code": K.fingerprint()})
    assert not desk.eng.desk_healthy()


def test_unanswered_stop_is_said_out_loud(store, clock):
    from types import SimpleNamespace

    from ibkr_engine.trading.order_ack import finalize_place_ack

    d = _make_pending(store, clock, key="quiet", extra={})
    broker = SimpleNamespace(wait_order_ack=lambda oid, timeout: {"accepted": oid == 1, "warnings": []})
    out = finalize_place_ack(broker, store, draft_id=d.id, order_id=1, actor="x", channel="panel", outcome_dict={"ok": True, "status": "submitted"}, child_ids=[2, 3], timeout_sec=0.01)
    assert out["ok"] and out["child_reject"] and out["message"].count("还没确认") == 2


def test_normal_bracket_raises_no_alarm(desk):
    """止盈止损都认了，就不能弹「还没确认」。"""
    out = desk.go(desk.draft(bracket=True, legs=LEGS))
    assert out["ok"] and not out.get("child_reject") and "还没确认" not in out["message"], out
