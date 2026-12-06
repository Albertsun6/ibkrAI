"""新闻页：合并去重、持仓匹配、规则/模型分析和只读接口。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.models import Position
from ibkr_engine.news.analyze import LlmAnalyzer, RuleAnalyzer, StubAnalyzer, build_analyzer
from ibkr_engine.news.fetch import redact
from ibkr_engine.news.items import NewsItem, merge_news
from ibkr_engine.news.match import build_universe, match_items
from ibkr_engine.news.parse import parse_feed_xml, parse_finnhub
from ibkr_engine.news.push import format_news_push
from ibkr_engine.news.translate import NewsTranslator
from ibkr_engine.secrets import KEYCHAIN_MAP
from ibkr_engine.web.app import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "ibkr_engine" / "web"
NEWS = ROOT / "src" / "ibkr_engine" / "news"


def test_merge_sorts_desc_and_dedupes_url_and_title():
    items = [
        NewsItem("Same story", "CNBC", "2026-10-05T12:00:00Z", "short", "https://example.test/a?utm_source=rss"),
        NewsItem("Same story", "Yahoo Finance", "2026-10-05T13:00:00Z", "a longer summary", "https://example.test/a"),
        NewsItem("Other", "MarketWatch", "2026-10-05T11:00:00Z", "x", "https://example.test/b"),
        NewsItem("No time", "CNBC", "", "y", "https://example.test/c"),
    ]
    merged = merge_news(items)
    assert [item.title for item in merged] == ["Same story", "Other", "No time"]
    assert merged[0].published_at == "2026-10-05T13:00:00Z"
    assert merged[0].summary == "a longer summary"
    assert merged[0].url.startswith("https://example.test/a")


def test_parse_rss_atom_and_finnhub():
    rss = """<?xml version="1.0"?>
    <rss version="2.0"><channel><item>
      <title>Fed holds</title>
      <link>https://finance.yahoo.com/news/fed-1</link>
      <pubDate>Sun, 05 Oct 2026 12:00:00 +0000</pubDate>
      <description>A &amp; B &lt;b&gt;note&lt;/b&gt;</description>
    </item></channel></rss>"""
    rows = parse_feed_xml(rss, "Yahoo Finance")
    assert rows[0].title == "Fed holds"
    assert rows[0].source == "Yahoo Finance"
    assert rows[0].published_at == "2026-10-05T12:00:00Z"
    assert rows[0].summary == "A & B note"
    assert rows[0].url == "https://finance.yahoo.com/news/fed-1"

    atom = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>8-K - APPLE INC</title>
      <link href="https://www.sec.gov/Archives/edgar/data/320193/example.htm"/>
      <updated>2026-10-05T13:30:00-04:00</updated>
      <summary>Item 2.02</summary>
    </entry></feed>"""
    filing = parse_feed_xml(atom, "SEC EDGAR")
    assert filing[0].source == "SEC EDGAR"
    assert filing[0].published_at == "2026-10-05T17:30:00Z"
    assert filing[0].url.startswith("https://www.sec.gov/")

    news = parse_finnhub(
        [{"headline": "H", "source": "Reuters", "datetime": 1760000000, "summary": "S", "url": "https://x.test/h"}]
    )
    assert news[0].source == "Reuters"
    assert news[0].published_at.endswith("Z")
    assert news[0].url == "https://x.test/h"


def test_finnhub_error_and_token_are_redacted():
    try:
        parse_finnhub({"error": "bad token=supersecret"})
    except ValueError as exc:
        assert "supersecret" not in redact(exc)
    else:
        raise AssertionError("error payload should fail")
    assert "supersecret" not in redact("https://finnhub.io/api/v1/news?token=supersecret&category=general")
    assert "sk-live" not in redact("Authorization: Bearer sk-live")


