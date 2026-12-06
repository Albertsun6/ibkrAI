"""Telegram 指令处理（长轮询 getUpdates，独立进程 scripts/run_telegram_bot.py，launchd 保活）。

只接受峰哥本人：chat.id 和 from.id 都必须等于配置的 chat_id（私聊）。其他人发来的一律忽略并写审计日志，不回复。

支持：
- 按钮 / 回复 1–5：给简报打分
- 下单复核按钮「确认」「拒绝」，或 /ok <id>、/cancel <id>
- /stop（或「停止」「一键停止」）：一键停止
- /resume 确认：关闭一键停止
- /status：当前状态
- /help
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Callable

from fengge.audit import append_audit
from fengge.config import ConfigStore
from fengge.db import init_db, kv_get, kv_set, session
from fengge.ibkr_client import make_ibkr
from fengge.notify import Notifier, build_notifier
from fengge.orders import approve_now, cancel_pending, engage_kill_switch, release_kill_switch, today_spent
from fengge.ratings import latest_unrated_briefing, rate_briefing
from fengge.telegram import TelegramAPI, TelegramCredentials, TelegramError

HELP = (
    "可用指令：\n"
    "/stop 一键停止（撤掉所有未成交挂单和待复核订单，关闭自动下单）\n"
    "/resume 确认 —— 关闭一键停止\n"
    "/ok 编号 —— 立即放行待复核订单；/cancel 编号 —— 取消\n"
    "/status 当前状态\n"
    "直接回复 1–5 给最近一份简报打分（回复某份简报的消息则给那一份打分）"
)
STOP_WORDS = {"/stop", "停止", "一键停止", "/kill"}
OFFSET_KEY = "telegram_update_offset"
LAST_POLL_KEY = "telegram_last_poll"  # 自检用：机器人进程最近一次成功轮询的时间


class BotHandler:
    def __init__(
        self,
        store: ConfigStore,
        api: TelegramAPI,
        creds: TelegramCredentials,
        *,
        client_factory: Callable[..., Any] | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self.store = store
        self.api = api
        self.creds = creds
        self.client_factory = client_factory or (lambda cfg: make_ibkr(cfg, role="bot"))
        self._notifier = notifier

    @property
    def cfg(self):
        return self.store.current()

    def notifier(self) -> Notifier:
        return self._notifier or build_notifier(self.cfg)

    # ---------- 身份 ----------
    def authorized(self, chat_id: Any, user_id: Any) -> bool:
        try:
            return int(chat_id) == self.creds.chat_id and int(user_id) == self.creds.chat_id
        except (TypeError, ValueError):
            return False

    def _reject(self, kind: str, chat_id: Any, user_id: Any) -> None:
        append_audit(self.cfg.append_log, f"TELEGRAM rejected {kind} from chat={chat_id} user={user_id}")

    # ---------- 分派 ----------
    def handle_update(self, update: dict) -> str | None:
        if "callback_query" in update:
            return self._handle_callback(update["callback_query"])
        msg = update.get("message")
        if not msg:
            return None
        chat_id = (msg.get("chat") or {}).get("id")
        user_id = (msg.get("from") or {}).get("id")
        if not self.authorized(chat_id, user_id):
            self._reject("message", chat_id, user_id)
            return None
        reply = self.handle_text(msg.get("text") or "", reply_to=msg.get("reply_to_message"))
        if reply:
            self._reply(reply)
        return reply

    def _reply(self, text: str) -> None:
        try:
            self.api.send_message(self.creds.chat_id, text)
        except TelegramError:
            pass

    def _handle_callback(self, cq: dict) -> str | None:
        user_id = (cq.get("from") or {}).get("id")
        message = cq.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id", user_id)
        if not self.authorized(chat_id, user_id):
            self._reject("callback", chat_id, user_id)
            try:
                self.api.answer_callback(cq.get("id", ""), "无权限")
            except TelegramError:
                pass
            return None
        data = str(cq.get("data") or "")
        text = self.handle_callback_data(data)
        try:
            self.api.answer_callback(cq.get("id", ""), text)
            if message.get("message_id") and (data.startswith("ord:") or data.startswith("rate:")):
                self.api.clear_buttons(self.creds.chat_id, int(message["message_id"]))
        except TelegramError:
            pass
        self._reply(text)
        return text

    def handle_callback_data(self, data: str) -> str:
        m = re.fullmatch(r"rate:(\d+):([1-5])", data)
        if m:
            return self._rate(int(m.group(1)), int(m.group(2)))
        m = re.fullmatch(r"ord:(ok|no):(\d+)", data)
        if m:
            return self._order(m.group(1), int(m.group(2)))
        return "看不懂这个按钮"

    def handle_text(self, text: str, reply_to: dict | None = None) -> str:
        t = text.strip()
        low = t.lower()
        if low in STOP_WORDS or t in STOP_WORDS:
            cfg = self.cfg
            out = engage_kill_switch(self.store, self.client_factory(cfg), self.notifier())
            return f"已一键停止：取消待复核订单 {len(out['cancelled'])} 张，撤销挂单 {out['broker_cancelled']} 张。自动下单已关闭，发送「/resume 确认」可恢复。"
        if low.startswith("/resume"):
            if "确认" not in t:
                return "确定要恢复自动下单吗？请发送「/resume 确认」。恢复后仍受白名单和金额上限约束。"
            release_kill_switch(self.store, self.notifier())
            return "已关闭一键停止，自动下单恢复（仍受白名单、单笔 / 每日上限约束）。"
        m = re.fullmatch(r"/(ok|cancel)\s+#?(\d+)", low)
        if m:
            return self._order("ok" if m.group(1) == "ok" else "no", int(m.group(2)))
        if low in {"/status", "状态"}:
            return self.status_text()
        if low in {"/help", "/start", "帮助"}:
            return HELP
        if re.fullmatch(r"[1-5]", t):
            bid = self._briefing_from_reply(reply_to) or latest_unrated_briefing(self.cfg.sqlite_path)
            if bid is None:
                return "没找到 24 小时内未打分的简报。可以回复某份简报的消息再打分。"
            return self._rate(bid, int(t))
        if re.fullmatch(r"\d+", t):
            return "分数只能是 1–5。"
        return "收到。" + ("\n" + HELP if t.startswith("/") else "")

    # ---------- 动作 ----------
    def _briefing_from_reply(self, reply_to: dict | None) -> int | None:
        if not reply_to or "message_id" not in reply_to:
            return None
        with session(self.cfg.sqlite_path) as conn:
            row = conn.execute(
                "SELECT ref_id FROM tg_messages WHERE message_id = ? AND kind = 'briefing' ORDER BY id DESC LIMIT 1",
                (int(reply_to["message_id"]),),
            ).fetchone()
        return int(row["ref_id"]) if row and row["ref_id"] is not None else None

    def _rate(self, bid: int, rating: int) -> str:
        out = rate_briefing(self.cfg.sqlite_path, bid, rating, source="telegram")
        if not out["ok"]:
            return out["error"]
        return f"已记录：简报 #{bid}「{out['title']}」{rating} 分。谢谢峰哥！"

    def _order(self, action: str, pending_id: int) -> str:
        notifier = self.notifier()
        if action == "ok":
            out = approve_now(self.store, pending_id, notifier)
            return f"订单 #{pending_id} 已确认，几秒内过护栏后下单（模拟账户）。" if out["ok"] else out["error"]
        out = cancel_pending(self.store, pending_id, notifier, reason="峰哥在 Telegram 拒绝")
        return f"订单 #{pending_id} 已取消。" if out["ok"] else out["error"]

    def status_text(self) -> str:
        cfg = self.cfg
        with session(cfg.sqlite_path) as conn:
            pending = conn.execute(
                "SELECT COUNT(*) AS n FROM pending_orders WHERE status IN ('pending_review','modified')"
            ).fetchone()["n"]
            last = conn.execute("SELECT id, title, created_at FROM briefings ORDER BY id DESC LIMIT 1").fetchone()
        lines = [
            "账户：只连模拟账户（端口 4002）",
            f"一键停止：{'已打开（自动下单关闭）' if cfg.kill_switch else '未打开'}",
            f"待复核订单：{pending} 张",
            f"今日已用额度：US${today_spent(self.store):,.0f} / US${cfg.daily_cap_usd:,.0f}（单笔上限 US${cfg.single_order_cap_usd:,.0f}）",
            f"白名单：{', '.join(cfg.whitelist) or '（空，不会自动下单）'}",
        ]
        if last:
            lines.append(f"最近简报：#{last['id']} {last['title']}")
        return "\n".join(lines)

    # ---------- 轮询 ----------
    def poll_once(self, timeout: int = 50) -> int:
        raw = kv_get(self.cfg.sqlite_path, OFFSET_KEY)
        offset = int(raw) if raw else None
        updates = self.api.get_updates(offset, timeout=timeout)
        kv_set(self.cfg.sqlite_path, LAST_POLL_KEY, datetime.now(timezone.utc).isoformat())
        handled = 0
        for upd in updates:
            try:
                self.handle_update(upd)
            except Exception as exc:  # 单条出错不影响后面
                append_audit(self.cfg.append_log, f"TELEGRAM handler error {type(exc).__name__}: {exc}")
            kv_set(self.cfg.sqlite_path, OFFSET_KEY, str(int(upd["update_id"]) + 1))
            handled += 1
        return handled


def run_forever(store: ConfigStore, api: TelegramAPI, creds: TelegramCredentials) -> None:  # pragma: no cover
    init_db(store.current().sqlite_path)
    handler = BotHandler(store, api, creds)
    backoff = 5
    while True:
        try:
            handler.poll_once()
            backoff = 5
        except TelegramError as exc:
            append_audit(store.current().append_log, f"TELEGRAM poll error {exc} at {datetime.now(timezone.utc).isoformat()}")
            time.sleep(backoff)
            backoff = min(backoff * 2, 300)
