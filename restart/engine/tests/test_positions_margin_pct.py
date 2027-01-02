"""持仓正股买卖双边保证金比例列（backend 缓存/路由/防跨零/队列让路 + frontend desk-margin.js VM 回归）。"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.models import Position
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.place import Place
from ibkr_engine.table_config import DESK_WORKBENCH_PROFILES
from ibkr_engine.trading.margin_rates import (
    COOLDOWN_TTL_SEC,
    MAX_BATCH,
    SUCCESS_TTL_SEC,
    MarginRateManager,
    non_crossing_probe_qtys,
)
from ibkr_engine.web.app import create_app

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"


def _make_rt(tmp_path: Path, positions: list[Position], *, ready: bool = True, accounts: list[str] | None = None):
    cfg = NS(data_dir=tmp_path, ib_port=4002, ib_client_id=72, account_mode="paper")
    place = Place.of(cfg.data_dir, cfg.ib_port, cfg.ib_client_id, cfg.account_mode)
    place.status.parent.mkdir(parents=True, exist_ok=True)
    place.status.write_text(
        json.dumps({"ready": ready, "kind": place.kind, "why": "" if ready else "offline", "at": time.time()}),
        encoding="utf-8",
    )
    broker = NS(
        positions=lambda: list(positions),
        quotes=lambda: [],
        managed_accounts=lambda: list(accounts if accounts is not None else ["DU1234"]),
    )
    return NS(cfg=cfg, broker=broker), place


def test_default_columns_include_margin_pct_only_on_positions():
    assert "marginPct" in DESK_WORKBENCH_PROFILES["positions"]["default_columns"]
    assert "marginPct" not in DESK_WORKBENCH_PROFILES["picks"]["default_columns"]


def test_non_crossing_probe_qtys_prevents_cross_zero_for_long_and_short():
    # 多仓 100 股 @ $100：base=100，卖侧 100 不跨零；小多仓 5 股 @ $100：卖侧限 5 股绝不跨零
    assert non_crossing_probe_qtys(100, 100.0) == (100, 100)
    assert non_crossing_probe_qtys(5, 100.0) == (100, 5)
    # 空仓 -5 股 @ $100：买侧限 5 股绝不跨零，卖侧 100 股加空
    assert non_crossing_probe_qtys(-5, 100.0) == (5, 100)
    assert non_crossing_probe_qtys(0, 100.0) == (100, 100)
    # F6 碎股向下取整：<1 股反向返回 0 跳过该侧，1.6 股向下取整为 1 股绝不跨零
    assert non_crossing_probe_qtys(0.4, 100.0) == (100, 0)
    assert non_crossing_probe_qtys(-0.4, 100.0) == (0, 100)
    assert non_crossing_probe_qtys(1.6, 100.0) == (100, 1)
    assert non_crossing_probe_qtys(-1.6, 100.0) == (1, 100)


def test_fractional_and_live_recheck_before_probe_and_ask_skip_zero_side(tmp_path: Path, monkeypatch):
    """F6：排队期间持仓缩水后 _drain_loop 执行前重查最新持仓防跨零，且 orderd.ask.probe_most 跳过 qty<=0 一侧。"""
    from decimal import Decimal
    from ibkr_engine.orderd import ask as ask_mod

    # 1. probe_most 在 sell_qty=0 时仅发买侧 1 次 whatIf，绝不发卖侧
    def fake_look(_led, s, _since):
        s.before = Decimal("1000")
        s.change = Decimal("2500")
        s.have_before = Decimal("50000")
        s.numbers_at = time.monotonic()
        s.over = True
        return ""

    monkeypatch.setattr(ask_mod, "_look", fake_look)
    place = Place.of(tmp_path, 4002, 72, "paper")
    place.status.parent.mkdir(parents=True, exist_ok=True)
    place.status.write_text(json.dumps({"ready": True, "kind": place.kind, "why": "", "at": time.time()}), encoding="utf-8")
    res = ask_mod.probe_most(place, ask_mod.stock("FRAC", 901), 100.0, 100.0, accounts=["DU1234"], buy_qty=100, sell_qty=0)
    led = L.Ledger(place.ledger)
    cmds = [json.loads(r["body"]) for r in led.db.execute("SELECT body FROM commands").fetchall()]
    led.close()
    assert len(cmds) == 1 and '"BUY"' in json.dumps(cmds[0]) and '"SELL"' not in json.dumps(cmds[0])
    assert res["buy_margin_pct"] == 25 and res["sell_margin_pct"] is None and res["sell_delta_kind"] == "unknown"

    # 2. 睡眠间隔期间持仓从 100 缩水至 5 股，睡眠结束后紧贴探测前重查最新持仓按 5 股探测并传 bypass_cache=True
    pos_list = [
        Position(symbol="FIRST", con_id=300, qty=100, avg_cost=100.0, market_price=100.0, sec_type="STK"),
        Position(symbol="SHRINK", con_id=301, qty=100, avg_cost=100.0, market_price=100.0, sec_type="STK"),
    ]
    rt, _ = _make_rt(tmp_path, pos_list)
    seen: list[dict] = []

    def shrink_during_sleep(_sec):
        pos_list[1] = Position(symbol="SHRINK", con_id=301, qty=5, avg_cost=100.0, market_price=100.0, sec_type="STK")

    mgr = MarginRateManager(
        clock_fn=lambda: 3000.0,
        sleep_fn=shrink_during_sleep,
        probe_fn=lambda _rt, raw: (seen.append(dict(raw)), {"ok": True, "source": "ibkr", "buy_margin_pct": 25, "sell_margin_pct": None, "buy_delta_kind": "open", "sell_delta_kind": "reduce", "short_restricted": False})[1],
        busy_fn=lambda _p: False,
        spacing_sec=0.1,
    )
    mgr.schedule_refresh(rt, ["FIRST", "SHRINK"], sync_for_test=True)
    shrink_call = next(c for c in seen if c["symbol"] == "SHRINK")
    assert shrink_call["buy_qty"] == 100 and shrink_call["sell_qty"] == 5 and shrink_call["bypass_cache"] is True

    # 3. 探测执行中途持仓由 50 股缩水至 5 股（小于 s_qty=50）：探测结果必须丢弃，不得写入 300s ok 缓存
    mid_pos = [Position(symbol="MID", con_id=302, qty=50, avg_cost=100.0, market_price=100.0, sec_type="STK")]
    rt_mid, _ = _make_rt(tmp_path, mid_pos)

    def probe_while_shrinking(_rt, _raw):
        mid_pos[0] = Position(symbol="MID", con_id=302, qty=5, avg_cost=100.0, market_price=100.0, sec_type="STK")
        return {"ok": True, "source": "ibkr", "buy_margin_pct": 25, "sell_margin_pct": 40, "buy_delta_kind": "open", "sell_delta_kind": "open", "short_restricted": False}

    mgr_mid = MarginRateManager(clock_fn=lambda: 3100.0, sleep_fn=lambda _s: None, probe_fn=probe_while_shrinking, busy_fn=lambda _p: False, spacing_sec=0.0)
    snap_mid = mgr_mid.schedule_refresh(rt_mid, ["MID"], sync_for_test=True)
    assert snap_mid["items"]["MID"]["status"] == "pending" and snap_mid["items"]["MID"]["sell_margin_pct"] is None


def test_probe_most_sides_cache_separates_pos_sign_and_honors_bypass(tmp_path: Path, monkeypatch):
    """F7：side_check.probe_most_sides 缓存键隔离 pos_sign 且 bypass_cache=True 不命中旧方向短缓存。"""
    from ibkr_engine.trading import side_check as sc

    sc._MOST_CACHE.clear()
    calls: list[tuple[int, int]] = []

    def fake_probe_most(_place, _c, low, high, **kw):
        bq = kw.get("buy_qty") if kw.get("buy_qty") is not None else kw.get("probe_qty", 100)
        sq = kw.get("sell_qty") if kw.get("sell_qty") is not None else kw.get("probe_qty", 100)
        calls.append((int(bq), int(sq)))
        return {
            "ok": True, "source": "ibkr", "buy": 100, "sell": 100, "buy_source": "ibkr", "sell_source": "ibkr",
            "buy_margin_pct": 25, "sell_margin_pct": 30, "buy_delta_kind": "open", "sell_delta_kind": "open",
            "avail": 50000.0, "short_by": 0.0, "refused": (), "order_id": 0,
        }

    monkeypatch.setattr(sc, "probe_most", fake_probe_most)
    rt, _ = _make_rt(tmp_path, [])
    rt._resolve_one_stock = lambda sym: ({"symbol": sym, "con_id": 501}, "")

    # 1. 多仓探测 (pos_sign=1)
    sc.probe_most_sides(rt, {"symbol": "FLIP", "last": 100.0, "con_id": 501, "pos_sign": 1, "buy_qty": 100, "sell_qty": 100})
    # 2. 同参数 3 秒内命中缓存
    sc.probe_most_sides(rt, {"symbol": "FLIP", "last": 100.0, "con_id": 501, "pos_sign": 1, "buy_qty": 100, "sell_qty": 100})
    assert len(calls) == 1
    # 3. 方向翻转 (pos_sign=-1) 即使股数价格相同也不命中旧缓存
    sc.probe_most_sides(rt, {"symbol": "FLIP", "last": 100.0, "con_id": 501, "pos_sign": -1, "buy_qty": 100, "sell_qty": 100})
    assert len(calls) == 2
    # 4. 传入 bypass_cache=True 强制穿透
    sc.probe_most_sides(rt, {"symbol": "FLIP", "last": 100.0, "con_id": 501, "pos_sign": -1, "buy_qty": 100, "sell_qty": 100, "bypass_cache": True})
    assert len(calls) == 3


def test_margin_rate_manager_cache_ttl_direction_flip_and_intersection(tmp_path: Path):
    now = [1000.0]
    calls: list[dict] = []

    def fake_probe(_rt, raw):
        calls.append(dict(raw))
        sym = raw["symbol"]
        if sym == "LONG1":
            return {
                "ok": True, "source": "ibkr", "buy_margin_pct": 25, "sell_margin_pct": None,
                "buy_delta_kind": "open", "sell_delta_kind": "reduce", "short_restricted": False,
            }
        if sym == "SHORT1":
            return {
                "ok": True, "source": "ibkr", "buy_margin_pct": None, "sell_margin_pct": 35,
                "buy_delta_kind": "reduce", "sell_delta_kind": "open", "short_restricted": False,
            }
        if sym == "HTB1":
            return {
                "ok": True, "source": "ibkr", "buy_margin_pct": 50, "sell_margin_pct": None,
                "buy_delta_kind": "open", "sell_delta_kind": "unknown", "short_restricted": True,
            }
        return {"ok": True, "source": "unavailable"}

    pos_list = [
        Position(symbol="LONG1", con_id=101, qty=10, avg_cost=100.0, market_price=100.0, sec_type="STK"),
        Position(symbol="SHORT1", con_id=102, qty=-8, avg_cost=50.0, market_price=50.0, sec_type="STK"),
        Position(symbol="HTB1", con_id=103, qty=20, avg_cost=20.0, market_price=20.0, sec_type="STK"),
        Position(symbol="OPT1", con_id=104, qty=1, avg_cost=5.0, market_price=5.0, sec_type="OPT"),
    ]
    rt, _ = _make_rt(tmp_path, pos_list)
    mgr = MarginRateManager(clock_fn=lambda: now[0], sleep_fn=lambda _s: None, probe_fn=fake_probe, busy_fn=lambda _p: False, spacing_sec=0.0)

    # 1. GET 纯只读：不触发 probe，且非持仓 NOTHELD 与期权 OPT1 被过滤
    snap0 = mgr.get_snapshot(rt, ["LONG1", "NOTHELD", "OPT1"])
    assert calls == []
    assert list(snap0["items"]) == ["LONG1"] and snap0["pending"] == ["LONG1"]

    # 2. POST refresh：严格取交集，绝不探测 NOTHELD 或 OPT1
    res1 = mgr.schedule_refresh(rt, ["LONG1", "SHORT1", "HTB1", "NOTHELD", "OPT1"], sync_for_test=True)
    assert sorted(c["symbol"] for c in calls) == ["HTB1", "LONG1", "SHORT1"]
    assert res1["items"]["LONG1"]["buy_margin_pct"] == 25 and res1["items"]["LONG1"]["sell_delta_kind"] == "reduce"
    assert res1["items"]["SHORT1"]["buy_delta_kind"] == "reduce" and res1["items"]["SHORT1"]["sell_margin_pct"] == 35
    assert res1["items"]["HTB1"]["short_restricted"] is True
    assert "NOTHELD" not in res1["items"] and "OPT1" not in res1["items"]

    # 3. 300s TTL 内再次 refresh 不重复探测
    calls.clear()
    now[0] += SUCCESS_TTL_SEC - 10
    mgr.schedule_refresh(rt, ["LONG1"], sync_for_test=True)
    assert calls == []

    # 4. 持仓方向翻转（LONG1 变空仓 -10）：缓存键含 pos_sign，立即失效重测
    pos_list[0] = Position(symbol="LONG1", con_id=101, qty=-10, avg_cost=100.0, market_price=100.0, sec_type="STK")
    snap_flip = mgr.get_snapshot(rt, ["LONG1"])
    assert snap_flip["pending"] == ["LONG1"]
    mgr.schedule_refresh(rt, ["LONG1"], sync_for_test=True)
    assert len(calls) == 1 and calls[0]["buy_qty"] == 10 and calls[0]["sell_qty"] == 100


def test_margin_rate_manager_busy_backoff_cooldown_and_round_robin(tmp_path: Path):
    now = [2000.0]
    calls: list[str] = []
    busy = [True]

    pos_list = [
        Position(symbol=f"STK{i:02d}", con_id=200 + i, qty=100, avg_cost=100.0, market_price=100.0, sec_type="STK")
        for i in range(25)
    ]
    rt, place = _make_rt(tmp_path, pos_list)
    # 写入真实 waiting 指令验证 _orderd_busy 检测
    led = L.Ledger(place.ledger)
    led.put("manual-cmd-1", "margin", "whatif", {"legs": []}, 10.0)
    led.close()

    from ibkr_engine.trading.margin_rates import _orderd_busy

    assert _orderd_busy(place) is True

    mgr = MarginRateManager(
        clock_fn=lambda: now[0],
        sleep_fn=lambda _s: None,
        probe_fn=lambda _rt, raw: (calls.append(raw["symbol"]), {"ok": True, "source": "unavailable"})[1],
        busy_fn=lambda _p: busy[0],
        spacing_sec=0.0,
    )
    # 队列忙时主动退让：零 probe 调用
    mgr.schedule_refresh(rt, ["STK00"], sync_for_test=True)
    assert calls == []

    # 队列空闲后：>20 只持仓按游标分批轮转（第一轮 20 只，第二轮剩余 5 只）
    busy[0] = False
    now[0] += 10.0
    mgr.schedule_refresh(rt, None, sync_for_test=True)
    assert len(calls) == MAX_BATCH
    # 失败冷却 60s 内不重复试算第一批，第二轮自动覆盖剩余 5 只
    mgr.schedule_refresh(rt, None, sync_for_test=True)
    assert len(calls) == 25
    # 60s 冷却内再次调不重复
    mgr.schedule_refresh(rt, ["STK00"], sync_for_test=True)
    assert len(calls) == 25
    # 超过 60s 冷却后可重试
    now[0] += COOLDOWN_TTL_SEC + 1
    mgr.schedule_refresh(rt, ["STK00"], sync_for_test=True)
    assert len(calls) == 26


def test_positions_margin_pct_routes_enforce_csrf_and_readonly_get(engine, fake):
    fake._positions = [Position(symbol="ABCD", con_id=77, qty=100, avg_cost=100.0, market_price=105.0, sec_type="STK")]
    app = create_app(engine)
    client = TestClient(app)
    client.cookies.set("ibkr_panel_token", engine.cfg.panel_token)

    # GET 纯只读可用
    r_get = client.get("/api/positions/margin-pct?symbols=ABCD,NOTHELD")
    assert r_get.status_code == 200
    body = r_get.json()
    assert body["ok"] is True and "ABCD" in body["items"] and "NOTHELD" not in body["items"]

    # POST 缺 CSRF 必须被拒 403
    r_no_csrf = client.post("/api/positions/margin-pct/refresh", json={"symbols": ["ABCD"]})
    assert r_no_csrf.status_code == 403

    # 带 CSRF 通过
    tok = client.get("/api/ai/status").json()["csrf_token"]
    r_ok = client.post("/api/positions/margin-pct/refresh", json={"symbols": ["ABCD", "NOTHELD"]}, headers={"X-CSRF-Token": tok})
    assert r_ok.status_code == 200
    assert "NOTHELD" not in r_ok.json()["items"]


NODE_RUNNER = r"""
const fs = require("fs");
let vis = "visible";
let timers = [];
let fetches = [];
let aborted = 0;
global.AbortController = class {
  constructor() { this.signal = { aborted: false }; }
  abort() { this.signal.aborted = true; aborted += 1; }
};
global.setTimeout = (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t; };
global.clearTimeout = (t) => { if (t) t.cleared = true; };
global.document = {
  get visibilityState() { return vis; },
  querySelector: (sel) => sel.includes("ibkr-csrf") ? { getAttribute: () => "tok-1" } : null,
  addEventListener() {},
};
global.window = global;
global.fetch = (url, opts) => {
  fetches.push({ url, method: (opts && opts.method) || "GET", csrf: opts && opts.headers && opts.headers["X-CSRF-Token"] });
  if (url.includes("/refresh")) {
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        ok: true, ready: true, pending: [],
        items: {
          LONG1: { status: "ok", buy_margin_pct: 25, sell_margin_pct: null, buy_delta_kind: "open", sell_delta_kind: "reduce", short_restricted: false, updated_at: "12:00:00" },
          HTB1: { status: "ok", buy_margin_pct: 50, sell_margin_pct: null, buy_delta_kind: "open", sell_delta_kind: "unknown", short_restricted: true, updated_at: "12:00:00" },
        },
      }),
    });
  }
  return Promise.resolve({
    ok: true,
    json: () => Promise.resolve({ ok: true, ready: true, pending: ["LONG1", "HTB1"], next_refresh_sec: 300, items: {} }),
  });
};
require(process.argv[1]);
const M = global.DeskMargin;
let rerenders = 0;
const pos = [
  { symbol: "LONG1", sec_type: "STK", qty: 100 },
  { symbol: "HTB1", sec_type: "STK", qty: 100 },
  { symbol: "OPT1", sec_type: "OPT", qty: 1 },
];
M.onOpen(() => pos, () => { rerenders += 1; });
setImmediate(() => setImmediate(() => {
  const col = M.colDef({});
  const out = {
    title: col.t,
    longText: M.formatCell(pos[0]).text,
    htbText: M.formatCell(pos[1]).text,
    optText: M.formatCell(pos[2]).text,
    longSort: col.sort(pos[0]),
    optSort: col.sort(pos[2]),
    rerenders,
    fetches,
  };
  M.onClose();
  out.abortedAfterClose = aborted;
  console.log(JSON.stringify(out));
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node")
def test_desk_margin_frontend_vm_rendering_sorting_and_abort():
    res = subprocess.run(
        ["node", "-e", NODE_RUNNER, str(WEB / "static" / "desk-margin.js")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["title"] == "保证金"
    assert data["longText"] == "25% / 减仓"
    assert data["htbText"] == "50% / 禁空"
    assert data["optText"] == "--"
    assert data["longSort"] == 25 and data["optSort"] is None
    assert data["rerenders"] >= 1
    assert any(f["method"] == "GET" for f in data["fetches"])
    assert any(f["method"] == "POST" and f["csrf"] == "tok-1" for f in data["fetches"])
    assert data["abortedAfterClose"] >= 1


def test_large_portfolio_over_60_symbols_omits_param_and_covers_tail(engine, fake):
    """F8：65 只持仓正股通过路由全集返回（覆盖第 61–65 只），且 desk-margin.js 超 60 只自动省略 symbols 参数。"""
    fake._positions = [
        Position(symbol=f"BIG{i:02d}", con_id=1000 + i, qty=10, avg_cost=100.0, market_price=100.0, sec_type="STK")
        for i in range(65)
    ]
    app = create_app(engine)
    client = TestClient(app)
    client.cookies.set("ibkr_panel_token", engine.cfg.panel_token)

    r_all = client.get("/api/positions/margin-pct")
    assert r_all.status_code == 200
    items = r_all.json()["items"]
    assert len(items) == 65 and "BIG64" in items and "BIG60" in items

    if shutil.which("node"):
        runner = r"""
let fetches = [];
global.setTimeout = () => ({});
global.clearTimeout = () => {};
global.document = { visibilityState: "visible", querySelector: () => ({ getAttribute: () => "t" }), addEventListener() {} };
global.window = global;
global.fetch = (url, opts) => {
  fetches.push({ url, method: (opts && opts.method) || "GET", body: opts && opts.body });
  return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, ready: true, pending: Array.from({ length: 65 }, (_, i) => "BIG" + String(i).padStart(2, "0")), items: {} }) });
};
require(process.argv[1]);
const pos = Array.from({ length: 65 }, (_, i) => ({ symbol: "BIG" + String(i).padStart(2, "0"), sec_type: "STK", qty: 10 }));
global.DeskMargin.onOpen(() => pos, () => {});
setImmediate(() => setImmediate(() => { console.log(JSON.stringify(fetches)); }));
"""
        res = subprocess.run(
            ["node", "-e", runner, str(WEB / "static" / "desk-margin.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert res.returncode == 0, res.stderr
        fetches = json.loads(res.stdout.strip().splitlines()[-1])
        assert fetches[0]["url"] == "/api/positions/margin-pct"
        assert fetches[1]["method"] == "POST" and fetches[1]["body"] == "{}"
