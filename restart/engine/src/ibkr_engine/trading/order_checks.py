"""共享的委托归属证明、挂单快照 fail-closed 读取、并发锁、统一取整与出站核对（严禁包含报单/撤单调用）。"""

from __future__ import annotations

import copy
import logging
import math
import sqlite3
import threading

log = logging.getLogger("ibkr_engine")
from datetime import datetime
from typing import Any

from ibkr_engine.constants import DraftState
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.order_policy import round_option_limit, round_stock_limit, round_to_tick
from ibkr_engine.order_ticket import tick_from_increments
from ibkr_engine.signal.order_rules import quote_is_fresh
from ibkr_engine.trading.bracket import (
    child_order_ids,
    classify,
    extra_leg,
    is_bracket_draft,
    read_record,
    record_from_draft,
    role_of_order_id,
)

DONE_ORDER_STATUS = frozenset({"filled", "cancelled", "canceled", "apicancelled", "inactive"})
TRANSITIONAL_ORDER_STATUS = frozenset({"pendingcancel", "pendingsubmit", "apipending"})
AI_AMENDABLE_TYPES = frozenset({"LMT", "STP LMT"})
NON_AMENDABLE_TYPES = frozenset({"MKT", "MOC", "MIT", "STP", "TRAIL", "TRAIL LIMIT"})

_DRAFT_ACTION_LOCK = threading.Lock()
_DRAFT_ACTION_INFLIGHT: set[str] = set()


def try_acquire_draft_action(draft_id: str) -> bool:
    """全入口共享的草稿级非阻塞执行互斥锁。"""
    key = str(draft_id or "").strip()
    if not key:
        return True
    with _DRAFT_ACTION_LOCK:
        if key in _DRAFT_ACTION_INFLIGHT:
            return False
        _DRAFT_ACTION_INFLIGHT.add(key)
        return True


def release_draft_action(draft_id: str) -> None:
    key = str(draft_id or "").strip()
    if not key:
        return
    with _DRAFT_ACTION_LOCK:
        _DRAFT_ACTION_INFLIGHT.discard(key)


def has_inflight_draft_actions() -> bool:
    """只读探测当前是否存在执行中的报单/改撤草稿互斥锁。"""
    with _DRAFT_ACTION_LOCK:
        return bool(_DRAFT_ACTION_INFLIGHT)


def order_identity_key(order: Any) -> str:
    """优先 permId，无 permId 时使用 (clientId, orderId) 复合键，防不同 client 撞号。"""
    pid = int(getattr(order, "perm_id", 0) or 0)
    if pid > 0:
        return f"perm:{pid}"
    cid = int(getattr(order, "client_id", 0) or 0)
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    return f"cid:{cid}:oid:{oid}"


def _unwrap_broker_inner(book: Any) -> Any:
    cur = book
    for _ in range(4):
        if cur is None:
            return None
        if cur.__class__.__name__ == "SafeBroker":
            cur = object.__getattribute__(cur, "_inner")
            continue
        break
    return cur


def book_orders_strict(book: Any) -> tuple[list | None, str]:
    """Fail-closed 读取活动挂单：未连接、快照同步中或异常一律拒绝。"""
    if book is None:
        return None, "缺少活动挂单数据源，拒绝操作"
    open_strict = getattr(book, "open_orders_strict", None)
    if callable(open_strict):
        try:
            return open_strict()
        except Exception:
            return None, "读取实时活动挂单失败，拒绝操作"
    is_conn = getattr(book, "is_connected", None)
    if callable(is_conn):
        try:
            if not is_conn():
                return None, "未连接 IB Gateway，拒绝操作（如遇紧急风险请使用面板一键全撤 reqGlobalCancel）"
        except Exception:
            return None, "无法确认 IB Gateway 连接状态，拒绝操作"
    inner = _unwrap_broker_inner(book)
    if inner is not None and getattr(inner, "_orders_snapshot", None) is not None:
        return None, "活动挂单快照正在同步中，请稍后再试（如遇紧急风险请使用面板一键全撤 reqGlobalCancel）"
    try:
        return list(book.open_orders()), ""
    except Exception:
        return None, "读取实时活动挂单失败，拒绝操作"


def _own_row(orders: list, order_id: int, engine_cid: int) -> Any:
    """自己那张单。别的程序会用同一个单号，编号要对上；自己的编号还没到（0）时才认 0 的。"""
    rows = [o for o in orders if int(getattr(o, "ib_order_id", 0) or 0) == int(order_id)]
    for cid in (int(engine_cid), 0):
        for o in rows:
            if int(getattr(o, "client_id", 0) or 0) == cid:
                return o
    return None


def still_working(
    book: Any,
    order_id: int,
    *,
    engine_cid: int,
    orders: list | None = None,
    fail_closed: bool = False,
) -> bool | None:
    """True 还在挂，False 已不在或已结束，None 表示挂单列表不可信。"""
    if orders is None:
        if fail_closed:
            rows, err = book_orders_strict(book)
            if rows is None or err:
                return None
            orders = rows
        else:
            if book is None:
                return None
            try:
                orders = list(book.open_orders())
            except Exception:
                return None
    order = _own_row(orders, order_id, engine_cid)
    if order is None or str(getattr(order, "status", "") or "").lower() in DONE_ORDER_STATUS:
        return False
    qty = float(getattr(order, "qty", 0) or 0)
    filled = float(getattr(order, "filled", 0) or 0)
    return not (qty > 0 and filled + 1e-9 >= qty)


def parent_already_filled(
    draft: Any,
    record: dict | None,
    book: Any,
    parent_id: int,
    *,
    engine_cid: int,
    orders: list | None = None,
    fail_closed: bool = False,
) -> bool:
    if draft.state == DraftState.FILLED:
        return True
    if float(draft.qty or 0) > 0 and float(draft.filled_qty or 0) + 1e-9 >= float(draft.qty):
        return True
    if record and str((record.get("parent") or {}).get("status") or "").lower() == "filled":
        return True
    if not parent_id:
        return False
    if orders is None and book is not None:
        if fail_closed:
            rows, err = book_orders_strict(book)
            if rows is None or err:
                raise RuntimeError(err or "读取实时活动挂单失败，无法确认主单成交状态")
            orders = rows
        else:
            try:
                orders = list(book.open_orders())
            except Exception:
                orders = []
    order = _own_row(orders or [], parent_id, engine_cid)
    if order is None:
        return False
    if str(getattr(order, "status", "") or "").lower() == "filled":
        return True
    qty = float(getattr(order, "qty", 0) or 0)
    filled = float(getattr(order, "filled", 0) or 0)
    return qty > 0 and filled + 1e-9 >= qty


