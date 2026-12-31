"""合天全站非下单界面操作单一真源注册表与统一校验网关（ADR-0025）。

安全铁律：
1. 纯静态声明与白名单校验模块，严禁导入 trading.* 或触碰任何下单/改撤/平仓提交入口。
2. 全部 16 项一期动作均限定为 `safety_level="pure_ui"`（零 SQLite 业务写盘、零 IBKR 写请求）。
3. 全局总开关 `IBKR_AI_UI_CONTROL_ENABLED` 由本模块统一判定，全 6 条通道共用 `validate_and_authorize_ui_control`。
4. 预留 `doc_title`、`highlight_target`（仅供三期只读高亮，严禁 handler 模拟点击）、`narration_tpl` 支撑三期一源四用。
"""

from __future__ import annotations

import math
import os
import re
import secrets
from typing import Any

from ibkr_engine import ai_ui_auto_trade as auto_trade_ui, ai_ui_transfer as transfer_ui
from ibkr_engine.stock_detail import normalize_symbol

PHASE1_SCOPES: frozenset[str] = frozenset({"global", "list", "stock_chart", "options", "ledger_news"})
PHASE2_SCOPES: frozenset[str] = frozenset({"orders_view", "returns_deep", "bookkeeping_modal", "status_cards", "auto_trade"})
ALL_SCOPES: frozenset[str] = PHASE1_SCOPES | PHASE2_SCOPES

PALETTE_CHOICES: tuple[str, ...] = ("dark", "warm", "slate", "sage", "classic")
LAYOUT_TARGETS: tuple[str, ...] = ("sidebar", "inspector", "search", "notices", "ai_panel")
LAYOUT_MODES: tuple[str, ...] = (
    "open",
    "close",
    "toggle",
    "new_chat",
    "wide_on",
    "wide_off",
    "toggle_wide",
    "open_prompts",
    "close_prompts",
    "tts_on",
    "tts_off",
    "collapse_sheet",
    "open_history",
    "close_history",
    "toggle_history",
    "clear_recent",
)
FOCUS_BOX_CHOICES: tuple[str, ...] = (
    "api-health-box",
    "ai-audit-box",
    "order-presets-box",
    "owner-settings-box",
    "prompts-admin-box",
    "version-info-box",
    "presets-box",
    "version-box",
)
LIST_PAGES: tuple[str, ...] = ("positions", "picks", "follow", "screener")
EXPORT_LIST_PAGES: tuple[str, ...] = ("positions", "orders", "picks", "follow", "screener")
SORT_DIR_CHOICES: tuple[str, ...] = ("desc", "asc", "none")
VIEW_MODE_CHOICES: tuple[str, ...] = ("table", "grid")
GRID_LAYOUT_CHOICES: tuple[int, ...] = (1, 2, 4, 6, 9)
GRID_STEP_CHOICES: tuple[str, ...] = ("prev", "next", "cycle_layout")
LIST_SEGMENT_CHOICES: tuple[str, ...] = ("all", "stock", "option")
LIST_GROUP_BY_CHOICES: tuple[str, ...] = ("flat", "underlying")

# 与 desk-stock-view.js:5 STOCK_PANE_TABS = ["图表", "期权链", "今日", "财务", "估值", "档案", "简况"] 严格 1:1 映射
STOCK_TAB_CHOICES: tuple[str, ...] = ("chart", "options", "today", "financials", "valuation", "profile", "summary")
STOCK_TAB_ALIAS_TO_CANON: dict[str, str] = {
    "chart": "chart",
    "图表": "chart",
    "k线": "chart",
    "走势": "chart",
    "options": "options",
    "option": "options",
    "期权": "options",
    "期权链": "options",
    "today": "today",
    "今日": "today",
    "资讯": "today",
    "financials": "financials",
    "财务": "financials",
    "财报": "financials",
    "valuation": "valuation",
    "估值": "valuation",
    "profile": "profile",
    "档案": "profile",
    "公司档案": "profile",
    "summary": "summary",
    "简况": "summary",
    "概况": "summary",
}

CHART_PERIOD_CHOICES: tuple[str, ...] = (
    "intraday",
    "d5",
    "day",
    "week",
    "month",
    "quarter",
    "year",
    "1min",
    "2min",
    "3min",
    "5min",
    "10min",
    "15min",
    "30min",
    "60min",
)
CHART_OVERLAY_CHOICES: tuple[str, ...] = ("ma", "ema", "boll", "none")
CHART_SUB_CHOICES: tuple[str, ...] = ("vol", "macd", "kdj", "rsi", "none")
CHART_STYLE_CHOICES: tuple[str, ...] = ("auto", "candle", "hollow", "ohlc", "line", "area")
CHART_RANGE_CHOICES: tuple[str, ...] = ("5d", "1m", "3m", "6m", "ytd", "1y", "2y", "5y", "all")

OPTION_SIDE_CHOICES: tuple[str, ...] = ("all", "call", "put")
RETURNS_TAB_CHOICES: tuple[str, ...] = ("pnl", "daily", "positions", "symbol", "fills", "best_time")
RETURNS_PRESET_CHOICES: tuple[str, ...] = ("today", "month", "quarter", "all", "custom")
RETURNS_SESSION_CHOICES: tuple[str, ...] = ("all", "pre", "open_1h", "midday", "power_hour", "after", "overnight")
RETURNS_CHART_MODE_CHOICES: tuple[str, ...] = ("total", "realized", "cum", "daily")

BOOKKEEPING_TAB_CHOICES: tuple[str, ...] = ("gl", "journal")
BOOKKEEPING_PRESET_CHOICES: tuple[str, ...] = ("today", "month", "quarter", "year", "all", "custom")
NEWS_BUCKET_CHOICES: tuple[str, ...] = ("all", "important", "macro", "position", "watch")

# 二期 4 大长尾域闭合枚举
ORDER_MODE_CHOICES: tuple[str, ...] = ("active", "archive", "fills")
ORDER_STATUS_CHOICES: tuple[str, ...] = (
    "all",
    "submitted",
    "presubmitted",
    "pendingsubmit",
    "pendingcancel",
    "inactive",
    "partial",
    "filled",
    "cancelled",
)
ORDER_SOURCE_CHOICES: tuple[str, ...] = ("all", "ai", "panel", "external_tws")
RETURNS_TIME_BASIS_CHOICES: tuple[str, ...] = ("entry", "exit")
BK_ENTRY_TYPE_CHOICES: tuple[str, ...] = ("operating_expense", "broker_cost", "payout")
BK_CURRENCY_CHOICES: tuple[str, ...] = ("usd", "hkd", "cny")
STATUS_AUDIT_TAB_CHOICES: tuple[str, ...] = ("tools", "routes")
STATUS_PROMPTS_TAB_CHOICES: tuple[str, ...] = ("prompts", "ibkr")
STATUS_CHANGELOG_CHOICES: tuple[str, ...] = ("open", "close", "toggle")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EXPIRY_RE = re.compile(r"^(?:20\d{6}|nearest|next)$")
_COL_TOKEN_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,40}$")
_SAFE_TOKEN_RE = re.compile(r"^[\u4e00-\u9fa5a-zA-Z0-9_.\-\s]{1,40}$")
_SYM_RE = re.compile(r"^[A-Z][A-Z0-9.]{0,14}$")


