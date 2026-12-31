"""跨程序领单号。手动和自动各跑各的，靠一个小文件错开单号。

文件里只有一个数：下一个能用的号。从领号到整组发完都拿着系统文件锁，所以先领的先发。
程序死了锁自动放开。文件坏了就在锁里按自己见过的最大号改好。
锁拿不到时，手动（must_lock）不发；自动只用自己的号接着发，止损不能被另一边拖住。
"""

from __future__ import annotations

import fcntl
import logging
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger(__name__)

MAX_JUMP = 10_000  # 比自己见过的高出这么多，当成坏数，不跟
LOCK_WAIT_SEC = 2.0


class NoLock(RuntimeError):
    """单号锁拿不到，这一组没发。"""


class Taker:
    def __init__(self, first: int) -> None:
        self.next = first

    def take(self) -> int:
        got, self.next = self.next, self.next + 1
        return got


class OrderIds:
    def __init__(self, path: Path, wait_sec: float = LOCK_WAIT_SEC, must_lock: bool = True) -> None:
        self.path = Path(path)
        self.must_lock = must_lock
        self.wait_sec = wait_sec

    @contextmanager
    def group(self, own_next: int) -> Iterator[Taker]:
        """own_next：盈透给的号、自己账上和见过的最大号加一，取大的。整组发完再退出这个 with。"""
        if own_next <= 0:
            raise ValueError("还不知道盈透给的单号")
        fd = self._lock()
        if fd is None and self.must_lock:
            raise NoLock("单号被另一个程序占着，没发出去，请再点一次")
        try:
            shared = self._read(fd)
            if shared - own_next > MAX_JUMP:
                log.warning("共用单号 %s 比自己的 %s 高太多，不跟", shared, own_next)
                shared = 0
            taker = Taker(max(own_next, shared))
            if fd is None:
                yield taker
                return
            try:
                yield taker
            finally:
                self._write(fd, taker.next)
        finally:
            if fd is not None:
                os.close(fd)  # 关掉就放锁

    def _lock(self) -> int | None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError as exc:
            log.error("单号文件打不开：%s", exc)
            return None
        end = time.monotonic() + self.wait_sec
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                if time.monotonic() >= end:
                    os.close(fd)
                    log.error("单号文件锁等了 %s 秒没拿到", self.wait_sec)
                    return None
                time.sleep(0.005)
            except OSError as exc:
                os.close(fd)
                log.error("单号文件锁不了：%s", exc)
                return None

    @staticmethod
    def _read(fd: int | None) -> int:
        if fd is None:
            return 0
        try:
            raw = os.pread(fd, 32, 0).strip()
            return int(raw) if raw else 0
        except (OSError, ValueError):
            log.error("单号文件读不懂，只用自己的号")
            return 0

    @staticmethod
    def _write(fd: int, value: int) -> None:
        try:
            os.pwrite(fd, f"{value:<20d}\n".encode(), 0)  # 定长，一次盖掉旧的
            os.ftruncate(fd, 21)
        except OSError as exc:
            log.error("单号文件写不进：%s", exc)
