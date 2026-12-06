from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from html import unescape

import feedparser
import httpx

from fengge.config import AppConfig
from fengge.db import dumps, session
from fengge.ibkr_client import IBKRClient
from fengge.models import Holding, NewsItem, Quote
from fengge.timeutil import briefing_label

TICKER_RE = re.compile(r"\b([A-Z]{1,5})(?:\b|[:.])")


def _hash_item(source: str, title: str, url: str) -> str:
    basis = f"{source}|{title.strip().lower()}|{url.strip()}"
    return hashlib.sha256(basis.encode()).hexdigest()


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


def fetch_rss(cfg: AppConfig) -> list[NewsItem]:
    items: list[NewsItem] = []
    headers = {"User-Agent": cfg.user_agent}
    timeout = cfg.request_timeout_sec
    for feed in cfg.rss_feeds:
        url = feed.get("url")
        name = feed.get("name") or "RSS"
        if not url:
            continue
        try:
            resp = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except Exception:
            continue
        for entry in parsed.entries[:40]:
            title = _strip_html(getattr(entry, "title", "") or "")
            link = getattr(entry, "link", "") or ""
            summary = _strip_html(getattr(entry, "summary", "") or "")
            published = getattr(entry, "published", "") or getattr(entry, "updated", "") or ""
            if not title:
                continue
            items.append(
                NewsItem(
                    source=name,
                    title=title,
                    url=link,
                    published_at=str(published),
                    summary=summary[:1200],
                    content_hash=_hash_item(name, title, link),
                )
            )
    return items


def attach_symbols(items: list[NewsItem], universe: list[str]) -> list[NewsItem]:
    upper = {s.upper() for s in universe}
    for item in items:
        found = {m.group(1) for m in TICKER_RE.finditer(item.title + " " + item.summary)}
        extra = {sym for sym in upper if sym in found or sym in item.title.upper()}
        # Common words that look like tickers
        extra -= {"A", "I", "AI", "CEO", "US", "USD", "IPO", "ETF", "FED"}
        item.symbols = sorted(extra or (found & upper))
    return items


def score_item(
    item: NewsItem,
    holdings: list[Holding],
    tags: dict[str, str],
    quotes: dict[str, Quote],
    cfg: AppConfig,
) -> float:
    score = 0.0
    held = {h.symbol.upper(): h for h in holdings}
    for sym in item.symbols:
        if sym in held:
            score += 40
            tag = tags.get(sym) or held[sym].tag or "长期"
            if tag == "波段":
                score += 8
            else:
                score += 12
        elif sym in {s.upper() for s in cfg.watchlist}:
            score += 18
        if cfg.is_etf(sym):
            score += 6
        q = quotes.get(sym)
        if q and q.change_pct is not None:
            thresh = cfg.alert_etf_pct if cfg.is_etf(sym) else cfg.alert_stock_pct
            if abs(q.change_pct) >= thresh:
                score += 25
    text = (item.title + " " + item.summary).lower()
    for kw, pts in (
        ("earnings", 15),
        ("8-k", 18),
        ("guidance", 12),
        ("downgrade", 10),
        ("upgrade", 10),
        ("merger", 16),
        ("lawsuit", 12),
        ("sec", 8),
        ("cpi", 10),
        ("payroll", 10),
        ("fed", 8),
        ("财报", 15),
        ("评级", 10),
    ):
        if kw in text:
            score += pts
    item.score = score
    return score


def dedupe(items: list[NewsItem], existing_hashes: set[str]) -> list[NewsItem]:
    seen = set(existing_hashes)
    out: list[NewsItem] = []
    titles: set[str] = set()
    for item in items:
        key = item.content_hash or _hash_item(item.source, item.title, item.url)
        item.content_hash = key
        norm = re.sub(r"\W+", "", item.title.lower())
        if key in seen or norm in titles:
            continue
        seen.add(key)
        titles.add(norm)
        out.append(item)
    return out


