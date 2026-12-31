"""草稿和下单程序那份账对上号：发之前记下指令号，单号回来补进草稿，崩了凭指令号查回来。

这里只看账，不发单。「没发」只有账上写明了才算，查不到、打不开都当可能发了。
"""

from __future__ import annotations

import logging
import sqlite3
import time
from typing import Any

from ibkr_engine.constants import DraftState
from ibkr_engine.db import transaction
from ibkr_engine.models import ObservedOrder
from ibkr_engine.orderd import ledger as L
from ibkr_engine.trading.bracket import make_record, read_record, save_record

log = logging.getLogger("ibkr_engine.handover")

_OPEN = (DraftState.SUBMITTING.value, DraftState.SUBMITTED.value, DraftState.PARTIAL_FILL.value)
_FLAGS = ("reconcile_required", "reconcile_reason", "reconcile_since", "reconcile_base_seq", "submit_transport_error")


def begin(store: Any, draft_id: str, cmd_id: str, roles: list[str], fields: dict[str, Any]) -> None:
    """先存指令号，再把单写进指令表。两步中间崩了，重启时凭它反查。"""
    extra = {**(store.get_draft(draft_id).extra or {}), **fields}
    extra["order_cmd"] = {"id": cmd_id, "roles": list(roles), "at": time.time(), "filled": False}
    store.set_extra(draft_id, extra)


def waiting_for_ids(draft: Any) -> bool:
    """单号还没补回来。这时按草稿号认单，会把止盈止损当成主单。"""
    cmd = (draft.extra or {}).get("order_cmd") or {}
    return bool(cmd) and not cmd.get("filled")


def handing(draft: Any) -> bool:
    """正在交出去。这一会儿到的消息先不动草稿，免得和提交那条线抢；办完后 _catch_up 照账本补上。"""
    return waiting_for_ids(draft) or draft.state == DraftState.SUBMITTING and bool((draft.extra or {}).get("order_cmd"))


def in_hand(store: Any) -> bool:
    """有草稿正在交出去。这一会儿到的成交先不记，下一轮再记，免得认不出是谁的。"""
    rows = store.conn.execute("SELECT id FROM drafts WHERE state=?", (DraftState.SUBMITTING.value,)).fetchall()
    return any(handing(store.get_draft(r["id"])) for r in rows)


def fill_order_ids(store: Any, draft_id: str, order_ids: list[int]) -> int:
    """把单号补进草稿，返回主单号（没有主单的一组，返回第一张）。"""
    draft = store.get_draft(draft_id)
    extra = dict(draft.extra or {})
    cmd = dict(extra["order_cmd"])
    by_role = dict(zip(cmd["roles"], order_ids, strict=False))
    main = int(by_role.get("parent") or order_ids[0])
    with transaction(store.conn):
        store.conn.execute(
            "UPDATE drafts SET ib_order_id=?, updated_at=? WHERE id=? AND coalesce(ib_order_id, 0)=0", (main, store._now(), draft_id)
        )
    if len(cmd["roles"]) > 1:
        rec = read_record(store.conn, draft) or make_record(0, 0, 0)
        for role, oid in by_role.items():
            rec[role]["order_id"] = int(oid)
        save_record(store, draft_id, rec)
        extra = dict(store.get_draft(draft_id).extra or {})
    extra["order_cmd"] = {**cmd, "filled": True}
    store.set_extra(draft_id, extra)
    return main


def forget(store: Any, draft_id: str) -> None:
    """账上写明没发，这次的指令号就作废，草稿可以重来。"""
    extra = dict(store.get_draft(draft_id).extra or {})
    for key in ("order_cmd", "oca_group", "oca_pair", *_FLAGS):
        extra.pop(key, None)
    store.set_extra(draft_id, extra)


def settle(store: Any, ledger: L.Ledger | None, *, startup: bool = False) -> int:
    """单号没补、结果说不清的草稿，照账本收尾。返回收了几张。"""
    rows = store.conn.execute(f"SELECT id FROM drafts WHERE state IN ({','.join('?' * len(_OPEN))})", _OPEN).fetchall()
    done = 0
    for row in rows:
        draft = store.get_draft(row["id"])
        extra = draft.extra or {}
        if not extra.get("order_cmd") or draft.state == DraftState.SUBMITTING and not startup:
            continue  # 正在提交的由那次确认自己收尾
        try:
            if draft.state != DraftState.SUBMITTING and not extra.get("reconcile_required") and not waiting_for_ids(draft):
                done += _catch_up(store, ledger, draft) if ledger is not None else 0
            else:
                done += _settle_one(store, ledger, draft, startup)
        except sqlite3.Error:
            log.exception("指令表读不了，草稿 %s 留着待对账", draft.id)
            _hold(store, draft.id, "指令表打不开")
    return done


def _settle_one(store: Any, ledger: L.Ledger | None, draft: Any, startup: bool) -> int:
    done = _settle_by_ledger(store, ledger, draft, startup)
    _close_source(store, draft.id)
    return done


