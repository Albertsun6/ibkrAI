"""已截止计划的图：K 线存档的取、存、读，盈亏曲线，进出连线，什么时候退回旧图。数据都是编的，不连 Gateway。"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_auto_trade_monitor import STATIC, stage
from test_auto_trade_simulate import Client

from ibkr_engine.clock import ET, UTC
from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade, plan_bars, simulate
from ibkr_engine.grid.bars_store import Bar
from ibkr_engine.grid.download import HistoryError
from ibkr_engine.runtime import Engine
from ibkr_engine.web.app import create_app

START = int(datetime(2026, 9, 10, 10, 2, tzinfo=ET).timestamp())
END = START + 3600
KEEP = END + plan_bars.PAD + simulate.SETTLE  # 从这一刻起可以存


def add(conn, pid="p1", num=1, symbol="ZZZZ", start=START, end=END, shares=60):
    row = {
        "plan_id": pid, "num": num, "day": "2026-09-10", "symbol": symbol, "start_ts": start, "end_ts": end, "low": 39, "high": 41, "strategy": "1",
        "live": 1, "shares": shares, "dev": 0.25, "stop_low": 38, "stop_high": 42, "own": 0, "cancelled": 0, "created_at": "2026-09-10T00:00:00+00:00", "actor": "",
    }  # fmt: skip
    conn.execute(f"INSERT INTO grid_window_forecasts ({','.join(row)}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
    conn.commit()


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "bars.db")


def keeper(tmp_path, monkeypatch, client):
    monkeypatch.setattr(plan_bars, "HistoryClient", lambda *a: client)
    monkeypatch.setattr(plan_bars.time, "sleep", lambda s: None)
    return plan_bars.BarKeeper(tmp_path, "127.0.0.1", 0)


def at(ts):
    return datetime.fromtimestamp(ts, UTC)


# ---------- 存档 ----------
def test_ended_plan_is_kept_once_with_a_quarter_hour_on_each_side(tmp_path, conn, monkeypatch):
    add(conn)
    add(conn, "fut", 2, symbol="MNQ")
    add(conn, "none", 3, shares=0)
    client = Client()
    keep = keeper(tmp_path, monkeypatch, client)
    assert keep.pending(conn, at(KEEP - 1)) == []  # 后面 15 分钟还没走完
    todo = keep.pending(conn, at(KEEP))
    assert [p["plan_id"] for p in todo] == ["p1"]  # MNQ、没填股数的不存
    keep.run(todo)
    assert client.closed and [a[2:] for a in client.asked] == [("3 D", "1 min", False)]
    ts = [b[0] for b in plan_bars.saved(tmp_path, "p1")["bars"]]
    assert ts == list(range(START - plan_bars.PAD - 60 * plan_bars.LEAD, END + plan_bars.PAD, 60))
    assert keep.pending(conn, at(KEEP)) == []  # 存过就不再取


def test_newest_plan_goes_first_and_old_ones_are_still_filled_in(tmp_path, conn, monkeypatch):
    add(conn, "old", 1, start=START - 30 * 86400, end=END - 30 * 86400)
    add(conn, "new", 2)
    assert [p["plan_id"] for p in keeper(tmp_path, monkeypatch, Client()).pending(conn, at(KEEP))] == ["new", "old"]


def test_no_data_gives_up_after_three_tries_but_a_lost_connection_does_not_count(tmp_path, conn, monkeypatch):
    add(conn)
    keep = keeper(tmp_path, monkeypatch, Client())
    for lost in (HistoryError(502, "没连上"), HistoryError(-1, "超时"), HistoryError(162, "TWS session is connected from a different IP address")):
        monkeypatch.setattr(plan_bars, "HistoryClient", lambda *a, lost=lost: Client(lost))
        for _ in range(simulate.TRIES + 1):
            keep.run(keep.pending(conn, at(KEEP)))
        assert keep.pending(conn, at(KEEP)), lost
        assert keep.kick(conn, at(KEEP)) is False  # 刚失败过，先歇着
    keep = keeper(tmp_path, monkeypatch, Client(HistoryError(162, "query returned no data")))
    for _ in range(simulate.TRIES):
        keep.run(keep.pending(conn, at(KEEP)))
    assert keep.pending(conn, at(KEEP)) == [] and plan_bars.saved(tmp_path, "p1") is None


def test_one_bad_plan_does_not_block_the_older_ones(tmp_path, conn, monkeypatch):
    class Bad(Client):
        def history(self, contract, end, *a, **k):
            if end.timestamp() > END:
                raise HistoryError(-1, "超时")
            return super().history(contract, end, *a, **k)

    add(conn, "good", 1, start=START - 86400, end=END - 86400)
    add(conn, "bad", 2)
    keep = keeper(tmp_path, monkeypatch, Bad())
    keep.run(keep.pending(conn, at(KEEP)))
    assert [p["plan_id"] for p in keep.pending(conn, at(KEEP))] == ["bad"]


def test_bars_that_stop_short_are_not_kept_until_the_last_try(tmp_path, conn, monkeypatch):
    class Short(Client):
        def history(self, *a, **k):
            return [b for b in super().history(*a, **k) if b.ts < END - 600]

    add(conn)
    keep = keeper(tmp_path, monkeypatch, Short())
    got = []
    for _ in range(simulate.TRIES):
        keep.run(keep.pending(conn, at(KEEP)))
        got.append(plan_bars.saved(tmp_path, "p1") is not None)
    assert got == [False, False, True]


@pytest.mark.parametrize("busy, started", [(None, ["sim", "bars"]), ("bars", ["bars"]), ("sim", ["sim"])])
def test_simulation_and_bars_never_fetch_together(busy, started):
    calls = []
    job = lambda name: SimpleNamespace(running=lambda: busy == name, kick=lambda *a: calls.append(name))  # noqa: E731
    engine = SimpleNamespace(
        broker=SimpleNamespace(queue_daily_bars=1), store=SimpleNamespace(conn=None), clock=SimpleNamespace(now_utc=lambda: None),
        auto_trade_sim=job("sim"), auto_trade_bars=job("bars"),
    )  # fmt: skip
    Engine._run_auto_trade_sim(engine)
    assert calls == started


def test_broken_file_reads_as_nothing(tmp_path):
    path = plan_bars._file(tmp_path, "p1")
    path.parent.mkdir()
    for text in ("{", "[]", '{"bars": []}'):
        path.write_text(text, encoding="utf-8")
        assert plan_bars.saved(tmp_path, "p1") is None


# ---------- 接口 ----------
def rows(start, end):
    return [[t, 40.0, 40.5, 39.5, 40.0 + (t // 60 % 5) / 10, 100, 40.0] for t in range(start, end, 60)]


def test_page_reads_the_kept_bars_and_merges_them_for_longer_periods(engine):
    add(engine.store.conn)
    add(engine.store.conn, "fut", 2, symbol="MNQ")
    path = plan_bars._file(engine.cfg.data_dir, "p1")
    path.parent.mkdir()
    path.write_text(json.dumps({"bars": rows(START - 4500, END + 900), "prev_close": 39.7}), encoding="utf-8")
    client = TestClient(create_app(engine))
    ask = lambda **q: client.get("/api/auto-trade/bars", params=q)  # noqa: E731
    one = ask(plan_id="p1", view="1min").json()
    bars = one["chart"]["bars"]
    assert one["saved"] and one["chart"]["prev_close"] == 39.7 and one["chart"]["live_price"] is None
    assert (bars[0]["t"], bars[-1]["t"], len(bars)) == (START - 900, END + 840, 90) and bars[0]["ts"] == "2026-09-10 09:47"
    five = ask(plan_id="p1", view="5min").json()["chart"]
    assert five["step"] == 300 and all(b["t"] % 300 == 0 for b in five["bars"])
    assert sum(b["volume"] for b in five["bars"][1:-1]) == 500 * (len(five["bars"]) - 2) and five["bars"][1]["close"] == 40.4
    assert [ask(plan_id=i, view=v).status_code for i, v in (("fut", "1min"), ("none", "1min"), ("p1", "day"))] == [404] * 3


def test_until_kept_the_page_uses_the_bars_the_stock_page_already_has(engine, fake):
    add(engine.store.conn)
    client = TestClient(create_app(engine))

    def have(start, end):
        day = lambda t: datetime.fromtimestamp(t, ET)  # noqa: E731
        got = [{"ts": f"{day(r[0]):%Y-%m-%d %H:%M}", "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5]} for r in rows(start, end)]
        fake.set_detail("ZZZZ", cached_series={plan_bars.LIVE_KEY: got})
        return client.get("/api/auto-trade/bars", params={"plan_id": "p1"}).json()

    assert client.get("/api/auto-trade/bars", params={"plan_id": "p1"}).json() == {"ok": True, "saved": False, "chart": None}
    got = have(START - 1200, END + 300)
    assert got["saved"] is False and got["chart"]["bars"][-1]["t"] == END + 240
    assert have(START + 600, END + 300)["chart"] is None  # 开头不在里面就不画
    assert have(END + 7 * 86400, END + 8 * 86400)["chart"] is None  # 超过一周，那一段已经没有了


# ---------- 图 ----------
def node(code, *files):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("本机没有 node")
    load = "globalThis.window = globalThis;" + "".join(f"require({json.dumps(str(STATIC / f))});" for f in files)
    done = subprocess.run([exe, "-e", load + code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def test_curve_adds_closed_profit_and_values_the_open_part_at_each_close():
    bars = [{"t": 600 + i * 60, "close": c} for i, c in enumerate([10, 11, 12, 11, 13, 14])]
    trades = [
        {"side": 1, "qty": 10, "open": 10, "open_ts": 665, "close": 12, "close_ts": 730, "net": 19},
        {"side": -1, "qty": 5, "open": 12, "open_ts": 725, "close": 13, "close_ts": 850, "net": -6},
    ]
    code = "const run = (tr, end, total) => DeskChartPnl.series(tr, %s, 60, 660, end, total).map((p) => [p.i, p.v]);" % json.dumps(bars)
    code += f"const T = {json.dumps(trades)};"
    code += "console.log(JSON.stringify([run(T, 840, 13), run(T.slice(1), 840, 13), run(T, 780, 13.02), run([], 840, 0), run(T, 840, null)]))"
    whole, less, early, none, unknown = node(code, "desk-chart-pnl.js")
    assert whole == [[1, 10], [2, 19], [3, 24], [4, 13]]
    # 每一点都是按成交算出来的，不只最后一点对得上：平完那根本来就等于两笔净盈亏之和
    assert whole[-1][1] == sum(t["net"] for t in trades) and [v for _, v in less][:3] == [0, 0, 5]
    assert early[-1] == [4, 13.02]  # 截止后才平完的，画到平完那根；最后一点就是页头那个数，不留四舍五入的差
    assert none == [] and unknown == []


def test_links_are_coloured_by_profit_and_one_pair_can_stand_out():
    t0 = START
    run = {"trades": [
        {"side": 1, "qty": 1, "open": 10, "open_ts": t0, "close": 12, "close_ts": t0 + 60, "net": 1.5},
        {"side": 1, "qty": 1, "open": 12, "open_ts": t0 + 120, "close": 11, "close_ts": t0 + 180, "net": -1.5},
    ]}  # fmt: skip
    bars = [{"date": "2026-09-10", "time": f"10:0{2 + i}", "open": 11, "high": 13, "low": 9, "close": 11} for i in range(4)]
    code = f"""
      const T = DeskChartTrading, plan = {{ symbol: "ZZZZ", live: true, run: {json.dumps(run)} }}, bars = {json.dumps(bars)};
      const got = T.matchFillsToBars(bars, T.extractStockFills("ZZZZ", {{ fills: AutoTradeRun.fills(plan) }}, [], true), "1min", false);
      const draw = (pick) => {{ const parts = []; T.renderBarFillsSvg(parts, got, bars, {{ plotL: 0, plotR: 400, topInset: 0, botInset: 0, PH: 400, xAt: (i) => 50 + i * 90, yPrice: (p) => 400 - p * 20, pick }});
        return parts.map((x) => /class="(sd-fill-(?:link|mk)[^"]*)"/.exec(x)).filter(Boolean).map((m) => m[1]); }};
      console.log(JSON.stringify([draw(null), draw(1)]))"""
    plain, picked = node(code, "desk-chart-trading.js", "auto-trade-run.js")
    assert plain == ["sd-fill-link is-up", "sd-fill-link is-down", "sd-fill-mk sd-fill-buy", "sd-fill-mk sd-fill-sell", "sd-fill-mk sd-fill-buy", "sd-fill-mk sd-fill-sell"]
    assert [c.split()[-1] for c in picked] == ["is-dim", "is-on", "is-dim", "is-dim", "is-on", "is-on"]


PAGE = """
  vm.runInContext(fs.readFileSync(process.argv[1] + "/desk-chart-pnl.js", "utf8"), w);
  const kid = () => { const k = make("k"); k.clientHeight = 400; return k; }, drawn = [];
  w.document.createElement = () => { const b = make("box"); b.children = [kid(), kid(), kid()]; return b; };
  const host = el("at-chart"); host.replaceChildren = (b) => { host.firstElementChild = b; };
  const real = w.DeskUI.priceLevels; let old = 0; w.DeskUI.priceLevels = (o) => { old++; return real(o); };
  w.DeskChartTrading = { extractStockFills: (s, d) => d.fills };
  w.DeskChart = { drawChart: (e, bars, chart) => drawn.push({ past: !!e._past, n: bars.length, fills: e._stockFills.length }), ingestLiveQuote() {} };
  const bars = Array.from({ length: 90 }, (_, i) => ({ t: now - 8100 + i * 60, close: 101 })), chart = { bars, step: 60, view: "1min" };
  const trade = { side: 1, qty: 10, open: 100, open_ts: now - 7000, close: 101, close_ts: now - 6000, net: 9, why: "" };
  const over = { state: "已结束", end_ts: now - 3600 }, done = { state: "已结束", pos: 0, lots: [], trades: [trade], realized: 9, floating: 0 };
  const see = async (p, r) => { old = 0; drawn.length = 0; calls.length = 0; await open(p, r); await wait(); await w.AutoTradePage.refresh(); await wait(); return { old: old > 0, drawn: drawn.slice(), asked: calls.filter((u) => u.includes("/bars?")).length }; };
"""


def test_ended_plan_uses_the_stock_chart_only_when_its_bars_are_there():
    out = stage(PAGE + """
      routes["/api/auto-trade/bars"] = () => ({ ok: true, saved: true, chart });
      out.kept = await see(over, done);
      const sim = { result: { trades: [trade], strategies: { 1: { net: 9 } }, points: [] } };
      out.nofill = w.AutoTradeRun.fills({ symbol: "EFGH", live: true, ...sim }).length; out.sim = w.AutoTradeRun.fills({ symbol: "EFGH", live: false, ...sim }).length;
      out.mnq = await see({ ...over, symbol: "MNQ" }, done);
      routes["/api/auto-trade/bars"] = () => ({ ok: true, saved: false, chart: null });
      out.gone = await see({ ...over, symbol: "IJKL", start_ts: now - 20 * 86400, end_ts: now - 19 * 86400 }, done)""")  # fmt: skip
    assert out["kept"]["drawn"] == [{"past": True, "n": 90, "fills": 2}] and not out["kept"]["old"] and out["kept"]["asked"] == 1
    assert (out["nofill"], out["sim"]) == (0, 2)  # 真下单的没成交，不拿推演的顶
    assert out["mnq"] == {"old": True, "drawn": [], "asked": 0}
    assert out["gone"]["old"] and out["gone"]["drawn"] == []


def test_running_plan_keeps_its_live_chart_between_fetches():
    """两次取数之间页面照样每秒刷，图不能被旧的价位图顶掉。"""
    out = stage(PAGE + """
      routes["/api/auto-trade/bars"] = () => ({ ok: true, saved: true, chart });
      routes["/api/stock/"] = () => ({ ok: true, chart });
      await open({}, {}); routes["/api/stock/"] = () => ({ ok: true, chart }); old = 0; drawn.length = 0;
      vm.runInContext("Date.now = () => " + (Date.now() + 21000), w);
      for (let i = 0; i < 3; i++) { await w.AutoTradePage.refresh(); await wait(); }
      out.old = old; out.drawn = drawn.slice(0, 1); out.asked = calls.filter((u) => u.includes("/bars?")).length""")  # fmt: skip
    assert out == {"old": 0, "drawn": [{"past": False, "n": 90, "fills": 1}], "asked": 0}
