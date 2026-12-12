"""本地语音固定指令三级漏斗与安全拦截门（Tier-0 规则 -> Tier-1 18082 Qwen3.5-4B -> Tier-2 云端显式提示）。

安全红线（fail-closed）：
1. 物理隔离任何发单模块：绝不导入 trading.*，绝不调用 placeOrder/transmit/reqGlobalCancel。
2. 强制前置语义门禁：阻断否定/反悔、疑问/试探、二选一、多意图并列与裸市价指令，且被拦截语句绝不上云。
3. 严禁静默回退与参数猜测：
   - 无显式标的或指示词（「这只/当前」+冻结上下文 symbol）时绝不代填当前页面标的；
   - Tier-1 本地模型返回的任何代码与数字槽位必须能在原话中溯源匹配；
   - 口令包含「现价」且无具体数字时，仅在 market_data_type==1 实时 L1 BBO 存在时才转换为 LMT（买->ask，卖->bid），否则直接拒单。
4. 仅产出 ai_initiated=True 的 preview_id / action_preview / 只读回答，绝不代人提交订单。
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from ibkr_engine.ai_actions import build_ai_order_preview
from ibkr_engine.ai_tier0 import can_handle_tier0_match, is_locally_known_symbol, match_tier0_command, stream_tier0_reply
from ibkr_engine.ai_tools_core import sanitize_ui_context
from ibkr_engine.company_names import cached_company_names
from ibkr_engine.local_stt import local_stt_config
from ibkr_engine.order_action_preview import mask_preview_id
from ibkr_engine.voice_order.normalize import normalize_spoken_text
from ibkr_engine.voice_order.parser import _COMMON_ZH, _SKIP_TICKERS, parse_range_voice_query, parse_voice_order

DEFAULT_LOCAL_INTENT_URL = "http://127.0.0.1:18082"
_INTENT_PROBE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_INTENT_PROBE_TTL = 3.0

_NEG_RE = re.compile(
    r"(?:不要|别买|别卖|别下|先别|先不|不买|不卖|不想(?:买|卖|下)|放弃|停止下单|算了|取消下单|暂停下单)"
)
_QUESTION_RE = re.compile(
    r"(?:[?？]|(?:吗|呢|行不行|可不可以|能不能|要不要|好不好|几股|几张|多少|怎么样|如何|为什么|哪个|哪只|哪些|什么|是不是|对不对|行吗|对吗)(?:[。!！\s,，]|$))"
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
_HAS_REALTIME_NOW_PX_RE = re.compile(r"(?<![A-Za-z])现价(?![0-9.])")
_DEICTIC_RE = re.compile(r"(?:这只|这支|当前(?:这只|这支|标的|股票)?|该股|此股|手头这只)")
_CLOSE_ALL_RE = re.compile(r"(?:全平|全部|清仓|所有)")
_CANCEL_ID_RE = re.compile(r"(?:撤单|撤销|撤掉|取消)(?:第|号|委托|挂单|订单|\s)*([0-9]{1,9})")
_AMEND_ID_RE = re.compile(
    r"(?:改价|修改|调整)(?:第|号|委托|挂单|订单|\s)*([0-9]{1,9})[^0-9]{0,12}(?:到|为|成|限价)?\s*([0-9]+(?:\.[0-9]+)?)"
)
_ORDER_ACTION_CUE_RE = re.compile(
    r"(?:撤单|撤销|撤掉|取消|全撤|改价|改单|修改|改成|改为|调到|调成|调高|调低|上调|下调)"
)
_PRIMARY_ACT_RE = re.compile(r"(?:买入|卖出|做多|做空|平仓|清仓|全平|撤单|撤销|撤掉|取消(?:挂单|委托|订单)?|改价|改单|修改(?:挂单|委托|订单)?)")
_TRADE_OR_ORDER_CUE_RE = re.compile(
    r"(?:买|卖|做多|做空|开仓|建仓|平仓|清仓|全平|加仓|减仓|出掉|下单|发单|报单|"
    r"撤单|撤销|撤掉|全撤|取消(?:挂单|委托|订单|第)?|改价|改单|修改(?:挂单|委托|订单|第)?|"
    r"调高|调低|上调|下调|止盈|止损|市价|限价|保护限价|"
    r"(?<!查看)(?<!看看)(?<!看下)(?<!打开)(?<!切到)(?<!切换到)(?<!跳到)(?:挂单|委托)|"
    r"[0-9]+(?:\.[0-9]+)?\s*(?:股|张|手|份)|"
    r"看涨|看跌|认购|认沽|"
    r"(?<![A-Za-z])(?:buy|sell|bot|sld|long|short|close|cancel|amend|mkt|lmt|stp|moc|loc|oca|trail|call|put)(?![A-Za-z]))",
    re.IGNORECASE,
)
_TICKER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9.])([A-Za-z]{1,5}(?:\.[A-Z])?)(?![A-Za-z0-9])")

_QTY_UNIT_NUM_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(?:股|张|手|份)")
_VOICE_ENTITY_PAT = r"\$?[A-Za-z][A-Za-z0-9 .&-]{0,24}|[\u4e00-\u9fff]{2,10}"
_OPEN_TICKET_RE = re.compile(rf"^(?:打开|弹出|唤起|呼出)\s*({_VOICE_ENTITY_PAT})?\s*(?:的)?(?:下单|交易)?(?:票据|窗口|表单|抽屉)$")
_WATCHLIST_ADD_RE = re.compile(rf"^(?:把|将)?\s*({_VOICE_ENTITY_PAT})\s*(?:加入|添加到|加进|放进)(?:我的)?(?:自选|关注)(?:列表|池)?$")
_WATCHLIST_REM_RE = re.compile(rf"^(?:把|将)?\s*({_VOICE_ENTITY_PAT})\s*(?:从(?:自选|关注)(?:列表|池)?(?:里|中)?)?(?:移除|删掉|删除|取消关注|移出自选|移出关注)$")
_DEEP_ANALYSIS_CUE_RE = re.compile(
    r"分析|估值|逻辑|财报|怎么看|为什么|策略|对比|比较|复盘|研判|评估|预测|推荐|解读|建议|机会|风险|赛道|前景|适合"
)

_INTENT_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "ibkr_voice_fixed_intent",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "intent_kind",
                "symbol",
                "sec_type",
                "side",
                "intent",
                "qty",
                "order_type",
                "limit_price",
                "use_realtime_bbo",
                "stop_price",
                "take_profit_price",
                "stop_loss_price",
                "stop_loss_limit",
                "expiry",
                "strike",
                "right",
                "ib_order_id",
                "op",
                "new_limit_price",
                "low_price",
                "high_price",
                "query_tool",
                "page",
                "watchlist_op",
                "reason",
            ],
            "properties": {
                "intent_kind": {
                    "type": "string",
                    "enum": [
                        "order_create",
                        "order_action",
                        "range_query",
                        "open_ticket",
                        "readonly_query",
                        "ui_navigate",
                        "watchlist_action",
                        "unsupported_complex",
                    ],
                },
                "symbol": {"type": "string"},
                "sec_type": {"type": "string", "enum": ["STK", "OPT", ""]},
                "side": {"type": "string", "enum": ["BUY", "SELL", ""]},
                "intent": {"type": "string", "enum": ["open", "close", "oca_tp_sl", ""]},
                "qty": {"type": ["integer", "null"]},
                "order_type": {"type": "string", "enum": ["LMT", "STP LMT", "OCA", "TRAIL LIMIT", ""]},
                "limit_price": {"type": ["number", "null"]},
                "use_realtime_bbo": {"type": "boolean"},
                "stop_price": {"type": ["number", "null"]},
                "take_profit_price": {"type": ["number", "null"]},
                "stop_loss_price": {"type": ["number", "null"]},
                "stop_loss_limit": {"type": ["number", "null"]},
                "expiry": {"type": "string"},
                "strike": {"type": ["number", "null"]},
                "right": {"type": "string", "enum": ["C", "P", ""]},
                "ib_order_id": {"type": ["integer", "null"]},
                "op": {"type": "string", "enum": ["cancel", "amend", ""]},
                "new_limit_price": {"type": ["number", "null"]},
                "low_price": {"type": ["number", "null"]},
                "high_price": {"type": ["number", "null"]},
                "query_tool": {
                    "type": "string",
                    "enum": [
                        "",
                        "account_overview",
                        "open_orders",
                        "picks_and_watchlist",
                        "picks_screener_rank",
                        "stock_decision_board",
                        "option_chain_lookup",
                        "market_news",
                        "risk_and_alarms",
                        "order_history_trace",
                        "pnl_and_pairings",
                        "ops_and_daily_reports",
                        "trades_and_time_analytics",
                        "bookkeeping_and_subbook",
                        "order_budget_estimate",
                        "system_health_and_pacing",
                    ],
                },
                "page": {"type": "string"},
                "watchlist_op": {"type": "string", "enum": ["", "add", "remove", "clear_all"]},
                "reason": {"type": "string"},
            },
        },
    },
}


def local_intent_config() -> dict[str, str]:
    base_url = (os.environ.get("IBKR_ENGINE_LOCAL_INTENT_URL") or DEFAULT_LOCAL_INTENT_URL).strip().rstrip("/")
    model = (os.environ.get("IBKR_ENGINE_LOCAL_INTENT_MODEL") or "Qwen3.5-4B-Q4_K_M").strip()
    api_key = local_stt_config()["api_key"]
    return {"base_url": base_url, "model": model, "api_key": api_key}


def _is_loopback_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").strip().lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def local_intent_status(*, probe_timeout: float = 0.25, force: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    cached = _INTENT_PROBE_CACHE.get("data")
    if not force and isinstance(cached, dict) and (now - float(_INTENT_PROBE_CACHE.get("ts") or 0.0)) < _INTENT_PROBE_TTL:
        return dict(cached)

    cfg = local_intent_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        out = {
            "ok": False,
            "ready": False,
            "url": base,
            "model": cfg["model"],
            "error": "本地固定意图模型仅允许监听本机回环地址",
        }
        _INTENT_PROBE_CACHE.update({"ts": now, "data": out})
        return dict(out)

    ready = False
    models: list[str] = []
    headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg["api_key"] else {}
    try:
        with httpx.Client(timeout=probe_timeout, trust_env=False, follow_redirects=False) as client:
            resp = client.get(f"{base}/v1/models", headers=headers)
            if resp.status_code == 200:
                body = resp.json() if resp.content else {}
                data = body.get("data") if isinstance(body, dict) else []
                if isinstance(data, list):
                    models = [str(x.get("id") or "") for x in data if isinstance(x, dict) and x.get("id")]
                ready = True
    except Exception:
        ready = False

    out = {
        "ok": True,
        "ready": ready,
        "url": base,
        "model": models[0] if models else cfg["model"],
        "models": models,
    }
    _INTENT_PROBE_CACHE.update({"ts": now, "data": out})
    return dict(out)


def validate_utterance_safety(utterance: str) -> str:
    """前置语义安全门禁：仅放行明确单意图陈述指令，返回空串代表通过，否则返回中文拒绝原因。"""
    raw = (utterance or "").strip()
    if len(raw) < 2:
        return "语音指令过短，请重说具体指令"
    if len(raw) > 400:
        return "单条语音固定指令超过 400 字上限，请拆分或改用文字对话"
    if _NEG_RE.search(raw):
        return "检测到否定或放弃表述（如「不要/别/算了」），已安全拦截且不生成任何订单"
    if _QUESTION_RE.search(raw):
        return "检测到疑问或试探句式，语音下单仅接受明确陈述指令"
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
    if _NAKED_MKT_RE.search(norm) or (_HAS_MKT_WORD_RE.search(norm) and not _HAS_PROTECT_LIMIT_RE.search(norm)):
        return "语音下单禁止无保护市价单（MKT/MOC/LOC），请明确报出限价金额或保护限价"
    return ""


def _numbers_in_text(norm: str) -> list[float]:
    nums: list[float] = []
    for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?", norm):
        try:
            nums.append(float(tok))
        except ValueError:
            pass
    return nums


def _num_in_spoken(val: Any, spoken_nums: list[float]) -> bool:
    if val in (None, "", 0):
        return True
    try:
        fv = float(val)
    except (TypeError, ValueError):
        return False
    return any(abs(fv - x) <= 1e-4 for x in spoken_nums)


def _explicit_symbols_in_text(utterance: str, names: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    norm_u = utterance.upper()
    for tok in _TICKER_TOKEN_RE.findall(norm_u):
        u = tok.upper()
        if u and u not in _SKIP_TICKERS:
            found.add(u)
    for zh, s in _COMMON_ZH.items():
        if zh in utterance and s:
            found.add(str(s).upper())
    for key, entry in (names or {}).items():
        zh = str(getattr(entry, "zh", "") or "").strip()
        if zh and zh in utterance:
            found.add(str(key or "").upper())
    return found


def _symbol_mentioned_in_text(utterance: str, symbol: str, names: dict[str, Any], frozen_symbol: str) -> bool:
    sym = str(symbol or "").strip().upper()
    if not sym:
        return False
    explicit = _explicit_symbols_in_text(utterance, names)
    if explicit:
        return sym in explicit
    if frozen_symbol and sym == frozen_symbol.upper():
        return True
    return False


def _trace_slots_or_error(
    utterance: str,
    slots: dict[str, Any],
    *,
    names: dict[str, Any],
    frozen_symbol: str,
    allow_bbo_limit: bool = False,
) -> str:
    norm = normalize_spoken_text(utterance)
    spoken_nums = _numbers_in_text(norm)
    sym = str(slots.get("symbol") or "").strip().upper()
    if not _symbol_mentioned_in_text(utterance, sym, names, frozen_symbol):
        return "未指定股票代码，且当前右侧详情栏未显示具体股票，请说出代码或先点选股票"
    for field, label in (
        ("qty", "数量"),
        ("stop_price", "触发价"),
        ("strike", "行权价"),
        ("take_profit_price", "止盈价"),
        ("stop_loss_price", "止损触发价"),
        ("stop_loss_limit", "止损限价"),
        ("ib_order_id", "委托号"),
        ("new_limit_price", "改价金额"),
    ):
        val = slots.get(field)
        if val not in (None, "", 0) and not _num_in_spoken(val, spoken_nums):
            return f"本地识别到的{label}（{val}）未出现在原口令中，已按幻觉拦截"
    lmt = slots.get("limit_price")
    if lmt not in (None, "", 0) and not allow_bbo_limit and not _num_in_spoken(lmt, spoken_nums):
        return f"本地识别到的限价（{lmt}）未出现在原口令中，已按幻觉拦截"
    # 单位邻接绑定防数量/价格对调幻觉：若原话显式带“N 股/张/手/份”，qty 必须命中带数量单位的数字
    qty_tagged = [float(x) for x in _QTY_UNIT_NUM_RE.findall(norm)]
    if qty_tagged and slots.get("qty") not in (None, "", 0):
        try:
            qf = float(slots["qty"])
            if not any(abs(qf - x) <= 1e-4 for x in qty_tagged):
                return f"本地识别到的数量（{slots['qty']}）与原口令数量单位不匹配，已按槽位错位拦截"
        except (TypeError, ValueError):
            return "本地识别到的数量格式异常，已拦截"
    # 止盈/限价/止损方向单调性防对调
    side_u = str(slots.get("side") or "").strip().upper()
    tp_v = slots.get("take_profit_price")
    sl_v = slots.get("stop_loss_price")
    if side_u == "BUY" and lmt not in (None, "", 0):
        if tp_v not in (None, "", 0) and float(tp_v) <= float(lmt):
            return "买入单止盈价必须高于限价，检测到止盈/限价错位已拦截"
        if sl_v not in (None, "", 0) and float(sl_v) >= float(lmt):
            return "买入单止损价必须低于限价，检测到止损/限价错位已拦截"
    elif side_u == "SELL" and lmt not in (None, "", 0) and str(slots.get("sec_type") or "STK").upper() == "STK":
        if tp_v not in (None, "", 0) and float(tp_v) >= float(lmt):
            return "卖出单止盈价必须低于限价，检测到止盈/限价错位已拦截"
        if sl_v not in (None, "", 0) and float(sl_v) <= float(lmt):
            return "卖出单止损价必须高于限价，检测到止损/限价错位已拦截"
    intent = str(slots.get("intent") or "open").strip().lower()
    if intent == "close" and slots.get("qty") in (None, "", 0) and not _CLOSE_ALL_RE.search(utterance):
        return "平仓未明确数量，请说出具体股/张数或明确说「全平 / 全部清仓」"
    return ""


def _has_trade_or_order_cue(raw: str, norm: str, *, names: dict[str, Any] | None = None, frozen_symbol: str = "") -> bool:
    """判断语句是否包含任何交易、改撤、仓位、数量或期权区间测算线索。"""
    if _TRADE_OR_ORDER_CUE_RE.search(raw) or _TRADE_OR_ORDER_CUE_RE.search(norm):
        return True
    if _CANCEL_ID_RE.search(norm) or _AMEND_ID_RE.search(norm):
        return True
    if parse_range_voice_query(raw, names=names or {}, default_symbol=frozen_symbol) is not None:
        return True
    return False


async def _call_local_intent_llm(
    utterance: str,
    *,
    frozen_ctx: dict[str, Any],
    timeout_sec: float = 5.0,
) -> dict[str, Any]:
    cfg = local_intent_config()
    base = cfg["base_url"]
    if not _is_loopback_url(base):
        return {"ok": False, "error": f"安全拦截：本地意图模型仅允许回环地址，当前为 {base}"}
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    eff_model = cfg["model"]
    if not (os.environ.get("IBKR_ENGINE_LOCAL_INTENT_MODEL") or "").strip():
        cached_probe = _INTENT_PROBE_CACHE.get("data")
        if isinstance(cached_probe, dict) and cached_probe.get("ready") and cached_probe.get("model"):
            eff_model = str(cached_probe["model"])

    sys_prompt = (
        "你是本机证券语音指令槽位抽取器，不生成对话，不调用工具。"
        "仅依据用户原话和当前界面上下文提取严格 JSON。"
        "禁止猜数字或自创股票代码；若用户原话未指定股票代码/名称（或说「这只/当前」）且上下文提供非空 symbol，则填该上下文 symbol，否则留空。"
        "intent_kind='order_action' 仅限明确包含「撤单/取消/改价/改单/修改委托」的既有挂单操作；凡是新建买入/卖出/平仓口令（含「五十块卖一百股CRWV」这类口语报价）一律设 intent_kind='order_create' 并填入 limit_price。"
        "若用户说「现价买入/卖出」且未给出具体金额，设 use_realtime_bbo=true, limit_price=null。"
        "非固定交易/行权测算/改撤指令（如行情分析、比较、新闻、闲聊）设 intent_kind='unsupported_complex'。"
    )
    user_msg = json.dumps(
        {
            "utterance": utterance[:400],
            "context": {
                "page": frozen_ctx.get("page") or "",
                "symbol": frozen_ctx.get("symbol") or "",
                "con_id": frozen_ctx.get("con_id") or 0,
            },
        },
        ensure_ascii=False,
    )
    body = {
        "model": eff_model,
        "temperature": 0.0,
        "max_tokens": 256,
        "stream": False,
        "tools": [],
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": _INTENT_JSON_SCHEMA,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_msg},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=timeout_sec, trust_env=False, follow_redirects=False) as client:
            resp = await client.post(f"{base}/v1/chat/completions", headers=headers, json=body)
    except httpx.TimeoutException:
        return {"ok": False, "offline": True, "error": "本机固定意图模型（18082）响应超时，请稍后重试或补充标准口令"}
    except Exception:
        return {"ok": False, "offline": True, "error": "本机固定意图模型（18082）未启动，请先运行 local_ai_stack.sh start"}

    if resp.status_code != 200:
        return {"ok": False, "offline": True, "error": f"本机固定意图模型返回 HTTP {resp.status_code}"}
    try:
        raw_content = str((resp.json()["choices"][0]["message"].get("content") or "")).strip()
        parsed = json.loads(raw_content)
        if not isinstance(parsed, dict):
            return {"ok": False, "error": "本地模型结构化输出格式无效"}
        return {"ok": True, "data": parsed}
    except Exception:
        return {"ok": False, "error": "无法解析本地模型结构化意图输出"}


def _apply_explicit_bbo_flag(utterance: str, args: dict[str, Any]) -> bool:
    """识别无数字的「现价」并标记要求实时 L1 BBO，返回是否开启实时 BBO 检查。"""
    norm = normalize_spoken_text(utterance)
    has_raw_now = bool(_HAS_REALTIME_NOW_PX_RE.search(norm))
    if args.get("limit_price") in (None, "", 0) and (has_raw_now or args.get("price_mode")):
        if not args.get("price_mode") and has_raw_now:
            args["price_mode"] = "natural"
        return True
    return False


def _handle_action_preview(engine: Any, raw_act: dict[str, Any], *, ai_run_id: str, utterance: str) -> dict[str, Any]:
    preview = engine.order_action_preview(raw_act, ai_initiated=True, ai_run_id=ai_run_id)
    if not preview.get("ok"):
        return {
            "ok": False,
            "tier": "tier0",
            "status": "rejected",
            "utterance": utterance,
            "message": str(preview.get("message") or "无法生成改撤预览"),
        }
    pid = str(preview["preview_id"])
    sheet = dict(preview.get("sheet") or {})
    sheet.pop("preview_id", None)
    sheet["preview_ref"] = preview.get("preview_ref") or mask_preview_id(pid)
    return {
        "ok": True,
        "tier": "tier0",
        "status": "action_preview",
        "utterance": utterance,
        "placed_to_broker": False,
        "preview_id": pid,
        "preview_ref": sheet["preview_ref"],
        "sheet": sheet,
        "panel_action": {
            "open_order_action_preview": {
                "preview_id": pid,
                "ai_initiated": True,
                "op": preview["op"],
                "symbol": str(sheet.get("symbol") or ""),
                "ib_order_id": preview.get("ib_order_id"),
                "draft_id": preview.get("draft_id") or "",
            }
        },
        "message": "已在面板弹出改撤核对窗，请您手工核对差异后点击确认。",
    }


def _handle_range_result(engine: Any, range_q: dict[str, Any], *, utterance: str) -> dict[str, Any]:
    res = engine.analyze_intraday_option_range(
        {
            "symbol": range_q["symbol"],
            "low_price": float(range_q["low_price"]),
            "high_price": float(range_q["high_price"]),
            "direction": str(range_q.get("direction") or "both"),
        }
    )
    if not res.get("ok"):
        return {
            "ok": False,
            "tier": "tier0",
            "status": "rejected",
            "utterance": utterance,
            "message": str(res.get("error") or res.get("message") or "期权区间扫描失败"),
        }
    return {
        "ok": True,
        "tier": "tier0",
        "status": "range_result",
        "utterance": utterance,
        "placed_to_broker": False,
        "range": res,
        "panel_action": {"range_strategy": res},
        "message": f"已完成 {range_q['symbol']} 区间 {range_q['low_price']:.2f}–{range_q['high_price']:.2f} 期权策略测算。",
    }


def _summarize_readonly_query(q_tool: str, q_res: dict[str, Any]) -> str:
    """将 Tier-1 本地只读工具结果整理为简洁中文播报，避免语音朗读原始 JSON。"""
    if not isinstance(q_res, dict):
        return str(q_res or "已查询完成")[:260]
    if q_tool == "risk_and_alarms":
        raw_alarms = q_res.get("active_alarms") if isinstance(q_res.get("active_alarms"), list) else (q_res.get("alarms") or [])
        active_alarms = [a for a in raw_alarms if isinstance(a, dict) and a.get("active", True)]
        margin = q_res.get("margin") if isinstance(q_res.get("margin"), dict) else {}
        cush = margin.get("cushion")
        m_status = str(margin.get("status") or "").strip().lower()
        data_unready = (
            q_res.get("connected") is False
            or q_res.get("account_ready") is False
            or margin.get("available") is False
            or margin.get("values_trustworthy") is False
            or (m_status not in {"", "ok"})
        )
        buf_txt = ""
        if data_unready:
            buf_txt = "，保证金数据暂未就绪"
        elif isinstance(cush, (int, float)):
            pct = float(cush) * 100.0
            buf_txt = f"，保证金安全垫 {pct:.1f}%"
        if not active_alarms:
            return f"当前无活动风控告警{buf_txt}。"
        titles = [str(a.get("title") or a.get("message") or a.get("code") or "告警")[:40] for a in active_alarms[:3]]
        return f"当前共有 {len(active_alarms)} 条活动风控告警{buf_txt}：{'；'.join(titles)}。"
    if q_tool == "market_news":
        items = q_res.get("items") or []
        if not items:
            return "当前暂无匹配的最新资讯。"
        titles = [
            str(it.get("title_zh") or it.get("title") or it.get("title_en") or "").strip()[:48]
            for it in items[:2]
            if isinstance(it, dict) and str(it.get("title_zh") or it.get("title") or it.get("title_en") or "").strip()
        ]
        head = f"：{'；'.join(titles)}" if titles else ""
        return f"共查到 {len(items)} 条相关资讯{head}。"
    if q_tool == "open_orders":
        ords = q_res.get("open_orders") or []
        return f"当前共有 {len(ords)} 笔活动挂单。" if ords else "当前无未成交活动挂单。"
    if q_tool == "picks_and_watchlist":
        syms = q_res.get("watchlist_symbols") or []
        return f"当前自选关注共 {len(syms)} 只：{'、'.join(syms[:12])}。" if syms else "当前自选关注列表为空。"
    if q_tool == "account_overview":
        nlv = q_res.get("net_liquidation") or (q_res.get("account") or {}).get("net_liquidation")
        pos_cnt = len(q_res.get("positions") or [])
        nlv_txt = f"净值 ${float(nlv):,.2f}，" if isinstance(nlv, (int, float)) else ""
        return f"账户概览：{nlv_txt}当前持仓 {pos_cnt} 项。"
    if q_tool == "stock_decision_board":
        sym = str(q_res.get("symbol") or "").strip()
        q = q_res.get("quote") or {}
        px = q.get("last")
        if sym and isinstance(px, (int, float)) and px > 0:
            return f"{sym} 本地最新参考价 ${float(px):.2f}。"
        if sym:
            return f"已读取 {sym} 本地看板数据。"
    if q_res.get("message"):
        return str(q_res["message"])[:260]
    return json.dumps(q_res, ensure_ascii=False)[:320]


def _pack_order_preview_resp(prev_out: dict[str, Any], action_ev: dict[str, Any] | None, *, tier: str, utterance: str) -> dict[str, Any]:
    pid = str(prev_out["preview_id"])
    pa = dict(action_ev or {})
    pa.pop("type", None)
    return {
        "ok": True,
        "tier": tier,
        "status": "order_preview",
        "utterance": utterance,
        "placed_to_broker": False,
        "preview_id": pid,
        "preview_ref": prev_out.get("preview_ref") or mask_preview_id(pid),
        "sheet": prev_out.get("sheet") or {},
        "panel_action": pa,
        "message": prev_out.get("message") or "",
    }


async def dispatch_local_fixed_intent(
    engine: Any,
    *,
    utterance: str,
    context: dict[str, Any] | None = None,
    ai_run_id: str = "",
    allow_cloud_escalate: bool = False,
    ai_broker: Any = None,
    news_service: Any = None,
    read_only: bool = False,
    from_wake: bool = False,
) -> dict[str, Any]:
    """执行 Tier-0 -> Tier-1(18082) -> Tier-2 三级本地语音指令路由。"""
    text = (utterance or "").strip()
    if from_wake and text:
        from ibkr_engine.voice_wake import DEFAULT_WAKE_KEYWORD, load_wake_config, strip_leading_wake_phrase

        wake_kw = str(load_wake_config(getattr(getattr(engine, "cfg", None), "data_dir", None)).get("keyword") or DEFAULT_WAKE_KEYWORD)
        text = strip_leading_wake_phrase(text, wake_kw)
    eff_run_id = str(ai_run_id or "").strip() or "voice_panel_active"
    frozen_ctx = sanitize_ui_context(context or {})
    frozen_symbol = str(frozen_ctx.get("symbol") or "").strip().upper()
    names = cached_company_names(getattr(getattr(engine, "cfg", None), "company_names_path", None))
    norm = normalize_spoken_text(text)

    if len(text) < 2:
        return {
            "ok": False,
            "tier": "safety",
            "status": "rejected",
            "utterance": text,
            "message": "语音指令过短，请重说具体指令",
        }
    if len(text) > 400:
        return {
            "ok": False,
            "tier": "safety",
            "status": "rejected",
            "utterance": text,
            "message": "单条语音固定指令超过 400 字上限，请拆分或改用文字对话",
        }

    # 0a-1) Tier-0 显式打开预填下单票据或自选增删确认卡（零静默写盘）
    m_open_tk = _OPEN_TICKET_RE.match(text.rstrip("。!！"))
    if m_open_tk:
        raw_sym_tok = (m_open_tk.group(1) or "").strip()
        sym_tk = ""
        if raw_sym_tok:
            from ibkr_engine.ai_tier0 import _resolve_quote_symbol

            sym_tk = _resolve_quote_symbol(raw_sym_tok, company_names=names)
            if not sym_tk:
                return {
                    "ok": False,
                    "tier": "tier0",
                    "status": "rejected",
                    "utterance": text,
                    "placed_to_broker": False,
                    "message": f"无法识别股票「{raw_sym_tok}」，请补充明确美股代码后再打开交易票据",
                }
        else:
            sym_tk = frozen_symbol
        if sym_tk:
            return {
                "ok": True,
                "tier": "tier0",
                "status": "open_ticket",
                "utterance": text,
                "placed_to_broker": False,
                "reply": f"已为您打开 {sym_tk} 统一下单票据，请核对并补充要素后点击「提交」。",
                "panel_action": {"open_order_ticket": {"symbol": sym_tk, "source": "voice_ticket", "utterance": text[:120]}},
            }

    m_wl_add = _WATCHLIST_ADD_RE.match(text.rstrip("。!！"))
    m_wl_rem = _WATCHLIST_REM_RE.match(text.rstrip("。!！") if not m_wl_add else "")
    if (m_wl_add or m_wl_rem) and ai_broker is not None:
        from ibkr_engine.ai_tier0 import _resolve_quote_symbol

        raw_tok = (m_wl_add or m_wl_rem).group(1).strip()
        sym_wl = _resolve_quote_symbol(raw_tok, company_names=names)
        if sym_wl:
            rid, _ = ai_broker.start_run(provider="voice_local", require_confirm_for_writes=True)
            try:
                wl_res = ai_broker.dispatch(engine, rid, "manage_watchlist", {"op": "add" if m_wl_add else "remove", "symbol": sym_wl})
            finally:
                ai_broker.finish_run(rid)
            if wl_res.get("ok") and wl_res.get("confirm_card"):
                return {
                    "ok": True,
                    "tier": "tier0",
                    "status": "confirm_card",
                    "utterance": text,
                    "placed_to_broker": False,
                    "confirm_card": wl_res["confirm_card"],
                    "reply": wl_res.get("message") or "已弹出自选确认卡片，请点击「确认执行」。",
                    "panel_action": {},
                }

    has_trade_cue = _has_trade_or_order_cue(text, norm, names=names, frozen_symbol=frozen_symbol)

    # 0a) 纯只读查询与界面导航（不含任何交易/改撤/数量/期权线索时优先毫秒级本地回答）
    if not has_trade_cue:
        t0_match = match_tier0_command(text, context=frozen_ctx, company_names=names, allow_natural_quote=True)
        if can_handle_tier0_match(engine, t0_match):
            reply_parts: list[str] = []
            panel_actions: list[dict[str, Any]] = []
            for ev_raw in stream_tier0_reply(t0_match, prompt=text, engine=engine, news_service=None):
                s = str(ev_raw or "").strip()
                if not s.startswith("data:"):
                    continue
                try:
                    ev = json.loads(s[5:].strip())
                except Exception:
                    continue
                if ev.get("type") in {"delta", "message"} and ev.get("text"):
                    reply_parts.append(str(ev["text"]))
                elif ev.get("type") == "ui_action":
                    ev.pop("type", None)
                    panel_actions.append(ev)
            first_action = panel_actions[0] if panel_actions else {}
            if read_only and isinstance(first_action, dict) and (
                first_action.get("open_order_modal")
                or first_action.get("open_order_action_preview")
                or first_action.get("live_dialog") == "start"
            ):
                return {
                    "ok": False,
                    "tier": "safety",
                    "status": "rejected",
                    "utterance": text,
                    "message": "追问窗口仅支持本地只读查询与界面导航，交易、改撤或开启实时对话请重新喊唤醒词",
                }
            return {
                "ok": True,
                "tier": "tier0",
                "status": "answered",
                "utterance": text,
                "placed_to_broker": False,
                "local_only_tts": bool(t0_match is not None and t0_match.kind == "quote"),
                "reply": "".join(reply_parts).strip(),
                "panel_action": first_action,
            }

        # 0a-2) 全量股票查价零上云闭环：所有已识别查价均在本地终结，绝不送往 Gemini
        if t0_match is not None and t0_match.kind == "quote":
            sym_q = t0_match.symbol
            if is_locally_known_symbol(engine, sym_q):
                return {
                    "ok": True,
                    "tier": "tier0",
                    "status": "answered",
                    "utterance": text,
                    "placed_to_broker": False,
                    "local_only_tts": True,
                    "reply": f"本地暂无 {sym_q} 报价缓存，已为您打开 {sym_q} 个股页面实时拉取最新行情。",
                    "panel_action": {"navigate": f"#stock/{sym_q}"},
                }
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "placed_to_broker": False,
                "local_only_tts": True,
                "message": f"本地暂无 {sym_q} 报价与标的数据，请先在选股或搜索中打开该股拉取行情",
            }

        # 0b) 纯非交易问句/对话：追问窗口拒升云；口语化界面/只读查询先尝试本机 18082 Tier-1，深度分析或 18082 未就绪时再按授权升云
        if read_only:
            return {
                "ok": False,
                "tier": "safety",
                "status": "rejected",
                "utterance": text,
                "message": "追问窗口仅支持本地只读查询与界面导航，交易或深度问答请重新喊唤醒词",
            }
        if not _DEEP_ANALYSIS_CUE_RE.search(text):
            llm_non_trade = await _call_local_intent_llm(text, frozen_ctx=frozen_ctx, timeout_sec=2.5)
            if llm_non_trade.get("ok") and isinstance(llm_non_trade.get("data"), dict):
                nt_slots = llm_non_trade["data"]
                nt_kind = str(nt_slots.get("intent_kind") or "").strip()
                if nt_kind == "ui_navigate":
                    from ibkr_engine.ai_actions import validate_ui_route

                    target_hash, nav_err = validate_ui_route(
                        str(nt_slots.get("page") or ""), symbol=str(nt_slots.get("symbol") or "")
                    )
                    if not nav_err and target_hash:
                        return {
                            "ok": True,
                            "tier": "tier1",
                            "status": "answered",
                            "utterance": text,
                            "placed_to_broker": False,
                            "reply": f"已切至 `{target_hash}`。",
                            "panel_action": {"navigate": target_hash},
                        }
                elif nt_kind == "readonly_query":
                    q_tool = str(nt_slots.get("query_tool") or "").strip()
                    if q_tool:
                        from ibkr_engine.ai_tools_core import exec_ai_tool

                        q_args: dict[str, Any] = {}
                        if nt_slots.get("symbol"):
                            q_args["symbol"] = str(nt_slots["symbol"]).strip().upper()
                        if q_tool == "risk_and_alarms":
                            q_args["only_active"] = True
                        if q_tool == "market_news" and news_service is None:
                            return {
                                "ok": False,
                                "tier": "tier1",
                                "status": "unavailable",
                                "utterance": text,
                                "placed_to_broker": False,
                                "message": "本地新闻服务当前未就绪，暂无法查询最新资讯",
                            }
                        q_res = exec_ai_tool(
                            engine, news_service, None, eff_run_id, q_tool, q_args, provider="voice_local", allowed_tools={q_tool}
                        )
                        if q_res.get("ok", True):
                            return {
                                "ok": True,
                                "tier": "tier1",
                                "status": "answered",
                                "utterance": text,
                                "placed_to_broker": False,
                                "reply": _summarize_readonly_query(q_tool, q_res),
                                "data": q_res,
                                "panel_action": {},
                            }
                elif nt_kind == "watchlist_action" and ai_broker is not None:
                    w_op = str(nt_slots.get("watchlist_op") or "").strip().lower()
                    sym_w = str(nt_slots.get("symbol") or "").strip().upper()
                    if w_op in {"add", "remove", "clear_all"} and (w_op == "clear_all" or sym_w):
                        rid, _ = ai_broker.start_run(provider="voice_local", require_confirm_for_writes=True)
                        try:
                            wl_res = ai_broker.dispatch(engine, rid, "manage_watchlist", {"op": w_op, "symbol": sym_w})
                        finally:
                            ai_broker.finish_run(rid)
                        if wl_res.get("ok") and wl_res.get("confirm_card"):
                            return {
                                "ok": True,
                                "tier": "tier1",
                                "status": "confirm_card",
                                "utterance": text,
                                "placed_to_broker": False,
                                "confirm_card": wl_res["confirm_card"],
                                "reply": wl_res.get("message") or "已弹出自选确认卡片，请点击「确认执行」。",
                                "panel_action": {},
                            }
        if allow_cloud_escalate is True:
            return {
                "ok": True,
                "tier": "tier2",
                "status": "escalate_cloud",
                "utterance": text,
                "message": "已转入 AI 副驾回答",
            }
        return {
            "ok": False,
            "tier": "tier0",
            "status": "rejected",
            "utterance": text,
            "message": "当前为纯本地离线模式，本地缓存暂无该数据；请切换「智能路由 / Gemini 4」查询实时行情与深度分析",
        }

    if read_only:
        return {
            "ok": False,
            "tier": "safety",
            "status": "rejected",
            "utterance": text,
            "message": "追问窗口仅支持只读查询与界面导航，交易或改撤指令请重新喊唤醒词",
        }

    # 1) 凡含任何交易/改撤/数量/期权线索，强制前置确定性安全门（被拒指令直接返回，绝不上云）
    safety_err = validate_utterance_safety(text)
    if safety_err:
        return {
            "ok": False,
            "tier": "safety",
            "status": "rejected",
            "utterance": text,
            "message": safety_err,
        }

    # 1b) Tier-0 明确委托号改单 / 撤单
    amend_m = _AMEND_ID_RE.search(norm)
    if amend_m:
        oid = int(amend_m.group(1))
        npx = float(amend_m.group(2))
        return _handle_action_preview(
            engine,
            {"op": "amend", "ib_order_id": oid, "new_limit_price": npx, "note": text[:120]},
            ai_run_id=eff_run_id,
            utterance=text,
        )
    cancel_m = _CANCEL_ID_RE.search(norm)
    if cancel_m and "买入" not in norm and "卖出" not in norm:
        oid = int(cancel_m.group(1))
        return _handle_action_preview(
            engine,
            {"op": "cancel", "ib_order_id": oid, "note": text[:120]},
            ai_run_id=eff_run_id,
            utterance=text,
        )

    # 1c) Tier-0 日内高低点期权测算（未显式指定代码时默认使用右侧详情栏当前标的）
    range_q = parse_range_voice_query(text, names=names, default_symbol=frozen_symbol)
    if range_q is not None:
        trace_err = _trace_slots_or_error(text, {"symbol": range_q["symbol"]}, names=names, frozen_symbol=frozen_symbol)
        if trace_err:
            return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": text, "message": trace_err}
        return _handle_range_result(engine, range_q, utterance=text)

    # 1d) Tier-0 确定性交易规则解析（口令未显式指定股票时，若右侧详情栏已展开标的则默认绑定该标的）
    parsed = parse_voice_order(
        text,
        names=names,
        default_symbol=frozen_symbol,
        allow_default_symbol=bool(frozen_symbol),
        now=engine.clock.now_utc() if hasattr(engine, "clock") else None,
    )
    if (
        not parsed.get("ok")
        and _HAS_REALTIME_NOW_PX_RE.search(norm)
        and isinstance(parsed.get("partial"), dict)
        and "限价" in str(parsed.get("message") or "")
        and parsed["partial"].get("limit_price") in (None, "", 0)
    ):
        cand_part = dict(parsed["partial"])
        if cand_part.get("symbol") and (cand_part.get("side") or cand_part.get("intent") == "close") and (
            cand_part.get("qty") or (cand_part.get("intent") == "close" and _CLOSE_ALL_RE.search(text))
        ):
            cand_part["price_mode"] = "natural"
            parsed = {"ok": True, "payload": cand_part, "message": ""}
    if parsed.get("ok") and isinstance(parsed.get("payload"), dict):
        payload = dict(parsed["payload"])
        payload["utterance"] = text[:120]
        payload["note"] = text[:120]
        require_bbo = _apply_explicit_bbo_flag(text, payload)
        if str(payload.get("intent") or "") == "close" and payload.get("qty") in (None, "", 0) and not _CLOSE_ALL_RE.search(text):
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "message": "平仓未明确数量，请说出具体股/张数或明确说「全平 / 全部清仓」",
            }
        prev_out, action_ev = build_ai_order_preview(engine, payload, run_id=eff_run_id, require_realtime_bbo=require_bbo)
        if not prev_out.get("ok"):
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "message": str(prev_out.get("error") or "无法生成下单预览"),
            }
        return _pack_order_preview_resp(prev_out, action_ev, tier="tier0", utterance=text)

    # 如果 Tier-0 已命中局部下单要素，且缺字段属于关键数量/代码/行权价等明确提示，先尝试本地 18082 归一化；仅限 18082 在线
    llm_res = await _call_local_intent_llm(text, frozen_ctx=frozen_ctx)
    if not llm_res.get("ok"):
        # Tier-1 本地模型未启动/故障：若 Tier-0 已给出了清晰的缺字段说明，返回该提示；绝不把含交易音频失败静默升云
        fallback_msg = parsed.get("message") if isinstance(parsed, dict) and parsed.get("partial") else ""
        return {
            "ok": False,
            "tier": "tier1",
            "status": "rejected",
            "utterance": text,
            "message": str(fallback_msg or llm_res.get("error") or "本机固定意图解析失败"),
        }

    slots = llm_res["data"]
    kind = str(slots.get("intent_kind") or "unsupported_complex").strip()
    if kind == "unsupported_complex":
        if allow_cloud_escalate:
            return {
                "ok": True,
                "tier": "tier2",
                "status": "escalate_cloud",
                "utterance": text,
                "message": str(slots.get("reason") or "该需求超出固定指令范围，已保留文本供转入云端模型深入分析"),
            }
        return {
            "ok": False,
            "tier": "tier1",
            "status": "rejected",
            "utterance": text,
            "message": str(slots.get("reason") or "本地模型仅处理固定下单/改撤/查询口令；复杂分析请手动切换云端模型"),
        }

    if kind == "open_ticket":
        sym_t = str(slots.get("symbol") or frozen_symbol or "").strip().upper()
        if not sym_t:
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": "打开下单票据需指定股票代码或先在右侧详情栏选中标的"}
        tk_slots = dict(slots)
        tk_slots["symbol"] = sym_t
        trace_err = _trace_slots_or_error(text, tk_slots, names=names, frozen_symbol=frozen_symbol)
        if trace_err:
            return {
                "ok": False,
                "tier": "safety",
                "status": "rejected",
                "utterance": text,
                "placed_to_broker": False,
                "message": trace_err,
            }
        partial_tk: dict[str, Any] = {"symbol": sym_t, "source": "voice_ticket", "utterance": text[:120]}
        if slots.get("side") in {"BUY", "SELL"}:
            partial_tk["side"] = slots["side"]
        if slots.get("qty"):
            partial_tk["qty"] = slots["qty"]
        if slots.get("limit_price"):
            partial_tk["limit_price"] = slots["limit_price"]
        return {
            "ok": True,
            "tier": "tier1",
            "status": "open_ticket",
            "utterance": text,
            "placed_to_broker": False,
            "reply": f"已为您打开 {sym_t} 统一下单票据，请核对并补全要素后手工提交。",
            "panel_action": {"open_order_ticket": partial_tk},
        }

    if kind == "ui_navigate":
        from ibkr_engine.ai_actions import validate_ui_route

        target_hash, nav_err = validate_ui_route(str(slots.get("page") or ""), symbol=str(slots.get("symbol") or ""))
        if nav_err or not target_hash:
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": nav_err or "目标页面无效"}
        return {
            "ok": True,
            "tier": "tier1",
            "status": "answered",
            "utterance": text,
            "placed_to_broker": False,
            "reply": f"已切至 `{target_hash}`。",
            "panel_action": {"navigate": target_hash},
        }

    if kind == "readonly_query":
        q_tool = str(slots.get("query_tool") or "").strip()
        if not q_tool:
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": "未识别到具体查询工具"}
        from ibkr_engine.ai_tools_core import exec_ai_tool

        q_args: dict[str, Any] = {}
        if slots.get("symbol"):
            q_args["symbol"] = str(slots["symbol"]).strip().upper()
        if q_tool == "risk_and_alarms":
            q_args["only_active"] = True
        if q_tool == "order_budget_estimate":
            if slots.get("side"):
                q_args["side"] = slots["side"]
            if slots.get("qty"):
                q_args["qty"] = slots["qty"]
            if slots.get("limit_price"):
                q_args["limit_price"] = slots["limit_price"]
        q_res = exec_ai_tool(engine, None, None, eff_run_id, q_tool, q_args, provider="voice_local", allowed_tools={q_tool})
        if not q_res.get("ok", True):
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": str(q_res.get("error") or "本地查询失败")}
        return {
            "ok": True,
            "tier": "tier1",
            "status": "answered",
            "utterance": text,
            "placed_to_broker": False,
            "reply": _summarize_readonly_query(q_tool, q_res),
            "data": q_res,
            "panel_action": {},
        }

    if kind == "watchlist_action":
        w_op = str(slots.get("watchlist_op") or "").strip().lower()
        sym_w = str(slots.get("symbol") or "").strip().upper()
        if ai_broker is None or w_op not in {"add", "remove", "clear_all"} or (w_op != "clear_all" and not sym_w):
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": "自选操作缺少明确代码或动作"}
        rid, _ = ai_broker.start_run(provider="voice_local", require_confirm_for_writes=True)
        try:
            wl_res = ai_broker.dispatch(engine, rid, "manage_watchlist", {"op": w_op, "symbol": sym_w})
        finally:
            ai_broker.finish_run(rid)
        if wl_res.get("ok") and wl_res.get("confirm_card"):
            return {
                "ok": True,
                "tier": "tier1",
                "status": "confirm_card",
                "utterance": text,
                "placed_to_broker": False,
                "confirm_card": wl_res["confirm_card"],
                "reply": wl_res.get("message") or "已弹出自选确认卡片，请点击「确认执行」。",
                "panel_action": {},
            }
        return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": str(wl_res.get("error") or "自选操作失败")}

    if kind == "order_action" and not _ORDER_ACTION_CUE_RE.search(text):
        has_trade_cue = (
            str(slots.get("side") or "").strip().upper() in {"BUY", "SELL"}
            or any(w in norm for w in ("买", "卖", "平仓", "清仓", "全平"))
        )
        if has_trade_cue:
            slots = dict(slots)
            if slots.get("limit_price") in (None, "", 0) and slots.get("new_limit_price") not in (None, "", 0):
                slots["limit_price"] = slots.get("new_limit_price")
            slots["new_limit_price"] = None
            if not str(slots.get("side") or "").strip():
                if "卖" in norm and "买" not in norm:
                    slots["side"] = "SELL"
                elif "买" in norm and "卖" not in norm:
                    slots["side"] = "BUY"
            kind = "order_create"
        else:
            fallback_msg = parsed.get("message") if isinstance(parsed, dict) and parsed.get("partial") else ""
            return {
                "ok": False,
                "tier": "tier1",
                "status": "rejected",
                "utterance": text,
                "message": str(fallback_msg or "未识别到明确的撤单或改价动作；如需新建买卖委托请说明买/卖方向、数量与限价"),
            }

    if kind == "order_action":
        trace_err = _trace_slots_or_error(text, slots, names=names, frozen_symbol=frozen_symbol)
        if trace_err and not slots.get("ib_order_id"):
            return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": trace_err}
        raw_act = {
            "op": str(slots.get("op") or "").strip().lower(),
            "ib_order_id": slots.get("ib_order_id"),
            "symbol": str(slots.get("symbol") or "").strip().upper(),
            "new_limit_price": slots.get("new_limit_price"),
            "note": text[:120],
        }
        return _handle_action_preview(engine, raw_act, ai_run_id=eff_run_id, utterance=text)

    if kind == "range_query":
        if slots.get("low_price") and slots.get("high_price"):
            trace_err = _trace_slots_or_error(text, {"symbol": slots.get("symbol")}, names=names, frozen_symbol=frozen_symbol)
            if trace_err:
                return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": trace_err}
            return _handle_range_result(
                engine,
                {
                    "symbol": str(slots["symbol"]).strip().upper(),
                    "low_price": float(slots["low_price"]),
                    "high_price": float(slots["high_price"]),
                    "direction": "both",
                },
                utterance=text,
            )
        return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": "未完整识别区间高低点价格"}

    # kind == "order_create": 严格对每个关键槽位做原话溯源 + 实时盘口检查 + AI 预览窗
    use_bbo = bool(slots.get("use_realtime_bbo")) or bool(_HAS_REALTIME_NOW_PX_RE.search(norm))
    trace_err = _trace_slots_or_error(text, slots, names=names, frozen_symbol=frozen_symbol, allow_bbo_limit=use_bbo)
    if trace_err:
        return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": trace_err}

    spoken_ext = any(k in norm for k in ("夜盘", "盘前", "盘后", "盘外", "全时段"))
    sec_eff = str(slots.get("sec_type") or "STK").strip().upper() or "STK"
    order_req: dict[str, Any] = {
        "symbol": str(slots.get("symbol") or "").strip().upper(),
        "sec_type": sec_eff,
        "side": str(slots.get("side") or "").strip().upper(),
        "intent": str(slots.get("intent") or "open").strip().lower() or "open",
        "qty": slots.get("qty"),
        "order_type": str(slots.get("order_type") or "LMT").strip().upper() or "LMT",
        "limit_price": None if use_bbo and slots.get("limit_price") in (None, "", 0) else slots.get("limit_price"),
        "price_mode": "natural" if use_bbo and slots.get("limit_price") in (None, "", 0) else "",
        "outside_rth": bool(spoken_ext and sec_eff == "STK"),
        "stop_price": slots.get("stop_price"),
        "take_profit_price": slots.get("take_profit_price"),
        "stop_loss_price": slots.get("stop_loss_price"),
        "stop_loss_limit": slots.get("stop_loss_limit"),
        "expiry": str(slots.get("expiry") or "").strip(),
        "strike": slots.get("strike"),
        "right": str(slots.get("right") or "").strip().upper(),
        "note": text[:120],
        "utterance": text[:120],
    }
    prev_out, action_ev = build_ai_order_preview(engine, order_req, run_id=eff_run_id, require_realtime_bbo=use_bbo)
    if not prev_out.get("ok"):
        return {
            "ok": False,
            "tier": "tier1",
            "status": "rejected",
            "utterance": text,
            "message": str(prev_out.get("error") or "无法生成下单预览"),
        }
    return _pack_order_preview_resp(prev_out, action_ev, tier="tier1", utterance=text)
