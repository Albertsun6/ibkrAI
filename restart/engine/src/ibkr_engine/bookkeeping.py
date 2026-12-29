"""统一财务记账总账/明细账引擎（ADR-0024 v11）：多归属零毁坏管理、唯一分润台账、同源总账与批量改归属。"""

from __future__ import annotations

import csv
import io
import math
import re
import sqlite3
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from ibkr_engine.atomic_json import safe_csv_cell
from ibkr_engine.db import dumps, transaction
from ibkr_engine.gifted_stock import gift_income_entries
from ibkr_engine.lot_pairing import EPS
from ibkr_engine.store_ledger_reports import normalize_utc_iso
from ibkr_engine.trade_time_analytics import ET, resolve_et_date_range
from ibkr_engine.owner_defaults import owner_defaults
from ibkr_engine.owner_change import record_owner_change_in_tx, snapshot_owner_state
from ibkr_engine.trader_reports import build_subbook_report, find_split_shared_targets, infer_us_trade_date

VALID_KINDS = frozenset({"expense", "dividend", "income", "payout"})
KIND_LABELS = {
    "expense": "费用",
    "dividend": "股息分红",
    "income": "收入",
    "payout": "已分配分润",
    "realized": "股票已实现盈亏",
    "unrealized": "股票未实现盈亏",
    "broker_cost": "资金与借券成本",
}
_BROKER_COST_CATS = frozenset({"资金与借券成本", "融资利息", "借券费", "利息"})
VALID_PERSON_ID_RE = re.compile(r"^(?:me|partner|p_[a-z0-9]{4,16})$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_AMOUNT = 1_000_000_000.0
MAX_FX_RATE = 10_000.0


class IdempotencyConflictError(ValueError):
    """同名幂等键请求负载与历史提交不一致时抛出（路由映射为 HTTP 409）。"""


def fetch_live_positions_safe(engine: Any) -> tuple[list[Any], bool, str]:
    """统一读取实盘持仓及估值可用性，防止 broker 瞬时异常静默降级为 $0 估值。"""
    broker = getattr(engine, "broker", None)
    if broker is not None and callable(getattr(broker, "is_connected", None)) and broker.is_connected():
        try:
            return list(broker.positions() or ()), True, ""
        except Exception:
            if callable(getattr(engine, "snapshot", None)):
                try:
                    snap = engine.snapshot() or {}
                    snap_pos = snap.get("positions")
                    if isinstance(snap_pos, (list, tuple)) and (len(snap_pos) > 0 or bool(snap.get("positions_fresh"))):
                        return list(snap_pos), True, ""
                except Exception:
                    pass
            return [], False, "实盘持仓读取失败，未实现估值暂不可用"
    if callable(getattr(engine, "snapshot", None)):
        try:
            snap = engine.snapshot() or {}
            return list(snap.get("positions") or ()), True, ""
        except Exception:
            return [], False, "账户快照读取失败，未实现估值暂不可用"
    return [], True, ""


def _now_iso(store: Any) -> str:
    fn = getattr(store, "_now_utc_z", None)
    if callable(fn):
        return str(fn())
    fn2 = getattr(store, "_now", None)
    if callable(fn2):
        return normalize_utc_iso(str(fn2()))
    return normalize_utc_iso(datetime.now(timezone.utc))


def _clean_text(raw: Any, max_len: int) -> str:
    text = str(raw or "").strip()
    text = re.sub(r"[\r\n\t]+", " ", text)
    return text[:max_len]


def _person_has_footprint(store: Any, pid: str) -> bool:
    checks = (
        ("SELECT 1 FROM bookkeeping_entries WHERE person_id = ? LIMIT 1", (pid,)),
        ("SELECT 1 FROM ledger_owner_assignments WHERE owner_id = ? LIMIT 1", (pid,)),
        ("SELECT 1 FROM exec_trader_assignments WHERE trader_id = ? LIMIT 1", (pid,)),
        ("SELECT 1 FROM trader_settlements WHERE trader_id = ? LIMIT 1", (pid,)),
        ("SELECT 1 FROM owner_default_history WHERE owner_id = ? LIMIT 1", (pid,)),
        ("SELECT 1 FROM manual_match_groups WHERE owner_id = ? LIMIT 1", (pid,)),
    )
    for sql, params in checks:
        if store.conn.execute(sql, params).fetchone() is not None:
            return True
    cfg = store.get_trader_config() if hasattr(store, "get_trader_config") else {}
    if cfg.get("default_trader") == pid or cfg.get("pre_start_trader") == pid:
        return True
    if pid in (cfg.get("symbol_defaults") or {}).values() or pid in (cfg.get("position_overrides") or {}).values():
        return True
    return False


def ensure_seeded_people(store: Any) -> None:
    """幂等初始化并迁移 v11 人员目录、默认归属与历史结算台账。"""
    if hasattr(store, "ensure_ledger_v11_migrated"):
        store.ensure_ledger_v11_migrated()
        return
    rows = store.conn.execute("SELECT id FROM bookkeeping_people").fetchall()
    if rows:
        return
    base = owner_defaults(store)
    now = _now_iso(store)
    with transaction(store.conn):
        store.conn.executemany(
            "INSERT OR IGNORE INTO bookkeeping_people(id, name, role, active, is_default, row_version, sort_order, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, ?, 1, ?, ?, ?)",
            [(pid, name, role, int(pid == base.default_trader), order, now, now) for pid, name, role, order in base.people],
        )


def list_people(store: Any, *, include_inactive: bool = True) -> list[dict[str, Any]]:
    ensure_seeded_people(store)
    sql = (
        "SELECT id, name, role, active, is_default, sort_order, created_at, updated_at "
        "FROM bookkeeping_people "
        + ("" if include_inactive else "WHERE active = 1 ")
        + "ORDER BY sort_order ASC, created_at ASC, id ASC"
    )
    rows = store.conn.execute(sql).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        pid = str(r["id"])
        builtin = pid in {"me", "partner"}
        is_def = bool(int(r["is_default"] or 0))
        can_del = (not builtin) and (not is_def) and (not _person_has_footprint(store, pid))
        out.append(
            {
                "id": pid,
                "name": str(r["name"]),
                "role": str(r["role"] or ""),
                "active": bool(int(r["active"] or 0)),
                "is_default": is_def,
                "builtin": builtin,
                "can_delete": can_del,
                "created_at": str(r["created_at"] or ""),
                "updated_at": str(r["updated_at"] or ""),
            }
        )
    return out


def add_person(store: Any, name: str, role: str = "") -> dict[str, Any]:
    ensure_seeded_people(store)
    clean_name = _clean_text(name, 24)
    if not clean_name:
        raise ValueError("归属名称不能为空")
    dup = store.conn.execute(
        "SELECT id FROM bookkeeping_people WHERE LOWER(TRIM(name)) = LOWER(?)", (clean_name,)
    ).fetchone()
    if dup is not None:
        raise ValueError(f"已存在同名归属：{clean_name}")
    clean_role = _clean_text(role, 24)
    pid = "p_" + uuid.uuid4().hex[:8]
    now = _now_iso(store)
    with transaction(store.conn):
        store.conn.execute(
            "INSERT INTO bookkeeping_people(id, name, role, active, is_default, row_version, sort_order, created_at, updated_at) "
            "VALUES (?, ?, ?, 1, 0, 1, 100, ?, ?)",
            (pid, clean_name, clean_role, now, now),
        )
    if hasattr(store, "_bump_ledger_rev"):
        store._bump_ledger_rev()
    return {
        "id": pid,
        "name": clean_name,
        "role": clean_role,
        "active": True,
        "is_default": False,
        "builtin": False,
        "can_delete": True,
        "created_at": now,
        "updated_at": now,
    }


def set_default_person(store: Any, person_id: str) -> dict[str, Any]:
    ensure_seeded_people(store)
    pid = store.set_default_trade_person(person_id) if hasattr(store, "set_default_trade_person") else person_id
    found = next((p for p in list_people(store, include_inactive=True) if p["id"] == pid), None)
    if found is None:
        raise KeyError("归属不存在")
    return found


def update_person(
    store: Any,
    person_id: str,
    *,
    name: str | None = None,
    role: str | None = None,
    active: bool | None = None,
    successor_id: str | None = None,
) -> dict[str, Any]:
    ensure_seeded_people(store)
    pid = str(person_id or "").strip()
    if not VALID_PERSON_ID_RE.match(pid):
        raise ValueError("归属标识无效")
    row = store.conn.execute(
        "SELECT id, name, role, active, is_default, row_version, created_at, updated_at "
        "FROM bookkeeping_people WHERE id = ?",
        (pid,),
    ).fetchone()
    if row is None:
        raise KeyError("归属不存在")

    cur_active = bool(int(row["active"] or 0))
    cur_default = bool(int(row["is_default"] or 0))
    next_name = str(row["name"])
    if name is not None:
        cleaned = _clean_text(name, 24)
        if not cleaned:
            raise ValueError("归属名称不能为空")
        dup = store.conn.execute(
            "SELECT id FROM bookkeeping_people WHERE LOWER(TRIM(name)) = LOWER(?) AND id != ?",
            (cleaned, pid),
        ).fetchone()
        if dup is not None:
            raise ValueError(f"已存在同名归属：{cleaned}")
        next_name = cleaned
    next_role = str(row["role"] or "") if role is None else _clean_text(role, 24)
    next_active = cur_active if active is None else bool(active)
    if pid == "me" and not next_active:
        raise ValueError("主理账号不可停用")

    active_others = [
        str(r["id"])
        for r in store.conn.execute(
            "SELECT id FROM bookkeeping_people WHERE active = 1 AND id != ? ORDER BY sort_order ASC, id ASC",
            (pid,),
        ).fetchall()
    ]
    if not next_active and not active_others:
        raise ValueError("至少须保留一位启用中的归属")

    succ = None if successor_id is None else str(successor_id or "").strip()
    promote_succ = False
    if cur_active and not next_active and cur_default:
        if succ is None:
            succ = "me" if "me" in active_others else active_others[0]
        elif not succ or succ not in active_others:
            raise ValueError("停用当前默认归属时必须指定有效的继任默认归属")
        promote_succ = True
    elif succ and not next_active:
        if succ not in active_others:
            raise ValueError("指定的继任归属不存在或未启用")

    now = _now_iso(store)
    next_default = cur_default and next_active
    next_ver = int(row["row_version"] or 1) + 1
    with transaction(store.conn):
        store.conn.execute(
            "UPDATE bookkeeping_people SET name = ?, role = ?, active = ?, is_default = ?, row_version = ?, updated_at = ? "
            "WHERE id = ?",
            (next_name, next_role, 1 if next_active else 0, 1 if next_default else 0, next_ver, now, pid),
        )
        if promote_succ:
            store.conn.execute("UPDATE bookkeeping_people SET is_default = 0 WHERE id != ?", (succ,))
            store.conn.execute("UPDATE bookkeeping_people SET is_default = 1, updated_at = ? WHERE id = ?", (now, succ))
            store.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                "VALUES (?, 'default', '', ?, ?)",
                (now, succ, now),
            )
            store.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (succ,),
            )
        if not next_active:
            # 终止该停用归属名下尚在生效中的标的专属默认规则（历史时刻规则不受影响）
            sym_rows = store.conn.execute(
                "SELECT rule_key, owner_id FROM owner_default_history "
                "WHERE rule_kind = 'symbol_default' ORDER BY effective_from_ts ASC, id ASC"
            ).fetchall()
            latest_by_sym: dict[str, str] = {}
            for sr in sym_rows:
                latest_by_sym[str(sr["rule_key"] or "").upper()] = str(sr["owner_id"] or "")
            for sym_k, cur_o in latest_by_sym.items():
                if sym_k and cur_o == pid:
                    store.conn.execute(
                        "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                        "VALUES (?, 'symbol_default', ?, '', ?)",
                        (now, sym_k, now),
                    )

    if not next_active and hasattr(store, "get_trader_config") and hasattr(store, "set_meta"):
        cfg = store.get_trader_config()
        sdefs = dict(cfg.get("symbol_defaults") or {})
        changed_cfg = False
        for sk in list(sdefs.keys()):
            if sdefs.get(sk) == pid:
                sdefs.pop(sk, None)
                changed_cfg = True
        if changed_cfg:
            cfg["symbol_defaults"] = sdefs
            store.set_meta("trader.config", dumps(cfg))
    if hasattr(store, "_bump_ledger_rev"):
        store._bump_ledger_rev()

    return {
        "id": pid,
        "name": next_name,
        "role": next_role,
        "active": next_active,
        "is_default": next_default,
        "builtin": pid in {"me", "partner"},
        "can_delete": (pid not in {"me", "partner"}) and (not next_default) and (not _person_has_footprint(store, pid)),
        "created_at": str(row["created_at"] or ""),
        "updated_at": now,
    }


