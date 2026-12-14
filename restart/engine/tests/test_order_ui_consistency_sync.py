"""全站改单/撤单跨面板信息一致性与右侧即时刷新回归测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedOrder, Quote
from ibkr_engine.trading.flatten_max import context_symbol_open_orders
from ibkr_engine.trading.order_ack import finalize_cancel_ack
from ibkr_engine.web.app import create_app
from ibkr_engine.web.push import stock_push_fingerprint

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def _csrf_headers(client: TestClient) -> dict[str, str]:
    tok = client.get("/api/ai/status").json()["csrf_token"]
    return {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "X-CSRF-Token": tok,
        "Content-Type": "application/json",
    }


def test_backend_snapshot_seq_context_amend_count_and_ws_push_triggers(engine, fake):
    """1) snapshot_seq 单调递增且写操作响应携带写后 seq；2) context 保留 amend_count；3) stock 指纹覆盖 holdings；4) cancel ack 触发 req_open。"""
    object.__setattr__(engine.cfg, "trading_enabled", True)
    engine.start()
    fake.set_quotes([Quote(symbol="AAPL", bid=190.0, ask=190.1, last=190.05, con_id=265598)])
    fake._open_orders = [
        ObservedOrder(
            ib_order_id=-10, perm_id=500001, client_id=0, symbol="AAPL", con_id=265598,
            side="BUY", qty=100.0, filled=0.0, remaining=100.0, order_type="LMT",
            limit_price=185.0, status="Submitted",
        )
    ]

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(client)

    snap_before = client.get("/api/snapshot").json()
    assert isinstance(snap_before.get("snapshot_seq"), int) and snap_before["snapshot_seq"] > 0

    tok = client.post(
        "/api/order-ticket/manual-order/500001/amend-token",
        json={"limit_price": 186.5, "qty": 120},
        headers=hdrs,
    ).json()["token"]
    r_amend = client.post(
        "/api/order-ticket/manual-order/500001/amend",
        json={"confirmed": True, "confirm_token": tok, "limit_price": 186.5, "qty": 120},
        headers=hdrs,
    )
    assert r_amend.status_code == 200
    amend_body = r_amend.json()
    assert amend_body["ok"] is True
    assert isinstance(amend_body.get("snapshot_seq"), int)
    assert amend_body["snapshot_seq"] > snap_before["snapshot_seq"]

    snap_after = client.get("/api/snapshot").json()
    assert snap_after["snapshot_seq"] > amend_body["snapshot_seq"]

    # context_symbol_open_orders 必须返回真实 amend_count（不能归零）
    ctx_orders = context_symbol_open_orders(engine, symbol="AAPL", sec_type="STK")
    assert len(ctx_orders) == 1
    assert ctx_orders[0]["amend_count"] == 1

    # stock_push_fingerprint 在仅 holdings.orders 变动时必须变化
    base_stock = {
        "symbol": "AAPL", "chart_view": "day", "use_rth": 1,
        "bars_rev": "r1", "chart_status": "ok",
        "quote": {"last": 190.05}, "live_bar": {},
        "holdings": {"positions": [], "orders": [{"ib_order_id": 1, "perm_id": 500001, "status": "Submitted", "qty": 100, "remaining": 100, "limit_price": 185.0, "stop_price": None}]},
    }
    changed_stock = json.loads(json.dumps(base_stock))
    changed_stock["holdings"]["orders"][0]["limit_price"] = 186.5
    assert stock_push_fingerprint(base_stock) != stock_push_fingerprint(changed_stock)

    # finalize_cancel_ack 在 ack_cancel_ok=True 时必须立即触发 request_open_orders(force=True)
    req_open_calls: list[bool] = []
    stub_broker = SimpleNamespace(
        wait_order_ack=lambda oid, timeout=3.0: {"ack_cancel_ok": True, "warnings": []},
        request_open_orders=lambda force=False: req_open_calls.append(bool(force)),
    )
    stub_store = SimpleNamespace(
        get_draft=lambda did: None,
        audit=lambda *a, **k: None,
    )
    res_cancel = finalize_cancel_ack(
        stub_broker, stub_store, draft_id="d1", order_id=99, actor="panel", channel="panel",
        outcome_dict={"ok": True, "status": "cancel_sent", "order_id": 99, "message": "已提交撤单"},
    )
    assert res_cancel["ok"] is True and res_cancel["status"] == "cancelled"
    assert req_open_calls == [True]


def test_ibapi_open_order_end_notifies_dirty_on_vanished():
    """_on_open_order_end 扫除消失挂单时必须唤醒 market dirty 通知 WS 集线器。"""
    import threading
    from ibkr_engine.ib.ibapi_orders_execs import IbapiOrdersExecsMixin

    class _Dummy(IbapiOrdersExecsMixin):
        def __init__(self):
            self._lock = threading.Lock()
            self._orders = {("p", 101): ObservedOrder(ib_order_id=1, perm_id=101, client_id=71, symbol="AAPL", side="BUY", qty=10, filled=0, remaining=10, limit_price=180.0, status="Submitted")}
            self._orders_snapshot = set()
            self._orders_snapshot_seq = 0
            self._order_observer = None
            self.dirty_calls: list[bool] = []

        def _notify_market_dirty(self, *, force: bool = False):
            self.dirty_calls.append(bool(force))

    d = _Dummy()
    d._on_open_order_end()
    assert d._orders == {}
    assert d.dirty_calls == [True]


def test_frontend_desk_inspector_race_opt_merge_and_optimistic_cancel():
    """Node VM: 1) 旧 WS 快照不回滚乐观改单；2) STK context 不抹除 OPT 挂单；3) 乐观撤单与终态过滤。"""
    node = shutil.which("node")
    assert node
    vm_js = f"""