def bracket_cancel_plan(
    draft: Any,
    record: dict | None,
    book: Any,
    *,
    engine_cid: int,
    orders: list | None = None,
    fail_closed: bool = False,
) -> tuple[list[int], bool, int, str]:
    """计算撤单目标订单集：(目标单号列表, 主单是否已成交, 主单号, 错误信息)。"""
    live_orders = orders
    if fail_closed and live_orders is None:
        live_orders, err = book_orders_strict(book)
        if live_orders is None:
            return [], False, 0, err

    parent_id = int((record.get("parent") or {}).get("order_id") or 0) if record else 0
    children = child_order_ids(record)
    if not parent_id and draft.ib_order_id and int(draft.ib_order_id) not in set(children):
        parent_id = int(draft.ib_order_id)
    if record is None:
        if draft.ib_order_id:
            return [int(draft.ib_order_id)], False, int(draft.ib_order_id), ""
        return [], False, 0, ""

    filled = parent_already_filled(draft, record, book, parent_id, engine_cid=engine_cid, orders=live_orders, fail_closed=fail_closed)
    targets: list[int] = []
    if not filled and parent_id:
        targets.append(parent_id)
    for child_id in children:
        working = still_working(book, child_id, engine_cid=engine_cid, orders=live_orders, fail_closed=fail_closed)
        if fail_closed and working is None:
            return [], filled, parent_id, "无法确认关联子腿实时状态，拒绝生成撤单计划"
        if working is not False:
            targets.append(child_id)

    unique: list[int] = []
    seen: set[int] = set()
    for item in targets:
        if item in seen:
            continue
        seen.add(item)
        unique.append(item)
    return unique, filled, parent_id, ""


def quantize_order_price(
    price: Any,
    *,
    sec_type: str = "STK",
    min_tick: float = 0.01,
    penny_pilot: bool | None = True,
    tick_increments: list[tuple[float, float]] | None = None,
) -> tuple[float | None, str]:
    """统一与 order_ticket 同源的价格校验与最小报价单位规整。"""
    if price is None or price == "" or isinstance(price, bool):
        return None, "价格不能为空"
    try:
        num = float(price)
    except (TypeError, ValueError):
        return None, "价格必须是数字"
    if not math.isfinite(num) or num <= 0:
        return None, "价格必须为大于 0 的有限数字"
    sec = str(sec_type or "STK").strip().upper()
    if sec == "OPT":
        if tick_increments:
            tick = tick_from_increments(num, tick_increments, penny_pilot=bool(penny_pilot is True))
            return round_to_tick(num, tick), ""
        if penny_pilot is None:
            tick = max(float(min_tick or 0.0), 0.05)
            return round_to_tick(num, tick), ""
        if float(min_tick or 0.0) > 0.05:
            return round_to_tick(num, float(min_tick)), ""
        return round_option_limit(num, penny_pilot=bool(penny_pilot)), ""
    return round_stock_limit(num), ""


def gap_lost(limit: Any, stop: Any, q_limit: float | None, q_stop: float | None) -> str:
    """填的限价和触发价有差距，取整后却一样了（期权换档时会这样）：不悄悄发出去。"""
    if q_limit is None or q_stop is None or abs(q_limit - q_stop) > 1e-9 or abs(float(limit) - float(stop)) < 1e-9:
        return ""
    return f"按最小报价单位取整后，限价和触发价都是 {q_stop:g}，没有缓冲了。请把限价再放远一点"


def quantize_live_price(
    val: Any,
    *,
    sec_type: str = "STK",
    min_tick: float = 0.01,
    penny_pilot: bool | None = True,
    tick_increments: list[tuple[float, float]] | None = None,
) -> float | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num <= 0:
        return None
    qpx, err = quantize_order_price(
        num,
        sec_type=sec_type,
        min_tick=min_tick,
        penny_pilot=penny_pilot,
        tick_increments=tick_increments,
    )
    return qpx if not err else round(num, 6)


def deviation_reason(draft: Any, quote: Any, cfg: Any, now: Any) -> str:
    """有新鲜行情时，现价相对草稿快照偏离过大就拒绝。没有新鲜行情时不拒绝。"""
    if quote is None or not quote_is_fresh(quote, now, float(cfg.quote_max_age_sec)):
        return ""
    snap = (draft.extra or {}).get("quote") or {}
    base = float(snap.get("last") or 0)
    current = float(getattr(quote, "last", 0) or 0)
    if base <= 0 or current <= 0:
        return _pmsg("guard.missing_ref_price")
    pct = abs(current - base) / base * 100.0
    limit = float(cfg.price_deviation_pct)
    if pct - 1e-9 > limit:
        return _pmsg("guard.price_deviation", pct=f"{pct:.2f}", limit=f"{limit:g}")
    return ""


def preview_price_deviation_reason(preview_last: float, quote: Any, cfg: Any, now: Any) -> str:
    """有新鲜行情且存在预览快照价时，现价相对预览时刻偏离过大就拒绝。"""
    base = float(preview_last or 0)
    if base <= 0 or quote is None or not quote_is_fresh(quote, now, float(cfg.quote_max_age_sec)):
        return ""
    current = float(getattr(quote, "last", 0) or 0)
    if current <= 0:
        return ""
    pct = abs(current - base) / base * 100.0
    limit = float(cfg.price_deviation_pct)
    if pct - 1e-9 > limit:
        return _pmsg("guard.price_deviation", pct=f"{pct:.2f}", limit=f"{limit:g}")
    return ""


def _is_missing_schema_error(exc: sqlite3.OperationalError) -> bool:
    msg = str(exc or "").lower()
    return "no such column" in msg or "no such table" in msg


