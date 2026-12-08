"""IBKR 原生 Scanner 只读快拍 Mixin（ADR-0014）。

安全与配额红线：
- 仅使用 ALLOWED_ECLIENT_METHODS 中的 reqScannerSubscription / cancelScannerSubscription；
- 单飞锁 + 5 秒冷却防连点撞击 10 路并发上限；
- 收到 scannerDataEnd、错误或超时后幂等退订，零常驻行情线、零自动排队 detail_feed。
"""

from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import math
import threading
import time
from datetime import datetime
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.stock_detail import normalize_symbol

SCANNER_CHANNELS: tuple[tuple[str, str], ...] = (
    ("HOT_BY_VOLUME", "放量异动"),
    ("TOP_PERC_GAIN", "领涨动能"),
    ("TOP_PERC_LOSE", "领跌异动"),
    ("OPT_VOLUME_MOST_ACTIVE", "期权活跃"),
)
SCANNER_LABELS: dict[str, str] = dict(SCANNER_CHANNELS)
SCANNER_MCAP_FILTER_TAG = "marketCapAbove1e6"
SCANNER_STK_TYPES_TAG = "stkTypes"
SCANNER_STK_TYPES_VALUE = "exc:ETF"
_ONE_MILLION = Decimal("1000000")


def _format_mcap_millions(min_mcap_usd: float) -> str:
    """将美元市值下限精确转为百万美元整数字符串（向上取整，最低 '1'）。"""
    try:
        val = float(min_mcap_usd)
    except (TypeError, ValueError):
        return "1"
    if not math.isfinite(val) or val <= 0:
        return "1"
    try:
        millions = (Decimal(str(min_mcap_usd)) / _ONE_MILLION).to_integral_value(rounding=ROUND_CEILING)
    except (InvalidOperation, ValueError):
        millions = Decimal(max(1, math.ceil(val / 1_000_000.0)))
    return str(max(1, int(millions)))


