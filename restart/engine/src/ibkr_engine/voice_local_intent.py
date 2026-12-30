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
from ibkr_engine.ai_tier0 import (
    can_handle_tier0_match,
    is_locally_known_symbol,
    lookup_local_quote,
    match_tier0_command,
    stream_tier0_reply,
)
from ibkr_engine.ai_tools_core import sanitize_ui_context
from ibkr_engine.company_names import cached_company_names
from ibkr_engine.local_stt import local_stt_config
from ibkr_engine.order_action_preview import mask_preview_id
from ibkr_engine.voice_intent_router import (
    INTENT_JSON_SCHEMA as _INTENT_JSON_SCHEMA,
    call_fast_cloud_intent_router,
    clean_colloquial_utterance,
    extract_symbol_order_action, hand_order_to_model, is_cloud_escalate_allowed,
    is_cloud_route_authorized,
    is_registry_match_enabled,
    match_registered_intent_local,
    resolve_voice_stock_nav_fallback,
    sanitize_readonly_tool_params,
    select_fast_router_candidates,
)
from ibkr_engine.voice_order.normalize import normalize_spoken_text
from ibkr_engine.voice_order.parser import _COMMON_ZH, _SKIP_TICKERS, parse_range_voice_query, parse_voice_order
from ibkr_engine.voice_order.safety import (  # noqa: F401
    _ALT_RE,
    _COMPOUND_CONN_RE,
    _HAS_MKT_WORD_RE,
    _HAS_PROTECT_LIMIT_RE,
    _HAS_REALTIME_NOW_PX_RE,
    _NAKED_MKT_RE,
    _NEG_RE,
    _PRIMARY_ACT_RE,
    _QUESTION_RE,
    _apply_explicit_bbo_flag,
    talk_not_order,
    validate_utterance_safety,
)
from ibkr_engine.voice_slot_probing import (
    PROBE_MAX_TURNS,
    ProbeDraft,
    all_spoken_numbers_accounted,
    compute_missing_slots,
    extract_initial_partial_draft,
    extract_probe_turn_delta,
    format_clarify_prompt,
    get_probe_store,
    is_probe_cancel_utterance,
    validate_and_merge_delta,
)

_REAL_ASYNC_CLIENT = httpx.AsyncClient
DEFAULT_LOCAL_INTENT_URL = "http://127.0.0.1:18082"
_INTENT_PROBE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_INTENT_PROBE_TTL = 3.0

_DEICTIC_RE = re.compile(r"(?:这只|这支|当前(?:这只|这支|标的|股票)?|该股|此股|手头这只)")
_CLOSE_ALL_RE = re.compile(r"(?:全平|全部|清仓|所有)")
_CANCEL_ID_RE = re.compile(r"(?:撤单|撤销|撤掉|取消)(?:第|号|委托|挂单|订单|\s)*([0-9]{1,9})")
_AMEND_ID_RE = re.compile(
    r"(?:改价|修改|调整)(?:第|号|委托|挂单|订单|\s)*([0-9]{1,9})[^0-9]{0,12}(?:到|为|成|限价)?\s*([0-9]+(?:\.[0-9]+)?)"
)
_ORDER_ACTION_CUE_RE = re.compile(
    r"(?:撤单|撤销|撤掉|取消|全撤|改价|改单|修改|改成|改为|调到|调成|调高|调低|上调|下调)"
)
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
    r"|总结|汇总|解释|介绍|什么意思|怎么回事|原因|利好|利空|影响|趋势|走势|目标价|评级"
)
_LOCAL_UI_NAV_CUE_RE = re.compile(
    r"切到|切换|跳到|打开|关闭|收起|展开|排序|筛选|过滤|主题|深色|浅色|网格|列表|导出|朗读|播报|自选|关注"
)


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

    if not cfg["api_key"]:
        out = {
            "ok": False,
            "ready": False,
            "url": base,
            "model": cfg["model"],
            "error": "本机语音密钥未配置或校验失败（18082 Fail-Closed）",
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


def _numbers_in_text(norm: str) -> list[float]:
    nums: list[float] = []
    for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?", norm):
        try:
            nums.append(float(tok))
        except ValueError:
            pass
    return nums


def _num_in_spoken(val: Any, spoken_nums: list[float]) -> bool:
    if val in (None, "", 0): return True
    try: fv = float(val)
    except (TypeError, ValueError): return False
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
    allow_empty_symbol: bool = False,
    allow_empty_close_qty: bool = False,
) -> str:
    norm = normalize_spoken_text(utterance)
    spoken_nums = _numbers_in_text(norm)
    sym = str(slots.get("symbol") or "").strip().upper()
    if not sym:
        if not allow_empty_symbol or _explicit_symbols_in_text(utterance, names):
            return "未指定股票代码，且当前右侧详情栏未显示具体股票，请说出代码或先点选股票"
    elif not _symbol_mentioned_in_text(utterance, sym, names, frozen_symbol):
        return f"本地识别到的股票代码（{sym}）与原口令不匹配，已按幻觉拦截"
    for field, label in (
        ("qty", "数量"),
        ("stop_price", "触发价"),
        ("strike", "行权价"),
        ("take_profit_price", "止盈价"),
        ("stop_loss_price", "止损触发价"),
        ("stop_loss_limit", "止损限价"),
        ("ib_order_id", "委托号"),
        ("new_limit_price", "改价金额"),
        ("low_price", "低点价"),
        ("high_price", "高点价"),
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
    if not allow_empty_close_qty and intent == "close" and slots.get("qty") in (None, "", 0) and not _CLOSE_ALL_RE.search(utterance):
        return "平仓未明确数量，请说出具体股/张数或明确说「全平 / 全部清仓」"
    return ""


def validate_inferred_bare_limit(engine: Any, payload: dict[str, Any]) -> str:
    """裸数字限价 fail-closed 护栏：须有有效参考价且偏离 <= 15%，否则要求明确报出「限价 X」。"""
    if not payload.pop("_inferred_bare_limit", False) or not payload.get("limit_price"):
        return ""
    lmt = float(payload["limit_price"])
    q_ref = lookup_local_quote(engine, str(payload.get("symbol") or ""))
    ref_px = float(q_ref.get("last") or q_ref.get("mid") or 0) if isinstance(q_ref, dict) else 0.0
    if ref_px <= 0:
        return f"当前无有效参考价，裸数字限价 {lmt:g} 无法校验偏离，请明确说出「限价 {lmt:g}」确认"
    if abs(lmt - ref_px) / ref_px > 0.15:
        return f"裸数字限价 {lmt:g} 偏离参考价 {ref_px:.2f} 超过 15%，请明确说出「限价 {lmt:g}」确认"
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
    if not cfg["api_key"]:
        return {"ok": False, "offline": True, "error": "安全拦截：本机语音密钥未配置或校验失败（18082），请先运行 local_ai_stack.sh start"}
    if httpx.AsyncClient is _REAL_ASYNC_CLIENT and not local_intent_status().get("ready"):
        return {"ok": False, "offline": True, "error": "本机固定意图模型（18082）未启动"}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"}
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
        "纯界面视图操控（切换主题、列表/网格、排序、挂单视图、期权链过滤、个股子页签、图表指标、报告/记账/新闻筛选）设 intent_kind='ui_control'，填 ui_action_id 与 JSON 字符串 ui_params_json（如 '{\"palette\":\"warm\"}'）。"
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


_REAL_CALL_LOCAL_INTENT_LLM = _call_local_intent_llm


def _pack_action_preview_resp(preview: dict[str, Any], *, utterance: str) -> dict[str, Any]:
    if not preview.get("ok"):
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "message": str(preview.get("message") or "无法生成改撤预览")}
    pid = str(preview["preview_id"])
    sheet = dict(preview.get("sheet") or {})
    sheet.pop("preview_id", None)
    sheet["preview_ref"] = preview.get("preview_ref") or mask_preview_id(pid)
    return {"ok": True, "tier": "tier0", "status": "action_preview", "utterance": utterance, "placed_to_broker": False, "preview_id": pid, "preview_ref": sheet["preview_ref"], "sheet": sheet, "panel_action": {"open_order_action_preview": {"preview_id": pid, "ai_initiated": True, "op": preview["op"], "symbol": str(sheet.get("symbol") or ""), "ib_order_id": preview.get("ib_order_id"), "draft_id": preview.get("draft_id") or ""}}, "message": "已在面板弹出改撤核对窗，请您手工核对差异后点击确认。"}


