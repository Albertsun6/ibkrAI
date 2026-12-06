#!/usr/bin/env python3
"""launchd 常驻：Telegram 长轮询，处理峰哥的打分、复核、一键停止等指令。没配置 token 就退出（launchd 会稍后重试）。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fengge.config import ConfigStore  # noqa: E402
from fengge.telegram import CredentialError, TelegramAPI, load_credentials  # noqa: E402
from fengge.telegram_bot import run_forever  # noqa: E402


def main() -> int:
    store = ConfigStore()
    cfg = store.current()
    try:
        creds = load_credentials(cfg.telegram_secrets_file)
    except CredentialError as exc:
        print(f"Telegram 凭证不可用：{exc}", file=sys.stderr)
        time.sleep(300)
        return 1
    if creds is None:
        print("Telegram 还没配置 token / chat_id，5 分钟后再试", file=sys.stderr)
        time.sleep(300)
        return 1
    run_forever(store, TelegramAPI(creds.token, timeout=cfg.telegram_timeout_sec), creds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
