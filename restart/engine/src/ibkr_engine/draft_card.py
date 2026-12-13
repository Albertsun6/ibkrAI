"""挂单草稿卡片。一张卡片里放主单、止盈、止损，并标出数量、金额、最大亏损、字段来源。

不下单。交易开关仍由确认入口把关。
"""

from __future__ import annotations

import re
from datetime import datetime
from html import escape
from typing import Any

from markupsafe import Markup

from ibkr_engine.analytics import parse_cushion
from ibkr_engine.listfmt import format_money

ROLE_ORDER = ("parent", "take_profit", "stop")
ROLE_LABEL = {"parent": "主单", "take_profit": "止盈", "stop": "止损"}
ORIGIN_ZH = {"ai": "AI填写", "user": "峰哥改过"}
EDITABLE_KEYS = ("qty", "limit_price", "stop_price")
_FIELD_KEY = re.compile(r"^(parent|take_profit|stop)\.(qty|limit_price|stop_price)$")

# 峰哥 2026-10-05 11:15 已定：超限再确认按橙线 2.5%。没有不再询问。
# 单笔金额、股数、当天亏损上限已取消，这里不恢复数字。
HARD_LIMIT_NOTE = (
    "峰哥 2026-10-05 11:15 已定：按橙线 2.5% 触发。"
    "单笔金额、股数、当天亏损上限已取消。"
    "超过硬限制的二次确认，只看两条："
    "保证金缓冲触及或低于 risk.cushion_orange，以及草稿上未通过的风险检查。"
    "没有不再询问。"
    "现价偏离 trading.price_deviation_pct、行情超过 quote_max_age_sec、满 15 分钟，仍然直接拒绝或作废。"
)

NO_STOP_LOSS_ZH = "无止损，亏损不封顶"
_DONT_ASK_KEYS = (
    "dont_ask_again",
    "don't_ask_again",
    "do_not_ask_again",
    "remember_over_limit",
    "suppress_confirmations",
)
_TRUTHY = {"1", "true", "yes", "on"}


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def short_draft_id(draft_id: str) -> str:
    """卡片上的短号。和确认入口用同一条规则。"""
    from ibkr_engine.trading.confirm_id import short_draft_id as _short

    return _short(draft_id)


def dont_ask_error(credential: dict[str, Any] | None) -> str:
    """超限再确认没有「不再询问」。凭证里一旦带上记住/跳过，就拒绝。"""
    data = credential or {}
    for key in _DONT_ASK_KEYS:
        value = data.get(key)
        if value in (None, "", "0", 0, False):
            continue
        if str(value).strip().lower() in {"", "0", "false", "off", "no"}:
            continue
        return "没有不再询问"
    return ""


def ack_over_limit(credential: dict[str, Any] | None) -> bool:
    value = (credential or {}).get("ack_over_limit")
    return str(value or "").strip().lower() in _TRUTHY


def _orange_line(cfg) -> float:
    """超限再确认用的橙线。缺省或无效时回到 2.5%。"""
    raw = getattr(cfg, "cushion_orange", None)
    try:
        number = float(raw) if raw is not None else 0.025
    except (TypeError, ValueError):
        number = 0.025
    if number <= 0:
        return 0.025
    return number


def hard_limit_reasons(draft, *, cfg, cushion: float | None) -> list[str]:
    """返回这条草稿要先再确认一次的原因。没有则空列表。"""
    reasons: list[str] = []
    orange = _orange_line(cfg)
    parsed = parse_cushion(cushion)
    if parsed is not None and parsed <= orange + 1e-12:
        reasons.append(
            f"保证金缓冲 {parsed * 100:.2f}% 触及或低于橙线 {orange * 100:.2f}%（risk.cushion_orange）"
        )
    extra = getattr(draft, "extra", None)
    if isinstance(draft, dict):
        checks = list(draft.get("risk_checks") or [])
    else:
        checks = list((extra or {}).get("risk_checks") or [])
    for row in checks:
        if not isinstance(row, dict) or "ok" not in row:
            continue
        if row.get("ok"):
            continue
        text = str(row.get("message") or row.get("gate") or "风险检查未通过")
        reasons.append(text)
    return reasons


def _side_zh(side: str) -> str:
    upper = str(side or "").upper()
    if upper == "BUY":
        return "买入"
    if upper == "SELL":
        return "卖出"
    return str(side or "")


