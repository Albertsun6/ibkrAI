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

def test_half_day_afternoon_candles_are_not_regular_hours():
    rows = merge_session_bars(
        smart_bars=[{"date": "2027-11-26", "time": t, "close": 101} for t in ("12:59", "13:00", "14:30")],
        overnight_bars=[],
    )
    assert [r["session"] for r in rows] == ["rth", "post", "post"]


def test_weekend_quote_does_not_carry_into_holiday_evening():
    from ibkr_engine.models import Quote
    from ibkr_engine.quote_display import apply_position_quote
    from ibkr_engine.watchlist_quote import decorate_watch_quote, equity_session

    now = moment("2027-01-18 18:10")
    sunday = moment("2027-01-17 22:30")
    assert us.equity_trade_date(now) == us.equity_trade_date(sunday)
    for stamp, expected in [(sunday, 100), (now, 105)]:
        view = dict(sec_type="STK", symbol="DEMO", qty=1, avg_cost=95, market_price=100, market_value=100)
        q = Quote("DEMO", 101, last=105, close=100, market_data_type=1, last_ts=int(stamp.timestamp()), ts=stamp)
        apply_position_quote(view, q, None, us.session_status(now), connected=True, nlv=1000, cache=None, now=now)
        assert view["market_value"] == expected
        watch = decorate_watch_quote(q, session=equity_session(now), connected=True, now=now)
        assert bool(watch["ext_text"]) == (stamp == now)
