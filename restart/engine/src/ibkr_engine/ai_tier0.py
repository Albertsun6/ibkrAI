"""AI 副驾 Tier-0 零模型确定性快车道。

安全与边界铁律：
1. 绝不导入 trading.*、AIActionBroker、prepare_order_preview 或 manage_draft；仅调用 exec_ai_tool 且写死 ai_broker=None。
2. 仅接管严格整句白名单锚定且无风险、无分析、无多意图的极简只读/跳页指令；任何疑似分析、期权、交易、否定、疑问或复合句一律返回 None 透明放行给云端 Gemini 4。
3. 查现价绝不触发 reqMktData，且必须注明价格来源（实时/延迟/冻结/夜盘/离线日 K 收盘参考）与时间戳；本地无任何缓存或内存报价时返回 None 回落模型。
4. 先原子写库（user + assistant 同事务）再推进 SSE 与会话缓存版本失效，写库失败即报错中止，绝不发伪成功或跳转动作。
"""

from __future__ import annotations

import json
import math
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterator

from ibkr_engine.ai_actions import ALLOWED_PAGES, SYM_RE, validate_ui_route
from ibkr_engine.ai_store import append_ai_turn, sanitize_ai_text
from ibkr_engine.ai_tools_core import TIER0_ALLOWED_TOOLS, exec_ai_tool, record_tool_audit
from ibkr_engine.company_names import cached_company_names, resolve_company_alias
from ibkr_engine.gemini_live import invalidate_gemini_thread
from ibkr_engine.picks_manual import load_members, manual_path
from ibkr_engine.picks_market import cached_bar_close, cached_last_close, cached_last_close_with_date
from ibkr_engine.stock_detail import normalize_symbol
from ibkr_engine.stock_picks import load_stock_picks
from ibkr_engine.voice_intent_router import clean_spoken_quote_query, normalize_spoken_nav_query
from ibkr_engine.voice_order.parser import _COMMON_ZH

_MAX_TIER0_LEN = 36
TIER0_KINDS: tuple[str, ...] = (
    "nav",
    "quote",
    "account",
    "open_orders",
    "watchlist",
    "alarms",
    "picks_rank",
    "trades_summary",
    "bookkeeping_summary",
    "system_pacing",
)

# 明确排除的导航页（涉及下单与草稿确认台绝不走零模型快跳，留给模型安全确认流程）
_FORBIDDEN_NAV_PAGES = frozenset({"place", "drafts", "ai-drafts"})

# 强行放行标志：多子句、问号、否定、分析/交易/期权/复合意图
_BLOCK_PUNCT_RE = re.compile(r"[，,；;。！？!?\n\r]")
_NEG_RE = re.compile(r"(不要|不用|别|不是|没有|没必要|别去|勿|(?<![a-zA-Z])(?:not|no|never|don't|dont)(?![a-zA-Z]))", re.IGNORECASE)
_HARD_PASS_CN_RE = re.compile(
    r"吗|呢|吧|么|啊|呀|能不能|行不行|可不可以|是不是|值得|怎么|怎样|如何|为什么|多少|"
    r"分析|建议|策略|对比|比较|复盘|研判|评估|支撑|阻力|压力|预测|机会|风险|"
    r"买|卖|下单|(?<!打开)(?<!切到)(?<!切换到)(?<!跳到)(?<!跳转到)(?<!进入)(?<!去)(?:挂单|委托)|"
    r"撤单|改单|改价|平仓|开仓|建仓|止盈|止损|草稿|预览|配对|(?<!标的)归因|滚|展期|期权|行权|指派|备兑|价差|"
    r"然后|顺便|顺手|接着|并且|同时|另外|以及|并|再"
)
_HARD_PASS_EN_RE = re.compile(
    r"(?<![a-zA-Z])(?:"
    r"buy|sell|bot|sld|call|calls|put|puts|opt|option|options|delta|gamma|theta|vega|iv|"
    r"strike|expiry|spread|order|orders|cancel|amend|roll|bracket|oca|limit|stop|vs|and|then|why|how"
    r")(?![a-zA-Z])",
    re.IGNORECASE,
)

# 常见英文缩写/业务词及交易台页面路由名黑名单，防止误把“AI / USD / place”当作股票代码
_NON_TICKER_WORDS = frozenset(
    {
        "AI", "US", "UK", "EU", "HK", "ETF", "SEC", "API", "CLI", "TTS", "STT", "SSE", "MCP", "WS",
        "IV", "HV", "PE", "PB", "PS", "EPS", "BPS", "ROE", "ROA", "ROI", "CEO", "CFO", "CTO", "IPO",
        "USD", "HKD", "CNH", "CNY", "JPY", "EUR", "ATM", "OTM", "ITM", "DTE", "BUY", "SELL", "BOT",
        "SLD", "LMT", "MKT", "STP", "OCA", "DAY", "GTC", "IOC", "GTD", "RTH", "STK", "OPT", "TWR",
        "ADR", "ATR", "RSI", "KDJ", "MACD", "BOLL", "EMA", "VOL", "FIFO", "LOW", "HIGH", "CALL", "PUT",
        "HTTP", "JSON", "SQL", "CSV", "WAL", "RS", "RVOL",
        "PLACE", "DRAFTS", "ORDERS", "POSITIONS", "PICKS", "SCREENER", "TRADES", "BOOKKEEPING",
        "NEWS", "RETURNS", "REPORTS", "RISK", "PACING", "STATUS", "HELP", "WATCHLIST",
        "FOLLOW", "DESK", "LEDGER", "PNL", "OPS", "ATTR", "FILLS",
    }
)

_PAGE_NAV_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("账户概览", "overview", "", "账户概览页"),
    ("概览", "overview", "", "账户概览页"),
    ("持仓", "positions", "", "持仓页"),
    ("选股器", "screener", "", "选股筛选器"),
    ("筛选器", "screener", "", "选股筛选器"),
    ("选股池", "picks", "", "选股与关注页"),
    ("选股", "picks", "", "选股与关注页"),
    ("关注", "picks", "", "选股与关注页"),
    ("自选", "picks", "", "选股与关注页"),
    ("交易历史", "trades", "", "交易历史页"),
    ("历史成交", "trades", "", "交易历史页"),
    ("历史", "trades", "", "交易历史页"),
    ("多人记账", "bookkeeping", "", "多人记账页"),
    ("记账", "bookkeeping", "", "多人记账页"),
    ("自动交易", "auto-trade", "", "自动交易页"),
    ("挂单", "orders", "", "活动挂单页"),
    ("委托", "orders", "", "活动挂单页"),
    ("新闻", "news", "", "新闻全景页"),
    ("资讯", "news", "", "新闻全景页"),
    ("最佳时间", "returns", "best_time", "报告 · 最佳时间分析"),
    ("盈亏报告", "returns", "pnl", "账本 · 盈亏报告"),
    ("收益曲线", "returns", "nav", "报告 · 收益曲线"),
    ("标的归因", "returns", "attr", "账本 · 标的归因"),
    ("归因", "returns", "attr", "账本 · 标的归因"),
    ("成交记录", "returns", "fills", "报告 · 成交记录"),
    ("操作报告", "returns", "fills", "报告 · 成交记录"),
    ("报告", "returns", "", "复盘报告页"),
    ("账本", "returns", "", "复盘账本页"),
    ("日报", "reports", "", "每日日报页"),
    ("保证金提醒", "risk", "", "保证金风控页"),
    ("保证金", "risk", "", "保证金风控页"),
    ("风控", "risk", "", "保证金风控页"),
    ("出站节奏", "pacing", "", "出站节奏监控页"),
    ("节奏", "pacing", "", "出站节奏监控页"),
    ("提示词与翻译", "status", "", "系统设置 · 提示词与翻译"),
    ("提示词", "status", "", "系统设置 · 提示词与翻译"),
    ("翻译设置", "status", "", "系统设置 · 提示词与翻译"),
    ("系统设置", "status", "", "系统设置与状态页"),
    ("设置", "status", "", "系统设置与状态页"),
    ("系统状态", "status", "", "系统状态页"),
    ("状态", "status", "", "系统状态页"),
    ("说明", "help", "", "合天使用说明"),
    ("帮助", "help", "", "合天使用说明"),
)

