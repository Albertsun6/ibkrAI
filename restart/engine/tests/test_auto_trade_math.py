"""自动交易的前端算术：价位、止损、赚约亏约。期望值是手算的，不从被测代码里抄。"""

import json
import os
import re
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


def test_stop_starts_from_the_ratio_and_steps_outside_a_close_level():
    """基准 98.75 / 109.25（4 : 1）。最多放宽到 3 : 1，也就是再往外 0.58。"""
    s = {**FIXED, "stop": "levels"}
    stops = lambda highs, lows: js("M.stops(D.p, D.s, D.m)", p=BASE, s=s, m={"highs": highs, "lows": lows, "pad": 0.1})  # noqa: E731
    assert stops([], []) == [98.75, 109.25]  # 旁边没有就停在基准
    assert stops([109.3, 109.45, 120], [98.7, 90]) == [98.6, 109.55]  # 109.45 紧挨着第一个，一起越过去；120、90 太远不管
    assert stops([109.3, 109.7], []) == [98.75, 109.4]  # 109.7 不挨着，不追
    assert stops([109.2], [98.95]) == [98.75, 109.3]  # 刚好压在高点上也算贴着；98.95 早就在里面
    assert stops([109.8], [98.2]) == [98.75, 109.25]  # 要放宽过头才躲得开，不挪
    assert js("M.stops(D.p, D.s)", p=BASE, s=s) == [98.75, 109.25]  # K 线还没到
    assert js("M.stops(D.p, D.s, D.m)", p=BASE, s=FIXED, m={"highs": [109.3], "lows": [], "pad": 0.1}) == [98.75, 109.25]


def test_swings_only_look_at_the_last_three_days():
    bars = []
    for day, top in (("01", 130), ("02", 111), ("03", 112), ("04", 113)):
        bars += [{"ts": f"2026-01-{day} 10:{i:02d}", "high": top if i == 10 else 101, "low": 95 if i == 15 and day == "03" else 100} for i in range(25)]
    out = js("M.swings(D.b)", b=bars)
    assert {v for v in out["highs"] if v > 101} == {111, 112, 113} and min(out["lows"]) == 95  # 130 是第四天前的
    assert 0.3 < out["pad"] < 1.2
    assert js("M.swings([])") == {"highs": [], "lows": [], "pad": 0}


