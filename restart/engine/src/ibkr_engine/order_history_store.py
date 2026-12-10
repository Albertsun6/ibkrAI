"""订单变更追溯存储与聚合查询（回调差分记录、改单计数、4 源时间线与历史归档）。"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import weakref
from datetime import datetime, timezone
from typing import Any

from ibkr_engine.glossary import order_source_zh as _glossary_source_zh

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
    "outside_rth",
    "conditions_summary",
)
AMEND_FIELDS: frozenset[str] = frozenset(
    {"qty", "limit_price", "aux_price", "order_type", "tif", "oca_group", "outside_rth", "conditions_summary"}
)
FIELD_LABELS_ZH: dict[str, str] = {
    "status": "状态",
    "qty": "数量",
    "filled": "已成",
    "limit_price": "限价",
    "aux_price": "触发价",
    "order_type": "类型",
    "tif": "有效期",
    "oca_group": "OCA组",
    "outside_rth": "盘前盘后",
    "conditions_summary": "触发条件",
}
SOURCE_LABELS_ZH: dict[str, str] = {
    "ai_amend": "AI 改单",
    "ai_cancel": "AI 撤单",
    "ai_submit": "AI 下单",
    "engine_amend": "引擎改单",
    "engine_cancel": "引擎撤单",
    "engine_submit": "引擎提交",
    "external_tws": _glossary_source_zh("external_tws"),
    "ib_callback": "IB 回报",
    "ib_snapshot": "IB 快照",
}
_TERMINAL_STATUSES = {"Filled", "Cancelled", "ApiCancelled", "Inactive"}
_DIRECT_TICKET_SOURCES = frozenset({"ticket", "voice_ticket", "ai_preview", "panel"})
_REJECTED_STATUSES = frozenset({"rejected", "disabled", "readonly", "failed"})
_ROLE_ZH = {"parent": "主单", "take_profit": "止盈腿", "stop_loss": "止损腿", "stop": "止损腿"}
_ACTION_ZH = {
    "place": "报单",
    "submit": "下单",
    "submit_bracket": "括号下单",
    "submit_oca": "OCA 下单",
    "amend": "改价",
    "bind_amend": "绑定改单",
    "cancel": "撤单",
    "global_cancel": "一键全撤",
    "whatif": "试算",
    "reject": "拦截",
}
_STATUS_ZH = {
    "Submitted": "已提交",
    "Cancelled": "已撤单",
    "rejected": "被拒",
    "partial_rejected": "部分被拒",
    "disabled": "开关关闭",
    "readonly": "只读拦截",
    "warning": "待风控确认",
}
_ACCT_MASK_RE = re.compile(r"\b(?:DU|U)\d{5,10}\b", re.IGNORECASE)


def _as_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "on", "是"}


def _clean_text(val: Any, max_len: int = 160) -> str:
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", str(val or "")).strip()
    s = _ACCT_MASK_RE.sub(lambda m: m.group(0)[:2].upper() + "***" + m.group(0)[-2:], s)
    if len(s) > max_len:
        return s[:max_len] + "…"
    return s


def _mask_preview_ref(pid: str) -> str:
    s = str(pid or "").strip()
    if not s or "..." in s:
        return s
    return f"{s[:8]}...{s[-4:]}" if len(s) > 14 else s


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        val = json.loads(str(raw))
        return val if isinstance(val, dict) else {}
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}


def _is_ai_submit(params: dict[str, Any], draft_extra: dict[str, Any] | None = None) -> bool:
    if bool(params.get("ai_initiated")) or str(params.get("source") or "") in {"ai_preview", "ai_action_preview"}:
        return True
    if draft_extra:
        return bool(draft_extra.get("ai_initiated")) or str(draft_extra.get("source") or "") == "ai_preview"
    return False


def _fmt_val(field: str, val: Any) -> str:
    if val is None or val == "":
        return "" if field != "outside_rth" else "否"
    if field == "outside_rth":
        return "是" if _as_bool(val) else "否"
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
    if field == "outside_rth":
        return _as_bool(a) == _as_bool(b)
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


def _parse_iso_dt(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _attribute_source(
    conn: Any,
    order: Any,
    engine_client_id: int,
    at_iso: str,
    *,
    event_type: str = "",
    draft_id: str = "",
) -> str:
    cid = int(getattr(order, "client_id", 0) or 0)
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    pid = int(getattr(order, "perm_id", 0) or 0)
    at_dt = _parse_iso_dt(at_iso)
    if int(engine_client_id) >= 0 and cid != int(engine_client_id):
        if pid > 0 and event_type == "amended":
            manual_row = conn.execute(
                "SELECT at, action, status FROM submit_log WHERE draft_id=? ORDER BY id DESC LIMIT 1",
                (f"manual:{pid}",),
            ).fetchone()
            if manual_row is not None and str(manual_row["status"] or "").strip().lower() not in _REJECTED_STATUSES:
                m_dt = _parse_iso_dt(str(manual_row["at"] or ""))
                if at_dt is None or m_dt is None or abs((at_dt - m_dt).total_seconds()) <= 30.0:
                    return "engine_amend"
        return "external_tws"
    did = str(draft_id or "").strip()
    candidates: list[Any] = []
    seen_ids: set[int] = set()
    if oid > 0:
        for row in conn.execute(
            "SELECT id, draft_id, at, action, params_json, status FROM submit_log WHERE ib_order_id=? ORDER BY id DESC LIMIT 10",
            (oid,),
        ):
            rid = int(row["id"])
            if rid not in seen_ids:
                seen_ids.add(rid)
                candidates.append(row)
    if did:
        for row in conn.execute(
            "SELECT id, draft_id, at, action, params_json, status FROM submit_log WHERE draft_id=? ORDER BY id DESC LIMIT 10",
            (did,),
        ):
            rid = int(row["id"])
            if rid not in seen_ids:
                seen_ids.add(rid)
                candidates.append(row)
    if not candidates:
        return "ib_callback"
    candidates.sort(key=lambda r: int(r["id"]), reverse=True)

    valid: list[tuple[Any, str]] = []
    for row in candidates:
        st = str(row["status"] or "").strip().lower()
        if st in _REJECTED_STATUSES:
            continue
        act = str(row["action"] or "").strip().lower()
        if act in {"whatif", "reject"}:
            continue
        log_dt = _parse_iso_dt(str(row["at"] or ""))
        if at_dt is not None and log_dt is not None:
            delta_s = (at_dt - log_dt).total_seconds()
            if delta_s < -2.0 or delta_s > 12.0:
                continue
        valid.append((row, act))

    if not valid:
        return "ib_callback"

    preferred_acts = None
    if event_type == "amended":
        preferred_acts = {"amend"}
    elif event_type == "cancelled":
        preferred_acts = {"cancel", "global_cancel"}
    elif event_type in {"observed", "status_change"}:
        preferred_acts = {"place", "submit", "submit_bracket", "submit_oca"}

    chosen_row, chosen_act = valid[0]
    if preferred_acts is not None:
        for row, act in valid:
            if act in preferred_acts:
                chosen_row, chosen_act = row, act
                break
        else:
            if event_type == "amended":
                # 无有效 amend 提交记录，说明是外部/TWS 对引擎挂单进行的修改
                return "ib_callback"

    params = _parse_json_dict(chosen_row["params_json"])
    is_ai = _is_ai_submit(params)
    row_did = str(chosen_row["draft_id"] or did or "").strip()
    if not is_ai and row_did:
        drow = conn.execute("SELECT extra_json FROM drafts WHERE id=? LIMIT 1", (row_did,)).fetchone()
        if drow is not None:
            is_ai = _is_ai_submit({}, _parse_json_dict(drow["extra_json"]))

    if chosen_act == "amend":
        return "ai_amend" if is_ai else "engine_amend"
    if chosen_act in {"cancel", "global_cancel"}:
        return "ai_cancel" if is_ai else "engine_cancel"
    if chosen_act in {"place", "submit", "submit_bracket", "submit_oca"}:
        return "ai_submit" if is_ai else "engine_submit"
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
    inserted = 0

    if prev is None:
        last_snap = _last_db_snapshot(conn, perm_id, client_id, ib_order_id)
        if last_snap is None:
            obs_source = _attribute_source(
                conn, merged, engine_client_id, now_iso, event_type="observed", draft_id=draft_id
            )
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
                source=obs_source,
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

    src_cache: dict[str, str] = {}
    for field in TRACKED_FIELDS:
        if from_status and field in {
            "limit_price",
            "aux_price",
            "order_type",
            "tif",
            "oca_group",
            "outside_rth",
            "conditions_summary",
        }:
            continue
        old_raw = prev_fields.get(field)
        new_raw = snap.get(field)
        if field == "filled" and float(old_raw or 0) <= 0 and float(new_raw or 0) <= 0:
            continue
        if _same_val(field, old_raw, new_raw):
            continue
        # 首次 openOrder 补齐空元信息时不算改单
        if (
            prev is not None
            and not getattr(prev, "symbol", "")
            and field in {"qty", "order_type", "tif", "oca_group", "outside_rth", "conditions_summary"}
            and not old_raw
        ):
            continue
        if field in AMEND_FIELDS:
            ev_type = "amended"
        elif field == "status" and str(new_raw or "") in {"Cancelled", "ApiCancelled"}:
            ev_type = "cancelled"
        else:
            ev_type = "status_change"
        if ev_type not in src_cache:
            src_cache[ev_type] = _attribute_source(
                conn, merged, engine_client_id, now_iso, event_type=ev_type, draft_id=draft_id
            )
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
            source=src_cache[ev_type],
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
        did = _lookup_draft_id(conn, rec)
        attr_src = _attribute_source(
            conn, rec, engine_client_id, now_iso, event_type="cancelled", draft_id=did
        )
        van_src = attr_src if attr_src in {"external_tws", "ai_cancel", "engine_cancel"} else "ib_snapshot"
        _insert_change(
            conn,
            at_iso=now_iso,
            perm_id=perm_id,
            client_id=client_id,
            ib_order_id=ib_order_id,
            draft_id=did,
            symbol=symbol,
            contract_desc=_contract_desc(rec),
            event_type="snapshot_vanished",
            source=van_src,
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


def _count_amend_batches(rows: list[Any]) -> tuple[dict[int, int], dict[int, int], dict[str, int]]:
    """合并同一回调内多字段联动的改单事件，同时保留同一冻结时间戳下的连续同字段改单。"""
    by_perm: dict[int, int] = {}
    by_oid: dict[int, int] = {}
    by_gkey: dict[str, int] = {}
    state: dict[str, tuple[str, set[str]]] = {}
    for row in rows:
        pid = int(row["perm_id"] or 0)
        cid = int(row["client_id"] or 0)
        oid = int(row["ib_order_id"] or 0)
        at = str(row["at"] or "")
        fld = str(row["field"] or "")
        gkey = f"p:{pid}" if pid > 0 else f"c:{cid}:{oid}"
        prev_at, seen_fields = state.get(gkey, ("", set()))
        if not prev_at or at != prev_at or (fld and fld in seen_fields):
            cnt = by_gkey.get(gkey, 0) + 1
            by_gkey[gkey] = cnt
            state[gkey] = (at, {fld} if fld else set())
        else:
            if fld:
                seen_fields.add(fld)
    for gkey, cnt in by_gkey.items():
        if gkey.startswith("p:"):
            pid = int(gkey[2:] or 0)
            if pid > 0:
                by_perm[pid] = cnt
        else:
            parts = gkey.split(":", 2)
            oid = int(parts[2] or 0) if len(parts) == 3 else 0
            if oid > 0:
                by_oid[oid] = by_oid.get(oid, 0) + cnt
    return by_perm, by_oid, by_gkey


_AMEND_COUNTS_CACHE: weakref.WeakKeyDictionary[Any, tuple[int, dict[int, int], dict[int, int]]] = weakref.WeakKeyDictionary()


def amend_counts_by_order(conn: Any) -> tuple[dict[int, int], dict[int, int]]:
    """一次查询统计所有活动订单的改单次数（剔除被拒记录并对同回调多字段去重，带 total_changes 版本缓存）。"""
    by_perm: dict[int, int] = {}
    by_oid: dict[int, int] = {}
    if conn is None:
        return by_perm, by_oid
    stamp = getattr(conn, "total_changes", None)
    if isinstance(stamp, int):
        try:
            cached = _AMEND_COUNTS_CACHE.get(conn)
            if cached is not None and cached[0] == stamp:
                return dict(cached[1]), dict(cached[2])
        except TypeError:
            stamp = None
    amend_rows = conn.execute(
        "SELECT id, at, perm_id, client_id, ib_order_id, field FROM order_change_log "
        "WHERE event_type = 'amended' ORDER BY id ASC"
    ).fetchall()
    by_perm, by_oid, _ = _count_amend_batches(amend_rows)
    for row in conn.execute(
        "SELECT ib_order_id, COUNT(DISTINCT substr(at, 1, 19)) AS cnt FROM submit_log "
        "WHERE action = 'amend' AND LOWER(COALESCE(status, '')) NOT IN ('rejected', 'disabled', 'readonly', 'failed') "
        "AND ib_order_id IS NOT NULL AND ib_order_id > 0 GROUP BY ib_order_id"
    ):
        oid = int(row["ib_order_id"] or 0)
        cnt = int(row["cnt"] or 0)
        if oid > 0 and oid not in by_oid:
            by_oid[oid] = cnt
    if isinstance(stamp, int):
        try:
            _AMEND_COUNTS_CACHE[conn] = (stamp, dict(by_perm), dict(by_oid))
        except TypeError:
            pass
    return by_perm, by_oid


def _build_related_legs(conn: Any, did: str, current_oid: int, current_pid: int) -> list[dict[str, Any]]:
    if not did:
        return []
    drow = conn.execute(
        """
        SELECT ib_order_id, order_type, limit_price,
               parent_order_id, parent_perm_id,
               take_profit_order_id, take_profit_perm_id,
               stop_loss_order_id, stop_loss_perm_id,
               extra_json
        FROM drafts WHERE id=? LIMIT 1
        """,
        (did,),
    ).fetchone()
    if drow is None:
        return []
    extra = _parse_json_dict(drow["extra_json"])
    legs_extra = list(extra.get("legs") or [])
    bids = extra.get("bracket_ids") if isinstance(extra.get("bracket_ids"), dict) else {}
    by_role_meta: dict[str, dict[str, Any]] = {}
    for item in legs_extra:
        if not isinstance(item, dict):
            continue
        r = str(item.get("role") or "").strip().lower()
        rk = "stop_loss" if r == "stop" else r
        by_role_meta[rk] = item

    col_map = (
        ("parent", int(drow["parent_order_id"] or drow["ib_order_id"] or 0), int(drow["parent_perm_id"] or 0)),
        ("take_profit", int(drow["take_profit_order_id"] or 0), int(drow["take_profit_perm_id"] or 0)),
        ("stop_loss", int(drow["stop_loss_order_id"] or 0), int(drow["stop_loss_perm_id"] or 0)),
    )
    out: list[dict[str, Any]] = []
    for role, col_oid, col_pid in col_map:
        slot = bids.get(role) if isinstance(bids.get(role), dict) else {}
        leg_oid = col_oid or int((slot or {}).get("order_id") or 0)
        leg_pid = col_pid or int((slot or {}).get("perm_id") or 0)
        meta = by_role_meta.get(role) or {}
        if leg_oid <= 0 and leg_pid <= 0 and not meta:
            continue
        out.append(
            {
                "role": role,
                "role_zh": _ROLE_ZH.get(role, role),
                "ib_order_id": leg_oid,
                "perm_id": leg_pid,
                "order_type": str(meta.get("order_type") or (drow["order_type"] if role == "parent" else "")),
                "limit_price": meta.get("limit_price") if meta.get("limit_price") is not None else (drow["limit_price"] if role == "parent" else None),
                "stop_price": meta.get("stop_price"),
                "status": str((slot or {}).get("status") or ""),
                "is_current": bool((current_pid > 0 and leg_pid == current_pid) or (current_oid > 0 and leg_oid == current_oid)),
            }
        )
    return out if len(out) >= 2 else []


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
        return {"ok": True, "timeline": [], "related_legs": [], "summary": {}}
    pid = int(perm_id or 0)
    oid = int(ib_order_id or 0)
    did = str(draft_id or "").strip()
    sym = str(symbol or "").strip().upper()
    limit_q = max(1, min(500, int(limit or 200)))

    if not did and (pid > 0 or oid > 0):
        if pid > 0:
            drow = conn.execute(
                "SELECT id, ib_order_id, parent_perm_id FROM drafts "
                "WHERE parent_perm_id=? OR take_profit_perm_id=? OR stop_loss_perm_id=? "
                "ORDER BY updated_at DESC LIMIT 1",
                (pid, pid, pid),
            ).fetchone()
            if drow is not None:
                did = str(drow["id"])
                if oid <= 0 and drow["ib_order_id"]:
                    oid = int(drow["ib_order_id"] or 0)
            else:
                ocl_did = conn.execute(
                    "SELECT draft_id FROM order_change_log WHERE perm_id=? AND draft_id!='' ORDER BY id DESC LIMIT 1",
                    (pid,),
                ).fetchone()
                if ocl_did is not None:
                    did = str(ocl_did["draft_id"] or "")
        if not did and oid > 0:
            drow = conn.execute(
                "SELECT id, ib_order_id, parent_perm_id, take_profit_perm_id, stop_loss_perm_id "
                "FROM drafts WHERE ib_order_id=? OR parent_order_id=? OR take_profit_order_id=? OR stop_loss_order_id=? "
                "ORDER BY updated_at DESC LIMIT 1",
                (oid, oid, oid, oid),
            ).fetchone()
            if drow is not None:
                stored_pids = {
                    int(drow["parent_perm_id"] or 0),
                    int(drow["take_profit_perm_id"] or 0),
                    int(drow["stop_loss_perm_id"] or 0),
                } - {0}
                if pid <= 0 or not stored_pids or pid in stored_pids:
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
    seq = 0

    if did:
        for row in conn.execute(
            "SELECT at, from_state, to_state, note FROM draft_transitions WHERE draft_id=? ORDER BY id DESC LIMIT ?",
            (did, limit_q),
        ):
            seq += 1
            frm = str(row["from_state"] or "")
            to = str(row["to_state"] or "")
            timeline.append(
                {
                    "_seq": seq,
                    "at": str(row["at"] or ""),
                    "category": "草稿状态",
                    "source": "draft_transition",
                    "source_zh": "引擎草稿",
                    "event": f"{frm + ' -> ' if frm else ''}{to}",
                    "field": "draft_state",
                    "old_value": frm,
                    "new_value": to,
                    "detail": _clean_text(row["note"] or "", 160),
                }
            )

    sub_clauses = []
    sub_args: list[Any] = []
    if did and oid > 0:
        sub_clauses.append(
            "(draft_id=? AND (ib_order_id IS NULL OR ib_order_id=0 OR ib_order_id=? OR action IN ('place','submit','submit_bracket','submit_oca','global_cancel')))"
        )
        sub_args.extend([did, oid])
    elif did:
        sub_clauses.append("draft_id=?")
        sub_args.append(did)
    elif oid > 0 and pid <= 0:
        sub_clauses.append("ib_order_id=?")
        sub_args.append(oid)
    if pid > 0:
        sub_clauses.append("draft_id=?")
        sub_args.append(f"manual:{pid}")

    if sub_clauses:
        for row in conn.execute(
            f"SELECT id, at, actor, channel, action, params_json, status, detail FROM submit_log "
            f"WHERE {' OR '.join(sub_clauses)} ORDER BY id DESC LIMIT ?",
            tuple(sub_args + [limit_q]),
        ):
            params = _parse_json_dict(row["params_json"])
            is_ai = _is_ai_submit(params)
            act = str(row["action"] or "").strip().lower()
            st = str(row["status"] or "").strip()
            act_zh = _ACTION_ZH.get(act, act)
            st_zh = _STATUS_ZH.get(st, st)
            ch = str(row["channel"] or "").strip().lower()
            prefix = "AI 发起" if is_ai else ("语音指令" if ch == "voice" else "面板操作")
            ch_zh = "语音" if ch == "voice" else ("AI 副驾" if is_ai else "面板")
            val_parts: list[str] = []
            if params.get("limit_price") not in (None, "", 0):
                val_parts.append(f"限价 {_fmt_val('limit_price', params.get('limit_price'))}")
            if params.get("stop_price") not in (None, ""):
                val_parts.append(f"触发价 {_fmt_val('aux_price', params.get('stop_price'))}")
            if params.get("qty") not in (None, "", 0):
                val_parts.append(_fmt_val("qty", params.get("qty")))
            det_parts: list[str] = []
            if params.get("leg"):
                lr = str(params["leg"])
                det_parts.append(_ROLE_ZH.get(lr, lr))
            pref = _mask_preview_ref(str(params.get("preview_ref") or ""))
            if pref:
                det_parts.append(f"预览 {pref}")
            ai_note = _clean_text(params.get("ai_note") or "", 160)
            if ai_note:
                det_parts.append(f"说明：{ai_note}")
            raw_det = _clean_text(row["detail"] or "", 160)
            if raw_det:
                det_parts.append(raw_det)
            if is_ai and act in {"place", "submit", "submit_bracket", "submit_oca"}:
                src_code = "ai_submit"
            elif is_ai and act == "amend":
                src_code = "ai_amend"
            elif is_ai and act in {"cancel", "global_cancel"}:
                src_code = "ai_cancel"
            else:
                src_code = "submit_log"
            timeline.append(
                {
                    "_seq": int(row["id"] or 0),
                    "at": str(row["at"] or ""),
                    "category": "操作指令",
                    "source": src_code,
                    "source_zh": f"{prefix} ({ch_zh})",
                    "event": f"{prefix}{act_zh} · {st_zh}",
                    "field": act,
                    "old_value": "",
                    "new_value": " · ".join(val_parts),
                    "detail": " · ".join(det_parts),
                    "ai_note": ai_note,
                    "preview_ref": pref,
                }
            )

    ocl_clauses = []
    ocl_args: list[Any] = []
    if pid > 0:
        ocl_clauses.append("perm_id=?")
        ocl_args.append(pid)
        if oid > 0 and did:
            ocl_clauses.append("(perm_id = 0 AND ib_order_id = ? AND draft_id = ?)")
            ocl_args.extend([oid, did])
    else:
        if oid > 0 and did:
            ocl_clauses.append("(ib_order_id=? AND (draft_id=? OR draft_id=''))")
            ocl_args.extend([oid, did])
        elif oid > 0:
            ocl_clauses.append("ib_order_id=?")
            ocl_args.append(oid)
        elif did:
            ocl_clauses.append("draft_id=?")
            ocl_args.append(did)
    if not ocl_clauses and sym:
        ocl_clauses.append("symbol=?")
        ocl_args.append(sym)
    if ocl_clauses:
        ocl_rows = conn.execute(
            f"SELECT id, at, perm_id, ib_order_id, symbol, contract_desc, event_type, source, field, old_value, new_value "
            f"FROM order_change_log WHERE {' OR '.join(ocl_clauses)} ORDER BY id DESC LIMIT ?",
            tuple(ocl_args + [min(max(limit_q * 4, 250), 1000)]),
        ).fetchall()
        for row in reversed(ocl_rows):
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
                    "_seq": int(row["id"] or 0),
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
    else:
        if oid > 0:
            ex_clauses.append("ib_order_id=?")
            ex_args.append(oid)
        if did:
            ex_clauses.append("draft_id=?")
            ex_args.append(did)
    if ex_clauses:
        for row in conn.execute(
            f"SELECT exec_id, side, qty, price, exec_time, at, exchange, commission, realized_pnl "
            f"FROM observed_executions WHERE {' OR '.join(ex_clauses)} ORDER BY COALESCE(NULLIF(exec_time,''), at) DESC LIMIT ?",
            tuple(ex_args + [limit_q]),
        ):
            seq += 1
            ts = str(row["exec_time"] or row["at"] or "")
            px = float(row["price"] or 0)
            q = float(row["qty"] or 0)
            timeline.append(
                {
                    "_seq": seq,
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

    timeline.sort(key=lambda item: (str(item.get("at") or ""), int(item.get("_seq") or 0)))

    def _is_milestone(item: dict[str, Any]) -> bool:
        if item.get("category") in {"操作指令", "成交回报"}:
            return True
        return str(item.get("event_type") or "") in {"observed", "amended", "cancelled", "completed", "snapshot_vanished"}

    if len(timeline) > limit_q:
        milestones = [it for it in timeline if _is_milestone(it)]
        routines = [it for it in timeline if not _is_milestone(it)]
        if len(milestones) >= limit_q:
            timeline = milestones[-limit_q:]
        else:
            keep_routines = limit_q - len(milestones)
            timeline = milestones + (routines[-keep_routines:] if keep_routines > 0 else [])
        timeline.sort(key=lambda item: (str(item.get("at") or ""), int(item.get("_seq") or 0)))

    for item in timeline:
        item.pop("_seq", None)
    return {
        "ok": True,
        "perm_id": pid,
        "ib_order_id": oid,
        "draft_id": did,
        "symbol": sym,
        "related_legs": _build_related_legs(conn, did, oid, pid),
        "timeline": timeline,
    }


# 历史归档查询与 CSV 导出已抽离至 order_archive_query.py；保留重导出以维持 100% 兼容。
from ibkr_engine.order_archive_query import (  # noqa: E402, F401
    _classify_archive_source,
    _matches_archive_source,
    _matches_archive_status,
    _resolve_archive_origin,
    _safe_csv_cell,
    query_orders_archive,
    render_orders_archive_csv,
)
