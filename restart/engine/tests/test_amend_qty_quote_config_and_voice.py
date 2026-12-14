"""ADR-0017 回归测试：独立单改量+改价、括号/部分成交拦截、0ms 挂单合并、行情字段配置与本机语音失败关闭。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.constants import DraftState
from ibkr_engine.models import ObservedOrder, OrderIntent, Quote
from ibkr_engine.trading.order_ack import finalize_amend_ack
from ibkr_engine.web.app import create_app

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


def test_manual_order_amend_qty_partial_fill_and_linked_guard(engine, fake):
    object.__setattr__(engine.cfg, "trading_enabled", True)
    engine.start()
    fake.set_quotes([Quote(symbol="SNDK", bid=91.90, ask=91.91, last=91.91, con_id=7001)])
    fake._open_orders = [
        ObservedOrder(
            ib_order_id=-2, perm_id=234377854, client_id=0, symbol="SNDK", con_id=7001,
            side="SELL", qty=600.0, filled=0.0, remaining=600.0, order_type="LMT",
            limit_price=93.99, status="Submitted",
        ),
        ObservedOrder(
            ib_order_id=-3, perm_id=234377855, client_id=0, symbol="SNDK", con_id=7001,
            side="SELL", qty=600.0, filled=200.0, remaining=400.0, order_type="LMT",
            limit_price=94.50, status="Submitted",
        ),
        ObservedOrder(
            ib_order_id=-4, perm_id=234377856, client_id=0, symbol="SNDK", con_id=7001,
            side="SELL", qty=300.0, filled=0.0, remaining=300.0, order_type="LMT",
            limit_price=99.00, status="Submitted", oca_group="OCA_GRP_1",
        ),
    ]
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(client)

    # 1) 独立 TWS 手动单：同时改数量 (600 -> 400) 与限价 (93.99 -> 92.50)
    r_tok = client.post("/api/order-ticket/manual-order/234377854/amend-token", json={"limit_price": 92.50, "qty": 400}, headers=hdrs)
    assert r_tok.status_code == 200 and r_tok.json()["ok"]
    tok = r_tok.json()["token"]

    # 篡改数量必须被令牌指纹拦截
    r_tamper = client.post("/api/order-ticket/manual-order/234377854/amend", json={"confirmed": True, "confirm_token": tok, "limit_price": 92.50, "qty": 500}, headers=hdrs)
    assert r_tamper.status_code == 400

    tok2 = client.post("/api/order-ticket/manual-order/234377854/amend-token", json={"limit_price": 92.50, "qty": 400}, headers=hdrs).json()["token"]
    r_ok = client.post("/api/order-ticket/manual-order/234377854/amend", json={"confirmed": True, "confirm_token": tok2, "limit_price": 92.50, "qty": 400}, headers=hdrs)
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["ok"] is True and body["qty"] == 400.0 and body["remaining"] == 400.0 and body["limit_price"] == 92.50
    # 立即从快照读到新量价，且改单历史与 amend_count 同步落库（不漏记，同值回报不双记）
    snap_rows = [o for o in client.get("/api/snapshot").json()["open_orders"] if o["perm_id"] == 234377854]
    assert len(snap_rows) == 1 and snap_rows[0]["qty"] == 400.0 and snap_rows[0]["limit_price"] == 92.50
    assert snap_rows[0]["amend_count"] == 1
    # 模拟 IBKR openOrder 同值回报到达：幂等不双记
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=int(body["order_id"]), perm_id=234377854, client_id=0, symbol="SNDK", con_id=7001,
            side="SELL", qty=400.0, filled=0.0, remaining=400.0, order_type="LMT",
            limit_price=92.50, status="Submitted",
        )
    )
    snap_after_cb = [o for o in client.get("/api/snapshot").json()["open_orders"] if o["perm_id"] == 234377854]
    assert snap_after_cb[0]["amend_count"] == 1
    hist = client.get("/api/orders/history?perm_id=234377854&symbol=SNDK").json()
    events_txt = " | ".join(str(it.get("event") or "") for it in hist.get("timeline") or [])
    assert "92.5" in events_txt and "400" in events_txt, events_txt

    # 2) 部分成交单 (filled=200)：新总量 <= 200 拦截；新总量 350 放行且 remaining=150
    r_bad_q = client.post("/api/order-ticket/manual-order/234377855/amend-token", json={"limit_price": 94.00, "qty": 200}, headers=hdrs)
    assert r_bad_q.status_code == 400
    tok_pf = client.post("/api/order-ticket/manual-order/234377855/amend-token", json={"limit_price": 94.00, "qty": 350}, headers=hdrs).json()["token"]
    r_pf = client.post("/api/order-ticket/manual-order/234377855/amend", json={"confirmed": True, "confirm_token": tok_pf, "limit_price": 94.00, "qty": 350}, headers=hdrs)
    assert r_pf.status_code == 200 and r_pf.json()["qty"] == 350.0 and r_pf.json()["remaining"] == 150.0

    # 3) ADR-0028：OCA 关联单按 IBKR 规则放行改数量，且快照 can_amend_qty=True
    oca_snap = [o for o in client.get("/api/snapshot").json()["open_orders"] if o["perm_id"] == 234377856][0]
    assert oca_snap["can_amend_qty"] is True
    r_oca_qty = client.post("/api/order-ticket/manual-order/234377856/amend-token", json={"limit_price": 98.50, "qty": 200}, headers=hdrs)
    assert r_oca_qty.status_code == 200 and r_oca_qty.json()["ok"]
    r_oca_exec = client.post(
        "/api/order-ticket/manual-order/234377856/amend",
        json={"confirmed": True, "confirm_token": r_oca_qty.json()["token"], "limit_price": 98.50, "qty": 200},
        headers=hdrs,
    )
    assert r_oca_exec.status_code == 200 and r_oca_exec.json()["qty"] == 200.0
    r_oca_px = client.post("/api/order-ticket/manual-order/234377856/amend-token", json={"limit_price": 98.20}, headers=hdrs)
    assert r_oca_px.status_code == 200


class _MockGateway:
    def __init__(self):
        self.calls = []
        self._next_id = 96000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        cur = self._next_id
        self._next_id += 1
        return cur

    def _place(self, order_id, contract, order):
        self.calls.append((order_id, contract, order))

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", order_id, manual))


def test_engine_draft_amend_qty_and_async_reject_rollback(engine, fake):
    object.__setattr__(engine.cfg, "trading_enabled", True)
    gw = _MockGateway()
    engine.order_client = gw
    engine.start()
    fake.set_quotes([Quote(symbol="AAPL", bid=190.0, ask=190.1, last=190.05, con_id=265598)])
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="amend-qty-test-1", strategy_id="manual", rule_id="ticket",
            symbol="AAPL", con_id=265598, side="BUY", qty=100.0, order_type="LMT",
            limit_price=188.0, reason="test", target_qty=100.0, current_qty=0.0,
            notional_usd=18800.0, extra={"source": "ticket", "sec_type": "STK", "tif": "DAY"},
        )
    )
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM)
    engine.store.transition(draft.id, DraftState.SUBMITTED, ib_order_id=501)
    fake._open_orders = [
        ObservedOrder(
            ib_order_id=501, perm_id=50101, client_id=engine.cfg.ib_client_id, symbol="AAPL", con_id=265598,
            side="BUY", qty=100.0, filled=0.0, remaining=100.0, order_type="LMT",
            limit_price=188.0, status="Submitted",
        )
    ]
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(client)

    r_inf = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "amend", "order_id": "501", "limit_price": 189.0, "qty": "Infinity"}, headers=hdrs)
    assert r_inf.status_code == 400
    tok_r = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "amend", "order_id": "501", "limit_price": 189.0, "qty": 150}, headers=hdrs)
    assert tok_r.status_code == 200 and tok_r.json()["ok"]
    tok = tok_r.json()["token"]
    am_r = client.post(f"/api/order-ticket/order/{draft.id}/amend", json={"confirmed": True, "confirm_token": tok, "order_id": "501", "limit_price": 189.0, "qty": 150}, headers=hdrs)
    assert am_r.status_code == 200 and am_r.json()["ok"] is True, am_r.text
    updated = engine.store.get_draft(draft.id)
    assert updated.qty == 150.0 and fake.open_orders()[0].qty == 150.0 and fake.open_orders()[0].limit_price == 189.0
    assert len(gw.calls) == 1 and float(gw.calls[0][2].totalQuantity) == 150.0

    # 验证 IBKR 异步拒单时 finalize_amend_ack 回滚 draft.qty
    class _RejectBroker:
        def wait_order_ack(self, oid, timeout=3.0):
            return {"accepted": False, "hard_reject": "Error 201 保证金不足", "errors": [], "warnings": []}

        def request_open_orders(self, force=False):
            return True

    rb = finalize_amend_ack(
        _RejectBroker(), engine.store, draft_id=draft.id, order_id=501, actor="panel",
        outcome_dict={"ok": True, "status": "amended", "order_id": 501, "message": "已提交改单"},
        prev_extra={}, prev_qty=100.0, prev_notional=18800.0,
    )
    assert rb["ok"] is False and engine.store.get_draft(draft.id).qty == 100.0


def test_frontend_bbo_alignment_quote_config_and_inspector_order_merge():
    node = shutil.which("node")
    assert node
    script = f"""
