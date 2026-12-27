"""安全边界与端口常量。改这里等于改铁律。"""

from __future__ import annotations

from enum import Enum

# 引擎进程只连本机。
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

# IB Gateway / TWS 官方默认端口。
PORT_GATEWAY_PAPER = 4002
PORT_GATEWAY_LIVE = 4001
PORT_TWS_PAPER = 7497
PORT_TWS_LIVE = 7496

PAPER_PORTS = frozenset({PORT_GATEWAY_PAPER, PORT_TWS_PAPER})
LIVE_PORTS = frozenset({PORT_GATEWAY_LIVE, PORT_TWS_LIVE})

# 禁止出现在本仓库的真实账户号形态（测试用占位符除外）。
ACCOUNT_PLACEHOLDER = "U00000000"

# ibapi 上凡是会向交易所报单 / 改单 / 撤单的方法名。包装层一律拒绝。
FORBIDDEN_SUBMIT_METHODS = frozenset(
    {
        "placeOrder",
        "place_order",
        "cancelOrder",
        "cancel_order",
        "reqGlobalCancel",
        "req_global_cancel",
    }
)

# 会让只读 Gateway 弹「API 客户端试图获取写权限」的绑定类请求。
# 官方 EClient 注释：reqOpenOrders 在 clientId=0 时会把 TWS 单绑到本客户端；
# reqAutoOpenOrders 且 bAutoBind=True 时显式绑定新 TWS 单。未成交单只用 reqAllOpenOrders（不绑定）。
WRITE_ACCESS_METHODS = frozenset(
    {
        "reqOpenOrders",
        "req_open_orders",
        "reqAutoOpenOrders",
        "req_auto_open_orders",
    }
)

# 状态机：英文标识给代码，中文标签给面板。
class DraftState(str, Enum):
    DRAFT = "DRAFT"
    PENDING_CONFIRM = "PENDING_CONFIRM"
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    PARTIAL_FILL = "PARTIAL_FILL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    VETOED = "VETOED"
    EXPIRED = "EXPIRED"


STATE_LABELS_ZH: dict[DraftState, str] = {
    DraftState.DRAFT: "草稿",
    DraftState.PENDING_CONFIRM: "待确认",
    DraftState.SUBMITTING: "正在提交",
    DraftState.SUBMITTED: "已报",
    DraftState.PARTIAL_FILL: "部分成交",
    DraftState.FILLED: "全成",
    DraftState.CANCELLED: "撤单",
    DraftState.VETOED: "否决",
    DraftState.EXPIRED: "过期",
}

# 允许的转移。未列出的就是非法。
ALLOWED_TRANSITIONS: dict[DraftState, frozenset[DraftState]] = {
    DraftState.DRAFT: frozenset(
        {DraftState.PENDING_CONFIRM, DraftState.VETOED, DraftState.CANCELLED, DraftState.EXPIRED}
    ),
    DraftState.PENDING_CONFIRM: frozenset(
        {DraftState.SUBMITTING, DraftState.SUBMITTED, DraftState.VETOED, DraftState.CANCELLED, DraftState.EXPIRED}
    ),
    DraftState.SUBMITTING: frozenset({DraftState.PENDING_CONFIRM, DraftState.SUBMITTED, DraftState.CANCELLED}),
    DraftState.SUBMITTED: frozenset(
        {DraftState.PARTIAL_FILL, DraftState.FILLED, DraftState.CANCELLED}
    ),
    DraftState.PARTIAL_FILL: frozenset(
        {DraftState.PARTIAL_FILL, DraftState.FILLED, DraftState.CANCELLED}
    ),
    DraftState.FILLED: frozenset(),
    DraftState.CANCELLED: frozenset(),
    DraftState.VETOED: frozenset(),
}

TERMINAL_STATES = frozenset(
    {DraftState.FILLED, DraftState.CANCELLED, DraftState.VETOED, DraftState.EXPIRED}
)