def max_used_order_id_in_range(
    conn: Any,
    *,
    start_id: int = 1,
    max_jump: int | None = None,
) -> int:
    """查询本地 drafts 与 submit_log 在 [start_id, start_id + max_jump] 内的最大已用订单号。

    仅对旧版 schema 缺列/缺表降级；锁超时等其他数据库错误必须显式抛出。
    """
    lo = max(1, int(start_id or 1))
    hi = lo + int(max_jump) if max_jump is not None and int(max_jump) >= 0 else None
    draft_cols = ("ib_order_id", "parent_order_id", "take_profit_order_id", "stop_loss_order_id")
    best = 0

    def _query_col(table: str, col: str) -> int:
        if hi is not None:
            row = conn.execute(
                f"SELECT MAX({col}) FROM {table} WHERE {col} >= ? AND {col} <= ?",
                (lo, hi),
            ).fetchone()
        else:
            row = conn.execute(
                f"SELECT MAX({col}) FROM {table} WHERE {col} >= ?",
                (lo,),
            ).fetchone()
        return int(row[0]) if row and row[0] else 0

    for col in draft_cols:
        try:
            best = max(best, _query_col("drafts", col))
        except sqlite3.OperationalError as exc:
            if col != "ib_order_id" and _is_missing_schema_error(exc):
                continue
            raise

    try:
        best = max(best, _query_col("submit_log", "ib_order_id"))
    except sqlite3.OperationalError as exc:
        if not _is_missing_schema_error(exc):
            raise
    return best


def _leg_oid_and_perm(conn: Any, draft: Any, oid: int) -> tuple[str, int, int, str]:
    """返回匹配 oid 的单腿信息 (role, leg_oid, leg_perm_id, leg_status)；严格同腿核对。"""
    record = read_record(conn, draft) if conn is not None else record_from_draft(draft)
    if _draft_is_multi(draft, record):
        if isinstance(record, dict):
            for role in ("parent", "take_profit", "stop_loss"):
                slot = record.get(role) or {}
                slot_oid = int(slot.get("order_id") or 0)
                if slot_oid == oid:
                    return (
                        role,
                        slot_oid,
                        int(slot.get("perm_id") or 0),
                        str(slot.get("status") or "").strip().lower(),
                    )
        return "", 0, 0, ""
    d_oid = int(getattr(draft, "ib_order_id", 0) or 0)
    if d_oid != oid:
        return "", 0, 0, ""
    parent_perm = int(((record or {}).get("parent") or {}).get("perm_id") or 0)
    if parent_perm <= 0:
        extra = dict(getattr(draft, "extra", None) or {})
        parent_perm = int(extra.get("perm_id") or 0)
    return "parent", d_oid, parent_perm, ""


def _draft_matches_oid_and_perm(conn: Any, draft: Any, oid: int, perm_id: int) -> bool:
    """要求 oid 与 perm_id 必须在同一条腿上匹配（perm_id 冲突时返回 False）。"""
    role, _leg_oid, leg_perm, _leg_st = _leg_oid_and_perm(conn, draft, oid)
    if not role:
        return False
    if perm_id <= 0:
        return True
    return leg_perm == perm_id


def _has_perm_conflict(conn: Any, draft: Any, oid: int, perm_id: int) -> bool:
    if perm_id <= 0:
        return False
    role, _leg_oid, leg_perm, _leg_st = _leg_oid_and_perm(conn, draft, oid)
    return bool(role and leg_perm > 0 and leg_perm != perm_id)


def select_unique_draft_by_order(conn: Any, matched: list[Any], oid: int, perm_id: int) -> Any | None:
    """match_open_order 同号回退消歧：按同腿 (oid, perm_id) 唯一匹配，双活冲突返回 None。"""
    if not matched:
        return None
    if len(matched) == 1:
        return None if _has_perm_conflict(conn, matched[0], oid, perm_id) else matched[0]
    if perm_id > 0:
        exact_hits = [d for d in matched if _draft_matches_oid_and_perm(conn, d, oid, perm_id)]
        if len(exact_hits) == 1:
            return exact_hits[0]
        if len(exact_hits) > 1:
            live_exact = [d for d in exact_hits if _is_live_operable_draft(conn, d, oid)]
            return live_exact[0] if len(live_exact) == 1 else None
    live_states = {DraftState.SUBMITTING, DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.PENDING_CONFIRM}
    live = [
        d
        for d in matched
        if d.state in live_states and not _has_perm_conflict(conn, d, oid, perm_id)
    ]
    if len(live) == 1:
        return live[0]
    return None


def _draft_ids_from_extra(draft: Any) -> set[int]:
    extra = getattr(draft, "extra", None) or {}
    ids: set[int] = set()
    if getattr(draft, "ib_order_id", None):
        ids.add(int(draft.ib_order_id))
    for item in extra.get("child_order_ids") or []:
        try:
            n = int(item or 0)
            if n > 0:
                ids.add(n)
        except (TypeError, ValueError):
            pass
    raw = extra.get("bracket_ids")
    if isinstance(raw, dict):
        for slot in raw.values():
            if isinstance(slot, dict):
                try:
                    n = int(slot.get("order_id") or 0)
                    if n > 0:
                        ids.add(n)
                except (TypeError, ValueError):
                    pass
    return ids


def _draft_is_multi(draft: Any, record: dict[str, Any] | None) -> bool:
    extra = dict(getattr(draft, "extra", None) or {})
    return bool(
        extra.get("oca_pair")
        or is_bracket_draft(draft)
        or (
            record is not None
            and sum(
                1
                for r in ("parent", "take_profit", "stop_loss")
                if int((record.get(r) or {}).get("order_id") or 0) > 0
            )
            > 1
        )
    )


def _is_live_operable_draft(conn: Any, draft: Any, oid: int) -> bool:
    record = read_record(conn, draft) if conn is not None else record_from_draft(draft)
    if _draft_is_multi(draft, record):
        if draft.state not in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
            return False
        if draft.state == DraftState.FILLED and record is not None:
            role = role_of_order_id(conn, draft, oid) if conn is not None else ""
            if role in {"parent", "take_profit", "stop_loss"}:
                leg_st = str((record.get(role) or {}).get("status") or "").strip().lower()
                if leg_st in DONE_ORDER_STATUS:
                    return False
        return True
    return draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL}


def _record_matches_perm_id(conn: Any, draft: Any, oid: int, perm_id: int) -> bool:
    return _draft_matches_oid_and_perm(conn, draft, oid, perm_id)


