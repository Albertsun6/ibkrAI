"""Telegram Bot API 的最小封装（只用 sendMessage / answerCallbackQuery / editMessageReplyMarkup / getUpdates）。

官方文档：https://core.telegram.org/bots/api
- 请求格式 https://api.telegram.org/bot<token>/METHOD_NAME，返回 JSON，字段 ok / result / description
- 单条消息文本 1–4096 字符；callback_data 1–64 字节
凭证只从环境变量或本机权限 600 的 secrets/telegram.json 读，不写进仓库、不进日志。
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

API_BASE = "https://api.telegram.org"
MAX_TEXT = 4096
SAFE_CHUNK = 3800

ENV_TOKEN = "FENGGE_TG_TOKEN"
ENV_CHAT_ID = "FENGGE_TG_CHAT_ID"


class TelegramError(RuntimeError):
    pass


class CredentialError(RuntimeError):
    pass


@dataclass(frozen=True)
class TelegramCredentials:
    token: str
    chat_id: int  # 峰哥本人和机器人的私聊 chat_id（私聊里等于他的 user id）

    def __repr__(self) -> str:  # 不把 token 打进日志
        return f"TelegramCredentials(token=***, chat_id={self.chat_id})"


def load_credentials(secrets_file: Path, env: Mapping[str, str] | None = None) -> TelegramCredentials | None:
    env = os.environ if env is None else env
    token = (env.get(ENV_TOKEN) or "").strip()
    chat = (env.get(ENV_CHAT_ID) or "").strip()
    if token and chat:
        return TelegramCredentials(token, int(chat))
    path = Path(secrets_file)
    if not path.exists():
        return None
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise CredentialError(f"{path} 权限是 {oct(mode)}，必须是 600（chmod 600 {path}），已拒绝读取")
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError as exc:
        raise CredentialError(f"{path} 不是合法 JSON") from exc
    token = str(data.get("token") or "").strip()
    chat = str(data.get("chat_id") or "").strip()
    if not token or not chat:
        return None
    return TelegramCredentials(token, int(chat))


Transport = Callable[[str, dict[str, Any], float], dict[str, Any]]


def _httpx_transport(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    import httpx

    resp = httpx.post(url, json=payload, timeout=timeout)
    try:
        return resp.json()
    except ValueError as exc:
        raise TelegramError(f"Telegram 返回非 JSON（HTTP {resp.status_code}）") from exc


class TelegramAPI:
    def __init__(self, token: str, *, transport: Transport | None = None, timeout: float = 10) -> None:
        self._token = token
        self._transport = transport or _httpx_transport
        self.timeout = timeout

    def call(self, method: str, http_timeout: float | None = None, **params: Any) -> Any:
        url = f"{API_BASE}/bot{self._token}/{method}"
        payload = {k: v for k, v in params.items() if v is not None}
        try:
            data = self._transport(url, payload, http_timeout or self.timeout)
        except TelegramError:
            raise
        except Exception as exc:  # 网络错误
            raise TelegramError(f"{method} 请求失败：{type(exc).__name__}") from exc
        if not isinstance(data, dict) or not data.get("ok"):
            desc = data.get("description") if isinstance(data, dict) else "未知错误"
            raise TelegramError(f"{method} 失败：{desc}")
        return data.get("result")

    def send_message(self, chat_id: int, text: str, *, reply_markup: dict | None = None,
                     reply_to_message_id: int | None = None) -> dict:
        params: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[:MAX_TEXT],
            "reply_markup": reply_markup,
            "link_preview_options": {"is_disabled": True},
        }
        if reply_to_message_id:
            params["reply_parameters"] = {"message_id": reply_to_message_id, "allow_sending_without_reply": True}
        return self.call("sendMessage", **params)

    def answer_callback(self, callback_query_id: str, text: str = "") -> Any:
        return self.call("answerCallbackQuery", callback_query_id=callback_query_id, text=text[:190])

    def clear_buttons(self, chat_id: int, message_id: int) -> Any:
        return self.call("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id,
                         reply_markup={"inline_keyboard": []})

    def get_updates(self, offset: int | None, timeout: int = 50) -> list[dict]:
        return self.call(
            "getUpdates",
            http_timeout=timeout + 10,
            offset=offset,
            timeout=timeout,
            allowed_updates=["message", "callback_query"],
        ) or []


def chunk_text(text: str, limit: int = SAFE_CHUNK) -> list[str]:
    text = text or ""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) > limit:
            chunks.append(current)
            current = ""
        current += line
    if current:
        chunks.append(current)
    return chunks


def rating_keyboard(briefing_id: int) -> dict:
    return {"inline_keyboard": [[{"text": str(n), "callback_data": f"rate:{briefing_id}:{n}"} for n in range(1, 6)]]}


def review_keyboard(pending_id: int) -> dict:
    return {
        "inline_keyboard": [[
            {"text": "✅ 确认，立即下单", "callback_data": f"ord:ok:{pending_id}"},
            {"text": "❌ 拒绝，取消", "callback_data": f"ord:no:{pending_id}"},
        ]]
    }
