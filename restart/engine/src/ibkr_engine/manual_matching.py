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


def group_manual_matches_by_ack(
    fills_by_id: dict[str, dict[str, Any]],
    groups: list[dict[str, Any]] | None,
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """按 (account, contract_key) 归桶人工匹配组（支持首腿 .01->.02 更正按 exec_family 回退解析）。"""
    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for eid, f in fills_by_id.items():
        fam = exec_family(eid)
        if fam:
            by_family[fam].append(f)
    out: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for g in groups or ():
        glegs = g.get("legs") or ()
        if not glegs:
            continue
        matched_fill: dict[str, Any] | None = None
        for lg in glegs:
            raw_eid = str(lg.get("exec_id") or "").strip()
            want_side = str(lg.get("side") or "").upper()
            f = fills_by_id.get(raw_eid)
            if f is None and raw_eid:
                cands = [
                    cf for cf in by_family.get(exec_family(raw_eid), ())
                    if (not want_side or str(cf.get("side") or "").upper() == want_side)
                ]
                if len(cands) == 1:
                    f = cands[0]
            if f is not None:
                matched_fill = f
                break
        if matched_fill is not None:
            ck = str(matched_fill.get("contract_key") or contract_key_for_fill(matched_fill))
            out[(str(matched_fill.get("account") or "default"), ck)].append(g)
    return out


def build_exec_manual_owner_map(
    by_exec_id: dict[str, dict[str, Any]],
    groups: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    """计算 100% 由单一归属有效人工匹配组占用的成交投影归属（视图层投影，绝不破坏解绑无损回滚）。"""
    if not groups:
        return {}
    evaluated, used_total = resolve_effective_manual_groups(by_exec_id, groups)
    owners_by_eid: dict[str, set[str]] = defaultdict(set)
    mids_by_eid: dict[str, list[str]] = defaultdict(list)
    for ev in evaluated:
        if not ev["effective"]:
            continue
        mid = str(ev["match_id"])
        oid = str(ev["owner_id"])
        for lg in ev["resolved_legs"]:
            eid = str(lg["exec_id"])
            if oid:
                owners_by_eid[eid].add(oid)
            if mid and mid not in mids_by_eid[eid]:
                mids_by_eid[eid].append(mid)
    out: dict[str, dict[str, Any]] = {}
    for eid, uq in used_total.items():
        f = by_exec_id.get(eid)
        if f is None:
            continue
        fq = float(f.get("qty") or 0.0)
        owners = owners_by_eid.get(eid) or set()
        if fq > EPS and uq >= fq - 1e-6 and len(owners) == 1:
            out[eid] = {"owner_id": next(iter(owners)), "match_ids": list(mids_by_eid.get(eid) or ())}
    return out


def sync_exclusive_manual_groups_for_exec_owners(
    store: Any,
    exec_ids: list[str],
    owner_id: str,
    raw_executions: list[Any] | tuple[Any, ...],
    now_iso: str,
) -> int:
    """在写事务内对按 exec 改属的 100% 独占人工匹配组同步 owner_id（含部分拆单共享腿的组绝不误改）。"""
    if not exec_ids or not hasattr(store, "list_manual_match_groups") or not hasattr(store, "update_manual_match_group_owner_in_tx"):
        return 0
    groups = store.list_manual_match_groups()
    if not groups:
        return 0
    from ibkr_engine.pnl_reports import _normalize_all_fills

    raw_list = list(raw_executions) if raw_executions else [dict(r) for r in store.list_observed_executions()]
    fills_by_id = {str(f["exec_id"]): f for f in _normalize_all_fills(raw_list)}
    evaluated, used_total = resolve_effective_manual_groups(fills_by_id, groups)
    target_set = {str(x).strip() for x in exec_ids if str(x).strip()}
    updated = 0
    for ev in evaluated:
        if not ev["effective"]:
            continue
        ev_qty: dict[str, float] = defaultdict(float)
        for lg in ev["resolved_legs"]:
            ev_qty[str(lg["exec_id"])] += float(lg["qty"])
        if not any(eid in target_set for eid in ev_qty):
            continue
        all_exclusive = bool(ev_qty) and all(
            (eid in fills_by_id)
            and abs(q - float(fills_by_id[eid].get("qty") or 0.0)) <= 1e-6
            and abs(used_total.get(eid, 0.0) - q) <= 1e-6
            for eid, q in ev_qty.items()
        )
        if all_exclusive:
            updated += store.update_manual_match_group_owner_in_tx(ev["match_id"], owner_id, now_iso)
    return updated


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

    # F2: 预演合并后合约模拟，禁止直接消费缺期初开仓记录的平仓单导致剩余虚拟期初仓无法闭合
    acct_k = next(iter(acct_set))
    ck_k = next(iter(ck_set))
    cand_group = {
        "match_id": "preview",
        "account_key": acct_k,
        "contract_key": ck_k,
        "symbol": next(iter(sym_set)),
        "owner_id": oid,
        "legs": legs_clean,
    }
    ck_ordered = sorted(
        [f for f in fills or () if str(f.get("account") or "default") == acct_k and contract_key_for_fill(f) == ck_k],
        key=lambda x: (str(x.get("utc_ts") or "9999-99-99"), str(x.get("exec_id") or "")),
    )
    ck_eids = {str(f["exec_id"]) for f in ck_ordered}
    ck_legacy = [r for r in (existing_legacy_pairings or ()) if str(r.get("close_exec_id") or "").strip() in ck_eids]
    ck_groups = list(group_manual_matches_by_ack(fill_map, existing_groups).get((acct_k, ck_k), ())) + [cand_group]
    sim_check = simulate_contract_with_manual_groups(ck_ordered, ck_legacy, ck_groups)
    if any(bool(v.get("unresolvable_prehistory") or v.get("unclosed_virtual_prehistory")) for v in sim_check.values()):
        return {"ok": False, "error": "关联成交存在缺期初/缺失开仓记录且无法唯一核算期初成本，为防止错算已拒绝保存"}

    return {
        "ok": True,
        "account_key": acct_k,
        "contract_key": ck_k,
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


def _partition_contract_components(
    ordered: list[dict[str, Any]],
    base_sim: dict[str, dict[str, Any]],
    evaluated_groups: list[dict[str, Any]],
    legacy_rules: list[dict[str, Any]],
) -> list[tuple[int, int]]:
    """将单一合约按基线配对、人工匹配组与期初缺口连通性切分为互不跨越的连续平仓周期段。"""
    n = len(ordered)
    if n == 0:
        return []
    idx_by_eid = {str(f["exec_id"]): i for i, f in enumerate(ordered)}
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    for eid, st in base_sim.items():
        ci = idx_by_eid.get(eid)
        if ci is None:
            continue
        for p in st.get("close_pairings") or ():
            oi = idx_by_eid.get(str(p.get("open_exec_id") or ""))
            if oi is not None:
                _union(oi, ci)
    for ev in evaluated_groups:
        if not ev["effective"]:
            continue
        eidxs = [idx_by_eid[str(lg["exec_id"])] for lg in ev["resolved_legs"] if str(lg["exec_id"]) in idx_by_eid]
        for k in range(1, len(eidxs)):
            _union(eidxs[0], eidxs[k])
    for r in legacy_rules:
        ci = idx_by_eid.get(str(r.get("close_exec_id") or "").strip())
        oi = idx_by_eid.get(str(r.get("open_exec_id") or "").strip())
        if ci is not None and oi is not None:
            _union(oi, ci)

    spans: dict[int, list[int]] = {}
    for i in range(n):
        r = _find(i)
        if r not in spans:
            spans[r] = [i, i]
        else:
            if i < spans[r][0]:
                spans[r][0] = i
            if i > spans[r][1]:
                spans[r][1] = i
    raw_ivs = sorted(spans.values(), key=lambda x: (x[0], x[1]))
    merged: list[list[int]] = []
    for s, e in raw_ivs:
        if merged and s <= merged[-1][1]:
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])

    # 若后续段含期初缺口（unmatched_close_qty > 0），且紧邻前段同向平仓的券商 rpnl 与本地 FIFO 不符，合并为同一期初仓位段
    by_id = {str(f["exec_id"]): f for f in ordered}

    def _seg_gap_sides(s: int, e: int) -> set[str]:
        sides: set[str] = set()
        for i in range(s, e + 1):
            f = ordered[i]
            st = base_sim.get(str(f["exec_id"])) or {}
            if float(st.get("unmatched_close_qty") or 0.0) > EPS or _implicit_prehistory_gap_qty(f, st, by_id) > EPS:
                sides.add(str(f.get("side") or "").upper())
        return sides

    def _seg_has_rpnl_mismatch(s: int, e: int, sides: set[str]) -> bool:
        for i in range(s, e + 1):
            f = ordered[i]
            if str(f.get("side") or "").upper() not in sides:
                continue
            rpnl = f.get("realized_pnl")
            if rpnl is None:
                continue
            st = base_sim.get(str(f["exec_id"])) or {}
            if float(st.get("unmatched_close_qty") or 0.0) > EPS or float(st.get("close_qty") or 0.0) <= EPS:
                continue
            if abs(float(rpnl) - _base_local_net_native(f, st, by_id)) > 1e-2:
                return True
        return False

    final_segs: list[list[int]] = []
    for s, e in merged:
        gsides = _seg_gap_sides(s, e)
        while final_segs and gsides and _seg_has_rpnl_mismatch(final_segs[-1][0], final_segs[-1][1], gsides):
            s = final_segs.pop()[0]
            gsides |= _seg_gap_sides(s, e)
        final_segs.append([s, e])
    return [(s, e) for s, e in final_segs]


def _base_local_net_native(f: dict[str, Any], st: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> float:
    sp = sum(float(p.get("spread_pnl") or 0.0) for p in (st.get("close_pairings") or ()))
    oc = 0.0
    for p in st.get("close_pairings") or ():
        of = by_id.get(str(p.get("open_exec_id") or ""))
        if of is not None and float(of.get("qty") or 0.0) > EPS:
            oc += float(of.get("commission") or 0.0) * (float(p["qty"]) / float(of["qty"]))
    fq = float(f.get("qty") or 0.0)
    cc = float(f.get("commission") or 0.0) * (float(st.get("close_qty") or 0.0) / fq) if fq > EPS else 0.0
    return sp - oc - cc


def _implicit_prehistory_gap_qty(
    f: dict[str, Any],
    st: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
) -> float:
    """识别单笔跨仓平仓的隐式期初缺口（含后续零 realized_pnl 真开仓被误配为反手平仓的情形）。"""
    if float(st.get("unmatched_close_qty") or 0.0) > EPS:
        return 0.0
    rpnl = f.get("realized_pnl")
    if rpnl is None or abs(float(rpnl) - _base_local_net_native(f, st, by_id)) <= 1e-2:
        return 0.0
    imp = float(st.get("remaining_open_qty") or 0.0)
    for op in st.get("open_pairings") or ():
        cf = by_id.get(str(op.get("close_exec_id") or ""))
        if cf is not None and cf.get("realized_pnl") is not None and abs(float(cf["realized_pnl"])) <= EPS:
            imp += float(op.get("qty") or 0.0)
    return min(float(st.get("open_qty") or 0.0), imp) if imp > EPS else 0.0


def _build_virtual_prehistory_open(
    seg_fills: list[dict[str, Any]],
    base_sim: dict[str, dict[str, Any]],
    seg_id: int,
) -> dict[str, Any] | None:
    """对含单向期初缺口（含单笔跨越本地仓位的隐式期初平仓）的周期段反推精确隐含期初成本。"""
    by_id = {str(f["exec_id"]): f for f in seg_fills}
    gap_sld = 0.0
    gap_bot = 0.0
    last_gap_idx = -1
    for idx, f in enumerate(seg_fills):
        st = base_sim.get(str(f["exec_id"])) or {}
        ug = float(st.get("unmatched_close_qty") or 0.0)
        eff_ug = ug + _implicit_prehistory_gap_qty(f, st, by_id)
        if eff_ug > EPS:
            last_gap_idx = idx
            if str(f.get("side") or "").upper() == "SLD":
                gap_sld += eff_ug
            else:
                gap_bot += eff_ug
    if last_gap_idx < 0 or (gap_sld > EPS and gap_bot > EPS):
        return None
    gap_qty = gap_sld if gap_sld > EPS else gap_bot
    if gap_qty <= EPS:
        return None
    open_side = "BOT" if gap_sld > EPS else "SLD"
    close_side = "SLD" if gap_sld > EPS else "BOT"
    prefix = seg_fills[: last_gap_idx + 1]
    mult = float(prefix[0].get("multiplier") or 1.0) or 1.0
    sum_buy = 0.0
    sum_sell = 0.0
    sum_comm = 0.0
    sum_rpnl = 0.0
    for f in prefix:
        st = base_sim.get(str(f["exec_id"])) or {}
        q = float(f.get("qty") or 0.0)
        px = float(f.get("price") or 0.0)
        c = float(f.get("commission") or 0.0)
        side = str(f.get("side") or "").upper()
        if side == "BOT":
            sum_buy += q * px
        else:
            sum_sell += q * px
        sum_comm += c
        if side == close_side or float(st.get("close_qty") or 0.0) > EPS:
            if f.get("realized_pnl") is None:
                return None
            sum_rpnl += float(f["realized_pnl"])
    denom = gap_qty * mult
    if denom <= EPS:
        return None
    if open_side == "BOT":
        p_gap = ((sum_sell - sum_buy) * mult - sum_comm - sum_rpnl) / denom
    else:
        p_gap = ((sum_buy - sum_sell) * mult + sum_comm + sum_rpnl) / denom
    if not math.isfinite(p_gap) or p_gap <= EPS:
        return None
    f0 = prefix[0]
    return {
        "exec_id": f"__prehist_{seg_id}__",
        "account": f0.get("account") or "default",
        "symbol": f0["symbol"],
        "sec_type": f0.get("sec_type") or "STK",
        "con_id": f0.get("con_id") or 0,
        "contract_desc": f0.get("contract_desc") or f0["symbol"],
        "side": open_side,
        "side_zh": "买入" if open_side == "BOT" else "卖出",
        "qty": gap_qty,
        "price": p_gap,
        "realized_pnl": None,
        "commission": 0.0,
        "currency": f0.get("currency") or "USD",
        "multiplier": mult,
        "utc_date": "",
        "trade_date": "",
        "utc_time": "",
        "utc_ts": "0000-01-01T00:00:00+00:00",
        "perm_id": 0,
        "ib_order_id": 0,
        "order_key": f"__prehist_{seg_id}__",
        "order_id_label": "",
        "has_order_id": False,
        "exchange": "",
        "_close_side": close_side,
    }


def simulate_contract_with_manual_groups(
    ordered: list[dict[str, Any]],
    legacy_manual_rules: list[dict[str, Any]] | None,
    manual_groups_for_ck: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    """对单一 (account, contract_key) 按独立平仓周期隔离：仅对含人工匹配的周期扣除人工股数并重算剩余 FIFO。"""
    legacy = list(legacy_manual_rules or ())
    groups = list(manual_groups_for_ck or ())
    if not groups and not legacy:
        sim, _ = _simulate_contract(ordered, [], strict_manual=False)
        for v in sim.values():
            v["contract_has_manual"] = False
            v["contract_open_lots_changed"] = False
            v["manual_group_used_qty"] = 0.0
        return sim

    by_id = {str(f["exec_id"]): f for f in ordered}
    evaluated, _used_eff = resolve_effective_manual_groups(by_id, groups) if groups else ([], {})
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

    base_sim_unmodified, _ = _simulate_contract(ordered, [], strict_manual=False)
    if not active_group_applied and not legacy:
        for v in base_sim_unmodified.values():
            v["contract_has_manual"] = False
            v["contract_open_lots_changed"] = False
            v["manual_group_used_qty"] = 0.0
        return base_sim_unmodified

    segments = _partition_contract_components(ordered, base_sim_unmodified, evaluated, legacy)
    legacy_cids = {str(r.get("close_exec_id") or "").strip() for r in legacy if float(r.get("qty") or 0.0) > EPS}

    out: dict[str, dict[str, Any]] = {}
    for seg_idx, (s_i, e_i) in enumerate(segments):
        seg_fills = ordered[s_i : e_i + 1]
        seg_eids = {str(f["exec_id"]) for f in seg_fills}
        seg_has_manual = any(manual_used.get(eid, 0.0) > EPS or eid in legacy_cids for eid in seg_eids)

        if not seg_has_manual:
            for f in seg_fills:
                eid = str(f["exec_id"])
                bst = dict(base_sim_unmodified[eid])
                bst["contract_has_manual"] = False
                bst["manual_group_used_qty"] = 0.0
                bst["res_open_qty"] = float(bst.get("open_qty") or 0.0)
                bst["orig_unmatched_close_qty"] = float(bst.get("unmatched_close_qty") or 0.0)
                bst["orig_gap_rpnl_native"] = None
                bst["resolved_gap_rpnl_native"] = None
                out[eid] = bst
            continue

        orig_gap_by_eid: dict[str, float] = {}
        orig_gap_rpnl_by_eid: dict[str, float | None] = {}
        for f in seg_fills:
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

        virt_open = _build_virtual_prehistory_open(seg_fills, base_sim_unmodified, seg_idx) if active_group_applied else None
        virt_eid = str(virt_open["exec_id"]) if virt_open is not None else ""

        # 核查虚拟期初仓注入后该段基线是否可唯一自洽；若存在欠定/缺失 rpnl/双向缺口则标 unresolvable_prehistory 拒绝保存
        seg_unresolvable_gap = False
        if active_group_applied:
            aug_base_ordered = ([virt_open] if virt_open is not None else []) + seg_fills
            aug_base_sim, _ = _simulate_contract(aug_base_ordered, [], strict_manual=False)
            aug_by_id = {str(f["exec_id"]): f for f in aug_base_ordered}
            if virt_open is None and any(orig_gap_by_eid.get(eid, 0.0) > EPS for eid in seg_eids):
                seg_unresolvable_gap = True
            if not seg_unresolvable_gap:
                for f in seg_fills:
                    eid = str(f["exec_id"])
                    ast = aug_base_sim.get(eid) or {}
                    if float(ast.get("unmatched_close_qty") or 0.0) > EPS:
                        seg_unresolvable_gap = True
                        break
                    if float(ast.get("open_qty") or 0.0) > EPS and f.get("realized_pnl") is not None:
                        diff_a = abs(float(f["realized_pnl"]) - _base_local_net_native(f, ast, aug_by_id))
                        notional_a = float(f.get("qty") or 0.0) * float(f.get("price") or 0.0) * float(f.get("multiplier") or 1.0)
                        if diff_a > max(2.0, 0.002 * notional_a):
                            seg_unresolvable_gap = True
                            break
                        if diff_a > 1e-2:
                            for op in ast.get("open_pairings") or ():
                                cf = aug_by_id.get(str(op.get("close_exec_id") or ""))
                                if cf is not None and cf.get("realized_pnl") is None:
                                    seg_unresolvable_gap = True
                                    break
                            if seg_unresolvable_gap:
                                break

        residual_ordered: list[dict[str, Any]] = []
        if virt_open is not None:
            residual_ordered.append(virt_open)
        for f in seg_fills:
            eid = str(f["exec_id"])
            rq = rem_avail.get(eid, 0.0)
            if rq > EPS:
                fc = dict(f)
                fc["qty"] = rq
                if active_group_applied and (virt_open is not None or orig_gap_by_eid.get(eid, 0.0) <= EPS):
                    fc["realized_pnl"] = None
                residual_ordered.append(fc)

        seg_legacy = [r for r in legacy if str(r.get("close_exec_id") or "").strip() in seg_eids]
        res_sim, _ = _simulate_contract(residual_ordered, seg_legacy, strict_manual=False)
        virt_unclosed = bool(
            virt_eid and float((res_sim.get(virt_eid) or {}).get("remaining_open_qty") or 0.0) > EPS
        )
        seg_eff_manual = active_group_applied or any(bool(v.get("has_manual")) for v in res_sim.values())

        for f in seg_fills:
            eid = str(f["exec_id"])
            rs = res_sim.get(eid)
            mc_pairs = manual_close_pairs.get(eid, [])
            mo_pairs = manual_open_pairs.get(eid, [])
            raw_rc_pairs = list(rs.get("close_pairings") or ()) if rs else []
            rc_pairs: list[dict[str, Any]] = []
            virt_qty = 0.0
            virt_spread = 0.0
            for p in raw_rc_pairs:
                if virt_eid and str(p.get("open_exec_id") or "") == virt_eid:
                    virt_qty += float(p.get("qty") or 0.0)
                    virt_spread += float(p.get("spread_pnl") or 0.0)
                else:
                    rc_pairs.append(p)
            ro_pairs = list(rs.get("open_pairings") or ()) if rs else []
            all_c = mc_pairs + rc_pairs
            all_o = mo_pairs + ro_pairs
            open_qty = (float(rs["open_qty"]) if rs else 0.0) + manual_open_q.get(eid, 0.0)
            close_qty = (float(rs["close_qty"]) if rs else 0.0) + manual_close_q.get(eid, 0.0)
            rem_open = float(rs["remaining_open_qty"]) if rs else 0.0
            unmatched = (float(rs["unmatched_close_qty"]) if rs else 0.0) + virt_qty
            fq = float(f.get("qty") or 0.0)
            resolved_gap_rpnl: float | None = None
            if virt_qty > EPS:
                virt_close_comm = float(f.get("commission") or 0.0) * (virt_qty / fq) if fq > EPS else 0.0
                resolved_gap_rpnl = virt_spread - virt_close_comm
            spread_total = sum(float(p["spread_pnl"]) for p in all_c) if all_c else None
            if close_qty > EPS and open_qty > EPS:
                role = "split"
            elif close_qty > EPS:
                role = "close"
            else:
                role = "open"
            unresolvable_pre = bool(virt_unclosed or seg_unresolvable_gap)
            needs_rev = bool((rs and rs.get("needs_review")) or virt_qty > EPS or unresolvable_pre)
            rev_reason = (
                "人工匹配占用缺期初开仓平仓单导致期初持仓成本无法可靠核算，请解除后重配"
                if unresolvable_pre
                else (
                    str(rs["review_reason"])
                    if (rs and rs.get("review_reason"))
                    else (f"缺少期初持仓开仓记录（缺口 {unmatched:g}）" if virt_qty > EPS else "")
                )
            )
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
                "qty": fq,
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
                "resolved_gap_rpnl_native": resolved_gap_rpnl,
                "unclosed_virtual_prehistory": virt_unclosed,
                "unresolvable_prehistory": unresolvable_pre,
                "needs_review": needs_rev,
                "review_reason": rev_reason,
                "has_manual": bool((rs and rs.get("has_manual")) or manual_used.get(eid, 0.0) > EPS),
                "contract_has_manual": seg_eff_manual,
                "manual_group_used_qty": manual_used.get(eid, 0.0),
                "spread_pnl_total": spread_total,
                "close_pairings": all_c,
                "open_pairings": all_o,
                "candidates": [c for c in (rs.get("candidates") or ()) if not str(c.get("open_exec_id") or "").startswith("__prehist_")] if rs else [],
            }

    base_open_sig = {
        eid: round(float(st.get("remaining_open_qty") or 0.0), 8)
        for eid, st in base_sim_unmodified.items()
        if float(st.get("remaining_open_qty") or 0.0) > EPS
    }
    after_open_sig = {
        eid: round(float(st.get("remaining_open_qty") or 0.0), 8)
        for eid, st in out.items()
        if float(st.get("remaining_open_qty") or 0.0) > EPS
    }
    open_lots_changed = base_open_sig != after_open_sig
    for st in out.values():
        st["contract_open_lots_changed"] = open_lots_changed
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
        resolved_gap_rpnl = pinfo.get("resolved_gap_rpnl_native")
        if use_recalc:
            net_pnl_usd = spread_usd_sum - open_comm_alloc - close_comm
            comm_display = close_comm + open_comm_alloc
        elif contract_has_manual and unmatched_close > EPS and resolved_gap_rpnl is not None:
            matched_close_comm = close_comm * (matched_qty / leg_qty) if leg_qty > EPS else 0.0
            net_pnl_usd = (spread_usd_sum - open_comm_alloc - matched_close_comm) + float(resolved_gap_rpnl) * fx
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

    order_groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for ef in enriched:
        if sym and str(ef["symbol"]).upper() != sym:
            continue
        td = str(ef.get("trade_date") or "")
        if s_iso and td and td < s_iso:
            continue
        if e_iso and td and td > e_iso:
            continue
        order_groups[(td, ef["order_key"], ef["side"], ef["contract_key"], ef["trader_id"])].append(ef)

    candidates: list[dict[str, Any]] = []
    for (td, okey, side, ck, tid_g), items in order_groups.items():
        items_s = sorted(items, key=lambda x: (x["utc_ts"], x["exec_id"]))
        first, last = items_s[0], items_s[-1]
        tot_qty = sum(float(x["qty"]) for x in items_s)
        avg_px = sum(float(x["qty"]) * float(x["price"]) for x in items_s) / tot_qty if tot_qty > EPS else float(first["price"])
        comm_sum = sum(float(x["comm_usd"]) for x in items_s)
        execs_out = []
        used_sum = 0.0
        avail_manual = False
        for x in items_s:
            eid = x["exec_id"]
            xq = float(x["qty"])
            uq = min(xq, used_groups.get(eid, 0.0) + used_legacy.get(eid, 0.0))
            aq = max(0.0, xq - uq)
            used_sum += uq
            if aq > EPS and bool(x.get("is_manual_trader")):
                avail_manual = True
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
                "order_key": f"{td}|{okey}|{tid_g}",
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
                "trader_id": tid_g,
                "trader_name": names.get(tid_g, tid_g),
                "is_manual_trader": avail_manual,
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
