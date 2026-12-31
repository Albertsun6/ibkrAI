"""ADR-0016：TWS 手动单（clientId=0）单笔受控绑定改价的一次性令牌与参数校验模块。

本模块仅负责令牌签发、价格量化校验与并发锁调度，严禁出现任何底层报单或绑定调用。
"""

from __future__ import annotations

import math
import secrets
import threading
import time
from typing import Any

from ibkr_engine.order_ticket import clean_symbol
from ibkr_engine.trading.locks import _contract_lock
from ibkr_engine.trading.order_checks import (
    book_orders_strict,
    check_amend_qty_eligibility,
    gap_lost,
    patch_broker_open_order_after_amend,
    quantize_order_price,
    validate_amend_total_qty,
)

AMENDABLE_MANUAL_TYPES = frozenset({"LMT", "STP LMT", "STP", "LIT", "MIT", "LOC"})
_MANUAL_AMEND_TOKENS: dict[str, dict[str, Any]] = {}
_MANUAL_AMEND_LOCK = threading.Lock()
_TOKEN_TTL_SEC = 90.0


def _parse_pos_float(raw: Any) -> float | None:
    if raw in (None, ""):
        return None
    try:
        v = float(raw)
        return v if math.isfinite(v) and v > 0 else None
    except (TypeError, ValueError):
        return None


def _validate_and_quantize(
    *,
    order_type: str,
    side: str,
    sec_type: str,
    limit_price: Any,
    stop_price: Any,
) -> tuple[float | None, float | None, str]:
    otype = str(order_type or "LMT").strip().upper()
    if otype not in AMENDABLE_MANUAL_TYPES:
        return None, None, f"{otype} 委托不支持改价，请撤单重下"
    lmt_raw = _parse_pos_float(limit_price)
    stp_raw = _parse_pos_float(stop_price)
    need_lmt = otype in {"LMT", "STP LMT", "LIT", "LOC"}
    need_stp = otype in {"STP LMT", "STP", "LIT", "MIT"}
    if need_lmt and lmt_raw is None:
        return None, None, "新限价必须大于 0"
    if need_stp and stp_raw is None:
        return None, None, "新触发价必须大于 0"

    q_lmt: float | None = None
    q_stp: float | None = None
    if need_lmt and lmt_raw is not None:
        q_lmt, err = quantize_order_price(lmt_raw, sec_type=sec_type, min_tick=0.01, penny_pilot=True)
        if err or q_lmt is None:
            return None, None, err or "新限价无效"
    if need_stp and stp_raw is not None:
        q_stp, err = quantize_order_price(stp_raw, sec_type=sec_type, min_tick=0.01, penny_pilot=True)
        if err or q_stp is None:
            return None, None, err or "新触发价无效"
    if otype == "STP LMT" and q_lmt is not None and q_stp is not None:
        if lost := gap_lost(lmt_raw, stp_raw, q_lmt, q_stp):
            return None, None, lost
        side_up = str(side or "").strip().upper()
        if side_up == "BUY" and q_lmt < q_stp:
            return None, None, f"买入止损限价（{q_lmt:g}）必须大于或等于触发价（{q_stp:g}）"
        if side_up == "SELL" and q_lmt > q_stp:
            return None, None, f"卖出止损限价（{q_lmt:g}）必须低于或等于触发价（{q_stp:g}）"
    return q_lmt, q_stp, ""


