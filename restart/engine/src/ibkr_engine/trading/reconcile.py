"""未知发送结果自动对账、预写记录原子清理与未决手动改单防重锁（严禁包含报单/撤单调用）。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ibkr_engine.constants import DraftState
from ibkr_engine.db import dumps, transaction
from ibkr_engine.trading.order_checks import (
    DONE_ORDER_STATUS,
    _draft_ids_from_extra,
    _unwrap_broker_inner,
    book_orders_strict,
)

DEFAULT_RECONCILE_GRACE_SEC = 30.0
_PENDING_MANUAL_META_KEY = "pending_manual_ops_json"


def current_orders_snapshot_seq(broker: Any) -> int:
    if broker is None:
        return 0
    fn = getattr(broker, "orders_snapshot_seq", None)
    if callable(fn):
        try:
            return int(fn() or 0)
        except Exception:
            return 0
    inner = _unwrap_broker_inner(broker)
    if inner is not None:
        return int(getattr(inner, "_orders_snapshot_seq", 0) or 0)
    return 0


def _parse_iso(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _store_now_dt(store: Any, now_utc: datetime | None = None) -> datetime:
    if now_utc is not None:
        dt = now_utc
    elif hasattr(store, "clock") and callable(getattr(store.clock, "now_utc", None)):
        dt = store.clock.now_utc()
    else:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _live_matches_expected(live_order: Any, op_rec: dict[str, Any]) -> bool:
    exp_lmt = op_rec.get("expected_lmt")
    if exp_lmt is not None:
        got_lmt = float(getattr(live_order, "limit_price", 0) or 0)
        if abs(got_lmt - float(exp_lmt)) > 1e-4:
            return False
    exp_stp = op_rec.get("expected_stp")
    if exp_stp is not None:
        raw_stp = getattr(live_order, "aux_price", None)
        if raw_stp is None:
            raw_stp = getattr(live_order, "stop_price", None)
        got_stp = float(raw_stp or 0)
        if abs(got_stp - float(exp_stp)) > 1e-4:
            return False
    exp_qty = op_rec.get("expected_qty")
    if exp_qty is not None:
        got_qty = float(getattr(live_order, "qty", 0) or 0)
        if abs(got_qty - float(exp_qty)) > 1e-6:
            return False
    return True


def _execution_belongs_to_draft(ex: Any, draft: Any, tracked_oids: set[int], engine_cid: int) -> bool:
    oid = int(getattr(ex, "ib_order_id", 0) or getattr(ex, "order_id", 0) or 0)
    if oid <= 0 or oid not in tracked_oids:
        return False
    if bool(getattr(ex, "client_known", True)):
        if int(getattr(ex, "client_id", -1)) != int(engine_cid):
            return False
    else:
        ref = str(getattr(ex, "order_ref", "") or "").strip()
        if not ref or ref not in {draft.id, getattr(draft, "idempotency_key", "")}:
            return False
    d_con = int(getattr(draft, "con_id", 0) or 0)
    e_con = int(getattr(ex, "con_id", 0) or 0)
    if d_con > 0 and e_con > 0 and d_con != e_con:
        return False
    return True


def clear_unsent_bracket_record(store: Any, draft_id: str) -> None:
    """0 字节发包失败（如 OrderSubmitForbidden）时单事务清空 drafts 括号列与 extra 预写腿号，保留 legs 拓扑。"""
    draft = store.get_draft(draft_id)
    if draft is None:
        return
    extra = dict(draft.extra or {})
    for k in ("bracket_ids", "child_order_ids", "bracket", "oca_group", "oca_pair"):
        extra.pop(k, None)
    now = store._now()
    with transaction(store.conn):
        store.conn.execute(
            """
            UPDATE drafts SET
                parent_order_id = NULL, parent_perm_id = NULL,
                take_profit_order_id = NULL, take_profit_perm_id = NULL,
                stop_loss_order_id = NULL, stop_loss_perm_id = NULL,
                extra_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (dumps(extra), now, draft_id),
        )