def test_levels_and_lots_per_strategy():
    levels = js("M.levels({...D.p, stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert sorted((x["p"], x["qty"]) for x in levels if x["kind"] == "buy") == [(100, 100), (100.5, 100), (101, 100)]
    assert sorted((x["p"], x["qty"]) for x in levels if x["kind"] == "sell") == [(107, 100), (107.5, 100), (108, 100)]
    assert not [x for x in levels if x["kind"] == "grid"]
    grid = js("M.levels({...D.p, strategy: '2', stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert [(x["p"], x["qty"]) for x in grid if x["kind"] == "grid"] == [(102, 22), (103, 22), (104, 22), (105, 22), (106, 22)]
    assert {x["qty"] for x in grid if x["kind"] in ("buy", "sell")} == {70}


def test_grid_loses_the_same_on_both_sides():
    """两头各 70，格子 22：下两格在 102、103 买，上两格在 105、106 卖，都带到止损。"""
    out = js("M.outcome({...D.p, strategy: '2', stop_low: 98.75, stop_high: 109.25})", p=BASE)
    assert out["down"] == out["up"] == 210 * 1.75 + 22 * (3.25 + 4.25)


def test_mnq_counts_two_dollars_a_point_and_quarter_ticks():
    p = {"symbol": "MNQ", "low": 25000, "high": 25100, "dev": 12.5, "shares": 3, "strategy": "1"}
    assert js("M.stops(D.p, D.s)", p=p, s=FIXED) == [24984.5, 25115.75]  # 超出 15.625，正好在两格中间，都往上取
    assert js("M.outcome({...D.p, stop_low: 24984, stop_high: 25116})", p=p) == {"win": 525, "down": 133.5, "up": 133.5}


def test_rough_buying_power_never_guesses_without_funds():
    assert js("M.most(10000, 100)") == {"buy": 400, "sell": 333}
    assert js("M.most(10000, 100, 3)") == {"buy": 133, "sell": 111}
    assert js("M.most(null, 100)") is None


def axis(minutes, width=700, **more):
    """价位图底下写了哪些时间。minutes 是每个点在 2026-12-28 22:00（香港）之后几分钟，最后一个是现价。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    ui = JS.with_name("desk-ui-plan.js")
    opts = {"id": "x", "width": width, "height": 400, "last": 100, "levels": [{"p": 98, "kind": "stop"}, {"p": 102, "kind": "stop"}],
            "points": [100] * (len(minutes) - 1), "times": [1798466400 + m * 60 for m in minutes], **more}  # fmt: skip
    code = f"globalThis.DeskUI = {{ esc: String }}; require({json.dumps(str(ui))}); console.log(globalThis.DeskUI.priceLevels({json.dumps(opts)}))"
    svg = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True, env={**os.environ, "TZ": "Asia/Hong_Kong"}).stdout
    return re.findall(r'class="is-time">.*?x="([\d.]+)".*?>([^<]+)</text>', svg)


def test_chart_shows_round_times_and_now():
    seen = axis(range(3, 98))
    assert [t for _, t in seen] == ["22:03", "22:15", "22:30", "22:45", "23:00", "23:15", "23:37"]
    xs = [float(x) for x, _ in seen]
    assert all(b - a > 40 for a, b in zip(xs, xs[1:], strict=False))  # 不会叠在一起


def test_chart_times_across_midnight_and_few_points():
    assert [t for _, t in axis(range(100, 141, 5))][0] == "12-28 23:40"
    assert "12-29 00:00" in [t for _, t in axis(range(100, 141, 5))]
    assert [t for _, t in axis([0, 1, 1.5])] == ["22:00", "22:01"]  # 同一分钟只写一次
    assert [t for _, t in axis([5])] == ["22:05"]


def test_chart_without_a_price_uses_the_whole_height():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    ui = JS.with_name("desk-ui-plan.js")
    opts = {"id": "x", "width": 700, "height": 400, "last": None, "levels": [{"p": 98, "kind": "stop"}, {"p": 102, "kind": "stop"}]}
    code = (
        f"globalThis.DeskUI = {{ esc: String }}; require({json.dumps(str(ui))}); const o = {json.dumps(opts)};"
        "console.log(DeskUI.priceLevels(o) === DeskUI.priceLevels({...o, times: []}))"
    )
    assert subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout.strip() == "true"


def test_plan_the_paper_program_closed_early_shows_as_ended():
    run_js = JS.with_name("auto-trade-run.js")
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    cases = [["进行中", "已结束"], ["进行中", "没跑"], ["进行中", "运行"], ["待开", "待开"], ["进行中", None]]
    code = (
        f"require({json.dumps(str(run_js))}); console.log(JSON.stringify({json.dumps(cases)}"
        ".map(([s, r]) => AutoTradeRun.settle({state: s, run: r && {state: r}}).state)))"
    )
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["已结束", "已结束", "进行中", "待开", "进行中"]


def test_every_line_keeps_its_label_when_lines_are_close():
    """三条线挨得再近，价格和数量都要写出来，字之间不能叠在一起。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    prices = [105.0, 104.0, 103.98, 103.96, 100.04, 100.02, 100.0, 99.0]
    kinds = ["stop", "sell", "sell", "sell", "buy", "buy", "buy", "stop"]
    opts = {"id": "t", "width": 420, "height": 300, "levels": [{"p": p, "kind": k, "qty": 100} for p, k in zip(prices, kinds, strict=True)]}
    code = f"globalThis.DeskUI = {{ esc: String }}; require({json.dumps(str(JS.with_name('desk-ui-plan.js')))}); console.log(DeskUI.priceLevels({json.dumps(opts)}))"
    svg = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    labels = [(float(y), float(p)) for y, p in re.findall(r'<text x="0" y="([\d.]+)">([\d.]+)</text>', svg)]
    assert [p for _, p in labels] == prices
    assert all(b[0] - a[0] > 14 for a, b in zip(labels, labels[1:], strict=False))


def test_running_chart_draws_the_stops_of_unfilled_entries():
    """进场单还没成交，图上也要有止损线，每个价只画一条。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    entry = {"kind": "entry", "qty": 10}
    orders = [{**entry, "price": 100, "side": 1, "stop": 99}, {**entry, "price": 100.2, "side": 1, "stop": 99}, {**entry, "price": 104, "side": -1, "stop": 105}]
    code = (
        f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))}); AutoTradeRun.init({{}});"
        f"console.log(JSON.stringify(AutoTradeRun.levels({{run: {{state: '运行', orders: {json.dumps(orders)}}}}}).filter((l) => l.kind === 'stop').map((l) => l.p)))"
    )
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert sorted(json.loads(out)) == [99, 105]


def test_entries_merge_into_two_blocks_with_targets():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    rows = [(1, 100, 99), (5, 100.2, 99), (9, 104, 105), (13, 103.8, 105)]
    orders = [{"kind": "entry", "qty": 10, "no": n, "price": px, "side": 1 if px < 102 else -1, "stop": st} for n, px, st in rows]
    plan = {"plan_id": "p", "state": "进行中", "live": True, "symbol": "ZZZ", "strategy": "1", "low": 100, "high": 104, "end_ts": 0, "run": {"state": "运行", "orders": orders}}
    code = (
        "globalThis.DeskCore = { esc: String }; globalThis.DeskUI = { esc: String, pnlCls: () => '', button: () => '', orderSets: (g) => (globalThis.got = g, ''), orderRows: () => { throw new Error('flat'); } };"
        "const el = {}; globalThis.document = { getElementById: (id) => (el[id] = el[id] || {}), addEventListener() {} };"
        f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))});"
        "AutoTradeRun.init({ money: (v) => v.toFixed(2), signed: String, unit: () => '股', clock: () => '23:30', now: () => 0, data: () => ({ paper: { running: true, connected: true } }), plans: () => [] });"
        f"AutoTradeRun.tick({json.dumps(plan)}); console.log(JSON.stringify(got))"
    )
    done = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    sell, buy = json.loads(done.stdout)
    assert [r["take"] for r in sell["rows"]] == ["100.00", "100.20"] and [r["take"] for r in buy["rows"]] == ["103.80", "104.00"]
    assert sell["foot"] == "止损 105.00 · 23:30 平仓" and buy["qty"] == "20股"


def test_grid_orders_are_listed_in_pairs():
    """已成交的在最上面，只写止盈价；中间四格配旁边那条线；两头两边都挂着的并成一行。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    o = lambda price, side, kind="entry", qty=30: {"price": price, "side": side, "kind": kind, "qty": qty, "no": 1, "stop": 98 if side > 0 else 106}
    orders = [o(100, 1, qty=70), o(101, 1), o(101.5, 1, "take"), o(102, -1, "take"), o(103, -1), o(104, -1, qty=70), o(98, -1, "stop")]
    plan = {"plan_id": "p", "state": "进行中", "live": True, "symbol": "ZZZ", "strategy": "2", "low": 100, "high": 104, "dev": 0.5, "shares": 400,
            "stop_low": 98, "stop_high": 106, "end_ts": 0, "run": {"state": "运行", "orders": orders}}
    code = (
        "const got = []; globalThis.DeskCore = { esc: String }; globalThis.DeskUI = { esc: String, pnlCls: () => '', button: () => '', orderPairs: (g) => (got.push(g), ''), orderRows: (g) => (got.push(g), '') };"
        "const el = {}; globalThis.document = { getElementById: (id) => (el[id] = el[id] || {}), addEventListener() {} };"
        f"require({json.dumps(str(JS))}); require({json.dumps(str(JS.with_name('auto-trade-run.js')))});"
        "AutoTradeRun.init({ money: (v) => v.toFixed(2), signed: String, unit: () => '股', clock: () => '23:30', now: () => 0, data: () => ({ paper: { running: true, connected: true } }), plans: () => [] });"
        f"AutoTradeRun.tick({json.dumps(plan)}); console.log(JSON.stringify(got))"
    )
    done = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    held, mid, edge, stop = json.loads(done.stdout)
    see = lambda rows: [(r["buy"], r["from"], r["to"]) for r in rows]
    assert [(r["what"], r["short"], r["buy"], r["price"], r["qty"], r["unit"]) for r in held] == [("止盈", True, False, "102.00", 30, "股"), ("止盈", True, True, "101.50", 30, "股")]
    assert see(mid) == [(False, "103.00", "102.50"), (True, "101.00", "101.50")]
    assert see(edge) == [(True, "100.00", "104.00")] and edge[0]["both"]
    assert stop[0]["price"] == "98.00"


def test_floating_follows_the_faster_quote():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    run = {"state": "运行", "last": 100, "floating": 18, "pos": 10, "lots": [{"side": 1, "qty": 20, "net": 38}, {"side": -1, "qty": 10, "net": -20}]}
    code = (
        f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))}); const p = {{ run: {json.dumps(run)} }}, out = [];"
        "const see = (q) => { AutoTradeRun.reprice(p, q); out.push([p.run.last, p.run.floating, ...p.run.lots.map((l) => l.net)]); };"
        "see({ last: 101 }); see({ last: 101 }); see({ last: 98 }); see(null); console.log(JSON.stringify(out))"
    )
    done = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    # 涨 1 块：多 20 股 +20、空 10 股 −10；同一个价再来一次不重复加；没有实时价就回到程序报的
    assert json.loads(done.stdout) == [[101, 28, 58, -30], [101, 28, 58, -30], [98, -2, -2, 0], [100, 18, 38, -20]]


