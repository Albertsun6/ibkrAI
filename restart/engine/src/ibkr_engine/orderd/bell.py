"""叫醒对方。只是提醒「去看表」，丢了也没事，两边另外都会定时看。"""

from __future__ import annotations

import contextlib
import hashlib
import os
import socket
import tempfile
from pathlib import Path


def bell_path(ledger: Path, who: str) -> str:
    """macOS 的 socket 路径最长 103 个字，数据目录可能很深，所以放系统给本用户的临时目录。"""
    tag = hashlib.sha256(str(Path(ledger).resolve()).encode()).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), f"ht-{tag}-{who}")


class Bell:
    def __init__(self, ledger: Path, me: str, other: str) -> None:
        self.mine, self.other = bell_path(ledger, me), bell_path(ledger, other)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.mine)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(self.mine)
        os.chmod(self.mine, 0o600)
        self.out = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.out.setblocking(False)

    def ring(self) -> None:
        with contextlib.suppress(OSError):
            self.out.sendto(b"1", self.other)

    def wait(self, sec: float) -> bool:
        self.sock.settimeout(max(sec, 0.001))
        try:
            self.sock.recv(16)
            return True
        except TimeoutError:
            return False

    def close(self) -> None:
        self.sock.close()
        self.out.close()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.mine)
