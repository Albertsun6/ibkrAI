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
from ibkr_engine.trading.flatten_max import _contract_lock
from ibkr_engine.trading.order_checks import quantize_order_price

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
    actor: str = "panel",
) -> tuple[str, str]:
    """为单笔 TWS 手动单（clientId=0）签发 90 秒一次性改价令牌。"""
    pid = int(perm_id or 0)
    if pid <= 0:
        return "", "缺少有效的挂单 permId"
    orders = list(rt.broker.open_orders() or [])
    target = next((o for o in orders if int(getattr(o, "perm_id", 0) or 0) == pid), None)
    if target is None:
        return "", "未在活动挂单中找到该 TWS 委托"
    cid = int(getattr(target, "client_id", 0) or 0)
    if cid != 0:
        return "", f"该挂单归属 clientId={cid}，仅支持 TWS 手动单（clientId=0）受控绑定改价"
    otype = str(getattr(target, "order_type", "LMT") or "LMT").strip().upper()
    side = str(getattr(target, "side", "") or "").strip().upper()
    sec_type = str(getattr(target, "sec_type", "STK") or "STK").strip().upper()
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
    actor: str = "panel",
) -> dict[str, Any]:
    """消费一次性改价令牌并经 trading/submit.py 唯一守卫执行 clientId=0 绑定改价。"""
    from ibkr_engine.trading.submit import execute_panel_bind_amend

    pid = int(perm_id or 0)
    tok = str(token or "").strip()
    if pid <= 0 or not tok:
        return {"ok": False, "message": "缺少有效的挂单标识或一次性确认令牌", "status_code": 400}
    now_m = time.monotonic()
    with _MANUAL_AMEND_LOCK:
        rec = _MANUAL_AMEND_TOKENS.pop(tok, None)
    if rec is None or now_m > float(rec["exp"]) or int(rec["perm_id"]) != pid:
        return {"ok": False, "message": "改价令牌无效或已过期，请重新打开改价窗", "status_code": 400}
    q_lmt, q_stp, err = _validate_and_quantize(
        order_type=str(rec["order_type"]),
        side=str(rec["side"]),
        sec_type=str(rec["sec_type"]),
        limit_price=limit_price,
        stop_price=stop_price,
    )
    if err:
        return {"ok": False, "message": err, "status_code": 400}
    if q_lmt != rec["limit_price"] or q_stp != rec["stop_price"]:
        return {"ok": False, "message": "改价参数与确认令牌不一致，请重新确认", "status_code": 400}
    lk = _contract_lock(str(getattr(rt.cfg, "account_mode", "paper")), int(rec["con_id"]), str(rec["symbol"]))
    with lk:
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
        )
        if not res.get("ok"):
            return {"ok": False, "message": str(res.get("message") or "TWS 手动单改价失败"), "status_code": 409}
        px_parts = []
        if q_stp is not None:
            px_parts.append(f"触发 {q_stp:.2f}")
        if q_lmt is not None:
            px_parts.append(f"限价 {q_lmt:.2f}")
        return {"ok": True, "status": "amended", "message": f"已绑定并修改 TWS 手动单 #{pid}（{' / '.join(px_parts)}）"}


def apply_fake_manual_amend(sess: dict[str, Any], perm_id: int, limit_price: float | None, stop_price: float | None) -> None:
    """FakeBroker 本地模拟 clientId=0 绑定改价，更新内存挂单并记入审计轨迹。"""
    from dataclasses import is_dataclass, replace as dc_replace

    tgt = sess["target"]
    upd: dict[str, Any] = {}
    if limit_price is not None:
        upd["limit_price"] = float(limit_price)
    if stop_price is not None and hasattr(tgt, "stop_price"):
        upd["stop_price"] = float(stop_price)
    new_obj = dc_replace(tgt, **upd) if (is_dataclass(tgt) and upd) else tgt
    if not is_dataclass(tgt):
        for k, v in upd.items():
            setattr(new_obj, k, v)
    sess["raw_orders"][sess["hit_idx"]] = new_obj
    if hasattr(sess["inner"], "_open_orders"):
        sess["inner"]._open_orders = sess["raw_orders"]
    log_list = getattr(sess["inner"], "bound_manual_amends", None)
    if not isinstance(log_list, list):
        log_list = []
        setattr(sess["inner"], "bound_manual_amends", log_list)
    log_list.append({"perm_id": int(perm_id), "bound_order_id": int(sess["bound_oid"]), "limit_price": limit_price, "stop_price": stop_price})
