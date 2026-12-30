"""AI 副驾「指令库」单一真源注册表（能力 ID 1:1 绑定 mcp_readonly.TOOLS 与 ai_tier0.TIER0_KINDS，ADR-0022）。

安全与工程标准：
1. 纯静态只读数据声明，绝不导入 trading.* 或触发任何发单通道。
2. 凡受控写操作（ACTION_TOOL_NAMES 中除 ui_navigate 外的工具）强制 `action_mode="fill"`，
   点击仅填入输入框供用户核对价格/数量，严禁一键直发。
3. 与 `test_structural_unification.py` 构成双向 CI 硬门禁：新增工具/Tier-0 未配示例或废弃能力留僵尸语均红灯阻断。
"""

from __future__ import annotations

from typing import Any

PROMPT_CATEGORIES: tuple[dict[str, str], ...] = (
    {"id": "all", "label": "推荐"},
    {"id": "stock", "label": "个股·期权"},
    {"id": "order", "label": "下单·改撤"},
    {"id": "acct", "label": "账户·风控"},
    {"id": "ledger", "label": "复盘·记账"},
    {"id": "ui", "label": "界面操控"},
)

AI_PROMPT_CATALOG: tuple[dict[str, str], ...] = (
    # ---------------- 10 类 Tier-0 零模型 0ms 本机快车道 ----------------
    {
        "id": "t0_quote",
        "category": "stock",
        "template": "{SYM} 现在的价格是多少？",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "quote",
        "badge": "0ms 秒查",
        "local_tier": "0ms",
    },
    {
        "id": "t0_nav",
        "category": "ledger",
        "template": "打开 {SYM} 页面",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "nav",
        "badge": "0ms 秒切",
        "local_tier": "0ms",
    },
    {
        "id": "t0_account",
        "category": "acct",
        "template": "账户净值",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "account",
        "badge": "0ms 快照",
        "local_tier": "0ms",
    },
    {
        "id": "t0_open_orders",
        "category": "order",
        "template": "当前活动挂单",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "open_orders",
        "badge": "0ms 挂单",
        "local_tier": "0ms",
    },
    {
        "id": "t0_watchlist",
        "category": "stock",
        "template": "我的自选列表",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "watchlist",
        "badge": "0ms 自选",
        "local_tier": "0ms",
    },
    {
        "id": "t0_alarms",
        "category": "acct",
        "template": "保证金告警",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "alarms",
        "badge": "0ms 告警",
        "local_tier": "0ms",
    },
    {
        "id": "t0_picks_rank",
        "category": "acct",
        "template": "大盘高波排行",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "picks_rank",
        "badge": "0ms 榜单",
        "local_tier": "0ms",
    },
    {
        "id": "t0_trades_summary",
        "category": "ledger",
        "template": "今日交易历史汇总",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "trades_summary",
        "badge": "0ms 交易",
        "local_tier": "0ms",
    },
    {
        "id": "t0_bookkeeping_summary",
        "category": "ledger",
        "template": "多人记账汇总",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "bookkeeping_summary",
        "badge": "0ms 记账",
        "local_tier": "0ms",
    },
    {
        "id": "t0_system_pacing",
        "category": "acct",
        "template": "行情线配额",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "system_pacing",
        "badge": "0ms 体检",
        "local_tier": "0ms",
    },
    # ---------------- 16 个只读工具 + ui_navigate（全部支持本机 18080/Auto） ----------------
    {
        "id": "tool_stock_board",
        "category": "stock",
        "template": "查看 {SYM} 技术面看板（布林带/RSI）与今日 σ 支撑阻力",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "stock_decision_board",
        "badge": "决策看板",
        "local_tier": "local",
    },
    {
        "id": "tool_option_range",
        "category": "stock",
        "template": "假设 {SYM} 今日低点 115 高点 125，算净收益最高的 Call/Put",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "option_range_strategy",
        "badge": "区间测算",
        "local_tier": "local",
    },
    {
        "id": "tool_option_chain",
        "category": "stock",
        "template": "查看 {SYM} 本周五平值附近期权链与隐含波动率",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "option_chain_lookup",
        "badge": "期权链",
        "local_tier": "local",
    },
    {
        "id": "tool_budget_estimate",
        "category": "order",
        "template": "估算限价 118 买 100 股 {SYM} 的成本、佣金与最多可买股数",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "order_budget_estimate",
        "badge": "资金估算",
        "local_tier": "local",
    },
    {
        "id": "tool_market_news",
        "category": "stock",
        "template": "汇总 {SYM} 最新催化剂新闻与机构异动",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "market_news",
        "badge": "新闻催化",
        "local_tier": "local",
    },
    {
        "id": "tool_account_overview",
        "category": "acct",
        "template": "盘点账户净值、保证金安全垫与当前持仓",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "account_overview",
        "badge": "账户总览",
        "local_tier": "local",
    },
    {
        "id": "tool_risk_alarms",
        "category": "acct",
        "template": "检查保证金风险缓冲与当前活动告警",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "risk_and_alarms",
        "badge": "风控告警",
        "local_tier": "local",
    },
    {
        "id": "tool_system_health",
        "category": "acct",
        "template": "体检系统健康度、出站行情线配额与默认下单预设",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "system_health_and_pacing",
        "badge": "系统体检",
        "local_tier": "local",
    },
    {
        "id": "tool_picks_rank",
        "category": "acct",
        "template": "查看大盘高波选股 ADR20 或技术面强势偏多排行前十",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "picks_screener_rank",
        "badge": "高波选股",
        "local_tier": "local",
    },
    {
        "id": "tool_picks_watchlist",
        "category": "acct",
        "template": "列出我的自选关注池与分组股票",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "picks_and_watchlist",
        "badge": "关注池",
        "local_tier": "local",
    },
    {
        "id": "tool_open_orders",
        "category": "order",
        "template": "列出当前全部未成交挂单与待确认草稿",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "open_orders",
        "badge": "活动挂单",
        "local_tier": "local",
    },
    {
        "id": "tool_order_trace",
        "category": "order",
        "template": "查看 {SYM} 今日委托改撤与成交轨迹",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "order_history_trace",
        "badge": "委托轨迹",
        "local_tier": "local",
    },
    {
        "id": "tool_trades_history",
        "category": "ledger",
        "template": "查看近一周挂单级交易历史与美东最佳时间分析",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "trades_and_time_analytics",
        "badge": "交易/时段",
        "local_tier": "local",
    },
    {
        "id": "tool_bookkeeping_subbook",
        "category": "ledger",
        "template": "查看独立多人记账汇总与多人分账子账本待结利润",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "bookkeeping_and_subbook",
        "badge": "记账/分账",
        "local_tier": "local",
    },
    {
        "id": "tool_pnl_pairings",
        "category": "ledger",
        "template": "查看近一周盈亏报告与待核对配对缺口",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "pnl_and_pairings",
        "badge": "盈亏配对",
        "local_tier": "local",
    },
    {
        "id": "tool_ops_daily",
        "category": "ledger",
        "template": "查看近期每日日报与全部命名操作报告",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ops_and_daily_reports",
        "badge": "日报报告",
        "local_tier": "local",
    },
    {
        "id": "tool_ui_nav",
        "category": "ledger",
        "template": "打开多人记账页面",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_navigate",
        "badge": "切换视图",
        "local_tier": "0ms",
    },
    {
        "id": "tool_ui_control_theme",
        "category": "acct",
        "template": "切换暖纸护眼主题",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_control",
        "badge": "界面操控",
        "local_tier": "0ms",
    },
    {
        "id": "tool_ui_control_chart",
        "category": "stock",
        "template": "把 {SYM} 图表主图切布林带、副图切 MACD",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_control",
        "badge": "图表指标",
        "local_tier": "local",
    },
    # ---------------- 9 个受控写动作工具（强制 action_mode="fill"，本地 100% 走核对窗/确认卡） ----------------
    {
        "id": "act_order_preview",
        "category": "order",
        "template": "限价 118 买入 100 股 {SYM}",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_preview",
        "badge": "下单预览",
        "local_tier": "local",
    },
    {
        "id": "act_order_preview_bbo",
        "category": "order",
        "template": "现价买入 100 股 {SYM}，止盈 130 止损 110",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_preview",
        "badge": "括号预览",
        "local_tier": "local",
    },
    {
        "id": "act_order_preview_close",
        "category": "order",
        "template": "限价 125 卖出平仓 50 股 {SYM}",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_preview",
        "badge": "平仓预览",
        "local_tier": "local",
    },
    {
        "id": "act_order_amend",
        "category": "order",
        "template": "把 {SYM} 当前挂单改价到 121.5",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_action_preview",
        "badge": "改撤预览",
        "local_tier": "local",
    },
    {
        "id": "act_manage_draft",
        "category": "order",
        "template": "创建 {SYM} 限价 118 买入 100 股的挂单草稿",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_draft",
        "badge": "草稿管理",
        "local_tier": "local",
    },
    {
        "id": "act_manage_watchlist",
        "category": "stock",
        "template": "把 {SYM} 加入我的自选关注",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_watchlist",
        "badge": "自选确认",
        "local_tier": "local",
    },
    {
        "id": "act_manage_bookkeeping",
        "category": "ledger",
        "template": "记一笔分红收入：我 500 美元 {SYM}（弹确认卡）",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_bookkeeping",
        "badge": "记账确认",
        "local_tier": "local",
    },
    {
        "id": "act_manage_op_report",
        "category": "ledger",
        "template": "把最近一笔 {SYM} 卖单归入「重点复盘报告」",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_op_report",
        "badge": "操作报告",
        "local_tier": "local",
    },
    {
        "id": "act_manage_lot_pairing",
        "category": "ledger",
        "template": "查看并核对 {SYM} 最近平仓批次配对",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_lot_pairing",
        "badge": "批次配对",
        "local_tier": "local",
    },
    {
        "id": "act_notices_sync",
        "category": "acct",
        "template": "触发成交对账与 Flex 历史同步并清理已读提醒",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_notices_and_sync",
        "badge": "数据同步",
        "local_tier": "local",
    },
    {
        "id": "ui_pos_sort_pnl",
        "category": "acct",
        "template": "持仓按盈亏降序排序",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_control",
        "badge": "持仓排序",
        "local_tier": "local",
    },
    {
        "id": "ui_orders_archive",
        "category": "order",
        "template": "查看挂单历史归档委托",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_control",
        "badge": "归档筛选",
        "local_tier": "local",
    },
    {
        "id": "act_engine_control",
        "category": "acct",
        "template": "暂停策略引擎自动生成新草稿",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "engine_control",
        "badge": "引擎开关",
        "local_tier": "cloud",
    },
)