def test_match_position_watch_pick_and_skip_common_words():
    positions = [{"symbol": "AAPL", "qty": 10, "name_zh": "苹果", "name_en": "Apple Inc."}]
    watch = [{"symbol": "TSLA", "qty": 1, "name": "Tesla Inc."}]
    picks = [{"symbol": "NVDA", "qty": 1, "name_zh": "英伟达", "name_en": "NVIDIA Corporation"}]
    universe = build_universe(positions, watch, picks)

    apple = NewsItem("苹果发布新机", "CNBC", "2026-10-05T10:00:00Z", "", "https://example.test/zh")
    match_items([apple], universe)
    assert apple.relevant
    assert apple.matches[0]["symbol"] == "AAPL"
    assert apple.matches[0]["via"] == "name"
    assert apple.buckets == ["position"]

    tsla = NewsItem("TSLA downgraded after delivery miss", "CNBC", "2026-10-05T09:00:00Z", "", "https://example.test/tsla")
    match_items([tsla], universe)
    assert tsla.buckets == ["watch"]
    RuleAnalyzer().annotate([tsla])
    assert tsla.analysis["stance"] == "bearish"
    assert tsla.analysis["important"] is False
    assert "买入" not in tsla.analysis["conclusion"]
    assert "卖出" not in tsla.analysis["conclusion"]

    held = NewsItem("AAPL beats estimates", "CNBC", "2026-10-05T11:00:00Z", "demand surges", "https://example.test/beat")
    match_items([held], universe)
    RuleAnalyzer().annotate([held])
    assert held.analysis["stance"] == "bullish"
    assert held.analysis["important"] is True
    assert held.analysis["via"] == "rule"

    mixed = NewsItem("AAPL beats estimates but shares plunge", "CNBC", "", "", "https://example.test/mix")
    match_items([mixed], universe)
    RuleAnalyzer().annotate([mixed])
    assert mixed.analysis["stance"] == "neutral"
    assert mixed.analysis["important"] is False

    noise = NewsItem("AI boom lifts chips", "CNBC", "", "", "https://example.test/ai")
    match_items([noise], build_universe([{"symbol": "AI", "qty": 2, "name_en": "C3.ai Inc."}], [], []))
    assert noise.relevant is False
    dollar = NewsItem("$AI rises", "CNBC", "", "", "https://example.test/dollar")
    match_items([dollar], build_universe([{"symbol": "AI", "qty": 2, "name_en": "C3.ai Inc."}], [], []))
    assert dollar.relevant is True
    assert dollar.matches[0]["via"] == "symbol"

    flat = NewsItem("AAPL beats estimates", "CNBC", "", "", "https://example.test/flat")
    match_items([flat], build_universe([{"symbol": "AAPL", "qty": 0, "name_zh": "苹果"}], [], []))
    assert flat.relevant is False


def test_stub_and_llm_hook(monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_ANALYZER", "stub")
    assert build_analyzer().name == "stub"
    item = NewsItem("Desk note IMPORTANT", "CNBC", "", "", "https://example.test/stub")
    item.relevant = True
    item.buckets = ["watch"]
    item.matches = [{"symbol": "QQQ", "buckets": ["watch"], "via": "symbol"}]
    StubAnalyzer().annotate([item])
    assert item.analysis["via"] == "stub"
    assert item.analysis["important"] is True
    assert item.analysis["conclusion"].startswith("样例：")

    monkeypatch.delenv("IBKR_ENGINE_NEWS_ANALYZER", raising=False)
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM", "1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "sk-test-secret")
    assert build_analyzer().name == "llm"
    bare = NewsItem("AAPL beats estimates", "CNBC", "", "", "https://example.test/fallback")
    bare.relevant = True
    bare.buckets = ["position"]
    bare.matches = [{"symbol": "AAPL", "buckets": ["position"], "via": "symbol"}]
    LlmAnalyzer().annotate([bare])
    assert bare.analysis["via"] == "rule"
    assert "sk-test-secret" not in json.dumps(bare.analysis, ensure_ascii=False)

    seen = {}

    class FakeClient:
        def post(self, url, headers, json, timeout):
            seen["url"] = url
            seen["auth"] = headers["Authorization"]
            seen["body"] = json

            class Response:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": '[{"id": 0, "stance": "bearish", "symbols": ["MSFT", "AAPL"], '
                                    '"conclusion": "样例模型结论。", "important": false}]'
                                }
                            }
                        ]
                    }

            return Response()

    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.example/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "test-model")
    held = NewsItem("AAPL files paperwork", "CNBC", "", "no keyword", "https://example.test/llm")
    held.relevant = True
    held.buckets = ["position"]
    held.matches = [{"symbol": "AAPL", "buckets": ["position"], "via": "symbol"}]
    LlmAnalyzer(client=FakeClient()).annotate([held])
    assert seen["url"] == "https://llm.example/v1/chat/completions"
    assert seen["auth"] == "Bearer sk-test-secret"
    assert held.analysis["via"] == "llm"
    assert held.analysis["stance"] == "bearish"
    assert held.analysis["symbols"] == ["AAPL"]
    assert held.analysis["important"] is True
    assert held.analysis["conclusion"] == "样例模型结论。"
    assert "sk-test-secret" not in json.dumps(seen["body"], ensure_ascii=False)

    class EnglishClient:
        def post(self, url, headers, json, timeout):
            class Response:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": '[{"id": 0, "stance": "bearish", "symbols": ["AAPL"], '
                                    '"conclusion": "Shares fell.", "important": true}]'
                                }
                            }
                        ]
                    }

            return Response()

    english = NewsItem("AAPL downgraded", "CNBC", "", "", "https://example.test/en-conclusion")
    english.relevant = True
    english.buckets = ["position"]
    english.matches = [{"symbol": "AAPL", "buckets": ["position"], "via": "symbol"}]
    LlmAnalyzer(client=EnglishClient()).annotate([english])
    assert english.analysis["via"] == "llm"
    assert "Shares fell" not in english.analysis["conclusion"]
    assert "下调" in english.analysis["conclusion"]