def issue_manual_amend_token(
    rt: Any,
    perm_id: int,
    *,
    limit_price: Any = None,
    stop_price: Any = None,
    qty: Any = None,
    actor: str = "panel",
) -> tuple[str, str]:
    """为单笔 TWS 手动单（clientId=0）签发 90 秒一次性改单令牌（价格 + 独立单数量）。"""
    pid = int(perm_id or 0)
    if pid <= 0:
        return "", "缺少有效的挂单 permId"
    from ibkr_engine.trading.reconcile import has_pending_manual_op

    if has_pending_manual_op(rt.store, pid):
        return "", "该 TWS 手动单存在未决改单回执待与网关对账，暂禁止重复改单"
    orders, book_err = book_orders_strict(rt.broker)
    if orders is None:
        return "", book_err or "读取实时活动挂单失败，无法签发改单令牌"
    matches = [o for o in orders if int(getattr(o, "perm_id", 0) or 0) == pid]
    if len(matches) > 1:
        return "", f"匹配到多笔重复 permId={pid} 挂单，拒绝签发改单令牌"
    target = matches[0] if matches else None
    if target is None:
        return "", "未在活动挂单中找到该 TWS 委托"
    cid = int(getattr(target, "client_id", 0) or 0)
    if cid != 0:
        return "", f"该挂单归属 clientId={cid}，仅支持 TWS 手动单（clientId=0）受控绑定改单"
    con_id = int(getattr(target, "con_id", 0) or 0)
    if con_id <= 0:
        return "", "该 TWS 手动单缺少有效合约 conId，拒绝签发绑定改单令牌"
    otype = str(getattr(target, "order_type", "LMT") or "LMT").strip().upper()
    side = str(getattr(target, "side", "") or "").strip().upper()
    sec_type = str(getattr(target, "sec_type", "STK") or "STK").strip().upper()
    orig_qty = float(getattr(target, "qty", 0) or 0)
    orig_filled = max(0.0, float(getattr(target, "filled", 0) or 0))
    orig_limit_price = _parse_pos_float(getattr(target, "limit_price", None))
    orig_stop_price = _parse_pos_float(
        getattr(target, "aux_price", None) if getattr(target, "aux_price", None) is not None else getattr(target, "stop_price", None)
    )
    can_qty, qty_block = check_amend_qty_eligibility(live_order=target, all_open_orders=orders)
    q_qty, q_err = validate_amend_total_qty(qty, orig_qty=orig_qty, filled_qty=orig_filled, can_amend_qty=can_qty, block_reason=qty_block)
    if q_err:
        return "", q_err
    q_lmt, q_stp, err = _validate_and_quantize(
        order_type=otype, side=side, sec_type=sec_type, limit_price=limit_price, stop_price=stop_price
    )
    if err:
        return "", err
    now_m = time.monotonic()
    tok = secrets.token_urlsafe(24)
    with _MANUAL_AMEND_LOCK:
        for k in [k for k, v in _MANUAL_AMEND_TOKENS.items() if now_m > float(v["exp"])]:
            _MANUAL_AMEND_TOKENS.pop(k, None)
        _MANUAL_AMEND_TOKENS[tok] = {
            "perm_id": pid,
            "ib_order_id": int(getattr(target, "ib_order_id", 0) or 0),
            "con_id": int(getattr(target, "con_id", 0) or 0),
            "symbol": clean_symbol(getattr(target, "symbol", "") or ""),
            "sec_type": sec_type,
            "order_type": otype,
            "side": side,
            "orig_qty": orig_qty,
            "orig_filled": orig_filled,
            "orig_limit_price": orig_limit_price,
            "orig_stop_price": orig_stop_price,
            "orig_parent_id": int(getattr(target, "parent_id", 0) or getattr(target, "parentId", 0) or 0),
            "orig_oca_group": str(getattr(target, "oca_group", "") or "").strip(),
            "orig_oca_type": int(getattr(target, "oca_type", 0) or getattr(target, "ocaType", 0) or 0),
            "orig_tif": str(getattr(target, "tif", "") or "").strip().upper(),
            "orig_outside_rth": bool(getattr(target, "outside_rth", False)),
            "orig_include_early": bool(getattr(target, "include_early", False)),
            "qty": q_qty,
            "limit_price": q_lmt,
            "stop_price": q_stp,
            "actor": actor or "panel",
            "exp": now_m + _TOKEN_TTL_SEC,
        }
    return tok, ""