def _type_zh(order_type: str) -> str:
    text = str(order_type or "").upper()
    if text == "STP LMT":
        return "止损限价"
    if text == "LMT":
        return "限价"
    return text or "限价"


def _qty_zh(qty: float) -> str:
    number = float(qty)
    if abs(number - round(number)) < 1e-9:
        return f"{int(round(number))} 股"
    return f"{number:g} 股"


def _raw_num(value: float) -> str:
    number = float(value)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.6f}".rstrip("0").rstrip(".")


def _origin(origins: dict, key: str) -> str:
    value = str(origins.get(key) or "ai")
    return value if value in ORIGIN_ZH else "ai"


def _multiplier(draft, leg: dict | None = None) -> float:
    extra = getattr(draft, "extra", None) or {}
    raw = None if leg is None else leg.get("multiplier")
    if raw in (None, ""):
        raw = extra.get("multiplier") or 1
    try:
        number = float(raw)
    except (TypeError, ValueError):
        number = 1.0
    return number if number > 0 else 1.0


def _notional(qty: float, limit_price: float, multiplier: float) -> float:
    return abs(float(qty)) * float(limit_price) * float(multiplier)


def _leg_order_id(draft, role: str) -> int:
    """三条腿各自的订单号。止损在卡片上叫 stop，库里叫 stop_loss。"""
    extra = getattr(draft, "extra", None) or {}
    key = {"parent": "parent", "take_profit": "take_profit", "stop": "stop_loss"}.get(role, role)
    raw = extra.get("bracket_ids")
    if isinstance(raw, dict):
        item = raw.get(key)
        if isinstance(item, dict):
            try:
                oid = int(item.get("order_id") or 0)
            except (TypeError, ValueError):
                oid = 0
            if oid > 0:
                return oid
    if role == "parent":
        try:
            return int(getattr(draft, "ib_order_id", 0) or 0)
        except (TypeError, ValueError):
            return 0
    children = list(extra.get("child_order_ids") or [])
    index = 0 if role == "take_profit" else 1 if role == "stop" else -1
    if index < 0 or index >= len(children):
        return 0
    try:
        return int(children[index] or 0)
    except (TypeError, ValueError):
        return 0


def _parent_leg(draft) -> dict:
    extra = getattr(draft, "extra", None) or {}
    return {
        "role": "parent",
        "side": getattr(draft, "side", "") or "",
        "order_type": getattr(draft, "order_type", "") or "LMT",
        "qty": float(getattr(draft, "qty", 0) or 0),
        "limit_price": float(getattr(draft, "limit_price", 0) or 0),
        "stop_price": extra.get("stop_price"),
        "notional_usd": float(getattr(draft, "notional_usd", 0) or 0),
    }


def _stored_legs(draft) -> list[dict]:
    extra = getattr(draft, "extra", None) or {}
    rows = []
    for leg in extra.get("legs") or []:
        if isinstance(leg, dict):
            rows.append(dict(leg))
    return rows