const fs = require("fs");
const vm = require("vm");
const store = {{}};
const ctx = {{
  window: null,
  globalThis: null,
  console,
  localStorage: {{
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => {{ store[k] = String(v); }},
    removeItem: (k) => {{ delete store[k]; }},
  }},
}};
ctx.window = ctx;
ctx.globalThis = ctx;
vm.createContext(ctx);
for (const name of ["desk-inspector.js", "desk-longbridge.js", "order-modal-views.js", "order-ticket-v7.js", "voice-ptt.js"]) {{
  vm.runInContext(fs.readFileSync({json.dumps(str(STATIC))} + "/" + name, "utf8"), ctx);
}}
// 1) Codex 探针回归：新单标的列表（含空数组）必须覆盖旧快照，且 0ms 乐观更新立即生效
const d = ctx.DeskInspector;
d.onSnapshot({{ open_orders: [{{ symbol: "XYZ", perm_id: 901, qty: 100, remaining: 100, limit_price: 50 }}] }});
d.ingestSymbolOpenOrders("XYZ", [{{ symbol: "XYZ", perm_id: 901, qty: 60, remaining: 60, limit_price: 51 }}]);
const afterShrink = d.ordersForSymbol("XYZ").map((o) => o.qty);
d.applyOptimisticAmend({{ symbol: "XYZ", permId: 901, qty: 45, limitPrice: 52.5 }});
const afterOpt = d.ordersForSymbol("XYZ")[0];
d.ingestSymbolOpenOrders("XYZ", []);
const afterEmpty = d.ordersForSymbol("XYZ");

// 2) BBO 3 列节点与分段开关默认「交易」在左
const bboHtml = d.bboStripHtml({{ bid: 46.62, bid_size: 500, ask: 46.64, ask_size: 2700 }});
const barHtml = d.modeBarHtml();

