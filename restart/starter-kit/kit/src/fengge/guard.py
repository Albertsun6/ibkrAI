"""Order safety guard. Re-reads settings on every check."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fengge.config import AppConfig, ConfigStore
from fengge.db import session
from fengge.models import GuardDecision, ProposedOrder


def _today_et_prefix(now: datetime | None = None) -> str:
    from fengge.timeutil import to_et

    return to_et(now).date().isoformat()


def daily_notional(sqlite_path, now: datetime | None = None) -> float:
    """Sum of buy and sell notionals already accepted today (ET date).

    Options count by premium. Includes submitted/filled and still-pending reviews.
    Blocked/cancelled attempts do not count.
    """
    day = _today_et_prefix(now)
    sql = """
        SELECT COALESCE(SUM(notional_usd), 0) AS total
        FROM pending_orders
        WHERE day_et = ?
          AND status IN ('pending_review', 'modified', 'submitted', 'filled')
    """
    with session(sqlite_path) as conn:
        row = conn.execute(sql, (day,)).fetchone()
        return float(row["total"] if row else 0)


def check_order(
    order: ProposedOrder,
    cfg: AppConfig,
    *,
    daily_so_far: float | None = None,
    now: datetime | None = None,
) -> GuardDecision:
    notional = order.notional_usd()
    if cfg.kill_switch:
        return GuardDecision(False, "一键停止已打开，已拦截新订单", notional)

    if cfg.trading_mode == "live" and not cfg.live_confirmed:
        return GuardDecision(False, "实盘未在网页确认，仍拦截。请保持模拟，或在设置页确认切换实盘。", notional)

    if cfg.trading_mode not in {"paper", "live"}:
        return GuardDecision(False, f"未知交易模式 {cfg.trading_mode}", notional)

    symbol = order.underlying()
    allowed = {s.upper() for s in cfg.whitelist}
    if symbol not in allowed:
        return GuardDecision(False, f"{symbol} 不在白名单，已拦截", notional)

    if order.is_option() and order.order_type != "LMT":
        return GuardDecision(False, "期权只能用限价单", notional)

    if order.qty <= 0 or order.limit_price <= 0:
        return GuardDecision(False, "数量或限价无效", notional)

    if notional > float(cfg.single_order_cap_usd):
        return GuardDecision(
            False,
            f"单笔金额 {notional:,.2f} 超过上限 {cfg.single_order_cap_usd:,.0f}",
            notional,
        )

    spent = daily_so_far if daily_so_far is not None else daily_notional(cfg.sqlite_path, now)
    if spent + notional > float(cfg.daily_cap_usd):
        return GuardDecision(
            False,
            f"今日累计 {spent:,.2f} + 本笔 {notional:,.2f} 超过每日上限 {cfg.daily_cap_usd:,.0f}",
            notional,
        )
    return GuardDecision(True, "通过", notional)


def check_fresh(store: ConfigStore, order: ProposedOrder, now: datetime | None = None) -> tuple[AppConfig, GuardDecision]:
    cfg = store.current()
    return cfg, check_order(order, cfg, now=now)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def review_deadline(order: ProposedOrder, cfg: AppConfig, now: datetime | None = None) -> datetime:
    now = now or utc_now()
    from fengge.timeutil import to_et

    seconds = cfg.review_seconds_stock
    if order.is_same_day_option(to_et(now).date()):
        seconds = cfg.review_seconds_same_day_option
    from datetime import timedelta

    return now + timedelta(seconds=int(seconds))
