"""对话下单阶段 B：只出限价和止损限价草稿，不报单。"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.chat.service import handle_sentence
from ibkr_engine.company_names import CompanyName
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
CHAT = ROOT / "src" / "ibkr_engine" / "chat"
NAMES = {"AAPL": CompanyName(zh="苹果", en="Apple")}


def _price(symbol: str) -> float | None:
    return 190.0 if symbol.upper() == "AAPL" else None


def _one(_symbol: str) -> dict:
    return {
        "rows": [
            {
                "con_id": 265598,
                "symbol": "AAPL",
                "long_name": "Apple Inc.",
                "primary_exchange": "NASDAQ",
                "min_tick": 0.01,
            }
        ],
        "error": "",
    }


def _handle(text: str, pending=None, **kwargs):
    return handle_sentence(
        text,
        pending,
        names=NAMES,
        price_of=kwargs.get("price_of", _price),
        contracts_of=kwargs.get("contracts_of", _one),
        model=kwargs.get("model"),
    )


def test_chat_package_cannot_place_orders():
    for path in CHAT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "placeOrder" not in text
        assert "trading.submit" not in text
        assert "submit_confirmed_draft" not in text


def test_explicit_naked_buy_has_no_bracket_and_uncapped_loss():
    got = _handle("买入 AAPL 10 股 限价 180 无止盈止损")
    assert got["kind"] == "draft"
    assert not got["order"]["legs"]
    assert got["order"]["no_bracket"] is True
    assert "无止盈止损" in got["message"]
    assert "最大亏损：不封顶，没有上限" in got["message"]
    assert "AAPL" in got["message"]
    assert "买入" in got["message"]
    assert "10" in got["message"]
    assert "限价" in got["message"]
    assert "预计金额" in got["message"]
    asked = _handle("买入 AAPL 10 股 限价 180")
    assert asked["kind"] == "ask"
    done = _handle("裸买", asked["pending"])
    assert done["kind"] == "draft"
    assert not done["order"]["legs"]
    assert "无止盈止损" in done["message"]
    assert "不封顶" in done["message"]
    clash = _handle("买入 AAPL 10 股 限价 180 无止盈止损 止盈 200")
    assert clash["kind"] == "reject"


def test_plain_buy_asks_then_becomes_bracket():
    got = _handle("买入 AAPL 10 股 限价 180")
    assert got["kind"] == "ask"
    assert got["order"] is None
    assert "止盈" in got["message"]
    done = _handle("止盈 200，触发价 170，限价 168", got["pending"])
    assert done["kind"] == "draft"
    legs = done["order"]["legs"]
    assert len(legs) == 3
    assert legs[0]["side"] == "BUY" and legs[0]["order_type"] == "LMT" and legs[0]["limit_price"] == 180
    assert legs[1]["side"] == "SELL" and legs[1]["order_type"] == "LMT" and legs[1]["limit_price"] == 200
    assert legs[2]["side"] == "SELL" and legs[2]["order_type"] == "STP LMT"
    assert legs[2]["stop_price"] == 170 and legs[2]["limit_price"] == 168
    assert "预计金额" in done["message"]


def test_bare_buy_asks_once_then_accepts_side():
    first = _handle("买 AAPL 10 股 限价 180")
    assert first["kind"] == "ask"
    assert first["order"] is None
    assert "买入" in first["message"]
    second = _handle("买入", first["pending"])
    assert second["kind"] == "ask"
    assert "止盈" in second["message"]
    third = _handle("止盈 200，触发价 170，限价 168", second["pending"])
    assert third["kind"] == "draft"
    assert third["order"]["legs"][0]["side"] == "BUY"
    junk = _handle("嗯", first["pending"])
    assert junk["kind"] == "reject"
    assert junk["pending"] is None


def test_market_order_is_rejected_in_chinese():
    got = _handle("市价买入 AAPL 10 股")
    assert got["kind"] == "reject"
    assert "市价" in got["message"]
    assert got["order"] is None


def test_standalone_take_profit_is_rejected():
    got = _handle("这只苹果止盈到 200")
    assert got["kind"] == "reject"
    assert "单独止盈" in got["message"]


def test_stop_limit_needs_two_prices():
    got = _handle("卖出 AAPL 10 股 止损限价 170")
    assert got["kind"] == "ask"
    assert "触发价" in got["message"]
    done = _handle("触发价 170 限价 168", got["pending"])
    assert done["kind"] == "draft"
    assert done["order"]["order_type"] == "STP LMT"
    assert done["order"]["stop_price"] == 170
    assert done["order"]["limit_price"] == 168


def test_stop_prices_on_the_wrong_side_are_rejected():
    buy = _handle("买入 AAPL 10 股 止损限价 触发价 170 限价 171")
    assert buy["kind"] == "reject"
    assert "高于现价" in buy["message"]
    sell = _handle("卖出 AAPL 10 股 止损限价 触发价 170 限价 175")
    assert sell["kind"] == "reject"
    assert "低于或等于触发价" in sell["message"]


def test_option_and_bracket_are_rejected():
    opt = _handle("买入 AAPL 1 股 看涨期权 限价 2")
    assert opt["kind"] == "reject"
    assert "期权" in opt["message"]
    bracket = _handle("买入 AAPL 10 股 限价 180 止盈 200 触发价 170 限价 168")
    assert bracket["kind"] == "draft"
    assert len(bracket["order"]["legs"]) == 3
    wrong = _handle("买入 AAPL 10 股 限价 180 止盈 185 触发价 170 限价 168")
    assert wrong["kind"] == "reject"
    assert "止盈" in wrong["message"]


def test_multiple_contracts_ask_for_a_choice():
    def many(_symbol: str) -> dict:
        return {
            "rows": [
                {"con_id": 1, "symbol": "AAPL", "long_name": "苹果甲", "primary_exchange": "NASDAQ", "min_tick": 0.01},
                {"con_id": 2, "symbol": "AAPL", "long_name": "苹果乙", "primary_exchange": "NYSE", "min_tick": 0.01},
            ],
            "error": "",
        }

    first = _handle("卖出 AAPL 5 股 限价 200", contracts_of=many)
    assert first["kind"] == "ask"
    assert first["order"] is None
    assert "1." in first["message"]
    second = _handle("2", first["pending"], contracts_of=many)
    assert second["kind"] == "draft"
    assert second["order"]["con_id"] == 2


def test_unknown_sentence_uses_model_and_fails_closed_without_one():
    def boom(_text: str) -> dict:
        return {"ok": False, "message": "模型暂时不可用。没有草稿，也没有下单。"}

    missed = _handle("帮我处理一下那个", model=boom)
    assert missed["kind"] == "reject"
    assert missed["order"] is None

    def filled(_text: str) -> dict:
        return {
            "ok": True,
            "fields": {
                "symbol": "AAPL",
                "side": "SELL",
                "qty": 4,
                "order_type": "LMT",
                "limit_price": 210,
            },
        }

    got = _handle("帮我处理一下那个", model=filled)
    assert got["kind"] == "draft"
    assert got["order"]["side"] == "SELL"
    assert got["order"]["qty"] == 4


def test_chat_draft_expires_after_15_minutes(engine, clock):
    from datetime import timedelta

    from ibkr_engine.state_machine import _parse_ts

    engine.accept_chat_sentence("卖出 AAPL 5 股 限价 200", actor="fengge")
    draft = [d for d in engine.store.list_drafts() if (d.extra or {}).get("source") == "chat"][-1]
    born = _parse_ts(draft.created_at)
    exp = _parse_ts(str((draft.extra or {}).get("expires_at") or ""))
    assert born is not None and exp is not None
    assert exp - born <= timedelta(minutes=15, seconds=1)
    clock.advance(16 * 60)
    expired = engine.store.expire_due()
    assert expired and expired[0].id == draft.id
    assert engine.store.get_draft(draft.id).state.value == "EXPIRED"


def test_engine_writes_chat_draft_without_placing(engine):
    message = engine.accept_chat_sentence(
        "买入 AAPL 10 股 限价 180 止盈 200 触发价 170 限价 168",
        actor="fengge",
    )
    assert "三条腿" in message
    drafts = engine.store.list_drafts()
    chat = [d for d in drafts if (d.extra or {}).get("source") == "chat"]
    assert len(chat) == 1
    assert len((chat[0].extra or {}).get("legs") or []) == 3
    assert chat[0].state.value == "PENDING_CONFIRM"
    assert chat[0].con_id == 265598
    assert (chat[0].extra or {}).get("expires_at")
    assert engine.store.drafts_created_on(engine.clock.today_et().isoformat()) == 0
    engine.store.expire_due()
    assert engine.store.get_draft(chat[0].id).state.value == "PENDING_CONFIRM"
    outcome = engine.confirm_and_submit(
        chat[0].id,
        {
            "draft_id": chat[0].id,
            "channel": "panel",
            "confirmed_at": engine.clock.now_utc().isoformat(),
            "actor": "fengge",
            "utterance": "",
        },
    )
    assert outcome["status"] == "disabled"


def test_panel_has_input_and_no_daily_loss_pill(engine):
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    page = client.get("/")
    assert "日内熔断" not in page.text
    assert client.post("/actions/chat", data={"text": "卖出 AAPL 5 股 限价 200"}, follow_redirects=False).status_code == 404
    engine.accept_chat_sentence("卖出 AAPL 5 股 限价 200", actor="fengge")
    snap = client.get("/api/snapshot").json()
    assert "已写成草稿" in snap["chat_notice"]
    draft_id = engine.store.list_drafts()[-1].id
    assert client.post(f"/actions/confirm/{draft_id}", data={"ack_warnings": "0"}, follow_redirects=False).status_code == 404
    tok = client.post(f"/api/order-ticket/confirm-token/{draft_id}", json={"action": "submit"}).json()["token"]
    confirm_res = client.post(
        f"/api/order-ticket/draft/{draft_id}/confirm",
        json={"confirmed": True, "confirm_token": tok, "ack_warnings": False},
    ).json()
    assert "交易开关未打开" in confirm_res["message"]
    html = (ROOT / "src" / "ibkr_engine" / "web" / "templates" / "dashboard.html").read_text(encoding="utf-8")
    js = (ROOT / "src" / "ibkr_engine" / "web" / "static" / "panel-render.js").read_text(encoding="utf-8")
    assert "日内熔断" not in html
    assert "日内熔断" not in js
