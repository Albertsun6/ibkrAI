"""End-to-end mock demo: feed → briefing → proposed order → guard → countdown → paper fill → log."""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fengge.claude_runner import MockClaudeRunner
from fengge.config import AppConfig, ConfigStore
from fengge.db import init_db, session
from fengge.ibkr_client import MockIBKRClient
from fengge.models import BriefingResult, ProposedOrder
from fengge.notify import WebNotifier
from fengge.orders import execute_due
from fengge.pipeline import run_pipeline
from fengge.usage import estimate_tokens


def build_demo_store(root: Path) -> ConfigStore:
    root.mkdir(parents=True, exist_ok=True)
    cfg = AppConfig(
        data_dir=root,
        settings_file=root / "settings.json",
        sqlite_path=root / "demo.db",
        append_log=root / "audit.log",
        last_run_dir=root / "runtime",
        whitelist=["AAPL", "TSLA"],
        watchlist=["AAPL", "TSLA", "SPY"],
        position_tags={"AAPL": "长期", "TSLA": "波段"},
        review_seconds_stock=1,
        review_seconds_same_day_option=1,
        mock_ibkr=True,
        mock_claude=True,
        rss_feeds=[],
    )
    cfg.resolve()
    if cfg.sqlite_path.exists():
        cfg.sqlite_path.unlink()
    init_db(cfg.sqlite_path)
    return ConfigStore(cfg)


def scripted_briefing(kind: str, with_order: bool) -> BriefingResult:
    orders_json = (
        '{"orders":[{"symbol":"AAPL","side":"BUY","qty":20,"limit_price":190.0,'
        '"reason":"演示：白名单内分批买入","asset_type":"stock"}]}'
        if with_order
        else '{"orders":[]}'
    )
    body = (
        f"# {kind}（演示）\n\n"
        "- AAPL：评级上调，长期逻辑未改。来源：https://www.cnbc.com/\n"
        "- 请打 1–5 分。\n\n"
        f"```json\n{orders_json}\n```\n"
    )
    orders = [ProposedOrder("AAPL", "BUY", 20, 190.0, "演示：白名单内分批买入")] if with_order else []
    return BriefingResult(
        kind=kind,
        title=f"{kind}（演示）",
        body=body,
        orders=orders,
        raw=body,
        estimated_tokens=estimate_tokens(body),
    )


def run_demo(root: Path | None = None, wait: bool = True) -> dict:
    root = root or Path("data/demo")
    store = build_demo_store(root)
    cfg = store.current()
    client = MockIBKRClient()
    runner = MockClaudeRunner(
        [
            scripted_briefing("premarket", True),
            scripted_briefing("health", False),
            scripted_briefing("options", False),
        ]
    )
    notifier = WebNotifier(cfg.sqlite_path)
    print("1. 收集资讯并调用模拟 Claude …")
    result = run_pipeline(
        store,
        "premarket",
        client=client,
        runner=runner,
        notifier=notifier,
        automated=True,
        force=True,
    )
    print("   简报结果:", result)
    print("2. 护栏已检查待执行订单，进入复核倒计时（演示为 1 秒）…")
    if wait:
        time.sleep(1.2)
    else:
        # Force deadline into the past for tests.
        now = datetime.now(timezone.utc)
        with session(cfg.sqlite_path) as conn:
            conn.execute(
                "UPDATE pending_orders SET review_until = ? WHERE status IN ('pending_review','modified')",
                ((now - timedelta(seconds=1)).isoformat(),),
            )
    print("3. 倒计时结束，模拟盘限价成交 …")
    filled = execute_due(store, client, notifier)
    print("   成交订单 id:", filled)
    with session(cfg.sqlite_path) as conn:
        briefings = conn.execute("SELECT id, title FROM briefings").fetchall()
        logs = conn.execute("SELECT action, status, detail FROM trade_log ORDER BY id").fetchall()
        pending = conn.execute("SELECT id, status, symbol, qty FROM pending_orders").fetchall()
    print("4. 简报:", [dict(r) for r in briefings])
    print("5. 订单:", [dict(r) for r in pending])
    print("6. 日志:", [dict(r) for r in logs])
    print("演示完成。打开网页可看简报、倒计时记录和成交日志。")
    return {"result": result, "filled": filled, "logs": [dict(r) for r in logs]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the mock end-to-end demo")
    parser.add_argument("--dir", default="data/demo")
    parser.add_argument("--no-wait", action="store_true")
    args = parser.parse_args(argv)
    run_demo(Path(args.dir), wait=not args.no_wait)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