// 3) 行情指标可配置与自定义排序：默认 16 项、无大笔/业绩披露/货币，支持上下移动/拖拽排序、勾选保留顺序与恢复默认
const lb = ctx.DeskLongbridge;
const defFields = lb.getQuoteFieldConfig();
const facts1 = lb.factsHtml({{ quote: {{ open: 88.03, prev: 89.6 }}, metrics: {{}} }});
lb.setQuoteFieldConfig(["市净率", "今开"]);
const facts2 = lb.factsHtml({{ quote: {{ open: 88.03, prev: 89.6 }}, metrics: {{ pb: 5.84 }} }});
const pbFirst = facts2.indexOf(">市净率<") < facts2.indexOf(">今开<");
const resetAfterSet = lb.resetQuoteFieldConfig();
lb.moveQuoteField("市净率", -15);
const factsMoved = lb.factsHtml({{ quote: {{ open: 88.03, prev: 89.6 }}, metrics: {{ pb: 5.84 }} }});
const movedFirst = lb.getQuoteFieldConfig()[0];
const movedOrderRendered = factsMoved.indexOf(">市净率<") < factsMoved.indexOf(">今开<");
lb.reorderQuoteField("昨收", "今开");
const reorderedCfg = lb.getQuoteFieldConfig();
const reorderedBeforeOpen = reorderedCfg.indexOf("昨收") < reorderedCfg.indexOf("今开");
lb.resetQuoteFieldConfig();
// F6: 拖拽前3项 ["今开", "最高", "最低"]：向下非相邻拖、向下相邻拖、向上相邻拖、向上非相邻拖
lb.reorderQuoteField("今开", "最低");
const downNonAdjTop3 = lb.getQuoteFieldConfig().slice(0, 3);
lb.reorderQuoteField("最高", "今开");
const downAdjTop3 = lb.getQuoteFieldConfig().slice(0, 3);
lb.reorderQuoteField("今开", "最高");
const upAdjTop3 = lb.getQuoteFieldConfig().slice(0, 3);
lb.reorderQuoteField("最低", "今开");
const upNonAdjTop3 = lb.getQuoteFieldConfig().slice(0, 3);
const resetFields = lb.resetQuoteFieldConfig();

// 4) 新版修改委托弹窗：隐藏负单号 -2、卖出用 dir-sell/tsell、括号单禁改量
const v7 = ctx.IbkrTicketV7;
const sellHtml = v7.buildAmendModalHtml(
  {{ manual: true, permId: 234377854, orderId: -2, symbol: "SNDK", side: "SELL", qty: 600, totalQty: 600, limitPrice: 93.99, orderType: "LMT", tif: "GTC" }},
  {{ sideZh: () => "卖出", typeZh: () => "限价" }}
);
const ocaHtml = v7.buildAmendModalHtml(
  {{ manual: true, permId: 234377856, orderId: -4, symbol: "SNDK", side: "SELL", qty: 300, totalQty: 300, limitPrice: 99, ocaGroup: "OCA1", orderType: "LMT" }},
  {{ sideZh: () => "卖出", typeZh: () => "限价" }}
);