def _close_source(store: Any, draft_id: str) -> None:
    """从另一张草稿来的单，那张跟着走：发出去了就作废，说不清就锁住，没发成就放开。合天崩在中间也不会再点一次。"""
    draft = store.get_draft(draft_id)
    old = store.get_draft(str((draft.extra or {}).get("source_draft_id") or ""))
    if old is None or old.id == draft_id or old.state not in (DraftState.DRAFT, DraftState.PENDING_CONFIRM):
        return
    extra = dict(old.extra or {})
    extra.pop("frozen_by_reconcile_draft", None)
    if (draft.extra or {}).get("reconcile_required"):
        extra["frozen_by_reconcile_draft"] = draft_id
    if extra != old.extra:
        store.set_extra(old.id, extra)
    if draft.state in (DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED) and not (draft.extra or {}).get("reconcile_required"):
        store.transition(old.id, DraftState.VETOED, f"superseded:{draft_id}")


def _settle_by_ledger(store: Any, ledger: L.Ledger | None, draft: Any, startup: bool) -> int:
    if ledger is None:
        _hold(store, draft.id, "指令表打不开")
        return 0
    cmd = draft.extra["order_cmd"]
    if startup:
        ledger.void(cmd["id"], "合天重启，没发出去")
    row, legs = ledger.command(cmd["id"]), ledger.legs(cmd["id"])
    if ledger.surely_not_sent(cmd["id"]) if row is not None else ledger.born() <= cmd["at"]:
        forget(store, draft.id)
        if draft.state == DraftState.SUBMITTING:
            store.release_submit_claim(draft.id, "没发出去")
        else:
            store.transition(draft.id, DraftState.CANCELLED, "没发出去")
        return 1
    if not legs:
        _hold(store, draft.id, "发没发出去说不清")
        return 0
    main = fill_order_ids(store, draft.id, [x["order_id"] for x in legs]) if waiting_for_ids(draft) else int(draft.ib_order_id or 0)
    states = [x["state"] for x in legs]
    if len(legs) == len(cmd["roles"]) and all(s in (L.ACKED, L.FILLED, L.CANCELLED) for s in states) and any(s != L.CANCELLED for s in states):
        if draft.state == DraftState.SUBMITTING:
            store.transition(draft.id, DraftState.SUBMITTED, "照账本补回单号", ib_order_id=main)
        if states[0] == L.FILLED and cmd["roles"][0] == "parent":
            store.transition(draft.id, DraftState.FILLED, "账本里已成交", filled_qty=float(legs[0]["filled"] or draft.qty))
        _clear(store, draft.id)
        return 1
    if all(s in (L.REJECTED, L.NOT_SENT, L.CANCELLED) for s in states):
        why = next((x["note"] for x in legs if x["note"]), "")
        store.transition(draft.id, DraftState.CANCELLED, f"账本里已到头：{why}"[:200], ib_order_id=main, filled_qty=float(legs[0]["filled"] if cmd["roles"][0] == "parent" else sum(x["filled"] for x in legs)))
        _clear(store, draft.id, reject_reason=why)
        return 1
    _hold(store, draft.id, "只发了一半" if any(s in (L.ACKED, L.FILLED) for s in states) else "发没发出去说不清", main)
    return 0


_SAY = {L.FILLED: "Filled", L.CANCELLED: "Cancelled", L.REJECTED: "Inactive"}


def _catch_up(store: Any, ledger: L.Ledger, draft: Any) -> int:
    """单号还没补回来时到的消息认不出是哪张草稿，错过了就在这里照账本补上。"""
    rec = read_record(store.conn, draft) or {}
    known = {int(x["order_id"]): x["status"] for x in rec.values()}
    n = 0
    for leg in ledger.legs(draft.extra["order_cmd"]["id"]):
        say = _SAY.get(leg["state"])
        if say is None or known.get(leg["order_id"]) == say:
            continue
        filled = float(leg["filled"] or (draft.qty if leg["state"] == L.FILLED else 0))
        store.observe_order(
            ObservedOrder(leg["order_id"], "", "", 0.0, filled, 0.0, None, say, perm_id=leg["perm_id"], client_id=leg["client_id"], reject_reason=leg["note"] if leg["state"] == L.REJECTED else ""),
            engine_client_id=leg["client_id"],
        )
        n += 1
    return n


def _clear(store: Any, draft_id: str, **more: str) -> None:
    extra = {k: v for k, v in (store.get_draft(draft_id).extra or {}).items() if k not in _FLAGS}
    store.set_extra(draft_id, {**extra, **{k: v for k, v in more.items() if v}})


def _hold(store: Any, draft_id: str, why: str, main: int = 0) -> None:
    draft = store.get_draft(draft_id)
    extra = dict(draft.extra or {})
    extra.setdefault("reconcile_since", store._now())
    extra.setdefault("reconcile_base_seq", 0)
    extra.update(reconcile_required=True, reconcile_reason="partial_sent" if why == "只发了一半" else "startup_recovery", submit_transport_error=why)
    if why == "只发了一半":
        extra["oca_partial_sent" if extra.get("oca_pair") else "bracket_partial_sent"] = True
    if extra != draft.extra:
        store.set_extra(draft_id, extra)
    if draft.state == DraftState.SUBMITTING:
        store.transition(draft_id, DraftState.SUBMITTED, why, **({"ib_order_id": main} if main else {}))
