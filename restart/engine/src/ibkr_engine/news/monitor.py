"""常驻单写入者实时股市新闻监控与分级降噪引擎（ADR-0020）。

安全与架构约束：
1. 仅接收只读窄回调（get_readonly_universe / drain_ib_news / on_news_updated），不持有 Engine 或交易接口。
2. 状态与水位通过 atomic_write_json 独立持久化于 data_dir/news_alerts_state.json，零争抢交易 SQLite 写锁。
3. 启动静默建水位（Seed Baseline）防旧新闻轰炸；15 分钟事件指纹滑动窗口防刷屏；支持 A→S 升级与同 URL 更正稿新提醒。
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.clock import ET
from ibkr_engine.news.analyze import build_analyzer, stance_label_for
from ibkr_engine.news.fetch import SourceReport, default_fetch
from ibkr_engine.news.items import MAX_CONTENT, MAX_SUMMARY, NewsItem, compute_item_key, merge_news
from ibkr_engine.news.match import UniverseName, match_items
from ibkr_engine.news.push import format_news_push, write_news_push_cache
from ibkr_engine.news.translate import NewsTranslator

log = logging.getLogger("ibkr_engine.news.monitor")

ALERTS_STATE_FILE = "news_alerts_state.json"
ACTIVE_POLL_SEC = 25.0
IDLE_POLL_SEC = 90.0
COOLDOWN_WINDOW_SEC = 900.0  # 15 分钟事件指纹折叠冷却
MAX_STORED_ALERTS = 40
MAX_SEEN_KEYS = 800
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}|[\u4e00-\u9fff]{2,}", re.I)
_CORRECTION_RE = re.compile(r"(?:\bcorrection\b|\bcorrected\b|\bupdate\b|更正|修正|撤回)", re.I)
_TIER_RANK = {"B": 0, "A": 1, "S": 2}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(str(text or "").lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if not inter:
        return 0.0
    return inter / float(len(a | b))


def _item_key(item: NewsItem) -> str:
    return compute_item_key(item)


def _content_hash(item: NewsItem) -> str:
    """源稿版本哈希（仅依赖源标题/摘要/时间，不被按需补拉全文 update_item_content 误改导致后台 AI 跳过）。"""
    raw = f"{item.title}|{item.summary[:240]}|{item.published_at}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]


def _event_fingerprint(item: NewsItem, analysis: dict[str, Any]) -> str:
    dim = str(analysis.get("dimension") or "general")
    stance = str(analysis.get("stance") or "neutral")
    syms = sorted(str(s).upper() for s in (analysis.get("symbols") or []) if s)
    if dim == "macro" or not syms:
        return f"macro:{stance}"
    return f"{','.join(syms[:3])}:{stance}"


class NewsMonitor:
    """常驻单写入者新闻监控器。"""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        get_readonly_universe: Callable[[], list[UniverseName]],
        drain_ib_news: Callable[[], tuple[list[dict[str, Any]], dict[str, Any]]] | None = None,
        poll_ib_news: Callable[[], int] | None = None,
        wait_ib_news_poll: Callable[[], Any] | None = None,
        fetcher: Callable[[list[UniverseName]], tuple[list[NewsItem], list[SourceReport]]] | None = None,
        analyzer: Any = None,
        translator: Any = None,
        on_news_updated: Callable[[], None] | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self._get_universe = get_readonly_universe
        self._drain_ib_news = drain_ib_news
        self._poll_ib_news = poll_ib_news
        self._wait_ib_news_poll = wait_ib_news_poll
        self._fetcher = fetcher or default_fetch
        self._analyzer = analyzer or build_analyzer(self.data_dir)
        self._translator = translator if translator is not None else NewsTranslator(self.data_dir)
        self._on_news_updated = on_news_updated

        self._lock = threading.Lock()
        self._step_lock = threading.Lock()
        self._persist_lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._wake_ev = threading.Event()
        self._ai_wake_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._ai_thread: threading.Thread | None = None
        self._ai_queue_keys: list[tuple[str, str]] = []  # [(item_key, content_hash)]
        self._trans_queue_keys: list[str] = []

        self._seeded = False
        self._seeded_epoch = 1
        self._alert_seq = 0
        self._seen: dict[str, str] = {}  # item_key -> content_hash
        self._cooldown: dict[str, dict[str, Any]] = {}  # fingerprint -> {ts, alert_id, tier, tokens}
        self._alerts: list[dict[str, Any]] = []
        self._folded_count = 0

        self._items: list[NewsItem] = []
        self._sources: list[SourceReport] = []
        self._ib_status: dict[str, Any] = {"tier": "idle", "active_codes": [], "authorized_codes": [], "degraded": {}, "dropped": 0}
        self._fetched_at = ""
        self._last_step_mono = 0.0
        self._load_state()

    def _state_path(self) -> Path:
        return self.data_dir / ALERTS_STATE_FILE

    def _load_state(self) -> None:
        raw = read_json_safe(self._state_path(), {})
        if not isinstance(raw, dict):
            return
        seen = raw.get("seen")
        if isinstance(seen, dict):
            self._seen = {str(k): str(v) for k, v in list(seen.items())[-MAX_SEEN_KEYS:]}
        alerts = raw.get("alerts")
        if isinstance(alerts, list):
            self._alerts = [a for a in alerts if isinstance(a, dict)][:MAX_STORED_ALERTS]
        try:
            self._alert_seq = int(raw.get("alert_seq") or 0)
        except (TypeError, ValueError):
            self._alert_seq = 0
        try:
            self._folded_count = int(raw.get("folded_count") or 0)
        except (TypeError, ValueError):
            self._folded_count = 0

    def _persist_current_state(self, *, updated_at: str = "") -> None:
        """串行持久化最新内存状态，消除多线程并发写盘时旧快照覆盖新已读/清空状态的竞态。"""
        with self._persist_lock:
            with self._lock:
                payload = {
                    "alert_seq": self._alert_seq,
                    "folded_count": self._folded_count,
                    "seen": dict(self._seen),
                    "alerts": [dict(a) for a in self._alerts],
                    "updated_at": updated_at or _now_iso(),
                }
            try:
                atomic_write_json(self._state_path(), payload)
            except Exception:
                log.debug("新闻预警状态写盘失败", exc_info=True)

    def start(self) -> None:
        if (os.environ.get("IBKR_ENGINE_NEWS_FIXTURE") or "").strip() or (os.environ.get("IBKR_ENGINE_NEWS_MONITOR_DISABLE") or "").strip() == "1":
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_ev.clear()
            self._wake_ev.clear()
            self._ai_wake_ev.clear()
            t = threading.Thread(target=self._run_loop, name="news-monitor", daemon=True)
            self._thread = t
            t.start()
            at = threading.Thread(target=self._ai_worker_loop, name="news-ai-enrich", daemon=True)
            self._ai_thread = at
            at.start()

    def stop(self) -> None:
        self._stop_ev.set()
        self._wake_ev.set()
        self._ai_wake_ev.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=2.0)
        at = self._ai_thread
        if at is not None and at.is_alive() and at is not threading.current_thread():
            at.join(timeout=2.0)

    def trigger_refresh(self) -> None:
        self._wake_ev.set()

    def _poll_interval(self) -> float:
        try:
            now_et = datetime.now(ET)
            if now_et.weekday() < 5 and 4 <= now_et.hour < 20:
                return ACTIVE_POLL_SEC
        except Exception:
            pass
        return IDLE_POLL_SEC

    def _run_loop(self) -> None:
        while not self._stop_ev.is_set():
            try:
                self.step_once()
            except Exception:
                log.exception("NewsMonitor 轮询异常")
            wait_sec = self._poll_interval()
            self._wake_ev.wait(timeout=wait_sec)
            self._wake_ev.clear()

    def _ib_dict_to_item(self, row: dict[str, Any]) -> NewsItem | None:
        title = str(row.get("title") or "").strip()
        if not title:
            return None
        raw_syms = row.get("symbols") or []
        rel_syms = [str(s).strip().upper() for s in raw_syms if str(s or "").strip()]
        return NewsItem(
            title=title[:300],
            source=str(row.get("source") or "IBKR").strip()[:80],
            published_at=str(row.get("published_at") or _now_iso()),
            summary=str(row.get("summary") or "")[:MAX_SUMMARY],
            url=str(row.get("url") or "").strip(),
            source_tier=str(row.get("source_tier") or "free"),
            article_id=str(row.get("article_id") or "").strip(),
            provider_code=str(row.get("provider_code") or "").strip().upper(),
            related_symbols=list(dict.fromkeys(rel_syms)),
        )

    def step_once(
        self,
        *,
        now_mono: float | None = None,
        override_fetcher: Callable[[list[UniverseName]], tuple[list[NewsItem], list[SourceReport]]] | None = None,
    ) -> dict[str, Any]:
        """单写入者执行一轮采集→合并→匹配→分级→去重告警→原子落盘。"""
        with self._step_lock:
            return self._step_once_locked(now_mono=now_mono, override_fetcher=override_fetcher)

    def _step_once_locked(
        self,
        *,
        now_mono: float | None = None,
        override_fetcher: Callable[[list[UniverseName]], tuple[list[NewsItem], list[SourceReport]]] | None = None,
    ) -> dict[str, Any]:
        now_m = time.monotonic() if now_mono is None else float(now_mono)
        try:
            universe = list(self._get_universe() or [])
        except Exception:
            log.exception("NewsMonitor 读取只读名单失败")
            universe = []

        # 先问盈透，再并行抓外面的；抓完后短等 historicalNewsEnd 再统一出队，同轮汇入
        polled_sent = 0
        if self._poll_ib_news is not None:
            try:
                polled_sent = int(self._poll_ib_news() or 0)
            except Exception:
                log.debug("poll_ib_news 失败", exc_info=True)

        active_fetcher = override_fetcher or self._fetcher
        try:
            ext_items, ext_reports = active_fetcher(universe)
        except Exception:
            log.exception("NewsMonitor 外部新闻拉取失败")
            ext_items, ext_reports = [], [SourceReport("fetch", "fetch", False, "error", error="新闻源没有返回", tier="free")]

        if polled_sent > 0 and self._wait_ib_news_poll is not None:
            try:
                self._wait_ib_news_poll()
            except Exception:
                log.debug("wait_ib_news_poll 失败", exc_info=True)

        ib_raw: list[dict[str, Any]] = []
        ib_status: dict[str, Any] = {
            "tier": "idle",
            "active_codes": [],
            "polled_codes": [],
            "authorized_codes": [],
            "degraded": {},
            "dropped": 0,
        }
        if self._drain_ib_news is not None:
            try:
                ib_raw, ib_status = self._drain_ib_news()
            except Exception:
                log.debug("drain_ib_news 失败", exc_info=True)

        ib_items = [it for it in (self._ib_dict_to_item(r) for r in ib_raw) if it is not None]

        reports = list(ext_reports)
        active_codes = list(ib_status.get("active_codes") or [])
        polled_codes = list(ib_status.get("polled_codes") or [])
        poll_state = str(ib_status.get("poll_state") or "idle")
        poll_round_codes = list(ib_status.get("poll_round_codes") or [])
        if active_codes:
            codes_str = "/".join(active_codes)
            active_tier = "paid" if any(c in {"BZ", "FLY", "MT"} for c in active_codes) else "free"
            reports.insert(
                0,
                SourceReport(
                    id="ibkr-ticknews",
                    name=f"IBKR {codes_str}",
                    ok=True,
                    status="ok",
                    count=sum(1 for it in ib_items if it.source != "道琼斯"),
                    tier=active_tier,
                ),
            )
        if poll_state in {"ok", "error", "timeout", "skipped"} and (polled_codes or poll_round_codes):
            p_codes_str = "/".join(polled_codes or poll_round_codes)
            p_ok = poll_state == "ok"
            p_err = str(ib_status.get("poll_error") or ("轮询超时" if poll_state == "timeout" else ("限流跳过" if poll_state == "skipped" else "")))
            reports.insert(
                0,
                SourceReport(
                    id="ibkr-pollnews",
                    name=f"IBKR {p_codes_str}",
                    ok=p_ok,
                    status="ok" if p_ok else poll_state,
                    count=sum(1 for it in ib_items if it.source == "道琼斯"),
                    error="" if p_ok else p_err,
                    tier="paid",
                ),
            )

        with self._lock:
            prev_items = list(self._items)

        # 合并：新拉取 + IB 实时流 + 上轮保留（避免 304 Not Modified 时清空已有列表）
        combined = merge_news(ib_items + list(ext_items) + prev_items)
        pending_trans: list[NewsItem] = []
        try:
            if hasattr(self._translator, "apply_cached"):
                pending_trans = list(self._translator.apply_cached(combined) or [])
            else:
                self._translator.apply(combined)
        except Exception:
            log.debug("NewsMonitor 译文缓存读取失败", exc_info=True)
        match_items(combined, universe)
        pending_ai: list[NewsItem] = []
        if hasattr(self._analyzer, "annotate_fast"):
            pending_ai = list(self._analyzer.annotate_fast(combined) or [])
        else:
            self._analyzer.annotate(combined)

        fetched_at = _now_iso()
        new_alert_emitted = False

        with self._lock:
            is_seed_round = not self._seeded
            # 清理 15 分钟冷却过期项
            self._cooldown = {
                k: v for k, v in self._cooldown.items() if now_m - float(v.get("ts") or 0.0) < COOLDOWN_WINDOW_SEC
            }

            for item in combined:
                key = _item_key(item)
                chash = _content_hash(item)
                prev_hash = self._seen.get(key)
                if prev_hash == chash:
                    continue
                self._seen[key] = chash
                if is_seed_round:
                    continue

                analysis = item.analysis
                if not isinstance(analysis, dict):
                    continue
                tier = str(analysis.get("severity_tier") or "B")
                if tier not in {"S", "A"}:
                    continue

                is_correction = bool(prev_hash is not None and _CORRECTION_RE.search(f"{item.title} {item.summary}"))
                fp = _event_fingerprint(item, analysis)
                tokens = _norm_tokens(f"{item.title} {item.title_zh}")

                # 查找 15 分钟冷却窗内是否已有同事件告警
                matched_fp = ""
                matched_cd: dict[str, Any] | None = None
                if not is_correction:
                    if fp in self._cooldown:
                        matched_fp = fp
                        matched_cd = self._cooldown[fp]
                    else:
                        for c_fp, cd in self._cooldown.items():
                            if _jaccard(tokens, cd.get("tokens") or set()) >= 0.65:
                                matched_fp = c_fp
                                matched_cd = cd
                                break

                if matched_cd is not None:
                    old_rank = _TIER_RANK.get(str(matched_cd.get("tier") or "B"), 0)
                    new_rank = _TIER_RANK.get(tier, 0)
                    if new_rank <= old_rank:
                        # 折叠到已有告警，不触发重复弹窗/播报
                        self._folded_count += 1
                        aid = str(matched_cd.get("alert_id") or "")
                        for existing in self._alerts:
                            if existing.get("id") == aid:
                                existing["fold_count"] = int(existing.get("fold_count") or 1) + 1
                                break
                        continue
                    # A -> S 升级允许产出新提醒
                    if matched_fp:
                        self._cooldown.pop(matched_fp, None)

                self._alert_seq += 1
                alert_id = f"news:{self._alert_seq}"
                stance = str(analysis.get("stance") or "neutral")
                stance_zh = str(analysis.get("stance_zh") or "中性")
                stance_label = str(analysis.get("stance_label") or stance_label_for(stance))
                reason = str(analysis.get("reason") or analysis.get("conclusion") or "")
                summary_zh = str(item.summary_zh or item.summary or "")[:360]
                content_eff = str(item.content_zh or item.content or "")
                has_full = bool(
                    len(content_eff) > len(summary_zh) + 24
                    or bool(item.url)
                    or bool(item.provider_code and item.article_id)
                )
                alert_obj = {
                    "id": alert_id,
                    "item_key": key,
                    "content_hash": chash,
                    "seq": self._alert_seq,
                    "kind": "news",
                    "tier": tier,
                    "dimension": str(analysis.get("dimension") or "general"),
                    "stance": stance,
                    "stance_zh": stance_zh,
                    "stance_label": stance_label,
                    "symbols": list(analysis.get("symbols") or []),
                    "buckets": list(item.buckets),
                    "title": item.title,
                    "title_zh": item.title_zh or item.title,
                    "summary": str(item.summary or "")[:360],
                    "summary_zh": summary_zh,
                    "reason": reason,
                    "conclusion": reason,
                    "quick_spoken_brief": str(analysis.get("quick_spoken_brief") or analysis.get("spoken_brief") or (item.title_zh or item.title)),
                    "spoken_brief": str(analysis.get("spoken_brief") or (item.title_zh or item.title)),
                    "ai_followup_brief": str(analysis.get("ai_followup_brief") or ""),
                    "ai_stage": str(analysis.get("ai_stage") or "done"),
                    "via": str(analysis.get("via") or "rule"),
                    "analysis_rev": 1,
                    "has_full_content": has_full,
                    "provider_code": item.provider_code,
                    "article_id": item.article_id,
                    "source": item.source,
                    "source_tier": item.source_tier,
                    "published_at": item.published_at or fetched_at,
                    "url": item.url if item.url.startswith(("http://", "https://")) else "",
                    "fold_count": 1,
                    "is_correction": is_correction,
                    "read": False,
                }
                self._alerts.insert(0, alert_obj)
                if len(self._alerts) > MAX_STORED_ALERTS:
                    self._alerts = self._alerts[:MAX_STORED_ALERTS]
                self._cooldown[fp] = {"ts": now_m, "alert_id": alert_id, "tier": tier, "tokens": tokens}
                new_alert_emitted = True

            if is_seed_round:
                self._seeded = True
            if len(self._seen) > MAX_SEEN_KEYS:
                keep_keys = list(self._seen.keys())[-MAX_SEEN_KEYS:]
                self._seen = {k: self._seen[k] for k in keep_keys}

            self._items = combined
            self._sources = reports
            self._ib_status = dict(ib_status)
            self._fetched_at = fetched_at
            self._last_step_mono = now_m
            if pending_ai:
                existing_ai = {k for k, _ in self._ai_queue_keys}
                for pit in pending_ai[:24]:
                    pk = _item_key(pit)
                    if pk not in existing_ai:
                        self._ai_queue_keys.append((pk, _content_hash(pit)))
                        existing_ai.add(pk)
                self._ai_queue_keys = self._ai_queue_keys[:24]
            if pending_trans:
                existing_tr = set(self._trans_queue_keys)
                for tit in pending_trans[:16]:
                    tk = _item_key(tit)
                    if tk not in existing_tr:
                        self._trans_queue_keys.append(tk)
                        existing_tr.add(tk)
                self._trans_queue_keys = self._trans_queue_keys[:16]

        self._persist_current_state(updated_at=fetched_at)
        public_items = [it.public() for it in combined]
        write_news_push_cache(self.data_dir, format_news_push(public_items, fetched_at=fetched_at))
        if new_alert_emitted and self._on_news_updated is not None:
            try:
                self._on_news_updated()
            except Exception:
                log.warning("实时新闻告警更新回调失败", exc_info=True)
        if pending_ai or pending_trans:
            self._ai_wake_ev.set()
        return self.feed_payload()

    def _ai_worker_loop(self) -> None:
        while not self._stop_ev.is_set():
            self._ai_wake_ev.wait(timeout=3.0)
            self._ai_wake_ev.clear()
            if self._stop_ev.is_set():
                break
            try:
                self.drain_ai_once()
            except Exception:
                log.debug("NewsMonitor 后台 AI 富化异常", exc_info=True)

    def drain_ai_once(self) -> int:
        """同步消费一批后台待翻译/待 AI 归因队列，按版本回填 _items 与 _alerts 并触发二跳推送。"""
        with self._lock:
            tr_keys = list(self._trans_queue_keys[:8])
            self._trans_queue_keys = self._trans_queue_keys[8:]
            ai_pairs = list(self._ai_queue_keys[:6])
            self._ai_queue_keys = self._ai_queue_keys[6:]
            by_key = {_item_key(it): it for it in self._items}

        tr_targets = [by_key[k] for k in tr_keys if k in by_key]
        if tr_targets and hasattr(self._translator, "translate_items"):
            try:
                self._translator.translate_items(tr_targets)
            except Exception:
                log.debug("后台新闻翻译失败", exc_info=True)

        ai_targets: list[tuple[str, str, NewsItem]] = []
        for k, expected_hash in ai_pairs:
            it = by_key.get(k)
            if it is not None and _content_hash(it) == expected_hash:
                ai_targets.append((k, expected_hash, it))

        enriched: list[NewsItem] = []
        if ai_targets and hasattr(self._analyzer, "enrich_batch"):
            enriched = self._analyzer.enrich_batch([t[2] for t in ai_targets], max_items=6)

        changed_alerts = False
        persist_payload: dict[str, Any] | None = None
        enriched_by_key = {_item_key(it): it for it in enriched}
        translated_by_key = {_item_key(it): it for it in tr_targets if it.title_zh}
        with self._lock:
            for alert in self._alerts:
                akey = str(alert.get("item_key") or "")
                if akey in translated_by_key:
                    tit = translated_by_key[akey]
                    if tit.title_zh and tit.title_zh != alert.get("title_zh"):
                        alert["title_zh"] = tit.title_zh
                        if tit.summary_zh:
                            alert["summary_zh"] = tit.summary_zh[:360]
                        alert["analysis_rev"] = int(alert.get("analysis_rev") or 1) + 1
                        changed_alerts = True
                if akey in enriched_by_key:
                    eit = enriched_by_key[akey]
                    if alert.get("content_hash") and alert.get("content_hash") != _content_hash(eit):
                        continue
                    an = eit.analysis if isinstance(eit.analysis, dict) else {}
                    if an:
                        st = str(an.get("stance") or "neutral")
                        alert["stance"] = st
                        alert["stance_zh"] = str(an.get("stance_zh") or "中性")
                        alert["stance_label"] = str(an.get("stance_label") or stance_label_for(st))
                        alert["reason"] = str(an.get("reason") or an.get("conclusion") or "")
                        alert["conclusion"] = alert["reason"]
                        if eit.summary_zh:
                            alert["summary_zh"] = eit.summary_zh[:360]
                        alert["spoken_brief"] = str(an.get("spoken_brief") or alert.get("spoken_brief") or "")
                        alert["ai_followup_brief"] = str(an.get("ai_followup_brief") or "")
                        alert["ai_stage"] = "done"
                        alert["via"] = str(an.get("via") or "llm")
                        alert["analysis_rev"] = int(alert.get("analysis_rev") or 1) + 1
                        changed_alerts = True
                elif alert.get("ai_stage") == "pending" and any(k == akey and h == alert.get("content_hash") for k, h in ai_pairs):
                    alert["ai_stage"] = "done"
                    alert["analysis_rev"] = int(alert.get("analysis_rev") or 1) + 1
                    changed_alerts = True
        if changed_alerts:
            self._persist_current_state()
        if changed_alerts and self._on_news_updated is not None:
            try:
                self._on_news_updated()
            except Exception:
                log.warning("后台 AI 回填更新回调失败", exc_info=True)
        return len(enriched) + len(translated_by_key)

    def find_item(self, key_or_alert_id: str) -> NewsItem | None:
        needle = str(key_or_alert_id or "").strip()
        if not needle:
            return None
        with self._lock:
            target_key = needle
            if needle.startswith("news:"):
                for a in self._alerts:
                    if str(a.get("id") or "") == needle:
                        target_key = str(a.get("item_key") or needle)
                        break
            for it in self._items:
                if _item_key(it) == target_key:
                    return it
            # 兜底：若告警仍在 _alerts 但已滚出 80 条 _items（或刚重启恢复），无论按 alert_id 还是 item_key 均可查到
            for a in self._alerts:
                if str(a.get("id") or "") == needle or str(a.get("item_key") or "") == needle:
                    return NewsItem(
                        title=str(a.get("title") or ""),
                        title_zh=str(a.get("title_zh") or ""),
                        source=str(a.get("source") or ""),
                        published_at=str(a.get("published_at") or ""),
                        summary=str(a.get("summary") or ""),
                        summary_zh=str(a.get("summary_zh") or ""),
                        url=str(a.get("url") or ""),
                        source_tier=str(a.get("source_tier") or "free"),
                        article_id=str(a.get("article_id") or ""),
                        provider_code=str(a.get("provider_code") or ""),
                    )
        return None

    def update_item_content(self, key_or_alert_id: str, *, content: str = "", content_zh: str = "") -> None:
        item = self.find_item(key_or_alert_id)
        if item is None:
            return
        with self._lock:
            if content:
                item.content = content[:MAX_CONTENT]
            if content_zh:
                item.content_zh = content_zh[:MAX_CONTENT]

    def apply_item_analysis(self, key_or_alert_id: str, analysis: dict[str, Any], *, expected_hash: str = "") -> None:
        needle = str(key_or_alert_id or "").strip()
        if not needle or not isinstance(analysis, dict):
            return
        changed = False
        is_alert_id = needle.startswith("news:")
        with self._lock:
            target_key = needle
            target_hash = str(expected_hash or "")
            if is_alert_id:
                for a in self._alerts:
                    if str(a.get("id") or "") == needle:
                        target_key = str(a.get("item_key") or needle)
                        if not target_hash:
                            target_hash = str(a.get("content_hash") or "")
                        break
            for it in self._items:
                if _item_key(it) == target_key:
                    if not target_hash or _content_hash(it) == target_hash:
                        it.analysis = dict(analysis)
                        if not target_hash:
                            target_hash = _content_hash(it)
                    break
            for a in self._alerts:
                matched = (
                    (str(a.get("id") or "") == needle)
                    if is_alert_id
                    else (str(a.get("item_key") or "") == target_key and (not target_hash or not a.get("content_hash") or a.get("content_hash") == target_hash))
                )
                if matched:
                    st = str(analysis.get("stance") or "neutral")
                    a["stance"] = st
                    a["stance_zh"] = str(analysis.get("stance_zh") or "中性")
                    a["stance_label"] = str(analysis.get("stance_label") or stance_label_for(st))
                    a["reason"] = str(analysis.get("reason") or analysis.get("conclusion") or "")
                    a["conclusion"] = a["reason"]
                    a["spoken_brief"] = str(analysis.get("spoken_brief") or a.get("spoken_brief") or "")
                    a["ai_followup_brief"] = str(analysis.get("ai_followup_brief") or "")
                    a["ai_stage"] = "done"
                    a["via"] = str(analysis.get("via") or "llm")
                    a["analysis_rev"] = int(a.get("analysis_rev") or 1) + 1
                    changed = True
        if changed:
            self._persist_current_state()
        if changed and self._on_news_updated is not None:
            try:
                self._on_news_updated()
            except Exception:
                log.debug("手动 AI 重评回调失败", exc_info=True)

    def mark_alerts_read(self, alert_id: str | None) -> bool:
        changed = False
        with self._lock:
            for a in self._alerts:
                if alert_id is None or str(a.get("id") or "") == alert_id:
                    if not a.get("read"):
                        a["read"] = True
                        changed = True
        if changed:
            self._persist_current_state()
        return changed

    def clear_alerts(self, alert_id: str | None) -> bool:
        changed = False
        with self._lock:
            before = len(self._alerts)
            if alert_id is None:
                self._alerts = []
            else:
                self._alerts = [a for a in self._alerts if str(a.get("id") or "") != alert_id]
            changed = len(self._alerts) != before
        if changed:
            self._persist_current_state()
        return changed

    def inject_alert_item(self, item: NewsItem) -> dict[str, Any]:
        """受控测试/沙盒辅助：把单条新闻直接送入匹配分级与增量告警管线（线程安全，不改写实例 fetcher）。"""
        with self._lock:
            self._seeded = True
        return self.step_once(
            override_fetcher=lambda _u: (
                [item],
                [SourceReport("injected", item.source or "7x24快讯", True, "ok", count=1, tier=item.source_tier)],
            )
        )

    def channel_status(self) -> dict[str, Any]:
        with self._lock:
            sources_pub = [r.public() for r in self._sources]
            paid_active = [r for r in sources_pub if r["ok"] and r["tier"] == "paid"]
            free_active = [r for r in sources_pub if r["ok"] and r["tier"] == "free"]
            active_tier = "paid" if paid_active else "free"
            s_cnt = sum(
                1 for it in self._items if isinstance(it.analysis, dict) and it.analysis.get("severity_tier") == "S"
            )
            pos_cnt = sum(1 for it in self._items if ("position" in it.buckets or "open_order" in it.buckets))
            return {
                "active_tier": active_tier,
                "active_tier_zh": "付费实时" if active_tier == "paid" else "免费实时",
                "active_sources": [r["name"] for r in (paid_active if active_tier == "paid" else free_active)],
                "paid_active_count": len(paid_active),
                "free_active_count": len(free_active),
                "today_s_count": s_cnt,
                "position_hit_count": pos_cnt,
                "folded_count": int(self._folded_count),
                "ib_news": dict(self._ib_status),
                "sources": sources_pub,
            }

    def alerts_snapshot(self) -> dict[str, Any]:
        st = self.channel_status()
        with self._lock:
            return {
                "seeded": bool(self._seeded),
                "seeded_epoch": int(self._seeded_epoch),
                "alert_seq": int(self._alert_seq),
                "active_tier": st["active_tier"],
                "active_tier_zh": st["active_tier_zh"],
                "active_sources": st["active_sources"],
                "folded_count": int(self._folded_count),
                "alerts": [dict(a) for a in self._alerts[:20]],
            }

    def feed_payload(self) -> dict[str, Any]:
        st = self.channel_status()
        with self._lock:
            public = [it.public() for it in self._items]
            sources = [r.public() for r in self._sources]
            fetched_at = self._fetched_at
        attempted = [row for row in sources if row["status"] != "skipped"]
        ok = bool(public) or any(row["ok"] for row in attempted)
        return {
            "ok": ok,
            "error": "" if ok else "新闻源没有返回",
            "fetched_at": fetched_at,
            "cached": True,
            "ttl_sec": int(ACTIVE_POLL_SEC),
            "analyzer": getattr(self._analyzer, "name", "rule"),
            "items": public,
            "sources": sources,
            "channel_status": st,
        }