EDIT = """
const box = {}, D = %s, P = %s; globalThis.document = { getElementById: (id) => box[id] || null };
%s
const p = {plan_id: "x", num: 1, symbol: "ABCD", strategy: "1", state: "进行中", low: 100, high: 104, dev: 0.4, stop_low: 98, stop_high: 106, shares: 300,
  start_ts: 1000000000, end_ts: 1000007200, run: {state: "运行", pos: 100, avg: 100.4, last: 102, orders: [
    {price: 100, side: 1, kind: "entry", qty: 100, no: 9}, {price: 103.6, side: -1, kind: "take", qty: 100, no: 2}, {price: 98, side: -1, kind: "stop", qty: 100, no: 3}]}, ...P};
const clock = (t) => new Date(t * 1000).toTimeString().slice(0, 5);
let dialog, sent;
let rows, locked = [];
Object.assign(DeskUI, { changeRows: (r) => (rows = r, ""), input: (o) => (box[o.id] = { value: String(o.value) }, / disabled/.test(o.dataAttr) && locked.push(o.id), ""), heroCard: () => "", confirm: (o) => {
  for (const id of ["ate-top", "ate-diff"]) box[id] = { innerHTML: "" };
  dialog = o; o.locked = locked; return () => {}; } });
let typed;
box["dui-confirm"] = { addEventListener: (n, f) => { if (n === "input") typed = f; }, querySelector: () => null };
globalThis.DeskCore = { esc: String, apiJson: (u, o) => { sent = o.json; return new Promise(() => {}); } };
AutoTradeRun.init({ plans: () => [p], data: () => ({ paper: { running: true } }), now: () => 1000000600, pointsOf: () => [], timesOf: () => [], clock, money: (v) => v.toFixed(2), signed: String, unit: () => "股", kindName: () => "模拟盘" });
AutoTradeRun.onClick({ target: { closest: (s) => s === "[data-atr-edit]" ? { getAttribute: () => "x" } : null } });
for (const [k, v] of Object.entries(D)) box["ate-" + k].value = k === "end" ? clock(v) : v;
const error = dialog.check();
if (!error) { typed({ target: { getAttribute: () => "end", value: "" } }); dialog.rows = rows; } if (!error) dialog.onOk();
console.log(JSON.stringify({ error, sent, rows: dialog.rows, locked: dialog.locked }));
"""


