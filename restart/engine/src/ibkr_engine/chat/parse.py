"""固定句式。认全了就不叫模型。认成别的订单类型就用中文拒绝。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ibkr_engine.company_names import CompanyName

_TICKER = re.compile(r"\b([A-Za-z]{1,5}(?:\.[A-Za-z])?)\b")
_SKIP_TICKERS = frozenset({"LMT", "STP", "DAY", "GTC", "USD", "ETF", "OPT", "STK", "MKT"})
_QTY = re.compile(r"(\d+(?:\.\d+)?)\s*股")
_LIMIT = re.compile(r"(?<!止损)限价\s*([0-9]+(?:\.[0-9]+)?)")
_TRIGGER = re.compile(r"(?:触发价|跌破|跌到|涨破|涨到)\s*([0-9]+(?:\.[0-9]+)?)")
_TAKE_PROFIT = re.compile(r"止盈(?:价)?\s*([0-9]+(?:\.[0-9]+)?)")
_STOP_LIMIT = re.compile(r"止损限价\s*([0-9]+(?:\.[0-9]+)?)")
_STOP_LOOSE = re.compile(r"止损(?:价)?\s*([0-9]+(?:\.[0-9]+)?)")

NAKED_BUY_ZH = "无止盈止损"
NAKED_MAX_LOSS_ZH = "最大亏损：不封顶，没有上限"
_NAKED_MARKS = (
    "无止盈止损",
    "裸买",
    "不要止盈止损",
    "不带止盈止损",
    "不加止盈止损",
)


def opts_out_of_bracket(text: str) -> bool:
    """峰哥写明这张买单不要止盈止损。默认仍是括号单，只有这几个说法才裸买。"""
    raw = text or ""
    return any(mark in raw for mark in _NAKED_MARKS)


def _without_naked(text: str) -> str:
    """辨订单类型时拿掉「无止盈止损」这几个字，避免被听成止损单。"""
    cleaned = text or ""
    for mark in _NAKED_MARKS:
        cleaned = cleaned.replace(mark, " ")
    return cleaned


@dataclass
class Parsed:
    status: str
    message: str = ""
    side: str = ""
    symbol: str = ""
    qty: float | None = None
    order_type: str = ""
    limit_price: float | None = None
    stop_price: float | None = None
    pending_kind: str = ""
    name_zh: str = ""
    raw: str = ""
    legs: list[dict] | None = None
    extra: dict = field(default_factory=dict)


def _has_explicit_side(text: str) -> tuple[bool, bool]:
    return "买入" in text, "卖出" in text


def _bare_side(text: str) -> str:
    """去掉「买入/卖出」之后还剩的「买」或「卖」。没有则返回空。两个都有则返回 both。"""
    buy_full, sell_full = _has_explicit_side(text)
    if buy_full or sell_full:
        return ""
    stripped = text
    has_buy = "买" in stripped
    has_sell = "卖" in stripped
    if has_buy and has_sell:
        return "both"
    if has_buy:
        return "buy"
    if has_sell:
        return "sell"
    return ""


def _tickers(text: str) -> list[str]:
    found: list[str] = []
    for match in _TICKER.finditer(text):
        token = match.group(1).upper()
        if token in _SKIP_TICKERS:
            continue
        if token not in found:
            found.append(token)
    return found


def _zh_symbols(text: str, names: dict[str, CompanyName]) -> list[str]:
    hits: list[tuple[int, str]] = []
    for symbol, entry in names.items():
        zh = (entry.zh or "").strip()
        if zh and zh in text:
            hits.append((len(zh), symbol.upper()))
    if not hits:
        return []
    hits.sort(key=lambda item: item[0], reverse=True)
    best = hits[0][0]
    out: list[str] = []
    for length, symbol in hits:
        if length != best:
            break
        if symbol not in out:
            out.append(symbol)
    return out


def _forbidden(text: str) -> str:
    upper = text.upper()
    if "市价" in text or re.search(r"\bMKT\b", upper) or "MARKET" in upper:
        return "这句被听成市价单。第一期不能下市价单。请改成限价，并写上价格。"
    if "止损市价" in text:
        return "这句被听成止损市价。第一期的止损要写成止损限价，并写上触发价和限价。"
    if any(word in text for word in ("期权", "看涨", "看跌")) or re.search(r"\b(CALL|PUT)\b", upper):
        return "这句被听成期权。第一期只做股票和 ETF。"
    if "跟踪" in text or "追踪" in text or "TRAIL" in upper:
        return "这句被听成跟踪单。第一期不做这种单。"
    if any(word in upper for word in ("MOC", "MOO", "LOC", "LOO", "VWAP")) or "集合竞价" in text or "算法" in text:
        return "这句被听成特殊订单。第一期只做限价和止损限价。"
    if "条件单" in text or "多腿" in text or "价差" in text or "跨式" in text:
        return "这句被听成组合或条件单。第一期只做限价和止损限价。"
    heard = _without_naked(text)
    if "止盈" in heard and "买" not in heard:
        if "卖" in text:
            return "这期只有买入会自动带止盈和止损。卖出请用限价或止损限价。没有草稿。"
        return "单独止盈这期不做。买入时会自动带上止盈和止损。卖出请直接说卖出和限价。"
    if "止损" in heard and "限价" not in heard and "触发价" not in heard and "跌" not in heard and "涨" not in heard:
        return "这句被听成止损市价。请写成止损限价，并写上触发价和限价。"
    return ""


def _order_type(text: str) -> str:
    heard = _without_naked(text)
    upper = heard.upper().replace("_", " ")
    if "止损限价" in heard or "STP LMT" in upper or "STPLMT" in upper:
        return "STP LMT"
    if "止损" in heard and ("限价" in heard or "触发价" in heard or "跌" in heard or "涨" in heard):
        return "STP LMT"
    if "限价" in heard or re.search(r"\bLMT\b", upper):
        return "LMT"
    return ""


def _num(match: re.Match[str] | None) -> float | None:
    if match is None:
        return None
    return float(match.group(1))


def parse_sentence(text: str, names: dict[str, CompanyName] | None = None) -> Parsed:
    """认一句中文。status 是 ok / ask / reject / unknown。"""
    raw = (text or "").strip()
    table = names or {}
    if not raw:
        return Parsed("reject", "没有输入。没有草稿。", raw=raw)
    blocked = _forbidden(raw)
    if blocked:
        return Parsed("reject", blocked, raw=raw)

    buy_full, sell_full = _has_explicit_side(raw)
    if buy_full and sell_full:
        return Parsed("reject", "这句里又有买入又有卖出。请只留一个方向。没有草稿。", raw=raw)
    bare = _bare_side(raw)
    if bare == "both":
        return Parsed(
            "ask",
            "这句里又有买又有卖。请只回复买入或卖出。",
            pending_kind="side",
            raw=raw,
        )
    if bare:
        word = "买" if bare == "buy" else "卖"
        return Parsed(
            "ask",
            f"这句里的「{word}」，是确认{'买入' if bare == 'buy' else '卖出'}吗？请回复买入或卖出。",
            pending_kind="side",
            raw=raw,
        )
    if not buy_full and not sell_full:
        kind = _order_type(raw)
        if kind or _QTY.search(raw) or _LIMIT.search(raw):
            return Parsed("ask", "这句没有写买入或卖出。请回复买入或卖出。", pending_kind="side", raw=raw)
        return Parsed("unknown", raw=raw)

    side = "BUY" if buy_full else "SELL"
    order_type = _order_type(raw)
    if not order_type:
        return Parsed("unknown", raw=raw)

    tickers = _tickers(raw)
    zh_hits = _zh_symbols(raw, table) if not tickers else []
    symbol = ""
    name_zh = ""
    if len(tickers) > 1:
        return Parsed("reject", "这句里有不止一个代码。请只留一个。没有草稿。", raw=raw)
    if len(tickers) == 1:
        symbol = tickers[0]
        entry = table.get(symbol)
        name_zh = entry.zh if entry else ""
    elif len(zh_hits) > 1:
        return Parsed("reject", "这个中文名对上了不止一个代码。请改用英文代码。没有草稿。", raw=raw)
    elif len(zh_hits) == 1:
        symbol = zh_hits[0]
        entry = table.get(symbol)
        name_zh = entry.zh if entry else ""
    else:
        return Parsed("ask", "没有看到股票代码。请回复代码，例如 AAPL。", pending_kind="symbol", raw=raw)

    qty_m = _QTY.search(raw)
    if qty_m is None:
        return Parsed(
            "ask",
            "没有看到股数。请回复数量，例如 10股。",
            pending_kind="qty",
            side=side,
            symbol=symbol,
            name_zh=name_zh,
            order_type=order_type,
            raw=raw,
        )
    qty = float(qty_m.group(1))
    if qty <= 0:
        return Parsed("reject", "股数必须大于 0。没有草稿。", raw=raw)

    if side == "BUY" and opts_out_of_bracket(raw) and (_TAKE_PROFIT.search(raw) or _TRIGGER.search(raw)):
        return Parsed(
            "reject",
            "这句又写了不带止盈止损，又写了止盈或止损价。请只留一种。没有草稿。",
            raw=raw,
        )
    if side == "BUY" and _wants_bracket(raw, order_type):
        return _parse_bracket(raw, symbol=symbol, qty=qty, name_zh=name_zh)

    limit = _num(_LIMIT.search(raw))
    stop = _num(_TRIGGER.search(raw))
    if order_type == "STP LMT":
        if limit is None or stop is None:
            return Parsed(
                "ask",
                "止损限价要两个价格：触发价，还有触发之后愿意成交的限价。请补上，例如「触发价 170 限价 168」。",
                pending_kind="stop_pair",
                side=side,
                symbol=symbol,
                qty=qty,
                order_type=order_type,
                name_zh=name_zh,
                raw=raw,
            )
        if limit <= 0 or stop <= 0:
            return Parsed("reject", "价格必须大于 0。没有草稿。", raw=raw)
    else:
        if limit is None:
            return Parsed(
                "ask",
                "没有看到限价。请回复限价，例如限价 180。",
                pending_kind="limit",
                side=side,
                symbol=symbol,
                qty=qty,
                order_type=order_type,
                name_zh=name_zh,
                raw=raw,
            )
        if limit <= 0:
            return Parsed("reject", "限价必须大于 0。没有草稿。", raw=raw)

    extra: dict = {}
    if side == "BUY" and order_type == "LMT" and opts_out_of_bracket(raw):
        extra["no_bracket"] = True
    return Parsed(
        "ok",
        side=side,
        symbol=symbol,
        qty=qty,
        order_type=order_type,
        limit_price=limit,
        stop_price=stop,
        name_zh=name_zh,
        raw=raw,
        extra=extra,
    )


def _wants_bracket(text: str, order_type: str) -> bool:
    """买入限价默认带止盈止损。写明无止盈止损或裸买时不带。单独的买入止损限价仍是一张单。"""
    if opts_out_of_bracket(text):
        return False
    if "止盈" in text:
        return True
    upper = text.upper()
    if order_type == "STP LMT" or "止损限价" in text or "STP" in upper:
        return False
    return order_type == "LMT"


def _parse_bracket(raw: str, *, symbol: str, qty: float, name_zh: str) -> Parsed:
    limits = [float(item) for item in _LIMIT.findall(raw)]
    parent = limits[0] if limits else None
    take_profit = _num(_TAKE_PROFIT.search(raw))
    trigger = _num(_TRIGGER.search(raw))
    if trigger is None:
        loose = _STOP_LOOSE.search(raw)
        if loose is not None:
            trigger = float(loose.group(1))
    stop_limit = _num(_STOP_LIMIT.search(raw))
    if stop_limit is None and len(limits) >= 2:
        stop_limit = limits[1]
    missing = []
    if parent is None:
        missing.append("买入限价")
    if take_profit is None:
        missing.append("止盈价")
    if trigger is None:
        missing.append("止损触发价")
    if stop_limit is None:
        missing.append("止损限价")
    if missing:
        return Parsed(
            "ask",
            "买入会自动带上止盈和止损。还缺"
            + "、".join(missing)
            + "。请补上，例如：止盈 200，触发价 170，限价 168。",
            pending_kind="bracket",
            side="BUY",
            symbol=symbol,
            qty=qty,
            order_type="LMT",
            name_zh=name_zh,
            raw=raw,
        )
    if min(parent, take_profit, trigger, stop_limit) <= 0:
        return Parsed("reject", "价格必须大于 0。没有草稿。", raw=raw)
    legs = [
        {"role": "parent", "side": "BUY", "order_type": "LMT", "qty": qty, "limit_price": parent, "stop_price": None},
        {
            "role": "take_profit",
            "side": "SELL",
            "order_type": "LMT",
            "qty": qty,
            "limit_price": take_profit,
            "stop_price": None,
        },
        {
            "role": "stop",
            "side": "SELL",
            "order_type": "STP LMT",
            "qty": qty,
            "limit_price": stop_limit,
            "stop_price": trigger,
        },
    ]
    return Parsed(
        "ok",
        side="BUY",
        symbol=symbol,
        qty=qty,
        order_type="LMT",
        limit_price=parent,
        name_zh=name_zh,
        raw=raw,
        legs=legs,
    )


def apply_side_word(original: str, side_word: str) -> str:
    """把单独的买或卖换成买入或卖出。已经写明的那一侧不动。"""
    text = original or ""
    if side_word == "买入":
        if "买入" in text:
            return text
        if "买" in text:
            return text.replace("买", "买入", 1)
        return f"买入 {text}"
    if side_word == "卖出":
        if "卖出" in text:
            return text
        if "卖" in text:
            return text.replace("卖", "卖出", 1)
        return f"卖出 {text}"
    return text


def side_reply(text: str) -> str:
    """短回复里的方向。整句新单不要走这里。"""
    t = (text or "").strip()
    if not t or len(t) > 12:
        return ""
    if any(mark in t for mark in ("股", "限价", "触发", "跌", "涨")):
        return ""
    if "买入" in t and "卖出" not in t:
        return "买入"
    if "卖出" in t and "买入" not in t:
        return "卖出"
    if t in {"买", "确认买"}:
        return "买入"
    if t in {"卖", "确认卖"}:
        return "卖出"
    return ""
