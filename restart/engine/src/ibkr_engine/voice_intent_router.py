"""注册表驱动两级极速意图路由（Tier-0.5 纯本地语义/槽位召回 + Tier-1 灰区极轻云端结构化路由，ADR-0031）。

安全红线（fail-closed）：
1. 物理隔离任何发单模块：绝不导入 ibkr_engine.trading.*，绝不调用发单或全撤接口。
2. 原话敏感词（否定/疑问/选择/市价）绝不被口语去噪剥离；所有安全拦截必须先于本模块在原始原话完成。
3. 纯本地与副作用门禁：export / tts_network 动作禁止纯模糊相似度直通，read_only 禁止任何副作用/写意图；
   云端极轻路由请求前必须通过统一 `is_cloud_route_authorized` 门禁。
4. 服务端冻结候选集合强校验：模型输出不得越权升级为冻结候选集之外的写意图、工具或 action_id。
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from dataclasses import dataclass
from typing import Any

import httpx

from ibkr_engine.ai_prompt_catalog import AI_PROMPT_CATALOG
from ibkr_engine.ai_ui_catalog import (
    UI_CONTROL_CATALOG,
    _PAGE_TO_SCOPE,
    is_ui_control_enabled,
)
from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, TOOLS
from ibkr_engine.voice_order.normalize import normalize_spoken_text
from ibkr_engine.voice_order.parser import _COMMON_ZH

DEFAULT_FAST_ROUTER_MODEL = "gemini-3.5-flash-lite"
TIER0_5_HIGH_SCORE = 0.72
TIER0_5_MIN_MARGIN = 0.12
TIER0_5_GRAY_FLOOR = 0.35

_FAST_CLIENT_LOCK = threading.Lock()
_FAST_ASYNC_CLIENTS: dict[str, httpx.AsyncClient] = {}
_INDEX_LOCK = threading.Lock()
_CACHED_ENTRIES: tuple["_RegistryEntry", ...] | None = None

# 18082 原有严格契约 Schema（保持 100% 兼容）
INTENT_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "ibkr_voice_fixed_intent",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "intent_kind", "symbol", "sec_type", "side", "intent", "qty", "order_type",
                "limit_price", "use_realtime_bbo", "stop_price", "take_profit_price",
                "stop_loss_price", "stop_loss_limit", "expiry", "strike", "right",
                "ib_order_id", "op", "new_limit_price", "low_price", "high_price",
                "query_tool", "page", "ui_action_id", "ui_params_json", "watchlist_op", "reason",
            ],
            "properties": {
                "intent_kind": {
                    "type": "string",
                    "enum": [
                        "order_create", "order_action", "range_query", "open_ticket",
                        "readonly_query", "ui_navigate", "ui_control", "watchlist_action",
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
                        "", "account_overview", "open_orders", "picks_and_watchlist",
                        "picks_screener_rank", "stock_decision_board", "option_chain_lookup",
                        "market_news", "risk_and_alarms", "order_history_trace",
                        "pnl_and_pairings", "ops_and_daily_reports", "trades_and_time_analytics",
                        "bookkeeping_and_subbook", "order_budget_estimate", "system_health_and_pacing",
                    ],
                },
                "page": {"type": "string"},
                "ui_action_id": {"type": "string"},
                "ui_params_json": {"type": "string"},
                "watchlist_op": {"type": "string", "enum": ["", "add", "remove", "clear_all"]},
                "reason": {"type": "string"},
            },
        },
    },
}

# 去噪正则（绝不触碰否定词/疑问词/选择词/市价词）
_LEADING_FILLER_RE = re.compile(
    r"^(?:[嗯呃啊哦诶哈嘿嘛呀呢啦吧\s,，。.]+|"
    r"(?:那个啥?|这个|就是|然后|我想一下|我想想|让我想想|稍等(?:一下)?|等一下|等下|"
    r"麻烦(?:你)?|请(?:你)?|你?帮我|给我|我想(?:要)?|我要|想(?:下)?|下个单|来个单|帮个忙|劳驾|稍微|赶紧|现在|立刻|马上)\s*[,，\s]*)+",
)
_MID_HESITATION_RE = re.compile(
    r"[,，\s]+(?:嗯+|呃+|啊+|哦+|那个啥?|我想一下|我想想|让我想想|稍等(?:一下)?|等一下|等下)(?=[,，\s]+)"
)
_TRAILING_FILLER_RE = re.compile(r"[吧啊呀嘛呢哈咯啦哦额嗯\s。!！~～]+$")
_TRADE_INTRO_FILLER_RE = re.compile(r"(?:下个单|开个单|挂个单|来个单|搞个单|整个单)[,，\s]*")
_QUOTE_CLEAN_BLOCK_RE = re.compile(
    r"(?:不要|不用|别|不是|没有|没必要|别去|勿|吗|呢|能不能|行不行|可不可以|是不是|值得|为什么|怎么看|"
    r"分析|建议|策略|对比|比较|复盘|研判|评估|支撑|阻力|压力|预测|机会|风险|估值|财报|利好|利空|评级|目标价|"
    r"买|卖|下单|挂单|委托|撤|改|取消|删除|清空|平仓|开仓|建仓|止盈|止损|草稿|预览|配对|归因|滚|展期|期权|行权|指派|备兑|价差|"
    r"然后|顺便|顺手|接着|并且|同时|另外|以及|或者|还是|二选一|和|跟|再|[？?；;]|"
    r"(?<!\w)(?:not|no|never|don't|dont|buy|sell|call|put|option|cancel|amend|limit|stop|vs|and|then|why|how)(?!\w))",
    re.IGNORECASE,
)
_NAV_MULTI_OR_BLOCK_RE = re.compile(
    r"(?:不要|不用|别|不是|没有|没必要|别去|勿|吗|呢|能不能|行不行|可不可以|是不是|值得|怎么|怎样|如何|为什么|多少|"
    r"分析|建议|策略|对比|比较|复盘|研判|评估|支撑|阻力|压力|预测|机会|风险|估值|财报|利好|利空|评级|目标价|"
    r"买|卖|下单|撤单|撤销|撤|改单|改价|修改|调整|取消|删除|清空|平仓|开仓|建仓|止盈|止损|草稿|预览|配对|滚|展期|期权|行权|指派|备兑|价差|"
    r"然后|顺便|顺手|接着|并且|同时|另外|以及|或者|还是|二选一|和|跟|再|"
    r"(?<!\w)(?:not|no|never|don't|dont|buy|sell|call|put|option|cancel|amend|limit|stop|vs|and|then|why|how)(?!\w))",
    re.IGNORECASE,
)
_NAV_SYNONYM_VERB_RE = re.compile(r"^(?:看一下|看一眼|瞅一眼|瞅瞅|瞧瞧|瞧一眼|翻到|切去|转到|帮我翻到|调出来)\s*")
_NAV_TAIL_NOISE_RE = re.compile(
    r"\s*(?:那只票|这只票|那支票|这支票|那个票|这个票|那张图|这张图|看看走势|看下行情|看看行情|看下走势|看一下走势|看一下行情|看看图|看下图|看一下|看一眼|瞅一眼)$"
)

# 深度投研 / 主观问答拦截词（严禁 Tier-0.5 纯本地误截胡）
_DEEP_ANALYSIS_RE = re.compile(
    r"分析|估值逻辑|财报毛利|毛利率|为什么|怎么看|值不值得|能不能买|能不能卖|建议怎么|"
    r"对比|比较|研判|评估|预测|推荐|解读|赛道|前景|适合|总结|解释|什么意思|怎么回事|利好|利空|评级|目标价|复盘"
)
_NEG_OR_QUES_RE = re.compile(
    r"(?:不要|别|不用|不是|没有|勿|算了|放弃|或者|还是|要么|二选一|顺便|然后|并且|以及|再|"
    r"吗|呢|行不行|可不可以|能不能|是不是|对不对|如何|怎样|[?？])"
)
_UI_DEICTIC_RE = re.compile(r"(?:这只|这支|当前(?:这只|这支|标的|股票)?|这个股|该股|此股|手头这只)")

# 高影响副作用动作显式动作词门禁（Codex P1-4 / F6 / F10）
_EXPLICIT_EXPORT_RE = re.compile(r"导出|下载\s*csv|保存\s*csv", re.I)
_EXPLICIT_TTS_NEWS_RE = re.compile(r"播报|朗读|念出来|读出来|自动读")
_EXPLICIT_NEWS_POPUP_RE = re.compile(r"(?:突发)?新闻弹窗|弹窗提醒")

# 口语改撤单（F3 必须显式动词+严格句尾锚定；F4 保留方向/类型限定词交服务端复核）
_SYM_CANCEL_RE = re.compile(
    r"^(?:把|将)?\s*(?:刚才|刚刚|当前|目前|现在|那笔|这笔|那个|这个|我的|\s)*"
    r"(\$?[A-Za-z][A-Za-z0-9.]{0,9}|[\u4e00-\u9fff]{2,8}?)"
    r"(?:的)?(?:刚才|刚刚|当前|目前|现在|那笔|这笔|那个|这个|那张|这张|全部|买|卖|限价|止损|止盈|条件|\s)*"
    r"(?:挂单|委托|订单|单子|单)\s*(?:撤单|撤销|撤掉|撤了|取消掉|取消)[吧了啊呀\s。!！]*$"
)
_SYM_AMEND_RE = re.compile(
    r"^(?:把|将)?\s*(?:刚才|刚刚|当前|目前|现在|那笔|这笔|那个|这个|我的|\s)*"
    r"(\$?[A-Za-z][A-Za-z0-9.]{0,9}|[\u4e00-\u9fff]{2,8}?)"
    r"(?:的)?(?:刚才|刚刚|当前|目前|现在|那笔|这笔|那个|这个|那张|这张|买|卖|限价|止损|止盈|\s)*"
    r"(?:挂单|委托|订单|单子|单)\s*(?:改价|修改|改成|改为|改到|调到|调成|调为|改|调)\s*(?:到|为|成|限价|价格)?\s*([0-9]+(?:\.[0-9]+)?)[块元美元美金\s吧了啊呀。!！]*$"
)
_ORDER_QUAL_NUM_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")

_READONLY_TOOLS_BY_NAME: dict[str, dict[str, Any]] = {
    t["name"]: t for t in TOOLS if t.get("name") and t["name"] not in ACTION_TOOL_NAMES
}

_UI_EXTRA_SYNONYMS: dict[str, str] = {
    "global.set_theme": "主题 配色 皮肤 换色 画面 夜间 深色 暗黑 暖色 暖纸 护眼 浅色 亮色 日间 灰蓝 浅绿 豆沙",
    "global.set_layout": "侧边栏 侧栏 左栏 详情栏 检视坞 右栏 右边 搜索框 提醒 抽屉 AI面板 关掉 关闭 收起 隐藏 展开 打开 显示",
    "global.refresh_view": "刷新 重新加载 同步当前页",
    "global.focus_section": "状态卡片 归属管理 提示词 下单预设 版本卡片",
    "list.set_sort": "排序 排个序 排一下 升降序 盈亏 赚多少 亏多少 市值 涨跌 涨幅",
    "list.set_columns": "列预设 列管理 调整列 显示列",
    "list.set_view_mode": "多图 宫格 网格 看盘 表格 列表 视图 模式 切换",
    "list.set_filter": "筛选 过滤 清空筛选 正股 期权 分段 按标的 分组 平铺 逐笔 合并",
    "list.export_csv": "导出 CSV 下载表格",
    "stock.switch_tab": "页签 切换 图表 K线 期权链 今日 财务 财报 估值 档案 简况 概况",
    "chart.set_config": "主图 副图 指标 布林带 布林 BOLL 均线 MA EMA MACD RSI KDJ 成交量 VOL 蜡烛 折线 面积图 周期 分时 日线 周线 月线 简洁看盘 完整看盘",
    "options.set_filter": "期权链 期权 只看 看涨 看跌 认购 认沽 Call Put 双边 到期日 平值居中",
    "returns.set_view": "报告 盈亏 已实现 未实现 成交明细 最佳时间 归属 时间段",
    "bookkeeping.set_view": "记账 总账 明细账 分账 归属",
    "news.set_filter": "新闻 资讯 快讯 重大 突发 宏观 持仓 关注",
    "news.control_broadcast": "新闻播报 语音播报 朗读新闻 突发弹窗",
    "orders.set_view": "挂单 委托 历史归档 归档 活动挂单 成交 撤单 状态 来源",
    "returns.inspect_deep": "下钻 穿透 返回 入场基准 出场基准 报告子表",
    "bookkeeping.prefill_entry": "记一笔 录入弹窗 记账弹窗 费用 预填",
    "auto_trade.prefill": "自动交易 预测 高低点",
    "transfer.open": "导出 导入 备份 换电脑 搬家",
    "status.control_card": "更新日志 审计视图 工具调用 提示词筛选 拒单翻译",
}

_READONLY_EXTRA_SYNONYMS: dict[str, str] = {
    "trades_and_time_analytics": "最近一周 交易历史 最佳时间 时间段 时段 几点 最容易赚钱 赚钱 亏损 胜率 成交统计",
    "pnl_and_pairings": "盈亏报告 盈亏 收益 已实现 未实现 批次 配对 归因",
    "bookkeeping_and_subbook": "多人记账 记账 分账 子账本 费用 分红 结余",
    "risk_and_alarms": "风控 保证金 安全垫 缓冲 告警 报警 预警 风险提醒",
    "open_orders": "活动挂单 未成交 挂单 委托 草稿 待确认",
    "account_overview": "账户 净值 余额 持仓 总资产 购买力",
    "stock_decision_board": "技术面 决策看板 布林带 rsi 支撑 阻力 评分",
    "option_chain_lookup": "期权链 到期日 隐含波动率 平值 行权价 call put",
    "market_news": "新闻 资讯 催化剂 异动 快讯 消息",
    "order_history_trace": "委托轨迹 改撤记录 历史委托 成交轨迹",
    "picks_screener_rank": "选股 排行 榜单 高波 adr20 强势",
    "picks_and_watchlist": "自选 关注池 分组 股票列表",
    "ops_and_daily_reports": "日报 操作报告 复盘报告",
    "order_budget_estimate": "资金估算 成本 佣金 最多能买 最多可买 预算",
    "system_health_and_pacing": "系统健康 行情线 配额 出站节奏 预设",
}

_STOP_TOKENS = frozenset({"帮我", "请", "一下", "那个", "这个", "把", "将", "的", "了", "吧", "啊", "呢", "嘛", "给", "我"})


@dataclass(frozen=True)
class _RegistryEntry:
    kind: str  # "ui_control" | "readonly_query"
    target_id: str  # action_id or tool_name
    scope: str
    target_pages: tuple[str, ...]
    ui_side_effect: str | None
    title: str
    bag_text: str
    grams: frozenset[str]


def is_registry_match_enabled() -> bool:
    raw = str(os.environ.get("IBKR_VOICE_REGISTRY_MATCH", "1") or "1").strip().lower()
    return raw not in {"0", "false", "off", "no"}


def is_fast_router_enabled() -> bool:
    raw = str(os.environ.get("IBKR_VOICE_FAST_ROUTER", "1") or "1").strip().lower()
    return raw not in {"0", "false", "off", "no"}


def is_cloud_escalate_allowed(
    engine: Any,
    *,
    provider: str = "",
    allow_cloud_escalate: bool = False,
    read_only: bool = False,
) -> tuple[bool, str]:
    """策略级升云授权判定（不含 Gemini Key 可用性检查，用于 escalate_cloud 路由信号）。"""
    if read_only:
        return False, "追问只读窗口禁止云端路由外发"
    if allow_cloud_escalate is not True:
        return False, "当前调用未授权升云"
    prov = str(provider or "").strip().lower()
    if prov in {"local-fast", "local-llm", "local-unspecified"} or prov.startswith("local:"):
        return False, "当前为纯本地或未声明来源模式，禁止云端路由外发"
    if (os.environ.get("IBKR_VOICE_STREAM_FASTLANE") or "1").strip().lower() in {"0", "false", "no", "off"}:
        return False, "已通过环境变量关闭流式语音快车道"
    if (os.environ.get("IBKR_VOICE_CLOUD_STT") or "1").strip().lower() in {"0", "false", "no", "off"}:
        return False, "已通过环境变量关闭云端语音识别"
    from ibkr_engine.voice_wake import load_wake_config

    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    if (load_wake_config(data_dir) or {}).get("cloud_direct_audio", True) is False:
        return False, "已关闭云端原生语音直连，禁止外发"
    return True, ""


def is_cloud_route_authorized(
    engine: Any,
    *,
    provider: str = "",
    allow_cloud_escalate: bool = False,
    read_only: bool = False,
) -> tuple[bool, str]:
    """统一云端 Fast Router 与网络播报授权门禁（正确解包 is_cloud_voice_stream_allowed tuple）。"""
    ok_pol, deny_pol = is_cloud_escalate_allowed(
        engine, provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only
    )
    if not ok_pol:
        return False, deny_pol
    from ibkr_engine.voice_live_stt import is_cloud_voice_stream_allowed

    ok, reason = is_cloud_voice_stream_allowed(engine, provider=str(provider or "").strip().lower())
    return bool(ok), str(reason or "")


def _strip_hesitations(text: str) -> str:
    s = str(text or "")
    for _ in range(6):
        nxt = _MID_HESITATION_RE.sub(" ", s)
        if nxt == s:
            break
        s = nxt
    return re.sub(r"\s+", " ", s).strip()


def clean_colloquial_utterance(raw_text: str) -> str:
    """剥离口语填充词、连续句中犹豫插词、礼貌前缀及停顿逗号；严禁改动否定、疑问、选择与市价敏感词。"""
    s = str(raw_text or "").strip()
    if not s:
        return ""
    s = _strip_hesitations(s)
    prev = None
    while prev != s:
        prev = s
        s = _LEADING_FILLER_RE.sub("", s).strip()
        s = _TRADE_INTRO_FILLER_RE.sub("", s, count=1).strip() if not _NEG_OR_QUES_RE.search(s) else s
    s = _TRAILING_FILLER_RE.sub("", s).strip()
    return s


def clean_spoken_quote_query(raw_text: str) -> str:
    """自然查价专用口语去噪（保留「多少/价格/现在」等查价词，严禁改写否定/交易/分析/多动作句）。"""
    s = re.sub(r"\s+", " ", str(raw_text or "").strip())
    if not s or _QUOTE_CLEAN_BLOCK_RE.search(s):
        return s
    cleaned = _strip_hesitations(s)
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip()
    cleaned = _TRAILING_FILLER_RE.sub("", cleaned).strip()
    cleaned = re.sub(r"\s*[，,]\s*", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or s


def normalize_spoken_nav_query(raw_text: str) -> str:
    """语音导航专用口语去噪（绝不改写否定/疑问/交易/分析/多动作句，供 Tier-0 allow_natural_quote 复用）。"""
    s = re.sub(r"\s+", " ", str(raw_text or "").strip())
    if not s or _NAV_MULTI_OR_BLOCK_RE.search(s) or re.search(r"[？?；;]", s):
        return s
    cleaned = _strip_hesitations(s)
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = _LEADING_FILLER_RE.sub("", cleaned).strip()
    cleaned = _TRAILING_FILLER_RE.sub("", cleaned).strip()
    cleaned = re.sub(r"\s*[，,]\s*", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = _NAV_TAIL_NOISE_RE.sub("", cleaned).strip()
    cleaned = _TRAILING_FILLER_RE.sub("", cleaned).strip()
    cleaned = _NAV_SYNONYM_VERB_RE.sub("打开 ", cleaned).strip()
    return cleaned or s


def _char_bigrams(text: str) -> frozenset[str]:
    clean = re.sub(r"[\s,，。.!！?？;；:：、·/()（）\[\]{}'\"`]+", "", str(text or "").lower())
    if len(clean) < 2:
        return frozenset({clean}) if clean else frozenset()
    return frozenset(clean[i : i + 2] for i in range(len(clean) - 1))


def _build_registry_entries() -> tuple[_RegistryEntry, ...]:
    global _CACHED_ENTRIES
    with _INDEX_LOCK:
        if _CACHED_ENTRIES is not None:
            return _CACHED_ENTRIES
        prompt_examples: dict[str, list[str]] = {}
        for it in AI_PROMPT_CATALOG:
            if it.get("capability_type") == "tool":
                prompt_examples.setdefault(str(it["capability_id"]), []).append(str(it.get("template") or ""))

        entries: list[_RegistryEntry] = []
        for spec in UI_CONTROL_CATALOG:
            aid = str(spec["action_id"])
            syn = _UI_EXTRA_SYNONYMS.get(aid, "")
            bag = " ".join([aid.replace(".", " "), str(spec.get("doc_title") or ""), str(spec.get("narration_tpl") or ""), syn])
            entries.append(
                _RegistryEntry(
                    kind="ui_control",
                    target_id=aid,
                    scope=str(spec.get("scope") or "global"),
                    target_pages=tuple(spec.get("target_pages") or ("all",)),
                    ui_side_effect=spec.get("ui_side_effect"),
                    title=str(spec.get("doc_title") or aid),
                    bag_text=bag.lower(),
                    grams=_char_bigrams(bag),
                )
            )
        for tname, tdef in _READONLY_TOOLS_BY_NAME.items():
            ex = " ".join(prompt_examples.get(tname, []))
            syn_ro = _READONLY_EXTRA_SYNONYMS.get(tname, "")
            desc = str(tdef.get("description") or "")
            bag = " ".join([tname.replace("_", " "), desc[:120], ex, syn_ro])
            entries.append(
                _RegistryEntry(
                    kind="readonly_query",
                    target_id=tname,
                    scope="readonly",
                    target_pages=("all",),
                    ui_side_effect=None,
                    title=desc[:48] or tname,
                    bag_text=bag.lower(),
                    grams=_char_bigrams(bag),
                )
            )
        nav_bag = "ui navigate 切换页面 打开股票 个股详情 看看 翻到 切去 转到 持仓 挂单 选股 新闻 报告 记账 风控 状态 K线 走势"
        entries.append(
            _RegistryEntry(
                kind="ui_navigate",
                target_id="ui_navigate",
                scope="global",
                target_pages=("all",),
                ui_side_effect=None,
                title="切换页面或打开个股详情",
                bag_text=nav_bag.lower(),
                grams=_char_bigrams(nav_bag),
            )
        )
        _CACHED_ENTRIES = tuple(entries)
        return _CACHED_ENTRIES


def _normalize_page(context: dict[str, Any] | None) -> str:
    return str((context or {}).get("page") or "").strip().lower().lstrip("#").split("/")[0].split("?")[0]


def _resolve_explicit_symbol_in_ui(clean: str, company_names: dict[str, Any] | None = None) -> str:
    """识别纯视图指令中的显式股票名/代码（F9：覆盖常用中文名+316股名录，显式标的优先于页面上下文）。"""
    for zh, sym in _COMMON_ZH.items():
        if zh in clean and sym:
            return str(sym).upper()
    if company_names:
        for sym, entry in company_names.items():
            zh = str(getattr(entry, "zh", "") or "").strip()
            if zh and len(zh) >= 2 and zh in clean:
                return str(sym).upper()
    m_tk = re.search(r"(?<![A-Za-z0-9.])\$?([A-Z]{2,5}(?:\.[A-Z])?)(?![A-Za-z0-9])", clean)
    if m_tk:
        tok = m_tk.group(1).upper()
        if tok not in {"MA", "EMA", "BOLL", "MACD", "RSI", "KDJ", "VOL", "CALL", "PUT", "CSV", "AI", "ETF", "USD"}:
            return tok
    return ""


def _extract_deterministic_ui_params(clean: str, *, context: dict[str, Any] | None = None, company_names: dict[str, Any] | None = None) -> tuple[str, dict[str, Any], str, float] | None:
    """高置信度语义槽位直提：覆盖 22 项注册 ui_control 口语变体与当前页指代（F9/F10/F11/F12 强防冲突）。"""
    s = clean.lower()
    ctx = context or {}
    cur_page = _normalize_page(ctx)
    ctx_sym = str(ctx.get("symbol") or "").strip().upper()
    explicit_sym = _resolve_explicit_symbol_in_ui(clean, company_names=company_names)
    target_sym = explicit_sym or ctx_sym
    has_deictic = bool(_UI_DEICTIC_RE.search(clean))

    # 1) 主题切换（global.set_theme，F12 互斥冲突直接放弃直通）
    if any(k in s for k in ("主题", "配色", "画面", "界面", "皮肤", "换色", "模式")):
        theme_hits: list[tuple[str, str]] = []
        for cues, pal, label in (
            (("暖色", "暖纸", "护眼"), "warm", "暖纸护眼"),
            (("深色", "夜间", "暗黑"), "dark", "夜间深色"),
            (("灰蓝", "柔雾"), "slate", "柔雾灰蓝"),
            (("浅绿", "豆沙"), "sage", "豆沙浅绿"),
            (("浅白", "纯净", "亮色", "日间"), "classic", "纯净浅白"),
        ):
            if any(c in s for c in cues):
                theme_hits.append((pal, label))
        if len(theme_hits) == 1 and any(v in s for v in ("换", "切", "调", "开", "改", "设", "成", "要")):
            pal, label = theme_hits[0]
            return ("global.set_theme", {"palette": pal}, f"切换配色至{label}", 0.90)
        if len(theme_hits) > 1:
            return None

    # 2) 右侧详情栏 / 侧边栏布局（global.set_layout）
    if any(k in s for k in ("详情栏", "右侧栏", "右栏", "检视坞")):
        has_cl = any(v in s for v in ("关", "收起", "隐藏", "折"))
        has_op = any(v in s for v in ("开", "展开", "显示"))
        if has_cl and not has_op:
            return ("global.set_layout", {"target": "inspector", "mode": "close"}, "收起右侧检视坞", 0.90)
        if has_op and not has_cl:
            return ("global.set_layout", {"target": "inspector", "mode": "open"}, "展开右侧检视坞", 0.90)
    if any(k in s for k in ("侧边栏", "左侧栏", "导航栏", "左栏")):
        has_cl = any(v in s for v in ("关", "收起", "隐藏", "折叠"))
        has_op = any(v in s for v in ("开", "展开", "显示"))
        if has_cl and not has_op:
            return ("global.set_layout", {"target": "sidebar", "mode": "close"}, "收起侧边栏", 0.88)
        if has_op and not has_cl:
            return ("global.set_layout", {"target": "sidebar", "mode": "open"}, "展开侧边栏", 0.88)

    # 3) 列表/多图视图（list.set_view_mode）
    if any(k in s for k in ("多图", "宫格", "网格")) and not (any(k in s for k in ("表格", "列表")) and "视图" in s):
        if any(v in s for v in ("切", "换", "开", "改", "转", "看盘")):
            return ("list.set_view_mode", {"view_mode": "grid"}, "切换多图网格视图", 0.88)
    if any(k in s for k in ("表格", "列表")) and any(k in s for k in ("视图", "模式")) and any(v in s for v in ("切", "换", "回", "改")):
        return ("list.set_view_mode", {"view_mode": "table"}, "切换列表视图", 0.86)

    # 4) 列表排序（list.set_sort，F11 显式页面优先于当前页缺省）
    if any(k in s for k in ("排个序", "排序", "排一下", "排下", "排个名")):
        if "选股" in s:
            page = "picks"
        elif "关注" in s or "自选" in s:
            page = "follow"
        elif "持仓" in s:
            page = "positions"
        elif "筛选器" in s:
            page = "screener"
        else:
            page = cur_page if cur_page in {"positions", "picks", "follow", "screener"} else "positions"
        direction = "asc" if any(k in s for k in ("升序", "从小到大", "从低到高", "亏最多")) else "desc"
        sort_cols = [col for cues, col in ((("盈亏", "赚多少", "亏多少", "收益", "赚钱"), "pnl"), (("市值",), "mv"), (("涨跌", "涨幅", "跌幅"), "pct")) if any(k in s for k in cues)]
        if len(sort_cols) == 1:
            return ("list.set_sort", {"page": page, "column": sort_cols[0], "direction": direction}, f"按{sort_cols[0]}排序", 0.88)
        if len(sort_cols) > 1:
            return None

    # 5) 期权链过滤（options.set_filter，F9 显式标的优先）
    if "期权" in s or "call" in s or "put" in s or "认购" in s or "认沽" in s or "看涨" in s or "看跌" in s:
        side = ""
        if any(k in s for k in ("只看", "筛选", "仅看", "过滤")):
            c_hit = any(k in s for k in ("call", "认购", "看涨"))
            p_hit = any(k in s for k in ("put", "认沽", "看跌"))
            a_hit = any(k in s for k in ("全部", "双边"))
            if sum((c_hit, p_hit, a_hit)) == 1:
                side = "call" if c_hit else ("put" if p_hit else "all")
        if side and (cur_page == "stock" or explicit_sym or (has_deictic and ctx_sym)):
            p_opt: dict[str, Any] = {"side": side}
            if target_sym:
                p_opt["symbol"] = target_sym
            return ("options.set_filter", p_opt, f"期权链筛选 {side.upper()}", 0.89)

    # 6) 图表主副图指标（chart.set_config，F9 显式标的优先）
    if any(v in s for v in ("开", "切", "显", "加", "换", "看")):
        for cues, params, label in (
            (("布林带", "布林", "boll"), {"overlay": "boll"}, "主图叠加布林带"),
            (("ema",), {"overlay": "ema"}, "主图叠加 EMA 均线"),
            (("均线",), {"overlay": "ma"}, "主图叠加 MA 均线"),
            (("macd",), {"sub": "macd"}, "副图切换 MACD"),
            (("rsi",), {"sub": "rsi"}, "副图切换 RSI"),
            (("kdj",), {"sub": "kdj"}, "副图切换 KDJ"),
            (("成交量",), {"sub": "vol"}, "副图切换成交量"),
        ):
            if any(c in s for c in cues) and (cur_page == "stock" or explicit_sym or "主图" in s or "副图" in s or "指标" in s):
                p_ch = dict(params)
                if target_sym and (explicit_sym or cur_page == "stock"):
                    p_ch["symbol"] = target_sym
                return ("chart.set_config", p_ch, label, 0.87)

    # 7) 个股 7 大页签（F9 显式标的优先于 ctx_sym，无标的则不强猜）
    if target_sym and (explicit_sym or cur_page == "stock" or has_deictic):
        if any(v in s for v in ("看", "切", "换", "开", "进", "跳", "查")):
            for cues, tab, label in (
                (("财务", "财报"), "financials", "财务页签"),
                (("估值",), "valuation", "估值页签"),
                (("公司档案", "档案"), "profile", "档案页签"),
                (("简况", "概况"), "summary", "简况页签"),
                (("期权链",), "options", "期权链页签"),
                (("今日",), "today", "今日页签"),
            ):
                if any(c in s for c in cues) and "分析" not in s:
                    return ("stock.switch_tab", {"tab": tab, "symbol": target_sym}, f"切到 {target_sym} {label}", 0.86)

    # 8) 挂单视图（orders.set_view）
    if any(k in s for k in ("挂单", "委托")):
        if any(k in s for k in ("归档", "历史")):
            return ("orders.set_view", {"order_mode": "archive"}, "切换挂单历史归档视图", 0.88)
        if "活动" in s or "未成交" in s:
            return ("orders.set_view", {"order_mode": "active"}, "切换活动挂单视图", 0.86)
        if "成交" in s and any(v in s for v in ("切", "看", "转")):
            return ("orders.set_view", {"order_mode": "fills"}, "切换挂单成交明细视图", 0.84)

    # 9) 记一笔弹窗 & 状态页更新日志
    if "记一笔" in s and any(v in s for v in ("打开", "弹", "开", "唤")):
        return ("bookkeeping.prefill_entry", {"open_modal": True}, "打开记一笔弹窗", 0.90)
    if "更新日志" in s:
        if any(v in s for v in ("展开", "打开", "看", "显示")):
            return ("status.control_card", {"box_id": "version-info-box", "changelog": "open"}, "展开系统更新日志", 0.88)
        if any(v in s for v in ("收起", "关闭", "隐藏")):
            return ("status.control_card", {"box_id": "version-info-box", "changelog": "close"}, "收起系统更新日志", 0.88)

    # 10) 显式副作用动作（F6 / F10：独立区分弹窗与语音播报，禁混淆）
    if _EXPLICIT_EXPORT_RE.search(clean):
        for kw, pg in (("持仓", "positions"), ("挂单", "orders"), ("委托", "orders"), ("选股", "picks"), ("关注", "follow")):
            if kw in s:
                return ("list.export_csv", {"page": pg}, f"导出 {kw} CSV", 0.84)
    if "新闻" in s:
        is_popup = bool(_EXPLICIT_NEWS_POPUP_RE.search(clean))
        is_voice = bool(_EXPLICIT_TTS_NEWS_RE.search(clean))
        if is_popup and not is_voice:
            if any(v in s for v in ("关", "停", "禁")):
                return ("news.control_broadcast", {"popup_enabled": False}, "关闭突发新闻弹窗", 0.86)
            if any(v in s for v in ("开", "启")):
                return ("news.control_broadcast", {"popup_enabled": True}, "开启突发新闻弹窗", 0.86)
        if is_voice and not is_popup:
            if any(v in s for v in ("关", "停", "禁")):
                return ("news.control_broadcast", {"voice_enabled": False}, "关闭突发新闻语音播报", 0.85)
            if any(v in s for v in ("开", "启", "播")):
                return ("news.control_broadcast", {"voice_enabled": True}, "开启突发新闻语音播报", 0.85)
    return None


def recall_registered_intents(
    utterance: str,
    *,
    context: dict[str, Any] | None = None,
    top_k: int = 5,
    read_only: bool = False,
    cloud_allowed: bool = True,
) -> list[dict[str, Any]]:
    """从统一注册表召回 Top-K 候选能力并附带上下文亲和加权评分（0 第三方依赖，<1ms）。"""
    clean = clean_colloquial_utterance(utterance)
    q_grams = _char_bigrams(clean)
    if not q_grams:
        return []
    cur_page = _normalize_page(context)
    page_scopes = set(_PAGE_TO_SCOPE.get(cur_page, ()))
    q_low = clean.lower()
    ui_enabled = is_ui_control_enabled()

    scored: list[tuple[float, _RegistryEntry]] = []
    for entry in _build_registry_entries():
        if entry.kind == "ui_control":
            if not ui_enabled:
                continue
            if read_only and entry.ui_side_effect in {"export", "tts_network"}:
                continue
            if not cloud_allowed and entry.ui_side_effect == "tts_network":
                continue
            # F6：冻结候选前按原话排除未经明确授权的副作用动作
            if entry.target_id == "list.export_csv" and not _EXPLICIT_EXPORT_RE.search(utterance):
                continue
            if entry.target_id == "news.control_broadcast" and not (_EXPLICIT_TTS_NEWS_RE.search(utterance) or _EXPLICIT_NEWS_POPUP_RE.search(utterance)):
                continue
        overlap = len(q_grams & entry.grams)
        score = overlap / max(1.0, len(q_grams))
        # 关键词命中加分
        for tok in entry.bag_text.split():
            if len(tok) >= 2 and tok not in _STOP_TOKENS and tok in q_low:
                score += 0.14
        # 当前页面亲和加权
        if entry.scope in page_scopes or (cur_page and cur_page in entry.target_pages):
            score += 0.08
        score = min(1.0, score)
        if score >= TIER0_5_GRAY_FLOOR * 0.6:
            scored.append((round(score, 4), entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {
            "kind": e.kind,
            "id": e.target_id,
            "title": e.title,
            "scope": e.scope,
            "ui_side_effect": e.ui_side_effect,
            "score": sc,
        }
        for sc, e in scored[: max(1, min(int(top_k or 5), 8))]
    ]


def match_registered_intent_local(
    utterance: str,
    *,
    context: dict[str, Any] | None = None,
    read_only: bool = False,
    cloud_allowed: bool = True,
    company_names: dict[str, Any] | None = None,
) -> tuple[tuple[str, dict[str, Any], str] | None, list[dict[str, Any]]]:
    """Tier-0.5 纯本地高置信度直通与灰区候选召回。"""
    if not is_registry_match_enabled() or not is_ui_control_enabled():
        return None, []
    raw = str(utterance or "").strip()
    if not raw or len(raw) > 80 or _NEG_OR_QUES_RE.search(raw) or _DEEP_ANALYSIS_RE.search(raw):
        return None, []
    clean = clean_colloquial_utterance(raw)
    if not clean:
        return None, []

    candidates = recall_registered_intents(clean, context=context, top_k=5, read_only=read_only, cloud_allowed=cloud_allowed)
    slot_hit = _extract_deterministic_ui_params(clean, context=context, company_names=company_names)
    if slot_hit is not None:
        aid, params, label, conf = slot_hit
        if aid == "list.export_csv" and (read_only or not _EXPLICIT_EXPORT_RE.search(raw)):
            return None, candidates
        if aid == "news.control_broadcast":
            if read_only:
                return None, candidates
            if "voice_enabled" in params and (not cloud_allowed or not _EXPLICIT_TTS_NEWS_RE.search(raw)):
                return None, candidates
            if "popup_enabled" in params and not _EXPLICIT_NEWS_POPUP_RE.search(raw):
                return None, candidates
        # 若命中高置信槽位，核验未与更高分的另一纯视图动作冲突（启用 TIER0_5_MIN_MARGIN）
        other_ui = [c for c in candidates if c.get("kind") == "ui_control" and c.get("id") != aid]
        if other_ui and candidates and candidates[0].get("id") == other_ui[0].get("id"):
            top_sc = float(candidates[0].get("score") or 0.0)
            self_sc = next((float(c.get("score") or 0.0) for c in candidates if c.get("id") == aid), 0.0)
            if top_sc >= TIER0_5_HIGH_SCORE and (top_sc - self_sc) >= TIER0_5_MIN_MARGIN:
                return None, candidates
        if conf >= TIER0_5_HIGH_SCORE:
            return (aid, params, label), candidates
    return None, candidates


def select_fast_router_candidates(utterance: str, registry_cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """为非否定、非深度投研的口语指令保底附带 ui_navigate 候选，避免口语看股或同音错字漏穿极轻路由。"""
    raw = str(utterance or "").strip()
    base = list((registry_cands or [])[:5])
    if not raw or len(raw) > 80 or _NEG_OR_QUES_RE.search(raw) or _DEEP_ANALYSIS_RE.search(raw):
        return base
    if any(c.get("kind") == "ui_navigate" for c in base):
        return base
    nav_cand = {
        "kind": "ui_navigate",
        "id": "ui_navigate",
        "title": "切换页面或打开个股详情",
        "scope": "global",
        "ui_side_effect": None,
        "score": 0.45,
    }
    return base[:4] + [nav_cand]


def match_text_tier0_5_ui_control(
    prompt: str,
    *,
    context: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], str] | None:
    """文字入口 /api/ai/stream 专用 Tier-0.5 纯视图快车道（严禁拦截分析/交易/多动作句）。"""
    raw = str(prompt or "").strip()
    if not raw or len(raw) > 48:
        return None
    if re.search(r"买|卖|下单|平仓|清仓|撤单|改价|止盈|止损|自选|关注|然后|顺便|并且|以及|或者|还是", raw):
        return None
    hit, _ = match_registered_intent_local(raw, context=context, read_only=False, cloud_allowed=True)
    if hit is None:
        return None
    aid = hit[0]
    # 文字入口仅直通纯本地零副作用视图动作，export / tts_network 仍交模型或显式按钮
    if aid in {"list.export_csv", "news.control_broadcast"}:
        return None
    return hit


# 本机规则听不准的说法：带条件、要先查持仓或现价才算得出、要改已有的单、接着上一句说
_CONDITIONAL_RE = re.compile(r"涨到|跌到|涨破|跌破|突破|回到|比现价|比市价|[低高]于?[一两二三四五0-9.]+(?:块|元|毛|%|个点)|[万千](?:块|元|美元|美金)?钱?的?(?:买|卖)|(?:用|拿|花)\S{0,8}(?:万|千|块|元)")
_LOOKUP_RE = re.compile(r"撤|取消|改|全部|全都|一半|三分之|手里|手上|剩下|仓位|刚才|那[个张笔]|挂个?止[损盈]|加个?止[损盈]|^(?:就|那|对|好|嗯)")


def needs_model_for_order(norm: str, parsed: dict[str, Any]) -> bool:
    """下单口令该不该交给模型：标准说法本机秒回，只缺一样的本机追问，其余交给模型去查、去算、去问。"""
    if _CONDITIONAL_RE.search(norm):
        return True
    if parsed.get("ok"):
        return False
    part = parsed.get("partial") if isinstance(parsed.get("partial"), dict) else {}
    if not part.get("side") and re.search(r"(?:委托|挂单|订单)\D*[0-9]", norm):
        return False  # 改单有自己的路，后面会逐笔核对委托号
    price = any(part.get(k) for k in ("limit_price", "stop_price", "price_mode", "trailing_percent", "trail_amount")) or re.search(r"现价|最新价|当前价|市价", norm)
    have = [bool(part.get("side") or part.get("intent") == "close"), bool(part.get("qty")), bool(price)]
    return bool(_LOOKUP_RE.search(norm)) or have.count(False) > 1


def hand_order_to_model(engine: Any, text: str, norm: str, *, parsed: dict[str, Any] | None = None, earlier: str = "", **auth: Any) -> dict[str, Any] | None:
    """该交给模型就返回升云结果，否则 None。追问中的回答连同上一句一起交过去，模型才知道在说哪张单。"""
    need = bool(_CONDITIONAL_RE.search(norm) or re.search(r"全部|全都|一半|三分之|剩下|(?:块|元)钱?的", norm)) if parsed is None else needs_model_for_order(norm, parsed)
    if not need or not is_cloud_escalate_allowed(engine, **auth)[0]:
        return None
    return {"ok": True, "tier": "tier2", "status": "escalate_cloud", "utterance": f"{earlier}，{text}" if earlier else text, "message": "已转入 AI 副驾解析"}


def extract_symbol_order_action(
    utterance: str,
    *,
    names: dict[str, Any] | None = None,
    frozen_symbol: str = "",
) -> dict[str, Any] | None:
    """解析无委托号的口语改撤单（如「把苹果挂单撤了」「把苹果挂单改到 186」），交 order_action_preview 归属证明。"""
    clean = clean_colloquial_utterance(utterance)
    norm = normalize_spoken_text(clean)
    if not clean:
        return None

    def _resolve_sym(raw_tok: str) -> str:
        tok = str(raw_tok or "").strip().lstrip("$").strip()
        if not tok:
            return ""
        if tok in _COMMON_ZH:
            return str(_COMMON_ZH[tok]).upper()
        from ibkr_engine.ai_tier0 import _resolve_quote_symbol

        resolved = _resolve_quote_symbol(tok, company_names=names or {})
        if resolved:
            return resolved
        if tok in {"这只", "这笔", "当前", "这个", "那笔", "刚才"} and frozen_symbol:
            return frozen_symbol.upper()
        return ""

    def _qualifiers(norm_txt: str) -> dict[str, str]:
        q: dict[str, str] = {}
        if "买单" in norm_txt or re.search(r"买\s*(?:的)?\s*(?:挂单|委托|订单|单子|单)", norm_txt):
            q["expect_side"] = "BUY"
        elif "卖单" in norm_txt or re.search(r"卖\s*(?:的)?\s*(?:挂单|委托|订单|单子|单)", norm_txt):
            q["expect_side"] = "SELL"
        if "止损" in norm_txt:
            q["expect_type"] = "STP"
        elif "止盈" in norm_txt:
            q["expect_type"] = "TP"
        elif "限价" in norm_txt:
            q["expect_type"] = "LMT"
        return q

    m_amd = _SYM_AMEND_RE.search(norm)
    if m_amd:
        # F3：原话出现 >1 个数字（如同时含委托号 801 和价格 186）时禁截取首个数字，交显式单号解析器处理
        if len(_ORDER_QUAL_NUM_RE.findall(norm)) != 1:
            return None
        sym = _resolve_sym(m_amd.group(1))
        if sym:
            try:
                npx = float(m_amd.group(2))
            except ValueError:
                npx = 0.0
            if npx > 0:
                out_a: dict[str, Any] = {"op": "amend", "symbol": sym, "new_limit_price": npx}
                out_a.update(_qualifiers(norm))
                return out_a
    m_can = _SYM_CANCEL_RE.search(norm)
    if m_can:
        if _ORDER_QUAL_NUM_RE.search(norm):
            return None
        sym = _resolve_sym(m_can.group(1))
        if sym:
            out_c: dict[str, Any] = {"op": "cancel", "symbol": sym}
            out_c.update(_qualifiers(norm))
            return out_c
    return None


def sanitize_readonly_tool_params(tool_name: str, raw_params: Any) -> dict[str, Any]:
    """按 mcp_readonly.TOOLS inputSchema 严格白名单校验只读查询参数（Codex P1-3）。"""
    tdef = _READONLY_TOOLS_BY_NAME.get(str(tool_name or "").strip())
    if not tdef or not isinstance(raw_params, dict):
        return {}
    schema = tdef.get("inputSchema") if isinstance(tdef.get("inputSchema"), dict) else {}
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    out: dict[str, Any] = {}
    for k, v in raw_params.items():
        if k not in props or v is None or v == "":
            continue
        pdef = props[k] if isinstance(props[k], dict) else {}
        ptype = pdef.get("type")
        enum_vals = pdef.get("enum")
        if enum_vals and v not in enum_vals:
            continue
        if ptype == "string" and isinstance(v, str):
            out[k] = v.strip()[:80]
        elif ptype == "boolean" and isinstance(v, bool):
            out[k] = v
        elif ptype == "integer" and isinstance(v, int) and not isinstance(v, bool):
            out[k] = v
        elif ptype == "number" and isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = float(v)
    return out


def _borrow_fast_router_client(proxy_url: str | None) -> httpx.AsyncClient:
    key = str(proxy_url or "")
    with _FAST_CLIENT_LOCK:
        client = _FAST_ASYNC_CLIENTS.get(key)
        if client is None or client.is_closed:
            kw: dict[str, Any] = {
                "timeout": 2.2,
                "limits": httpx.Limits(max_keepalive_connections=4, max_connections=8, keepalive_expiry=90.0),
            }
            if proxy_url:
                kw["proxy"] = proxy_url
            client = httpx.AsyncClient(**kw)
            _FAST_ASYNC_CLIENTS[key] = client
        return client


def _evict_fast_router_client(proxy_url: str | None, failed_client: Any = None) -> None:
    key = str(proxy_url or "")
    with _FAST_CLIENT_LOCK:
        cur = _FAST_ASYNC_CLIENTS.get(key)
        if cur is not None and (failed_client is None or cur is failed_client):
            _FAST_ASYNC_CLIENTS.pop(key, None)


def _validate_against_frozen_candidates(
    parsed: dict[str, Any],
    *,
    allowed_ui_ids: set[str],
    allowed_tool_names: set[str],
    allowed_trade_kinds: frozenset[str],
    utterance: str,
) -> tuple[bool, str]:
    """服务端强约束校验模型返回是否在冻结候选集内（Codex P1-2 / F5 / F6）。"""
    kind = str(parsed.get("intent_kind") or "unsupported_complex").strip()
    if kind == "unsupported_complex":
        return True, ""
    if kind == "ui_control":
        aid = str(parsed.get("ui_action_id") or "").strip()
        if aid not in allowed_ui_ids:
            return False, f"模型返回了超出本轮候选集的界面动作：{aid or '空'}"
        if aid == "list.export_csv" and not _EXPLICIT_EXPORT_RE.search(utterance):
            return False, "原话未明确要求导出，已拒绝导出动作"
        if aid == "news.control_broadcast" and not (_EXPLICIT_TTS_NEWS_RE.search(utterance) or _EXPLICIT_NEWS_POPUP_RE.search(utterance)):
            return False, "原话未明确要求新闻播报或弹窗，已拒绝该动作"
        return True, ""
    if kind == "readonly_query":
        qt = str(parsed.get("query_tool") or "").strip()
        if qt not in allowed_tool_names:
            return False, f"模型返回了超出本轮候选集的查询工具：{qt or '空'}"
        return True, ""
    if kind in {"ui_navigate", "range_query", "open_ticket"}:
        return True, ""
    if kind in {"order_create", "order_action", "watchlist_action"}:
        if kind not in allowed_trade_kinds:
            return False, f"本轮候选集未授权写意图：{kind}"
        if kind == "watchlist_action":
            if not any(w in utterance for w in ("自选", "关注")):
                return False, "原话未提及自选或关注，已拒绝自选写意图"
            if str(parsed.get("watchlist_op") or "").strip() == "clear_all" and not any(w in utterance for w in ("清空", "全部移除", "全删")):
                return False, "原话未明确要求清空自选，已拒绝 clear_all"
        return True, ""
    return False, f"不支持的意图类型：{kind}"


async def call_fast_cloud_intent_router(
    utterance: str,
    *,
    engine: Any,
    frozen_ctx: dict[str, Any],
    candidates: list[dict[str, Any]],
    provider: str = "",
    allow_cloud_escalate: bool = False,
    read_only: bool = False,
    allowed_trade_kinds: frozenset[str] | set[str] = frozenset(),
    timeout_sec: float = 1.8,
) -> dict[str, Any]:
    """灰区极轻结构化路由（gemini-3.5-flash-lite + MINIMAL + 零历史 + Top-5 冻结候选目录）。"""
    if not is_fast_router_enabled():
        return {"ok": False, "offline": True, "error": "快速云端路由已关闭"}
    ok_auth, deny_reason = is_cloud_route_authorized(
        engine, provider=provider, allow_cloud_escalate=allow_cloud_escalate, read_only=read_only
    )
    if not ok_auth:
        return {"ok": False, "offline": True, "auth_denied": True, "error": deny_reason}

    from ibkr_engine import gemini_live as _gl

    api_key = _gl.get_gemini_api_key()
    if not api_key:
        return {"ok": False, "offline": True, "error": "尚未配置 Gemini API Key"}

    model = (os.environ.get("IBKR_VOICE_FAST_ROUTER_MODEL") or DEFAULT_FAST_ROUTER_MODEL).strip()
    allowed_ui_ids = {str(c["id"]) for c in candidates if c.get("kind") == "ui_control"}
    allowed_tool_names = {str(c["id"]) for c in candidates if c.get("kind") == "readonly_query"}
    compact_cands = [
        {"kind": c["kind"], "id": c["id"], "title": c["title"]}
        for c in candidates[:5]
    ]
    sys_txt = (
        "你是合天证券终端极轻意图路由器。只返回严格 JSON，不聊天。"
        "你只能从 candidates 列表内选择匹配的 ui_action_id 或 query_tool；"
        "当用户明确要切换页面或打开/查看某只股票（含口语表述及明显已知股名同音错字，如「平果」→AAPL）时，"
        "可设 intent_kind='ui_navigate'，填合法 page（如 'stock'/'positions'/'orders'/'picks'/'news'/'returns'/'bookkeeping'/'risk'/'status'）与 symbol；"
        "若都不匹配或属于深度分析/主观投研，设 intent_kind='unsupported_complex'。"
        "严禁编造原话中未出现的数字、订单号或虚构股票代码；禁止凭空输出 ib_order_id。"
        "当 query_tool 为 trades_and_time_analytics 且询问最佳时段/最易赚钱时间时，在 query_params_json 填入 '{\"mode\":\"best_time\",\"preset\":\"7d\"}'。"
    )
    user_payload = {
        "utterance": utterance[:400],
        "context": {"page": frozen_ctx.get("page") or "", "symbol": frozen_ctx.get("symbol") or ""},
        "candidates": compact_cands,
        "allowed_trade_kinds": sorted(allowed_trade_kinds),
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req_body: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": sys_txt}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(user_payload, ensure_ascii=False)}]}],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 256,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingLevel": "MINIMAL"},
        },
    }
    proxy_url = _gl._resolve_external_proxy()
    headers = {"x-goog-api-key": api_key}
    client = _borrow_fast_router_client(proxy_url)
    try:
        resp = await asyncio.wait_for(client.post(url, json=req_body, headers=headers), timeout=timeout_sec)
    except (httpx.RemoteProtocolError, httpx.ConnectError):
        _evict_fast_router_client(proxy_url, failed_client=client)
        return {"ok": False, "offline": True, "error": "极轻云端路由连接异常"}
    except Exception:
        return {"ok": False, "offline": True, "error": "极轻云端路由超时或不可用"}

    if getattr(resp, "status_code", 0) != 200:
        return {"ok": False, "offline": True, "error": f"极轻云端路由返回 HTTP {getattr(resp, 'status_code', 0)}"}
    try:
        cands = (resp.json() or {}).get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
        raw_txt = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
        parsed = json.loads(raw_txt)
        if not isinstance(parsed, dict):
            return {"ok": False, "error": "极轻路由输出非 JSON 对象"}
    except Exception:
        return {"ok": False, "error": "无法解析极轻路由 JSON"}

    ok_cand, cand_err = _validate_against_frozen_candidates(
        parsed,
        allowed_ui_ids=allowed_ui_ids,
        allowed_tool_names=allowed_tool_names,
        allowed_trade_kinds=frozenset(allowed_trade_kinds),
        utterance=utterance,
    )
    if not ok_cand:
        return {"ok": False, "security_block": True, "error": cand_err}
    return {"ok": True, "data": parsed, "tier": "tier1_fast", "model": model}


async def resolve_voice_stock_nav_fallback(engine: Any, *, symbol: str, utterance: str) -> dict[str, Any]:
    """非本地缓存股票代码语音导航闭环：必须取得 IBKR 明确成功且精确匹配的合约结果，超时/断连/失败一律拒绝。"""
    from ibkr_engine.ai_actions import validate_ui_route
    from ibkr_engine.stock_detail import normalize_symbol

    norm_sym = normalize_symbol(symbol) or ""
    target_h, route_err = validate_ui_route("stock", symbol=norm_sym)
    if route_err or not target_h or not norm_sym:
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": str(route_err or f"股票代码 {symbol} 无效")}

    broker = getattr(engine, "broker", None)
    can_probe_ib = bool(
        broker is not None
        and callable(getattr(broker, "is_connected", None))
        and broker.is_connected()
        and callable(getattr(broker, "search_contracts", None))
        and callable(getattr(engine, "watchlist_search", None))
    )
    if not can_probe_ib:
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": f"本地暂无 {norm_sym} 标的数据且券商网关未连接，请确认股票代码后重试"}

    if callable(getattr(broker, "detail_state", None)):
        try:
            st = broker.detail_state(norm_sym) or {}
            if "No security definition" in str(st.get("contract_error") or ""):
                return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": f"不存在美股代码 {norm_sym}（IBKR 无此证券定义），未打开该页面"}
        except Exception:
            pass

    try:
        sr = await asyncio.wait_for(asyncio.to_thread(engine.watchlist_search, norm_sym), timeout=2.5)
    except Exception:
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": f"IBKR 合约核验超时或异常，未打开未知股票 {norm_sym}，请稍后重试"}

    if not isinstance(sr, dict) or sr.get("ok") is not True or not isinstance(sr.get("rows"), list):
        err_detail = str((sr or {}).get("error") or "券商合约查询失败") if isinstance(sr, dict) else "券商合约查询失败"
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": f"IBKR 合约核验未通过（{err_detail}），未打开未知股票 {norm_sym}"}

    rows = sr["rows"]
    exact = any((normalize_symbol(r.get("symbol")) or "") == norm_sym for r in rows if isinstance(r, dict))
    if not exact:
        cands = [str(r.get("symbol") or "").strip().upper() for r in rows[:5] if isinstance(r, dict) and str(r.get("symbol") or "").strip()]
        hint = f"（相近候选：{', '.join(cands)}）" if cands else ""
        return {"ok": False, "tier": "tier0", "status": "rejected", "utterance": utterance, "placed_to_broker": False, "message": f"IBKR 未找到股票代码 {norm_sym}，已阻止打开无效页面{hint}"}

    return {
        "ok": True,
        "tier": "tier0",
        "status": "answered",
        "utterance": utterance,
        "placed_to_broker": False,
        "reply": f"已切至 {norm_sym} 个股详情。",
        "panel_action": {"navigate": target_h},
        "panel_actions": [{"navigate": target_h}],
    }
