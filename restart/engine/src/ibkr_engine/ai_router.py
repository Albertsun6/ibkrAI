"""AI 副驾确定性本地优先智能路由器（ADR-0022：按业务域动态裁剪 4–9 个受控工具防小模型幻觉，深度投研与多模态锁定云端）。"""

from __future__ import annotations

import re
from typing import Any

# Auto 模式下本地模型物理允许的日常受控工具全集（26 项：16 只读 + 2 纯视图导航/操控 + 8 确认弹窗/确认卡写工具）。
# 低频高敏系统开关 engine_control 排除在 Auto 本地白名单外；所有本地写工具在网关层 100% 强制走 OrderModal 或冻结 confirm_card。
AUTO_LOCAL_ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "account_overview",
        "open_orders",
        "picks_and_watchlist",
        "picks_screener_rank",
        "stock_decision_board",
        "option_chain_lookup",
        "option_range_strategy",
        "market_news",
        "risk_and_alarms",
        "order_history_trace",
        "pnl_and_pairings",
        "ops_and_daily_reports",
        "trades_and_time_analytics",
        "bookkeeping_and_subbook",
        "order_budget_estimate",
        "system_health_and_pacing",
        "ui_navigate",
        "ui_control",
        "prepare_order_preview",
        "prepare_order_action_preview",
        "manage_watchlist",
        "manage_bookkeeping",
        "manage_op_report",
        "manage_lot_pairing",
        "manage_draft",
        "manage_notices_and_sync",
    }
)

_MAX_LOCAL_PROMPT_LEN = 160
MAX_LOCAL_TOOLS_PER_TURN = 9

# 按业务域划分的受控工具桶（单轮动态裁剪至 4–9 个，防止本地 4B/14B 模型多工具参数幻觉）
DOMAIN_TOOL_BUCKETS: dict[str, tuple[str, ...]] = {
    "stock_picks_news": (
        "stock_decision_board",
        "picks_screener_rank",
        "picks_and_watchlist",
        "manage_watchlist",
        "market_news",
        "ui_navigate",
        "ui_control",
    ),
    "options_budget": (
        "option_chain_lookup",
        "option_range_strategy",
        "order_budget_estimate",
        "prepare_order_preview",
        "stock_decision_board",
        "ui_navigate",
        "ui_control",
    ),
    "orders_trade": (
        "open_orders",
        "order_history_trace",
        "order_budget_estimate",
        "prepare_order_preview",
        "prepare_order_action_preview",
        "manage_draft",
        "ui_navigate",
        "ui_control",
    ),
    "ledger_bookkeeping": (
        "trades_and_time_analytics",
        "bookkeeping_and_subbook",
        "manage_bookkeeping",
        "pnl_and_pairings",
        "manage_lot_pairing",
        "ops_and_daily_reports",
        "manage_op_report",
        "ui_navigate",
        "ui_control",
    ),
    "account_risk_system": (
        "account_overview",
        "risk_and_alarms",
        "system_health_and_pacing",
        "manage_notices_and_sync",
        "open_orders",
        "ui_navigate",
        "ui_control",
    ),
}

# 主观深度投研 / 咨询推理 / 开放式分析关键词（命中即强制路由云端并锁定 pinned_cloud=True）
_CLOUD_REASONING_CN_KEYWORDS: tuple[str, ...] = (
    "深度分析",
    "分析",
    "建议",
    "为什么",
    "怎么看",
    "能不能买",
    "能不能卖",
    "值得买",
    "要不要",
    "策略建议",
    "复盘总结",
    "回测",
    "宏观",
    "估值逻辑",
    "研报",
    "长文",
    "对比",
    "预测",
    "研判",
    "怎么操作",
    "帮我制定",
    "暂停策略",
    "恢复策略",
    "暂停引擎",
    "恢复引擎",
)
_CLOUD_REASONING_EN_RE = re.compile(
    r"(?<![a-zA-Z])(?:why|should\s+i|recommend|advise|backtest|macro|valuation|compare|thesis|strategy\s+advice)(?![a-zA-Z])",
    re.IGNORECASE,
)