console.log(JSON.stringify({{
  afterShrink, afterOptQty: afterOpt.qty, afterOptPx: afterOpt.limit_price, afterEmptyLen: afterEmpty.length,
  hasPxV: bboHtml.includes('class="ask px-v"') && bboHtml.includes('class="bid px-v"'),
  ticketFirst: barHtml.indexOf('data-insp-mode="ticket"') < barHtml.indexOf('data-insp-mode="quote"'),
  defCount: defFields.length,
  noDeadRows: !facts1.includes("大笔") && !facts1.includes("业绩披露") && !facts1.includes("货币"),
  hasCfgBtn: facts1.includes("data-qg-cfg-toggle"),
  hasMoveBtns: facts1.includes('data-qg-move="up"') && facts1.includes('data-qg-row='),
  customCount: (facts2.match(/class="k"/g) || []).length,
  pbFirst,
  movedFirst,
  movedOrderRendered,
  reorderedBeforeOpen,
  downNonAdjTop3,
  downAdjTop3,
  upAdjTop3,
  upNonAdjTop3,
  resetCount: resetFields.length,
  resetAfterSetCount: resetAfterSet.length,
  hidesNegId: !sellHtml.includes("-2") && sellHtml.includes("dir-sell") && sellHtml.includes("otok tsell"),
  ocaUnlockedQty: ocaHtml.includes('id="omAmendQty"') && !ocaHtml.includes("关联单锁定") && !ocaHtml.includes(" disabled") && !ocaHtml.includes("ot-amend-guard") && ocaHtml.includes("dlg-close"),
  hasTicketMicFn: typeof ctx.VoicePTT.toggleTicketRecord === "function",
}}));
"""
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    res = json.loads(proc.stdout.strip())
    assert res["afterShrink"] == [60]
    assert res["afterOptQty"] == 45 and res["afterOptPx"] == 52.5
    assert res["afterEmptyLen"] == 0
    assert res["hasPxV"] is True
    assert res["ticketFirst"] is True
    assert res["defCount"] == 16 and res["resetCount"] == 16 and res["resetAfterSetCount"] == 16
    assert res["noDeadRows"] is True and res["hasCfgBtn"] is True and res["hasMoveBtns"] is True
    assert res["customCount"] == 2
    assert res["pbFirst"] is True and res["movedFirst"] == "市净率" and res["movedOrderRendered"] is True
    assert res["reorderedBeforeOpen"] is True
    assert res["downNonAdjTop3"] == ["最高", "今开", "最低"]
    assert res["downAdjTop3"] == ["最高", "今开", "最低"]
    assert res["upAdjTop3"] == ["今开", "最高", "最低"]
    assert res["upNonAdjTop3"] == ["最低", "今开", "最高"]
    assert res["hidesNegId"] is True and res["ocaUnlockedQty"] is True and res["hasTicketMicFn"] is True


def test_adr0028_linked_child_qty_oca_type_rollback_reconcile_and_ui_five_items(engine, fake):
    """ADR-0028 全量回归：主单全成后子单减量、oca_type 1/2/3 保真与未知拒单、按腿局部回滚、reconcile seq_ok、clientId=0 拓扑防篡改与 5 项 UI 改进。"""
    from types import SimpleNamespace
    from ibkr_engine.trading.bracket import save_record
    from ibkr_engine.trading.order_checks import verify_bound_manual_order_terms
    from ibkr_engine.trading.reconcile import mark_pending_op_reconcile, reconcile_pending_drafts

    object.__setattr__(engine.cfg, "trading_enabled", True)
    gw = _MockGateway()
    engine.order_client = gw
    engine.start()
    fake.set_quotes([Quote(symbol="ANT", bid=116.80, ask=116.88, last=116.86, con_id=88001)])

    # 1) 3 腿括号单：主单已完全成交 (filled_qty=100)，止盈子单 #66 未成交 (filled=0) 且 oca_type=2，允许减量 100 -> 50 并保留 ocaType=2
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="adr0028-bracket-1", strategy_id="manual", rule_id="ticket",
            symbol="ANT", con_id=88001, side="BUY", qty=100.0, order_type="LMT",
            limit_price=116.80, reason="test", target_qty=100.0, current_qty=0.0,
            notional_usd=11680.0,
            extra={
                "source": "ticket", "sec_type": "STK", "tif": "GTC", "bracket": True,
                "legs": [
                    {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 100.0, "limit_price": 116.80, "notional_usd": 11680.0},
                    {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 100.0, "limit_price": 118.80, "notional_usd": 11880.0, "outside_rth": True},
                    {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 100.0, "limit_price": 115.00, "stop_price": 115.20, "notional_usd": 11500.0, "outside_rth": True},
                ],
            },
        )
    )
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM)
    engine.store.transition(draft.id, DraftState.SUBMITTED, ib_order_id=65)
    engine.store.transition(draft.id, DraftState.FILLED, ib_order_id=65)
    engine.store.conn.execute("UPDATE drafts SET filled_qty = 100.0 WHERE id = ?", (draft.id,))
    engine.store.conn.commit()
    save_record(
        engine.store,
        draft.id,
        {
            "parent": {"order_id": 65, "perm_id": 6501, "status": "Filled"},
            "take_profit": {"order_id": 66, "perm_id": 6601, "status": "Submitted"},
            "stop_loss": {"order_id": 67, "perm_id": 6701, "status": "Submitted"},
        },
    )
    fake._open_orders = [
        ObservedOrder(
            ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
            symbol="ANT", con_id=88001, side="SELL", qty=100.0, filled=0.0, remaining=100.0,
            order_type="LMT", limit_price=118.80, tif="GTC", outside_rth=True,
            oca_group="6501", oca_type=2, parent_id=0, status="Submitted",
        ),
        ObservedOrder(
            ib_order_id=67, perm_id=6701, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
            symbol="ANT", con_id=88001, side="SELL", qty=100.0, filled=0.0, remaining=100.0,
            order_type="STP LMT", limit_price=115.00, aux_price=115.20, tif="GTC", outside_rth=True,
            oca_group="6501", oca_type=2, parent_id=0, status="Submitted",
        ),
    ]
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(client)

    tok_r = client.post(
        f"/api/order-ticket/confirm-token/{draft.id}",
        json={"action": "amend", "order_id": "66", "limit_price": 119.00, "qty": 50},
        headers=hdrs,
    )
    assert tok_r.status_code == 200 and tok_r.json()["ok"], tok_r.text
    am_r = client.post(
        f"/api/order-ticket/order/{draft.id}/amend",
        json={"confirmed": True, "confirm_token": tok_r.json()["token"], "order_id": "66", "limit_price": 119.00, "qty": 50},
        headers=hdrs,
    )
    assert am_r.status_code == 200 and am_r.json()["ok"] is True, am_r.text
    assert len(gw.calls) == 1
    sent_oid, _sent_c, sent_ord = gw.calls[0]
    assert sent_oid == 66 and float(sent_ord.totalQuantity) == 50.0
    assert sent_ord.ocaGroup == "6501" and int(sent_ord.ocaType) == 2 and int(sent_ord.parentId) == 0

    # 2) 按腿局部回滚：先将止损腿改为 80，再模拟止盈腿异步拒单回滚，止损腿 80 绝不被覆盖
    cur_d = engine.store.get_draft(draft.id)
    ex = dict(cur_d.extra or {})
    ex["legs"] = [({**it, "qty": 80.0} if it.get("role") == "stop" else it) for it in ex["legs"]]
    engine.store.set_extra(draft.id, ex)

    class _RejectBroker:
        def wait_order_ack(self, oid, timeout=3.0):
            return {"accepted": False, "hard_reject": "Error 201 拒绝", "errors": [], "warnings": []}
        def request_open_orders(self, force=False):
            return True

    rb = finalize_amend_ack(
        _RejectBroker(), engine.store, draft_id=draft.id, order_id=66, actor="panel",
        outcome_dict={"ok": True, "status": "amended", "order_id": 66, "message": "已提交改止盈"},
        amended_role="take_profit",
        prev_leg={"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 100.0, "limit_price": 118.80, "notional_usd": 11880.0, "outside_rth": True},
    )
    assert rb["ok"] is False
    legs_after = {it["role"]: it["qty"] for it in engine.store.get_draft(draft.id).extra["legs"]}
    assert legs_after["take_profit"] == 100.0 and legs_after["stop"] == 80.0

    # 3) 实盘非空 OCA 组但 oca_type=0 未知时 Fail-Closed 拒绝
    fake.enforce_known_oca_type = True
    fake._open_orders[0] = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
        symbol="ANT", con_id=88001, side="SELL", qty=100.0, filled=0.0, remaining=100.0,
        order_type="LMT", limit_price=118.80, tif="GTC", outside_rth=True,
        oca_group="6501", oca_type=0, parent_id=0, status="Submitted",
    )
    tok_u = client.post(
        f"/api/order-ticket/confirm-token/{draft.id}",
        json={"action": "amend", "order_id": "66", "limit_price": 119.20, "qty": 60},
        headers=hdrs,
    ).json()["token"]
    am_u = client.post(
        f"/api/order-ticket/order/{draft.id}/amend",
        json={"confirmed": True, "confirm_token": tok_u, "order_id": "66", "limit_price": 119.20, "qty": 60},
        headers=hdrs,
    )
    assert am_u.json()["ok"] is False and "OCA 类型未知" in am_u.json()["message"]

    # 4) clientId=0 拓扑三元组核验：ocaType=0 或 ocaGroup 变动必须拒单
    bad_ord = SimpleNamespace(permId=99, action="SELL", orderType="LMT", totalQuantity=100, lmtPrice=10.0, auxPrice=0.0, parentId=0, ocaGroup="G1", ocaType=0)
    assert "OCA 类型未知" in verify_bound_manual_order_terms(SimpleNamespace(conId=1), bad_ord, perm_id=99, target_con_id=1, qty=50, expected_terms={"orig_parent_id": 0, "orig_oca_group": "G1", "orig_oca_type": 2})
    tamper_ord = SimpleNamespace(permId=99, action="SELL", orderType="LMT", totalQuantity=100, lmtPrice=10.0, auxPrice=0.0, parentId=12, ocaGroup="G1", ocaType=2)
    assert "父单关联" in verify_bound_manual_order_terms(SimpleNamespace(conId=1), tamper_ord, perm_id=99, target_con_id=1, qty=50, expected_terms={"orig_parent_id": 0, "orig_oca_group": "G1", "orig_oca_type": 2})

    # 5) reconcile 要求 seq_ok 后才确认改单生效并同步子腿 qty
    fake._orders_snapshot_seq = 5
    fake._open_orders[0] = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
        symbol="ANT", con_id=88001, side="SELL", qty=60.0, filled=0.0, remaining=60.0,
        order_type="LMT", limit_price=119.20, tif="GTC", outside_rth=True,
        oca_group="6501", oca_type=2, parent_id=0, status="Submitted",
    )
    mark_pending_op_reconcile(engine.store, draft.id, op="amend", order_id=66, error="timeout", ts="2026-12-14T13:00:00+00:00", broker=fake, expected_lmt=119.20, expected_qty=60, role="take_profit")
    assert reconcile_pending_drafts(engine.store, fake, engine_client_id=engine.cfg.ib_client_id) == 0
    fake._orders_snapshot_seq = 6
    assert reconcile_pending_drafts(engine.store, fake, engine_client_id=engine.cfg.ib_client_id) == 1
    legs_synced = {it["role"]: it["qty"] for it in engine.store.get_draft(draft.id).extra["legs"]}
    assert legs_synced["take_profit"] == 60.0

    # 6) 其余 4 项 UI 门禁：底部贴边微手柄、childRth 默认勾选与 OPG/OPT 隔离、持仓左置低干扰、挂单 276px + flex:none
    html_tpl = (STATIC.parent / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert 'id="btn-bottom-expand"' in html_tpl and 'bottom-collapsed' in html_tpl
    desk_css = (STATIC / "desk.css").read_text(encoding="utf-8")
    ot_css = (STATIC / "order-ticket.css").read_text(encoding="utf-8")
    sd_css = (STATIC / "stock-detail.css").read_text(encoding="utf-8")
    sd_js = (STATIC / "stock-detail-chart.js").read_text(encoding="utf-8")
    assert ".dh-ord-slot .ot-ord-list { max-height: 276px; }" in desk_css
    assert ".ot-ord-list { max-height: 276px;" in ot_css and ".ot-ord-grp { flex: none;" in ot_css
    assert 'kind === "cost" ? (plotL + 6)' in sd_js and "sd-ref-t-cost" in sd_css
    node = shutil.which("node")
    assert node
    vm_check = f"""