def confirm_manual_order_amend(
    rt: Any,
    perm_id: int,
    *,
    token: str,
    limit_price: Any = None,
    stop_price: Any = None,
    qty: Any = None,
    actor: str = "panel",
) -> dict[str, Any]:
    """消费一次性改单令牌并经 trading/submit.py 唯一守卫执行 clientId=0 绑定改单。"""
    from ibkr_engine.trading.submit import execute_panel_bind_amend

    pid = int(perm_id or 0)
    tok = str(token or "").strip()
    if pid <= 0 or not tok:
        return {"ok": False, "message": "缺少有效的挂单标识或一次性确认令牌", "status_code": 400}
    now_m = time.monotonic()
    with _MANUAL_AMEND_LOCK:
        rec = _MANUAL_AMEND_TOKENS.pop(tok, None)
    if rec is None or now_m > float(rec["exp"]) or int(rec["perm_id"]) != pid:
        return {"ok": False, "message": "改单令牌无效或已过期，请重新打开改单窗", "status_code": 400}
    q_qty, q_err = validate_amend_total_qty(
        qty,
        orig_qty=float(rec.get("orig_qty") or 0),
        filled_qty=float(rec.get("orig_filled") or 0),
        can_amend_qty=True,
    )
    if q_err:
        return {"ok": False, "message": q_err, "status_code": 400}
    q_lmt, q_stp, err = _validate_and_quantize(
        order_type=str(rec["order_type"]),
        side=str(rec["side"]),
        sec_type=str(rec["sec_type"]),
        limit_price=limit_price,
        stop_price=stop_price,
    )
    if err:
        return {"ok": False, "message": err, "status_code": 400}
    if q_lmt != rec["limit_price"] or q_stp != rec["stop_price"] or q_qty != rec.get("qty"):
        return {"ok": False, "message": "改单参数与确认令牌不一致，请重新确认", "status_code": 400}
    lk = _contract_lock(str(getattr(rt.cfg, "account_mode", "paper")), int(rec["con_id"]), str(rec["symbol"]))
    with lk:
        from ibkr_engine.trading.reconcile import has_pending_manual_op

        if has_pending_manual_op(rt.store, pid):
            return {"ok": False, "reconcile_required": True, "message": "该 TWS 手动单存在未决改单回执待与网关对账，暂禁止重复改单", "status_code": 409}
        live_orders, book_err = book_orders_strict(rt.broker)
        if live_orders is None:
            return {"ok": False, "message": book_err or "读取实时活动挂单失败，拒绝改单", "status_code": 503}
        live_matches = [o for o in live_orders if int(getattr(o, "perm_id", 0) or 0) == pid]
        if len(live_matches) > 1:
            return {"ok": False, "message": f"匹配到多笔重复 permId={pid} 挂单，拒绝改单", "status_code": 409}
        live_tgt = live_matches[0] if live_matches else None
        if live_tgt is None:
            return {"ok": False, "message": "目标 TWS 手动单已不在活动挂单中，请刷新后重试", "status_code": 409}
        if int(getattr(live_tgt, "client_id", 0) or 0) != 0:
            return {"ok": False, "message": "目标挂单已非 TWS 手动单（clientId=0），拒绝改单", "status_code": 409}
        want_con = int(rec.get("con_id") or 0)
        live_con = int(getattr(live_tgt, "con_id", 0) or 0)
        if want_con <= 0 or live_con != want_con:
            return {"ok": False, "message": "目标 TWS 手动单合约 conId 缺失或已变动，请刷新后重试", "status_code": 409}
        if str(getattr(live_tgt, "side", "") or "").strip().upper() != str(rec["side"]):
            return {"ok": False, "message": "目标 TWS 手动单买卖方向已变动，请刷新后重试", "status_code": 409}
        if str(getattr(live_tgt, "order_type", "") or "").strip().upper() != str(rec["order_type"]):
            return {"ok": False, "message": "目标 TWS 手动单类型已变动，请刷新后重试", "status_code": 409}
        live_filled = max(0.0, float(getattr(live_tgt, "filled", 0) or 0))
        live_qty = float(getattr(live_tgt, "qty", 0) or 0)
        if live_qty > 0 and live_filled + 1e-9 >= live_qty:
            return {"ok": False, "message": "目标 TWS 手动单已全部成交，无法改单", "status_code": 409}
        if abs(live_qty - float(rec.get("orig_qty") or 0)) > 1e-6:
            return {"ok": False, "message": "该委托数量已在外部变动，请刷新后重新改单", "status_code": 409}
        live_lmt = _parse_pos_float(getattr(live_tgt, "limit_price", None))
        if rec.get("orig_limit_price") is not None and (live_lmt is None or abs(live_lmt - float(rec["orig_limit_price"])) > 1e-4):
            return {"ok": False, "message": "该委托限价已在外部变动，请刷新后重新改单", "status_code": 409}
        live_stp = _parse_pos_float(
            getattr(live_tgt, "aux_price", None) if getattr(live_tgt, "aux_price", None) is not None else getattr(live_tgt, "stop_price", None)
        )
        if rec.get("orig_stop_price") is not None and (live_stp is None or abs(live_stp - float(rec["orig_stop_price"])) > 1e-4):
            return {"ok": False, "message": "该委托触发价已在外部变动，请刷新后重新改单", "status_code": 409}
        if q_qty is not None:
            can_qty, qty_block = check_amend_qty_eligibility(live_order=live_tgt, all_open_orders=live_orders)
            if not can_qty:
                return {"ok": False, "message": qty_block, "status_code": 409}
            if live_filled > 0 and q_qty <= int(math.ceil(live_filled - 1e-9)):
                return {"ok": False, "message": f"该委托最新已成交 {live_filled:g}，新总数量必须严格大于 {live_filled:g}", "status_code": 409}
        live_tif = str(getattr(live_tgt, "tif", "") or "").strip().upper()
        if rec.get("orig_tif") and live_tif and live_tif != str(rec.get("orig_tif") or "").strip().upper():
            return {"ok": False, "message": "该委托有效期已在外部变动，请刷新后重新改单", "status_code": 409}
        if bool(getattr(live_tgt, "outside_rth", False)) != bool(rec.get("orig_outside_rth", False)) or bool(getattr(live_tgt, "include_early", False)) != bool(rec.get("orig_include_early", False)):
            return {"ok": False, "message": "该委托交易时段（盘外/24/7）已在外部变动，请刷新后重新改单", "status_code": 409}
        expected_terms = {
            "con_id": int(rec["con_id"]),
            "side": str(rec["side"]),
            "order_type": str(rec["order_type"]),
            "orig_qty": float(rec.get("orig_qty") or 0),
            "orig_limit_price": rec.get("orig_limit_price"),
            "orig_stop_price": rec.get("orig_stop_price"),
            "orig_parent_id": int(rec.get("orig_parent_id") or 0),
            "orig_oca_group": str(rec.get("orig_oca_group") or ""),
            "orig_oca_type": int(rec.get("orig_oca_type") or 0),
            "orig_tif": str(rec.get("orig_tif") or ""),
            "orig_outside_rth": bool(rec.get("orig_outside_rth", False)),
            "orig_include_early": bool(rec.get("orig_include_early", False)),
        }
        res = execute_panel_bind_amend(
            rt.store,
            rt.cfg,
            rt.order_client or rt.broker,
            book=rt.broker,
            draft_id=f"manual:{pid}",
            actor=actor or "panel",
            target_con_id=int(rec["con_id"]),
            perm_id=pid,
            order_type=str(rec["order_type"]),
            limit_price=q_lmt,
            stop_price=q_stp,
            qty=q_qty,
            expected_terms=expected_terms,
        )
        if not res.get("ok"):
            return {
                "ok": False,
                "reconcile_required": bool(res.get("reconcile_required")),
                "message": str(res.get("message") or "TWS 手动单改单失败"),
                "status_code": 409,
            }
        patch_broker_open_order_after_amend(
            rt,
            perm_id=pid,
            order_id=int(res.get("order_id") or 0),
            client_id=0,
            limit_price=q_lmt,
            stop_price=q_stp,
            qty=q_qty,
        )
        final_qty = float(q_qty) if q_qty is not None else live_qty
        parts = []
        if q_qty is not None:
            parts.append(f"数量 {int(q_qty)}")
        if q_stp is not None:
            parts.append(f"触发 {q_stp:.2f}")
        if q_lmt is not None:
            parts.append(f"限价 {q_lmt:.2f}")
        from ibkr_engine.engine_snapshot import next_snapshot_seq, snapshot_epoch

        return {
            "ok": True,
            "status": "amended",
            "perm_id": pid,
            "order_id": int(res.get("order_id") or 0),
            "qty": final_qty,
            "filled": live_filled,
            "remaining": max(0.0, final_qty - live_filled),
            "limit_price": q_lmt,
            "stop_price": q_stp,
            "snapshot_seq": next_snapshot_seq(),
            "snapshot_epoch": snapshot_epoch(),
            "message": f"已绑定并修改 TWS 手动单 #{pid}（{' / '.join(parts)}）",
        }