EVENT_DRAFT_PENDING = "draft.pending_confirm"
EVENT_DRAFT_EXPIRED = "draft.expired"
EVENT_DRAFT_MATCHED = "draft.matched"
EVENT_DRAFT_SUBMITTED = "draft.submitted"
EVENT_DRAFT_REJECTED = "draft.rejected"
EVENT_DRAFT_WARNING = "draft.whatif_warning"
EVENT_DRAFT_PARTIAL = "draft.partial_fill"
EVENT_DRAFT_FILLED = "draft.filled"
EVENT_DRAFT_CANCELLED = "draft.cancel_submitted"
EVENT_RISK_GATE = "risk.gate_tripped"
EVENT_DISCONNECT = "connection.disconnected"
EVENT_CIRCUIT = "risk.circuit_breaker"
EVENT_RECONNECT = "connection.reconnected"
EVENT_PAUSED = "engine.paused"
EVENT_RESUMED = "engine.resumed"
EVENT_VETOED = "draft.vetoed"
EVENT_READONLY_UNCONFIRMED = "security.readonly_unconfirmed"
EVENT_API_ALARM = "ib.api_alarm"
EVENT_CONNECTIVITY = "ib.connectivity"
EVENT_CLIENTID_IN_USE = "ib.client_id_in_use"
EVENT_GATEWAY_FROZEN = "ib.gateway_frozen"
EVENT_MARGIN_CUSHION = "risk.margin_cushion"
EVENT_TRADE_ALERT = "ib.execution"
EVENT_OPTION_EXPIRY = "ib.option_expiry"

PANEL_AUTH_TOKEN = "token"
PANEL_AUTH_TAILSCALE = "tailscale"
PANEL_AUTH_VALUES = frozenset({PANEL_AUTH_TOKEN, PANEL_AUTH_TAILSCALE})

TAILSCALE_USER_LOGIN_HEADER = "Tailscale-User-Login"

TAILSCALE_FORBIDDEN_ZH = (
    "拒绝访问面板。当前是 Tailscale 内网免登录："
    "只接受本机回环（127.0.0.1）上、由 tailscale serve 代过来、"
    "并且带有 Tailscale-User-Login 头的请求。"
    "Funnel 公网入口不会加这个头，本机直接 curl 也没有。"
    "请用 tailscale serve 从 Tailscale 网内打开，不要开 Funnel。"
)

FUNNEL_WITH_TAILSCALE_AUTH_WARNING = (
    "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!\n"
    "panel_auth=tailscale 时不要同时开 Tailscale Funnel。\n"
    "Funnel 是公网入口，不会带 Tailscale-User-Login，面板会 403；"
    "若身份头被别的路径伪造也不安全。请立刻：\n"
    "  tailscale funnel reset\n"
    "  tailscale serve --bg 8787\n"
    "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!"
)

# 未确认只读时的灰色说明（不再当红/黄告警，也不发 webhook）。
READONLY_UNCONFIRMED_WARNING = (
    "合天软件锁已生效（placeOrder 已封死）。"
    "网关 Read-Only API 无法自动确认，请在 IB Gateway → Configuration → API → Settings 自查已勾选。"
)
# 新安装默认能下单，不能说「已封死」。
READONLY_FOLLOW_NOTE = (
    "能不能下单看 Gateway 的 Read-Only API：勾着就发不出订单，合天没法提前查到。每一笔都要你本人确认。"
)
READONLY_CONFIRMED_NOTE = "网关只读已确认（收到 321）"

# 面板顶栏账户模式（只改给人看的字，不改下单开关、只读白名单或连接）。
# paper 仍是「PAPER 模拟」。
# live 且下单开关关着（默认；环境变量 IBKR_ENGINE_TRADING_ENABLED 未打开）：小灰标「真实」。
# 2026-10-05：顶栏不再放模式胶囊。「真实·可下单」不再显示。
# live 不论下单开关，给人看的字都是「真实」（只在状态页）。选股页标题仍是「选股」。
ACCOUNT_MODE_ZH_PAPER = "PAPER 模拟"
ACCOUNT_MODE_ZH_LIVE = "真实"
ACCOUNT_MODE_ZH_LIVE_TRADING = "真实·可下单"

