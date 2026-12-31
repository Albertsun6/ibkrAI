"""手算例子：全用人造行情，答案按规则手算。数据都是编的。"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from autotrade.referee import settle
from autotrade.rules import Rules, box_grid
from autotrade.runner import Market
from autotrade.signals import per_minute
from autotrade.simulate import run_job, simulate
from autotrade.spec import MNQ, SPCX, Plan, Session, lots, spec_for
from autotrade.strategy import TwoEnds

T0 = 1_780_000_200 // 7200 * 7200


def session(points, step=60, minutes=120, vol=10**6):
    """points: [(分钟, 价格)]，中间按直线走；一根线内单向。"""
    n = minutes * 60 // step
    x = np.interp(np.arange(n + 1) * step / 60, *zip(*points)).round(2)
    b = np.array([[T0 + i * step, x[i], max(x[i], x[i + 1]), min(x[i], x[i + 1]), x[i + 1], vol] for i in range(n)])
    m = np.column_stack([b, b[:, 4]])
    return Session(T0, T0 + minutes * 60, step, b, m[:0], m)


def plan(version=1, shares=300, low=150.0, high=154.5, dev=1.0, stop_low=None, stop_high=None):
    return Plan("d", low, high, dev, dev, stop_low or low - dev, stop_high or high + dev, *lots(str(version), shares))


def play(s, version=1, spec=SPCX, path="HL", sig=None, **kw):
    info, fills, pnl = Market(spec, s, path).run(plan(version, **kw), sig or {}, version)
    return {**settle(spec, fills, pnl), "info": info, "tags": [f[1] for f in fills]}


def test_buy_low_sell_high():
    # 151→153.5、150.5→154、150→154.5 各 100 股，赚 1050；同时 153.5、154、154.5 又各卖空 100，
    # 到截止按 154.6 平，亏 180。手续费 1200 股每股 0.005，截止平仓 300 股滑点 0.01，共 9
    r = play(session([(0, 152), (30, 149.9), (90, 154.6), (120, 154.6)]))
    assert r["gross"] == pytest.approx(870, abs=0.5) and r["net"] == pytest.approx(861, abs=0.5)
    assert r["info"]["tp"] == 3 and r["info"]["timed"] == 1 and sum(t["qty"] for t in r["trades"] if t["side"] == 1) == 300


def test_only_one_side_filled_and_taken():
    # 只买到 151 那档，153.5 止盈，同价又空 100；回到 151 止盈。没买到的两档一直挂着没成交
    r = play(session([(0, 152), (20, 150.8), (50, 153.6), (90, 150.8), (120, 150.8)]))
    assert r["gross"] == pytest.approx(500, abs=0.5) and r["info"]["tp"] == 2 and not r["info"]["timed"]


def test_sell_high_buy_low():
    r = play(session([(0, 152), (30, 154.6), (90, 149.9), (120, 149.9)]))
    assert r["net"] == pytest.approx(861, abs=0.5) and r["trades"][0]["side"] == -1


def test_start_beyond_the_levels_waits_for_price_to_come_back():
    # 开始在 155（三档卖出都越过了），一直不回来就不做
    assert play(session([(0, 155), (120, 155)]))["trades"] == []
    # 回到 152 再上到 154.6：按 153.5、154、154.5 卖出，不是一开始就在 155 卖
    r = play(session([(0, 155), (20, 152), (50, 154.6), (100, 149.9), (120, 149.9)]))
    assert r["net"] == pytest.approx(861, abs=0.5) and r["trades"][0]["side"] == -1
    # 连止损都过了，回来也照样补挂
    r = play(session([(0, 157), (20, 152), (50, 154.6), (100, 149.9), (120, 149.9)]))
    assert r["net"] == pytest.approx(861, abs=0.5)


def test_own_stop_price_is_used():
    # 均价 150.5。默认止损 149 亏 1.5；自己填 147.5 就亏 3。另扣手续费 0.01 和止损滑点 0.03
    s = session([(0, 152), (30, 149.9), (60, 147), (120, 147)])
    assert play(s)["net"] == pytest.approx(-300 * 1.54, abs=0.5)
    assert play(s, stop_low=147.5)["net"] == pytest.approx(-300 * 3.04, abs=0.5)
    # 填得更远就没打到，到截止按 148 平
    s = session([(0, 152), (30, 149.9), (60, 148), (120, 148)])
    r = play(s, stop_low=147.5)
    assert r["info"]["timed"] == 1 and r["net"] == pytest.approx(-300 * 2.52, abs=0.5)


def test_upper_stop():
    r = play(session([(0, 152), (30, 154.6), (60, 158), (120, 158)]), stop_high=157.0)
    assert r["info"]["stop"] == 3 and r["net"] == pytest.approx(-300 * 3.04, abs=0.5)


def test_stop_stays_after_passing_the_middle():
    # 涨过中间价 152.25 又跌回来：止损还在 149，不挪到成本
    r = play(session([(0, 152), (30, 149.9), (60, 152.6), (90, 148), (120, 148)]))
    assert r["info"]["stop"] == 3 and r["net"] == pytest.approx(-300 * 1.54, abs=0.5)


def test_no_more_buying_after_the_lower_stop():
    # 开始在 150.2：151、150.5 马上按现价买到，再买 150。打到止损后涨回去、跌下来，都不再挂
    r = play(session([(0, 150.2), (10, 149.9), (20, 148.9), (50, 152), (80, 149.2), (120, 149.2)]))
    assert [(t["side"], t["qty"], t["open"]) for t in r["trades"]] == [(1, 200, 150.2), (1, 100, 150.0)]  # 同价的合成一笔


SELLS, BUYS = [153.5, 154.0, 154.5], [151.0, 150.5, 150.0]


class Paper(Rules):
    """只记下规则要挂哪些单，不撮合。"""

    def __init__(self, price, version=1, shares=300, sig=None):
        self.calls = []
        self.setup(SPCX, [dict(plan=plan(version, shares), start=T0, end=T0 + 7200, sig=sig or {})], version)
        self.step(T0, True, price, price, price)

    def do_limit(self, side, q, p, role):
        self.calls.append((side, p, q))
        return SimpleNamespace(is_closed=False, is_pending_cancel=False, client_order_id=len(self.calls), quantity=q)

    def do_cancel(self, o):
        self.calls.append("撤")

    def do_resize(self, o, q):
        self.calls.append("改")


MIDDLE = [(1, 151.42, 45), (1, 151.83, 45), (-1, 152.67, 45), (-1, 153.08, 45)]  # 600 股：两头内侧档 151 和 153.5 之间六等分，中间四格


def sent(r):
    return [(d, round(p, 2), q) for d, p, q in (c for c in r.calls if isinstance(c, tuple))]


def ends(buy=100, sell=100):
    return [(1, x, buy) for x in BUYS if buy] + [(-1, x, sell) for x in SELLS if sell]


@pytest.mark.parametrize("price", [152, 153.5, 154.2, 154.5, 151, 150.2, 150])
def test_start_inside_the_range_places_every_level(price):
    r = Paper(price)
    assert r.calls == ends()  # 等于最低、最高也算在里面
    for p in (price, 155.0, 152.0, 149.5, 152.0):
        r.step(T0 + 5, False, p, p, p)
    assert r.calls == ends() and not r.waits


@pytest.mark.parametrize(("price", "first"), [(154.51, ends(sell=0)), (149.99, ends(buy=0))])
def test_start_outside_the_range_still_waits(price, first):
    r = Paper(price)
    assert r.calls == first
    r.step(T0 + 5, False, 152.0, 152.0, 152.0)
    assert sorted(r.calls) == sorted(ends())


@pytest.mark.parametrize(("start", "passed"), [(153.5, 1), (154.2, 2), (154.5, 3)])
def test_passed_levels_fill_at_once(start, passed):
    r = play(session([(0, start), (120, start)]))
    assert [(t["side"], t["qty"], t["open"]) for t in r["trades"]] == [(-1, 100 * passed, start)]  # 同价的合成一笔


@pytest.mark.parametrize(("signals", "short"), [((0, 0), 140), ((1, 0), 70), ((1, 1), 0)])
def test_one_way_strategy_decides_before_placing(signals, short):
    """先看趋势再挂：减半直接挂一半，停手一张都不发。数和 papertrader 的测试一样。"""
    sig = {T0: (None, *signals)}
    r = Paper(154.2, 3, 600, sig)
    assert sent(r) == ends(140, short) + ([] if any(signals) else MIDDLE) and len(r.calls) == len(sent(r))  # 没有撤、没有改
    r = play(session([(0, 154.2), (120, 154.2)]), version=3, shares=600, sig=sig)
    assert [t["qty"] for t in r["trades"] if not t["grid"]] == [2 * short] * bool(short)


def test_no_trend_yet_places_everything_and_judges_later():
    """开始时没有前面的行情：照挂，不等；之后看出来了再减半、停手。和 papertrader 的测试一样。"""
    r = Paper(154.2, 3, 600, {T0 + 60: (None, 1, 0), T0 + 120: (None, 1, 1)})
    r.filled = lambda o: 0
    assert sent(r) == ends(140, 140) + MIDDLE
    r.step(T0 + 60, True, 152.0, 152.0, 152.0)
    assert r.calls[10:] == ["改"] * 3 + ["撤"] * 4 and r.frac[-1] == 0.5 and r.grid is None
    r.step(T0 + 120, True, 152.0, 152.0, 152.0)
    assert r.calls[17:20] == ["撤"] * 3 and r.off[-1]


# ---------- 网格：开始时越过的格子直接挂（用户 2026-12-31 定） ----------
@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("sig", [{}, {T0: (None, 0, 0)}])
@pytest.mark.parametrize("price", [150, 150.7, 151.2, 151.42, 151.6, 151.83, 152, 152.67, 152.9, 153.08, 153.3, 154.2, 154.5])
def test_grid_places_every_cell_at_the_start(price, sig, version):
    """现价在最低最高之间（等于也算），四格全挂，不管越过没有；看不出趋势时也照挂。之后来回走不会再挂第二遍。"""
    r = Paper(price, version, 600, sig)
    assert sent(r) == ends(140, 140) + MIDDLE
    for p in (price, 155.0, 152.0, 149.5, 152.0):
        r.step(T0 + 5, False, p, p, p)
    assert sent(r) == ends(140, 140) + MIDDLE and len(r.calls) == 10


@pytest.mark.parametrize(("price", "side"), [(154.51, -1), (149.99, 1)])
def test_grid_started_outside_waits_for_each_line(price, side):
    """在外面开始：越过的格子不挂，回到里面也不补，价格回到格线的另一边才挂。"""
    r = Paper(price, 2, 600)
    r.step(T0 + 5, False, price, price, price)
    cells = lambda: sorted(c for c in sent(r) if c in MIDDLE)  # noqa: E731
    assert cells() == sorted(c for c in MIDDLE if c[0] != side)
    inside = 153.2 if side < 0 else 151.3  # 回到最低最高之间，格子还是越过的
    r.step(T0 + 10, False, inside, inside, inside)
    assert cells() == sorted(c for c in MIDDLE if c[0] != side)
    r.step(T0 + 15, False, 152.2, 152.2, 152.2)
    assert cells() == sorted(MIDDLE)


def test_grid_held_back_by_a_trend_never_catches_up():
    """防单边：开始时趋势不让做格子，后来解除，越过的照旧等价格回来。"""
    r = Paper(151.2, 3, 600, {T0: (None, 1, 0), T0 + 60: (None, 0, 0)})
    r.filled = lambda o: 0
    assert sent(r) == ends(140, 70)
    for ts in (60, 120):
        r.step(T0 + ts, True, 151.2, 151.2, 151.2)
    assert [c for c in sent(r) if c in MIDDLE] == MIDDLE[2:]


def test_late_start_never_opens_cells():
    """离截止不到 1 分钟不开格子；防单边是 20 分钟。"""
    for version, left, n in ((2, 60, 0), (2, 65, 4), (3, 1200, 0), (3, 1260, 4)):
        r = Rules.__new__(Paper)
        r.calls = []
        r.setup(SPCX, [dict(plan=plan(version, 600), start=T0, end=T0 + left, sig={})], version)
        r.step(T0, True, 151.2, 151.2, 151.2)
        assert len(r.calls) == 6 + n


@pytest.mark.parametrize(("price", "trades"), [(151.6, [(1, 45)]), (151.2, [(1, 90)]), (152.2, []), (152.9, [(-1, 45)]), (153.3, [(-1, 90)])])
def test_passed_cells_fill_at_once(price, trades):
    r = play(session([(0, price), (120, price)]), version=2, shares=600)
    assert [(t["side"], t["qty"], t["open"]) for t in r["trades"] if t["grid"]] == [(*t, price) for t in trades]
    assert not [t for t in r["trades"] if not t["grid"]]


def test_old_box_grid_does_not_catch_up(monkeypatch):
    """重放旧回测的开法不受影响。"""
    r = Rules.__new__(Paper)
    r.calls = []
    r.setup(SPCX, [dict(plan=plan(2, 4000), start=T0, end=T0 + 7200, sig={T0: ((151.3, 152.1), 0, 0)})], 2, grid_rule=box_grid)
    r.step(T0, True, 151.4, 151.4, 151.4)
    assert r.grid and len(r.calls) == 6


@pytest.mark.parametrize("late", [0, 17])
def test_trend_at_the_start_is_known_between_minutes(late):
    """提交就开始，多半不是整分钟：用已经走完的那些分钟看趋势，正在走的那一分钟不能偷看。"""
    up = [102 + 0.05 * k - (0.1 if k == 15 else 0) for k in range(30)]
    m = np.array([[T0 - 60 * (30 - k), c, c + 0.01, c - 0.01, c, 9000, 101.0] for k, c in enumerate(up)] + [[T0 + 60 * k, 90, 91, 80, 85, 9000, 85.0] for k in range(5)])
    start = T0 + late
    s = Session(start, T0 + 300, 60, m[30:, :6], m[m[:, 0] < start], m[m[:, 0] >= start])
    assert per_minute(s)[start][1:] == (1, 1)


def test_gap_through_stop_fills_at_open():
    s = session([(0, 152), (30, 149.9), (120, 149.9)])
    s.bars[60:, 1:5] = 147.0
    assert play(s)["gross"] == pytest.approx(-300 * 3.5, abs=0.5)


def test_touch_is_not_a_fill():
    r = play(session([(0, 152), (30, 151.0), (120, 151.0)]))
    assert r["trades"] == [] and r["net"] == 0


def test_takes_the_worse_order_inside_a_bar():
    s = session([(0, 152), (30, 149.9), (120, 149.9)])
    s.bars[60, 1:5] = [150.2, 155.0, 148.5, 154.0]
    s.bars[61:, 1:5] = 154.0
    hl, lh = play(s, path="HL")["net"], play(s, path="LH")["net"]
    assert lh < -400 < 0 < hl
    assert simulate(SPCX, s, plan(), 1)["net"] == lh


def grid(pts):
    # 两头内侧档 151 和 157，格子线 152、153、154、155、156，每格 100 股；止损 149、159
    r = play(session(pts), version=2, shares=1334, high=158.0, sig={T0 + 60 * i: (None, 0, 0) for i in range(121)})
    return [(t["side"], t["open"], t["close"]) for t in r["trades"] if t["grid"]]


def test_fixed_grid_buys_the_lower_two_and_sells_the_upper_two():
    # 配对按先进先出：先买的 153 配先卖的 153，合起来和每格赚 1 一样
    assert grid([(0, 153.5), (30, 151.9), (60, 154.5), (120, 154.5)]) == [(1, 153, 153), (1, 152, 154)]
    assert grid([(0, 154.5), (30, 156.1), (60, 153.5), (120, 153.5)]) == [(-1, 155, 155), (-1, 156, 154)]


def test_fixed_grid_cell_works_again_after_a_round():
    back = [(0, 153.5), (20, 152.9), (40, 154.1), (60, 152.9), (80, 154.1), (120, 154.1)]
    assert [t for t in grid(back) if t[0] == 1] == [(1, 153, 154)] * 2


@pytest.mark.parametrize(("out", "back"), [(148.5, 155), (159.5, 153)])
def test_fixed_grid_is_over_once_a_stop_is_hit(out, back):
    # 冲过止损价再回到格子里来回走，不再开新格
    once = grid([(0, 154), (30, out), (120, out)])
    again = grid([(0, 154), (30, out), (50, back), (70, 153.5), (90, 154.5), (120, 153.5)])
    assert once and sorted(once) == sorted(again)


def test_no_new_cells_when_the_stop_was_passed_while_the_grid_was_off():
    # 防单边：顺势信号先把格子收了，这期间价格冲过止损价又回来，信号没了也不再开格
    pts = [(0, 154), (20, 154), (30, 148.5), (40, 154), (60, 152.9), (80, 154.1), (120, 153.5)]
    sig = {T0 + 60 * i: (None, -1 if 10 <= i < 45 else 0, 0) for i in range(121)}
    r = play(session(pts), version=3, shares=1334, high=158.0, sig=sig)
    assert not [t for t in r["trades"] if t["grid"]]


def test_fixed_grid_uses_the_lines_drawn_on_the_page():
    js = Path(__file__).parents[2] / "engine/src/ibkr_engine/web/static/auto-trade-math.js"
    text = js.read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if 'kind: "grid"' in x)
    assert "i < 6" in line and "p.low + p.dev + i * step(p)" in line
    assert "function step(p) { return (p.high - p.low - 2 * p.dev) / 6; }" in text


def test_old_box_grid_round_trip(monkeypatch):
    monkeypatch.setattr(TwoEnds, "setup", lambda self, *a: Rules.setup(self, *a, grid_rule=box_grid))
    # 箱子 151.3–152.1，格距 0.2。151.5→151.7 来回一次赚 0.2；151.7 买的到截止按 151.75 平
    s = session([(0, 151.7), (5, 151.65), (10, 151.85), (15, 151.45), (20, 151.75), (120, 151.75)])
    r = play(s, version=2, shares=4000, sig={T0: ((151.3, 152.1), 0, 0)})
    assert r["info"]["cells"] == 1 and all(t["grid"] for t in r["trades"])
    assert r["net"] == pytest.approx(300 * (0.2 + 0.05 - 0.02 - 0.01), abs=1)


def test_two_trend_signals_stop_the_short_side():
    s = session([(0, 152), (60, 156), (120, 156)])
    sig = {T0 + 600: (None, 1, 1)}
    assert play(s, version=3, sig=sig)["trades"] == []
    assert play(s, version=2, sig=sig)["trades"]


def test_mnq_points_are_two_dollars():
    kw = dict(spec=MNQ, shares=15, low=20000.0, high=20080.0, dev=15.0)
    up = play(session([(0, 20040), (30, 19999), (90, 20081), (120, 20081)]), **kw)
    assert up["gross"] == pytest.approx(65 * 15 * 2 - (16 + 8.5 + 1) * 5 * 2, abs=30)  # 后一半是反手空的三张到截止


def job(points, minutes=120, **kw):
    s = session(points, minutes=minutes)
    p = dict(day="d", symbol="SPCX", start_ts=s.start, end_ts=s.end, low=150.0, high=154.5, dev=1.0, stop_low=149.0,
             stop_high=155.5, strategy="1", shares=300, **kw)  # fmt: skip
    return {"plan": p, "step": 60, "bars": s.bars.tolist(), "minutes": s.mins.tolist()}


@pytest.mark.parametrize("minutes", [30, 360])
def test_any_length(minutes):
    m = minutes
    r = run_job(job([(0, 152), (m / 5, 149.9), (m * 0.8, 154.6), (m, 154.6)], minutes=m))
    assert r["strategies"]["1"]["net"] == pytest.approx(861, abs=1)
    assert (r["low"], r["high"]) == (149.9, 154.6)
    assert sum(t["net"] for t in r["trades"]) == pytest.approx(r["strategies"]["1"]["net"], abs=0.05)


def test_missing_bars_give_no_number():
    j = job([(0, 152), (120, 152)])
    j["bars"] = j["bars"][:100]
    r = run_job(j)
    assert r["skipped"] and "83%" in r["note"] and "strategies" not in r


def test_last_bar_missing_still_closes_out():
    j = job([(0, 152), (30, 149.9), (60, 151.5), (120, 151.5)])
    j["bars"] = j["bars"][:-1]
    assert run_job(j)["strategies"]["1"]["net"] == pytest.approx(300 * 0.98, abs=1)


def test_other_stocks_scale_with_price():
    s = spec_for("ABC", 15.0, 0.2)
    assert (s.gmin, s.slip_stop, s.hop) == pytest.approx((0.02, 0.01, 0.01))
    assert spec_for("SPCX", 15.0, 1.0) == SPCX


def test_command_line(tmp_path):
    (tmp_path / "in.json").write_text(json.dumps(job([(0, 152), (30, 149.9), (90, 154.6), (120, 154.6)])))
    subprocess.run([sys.executable, "-m", "autotrade.simulate", tmp_path / "in.json", tmp_path / "out.json"], check=True)
    assert json.loads((tmp_path / "out.json").read_text())["strategies"]["1"]["net"] > 0


def test_cannot_reach_a_broker():
    """这套环境里没有盈透的接口，NautilusTrader 的盈透模块也装不起来；也不会带进实盘节点。"""
    assert importlib.util.find_spec("ibapi") is None
    with pytest.raises(ImportError):
        importlib.import_module("nautilus_trader.adapters.interactive_brokers.execution")
    code = "import sys, autotrade.simulate; print([m for m in sys.modules if m.startswith(('nautilus_trader.live.node', 'nautilus_trader.adapters', 'ibapi'))])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"


@pytest.mark.skipif(not shutil.which("node"), reason="没有 node")
def test_same_lots_as_the_page():
    math = Path(__file__).parents[2] / "engine/src/ibkr_engine/web/static/auto-trade-math.js"
    js = f"require({json.dumps(str(math))}); const out = {{}}; for (const k of ['1', '2', '3']) out[k] = Array.from({{length: 4000}}, (_, i) => {{ const n = AutoTradeMath.lots({{strategy: k, shares: 3 * i + 3}}); return [n.edge, n.cell]; }}); console.log(JSON.stringify(out))"
    page = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    for k, rows in page.items():
        assert rows == [list(lots(k, 3 * i + 3)) for i in range(4000)]
