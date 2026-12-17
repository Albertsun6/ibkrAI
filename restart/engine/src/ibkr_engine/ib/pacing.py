"""出站节奏：官方合计 50 条/秒，本引擎默认 40/秒硬顶 + 360/分钟新开行情保险丝（退订与心跳不占分钟新开预算）。"""

from __future__ import annotations

import time
from collections import Counter, deque
from threading import Lock
from typing import Any

from ibkr_engine.constants import DEFAULT_PACING_PER_MIN, SNAPSHOT_METHODS

# 行情与合约查询类出站方法：受每分钟新开预算与每秒预留裕度（per_sec - 5）硬拦截，防止打满网关 50/s EMsgPacer。
MARKET_REQ_METHODS = frozenset(
    {
        "reqMktData",
        "reqTickByTickData",
        "reqMktDepth",
        "reqHistoricalData",
        "reqContractDetails",
        "reqMatchingSymbols",
        "reqSecDefOptParams",
        "reqScannerSubscription",
    }
)
# 退订类出站方法：绝不因每分钟预算被饿死，也不消耗分钟新开预算，仅受滚动 1 秒硬顶（per_sec）约束以防瞬时洪峰。
CANCEL_METHODS = frozenset(
    {
        "cancelMktData",
        "cancelTickByTickData",
        "cancelMktDepth",
        "cancelHistoricalData",
        "cancelScannerSubscription",
        "cancelAccountSummary",
        "cancelPnL",
        "cancelPnLSingle",
        "cancelPositions",
    }
)
_BACKOFF_ERROR_WINDOW_SEC = 60.0
_TRANSIENT_PACER_ALARMS = ("pacer_per_min", "pacer_per_sec", "pacer_backoff")