UI_CONTROL_CATALOG: tuple[dict[str, Any], ...] = (
    # ---------------- 域 1：global（全局外壳与外观，4 项） ----------------
    {
        "action_id": "global.set_theme",
        "scope": "global",
        "target_pages": ("all",),
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "切换全站护眼配色主题",
        "highlight_target": "#theme-toggle",
        "narration_tpl": "点击右上角配色菜单，可将界面切换为夜间深色或暖纸等护眼主题。",
        "params_schema": {
            "palette": {"type": "enum", "choices": PALETTE_CHOICES, "required": True},
        },
        "require_any": (),
    },
    {
        "action_id": "global.set_layout",
        "scope": "global",
        "target_pages": ("all",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "控制侧边栏、检视坞、全局搜索、提醒抽屉与 AI 面板",
        "highlight_target": "#btn-side",
        "narration_tpl": "可通过顶栏快捷按钮收起展开侧边栏、右侧行情检视坞或呼出全局搜索与提醒。",
        "params_schema": {
            "target": {"type": "enum", "choices": LAYOUT_TARGETS, "required": True},
            "mode": {"type": "enum", "choices": LAYOUT_MODES, "required": True},
            "query": {"type": "token", "max_len": 32},
        },
        "require_any": (),
    },
    {
        "action_id": "global.refresh_view",
        "scope": "global",
        "target_pages": ("all",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "刷新当前视图数据",
        "highlight_target": "#btn-refresh",
        "narration_tpl": "点击刷新按钮可立即同步当前页面的最新只读视图数据。",
        "params_schema": {},
        "require_any": (),
    },
    {
        "action_id": "global.focus_section",
        "scope": "global",
        "target_pages": ("status",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "定位状态页指定设置卡片",
        "highlight_target": "#page-status",
        "narration_tpl": "进入状态页后可快速定位到归属管理、提示词与翻译、下单预设或版本卡片。",
        "params_schema": {
            "box_id": {"type": "enum", "choices": FOCUS_BOX_CHOICES, "required": True},
        },
        "require_any": (),
    },
    # ---------------- 域 2：list（统一列表与多图网格，5 项） ----------------
    {
        "action_id": "list.set_sort",
        "scope": "list",
        "target_pages": LIST_PAGES,
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "按列排序持仓、选股或关注列表",
        "highlight_target": "#desk-tbl thead, #books-tbl thead",
        "narration_tpl": "点击表头或语音指定列名与升序降序，可即时重排当前持仓或选股列表。",
        "params_schema": {
            "column": {"type": "col_token", "required": True},
            "direction": {"type": "enum", "choices": SORT_DIR_CHOICES, "required": True},
            "page": {"type": "enum", "choices": LIST_PAGES},
        },
        "require_any": (),
    },
    {
        "action_id": "list.set_columns",
        "scope": "list",
        "target_pages": LIST_PAGES,
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "切换列预设或打开列管理弹窗",
        "highlight_target": "[data-ai-action='list.set_columns']",
        "narration_tpl": "打开列管理或切换预设方案，可快速定制列表展示的核心行情与盈亏列。",
        "params_schema": {
            "preset": {"type": "col_token"},
            "open_modal": {"type": "bool"},
            "page": {"type": "enum", "choices": LIST_PAGES},
        },
        "require_any": ("preset", "open_modal"),
    },
    {
        "action_id": "list.set_view_mode",
        "scope": "list",
        "target_pages": LIST_PAGES,
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "切换列表视图与多图网格视图",
        "highlight_target": "[data-ai-action='list.set_view_mode']",
        "narration_tpl": "在持仓、选股或关注页可一键切换明细列表与多图宫格看盘模式，并同步调整网格布局、翻页与周期。",
        "params_schema": {
            "view_mode": {"type": "enum", "choices": VIEW_MODE_CHOICES},
            "period": {"type": "enum", "choices": CHART_PERIOD_CHOICES},
            "grid_layout": {"type": "int_choices", "choices": GRID_LAYOUT_CHOICES},
            "grid_step": {"type": "enum", "choices": GRID_STEP_CHOICES},
            "grid_source": {"type": "col_token"},
            "page": {"type": "enum", "choices": LIST_PAGES},
        },
        "require_any": ("view_mode", "period", "grid_layout", "grid_step", "grid_source"),
    },
    {
        "action_id": "list.set_filter",
        "scope": "list",
        "target_pages": LIST_PAGES,
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "筛选持仓或选股分组、分段与关键词或清空筛选",
        "highlight_target": "#desk-filter, #books-q",
        "narration_tpl": "通过顶部筛选条可按正股/期权分段、逐笔/合并或关键词过滤列表，随时一键清空恢复全量视图。",
        "params_schema": {
            "query": {"type": "token", "max_len": 32},
            "clear": {"type": "bool"},
            "segment": {"type": "enum", "choices": LIST_SEGMENT_CHOICES},
            "group_by": {"type": "enum", "choices": LIST_GROUP_BY_CHOICES},
            "page": {"type": "enum", "choices": LIST_PAGES},
        },
        "require_any": ("query", "clear", "segment", "group_by"),
    },
    {
        "action_id": "list.export_csv",
        "scope": "list",
        "target_pages": EXPORT_LIST_PAGES,
        "safety_level": "pure_ui",
        "ui_side_effect": "export",
        "doc_title": "导出当前持仓、挂单或选股列表 CSV",
        "highlight_target": "[data-ai-action='list.export_csv']",
        "narration_tpl": "点击导出按钮即可将当前筛选后的持仓、挂单或选股列表保存为本地 CSV 文件。",
        "params_schema": {
            "page": {"type": "enum", "choices": EXPORT_LIST_PAGES},
        },
        "require_any": (),
    },
    # ---------------- 域 3：stock_chart（个股 7 页签与 K 线图表，2 项） ----------------
    {
        "action_id": "stock.switch_tab",
        "scope": "stock_chart",
        "target_pages": ("stock",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "切换个股详情 7 大子页签",
        "highlight_target": "#s-tabs",
        "narration_tpl": "在个股详情页顶部可在图表、期权链、今日、财务、估值、档案与简况之间秒切。",
        "params_schema": {
            "tab": {"type": "enum", "choices": STOCK_TAB_CHOICES, "required": True},
            "symbol": {"type": "symbol"},
        },
        "require_any": (),
    },
    {
        "action_id": "chart.set_config",
        "scope": "stock_chart",
        "target_pages": ("stock",),
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "调整 K 线周期、主副图指标与图型参数",
        "highlight_target": "#big-chart",
        "narration_tpl": "在主图工具栏可组合调整周期、均线/布林带叠加、MACD/RSI/KDJ/成交量副图及蜡烛样式。",
        "params_schema": {
            "period": {"type": "enum", "choices": CHART_PERIOD_CHOICES},
            "overlay": {"type": "enum", "choices": CHART_OVERLAY_CHOICES},
            "sub": {"type": "enum", "choices": CHART_SUB_CHOICES},
            "style": {"type": "enum", "choices": CHART_STYLE_CHOICES},
            "log_scale": {"type": "bool"},
            "rth_only": {"type": "bool"},
            "show_bands": {"type": "bool"},
            "show_holdings": {"type": "bool"},
            "simple_mode": {"type": "bool"},
            "reset_zoom": {"type": "bool"},
            "symbol": {"type": "symbol"},
        },
        "require_any": (
            "period",
            "overlay",
            "sub",
            "style",
            "log_scale",
            "rth_only",
            "show_bands",
            "show_holdings",
            "simple_mode",
            "reset_zoom",
        ),
    },
    # ---------------- 域 4：options（期权链检视，1 项） ----------------
    {
        "action_id": "options.set_filter",
        "scope": "options",
        "target_pages": ("stock",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "筛选期权链到期日、看涨看跌侧与平值居中",
        "highlight_target": "#s-info .oc-wrap",
        "narration_tpl": "在期权链页签可切换目标到期日、仅看 Call 或 Put 侧，并一键居中回到平值档位。",
        "params_schema": {
            "expiry": {"type": "expiry"},
            "side": {"type": "enum", "choices": OPTION_SIDE_CHOICES},
            "center_atm": {"type": "bool"},
            "strike": {"type": "positive_num"},
            "window_size": {"type": "int", "min": 6, "max": 30},
            "symbol": {"type": "symbol"},
        },
        "require_any": ("expiry", "side", "center_atm", "strike", "window_size"),
    },
    # ---------------- 域 5：ledger_news（报告 / 记账 / 新闻高频筛选与播报，4 项） ----------------
    {
        "action_id": "returns.set_view",
        "scope": "ledger_news",
        "target_pages": ("returns",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "切换报告子页签及时间/归属/标的筛选",
        "highlight_target": "#ledger-root",
        "narration_tpl": "在报告工作台可切换已实现、按日、未实现、个股、成交明细或最佳时间，并按时间段与归属人过滤。",
        "params_schema": {
            "tab": {"type": "enum", "choices": RETURNS_TAB_CHOICES},
            "preset": {"type": "enum", "choices": RETURNS_PRESET_CHOICES},
            "start": {"type": "date"},
            "end": {"type": "date"},
            "session": {"type": "enum", "choices": RETURNS_SESSION_CHOICES},
            "trader": {"type": "token", "max_len": 32},
            "symbol": {"type": "symbol"},
            "chart_mode": {"type": "enum", "choices": RETURNS_CHART_MODE_CHOICES},
        },
        "require_any": ("tab", "preset", "start", "end", "session", "trader", "symbol", "chart_mode"),
    },
    {
        "action_id": "bookkeeping.set_view",
        "scope": "ledger_news",
        "target_pages": ("bookkeeping",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "切换多人记账总账/明细账及归属筛选",
        "highlight_target": "#bookkeeping-root",
        "narration_tpl": "在记账页可一键切换总账与明细账，并按期间、归属人或科目关键词筛选记录。",
        "params_schema": {
            "tab": {"type": "enum", "choices": BOOKKEEPING_TAB_CHOICES},
            "preset": {"type": "enum", "choices": BOOKKEEPING_PRESET_CHOICES},
            "start": {"type": "date"},
            "end": {"type": "date"},
            "person": {"type": "token", "max_len": 32},
            "kind": {"type": "token", "max_len": 32},
            "query": {"type": "token", "max_len": 32},
        },
        "require_any": ("tab", "preset", "start", "end", "person", "kind", "query"),
    },
    {
        "action_id": "news.set_filter",
        "scope": "ledger_news",
        "target_pages": ("news",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "按分级、标的或关键词筛选实时新闻",
        "highlight_target": "#news-dui-bar",
        "narration_tpl": "在新闻页顶栏可按重大突发、宏观、持仓或关注分级筛选，也可输入代码快速检索。",
        "params_schema": {
            "bucket": {"type": "enum", "choices": NEWS_BUCKET_CHOICES},
            "symbol": {"type": "symbol"},
            "query": {"type": "token", "max_len": 32},
            "clear": {"type": "bool"},
        },
        "require_any": ("bucket", "symbol", "query", "clear"),
    },
    {
        "action_id": "news.control_broadcast",
        "scope": "ledger_news",
        "target_pages": ("news",),
        "safety_level": "pure_ui",
        "ui_side_effect": "tts_network",
        "doc_title": "控制突发新闻弹窗、自动语音播报与全文朗读",
        "highlight_target": "#news-dui-bar [data-news-voice-toggle]",
        "narration_tpl": "可随时开关突发新闻弹窗与自动语音播报，或直接展开并朗读指定新闻全文。",
        "params_schema": {
            "popup_enabled": {"type": "bool"},
            "voice_enabled": {"type": "bool"},
            "read_index": {"type": "int", "min": 1, "max": 20},
            "speak": {"type": "bool"},
        },
        "require_any": ("popup_enabled", "voice_enabled", "read_index", "speak"),
    },
    # ---------------- 二期长尾域 6：orders_view（挂单视图筛选与排序，1 项） ----------------
    {
        "action_id": "orders.set_view",
        "scope": "orders_view",
        "target_pages": ("orders",),
        "safety_level": "pure_ui",
        "ui_side_effect": "local_pref",
        "doc_title": "切换挂单活动/归档/成交视图并按状态、来源或关键词筛选",
        "highlight_target": "#books-tabs",
        "narration_tpl": "在挂单工作台可切换活动委托、历史归档与成交明细，并按委托状态、来源渠道、关键词或列排序过滤。",
        "params_schema": {
            "order_mode": {"type": "enum", "choices": ORDER_MODE_CHOICES},
            "order_status": {"type": "enum", "choices": ORDER_STATUS_CHOICES},
            "order_source": {"type": "enum", "choices": ORDER_SOURCE_CHOICES},
            "query": {"type": "token", "max_len": 32},
            "column": {"type": "col_token"},
            "direction": {"type": "enum", "choices": SORT_DIR_CHOICES},
            "clear": {"type": "bool"},
        },
        "require_any": ("order_mode", "order_status", "order_source", "query", "column", "clear"),
    },
    # ---------------- 二期长尾域 7：returns_deep（报告深层下钻与时段归桶，1 项） ----------------
    {
        "action_id": "returns.inspect_deep",
        "scope": "returns_deep",
        "target_pages": ("returns",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "报告深层下钻、时段归桶基准、子表排序与穿透返回",
        "highlight_target": "#ledger-root",
        "narration_tpl": "在报告页可按个股精确下钻已实现明细、切换最佳时间入场出场归桶基准、调整子表列排序或返回主表。",
        "params_schema": {
            "drill_symbol": {"type": "symbol"},
            "time_basis": {"type": "enum", "choices": RETURNS_TIME_BASIS_CHOICES},
            "column": {"type": "col_token"},
            "direction": {"type": "enum", "choices": SORT_DIR_CHOICES},
            "open_modal": {"type": "bool"},
            "back": {"type": "bool"},
            "clear": {"type": "bool"},
        },
        "require_any": ("drill_symbol", "time_basis", "column", "open_modal", "back", "clear"),
    },
    # ---------------- 二期长尾域 8：bookkeeping_modal（记账录入弹窗纯视图预填，1 项） ----------------
    {
        "action_id": "bookkeeping.prefill_entry",
        "scope": "bookkeeping_modal",
        "target_pages": ("bookkeeping",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "打开记账明细录入弹窗并预填草稿字段（纯视图不提交）",
        "highlight_target": "#bookkeeping-root",
        "narration_tpl": "在明细账可唤起记一笔弹窗并预填类别、归属人、币种、金额与备注，由人工核对后再点击确认记账。",
        "params_schema": {
            "entry_type": {"type": "enum", "choices": BK_ENTRY_TYPE_CHOICES},
            "entry_date": {"type": "date"},
            "person": {"type": "token", "max_len": 32},
            "symbol": {"type": "symbol"},
            "currency": {"type": "enum", "choices": BK_CURRENCY_CHOICES},
            "amount": {"type": "positive_num"},
            "fx_rate": {"type": "positive_num"},
            "note": {"type": "token", "max_len": 40},
            "open_modal": {"type": "bool"},
            "clear": {"type": "bool"},
        },
        "require_any": (
            "entry_type",
            "entry_date",
            "person",
            "symbol",
            "currency",
            "amount",
            "note",
            "open_modal",
            "clear",
        ),
    },
    # ---------------- 二期长尾域 9：status_cards（状态设置页卡片只读操控，1 项） ----------------
    {
        "action_id": "status.control_card",
        "scope": "status_cards",
        "target_pages": ("status",),
        "safety_level": "pure_ui",
        "ui_side_effect": None,
        "doc_title": "操控状态设置页卡片子页签、提示词筛选、更新日志展开与只读刷新",
        "highlight_target": "#page-status",
        "narration_tpl": "在状态设置页可切换 AI 审计子页签、过滤全局提示词与拒单翻译、展开系统版本更新日志并刷新只读诊断卡片。",
        "params_schema": {
            "box_id": {"type": "enum", "choices": FOCUS_BOX_CHOICES},
            "audit_tab": {"type": "enum", "choices": STATUS_AUDIT_TAB_CHOICES},
            "prompts_tab": {"type": "enum", "choices": STATUS_PROMPTS_TAB_CHOICES},
            "prompts_domain": {"type": "col_token"},
            "only_modified": {"type": "bool"},
            "query": {"type": "token", "max_len": 32},
            "changelog": {"type": "enum", "choices": STATUS_CHANGELOG_CHOICES},
            "refresh_only": {"type": "bool"},
        },
        "require_any": (
            "box_id",
            "audit_tab",
            "prompts_tab",
            "prompts_domain",
            "only_modified",
            "query",
            "changelog",
            "refresh_only",
        ),
    },
    auto_trade_ui.SPEC, transfer_ui.SPEC,
)

CATALOG_BY_ID: dict[str, dict[str, Any]] = {item["action_id"]: item for item in UI_CONTROL_CATALOG}
ALL_ACTION_IDS: tuple[str, ...] = tuple(item["action_id"] for item in UI_CONTROL_CATALOG)


def is_ui_control_enabled() -> bool:
    """全局回滚总开关（全 6 条通道共用，IBKR_AI_UI_CONTROL_ENABLED=0 秒级关闭）。"""
    raw = str(os.environ.get("IBKR_AI_UI_CONTROL_ENABLED", "1") or "1").strip().lower()
    return raw not in {"0", "false", "off", "no"}


def sanitize_extended_ui_context(raw_context: dict[str, Any] | None) -> dict[str, Any]:
    """严格白名单清洗前端扩展视图状态，绝不放行自由文本（免疫 Prompt Injection）。"""
    ctx = raw_context if isinstance(raw_context, dict) else {}
    out: dict[str, Any] = {}

    raw_st = str(ctx.get("stock_tab") or "").strip().lower()
    if raw_st in STOCK_TAB_ALIAS_TO_CANON:
        out["stock_tab"] = STOCK_TAB_ALIAS_TO_CANON[raw_st]

    raw_cp = str(ctx.get("chart_period") or "").strip().lower()
    if raw_cp in CHART_PERIOD_CHOICES:
        out["chart_period"] = raw_cp

    raw_vm = str(ctx.get("view_mode") or "").strip().lower()
    if raw_vm in VIEW_MODE_CHOICES:
        out["view_mode"] = raw_vm

    raw_pal = str(ctx.get("palette") or "").strip().lower()
    if raw_pal in PALETTE_CHOICES:
        out["palette"] = raw_pal

    if isinstance(ctx.get("inspector_open"), bool):
        out["inspector_open"] = ctx["inspector_open"]

    raw_rt = str(ctx.get("returns_tab") or "").strip().lower()
    if raw_rt in RETURNS_TAB_CHOICES:
        out["returns_tab"] = raw_rt

    raw_bt = str(ctx.get("bookkeeping_tab") or "").strip().lower()
    if raw_bt in BOOKKEEPING_TAB_CHOICES:
        out["bookkeeping_tab"] = raw_bt

    if isinstance(ctx.get("order_modal_open"), bool):
        out["order_modal_open"] = ctx["order_modal_open"]
    raw_apid = str(ctx.get("active_preview_id") or "").strip()
    if re.fullmatch(r"(?:prv|apv)_[A-Za-z0-9_-]{4,64}", raw_apid):
        out["active_preview_id"] = raw_apid

    return out


_TAB_ZH_LABELS: dict[str, str] = {
    "chart": "图表",
    "options": "期权链",
    "today": "今日",
    "financials": "财务",
    "valuation": "估值",
    "profile": "档案",
    "summary": "简况",
}


def format_extended_context_bits(raw_context: dict[str, Any] | None) -> list[str]:
    """生成紧凑白名单视图状态摘要片段，供 format_context_banner 追加。"""
    ext = sanitize_extended_ui_context(raw_context)
    bits: list[str] = []
    if ext.get("stock_tab"):
        bits.append(f"个股页签={_TAB_ZH_LABELS.get(ext['stock_tab'], ext['stock_tab'])}")
    if ext.get("chart_period"):
        bits.append(f"图表周期={ext['chart_period']}")
    if ext.get("view_mode"):
        bits.append(f"列表视图={ext['view_mode']}")
    if ext.get("palette"):
        bits.append(f"主题={ext['palette']}")
    if "inspector_open" in ext:
        bits.append(f"右侧栏={'开' if ext['inspector_open'] else '关'}")
    if ext.get("returns_tab"):
        bits.append(f"报告页签={ext['returns_tab']}")
    if ext.get("bookkeeping_tab"):
        bits.append(f"记账页签={ext['bookkeeping_tab']}")
    if ext.get("order_modal_open") is True:
        bits.append("待核对交易弹窗=打开")
    return bits


_SCOPE_PROMPT_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("options", re.compile(r"期权链|只看\s*(?:call|put|看涨|看跌|认购|认沽)|平值居中|到期日", re.I)),
    ("stock_chart", re.compile(r"图表|页签|简况|财务|估值|档案|今日|主图|副图|均线|布林|蜡烛|折线|面积图|对数|周期|分时|日\s*k|周\s*k|月\s*k|分钟|小时|(?:简洁|完整)(?:看盘|模式|视图|布局)|(?:切到|切换到?|换成|退出)(?:简洁|完整)|回到最新|\b(?:ma|ema|boll|macd|kdj|rsi|vol)\b", re.I)),
    ("orders_view", re.compile(r"挂单|活动委托|历史归档|委托状态|已报|预提交|已撤单|来源筛选", re.I)),
    ("returns_deep", re.compile(r"下钻|按入场|按出场|入场基准|出场基准|穿透返回|报告列设置|重置报告", re.I)),
    ("bookkeeping_modal", re.compile(r"记一笔|录入弹窗|预填记账|运营费用|借券成本|已分配分润", re.I)),
    ("auto_trade", re.compile(r"自动交易")),
    ("status_cards", re.compile(r"更新日志|审计视图|工具调用|auto\s*路由|提示词筛选|拒单翻译|状态卡片", re.I)),
    ("list", re.compile(r"排序|升序|降序|列预设|列管理|多图|宫格|网格|列表视图|导出\s*csv|清空筛选|筛选列表|正股|期权|按标的|平铺|逐笔持仓|合并持仓", re.I)),
    ("ledger_news", re.compile(r"报告|盈亏|成交明细|最佳时间|总账|明细账|记账|新闻|快讯|突发|播报|朗读|弹窗提醒", re.I)),
)

_PAGE_TO_SCOPE: dict[str, tuple[str, ...]] = {
    "positions": ("list",),
    "picks": ("list",),
    "follow": ("list",),
    "screener": ("list",),
    "orders": ("orders_view",),
    "stock": ("stock_chart", "options", "auto_trade"),
    "returns": ("ledger_news", "returns_deep"),
    "bookkeeping": ("ledger_news", "bookkeeping_modal"),
    "auto-trade": ("auto_trade",),
    "news": ("ledger_news",),
    "status": ("status_cards",),
}


def select_scoped_action_ids(*, page: str = "", prompt: str = "") -> tuple[str, ...]:
    """按当前页与中文提示词动态裁剪本地小模型可见的 ui_control 动作枚举（4–12 项，防幻觉）。"""
    scopes: list[str] = ["global"]
    p = str(page or "").strip().lower().lstrip("#").split("/")[0].split("?")[0]
    for sc in _PAGE_TO_SCOPE.get(p, ()):
        if sc not in scopes:
            scopes.append(sc)

    clean = str(prompt or "").strip()
    if clean:
        for sc, pat in _SCOPE_PROMPT_CUES:
            if pat.search(clean) and sc not in scopes:
                scopes.append(sc)
                if len(scopes) >= 4:
                    break

    chosen = [it["action_id"] for it in UI_CONTROL_CATALOG if it["scope"] in scopes]
    return tuple(chosen[:12])


def build_ui_control_tool_schema(*, page: str = "", prompt: str = "", scoped: bool = False) -> dict[str, Any]:
    """构建 ui_control 工具的 JSON Schema（全量 22 项，本地按页裁剪 4–12 项）。"""
    action_ids = select_scoped_action_ids(page=page, prompt=prompt) if scoped else ALL_ACTION_IDS
    return {
        "name": "ui_control",
        "description": (
            "受控操控合天前端非下单界面视图（主题配色、侧边栏/检视坞/搜索/提醒/AI面板、列表排序/列预设/多图网格/筛选/导出、"
            "个股7页签与K线周期/主副图指标、期权链到期日与Call/Put筛选、挂单视图与归档筛选、报告深层下钻与归桶、"
            "记账弹窗预填、新闻筛选与播报、状态设置卡片只读操控）。"
            "严禁用于下单、改单、撤单或业务写盘（交易与写盘一律走确认弹窗或 confirm_card 工具）。" + auto_trade_ui.TOOL_HINT + transfer_ui.TOOL_HINT
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action_id": {
                    "type": "string",
                    "enum": list(action_ids),
                    "description": "受控界面动作 ID（必须严格从枚举选取）",
                },
                "params": {
                    "type": "object",
                    "description": "对应动作的白名单参数字典（禁止传入 navigate_first 或交易字段）",
                    "properties": {
                        "palette": {"type": "string", "enum": list(PALETTE_CHOICES)},
                        "target": {"type": "string", "enum": list(LAYOUT_TARGETS)},
                        "mode": {"type": "string", "enum": list(LAYOUT_MODES)},
                        "box_id": {"type": "string", "enum": list(FOCUS_BOX_CHOICES)},
                        "page": {"type": "string", "enum": list(EXPORT_LIST_PAGES)},
                        "column": {"type": "string"},
                        "direction": {"type": "string", "enum": list(SORT_DIR_CHOICES)},
                        "preset": {"type": "string"},
                        "open_modal": {"type": "boolean"},
                        "view_mode": {"type": "string", "enum": list(VIEW_MODE_CHOICES)},
                        "grid_layout": {"type": "integer", "enum": list(GRID_LAYOUT_CHOICES)},
                        "grid_step": {"type": "string", "enum": list(GRID_STEP_CHOICES)},
                        "grid_source": {"type": "string"},
                        "segment": {"type": "string", "enum": list(LIST_SEGMENT_CHOICES)},
                        "group_by": {"type": "string", "enum": list(LIST_GROUP_BY_CHOICES)},
                        "query": {"type": "string"},
                        "clear": {"type": "boolean"},
                        "symbol": {"type": "string"},
                        "drill_symbol": {"type": "string"},
                        "tab": {"type": "string"},
                        "period": {"type": "string", "enum": list(CHART_PERIOD_CHOICES)},
                        "overlay": {"type": "string", "enum": list(CHART_OVERLAY_CHOICES)},
                        "sub": {"type": "string", "enum": list(CHART_SUB_CHOICES)},
                        "style": {"type": "string", "enum": list(CHART_STYLE_CHOICES)},
                        "log_scale": {"type": "boolean"},
                        "rth_only": {"type": "boolean"},
                        "show_bands": {"type": "boolean"},
                        "show_holdings": {"type": "boolean"},
                        "simple_mode": {"type": "boolean", "description": "个股页看盘：true 切到简洁，false 切到完整"},
                        "reset_zoom": {"type": "boolean"},
                        "expiry": {"type": "string"},
                        "side": {"type": "string", "enum": list(OPTION_SIDE_CHOICES)},
                        "center_atm": {"type": "boolean"},
                        "strike": {"type": "number"},
                        "window_size": {"type": "integer"},
                        "start": {"type": "string"},
                        "end": {"type": "string"},
                        "session": {"type": "string", "enum": list(RETURNS_SESSION_CHOICES)},
                        "trader": {"type": "string"},
                        "chart_mode": {"type": "string", "enum": list(RETURNS_CHART_MODE_CHOICES)},
                        "time_basis": {"type": "string", "enum": list(RETURNS_TIME_BASIS_CHOICES)},
                        "back": {"type": "boolean"},
                        "person": {"type": "string"},
                        "kind": {"type": "string"},
                        "entry_type": {"type": "string", "enum": list(BK_ENTRY_TYPE_CHOICES)},
                        "entry_date": {"type": "string"},
                        "currency": {"type": "string", "enum": list(BK_CURRENCY_CHOICES)},
                        "amount": {"type": "number"},
                        "fx_rate": {"type": "number"},
                        "note": {"type": "string"},
                        "bucket": {"type": "string", "enum": list(NEWS_BUCKET_CHOICES)},
                        "popup_enabled": {"type": "boolean"},
                        "voice_enabled": {"type": "boolean"},
                        "read_index": {"type": "integer"},
                        "speak": {"type": "boolean"},
                        "order_mode": {"type": "string", "enum": list(ORDER_MODE_CHOICES)},
                        "order_status": {"type": "string", "enum": list(ORDER_STATUS_CHOICES)},
                        "order_source": {"type": "string", "enum": list(ORDER_SOURCE_CHOICES)},
                        "audit_tab": {"type": "string", "enum": list(STATUS_AUDIT_TAB_CHOICES)},
                        "prompts_tab": {"type": "string", "enum": list(STATUS_PROMPTS_TAB_CHOICES)},
                        "prompts_domain": {"type": "string"},
                        "only_modified": {"type": "boolean"},
                        "changelog": {"type": "string", "enum": list(STATUS_CHANGELOG_CHOICES)},
                        "refresh_only": {"type": "boolean"},
                        **auto_trade_ui.SCHEMA_PROPS,
                        **transfer_ui.SCHEMA_PROPS,
                    },
                    "additionalProperties": False,
                },
            },
            "required": ["action_id"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }


def _validate_param_value(key: str, val: Any, rule: dict[str, Any]) -> tuple[Any, str | None]:
    ptype = rule["type"]
    if ptype == "enum":
        s = str(val or "").strip().lower()
        if key == "tab" and rule["choices"] == STOCK_TAB_CHOICES:
            s = STOCK_TAB_ALIAS_TO_CANON.get(s, s)
        if s not in rule["choices"]:
            return None, f"参数 {key} 值无效：{val}"
        return s, None
    if ptype == "bool":
        if isinstance(val, bool):
            return val, None
        return None, f"参数 {key} 必须为布尔值"
    if ptype == "int":
        if isinstance(val, bool):
            return None, f"参数 {key} 必须为整数"
        if isinstance(val, int):
            ival = val
        elif isinstance(val, float) and math.isfinite(val) and val.is_integer():
            ival = int(val)
        else:
            return None, f"参数 {key} 必须为整数"
        if ival < rule.get("min", -10**9) or ival > rule.get("max", 10**9):
            return None, f"参数 {key} 超出允许范围"
        return ival, None
    if ptype == "int_choices":
        if isinstance(val, bool):
            return None, f"参数 {key} 必须为整数"
        if isinstance(val, int):
            ival = val
        elif isinstance(val, float) and math.isfinite(val) and val.is_integer():
            ival = int(val)
        else:
            return None, f"参数 {key} 必须为整数"
        if ival not in rule["choices"]:
            return None, f"参数 {key} 值无效：{val}"
        return ival, None
    if ptype == "positive_num":
        if isinstance(val, bool) or not isinstance(val, (int, float)) or val <= 0 or val > 10**6:
            return None, f"参数 {key} 必须为有效正数"
        return round(float(val), 4), None
    if ptype == "date":
        s = str(val or "").strip()
        if not _DATE_RE.match(s):
            return None, f"参数 {key} 必须为 YYYY-MM-DD 格式"
        return s, None
    if ptype == "expiry":
        s = str(val or "").strip().lower().replace("-", "")
        if not _EXPIRY_RE.match(s):
            return None, f"参数 {key} 必须为 YYYYMMDD、nearest 或 next"
        return s, None
    if ptype == "col_token":
        s = str(val or "").strip()
        if not _COL_TOKEN_RE.match(s):
            return None, f"参数 {key} 包含非法字符"
        return s, None
    if ptype == "pattern":
        s = str(val or "").strip()
        return (s, None) if re.fullmatch(rule["re"], s) else (None, f"参数 {key} {rule['hint']}")
    if ptype == "token":
        s = str(val or "").strip()
        max_len = int(rule.get("max_len") or 40)
        if not s or len(s) > max_len or not _SAFE_TOKEN_RE.match(s):
            return None, f"参数 {key} 包含非法字符或超长"
        return s, None
    if ptype == "symbol":
        s = str(val or "").strip()
        if not s or len(s) > 32:
            return None, "股票代码参数无效"
        return s, None
    return None, f"未知参数类型：{ptype}"


def validate_and_authorize_ui_control(
    engine: Any,
    action_id: str,
    params: dict[str, Any] | None,
    *,
    channel: str = "sse",
    context: dict[str, Any] | None = None,
    allowed_actions: set[str] | frozenset[str] | None = None,
    seq: int = 1,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """全 6 通道共享的执行期唯一总校验器（开关、权限、闭合参数、服务端路由校验与幂等实例 ID 签发）。"""
    if not is_ui_control_enabled():
        return {"ok": False, "code": "ui_control_disabled", "error": "界面操控功能已通过配置开关关闭"}, None

    aid = str(action_id or "").strip()
    spec = CATALOG_BY_ID.get(aid)
    if spec is None:
        return {"ok": False, "code": "unknown_action", "error": f"未注册的受控界面动作：{aid}"}, None

    if allowed_actions is not None and aid not in allowed_actions:
        return {"ok": False, "code": "action_not_allowed", "error": f"当前通道或页面上下文未授权执行：{aid}"}, None

    if params is None:
        raw_params: dict[str, Any] = {}
    elif isinstance(params, dict):
        raw_params = params
    else:
        return {"ok": False, "code": "invalid_params", "error": "params 必须为对象字典"}, None

    # 严格拒绝客户端/模型伪造 navigate_first 或任何未声明的额外字段
    schema = spec["params_schema"]
    unknown_keys = [k for k in raw_params.keys() if k not in schema]
    if unknown_keys:
        return {
            "ok": False,
            "code": "unexpected_params",
            "error": f"动作 {aid} 拒绝未声明的参数：{', '.join(sorted(unknown_keys))}",
        }, None

    clean_params: dict[str, Any] = {}
    for k, rule in schema.items():
        if k not in raw_params or raw_params[k] is None or raw_params[k] == "":
            if rule.get("required"):
                return {"ok": False, "code": "missing_param", "error": f"动作 {aid} 缺少必填参数：{k}"}, None
            continue
        parsed, err = _validate_param_value(k, raw_params[k], rule)
        if err:
            return {"ok": False, "code": "invalid_param", "error": err}, None
        clean_params[k] = parsed

    req_any = spec.get("require_any") or ()
    if req_any and not any(k in clean_params for k in req_any):
        return {
            "ok": False,
            "code": "missing_param",
            "error": f"动作 {aid} 至少需要提供以下参数之一：{', '.join(req_any)}",
        }, None

    if aid == auto_trade_ui.ACTION_ID and (bad := auto_trade_ui.check(engine, clean_params, context)):
        return bad, None

    if aid == "orders.set_view" and "order_source" in clean_params and clean_params.get("order_mode") in {"active", "fills"}:
        return {
            "ok": False,
            "code": "invalid_param",
            "error": "来源筛选 order_source 仅适用于历史归档视图（archive）",
        }, None

    # 仅允许服务端调用共享路由/标的校验链生成 navigate_first
    from ibkr_engine import ai_actions

    cur_page = str((context or {}).get("page") or "").strip().lower().lstrip("#").split("/")[0].split("?")[0]
    navigate_first: str | None = None
    target_pages = spec["target_pages"]

    if "symbol" in clean_params and target_pages == ("stock",):
        target_hash, err = ai_actions.resolve_and_validate_ui_navigation(
            engine, "stock", raw_sym=str(clean_params["symbol"])
        )
        if err or not target_hash:
            return {"ok": False, "code": "invalid_symbol", "error": err or "目标股票代码无效"}, None
        clean_params["symbol"] = target_hash.split("/", 1)[1]
        navigate_first = target_hash
    elif target_pages == ("stock",) and cur_page != "stock":
        ctx_sym = normalize_symbol(str((context or {}).get("symbol") or "")) or ""
        if not ctx_sym:
            return {
                "ok": False,
                "code": "missing_param",
                "error": f"当前不在个股详情页，执行 {aid} 需指定股票代码 symbol",
            }, None
        target_hash, err = ai_actions.resolve_and_validate_ui_navigation(engine, "stock", raw_sym=ctx_sym)
        if err or not target_hash:
            return {"ok": False, "code": "invalid_symbol", "error": err or "目标股票代码无效"}, None
        clean_params["symbol"] = target_hash.split("/", 1)[1]
        navigate_first = target_hash
    elif "symbol" in clean_params:
        sym_norm = normalize_symbol(str(clean_params["symbol"])) or ""
        if not sym_norm or not _SYM_RE.match(sym_norm):
            return {"ok": False, "code": "invalid_symbol", "error": f"非法股票代码：{clean_params['symbol']}"}, None
        clean_params["symbol"] = sym_norm
    if "drill_symbol" in clean_params:
        dsym = normalize_symbol(str(clean_params["drill_symbol"])) or ""
        if not dsym or not _SYM_RE.match(dsym):
            return {"ok": False, "code": "invalid_symbol", "error": f"非法下钻代码：{clean_params['drill_symbol']}"}, None
        clean_params["drill_symbol"] = dsym

    if navigate_first is None and target_pages != ("all",):
        explicit_page = str(clean_params.get("page") or "").strip().lower()
        if explicit_page and explicit_page in target_pages and cur_page != explicit_page:
            target_hash, err = ai_actions.resolve_and_validate_ui_navigation(engine, explicit_page)
            if err or not target_hash:
                return {"ok": False, "code": "invalid_route", "error": err or "目标页面无效"}, None
            navigate_first = target_hash
        elif len(target_pages) == 1 and target_pages[0] != "stock" and cur_page != target_pages[0]:
            target_hash, err = ai_actions.resolve_and_validate_ui_navigation(engine, target_pages[0])
            if err or not target_hash:
                return {"ok": False, "code": "invalid_route", "error": err or "目标页面无效"}, None
            navigate_first = target_hash

    uc_payload: dict[str, Any] = {
        "action_instance_id": "uic_" + secrets.token_hex(8),
        "seq": max(1, int(seq)),
        "action_id": aid,
        "params": clean_params,
    }
    if navigate_first:
        uc_payload["navigate_first"] = navigate_first

    event = {"type": "ui_action", "ui_control": uc_payload}
    result: dict[str, Any] = {
        "ok": True,
        "action_id": aid,
        "doc_title": spec["doc_title"],
        "params": clean_params,
        "channel": str(channel or "sse"),
        "ui_side_effect": spec["ui_side_effect"],
        "message": f"已下发界面操控：{spec['doc_title']}",
    }
    if navigate_first:
        result["navigate_first"] = navigate_first
    return result, event


# ---------------- Tier-0 0ms 确定性高频界面口令匹配 ----------------
_T0_THEME_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"^(?:请|帮我)?(?:切换|切到|换成|打开|开启|启用)(?:到)?(?:夜间|深色|暗黑)(?:模式|主题|配色)?$"), "dark", "夜间深色"),
    (re.compile(r"^(?:请|帮我)?(?:切换|切到|换成|打开|开启|启用)(?:到)?(?:暖纸|护眼|暖色)(?:护眼)?(?:模式|主题|配色)?$"), "warm", "暖纸护眼"),
    (re.compile(r"^(?:请|帮我)?(?:切换|切到|换成|打开|开启|启用)(?:到)?(?:灰蓝|柔雾灰蓝)(?:模式|主题|配色)?$"), "slate", "柔雾灰蓝"),
    (re.compile(r"^(?:请|帮我)?(?:切换|切到|换成|打开|开启|启用)(?:到)?(?:浅绿|豆沙|豆沙浅绿)(?:模式|主题|配色)?$"), "sage", "豆沙浅绿"),
    (re.compile(r"^(?:请|帮我)?(?:切换|切到|换成|打开|开启|启用)(?:到)?(?:浅白|纯净浅白|日间|亮色)(?:模式|主题|配色)?$"), "classic", "纯净浅白"),
)
_T0_VIEW_GRID_RE = re.compile(r"^(?:请|帮我)?(?:切换|切到|打开)(?:到)?(?:多图|宫格|网格)(?:视图|模式)?$")
_T0_VIEW_TABLE_RE = re.compile(r"^(?:请|帮我)?(?:切换|切到|返回)(?:到)?(?:列表|表格)(?:视图|模式)?$")
_T0_INSPECTOR_HIDE_RE = re.compile(r"^(?:请|帮我)?(?:收起|隐藏|关闭)(?:右侧|右边)?(?:详情栏|检视坞|右栏)$")
_T0_INSPECTOR_SHOW_RE = re.compile(r"^(?:请|帮我)?(?:展开|显示|打开)(?:右侧|右边)?(?:详情栏|检视坞|右栏)$")
_T0_OPT_CALL_RE = re.compile(r"^(?:请|帮我)?期权链?(?:只看|筛选)(?:看涨|认购|call)$", re.I)
_T0_OPT_PUT_RE = re.compile(r"^(?:请|帮我)?期权链?(?:只看|筛选)(?:看跌|认沽|put)$", re.I)
_T0_OPT_ALL_RE = re.compile(r"^(?:请|帮我)?期权链?(?:看全部|显示全部|恢复双边)$")
_T0_NEWS_VOICE_ON_RE = re.compile(r"^(?:请|帮我)?(?:开启|打开)(?:突发)?新闻(?:自动)?(?:语音)?播报$")
_T0_NEWS_VOICE_OFF_RE = re.compile(r"^(?:请|帮我)?(?:关闭|停止)(?:突发)?新闻(?:自动)?(?:语音)?播报$")
_T0_POS_SORT_RULES: tuple[tuple[re.Pattern[str], dict[str, Any], str], ...] = (
    (re.compile(r"^(?:请|帮我)?持仓按(?:未实现)?盈亏(?:降序)?排序$"), {"page": "positions", "column": "pnl", "direction": "desc"}, "持仓按盈亏降序排序"),
    (re.compile(r"^(?:请|帮我)?持仓按市值(?:降序)?排序$"), {"page": "positions", "column": "mv", "direction": "desc"}, "持仓按市值降序排序"),
    (re.compile(r"^(?:请|帮我)?持仓按涨跌幅?(?:降序)?排序$"), {"page": "positions", "column": "pct", "direction": "desc"}, "持仓按涨幅降序排序"),
)
_T0_ORD_ARCHIVE_RE = re.compile(r"^(?:请|帮我)?(?:查看|切到|切换)(?:挂单)?历史归档(?:委托)?$")
_T0_ORD_ACTIVE_RE = re.compile(r"^(?:请|帮我)?(?:只看|切到|切换)活动(?:挂单|委托)$")
_T0_CHANGELOG_OPEN_RE = re.compile(r"^(?:请|帮我)?展开(?:系统)?更新日志$")
_T0_CHANGELOG_CLOSE_RE = re.compile(r"^(?:请|帮我)?收起(?:系统)?更新日志$")
_T0_BK_OPEN_ADD_RE = re.compile(r"^(?:请|帮我)?(?:打开)?记一笔(?:费用|弹窗)?$")
_T0_CHART_IND_RULES: tuple[tuple[re.Pattern[str], dict[str, Any], str], ...] = (
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:主图)?(?:布林带?|boll)$", re.I), {"overlay": "boll"}, "主图叠加布林带"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:主图)?(?:均线|ma)$", re.I), {"overlay": "ma"}, "主图叠加 MA 均线"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:主图)?ema$", re.I), {"overlay": "ema"}, "主图叠加 EMA 均线"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:副图)?macd$", re.I), {"sub": "macd"}, "副图切换 MACD"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:副图)?rsi$", re.I), {"sub": "rsi"}, "副图切换 RSI"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:副图)?kdj$", re.I), {"sub": "kdj"}, "副图切换 KDJ"),
    (re.compile(r"^(?:请|帮我)?(?:打开|切到|切换|显示)(?:副图)?(?:成交量|vol)$", re.I), {"sub": "vol"}, "副图切换成交量"),
    (re.compile(r"^(?:请|帮我)?(?:(?:打开|切到|切换到?|换成|换到|进入)简洁(?:看盘|模式|视图|布局)?|简洁(?:看盘|模式|视图|布局))$"), {"simple_mode": True}, "切到简洁看盘"),
    (re.compile(r"^(?:请|帮我)?(?:(?:打开|切到|切换到?|换成|换到|回到|恢复)完整(?:看盘|模式|视图|布局)?|完整(?:看盘|模式|视图|布局)|(?:退出|关闭|取消)简洁(?:看盘|模式|视图|布局)?)$"), {"simple_mode": False}, "切到完整看盘"),
)


