"""IBKR 美股时段边界。只跑本地时钟和静态脚本，无券商连接。"""

import json
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from ibkr_engine.clock import ET
from ibkr_engine import us_session as us
from ibkr_engine.session_bands import merge_session_bars


def moment(text):
    return datetime.fromisoformat(text).replace(tzinfo=ET)


@pytest.mark.parametrize("stamp,kind", [
    ("2026-12-31 19:59", "post"), ("2026-12-31 20:00", "holiday"),
    ("2026-12-31 21:00", "holiday"), ("2027-01-01 03:59", "holiday"),
    ("2027-01-01 19:59", "holiday"), ("2027-01-01 20:00", "weekend_24_7"),
    ("2027-01-01 22:59", "weekend_24_7"), ("2027-01-02 12:00", "weekend_24_7"),
    ("2027-01-03 20:59", "weekend_24_7"), ("2027-01-03 21:00", "overnight"),
    ("2027-01-04 03:59", "overnight"), ("2027-01-04 04:00", "pre"),
    ("2027-01-04 09:29", "pre"), ("2027-01-04 09:30", "rth"),
    ("2027-01-04 15:59", "rth"), ("2027-01-04 16:00", "post"),
    ("2027-01-04 20:00", "early"), ("2027-01-04 21:00", "overnight"),
    ("2027-01-17 22:00", "weekend_24_7"), ("2027-01-18 10:00", "holiday"),
    ("2029-07-03 22:00", "holiday"),
    ("2027-01-17 21:00", "weekend_24_7"), ("2027-01-18 03:59", "weekend_24_7"),
    ("2027-01-18 04:00", "holiday"), ("2027-01-18 17:59", "holiday"),
    ("2027-01-18 18:00", "early"), ("2027-01-18 21:00", "overnight"),
    ("2027-11-24 20:00", "holiday"), ("2027-11-25 17:59", "holiday"),
    ("2027-11-25 18:00", "early"), ("2027-11-25 21:00", "overnight"),
    ("2027-11-26 12:59", "rth"), ("2027-11-26 13:00", "post"),
    ("2027-11-26 16:59", "post"), ("2027-11-26 17:00", "early_close"),
    ("2027-11-26 20:00", "weekend_24_7"), ("2027-12-31 10:00", "rth"),
    ("2028-07-03 13:00", "post"), ("2028-07-03 20:00", "holiday"),
    ("2029-07-04 12:00", "holiday"), ("2029-12-24 17:00", "early_close"),
])
def test_market_hours(stamp, kind):
    s = us.session_status(moment(stamp))
    assert s["kind"] == kind
    assert s["ats_only"] == (kind in {"early", "weekend_24_7"})
    assert s["closed"] == (kind in {"holiday", "early_close"})


def test_long_weekend_and_trade_dates():
    for at, trade, closed in [
        ("2027-01-02 11:00", "2027-01-04", "2026-12-31"),
        ("2027-01-18 02:00", "2027-01-19", "2027-01-15"),
        ("2027-11-26 14:00", "2027-11-26", "2027-11-26"),
    ]:
        s = us.session_status(moment(at))
        assert (s["trade_date"], s["completed_rth_date"]) == (trade, closed)


def test_clock_does_not_expand_order_defaults():
    for at in ("2027-01-01 22:59", "2027-01-16 12:00", "2027-01-18 03:00",
               "2027-01-18 18:00", "2027-11-26 14:00"):
        assert not us.session_status(moment(at))["closed"]
        order = us.session_status(moment(at), for_orders=True)
        assert order["closed"] and not order["extended"] and not order["ats_only"]


