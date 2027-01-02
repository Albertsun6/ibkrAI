"""正股 24/7 时段自动交易（周末 Bruce ATS / 工作日 20:00–21:00）：
- 只发 LMT + DAY + includeEarly（低版本网关自动降级 includeOvernight）；
- 不发 GTC / GTD / STP LMT / MKT；
- 仅靠 tickPrice 即可拼柱驱动策略；
- 触及止损价立即主动限价平仓（closing._cover 不补发 solo STP LMT）。
"""

from __future__ import annotations

import pickle
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from fakeib import Rig, plan
from papertrader.gateway import order_of
from papertrader.runner import Order, Runner
from papertrader.store import CODE, Store

ET = ZoneInfo("America/New_York")
SAT_START = int(datetime(2027, 1, 2, 2, 10, tzinfo=ET).timestamp())  # 元旦假日周末周六 02:10 ET
NIGHT_START = int(datetime(2026, 1, 6, 20, 10, tzinfo=ET).timestamp())  # 周二 20:10 ET


def ats_rig(tmp_path, start=SAT_START, duration=7200, **over):
    p = plan(day=datetime.fromtimestamp(start, ET).date().isoformat(), start_ts=start, end_ts=start + duration, **over)
    rig = Rig(Store(tmp_path), plans=[p], start=start)
    rig.t.feeds["ABCD"].kind = 0  # 验证纯 tickPrice(1/2/4) 可把 kind 升到 1
    rig.gw.watching["ABCD"] = [101]
    rig.gw.asking[101] = ("quote", "ABCD")
    return rig


def test_weekend_starts_with_ticks_only_and_sends_day_include_early(tmp_path):
    rig = ats_rig(tmp_path)
    assert rig.r.ats is True
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    assert rig.r.state == "运行"
    entries = rig.live("entry")
    assert len(entries) == 6
    assert all(x.type == "LMT" and x.tif == "DAY" and x.inc_early and not x.inc_overnight and x.rth for x in entries)
    assert all(not x.gtd and not x.gat and not x.parent and not x.oca for x in entries)
    assert not rig.live("guard") and not rig.live("clock") and not rig.live("take")
    assert not any(x.type in ("STP LMT", "MKT") or x.tif in ("GTC", "GTD") for x in rig.ib.book.values())


def test_weekend_take_profit_and_immediate_software_stop(tmp_path):
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    assert rig.r.state == "运行"
    # 买入一档成交后挂出独立 DAY + includeEarly 止盈单，不挂 STP LMT
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    rig.quote(bid=100.95, ask=101.05, last=101.0)
    assert rig.ib.pos == 100
    takes = rig.live("take")
    assert len(takes) == 1 and takes[0].tif == "DAY" and takes[0].inc_early and not takes[0].parent
    assert not rig.live("guard") and not rig.live("solo")
    # 触及止盈成交（同价卖出进场 s0 也会按规则成交，验证 b0 止盈已完成且已挂单全为 DAY+includeEarly）
    rig.quote(bid=103.60, ask=103.65, last=103.62)
    assert any(f.kind == "take" and f.side < 0 for f in rig.r.fills)
    assert not [x for x in rig.live("take") if rig.t.orders[x.oid].book == "b0"]
    assert not any(x.type == "STP LMT" for x in rig.ib.book.values())


def test_weekend_immediate_software_stop(tmp_path):
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    rig.quote(bid=100.95, ask=101.05, last=101.0)
    assert rig.ib.pos == 100
    # 跌破止损价 98.0，本机立即触发主动平仓（不等 5 秒，不补 STP LMT）
    rig.quote(bid=97.90, ask=98.00, last=97.95)
    assert rig.r.job is not None or rig.ib.pos == 0
    assert not any(x.type == "STP LMT" for x in rig.ib.book.values())
    for _ in range(4):
        rig.quote(bid=97.90, ask=98.00, last=97.95)
    assert rig.ib.pos == 0 and not rig.live("close")


def test_weekend_end_ts_and_manual_limit_close_without_stop(tmp_path):
    rig = ats_rig(tmp_path, duration=600)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100
    # 手动限价平仓：不附带 STP LMT、不绑 OCA
    assert rig.t.command(rig.r.plan["plan_id"], "flat", price=102.5) == ""
    rig.quote(bid=100.95, ask=101.05, last=101.0)
    closes = rig.live("close")
    assert len(closes) == 1 and closes[0].tif == "DAY" and closes[0].inc_early and not closes[0].oca
    assert not any(x.type == "STP LMT" for x in rig.ib.book.values())
    # 限价平仓中触及止损价立即切市价限价平
    rig.quote(bid=97.90, ask=98.00, last=97.95)
    for _ in range(4):
        rig.quote(bid=97.90, ask=98.00, last=97.95)
    assert rig.ib.pos == 0 and rig.r.state == "已结束"