def pressed(plan=None, **fields):
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    load = "globalThis.DeskUI = { esc: String };" + "".join(
        f"require({json.dumps(str(JS.with_name(n)))});" for n in ("auto-trade-math.js", "desk-ui-plan.js", "auto-trade-run.js")
    )
    out = subprocess.run([node, "-e", EDIT % (json.dumps(fields), json.dumps(plan or {}), load)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


def test_edit_box_sends_what_was_filled():
    # 区间从 4 变 6，容差和止损按 1.5 倍跟着：0.6，外面 3
    got = pressed(low="99", high="105", end=1000003600)
    assert not got["error"]
    end = got["sent"].pop("end")
    assert got["sent"] == {"plan_id": "x", "action": "edit", "low": 99, "high": 105, "dev": 0.6, "stop_low": 96, "stop_high": 108, "shares": 300}
    assert abs(end - 1000003600) < 60


@pytest.mark.parametrize(
    ("fields", "why"),
    [({}, "还没改"), ({"low": "105"}, "大于最低"), ({"shares": "100"}, "3 的倍数"), ({"end": 1000000300}, "晚于现在"), ({"low": "x"}, "大于最低")],
)
def test_edit_box_says_what_is_wrong(fields, why):
    assert why in pressed(**fields)["error"]


def test_position_is_one_block_with_a_total():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    sets = [{"long": True, "qty": "80股", "avg": "100.20", "net": 40, "pct": 0.5, "rows": [{"qty": "40股", "price": p, "net": 20, "pct": 0.5, "at": "10:00"} for p in ("100.00", "100.40")]}]
    sets.append({**sets[0], "long": False, "qty": "30股", "rows": []})
    code = f"globalThis.DeskUI = {{ esc: String, pnlCls: () => '' }}; require({json.dumps(str(JS.with_name('desk-ui-plan.js')))}); console.log(DeskUI.lotSets({json.dumps(sets)}))"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert "<b>80股" in out and "<b>−30股" in out and out.count("40股") == 2 and "多" not in out and "空" not in out  # 卖空写负数


def test_money_put_in_is_the_most_held_at_once():
    """回报的分母：两笔同时拿着就加起来，平掉再买的不重复算。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    done = [{"qty": 10, "open": 100, "open_ts": 1, "close_ts": 5}, {"qty": 10, "open": 110, "open_ts": 3, "close_ts": 9}]
    runs = [{"trades": done, "lots": []}, {"trades": done, "lots": [{"qty": 10, "open": 105, "open_ts": 9}]}, {"trades": [], "lots": [{"qty": 10, "open": 105, "open_ts": 9}]}, {}]
    code = f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))}); console.log(JSON.stringify({json.dumps(runs)}.map((run) => AutoTradeRun.spent({{symbol: 'ABCD', run}})).concat(AutoTradeRun.spent({{symbol: 'MNQ', run: {json.dumps(runs[0])}}}))))"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [2100, 2100, 1050, 0, 0]


def test_running_chart_takes_every_new_price():
    """监控页的图不叫 big-chart，也要能收每秒的价：末尾那根跟着变，不受别的页在哪个标签影响。"""
    js = JS.with_name("auto-trade.js").read_text(encoding="utf-8")
    assert "DeskChart.ingestLiveQuote(p.symbol, q, session, el)" in js and "session = res.session" in js
    chart = JS.with_name("desk-chart.js").read_text(encoding="utf-8")
    assert "var el = host || $(\"big-chart\")" in chart and "(!host && window._sTab" in chart


def test_running_card_shows_what_it_made_so_far():
    """个股页那张进行中的小卡：赚亏和回报跟着这一页的实时价走；旧价不用，没成交过不写。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    lots = [{"side": 1, "qty": 10, "open": 100, "open_ts": 1, "net": 10}]
    code = (
        "globalThis.DeskUI = { esc: String };" + f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))});"
        f"const p = () => ({{symbol: 'ABCD', run: {{state: '运行', pos: 10, last: 101, realized: 0, floating: 10, lots: {json.dumps(lots)}, trades: []}}}});"
        "const got = (q) => { const x = p(); AutoTradeRun.reprice(x, q); return AutoTradeRun.back(x); };"
        "const none = p(); none.run.lots = [];"
        "console.log(JSON.stringify([got({last: 102}), got(null), AutoTradeRun.back(none)]))"
    )
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [2, 1, None]
    pane = JS.with_name("auto-trade-pane.js").read_text(encoding="utf-8")
    assert "!q.stale && !q.delayed ? q : null" in pane


