"""个股详情页的按需数据（#52 第一版，#81 加上多周期，#96 分时四时段）。只读，不碰下单。

三类请求，都只在详情页打开时才发：
- 合约资料 reqContractDetails：拿 conId、长名、行业、主交易所。磁盘缓存 7 天。
  分时 / 五日 / 分钟 K 要四时段时，再查一条 exchange=OVERNIGHT 的合约，读 tradingHours。
- K 线 reqHistoricalData：默认仍是 1 年日线（够算 50 日均线）。页面选了分时或其他周期
  才再要那一档，和日 K 分开缓存。日 / 周 / 月：交易时段 20 分钟、其余 6 小时内不重取。
  分钟线：交易时段 60 秒、其余同样 6 小时。同一档未过期绝不重发。
  分时末笔另走 reqMktData，由面板 SSE 的 stock 事件推到页面，不等这 60 秒。
  四时段时同一档发两条：SMART useRTH=0（盘前、盘中、盘后），OVERNIGHT useRTH=0（夜盘）。
  两条都计入下面的频率预算。夜盘失败只记在夜盘上，不抹掉 SMART 那段。
  分钟线 formatDate=2（UTC epoch 秒，再换美东）。formatDate=1 的字符串是 Gateway
  登录时区的墙钟（IB 文档：TWS login screen），不是美东。香港登录时夜盘会被标成盘前/盘中。
- 行情 reqMktData（generic tick 165：52 周高低、90 日均量；106：标的隐含波动率）：页面开着才订，
  关掉约 90 秒后退订。最多同时 3 只。

历史数据节奏按 IB 官方限制再收紧：同一只 20 秒内不重发（官方 15 秒）、
10 分钟内最多 50 条（官方 60 条）、同时在途最多 2 条（官方 50 条）、60 秒没回就取消。
同一只同时只挂一条历史请求。出错后按错误类型退避，不反复撞墙。

只用账户现有的免费行情；不订任何付费数据。断线时只读磁盘缓存。

选股、关注、持仓的日 K 回填走 queue_daily_bars。只发日 K，不订行情，
和详情页共用上面的频率预算。磁盘已经盖住上一个交易日的不再请求。
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable
from zoneinfo import ZoneInfo

from ibkr_engine.bar_freshness import bars_cover_returns
from ibkr_engine.chart_math import DAY_SERIES_KEY, series_ttl, spec_for
from ibkr_engine.expected_range import normalize_iv
from ibkr_engine.ib.decimals import ib_size
from ibkr_engine.ib_time import parse_quote_at_epoch, parse_unix_ts_sec
from ibkr_engine.us_session import is_us_equity_extended_open, last_us_equity_session

log = logging.getLogger("ibkr_engine.ib.detail")

ET = ZoneInfo("America/New_York")

# ---- 节奏与缓存（可在测试里改） ----
MAX_STREAMS = 3
WANT_TTL_SEC = 90.0
HIST_SAME_SYMBOL_GAP_SEC = 20.0
HIST_WINDOW_SEC = 600.0
HIST_WINDOW_MAX = 50
HIST_MAX_IN_FLIGHT = 2
HIST_TIMEOUT_SEC = 60.0
CONTRACT_TIMEOUT_SEC = 20.0
CONTRACT_WAIT_SEC = 8.0
BARS_TTL_SESSION_SEC = 20 * 60.0
BARS_TTL_OFF_SEC = 6 * 3600.0
CONTRACT_TTL_SEC = 7 * 86400.0
DURATION = "1 Y"
BAR_SIZE = "1 day"
WHAT_TO_SHOW = "TRADES"
GENERIC_TICKS = "165,106"
# 日 / 周 / 月只有 YYYYMMDD，formatDate 不影响。分钟线必须用 2：返回 UTC epoch 秒。
# 1 的「YYYYMMDD HH:MM:SS」是 Gateway 登录时区的墙钟，不是合约时区，也不是美东。
FORMAT_DATE_DAILY = 1
FORMAT_DATE_INTRADAY = 2
# 旧分钟缓存按登录时区墙钟或双轨 OVERNIGHT 存过，升到 3 后丢掉旧分钟缓存以切换 23×5 SMART 单轨。
INTRADAY_STAMP_REV = 3
_DATE_ONLY_BAR_SIZES = frozenset({"1 day", "1 week", "1 month"})

# 详情页用到的 tick 编号（IB TickType）。实时与延时各一套。
TICK_FIELDS = {
    1: "bid", 66: "bid",
    2: "ask", 67: "ask",
    4: "last", 68: "last",
    6: "high", 72: "high",
    7: "low", 73: "low",
    9: "close", 75: "close",
    14: "open", 76: "open",
    19: "low_52w",
    20: "high_52w",
    24: "implied_vol",
}
SIZE_FIELDS = {
    8: "volume", 74: "volume",
    21: "avg_volume_90d",
}
DELAYED_TICKS = frozenset({66, 67, 68, 72, 73, 74, 75, 76})

MD_TYPE_ZH = {1: "实时", 2: "冻结（收盘时的最后报价）", 3: "延时", 4: "延时冻结"}

# 合约查不到 / 没有权限 / 节奏违规时的退避（秒）。
BACKOFF_CONTRACT_SEC = 3600.0
BACKOFF_NO_SEC_DEF_PERSIST_SEC = 86400.0
BACKOFF_HIST_PERMISSION_SEC = 1800.0
BACKOFF_HIST_PACING_SEC = 600.0
BACKOFF_HIST_OTHER_SEC = 120.0
BACKOFF_STREAM_SEC = 600.0

# 收到这些代码说明是提示，不是失败。
INFO_CODES = frozenset({2104, 2106, 2158, 2119, 2108, 2107, 10167})

SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9 .\-]{0,11}$")


def ib_symbol(symbol: str) -> str:
    """面板/选股写 BRK.B，IB 写 BRK B。"""
    return (symbol or "").strip().upper().replace(".", " ")


def cache_dir_for(data_dir: Path | str) -> Path:
    """详情页 K 线的磁盘目录。会话创建 DetailFeed 时用的就是这个路径。"""
    return Path(data_dir) / "market_cache"


def market_cache_file(cache_dir: Path | str, symbol: str) -> Path:
    """和 DetailFeed 落盘用同一个文件名。BRK.B 与 BRK B 都是 BRK_B.json。"""
    safe = re.sub(r"[^A-Z0-9]+", "_", ib_symbol(symbol))
    return Path(cache_dir) / f"{safe}.json"


def us_session_open(moment: datetime | None = None) -> bool:
    """23×5 全时段开市判定（夜盘/盘前/盘中/盘后为 True，日切/周末/假日为 False）。"""
    return is_us_equity_extended_open(moment or datetime.now(timezone.utc))


def bars_ttl(wall: float) -> float:
    moment = datetime.fromtimestamp(wall, tz=timezone.utc)
    return BARS_TTL_SESSION_SEC if us_session_open(moment) else BARS_TTL_OFF_SEC


def _num(value: Any) -> float | None:
    number = ib_size(value, default=None)
    if number is None or number < 0:
        return None
    return number


def _bar_date(raw: Any) -> str:
    return _split_stamp(raw)[0]


def _date_only_bar_size(bar_size: str) -> bool:
    return bar_size in _DATE_ONLY_BAR_SIZES


def _keep_cached_extra(item: dict, stamp_rev: int) -> bool:
    """日 / 周 / 月没有钟点，旧缓存仍可用。分钟档在 stamp 版本对上之前丢掉。"""
    if _date_only_bar_size(str(item.get("bar_size") or "")):
        return True
    return stamp_rev == INTRADAY_STAMP_REV


def _split_stamp(raw: Any) -> tuple[str, str]:
    """把 IB 历史 K 线的 date 收成（日历日, HH:MM）。分钟取美东。

    - 日 / 周 / 月：YYYYMMDD，没有钟点。formatDate 改不了这个格式。
    - formatDate=2：纯数字，UTC epoch 秒。换到 America/New_York。
      00:00 要留着：夜盘跨过美东午夜，抹掉会和日线的「没有钟点」混在一起。
    - formatDate=1：「YYYYMMDD HH:MM:SS」是 Gateway 登录时区的墙钟，字符串里没有时区。
      分钟请求不再用这种格式。这里仍按字面拆开，只给已经是美东的测试数据和旧网关兜底。
    """
    text = str(raw or "").strip()
    if len(text) >= 8 and text[:8].isdigit() and (len(text) == 8 or not text[8].isdigit()):
        date = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
        rest = text[8:].strip()
        hm = rest[:5] if len(rest) >= 5 and rest[2:3] == ":" else ""
        return date, hm
    epoch_text = text.split()[0] if text else ""
    if epoch_text.isdigit():
        moment = datetime.fromtimestamp(int(epoch_text), tz=timezone.utc).astimezone(ET)
        return moment.date().isoformat(), moment.strftime("%H:%M")
    return text[:10], ""


class _Extra:
    """日 K 以外的一档历史 K 线（分时、分钟、周、月）。"""

    def __init__(self, key: str, bar_size: str, duration: str, use_rth: int, label: str) -> None:
        self.key = key
        self.bar_size = bar_size
        self.duration = duration
        self.use_rth = use_rth
        self.label = label
        self.bars: list[dict[str, Any]] = []
        self.bars_at = 0.0
        self.req, self.sent, self.error, self.retry_at = None, 0.0, "", 0.0


def _iso(wall: float | None) -> str:
    if not wall:
        return ""
    return datetime.fromtimestamp(wall, tz=timezone.utc).isoformat()


# 美国主上市地。IB 的 primaryExchange 用这些短名。
_US_PRIMARY = frozenset({
    "NYSE", "NASDAQ", "NASDAQ.NMS", "NMS", "ISLAND", "ARCA", "NYSEARCA", "AMEX", "NYSEMKT", "BATS", "BZX", "BYX",
    "BATY", "IEX", "PHLX", "CBOE", "PEARL", "MEMX", "EDGX", "EDGA", "BEX", "DRCTEDGE", "EDGEA", "NYSENAT", "NSX",
})
# 正股、ETF、ADR，以及有限合伙单位（BEP 的 stockType 是 LP）。空类型不因此被丢掉。
_SHARE_TYPES = frozenset({"", "COMMON", "ETF", "ADR", "REIT", "LP", "PARTNERSHIP", "LTD PART", "LTD", "UNIT"})


def choose_listed_contract(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """多个合约里挑美元、美国主交易所上的股份或合伙单位。

    有限合伙单位和普通股同一档。优先股、权证排在后面。
    粉单、空的主交易所，以及非美国交易所，排在美国主上市地后面。
    """

    def key(row: dict[str, Any]) -> tuple[bool, bool, bool]:
        currency = str(row.get("currency") or "")
        primary = str(row.get("primary_exchange") or "").upper()
        stock_type = str(row.get("stock_type") or "").strip().upper()
        weak_exchange = primary in {"", "PINK", "VALUE"} or primary not in _US_PRIMARY
        return (currency != "USD", stock_type not in _SHARE_TYPES, weak_exchange)

    return sorted(rows, key=key)[0]


def _contract_row(details: Any) -> dict[str, Any]:
    c = getattr(details, "contract", None)
    return {
        "con_id": int(getattr(c, "conId", 0) or 0),
        "symbol": str(getattr(c, "symbol", "") or ""),
        "currency": str(getattr(c, "currency", "") or ""),
        "primary_exchange": str(getattr(c, "primaryExchange", "") or ""),
        "exchange": str(getattr(c, "exchange", "") or ""),
        "long_name": str(getattr(details, "longName", "") or ""),
        "industry": str(getattr(details, "industry", "") or ""),
        "category": str(getattr(details, "category", "") or ""),
        "subcategory": str(getattr(details, "subcategory", "") or ""),
        "stock_type": str(getattr(details, "stockType", "") or ""),
        "time_zone": str(getattr(details, "timeZoneId", "") or ""),
        "trading_hours": str(getattr(details, "tradingHours", "") or ""),
        "min_tick": _num(getattr(details, "minTick", None)),
    }


def _call_contract(make_contract, symbol: str, con_id: int, exchange: str = "SMART", primary_exchange: str = ""):
    """SMART 沿用原来的两参数工厂。OVERNIGHT 多带交易所和 primaryExchange。"""
    if exchange == "SMART" and not primary_exchange:
        return make_contract(symbol, con_id)
    try:
        return make_contract(symbol, con_id, exchange=exchange, primary_exchange=primary_exchange)
    except TypeError:
        return SimpleNamespace(
            symbol=symbol,
            conId=0,
            secType="STK",
            exchange=exchange,
            currency="USD",
            primaryExchange=primary_exchange,
        )


def _is_no_security_def(code: int, message: str) -> bool:
    """识别 IB 200（无匹配合约/描述有歧义，兼容中英文 Gateway 文案）。"""
    if int(code) == 200:
        return True
    msg = str(message or "")
    low = msg.lower()
    return "no security definition" in low or "未找到该请求的证券定义" in msg


def _is_exact_no_security_def(code: int, message: str) -> bool:
    """严格判定明确的「无证券定义」200（排除歧义合约等非退市情况，用于持久化 24h 负缓存）。"""
    if int(code) != 200:
        return False
    msg = str(message or "")
    low = msg.lower()
    if any(tok in low for tok in ("ambiguous", "multiple")) or "歧义" in msg:
        return False
    return "no security definition" in low or "未找到该请求的证券定义" in msg


def _is_pacing_error(message: str) -> bool:
    msg = str(message or "")
    low = msg.lower()
    return "pacing" in low or "频率" in msg or "节奏" in msg


def _is_permission_error(code: int, message: str) -> bool:
    msg = str(message or "")
    low = msg.lower()
    if int(code) == 162 and ("historical data query cancelled" in low or "query cancelled" in low):
        return False
    if int(code) in (162, 354, 10187, 10089, 10090):
        return True
    return (
        "permission" in low
        or "subscription" in low
        or "权限" in msg
        or "订阅" in msg
    )


def _classify_hist_backoff(
    code: int,
    message: str,
    t: float,
    *,
    default_sec: float = BACKOFF_HIST_OTHER_SEC,
) -> tuple[float, bool]:
    if _is_pacing_error(message):
        return t + BACKOFF_HIST_PACING_SEC, True
    if _is_no_security_def(code, message):
        return t + BACKOFF_CONTRACT_SEC, False
    if _is_permission_error(code, message):
        return t + BACKOFF_HIST_PERMISSION_SEC, False
    return t + default_sec, False


def _format_req_label(sym: str, kind: str, extra_key: str = "") -> str:
    if extra_key:
        return f"{sym}({kind}:{extra_key})"
    return f"{sym}({kind})"


def _rth_value(raw: Any, default: int = 1) -> int:
    """0 是合法的 useRTH。不能写成 `int(raw or 1)`，否则盘前盘后缓存会被读成常规时段。"""
    if raw is None or raw == "":
        return default
    try:
        return 0 if int(raw) == 0 else 1
    except (TypeError, ValueError):
        return default


class _Sym:
    """一只股票的详情数据状态。"""

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.con_id = 0
        self.wanted_at: float | None = None
        # 合约
        self.contract: dict[str, Any] = {}
        self.contract_at = 0.0
        self.contract_req, self.contract_sent, self.contract_error, self.contract_retry_at = None, 0.0, "", 0.0
        self.contract_rows: list[dict[str, Any]] = []
        # 日 K
        self.bars: list[dict[str, Any]] = []
        self.bars_at = 0.0
        self.bars_req: int | None = None
        self.bars_sent = 0.0
        self.bars_last_sent = -1e18
        self.bars_buf: list[dict[str, Any]] = []
        self.bars_error = ""
        self.bars_retry_at = 0.0
        # 1 年期权隐含波动率日线（OPTION_IMPLIED_VOLATILITY，用于 IV Rank / IV 百分位）
        self.iv_bars: list[dict[str, Any]] = []
        self.iv_bars_at = 0.0
        self.iv_bars_req: int | None = None
        self.iv_bars_sent = 0.0
        self.iv_bars_buf: list[dict[str, Any]] = []
        self.iv_bars_retry_at = 0.0
        self.pacing_until = 0.0
        # 当前页面要的周期。默认日 K，不额外发请求。
        self.active_view = "day"
        self.active_key = DAY_SERIES_KEY
        self.active_rth = 1
        self.want_overnight = False
        self.extras: dict[str, _Extra] = {}
        # OVERNIGHT 合约（tradingHours）。和 SMART 合约分开，避免盖住长名和主交易所。
        self.ovn_contract: dict[str, Any] = {}
        self.ovn_contract_at = 0.0
        self.ovn_contract_req: int | None = None
        self.ovn_contract_sent = 0.0
        self.ovn_contract_error = ""
        self.ovn_contract_retry_at = 0.0
        self.ovn_rows: list[dict[str, Any]] = []
        # 行情
        self.stream_req, self.stream_error, self.stream_retry_at = None, "", 0.0
        self.quote: dict[str, Any] = {}
        self.quote_at = 0.0
        self.last_price, self.pending_ts, self.pending_price = (0, 0.0, False), (0, 0, 0.0, False), (0, 0.0, 0.0, False)
        self.md_type, self.last_md, self.bid_md, self.ask_md, self.close_md = 0, 0, 0, 0, 0
        self.no_sec_def_at = 0.0
        self.no_sec_def_con_id = 0
        self.loaded_disk = False


class DetailFeed:
    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        secdef_healthy: Callable[[], bool] | None = None,
        is_held_symbol: Callable[[str], bool] | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.api_health: Any = None
        self._clock = clock
        self._wall = wall
        self.secdef_healthy = secdef_healthy
        self.is_held_symbol = is_held_symbol
        # RLock：ibapi 可能在 send 里同步回调 error。
        self._lock = threading.RLock()
        self._syms: dict[str, _Sym] = {}
        self._by_req: dict[int, tuple[str, str]] = {}
        self._hist_sent: deque[float] = deque()
        # 名单日 K 回填。不设 wanted_at，因此不会订行情。
        self._daily_wanted: list[str] = []
        self._iv_wanted: list[str] = []

    # ---- 页面调用 ----
    def want(
        self,
        symbol: str,
        con_id: int = 0,
        now: float | None = None,
        chart: str = "day",
        use_rth: int = 1,
    ) -> None:
        sym = ib_symbol(symbol)
        if not SYMBOL_RE.match(sym):
            return
        t = self._clock() if now is None else now
        spec = spec_for(chart)
        rth = spec.rth(use_rth)
        key = spec.key(rth)
        with self._lock:
            st = self._get(sym)
            st.wanted_at = t
            st.active_view = spec.id
            st.active_key = key
            st.active_rth = rth
            st.want_overnight = rth == 0 and not spec.volume_lot
            new_con = int(con_id or 0)
            if new_con > 0 and new_con != int(st.con_id or 0):
                st.con_id = new_con
                st.contract_retry_at = 0.0
                st.contract_error = ""
                if st.no_sec_def_at:
                    st.no_sec_def_at = 0.0
                    st.no_sec_def_con_id = 0
                    self._save_disk_locked(st)
                self._clear_smart_backoff_locked(st)
            if key != DAY_SERIES_KEY and key not in st.extras:
                st.extras[key] = _Extra(key, spec.bar_size, spec.duration, rth, spec.label)
            if st.want_overnight:
                ovn_key = f"{key}|ovn"
                if ovn_key not in st.extras:
                    st.extras[ovn_key] = _Extra(ovn_key, spec.bar_size, spec.duration, 0, f"{spec.label}夜盘")

    def queue_daily_bars(self, symbols: list[str]) -> None:
        """把还缺日 K 的代码排进回填。已在队列里的不重复。不订行情。"""
        with self._lock:
            have = set(self._daily_wanted)
            for raw in symbols:
                sym = ib_symbol(raw)
                if not SYMBOL_RE.match(sym) or sym in have:
                    continue
                self._daily_wanted.append(sym)
                have.add(sym)

    def queue_iv_bars(self, symbols: list[str]) -> None:
        """把需要回填 1 年期权 IV 序列的代码排进低优队列（仅在人工手动扫描时触发，不自动后台乱跑）。"""
        with self._lock:
            have_iv = set(self._iv_wanted)
            for raw in symbols:
                sym = ib_symbol(raw)
                if not SYMBOL_RE.match(sym) or sym in have_iv:
                    continue
                self._iv_wanted.append(sym)
                have_iv.add(sym)

    def release(self, symbol: str | None = None) -> list[int]:
        """页面离开或退出登录：立刻丢掉行情线。返回要 cancelMktData 的 reqId。

        wanted_at 清空后，pump 不会把这只再订上。K 线磁盘缓存不动。
        """
        sym = ib_symbol(symbol) if symbol else ""
        if sym and not SYMBOL_RE.match(sym):
            return []
        cancelled: list[int] = []
        with self._lock:
            if sym:
                st = self._syms.get(sym)
                targets = [st] if st is not None else []
            else:
                targets = list(self._syms.values())
            for st in targets:
                st.wanted_at = None
                st.md_type = 0
                self._clear_pair(st)
                if st.stream_req is not None:
                    cancelled.append(int(st.stream_req))
                    self._by_req.pop(st.stream_req, None)
                    st.stream_req = None
        return cancelled

    def state(self, symbol: str, now: float | None = None) -> dict[str, Any]:
        sym = ib_symbol(symbol)
        t = self._clock() if now is None else now
        wall = self._wall()
        with self._lock:
            st = self._get(sym)
            hist_wait = self._hist_wait_locked(st, t)
            extra = st.extras.get(st.active_key) if st.active_key != DAY_SERIES_KEY else None
            ovn = st.extras.get(f"{st.active_key}|ovn") if st.want_overnight else None
            if extra is None:
                chart_bars: list[dict[str, Any]] = []
                chart_at = ""
                chart_fresh = False
                chart_loading = False
                chart_error = ""
                chart_wait = 0
            else:
                chart_bars = list(extra.bars)
                chart_at = _iso(extra.bars_at)
                slow = bars_ttl(wall)
                ttl = series_ttl(extra.bar_size, us_session_open(datetime.fromtimestamp(wall, tz=timezone.utc)), slow)
                chart_fresh = bool(extra.bars_at and wall - extra.bars_at < ttl)
                chart_loading = extra.req is not None
                chart_error = extra.error
                chart_wait = self._extra_wait_locked(st, extra, t)
            if ovn is None:
                ovn_bars: list[dict[str, Any]] = []
                ovn_loading = False
                ovn_error = ""
                ovn_fresh = False
            else:
                ovn_bars = list(ovn.bars)
                slow = bars_ttl(wall)
                ovn_ttl = series_ttl(ovn.bar_size, us_session_open(datetime.fromtimestamp(wall, tz=timezone.utc)), slow)
                ovn_fresh = bool(ovn.bars_at and wall - ovn.bars_at < ovn_ttl)
                ovn_error = ovn.error or st.ovn_contract_error
                in_flight = ovn.req is not None or st.ovn_contract_req is not None
                # 23×5 SMART 单轨下不再单独发 OVERNIGHT 合约/历史请求，仅在显式在途时标 loading。
                ovn_loading = in_flight
            ext_smart, ext_ovn = self._quote_extended_locked(st)
            return {
                "symbol": sym,
                "con_id": st.con_id or int(st.contract.get("con_id") or 0),
                "contract": dict(st.contract),
                "contract_fetched_at": _iso(st.contract_at),
                "contract_loading": st.contract_req is not None,
                "contract_error": st.contract_error,
                "bars": list(st.bars),
                "bars_at": float(st.bars_at or 0.0),
                "bars_fetched_at": _iso(st.bars_at),
                "cached_series": {k: list(ex.bars) for k, ex in st.extras.items() if ex.bars},
                "bars_fresh": bool(st.bars_at and wall - st.bars_at < bars_ttl(wall)),
                "bars_loading": st.bars_req is not None,
                "bars_error": st.bars_error,
                "bars_wait_sec": hist_wait,
                "chart_view": st.active_view,
                "chart_use_rth": st.active_rth,
                "chart_bars": chart_bars,
                "chart_fetched_at": chart_at,
                "chart_fresh": chart_fresh,
                "chart_loading": chart_loading,
                "chart_error": chart_error,
                "chart_wait_sec": chart_wait,
                "chart_overnight_bars": ovn_bars,
                "chart_overnight_loading": ovn_loading,
                "chart_overnight_error": ovn_error,
                "chart_overnight_fresh": ovn_fresh,
                "overnight_trading_hours": str(st.ovn_contract.get("trading_hours") or ""),
                "overnight_time_zone": str(st.ovn_contract.get("time_zone") or ""),
                "ext_smart_bars": ext_smart,
                "ext_ovn_bars": ext_ovn,
                "quote": dict(st.quote),
                "quote_at": _iso(st.quote_at),
                "md_type": st.md_type,
                "md_type_zh": MD_TYPE_ZH.get(st.md_type, ""),
                "streaming": st.stream_req is not None,
                "stream_error": st.stream_error,
            }

    # ---- tick 线程调用 ----
    def pump(
        self,
        send: Callable[..., bool],
        next_req: Callable[[], int],
        make_contract: Callable[[str, int], Any],
        now: float | None = None,
    ) -> None:
        """send(method, *args, now=t) -> bool。只在已连接时由 broker 调。"""
        t = self._clock() if now is None else now
        wall = self._wall()
        with self._lock:
            self._prune_hist(t)
            for st in list(self._syms.values()):
                wanted = st.wanted_at is not None and t - st.wanted_at <= WANT_TTL_SEC
                # 超时
                if st.bars_req is not None and t - st.bars_sent > HIST_TIMEOUT_SEC:
                    req = st.bars_req
                    send("cancelHistoricalData", req, now=t)
                    self._by_req.pop(req, None)
                    st.bars_req = None
                    st.bars_buf = []
                    st.bars_error = "日 K 请求超时（60 秒没回），稍后自动重试"
                    st.bars_retry_at = t + BACKOFF_HIST_OTHER_SEC
                for extra in list(st.extras.values()):
                    if extra.req is not None and t - extra.sent > HIST_TIMEOUT_SEC:
                        send("cancelHistoricalData", extra.req, now=t)
                        self._by_req.pop(extra.req, None)
                        extra.req = None
                        extra.buf = []
                        extra.error = f"{extra.label}请求超时（60 秒没回），稍后自动重试"
                        extra.retry_at = t + BACKOFF_HIST_OTHER_SEC
                if st.contract_req is not None and t - st.contract_sent > CONTRACT_TIMEOUT_SEC:
                    self._by_req.pop(st.contract_req, None)
                    st.contract_req = None
                    st.contract_error = "合约资料请求超时"
                    st.contract_retry_at = t + BACKOFF_HIST_OTHER_SEC
                if st.ovn_contract_req is not None and t - st.ovn_contract_sent > CONTRACT_TIMEOUT_SEC:
                    self._by_req.pop(st.ovn_contract_req, None)
                    st.ovn_contract_req = None
                    st.ovn_contract_error = "夜盘合约资料请求超时"
                    st.ovn_contract_retry_at = t + BACKOFF_HIST_OTHER_SEC
                if st.iv_bars_req is not None and t - st.iv_bars_sent > HIST_TIMEOUT_SEC:
                    req = st.iv_bars_req
                    send("cancelHistoricalData", req, now=t)
                    self._by_req.pop(req, None)
                    st.iv_bars_req = None
                    st.iv_bars_buf = []
                    st.iv_bars_retry_at = t + BACKOFF_HIST_OTHER_SEC
                if not wanted:
                    if st.stream_req is not None:
                        send("cancelMktData", st.stream_req, now=t)
                        self._by_req.pop(st.stream_req, None)
                        st.stream_req = None
                    continue
                self._load_disk_locked(st)
                # 1) 合约资料（先登记再 send，避免 send 内同步 on_error 时漏匹配）
                if (
                    st.contract_req is None
                    and (not st.contract_at or wall - st.contract_at > CONTRACT_TTL_SEC)
                    and t >= st.contract_retry_at
                ):
                    req = next_req()
                    entry = (st.symbol, "contract")
                    st.contract_req = req
                    st.contract_sent = t
                    st.contract_rows = []
                    self._by_req[req] = entry
                    ok = False
                    try:
                        ok = bool(send("reqContractDetails", req, make_contract(st.symbol, st.con_id), now=t))
                    finally:
                        if not ok and self._by_req.get(req) == entry:
                            self._by_req.pop(req, None)
                            if st.contract_req == req:
                                st.contract_req = None
                                st.contract_sent = 0.0
                if st.contract_req is not None and t - st.contract_sent < CONTRACT_WAIT_SEC and not st.con_id:
                    continue  # 先等 conId，避免同名歧义
                con_id = st.con_id or int(st.contract.get("con_id") or 0)
                # 2) 行情流（先登记再 send）
                if st.stream_req is None and t >= st.stream_retry_at:
                    if self._stream_count_locked() < MAX_STREAMS:
                        req = next_req()
                        entry = (st.symbol, "stream")
                        st.stream_req, st.stream_error, st.md_type = req, "", 0
                        self._clear_pair(st)
                        self._scrub_nonlive(st, 0, True)
                        self._by_req[req] = entry
                        ok = False
                        try:
                            ok = bool(
                                send(
                                    "reqMktData",
                                    req,
                                    make_contract(st.symbol, con_id),
                                    GENERIC_TICKS,
                                    False,
                                    False,
                                    [],
                                    now=t,
                                )
                            )
                        finally:
                            if not ok and self._by_req.get(req) == entry:
                                self._by_req.pop(req, None)
                                if st.stream_req == req:
                                    st.stream_req = None
                # 3) 夜盘合约（要 primaryExchange）。不占历史请求名额，可和 SMART K 线同时在途。
                self._maybe_overnight_contract_locked(st, send, next_req, make_contract, t, wall)
                # 4) 页面正在看的非日 K 周期。优先于日 K，这样切到分时不用等日 K 先回来。
                self._maybe_extra_locked(st, send, next_req, make_contract, t, wall, con_id)
                # 5) 夜盘 K 线。SMART 那段还在途时不发，失败也不清 SMART。
                self._maybe_overnight_hist_locked(st, send, next_req, make_contract, t, wall)
                # 6) 日 K（报价回退、52 周高低、分时昨收都要用）。同一只同时只挂一条。
                fresh = st.bars_at and wall - st.bars_at < bars_ttl(wall)
                if not fresh and st.bars_req is None and not self._extra_busy(st) and self._hist_wait_locked(st, t) == 0:
                    self._issue_daily_locked(st, send, next_req, make_contract, t)
            self._pump_daily_locked(send, next_req, make_contract, t, wall)

    def open_stream_ids(self) -> list[int]:
        with self._lock:
            return [st.stream_req for st in self._syms.values() if st.stream_req is not None]

    def open_hist_ids(self) -> list[int]:
        with self._lock:
            ids = [st.bars_req for st in self._syms.values() if st.bars_req is not None]
            ids += [st.iv_bars_req for st in self._syms.values() if st.iv_bars_req is not None]
            ids += [ex.req for st in self._syms.values() for ex in st.extras.values() if ex.req is not None]
            return ids

    def reset_requests(self) -> None:
        """断线：在途请求作废，缓存与 *_retry_at 退避时间保留（防重连立刻撞墙）。"""
        with self._lock:
            self._by_req.clear()
            for st in self._syms.values():
                st.stream_req, st.bars_req, st.bars_buf, st.iv_bars_req, st.iv_bars_buf = None, None, [], None, []
                for ex in st.extras.values():
                    ex.req, ex.buf = None, []
                st.contract_req, st.ovn_contract_req, st.ovn_rows = None, None, []
                self._scrub_nonlive(st, int(st.md_type or 0), True); self._clear_pair(st)
                st.md_type = 0

    def owns(self, req_id: int) -> bool:
        with self._lock:
            return int(req_id) in self._by_req

    def drop_cancelled_req(self, req_id: int) -> None:
        """清理已被主动 cancelHistoricalData 取消的在途历史请求映射。"""
        rid = int(req_id)
        with self._lock:
            hit = self._by_req.pop(rid, None)
            if hit is None:
                return
            sym, kind, extra_key = self._unpack(hit)
            st = self._syms.get(sym)
            if st is None:
                return
            if kind == "bars" and st.bars_req == rid:
                st.bars_req = None
                st.bars_buf = []
            elif kind == "ivbars" and st.iv_bars_req == rid:
                st.iv_bars_req = None
                st.iv_bars_buf = []
            elif kind == "xbar":
                extra = st.extras.get(extra_key)
                if extra is not None and extra.req == rid:
                    extra.req = None
                    extra.buf = []

    def req_label(self, req_id: int) -> str:
        """返回在途请求的人类可读标签 `SYM(kind)`；未命中返回空串。"""
        if req_id is None or int(req_id) < 0:
            return ""
        with self._lock:
            hit = self._by_req.get(int(req_id))
            if hit is None:
                return ""
            sym, kind, extra_key = self._unpack(hit)
            return _format_req_label(sym, kind, extra_key)

    def _apply_smart_backoff_locked(self, st: _Sym, retry_at: float) -> None:
        """SMART 合约无定义（code 200）时同域联动退避，避免 bars/xbar/ivbars/stream 轮番重试；绝不触碰 |ovn 夜盘。"""
        st.bars_retry_at = max(st.bars_retry_at, retry_at)
        st.iv_bars_retry_at = max(st.iv_bars_retry_at, retry_at)
        st.stream_retry_at = max(st.stream_retry_at, retry_at)
        for key, ex in st.extras.items():
            if not str(key).endswith("|ovn"):
                ex.retry_at = max(ex.retry_at, retry_at)

    def _clear_smart_backoff_locked(self, st: _Sym) -> None:
        """SMART 合约身份/主交易所更新时解锁非夜盘请求退避；绝不解冻夜盘与自身无定义夜盘。"""
        st.bars_retry_at = 0.0
        st.iv_bars_retry_at = 0.0
        st.stream_retry_at = 0.0
        if st.no_sec_def_at:
            st.no_sec_def_at = 0.0
            st.no_sec_def_con_id = 0
        for key, ex in st.extras.items():
            if not str(key).endswith("|ovn"):
                ex.retry_at = 0.0

    def _maybe_persist_no_sec_def_locked(self, st: _Sym, code: int, message: str) -> None:
        if not _is_exact_no_security_def(code, message):
            return
        if callable(self.secdef_healthy):
            try:
                if not self.secdef_healthy():
                    return
            except Exception:
                return
        if callable(self.is_held_symbol):
            try:
                if self.is_held_symbol(st.symbol):
                    return
            except Exception:
                pass
        st.no_sec_def_at = self._wall()
        st.no_sec_def_con_id = int(st.con_id or int(st.contract.get("con_id") or 0))
        self._save_disk_locked(st)

    def _is_persisted_no_sec_def_locked(self, st: _Sym, wall: float) -> bool:
        if not st.no_sec_def_at or wall - st.no_sec_def_at >= BACKOFF_NO_SEC_DEF_PERSIST_SEC:
            return False
        cur_cid = int(st.con_id or int(st.contract.get("con_id") or 0))
        if cur_cid != int(st.no_sec_def_con_id or 0):
            return False
        if callable(self.is_held_symbol):
            try:
                if self.is_held_symbol(st.symbol):
                    return False
            except Exception:
                pass
        return True

    def _clear_ovn_backoff_locked(self, st: _Sym) -> None:
        for key, ex in st.extras.items():
            if str(key).endswith("|ovn"):
                ex.retry_at = 0.0

    # ---- ibapi 回调 ----
    @staticmethod
    def _clear_pair(st: Any) -> None:
        st.last_price, st.pending_ts, st.pending_price, st.stale_ts_drop = (0, 0.0, False), (0, 0, 0.0, False), (0, 0.0, 0.0, False), (0, 0.0, False)

    @staticmethod
    def _touch_delayed(st: Any, tick_type: int, delayed: Any = DELAYED_TICKS) -> bool:
        if tick_type in delayed and st.md_type < 3:
            st.md_type = 3
        return True

    @staticmethod
    def _scrub_nonlive(st: Any, prev_md: int = 0, reset: bool = False) -> None:
        bad = (0, 2, 3, 4) if reset else (2, 3, 4)
        if "last" in st.quote and (int(getattr(st, "last_md", 0) or 0) in bad or (prev_md in (0, 2, 3, 4) and int(st.quote.get("last_ts") or 0) <= 0)):
            st.quote.pop("last", None); st.quote.pop("last_ts", None); st.quote.pop("_unpaired", None); st.last_md = 0
        for k, mk in (("bid", "bid_md"), ("ask", "ask_md")):
            if k in st.quote and (int(getattr(st, mk, 0) or 0) in bad or prev_md in (0, 2, 3, 4)):
                st.quote.pop(k, None); st.quote.pop(f"{k}_size", None); setattr(st, mk, 0)
        if "close" in st.quote and (int(getattr(st, "close_md", 0) or 0) in ((0, 3, 4) if reset else (3, 4)) or prev_md in (3, 4)):
            st.quote.pop("close", None); st.close_md = 0

    def on_tick_price(self, req_id: int, tick_type: int, price: Any) -> bool:
        field, tt = TICK_FIELDS.get(int(tick_type)), int(tick_type)
        with self._lock:
            if (st := self._stream_sym(req_id)) is None:
                return False
            if field == "implied_vol":
                if (iv := normalize_iv(price)) is None:
                    st.quote.pop("implied_vol", None)
                else:
                    st.quote["implied_vol"] = iv
                st.quote_at = self._wall()
                return True
            if field and (value := _num(price)) and value > 0:
                if field != "last":
                    st.quote[field], st.quote_at = value, self._wall()
                    if field in ("bid", "ask", "close"): setattr(st, f"{field}_md", 3 if tt in DELAYED_TICKS else int(st.md_type or 0))
                    return self._touch_delayed(st, tt)
                now_m, r_id, is_d = time.monotonic(), int(req_id), tt in DELAYED_TICKS
                prev_ts = int(st.quote.get("last_ts") or 0)
                p_req, p_ts, p_m, p_d = getattr(st, "pending_ts", (0, 0, 0.0, False))
                if p_req == r_id and bool(p_d) == is_d and 0 < p_ts < prev_ts:
                    st.pending_ts = (0, 0, 0.0, False)
                has_pts = p_req == r_id and bool(p_d) == is_d and p_ts >= prev_ts and p_ts > 0 and (now_m - p_m) <= 5.0
                if prev_ts <= 0 or has_pts:
                    st.quote["last"], st.last_md = value, (3 if is_d else int(st.md_type or 0))
                    st.quote_at = self._wall()
                    st.pending_price = (0, 0.0, 0.0, False)
                    if has_pts:
                        st.quote.pop("_unpaired", None)
                        st.quote["last_ts"], st.pending_ts, st.last_price, st.stale_ts_drop = int(p_ts), (0, 0, 0.0, False), (0, 0.0, False), (0, 0.0, False)
                    else:
                        st.quote["_unpaired"] = True
                        st.last_price, st.stale_ts_drop = (r_id, now_m, is_d), (0, 0.0, False)
                else:
                    sd_req, sd_m, sd_d = getattr(st, "stale_ts_drop", (0, 0.0, False))
                    if sd_req == r_id and bool(sd_d) == is_d and (now_m - sd_m) <= 5.0:
                        st.stale_ts_drop = (0, 0.0, False)
                        return self._touch_delayed(st, tt)
                    st.pending_price = (r_id, float(value), now_m, is_d)
            return self._touch_delayed(st, tt)

    def on_tick_size(self, req_id: int, tick_type: int, size: Any) -> bool:
        field, tt = SIZE_FIELDS.get(int(tick_type)), int(tick_type)
        with self._lock:
            if (st := self._stream_sym(req_id)) is None:
                return False
            if field and (value := _num(size)) is not None:
                st.quote[field] = value
                st.quote_at = self._wall()
            return self._touch_delayed(st, tt)

    def on_tick_string(self, req_id: int, tick_type: int, value: Any) -> bool:
        tt, r_id = int(tick_type), int(req_id)
        with self._lock:
            if (st := self._stream_sym(r_id)) is None:
                return False
            if tt in (45, 88):
                ts_sec, now_m, is_d = parse_unix_ts_sec(value), time.monotonic(), tt == 88
                pp_req, pp_px, pp_m, pp_d, *_ = getattr(st, "pending_price", (0, 0.0, 0.0, False))
                has_ppx = pp_req == r_id and bool(pp_d) == is_d and pp_px > 0 and (now_m - pp_m) <= 5.0
                if ts_sec <= 0:
                    if str(value or "").strip():
                        if has_ppx: st.pending_price = (0, 0.0, 0.0, False)
                        else: st.stale_ts_drop = (r_id, now_m, is_d)
                    return self._touch_delayed(st, tt, (88,))
                prev_ts = int(st.quote.get("last_ts") or 0)
                if prev_ts > 0 and ts_sec < prev_ts:
                    if has_ppx: st.pending_price = (0, 0.0, 0.0, False)
                    else:
                        p_req, old_pts, p_m, p_d = getattr(st, "pending_ts", (0, 0, 0.0, False))
                        if not (p_req == r_id and bool(p_d) == is_d and old_pts > prev_ts and (now_m - p_m) <= 5.0):
                            st.stale_ts_drop = (r_id, now_m, is_d)
                else:
                    lp_req, lp_m, lp_d = getattr(st, "last_price", (0, 0.0, False))
                    paired = lp_req == r_id and bool(lp_d) == is_d and (now_m - lp_m) <= 5.0
                    if has_ppx or (ts_sec > prev_ts and paired):
                        if has_ppx:
                            st.quote["last"], st.last_md = float(pp_px), (3 if is_d else int(st.md_type or 0))
                            st.pending_price = (0, 0.0, 0.0, False)
                        st.quote.pop("_unpaired", None)
                        st.last_price, st.stale_ts_drop, st.quote["last_ts"] = (0, 0.0, False), (0, 0.0, False), ts_sec
                        quote_at_sec = parse_quote_at_epoch(st.quote_at)
                        if quote_at_sec <= 0.0 or float(ts_sec) >= quote_at_sec: st.quote_at = self._wall()
                    elif ts_sec >= prev_ts:
                        p_req, old_pts, _, p_d = getattr(st, "pending_ts", (0, 0, 0.0, False))
                        if p_req != r_id or bool(p_d) != is_d or ts_sec >= old_pts:
                            st.pending_ts, st.stale_ts_drop = (r_id, ts_sec, now_m, is_d), (0, 0.0, False)
            return self._touch_delayed(st, tt, (88,))

    def on_market_data_type(self, req_id: int, md_type: int) -> bool:
        with self._lock:
            if (st := self._stream_sym(req_id)) is None:
                return False
            prev_md, new_md = int(st.md_type or 0), int(md_type or 0)
            if prev_md == 0 and new_md > 0:
                for k, mk in (("last", "last_md"), ("bid", "bid_md"), ("ask", "ask_md"), ("close", "close_md")):
                    if k in st.quote and int(getattr(st, mk, 0) or 0) == 0 and (new_md > 1 or (k == "last" and int(st.quote.get("last_ts") or 0) > 0)): setattr(st, mk, new_md)
            if (prev_md > 0 and new_md > 0 and prev_md != new_md) or (prev_md == 0 and new_md == 1):
                self._clear_pair(st)
            if new_md == 1:
                self._scrub_nonlive(st, prev_md)
            st.md_type = new_md
            return True

    def on_hist_bar(self, req_id: int, bar: Any) -> bool:
        with self._lock:
            extra = self._extra_for(req_id)
            if extra is not None:
                row = self._minute_row(bar)
                if row is not None:
                    extra.buf.append(row)
                return True
            iv_st = self._kind_sym(req_id, "ivbars")
            if iv_st is not None:
                day = _bar_date(getattr(bar, "date", ""))
                close_iv = normalize_iv(getattr(bar, "close", None))
                if day and close_iv is not None:
                    iv_st.iv_bars_buf.append({"date": day, "close": close_iv})
                return True
            st = self._kind_sym(req_id, "bars")
            if st is None:
                return False
            row = {
                "date": _bar_date(getattr(bar, "date", "")),
                "open": _num(getattr(bar, "open", None)),
                "high": _num(getattr(bar, "high", None)),
                "low": _num(getattr(bar, "low", None)),
                "close": _num(getattr(bar, "close", None)),
                "volume": _num(getattr(bar, "volume", None)),
            }
            if row["date"] and row["close"]:
                st.bars_buf.append(row)
            return True

    def is_active_hist_req(self, req_id: int) -> bool:
        """判断历史 K 线请求是否属于当前活跃详情订阅标的（用于区分首屏直推与后台批量回填）。"""
        with self._lock:
            hit = self._by_req.get(int(req_id))
            if not hit:
                return False
            st = self._syms.get(hit[0])
            return bool(st is not None and st.wanted_at is not None and (self._clock() - st.wanted_at) < WANT_TTL_SEC)

    def on_hist_end(self, req_id: int) -> bool:
        with self._lock:
            extra_hit = self._extra_hit(req_id)
            if extra_hit is not None:
                st, extra = extra_hit
                self._by_req.pop(int(req_id), None)
                extra.req = None
                if extra.buf:
                    extra.bars = sorted(extra.buf, key=lambda r: r.get("ts") or r.get("date") or "")
                    if len(extra.bars) > 4000:
                        extra.bars = extra.bars[-4000:]
                    extra.bars_at = self._wall()
                    extra.error = ""
                    self._save_disk_locked(st)
                else:
                    extra.error = f"IB 没有返回{extra.label}"
                    extra.retry_at = self._clock() + BACKOFF_HIST_OTHER_SEC
                extra.buf = []
                return True
            iv_st = self._kind_sym(req_id, "ivbars")
            if iv_st is not None:
                self._by_req.pop(int(req_id), None)
                iv_st.iv_bars_req = None
                if iv_st.iv_bars_buf:
                    iv_st.iv_bars = sorted(iv_st.iv_bars_buf, key=lambda r: r["date"])
                    iv_st.iv_bars_at = self._wall()
                    iv_st.no_sec_def_at = 0.0
                    iv_st.no_sec_def_con_id = 0
                    self._save_disk_locked(iv_st)
                else:
                    iv_st.iv_bars_retry_at = self._clock() + BACKOFF_HIST_PERMISSION_SEC
                iv_st.iv_bars_buf = []
                return True
            st = self._kind_sym(req_id, "bars")
            if st is None:
                return False
            self._by_req.pop(int(req_id), None)
            st.bars_req = None
            if st.bars_buf:
                st.bars = sorted(st.bars_buf, key=lambda r: r["date"])
                st.bars_at = self._wall()
                st.bars_error = ""
                st.no_sec_def_at = 0.0
                st.no_sec_def_con_id = 0
                self._save_disk_locked(st)
            else:
                st.bars_error = "IB 没有返回日 K"
                st.bars_retry_at = self._clock() + BACKOFF_HIST_OTHER_SEC
            st.bars_buf = []
            return True

    def on_contract_details(self, req_id: int, details: Any) -> bool:
        with self._lock:
            hit = self._by_req.get(int(req_id))
            if hit is None or hit[1] not in ("contract", "ovncon"):
                return False
            st = self._syms.get(hit[0])
            if st is None:
                return False
            row = _contract_row(details)
            if hit[1] == "ovncon":
                st.ovn_rows.append(row)
            else:
                st.contract_rows.append(row)
            return True

    def on_contract_end(self, req_id: int) -> bool:
        with self._lock:
            hit = self._by_req.get(int(req_id))
            if hit is None or hit[1] not in ("contract", "ovncon"):
                return False
            st = self._syms.get(hit[0])
            if st is None:
                return False
            self._by_req.pop(int(req_id), None)
            if hit[1] == "ovncon":
                return self._finish_ovn_contract_locked(st)
            st.contract_req = None
            rows = st.contract_rows
            st.contract_rows = []
            if not rows:
                st.contract_error = "IB 查不到这个代码"
                st.contract_retry_at = self._clock() + BACKOFF_CONTRACT_SEC
                return True
            # 多个结果时优先美元、美国主交易所上的股份或有限合伙单位。
            best = choose_listed_contract(rows)
            old_con = int(st.con_id or int(st.contract.get("con_id") or 0))
            old_primary = str(st.contract.get("primary_exchange") or "")
            st.contract = best
            st.contract_at = self._wall()
            st.contract_error = ""
            if self.api_health is not None:
                try:
                    self.api_health.inspect_contract_schedule(
                        st.symbol,
                        str(best.get("trading_hours") or ""),
                        fetched_at=st.contract_at,
                        from_cache=False,
                        now_wall=st.contract_at,
                    )
                except Exception:
                    pass
            if best["con_id"] and not st.con_id:
                st.con_id = best["con_id"]
            new_con = int(st.con_id or int(best.get("con_id") or 0))
            new_primary = str(best.get("primary_exchange") or "")
            if (new_con > 0 and new_con != old_con) or (new_primary and new_primary != old_primary):
                self._clear_smart_backoff_locked(st)
            self._save_disk_locked(st)
            return True

    def on_error_with_label(self, req_id: int, code: int, message: str) -> tuple[bool, str]:
        """处理详情页请求错误并返回 `(是否归属详情页, 请求标签)`，同一把锁内原子取出标签。"""
        if req_id is None or int(req_id) < 0:
            return False, ""
        with self._lock:
            hit = self._by_req.get(int(req_id))
            if hit is None:
                return False, ""
            sym, kind, extra_key = self._unpack(hit)
            label = _format_req_label(sym, kind, extra_key)
            st = self._syms.get(sym)
            if st is None:
                self._by_req.pop(int(req_id), None)
                return True, label
            if int(code) in INFO_CODES:
                if int(code) == 10167 and st.md_type < 3:
                    st.md_type = 3
                return True, label
            text = f"IB {code}：{message}".strip()
            t = self._clock()
            self._by_req.pop(int(req_id), None)
            if kind == "contract":
                st.contract_req = None
                st.contract_error = text
                st.contract_retry_at = t + BACKOFF_CONTRACT_SEC
                self._maybe_persist_no_sec_def_locked(st, code, message)
            elif kind == "ovncon":
                st.ovn_contract_req = None
                st.ovn_rows = []
                st.ovn_contract_error = text
                st.ovn_contract_retry_at = t + BACKOFF_CONTRACT_SEC
            elif kind == "bars":
                st.bars_req = None
                st.bars_buf = []
                st.bars_error = text
                if _is_no_security_def(code, message):
                    self._apply_smart_backoff_locked(st, t + BACKOFF_CONTRACT_SEC)
                    self._maybe_persist_no_sec_def_locked(st, code, message)
                else:
                    retry_at, is_pacing = _classify_hist_backoff(code, message, t, default_sec=BACKOFF_HIST_OTHER_SEC)
                    st.bars_retry_at = retry_at
                    if is_pacing:
                        st.pacing_until = retry_at
            elif kind == "ivbars":
                st.iv_bars_req = None
                st.iv_bars_buf = []
                if _is_no_security_def(code, message):
                    self._apply_smart_backoff_locked(st, t + BACKOFF_CONTRACT_SEC)
                    self._maybe_persist_no_sec_def_locked(st, code, message)
                else:
                    retry_at, is_pacing = _classify_hist_backoff(code, message, t, default_sec=BACKOFF_HIST_PERMISSION_SEC)
                    st.iv_bars_retry_at = retry_at
                    if is_pacing:
                        st.pacing_until = retry_at
            elif kind == "xbar":
                extra = st.extras.get(extra_key)
                if extra is not None:
                    extra.req = None
                    extra.buf = []
                    extra.error = text
                    if _is_no_security_def(code, message):
                        if str(extra_key).endswith("|ovn"):
                            extra.retry_at = t + BACKOFF_CONTRACT_SEC
                        else:
                            self._apply_smart_backoff_locked(st, t + BACKOFF_CONTRACT_SEC)
                            self._maybe_persist_no_sec_def_locked(st, code, message)
                    else:
                        retry_at, is_pacing = _classify_hist_backoff(code, message, t, default_sec=BACKOFF_HIST_OTHER_SEC)
                        extra.retry_at = retry_at
                        if is_pacing:
                            st.pacing_until = retry_at
            else:
                st.stream_req = None
                st.stream_error = text
                if _is_no_security_def(code, message):
                    self._apply_smart_backoff_locked(st, t + BACKOFF_CONTRACT_SEC)
                    self._maybe_persist_no_sec_def_locked(st, code, message)
                else:
                    st.stream_retry_at = t + BACKOFF_STREAM_SEC
            return True, label

    def on_error(self, req_id: int, code: int, message: str) -> bool:
        """是详情页的请求就处理并返回 True。"""
        return self.on_error_with_label(req_id, code, message)[0]

    # ---- 内部 ----
    def _get(self, sym: str) -> _Sym:
        st = self._syms.get(sym)
        if st is None:
            st = _Sym(sym)
            self._syms[sym] = st
            self._load_disk_locked(st)
        return st

    def _stream_sym(self, req_id: int) -> _Sym | None:
        return self._kind_sym(req_id, "stream")

    def _kind_sym(self, req_id: int, kind: str) -> _Sym | None:
        hit = self._by_req.get(int(req_id))
        if hit is None or hit[1] != kind:
            return None
        return self._syms.get(hit[0])

    def _stream_count_locked(self) -> int:
        return sum(1 for st in self._syms.values() if st.stream_req is not None)

    def _prune_hist(self, t: float) -> None:
        while self._hist_sent and t - self._hist_sent[0] >= HIST_WINDOW_SEC:
            self._hist_sent.popleft()

    def _hist_wait_locked(self, st: _Sym, t: float) -> int:
        """离下次能发日 K 请求还要几秒。0 表示现在能发。"""
        self._prune_hist(t)
        waits = [0.0]
        waits.append(st.bars_retry_at - t)
        waits.append(st.pacing_until - t)
        waits.append(st.bars_last_sent + HIST_SAME_SYMBOL_GAP_SEC - t)
        if len(self._hist_sent) >= HIST_WINDOW_MAX:
            waits.append(self._hist_sent[0] + HIST_WINDOW_SEC - t)
        in_flight = self._hist_inflight_locked()
        if in_flight >= HIST_MAX_IN_FLIGHT and st.bars_req is None:
            waits.append(1.0)
        return int(max(waits) + 0.999) if max(waits) > 0 else 0

    def _extra_wait_locked(self, st: _Sym, extra: _Extra, t: float) -> int:
        self._prune_hist(t)
        waits = [0.0, extra.retry_at - t, st.pacing_until - t, st.bars_last_sent + HIST_SAME_SYMBOL_GAP_SEC - t]
        if len(self._hist_sent) >= HIST_WINDOW_MAX:
            waits.append(self._hist_sent[0] + HIST_WINDOW_SEC - t)
        if self._hist_inflight_locked() >= HIST_MAX_IN_FLIGHT and extra.req is None:
            waits.append(1.0)
        if self._symbol_hist_busy(st) and extra.req is None:
            waits.append(1.0)
        return int(max(waits) + 0.999) if max(waits) > 0 else 0

    def _hist_inflight_locked(self) -> int:
        n = 0
        for st in self._syms.values():
            if st.bars_req is not None:
                n += 1
            if st.iv_bars_req is not None:
                n += 1
            n += sum(1 for ex in st.extras.values() if ex.req is not None)
        return n

    def _extra_busy(self, st: _Sym) -> bool:
        return any(ex.req is not None for ex in st.extras.values())

    def _symbol_hist_busy(self, st: _Sym) -> bool:
        return st.bars_req is not None or self._extra_busy(st)

    def _hist_room_locked(self, t: float) -> bool:
        """这一拍还能再发一条历史请求。窗口和在途名额跟详情页共用。"""
        self._prune_hist(t)
        if len(self._hist_sent) >= HIST_WINDOW_MAX:
            return False
        return self._hist_inflight_locked() < HIST_MAX_IN_FLIGHT

    def _pump_daily_locked(self, send, next_req, make_contract, t: float, wall: float) -> None:
        """名单回填。每拍最多一条日 K，不发 reqMktData。

        已经盖住上一个交易日的从队列拿掉。
        刚取回来仍然不够新的，6 小时内不再要，避免空转把预算打满。
        """
        if not self._daily_wanted and not self._iv_wanted:
            return
        as_of = last_us_equity_session(datetime.fromtimestamp(wall, tz=timezone.utc))
        room = self._hist_room_locked(t)
        kept: list[str] = []
        issued = False
        for sym in self._daily_wanted:
            st = self._get(sym)
            self._load_disk_locked(st)
            if bars_cover_returns(st.bars, as_of):
                continue
            if self._is_persisted_no_sec_def_locked(st, wall):
                continue
            kept.append(sym)
            if issued or not room:
                continue
            if self._symbol_hist_busy(st):
                continue
            if t < st.bars_retry_at or t < st.pacing_until:
                continue
            if t < st.bars_last_sent + HIST_SAME_SYMBOL_GAP_SEC:
                continue
            if st.bars and st.bars_at and wall - st.bars_at < BARS_TTL_OFF_SEC:
                continue
            if self._issue_daily_locked(st, send, next_req, make_contract, t):
                issued = True
        self._daily_wanted = kept
        if not issued and room and self._iv_wanted:
            self._pump_iv_locked(send, next_req, make_contract, t, wall, as_of)

    def _pump_iv_locked(self, send, next_req, make_contract, t: float, wall: float, as_of: date) -> None:
        """低优回填 1 年期权 IV 日序列（OPTION_IMPLIED_VOLATILITY）。仅在日 K 队列本拍空闲且有余量时每拍至多 1 条。"""
        kept: list[str] = []
        issued = False
        iv_ttl = 24 * 3600.0
        for sym in self._iv_wanted:
            st = self._get(sym)
            self._load_disk_locked(st)
            if st.iv_bars and st.iv_bars_at and wall - st.iv_bars_at < iv_ttl:
                continue
            if self._is_persisted_no_sec_def_locked(st, wall):
                continue
            kept.append(sym)
            if issued or not bars_cover_returns(st.bars, as_of):
                continue
            if self._symbol_hist_busy(st) or st.iv_bars_req is not None:
                continue
            if t < st.iv_bars_retry_at or t < st.pacing_until:
                continue
            if t < st.bars_last_sent + HIST_SAME_SYMBOL_GAP_SEC:
                continue
            con_id = st.con_id or int(st.contract.get("con_id") or 0)
            req = next_req()
            entry = (st.symbol, "ivbars")
            prev_last_sent = st.bars_last_sent
            st.iv_bars_req = req
            st.iv_bars_sent = t
            st.bars_last_sent = t
            st.iv_bars_buf = []
            self._by_req[req] = entry
            ok = False
            try:
                ok = bool(
                    send(
                        "reqHistoricalData",
                        req,
                        make_contract(st.symbol, con_id),
                        "",
                        DURATION,
                        BAR_SIZE,
                        "OPTION_IMPLIED_VOLATILITY",
                        1,
                        FORMAT_DATE_DAILY,
                        False,
                        [],
                        now=t,
                    )
                )
            finally:
                if not ok and self._by_req.get(req) == entry:
                    self._by_req.pop(req, None)
                    if st.iv_bars_req == req:
                        st.iv_bars_req = None
                        st.iv_bars_sent = 0.0
                    st.bars_last_sent = prev_last_sent
            if ok:
                self._hist_sent.append(t)
                issued = True
        self._iv_wanted = kept

    def _issue_daily_locked(self, st: _Sym, send, next_req, make_contract, t: float) -> bool:
        con_id = st.con_id or int(st.contract.get("con_id") or 0)
        req = next_req()
        entry = (st.symbol, "bars")
        prev_last_sent = st.bars_last_sent
        st.bars_req = req
        st.bars_sent = t
        st.bars_last_sent = t
        st.bars_buf = []
        st.bars_error = ""
        self._by_req[req] = entry
        ok = False
        try:
            ok = bool(
                send(
                    "reqHistoricalData",
                    req,
                    make_contract(st.symbol, con_id),
                    "",
                    DURATION,
                    BAR_SIZE,
                    WHAT_TO_SHOW,
                    1,
                    FORMAT_DATE_DAILY,
                    False,
                    [],
                    now=t,
                )
            )
        finally:
            if not ok and self._by_req.get(req) == entry:
                self._by_req.pop(req, None)
                if st.bars_req == req:
                    st.bars_req = None
                    st.bars_sent = 0.0
                st.bars_last_sent = prev_last_sent
        if not ok:
            return False
        self._hist_sent.append(t)
        return True

    def _quote_extended_locked(self, st: _Sym) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """给行情区用的最近一段扩展 K 线。当前周期优先，否则用缓存里的 1 分钟。"""
        keys: list[str] = []
        if st.want_overnight and st.active_key and not st.active_key.endswith("|ovn"):
            keys.append(st.active_key)
        keys.append("1 min|1 D|0")
        seen: set[str] = set()
        for key in keys:
            if key in seen:
                continue
            seen.add(key)
            smart = st.extras.get(key)
            ovn = st.extras.get(f"{key}|ovn")
            smart_bars = list(smart.bars) if smart and smart.bars else []
            ovn_bars = list(ovn.bars) if ovn and ovn.bars else []
            if smart_bars or ovn_bars:
                return smart_bars, ovn_bars
        return [], []

    def _maybe_overnight_contract_locked(self, st: _Sym, send, next_req, make_contract, t: float, wall: float) -> None:
        # 23×5 SMART 单轨已覆盖 21:00–20:00 ET 全时段，退役独立 OVERNIGHT 合约查询（ADR-0010）。
        del st, send, next_req, make_contract, t, wall
        return

    def _maybe_overnight_hist_locked(self, st: _Sym, send, next_req, make_contract, t: float, wall: float) -> None:
        # 23×5 SMART useRTH=0 已直接返回夜盘+盘前+盘中+盘后四时段分钟 K，退役独立 OVERNIGHT 历史请求。
        del st, send, next_req, make_contract, t, wall
        return
        if ok:
            self._hist_sent.append(t)

    def _finish_ovn_contract_locked(self, st: _Sym) -> bool:
        st.ovn_contract_req = None
        rows = st.ovn_rows
        st.ovn_rows = []
        if not rows:
            st.ovn_contract_error = "IB 查不到夜盘合约"
            st.ovn_contract_retry_at = self._clock() + BACKOFF_CONTRACT_SEC
            return True
        rows.sort(key=lambda r: (r["currency"] != "USD", not r.get("trading_hours")))
        best = rows[0]
        old_ovn_con = int(st.ovn_contract.get("con_id") or 0)
        old_ovn_hours = str(st.ovn_contract.get("trading_hours") or "")
        st.ovn_contract = best
        st.ovn_contract_at = self._wall()
        st.ovn_contract_error = ""
        if (int(best.get("con_id") or 0) > 0 and int(best.get("con_id") or 0) != old_ovn_con) or (
            str(best.get("trading_hours") or "") and str(best.get("trading_hours") or "") != old_ovn_hours
        ):
            self._clear_ovn_backoff_locked(st)
        self._save_disk_locked(st)
        return True

    def _maybe_extra_locked(self, st, send, next_req, make_contract, t: float, wall: float, con_id: int) -> None:
        if st.active_key == DAY_SERIES_KEY:
            return
        extra = st.extras.get(st.active_key)
        if extra is None:
            return
        slow = bars_ttl(wall)
        moment = datetime.fromtimestamp(wall, tz=timezone.utc)
        ttl = series_ttl(extra.bar_size, us_session_open(moment), slow)
        fresh = extra.bars_at and wall - extra.bars_at < ttl
        if fresh or extra.req is not None or self._symbol_hist_busy(st):
            return
        if self._extra_wait_locked(st, extra, t) != 0:
            return
        req = next_req()
        entry = (st.symbol, "xbar", extra.key)
        prev_last_sent = st.bars_last_sent
        extra.req = req
        extra.sent = t
        extra.buf = []
        extra.error = ""
        st.bars_last_sent = t
        self._by_req[req] = entry
        ok = False
        try:
            ok = bool(
                send(
                    "reqHistoricalData",
                    req,
                    make_contract(st.symbol, con_id),
                    "",
                    extra.duration,
                    extra.bar_size,
                    WHAT_TO_SHOW,
                    extra.use_rth,
                    FORMAT_DATE_DAILY if _date_only_bar_size(extra.bar_size) else FORMAT_DATE_INTRADAY,
                    False,
                    [],
                    now=t,
                )
            )
        finally:
            if not ok and self._by_req.get(req) == entry:
                self._by_req.pop(req, None)
                if extra.req == req:
                    extra.req = None
                    extra.sent = 0.0
                st.bars_last_sent = prev_last_sent
        if ok:
            self._hist_sent.append(t)

    def _unpack(self, hit: tuple) -> tuple[str, str, str]:
        if len(hit) >= 3:
            return hit[0], hit[1], hit[2]
        return hit[0], hit[1], ""

    def _extra_for(self, req_id: int) -> _Extra | None:
        hit = self._extra_hit(req_id)
        return None if hit is None else hit[1]

    def _extra_hit(self, req_id: int) -> tuple[_Sym, _Extra] | None:
        hit = self._by_req.get(int(req_id))
        if hit is None or hit[1] != "xbar":
            return None
        st = self._syms.get(hit[0])
        if st is None or len(hit) < 3:
            return None
        extra = st.extras.get(hit[2])
        if extra is None:
            return None
        return st, extra

    def _minute_row(self, bar: Any) -> dict[str, Any] | None:
        date, hm = _split_stamp(getattr(bar, "date", ""))
        close = _num(getattr(bar, "close", None))
        if not date or not close:
            return None
        row: dict[str, Any] = {
            "date": date,
            "open": _num(getattr(bar, "open", None)),
            "high": _num(getattr(bar, "high", None)),
            "low": _num(getattr(bar, "low", None)),
            "close": close,
            "volume": _num(getattr(bar, "volume", None)),
        }
        wap = _num(getattr(bar, "average", None))
        if wap and wap > 0:
            row["wap"] = wap
        if hm:
            row["time"] = hm
            row["ts"] = f"{date} {hm}"
        return row

    def _cache_path(self, sym: str) -> Path | None:
        if self.cache_dir is None:
            return None
        return market_cache_file(self.cache_dir, sym)

    def _load_disk_locked(self, st: _Sym) -> None:
        if st.loaded_disk:
            return
        st.loaded_disk = True
        path = self._cache_path(st.symbol)
        if path is None or not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("详情缓存读不了：%s", path.name)
            return
        if not st.bars and isinstance(raw.get("bars"), list):
            st.bars = [r for r in raw["bars"] if isinstance(r, dict) and r.get("date")]
            st.bars_at = float(raw.get("bars_at") or 0.0)
        if not st.iv_bars and isinstance(raw.get("iv_bars"), list):
            st.iv_bars = [r for r in raw["iv_bars"] if isinstance(r, dict) and r.get("date")]
            st.iv_bars_at = float(raw.get("iv_bars_at") or 0.0)
        try:
            stamp_rev = int(raw.get("intraday_stamp_rev") or 0)
        except (TypeError, ValueError):
            stamp_rev = 0
        extras = raw.get("extras")
        if isinstance(extras, dict):
            for key, item in extras.items():
                if not isinstance(item, dict) or key in st.extras and st.extras[key].bars:
                    continue
                if not _keep_cached_extra(item, stamp_rev):
                    continue
                bars = [r for r in item.get("bars") or [] if isinstance(r, dict) and r.get("date")]
                if not bars:
                    continue
                ex = st.extras.get(key) or _Extra(key, str(item.get("bar_size") or ""), str(item.get("duration") or ""), _rth_value(item.get("use_rth"), 1), str(item.get("label") or key))
                ex.bar_size = str(item.get("bar_size") or ex.bar_size)
                ex.duration = str(item.get("duration") or ex.duration)
                ex.use_rth = _rth_value(item.get("use_rth"), ex.use_rth)
                ex.label = str(item.get("label") or ex.label)
                ex.bars = bars
                ex.bars_at = float(item.get("bars_at") or 0.0)
                st.extras[key] = ex
        if not st.contract and isinstance(raw.get("contract"), dict):
            st.contract = dict(raw["contract"])
            st.contract_at = float(raw.get("contract_at") or 0.0)
            if self.api_health is not None:
                try:
                    chk = self.api_health.inspect_contract_schedule(st.symbol, str(st.contract.get("trading_hours") or ""), fetched_at=st.contract_at, from_cache=True, now_wall=self._wall())
                    if chk.get("stale_cache"):
                        st.contract_at = 0.0
                except Exception:
                    pass
            if not st.con_id:
                st.con_id = int(st.contract.get("con_id") or 0)
        if not st.ovn_contract and isinstance(raw.get("overnight_contract"), dict):
            st.ovn_contract = dict(raw["overnight_contract"])
            st.ovn_contract_at = float(raw.get("overnight_contract_at") or 0.0)
        st.no_sec_def_at = float(raw.get("no_sec_def_at") or 0.0)
        st.no_sec_def_con_id = int(raw.get("no_sec_def_con_id") or 0)

    def purge_stale_contract_caches(self) -> int:
        """安全自愈：清理内存与磁盘中过期的旧版 16h（0400-2000）合约缓存时间戳，触发下次重拉 23×5 合约。"""
        purged = 0
        wall = self._wall()
        with self._lock:
            for st in self._syms.values():
                if not st.contract or not st.contract_at:
                    continue
                if self.api_health is not None:
                    chk = self.api_health.inspect_contract_schedule(st.symbol, str(st.contract.get("trading_hours") or ""), fetched_at=st.contract_at, from_cache=True, now_wall=wall)
                    if chk.get("stale_cache"):
                        st.contract_at = 0.0
                        self._save_disk_locked(st)
                        purged += 1
            if self.cache_dir is not None and self.cache_dir.is_dir() and self.api_health is not None:
                for path in self.cache_dir.glob("*.json"):
                    try:
                        raw = json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    if not isinstance(raw, dict):
                        continue
                    contract = raw.get("contract")
                    cat = float(raw.get("contract_at") or 0.0)
                    if not isinstance(contract, dict) or cat <= 0:
                        continue
                    sym = str(raw.get("symbol") or path.stem)
                    chk = self.api_health.inspect_contract_schedule(sym, str(contract.get("trading_hours") or ""), fetched_at=cat, from_cache=True, now_wall=wall)
                    if chk.get("stale_cache"):
                        raw["contract_at"] = 0.0
                        try:
                            tmp = path.with_suffix(".tmp")
                            tmp.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
                            os.replace(tmp, path)
                            purged += 1
                        except OSError:
                            pass
        return purged

    def _save_disk_locked(self, st: _Sym) -> None:
        path = self._cache_path(st.symbol)
        if path is None:
            return
        data = {
            "symbol": st.symbol,
            "intraday_stamp_rev": INTRADAY_STAMP_REV,
            "bars": st.bars,
            "bars_at": st.bars_at,
            "iv_bars": st.iv_bars,
            "iv_bars_at": st.iv_bars_at,
            "contract": st.contract,
            "contract_at": st.contract_at,
            "overnight_contract": st.ovn_contract,
            "overnight_contract_at": st.ovn_contract_at,
            "no_sec_def_at": st.no_sec_def_at,
            "no_sec_def_con_id": st.no_sec_def_con_id,
            "extras": {
                key: {
                    "bars": ex.bars,
                    "bars_at": ex.bars_at,
                    "bar_size": ex.bar_size,
                    "duration": ex.duration,
                    "use_rth": ex.use_rth,
                    "label": ex.label,
                }
                for key, ex in st.extras.items()
                if ex.bars
            },
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            log.warning("详情缓存写不了：%s", path.name)


_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 区间日报在缓存未命中时用 Yahoo 日 K。这里不请求 Yahoo，也不发 reqHistoricalData。
HIST_YAHOO_NOTE = (
    "日 K 只读 market_cache 里详情页已经落下的 bars（1 day / 1 Y）。"
    "本接口不向 IB 发 reqHistoricalData，也不请求 Yahoo。"
    "文件没有、日 K 为空，或请求的日期不在缓存跨度里时，fallback 为 yahoo："
    "区间日报把 Yahoo 日 K 当作指定源，不要写成引擎故障后的临时替代。"
)


def _day_text(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return ""
    if not _DAY.match(text):
        return None
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return None
    return text


def _finite(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) >= 1e300:
        return None
    return number


def _daily_bar(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    day = _day_text(row.get("date"))
    if not day:
        return None
    close = _finite(row.get("close"))
    if close is None:
        return None
    return {
        "date": day,
        "open": _finite(row.get("open")),
        "high": _finite(row.get("high")),
        "low": _finite(row.get("low")),
        "close": close,
        "volume": _finite(row.get("volume")),
    }


def _stamp_iso(stamp: float) -> str:
    if not stamp:
        return ""
    try:
        return datetime.fromtimestamp(float(stamp), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return ""


def read_cached_daily_bars(
    cache_dir: Path | str,
    symbol: str,
    *,
    start: str = "",
    end: str = "",
) -> dict[str, Any]:
    """只读详情页已经写入的日 K。

    ``bars`` 是默认的 1 年日线，不是 extras 里的分时或分钟线。
    不创建缓存目录，不调用 DetailFeed.want，因此不会向 Gateway 要历史数据。
    """
    from ibkr_engine.models import normalize_symbol

    start_day = _day_text(start)
    end_day = _day_text(end)
    base = {
        "symbol": "",
        "sec_type": "STK",
        "bar_size": BAR_SIZE,
        "duration": DURATION,
        "what_to_show": WHAT_TO_SHOW,
        "source": "market_cache",
        "cache_file": "",
        "cached": False,
        "bars_at": 0.0,
        "bars_at_utc": "",
        "start": start_day or "",
        "end": end_day or "",
        "span": {"first": "", "last": ""},
        "count": 0,
        "bars": [],
        "fallback": "yahoo",
        "note": HIST_YAHOO_NOTE,
    }
    if start_day is None or end_day is None:
        return {**base, "ok": False, "error": "start 和 end 要用 YYYY-MM-DD", "fallback": ""}
    if start_day and end_day and start_day > end_day:
        return {**base, "ok": False, "error": "start 晚于 end", "fallback": ""}
    sym = normalize_symbol(symbol)
    if not sym:
        return {**base, "ok": False, "error": "缺少或无法识别的代码", "fallback": ""}
    path = market_cache_file(cache_dir, sym)
    base["symbol"] = sym
    base["cache_file"] = path.name
    if not path.is_file():
        return {**base, "ok": True}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {**base, "ok": False, "error": "market_cache 读不了"}
    if not isinstance(raw, dict):
        return {**base, "ok": False, "error": "market_cache 格式不对"}
    stored = [_daily_bar(row) for row in raw.get("bars") or []]
    daily = [row for row in stored if row is not None]
    daily.sort(key=lambda row: row["date"])
    stamp = _finite(raw.get("bars_at")) or 0.0
    span_first = daily[0]["date"] if daily else ""
    span_last = daily[-1]["date"] if daily else ""
    shown = [
        row
        for row in daily
        if (not start_day or row["date"] >= start_day) and (not end_day or row["date"] <= end_day)
    ]
    cached = True
    fallback = "" if shown else "yahoo"
    return {
        **base,
        "ok": True,
        "cached": cached,
        "bars_at": stamp,
        "bars_at_utc": _stamp_iso(stamp),
        "span": {"first": span_first, "last": span_last},
        "count": len(shown),
        "bars": shown,
        "fallback": fallback,
    }