# 明确属于确定性工具查询而非主观长文分析的短语白名单（用于豁免如“最佳时间分析”“技术面看板”）
_DETERMINISTIC_ANALYSIS_PHRASES: tuple[str, ...] = (
    "最佳时间分析",
    "最佳交易时间",
    "技术面看板",
    "技术面评分",
    "决策看板",
    "区间测算",
    "高低点选权",
    "选权测算",
)

# 多动作复合串联连接词（仅当串联 >= 2 个不同写/交易动词时升云端）
_COMPOUND_RE = re.compile(r"然后|顺便|顺手|接着|并且|同时|另外|以及|先.+再")
_WRITE_ACTION_RE = re.compile(r"买|卖|下单|平仓|清仓|撤单|撤销|改单|改价|加入自选|移出自选|清空自选|记账|删除|归属|同步|配对")
_CLAUSE_SPLIT_RE = re.compile(r"[，,;；。！？!?]+")

# 业务域关键词匹配表
_DOMAIN_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "options_budget",
        re.compile(
            r"期权|行权|到期日|高低点|选权|选优|看涨|看跌|认购|认沽|波动率|保证金|购买力|最多能买|最多可买|最多可卖|估算|成本|佣金|"
            r"(?<![a-zA-Z])(?:call|calls|put|puts|opt|option|options|iv|delta|gamma|theta|strike|expiry|dte|whatif|budget)(?![a-zA-Z])|"
            r"(?<!\d)\d+(?:\.\d+)?\s*[CPcp](?![a-zA-Z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "orders_trade",
        re.compile(
            r"买|卖|下单|挂单|委托|撤单|撤销|改单|改价|平仓|清仓|全平|开仓|建仓|止盈|止损|括号单|条件单|草稿|预览|轨迹|归档|"
            r"(?<![a-zA-Z])(?:buy|sell|lmt|limit|stop|oca|bracket|order|orders|cancel|amend)(?![a-zA-Z])",
            re.IGNORECASE,
        ),
    ),
    (
        "ledger_bookkeeping",
        re.compile(
            r"记账|分账|子账本|合作|结算|分红|费用|交易历史|历史成交|最佳时间|盈亏|收益|归因|配对|操作报告|日报|账本|成交记录|复盘|"
            r"(?<![a-zA-Z])(?:pnl|twr|fifo|bookkeeping|subbook|trades|ledger)(?![a-zA-Z])",
            re.IGNORECASE,
        ),
    ),
    (
        "stock_picks_news",
        re.compile(
            r"自选|关注|选股|高波|排行|榜单|底池|百亿|筛选|新闻|资讯|快讯|催化|现价|报价|股价|技术面|布林|支撑|阻力|看板|个股|档案|"
            r"(?<![a-zA-Z])(?:adr|atr|rsi|macd|rvol|boll|sec|news|picks|screener|watchlist)(?![a-zA-Z])",
            re.IGNORECASE,
        ),
    ),
    (
        "account_risk_system",
        re.compile(
            r"持仓|账户|净值|余额|安全垫|缓冲|风控|告警|预警|提醒|已读|同步|行情线|配额|出站|节奏|健康|诊断|预设|状态|版本|打开|切到|切换|跳到|查看|看看|看下|查一下|"
            r"(?<![a-zA-Z])(?:positions|risk|alarms|pacing|status|health|presets|flex)(?![a-zA-Z])",
            re.IGNORECASE,
        ),
    ),
)

_LOCAL_NAV_VERBS: tuple[str, ...] = ("打开", "切到", "切换", "跳到", "查看", "看看", "看下", "查一下", "列出", "盘点", "查下", "汇总", "帮我")
_UI_CONTROL_CUE_RE = re.compile(
    r"主题|夜间|日间|深色|浅色|暖纸|灰蓝|浅绿|浅白|护眼|侧边栏|侧栏|左栏|右栏|检视坞|搜索框|排序|升序|降序|"
    r"列预设|列管理|多图|宫格|网格|列表视图|页签|简况|主图|副图|均线|布林|蜡烛|折线|面积图|对数|周期|分时|"
    r"只看\s*(?:call|put|看涨|看跌|认购|认沽)|平值居中|总账|明细账|弹窗提醒|语音播报|朗读新闻|导出\s*csv",
    re.IGNORECASE,
)


