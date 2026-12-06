"""括号单三条腿的订单号。主单、止盈、止损分开记，不能互相覆盖。

旧库没有这六列时，由 db._migrate 补上。已有行仍能读；能还原的主单号会填回去。
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ibkr_engine.db import dumps, loads, transaction

ROLES = ("parent", "take_profit", "stop_loss")
CHILD_ROLES = frozenset({"take_profit", "stop_loss", "child"})
_ROLE_COLUMNS = {
    "parent": ("parent_order_id", "parent_perm_id"),
    "take_profit": ("take_profit_order_id", "take_profit_perm_id"),
    "stop_loss": ("stop_loss_order_id", "stop_loss_perm_id"),
}
_EXTRA_ROLE = {"parent": "parent", "take_profit": "take_profit", "stop": "stop_loss"}
_CLOSED_LEG = frozenset(
    {"filled", "cancelled", "canceled", "apicancelled", "inactive", "cancel_sent"}
)
_LEG_ALIASES = {
    "parent": "parent",
    "主单": "parent",
    "买入": "parent",
    "take_profit": "take_profit",
    "tp": "take_profit",
    "止盈": "take_profit",
    "stop_loss": "stop_loss",
    "stop": "stop_loss",
    "止损": "stop_loss",
}


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _blank() -> dict[str, dict[str, Any]]:
    return {role: {"order_id": 0, "perm_id": 0, "status": ""} for role in ROLES}


def is_bracket_draft(draft) -> bool:
    extra = getattr(draft, "extra", None) or {}
    if extra.get("bracket"):
        return True
    legs = extra.get("legs") or []
    if len(legs) >= 2 and not extra.get("oca_pair"):
        return True
    if len(extra.get("child_order_ids") or []) >= 2:
        return True
    raw = extra.get("bracket_ids")
    return isinstance(raw, dict) and bool(raw)


def _from_extra(extra: dict) -> dict[str, dict[str, Any]] | None:
    rec = _blank()
    found = False
    raw = extra.get("bracket_ids")
    if isinstance(raw, dict):
        for role in ROLES:
            item = raw.get(role)
            if not isinstance(item, dict):
                continue
            oid = _as_int(item.get("order_id"))
            pid = _as_int(item.get("perm_id"))
            if oid or pid:
                found = True
            rec[role] = {
                "order_id": oid,
                "perm_id": pid,
                "status": str(item.get("status") or ""),
            }
    if found:
        return rec
    children = [_as_int(item) for item in (extra.get("child_order_ids") or [])]
    children = [item for item in children if item > 0]
    legs = extra.get("legs") or []
    is_declared_bracket = bool(extra.get("bracket")) or (len(legs) >= 2 and not extra.get("oca_pair"))
    if not children and not is_declared_bracket:
        return None
    if len(children) < 2 and not is_declared_bracket:
        return None
    if len(children) == 1:
        has_tp = any(str(leg.get("role") or "") == "take_profit" for leg in legs if isinstance(leg, dict))
        has_sl = any(str(leg.get("role") or "") in {"stop", "stop_loss"} for leg in legs if isinstance(leg, dict))
        if has_sl and not has_tp:
            rec["stop_loss"]["order_id"] = children[0]
        else:
            rec["take_profit"]["order_id"] = children[0]
    elif len(children) >= 2:
        rec["take_profit"]["order_id"] = children[0]
        rec["stop_loss"]["order_id"] = children[1]
    return rec


def _merge(primary: dict[str, dict[str, Any]], fallback: dict[str, dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    if not fallback:
        return primary
    for role in ROLES:
        if not primary[role]["order_id"] and fallback[role]["order_id"]:
            primary[role]["order_id"] = fallback[role]["order_id"]
        if not primary[role]["perm_id"] and fallback[role]["perm_id"]:
            primary[role]["perm_id"] = fallback[role]["perm_id"]
        if not primary[role]["status"] and fallback[role]["status"]:
            primary[role]["status"] = fallback[role]["status"]
    return primary


def record_from_draft(draft) -> dict[str, dict[str, Any]] | None:
    """只看 extra。口头确认对腿时用，不查列。"""
    return _from_extra(getattr(draft, "extra", None) or {})


def read_record(conn: sqlite3.Connection, draft) -> dict[str, dict[str, Any]] | None:
    """没有括号结构时返回 None。列优先，缺的号用 extra 补。"""
    extra = getattr(draft, "extra", None) or {}
    extra_rec = _from_extra(extra)
    row = None
    try:
        row = conn.execute(
            """
            SELECT parent_order_id, parent_perm_id, take_profit_order_id, take_profit_perm_id,
                   stop_loss_order_id, stop_loss_perm_id
            FROM drafts WHERE id = ?
            """,
            (draft.id,),
        ).fetchone()
    except sqlite3.OperationalError:
        row = None
    if row is None:
        return extra_rec
    rec = _blank()
    found = False
    for role, (oid_col, pid_col) in _ROLE_COLUMNS.items():
        oid = _as_int(row[oid_col])
        pid = _as_int(row[pid_col])
        if oid or pid:
            found = True
        rec[role] = {"order_id": oid, "perm_id": pid, "status": ""}
    if extra_rec:
        for role in ROLES:
            rec[role]["status"] = extra_rec[role]["status"]
    if not found:
        return extra_rec
    return _merge(rec, extra_rec)


def make_record(parent_id: int, take_id: int, stop_id: int) -> dict[str, dict[str, Any]]:
    rec = _blank()
    rec["parent"]["order_id"] = _as_int(parent_id)
    rec["take_profit"]["order_id"] = _as_int(take_id)
    rec["stop_loss"]["order_id"] = _as_int(stop_id)
    return rec


def save_record(store, draft_id: str, rec: dict[str, dict[str, Any]]) -> None:
    """把三条腿写进列和 extra。主单号同时写回 ib_order_id，避免被子单盖掉。"""
    draft = store.get_draft(draft_id)
    if draft is None:
        raise KeyError(draft_id)
    extra = dict(draft.extra or {})
    stored: dict[str, dict[str, Any]] = {}
    for role in ROLES:
        item = rec.get(role) or {}
        stored[role] = {
            "order_id": _as_int(item.get("order_id")),
            "perm_id": _as_int(item.get("perm_id")),
            "status": str(item.get("status") or ""),
        }
    extra["bracket"] = True
    extra["bracket_ids"] = stored
    take = stored["take_profit"]["order_id"]
    stop = stored["stop_loss"]["order_id"]
    if take and stop:
        extra["child_order_ids"] = [take, stop]
    else:
        extra.pop("child_order_ids", None)
    parent = stored["parent"]["order_id"]
    now = store._now()
    with transaction(store.conn):
        store.conn.execute(
            """
            UPDATE drafts SET
                parent_order_id = ?, parent_perm_id = ?,
                take_profit_order_id = ?, take_profit_perm_id = ?,
                stop_loss_order_id = ?, stop_loss_perm_id = ?,
                extra_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                parent or None,
                stored["parent"]["perm_id"] or None,
                take or None,
                stored["take_profit"]["perm_id"] or None,
                stop or None,
                stored["stop_loss"]["perm_id"] or None,
                dumps(extra),
                now,
                draft_id,
            ),
        )
        if parent:
            store.conn.execute(
                "UPDATE drafts SET ib_order_id = ? WHERE id = ?",
                (parent, draft_id),
            )


