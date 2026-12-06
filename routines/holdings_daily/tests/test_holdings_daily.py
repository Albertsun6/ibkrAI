"""区间日报和新闻稿。不访问网络。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from routines.holdings_daily.report import build_reports, report_folder_date, session_date
from routines.holdings_daily.run import mark_publish_failed, publish
from routines.holdings_daily.sources import parse_feed, parse_finnhub, parse_positions, scrub
from routines.holdings_daily.universe import load_universe, yahoo_symbol
from routines.spcx_open_monitor.bars import Bar

NOW = datetime(2026, 10, 8, 21, 10, tzinfo=timezone.utc)


def _bars(symbol_price: float = 100.0) -> list[Bar]:
    rows = []
    start = datetime(2026, 9, 1, 13, 30, tzinfo=timezone.utc)
    for index in range(20):
        price = symbol_price + index
        rows.append(
            Bar(
                ts=start + timedelta(days=index),
                open=price,
                high=price + 2,
                low=price - 1,
                close=price + 0.5,
                volume=1_000,
            )
        )
    return rows


def _prior() -> dict:
    return {
        "close": "2026-09-15T20:32:38Z",
        "status": "failed",
        "missing": ["close 2026-09-15: VIX"],
        "intraday_range": "2026-10-05T08:54:44Z",
        "tasks": {
            "close": {"status": "failed", "last_success": "2026-09-14T20:32:38Z", "last_attempt": "2026-09-15T20:36:24Z"},
            "intraday_range": {"status": "ok", "last_success": "2026-10-05T08:54:44Z"},
        },
    }


def _universe():
    return [
        {"symbol": "NVDA", "name": "英伟达", "sources": ["选股"]},
        {"symbol": "NOK", "name": "诺基亚", "sources": ["关注·峰哥"]},
    ]


def test_morning_hkt_folder_is_next_calendar_day_and_session_is_us_close():
    assert session_date(NOW).isoformat() == "2026-10-08"
    assert report_folder_date(NOW).isoformat() == "2026-10-09"


def test_partial_when_holdings_missing_still_writes_ranges():
    built = build_reports(
        now=NOW,
        universe=_universe(),
        universe_errors=[],
        holdings=[],
        holdings_error="持仓：未配置 IBKR_ENGINE_ASSISTANT_URL，本运行读不到合天持仓",
        bars={"NVDA": _bars(200), "NOK": _bars(10)},
        bar_errors=[],
        news=[{"title": "NVDA slides with chips", "link": "https://example.com/nvda", "published": "", "source": "CNBC_top", "symbol": ""}],
        news_errors=[],
        finnhub_configured=False,
        last_run=_prior(),
    )
    assert built["folder_date"] == "2026-10-09"
    assert built["session_date"] == "2026-10-08"
    assert built["range_status"] == "failed_partial"
    assert built["news_status"] == "failed_partial"
    text = built["files"]["reports/2026-10-09/intraday-range.md"]
    assert text.startswith("# 巡检失败（部分）")
    assert "NVDA" in text and "英伟达" in text
    assert "数据时间（美东）" in text
    assert "行情状态（top_status）：DELAYED" in text
    assert "2026-10-05T08:54:44Z" in text
    assert "正常" not in text
    assert "建议买入" not in text
    news = built["files"]["reports/2026-10-09/intraday-news.md"]
    assert "NVDA" in news
    assert "FINNHUB_API_KEY" in news
    saved = json.loads(built["files"]["state/last_run.json"])
    assert "status" not in saved
    assert "missing" not in saved
    assert saved["tasks"]["close"]["last_success"] == "2026-09-14T20:32:38Z"
    assert saved["tasks"]["intraday_range"]["status"] == "failed_partial"
    assert saved["tasks"]["intraday_range"]["last_success"] == "2026-10-05T08:54:44Z"
    assert saved["close"] == "2026-09-15T20:32:38Z"


def test_yahoo_miss_on_one_symbol_keeps_the_other():
    built = build_reports(
        now=NOW,
        universe=_universe(),
        universe_errors=[],
        holdings=[{"symbol": "NOK", "qty": 10, "sec_type": "STK"}],
        holdings_error="",
        bars={"NOK": _bars(10)},
        bar_errors=["Yahoo 日 K NVDA（NVDA）：timeout"],
        news=[{"title": "Fed holds", "link": "https://example.com/fed", "published": "", "source": "Fed_press", "symbol": ""}],
        news_errors=[],
        finnhub_configured=True,
        last_run=_prior(),
    )
    text = built["files"]["reports/2026-10-09/intraday-range.md"]
    assert "NOK" in text
    assert "日K缺失" in text
    assert built["range_status"] == "failed_partial"
    assert built["news_status"] == "ok"
    assert built["files"]["reports/2026-10-09/intraday-news.md"].startswith("# 盘中新闻")


def test_option_row_marks_unconfirmed_multiplier():
    built = build_reports(
        now=NOW,
        universe=[{"symbol": "SPCX", "name": "太空探索技术", "sources": ["持仓"]}],
        universe_errors=[],
        holdings=[
            {"symbol": "SPCX", "qty": -1, "sec_type": "OPT", "expiry": "2026-11-20", "strike": 160, "right": "P", "multiplier": 1},
        ],
        holdings_error="",
        bars={"SPCX": _bars(160)},
        bar_errors=[],
        news=[{"title": "x", "link": "https://example.com/x", "source": "CNBC_top", "symbol": "", "published": ""}],
        news_errors=[],
        finnhub_configured=True,
        last_run={},
    )
    text = built["files"]["reports/2026-10-09/intraday-range.md"]
    assert "乘数未确认" in text
    assert "PUT" not in text or "P" in text


def test_all_bars_missing_is_failed_not_silent():
    built = build_reports(
        now=NOW,
        universe=_universe(),
        universe_errors=[],
        holdings=[],
        holdings_error="持仓：timed out",
        bars={},
        bar_errors=["Yahoo 日 K NVDA（NVDA）：down", "Yahoo 日 K NOK（NOK）：down"],
        news=[],
        news_errors=["CNBC_top：timed out"],
        finnhub_configured=False,
        last_run=_prior(),
    )
    assert built["range_status"] == "failed"
    assert built["news_status"] == "failed"
    assert built["files"]["reports/2026-10-09/intraday-range.md"].startswith("# 巡检失败 ·")
    assert "本次失败的工具调用清单" in built["files"]["reports/2026-10-09/intraday-news.md"]


def test_load_universe_and_yahoo_symbols(tmp_path: Path):
    picks = tmp_path / "stock_picks.json"
    picks.write_text(
        json.dumps(
            {
                "stocks": [{"symbol": "BRK.B", "name_zh": "伯克希尔"}],
                "watchlist": [{"symbol": "NOK", "name_zh": "诺基亚"}],
            }
        ),
        encoding="utf-8",
    )
    watch = tmp_path / "watchlist_panel.json"
    watch.write_text(json.dumps({"version": 1, "symbols": [{"symbol": "NVDA", "name_zh": "英伟达"}]}), encoding="utf-8")
    rows, errors = load_universe(picks, watch)
    assert errors == []
    assert [row["symbol"] for row in rows] == ["BRK.B", "NOK", "NVDA"]
    assert yahoo_symbol("BRK.B") == "BRK-B"
    assert yahoo_symbol("VWRA") == "VWRA.L"


def test_parse_rss_positions_and_finnhub_drops_token_links():
    raw = b"""<?xml version="1.0"?><rss><channel><item>
      <title>NVDA slides</title><link>https://example.com/a</link><pubDate>Thu, 08 Oct 2026 20:00:00 GMT</pubDate>
      </item></channel></rss>"""
    items = parse_feed(raw, "CNBC_top")
    assert items[0]["title"] == "NVDA slides"
    assert items[0]["link"] == "https://example.com/a"
    positions = parse_positions(
        {"ok": True, "positions": [{"symbol": "ibkr", "qty": 3.5, "sec_type": "STK"}, {"symbol": "", "qty": 1}]}
    )
    assert positions == [{"symbol": "IBKR", "qty": 3.5, "sec_type": "STK", "expiry": "", "strike": None, "right": "", "multiplier": None}]
    kept = parse_finnhub(
        [{"headline": "ok", "url": "https://news.example/a", "datetime": 1}, {"headline": "secret", "url": "https://x?token=abc"}],
        "NVDA",
    )
    assert len(kept) == 1
    assert "token" not in kept[0]["link"]
    assert scrub("持仓：Bearer abc failed", ["abc"]) == "持仓：Bearer [redacted] failed"


def test_publish_failure_rewinds_success_and_refuses_main(tmp_path):
    built = build_reports(
        now=NOW,
        universe=_universe(),
        universe_errors=[],
        holdings=[{"symbol": "NVDA", "qty": 1, "sec_type": "STK"}],
        holdings_error="",
        bars={"NVDA": _bars(), "NOK": _bars(10)},
        bar_errors=[],
        news=[{"title": "Fed", "link": "https://example.com/f", "source": "Fed_press", "symbol": "", "published": ""}],
        news_errors=[],
        finnhub_configured=True,
        last_run=_prior(),
    )
    assert built["range_status"] == "ok"
    failed = mark_publish_failed(built, "https://x-access-token:ghp_secret@github.com/x rejected")
    body = failed["files"]["reports/2026-10-09/intraday-range.md"]
    assert body.startswith("# 发布失败")
    assert "ghp_secret" not in body
    saved = json.loads(failed["files"]["state/last_run.json"])
    assert saved["tasks"]["intraday_range"]["status"] == "failed"
    assert saved["intraday_range"] == "2026-10-05T08:54:44Z"
    with pytest.raises(RuntimeError):
        publish(NOW, tmp_path, branch="main")
