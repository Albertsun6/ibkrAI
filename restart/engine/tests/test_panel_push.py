from __future__ import annotations

import asyncio
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import uvicorn
from fastapi.testclient import TestClient

from ibkr_engine.constants import TAILSCALE_USER_LOGIN_HEADER
from ibkr_engine.models import AccountPnL, ObservedExecution, ObservedOrder, Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.push import (
    FALLBACK_POLL_SEC,
    SNAPSHOT_PATH,
    STREAM_PATH,
    STREAM_PROTOCOL,
    format_sse,
    parse_sse_block,
    snapshot_fingerprint,
    sse_event_iter,
)
from test_panel_auth import LOGIN, TS_HEADERS, _client as _ts_client
from test_panel_auth import _engine as _ts_engine

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"


async def take_iter(hub, n: int, *, after=None) -> list[dict]:
    events: list[dict] = []
    agen = sse_event_iter(hub, is_disconnected=lambda: False)
    try:
        if after:
            after()
        while len(events) < n:
            chunk = await asyncio.wait_for(agen.__anext__(), timeout=2)
            events.append(parse_sse_block(chunk.strip()))
        return events
    finally:
        await agen.aclose()


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@contextmanager
def live_server(app):
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", proxy_headers=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 4
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    if not server.started:
        raise RuntimeError("测试用面板没起来")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def read_live_sse(
    base: str,
    *,
    n: int = 2,
    headers=None,
    params=None,
) -> tuple[int, str, list[dict]]:
    with httpx.Client(base_url=base, timeout=5.0, trust_env=False) as client:
        with client.stream("GET", STREAM_PATH, headers=headers, params=params) as resp:
            if resp.status_code != 200:
                return resp.status_code, resp.headers.get("content-type", ""), []
            events: list[dict] = []
            buf = ""
            for chunk in resp.iter_text():
                buf += chunk
                while "\n\n" in buf:
                    raw, buf = buf.split("\n\n", 1)
                    if raw.strip():
                        events.append(parse_sse_block(raw))
                    if len(events) >= n:
                        return resp.status_code, resp.headers.get("content-type", ""), events
            return resp.status_code, resp.headers.get("content-type", ""), events


def test_sse_roundtrip_and_fingerprint_ignores_heartbeat():
    a = {
        "status": {"connected": True, "last_heartbeat_utc": "t1", "request_stats": {"msgs_last_second": 1}},
        "positions": [],
        "open_orders": [],
        "executions_today": [],
        "pnl": {"daily": 1},
        "history": {},
        "greeks": {},
        "flex": {},
        "reports": [],
        "drafts": [],
    }
    b = {
        **a,
        "status": {**a["status"], "last_heartbeat_utc": "t2", "request_stats": {"msgs_last_second": 9}},
    }
    assert snapshot_fingerprint(a) == snapshot_fingerprint(b)
    raw = format_sse("ping", {"ok": True})
    parsed = parse_sse_block(raw.strip())
    assert parsed["event"] == "ping"
    assert parsed["data"] == {"ok": True}


def test_stream_open_without_cookie(engine):
    engine.start()
    app = create_app(engine)
    client = TestClient(app)
    snap = client.get(SNAPSHOT_PATH)
    assert snap.status_code == 200
    posted = client.post(STREAM_PATH, json={"cmd": "submit", "placeOrder": True})
    assert posted.status_code == 405
    with live_server(app) as base:
        status, ctype, events = read_live_sse(base, n=1)
    assert status == 200
    assert "text/event-stream" in ctype
    assert events and events[0]["event"] == "hello"


