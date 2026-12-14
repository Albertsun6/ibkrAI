"""v7 独立平仓全撤编排、单笔手动单撤单令牌与买卖双向「最多」整单 What-If 测算模块。

本模块严禁直接调用底层报单/绑定方法；所有撤单与 What-If 试算均通过 trading/submit.py 守卫入口执行。
"""

from __future__ import annotations

import math
import secrets
import threading
import time
from types import SimpleNamespace
from typing import Any

from ibkr_engine.order_ticket import clean_symbol, estimated_commission
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.trading.locks import (  # noqa: F401
    _CONTRACT_LOCKS,
    _CONTRACT_LOCKS_GUARD,
    _contract_lock,
    flatten_contract_lock,
)
from ibkr_engine.trading.order_ack import _unwrap_broker, is_real_ibapi_broker

_MANUAL_TOKENS_LOCK = threading.Lock()
_MANUAL_TOKENS: dict[str, dict[str, Any]] = {}
_MANUAL_TOKEN_TTL_SEC = 60.0

_MAX_QTY_CACHE_LOCK = threading.Lock()
_MAX_QTY_CACHE: dict[tuple, tuple[float, dict[str, Any]]] = {}
_MAX_QTY_CACHE_TTL_SEC = 3.0


def _order_key(order: Any) -> str:
    pid = int(getattr(order, "perm_id", 0) or 0)
    if pid > 0:
        return f"perm:{pid}"
    cid = int(getattr(order, "client_id", 0) or 0)
    oid = int(getattr(order, "ib_order_id", 0) or 0)
    return f"cid:{cid}:oid:{oid}"


def _matches_contract(
    order: Any,
    *,
    symbol: str,
    sec_type: str,
    con_id: int,
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
) -> bool:
    status = str(getattr(order, "status", "") or "").strip().lower()
    if status in {"filled", "cancelled", "apicancelled", "inactive"}:
        return False
    rem = float(getattr(order, "remaining", 0) or 0)
    qty = float(getattr(order, "qty", 0) or 0)
    if rem <= 1e-9 and qty <= 1e-9:
        return False
    ocid = int(getattr(order, "con_id", 0) or 0)
    if int(con_id or 0) > 0 and ocid > 0:
        return ocid == int(con_id)
    osym = clean_symbol(getattr(order, "symbol", "") or "")
    if osym != clean_symbol(symbol):
        return False
    osec = str(getattr(order, "sec_type", "STK") or "STK").strip().upper()
    if osec != str(sec_type or "STK").strip().upper():
        return False
    if osec == "OPT":
        oexp = str(getattr(order, "expiry", "") or "").replace("-", "").strip()
        oright = str(getattr(order, "right", "") or "").strip().upper()[:1]
        ostrike = float(getattr(order, "strike", 0) or 0)
        if expiry and oexp != str(expiry).replace("-", "").strip():
            return False
        if right and oright != str(right).strip().upper()[:1]:
            return False
        if strike > 0 and abs(ostrike - float(strike)) > 1e-4:
            return False
    return True


