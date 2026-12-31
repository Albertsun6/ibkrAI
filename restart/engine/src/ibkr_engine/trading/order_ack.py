"""订单回执分类、纸盘账号实名防呆与无锁状态确认。"""

from __future__ import annotations

import logging
import time
from typing import Any

from ibkr_engine.constants import DraftState
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.trading.ib_error_zh import format_ibkr_error_zh, format_ibkr_warnings_zh

log = logging.getLogger("ibkr_engine.order_ack")

# IBKR 纯警告/提示码（不会导致报单被交易所或网关直接拒绝）。
ORDER_WARNING_CODES = frozenset({399, 404, 434, 2109, 2161, 10349})

# 撤单成功回执码：202 = Order Canceled - reason: ...
CANCEL_OK_CODES = frozenset({202})
ERR_KIND_CANCEL_OK = "ack_cancel_ok"
ERR_KIND_CANCEL_FAIL = "ack_cancel_fail"
ERR_KIND_CANCELLED = "ack_cancelled"

# 撤单明确的失败/拒绝码。
CANCEL_FAIL_CODES = frozenset({135, 136, 161, 201, 321, 10147, 10148})

# 下单/改单明确硬拒单错误码。
PLACE_HARD_REJECT_CODES = frozenset(
    {
        103,
        104,
        105,
        106,
        107,
        109,
        110,
        111,
        113,
        114,
        115,
        116,
        117,
        118,
        119,
        120,
        121,
        122,
        123,
        124,
        125,
        126,
        129,
        131,
        133,
        135,
        136,
        141,
        147,
        151,
        161,
        200,
        201,
        203,
        303,
        311,
        321,
        325,
        355,
        388,
        392,
        401,
        402,
        403,
        412,
        435,
        436,
        437,
        463,
        10043,
        10147,
        10148,
        10150,
        10268,
        10269,
        10287,
    }
)
AMEND_HARD_REJECT_CODES = PLACE_HARD_REJECT_CODES

_INFO_NON_ORDER_CODES = frozenset({300, 322, 354, 365, 366, 10168, 10186})
_PAPER_PREFIXES = ("DU", "DF")


def _in_hard_order_range(code: int) -> bool:
    if code in ORDER_WARNING_CODES or code in _INFO_NON_ORDER_CODES:
        return False
    if code in PLACE_HARD_REJECT_CODES:
        return True
    if 103 <= code <= 164 or 311 <= code <= 499:
        return True
    if 10000 <= code < 11000:
        return True
    return False


def classify_order_error(code: int, message: str = "", *, action: str = "place") -> str:
    """将 IBKR error(reqId, code, message) 归类为 cancel_ok / cancel_fail / warning / reject / cancelled / info。"""
    c = int(code or 0)
    act = str(action or "place").strip().lower()
    if c <= 0:
        return "info"
    if c in ORDER_WARNING_CODES:
        return "warning"
    if c >= 2000 and c < 10000:
        return "info"
    if act == "cancel":
        if c in CANCEL_OK_CODES:
            return ERR_KIND_CANCEL_OK
        if c in CANCEL_FAIL_CODES or _in_hard_order_range(c):
            return ERR_KIND_CANCEL_FAIL
        return "info"
    if c == 202:
        if act == "amend":
            return ERR_KIND_CANCELLED
        return "reject" if act == "place" else "info"
    if act == "amend":
        if c in AMEND_HARD_REJECT_CODES or _in_hard_order_range(c):
            return "reject"
        return "info"
    if act == "whatif":
        if _in_hard_order_range(c) or (0 < c < 2000 and c not in _INFO_NON_ORDER_CODES):
            return "reject"
        return "info"
    if c in PLACE_HARD_REJECT_CODES or _in_hard_order_range(c):
        return "reject"
    return "info"


def _unwrap_broker(broker: Any) -> Any:
    """解开 SafeBroker / AllowlistedClient 外层包装，取回真实底层 broker。"""
    cur = broker
    seen: set[int] = set()
    for _ in range(8):
        if cur is None or id(cur) in seen:
            break
        seen.add(id(cur))
        if type(cur).__name__ not in {"SafeBroker", "AllowlistedClient"}:
            break
        try:
            nxt = object.__getattribute__(cur, "_inner")
        except Exception:
            break
        if nxt is None or nxt is cur:
            break
        cur = nxt
    return cur


