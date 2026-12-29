"""ADR-0012 全栈回归测试：
1. IB Gateway 10.53.1b 适配（40/s 混流硬限流、2157/502/10106 分类与磁盘自愈、client_ver=226、AES 24h 负缓存、60s 对账与 2s 去重）
2. 期权零轮询与 one_shot 10 档按需快拍（兼容旧 16 档契约 + 5min 合约负缓存 + desk-options/order-ticket Node VM）
3. 只读面板 WebSocket `/api/ws/panel`（ADR-0002 只读隔离、CSWSH Origin+Auth、入站白名单与帧限、3s gen 防抖、10s 后台迟滞、O(0) 空转、fills_omitted 与 HTTP beacon 保护 + panel-live.js VM）
"""

from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import time
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from ibkr_engine.api_health import ApiHealthTracker
from ibkr_engine.config import load_config
from ibkr_engine.constants import TAILSCALE_USER_LOGIN_HEADER
from ibkr_engine.ib.detail_feed import BACKOFF_NO_SEC_DEF_PERSIST_SEC, DetailFeed
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.pacing import RequestMonitor
from ibkr_engine.ib.protocol import ContractSpec
from ibkr_engine.web.app import create_app
from ibkr_engine.web.ws_panel import (
    INBOUND_WINDOW_SEC,
    MAX_INBOUND_PER_WINDOW,
    MAX_WS_FRAME_BYTES,
    PanelWsDeps,
    PanelWsHub,
    register_ws_panel_routes,
)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ibkr_engine"
WEB = SRC / "web"
STATIC = WEB / "static"


class _RecSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def __getattr__(self, name: str):
        def _record(*args, **kwargs):
            self.calls.append((name, args))

        return _record

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)


def test_request_monitor_enforces_40_per_sec_with_mixed_traffic():
    mon = RequestMonitor(per_sec=40.0, per_min=120.0)
    t0 = 1000.0
    # 混入 35 次普通行情请求：受预留裕度 sec_cap = 35 限制，第 36 次拒放
    for i in range(35):
        assert mon.admit("reqMktData", now=t0 + i * 0.001) is True
    assert mon.admit("reqMktData", now=t0 + 0.05) is False

    # 同 1 秒窗口内退订优先放行直至 40/s 硬顶，第 41 次（无论方法）绝不突破 40/s
    for i in range(5):
        assert mon.admit("cancelMktData", now=t0 + 0.06 + i * 0.001) is True
    assert mon.admit("cancelMktData", now=t0 + 0.1) is False
    assert mon.admit("reqCurrentTime", now=t0 + 0.11) is False
    assert mon.snapshot(now=t0 + 0.12)["msgs_last_second"] == 40


def test_api_health_gateway_1053_codes_disk_migration_and_226_cap(tmp_path):
    anomalies_path = tmp_path / "api_anomalies.json"
    old_payload = {
        "updated_at": "2026-12-06T00:00:00Z",
        "anomalies": [
            {"key": "ibkr:2157", "source": "ibkr", "code": 2157, "category": "unknown_new_code", "severity": "alarm", "count": 3, "last_at": "2026-12-06T00:00:01Z"},
            {"key": "ibkr:502", "source": "ibkr", "code": 502, "category": "unknown_new_code", "severity": "alarm", "count": 1, "last_at": "2026-12-06T00:00:02Z"},
            {"key": "ibkr:10106", "source": "ibkr", "code": 10106, "category": "unknown_new_code", "severity": "alarm", "count": 2, "last_at": "2026-12-06T00:00:03Z"},
            {"key": "ibkr:2158", "source": "ibkr", "code": 2158, "category": "unknown_new_code", "severity": "alarm", "count": 4, "last_at": "2026-12-06T00:00:04Z"},
        ],
        "drifts": [],
        "heal_history": [],
    }
    anomalies_path.write_text(json.dumps(old_payload), encoding="utf-8")

    tracker = ApiHealthTracker(tmp_path)
    snap = tracker.snapshot()
    by_code = {int(a["code"]): a for a in snap["anomalies"]}
    assert by_code[2157]["category"] == "connectivity" and by_code[2157]["severity"] == "warn"
    assert by_code[502]["category"] == "connectivity" and by_code[502]["severity"] == "warn"
    assert by_code[10106]["category"] == "deprecated_or_invalid_param" and by_code[10106]["severity"] == "hint"
    assert 2158 not in by_code

    tracker.note_handshake(server_version=228, ibapi_version="1054.1")
    snap2 = tracker.snapshot()
    hs = snap2["handshake"]
    assert hs["gateway_server_version"] == 228
    assert hs["client_max_server_version"] >= 228
    assert hs["order_capabilities"]["includeEarly"] is True
    assert hs["negotiated_at_client_cap"] is False


def test_delisted_aes_exact_200_persisted_24h_across_restarts(tmp_path):
    wall_box = [datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc).timestamp()]
    now_box = [100.0]
    feed1 = DetailFeed(
        tmp_path,
        clock=lambda: now_box[0],
        wall=lambda: wall_box[0],
        secdef_healthy=lambda: True,
        is_held_symbol=lambda s: s == "NVDA",
    )
    # 预先写入历史日 K：24h 负缓存不得抹除既有收盘数据（截至 12-01，落后于 12-07）
    aes_st = feed1._get("AES")
    aes_st.bars = [{"date": "2026-12-01", "close": 14.2}]
    aes_st.bars_at = wall_box[0] - 86400.0 * 7
    feed1._save_disk_locked(aes_st)

    sent: list[tuple[str, int]] = []
    req_seq = {"n": 100}

    def send(method: str, *args, now=None):
        sent.append((method, int(args[0])))
        return True

    def next_req():
        req_seq["n"] += 1
        return req_seq["n"]

    def make_contract(sym: str, cid: int):
        return SimpleNamespace(symbol=sym, conId=cid)

    # 1) AES 发起历史请求并收到精确 200 -> 落盘 no_sec_def_at，保留 bars
    feed1.queue_daily_bars(["AES"])
    feed1.pump(send, next_req, make_contract, now=now_box[0])
    assert len(sent) == 1
    req_id = sent[0][1]
    feed1.on_error_with_label(req_id, 200, "No security definition has been found for the request")
    assert feed1._get("AES").no_sec_def_at == wall_box[0]
    assert len(feed1._get("AES").bars) == 1

    # 2) 重启重建 DetailFeed：从磁盘恢复后，24h 内 queue_daily_bars/queue_iv_bars 零出站
    feed2 = DetailFeed(
        tmp_path,
        clock=lambda: now_box[0],
        wall=lambda: wall_box[0],
        secdef_healthy=lambda: True,
        is_held_symbol=lambda s: s == "NVDA",
    )
    assert len(feed2._get("AES").bars) == 1
    sent.clear()
    now_box[0] += 4000.0
    wall_box[0] += 4000.0
    feed2.queue_daily_bars(["AES"])
    feed2.queue_iv_bars(["AES"])
    feed2.pump(send, next_req, make_contract, now=now_box[0])
    assert sent == []

    # 3) 满 24h 后恢复重探
    now_box[0] += BACKOFF_NO_SEC_DEF_PERSIST_SEC
    wall_box[0] += BACKOFF_NO_SEC_DEF_PERSIST_SEC
    feed2.queue_daily_bars(["AES"])
    feed2.pump(send, next_req, make_contract, now=now_box[0])
    assert len(sent) == 1

    # 4) 持仓股 NVDA 不写入 24h 负缓存
    feed2.want("NVDA", con_id=0, now=now_box[0], chart="day")
    feed2.pump(send, next_req, make_contract, now=now_box[0])
    nv_req = sent[-1][1]
    feed2.on_error_with_label(nv_req, 200, "No security definition has been found for the request")
    assert feed2._get("NVDA").no_sec_def_at == 0.0