def card_legs(draft) -> list[dict]:
    """固定三格：主单、止盈、止损。缺的格子标成无。"""
    extra = getattr(draft, "extra", None) or {}
    origins = dict(extra.get("field_origin") or {})
    by_role: dict[str, dict] = {}
    for leg in _stored_legs(draft):
        role = str(leg.get("role") or "")
        if role in ROLE_LABEL and role not in by_role:
            by_role[role] = leg
    if "parent" not in by_role:
        by_role["parent"] = _parent_leg(draft)
    multiplier = _multiplier(draft)
    view: list[dict] = []
    for role in ROLE_ORDER:
        label = ROLE_LABEL[role]
        leg = by_role.get(role)
        if leg is None:
            view.append({"role": role, "label": label, "absent": True, "fields": []})
            continue
        qty = float(leg.get("qty") or 0)
        limit_price = float(leg.get("limit_price") or 0)
        mult = _multiplier(draft, leg)
        if mult == 1.0:
            mult = multiplier
        notional = leg.get("notional_usd")
        try:
            notional_f = float(notional) if notional not in (None, "") else _notional(qty, limit_price, mult)
        except (TypeError, ValueError):
            notional_f = _notional(qty, limit_price, mult)
        stop_raw = leg.get("stop_price")
        fields = [
            _field(role, "qty", "数量", _qty_zh(qty), _raw_num(qty), origins),
            _field(role, "limit_price", "限价", format_money(limit_price), _raw_num(limit_price), origins),
        ]
        if stop_raw not in (None, ""):
            fields.append(
                _field(role, "stop_price", "触发价", format_money(float(stop_raw)), _raw_num(float(stop_raw)), origins)
            )
        amount_origin = "ai"
        if _origin(origins, f"{role}.qty") == "user" or _origin(origins, f"{role}.limit_price") == "user":
            amount_origin = "user"
        fields.append(
            {
                "key": "notional_usd",
                "name": f"{role}.notional_usd",
                "label": "金额",
                "value": format_money(notional_f),
                "raw": _raw_num(notional_f),
                "origin": amount_origin,
                "origin_zh": ORIGIN_ZH[amount_origin],
                "editable": False,
            }
        )
        view.append(
            {
                "role": role,
                "label": label,
                "absent": False,
                "side": str(leg.get("side") or ""),
                "side_zh": _side_zh(str(leg.get("side") or "")),
                "order_type": str(leg.get("order_type") or ""),
                "type_zh": _type_zh(str(leg.get("order_type") or "")),
                "qty": qty,
                "qty_zh": _qty_zh(qty),
                "limit_price": limit_price,
                "stop_price": None if stop_raw in (None, "") else float(stop_raw),
                "notional_usd": notional_f,
                "amount_zh": format_money(notional_f),
                "multiplier": mult,
                "order_id": _leg_order_id(draft, role),
                "fields": fields,
            }
        )
    return view


def _field(role: str, key: str, label: str, value: str, raw: str, origins: dict) -> dict:
    origin = _origin(origins, f"{role}.{key}")
    return {
        "key": key,
        "name": f"{role}.{key}",
        "label": label,
        "value": value,
        "raw": raw,
        "origin": origin,
        "origin_zh": ORIGIN_ZH[origin],
        "editable": True,
    }


def _stop_exit_price(parent_side: str, stop_leg: dict) -> float | None:
    prices: list[float] = []
    for key in ("stop_price", "limit_price"):
        raw = stop_leg.get(key)
        if raw in (None, ""):
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            continue
        if number > 0:
            prices.append(number)
    if not prices:
        return None
    if str(parent_side).upper() == "SELL":
        return max(prices)
    return min(prices)


def _uncapped_loss_zh(extra: dict) -> str:
    """没有止损。裸买同时写明无止盈止损。"""
    text = NO_STOP_LOSS_ZH
    if extra.get("no_bracket"):
        text = f"无止盈止损。{NO_STOP_LOSS_ZH}"
        stored = str(extra.get("max_loss_zh") or "")
        if stored and stored not in text:
            text = f"{text}。{stored}"
    return text


def max_loss_view(draft, legs: list[dict] | None = None) -> dict:
    """按止损价算最大可能亏损。没有止损腿时用固定那句。"""
    rows = legs if legs is not None else card_legs(draft)
    parent = next((leg for leg in rows if leg.get("role") == "parent" and not leg.get("absent")), None)
    stop = next((leg for leg in rows if leg.get("role") == "stop" and not leg.get("absent")), None)
    extra = getattr(draft, "extra", None) or {}
    if parent is None or stop is None:
        return {"max_loss_usd": None, "max_loss_zh": _uncapped_loss_zh(extra), "stop_price_used": None}
    exit_px = _stop_exit_price(str(parent.get("side") or ""), stop)
    if exit_px is None:
        return {"max_loss_usd": None, "max_loss_zh": _uncapped_loss_zh(extra), "stop_price_used": None}
    entry = float(parent.get("limit_price") or 0)
    parent_qty = abs(float(parent.get("qty") or 0))
    stop_qty = abs(float(stop.get("qty") or 0))
    mult = float(stop.get("multiplier") or parent.get("multiplier") or 1)
    if str(parent.get("side") or "").upper() == "SELL":
        per_share = exit_px - entry
    else:
        per_share = entry - exit_px
    covered_qty = min(parent_qty, stop_qty)
    loss = per_share * covered_qty * mult
    if loss < 0:
        loss = 0.0
    price_zh = format_money(exit_px)
    entry_zh = format_money(entry)
    text = (
        f"最大可能亏损 {format_money(loss)} 美元"
        f"（主单限价 {entry_zh}，止损价取 {price_zh}，数量 {_qty_zh(covered_qty)}）"
    )
    if stop_qty + 1e-9 < parent_qty:
        text += f"。止损只覆盖 {_qty_zh(stop_qty)}。其余股数{NO_STOP_LOSS_ZH}"
    return {"max_loss_usd": loss, "max_loss_zh": text, "stop_price_used": exit_px}


