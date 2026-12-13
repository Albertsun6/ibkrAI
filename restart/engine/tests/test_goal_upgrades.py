"""/goal 6 项升级专项回归与安全 P0 门禁测试。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ibkr_engine import local_llm
from ibkr_engine.models import ObservedExecution, ObservedOrder, Position, Quote
from ibkr_engine.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]


def _seed_equity_and_option(fake) -> None:
    fake.set_quotes(
        [
            Quote(symbol="NVDA", con_id=4815747, last=140.0, bid=139.95, ask=140.05, close=138.0),
            Quote(symbol="AAPL", con_id=265598, last=190.0, bid=189.9, ask=190.1, close=188.5),
        ]
    )
    fake.set_option_chain("NVDA", expirations=["20261218", "20270115"], strikes=[135.0, 140.0, 145.0])
    fake.set_option_quotes(
        "NVDA",
        "20261218",
        [
            {"strike": 140.0, "call": {"bid": 5.4, "ask": 5.6, "last": 5.5}, "put": {"bid": 4.8, "ask": 5.0, "last": 4.9}},
        ],
    )


class _MockGateway:
    def __init__(self) -> None:
        self.placed: list[dict] = []
        self._next_id = 91000
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", lambda *_a, **_k: None)

    def take_order_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _place(self, order_id, contract, order) -> None:
        self.placed.append({"order_id": order_id, "contract": contract, "order": order})


def test_preview_store_digest_replay_expiry_and_ai_run_limit(engine, fake, clock):
    _seed_equity_and_option(fake)
    gw = _MockGateway()
    engine.order_client = gw
    fake.set_readonly(confirmed=False)
    engine.cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "trading_enabled": True})
    engine.start()
    from ibkr_engine.order_preview import panel_csrf_token
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})

    base_order = {
        "symbol": "AAPL",
        "sec_type": "STK",
        "side": "BUY",
        "qty": 10,
        "order_type": "LMT",
        "limit_price": 190.0,
    }
    pv = client.post("/api/order-ticket/preview", json=base_order)
    assert pv.status_code == 200
    pv_body = pv.json()
    assert pv_body["ok"] is True
    pid = pv_body["preview_id"]
    assert pid.startswith("prv_")

    # 1. 参数篡改必须被拒绝（TOCTOU 防护）
    tampered = client.post(
        "/api/order-ticket/commit",
        json={**base_order, "qty": 99, "preview_id": pid, "confirmed": True},
    )
    assert tampered.status_code == 400
    assert tampered.json()["ok"] is False
    assert "修改" in tampered.json()["message"]

    # 2. 正确参数提交消费一次；重放相同 preview_id 必须拒绝
    ok_res = client.post(
        "/api/order-ticket/commit",
        json={**base_order, "preview_id": pid, "confirmed": True},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["ok"] is True

    replay = client.post(
        "/api/order-ticket/commit",
        json={**base_order, "preview_id": pid, "confirmed": True},
    )
    assert replay.status_code == 400
    assert replay.json()["ok"] is False

    # 3. 过期预览不可提交
    pv2 = engine.order_ticket_preview(base_order)
    pid2 = pv2["preview_id"]
    engine._order_previews._records[pid2]["expires_mono"] -= 999.0
    expired = client.post(
        "/api/order-ticket/commit",
        json={**base_order, "preview_id": pid2, "confirmed": True},
    )
    assert expired.status_code == 400
    assert "过期" in expired.json()["message"]

    # 4. ai_initiated 不带 preview_id 一律拒绝
    no_pid_ai = client.post(
        "/api/order-ticket/commit",
        json={**base_order, "ai_initiated": True, "confirmed": True},
    )
    assert no_pid_ai.status_code == 400

    # 5. 同一 AI run_id 最多允许 1 个未消费 preview
    p_ai1 = engine.order_ticket_preview(base_order, ai_initiated=True, ai_run_id="run-cap-1")
    assert p_ai1["ok"] is True
    p_ai2 = engine.order_ticket_preview(base_order, ai_initiated=True, ai_run_id="run-cap-1")
    assert p_ai2["ok"] is False
    assert "已有待确认" in p_ai2["message"]

    # 取消后释放锁
    assert engine.dismiss_order_preview(p_ai1["preview_id"]) is True
    p_ai3 = engine.order_ticket_preview(base_order, ai_initiated=True, ai_run_id="run-cap-1")
    assert p_ai3["ok"] is True


def test_csrf_and_content_type_order_security_gates(engine, fake):
    _seed_equity_and_option(fake)
    gw = _MockGateway()
    engine.order_client = gw
    fake.set_readonly(confirmed=False)
    engine.cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "trading_enabled": False})
    engine.start()
    client = TestClient(app := create_app(engine))

    page_html = client.get("/").text
    m = re.search(r'<meta name="ibkr-csrf" content="([^"]+)">', page_html)
    assert m is not None
    csrf = m.group(1)

    for url in (
        "/api/order-ticket/commit",
        "/api/order-ticket/draft/d1/confirm",
        "/api/order-ticket/order/d1/cancel",
        "/api/order-ticket/order/d1/amend",
        "/api/orders/global-cancel",
    ):
        # 1. 非 application/json 一律 415
        r_plain = client.post(url, content="{}", headers={"Content-Type": "text/plain"})
        assert r_plain.status_code == 415, url

        # 2. 跨站 Origin 一律 403
        r_cross = client.post(url, json={"confirmed": True}, headers={"Origin": "https://evil.example"})
        assert r_cross.status_code == 403, url

        # 3. 浏览器同源请求缺 CSRF token 一律 403
        r_nocsrf = client.post(url, json={"confirmed": True}, headers={"Origin": "http://testserver"})
        assert r_nocsrf.status_code == 403, url

    # 4a. 交易关闭时提交返回 403 且绝不产生幽灵草稿
    pv_off = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 190.0},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).json()
    blocked_off = client.post(
        "/api/order-ticket/commit",
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 5,
            "order_type": "LMT",
            "limit_price": 190.0,
            "preview_id": pv_off["preview_id"],
            "confirmed": True,
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert blocked_off.status_code == 403
    assert blocked_off.json()["draft_id"] == ""
    assert engine.store.list_drafts() == []

    # 4b. 开启交易并带正确同源 Origin + CSRF token 可放行
    engine.cfg = engine.cfg.__class__(**{**engine.cfg.__dict__, "trading_enabled": True})
    pv = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "side": "BUY", "qty": 5, "order_type": "LMT", "limit_price": 190.0},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    ).json()
    ok = client.post(
        "/api/order-ticket/commit",
        json={
            "symbol": "AAPL",
            "side": "BUY",
            "qty": 5,
            "order_type": "LMT",
            "limit_price": 190.0,
            "preview_id": pv["preview_id"],
            "confirmed": True,
        },
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf},
    )
    assert ok.status_code == 200
    assert ok.json()["ok"] is True


def test_option_contract_conid_mismatch_and_strict_expiry(engine, fake):
    _seed_equity_and_option(fake)
    fake._option_multi_contracts[("NVDA", "20261218", 140.0, "C")] = [
        {"con_id": 7001, "trading_class": "NVDA", "local_symbol": "NVDA  261218C00140000", "multiplier": 100, "min_tick": 0.01},
        {"con_id": 7002, "trading_class": "NVDA1", "local_symbol": "NVDA1 261218C00140000", "multiplier": 100, "min_tick": 0.01},
    ]
    fake.set_positions(
        [
            Position(symbol="NVDA", con_id=7002, sec_type="OPT", expiry="20261218", strike=140.0, right="C", qty=3, avg_cost=450.0, multiplier=100),
        ]
    )
    engine.start()

    # 未指定 con_id -> 返回消歧选择列表
    ctx_amb = engine.order_ticket_context("NVDA", sec_type="OPT", expiry="20261218", strike=140.0, right="C")
    assert ctx_amb["opt_ambiguous"] is True
    assert {c["con_id"] for c in ctx_amb["opt_choices"]} == {7001, 7002}

    # 指定错误 con_id -> 明确拒绝，绝不回落 rows[0]
    bad = fake.resolve_option_contract("NVDA", "20261218", 140.0, "C", con_id=999999)
    assert bad["ok"] is False
    assert "不匹配" in bad["error"]

    # ticket_position 严格按 con_id 隔离：查 7001 拿不到 7002 的持仓
    assert engine._ticket_position("NVDA", sec_type="OPT", expiry="20261218", strike=140.0, right="C", con_id=7001) is None
    assert engine._ticket_position("NVDA", sec_type="OPT", expiry="20261218", strike=140.0, right="C", con_id=7002).qty == 3

    # strict_expiry=True 不存在到期日时不静默跳转 exp_items[0]
    strict_res = engine.option_chain_view("NVDA", expiry="20281215", strict_expiry=True)
    assert strict_res["ok"] is False
    assert "20281215" in strict_res["message"]


def test_order_change_history_callback_roundtrip_and_tws_attribution(engine, fake):
    _seed_equity_and_option(fake)
    engine.start()
    client = TestClient(create_app(engine))

    # 1. 引擎委托：100 -> 101 -> 100 完整往返必须全部入库
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=1001,
            perm_id=90001,
            client_id=engine.cfg.ib_client_id,
            symbol="AAPL",
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=100.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=1001,
            perm_id=90001,
            client_id=engine.cfg.ib_client_id,
            symbol="AAPL",
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=101.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=1001,
            perm_id=90001,
            client_id=engine.cfg.ib_client_id,
            symbol="AAPL",
            side="BUY",
            qty=10,
            filled=0,
            remaining=10,
            limit_price=100.0,
            order_type="LMT",
            tif="DAY",
            status="Submitted",
        )
    )

    snap = engine.snapshot()
    aapl_ord = next(o for o in snap["open_orders"] if o["perm_id"] == 90001)
    assert aapl_ord["amend_count"] == 2

    hist = client.get("/api/orders/history?perm_id=90001").json()
    amends = [ev for ev in hist["timeline"] if ev.get("event_type") == "amended"]
    assert len(amends) == 2
    assert (amends[0]["old_value"], amends[0]["new_value"]) == ("100", "101")
    assert (amends[1]["old_value"], amends[1]["new_value"]) == ("101", "100")

    # 2. 外部 TWS/App (client_id=0) 修改 + 离开活动队列
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=2002,
            perm_id=90002,
            client_id=0,
            symbol="NVDA",
            side="SELL",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=145.0,
            order_type="LMT",
            tif="GTC",
            status="Submitted",
        )
    )
    fake.inject_open_order(
        ObservedOrder(
            ib_order_id=2002,
            perm_id=90002,
            client_id=0,
            symbol="NVDA",
            side="SELL",
            qty=5,
            filled=0,
            remaining=5,
            limit_price=144.5,
            order_type="LMT",
            tif="GTC",
            status="Submitted",
        )
    )
    fake.drop_open_order(2002)

    tws_hist = client.get("/api/orders/history?perm_id=90002").json()
    assert any(ev.get("source") == "external_tws" and ev.get("new_value") == "144.5" for ev in tws_hist["timeline"])
    assert any(ev.get("event_type") == "snapshot_vanished" for ev in tws_hist["timeline"])

    arc = client.get("/api/orders/archive?symbol=NVDA").json()
    assert len(arc["rows"]) == 1
    assert arc["rows"][0]["vanished"] is True
    assert arc["rows"][0]["amend_count"] == 1


def test_ai_option_preview_and_local_llm_sse_contract(engine, fake, monkeypatch):
    _seed_equity_and_option(fake)
    engine.start()
    app = create_app(engine)
    broker = app.state.ai_broker
    run_id, _ = broker.start_run()

    # 1. option_chain_lookup 缺失 Greeks 明确显示“无”，不编造也不抢占 pool
    from ibkr_engine.gemini_live import _exec_tool_inproc

    lookup_res = _exec_tool_inproc(
        engine,
        None,
        broker,
        run_id,
        "option_chain_lookup",
        {"symbol": "NVDA"},
    )
    assert lookup_res["ok"] is True
    assert lookup_res["rows"][0]["call"]["delta"] == "无"
    assert fake._opt_pool_sub_calls[-1]["takeover"] is False

    # 2. prepare_order_preview 生成预览且不泄露任何 confirm_token
    prev_res = _exec_tool_inproc(
        engine,
        None,
        broker,
        run_id,
        "prepare_order_preview",
        {
            "symbol": "NVDA",
            "sec_type": "OPT",
            "side": "BUY",
            "qty": 2,
            "order_type": "LMT",
            "limit_price": 5.5,
            "expiry": "20261218",
            "strike": 140.0,
            "right": "C",
        },
    )
    assert prev_res["ok"] is True
    assert prev_res["placed_to_broker"] is False
    assert "confirm_token" not in json.dumps(prev_res, ensure_ascii=False)
    evs = broker.drain_events(run_id)
    assert any("open_order_preview" in e for e in evs)
    assert "confirm_token" not in json.dumps(evs, ensure_ascii=False)

    # 3. local_llm 对话调用链路端到端 mock 验证（不下载权重）
    calls = {"n": 0}

    class _FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body
            self.content = json.dumps(body).encode("utf-8")
            self.text = json.dumps(body)

        def json(self):
            return self._body

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, **kwargs):
            return _FakeResp(200, {"data": [{"id": "qwen2.5-14b-instruct"}]})

        def post(self, url, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeResp(
                    200,
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "prepare_order_preview",
                                                "arguments": json.dumps(
                                                    {
                                                        "symbol": "NVDA",
                                                        "sec_type": "OPT",
                                                        "side": "BUY",
                                                        "qty": 1,
                                                        "order_type": "LMT",
                                                        "limit_price": 5.5,
                                                        "expiry": "20261218",
                                                        "strike": 140.0,
                                                        "right": "C",
                                                    }
                                                ),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    },
                )
            return _FakeResp(
                200,
                {"choices": [{"message": {"role": "assistant", "content": "已为您弹出 NVDA 140 Call 下单预览确认窗口。"}}]},
            )

    monkeypatch.setattr(local_llm.httpx, "Client", _FakeClient)
    st = local_llm.local_llm_status()
    assert st["ready"] is True
    assert st["models"] == ["qwen2.5-14b-instruct"]

    sse_chunks = list(
        local_llm.stream_local_llm_ask(
            "帮我买 1 张 NVDA 12月18日 140 Call，限价 5.5",
            engine=engine,
            action_broker=broker,
        )
    )
    joined = "".join(sse_chunks)
    assert '"open_order_preview"' in joined
    assert "NVDA 140 Call 下单预览" in joined
    assert '"type": "done"' in joined
    assert getattr(fake, "placed_orders", []) == []


def test_code_map_paths_exist():
    cmap = REPO_ROOT / ".agents" / "CODE_MAP.md"
    assert cmap.is_file()
    content = cmap.read_text(encoding="utf-8")
    refs = re.findall(r"`((?:restart|\.agents)/[^`\s]+\.(?:py|js|css|html|sh|md))`", content)
    assert len(refs) >= 25
    for rel in refs:
        assert (REPO_ROOT / rel).exists(), f"CODE_MAP 引用路径不存在: {rel}"


def test_frontend_orders_helper_and_ai_preview_modal_safety():
    import shutil
    import subprocess

    node = shutil.which("node")
    assert node
    static_dir = REPO_ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static"

    # 1. 验证 desk-books-orders.js 状态 OR 多选过滤与计数、一键全撤全账户提示
    script_orders = r"""