_UI_ACTION_BADGE_MAP: dict[str, str] = {
    "global": "全局界面",
    "list": "列表视图",
    "stock_chart": "个股图表",
    "options": "期权筛选",
    "ledger_news": "复盘/新闻",
    "orders_view": "挂单视图",
    "returns_deep": "报告下钻",
    "bookkeeping_modal": "弹窗预填",
    "status_cards": "设置卡片",
    "auto_trade": "自动交易",
}


def _synthesize_ui_control_entries(*, ui_ctrl_live: bool) -> tuple[dict[str, str], ...]:
    """从 ai_ui_catalog.UI_CONTROL_CATALOG 单一真源自动派生全部纯视图操控条目（与总开关及 active_tools 同源）。"""
    from ibkr_engine.ai_ui_catalog import UI_CONTROL_CATALOG

    if not ui_ctrl_live:
        return ()
    out: list[dict[str, str]] = []
    for spec in UI_CONTROL_CATALOG:
        aid = str(spec.get("action_id") or "").strip()
        if not aid:
            continue
        scope = str(spec.get("scope") or "").strip()
        title = str(spec.get("doc_title") or aid).strip()
        out.append(
            {
                "id": f"uictrl_{aid.replace('.', '_')}",
                "category": "ui",
                "template": title,
                "action_mode": "fill",
                "capability_type": "ui_control",
                "capability_id": aid,
                "badge": _UI_ACTION_BADGE_MAP.get(scope, scope or "界面操控"),
                "local_tier": "0ms",
                "channel_tag": "界面纯视图",
                "live_supported": "1",
            }
        )
    return tuple(out)


