"""面板只读推送：SSE 集线器。

单向：服务端往页面推快照。不读客户端消息，不能下单。
鉴权在路由层做，和 /api/snapshot 同一套 cookie / Tailscale 头。

持仓快照是 event: snapshot。个股页打开时，同一条连接再推 event: stock
（行情和分时末根）。页面不靠整页轮询刷新分时。
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import queue
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

log = logging.getLogger("ibkr_engine")

STREAM_PATH = "/api/stream"
SNAPSHOT_PATH = "/api/snapshot"
STREAM_PROTOCOL = "ibkr-panel-sse-v1"
STREAM_PING_SEC = 15
FALLBACK_POLL_SEC = 30

# 这些字段每个 tick 都变，不算「业务数据更新」。
_STATUS_SKIP = frozenset({"last_heartbeat_utc", "request_stats"})


def hello_payload() -> dict[str, Any]:
    return {
        "protocol": STREAM_PROTOCOL,
        "fallback_poll_sec": FALLBACK_POLL_SEC,
        "ping_sec": STREAM_PING_SEC,
        "one_way": True,
        "snapshot_path": SNAPSHOT_PATH,
        "stock_event": "stock",
    }


def snapshot_fingerprint(snap: dict[str, Any]) -> str:
    """只对页面关心的业务字段做指纹。心跳计数变化不推；fills 若带预计算 digest 则 O(1) 复用。"""
    status = snap.get("status") or {}
    fills = snap.get("fills")
    fills_token = getattr(fills, "digest", None)
    payload = {
        "status": {k: status[k] for k in sorted(status) if k not in _STATUS_SKIP},
        "positions": snap.get("positions"),
        "open_orders": snap.get("open_orders"),
        "executions_today": snap.get("executions_today"),
        "fills": fills_token if fills_token is not None else fills,
        "fills_default_day": snap.get("fills_default_day"),
        "pnl": snap.get("pnl"),
        "account_cards": snap.get("account_cards"),
        "history": snap.get("history"),
        "greeks": snap.get("greeks"),
        "flex": snap.get("flex"),
        "reports": snap.get("reports"),
        "drafts": snap.get("drafts"),
        "messages": snap.get("messages"),
        "news_alerts": snap.get("news_alerts"),
    }
    raw = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def format_sse(event: str, data: Any) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    lines = [f"event: {event}"]
    for line in payload.splitlines() or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"


def parse_sse_block(raw: str) -> dict[str, Any]:
    event = "message"
    data_lines: list[str] = []
    for line in raw.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    blob = "\n".join(data_lines)
    data = json.loads(blob) if blob else None
    return {"event": event, "data": data}


def _offer(q: queue.Queue, item: dict[str, Any]) -> None:
    try:
        q.put_nowait(item)
        return
    except queue.Full:
        pass
    try:
        q.get_nowait()
    except queue.Empty:
        pass
    try:
        q.put_nowait(item)
    except queue.Full:
        pass


def stock_push_fingerprint(body: dict[str, Any]) -> str:
    """报价、分时末根或技术面指标变了才推。心跳式的更新时间不算。"""
    quote = body.get("quote") or {}
    live = body.get("live_bar") or {}
    tech = body.get("technical") if isinstance(body.get("technical"), dict) else None
    t_daily = tech.get("daily") if (tech and isinstance(tech.get("daily"), dict)) else None
    t_act = tech.get("active_timeframe") if (tech and isinstance(tech.get("active_timeframe"), dict)) else None
    holdings = body.get("holdings") if isinstance(body.get("holdings"), dict) else None
    h_orders = [
        (
            o.get("ib_order_id"),
            o.get("perm_id"),
            o.get("status"),
            o.get("qty"),
            o.get("remaining"),
            o.get("limit_price"),
            o.get("stop_price"),
        )
        for o in ((holdings or {}).get("orders") or [])
        if isinstance(o, dict)
    ]
    h_pos = [
        (p.get("con_id"), p.get("qty"), p.get("avg_cost"))
        for p in ((holdings or {}).get("positions") or [])
        if isinstance(p, dict)
    ]
    semantic = {
        "symbol": body.get("symbol"),
        "chart_view": body.get("chart_view"),
        "use_rth": body.get("use_rth"),
        "bars_rev": body.get("bars_rev"),
        "chart_status": body.get("chart_status"),
        "last": quote.get("last"),
        "bid": quote.get("bid"),
        "ask": quote.get("ask"),
        "high": quote.get("high"),
        "low": quote.get("low"),
        "volume": quote.get("volume"),
        "change": quote.get("change"),
        "ext_last": quote.get("ext_last"),
        "live_close": live.get("close") if isinstance(live, dict) else None,
        "live_high": live.get("high") if isinstance(live, dict) else None,
        "live_low": live.get("low") if isinstance(live, dict) else None,
        "live_time": live.get("time") if isinstance(live, dict) else None,
        "live_date": live.get("date") if isinstance(live, dict) else None,
        "holdings_fp": (h_pos, h_orders) if holdings is not None else None,
        "tech_fp": {
            "d": (t_daily.get("score"), t_daily.get("rsi14"), t_daily.get("boll_pb"), t_daily.get("as_of")) if t_daily else None,
            "a": (
                t_act.get("timeframe"),
                t_act.get("score"),
                t_act.get("rsi14"),
                t_act.get("rsi6"),
                t_act.get("boll_pb"),
                t_act.get("as_of"),
            )
            if t_act
            else None,
        },
    }
    raw = json.dumps(semantic, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class SnapshotHub:
    """线程安全。多个页面各拿一个队列。关掉一个不影响其它。"""

    def __init__(self, engine) -> None:
        self.engine = engine
        self._subs: list[queue.Queue] = []
        self._lock = threading.Lock()
        self._last_fp: str | None = None
        self._detail_watch: dict[str, Any] | None = None
        self._last_stock_fp: str | None = None
        self._detail_bars_rev: str | None = None
        self._detail_chart_status: str | None = None

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=8)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subs)

    def current_snapshot(self) -> dict[str, Any]:
        return self.engine.snapshot()

    def publish_if_changed(self, *, force: bool = False) -> bool:
        with self._lock:
            has_subs = bool(self._subs)
        if not force and not has_subs:
            return False
        snap = self.engine.snapshot()
        fp = snapshot_fingerprint(snap)
        if not force and fp == self._last_fp:
            return False
        self._last_fp = fp
        item = {"event": "snapshot", "data": snap}
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            _offer(q, item)
        log.info("panel stream publish subscribers=%s", len(subs))
        return True

    def watch_detail(
        self,
        symbol: str,
        chart: str,
        use_rth: int,
        watch_id: str = "",
        full: bool = False,
    ) -> None:
        """个股页打开或换周期时登记。离开页面用 clear_detail。"""
        watch = {
            "symbol": str(symbol or ""),
            "chart": str(chart or "day"),
            "use_rth": 0 if int(use_rth) == 0 else 1,
            "watch_id": str(watch_id or ""),
            "full": bool(full),
        }
        with self._lock:
            prev = self._detail_watch or {}
            same_stream = (
                prev.get("symbol") == watch["symbol"]
                and prev.get("chart") == watch["chart"]
                and prev.get("use_rth") == watch["use_rth"]
                and bool(prev.get("full")) == watch["full"]
            )
            if not same_stream:
                self._last_stock_fp = None
                self._detail_bars_rev = None
                self._detail_chart_status = None
            self._detail_watch = watch

    def detail_watch_info(self, symbol: str) -> dict[str, Any] | None:
        with self._lock:
            cur = self._detail_watch
            if not cur or cur.get("symbol") != symbol:
                return None
            return dict(cur)

    def clear_detail(self) -> None:
        with self._lock:
            self._detail_watch = None
            self._last_stock_fp = None
            self._detail_bars_rev = None
            self._detail_chart_status = None

    def clear_detail_if(self, symbol: str, watch_id: str = "") -> bool:
        """只取消这只（若带 watch_id 则只取消匹配的视图代数）。晚到的离开请求不误清同标的新视图。"""
        want_id = str(watch_id or "")
        with self._lock:
            cur = self._detail_watch
            if not cur or cur.get("symbol") != symbol:
                return False
            cur_id = str(cur.get("watch_id") or "")
            if want_id and cur_id and want_id != cur_id:
                return False
            self._detail_watch = None
            self._last_stock_fp = None
            self._detail_bars_rev = None
            self._detail_chart_status = None
            return True

    def is_detail_watching(self, symbol: str) -> bool:
        with self._lock:
            cur = self._detail_watch
            return bool(cur and cur.get("symbol") == symbol)

    def publish_detail_if_changed(self) -> bool:
        """和持仓快照同一条 SSE。有人订着、页面还开着，才续订并推 event: stock。"""
        with self._lock:
            watch = dict(self._detail_watch) if self._detail_watch else None
            nsubs = len(self._subs)
        if not watch or not watch.get("symbol") or nsubs <= 0:
            return False
        try:
            self.engine.broker.detail_want(
                watch["symbol"], 0, chart=watch["chart"], use_rth=watch["use_rth"]
            )
        except Exception:
            log.exception("个股推送续订失败")
        try:
            from ibkr_engine.stock_detail import build_stock_push

            payload = build_stock_push(
                self.engine,
                watch["symbol"],
                chart=watch["chart"],
                use_rth=watch["use_rth"],
                full=bool(watch.get("full")),
            )
        except Exception:
            log.exception("个股推送拼装失败")
            return False
        if not payload:
            return False
        rev = str(payload.get("bars_rev") or "")
        status = str(payload.get("chart_status") or "")
        with self._lock:
            prev_rev = self._detail_bars_rev
            prev_status = self._detail_chart_status
        include_chart = prev_rev is None or rev != prev_rev or status != (prev_status or "")
        body: dict[str, Any] = {
            "symbol": payload.get("symbol"),
            "chart_view": payload.get("chart_view"),
            "use_rth": payload.get("use_rth"),
            "quote": payload.get("quote") or {},
            "holdings": payload.get("holdings") or {},
            "bars_rev": rev,
            "chart_status": status,
            "live_bar": payload.get("live_bar"),
            "technical": payload.get("technical"),
        }
        if include_chart:
            body["chart"] = payload.get("chart") or {}
        fp = stock_push_fingerprint(body)
        with self._lock:
            if fp == self._last_stock_fp:
                return False
            self._last_stock_fp = fp
            self._detail_bars_rev = rev
            self._detail_chart_status = status
            subs = list(self._subs)
        item = {"event": "stock", "data": body}
        for q in subs:
            _offer(q, item)
        log.info("panel stream stock symbol=%s subscribers=%s", body.get("symbol"), len(subs))
        return True


async def _gone(is_disconnected: Callable) -> bool:
    out = is_disconnected()
    if inspect.isawaitable(out):
        return bool(await out)
    return bool(out)


async def sse_event_iter(
    hub: SnapshotHub,
    *,
    is_disconnected: Callable,
    ping_sec: float = STREAM_PING_SEC,
    poll_sec: float = 0.15,
) -> AsyncIterator[str]:
    """已鉴权连接的事件流。只 yield SSE 文本，不接收客户端指令。"""
    q = hub.subscribe()
    last_ping = time.monotonic()
    try:
        initial = hub.current_snapshot()
        last_fills_digest = getattr(initial.get("fills"), "digest", None)
        yield format_sse("hello", hello_payload())
        yield format_sse("snapshot", initial)
        while not await _gone(is_disconnected):
            try:
                item = q.get_nowait()
            except queue.Empty:
                now = time.monotonic()
                if now - last_ping >= ping_sec:
                    last_ping = now
                    yield format_sse("ping", {"ok": True})
                else:
                    await asyncio.sleep(poll_sec)
                continue
            ev_name = item.get("event") or "snapshot"
            data = item.get("data")
            if ev_name == "snapshot" and isinstance(data, dict):
                cur_digest = getattr(data.get("fills"), "digest", None)
                if cur_digest and cur_digest == last_fills_digest:
                    slim = {k: v for k, v in data.items() if k != "fills"}
                    slim["fills_omitted"] = True
                    data = slim
                elif cur_digest:
                    last_fills_digest = cur_digest
            yield format_sse(ev_name, data)
    finally:
        hub.unsubscribe(q)
