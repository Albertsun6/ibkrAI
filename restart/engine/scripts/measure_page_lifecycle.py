"""C-13 内存实测。

无头 Chrome 里反复切页，记 JS 堆；同时用假经纪商记页面行情线。
把测到的 K 线只数、新闻条数和堆大小写回 page-lifecycle.js 的 MEASURED。

这是 Chromium 的 JS 堆，不是峰哥 MacBook 上 Safari 活动监视器里的网页进程。
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_PATH = ROOT / "src" / "ibkr_engine" / "web" / "static" / "page-lifecycle.js"
OUT_PATH = ROOT / "tests" / "fixtures" / "lifecycle-measure.json"
CHROME = os.environ.get("CHROME_PATH", "/usr/local/bin/google-chrome")
SWITCHES = 36
POOL = 15
BAR_LEN = 252

PAGE_JS = r"""
function makeBars(n) {
  var bars = new Array(n);
  for (var i = 0; i < n; i++) {
    bars[i] = {
      date: "2026-01-02",
      time: "09:30",
      open: 100 + i * 0.01,
      high: 101 + i * 0.01,
      low: 99 + i * 0.01,
      close: 100.2 + i * 0.01,
      volume: 1000 + i
    };
  }
  return bars;
}
function makeNews(i) {
  var pad = "内容".repeat(30);
  return { id: "n" + i, title: "t" + i, title_zh: "标题" + i, summary: pad, summary_zh: pad, source: "mw", url: "https://example.com/" + i };
}
function openClose(i, pool) {
  var life = PageLifecycle;
  var sym = "S" + (i % pool);
  var bars = makeBars(252);
  var stock = life.openView("stock");
  stock.hold("bars", bars);
  stock.chart({ destroy: function () { bars.length = 0; } });
  life.cache("bars").set(sym + "|day", bars.slice());
  var news = [];
  for (var n = 0; n < 80; n++) news.push(makeNews((i * 3 + n) % 240));
  var view = life.openView("news");
  view.hold("items", news);
  var box = life.cache("news");
  for (var k = news.length - 1; k >= 0; k--) box.set(news[k].id, news[k]);
  if (i % 6 === 0) {
    var pack = [];
    for (var c = 0; c < 9; c++) pack.push(makeBars(120));
    var charts = life.openView("charts");
    charts.hold("pack", pack);
    charts.chart({
      destroy: function () {
        for (var p = 0; p < pack.length; p++) pack[p].length = 0;
        pack.length = 0;
      }
    });
  }
  life.closeView("detail");
  life.closeView("charts");
  life.closeView("news");
  life.closeView("stock");
}
"""


def _heap(cdp) -> int:
    cdp.send("HeapProfiler.collectGarbage")
    metrics = cdp.send("Performance.getMetrics")["metrics"]
    for item in metrics:
        if item["name"] == "JSHeapUsedSize":
            return int(item["value"])
    raise RuntimeError("JSHeapUsedSize missing")


def _clamp(value: float, low: int, high: int) -> int:
    return max(low, min(high, int(round(value))))


def measure_heap() -> dict:
    from playwright.sync_api import sync_playwright

    js = JS_PATH.read_text(encoding="utf-8")
    html = "<!doctype html><html><head><meta charset='utf-8'></head><body><script>" + js + "</script><script>" + PAGE_JS + "</script></body></html>"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=CHROME,
            headless=True,
            args=["--disable-dev-shm-usage", "--js-flags=--expose-gc"],
        )
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        cdp = page.context.new_cdp_session(page)
        cdp.send("Performance.enable")
        cdp.send("HeapProfiler.enable")

        def heap() -> int:
            return _heap(cdp)

        page.evaluate("() => { PageLifecycle.releaseAll(); }")
        baseline = heap()
        page.evaluate(
            """() => {
              PageLifecycle.configure({ bars: 64, news: 400 });
              const cache = PageLifecycle.cache('bars', 64);
              cache.clear();
              for (let i = 0; i < 4; i++) cache.set('B' + i, makeBars(252));
            }"""
        )
        heap_4 = heap()
        page.evaluate(
            """() => {
              const cache = PageLifecycle.cache('bars', 64);
              for (let i = 4; i < 16; i++) cache.set('B' + i, makeBars(252));
            }"""
        )
        heap_16 = heap()
        bytes_per_symbol = max(1, int(round((heap_16 - heap_4) / 12)))

        page.evaluate("() => { PageLifecycle.cache('news', 400).clear(); }")
        news_before = heap()
        page.evaluate(
            """() => {
              const box = PageLifecycle.cache('news', 400);
              for (let i = 0; i < 40; i++) box.set('m' + i, makeNews(i));
            }"""
        )
        news_after = heap()
        bytes_per_news = max(1, int(round((news_after - news_before) / 40)))

        page.evaluate("() => { PageLifecycle.releaseAll(); PageLifecycle.configure({ bars: 64, news: 400 }); }")
        empty = heap()
        probe_samples = []
        for i in range(SWITCHES):
            page.evaluate("(i) => openClose(i, 15)", i)
            if i in (23, 35):
                probe_samples.append(heap())
        probe_heap = probe_samples[-1]
        page.evaluate("() => { PageLifecycle.releaseAll(); }")
        # 缓存预算取「放开上限再切 36 次」之后的堆：K 线 25%，新闻 10%。
        bars_cap = _clamp((probe_heap * 0.25) / bytes_per_symbol, 4, 48)
        news_cap = _clamp((probe_heap * 0.10) / bytes_per_news, 20, 400)
        page.evaluate(
            """(caps) => { PageLifecycle.configure({ bars: caps.bars, news: caps.news }); }""",
            {"bars": bars_cap, "news": news_cap},
        )
        samples = []
        for i in range(SWITCHES):
            page.evaluate("(i) => openClose(i, 15)", i)
            if i in (11, 17, 23, 29, 35):
                samples.append(heap())
        page.evaluate("() => { PageLifecycle.releaseAll(); }")
        after_release = heap()
        browser.close()

    mid = samples[1]
    last = samples[-1]
    growth = (last - mid) / mid if mid else 0.0
    return {
        "heap_baseline": empty,
        "heap_bytes": last,
        "heap_after_release": after_release,
        "heap_samples": samples,
        "bytes_per_symbol": bytes_per_symbol,
        "bytes_per_news": bytes_per_news,
        "bars": bars_cap,
        "news": news_cap,
        "switches": SWITCHES,
        "pool": POOL,
        "bar_len": BAR_LEN,
        "growth": round(growth, 4),
    }


def measure_lines() -> dict:
    from fastapi.testclient import TestClient

    from ibkr_engine.clock import FrozenClock
    from ibkr_engine.config import load_config
    from ibkr_engine.ib.fake import FakeBroker
    from ibkr_engine.ib.safe_client import SafeBroker
    from ibkr_engine.models import AccountPnL, Position, Quote
    from ibkr_engine.notify import WebhookNotifier
    from ibkr_engine.runtime import Engine
    from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
    from ibkr_engine.state_machine import EngineStore
    from ibkr_engine.web.app import create_app

    for key in list(os.environ):
        if key.startswith("IBKR_ENGINE_") or key.startswith("IB_"):
            os.environ.pop(key, None)
    os.environ["IBKR_ENGINE_LOAD_DOTENV"] = "0"
    os.environ["IBKR_ENGINE_PANEL_AUTH"] = "token"
    os.environ["IBKR_ENGINE_ASSISTANT_TOKEN"] = "measure-asst"
    os.environ["IBKR_ENGINE_ASSISTANT_HMAC_SECRET"] = "measure-hmac"
    os.environ["IBKR_ENGINE_ACCOUNT_MODE"] = "paper"
    os.environ["IBKR_ENGINE_ALLOW_MISSING_TOKENS"] = "0"

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        os.environ["IBKR_ENGINE_WATCHLIST_PANEL"] = str(data / "watchlist_panel.json")
        cfg = load_config(data_dir=data, load_dotenv=False)
        clock = FrozenClock(datetime(2026, 10, 7, 16, 0, tzinfo=timezone.utc))
        fake = FakeBroker(
            quotes=[Quote("AAPL", 265598, last=190.0, bid=189.9, ask=190.1)],
            positions=[Position("AAPL", 265598, qty=0.0, market_price=190.0)],
            pnl=AccountPnL(daily_pnl=0.0, unrealized_pnl=0.0, realized_pnl=0.0, net_liquidation=100000),
        )
        engine = Engine(
            cfg,
            EngineStore.open(cfg.sqlite_path, clock=clock),
            SafeBroker(fake),
            ExampleYamlStrategy(ROOT / "config" / "example_strategy.yaml"),
            notifier=WebhookNotifier("", ""),
            clock=clock,
        )
        client = TestClient(create_app(engine))
        before = client.get("/api/market-lines").json()
        opened = client.get("/api/stock/AAPL")
        if opened.status_code != 200 or not opened.json().get("ok"):
            raise RuntimeError(f"stock {opened.status_code} {opened.text[:200]}")
        detail_open = client.get("/api/market-lines").json()["detail"]
        client.delete("/api/stock/watch", params={"symbol": "AAPL"})
        detail_after = client.get("/api/market-lines").json()["detail"]
        engine.watchlist.add_contract({"symbol": "MSFT", "con_id": 272093, "sec_type": "STK"})
        client.post("/api/watchlist/presence", json={"active": True})
        watch_open = client.get("/api/market-lines").json()["watchlist"]
        client.post("/api/watchlist/presence", json={"active": False})
        watch_after = client.get("/api/market-lines").json()["watchlist"]
        client.get("/api/stock/NVDA")
        logged_out = client.post("/logout").json()["lines"]
        return {
            "detail_before": before["detail"],
            "detail_open": detail_open,
            "detail_after_leave": detail_after,
            "watchlist_open": watch_open,
            "watchlist_after_leave": watch_after,
            "logout_page": logged_out["page"],
            "logout_detail": logged_out["detail"],
            "logout_watchlist": logged_out["watchlist"],
        }


def write_measured(payload: dict) -> None:
    text = JS_PATH.read_text(encoding="utf-8")
    line = "  var MEASURED = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";"
    new, count = re.subn(
        r"  var MEASURED = \{.*?\};",
        line,
        text,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise RuntimeError("MEASURED block missing")
    JS_PATH.write_text(new, encoding="utf-8")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    lines = measure_lines()
    heap = measure_heap()
    payload = {
        "bars": heap["bars"],
        "news": heap["news"],
        "heap_bytes": heap["heap_bytes"],
        "heap_baseline": heap["heap_baseline"],
        "heap_after_release": heap["heap_after_release"],
        "switches": heap["switches"],
        "growth": heap["growth"],
        "bytes_per_symbol": heap["bytes_per_symbol"],
        "bytes_per_news": heap["bytes_per_news"],
        "detail_open": lines["detail_open"],
        "detail_after_leave": lines["detail_after_leave"],
        "watchlist_open": lines["watchlist_open"],
        "watchlist_after_leave": lines["watchlist_after_leave"],
        "logout_page": lines["logout_page"],
    }
    if lines["detail_open"] < 1 or lines["detail_after_leave"] != 0:
        raise SystemExit(f"detail lines did not drop: {lines}")
    if lines["watchlist_open"] < 1 or lines["watchlist_after_leave"] != 0:
        raise SystemExit(f"watchlist lines did not drop: {lines}")
    if lines["logout_page"] != 0:
        raise SystemExit(f"logout left lines: {lines}")
    if heap["growth"] > 0.25:
        raise SystemExit(f"heap kept growing: {heap}")
    write_measured(payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