const fs = require("fs"), vm = require("vm");
const ctx = {{ window: null, globalThis: null }};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync({json.dumps(str(STATIC / "order-ticket-opt.js"))}, "utf8"), ctx);
const opt = ctx.IbkrOptionTicket;
const pBracket = opt.buildOrderPayload({{ symbol: "ANT", secType: "STK", side: "buy", intent: "open", qty: 100, type: "LMT", lmt: 116.8, tif: "GTC", rth: true, childRth: true, tp: true, tpPx: 118.8, sl: false, conds: [] }}, true);
const pOpg = opt.buildOrderPayload({{ symbol: "ANT", secType: "STK", side: "buy", intent: "open", qty: 100, type: "LMT", lmt: 116.8, tif: "OPG", rth: false, childRth: true, tp: false, sl: false, conds: [] }}, false);
const pOpt = opt.buildOrderPayload({{ symbol: "ANT", secType: "OPT", side: "buy", intent: "open", qty: 1, type: "LMT", lmt: 2.0, tif: "GTC", rth: false, childRth: true, tp: true, tpPx: 3.0, sl: false, conds: [] }}, true);
console.log(JSON.stringify({{ b: pBracket.child_outside_rth, opg: pOpg.child_outside_rth, opt: pOpt.child_outside_rth }}));
"""
    p = subprocess.run([node, "-e", vm_check], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout.strip())
    assert out == {"b": True, "opg": False, "opt": False}


def test_dual_review_fixes_b_f1_to_c_f2(engine, fake):
    """回归覆盖双审 10 项修复（B-F1..B-F8, C-F1..C-F2）。"""
    import json
    import shutil
    import subprocess
    from ibkr_engine.ib.ibapi_orders_execs import _merge_order
    from ibkr_engine.models import DraftState, ObservedOrder, OrderIntent, Quote
    from ibkr_engine.trading.bracket import save_record
    from ibkr_engine.trading.order_ack import finalize_amend_ack
    from ibkr_engine.trading.reconcile import mark_pending_op_reconcile, reconcile_pending_drafts

    # B-F2: openOrder (from_status=False) 不得被旧 oca_type=2 遮蔽；orderStatus (from_status=True) 保留旧拓扑
    prev_ord = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=71, order_ref="d1", symbol="ANT", con_id=88001,
        side="SELL", qty=100.0, filled=0.0, remaining=100.0, order_type="LMT", limit_price=118.8,
        tif="GTC", outside_rth=True, oca_group="6501", oca_type=2, parent_id=65, status="Submitted",
    )
    inc_unknown = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=71, order_ref="d1", symbol="ANT", con_id=88001,
        side="SELL", qty=100.0, filled=0.0, remaining=100.0, order_type="LMT", limit_price=118.8,
        tif="GTC", outside_rth=True, oca_group="6501", oca_type=0, parent_id=0, status="Submitted",
    )
    m_open = _merge_order(prev_ord, inc_unknown, from_status=False)
    assert m_open.oca_type == 0 and m_open.parent_id == 0
    m_status = _merge_order(prev_ord, inc_unknown, from_status=True)
    assert m_status.oca_type == 2 and m_status.parent_id == 65

    # 构造 engine + draft 用于 B-F1 / C-F1 / B-F3 / B-F4 / B-F5 / B-F6 / B-F7
    object.__setattr__(engine.cfg, "trading_enabled", True)
    gw = _MockGateway()
    engine.order_client = gw
    engine.start()
    fake.set_quotes([Quote(symbol="ANT", bid=116.80, ask=116.88, last=116.84, con_id=88001)])
    draft, _ = engine.store.create_draft(
        OrderIntent(
            idempotency_key="dual-review-fixes-1", strategy_id="manual", rule_id="ticket",
            symbol="ANT", con_id=88001, side="BUY", qty=100.0, order_type="LMT",
            limit_price=116.80, reason="review-fixes", target_qty=100.0, current_qty=0.0,
            notional_usd=11680.0,
            extra={
                "source": "ticket", "sec_type": "STK", "tif": "GTC", "outside_rth": True, "bracket": True,
                "oca_group": "stale-local-oca",
                "legs": [
                    {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 100.0, "limit_price": 116.80, "notional_usd": 11680.0},
                    {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 100.0,
                     "limit_price": 118.80, "notional_usd": 11880.0, "outside_rth": True},
                    {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 100.0,
                     "limit_price": 115.00, "stop_price": 115.20, "notional_usd": 11500.0, "outside_rth": True},
                ],
            },
        )
    )
    engine.store.transition(draft.id, DraftState.PENDING_CONFIRM)
    engine.store.transition(draft.id, DraftState.SUBMITTED, ib_order_id=65)
    save_record(
        engine.store,
        draft.id,
        {
            "parent": {"order_id": 65, "perm_id": 6501, "status": "Submitted"},
            "take_profit": {"order_id": 66, "perm_id": 6601, "status": "Submitted"},
            "stop_loss": {"order_id": 67, "perm_id": 6701, "status": "Submitted"},
        },
    )
    # B-F1 + C-F1 + B-F3: 券商 live qty 已被 IBKR 自动缩为 60，live oca_group 为 "6501"；
    # 执行仅改价（不传 qty），必须发送 live qty=60 且优先使用 live oca_group="6501"
    fake._open_orders = [
        ObservedOrder(
            ib_order_id=65, perm_id=6501, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
            symbol="ANT", con_id=88001, side="BUY", qty=60.0, filled=0.0, remaining=60.0,
            order_type="LMT", limit_price=116.80, tif="GTC", outside_rth=True,
            oca_group="", oca_type=0, parent_id=0, status="Submitted",
        ),
        ObservedOrder(
            ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
            symbol="ANT", con_id=88001, side="SELL", qty=60.0, filled=0.0, remaining=60.0,
            order_type="LMT", limit_price=118.80, tif="GTC", outside_rth=True,
            oca_group="6501", oca_type=2, parent_id=65, status="Submitted",
        ),
    ]
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(client)

    # 父单仅改价：不传 qty，应发送 live qty=60 而非陈旧草稿 100
    t_p = client.post(
        f"/api/order-ticket/confirm-token/{draft.id}",
        json={"action": "amend", "order_id": "65", "limit_price": 116.90},
        headers=hdrs,
    ).json()["token"]
    r_p = client.post(
        f"/api/order-ticket/order/{draft.id}/amend",
        json={"confirmed": True, "confirm_token": t_p, "order_id": "65", "limit_price": 116.90},
        headers=hdrs,
    )
    assert r_p.json()["ok"] is True, r_p.text
    assert len(gw.calls) == 1 and float(gw.calls[0][2].totalQuantity) == 60.0

    # 子单仅改价：不传 qty，应发送 live qty=60 且 ocaGroup=="6501"（覆盖 stale-local-oca）
    t_c = client.post(
        f"/api/order-ticket/confirm-token/{draft.id}",
        json={"action": "amend", "order_id": "66", "limit_price": 119.10},
        headers=hdrs,
    ).json()["token"]
    r_c = client.post(
        f"/api/order-ticket/order/{draft.id}/amend",
        json={"confirmed": True, "confirm_token": t_c, "order_id": "66", "limit_price": 119.10},
        headers=hdrs,
    )
    assert r_c.json()["ok"] is True, r_c.text
    assert len(gw.calls) == 2
    assert float(gw.calls[1][2].totalQuantity) == 60.0
    assert gw.calls[1][2].ocaGroup == "6501" and int(gw.calls[1][2].ocaType) == 2

    # B-F4: finalize_amend_ack 回传数量与申请不一致时，标记 qty_mismatch=True、ack_state=mismatch_reconcile 并触发 reqOpenOrders
    class _MismatchBroker:
        def __init__(self):
            self.req_calls = 0
        def wait_order_ack(self, oid, timeout=3.0):
            return {"accepted": True, "observed": {"limit_price": 119.10, "aux_price": None, "qty": 60.0}, "warnings": []}
        def request_open_orders(self, force=False):
            self.req_calls += 1
            return True

    mb = _MismatchBroker()
    res_mm = finalize_amend_ack(
        mb, engine.store, draft_id=draft.id, order_id=66, actor="panel",
        outcome_dict={"ok": True, "status": "amended", "order_id": 66, "message": "已改止盈"},
        expected_limit=119.10, expected_qty=80.0, amended_role="take_profit",
    )
    assert res_mm["qty_mismatch"] is True and res_mm["ack_state"] == "mismatch_reconcile"
    assert mb.req_calls == 1
    d_mm = engine.store.get_draft(draft.id)
    pend_mm = (d_mm.extra or {}).get("pending_ops_reconcile") or {}
    assert "amend:66" in pend_mm and pend_mm["amend:66"]["role"] == "take_profit"
    assert float(pend_mm["amend:66"]["expected_qty"]) == 60.0
    assert str(pend_mm["amend:66"]["error"]).startswith("qty_mismatch:")
    # 后续快照推进后，reconcile 将目标腿收敛到券商实际 qty=60 并清理待核对状态
    fake._orders_snapshot_seq = 5
    fake._open_orders[1] = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
        symbol="ANT", con_id=88001, side="SELL", qty=60.0, filled=0.0, remaining=60.0,
        order_type="LMT", limit_price=119.10, tif="GTC", outside_rth=True,
        oca_group="6501", oca_type=2, parent_id=65, status="Submitted",
    )
    assert reconcile_pending_drafts(engine.store, fake, engine_client_id=engine.cfg.ib_client_id) == 1
    d_mm_after = engine.store.get_draft(draft.id)
    assert not (d_mm_after.extra or {}).get("pending_ops_reconcile")
    tp_mm = [it for it in d_mm_after.extra["legs"] if it.get("role") == "take_profit"][0]
    assert float(tp_mm["qty"]) == 60.0

    # B-F5: 条件回滚——若目标腿已被更新的改单改到 75@120.00，旧改单(expected 60@119.10)的异步拒单不得覆盖 75
    cur_d = engine.store.get_draft(draft.id)
    ex_new = dict(cur_d.extra or {})
    ex_new["legs"] = [
        ({**it, "qty": 75.0, "limit_price": 120.00} if it.get("role") == "take_profit" else it)
        for it in ex_new["legs"]
    ]
    engine.store.set_extra(draft.id, ex_new)

    class _RejB:
        def wait_order_ack(self, oid, timeout=3.0):
            return {"accepted": False, "hard_reject": "Error 201", "warnings": []}
        def request_open_orders(self, force=False):
            return True

    finalize_amend_ack(
        _RejB(), engine.store, draft_id=draft.id, order_id=66, actor="panel",
        outcome_dict={"ok": True, "status": "amended", "order_id": 66, "message": "旧改单"},
        expected_limit=119.10, expected_qty=60.0, amended_role="take_profit",
        prev_leg={"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 100.0, "limit_price": 118.80, "notional_usd": 11880.0, "outside_rth": True},
    )
    tp_after = [it for it in engine.store.get_draft(draft.id).extra["legs"] if it.get("role") == "take_profit"][0]
    assert float(tp_after["qty"]) == 75.0 and float(tp_after["limit_price"]) == 120.00

    # B-F6 + B-F7: 遗留 pending 记录缺少 role 时按 order_id 推导 role="take_profit"，且同步更新 notional_usd
    fake._orders_snapshot_seq = 10
    fake._open_orders[1] = ObservedOrder(
        ib_order_id=66, perm_id=6601, client_id=engine.cfg.ib_client_id, order_ref=draft.id,
        symbol="ANT", con_id=88001, side="SELL", qty=50.0, filled=0.0, remaining=50.0,
        order_type="LMT", limit_price=121.00, tif="GTC", outside_rth=True,
        oca_group="6501", oca_type=2, parent_id=65, status="Submitted",
    )
    mark_pending_op_reconcile(
        engine.store, draft.id, op="amend", order_id=66, error="timeout",
        ts="2026-12-14T13:00:00+00:00", broker=fake, expected_lmt=121.00, expected_qty=50,
    )
    # 模拟旧记录不含 role 字段
    d_pend = engine.store.get_draft(draft.id)
    ex_p = dict(d_pend.extra or {})
    ex_p["pending_ops_reconcile"]["amend:66"].pop("role", None)
    engine.store.set_extra(draft.id, ex_p)
    fake._orders_snapshot_seq = 11
    assert reconcile_pending_drafts(engine.store, fake, engine_client_id=engine.cfg.ib_client_id) == 1
    tp_rec = [it for it in engine.store.get_draft(draft.id).extra["legs"] if it.get("role") == "take_profit"][0]
    assert float(tp_rec["qty"]) == 50.0 and abs(float(tp_rec["notional_usd"]) - 6050.0) < 1e-3

    # B-F8 + C-F2: 前端 DeskInspector 跨 clientId 同 orderId 隔离 + 改父单缩量超子单余量警告
    node = shutil.which("node")
    assert node
    vm_js = f"""
