"""一句中文进，一张草稿数据或一句中文出。这个目录不负责报单。"""

from __future__ import annotations

from typing import Any, Callable

from ibkr_engine.chat.checks import (
    ReferencePrice,
    bracket_side_error,
    coerce_bracket_reference,
    marketable_note,
    stop_side_error,
)
from ibkr_engine.chat.cursor_client import ask_cursor
from ibkr_engine.chat.parse import Parsed, apply_side_word, parse_sentence, side_reply
from ibkr_engine.company_names import CompanyName

ModelFn = Callable[[str], dict]
ContractFn = Callable[[str], dict]
PriceFn = Callable[[str], float | None]
ReferenceFn = Callable[[str], ReferencePrice | None]


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parsed_from_fields(fields: dict, raw: str) -> Parsed:
    reason = str(fields.get("reject_reason") or "").strip()
    if reason:
        return Parsed("reject", reason, raw=raw)
    order_type = str(fields.get("order_type") or "").upper().replace("_", " ")
    if order_type in {"LIMIT"}:
        order_type = "LMT"
    if order_type in {"STOP LIMIT", "STPLMT"}:
        order_type = "STP LMT"
    side = str(fields.get("side") or "").upper()
    if side in {"买", "买入"}:
        side = "BUY"
    if side in {"卖", "卖出"}:
        side = "SELL"
    if order_type not in {"LMT", "STP LMT"}:
        heard = order_type or "别的类型"
        return Parsed("reject", f"这句被听成{heard}。第一期只做限价和止损限价。没有草稿。", raw=raw)
    if side not in {"BUY", "SELL"}:
        return Parsed("ask", "模型没有确定买入还是卖出。请回复买入或卖出。", pending_kind="side", raw=raw)
    return Parsed(
        "ok",
        side=side,
        symbol=str(fields.get("symbol") or "").upper().strip(),
        qty=_num(fields.get("qty")),
        order_type=order_type,
        limit_price=_num(fields.get("limit_price")),
        stop_price=_num(fields.get("stop_price")),
        raw=raw,
    )


def _bracket_reference(symbol: str, parent_limit: float, price_of: PriceFn, reference_of: ReferenceFn | None) -> ReferencePrice:
    # 引擎传入 reference_of 时，以它的结论为准。不要再把 price_of 的买卖中间价当成实时现价。
    if reference_of is not None:
        return coerce_bracket_reference(reference_of(symbol), parent_limit, None)
    return coerce_bracket_reference(None, parent_limit, price_of(symbol))


def _finish(
    parsed: Parsed,
    *,
    price_of: PriceFn,
    contracts_of: ContractFn,
    reference_of: ReferenceFn | None = None,
) -> dict:
    if parsed.status == "unknown":
        return _pack(Parsed("reject", "这句话没能解析成限价或止损限价。没有草稿。", raw=parsed.raw))
    if parsed.status != "ok":
        return _pack(parsed)
    if not parsed.symbol or parsed.qty is None or parsed.limit_price is None:
        return _pack(Parsed("reject", "字段不齐。没有草稿。", raw=parsed.raw))
    reference = None
    if parsed.legs:
        parent = parsed.legs[0]
        take = next((leg for leg in parsed.legs[1:] if leg.get("role") == "take_profit"), None)
        stop = next((leg for leg in parsed.legs[1:] if leg.get("role") in {"stop", "stop_loss"}), None)
        parent_limit = float(parent["limit_price"])
        reference = _bracket_reference(parsed.symbol, parent_limit, price_of, reference_of)
        err = bracket_side_error(
            parent_limit,
            float(take["limit_price"]) if take is not None else None,
            float(stop["stop_price"]) if stop is not None else None,
            float(stop["limit_price"]) if stop is not None else None,
            reference.price,
            reference=reference,
        )
        if err:
            return _pack(Parsed("reject", err, raw=parsed.raw))
        # 「可能马上成交」只跟实时现价比。历史收盘不能当成现价。
        live = reference.price if reference.kind == "live" else None
        note = marketable_note("BUY", parent_limit, live)
    elif parsed.order_type == "STP LMT":
        if parsed.stop_price is None:
            return _pack(
                Parsed(
                    "ask",
                    "止损限价要两个价格：触发价，还有触发之后愿意成交的限价。",
                    pending_kind="stop_pair",
                    raw=parsed.raw,
                )
            )
        err = stop_side_error(parsed.side, float(parsed.stop_price), float(parsed.limit_price), price_of(parsed.symbol))
        if err:
            return _pack(Parsed("reject", err, raw=parsed.raw))
        note = marketable_note(parsed.side, float(parsed.limit_price), price_of(parsed.symbol))
    else:
        note = marketable_note(parsed.side, float(parsed.limit_price), price_of(parsed.symbol))
    looked = contracts_of(parsed.symbol) or {}
    error = str(looked.get("error") or "")
    rows = list(looked.get("rows") or [])
    if error == "disconnected":
        return _pack(Parsed("reject", "没有连上 Gateway，查不到合约。没有草稿。", raw=parsed.raw))
    if not rows:
        return _pack(Parsed("reject", f"查不到 {parsed.symbol} 的合约。没有草稿。", raw=parsed.raw))
    usable = [row for row in rows if int(row.get("con_id") or 0) > 0]
    if len(usable) > 1:
        lines = ["查到多个合约，请回复序号："]
        choices = []
        for index, row in enumerate(usable, start=1):
            label = " ".join(
                bit
                for bit in (
                    str(row.get("long_name") or ""),
                    str(row.get("symbol") or parsed.symbol),
                    str(row.get("primary_exchange") or ""),
                    f"conId {row.get('con_id')}",
                )
                if bit
            )
            lines.append(f"{index}. {label}")
            choices.append({"n": index, "con_id": int(row["con_id"]), "label": label, "row": row})
        return {
            "kind": "ask",
            "message": "\n".join(lines),
            "pending": {
                "kind": "contract",
                "order": _order_dict(parsed, note, reference),
                "choices": choices,
            },
            "order": None,
        }
    row = usable[0]
    order = _order_dict(parsed, note, reference)
    order["con_id"] = int(row["con_id"])
    order["primary_exchange"] = str(row.get("primary_exchange") or "")
    order["long_name"] = str(row.get("long_name") or "")
    order["min_tick"] = row.get("min_tick") or 0.01
    if not order["name_zh"]:
        order["name_zh"] = str(row.get("long_name") or "")
    message = _draft_message(order)
    return {"kind": "draft", "message": message, "pending": None, "order": order}


