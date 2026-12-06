from __future__ import annotations

import json
import logging

import httpx

from ibkr_engine.constants import EVENT_DRAFT_PENDING
from ibkr_engine.grokbot import (
    GROKBOT_URL_HINT,
    GrokBotNotifier,
    draft_event_payload,
    emit_grok,
    panel_grokbot_status,
)
from ibkr_engine.models import Draft
from ibkr_engine.constants import DraftState


def _draft() -> Draft:
    return Draft(
        id="draft-1",
        idempotency_key="k",
        strategy_id="owner_rules",
        rule_id="R1",
        symbol="NVDA",
        con_id=1,
        side="BUY",
        qty=2,
        order_type="LMT",
        limit_price=100.0,
        reason="测试理由",
        state=DraftState.PENDING_CONFIRM,
        target_qty=2,
        current_qty=0,
        notional_usd=200.0,
        example=False,
        extra={
            "sec_type": "OPT",
            "expiry": "2026-11-20",
            "strike": 250,
            "right": "CALL",
            "multiplier": 100,
            "tif": "DAY",
            "outside_rth": False,
            "expires_at": "2026-10-05T16:00:00+00:00",
            "account": "SHOULD-NOT-LEAK",
        },
    )


def test_payload_fields_and_no_account():
    payload = draft_event_payload(EVENT_DRAFT_PENDING, _draft(), "https://panel.example/#drafts")
    for key in (
        "event",
        "draft_id",
        "rule_id",
        "symbol",
        "sec_type",
        "option",
        "side",
        "qty",
        "order_type",
        "limit_price",
        "tif",
        "outside_rth",
        "notional",
        "reason_zh",
        "expires_at",
        "panel_url",
    ):
        assert key in payload
    assert payload["option"]["expiry"] == "2026-11-20"
    assert payload["option"]["strike"] == 250
    blob = json.dumps(payload)
    assert "SHOULD-NOT-LEAK" not in blob
    assert "account" not in payload


def test_unconfigured_only_logs(caplog):
    bot = GrokBotNotifier("", "")
    with caplog.at_level(logging.INFO):
        assert bot.send({"event": "draft.pending_confirm", "draft_id": "d", "symbol": "A"}) is False
    assert "未配置" in caplog.text
    assert "只记日志" in caplog.text


def test_https_header_and_retry(store):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(503, json={"ok": False})
        return httpx.Response(200, json={"ok": True})

    sleeps = []
    client = httpx.Client(transport=httpx.MockTransport(handler))
    bot = GrokBotNotifier(
        "https://bot.example/hook",
        "secret-key",
        header_name="Authorization",
        header_template="Bearer {key}",
        client=client,
        sleep=lambda sec: sleeps.append(sec),
        attempts=3,
    )
    payload = draft_event_payload(EVENT_DRAFT_PENDING, _draft(), "https://panel.example/#drafts")
    assert bot.send(payload) is True
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]
    assert calls[-1].headers["authorization"] == "Bearer secret-key"
    body = json.loads(calls[-1].content.decode())
    assert body["symbol"] == "NVDA"
    assert "secret-key" not in json.dumps(body)
    emit_grok(store, bot, "grokbot:draft.pending_confirm:draft-1", EVENT_DRAFT_PENDING, payload)
    emit_grok(store, bot, "grokbot:draft.pending_confirm:draft-1", EVENT_DRAFT_PENDING, payload)
    assert len(calls) == 4


_SECRET = "zzGroKKeyAlpha99zzGroKKeyOmega"
_URL = "https://grokbot.example/hooks/ibkr-drafts"


def test_panel_status_empty_and_whitespace():
    empty = panel_grokbot_status("", "")
    assert empty["configured"] is False
    assert empty["configured_zh"] == "未配置"
    assert empty["url"] == ""
    assert empty["url_zh"] == "未配置"
    assert empty["hint"] == GROKBOT_URL_HINT
    assert "ibkr-engine.grokbot-webhook-url" in empty["hint"]
    assert empty["key_configured"] is False
    assert empty["key_configured_zh"] == "未配置"
    blank = panel_grokbot_status("  \n", "  ")
    assert blank == empty


def test_panel_status_configured_hides_key_and_partial_key():
    view = panel_grokbot_status(_URL, _SECRET)
    assert view["configured"] is True
    assert view["configured_zh"] == "已配置"
    assert view["url"] == _URL
    assert view["url_zh"] == _URL
    assert view["hint"] == ""
    assert view["key_configured"] is True
    assert view["key_configured_zh"] == "已配置"
    assert set(view) == {
        "configured",
        "configured_zh",
        "url",
        "url_zh",
        "hint",
        "key_configured",
        "key_configured_zh",
    }
    blob = json.dumps(view, ensure_ascii=False)
    assert _SECRET not in blob
    assert "zzGroKKeyAlpha" not in blob
    assert "zzGroKKeyOmega" not in blob
    assert "key" not in view


def test_panel_status_url_and_key_are_independent():
    url_only = panel_grokbot_status(_URL, "")
    assert url_only["configured_zh"] == "已配置"
    assert url_only["url_zh"] == _URL
    assert url_only["hint"] == ""
    assert url_only["key_configured_zh"] == "未配置"
    key_only = panel_grokbot_status("", _SECRET)
    assert key_only["configured_zh"] == "未配置"
    assert key_only["url"] == ""
    assert key_only["url_zh"] == "未配置"
    assert key_only["hint"] == GROKBOT_URL_HINT
    assert key_only["key_configured_zh"] == "已配置"
    blob = json.dumps(key_only, ensure_ascii=False)
    assert _SECRET not in blob
    assert "zzGroKKeyAlpha" not in blob
    assert "zzGroKKeyOmega" not in blob