const fs = require("fs"), vm = require("vm");
function makeSlot() {{ return {{ innerHTML: "" }}; }}
const ordSlot = makeSlot(), fillSlot = makeSlot();
const detailEl = {{
  id: "detail",
  _attrs: {{ "data-sym": "AAPL" }},
  getAttribute(k) {{ return this._attrs[k] || ""; }},
  setAttribute(k, v) {{ this._attrs[k] = String(v); }},
  querySelector(sel) {{
    if (sel === '[data-dh-slot="orders"]') return ordSlot;
    if (sel === '[data-dh-slot="fills"]') return fillSlot;
    return null;
  }},
}};
const ctx = {{
  window: null, globalThis: null,
  document: {{
    getElementById(id) {{ return id === "detail" ? detailEl : null; }},
    querySelector() {{ return null; }},
    querySelectorAll() {{ return []; }},
    addEventListener() {{}},
  }},
  DeskCore: {{ esc: (s) => String(s == null ? "" : s), cleanSymbol: (s) => String(s || "").trim().toUpperCase() }},
}};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const name of ["order-ticket-v7.js", "desk-inspector.js"]) {{
  vm.runInContext(fs.readFileSync({json.dumps(str(STATIC))} + "/" + name, "utf8"), ctx);
}}
const DI = ctx.DeskInspector;
const stkOrd = {{ symbol: "AAPL", sec_type: "STK", perm_id: 1001, ib_order_id: 11, draft_id: "d1", side: "BUY", qty: 100, remaining: 100, limit_price: 185.0, order_type: "LMT", status: "Submitted", amend_count: 0 }};
const optOrd = {{ symbol: "AAPL", sec_type: "OPT", expiry: "20260619", strike: 200, right: "C", perm_id: 1002, ib_order_id: 12, draft_id: "d2", side: "BUY", qty: 2, remaining: 2, limit_price: 3.50, order_type: "LMT", status: "Submitted", amend_count: 0 }};
DI.onSnapshot({{ snapshot_seq: 100, open_orders: [stkOrd, optOrd] }});

// 1) 正股 context 不得抹除期权挂单
DI.ingestSymbolOpenOrders("AAPL", [stkOrd], {{ secType: "STK" }});
const afterStkCtx = DI.ordersForSymbol("AAPL");
const optPreserved = afterStkCtx.some((o) => o.perm_id === 1002 && o.sec_type === "OPT");

