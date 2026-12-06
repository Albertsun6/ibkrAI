"""改动 4：Telegram 推送（假 transport）、只认峰哥 chat_id、打分、复核按钮、一键停止、兜底网页 + macOS 通知。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from fakes import FakeRunner, FakeTelegram
from fengge.db import session
from fengge.ibkr_client import MockIBKRClient
from fengge.models import ProposedOrder
from fengge.notify import FallbackNotifier, MacOSNotifier, TelegramNotifier, WebNotifier, build_notifier
from fengge.orders import execute_due, propose_and_guard
from fengge.pipeline import save_briefing
from fengge.telegram import CredentialError, TelegramAPI, TelegramCredentials, chunk_text, load_credentials
from fengge.telegram_bot import BotHandler

CHAT = 777000111
STRANGER = 123456


@pytest.fixture
def tg(store):
    fake = FakeTelegram()
    creds = TelegramCredentials("TEST:TOKEN", CHAT)
    runner = FakeRunner()
    macos = MacOSNotifier(runner=runner, force_available=True)
    notifier = TelegramNotifier(TelegramAPI(creds.token, transport=fake), creds, WebNotifier(store.current().sqlite_path), macos)
    client = MockIBKRClient()
    bot = BotHandler(store, TelegramAPI(creds.token, transport=fake), creds, client_factory=lambda cfg: client, notifier=notifier)
    return {"fake": fake, "creds": creds, "notifier": notifier, "bot": bot, "runner": runner, "client": client}


def msg(text, chat=CHAT, user=None, reply_to=None, update_id=1):
    m = {"message_id": 9000 + update_id, "chat": {"id": chat}, "from": {"id": user if user is not None else chat}, "text": text}
    if reply_to:
        m["reply_to_message"] = {"message_id": reply_to}
    return {"update_id": update_id, "message": m}


def cb(data, user=CHAT, chat=CHAT, update_id=1, message_id=501):
    return {"update_id": update_id, "callback_query": {"id": "cq1", "from": {"id": user}, "data": data,
                                                       "message": {"message_id": message_id, "chat": {"id": chat}}}}


def rating_of(store, bid):
    with session(store.current().sqlite_path) as conn:
        return dict(conn.execute("SELECT rating, rating_source FROM briefings WHERE id = ?", (bid,)).fetchone())


def order_status(store, pid):
    with session(store.current().sqlite_path) as conn:
        return conn.execute("SELECT status FROM pending_orders WHERE id = ?", (pid,)).fetchone()["status"]


# ---------- 凭证 ----------
def test_credentials_from_env(tmp_path):
    c = load_credentials(tmp_path / "none.json", env={"FENGGE_TG_TOKEN": "SECRET123", "FENGGE_TG_CHAT_ID": str(CHAT)})
    assert c.chat_id == CHAT and c.token == "SECRET123"
    assert "SECRET123" not in repr(c)


def test_credentials_file_must_be_600(tmp_path):
    f = tmp_path / "telegram.json"
    f.write_text(json.dumps({"token": "abc", "chat_id": CHAT}))
    os.chmod(f, 0o644)
    with pytest.raises(CredentialError):
        load_credentials(f, env={})
    os.chmod(f, 0o600)
    assert load_credentials(f, env={}).chat_id == CHAT


def test_credentials_missing_or_empty(tmp_path):
    assert load_credentials(tmp_path / "nope.json", env={}) is None
    f = tmp_path / "telegram.json"
    f.write_text(json.dumps({"token": "", "chat_id": ""}))
    os.chmod(f, 0o600)
    assert load_credentials(f, env={}) is None


def test_build_notifier_without_token_falls_back(store):
    n = build_notifier(store.current(), env={})
    assert isinstance(n, FallbackNotifier)
    n2 = build_notifier(store.current(), env={"FENGGE_TG_TOKEN": "x", "FENGGE_TG_CHAT_ID": "1"}, transport=FakeTelegram())
    assert isinstance(n2, TelegramNotifier)


def test_token_not_in_error_message():
    api = TelegramAPI("SECRET:TOKEN", transport=FakeTelegram(fail=True))
    with pytest.raises(Exception) as ei:
        api.send_message(1, "x")
    assert "SECRET" not in str(ei.value)


# ---------- 推送 ----------
def test_briefing_push_has_rating_buttons_and_is_recorded(store, tg):
    bid = save_briefing(store.current().sqlite_path, "premarket", "盘前主简报", "正文", "{}")
    tg["notifier"].send_briefing(bid, "盘前主简报", "正文 " * 2000)  # 长文会被切段
    sent = tg["fake"].sent()
    assert len(sent) >= 2
    assert all(p["chat_id"] == CHAT for p in sent)
    assert sent[-1]["reply_markup"]["inline_keyboard"][0][4]["callback_data"] == f"rate:{bid}:5"
    assert "reply_markup" not in sent[0]
    with session(store.current().sqlite_path) as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM tg_messages WHERE kind='briefing' AND ref_id=?", (bid,)).fetchone()["n"]
    assert n == len(sent)


def test_chunk_text_limits():
    parts = chunk_text("行\n" * 5000)
    assert all(len(p) <= 3800 for p in parts) and "".join(parts).count("行") == 5000


def test_instant_alert(tg):
    tg["notifier"].send("即时提醒：TSLA 跌 5%", "测试", level="warn")
    assert tg["fake"].sent()[0]["text"].startswith("🟠 即时提醒")


def test_order_review_push_has_buttons(store, tg):
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "测试"), tg["notifier"])
    sent = tg["fake"].sent()[-1]
    buttons = sent["reply_markup"]["inline_keyboard"][0]
    assert buttons[0]["callback_data"] == f"ord:ok:{rec['id']}"
    assert buttons[1]["callback_data"] == f"ord:no:{rec['id']}"
    assert "香港时间" in sent["text"]


def test_telegram_failure_falls_back_to_web_and_macos(store):
    fake = FakeTelegram(fail=True)
    runner = FakeRunner()
    creds = TelegramCredentials("T", CHAT)
    n = TelegramNotifier(TelegramAPI("T", transport=fake), creds, WebNotifier(store.current().sqlite_path),
                         MacOSNotifier(runner=runner, force_available=True))
    n.send("⚠ 自检发现问题", "IB Gateway 连不上", level="error")
    assert runner.calls and runner.calls[0][0] == "/usr/bin/osascript"
    assert runner.calls[0][-2] == "⚠ 自检发现问题"  # 标题作为 argv 传入，不拼接进脚本
    with session(store.current().sqlite_path) as conn:
        titles = [r["title"] for r in conn.execute("SELECT title FROM alerts")]
    assert "⚠ 自检发现问题" in titles
    assert any("Telegram 推送失败" in t for t in titles)


def test_macos_args_safe_with_quotes():
    args = MacOSNotifier.build_args('标题 "带引号" & end tell', "正文'")
    assert args[-2] == '标题 "带引号" & end tell'
    assert all('"带引号"' not in a for a in args[:-2])


def test_macos_unavailable_on_linux_does_not_crash():
    n = MacOSNotifier()
    assert n.send("t", "b") in (True, False)


# ---------- 指令：身份 ----------
def test_stranger_is_ignored(store, tg):
    before = len(tg["fake"].sent())
    assert tg["bot"].handle_update(msg("/stop", chat=STRANGER)) is None
    assert tg["bot"].handle_update(msg("/stop", chat=CHAT, user=STRANGER)) is None  # 群里别人冒充
    assert tg["bot"].handle_update(cb("rate:1:5", user=STRANGER)) is None
    assert store.current().kill_switch is False
    assert len(tg["fake"].sent()) == before
    audit = store.current().append_log.read_text()
    assert "TELEGRAM rejected" in audit


# ---------- 打分 ----------
def test_rating_by_button(store, tg):
    bid = save_briefing(store.current().sqlite_path, "premarket", "盘前主简报", "x", "{}")
    reply = tg["bot"].handle_update(cb(f"rate:{bid}:4"))
    assert "4 分" in reply
    assert rating_of(store, bid) == {"rating": 4, "rating_source": "telegram"}


def test_rating_by_reply_to_briefing_message(store, tg):
    bid1 = save_briefing(store.current().sqlite_path, "overnight", "隔夜摘要", "x", "{}")
    tg["notifier"].send_briefing(bid1, "隔夜摘要", "x")
    first_msg_id = tg["fake"].sent() and tg["fake"].next_id
    bid2 = save_briefing(store.current().sqlite_path, "preopen", "盘前开场", "y", "{}")
    tg["notifier"].send_briefing(bid2, "盘前开场", "y")
    tg["bot"].handle_update(msg("3", reply_to=first_msg_id))
    assert rating_of(store, bid1)["rating"] == 3
    assert rating_of(store, bid2)["rating"] is None
    tg["bot"].handle_update(msg("5", update_id=2))  # 不回复具体消息 → 最近一份未打分
    assert rating_of(store, bid2)["rating"] == 5


def test_rating_out_of_range(store, tg):
    save_briefing(store.current().sqlite_path, "premarket", "t", "x", "{}")
    assert "1–5" in tg["bot"].handle_text("7")
    assert "1–5" in tg["bot"].handle_callback_data("rate:1:9") or "看不懂" in tg["bot"].handle_callback_data("rate:1:9")


# ---------- 复核 ----------
def test_confirm_button_executes_now(store, tg):
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "测试"), tg["notifier"])
    tg["bot"].handle_update(cb(f"ord:ok:{rec['id']}"))
    assert execute_due(store, tg["client"], tg["notifier"]) == [rec["id"]]
    assert order_status(store, rec["id"]) == "filled"
    assert any(m == "editMessageReplyMarkup" for m, _ in tg["fake"].calls)


def test_reject_button_cancels(store, tg):
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "测试"), tg["notifier"])
    tg["bot"].handle_update(cb(f"ord:no:{rec['id']}"))
    assert order_status(store, rec["id"]) == "cancelled"
    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    assert execute_due(store, tg["client"], tg["notifier"], now=later) == []


def test_text_commands_ok_cancel(store, tg):
    a = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 1, 100.0, "a"), tg["notifier"])
    b = propose_and_guard(store, ProposedOrder("SPY", "BUY", 1, 100.0, "b"), tg["notifier"])
    assert "已确认" in tg["bot"].handle_text(f"/ok {a['id']}")
    assert "已取消" in tg["bot"].handle_text(f"/cancel #{b['id']}")
    assert order_status(store, b["id"]) == "cancelled"


def test_no_response_auto_executes_after_timeout(store, tg):
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "测试"), tg["notifier"])
    deadline = datetime.fromisoformat(rec["review_until"])
    assert execute_due(store, tg["client"], tg["notifier"], now=deadline - timedelta(seconds=1)) == []
    assert execute_due(store, tg["client"], tg["notifier"], now=deadline + timedelta(seconds=1)) == [rec["id"]]


# ---------- 一键停止 ----------
def test_stop_and_resume(store, tg):
    rec = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 10, 100.0, "测试"), tg["notifier"])
    reply = tg["bot"].handle_update(msg("一键停止"))
    assert "已一键停止" in reply
    assert store.current().kill_switch is True
    assert order_status(store, rec["id"]) == "cancelled"
    assert tg["client"].cancelled >= 0
    # 停止期间新订单被拦
    rec2 = propose_and_guard(store, ProposedOrder("AAPL", "BUY", 1, 100.0, "t"), tg["notifier"])
    assert rec2["status"] == "blocked"
    assert "确认" in tg["bot"].handle_text("/resume")
    assert store.current().kill_switch is True
    tg["bot"].handle_text("/resume 确认")
    assert store.current().kill_switch is False


def test_status_and_help(tg):
    assert "只连模拟账户" in tg["bot"].handle_text("/status")
    assert "/stop" in tg["bot"].handle_text("/help")


def test_poll_once_stores_offset(store, tg):
    tg["fake"].updates = [msg("/status", update_id=41), msg("/stop", chat=STRANGER, update_id=42)]
    assert tg["bot"].poll_once(timeout=0) == 2
    from fengge.db import kv_get

    assert kv_get(store.current().sqlite_path, "telegram_update_offset") == "43"
    assert store.current().kill_switch is False
    get_calls = [p for m, p in tg["fake"].calls if m == "getUpdates"]
    assert get_calls[0]["allowed_updates"] == ["message", "callback_query"]


# ---------- 一次性配置脚本 ----------
def test_telegram_setup_script(tmp_path):
    import sys as _sys
    from pathlib import Path as _P

    _sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "scripts"))
    import telegram_setup

    class SetupFake(FakeTelegram):
        def __call__(self, url, payload, timeout):
            method = url.rsplit("/", 1)[-1]
            if method == "getMe":
                self.calls.append((method, payload))
                return {"ok": True, "result": {"username": "fengge_bot", "first_name": "美股监控"}}
            return super().__call__(url, payload, timeout)

    fake = SetupFake(updates=[
        {"update_id": 1, "message": {"message_id": 1, "chat": {"id": CHAT, "type": "private", "first_name": "峰哥"}, "text": "/start"}},
        {"update_id": 2, "message": {"message_id": 2, "chat": {"id": -100, "type": "group"}, "text": "hi"}},
    ])
    out = tmp_path / "secrets" / "telegram.json"
    rc = telegram_setup.main(["--out", str(out)], transport=fake, token="T:SECRET", answer=lambda _: "1")
    assert rc == 0
    assert oct(os.stat(out).st_mode & 0o777) == "0o600"
    assert json.loads(out.read_text()) == {"token": "T:SECRET", "chat_id": CHAT}
    assert load_credentials(out, env={}).chat_id == CHAT
    assert fake.sent()[-1]["chat_id"] == CHAT
