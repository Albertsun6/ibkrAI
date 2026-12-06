"""Yahoo 响应解析和主机切换。opener 是假的，不访问网络。"""

from __future__ import annotations

import json
import urllib.error
from datetime import timezone

import pytest

from routines.spcx_open_monitor.yahoo import YahooError, chart_url, fetch_chart, parse_chart


def _payload(timestamps, opens, highs, lows, closes, volumes):
    return {
        "chart": {
            "result": [
                {
                    "timestamp": timestamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": opens,
                                "high": highs,
                                "low": lows,
                                "close": closes,
                                "volume": volumes,
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


def test_parse_skips_null_prices_and_keeps_epoch_in_utc():
    payload = _payload(
        [1_700_000_000, 1_700_000_060, 1_700_000_120],
        [10, None, 12],
        [11, None, 13],
        [9, None, 11],
        [10.5, None, 12.5],
        [100, None, None],
    )
    bars = parse_chart(payload)
    assert len(bars) == 2
    assert bars[0].ts.tzinfo == timezone.utc
    assert bars[0].close == pytest.approx(10.5)
    assert bars[0].volume == 100
    assert bars[1].volume == 0
    assert bars[1].close == pytest.approx(12.5)


def test_parse_rejects_chart_error_and_empty_result():
    with pytest.raises(YahooError):
        parse_chart({"chart": {"result": None, "error": {"description": "bad"}}})
    with pytest.raises(YahooError):
        parse_chart({"chart": {"result": [], "error": None}})


def test_fetch_falls_over_to_the_second_host_and_requests_prepost():
    seen: list[str] = []

    class _Resp:
        def __init__(self, raw: bytes) -> None:
            self.raw = raw

        def read(self) -> bytes:
            return self.raw

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def opener(request, timeout=20):
        seen.append(request.full_url)
        assert timeout == 20
        if "query1" in request.full_url:
            raise urllib.error.URLError("down")
        body = _payload([1_700_000_000], [10], [11], [9], [10], [5])
        return _Resp(json.dumps(body).encode())

    bars, url = fetch_chart("SPCX", interval="1m", range_="1d", include_prepost=True, opener=opener)
    assert len(bars) == 1
    assert "query2.finance.yahoo.com" in url
    assert "includePrePost=true" in url
    assert seen[0].startswith("https://query1.finance.yahoo.com/")
    assert "interval=1m" in seen[0]


def test_chart_url_rejects_unknown_hosts():
    with pytest.raises(ValueError):
        chart_url("evil.example", "SPCX", "1m", "1d", True)