def test_stream_hello_and_snapshot(engine, fake):
    fake.set_pnl(AccountPnL(10, 1, 2, 100_010, excess_liquidity=9, cushion=0.2))
    fake.set_positions([Position("AAPL", 1, qty=3, market_price=190, market_value=570)])
    engine.start()
    app = create_app(engine)
    client = TestClient(app)
    rest = client.get(SNAPSHOT_PATH)
    assert rest.status_code == 200
    assert rest.json()["pnl"]["net_liquidation"] == 100_010
    events = asyncio.run(take_iter(app.state.hub, 2))
    assert [e["event"] for e in events] == ["hello", "snapshot"]
    hello = events[0]["data"]
    assert hello["protocol"] == STREAM_PROTOCOL
    assert hello["one_way"] is True
    assert hello["fallback_poll_sec"] == FALLBACK_POLL_SEC
    assert hello["snapshot_path"] == SNAPSHOT_PATH
    assert hello["stock_event"] == "stock"
    snap = events[1]["data"]
    assert snap["pnl"]["net_liquidation"] == 100_010
    assert snap["positions"][0]["symbol"] == "AAPL"

    with live_server(app) as base:
        status, ctype, http_events = read_live_sse(base, n=2)
    assert status == 200
    assert "text/event-stream" in ctype
    assert [e["event"] for e in http_events] == ["hello", "snapshot"]
    assert http_events[1]["data"]["pnl"]["net_liquidation"] == 100_010


def test_stream_ignores_query_commands(engine):
    engine.start()
    app = create_app(engine)
    with live_server(app) as base:
        status, _ctype, events = read_live_sse(
            base,
            n=2,
            params={"cmd": "submit", "draft_id": "x"},
        )
    assert status == 200
    assert events[0]["event"] == "hello"
    assert events[1]["event"] == "snapshot"


def test_hub_skips_unchanged_and_notifies_all_subscribers(engine, fake):
    engine.start()
    app = create_app(engine)
    hub = app.state.hub
    q1 = hub.subscribe()
    q2 = hub.subscribe()
    q3 = hub.subscribe()
    assert hub.subscriber_count() == 3
    assert hub.publish_if_changed(force=True) is True
    first = [q1.get(timeout=1), q2.get(timeout=1), q3.get(timeout=1)]
    assert all(item["event"] == "snapshot" for item in first)
    assert hub.publish_if_changed() is False
    assert q1.empty() and q2.empty() and q3.empty()

    fake.set_pnl(AccountPnL(50, 0, 0, 200_000, excess_liquidity=20_000, cushion=0.11))
    fake.inject_open_order(ObservedOrder(11, "AAPL", "BUY", 2, 0, 2, 190.0, "Submitted"))
    fake.inject_execution(ObservedExecution("ex-1", 11, "AAPL", "BOT", 1, 189.5))
    assert hub.publish_if_changed() is True
    updates = [q1.get(timeout=1), q2.get(timeout=1), q3.get(timeout=1)]
    for item in updates:
        data = item["data"]
        assert data["pnl"]["net_liquidation"] == 200_000
        assert data["open_orders"][0]["ib_order_id"] == 11
        assert data["executions_today"][0]["exec_id"] == "ex-1"

    hub.unsubscribe(q2)
    assert hub.subscriber_count() == 2
    fake.set_positions([Position("MSFT", 2, qty=1, market_price=400, market_value=400)])
    assert hub.publish_if_changed() is True
    assert q1.get(timeout=1)["data"]["positions"][0]["symbol"] == "MSFT"
    assert q3.get(timeout=1)["data"]["positions"][0]["symbol"] == "MSFT"
    assert q2.empty()


def test_reconnect_and_live_update_get_full_snapshot(engine, fake):
    engine.start()
    app = create_app(engine)
    hub = app.state.hub

    async def one_connect():
        return await take_iter(hub, 2)

    first = asyncio.run(one_connect())
    assert first[1]["event"] == "snapshot"

    async def live_then_change():
        events = []
        agen = sse_event_iter(hub, is_disconnected=lambda: False)
        try:
            events.append(parse_sse_block((await agen.__anext__()).strip()))
            events.append(parse_sse_block((await agen.__anext__()).strip()))
            fake.set_pnl(AccountPnL(3, 0, 0, 123_456, cushion=0.3))
            assert hub.publish_if_changed() is True
            events.append(parse_sse_block((await asyncio.wait_for(agen.__anext__(), timeout=2)).strip()))
            return events
        finally:
            await agen.aclose()

    live = asyncio.run(live_then_change())
    assert live[-1]["event"] == "snapshot"
    assert live[-1]["data"]["pnl"]["net_liquidation"] == 123_456

    fake.set_positions([Position("NVDA", 9, qty=4, market_price=100, market_value=400)])
    again = asyncio.run(take_iter(hub, 2))
    assert again[0]["event"] == "hello"
    assert again[1]["event"] == "snapshot"
    symbols = {p["symbol"] for p in again[1]["data"]["positions"]}
    assert "NVDA" in symbols


