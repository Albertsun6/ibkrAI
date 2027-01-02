"""截止碰上停盘，实际截止提前几秒。期望的时刻都是按交易时段手写的，不从被测代码里抄；日期、价格是编的。"""

import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from test_auto_trade_monitor import stage

from ibkr_engine.clock import FrozenClock
from ibkr_engine.db import init_db
from ibkr_engine.grid import auto_trade
from ibkr_engine.grid.auto_trade import PlanError, latest
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.us_session import session_status
from ibkr_engine.web.app import create_app

ET = ZoneInfo("America/New_York")
MATH = Path(auto_trade.__file__).parents[1] / "web/static/auto-trade-math.js"


def et(*parts):
    return int(datetime(*parts, tzinfo=ET).timestamp())


def body(start, end, symbol="ABCD", **more):
    return {"symbol": symbol, "start": start, "end": end, "low": 100, "high": 104, "strategy": "1", "shares": 300, "dev": 0.4,
            "stop_low": 98, "stop_high": 106, "live": True, **more}  # fmt: skip


def save(conn, tmp, item, **more):
    return auto_trade.save(conn, tmp, datetime.fromtimestamp(item["start"] - 10, UTC), item, paper=True, **more)


# 开始、下一次停盘
DAYS = {
    "冬令时": ("ABCD", et(2026, 1, 6, 18, 0), int(datetime(2026, 1, 7, 1, 0, tzinfo=UTC).timestamp())),
    "夏令时": ("ABCD", et(2026, 7, 7, 18, 0), int(datetime(2026, 7, 8, 0, 0, tzinfo=UTC).timestamp())),
    "周五": ("ABCD", et(2026, 1, 9, 18, 0), et(2026, 1, 9, 20, 0)),
    "休市日前": ("ABCD", et(2026, 7, 2, 18, 0), et(2026, 7, 2, 20, 0)),
    "提前收盘日": ("ABCD", et(2026, 11, 27, 10, 0), et(2026, 11, 27, 13, 0)),
    "跨午夜": ("ABCD", et(2026, 1, 6, 22, 0), et(2026, 1, 7, 20, 0)),
    "换夏令时那晚": ("ABCD", et(2026, 3, 8, 21, 30), et(2026, 3, 9, 20, 0)),
    "MNQ 冬": ("MNQ", et(2026, 1, 6, 15, 0), int(datetime(2026, 1, 6, 22, 0, tzinfo=UTC).timestamp())),
    "MNQ 夏": ("MNQ", et(2026, 7, 7, 15, 0), int(datetime(2026, 7, 7, 21, 0, tzinfo=UTC).timestamp())),
    "MNQ 跨午夜": ("MNQ", et(2026, 1, 6, 23, 0), et(2026, 1, 7, 17, 0)),
}


@pytest.mark.parametrize("day", DAYS)
def test_end_is_moved_before_the_stop(tmp_path, day):
    symbol, start, stop = DAYS[day]
    conn = init_db(tmp_path / "engine.db")
    price = {"low": 25000, "high": 25100, "dev": 12, "stop_low": 24960, "stop_high": 25140, "shares": 3} if symbol == "MNQ" else {}
    for lead in (30, 60, 120):
        for end, want in [
            (stop - lead - 1, stop - lead - 1), (stop - lead, stop - lead), (stop - lead + 1, stop - lead),
            (stop, stop - lead), (stop + 60, stop - lead), (min(stop + 5400, start + 86400), stop - lead),
        ]:  # fmt: skip
            pid = save(conn, tmp_path, body(start, end, symbol, **price), lead=lead)
            got = next(p for p in latest(conn) if p["plan_id"] == pid)["end_ts"]
            assert got == want, (lead, end - stop)


def test_changing_the_symbol_counts_the_end_again(tmp_path):
    """待开的股票改成 MNQ，截止没动：离 MNQ 停盘只有 10 秒，也要提前。"""
    start, stop = et(2026, 1, 6, 15, 0), et(2026, 1, 6, 17, 0)
    conn = init_db(tmp_path / "engine.db")
    pid = save(conn, tmp_path, body(start, stop - 10, live=False))
    assert latest(conn)[0]["end_ts"] == stop - 10
    price = {"low": 25000, "high": 25100, "dev": 12, "stop_low": 24960, "stop_high": 25140, "shares": 3}
    save(conn, tmp_path, body(start, stop - 10, "MNQ", live=False, plan_id=pid, **price))
    assert latest(conn)[0]["end_ts"] == stop - 30


