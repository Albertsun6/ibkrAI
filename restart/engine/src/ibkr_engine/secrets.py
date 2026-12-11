"""从环境变量和 macOS 钥匙串读密钥。仓库里不放真实值。"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Iterable

KEYCHAIN_SERVICE_PREFIX = "ibkr-engine"
KEYCHAIN_ACCOUNT = "ibkr-engine"

# 钥匙串条目名 → 环境变量名
KEYCHAIN_MAP = {
    "panel-token": "IBKR_ENGINE_PANEL_TOKEN",
    "assistant-token": "IBKR_ENGINE_ASSISTANT_TOKEN",
    "assistant-hmac": "IBKR_ENGINE_ASSISTANT_HMAC_SECRET",
    "webhook-secret": "IBKR_ENGINE_WEBHOOK_SECRET",
    "flex-token": "IBKR_ENGINE_FLEX_TOKEN",
    "grokbot-webhook-url": "IBKR_ENGINE_GROKBOT_WEBHOOK_URL",
    "grokbot-webhook-key": "IBKR_ENGINE_GROKBOT_WEBHOOK_KEY",
    "cursor-api-key": "IBKR_ENGINE_CURSOR_API_KEY",
    "finnhub-api-key": "IBKR_ENGINE_FINNHUB_API_KEY",
    "news-llm-api-key": "IBKR_ENGINE_NEWS_LLM_API_KEY",
    "gemini-api-key": "IBKR_ENGINE_GEMINI_API_KEY",
}


class SecretError(RuntimeError):
    pass


def _keychain_available() -> bool:
    return shutil.which("security") is not None and os.uname().sysname == "Darwin"


def read_keychain(entry: str) -> str | None:
    if (os.environ.get("IBKR_ENGINE_DISABLE_KEYCHAIN") or "").strip() == "1":
        return None
    if not _keychain_available():
        return None
    service = f"{KEYCHAIN_SERVICE_PREFIX}.{entry}"
    try:
        proc = subprocess.run(
            [
                "security",
                "find-generic-password",
                "-s",
                service,
                "-a",
                KEYCHAIN_ACCOUNT,
                "-w",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    value = (proc.stdout or "").strip()
    return value or None


def write_keychain(entry: str, value: str) -> None:
    if not _keychain_available():
        raise SecretError("当前系统没有 macOS security 命令，无法写入钥匙串")
    service = f"{KEYCHAIN_SERVICE_PREFIX}.{entry}"
    proc = subprocess.run(
        [
            "security",
            "add-generic-password",
            "-U",
            "-s",
            service,
            "-a",
            KEYCHAIN_ACCOUNT,
            "-w",
            value,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    if proc.returncode != 0:
        raise SecretError(proc.stderr.strip() or "写入钥匙串失败")


def resolve_secret(env_name: str, keychain_entry: str | None = None) -> str:
    """优先环境变量，其次钥匙串。空字符串视为未设置。"""
    env = (os.environ.get(env_name) or "").strip()
    if env:
        return env
    if keychain_entry:
        stored = read_keychain(keychain_entry)
        if stored:
            return stored
    return ""


def hydrate_keychain_into_environ(names: Iterable[tuple[str, str]] | None = None) -> None:
    """若环境变量为空，把钥匙串里的值写进 os.environ（不写回磁盘）。"""
    pairs = names or [(entry, env) for entry, env in KEYCHAIN_MAP.items()]
    for entry, env_name in pairs:
        if (os.environ.get(env_name) or "").strip():
            continue
        stored = read_keychain(entry)
        if stored:
            os.environ[env_name] = stored
