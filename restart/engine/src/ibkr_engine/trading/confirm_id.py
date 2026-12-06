"""一次确认只对准一张具体草稿或订单。

「最新」「latest」这类说法直接拒绝，不解析成最近一张。
口头确认还要把标的、方向、数量、订单类型、价格、有效期、预计金额对上。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from ibkr_engine.constants import CONFIRM_TTL_MIN
from ibkr_engine.state_machine import _parse_ts

_ID_TOKEN = re.compile(r"[0-9a-fA-F]{8,}")

FUZZY_MESSAGE = "必须带上具体草稿号或订单号，不能确认最新一张"

_FUZZY = frozenset(
    {
        "latest",
        "last",
        "recent",
        "newest",
        "new",
        "the latest",
        "latest one",
        "last one",
        "最新",
        "最近",
        "最后",
        "最后一张",
        "最新一张",
        "最近一张",
        "上一张",
        "刚才",
        "刚才那张",
        "最新的",
        "最近的",
        "最后的",
    }
)


def is_fuzzy_confirm_id(raw: str) -> bool:
    text = (raw or "").strip()
    if not text:
        return True
    if text.casefold() in _FUZZY or text in _FUZZY:
        return True
    return False


def confirm_identifier(credential: dict[str, Any], fallback: str = "") -> str:
    """凭证里写了草稿号或订单号就用它。空字符串不算，也不回退到别的单。"""
    named = any(key in credential for key in ("draft_id", "order_id", "ib_order_id"))
    for key in ("draft_id", "order_id", "ib_order_id"):
        value = credential.get(key)
        if value not in (None, ""):
            return str(value).strip()
    if named:
        return ""
    return (fallback or "").strip()


def short_draft_id(draft_id: str) -> str:
    """卡片短号。口头「可以」必须能对上这一张，不能对上「最新」。"""
    raw = (draft_id or "").strip().lower()
    hexed = "".join(ch for ch in raw if ch in "0123456789abcdef")
    if len(hexed) >= 8:
        return hexed[:8]
    compact = "".join(ch for ch in raw if ch.isalnum())
    return (compact[:8] or "draft").lower()


def _short_matches(draft, text: str) -> bool:
    token = (text or "").strip().lower()
    if len(token) < 8:
        return False
    full = str(draft.id).lower()
    short = short_draft_id(draft.id)
    return token == full or token == short or (full.startswith(token) and len(token) >= 8)


def resolve_confirm_draft(store: EngineStore, raw: str):
    """返回 (draft, error)。对上多张就拒绝，不挑最新的。短号只在唯一时对上。"""
    text = (raw or "").strip()
    if is_fuzzy_confirm_id(text):
        return None, FUZZY_MESSAGE
    found = store.get_draft(text) or store.get_draft(text.lower())
    if found is not None:
        return found, ""
    if text.isdigit():
        want = int(text)
        matches = store.drafts_by_order_id(want)
        if len(matches) == 1:
            return matches[0], ""
        if len(matches) > 1:
            return None, "这个订单号对上了多张草稿，不能确认最新一张"
        if not _looks_like_short(text):
            return None, "没有这张订单"
    if _looks_like_short(text):
        matches = [draft for draft in store.list_drafts() if _short_matches(draft, text)]
        if len(matches) == 1:
            return matches[0], ""
        if len(matches) > 1:
            return None, "这个短号对上了多张草稿，不能确认"
        return None, "没有这张草稿"
    return None, "没有这张草稿"


def _looks_like_short(text: str) -> bool:
    token = (text or "").strip()
    return len(token) >= 8 and all(ch in "0123456789abcdefABCDEF" for ch in token)


def keyi_binding_error(draft, credential: dict[str, Any]) -> str:
    """口头「可以」若带了草稿号或短号，必须就是这一张。不带号时沿用凭证里已经写明的那张。"""
    if str(credential.get("channel") or "") != "voice":
        return ""
    utterance = str(credential.get("utterance") or "")
    if "可以" not in utterance:
        return ""
    tokens = _ID_TOKEN.findall(utterance)
    if not tokens:
        return ""
    if any(_short_matches(draft, token) for token in tokens):
        return ""
    short = short_draft_id(draft.id).upper()
    return f"口头「可以」里的号不是这张草稿。卡片短号 {short}，只确认这一张"


def confirmation_deadline(draft, now: datetime) -> datetime:
    """待确认草稿的作废时间：到期时间和创建后 15 分钟里更早的那个。"""
    moment = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    created = _parse_ts(getattr(draft, "created_at", "") or "") or moment
    cap = created + timedelta(minutes=CONFIRM_TTL_MIN)
    exp = _parse_ts(str((getattr(draft, "extra", None) or {}).get("expires_at") or ""))
    if exp is None or exp > cap:
        return cap
    return exp


def effective_limit(draft) -> float:
    extra = getattr(draft, "extra", None) or {}
    amended = extra.get("amended_limit")
    if amended not in (None, ""):
        try:
            return float(amended)
        except (TypeError, ValueError):
            pass
    return float(draft.limit_price)


def shown_notional(draft, *, action: str, limit_price: float | None) -> float:
    if action == "amend":
        return abs(float(draft.qty)) * float(limit_price or 0)
    if action == "cancel":
        return abs(float(draft.qty)) * effective_limit(draft)
    return float(draft.notional_usd)


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _near(left: float, right: float, tol: float) -> bool:
    return abs(left - right) <= tol


def voice_recital_error(draft, credential: dict[str, Any], *, action: str = "submit", limit_price: float | None = None) -> str:
    """口头确认必须把七项对上这张草稿。面板确认靠弹窗和一次性令牌，不走这里。"""
    if str(credential.get("channel") or "") != "voice":
        return ""
    price = credential.get("limit_price")
    if price in (None, ""):
        price = credential.get("price")
    fields = {
        "symbol": credential.get("symbol"),
        "side": credential.get("side"),
        "qty": credential.get("qty"),
        "order_type": credential.get("order_type"),
        "limit_price": price,
        "tif": credential.get("tif"),
        "notional": credential.get("notional"),
    }
    if any(value in (None, "") for value in fields.values()):
        return "口头确认必须带上标的、方向、数量、订单类型、价格、有效期、预计金额"
    extra = draft.extra or {}
    expect_price = float(limit_price) if action == "amend" else effective_limit(draft)
    expect_notional = shown_notional(draft, action=action, limit_price=limit_price)
    expect_tif = str(extra.get("tif") or "DAY")
    expect_side = str(draft.side)
    expect_type = str(draft.order_type)
    expect_qty = float(draft.qty)
    if action == "amend":
        from ibkr_engine.trading.bracket import amend_role, extra_leg, record_from_draft

        record = record_from_draft(draft)
        role = amend_role(record, credential)
        leg = extra_leg(draft, role) if role in {"take_profit", "stop_loss"} else None
        if leg is not None:
            expect_side = str(leg.get("side") or expect_side)
            expect_type = str(leg.get("order_type") or expect_type)
            expect_qty = float(leg.get("qty") or expect_qty)
            expect_notional = abs(expect_qty) * float(expect_price)
    qty = _num(fields["qty"])
    got_price = _num(fields["limit_price"])
    got_notional = _num(fields["notional"])
    mismatches: list[str] = []
    if str(fields["symbol"]).strip().upper() != str(draft.symbol).strip().upper():
        mismatches.append("标的")
    if str(fields["side"]).strip().upper() != expect_side.strip().upper():
        mismatches.append("方向")
    if qty is None or not _near(qty, expect_qty, 1e-6):
        mismatches.append("数量")
    if str(fields["order_type"]).strip().upper() != expect_type.strip().upper():
        mismatches.append("订单类型")
    if got_price is None or not _near(got_price, expect_price, 1e-4):
        mismatches.append("价格")
    if str(fields["tif"]).strip().upper() != expect_tif.strip().upper():
        mismatches.append("有效期")
    if got_notional is None or not _near(got_notional, expect_notional, 0.02):
        mismatches.append("预计金额")
    if mismatches:
        return "口述和这张单不一致：" + "、".join(mismatches)
    sec_type = str(extra.get("sec_type") or getattr(draft, "sec_type", "STK") or "STK").upper()
    if sec_type == "OPT":
        for opt_k, label in (("expiry", "到期日"), ("right", "期权方向")):
            if credential.get(opt_k) not in (None, "") and str(credential.get(opt_k)).strip().upper() != str(extra.get(opt_k) or "").strip().upper():
                return f"口述期权{label}和这张单不一致"
        if credential.get("strike") not in (None, ""):
            got_st = _num(credential.get("strike"))
            if got_st is None or not _near(got_st, float(extra.get("strike") or 0), 1e-4):
                return "口述期权行权价和这张单不一致"
    from ibkr_engine.trading.conditions import canonical_conditions_key

    legs = list(extra.get("legs") or [])
    if action == "submit" and len(legs) >= 2:
        sent = credential.get("legs")
        if not isinstance(sent, list) or len(sent) != len(legs):
            return f"这是一组 {len(legs)} 张单，口头确认要带上每一条腿的方向、数量、类型、价格和预计金额"
        for index, (leg, item) in enumerate(zip(legs, sent), start=1):
            if not isinstance(item, dict):
                return f"第 {index} 条腿没有对上"
            if str(item.get("side") or "").upper() != str(leg.get("side") or "").upper():
                return f"第 {index} 条腿的方向没有对上"
            if str(item.get("order_type") or "").upper() != str(leg.get("order_type") or "").upper():
                return f"第 {index} 条腿的订单类型没有对上"
            if not _near(float(item.get("qty") or 0), float(leg.get("qty") or 0), 1e-6):
                return f"第 {index} 条腿的数量没有对上"
            if not _near(float(item.get("limit_price") or 0), float(leg.get("limit_price") or 0), 1e-4):
                return f"第 {index} 条腿的价格没有对上"
            if leg.get("stop_price") not in (None, "", 0):
                got_stop = _num(item.get("stop_price"))
                if got_stop is None or not _near(got_stop, float(leg["stop_price"]), 1e-4):
                    return f"第 {index} 条腿的触发价没有对上"
            if not _near(float(item.get("notional_usd") or item.get("notional") or 0), float(leg.get("notional_usd") or 0), 0.02):
                return f"第 {index} 条腿的预计金额没有对上"
            leg_conds = list(leg.get("conditions") or [])
            if leg_conds:
                sent_conds = item.get("conditions")
                if not isinstance(sent_conds, list) or canonical_conditions_key(sent_conds) != canonical_conditions_key(leg_conds):
                    return f"第 {index} 条腿的触发条件没有对上"
    elif action == "submit" and list(extra.get("conditions") or []):
        exp_key = canonical_conditions_key(extra.get("conditions"), cancel_on_met=bool(extra.get("conditions_cancel_order")), ignore_rth=bool(extra.get("conditions_ignore_rth")))
        sent_top = credential.get("conditions")
        if sent_top is not None:
            if not isinstance(sent_top, list) or canonical_conditions_key(sent_top, cancel_on_met=bool(credential.get("conditions_cancel_order", extra.get("conditions_cancel_order"))), ignore_rth=bool(credential.get("conditions_ignore_rth", extra.get("conditions_ignore_rth")))) != exp_key:
                return "口述触发条件和这张单不一致"
    elif action == "amend":
        target_conds = list((leg.get("conditions") or []) if ("leg" in locals() and leg is not None) else (extra.get("conditions") or []))
        if target_conds and credential.get("conditions") is not None:
            sent_conds = credential.get("conditions")
            if not isinstance(sent_conds, list) or canonical_conditions_key(sent_conds) != canonical_conditions_key(target_conds):
                return "口述改单目标腿的触发条件和这张单不一致"
    return ""
