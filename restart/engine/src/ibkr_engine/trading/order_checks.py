"""共享的委托归属证明、挂单快照 fail-closed 读取、并发锁、统一取整与出站核对（严禁包含报单/撤单调用）。"""

from __future__ import annotations

import copy
import math
import threading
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


def still_working(
    book: Any,
    order_id: int,
    *,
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
    for order in orders:
        if int(getattr(order, "ib_order_id", 0) or 0) != int(order_id):
            continue
        status = str(getattr(order, "status", "") or "").lower()
        if status in DONE_ORDER_STATUS:
            return False
        qty = float(getattr(order, "qty", 0) or 0)
        filled = float(getattr(order, "filled", 0) or 0)
        if qty > 0 and filled + 1e-9 >= qty:
            return False
        return True
    return False


def parent_already_filled(
    draft: Any,
    record: dict | None,
    book: Any,
    parent_id: int,
    *,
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
    for order in orders or []:
        if int(getattr(order, "ib_order_id", 0) or 0) != int(parent_id):
            continue
        status = str(getattr(order, "status", "") or "").lower()
        if status == "filled":
            return True
        qty = float(getattr(order, "qty", 0) or 0)
        filled = float(getattr(order, "filled", 0) or 0)
        if qty > 0 and filled + 1e-9 >= qty:
            return True
    return False


def bracket_cancel_plan(
    draft: Any,
    record: dict | None,
    book: Any,
    *,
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

    filled = parent_already_filled(draft, record, book, parent_id, orders=live_orders, fail_closed=fail_closed)
    targets: list[int] = []
    if not filled and parent_id:
        targets.append(parent_id)
    for child_id in children:
        working = still_working(book, child_id, orders=live_orders, fail_closed=fail_closed)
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
    by_id: dict[str, Any] = {}
    conn = getattr(store, "conn", None)
    if ref:
        if conn is not None:
            rows = conn.execute(
                "SELECT id FROM drafts WHERE id = ? OR idempotency_key = ?",
                (ref, ref),
            ).fetchall()
            for r in rows:
                d = store.get_draft(str(r["id"]))
                if d is not None:
                    by_id[d.id] = d
        else:
            d = store.get_draft(ref)
            if d is not None:
                by_id[d.id] = d

    if hasattr(store, "drafts_by_order_id"):
        for d in store.drafts_by_order_id(oid) or []:
            by_id[d.id] = d

    if hasattr(store, "list_drafts"):
        for d in store.list_drafts() or []:
            if d.id in by_id:
                continue
            if oid in _draft_ids_from_extra(d):
                by_id[d.id] = d

    if not by_id:
        return None, "", "该活动委托缺少本地草稿/腿记录，无法正向证明引擎归属"
    if len(by_id) > 1:
        return None, "", "该活动委托同时命中多张本地草稿，拒绝自动推断"

    draft = next(iter(by_id.values()))
    extra = dict(getattr(draft, "extra", None) or {})
    if ref and ref not in {draft.id, getattr(draft, "idempotency_key", "")}:
        return None, "", "委托 orderRef 与本地草稿号不一致，拒绝操作"

    if (
        not allow_partial_cancel
        and (extra.get("bracket_partial_sent") or extra.get("oca_partial_sent") or extra.get("reconcile_required"))
    ):
        return None, "", "该组合单存在部分腿未送出，已锁定防重发，请到订单页核对处理"

    record = read_record(conn, draft) if conn is not None else record_from_draft(draft)
    is_multi = bool(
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

    if is_multi:
        role = classify(record, draft, order)
        if not role and record is not None:
            role = role_of_order_id(conn, draft, oid) if conn is not None else ""
        if role not in {"parent", "take_profit", "stop_loss"}:
            return None, "", "无法唯一确认该组合单子腿角色，拒绝操作"
        leg_oid = int(((record or {}).get(role) or {}).get("order_id") or 0)
        if leg_oid > 0 and leg_oid != oid:
            return None, "", f"该委托单号 {oid} 与草稿记录的 {role} 腿单号 {leg_oid} 不一致"
        if draft.state not in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
            return None, "", f"草稿当前处于 {draft.state_zh}，不可操作"
        return draft, role, ""

    if int(getattr(draft, "ib_order_id", 0) or 0) != oid:
        return None, "", "单腿委托单号与本地草稿记录不一致，拒绝操作"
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


def verify_amend_outbound_parity(draft: Any, leg: dict | None, role: str, live_order: Any) -> str:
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
    else:
        assert leg is not None
        exp_side = _norm_side_str(leg.get("side") or draft.side)
        exp_qty = float(leg.get("qty") or draft.qty or 0)
        exp_otype = str(leg.get("order_type") or "LMT").strip().upper()
        exp_oca = str(extra.get("oca_group") or "").strip()
        exp_outside_rth = bool((leg or {}).get("outside_rth")) and sec_type != "OPT"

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
    if live_qty > 0 and abs(live_qty - exp_qty) > 1e-6:
        return f"活动委托总数量（{live_qty:g}）与本地记录（{exp_qty:g}）不一致，为防覆盖数量变更已拒绝"

    live_otype = str(getattr(live_order, "order_type", "") or "").strip().upper()
    if live_otype and exp_otype and live_otype != exp_otype:
        return f"活动委托类型（{live_otype}）与本地记录（{exp_otype}）不一致，拒绝改价"

    live_tif = str(getattr(live_order, "tif", "") or "").strip().upper()
    if live_tif and exp_tif and live_tif != exp_tif:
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


AMEND_LINKED_QTY_BLOCK_ZH = "括号/OCA 关联单仅支持改价，改量请撤单重下防保护敞口错配"


def check_amend_qty_eligibility(
    *,
    draft: Any = None,
    record: dict | None = None,
    live_order: Any = None,
    all_open_orders: list | None = None,
) -> tuple[bool, str]:
    """ADR-0017：仅单笔独立挂单允许原地修改数量；括号单与 OCA 关联单禁止改量。"""
    extra = dict(getattr(draft, "extra", None) or {}) if draft is not None else {}
    if extra.get("oca_pair") or extra.get("bracket") or str(extra.get("oca_group") or "").strip():
        return False, AMEND_LINKED_QTY_BLOCK_ZH
    if list(extra.get("child_order_ids") or []):
        return False, AMEND_LINKED_QTY_BLOCK_ZH
    if record is not None:
        leg_ids = [
            int((record.get(r) or {}).get("order_id") or 0)
            for r in ("parent", "take_profit", "stop_loss")
            if int((record.get(r) or {}).get("order_id") or 0) > 0
        ]
        if len(leg_ids) > 1:
            return False, AMEND_LINKED_QTY_BLOCK_ZH
    if live_order is not None:
        if str(getattr(live_order, "oca_group", "") or "").strip():
            return False, AMEND_LINKED_QTY_BLOCK_ZH
        if int(getattr(live_order, "parent_id", 0) or getattr(live_order, "parentId", 0) or 0) != 0:
            return False, AMEND_LINKED_QTY_BLOCK_ZH
        tgt_oid = int(getattr(live_order, "ib_order_id", 0) or 0)
        if tgt_oid != 0 and all_open_orders:
            for item in all_open_orders:
                if item is live_order:
                    continue
                if int(getattr(item, "parent_id", 0) or getattr(item, "parentId", 0) or 0) == tgt_oid:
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
        return "口头确认需要峰哥原话摘要"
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


def _unfreeze_source_drafts(store: Any, all_drafts: list[Any], child_draft_id: str) -> None:
    """解除因前序未知发送结果被冻结的源草稿。"""
    for item in all_drafts:
        ex = dict(getattr(item, "extra", None) or {})
        if str(ex.get("frozen_by_reconcile_draft") or "") != str(child_draft_id):
            continue
        ex.pop("frozen_by_reconcile_draft", None)
        store.set_extra(item.id, ex)


def reconcile_pending_drafts(store: Any, broker: Any, *, engine_client_id: int) -> int:
    """用权威活动挂单快照自动收敛传输异常导致的 reconcile_required / pending_op_reconcile 草稿。"""
    all_drafts = list(store.list_drafts() or [])
    candidates = [
        d for d in all_drafts
        if bool((d.extra or {}).get("reconcile_required") or (d.extra or {}).get("pending_op_reconcile"))
    ]
    if not candidates:
        return 0
    live_orders, err = book_orders_strict(broker)
    if live_orders is None or err:
        return 0

    cid = int(engine_client_id)
    live_eids = {
        int(getattr(o, "ib_order_id", 0) or 0)
        for o in live_orders
        if int(getattr(o, "client_id", 0) or 0) == cid and int(getattr(o, "ib_order_id", 0) or 0) > 0
    }
    completed_eids: set[int] = set()
    if callable(getattr(broker, "completed_orders", None)):
        try:
            for o in broker.completed_orders() or []:
                if int(getattr(o, "client_id", 0) or 0) == cid and int(getattr(o, "ib_order_id", 0) or 0) > 0:
                    completed_eids.add(int(o.ib_order_id))
        except Exception:
            pass
    exec_eids: set[int] = set()
    if callable(getattr(broker, "executions", None)):
        try:
            for ex in broker.executions() or []:
                oid = int(getattr(ex, "ib_order_id", 0) or getattr(ex, "order_id", 0) or 0)
                if oid > 0:
                    exec_eids.add(oid)
        except Exception:
            pass

    settled = 0
    for draft in candidates:
        extra = dict(draft.extra or {})
        if extra.get("pending_op_reconcile"):
            extra.pop("pending_op_reconcile", None)
            store.set_extra(draft.id, extra)
            if hasattr(store, "audit"):
                store.audit("system", "reconciled_pending_op", detail=f"{draft.id}:{draft.ib_order_id or 0}")
            settled += 1
        if not extra.get("reconcile_required"):
            continue
        if extra.get("bracket_partial_sent") or extra.get("oca_partial_sent"):
            continue
        if not extra.get("submit_transport_error"):
            continue
        tracked = _draft_ids_from_extra(draft)
        seen_on_broker = bool(tracked & (live_eids | completed_eids | exec_eids)) or draft.state == DraftState.FILLED
        extra.pop("reconcile_required", None)
        extra.pop("submit_transport_error", None)
        if seen_on_broker:
            store.set_extra(draft.id, extra)
            _unfreeze_source_drafts(store, all_drafts, draft.id)
            if hasattr(store, "audit"):
                store.audit("system", "reconciled_live", detail=f"{draft.id}:{draft.ib_order_id or 0}")
            settled += 1
        else:
            extra["reconciled_absent"] = True
            store.set_extra(draft.id, extra)
            if draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL}:
                try:
                    store.transition(draft.id, DraftState.CANCELLED, "reconciled_absent")
                except Exception:
                    pass
            _unfreeze_source_drafts(store, all_drafts, draft.id)
            if hasattr(store, "audit"):
                store.audit("system", "reconciled_absent", detail=f"{draft.id}:{draft.ib_order_id or 0}")
            settled += 1
    return settled


def clear_unsent_bracket_record(store: Any, draft_id: str) -> None:
    """0 字节发包失败（如 OrderSubmitForbidden）时清理预写的 bracket_ids/order_legs。"""
    draft = store.get_draft(draft_id)
    if draft is None:
        return
    extra = dict(draft.extra or {})
    changed = False
    for k in ("bracket_ids", "oca_group", "oca_pair"):
        if k in extra:
            extra.pop(k, None)
            changed = True
    if changed:
        store.set_extra(draft_id, extra)
    conn = getattr(store, "conn", None)
    if conn is not None:
        try:
            conn.execute("DELETE FROM order_legs WHERE draft_id = ?", (draft_id,))
            conn.commit()
        except Exception:
            pass


def mark_submit_reconcile_required(
    store: Any,
    draft_id: str,
    *,
    order_id: int,
    actor: str,
    channel: str,
    credential: dict[str, Any],
    error: str,
    note: str = "",
    extra_fields: dict[str, Any] | None = None,
) -> None:
    """传输异常导致报单结果未决时，锁定为 SUBMITTED + reconcile_required 禁止清除单号重放。"""
    try:
        store.transition(draft_id, DraftState.SUBMITTED, note or f"reconcile {channel}", ib_order_id=int(order_id))
    except Exception:
        pass
    fresh = store.get_draft(draft_id)
    extra = dict((fresh.extra if fresh else {}) or {})
    extra["submitted_by"] = actor
    extra["submitted_channel"] = channel
    extra["submitted_at"] = str(credential.get("confirmed_at") or "")
    extra["reconcile_required"] = True
    extra["submit_transport_error"] = str(error)
    if extra_fields:
        extra.update(extra_fields)
    store.set_extra(draft_id, extra)


def mark_pending_op_reconcile(
    store: Any,
    draft_id: str,
    *,
    op: str,
    order_id: int,
    error: str,
    ts: str,
) -> None:
    """改单/撤单发送出现非守卫传输异常时记录未决操作，待对账收敛。"""
    fresh = store.get_draft(draft_id)
    if fresh is None:
        return
    extra = dict(fresh.extra or {})
    extra["pending_op_reconcile"] = {
        "op": str(op),
        "order_id": int(order_id),
        "error": str(error),
        "ts": str(ts),
    }
    store.set_extra(draft_id, extra)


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
    got_con = int(getattr(contract, "conId", 0) or 0)
    if int(target_con_id or 0) > 0 and got_con != int(target_con_id):
        return f"绑定原单 conId（{got_con}）与目标（{target_con_id}）不一致，拒绝改单"
    if qty is not None and (int(getattr(ib_ord, "parentId", 0) or 0) != 0 or str(getattr(ib_ord, "ocaGroup", "") or "").strip()):
        return AMEND_LINKED_QTY_BLOCK_ZH
    if not expected_terms:
        return ""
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
    return ""