def apply_fake_manual_amend(
    sess: dict[str, Any],
    perm_id: int,
    limit_price: float | None,
    stop_price: float | None,
    qty: int | None = None,
) -> None:
    """FakeBroker 本地模拟 clientId=0 绑定改单，更新内存挂单并记入审计轨迹。"""
    from dataclasses import is_dataclass, replace as dc_replace

    tgt = sess["target"]
    upd: dict[str, Any] = {}
    if limit_price is not None:
        upd["limit_price"] = float(limit_price)
    if stop_price is not None and hasattr(tgt, "stop_price"):
        upd["stop_price"] = float(stop_price)
    if qty is not None and int(qty) > 0:
        filled = max(0.0, float(getattr(tgt, "filled", 0) or 0))
        if hasattr(tgt, "qty"):
            upd["qty"] = float(qty)
        if hasattr(tgt, "remaining"):
            upd["remaining"] = max(0.0, float(qty) - filled)
    new_obj = dc_replace(tgt, **upd) if (is_dataclass(tgt) and upd) else tgt
    if not is_dataclass(tgt):
        for k, v in upd.items():
            setattr(new_obj, k, v)
    sess["raw_orders"][sess["hit_idx"]] = new_obj
    if hasattr(sess["inner"], "_open_orders"):
        sess["inner"]._open_orders = sess["raw_orders"]
    obs = getattr(sess["inner"], "_order_observer", None)
    if callable(obs) and upd:
        try:
            obs("delta", tgt, new_obj, False)
        except Exception:
            pass
    log_list = getattr(sess["inner"], "bound_manual_amends", None)
    if not isinstance(log_list, list):
        log_list = []
        setattr(sess["inner"], "bound_manual_amends", log_list)
    log_list.append({"perm_id": int(perm_id), "bound_order_id": int(sess["bound_oid"]), "limit_price": limit_price, "stop_price": stop_price, "qty": qty})