def test_reconcile_same_gen_dedup_1101_bypass_and_partial_retry(cfg):
    sess = _RecSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    wall = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
    t0 = 10_000.0
    broker._mark_connected(now=t0)
    broker.reconcile(now=t0, wall=wall, force=True)
    assert sess.count("reqAllOpenOrders") == 1
    assert sess.count("reqExecutions") == 1

    # 同代 <2s duplicate force 去重跳过
    broker.reconcile(now=t0 + 1.0, wall=wall, force=True)
    assert sess.count("reqAllOpenOrders") == 1

    # bypass_dedup=True (1101恢复路径) 与 新连接代 不被误拦截
    broker.reconcile(now=t0 + 1.2, wall=wall, force=True, bypass_dedup=True)
    assert sess.count("reqAllOpenOrders") == 2

    # 当 reqExecutions 因限流失败时，_reconcile_exec_pending=True 应在下次立即补拉而不受 60s 冷却阻塞
    orig_send = broker._send
    block_exec = {"on": True}

    def _flaky_send(method: str, *args, **kwargs):
        if block_exec["on"] and method == "reqExecutions":
            return False
        return orig_send(method, *args, **kwargs)

    broker._send = _flaky_send  # type: ignore[method-assign]
    broker.reconcile(now=t0 + 70.0, wall=wall, force=True)
    assert sess.count("reqAllOpenOrders") == 3
    assert sess.count("reqExecutions") == 2
    assert broker._reconcile_exec_pending is True

    block_exec["on"] = False
    broker.reconcile(now=t0 + 71.0, wall=wall, force=False)
    assert sess.count("reqExecutions") == 3
    assert broker._reconcile_exec_pending is False


def test_options_oneshot_10_strikes_and_negative_cache(engine, fake):
    strikes = [float(150 + i * 2.5) for i in range(24)]
    fake.set_option_chain("AAPL", expirations=["20261218", "20270115"], strikes=strikes)
    fake.set_option_quotes(
        "AAPL",
        "20261218",
        [{"strike": 190.0, "call": {"con_id": 9901, "bid": 4.0, "ask": 4.2, "last": 4.1, "iv": 0.3, "delta": 0.5}}],
    )
    fake._option_contracts[("AAPL", "20261218", 190.0, "C")] = {
        "con_id": 9901,
        "symbol": "AAPL",
        "sec_type": "OPT",
        "expiry": "20261218",
        "strike": 190.0,
        "right": "C",
        "multiplier": 100,
        "trading_class": "AAPL",
        "local_symbol": "AAPL 261218C00190000",
        "exchange": "SMART",
        "currency": "USD",
        "min_tick": 0.01,
        "penny_pilot": True,
    }
    engine.start()
    client = TestClient(create_app(engine))
    # 1) 显式 one_shot=1 & window=10：返回 <= 10 档且结束后池内零占线
    r = client.get("/api/options/chain?symbol=AAPL&expiry=20261218&window=10&one_shot=1")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert len(body["rows"]) <= 10
    assert body.get("quote_at")
    assert body.get("fetched_at")

    # 2) 默认兼容路径不带 window/one_shot 保持 16 档旧契约
    legacy = client.get("/api/options/chain?symbol=AAPL&expiry=20261218").json()
    assert legacy["ok"] is True
    assert len(legacy["rows"]) == 16

    # 3) 单腿 one_shot=1 在 order-ticket context 可用
    tc = client.get("/api/order-ticket/context?symbol=AAPL&sec_type=OPT&expiry=20261218&strike=190&right=C&one_shot=1")
    assert tc.status_code == 200
    assert tc.json()["ok"] is True

    # 4) resolve_option_contract 5 分钟负缓存 + IbapiBroker one_shot 立即退订所有腿且未知 md_type=0
    cfg = engine.cfg
    sess = _RecSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    broker._mark_connected(now=1000.0)
    assert hasattr(broker, "_opt_contract_neg_cache")
    broker._opt_contract_neg_cache[("AAPL", "20261218", 999.0, "C", 0, "SMART")] = time.monotonic()
    neg_res = broker.resolve_option_contract("AAPL", expiry="20261218", strike=999.0, right="C")
    assert neg_res["ok"] is False and neg_res.get("cached_not_found") is True
    assert sess.count("reqContractDetails") == 0

    chain_res = broker.option_chain_quotes(
        "AAPL",
        "20261218",
        [180.0, 185.0, 190.0, 195.0],
        timeout=0.04,
        one_shot=True,
        max_strikes=10,
    )
    assert chain_res["one_shot"] is True
    assert chain_res.get("fetched_at")
    assert sess.count("reqMktData") == 8
    assert sess.count("cancelMktData") == 8
    assert broker._opt_oneshot_by_req == {}
    assert chain_res["md_type"] == 0


def test_desk_options_and_order_ticket_zero_polling_node_vm():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

