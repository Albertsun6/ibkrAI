"""提示词热覆写设置面板、IBKR 201 new total 变体、未译收件箱与多 Engine 隔离测试。"""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ibkr_engine import prompts
from ibkr_engine.config import load_config
from ibkr_engine.ib.fake import FakeBroker
from ibkr_engine.ib.safe_client import SafeBroker
from ibkr_engine.models import Position
from ibkr_engine.notify import WebhookNotifier
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.runtime import Engine
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trading.ib_error_zh import translate_ibkr_error
from ibkr_engine.web.app import create_app


def _csrf_headers(engine: Engine) -> dict[str, str]:
    return {
        "Origin": "http://testserver",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-CSRF-Token": panel_csrf_token(engine),
    }


def test_ibkr_201_new_total_variant_with_br_extracts_exact_gap():
    raw = (
        "201 Order rejected - reason:We are unable to accept your order. Your Available Funds are in sufficient "
        "to cover the change in the <br>account's margin requirements if this order executes. In order to obtain "
        "the desired position your Equity with<br> Loan Value [75260.02 USD] must exceed the new total Initial Margin of [75788.12 USD]."
    )
    kind, zh = translate_ibkr_error(raw, record_inbox=False)
    assert kind == "margin_insufficient"
    assert "$75,260.02" in zh
    assert "$75,788.12" in zh
    assert "差 $528.10" in zh
    assert "[#201]" in zh
    assert "<br>" not in zh


def test_prompts_admin_csrf_validation_hot_override_and_isolation(tmp_path, clock, fake):
    """验证 CSRF 拦截、数学 < 放行、HTML 标签/未知占位符/句号拒绝、双 Engine data_dir 物理隔离与前端覆写透传。"""
    from pathlib import Path
    from helpers import enabled_example_strategy

    root = Path(__file__).resolve().parents[1]
    d1, d2 = tmp_path / "eng1", tmp_path / "eng2"
    d1.mkdir()
    d2.mkdir()
    cfg1 = replace(load_config(root / "config" / "engine.yaml", data_dir=d1), account_mode="paper", panel_auth="token")
    cfg2 = replace(load_config(root / "config" / "engine.yaml", data_dir=d2), account_mode="paper", panel_auth="token")
    eng1 = Engine(cfg1, EngineStore.open(cfg1.sqlite_path, clock=clock), SafeBroker(fake), enabled_example_strategy(d1 / "s.yaml"), notifier=WebhookNotifier("", ""), clock=clock)
    eng2 = Engine(cfg2, EngineStore.open(cfg2.sqlite_path, clock=clock), SafeBroker(fake), enabled_example_strategy(d2 / "s.yaml"), notifier=WebhookNotifier("", ""), clock=clock)
    c1 = TestClient(create_app(eng1))
    c2 = TestClient(create_app(eng2))
    h1 = _csrf_headers(eng1)

    # 1) 写接口缺 CSRF 必须 403
    assert c1.put("/api/prompts/override", json={"overrides": {"guard.cross_buy": "买价高于现价"}}).status_code == 403

    # 2) 非法输入校验：HTML 标签 / 未知占位符 / 句尾句号均 400
    assert c1.put("/api/prompts/override", json={"overrides": {"guard.cross_buy": "<script>x</script>"}}, headers=h1).status_code == 400
    assert c1.put("/api/prompts/override", json={"overrides": {"guard.ext_price_cage": "偏离 {bad_var}%"}}, headers=h1).status_code == 400
    assert c1.put("/api/prompts/override", json={"overrides": {"guard.cross_buy": "带句号。"}}, headers=h1).status_code == 400

    # 3) 数学 < 放行，保存含 < 的 ibkr.margin_gap 自定义译文 + 前端 modal.readonly_banner 热覆写
    r_ok = c1.put(
        "/api/prompts/override",
        json={
            "overrides": {
                "ibkr.margin_gap": "账户抵押额偏低：{elv} < {req}{tag}",
                "modal.readonly_banner": "只读守护状态：测试自定义横幅",
            }
        },
        headers=h1,
    )
    assert r_ok.status_code == 200, r_ok.text
    body1 = r_ok.json()
    assert body1["override_count"] == 2
    assert body1["frontend_overrides"] == {"modal.readonly_banner": "只读守护状态：测试自定义横幅"}

    # 4) 隔离验证：eng2 绝不受 eng1 覆写影响
    body2 = c2.get("/api/prompts/config").json()
    assert body2["override_count"] == 0
    assert body2["frontend_overrides"] == {}

    # 5) 退役路由 /api/order-ticket/status 返回 404，引擎内部状态仍透传 frontend_overrides
    assert c1.get("/api/order-ticket/status").status_code == 404
    st1 = eng1.order_ticket_status()
    assert st1["prompt_overrides"] == {"modal.readonly_banner": "只读守护状态：测试自定义横幅"}
    st2 = eng2.order_ticket_status()
    assert st2["prompt_overrides"] == {}

    # 6) 在线试译走 eng1 自定义译文，且保留 margin_insufficient 分类
    t1 = c1.post(
        "/api/prompts/ibkr-rules",
        json={"op": "test", "sample": "201 Order rejected - reason:YOUR EQUITY WITH LOAN VALUE [75260.02 USD] must exceed the new total Initial Margin of [75788.12 USD]."},
        headers=h1,
    ).json()
    assert t1["ok"] is True and t1["kind"] == "margin_insufficient"
    assert t1["zh"] == "账户抵押额偏低：$75,260.02 < $75,788.12 [#201]"

    # 7) 单条重置与全量重置
    r_one = c1.post("/api/prompts/reset", json={"key": "modal.readonly_banner"}, headers=h1).json()
    assert r_one["override_count"] == 1 and r_one["frontend_overrides"] == {}
    r_all = c1.post("/api/prompts/reset", json={}, headers=h1).json()
    assert r_all["override_count"] == 0