def delete_person(store: Any, person_id: str) -> bool:
    ensure_seeded_people(store)
    pid = str(person_id or "").strip()
    if not VALID_PERSON_ID_RE.match(pid):
        raise ValueError("归属标识无效")
    if pid in {"me", "partner"}:
        raise ValueError("内置归属禁止物理删除，仅可改名或停用")
    row = store.conn.execute("SELECT id, is_default FROM bookkeeping_people WHERE id = ?", (pid,)).fetchone()
    if row is None:
        raise KeyError("归属不存在")
    if int(row["is_default"] or 0) == 1:
        raise ValueError("默认归属不可物理删除，请先切换默认归属后再处理")
    if _person_has_footprint(store, pid):
        raise ValueError("该归属已有历史流水、规则或设置足迹，禁止物理删除；请使用「停用」保留历史账目")
    with transaction(store.conn):
        cur = store.conn.execute("DELETE FROM bookkeeping_people WHERE id = ?", (pid,))
    if cur.rowcount:
        if hasattr(store, "_bump_ledger_rev"):
            store._bump_ledger_rev()
        return True
    return False


def add_bookkeeping_entry(
    store: Any,
    *,
    entry_date: str,
    kind: str,
    category: str = "",
    person_id: str = "",
    symbol: str = "",
    currency: str = "USD",
    fx_rate: float = 1.0,
    raw_amount: float,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    ensure_seeded_people(store)
    k = str(kind or "").strip().lower()
    if k not in VALID_KINDS:
        raise ValueError(f"不支持的记账类型：{kind}")

    edate = str(entry_date or "").strip()[:10]
    if not DATE_RE.match(edate):
        edate = datetime.now(ET).date().isoformat()
    else:
        try:
            date.fromisoformat(edate)
        except ValueError as exc:
            raise ValueError("记账日期格式无效") from exc

    pid = str(person_id or "").strip()
    if not pid:
        pid = store.get_default_trade_person() if hasattr(store, "get_default_trade_person") else "me"
    if not VALID_PERSON_ID_RE.match(pid):
        raise ValueError("归属标识无效")
    found = store.conn.execute("SELECT id, active FROM bookkeeping_people WHERE id = ?", (pid,)).fetchone()
    if found is None or int(found["active"] or 0) != 1:
        raise ValueError("所选归属不存在或已停用")

    try:
        raw_val = float(raw_amount)
    except (TypeError, ValueError) as exc:
        raise ValueError("金额必须是有效数字") from exc
    if not math.isfinite(raw_val) or raw_val < 0.005 or raw_val > MAX_AMOUNT:
        raise ValueError("金额须为大于 0 的有限数字且在合理范围内")

    try:
        fx = float(fx_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("汇率必须是有效数字") from exc
    if not math.isfinite(fx) or fx <= 0 or fx > MAX_FX_RATE:
        raise ValueError("汇率须为有限正数")

    ccy = _clean_text(currency, 8).upper() or "USD"
    if ccy == "USD":
        fx = 1.0
    base_abs = round(abs(raw_val) * fx, 2)
    if base_abs <= 0:
        raise ValueError("折算入账金额不能为 0")
    signed_usd = -base_abs if k == "expense" else base_abs

    cat = _clean_text(category, 24) or KIND_LABELS[k]
    sym = re.sub(r"[^A-Z0-9.\-]", "", str(symbol or "").strip().upper())[:16]
    clean_note = _clean_text(note, 160)
    idem = _clean_text(idempotency_key, 80)

    def _check_replay() -> dict[str, Any] | None:
        if not idem:
            return None
        prev = store.conn.execute(
            "SELECT id, entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at "
            "FROM bookkeeping_entries WHERE idempotency_key = ?",
            (idem,),
        ).fetchone()
        if prev is None:
            return None
        same = (
            str(prev["entry_date"]) == edate
            and str(prev["kind"]) == k
            and str(prev["category"] or "") == cat
            and str(prev["person_id"]) == pid
            and str(prev["symbol"] or "") == sym
            and str(prev["currency"] or "USD") == ccy
            and abs(float(prev["raw_amount"] or 0.0) - round(abs(raw_val), 4)) < 1e-4
            and abs(float(prev["amount_usd"] or 0.0) - signed_usd) < 0.01
            and str(prev["note"] or "") == clean_note
        )
        if not same:
            raise IdempotencyConflictError("幂等键冲突：请勿使用相同密钥提交不同内容")
        return {
            "id": int(prev["id"]),
            "entry_date": str(prev["entry_date"]),
            "kind": str(prev["kind"]),
            "kind_zh": KIND_LABELS.get(str(prev["kind"]), str(prev["kind"])),
            "category": str(prev["category"] or ""),
            "person_id": str(prev["person_id"]),
            "symbol": str(prev["symbol"] or ""),
            "currency": str(prev["currency"] or "USD"),
            "fx_rate": float(prev["fx_rate"] or 1.0),
            "raw_amount": float(prev["raw_amount"] or 0.0),
            "amount_usd": float(prev["amount_usd"] or 0.0),
            "note": str(prev["note"] or ""),
            "created_at": str(prev["created_at"] or ""),
            "updated_at": str(prev["updated_at"] or ""),
            "idempotent_replay": True,
        }

    now = _now_iso(store)
    try:
        with transaction(store.conn):
            replay = _check_replay()
            if replay is not None:
                return replay
            cur = store.conn.execute(
                "INSERT INTO bookkeeping_entries("
                "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, "
                "idempotency_key, row_version, created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (edate, k, cat, pid, sym, ccy, fx, round(abs(raw_val), 4), signed_usd, clean_note, idem, now, now),
            )
            rid = int(cur.lastrowid or 0)
    except sqlite3.IntegrityError as exc:
        replay = _check_replay()
        if replay is not None:
            return replay
        raise ValueError(f"写入记账分录冲突：{exc}") from exc
    if hasattr(store, "_bump_ledger_rev"):
        store._bump_ledger_rev()

    return {
        "id": rid,
        "entry_date": edate,
        "kind": k,
        "kind_zh": KIND_LABELS[k],
        "category": cat,
        "person_id": pid,
        "symbol": sym,
        "currency": ccy,
        "fx_rate": fx,
        "raw_amount": round(abs(raw_val), 4),
        "amount_usd": signed_usd,
        "note": clean_note,
        "created_at": now,
        "updated_at": now,
    }


def delete_bookkeeping_entry(store: Any, entry_id: int) -> bool:
    ensure_seeded_people(store)
    eid = int(entry_id)
    with transaction(store.conn):
        cur = store.conn.execute("DELETE FROM bookkeeping_entries WHERE id = ?", (eid,))
    if cur.rowcount:
        if hasattr(store, "_bump_ledger_rev"):
            store._bump_ledger_rev()
        return True
    return False


def list_bookkeeping_entries(store: Any) -> list[dict[str, Any]]:
    ensure_seeded_people(store)
    rows = store.conn.execute(
        "SELECT id, entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, "
        "note, legacy_settlement_id, superseded_by_key, needs_review, created_at, updated_at "
        "FROM bookkeeping_entries ORDER BY entry_date DESC, id DESC"
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "entry_date": str(r["entry_date"]),
            "kind": str(r["kind"]),
            "kind_zh": KIND_LABELS.get(str(r["kind"]), str(r["kind"])),
            "category": str(r["category"] or ""),
            "person_id": str(r["person_id"] or ""),
            "symbol": str(r["symbol"] or ""),
            "currency": str(r["currency"] or "USD"),
            "fx_rate": float(r["fx_rate"] or 1.0),
            "raw_amount": float(r["raw_amount"] or 0.0),
            "amount_usd": float(r["amount_usd"] or 0.0),
            "note": str(r["note"] or ""),
            "legacy_settlement_id": int(r["legacy_settlement_id"]) if r["legacy_settlement_id"] is not None else None,
            "superseded_by_key": str(r["superseded_by_key"] or ""),
            "needs_review": bool(int(r["needs_review"] or 0)),
            "created_at": str(r["created_at"] or ""),
            "updated_at": str(r["updated_at"] or ""),
        }
        for r in rows
    ]


def batch_update_entry_owners(
    store: Any,
    *,
    targets: list[dict[str, Any]] | list[tuple[str, str]],
    owner_id: str,
    raw_executions: list[Any] | tuple[Any, ...] = (),
    manual_pairings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """统一批量变更归属：覆盖人工分录/分润 (`bk`)、成交/反手平仓腿 (`exec`/`close_leg`) 与 Flex 分红/借券/利息 (`div`/`bf`/`int`)，严格拒绝只读行。"""
    ensure_seeded_people(store)
    oid = str(owner_id or "").strip()
    if not VALID_PERSON_ID_RE.match(oid):
        raise ValueError("归属标识无效")
    prow = store.conn.execute("SELECT id, name, active FROM bookkeeping_people WHERE id = ?", (oid,)).fetchone()
    if prow is None or int(prow["active"] or 0) != 1:
        raise ValueError("目标归属不存在或已停用")

    parsed: list[tuple[str, str]] = []
    for item in targets or ():
        if isinstance(item, dict):
            tk = str(item.get("kind") or item.get("target_kind") or "").strip().lower()
            tid = str(item.get("id") or item.get("target_id") or "").strip()
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            tk = str(item[0] or "").strip().lower()
            tid = str(item[1] or "").strip()
        else:
            raise ValueError("批量改归属目标格式错误")
        if tk not in {"bk", "exec", "close_leg", "div", "bf", "int", "pos", "manual_match"} or not tid:
            raise ValueError(f"只读汇总或不支持改归属的项目：{tk}:{tid}")
        parsed.append((tk, tid))

    if not parsed:
        raise ValueError("请先勾选需要修改归属的条目")

    exec_set = {
        str((r if isinstance(r, dict) else {}).get("exec_id") or "").strip()
        for r in (raw_executions or ())
        if str((r if isinstance(r, dict) else {}).get("exec_id") or "").strip()
    }
    now = _now_iso(store)
    updated_bk = 0
    updated_pos = 0
    updated_mm = 0
    ledger_targets: list[tuple[str, str]] = []

    with transaction(store.conn):
        blocked_split = find_split_shared_targets(store, [(tk, tid) for tk, tid in parsed if tk in {"div", "bf"}])
        if blocked_split:
            raise ValueError("跨多归属按持仓拆分的分红或借券费不支持单腿改属")
        # 仅在整批全部校验并落表成功后才递增内存账本版本，避免中途抛错污染 _trader_method_rev
        prev_rev, owners_before = getattr(store, "_trader_method_rev", 0), snapshot_owner_state(store)
        try:
            for tk, tid in parsed:
                if tk == "bk":
                    num_str = tid[3:] if tid.startswith("bk:") else tid
                    if not num_str.isdigit():
                        raise ValueError(f"非法的手工分录主键：{tid}")
                    rid = int(num_str)
                    cur = store.conn.execute(
                        "UPDATE bookkeeping_entries SET person_id = ?, row_version = row_version + 1, updated_at = ? WHERE id = ?",
                        (oid, now, rid),
                    )
                    if not cur.rowcount:
                        raise ValueError(f"记账分录不存在：{rid}")
                    updated_bk += 1
                elif tk == "pos":
                    if not hasattr(store, "save_trader_config"):
                        raise ValueError("不支持持仓覆写归属")
                    store.save_trader_config({"position_override": {"symbol": tid, "trader_id": oid}})
                    updated_pos += 1
                elif tk == "div":
                    if store.conn.execute("SELECT 1 FROM flex_dividends WHERE div_key = ?", (tid,)).fetchone() is None:
                        raise ValueError(f"分红凭证不存在：{tid}")
                    ledger_targets.append((tk, tid))
                elif tk == "bf":
                    if store.conn.execute("SELECT 1 FROM flex_borrow_fees WHERE fee_key = ?", (tid,)).fetchone() is None:
                        raise ValueError(f"借券费凭证不存在：{tid}")
                    ledger_targets.append((tk, tid))
                elif tk == "int":
                    if store.conn.execute("SELECT 1 FROM flex_interest_vouchers WHERE interest_key = ? AND superseded = 0", (tid,)).fetchone() is None:
                        raise ValueError(f"利息凭证不存在或已被覆盖：{tid}")
                    ledger_targets.append((tk, tid))
                elif tk in {"exec", "close_leg"}:
                    ledger_targets.append((tk, tid))
                elif tk == "manual_match":
                    if not hasattr(store, "update_manual_match_group_owner_in_tx"):
                        raise ValueError("不支持修改人工匹配组归属")
                    rc = store.update_manual_match_group_owner_in_tx(tid, oid, now)
                    if not rc:
                        raise ValueError(f"人工匹配组不存在：{tid}")
                    updated_mm += 1

            if ledger_targets:
                store.assign_ledger_owners(ledger_targets, oid)
                exec_only_ids = [tid for tk, tid in ledger_targets if tk in {"exec", "close_leg"}]
                if exec_only_ids:
                    from ibkr_engine.manual_matching import sync_exclusive_manual_groups_for_exec_owners

                    updated_mm += sync_exclusive_manual_groups_for_exec_owners(store, exec_only_ids, oid, raw_executions, now)
            change_id = record_owner_change_in_tx(store, owners_before, oid, now)
        except Exception:
            if hasattr(store, "_trader_method_rev"):
                store._trader_method_rev = prev_rev
            if hasattr(store, "_trader_checked_tc"):
                store._trader_checked_tc = -1
            raise

    if (updated_bk or updated_mm) and not ledger_targets and not updated_pos and hasattr(store, "_bump_ledger_rev"):
        store._bump_ledger_rev()

    return {
        "ok": True,
        "owner_id": oid,
        "owner_name": str(prow["name"]),
        "updated_count": updated_bk + updated_pos + updated_mm + len(ledger_targets),
        "change_id": change_id,
    }


def _match_text(q_up: str, *fields: str) -> bool:
    if not q_up:
        return True
    return any(q_up in str(f or "").upper() for f in fields)


def build_bookkeeping_summary(
    *,
    store: Any,
    raw_executions: list[Any] | tuple[Any, ...],
    manual_pairings: list[dict[str, Any]] | None,
    borrow_fees: list[dict[str, Any]] | None = None,
    flex_dividends: list[dict[str, Any]] | None = None,
    interest_vouchers: list[dict[str, Any]] | None = None,
    live_positions: list[Any] | None = None,
    preset: str = "",
    start_str: str = "",
    end_str: str = "",
    person_filter: str = "all",
    kind_filter: str = "all",
    query: str = "",
    now_utc: datetime | None = None,
    valuation_available: bool = True,
    valuation_error: str = "",
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """统一财务总账与明细账：以报告引擎为单一交易真值，同源汇总股息/借券/利息/费用/分润，零重复扣减。"""
    ensure_seeded_people(store)
    people = list_people(store, include_inactive=True)
    people_names = {p["id"]: p["name"] for p in people}
    default_owner = store.get_default_trade_person() if hasattr(store, "get_default_trade_person") else "me"
    all_entries = list_bookkeeping_entries(store)
    divs_raw = list(flex_dividends) if flex_dividends is not None else (
        store.list_flex_dividends() if hasattr(store, "list_flex_dividends") else []
    )
    ints_raw = list(interest_vouchers) if interest_vouchers is not None else (
        store.list_flex_interest_vouchers() if hasattr(store, "list_flex_interest_vouchers") else []
    )
    borrows_raw = list(borrow_fees) if borrow_fees is not None else (
        store.list_flex_borrow_fees() if hasattr(store, "list_flex_borrow_fees") else []
    )

    now_et_day = (now_utc or datetime.now(timezone.utc)).astimezone(ET).date()
    cand_dates = [e["entry_date"] for e in all_entries if e["entry_date"]]
    for dv in divs_raw:
        d = str(dv.get("pay_date") or dv.get("report_date") or "")[:10]
        if DATE_RE.match(d):
            cand_dates.append(d)
    for bf in borrows_raw:
        d = str(bf.get("value_date") or "")[:10]
        if DATE_RE.match(d):
            cand_dates.append(d)
    for iv in ints_raw:
        for fk in ("to_date", "post_date", "from_date"):
            d = str(iv.get(fk) or "")[:10]
            if DATE_RE.match(d):
                cand_dates.append(d)
    for ex in raw_executions or ():
        d_raw = ex if isinstance(ex, dict) else {}
        # 和明细同一个交易日口径：周末成交算下周一，区间要延到那天才看得到
        td = infer_us_trade_date(d_raw)
        if DATE_RE.match(td):
            cand_dates.append(td)

    earliest = date.fromisoformat(min(cand_dates)) if cand_dates else now_et_day
    cutoff = max(now_et_day, date.fromisoformat(max(cand_dates))) if cand_dates else now_et_day
    start_iso, end_iso, resolved_preset = resolve_et_date_range(
        preset or ("month" if not start_str and not end_str else "custom"),
        start_str,
        end_str,
        cutoff_date=cutoff,
        earliest_date=earliest,
    )

    pf = str(person_filter if person_filter is not None else "all").strip() or "all"
    cfg = store.get_trader_config() if hasattr(store, "get_trader_config") else {}
    assignments = store.list_ledger_owner_assignments() if hasattr(store, "list_ledger_owner_assignments") else {}
    default_history = store.get_owner_default_history() if hasattr(store, "get_owner_default_history") else []
    int_summary = store.get_interest_summary() if hasattr(store, "get_interest_summary") else {}
    mm_groups = (
        list(manual_match_groups)
        if manual_match_groups is not None
        else (store.list_manual_match_groups() if hasattr(store, "list_manual_match_groups") else [])
    )

    mm_sig = tuple((str(g.get("match_id") or ""), str(g.get("owner_id") or "")) for g in mm_groups)
    sub_cache_key = (
        (
            (id(store), store.executions_stamp(), store.manual_pairings_stamp()),
            store.trader_report_stamp(),
            (len(raw_executions or ()), len(manual_pairings or ()), mm_sig, len(borrows_raw), len(divs_raw)),
        )
        if (
            hasattr(store, "executions_stamp")
            and hasattr(store, "manual_pairings_stamp")
            and hasattr(store, "trader_report_stamp")
        )
        else None
    )
    sub = build_subbook_report(
        raw_executions=raw_executions,
        manual_pairings=manual_pairings,
        manual_match_groups=mm_groups,
        assignments=assignments,
        trader_config=cfg,
        settlements=[],
        borrow_fees=borrows_raw,
        interest_summary=int_summary,
        interest_vouchers=ints_raw,
        flex_dividends=divs_raw,
        people=people,
        default_history=default_history,
        default_owner=default_owner,
        live_positions=live_positions,
        start_str=start_iso,
        end_str=end_iso,
        trader_filter=pf,
        cache_key=sub_cache_key,
    )

    # 1. 股票已实现与未实现取自唯一真值 subbook（绝不再二次叠加借券费！）
    owner_card = sub["cards"].get(pf) or sub["cards"]["all"]
    stocks_realized_usd = round(float(owner_card.get("trade_net_pnl_usd") or 0.0), 2)
    stock_unrealized_usd: float | None = (
        round(float(owner_card.get("unrealized_pnl_usd") or 0.0), 2) if valuation_available else None
    )
    borrow_auto_usd = round(float(owner_card.get("borrow_fee_usd") or 0.0), 2)

    # 2. Flex 分红与利息凭证（按区间与归属筛选；待复核重叠利息暂不计入确认总额）
    win_divs = [
        d
        for d in (sub.get("allocated_dividends") or ())
        if (pf == "all" or d.get("trader_id") == pf)
    ]
    flex_div_usd = round(sum(float(d.get("amount_usd") or 0.0) for d in win_divs), 2)

    non_sup_vouchers = [v for v in ints_raw if not v.get("superseded")]
    win_int_vouchers: list[dict[str, Any]] = []
    for v in non_sup_vouchers:
        vkey = str(v.get("interest_key") or "")
        vdate = str(v.get("to_date") or v.get("post_date") or "")[:10]
        if vdate and not (start_iso <= vdate <= end_iso):
            continue
        vid_owner = assignments.get(("int", vkey)) or ("me" if "me" in people_names else default_owner)
        if pf == "all" or vid_owner == pf:
            win_int_vouchers.append(dict(v, trader_id=vid_owner, trader_name=people_names.get(vid_owner, vid_owner), entry_date=vdate or end_iso))
    flex_int_usd = round(
        sum(float(v.get("amount_usd") or 0.0) for v in win_int_vouchers if not v.get("pending_reconcile")),
        2,
    )
    pending_interest_usd = round(
        sum(float(v.get("amount_usd") or 0.0) for v in win_int_vouchers if v.get("pending_reconcile")),
        2,
    )

    # 3. 人工分录与统一分润（排除已被 Flex 分红 1-to-1 替代项及待复核重复项）
    active_entries = [e for e in [*all_entries, *gift_income_entries(sub)] if start_iso <= e["entry_date"] <= end_iso and not e.get("superseded_by_key")]
    for e in active_entries:
        pid = e["person_id"] or default_owner
        e["person_id"] = pid
        e["person_name"] = people_names.get(pid, f"已停用({pid})")

    pf_entries = [e for e in active_entries if pf == "all" or e["person_id"] == pf]
    manual_div_usd = round(sum(e["amount_usd"] for e in pf_entries if e["kind"] in {"dividend", "income"}), 2)
    manual_funding_usd = round(
        sum(e["amount_usd"] for e in pf_entries if e["kind"] == "expense" and e["category"] in _BROKER_COST_CATS), 2
    )
    operating_expense_usd = round(
        sum(e["amount_usd"] for e in pf_entries if e["kind"] == "expense" and e["category"] not in _BROKER_COST_CATS), 2
    )
    payouts_usd = round(sum(e["amount_usd"] for e in pf_entries if e["kind"] == "payout" and not e.get("needs_review")), 2)
    other_income_usd = round(sum(e["amount_usd"] for e in pf_entries if e["kind"] == "income"), 2)

    dividends_usd = round(flex_div_usd + manual_div_usd, 2)
    borrow_and_interest_usd = round(borrow_auto_usd + flex_int_usd + manual_funding_usd, 2)
    realized_net_profit_usd = round(stocks_realized_usd + dividends_usd + borrow_and_interest_usd + operating_expense_usd, 2)
    net_profit_usd: float | None = (
        round(realized_net_profit_usd + float(stock_unrealized_usd or 0.0), 2) if valuation_available else None
    )
    undistributed_profit_usd: float | None = (
        round(float(net_profit_usd or 0.0) - payouts_usd, 2) if valuation_available else None
    )

    pending_reconcile_count = (
        sum(1 for d in divs_raw if d.get("pending_reconcile"))
        + sum(1 for v in non_sup_vouchers if v.get("pending_reconcile"))
    )
    needs_review_count = sum(1 for e in active_entries if e.get("needs_review")) + int(sub.get("owner_conflict_count") or 0)

    revenue_total_usd: float | None = (
        round(stocks_realized_usd + float(stock_unrealized_usd or 0.0) + dividends_usd, 2) if valuation_available else None
    )
    general_ledger = {
        "stocks_realized_usd": stocks_realized_usd,
        "stock_unrealized_usd": stock_unrealized_usd,
        "dividends_usd": dividends_usd,
        "borrow_and_interest_usd": borrow_and_interest_usd,
        "pending_interest_usd": pending_interest_usd,
        "operating_expense_usd": operating_expense_usd,
        "realized_net_profit_usd": realized_net_profit_usd,
        "net_profit_usd": net_profit_usd,
        "payouts_usd": payouts_usd,
        "undistributed_profit_usd": undistributed_profit_usd,
        "valuation_available": bool(valuation_available),
        "valuation_error": str(valuation_error or ""),
        "no_fx_symbols": sub["open_summary"]["no_fx_symbols"],
        "pending_reconcile_count": pending_reconcile_count,
        "needs_review_count": needs_review_count,
        "sections": [
            {
                "key": "revenue",
                "title": "交易与投资收益",
                "amount_usd": revenue_total_usd,
                "rows": [
                    {"key": "stocks_realized", "label": "股票已实现净盈亏", "amount_usd": stocks_realized_usd, "drill_kind": "realized", "drill_label": "明细"},
                    {"key": "stock_unrealized", "label": "股票未实现持仓盈亏", "amount_usd": stock_unrealized_usd, "drill_kind": "unrealized", "drill_label": "明细"},
                    {"key": "dividends", "label": "股息分红", "amount_usd": round(dividends_usd - other_income_usd, 2), "drill_kind": "dividend", "drill_label": "明细"},
                    {"key": "other_income", "label": "其他收入", "amount_usd": other_income_usd, "drill_kind": "income", "drill_label": "明细"},
                ],
            },
            {
                "key": "expenses",
                "title": "经营费用",
                "amount_usd": round(borrow_and_interest_usd + operating_expense_usd, 2),
                "rows": [
                    {"key": "broker_cost", "label": "资金与借券成本", "amount_usd": borrow_and_interest_usd, "drill_kind": "broker_cost", "drill_label": "明细"},
                    {"key": "operating_expense", "label": "订阅与运营费用", "amount_usd": operating_expense_usd, "drill_kind": "expense", "drill_label": "明细"},
                ],
            },
            {
                "key": "net_profit",
                "title": "当期净利润",
                "amount_usd": net_profit_usd,
                "is_total": True,
                "rows": [
                    {"key": "realized_net_profit", "label": "其中：当期已实现净利润", "amount_usd": realized_net_profit_usd, "drill_kind": "all", "drill_label": "明细"},
                ],
            },
            {
                "key": "allocation",
                "title": "利润分配与未分配利润",
                "amount_usd": undistributed_profit_usd,
                "rows": [
                    {"key": "payouts", "label": "已分配分润", "amount_usd": -payouts_usd if abs(payouts_usd) > 1e-9 else 0.0, "drill_kind": "payout", "drill_label": "明细"},
                    {"key": "undistributed_profit", "label": "未分配利润", "amount_usd": undistributed_profit_usd, "drill_kind": "all", "drill_label": "明细"},
                ],
            },
        ],
    }

    # 4. 构造统一明细账 journal（供总账下钻、勾选改归属与导出）
    journal: list[dict[str, Any]] = []
    for e in pf_entries:
        is_bcost = e["kind"] == "expense" and e["category"] in _BROKER_COST_CATS
        journal.append(
            {
                "row_id": f"bk:{e['id']}",
                "id": e["id"],
                "target_kind": "bk",
                "target_id": str(e["id"]),
                "entry_date": e["entry_date"],
                "kind": e["kind"],
                "filter_kind": "broker_cost" if is_bcost else e["kind"],
                "kind_zh": KIND_LABELS.get(e["kind"], e["kind"]),
                "category": e["category"],
                "person_id": e["person_id"],
                "person_name": e["person_name"],
                "symbol": e["symbol"],
                "currency": e["currency"],
                "fx_rate": e["fx_rate"],
                "raw_amount": e["raw_amount"],
                "amount_usd": e["amount_usd"],
                "note": e["note"],
                "needs_review": bool(e.get("needs_review")),
                "can_delete": not e.get("auto"),
                "can_change_owner": not e.get("auto"),
                "readonly": bool(e.get("auto")),
            }
        )
    for rt in sub.get("round_trips") or ():
        sw = list(rt.get("owner_targets") or ())
        can_chg = len(sw) >= 1
        journal.append(
            {
                "row_id": f"rt:{rt['round_trip_id']}",
                "id": None,
                "target_kind": sw[0]["kind"] if len(sw) == 1 else ("multi" if can_chg else "readonly"),
                "target_id": sw[0]["id"] if len(sw) == 1 else rt["round_trip_id"],
                "switch_targets": sw,
                "entry_date": rt["trade_date"],
                "kind": "realized",
                "filter_kind": "realized",
                "kind_zh": "股票已实现盈亏",
                "category": f"{rt['symbol']} {rt.get('direction_zh', '')}".strip(),
                "person_id": rt["trader_id"],
                "person_name": rt["trader_name"],
                "symbol": rt["symbol"],
                "currency": rt.get("currency") or "USD",
                "fx_rate": float(rt.get("fx_rate") or 1.0),
                "raw_amount": abs(float(rt.get("net_pnl_usd") or 0.0)),
                "amount_usd": round(float(rt.get("net_pnl_usd") or 0.0), 2),
                "note": f"平仓 {rt.get('qty', 0):g} 股 · 买均 {rt.get('buy_avg_price') or '-'} · 卖均 {rt.get('sell_avg_price') or '-'}" + (" · 同单历史归属冲突待确认" if rt.get("owner_conflict") else ""),
                "needs_review": bool(rt.get("owner_conflict")),
                "owner_conflict": bool(rt.get("owner_conflict")),
                "conflict_reason": str(rt.get("conflict_reason") or ""),
                "can_delete": False,
                "can_change_owner": can_chg,
                "readonly": not can_chg,
                "round_trip_id": rt["round_trip_id"],
            }
        )
    for lot in sub.get("open_lots") or ():
        sw_lot = list(lot.get("switch_targets") or ())
        if not sw_lot and lot.get("contract_key"):
            sw_lot = [{"kind": "pos", "id": str(lot.get("contract_key") or lot.get("symbol") or "")}]
        elif not sw_lot and lot.get("symbol"):
            sw_lot = [{"kind": "pos", "id": str(lot.get("symbol") or "")}]
        can_chg_lot = len(sw_lot) >= 1
        journal.append(
            {
                "row_id": f"lot:{lot['lot_key']}",
                "id": None,
                "target_kind": sw_lot[0]["kind"] if len(sw_lot) == 1 else ("multi" if can_chg_lot else "readonly"),
                "target_id": sw_lot[0]["id"] if len(sw_lot) == 1 else lot["lot_key"],
                "switch_targets": sw_lot,
                "entry_date": lot.get("trade_date") or end_iso,
                "kind": "unrealized",
                "filter_kind": "unrealized",
                "kind_zh": "股票未实现盈亏",
                "category": f"{lot['symbol']} {lot.get('direction_zh', '')}未实现",
                "person_id": lot["trader_id"],
                "person_name": lot["trader_name"],
                "symbol": lot["symbol"],
                "currency": "USD",
                "fx_rate": 1.0,
                "raw_amount": abs(float(lot.get("unrealized_pnl_usd") or 0.0)),
                "amount_usd": None if lot.get("unrealized_pnl_usd") is None else round(float(lot["unrealized_pnl_usd"]), 2),
                "note": f"持仓 {lot.get('qty', 0):g} 股 · 成本 {lot.get('cost_price', 0):.2f}" + (f" · {lot['pending_reason']}" if lot.get("pending_reason") else "") + (" · 没有汇率" if lot.get("unrealized_pnl_usd") is None else "") + (" · 同单历史归属冲突待确认" if lot.get("owner_conflict") else ""),
                "needs_review": bool(lot.get("owner_conflict") or lot.get("pending_reason")),
                "owner_conflict": bool(lot.get("owner_conflict")),
                "conflict_reason": str(lot.get("conflict_reason") or ""),
                "can_delete": False,
                "can_change_owner": can_chg_lot,
                "readonly": not can_chg_lot,
                "lot_key": lot["lot_key"],
            }
        )
    for d in win_divs:
        is_shared = bool(d.get("is_split_shared"))
        base_note = d.get("description") or ("待结单补全汇率" if d.get("pending_reconcile") else "")
        if is_shared:
            base_note = f"{base_note} · 按持仓多归属分摊（只读）" if base_note else "按持仓多归属分摊（只读）"
        journal.append(
            {
                "row_id": f"div:{d['div_key']}:{d['trader_id']}",
                "id": None,
                "target_kind": "readonly" if is_shared else "div",
                "target_id": f"{d['div_key']}:{d['trader_id']}" if is_shared else d["div_key"],
                "entry_date": d.get("entry_date") or d.get("pay_date") or d.get("report_date") or "",
                "kind": "dividend",
                "filter_kind": "dividend",
                "kind_zh": d.get("category_zh") or "股息分红",
                "category": d.get("category_zh") or "股息分红",
                "person_id": d["trader_id"],
                "person_name": people_names.get(d["trader_id"], d["trader_id"]),
                "symbol": d.get("symbol") or "",
                "currency": d.get("currency") or "USD",
                "fx_rate": float(d.get("fx_rate") or 1.0),
                "raw_amount": abs(float(d.get("raw_amount") or d.get("amount_usd") or 0.0)),
                "amount_usd": round(float(d.get("amount_usd") or 0.0), 2),
                "note": base_note,
                "needs_review": bool(d.get("pending_reconcile")),
                "can_delete": False,
                "can_change_owner": not is_shared,
                "readonly": is_shared,
                "is_split_shared": is_shared,
            }
        )
    for b in sub.get("allocated_borrows") or ():
        if not b.get("fee_key"):
            continue
        if pf != "all" and b.get("trader_id") != pf:
            continue
        is_shared = bool(b.get("is_split_shared"))
        journal.append(
            {
                "row_id": f"bf:{b['fee_key']}:{b['trader_id']}",
                "id": None,
                "target_kind": "readonly" if is_shared else "bf",
                "target_id": f"{b['fee_key']}:{b['trader_id']}" if is_shared else b["fee_key"],
                "entry_date": b["value_date"],
                "kind": "expense",
                "filter_kind": "broker_cost",
                "kind_zh": "资金与借券成本",
                "category": "借券费",
                "person_id": b["trader_id"],
                "person_name": people_names.get(b["trader_id"], b["trader_id"]),
                "symbol": b.get("symbol") or "",
                "currency": "USD",
                "fx_rate": 1.0,
                "raw_amount": abs(float(b.get("fee_usd") or 0.0)),
                "amount_usd": round(float(b.get("fee_usd") or 0.0), 2),
                "note": "HardToBorrow 借券费 · 按持仓多归属分摊（只读）" if is_shared else "HardToBorrow 借券费",
                "needs_review": False,
                "can_delete": False,
                "can_change_owner": not is_shared,
                "readonly": is_shared,
                "is_split_shared": is_shared,
            }
        )
    for iv in win_int_vouchers:
        is_pend = bool(iv.get("pending_reconcile"))
        orig_amt = round(float(iv.get("amount_usd") or 0.0), 2)
        eff_amt = 0.0 if is_pend else orig_amt
        range_txt = f"计息区间 {iv.get('from_date') or '-'} ~ {iv.get('to_date') or '-'}"
        journal.append(
            {
                "row_id": f"int:{iv['interest_key']}",
                "id": None,
                "target_kind": "int",
                "target_id": iv["interest_key"],
                "entry_date": iv["entry_date"],
                "kind": "expense",
                "filter_kind": "broker_cost",
                "kind_zh": "资金与借券成本",
                "category": "融资利息",
                "person_id": iv["trader_id"],
                "person_name": iv["trader_name"],
                "symbol": "",
                "currency": iv.get("currency") or "USD",
                "fx_rate": 1.0,
                "raw_amount": abs(orig_amt),
                "amount_usd": eff_amt,
                "amount_usd_effective": eff_amt,
                "pending_amount_usd": orig_amt if is_pend else 0.0,
                "pending_reconcile": is_pend,
                "note": f"待复核重叠期间（暂不计入净利，原额 {orig_amt:.2f}）· {range_txt}" if is_pend else range_txt,
                "needs_review": is_pend,
                "can_delete": False,
                "can_change_owner": True,
                "readonly": False,
            }
        )

    kf = str(kind_filter or "all").strip().lower()
    q_up = str(query or "").strip().upper()
    filtered_journal = [
        j
        for j in journal
        if (kf in {"", "all"} or j["kind"] == kf or j["filter_kind"] == kf)
        and _match_text(q_up, j["note"], j["category"], j["symbol"], j["person_name"])
    ]
    filtered_journal.sort(key=lambda j: (j["entry_date"], j["row_id"]), reverse=True)

    filtered_entries = [
        e
        for e in pf_entries
        if (kf in {"", "all"} or e["kind"] == kf)
        and _match_text(q_up, e["note"], e["category"], e["symbol"], e["person_name"])
    ]

    # 按人员统计（兼容 by_person）
    p_stats: dict[str, dict[str, Any]] = {}
    for p in people:
        c = sub["cards"].get(p["id"]) or {}
        p_stats[p["id"]] = {
            "id": p["id"],
            "name": p["name"],
            "role": p["role"],
            "active": p["active"],
            "is_default": p["is_default"],
            "builtin": p["builtin"],
            "entry_count": 0,
            "stocks_realized_usd": round(float(c.get("trade_net_pnl_usd") or 0.0), 2),
            "stock_unrealized_usd": (
                round(float(c.get("unrealized_pnl_usd") or 0.0), 2) if valuation_available else None
            ),
            "expense_usd": 0.0,
            "dividend_income_usd": round(float(c.get("dividend_usd") or 0.0), 2),
            "payout_usd": 0.0,
        }
    for e in active_entries:
        pid = e["person_id"]
        b = p_stats.setdefault(
            pid,
            {"id": pid, "name": people_names.get(pid, pid), "role": "", "active": False, "is_default": False, "builtin": False, "entry_count": 0, "stocks_realized_usd": 0.0, "stock_unrealized_usd": 0.0, "expense_usd": 0.0, "dividend_income_usd": 0.0, "payout_usd": 0.0},
        )
        b["entry_count"] += 1
        if e["kind"] == "expense":
            b["expense_usd"] = round(b["expense_usd"] + e["amount_usd"], 2)
        elif e["kind"] in {"dividend", "income"}:
            b["dividend_income_usd"] = round(b["dividend_income_usd"] + e["amount_usd"], 2)
        elif e["kind"] == "payout" and not e.get("needs_review"):
            b["payout_usd"] = round(b["payout_usd"] + e["amount_usd"], 2)
    for b in sub.get("allocated_borrows") or ():
        pid = b["trader_id"]
        if pid in p_stats:
            p_stats[pid]["expense_usd"] = round(p_stats[pid]["expense_usd"] + float(b.get("fee_usd") or 0.0), 2)

    by_person = list(p_stats.values())
    cat_map: dict[str, float] = defaultdict(float)
    for j in filtered_journal:
        if j["kind"] in {"expense", "dividend", "income"}:
            cat_map[j["category"]] = round(cat_map[j["category"]] + float(j["amount_usd"]), 2)
    by_category = [
        {"category": k, "amount_usd": v}
        for k, v in sorted(cat_map.items(), key=lambda kv: abs(kv[1]), reverse=True)
    ]

    # 兼容旧 summary 字段（注意：trade_realized_usd + dividend_income_usd + expense_usd == realized_net_profit_usd）
    compat_trade_realized = round(stocks_realized_usd + borrow_auto_usd, 2)
    compat_expense_non_borrow = round(flex_int_usd + manual_funding_usd + operating_expense_usd, 2)

    return {
        "ok": True,
        "preset": resolved_preset,
        "start_date": start_iso,
        "end_date": end_iso,
        "cutoff_date": now_et_day.isoformat(),  # 只用来给手工记账填默认日期，填今天
        "default_owner": default_owner,
        "valuation_available": bool(valuation_available),
        "valuation_error": str(valuation_error or ""),
        "people": people,
        "general_ledger": general_ledger,
        "summary": {
            "trade_realized_usd": compat_trade_realized,
            "dividend_income_usd": dividends_usd,
            "expense_usd": compat_expense_non_borrow,
            "payout_usd": payouts_usd,
            "combined_net_usd": realized_net_profit_usd,
        },
        "by_person": by_person,
        "by_category": by_category,
        "entries": filtered_entries,
        "journal": filtered_journal,
    }


def export_bookkeeping_csv(summary: dict[str, Any]) -> str:
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    w.writerow(["编号", "日期", "类型", "科目", "归属", "代码", "原币", "原币金额", "汇率", "折算美金", "备注"])
    rows = summary.get("journal") if summary.get("journal") is not None else summary.get("entries") or ()
    for e in rows or ():
        w.writerow(
            [
                e.get("no") or "", safe_csv_cell(e.get("entry_date") or ""),
                safe_csv_cell(e.get("kind_zh") or ""),
                safe_csv_cell(e.get("category") or ""),
                safe_csv_cell(e.get("person_name") or ""),
                safe_csv_cell(e.get("symbol") or ""),
                safe_csv_cell(e.get("currency") or "USD"),
                f"{float(e.get('raw_amount') or 0):.2f}",
                f"{float(e.get('fx_rate') or 1):.4f}",
                "" if e.get("amount_usd") is None else f"{float(e['amount_usd']):.2f}",
                safe_csv_cell(e.get("note") or ""),
            ]
        )
    return buf.getvalue()
