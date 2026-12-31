"""v7 独立平仓全撤编排、单笔手动单撤单令牌与买卖双向「最多」整单 What-If 测算模块。

本模块严禁直接调用底层报单/绑定方法；所有撤单与 What-If 试算均通过 trading/submit.py 守卫入口执行。
"""

from __future__ import annotations

import logging
import math
import secrets
import threading
import time
from types import SimpleNamespace
from typing import Any

from ibkr_engine.order_ticket import clean_symbol, estimated_commission
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.share_qty import FRACTION_ONLY, whole_shares
from ibkr_engine.trading.flatten_gate import cancelled_note, live_qty as position_qty, new_fill_qty
from ibkr_engine.trading.locks import (  # noqa: F401
    _CONTRACT_LOCKS,
    _CONTRACT_LOCKS_GUARD,
    _contract_lock,
    flatten_contract_lock,
)
from ibkr_engine.trading.order_ack import _unwrap_broker, is_real_ibapi_broker

log = logging.getLogger(__name__)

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
            log.exception("读挂单失败")
            raise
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
        log.exception("读挂单失败，票据上先不列这只的挂单")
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
        from ibkr_engine.order_history_store import amend_counts_by_order

        store = getattr(rt, "store", None)
        ac = amend_counts_by_order(getattr(store, "conn", None)) if store is not None else None
        return list(rt._open_order_rows(filtered, amend_counts=ac) or [])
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
    from ibkr_engine.trading.submit import execute_panel_bind_cancel

    ctx_mgr = nullcontext() if lock_held else flatten_contract_lock(rt, prepared)
    with ctx_mgr:
        ready = getattr(rt.broker, "positions_ready", None)
        if callable(ready) and not ready():
            return None, {"ok": False, "placed": False, "status": "rejected", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet, "message": "刚重新连上，持仓还没读完，请过几秒再平仓（挂单没有动）", "toast": "持仓还没读完"}
        desk = getattr(rt, "order_desk", None)
        if desk is not None and not desk.fresh(positions=True):  # 先对齐成交和持仓，后面才分得清哪些是撤单时新成交的
            return None, {
                "ok": False, "placed": False, "status": "rejected", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet,
                "message": "没拿到最新的成交和持仓，平仓单没有发，挂单都还在，请再点一次", "toast": "平仓单没发",
            }  # fmt: skip
        qty_before = position_qty(rt, prepared)
        seen_execs = {str(ex.exec_id) for ex in rt.broker.executions() or []}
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
            if desk is not None:
                desk.flatten_begin(prepared.symbol, int(prepared.con_id or 0))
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
                gone = [x for x in live_items if x["ib_order_id"] in set(cancel_res.get("cancelled") or []) and x["owner_kind"] == "engine"]
                return None, {
                    "ok": False,
                    "placed": False,
                    "status": "rejected",
                    "status_code": 409,
                    "confirmation_waived": False,
                    "draft_id": "",
                    "sheet": prepared.sheet,
                    "message": str(cancel_res.get("message") or "平仓前置自动撤单失败，已中止平仓") + cancelled_note(gone),
                    "toast": "前置撤单失败",
                }
            prepared.sheet["cancelled_orders"] = live_items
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

        # 撤单时可能已经成交了一些。挂单、成交、持仓没拉齐，就算不准还剩多少，不能平。
        if desk is not None and not desk.fresh(positions=True):
            return None, {
                "ok": False, "placed": False, "status": "rejected", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet,
                "message": "没拿到最新的成交，算不准还剩多少，平仓单没有发" + cancelled_note(list(prepared.sheet.get("cancelled_orders") or [])),
                "toast": "平仓单没发",
            }  # fmt: skip

        if desk is not None:  # 撤单那会儿又冒出来的挂单（多半是自动交易的），一起成交会平过头
            now_items, now_err = collect_contract_open_orders_strict(
                rt, symbol=prepared.symbol, sec_type=prepared.sec_type, con_id=int(prepared.con_id or 0),
                expiry=prepared.expiry, strike=float(prepared.strike or 0), right=prepared.right,
            )  # fmt: skip
            known = {item["key"] for item in live_items}
            if now_items is None or any(item["key"] not in known for item in now_items):
                return None, {
                    "ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet,
                    "message": (now_err or "刚才又多了别的挂单，平仓单没有发，请重新核对") + cancelled_note(list(prepared.sheet.get("cancelled_orders") or [])),
                    "toast": "平仓单没发",
                }  # fmt: skip

        # 撤单完成后强制重读最新净持仓，严防部分成交后超卖反手
        live_qty = position_qty(rt, prepared)
        # 成交回报常比持仓回报先到：按新成交再推算一次，两个数取小的，宁可少平不可反手。
        by_fills = qty_before + new_fill_qty(rt, prepared, seen_execs)
        if desk is not None and by_fills * qty_before <= 0 and abs(live_qty) > 1e-9:  # 按成交算已经没了，持仓却说还有：不猜
            return None, {
                "ok": False, "placed": False, "status": "conflict", "status_code": 409, "confirmation_waived": False, "draft_id": "", "sheet": prepared.sheet,
                "message": "成交和持仓对不上，平仓单没有发，请再点一次" + cancelled_note(list(prepared.sheet.get("cancelled_orders") or [])), "toast": "平仓单没发",
            }  # fmt: skip
        if by_fills * qty_before <= 0:
            live_qty = 0.0
        elif by_fills * live_qty > 0 and abs(by_fills) < abs(live_qty):
            live_qty = by_fills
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
        clamped_qty = min(int(round(float(prepared.qty or 0))), int(whole_shares(live_qty)))
        if clamped_qty <= 0:
            return None, {
                "ok": True,
                "placed": False,
                "already_flat": True,
                "status": "already_flat",
                "confirmation_waived": False,
                "draft_id": "",
                "sheet": prepared.sheet,
                "message": FRACTION_ONLY,
                "toast": "只剩碎股",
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


from ibkr_engine.trading.manual_amend import confirm_manual_order_cancel, issue_manual_cancel_token  # noqa: F401,E402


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
    include_early: bool = False,
    actor: str,
    stop_price: float | None = None,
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
            "source": "ticket",  # 和真提交时同一套订单类型，不然市价、触发单试算不了
            "stop_price": float(stop_price or limit_price),
            "sec_type": "STK",
            "con_id": int(con_id),
            "primary_exchange": primary_exchange,
            "tif": tif,
            "outside_rth": bool(outside_rth),
            "include_early": bool(include_early) and bool(outside_rth) and order_type == "LMT" and tif in {"DAY", "GTC"},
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
    from ibkr_engine.order_ticket import normalize_trading_session

    norm_rth, norm_early, _ = normalize_trading_session(data)
    outside_rth = norm_rth and order_type in {"LMT", "STP LMT"} and tif != "IOC"
    include_early = norm_early and outside_rth and order_type == "LMT" and tif in {"DAY", "GTC"} and symbol != "VWRA"

    stk_row, stk_err = rt._resolve_one_stock(symbol)
    if stk_err or stk_row is None:
        return {"ok": False, "max_qty": 0, "message": stk_err or "查不到标的合约"}
    con_id = int(stk_row.get("con_id") or 0)
    prim_exch = str(stk_row.get("primary_exchange") or "")

    q_obj = rt._book_quote(symbol)
    last_px = float(getattr(q_obj, "last", 0) or 0) if q_obj is not None else 0.0
    lmt_in = _to_float(data.get("limit_price"))
    stop_in = _to_float(data.get("stop_price"))
    if order_type in {"STP", "MIT"} and stop_in:  # 这两种没有限价，按触发价算
        lmt_in = stop_in
    ref_px = float(lmt_in) if (lmt_in is not None and lmt_in > 0 and order_type not in {"MKT", "MOC"}) else last_px
    if ref_px <= 0:
        return {"ok": False, "max_qty": 0, "message": _pmsg("max_qty.no_price")}

    pos = ticket_position(rt, symbol, sec_type="STK")
    pos_qty = float(getattr(pos, "qty", 0.0) or 0.0) if pos is not None else 0.0
    flatten_qty = int(whole_shares(pos_qty)) if ((side == "SELL" and pos_qty > 0) or (side == "BUY" and pos_qty < 0)) else 0

    st = order_ticket_status(rt)
    avail_funds = float(st.get("available_funds") or 0.0)
    acc_mode = str(getattr(rt.cfg, "account_mode", "paper") or "paper")
    cache_key = (acc_mode, symbol, side, order_type, round(ref_px, 2), int(round(pos_qty)), round(avail_funds, 0), stop_in, tif, outside_rth, include_early)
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
            include_early=include_early,
            actor=actor,
            stop_price=stop_in,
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
        include_early=include_early,
        actor=actor,
        stop_price=stop_in,
    )
    if not ok1:
        if probe_step > 1:
            probe_step = 1
            ok1, av1, err1, kind1 = _probe_whatif(rt, symbol=symbol, con_id=con_id, primary_exchange=prim_exch, side=side, qty=flatten_qty + 1, order_type=order_type, limit_price=ref_px, tif=tif, outside_rth=outside_rth, include_early=include_early, actor=actor, stop_price=stop_in)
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
            include_early=include_early,
            actor=actor,
            stop_price=stop_in,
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
    pending_same_qty: int | None = None
    try:
        pending_same_qty = int(round(sum(float(x.get("qty") or 0) for x in collect_contract_open_orders(rt, symbol=symbol, sec_type="STK", con_id=con_id) if x.get("side") == side)))
    except Exception:
        log.warning("%s 的在途数量没读到", symbol)
    msg = ""
    if max_qty <= 0:
        msg = "当前可用资金不足，最大可下单股数为 0"
        hint = msg
    elif flatten_qty > 0 and open_qty > 0:
        msg = f"含平仓 {flatten_qty} + 新开 {open_qty}"
        hint = f"{'做空' if side == 'SELL' else '做多'}保证金 ~{margin_rate_pct}% · 含{'平多' if side == 'SELL' else '平空'} {flatten_qty} + 新开 {open_qty}，最多 {max_qty}"
    else:
        pend_tail = "（在途没读到）" if pending_same_qty is None else f"（含在途 {pending_same_qty}）" if pending_same_qty else ""
        hint = f"{'做多' if side == 'BUY' else '做空'}保证金 ~{margin_rate_pct}% · 可用 ${avail_funds:,.0f}{pend_tail}，最多可{'买' if side == 'BUY' else '卖'} {max_qty}"
    res = {"ok": True, "max_qty": int(max_qty), "flatten_qty": int(flatten_qty), "open_qty": int(open_qty), "per_share_margin": round(per_share_margin, 4), "margin_rate_pct": margin_rate_pct, "pending_same_qty": pending_same_qty, "avail_at_flat": round(avail_at_flat, 2), "ref_price": round(ref_px, 4), "safety_buffer_pct": buf_pct, "short_restricted": False, "hint": hint, "message": msg}
    if pending_same_qty is None:
        return res
    with _MAX_QTY_CACHE_LOCK:
        if len(_MAX_QTY_CACHE) > 64:
            _MAX_QTY_CACHE.clear()
        _MAX_QTY_CACHE[cache_key] = (now_m, dict(res))
    return res