def test_weekday_early_session_runs_across_2100(tmp_path):
    rig = ats_rig(tmp_path, start=NIGHT_START, duration=7200)
    assert rig.r.ats is True
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    assert rig.r.state == "运行" and len(rig.live("entry")) == 6
    # 推进跨过 21:00 ET 进入常规夜盘，订单仍为 DAY + includeEarly，且不误报停盘
    rig.ts = int(datetime(2026, 1, 6, 21, 5, tzinfo=ET).timestamp())
    rig.ib.now = float(rig.ts)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100 and not rig.t.view()["plans"][rig.r.plan["plan_id"]]["halt"]


def test_order_of_downgrades_on_older_server_version():
    o = Order(1, "p" * 32, "entry", "b0", 1, 100, 100.0, "ref", 77, early=True)
    v228 = order_of(o, "DU0000001", True, server_version=228)
    assert v228.tif == "DAY" and v228.includeEarly is True and not getattr(v228, "includeOvernight", False)
    v222 = order_of(o, "DU0000001", True, server_version=222)
    assert v222.tif == "DAY" and v222.includeOvernight is True and not getattr(v222, "includeEarly", False)


def test_legacy_pickle_without_early_field_loads_cleanly(tmp_path):
    store = Store(tmp_path)
    p = plan()
    r = Runner(p, 77, "STK", 0.01)
    o = Order(1, p["plan_id"], "entry", "b0", 1, 100, 100.0, "ref", 77)
    del o.__dict__["early"]
    store.conn.execute(
        "INSERT INTO book VALUES (1, ?, ?)",
        (1.0, pickle.dumps((CODE, {p["plan_id"]: r}, {1: o}, {}, 2))),
    )
    loaded = Rig(store, plans=[])
    assert loaded.t.orders[1].early is False
    assert loaded.r.ats is False


def test_f1_intrabar_dip_and_rebound_triggers_stop(tmp_path):
    """F1: 同一根 5 秒线内先跌破 98.0 再反弹回 99.0，或单笔成交瞬间穿价，都必须锁存触发止损平仓。"""
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100
    rig.t.on_bar("ABCD", rig.ts, 99.0, 99.2, 97.9, 99.0, 100.0, 98.5)
    rig.t.flush()
    assert rig.r.job is not None and rig.r.job.what == "b"

    rig2 = ats_rig(tmp_path / "tick")
    for _ in range(15):
        rig2.quote(bid=101.95, ask=102.05, last=102.0)
    rig2.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig2.ib.pos == 100
    rig2.gw._tick(101, "trade", 97.9, 1)
    rig2.gw.pump(0)
    assert rig2.r.job is not None and rig2.r.job.what == "b"


def test_f2_multiple_buy_levels_hit_same_stop_only_close_buy_side(tmp_path):
    """F2: 同方向 b0、b1 两档同时破止损只平 b 边，不误升级为 all。"""
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.15, ask=100.20, last=100.18)  # 触发 b0、b1
    assert rig.ib.pos == 200 and len(rig.r.pos) >= 2
    rig.gw._tick(101, "trade", 97.9, 1)
    rig.gw.pump(0)
    assert rig.r.job is not None and rig.r.job.what == "b"
    assert any(x.side < 0 for x in rig.live("entry"))


def test_f3_delayed_data_refused_and_downgrade_warns(tmp_path):
    """F3: ATS 拒绝延迟行情启动；运行中转延迟立即告警停开新仓，不用旧价乱平。"""
    rig = ats_rig(tmp_path)
    rig.t.feeds["ABCD"].kind = 3
    rig.t.feeds["ABCD"].price = 102.0
    rig.t.feeds["ABCD"].tick_at = rig.ib.now
    rig.t.feeds["ABCD"].bar_at = rig.ib.now
    rig.ts = SAT_START
    rig.ib.now = float(rig.ts)
    rig.t._start(rig.r, [], 102.0)
    assert rig.r.state == "没跑" and "实时行情" in rig.r.note

    rig2 = ats_rig(tmp_path / "live2del")
    for _ in range(15):
        rig2.quote(bid=101.95, ask=102.05, last=102.0)
    rig2.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig2.ib.pos == 100
    rig2.t.feeds["ABCD"].kind = 3
    rig2.t.tick()
    assert "无服务器端止损保护" in rig2.r.holds.get("trouble", "")
    assert rig2.r.job is None


