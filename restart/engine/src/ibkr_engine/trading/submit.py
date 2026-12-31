"""双通道确认后的唯一报单入口。

面板「确认下单」和炒股小助的 confirm_and_submit 都进 submit_confirmed_draft。
这里只检查、造单，把整组单交给下单程序（ibkr_engine.orderd）；合天自己不发单。
没有有效凭证、交易开关没开、或草稿不合格时，不会交出去。不碰出入金、转账、账户权限。
"""

from __future__ import annotations

import json
import logging
import math
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.safe_client import OrderSubmitForbidden
from ibkr_engine.order_policy import apply_order_policy
from ibkr_engine.prompts import msg as _pmsg
from ibkr_engine.risk import check_risk
from ibkr_engine.state_machine import EngineStore
from ibkr_engine.trading.ib_error_zh import format_ibkr_error_zh, format_ibkr_warnings_zh, translate_ibkr_error
from ibkr_engine.orderd import ledger as L
from ibkr_engine.orderd.client import new_command_id
from ibkr_engine.trading import handover
from ibkr_engine.trading.order_ack import order_gone_cancelled, paper_account_guard_error, paper_non_live_quote_allowed, wait_cancelled
from ibkr_engine.trading.order_checks import (
    DONE_ORDER_STATUS, NON_AMENDABLE_TYPES, book_orders_strict, bracket_cancel_plan,
    build_policy_spec as _policy_spec, credential_error as _credential_error,
    deviation_reason, manual_order_reject as _manual_order_reject,
    no_live_quote_note as _no_live_quote_note, parent_already_filled, quantize_order_price, still_working,
    submit_log_params as _params, verify_amend_outbound_parity,
)
from ibkr_engine.trading.reconcile import (
    mark_pending_op_reconcile, mark_submit_reconcile_required, record_pending_manual_op,
)

# 交给下单程序以后，这两种不算发出去了：账上写明没发、发到一半说不清。
_NOT_OUT = (L.NOT_SENT, L.UNSURE)

try:
    from ibapi.const import UNSET_DOUBLE as _UNSET_DOUBLE
    from ibapi.contract import Contract as _IbContract
    from ibapi.order import Order as _IbOrder
except Exception:  # pragma: no cover
    _UNSET_DOUBLE = 1.7976931348623157e308
    _IbContract = object
    _IbOrder = object

# 没有新鲜行情时不拒绝提交，但要让确认的人看见这句话。
# 这是「无现价改用历史参考价」的提交侧，和草稿侧的参考价是同一件事，可以单独撤掉。
NO_LIVE_QUOTE_NOTE = _pmsg("guard.no_live_quote")

log = logging.getLogger("ibkr_engine.submit")
_CONFIRM_LOCK = threading.Lock()

OWNED_STATES = frozenset({DraftState.SUBMITTED, DraftState.PARTIAL_FILL})
MANUAL_ORDER_ZH = "这是手动单，不能在面板或助手里撤单、改价。请到 IBKR 网页、App 或 TWS 里处理。"


@dataclass
class SubmitPermit:
    """造单时用：是哪张草稿、做什么、单号多少（新单的单号由下单程序领，这里填 0）。"""

    draft_id: str
    action: str
    order_id: int
    trading_enabled: bool
    ok: bool = True
    channel: str = ""


@dataclass
class SubmitOutcome:
    ok: bool
    status: str
    message: str
    order_id: int | None = None
    warnings: list[str] | None = None
    margin: str = ""
    need_ack: bool = False
    meta: dict[str, Any] | None = None


def _ib_qty(value: Any) -> Decimal:
    q = Decimal(str(float(value or 0.0)))
    if q == q.to_integral_value():
        return Decimal(int(q))
    txt = format(q, "f").rstrip("0").rstrip(".")
    return Decimal(txt or "0")


class OutboundOrder(_IbOrder):
    """送给客户端的订单对象。继承 ibapi 的 Order，编码时才有全部字段。不填账户号。"""

    def __init__(self) -> None:
        super().__init__()
        self.action, self.orderType, self.totalQuantity = "BUY", "LMT", 0.0
        self.lmtPrice = self.auxPrice = self.trailingPercent = self.trailStopPrice = self.lmtPriceOffset = _UNSET_DOUBLE
        self.tif, self.goodTillDate = "DAY", ""
        self.outsideRth = self.includeOvernight = self.includeEarly = self.transmit = self.whatIf = False
        self.orderRef, self.parentId, self.ocaGroup, self.ocaType = "", 0, "", 0
        self.conditions, self.conditionsCancelOrder, self.conditionsIgnoreRth = [], False, False
        self.conditionsIncludeEarly = False
        # 9.81 默认这两项为 True，Gateway 会报 10268/10269。10.50 已从 Order 删掉，不再编码。
        for attr in ("eTradeOnly", "firmQuoteOnly"):
            if hasattr(self, attr):
                setattr(self, attr, False)
        self.account = ""


class OutboundContract(_IbContract):
    """送给客户端的合约对象。继承 ibapi 的 Contract，编码时才有 primaryExchange 等字段。"""

    def __init__(self, draft) -> None:
        super().__init__()
        extra = draft.extra or {}
        sec_type = str(extra.get("sec_type") or "STK").upper()
        self.symbol = str(draft.symbol or "").upper().replace(".", " ")
        self.conId = int(draft.con_id)
        self.secType = sec_type
        self.exchange = extra.get("exchange") or "SMART"
        self.currency = extra.get("currency") or "USD"
        self.lastTradeDateOrContractMonth = str(extra.get("expiry") or "")
        self.strike = float(extra.get("strike") or 0) if sec_type == "OPT" else 0.0
        self.right = str(extra.get("right") or "").upper() if sec_type == "OPT" else ""
        raw_mult = extra.get("multiplier")
        if sec_type == "OPT":
            self.multiplier = str(int(raw_mult or 100))
        elif raw_mult not in (None, "", 0, 1, "1", 1.0, "1.0"):
            self.multiplier = str(raw_mult)
        else:
            self.multiplier = ""
        self.tradingClass = str(extra.get("trading_class") or "")
        self.primaryExchange = "" if sec_type == "OPT" else str(extra.get("primary_exchange") or "")
        if not hasattr(self, "localSymbol"):
            self.localSymbol = str(extra.get("local_symbol") or "")


def _utcnow(moment: datetime | None = None) -> datetime:
    if moment is None:
        return datetime.now(timezone.utc)
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def resolve_order_client(broker: Any) -> Any:
    """只认下单程序的接头。合天自己的连接只看不发，没接上就不下。"""
    if getattr(type(broker), "hands_to_orderd", False):
        return broker
    raise NoOrderDesk


class NoOrderDesk(OrderSubmitForbidden):
    def __init__(self) -> None:
        RuntimeError.__init__(self, "下单程序没接上，没发出去")
        self.method = "no-order-desk"