def collect_contract_open_orders(
    rt: Any,
    *,
    symbol: str,
    sec_type: str = "STK",
    con_id: int = 0,
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
    raw_orders: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """收集目标合约全部未成交挂单（买+卖、引擎单+TWS手动单+外部程序单）。"""
    if raw_orders is None:
        try:
            raw_orders = list(rt.broker.open_orders() or [])
        except Exception:
            raw_orders = []
    engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
    out: list[dict[str, Any]] = []
    for o in raw_orders:
        if not _matches_contract(
            o,
            symbol=symbol,
            sec_type=sec_type,
            con_id=con_id,
            expiry=expiry,
            strike=strike,
            right=right,
        ):
            continue
        cid = int(getattr(o, "client_id", 0) or 0)
        pid = int(getattr(o, "perm_id", 0) or 0)
        oid = int(getattr(o, "ib_order_id", 0) or 0)
        if cid == engine_cid and oid > 0:
            owner_kind = "engine"
        elif cid == 0:
            owner_kind = "manual_client0"
        else:
            owner_kind = "foreign_api"
        out.append(
            {
                "key": _order_key(o),
                "owner_kind": owner_kind,
                "manual": owner_kind != "engine",
                "client_id": cid,
                "ib_order_id": oid,
                "perm_id": pid,
                "symbol": clean_symbol(getattr(o, "symbol", "") or symbol),
                "side": str(getattr(o, "side", "") or "").upper(),
                "qty": float(getattr(o, "remaining", 0) or getattr(o, "qty", 0) or 0),
                "limit_price": getattr(o, "limit_price", None),
                "stop_price": getattr(o, "aux_price", None),
                "order_type": str(getattr(o, "order_type", "") or "LMT").upper(),
                "tif": str(getattr(o, "tif", "") or "DAY").upper(),
                "outside_rth": bool(getattr(o, "outside_rth", False)),
                "status": str(getattr(o, "status", "") or ""),
                "order_ref": str(getattr(o, "order_ref", "") or ""),
            }
        )
    return out


def context_symbol_open_orders(
    rt: Any,
    *,
    symbol: str,
    sec_type: str = "STK",
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
    con_id: int = 0,
) -> list[dict[str, Any]]:
    """供 /api/order-ticket/context 返回本标的活动挂单（优先复用 Engine._open_order_rows）。"""
    sym = clean_symbol(symbol)
    try:
        raw_open = list(rt.broker.open_orders() or []) if rt.broker.is_connected() else []
    except Exception:
        raw_open = []
    want_sec = str(sec_type or "STK").strip().upper()
    want_exp = str(expiry or "").replace("-", "").strip()
    want_right = str(right or "").strip().upper()[:1]
    filtered = []
    for o in raw_open:
        if clean_symbol(getattr(o, "symbol", "") or "") != sym:
            continue
        osec = str(getattr(o, "sec_type", "STK") or "STK").strip().upper()
        if want_sec == "OPT" and want_exp and strike > 0 and want_right in {"C", "P"}:
            if osec != "OPT":
                continue
            if str(getattr(o, "expiry", "") or "").replace("-", "").strip() != want_exp:
                continue
            if abs(float(getattr(o, "strike", 0) or 0) - float(strike)) > 1e-4 or str(getattr(o, "right", "") or "").upper()[:1] != want_right:
                continue
        elif want_sec == "STK" and osec != "STK":
            continue
        filtered.append(o)
    if not filtered:
        return []
    if hasattr(rt, "_open_order_rows"):
        return list(rt._open_order_rows(filtered) or [])
    return collect_contract_open_orders(rt, symbol=sym, sec_type=want_sec, con_id=con_id)


def collect_contract_open_orders_strict(
    rt: Any,
    *,
    symbol: str,
    sec_type: str = "STK",
    con_id: int = 0,
    expiry: str = "",
    strike: float = 0.0,
    right: str = "",
) -> tuple[list[dict[str, Any]] | None, str]:
    """Fail-closed 收集目标合约未成交挂单：快照不可信时中止平仓前置清场。"""
    from ibkr_engine.trading.order_checks import book_orders_strict

    raw_orders, book_err = book_orders_strict(rt.broker)
    if raw_orders is None:
        return None, book_err or "读取实时活动挂单失败，已中止平仓"
    return (
        collect_contract_open_orders(
            rt,
            symbol=symbol,
            sec_type=sec_type,
            con_id=con_id,
            expiry=expiry,
            strike=strike,
            right=right,
            raw_orders=raw_orders,
        ),
        "",
    )


def attach_flatten_preview_orders(rt: Any, prepared: Any) -> str:
    """为 intent=='flatten' 的核对单附加全部待自动撤单清单与冻结校验键；快照不可信返回错误。"""
    items, err = collect_contract_open_orders_strict(
        rt,
        symbol=prepared.symbol,
        sec_type=prepared.sec_type,
        con_id=int(prepared.con_id or 0),
        expiry=prepared.expiry,
        strike=float(prepared.strike or 0),
        right=prepared.right,
    )
    if items is None:
        return err or "读取实时活动挂单失败，无法生成平仓核对单"
    prepared.expected_cancel_keys = sorted(item["key"] for item in items)
    prepared.sheet["auto_cancel_orders"] = items
    return ""


def orchestrate_flatten_pre_submit(
    rt: Any,
    prepared: Any,
    commit_source_raw: dict[str, Any],
    *,
    actor: str,
    lock_held: bool = False,
) -> tuple[Any | None, dict[str, Any] | None]:
    """独立平仓提交前串行清场：验集合 → 全撤引擎单与 clientId=0 手动单 → 重读净持仓收敛防反手。"""
    from contextlib import nullcontext
    from ibkr_engine.engine_ticket_queries import ticket_position
    from ibkr_engine.trading.submit import execute_panel_bind_cancel

    ctx_mgr = nullcontext() if lock_held else flatten_contract_lock(rt, prepared)
    with ctx_mgr:
        live_items, live_err = collect_contract_open_orders_strict(
            rt,
            symbol=prepared.symbol,
            sec_type=prepared.sec_type,
            con_id=int(prepared.con_id or 0),
            expiry=prepared.expiry,
            strike=float(prepared.strike or 0),
            right=prepared.right,
        )
        if live_items is None:
            return None, {
                "ok": False,
                "placed": False,
                "status": "rejected",
                "status_code": 409,
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": live_err or "活动挂单状态不可信，已中止平仓",
                "toast": "活动挂单状态不可信，已中止平仓",
            }
        expected_keys = set(commit_source_raw.get("expected_cancel_keys") or [])
        unexpected = [item for item in live_items if item["key"] not in expected_keys]
        if unexpected:
            return None, {"ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet, "message": f"核对弹窗后该标的又新增了 {len(unexpected)} 笔活动挂单，请重新点击平仓核对", "toast": "挂单已变化，请重新核对"}
        foreign = [item for item in live_items if item["owner_kind"] == "foreign_api"]
        if foreign:
            desc = "、".join(f"clientId={x['client_id']}(#{x['ib_order_id'] or x['perm_id']})" for x in foreign)
            return None, {"ok": False, "placed": False, "status": "rejected", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet, "message": f"存在其他外部程序挂单（{desc}），clientId=0 无法绑定代撤，已中止平仓（未撤单、未发新单）", "toast": "存在外部程序挂单"}

        engine_targets: list[tuple[int, str]] = []
        manual_perm_ids: list[int] = []
        for item in live_items:
            if item["owner_kind"] == "engine":
                engine_targets.append((int(item["ib_order_id"]), str(item.get("order_ref") or "")))
            elif item["owner_kind"] == "manual_client0":
                pid = int(item["perm_id"] or 0)
                if pid <= 0:
                    return None, {
                        "ok": False,
                        "placed": False,
                        "status": "rejected",
                        "status_code": 409,
                        "confirmation_waived": False,
                        "draft_id": "",
                        "sheet": prepared.sheet,
                        "message": "存在缺少 permId 的外部手动单，无法安全精准撤单，已中止平仓",
                    }
                manual_perm_ids.append(pid)

        if engine_targets or manual_perm_ids:
            cancel_res = execute_panel_bind_cancel(
                rt.store,
                rt.cfg,
                rt.order_client or rt.broker,
                book=rt.broker,
                draft_id=f"flatten:{prepared.symbol}",
                actor=actor or "panel",
                target_con_id=int(prepared.con_id or 0),
                engine_targets=engine_targets,
                manual_perm_ids=manual_perm_ids,
            )
            if not cancel_res.get("ok"):
                return None, {
                    "ok": False,
                    "placed": False,
                    "status": "rejected",
                    "status_code": 409,
                    "confirmation_waived": False,
                    "draft_id": "",
                    "sheet": prepared.sheet,
                    "message": str(cancel_res.get("message") or "平仓前置自动撤单失败，已中止平仓"),
                    "toast": "前置撤单失败",
                }
            # 确定性测试钩子：模拟撤单窗口内旧单部分/全部成交导致持仓变化
            inner = _unwrap_broker(rt.broker)
            hook = getattr(inner, "on_flatten_cancel_hook", None)
            if callable(hook):
                hook()
            req_open = getattr(rt.broker, "request_open_orders", None)
            if callable(req_open) and is_real_ibapi_broker(inner):
                try:
                    req_open(force=True)
                except Exception:
                    pass

        # 撤单完成后强制重读最新净持仓，严防部分成交后超卖反手
        pos = ticket_position(
            rt,
            prepared.symbol,
            sec_type=prepared.sec_type,
            expiry=prepared.expiry,
            strike=float(prepared.strike or 0),
            right=prepared.right,
            con_id=int(prepared.con_id or 0),
        )
        live_qty = float(getattr(pos, "qty", 0.0) or 0.0) if pos is not None else 0.0
        if abs(live_qty) <= 1e-9:
            return None, {
                "ok": True,
                "placed": False,
                "already_flat": True,
                "status": "already_flat",
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": "撤单期间原有挂单已全部成交，当前持仓已归零，无需再发平仓单",
                "toast": "持仓已平清",
            }
        expected_side = "SELL" if live_qty > 0 else "BUY"
        if expected_side != prepared.side:
            return None, {
                "ok": False,
                "placed": False,
                "status": "conflict",
                "status_code": 409,
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": "撤单后持仓方向已反转，已中止平仓以防误操作",
                "toast": "持仓方向已变化",
            }
        clamped_qty = min(int(round(float(prepared.qty or 0))), int(round(abs(live_qty))))
        if clamped_qty <= 0:
            return None, {
                "ok": True,
                "placed": False,
                "already_flat": True,
                "status": "already_flat",
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": "当前持仓已归零，无需再发平仓单",
                "toast": "持仓已平清",
            }
        if clamped_qty != int(round(float(prepared.qty or 0))):
            prepared.qty = float(clamped_qty)
            mult = float(prepared.multiplier or 1)
            ref_px = float(prepared.limit_price or prepared.quote_last or 0.0)
            prepared.notional = clamped_qty * ref_px * mult
            prepared.commission = estimated_commission(clamped_qty, ref_px, sec_type=prepared.sec_type)
            prepared.sheet["qty"] = float(clamped_qty)
            prepared.sheet["notional"] = prepared.notional
            prepared.sheet["commission"] = prepared.commission
        return prepared, None


def issue_manual_cancel_token(rt: Any, perm_id: int, *, actor: str = "panel") -> tuple[str, str]:
    """为单笔 TWS 手动单（clientId=0）或无草稿本引擎挂单签发一次性面板撤单确认令牌（60s TTL）。"""
    pid = int(perm_id or 0)
    if pid <= 0:
        return "", "无效的挂单标识"
    try:
        orders = list(rt.broker.open_orders() or [])
    except Exception:
        orders = []
    engine_cid = int(getattr(rt.cfg, "ib_client_id", 0) or 0)
    target = next((o for o in orders if int(getattr(o, "perm_id", 0) or 0) == pid), None)
    if target is None:
        target = next((o for o in orders if int(getattr(o, "client_id", 0) or 0) == engine_cid and int(getattr(o, "ib_order_id", 0) or 0) == pid), None)
    if target is None:
        return "", "未在活动挂单中找到该委托"
    cid = int(getattr(target, "client_id", 0) or 0)
    oid = int(getattr(target, "ib_order_id", 0) or 0)
    if cid == 0:
        owner_kind = "manual_client0"
    elif cid == engine_cid and oid > 0:
        owner_kind = "engine"
    else:
        return "", f"该挂单归属 clientId={cid}，非 TWS 手动单（clientId=0）或本引擎挂单"
    now_m = time.monotonic()
    tok = secrets.token_urlsafe(24)
    with _MANUAL_TOKENS_LOCK:
        dead = [k for k, v in _MANUAL_TOKENS.items() if now_m > float(v["exp"])]
        for k in dead:
            _MANUAL_TOKENS.pop(k, None)
        _MANUAL_TOKENS[tok] = {"perm_id": pid, "ib_order_id": oid, "order_ref": str(getattr(target, "order_ref", "") or ""), "owner_kind": owner_kind, "con_id": int(getattr(target, "con_id", 0) or 0), "symbol": clean_symbol(getattr(target, "symbol", "") or ""), "actor": actor or "panel", "exp": now_m + _MANUAL_TOKEN_TTL_SEC}
    return tok, ""


def confirm_manual_order_cancel(rt: Any, perm_id: int, *, token: str, actor: str = "panel") -> dict[str, Any]:
    """消费一次性令牌并执行单笔 TWS 手动单或无草稿本引擎挂单精准撤单。"""
    from ibkr_engine.trading.submit import execute_panel_bind_cancel

    pid = int(perm_id or 0)
    tok = str(token or "").strip()
    if pid <= 0 or not tok:
        return {"ok": False, "message": "缺少有效的挂单标识或一次性确认令牌", "status_code": 400}
    now_m = time.monotonic()
    with _MANUAL_TOKENS_LOCK:
        rec = _MANUAL_TOKENS.pop(tok, None)
    if rec is None or now_m > float(rec["exp"]) or int(rec["perm_id"]) != pid:
        return {"ok": False, "message": "撤单令牌无效或已过期，请重新打开确认窗", "status_code": 400}
    is_eng = rec.get("owner_kind") == "engine"
    eng_targets = [(int(rec["ib_order_id"]), str(rec.get("order_ref") or f"manual:{pid}"))] if is_eng else []
    man_ids = [] if is_eng else [pid]
    lk = _contract_lock(str(getattr(rt.cfg, "account_mode", "paper")), int(rec["con_id"]), str(rec["symbol"]))
    with lk:
        res = execute_panel_bind_cancel(rt.store, rt.cfg, rt.order_client or rt.broker, book=rt.broker, draft_id=f"manual:{pid}", actor=actor or "panel", target_con_id=int(rec["con_id"]), engine_targets=eng_targets, manual_perm_ids=man_ids)
        if not res.get("ok"):
            return {"ok": False, "message": str(res.get("message") or "撤单失败"), "status_code": 409}
        return {"ok": True, "status": "cancelled", "message": f"已提交撤单 #{rec['ib_order_id']}" if is_eng else f"已绑定并撤销 TWS 手动单 #{pid}"}


def _to_float(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        num = float(str(val).replace("$", "").replace(",", "").strip())
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _avail_after_from_states(states: dict[str, Any], fallback_avail: float) -> float | None:
    if not isinstance(states, dict):
        return None
    eq_after = _to_float((states.get("equity_with_loan") or {}).get("after"))
    im_after = _to_float((states.get("init_margin") or {}).get("after"))
    if eq_after is not None and im_after is not None:
        return eq_after - im_after
    im_chg = _to_float((states.get("init_margin") or {}).get("change"))
    comm = _to_float(states.get("commission")) or 0.0
    if im_chg is not None:
        return fallback_avail - im_chg - comm
    return None


def _probe_whatif(
    rt: Any,
    *,
    symbol: str,
    con_id: int,
    primary_exchange: str,
    side: str,
    qty: int,
    order_type: str,
    limit_price: float,
    tif: str,
    outside_rth: bool,
    actor: str,
) -> tuple[bool, float | None, str, str]:
    from ibkr_engine.trading.submit import preview_what_if_detail

    draft = SimpleNamespace(
        id=f"maxqty:{symbol}:{side}:{qty}",
        symbol=symbol,
        con_id=int(con_id),
        primary_exchange=primary_exchange,
        side=side,
        qty=float(qty),
        order_type=order_type,
        limit_price=float(limit_price),
        extra={
            "sec_type": "STK",
            "con_id": int(con_id),
            "primary_exchange": primary_exchange,
            "tif": tif,
            "outside_rth": bool(outside_rth),
            "multiplier": 1,
        },
    )
    out, states = preview_what_if_detail(rt.store, rt.cfg, rt.order_client or rt.broker, draft, actor=actor)
    if not out.ok:
        ekind = str((out.meta or {}).get("err_kind") or "")
        return False, None, str(out.message or "What-If 试算被拒"), ekind
    avail_after = _avail_after_from_states(states, 0.0)
    return True, avail_after, "", ""


def compute_ticket_max_qty(rt: Any, raw: dict[str, Any], *, actor: str = "panel") -> dict[str, Any]:
    """买卖双向「最多」整单 What-If 校准（选项 A 跨零轴反手 + 3s 缓存 + 禁空安全降级）。"""
    from ibkr_engine.engine_ticket_queries import order_ticket_status, ticket_position

    data = dict(raw or {})
    symbol = clean_symbol(data.get("symbol"))
    if not symbol:
        return {"ok": False, "max_qty": 0, "message": _pmsg("max_qty.symbol_empty")}
    sec_type = str(data.get("sec_type") or "STK").strip().upper()
    if sec_type != "STK":
        return {"ok": False, "max_qty": 0, "message": _pmsg("max_qty.stk_only")}
    side_raw = str(data.get("side") or "BUY").strip().upper()
    side = "SELL" if side_raw in {"SELL", "卖", "卖出"} else "BUY"
    order_type = str(data.get("order_type") or "LMT").strip().upper()
    if order_type not in {"LMT", "MKT", "STP", "STP LMT", "LIT", "MIT", "LOC", "MOC"}:
        order_type = "LMT"
    tif = str(data.get("tif") or "DAY").strip().upper() or "DAY"
    outside_rth = bool(data.get("outside_rth")) and order_type in {"LMT", "STP LMT"} and tif != "IOC"

    stk_row, stk_err = rt._resolve_one_stock(symbol)
    if stk_err or stk_row is None:
        return {"ok": False, "max_qty": 0, "message": stk_err or "查不到标的合约"}
    con_id = int(stk_row.get("con_id") or 0)
    prim_exch = str(stk_row.get("primary_exchange") or "")

    q_obj = rt._book_quote(symbol)
    last_px = float(getattr(q_obj, "last", 0) or 0) if q_obj is not None else 0.0
    lmt_in = _to_float(data.get("limit_price"))
    ref_px = float(lmt_in) if (lmt_in is not None and lmt_in > 0 and order_type not in {"MKT", "MOC"}) else last_px
    if ref_px <= 0:
        return {"ok": False, "max_qty": 0, "message": _pmsg("max_qty.no_price")}

    pos = ticket_position(rt, symbol, sec_type="STK")
    pos_qty = float(getattr(pos, "qty", 0.0) or 0.0) if pos is not None else 0.0
    flatten_qty = int(round(abs(pos_qty))) if ((side == "SELL" and pos_qty > 0) or (side == "BUY" and pos_qty < 0)) else 0

    st = order_ticket_status(rt)
    avail_funds = float(st.get("available_funds") or 0.0)
    acc_mode = str(getattr(rt.cfg, "account_mode", "paper") or "paper")
    cache_key = (acc_mode, symbol, side, order_type, round(ref_px, 2), int(round(pos_qty)), round(avail_funds, 0))
    now_m = time.monotonic()
    with _MAX_QTY_CACHE_LOCK:
        hit = _MAX_QTY_CACHE.get(cache_key)
        if hit is not None and now_m - hit[0] <= _MAX_QTY_CACHE_TTL_SEC:
            return dict(hit[1])

    buf_pct = 0.015 if order_type in {"MKT", "MOC", "STP", "MIT"} else 0.005

    def _safety_buf(open_shares: int) -> float:
        total_q = flatten_qty + max(0, open_shares)
        return max(0.0, open_shares * ref_px * buf_pct) + estimated_commission(max(1, total_q), ref_px, sec_type="STK")

    # 1) 基准可用资金：跨零轴先探测平仓腿释放后的真实可用资金
    avail_at_flat = avail_funds
    if flatten_qty > 0:
        ok0, av0, _err0, _k0 = _probe_whatif(
            rt,
            symbol=symbol,
            con_id=con_id,
            primary_exchange=prim_exch,
            side=side,
            qty=flatten_qty,
            order_type=order_type,
            limit_price=ref_px,
            tif=tif,
            outside_rth=outside_rth,
            actor=actor,
        )
        if ok0 and av0 is not None:
            avail_at_flat = av0

    # 2) 探测新开仓边际保证金（flatten_qty + probe_step）
    probe_step = max(1, min(100, int(max(1.0, avail_at_flat) / max(ref_px * 0.25, 1.0))))
    ok1, av1, err1, kind1 = _probe_whatif(
        rt,
        symbol=symbol,
        con_id=con_id,
        primary_exchange=prim_exch,
        side=side,
        qty=flatten_qty + probe_step,
        order_type=order_type,
        limit_price=ref_px,
        tif=tif,
        outside_rth=outside_rth,
        actor=actor,
    )
    if not ok1:
        if probe_step > 1:
            probe_step = 1
            ok1, av1, err1, kind1 = _probe_whatif(rt, symbol=symbol, con_id=con_id, primary_exchange=prim_exch, side=side, qty=flatten_qty + 1, order_type=order_type, limit_price=ref_px, tif=tif, outside_rth=outside_rth, actor=actor)
    if not ok1:
        from ibkr_engine.trading.ib_error_zh import translate_ibkr_error

        t_kind, err_zh = translate_ibkr_error(err1)
        err_kind = kind1 or t_kind
        if flatten_qty > 0 and side == "SELL" and err_kind == "short_restricted":
            msg_short = _pmsg("max_qty.short_cap", qty=flatten_qty, reason=err_zh)
            res = {"ok": True, "max_qty": flatten_qty, "flatten_qty": flatten_qty, "open_qty": 0, "per_share_margin": 0.0, "margin_rate_pct": 0, "pending_same_qty": 0, "avail_at_flat": round(avail_at_flat, 2), "ref_price": round(ref_px, 4), "safety_buffer_pct": buf_pct, "short_restricted": True, "hint": f"卖空受限 · 最多可平现有多头 {flatten_qty}", "message": msg_short}
            with _MAX_QTY_CACHE_LOCK:
                _MAX_QTY_CACHE[cache_key] = (now_m, dict(res))
            return res
        msg_txt = _pmsg("max_qty.flatten_only", qty=flatten_qty, reason=err_zh) if flatten_qty > 0 else _pmsg("max_qty.zero_open", reason=err_zh)
        return {"ok": True if flatten_qty > 0 else False, "max_qty": flatten_qty, "flatten_qty": flatten_qty, "open_qty": 0, "per_share_margin": 0.0, "margin_rate_pct": 0, "pending_same_qty": 0, "avail_at_flat": round(avail_at_flat, 2), "ref_price": round(ref_px, 4), "safety_buffer_pct": buf_pct, "short_restricted": err_kind == "short_restricted", "hint": f"最多可平现有 {flatten_qty}" if flatten_qty > 0 else "", "message": msg_txt}

    if av1 is not None and avail_at_flat > av1:
        per_share_margin = max(0.01, (avail_at_flat - av1) / float(probe_step))
    else:
        # 假网关未返回完整三态时按保守保证金率回退（买 50%、卖空 100%）
        per_share_margin = max(0.01, ref_px * (0.50 if side == "BUY" else 1.0))

    if avail_at_flat <= 0:
        est_open = 0
    else:
        raw_open = int(math.floor(avail_at_flat / (per_share_margin + ref_px * buf_pct)))
        while raw_open > 0 and raw_open * per_share_margin + _safety_buf(raw_open) > avail_at_flat:
            raw_open -= 1
        est_open = max(0, raw_open)

    # 3) 整单最终核验（Call 3）
    open_qty = est_open
    if est_open > 0:
        ok2, av2, _err2, _k2 = _probe_whatif(
            rt,
            symbol=symbol,
            con_id=con_id,
            primary_exchange=prim_exch,
            side=side,
            qty=flatten_qty + est_open,
            order_type=order_type,
            limit_price=ref_px,
            tif=tif,
            outside_rth=outside_rth,
            actor=actor,
        )
        need_buf = _safety_buf(est_open)
        if not ok2 or (av2 is not None and av2 < need_buf):
            if av2 is not None and avail_at_flat > av2:
                consumed = avail_at_flat - av2
                ratio = max(0.0, (avail_at_flat - need_buf) / max(consumed, 1.0)) * 0.99
                open_qty = max(0, int(math.floor(est_open * ratio)))
            else:
                open_qty = max(0, int(math.floor(est_open * 0.95)))

    max_qty = flatten_qty + open_qty
    margin_rate_pct = max(1, min(100, int(round((per_share_margin / ref_px) * 100)))) if (per_share_margin > 0 and ref_px > 0) else 0
    pending_same_qty = int(round(sum(float(x.get("qty") or 0) for x in collect_contract_open_orders(rt, symbol=symbol, sec_type="STK", con_id=con_id) if x.get("side") == side)))
    msg = ""
    if max_qty <= 0:
        msg = "当前可用资金不足，最大可下单股数为 0"
        hint = msg
    elif flatten_qty > 0 and open_qty > 0:
        msg = f"含平仓 {flatten_qty} + 新开 {open_qty}"
        hint = f"{'做空' if side == 'SELL' else '做多'}保证金 ~{margin_rate_pct}% · 含{'平多' if side == 'SELL' else '平空'} {flatten_qty} + 新开 {open_qty}，最多 {max_qty}"
    else:
        pend_tail = f"（含在途 {pending_same_qty}）" if pending_same_qty > 0 else ""
        hint = f"{'做多' if side == 'BUY' else '做空'}保证金 ~{margin_rate_pct}% · 可用 ${avail_funds:,.0f}{pend_tail}，最多可{'买' if side == 'BUY' else '卖'} {max_qty}"
    res = {"ok": True, "max_qty": int(max_qty), "flatten_qty": int(flatten_qty), "open_qty": int(open_qty), "per_share_margin": round(per_share_margin, 4), "margin_rate_pct": margin_rate_pct, "pending_same_qty": pending_same_qty, "avail_at_flat": round(avail_at_flat, 2), "ref_price": round(ref_px, 4), "safety_buffer_pct": buf_pct, "short_restricted": False, "hint": hint, "message": msg}
    with _MAX_QTY_CACHE_LOCK:
        if len(_MAX_QTY_CACHE) > 64:
            _MAX_QTY_CACHE.clear()
        _MAX_QTY_CACHE[cache_key] = (now_m, dict(res))
    return res
