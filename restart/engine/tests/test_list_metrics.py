"""长桥七列：日 K 涨幅、名单行业、Finnhub 基本面缓存。不访问网络。"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.ib.detail_feed import cache_dir_for, market_cache_file
from ibkr_engine.list_metrics import (
    COLUMNS,
    build_metrics,
    cache_is_fresh,
    format_signed_pct,
    fundamentals_path,
    parse_finnhub_metric,
    period_returns,
    refresh_fundamentals,
    resolve_industry,
    subtract_months,
)
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import _picks_cell_map

ENGINE_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ENGINE_ROOT / "tests" / "fixtures" / "stock_picks_example.json"


def _bars(start: date, end: date, close: float = 100.0) -> list[dict]:
    rows = []
    day = start
    while day <= end:
        if day.weekday() < 5:
            rows.append({"date": day.isoformat(), "close": close})
        day += timedelta(days=1)
    return rows


def test_signed_percent_matches_demo_sign():
    assert format_signed_pct(1.2) == "+1.20%"
    assert format_signed_pct(-0.5) == "-0.50%"
    assert format_signed_pct(0) == "0.00%"
    assert format_signed_pct(None) == "--"


def test_five_and_ten_day_use_trading_sessions_before_the_price():
    as_of = date(2026, 10, 7)
    bars = _bars(date(2025, 1, 2), as_of, close=100)
    # 今天这根不进基准。现价 110，基准都是 100。
    bars[-1]["close"] = 108
    out = period_returns(bars, last=110, as_of=as_of)
    assert out["r5"] == 10
    assert out["r10"] == 10
    assert out["r6m"] == 10
    assert out["ytd"] == 10


def test_stale_bars_do_not_invent_a_recent_return():
    as_of = date(2026, 10, 7)
    # 最后一根停在 10-02，中间缺了 10-05、10-06。不能拿 10 月 2 日附近的收盘冒充 5 日涨幅。
    bars = _bars(date(2025, 1, 2), date(2026, 10, 2), close=100)
    out = period_returns(bars, last=150, as_of=as_of)
    assert out["r5"] is None
    assert out["r10"] is None
    assert out["r6m"] is None
    assert out["ytd"] is None


def test_previous_session_is_enough_when_today_bar_is_absent():
    as_of = date(2026, 10, 7)
    bars = _bars(date(2025, 1, 2), date(2026, 10, 6), close=100)
    out = period_returns(bars, last=110, as_of=as_of)
    assert out["r5"] == 10
    assert out["r10"] == 10
    assert out["ytd"] == 10


def test_short_history_is_missing():
    as_of = date(2026, 10, 7)
    bars = _bars(date(2026, 10, 1), as_of, close=50)
    out = period_returns(bars, last=55, as_of=as_of)
    assert out["r5"] is None
    assert out["r10"] is None
    assert out["r6m"] is None
    assert out["ytd"] is None


def test_half_year_needs_a_session_on_or_before_six_calendar_months():
    as_of = date(2026, 10, 7)
    assert subtract_months(as_of, 6) == date(2026, 4, 7)
    assert subtract_months(date(2026, 3, 31), 1) == date(2026, 2, 28)
    listed = _bars(date(2026, 8, 3), as_of, close=80)
    out = period_returns(listed, last=88, as_of=as_of)
    assert out["r5"] == 10
    assert out["r6m"] is None
    assert out["ytd"] is None


def test_without_a_live_price_the_last_bar_is_the_price():
    bars = [
        {"date": "2026-10-01", "close": 100},
        {"date": "2026-10-02", "close": 110},
    ]
    out = period_returns(bars)
    assert out["r5"] is None
    # 现价是 10-02 的 110，基准只有 10-01。
    assert out["r10"] is None


def test_parse_finnhub_metric_keys_and_rejects_nonsense():
    pb, dy = parse_finnhub_metric(
        {"metric": {"pbAnnual": 40, "pbQuarterly": 38.5, "currentDividendYieldTTM": 0.44}}
    )
    assert pb == 38.5
    assert dy == 0.44
    pb, dy = parse_finnhub_metric({"metric": {"dividendYieldIndicatedAnnual": 2.6}})
    assert pb is None and dy == 2.6
    pb, dy = parse_finnhub_metric({"metric": {"pbAnnual": -1, "currentDividendYieldTTM": 250}})
    assert pb is None and dy is None
    pb, dy = parse_finnhub_metric({"metric": {"currentDividendYieldTTM": 0}})
    assert dy == 0
    assert parse_finnhub_metric({"error": "no"}) == (None, None)


def test_industry_prefers_the_picks_file_then_the_contract():
    assert resolve_industry({"industry": "科技 / 半导体", "sector": "科技"}, {"industry": "Technology"}) == (
        "科技 / 半导体",
        "stock_picks",
    )
    assert resolve_industry({"industry": "", "sector": "银行"}, {}) == ("银行", "stock_picks")
    assert resolve_industry({}, {"industry": "Technology"}) == ("Technology", "ib_contract")
    assert resolve_industry({}, {}) == ("", "")


def test_refresh_keeps_prior_value_and_does_not_store_the_key(tmp_path):
    path = fundamentals_path(tmp_path)
    secret = "fh-test-key-should-not-land"

    def fetch(sym: str):
        if sym == "AAPL":
            return {"metric": {"pbQuarterly": 12.5, "currentDividendYieldTTM": 1.5}}
        raise RuntimeError(f"token={secret} failed for {sym}")

    now = datetime(2026, 10, 7, 15, tzinfo=timezone.utc)
    refresh_fundamentals(["AAPL", "MSFT"], path, fetch, now, gap_sec=0)
    text = path.read_text(encoding="utf-8")
    assert secret not in text
    stored = json.loads(text)["symbols"]
    assert stored["AAPL"]["pb"] == 12.5
    assert stored["MSFT"]["pb"] is None
    assert "token=***" in stored["MSFT"]["error"]

    def boom(sym: str):
        raise RuntimeError(f"token={secret} again")

    refresh_fundamentals(["AAPL"], path, boom, now, gap_sec=0)
    again = json.loads(path.read_text(encoding="utf-8"))["symbols"]["AAPL"]
    assert again["pb"] == 12.5
    assert secret not in path.read_text(encoding="utf-8")

    refresh_fundamentals(["AAPL"], path, lambda sym: {"metric": {}}, now, gap_sec=0)
    kept = json.loads(path.read_text(encoding="utf-8"))["symbols"]["AAPL"]
    assert kept["pb"] == 12.5 and kept["dy"] == 1.5


def test_cache_freshness_requires_every_symbol():
    now = datetime(2026, 10, 7, 15, tzinfo=timezone.utc)
    cached = {"fetched_at": "2026-10-07T14:00:00Z", "symbols": {"AAPL": {"pb": 1}}}
    assert cache_is_fresh(cached, ["AAPL"], now)
    assert not cache_is_fresh(cached, ["AAPL", "MSFT"], now)
    assert not cache_is_fresh({"fetched_at": "2026-10-01T14:00:00Z", "symbols": {"AAPL": {}}}, ["AAPL"], now)


def test_disk_cache_fills_returns_and_page_uses_dash(tmp_path):
    picks = load_stock_picks(EXAMPLE)
    cache = cache_dir_for(tmp_path)
    cache.mkdir()
    market_cache_file(cache, "AAPL").write_text(
        json.dumps(
            {
                "bars": _bars(date(2025, 1, 2), date(2026, 10, 2), close=100),
                "contract": {"industry": "Technology"},
            }
        ),
        encoding="utf-8",
    )
    fundamentals_path(tmp_path).write_text(
        json.dumps(
            {
                "fetched_at": "2026-10-03T12:00:00Z",
                "symbols": {"AAPL": {"pb": 45.2, "dy": 0.44, "error": ""}},
            }
        ),
        encoding="utf-8",
    )
    moment = datetime(2026, 10, 3, 16, 0, tzinfo=timezone.utc)
    body = build_metrics(picks, tmp_path, lasts={"AAPL": 110}, moment=moment, refresh=False)
    by_sym = {row["symbol"]: row for row in body["rows"]}
    assert [col["key"] for col in body["columns"]] == [col["key"] for col in COLUMNS]
    assert [col["width"] for col in body["columns"]] == [100, 180, 100, 100, 100, 120, 140]
    aapl = by_sym["AAPL"]
    assert aapl["pb"] == 45.2
    assert aapl["dy"] == 0.44
    assert aapl["r5"] == 10
    assert aapl["r6m"] == 10
    assert aapl["ytd"] == 10
    assert aapl["industry"] == "消费电子"
    assert aapl["sources"]["industry"] == "stock_picks"
    assert aapl["sources"]["price"] == "quote"
    assert by_sym["JPM"]["r5"] is None
    assert by_sym["JPM"]["pb"] is None
    cells = _picks_cell_map(next(row for row in picks["rows"] if row["symbol"] == "AAPL"))
    assert "+10.00%" in cells["r5"]
    assert "pnl-up" in cells["r5"]
    assert "45.20" in cells["pb"]
    assert "0.44%" in cells["dy"]
    assert "消费电子" in cells["industry"]
    jpm = _picks_cell_map(next(row for row in picks["rows"] if row["symbol"] == "JPM"))
    assert ">--<" in jpm["r5"] and ">--<" in jpm["pb"] and 'data-v=""' in jpm["r5"]


def test_extra_symbols_read_the_same_cache(tmp_path):
    picks = {"ok": True, "rows": [], "watchlist": []}
    cache = cache_dir_for(tmp_path)
    cache.mkdir()
    market_cache_file(cache, "TSLA").write_text(
        json.dumps({"bars": _bars(date(2025, 1, 2), date(2026, 10, 7), close=100), "contract": {}}),
        encoding="utf-8",
    )
    body = build_metrics(
        picks,
        tmp_path,
        lasts={"TSLA": 110},
        moment=datetime(2026, 10, 7, 20, tzinfo=timezone.utc),
        extra_symbols=["TSLA"],
    )
    row = body["rows"][0]
    assert row["symbol"] == "TSLA"
    assert row["r5"] == 10
    assert row["sources"]["r5"] == "market_cache"


def test_empty_industry_falls_back_to_ib_contract(tmp_path):
    picks = {
        "ok": True,
        "rows": [{"symbol": "XYZ", "industry": "", "sector": ""}],
        "watchlist": [],
    }
    cache = cache_dir_for(tmp_path)
    cache.mkdir()
    market_cache_file(cache, "XYZ").write_text(
        json.dumps({"bars": [], "contract": {"industry": "Banks"}}),
        encoding="utf-8",
    )
    body = build_metrics(picks, tmp_path, moment=datetime(2026, 10, 7, 15, tzinfo=timezone.utc))
    assert body["rows"][0]["industry"] == "Banks"
    assert body["rows"][0]["sources"]["industry"] == "ib_contract"
    assert body["rows"][0]["r5"] is None


def test_metrics_endpoint_open_without_login_and_reads_cache(engine):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE)
    cache = cache_dir_for(engine.cfg.data_dir)
    cache.mkdir()
    market_cache_file(cache, "AAPL").write_text(
        json.dumps({"bars": _bars(date(2025, 1, 2), date(2026, 10, 2), close=100), "contract": {}}),
        encoding="utf-8",
    )
    engine.start()
    client = TestClient(create_app(engine))
    opened = client.get("/api/picks/metrics")
    assert opened.status_code == 200
    body = opened.json()
    assert body["ok"] is True
    assert body["as_of"] == "2026-10-02"
    aapl = next(row for row in body["rows"] if row["symbol"] == "AAPL")
    # 假行情 AAPL last=190，基准收盘 100。
    assert aapl["r5"] == 90
    assert aapl["pb"] is None
    page = client.get("/picks").text
    table = page[page.index('id="picks-table"') : page.index("</table>", page.index('id="picks-table"'))]
    row = table[table.index('data-symbol="AAPL"') : table.index("</tr>", table.index('data-symbol="AAPL"'))]
    assert "+90.00%" in row
    assert "pnl-up" in row
    assert "消费电子" in row
    assert 'data-label="市净率"' in page
    assert 'data-label="所属行业"' in page