def test_push_text_keeps_only_important_items():
    items = [
        {
            "title": "AAPL beats",
            "source": "CNBC",
            "published_at": "2026-10-05T14:00:00Z",
            "summary": "s",
            "url": "https://example.test/a",
            "relevant": True,
            "buckets": ["position"],
            "matches": [{"symbol": "AAPL", "buckets": ["position"], "via": "symbol"}],
            "analysis": {
                "stance": "bullish",
                "stance_zh": "利好",
                "symbols": ["AAPL"],
                "conclusion": "AAPL：标题或摘要里有超预期、上调一类表述。",
                "important": True,
                "via": "rule",
            },
        },
        {
            "title": "quiet",
            "url": "https://example.test/q",
            "buckets": ["watch"],
            "analysis": {"important": False, "stance_zh": "中性", "symbols": ["TSLA"], "conclusion": "无"},
        },
    ]
    payload = format_news_push(items, fetched_at="2026-10-05T14:06:00Z")
    assert payload["event"] == "news_analysis"
    assert payload["count"] == 1
    assert "利好" in payload["text"]
    assert "AAPL" in payload["text"]
    assert "quiet" not in payload["text"]
    assert "买入" not in payload["text"]


def test_news_page_markup_and_keychain():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    js = (WEB / "static" / "dashboard.js").read_text(encoding="utf-8")
    news_js = (WEB / "static" / "news.js").read_text(encoding="utf-8")
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    page = html.split('id="page-news"', 1)[1].split('id="page-picks"', 1)[0]
    assert 'id="news-table"' in page
    assert 'id="news-body"' in page
    assert 'id="news-refresh"' in page
    assert "暂无新闻" in page
    assert "Finnhub" not in page
    assert "RSS" not in page
    assert "买卖" not in page
    nav = html.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert '<a href="#news" data-page="news">新闻</a>' in nav
    assert 'id="help-news"' in html
    assert '"news"' in js.split("const PAGES = [", 1)[1].split("];", 1)[0]
    assert "/api/news" in news_js
    assert "news-important" in news_js
    assert "item.title_zh || item.title" in news_js
    assert "summary_zh" in news_js
    assert "news-en" in news_js
    assert "innerHTML" not in news_js
    assert "译成" not in page
    assert ".page-news .list-table { font-size: 14px;" in css
    assert "var(--red)" in css.split(".page-news tr.news-important", 1)[1].split("}", 1)[0]
    assert KEYCHAIN_MAP["finnhub-api-key"] == "IBKR_ENGINE_FINNHUB_API_KEY"
    assert KEYCHAIN_MAP["news-llm-api-key"] == "IBKR_ENGINE_NEWS_LLM_API_KEY"
    script = (ROOT / "scripts" / "keychain.sh").read_text(encoding="utf-8")
    assert "finnhub-api-key" in script
    assert "news-llm-api-key" in script
    blob = "\n".join(path.read_text(encoding="utf-8") for path in NEWS.rglob("*.py"))
    assert "placeOrder" not in blob
    assert "GrokBotNotifier" not in blob


