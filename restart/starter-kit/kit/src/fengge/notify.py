from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Protocol
from urllib import error, request

from fengge.config import AppConfig
from fengge.db import session


class Notifier(Protocol):
    def send(self, title: str, body: str, *, level: str = "info") -> None: ...


class WebNotifier:
    def __init__(self, sqlite_path) -> None:
        self.sqlite_path = sqlite_path

    def send(self, title: str, body: str, *, level: str = "info") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with session(self.sqlite_path) as conn:
            conn.execute(
                "INSERT INTO notifications (title, body, channel, created_at) VALUES (?, ?, ?, ?)",
                (title, body, "web", now),
            )
            conn.execute(
                "INSERT INTO alerts (title, body, level, created_at, read) VALUES (?, ?, ?, ?, 0)",
                (title, body, level, now),
            )


class WebhookNotifier:
    def __init__(self, url: str, inner: Notifier | None = None) -> None:
        self.url = url
        self.inner = inner

    def send(self, title: str, body: str, *, level: str = "info") -> None:
        if self.inner:
            self.inner.send(title, body, level=level)
        if not self.url:
            return
        payload = json.dumps({"title": title, "body": body, "level": level}, ensure_ascii=False).encode()
        req = request.Request(
            self.url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            request.urlopen(req, timeout=8)
        except error.URLError:
            pass


class EmailStubNotifier:
    """Does not send mail. Writes a web notification that email is configured as stub."""

    def __init__(self, to_addr: str, inner: Notifier | None = None) -> None:
        self.to_addr = to_addr
        self.inner = inner

    def send(self, title: str, body: str, *, level: str = "info") -> None:
        note = f"{body}\n\n（邮件通道为占位：将发往 {self.to_addr or '未填写'}）"
        if self.inner:
            self.inner.send(title, note, level=level)


def build_notifier(cfg: AppConfig) -> Notifier:
    web = WebNotifier(cfg.sqlite_path)
    channel = (cfg.notify_channel or "web").lower()
    if channel == "webhook":
        return WebhookNotifier(cfg.webhook_url, inner=web)
    if channel == "email":
        return EmailStubNotifier(cfg.email_to, inner=web)
    return web