def mark_submit_reconcile_required(
    store: Any,
    draft_id: str,
    *,
    order_id: int,
    actor: str,
    channel: str,
    credential: dict[str, Any],
    error: str,
    broker: Any = None,
    reason: str = "transport_error",
    note: str = "",
    extra_fields: dict[str, Any] | None = None,
) -> None:
    """传输异常导致报单结果未决时，锁定为 SUBMITTED + reconcile_required 禁止清除单号重放。"""
    now_iso = store._now()
    base_seq = current_orders_snapshot_seq(broker)
    try:
        store.transition(draft_id, DraftState.SUBMITTED, note or f"reconcile {channel}", ib_order_id=int(order_id))
    except Exception:
        pass
    fresh = store.get_draft(draft_id)
    extra = dict((fresh.extra if fresh else {}) or {})
    extra["submitted_by"] = actor
    extra["submitted_channel"] = channel
    extra["submitted_at"] = str(credential.get("confirmed_at") or now_iso)
    extra["reconcile_required"] = True
    extra["reconcile_reason"] = str(reason or "transport_error")
    extra["reconcile_since"] = now_iso
    extra["reconcile_base_seq"] = base_seq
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
    broker: Any = None,
    expected_lmt: float | None = None,
    expected_stp: float | None = None,
    expected_qty: float | None = None,
    orig_lmt: float | None = None,
    orig_stp: float | None = None,
    orig_qty: float | None = None,
    role: str = "parent",
) -> None:
    """改单/撤单发送出现非守卫传输异常时按 (op, order_id) 分键持久化未决操作与目标条款。"""
    fresh = store.get_draft(draft_id)
    if fresh is None:
        return
    extra = dict(fresh.extra or {})
    ops = dict(extra.get("pending_ops_reconcile") or {})
    key = f"{str(op)}:{int(order_id)}"
    ops[key] = {
        "op": str(op),
        "order_id": int(order_id),
        "role": str(role or "parent"),
        "error": str(error),
        "ts": str(ts),
        "base_seq": current_orders_snapshot_seq(broker),
        "expected_lmt": expected_lmt,
        "expected_stp": expected_stp,
        "expected_qty": expected_qty,
        "orig_lmt": orig_lmt,
        "orig_stp": orig_stp,
        "orig_qty": orig_qty,
    }
    extra["pending_ops_reconcile"] = ops
    extra["pending_op_reconcile"] = True
    store.set_extra(draft_id, extra)


def get_pending_manual_ops(store: Any) -> dict[str, dict[str, Any]]:
    raw = store.get_meta(_PENDING_MANUAL_META_KEY, "") if hasattr(store, "get_meta") else ""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def has_pending_manual_op(store: Any, perm_id: int) -> bool:
    pid = int(perm_id or 0)
    if pid <= 0:
        return False
    return str(pid) in get_pending_manual_ops(store)


def record_pending_manual_op(
    store: Any,
    *,
    broker: Any = None,
    perm_id: int,
    con_id: int,
    bound_oid: int = 0,
    expected_lmt: float | None = None,
    expected_stp: float | None = None,
    expected_qty: float | None = None,
    orig_lmt: float | None = None,
    orig_stp: float | None = None,
    orig_qty: float | None = None,
    ts: str = "",
) -> None:
    """持久化 TWS 手动单未决改单操作，按 permId 阻止冲突重复签发直至对账结案。"""
    pid = int(perm_id or 0)
    if pid <= 0 or not hasattr(store, "set_meta"):
        return
    ops = get_pending_manual_ops(store)
    ops[str(pid)] = {
        "perm_id": pid,
        "con_id": int(con_id or 0),
        "bound_oid": int(bound_oid or 0),
        "base_seq": current_orders_snapshot_seq(broker),
        "ts": str(ts or store._now()),
        "expected_lmt": expected_lmt,
        "expected_stp": expected_stp,
        "expected_qty": expected_qty,
        "orig_lmt": orig_lmt,
        "orig_stp": orig_stp,
        "orig_qty": orig_qty,
    }
    store.set_meta(_PENDING_MANUAL_META_KEY, json.dumps(ops, ensure_ascii=False))