def test_far_from_a_stop_nothing_changes(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    save(conn, tmp_path, body(et(2026, 1, 6, 10, 0), et(2026, 1, 6, 12, 0)))
    assert latest(conn)[0]["end_ts"] == et(2026, 1, 6, 12, 0)


@pytest.mark.parametrize("symbol", ["ABCD", "MNQ"])
def test_no_stop_is_missed(symbol):
    """三周里逐分钟看一遍时段表，和算出来的停盘/日切点对上。包括感恩节、提前收盘和周末。"""
    at, stops, was = datetime(2026, 11, 15, 12, 0, tzinfo=ET), [], True
    begin = int(at.timestamp())
    for m in range(21 * 1440):
        t = datetime.fromtimestamp(begin + m * 60, UTC)
        local = t.astimezone(ET)
        if symbol == "MNQ":
            s = session_status(t, for_orders=True)
            now = local.hour == 17 or local.weekday() == 5 or (local.weekday() == 4 and local.hour > 17) or (local.weekday() == 6 and local.hour < 18) or s["kind"] == "holiday"
        else:
            s = session_status(t)
            now = s["closed"] or (auto_trade.is_early_close(local.date()) and 13 <= local.hour < 20)
            rollover = local.hour == 20 and local.minute == 0 and auto_trade.is_us_equity_session(local.date()) and not auto_trade.is_early_close(local.date())
            if rollover and not was:
                stops.append(begin + m * 60)
            elif now and not was:
                stops.append(begin + m * 60)
            was = now
            continue
        if now and not was:
            stops.append(begin + m * 60)
        was = now
    got, ts = [], begin
    while (ts := auto_trade.next_stop(symbol, ts)) < begin + 21 * 86400:
        got.append(ts)
    assert got == stops and len(got) > 12
    if symbol == "ABCD":
        # 提前收盘后的行情虽仍有晚市，网格保护不延至 17 点。
        assert et(2026, 11, 27, 13, 0) in got
        assert et(2026, 11, 27, 17, 0) not in got


@pytest.mark.parametrize(("before", "ok"), [(31, True), (30, False), (1, False)])
@pytest.mark.parametrize("live", [True, False])
def test_too_late_to_start(tmp_path, before, ok, live):
    stop = et(2026, 1, 6, 20, 0)
    conn = init_db(tmp_path / "engine.db")
    if ok:
        save(conn, tmp_path, body(stop - before, stop + 3600, live=live))
        assert latest(conn)[0]["end_ts"] == stop - 30
        return
    with pytest.raises(PlanError, match="香港时间 09:00 停盘"):
        save(conn, tmp_path, body(stop - before, stop + 3600, live=live))
    assert latest(conn) == []


def test_starting_inside_a_stop_is_still_refused(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    with pytest.raises(PlanError, match="不开放"):
        save(conn, tmp_path, body(et(2027, 1, 1, 10, 0), et(2027, 1, 1, 12, 0)))
    with pytest.raises(PlanError, match="不开放"):
        save(conn, tmp_path, body(et(2026, 11, 27, 14, 0), et(2026, 11, 27, 15, 0)))


def test_24x7_weekend_and_early_session_are_allowed(tmp_path):
    conn = init_db(tmp_path / "engine.db")
    pid_sat = save(conn, tmp_path, body(et(2027, 1, 2, 2, 10), et(2027, 1, 2, 4, 10)))
    pid_early = save(conn, tmp_path, body(et(2026, 1, 6, 20, 10), et(2026, 1, 6, 22, 10)))
    got = {p["plan_id"]: p for p in latest(conn)}
    assert pid_sat in got and pid_early in got
    assert auto_trade.next_stop("ABCD", et(2027, 1, 17, 22, 0)) == et(2027, 1, 18, 4, 0)  # 周一假日 04:00 ET 停盘


def test_one_minute_past_the_stop_no_longer_slips_through():
    """以前每 5 分钟抽查一次，19:58:20 开始、20:01 截止查不出来。"""
    assert auto_trade.session_error({"symbol": "ABCD", "start_ts": et(2026, 1, 6, 19, 58, 20), "end_ts": et(2026, 1, 6, 20, 1)})


def test_editing_a_running_one(tmp_path):
    """盘中改截止走同一个算法；没动截止的，设置后来改过也不跟着变。"""
    start, stop = et(2026, 1, 6, 18, 0), et(2026, 1, 6, 20, 0)
    conn = init_db(tmp_path / "engine.db")
    pid = save(conn, tmp_path, body(start, stop))
    edit = lambda end, at=start + 600, lead=30, **o: auto_trade.edited(conn, datetime.fromtimestamp(at, UTC), {**body(start, end), "plan_id": pid, **o}, lead=lead)[1]  # noqa: E731
    assert edit(stop - 30, shares=60, lead=120)["end_ts"] == stop - 30
    assert edit(stop - 1800)["end_ts"] == stop - 1800
    assert edit(stop + 7200, lead=120)["end_ts"] == stop - 120
    with pytest.raises(PlanError, match="还没改"):
        edit(stop + 7200)
    with pytest.raises(PlanError, match="快停盘"):
        edit(stop + 7200, at=stop - 100, lead=60)


def test_what_was_confirmed_is_what_is_saved(engine, monkeypatch):
    """页面按接口给的停盘时刻算好、给用户看过再交上来；和这边算的不一样就不收。"""
    start, stop = et(2026, 1, 6, 18, 0), et(2026, 1, 6, 20, 0)
    engine.clock = FrozenClock(datetime.fromtimestamp(start, UTC))
    monkeypatch.setattr(engine, "desk_quotes", lambda extra_symbols=None: {"rows": [{"symbol": "ABCD", "last": 102.0, "price_source": "session", "stale": False}]})
    client, headers = TestClient(create_app(engine)), {"X-CSRF-Token": panel_csrf_token(engine)}
    send = lambda end: client.post("/api/auto-trade/plans", json=body(start, end, live=False, now=True), headers=headers)  # noqa: E731
    page = client.get("/api/auto-trade/plans").json()
    assert page["stops"][""][:2] == [stop, stop + 86400] and page["stops"]["MNQ"][0] == et(2026, 1, 7, 17, 0)
    old = send(stop)  # 没算过就交上来的旧页面
    assert old.status_code == 400 and "刷新页面" in old.json()["error"] and latest(engine.store.conn) == []
    assert send(stop - 30).status_code == 200 and latest(engine.store.conn)[0]["end_ts"] == stop - 30
    auto_trade.save_settings(engine.store, {**auto_trade.DEFAULT_SETTINGS, "lead": 60})
    assert send(stop - 30).status_code == 400  # 设置在别处改过
    assert latest(engine.store.conn)[0]["end_ts"] == stop - 30  # 已存的不变
    assert send(stop - 60).status_code == 200


def test_page_and_server_get_the_same_answer():
    node = shutil.which("node")
    if not node:
        pytest.skip("本机没有 node")
    rows = [
        (symbol, start, end, lead, was)
        for symbol, start, stop in DAYS.values() for lead in (30, 60, 120)
        for end in (stop - lead - 1, stop - lead, stop - lead + 1, stop, stop + 60) for was in (0, end)
    ]  # fmt: skip
    data = [{"stops": {"MNQ" if s == "MNQ" else "": [auto_trade.next_stop(s, a)]}, "settings": {"lead": n}} for s, a, _, n, _ in rows]
    code = f"require({json.dumps(str(MATH))}); const R = {json.dumps(rows)}, D = {json.dumps(data)}; console.log(JSON.stringify(R.map((r, i) => AutoTradeMath.cut(D[i], r[0], r[1], r[2], r[4]).end)))"
    out = json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout)
    assert out == [auto_trade.cut(*r) for r in rows]


FORM = """
  const min = Math.floor(now / 60) * 60, stop = min + 3600;
  await open({}, {});
  const data = ctx.data(); data.stops = { "": [stop], MNQ: [] }; data.settings.lead = 30;
  ctx.priceNow = () => 102; ctx.lastOf = () => 102;
  const sent = []; routes["/api/auto-trade/plans"] = (u, o) => { if (o) sent.push(o.json); return { ok: false, error: "x" }; };
  const go = async (end) => { dialog = null;
    w.AutoTradeForm.openPlan(ctx, null, { symbol: "ABCD", low: 100, high: 104, shares: 300, start_ts: min, end_ts: end, live: true });
    Object.assign(el("at-high"), { value: "104" }); el("at-low").value = "100"; el("at-shares").value = "300"; el("at-strategy").value = "1";
    w.AutoTradeForm.onClick({ target: { hasAttribute: () => false } }, (n) => n === "save" ? "1" : null);
    if (!dialog) return { err: el("at-err").textContent };
    dialog.onOk(); await wait(); return { html: dialog.bodyHtml.replace(/<[^>]+>/g, " ").replace(/\\s+/g, " "), end: sent[sent.length - 1].end }; };
  out.at = [ctx.clock(stop), ctx.clock(stop - 30, true), ctx.clock(stop - 600)]; out.stop = stop;
  out.on = await go(stop); out.past = await go(stop + 5400); out.off = await go(stop - 600);
  data.stops[""] = [now + 20]; out.late = await go(stop)"""


def test_confirm_box_says_when_it_starts_closing():
    out = stage(FORM)
    stop, cut, early = out["at"]
    for k in ("on", "past"):
        assert f"停盘 {stop}，{cut} 开始平仓" in out[k]["html"] and f"~ {cut}" in out[k]["html"]
        assert out[k]["end"] == out["stop"] - 30  # 交上去的就是写着的那个
    assert "停盘" not in out["off"]["html"] and f"~ {early} " in out["off"]["html"] and out["off"]["end"] == out["stop"] - 600
    assert "停盘" in out["late"]["err"] and "现在不能开始" in out["late"]["err"]


def test_edit_box_shows_the_real_end():
    """盘中改截止：改过头的写成提前后的时刻；已经是最晚的，说清为什么没得改。"""
    out = stage("""
      const min = Math.floor(now / 60) * 60, stop = min + 3600, box = {};
      const go = async (end, typed) => {
        await open({ start_ts: min - 600, end_ts: end }, {});
        Object.assign(ctx.data(), { stops: { "": [stop], MNQ: [] } }); ctx.data().settings.lead = 30;
        dialog = null; w.AutoTradeRun.onClick({ target: { closest: (s) => s === "[data-atr-edit]" ? { getAttribute: () => "p1" } : null } });
        const v = { high: "104", low: "100", stop_high: "106", stop_low: "98", shares: "300", end: typed || ctx.clock(end, end % 60 !== 0) };
        Object.keys(v).forEach((k) => { el("ate-" + k).value = v[k]; });
        const error = dialog.check(); if (error) return { error };
        const calls = []; routes["/api/auto-trade/paper"] = (u, o) => { if (o) calls.push(o.json); return { ok: true, paper, runs: {} }; };
        dialog.onOk(); await wait(); return { error, end: calls[0].end }; };
      out.stop = stop; out.names = [ctx.clock(stop), ctx.clock(stop - 30, true)];
      out.over = await go(stop - 1800, ctx.clock(stop)); out.same = await go(stop - 30, ctx.clock(stop)); out.none = await go(stop - 30)""")
    stop, cut = out["names"]
    assert out["over"] == {"error": "", "end": out["stop"] - 30}
    assert out["same"]["error"] == f"停盘 {stop}，最晚就是 {cut}" and out["none"]["error"] == "还没改"


def test_monitor_page_says_what_is_left():
    text = "停盘了，还剩 100 股没平，止损已经撤了"
    out = stage(f"""
      await open({{ state: "已结束", end_ts: now - 60 }}, {{ doing: "平仓中", why: "{text}", halt: "{text}", left: "还剩 100 股没平，止损已经撤了" }}); out.on = text("at-run");
      await open({{ state: "已结束", end_ts: now - 60 }}, {{ doing: "平仓中", left: "还剩 100 股没平，止损已经撤了" }}, {{ running: false }}); out.off = text("at-run")""")
    assert text in out["on"]
    assert "还剩 100 股没平，止损已经撤了" in out["off"] and "止损还在" not in out["off"]