def test_default_range_follows_the_same_clock_time():
    """默认高低价：看前几天同一钟点走多宽。平日不看周末，缺一截的那天不算，不够 5 天就交回 0。"""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    def bar(t, wide):
        return {"ts": t.strftime("%Y-%m-%d %H:%M"), "open": 100, "high": 100 + wide / 2, "low": 100 - wide / 2}

    # 2030-06-17 是周一；往前三周，每天 10:00 起两小时宽 2，20:00 起两小时宽 6，周末全是 50；有一天突然宽 40
    start = datetime(2030, 6, 17, 10, 0)
    bars = []
    for back in range(21, 0, -1):
        day = start - timedelta(days=back)
        for hour, wide in ((0, 2), (10, 6)):
            wide = 50 if day.weekday() >= 5 else 40 if back == 4 else wide
            bars += [bar(day + timedelta(hours=hour, minutes=30 * i), wide) for i in range(4)]
    bars.append(bar(start, 99))  # 还没走完的那根
    at = lambda h: datetime(2030, 6, 17, h, 0, tzinfo=ZoneInfo("America/New_York")).timestamp()  # noqa: E731
    assert js("M.clockHalf(D.b, D.t, 7200, 200)", b=bars, t=at(10)) == pytest.approx(2)  # 宽 2% 的一半，乘现价 200
    assert js("M.clockHalf(D.b, D.t, 7200, 200)", b=bars, t=at(20)) == pytest.approx(6)
    assert js("M.clockHalf(D.b, D.t, 7200, 200)", b=bars, t=at(14)) == 0  # 那个钟点没有 K 线
    assert js("M.clockHalf(D.b, D.t, 7200, 200)", b=bars[-33:], t=at(10)) == 0  # 只剩四天
    assert js("M.clockHalf(null, D.t, 7200, 200)", t=at(10)) == 0


