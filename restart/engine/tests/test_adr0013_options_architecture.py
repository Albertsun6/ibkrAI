"""ADR-0013 全栈可证伪回归门禁（6 大门禁）：
1. 限流记账分离（退订/心跳不占分钟新开预算）、抖动保护、skip_snapshots/告警自动恢复与 readonly-321 隔离
2. ATM 向外成对发射、并发 95 线原子账本与 101 满线修复（无 NameError 且 _mkt_line_cap 300s/2104 自动复位）
3. 合约身份 conId 隔离、contractDetailsEnd 完整性与单到期日真值目录过滤幽灵行权价
4. -1 哨兵清旧盘口、早退、TICK_CLOSE/model_px/tickType=83/迟到 OI 与 10090 非终止部分权限
5. 高低点选权 range-pricer 独立批量通道（零抢占前台 UI 期权池、复用重合腿、单边减半开流）
6. 只读 WS option_chain 视口差分流、多标签页单主租约与前端无盘口不预填限价安全门（Node VM）
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.pacing import RequestMonitor
from ibkr_engine.web.ws_panel import PanelWsDeps, PanelWsHub

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


class _RecSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def args_for(self, name: str) -> list[tuple]:
        return [a for n, a in self.calls if n == name]


def _connected(cfg) -> tuple[IbapiBroker, _RecSession]:
    sess = _RecSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    broker._mark_connected(now=1000.0)
    return broker, sess


def test_gate1_pacer_separates_cancel_auto_recovers_and_isolates_readonly_321():
    mon = RequestMonitor(per_sec=40.0, per_min=120.0)
    t0 = 10_000.0

    # 60 reqMktData + 60 cancelMktData + 20 reqCurrentTime：仅 60 条新开行情，绝不触发 120/min 拦截
    for batch in range(3):
        base = t0 + batch * 1.2
        for i in range(20):
            assert mon.admit("reqMktData", now=base + i * 0.01) is True
        for i in range(20):
            assert mon.admit("cancelMktData", now=base + 0.3 + i * 0.01) is True
    for i in range(20):
        assert mon.admit("reqCurrentTime", now=t0 + 5.0 + i * 0.01) is True
    snap0 = mon.snapshot(now=t0 + 6.0)
    assert snap0["market_reqs_last_minute"] == 60
    assert snap0["msgs_last_minute"] == 140
    assert snap0["skip_snapshots"] is False

    # 再发 60 条 reqMktData 满 120 后第 121 条被拒并置 skip_snapshots=True
    for batch in range(3):
        base = t0 + 7.0 + batch * 1.2
        for i in range(20):
            assert mon.admit("reqMktData", now=base + i * 0.01) is True
    assert mon.admit("reqMktData", now=t0 + 12.0) is False
    assert mon.snapshot(now=t0 + 12.1)["skip_snapshots"] is True
    assert any(a["key"] == "pacer_per_min" for a in mon.snapshot(now=t0 + 12.1)["alarms"])

    # 推进假时钟 >60s：窗口自然清空，skip_snapshots 与 pacer_per_min 告警自动复位！
    snap_after = mon.snapshot(now=t0 + 80.0)
    assert snap_after["market_reqs_last_minute"] == 0
    assert snap_after["skip_snapshots"] is False
    assert not any(a["key"] == "pacer_per_min" for a in snap_after["alarms"])

    # 跨小时 3 次 readonly-321 (kind="hint") 绝不触发 30s 退避
    mon.note_error(321, key="readonly-321", message="readonly", now=t0 + 100.0, kind="hint")
    mon.note_error(321, key="readonly-321", message="readonly", now=t0 + 3700.0, kind="hint")
    mon.note_error(321, key="readonly-321", message="readonly", now=t0 + 7300.0, kind="hint")
    assert mon.backoff_until == 0.0
    assert mon.admit("reqMktData", now=t0 + 7301.0) is True

    # 60s 内 3 次真实 100 才触发 30s 退避，过 30s 后自动恢复
    for i in range(3):
        mon.note_error(100, key="err-100", message="pacing", now=t0 + 8000.0 + i)
    assert mon.backoff_until >= t0 + 8032.0
    assert mon.admit("reqMktData", now=t0 + 8010.0) is False
    assert mon.admit("reqMktData", now=t0 + 8035.0) is True


def test_gate2_atm_outward_atomic_95_line_ledger_and_101_cap_recovery(cfg):
    broker, sess = _connected(cfg)
    # 预先占满 91 条股票线，仅余 4 条可用线（95 - 91 = 4）
    with broker._lock:
        for i in range(91):
            broker._req_symbols[5000 + i] = f"S{i}"

    strikes = [43.5, 44.0, 44.5, 45.0, 45.5, 46.0, 46.5, 47.0, 47.5, 48.0]
    res = broker.option_chain_quotes(
        "CRWV",
        "20261211",
        strikes,
        timeout=0.02,
        one_shot=True,
        max_strikes=10,
        ref_price=46.33,
    )
    sent_mkt = sess.args_for("reqMktData")
    assert len(sent_mkt) == 4
    # 必须优先发射距 46.33 最近的 46.5 (C/P) 与 46.0 (C/P)，绝不是低价翼部 43.5/44.0！
    sent_legs = [(round(float(args[1].strike), 2), str(args[1].right)) for args in sent_mkt]
    assert sent_legs == [(46.5, "C"), (46.5, "P"), (46.0, "C"), (46.0, "P")]
    rows_by_st = {r["strike"]: r for r in res["rows"]}
    assert rows_by_st[43.5]["call"]["quote_status"] == "throttled"
    assert rows_by_st[48.0]["put"]["quote_status"] == "throttled"

    # 双线程并发争抢最后 4 条线：登记峰值绝不超过 95
    peak_lines = [0]
    orig_send = broker._send

    def _spy_send(method: str, *args, **kwargs):
        with broker._lock:
            peak_lines[0] = max(peak_lines[0], broker._used_market_lines_locked())
        return orig_send(method, *args, **kwargs)

    broker._send = _spy_send  # type: ignore[method-assign]
    barrier = threading.Barrier(2)

    def _worker(exp: str):
        barrier.wait()
        broker.option_chain_quotes("CRWV", exp, [46.0, 46.5, 47.0], timeout=0.04, one_shot=True, ref_price=46.5)

    t1 = threading.Thread(target=_worker, args=("20261211",))
    t2 = threading.Thread(target=_worker, args=("20261218",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert peak_lines[0] <= 95

    # 验证 101 满线分支无 NameError 且按全池总占线设上限、2104/300s 自动复位
    with broker._lock:
        broker._req_symbols.clear()
        broker._picks_owned["NVDA"] = 6001
        broker._req_symbols[6001] = "NVDA"
        broker._opt_pool_by_req[6002] = (46.5, "C")
        broker._opt_pool_by_leg[(46.5, "C")] = 6002
        broker._opt_pool_quotes[(46.5, "C")] = {}
    broker.on_ib_error(6002, 101, "Max number of tickers has been reached")
    assert 6002 not in broker._opt_pool_by_req
    broker.on_ib_error(6001, 101, "Max number of tickers has been reached")
    assert broker._mkt_line_cap == 0
    # 300s 过期自动复位为 95
    with broker._lock:
        broker._mkt_line_cap_ts = time.monotonic() - 301.0
        assert broker._effective_mkt_line_cap_locked() == 95
    # 2104 农场恢复也立即复位
    with broker._lock:
        broker._mkt_line_cap = 40
    broker.on_ib_error(-1, 2104, "Market data farm connection is OK:usopt")
    assert broker._mkt_line_cap is None


def test_gate3_conid_isolation_contract_details_end_and_expiry_catalog(cfg):
    broker, sess = _connected(cfg)

    # 1) 链池中 (46.5, C) 存的是 conId=111 的报价；调用方显式查 con_id=222 绝不能串台返回 111 的报价
    with broker._lock:
        broker._opt_pool_key = ("CRWV", "20261211")
        broker._opt_pool_by_leg[(46.5, "C")] = 7001
        broker._opt_pool_by_req[7001] = (46.5, "C")
        broker._opt_pool_quotes[(46.5, "C")] = {"con_id": 111, "bid": 3.10, "ask": 3.30}

    q222 = broker.option_single_quote("CRWV", "20261211", 46.5, "C", con_id=222, timeout=0.02, one_shot=False)
    assert q222["source"] == "single_pool"
    assert q222["quote"].get("bid") is None
    assert q222["quote"].get("con_id") == 222

    # 2) resolve_option_contract 仅收到 1 条 contractDetails 但未收到 End 即超时：绝不写入 1h 正缓存
    orig_send = broker._send

    def _send_partial_no_end(method: str, *args, **kwargs):
        ok = orig_send(method, *args, **kwargs)
        if method == "reqContractDetails":
            rid = int(args[0])
            cd = SimpleNamespace(
                contract=SimpleNamespace(
                    conId=111, symbol="CRWV", secType="OPT", primaryExchange="", exchange="SMART",
                    localSymbol="CRWV 261211C00046500", tradingClass="CRWV",
                    lastTradeDateOrContractMonth="20261211", strike=46.5, right="C", multiplier="100", currency="USD",
                ),
                longName="CRWV OPT", minTick=0.01, validExchanges="SMART", marketRuleIds="26",
            )
            broker._chat_contract_row(rid, cd)
            # 故意不调 _chat_contract_end(rid)
        return ok

    broker._send = _send_partial_no_end  # type: ignore[method-assign]
    r_partial = broker.resolve_option_contract("CRWV", "20261211", 46.5, "C", timeout=0.05)
    assert r_partial["ok"] is False
    assert ("CRWV", "20261211", 46.5, "C", 0) not in broker._opt_contract_cache

    # 3) option_expiry_catalog 收到完整 End 后缓存真实行权价并预热 conId，过滤幽灵行权价
    def _send_full_catalog(method: str, *args, **kwargs):
        ok = orig_send(method, *args, **kwargs)
        if method == "reqContractDetails":
            rid = int(args[0])
            for st, cid_c, cid_p in [(45.0, 901, 902), (47.5, 903, 904)]:
                for right, cid in (("C", cid_c), ("P", cid_p)):
                    cd = SimpleNamespace(
                        contract=SimpleNamespace(
                            conId=cid, symbol="CRWV", secType="OPT", primaryExchange="", exchange="SMART",
                            localSymbol=f"CRWV 270115{right}{int(st*1000):08d}", tradingClass="CRWV",
                            lastTradeDateOrContractMonth="20270115", strike=st, right=right, multiplier="100", currency="USD",
                        ),
                        longName="CRWV OPT", minTick=0.05, validExchanges="SMART", marketRuleIds="26",
                    )
                    broker._chat_contract_row(rid, cd)
            broker._chat_contract_end(rid)
        return ok

    broker._send = _send_full_catalog  # type: ignore[method-assign]
    cat = broker.option_expiry_catalog("CRWV", "20270115", timeout=0.5)
    assert cat["verified"] is True
    assert cat["strikes"] == [45.0, 47.5]
    assert cat["contracts"][(45.0, "C")]["con_id"] == 901
    assert ("CRWV", "20270115", 45.0, "C", 0) in broker._opt_contract_cache


def test_gate4_minus1_sentinel_clears_stale_bbo_close_model83_late_oi_and_10090(cfg):
    broker, sess = _connected(cfg)
    dirty_hits: list[int] = []
    broker.set_market_observer(lambda: dirty_hits.append(1))

    with broker._lock:
        broker._opt_pool_key = ("CRWV", "20261211")
        broker._opt_pool_by_req[8001] = (46.5, "C")
        broker._opt_pool_by_leg[(46.5, "C")] = 8001
        broker._opt_pool_quotes[(46.5, "C")] = {}

    # 先注入有效 BBO
    broker._on_opt_pool_tick(8001, 1, 1.20)
    broker._on_opt_pool_tick(8001, 2, 1.30)
    bbo_ts = broker._opt_pool_quotes[(46.5, "C")]["bbo_at"]
    assert broker._opt_leg_status(broker._opt_pool_quotes[(46.5, "C")]) == "ok"

    # 做市商撤盘送 -1.0：必须立即清掉旧 bid，且不刷新 bbo_at！
    broker._on_opt_pool_tick(8001, 1, -1.0)
    broker._on_opt_pool_tick(8001, 2, -1.0)
    broker._on_opt_pool_tick(8001, 9, 1.10)  # TICK_CLOSE
    # 先来 80（延迟 bid 计算），再来 83（延迟模型计算）：83 必须覆盖 80 并保留 optPrice！
    broker._on_opt_pool_greeks(8001, 80, 1.10, 0.45, 0.05, -0.02, 0.03, opt_price=1.05)
    broker._on_opt_pool_greeks(8001, 83, 1.16, 0.50, 0.06, -0.03, 0.04, opt_price=1.15, und_price=46.33)
    # 迟到 OI 到达：更新 oi 并唤醒 dirty，不续鲜 bbo_at
    broker._on_opt_pool_size(8001, 27, 540)
    # 10090 部分无权限：记 partial_perm，不写入终止性 error
    assert broker._opt_pool_error(8001, 10090, "Part of requested market data is not subscribed") is True

    slot = broker._opt_pool_quotes[(46.5, "C")]
    assert "bid" not in slot and "ask" not in slot
    assert slot["close"] == 1.10
    assert slot["model_px"] == 1.15
    assert slot["delta"] == 0.50
    assert slot["oi"] == 540
    assert slot["partial_perm"] is True
    assert "error" not in slot
    assert slot["bbo_at"] == bbo_ts
    assert broker._opt_leg_status(slot) == "no_market"
    assert len(dirty_hits) >= 1

    # 纯 -1/-1 哨兵下 one_shot 应在 <0.5s 内早退，不傻等满 2.2s
    orig_send = broker._send

    def _send_no_quote(method: str, *args, **kwargs):
        ok = orig_send(method, *args, **kwargs)
        if method == "reqMktData":
            rid = int(args[0])
            broker._on_opt_pool_tick(rid, 1, -1.0)
            broker._on_opt_pool_tick(rid, 2, -1.0)
            broker._on_opt_pool_greeks(rid, 13, 1.16, 0.50, 0.05, -0.02, 0.03, opt_price=1.18)
        return ok

    broker._send = _send_no_quote  # type: ignore[method-assign]
    t_start = time.monotonic()
    res = broker.option_chain_quotes("CRWV", "20261211", [46.5], timeout=2.2, one_shot=True, ref_price=46.5)
    elapsed = time.monotonic() - t_start
    assert elapsed < 0.5, f"expected early exit on -1 sentinel, took {elapsed:.2f}s"
    assert res["rows"][0]["call"]["quote_status"] == "no_market"
    assert res["rows"][0]["call"]["model_px"] == 1.18


def test_gate5_range_pricer_isolated_batch_never_steals_ui_pool(cfg):
    broker, sess = _connected(cfg)
    # 前台 UI 持有 CRWV 20261211 期权池
    broker.option_chain_quotes("CRWV", "20261211", [46.0, 46.5], timeout=0.0, owner="tabA_chain_tab", takeover=True, ref_price=46.5)
    with broker._lock:
        broker._opt_pool_quotes[(46.5, "C")].update({"bid": 2.1, "ask": 2.3, "iv": 1.1, "delta": 0.52})
    ui_reqs_before = dict(broker._opt_pool_by_req)

    # 1) 旧路径传 owner="" + takeover=False 查不同到期日：必须返回 owner_conflict，绝不踢掉 tabA
    conflict = broker.option_chain_quotes("CRWV", "20261218", [46.0, 46.5], timeout=0.0, owner="", takeover=False)
    assert conflict["owner_conflict"] is True
    assert broker._opt_pool_owner == "tabA_chain_tab"
    assert broker._opt_pool_by_req == ui_reqs_before

    # 2) 新批量通道只扫 CALL：复用 20261211 的 46.5C，仅新开缺失的 CALL 腿，结束后全部撤订且 UI 池完好
    before_reqs = sess.count("reqMktData")
    bres = broker.option_range_batch_quotes(
        "CRWV",
        [("20261211", 4), ("20261218", 11)],
        {"20261211": [46.0, 46.5], "20261218": [46.0, 46.5]},
        right_filter="CALL",
        spot=46.5,
        timeout_per_exp=0.02,
    )
    assert bres["ok"] is True
    assert bres["reused_legs"] == 1
    assert bres["requested_legs"] == 4
    # 只开了 3 条缺失的 CALL 腿（未开 PUT，未重复开 20261211 46.5C）
    assert sess.count("reqMktData") - before_reqs == 3
    assert broker._opt_batch_by_req == {}
    assert broker._opt_pool_owner == "tabA_chain_tab"
    assert broker._opt_pool_by_req == ui_reqs_before


def test_gate6_ws_option_viewport_diff_and_frontend_no_prefill_safety(cfg):
    broker, sess = _connected(cfg)

    # 1) 同视口不动零 cancel；平移 1 档仅差分开撤差集腿
    broker.option_chain_quotes("CRWV", "20261211", [45.5, 46.0, 46.5, 47.0], timeout=0.0, owner="t1_chain_tab", takeover=True, ref_price=46.5)
    assert sess.count("reqMktData") == 8
    assert sess.count("cancelMktData") == 0
    # 重复同视口：0 新增 0 撤订
    broker.option_chain_quotes("CRWV", "20261211", [45.5, 46.0, 46.5, 47.0], timeout=0.0, owner="t1_chain_tab", takeover=True, ref_price=46.5)
    assert sess.count("reqMktData") == 8
    assert sess.count("cancelMktData") == 0
    # 平移 1 档（退 45.5 C/P，开 47.5 C/P）：仅 2 撤 + 2 开
    broker.option_chain_quotes("CRWV", "20261211", [46.0, 46.5, 47.0, 47.5], timeout=0.0, owner="t1_chain_tab", takeover=True, ref_price=46.5)
    assert sess.count("cancelMktData") == 2
    assert sess.count("reqMktData") == 10

    # 2) PanelWsHub 只读 option_chain 视口同步、推送与 10s 隐藏释放
    clock_box = [100.0]
    vp_calls: list[dict] = []
    rel_calls: list[str] = []
    push_ver = [1]

    deps = PanelWsDeps(
        cfg=SimpleNamespace(panel_auth="token"),
        snapshot=lambda: {"positions": [], "fills": [], "status": {"connected": True}},
        desk_quotes=lambda syms=None, **kw: {"ok": True, "rows": []},
        set_desk_market_data=lambda **kw: {"ok": True},
        set_watchlist_page_active=lambda active, **kw: {"ok": True},
        detail_want=lambda *a, **k: None,
        detail_release=lambda sym="": None,
        build_stock_push=lambda *a, **k: None,
        is_http_detail_watching=lambda _s: False,
        normalize_symbol=lambda s: str(s or "").strip().upper() or None,
        set_option_chain_viewport=lambda **kw: vp_calls.append(kw) or {"ok": True},
        release_option_chain_viewport=lambda owner: rel_calls.append(owner) or {"ok": True},
        build_option_chain_push=lambda **kw: {
            "ok": True,
            "symbol": kw["symbol"],
            "selected_expiry": kw["expiry"] or "20261211",
            "rows": [{"strike": 46.5, "call": {"oi": 540 * push_ver[0]}}],
            "fetched_at": f"t{push_ver[0]}",
        },
    )

    async def _ws_scenario():
        hub = PanelWsHub(deps, clock=lambda: clock_box[0], hidden_hysteresis_sec=0.05, disconnect_debounce_sec=0.05)
        c1 = hub.register_connection(None, tab_id="tab_opt")
        c1.baseline_sent = True
        ok, _ = await hub.handle_client_frame(
            c1,
            json.dumps({
                "type": "sync",
                "seq": 1,
                "visible": True,
                "option_chain": {"symbol": "CRWV", "expiry": "20261211", "center_strike": 46.5, "window": 10, "takeover": True},
            }),
        )
        assert ok is True
        assert vp_calls and vp_calls[-1]["symbol"] == "CRWV"
        assert await hub.pump_once() is True
        frames = []
        while not c1.queue.empty():
            frames.append(c1.queue.get_nowait())
        assert any(f.get("type") == "options" and f["data"]["rows"][0]["call"]["oi"] == 540 for f in frames)

        # 隐藏超时 -> 自动释放 tab_opt_chain_tab 期权视口租约
        await hub.handle_client_frame(c1, json.dumps({"type": "sync", "visible": False}))
        clock_box[0] += 0.1
        await hub.pump_once()
        assert "tab_opt_chain_tab" in rel_calls

    asyncio.run(_ws_scenario())

    # 3) Node VM 前端验证：md_type=0 不误标实时、无盘口显 收/理 参考且点选打开订单票不预填限价
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

let openedSpec = null;
const hostEl = {
  innerHTML: "",
  _ocBound: false,
  listeners: {},
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
  querySelector() { return null; },
};
let optSubCb = null;
const synced = [];
const ctx = {
  console, Date, encodeURIComponent, setTimeout, clearTimeout,
  setInterval() { throw new Error("must not register setInterval"); },
  clearInterval() {},
  _sTab: "期权链",
  DeskPanel: { stockSymbol: () => "CRWV" },
  OrderHub: { openGlobalDrawer: (spec) => { openedSpec = spec; } },
  __PANEL_LIVE: {
    syncView: (p) => { synced.push(p); return true; },
    subscribeOptions: (fn) => { optSubCb = fn; return () => {}; },
    subscribeSnapshot: () => () => {},
  },
  document: {
    readyState: "complete",
    hidden: false,
    contains: () => true,
    activeElement: null,
    getElementById: (id) => (id === "s-info" ? hostEl : null),
    querySelectorAll: () => [],
    querySelector: () => null,
    createElement: () => ({ addEventListener() {}, dataset: {}, attrs: {}, children: [], setAttribute() {}, getAttribute() { return ""; }, appendChild() {} }),
    addEventListener() {},
    removeEventListener() {},
  },
  navigator: {},
  fetch() {
    return Promise.resolve({
      json: () => Promise.resolve({
        ok: true,
        symbol: "CRWV",
        selected_expiry: "20261211",
        underlying_last: 46.33,
        atm_strike: 46.5,
        md_type: 0,
        market_open: false,
        session_label_zh: "期权休市 · 冻结参考",
        expirations: [{ value: "20261211", label: "2026-12-11 (4D)" }],
        rows: [
          {
            strike: 46.5,
            call: { con_id: 9001, close: 1.45, model_px: 1.38, delta: 0.52, iv: 1.16, quote_status: "no_market" },
            put: { con_id: 9002, model_px: 1.22, delta: -0.48, iv: 1.17, quote_status: "no_market" },
          },
        ],
      }),
    });
  },
};
ctx.window = ctx;
ctx.addEventListener = () => {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);

ctx.DeskOptions.renderInto(hostEl, "CRWV");
setTimeout(() => {
  assert(!hostEl.innerHTML.includes("实时期权"), "md_type=0 must not show 实时期权");
  assert(hostEl.innerHTML.includes("期权休市"), "closed session badge missing");
  assert(hostEl.innerHTML.includes("收 1.45"), "close reference missing");
  assert(hostEl.innerHTML.includes("理 1.22"), "model_px reference missing");

  // 模拟点击无盘口 Call Mid 格 -> 传入 OrderHub 时 limitPrice 必须为 undefined 且 noMarketRef=true
  hostEl.listeners.click[0]({
    target: {
      closest: (sel) => sel === "[data-oc-pick]" ? {
        getAttribute: (k) => ({ "data-r": "C", "data-st": "46.5", "data-oc-side": "buy", "data-px": "" }[k] || ""),
      } : null,
    },
  });
  assert(openedSpec && openedSpec.conId === 9001, "missing conId");
  assert.strictEqual(openedSpec.limitPrice, undefined, "no-market ref must NOT prefill limitPrice");
  assert.strictEqual(openedSpec.noMarketRef, true, "missing noMarketRef flag");

  // 模拟 WS 推送迟到 OI 增量更新：表格原位出现 540
  assert(typeof optSubCb === "function", "missing WS options subscription");
  optSubCb({
    ok: true, symbol: "CRWV", selected_expiry: "20261211", underlying_last: 46.33, atm_strike: 46.5,
    md_type: 2, market_open: false, expirations: [{ value: "20261211", label: "2026-12-11 (4D)" }, { value: "20261218", label: "2026-12-18 (11D)" }],
    rows: [{ strike: 46.5, call: { con_id: 9001, close: 1.45, oi: 540, volume: 12, quote_status: "no_market" }, put: {} }],
  });
  assert(hostEl.innerHTML.includes("12/540"), "WS late OI update did not render");

  // 回归 E2E 竞态：点击切换到期日 20261218 处于 500ms 防抖期时，旧到期日 20261211 的 WS 帧绝不能把 state.expiry 写回 20261211
  hostEl.listeners.click[0]({
    target: { closest: (sel) => sel === "[data-oc-exp]" ? { getAttribute: () => "20261218" } : null },
  });
  optSubCb({
    ok: true, symbol: "CRWV", selected_expiry: "20261211", underlying_last: 46.33, atm_strike: 46.5,
    md_type: 2, market_open: false, expirations: [{ value: "20261211", label: "2026-12-11 (4D)" }, { value: "20261218", label: "2026-12-18 (11D)" }],
    rows: [{ strike: 46.5, call: { con_id: 9001, close: 1.45, oi: 999, volume: 12, quote_status: "no_market" }, put: {} }],
  });
  assert(!hostEl.innerHTML.includes("12/999"), "stale WS push during expiry debounce must be ignored");

  // 验证 order-ticket-opt.js 无有效 BBO 时显示参考与手填提示且 中 为 --
  const qb = ctx.IbkrOptionTicket.pricingQuickBarHtml({
    secType: "OPT", optStrike: 46.5, optBid: 0, optAsk: 0, optClose: 1.45, optModelPx: 1.38, optMdType: 2,
  }, (v) => (Number(v) > 0 ? Number(v).toFixed(2) : "--"));
  assert(qb.includes("中 --") && qb.includes("无有效盘口·请手填限价") && qb.includes("昨收 1.45"), "bad quick bar: " + qb);
  console.log("ADR0013_FRONTEND_SAFETY_OK");
}, 25);
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-options.js"), str(STATIC / "order-ticket-opt.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "ADR0013_FRONTEND_SAFETY_OK" in proc.stdout


def test_option_chain_ws_keepalive_and_pool_self_heal(cfg):
    from datetime import datetime, timezone
    from ibkr_engine.engine_order_ticket import build_option_chain_push

    broker, sess = _connected(cfg)
    owner = "tab_keepalive_chain_tab"
    strikes = [91.88, 92.5, 93.13, 93.75]
    broker.option_chain_quotes("SNDK", "20261211", strikes, timeout=0.0, owner=owner, takeover=True)
    assert len(broker._opt_pool_by_req) == 8

    # 1) 活跃 WS 推送读取 option_chain_cached_quotes 必须续期 _opt_pool_touched，避免 60s GC 误杀
    now = time.monotonic()
    broker._opt_pool_touched = now - 55.0
    snap = broker.option_chain_cached_quotes("SNDK", "20261211", strikes, owner=owner)
    assert snap.get("missing_legs") == 0
    assert broker._opt_pool_touched >= now - 1.0
    broker._gc_option_chain_pool(time.monotonic() + 10.0)
    assert len(broker._opt_pool_by_req) == 8, "active WS reader must keep pool alive past 60s"

    # 无活跃读取且空闲超 60s 后，GC 正常释放
    broker._gc_option_chain_pool(broker._opt_pool_touched + 61.0)
    assert len(broker._opt_pool_by_req) == 0

    # 2) 池被清空或正股跨档位移后，build_option_chain_push 自动非阻塞补订（timeout=0.0）
    broker._opt_params_cache["SNDK"] = (
        time.monotonic(),
        {
            "symbol": "SNDK",
            "underlying_con_id": 760250490,
            "expirations": ["20261211"],
            "strikes": strikes,
            "series_by_expiry": {"20261211": {"strikes": strikes}},
            "error": "",
        },
    )
    fake_rt = SimpleNamespace(
        broker=broker,
        clock=SimpleNamespace(now_et=lambda: datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)),
        _book_quote=lambda _s: SimpleNamespace(last=92.88),
    )
    before_reqs = sess.count("reqMktData")
    healed = build_option_chain_push(fake_rt, tab_id="tab_keepalive", symbol="SNDK", expiry="20261211", window=4)
    assert healed is not None and healed["ok"] is True
    assert "_pool_needs_sync" not in healed
    assert sess.count("reqMktData") > before_reqs
    assert len(broker._opt_pool_by_req) == 8


def test_ibkr_option_chain_fixed_grid_itm_and_ws_release_guard():
    ot_css = (STATIC / "order-ticket.css").read_text(encoding="utf-8")
    assert "table-layout: fixed;" in ot_css
    assert ".oc-tbl td.oc-itm" in ot_css
    assert ".oc-tbl tr.oc-spot-below > td" in ot_css

    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

let optSubCb = null;
const releasePosts = [];
const wsSyncs = [];
const els = {
  ".oc-spot": { textContent: "" },
  ".oc-md-main": { textContent: "", className: "" },
  ".oc-md-age": { textContent: "", className: "", hidden: false },
  ".oc-range": { textContent: "" },
  '[data-oc-act="lower"]': { disabled: false, setAttribute() {} },
  '[data-oc-act="upper"]': { disabled: false, setAttribute() {} },
  '[data-oc-act="refresh"]': { textContent: "" },
  ".oc-tbl tbody": { _patched: 0 },
};
let mounted = false;
const hostEl = {
  innerHTML: "",
  _ocBound: false,
  listeners: {},
  addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
  querySelector(sel) { return mounted ? (els[sel] || null) : null; },
  querySelectorAll() { return []; },
};
const ctx = {
  console, Date, setTimeout, clearTimeout, encodeURIComponent,
  _sTab: "期权链",
  DeskCore: {
    esc: (s) => String(s == null ? "" : s),
    patchTableBody(tb, html) { tb._patched += 1; tb._last = html; return true; },
    bindTableInteraction() {},
  },
  __PANEL_LIVE: {
    syncView(v) { wsSyncs.push(v); return true; },
    subscribeOptions(fn) { optSubCb = fn; },
  },
  document: { activeElement: null, getElementById: () => hostEl, querySelectorAll: () => [] },
  navigator: { sendBeacon(url) { releasePosts.push(String(url)); return true; } },
  Blob: function (p) { this.p = p; },
  fetch(url) {
    if (String(url).includes("/api/options/chain/release")) {
      releasePosts.push(String(url));
      return Promise.resolve({ json: () => Promise.resolve({ ok: true }) });
    }
    return Promise.resolve({
      json: () => Promise.resolve({
        ok: true, symbol: "SNDK", selected_expiry: "20261211", underlying_last: 92.88, atm_strike: 93.13,
        md_type: 1, market_open: true, quote_at: new Date().toISOString(),
        expirations: [{ value: "20261211", label: "2026-12-11 (1D)" }],
        rows: [
          { strike: 90.63, call: { bid: 3.1, ask: 3.2, mid: 3.15, iv: 1.5, delta: 0.72, volume: 120, oi: 1229 }, put: { bid: 0.9, ask: 1.0, mid: 0.95, iv: 1.5, delta: -0.28, volume: 30, oi: 400 } },
          { strike: 92.5, call: { bid: 1.8, ask: 1.9, mid: 1.85, iv: 1.49, delta: 0.56, volume: 221, oi: 4899 }, put: { bid: 1.4, ask: 1.5, mid: 1.45, iv: 1.49, delta: -0.44, volume: 77, oi: 568 } },
          { strike: 93.13, call: { bid: 1.4, ask: 1.5, mid: 1.45, iv: 1.48, delta: 0.49, volume: 50, oi: 900 }, put: { bid: 1.7, ask: 1.8, mid: 1.75, iv: 1.48, delta: -0.51, volume: 60, oi: 800 } },
          { strike: 95, call: { bid: 0.7, ask: 0.8, mid: 0.75, iv: 1.47, delta: 0.31, volume: 10, oi: 300 }, put: { bid: 2.9, ask: 3.0, mid: 2.95, iv: 1.47, delta: -0.69, volume: 12, oi: 540 } },
        ],
      }),
    });
  },
};
ctx.window = ctx;
ctx.addEventListener = () => {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

ctx.DeskOptions.renderInto(hostEl, "SNDK");
setTimeout(() => {
  assert(hostEl.innerHTML.includes("<colgroup>"), "missing fixed colgroup");
  assert.strictEqual((hostEl.innerHTML.match(/<col style=/g) || []).length, 15, "must have 15 fixed columns");
  assert(hostEl.innerHTML.includes("oc-itm"), "missing IBKR ITM quadrant shading");
  assert(hostEl.innerHTML.includes("oc-spot-below"), "missing IBKR spot price divider line");
  assert(hostEl.innerHTML.includes(">92.50<") && hostEl.innerHTML.includes(">95.00<"), "strikes must align to uniform 2 decimals");

  // 走 patchTableBody 快路径：WS 推送必须同步刷新顶栏状态胶囊与快照时间
  mounted = true;
  const staleIso = new Date(Date.now() - 25000).toISOString();
  optSubCb({
    ok: true, symbol: "SNDK", selected_expiry: "20261211", underlying_last: 94.1, atm_strike: 93.13,
    md_type: 3, market_open: true, quote_at: staleIso,
    expirations: [{ value: "20261211", label: "2026-12-11 (1D)" }],
    rows: [{ strike: 93.13, call: { bid: 2.1, ask: 2.2, mid: 2.15 }, put: { bid: 1.1, ask: 1.2, mid: 1.15 } }],
  });
  assert.strictEqual(els[".oc-tbl tbody"]._patched, 1, "should use patchTableBody fast path");
  assert.strictEqual(els[".oc-md-main"].textContent, "延时行情", "fast path must refresh md badge");
  assert(els[".oc-md-age"].textContent.includes("已过"), "fast path must refresh snapshot age");

  // 应用内 releaseIfOwned：WS syncView 成功时不发异步 HTTP release 避免竞态误杀
  ctx.DeskOptions.releaseIfOwned();
  assert.strictEqual(releasePosts.length, 0, "in-SPA releaseIfOwned should rely on ordered WS syncView");
  assert.strictEqual(wsSyncs[wsSyncs.length - 1].option_chain, null);
  console.log("IBKR_OPTION_CHAIN_GRID_OK");
}, 25);
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-options.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "IBKR_OPTION_CHAIN_GRID_OK" in proc.stdout