def _drafts_by_order_id_all(store: Any, oid: int) -> dict[str, Any]:
    found: dict[str, Any] = {}
    if hasattr(store, "drafts_by_order_id"):
        for d in store.drafts_by_order_id(oid) or []:
            found[d.id] = d
    if hasattr(store, "list_drafts"):
        for d in store.list_drafts() or []:
            if d.id in found:
                continue
            if oid in _draft_ids_from_extra(d):
                found[d.id] = d
    return found


def prove_engine_order_draft(
    store: Any,
    order: Any,
    *,
    engine_client_id: int,
    allow_partial_cancel: bool = False,
) -> tuple[Any | None, str, str]:
    """正向证明一条活动挂单属于本引擎哪一张草稿及哪条腿（禁用任何模糊匹配）。"""
    cid = int(getattr(order, "client_id", 0) or 0)
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    if cid != int(engine_client_id) or oid <= 0:
        return None, "", "外部手工单或零号单不可操作"

    ref = str(getattr(order, "order_ref", "") or "").strip()
    conn = getattr(store, "conn", None)
    draft: Any | None = None

    if ref:
        # 委托携带明确 orderRef 时严格以 orderRef 定锚，禁止混入撞号的历史草稿。
        ref_hits: dict[str, Any] = {}
        if conn is not None:
            rows = conn.execute(
                "SELECT id FROM drafts WHERE id = ? OR idempotency_key = ?",
                (ref, ref),
            ).fetchall()
            for r in rows:
                d = store.get_draft(str(r["id"]))
                if d is not None:
                    ref_hits[d.id] = d
        else:
            d = store.get_draft(ref)
            if d is None and hasattr(store, "get_by_idempotency"):
                d = store.get_by_idempotency(ref)
            if d is not None:
                ref_hits[d.id] = d
        if len(ref_hits) > 1:
            return None, "", "该活动委托同时命中多张本地草稿，拒绝自动推断"
        if len(ref_hits) == 1:
            draft = next(iter(ref_hits.values()))
        else:
            if _drafts_by_order_id_all(store, oid):
                return None, "", "委托 orderRef 与本地草稿号不一致，拒绝操作"
            return None, "", "该活动委托缺少本地草稿/腿记录，无法正向证明引擎归属"
    else:
        by_id = _drafts_by_order_id_all(store, oid)
        if not by_id:
            return None, "", "该活动委托缺少本地草稿/腿记录，无法正向证明引擎归属"
        if len(by_id) == 1:
            draft = next(iter(by_id.values()))
        else:
            perm_id = int(getattr(order, "perm_id", 0) or 0)
            active = [d for d in by_id.values() if _is_live_operable_draft(conn, d, oid)]
            if len(active) > 1 and perm_id > 0:
                perm_hits = [d for d in active if _record_matches_perm_id(conn, d, oid, perm_id)]
                if len(perm_hits) == 1:
                    active = perm_hits
            if len(active) == 1:
                draft = active[0]
            elif len(active) > 1:
                return None, "", "该活动委托同时命中多张本地草稿，拒绝自动推断"
            else:
                return None, "", "该活动委托命中的本地草稿均已终结，不可操作"

    extra = dict(getattr(draft, "extra", None) or {})
    if ref and ref not in {draft.id, getattr(draft, "idempotency_key", "")}:
        return None, "", "委托 orderRef 与本地草稿号不一致，拒绝操作"

    if (
        not allow_partial_cancel
        and (extra.get("bracket_partial_sent") or extra.get("oca_partial_sent") or extra.get("reconcile_required"))
    ):
        return None, "", "该组合单存在部分腿未送出，已锁定防重发，请到订单页核对处理"

    perm_id = int(getattr(order, "perm_id", 0) or 0)
    record = read_record(conn, draft) if conn is not None else record_from_draft(draft)
    is_multi = _draft_is_multi(draft, record)

    if is_multi:
        role = classify(record, draft, order)
        if not role and record is not None:
            role = role_of_order_id(conn, draft, oid) if conn is not None else ""
        if role not in {"parent", "take_profit", "stop_loss"}:
            return None, "", "无法唯一确认该组合单子腿角色，拒绝操作"
        slot = (record or {}).get(role) or {}
        leg_oid = int(slot.get("order_id") or 0)
        if leg_oid > 0 and leg_oid != oid:
            return None, "", f"该委托单号 {oid} 与草稿记录的 {role} 腿单号 {leg_oid} 不一致"
        leg_perm = int(slot.get("perm_id") or 0)
        if perm_id > 0 and leg_perm > 0 and leg_perm != perm_id:
            return None, "", f"该委托 permId({perm_id}) 与草稿记录的 {role} 腿 permId({leg_perm}) 不一致"
        leg_st = str(slot.get("status") or "").strip().lower()
        if draft.state not in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
            return None, "", f"草稿当前处于 {draft.state_zh}，不可操作"
        if draft.state == DraftState.FILLED and leg_st in DONE_ORDER_STATUS:
            return None, "", f"该组合单 {role} 腿已处于终态（{leg_st}），不可操作"
        return draft, role, ""

    if int(getattr(draft, "ib_order_id", 0) or 0) != oid:
        return None, "", "单腿委托单号与本地草稿记录不一致，拒绝操作"
    if _has_perm_conflict(conn, draft, oid, perm_id):
        return None, "", f"该委托 permId({perm_id}) 与本地草稿记录不一致，拒绝操作"
    if draft.state not in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL}:
        return None, "", f"草稿当前处于 {draft.state_zh}，不可操作"
    return draft, "parent", ""


def _norm_side_str(val: Any) -> str:
    s = str(val or "").strip().upper()
    if s in {"BOT", "BUY"}:
        return "BUY"
    if s in {"SLD", "SELL"}:
        return "SELL"
    return s


