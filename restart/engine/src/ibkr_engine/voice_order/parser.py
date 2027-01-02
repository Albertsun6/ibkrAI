"""语音口令解析器：规则优先（<5ms）+ 可选沙盒模型兜底。

输出与 /api/order-ticket/preview 完全一致的 ticket payload。
本模块绝不引用 trading/submit.py，绝不调用报单方法。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable

from ibkr_engine.company_names import COMMON_COMPANY_ALIASES, CompanyName, _shorten_zh, resolve_company_alias
from ibkr_engine.voice_order.normalize import CORRECTION_MESSAGE, extract_expiry, normalize_spoken_text

_TICKER = re.compile(r"(?<![A-Za-z0-9.])([A-Za-z]{1,5}(?:\.[A-Za-z])?)(?![A-Za-z0-9])")
_SKIP_TICKERS = frozenset(
    {
        "LMT",
        "MKT",
        "STP",
        "LIT",
        "MIT",
        "MOC",
        "LOC",
        "OCA",
        "DAY",
        "GTC",
        "IOC",
        "GTD",
        "USD",
        "ETF",
        "OPT",
        "STK",
        "CALL",
        "PUT",
        "MID",
        "BID",
        "ASK",
        "NAT",
        "TRAIL",
        "LIMIT",
        "STOP",
        "BUY",
        "SELL",
        "SHORT",
        "CLOSE",
        "COVER",
        "ORDER",
    }
)
_QTY_STK = re.compile(r"(\d+(?:\.\d+)?)\s*股")
_QTY_OPT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:张|手|份)")
_PER_UNIT = re.compile(r"(?:块钱|块|元|美元|美金|刀)\s*(?:每|1)\s*[股张]|每\s*1?\s*[股张]")
_CHANGED = re.compile(r"\d[^\d]{0,8}(?:改成|改为|换成)[^\d]{0,4}\d")
_LIMIT = re.compile(r"(?<!止损)限价\s*([0-9]+(?:\.[0-9]+)?)")
_LIMIT_HOMOPHONE = re.compile(r"(?<!止损)现价\s*([0-9]+(?:\.[0-9]+)?)")
_STOP_LIMIT = re.compile(r"止损限价\s*([0-9]+(?:\.[0-9]+)?)")
_TAKE_PROFIT = re.compile(r"止盈(?:价|限价)?\s*([0-9]+(?:\.[0-9]+)?)")
_STOP_TRIG = re.compile(r"止损(?:触发价|触发|价)?\s*([0-9]+(?:\.[0-9]+)?)")
_TRIGGER = re.compile(r"(?:触发价|触发|跌破|跌到|涨破|涨到|触及|高于|低于)\s*([0-9]+(?:\.[0-9]+)?)")
_UND_COND = re.compile(r"(?:当|如果)?[^,，。]*?正股\s*(涨破|涨到|高于|大于等于|>=|≥|跌破|跌到|低于|小于等于|<=|≤)\s*([0-9]+(?:\.[0-9]+)?)")
_GEN_PX_COND = re.compile(r"(?:当|如果)\s*([A-Za-z\u4e00-\u9fff]{1,12}?)\s*(涨破|涨到|高于|>=|≥|跌破|跌到|低于|<=|≤)\s*([0-9]+(?:\.[0-9]+)?)")
_PCT_COND = re.compile(r"(?:涨超|涨幅(?:超过|大于|>=|≥)|跌超|跌幅(?:超过|大于|>=|≥))\s*([0-9]+(?:\.[0-9]+)?)\s*%")
_VOL_COND = re.compile(r"成交量\s*(?:大于|超过|高于|>=|≥|小于|低于|<=|≤)\s*([0-9]+)")
_TRAIL_PCT = re.compile(r"(?:回落|回撤|追踪|跟踪)\s*([0-9]+(?:\.[0-9]+)?)\s*%")
_TRAIL_AMT = re.compile(r"(?:回落|回撤|追踪|跟踪)\s*\$?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:美元|块|元)?")
_LMT_OFFSET = re.compile(r"(?:限价偏移|偏移)\s*([0-9]+(?:\.[0-9]+)?)")
_OPT_STRIKE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(?:的)?\s*(?:看涨|看跌|认购|认沽|购|沽|(?:CALL|PUT|C|P)\b)", re.IGNORECASE)
_OPT_RIGHT_C = re.compile(r"(?:看涨|认购|购期权|\bCALL\b|\b[0-9]+(?:\.[0-9]+)?\s*C\b)", re.IGNORECASE)
_OPT_RIGHT_P = re.compile(r"(?:看跌|认沽|沽期权|\bPUT\b|\b[0-9]+(?:\.[0-9]+)?\s*P\b)", re.IGNORECASE)

_COMMON_ZH = {
    "苹果": "AAPL",
    "特斯拉": "TSLA",
    "英伟达": "NVDA",
    "微软": "MSFT",
    "谷歌": "GOOGL",
    "亚马逊": "AMZN",
    "脸书": "META",
    "奈飞": "NFLX",
    "台积电": "TSM",
    "博通": "AVGO",
    "超微": "AMD",
    "英特尔": "INTC",
    "阿里巴巴": "BABA",
    "阿里": "BABA",
    "拼多多": "PDD",
    "标普": "SPY",
    "纳指": "QQQ",
    "闪迪": "SNDK",
    "山地": "SNDK",
    "美光": "MU",
    "应用材料": "AMAT",
    "科磊": "KLAC",
    "泛林": "LRCX",
}


_RANGE_LOW = re.compile(r"(?:日内低点|今日低点|低点|日低|最低(?:看|到|价|位)?)\s*([0-9]+(?:\.[0-9]+)?)")
_RANGE_HIGH = re.compile(r"(?:日内高点|今日高点|高点|日高|最高(?:看|到|价|位)?)\s*([0-9]+(?:\.[0-9]+)?)")
_RANGE_PAIR = re.compile(r"(?:高低点|日内区间|区间|波动|范围)\s*(?:是|为|在)?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:到|至|~|-|—|和)\s*([0-9]+(?:\.[0-9]+)?)")
_NUM_BOTH_PAIR = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(?:到|至|~|-|—)\s*([0-9]+(?:\.[0-9]+)?)")


_COLLOQ_UNIT_PRICE = re.compile(
    r"(?:以|按|在|挂)?\s*\$\s*([0-9]+(?:\.[0-9]+)?)|(?:以|按|在|挂)?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:块钱|块|元|美元|美金|刀)(?:每股|一股|一张)?"
)
_COLLOQ_PREP_PRICE = re.compile(
    r"(?:以|按)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:的价格|价位|价)?(?=\s*(?:买入|卖出|买|卖|平仓|清仓|开多|开空|做多|做空)|$)"
    r"|([0-9]+(?:\.[0-9]+)?)\s*(?:的价格|价位)"
    r"|(?:价格|价位|挂价|出价)\s*([0-9]+(?:\.[0-9]+)?)"
)
_DATE_STRIP_RES = (
    re.compile(r"(?<!\d)20\d{2}(?:0[1-9]|1[0-2])(?:[0-2]\d|3[01])(?!\d)"),
    re.compile(r"20\d{2}\s*[年\-/\.]\s*\d{1,2}\s*[月\-/\.]\s*\d{1,2}\s*[日号]?"),
    re.compile(r"(?<!\d)\d{1,2}\s*月\s*\d{1,2}\s*[日号]"),
    re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:[0-2]\d|3[01])(?!\d)"),
)


def _extract_limit_match(text: str) -> re.Match[str] | None:
    return _LIMIT.search(text) or _LIMIT_HOMOPHONE.search(text)


_COLLOQ_BARE_NUM = re.compile(
    r"(?<![A-Za-z0-9.%-])([0-9]+(?:\.[0-9]+)?)(?![A-Za-z0-9.%-]|(?:\s*(?:号|单|笔|次|天|日|月|年|周|倍|折|成|档|分钟|秒|小时)))"
)
_COLLOQ_TRAILING_BARE_NUM = re.compile(r"(?:[,，、\s]+)([0-9]+(?:\.[0-9]+)?)[。!！\s]*$")
_REALTIME_NOW_OR_MKT_RE = re.compile(
    r"(?:现价|最新价|当前价|市价|买[一1](?:价)?(?![0-9股张手份])|卖[一1](?:价)?(?![0-9股张手份])|对手价|中间价|中位价|\b(?:MKT|BID|ASK|MID|NATURAL)\b)",
    re.IGNORECASE,
)


def _extract_colloquial_limit_px(
    norm: str, *, symbol: str, is_opt: bool, allow_bare: bool = False
) -> float | None:
    """在显式「限价」缺失且已明确股/张数或平仓意图时，从剩余文本提取唯一口语限价（如 50块 / $50 / 以50卖出 / 买100股SPCX，142）。"""
    scrubbed = norm
    strip_res = [
        *_DATE_STRIP_RES,
        _STOP_LIMIT,
        _TAKE_PROFIT,
        _STOP_TRIG,
        _UND_COND,
        _GEN_PX_COND,
        _TRIGGER,
        _PCT_COND,
        _VOL_COND,
        _TRAIL_PCT,
        _TRAIL_AMT,
        _LMT_OFFSET,
        _RANGE_LOW,
        _RANGE_HIGH,
        _RANGE_PAIR,
        _QTY_STK,
        _QTY_OPT,
    ]
    if is_opt:
        strip_res.append(_OPT_STRIKE)
    for pat in strip_res:
        scrubbed = pat.sub(" ", scrubbed)
    if symbol:
        scrubbed = re.sub(rf"(?<![A-Za-z0-9.]){re.escape(symbol)}(?![A-Za-z0-9])", " ", scrubbed, flags=re.IGNORECASE)

    found: list[float] = []
    for pat in (_COLLOQ_UNIT_PRICE, _COLLOQ_PREP_PRICE):
        for m in pat.finditer(scrubbed):
            raw_num = next((g for g in m.groups() if g), "")
            if not raw_num:
                continue
            try:
                val = float(raw_num)
            except ValueError:
                continue
            if val > 0 and not any(abs(val - x) <= 1e-6 for x in found):
                found.append(val)
    if found:
        return found[0] if len(found) == 1 else None
    if not allow_bare or is_opt or _REALTIME_NOW_OR_MKT_RE.search(norm):
        return None
    bare: list[float] = []
    for m in _COLLOQ_BARE_NUM.finditer(scrubbed):
        try:
            val = float(m.group(1))
        except ValueError:
            continue
        if val > 0 and not any(abs(val - x) <= 1e-6 for x in bare):
            bare.append(val)
    if len(bare) != 1:
        return None
    m_tail = _COLLOQ_TRAILING_BARE_NUM.search(scrubbed)
    if not m_tail:
        return None
    try:
        tail_val = float(m_tail.group(1))
    except ValueError:
        return None
    return tail_val if abs(tail_val - bare[0]) <= 1e-6 else None


_DEICTIC_CURRENT_RE = re.compile(r"(?:这只|这支|当前(?:这只|这支|标的|股票)?|该股|此股|手头这只)")


_EN_WORD_SPAN_RE = re.compile(r"[A-Za-z][A-Za-z0-9.&-]*(?:\s+[A-Za-z][A-Za-z0-9.&-]*){0,2}")


def _scan_symbol_in_text(text: str, names: dict[str, CompanyName]) -> str:
    # 1) 优先匹配中英公司名与多词别名（如 SpaceX / Space X / 斯佩斯X -> SPCX，避免被 1-5 字母代码截断为 SPACE/X）
    best_len = 0
    best_sym = ""
    for sym, entry in (names or {}).items():
        for zh in ((entry.zh or "").strip(), _shorten_zh((entry.zh or "").strip())):
            if zh and len(zh) >= 2 and zh in text and len(zh) > best_len:
                best_len = len(zh)
                best_sym = sym.upper()
    for alias, sym in COMMON_COMPANY_ALIASES.items():
        if not alias.isascii() and alias in text and len(alias) > best_len:
            best_len = len(alias)
            best_sym = sym.upper()
    for zh, sym in _COMMON_ZH.items():
        if zh in text and len(zh) > best_len:
            best_len = len(zh)
            best_sym = sym.upper()
    if best_sym:
        return best_sym

    for span_m in _EN_WORD_SPAN_RE.finditer(text):
        words = span_m.group(0).split()
        for win_len in range(len(words), 0, -1):
            for start_i in range(0, len(words) - win_len + 1):
                cand = " ".join(words[start_i : start_i + win_len])
                if cand.upper() in _SKIP_TICKERS:
                    continue
                resolved = resolve_company_alias(cand, names)
                if resolved and resolved.upper() not in _SKIP_TICKERS:
                    return resolved.upper()

    for match in _TICKER.finditer(text):
        tok = match.group(1).upper()
        if tok not in _SKIP_TICKERS:
            return tok
    return ""


def _find_symbol(text: str, names: dict[str, CompanyName], default_symbol: str, *, allow_default_symbol: bool = True) -> str:
    # 跨标的触发条件句（如「当苹果涨到200，买入TSLA 10股限价150」）先剥离条件从句，优先识别主委托标的
    main_clause = _GEN_PX_COND.sub(" ", _UND_COND.sub(" ", text))
    sym = _scan_symbol_in_text(main_clause, names)
    if sym:
        return sym
    sym = _scan_symbol_in_text(text, names)
    if sym:
        return sym
    if not allow_default_symbol and not _DEICTIC_CURRENT_RE.search(text):
        return ""
    return (default_symbol or "").strip().upper()


def _op_from_word(word: str) -> str:
    if any(k in word for k in ("跌", "低", "小", "<", "≤")):
        return "le"
    return "ge"


def _is_option_utterance(text: str) -> bool:
    upper = text.upper()
    if any(w in text for w in ("期权", "看涨", "看跌", "认购", "认沽")):
        return True
    if re.search(r"\b(CALL|PUT)\b", upper):
        return True
    if _QTY_OPT.search(text) and _OPT_STRIKE.search(text):
        return True
    return False


def parse_voice_order(
    utterance: str,
    *,
    names: dict[str, CompanyName] | None = None,
    default_symbol: str = "",
    allow_default_symbol: bool = True,
    now: datetime | None = None,
    model_fn: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """把一句中文语音口令解析为标准 ticket payload。缺字段时不猜，返回 partial 与明确中文提示。"""
    raw = (utterance or "").strip()
    if not raw:
        return {"ok": False, "partial": {}, "message": "没有收到语音指令"}
    norm = normalize_spoken_text(raw)
    table = names or {}

    if any(w in norm for w in ("价差", "铁鹰", "跨式", "宽跨", "多腿", "备兑组合")):
        return {"ok": False, "partial": {}, "message": "多腿期权组合（BAG）本阶段暂未开放，请说单腿期权或正股指令"}

    symbol = _find_symbol(norm, table, default_symbol, allow_default_symbol=allow_default_symbol)
    if not symbol:
        return {"ok": False, "partial": {}, "message": "没有识别到股票代码，请说出代码或中文名，例如 AAPL 或英伟达"}

    range_q = parse_range_voice_query(raw, names=table, default_symbol=symbol)
    if range_q is not None and not _OPT_STRIKE.search(norm):
        return {
            "ok": False,
            "kind": "range_strategy",
            "range_query": range_q,
            "partial": {"symbol": range_q["symbol"]},
            "message": f"已识别 {range_q['symbol']} 日内区间 {range_q['low_price']:.2f}–{range_q['high_price']:.2f} 期权测算口令",
        }

    is_opt = _is_option_utterance(norm)
    tif = "GTC" if ("GTC" in norm.upper() or "撤销前有效" in norm) else ("IOC" if "IOC" in norm.upper() else "DAY")
    explicit_rth_only = any(k in norm for k in ("仅盘中", "只要盘中", "只限盘中", "不含盘外"))
    explicit_no_weekend = any(k in norm for k in ("不含周末", "不要周末", "不交易周末", "关闭周末", "非周末", "去掉周末", "仅盘外", "仅23"))
    include_early = (
        any(k in norm for k in ("周末", "24小时", "24/7", "全天候"))
        and not is_opt
        and not explicit_rth_only
        and not explicit_no_weekend
    )
    outside_rth = (
        (include_early or any(k in norm for k in ("盘前", "盘后", "夜盘", "盘外", "全时段")))
        and not is_opt
        and not explicit_rth_only
    )

    # 1) 持仓独立止盈止损 OCA
    if ("持仓" in norm or "OCA" in norm.upper()) and ("止盈" in norm and "止损" in norm) and "买入" not in norm:
        qty_m = (_QTY_OPT if is_opt else _QTY_STK).search(norm)
        tp_m = _TAKE_PROFIT.search(norm)
        sl_m = _STOP_TRIG.search(norm)
        sl_lmt_m = _STOP_LIMIT.search(norm)
        sl_lmt = float(sl_lmt_m.group(1)) if sl_lmt_m else (float(sl_m.group(1)) if sl_m else None)
        payload: dict[str, Any] = {
            "symbol": symbol,
            "sec_type": "OPT" if is_opt else "STK",
            "intent": "oca_tp_sl",
            "order_type": "OCA",
            "tif": tif,
            "qty": float(qty_m.group(1)) if qty_m else None,
            "take_profit_price": float(tp_m.group(1)) if tp_m else None,
            "stop_loss_price": float(sl_m.group(1)) if sl_m else None,
            "stop_loss_limit": sl_lmt,
        }
        if is_opt:
            expiry = extract_expiry(norm, now=now)
            right = "C" if _OPT_RIGHT_C.search(norm) else ("P" if _OPT_RIGHT_P.search(norm) else "")
            strike_m = _OPT_STRIKE.search(norm)
            strike = float(strike_m.group(1)) if strike_m else None
            payload["expiry"] = expiry
            payload["strike"] = strike
            payload["right"] = right
            payload["outside_rth"] = False
            missing_oca_opt = []
            if not expiry:
                missing_oca_opt.append("到期日")
            if strike is None:
                missing_oca_opt.append("行权价")
            if not right:
                missing_oca_opt.append("看涨/看跌")
            if missing_oca_opt:
                return {"ok": False, "partial": payload, "message": f"识别到 {symbol} 期权持仓 OCA，还缺：{'、'.join(missing_oca_opt)}"}
        if not payload["take_profit_price"] or not payload["stop_loss_price"]:
            return {"ok": False, "partial": payload, "message": "持仓止盈止损 OCA 需要同时说出止盈价和止损触发价"}
        return {"ok": True, "payload": payload, "message": ""}

    # 1.5) 先识别盘口报价模式并剥离，避免「买一/卖一」污染买卖方向判断（排除「卖100股/买1张」等数量表达）
    upper_norm = norm.upper()
    price_mode = ""
    if re.search(r"买[一1](?:价)?(?![0-9股张手份])", norm) or re.search(r"\bBID\b", upper_norm):
        price_mode = "bid"
    elif re.search(r"卖[一1](?:价)?(?![0-9股张手份])", norm) or re.search(r"\bASK\b", upper_norm):
        price_mode = "ask"
    elif "对手价" in norm or re.search(r"\bNATURAL\b", upper_norm):
        price_mode = "natural"
    elif "中间价" in norm or "中位价" in norm or re.search(r"\bMID\b", upper_norm):
        price_mode = "mid"
    side_text = re.sub(
        r"买[一1](?:价)?(?![0-9股张手份])|卖[一1](?:价)?(?![0-9股张手份])|\b(?:BID|ASK|NATURAL|MID)\b|对手价|中间价|中位价",
        "",
        norm,
        flags=re.IGNORECASE,
    )

    # 方向与意图（平仓允许不先写买/卖，交由持仓正负决定；若显式说出买入/卖出则沿用）
    is_close = "平仓" in side_text or "清仓" in side_text or "全平" in side_text
    has_buy = "买入" in side_text or "买" in side_text or "做多" in side_text or "开多" in side_text
    has_sell = "卖出" in side_text or "卖" in side_text or "做空" in side_text or "开空" in side_text
    if has_buy and has_sell:
        # 括号单允许「买入 ... 止盈卖出 ...」：看动作首词
        if side_text.find("买") < side_text.find("卖"):
            side = "BUY"
        else:
            side = "SELL"
    elif has_buy:
        side = "BUY"
    elif has_sell:
        side = "SELL"
    elif is_close:
        side = ""
    else:
        return {"ok": False, "partial": {"symbol": symbol}, "message": "请明确说出「买入」、「卖出」或「平仓」"}
    intent = "close" if is_close else "open"

    # 数量。听到两个不同的数就反问，不挑一个用
    said = _VOL_COND.sub(" ", _PER_UNIT.sub(" ", norm))
    if _CHANGED.search(norm) or any(len({float(x) for x in pat.findall(said)}) > 1 for pat in (_QTY_STK, _QTY_OPT)):
        return {"ok": False, "partial": {}, "message": CORRECTION_MESSAGE}
    qty_m = (_QTY_OPT if is_opt else _QTY_STK).search(norm) or _QTY_OPT.search(norm) or _QTY_STK.search(norm)
    qty = float(qty_m.group(1)) if qty_m else None

    # 2) 单腿期权（支持正股价格触发 + LMT / STP LMT / TRAIL LIMIT + bid/ask/mid/natural！）
    if is_opt:
        expiry = extract_expiry(norm, now=now)
        right = "C" if _OPT_RIGHT_C.search(norm) else ("P" if _OPT_RIGHT_P.search(norm) else "")
        strike_m = _OPT_STRIKE.search(norm)
        strike = float(strike_m.group(1)) if strike_m else None
        limit_m = _extract_limit_match(norm)
        limit_px = float(limit_m.group(1)) if limit_m else None
        tp_m = _TAKE_PROFIT.search(norm)
        sl_m = _STOP_TRIG.search(norm)
        sl_lmt_m = _STOP_LIMIT.search(norm)
        has_tp_word = "止盈" in norm
        has_sl_word = "止损" in norm
        und_m = _UND_COND.search(norm)
        underlying_trigger = None
        if und_m:
            underlying_trigger = {
                "op": _op_from_word(und_m.group(1)),
                "price": float(und_m.group(2)),
            }

        opt_otype = "LMT"
        opt_stop_px: float | None = None
        opt_trail_pct: float | None = None
        opt_trail_amt: float | None = None
        opt_lmt_offset: float | None = None
        want_bracket = False
        bracket_err = ""
        if "回落" in norm or "回撤" in norm or "移动止损" in norm or "追踪止损" in norm or "跟踪止损" in norm or "TRAIL LIMIT" in upper_norm:
            opt_otype = "TRAIL LIMIT"
            tpct = _TRAIL_PCT.search(norm)
            if tpct:
                opt_trail_pct = float(tpct.group(1))
            else:
                tamt = _TRAIL_AMT.search(norm)
                if tamt:
                    opt_trail_amt = float(tamt.group(1))
            off_m = _LMT_OFFSET.search(norm)
            opt_lmt_offset = float(off_m.group(1)) if off_m else 0.05
            trig_m = sl_m or _TRIGGER.search(norm)
            if trig_m:
                opt_stop_px = float(trig_m.group(1))
        elif has_tp_word or (has_sl_word and (limit_px is not None or bool(price_mode))):
            # 限价开仓可单独附止盈、单独附止损，或双附止盈止损；不完整数字则报错，绝不静默丢弃或误转 STP LMT
            if is_close:
                bracket_err = "平仓不附带止盈止损，请改用持仓止盈止损 OCA"
            elif underlying_trigger is not None:
                bracket_err = "附带止盈止损的括号单暂不支持叠加正股条件触发"
            elif has_tp_word and not tp_m:
                bracket_err = "提到了止盈但未识别到止盈价格，请补充如「止盈 6.0」"
            elif has_sl_word and not sl_m:
                bracket_err = "提到了止损但未识别到止损触发价，请补充如「止损触发 3.0」"
            else:
                want_bracket = True
        elif "止损限价" in norm or has_sl_word:
            opt_otype = "STP LMT"
            trig_m = sl_m or _TRIGGER.search(norm)
            opt_stop_px = float(trig_m.group(1)) if trig_m else None
            if sl_lmt_m:
                limit_px = float(sl_lmt_m.group(1))
        if opt_otype == "LMT" and limit_px is None and not price_mode and (qty is not None or is_close):
            limit_px = _extract_colloquial_limit_px(norm, symbol=symbol, is_opt=True)
        payload = {
            "symbol": symbol,
            "sec_type": "OPT",
            "side": side,
            "intent": intent,
            "qty": qty,
            "order_type": opt_otype,
            "expiry": expiry,
            "strike": strike,
            "right": right,
            "limit_price": limit_px,
            "stop_price": opt_stop_px,
            "trailing_percent": opt_trail_pct,
            "trail_amount": opt_trail_amt,
            "lmt_price_offset": opt_lmt_offset,
            "trail_stop_price": opt_stop_px if opt_otype == "TRAIL LIMIT" else None,
            "price_mode": "" if limit_px is not None else price_mode,
            "tif": tif,
            "outside_rth": False,
        }
        if want_bracket and (tp_m or sl_m):
            if tp_m:
                payload["take_profit"] = True
                payload["take_profit_price"] = float(tp_m.group(1))
            if sl_m:
                sl_lmt = float(sl_lmt_m.group(1)) if sl_lmt_m else float(sl_m.group(1))
                payload["stop_loss"] = True
                payload["stop_loss_price"] = float(sl_m.group(1))
                payload["stop_loss_limit"] = sl_lmt
        if underlying_trigger:
            payload["underlying_trigger"] = underlying_trigger
        if bracket_err:
            return {"ok": False, "partial": payload, "message": bracket_err}
        missing = []
        if not expiry:
            missing.append("到期日")
        if strike is None:
            missing.append("行权价")
        if not right:
            missing.append("看涨/看跌")
        if qty is None and not is_close:
            missing.append("张数")
        if opt_otype == "LMT" and limit_px is None and not payload["price_mode"]:
            missing.append("限价（或说买一/卖一/中间价）")
        elif opt_otype == "STP LMT":
            if opt_stop_px is None:
                missing.append("止损触发价")
            if limit_px is None and not payload["price_mode"]:
                missing.append("止损限价")
        elif opt_otype == "TRAIL LIMIT" and opt_trail_pct is None and opt_trail_amt is None:
            missing.append("追踪比例或金额")
        if missing:
            return {"ok": False, "partial": payload, "message": f"已识别 {symbol} 期权，还缺：{'、'.join(missing)}"}
        return {"ok": True, "payload": payload, "message": ""}

    # 3) 正股订单类型与条件
    conditions: list[dict[str, Any]] = []
    pct_m = _PCT_COND.search(norm)
    if pct_m:
        val = float(pct_m.group(1))
        is_drop = "跌" in pct_m.group(0)
        conditions.append({"k": "pct", "op": "le" if is_drop else "ge", "v": -val if is_drop else val, "symbol": symbol})
    vol_m = _VOL_COND.search(norm)
    if vol_m:
        conditions.append({"k": "vol", "op": _op_from_word(vol_m.group(0)), "v": int(vol_m.group(1)), "symbol": symbol})
    gpx_m = _GEN_PX_COND.search(norm)
    if gpx_m and "止损" not in norm and "反弹" not in norm and "触及" not in norm:
        cond_sym = _find_symbol(gpx_m.group(1), table, symbol) or symbol
        conditions.append(
            {
                "k": "px",
                "op": _op_from_word(gpx_m.group(2)),
                "v": float(gpx_m.group(3)),
                "symbol": cond_sym,
            }
        )

    order_type = "LMT"
    limit_m = _extract_limit_match(norm)
    limit_px = float(limit_m.group(1)) if limit_m else None
    stop_px: float | None = None
    trailing_pct: float | None = None
    trail_amt: float | None = None
    lmt_offset: float | None = None

    if "回落" in norm or "回撤" in norm or "移动止损" in norm or "追踪止损" in norm or "跟踪止损" in norm:
        order_type = "TRAIL LIMIT"
        tpct = _TRAIL_PCT.search(norm)
        if tpct:
            trailing_pct = float(tpct.group(1))
        else:
            tamt = _TRAIL_AMT.search(norm)
            if tamt:
                trail_amt = float(tamt.group(1))
        off_m = _LMT_OFFSET.search(norm)
        lmt_offset = float(off_m.group(1)) if off_m else 0.05
    elif "反弹" in norm or "触及限价" in norm or "LIT" in norm.upper():
        order_type = "LIT"
        trig_m = _TRIGGER.search(norm)
        stop_px = float(trig_m.group(1)) if trig_m else None
    elif "触及市价" in norm or "MIT" in norm.upper():
        order_type = "MIT"
        trig_m = _TRIGGER.search(norm)
        stop_px = float(trig_m.group(1)) if trig_m else None
    elif "收盘市价" in norm or "MOC" in norm.upper():
        order_type = "MOC"
    elif "收盘限价" in norm or "LOC" in norm.upper():
        order_type = "LOC"
    elif "市价" in norm or "MKT" in norm.upper():
        order_type = "MKT"
    elif (not (side == "BUY" and limit_m is not None)) and (
        "止损限价" in norm or ("止损" in norm and side == "SELL" and "止盈" not in norm)
    ):
        order_type = "STP LMT"
        trig_m = _STOP_TRIG.search(norm) or _TRIGGER.search(norm)
        stop_px = float(trig_m.group(1)) if trig_m else None
        sl_lmt_m = _STOP_LIMIT.search(norm)
        if sl_lmt_m:
            limit_px = float(sl_lmt_m.group(1))
    inferred_bare_limit = False
    if order_type == "LMT" and limit_px is None and not price_mode and (qty is not None or is_close):
        limit_px = _extract_colloquial_limit_px(norm, symbol=symbol, is_opt=False, allow_bare=False)
        if limit_px is None:
            bare_px = _extract_colloquial_limit_px(norm, symbol=symbol, is_opt=False, allow_bare=True)
            if bare_px is not None:
                limit_px = bare_px
                inferred_bare_limit = True

    eff_early = include_early
    eff_rth = outside_rth
    if not eff_early and not explicit_rth_only and not explicit_no_weekend and order_type == "LMT" and tif == "DAY" and now is not None:
        from ibkr_engine.us_session import session_status

        if str(session_status(now, for_orders=True).get("kind") or "") in {"weekend_24_7", "early"}:
            eff_early = True
            eff_rth = True
    if order_type != "LMT" or tif != "DAY":
        eff_early = False
    payload = {
        "symbol": symbol,
        "sec_type": "STK",
        "side": side,
        "intent": intent,
        "qty": qty,
        "order_type": order_type,
        "limit_price": limit_px,
        "price_mode": "" if limit_px is not None else price_mode,
        "stop_price": stop_px,
        "trailing_percent": trailing_pct,
        "trail_amount": trail_amt,
        "lmt_price_offset": lmt_offset,
        "tif": tif,
        "outside_rth": eff_rth,
        "include_early": eff_early,
        "conditions": conditions,
    }
    if inferred_bare_limit:
        payload["_inferred_bare_limit"] = True

    # 买入附带单腿/双腿止盈止损括号单
    if "止盈" in norm or "止损" in norm:
        if order_type in {"STP LMT", "TRAIL LIMIT"}:
            pass
        elif side == "BUY" and order_type == "LMT":
            if intent == "close":
                return {"ok": False, "partial": payload, "message": "平仓不附带止盈止损，请改用持仓 OCA 口令"}
            if conditions:
                return {"ok": False, "partial": payload, "message": "附带止盈止损的括号单暂不支持叠加触发条件"}
            has_tp_word = "止盈" in norm
            has_sl_word = "止损" in norm
            tp_m = _TAKE_PROFIT.search(norm) if has_tp_word else None
            sl_m = (_STOP_TRIG.search(norm) or _TRIGGER.search(norm)) if has_sl_word else None
            sl_lmt_m = _STOP_LIMIT.search(norm) if has_sl_word else None
            if has_tp_word and not tp_m:
                return {"ok": False, "partial": payload, "message": "提到了止盈但未识别到止盈价格，禁止静默丢失保护条款"}
            if has_sl_word and not sl_m:
                return {"ok": False, "partial": payload, "message": "提到了止损但未识别到止损触发价，禁止静默丢失保护条款"}
            if tp_m:
                payload["take_profit"] = True
                payload["take_profit_price"] = float(tp_m.group(1))
            if sl_m:
                payload["stop_loss"] = True
                payload["stop_loss_price"] = float(sl_m.group(1))
                payload["stop_loss_limit"] = float(sl_lmt_m.group(1)) if sl_lmt_m else float(sl_m.group(1))
        else:
            return {"ok": False, "partial": payload, "message": "当前口令的止盈/止损条款未能完整表达，请改用标准括号单或持仓 OCA 口令"}

    missing_stk = []
    if qty is None and not is_close:
        missing_stk.append("股数")
    if (order_type == "LOC" or order_type == "LMT" and not price_mode) and limit_px is None:
        missing_stk.append("限价")
    if order_type in {"STP LMT", "LIT"}:
        if stop_px is None:
            missing_stk.append("触发价")
        if limit_px is None:
            missing_stk.append("限价")
    if order_type == "MIT" and stop_px is None:
        missing_stk.append("触发价")
    if order_type == "TRAIL LIMIT" and trailing_pct is None and trail_amt is None:
        missing_stk.append("追踪比例或金额")

    if missing_stk:
        if model_fn is not None:
            try:
                fallback = model_fn(raw)
                if isinstance(fallback, dict) and fallback.get("ok") and isinstance(fallback.get("payload"), dict):
                    return fallback
            except Exception:
                pass
        return {
            "ok": False,
            "partial": payload,
            "message": f"已识别 {symbol} {'买入' if side == 'BUY' else '卖出'} {order_type}，还缺：{'、'.join(missing_stk)}",
        }
    return {"ok": True, "payload": payload, "message": ""}


def parse_range_voice_query(
    utterance: str,
    *,
    names: dict[str, CompanyName] | None = None,
    default_symbol: str = "",
) -> dict[str, Any] | None:
    """识别「股票日内高低点 -> 计算最优 Call/Put 买卖价」语音口令。"""
    raw = (utterance or "").strip()
    if not raw or "自动交易" in raw:  # 自动交易也报高低点，那是填计划，不是算期权
        return None
    norm = normalize_spoken_text(raw)
    has_range_cue = any(w in norm for w in ("高低点", "日内区间", "高点", "低点", "日高", "日低")) or (
        ("最高" in norm and "最低" in norm)
    )
    if not has_range_cue:
        return None
    low_m = _RANGE_LOW.search(norm)
    high_m = _RANGE_HIGH.search(norm)
    pair_m = _RANGE_PAIR.search(norm)
    low_px: float | None = float(low_m.group(1)) if low_m else None
    high_px: float | None = float(high_m.group(1)) if high_m else None
    if (low_px is None or high_px is None) and pair_m:
        a, b = float(pair_m.group(1)), float(pair_m.group(2))
        low_px, high_px = min(a, b), max(a, b)
    elif (low_px is None or high_px is None):
        num_m = _NUM_BOTH_PAIR.search(norm)
        if num_m and any(w in norm for w in ("期权", "看涨", "看跌", "CALL", "PUT")):
            a, b = float(num_m.group(1)), float(num_m.group(2))
            low_px, high_px = min(a, b), max(a, b)
    if low_px is None or high_px is None or low_px <= 0 or high_px <= 0:
        return None
    if low_px > high_px:
        low_px, high_px = high_px, low_px
    if low_px == high_px:
        return None

    symbol = _find_symbol(norm, names or {}, default_symbol)
    if not symbol:
        return None

    has_c = bool(_OPT_RIGHT_C.search(norm) or "CALL" in norm.upper())
    has_p = bool(_OPT_RIGHT_P.search(norm) or "PUT" in norm.upper())
    if has_c and not has_p:
        direction = "call"
    elif has_p and not has_c:
        direction = "put"
    else:
        direction = "both"

    qty_m = _QTY_OPT.search(norm)
    qty = int(float(qty_m.group(1))) if qty_m else None
    sl_m = _STOP_TRIG.search(norm)
    stop_loss_price = float(sl_m.group(1)) if sl_m else None
    include_0dte = any(w in norm.upper() for w in ("0DTE", "末日", "今日到期", "今天到期", "当天到期"))
    want_auto = any(w in norm for w in ("自动下单", "帮我下", "直接买", "挂单", "买入", "预览"))
    execution_plan = "conditional_entry" if any(w in norm for w in ("到低点", "到高点", "条件", "触及")) else "conditional_entry"
    if any(w in norm for w in ("立即", "现价", "马上", "括号", "止盈止损")):
        execution_plan = "bracket_auto_exit"
    return {
        "symbol": symbol,
        "low_price": low_px,
        "high_price": high_px,
        "direction": direction,
        "qty": qty,
        "stop_loss_price": stop_loss_price,
        "include_0dte": include_0dte,
        "want_auto_preview": want_auto,
        "execution_plan": execution_plan,
        "raw": raw,
    }
