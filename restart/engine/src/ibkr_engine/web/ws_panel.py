"""面板只读 WebSocket 推送集线器（ADR-0012）。

单向业务快照 + 选股/持仓报价 + 个股分时推送；客户端仅允许发送心跳 `pong` 与视图声明 `sync`
（可见性、`desk`、`watchlist`、`detail`），严禁经由本连接触发任何交易或账户写操作。
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from ibkr_engine.constants import PANEL_AUTH_TAILSCALE
from ibkr_engine.web.auth import check_panel_connection_gate, is_loopback_client, socket_peer_host
from ibkr_engine.web.push import snapshot_fingerprint, stock_push_fingerprint

log = logging.getLogger("ibkr_engine")

WS_PANEL_PATH = "/api/ws/panel"
WS_PROTOCOL = "ibkr-panel-ws-v1"
MAX_WS_FRAME_BYTES = 16384
MAX_DESK_SYMBOLS = 40
MAX_INBOUND_PER_WINDOW = 60
INBOUND_WINDOW_SEC = 10.0
WS_CLOSE_VIOLATION = 1008  # 超大帧、非法动作：网页收到就停，不再重连
WS_CLOSE_TOO_FAST = 1013  # 发太快：网页会自动重连，重连第一帧带完整的最后状态

WS_PING_INTERVAL_SEC = 15.0
WS_VISIBLE_TIMEOUT_SEC = 30.0
WS_HIDDEN_TIMEOUT_SEC = 90.0
WS_HIDDEN_HYSTERESIS_SEC = 10.0
WS_DISCONNECT_DEBOUNCE_SEC = 3.0
WS_COALESCE_SEC = 0.25
WS_SNAPSHOT_MIN_INTERVAL_SEC = 0.5
WS_IDLE_POLL_SEC = 0.5
WS_QUEUE_MAX = 8

_ALLOWED_CLIENT_TYPES = frozenset({"sync", "pong"})


@dataclass(frozen=True)
class PanelWsDeps:
    """严格只读视图与行情租约边界：禁止持有 Engine 或 trading.* 写能力。"""

    cfg: Any
    snapshot: Callable[[], dict[str, Any]]
    desk_quotes: Callable[[list[str] | None], dict[str, Any]]
    set_desk_market_data: Callable[..., dict[str, Any]]
    set_watchlist_page_active: Callable[..., dict[str, Any]]
    detail_want: Callable[..., None]
    detail_release: Callable[[str], Any]
    build_stock_push: Callable[..., dict[str, Any] | None]
    is_http_detail_watching: Callable[[str], bool]
    normalize_symbol: Callable[[Any], str | None]
    set_option_chain_viewport: Callable[..., dict[str, Any]] | None = None
    release_option_chain_viewport: Callable[[str], Any] | None = None
    build_option_chain_push: Callable[..., dict[str, Any] | None] | None = None


def valid_panel_ws_origin(cfg: Any, websocket: WebSocket) -> bool:
    """CSWSH 握手拦截：同源 + 浏览器头校验，兼容 Tailscale Serve HTTPS 反代。"""
    sec_site = str(websocket.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_site and sec_site not in {"same-origin", "none"}:
        return False
    origin_raw = str(websocket.headers.get("origin") or "").strip()
    host = str(websocket.headers.get("host") or getattr(websocket.url, "netloc", "") or "").strip().lower()
    ws_scheme = str(getattr(websocket.url, "scheme", "ws") or "ws").strip().lower()
    xfp = str(websocket.headers.get("x-forwarded-proto") or "").strip().lower()
    if origin_raw:
        if origin_raw.lower() == "null":
            return False
        parsed = urlsplit(origin_raw)
        o_scheme = str(parsed.scheme or "").strip().lower()
        o_host = str(parsed.netloc or "").strip().lower()
        if not o_host or (host and o_host != host):
            return False
        if ws_scheme == "wss":
            return o_scheme == "https"
        if o_scheme == "http":
            return True
        allow_https_proxy = xfp == "https" or getattr(cfg, "panel_auth", "") == PANEL_AUTH_TAILSCALE
        return bool(allow_https_proxy and o_scheme == "https")
    if sec_site in {"same-origin", "none"}:
        return True
    return is_loopback_client(socket_peer_host(websocket))


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str, separators=(",", ":"))


def _quotes_fingerprint(body: dict[str, Any]) -> str:
    if not isinstance(body, dict):
        return _json_dumps(body)
    clean: dict[str, Any] = {}
    for k, v in body.items():
        if k == "quote_ts":
            continue
        if k in {"rows", "indices"} and isinstance(v, list):
            clean[k] = [
                {rk: rv for rk, rv in r.items() if rk != "quote_ts"} if isinstance(r, dict) else r
                for r in v
            ]
        else:
            clean[k] = v
    return _json_dumps(clean)


def _norm_tab_id(raw: Any, fallback: str) -> str:
    s = str(raw or "").strip()[:48]
    return s or fallback


def _offer_bounded(q: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
    """有界发送队列，优先淘汰同类型旧消息再回退丢最老项，防止慢客户端积压 OOM。"""
    ev_type = item.get("type")
    if q.full():
        kept: list[dict[str, Any]] = []
        dropped_same = False
        while not q.empty():
            old = q.get_nowait()
            if not dropped_same and old.get("type") == ev_type:
                dropped_same = True
                continue
            kept.append(old)
        if not dropped_same and kept:
            kept.pop(0)
        for k in kept:
            try:
                q.put_nowait(k)
            except asyncio.QueueFull:
                break
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:
        pass


@dataclass
class _WsConn:
    conn_id: str
    tab_id: str
    conn_gen: int
    websocket: WebSocket | None
    last_pong_at: float
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=WS_QUEUE_MAX))
    visible: bool = True
    hidden_since: float | None = None
    hysteresis_expired: bool = False
    desk: dict[str, Any] = field(
        default_factory=lambda: {"active": False, "symbols": [], "indices": False, "book": ""}
    )
    watchlist_active: bool = False
    detail: dict[str, Any] | None = None
    option_chain: dict[str, Any] | None = None
    baseline_sent: bool = False
    last_snap_fp: str | None = None
    last_fills_digest: Any = None
    last_quotes_fp: str | None = None
    last_stock_fp: str | None = None
    last_options_fp: str | None = None
    last_bars_rev: str | None = None
    last_chart_status: str | None = None
    msg_hits: deque[float] = field(default_factory=deque)
    close_code: int = WS_CLOSE_VIOLATION
    closed: bool = False


class PanelWsHub:
    """只读 WebSocket 推送与标签页租约总控。"""

    def __init__(
        self,
        deps: PanelWsDeps,
        *,
        clock: Callable[[], float] | None = None,
        ping_interval_sec: float = WS_PING_INTERVAL_SEC,
        visible_timeout_sec: float = WS_VISIBLE_TIMEOUT_SEC,
        hidden_timeout_sec: float = WS_HIDDEN_TIMEOUT_SEC,
        hidden_hysteresis_sec: float = WS_HIDDEN_HYSTERESIS_SEC,
        disconnect_debounce_sec: float = WS_DISCONNECT_DEBOUNCE_SEC,
        coalesce_sec: float = WS_COALESCE_SEC,
        snapshot_interval_sec: float | None = None,
    ) -> None:
        self.deps = deps
        self._clock = clock or time.monotonic
        self.ping_interval_sec = float(ping_interval_sec)
        self.visible_timeout_sec = float(visible_timeout_sec)
        self.hidden_timeout_sec = float(hidden_timeout_sec)
        self.hidden_hysteresis_sec = float(hidden_hysteresis_sec)
        self.disconnect_debounce_sec = float(disconnect_debounce_sec)
        self.coalesce_sec = float(coalesce_sec)
        if snapshot_interval_sec is not None:
            self.snapshot_interval_sec = float(snapshot_interval_sec)
        elif abs(self.coalesce_sec - WS_COALESCE_SEC) < 1e-9:
            self.snapshot_interval_sec = WS_SNAPSHOT_MIN_INTERVAL_SEC
        else:
            self.snapshot_interval_sec = max(self.coalesce_sec, self.coalesce_sec * 2.0)

        self._conn_seq = 0
        self._tab_gen: dict[str, int] = {}
        self._conns: dict[str, _WsConn] = {}
        self._pending_cleanup: dict[str, asyncio.Task[None]] = {}
        self._pending_detail: dict[str, str] = {}
        self._dirty = asyncio.Event()
        self._dirty_pending = False
        self._pump_lock = asyncio.Lock()
        self._last_pump_at = 0.0
        self._last_snap_pump_at = 0.0
        self._snap_deferred = False
        self._pump_task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping = False
        try:
            sig = inspect.signature(deps.desk_quotes)
            self._quotes_accepts_book = "book_symbol" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
        except (TypeError, ValueError):
            self._quotes_accepts_book = False

    def active_connection_count(self) -> int:
        return len(self._conns)

    def visible_subscriber_count(self) -> int:
        return sum(1 for c in self._conns.values() if c.visible and not c.hysteresis_expired)

    def has_active_tab(self, tab_id: str) -> bool:
        tid = str(tab_id or "").strip()[:48]
        if not tid:
            return False
        if tid in self._pending_cleanup:
            return True
        return any(c.tab_id == tid and not c.hysteresis_expired for c in self._conns.values())

    def watched_detail_symbols(self) -> set[str]:
        out: set[str] = set()
        for c in self._conns.values():
            if c.detail and not c.hysteresis_expired and c.detail.get("symbol"):
                out.add(str(c.detail["symbol"]))
        for sym in self._pending_detail.values():
            if sym:
                out.add(sym)
        return out

    def is_detail_watching(self, symbol: str) -> bool:
        watched = self.watched_detail_symbols()
        if not str(symbol or "").strip():
            return bool(watched)
        sym = (self.deps.normalize_symbol(symbol) or "").strip()
        return bool(sym and sym in watched)

    def notify_dirty(self) -> None:
        self._dirty_pending = True
        self._dirty.set()

    def notify_dirty_threadsafe(self) -> None:
        """供 IB 回调线程即时唤醒推送循环；无连接或已置脏时 O(1) 返回，绝不丢尾帧。"""
        if self._stopping or not self._conns or self._dirty_pending:
            return
        self._dirty_pending = True
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(self._dirty.set)
                return
            except RuntimeError:
                pass
        try:
            self._dirty.set()
        except Exception:
            pass

    def ensure_started(self) -> None:
        if self._stopping:
            return
        if self._pump_task is not None and not self._pump_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._loop = loop
        self._pump_task = loop.create_task(self._pump_loop())

    async def stop(self) -> None:
        self._stopping = True
        self._dirty.set()
        pending_tasks = list(self._pending_cleanup.values())
        self._pending_cleanup.clear()
        self._pending_detail.clear()
        for task in pending_tasks:
            task.cancel()
        if pending_tasks:
            await asyncio.gather(*pending_tasks, return_exceptions=True)
        if self._pump_task is not None:
            self._pump_task.cancel()
            try:
                await self._pump_task
            except (asyncio.CancelledError, Exception):
                pass
            self._pump_task = None

    def register_connection(self, websocket: WebSocket | None, *, tab_id: str = "") -> _WsConn:
        self._conn_seq += 1
        conn_id = f"ws_{self._conn_seq}"
        tid = _norm_tab_id(tab_id, conn_id)
        gen = self._tab_gen.get(tid, 0) + 1
        self._tab_gen[tid] = gen
        pending = self._pending_cleanup.pop(tid, None)
        if pending is not None and not pending.done():
            pending.cancel()
        self._pending_detail.pop(tid, None)
        conn = _WsConn(
            conn_id=conn_id,
            tab_id=tid,
            conn_gen=gen,
            websocket=websocket,
            last_pong_at=self._clock(),
        )
        self._conns[conn_id] = conn
        return conn

    async def unregister_connection(self, conn: _WsConn) -> None:
        conn.closed = True
        self._conns.pop(conn.conn_id, None)
        tid = conn.tab_id
        if self._stopping:
            prev = self._pending_cleanup.pop(tid, None)
            if prev is not None and not prev.done():
                prev.cancel()
            self._pending_detail.pop(tid, None)
            return
        same_tab_live = any(c.tab_id == tid for c in self._conns.values())
        if same_tab_live or conn.conn_gen != self._tab_gen.get(tid):
            return
        detail_sym = str((conn.detail or {}).get("symbol") or "")
        if detail_sym:
            self._pending_detail[tid] = detail_sym
        prev = self._pending_cleanup.pop(tid, None)
        if prev is not None and not prev.done():
            prev.cancel()

        async def _debounced_release() -> None:
            try:
                if self.disconnect_debounce_sec > 0:
                    await asyncio.sleep(self.disconnect_debounce_sec)
                if self._stopping:
                    return
                if conn.conn_gen != self._tab_gen.get(tid):
                    return
                if any(c.tab_id == tid for c in self._conns.values()):
                    return
                self._pending_detail.pop(tid, None)
                await asyncio.to_thread(self._release_tab_leases_sync, tid, detail_sym)
            except asyncio.CancelledError:
                return
            finally:
                try:
                    cur = asyncio.current_task()
                except RuntimeError:
                    cur = None
                if cur is not None and self._pending_cleanup.get(tid) is cur:
                    self._pending_cleanup.pop(tid, None)

        if self.disconnect_debounce_sec <= 0:
            self._pending_detail.pop(tid, None)
            await asyncio.to_thread(self._release_tab_leases_sync, tid, detail_sym)
            return
        self._pending_cleanup[tid] = asyncio.create_task(_debounced_release())

    def _detail_held_elsewhere(self, sym: str, *, exclude_conn_id: str = "") -> bool:
        if not sym:
            return False
        if self.deps.is_http_detail_watching(sym):
            return True
        for cid, c in self._conns.items():
            if cid == exclude_conn_id or c.hysteresis_expired:
                continue
            if c.detail and c.detail.get("symbol") == sym:
                return True
        return sym in self._pending_detail.values()

    def _release_tab_leases_sync(self, tid: str, detail_sym: str) -> None:
        try:
            self.deps.set_desk_market_data(active=False, symbols=[], indices=False, book="", tab_id=tid)
        except Exception:
            log.exception("WS 断线清理 desk 租约失败 tab_id=%s", tid)
        try:
            self.deps.set_watchlist_page_active(False, tab_id=tid)
        except Exception:
            log.exception("WS 断线清理 watchlist 租约失败 tab_id=%s", tid)
        if detail_sym and not self._detail_held_elsewhere(detail_sym):
            try:
                self.deps.detail_release(detail_sym)
            except Exception:
                log.exception("WS 断线清理个股流失败 symbol=%s", detail_sym)
        if callable(self.deps.release_option_chain_viewport):
            try:
                self.deps.release_option_chain_viewport(f"{tid}_chain_tab")
            except Exception:
                log.exception("WS 断线清理期权视口租约失败 tab_id=%s", tid)

    def _apply_conn_leases_sync(self, conn: _WsConn, prev_detail_sym: str = "", prev_had_opt: bool = False) -> None:
        tid = conn.tab_id
        if conn.hysteresis_expired:
            self._release_tab_leases_sync(tid, prev_detail_sym or str((conn.detail or {}).get("symbol") or ""))
            return
        desk = conn.desk
        try:
            self.deps.set_desk_market_data(
                active=bool(desk.get("active")),
                symbols=list(desk.get("symbols") or []),
                indices=bool(desk.get("indices")),
                book=str(desk.get("book") or ""),
                tab_id=tid,
            )
        except Exception:
            log.exception("WS 同步 desk 租约失败 tab_id=%s", tid)
        try:
            self.deps.set_watchlist_page_active(bool(conn.watchlist_active), tab_id=tid)
        except Exception:
            log.exception("WS 同步 watchlist 租约失败 tab_id=%s", tid)
        cur_sym = str((conn.detail or {}).get("symbol") or "")
        if prev_detail_sym and prev_detail_sym != cur_sym:
            if not self._detail_held_elsewhere(prev_detail_sym, exclude_conn_id=conn.conn_id):
                try:
                    self.deps.detail_release(prev_detail_sym)
                except Exception:
                    log.exception("WS 切换个股释放旧流失败 symbol=%s", prev_detail_sym)
        if conn.detail and cur_sym:
            try:
                self.deps.detail_want(
                    cur_sym,
                    0,
                    chart=str(conn.detail.get("chart") or "day"),
                    use_rth=int(conn.detail.get("use_rth", 1)),
                )
            except Exception:
                log.exception("WS 登记个股详情流失败 symbol=%s", cur_sym)
        if conn.option_chain and callable(self.deps.set_option_chain_viewport):
            oc = dict(conn.option_chain)
            takeover = bool(oc.get("takeover", True))
            conn.option_chain["takeover"] = False
            try:
                self.deps.set_option_chain_viewport(
                    tab_id=tid,
                    symbol=str(oc["symbol"]),
                    expiry=str(oc.get("expiry") or ""),
                    center_strike=float(oc.get("center_strike") or 0.0),
                    window=int(oc.get("window") or 10),
                    takeover=takeover,
                )
            except Exception:
                log.exception("WS 同步期权视口租约失败 tab_id=%s symbol=%s", tid, oc.get("symbol"))
        elif prev_had_opt and not conn.option_chain and callable(self.deps.release_option_chain_viewport):
            try:
                self.deps.release_option_chain_viewport(f"{tid}_chain_tab")
            except Exception:
                log.exception("WS 释放期权视口租约失败 tab_id=%s", tid)

    def check_hysteresis_and_timeouts(self) -> list[_WsConn]:
        """检查后台迟滞到期释放与心跳超时断连；不阻塞且空转零外部调用。"""
        now = self._clock()
        timed_out: list[_WsConn] = []
        to_release: list[tuple[str, str]] = []
        for conn in list(self._conns.values()):
            timeout_lim = self.visible_timeout_sec if conn.visible else self.hidden_timeout_sec
            if now - conn.last_pong_at > timeout_lim:
                timed_out.append(conn)
                continue
            if not conn.visible and not conn.hysteresis_expired and conn.hidden_since is not None:
                if now - conn.hidden_since >= self.hidden_hysteresis_sec:
                    conn.hysteresis_expired = True
                    detail_sym = str((conn.detail or {}).get("symbol") or "")
                    to_release.append((conn.tab_id, detail_sym))
        for tid, detail_sym in to_release:
            self._release_tab_leases_sync(tid, detail_sym)
        return timed_out

    def _allow_inbound(self, conn: _WsConn) -> bool:
        now = self._clock()
        cutoff = now - INBOUND_WINDOW_SEC
        while conn.msg_hits and conn.msg_hits[0] < cutoff:
            conn.msg_hits.popleft()
        if len(conn.msg_hits) >= MAX_INBOUND_PER_WINDOW:
            return False
        conn.msg_hits.append(now)
        return True

    def _parse_sync_msg(self, conn: _WsConn, msg: dict[str, Any]) -> tuple[bool, bool, str, bool]:
        """校验并合并客户端 sync 声明。返回 (ok, view_changed, prev_detail_sym, prev_had_opt)。"""
        now = self._clock()
        view_changed = False
        prev_detail_sym = str((conn.detail or {}).get("symbol") or "")
        prev_had_opt = bool(conn.option_chain)
        if "tab_id" in msg and conn.tab_id == conn.conn_id:
            new_tid = _norm_tab_id(msg.get("tab_id"), conn.tab_id)
            if new_tid != conn.tab_id:
                old_tid = conn.tab_id
                conn.tab_id = new_tid
                gen = self._tab_gen.get(new_tid, 0) + 1
                self._tab_gen[new_tid] = gen
                conn.conn_gen = gen
                pending = self._pending_cleanup.pop(new_tid, None)
                if pending is not None and not pending.done():
                    pending.cancel()
                self._pending_detail.pop(new_tid, None)
                self._tab_gen.pop(old_tid, None)
        if "visible" in msg:
            vis = bool(msg.get("visible"))
            if vis != conn.visible:
                conn.visible = vis
                if vis:
                    conn.hidden_since = None
                    if conn.hysteresis_expired:
                        conn.hysteresis_expired = False
                        conn.last_snap_fp = None
                        conn.last_quotes_fp = None
                        conn.last_stock_fp = None
                        conn.last_options_fp = None
                        view_changed = True
                else:
                    conn.hidden_since = now
        if "desk" in msg:
            raw_desk = msg.get("desk")
            if raw_desk is not None and not isinstance(raw_desk, dict):
                return False, False, prev_detail_sym, prev_had_opt
            d = raw_desk or {}
            cleaned: list[str] = []
            for raw_sym in (d.get("symbols") or [])[: MAX_DESK_SYMBOLS * 2]:
                sym = self.deps.normalize_symbol(raw_sym)
                if sym and sym not in cleaned:
                    cleaned.append(sym)
                    if len(cleaned) >= MAX_DESK_SYMBOLS:
                        break
            raw_book = d.get("book") or ""
            norm_book = (self.deps.normalize_symbol(raw_book) or "") if raw_book else ""
            next_desk = {
                "active": bool(d.get("active")),
                "symbols": cleaned,
                "indices": bool(d.get("indices")),
                "book": norm_book,
            }
            if next_desk != conn.desk:
                conn.desk = next_desk
                conn.last_quotes_fp = None
                view_changed = True
        if "watchlist" in msg:
            raw_wl = msg.get("watchlist")
            if raw_wl is not None and not isinstance(raw_wl, dict):
                return False, False, prev_detail_sym, prev_had_opt
            next_wl = bool((raw_wl or {}).get("active"))
            if next_wl != conn.watchlist_active:
                conn.watchlist_active = next_wl
                view_changed = True
        if "detail" in msg:
            raw_det = msg.get("detail")
            if raw_det is None:
                next_det = None
            elif isinstance(raw_det, dict):
                det_sym = self.deps.normalize_symbol(raw_det.get("symbol"))
                if not det_sym:
                    next_det = None
                else:
                    use_rth = 0 if int(raw_det.get("use_rth", 1) or 0) == 0 else 1
                    chart = str(raw_det.get("chart") or "day").strip()[:24] or "day"
                    next_det = {
                        "symbol": det_sym,
                        "chart": chart,
                        "use_rth": use_rth,
                        "full": bool(raw_det.get("full")),
                    }
            else:
                return False, False, prev_detail_sym, prev_had_opt
            if next_det != conn.detail:
                conn.detail = next_det
                conn.last_stock_fp = None
                conn.last_bars_rev = None
                conn.last_chart_status = None
                view_changed = True
        if "option_chain" in msg:
            raw_oc = msg.get("option_chain")
            if raw_oc is None:
                next_oc = None
            elif isinstance(raw_oc, dict):
                oc_sym = self.deps.normalize_symbol(raw_oc.get("symbol"))
                if not oc_sym:
                    next_oc = None
                else:
                    exp_clean = str(raw_oc.get("expiry") or "").replace("-", "").strip()
                    if exp_clean and (len(exp_clean) != 8 or not exp_clean.isdigit()):
                        return False, False, prev_detail_sym, prev_had_opt
                    try:
                        cs = float(raw_oc.get("center_strike") or 0.0)
                    except (TypeError, ValueError):
                        return False, False, prev_detail_sym, prev_had_opt
                    if cs != cs or cs < 0 or cs > 1e7:
                        return False, False, prev_detail_sym, prev_had_opt
                    try:
                        win = max(4, min(16, int(raw_oc.get("window") or 10)))
                    except (TypeError, ValueError):
                        return False, False, prev_detail_sym, prev_had_opt
                    next_oc = {
                        "symbol": oc_sym,
                        "expiry": exp_clean,
                        "center_strike": round(cs, 4),
                        "window": win,
                        "takeover": bool(raw_oc.get("takeover", True)),
                    }
            else:
                return False, False, prev_detail_sym, prev_had_opt
            if next_oc != conn.option_chain or (next_oc and next_oc.get("takeover")):
                conn.option_chain = next_oc
                conn.last_options_fp = None
                view_changed = True
        return True, view_changed, prev_detail_sym, prev_had_opt

    async def handle_client_frame(self, conn: _WsConn, raw_text: str) -> tuple[bool, bool]:
        """处理单个合法客户端帧。返回 (accepted, should_pump_immediately)。"""
        if len(raw_text.encode("utf-8")) > MAX_WS_FRAME_BYTES:
            return False, False
        try:
            obj = json.loads(raw_text)
        except Exception:
            return False, False
        if not isinstance(obj, dict):
            return False, False
        mtype = str(obj.get("type") or "").strip()
        if mtype not in _ALLOWED_CLIENT_TYPES:
            return False, False
        if not self._allow_inbound(conn):
            conn.close_code = WS_CLOSE_TOO_FAST
            log.warning("WS 入站超过 %d 帧/%.0f 秒，断开让网页重连 conn_id=%s", MAX_INBOUND_PER_WINDOW, INBOUND_WINDOW_SEC, conn.conn_id)
            return False, False
        conn.last_pong_at = self._clock()
        if mtype == "pong":
            return True, False
        ok, view_changed, prev_detail_sym, prev_had_opt = self._parse_sync_msg(conn, obj)
        if not ok:
            return False, False
        if view_changed and not conn.hysteresis_expired:
            await asyncio.to_thread(self._apply_conn_leases_sync, conn, prev_detail_sym, prev_had_opt)
        if "seq" in obj:
            _offer_bounded(conn.queue, {"type": "sync_ack", "seq": obj.get("seq"), "ok": True})
        return True, bool(view_changed and conn.visible and not conn.hysteresis_expired)

    async def pump_once(self, *, force: bool = False, include_snapshot: bool = True) -> bool:
        """检查可见订阅者并计算推送。无 visible 连接时零快照/报价计算 (`O(0)`)。"""
        async with self._pump_lock:
            timed_out = await asyncio.to_thread(self.check_hysteresis_and_timeouts)
            for c in timed_out:
                if c.websocket is not None:
                    try:
                        await c.websocket.close(code=1001)
                    except Exception:
                        pass
            active_vis = [c for c in self._conns.values() if c.visible and not c.hysteresis_expired and not c.closed]
            if not active_vis:
                return False
            self._last_pump_at = self._clock()
            pushed = False

            need_snap = (
                force
                or include_snapshot
                or any(c.baseline_sent and not c.last_snap_fp for c in active_vis)
            )
            if need_snap:
                snap = await asyncio.to_thread(self.deps.snapshot)
                snap_fp = snapshot_fingerprint(snap)
                self._last_snap_pump_at = self._last_pump_at
                for c in active_vis:
                    if not c.baseline_sent:
                        continue
                    if force or snap_fp != c.last_snap_fp:
                        c.last_snap_fp = snap_fp
                        _offer_bounded(c.queue, {"type": "snapshot", "data": snap})
                        pushed = True

            # 2) 按选股/持仓订阅行与 book 标的分组聚合并行去重查询 desk_quotes
            quotes_cache: dict[tuple[tuple[str, ...], str], dict[str, Any]] = {}
            for c in active_vis:
                d = c.desk
                if not (d.get("active") or d.get("symbols") or d.get("indices") or d.get("book")):
                    continue
                syms = tuple(d.get("symbols") or ())
                book_sym = str(d.get("book") or "")
                q_key = (syms, book_sym)
                q_body = quotes_cache.get(q_key)
                if q_body is None:
                    if self._quotes_accepts_book:
                        q_body = await asyncio.to_thread(
                            self.deps.desk_quotes,
                            list(syms) or None,
                            book_symbol=book_sym,
                        )
                    else:
                        q_body = await asyncio.to_thread(self.deps.desk_quotes, list(syms) or None)
                    quotes_cache[q_key] = q_body
                q_fp = _quotes_fingerprint(q_body)
                if force or q_fp != c.last_quotes_fp:
                    c.last_quotes_fp = q_fp
                    _offer_bounded(c.queue, {"type": "quotes", "data": q_body})
                    pushed = True

            # 3) 按个股详情视图元组去重构建 stock push
            stock_cache: dict[tuple[str, str, int, bool], dict[str, Any] | None] = {}
            for c in active_vis:
                det = c.detail
                if not det or not det.get("symbol"):
                    continue
                key = (
                    str(det["symbol"]),
                    str(det.get("chart") or "day"),
                    int(det.get("use_rth", 1)),
                    bool(det.get("full")),
                )
                if key not in stock_cache:
                    await asyncio.to_thread(self.deps.detail_want, key[0], 0, chart=key[1], use_rth=key[2])
                    stock_cache[key] = await asyncio.to_thread(
                        self.deps.build_stock_push,
                        key[0],
                        chart=key[1],
                        use_rth=key[2],
                        full=key[3],
                    )
                payload = stock_cache[key]
                if not payload:
                    continue
                rev = str(payload.get("bars_rev") or "")
                status = str(payload.get("chart_status") or "")
                full_fp = stock_push_fingerprint(payload)
                if force or full_fp != c.last_stock_fp:
                    c.last_stock_fp = full_fp
                    _offer_bounded(
                        c.queue,
                        {
                            "type": "stock",
                            "data": payload,
                            "bars_rev": rev,
                            "chart_status": status,
                        },
                    )
                    pushed = True

            # 4) 纯内存只读推送活跃期权链视口（零 IB 阻塞，迟到 OI/Greeks/BBO 实时补齐）
            if callable(self.deps.build_option_chain_push):
                for c in active_vis:
                    oc = c.option_chain
                    if not oc or not oc.get("symbol"):
                        continue
                    opt_body = await asyncio.to_thread(
                        self.deps.build_option_chain_push,
                        tab_id=c.tab_id,
                        symbol=str(oc["symbol"]),
                        expiry=str(oc.get("expiry") or ""),
                        center_strike=float(oc.get("center_strike") or 0.0),
                        window=int(oc.get("window") or 10),
                    )
                    if not opt_body:
                        continue
                    fp_payload = {k: v for k, v in opt_body.items() if k != "fetched_at"}
                    opt_fp = _json_dumps(fp_payload)
                    if force or opt_fp != c.last_options_fp:
                        c.last_options_fp = opt_fp
                        _offer_bounded(c.queue, {"type": "options", "data": opt_body})
                        pushed = True
            return pushed

    async def _pump_loop(self) -> None:
        try:
            while not self._stopping:
                if self._conns and self.coalesce_sec > 0 and self._last_pump_at > 0:
                    since_last = self._clock() - self._last_pump_at
                    if since_last < self.coalesce_sec:
                        await asyncio.sleep(self.coalesce_sec - since_last)
                        if self._stopping:
                            break
                self._dirty_pending = False
                self._dirty.clear()
                if self._conns:
                    try:
                        now_pump = self._clock()
                        want_snap = (
                            self._last_snap_pump_at <= 0.0
                            or (now_pump - self._last_snap_pump_at) >= self.snapshot_interval_sec
                            or any(
                                c.visible and not c.hysteresis_expired and not c.closed and c.baseline_sent and not c.last_snap_fp
                                for c in self._conns.values()
                            )
                        )
                        await self.pump_once(force=False, include_snapshot=want_snap)
                        self._snap_deferred = not want_snap
                    except Exception:
                        log.exception("WS 推送 pump 异常")
                if not self._conns:
                    wait_sec = 2.0
                elif self._snap_deferred:
                    rem = self.snapshot_interval_sec - (self._clock() - self._last_snap_pump_at)
                    wait_sec = max(0.01, min(WS_IDLE_POLL_SEC, rem))
                else:
                    wait_sec = max(self.coalesce_sec, WS_IDLE_POLL_SEC)
                try:
                    await asyncio.wait_for(self._dirty.wait(), timeout=wait_sec)
                except asyncio.TimeoutError:
                    pass
        except asyncio.CancelledError:
            return

    def prepare_outbound_frame(self, conn: _WsConn, item: dict[str, Any]) -> tuple[str, Any, Any, Any, Any]:
        """在真正发送前执行基于客户端已确认基线的 delta 瘦身，避免背压丢包导致状态空洞。"""
        mtype = str(item.get("type") or "")
        if mtype == "snapshot":
            data = item.get("data")
            new_digest = None
            if isinstance(data, dict):
                cur_digest = getattr(data.get("fills"), "digest", None)
                if conn.baseline_sent and cur_digest and cur_digest == conn.last_fills_digest:
                    slim = {k: v for k, v in data.items() if k != "fills"}
                    slim["fills_omitted"] = True
                    data = slim
                new_digest = cur_digest or conn.last_fills_digest
            return "snapshot", {"type": "snapshot", "data": data}, new_digest, None, None
        if mtype == "stock":
            payload = item.get("data") or {}
            rev = str(item.get("bars_rev") or "")
            status = str(item.get("chart_status") or "")
            include_chart = conn.last_bars_rev is None or rev != conn.last_bars_rev or status != (conn.last_chart_status or "")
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
            return "stock", {"type": "stock", "data": body}, None, rev, status
        if mtype == "quotes":
            return "quotes", {"type": "quotes", "data": item.get("data") or {}}, None, None, None
        if mtype == "options":
            return "options", {"type": "options", "data": item.get("data") or {}}, None, None, None
        if mtype == "sync_ack":
            return "sync_ack", item, None, None, None
        return mtype, item, None, None, None


async def _send_loop(hub: PanelWsHub, conn: _WsConn, websocket: WebSocket) -> None:
    hello = {
        "type": "hello",
        "data": {
            "protocol": WS_PROTOCOL,
            "ping_sec": hub.ping_interval_sec,
            "connection_id": conn.conn_id,
            "tab_id": conn.tab_id,
            "one_way_business": True,
        },
    }
    await websocket.send_text(_json_dumps(hello))
    initial = await asyncio.to_thread(hub.deps.snapshot)
    conn.last_snap_fp = snapshot_fingerprint(initial)
    await websocket.send_text(_json_dumps({"type": "snapshot", "data": initial}))
    conn.baseline_sent = True
    conn.last_fills_digest = getattr(initial.get("fills"), "digest", None)

    last_ping = hub._clock()
    while not conn.closed:
        now = hub._clock()
        if now - last_ping >= hub.ping_interval_sec:
            last_ping = now
            await websocket.send_text(_json_dumps({"type": "ping", "ts": now}))
        wait_timeout = max(0.05, min(1.0, hub.ping_interval_sec - (hub._clock() - last_ping)))
        try:
            item = await asyncio.wait_for(conn.queue.get(), timeout=wait_timeout)
        except asyncio.TimeoutError:
            continue
        kind, payload, new_digest, new_rev, new_status = hub.prepare_outbound_frame(conn, item)
        await websocket.send_text(_json_dumps(payload))
        if kind == "snapshot" and new_digest is not None:
            conn.last_fills_digest = new_digest
        elif kind == "stock":
            conn.last_bars_rev = new_rev
            conn.last_chart_status = new_status


async def _recv_loop(hub: PanelWsHub, conn: _WsConn, websocket: WebSocket) -> None:
    while not conn.closed:
        frame = await websocket.receive()
        if frame.get("type") == "websocket.disconnect":
            return
        if frame.get("bytes") is not None:
            await websocket.close(code=WS_CLOSE_VIOLATION)
            return
        text = frame.get("text")
        if text is None:
            continue
        accepted, pump_now = await hub.handle_client_frame(conn, text)
        if not accepted:
            await websocket.close(code=conn.close_code)
            return
        if pump_now:
            await hub.pump_once(force=False)


def register_ws_panel_routes(app: FastAPI, deps: PanelWsDeps) -> PanelWsHub:
    """挂接 `/api/ws/panel` 只读长连接端点，并在 app.state.ws_hub 暴露集线器。"""
    hub = PanelWsHub(deps)
    app.state.ws_hub = hub

    @app.websocket(WS_PANEL_PATH)
    async def api_ws_panel(websocket: WebSocket):
        ok_gate, _actor = check_panel_connection_gate(deps.cfg, websocket)
        if not ok_gate:
            await websocket.close(code=4403)
            return
        if not valid_panel_ws_origin(deps.cfg, websocket):
            await websocket.close(code=4403)
            return
        await websocket.accept()
        hub.ensure_started()
        tab_id = str(websocket.query_params.get("tab_id") or "").strip()[:48]
        conn = hub.register_connection(websocket, tab_id=tab_id)
        send_task = asyncio.create_task(_send_loop(hub, conn, websocket))
        recv_task = asyncio.create_task(_recv_loop(hub, conn, websocket))
        try:
            done, pending = await asyncio.wait(
                {send_task, recv_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            for t in done:
                exc = t.exception()
                if exc is not None and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                    log.debug("WS 连接循环结束 conn_id=%s err=%s", conn.conn_id, exc)
        except WebSocketDisconnect:
            pass
        finally:
            conn.closed = True
            for t in (send_task, recv_task):
                if not t.done():
                    t.cancel()
            await asyncio.gather(send_task, recv_task, return_exceptions=True)
            await hub.unregister_connection(conn)

    return hub