// A) desk-options.js：0 个 setInterval + window=10&one_shot=1 + 500ms 防抖 + >15s 陈旧标识
{
  const intervals = [];
  const fetches = [];
  let timerSeq = 1;
  const scheduled = [];
  const hostEl = {
    innerHTML: "",
    _ocBound: false,
    listeners: {},
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    querySelector() { return null; },
  };
  const win = {
    _sTab: "期权链",
    DeskPanel: { stockSymbol: () => "AAPL" },
    addEventListener() {},
  };
  win.window = win;
  const ctx = {
    window: win,
    console,
    Date,
    encodeURIComponent,
    document: {
      contains: () => true,
      activeElement: null,
      getElementById: (id) => (id === "s-info" ? hostEl : null),
      querySelectorAll: () => [],
      querySelector: () => null,
    },
    setInterval(fn, ms) { intervals.push({ fn, ms }); return intervals.length; },
    clearInterval() {},
    setTimeout(fn, ms) { const rec = { id: timerSeq++, fn, ms, cleared: false }; scheduled.push(rec); return rec.id; },
    clearTimeout(id) { scheduled.forEach((r) => { if (r.id === id) r.cleared = true; }); },
    fetch(url) {
      fetches.push(String(url));
      const staleIso = new Date(Date.now() - 25000).toISOString();
      return Promise.resolve({
        json: () => Promise.resolve({
          ok: true,
          symbol: "AAPL",
          selected_expiry: "20261218",
          underlying_last: 220,
          atm_strike: 220,
          md_type: 1,
          quote_at: staleIso,
          fetched_at: staleIso,
          expirations: [{ value: "20261218", label: "12-18" }, { value: "20261224", label: "12-24" }],
          rows: [{ strike: 220, call: { bid: 3.1, ask: 3.3, mid: 3.2 }, put: { bid: 2.9, ask: 3.1, mid: 3.0 } }],
        }),
      });
    },
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
  ctx.window.DeskOptions.renderInto(hostEl, "AAPL");
  assert.strictEqual(intervals.length, 0, "desk-options must not register setInterval");
  assert(fetches[0].includes("window=10") && fetches[0].includes("one_shot=0"), "missing window=10&one_shot=0 (ADR-0013 viewport lease): " + fetches[0]);
  const afterInitCount = fetches.length;
  // 重复调用 renderInto（如后台 metrics / stock 合并刷新）不得重复打 /api/options/chain
  ctx.window.DeskOptions.renderInto(hostEl, "AAPL");
  assert.strictEqual(fetches.length, afterInitCount, "repeated renderInto(same sym) must not re-fetch option chain");

  // 连续两次切换到期日 -> 仅最后一个在 500ms 防抖后触发
  const expClick = (exp) => hostEl.listeners.click[0]({
    target: { closest: (sel) => sel === "[data-oc-exp]" ? { getAttribute: () => exp } : null },
  });
  expClick("20261218");
  expClick("20261224");
  const activeTimers = scheduled.filter((r) => !r.cleared);
  assert.strictEqual(activeTimers.length, 1);
  assert.strictEqual(activeTimers[0].ms, 500);
  activeTimers[0].fn();
  assert(fetches[fetches.length - 1].includes("expiry=20261224"));
  setTimeout(() => {
    assert(hostEl.innerHTML.includes("已过"), "missing stale >15s indicator in " + hostEl.innerHTML);
  }, 5);
}

// B) order-ticket.js：0 个 setInterval + optrefresh 按钮 + 展期 Step 2 通过 PanelLive.subscribeSnapshot 响应
{
  const intervals = [];
  const urls = [];
  const snapSubs = [];
  const staleIso = new Date(Date.now() - 25000).toISOString();
  class FakeEl {
    constructor(tag, attrs) {
      this.tagName = String(tag || "DIV").toUpperCase();
      this.dataset = {};
      this.attrs = {};
      this.children = [];
      this.listeners = {};
      this._html = "";
      if (attrs) Object.keys(attrs).forEach((k) => {
        this.attrs[k] = String(attrs[k]);
        if (k.startsWith("data-")) {
          const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
          this.dataset[camel] = String(attrs[k]);
        } else this[k] = attrs[k];
      });
    }
    set innerHTML(v) { this._html = String(v); }
    get innerHTML() { return this._html; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return this.attrs[k]; }
    appendChild(n) { this.children.push(n); return n; }
    removeChild(n) { this.children = this.children.filter((x) => x !== n); }
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); }
    dispatchEvent(ev) { (this.listeners[ev.type] || []).forEach((fn) => fn(ev)); }
    querySelector() { return null; }
    closest(sel) { return sel === "[data-o]" && this.dataset.o ? this : null; }
  }
  const rootEl = new FakeEl("div", { "data-order-ticket": "", "data-symbol": "AAPL" });
  const ctx = {
    console,
    Date,
    setTimeout,
    clearTimeout,
    setInterval(fn, ms) { intervals.push({ fn, ms }); return intervals.length; },
    clearInterval() {},
    document: {
      readyState: "complete",
      hidden: false,
      createElement: (tag) => new FakeEl(tag),
      addEventListener() {},
      removeEventListener() {},
      querySelector: () => null,
      querySelectorAll: (s) => (s === "[data-order-ticket]" ? [rootEl] : []),
    },
    navigator: {},
    __PANEL_LIVE: { subscribeSnapshot: (fn) => { snapSubs.push(fn); return () => {}; } },
    fetch(url) {
      urls.push(String(url));
      if (String(url).includes("/api/order-ticket/context")) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve({
            ok: true, name: "苹果", last: 220, fetched_at: staleIso,
            opt_quote: { bid: 3.1, ask: 3.3, md_type: 1, quote_at: staleIso },
            types: [{ code: "LMT", label: "限价", enabled: true }], tifs: [{ id: "DAY", enabled: true }],
            trading_enabled: true, readonly: false,
          }),
        });
      }
      if (String(url).includes("/api/order-ticket/presets")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, presets: { STK: { default_qty: 100 }, OPT: { default_qty: 1 } } }) });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, rows: [], expirations: [] }) });
    },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
  vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), ctx);
  vm.runInContext(fs.readFileSync(process.argv[4], "utf8"), ctx);
  setTimeout(async () => {
    const ticket = rootEl._orderTicket;
    ticket.selectContract({ symbol: "AAPL", secType: "OPT", expiry: "20261218", strike: 220, right: "C", action: "buy" });
    await new Promise((r) => setTimeout(r, 20));
    assert.strictEqual(intervals.length, 0, "order-ticket must not arm setInterval pollers");
    const optCtxUrls = urls.filter((u) => u.includes("sec_type=OPT"));
    assert(optCtxUrls.some((u) => u.includes("one_shot=1")), "missing one_shot=1 on OPT context");
    const node = rootEl.children[0];
    assert(node.innerHTML.includes('data-o="optrefresh"'), "missing manual refresh button");
    assert(node.innerHTML.includes("已过"), "missing >15s stale warning badge");
    const before = urls.length;
    node.dispatchEvent({ type: "click", target: new FakeEl("button", { "data-o": "optrefresh" }) });
    await new Promise((r) => setTimeout(r, 15));
    assert(urls.length > before, "optrefresh click should trigger immediate context fetch");
    console.log("OPTIONS_ZERO_POLL_OK");
  }, 15);
}
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "desk-options.js"), str(STATIC / "order-ticket-opt.js"), str(STATIC / "order-ticket-form.js"), str(STATIC / "order-ticket.js")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "OPTIONS_ZERO_POLL_OK" in proc.stdout


