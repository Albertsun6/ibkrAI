"""Yahoo chart v8。公开分钟线，不需要密钥。解析和下载分开，测试不走网络。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from routines.spcx_open_monitor.bars import Bar, sort_unique

HOSTS = ("query1.finance.yahoo.com", "query2.finance.yahoo.com")
USER_AGENT = "ibkrAI-spcx-open-monitor/1.0 (read-only)"
SOURCE_NAME = "YahooFinance_chart_v8"


class YahooError(Exception):
    pass


def chart_url(host: str, symbol: str, interval: str, range_: str, include_prepost: bool) -> str:
    if host not in HOSTS:
        raise ValueError(f"不接受的 Yahoo 主机：{host}")
    query = urllib.parse.urlencode(
        {
            "interval": interval,
            "range": range_,
            "includePrePost": "true" if include_prepost else "false",
        }
    )
    return f"https://{host}/v8/finance/chart/{urllib.parse.quote(symbol)}?{query}"


def parse_chart(payload: dict) -> list[Bar]:
    chart = payload.get("chart") if isinstance(payload, dict) else None
    if not isinstance(chart, dict):
        raise YahooError("Yahoo 响应没有 chart 对象")
    error = chart.get("error")
    if error:
        raise YahooError(f"Yahoo chart error: {error}")
    result = chart.get("result") or []
    if not result:
        raise YahooError("Yahoo chart result 为空")
    block = result[0]
    timestamps = block.get("timestamp") or []
    quotes = ((block.get("indicators") or {}).get("quote") or [{}])[0]
    opens = quotes.get("open") or []
    highs = quotes.get("high") or []
    lows = quotes.get("low") or []
    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []
    bars: list[Bar] = []
    for index, ts in enumerate(timestamps):
        if ts is None:
            continue
        try:
            open_ = opens[index]
            high = highs[index]
            low = lows[index]
            close = closes[index]
        except IndexError:
            continue
        if None in (open_, high, low, close):
            continue
        volume = 0.0
        if index < len(volumes) and volumes[index] is not None:
            volume = float(volumes[index])
        price = [float(open_), float(high), float(low), float(close)]
        if any(item <= 0 for item in price):
            continue
        bars.append(
            Bar(
                ts=datetime.fromtimestamp(int(ts), timezone.utc),
                open=price[0],
                high=price[1],
                low=price[2],
                close=price[3],
                volume=volume,
            )
        )
    return sort_unique(bars)


def _read(url: str, timeout: float, opener) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(request, timeout=timeout) as response:
        raw = response.read()
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise YahooError("Yahoo 响应不是 JSON 对象")
    return payload


def fetch_chart(
    symbol: str,
    *,
    interval: str,
    range_: str,
    include_prepost: bool,
    timeout: float = 20.0,
    opener=None,
) -> tuple[list[Bar], str]:
    """按 query1、query2 的顺序试。返回 K 线和实际打到的 URL（不含密钥，URL 里也没有密钥）。"""
    open_url = opener or urllib.request.urlopen
    errors: list[str] = []
    for host in HOSTS:
        url = chart_url(host, symbol, interval, range_, include_prepost)
        try:
            payload = _read(url, timeout, open_url)
            return parse_chart(payload), url
        except (YahooError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            errors.append(f"{host}: {exc}")
    detail = "; ".join(errors)[:500]
    raise YahooError(detail)


def fetch_minute_and_daily(symbol: str, *, opener=None, timeout: float = 20.0) -> tuple[list[Bar], list[Bar], list[str], list[str]]:
    """返回分钟线、日 K、失败清单、用到的 URL。失败的那一路是空列表，不抛出去。"""
    failed: list[str] = []
    urls: list[str] = []
    try:
        minute, url = fetch_chart(
            symbol,
            interval="1m",
            range_="1d",
            include_prepost=True,
            timeout=timeout,
            opener=opener,
        )
        urls.append(url)
    except YahooError as exc:
        minute = []
        failed.append(f"Yahoo chart v8 1m includePrePost=true: {exc}")
    try:
        daily, url = fetch_chart(
            symbol,
            interval="1d",
            range_="3mo",
            include_prepost=False,
            timeout=timeout,
            opener=opener,
        )
        urls.append(url)
    except YahooError as exc:
        daily = []
        failed.append(f"Yahoo chart v8 1d: {exc}")
    return minute, daily, failed, urls
