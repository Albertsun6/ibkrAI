"""空格下单：标准说法本机直接处理，带条件、要查要算的交给模型（虚构数据）。"""

from __future__ import annotations

import asyncio

import pytest

from ibkr_engine import voice_local_intent
from ibkr_engine.models import Position, Quote


@pytest.fixture
def say(engine, fake):
    fake.set_quotes([Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1, market_data_type=1)])
    fake.set_positions([Position("AAPL", 265598, qty=40, avg_cost=180.0, market_price=190.0)])
    engine.start()

    def _say(text, probe_id="", **kw):
        kw = {"provider": "gemini-4-hydrogen", "allow_cloud_escalate": True, **kw}
        return asyncio.run(
            voice_local_intent.dispatch_local_fixed_intent(
                engine, utterance=text, context={"symbol": "AAPL"}, interactive_probe=True, probe_id=probe_id, ai_run_id=text, **kw
            )
        )

    return _say


@pytest.mark.parametrize("text", ["苹果涨到255就卖20股", "跌到136买50股，跌破133止损", "把苹果全部卖掉，限价250", "用两万块钱买苹果，按现价",
                                  "苹果加仓10股，比现价低一块钱挂", "撤掉苹果的卖单", "看看我的挂单", "给我手里的苹果挂个止损，135"])
def test_needs_lookup_or_math_goes_to_model(say, text):
    r = say(text)
    assert r["status"] == "escalate_cloud" and r["utterance"] == text, r
    # 没允许上云时不外发，也不会按错的理解弹单
    assert say(text, provider="local-fast")["status"] not in {"escalate_cloud", "order_preview"}


def test_plain_orders_stay_local(say):
    assert say("买入100股苹果，限价189")["status"] == "order_preview"
    assert say("以一百八十八块买入苹果六十股，止损一百八十，止盈二百")["status"] == "order_preview"
    assert say("帮我买五十股苹果")["status"] == "need_clarify"
    assert say("不要买苹果，涨到255再说")["status"] == "rejected"


@pytest.mark.parametrize("answer", ["比现价低一块", "买两万块钱的"])
def test_answer_that_needs_math_carries_the_first_sentence(say, answer):
    first = say("帮我买五十股苹果")
    r = say(answer, probe_id=first["probe_id"])
    assert r["status"] == "escalate_cloud" and r["utterance"] == f"帮我买五十股苹果，{answer}", r