const fs = require("fs");
const vm = require("vm");
const ls = {};
const window = {
  localStorage: {
    getItem(k) { return Object.prototype.hasOwnProperty.call(ls, k) ? ls[k] : null; },
    setItem(k, v) { ls[k] = String(v); },
  },
  document: { getElementById() { return null; } },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const H = window.DeskOrdersHelper;
const sample = [
  { ib_order_id: 1, status: "Submitted", filled: 0, remaining: 10 },
  { ib_order_id: 2, status: "PreSubmitted", filled: 0, remaining: 5 },
  { ib_order_id: 3, status: "Submitted", filled: 3, remaining: 7 },
  { ib_order_id: 4, status: "Inactive", filled: 0, remaining: 2 },
];
const counts = H.countsByStatus(sample);
if (counts.all !== 4 || counts.Submitted !== 2 || counts.Partial !== 1 || counts.PreSubmitted !== 1) {
  throw new Error("bad counts: " + JSON.stringify(counts));
}
const orRows = H.filterOrderRows(sample, ["PreSubmitted", "Inactive"]);
if (orRows.length !== 2 || orRows[0].ib_order_id !== 2 || orRows[1].ib_order_id !== 4) {
  throw new Error("bad OR filter: " + JSON.stringify(orRows));
}
const tabsHtml = H.ordersTabsHtml(sample, ["Submitted"], "active", "");
if (tabsHtml.indexOf("全账户撤单") < 0 || tabsHtml.indexOf("已报") < 0) {
  throw new Error("missing tabs ui");
}
console.log("ok");
"""
    p1 = subprocess.run([node, "-e", script_orders, str(static_dir / "desk-books-orders.js")], capture_output=True, text=True)
    assert p1.returncode == 0, p1.stderr or p1.stdout

    # 2. 验证 order-ticket.js 显式预览按钮 + OrderModal AI 1s 冷静锁 + OrderHub 统一弹窗入口
    ot_js = (static_dir / "order-ticket.js").read_text(encoding="utf-8")
    om_js = (static_dir / "order-modal.js").read_text(encoding="utf-8")
    oh_js = (static_dir / "order-hub.js").read_text(encoding="utf-8")
    assert 'data-o="preview"' in ot_js
    assert "invalidatePreview()" in ot_js
    assert "由 AI 发起" in om_js
    assert "cancelBtnInit.focus()" in om_js
    assert "X-CSRF-Token" in om_js
    assert "openPreviewFromServer" in oh_js


def test_order_ticket_context_lists_pending_drafts_with_short_id(engine):
    prepared, err = engine._prepare_order_ticket(
        {"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 188.0}
    )
    assert err == "" and prepared is not None
    draft = engine._write_ticket_draft(prepared, client_nonce="ctxcheck")
    assert draft is not None

    ctx = engine.order_ticket_context("NVDA")
    pending = ctx.get("pending_drafts") or []
    assert any(item["id"] == draft.id and item["symbol"] == "AAPL" and len(item["short_id"]) == 8 for item in pending)
