#!/usr/bin/env python3
"""Telegram 一次性配置：验证 bot token、找出峰哥的 chat_id、写 secrets/telegram.json（权限 600）。

步骤（在峰哥 Mac 的「终端」里，~/ai-stock 下）：
1. 先在 Telegram 里给新建的机器人发一句 /start（否则找不到 chat_id）
2. .venv/bin/python scripts/telegram_setup.py
   按提示粘贴 token（输入时不显示），脚本列出最近给机器人发过消息的私聊，确认是峰哥本人后写入配置。
也可以：--chat-id 123456 直接指定；--dry-run 只验证不写文件。token 不会打印到屏幕或日志。
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fengge.telegram import TelegramAPI, TelegramError  # noqa: E402


def discover_chats(api: TelegramAPI) -> list[dict]:
    """从 getUpdates 里找私聊（chat.type == private），按 chat_id 去重。"""
    seen: dict[int, dict] = {}
    for upd in api.get_updates(None, timeout=0):
        msg = upd.get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("type") == "private" and chat.get("id") is not None:
            seen[int(chat["id"])] = {
                "chat_id": int(chat["id"]),
                "name": " ".join(x for x in (chat.get("first_name"), chat.get("last_name")) if x) or "",
                "username": chat.get("username") or "",
                "text": (msg.get("text") or "")[:30],
            }
    return list(seen.values())


def write_secrets(path: Path, token: str, chat_id: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"token": token, "chat_id": chat_id}, fh)
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def main(argv: list[str] | None = None, *, transport=None, token: str | None = None, answer=input) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat-id", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "secrets" / "telegram.json"))
    a = ap.parse_args(argv)
    token = token or getpass.getpass("粘贴 BotFather 给的 token（不显示）：").strip()
    api = TelegramAPI(token, transport=transport)
    try:
        me = api.call("getMe")
    except TelegramError as exc:
        print(f"token 无效或连不上 Telegram：{exc}")
        return 1
    print(f"机器人：@{me.get('username')}（{me.get('first_name')}）")
    chat_id = a.chat_id
    if chat_id is None:
        chats = discover_chats(api)
        if not chats:
            print("没找到私聊。请先在 Telegram 里给这个机器人发一句 /start，再重新运行。")
            return 1
        for i, c in enumerate(chats, 1):
            print(f"{i}. chat_id={c['chat_id']} 名字={c['name']} @{c['username']} 最近消息「{c['text']}」")
        pick = answer("哪一个是峰哥本人？输入序号：").strip()
        if not pick.isdigit() or not 1 <= int(pick) <= len(chats):
            print("没有选择，退出。")
            return 1
        chat_id = chats[int(pick) - 1]["chat_id"]
    if a.dry_run:
        print(f"（演练）会写入 {a.out}：chat_id={chat_id}，权限 600")
        return 0
    write_secrets(Path(a.out), token, chat_id)
    print(f"已写入 {a.out}（权限 600）。机器人只接受 chat_id={chat_id} 的指令。")
    try:
        api.send_message(chat_id, "✅ 美股监控已连上 Telegram。发送 /help 查看指令。")
    except TelegramError as exc:
        print(f"测试消息没发出去：{exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
