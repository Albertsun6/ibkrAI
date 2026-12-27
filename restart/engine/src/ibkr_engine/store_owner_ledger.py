"""EngineStore 多人分账配置、v11 账本迁移、归属指派、规则历史与分润结算 Mixin。"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ibkr_engine.db import dumps, loads, transaction
from ibkr_engine.fill_notices import exec_family
from ibkr_engine.gifted_stock import clean_gifted_stocks
from ibkr_engine.owner_defaults import owner_defaults
from ibkr_engine.store_ledger_reports import _VALID_PERSON_ID_RE, normalize_utc_iso

logger = logging.getLogger(__name__)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _index_observed_order_keys(raw_executions: list[Any] | tuple[Any, ...]) -> tuple[set[str], dict[str, str], dict[str, set[str]], dict[str, list[str]]]:
    obs_eids = {str((r if isinstance(r, dict) else dict(r)).get("exec_id") or "").strip() for r in (raw_executions or ()) if str((r if isinstance(r, dict) else dict(r)).get("exec_id") or "").strip()}
    eid_to_okey: dict[str, str] = {}
    fam_to_okeys: dict[str, set[str]] = defaultdict(set)
    okey_to_eids: dict[str, list[str]] = defaultdict(list)
    if raw_executions:
        from ibkr_engine.pnl_reports import _normalize_all_fills
        for f in sorted(_normalize_all_fills(list(raw_executions)), key=lambda x: (str(x.get("utc_ts") or ""), str(x["exec_id"]))):
            eid, okey = str(f["exec_id"]), str(f["order_key"])
            obs_eids.add(eid)
            eid_to_okey[eid] = okey
            if exec_family(eid):
                fam_to_okeys[exec_family(eid)].add(okey)
            if eid not in okey_to_eids[okey]:
                okey_to_eids[okey].append(eid)
    return obs_eids, eid_to_okey, fam_to_okeys, okey_to_eids


def expand_whole_order_targets(
    raw_executions: list[Any] | tuple[Any, ...], targets: list[tuple[str, str]], *, strict_observed: bool = False,
) -> list[tuple[str, str]]:
    """将 exec/close_leg 单笔目标按原始挂单 order_key 展开为同单全部当前有效拆分成交（独立挂单绝不误合并）。"""
    if not targets:
        return []
    need_obs = bool(raw_executions and any(tk in {"exec", "close_leg"} for tk, _ in targets))
    _, eid_to_okey, fam_to_okeys, okey_to_eids = _index_observed_order_keys(raw_executions) if need_obs else (set(), {}, defaultdict(set), defaultdict(list))
    expanded: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for tk, tid in targets:
        if tk in {"exec", "close_leg"}:
            okey = eid_to_okey.get(tid)
            if okey is None:
                cands = fam_to_okeys.get(exec_family(tid)) if exec_family(tid) else None
                okey = next(iter(cands)) if (cands and len(cands) == 1) else None
            sibs = okey_to_eids.get(okey) if okey else None
            if sibs:
                for sid in sibs:
                    if ("exec", sid) not in seen:
                        seen.add(("exec", sid))
                        expanded.append(("exec", sid))
                continue
            if strict_observed:
                raise ValueError(f"成交记录不存在，无法确认整单范围：{tid}")
        out_tk = "exec" if tk == "close_leg" else tk
        if (out_tk, tid) not in seen:
            seen.add((out_tk, tid))
            expanded.append((out_tk, tid))
    return expanded


def resolve_whole_order_owners(
    fills: list[dict[str, Any]], assignments: dict[Any, str] | None, *, resolve_default_fn: Callable[[dict[str, Any]], str],
) -> dict[str, dict[str, Any]]:
    """按原始挂单 order_key 统一解析整单归属；历史同单冲突或跨单歧义孤儿别名不静默猜选，保留原数据并显式标记待确认。"""
    obs_eids: set[str] = set()
    fam_to_okeys: dict[str, set[str]] = defaultdict(set)
    by_okey: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in fills:
        eid, okey = str(f["exec_id"]), str(f.get("order_key") or f["exec_id"])
        obs_eids.add(eid)
        by_okey[okey].append(f)
        if exec_family(eid):
            fam_to_okeys[exec_family(eid)].add(okey)
    exact_owners: dict[str, set[str]] = defaultdict(set)
    unobs_fam_owners: dict[str, set[str]] = defaultdict(set)
    for k, raw_v in (assignments or {}).items():
        v = str(raw_v or "").strip()
        if not v or not _VALID_PERSON_ID_RE.match(v):
            continue
        if isinstance(k, tuple) and len(k) == 2 and str(k[0]) in {"exec", "close_leg"}:
            tid = str(k[1])
        elif isinstance(k, str):
            tid = k
        else:
            continue
        if tid in obs_eids:
            exact_owners[tid].add(v)
        elif exec_family(tid):
            unobs_fam_owners[exec_family(tid)].add(v)
    out: dict[str, dict[str, Any]] = {}
    for okey, items in by_okey.items():
        items_s = sorted(items, key=lambda x: (str(x.get("utc_ts") or ""), str(x["exec_id"])))
        distinct: set[str] = set()
        ambig_alias = False
        for x in items_s:
            eid, fam = str(x["exec_id"]), exec_family(str(x["exec_id"]))
            distinct.update(exact_owners.get(eid) or ())
            if fam and fam in unobs_fam_owners:
                distinct.update(unobs_fam_owners[fam])
                ambig_alias = ambig_alias or len(fam_to_okeys.get(fam, ())) > 1
        if ambig_alias or len(distinct) > 1:
            order_tid, is_man, conflict, c_owners = resolve_default_fn(items_s[0]), False, True, tuple(sorted(distinct))
        elif len(distinct) == 1:
            order_tid, is_man, conflict, c_owners = next(iter(distinct)), True, False, ()
        else:
            order_tid, is_man, conflict, c_owners = resolve_default_fn(items_s[0]), False, False, ()
        out[okey] = {"trader_id": order_tid, "is_manual_trader": is_man, "close_trader_id": order_tid, "is_manual_close_trader": is_man, "owner_conflict": conflict, "conflict_owners": c_owners}
    return out


class EngineOwnerLedgerMixin:
    def get_trader_config(self) -> dict[str, Any]:
        base = owner_defaults(self)
        default_cfg: dict[str, Any] = {
            "traders": base.catalog,
            "default_trader": base.default_trader,
            "default_view_trader": base.default_view_trader,
            "coop_start_date": base.start_date,
            "pre_start_trader": base.pre_start_trader,
            "symbol_defaults": {},
            "position_overrides": {},
            "self_symbols": list(base.self_symbols),
            "gifted_stocks": {},
        }
        raw = loads(self.get_meta("trader.config", ""))
        names = base.names
        if raw:
            for item in raw.get("traders") or []:
                if isinstance(item, dict) and item.get("id") in names:
                    nm = str(item.get("name") or "").strip()[:16]
                    if nm:
                        names[item["id"]] = nm
        try:
            prows = self.conn.execute(
                "SELECT id, name FROM bookkeeping_people"
            ).fetchall()
            for r in prows:
                pid = str(r["id"] or "").strip()
                pnm = str(r["name"] or "").strip()[:16]
                if pid in names and pnm:
                    names[pid] = pnm
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc).lower():
                raise
        if not raw:
            default_cfg["traders"] = [{"id": pid, "name": nm} for pid, nm in names.items()]
            return default_cfg
        def_trader = str(raw.get("default_trader") or base.default_trader).strip()
        if not _VALID_PERSON_ID_RE.match(def_trader):
            def_trader = base.default_trader
        def_view = str(raw.get("default_view_trader") or base.default_view_trader).strip()
        if def_view != "all" and not _VALID_PERSON_ID_RE.match(def_view):
            def_view = base.default_view_trader
        pre_trader = str(raw.get("pre_start_trader") or base.pre_start_trader).strip()
        if not _VALID_PERSON_ID_RE.match(pre_trader):
            pre_trader = base.pre_start_trader
        start_str = str(raw.get("coop_start_date") or base.start_date).strip()[:10]
        if len(start_str) != 10:
            start_str = base.start_date
        sym_defs: dict[str, str] = {}
        for k, v in (raw.get("symbol_defaults") or {}).items():
            sk = str(k or "").strip().upper()
            sv = str(v or "").strip()
            if sk and _VALID_PERSON_ID_RE.match(sv):
                sym_defs[sk] = sv
        pos_ovr: dict[str, str] = {}
        for k, v in (raw.get("position_overrides") or {}).items():
            sk = str(k or "").strip().upper()
            sv = str(v or "").strip()
            if sk and _VALID_PERSON_ID_RE.match(sv):
                pos_ovr[sk] = sv
        return {
            "traders": [{"id": pid, "name": nm} for pid, nm in names.items()],
            "default_trader": def_trader,
            "default_view_trader": def_view,
            "coop_start_date": start_str,
            "pre_start_trader": pre_trader,
            "symbol_defaults": sym_defs,
            "position_overrides": pos_ovr,
            "self_symbols": list(base.self_symbols),
            "gifted_stocks": clean_gifted_stocks(raw.get("gifted_stocks")),
        }

    def _db_backups_dir(self) -> Path | None:
        from ibkr_engine.store_owner_migration import resolve_db_backups_dir

        return resolve_db_backups_dir(self.conn)

    def _now_utc_z(self) -> str:
        return normalize_utc_iso(self.clock.now_utc())

    def _active_owner_ids(self) -> set[str]:
        rows = self.conn.execute("SELECT id FROM bookkeeping_people WHERE active = 1").fetchall()
        return {str(r["id"]) for r in rows}

    def _all_owner_ids(self) -> set[str]:
        rows = self.conn.execute("SELECT id FROM bookkeeping_people").fetchall()
        return {str(r["id"]) for r in rows}

    def _in_outer_transaction(self) -> bool:
        raw_conn = getattr(self.conn, "_conn", self.conn)
        return bool(getattr(raw_conn, "in_transaction", False))

    def ensure_ledger_v11_migrated(self) -> None:
        """幂等执行 ADR-0024 (v11) 账本迁移、基线备份与旧结算只读冻结。"""
        from ibkr_engine.store_owner_migration import run_ledger_v11_migration

        run_ledger_v11_migration(self)

    def _ensure_settlement_freeze_triggers_in_tx(self) -> None:
        from ibkr_engine.store_owner_migration import ensure_settlement_freeze_triggers_in_tx

        ensure_settlement_freeze_triggers_in_tx(self.conn)

    def _ensure_settlement_freeze_triggers(self) -> None:
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('ledger.settlements_frozen', '1') "
                "ON CONFLICT(key) DO UPDATE SET value = '1'"
            )
            self._ensure_settlement_freeze_triggers_in_tx()

    def save_trader_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.ensure_ledger_v11_migrated()
        now = self._now_utc_z()
        with transaction(self.conn):
            cur = self.get_trader_config()
            raw_all = self._all_owner_ids()
            all_ids = raw_all if raw_all else {t["id"] for t in cur["traders"]}
            active_ids = self._active_owner_ids() if raw_all else all_ids
            names = {t["id"]: t["name"] for t in cur["traders"]}
            renamed_ids: set[str] = set()
            if isinstance(patch.get("traders"), list):
                for item in patch["traders"]:
                    if isinstance(item, dict) and item.get("id") in names:
                        nm = str(item.get("name") or "").strip()[:16]
                        if nm and nm != names[item["id"]]:
                            names[item["id"]] = nm
                            renamed_ids.add(str(item["id"]))
            if "partner" in names and "partner_name" in patch and str(patch.get("partner_name") or "").strip():
                nm_p = str(patch["partner_name"]).strip()[:16]
                if nm_p != names["partner"]:
                    names["partner"] = nm_p
                    renamed_ids.add("partner")
            if "me_name" in patch and str(patch.get("me_name") or "").strip():
                nm_m = str(patch["me_name"]).strip()[:16]
                if nm_m != names["me"]:
                    names["me"] = nm_m
                    renamed_ids.add("me")
            if "default_trader" in patch:
                dt = str(patch.get("default_trader") or "").strip()
                if dt:
                    if dt not in active_ids:
                        raise ValueError(f"默认归属不存在或已停用：{dt}")
                    cur["default_trader"] = dt
                    self.set_default_trade_person(dt)
            if patch.get("default_view_trader") in (all_ids | {"all"}):
                cur["default_view_trader"] = patch["default_view_trader"]
            if "pre_start_trader" in patch:
                pre_t = str(patch.get("pre_start_trader") or "").strip()
                if pre_t:
                    if pre_t not in all_ids:
                        raise ValueError(f"无效的起始日前归属标识：{pre_t}")
                    cur["pre_start_trader"] = pre_t
                    upd_pre = self.conn.execute(
                        "UPDATE owner_default_history SET owner_id = ?, updated_at = ? "
                        "WHERE rule_kind = 'default' AND rule_key = '' AND effective_from_ts = '1900-01-01T00:00:00Z'",
                        (pre_t, now),
                    )
                    if not upd_pre.rowcount:
                        self.record_owner_rule_history("default", pre_t, effective_from_ts="1900-01-01T00:00:00Z")
            if "coop_start_date" in patch:
                sd = str(patch.get("coop_start_date") or "").strip()
                if not _ISO_DATE_RE.match(sd):
                    raise ValueError(f"非法的分账起始日：{sd}")
                try:
                    datetime.strptime(sd, "%Y-%m-%d")
                except ValueError as exc:
                    raise ValueError(f"非法的分账起始日：{sd}") from exc
                old_coop_utc = normalize_utc_iso(cur["coop_start_date"]) if cur.get("coop_start_date") else ""
                new_coop_utc = normalize_utc_iso(sd)
                cur["coop_start_date"] = sd
                if new_coop_utc and new_coop_utc != old_coop_utc:
                    earliest = self.conn.execute(
                        "SELECT id, effective_from_ts FROM owner_default_history "
                        "WHERE rule_kind = 'default' AND rule_key = '' AND effective_from_ts > '1900-01-01T00:00:00Z' "
                        "ORDER BY effective_from_ts ASC, id ASC LIMIT 1"
                    ).fetchone()
                    if earliest is None:
                        self.conn.execute(
                            "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) "
                            "VALUES (?, 'default', '', ?, ?)",
                            (new_coop_utc, str(cur["default_trader"]), now),
                        )
                    elif new_coop_utc < str(earliest["effective_from_ts"]):
                        self.conn.execute(
                            "UPDATE owner_default_history SET effective_from_ts = ?, updated_at = ? WHERE id = ?",
                            (new_coop_utc, now, int(earliest["id"])),
                        )
            if isinstance(patch.get("symbol_defaults"), dict):
                prev_syms = dict(cur.get("symbol_defaults") or {})
                cleaned: dict[str, str] = {}
                for k, v in patch["symbol_defaults"].items():
                    sk = str(k or "").strip().upper()
                    sv = str(v or "").strip()
                    if not sk or not sv:
                        continue
                    if sv not in active_ids:
                        raise ValueError(f"无效或已停用的归属标识：{sv}")
                    cleaned[sk] = sv
                    self.record_owner_rule_history("symbol_default", sv, symbol=sk, effective_from_ts=now)
                for removed_sym in set(prev_syms.keys()) - set(cleaned.keys()):
                    self.record_owner_rule_history("symbol_default", "", symbol=removed_sym, effective_from_ts=now)
                cur["symbol_defaults"] = cleaned
            if "symbol_default" in patch and isinstance(patch["symbol_default"], dict):
                sym = str(patch["symbol_default"].get("symbol") or "").strip().upper()
                tid = str(patch["symbol_default"].get("trader_id") or "").strip()
                if sym:
                    if tid in {"", "auto", "default"}:
                        cur["symbol_defaults"].pop(sym, None)
                        self.record_owner_rule_history("symbol_default", "", symbol=sym, effective_from_ts=now)
                    elif tid in active_ids:
                        cur["symbol_defaults"][sym] = tid
                        self.record_owner_rule_history("symbol_default", tid, symbol=sym, effective_from_ts=now)
                    else:
                        raise ValueError(f"无效或已停用的归属标识：{tid}")
            if isinstance(patch.get("gifted_stocks"), dict):
                cur["gifted_stocks"] = clean_gifted_stocks(patch["gifted_stocks"])
            if isinstance(patch.get("position_overrides"), dict):
                cleaned_pos: dict[str, str] = {}
                for k, v in patch["position_overrides"].items():
                    sk = str(k or "").strip()
                    if sk and str(v) in all_ids:
                        cleaned_pos[sk] = str(v)
                cur["position_overrides"] = cleaned_pos
            if "position_override" in patch and isinstance(patch["position_override"], dict):
                sym = str(patch["position_override"].get("symbol") or "").strip()
                tid = str(patch["position_override"].get("trader_id") or "").strip()
                if sym:
                    cur.setdefault("position_overrides", {})
                    for old_k in [k for k in list(cur["position_overrides"].keys()) if str(k).upper() == sym.upper() and k != sym]:
                        cur["position_overrides"].pop(old_k, None)
                    if tid in all_ids:
                        cur["position_overrides"][sym] = tid
                    else:
                        cur["position_overrides"].pop(sym, None)
            for pid in sorted(renamed_ids):
                nm = names[pid]
                dup = self.conn.execute(
                    "SELECT id FROM bookkeeping_people WHERE LOWER(TRIM(name)) = LOWER(?) AND id != ?",
                    (nm, pid),
                ).fetchone()
                if dup is not None:
                    raise ValueError(f"已存在同名归属：{nm}")
                self.conn.execute(
                    "UPDATE bookkeeping_people SET name = ?, row_version = row_version + 1, updated_at = ? "
                    "WHERE id = ? AND name != ?",
                    (nm, now, pid, nm),
                )
            cur["traders"] = [{"id": pid, "name": nm} for pid, nm in names.items()]
            # 固定归「我」的代码跟着库的默认值走，不写进配置。
            self.set_meta("trader.config", dumps({k: v for k, v in cur.items() if k != "self_symbols"}))
            self._bump_ledger_rev()
        return cur

    def list_ledger_owner_assignments(self, target_kind: str | None = None) -> dict[Any, str]:
        self.ensure_ledger_v11_migrated()
        if target_kind:
            rows = self.conn.execute(
                "SELECT target_id, owner_id FROM ledger_owner_assignments WHERE target_kind = ? "
                "ORDER BY updated_at ASC, row_version ASC, target_id ASC",
                (str(target_kind),),
            ).fetchall()
            return {
                str(r["target_id"]): str(r["owner_id"])
                for r in rows
                if _VALID_PERSON_ID_RE.match(str(r["owner_id"] or ""))
            }
        rows = self.conn.execute(
            "SELECT target_kind, target_id, owner_id FROM ledger_owner_assignments "
            "ORDER BY updated_at ASC, row_version ASC, target_id ASC"
        ).fetchall()
        return {
            (str(r["target_kind"]), str(r["target_id"])): str(r["owner_id"])
            for r in rows
            if _VALID_PERSON_ID_RE.match(str(r["owner_id"] or ""))
        }

    def assign_ledger_owners(self, targets: list[tuple[str, str]] | list[dict[str, Any]], owner_id: str) -> int:
        self.ensure_ledger_v11_migrated()
        oid = str(owner_id or "").strip()
        is_reset = oid in {"", "auto", "default"}
        if not is_reset and not _VALID_PERSON_ID_RE.match(oid):
            raise ValueError(f"无效或已停用的归属标识：{oid}")
        cleaned: list[tuple[str, str]] = []
        valid_kinds = {"exec", "close_leg", "div", "bf", "int"}
        for item in targets or []:
            if isinstance(item, dict):
                tk = str(item.get("kind") or "").strip()
                tid = str(item.get("id") or "").strip()
            else:
                tk, tid = str(item[0] or "").strip(), str(item[1] or "").strip()
            if tk not in valid_kinds or not tid:
                raise ValueError(f"非法的归属指派目标：{tk}:{tid}")
            cleaned.append((tk, tid))
        if not cleaned:
            return 0
        now = self._now_utc_z()
        changed = 0
        with transaction(self.conn):
            if not is_reset and oid not in self._active_owner_ids():
                raise ValueError(f"无效或已停用的归属标识：{oid}")
            if not is_reset:
                split_cands = [(tk, tid) for tk, tid in cleaned if tk in {"div", "bf"}]
                if split_cands:
                    from ibkr_engine.trader_reports import find_split_shared_targets

                    if find_split_shared_targets(self, split_cands):
                        raise ValueError("跨多归属按持仓拆分的分红或借券费不支持单腿改属")
            obs_eids: set[str] = set()
            fam_to_okeys: dict[str, set[str]] = defaultdict(set)
            assigned_eids: set[str] = set()
            if any(tk in {"exec", "close_leg"} for tk, _ in cleaned):
                # 严禁在 observed_executions 缺表、不可读或目标缺失时静默降级逐笔写入/部分重置，直接抛错并回滚事务
                obs_rows = [dict(r) for r in self.conn.execute("SELECT * FROM observed_executions").fetchall()]
                obs_eids, _, fam_to_okeys, _ = _index_observed_order_keys(obs_rows)
                cleaned = expand_whole_order_targets(obs_rows, cleaned, strict_observed=True)
                assigned_eids = {
                    str(r["target_id"])
                    for r in self.conn.execute("SELECT target_id FROM ledger_owner_assignments WHERE target_kind IN ('exec', 'close_leg')").fetchall()
                } | {
                    str(r["exec_id"])
                    for r in self.conn.execute("SELECT exec_id FROM exec_trader_assignments").fetchall()
                }
            for tk, tid in cleaned:
                fam = exec_family(tid) if tk == "exec" else ""
                stale_aliases = (
                    {aid for aid in assigned_eids if aid != tid and aid not in obs_eids and bool(fam) and exec_family(aid) == fam}
                    if tk == "exec"
                    else set()
                )
                if stale_aliases and len(fam_to_okeys.get(fam, ())) != 1:
                    raise ValueError(f"历史更正别名跨多个挂单存在歧义，无法唯一确认清理范围：{sorted(stale_aliases)[0]}")
                if is_reset:
                    for did in ({tid} | stale_aliases):
                        cur = self.conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = ? AND target_id = ?", (tk, did))
                        if tk == "exec":
                            self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (did,))
                            self.conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = 'close_leg' AND target_id = ?", (did,))
                        changed += int(cur.rowcount or 0)
                else:
                    self.conn.execute(
                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) "
                        "VALUES (?, ?, ?, ?, 1) ON CONFLICT(target_kind, target_id) DO UPDATE SET "
                        "owner_id = excluded.owner_id, updated_at = excluded.updated_at, row_version = ledger_owner_assignments.row_version + 1",
                        (tk, tid, oid, now),
                    )
                    if tk == "exec":
                        self.conn.execute(
                            "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                            "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                            (tid, oid, now),
                        )
                        # 统一整单归属：同步清除该成交及同更正家族已失效孤儿别名残留的旧 exec/close_leg 记录
                        self.conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = 'close_leg' AND target_id = ?", (tid,))
                        for aid in stale_aliases:
                            self.conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind IN ('exec', 'close_leg') AND target_id = ?", (aid,))
                            self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (aid,))
                    changed += 1
        self._bump_ledger_rev()
        return changed

    def _migrate_superseded_exec_owner_in_tx(self, old_id: str, new_id: str) -> bool:
        """成交编号更正 (.01 -> .02) 时同事务迁移归属记录，异常向外传播以回滚事务。"""
        if not old_id or not new_id or old_id == new_id:
            return False
        moved = False
        for r in self.conn.execute(
            "SELECT target_kind, owner_id, updated_at, row_version FROM ledger_owner_assignments "
            "WHERE target_kind IN ('exec', 'close_leg') AND target_id = ?", (old_id,),
        ).fetchall():
            self.conn.execute(
                "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(target_kind, target_id) DO UPDATE SET owner_id = excluded.owner_id, updated_at = excluded.updated_at, "
                "row_version = ledger_owner_assignments.row_version + 1",
                (str(r["target_kind"]), new_id, str(r["owner_id"]), str(r["updated_at"]), int(r["row_version"] or 1)),
            )
            self.conn.execute("DELETE FROM ledger_owner_assignments WHERE target_kind = ? AND target_id = ?", (str(r["target_kind"]), old_id))
            moved = True
        erow = self.conn.execute("SELECT trader_id, updated_at FROM exec_trader_assignments WHERE exec_id = ?", (old_id,)).fetchone()
        if erow is not None:
            self.conn.execute(
                "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                (new_id, str(erow["trader_id"]), str(erow["updated_at"])),
            )
            self.conn.execute("DELETE FROM exec_trader_assignments WHERE exec_id = ?", (old_id,))
            moved = True
        return moved

    def _inherit_sibling_order_owner(self, exec_id: str) -> None:
        """新分批成交到达或回填 perm_id 后，仅当同原始挂单已有唯一无冲突显式归属时自动继承；异常直接传播回滚。"""
        eid = str(exec_id or "").strip()
        if not eid:
            return
        if self.conn.execute("SELECT 1 FROM ledger_owner_assignments WHERE target_kind IN ('exec', 'close_leg') LIMIT 1").fetchone() is None:
            return
        obs_rows = [dict(r) for r in self.conn.execute("SELECT * FROM observed_executions").fetchall()]
        obs_eids, _, fam_to_okeys, _ = _index_observed_order_keys(obs_rows)
        sib_execs = [sid for _, sid in expand_whole_order_targets(obs_rows, [("exec", eid)]) if sid != eid]
        if not sib_execs:
            return
        order_fams = {exec_family(x) for x in [eid, *sib_execs] if exec_family(x)}
        valid_owners: set[str] = set()
        for r in self.conn.execute("SELECT target_id, owner_id FROM ledger_owner_assignments WHERE target_kind IN ('exec', 'close_leg')").fetchall():
            rtid, roid = str(r["target_id"]), str(r["owner_id"] or "")
            if not _VALID_PERSON_ID_RE.match(roid):
                continue
            if rtid in sib_execs:
                valid_owners.add(roid)
            elif rtid not in obs_eids and exec_family(rtid) in order_fams:
                if len(fam_to_okeys.get(exec_family(rtid), ())) != 1:
                    return
                valid_owners.add(roid)
        if len(valid_owners) != 1:
            return
        oid, now = next(iter(valid_owners)), self._now_utc_z()
        with transaction(self.conn):
            if self.conn.execute("SELECT 1 FROM ledger_owner_assignments WHERE target_kind = 'exec' AND target_id = ?", (eid,)).fetchone() is not None:
                return
            self.conn.execute(
                "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, row_version) VALUES ('exec', ?, ?, ?, 1)",
                (eid, oid, now),
            )
            self.conn.execute(
                "INSERT INTO exec_trader_assignments(exec_id, trader_id, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(exec_id) DO UPDATE SET trader_id = excluded.trader_id, updated_at = excluded.updated_at",
                (eid, oid, now),
            )
        self._bump_ledger_rev()

    def list_exec_trader_assignments(self) -> dict[str, str]:
        res = self.list_ledger_owner_assignments("exec")
        return {str(k): str(v) for k, v in res.items()}

    def assign_exec_traders(self, exec_ids: list[str], trader_id: str | None) -> int:
        cleaned = [("exec", str(x or "").strip()) for x in (exec_ids or []) if str(x or "").strip()]
        if not cleaned:
            return 0
        tid = str(trader_id or "").strip()
        if tid in {"", "auto", "default"}:
            return self.assign_ledger_owners(cleaned, "")
        return self.assign_ledger_owners(cleaned, tid)

    def get_owner_default_history(self) -> list[dict[str, Any]]:
        self.ensure_ledger_v11_migrated()
        rows = self.conn.execute(
            "SELECT id, effective_from_ts, rule_kind, rule_key, owner_id, updated_at "
            "FROM owner_default_history ORDER BY effective_from_ts ASC, id ASC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]), "effective_from_ts": str(r["effective_from_ts"]),
                "scope": str(r["rule_kind"]), "rule_kind": str(r["rule_kind"]),
                "symbol": str(r["rule_key"] or ""), "rule_key": str(r["rule_key"] or ""),
                "owner_id": str(r["owner_id"] or ""), "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def record_owner_rule_history(
        self, scope: str, owner_id: str, *, symbol: str = "", effective_from_ts: str | None = None,
    ) -> None:
        self.ensure_ledger_v11_migrated()
        now = self._now_utc_z()
        eff = normalize_utc_iso(effective_from_ts) if effective_from_ts else now
        with transaction(self.conn):
            self.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) VALUES (?, ?, ?, ?, ?)",
                (eff, str(scope), str(symbol or "").strip().upper(), str(owner_id or "").strip(), now),
            )
        self._bump_ledger_rev()

    def get_default_trade_person(self) -> str:
        self.ensure_ledger_v11_migrated()
        row = self.conn.execute("SELECT id FROM bookkeeping_people WHERE is_default = 1 AND active = 1 ORDER BY id ASC LIMIT 1").fetchone()
        if row is not None and _VALID_PERSON_ID_RE.match(str(row["id"] or "")):
            return str(row["id"])
        raw = str(self.get_meta("trades.default_person", "") or "").strip()
        if _VALID_PERSON_ID_RE.match(raw):
            return raw
        return str(self.get_trader_config().get("default_trader") or "me")

    def set_default_trade_person(self, person_id: str, *, effective_from_ts: str | None = None) -> str:
        self.ensure_ledger_v11_migrated()
        pid = str(person_id or "").strip()
        if not _VALID_PERSON_ID_RE.match(pid):
            raise ValueError(f"无效的默认归属标识：{pid}")
        row = self.conn.execute("SELECT active FROM bookkeeping_people WHERE id = ?", (pid,)).fetchone()
        if row is None or int(row["active"] or 0) != 1:
            raise ValueError(f"默认归属不存在或已停用：{pid}")
        now = self._now_utc_z()
        eff = normalize_utc_iso(effective_from_ts) if effective_from_ts else now
        with transaction(self.conn):
            self.conn.execute("UPDATE bookkeeping_people SET is_default = 0")
            self.conn.execute("UPDATE bookkeeping_people SET is_default = 1, updated_at = ? WHERE id = ?", (now, pid))
            self.conn.execute(
                "INSERT INTO owner_default_history(effective_from_ts, rule_kind, rule_key, owner_id, updated_at) VALUES (?, 'default', '', ?, ?)",
                (eff, pid, now),
            )
            self.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('trades.default_person', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (pid,),
            )
        self._bump_ledger_rev()
        return pid

    def list_trader_settlements(self) -> list[dict[str, Any]]:
        self.ensure_ledger_v11_migrated()
        rows = self.conn.execute(
            "SELECT id, legacy_settlement_id, person_id, entry_date, amount_usd, note, created_at, needs_review "
            "FROM bookkeeping_entries WHERE kind = 'payout' ORDER BY entry_date DESC, id DESC"
        ).fetchall()
        return [
            {
                "id": int(r["id"]), "entry_id": int(r["id"]),
                "legacy_settlement_id": int(r["legacy_settlement_id"]) if r["legacy_settlement_id"] is not None else None,
                "trader_id": str(r["person_id"]), "settle_date": str(r["entry_date"]),
                "amount_usd": float(r["amount_usd"]), "note": str(r["note"] or ""),
                "needs_review": bool(int(r["needs_review"] or 0)), "created_at": str(r["created_at"] or ""),
            }
            for r in rows
        ]

    def add_trader_settlement(self, trader_id: str, settle_date: str, amount_usd: float, note: str = "") -> dict[str, Any]:
        self.ensure_ledger_v11_migrated()
        tid = str(trader_id or "").strip()
        if tid not in self._active_owner_ids():
            raise ValueError("归属标识无效或已停用")
        sdate = str(settle_date or "").strip()[:10]
        if len(sdate) != 10:
            sdate = self.clock.today_et().isoformat()
        amt = float(amount_usd)
        if abs(amt) < 1e-9:
            raise ValueError("分润金额不能为 0")
        now = self._now_utc_z()
        clean_note = str(note or "").strip()[:120]
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT INTO bookkeeping_entries("
                "entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, "
                "note, created_at, updated_at, row_version"
                ") VALUES (?, 'payout', '利润分配', ?, '', 'USD', 1.0, ?, ?, ?, ?, ?, 1)",
                (sdate, tid, abs(amt), amt, clean_note, now, now),
            )
            rid = int(cur.lastrowid or 0)
        self._bump_ledger_rev()
        return {"id": rid, "entry_id": rid, "trader_id": tid, "settle_date": sdate, "amount_usd": amt, "note": clean_note, "created_at": now}

    def delete_trader_settlement(self, settlement_id: int | str) -> bool:
        self.ensure_ledger_v11_migrated()
        raw_id = str(settlement_id or "").strip()
        if raw_id.startswith("legacy:"):
            sid = int(raw_id.split(":", 1)[1])
            with transaction(self.conn):
                cur = self.conn.execute(
                    "DELETE FROM bookkeeping_entries WHERE legacy_settlement_id = ? AND kind = 'payout'",
                    (sid,),
                )
        else:
            if raw_id.startswith("entry:"):
                sid = int(raw_id.split(":", 1)[1])
                legacy_fb = False
            else:
                sid = int(raw_id)
                legacy_fb = True
            with transaction(self.conn):
                cur = self.conn.execute(
                    "DELETE FROM bookkeeping_entries WHERE id = ? AND kind = 'payout'",
                    (sid,),
                )
                if not cur.rowcount and legacy_fb:
                    cur = self.conn.execute(
                        "DELETE FROM bookkeeping_entries WHERE legacy_settlement_id = ? AND kind = 'payout'",
                        (sid,),
                    )
        if cur.rowcount:
            self._bump_ledger_rev()
            return True
        return False
