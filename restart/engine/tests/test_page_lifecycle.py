"""C-13：切页释放行情线、定时器、图表和大数组；缓存有上限；退出登录清空。"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from fastapi.testclient import TestClient
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.ib.detail_feed import DetailFeed
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
STATIC = WEB / "static"
JS = STATIC / "page-lifecycle.js"


def _measured() -> dict:
    text = JS.read_text(encoding="utf-8")
    match = re.search(r"/\* measured-caps:begin \*/\s*var MEASURED = (\{.*?\});", text, re.S)
    assert match, "实测上限没有写进 page-lifecycle.js"
    return json.loads(match.group(1))


def test_page_lifecycle_script_runs_and_caps_are_measured():
    node = shutil.which("node")
    assert node
    subprocess.run([node, "--check", str(JS)], check=True)
    for name in ("stock-detail.js", "news.js", "panel-live.js", "watchlist.js", "dashboard.js"):
        subprocess.run([node, "--check", str(STATIC / name)], check=True)
    measured = _measured()
    fixture = json.loads((ROOT / "tests" / "fixtures" / "lifecycle-measure.json").read_text(encoding="utf-8"))
    assert measured == fixture
    assert measured["bars"] >= 4
    assert measured["news"] >= 20
    assert measured["heap_bytes"] > measured["heap_baseline"] > 0
    assert measured["switches"] >= 24
    assert measured["growth"] < 0.25
    assert measured["detail_open"] >= 1
    assert measured["detail_after_leave"] == 0
    assert measured["watchlist_open"] >= 1
    assert measured["watchlist_after_leave"] == 0
    assert measured["logout_page"] == 0
    script = r"""
