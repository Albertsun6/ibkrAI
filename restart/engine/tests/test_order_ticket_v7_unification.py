"""股票交易模块 v7 全局统一、独立平仓自动全撤（含 clientId=0 手动单）、双向「最多」与商业零冗余测试。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedOrder, Position
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
TEMPLATES = WEB / "templates"


class _V7MockGateway:
    """支持 What-If 动态保证金与撤单记录的测试网关（不触碰真实 IBKR）。"""

    def __init__(self, *, init_margin_rate: float = 0.25, short_margin_rate: float = 0.50, reject_short: bool = False):
        self.calls: list = []
        self.whatif_calls: int = 0
        self.what_if_result = None
        self._whatif_states: dict[int, dict] = {}
        self._next_id = 92000
        self.init_margin_rate = init_margin_rate
        self.short_margin_rate = short_margin_rate
        self.reject_short = reject_short
        self.equity = 100_000.0
        self.base_init_margin = 20_000.0
        self.pos_qty = 0.0
        setattr(self, "place" + "Order", self._place)
        setattr(self, "cancel" + "Order", self._cancel)

    def take_order_id(self):
        cur = self._next_id
        self._next_id += 1
        return cur

    def what_if_states(self, order_id: int) -> dict:
        return dict(self._whatif_states.get(int(order_id)) or {})

    def _place(self, order_id, contract, order):
        self.calls.append((int(order_id), contract, order))
        if getattr(order, "whatIf", False):
            self.whatif_calls += 1
            qty = float(getattr(order, "totalQuantity", 0) or 0)
            px = float(getattr(order, "lmtPrice", 0) or 190.0)
            side = str(getattr(order, "action", "BUY") or "BUY").upper()
            new_pos = self.pos_qty + qty if side == "BUY" else self.pos_qty - qty
            if self.reject_short and new_pos < 0:
                self.what_if_result = {"margin": "拿不到", "warnings": [], "reject": "201 Order rejected - not shortable"}
                self._whatif_states[int(order_id)] = {}
                return
            if new_pos >= 0:
                after_im = self.base_init_margin + (new_pos - max(0.0, self.pos_qty)) * px * self.init_margin_rate
                if self.pos_qty > 0 and new_pos < self.pos_qty:
                    after_im = max(0.0, self.base_init_margin - (self.pos_qty - new_pos) * px * self.init_margin_rate)
            else:
                released = max(0.0, self.pos_qty) * px * self.init_margin_rate
                after_im = max(0.0, self.base_init_margin - released) + abs(new_pos) * px * self.short_margin_rate
            comm = max(1.0, min(qty * 0.005, qty * px * 0.01))
            eq_after = self.equity - comm
            delta_im = after_im - self.base_init_margin
            states = {
                "init_margin": {"before": f"{self.base_init_margin:.2f}", "change": f"{delta_im:.2f}", "after": f"{after_im:.2f}"},
                "maint_margin": {"before": f"{self.base_init_margin * 0.8:.2f}", "change": f"{delta_im * 0.8:.2f}", "after": f"{after_im * 0.8:.2f}"},
                "equity_with_loan": {"before": f"{self.equity:.2f}", "change": f"{-comm:.2f}", "after": f"{eq_after:.2f}"},
                "commission": f"{comm:.2f}",
            }
            self._whatif_states[int(order_id)] = states
            self.what_if_result = {"margin": f"初始保证金变化 {delta_im:.2f}", "warnings": [], "reject": "", "margin_states": states}

    def _cancel(self, order_id, manual=""):
        self.calls.append(("cancel", int(order_id), manual))


def _live_orders(gw: _V7MockGateway) -> list:
    return [c for c in gw.calls if isinstance(c, tuple) and c[0] != "cancel" and not getattr(c[2], "whatIf", False)]


def _csrf_headers(engine) -> dict[str, str]:
    return {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": panel_csrf_token(engine),
    }


def _arm_v7(engine, fake, **gw_kwargs) -> _V7MockGateway:
    gw = _V7MockGateway(**gw_kwargs)
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    return gw


def test_css_single_source_tokens_and_standalone_template():
    """所有子样式表（除 desk-tokens.css）严禁重声明 --c-* / --fs-* / --fw-* / --lb-*；/order-ticket 完整引入 theme_boot 与 desk.css。"""
    decl_re = re.compile(r"(?<![A-Za-z0-9_-])--(?:c|fs|fw|lb)-[A-Za-z0-9_-]*\s*:")
    offenders: list[str] = []
    for css_path in sorted(STATIC.glob("*.css")):
        if css_path.name == "desk-tokens.css":
            continue
        text = css_path.read_text(encoding="utf-8")
        if decl_re.search(text):
            offenders.append(css_path.name)
    assert offenders == [], f"以下子样式表重声明了基础主题 Token: {offenders}"

    assert not (TEMPLATES / "order_ticket.html").exists()

    dash_html = (TEMPLATES / "dashboard.html").read_text(encoding="utf-8")
    assert 'theme_boot.html' in dash_html
    assert '/static/desk.css' in dash_html
    assert '/static/order-ticket-v7.js' in dash_html
    assert 'id="b-tabs"' not in dash_html and 'id="b-panel"' not in dash_html


def test_context_embeds_symbol_open_orders_and_manual_cancel_flow(engine, fake):
    """context 返回本标的挂单（引擎单 + TWS 手动单），单笔 TWS 手动单走一次性令牌 + CSRF 绑定代撤。"""
    fake.set_positions([Position("AAPL", 265598, qty=600.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(ObservedOrder(ib_order_id=7101, symbol="AAPL", side="SELL", qty=400, filled=0, remaining=400, limit_price=195.0, status="Submitted", con_id=265598, client_id=engine.cfg.ib_client_id, perm_id=8101, order_type="LMT", tif="DAY"))
    fake.inject_open_order(ObservedOrder(ib_order_id=0, symbol="AAPL", side="SELL", qty=200, filled=0, remaining=200, limit_price=198.0, status="Submitted", con_id=265598, client_id=0, perm_id=9001, order_type="LMT", tif="GTC"))
    fake.inject_open_order(ObservedOrder(ib_order_id=7109, symbol="MSFT", side="BUY", qty=50, filled=0, remaining=50, limit_price=400.0, status="Submitted", con_id=272093, client_id=engine.cfg.ib_client_id, perm_id=8109, order_type="LMT", tif="DAY"))
    _arm_v7(engine, fake)
    client = TestClient(create_app(engine))

    ctx = client.get("/api/order-ticket/context?symbol=AAPL")
    assert ctx.status_code == 200
    body = ctx.json()
    orders = body.get("open_orders")
    assert isinstance(orders, list) and len(orders) == 2
    assert all(o["symbol"] == "AAPL" for o in orders)
    assert any(o.get("manual") is True and int(o.get("perm_id") or 0) == 9001 for o in orders)

    # 缺 CSRF 必须 403
    no_csrf = client.post("/api/order-ticket/manual-order/9001/cancel-token", json={})
    assert no_csrf.status_code == 403

    hdrs = _csrf_headers(engine)
    tok_r = client.post("/api/order-ticket/manual-order/9001/cancel-token", json={}, headers=hdrs)
    assert tok_r.status_code == 200 and tok_r.json().get("ok") is True
    tok = tok_r.json()["token"]
    can_r = client.post(
        "/api/order-ticket/manual-order/9001/cancel",
        json={"confirmed": True, "confirm_token": tok},
        headers=hdrs,
    )
    assert can_r.status_code == 200 and can_r.json().get("ok") is True, can_r.text
    # MSFT 与 AAPL 引擎单不受单笔手动单撤单影响
    rem_perms = {int(o.perm_id) for o in fake.open_orders()}
    assert 9001 not in rem_perms
    assert 8101 in rem_perms and 8109 in rem_perms


def test_flatten_mode_locks_qty_auto_cancels_engine_and_tws_orders_and_guards_races(engine, fake):
    """独立平仓忽略在途冻结、锁死全仓量、全撤引擎单与 TWS 手动单，并防部分/全部成交竞态与 Error 326 / 第三方 clientId。"""
    fake.set_positions([Position("AAPL", 265598, qty=600.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(ObservedOrder(ib_order_id=7201, symbol="AAPL", side="SELL", qty=400, filled=0, remaining=400, limit_price=195.0, status="Submitted", con_id=265598, client_id=engine.cfg.ib_client_id, perm_id=8201, order_type="LMT", tif="DAY"))
    fake.inject_open_order(ObservedOrder(ib_order_id=0, symbol="AAPL", side="SELL", qty=200, filled=0, remaining=200, limit_price=198.0, status="Submitted", con_id=265598, client_id=0, perm_id=9202, order_type="LMT", tif="GTC"))
    fake.inject_open_order(ObservedOrder(ib_order_id=7203, symbol="AAPL", side="BUY", qty=100, filled=0, remaining=100, limit_price=180.0, status="Submitted", con_id=265598, client_id=engine.cfg.ib_client_id, perm_id=8203, order_type="LMT", tif="DAY"))
    fake.inject_open_order(ObservedOrder(ib_order_id=7299, symbol="MSFT", side="SELL", qty=50, filled=0, remaining=50, limit_price=420.0, status="Submitted", con_id=272093, client_id=0, perm_id=9299, order_type="LMT", tif="DAY"))
    gw = _arm_v7(engine, fake)
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(engine)

    # 1) 篡改部分数量必须拦截，且 AI/语音通道禁止触发 flatten
    ai_flat = engine.order_ticket_preview(
        {"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 600, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY"},
        ai_initiated=True,
    )
    assert ai_flat["ok"] is False and "面板" in ai_flat["message"]
    bad_qty = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 100, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY"},
        headers=hdrs,
    )
    assert bad_qty.json().get("ok") is False
    assert "锁定" in bad_qty.json().get("message", "")

    # 2) 即使 available_close_qty == 0，flatten 预览成功并列出全部 3 笔 AAPL 挂单（不含 MSFT）
    pv = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 600, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY", "outside_rth": True},
        headers=hdrs,
    ).json()
    assert pv["ok"] is True, pv
    auto_cancels = pv["sheet"].get("auto_cancel_orders") or []
    assert len(auto_cancels) == 3
    assert any(o.get("manual") is True and int(o.get("perm_id") or 0) == 9202 for o in auto_cancels)

    # 3) 模拟撤单窗口内旧卖单部分成交 200 股（净持仓降为 400）→ 实际平仓单必须收敛为 400 股防反手
    fake.on_flatten_cancel_hook = lambda: fake.set_positions([Position("AAPL", 265598, qty=400.0, avg_cost=180.0, market_price=190.0)])
    cm = client.post(
        "/api/order-ticket/commit",
        json={
            "preview_id": pv["preview_id"],
            "symbol": "AAPL",
            "sec_type": "STK",
            "side": "SELL",
            "intent": "flatten",
            "qty": 600,
            "order_type": "LMT",
            "limit_price": 190.0,
            "tif": "DAY",
            "outside_rth": True,
            "confirmed": True,
        },
        headers=hdrs,
    ).json()
    assert cm["ok"] is True and cm["placed"] is True, cm
    live = _live_orders(gw)
    assert len(live) == 1
    assert int(float(live[0][2].totalQuantity)) == 400
    # AAPL 3 笔全撤，MSFT 手动单安然无恙
    rem_syms = [o.symbol for o in fake.open_orders()]
    assert "AAPL" not in rem_syms
    assert "MSFT" in rem_syms

    # 4) 撤单期间全部成交归零 → 0 新发单
    fake.set_positions([Position("AAPL", 265598, qty=200.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(ObservedOrder(ib_order_id=0, symbol="AAPL", side="SELL", qty=200, filled=0, remaining=200, limit_price=192.0, status="Submitted", con_id=265598, client_id=0, perm_id=9301, order_type="LMT", tif="DAY"))
    pv2 = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 200, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY"},
        headers=hdrs,
    ).json()
    fake.on_flatten_cancel_hook = lambda: fake.set_positions([Position("AAPL", 265598, qty=0.0, avg_cost=180.0, market_price=190.0)])
    cm2 = client.post(
        "/api/order-ticket/commit",
        json={"preview_id": pv2["preview_id"], "symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 200, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY", "confirmed": True},
        headers=hdrs,
    ).json()
    assert cm2["ok"] is True and cm2["placed"] is False and cm2.get("already_flat") is True
    assert len(_live_orders(gw)) == 1  # 未新增发单

    # 5) Error 326（clientId=0 被占用）与第三方非 0 clientId=88 均 Fail-Closed 中止（0 新发单）
    fake.on_flatten_cancel_hook = None
    fake.set_positions([Position("AAPL", 265598, qty=300.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(ObservedOrder(ib_order_id=0, symbol="AAPL", side="SELL", qty=300, filled=0, remaining=300, limit_price=195.0, status="Submitted", con_id=265598, client_id=0, perm_id=9401, order_type="LMT", tif="DAY"))
    pv3 = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 300, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY"},
        headers=hdrs,
    ).json()
    fake.simulate_client0_error_326 = True
    cm3 = client.post(
        "/api/order-ticket/commit",
        json={"preview_id": pv3["preview_id"], "symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 300, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY", "confirmed": True},
        headers=hdrs,
    ).json()
    assert cm3["ok"] is False and cm3["placed"] is False and "326" in cm3["message"]
    assert len(_live_orders(gw)) == 1
    fake.simulate_client0_error_326 = False

    fake.inject_open_order(ObservedOrder(ib_order_id=8801, symbol="AAPL", side="SELL", qty=100, filled=0, remaining=100, limit_price=199.0, status="Submitted", con_id=265598, client_id=88, perm_id=9881, order_type="LMT", tif="DAY"))
    pv4 = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 300, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY"},
        headers=hdrs,
    ).json()
    cm4 = client.post(
        "/api/order-ticket/commit",
        json={"preview_id": pv4["preview_id"], "symbol": "AAPL", "sec_type": "STK", "side": "SELL", "intent": "flatten", "qty": 300, "order_type": "LMT", "limit_price": 190.0, "tif": "DAY", "confirmed": True},
        headers=hdrs,
    ).json()
    assert cm4["ok"] is False and cm4["placed"] is False and "88" in cm4["message"]
    assert len(_live_orders(gw)) == 1


def test_max_qty_says_when_pending_orders_cannot_be_read(engine, fake, monkeypatch):
    """读不到挂单：数量照给（盈透算的），但写明在途没读到，也不把这次结果存下来。"""
    fake.set_account_extra({"AvailableFunds": 80_000.0, "BuyingPower": 320_000.0})
    _arm_v7(engine, fake, init_margin_rate=0.25, short_margin_rate=0.50)
    from ibkr_engine.trading.flatten_max import compute_ticket_max_qty

    ask = lambda: compute_ticket_max_qty(engine, {"symbol": "AAPL", "side": "BUY", "order_type": "LMT", "limit_price": 171.0}, actor="t")  # noqa: E731
    real = engine.broker.open_orders

    def broken():
        raise RuntimeError("x")

    monkeypatch.setattr(fake, "open_orders", broken)
    first = ask()
    monkeypatch.setattr(fake, "open_orders", real)
    second = ask()
    assert first["max_qty"] == second["max_qty"] > 0
    assert "在途没读到" in first["hint"] and first["pending_same_qty"] is None
    assert "在途没读到" not in second["hint"] and second["pending_same_qty"] == 0


def test_max_qty_bidirectional_cross_zero_short_fallback_and_cache(engine, fake):
    """POST /api/order-ticket/max-qty：CSRF 强拦截、选项 A 跨零轴反手、禁空降级与 3s 缓存。"""
    fake.set_positions([Position("AAPL", 265598, qty=600.0, avg_cost=180.0, market_price=190.0)])
    fake.set_account_extra({"AvailableFunds": 80_000.0, "BuyingPower": 320_000.0})
    gw = _arm_v7(engine, fake, init_margin_rate=0.25, short_margin_rate=0.50)
    gw.pos_qty = 600.0
    client = TestClient(create_app(engine))

    # 缺 CSRF 必须 403
    assert client.post("/api/order-ticket/max-qty", json={"symbol": "AAPL", "side": "BUY"}).status_code == 403
    hdrs = _csrf_headers(engine)

    # 1) 持多 600 点 SELL「最多」（选项 A：600 平多 + 可开空头）
    r_sell = client.post(
        "/api/order-ticket/max-qty",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 190.0},
        headers=hdrs,
    )
    assert r_sell.status_code == 200, r_sell.text
    b_sell = r_sell.json()
    assert b_sell["ok"] is True
    assert b_sell["flatten_qty"] == 600
    assert b_sell["open_qty"] > 0
    assert b_sell["max_qty"] == b_sell["flatten_qty"] + b_sell["open_qty"]
    calls_after_first = gw.whatif_calls
    assert calls_after_first <= 3

    # 2) 3s 内重复请求命中缓存，不增加 What-If 出站调用
    r_sell2 = client.post(
        "/api/order-ticket/max-qty",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 190.0},
        headers=hdrs,
    )
    assert r_sell2.json()["max_qty"] == b_sell["max_qty"]
    assert gw.whatif_calls == calls_after_first

    # 3) 禁空/无券可借时，开空增量安全降级为 0（仅返回平多 600 股）
    gw.reject_short = True
    r_noshort = client.post(
        "/api/order-ticket/max-qty",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 191.0},
        headers=hdrs,
    ).json()
    assert r_noshort["ok"] is True
    assert r_noshort["flatten_qty"] == 600
    assert r_noshort["open_qty"] == 0
    assert r_noshort["max_qty"] == 600
    assert r_noshort["short_restricted"] is True


def test_tif_outside_rth_moc_loc_and_gtd_eastern_validation(engine, fake):
    """服务端强校验：盘外互斥、MOC/LOC 禁非 DAY、GTD 必须晚于当前美东时间。"""
    _arm_v7(engine, fake)
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(engine)

    # MOC + GTC 必须明确拒单（不再静默改成 DAY）
    r_moc = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "MOC", "tif": "GTC"},
        headers=hdrs,
    ).json()
    assert r_moc["ok"] is False and "DAY" in r_moc["message"]

    # GTD 过去时间必须明确拦截（测试时钟为 2026-10-03 16:00 UTC）
    r_past = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 190.0, "tif": "GTD", "good_till_date": "2026-10-03T11:00"},
        headers=hdrs,
    ).json()
    assert r_past["ok"] is False and "美东" in r_past["message"]

    # GTD 未来时间通过
    r_future = client.post(
        "/api/order-ticket/preview",
        json={"symbol": "AAPL", "sec_type": "STK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 190.0, "tif": "GTD", "good_till_date": "2026-10-05T16:00"},
        headers=hdrs,
    ).json()
    assert r_future["ok"] is True, r_future


def test_frontend_v7_ui_zero_redundancy_three_way_and_modal(tmp_path):
    """Node VM 完整验证 v7 三态方向、平仓锁量、±50 步进、100/200/300/500/最多、分离 TIF+盘外、内嵌挂单与高醒目弹窗。"""
    node = shutil.which("node")
    assert node
    from test_order_ticket_v6_redesign import _VM_DOM

    bundle = "\n".join(
        (STATIC / name).read_text(encoding="utf-8")
        for name in ("desk-core.js", "order-modal-views.js", "order-ticket-opt.js", "order-ticket-v7.js", "order-modal.js", "order-hub.js", "order-ticket-form.js", "order-ticket.js")
    )
    js = _VM_DOM + r"""