def _enrich_capability_item(raw: dict[str, str], *, mutating_actions: frozenset[str], live_tools: frozenset[str]) -> dict[str, str]:
    item = dict(raw)
    ctype = str(item.get("capability_type") or "")
    cid = str(item.get("capability_id") or "")
    if ctype == "tool" and cid in mutating_actions:
        item["action_mode"] = "fill"
        item.setdefault(
            "channel_tag",
            "核对窗保护" if cid in {"prepare_order_preview", "prepare_order_action_preview"} else "确认卡保护",
        )
    elif ctype == "tier0":
        item.setdefault("channel_tag", "0ms 快车道")
    elif ctype == "tool":
        item.setdefault("channel_tag", "Live/导航" if cid == "ui_navigate" else "Live/只读")
    item.setdefault("live_supported", "1" if (ctype == "tier0" or cid in live_tools) else "0")
    return item


def get_ai_prompt_catalog_payload() -> dict[str, Any]:
    """单一真源动态合成前端能力与指令库载荷（严格对齐 active_tools() 与界面操控总开关）。"""
    from ibkr_engine.ai_tier0 import TIER0_KINDS
    from ibkr_engine.ai_ui_catalog import UI_CONTROL_CATALOG, is_ui_control_enabled
    from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, PURE_UI_TOOL_NAMES, active_tools

    cur_tools = active_tools()
    mutating = frozenset(set(ACTION_TOOL_NAMES) - set(PURE_UI_TOOL_NAMES))
    live_tools = frozenset(str(t["name"]) for t in cur_tools if t.get("name"))
    ui_ctrl_live = bool(is_ui_control_enabled() and "ui_control" in live_tools)
    merged = [
        _enrich_capability_item(it, mutating_actions=mutating, live_tools=live_tools)
        for it in AI_PROMPT_CATALOG
        if not (it.get("capability_type") == "tool" and str(it.get("capability_id") or "") == "ui_control" and not ui_ctrl_live)
    ]
    ui_entries = _synthesize_ui_control_entries(ui_ctrl_live=ui_ctrl_live)
    merged.extend(ui_entries)
    ui_count = len(UI_CONTROL_CATALOG) if ui_ctrl_live else 0
    return {
        "categories": [dict(c) for c in PROMPT_CATEGORIES if c["id"] != "ui" or ui_ctrl_live],
        "items": merged,
        "summary": {
            "total": len(merged),
            "unique_capabilities": len(TIER0_KINDS) + len(cur_tools) + ui_count,
            "tier0_count": len(TIER0_KINDS),
            "tools_count": len(cur_tools),
            "readonly_tools_count": len(live_tools - mutating),
            "mutating_tools_count": len(live_tools & mutating),
            "ui_control_count": ui_count,
            "auto_registered": True,
            "protocol": "function_calling",
        },
    }