def test_two_pages_see_the_same_push(engine, fake):
    engine.start()
    app = create_app(engine)
    hub = app.state.hub

    async def both():
        a = sse_event_iter(hub, is_disconnected=lambda: False)
        b = sse_event_iter(hub, is_disconnected=lambda: False)
        try:
            for _ in range(2):
                await a.__anext__()
                await b.__anext__()
            fake.set_pnl(AccountPnL(8, 0, 0, 333_000, cushion=0.15))
            assert hub.publish_if_changed() is True
            u1 = parse_sse_block((await asyncio.wait_for(a.__anext__(), timeout=2)).strip())
            u2 = parse_sse_block((await asyncio.wait_for(b.__anext__(), timeout=2)).strip())
            return u1, u2
        finally:
            await a.aclose()
            await b.aclose()

    u1, u2 = asyncio.run(both())
    assert u1["data"]["pnl"]["net_liquidation"] == 333_000
    assert u2["data"]["pnl"]["net_liquidation"] == 333_000


def test_tailscale_stream_uses_same_identity_header(tmp_path, fake, clock, monkeypatch):
    eng = _ts_engine(tmp_path, fake, clock, monkeypatch)
    eng.start()
    client = _ts_client(eng)
    denied = client.get(STREAM_PATH)
    assert denied.status_code == 403
    app = create_app(eng)
    with live_server(app) as base:
        status, _ctype, events = read_live_sse(base, headers=TS_HEADERS, n=2)
    assert status == 200
    assert events[0]["event"] == "hello"
    assert events[1]["event"] == "snapshot"
    foreign = TestClient(create_app(eng), client=("8.8.8.8", 9))
    blocked = foreign.get(STREAM_PATH, headers={TAILSCALE_USER_LOGIN_HEADER: LOGIN})
    assert blocked.status_code == 403


def test_dashboard_wires_subscription_not_reload():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert "location.reload" not in html
    assert "setInterval" not in html
    assert "panel-live.js" in html
    assert "panel-render.js" in html
    assert 'id="stream-status"' in html
    assert "PanelLive.connect" in html
    assert "onStock" in html
    assert "StockDetail.applyPush" in html
    assert "PanelPages.refreshTables" in html
    assert 'data-refresh-ms="0"' in html
    for page in ("overview", "positions", "orders", "risk", "returns", "reports"):
        assert f'id="page-{page}"' in html
    assert 'action="/actions/submit"' not in html


def test_live_js_is_data_layer_only():
    live = (WEB / "static" / "panel-live.js").read_text(encoding="utf-8")
    render = (WEB / "static" / "panel-render.js").read_text(encoding="utf-8")
    assert "EventSource" in live
    assert "/api/stream" in live
    assert "/api/snapshot" in live
    assert 'addEventListener("stock"' in live
    assert "onStock" in live
    assert "createStore" in live
    assert "location.reload" not in live
    assert "placeOrder" not in live
    assert "/actions/" not in live
    assert "getElementById" not in live
    assert "renderPositions" in render
    assert "renderOptions" in render
    assert "renderRisk" in render
    assert "renderFlex" in render
    assert "renderHistory" in render
    assert "renderReports" in render
    assert "setStreamStatus" in render
    assert "placeOrder" not in render
    assert 'action="/actions/submit"' not in render
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".stream-status" in css


