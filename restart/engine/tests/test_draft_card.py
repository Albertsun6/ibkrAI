"""挂单草稿卡片（#72）：三条腿、数量和金额、最大亏损、字段来源、超限再确认、短号、「可以」、15 分钟。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.draft_card import (
    HARD_LIMIT_NOTE,
    NO_STOP_LOSS_ZH,
    card_legs,
    hard_limit_reasons,
    max_loss_view,
)
from ibkr_engine.models import AccountPnL, Draft
from ibkr_engine.trading.confirm_id import resolve_confirm_draft, short_draft_id
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]


def _draft(**kwargs) -> Draft:
    extra = {
        "tif": "DAY",
        "sec_type": "STK",
        "multiplier": 1,
        "expires_at": "2026-10-03T16:20:00+00:00",
        "legs": [
            {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 10, "limit_price": 180, "stop_price": None, "notional_usd": 1800},
            {"role": "take_profit", "side": "SELL", "order_type": "LMT", "qty": 10, "limit_price": 200, "stop_price": None, "notional_usd": 2000},
            {"role": "stop", "side": "SELL", "order_type": "STP LMT", "qty": 10, "limit_price": 168, "stop_price": 170, "notional_usd": 1680},
        ],
    }
    extra.update(kwargs.pop("extra", {}))
    base = dict(
        id="abcdef1234567890abcdef1234567890",
        idempotency_key="k",
        strategy_id="chat",
        rule_id="chat",
        symbol="AAPL",
        con_id=265598,
        side="BUY",
        qty=10,
        order_type="LMT",
        limit_price=180,
        reason="测试",
        state=DraftState.PENDING_CONFIRM,
        target_qty=10,
        current_qty=0,
        notional_usd=1800,
        example=False,
        created_at="2026-10-03T16:00:00+00:00",
        extra=extra,
    )
    base.update(kwargs)
    return Draft(**base)


def test_max_loss_uses_the_worse_stop_price():
    view = max_loss_view(_draft())
    # 买入 180，止损触发 170、限价 168。亏损更大的是 168。10 股 → 120。
    assert view["stop_price_used"] == 168
    assert view["max_loss_usd"] == 120
    assert "最大可能亏损 120.00 美元" in view["max_loss_zh"]
    assert "168.00" in view["max_loss_zh"]


def test_naked_buy_card_names_missing_legs_and_uncapped_loss():
    draft = _draft(
        side="BUY",
        extra={
            "no_bracket": True,
            "max_loss_zh": "最大亏损：不封顶，没有上限",
            "legs": [],
        },
    )
    view = max_loss_view(draft)
    assert "无止盈止损" in view["max_loss_zh"]
    assert NO_STOP_LOSS_ZH in view["max_loss_zh"]
    assert "不封顶" in view["max_loss_zh"]
    pub = _public(draft)
    legs_by_role = {leg["role"]: leg for leg in pub["card_legs"]}
    assert legs_by_role["take_profit"]["absent"] is True
    assert legs_by_role["stop"]["absent"] is True
    assert "无止盈止损" in pub["max_loss_zh"]
    assert NO_STOP_LOSS_ZH in pub["max_loss_zh"]


def test_card_shows_each_leg_order_id():
    draft = _draft(
        ib_order_id=201,
        extra={
            "bracket_ids": {
                "parent": {"order_id": 201},
                "take_profit": {"order_id": 202},
                "stop_loss": {"order_id": 203},
            },
            "child_order_ids": [202, 203],
        },
    )
    legs = {leg["role"]: leg for leg in card_legs(draft)}
    assert legs["parent"]["order_id"] == 201
    assert legs["take_profit"]["order_id"] == 202
    assert legs["stop"]["order_id"] == 203
    pub_legs = {leg["role"]: leg for leg in _public(draft)["card_legs"]}
    assert pub_legs["parent"]["order_id"] == 201
    assert pub_legs["take_profit"]["order_id"] == 202
    assert pub_legs["stop"]["order_id"] == 203


def test_missing_stop_says_loss_is_uncapped():
    draft = _draft(
        extra={
            "legs": [
                {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": 10, "limit_price": 180, "stop_price": None, "notional_usd": 1800},
            ]
        }
    )
    view = max_loss_view(draft)
    assert view["max_loss_usd"] is None
    assert view["max_loss_zh"] == NO_STOP_LOSS_ZH
    legs = card_legs(draft)
    assert [leg["role"] for leg in legs] == ["parent", "take_profit", "stop"]
    assert legs[1]["absent"] and legs[2]["absent"]


def test_one_card_shows_three_legs_qty_and_amount():
    pub = _public()
    legs = {leg["role"]: leg for leg in pub["card_legs"]}
    assert list(legs.keys()) == ["parent", "take_profit", "stop"]
    assert legs["parent"]["label"] == "主单" and legs["parent"]["qty_zh"] == "10 股" and legs["parent"]["amount_zh"] == "1,800.00"
    assert legs["take_profit"]["label"] == "止盈" and legs["take_profit"]["qty_zh"] == "10 股" and legs["take_profit"]["amount_zh"] == "2,000.00"
    assert legs["stop"]["label"] == "止损" and legs["stop"]["qty_zh"] == "10 股" and legs["stop"]["amount_zh"] == "1,680.00"
    all_fields = [f for leg in pub["card_legs"] for f in leg["fields"]]
    assert all(f["origin_zh"] == "AI填写" and f["origin"] == "ai" for f in all_fields)


def test_user_edited_field_is_marked_and_highlighted():
    draft = _draft(extra={"field_origin": {"parent.limit_price": "user", "parent.qty": "ai"}})
    parent = next(leg for leg in card_legs(draft) if leg["role"] == "parent")
    by_key = {field["key"]: field for field in parent["fields"]}
    assert by_key["limit_price"]["origin_zh"] == "峰哥改过"
    assert by_key["qty"]["origin_zh"] == "AI填写"
    assert by_key["notional_usd"]["origin"] == "user"
    pub_parent = next(leg for leg in _public(draft)["card_legs"] if leg["role"] == "parent")
    pub_by_key = {field["key"]: field for field in pub_parent["fields"]}
    assert pub_by_key["limit_price"]["origin_zh"] == "峰哥改过"
    assert pub_by_key["limit_price"]["origin"] == "user"
    assert pub_by_key["qty"]["origin_zh"] == "AI填写"


def test_hard_limit_reasons_use_remaining_config_not_cancelled_notional_cap():
    class Cfg:
        cushion_orange = 0.025
        cushion_red = 0.025

    assert hard_limit_reasons(_draft(), cfg=Cfg(), cushion=None) == []
    assert hard_limit_reasons(_draft(), cfg=Cfg(), cushion=0.2) == []
    low = hard_limit_reasons(_draft(), cfg=Cfg(), cushion=0.01)
    assert low and "cushion_orange" in low[0]
    assert "橙线" in low[0]
    assert "15000" not in " ".join(low)
    flagged = _draft(extra={"risk_checks": [{"gate": "daily_draft_count", "ok": False, "message": "今日规则草稿张数超了"}]})
    reasons = hard_limit_reasons(flagged, cfg=Cfg(), cushion=0.5)
    assert reasons == ["今日规则草稿张数超了"]
    assert "峰哥 2026-10-05 11:15 已定" in HARD_LIMIT_NOTE
    assert "按橙线 2.5% 触发" in HARD_LIMIT_NOTE


def test_orange_line_triggers_at_two_and_a_half_percent_even_if_red_is_lower():
    class Orange:
        cushion_orange = 0.025
        cushion_red = 0.0125

    draft = _draft()
    below = hard_limit_reasons(draft, cfg=Orange(), cushion=0.024)
    exact = hard_limit_reasons(draft, cfg=Orange(), cushion=0.025)
    above = hard_limit_reasons(draft, cfg=Orange(), cushion=0.026)
    assert below and "触及或低于橙线 2.50%（risk.cushion_orange）" in below[0]
    assert "2.40%" in below[0]
    assert exact and "2.50%" in exact[0] and "橙线 2.50%" in exact[0]
    assert above == []
    # 红线已经降到 1.25% 时，2.4% 高于红线，仍按橙线再确认。
    assert "cushion_red" not in below[0]

    class MissingOrange:
        cushion_red = 0.0125

    fallback = hard_limit_reasons(draft, cfg=MissingOrange(), cushion=0.024)
    assert fallback and "橙线 2.50%" in fallback[0]


def test_panel_card_edit_provenance_and_over_limit_double_confirm(engine, fake):
    engine.start()
    fake.set_pnl(
        AccountPnL(
            daily_pnl=0.0,
            unrealized_pnl=0.0,
            realized_pnl=0.0,
            net_liquidation=100000,
            cushion=0.01,
        )
    )
    message = engine.accept_chat_sentence(
        "买入 AAPL 10 股 限价 180 止盈 200 触发价 170 限价 168",
        actor="fengge",
    )
    assert "三条腿" in message
    draft = engine.store.list_drafts()[-1]
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    snap = client.get("/api/snapshot").json()
    pending_row = next(row for row in snap["drafts_pending"] if row["id"] == draft.id)
    assert pending_row["short_id"] == draft.id[:8].upper()
    assert pending_row["symbol"] == "AAPL"
    assert pending_row["notional_usd"] == 1800.0
    assert "还剩" in pending_row["expiry_zh"] and "满 15 分钟不能确认" in pending_row["expiry_zh"]
    modal_js = (Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "order-modal.js").read_text(encoding="utf-8")
    assert 'type="checkbox"' not in modal_js
    assert "没有不再询问" not in modal_js and "reqGlobalCancel" not in modal_js

    assert client.post(
        f"/actions/draft-fields/{draft.id}",
        data={"parent.limit_price": "181", "parent.qty": "10"},
        follow_redirects=False,
    ).status_code == 404
    assert client.post(
        f"/actions/confirm/{draft.id}",
        data={"confirm_token": "x"},
        follow_redirects=False,
    ).status_code == 404
    edit_msg = engine.revise_draft_fields(
        draft.id,
        {"parent.limit_price": "181", "parent.qty": "10"},
        "fengge",
        "127.0.0.1",
    )
    assert "峰哥改过" in edit_msg
    fresh = engine.store.get_draft(draft.id)
    assert fresh.limit_price == 181
    assert (fresh.extra or {})["field_origin"]["parent.limit_price"] == "user"
    assert (fresh.extra or {})["field_origin"].get("parent.qty", "ai") == "ai"
    again_row = next(row for row in client.get("/api/snapshot").json()["drafts_pending"] if row["id"] == draft.id)
    assert again_row["field_origin"]["parent.limit_price"] == "user"

    token = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "submit"}).json()["token"]
    assert token
    blocked = client.post(
        f"/api/order-ticket/draft/{draft.id}/confirm",
        json={"confirmed": True, "confirm_token": token, "ack_warnings": False, "ack_over_limit": False},
    )
    assert blocked.status_code == 200
    blocked_body = blocked.json()
    assert blocked_body["ok"] is False
    assert "超过硬限制" in blocked_body["message"]
    assert "没有不再询问" in blocked_body["message"]
    assert engine.store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM

    skipped = engine.confirm_and_submit(
        draft.id,
        {
            "draft_id": draft.id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": "fengge",
            "utterance": "",
            "confirm_token": blocked_body.get("confirm_token") or token,
            "ack_over_limit": "1",
            "dont_ask_again": "1",
        },
    )
    assert "没有不再询问" in skipped["message"]
    assert engine.store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM

    token2 = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "submit"}).json()["token"]
    done = client.post(
        f"/api/order-ticket/draft/{draft.id}/confirm",
        json={"confirmed": True, "confirm_token": token2, "ack_over_limit": True},
    )
    assert done.status_code == 200
    assert "交易开关未打开" in done.json()["message"]
    assert engine.cfg.trading_enabled is False


def test_spoken_keyi_maps_to_the_card_short_id(engine):
    engine.accept_chat_sentence("卖出 AAPL 5 股 限价 200", actor="fengge")
    draft = engine.store.list_drafts()[-1]
    short = short_draft_id(draft.id)
    found, err = resolve_confirm_draft(engine.store, short.upper())
    assert err == "" and found.id == draft.id
    extra = draft.extra or {}

    def cred(utterance, draft_id):
        return {
            "draft_id": draft_id,
            "channel": "voice",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": "fengge",
            "utterance": utterance,
            "symbol": draft.symbol,
            "side": draft.side,
            "qty": draft.qty,
            "order_type": draft.order_type,
            "limit_price": draft.limit_price,
            "tif": extra.get("tif") or "DAY",
            "notional": draft.notional_usd,
        }

    wrong = engine.confirm_and_submit(draft.id, cred(f"可以 {'f' * 8}", draft.id))
    assert wrong["status"] == "rejected"
    assert short.upper() in wrong["message"]
    assert "只确认这一张" in wrong["message"]

    bare = engine.confirm_and_submit(draft.id, cred("可以", ""))
    assert bare["status"] == "rejected"
    assert "最新" in bare["message"] or "草稿号" in bare["message"]

    mapped = engine.confirm_and_submit(short, cred(f"可以 {short.upper()}", short))
    assert mapped["status"] == "disabled"
    assert "交易开关未打开" in mapped["message"]
    assert engine.store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM


def test_expired_draft_cannot_be_confirmed(engine, clock):
    engine.accept_chat_sentence("卖出 AAPL 5 股 限价 200", actor="fengge")
    draft = engine.store.list_drafts()[-1]
    clock.advance(16 * 60)
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    snap = client.get("/api/snapshot").json()
    exp_row = next(row for row in snap["drafts_pending"] if row["id"] == draft.id)
    assert "已过期，不能确认" in exp_row["expiry_zh"]
    token = client.post(f"/api/order-ticket/confirm-token/{draft.id}", json={"action": "submit"})
    assert token.status_code == 400
    assert "15 分钟" in token.json()["error"]
    outcome = engine.confirm_and_submit(
        draft.id,
        {
            "draft_id": draft.id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": "fengge",
            "utterance": "",
            "confirm_token": "ignored",
        },
    )
    assert outcome["status"] == "rejected"
    assert "15 分钟" in outcome["message"]
    assert engine.store.get_draft(draft.id).state == DraftState.PENDING_CONFIRM
    expired = engine.store.expire_due()
    assert expired and expired[0].state == DraftState.EXPIRED


def test_js_card_renders_the_same_phrases():
    import re

    static_dir = ROOT / "src" / "ibkr_engine" / "web" / "static"
    tpl_html = (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html").read_text(encoding="utf-8")
    btn_m = re.search(r'<button\b[^>]*\bid="(orders-global-cancel)"[^>]*>', tpl_html)
    assert btn_m is not None, "dashboard.html missing #orders-global-cancel button"
    assert 'data-ai-exempt="order-boundary"' in btn_m.group(0), "#orders-global-cancel must carry data-ai-exempt=order-boundary"
    btn_id = btn_m.group(1)

    assert not (static_dir / "draft-card.js").exists()
    assert not (static_dir / "order-page.js").exists()
    node = shutil.which("node")
    assert node
    script = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = {};
let globalCancelCalls = 0;
const context = {
  console,
  Date,
  OrderModal: { openGlobalCancel() { globalCancelCalls += 1; } },
  document: {
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    getElementById() { return null; },
  },
};
context.window = context;
context.globalThis = context;
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const tplBtnId = process.argv[2];
const fakeBtn = { id: tplBtnId, disabled: false, closest(sel) { return sel === "#" + tplBtnId ? fakeBtn : null; } };
(listeners.click || []).forEach((fn) => fn({ target: fakeBtn }));
if (globalCancelCalls !== 1) process.exit(2);
fakeBtn.disabled = true;
(listeners.click || []).forEach((fn) => fn({ target: fakeBtn }));
if (globalCancelCalls !== 1) process.exit(3);
"""
    done = subprocess.run([node, "-e", script, str(static_dir / "order-hub.js"), btn_id], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def _public(draft: Draft | None = None) -> dict:
    from datetime import datetime, timezone

    from ibkr_engine.draft_card import enrich_public_draft

    item = draft or _draft()

    class Cfg:
        cushion_red = 0.025

    payload = {
        "id": item.id,
        "rule_id": item.rule_id,
        "symbol": item.symbol,
        "con_id": item.con_id,
        "side": item.side,
        "qty": item.qty,
        "limit_price": item.limit_price,
        "order_type": item.order_type,
        "state": item.state.value,
        "state_zh": item.state_zh,
        "reason": item.reason,
        "notional_usd": item.notional_usd,
        "tif": "DAY",
        "sec_type": "STK",
        "source": "chat",
        "how_to_zh": "峰哥确认后才下单。",
        "risk_checks": [],
        "whatif_warnings": [],
    }
    return enrich_public_draft(payload, item, now=datetime(2026, 10, 3, 16, 5, tzinfo=timezone.utc), cfg=Cfg(), cushion=0.2)