def test_ws_panel_structural_readonly_isolation_adr0002():
    text = (WEB / "ws_panel.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    forbidden_modules = {"ibkr_engine.runtime", "ibkr_engine.trading", "ibkr_engine.order_preview", "ibkr_engine.order_action_preview"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not any(node.module.startswith(bad) for bad in forbidden_modules), f"禁止导入写入模块: {node.module}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert not any(alias.name.startswith(bad) for bad in forbidden_modules), f"禁止导入写入模块: {alias.name}"
    for banned in ("place" + "Order(", "reqGlobal" + "Cancel(", ".trans" + "mit", "submit_order", "confirm_draft", "amend_order"):
        assert banned not in text, f"ws_panel.py 禁止包含报单/改撤符号: {banned}"


def test_ws_panel_cswsh_auth_and_protocol_boundaries(tmp_path, monkeypatch, clock):
    from helpers import enabled_example_strategy
    from ibkr_engine.ib.fake import FakeBroker
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.models import AccountPnL, Position, Quote
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.state_machine import EngineStore

    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_AUTH", "tailscale")
    monkeypatch.setenv("IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS", "alice@ts")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "asst-tok")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_HMAC_SECRET", "sec")
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    fake = FakeBroker(
        quotes=[Quote("AAPL", 265598, last=210.0, bid=209.9, ask=210.1)],
        positions=[Position("AAPL", 265598, qty=10.0, market_price=210.0)],
        pnl=AccountPnL(daily_pnl=5.0, unrealized_pnl=10.0, realized_pnl=0.0, net_liquidation=50000.0),
    )
    eng = Engine(
        cfg,
        EngineStore.open(cfg.sqlite_path, clock=clock),
        SafeBroker(fake),
        enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"),
        notifier=WebhookNotifier("", ""),
        clock=clock,
    )
    app = create_app(eng)
    client = TestClient(app, client=("127.0.0.1", 123))

    # 1) 缺 Tailscale 登录头在 accept 前即被拒绝
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/panel"):
            pass

    # 2) 跨站 Origin / Origin: null / sec-fetch-site: cross-site 在 accept 前拦截 (code=4403)
    ts_hdr = {TAILSCALE_USER_LOGIN_HEADER: "alice@ts"}
    for bad_hdr in (
        {**ts_hdr, "origin": "https://evil.example.com"},
        {**ts_hdr, "origin": "null"},
        {**ts_hdr, "sec-fetch-site": "cross-site"},
    ):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/ws/panel", headers=bad_hdr):
                pass

    # 3) 合法同源连接：收到 hello + 初始 snapshot，sync 收到 sync_ack + quotes，非法指令关闭 1008
    good_hdr = {**ts_hdr, "host": "testserver", "origin": "https://testserver"}
    with client.websocket_connect("/api/ws/panel?tab_id=t_alpha", headers=good_hdr) as ws:
        hello = json.loads(ws.receive_text())
        assert hello["type"] == "hello"
        assert hello["data"]["protocol"] == "ibkr-panel-ws-v1"
        init_snap = json.loads(ws.receive_text())
        assert init_snap["type"] == "snapshot"
        assert "fills" in init_snap["data"]

        ws.send_text(json.dumps({
            "type": "sync",
            "seq": 1,
            "visible": True,
            "desk": {"active": True, "symbols": ["AAPL"], "indices": False, "book": ""},
            "watchlist": {"active": False},
        }))
        seen_types = []
        for _ in range(4):
            msg = json.loads(ws.receive_text())
            seen_types.append(msg["type"])
            if "sync_ack" in seen_types and "quotes" in seen_types:
                break
        assert "sync_ack" in seen_types
        assert "quotes" in seen_types

        # HTTP beacon tab_id 保护：WS 持有的 t_alpha 不被迟到的 HTTP active=false 误清
        from ibkr_engine.order_preview import panel_csrf_token
        resp = client.post(
            "/api/picks/presence",
            json={"active": False, "symbols": [], "indices": False, "book": "", "tab_id": "t_alpha", "csrf_token": panel_csrf_token(eng)},
            headers=ts_hdr,
        )
        assert resp.status_code == 200
        assert resp.json().get("guarded") is True

        # 超帧大小 (>16KB) / 非白名单动作 (place_order) -> 1008 关闭（排空可能已入队的 250ms 尾随推送帧）
        ws.send_text(json.dumps({"type": "place_order", "symbol": "AAPL", "qty": 10}))
        with pytest.raises(WebSocketDisconnect) as exc_info:
            for _ in range(6):
                ws.receive_text()
        assert exc_info.value.code == 1008


def test_ws_hub_hysteresis_debounce_zero_work_and_fills_delta():
    clock_box = [100.0]
    counts = {"snap": 0, "quotes": 0, "stock": 0}
    desk_calls: list[dict] = []
    wl_calls: list[dict] = []
    detail_rels: list[str] = []

    class _FillsList(list):
        digest = "d_same"

    def snap_fn():
        counts["snap"] += 1
        return {"positions": [], "fills": _FillsList([{"id": 1}]), "status": {"connected": True}}

    def quotes_fn(syms):
        counts["quotes"] += 1
        return {"ok": True, "rows": [{"symbol": s} for s in (syms or [])]}

    deps = PanelWsDeps(
        cfg=SimpleNamespace(panel_auth="token"),
        snapshot=snap_fn,
        desk_quotes=quotes_fn,
        set_desk_market_data=lambda **kw: desk_calls.append(kw) or {"ok": True},
        set_watchlist_page_active=lambda active, **kw: wl_calls.append({"active": active, **kw}) or {"ok": True},
        detail_want=lambda *a, **k: None,
        detail_release=lambda sym="": detail_rels.append(sym),
        build_stock_push=lambda *a, **k: counts.__setitem__("stock", counts["stock"] + 1) or {"symbol": a[0], "quote": {"last": 100}},
        is_http_detail_watching=lambda _s: False,
        normalize_symbol=lambda s: str(s or "").strip().upper() or None,
    )

    async def scenario():
        hub = PanelWsHub(
            deps,
            clock=lambda: clock_box[0],
            hidden_hysteresis_sec=0.05,
            disconnect_debounce_sec=0.06,
            coalesce_sec=0.02,
        )
        # 1) 零连接空转：O(0)
        assert await hub.pump_once() is False
        assert counts == {"snap": 0, "quotes": 0, "stock": 0}

        # 2) 连接 + 切 hidden 10s 迟滞验证
        c1 = hub.register_connection(None, tab_id="t1")
        c1.baseline_sent = True
        ok, _ = await hub.handle_client_frame(c1, json.dumps({
            "type": "sync", "seq": 1, "visible": True,
            "desk": {"active": True, "symbols": ["AAPL"]},
            "watchlist": {"active": True},
            "detail": {"symbol": "AAPL", "chart": "day", "use_rth": 1},
        }))
        assert ok is True
        assert await hub.pump_once() is True
        assert counts["snap"] == 1
        # 测试 fills_omitted 仅在基线已确认后生效
        c1.last_fills_digest = "d_same"
        _, frame, _, _, _ = hub.prepare_outbound_frame(c1, {"type": "snapshot", "data": snap_fn()})
        assert frame["data"].get("fills_omitted") is True

        # 切到 hidden：迟滞期内不清租约；超时后清理且此后 pump O(0)
        await hub.handle_client_frame(c1, json.dumps({"type": "sync", "visible": False}))
        clock_box[0] += 0.02
        hub.check_hysteresis_and_timeouts()
        assert c1.hysteresis_expired is False
        clock_box[0] += 0.05
        assert await hub.pump_once() is False
        assert c1.hysteresis_expired is True
        assert desk_calls[-1]["active"] is False and wl_calls[-1]["active"] is False
        assert "AAPL" in detail_rels
        prev_snap_n = counts["snap"]
        assert await hub.pump_once() is False
        assert counts["snap"] == prev_snap_n

        # 切回 visible 立即恢复
        await hub.handle_client_frame(c1, json.dumps({"type": "sync", "visible": True}))
        assert c1.hysteresis_expired is False
        assert desk_calls[-1]["active"] is True

        # 3) 3s 代数防抖：同 tab_id 快速重连不被旧代清理误伤；真正退出后才清理
        desk_len_before = len(desk_calls)
        await hub.unregister_connection(c1)
        c2 = hub.register_connection(None, tab_id="t1")
        assert c2.conn_gen > c1.conn_gen
        await asyncio.sleep(0.08)
        assert len(desk_calls) == desk_len_before  # 旧清理被取消或代次不匹配未执行
        await hub.unregister_connection(c2)
        await asyncio.sleep(0.08)
        assert desk_calls[-1]["active"] is False

    asyncio.run(scenario())


