"""出站节奏：官方合计 50 条/秒，本引擎默认 40/秒 + 120/分钟保险丝。"""

from __future__ import annotations

import time
from collections import Counter, deque
from threading import Lock
from typing import Any

from ibkr_engine.constants import SNAPSHOT_METHODS

# 行情与合约查询类出站方法：受每分钟预算与每秒预留裕度（per_sec - 5）硬拦截，防止打满网关 50/s EMsgPacer。
MARKET_REQ_METHODS = frozenset(
    {
        "reqMktData",
        "reqTickByTickData",
        "reqMktDepth",
        "reqHistoricalData",
        "reqContractDetails",
        "reqMatchingSymbols",
        "reqSecDefOptParams",
    }
)
# 退订类出站方法：绝不因每分钟预算被饿死，仅受滚动 1 秒硬顶（per_sec）约束以防瞬时洪峰。
CANCEL_METHODS = frozenset(
    {
        "cancelMktData",
        "cancelTickByTickData",
        "cancelMktDepth",
        "cancelHistoricalData",
        "cancelAccountSummary",
        "cancelPnL",
        "cancelPnLSingle",
        "cancelPositions",
    }
)


class RequestMonitor:
    def __init__(self, per_sec: float = 40.0, per_min: float = 120.0) -> None:
        self.per_sec = max(1.0, float(per_sec))
        self.per_min = max(self.per_sec, float(per_min))
        self._sec: deque[float] = deque()
        self._min: deque[tuple[float, str]] = deque()
        self._lock = Lock()
        self.counts_total: Counter[str] = Counter()
        self.error_counts: Counter[int] = Counter()
        self.alarms: list[dict[str, Any]] = []
        self._alarm_keys: set[str] = set()
        self._retired: list[str] = []
        self.skip_snapshots = False
        self.backoff_until = 0.0

    def admit(self, method: str, *, now: float | None = None, skippable: bool = False) -> bool:
        """允许则记账并返回 True。严格守住每秒硬顶（<=per_sec），退订优先于新开行情订阅。"""
        t = time.monotonic() if now is None else now
        is_cancel = method in CANCEL_METHODS
        is_market_req = method in MARKET_REQ_METHODS
        is_throttlable = bool(skippable or method in SNAPSHOT_METHODS or is_market_req)
        with self._lock:
            self._prune(t)
            if t < self.backoff_until:
                if is_throttlable and not is_cancel:
                    self._alarm_locked("pacer_backoff", f"退避中，跳过 {method}", method=method)
                    return False
            over_min = len(self._min) >= int(self.per_min)
            if over_min:
                self.skip_snapshots = True
                self._alarm_locked("pacer_per_min", f"超过每分钟预算 {self.per_min:.0f}", method=method)
                if is_throttlable and not is_cancel:
                    return False
            sec_cap = max(1, int(self.per_sec) - 5) if (is_throttlable and not is_cancel) else int(self.per_sec)
            over_sec = len(self._sec) >= sec_cap
            if over_sec:
                if is_throttlable or is_cancel or now is not None:
                    self._alarm_locked("pacer_per_sec", f"超过每秒预算 {self.per_sec:.0f}", method=method)
                    return False
                sleep_for = 1.0 - (t - self._sec[0]) if self._sec else 0.05
                if sleep_for > 0:
                    time.sleep(min(sleep_for, 1.0))
                t = time.monotonic()
                self._prune(t)
                if len(self._sec) >= sec_cap:
                    self._alarm_locked("pacer_per_sec", f"超过每秒预算 {self.per_sec:.0f}", method=method)
                    return False
            self._sec.append(t)
            self._min.append((t, method))
            self.counts_total[method] += 1
            return True

    def note_error(
        self,
        code: int,
        *,
        key: str,
        message: str,
        now: float | None = None,
        kind: str = "alarm",
        detail_label: str = "",
    ) -> bool:
        """记错误。返回是否是第一次（用于去重告警）。kind=hint 时不当成告警。"""
        t = time.monotonic() if now is None else now
        with self._lock:
            self.error_counts[int(code)] += 1
            first = key not in self._alarm_keys
            self._alarm_locked(key, message, code=int(code), kind=kind, t=t, detail_label=detail_label)
            if self.error_counts[int(code)] >= 3 and int(code) in {100, 321, 322}:
                self.skip_snapshots = True
                self.backoff_until = max(self.backoff_until, t + 30.0)
            return first

    def last_minute(self, now: float | None = None) -> dict[str, int]:
        t = time.monotonic() if now is None else now
        with self._lock:
            self._prune(t)
            out: Counter[str] = Counter()
            for ts, method in self._min:
                out[method] += 1
            return dict(out)

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        t = time.monotonic() if now is None else now
        with self._lock:
            self._prune(t)
            last: Counter[str] = Counter()
            for ts, method in self._min:
                last[method] += 1
            return {
                "per_method_total": dict(self.counts_total),
                "per_method_last_minute": dict(last),
                "per_sec_budget": self.per_sec,
                "per_min_budget": self.per_min,
                "msgs_last_second": len(self._sec),
                "msgs_last_minute": len(self._min),
                "skip_snapshots": self.skip_snapshots,
                "error_counts": {str(k): v for k, v in self.error_counts.items()},
                "alarms": list(self.alarms[-20:]),
            }

    def active_alarms(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.alarms[-20:])

    def clear_alarm(self, key: str) -> bool:
        """从当前告警里拿掉。同一把钥匙之后可以再记一次。"""
        with self._lock:
            had = key in self._alarm_keys or any(item.get("key") == key for item in self.alarms)
            if not had:
                return False
            self._alarm_keys.discard(key)
            self.alarms = [item for item in self.alarms if item.get("key") != key]
            self._retired.append(key)
            return True

    def take_retired_alarms(self) -> list[str]:
        with self._lock:
            out = list(self._retired)
            self._retired.clear()
            return out

    def _prune(self, t: float) -> None:
        while self._sec and t - self._sec[0] >= 1.0:
            self._sec.popleft()
        while self._min and t - self._min[0][0] >= 60.0:
            self._min.popleft()

    def _alarm_locked(self, key: str, message: str, **extra: Any) -> None:
        detail_label = str(extra.pop("detail_label", "") or "").strip()
        if key in self._alarm_keys:
            if detail_label:
                for rec in self.alarms:
                    if rec.get("key") != key:
                        continue
                    base_msg = str(rec.get("_base_message") or rec.get("message") or message)
                    rec.setdefault("_base_message", base_msg)
                    labels = list(rec.get("_labels") or [])
                    if detail_label not in labels:
                        labels.append(detail_label)
                    if len(labels) > 6:
                        labels = labels[-6:]
                    count = int(rec.get("count") or 1) + 1
                    rec["_labels"] = labels
                    rec["count"] = count
                    rec["last_label"] = detail_label
                    rec["message"] = f"{base_msg}（共 {count} 次；涉及：{', '.join(labels)}）"
                    break
            return
        self._alarm_keys.add(key)
        kind = str(extra.pop("kind", "alarm") or "alarm")
        rec = {"key": key, "message": message, "kind": kind, **extra}
        if detail_label:
            rec["_base_message"] = message
            rec["_labels"] = [detail_label]
            rec["count"] = 1
            rec["last_label"] = detail_label
        self.alarms.append(rec)


# 兼容旧名。
class Pacer(RequestMonitor):
    def wait(self, now: float | None = None) -> None:
        self.admit("pacer.wait", now=now, skippable=False)
