"""自动交易的前端算术：价位、止损、赚约亏约。期望值是手算的，不从被测代码里抄。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).parents[1] / "src/ibkr_engine/web/static/auto-trade-math.js"
BASE = {"symbol": "AAPL", "low": 100, "high": 108, "dev": 1, "shares": 300, "strategy": "1"}
FIXED = {"tol": 12.5, "stop": "fixed", "ratio": 4, "floor": 2}


def js(expr: str, **data):
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    code = f"require({json.dumps(str(JS))}); const M = globalThis.AutoTradeMath, D = {json.dumps(data)}; console.log(JSON.stringify({expr}))"
    return json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout)


def test_fixed_stop_gives_the_ratio_the_user_set():
    # 区间 8、容差 1：做成一轮每股赚 7，亏一次要亏 7/4=1.75，均价在里面 0.5，所以止损在外面 1.25
    assert js("M.stops(D.p, D.s)", p=BASE, s=FIXED) == [98.75, 109.25]
    out = js("M.outcome({...D.p, stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert out == {"win": 2100, "down": 525, "up": 525}
    assert js("M.ratioText(2100, 525)") == "4 : 1"
    assert js("M.ratioText(100, 250)") == "1 : 2.5"


def test_suggested_stop_sits_outside_the_nearest_level_but_not_too_far():
    s = {**FIXED, "stop": "levels"}
    # 垫一点 = 区间 2% = 0.16；下方 99 和 90 取近的 99；上方只有 120，太远，按 2:1 截在 3 以内
    ladder = [{"price": 99}, {"price": 90}, {"price": 120}]
    assert js("M.stops(D.p, D.s, D.l)", p=BASE, s=s, l=ladder) == [98.84, 111.0]
    assert js("M.stops(D.p, D.s, [])", p=BASE, s=s) == [98.75, 109.25]


def test_levels_and_lots_per_strategy():
    levels = js("M.levels({...D.p, stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert sorted((x["p"], x["qty"]) for x in levels if x["kind"] == "buy") == [(100, 100), (100.5, 100), (101, 100)]
    assert sorted((x["p"], x["qty"]) for x in levels if x["kind"] == "sell") == [(107, 100), (107.5, 100), (108, 100)]
    assert not [x for x in levels if x["kind"] == "grid"]
    grid = js("M.levels({...D.p, strategy: '2', stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert [(x["p"], x["qty"]) for x in grid if x["kind"] == "grid"] == [(102, 22), (103, 22), (104, 22), (105, 22), (106, 22)]
    assert {x["qty"] for x in grid if x["kind"] in ("buy", "sell")} == {70}


def test_mnq_counts_two_dollars_a_point_and_quarter_ticks():
    p = {"symbol": "MNQ", "low": 25000, "high": 25100, "dev": 12.5, "shares": 3, "strategy": "1"}
    assert js("M.stops(D.p, D.s)", p=p, s=FIXED) == [24984.5, 25115.75]  # 超出 15.625，正好在两格中间，都往上取
    assert js("M.outcome({...D.p, stop_low: 24984, stop_high: 25116})", p=p) == {"win": 525, "down": 133.5, "up": 133.5}


def test_rough_buying_power_never_guesses_without_funds():
    assert js("M.most(10000, 100)") == {"buy": 400, "sell": 333}
    assert js("M.most(null, 100)") is None
