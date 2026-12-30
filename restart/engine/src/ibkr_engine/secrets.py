"""从环境变量和 macOS 钥匙串读密钥。仓库里不放真实值。"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Iterable

KEYCHAIN_SERVICE_PREFIX = "ibkr-engine"
KEYCHAIN_ACCOUNT = "ibkr-engine"
# 安装包装出来的合天用自己的前缀（ADR-0040），同一台电脑上不会读到或改掉老安装的密钥。
KEYCHAIN_PREFIX_ENV = "IBKR_ENGINE_KEYCHAIN_PREFIX"
# 哪些环境变量是程序自己从钥匙串灌进来的。原地重启会带着环境变量走，靠它区分「用户设的」和「钥匙串来的」。
KEYCHAIN_LOADED_ENV = "IBKR_ENGINE_KEYCHAIN_LOADED"

# 钥匙串条目名 → 环境变量名
KEYCHAIN_MAP = {
    "panel-token": "IBKR_ENGINE_PANEL_TOKEN",
    "assistant-token": "IBKR_ENGINE_ASSISTANT_TOKEN",
    "assistant-hmac": "IBKR_ENGINE_ASSISTANT_HMAC_SECRET",
    "webhook-url": "IBKR_ENGINE_WEBHOOK_URL",
    "webhook-secret": "IBKR_ENGINE_WEBHOOK_SECRET",
    "flex-token": "IBKR_ENGINE_FLEX_TOKEN",
    "grokbot-webhook-url": "IBKR_ENGINE_GROKBOT_WEBHOOK_URL",
    "grokbot-webhook-key": "IBKR_ENGINE_GROKBOT_WEBHOOK_KEY",
    "cursor-api-key": "IBKR_ENGINE_CURSOR_API_KEY",
    "finnhub-api-key": "IBKR_ENGINE_FINNHUB_API_KEY",
    "polygon-api-key": "IBKR_ENGINE_POLYGON_API_KEY",
    "alpaca-api-key": "IBKR_ENGINE_ALPACA_API_KEY",
    "alpaca-api-secret": "IBKR_ENGINE_ALPACA_API_SECRET",
    "benzinga-api-key": "IBKR_ENGINE_BENZINGA_API_KEY",
    "news-llm-api-key": "IBKR_ENGINE_NEWS_LLM_API_KEY",
    "gemini-api-key": "IBKR_ENGINE_GEMINI_API_KEY",
}


class SecretError(RuntimeError):
    pass


def _service(entry: str) -> str:
    return f"{(os.environ.get(KEYCHAIN_PREFIX_ENV) or '').strip() or KEYCHAIN_SERVICE_PREFIX}.{entry}"


def _keychain_available() -> bool:
    return shutil.which("security") is not None and os.uname().sysname == "Darwin"


def read_keychain(entry: str) -> str | None:
    if (os.environ.get("IBKR_ENGINE_DISABLE_KEYCHAIN") or "").strip() == "1":
        return None
    if not _keychain_available():
        return None
    service = _service(entry)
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


def keychain_problem() -> str:
    """能用返回空串，不能用返回给人看的原因。"""
    if (os.environ.get("IBKR_ENGINE_DISABLE_KEYCHAIN") or "").strip() == "1":
        return "这个面板启动时关闭了钥匙串，不能在网页里保存密钥。"
    if not _keychain_available():
        return "这台电脑没有 macOS 钥匙串，暂时不能在网页里保存密钥。程序不会把密钥明文写进文件。"
    return ""


def has_keychain(entry: str) -> bool:
    """只看有没有这一条，不取出内容。"""
    if keychain_problem():
        return False
    try:
        proc = subprocess.run(
            ["security", "find-generic-password", "-s", _service(entry), "-a", KEYCHAIN_ACCOUNT],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def write_keychain(entry: str, value: str) -> None:
    """密钥走标准输入，不放命令行参数（参数能被同机其他进程看到）。

    ``security -i`` 写失败也返回 0，所以必须读回核对。报错不带 security 的原文，避免带出密钥。
    """
    problem = keychain_problem()
    if problem:
        raise SecretError(problem)
    line = (
        f"add-generic-password -U -s {_service(entry)} -a {KEYCHAIN_ACCOUNT} "
        f"-X {value.encode('utf-8').hex()}\n"
    )
    try:
        subprocess.run(
            ["security", "-i"], input=line, check=False, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        raise SecretError("写入钥匙串失败，请稍后再试。") from None
    if read_keychain(entry) != value:
        raise SecretError("写入钥匙串失败。钥匙串可能被锁住了，请解锁后再试。")


def remove_secret(entry: str) -> None:
    """从钥匙串和当前进程里去掉。"""
    if _keychain_available():
        subprocess.run(
            ["security", "delete-generic-password", "-s", _service(entry), "-a", KEYCHAIN_ACCOUNT],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
    drop_keychain_env(KEYCHAIN_MAP[entry])


def loaded_from_keychain(env_name: str) -> bool:
    return env_name in (os.environ.get(KEYCHAIN_LOADED_ENV) or "").split(",")


def _put_env(env_name: str, value: str) -> None:
    os.environ[env_name] = value
    names = {n for n in (os.environ.get(KEYCHAIN_LOADED_ENV) or "").split(",") if n} | {env_name}
    os.environ[KEYCHAIN_LOADED_ENV] = ",".join(sorted(names))


def drop_keychain_env(env_name: str) -> None:
    """忘掉从钥匙串读进环境的值。原地重启会带着环境变量，换到模拟盘账本时不能留着实盘的令牌。"""
    if loaded_from_keychain(env_name):
        os.environ.pop(env_name, None)
        names = {n for n in os.environ[KEYCHAIN_LOADED_ENV].split(",") if n} - {env_name}
        os.environ[KEYCHAIN_LOADED_ENV] = ",".join(sorted(names))


def save_secret(entry: str, value: str) -> None:
    """写进钥匙串，并让当前进程和原地重启后的进程都用新值。"""
    write_keychain(entry, value)
    _put_env(KEYCHAIN_MAP[entry], value)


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
            _put_env(env_name, stored)