def test_untranslated_inbox_sanitization_and_custom_rule_hot_apply(engine):
    """验证未命中英文自动脱敏入收件箱，新增包含词规则后热生效并自动清理收件箱。"""
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(engine)

    fake_acct = "U" + "99887766"
    with prompts.use_data_dir(engine.cfg.data_dir):
        k0, z0 = translate_ibkr_error(f"201 Order rejected - reason:Account {fake_acct} order 12345678 blocked by custom compliance XYZ test@example.com")
    assert k0 == "other" and "custom compliance XYZ" in z0

    cfg = client.get("/api/prompts/config").json()
    assert len(cfg["untranslated_inbox"]) == 1
    sample = cfg["untranslated_inbox"][0]["sample"]
    assert fake_acct not in sample and "[ACCT]" in sample
    assert "test@example.com" not in sample and "[EMAIL]" in sample
    assert "12345678" not in sample

    # 新增包含词规则（多词 && 匹配）
    r_add = client.post(
        "/api/prompts/ibkr-rules",
        json={"op": "upsert", "rule": {"match": "custom compliance && xyz", "code": 201, "kind": "permission", "zh": "触发券商合规拦截"}},
        headers=hdrs,
    ).json()
    assert r_add["ok"] is True
    assert len(r_add["custom_rules"]) == 1
    assert r_add["untranslated_inbox"] == []  # 已被规则覆盖的收件箱条目自动清理

    # 立即热生效
    r_test = client.post(
        "/api/prompts/ibkr-rules",
        json={"op": "test", "sample": "201 Order rejected - reason:blocked by custom compliance XYZ"},
        headers=hdrs,
    ).json()
    assert r_test["ok"] is True and r_test["kind"] == "permission"
    assert r_test["zh"] == "触发券商合规拦截 [#201]"


def test_flatten_max_keeps_margin_kind_even_when_user_overrides_zh(engine, fake):
    """验证用户将 ibkr.margin_gap 改成不含『保证金不足』的文案后，flatten_max 仍能通过透传 err_kind 精确分类。"""
    from test_order_ticket_v7_unification import _V7MockGateway

    class _MarginRejectGw(_V7MockGateway):
        def _place(self, order_id, contract, order):
            self.calls.append((int(order_id), contract, order))
            if getattr(order, "whatIf", False):
                qty = float(getattr(order, "totalQuantity", 0) or 0)
                if self.pos_qty > 0 and str(getattr(order, "action", "")).upper() == "SELL" and qty <= self.pos_qty:
                    super()._place(order_id, contract, order)
                    return
                self.what_if_result = {
                    "margin": "拿不到",
                    "warnings": [],
                    "reject": "201 Order rejected - reason:Your Equity with<br> Loan Value [75260.02 USD] must exceed the new total Initial Margin of [75788.12 USD].",
                }
                self._whatif_states[int(order_id)] = {}

    gw = _MarginRejectGw()
    engine.order_client = gw
    engine.cfg = replace(engine.cfg, trading_enabled=True)
    fake.set_readonly(confirmed=False)
    engine.start()
    fake.set_positions([Position("AAPL", 265598, qty=200.0, avg_cost=180.0, market_price=190.0)])
    gw.pos_qty = 200.0
    client = TestClient(create_app(engine))
    hdrs = _csrf_headers(engine)

    # 用户把 ibkr.margin_gap 改成完全不含「保证金不足」的自定义中文
    r_ov = client.put("/api/prompts/override", json={"overrides": {"ibkr.margin_gap": "抵押额不够（差 {gap}）{tag}"}}, headers=hdrs)
    assert r_ov.status_code == 200

    r_sell = client.post("/api/order-ticket/max-qty", json={"symbol": "AAPL", "sec_type": "STK", "side": "SELL", "order_type": "LMT", "limit_price": 190.0}, headers=hdrs).json()
    assert r_sell["ok"] is True and r_sell["max_qty"] == 200 and r_sell["short_restricted"] is False
    assert "抵押额不够（差 $528.10）" in r_sell["message"]