_PROMPTS_FOCUS_KEYS = frozenset({"提示词与翻译", "提示词", "翻译设置"})
_PAGE_NAV_KEYS = frozenset(k for k, _, _, _ in _PAGE_NAV_SPECS)

_DIRECT_HASH_PAGE_RE = re.compile(
    r"^[#/]?(overview|positions|picks|screener|watchlist|follow|desk|orders|trades|bookkeeping|auto-trade|news|returns|ledger|pnl|attr|ops|fills|best_time|reports|risk|pacing|status|help)$",
    re.IGNORECASE,
)
_DIRECT_HASH_STOCK_RE = re.compile(r"^[#/]?stock/([A-Za-z][A-Za-z0-9.]{0,9})$", re.IGNORECASE)
_NAV_VERB_RE = re.compile(r"^(?:打开|切到|切换到|跳到|跳转到|进入|去)\s*(.+)$")
_VOICE_NAV_VERB_RE = re.compile(r"^(?:打开|切到|切换到|切去|转到|翻到|跳到|跳转到|进入|去|看看|看下|查看|调出|显示)\s*(.+)$")
_NAV_SUFFIX_RE = re.compile(r"(?:页|页面|看板|面板|列表)$")
_STOCK_LEAD_PREFIX_RE = re.compile(r"^(?:(?:股票|个股)\s*(?:代码|代号)?|(?:代码|代号))\s*(.+)$")
_STOCK_TAIL_SUFFIX_RE = r"(?:\s*(?:的)?\s*(?:股票|行情|走势|图表|盘口|个股|详情|K线|k线|页面?))?$"
_STOCK_NAV_BODY_RE = re.compile(r"^\$?([A-Za-z]{1,5}(?:\.[A-Za-z])?)" + _STOCK_TAIL_SUFFIX_RE)
_NAME_STOCK_NAV_BODY_RE = re.compile(r"^\$?([A-Za-z][A-Za-z0-9 .&-]{1,24}|[\u4e00-\u9fff]{2,10}?)" + _STOCK_TAIL_SUFFIX_RE)
_ZH_STOCK_NAV_BODY_RE = re.compile(r"^([\u4e00-\u9fff]{2,10}?)" + _STOCK_TAIL_SUFFIX_RE)
_BARE_TICKER_RE = re.compile(r"^\$?([A-Za-z]{2,5}(?:\.[A-Za-z])?)$")
_SPELLED_TICKER_RE = re.compile(r"(?<![A-Za-z0-9.])([A-Za-z](?:[\s.·-]+[A-Za-z]){1,4})(?![A-Za-z0-9])")

_ENTITY_TOKEN_PAT = r"(?:[A-Za-z][A-Za-z0-9 .&-]{0,24}?|[\u4e00-\u9fff]{2,10}?)"
_QUOTE_RE_A = re.compile(
    rf"^(?:查下?|查一下|报下?)?\s*\$?({_ENTITY_TOKEN_PAT})\s*(?:现价|报价|股价|最新价)$"
)
_QUOTE_RE_B = re.compile(
    rf"^(?:现价|报价|查价)\s*\$?({_ENTITY_TOKEN_PAT})$"
)
_QUOTE_NATURAL_A = re.compile(
    rf"^(?:请问|帮我(?:查下|查一下|看下|看看)|查下|查一下|报下)?\s*"
    rf"\$?({_ENTITY_TOKEN_PAT})\s*"
    r"(?:现在|当前|目前|今天|最新)?(?:的)?(?:现价|股价|报价|最新价|价格)"
    r"(?:是多少|多少(?:钱|块|美金|美元)?|呢|啊|呀)?[?？。!！]*$"
)
_QUOTE_NATURAL_B = re.compile(
    rf"^(?:请问|帮我(?:查下|查一下|看下|看看)|查下|查一下|报下)?\s*"
    rf"\$?({_ENTITY_TOKEN_PAT})\s*"
    r"(?:(?:现在|当前|目前|今天|最新)\s*多少(?:钱|块|美金|美元)?|多少(?:钱|块|美金|美元))[?？。!！]*$"
)