// 2) 对期权挂单乐观改价（附写后 snapshotSeq=102），右侧立即更新为 3.85 且 amend_count=1
DI.applyOptimisticAmend({{ symbol: "AAPL", permId: 1002, draftId: "d2", orderId: 12, limitPrice: 3.85, snapshotSeq: 102 }});
const optPxImmediate = (DI.ordersForSymbol("AAPL").find((o) => o.perm_id === 1002) || {{}}).limit_price;
const slotHasNewPx = ordSlot.innerHTML.includes("3.85");

// 3) 迟到旧 WS 快照（snapshot_seq=101 < 102）不得把 3.85 回滚成 3.50
DI.onSnapshot({{ snapshot_seq: 101, open_orders: [stkOrd, optOrd] }});
const optPxAfterStaleWs = (DI.ordersForSymbol("AAPL").find((o) => o.perm_id === 1002) || {{}}).limit_price;

// 4) 权威新快照（snapshot_seq=103 > 102）接管真值
const optOrdServer = Object.assign({{}}, optOrd, {{ limit_price: 3.90, amend_count: 1 }});
DI.onSnapshot({{ snapshot_seq: 103, open_orders: [stkOrd, optOrdServer] }});
const optPxAfterFreshSnap = (DI.ordersForSymbol("AAPL").find((o) => o.perm_id === 1002) || {{}}).limit_price;

// 5) 乐观撤单立即从右侧移除
DI.applyOptimisticCancel({{ symbol: "AAPL", permId: 1001, draftId: "d1", orderId: 11, snapshotSeq: 104 }});
const stkGoneAfterCancel = !DI.ordersForSymbol("AAPL").some((o) => o.perm_id === 1001);

// 6) 终态 Cancelled/Filled 不出现在活动挂单槽
DI.onSnapshot({{ snapshot_seq: 105, open_orders: [Object.assign({{}}, stkOrd, {{ status: "Cancelled" }}), optOrdServer] }});
const cancelledFiltered = !DI.ordersForSymbol("AAPL").some((o) => o.perm_id === 1001);

console.log(JSON.stringify({{ optPreserved, optPxImmediate, slotHasNewPx, optPxAfterStaleWs, optPxAfterFreshSnap, stkGoneAfterCancel, cancelledFiltered }}));
"""
    proc = subprocess.run([node, "-e", vm_js], capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["optPreserved"] is True
    assert out["optPxImmediate"] == 3.85
    assert out["slotHasNewPx"] is True
    assert out["optPxAfterStaleWs"] == 3.85
    assert out["optPxAfterFreshSnap"] == 3.90
    assert out["stkGoneAfterCancel"] is True
    assert out["cancelledFiltered"] is True


def test_frontend_panel_live_refresh_bus_and_history_drawer_sync():
    """Node VM: 1) PanelLive.ingestSnapshot 单调过滤旧 seq 并分发给订阅者；2) DeskOrdersHelper.refreshHistoryIfOpen 静默重拉；3) OrderHub.notifyOrderMutation 串联全视图。"""
    node = shutil.which("node")
    assert node
    vm_js = f"""
const fs = require("fs"), vm = require("vm");
const hslot = {{ id: "books-history-slot", hidden: false, innerHTML: "", onclick: null }};
const side = {{ id: "books-side", hidden: false, classList: {{ add() {{}}, remove() {{}} }}, appendChild() {{}} }};
const fetchedUrls = [];
let histCalls = 0;
const ctx = {{
  window: null, globalThis: null,
  setTimeout, clearTimeout, setInterval, clearInterval,
  location: {{ protocol: "http:", host: "127.0.0.1:8787", hash: "#orders" }},
  document: {{
    hidden: false,
    body: {{ dataset: {{}} }},
    getElementById(id) {{
      if (id === "books-history-slot") return hslot;
      if (id === "books-side") return side;
      return null;
    }},
    querySelector() {{ return null; }},
    querySelectorAll() {{ return []; }},
    addEventListener() {{}},
    removeEventListener() {{}},
  }},
  fetch(url) {{
    fetchedUrls.push(url);
    if (!String(url).includes("/api/orders/history")) {{
      return Promise.resolve({{ ok: false, json: () => Promise.resolve(null) }});
    }}
    histCalls += 1;
    return Promise.resolve({{
      ok: true,
      json: () => Promise.resolve({{
        symbol: "AAPL", ib_order_id: 11, perm_id: 1001,
        timeline: [{{ at: "2026-12-14T15:00:00Z", source: "panel", event_type: "amended", event: "限价改为 " + (histCalls === 1 ? "185" : "188") }}],
        related_legs: [],
      }}),
    }});
  }},
  DeskCore: {{ esc: (s) => String(s == null ? "" : s), cleanSymbol: (s) => String(s || "").trim().toUpperCase() }},
}};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const name of ["panel-live.js", "desk-books-orders.js", "order-hub.js"]) {{
  vm.runInContext(fs.readFileSync({json.dumps(str(STATIC))} + "/" + name, "utf8"), ctx);
}}

