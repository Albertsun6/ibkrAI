"""新闻 AI 的花费闸门：每天最多调用几次，同一条连着失败几次就先停。

分析和翻译共用一份，按数据目录区分。每向模型发一次请求算一次（换备用模型重发也算）。
上限用 ``IBKR_ENGINE_NEWS_AI_DAILY_MAX`` 改，默认 500，按美东日期清零，次数记在 ``news_ai_usage.json``，重启不清。
连续失败只记在内存里：重启后最多再试 3 次，仍受每日上限管。
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe

log = logging.getLogger("ibkr_engine.news")

DAILY_MAX_DEFAULT = 500
MAX_FAILS = 3
PAUSE_SEC = 6 * 3600.0
USAGE_FILE = "news_ai_usage.json"
_FAILS_KEEP = 1000
_ET = ZoneInfo("America/New_York")


class AiBudgetSpent(Exception):
    """今天的次数用完了。"""


def daily_max() -> int:
    raw = (os.environ.get("IBKR_ENGINE_NEWS_AI_DAILY_MAX") or "").strip()
    return int(raw) if raw.isdigit() else DAILY_MAX_DEFAULT


class AiBudget:
    def __init__(self, path: Path | None = None) -> None:
        self.now: Callable[[], float] = time.time
        self._path = path
        self._lock = threading.Lock()
        self._fails: dict[str, tuple[int, float]] = {}  # 条目 → (连续失败次数, 停到什么时候)
        raw = read_json_safe(path, {}) if path is not None else {}
        raw = raw if isinstance(raw, dict) else {}
        self._day = str(raw.get("day") or "")
        self._calls = raw["calls"] if isinstance(raw.get("calls"), int) else 0

    def _roll(self) -> None:
        day = datetime.fromtimestamp(self.now(), _ET).date().isoformat()
        if day != self._day:
            self._day, self._calls = day, 0

    def spent(self) -> bool:
        with self._lock:
            self._roll()
            return self._calls >= daily_max()

    def take(self) -> None:
        """每次向模型发请求前调用；用完了抛 AiBudgetSpent。"""
        cap = daily_max()
        with self._lock:
            self._roll()
            if self._calls >= cap:
                raise AiBudgetSpent
            self._calls += 1
            if self._calls == cap:
                log.warning("新闻 AI 今天已调用 %d 次，到每日上限，改用规则结论，美东明天恢复", cap)
            if self._path is not None:
                try:
                    atomic_write_json(self._path, {"day": self._day, "calls": self._calls})
                except OSError:
                    log.debug("新闻 AI 次数写不了盘", exc_info=True)

    def paused(self, key: str) -> bool:
        with self._lock:
            count, until = self._fails.get(key, (0, 0.0))
            if count < MAX_FAILS:
                return False
            if self.now() < until:
                return True
            del self._fails[key]
            return False

    def failed(self, key: str) -> None:
        """模型回了，但这一条没给出能用的结果。连不上不算。"""
        with self._lock:
            count = self._fails.pop(key, (0, 0.0))[0] + 1
            self._fails[key] = (count, self.now() + PAUSE_SEC)
            while len(self._fails) > _FAILS_KEEP:
                del self._fails[next(iter(self._fails))]

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)


_shared: dict[str, AiBudget] = {}
_shared_lock = threading.Lock()


def shared_budget(data_dir: Path | str | None) -> AiBudget:
    """同一个数据目录共用一份：分析器和翻译器是两个对象，单条解读还会临时新建分析器。"""
    if data_dir is None:
        return AiBudget()
    path = (Path(data_dir) / USAGE_FILE).resolve()
    with _shared_lock:
        return _shared.setdefault(str(path), AiBudget(path))


def row_id(raw: object) -> int | None:
    """模型有时把编号写成字符串 "0"。"""
    if isinstance(raw, str) and raw.strip().isdecimal():
        return int(raw)
    return raw if isinstance(raw, int) and not isinstance(raw, bool) else None
