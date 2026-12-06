from __future__ import annotations

from datetime import datetime, timezone

from fengge.db import session
from fengge.guard import check_fresh, check_order, daily_notional
from fengge.models import ProposedOrder
from fengge.notify import WebNotifier
from fengge.orders import engage_kill_switch, propose_and_guard
from fengge.ibkr_client import MockIBKRClient


def stock(symbol="AAPL", qty=100, px=200.0, reason="test") -> ProposedOrder:
    return ProposedOrder(symbol, "BUY", qty, px, reason)


def option(symbol="AAPL", qty=2, premium=3.5, expiry="2026-10-16") -> ProposedOrder:
    return ProposedOrder(
        symbol,
        "SELL",
        qty,
        premium,
        "test option",
        asset_type="option",
        expiry=expiry,
        strike=180,
        right="P",
        multiplier=100,
    )


def test_whitelist_blocks_unknown(store):
    cfg = store.current()
    d = check_order(stock("NVDA"), cfg)
    assert d.allowed is False
    assert "白名单" in d.reason


def test_whitelist_allows_listed(store):
    cfg = store.current()
    d = check_order(stock("AAPL", qty=10, px=100), cfg)
    assert d.allowed is True


def test_single_order_cap_stock(store):
    cfg = store.current()
    # 200 * 200 = 40000 > 30000
    d = check_order(stock(qty=200, px=200), cfg)
    assert d.allowed is False
    assert "单笔" in d.reason


def test_single_order_cap_option_uses_premium(store):
    cfg = store.current()
    # 2 * 3.5 * 100 = 700, under 30k
    assert check_order(option(), cfg).allowed is True
    # 10 * 40 * 100 = 40000
    fat = option(qty=10, premium=40)
    d = check_order(fat, cfg)
    assert d.allowed is False
    assert d.notional_usd == 40000


def test_daily_cap_counts_buys_and_sells(store):
    cfg = store.current()
    now = datetime(2026, 10, 6, 14, 0, tzinfo=timezone.utc)
    with session(cfg.sqlite_path) as conn:
        conn.execute(
            """
            INSERT INTO pending_orders (
                symbol, side, qty, limit_price, reason, asset_type, multiplier,
                status, review_until, created_at, updated_at, notional_usd, day_et
            ) VALUES
            ('AAPL','BUY',100,200,'b','stock',1,'filled','x','x','x',20000,'2026-10-06'),
            ('TSLA','SELL',50,400,'s','stock',1,'submitted','x','x','x',20000,'2026-10-06')
            """
        )
    spent = daily_notional(cfg.sqlite_path, now)
    assert spent == 40000
    # another 25000 would exceed 60000
    d = check_order(stock(qty=125, px=200), cfg, daily_so_far=spent, now=now)
    assert d.allowed is False
    assert "每日" in d.reason


def test_daily_cap_options_premium_not_notional_shares(store):
    cfg = store.current()
    now = datetime(2026, 10, 6, 14, 0, tzinfo=timezone.utc)
    # One short put: premium 2 * 4.0 * 100 = 800. Underlying notional would be 180*100*2=36000.
    with session(cfg.sqlite_path) as conn:
        conn.execute(
            """
            INSERT INTO pending_orders (
                symbol, side, qty, limit_price, reason, asset_type, multiplier,
                status, review_until, created_at, updated_at, notional_usd, day_et
            ) VALUES ('AAPL','SELL',2,4.0,'p','option',100,'filled','x','x','x',800,'2026-10-06')
            """
        )
    spent = daily_notional(cfg.sqlite_path, now)
    assert spent == 800
    d = check_order(option(qty=2, premium=4.0), cfg, daily_so_far=spent, now=now)
    assert d.allowed is True


def test_blocked_and_cancelled_do_not_count(store):
    cfg = store.current()
    now = datetime(2026, 10, 6, 14, 0, tzinfo=timezone.utc)
    with session(cfg.sqlite_path) as conn:
        conn.execute(
            """
            INSERT INTO pending_orders (
                symbol, side, qty, limit_price, reason, asset_type, multiplier,
                status, review_until, created_at, updated_at, notional_usd, day_et
            ) VALUES
            ('AAPL','BUY',100,300,'x','stock',1,'blocked','x','x','x',30000,'2026-10-06'),
            ('AAPL','BUY',100,300,'x','stock',1,'cancelled','x','x','x',30000,'2026-10-06')
            """
        )
    assert daily_notional(cfg.sqlite_path, now) == 0


def test_kill_switch_blocks_and_cancels_pending(store):
    notifier = WebNotifier(store.current().sqlite_path)
    rec = propose_and_guard(store, stock(qty=10, px=100), notifier)
    assert rec["allowed"] is True
    engage_kill_switch(store, MockIBKRClient(), notifier)
    cfg, decision = check_fresh(store, stock(qty=5, px=100))
    assert cfg.kill_switch is True
    assert decision.allowed is False
    assert "停止" in decision.reason
    with session(store.current().sqlite_path) as conn:
        row = conn.execute("SELECT status FROM pending_orders WHERE id = ?", (rec["id"],)).fetchone()
    assert row["status"] == "cancelled"


def test_paper_is_default(store):
    assert store.current().is_paper() is True
    assert check_order(stock(qty=1, px=100), store.current()).allowed is True


def test_live_settings_are_ignored_paper_only(store):
    """原「实盘需网页确认」用例改为：实盘相关设置写进去也被忽略，永远是模拟账户。"""
    cfg = store.update({"trading_mode": "live", "live_confirmed": True, "ibkr_port": 4001})
    assert cfg.is_paper() is True
    assert cfg.trading_mode == "paper"
    assert cfg.ibkr_port == 4002
    d = check_order(stock(qty=1, px=100), cfg)
    assert d.allowed is True


def test_review_windows_are_clamped(store):
    cfg = store.update({"review_seconds_stock": 5, "review_seconds_same_day_option": 900})
    assert cfg.review_seconds_for(False) == 120  # 股票最短 2 分钟
    assert cfg.review_seconds_for(True) == 119   # 当天到期期权必须比股票短
    cfg = store.update({"review_seconds_stock": 9999, "review_seconds_same_day_option": 1})
    assert cfg.review_seconds_for(False) == 300  # 股票最长 5 分钟
    assert cfg.review_seconds_for(True) == 15


def test_review_deadline_stock_vs_same_day_option(store):
    from datetime import timedelta

    from fengge.guard import review_deadline

    now = datetime(2026, 10, 16, 14, 0, tzinfo=timezone.utc)
    cfg = store.current()
    d_stock = review_deadline(stock(), cfg, now=now)
    d_opt = review_deadline(option(expiry="2026-10-16"), cfg, now=now)
    assert d_stock - now == timedelta(seconds=180)
    assert d_opt - now == timedelta(seconds=60)
    assert d_opt < d_stock


def test_options_must_be_limit(store):
    order = option()
    order.order_type = "MKT"
    d = check_order(order, store.current())
    assert d.allowed is False
    assert "限价" in d.reason


def test_settings_take_effect_immediately(store):
    store.update({"single_order_cap_usd": 1000})
    d = check_order(stock(qty=10, px=200), store.current())
    assert d.allowed is False
    store.update({"single_order_cap_usd": 30000})
    d = check_order(stock(qty=10, px=200), store.current())
    assert d.allowed is True