def test_header_matches_server_even_when_snapshot_is_not_renewed():
    js = Path(us.__file__).parent / "web/static/desk-picks-data.js"
    probes = []
    for start, instants in [
        ("2027-01-01 10:00", ["2027-01-01 19:59", "2027-01-01 20:00", "2027-01-02 22:59"]),
        ("2027-01-17 15:00", ["2027-01-18 03:59", "2027-01-18 04:00", "2027-01-18 18:00"]),
        ("2027-11-26 11:00", ["2027-11-26 12:59", "2027-11-26 13:00", "2027-11-26 17:00"]),
        ("2027-03-14 00:00", ["2027-03-15T00:59Z", "2027-03-15T01:00Z"]),
        ("2027-11-07 00:00", ["2027-11-07T05:30Z", "2027-11-07T06:30Z", "2027-11-08T02:00Z"]),
    ]:
        snap = us.session_snapshot(moment(start))
        for at in instants:
            t = datetime.fromisoformat(at) if at.endswith("Z") else moment(at)
            s = us.session_status(t)
            probes.append([snap, t.isoformat(), "停盘" if s["closed"] else s["label"]])
    code = """
global.window={}; require(process.argv[1]);
const attrs={}, box={setAttribute:(k,v)=>attrs[k]=v,getAttribute:k=>attrs[k]};
global.document={getElementById:()=>box};
for (const [snap,at,label] of JSON.parse(require('fs').readFileSync(0,'utf8'))) {
  window.DeskPicksData.syncSessionPill(snap);
  const pill=window.DeskPicksData.resolveUsSession(new Date(at),box);
  require('assert').strictEqual(pill.text,label,at);
}
"""
    subprocess.run(["node", "-e", code, str(js)], input=json.dumps(probes), text=True, check=True)

def test_half_day_and_holiday_candles_respect_evening_closure():
    from ibkr_engine.session_bands import extended_last

    rows = merge_session_bars(
        smart_bars=[{"date": "2027-11-26", "time": t, "close": 101}
                    for t in ("12:59", "13:00", "14:30", "16:59", "17:00", "19:59", "20:00")],
        overnight_bars=[],
    )
    assert [r["session"] for r in rows] == ["rth", "post", "post", "post", "closed", "closed", "overnight"]
    assert rows[4]["session_zh"] == "停盘" and rows[-1]["session_zh"] == "24/7·周末"
    assert extended_last(rows[:-1])["time"] == "16:59"
    holiday = merge_session_bars(
        smart_bars=[{"date": d, "time": t, "close": px} for d, t, px in (
            ("2027-11-24", "19:59", 99), ("2027-11-24", "20:00", 150),
            ("2027-11-25", "17:59", 160), ("2027-11-25", "18:00", 102))],
        overnight_bars=[],
    )
    assert [r["session"] for r in holiday] == ["post", "closed", "closed", "overnight"]
    assert [r["session_zh"] for r in holiday] == ["盘后", "停盘", "停盘", "24/7·夜盘"]
    assert extended_last(holiday[1:3])["last"] is None
    assert extended_last(holiday[:-1])["last"] == 99
    assert extended_last(holiday)["last"] == 102


def test_explicit_contract_hours_override_clock_only_inside_window():
    from ibkr_engine.session_bands import extended_last

    rows = merge_session_bars(
        smart_bars=[{"date": "2027-11-26", "time": t, "close": px}
                    for t, px in (("17:00", 102), ("17:01", 110))],
        overnight_bars=[],
        windows=[(moment("2027-11-26 17:00"), moment("2027-11-26 17:01"))],
    )
    assert [r["session"] for r in rows] == ["overnight", "closed"]
    assert extended_last(rows)["last"] == 102


@pytest.mark.parametrize("at", ["18:10", "21:10"])
def test_weekend_quote_does_not_carry_into_holiday_evening(at):
    from ibkr_engine.models import Quote
    from ibkr_engine.quote_display import apply_position_quote
    from ibkr_engine.watchlist_quote import decorate_watch_quote, equity_session

    now = moment("2027-01-18 " + at)
    sunday = moment("2027-01-17 22:30")
    assert us.equity_trade_date(now) == us.equity_trade_date(sunday)
    for stamp, expected in [(sunday, 100), (now, 105)]:
        view = dict(sec_type="STK", symbol="DEMO", qty=1, avg_cost=95, market_price=100, market_value=100)
        q = Quote("DEMO", 101, last=105, close=100, market_data_type=1, last_ts=int(stamp.timestamp()), ts=stamp)
        apply_position_quote(view, q, None, us.session_status(now), connected=True, nlv=1000, cache=None, now=now)
        assert view["market_value"] == expected
        watch = decorate_watch_quote(q, session=equity_session(now), connected=True, now=now)
        assert bool(watch["ext_text"]) == (stamp == now)


