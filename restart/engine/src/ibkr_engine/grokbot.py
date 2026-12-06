"""Grok Bot 提醒。向可配置的 HTTPS webhook POST JSON。

未配置时只记日志。同一草稿同一事件由调用方用 event_key 保证只推一次。
不发送账户号。不接 Telegram。
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable

import httpx

from ibkr_engine.db import loads
from ibkr_engine.state_machine import EngineStore

log = logging.getLogger("ibkr_engine.grokbot")

_BANNED_KEYS = frozenset(
    {
        "account",
        "account_id",
        "accountid",
        "acct",
        "email",
        "token",
        "webhook_key",
        "authorization",
    }
)


def scrub(payload: dict[str, Any]) -> dict[str, Any]:
    """丢掉账户号和密钥字段。嵌套字典同样处理。"""
    out: dict[str, Any] = {}
    for key, value in payload.items():
        if str(key).strip().lower() in _BANNED_KEYS:
            continue
        if isinstance(value, dict):
            out[key] = scrub(value)
        else:
            out[key] = value
    return out


def draft_event_payload(event: str, draft: Any, panel_url: str) -> dict[str, Any]:
    from ibkr_engine.trading.confirm_id import short_draft_id

    extra = dict(getattr(draft, "extra", None) or {})
    option = {
        "expiry": extra.get("expiry") or "",
        "strike": extra.get("strike") or 0,
        "right": extra.get("right") or "",
        "multiplier": extra.get("multiplier") or (100 if (extra.get("sec_type") or "STK") == "OPT" else 1),
    }
    payload = {
        "event": event,
        "draft_id": draft.id,
        "short_id": short_draft_id(draft.id).upper(),
        "rule_id": draft.rule_id,
        "symbol": draft.symbol,
        "sec_type": extra.get("sec_type") or "STK",
        "option": option,
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "limit_price": draft.limit_price,
        "tif": extra.get("tif") or "DAY",
        "outside_rth": bool(extra.get("outside_rth")),
        "notional": draft.notional_usd,
        "reason_zh": draft.reason,
        "expires_at": extra.get("expires_at") or "",
        "panel_url": panel_url,
    }
    return scrub(payload)


class GrokBotNotifier:
    def __init__(
        self,
        url: str = "",
        key: str = "",
        *,
        header_name: str = "Authorization",
        header_template: str = "Bearer {key}",
        timeout: float = 8.0,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] | None = None,
        attempts: int = 3,
    ) -> None:
        self.url = (url or "").strip()
        self.key = key or ""
        self.header_name = (header_name or "Authorization").strip() or "Authorization"
        self.header_template = header_template or "Bearer {key}"
        self.timeout = timeout
        self._client = client
        self._sleep = sleep or time.sleep
        self.attempts = max(1, int(attempts))
        self._next_flush_at = 0.0

    @property
    def configured(self) -> bool:
        return self.url.lower().startswith("https://")

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers[self.header_name] = self.header_template.replace("{key}", self.key)
        return headers

    def send(self, payload: dict[str, Any]) -> bool:
        body_obj = scrub(payload)
        if not self.url:
            log.info(
                "Grok Bot 未配置，只记日志 event=%s draft_id=%s symbol=%s",
                body_obj.get("event"),
                body_obj.get("draft_id"),
                body_obj.get("symbol"),
            )
            return False
        if not self.configured:
            log.error("Grok Bot webhook 必须是 https，已拒绝发送并只记日志")
            return False
        raw = json.dumps(body_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        delays = [0.0]
        for i in range(1, self.attempts):
            delays.append(float(2 ** (i - 1)))
        client = self._client or httpx.Client(timeout=self.timeout)
        own = self._client is None
        try:
            for index, delay in enumerate(delays):
                if delay:
                    self._sleep(delay)
                try:
                    resp = client.post(self.url, content=raw, headers=self._headers())
                    if resp.status_code < 300:
                        return True
                    log.warning(
                        "Grok Bot 返回 HTTP %s，第 %s 次 event=%s",
                        resp.status_code,
                        index + 1,
                        body_obj.get("event"),
                    )
                except Exception:
                    log.exception("Grok Bot 发送失败，第 %s 次 event=%s", index + 1, body_obj.get("event"))
            self._next_flush_at = time.monotonic() + 30.0
            return False
        finally:
            if own:
                client.close()

    def flush_due(self, now_mono: float | None = None) -> bool:
        return (now_mono if now_mono is not None else time.monotonic()) >= self._next_flush_at


def emit_grok(
    store: EngineStore,
    notifier: GrokBotNotifier | None,
    event_key: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    """同一 event_key 只处理一次。未配置时记日志并标成已处理，避免重启后反复刷日志。"""
    clean = scrub(payload)
    is_new = store.record_event(event_key, event_type, clean)
    if not is_new:
        return
    if notifier is None or not notifier.configured:
        log.info(
            "Grok Bot 未配置，只记日志 event=%s draft_id=%s symbol=%s",
            event_type,
            clean.get("draft_id"),
            clean.get("symbol"),
        )
        store.mark_event_delivered(event_key)
        return
    if notifier.send(clean):
        store.mark_event_delivered(event_key)


# 状态页给峰哥看的提示。URL 为空时才出现。密钥不写在这句话里。
GROKBOT_URL_HINT = (
    "把例程「IBKR 挂单草稿提醒」的 Webhook URL 写入钥匙串 `ibkr-engine.grokbot-webhook-url`。"
)


def panel_grokbot_status(url: str, key: str) -> dict[str, Any]:
    """面板状态。返回 URL 和是否已配置。

    密钥只变成布尔，不进入返回值，也不截取任何一段。
    """
    shown = (url or "").strip()
    key_on = bool((key or "").strip())
    url_on = bool(shown)
    return {
        "configured": url_on,
        "configured_zh": "已配置" if url_on else "未配置",
        "url": shown,
        "url_zh": shown if url_on else "未配置",
        "hint": "" if url_on else GROKBOT_URL_HINT,
        "key_configured": key_on,
        "key_configured_zh": "已配置" if key_on else "未配置",
    }


def flush_grok(store: EngineStore, notifier: GrokBotNotifier | None) -> int:
    if notifier is None or not notifier.configured or not notifier.flush_due():
        return 0
    n = 0
    for row in store.undelivered_events():
        if not str(row["event_type"]).startswith("draft."):
            continue
        payload = loads(row["payload_json"])
        if notifier.send(payload):
            store.mark_event_delivered(row["event_key"])
            n += 1
        else:
            break
    return n