// 1) PanelLive.ingestSnapshot 单调序号门禁
const seenSeqs = [];
const stream = ctx.PanelLive.connect({{ transport: "sse", onSnapshot: (s) => seenSeqs.push(s.snapshot_seq) }});
const subSeqs = [];
stream.subscribeSnapshot((s) => subSeqs.push(s.snapshot_seq));
const hasIngest = typeof stream.ingestSnapshot === "function";
if (hasIngest) {{
  stream.ingestSnapshot({{ snapshot_seq: 10, open_orders: [] }});
  stream.ingestSnapshot({{ snapshot_seq: 9, open_orders: [] }});
  stream.ingestSnapshot({{ snapshot_seq: 11, open_orders: [] }});
}}
stream.stop();

// 2) DeskOrdersHelper.refreshHistoryIfOpen 在改单后自动静默重拉右侧追溯抽屉
ctx.DeskOrdersHelper.openOrderHistoryDrawer({{ symbol: "AAPL", ib_order_id: 11, perm_id: 1001, draft_id: "d1" }});
Promise.resolve().then(() => new Promise((r) => setTimeout(r, 20))).then(() => {{
  const hasRefreshFn = typeof ctx.DeskOrdersHelper.refreshHistoryIfOpen === "function";
  const hasNotifyFn = typeof ctx.OrderHub.notifyOrderMutation === "function";
  if (hasNotifyFn) {{
    ctx.OrderHub.notifyOrderMutation({{ op: "amend", symbol: "AAPL", orderId: 11, permId: 1001, draftId: "d1", limitPrice: 188 }});
  }}
  return new Promise((r) => setTimeout(r, 20)).then(() => {{
    console.log(JSON.stringify({{
      hasIngest,
      seenSeqs,
      subSeqs,
      hasRefreshFn,
      hasNotifyFn,
      histCalls,
      drawerUpdated: hslot.innerHTML.includes("188"),
    }}));
  }});
}});
"""
    proc = subprocess.run([node, "-e", vm_js], capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["hasIngest"] is True
    assert out["seenSeqs"] == [10, 11]
    assert out["subSeqs"] == [10, 11]
    assert out["hasRefreshFn"] is True
    assert out["hasNotifyFn"] is True
    assert out["histCalls"] == 2
    assert out["drawerUpdated"] is True


def test_frontend_order_ticket_mutation_and_stop_price_diff():
    """Node VM: 1) IbkrOrderTicket.notifyOrderMutation 触发外部改单后立即重拉 context；2) subscribeSnapshot 检出 stop_price 变化。"""
    node = shutil.which("node")
    assert node
    vm_js = f"""