const fs = require("fs"), vm = require("vm");
function mkEl(val) {{
  return {{
    value: val == null ? "" : String(val),
    textContent: "",
    innerHTML: "",
    className: "",
    hidden: false,
    disabled: false,
    listeners: {{}},
    appendChild() {{}},
    addEventListener(ev, fn) {{ this.listeners[ev] = fn; }},
  }};
}}
const boxEl = mkEl(""), diffEl = mkEl(""), qEl = mkEl("160"), lEl = mkEl("118.80"), okEl = mkEl("");
const els = {{
  ".ot-amend-box": boxEl,
  "#omAmendLiveDiff": diffEl,
  "#omAmendQty": qEl,
  "#omAmendLmt": lEl,
  '[data-ma="ok"]': okEl,
}};
const modalEl = {{ querySelector(sel) {{ return els[sel] || null; }} }};
const ctx = {{
  window: null, globalThis: null,
  document: {{
    getElementById() {{ return null; }},
    querySelector() {{ return null; }},
    querySelectorAll() {{ return []; }},
    createElement() {{ return mkEl(""); }},
  }},
  DeskCore: {{ esc: (s) => String(s), fmtPx: (n) => Number(n).toFixed(2), fmtPnl: (n) => String(n), pctOf: () => "" }},
}};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync({json.dumps(str(STATIC / "desk-inspector.js"))}, "utf8"), ctx);
ctx.DeskInspector.onSnapshot({{
  open_orders: [
    {{ ib_order_id: 65, client_id: 0, con_id: 88001, symbol: "ANT", side: "BUY", remaining: 500, qty: 500, status: "Submitted" }},
    {{ ib_order_id: 65, client_id: 71, con_id: 88001, symbol: "ANT", side: "BUY", remaining: 100, qty: 100, status: "Submitted" }},
    {{ ib_order_id: 66, client_id: 71, con_id: 88001, symbol: "ANT", side: "SELL", remaining: 100, qty: 100, parent_id: 65, status: "Submitted" }},
  ],
}});
// 1) B-F8: 子单 client_id=71, parent_id=65 只能匹配 client_id=71 的父单(100)，不误取 client_id=0 的父单(500) -> 50+100=150 < 160 应警告
ctx.DeskInspector.bindAmendDiffAndSpread(modalEl, {{
  symbol: "ANT", conId: 88001, side: "SELL", orderType: "LMT", qty: 100, totalQty: 100, filled: 0,
  limitPrice: 118.80, parentId: 65, clientId: 71, orderId: 66, positionQty: 50, legRole: "take_profit",
}});
const childWarnShown = !diffEl.hidden && diffEl.innerHTML.includes("超出当前持仓+主单敞口 (150)");
// 2) B-F8 歧义提示：当父单匹配不唯一（如未传 clientId 且存在两个 #65）时，弹窗显式提示覆盖敞口未知
qEl.value = "120";
ctx.DeskInspector.bindAmendDiffAndSpread(modalEl, {{
  symbol: "ANT", conId: 88001, side: "SELL", orderType: "LMT", qty: 100, totalQty: 100, filled: 0,
  limitPrice: 118.80, parentId: 65, orderId: 66, positionQty: 50, legRole: "take_profit",
}});
const ambigWarnShown = !diffEl.hidden && diffEl.innerHTML.includes("关联主单匹配不唯一，覆盖敞口未知");
// 3) C-F2: 改父单(65, client_id=71) 缩量到 20，pos(50)+20=70 < 子单余量(100) 应弹出反向开仓提示
qEl.value = "20";
lEl.value = "116.80";
ctx.DeskInspector.bindAmendDiffAndSpread(modalEl, {{
  symbol: "ANT", conId: 88001, side: "BUY", orderType: "LMT", qty: 100, totalQty: 100, filled: 0,
  limitPrice: 116.80, parentId: 0, clientId: 71, orderId: 65, positionQty: 50, legRole: "parent", childOrderIds: [66],
}});
const parentShrinkWarn = !diffEl.hidden && diffEl.innerHTML.includes("主单缩量后敞口 (70) 小于关联子单剩余数量 (100)");
console.log(JSON.stringify({{ childWarnShown, ambigWarnShown, parentShrinkWarn }}));
"""
    p2 = subprocess.run([node, "-e", vm_js], capture_output=True, text=True)
    assert p2.returncode == 0, p2.stderr
    out2 = json.loads(p2.stdout.strip())
    assert out2 == {"childWarnShown": True, "ambigWarnShown": True, "parentShrinkWarn": True}



def test_local_stt_offline_fails_closed_without_cloud_fallback(engine, monkeypatch):
    import struct
    monkeypatch.setenv("IBKR_VOICE_CLOUD_STT", "0")
    monkeypatch.setenv("IBKR_ENGINE_LOCAL_STT_URL", "http://127.0.0.1:18999")
    engine.start()
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(client)
    hdrs.pop("Content-Type", None)
    # 最小合法 RIFF/WAVE 头 (>100 bytes)
    pcm = b"\x00\x00" * 160
    wav = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm
    resp = client.post("/api/voice-order/local-transcribe", files={"file": ("offline.wav", wav, "audio/wav")}, headers=hdrs)
    body = resp.json()
    assert body.get("ok") is False
    assert "18081" in str(body.get("error") or body.get("message") or "") or "本机" in str(body.get("error") or body.get("message") or "")