@pytest.mark.parametrize("slot,verified", [(True, False), (False, True), (True, True)])
@pytest.mark.parametrize("hour", ["18", "21"])
def test_picks_rejects_prior_weekend_even_if_same_trade_date(slot, verified, hour):
    from ibkr_engine.picks_market import display_quote

    session = us.session_status(moment(f"2027-01-18 {hour}:10"))
    day = session["trade_date"]
    for stamp, current in [("2027-01-17 22:30", False), (f"2027-01-18 {hour}:09", True)]:
        ts = int(moment(stamp).timestamp())
        marks, detail = {"_day": day}, {"_day": day}
        if slot:
            marks["overnight"] = 105
            detail["slots"] = {"overnight": (105, ts)}
        if verified:
            detail["last_verified"] = dict(price=105, day=day, ts=ts, kind="early", md_type=1)
        row = display_quote(symbol="DEMO", quote=None, overnight=None, session=session, marks=marks,
                            marks_detail=detail, bar_close=None, day=day)
        assert (row["last"] == 105) == current
        if not current:
            assert not row["night"] and not row["last_ts"]


def test_late_weekend_print_does_not_refresh_old_book_or_missing_close():
    from ibkr_engine.models import Quote
    from ibkr_engine.quote_display import apply_position_quote
    from ibkr_engine.watchlist_quote import decorate_watch_quote, equity_session

    now = moment("2027-01-18 18:10")
    sunday = int(moment("2027-01-17 22:30").timestamp())
    q = Quote("DEMO", 101, last=105, last_ts=sunday, bid=109, ask=111, ts=now)
    view = dict(sec_type="STK", symbol="DEMO", qty=1, avg_cost=95, market_price=100, market_value=100)
    apply_position_quote(view, q, None, us.session_status(now), connected=True, nlv=1000, cache=None, now=now)
    assert view["market_value"] == 100
    watch = decorate_watch_quote(q, session=equity_session(now), connected=True, now=now)
    assert (watch["last_num"], watch["source"], watch["stale"]) == (None, "none", True)


def test_ats_mid_needs_two_recent_live_sides_in_same_session(tmp_path, monkeypatch):
    from ibkr_engine.config import load_config
    from ibkr_engine.constants import TICK_ASK, TICK_BID, TICK_LAST, TICK_LAST_TIMESTAMP
    from ibkr_engine.ib import ibapi_portfolio
    from ibkr_engine.ib.ibapi_session import IbapiBroker
    from ibkr_engine.quote_display import night_prices

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(ibapi_portfolio, "datetime", Clock)
    broker = IbapiBroker(load_config(data_dir=tmp_path, load_dotenv=False))
    broker._req_symbols[201] = "DEMO"
    broker._md_by_req[201] = 1

    def prices():
        return night_prices(broker._quotes["DEMO"], "early", now)

    now = moment("2027-01-18 17:59")
    broker._on_tick(201, TICK_BID, 100)
    now = moment("2027-01-18 18:01")
    broker._on_tick(201, TICK_ASK, 102)
    assert prices() == (0, 0)
    broker._on_tick(201, TICK_BID, 100)
    assert prices() == (0, 101)
    now = moment("2027-01-18 18:07")
    broker._on_tick(201, TICK_ASK, 104)
    broker._on_tick(201, TICK_LAST, 105)
    broker._on_tick_string(201, TICK_LAST_TIMESTAMP, str(int(moment("2027-01-17 22:30").timestamp())))
    assert prices() == (0, 0)
    broker._on_tick(201, TICK_BID, 100)
    assert prices() == (0, 102)
