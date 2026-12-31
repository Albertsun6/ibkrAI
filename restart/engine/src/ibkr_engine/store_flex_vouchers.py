"""EngineStore Flex 借券费、股息分红与利息凭证合并持久化 Mixin。"""

from __future__ import annotations

from typing import Any

from ibkr_engine.borrow_ledger import drop_revised_borrow_fees
from ibkr_engine.db import dumps, loads, transaction
from ibkr_engine.interest_ledger import save_interest_cash
from ibkr_engine.stock_splits import save_splits


class EngineFlexVouchersMixin:
    def merge_flex_borrow_fees(self, fees: tuple | list) -> int:
        if not fees:
            return 0
        count = 0
        with transaction(self.conn):
            drop_revised_borrow_fees(self.conn, fees)
            for bf in fees:
                self.conn.execute(
                    "INSERT INTO flex_borrow_fees("
                    "fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency, account_masked"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(fee_key) DO UPDATE SET fee_usd = excluded.fee_usd, fee_rate = excluded.fee_rate, "
                    "account_masked = COALESCE(NULLIF(excluded.account_masked, ''), flex_borrow_fees.account_masked)",
                    (
                        bf.fee_key,
                        bf.value_date,
                        bf.symbol,
                        int(bf.con_id or 0),
                        float(bf.quantity or 0.0),
                        float(bf.price or 0.0),
                        float(bf.fee_usd or 0.0),
                        float(bf.fee_rate or 0.0),
                        str(bf.currency or "USD"),
                        str(getattr(bf, "account_masked", "") or ""),
                    ),
                )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def merge_flex_splits(self, splits: tuple | list) -> None:
        with transaction(self.conn):
            changed = save_splits(self.conn, splits)
        if changed:
            self._exec_method_rev += 1
            self._bump_ledger_rev()

    def list_flex_borrow_fees(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT fee_key, value_date, symbol, con_id, quantity, price, fee_usd, fee_rate, currency, account_masked "
            "FROM flex_borrow_fees ORDER BY value_date ASC, symbol ASC"
        ).fetchall()
        return [
            {
                "fee_key": str(r["fee_key"]),
                "value_date": str(r["value_date"]),
                "symbol": str(r["symbol"]),
                "con_id": int(r["con_id"] or 0),
                "quantity": float(r["quantity"] or 0.0),
                "price": float(r["price"] or 0.0),
                "fee_usd": float(r["fee_usd"] or 0.0),
                "fee_rate": float(r["fee_rate"] or 0.0),
                "currency": str(r["currency"] or "USD"),
                "account_masked": str(r["account_masked"] or ""),
            }
            for r in rows
        ]

    def merge_flex_dividends(self, dividends: tuple | list, *, has_cash_tx_section: bool = False) -> int:
        if not dividends:
            return 0
        now = self._now_utc_z()
        count = 0
        div_owner_ctx: dict[str, Any] | None = None
        with transaction(self.conn):
            for dv in dividends:
                dkey = str(dv.div_key)
                acct = str(getattr(dv, "account_masked", "") or "")
                sym = str(getattr(dv, "symbol", "") or "").upper()
                pay_d = str(getattr(dv, "pay_date", "") or "")
                rep_d = str(getattr(dv, "report_date", "") or "")
                tx_type = str(getattr(dv, "tx_type", "dividend") or "dividend")
                cat_zh = str(getattr(dv, "category_zh", "股息分红") or "股息分红")
                amt_usd = float(getattr(dv, "amount_usd", 0.0) or 0.0)
                raw_amt = float(getattr(dv, "raw_amount", amt_usd) or 0.0)
                ex_d = str(getattr(dv, "ex_date", "") or "")
                act_id = str(getattr(dv, "action_id", "") or "")
                lod = str(getattr(dv, "level_of_detail", "DETAIL") or "DETAIL")
                fx_val = getattr(dv, "fx_rate", 1.0)
                pend = 1 if bool(getattr(dv, "pending_reconcile", False)) else 0
                fp_key = str(getattr(dv, "fingerprint", "") or "")

                upgraded = False
                ccy_u = str(getattr(dv, "currency", "USD") or "USD").upper()
                desc_u = " ".join(str(getattr(dv, "description", "") or "").upper().split())
                if dkey.startswith("tx_"):
                    fp_cands: list[str] = []
                    ambiguous_fp = False
                    if fp_key:
                        fp_base = fp_key.rsplit("_", 1)[0] if fp_key.count("_") >= 2 else fp_key
                        siblings = self.conn.execute(
                            "SELECT div_key FROM flex_dividends WHERE div_key = ? OR div_key LIKE ?",
                            (fp_key, f"{fp_base}_%"),
                        ).fetchall()
                        if len(siblings) == 1:
                            fp_cands = [str(siblings[0]["div_key"])]
                        elif len(siblings) > 1:
                            ambiguous_fp = True
                            # 同一指纹多次出现存在多条无 transactionID 记录，严禁瞎猜升级！
                            self.conn.execute(
                                "UPDATE flex_dividends SET pending_reconcile = 1, updated_at = ? WHERE div_key LIKE ?",
                                (now, f"{fp_base}_%"),
                            )
                    if not fp_cands and not ambiguous_fp:
                        attr_rows = self.conn.execute(
                            "SELECT div_key, description FROM flex_dividends "
                            "WHERE div_key LIKE 'fp_%' AND account_masked = ? AND symbol = ? "
                            "AND (pay_date = ? OR report_date = ?) AND tx_type = ? "
                            "AND UPPER(currency) = ? AND ABS(raw_amount - ?) < 0.01",
                            (acct, sym, pay_d, rep_d, tx_type, ccy_u, raw_amt),
                        ).fetchall()
                        exact_desc = [
                            str(r["div_key"])
                            for r in attr_rows
                            if " ".join(str(r["description"] or "").upper().split()) == desc_u
                        ]
                        if len(exact_desc) == 1:
                            fp_cands = exact_desc
                        elif len(attr_rows) == 1 and not desc_u:
                            fp_cands = [str(attr_rows[0]["div_key"])]
                    if len(fp_cands) == 1:
                        old_k = fp_cands[0]
                        self.conn.execute(
                            "UPDATE flex_dividends SET div_key = ?, action_id = ?, "
                            "ex_date = COALESCE(NULLIF(ex_date, ''), ?), fx_rate = ?, amount_usd = ?, pending_reconcile = ?, "
                            "description = ?, level_of_detail = ?, updated_at = ? "
                            "WHERE div_key = ?",
                            (
                                dkey,
                                act_id,
                                ex_d,
                                fx_val,
                                amt_usd,
                                pend,
                                str(getattr(dv, "description", "") or ""),
                                lod,
                                now,
                                old_k,
                            ),
                        )
                        existing_assign = self.conn.execute(
                            "SELECT owner_id FROM ledger_owner_assignments WHERE target_kind = 'div' AND target_id = ?",
                            (old_k,),
                        ).fetchone()
                        if existing_assign is not None:
                            owner_str = str(existing_assign["owner_id"])
                            self.conn.execute(
                                "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                                "VALUES ('div', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                                (dkey, owner_str, now),
                            )
                            self.conn.execute(
                                "DELETE FROM ledger_owner_assignments WHERE target_kind = 'div' AND target_id = ?",
                                (old_k,),
                            )
                            if div_owner_ctx is not None:
                                div_owner_ctx["assignments"].setdefault(("div", dkey), owner_str)
                                div_owner_ctx["assignments"].pop(("div", old_k), None)
                        self.conn.execute(
                            "UPDATE bookkeeping_entries SET superseded_by_key = ?, updated_at = ? "
                            "WHERE superseded_by_key = ?",
                            (dkey, now, old_k),
                        )
                        upgraded = True

                if not upgraded:
                    self.conn.execute(
                        "INSERT INTO flex_dividends("
                        "div_key, action_id, pay_date, ex_date, report_date, symbol, con_id, tx_type, category_zh, "
                        "description, account_masked, currency, fx_rate, raw_amount, amount_usd, level_of_detail, pending_reconcile, source, updated_at"
                        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'flex', ?) "
                        "ON CONFLICT(div_key) DO UPDATE SET "
                        "ex_date = COALESCE(NULLIF(excluded.ex_date, ''), flex_dividends.ex_date), "
                        "pay_date = COALESCE(NULLIF(excluded.pay_date, ''), flex_dividends.pay_date), "
                        "fx_rate = excluded.fx_rate, amount_usd = excluded.amount_usd, pending_reconcile = excluded.pending_reconcile, "
                        "description = COALESCE(NULLIF(excluded.description, ''), flex_dividends.description), updated_at = excluded.updated_at",
                        (
                            dkey,
                            act_id,
                            pay_d,
                            ex_d,
                            rep_d,
                            sym,
                            int(getattr(dv, "con_id", 0) or 0),
                            tx_type,
                            cat_zh,
                            str(getattr(dv, "description", "") or ""),
                            acct,
                            ccy_u,
                            fx_val,
                            raw_amt,
                            amt_usd,
                            lod,
                            pend,
                            now,
                        ),
                    )
                anchor_d = pay_d or rep_d
                already_bound = self.conn.execute(
                    "SELECT 1 FROM bookkeeping_entries WHERE superseded_by_key = ? LIMIT 1", (dkey,)
                ).fetchone()
                if already_bound is None and anchor_d and sym and tx_type != "withholding_tax" and amt_usd > 0:
                    cands = self.conn.execute(
                        "SELECT id, person_id FROM bookkeeping_entries "
                        "WHERE kind = 'dividend' AND COALESCE(superseded_by_key, '') = '' "
                        "AND UPPER(TRIM(symbol)) = ? AND UPPER(TRIM(currency)) = ? "
                        "AND amount_usd > 0 AND ABS(amount_usd - ?) <= 0.05 "
                        "AND ABS(julianday(entry_date) - julianday(?)) <= 3",
                        (sym, ccy_u, amt_usd, anchor_d),
                    ).fetchall()
                    if len(cands) == 1:
                        from ibkr_engine.trader_reports import (
                            build_dividend_owner_context,
                            resolve_single_dividend_owner,
                        )

                        if div_owner_ctx is None:
                            div_owner_ctx = build_dividend_owner_context(self)
                        resolved_owner = resolve_single_dividend_owner(
                            store=self,
                            div_key=dkey,
                            symbol=sym,
                            ex_date=ex_d,
                            pay_date=anchor_d,
                            precomputed=div_owner_ctx,
                        )
                        if resolved_owner and str(cands[0]["person_id"] or "") == resolved_owner:
                            self.conn.execute(
                                "UPDATE bookkeeping_entries SET superseded_by_key = ?, updated_at = ? WHERE id = ?",
                                (dkey, now, int(cands[0]["id"])),
                            )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def list_flex_dividends(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT div_key, action_id, pay_date, ex_date, report_date, symbol, con_id, tx_type, category_zh, "
            "description, account_masked, currency, fx_rate, raw_amount, amount_usd, level_of_detail, pending_reconcile, source, updated_at "
            "FROM flex_dividends ORDER BY COALESCE(NULLIF(pay_date, ''), report_date) DESC, symbol ASC, div_key ASC"
        ).fetchall()
        return [
            {
                "div_key": str(r["div_key"]),
                "action_id": str(r["action_id"] or ""),
                "pay_date": str(r["pay_date"] or ""),
                "ex_date": str(r["ex_date"] or ""),
                "report_date": str(r["report_date"] or ""),
                "symbol": str(r["symbol"] or ""),
                "con_id": int(r["con_id"] or 0),
                "tx_type": str(r["tx_type"] or "dividend"),
                "category_zh": str(r["category_zh"] or "股息分红"),
                "description": str(r["description"] or ""),
                "account_masked": str(r["account_masked"] or ""),
                "currency": str(r["currency"] or "USD"),
                "fx_rate": float(r["fx_rate"]) if r["fx_rate"] is not None else None,
                "raw_amount": float(r["raw_amount"] or 0.0),
                "amount_usd": float(r["amount_usd"] or 0.0),
                "level_of_detail": str(r["level_of_detail"] or "DETAIL"),
                "pending_reconcile": bool(int(r["pending_reconcile"] or 0)),
                "source": str(r["source"] or "flex"),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def merge_flex_interest_vouchers(self, vouchers: tuple | list) -> int:
        if not vouchers:
            return 0
        now = self._now_utc_z()
        count = 0
        with transaction(self.conn):
            for v in vouchers:
                vkey = str(v.interest_key)
                acct = str(getattr(v, "account_masked", "") or "")
                ccy = str(getattr(v, "currency", "USD") or "USD").upper()
                fdate = str(getattr(v, "from_date", "") or "")
                tdate = str(getattr(v, "to_date", "") or "")
                pdate = str(getattr(v, "post_date", "") or tdate)
                is_per = 1 if bool(getattr(v, "is_period_accrual", True)) else 0
                pend = 1 if (bool(getattr(v, "pending_reconcile", False)) or not fdate or not tdate) else 0

                self.conn.execute(
                    "INSERT INTO flex_interest_vouchers("
                    "interest_key, from_date, to_date, post_date, account_masked, currency, interest_accrued, "
                    "accrual_reversal, ending_balance, amount_usd, is_period_accrual, pending_reconcile, superseded, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?) "
                    "ON CONFLICT(interest_key) DO UPDATE SET "
                    "from_date = excluded.from_date, to_date = excluded.to_date, post_date = excluded.post_date, "
                    "interest_accrued = excluded.interest_accrued, accrual_reversal = excluded.accrual_reversal, "
                    "ending_balance = excluded.ending_balance, amount_usd = excluded.amount_usd, "
                    "is_period_accrual = excluded.is_period_accrual, pending_reconcile = excluded.pending_reconcile, "
                    "superseded = 0, updated_at = excluded.updated_at",
                    (
                        vkey,
                        fdate,
                        tdate,
                        pdate,
                        acct,
                        ccy,
                        float(getattr(v, "interest_accrued", 0.0) or 0.0),
                        float(getattr(v, "accrual_reversal", 0.0) or 0.0),
                        float(getattr(v, "ending_balance", 0.0) or 0.0),
                        float(getattr(v, "amount_usd", 0.0) or 0.0),
                        is_per,
                        pend,
                        now,
                    ),
                )

                if fdate and tdate:
                    cur_pending = pend
                    cur_superseded = False
                    if is_per == 0:
                        covered_by_period = self.conn.execute(
                            "SELECT 1 FROM flex_interest_vouchers "
                            "WHERE superseded = 0 AND is_period_accrual = 1 AND account_masked = ? AND currency = ? "
                            "AND from_date != '' AND to_date != '' AND from_date <= ? AND to_date >= ? LIMIT 1",
                            (acct, ccy, fdate, tdate),
                        ).fetchone()
                        if covered_by_period is not None:
                            self.conn.execute(
                                "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                (now, vkey),
                            )
                            cur_superseded = True
                    if not cur_superseded:
                        peers = self.conn.execute(
                            "SELECT interest_key, from_date, to_date, pending_reconcile FROM flex_interest_vouchers "
                            "WHERE superseded = 0 AND account_masked = ? AND currency = ? AND is_period_accrual = ? AND interest_key != ?",
                            (acct, ccy, is_per, vkey),
                        ).fetchall()
                        overlap_pks: list[str] = []
                        superseded_pks: list[str] = []
                        for p in peers:
                            pk = str(p["interest_key"])
                            pf = str(p["from_date"] or "")
                            pt = str(p["to_date"] or "")
                            if not pf or not pt:
                                continue
                            if fdate <= pf and pt <= tdate:
                                superseded_pks.append(pk)
                            elif pf <= fdate and tdate <= pt:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                    (now, vkey),
                                )
                                cur_superseded = True
                                break
                            elif max(fdate, pf) <= min(tdate, pt):
                                overlap_pks.append(pk)
                                cur_pending = 1
                        if not cur_superseded:
                            for pk in superseded_pks:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? WHERE interest_key = ?",
                                    (now, pk),
                                )
                                old_assign = self.conn.execute(
                                    "SELECT owner_id FROM ledger_owner_assignments WHERE target_kind = 'int' AND target_id = ?",
                                    (pk,),
                                ).fetchone()
                                if old_assign is not None:
                                    self.conn.execute(
                                        "INSERT INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) "
                                        "VALUES ('int', ?, ?, ?) ON CONFLICT(target_kind, target_id) DO NOTHING",
                                        (vkey, str(old_assign["owner_id"]), now),
                                    )
                            for pk in overlap_pks:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET pending_reconcile = 1, updated_at = ? WHERE interest_key = ?",
                                    (now, pk),
                                )
                            self.conn.execute(
                                "UPDATE flex_interest_vouchers SET pending_reconcile = ?, updated_at = ? WHERE interest_key = ?",
                                (cur_pending, now, vkey),
                            )
                            if is_per == 1:
                                self.conn.execute(
                                    "UPDATE flex_interest_vouchers SET superseded = 1, pending_reconcile = 0, updated_at = ? "
                                    "WHERE superseded = 0 AND is_period_accrual = 0 AND account_masked = ? AND currency = ? "
                                    "AND from_date != '' AND to_date != '' AND from_date >= ? AND to_date <= ?",
                                    (now, acct, ccy, fdate, tdate),
                                )
                count += 1
        if count:
            self._bump_ledger_rev()
        return count

    def merge_flex_interest_cash(self, rows: tuple | list) -> int:
        if rows:
            with transaction(self.conn):
                for v in rows:
                    save_interest_cash(self.conn, v, self._now_utc_z())
            self._bump_ledger_rev()
        return len(rows)

    def list_flex_interest_vouchers(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT interest_key, from_date, to_date, post_date, account_masked, currency, interest_accrued, "
            "accrual_reversal, ending_balance, amount_usd, is_period_accrual, pending_reconcile, superseded, updated_at, "
            "source, description, fx_rate, raw_amount "
            "FROM flex_interest_vouchers ORDER BY to_date DESC, from_date DESC, currency ASC"
        ).fetchall()
        return [
            {
                "interest_key": str(r["interest_key"]),
                "from_date": str(r["from_date"] or ""),
                "to_date": str(r["to_date"] or ""),
                "post_date": str(r["post_date"] or ""),
                "account_masked": str(r["account_masked"] or ""),
                "currency": str(r["currency"] or "USD"),
                "interest_accrued": float(r["interest_accrued"] or 0.0),
                "accrual_reversal": float(r["accrual_reversal"] or 0.0),
                "ending_balance": float(r["ending_balance"] or 0.0),
                "amount_usd": float(r["amount_usd"] or 0.0),
                "is_period_accrual": bool(int(r["is_period_accrual"] or 0)),
                "pending_reconcile": bool(int(r["pending_reconcile"] or 0)),
                "superseded": bool(int(r["superseded"] or 0)),
                "source": str(r["source"]),
                "description": str(r["description"]),
                "fx_rate": r["fx_rate"],
                "raw_amount": float(r["raw_amount"]),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        ]

    def get_interest_summary(self) -> dict[str, Any]:
        return loads(self.get_meta("flex.interest_summary", ""))

    def save_interest_summary(self, summary: dict[str, Any]) -> None:
        if not isinstance(summary, dict):
            return
        self.set_meta("flex.interest_summary", dumps(summary))
        self._bump_ledger_rev()
