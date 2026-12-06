#!/usr/bin/env python3
"""根据 IBC 日志写 2FA 钩子和登录失败暂停。

事件日志只写固定的中文句子，不抄 IBC 的原始行，避免把界面上的账号文字带出来。
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

HOOK_NAME = "needs-2fa"
HOLD_NAME = "hold"

MSG_NEEDS_2FA = "需要手机 IBKR App 确认登录（2FA）。确认完成后，状态文件 needs-2fa 会被删掉。"
MSG_2FA_RETRY = "2FA 超时，IBC 将重新发起登录。请在手机 IBKR App 上确认。"
MSG_2FA_EXIT = "手机确认后登录仍未完成，IBC 将退出。拉起后需要再次在手机上确认。"
MSG_RUNNING = "登录已完成，已清除 2FA 待确认状态。"
MSG_LOGIN_FAILED = "IBKR 登录失败。请检查钥匙串里的用户名和密码。"
MSG_HOLD = "连续登录失败，已暂停自动重试，避免反复提交密码。请检查钥匙串后删除 hold 文件，再重新加载 launchd。"
MSG_TOO_MANY = "IBKR 提示登录失败次数过多，已暂停自动重试。请等官方要求的时间过去，并检查钥匙串密码。删除 hold 文件后再加载 launchd。"


def now_local() -> datetime:
    return datetime.now().astimezone()


def _chmod(path: Path, mode: int) -> None:
    os.chmod(path, mode)


def _write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    _chmod(path, mode)


def append_event(events: Path, message: str, now: datetime) -> None:
    events.parent.mkdir(parents=True, exist_ok=True)
    with events.open("a", encoding="utf-8") as handle:
        handle.write(f"{now.isoformat(timespec='seconds')} {message}\n")
    _chmod(events, 0o600)


def write_state(status_dir: Path, state: str, message: str, now: datetime) -> None:
    body = (
        f"state={state}\n"
        f"updated={now.isoformat(timespec='seconds')}\n"
        f"message={message}\n"
    )
    _write(status_dir / "state", body, 0o644)


def write_hook(status_dir: Path, state: str, message: str, now: datetime) -> None:
    hook = status_dir / HOOK_NAME
    since = now
    if hook.is_file():
        for line in hook.read_text(encoding="utf-8").splitlines():
            if line.startswith("since="):
                try:
                    since = datetime.fromisoformat(line.split("=", 1)[1])
                except ValueError:
                    since = now
                break
    since_text = since.isoformat(timespec="seconds")
    body = f"hook=needs-2fa\nstate={state}\nsince={since_text}\nmessage={message}\n"
    _write(hook, body, 0o644)
    payload = {"hook": "needs-2fa", "state": state, "since": since_text, "message": message}
    _write(status_dir / "needs-2fa.json", json.dumps(payload, ensure_ascii=False, indent=2) + "\n", 0o644)


def clear_hook(status_dir: Path) -> None:
    for name in (HOOK_NAME, "needs-2fa.json"):
        path = status_dir / name
        if path.exists():
            path.unlink()


def write_hold(status_dir: Path, message: str, now: datetime) -> None:
    body = f"hook=login-hold\nsince={now.isoformat(timespec='seconds')}\nmessage={message}\n"
    _write(status_dir / HOLD_NAME, body, 0o644)


def record_login_failure(status_dir: Path, now: datetime, max_n: int, window_sec: int) -> bool:
    path = status_dir / "login-failures"
    times: list[datetime] = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                times.append(datetime.fromisoformat(line))
            except ValueError:
                continue
    times.append(now)
    kept = [item for item in times if (now - item).total_seconds() <= window_sec]
    _write(path, "".join(item.isoformat(timespec="seconds") + "\n" for item in kept), 0o600)
    return len(kept) >= max_n


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            return sock.connect_ex((host, port)) == 0
    except OSError:
        return False


class Watcher:
    def __init__(
        self,
        status_dir: Path,
        events: Path,
        *,
        max_failures: int = 3,
        window_sec: int = 900,
    ) -> None:
        self.status_dir = status_dir
        self.events = events
        self.max_failures = max_failures
        self.window_sec = window_sec
        self.running_noted = False

    def apply_line(self, line: str, now: datetime | None = None) -> str | None:
        moment = now or now_local()
        text = line.strip()
        if text == "Second Factor Authentication initiated":
            self._needs(MSG_NEEDS_2FA, moment)
            return "needs-2fa"
        if text.startswith("Re-login after second factor authentication timeout"):
            self._needs(MSG_2FA_RETRY, moment)
            return "needs-2fa"
        if "login has not completed after Second Factor Authentication" in text:
            self._needs(MSG_2FA_EXIT, moment, state="2fa-timeout")
            return "2fa-timeout"
        if text.startswith("Login has already completed"):
            return self.mark_running(moment)
        if text == "Login failed":
            append_event(self.events, MSG_LOGIN_FAILED, moment)
            if record_login_failure(self.status_dir, moment, self.max_failures, self.window_sec):
                self._hold(MSG_HOLD, moment)
                return "hold"
            write_state(self.status_dir, "login-failed", MSG_LOGIN_FAILED, moment)
            return "login-failed"
        if "Too many failed login attempts" in text:
            self._hold(MSG_TOO_MANY, moment)
            return "hold"
        return None

    def _needs(self, message: str, now: datetime, state: str = "needs-2fa") -> None:
        write_hook(self.status_dir, state, message, now)
        write_state(self.status_dir, state, message, now)
        hook = self.status_dir / HOOK_NAME
        append_event(self.events, f"{message} 钩子文件：{hook}", now)

    def _hold(self, message: str, now: datetime) -> None:
        write_hold(self.status_dir, message, now)
        write_state(self.status_dir, "hold", message, now)
        append_event(self.events, message, now)

    def mark_running(self, now: datetime | None = None) -> str:
        moment = now or now_local()
        clear_hook(self.status_dir)
        write_state(self.status_dir, "running", MSG_RUNNING, moment)
        if not self.running_noted:
            append_event(self.events, MSG_RUNNING, moment)
            self.running_noted = True
        return "running"


def follow(log_path: Path, watcher: Watcher, api_port: int, start_offset: int) -> int:
    deadline = time.time() + 30
    while not log_path.exists():
        if time.time() > deadline:
            print(f"等不到日志文件 {log_path}", file=sys.stderr)
            return 1
        time.sleep(0.2)
    with log_path.open(encoding="utf-8", errors="replace") as handle:
        # 从本次启动前的末尾接着读。不要先 seek 到最新，否则启动竞态会漏掉开头几行。
        handle.seek(max(start_offset, 0))
        while True:
            line = handle.readline()
            if line:
                if watcher.apply_line(line) == "hold":
                    return 75
                continue
            if api_port and port_open(api_port):
                watcher.mark_running()
            time.sleep(1)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="IBC 2FA 状态钩子")
    parser.add_argument("--status-dir", type=Path)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--start-offset", type=int, default=0)
    parser.add_argument("--api-port", type=int, default=0)
    parser.add_argument("--check-port", type=int)
    parser.add_argument("--write-state")
    parser.add_argument("--message", default="")
    parser.add_argument("--max-login-failures", type=int, default=3)
    parser.add_argument("--failure-window-sec", type=int, default=900)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.check_port is not None:
        return 0 if port_open(args.check_port) else 1
    if not args.status_dir:
        print("缺少 --status-dir", file=sys.stderr)
        return 2
    events = args.events or (args.status_dir.parent / "logs" / "gateway-events.log")
    if args.write_state:
        write_state(args.status_dir, args.write_state, args.message, now_local())
        return 0
    watcher = Watcher(
        args.status_dir,
        events,
        max_failures=args.max_login_failures,
        window_sec=args.failure_window_sec,
    )
    if args.follow:
        if not args.log:
            print("跟日志需要 --log", file=sys.stderr)
            return 2
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        return follow(args.log, watcher, args.api_port, args.start_offset)
    print("没有要做的事。用 --follow、--check-port 或 --write-state。", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
