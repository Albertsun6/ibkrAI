"""订单变更追溯存储与聚合查询（回调差分记录、改单计数、4 源时间线与历史归档）。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

log = logging.getLogger("ibkr_engine")

TRACKED_FIELDS: tuple[str, ...] = (
    "status",
    "qty",
    "filled",
    "limit_price",
    "aux_price",
    "order_type",
    "tif",
    "oca_group",
)
AMEND_FIELDS: frozenset[str] = frozenset({"qty", "limit_price", "aux_price", "order_type", "tif", "oca_group"})
FIELD_LABELS_ZH: dict[str, str] = {
    "status": "状态",
    "qty": "数量",
    "filled": "已成",
    "limit_price": "限价",
    "aux_price": "触发价",
    "order_type": "类型",
    "tif": "有效期",
    "oca_group": "OCA组",
}
SOURCE_LABELS_ZH: dict[str, str] = {
    "engine_amend": "引擎改单",
    "engine_cancel": "引擎撤单",
    "engine_submit": "引擎提交",
    "external_tws": "外部 (TWS/App)",
    "ib_callback": "IB 回报",
    "ib_snapshot": "IB 快照",
}
_TERMINAL_STATUSES = {"Filled", "Cancelled", "ApiCancelled", "Inactive"}
_DIRECT_TICKET_SOURCES = frozenset({"ticket", "voice_ticket", "ai_preview", "panel"})


def _fmt_val(field: str, val: Any) -> str:
    if val is None or val == "":
        return ""
    if field in {"qty", "filled", "limit_price", "aux_price"}:
        try:
            num = float(val)
        except (TypeError, ValueError):
            return str(val)
        if field in {"qty", "filled"} and abs(num - round(num)) < 1e-6:
            return str(int(round(num)))
        return f"{num:.4f}".rstrip("0").rstrip(".") or "0"
    return str(val)


def _same_val(field: str, a: Any, b: Any) -> bool:
    if field in {"qty", "filled", "limit_price", "aux_price"}:
        fa = None if a in (None, "") else float(a)
        fb = None if b in (None, "") else float(b)
        if fa is None and fb is None:
            return True
        if fa is None or fb is None:
            return False
        return abs(fa - fb) < 1e-6
    return str(a or "").strip() == str(b or "").strip()


def snapshot_order_fields(order: Any) -> dict[str, Any]:
    return {
        "symbol": str(getattr(order, "symbol", "") or ""),
        "side": str(getattr(order, "side", "") or ""),
        "status": str(getattr(order, "status", "") or ""),
        "qty": float(getattr(order, "qty", 0) or 0),
        "filled": float(getattr(order, "filled", 0) or 0),
        "limit_price": getattr(order, "limit_price", None),
        "aux_price": getattr(order, "aux_price", None),
        "order_type": str(getattr(order, "order_type", "") or ""),
        "tif": str(getattr(order, "tif", "") or ""),
        "oca_group": str(getattr(order, "oca_group", "") or ""),
        "parent_id": int(getattr(order, "parent_id", 0) or 0),
        "sec_type": str(getattr(order, "sec_type", "STK") or "STK"),
        "expiry": str(getattr(order, "expiry", "") or ""),
        "strike": float(getattr(order, "strike", 0) or 0),
        "right": str(getattr(order, "right", "") or ""),
        "avg_fill_price": getattr(order, "avg_fill_price", None),
        "last_fill_price": getattr(order, "last_fill_price", None),
        "why_held": str(getattr(order, "why_held", "") or ""),
        "outside_rth": bool(getattr(order, "outside_rth", False)),
        "conditions_summary": str(getattr(order, "conditions_summary", "") or ""),
        "completed_time": str(getattr(order, "completed_time", "") or ""),
        "completed_status": str(getattr(order, "completed_status", "") or ""),
        "reject_reason": str(getattr(order, "reject_reason", "") or ""),
    }


def _contract_desc(order: Any) -> str:
    sym = str(getattr(order, "symbol", "") or "").upper()
    sec = str(getattr(order, "sec_type", "") or "STK").upper()
    if sec == "OPT":
        exp = str(getattr(order, "expiry", "") or "").replace("-", "")
        st = float(getattr(order, "strike", 0) or 0)
        rt = str(getattr(order, "right", "") or "").upper()[:1]
        st_str = f"{st:g}" if st > 0 else ""
        return f"{sym} {exp} {st_str}{rt}".strip()
    return sym


def _lookup_draft_id(conn: Any, order: Any) -> str:
    ref = str(getattr(order, "order_ref", "") or "").strip()
    if ref:
        row = conn.execute("SELECT id FROM drafts WHERE id = ? LIMIT 1", (ref,)).fetchone()
        if row is not None:
            return str(row["id"])
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    perm_id = int(getattr(order, "perm_id", 0) or 0)
    if perm_id > 0:
        row = conn.execute(
            "SELECT id FROM drafts WHERE parent_perm_id=? OR take_profit_perm_id=? OR stop_loss_perm_id=? LIMIT 1",
            (perm_id, perm_id, perm_id),
        ).fetchone()
        if row is not None:
            return str(row["id"])
    if oid > 0:
        row = conn.execute(
            "SELECT id FROM drafts WHERE ib_order_id=? OR parent_order_id=? OR take_profit_order_id=? OR stop_loss_order_id=? "
            "ORDER BY updated_at DESC LIMIT 1",
            (oid, oid, oid, oid),
        ).fetchone()
        if row is not None:
            return str(row["id"])
    return ""


def _attribute_source(conn: Any, order: Any, engine_client_id: int, at_iso: str) -> str:
    cid = int(getattr(order, "client_id", 0) or 0)
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    if int(engine_client_id) >= 0 and cid != int(engine_client_id):
        return "external_tws"
    if oid > 0:
        try:
            cutoff = (datetime.fromisoformat(at_iso) - timedelta(seconds=12)).isoformat()
        except ValueError:
            cutoff = ""
        row = conn.execute(
            "SELECT action FROM submit_log WHERE ib_order_id=? AND at>=? ORDER BY id DESC LIMIT 1",
            (oid, cutoff),
        ).fetchone()
        if row is not None:
            act = str(row["action"] or "").lower()
            if act == "amend":
                return "engine_amend"
            if act in {"cancel", "global_cancel"}:
                return "engine_cancel"
            if act in {"submit", "submit_bracket", "submit_oca"}:
                return "engine_submit"
    return "ib_callback"


def _last_db_snapshot(conn: Any, perm_id: int, client_id: int, ib_order_id: int) -> dict[str, Any] | None:
    if perm_id > 0:
        row = conn.execute(
            "SELECT detail_json FROM order_change_log WHERE perm_id=? AND detail_json != '{}' ORDER BY id DESC LIMIT 1",
            (perm_id,),
        ).fetchone()
    elif ib_order_id > 0:
        row = conn.execute(
            "SELECT detail_json FROM order_change_log WHERE client_id=? AND ib_order_id=? AND detail_json != '{}' ORDER BY id DESC LIMIT 1",
            (client_id, ib_order_id),
        ).fetchone()
    else:
        row = None
    if row is None:
        return None
    try:
        parsed = json.loads(row["detail_json"] or "{}")
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _insert_change(
    conn: Any,
    *,
    at_iso: str,
    perm_id: int,
    client_id: int,
    ib_order_id: int,
    draft_id: str,
    symbol: str,
    contract_desc: str,
    event_type: str,
    source: str,
    field: str,
    old_value: str,
    new_value: str,
    detail_json: str,
) -> None:
    conn.execute(
        "INSERT INTO order_change_log "
        "(at, perm_id, client_id, ib_order_id, draft_id, symbol, contract_desc, event_type, source, field, old_value, new_value, detail_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            at_iso,
            perm_id,
            client_id,
            ib_order_id,
            draft_id,
            symbol,
            contract_desc,
            event_type,
            source,
            field,
            old_value,
            new_value,
            detail_json,
        ),
    )


def record_order_delta(
    conn: Any,
    *,
    prev: Any,
    merged: Any,
    engine_client_id: int,
    from_status: bool = False,
    at_iso: str = "",
) -> int:
    """对比回调前后的委托快照，写入 order_change_log 并返回新增记录条数。"""
    if conn is None or merged is None:
        return 0
    perm_id = int(getattr(merged, "perm_id", 0) or 0)
    client_id = int(getattr(merged, "client_id", 0) or 0)
    ib_order_id = int(getattr(merged, "ib_order_id", 0) or 0)
    symbol = str(getattr(merged, "symbol", "") or "").upper()
    if perm_id <= 0 and ib_order_id <= 0:
        return 0
    if not symbol and prev is None:
        return 0

    now_iso = at_iso or datetime.now(timezone.utc).isoformat()
    snap = snapshot_order_fields(merged)
    detail_json = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
    draft_id = _lookup_draft_id(conn, merged)
    cdesc = _contract_desc(merged)
    source = _attribute_source(conn, merged, engine_client_id, now_iso)
    inserted = 0

    if prev is None:
        last_snap = _last_db_snapshot(conn, perm_id, client_id, ib_order_id)
        if last_snap is None:
            _insert_change(
                conn,
                at_iso=now_iso,
                perm_id=perm_id,
                client_id=client_id,
                ib_order_id=ib_order_id,
                draft_id=draft_id,
                symbol=symbol,
                contract_desc=cdesc,
                event_type="observed",
                source=source,
                field="status",
                old_value="",
                new_value=str(snap["status"]),
                detail_json=detail_json,
            )
            conn.commit()
            return 1
        prev_fields = last_snap
    else:
        prev_fields = snapshot_order_fields(prev)

    for field in TRACKED_FIELDS:
        if from_status and field in {"limit_price", "aux_price", "order_type", "tif", "oca_group"}:
            continue
        old_raw = prev_fields.get(field)
        new_raw = snap.get(field)
        if _same_val(field, old_raw, new_raw):
            continue
        # 首次 openOrder 补齐空 order_type/tif 时仅作元信息补全，不算改单
        if prev is not None and not getattr(prev, "symbol", "") and field in {"qty", "order_type", "tif", "oca_group"} and not old_raw:
            continue
        ev_type = "amended" if field in AMEND_FIELDS else "status_change"
        _insert_change(
            conn,
            at_iso=now_iso,
            perm_id=perm_id,
            client_id=client_id,
            ib_order_id=ib_order_id,
            draft_id=draft_id,
            symbol=symbol,
            contract_desc=cdesc,
            event_type=ev_type,
            source=source,
            field=field,
            old_value=_fmt_val(field, old_raw),
            new_value=_fmt_val(field, new_raw),
            detail_json=detail_json,
        )
        inserted += 1

    if inserted:
        conn.commit()
    return inserted


def record_orders_vanished(
    conn: Any,
    *,
    vanished: list[Any],
    engine_client_id: int,
    at_iso: str = "",
) -> int:
    if conn is None or not vanished:
        return 0
    now_iso = at_iso or datetime.now(timezone.utc).isoformat()
    inserted = 0
    for rec in vanished:
        perm_id = int(getattr(rec, "perm_id", 0) or 0)
        client_id = int(getattr(rec, "client_id", 0) or 0)
        ib_order_id = int(getattr(rec, "ib_order_id", 0) or 0)
        symbol = str(getattr(rec, "symbol", "") or "").upper()
        if not symbol or (perm_id <= 0 and ib_order_id <= 0):
            continue
        row = conn.execute(
            "SELECT event_type FROM order_change_log WHERE perm_id=? AND ib_order_id=? ORDER BY id DESC LIMIT 1",
            (perm_id, ib_order_id),
        ).fetchone()
        if row is not None and str(row["event_type"]) == "snapshot_vanished":
            continue
        snap = snapshot_order_fields(rec)
        _insert_change(
            conn,
            at_iso=now_iso,
            perm_id=perm_id,
            client_id=client_id,
            ib_order_id=ib_order_id,
            draft_id=_lookup_draft_id(conn, rec),
            symbol=symbol,
            contract_desc=_contract_desc(rec),
            event_type="snapshot_vanished",
            source="ib_snapshot",
            field="status",
            old_value=str(getattr(rec, "status", "") or ""),
            new_value="已离开活动委托列表",
            detail_json=json.dumps(snap, ensure_ascii=False, separators=(",", ":")),
        )
        inserted += 1
    if inserted:
        conn.commit()
    return inserted


def record_completed_order(
    conn: Any,
    *,
    order: Any,
    engine_client_id: int,
    at_iso: str = "",
) -> int:
    """将 IB reqCompletedOrders 回调的终态委托写入变更日志（按 permId 去重，避免重复写入）。"""
    if conn is None or order is None:
        return 0
    perm_id = int(getattr(order, "perm_id", 0) or 0)
    client_id = int(getattr(order, "client_id", 0) or 0)
    ib_order_id = int(getattr(order, "ib_order_id", 0) or 0)
    symbol = str(getattr(order, "symbol", "") or "").upper()
    if not symbol or (perm_id <= 0 and ib_order_id <= 0):
        return 0
    snap = snapshot_order_fields(order)
    final_st = str(snap.get("status") or snap.get("completed_status") or "Completed")
    if perm_id > 0:
        last_row = conn.execute(
            "SELECT event_type, new_value FROM order_change_log WHERE perm_id=? ORDER BY id DESC LIMIT 1",
            (perm_id,),
        ).fetchone()
    else:
        last_row = conn.execute(
            "SELECT event_type, new_value FROM order_change_log WHERE client_id=? AND ib_order_id=? ORDER BY id DESC LIMIT 1",
            (client_id, ib_order_id),
        ).fetchone()
    if last_row is not None and str(last_row["new_value"] or "") == final_st and str(last_row["event_type"] or "") in {"completed", "status_change", "observed"}:
        return 0
    now_iso = at_iso or str(getattr(order, "completed_time", "") or "") or datetime.now(timezone.utc).isoformat()
    src = "external_tws" if int(engine_client_id) >= 0 and client_id != int(engine_client_id) else "ib_callback"
    _insert_change(
        conn,
        at_iso=now_iso,
        perm_id=perm_id,
        client_id=client_id,
        ib_order_id=ib_order_id,
        draft_id=_lookup_draft_id(conn, order),
        symbol=symbol,
        contract_desc=_contract_desc(order),
        event_type="completed",
        source=src,
        field="status",
        old_value="",
        new_value=final_st,
        detail_json=json.dumps(snap, ensure_ascii=False, separators=(",", ":")),
    )
    conn.commit()
    return 1


def handle_broker_order_event(
    store: Any,
    engine_client_id: int,
    kind: str,
    arg1: Any,
    arg2: Any = None,
    from_status: bool = False,
    at_iso: str = "",
) -> None:
    if store is None or getattr(store, "conn", None) is None:
        return
    try:
        if kind == "delta":
            record_order_delta(
                store.conn,
                prev=arg1,
                merged=arg2,
                engine_client_id=engine_client_id,
                from_status=bool(from_status),
                at_iso=at_iso,
            )
        elif kind == "vanished":
            record_orders_vanished(
                store.conn,
                vanished=list(arg1 or []),
                engine_client_id=engine_client_id,
                at_iso=at_iso,
            )
        elif kind == "completed":
            record_completed_order(
                store.conn,
                order=arg2,
                engine_client_id=engine_client_id,
                at_iso=at_iso,
            )
    except Exception:
        log.exception("记录委托变更历史失败 kind=%s", kind)


def amend_counts_by_order(conn: Any) -> tuple[dict[int, int], dict[int, int]]:
    """一次查询统计所有活动订单的改单次数（含 IB 回调改单和面板改单提交）。"""
    by_perm: dict[int, int] = {}
    by_oid: dict[int, int] = {}
    if conn is None:
        return by_perm, by_oid
    for row in conn.execute(
        "SELECT perm_id, ib_order_id, COUNT(*) AS cnt FROM order_change_log "
        "WHERE event_type = 'amended' GROUP BY perm_id, ib_order_id"
    ):
        pid = int(row["perm_id"] or 0)
        oid = int(row["ib_order_id"] or 0)
        cnt = int(row["cnt"] or 0)
        if pid > 0:
            by_perm[pid] = by_perm.get(pid, 0) + cnt
        if oid > 0:
            by_oid[oid] = by_oid.get(oid, 0) + cnt
    for row in conn.execute(
        "SELECT ib_order_id, COUNT(*) AS cnt FROM submit_log "
        "WHERE action = 'amend' AND ib_order_id IS NOT NULL AND ib_order_id > 0 GROUP BY ib_order_id"
    ):
        oid = int(row["ib_order_id"] or 0)
        cnt = int(row["cnt"] or 0)
        if oid > 0 and oid not in by_oid:
            by_oid[oid] = cnt
    return by_perm, by_oid


def query_order_history(
    conn: Any,
    *,
    perm_id: int = 0,
    ib_order_id: int = 0,
    draft_id: str = "",
    symbol: str = "",
    limit: int = 200,
) -> dict[str, Any]:
    """合并 order_change_log + draft_transitions + submit_log + observed_executions 返回时间线。"""
    if conn is None:
        return {"ok": True, "timeline": [], "summary": {}}
    pid = int(perm_id or 0)
    oid = int(ib_order_id or 0)
    did = str(draft_id or "").strip()
    sym = str(symbol or "").strip().upper()

    if not did and (pid > 0 or oid > 0):
        clauses = []
        args: list[Any] = []
        if pid > 0:
            clauses.append("parent_perm_id=? OR take_profit_perm_id=? OR stop_loss_perm_id=?")
            args.extend([pid, pid, pid])
        if oid > 0:
            clauses.append("ib_order_id=? OR parent_order_id=? OR take_profit_order_id=? OR stop_loss_order_id=?")
            args.extend([oid, oid, oid, oid])
        if clauses:
            drow = conn.execute(
                f"SELECT id, ib_order_id, parent_perm_id FROM drafts WHERE {' OR '.join(clauses)} ORDER BY updated_at DESC LIMIT 1",
                tuple(args),
            ).fetchone()
            if drow is not None:
                did = str(drow["id"])
                if oid <= 0 and drow["ib_order_id"]:
                    oid = int(drow["ib_order_id"] or 0)
    elif did and oid <= 0:
        drow = conn.execute("SELECT ib_order_id, parent_perm_id FROM drafts WHERE id=? LIMIT 1", (did,)).fetchone()
        if drow is not None:
            oid = int(drow["ib_order_id"] or 0)
            if pid <= 0 and drow["parent_perm_id"]:
                pid = int(drow["parent_perm_id"] or 0)

    timeline: list[dict[str, Any]] = []

    if did:
        for row in conn.execute(
            "SELECT at, from_state, to_state, note FROM draft_transitions WHERE draft_id=? ORDER BY id ASC",
            (did,),
        ):
            frm = str(row["from_state"] or "")
            to = str(row["to_state"] or "")
            timeline.append(
                {
                    "at": str(row["at"] or ""),
                    "category": "草稿状态",
                    "source": "draft_transition",
                    "source_zh": "引擎草稿",
                    "event": f"{frm + ' -> ' if frm else ''}{to}",
                    "field": "draft_state",
                    "old_value": frm,
                    "new_value": to,
                    "detail": str(row["note"] or ""),
                }
            )

    sub_clauses = []
    sub_args: list[Any] = []
    if did:
        sub_clauses.append("draft_id=?")
        sub_args.append(did)
    if oid > 0:
        sub_clauses.append("ib_order_id=?")
        sub_args.append(oid)
    if sub_clauses:
        for row in conn.execute(
            f"SELECT at, actor, channel, action, params_json, status, detail FROM submit_log WHERE {' OR '.join(sub_clauses)} ORDER BY id ASC",
            tuple(sub_args),
        ):
            timeline.append(
                {
                    "at": str(row["at"] or ""),
                    "category": "操作指令",
                    "source": "submit_log",
                    "source_zh": f"{row['actor'] or 'panel'} ({row['channel'] or ''})",
                    "event": f"{row['action']} · {row['status']}",
                    "field": str(row["action"] or ""),
                    "old_value": "",
                    "new_value": str(row["params_json"] or ""),
                    "detail": str(row["detail"] or ""),
                }
            )

    ocl_clauses = []
    ocl_args: list[Any] = []
    if pid > 0:
        ocl_clauses.append("perm_id=?")
        ocl_args.append(pid)
    if oid > 0:
        ocl_clauses.append("ib_order_id=?")
        ocl_args.append(oid)
    if did:
        ocl_clauses.append("draft_id=?")
        ocl_args.append(did)
    if not ocl_clauses and sym:
        ocl_clauses.append("symbol=?")
        ocl_args.append(sym)
    if ocl_clauses:
        for row in conn.execute(
            f"SELECT at, perm_id, ib_order_id, symbol, contract_desc, event_type, source, field, old_value, new_value "
            f"FROM order_change_log WHERE {' OR '.join(ocl_clauses)} ORDER BY id ASC LIMIT ?",
            tuple(ocl_args + [limit]),
        ):
            fld = str(row["field"] or "")
            label = FIELD_LABELS_ZH.get(fld, fld or row["event_type"])
            old_v = str(row["old_value"] or "")
            new_v = str(row["new_value"] or "")
            src = str(row["source"] or "ib_callback")
            ev_txt = f"{label}: {old_v} -> {new_v}" if old_v else f"{label}: {new_v}"
            if row["event_type"] == "observed":
                ev_txt = f"捕获委托 · {new_v or 'Observed'}"
            elif row["event_type"] == "snapshot_vanished":
                ev_txt = f"离开活动队列（原状态 {old_v or '--'}）"
            timeline.append(
                {
                    "at": str(row["at"] or ""),
                    "category": "委托变动",
                    "source": src,
                    "source_zh": SOURCE_LABELS_ZH.get(src, src),
                    "event": ev_txt,
                    "event_type": str(row["event_type"] or ""),
                    "field": fld,
                    "old_value": old_v,
                    "new_value": new_v,
                    "detail": str(row["contract_desc"] or row["symbol"] or ""),
                }
            )

    ex_clauses = []
    ex_args: list[Any] = []
    if pid > 0:
        ex_clauses.append("perm_id=?")
        ex_args.append(pid)
    if oid > 0:
        ex_clauses.append("ib_order_id=?")
        ex_args.append(oid)
    if did:
        ex_clauses.append("draft_id=?")
        ex_args.append(did)
    if ex_clauses:
        for row in conn.execute(
            f"SELECT exec_id, side, qty, price, exec_time, at, exchange, commission, realized_pnl "
            f"FROM observed_executions WHERE {' OR '.join(ex_clauses)} ORDER BY COALESCE(NULLIF(exec_time,''), at) ASC",
            tuple(ex_args),
        ):
            ts = str(row["exec_time"] or row["at"] or "")
            px = float(row["price"] or 0)
            q = float(row["qty"] or 0)
            timeline.append(
                {
                    "at": ts,
                    "category": "成交回报",
                    "source": "execution",
                    "source_zh": "IB 成交",
                    "event": f"成交 {row['side']} {q:g} @ {px:.4f}".rstrip("0").rstrip("."),
                    "field": "fill",
                    "old_value": "",
                    "new_value": f"{q:g} @ {px:.4f}",
                    "detail": f"execId {row['exec_id']} · {row['exchange'] or ''}",
                }
            )

    timeline.sort(key=lambda item: str(item.get("at") or ""))
    return {
        "ok": True,
        "perm_id": pid,
        "ib_order_id": oid,
        "draft_id": did,
        "symbol": sym,
        "timeline": timeline[-limit:],
    }


def _matches_archive_status(final_status: str, status_filter: str) -> bool:
    st_f = str(status_filter or "").strip().lower()
    if not st_f:
        return True
    cur = str(final_status or "").strip().lower()
    if st_f == "cancelled":
        return cur in {"cancelled", "canceled", "apicancelled"}
    return st_f in cur


def query_orders_archive(
    conn: Any,
    *,
    symbol: str = "",
    status: str = "",
    limit: int = 80,
    broker_completed: list[Any] | None = None,
    engine_client_id: int = -1,
) -> list[dict[str, Any]]:
    """合并 IB reqCompletedOrders 与本地 order_change_log 终态归档，支持按代码或状态过滤。"""
    if conn is None and not broker_completed:
        return []
    sym_f = str(symbol or "").strip().upper()
    by_perm, by_oid = amend_counts_by_order(conn) if conn is not None else ({}, {})
    seen: dict[tuple[int, int, str], dict[str, Any]] = {}

    for order in list(broker_completed or []):
        pid = int(getattr(order, "perm_id", 0) or 0)
        oid = int(getattr(order, "ib_order_id", 0) or 0)
        cid = int(getattr(order, "client_id", 0) or 0)
        did = _lookup_draft_id(conn, order) if conn is not None else ""
        sym = str(getattr(order, "symbol", "") or "").upper()
        if not sym or (sym_f and sym_f not in sym):
            continue
        final_status = str(getattr(order, "status", "") or getattr(order, "completed_status", "") or "Completed")
        if not _matches_archive_status(final_status, status):
            continue
        key = (pid, oid if pid == 0 else 0, did if (pid == 0 and oid == 0) else "")
        src_zh = "外部 (TWS/App)" if (engine_client_id >= 0 and cid != engine_client_id) else "IB 当日已完成"
        seen[key] = {
            "perm_id": pid,
            "ib_order_id": oid,
            "client_id": cid,
            "draft_id": did,
            "symbol": sym,
            "contract_label": _contract_desc(order) or sym,
            "side": str(getattr(order, "side", "") or ""),
            "order_type": str(getattr(order, "order_type", "") or ""),
            "qty": getattr(order, "qty", None),
            "filled": getattr(order, "filled", None),
            "limit_price": getattr(order, "limit_price", None),
            "stop_price": getattr(order, "aux_price", None),
            "avg_fill_price": getattr(order, "avg_fill_price", None),
            "why_held": str(getattr(order, "why_held", "") or ""),
            "reject_reason": str(getattr(order, "reject_reason", "") or ""),
            "conditions_summary": str(getattr(order, "conditions_summary", "") or ""),
            "outside_rth": bool(getattr(order, "outside_rth", False)),
            "oca_group": str(getattr(order, "oca_group", "") or ""),
            "parent_id": int(getattr(order, "parent_id", 0) or 0),
            "completed_time": str(getattr(order, "completed_time", "") or ""),
            "completed_status": str(getattr(order, "completed_status", "") or ""),
            "status": final_status,
            "vanished": False,
            "amend_count": int((by_perm.get(pid, 0) if pid > 0 else by_oid.get(oid, 0)) or 0),
            "updated_at": str(getattr(order, "completed_time", "") or ""),
            "source_zh": src_zh,
        }

    if conn is not None:
        sql = (
            "SELECT id, at, perm_id, client_id, ib_order_id, draft_id, symbol, contract_desc, event_type, source, new_value, detail_json "
            "FROM order_change_log "
        )
        args: tuple[Any, ...] = ()
        if sym_f:
            sql += "WHERE UPPER(symbol) LIKE ? "
            args = (f"%{sym_f}%",)
        sql += "ORDER BY id DESC LIMIT 1000"
        rows = conn.execute(sql, args).fetchall()
        for row in rows:
            pid = int(row["perm_id"] or 0)
            oid = int(row["ib_order_id"] or 0)
            did = str(row["draft_id"] or "")
            key = (pid, oid if pid == 0 else 0, did if (pid == 0 and oid == 0) else "")
            if key in seen:
                continue
            try:
                detail = json.loads(row["detail_json"] or "{}")
            except json.JSONDecodeError:
                detail = {}
            final_status = str(detail.get("status") or row["new_value"] or "")
            if row["event_type"] not in {"snapshot_vanished", "completed"} and final_status not in _TERMINAL_STATUSES:
                continue
            sym = str(row["symbol"] or detail.get("symbol") or "").upper()
            if sym_f and sym_f not in sym:
                continue
            if not _matches_archive_status(final_status, status):
                continue
            seen[key] = {
                "perm_id": pid,
                "ib_order_id": oid,
                "client_id": int(row["client_id"] or 0),
                "draft_id": did,
                "symbol": sym,
                "contract_label": str(row["contract_desc"] or sym),
                "side": str(detail.get("side") or ""),
                "order_type": str(detail.get("order_type") or ""),
                "qty": detail.get("qty"),
                "filled": detail.get("filled"),
                "limit_price": detail.get("limit_price"),
                "stop_price": detail.get("aux_price"),
                "avg_fill_price": detail.get("avg_fill_price"),
                "why_held": str(detail.get("why_held") or ""),
                "reject_reason": str(detail.get("reject_reason") or ""),
                "conditions_summary": str(detail.get("conditions_summary") or ""),
                "outside_rth": bool(detail.get("outside_rth")),
                "oca_group": str(detail.get("oca_group") or ""),
                "parent_id": int(detail.get("parent_id") or 0),
                "completed_time": str(detail.get("completed_time") or ""),
                "completed_status": str(detail.get("completed_status") or ""),
                "status": final_status,
                "vanished": row["event_type"] == "snapshot_vanished",
                "amend_count": int((by_perm.get(pid, 0) if pid > 0 else by_oid.get(oid, 0)) or 0),
                "updated_at": str(row["at"] or detail.get("completed_time") or ""),
                "source_zh": SOURCE_LABELS_ZH.get(str(row["source"] or ""), str(row["source"] or "")),
            }
            if len(seen) >= limit:
                break

    archive = list(seen.values())
    archive.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return archive[:limit]
