"""历史委托归档聚合查询与 CSV 导出模块（从 order_history_store.py 拆离，带分块批量预取）。"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from ibkr_engine.glossary import order_source_zh as _glossary_source_zh
from ibkr_engine.models import AUTO_TRADE_CLIENT_IDS

_CREATION_SUBMIT_ACTIONS = frozenset({"place", "submit", "submit_bracket", "submit_oca"})
_ACTION_ONLY_SOURCES = frozenset({"ai_action_preview", "panel_action_preview"})
_BATCH_CHUNK_SIZE = 400


def _matches_archive_status(final_status: str, status_filter: str) -> bool:
    st_f = str(status_filter or "").strip().lower()
    if not st_f:
        return True
    cur = str(final_status or "").strip().lower()
    if st_f == "cancelled":
        return cur in {"cancelled", "canceled", "apicancelled"}
    return st_f in cur


def _matches_archive_source(source_kind: str, source_filter: str) -> bool:
    sf = str(source_filter or "").strip().lower()
    if not sf:
        return True
    cur = str(source_kind or "").strip().lower()
    if sf == "tws":
        sf = "external_tws"
    return cur == sf


def _classify_archive_source(
    *,
    client_id: int,
    engine_client_id: int,
    first_source: str,
    last_source: str = "",
    draft_id: str = "",
    draft_extra: dict[str, Any] | None = None,
    submit_params: list[dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """按创建渠道归属历史委托来源（面板创建后由 AI 改撤仍归 panel）。"""
    from ibkr_engine.order_history_store import _DIRECT_TICKET_SOURCES, _clean_text, _is_ai_submit

    del last_source
    params_list = list(submit_params or [])
    ai_note = ""
    for p in reversed(params_list):
        if p.get("ai_note"):
            ai_note = _clean_text(p.get("ai_note"), 120)
            break
    if not ai_note and draft_extra and draft_extra.get("ai_note"):
        ai_note = _clean_text(draft_extra.get("ai_note"), 120)

    if int(engine_client_id) >= 0 and int(client_id) != int(engine_client_id):
        return "external_tws", "自动交易" if int(client_id) in AUTO_TRADE_CLIENT_IDS else _glossary_source_zh("external_tws"), ""

    first_src = str(first_source or "").strip()
    creation_params = [
        p
        for p in params_list
        if (str(p.get("_action") or p.get("action") or "").strip().lower() in _CREATION_SUBMIT_ACTIONS)
        or (
            not str(p.get("_action") or p.get("action") or "").strip()
            and str(p.get("source") or "").strip() not in _ACTION_ONLY_SOURCES
        )
    ]

    origin = ""
    if first_src == "ai_submit":
        origin = "ai"
    elif first_src == "engine_submit":
        origin = "panel"
    elif draft_extra and _is_ai_submit({}, draft_extra):
        origin = "ai"
    elif draft_extra and str(draft_extra.get("source") or "").strip() in _DIRECT_TICKET_SOURCES:
        origin = "panel"
    elif creation_params:
        origin = "ai" if any(_is_ai_submit(p) for p in creation_params) else "panel"
    elif draft_id or first_src in {"engine_amend", "engine_cancel"} or params_list or (
        int(engine_client_id) >= 0 and int(client_id) == int(engine_client_id)
    ):
        origin = "panel"

    if origin == "ai":
        return "ai", _glossary_source_zh("ai"), ai_note
    if origin == "panel":
        return "panel", _glossary_source_zh("panel"), ai_note or _clean_text((draft_extra or {}).get("utterance") or "", 80)
    return "external_tws", _glossary_source_zh("external_tws"), ""


_resolve_archive_origin = _classify_archive_source


def _prefetch_draft_extras(conn: Any, draft_ids: set[str], parse_json_dict: Any) -> dict[str, dict[str, Any]]:
    if conn is None or not draft_ids:
        return {}
    out: dict[str, dict[str, Any]] = {}
    items = sorted(draft_ids)
    for idx in range(0, len(items), _BATCH_CHUNK_SIZE):
        chunk = items[idx : idx + _BATCH_CHUNK_SIZE]
        ph = ",".join("?" for _ in chunk)
        rows = conn.execute(f"SELECT id, extra_json FROM drafts WHERE id IN ({ph})", tuple(chunk)).fetchall()
        for r in rows:
            out[str(r["id"])] = parse_json_dict(r["extra_json"])
    return out


def _prefetch_submit_params(
    conn: Any,
    draft_ids: set[str],
    order_ids: set[int],
    parse_json_dict: Any,
) -> tuple[dict[str, list[tuple[int, dict[str, Any]]]], dict[int, list[tuple[int, dict[str, Any]]]]]:
    by_did: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    by_oid: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    if conn is None:
        return by_did, by_oid

    def _decode_row(r: Any) -> tuple[int, dict[str, Any]]:
        parsed = parse_json_dict(r["params_json"])
        act = str(r["action"] or "").strip().lower()
        if act and "_action" not in parsed:
            parsed["_action"] = act
        return int(r["id"] or 0), parsed

    if draft_ids:
        items = sorted(draft_ids)
        for idx in range(0, len(items), _BATCH_CHUNK_SIZE):
            chunk = items[idx : idx + _BATCH_CHUNK_SIZE]
            ph = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT id, draft_id, action, params_json FROM submit_log WHERE draft_id IN ({ph}) "
                "AND LOWER(COALESCE(status,'')) NOT IN ('rejected','disabled','readonly','failed') ORDER BY id ASC",
                tuple(chunk),
            ).fetchall()
            for r in rows:
                did = str(r["draft_id"] or "")
                if did:
                    by_did.setdefault(did, []).append(_decode_row(r))

    if order_ids:
        items_i = sorted(order_ids)
        for idx in range(0, len(items_i), _BATCH_CHUNK_SIZE):
            chunk_i = items_i[idx : idx + _BATCH_CHUNK_SIZE]
            ph = ",".join("?" for _ in chunk_i)
            rows = conn.execute(
                f"SELECT id, ib_order_id, action, params_json FROM submit_log WHERE ib_order_id IN ({ph}) "
                "AND LOWER(COALESCE(status,'')) NOT IN ('rejected','disabled','readonly','failed') ORDER BY id ASC",
                tuple(chunk_i),
            ).fetchall()
            for r in rows:
                oid = int(r["ib_order_id"] or 0)
                if oid > 0:
                    by_oid.setdefault(oid, []).append(_decode_row(r))

    return by_did, by_oid


def query_orders_archive(
    conn: Any,
    *,
    symbol: str = "",
    status: str = "",
    source: str = "",
    limit: int = 80,
    broker_completed: list[Any] | None = None,
    engine_client_id: int = -1,
) -> list[dict[str, Any]]:
    """SQL 聚合合并 IB reqCompletedOrders 与本地全量 order_change_log 归档，消除 1000 条扫描截断并标识发起源。"""
    from ibkr_engine.order_history_store import (
        _TERMINAL_STATUSES,
        _contract_desc,
        _count_amend_batches,
        _lookup_draft_id,
        _parse_json_dict,
    )

    if conn is None and not broker_completed:
        return []
    sym_f = str(symbol or "").strip().upper()
    capped = max(1, min(500, int(limit or 200)))
    by_perm: dict[int, int] = {}
    by_oid_cnt: dict[int, int] = {}
    by_gkey: dict[str, int] = {}
    if conn is not None:
        amend_rows = conn.execute(
            "SELECT id, at, perm_id, client_id, ib_order_id, field FROM order_change_log "
            "WHERE event_type = 'amended' ORDER BY id ASC"
        ).fetchall()
        by_perm, by_oid_cnt, by_gkey = _count_amend_batches(amend_rows)

    completed_pack: list[tuple[Any, int, int, int, str, str, str]] = []
    all_dids: set[str] = set()
    all_oids: set[int] = set()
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
        completed_pack.append((order, pid, oid, cid, did, sym, final_status))
        if did:
            all_dids.add(did)
        if oid > 0:
            all_oids.add(oid)

    db_rows: list[Any] = []
    if conn is not None:
        where_sym = "WHERE UPPER(symbol) LIKE ? " if sym_f else ""
        sql = (
            "WITH grp AS ("
            "  SELECT "
            "    CASE WHEN perm_id > 0 THEN 'p:' || perm_id ELSE 'c:' || client_id || ':' || ib_order_id END AS gkey, "
            "    MAX(id) AS last_id, "
            "    MIN(id) AS first_id "
            f"  FROM order_change_log {where_sym} "
            "  GROUP BY CASE WHEN perm_id > 0 THEN 'p:' || perm_id ELSE 'c:' || client_id || ':' || ib_order_id END"
            ") "
            "SELECT "
            "  g.gkey, l.at AS last_at, l.perm_id, l.client_id, l.ib_order_id, "
            "  COALESCE(NULLIF(l.draft_id,''), f.draft_id) AS draft_id, "
            "  l.symbol, l.contract_desc, l.event_type AS last_event, l.source AS last_source, "
            "  l.new_value AS last_val, l.detail_json AS last_detail, "
            "  f.source AS first_source, f.at AS first_at "
            "FROM grp g "
            "JOIN order_change_log l ON l.id = g.last_id "
            "JOIN order_change_log f ON f.id = g.first_id "
            "ORDER BY g.last_id DESC"
        )
        args: tuple[Any, ...] = (f"%{sym_f}%",) if sym_f else ()
        db_rows = conn.execute(sql, args).fetchall()
        for row in db_rows:
            did = str(row["draft_id"] or "")
            oid = int(row["ib_order_id"] or 0)
            if did:
                all_dids.add(did)
            if oid > 0:
                all_oids.add(oid)

    draft_extras = _prefetch_draft_extras(conn, all_dids, _parse_json_dict)
    submit_by_did, submit_by_oid = _prefetch_submit_params(conn, all_dids, all_oids, _parse_json_dict)

    def _submit_params_for(did: str, oid: int) -> list[dict[str, Any]]:
        if not did and oid <= 0:
            return []
        merged: dict[int, dict[str, Any]] = {}
        if did:
            for rid, parsed in submit_by_did.get(did, ()):
                merged[rid] = parsed
        if oid > 0:
            for rid, parsed in submit_by_oid.get(oid, ()):
                merged[rid] = parsed
        return [merged[k] for k in sorted(merged)]

    seen: dict[tuple[int, int, str], dict[str, Any]] = {}

    for order, pid, oid, cid, did, sym, final_status in completed_pack:
        src_kind, src_zh, ai_note = _resolve_archive_origin(
            client_id=cid,
            engine_client_id=engine_client_id,
            first_source="",
            last_source="",
            draft_id=did,
            draft_extra=draft_extras.get(did) if did else None,
            submit_params=_submit_params_for(did, oid),
        )
        if src_kind == "panel" and not did and engine_client_id < 0:
            src_zh = "IB 当日已完成"
        key = (pid, oid if pid == 0 else 0, did if (pid == 0 and oid == 0) else "")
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
            "tif": str(getattr(order, "tif", "") or "").strip().upper(),
            "outside_rth": bool(getattr(order, "outside_rth", False)),
            "oca_group": str(getattr(order, "oca_group", "") or ""),
            "parent_id": int(getattr(order, "parent_id", 0) or 0),
            "completed_time": str(getattr(order, "completed_time", "") or ""),
            "completed_status": str(getattr(order, "completed_status", "") or ""),
            "status": final_status,
            "vanished": False,
            "amend_count": int((by_perm.get(pid, 0) if pid > 0 else by_oid_cnt.get(oid, 0)) or 0),
            "updated_at": str(getattr(order, "completed_time", "") or ""),
            "created_at": str(getattr(order, "completed_time", "") or ""),
            "source_kind": src_kind,
            "source_zh": src_zh,
            "ai_note": ai_note,
        }

    for row in db_rows:
        pid = int(row["perm_id"] or 0)
        cid = int(row["client_id"] or 0)
        oid = int(row["ib_order_id"] or 0)
        did = str(row["draft_id"] or "")
        key = (pid, oid if pid == 0 else 0, did if (pid == 0 and oid == 0) else "")
        detail = _parse_json_dict(row["last_detail"])
        d_extra = draft_extras.get(did) if did else None
        src_kind, src_zh, ai_note = _resolve_archive_origin(
            client_id=cid,
            engine_client_id=engine_client_id,
            first_source=str(row["first_source"] or ""),
            last_source=str(row["last_source"] or ""),
            draft_id=did,
            draft_extra=d_extra,
            submit_params=_submit_params_for(did, oid),
        )
        if key in seen:
            # 已由 broker_completed 收录：用数据库全周期起始时间、来源归属与备注补全
            seen[key]["source_kind"] = src_kind
            seen[key]["source_zh"] = src_zh
            if ai_note:
                seen[key]["ai_note"] = ai_note
            if not seen[key].get("created_at") or str(row["first_at"] or "") < str(seen[key]["created_at"]):
                seen[key]["created_at"] = str(row["first_at"] or seen[key].get("created_at") or "")
            continue
        final_status = str(detail.get("status") or row["last_val"] or "")
        if row["last_event"] not in {"snapshot_vanished", "completed", "cancelled"} and final_status not in _TERMINAL_STATUSES:
            continue
        sym = str(row["symbol"] or detail.get("symbol") or "").upper()
        if sym_f and sym_f not in sym:
            continue
        if not _matches_archive_status(final_status, status):
            continue
        gkey = str(row["gkey"] or "")
        seen[key] = {
            "perm_id": pid,
            "ib_order_id": oid,
            "client_id": cid,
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
            "tif": str(detail.get("tif") or (d_extra or {}).get("tif") or "").strip().upper(),
            "outside_rth": bool(detail.get("outside_rth")),
            "oca_group": str(detail.get("oca_group") or ""),
            "parent_id": int(detail.get("parent_id") or 0),
            "completed_time": str(detail.get("completed_time") or ""),
            "completed_status": str(detail.get("completed_status") or ""),
            "status": final_status,
            "vanished": row["last_event"] == "snapshot_vanished",
            "amend_count": int(by_gkey.get(gkey, 0) or (by_perm.get(pid, 0) if pid > 0 else by_oid_cnt.get(oid, 0)) or 0),
            "updated_at": str(row["last_at"] or detail.get("completed_time") or ""),
            "created_at": str(row["first_at"] or row["last_at"] or ""),
            "source_kind": src_kind,
            "source_zh": src_zh,
            "ai_note": ai_note,
        }

    archive = [item for item in seen.values() if _matches_archive_source(item.get("source_kind", ""), source)]
    archive.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return archive[:capped]


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_CSV_COLUMNS: tuple[tuple[str, str], ...] = (
    ("no", "编号"),
    ("updated_at", "结束时间"),
    ("created_at", "创建/首次捕获时间"),
    ("symbol", "代码"),
    ("contract_label", "合约"),
    ("side", "方向"),
    ("order_type", "类型"),
    ("qty", "数量"),
    ("filled", "已成交"),
    ("limit_price", "限价"),
    ("stop_price", "触发价"),
    ("avg_fill_price", "均价"),
    ("status", "终态"),
    ("source_zh", "来源"),
    ("amend_count", "改单次数"),
    ("ib_order_id", "OrderId"),
    ("perm_id", "PermId"),
    ("draft_id", "草稿编号"),
    ("ai_note", "AI/操作说明"),
)


def _safe_csv_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "是" if val else "否"
    if isinstance(val, (int, float)):
        return str(val)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", str(val))
    if s.lstrip().startswith(_CSV_FORMULA_PREFIXES):
        return "'" + s
    return s


def render_orders_archive_csv(rows: list[dict[str, Any]]) -> str:
    """将白名单化的历史归档行导出为带 BOM 与公式注入防护的 CSV 文本。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([label for _, label in _CSV_COLUMNS])
    for row in rows:
        writer.writerow([_safe_csv_cell(row.get(key)) for key, _ in _CSV_COLUMNS])
    return buf.getvalue()