def _order_dict(parsed: Parsed, note: str, reference: ReferencePrice | None = None) -> dict:
    data = {
        "side": parsed.side,
        "symbol": parsed.symbol,
        "qty": float(parsed.qty or 0),
        "order_type": parsed.order_type,
        "limit_price": float(parsed.limit_price or 0),
        "stop_price": float(parsed.stop_price) if parsed.stop_price not in (None, "") else None,
        "name_zh": parsed.name_zh,
        "note": note,
        "raw": parsed.raw,
        "legs": list(parsed.legs or []),
    }
    if parsed.extra.get("no_bracket"):
        data["no_bracket"] = True
    if reference is not None and reference.price > 0:
        data["reference_zh"] = reference.line
        data["reference_kind"] = reference.kind
        data["reference_price"] = reference.price
    return data


def _draft_message(order: dict) -> str:
    legs = list(order.get("legs") or [])
    if len(legs) >= 2:
        cnt_zh = "两条腿" if len(legs) == 2 else ("三条腿" if len(legs) == 3 else f"{len(legs)} 条腿")
        lines = [f"已写成一组草稿，{cnt_zh}一起确认："]
        labels = {"parent": "买入", "take_profit": "止盈卖出", "stop": "止损卖出"}
        for leg in legs:
            kind = "止损限价" if leg["order_type"] == "STP LMT" else "限价"
            line = (
                f"{labels.get(leg['role'], leg['role'])} {order['symbol']} {leg['qty']:g} 股 {kind} {float(leg['limit_price']):g}"
            )
            if leg.get("stop_price"):
                line += f"，触发价 {float(leg['stop_price']):g}"
            line += f"，预计金额 {float(leg['qty']) * float(leg['limit_price']):,.2f} 美元"
            lines.append(line)
        if order.get("note"):
            lines.append(str(order["note"]))
        if order.get("reference_zh"):
            lines.append(str(order["reference_zh"]))
        has_tp = any(leg.get("role") == "take_profit" for leg in legs)
        has_sl = any(leg.get("role") in {"stop", "stop_loss"} for leg in legs)
        if has_tp and has_sl:
            lines.append("父单成交后，止盈和止损才生效。一张成交，另一张自动撤销。还要你本人确认一次。交易开关默认关着。")
        elif has_tp:
            lines.append("父单成交后，止盈单才生效。还要你本人确认一次。交易开关默认关着。")
        else:
            lines.append("父单成交后，止损单才生效。还要你本人确认一次。交易开关默认关着。")
        return "\n".join(lines)
    side = "买入" if order["side"] == "BUY" else "卖出"
    kind = "止损限价" if order["order_type"] == "STP LMT" else "限价"
    bits = [
        f"已写成草稿：{order.get('name_zh') or order['symbol']} {order['symbol']} {side} {order['qty']:g} 股 {kind} {order['limit_price']:g}"
    ]
    if order.get("stop_price"):
        bits.append(f"触发价 {order['stop_price']:g}")
    bits.append(f"预计金额 {order['qty'] * order['limit_price']:,.2f} 美元")
    if order.get("no_bracket") and order.get("side") == "BUY":
        from ibkr_engine.chat.parse import NAKED_BUY_ZH, NAKED_MAX_LOSS_ZH

        bits.append(NAKED_BUY_ZH)
        bits.append(NAKED_MAX_LOSS_ZH)
    if order.get("note"):
        bits.append(str(order["note"]))
    bits.append("还要你本人确认之后才会下单。交易开关默认关着。")
    return "。".join(bits)