def expiry_fields(draft, now: datetime) -> dict:
    from ibkr_engine.trading.confirm_id import confirmation_deadline

    deadline = confirmation_deadline(draft, now)
    moment = now if now.tzinfo is not None else now.replace(tzinfo=deadline.tzinfo)
    seconds = int((deadline - moment).total_seconds())
    expired = seconds <= 0
    if expired:
        text = "已过期，不能确认"
        seconds = 0
    else:
        text = f"还剩 {seconds // 60} 分 {seconds % 60:02d} 秒，满 15 分钟不能确认"
    return {
        "confirm_deadline": deadline.isoformat(),
        "expires_in_sec": seconds,
        "expired": expired,
        "expiry_zh": text,
    }


def confirm_summary(draft_view: dict) -> str:
    short = str(draft_view.get("short_id") or "")
    lines = [f"短号 {short}。口头「可以」只确认这一张。"]
    for leg in draft_view.get("card_legs") or []:
        if leg.get("absent"):
            lines.append(f"{leg.get('label')}：无")
            continue
        bits = [
            str(leg.get("label") or ""),
            str(leg.get("side_zh") or ""),
            str(leg.get("qty_zh") or ""),
            str(leg.get("type_zh") or ""),
            f"金额 {leg.get('amount_zh') or ''}",
        ]
        if leg.get("stop_price") not in (None, ""):
            bits.append(f"触发价 {format_money(float(leg['stop_price']))}")
        if leg.get("order_id"):
            bits.append(f"订单号 {leg.get('order_id')}")
        lines.append(" ".join(bit for bit in bits if bit))
    lines.append(str(draft_view.get("max_loss_zh") or NO_STOP_LOSS_ZH))
    return "\n".join(lines)


def enrich_public_draft(payload: dict, draft, *, now: datetime, cfg, cushion: float | None) -> dict:
    payload["short_id"] = short_draft_id(getattr(draft, "id", "") or payload.get("id") or "").upper()
    payload["field_origin"] = dict((getattr(draft, "extra", None) or {}).get("field_origin") or {})
    payload.update(expiry_fields(draft, now))
    legs = card_legs(draft)
    payload["card_legs"] = legs
    payload.update(max_loss_view(draft, legs))
    reasons = hard_limit_reasons(draft, cfg=cfg, cushion=cushion)
    payload["hard_limit_reasons"] = reasons
    payload["over_hard_limit"] = bool(reasons)
    payload["hard_limit_note"] = HARD_LIMIT_NOTE
    payload["confirm_summary"] = confirm_summary(payload)
    return payload


def _near(left: float, right: float, tol: float) -> bool:
    return abs(left - right) <= tol