def test_panel_live_ws_and_auth_stop_in_node_vm():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

let lastWs = null;
let esCreated = 0;
const statuses = [];
const quotes = [];
const snaps = [];
const ctx = {
  location: { protocol: "http:", host: "127.0.0.1:8787" },
  document: {
    hidden: false,
    body: { dataset: {} },
    listeners: {},
    addEventListener(k, fn) { (this.listeners[k] = this.listeners[k] || []).push(fn); },
    removeEventListener() {},
  },
  WebSocket: class {
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      this.sent = [];
      lastWs = this;
    }
    send(d) { this.sent.push(JSON.parse(d)); }
    close() { this.readyState = 3; }
  },
  EventSource: function() { esCreated += 1; this.close = () => {}; this.addEventListener = () => {}; },
  setTimeout, clearTimeout, setInterval() { return 1; }, clearInterval() {},
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);

const conn = ctx.PanelLive.connect({
  onSnapshot: (s) => snaps.push(s),
  onQuotes: (q) => quotes.push(q),
  onStatus: (st) => statuses.push(st),
});
assert(lastWs && lastWs.url.includes("/api/ws/panel"));
lastWs.onopen();
assert.strictEqual(conn.isWsReady(), true);
assert(lastWs.sent.some((m) => m.type === "sync"), "must send initial sync onopen");

lastWs.onmessage({ data: JSON.stringify({ type: "ping", ts: 123 }) });
assert(lastWs.sent.some((m) => m.type === "pong" && m.ts === 123), "must reply pong");

lastWs.onmessage({ data: JSON.stringify({ type: "snapshot", data: { positions: [], fills: [{ id: 1 }] } }) });
lastWs.onmessage({ data: JSON.stringify({ type: "snapshot", data: { positions: [1], fills_omitted: true } }) });
assert.strictEqual(snaps[1].fills.length, 1);

lastWs.onmessage({ data: JSON.stringify({ type: "quotes", data: { ok: true, rows: [{ symbol: "AAPL" }] } }) });
assert.strictEqual(quotes.length, 1);

// 4403 鉴权关闭必须停机，不得降级 SSE
lastWs.onclose({ code: 4403 });
assert.strictEqual(conn.status().authStopped, true);
assert.strictEqual(esCreated, 0);
assert.strictEqual(statuses[statuses.length - 1].state, "auth_error");
console.log("PANEL_LIVE_WS_OK");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC / "panel-live.js")], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "PANEL_LIVE_WS_OK" in proc.stdout


def test_ws_send_loop_ping_not_starved_by_continuous_quotes():
    from ibkr_engine.web.ws_panel import _send_loop

    clock_box = [100.0]
    sent: list[dict] = []

    class _FakeWs:
        async def send_text(self, text: str) -> None:
            sent.append(json.loads(text))

    deps = PanelWsDeps(
        cfg=SimpleNamespace(panel_auth="token"),
        snapshot=lambda: {"positions": [], "fills": [], "status": {"connected": True}},
        desk_quotes=lambda syms=None, book_symbol=None: {"ok": True, "rows": [], "book": {"symbol": book_symbol or ""}},
        set_desk_market_data=lambda **kw: {"ok": True},
        set_watchlist_page_active=lambda active, **kw: {"ok": True},
        detail_want=lambda *a, **k: None,
        detail_release=lambda sym="": None,
        build_stock_push=lambda *a, **k: None,
        is_http_detail_watching=lambda _s: False,
        normalize_symbol=lambda s: str(s or "").strip().upper() or None,
    )

    async def scenario():
        hub = PanelWsHub(deps, clock=lambda: clock_box[0], ping_interval_sec=0.08, visible_timeout_sec=0.2)
        conn = hub.register_connection(None, tab_id="t_ping")
        ws = _FakeWs()
        task = asyncio.create_task(_send_loop(hub, conn, ws))
        try:
            await asyncio.sleep(0.01)
            # 持续推送 quotes 帧跨越 ping_interval_sec，验证不会被业务帧重置 last_ping 导致心跳饥饿
            for i in range(6):
                clock_box[0] += 0.03
                conn.queue.put_nowait({"type": "quotes", "data": {"rows": [{"symbol": "CRWV", "last": 47.0 + i * 0.01}]}})
                await asyncio.sleep(0.01)
            assert any(m.get("type") == "ping" for m in sent), f"高频业务帧下仍必须按时发 ping，实得: {[m.get('type') for m in sent]}"
        finally:
            conn.closed = True
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


def test_prune_expired_leases_preserves_live_ws_tabs_and_expires_http(tmp_path, monkeypatch, clock):
    from helpers import enabled_example_strategy
    from ibkr_engine.ib.fake import FakeBroker
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.runtime import Engine
    from ibkr_engine.state_machine import EngineStore

    monkeypatch.setenv("IBKR_ENGINE_LOAD_DOTENV", "0")
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    fake = FakeBroker()
    eng = Engine(
        cfg,
        EngineStore.open(cfg.sqlite_path, clock=clock),
        SafeBroker(fake),
        enabled_example_strategy(cfg.data_dir / "example_enabled.yaml"),
        clock=clock,
    )
    active_ws = {"t_ws_live"}
    eng.bind_ws_tab_probe(lambda tid: tid in active_ws)

    eng.set_desk_market_data(active=True, symbols=["CRWV"], indices=False, book="CRWV", tab_id="t_ws_live")
    eng.set_desk_market_data(active=True, symbols=["NVDA"], indices=False, book="NVDA", tab_id="t_http_old", from_http=True)
    eng.set_watchlist_page_active(True, tab_id="t_ws_live")
    eng.set_watchlist_page_active(True, tab_id="t_http_old", from_http=True)

    # 将两条租约时间戳拨回 120s 前（超过 75s TTL）
    old_ts = eng._desk_leases["t_ws_live"]["ts"] - 120.0
    eng._desk_leases["t_ws_live"]["ts"] = old_ts
    eng._desk_leases["t_http_old"]["ts"] = old_ts
    eng._watchlist_leases["t_ws_live"] = old_ts
    eng._watchlist_leases["t_http_old"] = old_ts

    eng.prune_expired_leases()
    assert "t_ws_live" in eng._desk_leases
    assert "t_http_old" not in eng._desk_leases
    assert eng._desk_book == "CRWV"
    assert eng._desk_symbols == ["CRWV"]
    assert eng._watchlist_page_active is True
    assert "t_ws_live" in eng._watchlist_leases
    assert "t_http_old" not in eng._watchlist_leases


