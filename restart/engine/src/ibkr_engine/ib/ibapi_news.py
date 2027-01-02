"""IBKR TWS API 原生实时新闻窄接口 Mixin（ADR-0020，严格只读，绝不触碰报单边界）。

安全与隔离契约：
1. 自动探测账户授权新闻源（reqNewsProviders）：BroadTape 流式优先订商业付费源（BZ/FLY/MT），无付费或拒权自动降级免费源（BRFG/BRFUPDN/DJNL）；道琼斯（DJ-N/DJ-RTPRO/DJ-RTG）整频道订阅报 321，改走 reqHistoricalNews 按股票只读轮询最新标题。
2. 使用专用 reqId 号段（9_000_000+）与连接代号 epoch，on_ib_error 最前端优先拦截新闻权限错误，绝不进入订单错误路由或 api_health 354 全局延时升级。
3. tickNews / historicalNews 回调仅 O(1) 剥离元数据前缀并入有界队列，绝不阻塞 ibapi 回调线程。
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from ibkr_engine import features

log = logging.getLogger("ibkr_engine.ib.news")

PAID_IB_PROVIDERS: tuple[str, ...] = ("BZ", "FLY", "MT")
# 道琼斯不能整频道订（盈透报 321），按单只股票订也不推 tickNews，只能按股轮询最新标题
POLL_IB_PROVIDERS: tuple[str, ...] = ("DJ-N", "DJ-RTPRO", "DJ-RTG")
POLL_MAX_STOCKS = 10  # 一轮最多查几只，多了轮转
POLL_FRESH_SEC = 600.0  # 只收最近 10 分钟内的新闻，避免新加股票刷出一堆旧闻
POLL_WAIT_SEC = 1.2  # 同轮等待 historicalNewsEnd 的最大兜底秒数
FREE_IB_PROVIDERS: tuple[str, ...] = ("BRFG", "BRFUPDN", "DJNL")
NEWS_REQ_ID_BASE = 9_000_000
NEWS_MAX_SUBS = 3
NEWS_QUEUE_MAXLEN = 200
NEWS_MAX_INFLIGHT_ARTICLES = 2

_IB_PREFIX_RE = re.compile(r"^(?:\{[^{}]*\})+!?")
_IB_EXTRA_SYM_RE = re.compile(r"\bK:([A-Z]{1,5}(?:\.[A-Z])?)\b")


def strip_ib_headline_prefix(headline: str) -> str:
    """剥离 IBKR tickNews 标题头部的 `{A:...:L:...}!` 元数据前缀。"""
    raw = str(headline or "").strip()
    if not raw:
        return ""
    cleaned = _IB_PREFIX_RE.sub("", raw).strip()
    return cleaned or raw


def _ib_news_enabled() -> bool:
    if not features.on("news"):
        return False
    raw = (os.environ.get("IBKR_ENGINE_IB_NEWS") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _make_broadtape_contract(provider_code: str) -> Any:
    code = str(provider_code or "").strip().upper()
    try:
        from ibapi.contract import Contract

        c = Contract()
        c.secType = "NEWS"
        c.symbol = f"{code}:{code}_ALL"
        c.exchange = code
        return c
    except Exception:
        from types import SimpleNamespace

        return SimpleNamespace(secType="NEWS", symbol=f"{code}:{code}_ALL", exchange=code)


def _ib_ts_to_iso(ts: Any) -> str:
    try:
        num = float(ts)
    except (TypeError, ValueError):
        return ""
    if num <= 0:
        return ""
    # IBKR tickNews timeStamp 常见为毫秒时间戳
    if num > 1e11:
        num = num / 1000.0
    try:
        return datetime.fromtimestamp(num, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return ""


class IbapiNewsMixin:
    def _init_ib_news(self) -> None:
        self._news_lock = threading.Lock()
        self._news_conn_epoch = 0
        self._news_next_req_id = NEWS_REQ_ID_BASE
        self._news_req_map: dict[int, tuple[int, str, str]] = {}  # req_id -> (epoch, code, tier)
        self._news_active_codes: dict[str, int] = {}  # code -> req_id
        self._news_authorized: list[tuple[str, str]] = []  # [(code, name)]
        self._news_degraded: dict[str, str] = {}  # code -> reason
        self._news_discovery_inflight = False
        self._news_queue: deque[dict[str, Any]] = deque(maxlen=NEWS_QUEUE_MAXLEN)
        self._news_dropped = 0
        self._news_article_reqs: dict[int, dict[str, Any]] = {}  # req_id -> {epoch, event, text, error}
        self._news_poll_reqs: dict[int, tuple[int, str]] = {}  # req_id -> (epoch, symbol)
        self._news_poll_done_ev = threading.Event()
        self._news_poll_done_ev.set()
        self._news_poll_seen_ids: deque[tuple[str, str, str]] = deque(maxlen=NEWS_QUEUE_MAXLEN * 2)  # (symbol, provider, article_id)
        self._news_poll_seen_titles: dict[tuple[str, str], datetime] = {}  # (symbol, title) -> 最近入队时间（仅有限窗口防跨源重复转载）
        self._news_poll_turn = 0
        # 轮询健康状态：与授权名单分离，避免断线/全部拒权/限流跳过时误报「付费实时正常」
        self._news_poll_state: str = "idle"  # idle / pending / ok / error / skipped / timeout
        self._news_poll_sent = 0
        self._news_poll_ended = 0
        self._news_poll_errors = 0
        self._news_poll_last_err = ""
        self._news_poll_round_codes: list[str] = []

    def _news_alloc_req_id_locked(self) -> int:
        rid = self._news_next_req_id
        self._news_next_req_id += 1
        if self._news_next_req_id >= NEWS_REQ_ID_BASE + 900_000:
            self._news_next_req_id = NEWS_REQ_ID_BASE
        return rid

    def _reset_poll_state_locked(self) -> None:
        self._news_poll_reqs.clear()
        self._news_poll_done_ev.set()
        self._news_poll_state = "idle"
        self._news_poll_sent = 0
        self._news_poll_ended = 0
        self._news_poll_errors = 0
        self._news_poll_last_err = ""
        self._news_poll_round_codes = []

    def _news_on_disconnect(self) -> None:
        with self._news_lock:
            self._news_conn_epoch += 1
            self._news_req_map.clear()
            self._news_active_codes.clear()
            self._news_authorized = []
            self._reset_poll_state_locked()
            self._news_discovery_inflight = False
            pending_articles = list(self._news_article_reqs.values())
            self._news_article_reqs.clear()
        for entry in pending_articles:
            entry["error"] = "disconnected"
            ev = entry.get("event")
            if ev is not None:
                ev.set()

    def _news_on_connected(self, now: float | None = None) -> None:
        if not _ib_news_enabled():
            return
        with self._news_lock:
            self._news_conn_epoch += 1
            self._news_req_map.clear()
            self._news_active_codes.clear()
            self._news_authorized = []
            self._news_degraded.clear()
            self._reset_poll_state_locked()
            self._news_discovery_inflight = True
        try:
            self._send("reqNewsProviders", now=now, skippable=True)
        except Exception:
            with self._news_lock:
                self._news_discovery_inflight = False

    def set_news_enabled(self, on: bool) -> None:
        """面板里开关「新闻」：连着的时候立即订阅或退订，没连上就等下次连接。"""
        if not on:
            self._news_cancel_all()
        elif self.is_connected():
            self._news_on_connected()

    def _news_on_reconnect_1101(self, now: float | None = None) -> None:
        """1101 连接恢复且数据丢失：递增 epoch 并限速重新探测与订阅。"""
        self._news_on_connected(now=now)

    def _news_cancel_all(self) -> None:
        with self._news_lock:
            ids = list(self._news_active_codes.values())
            self._news_conn_epoch += 1
            self._news_req_map.clear()
            self._news_active_codes.clear()
            self._news_authorized = []
            self._reset_poll_state_locked()
            self._news_discovery_inflight = False
        for rid in ids:
            try:
                self._send("cancelMktData", rid, skippable=False)
            except Exception:
                pass

    def _on_ib_news_providers(self, providers: Any) -> None:
        parsed: list[tuple[str, str]] = []
        for row in providers or []:
            code = str(getattr(row, "code", "") or "").strip().upper()
            name = str(getattr(row, "name", "") or "").strip()
            if code:
                parsed.append((code, name or code))
        with self._news_lock:
            self._news_discovery_inflight = False
            self._news_authorized = parsed
        self._news_subscribe_best_ladder()

    def _news_subscribe_best_ladder(self) -> None:
        if not _ib_news_enabled():
            return
        to_open: list[tuple[int, str, str]] = []
        with self._news_lock:
            auth_codes = {code for code, _ in self._news_authorized}
            paid_avail = [c for c in PAID_IB_PROVIDERS if c in auth_codes and c not in self._news_degraded]
            free_avail = [c for c in FREE_IB_PROVIDERS if c in auth_codes and c not in self._news_degraded]
            if paid_avail:
                desired = [(c, "paid") for c in paid_avail[:NEWS_MAX_SUBS]]
            else:
                desired = [(c, "free") for c in free_avail[:NEWS_MAX_SUBS]]
            for code, tier in desired:
                if code in self._news_active_codes:
                    continue
                if len(self._news_active_codes) >= NEWS_MAX_SUBS:
                    break
                rid = self._news_alloc_req_id_locked()
                self._news_req_map[rid] = (self._news_conn_epoch, code, tier)
                self._news_active_codes[code] = rid
                to_open.append((rid, code, tier))
        for rid, code, _tier in to_open:
            contract = _make_broadtape_contract(code)
            ok = False
            try:
                ok = bool(self._send("reqMktData", rid, contract, "mdoff,292", False, False, [], skippable=True))
            except Exception:
                ok = False
            if not ok:
                with self._news_lock:
                    self._news_req_map.pop(rid, None)
                    if self._news_active_codes.get(code) == rid:
                        self._news_active_codes.pop(code, None)

    def _on_ib_tick_news(
        self,
        req_id: int,
        timestamp: Any,
        provider_code: str,
        article_id: str,
        headline: str,
        extra_data: str,
    ) -> None:
        """O(1) 非阻塞入队，严格按连接 epoch 丢弃旧连接迟到回调。"""
        rid = int(req_id or 0)
        title = strip_ib_headline_prefix(headline)
        if not title:
            return
        with self._news_lock:
            meta = self._news_req_map.get(rid)
            if meta is None or meta[0] != self._news_conn_epoch:
                return
            code = str(provider_code or meta[1] or "IBKR").strip().upper()
            tier = meta[2]
            if len(self._news_queue) >= NEWS_QUEUE_MAXLEN:
                self._news_dropped += 1
            extra_syms = _IB_EXTRA_SYM_RE.findall(str(extra_data or ""))
            self._news_queue.append(
                {
                    "title": title[:300],
                    "source": f"IBKR {code}",
                    "provider_code": code,
                    "source_tier": tier,
                    "article_id": str(article_id or "").strip(),
                    "published_at": _ib_ts_to_iso(timestamp),
                    "summary": f"IBKR 实时快讯（{code}）" + (f" · {' '.join(extra_syms)}" if extra_syms else ""),
                    "url": "",
                }
            )

    def poll_ib_news(self, stocks: list[tuple[str, int]]) -> int:
        """按股票查最新道琼斯标题（reqHistoricalNews，只读），结果异步进同一个队列。返回发出的请求数。"""
        if not _ib_news_enabled() or not stocks:
            return 0
        with self._news_lock:
            auth = {code for code, _ in self._news_authorized}
            polled_list = [c for c in POLL_IB_PROVIDERS if c in auth]
            if not polled_list:
                self._news_poll_state = "idle"
                self._news_poll_round_codes = []
                return 0
            codes = "+".join(polled_list)
            self._news_poll_reqs.clear()  # 上一轮没回来的不等了
            n = min(len(stocks), POLL_MAX_STOCKS)
            batch = [stocks[(self._news_poll_turn + i) % len(stocks)] for i in range(n)]
            self._news_poll_turn = (self._news_poll_turn + n) % len(stocks)
            reqs: list[tuple[int, int]] = []
            for symbol, con_id in batch:
                rid = self._news_alloc_req_id_locked()
                self._news_poll_reqs[rid] = (self._news_conn_epoch, symbol)
                reqs.append((rid, int(con_id)))
            self._news_poll_round_codes = polled_list
            self._news_poll_sent = 0
            self._news_poll_ended = 0
            self._news_poll_errors = 0
            self._news_poll_last_err = ""
            self._news_poll_state = "pending"
            self._news_poll_done_ev.clear()
        sent = 0
        for rid, con_id in reqs:
            ok = False
            try:
                ok = bool(self._send("reqHistoricalNews", rid, con_id, codes, "", "", 10, [], skippable=True))
            except Exception:
                log.debug("查 IBKR 新闻标题失败", exc_info=True)
            if ok:
                sent += 1
            else:
                with self._news_lock:
                    self._news_poll_reqs.pop(rid, None)
        with self._news_lock:
            self._news_poll_sent = sent
            if sent == 0:
                self._news_poll_reqs.clear()
                self._news_poll_state = "skipped"
                self._news_poll_done_ev.set()
            elif not self._news_poll_reqs:
                self._update_poll_terminal_state_locked()
                self._news_poll_done_ev.set()
        return sent

    def _update_poll_terminal_state_locked(self) -> None:
        if self._news_poll_ended > 0:
            self._news_poll_state = "ok"
        elif self._news_poll_errors > 0:
            self._news_poll_state = "error"
        elif self._news_poll_sent == 0:
            self._news_poll_state = "skipped"
        else:
            self._news_poll_state = "timeout"

    def wait_ib_news_poll(self, timeout_sec: float = POLL_WAIT_SEC) -> bool:
        """同轮短等 historicalNewsEnd（或断线/拒权释放），避免超时挂死。"""
        finished = self._news_poll_done_ev.wait(timeout=max(0.0, min(float(timeout_sec), 3.0)))
        if not finished:
            with self._news_lock:
                if self._news_poll_state == "pending":
                    self._news_poll_state = "ok" if self._news_poll_ended > 0 else "timeout"
        return finished

    @staticmethod
    def _parse_ib_hist_news_time(when: str) -> datetime | None:
        raw = str(when or "").strip()
        for length, fmt in ((19, "%Y-%m-%d %H:%M:%S"), (17, "%Y%m%d %H:%M:%S")):
            if len(raw) >= length:
                try:
                    return datetime.strptime(raw[:length], fmt).replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
        return None

    def _on_ib_historical_news(self, req_id: int, when: str, provider_code: str, article_id: str, headline: str) -> None:
        title = strip_ib_headline_prefix(headline)
        at = self._parse_ib_hist_news_time(when)
        if not title or at is None:
            return
        now_utc = datetime.now(timezone.utc)
        age_sec = (now_utc - at).total_seconds()
        if age_sec > POLL_FRESH_SEC or age_sec < -60.0:
            return
        code, aid = str(provider_code or "").strip().upper(), str(article_id or "").strip()
        rid = int(req_id or 0)
        with self._news_lock:
            meta = self._news_poll_reqs.get(rid)
            if meta is None or meta[0] != self._news_conn_epoch:
                return
            sym = meta[1]
            # 1) 按 (股票, 来源, 文章ID) 精准去重，避免同篇重投；不同 article_id 的同标题新稿不受永久拦截
            if aid:
                id_key = (sym, code, aid)
                if id_key in self._news_poll_seen_ids:
                    return
                self._news_poll_seen_ids.append(id_key)
            # 2) 有限时间窗（POLL_FRESH_SEC）防跨源（如 DJ-N 与 DJ-RTG）几乎同时转载同标题
            cutoff = now_utc - timedelta(seconds=POLL_FRESH_SEC)
            expired = [k for k, ts in self._news_poll_seen_titles.items() if ts < cutoff]
            for k in expired:
                self._news_poll_seen_titles.pop(k, None)
            title_key = (sym, title)
            prev_ts = self._news_poll_seen_titles.get(title_key)
            if prev_ts is not None and abs((at - prev_ts).total_seconds()) <= POLL_FRESH_SEC:
                return
            self._news_poll_seen_titles[title_key] = at
            if len(self._news_queue) >= NEWS_QUEUE_MAXLEN:
                self._news_dropped += 1
            self._news_queue.append(
                {
                    "title": title[:300],
                    "source": "道琼斯",
                    "provider_code": code,
                    "source_tier": "paid",
                    "article_id": aid,
                    "published_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "summary": f"${sym}",
                    "symbols": [sym],
                    "url": "",
                }
            )

    def _on_ib_historical_news_end(self, req_id: int, has_more: bool) -> None:  # noqa: ARG002
        rid = int(req_id or 0)
        with self._news_lock:
            meta = self._news_poll_reqs.get(rid)
            if meta is None or meta[0] != self._news_conn_epoch:
                return
            self._news_poll_reqs.pop(rid, None)
            self._news_poll_ended += 1
            if not self._news_poll_reqs:
                self._update_poll_terminal_state_locked()
                self._news_poll_done_ev.set()

    def fetch_ib_news_article(self, provider_code: str, article_id: str, *, timeout_sec: float = 3.5) -> str:
        """只读按需拉取单篇 IBKR 新闻正文（独立 _news_article_reqs 隔离，绝不影响 BroadTape 订阅）。"""
        code = str(provider_code or "").strip().upper()
        aid = str(article_id or "").strip()
        if not code or not aid or not _ib_news_enabled():
            return ""
        ev = threading.Event()
        with self._news_lock:
            if len(self._news_article_reqs) >= NEWS_MAX_INFLIGHT_ARTICLES:
                return ""
            rid = self._news_alloc_req_id_locked()
            epoch = self._news_conn_epoch
            entry: dict[str, Any] = {"epoch": epoch, "event": ev, "text": "", "error": ""}
            self._news_article_reqs[rid] = entry
        ok = False
        try:
            ok = bool(self._send("reqNewsArticle", rid, code, aid, [], skippable=True))
        except Exception:
            ok = False
        if not ok:
            with self._news_lock:
                self._news_article_reqs.pop(rid, None)
            return ""
        ev.wait(timeout=max(0.2, min(float(timeout_sec or 3.5), 6.0)))
        with self._news_lock:
            done = self._news_article_reqs.pop(rid, entry)
        return str(done.get("text") or "").strip()

    def _on_ib_news_article(self, req_id: int, article_type: int, article_text: str) -> None:
        """IBKR newsArticle 回调：严格核对连接 epoch，仅接收纯文本/HTML（article_type == 0）。"""
        rid = int(req_id or 0)
        with self._news_lock:
            entry = self._news_article_reqs.get(rid)
            if entry is None or entry.get("epoch") != self._news_conn_epoch:
                return
            if int(article_type or 0) == 0 and article_text:
                entry["text"] = str(article_text)
            ev = entry.get("event")
        if ev is not None:
            ev.set()

    def _handle_ib_news_error(self, req_id: int, code: int, message: str) -> bool:
        """在 on_ib_error 最顶端隔离新闻错误：绝不落入订单错误或 354 全局延时升级。"""
        rid = int(req_id)
        err_code = int(code)
        # 100 pacing 必须放行回主监控触发全局限流保护
        if err_code == 100:
            return False
        # 单篇正文请求错误优先独立消费：绝不误降级整路 BroadTape 实时订阅
        with self._news_lock:
            art_entry = self._news_article_reqs.pop(rid, None)
        if art_entry is not None:
            art_entry["error"] = f"{err_code}: {str(message or '')[:120]}"
            ev = art_entry.get("event")
            if ev is not None:
                ev.set()
            return True
        with self._news_lock:
            polled_meta = self._news_poll_reqs.pop(rid, None)
            if polled_meta is not None:
                self._news_poll_errors += 1
                self._news_poll_last_err = f"{err_code}: {str(message or '')[:120]}"
                if not self._news_poll_reqs:
                    self._update_poll_terminal_state_locked()
                    self._news_poll_done_ev.set()
        if polled_meta is not None:
            log.info("查 IBKR 新闻标题被拒（code=%s）: %s", err_code, message)
            return True
        is_news_rid = rid >= NEWS_REQ_ID_BASE
        with self._news_lock:
            meta = self._news_req_map.get(rid)
        if not is_news_rid and meta is None:
            return False
        # 已取消的迟到回报静默消费
        if err_code in {300, 10168}:
            return True
        cancel_rid: int | None = None
        should_fallback = False
        with self._news_lock:
            if meta is not None:
                _ep, pcode, tier = meta
                self._news_req_map.pop(rid, None)
                if self._news_active_codes.get(pcode) == rid:
                    self._news_active_codes.pop(pcode, None)
                    cancel_rid = rid
                self._news_degraded[pcode] = f"{err_code}: {str(message or '')[:120]}"
                if tier == "paid" and not self._news_active_codes:
                    should_fallback = True
                log.info("IBKR 新闻源 %s 权限/订阅降级（code=%s），不影响主行情: %s", pcode, err_code, message)
        if cancel_rid is not None:
            try:
                self._send("cancelMktData", cancel_rid, skippable=False)
            except Exception:
                pass
        if should_fallback:
            self._news_subscribe_best_ladder()
        return True

    def drain_ib_news(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """只读窄接口：排空 IBKR 实时新闻队列并返回当前新闻通道档位状态。"""
        with self._news_lock:
            items = list(self._news_queue)
            self._news_queue.clear()
            active_codes = sorted(self._news_active_codes.keys())
            auth_polled = [c for c, _ in self._news_authorized if c in POLL_IB_PROVIDERS]
            poll_state = self._news_poll_state
            poll_ok = poll_state == "ok" and bool(self._news_poll_round_codes)
            polled_codes = list(self._news_poll_round_codes) if poll_ok else []
            has_paid = any(code in PAID_IB_PROVIDERS for code in active_codes) or poll_ok
            tier = "paid" if has_paid else ("free" if active_codes else "idle")
            status = {
                "tier": tier,
                "active_codes": active_codes,
                "polled_codes": polled_codes,
                "poll_authorized_codes": auth_polled,
                "poll_state": poll_state,
                "poll_error": self._news_poll_last_err,
                "poll_round_codes": list(self._news_poll_round_codes),
                "authorized_codes": [c for c, _ in self._news_authorized],
                "degraded": dict(self._news_degraded),
                "dropped": int(self._news_dropped),
            }
        return items, status
