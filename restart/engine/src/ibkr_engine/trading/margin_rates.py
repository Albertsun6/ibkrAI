"""持仓正股买卖双边保证金比例低频缓存与后台串行探测（复用 probe_most_sides，不触碰真实报单）。

核心约束：
1. GET 只读内存缓存，绝不写 orderd 持久化队列；POST /refresh 经写门禁触发，且请求标的强制与当前 STK 持仓取交集。
2. 缓存键包含 (account_tag, account_mode, ib_port, con_id, pos_sign, symbol)，账户、合约或持仓方向变化自动失效。
3. 探测股数严格避免跨零混合（持多仓时卖侧探测股数 <= 持仓股数，持空仓时买侧探测股数 <= 空仓股数）。
4. 每次探测前检查 orderd 队列，若已有人工试算或委托在途则立即退让，确保人工操作优先。
"""

from __future__ import annotations

import logging
import math
import sqlite3
import threading
import time
from datetime import datetime
from typing import Any, Callable

from ibkr_engine.clock import UTC
from ibkr_engine.orderd.ask import account_tag
from ibkr_engine.orderd.client import read_status
from ibkr_engine.orderd.place import Place
from ibkr_engine.trading.flatten_max import clean_symbol
from ibkr_engine.trading.side_check import probe_most_sides

log = logging.getLogger("ibkr_engine.margin_rates")

SUCCESS_TTL_SEC = 300.0
COOLDOWN_TTL_SEC = 60.0
BUSY_DEFER_SEC = 8.0
MAX_BATCH = 20
STEP_SPACING_SEC = 0.5
MAX_CACHE_ENTRIES = 256


def _pos_sign(qty: float) -> int:
    if qty > 1e-9:
        return 1
    if qty < -1e-9:
        return -1
    return 0