def verify_amend_outbound_parity(
    draft: Any,
    leg: dict | None,
    role: str,
    live_order: Any,
    *,
    expected_orig_qty: float | None = None,
) -> str:
    """校验即将重建的出站改单非价格条款与挂单一致，防覆盖 TWS 侧更改或半成交数量错配。"""
    if role != "parent" and leg is None:
        return "缺少目标子腿定义，禁止回退主单参数改价"

    extra = dict(getattr(draft, "extra", None) or {})
    sec_type = str(extra.get("sec_type") or "STK").upper()
    if role == "parent":
        exp_side = _norm_side_str(draft.side)
        exp_qty = float(draft.qty or 0)
        exp_otype = str(draft.order_type or "LMT").strip().upper()
        exp_oca = ""
        exp_outside_rth = bool(extra.get("outside_rth")) and sec_type != "OPT"
        exp_include_early = bool(extra.get("include_early")) and sec_type != "OPT" and exp_otype == "LMT"
    else:
        assert leg is not None
        exp_side = _norm_side_str(leg.get("side") or draft.side)
        exp_qty = float(leg.get("qty") or draft.qty or 0)
        exp_otype = str(leg.get("order_type") or "LMT").strip().upper()
        exp_oca = str(extra.get("oca_group") or "").strip()
        exp_outside_rth = bool((leg or {}).get("outside_rth")) and sec_type != "OPT"
        exp_include_early = bool((leg or {}).get("include_early")) and sec_type != "OPT" and exp_otype == "LMT"

    exp_sym = str(draft.symbol or "").strip().upper().replace(" ", ".")
    exp_con = int(getattr(draft, "con_id", 0) or 0)
    exp_tif = str(extra.get("tif") or "DAY").strip().upper()

    live_sym = str(getattr(live_order, "symbol", "") or "").strip().upper().replace(" ", ".")
    if live_sym and exp_sym and live_sym != exp_sym:
        return "活动委托标的与本地草稿不一致，拒绝改价"

    live_con = int(getattr(live_order, "con_id", 0) or 0)
    if live_con > 0 and exp_con > 0 and live_con != exp_con:
        return "活动委托合约 conId 与本地草稿不一致，拒绝改价"

    live_side = _norm_side_str(getattr(live_order, "side", ""))
    if live_side and exp_side and live_side != exp_side:
        return "活动委托买卖方向与本地草稿不一致，拒绝改价"

    live_qty = float(getattr(live_order, "qty", 0) or 0)
    chk_qty = float(expected_orig_qty) if (expected_orig_qty is not None and float(expected_orig_qty) > 0) else exp_qty
    if live_qty > 0 and chk_qty > 0 and abs(live_qty - chk_qty) > 1e-6:
        return f"活动委托总数量（{live_qty:g}）与本地记录（{chk_qty:g}）不一致，为防覆盖数量变更已拒绝"

    live_otype = str(getattr(live_order, "order_type", "") or "").strip().upper()
    if live_otype and exp_otype and live_otype != exp_otype:
        return f"活动委托类型（{live_otype}）与本地记录（{exp_otype}）不一致，拒绝改价"

    live_tif = str(getattr(live_order, "tif", "") or "").strip().upper()
    if live_tif and exp_tif and live_tif != exp_tif:
        early_day_aliases = {"DAY", "OVERNIGHT + DAY", "EARLY + DAY", "EPD", "ERL", "OND", "OVT"}
        early_gtc_aliases = {"GTC", "OVERNIGHT + GTC", "EARLY + GTC"}
        tif_equiv = (
            (exp_include_early and exp_tif == "DAY" and live_tif in early_day_aliases)
            or (exp_include_early and exp_tif == "GTC" and live_tif in early_gtc_aliases)
        )
        if not tif_equiv:
            return f"活动委托有效期（{live_tif}）与本地记录（{exp_tif}）不一致，为防覆盖有效期已拒绝"

    live_oca = str(getattr(live_order, "oca_group", "") or "").strip()
    allowed_ocas = {exp_oca} if exp_oca else set()
    if role != "parent" and not extra.get("oca_pair"):
        p_perm = int(
            ((extra.get("bracket_ids") or {}).get("parent") or {}).get("perm_id")
            or getattr(draft, "parent_perm_id", 0)
            or 0
        )
        if p_perm > 0:
            allowed_ocas.add(str(p_perm))
    if live_oca and allowed_ocas and live_oca not in allowed_ocas:
        return "活动委托 OCA 组与本地记录不一致，拒绝改价"

    if role != "parent" and not extra.get("oca_pair"):
        exp_parent = int(extra.get("parent_order_id") or getattr(draft, "ib_order_id", 0) or 0)
        live_parent = int(getattr(live_order, "parent_id", 0) or getattr(live_order, "parentId", 0) or 0)
        if exp_parent > 0 and live_parent > 0 and live_parent != exp_parent:
            return "活动委托父单绑定关系与本地记录不一致，拒绝改价"

    live_rth = bool(getattr(live_order, "outside_rth", False))
    if live_rth != exp_outside_rth:
        return _pmsg("submit.ext_flag_mismatch")
    live_early = bool(getattr(live_order, "include_early", False))
    if live_early != exp_include_early:
        return "活动委托 24/7 周末时段标志与本地记录不一致，为防覆盖时段已拒绝"

    from ibkr_engine.trading.conditions import canonical_conditions_key

    exp_conds = list((leg or {}).get("conditions") or []) if role != "parent" else list((leg or {}).get("conditions") or extra.get("conditions") or [])
    if role == "stop_loss" and exp_otype == "LMT" and not exp_conds:
        return "条件止损 LMT 缺少正股触发条件，拒绝改价防立即卖出"
    live_raw = list(getattr(live_order, "conditions_raw", None) or [])
    live_cond = str(getattr(live_order, "conditions_summary", "") or "").strip()
    if (live_raw or live_cond) and not exp_conds:
        return "活动委托带有外部条件设置而本地无对应条件，为防覆盖已拒绝"
    if exp_conds:
        if not live_raw and not live_cond:
            return "活动委托缺少预期的触发条件，为防丢条件误成交已拒绝改价"
        if live_raw:
            exp_cancel = bool(extra.get("conditions_cancel_order")) if role == "parent" else False
            exp_rth = bool(extra.get("conditions_ignore_rth")) if role == "parent" else False
            if canonical_conditions_key(live_raw) != canonical_conditions_key(exp_conds, cancel_on_met=exp_cancel, ignore_rth=exp_rth):
                return "活动委托触发条件（合约号/方向/阈值/触发方式）与本地记录不一致，为防丢失条件已拒绝改价"

    return ""


AMEND_LINKED_QTY_BLOCK_ZH = "活动委托 OCA 类型未知，为防联动减量语义丢失已拒绝改量"