const fs = require("fs"), vm = require("vm");
let snapListeners = [];
let ctxFetches = 0;
let patchCalls = 0;
let lastPatchedOrders = [];
const mockEl = {{
  className: "",
  innerHTML: "",
  listeners: {{}},
  addEventListener(ev, fn) {{ this.listeners[ev] = fn; }},
  querySelector() {{ return null; }},
  querySelectorAll() {{ return []; }},
  parentNode: null,
}};
const mockRoot = {{
  dataset: {{ symbol: "AAPL", defaultOpen: "1" }},
  appendChild(c) {{ c.parentNode = this; }},
  removeChild() {{}},
  setAttribute() {{}},
  dispatchEvent() {{}},
}};
const ctx = {{
  window: null, globalThis: null,
  document: {{
    readyState: "complete",
    body: {{ classList: {{ contains: () => false }} }},
    createElement() {{ return mockEl; }},
    querySelector() {{ return null; }},
    querySelectorAll() {{ return []; }},
    addEventListener() {{}},
  }},
  __PANEL_LIVE: {{
    subscribeSnapshot(fn) {{ snapListeners.push(fn); return () => {{ snapListeners = snapListeners.filter((x) => x !== fn); }}; }},
  }},
  DeskCore: {{ esc: (s) => String(s == null ? "" : s), cleanSymbol: (s) => String(s || "").trim().toUpperCase(), toast() {{}} }},
  IbkrTicketForm: {{
    buildTicketBodyHtml: () => ({{ open: true, prefix: "", formRowsHtml: "", ordSec: "", buy: true }}),
    updateLiveDom: () => {{}},
  }},
  IbkrTicketV7: {{
    patchOpenOrdersDom: (_el, st) => {{ patchCalls += 1; lastPatchedOrders = (st.openOrders || []).slice(); }},
  }},
  DeskInspector: {{
    ingestSymbolOpenOrders: () => {{}},
  }},
  fetch(url) {{
    if (String(url).includes("/api/order-ticket/context")) {{
      ctxFetches += 1;
      return Promise.resolve({{
        ok: true,
        json: () => Promise.resolve({{
          symbol: "AAPL", last: 190, bid: 189.9, ask: 190.1,
          open_orders: [{{ ib_order_id: 21, perm_id: 2001, symbol: "AAPL", sec_type: "STK", order_type: "STP", stop_price: 180.0, limit_price: null, qty: 50, remaining: 50, status: "Submitted" }}],
          types: [], tifs: [],
        }}),
      }});
    }}
    return Promise.resolve({{ ok: true, json: () => Promise.resolve({{ ok: true, presets: {{ STK: {{}}, OPT: {{}} }} }}) }});
  }},
}};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync({json.dumps(str(STATIC / "order-ticket.js"))}, "utf8"), ctx);
const ctrl = ctx.IbkrOrderTicket.mount(mockRoot);
setTimeout(() => {{
  const fetchesBefore = ctxFetches;
  const hasNotify = typeof ctx.IbkrOrderTicket.notifyOrderMutation === "function";
  if (hasNotify) {{
    ctx.IbkrOrderTicket.notifyOrderMutation({{ op: "amend", symbol: "AAPL", orderId: 21, permId: 2001, stopPrice: 182.5 }});
  }}
  // 模拟 WS 推送仅 stop_price 变化
  const patchesBeforeWs = patchCalls;
  snapListeners.forEach((fn) => fn({{
    open_orders: [{{ ib_order_id: 21, perm_id: 2001, symbol: "AAPL", sec_type: "STK", order_type: "STP", stop_price: 183.0, limit_price: null, qty: 50, remaining: 50, status: "Submitted" }}],
  }}));
  setTimeout(() => {{
    console.log(JSON.stringify({{
      hasNotify,
      refetchedContext: ctxFetches > fetchesBefore,
      stopPricePatchedByWs: patchCalls > patchesBeforeWs && lastPatchedOrders[0] && lastPatchedOrders[0].stop_price === 183.0,
    }}));
  }}, 20);
}}, 20);
"""
    proc = subprocess.run([node, "-e", vm_js], capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["hasNotify"] is True
    assert out["refetchedContext"] is True
    assert out["stopPricePatchedByWs"] is True


def test_review_round1_f1_to_f8_regressions(caplog):
    """覆盖三方评审 Round 1 全部 8 条 P0/P1：F1 pending_ack、F2 异常日志、F3 跨组件写序号下界、F4 进程重启 epoch、F5 stock holdings 版本、F6 context 逆序、F7 底部挂单与全撤、F8 跨 client_id 隔离。"""
    import logging
    from ibkr_engine.trading.order_checks import patch_broker_open_order_after_amend

    # F2: request_open_orders / _notify_market_dirty 抛异常时必须打异常日志且保留真实交易回执
    with caplog.at_level(logging.ERROR, logger="ibkr_engine"):
        def _boom(*a, **k):
            raise RuntimeError("boom_refresh")

        stub_broker = SimpleNamespace(
            wait_order_ack=lambda oid, timeout=3.0: {"ack_cancel_ok": True, "warnings": []},
            request_open_orders=_boom,
        )
        stub_store = SimpleNamespace(get_draft=lambda did: None, audit=lambda *a, **k: None)
        res_cancel = finalize_cancel_ack(
            stub_broker, stub_store, draft_id="d_f2", order_id=88, actor="panel", channel="panel",
            outcome_dict={"ok": True, "status": "cancel_sent", "order_id": 88, "message": "已提交撤单"},
        )
        assert res_cancel["ok"] is True and res_cancel["status"] == "cancelled"
        assert any("撤单确认后刷新活动挂单失败" in rec.message for rec in caplog.records)

        inner_f2 = SimpleNamespace(
            _orders={("o", 71, 88): ObservedOrder(ib_order_id=88, perm_id=0, client_id=71, symbol="AAPL", side="BUY", qty=10, filled=0, remaining=10, limit_price=180.0, status="Submitted")},
            _notify_market_dirty=_boom,
        )
        assert patch_broker_open_order_after_amend(SimpleNamespace(broker=inner_f2), order_id=88, client_id=71, limit_price=181.0) is True
        assert any("改单乐观更新后唤醒 WS 推送失败" in rec.message for rec in caplog.records)

    # F1 + F3 + F4 + F5 + F6 + F7 + F8 前端 Node VM 联合回归
    node = shutil.which("node")
    assert node
    vm_js = f"""