_UI_OPEN_LIVE_RE = re.compile(
    r"^(?:打开|开启|启动|进入|唤醒|切到|切换到)\s*(?:gemini\s*)?(?:实时(?:语音)?(?:对话|通话|聊天)|实时语音|语音通话|live\s*(?:对话|通话)?)$",
    re.IGNORECASE,
)
_UI_STOP_LIVE_RE = re.compile(
    r"^(?:关闭|关掉|挂断|结束|退出|停止)\s*(?:gemini\s*)?(?:实时(?:语音)?(?:对话|通话|聊天)|实时语音|语音通话|live\s*(?:对话|通话)?)$",
    re.IGNORECASE,
)
_UI_OPEN_AI_RE = re.compile(
    r"^(?:打开|展开|显示|呼出|调出)\s*(?:ai\s*(?:对话|副驾|助手|聊天|面板)|对话(?:框|面板|窗口)?|聊天(?:框|面板|窗口)?|副驾(?:面板)?)$",
    re.IGNORECASE,
)
_UI_OPEN_AI_VOICE_SHORT_RE = re.compile(r"^(?:打开|展开)\s*ai$", re.IGNORECASE)
_UI_CLOSE_AI_RE = re.compile(
    r"^(?:(?:关闭|关掉|关上|收起|隐藏|退出|最小化)\s*(?:ai\s*(?:对话|副驾|助手|聊天|面板)?|对话(?:框|面板|窗口)?|聊天(?:框|面板|窗口)?|副驾(?:面板)?|旺财|小金)|(?:收起为|切回|切换成|回到)(?:旺财|小金))$",
    re.IGNORECASE,
)
_UI_NEW_CHAT_RE = re.compile(r"^(?:开启|开始|新建|打开)?\s*(?:新对话|新会话|清空对话)$")
_UI_OPEN_PROMPTS_RE = re.compile(r"^(?:打开|展开|调出)\s*(?:ai\s*)?指令库$", re.IGNORECASE)
_UI_CLOSE_PROMPTS_RE = re.compile(r"^(?:关闭|关掉|收起)\s*(?:ai\s*)?指令库$", re.IGNORECASE)
_UI_TTS_ON_RE = re.compile(r"^(?:打开|开启|启用)\s*(?:自动朗读|自动读|语音播报|语音朗读)$")
_UI_TTS_OFF_RE = re.compile(r"^(?:关闭|关掉|停止|禁用)\s*(?:自动朗读|自动读|语音播报|语音朗读)$")
_UI_WIDE_ON_RE = re.compile(r"^(?:打开|开启|切换|进入)\s*(?:宽阅|宽屏对话|宽屏视图|宽屏模式)$")
_UI_WIDE_OFF_RE = re.compile(r"^(?:关闭|退出)\s*(?:宽阅|宽屏对话|宽屏视图|宽屏模式)$")
_UI_SEARCH_RE = re.compile(r"^(?:打开|唤起|调出)\s*(?:全局搜索|股票搜索|搜索框|搜索面板|搜索)$")
_UI_REFRESH_RE = re.compile(r"^(?:刷新页面|刷新当前页面|刷新当前视图|刷新数据)$")
_UI_SIDEBAR_COLLAPSE_RE = re.compile(r"^(?:收起|折叠|隐藏)\s*(?:左侧栏|侧边栏|导航栏)$")
_UI_SIDEBAR_EXPAND_RE = re.compile(r"^(?:展开|显示|打开)\s*(?:左侧栏|侧边栏|导航栏)$")
_UI_SIDEBAR_TOGGLE_RE = re.compile(r"^切换\s*(?:左侧栏|侧边栏|导航栏)$")
_UI_CHART_PERIOD_RE = re.compile(
    r"^(?:切到|切换到|换到|换成|看|查看|打开)\s*"
    r"(分时(?:图)?|1\s*分钟?(?:线|图|k线)?|3\s*分钟?(?:线|图|k线)?|5\s*分钟?(?:线|图|k线)?|"
    r"15\s*分钟?(?:线|图|k线)?|30\s*分钟?(?:线|图|k线)?|60\s*分钟?(?:线|图|k线)?|1\s*小时(?:线|图|k线)?|"
    r"日\s*[kK线](?:图)?|日线|周\s*[kK线](?:图)?|周线|月\s*[kK线](?:图)?|月线)$",
    re.IGNORECASE,
)
_CHART_PERIOD_ALIASES: tuple[tuple[str, str, str], ...] = (
    ("分时", "intraday", "分时图"),
    ("15", "15min", "15 分钟 K 线"),
    ("30", "30min", "30 分钟 K 线"),
    ("60", "60min", "60 分钟 K 线"),
    ("1小时", "60min", "60 分钟 K 线"),
    ("1分", "1min", "1 分钟 K 线"),
    ("3分", "3min", "3 分钟 K 线"),
    ("5分", "5min", "5 分钟 K 线"),
    ("日", "day", "日 K"),
    ("周", "week", "周 K"),
    ("月", "month", "月 K"),
)
_QUOTE_FORBID_CN_RE = re.compile(
    r"买|卖|下单|挂单|委托|撤单|改单|改价|平仓|开仓|建仓|止盈|止损|草稿|预览|"
    r"配对|归因|滚|展期|期权|行权|指派|备兑|价差|"
    r"分析|建议|策略|对比|比较|复盘|研判|评估|支撑|阻力|压力|预测|机会|风险|为什么|怎么看|"
    r"然后|顺便|顺手|接着|并且|同时|另外|以及|并|再|之后|后"
)
_ACCOUNT_RE = re.compile(r"^(?:查下?|查一下)?(?:账户)?(?:净值|余额|保证金|安全垫|缓冲)$")
_OPEN_ORDERS_RE = re.compile(r"^(?:查下?|查一下|列出)?(?:当前|全部)?(?:活动挂单|未成交挂单|未成交委托)$")
_WATCHLIST_RE = re.compile(r"^(?:查下?|查一下|列出)?(?:我的)?(?:自选列表|关注列表|自选股列表)$")
_ALARMS_RE = re.compile(r"^(?:查下?|查一下)?(?:当前|最新)?(?:保证金告警|风控告警|系统告警|告警|预警)(?:列表)?$")
_PICKS_RANK_RE = re.compile(r"^(?:查下?|查一下)?(?:大盘高波|选股高波|高波选股|选股活跃|高波|选股)(?:排行|排名|榜单?)$")
_TRADES_SUMMARY_RE = re.compile(r"^(?:查下?|查一下)?(?:今日|近期)?(?:交易历史汇总|最佳交易时间|最佳时间统计)$")
_BOOKKEEPING_SUMMARY_RE = re.compile(r"^(?:查下?|查一下)?(?:多人记账汇总|记账汇总|双人分账汇总)$")
_SYSTEM_PACING_RE = re.compile(r"^(?:查下?|查一下)?(?:行情线配额|系统健康体检|出站节奏状态)$")


@dataclass(frozen=True)
class Tier0Match:
    kind: str
    reason: str
    tool_name: str
    label: str
    page: str = ""
    symbol: str = ""
    tab: str = ""
    target: str = ""
    page_label: str = ""
    ui_action: dict[str, Any] | None = None


def _make_stock_nav_match(sym: str) -> Tier0Match | None:
    target, err = validate_ui_route("stock", symbol=sym)
    if err or not target:
        return None
    return Tier0Match(kind="nav", reason="tier0_nav", tool_name="ui_navigate", label="切换前端视图", page="stock", symbol=sym, target=target, page_label=f"{sym} 个股详情")


def _valid_ticker(raw: str) -> str:
    sym = normalize_symbol(raw) or ""
    if not sym or sym in _NON_TICKER_WORDS or not SYM_RE.match(sym):
        return ""
    return sym


def _resolve_quote_symbol(raw_token: str, company_names: dict[str, Any] | None = None) -> str:
    tok = str(raw_token or "").strip().lstrip("$").strip()
    tok = re.sub(r"(?:的)?\s*(?:股票|个股|公司|股份)$", "", tok).strip()
    if not tok:
        return ""
    alias_sym = resolve_company_alias(tok, company_names)
    if alias_sym:
        return _valid_ticker(alias_sym)
    if tok in _COMMON_ZH:
        return _valid_ticker(_COMMON_ZH[tok])
    if re.fullmatch(r"[A-Za-z]{1,5}(?:\.[A-Za-z])?", tok):
        return _valid_ticker(tok)
    return ""