def test_stock_push_shares_holdings_stream(engine, fake):
    """分时末笔和持仓走同一条 SSE。历史 K 线缓存没变时，不再附带整段 bars。"""
    from datetime import datetime, timezone

    from ibkr_engine.clock import FrozenClock

    # 固定在美东周五盘中（2026-10-02 12:00 ET），避免撞上周六 24/7 时段对 use_rth=1 的拦截
    engine.clock = FrozenClock(datetime(2026, 10, 2, 16, 0, tzinfo=timezone.utc))
    fake.set_detail(
        "AAPL",
        chart_view="intraday",
        chart_use_rth=1,
        chart_fresh=True,
        chart_fetched_at="2026-10-02T16:00:00+00:00",
        chart_loading=False,
        chart_bars=[
            {
                "date": "2026-10-02",
                "time": "12:00",
                "open": 100,
                "high": 102,
                "low": 99,
                "close": 100,
                "volume": 1000,
            }
        ],
        quote={
            "last": 105,
            "bid": 104.9,
            "ask": 105.1,
            "close": 100,
            "open": 100,
            "high": 106,
            "low": 99,
            "volume": 5000,
        },
        quote_at="2026-10-02T16:00:00+00:00",
        md_type=1,
        bars=[{"date": "2026-10-01", "open": 99, "high": 101, "low": 98, "close": 100, "volume": 10}],
        bars_fresh=True,
        bars_fetched_at="2026-10-02T15:00:00+00:00",
    )
    engine.start()
    from ibkr_engine.order_preview import panel_csrf_token
    app = create_app(engine)
    client = TestClient(app, headers={"X-CSRF-Token": panel_csrf_token(engine)})
    assert client.delete("/api/stock/watch").status_code == 200
    opened = client.get("/api/stock/AAPL?chart=intraday")
    assert opened.status_code == 200
    assert opened.json()["chart"]["view"] == "intraday"
    hub = app.state.hub
    q = hub.subscribe()
    assert hub.publish_detail_if_changed() is True
    item = q.get(timeout=1)
    assert item["event"] == "stock"
    data = item["data"]
    assert data["symbol"] == "AAPL"
    assert data["chart_view"] == "intraday"
    assert data["quote"]["last"] == 105
    assert data["live_bar"]["close"] == 105
    assert data["live_bar"]["high"] == 105
    assert data["live_bar"]["low"] == 99
    assert data["live_bar"]["time"] == "12:00"
    assert data["chart"]["bars"][-1]["close"] == 105
    assert "AAPL" in fake.detail_wanted
    assert hub.publish_detail_if_changed() is False
    assert q.empty()

    fake._detail["AAPL"]["quote"]["last"] = 110
    assert hub.publish_detail_if_changed() is True
    nxt = q.get(timeout=1)
    assert nxt["event"] == "stock"
    assert nxt["data"]["live_bar"]["close"] == 110
    assert nxt["data"]["quote"]["last"] == 110
    assert "chart" not in nxt["data"]

    stayed = client.delete("/api/stock/watch", params={"symbol": "AAPL"})
    assert stayed.status_code == 200
    assert stayed.json()["watching"] == ""
    assert hub.publish_detail_if_changed() is False

    client.get("/api/stock/AAPL?chart=intraday")
    late = client.delete("/api/stock/watch", params={"symbol": "MSFT"})
    assert late.status_code == 200
    assert hub.publish_detail_if_changed() is True

    # 同标的打开新视图 w2 后，旧视图 w1 迟到的 DELETE 不得误清 w2 的推送与订阅
    client.get("/api/stock/AAPL?chart=intraday&watch_id=w1")
    client.get("/api/stock/AAPL?chart=day&watch_id=w2")
    stale = client.delete("/api/stock/watch", params={"symbol": "AAPL", "watch_id": "w1"})
    assert stale.status_code == 200
    assert "AAPL" in fake._detail_lines
    assert hub.publish_detail_if_changed() is True
    fresh_del = client.delete("/api/stock/watch", params={"symbol": "AAPL", "watch_id": "w2"})
    assert fresh_del.status_code == 200
    assert "AAPL" not in fake._detail_lines
    assert hub.publish_detail_if_changed() is False

    # 跨标的切换 AAPL(w3) -> MSFT(w4) 后，AAPL(w3) 晚到的 DELETE 应释放 AAPL 行情线且保留 MSFT 推送
    client.get("/api/stock/AAPL?chart=intraday&watch_id=w3")
    client.get("/api/stock/MSFT?chart=intraday&watch_id=w4")
    cross_del = client.delete("/api/stock/watch", params={"symbol": "AAPL", "watch_id": "w3"})
    assert cross_del.status_code == 200
    assert "AAPL" not in fake._detail_lines
    assert "MSFT" in fake._detail_lines
    assert hub.is_detail_watching("MSFT") is True