def test_translate_uses_cache_and_keeps_english_on_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_API_KEY", "sk-test-secret")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_BASE", "https://llm.example/v1")
    monkeypatch.setenv("IBKR_ENGINE_NEWS_LLM_MODEL", "test-model")
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)
    calls = {"n": 0}

    class Client:
        def post(self, url, headers, json, timeout):
            calls["n"] += 1
            assert headers["Authorization"] == "Bearer sk-test-secret"
            assert "sk-test-secret" not in __import__("json").dumps(json)

            class Response:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": '[{"id": 0, "title_zh": "苹果业绩超预期", "summary_zh": "业绩超过预期。"}]'
                                }
                            }
                        ]
                    }

            return Response()

    item = NewsItem(
        "AAPL beats estimates",
        "CNBC",
        "2026-10-05T14:00:00Z",
        "Apple reported results.",
        "https://example.test/aapl-live",
    )
    NewsTranslator(tmp_path, client=Client()).apply([item])
    assert calls["n"] == 1
    assert item.title == "AAPL beats estimates"
    assert item.title_zh == "苹果业绩超预期"
    assert item.summary == "Apple reported results."
    assert item.summary_zh == "业绩超过预期。"
    assert (tmp_path / "news_translations.json").is_file()

    again = NewsItem(
        "AAPL beats estimates",
        "CNBC",
        "2026-10-05T14:00:00Z",
        "Apple reported results.",
        "https://example.test/aapl-live",
    )
    NewsTranslator(tmp_path, client=Client()).apply([again])
    assert calls["n"] == 1
    assert again.title_zh == "苹果业绩超预期"

    monkeypatch.setenv("IBKR_ENGINE_NEWS_FIXTURE", "1")
    skipped = NewsItem("NVDA rallies", "CNBC", "", "Shares jumped.", "https://example.test/nvda")
    NewsTranslator(tmp_path, client=Client()).apply([skipped])
    assert calls["n"] == 1
    assert skipped.title_zh == ""
    assert skipped.title == "NVDA rallies"
    monkeypatch.delenv("IBKR_ENGINE_NEWS_FIXTURE", raising=False)

    class Boom:
        def post(self, *args, **kwargs):
            raise RuntimeError("down")

    failed = NewsItem("TSLA downgraded", "CNBC", "", "A downgrade.", "https://example.test/tsla-live")
    NewsTranslator(tmp_path, client=Boom()).apply([failed])
    assert failed.title == "TSLA downgraded"
    assert failed.title_zh == ""
    assert failed.summary == "A downgrade."

    monkeypatch.delenv("IBKR_ENGINE_NEWS_LLM_API_KEY", raising=False)
    plain = NewsItem("Index futures little changed", "MarketWatch", "", "Stocks drifted.", "https://example.test/plain")
    NewsTranslator(tmp_path).apply([plain])
    assert plain.title_zh == ""
    assert plain.title.startswith("Index")
    copied = NewsItem("苹果发布新机", "CNBC", "", "需求上升。", "https://example.test/copied")
    NewsTranslator(tmp_path).apply([copied])
    assert copied.title_zh == "苹果发布新机"
    assert copied.summary_zh == "需求上升。"


def test_api_news_fixture_matches_position_without_network(engine, fake, monkeypatch):
    monkeypatch.setenv("IBKR_ENGINE_NEWS_FIXTURE", "1")
    monkeypatch.setattr("ibkr_engine.stock_picks.load_stock_picks", lambda path: {"ok": False, "rows": []})

    class Boom:
        def __init__(self, *args, **kwargs):
            raise AssertionError("fixture 模式不应该打开网络")

    monkeypatch.setattr("ibkr_engine.news.fetch.httpx.Client", Boom)
    fake.set_positions(
        [Position("AAPL", 265598, qty=10, market_price=190, market_value=1900, sec_type="STK")]
    )
    engine.start()
    engine.tick()
    client = TestClient(create_app(engine))
    first = client.get("/api/news")
    assert first.status_code == 200
    body = first.json()
    assert body["ok"] is True
    assert body["cached"] is False
    assert body["analyzer"] == "rule"
    titles = [item["title"] for item in body["items"]]
    assert titles.count("AAPL beats estimates as demand surges") == 1
    assert titles[0] == "AAPL beats estimates as demand surges"
    assert titles[-1] == "TSLA downgraded after delivery miss"
    lead = body["items"][0]
    assert lead["published_at"] == "2026-10-05T14:05:00Z"
    assert lead["title"].startswith("AAPL")
    assert "苹果" in lead["title_zh"]
    assert lead["summary"].startswith("Apple")
    assert "苹果" in lead["summary_zh"]
    assert lead["relevant"] is True
    assert "position" in lead["buckets"]
    assert lead["analysis"]["stance_zh"] == "利好"
    assert lead["analysis"]["important"] is True
    assert "token" not in json.dumps(body).lower()
    quiet = next(item for item in body["items"] if item["title"].startswith("Index futures"))
    assert quiet["relevant"] is False
    assert quiet["analysis"] is None

    second = client.get("/api/news").json()
    assert second["cached"] is True
    assert second["fetched_at"] == body["fetched_at"]
    refreshed = client.get("/api/news?refresh=1").json()
    assert refreshed["cached"] is False

    push = client.get("/api/news/push")
    assert push.status_code == 200
    payload = push.json()
    assert payload["event"] == "news_analysis"
    assert payload["count"] >= 1
    assert all(item["analysis"]["important"] for item in payload["items"])
    assert "AAPL" in payload["text"]
    assert "利好" in payload["text"]
    assert "买入" not in payload["text"]
    assert "卖出" not in payload["text"]
    cache = json.loads((engine.cfg.data_dir / "news_push.json").read_text(encoding="utf-8"))
    assert cache["event"] == "news_analysis"
    assert "AAPL" in cache["text"]

    page = client.get("/")
    assert page.status_code == 200
    assert 'id="page-news"' in page.text
    assert "/static/news.js" in page.text