def _match_ui_control_command(clean: str, *, allow_natural_quote: bool, context: dict[str, Any] | None = None) -> Tier0Match | None:
    from ibkr_engine.ai_ui_catalog import match_tier0_ui_control

    hit_uc = match_tier0_ui_control(clean, context=context)
    if hit_uc is not None:
        uc_aid, uc_params, uc_label = hit_uc
        return Tier0Match(
            kind="nav",
            reason="tier0_ui_control",
            tool_name="ui_control",
            label="操控当前界面",
            page_label=uc_label,
            ui_action={"_ui_control_req": {"action_id": uc_aid, "params": uc_params}},
        )

    def _mk(label: str, action: dict[str, Any]) -> Tier0Match:
        return Tier0Match(
            kind="nav",
            reason="tier0_nav",
            tool_name="ui_navigate",
            label="切换前端视图",
            page_label=label,
            ui_action=action,
        )

    if _UI_OPEN_LIVE_RE.match(clean):
        return _mk("开启 Gemini 4 Live 实时对话", {"live_dialog": "start"})
    if _UI_STOP_LIVE_RE.match(clean):
        return _mk("挂断实时对话并切回旺财", {"live_dialog": "stop_to_wake"})
    if _UI_OPEN_AI_RE.match(clean) or (allow_natural_quote and _UI_OPEN_AI_VOICE_SHORT_RE.match(clean)):
        return _mk("AI 对话面板", {"ai_panel": "open"})
    if _UI_CLOSE_AI_RE.match(clean):
        return _mk("收起 AI 对话", {"ai_panel": "close"})
    if _UI_NEW_CHAT_RE.match(clean):
        return _mk("开启新对话", {"ai_panel": "new_chat"})
    if _UI_OPEN_PROMPTS_RE.match(clean):
        return _mk("指令库", {"ai_panel": "open_prompts"})
    if _UI_CLOSE_PROMPTS_RE.match(clean):
        return _mk("收起指令库", {"ai_panel": "close_prompts"})
    if _UI_TTS_ON_RE.match(clean):
        return _mk("开启自动朗读", {"ai_panel": "tts_on"})
    if _UI_TTS_OFF_RE.match(clean):
        return _mk("关闭自动朗读", {"ai_panel": "tts_off"})
    if _UI_WIDE_ON_RE.match(clean):
        return _mk("宽阅视图", {"ai_panel": "wide_on"})
    if _UI_WIDE_OFF_RE.match(clean):
        return _mk("退出宽阅视图", {"ai_panel": "wide_off"})
    if _UI_SEARCH_RE.match(clean):
        return _mk("全局搜索", {"chrome_action": "open_search"})
    if _UI_REFRESH_RE.match(clean):
        return _mk("刷新当前页面", {"chrome_action": "refresh_page"})
    if _UI_SIDEBAR_COLLAPSE_RE.match(clean):
        return _mk("收起侧边栏", {"chrome_action": "collapse_sidebar"})
    if _UI_SIDEBAR_EXPAND_RE.match(clean):
        return _mk("展开侧边栏", {"chrome_action": "expand_sidebar"})
    if _UI_SIDEBAR_TOGGLE_RE.match(clean):
        return _mk("切换侧边栏", {"chrome_action": "toggle_sidebar"})

    m_cp = _UI_CHART_PERIOD_RE.match(clean)
    if m_cp:
        raw_p = re.sub(r"\s+", "", m_cp.group(1)).lower()
        for key, pid, desc in _CHART_PERIOD_ALIASES:
            if raw_p.startswith(key):
                return _mk(f"切换图表周期至 {desc}", {"chart_period": pid})
    return None


def match_tier0_command(
    prompt: str,
    *,
    context: dict[str, Any] | None = None,
    company_names: dict[str, Any] | None = None,
    allow_natural_quote: bool = False,
    allow_bare_stock_nav: bool = False,
) -> Tier0Match | None:
    """严格整句白名单匹配极简只读/跳页口令；不借用当前页面上下文猜测缺省标的。"""
    # 查价和跳页绝不用 context["symbol"] 补位未指名股票；只有「自动交易」在个股页上认当前这只
    clean = re.sub(r"\s+", " ", str(prompt or "").strip())
    if not clean or len(clean) > (64 if allow_natural_quote else _MAX_TIER0_LEN):
        return None
    if allow_natural_quote:
        clean = _SPELLED_TICKER_RE.sub(lambda m: re.sub(r"[\s.·-]+", "", m.group(1)).upper(), clean)
    if allow_natural_quote and not _NEG_RE.search(clean) and not _QUOTE_FORBID_CN_RE.search(clean) and not _HARD_PASS_EN_RE.search(clean):
        q_cands = [clean] if not re.search(r"[，,；;\n\r]", clean) else []
        q_cl = clean_spoken_quote_query(clean)
        if q_cl and q_cl != clean and not re.search(r"[，,；;\n\r]", q_cl) and not (_NEG_RE.search(q_cl) or _QUOTE_FORBID_CN_RE.search(q_cl) or _HARD_PASS_EN_RE.search(q_cl)):
            q_cands.append(q_cl)
        for qc in q_cands:
            m_nat = _QUOTE_NATURAL_A.match(qc) or _QUOTE_NATURAL_B.match(qc)
            if m_nat and (sym := _resolve_quote_symbol(m_nat.group(1), company_names=company_names)):
                return Tier0Match(kind="quote", reason="tier0_quote", tool_name="local_quote_snapshot", label="本地实时报价快照", symbol=sym)
    ui_clean = clean
    if allow_natural_quote:
        ui_clean = re.sub(r"[。.!！?？~～吧啊呀嘛呢哈]+$", "", re.sub(r"^(?:请|帮我|给我|麻烦)\s*", "", clean)).strip()
        clean = re.sub(r"[。.!！?？~～吧啊呀嘛呢哈]+$", "", re.sub(r"^(?:请|帮我|给我|麻烦)\s*", "", normalize_spoken_nav_query(clean))).strip()
        if not clean or len(clean) > _MAX_TIER0_LEN:
            return None
    if _BLOCK_PUNCT_RE.search(clean) or _NEG_RE.search(clean) or _HARD_PASS_CN_RE.search(clean) or _HARD_PASS_EN_RE.search(clean):
        return None
    if ui_clean and not (_BLOCK_PUNCT_RE.search(ui_clean) or _NEG_RE.search(ui_clean) or _HARD_PASS_CN_RE.search(ui_clean) or _HARD_PASS_EN_RE.search(ui_clean)):
        ui_ctrl = _match_ui_control_command(ui_clean, allow_natural_quote=allow_natural_quote, context=context)
        if ui_ctrl is not None:
            return ui_ctrl

    m_hash_page = _DIRECT_HASH_PAGE_RE.match(clean)
    if m_hash_page:
        raw_page = m_hash_page.group(1).lower()
        target, err = validate_ui_route(raw_page)
        if not err and target and raw_page not in _FORBIDDEN_NAV_PAGES:
            return Tier0Match(
                kind="nav",
                reason="tier0_nav",
                tool_name="ui_navigate",
                label="切换前端视图",
                page=raw_page,
                target=target,
                page_label=target,
            )
        return None

    m_hash_stock = _DIRECT_HASH_STOCK_RE.match(clean)
    if m_hash_stock:
        sym = _valid_ticker(m_hash_stock.group(1))
        if not sym:
            return None
        target, err = validate_ui_route("stock", symbol=sym)
        if not err and target:
            return Tier0Match(
                kind="nav",
                reason="tier0_nav",
                tool_name="ui_navigate",
                label="切换前端视图",
                page="stock",
                symbol=sym,
                target=target,
                page_label=f"{sym} 个股详情",
            )
        return None

    m_nav = (_VOICE_NAV_VERB_RE if allow_natural_quote else _NAV_VERB_RE).match(clean)
    if m_nav:
        body = m_nav.group(1).strip()
        stripped_body = _NAV_SUFFIX_RE.sub("", body).strip()
        for key, page_name, tab_name, desc in _PAGE_NAV_SPECS:
            if body == key or stripped_body == key:
                if page_name in _FORBIDDEN_NAV_PAGES or page_name not in ALLOWED_PAGES:
                    return None
                target, err = validate_ui_route(page_name, tab=tab_name)
                if not err and target:
                    box = "prompts-admin-box" if key in _PROMPTS_FOCUS_KEYS else "feature-settings-box" if key in {"设置", "系统设置"} else ""
                    extra_act = {"navigate": target, "focus_box": box} if box else None
                    return Tier0Match(
                        kind="nav",
                        reason="tier0_nav",
                        tool_name="ui_navigate",
                        label="切换前端视图",
                        page=page_name,
                        tab=tab_name,
                        target=target,
                        page_label=desc,
                        ui_action=extra_act,
                    )
                return None

        sym = ""
        m_lead_pfx = _STOCK_LEAD_PREFIX_RE.match(body)
        sym_body = m_lead_pfx.group(1).strip() if m_lead_pfx else body
        m_name_stk = _NAME_STOCK_NAV_BODY_RE.match(sym_body)
        if m_name_stk:
            raw_name = m_name_stk.group(1).strip()
            alias = resolve_company_alias(raw_name, company_names) or _COMMON_ZH.get(raw_name, "")
            if alias:
                sym = _valid_ticker(alias)
        if not sym:
            m_stk = _STOCK_NAV_BODY_RE.match(sym_body)
            if m_stk:
                sym = _valid_ticker(m_stk.group(1))
        if not sym and allow_natural_quote:
            m_zh_stk = _ZH_STOCK_NAV_BODY_RE.match(sym_body)
            if m_zh_stk:
                sym = _resolve_quote_symbol(m_zh_stk.group(1), company_names=company_names)
        if sym:
            return _make_stock_nav_match(sym)
        return None

    if allow_natural_quote and allow_bare_stock_nav:
        m_pfx_only = _STOCK_LEAD_PREFIX_RE.match(clean)
        if m_pfx_only:
            p_body = m_pfx_only.group(1).strip()
            p_sym = _resolve_quote_symbol(p_body, company_names=company_names)
            if not p_sym:
                m_ps = _STOCK_NAV_BODY_RE.match(p_body)
                p_sym = _valid_ticker(m_ps.group(1)) if m_ps else ""
            if p_sym:
                return _make_stock_nav_match(p_sym)

    if allow_natural_quote and allow_bare_stock_nav and clean not in _PAGE_NAV_KEYS:
        m_bare_tk = _BARE_TICKER_RE.match(clean)
        bare_sym = _valid_ticker(m_bare_tk.group(1)) if m_bare_tk else ""
        if not bare_sym and re.fullmatch(r"[\u4e00-\u9fff]{2,10}", clean):
            alias = resolve_company_alias(clean, company_names) or _COMMON_ZH.get(clean, "")
            bare_sym = _valid_ticker(alias) if alias else ""
        if bare_sym:
            return _make_stock_nav_match(bare_sym)

    m_q = _QUOTE_RE_A.match(clean) or _QUOTE_RE_B.match(clean)
    if m_q:
        sym = _resolve_quote_symbol(m_q.group(1), company_names=company_names)
        if not sym:
            return None
        return Tier0Match(
            kind="quote",
            reason="tier0_quote",
            tool_name="local_quote_snapshot",
            label="本地实时报价快照",
            symbol=sym,
        )

    if _OPEN_ORDERS_RE.match(clean):
        return Tier0Match(
            kind="open_orders",
            reason="tier0_open_orders",
            tool_name="open_orders",
            label="挂单与草稿",
        )

    if _WATCHLIST_RE.match(clean):
        return Tier0Match(
            kind="watchlist",
            reason="tier0_watchlist",
            tool_name="picks_and_watchlist",
            label="自选关注列表",
        )

    if _ALARMS_RE.match(clean):
        return Tier0Match(
            kind="alarms",
            reason="tier0_alarms",
            tool_name="risk_and_alarms",
            label="保证金安全垫与系统告警",
        )

    if _ACCOUNT_RE.match(clean):
        return Tier0Match(
            kind="account",
            reason="tier0_account",
            tool_name="account_overview",
            label="账户净值与持仓",
        )

    if _PICKS_RANK_RE.match(clean):
        return Tier0Match(
            kind="picks_rank",
            reason="tier0_picks_rank",
            tool_name="picks_screener_rank",
            label="大盘高波选股排行",
        )

    if _TRADES_SUMMARY_RE.match(clean):
        return Tier0Match(
            kind="trades_summary",
            reason="tier0_trades_summary",
            tool_name="trades_and_time_analytics",
            label="交易历史与最佳时间",
        )

    if _BOOKKEEPING_SUMMARY_RE.match(clean):
        return Tier0Match(
            kind="bookkeeping_summary",
            reason="tier0_bookkeeping_summary",
            tool_name="bookkeeping_and_subbook",
            label="多人记账与分账",
        )

    if _SYSTEM_PACING_RE.match(clean):
        return Tier0Match(
            kind="system_pacing",
            reason="tier0_system_pacing",
            tool_name="system_health_and_pacing",
            label="系统健康与行情线配额",
        )

    return None


