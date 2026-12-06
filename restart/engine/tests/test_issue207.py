"""#207：详情栏第四列、台积电美元口径、行情线被挤掉、最后一行被状态栏挡住。"""

from __future__ import annotations

from pathlib import Path

from ibkr_engine.constants import IB_ERR_MAX_TICKERS
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.list_metrics import (
    align_fundamentals_usd,
    fundamentals_from_payload,
    parse_finnhub_extras,
)
from ibkr_engine.picks_market import lookup_marks, plan_picks_market_data

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"
CSS = (WEB / "static" / "desk.css").read_text(encoding="utf-8")
JS = (WEB / "static" / "desk.js").read_text(encoding="utf-8") + "\n" + (WEB / "static" / "desk-picks-data.js").read_text(encoding="utf-8")

TSM_METRIC = {
    "metric": {
        "52WeekHigh": 2590,
        "52WeekLow": 1355,
        "epsTTM": 87.38,
        "marketCapitalization": 67040000,
        "shareOutstanding": 25930,
        "peTTM": 28.4,
        "pbQuarterly": 9.1,
        "currentDividendYieldTTM": 1.17,
    }
}


def _block(selector: str) -> str:
    needle = selector + " {"
    assert needle in CSS, selector
    return CSS.split(needle, 1)[1].split("}", 1)[0]


def test_detail_fourth_column_scrolls_inside_the_panel():
    detail = _block(".detail")
    assert "min-width: 0" in detail
    assert "overflow: hidden" in detail
    assert "font-size" not in detail
    grid = _block(".qg-lb")
    assert "repeat(8, auto)" in grid
    assert "overflow-x: auto" in grid
    assert "max-width: 100%" in grid
    assert "font-size: var(--fs-detail)" in grid
    scroll = _block(".dscroll")
    assert "overflow-x: hidden" in scroll
    assert "overflow-y: auto" in scroll
    assert "--fs-detail: 12px" in (WEB / "static" / "desk-tokens.css").read_text(encoding="utf-8")


def test_list_name_is_not_ellipsized_by_the_change_and_last_row_clears_the_status_bar():
    name = _block('#desk-tbl th[data-k="name"],\n#desk-tbl td[data-k="name"]')
    assert "min-width: max-content" in name
    assert "text-overflow: clip" in name
    assert "text-overflow: ellipsis" not in name
    last = _block('#desk-tbl th[data-k="last"],\n#desk-tbl td[data-k="last"]')
    assert "min-width: 128px" in last
    assert "min-width:max-content" in JS
    assert "Math.max(w, 128)" in JS
    stage = _block(".desk-body .desk-stage")
    assert "overflow: hidden" in stage
    assert "min-height: 0" in stage
    center = _block(".center")
    assert "min-height: 0" in center
    assert "overflow: hidden" in center
    wrap = _block(".tablewrap")
    assert "min-height: 0" in wrap
    assert "overflow: auto" in wrap


def test_tsm_twd_levels_are_not_paired_with_the_usd_price():
    raw = parse_finnhub_extras(TSM_METRIC)
    assert raw["high52"] == 2590
    assert raw["eps"] == 87.38
    assert raw["mcap"] == 67040000 * 1_000_000
    aligned = align_fundamentals_usd(
        raw,
        456,
        bars=[{"high": 470.2, "low": 248.5, "close": 450}, {"high": 455, "low": 430, "close": 456}],
    )
    assert aligned["high52"] == 470.2
    assert aligned["low52"] == 248.5
    assert aligned["eps"] == 456 / 28.4
    assert aligned["mcap"] is None
    assert aligned["shares"] is None
    assert aligned["pe"] == 28.4
    assert aligned["eps"] != 87.38
    assert aligned["high52"] < 1000


def test_taiwan_profile_mapping_drops_local_currency_and_usd_profile_keeps_market_cap():
    tw = fundamentals_from_payload({**TSM_METRIC, "profile": {"ticker": "2330.TW", "currency": "TWD", "marketCapitalization": 67040000}})
    assert tw["high52"] is None
    assert tw["eps"] is None
    assert tw["mcap"] is None
    assert tw["listing_currency"] == "TWD"
    usd = fundamentals_from_payload(
        {
            **TSM_METRIC,
            "profile": {
                "ticker": "TSM",
                "currency": "USD",
                "exchange": "NYSE",
                "marketCapitalization": 1500000,
                "shareOutstanding": 5186,
            },
        }
    )
    assert usd["listing_currency"] == "USD"
    assert usd["mcap"] == 1500000 * 1_000_000
    assert usd["shares"] == 5186 * 1_000_000
    aligned = align_fundamentals_usd(usd, 456, bars=[{"high": 480, "low": 250, "close": 456}])
    assert aligned["mcap"] == 1500000 * 1_000_000
    assert aligned["high52"] == 480
    assert aligned["low52"] == 250
    assert aligned["eps"] == 456 / 28.4


def test_usd_names_keep_their_own_52_week_and_market_cap():
    payload = {
        "metric": {
            "52WeekHigh": 260,
            "52WeekLow": 164,
            "epsTTM": 6.42,
            "marketCapitalization": 3100000,
            "peTTM": 32,
        }
    }
    aligned = align_fundamentals_usd(parse_finnhub_extras(payload), 228)
    assert aligned["high52"] == 260
    assert aligned["low52"] == 164
    assert aligned["eps"] == 6.42
    assert aligned["mcap"] == 3100000 * 1_000_000


def test_brk_b_already_subscribed_as_brk_space_b_is_not_opened_again():
    plan = plan_picks_market_data(
        active=True,
        wanted=["BRK.B", "JPM"],
        already={"BRK B"},
        owned=set(),
        keep=set(),
        budget=40,
    )
    assert plan["subscribe"] == ["JPM"]
    assert "BRK.B" not in plan["subscribe"]
    assert "BRK.B" not in plan["deferred"]
    assert lookup_marks({"BRK B": {"_day": "2026-10-08", "overnight": 505.1}}, "BRK.B")["overnight"] == 505.1


def test_error_101_drops_the_picks_line_and_stops_opening_more(cfg):
    class RecordingSession:
        def __init__(self) -> None:
            self.calls: list[tuple[str, tuple]] = []

        def __getattr__(self, name: str):
            def _record(*args, **kwargs):
                self.calls.append((name, args))

            return _record

    sess = RecordingSession()
    broker = IbapiBroker(cfg, session=sess)
    broker._connected = True
    broker.set_desk_market_data(["BRK.B", "JPM"], active=True, indices=False)
    sent = [args for name, args in sess.calls if name == "reqMktData"]
    assert sent, "应该发出选股行情订阅"
    brk = next(args for args in sent if getattr(args[1], "symbol", "") == "BRK B")
    assert brk[1].symbol == "BRK B"
    assert brk[1].currency == "USD"
    req_id = brk[0]
    assert broker._req_symbols[req_id] == "BRK.B"
    assert broker.on_ib_error(req_id, IB_ERR_MAX_TICKERS, "Max number of tickers has been reached") is None
    assert req_id not in broker._req_symbols
    assert "BRK.B" not in broker._picks_owned
    assert broker._mkt_line_cap == len(broker._req_symbols)
    before = len([name for name, _ in sess.calls if name == "reqMktData"])
    broker.set_desk_market_data(["BRK.B", "JPM", "XOM"], active=True, indices=False)
    after = [args for name, args in sess.calls if name == "reqMktData"]
    assert len(after) == before
    assert all(getattr(args[1], "symbol", "") != "XOM" for args in after[before:])
