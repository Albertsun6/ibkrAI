"""语音固定指令前置语义安全门禁与显式现价 BBO 标记（叶子模块，仅依赖 voice_order.normalize）。"""

from __future__ import annotations

import re
from typing import Any

from ibkr_engine.voice_order.normalize import CORRECTION_MESSAGE, heard_correction, normalize_spoken_text

_NEG_RE = re.compile(
    r"(?:不要|别买|别卖|别下|先别|先不|不买|不卖|不想(?:买|卖|下)|放弃|停止下单|算了|取消下单|暂停下单)"
)
_QUESTION_RE = re.compile(
    r"(?:[?？]|(?:吗|呢|行不行|可不可以|能不能|要不要|好不好|几股|几张|多少|怎么样|如何|为什么|哪个|哪只|哪些|什么|是不是|对不对|行吗|对吗)(?:[。!！\s,，]|$)"
    # 这些词在句中也是提问（「苹果该不该卖掉」），不用等句尾
    r"|该不该|应不应该|应该不应该|要不要|会不会|值不值得|会怎么?样|会怎么|怎么办)"
)
_IF_RE = re.compile(r"(?:如果|假如|假设|假使|假若|倘若|若是|万一|(?<![只主需重首])要是)")
# 说过去的事：时间词后面跟「卖了」「卖出 10 股了」。「昨天买的苹果平了」「刚才那单撤了」是指令，靠「的 / 那 / 这」和不认「撤了」放行
_PAST_RE = re.compile(
    r"(?:昨天|昨日|昨晚|前天|前几天|前两天|上个?(?:周|星期|礼拜|月)|上次|去年|今早|刚才|刚刚|刚|已经)[,，]?"
    r"(?!收盘|开盘|最高|最低|均价)[^的那这,，。;；]{0,20}?"
    r"(?:买|卖|平仓?|清仓?|加仓|减仓|建仓|开仓|做多|做空|成交)"
    r"(?:(?:入|出|进|掉|完|光)?[了过](?!的)|[^的那这单撤消,，。;；]{1,20}了[。!！\s]*$)"
)
_ALT_RE = re.compile(r"(?:或者|还是|要么|二选一|看情况)")
_COMPOUND_CONN_RE = re.compile(r"(?:然后(?:再|去|帮我)?|顺便|另外|顺带|同时再|并且(?:再)?|还要(?:买|卖|撤|改))")
_NAKED_MKT_RE = re.compile(
    r"(?:收盘市价|收盘限价|(?<![A-Za-z])(?:MOC|LOC|MKT)(?![A-Za-z])|(?<![A-Za-z])TRAIL(?![A-Za-z]|\s*LIMIT))",
    re.IGNORECASE,
)
_HAS_MKT_WORD_RE = re.compile(r"(?:^|[^限])市价")
_HAS_PROTECT_LIMIT_RE = re.compile(
    r"(?:限价|(?<![A-Za-z])(?:LMT|STP\s*LMT|TRAIL\s*LIMIT|LIT)(?![A-Za-z])|止损限价|触及限价)",
    re.IGNORECASE,
)
_HAS_REALTIME_NOW_PX_RE = re.compile(r"(?<![A-Za-z])(?:现价|最新价|当前价)(?![0-9.])")
_PRIMARY_ACT_RE = re.compile(
    r"(?:买入|卖出|做多|做空|平仓|清仓|全平|撤单|撤销|撤掉|取消(?:挂单|委托|订单)?|改价|改单|修改(?:挂单|委托|订单)?)"
)


def talk_not_order(raw: str) -> str:
    """提问、假设、说过去的事都不是下单，返回中文原因；是指令返回空串。"""
    if _QUESTION_RE.search(raw):
        return "检测到疑问或试探句式，语音下单仅接受明确陈述指令"
    if _IF_RE.search(raw):
        return "语音不接「如果…就…」这类带条件的话，请直接说限价单，比如「限价200买入100股苹果」"
    if _PAST_RE.search(raw):
        return "听起来是在说已经做过的交易，没有生成订单。要下单请直接说，比如「限价200买入100股苹果」"
    return ""


def validate_utterance_safety(utterance: str) -> str:
    """前置语义安全门禁：仅放行明确单意图陈述指令，返回空串代表通过，否则返回中文拒绝原因。"""
    raw = (utterance or "").strip()
    if len(raw) < 2:
        return "语音指令过短，请重说具体指令"
    if len(raw) > 400:
        return "单条语音固定指令超过 400 字上限，请拆分或改用文字对话"
    if _NEG_RE.search(raw):
        return "检测到否定或放弃表述（如「不要/别/算了」），已安全拦截且不生成任何订单"
    if talk := talk_not_order(raw):
        return talk
    if _ALT_RE.search(raw):
        return "检测到并列选择或犹豫表述（如「或者/还是」），请确定唯一标的和方向后再下达指令"
    if _COMPOUND_CONN_RE.search(raw):
        return "不支持串联多动作指令，请逐条下达单一清晰指令"

    # 多独立交易动词防并列（保留「买入 ... 止盈卖出 ...」同单括号条款）
    cleaned = re.sub(r"止盈\s*(?:买入|卖出)?[^,，。;；]*|止损\s*(?:买入|卖出)?[^,，。;；]*", "", raw)
    acts = _PRIMARY_ACT_RE.findall(cleaned)
    if len(acts) > 1:
        return "一条语音仅允许包含一个明确下单或撤单动作，检测到多个动作已安全拦截"

    norm = normalize_spoken_text(raw)
    if heard_correction(norm):
        return CORRECTION_MESSAGE
    if _NAKED_MKT_RE.search(norm) or (_HAS_MKT_WORD_RE.search(norm) and not _HAS_PROTECT_LIMIT_RE.search(norm)):
        return "语音下单禁止无保护市价单（MKT/MOC/LOC），请明确报出限价金额或保护限价"
    return ""


def _apply_explicit_bbo_flag(utterance: str, args: dict[str, Any]) -> bool:
    """识别无数字的「现价」并标记要求实时 L1 BBO，返回是否开启实时 BBO 检查。"""
    norm = normalize_spoken_text(utterance)
    has_raw_now = bool(_HAS_REALTIME_NOW_PX_RE.search(norm))
    if args.get("limit_price") in (None, "", 0) and (has_raw_now or args.get("price_mode")):
        if not args.get("price_mode") and has_raw_now:
            args["price_mode"] = "natural"
        return True
    return False