def test_passed_entry_waits_and_passed_take_fills():
    """现价 102，区间抬到 102.5 ~ 106.5：买单的新价已经被越过，下单程序是先不挂；止盈的新价还没到。"""
    rows = {r["name"]: r["note"] for r in pressed(low="102.5", high="106.5")["rows"] if r.get("no")}
    assert rows == {"买入": "先不挂，等价格回来", "止盈": ""}
    rows = {r["name"]: r["note"] for r in pressed(low="97.5", high="101.5")["rows"] if r.get("no")}
    assert rows["止盈"] == "会马上成交"


def test_grid_plan_can_only_move_the_end():
    """带网格的只能改截止，也只列这一行；容差两位小数以外的也原样送回去，不然后端当成改了价位。"""
    grid = {"strategy": "2", "dev": 0.333, "stop_low": 98.0, "stop_high": 106.0}
    got = pressed(plan=grid, end=1000003600)
    assert not got["error"] and [r["name"] for r in got["rows"]] == ["到点平仓"]
    assert got["sent"]["dev"] == 0.333 and got["sent"]["shares"] == 300
    assert sorted(got["locked"]) == ["ate-high", "ate-low", "ate-shares", "ate-stop_high", "ate-stop_low"]
    assert pressed(end=1000003600)["locked"] == []