def _orderd_busy(place: Place) -> bool:
    """只读检查 orderd 队列是否有等待或执行中的指令，存在则后台试算主动让路。"""
    if not place.ledger.exists():
        return False
    uri = f"file:{place.ledger}?mode=ro"
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=0.2)
        row = conn.execute(
            "SELECT 1 FROM commands WHERE state IN ('waiting', 'taken') LIMIT 1"
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def current_stk_holdings(rt: Any) -> dict[str, dict[str, Any]]:
    """提取当前账户实际持有的正股（STK，qty != 0），合并同标的多行并提取参考价。"""
    broker = getattr(rt, "broker", None)
    if broker is None or not callable(getattr(broker, "positions", None)):
        return {}
    try:
        raw_positions = list(broker.positions() or [])
    except Exception:
        raw_positions = []
    quote_px: dict[str, float] = {}
    if callable(getattr(broker, "quotes", None)):
        try:
            for q in broker.quotes() or []:
                sym = clean_symbol(getattr(q, "symbol", None) or (q.get("symbol") if isinstance(q, dict) else ""))
                last = getattr(q, "last", None) if not isinstance(q, dict) else q.get("last")
                if sym and last is not None and float(last) > 0:
                    quote_px[sym] = float(last)
        except Exception:
            pass

    agg: dict[str, dict[str, Any]] = {}
    for p in raw_positions:
        sec_type = str(getattr(p, "sec_type", "") or "").upper()
        if sec_type != "STK":
            continue
        sym = clean_symbol(getattr(p, "symbol", ""))
        qty = float(getattr(p, "qty", 0.0) or 0.0)
        if not sym or abs(qty) <= 1e-9:
            continue
        con_id = int(getattr(p, "con_id", 0) or 0)
        mp = float(getattr(p, "market_price", 0.0) or 0.0)
        avg = float(getattr(p, "avg_cost", 0.0) or 0.0)
        ref_px = quote_px.get(sym) or (mp if mp > 0 else avg)
        cur = agg.get(sym)
        if cur is None:
            agg[sym] = {
                "symbol": sym,
                "con_id": con_id,
                "qty": qty,
                "ref_px": float(ref_px if ref_px and ref_px > 0 else 0.0),
            }
        else:
            cur["qty"] += qty
            if not cur["con_id"] and con_id:
                cur["con_id"] = con_id
            if cur["ref_px"] <= 0 and ref_px and ref_px > 0:
                cur["ref_px"] = float(ref_px)
    return {s: info for s, info in agg.items() if abs(info["qty"]) > 1e-9}


def non_crossing_probe_qtys(held_qty: float, ref_px: float) -> tuple[int, int]:
    """计算不跨零的买卖探测股数（反向向下取整，不足 1 股返回 0 跳过该侧），避免碎股或减仓跨零失真。"""
    base = max(10, min(100, int(10000 / max(ref_px, 1.0))))
    whole_held = int(math.floor(abs(held_qty) + 1e-9))
    if held_qty > 1e-9:
        return base, (min(base, whole_held) if whole_held >= 1 else 0)
    if held_qty < -1e-9:
        return (min(base, whole_held) if whole_held >= 1 else 0), base
    return base, base


class MarginRateManager:
    def __init__(
        self,
        *,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        probe_fn: Callable[[Any, dict[str, Any]], dict[str, Any]] = probe_most_sides,
        busy_fn: Callable[[Place], bool] = _orderd_busy,
        spacing_sec: float = STEP_SPACING_SEC,
    ) -> None:
        self._clock = clock_fn
        self._sleep = sleep_fn
        self._probe_fn = probe_fn
        self._busy_fn = busy_fn
        self._spacing_sec = spacing_sec
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str, int, int, int, str], dict[str, Any]] = {}
        self._queued: set[tuple[str, str, int, int, int, str]] = set()
        self._queue: list[tuple[Any, tuple[str, str, int, int, int, str], dict[str, Any]]] = []
        self._cursor: int = 0
        self._worker_alive = False

    def _ctx_prefix(self, rt: Any) -> tuple[str, str, int]:
        broker = getattr(rt, "broker", None)
        accounts = [
            str(a)
            for a in (broker.managed_accounts() if broker and callable(getattr(broker, "managed_accounts", None)) else []) or []
        ]
        who = account_tag(accounts)
        cfg = getattr(rt, "cfg", None)
        mode = str(getattr(cfg, "account_mode", "paper") or "paper")
        port = int(getattr(cfg, "ib_port", 0) or 0)
        return who, mode, port

    def _key_of(self, prefix: tuple[str, str, int], info: dict[str, Any]) -> tuple[str, str, int, int, int, str]:
        return (
            prefix[0],
            prefix[1],
            prefix[2],
            int(info.get("con_id") or 0),
            _pos_sign(float(info.get("qty") or 0.0)),
            str(info["symbol"]),
        )

    def _orderd_ready(self, rt: Any) -> tuple[bool, Place | None]:
        cfg = getattr(rt, "cfg", None)
        if cfg is None:
            return False, None
        try:
            place = Place.of(cfg.data_dir, cfg.ib_port, cfg.ib_client_id, cfg.account_mode)
            st = read_status(place.status)
            return bool(st.get("ready") and st.get("kind") == place.kind), place
        except Exception:
            return False, None

    def get_snapshot(self, rt: Any, requested_symbols: list[str] | None = None) -> dict[str, Any]:
        """纯只读快照：绝不写 orderd 队列、绝不启动后台线程。"""
        holdings = current_stk_holdings(rt)
        if requested_symbols:
            want = {clean_symbol(s) for s in requested_symbols if clean_symbol(s)}
            target_syms = sorted(s for s in holdings if s in want)
        else:
            target_syms = sorted(holdings)

        prefix = self._ctx_prefix(rt)
        ready, _ = self._orderd_ready(rt)
        now = self._clock()
        items: dict[str, dict[str, Any]] = {}
        pending: list[str] = []
        next_candidates: list[float] = []

        with self._lock:
            for sym in target_syms:
                info = holdings[sym]
                key = self._key_of(prefix, info)
                entry = self._cache.get(key)
                in_flight = key in self._queued
                if info["ref_px"] <= 0:
                    items[sym] = {
                        "status": "cooldown",
                        "buy_margin_pct": None,
                        "sell_margin_pct": None,
                        "buy_delta_kind": "unknown",
                        "sell_delta_kind": "unknown",
                        "short_restricted": False,
                        "pos_sign": _pos_sign(info["qty"]),
                        "updated_at": "",
                        "next_refresh_sec": 30,
                    }
                    next_candidates.append(30.0)
                    continue
                if entry is not None and now < entry["expires_at"]:
                    rem = max(1, int(round(entry["expires_at"] - now)))
                    items[sym] = {
                        "status": entry["status"],
                        "buy_margin_pct": entry["buy_margin_pct"],
                        "sell_margin_pct": entry["sell_margin_pct"],
                        "buy_delta_kind": entry["buy_delta_kind"],
                        "sell_delta_kind": entry["sell_delta_kind"],
                        "short_restricted": entry["short_restricted"],
                        "pos_sign": _pos_sign(info["qty"]),
                        "updated_at": entry["updated_at"],
                        "next_refresh_sec": rem,
                    }
                    next_candidates.append(float(rem))
                else:
                    pending.append(sym)
                    rem_p = 2 if in_flight else (5 if ready else 30)
                    items[sym] = {
                        "status": "pending",
                        "buy_margin_pct": entry["buy_margin_pct"] if entry else None,
                        "sell_margin_pct": entry["sell_margin_pct"] if entry else None,
                        "buy_delta_kind": entry["buy_delta_kind"] if entry else "unknown",
                        "sell_delta_kind": entry["sell_delta_kind"] if entry else "unknown",
                        "short_restricted": entry["short_restricted"] if entry else False,
                        "pos_sign": _pos_sign(info["qty"]),
                        "updated_at": entry["updated_at"] if entry else "",
                        "next_refresh_sec": rem_p,
                    }
                    next_candidates.append(float(rem_p))

        next_sec = int(min(next_candidates)) if next_candidates else int(SUCCESS_TTL_SEC)
        return {
            "ok": True,
            "ready": bool(ready and prefix[0]),
            "items": items,
            "pending": pending,
            "next_refresh_sec": max(2, next_sec),
        }

    def schedule_refresh(
        self,
        rt: Any,
        requested_symbols: list[str] | None = None,
        *,
        sync_for_test: bool = False,
    ) -> dict[str, Any]:
        """受写门禁保护的探测调度：请求集合与当前 STK 持仓取严格交集，超 20 只按游标轮转。"""
        holdings = current_stk_holdings(rt)
        all_held = sorted(holdings)
        if requested_symbols is not None and len(requested_symbols) > 0:
            want = {clean_symbol(s) for s in requested_symbols if clean_symbol(s)}
            candidates = [s for s in all_held if s in want]
        else:
            candidates = list(all_held)

        prefix = self._ctx_prefix(rt)
        ready, place = self._orderd_ready(rt)
        if not ready or not prefix[0] or place is None or not candidates:
            snap = self.get_snapshot(rt, candidates if requested_symbols else None)
            snap["scheduled"] = []
            return snap

        now = self._clock()
        scheduled: list[str] = []
        with self._lock:
            n = len(candidates)
            start = self._cursor % n if n > MAX_BATCH else 0
            ordered = candidates[start:] + candidates[:start]
            picked = 0
            for idx, sym in enumerate(ordered):
                if picked >= MAX_BATCH:
                    self._cursor = (start + idx) % n
                    break
                info = holdings[sym]
                if info["ref_px"] <= 0:
                    continue
                key = self._key_of(prefix, info)
                entry = self._cache.get(key)
                if (entry is not None and now < entry["expires_at"]) or key in self._queued:
                    continue
                self._queued.add(key)
                self._queue.append((rt, key, dict(info)))
                scheduled.append(sym)
                picked += 1
            else:
                self._cursor = 0

            need_spawn = bool(self._queue) and not self._worker_alive and not sync_for_test
            if need_spawn:
                self._worker_alive = True

        if sync_for_test:
            self._drain_loop()
        elif need_spawn:
            t = threading.Thread(target=self._drain_loop, name="margin-rate-probe", daemon=True)
            t.start()

        snap = self.get_snapshot(rt, candidates if requested_symbols else None)
        snap["scheduled"] = scheduled
        return snap

    def _drain_loop(self) -> None:
        first = True
        try:
            while True:
                with self._lock:
                    if not self._queue:
                        self._worker_alive = False
                        return
                    rt, key, info = self._queue.pop(0)

                try:
                    ready, place = self._orderd_ready(rt)
                    if not ready or place is None:
                        with self._lock:
                            self._queued.discard(key)
                        continue
                    if self._busy_fn(place):
                        now = self._clock()
                        with self._lock:
                            prev = self._cache.get(key)
                            if prev is None or now >= prev["expires_at"]:
                                self._store_locked(
                                    key,
                                    status="pending",
                                    buy_pct=prev["buy_margin_pct"] if prev else None,
                                    sell_pct=prev["sell_margin_pct"] if prev else None,
                                    buy_kind=prev["buy_delta_kind"] if prev else "unknown",
                                    sell_kind=prev["sell_delta_kind"] if prev else "unknown",
                                    short_restricted=prev["short_restricted"] if prev else False,
                                    updated_at=prev["updated_at"] if prev else "",
                                    expires_at=now + BUSY_DEFER_SEC,
                                )
                            self._queued.discard(key)
                        continue

                    if not first and self._spacing_sec > 0:
                        self._sleep(self._spacing_sec)
                    first = False

                    # 睡眠结束后紧贴探测前重新核实最新持仓账户、合约、方向与数量，避免排队/睡眠期间减仓或翻转造成跨零试算
                    fresh_holdings = current_stk_holdings(rt)
                    fresh_info = fresh_holdings.get(info["symbol"])
                    fresh_prefix = self._ctx_prefix(rt)
                    if not fresh_info or fresh_info["ref_px"] <= 0 or self._key_of(fresh_prefix, fresh_info) != key:
                        continue

                    ref_px = float(fresh_info["ref_px"])
                    held_qty = float(fresh_info["qty"])
                    b_qty, s_qty = non_crossing_probe_qtys(held_qty, ref_px)
                    res = self._probe_fn(
                        rt,
                        {
                            "symbol": fresh_info["symbol"],
                            "low": ref_px,
                            "high": ref_px,
                            "last": ref_px,
                            "buy_qty": b_qty,
                            "sell_qty": s_qty,
                            "con_id": int(fresh_info.get("con_id") or 0),
                            "pos_sign": _pos_sign(held_qty),
                            "bypass_cache": True,
                        },
                    )
                    # 探测返回后再次核验最新持仓，若探测在途发生平仓/翻转/减仓至小于试算股数，拒绝污染 300s 缓存
                    post_holdings = current_stk_holdings(rt)
                    post_info = post_holdings.get(info["symbol"])
                    post_prefix = self._ctx_prefix(rt)
                    if not post_info or self._key_of(post_prefix, post_info) != key:
                        continue
                    post_qty = float(post_info["qty"])
                    post_whole = int(math.floor(abs(post_qty) + 1e-9))
                    if (post_qty > 1e-9 and s_qty > post_whole) or (post_qty < -1e-9 and b_qty > post_whole):
                        continue

                    now = self._clock()
                    stamp = datetime.now(UTC).strftime("%H:%M:%S")
                    is_ok = res.get("source") == "ibkr"
                    ttl = SUCCESS_TTL_SEC if is_ok else COOLDOWN_TTL_SEC
                    buy_kind = str(res.get("buy_delta_kind") or "unknown")
                    sell_kind = str(res.get("sell_delta_kind") or "unknown")
                    short_restricted = bool(res.get("short_restricted"))
                    # 碎股 (<1 股) 跳过反向试算，但反向卖出多仓/买回空仓本身属纯减仓，零跨零失真
                    if is_ok and held_qty > 1e-9 and s_qty == 0 and sell_kind == "unknown":
                        sell_kind = "reduce"
                    elif is_ok and held_qty < -1e-9 and b_qty == 0 and not short_restricted and buy_kind == "unknown":
                        buy_kind = "reduce"
                    with self._lock:
                        self._store_locked(
                            key,
                            status="ok" if is_ok else "cooldown",
                            buy_pct=res.get("buy_margin_pct"),
                            sell_pct=res.get("sell_margin_pct"),
                            buy_kind=buy_kind,
                            sell_kind=sell_kind,
                            short_restricted=short_restricted,
                            updated_at=stamp if is_ok else "",
                            expires_at=now + ttl,
                        )
                except Exception as exc:
                    log.debug("持仓保证金比例试算 %s 异常：%s", info.get("symbol"), exc)
                    now = self._clock()
                    with self._lock:
                        self._store_locked(
                            key,
                            status="cooldown",
                            buy_pct=None,
                            sell_pct=None,
                            buy_kind="unknown",
                            sell_kind="unknown",
                            short_restricted=False,
                            updated_at="",
                            expires_at=now + COOLDOWN_TTL_SEC,
                        )
                finally:
                    with self._lock:
                        self._queued.discard(key)
        finally:
            with self._lock:
                self._worker_alive = False

    def _store_locked(
        self,
        key: tuple[str, str, int, int, int, str],
        *,
        status: str,
        buy_pct: int | None,
        sell_pct: int | None,
        buy_kind: str,
        sell_kind: str,
        short_restricted: bool,
        updated_at: str,
        expires_at: float,
    ) -> None:
        if len(self._cache) >= MAX_CACHE_ENTRIES and key not in self._cache:
            oldest = min(self._cache, key=lambda k: self._cache[k]["expires_at"])
            self._cache.pop(oldest, None)
        self._cache[key] = {
            "status": status,
            "buy_margin_pct": buy_pct,
            "sell_margin_pct": sell_pct,
            "buy_delta_kind": buy_kind,
            "sell_delta_kind": sell_kind,
            "short_restricted": short_restricted,
            "updated_at": updated_at,
            "expires_at": expires_at,
        }


DEFAULT_MARGIN_RATES = MarginRateManager()


def get_positions_margin_snapshot(rt: Any, symbols: list[str] | None = None) -> dict[str, Any]:
    mgr = getattr(rt, "_margin_rate_mgr", None) or DEFAULT_MARGIN_RATES
    return mgr.get_snapshot(rt, symbols)


def schedule_positions_margin_refresh(
    rt: Any,
    symbols: list[str] | None = None,
    *,
    sync_for_test: bool = False,
) -> dict[str, Any]:
    mgr = getattr(rt, "_margin_rate_mgr", None) or DEFAULT_MARGIN_RATES
    return mgr.schedule_refresh(rt, symbols, sync_for_test=sync_for_test)
