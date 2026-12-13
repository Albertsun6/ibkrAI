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

    # 3) OCA 关联单：改数量拦截，纯改价放行，且快照 can_amend_qty=False
    oca_snap = [o for o in client.get("/api/snapshot").json()["open_orders"] if o["perm_id"] == 234377856][0]
    assert oca_snap["can_amend_qty"] is False
    r_oca_qty = client.post("/api/order-ticket/manual-order/234377856/amend-token", json={"limit_price": 98.50, "qty": 200}, headers=hdrs)
    assert r_oca_qty.status_code == 400
    r_oca_px = client.post("/api/order-ticket/manual-order/234377856/amend-token", json={"limit_price": 98.50}, headers=hdrs)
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
  ocaDisabledQty: ocaHtml.includes('id="omAmendQty"') && ocaHtml.includes("关联单锁定") && !ocaHtml.includes("ot-amend-guard") && ocaHtml.includes("dlg-close"),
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
    assert res["hidesNegId"] is True and res["ocaDisabledQty"] is True and res["hasTicketMicFn"] is True


def test_local_stt_offline_fails_closed_without_cloud_fallback(engine, monkeypatch):
    import struct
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