def apply_field_edits(draft, updates: dict[str, str], *, now: datetime) -> tuple[dict | None, str]:
    """改卡片上的数量或价格。改过的字段标成峰哥改过。返回 (变更, 说明)。失败时变更为 None。"""
    from ibkr_engine.trading.confirm_id import confirmation_deadline

    if getattr(draft, "state", None) is None or str(getattr(draft.state, "value", draft.state)) != "PENDING_CONFIRM":
        return None, "只有待确认的草稿可以改"
    if confirmation_deadline(draft, now) <= now:
        return None, "草稿已超过 15 分钟或已到过期时间，不能改，也不能确认"
    recognized: dict[tuple[str, str], str] = {}
    for key, value in (updates or {}).items():
        match = _FIELD_KEY.match(str(key))
        if match is None:
            continue
        recognized[(match.group(1), match.group(2))] = str(value).strip()
    if not recognized:
        return None, "没有可改的字段"
    extra = dict(getattr(draft, "extra", None) or {})
    origins = dict(extra.get("field_origin") or {})
    stored = _stored_legs(draft)
    by_role: dict[str, dict] = {}
    for leg in stored:
        role = str(leg.get("role") or "")
        if role and role not in by_role:
            by_role[role] = leg
    synthetic = "parent" not in by_role
    if synthetic:
        by_role["parent"] = _parent_leg(draft)
    changed: list[str] = []
    for (role, key), raw in recognized.items():
        leg = by_role.get(role)
        if leg is None:
            return None, f"这张没有{ROLE_LABEL[role]}，不能改"
        if raw == "":
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            return None, f"{ROLE_LABEL[role]}的{key}不是数字"
        if number <= 0:
            return None, f"{ROLE_LABEL[role]}的数字必须大于 0"
        current = leg.get(key)
        tol = 1e-6 if key == "qty" else 1e-4
        try:
            current_f = float(current) if current not in (None, "") else None
        except (TypeError, ValueError):
            current_f = None
        if current_f is not None and _near(current_f, number, tol):
            origins.setdefault(f"{role}.{key}", "ai")
            continue
        if key == "stop_price" and current_f is None and role != "stop" and str(leg.get("order_type") or "") != "STP LMT":
            return None, f"这张{ROLE_LABEL[role]}没有触发价，不能改"
        leg[key] = number
        origins[f"{role}.{key}"] = "user"
        label = {"qty": "数量", "limit_price": "限价", "stop_price": "触发价"}[key]
        changed.append(f"{ROLE_LABEL[role]}{label}")
    if not changed:
        return {"changed": []}, "数字没变。"
    multiplier = _multiplier(draft)
    for leg in by_role.values():
        mult = _multiplier(draft, leg)
        if mult == 1.0:
            mult = multiplier
        leg["notional_usd"] = _notional(float(leg.get("qty") or 0), float(leg.get("limit_price") or 0), mult)
    parent = by_role["parent"]
    if stored:
        extra["legs"] = stored
    if parent.get("stop_price") not in (None, ""):
        extra["stop_price"] = parent.get("stop_price")
    extra["field_origin"] = origins
    return (
        {
            "changed": changed,
            "qty": float(parent.get("qty") or 0),
            "limit_price": float(parent.get("limit_price") or 0),
            "notional_usd": float(parent.get("notional_usd") or 0),
            "extra": extra,
        },
        "已改" + "、".join(changed) + "。标成峰哥改过。",
    )


def _field_html(field: dict, *, editable: bool) -> str:
    css = "draft-field field-user" if field.get("origin") == "user" else "draft-field"
    box = (
        f'<div class="{css}">'
        f'<span class="field-label">{esc(field.get("label"))}</span>'
        f'<span class="field-value">{esc(field.get("value"))}</span>'
        f'<span class="field-mark">{esc(field.get("origin_zh"))}</span>'
    )
    if editable and field.get("editable"):
        box += (
            f'<input name="{esc(field.get("name"))}" value="{esc(field.get("raw"))}" '
            f'inputmode="decimal" aria-label="{esc(field.get("label"))}">'
        )
    box += "</div>"
    return box


def _legs_html(legs: list[dict], *, editable: bool) -> str:
    chunks = []
    for leg in legs:
        if leg.get("absent"):
            chunks.append(
                f'<section class="draft-leg" data-leg="{esc(leg.get("role"))}">'
                f'<h4>{esc(leg.get("label"))}</h4>'
                f'<p class="small">无</p></section>'
            )
            continue
        fields = "".join(_field_html(field, editable=editable) for field in leg.get("fields") or [])
        chunks.append(
            f'<section class="draft-leg" data-leg="{esc(leg.get("role"))}">'
            f'<h4>{esc(leg.get("label"))} {esc(leg.get("side_zh"))} {esc(leg.get("type_zh"))}</h4>'
            f'<div class="draft-fields">{fields}</div>'
            f'<p class="small">数量 {esc(leg.get("qty_zh"))} · 金额 {esc(leg.get("amount_zh"))}'
            + (f' · 订单号 {esc(leg.get("order_id"))}' if leg.get("order_id") else "")
            + "</p>"
            f"</section>"
        )
    return "".join(chunks)


