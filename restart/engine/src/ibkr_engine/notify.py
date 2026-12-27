"""Webhook 告警投递器与未送达事件的重试冲刷逻辑。"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

import httpx

from ibkr_engine.db import loads
from ibkr_engine.state_machine import EngineStore

log = logging.getLogger("ibkr_engine.notify")


class WebhookNotifier:
    def __init__(self, url: str, secret: str = "", timeout: float = 8.0, client: httpx.Client | None = None) -> None:
        self.url = (url or "").strip()
        self.secret = secret
        self.timeout = timeout
        self._client = client

    def send(self, event_type: str, payload: dict[str, Any]) -> bool:
        if not self.url:
            return False
        body = json.dumps(
            {"event": event_type, **payload},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.secret:
            headers["X-Engine-Signature"] = hmac.new(
                self.secret.encode("utf-8"), body, hashlib.sha256
            ).hexdigest()
        client = self._client or httpx.Client(timeout=self.timeout)
        own = self._client is None
        try:
            resp = client.post(self.url, content=body, headers=headers)
            resp.raise_for_status()
            return True
        except Exception as exc:
            # 地址本身就是凭据，而 httpx 的报错原文带着地址，所以只记类型和状态码。
            status = getattr(getattr(exc, "response", None), "status_code", "")
            log.error("webhook 发送失败 event=%s %s %s", event_type, type(exc).__name__, status)
            return False
        finally:
            if own:
                client.close()


def emit(
    store: EngineStore,
    notifier: WebhookNotifier | None,
    event_key: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    """按 event_key 幂等：重启后已记录的事件不再作为新草稿/新报告重发。"""
    is_new = store.record_event(event_key, event_type, payload)
    if not is_new:
        return
    if notifier is None or not notifier.url:
        store.mark_event_delivered(event_key)
        return
    if notifier.send(event_type, payload):
        store.mark_event_delivered(event_key)


def flush_undelivered(store: EngineStore, notifier: WebhookNotifier | None) -> int:
    if notifier is None or not notifier.url:
        return 0
    n = 0
    for row in store.undelivered_events():
        payload = loads(row["payload_json"])
        if notifier.send(row["event_type"], payload):
            store.mark_event_delivered(row["event_key"])
            n += 1
    return n