def _handle_action_preview(engine: Any, raw_act: dict[str, Any], *, ai_run_id: str, utterance: str) -> dict[str, Any]:
    return _pack_action_preview_resp(engine.order_action_preview(raw_act, ai_initiated=True, ai_run_id=ai_run_id), utterance=utterance)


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


def _make_clarify_resp(draft: ProbeDraft, *, tier: str, utterance: str, reply: str) -> dict[str, Any]:
    return {
        "ok": True,
        "tier": tier,
        "status": "need_clarify",
        "probe_id": draft.probe_id,
        "missing_slots": list(draft.missing_slots),
        "utterance": utterance,
        "placed_to_broker": False,
        "local_only_tts": True,
        "reply": reply,
        "panel_action": {},
    }


def _finalize_completed_probe_draft(
    engine: Any,
    draft: ProbeDraft,
    *,
    eff_run_id: str,
    ai_broker: Any,
    store: Any,
    utterance: str,
    tier: str = "tier0",
) -> dict[str, Any]:
    """当多轮追问槽位已全部补齐时，原子消费草稿并生成只读核对预览或确认卡（绝不自动报单）。"""
    claimed = store.consume_if_match(draft.probe_id, actor=draft.actor, expected_version=draft.version)
    if claimed is None:
        return {
            "ok": False,
            "tier": "safety",
            "status": "rejected",
            "probe_cleared": True,
            "utterance": utterance,
            "message": "该笔追问草稿已变更或已取消",
        }
    draft = claimed
    joined_utt = " · ".join(draft.utterance_history)[-120:] or utterance[:120]
    s = dict(draft.slots or {})
    kind = draft.intent_kind

    if kind == "open_ticket":
        sym_t = str(s.get("symbol") or "").strip().upper()
        partial_tk: dict[str, Any] = {"symbol": sym_t, "source": "voice_ticket", "utterance": joined_utt}
        for k in ("side", "qty", "limit_price"):
            if s.get(k):
                partial_tk[k] = s[k]
        return {
            "ok": True,
            "tier": tier,
            "status": "open_ticket",
            "probe_cleared": True,
            "utterance": joined_utt,
            "placed_to_broker": False,
            "reply": f"已为您打开 {sym_t} 统一下单票据，请核对并补全要素后手工提交。",
            "panel_action": {"open_order_ticket": partial_tk},
        }

    if kind == "watchlist_action":
        w_op = str(s.get("watchlist_op") or "add").strip().lower()
        sym_w = str(s.get("symbol") or "").strip().upper()
        if ai_broker is None or w_op not in {"add", "remove", "clear_all"} or (w_op != "clear_all" and not sym_w):
            return {"ok": False, "tier": tier, "status": "rejected", "probe_cleared": True, "utterance": joined_utt, "message": "自选操作缺少明确代码或动作"}
        rid, _ = ai_broker.start_run(provider="voice_local", require_confirm_for_writes=True)
        try:
            wl_res = ai_broker.dispatch(engine, rid, "manage_watchlist", {"op": w_op, "symbol": sym_w})
        finally:
            ai_broker.finish_run(rid)
        if wl_res.get("ok") and wl_res.get("confirm_card"):
            return {
                "ok": True,
                "tier": tier,
                "status": "confirm_card",
                "probe_cleared": True,
                "utterance": joined_utt,
                "placed_to_broker": False,
                "confirm_card": wl_res["confirm_card"],
                "reply": wl_res.get("message") or "已弹出自选确认卡片，请点击「确认执行」。",
                "panel_action": {},
            }
        return {"ok": False, "tier": tier, "status": "rejected", "probe_cleared": True, "utterance": joined_utt, "message": str(wl_res.get("error") or "自选操作失败")}

    if kind == "range_query":
        res_r = _handle_range_result(
            engine,
            {
                "symbol": str(s.get("symbol") or "").strip().upper(),
                "low_price": float(s["low_price"]),
                "high_price": float(s["high_price"]),
                "direction": "both",
            },
            utterance=joined_utt,
        )
        res_r["probe_cleared"] = True
        return res_r

    if kind == "order_action":
        raw_act = {
            "op": str(s.get("op") or "").strip().lower(),
            "ib_order_id": s.get("ib_order_id"),
            "symbol": str(s.get("symbol") or "").strip().upper(),
            "new_limit_price": s.get("new_limit_price"),
            "note": joined_utt,
        }
        res_a = _handle_action_preview(engine, raw_act, ai_run_id=eff_run_id, utterance=joined_utt)
        res_a["probe_cleared"] = True
        return res_a

    # order_create
    sec_eff = str(s.get("sec_type") or "STK").strip().upper() or "STK"
    use_bbo = bool(s.get("use_realtime_bbo")) or bool(str(s.get("price_mode") or "").strip())
    price_mode = str(s.get("price_mode") or "").strip().lower()
    if use_bbo and not price_mode and s.get("limit_price") in (None, "", 0):
        price_mode = "natural"
    order_req: dict[str, Any] = {
        "symbol": str(s.get("symbol") or "").strip().upper(),
        "sec_type": sec_eff,
        "side": str(s.get("side") or "").strip().upper(),
        "intent": str(s.get("intent") or "open").strip().lower() or "open",
        "qty": None if (str(s.get("intent") or "") == "close" and s.get("close_all") and not s.get("qty")) else s.get("qty"),
        "order_type": str(s.get("order_type") or "LMT").strip().upper() or "LMT",
        "limit_price": None if (use_bbo and s.get("limit_price") in (None, "", 0)) else s.get("limit_price"),
        "price_mode": price_mode if s.get("limit_price") in (None, "", 0) else "",
        "tif": str(s.get("tif") or "DAY").strip().upper() or "DAY",
        "outside_rth": bool(s.get("outside_rth") and sec_eff == "STK"),
        "stop_price": s.get("stop_price"),
        "take_profit_price": s.get("take_profit_price"),
        "stop_loss_price": s.get("stop_loss_price"),
        "stop_loss_limit": s.get("stop_loss_limit"),
        "trailing_percent": s.get("trailing_percent"),
        "trail_amount": s.get("trail_amount"),
        "lmt_price_offset": s.get("lmt_price_offset"),
        "trail_stop_price": s.get("trail_stop_price"),
        "expiry": str(s.get("expiry") or "").strip(),
        "strike": s.get("strike"),
        "right": str(s.get("right") or "").strip().upper(),
        "note": joined_utt,
        "utterance": joined_utt,
    }
    if isinstance(s.get("conditions"), list) and s["conditions"]:
        order_req["conditions"] = list(s["conditions"])
    if isinstance(s.get("underlying_trigger"), dict):
        order_req["underlying_trigger"] = dict(s["underlying_trigger"])
    prev_out, action_ev = build_ai_order_preview(
        engine, order_req, run_id=eff_run_id, require_realtime_bbo=bool(use_bbo and order_req["limit_price"] is None)
    )
    if not prev_out.get("ok"):
        err_txt = str(prev_out.get("error") or "无法生成下单预览")
        # 若因「现价」无实时 L1 盘口失败，恢复草稿并回退追问具体限价，不中断对话
        if use_bbo and order_req["limit_price"] is None and any(k in err_txt for k in ("非实时", "L1", "盘口", "买一", "卖一")):
            draft.slots["use_realtime_bbo"] = False
            draft.slots["price_mode"] = ""
            draft.slots["limit_price"] = None
            draft.missing_slots = compute_missing_slots("order_create", draft.slots)
            store.restore(draft)
            return _make_clarify_resp(
                draft,
                tier=tier,
                utterance=utterance,
                reply="当前暂无实时 L1 盘口，无法按现价转换，请直接报出具体限价金额。",
            )
        return {
            "ok": False,
            "tier": tier,
            "status": "rejected",
            "probe_cleared": True,
            "utterance": joined_utt,
            "message": err_txt,
        }
    packed = _pack_order_preview_resp(prev_out, action_ev, tier=tier, utterance=joined_utt)
    packed["probe_cleared"] = True
    return packed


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
    interactive_probe: bool = False,
    probe_id: str = "",
    actor: str = "panel",
    provider: str = "",
) -> dict[str, Any]:
    """执行 Tier-0 -> Tier-1(18082) -> Tier-2 三级本地语音指令路由（支持多轮缺参追问补槽）。"""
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
    now_utc = engine.clock.now_utc() if hasattr(engine, "clock") else None
    probe_store = get_probe_store(engine)
    clean_pid = str(probe_id or "").strip()
    if not clean_pid and not read_only and text:
        from ibkr_engine.order_preview import try_dispatch_open_preview_voice_intent
        if (pv_resp := try_dispatch_open_preview_voice_intent(engine, text, context, run_id=eff_run_id)) is not None:
            return pv_resp

    # 0) 多轮缺参追问续轮分支（允许单字答复如「5」「买」，严控 TTL/actor 隔离、语义安全门与并发版本锁）
    if clean_pid:
        active_draft = probe_store.get(clean_pid, actor=actor)
        if active_draft is None:
            # F6：凡携带非空 probe_id 却查不到该 actor 有效草稿（过期/淘汰/已取消/已消费），无条件拦截，严禁跌落按首轮新单执行
            return {
                "ok": False,
                "tier": "safety",
                "status": "rejected",
                "probe_cleared": True,
                "utterance": text,
                "message": "追问已超时或已结束，请重新唤醒后再下达指令",
            }
        if active_draft is not None and active_draft.intent_kind == "order_action_select":
            if is_probe_cancel_utterance(text):
                probe_store.delete(active_draft.probe_id)
                return {"ok": False, "tier": "safety", "status": "probe_cancelled", "probe_cleared": True, "utterance": text, "placed_to_broker": False, "local_only_tts": True, "message": "好的，已取消本次选单。"}
            if read_only:
                return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "placed_to_broker": False, "message": "只读追问窗口禁止执行改撤选单操作"}
            sel_safe = validate_utterance_safety(text)
            m_pick = re.fullmatch(r"(?:选|第|委托号?|单号?)?\s*([0-9]{1,9})\s*(?:号|单|笔)?[。!！\s]*", norm)
            cand_ids = [int(x) for x in (active_draft.slots.get("candidate_ids") or []) if str(x).isdigit()]
            if sel_safe or not m_pick:
                probe_store.touch(active_draft)
                return _make_clarify_resp(active_draft, tier="safety", utterance=text, reply=sel_safe or f"请仅报出候选委托号：{' / '.join(str(i) for i in cand_ids)}（或说取消）。")
            picked_oid = int(m_pick.group(1))
            if picked_oid in cand_ids:
                sel_act: dict[str, Any] = {"op": str(active_draft.slots.get("op") or "cancel"), "ib_order_id": picked_oid, "note": text[:120]}
                if active_draft.slots.get("new_limit_price"):
                    sel_act["new_limit_price"] = float(active_draft.slots["new_limit_price"])
                probe_store.delete(active_draft.probe_id)
                return _handle_action_preview(engine, sel_act, ai_run_id=eff_run_id, utterance=text)
            probe_store.touch(active_draft)
            return _make_clarify_resp(active_draft, tier="tier0", utterance=text, reply=f"请从候选委托号中选择：{' / '.join(str(i) for i in cand_ids)}（或说取消）。")
        if True:
            if not text:
                return _make_clarify_resp(
                    active_draft,
                    tier="tier0",
                    utterance=text,
                    reply=format_clarify_prompt(active_draft.intent_kind, active_draft.slots, active_draft.missing_slots),
                )
            if len(text) > 400:
                probe_store.delete(active_draft.probe_id)
                return {
                    "ok": False,
                    "tier": "safety",
                    "status": "rejected",
                    "probe_cleared": True,
                    "utterance": text,
                    "message": "单条语音固定指令超过 400 字上限，请拆分或改用文字对话",
                }
            if active_draft.symbol_was_implicit and frozen_symbol and active_draft.frozen_symbol and frozen_symbol != active_draft.frozen_symbol:
                probe_store.delete(active_draft.probe_id)
                return {
                    "ok": False,
                    "tier": "safety",
                    "status": "rejected",
                    "probe_cleared": True,
                    "utterance": text,
                    "message": "页面标的已切换，已取消上一笔未完成指令",
                }
            if is_probe_cancel_utterance(text):
                probe_store.delete(active_draft.probe_id)
                return {
                    "ok": False,
                    "tier": "safety",
                    "status": "probe_cancelled",
                    "probe_cleared": True,
                    "utterance": text,
                    "placed_to_broker": False,
                    "local_only_tts": True,
                    "message": "好的，已取消本次指令。",
                }

            # 追问中途查现价不丢草稿；若明确切页导航则清草稿转切页
            mid_t0 = match_tier0_command(text, context=frozen_ctx, company_names=names, allow_natural_quote=True)
            if mid_t0 is not None and mid_t0.kind == "quote":
                sym_q = mid_t0.symbol or str(active_draft.slots.get("symbol") or "").strip().upper()
                q_obj = lookup_local_quote(engine, sym_q) if sym_q else None
                probe_store.touch(active_draft)
                re_ask = format_clarify_prompt(active_draft.intent_kind, active_draft.slots, active_draft.missing_slots)
                if isinstance(q_obj, dict) and q_obj.get("last"):
                    b_s = f"，买一 {float(q_obj['bid']):.2f}" if q_obj.get("bid") else ""
                    a_s = f"，卖一 {float(q_obj['ask']):.2f}" if q_obj.get("ask") else ""
                    q_brief = f"{sym_q} 最新参考价 {float(q_obj['last']):.2f}{b_s}{a_s}。"
                else:
                    q_brief = f"本地暂无 {sym_q or '该股'} 报价缓存。"
                return _make_clarify_resp(
                    active_draft,
                    tier="tier0",
                    utterance=text,
                    reply=f"{q_brief} 继续刚才的指令：{re_ask}",
                )
            if mid_t0 is not None and mid_t0.kind in {"nav", "navigate", "ui_control"} and can_handle_tier0_match(engine, mid_t0):
                probe_store.delete(active_draft.probe_id)
            else:
                if active_draft.turn_count >= PROBE_MAX_TURNS:
                    probe_store.delete(active_draft.probe_id)
                    return {
                        "ok": False,
                        "tier": "safety",
                        "status": "rejected",
                        "probe_cleared": True,
                        "utterance": text,
                        "message": "连续追问轮次已达上限，已取消草稿，请重新说出完整指令",
                    }
                # F2：续轮前置语义门禁（拦截犹豫/二选一、疑问试探与多动作，绝不合并生成预览）
                cleaned_acts = re.sub(r"止盈\s*(?:买入|卖出)?[^,，。;；]*|止损\s*(?:买入|卖出)?[^,，。;；]*", "", text)
                if (
                    _ALT_RE.search(text)
                    or talk_not_order(text)
                    or _COMPOUND_CONN_RE.search(text)
                    or len(_PRIMARY_ACT_RE.findall(cleaned_acts)) > 1
                ):
                    probe_store.touch(active_draft)
                    return _make_clarify_resp(
                        active_draft,
                        tier="safety",
                        utterance=text,
                        reply="检测到犹豫、疑问或多动作表述，请直接明确说出单一确定参数。",
                    )
                if active_draft.intent_kind == "order_create" and (to_model := hand_order_to_model(engine, text, norm, earlier="，".join(active_draft.utterance_history), provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only)): probe_store.delete(active_draft.probe_id); return to_model
                delta, ack, soft_warn = extract_probe_turn_delta(
                    text, draft=active_draft, names=names, frozen_symbol=frozen_symbol, now=now_utc
                )
                if soft_warn:
                    probe_store.touch(active_draft)
                    return _make_clarify_resp(active_draft, tier="tier0", utterance=text, reply=soft_warn)
                if not delta:
                    # 规则未提取到增量且本机 18082 在线时，尝试本地语义补槽并严格校验 await 前后草稿版本（F7）
                    if local_intent_status().get("ready"):
                        expected_ver = active_draft.version
                        llm_probe = await _call_local_intent_llm(text, frozen_ctx=frozen_ctx, timeout_sec=3.0)
                        latest_draft = probe_store.get(clean_pid, actor=actor)
                        if latest_draft is None or latest_draft.version != expected_ver:
                            return {
                                "ok": False,
                                "tier": "safety",
                                "status": "rejected",
                                "probe_cleared": True,
                                "utterance": text,
                                "message": "该笔追问草稿已变更或已取消",
                            }
                        active_draft = latest_draft
                        if llm_probe.get("ok") and isinstance(llm_probe.get("data"), dict):
                            ld = llm_probe["data"]
                            cand_delta: dict[str, Any] = {}
                            for k in (
                                "symbol",
                                "side",
                                "qty",
                                "limit_price",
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
                            ):
                                v = ld.get(k)
                                if v not in (None, "", 0) and (k not in active_draft.slots or active_draft.slots.get(k) in (None, "", 0)):
                                    cand_delta[k] = v
                            if ld.get("use_realtime_bbo") and "limit_price" in active_draft.missing_slots:
                                cand_delta["use_realtime_bbo"] = True
                                cand_delta["price_mode"] = "natural"
                            delta = cand_delta
                ok_merge, merge_err = validate_and_merge_delta(
                    active_draft, delta, utterance=text, names=names, frozen_symbol=frozen_symbol
                )
                if not ok_merge:
                    probe_store.touch(active_draft)
                    return _make_clarify_resp(active_draft, tier="tier0", utterance=text, reply=merge_err)
                probe_store.touch(active_draft)
                if active_draft.missing_slots:
                    if not delta:
                        re_ask = format_clarify_prompt(active_draft.intent_kind, active_draft.slots, active_draft.missing_slots)
                        return _make_clarify_resp(
                            active_draft,
                            tier="tier0",
                            utterance=text,
                            reply=f"没太听清，{re_ask}",
                        )
                    return _make_clarify_resp(
                        active_draft,
                        tier="tier0",
                        utterance=text,
                        reply=format_clarify_prompt(
                            active_draft.intent_kind,
                            active_draft.slots,
                            active_draft.missing_slots,
                            acknowledged=ack,
                        ),
                    )
                return _finalize_completed_probe_draft(
                    engine,
                    active_draft,
                    eff_run_id=eff_run_id,
                    ai_broker=ai_broker,
                    store=probe_store,
                    utterance=text,
                    tier="tier0",
                )

    if len(text) < 2:
        return {"ok": False, "tier": "safety", "status": "rejected", "too_short": True, "utterance": text, "message": "语音指令过短，请重说具体指令"}
    if len(text) > 400:
        return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "message": "单条语音固定指令超过 400 字上限，请拆分或改用文字对话"}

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
        if interactive_probe and not read_only:
            draft = probe_store.create(
                actor=actor,
                intent_kind="open_ticket",
                slots={},
                missing_slots=["symbol"],
                utterance=text,
                frozen_symbol=frozen_symbol,
            )
            return _make_clarify_resp(draft, tier="tier0", utterance=text, reply=format_clarify_prompt("open_ticket", {}, ["symbol"]))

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
    if interactive_probe and not read_only and ai_broker is not None:
        wl_init = extract_initial_partial_draft(text, parsed_vo=None, names=names, frozen_symbol=frozen_symbol, now=now_utc)
        if wl_init is not None and wl_init[0] == "watchlist_action":
            wl_kind, wl_slots, wl_imp = wl_init
            wl_miss = compute_missing_slots(wl_kind, wl_slots)
            if wl_miss:
                draft = probe_store.create(
                    actor=actor,
                    intent_kind=wl_kind,
                    slots=wl_slots,
                    missing_slots=wl_miss,
                    utterance=text,
                    frozen_symbol=frozen_symbol,
                    symbol_was_implicit=wl_imp,
                )
                return _make_clarify_resp(draft, tier="tier0", utterance=text, reply=format_clarify_prompt(wl_kind, wl_slots, wl_miss))

    # 0) 0ms 确定性纯视图 ui_control 优先放行（严防期权链/挂单筛选被交易线索词误拦；含明确交易动词/数量/单号时跳过）
    if (
        not _PRIMARY_ACT_RE.search(text)
        and not _QTY_UNIT_NUM_RE.search(norm)
        and not _CANCEL_ID_RE.search(norm)
        and not _AMEND_ID_RE.search(norm)
    ):
        from ibkr_engine import ai_ui_catalog

        t0_ui = ai_ui_catalog.match_tier0_ui_control(text, context=frozen_ctx)
        if t0_ui is not None:
            ui_aid, ui_params, ui_label = t0_ui
            ui_res, ui_ev = ai_ui_catalog.validate_and_authorize_ui_control(
                engine, ui_aid, ui_params, context=frozen_ctx, channel="voice_18082", seq=1
            )
            if read_only and ui_res.get("ui_side_effect") in {"export", "tts_network"}:
                return {
                    "ok": False,
                    "tier": "safety",
                    "status": "rejected",
                    "utterance": text,
                    "placed_to_broker": False,
                    "message": "追问窗口仅支持本地只读查询与纯视图界面操控，外发或导出操作请重新喊唤醒词",
                }
            if ui_res.get("ok") and isinstance(ui_ev, dict):
                ev_body = {k: v for k, v in ui_ev.items() if k != "type"}
                return {
                    "ok": True,
                    "tier": "tier0",
                    "status": "answered",
                    "utterance": text,
                    "placed_to_broker": False,
                    "reply": f"已为您{ui_label}。",
                    "panel_action": ev_body,
                    "panel_actions": [ev_body],
                }
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "placed_to_broker": False,
                "message": str(ui_res.get("error") or "界面操控参数不足"),
            }

    has_trade_cue = _has_trade_or_order_cue(text, norm, names=names, frozen_symbol=frozen_symbol)
    def _cloud_ok_now() -> bool: return is_cloud_route_authorized(engine, provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only)[0]
    def _esc_ok_now() -> bool: return is_cloud_escalate_allowed(engine, provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only)[0]

    cloud_auth_ok = _cloud_ok_now()
    llm_is_mocked = _call_local_intent_llm is not _REAL_CALL_LOCAL_INTENT_LLM
    registry_cands: list[dict[str, Any]] = []

    # 0-safe) 含交易动词/数量/单号时先走安全门，确保混合句（「不要买苹果，打开持仓」「市价买苹果顺便看看行情」）0ms 拒绝且绝不碰 UI
    if has_trade_cue:
        pre_safe = validate_utterance_safety(text)
        if pre_safe:
            return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": pre_safe}

    # 0a-0) Tier-0.5 注册表驱动纯本地语义/槽位直通（未桩替 18082 且无买卖动词/数量/单号时直通；覆盖「只看 Call」等纯视图口令）
    if (
        not llm_is_mocked
        and not _PRIMARY_ACT_RE.search(text)
        and not _QTY_UNIT_NUM_RE.search(norm)
        and not _CANCEL_ID_RE.search(norm)
        and not _AMEND_ID_RE.search(norm)
    ):
        t05_hit, registry_cands = match_registered_intent_local(
            text, context=frozen_ctx, read_only=read_only, cloud_allowed=cloud_auth_ok, company_names=names
        )
        if t05_hit is not None:
            from ibkr_engine import ai_ui_catalog

            u5_aid, u5_params, u5_label = t05_hit
            u5_res, u5_ev = ai_ui_catalog.validate_and_authorize_ui_control(
                engine, u5_aid, u5_params, context=frozen_ctx, channel="voice_tier0_5", seq=1
            )
            if read_only and u5_res.get("ui_side_effect") in {"export", "tts_network"}:
                return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "placed_to_broker": False, "message": "追问窗口仅支持本地只读查询与纯视图界面操控，外发或导出操作请重新喊唤醒词"}
            if u5_res.get("ok") and isinstance(u5_ev, dict):
                ev_body = {k: v for k, v in u5_ev.items() if k != "type"}
                return {"ok": True, "tier": "tier0.5", "status": "answered", "utterance": text, "placed_to_broker": False, "reply": f"已为您{u5_label}。", "panel_action": ev_body, "panel_actions": [ev_body]}

    # 0a) 纯只读查询与界面导航（不含任何交易/改撤/数量/期权线索时优先毫秒级本地回答）
    if not has_trade_cue:
        t0_match = match_tier0_command(text, context=frozen_ctx, company_names=names, allow_natural_quote=True, allow_bare_stock_nav=True)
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
                first_action.get("open_order_preview")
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
                "panel_actions": panel_actions,
            }

        # 0a-2) 全量股票查价零上云闭环：所有已识别查价均在本地终结，绝不送往 Gemini
        if t0_match is not None and t0_match.kind == "quote":
            sym_q = t0_match.symbol
            if is_locally_known_symbol(engine, sym_q):
                return {
                    "ok": True, "tier": "tier0", "status": "answered", "utterance": text, "placed_to_broker": False, "local_only_tts": True,
                    "reply": f"本地暂无 {sym_q} 报价缓存，已为您打开 {sym_q} 个股页面实时拉取最新行情。", "panel_action": {"navigate": f"#stock/{sym_q}"},
                }
            return {
                "ok": False, "tier": "tier0", "status": "rejected", "utterance": text, "placed_to_broker": False, "local_only_tts": True,
                "message": f"本地暂无 {sym_q} 报价与标的数据，请先在选股或搜索中打开该股拉取行情",
            }

        # 0a-3) 非本地缓存股票代码导航：在线走 IBKR 只读合约核验闭环（零云端 LLM 开销），离线明确拒猜
        if t0_match is not None and t0_match.kind == "nav" and t0_match.page == "stock" and t0_match.symbol:
            return await resolve_voice_stock_nav_fallback(engine, symbol=t0_match.symbol, utterance=text)

        # 0b) 纯非交易问句/对话：Tier-0.5 开放投研快筛跳过 18082；其余先走 18082 兼容链路或灰区 Tier-1 Fast Router
        is_open_research_q = bool(_DEEP_ANALYSIS_CUE_RE.search(text) and not _LOCAL_UI_NAV_CUE_RE.search(text))
        if not is_open_research_q:
            llm_non_trade: dict[str, Any] = {"ok": False, "offline": True}
            used_fast_tier = "tier1"
            if llm_is_mocked or httpx.AsyncClient is not _REAL_ASYNC_CLIENT or local_intent_status().get("ready"):
                llm_non_trade = await _call_local_intent_llm(text, frozen_ctx=frozen_ctx, timeout_sec=2.5)
            elif _cloud_ok_now():
                fast_cands = select_fast_router_candidates(text, registry_cands)
                if fast_cands:
                    llm_non_trade = await call_fast_cloud_intent_router(
                        text, engine=engine, frozen_ctx=frozen_ctx, candidates=fast_cands,
                        provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only, allowed_trade_kinds=frozenset(),
                    )
                if llm_non_trade.get("security_block"):
                    return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": str(llm_non_trade.get("error") or "模型输出越权，已安全拦截")}
                if llm_non_trade.get("ok"):
                    used_fast_tier = "tier1_fast"
            if llm_non_trade.get("ok") and isinstance(llm_non_trade.get("data"), dict):
                nt_slots = llm_non_trade["data"]
                nt_kind = str(nt_slots.get("intent_kind") or "").strip()
                if nt_kind == "ui_navigate":
                    from ibkr_engine.ai_actions import validate_ui_route
                    from ibkr_engine.ai_tier0 import _resolve_quote_symbol, _valid_ticker

                    nav_page, raw_sym = str(nt_slots.get("page") or "").strip().lower(), str(nt_slots.get("symbol") or "").strip()
                    sym_nav = (_resolve_quote_symbol(raw_sym, company_names=names) or _valid_ticker(raw_sym)) if raw_sym else ""
                    if nav_page == "stock" and sym_nav and not is_locally_known_symbol(engine, sym_nav):
                        nav_fb = await resolve_voice_stock_nav_fallback(engine, symbol=sym_nav, utterance=text)
                        if used_fast_tier != "tier1": nav_fb["tier"] = used_fast_tier
                        return nav_fb
                    target_hash, nav_err = validate_ui_route(nav_page, symbol=sym_nav)
                    if not nav_err and target_hash:
                        return {"ok": True, "tier": used_fast_tier, "status": "answered", "utterance": text, "placed_to_broker": False, "reply": f"已切至 `{target_hash}`。", "panel_action": {"navigate": target_hash}}
                elif nt_kind == "ui_control":
                    from ibkr_engine import ai_ui_catalog

                    raw_aid = str(nt_slots.get("ui_action_id") or "").strip()
                    raw_pj = str(nt_slots.get("ui_params_json") or "").strip()
                    parsed_ui_params: dict[str, Any] = {}
                    if raw_pj:
                        try:
                            obj_p = json.loads(raw_pj)
                        except Exception:
                            return {
                                "ok": False,
                                "tier": "tier1",
                                "status": "rejected",
                                "utterance": text,
                                "placed_to_broker": False,
                                "message": "本地模型输出的界面操控参数 JSON 无效，已拒绝执行",
                            }
                        if not isinstance(obj_p, dict):
                            return {
                                "ok": False,
                                "tier": "tier1",
                                "status": "rejected",
                                "utterance": text,
                                "placed_to_broker": False,
                                "message": "本地模型输出的界面操控参数必须为 JSON 对象，已拒绝执行",
                            }
                        parsed_ui_params = obj_p
                    if raw_aid:
                        ui_res, ui_ev = ai_ui_catalog.validate_and_authorize_ui_control(
                            engine, raw_aid, parsed_ui_params, context=frozen_ctx, channel="voice_18082", seq=1
                        )
                        if ui_res.get("ok") and isinstance(ui_ev, dict):
                            eff = ui_res.get("ui_side_effect")
                            if eff == "export" and not re.search(r"导出|下载\s*csv|保存\s*csv", text, re.I):
                                return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": "原话未明确要求导出，已安全拦截"}
                            if eff == "tts_network":
                                need_tts = ("voice_enabled" in parsed_ui_params or "speak" in parsed_ui_params or "read_index" in parsed_ui_params)
                                if need_tts and (not _cloud_ok_now() or not re.search(r"播报|朗读|念出来|读出来|自动读", text)):
                                    return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": "未授权或未明确要求语音播报，已安全拦截"}
                                if "popup_enabled" in parsed_ui_params and not re.search(r"弹窗", text):
                                    return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": "原话未明确要求新闻弹窗，已安全拦截"}
                            if not (read_only and eff in {"export", "tts_network"}):
                                ev_body = {k: v for k, v in ui_ev.items() if k != "type"}
                                return {
                                    "ok": True,
                                    "tier": used_fast_tier,
                                    "status": "answered",
                                    "utterance": text,
                                    "placed_to_broker": False,
                                    "reply": str(ui_res.get("message") or "已执行界面操作。"),
                                    "panel_action": ev_body,
                                    "panel_actions": [ev_body],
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
                        if nt_slots.get("query_params_json"):
                            try:
                                qp_obj = json.loads(str(nt_slots["query_params_json"]))
                            except Exception:
                                qp_obj = {}
                            q_args.update(sanitize_readonly_tool_params(q_tool, qp_obj))
                        q_res = exec_ai_tool(
                            engine, news_service, None, eff_run_id, q_tool, q_args, provider="voice_local", allowed_tools={q_tool}
                        )
                        if q_res.get("ok", True):
                            return {
                                "ok": True,
                                "tier": used_fast_tier,
                                "status": "answered",
                                "utterance": text,
                                "placed_to_broker": False,
                                "reply": _summarize_readonly_query(q_tool, q_res),
                                "data": q_res,
                                "panel_action": {},
                            }
                elif nt_kind == "watchlist_action" and not read_only and ai_broker is not None:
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
        if read_only:
            if not registry_cands and not _DEEP_ANALYSIS_CUE_RE.search(text) and not any(w in text for w in ("导出", "播报", "朗读")):
                return {"ok": True, "tier": "tier0", "status": "ignored", "voice_ctrl": "empty", "utterance": text, "placed_to_broker": False, "reply": "", "message": ""}
            return {
                "ok": False,
                "tier": "safety",
                "status": "rejected",
                "utterance": text,
                "message": "追问窗口仅支持本地只读查询与界面导航，交易或深度问答请重新喊唤醒词",
            }
        if _esc_ok_now():
            return {"ok": True, "tier": "tier2", "status": "escalate_cloud", "utterance": text, "message": "已转入 AI 副驾回答"}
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
            "safety_block": True,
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

    # 1b-2) Tier-0.5 无委托号口语改撤单（复用 order_action_preview 正向归属证明与歧义选单追问）
    if is_registry_match_enabled():
        sym_act = extract_symbol_order_action(text, names=names, frozen_symbol=frozen_symbol)
        if sym_act is not None:
            exp_side = str(sym_act.pop("expect_side", "") or "")
            exp_type = str(sym_act.pop("expect_type", "") or "")
            sym_act["note"] = text[:120]
            pv_res = engine.order_action_preview(sym_act, ai_initiated=True, ai_run_id=eff_run_id)
            if pv_res.get("ok"):
                if exp_side or exp_type:
                    pv_oid = int(pv_res.get("ib_order_id") or 0)
                    ord_hit = next((o for o in (engine.broker.open_orders() or []) if int(getattr(o, "ib_order_id", 0) or 0) == pv_oid), None)
                    act_side = str(getattr(ord_hit, "side", "") or (pv_res.get("sheet") or {}).get("side") or "").upper()
                    act_type = str(getattr(ord_hit, "order_type", "") or (pv_res.get("sheet") or {}).get("order_type") or "").upper()
                    side_bad = bool(exp_side and act_side != exp_side)
                    leg_txt = str((pv_res.get("sheet") or {}).get("leg_role") or pv_res.get("leg_role") or "").lower()
                    type_bad = bool((exp_type == "TP" and leg_txt != "take_profit") or (exp_type == "STP" and "STP" not in act_type and leg_txt != "stop_loss") or (exp_type == "LMT" and act_type not in {"LMT", "STP LMT"}))
                    if side_bad or type_bad:
                        try: engine.dismiss_order_action_preview(str(pv_res["preview_id"]), actor=actor)
                        except Exception: pass
                        return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "message": f"目标挂单与您指定的{'方向' if side_bad else '订单类型'}不符，已安全拒绝，请报出具体委托号"}
                return _pack_action_preview_resp(pv_res, utterance=text)
            if pv_res.get("ambiguous") and isinstance(pv_res.get("candidates"), list) and pv_res["candidates"]:
                msg_amb = str(pv_res.get("message") or "")
                if "手工单" not in msg_amb and interactive_probe:
                    c_ids = [int(c.get("ib_order_id") or 0) for c in pv_res["candidates"] if int(c.get("ib_order_id") or 0) > 0]
                    if c_ids:
                        sel_slots: dict[str, Any] = {"op": sym_act["op"], "symbol": sym_act["symbol"], "candidate_ids": c_ids}
                        if sym_act.get("new_limit_price"):
                            sel_slots["new_limit_price"] = float(sym_act["new_limit_price"])
                        draft_sel = probe_store.create(actor=actor, intent_kind="order_action_select", slots=sel_slots, missing_slots=["action_target"], utterance=text, frozen_symbol=frozen_symbol)
                        return _make_clarify_resp(draft_sel, tier="tier0.5", utterance=text, reply=f"{sym_act['symbol']} 有 {len(c_ids)} 笔候选引擎挂单，请说出要操作的委托号：{' / '.join(str(i) for i in c_ids)}")
            return {"ok": False, "tier": "tier0.5", "status": "rejected", "utterance": text, "message": str(pv_res.get("message") or "无法定位可改撤的合天引擎委托")}

    # 1c) Tier-0 日内高低点期权测算（未显式指定代码时默认使用右侧详情栏当前标的）
    range_q = parse_range_voice_query(text, names=names, default_symbol=frozen_symbol)
    if range_q is not None:
        trace_err = _trace_slots_or_error(text, {"symbol": range_q["symbol"]}, names=names, frozen_symbol=frozen_symbol)
        if trace_err:
            return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": text, "message": trace_err}
        return _handle_range_result(engine, range_q, utterance=text)

    # 1d) Tier-0 确定性交易规则解析（先原话解析，未命中再去噪重解；安全红线已在原话完成）
    clean_trade = clean_colloquial_utterance(text) if is_registry_match_enabled() else text
    parsed = parse_voice_order(
        text,
        names=names,
        default_symbol=frozen_symbol,
        allow_default_symbol=bool(frozen_symbol),
        now=engine.clock.now_utc() if hasattr(engine, "clock") else None,
    )
    if not parsed.get("ok") and clean_trade and clean_trade != text:
        parsed_clean = parse_voice_order(clean_trade, names=names, default_symbol=frozen_symbol, allow_default_symbol=bool(frozen_symbol), now=engine.clock.now_utc() if hasattr(engine, "clock") else None)
        if parsed_clean.get("ok") or (parsed_clean.get("partial") and not parsed.get("partial")):
            parsed = parsed_clean
    if not parsed.get("ok") and _HAS_REALTIME_NOW_PX_RE.search(norm) and isinstance(parsed.get("partial"), dict) and "限价" in str(parsed.get("message") or "") and parsed["partial"].get("limit_price") in (None, "", 0):
        cand_part = dict(parsed["partial"])
        if cand_part.get("symbol") and (cand_part.get("side") or cand_part.get("intent") == "close") and (
            cand_part.get("qty") or (cand_part.get("intent") == "close" and _CLOSE_ALL_RE.search(text))
        ):
            cand_part["price_mode"] = "natural"
            parsed = {"ok": True, "payload": cand_part, "message": ""}
    if (to_model := hand_order_to_model(engine, text, norm, parsed=parsed, provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only)): return to_model
    if parsed.get("ok") and isinstance(parsed.get("payload"), dict):
        payload = dict(parsed["payload"])
        bare_err = validate_inferred_bare_limit(engine, payload)
        if bare_err:
            return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "message": bare_err}
        payload["utterance"] = text[:120]
        payload["note"] = text[:120]
        require_bbo = _apply_explicit_bbo_flag(text, payload)
        if str(payload.get("intent") or "") == "close" and payload.get("qty") in (None, "", 0) and not _CLOSE_ALL_RE.search(text):
            if interactive_probe:
                c_slots = dict(payload)
                c_slots["intent"] = "close"
                if require_bbo:
                    c_slots["use_realtime_bbo"] = True
                c_miss = compute_missing_slots("order_create", c_slots)
                if c_miss:
                    draft = probe_store.create(
                        actor=actor,
                        intent_kind="order_create",
                        slots=c_slots,
                        missing_slots=c_miss,
                        utterance=text,
                        frozen_symbol=frozen_symbol,
                        symbol_was_implicit=bool(frozen_symbol and c_slots.get("symbol") == frozen_symbol and not _explicit_symbols_in_text(text, names)),
                    )
                    return _make_clarify_resp(draft, tier="tier0", utterance=text, reply=format_clarify_prompt("order_create", c_slots, c_miss))
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "message": "平仓未明确数量，请说出具体股/张数或明确说「全平 / 全部清仓」",
            }
        prev_out, action_ev = build_ai_order_preview(engine, payload, run_id=eff_run_id, require_realtime_bbo=require_bbo)
        if not prev_out.get("ok"):
            err_txt = str(prev_out.get("error") or "无法生成下单预览")
            if interactive_probe and require_bbo and payload.get("limit_price") in (None, "", 0) and any(k in err_txt for k in ("非实时", "L1", "盘口", "买一", "卖一")):
                b_slots = dict(payload)
                b_slots["use_realtime_bbo"] = False
                b_slots["price_mode"] = ""
                b_slots["limit_price"] = None
                if str(b_slots.get("intent") or "") == "close" and _CLOSE_ALL_RE.search(text):
                    b_slots["close_all"] = True
                b_miss = compute_missing_slots("order_create", b_slots)
                if b_miss:
                    draft = probe_store.create(
                        actor=actor,
                        intent_kind="order_create",
                        slots=b_slots,
                        missing_slots=b_miss,
                        utterance=text,
                        frozen_symbol=frozen_symbol,
                        symbol_was_implicit=bool(frozen_symbol and b_slots.get("symbol") == frozen_symbol and not _explicit_symbols_in_text(text, names)),
                    )
                    return _make_clarify_resp(draft, tier="tier0", utterance=text, reply="当前暂无实时 L1 盘口，无法按现价转换，请直接报出具体限价金额。")
            return {
                "ok": False,
                "tier": "tier0",
                "status": "rejected",
                "utterance": text,
                "message": err_txt,
            }
        return _pack_order_preview_resp(prev_out, action_ev, tier="tier0", utterance=text)

    # 1e) 交互式多轮追问快车道：若 Tier-0 已明确识别出残缺槽位且句中数字全部归位（或 18082 未启动），毫秒级直接追问
    t0_probe_cand = (
        extract_initial_partial_draft(text, parsed_vo=parsed, names=names, frozen_symbol=frozen_symbol, now=now_utc)
        if interactive_probe
        else None
    )
    if t0_probe_cand is not None:
        p_kind, p_slots, p_imp = t0_probe_cand
        p_miss = compute_missing_slots(p_kind, p_slots)
        if p_miss and (all_spoken_numbers_accounted(text, p_slots) or not local_intent_status().get("ready")):
            draft = probe_store.create(
                actor=actor,
                intent_kind=p_kind,
                slots=p_slots,
                missing_slots=p_miss,
                utterance=text,
                frozen_symbol=frozen_symbol,
                symbol_was_implicit=p_imp,
            )
            return _make_clarify_resp(draft, tier="tier0", utterance=text, reply=format_clarify_prompt(p_kind, p_slots, p_miss))

    # 如果 Tier-0 已命中局部下单要素，且缺字段属于关键数量/代码/行权价等明确提示，先尝试本地 18082；离线且非 partial 半成品且云授权通过时走极轻 Fast Router
    has_partial_trade = bool(isinstance(parsed, dict) and parsed.get("partial"))
    llm_res: dict[str, Any] = {"ok": False, "offline": True}
    if llm_is_mocked or httpx.AsyncClient is not _REAL_ASYNC_CLIENT or local_intent_status().get("ready"):
        llm_res = await _call_local_intent_llm(text, frozen_ctx=frozen_ctx)
    elif _cloud_ok_now() and not has_partial_trade:
        t_kinds: set[str] = set()
        if any(w in norm for w in ("买", "卖", "平仓", "清仓", "全平", "做多", "做空", "开仓")):
            t_kinds.add("order_create")
        if _ORDER_ACTION_CUE_RE.search(text):
            t_kinds.add("order_action")
        if any(w in text for w in ("自选", "关注")):
            t_kinds.add("watchlist_action")
        llm_res = await call_fast_cloud_intent_router(
            text, engine=engine, frozen_ctx=frozen_ctx, candidates=[],
            provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only, allowed_trade_kinds=frozenset(t_kinds),
        )
        if llm_res.get("security_block"):
            return {"ok": False, "tier": "safety", "status": "rejected", "safety_block": True, "utterance": text, "message": str(llm_res.get("error") or "模型输出越权，已安全拦截")}
    if not llm_res.get("ok"):
        if t0_probe_cand is not None:
            p_kind, p_slots, p_imp = t0_probe_cand
            p_miss = compute_missing_slots(p_kind, p_slots)
            if p_miss:
                draft = probe_store.create(
                    actor=actor,
                    intent_kind=p_kind,
                    slots=p_slots,
                    missing_slots=p_miss,
                    utterance=text,
                    frozen_symbol=frozen_symbol,
                    symbol_was_implicit=p_imp,
                )
                return _make_clarify_resp(draft, tier="tier0", utterance=text, reply=format_clarify_prompt(p_kind, p_slots, p_miss))
        if llm_res.get("offline") and _esc_ok_now() and not has_partial_trade:
            return {"ok": True, "tier": "tier2", "status": "escalate_cloud", "utterance": text, "message": "已转入 AI 副驾解析"}
        # Tier-1 本地模型未启动/故障：若 Tier-0 已给出了清晰的缺字段说明，返回该提示；绝不把含交易音频失败静默升云
        fallback_msg = parsed.get("message") if has_partial_trade else ""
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
        if _esc_ok_now() and not has_partial_trade:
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
            if interactive_probe:
                draft = probe_store.create(
                    actor=actor,
                    intent_kind="open_ticket",
                    slots={k: slots.get(k) for k in ("side", "qty", "limit_price") if slots.get(k)},
                    missing_slots=["symbol"],
                    utterance=text,
                    frozen_symbol=frozen_symbol,
                )
                return _make_clarify_resp(draft, tier="tier1", utterance=text, reply=format_clarify_prompt("open_ticket", draft.slots, ["symbol"]))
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
        allow_emp_sym_act = bool(interactive_probe and not str(slots.get("symbol") or "").strip())
        trace_err = _trace_slots_or_error(
            text, slots, names=names, frozen_symbol=frozen_symbol, allow_empty_symbol=allow_emp_sym_act
        )
        if trace_err:
            return {"ok": False, "tier": "safety", "status": "rejected", "utterance": text, "message": trace_err}
        raw_act = {
            "op": str(slots.get("op") or "").strip().lower(),
            "ib_order_id": slots.get("ib_order_id"),
            "symbol": str(slots.get("symbol") or "").strip().upper(),
            "new_limit_price": slots.get("new_limit_price"),
            "note": text[:120],
        }
        if interactive_probe:
            act_miss = compute_missing_slots("order_action", raw_act)
            if act_miss:
                draft = probe_store.create(
                    actor=actor,
                    intent_kind="order_action",
                    slots=raw_act,
                    missing_slots=act_miss,
                    utterance=text,
                    frozen_symbol=frozen_symbol,
                    symbol_was_implicit=bool(frozen_symbol and raw_act.get("symbol") == frozen_symbol and not _explicit_symbols_in_text(text, names)),
                )
                return _make_clarify_resp(draft, tier="tier1", utterance=text, reply=format_clarify_prompt("order_action", raw_act, act_miss))
        return _handle_action_preview(engine, raw_act, ai_run_id=eff_run_id, utterance=text)

    if kind == "range_query":
        if slots.get("low_price") and slots.get("high_price"):
            allow_emp_sym_rq = bool(interactive_probe and not str(slots.get("symbol") or "").strip())
            trace_err = _trace_slots_or_error(
                text,
                {"symbol": slots.get("symbol"), "low_price": slots.get("low_price"), "high_price": slots.get("high_price")},
                names=names,
                frozen_symbol=frozen_symbol,
                allow_empty_symbol=allow_emp_sym_rq,
            )
            if trace_err:
                return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": trace_err}
            if allow_emp_sym_rq:
                rq_s = {"low_price": float(slots["low_price"]), "high_price": float(slots["high_price"])}
                draft = probe_store.create(actor=actor, intent_kind="range_query", slots=rq_s, missing_slots=["symbol"], utterance=text, frozen_symbol=frozen_symbol)
                return _make_clarify_resp(draft, tier="tier1", utterance=text, reply=format_clarify_prompt("range_query", rq_s, ["symbol"]))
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
        if interactive_probe:
            rq_s = {"symbol": str(slots.get("symbol") or frozen_symbol or "").strip().upper()}
            rq_miss = compute_missing_slots("range_query", rq_s)
            if rq_miss:
                draft = probe_store.create(actor=actor, intent_kind="range_query", slots=rq_s, missing_slots=rq_miss, utterance=text, frozen_symbol=frozen_symbol)
                return _make_clarify_resp(draft, tier="tier1", utterance=text, reply=format_clarify_prompt("range_query", rq_s, rq_miss))
        return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": "未完整识别区间高低点价格"}

    # kind == "order_create": F4 严格区分空标的与冲突标的，始终对全部数字槽位做原话溯源
    use_bbo = bool(slots.get("use_realtime_bbo")) or bool(_HAS_REALTIME_NOW_PX_RE.search(norm))
    trace_err = _trace_slots_or_error(
        text,
        slots,
        names=names,
        frozen_symbol=frozen_symbol,
        allow_bbo_limit=use_bbo,
        allow_empty_symbol=bool(interactive_probe and not str(slots.get("symbol") or "").strip()),
        allow_empty_close_qty=bool(interactive_probe),
    )
    if trace_err:
        return {"ok": False, "tier": "tier1", "status": "rejected", "utterance": text, "message": trace_err}

    spoken_ext = any(k in norm for k in ("夜盘", "盘前", "盘后", "盘外", "全时段"))
    sec_eff = str(slots.get("sec_type") or "STK").strip().upper() or "STK"
    parsed_part = parsed.get("partial") if isinstance(parsed, dict) and isinstance(parsed.get("partial"), dict) else {}
    order_req: dict[str, Any] = {
        "symbol": str(slots.get("symbol") or "").strip().upper(),
        "sec_type": sec_eff,
        "side": str(slots.get("side") or "").strip().upper(),
        "intent": str(slots.get("intent") or "open").strip().lower() or "open",
        "qty": slots.get("qty"),
        "order_type": str(slots.get("order_type") or "LMT").strip().upper() or "LMT",
        "limit_price": None if use_bbo and slots.get("limit_price") in (None, "", 0) else slots.get("limit_price"),
        "price_mode": "natural" if use_bbo and slots.get("limit_price") in (None, "", 0) else "",
        "use_realtime_bbo": bool(use_bbo),
        "close_all": bool(str(slots.get("intent") or "").strip().lower() == "close" and _CLOSE_ALL_RE.search(text)),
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
    if isinstance(parsed_part.get("conditions"), list) and parsed_part["conditions"]:
        order_req["conditions"] = list(parsed_part["conditions"])
    if isinstance(parsed_part.get("underlying_trigger"), dict):
        order_req["underlying_trigger"] = dict(parsed_part["underlying_trigger"])
    if interactive_probe:
        t1_miss = compute_missing_slots("order_create", order_req)
        if t1_miss:
            draft = probe_store.create(
                actor=actor,
                intent_kind="order_create",
                slots=order_req,
                missing_slots=t1_miss,
                utterance=text,
                frozen_symbol=frozen_symbol,
                symbol_was_implicit=bool(frozen_symbol and order_req.get("symbol") == frozen_symbol and not _explicit_symbols_in_text(text, names)),
            )
            return _make_clarify_resp(draft, tier="tier1", utterance=text, reply=format_clarify_prompt("order_create", order_req, t1_miss))
    prev_out, action_ev = build_ai_order_preview(engine, order_req, run_id=eff_run_id, require_realtime_bbo=use_bbo)
    if not prev_out.get("ok"):
        err_txt = str(prev_out.get("error") or "无法生成下单预览")
        if interactive_probe and use_bbo and order_req.get("limit_price") in (None, "", 0) and any(k in err_txt for k in ("非实时", "L1", "盘口", "买一", "卖一")):
            order_req["use_realtime_bbo"] = False
            order_req["price_mode"] = ""
            order_req["limit_price"] = None
            b_miss = compute_missing_slots("order_create", order_req)
            if b_miss:
                draft = probe_store.create(
                    actor=actor,
                    intent_kind="order_create",
                    slots=order_req,
                    missing_slots=b_miss,
                    utterance=text,
                    frozen_symbol=frozen_symbol,
                    symbol_was_implicit=bool(frozen_symbol and order_req.get("symbol") == frozen_symbol and not _explicit_symbols_in_text(text, names)),
                )
                return _make_clarify_resp(draft, tier="tier1", utterance=text, reply="当前暂无实时 L1 盘口，无法按现价转换，请直接报出具体限价金额。")
        return {
            "ok": False,
            "tier": "tier1",
            "status": "rejected",
            "utterance": text,
            "message": err_txt,
        }
    return _pack_order_preview_resp(prev_out, action_ev, tier="tier1", utterance=text)