def _atomic_settle_draft(
    store: Any,
    all_drafts: list[Any],
    draft: Any,
    *,
    next_extra: dict[str, Any],
    next_state: DraftState | None,
    note: str,
    accepted: bool,
    audit_action: str,
) -> None:
    """单事务原子更新草稿状态、清理未决标记、处理关联源草稿并写审计；失败整体回滚。"""
    now = store._now()
    with transaction(store.conn):
        if next_state is not None and draft.state != next_state:
            store.conn.execute(
                "UPDATE drafts SET state = ?, extra_json = ?, updated_at = ? WHERE id = ? AND state = ?",
                (next_state.value, dumps(next_extra), now, draft.id, draft.state.value),
            )
            store.conn.execute(
                "INSERT INTO draft_transitions(draft_id, from_state, to_state, at, note) VALUES (?, ?, ?, ?, ?)",
                (draft.id, draft.state.value, next_state.value, now, note),
            )
        else:
            store.conn.execute(
                "UPDATE drafts SET extra_json = ?, updated_at = ? WHERE id = ?",
                (dumps(next_extra), now, draft.id),
            )
        for src in all_drafts:
            src_ex = dict(getattr(src, "extra", None) or {})
            if str(src_ex.get("frozen_by_reconcile_draft") or "") != str(draft.id):
                continue
            src_ex.pop("frozen_by_reconcile_draft", None)
            if accepted and src.state in {DraftState.DRAFT, DraftState.PENDING_CONFIRM}:
                store.conn.execute(
                    "UPDATE drafts SET state = ?, extra_json = ?, updated_at = ? WHERE id = ? AND state = ?",
                    (DraftState.VETOED.value, dumps(src_ex), now, src.id, src.state.value),
                )
                store.conn.execute(
                    "INSERT INTO draft_transitions(draft_id, from_state, to_state, at, note) VALUES (?, ?, ?, ?, ?)",
                    (src.id, src.state.value, DraftState.VETOED.value, now, f"superseded:{draft.id}"),
                )
            else:
                store.conn.execute(
                    "UPDATE drafts SET extra_json = ?, updated_at = ? WHERE id = ?",
                    (dumps(src_ex), now, src.id),
                )
        store.conn.execute(
            "INSERT INTO panel_audit(at, actor, action, detail, ip) VALUES (?, ?, ?, ?, ?)",
            (now, "system", audit_action, f"{draft.id}:{draft.ib_order_id or 0}", ""),
        )


def _strict_completed_and_execs(broker: Any, engine_cid: int) -> tuple[bool, set[int], set[int], bool, list[Any]]:
    completed_ok = True
    completed_eids: set[int] = set()
    completed_manual_perms: set[int] = set()
    inner = _unwrap_broker_inner(broker)
    if inner is not None and getattr(inner, "_completed_orders_snapshot", None) is not None:
        completed_ok = False
    elif callable(getattr(broker, "completed_orders_strict", None)):
        try:
            c_rows, c_err = broker.completed_orders_strict()
            if c_rows is None or c_err:
                completed_ok = False
            else:
                for o in c_rows:
                    cid = int(getattr(o, "client_id", 0) or 0)
                    oid = int(getattr(o, "ib_order_id", 0) or 0)
                    pid = int(getattr(o, "perm_id", 0) or 0)
                    if cid == engine_cid and oid > 0:
                        completed_eids.add(oid)
                    elif cid == 0 and pid > 0:
                        completed_manual_perms.add(pid)
        except Exception:
            completed_ok = False
    elif callable(getattr(broker, "completed_orders", None)):
        try:
            for o in broker.completed_orders() or []:
                cid = int(getattr(o, "client_id", 0) or 0)
                oid = int(getattr(o, "ib_order_id", 0) or 0)
                pid = int(getattr(o, "perm_id", 0) or 0)
                if cid == engine_cid and oid > 0:
                    completed_eids.add(oid)
                elif cid == 0 and pid > 0:
                    completed_manual_perms.add(pid)
        except Exception:
            completed_ok = False

    execs_ok = True
    exec_rows: list[Any] = []
    if callable(getattr(broker, "executions", None)):
        try:
            exec_rows = list(broker.executions() or [])
        except Exception:
            execs_ok = False
    return completed_ok, completed_eids, completed_manual_perms, execs_ok, exec_rows