class IbapiScannerMixin:
    def _init_scanner_state(self) -> None:
        self._scanner_op_lock = threading.Lock()
        self._scanner_reqs: dict[int, dict[str, Any]] = {}
        self._pending_scanner_cancels: set[int] = set()
        self._scanner_last_ts = 0.0
        self._scanner_last_key: tuple[Any, ...] | None = None
        self._scanner_last_result: dict[str, Any] | None = None

    def _clear_scanner_reqs(self) -> None:
        if not hasattr(self, "_scanner_reqs"):
            self._init_scanner_state()
            return
        with self._lock:
            reqs = list(self._scanner_reqs.values())
            pending_ids = sorted(self._pending_scanner_cancels) if hasattr(self, "_pending_scanner_cancels") else []
            self._scanner_reqs.clear()
            if hasattr(self, "_pending_scanner_cancels"):
                self._pending_scanner_cancels.clear()
        monitor = getattr(self, "monitor", None)
        if monitor is not None:
            for rid in pending_ids:
                monitor.clear_alarm(f"scanner-cancel-{int(rid)}")
        for box in reqs:
            ev = box.get("event")
            if ev is not None:
                ev.set()

    def _on_scanner_data(
        self,
        req_id: int,
        rank: int,
        contract_details: Any,
        distance: str = "",
        benchmark: str = "",
        projection: str = "",
        legs_str: str = "",
    ) -> None:
        contract = getattr(contract_details, "contract", None) or contract_details
        sym = normalize_symbol(getattr(contract, "symbol", None))
        if not sym:
            return
        company = str(getattr(contract_details, "longName", "") or getattr(contract_details, "marketName", "") or "").strip()
        with self._lock:
            box = self._scanner_reqs.get(int(req_id))
            if box is None:
                return
            box["rows"].append({"symbol": sym, "rank": int(rank) + 1, "company": company})

    def _on_scanner_data_end(self, req_id: int) -> None:
        with self._lock:
            box = self._scanner_reqs.get(int(req_id))
            if box is None:
                return
            box["done"] = True
            ev = box.get("event")
        if ev is not None:
            ev.set()

    def _on_scanner_error(self, req_id: int, code: int, message: str) -> bool:
        with self._lock:
            box = self._scanner_reqs.get(int(req_id))
            if box is None:
                return False
            box["error"] = f"{code}: {message}"
            if int(code) in {162, 321, 365}:
                box["closed"] = True
            ev = box.get("event")
        if ev is not None:
            ev.set()
        return True

    def _drain_pending_scanner_cancels(self) -> int:
        if not hasattr(self, "_pending_scanner_cancels"):
            self._init_scanner_state()
        with self._lock:
            pending_ids = sorted(self._pending_scanner_cancels)
        if not pending_ids:
            return 0
        monitor = getattr(self, "monitor", None)
        for rid in pending_ids:
            if self._send("cancelScannerSubscription", int(rid)):
                with self._lock:
                    self._pending_scanner_cancels.discard(int(rid))
                if monitor is not None:
                    monitor.clear_alarm(f"scanner-cancel-{int(rid)}")
        with self._lock:
            return len(self._pending_scanner_cancels)

    def _cancel_scanner_idempotent(
        self,
        req_id: int,
        box: dict[str, Any],
        *,
        max_retries: int = 2,
        retry_wait_sec: float = 0.25,
    ) -> bool:
        if not box.get("sent"):
            return True
        if box.get("closed"):
            return True
        rid = int(req_id)
        for attempt in range(max(0, int(max_retries)) + 1):
            if self._send("cancelScannerSubscription", rid):
                box["closed"] = True
                with self._lock:
                    if hasattr(self, "_pending_scanner_cancels"):
                        self._pending_scanner_cancels.discard(rid)
                return True
            if attempt < int(max_retries) and self.is_connected() and self._session is not None:
                time.sleep(max(0.0, float(retry_wait_sec)))
        with self._lock:
            if hasattr(self, "_pending_scanner_cancels"):
                self._pending_scanner_cancels.add(rid)
        monitor = getattr(self, "monitor", None)
        if monitor is not None:
            monitor.note_error(
                100,
                key=f"scanner-cancel-{rid}",
                message=f"Scanner 退订 req={rid} 受限流排队，待后续补撤",
            )
        return False

    def scanner_snapshot(
        self,
        scan_codes: list[str] | tuple[str, ...] | None = None,
        *,
        min_mcap_usd: float = 10_000_000_000.0,
        above_price: float = 10.0,
        above_volume: int = 500_000,
        rows_per_scan: int = 50,
        timeout_sec: float = 3.0,
        cooldown_sec: float = 5.0,
    ) -> dict[str, Any]:
        """即扫即撤全美股百亿异动雷达；离线直接降级返回 disconnected。"""
        if not self.is_connected() or self._session is None:
            return {
                "ok": False,
                "status": "disconnected",
                "hits": {},
                "scans": {},
                "error": "IB Gateway 未连接",
                "scanned_at": "",
                "cached": False,
                "ok_channels": 0,
                "total_channels": 0,
            }

        codes = [c for c in (scan_codes or [k for k, _ in SCANNER_CHANNELS]) if c in SCANNER_LABELS][:4]
        if not codes:
            codes = [k for k, _ in SCANNER_CHANNELS]

        mcap_m_str = _format_mcap_millions(min_mcap_usd)
        limit_rows = max(1, min(50, int(rows_per_scan)))
        cache_key = (tuple(codes), mcap_m_str, round(float(above_price), 4), int(above_volume), limit_rows)

        with self._scanner_op_lock:
            now_mono = time.monotonic()
            if (
                cooldown_sec > 0
                and self._scanner_last_result is not None
                and getattr(self, "_scanner_last_key", None) == cache_key
                and now_mono - self._scanner_last_ts < float(cooldown_sec)
            ):
                cached = copy.deepcopy(self._scanner_last_result)
                cached["cached"] = True
                return cached

            pending_cancels = self._drain_pending_scanner_cancels()
            if pending_cancels >= 6:
                return {
                    "ok": False,
                    "status": "error",
                    "hits": {},
                    "scans": {},
                    "error": f"上次扫描仍有 {pending_cancels} 路退订受限流排队中，暂缓新开扫描防撞 10 路上限",
                    "scanned_at": datetime.now(ET).strftime("%Y-%m-%d %H:%M:%S ET"),
                    "cached": False,
                    "ok_channels": 0,
                    "total_channels": len(codes),
                }

            from ibapi.scanner import ScannerSubscription
            from ibapi.tag_value import TagValue

            pending: list[tuple[int, str, dict[str, Any]]] = []
            cancel_failed_count = 0
            try:
                for code in codes:
                    req_id = self._next_req()
                    sub = ScannerSubscription()
                    sub.instrument = "STK"
                    sub.locationCode = "STK.US.MAJOR"
                    sub.scanCode = code
                    sub.numberOfRows = limit_rows
                    sub.abovePrice = float(above_price)
                    sub.aboveVolume = int(above_volume)
                    filters = [
                        TagValue(SCANNER_MCAP_FILTER_TAG, mcap_m_str),
                        TagValue(SCANNER_STK_TYPES_TAG, SCANNER_STK_TYPES_VALUE),
                    ]
                    box: dict[str, Any] = {
                        "code": code,
                        "rows": [],
                        "done": False,
                        "error": "",
                        "sent": False,
                        "closed": False,
                        "event": threading.Event(),
                    }
                    with self._lock:
                        self._scanner_reqs[req_id] = box
                    sent = self._send("reqScannerSubscription", req_id, sub, [], filters)
                    box["sent"] = bool(sent)
                    if not sent:
                        box["error"] = "出站限流或连接不可用"
                        box["event"].set()
                    pending.append((req_id, code, box))

                deadline = time.monotonic() + max(0.2, float(timeout_sec))
                for _req_id, _code, box in pending:
                    rem = deadline - time.monotonic()
                    if rem > 0 and not box["event"].is_set():
                        box["event"].wait(rem)
            finally:
                for req_id, _code, box in pending:
                    if not self._cancel_scanner_idempotent(req_id, box):
                        cancel_failed_count += 1
                    with self._lock:
                        self._scanner_reqs.pop(req_id, None)

            hits: dict[str, dict[str, Any]] = {}
            scans: dict[str, dict[str, Any]] = {}
            ok_count = 0
            errors: list[str] = []
            for _req_id, code, box in pending:
                label = SCANNER_LABELS.get(code, code)
                rows = list(box["rows"])
                err = str(box.get("error") or "")
                done = bool(box.get("done"))
                if not err and not done and not rows:
                    err = "超时"
                if not err and (done or rows):
                    ok_count += 1
                elif err:
                    errors.append(f"{label}: {err}")
                scans[code] = {"label": label, "count": len(rows), "done": done, "error": err}
                for item in rows:
                    sym = item["symbol"]
                    slot = hits.setdefault(sym, {"tags": [], "ranks": {}, "company": item.get("company") or ""})
                    if label not in slot["tags"]:
                        slot["tags"].append(label)
                    slot["ranks"][code] = item["rank"]
                    if not slot["company"] and item.get("company"):
                        slot["company"] = item["company"]

            if cancel_failed_count > 0:
                errors.append(f"{cancel_failed_count} 路退订受限流未立即确认，已排队补撤")

            total_channels = len(pending)
            if ok_count <= 0:
                status = "error"
                ok = False
            elif ok_count < total_channels or errors:
                status = "partial"
                ok = True
            else:
                status = "ok"
                ok = True

            scanned_at = datetime.now(ET).strftime("%Y-%m-%d %H:%M:%S ET")
            result = {
                "ok": ok,
                "status": status,
                "hits": hits,
                "scans": scans,
                "error": "；".join(errors),
                "scanned_at": scanned_at,
                "cached": False,
                "ok_channels": ok_count,
                "total_channels": total_channels,
            }
            if ok and cancel_failed_count == 0:
                self._scanner_last_ts = time.monotonic()
                self._scanner_last_key = cache_key
                self._scanner_last_result = copy.deepcopy(result)
            return result