def match_tier0_ui_control(
    clean_prompt: str,
    *,
    context: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], str] | None:
    """命中高频 0ms 界面操控口令时返回 (action_id, params, 中文标签)。"""
    if not is_ui_control_enabled():
        return None
    s = str(clean_prompt or "").strip().rstrip("。！？!? ")
    if not s or len(s) > 36:
        return None
    if hit := auto_trade_ui.match_spoken(s, context) or transfer_ui.match_spoken(s):
        return hit
    for pat, pal, label in _T0_THEME_RULES:
        if pat.match(s):
            return ("global.set_theme", {"palette": pal}, f"切换配色至{label}")
    if _T0_VIEW_GRID_RE.match(s):
        return ("list.set_view_mode", {"view_mode": "grid"}, "切换多图网格视图")
    if _T0_VIEW_TABLE_RE.match(s):
        return ("list.set_view_mode", {"view_mode": "table"}, "切换列表视图")
    if _T0_INSPECTOR_HIDE_RE.match(s):
        return ("global.set_layout", {"target": "inspector", "mode": "close"}, "收起右侧检视坞")
    if _T0_INSPECTOR_SHOW_RE.match(s):
        return ("global.set_layout", {"target": "inspector", "mode": "open"}, "展开右侧检视坞")
    if _T0_OPT_CALL_RE.match(s):
        return ("options.set_filter", {"side": "call"}, "期权链仅看 Call")
    if _T0_OPT_PUT_RE.match(s):
        return ("options.set_filter", {"side": "put"}, "期权链仅看 Put")
    if _T0_OPT_ALL_RE.match(s):
        return ("options.set_filter", {"side": "all"}, "期权链恢复双边显示")
    if _T0_NEWS_VOICE_ON_RE.match(s):
        return ("news.control_broadcast", {"voice_enabled": True}, "开启突发新闻语音播报")
    if _T0_NEWS_VOICE_OFF_RE.match(s):
        return ("news.control_broadcast", {"voice_enabled": False}, "关闭突发新闻语音播报")
    for pat, params, label in _T0_CHART_IND_RULES:
        if pat.match(s):
            return ("chart.set_config", dict(params), label)
    for pat, params, label in _T0_POS_SORT_RULES:
        if pat.match(s):
            return ("list.set_sort", dict(params), label)
    if _T0_ORD_ARCHIVE_RE.match(s):
        return ("orders.set_view", {"order_mode": "archive"}, "切换挂单历史归档视图")
    if _T0_ORD_ACTIVE_RE.match(s):
        return ("orders.set_view", {"order_mode": "active"}, "切换活动挂单视图")
    if _T0_CHANGELOG_OPEN_RE.match(s):
        return ("status.control_card", {"box_id": "version-info-box", "changelog": "open"}, "展开系统更新日志")
    if _T0_CHANGELOG_CLOSE_RE.match(s):
        return ("status.control_card", {"box_id": "version-info-box", "changelog": "close"}, "收起系统更新日志")
    if _T0_BK_OPEN_ADD_RE.match(s):
        return ("bookkeeping.prefill_entry", {"open_modal": True}, "打开记一笔弹窗")
    return None
