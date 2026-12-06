#!/usr/bin/env python3
"""端到端演练（box / Mac 都能跑，不连真 IB、不发真 Telegram、不调用真 Claude）。

流程：手动录入样例持仓 → 持仓只读进程写快照 → 抓免费 RSS（--offline 用内置样例新闻）
→ 假 IB（模拟账户 DU0000000）取行情 → 「模板桩」代替 Claude 写盘前主简报 + 持仓体检 + 期权提醒
→ 假 Telegram 推送（记录消息）→ 模拟峰哥点「确认」→ 假 IB 成交 → 峰哥回复 4 分。
产出 Markdown 样稿（默认 samples/sample-premarket-briefing.md）。

注意：简报正文是模板拼出来的，不是 Claude 写的；真实效果要在 Mac 上用 claude -p 验证。
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from fakes import FakeTelegram  # noqa: E402
from fengge.claude_runner import BriefingResult, estimate_tokens, parse_orders  # noqa: E402
from fengge.config import ConfigStore, load_base_config  # noqa: E402
from fengge.db import init_db, session  # noqa: E402
from fengge.ibkr_client import MockIBKRClient  # noqa: E402
from fengge.notify import MacOSNotifier, TelegramNotifier, WebNotifier  # noqa: E402
from fengge.orders import execute_due  # noqa: E402
from fengge.pipeline import run_pipeline  # noqa: E402
from fengge.telegram import TelegramAPI, TelegramCredentials  # noqa: E402
from fengge.telegram_bot import BotHandler  # noqa: E402
from fengge.timeutil import to_hkt  # noqa: E402
from fengge_holdings import cli as holdings_cli  # noqa: E402

SAMPLE_MANUAL = """symbol,asset_type,qty,expiry,strike,right,multiplier,avg_cost,note
TSLA,stock,100,,,,1,240,样例
TSLA,option,-2,2026-10-02,255,P,100,4.1,样例 卖出 put
AAPL,stock,50,,,,1,175,样例
QQQ,stock,30,,,,1,450,样例
"""

OFFLINE_NEWS = [
    ("样例新闻", "Apple supplier signals stronger iPhone demand ahead of holiday quarter", "https://example.com/aapl"),
    ("样例新闻", "Tesla deliveries preview: analysts trim Q3 estimates", "https://example.com/tsla"),
    ("样例新闻", "Treasury yields edge higher before jobs data", "https://example.com/macro"),
]

CHAT = 100000001  # 假的 chat_id


class TemplateRunner:
    """模板桩：从喂给 Claude 的资料里摘行拼成简报（不是 Claude）。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    @staticmethod
    def section(prompt: str, head: str, limit: int = 8) -> list[str]:
        m = re.search(rf"^## {re.escape(head)}.*?$(.*?)(?=^## |\Z)", prompt, re.S | re.M)
        if not m:
            return []
        return [ln for ln in m.group(1).strip().splitlines() if ln.strip()][:limit]

    def run(self, command: str, prompt: str, *, model: str = "opus") -> BriefingResult:
        self.calls.append((command, prompt))
        kind = command.lstrip("/")
        stamp = "> ⚠ 样稿：本段由模板桩按喂资料拼成，**不是 Claude 生成**，只用来演示格式和流程。\n"
        src = re.search(r"来源：(.*?)）", prompt)
        src_txt = src.group(1) if src else "未知"
        if kind == "premarket":
            news = self.section(prompt, "新闻", 6)
            quotes = self.section(prompt, "行情", 6)
            body = (
                f"# 盘前主简报（样稿）\n\n{stamp}\n"
                f"**真实持仓来源**：{src_txt}\n\n"
                "## 一、今晚要点\n" + "\n".join(news or ["（本轮没有新新闻）"]) + "\n\n"
                "## 二、持仓相关行情（模拟账户行情源）\n" + "\n".join(quotes) + "\n\n"
                "## 三、操作建议（只在模拟账户、白名单内，先推复核）\n"
                "- AAPL：样例建议，限价 188 买 10 股（金额约 US$1,880，远低于单笔 3 万上限）。\n\n"
                "请给这份简报打 1–5 分。\n\n"
                "```json\n"
                '{"orders":[{"symbol":"AAPL","side":"BUY","qty":10,"limit_price":188.0,'
                '"reason":"样例：盘前演练用订单","asset_type":"stock"}]}\n'
                "```\n"
            )
        elif kind == "health":
            real = self.section(prompt, "真实持仓", 10)
            body = f"# 持仓体检（样稿）\n\n{stamp}\n**来源**：{src_txt}\n\n" + "\n".join(real) + "\n\n请打 1–5 分。\n"
        else:
            opt = self.section(prompt, "期权到期提醒", 10)
            body = (
                f"# 期权到期提醒（样稿）\n\n{stamp}\n**来源**：{src_txt}\n\n" + "\n".join(opt or ["（无）"]) + "\n\n"
                "（下面这条订单建议用来验证：持仓体检 / 期权提醒里的订单会被系统忽略）\n"
                "```json\n"
                '{"orders":[{"symbol":"TSLA","side":"BUY","qty":1,"limit_price":250.0,"reason":"应被忽略","asset_type":"stock"}]}\n'
                "```\n请打 1–5 分。\n"
            )
        return BriefingResult(kind=kind, title=kind, body=body, orders=parse_orders(body), raw=body,
                              estimated_tokens=estimate_tokens(prompt + body))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="不联网，用内置样例新闻")
    ap.add_argument("--out", default=str(ROOT / "samples" / "sample-premarket-briefing.md"))
    ap.add_argument("--workdir", default="")
    a = ap.parse_args(argv)

    work = Path(a.workdir) if a.workdir else Path(tempfile.mkdtemp(prefix="fengge-rehearsal-"))
    if work.exists():
        shutil.rmtree(work)
    (work / "data" / "holdings").mkdir(parents=True)
    (work / "data" / "holdings" / "manual_holdings.csv").write_text(SAMPLE_MANUAL, encoding="utf-8")
    snap = holdings_cli.run(root=work, env={})

    base = load_base_config()
    base.data_dir = work / "data"
    base.settings_file = work / "data" / "settings.json"
    base.sqlite_path = work / "data" / "fengge.db"
    base.append_log = work / "data" / "logs" / "audit.log"
    base.last_run_dir = work / "data" / "runtime"
    base.whitelist = ["AAPL", "TSLA", "SPY"]
    base.position_tags = {"AAPL": "长期", "TSLA": "波段"}
    base.mock_ibkr = True
    base.mock_claude = True
    if a.offline:
        base.rss_feeds = []
    store = ConfigStore(base)
    cfg = store.current()
    init_db(cfg.sqlite_path)

    client = MockIBKRClient()
    if a.offline:
        from fengge.models import NewsItem

        now = datetime.now(timezone.utc).isoformat()
        client.news_items = [NewsItem(s, t, u, now, "", []) for s, t, u in OFFLINE_NEWS]

    fake_tg = FakeTelegram()
    creds = TelegramCredentials("FAKE:TOKEN", CHAT)
    notifier = TelegramNotifier(TelegramAPI(creds.token, transport=fake_tg), creds, WebNotifier(cfg.sqlite_path),
                                MacOSNotifier(force_available=False))
    runner = TemplateRunner()
    started = datetime.now(timezone.utc)
    result = run_pipeline(store, "premarket", client=client, runner=runner, notifier=notifier, automated=False, force=True)

    # 峰哥点「确认」→ 执行 → 回复 4 分
    bot = BotHandler(store, TelegramAPI(creds.token, transport=fake_tg), creds, client_factory=lambda c: client, notifier=notifier)
    order_ids = [o["id"] for r in result["results"] for o in r["orders"] if o.get("id")]
    for oid in order_ids:
        bot.handle_update({"update_id": 1, "callback_query": {"id": "x", "from": {"id": CHAT}, "data": f"ord:ok:{oid}",
                                                              "message": {"message_id": 1, "chat": {"id": CHAT}}}})
    filled = execute_due(store, client, notifier)
    premarket_id = result["results"][0]["briefing_id"]
    with session(cfg.sqlite_path) as conn:
        tg_msg = conn.execute("SELECT message_id FROM tg_messages WHERE kind='briefing' AND ref_id=? ORDER BY id DESC LIMIT 1",
                              (premarket_id,)).fetchone()["message_id"]
    # 峰哥「回复」盘前主简报那条消息，发一个 4
    bot.handle_update({"update_id": 2, "message": {"message_id": 2, "chat": {"id": CHAT}, "from": {"id": CHAT}, "text": "4",
                                                   "reply_to_message": {"message_id": tg_msg}}})
    bot.handle_update({"update_id": 3, "message": {"message_id": 3, "chat": {"id": 999}, "from": {"id": 999}, "text": "/stop"}})

    with session(cfg.sqlite_path) as conn:
        briefings = [dict(r) for r in conn.execute("SELECT id, kind, title, body, rating, rating_source FROM briefings ORDER BY id")]
        orders = [dict(r) for r in conn.execute("SELECT id, symbol, side, qty, limit_price, status, fill_price FROM pending_orders")]
    rss_count = result.get("news")
    lines = [
        "# 样稿：盘前主简报端到端演练",
        "",
        f"- 生成时间：{to_hkt(started).strftime('%Y-%m-%d %H:%M')} 香港时间（在 box 上演练，不是峰哥 Mac）",
        "- **简报正文由模板桩生成，不是 Claude**（box 上没有 Claude Code；真实效果要在 Mac 上用 `claude -p` 验证）",
        "- IB：假的模拟账户连接（MockIBKRClient，账户 DU0000000；行情和「IBKR Briefing.com」那条新闻都是写死的样例）",
        "- Telegram：假的 transport，只记录会发出的消息，没有真的发送",
        f"- 新闻：{'内置样例新闻（--offline）' if a.offline else '实时抓取 CNBC 免费 RSS 3 个频道'}，去重后 {rss_count} 条",
        f"- 真实持仓：手动录入样例（不是峰哥真实持仓），快照来源 = {snap['source']}",
        f"- 结果：订单 {[(o['id'], o['symbol'], o['status']) for o in orders]}；执行成交 {filled}；"
        f"简报 #{premarket_id} 打分 = {next(b['rating'] for b in briefings if b['id'] == premarket_id)}",
        "- 陌生 chat 发 /stop：被忽略（一键停止仍为 "
        + ("打开" if store.current().kill_switch else "关闭") + "）",
        "",
    ]
    for b in briefings:
        lines += [f"---\n\n## 简报 #{b['id']}：{b['title']}（打分：{b['rating'] or '未打'}）", "", b["body"], ""]
    lines += ["---", "", "## 附：会推送到 Telegram 的消息（假 transport 记录）", ""]
    for i, p in enumerate(fake_tg.sent(), 1):
        buttons = ""
        if p.get("reply_markup"):
            buttons = " ｜按钮：" + " / ".join(b["text"] for row in p["reply_markup"]["inline_keyboard"] for b in row)
        text = p["text"] if len(p["text"]) < 600 else p["text"][:600] + " …（截断）"
        lines += [f"### 消息 {i}{buttons}", "", "```text", text, "```", ""]
    lines += ["## 附：喂给 Claude 的资料（盘前主简报，前 60 行）", "", "```text",
              *runner.calls[0][1].splitlines()[:60], "```", ""]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)
    print({"orders": orders, "filled": filled, "messages": len(fake_tg.sent()), "news": rss_count})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
