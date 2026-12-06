"""没有实时现价时，括号单用历史价做参考，并在草稿和确认文字里写明。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from ibkr_engine.chat.checks import bracket_side_error, resolve_reference_price
from ibkr_engine.chat.service import handle_sentence
from ibkr_engine.company_names import CompanyName
from ibkr_engine.models import Quote

NOW = datetime(2026, 10, 4, 15, 0, tzinfo=timezone.utc)
MAX_AGE = 120.0
FRIDAY = [{"date": "2026-10-02", "close": 333.69}, {"date": "2026-10-01", "close": 330.0}]
NAMES = {"AAPL": CompanyName(zh="苹果", en="Apple")}
CONTRACT = {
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
SENTENCE = "买入 AAPL 1 股 限价 333.69 止盈 350 触发价 317 限价 316"


def test_live_price_is_used_when_fresh():
    quote = Quote("AAPL", 265598, last=333.69, close=300.0, ts=NOW)
    ref = resolve_reference_price(quote, FRIDAY, now=NOW, max_age_sec=MAX_AGE)
    assert ref is not None
    assert ref.kind == "live"
    assert ref.price == 333.69
    assert ref.line == "参考价：实时现价 333.69"


def test_snapshot_close_names_the_matching_session():
    quote = Quote("AAPL", 265598, last=0.0, close=333.69, ts=None)
    ref = resolve_reference_price(quote, FRIDAY, now=NOW, max_age_sec=MAX_AGE)
    assert ref is not None
    assert ref.kind == "close"
    assert ref.line == "参考价：周五收盘 333.69（非实时）"


def test_prev_close_beats_a_stale_last():
    quote = SimpleNamespace(last=100.0, close=0.0, prev_close=333.69, ts=None, delayed=False, market_data_type=1)
    ref = resolve_reference_price(quote, None, now=NOW, max_age_sec=MAX_AGE)
    assert ref is not None
    assert ref.kind == "prev_close"
    assert ref.line == "参考价：前收盘 333.69（非实时）"


def test_stale_last_is_historical_not_live():
    quote = Quote("AAPL", 265598, last=333.69, ts=NOW - timedelta(hours=5))
    ref = resolve_reference_price(quote, FRIDAY, now=NOW, max_age_sec=MAX_AGE)
    assert ref is not None
    assert ref.kind == "last"
    assert ref.line == "参考价：最后一笔 333.69（非实时）"


def test_cached_daily_bar_when_snapshot_has_no_price():
    quote = Quote("AAPL", 265598, last=0.0, close=0.0, ts=None)
    ref = resolve_reference_price(quote, FRIDAY, now=NOW, max_age_sec=MAX_AGE)
    assert ref is not None
    assert ref.kind == "daily"
    assert ref.line == "参考价：周五收盘 333.69（非实时）"


def test_nothing_falls_back_to_the_buy_limit():
    err = bracket_side_error(333.69, 350, 317, 316, None)
    assert err == ""
    wrong = bracket_side_error(333.69, 333.69, 317, 316, None)
    assert "买入限价 333.69（无行情）" in wrong
    assert "整组没有生成" in wrong
    assert "没有现价，不能检查" not in wrong


def test_historical_reference_still_rejects_the_wrong_side():
    quote = Quote("AAPL", 265598, last=0.0, close=333.69, ts=None)
    ref = resolve_reference_price(quote, FRIDAY, now=NOW, max_age_sec=MAX_AGE)
    err = bracket_side_error(300, 320, 290, 289, ref.price, reference=ref)
    assert "周五收盘 333.69" in err
    assert "整组没有生成" in err


def _draft(text: str, **kwargs):
    return handle_sentence(
        text,
        None,
        names=NAMES,
        price_of=kwargs.get("price_of", lambda _symbol: None),
        contracts_of=lambda _symbol: CONTRACT,
        reference_of=kwargs.get("reference_of"),
    )


def test_draft_text_names_live_historical_and_limit():
    live = Quote("AAPL", 265598, last=333.69, ts=NOW)

    def live_ref(_symbol):
        return resolve_reference_price(live, None, now=NOW, max_age_sec=MAX_AGE)

    got = _draft(SENTENCE, reference_of=live_ref)
    assert got["kind"] == "draft"
    assert "参考价：实时现价 333.69" in got["message"]
    assert got["order"]["reference_kind"] == "live"

    hist = Quote("AAPL", 265598, last=0.0, close=333.69, ts=None)

    def hist_ref(_symbol):
        return resolve_reference_price(hist, FRIDAY, now=NOW, max_age_sec=MAX_AGE)

    got = _draft(SENTENCE, reference_of=hist_ref)
    assert "参考价：周五收盘 333.69（非实时）" in got["message"]
    assert got["order"]["reference_kind"] == "close"

    got = _draft(SENTENCE, price_of=lambda _symbol: None)
    assert got["kind"] == "draft"
    assert "参考价：买入限价 333.69（无行情）" in got["message"]
    assert got["order"]["reference_kind"] == "limit"


def test_engine_preview_shows_the_reference(engine):
    engine.broker.set_quotes([Quote("AAPL", 265598, last=0.0, close=333.69, ts=None)])
    engine.broker.set_detail("AAPL", bars=[{"date": "2026-10-02", "close": 333.69}])
    message = engine.accept_chat_sentence(SENTENCE, actor="fengge")
    assert "参考价：周五收盘 333.69（非实时）" in message
    draft = engine.store.list_drafts()[-1]
    preview = (draft.extra or {}).get("preview_zh") or ""
    assert "参考价：周五收盘 333.69（非实时）" in preview
    assert (draft.extra or {}).get("reference_kind") == "close"