def test_f4_and_f5_past_2100_and_hist_error_keep_tick_stop_alive(tmp_path):
    """F4/F5: 跨过 21:00 ET 且历史分钟线报错 162 后，正常实时 tick 仍驱动止损。"""
    rig = ats_rig(tmp_path, start=NIGHT_START, duration=7200)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100
    rig.gw.asking[202] = ("minutes", "ABCD")
    rig.gw._error(202, 162, "Historical Market Data Service error")
    assert rig.t.feeds["ABCD"].error and not rig.t.feeds["ABCD"].quote_error
    rig.ts = int(datetime(2026, 1, 6, 21, 5, tzinfo=ET).timestamp())
    rig.ib.now = float(rig.ts)
    rig.quote(bid=97.90, ask=98.00, last=97.95)
    assert rig.r.job is not None or rig.ib.pos == 0


def test_f6_ending_take_reserves_room_no_duplicate_take(tmp_path):
    """F6: 旧止盈单处于 ending 未确认时，不发第二张无 OCA 的重复止盈单。"""
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100
    take = next(o for o in rig.r.open(rig.t) if o.kind == "take")
    take.ending = True
    rig.r.sync(rig.t)
    rig.t.flush()
    assert sum(1 for o in rig.r.open(rig.t) if o.kind == "take") == 1


def test_r2_p0_new_1_delayed_ticks_never_leak_into_resumed_live_bar(tmp_path):
    """R2-P0-NEW-1: 降级延迟期间的成交与旧价不得混入恢复实时后的首根合成柱误触发止损。"""
    rig = ats_rig(tmp_path)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100

    # 路径 1：_delayed_bars 遇到 ATS 延迟行情立即清 f.trades
    rig.gw._kind(101, 3)
    rig.gw._tick(101, "trade", 97.9, 3)
    rig.ts += 5
    rig.ib.now = float(rig.ts)
    rig.t._delayed_bars()
    assert rig.t.feeds["ABCD"].trades == [] and rig.r.job is None

    # 路径 2：未走 _delayed_bars 直接切回实时，_kind 也必须清空 f.trades 和旧延迟 f.price
    rig.gw._tick(101, "trade", 97.5, 3)
    rig.gw._kind(101, 1)
    f = rig.t.feeds["ABCD"]
    assert f.trades == [] and f.price == 0.0
    rig.ts += 5
    rig.ib.now = float(rig.ts)
    rig.gw._tick(101, "bid", 100.95, 1)
    rig.gw._tick(101, "ask", 101.05, 1)
    rig.t._delayed_bars()
    rig.t.flush()
    assert rig.r.job is None and rig.ib.pos == 100


def test_r2_p0_new_2_midbar_stop_edit_does_not_retro_trigger_on_prior_dip(tmp_path):
    """R2-P0-NEW-2: 同一根 5 秒线内先回踩后改高止损，收线不得用改单前的旧低点追溯触发止损。"""
    import json
    from papertrader.runner import EDITABLE

    rig = ats_rig(tmp_path, stop_low=97.0)
    for _ in range(15):
        rig.quote(bid=101.95, ask=102.05, last=102.0)
    rig.quote(bid=100.35, ask=100.40, last=100.38)
    assert rig.ib.pos == 100

    bar_ts = rig.ts
    rig.gw._tick(101, "trade", 97.9, 1)
    rig.gw._tick(101, "trade", 99.0, 1)
    rig.t.feeds["ABCD"].last = 99.0
    rig.ts = bar_ts + 2
    rig.ib.now = float(rig.ts)
    token = json.dumps({**{k: rig.r.plan[k] for k in EDITABLE}, "stop_low": 98.0})
    assert rig.t.command(rig.r.plan["plan_id"], "edit", token=token) == ""

    # 当前柱（bar_ts < edited_at）收线时携带改单前低点 97.9，不得误触发
    rig.t.on_bar("ABCD", bar_ts, 99.0, 99.2, 97.9, 99.0, 100.0, 98.5)
    rig.t.flush()
    assert rig.r.job is None

    # 下一根柱（bar_ts+5 >= edited_at）真实跌破 98.0，必须触发止损平仓
    rig.t.on_bar("ABCD", bar_ts + 5, 99.0, 99.1, 97.9, 98.5, 100.0, 98.4)
    rig.t.flush()
    assert rig.r.job is not None and rig.r.job.what == "b"