def child_order_ids(record: dict[str, dict[str, Any]] | None) -> list[int]:
    if not record:
        return []
    out = []
    for role in ("take_profit", "stop_loss"):
        oid = _as_int(record[role]["order_id"])
        if oid:
            out.append(oid)
    return out


def children_need_cancel(draft) -> bool:
    """主单已经成交、子单还可能挂着。没有状态就当作还在。"""
    extra = getattr(draft, "extra", None) or {}
    raw = extra.get("bracket_ids")
    if isinstance(raw, dict) and raw:
        pending = False
        saw = False
        for role in ("take_profit", "stop_loss"):
            item = raw.get(role)
            if not isinstance(item, dict):
                continue
            if not _as_int(item.get("order_id")):
                continue
            saw = True
            status = str(item.get("status") or "").lower()
            if status not in _CLOSED_LEG:
                pending = True
        if saw:
            return pending
    children = [_as_int(item) for item in (extra.get("child_order_ids") or [])]
    return any(item > 0 for item in children)


def confirm_labels(conn: sqlite3.Connection, draft) -> set[str]:
    labels: set[str] = set()
    if getattr(draft, "ib_order_id", None):
        labels.add(str(int(draft.ib_order_id)))
    record = read_record(conn, draft)
    if not record:
        return labels
    for role in ROLES:
        oid = _as_int(record[role]["order_id"])
        if oid:
            labels.add(str(oid))
    return labels