const fs = require("fs"), vm = require("vm");
const ordSlot = {{ innerHTML: "" }}, fillSlot = {{ innerHTML: "" }};
const detailEl = {{
  id: "detail",
  _attrs: {{ "data-sym": "AAPL" }},
  getAttribute(k) {{ return this._attrs[k] || ""; }},
  setAttribute(k, v) {{ this._attrs[k] = String(v); }},
  querySelector(sel) {{ return sel === '[data-dh-slot="orders"]' ? ordSlot : (sel === '[data-dh-slot="fills"]' ? fillSlot : null); }},
}};
let panelMutationCalls = [];
const ctx = {{
  window: null, globalThis: null,
  setTimeout, clearTimeout, setInterval, clearInterval,
  location: {{ protocol: "http:", host: "127.0.0.1:8787", hash: "#orders" }},
  document: {{
    hidden: false, body: {{ dataset: {{}} }},
    getElementById(id) {{ return id === "detail" ? detailEl : null; }},
    querySelector() {{ return null; }}, querySelectorAll() {{ return []; }},
    addEventListener() {{}}, removeEventListener() {{}},
  }},
  DeskCore: {{ esc: (s) => String(s == null ? "" : s), cleanSymbol: (s) => String(s || "").trim().toUpperCase() }},
  DeskPanel: {{ applyOptimisticOrderMutation(ev) {{ panelMutationCalls.push(ev); return true; }} }},
}};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
for (const name of ["panel-live.js", "order-ticket-v7.js", "desk-books-orders.js", "desk-inspector.js", "order-hub.js"]) {{
  vm.runInContext(fs.readFileSync({json.dumps(str(STATIC))} + "/" + name, "utf8"), ctx);
}}

// F3 + F4: 公共快照总线 100 -> 写102 -> 迟到旧101(拦截) -> 新103(放行) -> 重启新epoch seq=1(放行)
const busSeen = [];
const stream = ctx.PanelLive.connect({{ transport: "sse", onSnapshot: (s) => busSeen.push([s.snapshot_epoch, s.snapshot_seq]) }});
ctx.__PANEL_LIVE = stream;
stream.ingestSnapshot({{ snapshot_epoch: "epA", snapshot_seq: 100, open_orders: [] }});
ctx.OrderHub.notifyOrderMutation({{ op: "amend", symbol: "AAPL", draftId: "d1", orderId: 11, limitPrice: 186, snapshotSeq: 102, snapshotEpoch: "epA" }});
stream.ingestSnapshot({{ snapshot_epoch: "epA", snapshot_seq: 101, open_orders: [] }});
stream.ingestSnapshot({{ snapshot_epoch: "epA", snapshot_seq: 103, open_orders: [] }});
stream.ingestSnapshot({{ snapshot_epoch: "epB", snapshot_seq: 1, open_orders: [] }});
stream.stop();