def _header_bits(d: dict) -> str:
    stale = ' <span class="pill hot">行情过期</span>' if d.get("quote_stale") else ""
    marked = ' <span class="pill">已标记下单</span>' if d.get("owner_marked_placed") else ""
    opt = ""
    if d.get("sec_type") == "OPT":
        opt = f' · {esc(d.get("expiry"))} {esc(d.get("strike"))} {esc(d.get("right"))} × {esc(d.get("multiplier"))}'
    expired = " is-expired" if d.get("expired") else ""
    short = esc(d.get("short_id"))
    return (
        f'<article class="draft-card{expired}" data-draft-id="{esc(d.get("id"))}" data-short-id="{short}">'
        f"<header><strong>{esc(d.get('symbol'))}</strong> "
        f'<span class="mono">{esc(d.get("side"))} {esc(d.get("qty"))} {esc(d.get("order_type"))} '
        f'{format_money(float(d.get("limit_price") or 0))} {esc(d.get("tif") or "DAY")}</span> '
        f'<span class="pill warn">{esc(d.get("state_zh"))}</span>{stale}{marked}</header>'
        f'<p class="small">短号 <strong class="draft-short-id">{short}</strong>。口头「可以」只确认这一张。'
        f' 草稿 {esc(d.get("id"))} · 规则 {esc(d.get("rule_id"))} · con_id {esc(d.get("con_id"))}{opt}</p>'
        f'<p class="small draft-expiry" data-expires-in="{int(d.get("expires_in_sec") or 0)}" '
        f'data-expired="{"1" if d.get("expired") else "0"}">{esc(d.get("expiry_zh") or "")}</p>'
        f'<p class="small draft-max-loss">{esc(d.get("max_loss_zh") or NO_STOP_LOSS_ZH)}</p>'
    )


def _confirm_button(d: dict, *, action: str, label: str, danger: bool) -> str:
    css = "btn danger" if danger else "btn"
    disabled = " disabled" if d.get("expired") and action == "submit" else ""
    children = "、".join(str(item) for item in (d.get("child_order_ids") or []))
    reasons = "；".join(str(item) for item in (d.get("hard_limit_reasons") or []))
    preview = d.get("confirm_summary") or d.get("preview_zh") or ""
    return (
        f'<button type="button" class="{css}" data-confirm-for="{esc(d.get("id"))}" '
        f'data-action="{esc(action)}" data-symbol="{esc(d.get("symbol"))}" data-side="{esc(d.get("side"))}" '
        f'data-qty="{esc(d.get("qty"))}" data-type="{esc(d.get("order_type"))}" '
        f'data-price="{esc(d.get("limit_price"))}" data-tif="{esc(d.get("tif") or "DAY")}" '
        f'data-notional="{esc(d.get("notional_usd"))}" data-order-id="{esc(d.get("ib_order_id") or "")}" '
        f'data-children="{esc(children)}" data-margin="{esc(d.get("whatif_margin") or "提交时做 whatIf，拿不到就写拿不到")}" '
        f'data-preview="{esc(preview)}" data-short-id="{esc(d.get("short_id"))}" '
        f'data-over-limit="{"1" if d.get("over_hard_limit") and action == "submit" else "0"}" '
        f'data-limit-reasons="{esc(reasons)}" data-limit-note="{esc(d.get("hard_limit_note") or HARD_LIMIT_NOTE)}" '
        f'data-expired="{"1" if d.get("expired") else "0"}" data-max-loss="{esc(d.get("max_loss_zh") or "")}"'
        f"{disabled}>{esc(label)}</button>"
    )


