"""核心不可变领域数据模型（行情、持仓、委托、成交、账户盈亏与草稿信号）。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ibkr_engine.constants import DraftState, STATE_LABELS_ZH


def mask_account(account: str | None) -> str:
    acct = (account or "").strip()
    if not acct:
        return ""
    if len(acct) <= 4:
        return "***"
    return acct[:2] + "***" + acct[-2:]


@dataclass(frozen=True)
class Quote:
    symbol: str
    con_id: int
    last: float
    bid: float = 0.0
    ask: float = 0.0
    close: float = 0.0
    ts: datetime | None = None
    delayed: bool = False
    market_data_type: int = 1
    # IB tick 24，小数。0.316 = 31.6%。没有是 None。
    implied_vol: float | None = None
    open: float = 0.0
    high: float = 0.0
    low: float = 0.0
    volume: float = 0.0
    bid_size: float = 0.0
    ask_size: float = 0.0
    last_ts: int = 0
    close_ts: int = 0
    bid_ts: int = 0
    ask_ts: int = 0


@dataclass(frozen=True)
class Position:
    symbol: str
    con_id: int
    qty: float
    avg_cost: float = 0.0
    market_price: float = 0.0
    market_value: float = 0.0
    unrealized_pnl: float = 0.0
    account: str = ""
    sec_type: str = "STK"
    currency: str = "USD"
    delayed: bool = False
    price_source: str = "last"
    expiry: str = ""
    strike: float = 0.0
    right: str = ""
    multiplier: float = 100.0
    local_symbol: str = ""
    weight_pct: float | None = None
    unrealized_pnl_pct: float | None = None
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    updated_at: str = ""
    # reqPnLSingle。市值展示优先用 pnl_single_value；过期与否由面板按 pnl_single_at 判断。
    daily_pnl: float | None = None
    daily_pnl_pct: float | None = None
    pnl_single_value: float | None = None
    pnl_single_at: str = ""
    # reqPnLSingle 的当日已实现。day_open_qty 是当天第一次看到的数量，用来判断有没有减过仓。
    realized_day: float | None = None
    day_open_qty: float | None = None


def effective_quote_price(quote: Quote | None) -> tuple[float, str, bool]:
    """last → close → 中间价。

    delayed 只在行情类型 3/4，或 Quote.delayed 已经为真时为真。
    用收盘价、中间价兜底不再标成延时。冻结（类型 2）也不是延时。
    """
    if quote is None:
        return 0.0, "none", False
    md = int(quote.market_data_type or 0)
    delayed = bool(quote.delayed or md in (3, 4))
    frozen = md == 2 and not delayed
    if quote.last > 0:
        if delayed:
            return quote.last, "delayed", True
        if frozen:
            return quote.last, "frozen", False
        return quote.last, "last", False
    if quote.close > 0:
        return quote.close, "close", delayed
    mid = 0.0
    if quote.bid > 0 and quote.ask > 0:
        mid = (quote.bid + quote.ask) / 2.0
    elif quote.bid > 0:
        mid = quote.bid
    elif quote.ask > 0:
        mid = quote.ask
    if mid > 0:
        return mid, "mid", delayed
    return 0.0, "none", delayed


@dataclass(frozen=True)
class ObservedOrder:
    ib_order_id: int
    symbol: str
    side: str
    qty: float
    filled: float
    remaining: float
    limit_price: float | None
    status: str
    order_ref: str = ""
    con_id: int = 0
    account: str = ""
    perm_id: int = 0
    client_id: int = 0
    sec_type: str = ""
    expiry: str = ""
    strike: float = 0.0
    right: str = ""
    multiplier: float = 0.0
    local_symbol: str = ""
    order_type: str = ""
    aux_price: float | None = None
    tif: str = ""
    oca_group: str = ""
    oca_type: int = 0
    parent_id: int = 0
    avg_fill_price: float | None = None
    last_fill_price: float | None = None
    why_held: str = ""
    outside_rth: bool = False
    include_early: bool = False
    ticket_owner_session: str = ""
    conditions_summary: str = ""
    conditions_raw: list[dict[str, Any]] = field(default_factory=list)
    completed_time: str = ""
    completed_status: str = ""
    reject_reason: str = ""


def order_storage_key(perm_id: int, client_id: int, order_id: int) -> str:
    """permId 已经分配就用它。还是 0 的引擎单先按 clientId + orderId 暂存。"""
    if int(perm_id or 0) > 0:
        return f"perm:{int(perm_id)}"
    return f"tmp:{int(client_id or 0)}:{int(order_id or 0)}"


AUTO_TRADE_CLIENT_IDS = (75, 77)  # 自动交易下单程序的编号：模拟盘 papertrader/guard.py，实盘 papertrader/live.py


def is_manual_order(order: ObservedOrder, engine_client_id: int) -> bool:
    """clientId 不是本引擎的，就是手动单（网页 / App / TWS，常见 clientId 0）。"""
    return int(getattr(order, "client_id", 0) or 0) != int(engine_client_id)


def order_source_zh(order: ObservedOrder, engine_client_id: int) -> str:
    if int(getattr(order, "client_id", 0) or 0) in AUTO_TRADE_CLIENT_IDS:
        return "自动交易"
    return "手动单" if is_manual_order(order, engine_client_id) else "引擎单"


def fill_source_zh(client_id: int, client_known: bool, engine_client_id: int) -> str:
    """成交来源。clientId 没记下来时留空。

    迁移前的旧行 client_id 全是默认 0，和网页手动单的 clientId 0 分不开。
    """
    if not client_known:
        return ""
    if int(client_id or 0) == int(engine_client_id):
        return "引擎单"
    return "自动交易" if int(client_id or 0) in AUTO_TRADE_CLIENT_IDS else "手动单"


@dataclass(frozen=True)
class ObservedExecution:
    exec_id: str
    ib_order_id: int
    symbol: str
    side: str
    qty: float
    price: float
    time: datetime | None = None
    con_id: int = 0
    perm_id: int = 0
    client_id: int = 0
    exchange: str = ""
    account: str = ""
    commission: float | None = None
    realized_pnl: float | None = None
    currency: str = ""
    multiplier: float = 1.0
    sec_type: str = ""
    order_ref: str = ""
    client_known: bool = True
    contract_desc: str = ""
    fx_rate_to_base: float = 1.0
    trade_date: str = ""


@dataclass(frozen=True)
class AccountPnL:
    daily_pnl: float
    unrealized_pnl: float
    realized_pnl: float
    net_liquidation: float = 0.0
    excess_liquidity: float = 0.0
    init_margin: float = 0.0
    maint_margin: float = 0.0
    cushion: float | None = None
    highest_severity: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class Signal:
    """信号层产出。strategy_id 必须能看出是哪条规则。"""

    strategy_id: str
    rule_id: str
    symbol: str
    con_id: int
    target_qty: float
    last_price: float
    note: str
    example: bool = True


@dataclass(frozen=True)
class OrderIntent:
    """决策层产出：一张还没过风险门的意向单。"""

    idempotency_key: str
    strategy_id: str
    rule_id: str
    symbol: str
    con_id: int
    side: str  # BUY / SELL
    qty: float
    order_type: str
    limit_price: float
    reason: str
    target_qty: float
    current_qty: float
    notional_usd: float
    example: bool = True
    tif: str = "DAY"
    outside_rth: bool = False
    sec_type: str = "STK"
    expires_at: str = ""
    multiplier: float = 1.0
    expiry: str = ""
    strike: float = 0.0
    right: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Draft:
    id: str
    idempotency_key: str
    strategy_id: str
    rule_id: str
    symbol: str
    con_id: int
    side: str
    qty: float
    order_type: str
    limit_price: float
    reason: str
    state: DraftState
    target_qty: float
    current_qty: float
    notional_usd: float
    filled_qty: float = 0.0
    avg_fill_price: float = 0.0
    ib_order_id: int | None = None
    example: bool = True
    created_at: str = ""
    updated_at: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def state_zh(self) -> str:
        return STATE_LABELS_ZH.get(self.state, self.state.value)


@dataclass(frozen=True)
class RiskVerdict:
    ok: bool
    gate: str  # position_limit / single_order / daily_loss / ok
    message: str
    notional_usd: float = 0.0


@dataclass(frozen=True)
class ReadOnlyStatus:
    """网关 Read-Only API 的确认结果。software_guard 永远为 True。"""

    software_guard: bool
    capability_requested: bool
    confirmed: bool
    warning: str

    @property
    def ok(self) -> bool:
        return self.software_guard and self.confirmed


@dataclass(frozen=True)
class EngineStatus:
    paused: bool
    connected: bool
    account_mode: str
    account_mode_zh: str
    ib_host: str
    ib_port: int
    account_masked: str
    last_heartbeat_utc: str | None
    daily_pnl: float
    circuit_open: bool
    draft_counts: dict[str, int]
    pending_confirm: int
    version: str
    readonly: ReadOnlyStatus
    readonly_warning: str
    panel_auth: str = "token"
    panel_access_zh: str = "内网直接打开"
    quotes_delayed: bool = False
    connectivity_state: str = "disconnected"
    account_ready: bool = True
    needs_owner_2fa: bool = False
    in_maintenance: bool = False
    ib_alarms: list = field(default_factory=list)
    request_stats: dict = field(default_factory=dict)
    api_health: dict = field(default_factory=dict)
    git_sha: str = ""
    git_commit_date: str = ""
    git_dirty: bool = False
    version_display: str = ""


_URL_SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")


def normalize_symbol(raw: Any) -> str | None:
    """URL / 面板用的代码：大写，IB 的空格写成点（BRK B → BRK.B）。不合法返回 None。"""
    text = str(raw or "").strip().upper().replace(" ", ".")
    if not _URL_SYMBOL.match(text):
        return None
    return text


def empty_detail_state(symbol: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "con_id": 0,
        "contract": {},
        "contract_fetched_at": "",
        "contract_loading": False,
        "contract_error": "",
        "bars": [],
        "bars_fetched_at": "",
        "bars_fresh": False,
        "bars_loading": False,
        "bars_error": "",
        "bars_wait_sec": 0,
        "chart_view": "",
        "chart_use_rth": 1,
        "chart_bars": [],
        "chart_fetched_at": "",
        "chart_fresh": False,
        "chart_loading": False,
        "chart_error": "",
        "chart_wait_sec": 0,
        "quote": {},
        "quote_at": "",
        "md_type": 0,
        "md_type_zh": "",
        "streaming": False,
        "stream_error": "",
    }