def is_real_ibapi_broker(broker: Any) -> bool:
    """判断传入对象是否为真实 IbapiBroker（支持 SafeBroker 外层包装；FakeBroker 返回 False）。"""
    inner = _unwrap_broker(broker)
    if inner is None:
        return False
    try:
        from ibkr_engine.ib.ibapi_session import IbapiBroker

        return isinstance(inner, IbapiBroker)
    except Exception:
        return type(inner).__name__ == "IbapiBroker"


def paper_account_guard_error(cfg: Any, broker: Any) -> str | None:
    """paper 模式下运行时硬校验 Gateway managedAccounts 必须全为 DU/DF 纸盘账号。

    跟随账户的新安装两个方向都核对：认不出、或和当前账本不是一种账户，一律拒绝。
    单由下单程序发时，看它登录的是哪种账户，不看合天自己的连接。
    """
    if getattr(type(broker), "hands_to_orderd", False):
        return broker.guard_error(str(cfg.account_mode)) or None
    if getattr(cfg, "follow_account", False) is True:
        from ibkr_engine.account_ledger import follow_guard_error

        return follow_guard_error(cfg, _unwrap_broker(broker))
    if not bool(getattr(cfg, "is_paper", True)):
        return None
    inner = _unwrap_broker(broker)
    real_ib = is_real_ibapi_broker(inner)
    if not real_ib and not bool(getattr(inner, "enforce_paper_account_guard", False)):
        return None
    if real_ib and callable(getattr(inner, "is_connected", None)) and not bool(inner.is_connected()):
        return _pmsg("guard.paper_not_connected")
    fn = getattr(inner, "managed_accounts", None)
    raw = list(fn() or []) if callable(fn) else []
    accounts = [str(item or "").strip().upper() for item in raw if str(item or "").strip()]
    if not accounts:
        return _pmsg("guard.paper_no_accounts")
    bad = [acct for acct in accounts if not acct.startswith(_PAPER_PREFIXES)]
    if bad:
        return (
            f"当前配置为模拟盘(paper)，但连接的 Gateway 返回非纸盘账号 {', '.join(accounts)}，"
            "拒绝提交！请检查 IB Gateway 登录账户与 4002 端口"
        )
    return None


def paper_non_live_quote_allowed(cfg: Any, broker: Any) -> bool:
    """仅当 paper 模式显式开启 paper_allow_non_live_quote 且确认连在 DU/DF 纸盘账号时才放行非实时行情。"""
    if not bool(getattr(cfg, "is_paper", False)):
        return False
    if not bool(getattr(cfg, "paper_allow_non_live_quote", False)):
        return False
    return paper_account_guard_error(cfg, broker) is None


def _dedupe_warnings(*groups: Any) -> list[str]:
    out: list[str] = []
    for grp in groups:
        for item in grp or []:
            txt = str(item or "").strip()
            if txt and txt not in out:
                out.append(txt)
    return out


def order_gone_cancelled(book: Any, order_id: int, client_id: int) -> bool:
    """盈透已经报了「已撤」。查不到或状态不明都不算。别的程序会用同一个单号，编号也要对上。"""
    try:
        rows = list(book.open_orders() or [])
    except Exception:
        return False
    return any(
        int(getattr(o, "ib_order_id", 0) or 0) == order_id and int(getattr(o, "client_id", 0) or 0) == client_id and str(getattr(o, "status", "") or "") in {"Cancelled", "ApiCancelled"}
        for o in rows
    )