def resolve_amend_leg_target(
    draft: Any,
    record: dict | None,
    order_id: int | str | None,
    *,
    live_orders: list | None = None,
    engine_cid: int = 0,
    role_hint: str = "",
) -> tuple[str, dict | None, Any, float, float]:
    """解析改单目标腿及其独立基准数量与已成交量（子腿严禁混入父单 draft.filled_qty）。"""
    from ibkr_engine.trading.bracket import extra_leg

    try:
        want_oid = int(order_id or 0)
    except (TypeError, ValueError):
        want_oid = 0
    role = str(role_hint or "").strip().lower()
    if not role and record is not None and want_oid > 0:
        for r in ("parent", "take_profit", "stop_loss"):
            if int((record.get(r) or {}).get("order_id") or 0) == want_oid:
                role = r
                break
    if not role:
        role = "parent"
    leg = extra_leg(draft, role) if role != "parent" else None
    live_match = None
    if want_oid > 0 and live_orders:
        for item in live_orders:
            if int(getattr(item, "ib_order_id", 0) or 0) != want_oid:
                continue
            if engine_cid and int(getattr(item, "client_id", 0) or 0) != int(engine_cid):
                continue
            live_match = item
            break
    live_qty = float(getattr(live_match, "qty", 0) or 0) if live_match is not None else 0.0
    if role == "parent":
        orig_qty = live_qty if live_qty > 0 else float(getattr(draft, "qty", 0) or 0)
        filled_qty = max(
            0.0,
            float(getattr(live_match, "filled", 0) or 0) if live_match is not None else 0.0,
            float(getattr(draft, "filled_qty", 0) or 0),
        )
    else:
        orig_qty = live_qty if live_qty > 0 else float((leg or {}).get("qty") or getattr(draft, "qty", 0) or 0)
        rec_filled = float(((record or {}).get(role) or {}).get("filled") or 0)
        filled_qty = max(
            0.0,
            float(getattr(live_match, "filled", 0) or 0) if live_match is not None else 0.0,
            rec_filled,
        )
    return role, leg, live_match, orig_qty, filled_qty


def check_amend_qty_eligibility(
    *,
    draft: Any = None,
    record: dict | None = None,
    live_order: Any = None,
    all_open_orders: list | None = None,
    require_known_oca_type: bool = False,
) -> tuple[bool, str]:
    """ADR-0028：按 IBKR 原生单腿规则开放所有活动委托（含括号主/子单与 OCA）原地改量。"""
    del draft, record, all_open_orders
    if live_order is not None:
        live_oca = str(getattr(live_order, "oca_group", "") or getattr(live_order, "ocaGroup", "") or "").strip()
        live_oca_t = int(getattr(live_order, "oca_type", 0) or getattr(live_order, "ocaType", 0) or 0)
        if live_oca and (live_oca_t < 0 or (require_known_oca_type and live_oca_t not in {1, 2, 3})):
            return False, AMEND_LINKED_QTY_BLOCK_ZH
    return True, ""


def validate_amend_total_qty(
    raw_qty: Any,
    *,
    orig_qty: float,
    filled_qty: float,
    can_amend_qty: bool,
    block_reason: str = "",
) -> tuple[int | None, str]:
    """校验改单新总数量（IBKR totalQuantity）：不变返回 None；变化须为正整数且严格 > filled。"""
    if raw_qty in (None, ""):
        return None, ""
    try:
        val = float(raw_qty)
    except (TypeError, ValueError):
        return None, "新委托数量格式无效"
    if not math.isfinite(val) or val <= 0 or abs(val - round(val)) > 1e-6:
        return None, "新委托数量必须为大于 0 的整数"
    new_int = int(round(val))
    if orig_qty > 0 and abs(new_int - float(orig_qty)) < 1e-6:
        return None, ""
    if not can_amend_qty:
        return None, block_reason or AMEND_LINKED_QTY_BLOCK_ZH
    filled = max(0.0, float(filled_qty or 0.0))
    if filled > 0 and new_int <= int(math.ceil(filled - 1e-9)):
        return None, f"该委托已部分成交 {filled:g}，新总数量必须严格大于 {filled:g}"
    return new_int, ""


def patch_broker_open_order_after_amend(
    rt: Any,
    *,
    perm_id: int = 0,
    order_id: int = 0,
    client_id: int | None = None,
    limit_price: float | None = None,
    stop_price: float | None = None,
    qty: int | None = None,
) -> bool:
    """改单成功后即时乐观更新 broker 内存挂单，并触发 reqAllOpenOrders 权威刷新。"""
    from dataclasses import is_dataclass, replace as dc_replace
    from ibkr_engine.trading.order_ack import _unwrap_broker

    broker = getattr(rt, "broker", None)
    if broker is None:
        return False
    inner = _unwrap_broker(broker)
    patched = False

    def _matches(item: Any) -> bool:
        if perm_id > 0 and int(getattr(item, "perm_id", 0) or 0) == int(perm_id):
            return True
        if order_id != 0 and int(getattr(item, "ib_order_id", 0) or 0) == int(order_id):
            if client_id is None or int(getattr(item, "client_id", 0) or 0) == int(client_id):
                return True
        return False

    def _apply(item: Any) -> Any:
        upd: dict[str, Any] = {}
        if limit_price is not None and hasattr(item, "limit_price"):
            upd["limit_price"] = float(limit_price)
        if stop_price is not None:
            if hasattr(item, "aux_price"):
                upd["aux_price"] = float(stop_price)
            if hasattr(item, "stop_price"):
                upd["stop_price"] = float(stop_price)
        if qty is not None and int(qty) > 0:
            filled = max(0.0, float(getattr(item, "filled", 0) or 0))
            if hasattr(item, "qty"):
                upd["qty"] = float(qty)
            if hasattr(item, "remaining"):
                upd["remaining"] = max(0.0, float(qty) - filled)
        if not upd:
            return item
        if is_dataclass(item):
            return dc_replace(item, **upd)
        for k, v in upd.items():
            setattr(item, k, v)
        return item

    lock = getattr(inner, "_lock", None)
    orders_map = getattr(inner, "_orders", None)
    deltas: list[tuple[Any, Any]] = []
    if isinstance(orders_map, dict):
        if lock is not None:
            with lock:
                for k, v in list(orders_map.items()):
                    if _matches(v):
                        prev_v = v if is_dataclass(v) else copy.copy(v)
                        next_v = _apply(v)
                        orders_map[k] = next_v
                        deltas.append((prev_v, next_v))
                        patched = True
        else:
            for k, v in list(orders_map.items()):
                if _matches(v):
                    prev_v = v if is_dataclass(v) else copy.copy(v)
                    next_v = _apply(v)
                    orders_map[k] = next_v
                    deltas.append((prev_v, next_v))
                    patched = True
    raw_list = getattr(inner, "_open_orders", None)
    if isinstance(raw_list, list):
        for idx, v in enumerate(raw_list):
            if _matches(v):
                prev_v = v if is_dataclass(v) else copy.copy(v)
                next_v = _apply(v)
                raw_list[idx] = next_v
                deltas.append((prev_v, next_v))
                patched = True

    obs = getattr(inner, "_order_observer", None)
    if deltas and callable(obs):
        for prev_v, next_v in deltas:
            try:
                obs("delta", prev_v, next_v, False)
            except Exception:
                pass
    if patched:
        notify_dirty = getattr(inner, "_notify_market_dirty", None)
        if callable(notify_dirty):
            try:
                notify_dirty(force=True)
            except Exception:
                log.exception("改单乐观更新后唤醒 WS 推送失败 oid=%s perm_id=%s", order_id, perm_id)

    req_open = getattr(broker, "request_open_orders", None)
    if callable(req_open):
        try:
            req_open(force=True)
        except Exception:
            pass
    return patched