class RequestMonitor:
    def __init__(self, per_sec: float = 40.0, per_min: float = DEFAULT_PACING_PER_MIN) -> None:
        self.per_sec = max(1.0, float(per_sec))
        self.per_min = max(self.per_sec, float(per_min))
        self._sec: deque[float] = deque()
        self._min: deque[tuple[float, str]] = deque()
        self._mkt_min: deque[tuple[float, str]] = deque()
        self._churn_hits: dict[str, deque[float]] = {}
        self._recent_backoff_errors: deque[tuple[float, int]] = deque()
        self._lock = Lock()
        self.counts_total: Counter[str] = Counter()
        self.error_counts: Counter[int] = Counter()
        self.alarms: list[dict[str, Any]] = []
        self._alarm_keys: set[str] = set()
        self._event_seq: int = 0
        self._retired_seq: dict[str, int] = {}
        self._cleared_edge_seq: dict[str, int] = {}
        self.skip_snapshots = False
        self.backoff_until = 0.0

    def admit(self, method: str, *, now: float | None = None, skippable: bool = False) -> bool:
        """允许则记账并返回 True。严格守住每秒硬顶（<=per_sec），退订与心跳不消耗分钟新开预算。"""
        t = time.monotonic() if now is None else now
        is_cancel = method in CANCEL_METHODS
        is_market_req = method in MARKET_REQ_METHODS
        is_throttlable = bool(skippable or method in SNAPSHOT_METHODS or is_market_req)
        counts_as_new_mkt = bool(is_throttlable and not is_cancel)
        with self._lock:
            self._prune(t)
            if t < self.backoff_until:
                if counts_as_new_mkt:
                    self._alarm_locked("pacer_backoff", f"退避中，跳过 {method}", method=method)
                    return False
            over_min = len(self._mkt_min) >= int(self.per_min)
            if over_min and counts_as_new_mkt:
                self.skip_snapshots = True
                self._alarm_locked("pacer_per_min", f"超过每分钟新开行情预算 {self.per_min:.0f}", method=method)
                return False
            sec_cap = max(1, int(self.per_sec) - 5) if counts_as_new_mkt else int(self.per_sec)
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
            if counts_as_new_mkt:
                self._mkt_min.append((t, method))
            self.counts_total[method] += 1
            return True

    def allow_contract_open(
        self,
        contract_key: str,
        *,
        now: float | None = None,
        max_opens: int = 4,
        window_sec: float = 60.0,
    ) -> bool:
        """检测同一合约 60 秒内反复开撤抖动，防止单合约风暴而不误伤正常切链/扫链。"""
        key = str(contract_key or "").strip()
        if not key:
            return True
        t = time.monotonic() if now is None else float(now)
        win = max(5.0, float(window_sec))
        cap = max(1, int(max_opens))
        with self._lock:
            q = self._churn_hits.get(key)
            if q is None:
                q = deque()
                self._churn_hits[key] = q
            while q and t - q[0] >= win:
                q.popleft()
            if len(q) >= cap:
                self._alarm_locked(
                    "pacer_churn",
                    f"单合约短时反复订阅抖动（{int(win)}s 内 ≥{cap} 次）",
                    kind="hint",
                    detail_label=key,
                )
                return False
            q.append(t)
            if len(self._churn_hits) > 512:
                stale = [k for k, dq in self._churn_hits.items() if not dq or t - dq[-1] >= win]
                for k in stale:
                    self._churn_hits.pop(k, None)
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
        """记错误。返回是否是第一次（用于去重告警）。kind=hint 或 readonly-321 不触发全局退避。"""
        t = time.monotonic() if now is None else now
        num = int(code)
        with self._lock:
            self._prune(t)
            self.error_counts[num] += 1
            first = key not in self._alarm_keys
            self._alarm_locked(key, message, code=num, kind=kind, t=t, detail_label=detail_label)
            if kind != "hint" and key != "readonly-321" and num in {100, 321, 322}:
                self._recent_backoff_errors.append((t, num))
                recent_same = sum(1 for _, c in self._recent_backoff_errors if c == num)
                if recent_same >= 3:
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
                "market_reqs_last_minute": len(self._mkt_min),
                "skip_snapshots": self.skip_snapshots,
                "error_counts": {str(k): v for k, v in self.error_counts.items()},
                "alarms": list(self.alarms[-20:]),
            }

    def active_alarms(self) -> list[dict[str, Any]]:
        with self._lock:
            self._prune(time.monotonic())
            return list(self.alarms[-20:])

    def has_alarm(self, key: str) -> bool:
        with self._lock:
            return key in self._alarm_keys

    def clear_alarm(self, key: str, *, retire: bool = True) -> bool:
        """从当前告警里拿掉。retire=True 同步从面板消息列表退役；retire=False 保留消息待人工知悉并记录恢复边沿。"""
        with self._lock:
            if retire:
                return self._auto_retire_alarm_locked(key)
            had = key in self._alarm_keys or any(item.get("key") == key for item in self.alarms)
            if not had:
                return False
            self._alarm_keys.discard(key)
            self.alarms = [item for item in self.alarms if item.get("key") != key]
            self._event_seq += 1
            self._cleared_edge_seq[key] = self._event_seq
            self._retired_seq.pop(key, None)
            return True

    def _auto_retire_alarm_locked(self, key: str) -> bool:
        had = key in self._alarm_keys or any(item.get("key") == key for item in self.alarms)
        if not had:
            return False
        self._alarm_keys.discard(key)
        self.alarms = [item for item in self.alarms if item.get("key") != key]
        self._event_seq += 1
        self._retired_seq[key] = self._event_seq
        self._cleared_edge_seq.pop(key, None)
        return True

    def take_retired_alarms(self) -> list[str]:
        with self._lock:
            out = list(self._retired_seq.keys())
            self._retired_seq.clear()
            return out

    def snapshot_alarm_sync(self) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, int]]:
        """在同锁下原子读取活跃告警、待退役序号和恢复边沿序号，供持久层提交后按序号 ack。"""
        with self._lock:
            self._prune(time.monotonic())
            return list(self.alarms[-20:]), dict(self._retired_seq), dict(self._cleared_edge_seq)

    def ack_alarm_sync(self, retired_seq: dict[str, int], cleared_edge_seq: dict[str, int]) -> None:
        """仅当期间未被同键新事件覆盖（seq 一致）时消费已提交的退役与恢复边沿。"""
        with self._lock:
            for key, seq in (retired_seq or {}).items():
                if self._retired_seq.get(key) == seq:
                    self._retired_seq.pop(key, None)
            for key, seq in (cleared_edge_seq or {}).items():
                if self._cleared_edge_seq.get(key) == seq:
                    self._cleared_edge_seq.pop(key, None)

    def _prune(self, t: float) -> None:
        while self._sec and t - self._sec[0] >= 1.0:
            self._sec.popleft()
        while self._min and t - self._min[0][0] >= 60.0:
            self._min.popleft()
        while self._mkt_min and t - self._mkt_min[0][0] >= 60.0:
            self._mkt_min.popleft()
        while self._recent_backoff_errors and t - self._recent_backoff_errors[0][0] >= _BACKOFF_ERROR_WINDOW_SEC:
            self._recent_backoff_errors.popleft()
        if t >= self.backoff_until:
            self._auto_retire_alarm_locked("pacer_backoff")
            if len(self._mkt_min) < int(self.per_min):
                self.skip_snapshots = False
        if len(self._mkt_min) < max(1, int(self.per_min * 0.85)):
            self._auto_retire_alarm_locked("pacer_per_min")
        if len(self._sec) < max(1, int(self.per_sec) - 5):
            self._auto_retire_alarm_locked("pacer_per_sec")

    def _alarm_locked(self, key: str, message: str, **extra: Any) -> None:
        self._event_seq += 1
        # 复发立即作废未消费的旧退役记录；若刚经历退役又秒级复发，记为恢复边沿以便持久层推进新轮次。
        if self._retired_seq.pop(key, None) is not None:
            self._cleared_edge_seq[key] = self._event_seq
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