def render_pending_card(d: dict, csrf_token: str = "") -> Markup:
    """待确认卡片。服务端首屏和实时刷新用同一套字段。"""
    tok = str(csrf_token or d.get("csrf_token") or "").strip()
    csrf_in = f'<input type="hidden" name="csrf_token" value="{esc(tok)}">' if tok else ""
    legs = _legs_html(list(d.get("card_legs") or []), editable=not d.get("expired"))
    edit = ""
    if not d.get("expired"):
        edit = (
            f'<form method="post" action="/actions/draft-fields/{esc(d.get("id"))}" class="draft-legs">'
            f"{csrf_in}{legs}<button class=\"btn\" type=\"submit\">保存修改</button></form>"
        )
    else:
        edit = f'<div class="draft-legs">{legs}</div>'
    notes = [
        f'<p class="small">{esc(d.get("how_to_zh") or "峰哥确认后，由合天经 Gateway 下单。预览警告会原文停在这里。交易开关默认关着。")}</p>'
    ]
    if d.get("gtc_reminder_zh"):
        notes.append(f'<p class="small">{esc(d.get("gtc_reminder_zh"))}</p>')
    if d.get("gap_warning_zh"):
        notes.append(f'<p class="small">{esc(d.get("gap_warning_zh"))}</p>')
    if d.get("copy_line"):
        notes.append(f'<p class="small">可复制：{esc(d.get("copy_line"))}</p>')
    if d.get("reason"):
        notes.append(f'<p class="small">{esc(d.get("reason"))}</p>')
    checks = "".join(f"<li>{esc(row.get('message') if isinstance(row, dict) else row)}</li>" for row in (d.get("risk_checks") or []))
    if checks:
        notes.append(f'<ul class="small">{checks}</ul>')
    warn = ""
    if d.get("whatif_warnings"):
        from ibkr_engine.trading.ib_error_zh import format_ibkr_warnings_zh

        joined = "；".join(format_ibkr_warnings_zh(d.get("whatif_warnings") or []))
        over = "1" if d.get("over_hard_limit") else "0"
        warn = (
            f'<p class="small">whatIf 警告：{esc(joined)}。保证金影响：{esc(d.get("whatif_margin") or "拿不到")}</p>'
            f'<form method="post" action="/actions/confirm/{esc(d.get("id"))}" class="js-confirm-token" data-over-limit="{over}">'
            f'{csrf_in}'
            f'<input type="hidden" name="ack_warnings" value="1">'
            f'<input type="hidden" name="ack_over_limit" value="0">'
            f'<input type="hidden" name="confirm_token" value="">'
            f'<button class="btn danger" type="submit">我已看到警告，再次确认</button></form>'
        )
    snooze = ""
    if d.get("source") != "chat" and not d.get("expired"):
        snooze = (
            f'<form method="post" action="/actions/snooze/{esc(d.get("id"))}" class="inline">'
            f'{csrf_in}'
            f'<input type="number" name="minutes" min="1" max="240" value="30" aria-label="延后分钟">'
            f'<button class="btn" type="submit">延后</button></form>'
        )
    actions = (
        f'<div class="draft-actions">{_confirm_button(d, action="submit", label="确认下单", danger=False)}'
        f'<form method="post" action="/actions/veto/{esc(d.get("id"))}">{csrf_in}<button class="btn danger" type="submit">否决</button></form>'
        f"{snooze}"
        f'<form method="post" action="/actions/mark-placed/{esc(d.get("id"))}">{csrf_in}<button class="btn" type="submit">我已下单</button></form>'
        f"</div>"
    )
    if d.get("over_hard_limit"):
        notes.append(f'<p class="small draft-over-limit">{esc("；".join(d.get("hard_limit_reasons") or []))}</p>')
        notes.append('<p class="small">超过硬限制要再确认一次。没有不再询问。</p>')
        notes.append(f'<p class="small">{esc(d.get("hard_limit_note") or HARD_LIMIT_NOTE)}</p>')
    html = _header_bits(d) + edit + "".join(notes) + warn + actions + "</article>"
    return Markup(html)


def render_open_card(d: dict) -> Markup:
    """已提交、还要撤或改的单。确认窗同样引用短号和三条腿。"""
    legs = f'<div class="draft-legs">{_legs_html(list(d.get("card_legs") or []), editable=False)}</div>'
    extra = ""
    if d.get("child_order_ids"):
        children = "、".join(str(item) for item in d.get("child_order_ids") or [])
        extra = f" · 子单号 {esc(children)}。撤这张记录会撤整组：主单，以及主单成交后还在的止盈和止损"
    warns = ""
    if d.get("ib_warnings"):
        warns = f'<p class="small">IB 警告：{esc("；".join(str(item) for item in d.get("ib_warnings") or []))}</p>'
    amend = ""
    if d.get("state") != "FILLED":
        amend = _confirm_button(d, action="amend", label="确认改价", danger=False)
    actions = (
        '<div class="draft-actions">'
        + _confirm_button(d, action="cancel", label="确认撤单", danger=True)
        + amend
        + "</div>"
    )
    order = (
        f'<p class="small">订单号 {esc(d.get("ib_order_id"))} · 预计金额 {esc(format_money(float(d.get("notional_usd") or 0)))}{extra}</p>'
    )
    html = _header_bits(d) + order + legs + warns + actions + "</article>"
    return Markup(html)
