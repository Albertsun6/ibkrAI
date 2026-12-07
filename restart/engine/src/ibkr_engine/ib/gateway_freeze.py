"""IB Gateway L7 假死（TCP 通但 API 握手无响应）探针与无阻塞留证（ADR-0011）。

原则（选项 A 保免 2FA 策略）：
- 严格区分 502（端口未开）、needs-2fa（等待手机确认）与 L7 握手假死（TCP 可连但连续 2 次无 nextValidId）。
- 进入 GATEWAY_FROZEN 后立即拉长重连退避（120s -> 300s），禁止继续每 17s 往死锁网关堆叠 EServerSocket 线程。
- 仅发无阻塞 SIGQUIT（kill -3）让 JVM 原生把线程栈写入网关日志，绝不调易挂起的 jstack，也不自动 SIGKILL 破坏免 2FA 会话。
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger("ibkr_engine.ib")

DEFAULT_IBC_SUPPORT_DIR = Path.home() / "Library" / "Application Support" / "ibkr-ibc"
SIGQUIT_COOLDOWN_SEC = 900.0  # 同一假死周期最多每 15 分钟发一次 kill -3 留证
FREEZE_THRESHOLD = 2
FREEZE_BACKOFF_INITIAL_SEC = 120.0
FREEZE_BACKOFF_MAX_SEC = 300.0


def tcp_port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    """轻量探测 TCP 端口是否接受三次握手。"""
    try:
        with socket.create_connection((str(host), int(port)), timeout=float(timeout)):
            return True
    except OSError:
        return False


def ibc_needs_2fa_active(support_dir: Path | None = None) -> bool:
    """检查 IBC 的 needs-2fa 钩子文件是否存在（等待手机 2FA 确认期间不算死锁）。"""
    base = support_dir or DEFAULT_IBC_SUPPORT_DIR
    try:
        return (base / "status" / "needs-2fa").exists()
    except OSError:
        return False


def find_local_gateway_pid(port: int) -> int | None:
    """仅在本机回环端口上查找当前用户拥有的 IB Gateway Java 监听 PID。"""
    try:
        proc = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{int(port)}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    my_pid = os.getpid()
    for raw in (proc.stdout or "").splitlines():
        raw = raw.strip()
        if not raw.isdigit():
            continue
        pid = int(raw)
        if pid <= 1 or pid == my_pid:
            continue
        try:
            ps = subprocess.run(
                ["ps", "-p", str(pid), "-o", "comm="],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            comm = (ps.stdout or "").strip().lower()
        except Exception:
            comm = ""
        if any(tok in comm for tok in ("javaapplicationstub", "java", "ibgateway")):
            return pid
    return None


class GatewayFreezeDetector:
    """跟踪 IB Gateway 的 L7 握手假死状态与熔断退避。"""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        port_probe: Callable[[str, int], bool] | None = None,
        needs_2fa_probe: Callable[[], bool] | None = None,
        pid_finder: Callable[[int], int | None] | None = None,
        sigquit_sender: Callable[[int], None] | None = None,
    ) -> None:
        self.host = str(host or "127.0.0.1")
        self.port = int(port or 4001)
        self._port_probe = port_probe or tcp_port_open
        self._needs_2fa_probe = needs_2fa_probe or ibc_needs_2fa_active
        self._pid_finder = pid_finder or find_local_gateway_pid
        self._sigquit_sender = sigquit_sender or (lambda pid: os.kill(pid, signal.SIGQUIT))

        self.consecutive_handshake_timeouts: int = 0
        self.frozen: bool = False
        self.frozen_since: float = 0.0
        self.last_sigquit_at: float = 0.0
        self.needs_post_recovery_reconcile: bool = False
        self.next_connect_after: float = 0.0

    def is_loopback(self) -> bool:
        return self.host in {"127.0.0.1", "localhost", "::1"}

    def note_tcp_refused(self) -> None:
        """端口未监听（如 502 / 网关进程已退出）不是 JVM 死锁，清零假死计数。"""
        self.consecutive_handshake_timeouts = 0
        self.frozen = False
        self.frozen_since = 0.0
        self.next_connect_after = 0.0

    def note_connected(self, now: float | None = None) -> bool:
        """握手成功（收到 nextValidId）。返回是否刚从假死状态恢复。"""
        was_frozen = self.frozen
        if was_frozen or self.consecutive_handshake_timeouts > 0:
            self.needs_post_recovery_reconcile = True
        self.consecutive_handshake_timeouts = 0
        self.frozen = False
        self.frozen_since = 0.0
        self.next_connect_after = 0.0
        return was_frozen

    def note_connect_timeout(self, *, saw_502: bool, now: float | None = None) -> bool:
        """connect() 等待 nextValidId 超时后判定是否进入 GATEWAY_FROZEN。返回当前是否处于 frozen。"""
        t = time.monotonic() if now is None else float(now)
        if saw_502:
            self.note_tcp_refused()
            return False
        if self._needs_2fa_probe():
            self.consecutive_handshake_timeouts = 0
            return False
        if not self._port_probe(self.host, self.port):
            self.note_tcp_refused()
            return False
        self.consecutive_handshake_timeouts += 1
        if self.consecutive_handshake_timeouts >= FREEZE_THRESHOLD:
            if not self.frozen:
                self.frozen = True
                self.frozen_since = t
            self.next_connect_after = t + self.recommended_backoff_sec()
        return self.frozen

    def recommended_backoff_sec(self) -> float:
        if not self.frozen:
            return 0.0
        if self.consecutive_handshake_timeouts <= FREEZE_THRESHOLD:
            return FREEZE_BACKOFF_INITIAL_SEC
        return FREEZE_BACKOFF_MAX_SEC

    def should_skip_connect(self, now: float | None = None) -> bool:
        if not self.frozen:
            return False
        t = time.monotonic() if now is None else float(now)
        return t < self.next_connect_after

    def maybe_send_sigquit(self, now: float | None = None) -> int | None:
        """无阻塞发 SIGQUIT（kill -3）促使网关写入线程栈，15 分钟内最多一次；绝不发 SIGKILL。"""
        if not self.frozen or not self.is_loopback():
            return None
        t = time.monotonic() if now is None else float(now)
        if self.last_sigquit_at > 0.0 and t - self.last_sigquit_at < SIGQUIT_COOLDOWN_SEC:
            return None
        pid = self._pid_finder(self.port)
        if pid is None:
            return None
        try:
            self._sigquit_sender(pid)
            self.last_sigquit_at = t
            log.warning("IB Gateway 假死留证：已向监听 %s:%s 的 PID=%s 发送 SIGQUIT(kill -3)", self.host, self.port, pid)
            return pid
        except OSError as exc:
            log.warning("向网关 PID=%s 发送 SIGQUIT 失败：%s", pid, exc)
            return None

    def consume_post_recovery_reconcile(self) -> bool:
        if not self.needs_post_recovery_reconcile:
            return False
        self.needs_post_recovery_reconcile = False
        return True
