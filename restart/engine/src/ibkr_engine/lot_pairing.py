"""买卖配对核心引擎（全历史跨日 FIFO 自动配对 + 原子防冲突全局手动改配）。

核心口径：
1. 同一账户、同一合约内按实际成交先后（UTC 时间 + exec_id）配对。
   股票按 (STK, symbol, currency) 隔离；期权及其他合约按 (sec_type, con_id 或 contract_desc, currency) 隔离。
2. 支持先买后卖（多头）、先卖后买回（空头），以及单笔成交由平仓转为反向开仓的数量拆分。
3. 多头配对价差盈亏（未计费用）= (卖价 - 买价) × 配对数量 × 合约乘数；
   空头配对价差盈亏（未计费用）= (开仓卖价 - 买回价) × 配对数量 × 合约乘数。
   该值仅供复盘，与券商已实现盈亏分列展示，绝不改变券商已实现盈亏。
4. 缺少期初持仓开仓记录或无法确认先后时，标注「待核对」并保留已知数量与缺口。
5. 手动改配在系统内全局共享：保存前做全历史原子防冲突校验（禁止超量、跨账户、跨合约、匹配更晚开仓，
   以及导致任何其他平仓新增缺口）；保存后优先保留手动分配，其余数量继续按 FIFO 配对。
"""

from __future__ import annotations

import re
from collections import defaultdict
from itertools import groupby
from typing import Any

EPS = 1e-9


_OPTION_CODE_RE = re.compile(r"([A-Z][A-Z.]{0,5})\d?\s*\d{6}[CP]\d{8}")


def option_root(symbol: str) -> str:
    """期权长代码里的股票代码：「AAPL  261218C00200000」→「AAPL」；不是长代码返回空。"""
    m = _OPTION_CODE_RE.fullmatch(str(symbol or "").strip().upper())
    return m.group(1) if m else ""


def option_under_stock(sec_type: str, symbol: str, contract_desc: str, underlying: str = "") -> tuple[str, str]:
    """报表里期权的代码是合约长代码：换成它的股票代码，长代码留在合约说明里，合约标识不变。"""
    stock = (underlying or option_root(symbol)) if sec_type == "OPT" else ""
    return (stock, contract_desc or symbol) if stock and stock != symbol else (symbol, contract_desc)


def contract_key_for_fill(fill: dict[str, Any]) -> str:
    sec_type = str(fill.get("sec_type") or "STK").strip().upper() or "STK"
    symbol = str(fill.get("symbol") or "").strip().upper()
    ccy = str(fill.get("currency") or "USD").strip().upper() or "USD"
    con_id = int(fill.get("con_id") or 0)
    desc = str(fill.get("contract_desc") or symbol).strip()
    if sec_type == "STK":
        return f"STK:{symbol}:{ccy}"
    if con_id > 0:
        return f"{sec_type}:conid:{con_id}"
    return f"{sec_type}:desc:{desc}:{ccy}"


def _calc_spread_pnl(open_fill: dict[str, Any], close_fill: dict[str, Any], qty: float) -> float:
    mult = float(close_fill.get("multiplier") or open_fill.get("multiplier") or 1.0)
    if open_fill["side"] == "BOT":
        return (float(close_fill["price"]) - float(open_fill["price"])) * qty * mult
    return (float(open_fill["price"]) - float(close_fill["price"])) * qty * mult