def persist_news(sqlite_path, items: list[NewsItem]) -> list[NewsItem]:
    now = datetime.now(timezone.utc).isoformat()
    stored: list[NewsItem] = []
    with session(sqlite_path) as conn:
        for item in items:
            item.first_seen = now
            try:
                conn.execute(
                    """
                    INSERT INTO news_items (source, title, url, published_at, summary, content_hash, symbols, score, first_seen)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.source,
                        item.title,
                        item.url,
                        item.published_at,
                        item.summary,
                        item.content_hash,
                        dumps(item.symbols),
                        item.score,
                        now,
                    ),
                )
                stored.append(item)
            except Exception:
                continue
    return stored


def existing_hashes(sqlite_path) -> set[str]:
    with session(sqlite_path) as conn:
        rows = conn.execute("SELECT content_hash FROM news_items").fetchall()
    return {r["content_hash"] for r in rows}


def persist_holdings_quotes(sqlite_path, holdings: list[Holding], quotes: list[Quote]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with session(sqlite_path) as conn:
        for h in holdings:
            conn.execute(
                """
                INSERT INTO holdings (symbol, qty, avg_cost, sec_type, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET qty=excluded.qty, avg_cost=excluded.avg_cost,
                    sec_type=excluded.sec_type, updated_at=excluded.updated_at
                """,
                (h.symbol, h.qty, h.avg_cost, h.sec_type, now),
            )
        for q in quotes:
            conn.execute(
                """
                INSERT INTO quotes (symbol, last, prev_close, change_pct, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET last=excluded.last, prev_close=excluded.prev_close,
                    change_pct=excluded.change_pct, updated_at=excluded.updated_at
                """,
                (q.symbol, q.last, q.prev_close, q.change_pct, now),
            )


def collect(cfg: AppConfig, client: IBKRClient) -> dict:
    client.connect()
    try:
        holdings = client.positions()
        universe = sorted(
            {h.symbol.upper() for h in holdings}
            | {s.upper() for s in cfg.watchlist}
            | {s.upper() for s in cfg.whitelist}
        )
        quotes = client.quotes(universe)
        qmap = {q.symbol: q for q in quotes}
        news = client.news()
        rss = fetch_rss(cfg)
        merged = news + rss
        attach_symbols(merged, universe)
        hashes = existing_hashes(cfg.sqlite_path)
        unique = dedupe(merged, hashes)
        tags = {k.upper(): v for k, v in cfg.position_tags.items()}
        for h in holdings:
            if h.symbol.upper() not in tags:
                h.tag = "长期"
            else:
                h.tag = tags[h.symbol.upper()]
        for item in unique:
            score_item(item, holdings, tags, qmap, cfg)
        new_items = persist_news(cfg.sqlite_path, unique)
        persist_holdings_quotes(cfg.sqlite_path, holdings, quotes)
        alerts = [i for i in new_items if i.score >= 50]
        return {
            "holdings": holdings,
            "quotes": quotes,
            "news": new_items,
            "alerts": alerts,
            "universe": universe,
        }
    finally:
        client.disconnect()


def render_payload(kind: str, bundle: dict, cfg: AppConfig) -> str:
    tags = {k.upper(): v for k, v in cfg.position_tags.items()}
    lines = [
        f"简报类型：{briefing_label(kind)}（/{kind}）",
        f"交易模式：{'模拟' if cfg.is_paper() else '实盘'}",
        "",
        "## 持仓与标签",
    ]
    unlabeled = []
    for h in bundle["holdings"]:
        tag = tags.get(h.symbol.upper()) or "长期（未设置，先按长期）"
        if h.symbol.upper() not in tags:
            unlabeled.append(h.symbol)
        extra = ""
        if h.sec_type and h.sec_type != "STK":
            extra = f" {h.sec_type} {h.expiry or ''} {h.strike or ''}{h.right or ''}"
        lines.append(f"- {h.symbol} 数量 {h.qty} 成本 {h.avg_cost} 标签 {tag}{extra}")
    if unlabeled:
        lines.append("未打标签（请去设置页补上）：" + ", ".join(unlabeled))
    lines.append("")
    lines.append("## 行情")
    for q in bundle["quotes"]:
        ch = f"{q.change_pct:+.2f}%" if q.change_pct is not None else "n/a"
        lines.append(f"- {q.symbol} 最新 {q.last} 昨收 {q.prev_close} 涨跌 {ch}")
    lines.append("")
    lines.append("## 新闻（已去重，按分数）")
    news = sorted(bundle["news"], key=lambda n: n.score, reverse=True)
    if not news:
        lines.append("（本轮没有新新闻）")
    for item in news[:40]:
        lines.append(
            f"- [{item.score:.0f}] {item.source} | {item.title} | {','.join(item.symbols)} | {item.url}"
        )
        if item.summary:
            lines.append(f"  {item.summary[:280]}")
    lines.append("")
    lines.append(f"个股异动门槛 ±{cfg.alert_stock_pct}% ；ETF ±{cfg.alert_etf_pct}%")
    return "\n".join(lines)
