"""助手只读 news / watchlist / hist。不连网，不向假 IB 要历史数据。"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.assistant_reads import merge_watch_rows
from ibkr_engine.grokbot import GrokBotNotifier
from ibkr_engine.ib.detail_feed import DetailFeed, market_cache_file, read_cached_daily_bars
from ibkr_engine.news.push import format_news_push, write_news_push_cache
from ibkr_engine.web.app import create_app

HEADERS = {"Authorization": "Bearer asst-test-token"}


def _signed(secret: str, method: str, path: str, body: bytes, ts: str, nonce: str) -> str:
    msg = f"{ts}\n{nonce}\n{method.upper()}\n{path}\n".encode("utf-8") + body
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _forbid_network(monkeypatch: pytest.MonkeyPatch, app) -> None:
    def boom(*_args, **_kwargs):
        raise AssertionError("只读命令不应拉取外部数据或发送 webhook")

    monkeypatch.setattr("ibkr_engine.news.fetch.default_fetch", boom)
    monkeypatch.setattr("ibkr_engine.ib.detail_feed.DetailFeed.want", boom)
    monkeypatch.setattr(GrokBotNotifier, "send", boom)
    app.state.news.feed = boom
    app.state.news.push = boom


def _client(engine, monkeypatch) -> TestClient:
    engine.start()
    app = create_app(engine)
    _forbid_network(monkeypatch, app)
    return TestClient(app)


def test_merge_rule_dedupes_symbol_and_sec_type():
    rows = merge_watch_rows(
        [
            {"symbol": "BRK.B", "sec_type": "STK", "con_id": 756733, "long_name": "BERKSHIRE", "order": 0},
        ],
        [
            {"symbol": "BRK B", "name": "Berkshire Hathaway", "sec_type": "STK"},
            {"symbol": "AAPL", "secType": "OPT", "name": "AAPL put"},
            {"symbol": "AAPL", "name": "Apple", "sec_type": "STK"},
        ],
    )
    by_key = {(row["symbol"], row["sec_type"]): row for row in rows}
    assert list(by_key) == [("BRK.B", "STK"), ("AAPL", "OPT"), ("AAPL", "STK")]
    both = by_key[("BRK.B", "STK")]
    assert both["sources"] == ["follow", "watch"]
    assert both["con_id"] == 756733
    assert both["name"] == "Berkshire Hathaway"
    assert both["long_name"] == "BERKSHIRE"
    assert by_key[("AAPL", "OPT")]["sources"] == ["watch"]
    assert by_key[("AAPL", "STK")]["sources"] == ["watch"]


def test_news_returns_cached_push_without_fetch(engine, monkeypatch):
    items = [
        {
            "title": "AAPL beats estimates",
            "title_zh": "苹果超预期",
            "url": "https://example.com/aapl",
            "buckets": ["position"],
            "analysis": {
                "important": True,
                "stance_zh": "利好",
                "symbols": ["AAPL"],
                "conclusion": "需求上升",
            },
        }
    ]
    payload = format_news_push(items, fetched_at="2026-10-05T14:06:00Z")
    write_news_push_cache(engine.cfg.data_dir, payload)
    client = _client(engine, monkeypatch)
    got = client.post("/assistant/v1/command", headers=HEADERS, json={"cmd": "news", "refresh": 1})
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True
    assert body["cmd"] == "news"
    assert body["event"] == "news_analysis"
    assert body["cached"] is True
    assert body["refreshed"] is False
    assert body["source"] == "news_push.json"
    assert body["fetched_at"] == "2026-10-05T14:06:00Z"
    assert body["count"] == payload["count"]
    assert body["text"] == payload["text"]
    assert body["items"] == payload["items"]
    assert "利好" in body["text"]
    assert "AAPL" in body["text"]
    assert "Grok" in body["note"]
    alias = client.get("/assistant/v1/news", headers=HEADERS)
    assert alias.status_code == 200
    assert alias.json()["text"] == payload["text"]


def test_news_missing_file_is_empty_and_not_a_fetch(engine, monkeypatch):
    client = _client(engine, monkeypatch)
    got = client.post("/assistant/v1/command", headers=HEADERS, json={"cmd": "news"})
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True
    assert body["cached"] is False
    assert body["count"] == 0
    assert body["items"] == []
    assert body["refreshed"] is False
    assert "不拉取" in body["note"]
    assert not (engine.cfg.data_dir / "news_push.json").exists()


def test_news_corrupt_file(engine, monkeypatch):
    (engine.cfg.data_dir / "news_push.json").write_text("{", encoding="utf-8")
    client = _client(engine, monkeypatch)
    got = client.get("/assistant/v1/news", headers=HEADERS)
    assert got.status_code == 400
    assert got.json()["ok"] is False
    assert "读不了" in got.json()["error"]


def test_watchlist_merges_follow_and_watch_without_writing(engine, monkeypatch, tmp_path: Path):
    panel_path = engine.cfg.watchlist_panel_path
    panel_path.write_text(
        json.dumps(
            {
                "version": 1,
                "symbols": [
                    {
                        "symbol": "AAPL",
                        "sec_type": "STK",
                        "con_id": 265598,
                        "long_name": "APPLE INC",
                        "primary_exchange": "NASDAQ",
                        "added_at": "2026-10-01T00:00:00+00:00",
                        "order": 0,
                    },
                    {"symbol": "MSFT", "sec_type": "STK", "con_id": 272093, "long_name": "MICROSOFT CORP", "order": 1},
                    {"symbol": "BRK.B", "sec_type": "STK", "con_id": 756733, "long_name": "BERKSHIRE", "order": 2},
                    {"symbol": "AAPL", "sec_type": "OPT", "con_id": 1, "order": 3},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    picks_path = tmp_path / "stock_picks.json"
    picks_path.write_text(
        json.dumps(
            {
                "stocks": [{"symbol": "TSLA", "name": "Tesla"}],
                "watchlist": [
                    {
                        "symbol": "AAPL",
                        "name": "Apple Inc.",
                        "name_zh": "苹果",
                        "watch_note": "两边都有",
                        "sec_type": "STK",
                    },
                    {"symbol": "NOK", "name": "Nokia", "name_zh": "诺基亚", "watch_note": "只在峰哥关注"},
                    {"symbol": "BRK B", "name": "Berkshire", "sec_type": "STK"},
                    {"symbol": "AAPL", "sec_type": "OPT", "name": "AAPL put"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    engine.cfg = replace(engine.cfg, stock_picks_path=picks_path)
    before_panel = panel_path.read_bytes()
    before_picks = picks_path.read_bytes()
    client = _client(engine, monkeypatch)
    got = client.post("/assistant/v1/command", headers=HEADERS, json={"cmd": "watchlist"})
    assert got.status_code == 200
    body = got.json()
    assert body["storage"]["unchanged"] is True
    assert panel_path.read_bytes() == before_panel
    assert picks_path.read_bytes() == before_picks
    assert "symbol + sec_type" in body["merge_rule"]
    assert "stocks" in body["merge_rule"]
    symbols = [(row["symbol"], row["sec_type"]) for row in body["items"]]
    assert symbols == [("AAPL", "STK"), ("MSFT", "STK"), ("BRK.B", "STK"), ("NOK", "STK"), ("AAPL", "OPT")]
    assert "TSLA" not in {row["symbol"] for row in body["items"]}
    aapl = body["items"][0]
    assert aapl["sources"] == ["follow", "watch"]
    assert aapl["con_id"] == 265598
    assert aapl["name"] == "Apple Inc."
    assert aapl["name_zh"] == "苹果"
    assert aapl["long_name"] == "APPLE INC"
    assert aapl["watch_note"] == "两边都有"
    assert body["items"][1]["sources"] == ["follow"]
    assert body["items"][1]["name"] == "MICROSOFT CORP"
    assert body["items"][3]["sources"] == ["watch"]
    assert body["items"][3]["con_id"] == 0
    assert body["items"][2]["sources"] == ["follow", "watch"]
    assert body["items"][2]["name"] == "Berkshire"
    assert body["items"][4]["sources"] == ["watch"]
    assert body["counts"]["merged"] == 5
    assert body["follow_ok"] is True
    assert body["watch_ok"] is True
    assert "/Users/" not in json.dumps(body)
    assert "home" not in body["follow_error"]
    alias = client.get("/assistant/v1/watchlist", headers=HEADERS)
    assert alias.json()["count"] == 5


def test_watchlist_one_side_missing_keeps_the_other(engine, monkeypatch, tmp_path: Path):
    missing = tmp_path / "no-picks.json"
    engine.cfg = replace(engine.cfg, stock_picks_path=missing)
    panel = engine.cfg.watchlist_panel_path
    panel.write_text(
        json.dumps(
            {"version": 1, "symbols": [{"symbol": "MSFT", "sec_type": "STK", "con_id": 272093, "order": 0}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    client = _client(engine, monkeypatch)
    body = client.get("/assistant/v1/watchlist", headers=HEADERS).json()
    assert body["ok"] is True
    assert body["watch_ok"] is False
    assert body["follow_ok"] is True
    assert [row["symbol"] for row in body["items"]] == ["MSFT"]
    assert "不存在" in body["watch_error"]
    assert str(missing) not in body["watch_error"]


def test_hist_reads_daily_cache_and_skips_intraday_extras(engine, monkeypatch):
    cache = engine.cfg.data_dir / "market_cache"
    cache.mkdir()
    path = market_cache_file(cache, "AAPL")
    path.write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "bars_at": 1_759_689_600.0,
                "bars": [
                    {"date": "2026-09-30", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10},
                    {"date": "2026-10-01", "open": 2, "high": 3, "low": 1, "close": 2.5, "volume": 11},
                    {"date": "2026-10-02", "open": 3, "high": 4, "low": 2, "close": 3.5, "volume": 12},
                ],
                "extras": {
                    "1 min|1 D|0": {
                        "bar_size": "1 min",
                        "bars": [
                            {"date": "2026-10-02", "time": "09:31", "open": 9, "high": 9, "low": 9, "close": 9, "volume": 1}
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    feed = DetailFeed(cache)
    assert feed._cache_path("AAPL") == path
    assert market_cache_file(cache, "BRK.B").name == market_cache_file(cache, "BRK B").name == "BRK_B.json"
    client = _client(engine, monkeypatch)
    got = client.post(
        "/assistant/v1/command",
        headers=HEADERS,
        json={"cmd": "hist", "symbol": "aapl", "start": "2026-10-01", "end": "2026-10-02"},
    )
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True
    assert body["cached"] is True
    assert body["symbol"] == "AAPL"
    assert body["bar_size"] == "1 day"
    assert body["duration"] == "1 Y"
    assert body["source"] == "market_cache"
    assert body["fallback"] == ""
    assert body["count"] == 2
    assert [row["date"] for row in body["bars"]] == ["2026-10-01", "2026-10-02"]
    assert body["bars"][0]["close"] == 2.5
    assert body["span"] == {"first": "2026-09-30", "last": "2026-10-02"}
    assert "yahoo" in body["note"]
    assert all("time" not in row for row in body["bars"])
    direct = read_cached_daily_bars(cache, "AAPL", start="2026-10-01", end="2026-10-02")
    assert direct["bars"] == body["bars"]


def test_hist_cache_miss_names_yahoo_and_does_not_create_files(engine, monkeypatch):
    cache = engine.cfg.data_dir / "market_cache"
    assert not cache.exists()
    client = _client(engine, monkeypatch)
    got = client.get("/assistant/v1/hist?symbol=MSFT&start=2026-09-01&end=2026-10-02", headers=HEADERS)
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True
    assert body["cached"] is False
    assert body["bars"] == []
    assert body["fallback"] == "yahoo"
    assert body["count"] == 0
    assert "Yahoo" in body["note"]
    assert not cache.exists()


def test_hist_outside_span_uses_yahoo_fallback(engine, monkeypatch):
    cache = engine.cfg.data_dir / "market_cache"
    cache.mkdir()
    market_cache_file(cache, "AAPL").write_text(
        json.dumps({"bars_at": 10, "bars": [{"date": "2026-10-01", "close": 1}]}),
        encoding="utf-8",
    )
    client = _client(engine, monkeypatch)
    body = client.post(
        "/assistant/v1/command",
        headers=HEADERS,
        json={"cmd": "hist", "symbol": "AAPL", "start": "2020-01-01", "end": "2020-01-31"},
    ).json()
    assert body["cached"] is True
    assert body["count"] == 0
    assert body["fallback"] == "yahoo"
    assert body["span"]["first"] == "2026-10-01"


def test_hist_rejects_bad_input(engine, monkeypatch):
    client = _client(engine, monkeypatch)
    bad_symbol = client.post("/assistant/v1/command", headers=HEADERS, json={"cmd": "hist", "symbol": ""})
    assert bad_symbol.status_code == 400
    bad_date = client.get("/assistant/v1/hist?symbol=AAPL&start=10/01/2026", headers=HEADERS)
    assert bad_date.status_code == 400
    assert "YYYY-MM-DD" in bad_date.json()["error"]


def test_hmac_get_hist_and_unauth(engine, monkeypatch):
    client = _client(engine, monkeypatch)
    denied = client.get("/assistant/v1/news")
    assert denied.status_code == 401
    denied_post = client.post("/assistant/v1/command", json={"cmd": "watchlist"})
    assert denied_post.status_code == 401
    body = b""
    ts = str(int(time.time()))
    nonce = "hist-once"
    path = "/assistant/v1/hist"
    sig = _signed("hmac-test-secret", "GET", path, body, ts, nonce)
    ok = client.get(
        "/assistant/v1/hist?symbol=ZZZZ",
        headers={
            "X-Engine-Timestamp": ts,
            "X-Engine-Nonce": nonce,
            "X-Engine-Signature": sig,
        },
    )
    assert ok.status_code == 200
    assert ok.json()["fallback"] == "yahoo"
    replay = client.get(
        "/assistant/v1/hist?symbol=ZZZZ",
        headers={
            "X-Engine-Timestamp": ts,
            "X-Engine-Nonce": nonce,
            "X-Engine-Signature": sig,
        },
    )
    assert replay.status_code == 401


def test_readme_points_at_the_three_commands():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    note = (Path(__file__).resolve().parents[1] / "docs" / "assistant-reads.md").read_text(encoding="utf-8")
    for needle in ("news_push.json", "symbol` + `sec_type", "fallback", "Yahoo", "reqHistoricalData"):
        assert needle in readme
    for needle in ("follow", "watch", "stocks", "Yahoo 日 K", "不返回 `extras`"):
        assert needle in note
