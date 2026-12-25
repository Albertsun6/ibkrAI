"""选股、关注、持仓的日 K 回填。不连 Gateway。"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

from ibkr_engine.daily_backfill import collect_bar_symbols, symbols_missing_bars
from ibkr_engine.ib.detail_feed import DetailFeed, cache_dir_for, market_cache_file
from ibkr_engine.models import Position


def _bars(end: date) -> list[dict]:
    return [{"date": end.isoformat(), "close": 10.0}]


def test_collects_picks_watch_manual_and_stock_positions_once():
    picks = {
        "ok": True,
        "rows": [{"symbol": "AAPL"}, {"symbol": "BRK.B"}],
        "watchlist": [{"symbol": "NOK"}, {"symbol": "AAPL"}],
    }
    watch = [{"symbol": "MSFT"}, {"symbol": "NOK"}]
    manual = [{"symbol": "COP", "group": "能源"}]
    positions = [
        Position("TSLA", 1, qty=1, sec_type="STK"),
        Position("AAPL", 2, qty=-1, sec_type="OPT"),
        Position("ES", 3, qty=1, sec_type="FUT"),
    ]
    assert collect_bar_symbols(picks, watch, positions, manual) == [
        "AAPL",
        "BRK.B",
        "NOK",
        "COP",
        "MSFT",
        "TSLA",
    ]


def test_missing_bars_skips_a_cache_that_reaches_the_previous_session(tmp_path):
    as_of = date(2026, 10, 7)
    cache = cache_dir_for(tmp_path)
    cache.mkdir()
    market_cache_file(cache, "AAPL").write_text(
        json.dumps({"bars": _bars(date(2026, 10, 6))}),
        encoding="utf-8",
    )
    market_cache_file(cache, "MSFT").write_text(
        json.dumps({"bars": _bars(date(2026, 10, 2))}),
        encoding="utf-8",
    )
    assert symbols_missing_bars(tmp_path, ["AAPL", "MSFT", "TSLA"], as_of) == ["MSFT", "TSLA"]


class _Rec:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.req = 7000

    def send(self, method, *args, now=None):
        self.calls.append((method, args))
        return True

    def next_req(self):
        self.req += 1
        return self.req

    def contract(self, symbol, con_id):
        return SimpleNamespace(symbol=symbol, conId=con_id)

    def names(self):
        return [c[0] for c in self.calls]


def _wall(day: date) -> float:
    return datetime(day.year, day.month, day.day, 20, tzinfo=timezone.utc).timestamp()


def test_backfill_requests_daily_bars_without_a_quote_line(tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.ib.detail_feed.HIST_MAX_IN_FLIGHT", 1)
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: _wall(date(2026, 10, 7)))
    feed.queue_daily_bars(["COP", "MPC", "COP"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    assert rec.names() == ["reqHistoricalData"]
    assert rec.calls[0][1][1].symbol == "COP"
    # 在途已满，下一拍不再发第二条。
    feed.pump(rec.send, rec.next_req, rec.contract, now=1.0)
    assert rec.names().count("reqHistoricalData") == 1
    assert "reqMktData" not in rec.names()


def test_backfill_skips_a_symbol_whose_disk_bars_already_cover(tmp_path):
    cache = cache_dir_for(tmp_path)
    cache.mkdir()
    market_cache_file(cache, "AAPL").write_text(
        json.dumps({"bars": _bars(date(2026, 10, 7)), "bars_at": 1.0}),
        encoding="utf-8",
    )
    rec = _Rec()
    feed = DetailFeed(cache, wall=lambda: _wall(date(2026, 10, 7)))
    feed.queue_daily_bars(["AAPL"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    assert rec.names() == []


def test_minute_backfill_is_one_request_per_beat_and_lands_on_disk(tmp_path):
    wall = [_wall(date(2026, 10, 7))]
    rec = _Rec()
    feed = DetailFeed(tmp_path, wall=lambda: wall[0])
    feed.queue_minute_bars(["TSLA", "AMD", "TSLA"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    assert rec.names() == ["reqHistoricalData"]  # 一拍一条，不订行情
    req, contract, *_rest = rec.calls[0][1]
    assert contract.symbol == "TSLA" and rec.calls[0][1][3:7] == ("1 W", "5 mins", "TRADES", 1)
    bar = SimpleNamespace(date="1791379800", open=1, high=2, low=1, close=2, volume=5, average=1.5)
    assert feed.on_hist_bar(req, bar) and feed.on_hist_end(req)
    saved = json.loads(market_cache_file(tmp_path, "TSLA").read_text(encoding="utf-8"))
    assert saved["extras"]["5 mins|1 W|1"]["bars"][0]["date"] == "2026-10-07"
    # TSLA 刚取过就不再要；下一拍轮到 AMD
    feed.queue_minute_bars(["TSLA"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=60.0)
    assert [c[1][1].symbol for c in rec.calls] == ["TSLA", "AMD"]
    # 6 小时后还缺才会再取
    wall[0] += 7 * 3600
    feed.queue_minute_bars(["TSLA"])
    feed.pump(rec.send, rec.next_req, rec.contract, now=30000.0)
    assert [c[1][1].symbol for c in rec.calls if c[0] == "reqHistoricalData"][-1] == "TSLA"