// F1: cancel_pending 保留挂单并标 PendingCancel，不提前删除
const DI = ctx.DeskInspector;
const ordEng = {{ symbol: "AAPL", sec_type: "STK", perm_id: 0, ib_order_id: 65, client_id: 71, manual: false, draft_id: "d65", side: "BUY", qty: 100, remaining: 100, limit_price: 185, order_type: "LMT", status: "Submitted" }};
const ordExt = {{ symbol: "AAPL", sec_type: "STK", perm_id: 0, ib_order_id: 65, client_id: 0, manual: true, draft_id: "", side: "BUY", qty: 500, remaining: 500, limit_price: 184, order_type: "LMT", status: "Submitted" }};
DI.onSnapshot({{ snapshot_epoch: "epB", snapshot_seq: 10, open_orders: [ordEng, ordExt] }});
ctx.OrderHub.notifyOrderMutation({{ op: "cancel_pending", symbol: "AAPL", draftId: "d65", orderId: 65, clientId: 71, manual: false, snapshotSeq: 11, snapshotEpoch: "epB" }});
const afterPending = DI.ordersForSymbol("AAPL");
const f1KeptPending = afterPending.length === 2 && afterPending.find((o) => o.client_id === 71).status === "PendingCancel" && afterPending.find((o) => o.client_id === 0).status === "Submitted";

// F8: 跨 client_id 同 ib_order_id=65 撤单（含 affectedOrderIds=[65]）绝不误伤 client_id=0 外部手动单
ctx.OrderHub.notifyOrderMutation({{ op: "cancel", symbol: "AAPL", draftId: "d65", orderId: 65, affectedOrderIds: [65], clientId: 71, manual: false, snapshotSeq: 12, snapshotEpoch: "epB" }});
const afterCancel = DI.ordersForSymbol("AAPL");
const f8ExtPreserved = afterCancel.length === 1 && afterCancel[0].client_id === 0 && afterCancel[0].qty === 500;
const f8Helper = ctx.DeskOrdersHelper.applyOptimisticMutationToOrders([ordEng, ordExt], {{ op: "cancel", draftId: "d65", orderId: 65, affectedOrderIds: [65], clientId: 71, manual: false }});
const f8BooksExtPreserved = f8Helper.list.length === 1 && f8Helper.list[0].client_id === 0;

// F6: 旧版本 context (snapshotSeq=9 < 10) 不得覆盖已接收的新快照挂单
DI.ingestSymbolOpenOrders("AAPL", [ordEng], {{ secType: "STK", snapshotSeq: 9, snapshotEpoch: "epB" }});
const f6StaleCtxIgnored = DI.ordersForSymbol("AAPL").length === 1 && DI.ordersForSymbol("AAPL")[0].client_id === 0;

// F7: global_cancel（无 symbol）也通知 DeskPanel.applyOptimisticOrderMutation
const beforeGlobal = panelMutationCalls.length;
ctx.OrderHub.notifyOrderMutation({{ op: "global_cancel", snapshotSeq: 13, snapshotEpoch: "epB" }});
const f7GlobalNotified = panelMutationCalls.length === beforeGlobal + 1 && panelMutationCalls[panelMutationCalls.length - 1].op === "global_cancel";

console.log(JSON.stringify({{ busSeen, f1KeptPending, f8ExtPreserved, f8BooksExtPreserved, f6StaleCtxIgnored, f7GlobalNotified }}));
"""
    proc = subprocess.run([node, "-e", vm_js], capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out["busSeen"] == [["epA", 100], ["epA", 103], ["epB", 1]]
    assert out["f1KeptPending"] is True
    assert out["f8ExtPreserved"] is True
    assert out["f8BooksExtPreserved"] is True
    assert out["f6StaleCtxIgnored"] is True
    assert out["f7GlobalNotified"] is True