def build_policy_spec(draft: Any) -> dict[str, Any]:
    extra = draft.extra or {}
    return {
        "symbol": draft.symbol,
        "sec_type": extra.get("sec_type") or "STK",
        "exchange": extra.get("exchange") or "SMART",
        "currency": extra.get("currency") or "USD",
        "multiplier": extra.get("multiplier") or 1,
        "penny_pilot": bool(extra.get("penny_pilot")),
        "protective_stop": bool(extra.get("stop_price")),
        "overnight": (extra.get("tif") or "") == "OVT",
        "outside_rth": bool(extra.get("outside_rth")),
        "order_type": draft.order_type,
        "tif": extra.get("tif") or "DAY",
        "stop_price": extra.get("stop_price"),
    }


def no_live_quote_note(quote: Any, cfg: Any, now: datetime) -> str:
    if quote is not None and quote_is_fresh(quote, now, float(cfg.quote_max_age_sec)):
        md = int(getattr(quote, "market_data_type", 1) or 0)
        if not bool(getattr(quote, "delayed", False)) and md in {0, 1}:
            return ""
    return _pmsg("guard.no_live_quote")


def credential_error(credential: dict[str, Any]) -> str:
    channel = str(credential.get("channel") or "")
    if channel not in {"panel", "voice"}:
        return "确认渠道只能是 panel 或 voice"
    if not str(credential.get("confirmed_at") or "").strip():
        return "缺少确认时间"
    if channel == "voice" and not str(credential.get("utterance") or "").strip():
        return "口头确认需要本人原话摘要"
    if not str(credential.get("actor") or "").strip():
        return "缺少确认人"
    return ""


def submit_log_params(draft: Any, credential: dict[str, Any]) -> dict[str, Any]:
    extra = draft.extra or {}
    src = str(extra.get("source") or "")
    out = {
        "draft_id": draft.id,
        "symbol": draft.symbol,
        "side": draft.side,
        "qty": draft.qty,
        "order_type": draft.order_type,
        "limit_price": draft.limit_price,
        "tif": extra.get("tif") or "DAY",
        "channel": credential.get("channel"),
        "confirmed_at": credential.get("confirmed_at"),
        "utterance": credential.get("utterance") or "",
        "source": src,
        "ai_initiated": bool(extra.get("ai_initiated") or src == "ai_preview"),
    }
    for k, lim in (("preview_ref", 0), ("ai_run_id", 0), ("ai_note", 160)):
        if extra.get(k):
            v = str(extra.get(k) or "")
            out[k] = v[:lim].strip() if lim else v
    return out


def manual_order_reject(
    broker: Any,
    engine_client_id: int,
    draft_id: str,
    credential: dict[str, Any],
    *,
    orders: list | None = None,
) -> str | None:
    """点名的是手动单，或者草稿号只挂在手动单上时，拒绝改单和撤单（快照不可信时 fail-closed）。"""
    from ibkr_engine.models import is_manual_order

    if orders is None:
        orders, err = book_orders_strict(broker)
        if orders is None:
            return err or "读取实时活动挂单失败，拒绝操作"
    ident = str(
        credential.get("perm_id")
        or credential.get("order_id")
        or credential.get("ib_order_id")
        or draft_id
        or ""
    ).strip()
    engine_id = int(engine_client_id)
    manuals = [order for order in orders if is_manual_order(order, engine_id)]
    engines = [order for order in orders if not is_manual_order(order, engine_id)]
    engine_oids = {int(getattr(order, "ib_order_id", 0) or 0) for order in engines}
    manual_zh = "这是手动单，不能在面板或助手里撤单、改价。请到 IBKR 网页、App 或 TWS 里处理。"
    for order in manuals:
        ids: set[str] = set()
        if int(getattr(order, "perm_id", 0) or 0) > 0:
            ids.add(str(int(order.perm_id)))
        if int(getattr(order, "ib_order_id", 0) or 0) > 0 and int(order.ib_order_id) not in engine_oids:  # 两边同号时，说的是自己的
            ids.add(str(int(order.ib_order_id)))
        if ident and ident in ids:
            return manual_zh
        ref = str(getattr(order, "order_ref", "") or "")
        if ident and ref and ident == ref:
            if not any(str(getattr(item, "order_ref", "") or "") == ref for item in engines):
                return manual_zh
    return None