def _log_submit(
    store: EngineStore,
    *,
    draft_id: str,
    actor: str,
    channel: str,
    action: str,
    params: dict,
    order_id: int | None,
    status: str,
    detail: str,
    audit_meta: dict[str, Any] | None = None,
) -> None:
    merged = dict(params or {})
    if audit_meta:
        merged.update(audit_meta)
    clean = {
        k: v
        for k, v in merged.items()
        if "account" not in str(k).lower() and k != "confirm_token"
    }
    with store.conn:
        store.conn.execute(
            """
            INSERT INTO submit_log(draft_id, at, actor, channel, action, params_json, ib_order_id, status, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft_id,
                store.clock.now_utc().isoformat(),
                actor,
                channel,
                action,
                json.dumps(clean, ensure_ascii=False),
                order_id,
                status,
                detail,
            ),
        )


_TICKET_SOURCES = frozenset({"ticket", "voice_ticket"})
_EXTENDED_STK_TYPES = frozenset({"LMT", "MKT", "STP", "STP LMT", "LIT", "MIT", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"})
_EXTENDED_OPT_TYPES = frozenset({"LMT", "STP LMT", "LIT", "TRAIL LIMIT"})


def _build_order(draft, permit: SubmitPermit) -> OutboundOrder:
    extra = draft.extra or {}
    source = str(extra.get("source") or "")
    sec_type = str(extra.get("sec_type") or "STK").upper()
    is_direct_panel = bool(extra.get("from_order_page")) or source in _TICKET_SOURCES
    order = OutboundOrder()
    order.action = draft.side
    order.orderType = str(draft.order_type or "LMT").upper()
    order.totalQuantity = _ib_qty(draft.qty)
    order.tif = str(extra.get("tif") or "DAY").upper()
    if order.tif == "GTD" and extra.get("good_till_date"):
        order.goodTillDate = str(extra["good_till_date"])
    order.outsideRth = bool(extra.get("outside_rth")) and sec_type != "OPT"
    order.includeOvernight = bool(extra.get("include_overnight")) and sec_type != "OPT"
    order.includeEarly = bool(extra.get("include_early")) and sec_type != "OPT" and order.orderType == "LMT" and order.tif in {"DAY", "GTC"}
    if order.includeEarly:
        order.outsideRth = True
    order.orderRef = permit.draft_id
    if permit.action == "whatif":
        # 官方：whatIf 的 transmit 必须为真，否则错误 413。whatIf 为真时不会送到交易所。
        order.whatIf = True
        order.transmit = True
    else:
        order.whatIf = False
        order.transmit = True
    allowed = (
        (_EXTENDED_OPT_TYPES if sec_type == "OPT" else _EXTENDED_STK_TYPES)
        if is_direct_panel
        else frozenset({"LMT", "STP LMT"})
    )
    if order.orderType not in allowed:
        raise OrderSubmitForbidden("order-type")

    if order.orderType == "LMT":
        order.lmtPrice = float(draft.limit_price or 0)
        order.auxPrice = _UNSET_DOUBLE
    elif order.orderType == "MKT":
        order.lmtPrice = _UNSET_DOUBLE
        order.auxPrice = _UNSET_DOUBLE
        order.outsideRth = False
    elif order.orderType in {"STP LMT", "LIT"}:
        order.lmtPrice = float(draft.limit_price or 0)
        order.auxPrice = float(extra.get("stop_price") or 0)
    elif order.orderType in {"STP", "MIT"}:
        order.lmtPrice = _UNSET_DOUBLE
        order.auxPrice = float(extra.get("stop_price") or 0)
        if order.orderType == "STP":
            order.outsideRth = False
    elif order.orderType == "TRAIL":
        order.lmtPrice = _UNSET_DOUBLE
        order.outsideRth = False
        if extra.get("trailing_percent") not in (None, ""):
            order.trailingPercent = float(extra["trailing_percent"])
            order.auxPrice = _UNSET_DOUBLE
        else:
            order.auxPrice = float(extra.get("trail_amount") or 0.0)
            order.trailingPercent = _UNSET_DOUBLE
        trail_stop = extra.get("trail_stop_price")
        if trail_stop in (None, ""):
            trail_stop = extra.get("stop_price")
        if trail_stop not in (None, ""):
            order.trailStopPrice = float(trail_stop)
    elif order.orderType == "TRAIL LIMIT":
        # IB 规则：lmtPriceOffset 与 lmtPrice 互斥，trailingPercent 与 auxPrice 互斥。
        order.lmtPrice = _UNSET_DOUBLE
        order.outsideRth = False
        raw_offset = extra.get("lmt_price_offset")
        if raw_offset in (None, ""):
            raw_offset = extra.get("limit_offset")
        order.lmtPriceOffset = float(raw_offset or 0.0)
        if extra.get("trailing_percent") not in (None, ""):
            order.trailingPercent = float(extra["trailing_percent"])
            order.auxPrice = _UNSET_DOUBLE
        else:
            order.auxPrice = float(extra.get("trail_amount") or 0.0)
            order.trailingPercent = _UNSET_DOUBLE
        trail_stop = extra.get("trail_stop_price")
        if trail_stop in (None, ""):
            trail_stop = extra.get("stop_price")
        if trail_stop not in (None, ""):
            order.trailStopPrice = float(trail_stop)
    elif order.orderType == "MOC":
        order.tif = "DAY"
        order.outsideRth = False
        order.lmtPrice = _UNSET_DOUBLE
        order.auxPrice = _UNSET_DOUBLE
    elif order.orderType == "LOC":
        order.tif = "DAY"
        order.outsideRth = False
        order.lmtPrice = float(draft.limit_price or 0)
        order.auxPrice = _UNSET_DOUBLE

    raw_conditions = list(extra.get("conditions") or [])
    if raw_conditions:
        from ibkr_engine.trading.conditions import compile_ib_conditions
        order.conditions = compile_ib_conditions(raw_conditions)
        order.conditionsCancelOrder = bool(extra.get("conditions_cancel_order"))
        order.conditionsIgnoreRth = bool(extra.get("conditions_ignore_rth"))
        order.conditionsIncludeEarly = bool(extra.get("conditions_include_early")) and sec_type != "OPT"
    from ibkr_engine.order_algo import apply_algo_to_ib_order
    apply_algo_to_ib_order(order, extra, is_child=False)
    return order


WHATIF_TIMEOUT_SEC = 8.0


def _preview(desk: Any, draft_id: str, contract: Any, order: OutboundOrder) -> tuple[int | None, dict[str, Any] | None, str]:
    """试算一张。返回试算单号、结果、没问出去的原因。"""
    handed = desk.place(new_command_id(), draft_id, [(contract, order, None)], whatif=True)
    oid = handed.order_ids[0] if handed.order_ids else None
    if handed.sure_unsent or oid is None:
        return oid, None, handed.note or "没发出去"
    return oid, desk.wait_what_if(oid, WHATIF_TIMEOUT_SEC), ""


def _build_leg_order(draft, permit: SubmitPermit, leg: dict, *, parent_id: int = 0, oca: str = "", oca_type: int = 0, transmit: bool = True) -> OutboundOrder:
    extra = draft.extra or {}
    sec_type = str(extra.get("sec_type") or "STK").upper()
    order = OutboundOrder()
    order.action = leg["side"]
    order.orderType = leg["order_type"]
    order.totalQuantity = _ib_qty(leg["qty"])
    order.lmtPrice = float(leg["limit_price"])
    if leg.get("stop_price"):
        order.auxPrice = float(leg["stop_price"])
    order.tif = str(extra.get("tif") or "DAY").upper()
    if int(parent_id or 0) != 0 and order.tif == "OPG":
        raise OrderSubmitForbidden("child-leg-opg-forbidden")
    if order.tif == "GTD" and extra.get("good_till_date"):
        order.goodTillDate = str(extra["good_till_date"])
    if int(parent_id or 0) == 0 and str(leg.get("role") or "") == "parent":
        order.outsideRth = bool(extra.get("outside_rth")) and sec_type != "OPT"
        order.includeEarly = bool(extra.get("include_early")) and sec_type != "OPT" and order.orderType == "LMT" and order.tif in {"DAY", "GTC"}
        if order.includeEarly:
            order.outsideRth = True
    else:
        order.outsideRth = bool(leg.get("outside_rth")) and sec_type != "OPT"
        order.includeEarly = bool(leg.get("include_early")) and str(leg.get("role") or "").strip().lower() not in {"stop", "stop_loss"} and sec_type != "OPT" and order.orderType == "LMT" and order.tif in {"DAY", "GTC"}
    order.orderRef = permit.draft_id
    if permit.action == "whatif":
        order.whatIf = True
        order.transmit = True
        order.parentId = 0
        order.ocaGroup = ""
        order.ocaType = 0
    else:
        order.whatIf = False
        order.transmit = transmit
        order.parentId = int(parent_id or 0)
        order.ocaGroup = oca or ""
        order.ocaType = (int(oca_type) if int(oca_type or 0) > 0 else 1) if oca else 0
    if order.orderType not in {"LMT", "STP LMT"}:
        raise OrderSubmitForbidden("order-type")

    role = str(leg.get("role") or "").strip().lower()
    leg_conds = list(leg.get("conditions") or [])
    if role == "parent" and not leg_conds:
        leg_conds = list(extra.get("conditions") or [])
    if role in {"stop", "stop_loss"} and order.orderType == "LMT" and not leg_conds:
        raise OrderSubmitForbidden("conditional-stop-missing-condition")
    if leg_conds:
        if order.orderType != "LMT":
            raise OrderSubmitForbidden("condition-order-type")
        if bool(extra.get("conditions_cancel_order")):
            raise OrderSubmitForbidden("bracket-cancel-condition")
        from ibkr_engine.trading.conditions import compile_ib_conditions
        order.conditions = compile_ib_conditions(leg_conds)
        order.conditionsCancelOrder = False
        order.conditionsIgnoreRth = False
    from ibkr_engine.order_algo import apply_algo_to_ib_order
    apply_algo_to_ib_order(order, extra, is_child=(int(parent_id or 0) > 0))
    return order


def _reject(store: EngineStore, draft_id: str, note: str, message: str, *, actor: str, channel: str, action: str = "reject", params: dict | None = None, order_id: int | None = None, margin: str = "") -> SubmitOutcome:
    """肯定没发出去：放开草稿，记一笔，告诉人为什么。"""
    store.release_submit_claim(draft_id, note)
    _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action=action, params=params or {"draft_id": draft_id}, order_id=order_id, status="rejected", detail=message)
    return SubmitOutcome(False, "rejected", message, order_id=order_id if action == "place" else None, margin=margin)


def _preview_all(store: EngineStore, desk: Any, draft, contract: Any, orders: list, *, actor: str, channel: str, ack_warnings: bool) -> SubmitOutcome:
    """正式发之前每张先试算。ok 为真才往下走，保证金和警告在里面。"""
    warnings: list[str] = []
    margins: list[str] = []
    oid: int | None = None
    say = {"actor": actor, "channel": channel, "action": "whatif"}
    for order in orders:
        oid, got, why = _preview(desk, draft.id, contract, order)
        if why:
            return _reject(store, draft.id, "whatIf 发送失败", f"whatIf 失败：{why}", order_id=oid, **say)
        if got is None:
            return _reject(store, draft.id, "whatIf 超时", _pmsg("submit.whatif_timeout"), order_id=oid, margin="拿不到", **say)
        if got.get("reject"):
            out = _reject(store, draft.id, "whatIf 拒绝", str(got["reject"]), order_id=oid, margin=got.get("margin") or "拿不到", **say)
            out.message = format_ibkr_error_zh(str(got["reject"]))
            return out
        warnings.extend(got.get("warnings") or [])
        if got.get("margin"):
            margins.append(got["margin"])
    margin = "；".join(margins)
    if warnings and not ack_warnings:
        fresh = store.get_draft(draft.id)
        store.set_extra(draft.id, {**((fresh.extra if fresh else draft.extra) or {}), "whatif_warnings": warnings, "whatif_margin": margin or "拿不到"})
        store.release_submit_claim(draft.id, "whatIf 有警告")
        _log_submit(store, draft_id=draft.id, actor=actor, channel=channel, action="whatif", params={"draft_id": draft.id}, order_id=oid, status="warning", detail="；".join(warnings))
        zh = format_ibkr_warnings_zh(warnings)
        return SubmitOutcome(False, "warning", "；".join(zh), order_id=oid, warnings=zh, margin=margin or "拿不到", need_ack=True)
    return SubmitOutcome(True, "previewed", "", warnings=warnings, margin=margin)


def _hand_group(
    store: EngineStore, desk: Any, draft, contract: Any, parts: list[tuple[str, OutboundOrder, int | None]], *,
    name: str, actor: str, channel: str, credential: dict, fields: dict[str, Any] | None = None,
    margin: str = "", warnings: list[str] | None = None, done: str = "已提交", detail: str = "", quote_note: str = "",
) -> SubmitOutcome:  # fmt: skip
    """整组交给下单程序，照账上写的收尾。parts：角色、订单、它的主单是第几张。"""
    cmd_id, params = new_command_id(), _params(draft, credential)
    handover.begin(store, draft.id, cmd_id, [role for role, _, _ in parts], fields or {})
    handed = desk.place(cmd_id, draft.id, [(contract, order, parent) for _, order, parent in parts])
    if handed.sure_unsent:
        handover.forget(store, draft.id)
        return _reject(store, draft.id, "没发出去", f"报单被拒：{handed.note}", actor=actor, channel=channel, action="place", params=params, order_id=handed.order_ids[0] if handed.order_ids else None, margin=margin)
    ids = handed.order_ids
    main = handover.fill_order_ids(store, draft.id, ids) if ids else 0
    params = {**params, "leg_ids": ids}
    log_it = lambda status, text: _log_submit(store, draft_id=draft.id, actor=actor, channel=channel, action="place", params=params, order_id=main or None, status=status, detail=text)  # noqa: E731
    out = [s for s in handed.states if s not in _NOT_OUT]
    if len(out) != len(parts):
        # 有的发了有的没发，或者发没发说不清：绝不放回待确认，免得整组再发一遍
        half = bool(out)
        flag = "oca_partial_sent" if (fields or {}).get("oca_pair") else "bracket_partial_sent"
        mark_submit_reconcile_required(
            store, draft.id, order_id=main, actor=actor, channel=channel, credential=credential, error=handed.note,
            reason="partial_sent" if half else "transport_error", note=f"reconcile {channel}", extra_fields={flag: True} if half else None,
        )  # fmt: skip
        message = f"{name}只发了一半（#{main}）：{handed.note}。已锁定防重发，请到「订单」页核对" if half else f"{name}发没发出去说不清（#{main}），已锁定防重发，正在和盈透核对：{handed.note}"
        log_it("partial_rejected" if half else "reconcile_required", message)
        return SubmitOutcome(False, "partial_rejected" if half else "reconcile_required", message, order_id=main or None, margin=margin)
    store.transition(draft.id, DraftState.SUBMITTED, f"confirmed {channel}", ib_order_id=main)
    fresh = store.get_draft(draft.id)
    store.set_extra(draft.id, {
        **((fresh.extra if fresh else draft.extra) or {}),
        "submitted_by": actor, "submitted_channel": channel, "submitted_at": str(credential.get("confirmed_at") or ""),
        "utterance": str(credential.get("utterance") or ""), "whatif_margin": margin or "拿不到", "whatif_warnings": list(warnings or []),
    })  # fmt: skip
    log_it("Submitted", detail or margin or "拿不到")
    kids = [int(x) for x in ids if int(x) != main]
    return _with_quote_note(
        SubmitOutcome(True, "submitted", done, order_id=main, warnings=list(warnings or []), margin=margin or "拿不到", meta={"draft_id": draft.id, **({"child_ids": kids} if kids else {})}),
        quote_note,
    )


def _submit_single(store: EngineStore, desk: Any, draft, *, actor: str, channel: str, credential: dict, ack_warnings: bool, quote_note: str = "") -> SubmitOutcome:
    who = {"actor": actor, "channel": channel}
    try:
        contract = OutboundContract(draft)
        order = _build_order(draft, SubmitPermit(draft.id, "place", 0, True))
        probe = _build_order(draft, SubmitPermit(draft.id, "whatif", 0, True))
    except Exception as exc:
        return _reject(store, draft.id, "委托构造失败", f"委托构造失败：{exc}", **who)
    warnings, margin = [], "未试算"
    if not (bool((draft.extra or {}).get("skip_whatif")) and channel == "panel"):
        seen = _preview_all(store, desk, draft, contract, [probe], ack_warnings=ack_warnings, **who)
        if not seen.ok:
            return seen
        warnings, margin = seen.warnings or [], seen.margin
    return _hand_group(store, desk, draft, contract, [("parent", order, None)], name="委托", credential=credential, margin=margin, warnings=warnings, quote_note=quote_note, **who)


# 造子单时还没有主单号，先占个位：有主单的规则（不许开盘竞价、不套算法）照样生效，真号由下单程序领到后填上。
_PARENT_TBD = 1


def _submit_bracket(store: EngineStore, desk: Any, draft, legs: list, *, actor: str, channel: str, credential: dict, ack_warnings: bool, quote_note: str = "") -> SubmitOutcome:
    """每条腿先各试算一次，再整组交出。最后一张才放行，中途停下等于都没生效。"""
    who = {"actor": actor, "channel": channel}
    roles = [{"stop": "stop_loss"}.get(r, r) for r in (str(leg.get("role") or "").strip().lower() for leg in legs)]
    if roles[0] != "parent" or not set(roles[1:]) & {"take_profit", "stop_loss"}:
        return _reject(store, draft.id, "括号单腿序号异常", "括号单主单或子腿编号异常，拒绝提交", **who)
    oca = ("b" + draft.id)[:20]
    try:
        contract = OutboundContract(draft)
        permit = SubmitPermit(draft.id, "place", 0, True)
        parts = [
            (role, _build_leg_order(draft, permit, leg, parent_id=_PARENT_TBD if i else 0, oca=oca if i else "", transmit=i == len(legs) - 1), 0 if i else None)
            for i, (role, leg) in enumerate(zip(roles, legs, strict=True))
        ]
        probes = [_build_leg_order(draft, SubmitPermit(draft.id, "whatif", 0, True), leg) for leg in legs]
    except Exception as exc:
        return _reject(store, draft.id, "括号单构造失败", f"括号单校验或条件编译失败：{exc}", **who)
    warnings, margin = [], ""
    if not (bool((draft.extra or {}).get("skip_whatif")) and channel == "panel"):
        seen = _preview_all(store, desk, draft, contract, probes, ack_warnings=ack_warnings, **who)
        if not seen.ok:
            return seen
        warnings, margin = seen.warnings or [], seen.margin
    return _hand_group(store, desk, draft, contract, parts, name="组合单", credential=credential, fields={"oca_group": oca}, margin=margin, warnings=warnings, quote_note=quote_note, **who)


def _submit_oca_pair(store: EngineStore, desk: Any, draft, legs: list, *, actor: str, channel: str, credential: dict, quote_note: str = "") -> SubmitOutcome:
    """已有持仓的止盈止损二选一（ocaType=1，防超额成交）。按角色认腿，不按顺序。"""
    who = {"actor": actor, "channel": channel}
    by_role = {{"stop": "stop_loss"}.get(r, r): leg for r, leg in ((str(leg.get("role") or "").strip().lower(), leg) for leg in legs)}
    if set(by_role) != {"take_profit", "stop_loss"}:
        return _reject(store, draft.id, "OCA 腿角色不完整", "独立止盈止损 OCA 必须恰好包含止盈与止损两条腿", **who)
    oca = ("o" + draft.id)[:20]
    try:
        contract = OutboundContract(draft)
        permit = SubmitPermit(draft.id, "place", 0, True, channel=channel)
        parts = [(role, _build_leg_order(draft, permit, by_role[role], oca=oca), None) for role in ("take_profit", "stop_loss")]
    except Exception as exc:
        return _reject(store, draft.id, "OCA 预编译失败", f"OCA 委托构造失败（零发送）：{exc}", action="place", params=_params(draft, credential), **who)
    return _hand_group(store, desk, draft, contract, parts, name="OCA ", credential=credential, fields={"oca_group": oca, "oca_pair": True}, margin="未试算", done="已提交止盈止损 OCA", detail=f"OCA:{oca}", quote_note=quote_note, **who)


def _realtime_reason(quote, *, allow_non_live: bool = False) -> str:
    if quote is None or allow_non_live:
        return ""
    md = int(getattr(quote, "market_data_type", 1) or 0)
    delayed = bool(getattr(quote, "delayed", False)) or md in {3, 4}
    if md == 2:
        return _pmsg("guard.quote_frozen")
    if delayed or md not in {0, 1}:
        return _pmsg("guard.quote_delayed") if delayed else _pmsg("guard.quote_not_live")
    return ""


def _policy_for_draft(draft, moment: datetime):
    """面板下单区与语音核对单已走 order_ticket 校验，放行扩展订单类型；AI 预览仅额外放行已校验的 2 腿持仓 OCA。"""
    extra = draft.extra or {}
    otype = str(draft.order_type or "").upper()
    source = str(extra.get("source") or "")
    if source in _TICKET_SOURCES or (extra.get("from_order_page") and otype in _EXTENDED_STK_TYPES):
        from ibkr_engine.order_policy import PolicyResult

        sec_type = str(extra.get("sec_type") or "STK").upper()
        allowed = _EXTENDED_OPT_TYPES if sec_type == "OPT" else _EXTENDED_STK_TYPES
        if otype == "OCA" and extra.get("oca_pair"):
            return PolicyResult(
                ok=True,
                order_type="OCA",
                tif=str(extra.get("tif") or "DAY"),
                limit_price=float(draft.limit_price or 0),
                notional=float(draft.notional_usd or 0),
                multiplier=float(extra.get("multiplier") or (100 if sec_type == "OPT" else 1)),
            )
        if otype not in allowed:
            return PolicyResult(ok=False, errors=[f"当前标的不允许订单类型：{otype}"])
        return PolicyResult(
            ok=True,
            order_type=otype,
            tif="DAY" if otype in {"MOC", "LOC"} else str(extra.get("tif") or "DAY"),
            outside_rth=False if otype in {"MKT", "STP", "TRAIL", "TRAIL LIMIT", "MOC", "LOC"} else (bool(extra.get("outside_rth")) and sec_type != "OPT"),
            limit_price=float(draft.limit_price or 0),
            stop_price=float(extra["stop_price"]) if extra.get("stop_price") not in (None, "") else None,
            notional=float(draft.notional_usd or 0),
            multiplier=float(extra.get("multiplier") or (100 if sec_type == "OPT" else 1)),
        )
    legs = list(extra.get("legs") or [])
    if source == "ai_preview" and otype == "OCA" and extra.get("oca_pair") and len(legs) == 2:
        roles = {"stop" if str(leg.get("role") or "").strip().lower() == "stop_loss" else str(leg.get("role") or "").strip().lower() for leg in legs}
        if roles == {"take_profit", "stop"}:
            from ibkr_engine.order_policy import PolicyResult

            sec_type = str(extra.get("sec_type") or "STK").upper()
            return PolicyResult(
                ok=True,
                order_type="OCA",
                tif=str(extra.get("tif") or "DAY"),
                limit_price=float(draft.limit_price or 0),
                notional=float(draft.notional_usd or 0),
                multiplier=float(extra.get("multiplier") or (100 if sec_type == "OPT" else 1)),
            )
    return apply_order_policy(_policy_spec(draft), now=moment, qty=float(draft.qty), raw_limit=float(draft.limit_price or 0))


def _deviation_reason(draft, quote, cfg, now: datetime) -> str:
    """有新鲜行情时，现价相对草稿快照偏离过大就拒绝。没有新鲜行情时不拒绝。"""
    return deviation_reason(draft, quote, cfg, now)


def _with_quote_note(outcome: SubmitOutcome, note: str) -> SubmitOutcome:
    """成功提交时把「无实时行情」写进结果和警告。不因此要求再确认一次。"""
    if not note or not outcome.ok:
        return outcome
    warnings = list(outcome.warnings or [])
    if note not in warnings:
        warnings.append(note)
    message = outcome.message or ""
    if note not in message:
        message = f"{message}。{note}" if message else note
    return SubmitOutcome(
        ok=outcome.ok,
        status=outcome.status,
        message=message,
        order_id=outcome.order_id,
        warnings=warnings,
        margin=outcome.margin,
        need_ack=outcome.need_ack,
        meta=outcome.meta,
    )


def _ticket_owner_block(draft, credential: dict[str, Any]) -> str:
    """新面板草稿：例程和没说「可以」的口头消息不能报、撤、改。"""
    from ibkr_engine.order_ticket import ticket_confirmation_error

    return ticket_confirmation_error(draft, credential)


def _open_confirmed(
    store: EngineStore,
    draft_id: str,
    credential: dict[str, Any],
    *,
    action: str,
    limit_price: float | None = None,
):
    """先把确认钉在一张具体草稿上，再核对口头复述。对不上就不往下走。"""
    from ibkr_engine.trading.confirm_id import (
        FUZZY_MESSAGE,
        confirm_identifier,
        keyi_binding_error,
        short_draft_id,
        voice_recital_error,
        resolve_confirm_draft,
    )

    ident = confirm_identifier(credential, draft_id)
    draft, err = resolve_confirm_draft(store, ident)
    if draft is None:
        return None, SubmitOutcome(False, "rejected", err or FUZZY_MESSAGE)
    from ibkr_engine.trading.bracket import confirm_labels

    order_label = str(int(draft.ib_order_id)) if draft.ib_order_id else ""
    short = short_draft_id(draft.id)
    labels = {draft.id, draft.id.lower(), order_label, short, short.upper()} | confirm_labels(store.conn, draft)
    labels.discard("")
    if ident not in labels and ident.lower() not in {draft.id.lower(), short}:
        return None, SubmitOutcome(False, "rejected", "确认凭证和草稿号或订单号不一致")
    bound = keyi_binding_error(draft, credential)
    if bound:
        return None, SubmitOutcome(False, "rejected", bound)
    cred_err = _credential_error(credential)
    if cred_err:
        return None, SubmitOutcome(False, "rejected", cred_err)
    recital = voice_recital_error(draft, credential, action=action, limit_price=limit_price)
    if recital:
        return None, SubmitOutcome(False, "rejected", recital)
    return draft, None


def _classify_legs_topology(legs: list, extra: dict[str, Any]) -> tuple[str, str]:
    """严格 4 拓扑白名单检验，防止异常/残缺多腿静默降级为普通单腿提交。"""
    if not legs:
        return "single", ""
    norm_roles = [
        "stop" if str(leg.get("role") or "").strip().lower() == "stop_loss" else str(leg.get("role") or "").strip().lower()
        for leg in legs
    ]
    if bool(extra.get("oca_pair")):
        if len(legs) == 2 and set(norm_roles) == {"take_profit", "stop"}:
            return "oca_pair", ""
        return "", "独立止盈止损 OCA 必须恰好包含止盈与止损两条腿"
    if len(legs) not in {2, 3}:
        return "", f"括号单仅支持 2 腿或 3 腿，当前收到 {len(legs)} 腿，拒绝下单"
    if norm_roles[0] != "parent":
        return "", "括号单第 1 条腿必须为主单（parent），拒绝下单"
    tail = norm_roles[1:]
    if tail not in (["take_profit"], ["stop"], ["take_profit", "stop"]):
        return "", "括号单子腿拓扑非法，仅允许单附止盈、单附止损或双附"
    return "bracket", ""


def _market_risk_reason(draft, quote, cfg, broker: Any, positions, daily_pnl: float, moment: datetime) -> str:
    """价格、实时性、时段和风控检查。只读，返回拒绝原因，空串为通过。"""
    from ibkr_engine.models import OrderIntent

    reason = _deviation_reason(draft, quote, cfg, moment) or _realtime_reason(
        quote, allow_non_live=paper_non_live_quote_allowed(cfg, broker)
    )
    if reason:
        return reason
    policy = _policy_for_draft(draft, moment)
    if not policy.ok:
        return "；".join(policy.errors)
    intent = OrderIntent(
        idempotency_key=draft.idempotency_key,
        strategy_id=draft.strategy_id,
        rule_id=draft.rule_id,
        symbol=draft.symbol,
        con_id=draft.con_id,
        side=draft.side,
        qty=draft.qty,
        order_type=policy.order_type,
        limit_price=policy.limit_price,
        reason=draft.reason,
        target_qty=draft.target_qty,
        current_qty=draft.current_qty,
        notional_usd=draft.notional_usd,
        example=False,
    )
    verdict = check_risk(intent, list(positions or []), daily_pnl, cfg)
    return "" if verdict.ok else verdict.message


def submit_confirmed_draft(
    store: EngineStore,
    cfg,
    broker: Any,
    draft_id: str,
    credential: dict[str, Any],
    *,
    quote=None,
    positions=None,
    daily_pnl: float = 0.0,
    ack_warnings: bool = False,
    now: datetime | None = None,
) -> SubmitOutcome:
    """提交一张待确认且未过期的草稿。重复确认不会再下一笔。"""
    moment = _utcnow(now or store.clock.now_utc())
    actor = str(credential.get("actor") or "")
    channel = str(credential.get("channel") or "")
    draft, early = _open_confirmed(store, draft_id, credential, action="submit")
    if early is not None:
        _log_submit(
            store,
            draft_id=draft_id or str(credential.get("draft_id") or ""),
            actor=actor,
            channel=channel,
            action="reject",
            params=credential,
            order_id=None,
            status="rejected",
            detail=early.message,
        )
        return early
    draft_id = draft.id
    ticket_block = _ticket_owner_block(draft, credential)
    if ticket_block:
        _log_submit(
            store,
            draft_id=draft_id,
            actor=actor,
            channel=channel,
            action="reject",
            params={"draft_id": draft_id},
            order_id=None,
            status="rejected",
            detail=ticket_block,
        )
        return SubmitOutcome(False, "rejected", ticket_block)
    if not cfg.trading_enabled:
        message = _pmsg("submit.trading_disabled")
        _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="reject", params={"draft_id": draft_id}, order_id=None, status="disabled", detail=message)
        return SubmitOutcome(False, "disabled", message)
    if g := paper_account_guard_error(cfg, broker):
        _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="reject", params={"draft_id": draft_id}, order_id=None, status="rejected", detail=g)
        return SubmitOutcome(False, "rejected", g)
    if channel == "panel":
        from ibkr_engine.trading.confirm_token import consume_confirm_token

        token_err = consume_confirm_token(
            store,
            draft,
            str(credential.get("confirm_token") or ""),
            moment,
            action="submit",
            risk_digest=str((draft.extra or {}).get("pending_risk_digest") or ""),
        )
        if token_err:
            _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="reject", params={"draft_id": draft_id}, order_id=None, status="rejected", detail=token_err)
            return SubmitOutcome(False, "rejected", token_err)
        draft = store.get_draft(draft_id) or draft
    if (draft.extra or {}).get("reconcile_required"):
        return SubmitOutcome(False, "reconcile_required", "该草稿前序报单结果未决，正在与网关对账，禁止重复确认", order_id=int(draft.ib_order_id or 0) or None)
    if (draft.extra or {}).get("frozen_by_reconcile_draft"):
        return SubmitOutcome(False, "reconcile_required", "该源草稿关联的前序提交结果未决，待与网关对账完成后再试")
    if draft.ib_order_id and draft.state in {DraftState.SUBMITTED, DraftState.PARTIAL_FILL, DraftState.FILLED}:
        return SubmitOutcome(True, "already", "这张草稿已经提交过，不会重复下单", order_id=int(draft.ib_order_id))
    if draft.state == DraftState.SUBMITTING:
        return SubmitOutcome(False, "rejected", "正在提交，不会重复下单")
    if draft.state != DraftState.PENDING_CONFIRM:
        return SubmitOutcome(False, "rejected", f"只有待峰哥确认的草稿可以提交，当前是{draft.state_zh}")
    from ibkr_engine.trading.confirm_id import confirmation_deadline

    if confirmation_deadline(draft, moment) <= moment:
        return SubmitOutcome(False, "rejected", _pmsg("submit.draft_expired"))
    blocked = _market_risk_reason(draft, quote, cfg, broker, positions, daily_pnl, moment)
    if blocked:
        _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="reject", params={"draft_id": draft_id}, order_id=None, status="rejected", detail=blocked)
        return SubmitOutcome(False, "rejected", blocked)
    quote_note = _no_live_quote_note(quote, cfg, moment)

    if not store.claim_for_submit(draft_id):
        current = store.get_draft(draft_id)
        if current is not None and current.state == DraftState.SUBMITTING:
            return SubmitOutcome(False, "rejected", "正在提交，不会重复下单")
        if current is not None and current.ib_order_id:
            return SubmitOutcome(True, "already", "这张草稿已经提交过，不会重复下单", order_id=int(current.ib_order_id))
        label = current.state_zh if current is not None else "未知"
        return SubmitOutcome(False, "rejected", f"只有待峰哥确认的草稿可以提交，当前是{label}")
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        store.release_submit_claim(draft_id, "没有报单客户端")
        return SubmitOutcome(False, "rejected", str(exc))
    extra = draft.extra or {}
    legs = list(extra.get("legs") or [])
    topology, topo_err = _classify_legs_topology(legs, extra)
    if topo_err:
        store.release_submit_claim(draft_id, "多腿拓扑非法")
        _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="reject", params={"draft_id": draft_id}, order_id=None, status="rejected", detail=topo_err)
        return SubmitOutcome(False, "rejected", topo_err)
    if topology == "oca_pair":
        return _submit_oca_pair(
            store,
            client,
            draft,
            legs,
            actor=actor,
            channel=channel,
            credential=credential,
            quote_note=quote_note,
        )
    if topology == "bracket":
        return _submit_bracket(
            store,
            client,
            draft,
            legs,
            actor=actor,
            channel=channel,
            credential=credential,
            ack_warnings=ack_warnings,
            quote_note=quote_note,
        )
    return _submit_single(store, client, draft, actor=actor, channel=channel, credential=credential, ack_warnings=ack_warnings, quote_note=quote_note)


def cancel_confirmed_order(
    store: EngineStore,
    cfg,
    broker: Any,
    draft_id: str,
    credential: dict[str, Any],
    book: Any = None,
    *,
    expected_targets: list[int] | None = None,
    fail_closed_book: bool = True,
    audit_meta: dict[str, Any] | None = None,
    defer_transition: bool = False,
) -> SubmitOutcome:
    """只撤本引擎提交过的单，而且要再确认一次。

    括号单按记录撤整组：主单还在就撤主单，再核对子单是否还挂着。
    主单已成交时不再撤主单，改为撤还在的止盈和止损。
    """
    from ibkr_engine.trading.bracket import children_need_cancel, mark_legs_cancel_sent, read_record

    actor = str(credential.get("actor") or "")
    channel = str(credential.get("channel") or "")
    market = book if book is not None else broker
    engine_cid = int(getattr(cfg, "ib_client_id", 0) or 0)
    live_orders: list | None = None
    if fail_closed_book:
        live_orders, book_err = book_orders_strict(market)
        if live_orders is None:
            return SubmitOutcome(False, "rejected", book_err)
    blocked = _manual_order_reject(market, engine_cid, draft_id, credential, orders=live_orders)
    if blocked:
        return SubmitOutcome(False, "rejected", blocked)
    draft, early = _open_confirmed(store, draft_id, credential, action="cancel")
    if early is not None:
        return early
    draft_id = draft.id
    ticket_block = _ticket_owner_block(draft, credential)
    if ticket_block:
        return SubmitOutcome(False, "rejected", ticket_block)
    if not cfg.trading_enabled:
        return SubmitOutcome(False, "disabled", _pmsg("submit.trading_disabled_cancel"))
    if g := paper_account_guard_error(cfg, broker):
        return SubmitOutcome(False, "rejected", g)
    if channel == "panel":
        from ibkr_engine.trading.confirm_token import consume_confirm_token

        token_err = consume_confirm_token(
            store,
            draft,
            str(credential.get("confirm_token") or ""),
            _utcnow(store.clock.now_utc()),
            action="cancel",
            target_ids=expected_targets,
        )
        if token_err:
            return SubmitOutcome(False, "rejected", token_err)
        draft = store.get_draft(draft_id) or draft
    record = read_record(store.conn, draft)
    bracket = record is not None and (
        int(record["parent"]["order_id"] or 0) or int(record["take_profit"]["order_id"] or 0) or int(record["stop_loss"]["order_id"] or 0)
    )
    parent_filled_open = draft.state == DraftState.FILLED and children_need_cancel(draft)
    if draft.state not in OWNED_STATES and not parent_filled_open:
        return SubmitOutcome(False, "rejected", "只能撤合天已经提交、且仍未全成的单")
    if not draft.ib_order_id and not bracket:
        return SubmitOutcome(False, "rejected", "只能撤合天已经提交、且仍未全成的单")
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return SubmitOutcome(False, "rejected", str(exc))
    targets, parent_filled, parent_id, plan_err = bracket_cancel_plan(
        draft,
        record if bracket else None,
        market,
        engine_cid=engine_cid,
        orders=live_orders,
        fail_closed=fail_closed_book,
    )
    if plan_err:
        return SubmitOutcome(False, "rejected", plan_err)
    if not targets:
        if parent_filled:
            return SubmitOutcome(True, "cancelled", "主单已成交，止盈和止损已经不在挂单里。", order_id=parent_id or None)
        return SubmitOutcome(False, "rejected", "没有可以撤的订单号")
    if fail_closed_book and not bracket and live_orders is not None:
        matches = [
            item for item in live_orders
            if int(getattr(item, "client_id", 0) or 0) == engine_cid and int(getattr(item, "ib_order_id", 0) or 0) == int(targets[0])
        ]
        if len(matches) != 1 or still_working(market, targets[0], engine_cid=engine_cid, orders=live_orders, fail_closed=True) is not True:
            return SubmitOutcome(False, "rejected", "委托已不在活动挂单中（可能已成交、已撤或存在单号冲突），请刷新订单工作台核对")
    if expected_targets is not None:
        exp_norm = sorted({int(x) for x in expected_targets if int(x) > 0})
        if sorted(targets) != exp_norm:
            return SubmitOutcome(False, "rejected", "待撤单订单号集合自预览后已变化，请重新预览确认")
    pending_ops = (draft.extra or {}).get("pending_ops_reconcile") or {}
    if any(f"cancel:{int(oid)}" in pending_ops for oid in targets):
        return SubmitOutcome(False, "reconcile_required", "目标委托存在未决撤单请求待与网关对账，请勿重复发送")
    sent: list[int] = []
    errors: list[str] = []
    transport_reconcile = False
    handed = client.cancel(new_command_id(), draft.id, [int(x) for x in targets])
    states = handed.states if not handed.sure_unsent else []
    for i, order_id in enumerate(targets):
        state = states[i] if i < len(states) else (L.NOT_SENT if handed.sure_unsent or states else L.UNSURE)
        message = ""
        if state == L.UNSURE:
            transport_reconcile = True
            mark_pending_op_reconcile(store, draft.id, op="cancel", order_id=int(order_id), error=handed.note, ts=_utcnow(store.clock.now_utc()).isoformat(), broker=market)
            message = f"撤单发送状态未决，待与网关对账：{handed.note}"
        elif state == L.NOT_SENT:
            message = f"撤单被拒：{handed.note}"
        if message:
            errors.append(f"{order_id}：{message}")
        else:
            sent.append(int(order_id))
        _log_submit(
            store, draft_id=draft_id, actor=actor, channel=channel, action="cancel",
            params={"draft_id": draft_id, "ib_order_id": order_id, **({} if message else {"bracket": bool(bracket)})},
            order_id=int(order_id), status={L.UNSURE: "reconcile_required", L.NOT_SENT: "rejected"}.get(state, "Cancelled"), detail=message, audit_meta=audit_meta,
        )  # fmt: skip
    if not sent and errors:
        return SubmitOutcome(False, "reconcile_required" if transport_reconcile else "rejected", ("撤单状态未决：" if transport_reconcile else "撤单被拒：") + "；".join(errors), order_id=targets[0])
    cancel_meta = {"draft_id": draft.id, "targets": list(sent), "parent_filled": bool(parent_filled), "parent_id": int(parent_id or 0)}
    if not defer_transition:
        if parent_filled:
            mark_legs_cancel_sent(store, draft.id, sent)
        else:
            if parent_id and parent_id in sent:
                store.transition(draft.id, DraftState.CANCELLED, f"cancel {channel}", ib_order_id=int(parent_id))
            elif not parent_id and not errors and sent and draft.state in OWNED_STATES:
                store.transition(draft.id, DraftState.CANCELLED, f"cancel {channel}", ib_order_id=int(sent[0]))
            mark_legs_cancel_sent(store, draft.id, sent)
    if parent_filled:
        names = "、".join(str(item) for item in sent) if sent else "无"
        message = f"主单 {parent_id} 已成交，不能靠主单带走子单。已提交撤销还在的止盈和止损：{names}。"
    elif bracket:
        children = [item for item in targets if item != parent_id]
        checked = [item for item in children if item in sent]
        if checked:
            message = (
                f"已提交撤单。主单 {parent_id}。"
                f"核对挂单后止盈、止损还在，已再撤 { '、'.join(str(item) for item in checked) }。"
            )
        else:
            message = f"已提交撤单。主单 {parent_id}。核对挂单时止盈和止损已不在。"
    else:
        message = "已提交撤单"
    if errors:
        return SubmitOutcome(False, "partial_rejected", message + "部分失败：" + "；".join(errors), order_id=parent_id or sent[0], meta=cancel_meta)
    return SubmitOutcome(True, "cancel_sent" if defer_transition else "cancelled", message, order_id=parent_id or (sent[0] if sent else None), meta=cancel_meta)


def amend_confirmed_order(store: EngineStore, cfg, broker: Any, draft_id: str, credential: dict[str, Any], *, limit_price: float, stop_price: float | None = None, amend_qty: int | None = None, quote=None, positions=None, daily_pnl: float = 0.0, now: datetime | None = None, book: Any = None, expected_order_id: int | None = None, expected_leg_role: str | None = None, expected_live_order: Any = None, fail_closed_book: bool = True, audit_meta: dict[str, Any] | None = None) -> SubmitOutcome:
    """只改本引擎自己的单的限价或止损触发价。用该腿自己的 orderId 再送一次，仍然要确认。

    没点名腿时改主单；独立 OCA 或括号单必须点名子腿或传入对应订单号，绝不误改他腿。
    """
    from ibkr_engine.trading.bracket import amend_role, extra_leg, read_record

    actor = str(credential.get("actor") or "")
    channel = str(credential.get("channel") or "")
    market = book if book is not None else broker
    engine_cid = int(getattr(cfg, "ib_client_id", 0) or 0)
    live_orders: list | None = None
    if fail_closed_book:
        live_orders, book_err = book_orders_strict(market)
        if live_orders is None:
            return SubmitOutcome(False, "rejected", book_err)
    blocked = _manual_order_reject(market, engine_cid, draft_id, credential, orders=live_orders)
    if blocked:
        return SubmitOutcome(False, "rejected", blocked)
    draft, early = _open_confirmed(store, draft_id, credential, action="amend", limit_price=limit_price)
    if early is not None:
        return early
    draft_id = draft.id
    ticket_block = _ticket_owner_block(draft, credential)
    if ticket_block:
        return SubmitOutcome(False, "rejected", ticket_block)
    if not cfg.trading_enabled:
        return SubmitOutcome(False, "disabled", _pmsg("submit.trading_disabled_amend"))
    if g := paper_account_guard_error(cfg, broker):
        return SubmitOutcome(False, "rejected", g)
    token_orig_qty = (draft.extra or {}).get("confirm_token_orig_qty") if channel == "panel" else None
    if channel == "panel":
        from ibkr_engine.trading.confirm_token import consume_confirm_token

        token_err = consume_confirm_token(store, draft, str(credential.get("confirm_token") or ""), _utcnow(store.clock.now_utc()), action="amend", limit_price=limit_price, stop_price=stop_price, amend_qty=amend_qty, order_id=str(credential.get("order_id") or ""))
        if token_err:
            return SubmitOutcome(False, "rejected", token_err)
        draft = store.get_draft(draft_id) or draft
    if limit_price <= 0:
        return SubmitOutcome(False, "rejected", "新限价必须大于 0")
    record = read_record(store.conn, draft)
    bracket = record is not None and any(
        int((record.get(r) or {}).get("order_id") or 0) > 0 for r in ("parent", "take_profit", "stop_loss")
    )
    role = amend_role(record, credential) if bracket else "parent"
    if bracket and (not role or role not in record):
        return SubmitOutcome(False, "rejected", "请指定要改价的订单号或止盈/止损腿，未能匹配到有效订单腿")
    if bracket:
        if credential.get("leg") and credential.get("order_id"):
            leg_key = str(credential.get("leg") or "").strip().lower()
            want_role = {"take_profit": "take_profit", "tp": "take_profit", "stop_loss": "stop_loss", "sl": "stop_loss", "stop": "stop_loss", "parent": "parent"}.get(leg_key, leg_key)
            if want_role in record and int((record.get(want_role) or {}).get("order_id") or 0) != int(credential.get("order_id") or 0):
                return SubmitOutcome(False, "rejected", "凭证中的 leg 与 order_id 不属于同一条腿，拒绝改价")
        order_id = int((record.get(role) or {}).get("order_id") or 0)
        leg_status = str((record.get(role) or {}).get("status") or "").lower()
        if leg_status in DONE_ORDER_STATUS:
            return SubmitOutcome(False, "rejected", f"{role} 腿已处于 {leg_status} 状态，不能再改价")
    else:
        order_id = int(draft.ib_order_id or 0)
    if expected_leg_role is not None and role != expected_leg_role:
        return SubmitOutcome(False, "rejected", "待改单子腿角色自预览后已变化，请重新预览确认")
    if expected_order_id is not None and int(order_id) != int(expected_order_id):
        return SubmitOutcome(False, "rejected", "待改单订单号自预览后已变化，请重新预览确认")
    parent_oid = int((record.get("parent") or {}).get("order_id") or 0) if bracket else order_id
    parent_filled = bool(parent_oid) and parent_already_filled(draft, record if bracket else None, market, parent_oid, engine_cid=engine_cid, orders=live_orders)
    if role == "parent" and parent_filled:
        return SubmitOutcome(False, "rejected", "主单已成交，不能改主单限价。要改止盈或止损，请点明那一条腿。")
    child_after_fill = draft.state == DraftState.FILLED and role in {"take_profit", "stop_loss"}
    if (not order_id) or (draft.state not in OWNED_STATES and not child_after_fill):
        return SubmitOutcome(False, "rejected", "只能改合天已经提交的单")
    moment = _utcnow(now or store.clock.now_utc())
    quote_note = _no_live_quote_note(quote, cfg, moment)
    live_px = _realtime_reason(quote, allow_non_live=paper_non_live_quote_allowed(cfg, market))
    if live_px:
        return SubmitOutcome(False, "rejected", live_px)
    draft_extra = draft.extra or {}
    if draft_extra.get("reconcile_required") or draft_extra.get("pending_op_reconcile") or draft_extra.get("pending_ops_reconcile"):
        return SubmitOutcome(False, "rejected", "该委托存在未决状态待与网关对账，暂禁止改单")
    source = str(draft_extra.get("source") or "")
    sec_type = str(draft_extra.get("sec_type") or "STK").upper()
    is_direct_panel = bool(draft_extra.get("from_order_page")) or source in _TICKET_SOURCES

    spec = _policy_spec(draft)
    leg = extra_leg(draft, role) if role != "parent" else None
    if role != "parent" and leg is None:
        return SubmitOutcome(False, "rejected", "缺少目标子腿定义，禁止回退主单参数改价")
    new_stop: float | None = None
    if role == "stop_loss" and leg:
        spec = dict(spec)
        leg_otype = str(leg.get("order_type") or "STP LMT").strip().upper()
        spec["order_type"] = leg_otype
        if leg_otype == "LMT":
            if not list(leg.get("conditions") or []):
                return SubmitOutcome(False, "rejected", "条件止损 LMT 缺少正股触发条件，拒绝改价防立即卖出")
            spec["stop_price"] = None
            spec["protective_stop"] = False
            new_stop = None
        else:
            new_stop = float(stop_price) if stop_price not in (None, "") else (
                float(leg["stop_price"]) if leg.get("stop_price") not in (None, "") else None
            )
            spec["stop_price"] = new_stop
            spec["protective_stop"] = True
        target_side = str(leg.get("side") or draft.side)
    elif role == "take_profit":
        spec = dict(spec)
        spec["order_type"] = str((leg or {}).get("order_type") or "LMT")
        spec["stop_price"] = None
        spec["protective_stop"] = False
        target_side = str((leg or {}).get("side") or draft.side)
    else:
        new_stop = float(stop_price) if stop_price not in (None, "") else (
            float(draft_extra["stop_price"]) if draft_extra.get("stop_price") not in (None, "") else None
        )
        if new_stop is not None:
            spec = dict(spec)
            spec["stop_price"] = new_stop
        target_side = str(draft.side)

    live_order_match = None
    if fail_closed_book and live_orders is not None:
        matches = [
            item for item in live_orders
            if int(getattr(item, "client_id", 0) or 0) == engine_cid and int(getattr(item, "ib_order_id", 0) or 0) == int(order_id)
        ]
        if len(matches) != 1 or still_working(market, order_id, engine_cid=engine_cid, orders=live_orders, fail_closed=True) is not True:
            return SubmitOutcome(False, "rejected", "目标委托已不在活动挂单中（或存在单号冲突），请刷新订单工作台核对")
        live_order_match = matches[0]

    from ibkr_engine.trading.order_ack import is_real_ibapi_broker
    from ibkr_engine.trading.order_checks import check_amend_qty_eligibility, gap_lost, resolve_amend_leg_target, validate_amend_total_qty

    _, _, _, orig_qty, leg_filled = resolve_amend_leg_target(draft, record, order_id, live_orders=live_orders, engine_cid=engine_cid, role_hint=role)
    live_filled = max(leg_filled, float(getattr(expected_live_order, "filled", 0) or 0), float(getattr(live_order_match, "filled", 0) or 0))
    can_qty, qty_block = check_amend_qty_eligibility(draft=draft, record=record, live_order=live_order_match or expected_live_order, all_open_orders=live_orders, require_known_oca_type=is_real_ibapi_broker(market))
    next_qty, qty_err = validate_amend_total_qty(amend_qty, orig_qty=orig_qty, filled_qty=live_filled, can_amend_qty=can_qty, block_reason=qty_block)
    if qty_err:
        return SubmitOutcome(False, "rejected", qty_err)
    qty = float(next_qty) if next_qty is not None else orig_qty
    target_otype = str(spec.get("order_type") or draft.order_type or "").upper()
    if target_otype in NON_AMENDABLE_TYPES:
        return SubmitOutcome(False, "rejected", f"{target_otype} 订单不支持直接改限价，请撤单后重下")
    if target_otype == "LMT" and stop_price not in (None, ""):
        return SubmitOutcome(False, "rejected", "LMT 限价单不支持设置触发价 stop_price")

    parity_orig_qty = float(token_orig_qty) if token_orig_qty not in (None, "") else None
    for check_live in (expected_live_order, live_order_match):
        if check_live is not None:
            parity_err = verify_amend_outbound_parity(draft, leg, role, check_live, expected_orig_qty=parity_orig_qty)
            if parity_err:
                return SubmitOutcome(False, "rejected", parity_err)
            if next_qty is not None:
                c_filled = max(0.0, float(getattr(check_live, "filled", 0) or 0))
                if c_filled > 0 and next_qty <= int(math.ceil(c_filled - 1e-9)):
                    return SubmitOutcome(False, "rejected", f"该委托最新已成交 {c_filled:g}，新总数量必须严格大于 {c_filled:g}")

    penny_cfg = draft_extra.get("penny_pilot", True)
    min_tick = float(draft_extra.get("min_tick") or 0.0)
    tick_inc = draft_extra.get("tick_increments")

    if is_direct_panel:
        from ibkr_engine.chat.checks import stop_side_error
        from ibkr_engine.order_policy import PolicyResult, vwra_block_reason

        vwra_err = vwra_block_reason(
            symbol=draft.symbol,
            exchange=str(draft_extra.get("exchange") or "SMART"),
            currency=str(draft_extra.get("currency") or "USD"),
            order_type=target_otype,
            tif=str(draft_extra.get("tif") or "DAY"),
            now=moment,
        )
        if vwra_err:
            return SubmitOutcome(False, "rejected", vwra_err)
        rounded_lmt, lmt_err = quantize_order_price(
            limit_price,
            sec_type=sec_type,
            min_tick=min_tick,
            penny_pilot=penny_cfg,
            tick_increments=tick_inc,
        )
        if lmt_err or rounded_lmt is None:
            return SubmitOutcome(False, "rejected", lmt_err or "新限价无效")
        rounded_stop: float | None = None
        if new_stop not in (None, "") and float(new_stop) > 0:
            rounded_stop, stop_err = quantize_order_price(
                new_stop,
                sec_type=sec_type,
                min_tick=min_tick,
                penny_pilot=penny_cfg,
                tick_increments=tick_inc,
            )
            if stop_err:
                return SubmitOutcome(False, "rejected", stop_err)
        if target_otype in {"STP LMT", "LIT"} and (rounded_stop is None or rounded_stop <= 0):
            return SubmitOutcome(False, "rejected", f"{target_otype} 必须提供大于 0 的触发价")
        if target_otype == "STP LMT" and rounded_stop is not None:
            from ibkr_engine.models import effective_quote_price

            ref_px = float(effective_quote_price(quote)[0] or 0.0) if quote is not None else 0.0
            if not ref_px or ref_px <= 0:
                ref_px = float(((draft_extra.get("quote") or {}).get("last")) or 0.0)
            if ref_px > 0:
                side_err = stop_side_error(target_side, rounded_stop, rounded_lmt, ref_px)
                if side_err:
                    return SubmitOutcome(False, "rejected", side_err)
            elif target_side.upper() == "BUY" and rounded_lmt < rounded_stop:
                return SubmitOutcome(False, "rejected", f"买入止损限价（{rounded_lmt:g}）必须大于或等于触发价（{rounded_stop:g}）")
            elif target_side.upper() == "SELL" and rounded_lmt > rounded_stop:
                return SubmitOutcome(False, "rejected", f"卖出止损限价（{rounded_lmt:g}）必须低于或等于触发价（{rounded_stop:g}）")
        mult = float(draft_extra.get("multiplier") or (100 if sec_type == "OPT" else 1))
        policy = PolicyResult(ok=rounded_lmt > 0, errors=[] if rounded_lmt > 0 else ["限价必须大于 0"], order_type=target_otype, tif=str(draft_extra.get("tif") or "DAY"), outside_rth=bool(draft_extra.get("outside_rth")) and sec_type != "OPT", limit_price=rounded_lmt, stop_price=rounded_stop, notional=abs(qty) * rounded_lmt * mult, multiplier=mult)
    else:
        if new_stop is not None and stop_price not in (None, ""):
            q_stop, s_err = quantize_order_price(new_stop, sec_type=sec_type, min_tick=min_tick, penny_pilot=penny_cfg, tick_increments=tick_inc)
            if s_err or q_stop is None:
                return SubmitOutcome(False, "rejected", s_err or "止损触发价无效")
            spec["stop_price"] = q_stop
        policy = apply_order_policy(spec, now=moment, qty=qty, raw_limit=float(limit_price))
        if policy.ok and target_otype == "STP LMT" and policy.stop_price is not None:
            from ibkr_engine.chat.checks import stop_side_error
            from ibkr_engine.models import effective_quote_price
            ref_px = float(effective_quote_price(quote)[0] or 0.0) if quote is not None else 0.0
            if not ref_px or ref_px <= 0:
                ref_px = float(((draft_extra.get("quote") or {}).get("last")) or 0.0)
            if ref_px > 0:
                side_err = stop_side_error(target_side, float(policy.stop_price), float(policy.limit_price), ref_px)
                if side_err:
                    return SubmitOutcome(False, "rejected", side_err)
    if not policy.ok:
        return SubmitOutcome(False, "rejected", "；".join(policy.errors))
    if target_otype == "STP LMT" and (lost := gap_lost(limit_price, new_stop, policy.limit_price, policy.stop_price)):
        return SubmitOutcome(False, "rejected", lost)
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return SubmitOutcome(False, "rejected", str(exc))
    permit = SubmitPermit(draft.id, "amend", int(order_id), True)
    contract = OutboundContract(draft)
    if role == "parent" or leg is None:
        order = _build_order(draft, permit)
        if not list(getattr(order, "conditions", None) or []):
            p_leg = extra_leg(draft, "parent") if role == "parent" else None
            if p_leg and list(p_leg.get("conditions") or []):
                from ibkr_engine.trading.conditions import compile_ib_conditions
                order.conditions = compile_ib_conditions(list(p_leg.get("conditions") or []))
                order.conditionsCancelOrder = False
                order.conditionsIgnoreRth = False
        order.lmtPrice = policy.limit_price
        order.totalQuantity = _ib_qty(qty)
        if policy.stop_price is not None and policy.stop_price > 0 and order.orderType in {"STP LMT", "LIT", "STP"}:
            order.auxPrice = float(policy.stop_price)
    else:
        built = dict(leg)
        built["limit_price"] = policy.limit_price
        built["qty"] = qty
        built["notional_usd"] = float(policy.notional)
        if policy.stop_price:
            built["stop_price"] = policy.stop_price
        if parent_filled:
            parent_for_child = int(getattr(live_order_match, "parent_id", 0) or getattr(live_order_match, "parentId", 0) or 0) if live_order_match is not None else 0
        else:
            parent_for_child = int((record.get("parent") or {}).get("order_id") or 0) if record else 0
        live_oca = str(getattr(live_order_match, "oca_group", "") or "").strip() if live_order_match is not None else ""
        oca = live_oca or str(draft_extra.get("oca_group") or "").strip()
        oca_type = 0
        if oca:
            live_oca_t = int(getattr(live_order_match, "oca_type", 0) or 0) if live_order_match is not None else 0
            enforce_oca_t = is_real_ibapi_broker(market) or bool(getattr(market, "enforce_known_oca_type", False)) or bool(getattr(getattr(market, "_inner", None), "enforce_known_oca_type", False))
            if live_oca_t in {1, 2, 3}:
                oca_type = live_oca_t
            elif (not enforce_oca_t) and live_oca_t == 0:
                oca_type = 1
            else:
                return SubmitOutcome(False, "rejected", "活动委托 OCA 类型未知，为防联动减量语义丢失已拒绝改单")
        order = _build_leg_order(draft, permit, built, parent_id=parent_for_child, oca=oca, oca_type=oca_type, transmit=True)
    handed = client.amend(new_command_id(), draft.id, int(order_id), contract, order)
    if handed.sure_unsent or not handed.states or handed.states[0] in _NOT_OUT:
        log_it = lambda status, detail: _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="amend", params={"limit_price": limit_price, "stop_price": stop_price, "leg": role}, order_id=int(order_id), status=status, detail=detail, audit_meta=audit_meta)  # noqa: E731
        if handed.sure_unsent:
            message = f"改单被拒：{handed.note}"
            log_it("rejected", message)
            return SubmitOutcome(False, "rejected", message, order_id=int(order_id))
        mark_pending_op_reconcile(store, draft.id, op="amend", order_id=int(order_id), error=handed.note, ts=_utcnow(store.clock.now_utc()).isoformat(), broker=market, expected_lmt=policy.limit_price, expected_stp=policy.stop_price, expected_qty=next_qty, orig_lmt=getattr(live_order_match, "limit_price", None), orig_stp=getattr(live_order_match, "aux_price", None), orig_qty=orig_qty, role=role)
        message = f"改单发送状态未决，待与网关对账：{handed.note}"
        log_it("reconcile_required", message)
        return SubmitOutcome(False, "reconcile_required", message, order_id=int(order_id))
    extra = dict((store.get_draft(draft.id) or draft).extra or {})
    prev_leg = dict(leg) if leg is not None else None
    if role == "parent":
        extra["amended_limit"] = policy.limit_price
        if policy.stop_price is not None and stop_price not in (None, ""):
            extra["stop_price"] = float(policy.stop_price)
    else:
        extra["amended_leg"] = role
        extra["amended_leg_limit"] = policy.limit_price
        if policy.stop_price is not None and stop_price not in (None, ""):
            extra["amended_leg_stop"] = float(policy.stop_price)
        updated_legs = []
        want = "stop" if role == "stop_loss" else role
        for item in extra.get("legs") or []:
            copied = dict(item)
            if copied.get("role") in {want, role}:
                copied["limit_price"] = policy.limit_price
                if next_qty is not None:
                    copied["qty"] = float(next_qty)
                    copied["notional_usd"] = float(policy.notional)
                if policy.stop_price is not None and stop_price not in (None, ""):
                    copied["stop_price"] = float(policy.stop_price)
            updated_legs.append(copied)
        if updated_legs:
            extra["legs"] = updated_legs
    prev_qty, prev_notional = float(draft.qty), float(draft.notional_usd)
    store.set_extra(draft.id, extra)
    if role == "parent" and next_qty is not None:
        store.set_draft_qty(draft.id, float(next_qty), float(policy.notional))
    _log_submit(store, draft_id=draft_id, actor=actor, channel=channel, action="amend", params={"limit_price": policy.limit_price, "stop_price": policy.stop_price, "qty": next_qty, "draft_id": draft_id, "leg": role}, order_id=int(order_id), status="Submitted", detail="", audit_meta=audit_meta)
    message = {"take_profit": "已提交改止盈", "stop_loss": "已提交改止损"}.get(role, "已提交改单")
    return _with_quote_note(SubmitOutcome(True, "amended", message, order_id=int(order_id), meta={"draft_id": draft.id, "limit_price": policy.limit_price, "stop_price": policy.stop_price, "qty": next_qty, "prev_qty": prev_qty, "prev_notional": prev_notional, "amended_role": role, "prev_leg": prev_leg}), quote_note)


def preview_what_if_only(
    store: EngineStore,
    cfg,
    broker: Any,
    draft: Any,
    *,
    actor: str = "panel",
) -> SubmitOutcome:
    """旁路异步试算保证金/佣金（whatIf=True），绝不发正式单。"""
    if not cfg.trading_enabled:
        return SubmitOutcome(False, "disabled", _pmsg("submit.trading_disabled_whatif"))
    if g := paper_account_guard_error(cfg, broker):
        return SubmitOutcome(False, "rejected", g)
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return SubmitOutcome(False, "rejected", str(exc))
    permit = SubmitPermit(str(getattr(draft, "id", "") or "whatif"), "whatif", 0, True, channel="panel")
    legs = list((getattr(draft, "extra", None) or {}).get("legs") or [])
    try:
        contract = OutboundContract(draft)
        order = _build_leg_order(draft, permit, legs[0]) if legs else _build_order(draft, permit)
    except Exception as exc:
        return SubmitOutcome(False, "rejected", f"whatIf 失败：{exc}")
    preview_id, got, why = _preview(client, permit.draft_id, contract, order)
    if why:
        return SubmitOutcome(False, "rejected", f"whatIf 失败：{why}", order_id=preview_id)
    if got is None:
        return SubmitOutcome(False, "rejected", _pmsg("submit.whatif_only_timeout"), order_id=preview_id, margin="拿不到")
    if got.get("reject"):
        ekind, ezh = translate_ibkr_error(str(got["reject"]))
        return SubmitOutcome(False, "rejected", ezh, order_id=preview_id, margin=str(got.get("margin") or "拿不到"), meta={"err_kind": ekind})
    return SubmitOutcome(True, "whatif", "试算完成", order_id=preview_id, warnings=format_ibkr_warnings_zh(got.get("warnings") or []), margin=str(got.get("margin") or "拿不到"))


def preview_what_if_detail(
    store: EngineStore,
    cfg,
    broker: Any,
    draft: Any,
    *,
    actor: str = "panel",
) -> tuple[SubmitOutcome, dict[str, Any]]:
    """旁路异步试算保证金详情（返回三态 margin_states）。"""
    out = preview_what_if_only(store, cfg, broker, draft, actor=actor)
    margin_states: dict[str, Any] = {}
    if out.order_id and hasattr(broker, "what_if_states"):
        try:
            margin_states = dict(broker.what_if_states(int(out.order_id)) or {})
        except Exception:
            margin_states = {}
    if not margin_states:
        raw = getattr(broker, "what_if_result", None)
        if isinstance(raw, dict) and isinstance(raw.get("margin_states"), dict):
            margin_states = dict(raw.get("margin_states") or {})
    return out, margin_states


def global_cancel_confirmed(
    store: EngineStore,
    cfg,
    broker: Any,
    credential: dict[str, Any],
    *,
    book: Any = None,
) -> SubmitOutcome:
    """面板本人确认的一键全撤（reqGlobalCancel）。例程、AI、语音均不可触发。"""
    from ibkr_engine.order_ticket import owner_confirmation_error

    actor = str(credential.get("actor") or "")
    channel = str(credential.get("channel") or "").strip().lower()
    if channel != "panel":
        return SubmitOutcome(False, "rejected", "一键全撤仅允许在面板由本人二次确认触发")
    block = owner_confirmation_error(credential)
    if block:
        return SubmitOutcome(False, "rejected", block)
    if not cfg.trading_enabled:
        return SubmitOutcome(False, "disabled", "交易开关未打开，拒绝一键全撤")
    if g := paper_account_guard_error(cfg, broker):
        return SubmitOutcome(False, "rejected", g)
    look = book if book is not None else broker
    if hasattr(look, "readonly_status"):
        try:
            if bool(look.readonly_status().confirmed):
                return SubmitOutcome(False, "readonly", "IB Gateway 处于只读模式，拒绝一键全撤")
        except Exception:
            return SubmitOutcome(False, "rejected", "无法确认 IB Gateway 只读状态，拒绝一键全撤")
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return SubmitOutcome(False, "rejected", str(exc))
    handed = client.wipe(new_command_id())
    if handed.sure_unsent or not handed.states or handed.states[0] in _NOT_OUT:
        detail = f"一键全撤失败：{handed.note}" if handed.sure_unsent else f"一键全撤发没发出去说不清，请看挂单：{handed.note}"
        _log_submit(store, draft_id="global", actor=actor, channel=channel, action="global_cancel", params={}, order_id=None, status="rejected" if handed.sure_unsent else "reconcile_required", detail=detail)
        return SubmitOutcome(False, "rejected" if handed.sure_unsent else "reconcile_required", detail)
    _log_submit(store, draft_id="global", actor=actor, channel=channel, action="global_cancel", params={}, order_id=None, status="Submitted", detail="reqGlobalCancel")
    return SubmitOutcome(True, "global_cancelled", "已发送一键全撤指令（reqGlobalCancel）")


def execute_panel_bind_cancel(
    store: EngineStore, cfg, broker: Any, *, book: Any = None, draft_id: str, actor: str,
    target_con_id: int, engine_targets: list[tuple[int, str]], manual_perm_ids: list[int], timeout_sec: float = 3.0,
) -> dict[str, Any]:
    """ADR-0015：面板二次确认后的单标的精准全撤（引擎单用手动编号撤，盈透软件里挂的单用 0 号撤）。"""
    if not cfg.trading_enabled:
        return {"ok": False, "message": "交易开关未打开，拒绝自动撤单"}
    if g := paper_account_guard_error(cfg, broker):
        return {"ok": False, "message": g}
    cancelled: list[int] = []
    chk_book = book if book is not None else broker
    if hasattr(chk_book, "readonly_status"):
        try:
            if bool(chk_book.readonly_status().confirmed):
                return {"ok": False, "message": "IB Gateway 处于只读模式，拒绝自动撤单"}
        except Exception:
            return {"ok": False, "message": "无法确认 IB Gateway 只读状态，拒绝自动撤单"}
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return {"ok": False, "message": str(exc)}
    wait_fn = getattr(client, "wait_order_ack", None)
    for oid, ref_did in engine_targets:
        oid = int(oid)
        # 二选一单撤了一张，盈透会把同组另一张也撤掉，不用再撤。
        gone = lambda oid=oid: client.cancelled(oid) or order_gone_cancelled(chk_book, oid, int(cfg.ib_client_id))  # noqa: E731
        if not gone():
            handed = client.cancel(new_command_id(), ref_did or draft_id, [oid])
            if handed.sure_unsent or not handed.states or handed.states[0] in _NOT_OUT:
                return {"ok": False, "cancelled": cancelled, "message": f"引擎单 #{oid} 撤单被拒：{handed.note}" if handed.sure_unsent else f"引擎单 #{oid} 撤没撤掉说不清：{handed.note}"}
            if callable(wait_fn):
                ack = wait_fn(oid, timeout=timeout_sec) or {}
                fail = str(ack.get("ack_cancel_fail") or "").strip()
                # 「撤不了」也可能是因为它刚被连带撤掉。以盈透报的最新状态为准，状态稍晚到就等一下。
                if (fail or not ack.get("ack_cancel_ok")) and not client.cancelled(oid) and not wait_cancelled(chk_book, oid, int(cfg.ib_client_id)) and not client.cancelled(oid):
                    return {"ok": False, "cancelled": cancelled, "message": f"引擎单 #{oid} 撤单未获确认：{format_ibkr_error_zh(fail, bare=True) if fail else '超时'}"}
            _log_submit(store, draft_id=ref_did or draft_id, actor=actor, channel="panel", action="flatten_cancel", params={"ib_order_id": oid}, order_id=oid, status="Cancelled", detail="flatten")
        if hasattr(chk_book, "drop_open_order"):
            chk_book.drop_open_order(oid)
        cancelled.append(oid)
    if manual_perm_ids:
        perms = [int(p) for p in manual_perm_ids if int(p) > 0]
        handed = client.zero_cancel(new_command_id(), draft_id, int(target_con_id or 0), perms)
        if handed.sure_unsent or handed.note or len(handed.states) != len(perms) or any(s != L.CANCELLED for s in handed.states):
            return {"ok": False, "cancelled": cancelled, "message": handed.note or "盈透软件里挂的单没全部撤掉，请看挂单"}
        for perm in perms:
            if hasattr(chk_book, "drop_open_order_by_perm"):
                chk_book.drop_open_order_by_perm(perm)
        _log_submit(store, draft_id=draft_id, actor=actor, channel="panel", action="bind_cancel", params={"perm_ids": perms}, order_id=None, status="Cancelled", detail="client0_bind_cancel")
    return {"ok": True, "message": "已全部撤单"}


def execute_panel_bind_amend(store: EngineStore, cfg, broker: Any, *, book: Any = None, draft_id: str, actor: str, target_con_id: int, perm_id: int, order_type: str, limit_price: float | None, stop_price: float | None, qty: int | None = None, expected_terms: dict[str, Any] | None = None, timeout_sec: float = 3.5) -> dict[str, Any]:
    """ADR-0016/0017：面板二次确认后的 TWS 手动单（clientId=0）受控绑定改单唯一报单入口。"""
    if not cfg.trading_enabled:
        return {"ok": False, "message": "交易开关未打开，拒绝改单"}
    if g := paper_account_guard_error(cfg, broker):
        return {"ok": False, "message": g}
    chk_book = book if book is not None else broker
    if hasattr(chk_book, "readonly_status"):
        try:
            if bool(chk_book.readonly_status().confirmed):
                return {"ok": False, "message": "IB Gateway 处于只读模式，拒绝改单"}
        except Exception:
            return {"ok": False, "message": "无法确认 IB Gateway 只读状态，拒绝改单"}
    try:
        client = resolve_order_client(broker)
    except OrderSubmitForbidden as exc:
        return {"ok": False, "message": str(exc)}
    params = {"perm_id": int(perm_id), "order_type": order_type, "limit_price": limit_price, "stop_price": stop_price, "qty": qty}
    handed = client.zero_amend(new_command_id(), draft_id, int(target_con_id or 0), int(perm_id), limit=limit_price, stop=stop_price, qty=qty, expected=dict(expected_terms or {}))
    oid = handed.order_ids[0] if handed.order_ids else 0
    if handed.states and handed.states[0] in (L.ACKED, L.FILLED) and not handed.sure_unsent:
        _log_submit(store, draft_id=draft_id, actor=actor, channel="panel", action="bind_amend", params=params, order_id=oid, status="Submitted", detail="client0_bind_amend")
        return {"ok": True, "order_id": oid, "message": "已提交 TWS 手动单改单"}
    if handed.sure_unsent or handed.states and handed.states[0] in (L.REJECTED, L.CANCELLED):
        return {"ok": False, "reconcile_required": False, "message": handed.note or "TWS 手动单绑定改单失败"}
    msg = f"TWS 手动单改没改成说不清，请刷新挂单核对：{handed.note}"
    terms = expected_terms or {}
    record_pending_manual_op(store, broker=chk_book, perm_id=int(perm_id), con_id=int(target_con_id or 0), bound_oid=oid, expected_lmt=limit_price, expected_stp=stop_price, expected_qty=qty, orig_lmt=terms.get("orig_limit_price"), orig_stp=terms.get("orig_stop_price"), orig_qty=terms.get("orig_qty"), ts=_utcnow(store.clock.now_utc()).isoformat())
    _log_submit(store, draft_id=draft_id, actor=actor, channel="panel", action="bind_amend", params=params, order_id=oid, status="reconcile_required", detail=msg)
    return {"ok": False, "reconcile_required": True, "message": msg}