def reconcile_pending_drafts(
    store: Any,
    broker: Any,
    *,
    engine_client_id: int,
    now_utc: datetime | None = None,
    grace_sec: float = DEFAULT_RECONCILE_GRACE_SEC,
) -> int:
    """凭权威快照代次、宽限期与严格归属证据自动收敛未决草稿、改撤操作与手动单改单。"""
    all_drafts = list(store.list_drafts() or [])
    candidates = [
        d for d in all_drafts
        if bool(
            (d.extra or {}).get("reconcile_required")
            or (d.extra or {}).get("pending_ops_reconcile")
            or (d.extra or {}).get("pending_op_reconcile")
        )
    ]
    manual_ops = get_pending_manual_ops(store)
    if not candidates and not manual_ops:
        return 0

    live_orders, err = book_orders_strict(broker)
    if live_orders is None or err:
        return 0

    cid = int(engine_client_id)
    cur_seq = current_orders_snapshot_seq(broker)
    now_dt = _store_now_dt(store, now_utc)
    completed_ok, completed_eids, completed_manual_perms, execs_ok, exec_rows = _strict_completed_and_execs(broker, cid)

    live_by_oid: dict[int, Any] = {}
    live_active_oids: set[int] = set()
    live_all_eids: set[int] = set()
    live_manual_by_perm: dict[int, Any] = {}
    for o in live_orders:
        ocid = int(getattr(o, "client_id", 0) or 0)
        oid = int(getattr(o, "ib_order_id", 0) or 0)
        pid = int(getattr(o, "perm_id", 0) or 0)
        st = str(getattr(o, "status", "") or "").strip().lower()
        if ocid == cid and oid > 0:
            live_all_eids.add(oid)
            if st not in DONE_ORDER_STATUS:
                live_by_oid[oid] = o
                live_active_oids.add(oid)
        elif ocid == 0 and pid > 0 and st not in DONE_ORDER_STATUS:
            live_manual_by_perm[pid] = o

    need_refresh = False
    settled = 0

    for draft in candidates:
        extra = dict(draft.extra or {})
        # 1) 逐笔核验 pending_ops_reconcile（改单/撤单传输异常）
        raw_ops = extra.get("pending_ops_reconcile")
        if isinstance(raw_ops, dict) and raw_ops:
            kept_ops: dict[str, Any] = {}
            resolved_notes: list[str] = []
            for k, op_rec in raw_ops.items():
                if not isinstance(op_rec, dict):
                    continue
                op_name = str(op_rec.get("op") or "")
                oid = int(op_rec.get("order_id") or 0)
                base_seq = int(op_rec.get("base_seq") or 0)
                seq_ok = cur_seq > base_seq
                op_ts = _parse_iso(op_rec.get("ts"))
                age_ok = op_ts is not None and (now_dt - op_ts).total_seconds() >= float(grace_sec)
                if not seq_ok:
                    need_refresh = True
                live_match = live_by_oid.get(oid)
                if op_name == "cancel":
                    if live_match is None and seq_ok and completed_ok:
                        resolved_notes.append(f"reconciled_cancel_applied:{oid}")
                    elif live_match is not None and seq_ok and age_ok:
                        resolved_notes.append(f"reconciled_cancel_unapplied:{oid}")
                    else:
                        kept_ops[k] = op_rec
                elif op_name == "amend":
                    if live_match is not None and seq_ok and _live_matches_expected(live_match, op_rec):
                        from ibkr_engine.trading.bracket import role_of_order_id

                        op_role = str(op_rec.get("role") or "").strip().lower()
                        if not op_role:
                            resolved_r = role_of_order_id(store.conn, draft, oid) if hasattr(store, "conn") else ""
                            if resolved_r:
                                op_role = resolved_r
                            elif int(getattr(draft, "ib_order_id", 0) or 0) == oid and not (extra.get("bracket") or extra.get("oca_pair")):
                                op_role = "parent"
                            else:
                                kept_ops[k] = op_rec
                                continue
                        exp_q = op_rec.get("expected_qty")
                        exp_l = op_rec.get("expected_lmt")
                        exp_s = op_rec.get("expected_stp")
                        mult = float(extra.get("multiplier") or (100 if str(extra.get("sec_type") or "STK").upper() == "OPT" else 1))
                        if op_role == "parent":
                            if exp_l is not None:
                                extra["amended_limit"] = float(exp_l)
                            if exp_s is not None:
                                extra["stop_price"] = float(exp_s)
                            if exp_q is not None and float(exp_q) > 0 and hasattr(store, "set_draft_qty"):
                                px_u = float(exp_l or getattr(draft, "limit_price", 0) or 0)
                                store.set_draft_qty(draft.id, float(exp_q), abs(float(exp_q)) * px_u * mult)
                        else:
                            want_r = "stop" if op_role == "stop_loss" else op_role
                            if isinstance(extra.get("legs"), list):
                                next_legs = []
                                for it in extra["legs"]:
                                    cp = dict(it) if isinstance(it, dict) else it
                                    if isinstance(cp, dict) and cp.get("role") in {want_r, op_role}:
                                        if exp_l is not None:
                                            cp["limit_price"] = float(exp_l)
                                        if exp_s is not None:
                                            cp["stop_price"] = float(exp_s)
                                        if exp_q is not None and float(exp_q) > 0:
                                            cp["qty"] = float(exp_q)
                                        px_l = float(cp.get("limit_price") or cp.get("stop_price") or 0)
                                        if px_l > 0 and float(cp.get("qty") or 0) > 0:
                                            cp["notional_usd"] = abs(float(cp["qty"])) * px_l * mult
                                    next_legs.append(cp)
                                extra["legs"] = next_legs
                        resolved_notes.append(f"reconciled_amend_applied:{oid}")
                    elif live_match is None and seq_ok and completed_ok:
                        resolved_notes.append(f"reconciled_amend_terminal:{oid}")
                    elif live_match is not None and seq_ok and age_ok:
                        if str(op_rec.get("error") or "").startswith("qty_mismatch:"):
                            from ibkr_engine.trading.bracket import role_of_order_id

                            op_role = str(op_rec.get("role") or "").strip().lower()
                            if not op_role:
                                op_role = role_of_order_id(store.conn, draft, oid) if hasattr(store, "conn") else ""
                            live_q = float(getattr(live_match, "qty", 0) or 0)
                            mult = float(extra.get("multiplier") or (100 if str(extra.get("sec_type") or "STK").upper() == "OPT" else 1))
                            if op_role == "parent" and live_q > 0 and hasattr(store, "set_draft_qty"):
                                px_u = float(getattr(live_match, "limit_price", 0) or getattr(draft, "limit_price", 0) or 0)
                                store.set_draft_qty(draft.id, live_q, abs(live_q) * px_u * mult)
                            elif op_role and live_q > 0 and isinstance(extra.get("legs"), list):
                                want_r = "stop" if op_role == "stop_loss" else op_role
                                next_legs = []
                                for it in extra["legs"]:
                                    cp = dict(it) if isinstance(it, dict) else it
                                    if isinstance(cp, dict) and cp.get("role") in {want_r, op_role}:
                                        cp["qty"] = live_q
                                        px_l = float(getattr(live_match, "limit_price", 0) or cp.get("limit_price") or cp.get("stop_price") or 0)
                                        if px_l > 0:
                                            cp["notional_usd"] = abs(live_q) * px_l * mult
                                    next_legs.append(cp)
                                extra["legs"] = next_legs
                            resolved_notes.append(f"reconciled_amend_qty_converged:{oid}")
                        else:
                            resolved_notes.append(f"reconciled_amend_unapplied:{oid}")
                    else:
                        kept_ops[k] = op_rec
                else:
                    if seq_ok and age_ok:
                        resolved_notes.append(f"reconciled_op:{oid}")
                    else:
                        kept_ops[k] = op_rec
            if resolved_notes:
                if kept_ops:
                    extra["pending_ops_reconcile"] = kept_ops
                else:
                    extra.pop("pending_ops_reconcile", None)
                    extra.pop("pending_op_reconcile", None)
                store.set_extra(draft.id, extra)
                if hasattr(store, "audit"):
                    store.audit("system", "reconciled_pending_op", detail=f"{draft.id}:{','.join(resolved_notes)}")
                settled += 1

        # 2) 核验报单未决 reconcile_required
        if not extra.get("reconcile_required"):
            continue
        reason = str(
            extra.get("reconcile_reason")
            or ("partial_sent" if (extra.get("bracket_partial_sent") or extra.get("oca_partial_sent")) else "transport_error")
        )
        base_seq = int(extra.get("reconcile_base_seq") or 0)
        since_dt = _parse_iso(extra.get("reconcile_since") or extra.get("submitted_at") or getattr(draft, "updated_at", ""))
        seq_ok = cur_seq > base_seq
        age_ok = since_dt is not None and (now_dt - since_dt).total_seconds() >= float(grace_sec)
        if not seq_ok or not completed_ok:
            need_refresh = True

        tracked = _draft_ids_from_extra(draft)
        in_live_active = bool(tracked & live_active_oids)
        in_live_any = bool(tracked & live_all_eids)
        in_completed = completed_ok and bool(tracked & completed_eids)
        in_execs = execs_ok and any(_execution_belongs_to_draft(ex, draft, tracked, cid) for ex in exec_rows)
        seen_on_broker = in_live_any or in_completed or in_execs or draft.state == DraftState.FILLED

        if reason == "partial_sent":
            if in_live_active:
                continue
            if not (seq_ok and completed_ok and execs_ok and (seen_on_broker or age_ok)):
                continue
            if not seen_on_broker and extra.get("order_cmd"):
                continue
            next_extra = dict(extra)
            for k in ("reconcile_required", "reconcile_reason", "reconcile_since", "reconcile_base_seq", "submit_transport_error"):
                next_extra.pop(k, None)
            if seen_on_broker:
                _atomic_settle_draft(store, all_drafts, draft, next_extra=next_extra, next_state=None, note="reconciled_partial_done", accepted=True, audit_action="reconciled_live")
            else:
                next_extra["reconciled_absent"] = True
                target_st = DraftState.CANCELLED if draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL} else None
                _atomic_settle_draft(store, all_drafts, draft, next_extra=next_extra, next_state=target_st, note="reconciled_absent", accepted=False, audit_action="reconciled_absent")
            settled += 1
            continue

        if seen_on_broker:
            next_extra = dict(extra)
            for k in ("reconcile_required", "reconcile_reason", "reconcile_since", "reconcile_base_seq", "submit_transport_error"):
                next_extra.pop(k, None)
            _atomic_settle_draft(store, all_drafts, draft, next_extra=next_extra, next_state=None, note="reconciled_live", accepted=True, audit_action="reconciled_live")
            settled += 1
            continue

        # 阴性缺席判定必须同时满足：完成/成交可读 + 发单后新权威快照完成 + 超过宽限期
        # 经下单程序发的不在这里判「没发」：只有它那份账说了才算（见 trading/handover.py）
        if completed_ok and execs_ok and seq_ok and age_ok and not extra.get("order_cmd"):
            next_extra = dict(extra)
            for k in ("reconcile_required", "reconcile_reason", "reconcile_since", "reconcile_base_seq", "submit_transport_error"):
                next_extra.pop(k, None)
            next_extra["reconciled_absent"] = True
            target_st = DraftState.CANCELLED if draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL} else None
            _atomic_settle_draft(store, all_drafts, draft, next_extra=next_extra, next_state=target_st, note="reconciled_absent", accepted=False, audit_action="reconciled_absent")
            settled += 1

    # 3) 核验 TWS 手动单未决改单 pending_manual_ops_json
    if manual_ops:
        kept_manual: dict[str, Any] = {}
        manual_changed = False
        for pid_str, rec in manual_ops.items():
            pid = int(rec.get("perm_id") or 0)
            want_con = int(rec.get("con_id") or 0)
            base_seq = int(rec.get("base_seq") or 0)
            seq_ok = cur_seq > base_seq
            op_ts = _parse_iso(rec.get("ts"))
            age_ok = op_ts is not None and (now_dt - op_ts).total_seconds() >= float(grace_sec)
            if not seq_ok:
                need_refresh = True
            live_m = live_manual_by_perm.get(pid)
            if live_m is not None and (want_con <= 0 or int(getattr(live_m, "con_id", 0) or 0) == want_con):
                if _live_matches_expected(live_m, rec):
                    manual_changed = True
                    settled += 1
                    if hasattr(store, "audit"):
                        store.audit("system", "reconciled_manual_amend_applied", detail=f"perm:{pid}")
                    continue
                if seq_ok and age_ok:
                    manual_changed = True
                    settled += 1
                    if hasattr(store, "audit"):
                        store.audit("system", "reconciled_manual_amend_unapplied", detail=f"perm:{pid}")
                    continue
                kept_manual[pid_str] = rec
            elif live_m is None and seq_ok and (completed_ok or pid in completed_manual_perms):
                manual_changed = True
                settled += 1
                if hasattr(store, "audit"):
                    store.audit("system", "reconciled_manual_amend_terminal", detail=f"perm:{pid}")
            else:
                kept_manual[pid_str] = rec
        if manual_changed and hasattr(store, "set_meta"):
            store.set_meta(_PENDING_MANUAL_META_KEY, json.dumps(kept_manual, ensure_ascii=False) if kept_manual else "")

    if need_refresh:
        for meth in ("request_open_orders", "request_completed_orders"):
            fn = getattr(broker, meth, None)
            if callable(fn):
                try:
                    fn(force=True)
                except Exception:
                    pass
    return settled