def _local_ready_model(local_status: dict[str, Any] | None) -> str:
    if not isinstance(local_status, dict) or local_status.get("ready") is not True:
        return ""
    models = local_status.get("models")
    if not isinstance(models, list) or not models:
        return ""
    return next((str(m).strip() for m in models if str(m or "").strip()), "")


def pick_cloud_provider(
    *,
    gemini_ready: bool = True,
    codex_ready: bool = True,
    preferred_cloud: str = "gemini-3-flash-preview",
) -> tuple[str, str] | tuple[None, None]:
    """按优先级挑选可用云端引擎：(provider_id, target) 或 (None, None)。"""
    pref = str(preferred_cloud or "gemini-3-flash-preview").strip().lower()
    if pref == "codex" and codex_ready:
        return ("codex", "codex")
    if gemini_ready:
        model = pref if pref.startswith("gemini") else "gemini-3-flash-preview"
        return (model, "gemini")
    if codex_ready:
        return ("codex", "codex")
    return (None, None)


def _has_cloud_only_trigger(clean: str) -> str | None:
    if len(clean) > _MAX_LOCAL_PROMPT_LEN:
        return "prompt_too_long"
    # 先剥离确定性工具固定短语（如“最佳时间分析”），再检查主观推理词
    stripped = clean
    for phrase in _DETERMINISTIC_ANALYSIS_PHRASES:
        stripped = stripped.replace(phrase, "")
    if any(kw in stripped for kw in _CLOUD_REASONING_CN_KEYWORDS):
        return "cloud_only_trigger"
    if _CLOUD_REASONING_EN_RE.search(stripped):
        return "cloud_only_trigger"
    # 串联多动作：如果包含连接词或 >=3 个子句，且涉及 >=2 个写/交易动作，升级云端
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(clean) if c.strip()]
    write_hits = _WRITE_ACTION_RE.findall(clean)
    if _COMPOUND_RE.search(clean) and (len(write_hits) >= 2 or len(clauses) >= 2):
        return "cloud_only_trigger"
    if len(clauses) >= 3:
        return "cloud_only_trigger"
    return None


def select_local_tools_for_prompt(prompt: str) -> list[str]:
    """按业务域动态裁剪本地受控工具列表（严格 <= MAX_LOCAL_TOOLS_PER_TURN = 9 个，防小模型幻觉）。"""
    from ibkr_engine.ai_ui_catalog import is_ui_control_enabled

    clean = (prompt or "").strip()
    if not clean:
        return []
    ui_on = is_ui_control_enabled()
    has_ui_cue = bool(ui_on and _UI_CONTROL_CUE_RE.search(clean))
    matched_domains: list[str] = []
    for dom, pat in _DOMAIN_CUES:
        if pat.search(clean):
            matched_domains.append(dom)
    if not matched_domains:
        if has_ui_cue or any(v in clean for v in _LOCAL_NAV_VERBS):
            base = [t for t in DOMAIN_TOOL_BUCKETS["account_risk_system"] if ui_on or t != "ui_control"]
            return sorted(base)
        return []

    # 优先取前 1–2 个高相关域并集，超过 MAX_LOCAL_TOOLS_PER_TURN 时按首域裁剪保精简
    ordered: list[str] = []
    for dom in matched_domains[:2]:
        for t in DOMAIN_TOOL_BUCKETS[dom]:
            if not ui_on and t == "ui_control":
                continue
            if t in AUTO_LOCAL_ALLOWED_TOOLS and t not in ordered:
                ordered.append(t)
    if len(ordered) > MAX_LOCAL_TOOLS_PER_TURN:
        # 首域工具全保 + 补齐至上限；命中界面操控触发词时置顶保留 ui_control
        primary = [
            t
            for t in DOMAIN_TOOL_BUCKETS[matched_domains[0]]
            if t in AUTO_LOCAL_ALLOWED_TOOLS and (ui_on or t != "ui_control")
        ]
        if has_ui_cue and "ui_control" not in primary:
            primary = (primary[: MAX_LOCAL_TOOLS_PER_TURN - 1]) + ["ui_control"]
        for t in ordered:
            if t not in primary and len(primary) < MAX_LOCAL_TOOLS_PER_TURN:
                primary.append(t)
        ordered = primary[:MAX_LOCAL_TOOLS_PER_TURN]
    elif has_ui_cue and "ui_control" not in ordered and len(ordered) < MAX_LOCAL_TOOLS_PER_TURN:
        ordered.append("ui_control")
    return sorted(ordered)


