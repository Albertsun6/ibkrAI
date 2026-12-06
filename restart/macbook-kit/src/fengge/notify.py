"""推送：Telegram 机器人为主；Telegram 不可用时写本机网页并发 macOS 系统通知。

所有消息无论走哪个通道，都先写进本机 SQLite（网页「提醒」页可查），作为记录和兜底。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime, timezone
from typing import Callable, Protocol

from fengge.config import AppConfig
from fengge.db import session
from fengge.telegram import (
    CredentialError,
    TelegramAPI,
    TelegramCredentials,
    TelegramError,
    chunk_text,
    load_credentials,
    rating_keyboard,
    review_keyboard,
)


class Notifier(Protocol):
    def send(self, title: str, body: str, *, level: str = "info") -> None: ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WebNotifier:
    """写本机网页（SQLite alerts / notifications 表）。"""

    channel = "web"

    def __init__(self, sqlite_path) -> None:
        self.sqlite_path = sqlite_path

    def send(self, title: str, body: str, *, level: str = "info", channel: str = "web") -> None:
        now = _now()
        with session(self.sqlite_path) as conn:
            conn.execute(
                "INSERT INTO notifications (title, body, channel, created_at) VALUES (?, ?, ?, ?)",
                (title, body, channel, now),
            )
            conn.execute(
                "INSERT INTO alerts (title, body, level, created_at, read) VALUES (?, ?, ?, ?, 0)",
                (title, body, level, now),
            )

    def send_briefing(self, briefing_id: int, title: str, body: str) -> None:
        self.send(title, body[:1500] + f"\n\n请在网页「简报」#{briefing_id} 打 1–5 分。", level="info")

    def send_order_review(self, pending_id: int, title: str, body: str) -> None:
        self.send(title, body + "\n可在网页「待执行订单」取消或修改。", level="warn")


Runner = Callable[[list[str]], int]


def _default_runner(args: list[str]) -> int:
    return subprocess.run(args, capture_output=True, timeout=10, check=False).returncode


class MacOSNotifier:
    """用 osascript 发 macOS 系统通知。

    标题和正文通过 argv 传入（on run argv），不拼进 AppleScript 字符串，避免引号注入。
    Linux 上没有 osascript：available() 返回 False，测试里用假的 runner。
    """

    def __init__(self, *, enabled: bool = True, runner: Runner | None = None, force_available: bool | None = None) -> None:
        self.enabled = enabled
        self.runner = runner or _default_runner
        self.force_available = force_available

    def available(self) -> bool:
        if not self.enabled:
            return False
        if self.force_available is not None:
            return self.force_available
        return sys.platform == "darwin" and shutil.which("osascript") is not None

    @staticmethod
    def build_args(title: str, body: str) -> list[str]:
        return [
            "/usr/bin/osascript",
            "-e", "on run argv",
            "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
            "-e", "end run",
            title[:120],
            body[:400],
        ]

    def send(self, title: str, body: str, *, level: str = "info") -> bool:
        if not self.available():
            return False
        try:
            return self.runner(self.build_args(title, body)) == 0
        except Exception:
            return False


class FallbackNotifier:
    """网页 + macOS 通知（Telegram 没配置或暂时不可用时用）。"""

    channel = "fallback"

    def __init__(self, web: WebNotifier, macos: MacOSNotifier, reason: str = "") -> None:
        self.web = web
        self.macos = macos
        self.reason = reason

    def send(self, title: str, body: str, *, level: str = "info") -> None:
        self.web.send(title, body, level=level, channel="web+macos")
        self.macos.send(title, body, level=level)

    def send_briefing(self, briefing_id: int, title: str, body: str) -> None:
        self.web.send_briefing(briefing_id, title, body)
        self.macos.send(title, "新简报已写入本机网页，请打开 http://127.0.0.1:48721 查看并打分")

    def send_order_review(self, pending_id: int, title: str, body: str) -> None:
        self.web.send_order_review(pending_id, title, body)
        self.macos.send(title, body)


class TelegramNotifier:
    channel = "telegram"

    def __init__(self, api: TelegramAPI, creds: TelegramCredentials, web: WebNotifier, macos: MacOSNotifier) -> None:
        self.api = api
        self.creds = creds
        self.web = web
        self.fallback = FallbackNotifier(web, macos)

    def _record_message(self, message: dict | None, kind: str, ref_id: int | None) -> None:
        if not message or "message_id" not in message:
            return
        with session(self.web.sqlite_path) as conn:
            conn.execute(
                "INSERT INTO tg_messages (message_id, chat_id, kind, ref_id, created_at) VALUES (?, ?, ?, ?, ?)",
                (int(message["message_id"]), self.creds.chat_id, kind, ref_id, _now()),
            )

    def _fail(self, title: str, body: str, level: str, exc: Exception) -> None:
        self.fallback.send(title, body, level=level)
        self.web.send("Telegram 推送失败，已改用网页和系统通知", str(exc), level="warn", channel="web")

    def send(self, title: str, body: str, *, level: str = "info") -> None:
        self.web.send(title, body, level=level, channel="telegram")
        icon = {"error": "🔴 ", "warn": "🟠 "}.get(level, "")
        try:
            for part in chunk_text(f"{icon}{title}\n\n{body}"):
                msg = self.api.send_message(self.creds.chat_id, part)
                self._record_message(msg, "alert", None)
        except TelegramError as exc:
            self._fail(title, body, level, exc)

    def send_briefing(self, briefing_id: int, title: str, body: str) -> None:
        self.web.send(title, body[:1500], level="info", channel="telegram")
        parts = chunk_text(f"📰 {title}（#{briefing_id}）\n\n{body}")
        try:
            for i, part in enumerate(parts):
                last = i == len(parts) - 1
                if last:
                    part = part + "\n\n请给这份简报打分：点下面 1–5，或直接回复这条消息一个数字。"
                msg = self.api.send_message(
                    self.creds.chat_id, part, reply_markup=rating_keyboard(briefing_id) if last else None
                )
                self._record_message(msg, "briefing", briefing_id)
        except TelegramError as exc:
            self._fail(title, "新简报已写入本机网页。", "info", exc)

    def send_order_review(self, pending_id: int, title: str, body: str) -> None:
        self.web.send(title, body, level="warn", channel="telegram")
        try:
            msg = self.api.send_message(
                self.creds.chat_id,
                f"🟠 {title}\n\n{body}\n\n点「确认」立即下单，点「拒绝」取消；不处理就到时自动下单。"
                f"\n也可以回复 /ok {pending_id} 或 /cancel {pending_id}。",
                reply_markup=review_keyboard(pending_id),
            )
            self._record_message(msg, "order", pending_id)
        except TelegramError as exc:
            self._fail(title, body, "warn", exc)


def send_briefing(notifier: Notifier, briefing_id: int, title: str, body: str) -> None:
    fn = getattr(notifier, "send_briefing", None)
    if callable(fn):
        fn(briefing_id, title, body)
    else:
        notifier.send(title, body[:1500], level="info")


def send_order_review(notifier: Notifier, pending_id: int, title: str, body: str) -> None:
    fn = getattr(notifier, "send_order_review", None)
    if callable(fn):
        fn(pending_id, title, body)
    else:
        notifier.send(title, body, level="warn")


def build_notifier(
    cfg: AppConfig,
    *,
    transport=None,
    macos: MacOSNotifier | None = None,
    env=None,
) -> Notifier:
    web = WebNotifier(cfg.sqlite_path)
    macos = macos or MacOSNotifier(enabled=cfg.macos_notify_fallback)
    if (cfg.notify_channel or "telegram").lower() != "telegram":
        return FallbackNotifier(web, macos, reason="通道设为网页")
    try:
        creds = load_credentials(cfg.telegram_secrets_file, env=env)
    except CredentialError as exc:
        return FallbackNotifier(web, macos, reason=str(exc))
    if creds is None:
        return FallbackNotifier(web, macos, reason="Telegram 未配置 token / chat_id")
    api = TelegramAPI(creds.token, transport=transport, timeout=cfg.telegram_timeout_sec)
    return TelegramNotifier(api, creds, web, macos)