def test_on_tape_updates_quote_last_session_marks_and_notifies_observer(tmp_path):
    from types import SimpleNamespace
    from test_ibapi_session import RecordingSession, _broker

    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    hits: list[int] = []
    broker.set_market_observer(lambda: hits.append(1))
    broker.set_desk_market_data(["CRWV"], active=True, indices=False, book="CRWV")
    req_id = broker._book_tape_req
    assert req_id is not None

    attrib = SimpleNamespace(unreported=False, pastLimit=False)
    broker._on_tape(req_id, 47.88, 12.0, "ISLAND", 1765110000, attrib=attrib)
    quotes = {q.symbol: q for q in broker.quotes()}
    assert "CRWV" in quotes and quotes["CRWV"].last == 47.88
    assert broker.book_view("CRWV")["available"] is True
    assert len(hits) >= 1


def test_shared_detail_facts_tabs_and_stock_ws_race_in_node_vm():
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const assert = require("assert");

const staticDir = process.argv[1];
const els = {};
function mkEl(id) {
  const e = {
    id,
    innerHTML: "",
    textContent: "",
    hidden: false,
    isConnected: true,
    style: {},
    dataset: {},
    children: [],
    parentNode: null,
    nextSibling: null,
    attrs: {},
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      toggle(c, v) { if (v === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); } else if (v) this._s.add(c); else this._s.delete(c); },
      contains(c) { return this._s.has(c); }
    },
    getAttribute(k) { return this.attrs[k] == null ? null : this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(child) { child.parentNode = this; this.children.push(child); return child; },
    insertBefore(child) { child.parentNode = this; this.children.push(child); return child; },
    addEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, width: 460, height: 600, top: 0, bottom: 600 }; },
  };
  els[id] = e;
  return e;
}
["detail", "splitD", "desk-detail-head", "desk-ticket-slot", "desk-detail-facts", "desk-dtabs", "desk-detail-body", "books-detail-slot", "desk-status", "big-chart"].forEach(mkEl);
els["detail"].parentNode = mkEl("detail-home");

let fetchCalls = [];
let lastWs = null;
const sandbox = {
  location: { protocol: "http:", host: "127.0.0.1:8787", hash: "#positions", pathname: "/" },
  document: {
    readyState: "loading",
    hidden: false,
    body: { dataset: {}, classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } }, getAttribute() { return "positions"; } },
    documentElement: { classList: { add() {}, remove() {}, toggle() {} } },
    getElementById(id) { return els[id] || null; },
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
  },
  localStorage: { getItem() { return null; }, setItem() {} },
  navigator: { sendBeacon() { return false; } },
  WebSocket: class {
    constructor(url) { this.url = url; this.readyState = 0; this.sent = []; lastWs = this; }
    send(d) { this.sent.push(JSON.parse(d)); }
    close() { this.readyState = 3; }
  },
  EventSource: function() { this.close = () => {}; this.addEventListener = () => {}; },
  fetch(url) {
    fetchCalls.push(String(url));
    if (String(url).includes("/api/news")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ items: [{ symbol: "CRWV", symbols: ["CRWV"], title_zh: "CoreWeave 新闻测试", source: "测试源" }] }) });
    }
    if (String(url).includes("/api/stock/CRWV")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, symbol: "CRWV", quote: { last: 47.43, open: 47.10, high: 48.0, low: 46.9, prev_close: 47.94, volume: 1200000 }, company: { rows: [{ label: "中文名", value: "CoreWeave" }, { label: "行业", value: "AI 算力云" }] }, chart: { view: "intraday", bars: [] } }) });
    }
    return Promise.resolve({ ok: false, json: () => Promise.resolve(null) });
  },
  setTimeout(fn) { return 1; },
  clearTimeout() {},
  setInterval() { return 1; },
  clearInterval() {},
  console,
  __DESK_TEST: true,
};
sandbox.window = sandbox;
vm.createContext(sandbox);
["page-lifecycle.js", "desk-core.js", "panel-live.js", "desk-longbridge.js", "desk-picks-data.js", "desk-detail.js", "desk-grid.js", "desk-nav.js", "desk-cmd.js", "desk-chart.js", "desk-stock-view.js", "desk.js"].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(staticDir, f), "utf8"), sandbox, { filename: f });
});

// 1) 持仓页挂载共享详情抽屉：#desk-detail-facts 必须渲染 30 项行情栅格
sandbox.DeskPanel.mountSharedDetail("CRWV", els["books-detail-slot"], { symbol: "CRWV", name: "CoreWeave" }, { last: 47.43, open: 47.10, bid: 47.35, ask: 47.43, bid_size: 200, ask_size: 100 });
assert(els["desk-detail-facts"].innerHTML.includes("今开"), "positions right drawer must render #desk-detail-facts");
assert(els["desk-detail-facts"].innerHTML.includes("47.10"), "positions right drawer must render quote open value");
assert(els["desk-detail-body"].innerHTML.includes("lb-tape-empty"), "empty tape must use clean empty class");
assert(!els["desk-detail-body"].innerHTML.includes("<span>--</span><span>--</span><span>--</span><span>--</span>"), "empty tape must not jam 16 dashes");