def wait_cancelled(book: Any, order_id: int, client_id: int, timeout_sec: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while not order_gone_cancelled(book, order_id, client_id):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def arm_order_ack(broker: Any, client: Any, order_id: int, action: str = "place") -> None:
    """在发包前注册回执监听器（FakeBroker 无该方法时安全跳过）。"""
    for obj in (broker, client):
        fn = getattr(obj, "expect_order_ack", None)
        if callable(fn):
            fn(int(order_id), action)
            return


def disarm_order_ack(broker: Any, client: Any, order_id: int) -> None:
    """本地发送抛错时清理未发出的回执监听器。"""
    for obj in (broker, client):
        fn = getattr(obj, "clear_order_ack", None)
        if callable(fn):
            fn(int(order_id))
            return


def arm_order_acks(broker: Any, client: Any, order_ids: list[int]) -> None:
    for oid in order_ids:
        arm_order_ack(broker, client, int(oid), "place")


def disarm_order_acks(broker: Any, client: Any, order_ids: list[int]) -> None:
    for oid in order_ids:
        disarm_order_ack(broker, client, int(oid))


def _child_rejects(broker: Any, store: Any, draft_id: str, child_ids: list[int], timeout_sec: float) -> tuple[list[str], list[str]]:
    """止盈、止损单的回执：被拒的列出来，原因记到草稿上。没等到回执不算被拒，另外列出来。"""
    from ibkr_engine.trading.bracket import read_record

    draft = store.get_draft(draft_id)
    record = (read_record(store.conn, draft) if draft is not None else None) or {}
    out: list[str] = []
    quiet: list[str] = []
    for oid in child_ids:
        ack = broker.wait_order_ack(int(oid), timeout=timeout_sec) or {}
        why = str(ack.get("hard_reject") or "").strip()
        name = "止损单" if int((record.get("stop_loss") or {}).get("order_id") or 0) == int(oid) else "止盈单"
        if not why:
            if not ack.get("accepted"):
                quiet.append(f"{name}盈透还没确认")
            continue
        out.append(f"{name}被盈透拒了：{format_ibkr_error_zh(why, bare=True)}")
    if out and draft is not None:
        store.set_extra(draft_id, {**(draft.extra or {}), "child_reject": out})
    return out, quiet


def _lost(broker: Any, order_id: int) -> bool:
    """写出去了却断了线，下单程序已经记成说不清。写进网线不等于盈透收到。"""
    return getattr(type(broker), "hands_to_orderd", False) and broker.lost(int(order_id))


def finalize_place_ack(
    broker: Any,
    store: Any,
    *,
    draft_id: str,
    order_id: int,
    actor: str,
    channel: str,
    outcome_dict: dict[str, Any],
    timeout_sec: float = 3.0,
    child_ids: list[int] | None = None,
) -> dict[str, Any]:
    """在全局提交锁之外等待 IBKR 对新单的首次回执；明确硬拒单才回退，超时绝不误撤。"""
    result = dict(outcome_dict)
    if not result.get("ok") or result.get("status") != "submitted" or int(order_id or 0) <= 0:
        return result
    wait_fn = getattr(broker, "wait_order_ack", None)
    if not callable(wait_fn):
        return result
    ack = wait_fn(int(order_id), timeout=timeout_sec)
    if not isinstance(ack, dict):
        return result

    warnings = _dedupe_warnings(result.get("warnings"), ack.get("warnings"))
    result["warnings"] = format_ibkr_warnings_zh(warnings)
    hard_reject = str(ack.get("hard_reject") or "").strip()
    if hard_reject:
        cur = store.get_draft(draft_id)
        if (
            cur is not None
            and cur.state in {DraftState.SUBMITTING, DraftState.SUBMITTED}
            and float(cur.filled_qty or 0.0) <= 0.0
        ):
            try:
                store.transition(draft_id, DraftState.CANCELLED, f"IB 拒单：{hard_reject}", ib_order_id=int(order_id))
            except Exception:
                log.exception("IB 硬拒单回退草稿状态失败 draft=%s", draft_id)
            fresh = store.get_draft(draft_id)
            if fresh is not None:
                extra = dict(fresh.extra or {})
                extra["reject_reason"] = hard_reject
                extra["ack_state"] = "rejected"
                try:
                    store.set_extra(draft_id, extra)
                except Exception:
                    log.exception("写入拒单原因失败 draft=%s", draft_id)
        store.audit(actor, "place_ack_reject", detail=f"{draft_id}:oid={order_id}:{hard_reject}")
        result["ok"] = False
        result["status"] = "rejected"
        result["message"] = f"IBKR 拒单：{format_ibkr_error_zh(hard_reject, bare=True)}"
        result["ack_state"] = "rejected"
        result["reject_reason"] = hard_reject
        return result

    if bool(ack.get("accepted")):
        cur = store.get_draft(draft_id)
        if cur is not None and cur.state == DraftState.SUBMITTING:
            try:
                store.transition(draft_id, DraftState.SUBMITTED, f"ack accepted {channel}", ib_order_id=int(order_id))
            except Exception:
                log.exception("promote SUBMITTING->SUBMITTED 失败 draft=%s", draft_id)
        obs = ack.get("observed") or {}
        if obs.get("status"):
            result["ib_status"] = str(obs["status"])
        result["ack_state"] = "accepted"
        result["message"] = _pmsg("submit.ack_accepted")
        rejected, quiet = _child_rejects(broker, store, draft_id, child_ids or [], timeout_sec)
        if rejected or quiet:
            result["child_reject"] = True
            result["message"] = f"主单已挂，但{'；'.join([*rejected, *quiet])}。" + ("请尽快补挂或撤掉主单" if rejected else "请在挂单里核对")
            store.audit(actor, "child_ack_reject", detail=f"{draft_id}:{result['message']}")
        return result

    # 没回执不等于没发出去，也可能丢在路上：交给自动对账，盈透那边查到就算提交了，确认没有才作废。
    cur = store.get_draft(draft_id)
    if cur is not None and cur.state in {DraftState.SUBMITTING, DraftState.SUBMITTED}:
        from ibkr_engine.trading.reconcile import mark_submit_reconcile_required

        mark_submit_reconcile_required(
            store, draft_id, order_id=int(order_id), actor=actor, channel=channel,
            credential={"confirmed_at": (cur.extra or {}).get("submitted_at")}, error="没等到回执", broker=broker, reason="ack_timeout",
        )
    result["warnings"] = _dedupe_warnings(warnings, [_pmsg("submit.ack_pending", sec=int(timeout_sec))])
    result["ack_state"] = "pending_ack"
    if _lost(broker, order_id):
        result.update(ok=False, status="reconcile_required", message=f"发没发出去说不清（#{int(order_id)}）：连接断了。已锁定防重发，正在和盈透核对")
        store.audit(actor, "place_ack_lost", detail=f"{draft_id}:oid={order_id}")
    return result


def finalize_amend_ack(
    broker: Any,
    store: Any,
    *,
    draft_id: str,
    order_id: int,
    actor: str,
    outcome_dict: dict[str, Any],
    prev_extra: dict[str, Any] | None = None,
    expected_limit: float | None = None,
    expected_stop: float | None = None,
    expected_qty: float | None = None,
    amended_role: str = "parent",
    prev_leg: dict[str, Any] | None = None,
    prev_qty: float | None = None,
    prev_notional: float | None = None,
    timeout_sec: float = 3.0,
) -> dict[str, Any]:
    """在操作锁之外等待改单回执；若被 IBKR 拒绝则恢复票据展示价并刷新真实挂单。"""
    result = dict(outcome_dict)
    if not result.get("ok") or result.get("status") != "amended" or int(order_id or 0) <= 0:
        return result
    wait_fn = getattr(broker, "wait_order_ack", None)
    if not callable(wait_fn):
        return result
    ack = wait_fn(int(order_id), timeout=timeout_sec)
    if not isinstance(ack, dict):
        return result

    warnings = _dedupe_warnings(result.get("warnings"), ack.get("warnings"))
    result["warnings"] = format_ibkr_warnings_zh(warnings)
    hard_reject = str(ack.get("hard_reject") or "").strip()
    cancelled = any(str(err.get("kind") or "") == ERR_KIND_CANCELLED for err in ack.get("errors") or [])
    if hard_reject or cancelled:
        if prev_extra is not None or prev_leg is not None:
            try:
                from contextlib import nullcontext
                from ibkr_engine.db import transaction

                lock = getattr(store, "_token_lock", None) or nullcontext()
                tx = transaction(store.conn) if hasattr(store, "conn") else nullcontext()
                with lock:
                    with tx:
                        cur = store.get_draft(draft_id)
                        if cur is not None:
                            restored = dict(cur.extra or {})
                            role_norm = str(amended_role or "parent").strip().lower()
                            if role_norm == "parent":
                                if prev_extra is not None:
                                    for k in ("amended_limit", "stop_price"):
                                        if k in prev_extra:
                                            restored[k] = prev_extra[k]
                                        else:
                                            restored.pop(k, None)
                                store.set_extra(draft_id, restored)
                                if prev_qty is not None and prev_notional is not None and hasattr(store, "set_draft_qty"):
                                    if expected_qty is None or abs(float(cur.qty) - float(expected_qty)) < 1e-6:
                                        store.set_draft_qty(draft_id, prev_qty, prev_notional)
                            else:
                                if prev_extra is not None:
                                    for k in ("amended_leg", "amended_leg_limit", "amended_leg_stop"):
                                        if k in prev_extra:
                                            restored[k] = prev_extra[k]
                                        else:
                                            restored.pop(k, None)
                                want = "stop" if role_norm == "stop_loss" else role_norm
                                if prev_leg is not None and isinstance(restored.get("legs"), list):
                                    next_legs = []
                                    for it in restored["legs"]:
                                        if isinstance(it, dict) and it.get("role") in {want, role_norm}:
                                            qty_matches = expected_qty is None or abs(float(it.get("qty") or 0) - float(expected_qty)) < 1e-6
                                            lmt_matches = expected_limit is None or abs(float(it.get("limit_price") or 0) - float(expected_limit)) < 1e-4
                                            next_legs.append(dict(prev_leg) if (qty_matches and lmt_matches) else it)
                                        else:
                                            next_legs.append(it)
                                    restored["legs"] = next_legs
                                store.set_extra(draft_id, restored)
            except Exception:
                log.exception("恢复改单前 extra 失败 draft=%s", draft_id)
        req_open = getattr(broker, "request_open_orders", None)
        if callable(req_open):
            try:
                req_open(force=True)
            except Exception:
                pass
        reason = hard_reject or "原委托已被 IBKR 撤消，无法改价"
        store.audit(actor, "amend_ack_reject", detail=f"{draft_id}:oid={order_id}:{reason}")
        result["ok"] = False
        result["status"] = "cancelled" if cancelled and not hard_reject else "rejected"
        result["message"] = reason if cancelled and not hard_reject else f"改单被 IBKR 拒绝：{format_ibkr_error_zh(reason, bare=True)}"
        result["ack_state"] = "rejected"
        return result

    obs = ack.get("observed") or {}
    if bool(ack.get("accepted")):
        obs_lmt = obs.get("limit_price")
        obs_aux = obs.get("aux_price")
        obs_qty = obs.get("qty")
        if expected_limit is not None and obs_lmt is not None and abs(float(obs_lmt) - float(expected_limit)) > 1e-3:
            warnings = _dedupe_warnings(
                warnings,
                [f"IBKR 回传限价 {float(obs_lmt):g} 与申请值 {float(expected_limit):g} 不一致，请核对"],
            )
            result["warnings"] = warnings
        if expected_stop is not None and obs_aux is not None and abs(float(obs_aux) - float(expected_stop)) > 1e-3:
            warnings = _dedupe_warnings(
                warnings,
                [f"IBKR 回传触发价 {float(obs_aux):g} 与申请值 {float(expected_stop):g} 不一致，请核对"],
            )
            result["warnings"] = warnings
        qty_mismatch = False
        if expected_qty is not None and obs_qty is not None and abs(float(obs_qty) - float(expected_qty)) > 1e-3:
            qty_mismatch = True
            warnings = _dedupe_warnings(
                warnings,
                [f"IBKR 回传数量 {float(obs_qty):g} 与申请值 {float(expected_qty):g} 不一致，请核对"],
            )
            result["warnings"] = warnings
            try:
                from ibkr_engine.trading.reconcile import mark_pending_op_reconcile

                mark_pending_op_reconcile(
                    store,
                    draft_id,
                    op="amend",
                    order_id=order_id,
                    error=f"qty_mismatch:observed={float(obs_qty):g},expected={float(expected_qty):g}",
                    ts=store._now() if hasattr(store, "_now") else "",
                    broker=broker,
                    expected_lmt=expected_limit,
                    expected_stp=expected_stop,
                    expected_qty=float(obs_qty),
                    orig_qty=float(expected_qty),
                    role=str(amended_role or "parent"),
                )
            except Exception:
                log.exception("记录数量不一致待核对状态失败 draft=%s oid=%s", draft_id, order_id)
            req_open = getattr(broker, "request_open_orders", None)
            if callable(req_open):
                try:
                    req_open(force=True)
                except Exception:
                    pass
        result["qty_mismatch"] = qty_mismatch
        result["ack_state"] = "mismatch_reconcile" if qty_mismatch else "accepted"
        result["observed_limit_price"] = obs_lmt
        result["observed_aux_price"] = obs_aux
        result["observed_qty"] = obs_qty
        base_msg = str(result.get("message") or "已改单").strip()
        if "IBKR" not in base_msg:
            result["message"] = f"{base_msg}（IBKR 已确认）"
        return result

    result["warnings"] = _dedupe_warnings(warnings, [_pmsg("submit.amend_pending", sec=int(timeout_sec))])
    result["ack_state"] = "pending_ack"
    if _lost(broker, order_id):
        result["message"] = "改没改成说不清：连接断了，请看挂单上的价"
    return result


def finalize_cancel_ack(
    broker: Any,
    store: Any,
    *,
    draft_id: str,
    order_id: int,
    actor: str,
    channel: str,
    outcome_dict: dict[str, Any],
    targets: list[int] | None = None,
    parent_filled: bool = False,
    parent_id: int = 0,
    timeout_sec: float = 3.0,
) -> dict[str, Any]:
    """在操作锁之外等待撤单 202/Cancelled 回执；拒绝假定已撤单，失败时刷新真挂单。"""
    result = dict(outcome_dict)
    sent_ids = [int(x) for x in (targets or ([order_id] if int(order_id or 0) > 0 else [])) if int(x) > 0]
    wait_id = int((0 if parent_filled else parent_id) or (sent_ids[0] if sent_ids else 0) or int(order_id or 0))
    if not result.get("ok") or result.get("status") not in {"cancelled", "cancel_sent"} or wait_id <= 0:
        return result
    wait_fn = getattr(broker, "wait_order_ack", None)
    if not callable(wait_fn):
        return result
    ack = wait_fn(wait_id, timeout=timeout_sec)
    if not isinstance(ack, dict):
        return result

    warnings = _dedupe_warnings(result.get("warnings"), ack.get("warnings"))
    result["warnings"] = format_ibkr_warnings_zh(warnings)
    cancel_fail = str(ack.get("ack_cancel_fail") or "").strip()
    if cancel_fail:
        req_open = getattr(broker, "request_open_orders", None)
        if callable(req_open):
            try:
                req_open(force=True)
            except Exception:
                pass
        store.audit(actor, "cancel_ack_reject", detail=f"{draft_id}:oid={wait_id}:{cancel_fail}")
        result["ok"] = False
        result["status"] = "rejected"
        result["message"] = f"撤单被 IBKR 拒绝：{format_ibkr_error_zh(cancel_fail, bare=True)}"
        result["ack_state"] = "rejected"
        return result

    if bool(ack.get("ack_cancel_ok")):
        cur = store.get_draft(draft_id)
        if not parent_filled and cur is not None and cur.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL}:
            try:
                store.transition(draft_id, DraftState.CANCELLED, f"cancel ack {channel}", ib_order_id=wait_id)
            except Exception:
                log.exception("撤单确认落库 CANCELLED 失败 draft=%s", draft_id)
        from ibkr_engine.trading.bracket import mark_legs_cancel_sent

        if sent_ids:
            try:
                mark_legs_cancel_sent(store, draft_id, sent_ids)
            except Exception:
                log.exception("标记子腿撤单状态失败 draft=%s", draft_id)
        result["status"] = "cancelled"
        result["ack_state"] = "accepted"
        base_msg = str(result.get("message") or "已撤单").strip()
        if "IBKR" not in base_msg:
            result["message"] = f"{base_msg}（IBKR 已确认）"
        req_open = getattr(broker, "request_open_orders", None)
        if callable(req_open):
            try:
                req_open(force=True)
            except Exception:
                log.exception("撤单确认后刷新活动挂单失败 draft=%s oid=%s", draft_id, wait_id)
        return result

    req_open = getattr(broker, "request_open_orders", None)
    if callable(req_open):
        try:
            req_open(force=True)
        except Exception:
            pass
    result["status"] = "cancel_sent"
    result["ack_state"] = "pending_ack"
    result["message"] = _pmsg("submit.cancel_sent")
    result["warnings"] = _dedupe_warnings(warnings, [_pmsg("submit.cancel_pending", sec=int(timeout_sec))])
    return result