def _finite(val: Any) -> float | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _fmt_num(val: Any, digits: int = 2) -> str:
    num = _finite(val)
    if num is None:
        return "无"
    return f"{num:,.{digits}f}"


def _fmt_ts(ts: Any) -> str:
    if isinstance(ts, datetime):
        return ts.strftime("%Y-%m-%d %H:%M:%S")
    return str(ts or "").strip()


def lookup_local_quote(engine: Any, symbol: str) -> dict[str, Any] | None:
    """纯本地读取内存报价/持仓市价/日 K 缓存，绝不调用 reqMktData；无数据返回 None。"""
    sym = normalize_symbol(symbol) or ""
    if not sym:
        return None
    try:
        connected = bool(engine.broker.is_connected())
    except Exception:
        connected = False

    q_obj = None
    try:
        quotes_idx = engine._quotes_indexed() if hasattr(engine, "_quotes_indexed") else {}
        q_obj = quotes_idx.get(sym) or quotes_idx.get(sym.replace(".", " ")) or quotes_idx.get(sym.replace(" ", "."))
    except Exception:
        q_obj = None

    ovn_obj = None
    try:
        ovn_idx = engine._overnight_indexed() if hasattr(engine, "_overnight_indexed") else {}
        ovn_obj = ovn_idx.get(sym) or ovn_idx.get(sym.replace(".", " "))
    except Exception:
        ovn_obj = None

    day_str = engine.clock.now_et().date().isoformat()
    data_dir = engine.cfg.data_dir

    last_px = _finite(getattr(q_obj, "last", None) if q_obj is not None else None)
    bid_px = _finite(getattr(q_obj, "bid", None) if q_obj is not None else None)
    ask_px = _finite(getattr(q_obj, "ask", None) if q_obj is not None else None)
    prev_close = _finite(getattr(q_obj, "close", None) if q_obj is not None else None)
    if prev_close is None or prev_close <= 0:
        prev_close = _finite(cached_bar_close(data_dir, sym, day_str))

    md_type = int(getattr(q_obj, "market_data_type", 0) or 0) if q_obj is not None else 0
    delayed = bool(getattr(q_obj, "delayed", False)) if q_obj is not None else False
    ts_str = _fmt_ts(getattr(q_obj, "ts", None) if q_obj is not None else None)

    price_source = ""
    if last_px is not None and last_px > 0:
        if not connected:
            price_source = "断线前内存缓存"
        elif md_type == 2:
            price_source = "冻结报价"
        elif delayed or md_type in (3, 4):
            price_source = "延迟报价"
        else:
            price_source = "实时报价"
    else:
        ovn_last = _finite(getattr(ovn_obj, "last", None) if ovn_obj is not None else None)
        if ovn_last is not None and ovn_last > 0:
            last_px = ovn_last
            price_source = "夜盘报价" if connected else "断线前夜盘缓存"
            ts_str = _fmt_ts(getattr(ovn_obj, "ts", None))
        else:
            # 3) 优先检查 broker.detail_state(sym) 内存个股详情缓存（零网络）
            detail_px = None
            detail_ts = ""
            detail_src = "个股详情缓存"
            try:
                d_state = engine.broker.detail_state(sym) if callable(getattr(engine.broker, "detail_state", None)) else None
                if isinstance(d_state, dict):
                    dq = d_state.get("quote") or {}
                    detail_px = _finite(dq.get("last"))
                    raw_last_ts = dq.get("last_ts")
                    if isinstance(raw_last_ts, (int, float)) and raw_last_ts > 0:
                        detail_ts = datetime.fromtimestamp(float(raw_last_ts)).strftime("%Y-%m-%d %H:%M:%S")
                    elif raw_last_ts:
                        detail_ts = _fmt_ts(raw_last_ts)
                    else:
                        detail_ts = _fmt_ts(dq.get("ts") or dq.get("updated_at"))
                    if not detail_ts and d_state.get("quote_at"):
                        qa = d_state.get("quote_at")
                        detail_ts = (
                            datetime.fromtimestamp(float(qa)).strftime("%Y-%m-%d %H:%M:%S")
                            if isinstance(qa, (int, float)) and qa > 0
                            else _fmt_ts(qa)
                        )
                        if detail_ts:
                            detail_src = "个股详情缓存（缓存更新时间）"
                    if detail_px is None or detail_px <= 0:
                        dbars = d_state.get("bars") or []
                        if dbars and isinstance(dbars[-1], dict):
                            detail_px = _finite(dbars[-1].get("close"))
                            detail_ts = _fmt_ts(dbars[-1].get("date") or dbars[-1].get("time"))
                            detail_src = "个股详情缓存"
            except Exception:
                detail_px = None
            if detail_px is not None and detail_px > 0:
                last_px = detail_px
                price_source = detail_src
                ts_str = detail_ts or "时点未知"
            else:
                bar_px_raw, bar_dt = cached_last_close_with_date(data_dir, sym)
                bar_px = _finite(bar_px_raw)
                if bar_px is not None and bar_px > 0:
                    last_px = bar_px
                    price_source = "离线日 K 收盘参考"
                    ts_str = bar_dt or "日期未知"
                else:
                    try:
                        pos_list = list(engine.broker.positions()) if connected else []
                    except Exception:
                        pos_list = []
                    for pos in pos_list:
                        if (normalize_symbol(getattr(pos, "symbol", None)) or "") == sym:
                            p_px = _finite(getattr(pos, "market_price", None))
                            if p_px is not None and p_px > 0:
                                last_px = p_px
                                price_source = "持仓市价缓存"
                                ts_str = _fmt_ts(getattr(pos, "updated_at", None)) or day_str
                                break

    if last_px is None or last_px <= 0:
        return None

    chg_pct = ((last_px - prev_close) / prev_close * 100.0) if (prev_close and prev_close > 0) else None
    return {
        "symbol": sym,
        "last": last_px,
        "prev_close": prev_close,
        "chg_pct": chg_pct,
        "bid": bid_px if bid_px and bid_px > 0 else None,
        "ask": ask_px if ask_px and ask_px > 0 else None,
        "price_source": price_source,
        "timestamp": ts_str or day_str,
        "connected": connected,
    }