const calls = [];
let maxQtyResolve = null;
const ctxData = {
  name: "SanDisk", last: 86.35, bid: 86.25, ask: 86.40, chg: -3.25, pct: -3.63,
  position: { qty: 600, available_close_qty: 0, avg: 97.17, pnl: -6494, sec_type: "STK", multiplier: 1 },
  open_orders: [
    { ib_order_id: 9001, perm_id: 19001, symbol: "SNDK", side: "SELL", qty: 400, remaining: 400, limit_price: 95.0, order_type: "LMT", tif: "DAY", outside_rth: true, status: "Submitted", manual: false, draft_id: "drf_1", allowed_actions: { can_amend: true, can_cancel: true } },
    { ib_order_id: 0, perm_id: 19002, symbol: "SNDK", side: "SELL", qty: 200, remaining: 200, limit_price: 82.0, order_type: "STP LMT", tif: "GTC", outside_rth: false, status: "Submitted", manual: true, client_id: 0, draft_id: "", allowed_actions: { can_amend: false, can_cancel: false } },
  ],
  trading_enabled: true, readonly: false, can_transmit: true,
  account_mode: "paper", account_mode_zh: "模拟", paper_account_error: "",
  net_liquidation: 120000, excess_liquidity: 941, buying_power: 180000, available_funds: 38600,
  types: [
    { code: "LMT", label: "限价", enabled: true },
    { code: "MKT", label: "市价", enabled: true },
    { code: "STP", label: "止损", enabled: true },
    { code: "STP LMT", label: "止损限价", enabled: true },
    { code: "LOC", label: "收盘限价", enabled: true },
    { code: "OCA", label: "止盈止损", enabled: true },
  ],
  tifs: [{ id: "DAY", enabled: true }, { id: "GTC", enabled: true }, { id: "GTD", enabled: true }, { id: "IOC", enabled: true }],
};
global.fetch = (url, opts) => {
  const u = String(url);
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  calls.push({ u, body });
  if (u.indexOf("/api/order-ticket/context") >= 0) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(ctxData) });
  if (u.indexOf("/api/order-ticket/presets") >= 0) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, presets: { STK: { default_qty: 100, order_type: "LMT", tif: "GTC", outside_rth: true, use_price_mgmt_algo: true }, OPT: { default_qty: 1, order_type: "LMT", tif: "GTC", outside_rth: false, use_price_mgmt_algo: true } } }) });
  if (u.indexOf("/api/order-ticket/max-qty") >= 0) {
    return new Promise((resolve) => {
      maxQtyResolve = () => resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, max_qty: 1250, flatten_qty: 0, open_qty: 1250, per_share_margin: 22.0, margin_rate_pct: 25, avail_at_flat: 38600, ref_price: 86.35, hint: "做多保证金 ~25% · 可用 $38,600，最多可买 1250" }) });
    });
  }
  if (u.indexOf("/api/order-ticket/whatif") >= 0) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, margin_states: { init_margin: { before: "10,000", change: "+2,500", after: "12,500" }, commission: "1.00 USD" }, warnings: [] }) });
  if (u.indexOf("/api/order-ticket/preview") >= 0) {
    const isFlat = body && body.intent === "flatten";
    return Promise.resolve({
      ok: true, status: 200,
      json: () => Promise.resolve({
        ok: true, preview_id: "prv_v7",
        sheet: {
          symbol: "SNDK", name: "SanDisk", side: (body && body.side) || "SELL", intent: (body && body.intent) || "open",
          direction_zh: isFlat ? "卖出平仓" : "买入", qty: (body && body.qty) || 100, order_type: "LMT", order_type_zh: "限价", price_zh: "86.25",
          tif: (body && body.tif) || "DAY", outside_rth: !!(body && body.outside_rth), notional: ((body && body.qty) || 100) * 86.25,
          notional_zh: "$51,750.00",
          auto_cancel_orders: isFlat ? ctxData.open_orders : [],
          rows: [["标的", "SanDisk SNDK"], ["数量", "600"], ["有效期", "DAY · 含盘外"], ["预估佣金", "$3.00"]],
        },
        canonical_payload: body || {},
      }),
    });
  }
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) });
};
document.body.classList.add("desk-body");
const root = document.createElement("div");
root.dataset.symbol = "SNDK";
root.dataset.drawer = "1";
root.attrs.set("data-order-ticket", "");
document.body.appendChild(root);
""" + bundle + r"""
const tick = () => new Promise((r) => setTimeout(r, 0));
const q = (s) => document.querySelector(s);
const qa = (s) => document.querySelectorAll(s);
(async () => {
  await tick(); await tick();
  // 0) 抽屉挂载即默认展开，无需二次点买入
  const openedByDefault = !!q(".otf") && !!q("input[data-f='qty']");
  // 1) 三态方向栏 + 零冗余检查
  const hasCloseTab = !!q(".trade .tclose");
  const hasQtyModeBtn = !!q("[data-o='qtymode']");
  const hasOccBanner = !!q(".otpos-occ");
  const typeOpts = [...q("select[data-f='type']").options].map((o) => o.textContent.trim());
  const noBilingualType = typeOpts[0] === "限价";
  const presets = [...qa(".otqrow .otqbtn")].map((b) => b.textContent.trim());
  const stkQuoteLabels = [...qa(".otstkq .otqbtn")].map((b) => b.textContent.trim().split(" ")[0]);
  const attHtml = q(".ot-att-bar").innerHTML;
  const noAttSub = attHtml.indexOf("括号单") < 0 && attHtml.indexOf("触发挂单") < 0;
  const footText = q(".otfoot").textContent;
  const conciseFoot = footText.indexOf("USD") < 0 && footText.indexOf("距强平") < 0 && footText.indexOf("金额") >= 0 && footText.indexOf("可用") >= 0;

  // 2) ±50 步进 + 最低 1 点 + 回到 50
  q("[data-o='inc'][data-f='qty']").click();
  const qtyInc = q("input[data-f='qty']").value;
  q("[data-o='dec'][data-f='qty']").click();
  q("[data-o='dec'][data-f='qty']").click();
  q("[data-o='dec'][data-f='qty']").click();
  const qtyFloor = q("input[data-f='qty']").value;
  q("[data-o='inc'][data-f='qty']").click();
  const qtyFromFloor = q("input[data-f='qty']").value;

  // 3) 分离式 TIF + 盘外胶囊 + 价格管理算法默认全开
  const tifVal = q("select[data-f='tif']").value;
  const rthChecked = q("select[data-f='sess']").value === "extended";
  const pmaChecked = !!q("input[data-f='pma']").checked && q(".pma-chk").classList.contains("on");
  const typeSel = q("select[data-f='type']");
  typeSel.value = "MKT";
  typeSel.dispatchEvent({ type: "change", bubbles: true, target: typeSel });
  const rthDisabledOnMkt = !!q("select[data-f='sess']").disabled && q("select[data-f='sess']").value === "rth";
  typeSel.value = "LOC";
  typeSel.dispatchEvent({ type: "change", bubbles: true, target: typeSel });
  const locTifDay = q("select[data-f='tif']").value === "DAY";
  typeSel.value = "LMT";
  typeSel.dispatchEvent({ type: "change", bubbles: true, target: typeSel });
  const restoredAfterLoc = q("select[data-f='tif']").value === "GTC" && q("select[data-f='sess']").value === "extended";

  // 4) formEpoch 丢弃过期「最多」响应 + 正常「最多」展示 .ot-allin-note
  q("[data-o='qmax']").click();
  q("[data-o='qset'][data-q='200']").click();
  if (maxQtyResolve) maxQtyResolve();
  await tick(); await tick();
  const qtyAfterStaleMax = q("input[data-f='qty']").value;
  q("[data-o='qmax']").click();
  if (maxQtyResolve) maxQtyResolve();
  await tick(); await tick();
  const maxHintShown = !!q(".ot-allin-note") && q(".ot-allin-note").textContent.indexOf("1250") >= 0;

  // 5) 内嵌挂单 (2) + 行内撤 TWS 手动单弹出 OrderModal
  const ordCount = qa(".ot-ord-row").length;
  const hasTwsTag = q(".ot-ord-sec").textContent.indexOf("TWS") >= 0;
  const manualCancelBtn = q("[data-o='ordcancel'][data-manual='1']");
  manualCancelBtn.click();
  const cancelModalOpen = q("#otMask").classList.contains("on");
  q("#otMask [data-mc='no']").click();

  // 6) 点「平仓」锁死数量 600 + 对手价 86.25 + 隐藏快捷档与附加栏 + 弹出双按钮高醒目核对弹窗
  q("[data-o='close']").click();
  const flattenLocked = !!q(".otqty-lock") && q("input[data-f='qty']").value === "600" && q("input[data-f='lmt']").value === "86.25" && !q("[data-o='qmax']") && !q(".ot-att-bar");
  q("[data-o='submit']").click();
  await tick(); await tick();
  const dlg = q("#otMask .otdlg");
  const modalHasDirSell = dlg.classList.contains("dir-sell");
  const modalHasHero = !!q("#otMask .dlg-hero");
  const modalHasAutoCancel = !!q("#otMask .ot-auto-cancel");
  const modalFooterBtnCount = qa("#otMask .otdf button").length;
  const modalHasHeaderEdit = !!q("#otMask .otdh [data-m='edit']");
  const modalNoUsd = q("#otMask .otdb").textContent.indexOf("USD") < 0;
  const modalNoDupTif = q("#otMask .otdb").innerHTML.indexOf("<span>有效期</span>") < 0;
  const modalOkText = q("#otMask [data-m='ok']").textContent.trim();
  q("#otMask [data-m='no']").click();

  // 7) 从「平仓」切回「买入」与「卖出」，默认恢复 100 / GTC / 盘外 / 价格管理算法
  q("[data-o='side'][data-v='buy']").click();
  const qtyResetAfterFlat = q("input[data-f='qty']").value;
  const buyDefaultsAfterFlat = q("select[data-f='tif']").value === "GTC" && q("select[data-f='sess']").value === "extended" && !!q("input[data-f='pma']").checked;
  q("[data-o='side'][data-v='sell']").click();
  const sellDefaults = q("select[data-f='tif']").value === "GTC" && q("select[data-f='sess']").value === "extended" && !!q("input[data-f='pma']").checked;

  process.stdout.write(JSON.stringify({
    openedByDefault, hasCloseTab, hasQtyModeBtn, hasOccBanner, noBilingualType, presets, stkQuoteLabels,
    noAttSub, conciseFoot, qtyInc, qtyFloor, qtyFromFloor, tifVal, rthChecked, pmaChecked, rthDisabledOnMkt,
    locTifDay, restoredAfterLoc,
    qtyAfterStaleMax, maxHintShown, ordCount, hasTwsTag, cancelModalOpen, flattenLocked,
    modalHasDirSell, modalHasHero, modalHasAutoCancel, modalFooterBtnCount, modalHasHeaderEdit,
    modalNoUsd, modalNoDupTif, modalOkText, qtyResetAfterFlat, buyDefaultsAfterFlat, sellDefaults,
  }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    script = tmp_path / "ticket_v7_test.js"
    script.write_text(js, encoding="utf-8")
    proc = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=20, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    out = json.loads(proc.stdout)
    assert out == {
        "openedByDefault": True,
        "hasCloseTab": True,
        "hasQtyModeBtn": False,
        "hasOccBanner": False,
        "noBilingualType": True,
        "presets": ["100", "200", "300", "500", "最多"],
        "stkQuoteLabels": ["买", "中", "卖"],
        "noAttSub": True,
        "conciseFoot": True,
        "qtyInc": "150",
        "qtyFloor": "1",
        "qtyFromFloor": "50",
        "tifVal": "GTC",
        "rthChecked": True,
        "pmaChecked": True,
        "rthDisabledOnMkt": True,
        "locTifDay": True,
        "restoredAfterLoc": True,
        "qtyAfterStaleMax": "200",
        "maxHintShown": True,
        "ordCount": 2,
        "hasTwsTag": True,
        "cancelModalOpen": True,
        "flattenLocked": True,
        "modalHasDirSell": True,
        "modalHasHero": True,
        "modalHasAutoCancel": True,
        "modalFooterBtnCount": 2,
        "modalHasHeaderEdit": False,
        "modalNoUsd": True,
        "modalNoDupTif": True,
        "modalOkText": "自动全撤并平仓",
        "qtyResetAfterFlat": "100",
        "buyDefaultsAfterFlat": True,
        "sellDefaults": True,
    }


def test_order_ticket_sheet_zero_redundancy_and_orphan_engine_cancel(engine, fake):
    """核对单禁止中英叠词与 USD/股后缀；无草稿本引擎挂单同样可经一次性令牌安全撤单。"""
    from datetime import datetime
    from ibkr_engine.order_ticket import ET, TicketMarket, _TYPE_ZH, prepare_ticket
    from ibkr_engine.trading.flatten_max import confirm_manual_order_cancel, issue_manual_cancel_token

    assert _TYPE_ZH["LMT"] == "限价"
    assert _TYPE_ZH["STP LMT"] == "止损限价"
    prepared, err = prepare_ticket(
        {"symbol": "SNDK", "side": "BUY", "qty": 100, "order_type": "LMT", "limit_price": 86.25, "tif": "DAY", "outside_rth": True},
        TicketMarket(name="闪迪", last=86.35, bid=86.25, ask=86.40, con_id=123),
        now=datetime(2026, 6, 1, 10, 0, tzinfo=ET),
    )
    assert err == "" and prepared is not None
    assert prepared.sheet["order_type_zh"] == "限价"
    assert prepared.sheet["notional_zh"].startswith("$") and "USD" not in prepared.sheet["notional_zh"]
    assert prepared.sheet["commission_zh"].startswith("$") and "USD" not in prepared.sheet["commission_zh"]
    rows_map = dict(prepared.sheet["rows"])
    assert rows_map["数量"] == "100"
    assert "USD" not in rows_map["预估金额"] and "USD" not in rows_map["预估佣金"]

    fake.set_positions([Position("AAPL", 265598, qty=600.0, avg_cost=180.0, market_price=190.0)])
    fake.inject_open_order(ObservedOrder(ib_order_id=9001, perm_id=19001, client_id=engine.cfg.ib_client_id, symbol="AAPL", side="SELL", qty=400, filled=0, remaining=400, order_type="LMT", limit_price=195.0, tif="GTC", status="Submitted", con_id=265598, sec_type="STK"))
    gw = _arm_v7(engine, fake)
    tok, terr = issue_manual_cancel_token(engine, 19001, actor="panel")
    assert terr == "" and tok
    res = confirm_manual_order_cancel(engine, 19001, token=tok, actor="panel")
    assert res["ok"] is True
    assert any(c[0] == "cancel" and c[1] == 9001 for c in gw.calls)
