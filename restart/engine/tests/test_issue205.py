"""#205：深度摆盘关掉，不再主动 reqMktDepth。

峰哥 2026-10-09 决定不用深度摆盘。这不是样式修复。
book 从来只订当前一只。取消必须带着和订阅相同的 isSmartDepth，
并且要等 IB 用 310 确认名额放开，才能再订下一只。同一时间最多一只。
"""

from __future__ import annotations

from pathlib import Path

from test_ibapi_session import RecordingSession, _broker

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
SESSION = "\n".join(
    p.read_text(encoding="utf-8")
    for p in sorted((ROOT / "src" / "ibkr_engine" / "ib").glob("ibapi_*.py"))
)
DESK = (WEB / "static" / "desk.js").read_text(encoding="utf-8")
LONG = (WEB / "static" / "desk-longbridge.js").read_text(encoding="utf-8")


def _sync_source() -> str:
    return SESSION.split("def _sync_book", 1)[1].split("def _request_depth", 1)[0]


def test_desk_sync_does_not_request_depth_and_ui_is_gone():
    sync = _sync_source()
    assert '_send("reqMktDepth"' not in sync
    assert "_request_depth(" not in sync
    assert 'loadJSON("desk.bookOpen", false)' in DESK
    wanted = DESK.split("function bookWanted()", 1)[1].split("function bookHasRows", 1)[0]
    assert "stockSymbol()" in wanted
    paint = DESK.split("function paintBook()", 1)[1].split("function mountTicket", 1)[0]
    assert "深度摆盘" not in paint
    assert "深度摆盘" not in LONG
    assert "逐笔成交" in LONG
    presence = DESK.split("function syncPresence", 1)[1].split("function pullQuotes", 1)[0]
    assert "bookWanted()" in presence


def test_existing_depth_is_cancelled_once_with_matching_smart_flag(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._book_symbol = "AAPL"
    broker._book_depth_req = 1088
    broker._book_bids = [{"price": 1.0, "size": 1.0}]
    broker._sync_book(1_000.0)
    broker._sync_book(1_001.0)
    assert sess.count("reqMktDepth") == 0
    assert sess.args_for("cancelMktDepth") == [(1088, True)]
    assert broker._book_depth_req == 1088
    assert broker._book_depth_cancel_pending == 1088
    assert broker._book_bids == []


def test_symbol_switch_does_not_request_depth_before_cancel_is_confirmed(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._book_symbol = "AAPL"
    broker._book_depth_req = 1088
    broker.set_desk_market_data(["MSFT"], active=True, indices=False, book="MSFT")
    assert sess.count("reqMktDepth") == 0
    assert sess.args_for("cancelMktDepth") == [(1088, True)]
    assert broker._book_depth_cancel_pending == 1088
    broker.set_desk_market_data(["NVDA"], active=True, indices=False, book="NVDA")
    assert sess.count("reqMktDepth") == 0
    assert sess.count("cancelMktDepth") == 1


def test_depth_request_waits_for_310_and_keeps_a_single_slot(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    broker._book_depth_req = 1088
    broker._book_depth_cancel_pending = 1088
    assert broker._request_depth(object(), 1_000.0) is False
    assert sess.count("reqMktDepth") == 0
    broker.on_ib_error(1088, 310, "Can't find the subscribed market depth with tickerId:1088")
    assert broker._book_depth_req is None
    assert broker._book_depth_cancel_pending is None
    assert broker._request_depth(object(), 1_001.0) is True
    assert sess.count("reqMktDepth") == 1
    sent = sess.args_for("reqMktDepth")[0]
    assert sent[2] == 5
    assert sent[3] is True
    assert broker._request_depth(object(), 1_002.0) is False
    assert sess.count("reqMktDepth") == 1


def test_rejected_depth_does_not_keep_a_slot_or_cancel(cfg):
    sess = RecordingSession()
    broker = _broker(cfg, sess)
    assert broker._request_depth(object(), 1_000.0) is True
    req_id = broker._book_depth_req
    broker.on_ib_error(req_id, 309, "Max number (3) of market depth requests has been reached.")
    assert broker._book_depth_req is None
    assert broker._book_depth_cancel_pending is None
    assert sess.count("cancelMktDepth") == 0
    assert sess.count("reqMktDepth") == 1