def _pack(parsed: Parsed) -> dict:
    pending = None
    if parsed.status == "ask":
        pending = {"kind": parsed.pending_kind or "field", "original": parsed.raw}
    return {
        "kind": parsed.status if parsed.status in {"ask", "reject", "unknown"} else "reject",
        "message": parsed.message,
        "pending": pending,
        "order": None,
    }


def _choice_index(text: str, choices: list[dict]) -> dict | None:
    t = (text or "").strip()
    if not t.isdigit():
        return None
    number = int(t)
    for row in choices:
        if int(row.get("n") or 0) == number or int(row.get("con_id") or 0) == number:
            return row
    return None


def handle_sentence(
    text: str,
    pending: dict | None,
    *,
    names: dict[str, CompanyName] | None = None,
    price_of: PriceFn,
    contracts_of: ContractFn,
    model: ModelFn | None = None,
    reference_of: ReferenceFn | None = None,
) -> dict:
    """返回 kind=draft|ask|reject，以及给面板看的中文。"""
    raw = (text or "").strip()
    table = names or {}
    caller = model or ask_cursor

    if pending and pending.get("kind") == "contract" and raw:
        picked = _choice_index(raw, list(pending.get("choices") or []))
        if picked is None:
            return {
                "kind": "ask",
                "message": "请回复列表里的序号。没有草稿。",
                "pending": pending,
                "order": None,
            }
        order = dict(pending.get("order") or {})
        row = dict(picked.get("row") or {})
        order["con_id"] = int(picked["con_id"])
        order["primary_exchange"] = str(row.get("primary_exchange") or "")
        order["long_name"] = str(row.get("long_name") or "")
        order["min_tick"] = row.get("min_tick") or 0.01
        return {"kind": "draft", "message": _draft_message(order), "pending": None, "order": order}

    sentence = raw
    if pending and pending.get("kind") == "side":
        word = side_reply(raw)
        if word:
            sentence = apply_side_word(str(pending.get("original") or ""), word)
        elif any(mark in raw for mark in ("股", "限价", "买入", "卖出")):
            sentence = raw
        else:
            return {
                "kind": "reject",
                "message": "只问这一次。没有听成买入或卖出。请整句再说。没有草稿。",
                "pending": None,
                "order": None,
            }
    elif pending and pending.get("original") and raw:
        if ("买入" in raw or "卖出" in raw) and ("股" in raw or "限价" in raw):
            sentence = raw
        else:
            sentence = f"{pending.get('original')} {raw}"

    parsed = parse_sentence(sentence, table)
    if parsed.status == "unknown":
        try:
            model_out = caller(sentence)
        except Exception:
            model_out = {"ok": False, "message": "模型暂时不可用。没有草稿，也没有下单。"}
        if not model_out.get("ok"):
            return {
                "kind": "reject",
                "message": str(model_out.get("message") or "模型暂时不可用。没有草稿，也没有下单。"),
                "pending": None,
                "order": None,
            }
        parsed = _parsed_from_fields(dict(model_out.get("fields") or {}), sentence)
        if parsed.status == "ok" and (not parsed.symbol or parsed.qty is None or parsed.limit_price is None):
            return {
                "kind": "reject",
                "message": "模型没有把代码、股数和价格填全。没有草稿。",
                "pending": None,
                "order": None,
            }
    if parsed.status == "ask" and not parsed.raw:
        parsed.raw = sentence
    if parsed.status == "ask" and pending is None:
        parsed.raw = sentence
    return _finish(parsed, price_of=price_of, contracts_of=contracts_of, reference_of=reference_of)