// 2) WS 尚在 CONNECTING 时调用 loadChart，随后 ws.onopen 必须自动发出含 detail.symbol="CRWV" 的 sync 帧
const conn = sandbox.PanelLive.connect({ onSnapshot() {}, onQuotes() {}, onStock() {}, onStatus() {} });
sandbox.__PANEL_LIVE = conn;
assert.strictEqual(conn.isWsReady(), false);
sandbox.DeskChart.loadChart("CRWV", "intraday", els["big-chart"], null);
lastWs.readyState = 1;
lastWs.onopen();
const syncMsg = lastWs.sent.find((m) => m.type === "sync");
assert(syncMsg && syncMsg.detail && syncMsg.detail.symbol === "CRWV", "ws onopen must send queued detail sync");
console.log("SHARED_DETAIL_AND_WS_RACE_OK");
"""
    proc = subprocess.run([node, "-e", script, str(STATIC)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "SHARED_DETAIL_AND_WS_RACE_OK" in proc.stdout


def test_ws_panel_global_250ms_trailing_coalescing_and_snapshot_cap():
    from ibkr_engine.web.ws_panel import (
        WS_COALESCE_SEC,
        WS_QUEUE_MAX,
        WS_SNAPSHOT_MIN_INTERVAL_SEC,
        _quotes_fingerprint,
    )

    assert WS_COALESCE_SEC == pytest.approx(0.25)
    assert WS_SNAPSHOT_MIN_INTERVAL_SEC == pytest.approx(0.5)
    assert WS_QUEUE_MAX >= 8

    # _quotes_fingerprint 必须忽略 rows 和 indices 的 quote_ts，但对 last_ts 敏感
    fp1 = _quotes_fingerprint(
        {
            "ok": True,
            "quote_ts": 1001,
            "rows": [{"symbol": "AAPL", "last": 200.0, "last_ts": 1796944000, "quote_ts": 1001}],
            "indices": [{"symbol": "DIA", "last": 440.0, "quote_ts": 1001}],
        }
    )
    fp2 = _quotes_fingerprint(
        {
            "ok": True,
            "quote_ts": 2002,
            "rows": [{"symbol": "AAPL", "last": 200.0, "last_ts": 1796944000, "quote_ts": 2002}],
            "indices": [{"symbol": "DIA", "last": 440.0, "quote_ts": 2002}],
        }
    )
    fp3 = _quotes_fingerprint(
        {
            "ok": True,
            "quote_ts": 2002,
            "rows": [{"symbol": "AAPL", "last": 200.0, "last_ts": 1796944020, "quote_ts": 2002}],
            "indices": [{"symbol": "DIA", "last": 440.0, "quote_ts": 2002}],
        }
    )
    assert fp1 == fp2
    assert fp1 != fp3

    price_box = [100.0]
    snap_ver = [1]
    snap_calls = [0]
    quote_calls = [0]

    def snap_fn():
        snap_calls[0] += 1
        return {"status": {"connected": True}, "positions": [{"symbol": "AAPL", "v": snap_ver[0]}], "fills": []}

    def quotes_fn(syms=None, *, book_symbol=""):
        quote_calls[0] += 1
        return {"ok": True, "quote_ts": int(time.time() * 1000), "rows": [{"symbol": "AAPL", "last": price_box[0]}], "indices": []}

    deps = PanelWsDeps(
        cfg=SimpleNamespace(),
        snapshot=snap_fn,
        desk_quotes=quotes_fn,
        set_desk_market_data=lambda *a, **kw: {"ok": True},
        set_watchlist_page_active=lambda *a, **kw: {"ok": True},
        detail_want=lambda *a, **kw: None,
        detail_release=lambda *a, **kw: None,
        build_stock_push=lambda *a, **kw: None,
        is_http_detail_watching=lambda _s: False,
        normalize_symbol=lambda s: str(s or "").strip().upper() or None,
    )

    async def scenario():
        hub = PanelWsHub(deps, coalesce_sec=0.05, snapshot_interval_sec=0.14)
        c1 = hub.register_connection(None, tab_id="t_rate")
        c1.baseline_sent = True
        await hub.handle_client_frame(
            c1,
            json.dumps({"type": "sync", "visible": True, "desk": {"active": True, "symbols": ["AAPL"]}}),
        )
        hub.ensure_started()
        try:
            # 1) 首帧应快速到达
            await asyncio.sleep(0.03)
            items = []
            while not c1.queue.empty():
                items.append(c1.queue.get_nowait())
            q_items = [it for it in items if it.get("type") == "quotes"]
            assert q_items and q_items[-1]["data"]["rows"][0]["last"] == 100.0
            snap_after_first = snap_calls[0]

            # 2) 短时间连续 3 笔成交：不得丢尾帧 103.5，且在 50ms 窗口后精准合并送达
            for px in (101.0, 102.0, 103.5):
                price_box[0] = px
                snap_ver[0] += 1
                hub.notify_dirty_threadsafe()
                await asyncio.sleep(0.005)
            await asyncio.sleep(0.08)
            burst_items = []
            while not c1.queue.empty():
                burst_items.append(c1.queue.get_nowait())
            q_burst = [it for it in burst_items if it.get("type") == "quotes"]
            assert q_burst and q_burst[-1]["data"]["rows"][0]["last"] == 103.5
            # snapshot 因 140ms 门限被延后，再等一个短周期应自动尾帧补发，绝不遗漏
            assert snap_calls[0] == snap_after_first
            await asyncio.sleep(0.14)
            assert snap_calls[0] > snap_after_first
        finally:
            await hub.stop()

    asyncio.run(scenario())


def test_build_stock_push_unifies_with_desk_quotes_and_never_reverts(engine, fake):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from ibkr_engine.ib.fake import fake_daily_bars
    from ibkr_engine.ib.protocol import Quote
    from ibkr_engine.stock_detail import build_stock_detail, build_stock_push

    et = ZoneInfo("America/New_York")
    # 模拟美东 10:30 盘中：detail_feed SMART 流仍停在旧价 95.48，而全局 _quotes / session_marks 已收到逐笔新价 96.15
    moment = datetime(2026, 12, 9, 10, 30, tzinfo=et)
    engine.clock = SimpleNamespace(
        now_et=lambda: moment,
        now_utc=lambda: moment.astimezone(timezone.utc),
        today_et=lambda: moment.date(),
    )
    fake._quotes = [Quote("NVDA", 1, 96.15, bid=96.14, ask=96.16, close=90.0, high=96.30, low=94.80, open=95.0, volume=500000)]
    fake.session_marks = lambda: {"NVDA": {"_day": "2026-12-09", "rth": 96.15}}
    fake.set_detail(
        "NVDA",
        bars=fake_daily_bars(90.0, days=30),
        bars_fresh=True,
        quote={"last": 95.48, "close": 90.0, "high": 95.90, "low": 94.90},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=0,
        chart_bars=[
            {
                "date": "2026-12-09",
                "time": "10:29",
                "ts": "2026-12-09 10:29",
                "open": 95.40,
                "high": 95.55,
                "low": 95.35,
                "close": 95.48,
                "volume": 1000,
                "wap": 95.45,
                "session": "rth",
                "session_zh": "盘中",
                "session_date": "2026-12-09",
            }
        ],
        chart_fresh=True,
    )
    engine.start()

    dq = engine.desk_quotes(extra_symbols=["NVDA"])
    nvda_row = next(r for r in dq["rows"] if r["symbol"] == "NVDA")
    assert nvda_row["last"] == pytest.approx(96.15)
    assert int(dq["quote_ts"]) > 0

    push_pkg = build_stock_push(engine, "NVDA", chart="intraday", use_rth=0)
    assert push_pkg is not None
    assert push_pkg["quote"]["last"] == pytest.approx(96.15)
    assert push_pkg["chart"]["live_price"] == pytest.approx(96.15)
    assert push_pkg["live_bar"]["close"] == pytest.approx(96.15)
    assert push_pkg["quote"]["high"] == pytest.approx(96.30)
    assert push_pkg["quote"]["low"] == pytest.approx(94.80)
    assert int(push_pkg["quote"]["quote_ts"]) > int(dq["quote_ts"])

    detail_pkg = build_stock_detail(engine, "NVDA", chart="intraday", use_rth=0)
    assert detail_pkg["quote"]["last"] == pytest.approx(96.15)
    assert detail_pkg["chart"]["live_price"] == pytest.approx(96.15)


def test_ws_over_rate_closes_with_a_code_that_reconnects(tmp_path):
    """发太快用 1013 关（网页会自动重连并补发最后状态），1008 只留给鉴权失败、超大帧和非法动作。"""
    deps = PanelWsDeps(
        cfg=SimpleNamespace(panel_auth="token"),
        snapshot=lambda: {"positions": [], "fills": []},
        desk_quotes=lambda _syms: {"ok": True, "rows": []},
        set_desk_market_data=lambda **_kw: {"ok": True},
        set_watchlist_page_active=lambda *_a, **_kw: {"ok": True},
        detail_want=lambda *_a, **_kw: None,
        detail_release=lambda _s="": None,
        build_stock_push=lambda *_a, **_kw: None,
        is_http_detail_watching=lambda _s: False,
        normalize_symbol=lambda s: str(s or "").strip().upper() or None,
    )

    def close_code(frames):
        app = FastAPI()
        register_ws_panel_routes(app, deps)
        client = TestClient(app, client=("127.0.0.1", 123))
        with client.websocket_connect("/api/ws/panel", headers={"host": "testserver", "origin": "http://testserver"}) as ws:
            for frame in frames:
                ws.send_text(frame)
            with pytest.raises(WebSocketDisconnect) as exc_info:
                for _ in range(300):
                    ws.receive_text()
        return exc_info.value.code

    sync = json.dumps({"type": "sync", "visible": True})
    assert close_code([sync] * (MAX_INBOUND_PER_WINDOW + 1)) == 1013
    # 已经发满时，非法动作和超大帧仍按违规关
    assert close_code([sync] * MAX_INBOUND_PER_WINDOW + [json.dumps({"type": "place_order"})]) == 1008
    assert close_code([sync] * MAX_INBOUND_PER_WINDOW + ["x" * (MAX_WS_FRAME_BYTES + 1)]) == 1008


def test_panel_live_sync_dedupes_and_coalesces_in_node_vm():
    """按住方向键一分钟也不超后端限速；最后一次一定发出；没变不发；25 秒续期还在；1013 会重连。"""
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const LIMIT = Number(process.argv[2]), WINDOW = Number(process.argv[3]) * 1000;
let now = 1000000, seq = 0, timers = [], sockets = [];
const setT = (fn, ms) => { timers.push({ id: ++seq, at: now + (ms || 0), fn }); return seq; };
const clearT = (id) => { timers = timers.filter((t) => t.id !== id); };
function advance(ms) {
  const end = now + ms;
  for (;;) {
    const due = timers.filter((t) => t.at <= end).sort((a, b) => a.at - b.at)[0];
    if (!due) break;
    clearT(due.id); now = Math.max(now, due.at); due.fn();
  }
  now = end;
  if (sockets.length) sockets[sockets.length - 1].onmessage({ data: JSON.stringify({ type: "ping", ts: 1 }) });
}
const FakeDate = class extends Date { static now() { return now; } };
const ctx = {
  Date: FakeDate, location: { protocol: "http:", host: "127.0.0.1:8787" },
  document: { hidden: false, body: { dataset: {} }, listeners: {}, addEventListener(k, fn) { this.listeners[k] = fn; }, removeEventListener() {} },
  WebSocket: class {
    constructor() { this.readyState = 1; this.sent = []; sockets.push(this); }
    send(d) { const m = JSON.parse(d); if (m.type === "sync") this.sent.push({ at: now, m }); }
    close() { this.readyState = 3; }
  },
  setTimeout: setT, clearTimeout: clearT, setInterval: () => 1, clearInterval() {},
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const conn = ctx.PanelLive.connect({});
let ws = sockets[0];
ws.onopen();
assert.strictEqual(ws.sent.length, 1, "onopen sends state at once");
advance(1000);

const desk = (s) => ({ desk: { active: true, symbols: ["AAPL"], indices: false, book: s } });
const S = ["AAPL", "MSFT", "NVDA", "SPY"];
// 按住方向键一分钟：每秒 30 下，每下 3 次声明
for (let i = 0; i < 1800; i++) {
  const s = S[i % 4];
  assert.strictEqual(conn.syncView(desk(s)), true, "queued or skipped still counts as sent");
  assert.strictEqual(conn.syncView({ detail: { symbol: s, chart: "day", use_rth: 1, full: false } }), true);
  conn.syncView(desk(s));
  advance(33);
}
const worst = Math.max(...ws.sent.map((a) => ws.sent.filter((b) => b.at >= a.at && b.at < a.at + WINDOW).length));
assert(worst < LIMIT - 5, "over the server limit: " + worst);
assert(ws.sent.length > 200, "still keeps up while held: " + ws.sent.length);
advance(1000);
const last = ws.sent[ws.sent.length - 1].m;
assert.strictEqual(last.desk.book, S[1799 % 4], "last state must go out");
assert.strictEqual(last.detail.symbol, S[1799 % 4]);

// 没变就不发；25 秒续期照发
let n = ws.sent.length;
for (let i = 0; i < 20; i++) { assert.strictEqual(conn.syncView(desk(last.desk.book)), true); advance(1000); }
assert.strictEqual(ws.sent.length, n, "unchanged state must not be sent");
advance(5000);
conn.syncView(desk(last.desk.book)); advance(1000);
assert.strictEqual(ws.sent.length, n + 1, "renewal after 25s");

// 点「接管」期权链：内容一样也要发
const oc = { option_chain: { symbol: "AAPL", expiry: "20270115", center_strike: 250, window: 10, takeover: true } };
conn.syncView(oc); advance(1000);
n = ws.sent.length;
conn.syncView(oc); advance(1000);
assert.strictEqual(ws.sent.length, n + 1, "takeover is an action, never skipped");

// 切后台马上发，不等合并
n = ws.sent.length;
ctx.document.hidden = true; ctx.document.listeners.visibilitychange();
assert.strictEqual(ws.sent.length, n + 1);
ctx.document.hidden = false; ctx.document.listeners.visibilitychange();

// 1013：排着队的也不丢，重连后第一帧就是最后状态
advance(1000);
conn.syncView(desk("MSFT")); conn.syncView(desk("NVDA"));
ws.readyState = 3; ws.onclose({ code: 1013 });
assert.strictEqual(conn.status().authStopped, false);
advance(3000);
assert.strictEqual(sockets.length, 2, "must reconnect");
ws = sockets[1]; ws.onopen();
assert.strictEqual(ws.sent.length, 1);
assert.strictEqual(ws.sent[0].m.desk.book, "NVDA");
console.log("PANEL_SYNC_OK");
"""
    proc = subprocess.run(
        [node, "-e", script, str(STATIC / "panel-live.js"), str(MAX_INBOUND_PER_WINDOW), str(INBOUND_WINDOW_SEC)],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "PANEL_SYNC_OK" in proc.stdout
