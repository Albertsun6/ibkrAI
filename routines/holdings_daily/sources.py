"""持仓、Yahoo 日 K、公开 RSS、可选 Finnhub。解析和下载分开，测试不走网络。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date

from routines.holdings_daily.universe import yahoo_symbol
from routines.spcx_open_monitor.bars import Bar
from routines.spcx_open_monitor.yahoo import YahooError, fetch_chart

USER_AGENT = "ibkrAI-holdings-daily/1.0 (read-only; research)"
FEEDS = (
    ("CNBC_top", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("CNBC_economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("CNBC_markets", "https://www.cnbc.com/id/15839135/device/rss/rss.html"),
    ("CNBC_tech", "https://www.cnbc.com/id/19854910/device/rss/rss.html"),
    ("Fed_press", "https://www.federalreserve.gov/feeds/press_all.xml"),
)


def scrub(text: str, secrets: list[str]) -> str:
    cleaned = text or ""
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[redacted]")
    return cleaned


def positions_url(base: str) -> str:
    text = (base or "").strip().rstrip("/")
    if not text:
        return ""
    if text.endswith("/positions"):
        return text
    if text.endswith("/assistant/v1"):
        return text + "/positions"
    return text + "/assistant/v1/positions"


def parse_positions(payload: object) -> list[dict]:
    if not isinstance(payload, dict):
        raise ValueError("持仓响应不是 JSON 对象")
    if payload.get("ok") is False:
        raise ValueError(str(payload.get("error") or "持仓接口返回 ok=false"))
    rows = payload.get("positions")
    if not isinstance(rows, list):
        raise ValueError("持仓响应没有 positions 数组")
    out: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        try:
            qty = float(row.get("qty") or 0)
        except (TypeError, ValueError):
            qty = 0.0
        out.append(
            {
                "symbol": symbol,
                "qty": qty,
                "sec_type": str(row.get("sec_type") or row.get("secType") or "STK").upper(),
                "expiry": str(row.get("expiry") or ""),
                "strike": row.get("strike"),
                "right": str(row.get("right") or ""),
                "multiplier": row.get("multiplier"),
            }
        )
    return out


def fetch_positions(base: str, token: str, *, timeout: float = 8.0, opener=None) -> tuple[list[dict], str]:
    """返回 (持仓, 错误)。错误为空表示读到了。没配地址时错误说明缺配置。"""
    url = positions_url(base)
    if not url:
        return [], "持仓：未配置 IBKR_ENGINE_ASSISTANT_URL，本运行读不到合天持仓"
    open_url = opener or urllib.request.urlopen
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with open_url(request, timeout=timeout) as response:
            raw = response.read()
        payload = json.loads(raw.decode("utf-8"))
        return parse_positions(payload), ""
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError) as exc:
        return [], "持仓：" + scrub(str(exc), [token, url])


def fetch_daily(symbol: str, *, opener=None, timeout: float = 15.0) -> tuple[list[Bar], str]:
    yahoo = yahoo_symbol(symbol)
    try:
        bars, _url = fetch_chart(
            yahoo,
            interval="1d",
            range_="3mo",
            include_prepost=False,
            timeout=timeout,
            opener=opener,
        )
        return bars, ""
    except (YahooError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return [], f"Yahoo 日 K {symbol}（{yahoo}）：{exc}"


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def _child_text(node: ET.Element, name: str) -> str:
    for child in list(node):
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return ""


def _link_href(node: ET.Element) -> str:
    for child in list(node):
        if _local(child.tag) != "link":
            continue
        href = child.attrib.get("href") or ""
        if href:
            return href.strip()
        if child.text:
            return child.text.strip()
    return ""


def parse_feed(raw: bytes, source: str) -> list[dict]:
    root = ET.fromstring(raw)
    items: list[dict] = []
    for node in root.iter():
        if _local(node.tag) not in {"item", "entry"}:
            continue
        title = _child_text(node, "title")
        if not title:
            continue
        items.append(
            {
                "title": title,
                "link": _child_text(node, "link") or _link_href(node),
                "published": _child_text(node, "pubDate") or _child_text(node, "published") or _child_text(node, "updated"),
                "source": source,
                "symbol": "",
            }
        )
        if len(items) >= 30:
            break
    return items


def fetch_feeds(*, timeout: float = 12.0, opener=None) -> tuple[list[dict], list[str]]:
    open_url = opener or urllib.request.urlopen
    items: list[dict] = []
    errors: list[str] = []
    for name, url in FEEDS:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with open_url(request, timeout=timeout) as response:
                raw = response.read()
            items.extend(parse_feed(raw, name))
        except (ET.ParseError, urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            errors.append(f"{name}：{exc}")
    return items, errors


def parse_finnhub(payload: object, symbol: str) -> list[dict]:
    if isinstance(payload, dict):
        raise ValueError(str(payload.get("error") or "Finnhub 响应不是新闻数组"))
    if not isinstance(payload, list):
        raise ValueError("Finnhub 响应不是新闻数组")
    out: list[dict] = []
    for row in payload[:20]:
        if not isinstance(row, dict):
            continue
        title = str(row.get("headline") or "").strip()
        link = str(row.get("url") or "").strip()
        if not title or "token=" in link.lower():
            continue
        out.append(
            {
                "title": title,
                "link": link,
                "published": str(row.get("datetime") or ""),
                "source": "Finnhub",
                "symbol": symbol,
            }
        )
    return out


def fetch_finnhub(
    symbols: list[str],
    token: str,
    *,
    start: date,
    end: date,
    timeout: float = 8.0,
    opener=None,
    limit: int = 40,
) -> tuple[list[dict], list[str]]:
    if not token:
        return [], []
    open_url = opener or urllib.request.urlopen
    start_text = start.isoformat()
    end_text = end.isoformat()
    items: list[dict] = []
    errors: list[str] = []
    for symbol in symbols[:limit]:
        query = urllib.parse.urlencode(
            {"symbol": yahoo_symbol(symbol).replace("-", "."), "from": start_text, "to": end_text, "token": token}
        )
        url = f"https://finnhub.io/api/v1/company-news?{query}"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with open_url(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            items.extend(parse_finnhub(payload, symbol))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError) as exc:
            errors.append(f"Finnhub {symbol}：" + scrub(str(exc), [token]))
    return items, errors
