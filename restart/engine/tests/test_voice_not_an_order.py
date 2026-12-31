"""提问、假设、说过去的事都不是下单：语音不弹核对窗，也不出改撤单。正常指令照旧。"""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from ibkr_engine import voice_local_intent
from ibkr_engine.models import Position, Quote
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.voice_order.safety import validate_utterance_safety
from ibkr_engine.web.app import create_app

NOT_ORDERS = [
    "苹果该不该限价250卖掉10股",
    "应不应该限价250卖出10股苹果",
    "要不要限价250卖出10股苹果比较好",
    "限价200买入100股苹果会怎么样呢你觉得",
    "假如限价200买入100股苹果会怎样",
    "要是限价200买入100股苹果会亏",
    "假设我限价200买入100股苹果",
    "如果苹果跌到200就限价200买100股",
    "昨天我以250卖出了10股苹果",
    "昨天我卖了10股苹果，限价250",
    "昨天限价250卖了10股苹果",
    "昨天我把10股苹果限价250卖掉了",
    "上周五限价250卖出10股苹果了",
    "刚才限价200买了100股苹果",
    "我刚买了100股苹果限价200",
    "苹果已经限价250卖了10股",
]
REAL_ORDERS = [
    "限价250卖出10股苹果",
    "限价200买入100股苹果",
    "把苹果平了",
    "把昨天买的苹果平了",
    "上周买的苹果限价250卖出10股",
    "按昨天收盘价卖了苹果",
    "只要是苹果的挂单都撤掉",
    "刚才那单撤了",
    "撤掉刚才的单",
    "刚才的单撤了",
    "昨天的苹果挂单撤了",
    "把刚才那笔改到186",
    "当英伟达正股跌破135时，买入两张12月18日130看跌期权限价4.2",
    "自动交易，苹果最低183最高187",
]


@pytest.fixture
def panel(engine, fake):
    fake.set_quotes([Quote("AAPL", 265598, last=240.0, bid=239.9, ask=240.1)])
    fake.set_positions([Position("AAPL", 265598, qty=100, avg_cost=170, market_price=240, sec_type="STK", multiplier=1)])
    engine.start()
    return engine


def say(engine, text, **kw):
    return asyncio.run(
        voice_local_intent.dispatch_local_fixed_intent(engine, utterance=text, context={"page": "positions", "symbol": "AAPL"}, **kw)
    )


@pytest.mark.parametrize("text", NOT_ORDERS)
def test_talk_never_opens_a_sheet(panel, text):
    for out in (
        say(panel, text),
        TestClient(create_app(panel), headers={"X-CSRF-Token": panel_csrf_token(panel)}).post("/api/voice-order/parse", json={"text": text}).json(),
    ):
        assert out["ok"] is False, out
        assert "preview_id" not in json.dumps(out)
        assert out["message"]


def test_conditional_talk_says_what_to_say_instead(panel):
    assert "限价" in say(panel, "如果苹果跌到200就限价200买100股")["message"]


@pytest.mark.parametrize("text", REAL_ORDERS)
def test_plain_commands_still_pass_the_gate(text):
    assert validate_utterance_safety(text) == ""


def test_plain_order_still_opens_a_sheet(panel):
    out = say(panel, "限价250卖出10股苹果")
    assert out["ok"] is True, out
    assert "preview_id" in json.dumps(out)


def test_talk_does_not_fill_in_a_half_said_order(panel):
    """问「买多少股」时说了句昨天的事，不能把里面的数字当成答案。"""
    first = say(panel, "限价200买入苹果", interactive_probe=True)
    assert first["status"] == "need_clarify", first
    for text in ("昨天我卖了10股", "如果是10股"):
        again = say(panel, text, interactive_probe=True, probe_id=first["probe_id"])
        assert "preview_id" not in json.dumps(again), again
        assert again["status"] == "need_clarify"