# IBKR error：321 = 请求校验失败。Read-Only API 打开时，绑定类请求会带只读说明。
IB_ERR_READONLY_REJECT = 321
# 322 = 未 cancel 就反复 reqAccountSummary。
IB_ERR_ACCOUNT_SUMMARY_MAX = 322
IB_ERR_PACING = 100
# 101 = 同时行情线已满。不是深度摆盘的档数上限。
IB_ERR_MAX_TICKERS = 101
IB_ERR_NO_MKT_DATA = 354
IB_ERR_DELAYED_AVAILABLE = 10186
IB_ERR_CLIENTID_IN_USE = 326
IB_ERR_CONNECTIVITY_LOST = 1100
IB_ERR_CONNECTIVITY_RESTORED_DATA_LOST = 1101
IB_ERR_CONNECTIVITY_RESTORED_DATA_KEPT = 1102
IB_ERR_FARM_BROKEN = frozenset({2103, 2105})
IB_ERR_SECDEF_FARM_BROKEN = 2157
IB_ERR_FARM_OK = frozenset({2104, 2106, 2158})

# 没有实时权限时改延时（只切一次，不重试循环）。
IB_ERR_DELAYED_SWITCH = frozenset({IB_ERR_NO_MKT_DATA, IB_ERR_DELAYED_AVAILABLE})

# reqMarketDataType
MKT_DATA_LIVE = 1
MKT_DATA_FROZEN = 2
MKT_DATA_DELAYED = 3
MKT_DATA_DELAYED_FROZEN = 4

# tickPrice 类型：实时 + 延时。
TICK_BID_SIZE = 0
TICK_BID = 1
TICK_ASK = 2
TICK_ASK_SIZE = 3
TICK_LAST = 4
TICK_LAST_SIZE = 5
TICK_HIGH = 6
TICK_LOW = 7
TICK_VOLUME = 8
TICK_CLOSE = 9
TICK_OPEN = 14
# generic tick 106 推这个。标的的 30 日期权隐含波动率，不是期权合约自己的 IV。
TICK_OPTION_IMPLIED_VOL = 24
TICK_LAST_TIMESTAMP = 45
TICK_DELAYED_BID = 66
TICK_DELAYED_ASK = 67
TICK_DELAYED_LAST = 68
TICK_DELAYED_BID_SIZE = 69
TICK_DELAYED_ASK_SIZE = 70
TICK_DELAYED_LAST_SIZE = 71
TICK_DELAYED_HIGH = 72
TICK_DELAYED_LOW = 73
TICK_DELAYED_VOLUME = 74
TICK_DELAYED_CLOSE = 75
TICK_DELAYED_OPEN = 76
TICK_DELAYED_LAST_TIMESTAMP = 88
# reqMktData 的 genericTickList。106 = 标的期权隐含波动率（tick 24）。
UNDERLYING_IV_GENERIC_TICKS = "106"

# 账户摘要只订这一次（流式更新，不要每 tick 重发）。官方同时最多 2 路。
# SettledCash 不在 reqAccountUpdates 的字段表里，并进这一路标签。仍是 1 次 reqAccountSummary，不多开一路。
ACCOUNT_SUMMARY_TAGS = (
    "NetLiquidation,DailyPnL,UnrealizedPnL,RealizedPnL,"
    "ExcessLiquidity,InitMarginReq,MaintMarginReq,Cushion,HighestSeverity,"
    "SettledCash"
)
ACCOUNT_SUMMARY_HARD_CAP = 2
ACCOUNT_SUMMARY_SOFT_CAP = 1