const fs = require("fs");
const vm = require("vm");
const listeners = {};
let intervals = [];
let timeouts = [];
let nextId = 1;
const window = {
  document: {
    hidden: false,
    documentElement: { classList: { add() {}, remove() {} } },
    addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
    getElementById() { return null; },
  },
  setTimeout(fn, ms) { const id = nextId++; timeouts.push({ id, fn, ms }); return id; },
  clearTimeout(id) { timeouts = timeouts.filter((item) => item.id !== id); },
  setInterval(fn, ms) { const id = nextId++; intervals.push({ id, fn, ms }); return id; },
  clearInterval(id) { intervals = intervals.filter((item) => item.id !== id); },
  addEventListener(name, fn) { (listeners[name] = listeners[name] || []).push(fn); },
};
window.window = window;
vm.createContext(window);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), window);
const life = window.PageLifecycle;
if (!life) throw new Error("missing");
const lru = life.createLru(2);
const first = [1, 2, 3];
const oldest = [4];
lru.set("a", first);
lru.set("b", oldest);
lru.get("a");
lru.set("c", [5]);
if (lru.size() !== 2) throw new Error("size " + lru.size());
if (lru.has("b")) throw new Error("oldest should leave");
if (oldest.length !== 0) throw new Error("evicted array kept");
if (!first.length) throw new Error("kept array wiped");
if (!lru.has("a") || !lru.has("c")) throw new Error("recent kept");
const held = [9, 9, 9];
let disposed = 0;
let destroyed = 0;
const sc = life.scope("stock");
sc.track(function () { disposed += 1; });
sc.hold("bars", held);
sc.chart({ destroy() { destroyed += 1; } });
sc.interval(function () {}, 1000);
if (!intervals.length) throw new Error("interval");
window.document.hidden = true;
listeners.visibilitychange.forEach((fn) => fn());
if (intervals.length) throw new Error("hidden interval still armed");
window.document.hidden = false;
listeners.visibilitychange.forEach((fn) => fn());
if (!intervals.length) throw new Error("visible interval not resumed");
life.release("stock");
if (disposed !== 1 || destroyed !== 1) throw new Error("release " + disposed + "/" + destroyed);
if (held.length !== 0) throw new Error("hold kept");
if (life.stats().scopes.stock) throw new Error("scope left");
life.cache("news", 2).set("n1", { id: "n1" });
life.cache("news", 2).set("n2", { id: "n2" });
life.cache("news", 2).set("n3", { id: "n3" });
if (life.cache("news").size() !== 2) throw new Error("news cap");
life.releaseAll();
if (life.cache("news").size() !== 0) throw new Error("logout cache");
console.log("ok");
"""
    proc = subprocess.run([node, "-e", script, str(JS)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout


def test_dashboard_uses_shared_lifecycle():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert "/static/page-lifecycle.js" in html
    assert html.index("/static/page-lifecycle.js") < html.index("/static/panel-live.js")
    assert 'id="logout-btn"' in (WEB / "templates" / "fill_notices.html").read_text(encoding="utf-8")
    assert "setInterval" not in html
    assert "location.reload" not in html
    detail = (STATIC / "stock-detail.js").read_text(encoding="utf-8")
    news = (STATIC / "news.js").read_text(encoding="utf-8")
    live = (STATIC / "panel-live.js").read_text(encoding="utf-8")
    assert "PageLifecycle" in detail and "destroyChart" in detail and "stashBars" in detail
    assert 'cache("news")' in news or "cache('news')" in news or 'cache("news")' in news
    assert "cache(\"news\")" in news
    assert "innerHTML" not in news
    assert "PageLifecycle" in live
    assert "visibilitychange" in detail
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert "lifecycle-hidden" in css
    assert "animation-play-state: paused" in css


def test_detail_feed_release_cancels_stream_and_does_not_resubscribe(tmp_path):
    feed = DetailFeed(tmp_path)
    sent: list[str] = []

    def send(method, *args, now=None):
        sent.append(method)
        return True

    seq = {"n": 10}

    def next_req():
        seq["n"] += 1
        return seq["n"]

    def contract(sym, con):
        return {"symbol": sym, "conId": con}

    feed.want("AAPL", con_id=265598, now=0.0, chart="day")
    feed.pump(send, next_req, contract, now=0.0)
    assert feed.open_stream_ids()
    cancelled = feed.release("AAPL")
    assert cancelled
    assert feed.open_stream_ids() == []
    sent.clear()
    feed.pump(send, next_req, contract, now=5.0)
    assert "reqMktData" not in sent
    assert feed.open_stream_ids() == []
    feed.want("MSFT", con_id=272093, now=6.0, chart="day")
    feed.pump(send, next_req, contract, now=6.0)
    assert len(feed.open_stream_ids()) == 1
    feed.release("")
    assert feed.open_stream_ids() == []


def test_ibapi_detail_release_sends_cancel(cfg):
    sess_calls: list[tuple[str, tuple]] = []

    class Sess:
        def __getattr__(self, name: str):
            def _record(*args, **kwargs):
                sess_calls.append((name, args))

            return _record

    broker = IbapiBroker(cfg, session=Sess())
    broker._connected = True
    broker._accounts = ["DU00000000"]
    broker._last_heartbeat = time.monotonic()
    broker.detail_want("AAPL", 265598, chart="day", use_rth=1)
    broker.request_refresh()
    assert broker.page_market_lines()["detail"] == 1
    assert any(name == "reqMktData" for name, _ in sess_calls)
    broker.detail_release("AAPL")
    assert broker.page_market_lines()["detail"] == 0
    assert any(name == "cancelMktData" for name, _ in sess_calls)
    broker.request_refresh()
    assert broker.page_market_lines()["detail"] == 0


def test_leave_stock_and_watchlist_drop_lines(engine):
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    before = client.get("/api/market-lines")
    assert before.status_code == 200
    assert before.json()["detail"] == 0
    opened = client.get("/api/stock/AAPL")
    assert opened.status_code == 200
    assert opened.json()["ok"] is True
    live = client.get("/api/market-lines").json()
    assert live["detail"] == 1
    left = client.delete("/api/stock/watch", params={"symbol": "AAPL"})
    assert left.status_code == 200
    assert left.json()["watching"] == ""
    assert left.json()["lines"]["detail"] == 0
    assert client.get("/api/market-lines").json()["detail"] == 0

    engine.watchlist.add_contract({"symbol": "MSFT", "con_id": 272093, "sec_type": "STK"})
    on = client.post("/api/watchlist/presence", json={"active": True})
    assert on.json()["active"] is True
    assert client.get("/api/market-lines").json()["watchlist"] == 1
    off = client.post("/api/watchlist/presence", json={"active": False})
    assert off.json()["active"] is False
    assert client.get("/api/market-lines").json()["watchlist"] == 0
    assert client.get("/api/market-lines").json()["page"] == 0


def test_logout_clears_page_lines_without_login(engine):
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    client.get("/api/stock/AAPL")
    engine.watchlist.add_contract({"symbol": "MSFT", "con_id": 272093, "sec_type": "STK"})
    client.post("/api/watchlist/presence", json={"active": True})
    assert client.get("/api/market-lines").json()["page"] >= 1
    out = client.post("/logout")
    assert out.status_code == 200
    assert out.json()["ok"] is True
    assert out.json()["lines"]["page"] == 0
    assert out.json()["lines"]["detail"] == 0
    assert out.json()["lines"]["watchlist"] == 0
    again = client.get("/api/market-lines")
    assert again.status_code == 200
    assert again.json()["page"] == 0
    page = client.get("/", follow_redirects=False)
    assert page.status_code == 200
    assert page.headers.get("location") is None
    missing = client.get("/login", follow_redirects=False)
    assert missing.status_code == 404
