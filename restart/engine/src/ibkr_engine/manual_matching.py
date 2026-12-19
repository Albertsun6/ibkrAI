"""报告页人工匹配核心引擎（ADR-0033）：先扣除人工匹配股数、剩余股数跑标准 FIFO、联动重算净盈亏与工作台。"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from ibkr_engine.fill_notices import exec_family
from ibkr_engine.lot_pairing import EPS, _calc_spread_pnl, _simulate_contract, contract_key_for_fill


def resolve_effective_manual_groups(
    fills_by_id: dict[str, dict[str, Any]],
    groups: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """统一校验人工匹配组有效性（支持券商更正 .01->.02 按 exec_family 迁移），核算与工作台共用。"""
    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for eid, f in fills_by_id.items():
        fam = exec_family(eid)
        if fam:
            by_family[fam].append(f)

    rem_avail: dict[str, float] = {eid: float(f.get("qty") or 0.0) for eid, f in fills_by_id.items()}
    used_total: dict[str, float] = defaultdict(float)
    evaluated: list[dict[str, Any]] = []

    for g in groups or ():
        mid = str(g.get("match_id") or "").strip()
        oid = str(g.get("owner_id") or "").strip()
        g_legs = g.get("legs") or ()
        buy_items: list[tuple[dict[str, Any], float]] = []
        sell_items: list[tuple[dict[str, Any], float]] = []
        resolved_legs: list[dict[str, Any]] = []
        valid = True
        reason = ""
        accts: set[str] = set()
        cks: set[str] = set()

        for lg in g_legs:
            raw_eid = str(lg.get("exec_id") or "").strip()
            want_side = str(lg.get("side") or "").upper()
            q = float(lg.get("qty") or 0.0)
            f = fills_by_id.get(raw_eid)
            if f is None and raw_eid:
                fam = exec_family(raw_eid)
                cands = [
                    cf for cf in by_family.get(fam, ())
                    if (not want_side or str(cf.get("side") or "").upper() == want_side)
                ]
                if len(cands) == 1:
                    f = cands[0]
            if f is None:
                valid = False
                reason = f"关联成交缺失（{raw_eid}），请解除后重配"
                break
            eff_eid = str(f["exec_id"])
            if q <= EPS or q > rem_avail.get(eff_eid, 0.0) + 1e-6:
                valid = False
                reason = f"关联成交股数不足（{eff_eid}），请解除后重配"
                break
            q_eff = min(q, rem_avail[eff_eid])
            accts.add(str(f.get("account") or "default"))
            cks.add(contract_key_for_fill(f))
            side_f = str(f.get("side") or "").upper()
            resolved_legs.append({"exec_id": eff_eid, "side": side_f, "qty": q_eff})
            if side_f == "BOT":
                buy_items.append((f, q_eff))
            else:
                sell_items.append((f, q_eff))

        bsum = sum(q for _, q in buy_items)
        ssum = sum(q for _, q in sell_items)
        if valid and (len(accts) > 1 or len(cks) > 1 or bsum <= EPS or abs(bsum - ssum) > 1e-6):
            valid = False
            reason = "关联成交已变更导致买卖不平衡，请解除后重配"

        if valid:
            for f, q in buy_items + sell_items:
                eid = str(f["exec_id"])
                rem_avail[eid] = max(0.0, rem_avail[eid] - q)
                used_total[eid] += q
            evaluated.append(
                {
                    "group": g,
                    "match_id": mid,
                    "owner_id": oid,
                    "effective": True,
                    "needs_review": False,
                    "review_reason": "",
                    "buy_items": buy_items,
                    "sell_items": sell_items,
                    "resolved_legs": resolved_legs,
                }
            )
        else:
            evaluated.append(
                {
                    "group": g,
                    "match_id": mid,
                    "owner_id": oid,
                    "effective": False,
                    "needs_review": True,
                    "review_reason": reason or "关联成交已变更，本组未生效",
                    "buy_items": [],
                    "sell_items": [],
                    "resolved_legs": [],
                }
            )
    return evaluated, dict(used_total)


def _legacy_used_by_exec(legacy_pairings: list[dict[str, Any]] | None) -> dict[str, float]:
    used: dict[str, float] = defaultdict(float)
    for r in legacy_pairings or ():
        q = float(r.get("qty") or 0.0)
        if q <= EPS:
            continue
        oid = str(r.get("open_exec_id") or "").strip()
        cid = str(r.get("close_exec_id") or "").strip()
        if oid:
            used[oid] += q
        if cid:
            used[cid] += q
    return used


def _groups_used_by_exec(groups: list[dict[str, Any]] | None) -> dict[str, float]:
    used: dict[str, float] = defaultdict(float)
    for g in groups or ():
        for lg in g.get("legs") or ():
            eid = str(lg.get("exec_id") or "").strip()
            q = float(lg.get("qty") or 0.0)
            if eid and q > EPS:
                used[eid] += q
    return used


def _pair_group_legs_chronological(
    buy_items: list[tuple[dict[str, Any], float]],
    sell_items: list[tuple[dict[str, Any], float]],
    *,
    match_id: str,
    owner_id: str,
) -> list[dict[str, Any]]:
    buys = [
        {"fill": f, "rem": float(q)}
        for f, q in sorted(buy_items, key=lambda x: (str(x[0].get("utc_ts") or ""), str(x[0].get("exec_id") or "")))
        if q > EPS
    ]
    sells = [
        {"fill": f, "rem": float(q)}
        for f, q in sorted(sell_items, key=lambda x: (str(x[0].get("utc_ts") or ""), str(x[0].get("exec_id") or "")))
        if q > EPS
    ]
    bi = 0
    si = 0
    pairs: list[dict[str, Any]] = []
    while bi < len(buys) and si < len(sells):
        b = buys[bi]
        s = sells[si]
        take = min(b["rem"], s["rem"])
        if take > EPS:
            bf = b["fill"]
            sf = s["fill"]
            b_key = (str(bf.get("utc_ts") or ""), str(bf.get("exec_id") or ""))
            s_key = (str(sf.get("utc_ts") or ""), str(sf.get("exec_id") or ""))
            is_long = b_key < s_key
            of = bf if is_long else sf
            cf = sf if is_long else bf
            spread = _calc_spread_pnl(of, cf, take)
            pairs.append(
                {
                    "open_exec_id": of["exec_id"],
                    "close_exec_id": cf["exec_id"],
                    "open_date": of.get("utc_date") or "",
                    "open_time": of.get("utc_time") or "",
                    "open_price": float(of["price"]),
                    "close_date": cf.get("utc_date") or "",
                    "close_time": cf.get("utc_time") or "",
                    "close_price": float(cf["price"]),
                    "qty": take,
                    "spread_pnl": spread,
                    "currency": cf.get("currency") or "USD",
                    "multiplier": float(cf.get("multiplier") or of.get("multiplier") or 1.0),
                    "mode": "manual_group",
                    "mode_zh": "人工",
                    "match_id": match_id,
                    "match_owner_id": owner_id,
                    "direction": "long" if is_long else "short",
                    "contract_desc": cf.get("contract_desc") or cf.get("symbol") or "",
                }
            )
        b["rem"] -= take
        s["rem"] -= take
        if b["rem"] <= EPS:
            bi += 1
        if s["rem"] <= EPS:
            si += 1
    return pairs


def validate_and_preview_manual_match_group(
    *,
    fills: list[dict[str, Any]],
    existing_groups: list[dict[str, Any]] | None,
    existing_legacy_pairings: list[dict[str, Any]] | None,
    owner_id: str,
    proposed_legs: list[dict[str, Any]],
    note: str = "",
) -> dict[str, Any]:
    """原子校验拟建人工匹配组（同户同合约、买卖平衡、不超可配余量）并计算预估净盈亏。"""
    oid = str(owner_id or "").strip()
    if not oid:
        return {"ok": False, "error": "请选择归属"}

    fill_map = {str(f["exec_id"]): f for f in fills or ()}
    merged_qty: dict[str, float] = {}
    for raw in proposed_legs or ():
        eid = str(raw.get("exec_id") or "").strip()
        try:
            q = float(raw.get("qty") or 0.0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "配对数量格式无效"}
        if not math.isfinite(q) or q < -EPS:
            return {"ok": False, "error": "配对数量不能为负数或非数字"}
        if q <= EPS:
            continue
        if not eid or eid not in fill_map:
            return {"ok": False, "error": f"未找到成交记录：{eid or '--'}"}
        merged_qty[eid] = merged_qty.get(eid, 0.0) + q

    if not merged_qty:
        return {"ok": False, "error": "请至少勾选买入与卖出各一笔成交"}

    acct_set: set[str] = set()
    ck_set: set[str] = set()
    sym_set: set[str] = set()
    buy_items: list[tuple[dict[str, Any], float]] = []
    sell_items: list[tuple[dict[str, Any], float]] = []
    legs_clean: list[dict[str, Any]] = []

    _eval_existing, used_groups = resolve_effective_manual_groups(fill_map, existing_groups)
    used_legacy = _legacy_used_by_exec(existing_legacy_pairings)

    for eid, q in merged_qty.items():
        f = fill_map[eid]
        side = str(f.get("side") or "").upper()
        if side not in {"BOT", "SLD"}:
            return {"ok": False, "error": f"成交方向无效：{eid}"}
        acct = str(f.get("account") or "default")
        ck = contract_key_for_fill(f)
        acct_set.add(acct)
        ck_set.add(ck)
        sym_set.add(str(f.get("symbol") or "").upper())

        total_q = float(f.get("qty") or 0.0)
        already = used_groups.get(eid, 0.0) + used_legacy.get(eid, 0.0)
        avail = max(0.0, total_q - already)
        if q > avail + 1e-6:
            return {"ok": False, "error": f"成交 {eid} 分配数量 {q:g} 超过可配余量 {avail:g}"}

        legs_clean.append({"exec_id": eid, "side": side, "qty": q})
        if side == "BOT":
            buy_items.append((f, q))
        else:
            sell_items.append((f, q))

    if len(acct_set) > 1 or len(ck_set) > 1:
        return {"ok": False, "error": "禁止跨账户或跨合约人工匹配"}

    buy_sum = sum(q for _, q in buy_items)
    sell_sum = sum(q for _, q in sell_items)
    if buy_sum <= EPS or sell_sum <= EPS:
        return {"ok": False, "error": "人工匹配必须同时包含买入与卖出成交"}
    if abs(buy_sum - sell_sum) > 1e-6:
        return {"ok": False, "error": f"买卖配对股数不平衡（买 {buy_sum:g}，卖 {sell_sum:g}）"}

    pairs = _pair_group_legs_chronological(buy_items, sell_items, match_id="preview", owner_id=oid)
    qty_total = sum(p["qty"] for p in pairs)
    buy_avg = sum(float(f["price"]) * q for f, q in buy_items) / buy_sum
    sell_avg = sum(float(f["price"]) * q for f, q in sell_items) / sell_sum
    comm_total = 0.0
    for f, q in buy_items + sell_items:
        fq = float(f.get("qty") or 0.0)
        fx = float(f.get("fx_rate") or 1.0)
        c_raw = float(f["comm_usd"]) if f.get("comm_usd") is not None else (float(f.get("commission") or 0.0) * fx)
        if fq > EPS:
            comm_total += c_raw * (q / fq)
    spread_usd = sum(float(p["spread_pnl"]) * float(fill_map[p["close_exec_id"]].get("fx_rate") or 1.0) for p in pairs)
    est_net = spread_usd - comm_total
    direction = pairs[0]["direction"] if pairs else "long"
    last_close = max(
        (fill_map[p["close_exec_id"]] for p in pairs),
        key=lambda x: (str(x.get("utc_ts") or ""), str(x.get("exec_id") or "")),
    )

    return {
        "ok": True,
        "account_key": next(iter(acct_set)),
        "contract_key": next(iter(ck_set)),
        "symbol": next(iter(sym_set)),
        "owner_id": oid,
        "note": note,
        "legs": legs_clean,
        "qty": qty_total,
        "buy_qty": buy_sum,
        "sell_qty": sell_sum,
        "buy_avg_price": buy_avg,
        "sell_avg_price": sell_avg,
        "direction": direction,
        "direction_zh": "多" if direction == "long" else "空",
        "trade_date": str(last_close.get("trade_date") or last_close.get("utc_date") or ""),
        "comm_usd": comm_total,
        "est_net_pnl_usd": est_net,
    }


def simulate_contract_with_manual_groups(
    ordered: list[dict[str, Any]],
    legacy_manual_rules: list[dict[str, Any]] | None,
    manual_groups_for_ck: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    """对单一 (account, contract_key) 先扣除人工匹配组股数，再对其余未配股数跑标准 FIFO。"""
    legacy = list(legacy_manual_rules or ())
    groups = list(manual_groups_for_ck or ())
    if not groups:
        sim, _ = _simulate_contract(ordered, legacy, strict_manual=False)
        has_any_manual = any(bool(v.get("has_manual")) for v in sim.values())
        for v in sim.values():
            v["contract_has_manual"] = has_any_manual
            v["manual_group_used_qty"] = 0.0
        return sim

    by_id = {str(f["exec_id"]): f for f in ordered}
    evaluated, _used_eff = resolve_effective_manual_groups(by_id, groups)
    rem_avail: dict[str, float] = {str(f["exec_id"]): float(f.get("qty") or 0.0) for f in ordered}
    manual_used: dict[str, float] = defaultdict(float)
    manual_open_q: dict[str, float] = defaultdict(float)
    manual_close_q: dict[str, float] = defaultdict(float)
    manual_close_pairs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    manual_open_pairs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    active_group_applied = False

    for ev in evaluated:
        if not ev["effective"]:
            continue
        pairs = _pair_group_legs_chronological(
            ev["buy_items"], ev["sell_items"], match_id=ev["match_id"], owner_id=ev["owner_id"]
        )
        if not pairs:
            continue
        active_group_applied = True
        for f, q in ev["buy_items"] + ev["sell_items"]:
            eid = str(f["exec_id"])
            rem_avail[eid] = max(0.0, rem_avail[eid] - q)
            manual_used[eid] += q
        for p in pairs:
            pq = float(p["qty"])
            manual_open_q[p["open_exec_id"]] += pq
            manual_close_q[p["close_exec_id"]] += pq
            manual_close_pairs[p["close_exec_id"]].append(p)
            manual_open_pairs[p["open_exec_id"]].append(p)

    # F1 & R2-P0-NEW-1: 人工预扣改变了合约剩余持仓路径，保留原始期初缺口的券商净盈亏份额，非缺口成交清空旧 realized_pnl 按净仓重判
    base_sim_unmodified, _ = _simulate_contract(ordered, [], strict_manual=False) if active_group_applied else ({}, None)
    orig_gap_by_eid: dict[str, float] = {}
    orig_gap_rpnl_by_eid: dict[str, float | None] = {}
    if active_group_applied:
        for f in ordered:
            eid = str(f["exec_id"])
            bst = base_sim_unmodified.get(eid) or {}
            ogap = float(bst.get("unmatched_close_qty") or 0.0)
            orig_gap_by_eid[eid] = ogap
            rpnl_raw = f.get("realized_pnl")
            if ogap > EPS and rpnl_raw is not None:
                orig_spread_k = 0.0
                orig_open_comm_k = 0.0
                orig_matched_k = 0.0
                for bp in bst.get("close_pairings") or ():
                    bpq = float(bp.get("qty") or 0.0)
                    if bpq <= EPS:
                        continue
                    orig_matched_k += bpq
                    orig_spread_k += float(bp.get("spread_pnl") or 0.0)
                    bof = by_id.get(str(bp.get("open_exec_id") or ""))
                    if bof is not None and float(bof.get("qty") or 0.0) > EPS:
                        orig_open_comm_k += float(bof.get("commission") or 0.0) * (bpq / float(bof["qty"]))
                fq = float(f.get("qty") or 0.0)
                orig_close_comm_k = float(f.get("commission") or 0.0) * (orig_matched_k / fq) if fq > EPS else 0.0
                orig_gap_rpnl_by_eid[eid] = float(rpnl_raw) - (orig_spread_k - orig_open_comm_k - orig_close_comm_k)
            else:
                orig_gap_rpnl_by_eid[eid] = None

    residual_ordered: list[dict[str, Any]] = []
    for f in ordered:
        eid = str(f["exec_id"])
        rq = rem_avail.get(eid, 0.0)
        if rq > EPS:
            fc = dict(f)
            fc["qty"] = rq
            if active_group_applied and orig_gap_by_eid.get(eid, 0.0) <= EPS:
                fc["realized_pnl"] = None
            residual_ordered.append(fc)

    res_sim, _ = _simulate_contract(residual_ordered, legacy, strict_manual=False)
    has_any_manual = active_group_applied or any(bool(v.get("has_manual")) for v in res_sim.values())

    out: dict[str, dict[str, Any]] = {}
    for f in ordered:
        eid = str(f["exec_id"])
        rs = res_sim.get(eid)
        mc_pairs = manual_close_pairs.get(eid, [])
        mo_pairs = manual_open_pairs.get(eid, [])
        rc_pairs = list(rs.get("close_pairings") or ()) if rs else []
        ro_pairs = list(rs.get("open_pairings") or ()) if rs else []
        all_c = mc_pairs + rc_pairs
        all_o = mo_pairs + ro_pairs
        open_qty = (float(rs["open_qty"]) if rs else 0.0) + manual_open_q.get(eid, 0.0)
        close_qty = (float(rs["close_qty"]) if rs else 0.0) + manual_close_q.get(eid, 0.0)
        rem_open = float(rs["remaining_open_qty"]) if rs else 0.0
        unmatched = float(rs["unmatched_close_qty"]) if rs else 0.0
        spread_total = sum(float(p["spread_pnl"]) for p in all_c) if all_c else None
        if close_qty > EPS and open_qty > EPS:
            role = "split"
        elif close_qty > EPS:
            role = "close"
        else:
            role = "open"
        out[eid] = {
            "exec_id": eid,
            "account_key": f["account"],
            "contract_key": contract_key_for_fill(f),
            "symbol": f["symbol"],
            "contract_desc": f.get("contract_desc") or f["symbol"],
            "side": f["side"],
            "side_zh": f.get("side_zh") or ("买入" if f["side"] == "BOT" else "卖出"),
            "utc_date": f.get("utc_date") or "",
            "utc_time": f.get("utc_time") or "",
            "price": float(f["price"]),
            "qty": float(f["qty"]),
            "currency": f.get("currency") or "USD",
            "multiplier": float(f.get("multiplier") or 1.0),
            "realized_pnl": f.get("realized_pnl"),
            "role": role,
            "open_qty": open_qty,
            "close_qty": close_qty,
            "res_open_qty": float(rs["open_qty"]) if rs else 0.0,
            "remaining_open_qty": rem_open,
            "unmatched_close_qty": unmatched,
            "orig_unmatched_close_qty": orig_gap_by_eid.get(eid, 0.0),
            "orig_gap_rpnl_native": orig_gap_rpnl_by_eid.get(eid),
            "needs_review": bool(rs["needs_review"]) if rs else False,
            "review_reason": str(rs["review_reason"]) if rs else "",
            "has_manual": bool((rs and rs.get("has_manual")) or manual_used.get(eid, 0.0) > EPS),
            "contract_has_manual": has_any_manual,
            "manual_group_used_qty": manual_used.get(eid, 0.0),
            "spread_pnl_total": spread_total,
            "close_pairings": all_c,
            "open_pairings": all_o,
            "candidates": list(rs.get("candidates") or ()) if rs else [],
        }
    return out


def build_close_fill_records(
    enriched: list[dict[str, Any]],
    by_exec_id: dict[str, dict[str, Any]],
    pairing_map: dict[str, dict[str, Any]],
    names: dict[str, str],
) -> list[dict[str, Any]]:
    """将配对结果拆分为逐笔平仓记录（分离人工匹配组与剩余 FIFO 切片，保持净盈亏总额守恒）。"""
    records: list[dict[str, Any]] = []
    for ef in enriched:
        pinfo = pairing_map.get(ef["exec_id"]) or {}
        rpnl = ef["broker_rpnl_usd"]
        has_nonzero_broker = rpnl is not None and abs(rpnl) > 1e-9
        cqty_total = float(pinfo.get("close_qty") or 0.0)
        oqty_total = float(pinfo.get("open_qty") or 0.0)
        unmatched_close = float(pinfo.get("unmatched_close_qty") or 0.0)
        contract_has_manual = bool(pinfo.get("contract_has_manual"))
        if cqty_total <= EPS and not has_nonzero_broker:
            continue
        raw_qty = float(ef["qty"] or 0.0)
        if raw_qty <= EPS:
            continue

        mult = float(ef.get("multiplier") or 1.0)
        fx = ef["fx_rate"] or 1.0
        all_pairs = list(pinfo.get("close_pairings") or ())
        mg_pairs = [p for p in all_pairs if p.get("mode") == "manual_group"]
        res_pairs = [p for p in all_pairs if p.get("mode") != "manual_group"]

        # 1) 人工匹配组切片：按 (match_id, direction, match_owner_id) 独立核算
        mg_buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        mg_close_qty_sum = 0.0
        for p in mg_pairs:
            pq = float(p.get("qty") or 0.0)
            if pq <= EPS:
                continue
            mg_close_qty_sum += pq
            mid = str(p.get("match_id") or "")
            pdir = str(p.get("direction") or ("long" if ef["side"] == "SLD" else "short"))
            moid = str(p.get("match_owner_id") or ef["close_trader_id"])
            mg_buckets[(mid, pdir, moid)].append(p)

        for (mid, pdir, moid), plist in mg_buckets.items():
            mq = sum(float(p["qty"]) for p in plist)
            open_w = sum(float(p["qty"]) * float(p["open_price"]) for p in plist)
            spread_usd = sum(float(p.get("spread_pnl") or 0.0) * fx for p in plist)
            open_comm = 0.0
            open_eids: list[str] = []
            open_qty_by_eid: dict[str, float] = defaultdict(float)
            for p in plist:
                pq = float(p["qty"])
                oid = str(p["open_exec_id"])
                open_eids.append(oid)
                open_qty_by_eid[oid] += pq
                of = by_exec_id.get(oid)
                if of is not None and float(of["qty"]) > EPS:
                    open_comm += float(of["comm_usd"]) * (pq / float(of["qty"]))
            close_comm = float(ef["comm_usd"]) * (mq / raw_qty)
            net_pnl = spread_usd - open_comm - close_comm
            records.append(
                {
                    "exec_id": ef["exec_id"],
                    "order_key": ef["order_key"],
                    "trade_date": ef["trade_date"],
                    "sort_ts": ef["utc_ts"],
                    "symbol": ef["symbol"],
                    "sec_type": ef["sec_type"],
                    "trader_id": moid,
                    "trader_name": names.get(moid, moid),
                    "direction": pdir,
                    "qty": mq,
                    "open_px": (open_w / mq) if mq > EPS else None,
                    "close_px": float(ef["price"]),
                    "comm_usd": close_comm + open_comm,
                    "net_pnl_usd": net_pnl,
                    "multiplier": mult,
                    "fx_rate": fx,
                    "currency": ef["currency"],
                    "target_kind": "manual_match",
                    "target_id": mid,
                    "manual_match_id": mid,
                    "open_eids": open_eids,
                    "open_qty_by_eid": dict(open_qty_by_eid),
                    "pairing_flag": "ok",
                }
            )

        # 2) 剩余 FIFO 切片（若无人工组则退化为 100% 原逻辑）
        res_cqty = max(0.0, cqty_total - mg_close_qty_sum)
        if res_cqty <= EPS and (contract_has_manual or mg_close_qty_sum > EPS or not has_nonzero_broker):
            continue

        res_open_qty = float(pinfo.get("res_open_qty") if "res_open_qty" in pinfo else oqty_total)
        res_raw_qty = max(0.0, raw_qty - float(pinfo.get("manual_group_used_qty") or 0.0))
        is_reversing = res_cqty > EPS and (res_open_qty > EPS or res_cqty < res_raw_qty - EPS)
        leg_qty = res_cqty if (contract_has_manual or mg_close_qty_sum > EPS or is_reversing) else raw_qty
        if leg_qty <= EPS:
            continue
        leg_ratio = min(1.0, max(0.0, leg_qty / raw_qty))
        direction = "long" if ef["side"] == "SLD" else "short"
        close_comm = float(ef["comm_usd"]) * leg_ratio

        open_comm_alloc = 0.0
        matched_qty = 0.0
        open_px_weighted = 0.0
        spread_usd_sum = 0.0
        open_eids = []
        open_qty_by_eid = defaultdict(float)
        for pair in res_pairs:
            pq = float(pair.get("qty") or 0.0)
            if pq <= EPS:
                continue
            oid = str(pair["open_exec_id"])
            open_eids.append(oid)
            open_qty_by_eid[oid] += pq
            of = by_exec_id.get(oid)
            matched_qty += pq
            open_px_weighted += pq * float(pair["open_price"])
            spread_usd_sum += float(pair.get("spread_pnl") or 0.0) * fx
            if of is not None and float(of["qty"]) > EPS:
                open_comm_alloc += float(of["comm_usd"]) * (pq / float(of["qty"]))

        use_recalc = contract_has_manual and unmatched_close <= EPS and matched_qty >= leg_qty - 1e-6
        orig_gap = float(pinfo.get("orig_unmatched_close_qty") or 0.0)
        orig_gap_rpnl = pinfo.get("orig_gap_rpnl_native")
        if use_recalc:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm
            comm_display = close_comm + open_comm_alloc
        elif contract_has_manual and unmatched_close > EPS and orig_gap > EPS and orig_gap_rpnl is not None:
            gap_ratio = min(1.0, unmatched_close / orig_gap)
            matched_close_comm = close_comm * (matched_qty / leg_qty) if leg_qty > EPS else 0.0
            net_pnl_usd = (spread_usd_sum - open_comm_alloc - matched_close_comm) + float(orig_gap_rpnl) * fx * gap_ratio
            comm_display = close_comm + open_comm_alloc
            denom = leg_qty * mult * fx
            if denom > EPS:
                implied_all = (
                    float(ef["price"]) - ((net_pnl_usd + close_comm) / denom)
                    if direction == "long"
                    else float(ef["price"]) + ((net_pnl_usd + close_comm) / denom)
                )
                if implied_all > 0:
                    open_px_weighted = leg_qty * implied_all
        elif rpnl is not None and (has_nonzero_broker or res_cqty > EPS) and not contract_has_manual:
            net_pnl_usd = float(rpnl)
            comm_display = close_comm
            if max(0.0, leg_qty - matched_qty) > EPS and has_nonzero_broker:
                denom = leg_qty * mult * fx
                if denom > EPS:
                    implied_all = (
                        float(ef["price"]) - ((net_pnl_usd + close_comm) / denom)
                        if direction == "long"
                        else float(ef["price"]) + ((net_pnl_usd + close_comm) / denom)
                    )
                    if implied_all > 0:
                        open_px_weighted = leg_qty * implied_all
        else:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm
            comm_display = close_comm

        eff_tid = ef["close_trader_id"]
        target_kind = "close_leg" if is_reversing else "exec"
        records.append(
            {
                "exec_id": ef["exec_id"],
                "order_key": ef["order_key"],
                "trade_date": ef["trade_date"],
                "sort_ts": ef["utc_ts"],
                "symbol": ef["symbol"],
                "sec_type": ef["sec_type"],
                "trader_id": eff_tid,
                "trader_name": names.get(eff_tid, eff_tid),
                "direction": direction,
                "qty": leg_qty,
                "open_px": (open_px_weighted / leg_qty) if open_px_weighted > EPS else None,
                "close_px": float(ef["price"]),
                "comm_usd": comm_display,
                "net_pnl_usd": net_pnl_usd,
                "multiplier": mult,
                "fx_rate": fx,
                "currency": ef["currency"],
                "target_kind": target_kind,
                "target_id": ef["exec_id"],
                "manual_match_id": "",
                "open_eids": open_eids,
                "open_qty_by_eid": dict(open_qty_by_eid),
                "pairing_flag": "pending_reconcile" if (unmatched_close > EPS or max(0.0, leg_qty - matched_qty) > EPS) else "ok",
            }
        )
    return records


def build_manual_match_workbench(
    *,
    store: Any,
    raw_executions: list[Any] | tuple[Any, ...],
    symbol: str,
    start_str: str = "",
    end_str: str = "",
) -> dict[str, Any]:
    """构建人工匹配弹窗所需候选挂单列表与当前已生效人工匹配组摘要。"""
    from ibkr_engine.bookkeeping import list_people
    from ibkr_engine.pnl_reports import _normalize_all_fills
    from ibkr_engine.trader_reports import _build_owner_catalog, _default_trader_cfg, _enrich_fills_with_traders

    sym = str(symbol or "").strip().upper()
    cfg = _default_trader_cfg(store.get_trader_config() if hasattr(store, "get_trader_config") else None)
    people = list_people(store, include_inactive=True)
    default_owner = store.get_default_trade_person() if hasattr(store, "get_default_trade_person") else "partner"
    _catalog, names, eff_default = _build_owner_catalog(people, cfg, default_owner)
    assignments = store.list_ledger_owner_assignments() if hasattr(store, "list_ledger_owner_assignments") else {}
    default_history = store.get_owner_default_history() if hasattr(store, "get_owner_default_history") else None

    raw_by_id: dict[str, dict[str, Any]] = {}
    for r in raw_executions or ():
        d = dict(r) if not isinstance(r, dict) else r
        eid = str(d.get("exec_id") or "").strip()
        if eid:
            raw_by_id[eid] = d

    fills = _normalize_all_fills(list(raw_executions or ()))
    enriched, by_exec_id = _enrich_fills_with_traders(
        fills, raw_by_id, assignments, cfg, names, default_history=default_history, default_owner=eff_default
    )

    groups_all = store.list_manual_match_groups(symbol=sym) if hasattr(store, "list_manual_match_groups") else []
    legacy_all = store.list_manual_pairings() if hasattr(store, "list_manual_pairings") else []
    evaluated_groups, used_groups = resolve_effective_manual_groups(by_exec_id, groups_all)
    used_legacy = _legacy_used_by_exec(legacy_all)

    s_iso = str(start_str or "").strip()[:10]
    e_iso = str(end_str or "").strip()[:10]

    order_groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        if sym and str(ef["symbol"]).upper() != sym:
            continue
        td = str(ef.get("trade_date") or "")
        if s_iso and td and td < s_iso:
            continue
        if e_iso and td and td > e_iso:
            continue
        order_groups[(td, ef["order_key"], ef["side"], ef["contract_key"])].append(ef)

    candidates: list[dict[str, Any]] = []
    for (td, okey, side, ck), items in order_groups.items():
        items_s = sorted(items, key=lambda x: (x["utc_ts"], x["exec_id"]))
        first, last = items_s[0], items_s[-1]
        tot_qty = sum(float(x["qty"]) for x in items_s)
        avg_px = sum(float(x["qty"]) * float(x["price"]) for x in items_s) / tot_qty if tot_qty > EPS else float(first["price"])
        comm_sum = sum(float(x["comm_usd"]) for x in items_s)
        execs_out = []
        used_sum = 0.0
        for x in items_s:
            eid = x["exec_id"]
            xq = float(x["qty"])
            uq = min(xq, used_groups.get(eid, 0.0) + used_legacy.get(eid, 0.0))
            aq = max(0.0, xq - uq)
            used_sum += uq
            execs_out.append(
                {
                    "exec_id": eid,
                    "time_hkt": x.get("time_hkt") or "",
                    "utc_ts": x.get("utc_ts") or "",
                    "qty": xq,
                    "used_qty": uq,
                    "avail_qty": aq,
                    "price": float(x["price"]),
                    "comm_usd": float(x["comm_usd"]),
                    "fx_rate": float(x.get("fx_rate") or 1.0),
                    "multiplier": float(x.get("multiplier") or 1.0),
                }
            )
        candidates.append(
            {
                "order_key": f"{td}|{okey}|{first['trader_id']}",
                "raw_order_key": okey,
                "account_key": first["account"],
                "contract_key": ck,
                "symbol": first["symbol"],
                "trade_date": td,
                "time_hkt": last.get("time_hkt") or "",
                "sort_ts": last.get("utc_ts") or "",
                "side": side,
                "side_zh": "买入" if side == "BOT" else "卖出",
                "qty": tot_qty,
                "used_qty": used_sum,
                "avail_qty": max(0.0, tot_qty - used_sum),
                "avg_price": avg_px,
                "comm_usd": comm_sum,
                "trader_id": first["trader_id"],
                "trader_name": names.get(first["trader_id"], first["trader_id"]),
                "exec_ids": [x["exec_id"] for x in items_s],
                "execs": execs_out,
            }
        )
    candidates.sort(key=lambda c: (c["trade_date"], c["sort_ts"], c["raw_order_key"]))

    groups_out: list[dict[str, Any]] = []
    for ev in evaluated_groups:
        g = ev["group"]
        buy_items = ev["buy_items"]
        sell_items = ev["sell_items"]
        pairs = _pair_group_legs_chronological(
            buy_items, sell_items, match_id=g["match_id"], owner_id=g["owner_id"]
        ) if ev["effective"] else []
        gq = sum(float(p["qty"]) for p in pairs)
        bsum = sum(q for _, q in buy_items)
        ssum = sum(q for _, q in sell_items)
        buy_avg = sum(float(f["price"]) * q for f, q in buy_items) / bsum if bsum > EPS else 0.0
        sell_avg = sum(float(f["price"]) * q for f, q in sell_items) / ssum if ssum > EPS else 0.0
        comm_sum = 0.0
        for f, q in buy_items + sell_items:
            if float(f["qty"]) > EPS:
                comm_sum += float(f["comm_usd"]) * (q / float(f["qty"]))
        spread_usd = sum(float(p["spread_pnl"]) * float(by_exec_id[p["close_exec_id"]]["fx_rate"]) for p in pairs)
        gdir = pairs[0]["direction"] if pairs else "long"
        last_close = max(
            (by_exec_id[p["close_exec_id"]] for p in pairs),
            key=lambda x: (str(x.get("utc_ts") or ""), str(x.get("exec_id") or "")),
        ) if pairs else None
        groups_out.append(
            {
                "match_id": g["match_id"],
                "account_key": g["account_key"],
                "contract_key": g["contract_key"],
                "symbol": g["symbol"],
                "owner_id": g["owner_id"],
                "owner_name": names.get(g["owner_id"], g["owner_id"]),
                "note": g.get("note") or "",
                "direction": gdir,
                "direction_zh": ("多" if gdir == "long" else "空") if ev["effective"] else "待核",
                "trade_date": last_close["trade_date"] if last_close else "",
                "qty": gq,
                "buy_avg_price": buy_avg,
                "sell_avg_price": sell_avg,
                "comm_usd": comm_sum,
                "net_pnl_usd": spread_usd - comm_sum,
                "effective": ev["effective"],
                "needs_review": ev["needs_review"],
                "review_reason": ev["review_reason"],
                "legs": ev["resolved_legs"] if ev["effective"] else (g.get("legs") or []),
            }
        )

    return {
        "ok": True,
        "symbol": sym,
        "candidates": candidates,
        "groups": groups_out,
    }