def is_locally_known_symbol(engine: Any, symbol: str) -> bool:
    """纯本地只读核验标的代码是否在已知权威股票池/持仓/关注/缓存中，零网络请求。"""
    sym = normalize_symbol(symbol) or ""
    if not sym:
        return False
    broker = getattr(engine, "broker", None)
    if broker is not None:
        try:
            st = broker.detail_state(sym) if callable(getattr(broker, "detail_state", None)) else None
            if isinstance(st, dict):
                cerr = str(st.get("contract_error") or "")
                berr = str(st.get("bars_error") or "")
                if ("No security definition" in cerr or "No security definition" in berr) and not (st.get("bars") or []):
                    return False
        except Exception:
            pass
    cfg = getattr(engine, "cfg", None)
    cpath = getattr(cfg, "company_names_path", None)
    names = cached_company_names(cpath) or {}
    if sym in names or sym.replace(".", " ") in names or sym.replace(" ", ".") in names:
        return True
    try:
        picks = load_stock_picks(getattr(cfg, "stock_picks_path", None)) or {}
        for row in (picks.get("picks") or picks.get("items") or picks.get("rows") or []):
            if isinstance(row, dict) and (normalize_symbol(row.get("symbol")) or "") == sym:
                return True
    except Exception:
        pass
    data_dir = getattr(cfg, "data_dir", None)
    if data_dir is not None:
        try:
            for row in load_members(manual_path(data_dir)) or []:
                if isinstance(row, dict) and (normalize_symbol(row.get("symbol")) or "") == sym:
                    return True
        except Exception:
            pass
        try:
            px = cached_last_close(data_dir, sym)
            if px is not None and float(px) > 0:
                return True
        except Exception:
            pass
    try:
        wl = engine.watchlist_public() if callable(getattr(engine, "watchlist_public", None)) else {}
        for raw_s in (wl.get("symbols") or []):
            if (normalize_symbol(raw_s) or "") == sym:
                return True
    except Exception:
        pass
    if broker is not None:
        for fn_name in ("quotes", "positions", "open_orders"):
            fn = getattr(broker, fn_name, None)
            if not callable(fn):
                continue
            try:
                for item in fn() or []:
                    item_sym = item.get("symbol") if isinstance(item, dict) else getattr(item, "symbol", None)
                    if (normalize_symbol(item_sym) or "") == sym:
                        return True
            except Exception:
                continue
    return False


def can_handle_tier0_match(engine: Any, match: Tier0Match | None) -> bool:
    """二次确认是否可在 Tier-0 完结（查现价无本地数据或跳未知代码时返回 False 放行模型）。"""
    if match is None:
        return False
    if match.kind == "quote":
        return lookup_local_quote(engine, match.symbol) is not None
    if match.kind == "nav" and match.page == "stock":
        return is_locally_known_symbol(engine, match.symbol)
    return True


def _sse_json(payload: dict[str, Any]) -> str:
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def _format_quote_md(q: dict[str, Any]) -> str:
    chg_txt = f"{q['chg_pct']:+.2f}%" if q.get("chg_pct") is not None else "--"
    bid_txt = _fmt_num(q.get("bid")) if q.get("bid") is not None else "--"
    ask_txt = _fmt_num(q.get("ask")) if q.get("ask") is not None else "--"
    conn_note = "" if q.get("connected") else "（当前未连接 Gateway）"
    return (
        f"**{q['symbol']}** 现价 **${_fmt_num(q['last'])}**（{chg_txt}）\n"
        f"- 来源：`{q['price_source']}` · 时点：`{q['timestamp']}`{conn_note}\n"
        f"- 盘口：买一 `{bid_txt}` / 卖一 `{ask_txt}`"
    )


def _format_account_md(ov: dict[str, Any]) -> str:
    pnl = ov.get("pnl") or {}
    conn = bool(ov.get("connected"))
    acct = sanitize_ai_text(ov.get("account_masked") or "未知", max_len=32)
    if not conn:
        return f"当前未连接 IB Gateway（账户 `{acct}`），净值与保证金实时数值未知。"
    pos_cnt = len(ov.get("positions") or [])
    cush = _finite(pnl.get("cushion"))
    cush_txt = f"{cush * 100:.2f}%" if cush is not None else "--"
    return (
        f"**账户快照（`{acct}`）**\n\n"
        f"| 指标 | 数值 |\n|---|---|\n"
        f"| 净清算价值 (NLV) | ${_fmt_num(pnl.get('net_liquidation'))} |\n"
        f"| 当日盈亏 | ${_fmt_num(pnl.get('daily'))} |\n"
        f"| 浮动盈亏 | ${_fmt_num(pnl.get('unrealized'))} |\n"
        f"| 距强平 | ${_fmt_num(pnl.get('excess_liquidity'))} |\n"
        f"| 保证金安全垫 | {cush_txt}（{pnl.get('severity_level') or 'normal'}） |\n"
        f"| 当前持仓数 | {pos_cnt} 条 |"
    )


