"""IBKR 原生 Scanner 只读快拍 Mixin（ADR-0014）。

安全与配额红线：
- 仅使用 ALLOWED_ECLIENT_METHODS 中的 reqScannerSubscription / cancelScannerSubscription；
- 单飞锁 + 5 秒冷却防连点撞击 10 路并发上限；
- 收到 scannerDataEnd、错误或超时后幂等退订，零常驻行情线、零自动排队 detail_feed。
"""

from __future__ import annotations

import copy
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


class IbapiScannerMixin:
    def _init_scanner_state(self) -> None:
        self._scanner_op_lock = threading.Lock()
        self._scanner_reqs: dict[int, dict[str, Any]] = {}
        self._scanner_last_ts = 0.0
        self._scanner_last_result: dict[str, Any] | None = None

    def _clear_scanner_reqs(self) -> None:
        if not hasattr(self, "_scanner_reqs"):
            self._init_scanner_state()
            return
        with self._lock:
            reqs = list(self._scanner_reqs.values())
            self._scanner_reqs.clear()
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
            ev = box.get("event")
        if ev is not None:
            ev.set()
        return True

    def _cancel_scanner_idempotent(self, req_id: int, box: dict[str, Any]) -> None:
        if not box.get("sent") or box.get("closed"):
            return
        box["closed"] = True
        self._send("cancelScannerSubscription", int(req_id))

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
            }

        codes = [c for c in (scan_codes or [k for k, _ in SCANNER_CHANNELS]) if c in SCANNER_LABELS][:4]
        if not codes:
            codes = [k for k, _ in SCANNER_CHANNELS]

        with self._scanner_op_lock:
            now_mono = time.monotonic()
            if (
                cooldown_sec > 0
                and self._scanner_last_result is not None
                and now_mono - self._scanner_last_ts < float(cooldown_sec)
            ):
                cached = copy.deepcopy(self._scanner_last_result)
                cached["cached"] = True
                return cached

            from ibapi.scanner import ScannerSubscription
            from ibapi.tag_value import TagValue

            limit_rows = max(1, min(50, int(rows_per_scan)))
            mcap_str = str(max(1, int(min_mcap_usd)))
            pending: list[tuple[int, str, dict[str, Any]]] = []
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
                    filters = [TagValue("usdMarketCapAbove", mcap_str)]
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
                    self._cancel_scanner_idempotent(req_id, box)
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

            scanned_at = datetime.now(ET).strftime("%Y-%m-%d %H:%M:%S ET")
            ok = ok_count > 0 or not errors
            result = {
                "ok": ok,
                "status": "ok" if ok else "error",
                "hits": hits,
                "scans": scans,
                "error": "；".join(errors),
                "scanned_at": scanned_at,
                "cached": False,
            }
            if ok:
                self._scanner_last_ts = time.monotonic()
                self._scanner_last_result = copy.deepcopy(result)
            return result
