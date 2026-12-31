"""人工匹配组（manual_match_groups / manual_match_legs）SQLite 持久化 Mixin（ADR-0033）。"""

from __future__ import annotations

import uuid
from typing import Any

from ibkr_engine.db import transaction


class EngineManualMatchesMixin:
    """挂单/成交级跨归属部分拆单人工匹配存储能力，统一走 SAVEPOINT 与单调版本号失效。"""

    def list_manual_match_groups(
        self,
        *,
        symbol: str = "",
        contract_key: str = "",
    ) -> list[dict[str, Any]]:
        sym = str(symbol or "").strip().upper()
        ck = str(contract_key or "").strip()
        if ck:
            grows = self.conn.execute(
                "SELECT match_id, account_key, contract_key, symbol, owner_id, note, created_at, updated_at "
                "FROM manual_match_groups WHERE contract_key = ? ORDER BY created_at ASC, match_id ASC",
                (ck,),
            ).fetchall()
        elif sym:
            grows = self.conn.execute(
                "SELECT match_id, account_key, contract_key, symbol, owner_id, note, created_at, updated_at "
                "FROM manual_match_groups WHERE UPPER(symbol) = ? ORDER BY created_at ASC, match_id ASC",
                (sym,),
            ).fetchall()
        else:
            grows = self.conn.execute(
                "SELECT match_id, account_key, contract_key, symbol, owner_id, note, created_at, updated_at "
                "FROM manual_match_groups ORDER BY created_at ASC, match_id ASC"
            ).fetchall()
        if not grows:
            return []
        mids = [str(r["match_id"]) for r in grows]
        placeholders = ",".join("?" for _ in mids)
        lrows = self.conn.execute(
            f"SELECT match_id, exec_id, side, qty FROM manual_match_legs "
            f"WHERE match_id IN ({placeholders}) ORDER BY id ASC",
            tuple(mids),
        ).fetchall()
        legs_by_mid: dict[str, list[dict[str, Any]]] = {m: [] for m in mids}
        for lr in lrows:
            legs_by_mid.setdefault(str(lr["match_id"]), []).append(
                {
                    "exec_id": str(lr["exec_id"]),
                    "side": str(lr["side"]).upper(),
                    "qty": float(lr["qty"]),
                }
            )
        out: list[dict[str, Any]] = []
        for r in grows:
            mid = str(r["match_id"])
            out.append(
                {
                    "match_id": mid,
                    "account_key": str(r["account_key"]),
                    "contract_key": str(r["contract_key"]),
                    "symbol": str(r["symbol"]).upper(),
                    "owner_id": str(r["owner_id"]),
                    "note": str(r["note"] or ""),
                    "created_at": str(r["created_at"]),
                    "updated_at": str(r["updated_at"]),
                    "legs": legs_by_mid.get(mid, []),
                }
            )
        return out

    def save_validated_manual_match_group(
        self,
        *,
        owner_id: str,
        legs: list[dict[str, Any]],
        note: str = "",
        audit_actor: str = "",
        audit_ip: str = "",
    ) -> dict[str, Any]:
        """在写事务内原子校验归属、同户同合约、买卖平衡与防超配后落库并同事务落审计。"""
        from ibkr_engine.bookkeeping import ensure_seeded_people
        from ibkr_engine.gifted_stock import without_gifts
        from ibkr_engine.manual_matching import validate_and_preview_manual_match_group
        from ibkr_engine.pnl_reports import _normalize_all_fills
        from ibkr_engine.position_lots import fill_fx_rate, known_fx_rates

        oid = str(owner_id or "").strip()
        if not oid:
            return {"ok": False, "error": "请选择有效归属"}
        note_clean = str(note or "").strip()[:120]

        with transaction(self.conn):
            ensure_seeded_people(self)
            prow = self.conn.execute(
                "SELECT id, active FROM bookkeeping_people WHERE id = ?",
                (oid,),
            ).fetchone()
            if prow is None or int(prow["active"] or 0) != 1:
                return {"ok": False, "error": "目标归属不存在或已停用"}

            raw_execs = [dict(r) for r in self.list_observed_executions()]
            raw_by_id = {str(r.get("exec_id") or ""): r for r in raw_execs}
            known_fx = known_fx_rates(raw_by_id.values())
            fills = _normalize_all_fills(raw_execs)
            for f in fills:
                raw = raw_by_id.get(str(f["exec_id"])) or {}
                fx = fill_fx_rate(f["currency"], raw.get("fx_rate_to_base"), known_fx)
                f["fx_rate"] = fx
                f["comm_usd"] = (float(f["commission"]) * fx) if f.get("commission") is not None else 0.0
            fills = without_gifts(fills, self)
            existing_groups = self.list_manual_match_groups()
            existing_legacy = self.list_manual_pairings()
            pv = validate_and_preview_manual_match_group(
                fills=fills,
                existing_groups=existing_groups,
                existing_legacy_pairings=existing_legacy,
                owner_id=oid,
                proposed_legs=legs,
                note=note_clean,
            )
            if not pv.get("ok"):
                return pv

            mid = f"mm_{uuid.uuid4().hex[:10]}"
            now = self._now()
            self.conn.execute(
                "INSERT INTO manual_match_groups("
                "match_id, account_key, contract_key, symbol, owner_id, note, created_at, updated_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, pv["account_key"], pv["contract_key"], pv["symbol"], oid, note_clean, now, now),
            )
            for lg in pv["legs"]:
                self.conn.execute(
                    "INSERT INTO manual_match_legs(match_id, exec_id, side, qty) VALUES (?, ?, ?, ?)",
                    (mid, lg["exec_id"], lg["side"], float(lg["qty"])),
                )
            if audit_actor and callable(getattr(self, "audit", None)):
                self.audit(
                    audit_actor,
                    "manual_match.save",
                    detail=f"match_id={mid} symbol={pv['symbol']} owner={oid}",
                    ip=audit_ip,
                )
            self._pair_method_rev += 1
            self._pair_checked_tc = -1
            self._bump_ledger_rev()

        return {
            "ok": True,
            "match_id": mid,
            "preview": pv,
            "group": {
                "match_id": mid,
                "account_key": pv["account_key"],
                "contract_key": pv["contract_key"],
                "symbol": pv["symbol"],
                "owner_id": oid,
                "note": note_clean,
                "legs": pv["legs"],
            },
        }

    def delete_manual_match_group(
        self,
        match_id: str,
        *,
        audit_actor: str = "",
        audit_ip: str = "",
    ) -> bool:
        mid = str(match_id or "").strip()
        if not mid:
            return False
        with transaction(self.conn):
            self.conn.execute("DELETE FROM manual_match_legs WHERE match_id = ?", (mid,))
            cur = self.conn.execute("DELETE FROM manual_match_groups WHERE match_id = ?", (mid,))
            if cur.rowcount:
                if audit_actor and callable(getattr(self, "audit", None)):
                    self.audit(audit_actor, "manual_match.delete", detail=f"match_id={mid}", ip=audit_ip)
                self._pair_method_rev += 1
                self._pair_checked_tc = -1
                self._bump_ledger_rev()
                return True
        return False

    def reset_manual_match_groups(
        self,
        *,
        symbol: str = "",
        contract_key: str = "",
        audit_actor: str = "",
        audit_ip: str = "",
    ) -> int:
        sym = str(symbol or "").strip().upper()
        ck = str(contract_key or "").strip()
        if not sym and not ck:
            return 0
        with transaction(self.conn):
            if ck:
                rows = self.conn.execute(
                    "SELECT match_id FROM manual_match_groups WHERE contract_key = ?", (ck,)
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT match_id FROM manual_match_groups WHERE UPPER(symbol) = ?", (sym,)
                ).fetchall()
            mids = [str(r["match_id"]) for r in rows]
            if not mids:
                return 0
            ph = ",".join("?" for _ in mids)
            self.conn.execute(f"DELETE FROM manual_match_legs WHERE match_id IN ({ph})", tuple(mids))
            cur = self.conn.execute(f"DELETE FROM manual_match_groups WHERE match_id IN ({ph})", tuple(mids))
            removed = int(cur.rowcount or 0)
            if removed:
                if audit_actor and callable(getattr(self, "audit", None)):
                    self.audit(
                        audit_actor,
                        "manual_match.reset",
                        detail=f"symbol={sym} contract_key={ck} removed={removed}",
                        ip=audit_ip,
                    )
                self._pair_method_rev += 1
                self._pair_checked_tc = -1
                self._bump_ledger_rev()
            return removed

    def update_manual_match_group_owner_in_tx(self, match_id: str, owner_id: str, now_iso: str) -> int:
        mid = str(match_id or "").strip()
        oid = str(owner_id or "").strip()
        cur = self.conn.execute(
            "UPDATE manual_match_groups SET owner_id = ?, updated_at = ? WHERE match_id = ?",
            (oid, now_iso, mid),
        )
        if cur.rowcount:
            self._pair_method_rev += 1
            self._pair_checked_tc = -1
        return int(cur.rowcount or 0)