# 对账节奏。tick_sec=2 只跑策略。挂单/成交快照默认 60 秒，允许配 30–60，越界收到边界。
# 网页/App 手动单靠 Master API client ID 实时推送；这 60 秒只是兜底。
DEFAULT_RECONCILE_SEC = 60.0
RECONCILE_SEC_MIN = 30.0
RECONCILE_SEC_MAX = 60.0
OPEN_ORDERS_REFRESH_GAP_SEC = 5.0
DEFAULT_EXECUTIONS_REFRESH_SEC = DEFAULT_RECONCILE_SEC
DEFAULT_OPEN_ORDERS_REFRESH_SEC = DEFAULT_RECONCILE_SEC
# 还没有成交水位时，第一次 reqExecutions 只看这么久，不把 Gateway 缓存整包拉回。
DEFAULT_EXECUTIONS_LOOKBACK_HOURS = 24.0
EXECUTIONS_LOOKBACK_HOURS_MIN = 1.0
EXECUTIONS_LOOKBACK_HOURS_MAX = 168.0
DEFAULT_PACING_PER_SEC = 40.0
DEFAULT_PACING_PER_MIN = 360.0
DEFAULT_CLIENT_ID = 71
DEFAULT_FARM_DOWN_ALARM_SEC = 300.0
# 保证金缓冲 = 超额流动性 / 净值，和 IBKR 账户窗口的 Cushion 同一口径。
# 黄线 5%：峰哥 2026-10-05 说跟 IBKR 大约 5% 的垫子对齐，缓冲降到这一档就开始提醒。
# 橙 2.5%、红 1.25% 仍按旧梯子「每一档是上一档的一半」往下排。
# IBKR 没有公布这三档的官方色带，橙和红是建议，待峰哥定。yaml 可以改这三项。
DEFAULT_CUSHION_YELLOW = 0.05
DEFAULT_CUSHION_ORANGE = 0.025
DEFAULT_CUSHION_RED = 0.0125
DEFAULT_OPTION_EXPIRY_ALERT_DAYS = 3
DEFAULT_GREEKS_MAX_SUBS = 12
DEFAULT_FLEX_FETCH_AFTER_ET = "21:30"
DEFAULT_FLEX_POLL_SEC = 5.0
DEFAULT_FLEX_POLL_ATTEMPTS = 8
DEFAULT_FLEX_TIMEOUT_SEC = 30.0
DEFAULT_FLEX_FAIL_BACKOFF_SEC = 900.0
DEFAULT_MAX_DRAFTS_PER_DAY = 5
# 待确认草稿最长 15 分钟。规则里写得更长也会收成这个上限。
CONFIRM_TTL_MIN = 15
DEFAULT_DRAFT_TTL_MIN = CONFIRM_TTL_MIN
DEFAULT_DRAFT_COOLDOWN_SEC = 1800
DEFAULT_QUOTE_MAX_AGE_SEC = 120.0
# 提交前现价相对草稿快照的偏离上限（百分比）。默认 1%。
DEFAULT_PRICE_DEVIATION_PCT = 1.0
# 模糊匹配限价容差，和原来的 ±0.011 相同。时间窗见草稿 expires_at。
DRAFT_LIMIT_TOLERANCE = 0.011
GREEKS_INSUFFICIENT = "无数据"
NAV_INSUFFICIENT = "数据不足"

# 只读观察允许的 EClient 出站方法。此外一律拒绝。
ALLOWED_ECLIENT_METHODS = frozenset(
    {
        "connect",
        "disconnect",
        "run",
        "isConnected",
        "reqCurrentTime",
        "reqMarketDataType",
        "reqMktData",
        "cancelMktData",
        "reqPositions",
        "cancelPositions",
        "reqAccountSummary",
        "cancelAccountSummary",
        "reqPnL",
        "cancelPnL",
        "reqPnLSingle",
        "cancelPnLSingle",
        "reqAllOpenOrders",
        "reqCompletedOrders",
        "reqExecutions",
        "reqAccountUpdates",
        # 没有 cancelAccountUpdates。退订账户更新用 reqAccountUpdates(False, account)。
        # 个股详情页（#52，峰哥 2026-10-04 20:48 定）：合约资料、日 K。都是只读查询。
        "reqContractDetails",
        # 关注页合约搜索（#135）。和 TWS 符号搜索同一条只读请求，不下单。
        "reqMatchingSymbols",
        "reqHistoricalData",
        "cancelHistoricalData",
        # 逐笔仍可能订。深度摆盘已关闭，正常路径不发 reqMktDepth；cancelMktDepth 用来退掉已有的那一只。
        "reqMktDepth",
        "cancelMktDepth",
        "reqTickByTickData",
        "cancelTickByTickData",
        # 新闻三件（#52 第 7 条已定加入白名单）。第一版页面还没用到，第二批新闻模块才发。
        "reqNewsProviders",
        "reqHistoricalNews",
        "reqNewsArticle",
        # 期权链骨架与交易所分档最小跳动价（二期单腿期权，只读查询）。
        "reqSecDefOptParams",
        "reqMarketRule",
        # 选股全市场异动雷达（ADR-0014：即扫即撤，0 常驻流）。
        "reqScannerSubscription",
        "cancelScannerSubscription",
    }
)
SNAPSHOT_METHODS = frozenset({"reqAllOpenOrders", "reqExecutions"})
