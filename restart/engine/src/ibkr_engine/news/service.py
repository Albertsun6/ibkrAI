"""合并、匹配、分析，带几分钟内存缓存。"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.news.analyze import build_analyzer
from ibkr_engine.news.fetch import SourceReport, default_fetch
from ibkr_engine.news.items import NewsItem, compute_item_key, merge_news
from ibkr_engine.news.match import UniverseName, build_universe, match_items
from ibkr_engine.news.push import format_news_push, write_news_push_cache
from ibkr_engine.news.translate import NewsTranslator

log = logging.getLogger("ibkr_engine.news")

CACHE_TTL_SEC = 180
FEED_CACHE_FILE = "news_feed_cache.json"
_CON_ID_CACHE: dict[tuple[str, str], tuple[int, int, int]] = {}  # (dir, sym) -> (mtime_ns, size, con_id)
_CON_ID_CACHE_LOCK = threading.Lock()


def _cached_market_con_id(data_dir: Path | str | None, symbol: str) -> int:
    if not data_dir or not symbol:
        return 0
    sym = symbol.upper()
    if not sym.replace(".", "").replace("-", "").isalnum():
        return 0
    key = (str(data_dir), sym)
    path = Path(data_dir) / "market_cache" / f"{sym}.json"
    try:
        st = path.stat()
    except OSError:
        with _CON_ID_CACHE_LOCK:
            _CON_ID_CACHE.pop(key, None)
        return 0
    sig = (st.st_mtime_ns, st.st_size)
    with _CON_ID_CACHE_LOCK:
        hit = _CON_ID_CACHE.get(key)
    if hit is not None and hit[:2] == sig:
        return hit[2]
    cid = 0
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        cid = int(((raw.get("contract") or {}) if isinstance(raw, dict) else {}).get("con_id") or 0)
    except (OSError, ValueError, TypeError):
        cid = 0
    with _CON_ID_CACHE_LOCK:
        if cid > 0:
            _CON_ID_CACHE[key] = (sig[0], sig[1], cid)
        else:
            _CON_ID_CACHE.pop(key, None)
    return cid if cid > 0 else 0


def universe_from_engine(engine) -> list[UniverseName]:
    from ibkr_engine.stock_picks import load_stock_picks

    snap = engine.snapshot()
    positions = list(snap.get("positions") or [])
    open_orders = list(snap.get("open_orders") or [])
    watch = list((snap.get("watchlist") or {}).get("rows") or [])
    picks_doc = load_stock_picks(engine.cfg.stock_picks_path)
    picks = list(picks_doc.get("rows") or []) if picks_doc.get("ok") else []
    return build_universe(positions, watch, picks, open_orders=open_orders)


def stocks_from_engine(engine) -> list[tuple[str, int]]:
    """按股票查新闻用的 [(代码, 正股合约号)]：持仓、挂单在前，自选在后；期权或缺 con_id 时回退读取 market_cache。"""
    snap = engine.snapshot()
    held = list(snap.get("positions") or []) + list(snap.get("open_orders") or [])
    rows = held + list((snap.get("watchlist") or {}).get("rows") or [])
    ids: dict[str, int] = {}
    ordered_syms: list[str] = []
    seen_syms: set[str] = set()
    for row in rows:
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        if sym not in seen_syms:
            seen_syms.add(sym)
            ordered_syms.append(sym)
        if str(row.get("sec_type") or "").upper() == "STK" and int(row.get("con_id") or 0) > 0:
            ids.setdefault(sym, int(row["con_id"]))
    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    result: list[tuple[str, int]] = []
    for sym in ordered_syms:
        cid = ids.get(sym) or _cached_market_con_id(data_dir, sym)
        if cid > 0:
            result.append((sym, cid))
    return result


def _clone(item: NewsItem) -> NewsItem:
    return NewsItem(
        title=item.title,
        source=item.source,
        published_at=item.published_at,
        summary=item.summary,
        url=item.url,
        title_zh=item.title_zh,
        summary_zh=item.summary_zh,
        content=item.content,
        content_zh=item.content_zh,
        source_tier=item.source_tier,
        article_id=item.article_id,
        provider_code=item.provider_code,
    )


class NewsService:
    def __init__(self, data_dir: Path | str, fetcher=None, analyzer=None, translator=None, ttl_sec: int = CACHE_TTL_SEC) -> None:
        self.data_dir = Path(data_dir)
        self._uses_default_fetcher = fetcher is None
        self.fetcher = fetcher or default_fetch
        self.analyzer = analyzer or build_analyzer(self.data_dir)
        self.translator = translator if translator is not None else NewsTranslator(self.data_dir)
        self.ttl_sec = ttl_sec
        self._lock = threading.Lock()
        self._bg_refreshing = False
        self._cache_key: tuple | None = None
        self._cache_at = 0.0
        self._cache_items: list[NewsItem] = []
        self._cache_sources: list[SourceReport] = []
        self._cache_fetched_at = ""
        self._load_disk_cache()

    def _can_use_disk_cache(self) -> bool:
        return self._uses_default_fetcher and not (os.environ.get("IBKR_ENGINE_NEWS_FIXTURE") or "").strip()

    def _load_disk_cache(self) -> None:
        if not self._can_use_disk_cache():
            return
        path = self.data_dir / FEED_CACHE_FILE
        if not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        fetched_at = str(raw.get("fetched_at") or "")
        raw_items = raw.get("items")
        raw_sources = raw.get("sources")
        if not fetched_at or not isinstance(raw_items, list):
            return
        items = [
            NewsItem(
                title=str(it.get("title") or ""),
                source=str(it.get("source") or ""),
                published_at=str(it.get("published_at") or ""),
                summary=str(it.get("summary") or ""),
                url=str(it.get("url") or ""),
                title_zh=str(it.get("title_zh") or ""),
                summary_zh=str(it.get("summary_zh") or ""),
            )
            for it in raw_items
            if isinstance(it, dict) and str(it.get("title") or "").strip()
        ]
        sources = [
            SourceReport(
                id=str(s.get("id") or ""),
                name=str(s.get("name") or ""),
                ok=bool(s.get("ok")),
                status=str(s.get("status") or ""),
                count=int(s.get("count") or 0),
                error=str(s.get("error") or ""),
            )
            for s in (raw_sources or [])
            if isinstance(s, dict)
        ]
        if items:
            self._cache_items = items
            self._cache_sources = sources
            self._cache_fetched_at = fetched_at
            self._cache_key = tuple(str(x) for x in (raw.get("key") or []))
            self._cache_at = 0.0

    def _save_disk_cache(self, key: tuple, items: list[NewsItem], sources: list[SourceReport], fetched_at: str) -> None:
        if not self._can_use_disk_cache() or not items:
            return
        try:
            atomic_write_json(
                self.data_dir / FEED_CACHE_FILE,
                {
                    "fetched_at": fetched_at,
                    "key": list(key),
                    "items": [
                        {
                            "title": it.title,
                            "source": it.source,
                            "published_at": it.published_at,
                            "summary": it.summary,
                            "url": it.url,
                            "title_zh": it.title_zh,
                            "summary_zh": it.summary_zh,
                        }
                        for it in items
                    ],
                    "sources": [s.public() for s in sources],
                },
            )
        except Exception:
            log.debug("新闻磁盘缓存写入失败", exc_info=True)

    def find_item(self, key: str) -> NewsItem | None:
        needle = str(key or "").strip()
        if not needle:
            return None
        with self._lock:
            for it in self._cache_items:
                if compute_item_key(it) == needle:
                    return it
        return None

    def clear_memory(self) -> None:
        """退出登录时丢掉新闻缓存。下次打开再取。"""
        with self._lock:
            self._cache_key = None
            self._cache_at = 0.0
            self._cache_items = []
            self._cache_sources = []
            self._cache_fetched_at = ""

    def feed(self, engine, *, force: bool = False) -> dict:
        monitor = getattr(engine, "news_monitor", None)
        if monitor is not None and self._uses_default_fetcher and not (os.environ.get("IBKR_ENGINE_NEWS_FIXTURE") or "").strip():
            if force:
                return monitor.step_once()
            cur = monitor.feed_payload()
            if cur.get("fetched_at"):
                return cur
        try:
            universe = universe_from_engine(engine)
        except Exception:
            log.exception("新闻名单读取失败")
            universe = []
        items, sources, fetched_at, cached = self._get_or_fetch(universe, force=force)
        clones = [_clone(item) for item in items]
        match_items(clones, universe)
        self.analyzer.annotate(clones)
        public = [item.public() for item in clones]
        sources_pub = [row.public() for row in sources]
        attempted = [row for row in sources if row.status != "skipped"]
        ok = bool(public) or any(row.ok for row in attempted)
        error = "" if ok else "新闻源没有返回"
        paid_ok = [r for r in sources_pub if r.get("ok") and r.get("tier") == "paid"]
        free_ok = [r for r in sources_pub if r.get("ok") and r.get("tier") != "paid"]
        active_tier = "paid" if paid_ok else "free"
        channel_status = {
            "active_tier": active_tier,
            "active_tier_zh": "付费实时" if active_tier == "paid" else "免费实时",
            "active_sources": [r["name"] for r in (paid_ok if paid_ok else free_ok)],
            "paid_active_count": len(paid_ok),
            "free_active_count": len(free_ok),
            "today_s_count": sum(1 for it in public if isinstance(it.get("analysis"), dict) and it["analysis"].get("severity_tier") == "S"),
            "position_hit_count": sum(1 for it in public if ("position" in (it.get("buckets") or []) or "open_order" in (it.get("buckets") or []))),
            "folded_count": 0,
            "sources": sources_pub,
        }
        payload = {
            "ok": ok,
            "error": error,
            "fetched_at": fetched_at,
            "cached": cached,
            "ttl_sec": self.ttl_sec,
            "analyzer": getattr(self.analyzer, "name", ""),
            "items": public,
            "sources": sources_pub,
            "channel_status": channel_status,
        }
        write_news_push_cache(self.data_dir, format_news_push(public, fetched_at=fetched_at))
        return payload

    def push(self, engine, *, force: bool = False) -> dict:
        data = self.feed(engine, force=force)
        body = format_news_push(data.get("items") or [], fetched_at=str(data.get("fetched_at") or ""))
        body["ok"] = bool(data.get("ok"))
        if not data.get("ok"):
            body["error"] = data.get("error") or ""
        return body

    def _fetch_and_store(self, universe: list[UniverseName], key: tuple) -> tuple[list[NewsItem], list[SourceReport], str]:
        try:
            fetched = self.fetcher(universe)
        except Exception:
            log.exception("新闻拉取失败")
            fetched = ([], [SourceReport("fetch", "fetch", False, "error", error="新闻源没有返回")])
        raw_items, reports = fetched
        merged = merge_news(list(raw_items))
        self.translator.apply(merged)
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            self._cache_key = key
            self._cache_at = time.monotonic()
            self._cache_items = merged
            self._cache_sources = list(reports)
            self._cache_fetched_at = fetched_at
        self._save_disk_cache(key, merged, list(reports), fetched_at)
        return merged, list(reports), fetched_at

    def _trigger_bg_refresh(self, universe: list[UniverseName], key: tuple) -> None:
        with self._lock:
            if self._bg_refreshing:
                return
            self._bg_refreshing = True

        def _worker() -> None:
            try:
                self._fetch_and_store(universe, key)
            except Exception:
                log.debug("后台刷新新闻失败", exc_info=True)
            finally:
                with self._lock:
                    self._bg_refreshing = False

        threading.Thread(target=_worker, name="news-swr", daemon=True).start()

    def _get_or_fetch(
        self, universe: list[UniverseName], *, force: bool
    ) -> tuple[list[NewsItem], list[SourceReport], str, bool]:
        key = tuple(entry.symbol for entry in universe if entry.buckets & {"position", "watch"})
        with self._lock:
            has_cache = bool(self._cache_fetched_at and self._cache_items)
            fresh = (
                not force
                and bool(self._cache_fetched_at)
                and self._cache_key == key
                and self._cache_at > 0.0
                and (time.monotonic() - self._cache_at) < self.ttl_sec
            )
            if fresh:
                return list(self._cache_items), list(self._cache_sources), self._cache_fetched_at, True
            if not force and has_cache and self._can_use_disk_cache():
                stale_items = list(self._cache_items)
                stale_sources = list(self._cache_sources)
                stale_at = self._cache_fetched_at
            else:
                stale_items = []
                stale_sources = []
                stale_at = ""
        if stale_at:
            self._trigger_bg_refresh(universe, key)
            return stale_items, stale_sources, stale_at, True
        merged, reports, fetched_at = self._fetch_and_store(universe, key)
        return merged, reports, fetched_at, False