def _side(value: str) -> str:
    text = (value or "").upper()
    if text in {"BOT", "BUY"}:
        return "BUY"
    if text in {"SLD", "SELL"}:
        return "SELL"
    return text


def classify(record: dict[str, dict[str, Any]] | None, draft, order) -> str | None:
    """这张回报属于哪一条腿。认不出但是卖出子单时返回 child，调用方不得改主单号。"""
    oid = _as_int(getattr(order, "ib_order_id", 0))
    pid = _as_int(getattr(order, "perm_id", 0))
    if record:
        for role in ROLES:
            if oid and _as_int(record[role]["order_id"]) == oid:
                return role
            if pid and _as_int(record[role]["perm_id"]) == pid:
                return role
    children = child_order_ids(record)
    if not children:
        children = [_as_int(item) for item in ((getattr(draft, "extra", None) or {}).get("child_order_ids") or [])]
        children = [item for item in children if item > 0]
    if oid and len(children) >= 1 and oid == children[0]:
        return "take_profit"
    if oid and len(children) >= 2 and oid == children[1]:
        return "stop_loss"
    parent = _as_int(record["parent"]["order_id"]) if record else 0
    stored = _as_int(getattr(draft, "ib_order_id", 0))
    if not parent and stored and stored not in children:
        parent = stored
    if oid and parent and oid == parent:
        return "parent"
    expected_child_side = "BUY" if _side(getattr(draft, "side", "")) == "SELL" else "SELL"
    if is_bracket_draft(draft) and oid and parent and oid != parent and _side(getattr(order, "side", "")) == expected_child_side:
        return "child"
    if is_bracket_draft(draft) and oid and oid in children:
        return "child"
    return None


def note_observed_leg(store, draft, order) -> str | None:
    """记下这条腿的订单号、permId 和状态。子单不会改掉主单的 ib_order_id。"""
    record = read_record(store.conn, draft)
    role = classify(record, draft, order)
    if role is None:
        return None
    if record is None or role == "child":
        return role
    oid = _as_int(getattr(order, "ib_order_id", 0))
    pid = _as_int(getattr(order, "perm_id", 0))
    status = str(getattr(order, "status", "") or "")
    leg = record[role]
    dirty = False
    if oid and not leg["order_id"]:
        leg["order_id"] = oid
        dirty = True
    if pid and leg["perm_id"] != pid:
        leg["perm_id"] = pid
        dirty = True
    if status and leg["status"] != status:
        leg["status"] = status
        dirty = True
    parent = _as_int(record["parent"]["order_id"])
    if parent and _as_int(getattr(draft, "ib_order_id", 0)) != parent:
        dirty = True
    if dirty:
        save_record(store, draft.id, record)
    return role


def amend_role(record: dict[str, dict[str, Any]] | None, credential: dict) -> str:
    """点名某条腿或给定子腿 order_id 时精确匹配；传错订单号或独立 OCA 未点名时不回退成主单。"""
    named = _LEG_ALIASES.get(str(credential.get("leg") or "").strip())
    if named:
        return named
    if not record:
        return "parent"
    explicit_oid = 0
    for key in ("order_id", "ib_order_id", "leg_order_id"):
        oid = _as_int(credential.get(key))
        if not oid:
            continue
        explicit_oid = oid
        for role in ROLES:
            if _as_int(record[role]["order_id"]) == oid:
                return role
    if explicit_oid:
        return ""
    if not _as_int(record["parent"]["order_id"]):
        return ""
    return "parent"