_MANUAL_CANCEL_TOKENS: dict[str, dict[str, Any]] = {}
_MANUAL_CANCEL_LOCK = threading.Lock()
_MANUAL_CANCEL_TTL_SEC = 60.0


def issue_manual_cancel_token(rt: Any, perm_id: int, *, actor: str = "panel") -> tuple[str, str]:
    """为单笔 TWS 手动单（clientId=0）或无草稿本引擎挂单签发一次性面板撤单确认令牌（60s TTL）。"""
    from ibkr_engine.trading.order_checks import DONE_ORDER_STATUS
    from ibkr_engine.trading.reconcile import has_pending_manual_op

    pid = int(perm_id or 0)
    if pid <= 0:
        return "", "无效的挂单标识"
    if has_pending_manual_op(rt.store, pid):
        return "", "该 TWS 手动单存在未决改单回执待与网关对账，暂禁止单笔撤单（紧急情况可用一键全撤）"
    orders, book_err = book_orders_strict(rt.broker)
    if orders is None:
        return "", book_err or "读取实时活动挂单失败，拒绝签发撤单令牌"
    engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
    perm_matches = [o for o in orders if int(getattr(o, "perm_id", 0) or 0) == pid]
    if len(perm_matches) > 1:
        return "", f"匹配到多笔重复 permId={pid} 挂单，拒绝签发撤单令牌"
    target = perm_matches[0] if perm_matches else None
    if target is None:
        oid_matches = [o for o in orders if int(getattr(o, "client_id", 0) or 0) == engine_cid and int(getattr(o, "ib_order_id", 0) or 0) == pid]
        if len(oid_matches) > 1:
            return "", f"匹配到多笔重复 orderId={pid} 挂单，拒绝签发撤单令牌"
        target = oid_matches[0] if oid_matches else None
    if target is None:
        return "", "未在活动挂单中找到该委托"
    st = str(getattr(target, "status", "") or "").strip().lower()
    if st in DONE_ORDER_STATUS:
        return "", f"该委托已处于 {st} 状态，无需撤单"
    cid = int(getattr(target, "client_id", 0) or 0)
    oid = int(getattr(target, "ib_order_id", 0) or 0)
    con_id = int(getattr(target, "con_id", 0) or 0)
    if cid == 0:
        owner_kind = "manual_client0"
        if con_id <= 0:
            return "", "该 TWS 手动单缺少有效合约 conId，拒绝签发绑定撤单令牌"
    elif cid == engine_cid and oid > 0:
        owner_kind = "engine"
    else:
        return "", f"该挂单归属 clientId={cid}，非 TWS 手动单（clientId=0）或本引擎挂单"
    now_m = time.monotonic()
    tok = secrets.token_urlsafe(24)
    with _MANUAL_CANCEL_LOCK:
        for k in [k for k, v in _MANUAL_CANCEL_TOKENS.items() if now_m > float(v["exp"])]:
            _MANUAL_CANCEL_TOKENS.pop(k, None)
        _MANUAL_CANCEL_TOKENS[tok] = {
            "perm_id": pid, "ib_order_id": oid, "client_id": cid,
            "order_ref": str(getattr(target, "order_ref", "") or ""),
            "owner_kind": owner_kind, "con_id": con_id,
            "symbol": clean_symbol(getattr(target, "symbol", "") or ""),
            "actor": actor or "panel", "exp": now_m + _MANUAL_CANCEL_TTL_SEC,
        }
    return tok, ""


