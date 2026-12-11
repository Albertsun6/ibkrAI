"""AI 副驾「指令库」单一真源注册表（能力 ID 1:1 绑定 mcp_readonly.TOOLS 与 ai_tier0.TIER0_KINDS）。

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
    {"id": "ledger", "label": "复盘·秒切"},
)

AI_PROMPT_CATALOG: tuple[dict[str, str], ...] = (
    # ---------------- 5 类 Tier-0 零模型 0ms 快车道 ----------------
    {
        "id": "t0_quote",
        "category": "stock",
        "template": "{SYM} 现在的价格是多少？",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "quote",
        "badge": "0ms 秒查",
    },
    {
        "id": "t0_nav",
        "category": "ledger",
        "template": "打开 {SYM} 页面",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "nav",
        "badge": "0ms 秒切",
    },
    {
        "id": "t0_account",
        "category": "acct",
        "template": "账户净值",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "account",
        "badge": "0ms 快照",
    },
    {
        "id": "t0_alarms",
        "category": "acct",
        "template": "保证金告警",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "alarms",
        "badge": "0ms 告警",
    },
    {
        "id": "t0_picks_rank",
        "category": "acct",
        "template": "大盘高波排行",
        "action_mode": "send",
        "capability_type": "tier0",
        "capability_id": "picks_rank",
        "badge": "0ms 榜单",
    },
    # ---------------- 12 个只读工具 + ui_navigate ----------------
    {
        "id": "tool_stock_board",
        "category": "stock",
        "template": "分析 {SYM} 技术面涨跌评估（布林带/RSI）与今日 σ 支撑阻力",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "stock_decision_board",
        "badge": "决策看板",
    },
    {
        "id": "tool_option_range",
        "category": "stock",
        "template": "假设 {SYM} 今日低点 115 高点 125，算净收益最高的 Call/Put",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "option_range_strategy",
        "badge": "区间测算",
    },
    {
        "id": "tool_option_chain",
        "category": "stock",
        "template": "查看 {SYM} 本周五平值附近期权链与隐含波动率",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "option_chain_lookup",
        "badge": "期权链",
    },
    {
        "id": "tool_market_news",
        "category": "stock",
        "template": "汇总 {SYM} 最新催化剂新闻与机构异动",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "market_news",
        "badge": "新闻催化",
    },
    {
        "id": "tool_account_overview",
        "category": "acct",
        "template": "盘点账户净值、保证金安全垫与当前持仓",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "account_overview",
        "badge": "账户总览",
    },
    {
        "id": "tool_risk_alarms",
        "category": "acct",
        "template": "检查保证金风险缓冲与当前活动告警",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "risk_and_alarms",
        "badge": "风控告警",
    },
    {
        "id": "tool_picks_rank",
        "category": "acct",
        "template": "查看大盘高波选股 ADR20 或技术面强势偏多排行前十",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "picks_screener_rank",
        "badge": "高波选股",
    },
    {
        "id": "tool_picks_watchlist",
        "category": "acct",
        "template": "列出我的自选关注池与分组股票",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "picks_and_watchlist",
        "badge": "关注池",
    },
    {
        "id": "tool_open_orders",
        "category": "order",
        "template": "列出当前全部未成交挂单与待确认草稿",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "open_orders",
        "badge": "活动挂单",
    },
    {
        "id": "tool_order_trace",
        "category": "order",
        "template": "查看 {SYM} 今日委托改撤与成交轨迹",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "order_history_trace",
        "badge": "委托轨迹",
    },
    {
        "id": "tool_pnl_pairings",
        "category": "ledger",
        "template": "复盘近一周盈亏报告与待核对配对缺口",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "pnl_and_pairings",
        "badge": "盈亏配对",
    },
    {
        "id": "tool_ops_daily",
        "category": "ledger",
        "template": "查看近期每日日报与全部命名操作报告",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ops_and_daily_reports",
        "badge": "日报报告",
    },
    {
        "id": "tool_ui_nav",
        "category": "ledger",
        "template": "打开盈亏报告页面",
        "action_mode": "send",
        "capability_type": "tool",
        "capability_id": "ui_navigate",
        "badge": "切换视图",
    },
    # ---------------- 8 个受控写动作工具（强制 action_mode="fill"，绝不一键直发） ----------------
    {
        "id": "act_order_preview",
        "category": "order",
        "template": "限价 118 买入 100 股 {SYM}",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_preview",
        "badge": "下单预览",
    },
    {
        "id": "act_order_amend",
        "category": "order",
        "template": "把 {SYM} 当前挂单改价到 121.5",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "prepare_order_action_preview",
        "badge": "改撤预览",
    },
    {
        "id": "act_manage_draft",
        "category": "order",
        "template": "创建 {SYM} 限价 118 买入 100 股的挂单草稿",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_draft",
        "badge": "草稿管理",
    },
    {
        "id": "act_manage_watchlist",
        "category": "stock",
        "template": "把 {SYM} 加入我的自选关注",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_watchlist",
        "badge": "自选管理",
    },
    {
        "id": "act_manage_op_report",
        "category": "ledger",
        "template": "把最近一笔 {SYM} 卖单归入「重点复盘报告」",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_op_report",
        "badge": "操作报告",
    },
    {
        "id": "act_manage_lot_pairing",
        "category": "ledger",
        "template": "查看并核对 {SYM} 最近平仓批次配对",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_lot_pairing",
        "badge": "批次配对",
    },
    {
        "id": "act_notices_sync",
        "category": "acct",
        "template": "刷新 {SYM} 最新 SEC 财报档案并清理已读提醒",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "manage_notices_and_sync",
        "badge": "数据同步",
    },
    {
        "id": "act_engine_control",
        "category": "acct",
        "template": "暂停策略引擎自动生成新草稿",
        "action_mode": "fill",
        "capability_type": "tool",
        "capability_id": "engine_control",
        "badge": "引擎开关",
    },
)


def get_ai_prompt_catalog_payload() -> dict[str, Any]:
    """返回前端指令库消费的不可变拷贝载荷。"""
    return {
        "categories": [dict(c) for c in PROMPT_CATEGORIES],
        "items": [dict(item) for item in AI_PROMPT_CATALOG],
    }