def _format_alarms_md(data: dict[str, Any]) -> str:
    margin = data.get("margin") or {}
    cush = _finite(margin.get("cushion"))
    cush_txt = f"{cush * 100:.2f}%" if cush is not None else "未知"
    conn_txt = "已连接" if data.get("connected") else "未连接（实时值未知）"
    lines = [
        f"**风控与保证金告警**（{conn_txt} · 严重度 `{margin.get('severity_level') or 'unknown'}` · 安全垫 `{cush_txt}`）"
    ]
    alarms = data.get("alarms") or []
    hints = data.get("hints") or []
    if not alarms and not hints:
        lines.append("- 当前无活跃告警记录。" if data.get("connected") else "- 本地无告警记录，但当前未连接，无法确认实时风险状态。")
    else:
        for item in alarms[:8]:
            prefix = "🔴 严重" if item.get("severe") else "🟠 告警"
            lines.append(f"- {prefix}：{sanitize_ai_text(item.get('message') or '', max_len=180)}")
        for item in hints[:4]:
            lines.append(f"- ℹ 提示：{sanitize_ai_text(item.get('message') or '', max_len=180)}")
    return "\n".join(lines)


def _format_picks_rank_md(data: dict[str, Any]) -> str:
    rows = data.get("rows") or []
    if not rows:
        return f"当前选股池暂无满足 `{data.get('preset')}` 口径的标的数据（缺失指标剔除 {data.get('missing_metric_count', 0)} 只）。"
    lines = [
        f"**大盘高波选股排行 Top {len(rows)}**（`as_of: {data.get('as_of')}` · 排序 `{data.get('sort_by')}` · 缺失剔除 {data.get('missing_metric_count', 0)} 只）\n",
        "| # | 代码 | 现价 | 涨跌% | 20日ADR% | rVol | IV Rank | RS | 市值(亿$) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        chg_str = f"{r['chg_pct']:+.2f}%" if r.get("chg_pct") is not None else "--"
        iv_rank_str = _fmt_num(r.get("iv_rank"), 1) if r.get("iv_rank") is not None else "--"
        rs_str = _fmt_num(r.get("rs"), 0) if r.get("rs") is not None else "--"
        mcap_str = _fmt_num(r.get("mcap_yi"), 0) if r.get("mcap_yi") is not None else "--"
        lines.append(
            f"| {r['rank']} | {r['symbol']} | ${_fmt_num(r.get('last'))} | "
            f"{chg_str} | "
            f"{_fmt_num(r.get('adr20'))}% | {_fmt_num(r.get('rvol'))} | "
            f"{iv_rank_str} | {rs_str} | {mcap_str} |"
        )
    return "\n".join(lines)


def stream_tier0_reply(
    match: Tier0Match,
    *,
    prompt: str,
    engine: Any,
    news_service: Any = None,
    session_id: str = "",
    auto_pinned_cloud: bool = False,
) -> Iterator[str]:
    """同步 SSE 生成器：执行只读工具、原子落盘整轮会话并失效内存历史缓存。"""
    clean_prompt = str(prompt or "").strip()
    sid = str(session_id or "").strip()
    if not sid:
        sid = "gm_" + secrets.token_hex(10)
    run_id = "t0_" + secrets.token_hex(8)

    ui_nav_target = ""
    ui_action_payload: dict[str, Any] | None = None
    reply_md = ""
    tool_ok = True
    tool_args: dict[str, Any] = {}
    tool_res: dict[str, Any] = {}

    if match.kind == "nav":
        ui_nav_target = match.target
        if isinstance(match.ui_action, dict) and "_ui_control_req" in match.ui_action:
            from ibkr_engine.ai_ui_catalog import validate_and_authorize_ui_control

            req = match.ui_action["_ui_control_req"]
            res, ev = validate_and_authorize_ui_control(
                engine,
                str(req.get("action_id") or ""),
                req.get("params") if isinstance(req.get("params"), dict) else {},
                channel="tier0",
            )
            tool_ok = bool(res.get("ok"))
            tool_args = dict(req)
            tool_res = dict(res)
            if tool_ok and ev is not None:
                ui_action_payload = {k: v for k, v in ev.items() if k != "type"}
                reply_md = f"已执行：**{match.page_label}**。"
            else:
                reply_md = str(res.get("error") or "界面操控未执行")
        elif isinstance(match.ui_action, dict) and match.ui_action:
            ui_action_payload = dict(match.ui_action)
            if ui_nav_target and "navigate" not in ui_action_payload:
                ui_action_payload["navigate"] = ui_nav_target
            tool_args = dict(ui_action_payload)
            tool_res = {"ok": True, **ui_action_payload}
            reply_md = (
                f"已切至 **{match.page_label}**（`{ui_nav_target}`）。"
                if ui_nav_target
                else f"已执行：**{match.page_label}**。"
            )
        else:
            tool_args = {"page": match.page, "symbol": match.symbol, "tab": match.tab}
            tool_res = {"ok": True, "navigated_to": ui_nav_target}
            reply_md = f"已切至 **{match.page_label}**（`{ui_nav_target}`）。"
        record_tool_audit(
            engine,
            run_id=run_id,
            session_id=sid,
            provider="tier0",
            tool_name=match.tool_name or "ui_navigate",
            ok=tool_ok,
            args=tool_args,
            result=tool_res,
        )
    elif match.kind == "quote":
        q_info = lookup_local_quote(engine, match.symbol)
        if q_info is None:
            yield _sse_json({"type": "error", "error": f"本地暂无 {match.symbol} 报价缓存"})
            yield _sse_json({"type": "done"})
            return
        tool_args = {"symbol": match.symbol}
        tool_res = {"ok": True, "symbol": match.symbol, "price_source": q_info["price_source"]}
        reply_md = _format_quote_md(q_info)
        record_tool_audit(
            engine,
            run_id=run_id,
            session_id=sid,
            provider="tier0",
            tool_name=match.tool_name,
            ok=True,
            args=tool_args,
            result=tool_res,
        )
    elif match.kind == "account":
        res = exec_ai_tool(
            engine,
            news_service,
            None,
            run_id,
            "account_overview",
            {},
            session_id=sid,
            provider="tier0",
            allowed_tools=TIER0_ALLOWED_TOOLS,
        )
        tool_ok = bool(res.get("ok", True))
        reply_md = _format_account_md(res) if tool_ok else str(res.get("error") or "读取账户失败")
    elif match.kind == "alarms":
        res = exec_ai_tool(
            engine,
            news_service,
            None,
            run_id,
            "risk_and_alarms",
            {"include_hints": True, "only_active": False},
            session_id=sid,
            provider="tier0",
            allowed_tools=TIER0_ALLOWED_TOOLS,
        )
        tool_ok = bool(res.get("ok", True))
        reply_md = _format_alarms_md(res) if tool_ok else str(res.get("error") or "读取告警失败")
    elif match.kind == "open_orders":
        res = exec_ai_tool(engine, news_service, None, run_id, "open_orders", {}, session_id=sid, provider="tier0", allowed_tools=TIER0_ALLOWED_TOOLS)
        tool_ok = bool(res.get("ok", True))
        ords = res.get("open_orders") or []
        if not ords:
            reply_md = "当前无未成交活动挂单。"
        else:
            lines = [f"**当前活动挂单（{len(ords)} 笔）**"]
            for o in ords[:12]:
                lines.append(f"- #{o.get('ib_order_id') or o.get('perm_id')} `{o.get('symbol')}` {o.get('side')} {o.get('remaining') or o.get('qty')} @ {o.get('limit_price') or o.get('order_type')}（{o.get('status')}）")
            reply_md = "\n".join(lines)
    elif match.kind == "watchlist":
        res = exec_ai_tool(engine, news_service, None, run_id, "picks_and_watchlist", {}, session_id=sid, provider="tier0", allowed_tools=TIER0_ALLOWED_TOOLS)
        tool_ok = bool(res.get("ok", True))
        syms = res.get("watchlist_symbols") or []
        reply_md = f"**自选关注（{len(syms)} 只）**：{'、'.join(syms[:30])}" if syms else "当前自选关注列表为空。"
    elif match.kind == "trades_summary":
        is_best = "最佳" in clean_prompt
        if "今日" in clean_prompt or "今天" in clean_prompt or "当天" in clean_prompt:
            preset_q = "today"
        elif "本周" in clean_prompt or "这周" in clean_prompt:
            preset_q = "week"
        elif "本月" in clean_prompt or "这月" in clean_prompt:
            preset_q = "month"
        else:
            preset_q = "month"
        res = exec_ai_tool(engine, news_service, None, run_id, "trades_and_time_analytics", {"mode": "best_time" if is_best else "trades", "preset": preset_q}, session_id=sid, provider="tier0", allowed_tools=TIER0_ALLOWED_TOOLS)
        tool_ok = bool(res.get("ok", True))
        sm = res.get("summary") or {}
        st = res.get("stats") or {}
        cnt = f"平仓 {sm.get('closed_count', 0)} 笔" if is_best else f"共 {res.get('total_orders', st.get('order_count', 0))} 笔"
        top, hour = res.get("best_session") or {}, res.get("best_hour") or {}
        when = f"，最好的时段是{top['label']}（{top['range_et']}，${_fmt_num(top['net_pnl_usd'])}）" if top.get("net_pnl_usd", 0) > 0 else ""
        when += f"，最好的整点是 {hour['label']}" if when and hour.get("net_pnl_usd", 0) > 0 else ""
        pnl_v = sm.get("net_pnl_usd") if sm.get("net_pnl_usd") is not None else sm.get("realized_pnl_usd")
        pnl_txt = f"${_fmt_num(pnl_v)}" if pnl_v is not None else "不可用"
        reply_md = f"**{'美东最佳交易时间' if is_best else '交易历史汇总'}**（{res.get('start_date')} ~ {res.get('end_date')}）：{cnt}，已实现净盈亏 {pnl_txt}{when}。" if tool_ok else str(res.get("error") or "查询失败")
    elif match.kind == "bookkeeping_summary":
        is_sub = "分账" in clean_prompt
        res = exec_ai_tool(engine, news_service, None, run_id, "bookkeeping_and_subbook", {"mode": "subbook" if is_sub else "bookkeeping"}, session_id=sid, provider="tier0", allowed_tools=TIER0_ALLOWED_TOOLS)
        tool_ok = bool(res.get("ok", True))
        if is_sub:
            tot = res.get("total") or {}
            rpnl = tot.get("net_pnl_usd") if tot.get("net_pnl_usd") is not None else tot.get("trade_net_pnl_usd")
            rpnl_txt = f"${_fmt_num(rpnl)}" if rpnl is not None else "不可用"
            reply_md = f"**分账子账本**（{res.get('start_date')} ~ {res.get('end_date')}）：整户净盈亏 {rpnl_txt}，结算记录 {res.get('settlements_count', 0)} 笔。"
        else:
            sm = res.get("summary") or {}
            net_v = sm.get("combined_net_usd") if sm.get("combined_net_usd") is not None else sm.get("manual_net_usd")
            net_txt = f"${_fmt_num(net_v)}" if net_v is not None else "不可用"
            reply_md = f"**独立多人记账汇总**（{res.get('start_date')} ~ {res.get('end_date')}）：记录 {res.get('entries_count', 0)} 笔，综合净额 {net_txt}。"
    elif match.kind == "system_pacing":
        res = exec_ai_tool(engine, news_service, None, run_id, "system_health_and_pacing", {}, session_id=sid, provider="tier0", allowed_tools=TIER0_ALLOWED_TOOLS)
        tool_ok = bool(res.get("ok", True))
        ml = res.get("market_lines") or {}
        ah = res.get("api_health") or {}
        ver = res.get("version") or {}
        ah_status = str(ah.get("status") or "").strip() or "未知"
        pause_txt = "已暂停" if res.get("paused") else "运行中"
        reply_md = f"**系统健康与行情线配额**（{ver.get('display') or ver.get('version') or '--'}）：Gateway `{'已连接' if res.get('connected') else '未连接'}` · 引擎 `{pause_txt}` · 行情线占用 `{ml.get('used', ml.get('total', '--'))}` · API 状态 `{ah_status}`。"
    elif match.kind == "picks_rank":
        res = exec_ai_tool(
            engine,
            news_service,
            None,
            run_id,
            "picks_screener_rank",
            {"preset": "high_vol_large_cap", "sort_by": "adr20", "limit": 10},
            session_id=sid,
            provider="tier0",
            allowed_tools=TIER0_ALLOWED_TOOLS,
        )
        tool_ok = bool(res.get("ok", True))
        reply_md = _format_picks_rank_md(res) if tool_ok else str(res.get("error") or "读取选股排行失败")

    store = getattr(engine, "store", None)
    conn = getattr(store, "conn", None)
    clock = getattr(engine, "clock", None)
    if conn is not None and clock is not None:
        try:
            append_ai_turn(
                conn,
                clock,
                sid,
                clean_prompt,
                reply_md,
                provider="tier0",
                tools=[{"tool": match.tool_name, "label": match.label}],
            )
            invalidate_gemini_thread(sid)
        except Exception as exc:
            yield _sse_json({"type": "error", "error": f"Tier-0 会话持久化失败，操作已中止：{str(exc)[:100]}"})
            yield _sse_json({"type": "done"})
            return

    yield _sse_json(
        {
            "type": "route",
            "provider": "tier0",
            "target": "tier0",
            "reason": match.reason,
            "pinned_cloud": bool(auto_pinned_cloud),
        }
    )
    yield _sse_json({"type": "thread", "thread_id": sid, "session_id": sid, "target": "tier0"})
    yield _sse_json({"type": "tool_done", "tool": match.tool_name, "label": match.label})
    if ui_action_payload and tool_ok:
        yield _sse_json({"type": "ui_action", **ui_action_payload})
    elif ui_nav_target and tool_ok:
        yield _sse_json({"type": "ui_action", "navigate": ui_nav_target})
    yield _sse_json({"type": "message", "text": reply_md})
    yield _sse_json({"type": "done"})