def route_ai_provider(
    prompt: str,
    *,
    context: dict | None = None,
    local_status: dict | None = None,
    gemini_ready: bool = True,
    codex_ready: bool = True,
    pinned_cloud: bool = False,
    preferred_cloud: str = "gemini-3-flash-preview",
) -> dict[str, Any]:
    """确定性本地优先路由：日常查数/切页/自选/记账/期权试算/下单改撤预览走本地按域裁剪，深度投研与多模态锁定云端。"""
    del context
    clean = (prompt or "").strip()
    if not clean:
        return {"ok": False, "error": "指令不能为空"}

    local_model = _local_ready_model(local_status)
    cloud_provider, cloud_target = pick_cloud_provider(
        gemini_ready=gemini_ready,
        codex_ready=codex_ready,
        preferred_cloud=preferred_cloud,
    )

    if pinned_cloud:
        if cloud_provider and cloud_target:
            return {
                "ok": True,
                "provider": cloud_provider,
                "target": cloud_target,
                "reason": "pinned_cloud_thread",
                "pinned_cloud": True,
                "allowed_tools": None,
            }
        if not local_model:
            return {"ok": False, "error": "本地模型未就绪且未配置可用云端引擎 (Gemini / Codex)"}
        return {
            "ok": False,
            "error": "当前会话已锁定云端上下文，但未配置可用云端引擎 (Gemini / Codex)",
        }

    trigger_reason = _has_cloud_only_trigger(clean)
    if trigger_reason is not None:
        if cloud_provider and cloud_target:
            return {
                "ok": True,
                "provider": cloud_provider,
                "target": cloud_target,
                "reason": trigger_reason,
                "pinned_cloud": True,
                "allowed_tools": None,
            }
        if not local_model:
            return {"ok": False, "error": "本地模型未就绪且未配置可用云端引擎 (Gemini / Codex)"}
        return {
            "ok": False,
            "error": "未配置可用云端引擎 (Gemini / Codex)，当前深度分析/复杂指令无法交由 Auto 本地模式处理",
        }

    domain_tools = select_local_tools_for_prompt(clean)
    if domain_tools:
        if local_model:
            prov_id = "local-llm" if local_model == "local-model" else f"local:{local_model}"
            return {
                "ok": True,
                "provider": prov_id,
                "target": "local",
                "reason": "local_domain_tools",
                "pinned_cloud": False,
                "allowed_tools": domain_tools,
            }
        if cloud_provider and cloud_target:
            return {
                "ok": True,
                "provider": cloud_provider,
                "target": cloud_target,
                "reason": "local_offline_fallback_cloud",
                "pinned_cloud": True,
                "allowed_tools": None,
            }
        return {"ok": False, "error": "本地模型未就绪且未配置可用云端引擎 (Gemini / Codex)"}

    # 未命中任何明确业务域的开放式短句（如“帮我弄一下”“这个行吗”）走云端防误判
    if cloud_provider and cloud_target:
        return {
            "ok": True,
            "provider": cloud_provider,
            "target": cloud_target,
            "reason": "cloud_default_complex",
            "pinned_cloud": True,
            "allowed_tools": None,
        }
    if not local_model:
        return {"ok": False, "error": "本地模型未就绪且未配置可用云端引擎 (Gemini / Codex)"}
    return {
        "ok": False,
        "error": "未配置可用云端引擎 (Gemini / Codex)，无法将开放式非标准指令交由 Auto 本地模式处理",
    }