def extra_leg(draft, role: str) -> dict | None:
    want = "stop" if role == "stop_loss" else role
    for leg in (getattr(draft, "extra", None) or {}).get("legs") or []:
        if str(leg.get("role") or "") == want:
            return dict(leg)
    mapped = _EXTRA_ROLE.get(want)
    if mapped and mapped != role:
        return extra_leg(draft, mapped)
    return None


def mark_legs_cancel_sent(store, draft_id: str, order_ids: list[int]) -> None:
    draft = store.get_draft(draft_id)
    if draft is None:
        return
    record = read_record(store.conn, draft)
    if not record:
        return
    wanted = {int(item) for item in order_ids}
    dirty = False
    for role in ROLES:
        oid = _as_int(record[role]["order_id"])
        if oid and oid in wanted and record[role]["status"] != "cancel_sent":
            record[role]["status"] = "cancel_sent"
            dirty = True
    if dirty:
        save_record(store, draft_id, record)


def role_of_order_id(conn: sqlite3.Connection, draft, order_id: int) -> str:
    record = read_record(conn, draft)
    oid = _as_int(order_id)
    if record and oid:
        for role in ROLES:
            if _as_int(record[role]["order_id"]) == oid:
                return role
    children = [_as_int(item) for item in ((getattr(draft, "extra", None) or {}).get("child_order_ids") or [])]
    if oid and len(children) >= 1 and oid == children[0]:
        return "take_profit"
    if oid and len(children) >= 2 and oid == children[1]:
        return "stop_loss"
    return "parent"


def _parent_from_submit_log(conn: sqlite3.Connection, draft_id: str, children: set[int]) -> int:
    try:
        rows = conn.execute(
            """
            SELECT ib_order_id FROM submit_log
            WHERE draft_id = ? AND action = 'place' AND status = 'Submitted'
            ORDER BY id
            """,
            (draft_id,),
        ).fetchall()
    except sqlite3.OperationalError:
        return 0
    for row in rows:
        oid = _as_int(row["ib_order_id"])
        if oid and oid not in children:
            return oid
    return 0


def backfill_bracket_columns(conn: sqlite3.Connection) -> None:
    """旧行：主单号若已被子单盖掉，从报单日志里的主单号填回。普通草稿不动。"""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(drafts)")}
    if "parent_order_id" not in cols:
        return
    rows = conn.execute(
        "SELECT id, ib_order_id, extra_json, parent_order_id FROM drafts"
    ).fetchall()
    for row in rows:
        if _as_int(row["parent_order_id"]):
            continue
        extra = loads(row["extra_json"])
        parsed = _from_extra(extra)
        if parsed is None:
            continue
        take = _as_int(parsed["take_profit"]["order_id"])
        stop = _as_int(parsed["stop_loss"]["order_id"])
        parent = _as_int(parsed["parent"]["order_id"])
        stored = _as_int(row["ib_order_id"])
        children = {item for item in (take, stop) if item}
        if not parent:
            if stored and stored not in children:
                parent = stored
            elif stored and stored in children:
                parent = _parent_from_submit_log(conn, str(row["id"]), children)
        if not parent and not take and not stop:
            continue
        parsed["parent"]["order_id"] = parent
        parsed["take_profit"]["order_id"] = take
        parsed["stop_loss"]["order_id"] = stop
        extra["bracket"] = True
        extra["bracket_ids"] = parsed
        if take and stop:
            extra["child_order_ids"] = [take, stop]
        conn.execute(
            """
            UPDATE drafts SET
                parent_order_id = ?, parent_perm_id = ?,
                take_profit_order_id = ?, take_profit_perm_id = ?,
                stop_loss_order_id = ?, stop_loss_perm_id = ?,
                extra_json = ?
            WHERE id = ?
            """,
            (
                parent or None,
                _as_int(parsed["parent"]["perm_id"]) or None,
                take or None,
                _as_int(parsed["take_profit"]["perm_id"]) or None,
                stop or None,
                _as_int(parsed["stop_loss"]["perm_id"]) or None,
                dumps(extra),
                row["id"],
            ),
        )
        if parent and stored in children:
            conn.execute(
                "UPDATE drafts SET ib_order_id = ? WHERE id = ?",
                (parent, row["id"]),
            )
