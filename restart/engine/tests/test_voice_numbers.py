"""语音里的数：省了单位的、带千分位的、数字带单位的都要对；听到两个数就反问，不挑一个用。"""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from ibkr_engine.order_preview import try_dispatch_open_preview_voice_intent
from ibkr_engine.voice_order.normalize import normalize_spoken_text
from ibkr_engine.voice_order.parser import parse_voice_order
from ibkr_engine.voice_order.safety import validate_utterance_safety

STATIC = Path(__file__).parents[1] / "src/ibkr_engine/web/static"
NOW = datetime(2026, 1, 6, 16, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("said,heard", [
    ("两千五", "2500"), ("一百八", "180"), ("一万五", "15000"), ("一万两千五", "12500"),
    ("两千零五", "2005"), ("一百零八", "108"), ("二百八十五", "285"), ("两千零五十", "2050"), ("十五", "15"), ("一万二千", "12000"),
    ("1万股", "10000股"), ("5千股", "5000股"), ("1.5万股", "15000股"), ("2千五", "2500"), ("1万5股", "15000股"), ("1千50股", "1050股"), ("1万零5百股", "10500股"),
    ("1,500股", "1500股"), ("限价1,250", "限价1250"), ("限价1,500,100股", "限价1500,100股"), ("限价150,200股", "限价150,200股"),
    ("180块5", "180.5块"), ("180块100股", "180块100股"), ("3块5月16号", "3块5月16号"), ("百度100股", "百度100股"),
])  # fmt: skip
def test_numbers_as_people_say_them(said, heard):
    assert normalize_spoken_text(said) == heard


def order(text):
    if why := validate_utterance_safety(text):
        return why
    got = parse_voice_order(text, now=NOW)
    return (got["payload"]["qty"], got["payload"]["limit_price"]) if got["ok"] else got["message"]


def test_whole_orders():
    assert order("买入苹果两千五百股限价一百八") == (2500, 180)
    assert order("买入苹果1,500股限价1,250") == (1500, 1250)
    assert order("买入苹果1万股限价180") == (10000, 180)
    assert order("买入苹果100股,180块一股") == (100, 180)  # 「一股」是单价，不是第二个数量


@pytest.mark.parametrize("text", ["买入苹果100股不对200股限价180", "买入苹果100股限价180不对170", "买入苹果100股200股限价180", "买入苹果100股限价180改成170"])
def test_second_thoughts_are_asked_back(text):
    assert "请整句重说" in order(text)


def test_revising_the_open_preview(monkeypatch):
    sent = []

    class Store:
        def get_latest_active_ai_preview(self, *a, **k):
            return {"preview_id": "pv", "canonical_payload": {"symbol": "ABCD", "qty": 100, "limit_price": 50.0}}

    class Engine:
        _order_previews = Store()

    monkeypatch.setattr("ibkr_engine.ai_actions.build_ai_order_preview", lambda e, payload, **k: sent.append(payload) or ({"ok": True, "preview_id": "pv2"}, None))
    say = lambda text: try_dispatch_open_preview_voice_intent(Engine(), text, {"order_modal_open": True, "active_preview_id": "pv"})  # noqa: E731
    for text in ("数量改成1,500股", "数量改成一千五", "限价改成一百八"):
        say(text)
    assert [(p["qty"], p["limit_price"]) for p in sent] == [(1500, 50.0), (1500, 50.0), (100, 180.0)]
    assert "请整句重说" in say("数量改成100，数量改成200")["message"] and len(sent) == 3


def test_ticket_microphone_really_stays_local():
    """页面和说明都写票据里的麦克风只用本机识别；接口不带来源就会先发云端。"""
    js = (STATIC / "voice-ptt.js").read_text(encoding="utf-8")
    body = js[js.index("function _uploadTicketAudio") : js.index("/api/voice-order/local-transcribe", js.index("function _uploadTicketAudio"))]
    assert 'fd.append("provider", "local-fast")' in body


def test_preview_event_name_matches_what_the_server_sends():
    actions = (STATIC.parents[1] / "ai_actions.py").read_text(encoding="utf-8")
    assert '"open_order_preview"' in actions and '"open_order_modal"' not in actions
    chat = (STATIC / "ai-chat.js").read_text(encoding="utf-8")
    assert "open_order_modal" not in chat and chat.count("open_order_preview") >= 2
    assert "open_order_modal" not in (STATIC.parents[1] / "voice_local_intent.py").read_text(encoding="utf-8")
