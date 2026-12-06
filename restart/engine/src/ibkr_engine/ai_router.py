"""AI 副驾确定性本地/云端智能路由器（只读+导航走本地，交易/期权/分析/多意图严格锁定云端）。"""

from __future__ import annotations

import re
from typing import Any

# Auto 模式下本地模型物理允许的最小工具集（对应 mcp_readonly.TOOLS 中的纯只读 + 纯页面导航）：
# 严格排除 prepare_order_preview / manage_draft / manage_watchlist / manage_op_report /
# manage_lot_pairing / manage_notices_and_sync / engine_control / option_chain_lookup /
# option_range_strategy / pnl_and_pairings / ops_and_daily_reports。
AUTO_LOCAL_ALLOWED_TOOLS: frozenset[str] = frozenset(
    {
        "account_overview",
        "open_orders",
        "picks_and_watchlist",
        "market_news",
        "stock_decision_board",
        "ui_navigate",
    }
)

_MAX_LOCAL_PROMPT_LEN = 60

# 硬云端关键词（中文；“挂单”单独结合纯读/导航语义判定，以免误伤“查看当前挂单”同时拦截“帮我挂单”）
_CLOUD_CN_KEYWORDS: tuple[str, ...] = (
    "买",
    "卖",
    "下单",
    "撤单",
    "改单",
    "改价",
    "平仓",
    "开仓",
    "建仓",
    "止盈",
    "止损",
    "滚",
    "展期",
    "期权",
    "行权",
    "指派",
    "备兑",
    "价差",
    "高低点",
    "选权",
    "选优",
    "预览",
    "草稿",
    "配对",
    "归因",
    "报告",
    "盈亏",
    "策略",
    "分析",
    "建议",
    "复盘",
    "回测",
    "对比",
    "为什么",
    "怎么看",
    "风险",
    "保证金",
    "试算",
    "条件单",
    "括号单",
)

# 英文交易/期权/分析关键词（用 ASCII 字母边界，兼容中文紧贴如 "查delta" / "140call" 且避免误匹配 "output"/"five"）
_CLOUD_EN_RE = re.compile(
    r"(?<![a-zA-Z])(?:"
    r"oca|calls?|puts?|options?|opt|delta|iv|gamma|theta|"
    r"strikes?|expir(?:y|ies)|brackets?|stops?|limits?|"
    r"buys?|sells?|orders?|amends?|cancels?|rolls?|spreads?|covered"
    r")(?![a-zA-Z])",
    re.IGNORECASE,
)

# 期权合约描述模式：Sep18'26 / 10.5 PUT / 20261207 350C / 140C
_OPT_MON_RE = re.compile(
    r"(?<![a-zA-Z])(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*\d{1,2}\s*['’]\s*\d{2,4}(?![0-9])",
    re.IGNORECASE,
)
_OPT_DATE_STRIKE_RE = re.compile(r"(?<!\d)20\d{6}\s+\d+(?:\.\d+)?\s*[CPcp](?![a-zA-Z0-9])")
_OPT_STRIKE_CP_RE = re.compile(r"(?<![a-zA-Z0-9.])\d+(?:\.\d+)?\s*(?:[CP]|CALL|PUT)(?![a-zA-Z0-9])", re.IGNORECASE)

# 复合多意图连接词或连动句式
_COMPOUND_RE = re.compile(
    r"然后|顺便|顺手|接着|并且|同时|另外|以及|先.+再|再(?:打开|切|跳|查|看|买|卖|下|挂|撤|改|平|开|建|算|问|帮)"
)
_CLAUSE_SPLIT_RE = re.compile(r"[，,;；。！？!?]+")

# 显式简单只读/导航意图词
_LOCAL_READ_NAV_VERBS: tuple[str, ...] = (
    "打开",
    "切到",
    "切换",
    "跳到",
    "查看",
    "看看",
    "看下",
    "查一下",
)
_LOCAL_READ_NOUNS: tuple[str, ...] = (
    "持仓",
    "余额",
    "净值",
    "挂单",
    "成交",
    "自选",
    "关注",
    "新闻",
    "消息",
    "状态",
    "现价",
    "报价",
    "多少",
)
_LOCAL_ELIGIBLE_TOKENS: tuple[str, ...] = _LOCAL_READ_NAV_VERBS + _LOCAL_READ_NOUNS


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


def _is_pure_open_orders_read(clean: str) -> bool:
    """仅当显式为简单读取/切页“挂单”（如“查看挂单”“打开挂单页”）且无数字/下单动词时放行本地。"""
    if "挂单" not in clean:
        return False
    if re.search(r"\d", clean):
        return False
    if any(w in clean for w in ("帮我", "来一单", "想", "要", "准备", "打算")):
        return False
    return any(v in clean for v in _LOCAL_READ_NAV_VERBS)


def _has_cloud_only_trigger(clean: str) -> str | None:
    if len(clean) > _MAX_LOCAL_PROMPT_LEN:
        return "prompt_too_long"
    if any(kw in clean for kw in _CLOUD_CN_KEYWORDS):
        return "cloud_only_trigger"
    if "挂单" in clean and not _is_pure_open_orders_read(clean):
        return "cloud_only_trigger"
    if _CLOUD_EN_RE.search(clean):
        return "cloud_only_trigger"
    if _OPT_MON_RE.search(clean) or _OPT_DATE_STRIKE_RE.search(clean) or _OPT_STRIKE_CP_RE.search(clean):
        return "cloud_only_trigger"
    if _COMPOUND_RE.search(clean):
        return "cloud_only_trigger"
    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(clean) if c.strip()]
    if len(clauses) >= 2:
        return "cloud_only_trigger"
    return None


def _is_local_eligible(clean: str) -> bool:
    if not clean or len(clean) > _MAX_LOCAL_PROMPT_LEN:
        return False
    return any(tok in clean for tok in _LOCAL_ELIGIBLE_TOKENS)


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
    """确定性路由：短只读/导航且本地就绪且未锁定云端时走 local，否则走云端并锁定会话。"""
    del context  # 保留参数位以便后续按上下文扩展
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
            "error": "未配置可用云端引擎 (Gemini / Codex)，当前交易/分析指令无法交由 Auto 本地只读模式处理",
        }

    if _is_local_eligible(clean):
        if local_model:
            prov_id = "local-llm" if local_model == "local-model" else f"local:{local_model}"
            return {
                "ok": True,
                "provider": prov_id,
                "target": "local",
                "reason": "local_fast_read_nav",
                "pinned_cloud": False,
                "allowed_tools": sorted(AUTO_LOCAL_ALLOWED_TOOLS),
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

    # 未命中显式简单只读/导航意图的短句（如“帮我弄一下”“这个行吗”）统一路由云端防误判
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
        "error": "未配置可用云端引擎 (Gemini / Codex)，无法将非标准只读指令交由 Auto 本地模式处理",
    }
