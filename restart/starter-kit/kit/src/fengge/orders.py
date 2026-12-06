from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fengge.audit import append_audit
from fengge.config import ConfigStore
from fengge.db import session
from fengge.guard import check_fresh, daily_notional, review_deadline
from fengge.ibkr_client import IBKRClient
from fengge.models import ProposedOrder
from fengge.notify import Notifier
from fengge.timeutil import to_et


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _insert_log(conn, pending_id: int | None, action: str, order: ProposedOrder | None, status: str, detail: str, notional: float | None = None) -> None:
    conn.execute(
        """
        INSERT INTO trade_log (pending_id, action, symbol, side, qty, price, notional_usd, status, detail, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            pending_id,
            action,
            order.symbol if order else None,
            order.side if order else None,
            order.qty if order else None,
            order.limit_price if order else None,
            notional if notional is not None else (order.notional_usd() if order else None),
            status,
            detail,
            _now().isoformat(),
        ),
    )


def propose_and_guard(
    store: ConfigStore,
    order: ProposedOrder,
    notifier: Notifier,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or _now()
    cfg, decision = check_fresh(store, order, now=now)
    day_et = to_et(now).date().isoformat()
    status = "pending_review" if decision.allowed else "blocked"
    deadline = review_deadline(order, cfg, now)
    with session(cfg.sqlite_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO pending_orders (
                symbol, side, qty, limit_price, reason, asset_type, expiry, strike, right,
                multiplier, status, review_until, created_at, updated_at, notional_usd,
                block_reason, day_et
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order.symbol,
                order.side,
                order.qty,
                order.limit_price,
                order.reason,
                order.asset_type,
                order.expiry,
                order.strike,
                order.right,
                order.multiplier,
                status,
                deadline.isoformat(),
                now.isoformat(),
                now.isoformat(),
                decision.notional_usd,
                None if decision.allowed else decision.reason,
                day_et,
            ),
        )
        pending_id = int(cur.lastrowid)
        _insert_log(conn, pending_id, "propose", order, status, decision.reason, decision.notional_usd)
    append_audit(
        cfg.append_log,
        f"ORDER {status} id={pending_id} {order.side} {order.qty} {order.symbol} @ {order.limit_price} {decision.reason}",
    )
    if decision.allowed:
        notifier.send(
            f"待复核：{order.side} {order.qty} {order.symbol}",
            f"限价 {order.limit_price}，金额约 US${decision.notional_usd:,.2f}。复核截止 {deadline.astimezone().strftime('%H:%M:%S')}。理由：{order.reason}",
            level="warn",
        )
    else:
        notifier.send("订单被护栏拦截", decision.reason, level="error")
    return {
        "id": pending_id,
        "status": status,
        "reason": decision.reason,
        "notional_usd": decision.notional_usd,
        "review_until": deadline.isoformat(),
        "allowed": decision.allowed,
    }


def cancel_pending(store: ConfigStore, pending_id: int, notifier: Notifier, *, reason: str = "用户取消") -> dict[str, Any]:
    cfg = store.current()
    with session(cfg.sqlite_path) as conn:
        row = conn.execute("SELECT * FROM pending_orders WHERE id = ?", (pending_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": "找不到订单"}
        if row["status"] not in {"pending_review", "modified"}:
            return {"ok": False, "error": f"当前状态 {row['status']} 不能取消"}
        conn.execute(
            "UPDATE pending_orders SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (_now().isoformat(), pending_id),
        )
        order = _row_order(row)
        _insert_log(conn, pending_id, "cancel", order, "cancelled", reason)
    append_audit(cfg.append_log, f"ORDER cancelled id={pending_id} {reason}")
    notifier.send("已取消待执行订单", f"#{pending_id} {reason}", level="info")
    return {"ok": True}


def modify_pending(
    store: ConfigStore,
    pending_id: int,
    *,
    qty: float | None,
    limit_price: float | None,
    notifier: Notifier,
) -> dict[str, Any]:
    cfg = store.current()
    with session(cfg.sqlite_path) as conn:
        row = conn.execute("SELECT * FROM pending_orders WHERE id = ?", (pending_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": "找不到订单"}
        if row["status"] not in {"pending_review", "modified"}:
            return {"ok": False, "error": f"当前状态 {row['status']} 不能修改"}
        order = _row_order(row)
        if qty is not None:
            order.qty = float(qty)
        if limit_price is not None:
            order.limit_price = float(limit_price)
    cfg, decision = check_fresh(store, order)
    now = _now()
    if not decision.allowed:
        with session(cfg.sqlite_path) as conn:
            conn.execute(
                "UPDATE pending_orders SET status = 'blocked', block_reason = ?, updated_at = ? WHERE id = ?",
                (decision.reason, now.isoformat(), pending_id),
            )
            _insert_log(conn, pending_id, "modify_blocked", order, "blocked", decision.reason, decision.notional_usd)
        notifier.send("改单被护栏拦截", decision.reason, level="error")
        return {"ok": False, "error": decision.reason}
    deadline = review_deadline(order, cfg, now)
    with session(cfg.sqlite_path) as conn:
        conn.execute(
            """
            UPDATE pending_orders
            SET qty = ?, limit_price = ?, notional_usd = ?, status = 'modified',
                review_until = ?, updated_at = ?, block_reason = NULL
            WHERE id = ?
            """,
            (order.qty, order.limit_price, decision.notional_usd, deadline.isoformat(), now.isoformat(), pending_id),
        )
        _insert_log(conn, pending_id, "modify", order, "modified", "用户改单后再次通过护栏", decision.notional_usd)
    append_audit(cfg.append_log, f"ORDER modified id={pending_id} qty={order.qty} px={order.limit_price}")
    notifier.send("已修改待执行订单", f"#{pending_id} {order.side} {order.qty} {order.symbol} @ {order.limit_price}", level="warn")
    return {"ok": True, "review_until": deadline.isoformat()}


def execute_due(store: ConfigStore, client: IBKRClient, notifier: Notifier, *, now: datetime | None = None) -> list[int]:
    now = now or _now()
    cfg = store.current()
    executed: list[int] = []
    with session(cfg.sqlite_path) as conn:
        rows = conn.execute(
            "SELECT * FROM pending_orders WHERE status IN ('pending_review', 'modified') AND review_until <= ?",
            (now.isoformat(),),
        ).fetchall()
    for row in rows:
        order = _row_order(row)
        cfg, decision = check_fresh(store, order, now=now)
        if not decision.allowed:
            with session(cfg.sqlite_path) as conn:
                conn.execute(
                    "UPDATE pending_orders SET status = 'blocked', block_reason = ?, updated_at = ? WHERE id = ?",
                    (decision.reason, now.isoformat(), row["id"]),
                )
                _insert_log(conn, row["id"], "execute_blocked", order, "blocked", decision.reason, decision.notional_usd)
            notifier.send("到期执行被护栏拦截", decision.reason, level="error")
            continue
        try:
            oid, fill = client.place_limit(order)
        except Exception as exc:  # pragma: no cover - live path
            with session(cfg.sqlite_path) as conn:
                conn.execute(
                    "UPDATE pending_orders SET status = 'rejected', block_reason = ?, updated_at = ? WHERE id = ?",
                    (str(exc), now.isoformat(), row["id"]),
                )
                _insert_log(conn, row["id"], "submit_error", order, "rejected", str(exc), decision.notional_usd)
            notifier.send("下单失败", str(exc), level="error")
            continue
        fill_price = fill if fill is not None else order.limit_price
        with session(cfg.sqlite_path) as conn:
            conn.execute(
                """
                UPDATE pending_orders
                SET status = 'filled', ibkr_order_id = ?, fill_price = ?, updated_at = ?
                WHERE id = ?
                """,
                (oid, fill_price, now.isoformat(), row["id"]),
            )
            _insert_log(conn, row["id"], "fill", order, "filled", f"ibkr={oid}", decision.notional_usd)
        append_audit(cfg.append_log, f"ORDER filled id={row['id']} ibkr={oid} px={fill_price}")
        notifier.send(
            f"已成交：{order.side} {order.qty} {order.symbol}",
            f"成交价 {fill_price}，金额约 US${decision.notional_usd:,.2f}。理由：{order.reason}",
            level="info",
        )
        executed.append(int(row["id"]))
    return executed


def engage_kill_switch(store: ConfigStore, client: IBKRClient, notifier: Notifier) -> dict[str, Any]:
    cfg = store.update({"kill_switch": True})
    cancelled_ids: list[int] = []
    now = _now().isoformat()
    with session(cfg.sqlite_path) as conn:
        rows = conn.execute(
            "SELECT * FROM pending_orders WHERE status IN ('pending_review', 'modified')"
        ).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE pending_orders SET status = 'cancelled', updated_at = ?, block_reason = ? WHERE id = ?",
                (now, "kill_switch", row["id"]),
            )
            _insert_log(conn, row["id"], "kill", _row_order(row), "cancelled", "一键停止")
            cancelled_ids.append(int(row["id"]))
    broker_n = 0
    try:
        broker_n = client.cancel_all()
    except Exception:
        broker_n = 0
    append_audit(cfg.append_log, f"KILL SWITCH cancelled pending={cancelled_ids} broker={broker_n}")
    notifier.send("一键停止已打开", f"已取消 {len(cancelled_ids)} 张待复核订单，并拦截新订单。", level="error")
    return {"ok": True, "cancelled": cancelled_ids, "broker_cancelled": broker_n}


def release_kill_switch(store: ConfigStore, notifier: Notifier) -> dict[str, Any]:
    store.update({"kill_switch": False})
    notifier.send("一键停止已关闭", "自动下单已恢复，仍受白名单和金额上限约束。", level="info")
    return {"ok": True}


def _row_order(row) -> ProposedOrder:
    return ProposedOrder(
        symbol=row["symbol"],
        side=row["side"],
        qty=float(row["qty"]),
        limit_price=float(row["limit_price"]),
        reason=row["reason"] or "",
        asset_type=row["asset_type"],
        expiry=row["expiry"],
        strike=row["strike"],
        right=row["right"],
        multiplier=float(row["multiplier"] or 1),
    )


def list_pending(sqlite_path) -> list[dict[str, Any]]:
    with session(sqlite_path) as conn:
        rows = conn.execute(
            "SELECT * FROM pending_orders ORDER BY id DESC LIMIT 100"
        ).fetchall()
    return [dict(r) for r in rows]


def list_trades(sqlite_path) -> list[dict[str, Any]]:
    with session(sqlite_path) as conn:
        rows = conn.execute("SELECT * FROM trade_log ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def today_spent(store: ConfigStore) -> float:
    return daily_notional(store.current().sqlite_path)