@pytest.mark.parametrize("plan", [
    {"symbol": "ABCD", "low": 100.03, "high": 104.26, "dev": 0.37, "shares": 300},
    {"symbol": "ABCD", "low": 150.005, "high": 150.4, "dev": 0.05, "shares": 300},  # 一格 0.049，太窄
    {"symbol": "MNQ", "low": 25000.25, "high": 25101.5, "dev": 12.6, "shares": 30},
    {"symbol": "SPCX", "low": 150, "high": 152, "dev": 0.25, "shares": 90},
])  # fmt: skip
@pytest.mark.parametrize("strategy", ["1", "2"])
def test_confirm_lists_what_the_order_program_places(plan, strategy):
    """确认框的价位和张数，跟真的规则跑一遍挂出来的一样。"""
    import sys

    root = Path(__file__).parents[2]
    sys.path[:0] = [str(root / "autotrade/src"), str(root / "papertrader/src")]
    from autotrade.spec import Plan, lots, spec_for
    from papertrader.runner import LiveRules

    p = {**plan, "strategy": strategy, "stop_low": plan["low"] - 2, "stop_high": plan["high"] + 2}
    edge, cell = lots(strategy, p["shares"])
    shape = Plan("d", p["low"], p["high"], p["dev"], p["dev"], p["stop_low"], p["stop_high"], edge, cell)
    rules = LiveRules(spec_for(p["symbol"], p["low"], p["dev"]), {"start": 0, "end": 7200, "plan": shape, "sig": {0: (None, 0, 0)}}, int(strategy))
    rules.k = 0
    mid = (p["low"] + p["high"]) / 2
    rules.begin(mid)
    rules.step(60, True, mid, mid, mid)
    real = sorted((w.side, round(w.price, 2), w.quantity) for w in rules.wants.values() if w.role[0] in ("E", "GE"))
    page = js("M.levels(D.p)", p=p)
    assert sorted((x.get("side") or (1 if x["kind"] == "buy" else -1), x["p"], x["qty"]) for x in page if x["kind"] in ("buy", "sell") or x.get("side")) == real
    assert len(real) == (6 if strategy == "1" or plan["high"] == 150.4 else 10)

def test_no_variable_takes_a_functions_name():
    """同一层里变量和函数重名，函数会被盖掉：自动交易列表就这样空过一次，node --check 查不出来。"""
    import re

    for js in sorted(JS.parent.glob("*.js")):
        text = js.read_text(encoding="utf-8")
        names = set(re.findall(r"^  function (\w+)\(", text, re.M)) & set(re.findall(r"^  (?:var|let|const) (\w+)\b", text, re.M))
        assert not names, f"{js.name}：{names}"


def test_chart_bars_get_local_time_across_daylight_saving():
    """美东夏令时差 12 小时、冬令时差 13 小时；日线没有钟点，不换。"""
    core = JS.with_name("desk-core.js").read_text(encoding="utf-8")
    fn = core[core.index("  function localTime(bar)") : core.index("  function pushEsc(id, closeFn)")]
    code = "const document = { getElementById: () => null };" + fn + (
        "console.log(JSON.stringify([localText({date: '2026-12-23', time: '09:30'}), localText({date: '2026-07-01', time: '09:30'}), localText({date: '2026-12-23', time: '20:00'}), localText({date: '2026-12-23'})]));")
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=20)
    assert json.loads(done.stdout) == ["（香港 22:30）", "（香港 21:30）", "（香港 09:00）", ""], done.stderr