def confirm_manual_order_cancel(rt: Any, perm_id: int, *, token: str, actor: str = "panel") -> dict[str, Any]:
    """消费一次性令牌并经严格快照复核后执行单笔 TWS 手动单或无草稿本引擎挂单精准撤单。"""
    from ibkr_engine.trading.order_checks import DONE_ORDER_STATUS
    from ibkr_engine.trading.reconcile import has_pending_manual_op
    from ibkr_engine.trading.submit import execute_panel_bind_cancel

    pid = int(perm_id or 0)
    tok = str(token or "").strip()
    if pid <= 0 or not tok:
        return {"ok": False, "message": "缺少有效的挂单标识或一次性确认令牌", "status_code": 400}
    now_m = time.monotonic()
    with _MANUAL_CANCEL_LOCK:
        rec = _MANUAL_CANCEL_TOKENS.pop(tok, None)
    if rec is None or now_m > float(rec["exp"]) or int(rec["perm_id"]) != pid:
        return {"ok": False, "message": "撤单令牌无效或已过期，请重新打开确认窗", "status_code": 400}
    is_eng = rec.get("owner_kind") == "engine"
    want_con = int(rec.get("con_id") or 0)
    if not is_eng and want_con <= 0:
        return {"ok": False, "message": "缺少有效合约 conId，拒绝绑定撤单", "status_code": 409}
    lk = _contract_lock(str(getattr(rt.cfg, "account_mode", "paper")), want_con, str(rec["symbol"]))
    with lk:
        if has_pending_manual_op(rt.store, pid):
            return {"ok": False, "reconcile_required": True, "message": "该 TWS 手动单存在未决改单回执待与网关对账，暂禁止单笔撤单", "status_code": 409}
        live_orders, book_err = book_orders_strict(rt.broker)
        if live_orders is None:
            return {"ok": False, "message": book_err or "读取实时活动挂单失败，拒绝撤单", "status_code": 503}
        engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
        if is_eng:
            live_matches = [o for o in live_orders if int(getattr(o, "client_id", 0) or 0) == engine_cid and int(getattr(o, "ib_order_id", 0) or 0) == int(rec["ib_order_id"])]
        else:
            live_matches = [o for o in live_orders if int(getattr(o, "client_id", 0) or 0) == 0 and int(getattr(o, "perm_id", 0) or 0) == pid and int(getattr(o, "con_id", 0) or 0) == want_con]
        if len(live_matches) != 1:
            return {"ok": False, "message": "目标委托已不在活动挂单中或存在标识冲突，请刷新后重试", "status_code": 409}
        live_tgt = live_matches[0]
        if str(getattr(live_tgt, "status", "") or "").strip().lower() in DONE_ORDER_STATUS:
            return {"ok": False, "message": "目标委托已结束，无需撤单", "status_code": 409}
        if is_eng and want_con > 0 and int(getattr(live_tgt, "con_id", 0) or 0) != want_con:
            return {"ok": False, "message": "目标委托合约 conId 已变动，请刷新后重试", "status_code": 409}
        eng_targets = [(int(rec["ib_order_id"]), str(rec.get("order_ref") or f"manual:{pid}"))] if is_eng else []
        man_ids = [] if is_eng else [pid]
        res = execute_panel_bind_cancel(rt.store, rt.cfg, rt.order_client or rt.broker, book=rt.broker, draft_id=f"manual:{pid}", actor=actor or "panel", target_con_id=want_con, engine_targets=eng_targets, manual_perm_ids=man_ids)
        if not res.get("ok"):
            return {"ok": False, "message": str(res.get("message") or "撤单失败"), "status_code": 409}
        from ibkr_engine.engine_snapshot import next_snapshot_seq, snapshot_epoch

        return {
            "ok": True,
            "status": "cancelled",
            "snapshot_seq": next_snapshot_seq(),
            "snapshot_epoch": snapshot_epoch(),
            "message": f"已提交撤单 #{rec['ib_order_id']}" if is_eng else f"已绑定并撤销 TWS 手动单 #{pid}",
        }