def verify_bound_manual_order_terms(
    contract: Any,
    ib_ord: Any,
    *,
    perm_id: int,
    target_con_id: int,
    qty: int | None,
    expected_terms: dict[str, Any] | None = None,
) -> str:
    """clientId=0 绑定原单发包前核验身份与基准条款，防错改他单或覆盖外部修改。"""
    got_perm = int(getattr(ib_ord, "permId", 0) or 0)
    if got_perm != int(perm_id):
        return f"绑定原单 permId（{got_perm}）与目标（{perm_id}）不一致，拒绝改单"
    want_con = int(target_con_id or 0)
    got_con = int(getattr(contract, "conId", 0) or 0)
    if want_con <= 0 or got_con != want_con:
        return f"绑定原单 conId（{got_con}）与目标（{want_con}）不一致或无效，拒绝改单"
    got_oca = str(getattr(ib_ord, "ocaGroup", "") or "").strip()
    got_oca_t = int(getattr(ib_ord, "ocaType", 0) or 0)
    if got_oca and got_oca_t not in {1, 2, 3}:
        return AMEND_LINKED_QTY_BLOCK_ZH
    if not expected_terms:
        return ""
    if "orig_parent_id" in expected_terms:
        exp_pid = int(expected_terms.get("orig_parent_id") or 0)
        got_pid = int(getattr(ib_ord, "parentId", 0) or 0)
        if got_pid != exp_pid:
            return "绑定原单父单关联已在外部变动，请刷新后重试"
    if "orig_oca_group" in expected_terms:
        exp_oca = str(expected_terms.get("orig_oca_group") or "").strip()
        if got_oca != exp_oca:
            return "绑定原单 OCA 组已在外部变动，请刷新后重试"
    exp_oca_t = int(expected_terms.get("orig_oca_type") or 0)
    if exp_oca_t > 0 and got_oca_t != exp_oca_t:
        return "绑定原单 OCA 类型已在外部变动，请刷新后重试"
    exp_side = _norm_side_str(expected_terms.get("side"))
    got_side = _norm_side_str(getattr(ib_ord, "action", ""))
    if exp_side and got_side and exp_side != got_side:
        return "绑定原单买卖方向与令牌不一致，拒绝改单"
    exp_otype = str(expected_terms.get("order_type") or "").strip().upper()
    got_otype = str(getattr(ib_ord, "orderType", "") or "").strip().upper()
    if exp_otype and got_otype and exp_otype != got_otype:
        return "绑定原单类型与令牌不一致，拒绝改单"
    exp_qty = float(expected_terms.get("orig_qty") or 0)
    got_qty = float(getattr(ib_ord, "totalQuantity", 0) or 0)
    if exp_qty > 0 and got_qty > 0 and abs(got_qty - exp_qty) > 1e-6:
        return "绑定原单数量已在外部变动，请刷新后重试"
    exp_lmt = expected_terms.get("orig_limit_price")
    if exp_lmt is not None:
        got_lmt = float(getattr(ib_ord, "lmtPrice", 0) or 0)
        if abs(got_lmt - float(exp_lmt)) > 1e-4:
            return "绑定原单限价已在外部变动，请刷新后重试"
    exp_stp = expected_terms.get("orig_stop_price")
    if exp_stp is not None:
        got_stp = float(getattr(ib_ord, "auxPrice", 0) or 0)
        if abs(got_stp - float(exp_stp)) > 1e-4:
            return "绑定原单触发价已在外部变动，请刷新后重试"
    if "orig_tif" in expected_terms:
        exp_tif = str(expected_terms.get("orig_tif") or "").strip().upper()
        got_tif = str(getattr(ib_ord, "tif", "") or "").strip().upper()
        if exp_tif and got_tif and got_tif != exp_tif:
            return "绑定原单有效期已在外部变动，请刷新后重试"
    if "orig_outside_rth" in expected_terms:
        if bool(getattr(ib_ord, "outsideRth", False)) != bool(expected_terms.get("orig_outside_rth")):
            return "绑定原单盘外交易标志已在外部变动，请刷新后重试"
    if "orig_include_early" in expected_terms:
        got_tif_u = str(getattr(ib_ord, "tif", "") or "").strip().upper()
        got_early = bool(
            getattr(ib_ord, "includeEarly", False)
            or getattr(ib_ord, "includeOvernight", False)
            or any(tok in got_tif_u for tok in ("OVERNIGHT", "EARLY", "EPD", "ERL", "OND", "OVT"))
        )
        if got_early != bool(expected_terms.get("orig_include_early")):
            return "绑定原单 24/7 周末时段标志已在外部变动，请刷新后重试"
    return ""


# 中文网关把没填的字段回成这几个中文，原样发回会被 10363 拒。2026-12-31 在模拟盘逐字段查过，只有这三个。
_ZH_BLANK = {"deltaNeutralOrderType": "无", "adjustedOrderType": "无", "shareholder": "非内部人士或大股东"}


def ready_to_resend(contract: Any, order: Any) -> str:
    """盈透回显的单要再发回去之前过一遍。没填的清成空；别处还有中文的不敢替人删，返回原因，不发。"""
    for name, blank in _ZH_BLANK.items():
        if getattr(order, name, "") == blank:
            setattr(order, name, "")
    name = _not_ascii(order) or _not_ascii(contract)
    return f"这张单的 {name} 里有中文，盈透接口不收，请在盈透软件里改" if name else ""


def _not_ascii(value: Any, name: str = "") -> str:
    if isinstance(value, str):
        return "" if value.isascii() else name
    if isinstance(value, (list, tuple)):
        return next((hit for x in value if (hit := _not_ascii(x, name))), "")
    if type(value).__module__.startswith("ibapi."):
        return next((hit for k, x in vars(value).items() if (hit := _not_ascii(x, k))), "")
    return ""


def negotiate_early_fields(client: Any, order: Any) -> None:
    """按对端 Gateway serverVersion 自动适配 24/7 includeEarly（ADR-0032）。

    ibapi 1054.1 在 serverVersion < 228 时拒发 includeEarly / conditionsIncludeEarly；
    旧网关自动降级映射到 includeOvernight / conditionsIncludeOvernight，>= 228 原生发 field 146/147。
    """
    sv = 0
    for obj in (client, getattr(client, "_inner", None)):
        if obj is None:
            continue
        fn = getattr(obj, "serverVersion", None)
        if callable(fn):
            try:
                val = int(fn() or 0)
                if val > 0:
                    sv = val
                    break
            except Exception:
                pass
    if 0 < sv < 228:
        if getattr(order, "includeEarly", False):
            order.includeOvernight = True
            order.includeEarly = False
        if getattr(order, "conditionsIncludeEarly", False):
            if hasattr(order, "conditionsIncludeOvernight"):
                order.conditionsIncludeOvernight = True
            order.conditionsIncludeEarly = False