def test_chart_marks_this_plans_fills_and_links_each_round_trip():
    """图上的箭头来自这条计划自己的成交；一进一出连一条线，还拿着的只有箭头。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    t0 = 1785936600  # 2026-08-05 09:30 美东
    run = {"trades": [{"side": -1, "qty": 10, "open": 103, "open_ts": t0, "close": 102, "close_ts": t0 + 120}], "lots": [{"side": 1, "qty": 5, "open": 101, "open_ts": t0 + 60}]}
    bars = [{"date": "2026-08-05", "time": f"09:3{i}", "open": 102, "high": 104, "low": 100, "close": 102} for i in range(3)]
    code = (
        "globalThis.window = globalThis;"
        + "".join(f"require({json.dumps(str(JS.with_name(n)))});" for n in ("desk-chart-trading.js", "auto-trade-run.js"))
        + f"const T = DeskChartTrading, fills = T.extractStockFills('ZZZ', {{ fills: AutoTradeRun.fills({{ symbol: 'ZZZ', run: {json.dumps(run)} }}) }}, [], true);"
        + f"const bars = {json.dumps(bars)}, got = T.matchFillsToBars(bars, fills, '1min', false), parts = [];"
        + "T.renderBarFillsSvg(parts, got, bars, { plotL: 0, plotR: 400, topInset: 0, botInset: 0, PH: 400, xAt: (i) => 50 + i * 100, yPrice: (p) => (110 - p) * 20 });"
        + "console.log(JSON.stringify([got.map((g) => [g.idx, g.buy && g.buy.qty, g.sell && g.sell.qty]), parts.filter((x) => x.includes('sd-fill-link')), parts.filter((x) => x.includes('sd-fill-arrow')).length]))"
    )
    done = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    marks, links, arrows = json.loads(done.stdout)
    assert marks == [[0, None, 10], [1, 5, None], [2, 10, None]] and arrows == 3
    assert links == ['<line class="sd-fill-link" x1="50.0" y1="140.0" x2="250.0" y2="160.0"/>']


def test_same_price_orders_share_one_label_and_stop_limit_sits_on_its_trigger():
    """监控页同价同方向的单合成一个标签；个股页止损限价单画在触发价，不画在限价。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    run = {"state": "运行", "orders": [
        {"kind": "entry", "side": -1, "qty": 70, "price": 104, "stop": 106}, {"kind": "take", "side": -1, "qty": 70, "price": 104},
        {"kind": "take", "side": -1, "qty": 20, "price": 103}, {"kind": "stop", "side": -1, "qty": 90, "price": 98}]}
    orders = [{"symbol": "ZZZ", "sec_type": "STK", "side": "SELL", "order_type": "STP LMT", "limit_price": 97, "stop_price": 98, "qty": 90, "ib_order_id": 7, "status": "Submitted"}]
    code = (
        "globalThis.window = globalThis;"
        + "".join(f"require({json.dumps(str(JS.with_name(n)))});" for n in ("auto-trade-math.js", "desk-chart-trading.js", "auto-trade-run.js"))
        + f"const rows = AutoTradeRun.levels({{ symbol: 'ZZZ', run: {json.dumps(run)} }}).map((l) => [l.p, l.kind, l.tag]);"
        + f"const refs = DeskChartTrading.orderRefs(DeskChartTrading.extractStockOrders('ZZZ', {{ orders: {json.dumps(orders)} }}), '', null);"
        + "console.log(JSON.stringify([rows, refs.map((r) => [r.price, r.kind])]))"
    )
    done = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    rows, refs = json.loads(done.stdout)
    assert [106, "stop", "止损"] in rows and [98, "stop", "止损 90"] in rows
    assert [r for r in rows if r[1] == "sell"] == [[104, "sell", "卖 140"], [103, "sell", "止盈 20"]]
    assert refs == [[98, "stop"]]


def test_times_counts_closed_round_trips():
    plans = [
        {"state": "进行中", "run": {"trades": [{}, {}, {}], "lots": [{}]}},
        {"state": "已结束", "result": {"trades": [{}, {}]}, "run": {"trades": []}},
        {"state": "已结束", "result": {}},
        {"state": "待开", "run": {"trades": []}},
        {"state": "进行中"},
    ]
    code = f"require({json.dumps(str(JS.with_name('auto-trade-run.js')))}); console.log(JSON.stringify({json.dumps(plans)}.map(AutoTradeRun.times)))"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [3, 2, 0, None, None]