def order_contract_fills(fills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按时间排序；同一秒且同方向的成交按「平仓 → 平仓兼反手 → 开仓」排列。

    券商时间只到秒，exec_id 不代表成交先后。若开仓片段排在平仓片段前，仓位会提前归零，
    后面带已实现盈亏的片段会被误判为期初平仓，使此后仓位永久偏移。同秒有买有卖时保持 exec_id 顺序。
    """
    ordered = sorted(fills, key=lambda x: (str(x.get("utc_ts") or "9999-99-99"), str(x.get("exec_id") or "")))
    out: list[dict[str, Any]] = []
    pos = 0.0
    for ts, grp in groupby(ordered, key=lambda x: str(x.get("utc_ts") or "")):
        items = list(grp)
        sides = {str(x.get("side") or "").upper() for x in items}
        if ts and len(items) > 1 and len(sides) == 1:
            closers = [x for x in items if abs(float(x.get("realized_pnl") or 0.0)) > EPS]
            openers = [x for x in items if abs(float(x.get("realized_pnl") or 0.0)) <= EPS]
            avail = max(0.0, -pos if sides == {"BOT"} else pos)
            excess = sum(float(x.get("qty") or 0.0) for x in closers) - avail
            if avail > EPS and excess > EPS:
                # 平仓片段合计超过持仓：超出部分是其中一笔反手开仓，取装得下超出量的最大一笔放最后
                flip = max(closers, key=lambda x: float(x.get("qty") or 0.0))
                if float(flip.get("qty") or 0.0) > excess + EPS:
                    closers = [x for x in closers if x is not flip] + [flip]
            items = closers + openers
        for x in items:
            q = float(x.get("qty") or 0.0)
            pos += q if str(x.get("side") or "").upper() == "BOT" else -q
        out.extend(items)
    return out


def _leg_prices(st: dict[str, Any]) -> dict[str, float]:
    """反手那笔成交后来拆过股：平掉的是拆股前的价，新开的是拆股后的价。别的成交只有一个价，返回空的。"""
    f, factor = st["fill"], float(st["fill"].get("split_factor") or 1.0)
    if abs(factor - 1.0) < 1e-9 or st["close_qty"] <= EPS or st["open_qty"] <= EPS:
        return {}
    raw = float(f["price"]) * factor
    return {"close_leg_price": raw, "open_leg_price": raw * (float(f["qty"]) / factor - st["close_qty"]) / st["open_qty"]}


def _classify_contract_fills(ordered: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """计算同一合约流中每笔成交的开仓数量与平仓数量（支持多空与反向开仓拆分）。"""
    net_pos = 0.0  # >0 表示多头持仓，<0 表示空头持仓
    states: list[dict[str, Any]] = []
    for idx, f in enumerate(ordered):
        qty = float(f.get("qty") or 0.0)
        side = str(f.get("side") or "").upper()
        rpnl = f.get("realized_pnl")
        has_nonzero_rpnl = rpnl is not None and abs(float(rpnl)) > EPS
        missing_ts = not str(f.get("utc_ts") or "").strip()

        open_qty = 0.0
        close_qty = 0.0
        if side == "BOT":
            if net_pos < -EPS:
                avail_short = -net_pos
                if qty <= avail_short + EPS:
                    close_qty = qty
                    net_pos += qty
                    if abs(net_pos) <= EPS:
                        net_pos = 0.0
                else:
                    close_qty = avail_short
                    open_qty = qty - avail_short
                    net_pos = open_qty
            elif abs(net_pos) <= EPS and has_nonzero_rpnl:
                # 无历史空头持仓但券商回报非零已实现盈亏 → 期初空头平仓（缺开仓记录）
                close_qty = qty
                open_qty = 0.0
            else:
                open_qty = qty
                net_pos += qty
        elif side == "SLD":
            if net_pos > EPS:
                avail_long = net_pos
                if qty <= avail_long + EPS:
                    close_qty = qty
                    net_pos -= qty
                    if abs(net_pos) <= EPS:
                        net_pos = 0.0
                else:
                    close_qty = avail_long
                    open_qty = qty - avail_long
                    net_pos = -open_qty
            elif abs(net_pos) <= EPS and has_nonzero_rpnl:
                # 无历史多头持仓但券商回报非零已实现盈亏 → 期初多头平仓（缺开仓记录）
                close_qty = qty
                open_qty = 0.0
            else:
                open_qty = qty
                net_pos -= qty
        else:
            open_qty = qty

        states.append(
            {
                "idx": idx,
                "fill": f,
                "exec_id": f["exec_id"],
                "side": side,
                "open_qty": open_qty,
                "close_qty": close_qty,
                "missing_ts": missing_ts,
            }
        )
    return states


def _simulate_contract(
    ordered: list[dict[str, Any]],
    manual_rules: list[dict[str, Any]],
    *,
    strict_manual: bool = False,
    with_candidates: bool = True,
) -> tuple[dict[str, dict[str, Any]], str | None]:
    """对单一 (account, contract_key) 执行「手动优先 + 其余 FIFO」全历史模拟。候选开仓只有改配弹窗用，成交多时很慢，报告不要它。"""
    states = _classify_contract_fills(ordered)
    by_id = {st["exec_id"]: st for st in states}

    rem_open: dict[str, float] = {st["exec_id"]: st["open_qty"] for st in states}
    rem_close: dict[str, float] = {st["exec_id"]: st["close_qty"] for st in states}
    manual_used_on_open: dict[str, float] = defaultdict(float)

    close_pairings: dict[str, list[dict[str, Any]]] = defaultdict(list)
    open_pairings: dict[str, list[dict[str, Any]]] = defaultdict(list)
    has_manual_close: set[str] = set()

    def _record_pair(open_st: dict[str, Any], close_st: dict[str, Any], qty: float, mode: str) -> None:
        of, cf = open_st["fill"], close_st["fill"]
        if legs := _leg_prices(open_st):
            of = dict(of, price=legs["open_leg_price"])
        if legs := _leg_prices(close_st):
            cf = dict(cf, price=legs["close_leg_price"])
        spread = _calc_spread_pnl(of, cf, qty)
        direction = "long" if of["side"] == "BOT" else "short"
        item = {
            "open_exec_id": of["exec_id"],
            "close_exec_id": cf["exec_id"],
            "open_date": of["utc_date"],
            "open_time": of["utc_time"],
            "open_price": float(of["price"]),
            "close_date": cf["utc_date"],
            "close_time": cf["utc_time"],
            "close_price": float(cf["price"]),
            "qty": qty,
            "spread_pnl": spread,
            "currency": cf["currency"],
            "multiplier": float(cf.get("multiplier") or 1.0),
            "mode": mode,
            "mode_zh": "手动" if mode == "manual" else "自动",
            "direction": direction,
            "contract_desc": cf.get("contract_desc") or cf["symbol"],
        }
        close_pairings[cf["exec_id"]].append(item)
        open_pairings[of["exec_id"]].append(item)

    # 1. 优先保留手动分配
    for rule in manual_rules:
        cid = str(rule.get("close_exec_id") or "").strip()
        oid = str(rule.get("open_exec_id") or "").strip()
        qty = float(rule.get("qty") or 0.0)
        if qty <= EPS:
            continue
        cst = by_id.get(cid)
        ost = by_id.get(oid)
        if cst is None or ost is None:
            if strict_manual:
                return {}, "禁止跨账户或跨合约配对"
            continue
        if ost["side"] == cst["side"]:
            if strict_manual:
                return {}, "开仓与平仓方向必须相反"
            continue
        if ost["open_qty"] <= EPS:
            if strict_manual:
                return {}, "所选成交没有可用的开仓数量"
            continue
        if cst["close_qty"] <= EPS:
            if strict_manual:
                return {}, "该笔成交没有可配对的平仓数量"
            continue
        # 禁止匹配更晚的开仓
        o_ts = str(ost["fill"].get("utc_ts") or "")
        c_ts = str(cst["fill"].get("utc_ts") or "")
        if ost["idx"] >= cst["idx"] or (o_ts and c_ts and o_ts > c_ts):
            if strict_manual:
                return {}, "禁止匹配更晚的开仓成交"
            continue
        if qty > rem_close[cid] + EPS:
            if strict_manual:
                return {}, "分配数量超出该笔平仓可配对数量"
            continue
        if qty > rem_open[oid] + EPS:
            if strict_manual:
                return {}, "超出该开仓成交的可用数量"
            continue
        rem_open[oid] = max(0.0, rem_open[oid] - qty)
        rem_close[cid] = max(0.0, rem_close[cid] - qty)
        manual_used_on_open[oid] += qty
        has_manual_close.add(cid)
        _record_pair(ost, cst, qty, "manual")

    # 2. 其余数量继续按时间顺序 FIFO 配对
    avail_opens: list[dict[str, Any]] = []
    unmatched_close: dict[str, float] = {}
    for st in states:
        eid = st["exec_id"]
        need = rem_close[eid]
        if need > EPS:
            for ost in avail_opens:
                if need <= EPS:
                    break
                if ost["side"] == st["side"]:
                    continue
                oid = ost["exec_id"]
                avail = rem_open[oid]
                if avail <= EPS:
                    continue
                take = min(need, avail)
                rem_open[oid] = max(0.0, avail - take)
                need = max(0.0, need - take)
                _record_pair(ost, st, take, "auto")
            rem_close[eid] = need
            if need > EPS:
                unmatched_close[eid] = need
        if st["open_qty"] > EPS:
            avail_opens.append(st)

    # 3. 汇总每笔成交的配对结果与候选开仓列表
    out: dict[str, dict[str, Any]] = {}
    for st in states:
        eid = st["exec_id"]
        f = st["fill"]
        c_pairs = close_pairings.get(eid, [])
        o_pairs = open_pairings.get(eid, [])
        # 配对按手动优先、时间顺序排列
        c_pairs_sorted = sorted(c_pairs, key=lambda p: (0 if p["mode"] == "manual" else 1, p["open_date"], p["open_time"], p["open_exec_id"]))
        o_pairs_sorted = sorted(o_pairs, key=lambda p: (p["close_date"], p["close_time"], p["close_exec_id"]))

        unmatched = unmatched_close.get(eid, 0.0)
        needs_review = bool(unmatched > EPS or st["missing_ts"])
        if st["missing_ts"]:
            review_reason = "缺少成交时间，无法确认先后"
        elif unmatched > EPS:
            review_reason = f"缺少期初持仓开仓记录（缺口 {unmatched:g}）"
        else:
            review_reason = ""

        spread_total = sum(float(p["spread_pnl"]) for p in c_pairs_sorted) if c_pairs_sorted else None
        if st["close_qty"] > EPS and st["open_qty"] > EPS:
            role = "split"
        elif st["close_qty"] > EPS:
            role = "close"
        else:
            role = "open"

        # 构造平仓候选开仓列表（允许跨筛选区间查看更早开仓）
        candidates: list[dict[str, Any]] = []
        if with_candidates and st["close_qty"] > EPS:
            manual_map_this = {p["open_exec_id"]: float(p["qty"]) for p in c_pairs_sorted if p["mode"] == "manual"}
            all_map_this: dict[str, float] = defaultdict(float)
            for p in c_pairs_sorted:
                all_map_this[p["open_exec_id"]] += float(p["qty"])
            c_ts = str(f.get("utc_ts") or "")
            for ost in states:
                if ost["idx"] >= st["idx"]:
                    break
                if ost["side"] == st["side"] or ost["open_qty"] <= EPS:
                    continue
                of = ost["fill"]
                o_ts = str(of.get("utc_ts") or "")
                if o_ts and c_ts and o_ts > c_ts:
                    continue
                oid = ost["exec_id"]
                used_other_manual = max(0.0, manual_used_on_open.get(oid, 0.0) - manual_map_this.get(oid, 0.0))
                max_assign = min(st["close_qty"], max(0.0, ost["open_qty"] - used_other_manual))
                candidates.append(
                    {
                        "open_exec_id": oid,
                        "utc_date": of["utc_date"],
                        "utc_time": of["utc_time"],
                        "side": of["side"],
                        "side_zh": of["side_zh"],
                        "price": float(of["price"]),
                        "currency": of["currency"],
                        "open_qty": ost["open_qty"],
                        "current_assigned_qty": all_map_this.get(oid, 0.0),
                        "current_manual_qty": manual_map_this.get(oid, 0.0),
                        "current_remaining_qty": rem_open[oid],
                        "max_assignable_qty": max_assign,
                    }
                )

        out[eid] = {
            "exec_id": eid,
            "account_key": f["account"],
            "contract_key": contract_key_for_fill(f),
            "symbol": f["symbol"],
            "contract_desc": f["contract_desc"],
            "side": f["side"],
            "side_zh": f["side_zh"],
            "utc_date": f["utc_date"],
            "utc_time": f["utc_time"],
            "price": float(f["price"]),
            "qty": float(f["qty"]),
            "currency": f["currency"],
            "multiplier": float(f.get("multiplier") or 1.0),
            "realized_pnl": f.get("realized_pnl"),
            "role": role,
            "open_qty": st["open_qty"],
            "close_qty": st["close_qty"],
            "remaining_open_qty": rem_open[eid],
            "unmatched_close_qty": unmatched,
            "needs_review": needs_review,
            "review_reason": review_reason,
            "has_manual": eid in has_manual_close,
            "spread_pnl_total": spread_total,
            "close_pairings": c_pairs_sorted,
            "open_pairings": o_pairs_sorted,
            "candidates": candidates,
            **_leg_prices(st),
        }

    return out, None


def compute_lot_pairings(
    fills: list[dict[str, Any]],
    manual_rules: list[dict[str, Any]] | None = None,
    manual_match_groups: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """对全量历史成交按 (account, contract_key) 分组计算买卖配对（支持人工匹配组先扣除再跑剩余 FIFO）。"""
    from ibkr_engine.manual_matching import group_manual_matches_by_ack, simulate_contract_with_manual_groups

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_id: dict[str, dict[str, Any]] = {}
    for f in fills:
        acct = str(f.get("account") or "default")
        ckey = contract_key_for_fill(f)
        grouped[(acct, ckey)].append(f)
        by_id[str(f["exec_id"])] = f

    rules_by_group: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    fill_group: dict[str, tuple[str, str]] = {}
    for key, items in grouped.items():
        for it in items:
            fill_group[it["exec_id"]] = key
    for r in manual_rules or []:
        cid = str(r.get("close_exec_id") or "").strip()
        grp = fill_group.get(cid)
        if grp is not None:
            rules_by_group[grp].append(r)

    mm_by_group = group_manual_matches_by_ack(by_id, manual_match_groups)

    result: dict[str, dict[str, Any]] = {}
    for key, items in grouped.items():
        ordered = order_contract_fills(items)
        sim = simulate_contract_with_manual_groups(
            ordered, rules_by_group.get(key, []), mm_by_group.get(key, [])
        )
        result.update(sim)
    return result


def validate_and_preview_manual_pairing(
    *,
    fills: list[dict[str, Any]],
    existing_manual_rules: list[dict[str, Any]],
    close_exec_id: str,
    proposed_allocations: list[dict[str, Any]],
    existing_manual_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """全历史原子防冲突校验与改配前后预览（绝不修改数据库）。"""
    cid = str(close_exec_id or "").strip()
    fill_map = {f["exec_id"]: f for f in fills}
    target = fill_map.get(cid)
    if target is None:
        return {"ok": False, "error": "未找到对应的平仓成交记录"}

    group_used: dict[str, float] = {}
    if existing_manual_groups:
        from ibkr_engine.manual_matching import resolve_effective_manual_groups

        _eval_g, group_used = resolve_effective_manual_groups(fill_map, existing_manual_groups)
    if group_used:
        deducted_fills: list[dict[str, Any]] = []
        for f in fills:
            eid = str(f["exec_id"])
            rem = max(0.0, float(f.get("qty") or 0.0) - group_used.get(eid, 0.0))
            if rem > EPS:
                fc = dict(f)
                fc["qty"] = rem
                deducted_fills.append(fc)
        fills = deducted_fills
        fill_map = {f["exec_id"]: f for f in fills}
        target = fill_map.get(cid)
        if target is None:
            return {"ok": False, "error": "该笔成交已全量分配至人工匹配组，请先解除后再改配"}

    acct = str(target.get("account") or "default")
    ckey = contract_key_for_fill(target)

    # 校验并合并传入的分配项
    cleaned_map: dict[str, float] = {}
    for raw in proposed_allocations or []:
        oid = str(raw.get("open_exec_id") or "").strip()
        try:
            q = float(raw.get("qty") or 0.0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "配对数量格式无效"}
        if q != q or q < -EPS:
            return {"ok": False, "error": "配对数量不能为负数"}
        if q <= EPS:
            continue
        if not oid:
            return {"ok": False, "error": "开仓成交标识不能为空"}
        ofill = fill_map.get(oid)
        if ofill is None:
            return {"ok": False, "error": f"未找到开仓成交：{oid}"}
        if str(ofill.get("account") or "default") != acct or contract_key_for_fill(ofill) != ckey:
            return {"ok": False, "error": "禁止跨账户或跨合约配对"}
        cleaned_map[oid] = cleaned_map.get(oid, 0.0) + q

    cleaned = [{"open_exec_id": oid, "qty": q} for oid, q in cleaned_map.items()]

    # 提取同账户同合约的全部成交（按时间排序）
    contract_fills = [
        f
        for f in fills
        if str(f.get("account") or "default") == acct and contract_key_for_fill(f) == ckey
    ]
    ordered = order_contract_fills(contract_fills)
    contract_eids = {f["exec_id"] for f in ordered}

    existing_for_contract = [
        r for r in (existing_manual_rules or []) if str(r.get("close_exec_id") or "").strip() in contract_eids
    ]
    before_sim, _ = _simulate_contract(ordered, existing_for_contract, strict_manual=False)
    before_close = before_sim.get(cid)
    if before_close is None or before_close["close_qty"] <= EPS:
        return {"ok": False, "error": "该笔成交不是平仓成交，无法手动改配"}

    # 构造新规则集：替换 cid 的手动分配，保留该合约其他平仓的手动分配
    proposed_rules = [
        r for r in existing_for_contract if str(r.get("close_exec_id") or "").strip() != cid
    ] + [
        {
            "account_key": acct,
            "contract_key": ckey,
            "close_exec_id": cid,
            "open_exec_id": item["open_exec_id"],
            "qty": item["qty"],
        }
        for item in cleaned
    ]

    after_sim, err = _simulate_contract(ordered, proposed_rules, strict_manual=True)
    if err:
        return {"ok": False, "error": err}

    # 原子防冲突校验：不得导致任何平仓成交（含更早自动平仓）新增或扩大缺口
    for eid, after_st in after_sim.items():
        before_gap = float(before_sim[eid]["unmatched_close_qty"])
        after_gap = float(after_st["unmatched_close_qty"])
        if after_gap > before_gap + EPS:
            return {
                "ok": False,
                "error": "该改配会导致其他平仓成交缺少可用开仓数量，已拒绝保存并保留原配对",
            }

    after_close = after_sim[cid]
    # 整理涉及开仓成交的改配前后剩余数量对比
    candidate_ids = [c["open_exec_id"] for c in after_close["candidates"]]
    lot_changes = []
    for oid in candidate_ids:
        lot_changes.append(
            {
                "open_exec_id": oid,
                "utc_date": before_sim[oid]["utc_date"],
                "price": before_sim[oid]["price"],
                "open_qty": before_sim[oid]["open_qty"],
                "before_remaining_qty": before_sim[oid]["remaining_open_qty"],
                "after_remaining_qty": after_sim[oid]["remaining_open_qty"],
            }
        )

    return {
        "ok": True,
        "account_key": acct,
        "contract_key": ckey,
        "close_exec_id": cid,
        "allocations": cleaned,
        "before": {
            "spread_pnl_total": before_close["spread_pnl_total"],
            "unmatched_close_qty": before_close["unmatched_close_qty"],
            "has_manual": before_close["has_manual"],
            "close_pairings": before_close["close_pairings"],
        },
        "after": {
            "spread_pnl_total": after_close["spread_pnl_total"],
            "unmatched_close_qty": after_close["unmatched_close_qty"],
            "has_manual": after_close["has_manual"],
            "close_pairings": after_close["close_pairings"],
        },
        "lot_changes": lot_changes,
        "currency": target["currency"],
        "realized_pnl": target.get("realized_pnl"),
    }
