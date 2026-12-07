"""走势图用的周期表和指标。只根据 IB 已经返回的 K 线计算，不访问外部行情。

周期按 IB reqHistoricalData 的 bar size 选取，时长取「一根请求就能回来、根数大约几百」的窗口：
经典 step-size 表（1 分钟配 1 天、2 分钟配 2 天、3 分钟及以上配 1 周、30 分钟及以上配 1 个月、
日线配 1 年）仍然是少打请求的稳妥做法。周 K 用 2 年、月 K 用 5 年：IB 已取消 1 分钟及以上的硬上限
（见 historical limitations 的说明），这两档大约 100 根和 60 根，一次就能回来。
五日分时不用 1 分钟线拼 5 次（1 分钟单次最长按 1 天来要），改用 5 分钟线、1 周，和「5 分」共用缓存。

季 K、年 K：IB 的 bar size 没有「1 quarter」「1 year」。这两档向 IB 要 20 年月 K（同一条缓存），
再按自然季、自然年合并开高低收和成交量。月 K 没回来或是空的，合并结果也是空的，不补阳线。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class ChartSpec:
    id: str
    label: str
    group: str  # line / k / min
    style: str  # line / candle
    bar_size: str
    duration: str
    duration_zh: str
    volume_lot: bool
    note: str = ""
    # 空字符串表示直接画 IB 返回的 K 线。quarter / year 表示先把月 K 合并再画。
    rollup: str = ""

    def key(self, use_rth: int) -> str:
        rth = self.rth(use_rth)
        return f"{self.bar_size}|{self.duration}|{rth}"

    def rth(self, use_rth: int) -> int:
        """日 / 周 / 月 / 季 / 年 K 固定常规交易时段。分钟线和分时才允许盘前盘后。"""
        if self.volume_lot:
            return 1
        return 0 if int(use_rth) == 0 else 1


# 顺序就是页面上的按钮顺序。
CHART_SPECS: tuple[ChartSpec, ...] = (
    ChartSpec("intraday", "分时", "line", "line", "1 min", "1 D", "当日", False),
    ChartSpec(
        "d5",
        "五日",
        "line",
        "line",
        "5 mins",
        "1 W",
        "近 1 周",
        False,
        note="五日用 5 分钟线连成折线。IB 单次 1 分钟线按 1 天来要，五日若按 1 分钟得连打 5 次，容易碰到频率限制。均价按每个交易日重新累计。",
    ),
    ChartSpec("day", "日K", "k", "candle", "1 day", "1 Y", "近半年", True),
    ChartSpec("week", "周K", "k", "candle", "1 week", "2 Y", "近 2 年", True),
    ChartSpec("month", "月K", "k", "candle", "1 month", "5 Y", "近 5 年", True),
    ChartSpec(
        "quarter",
        "季K",
        "k",
        "candle",
        "1 month",
        "20 Y",
        "近 20 年",
        True,
        note="季 K 用 IB 月 K 按自然季合并。没有月 K 时图是空的，不补阳线。",
        rollup="quarter",
    ),
    ChartSpec(
        "year",
        "年K",
        "k",
        "candle",
        "1 month",
        "20 Y",
        "近 20 年",
        True,
        note="年 K 用同一段 IB 月 K 按自然年合并。没有月 K 时不补 K 线。",
        rollup="year",
    ),
    ChartSpec("1min", "1分", "min", "candle", "1 min", "1 D", "当日", False),
    ChartSpec("2min", "2分", "min", "candle", "2 mins", "2 D", "近 2 日", False),
    ChartSpec("3min", "3分", "min", "candle", "3 mins", "1 W", "近 1 周", False),
    ChartSpec("5min", "5分", "min", "candle", "5 mins", "1 W", "近 1 周", False),
    ChartSpec("10min", "10分", "min", "candle", "10 mins", "1 W", "近 1 周", False),
    ChartSpec("15min", "15分", "min", "candle", "15 mins", "1 W", "近 1 周", False),
    ChartSpec("30min", "30分", "min", "candle", "30 mins", "1 M", "近 1 月", False),
    ChartSpec("60min", "60分", "min", "candle", "1 hour", "1 M", "近 1 月", False),
)

SPEC_BY_ID: dict[str, ChartSpec] = {s.id: s for s in CHART_SPECS}
DAY_SPEC = SPEC_BY_ID["day"]
DAY_SERIES_KEY = DAY_SPEC.key(1)

OVERLAYS = (
    {"id": "ma", "label": "MA"},
    {"id": "ema", "label": "EMA"},
    {"id": "boll", "label": "BOLL"},
    {"id": "none", "label": "无主图"},
)
SUBS = (
    {"id": "vol", "label": "VOL"},
    {"id": "macd", "label": "MACD"},
    {"id": "kdj", "label": "KDJ"},
    {"id": "rsi", "label": "RSI"},
)

# 分钟线盘中 60 秒才重取一次 reqHistoricalData。日 / 周 / 月沿用原来的日 K 缓存时间。
# 分时末笔不靠这次重取，走面板 SSE 的 stock 事件（和持仓同一条通道）。
INTRADAY_TTL_SESSION_SEC = 60.0
# 单次返回给页面的上限。指标先用全部数据算完再截，避免把均线截断。
# 四时段 1 分钟大约 960（盘前到盘后）+ 夜盘；周日夜盘更长。3 分钟近一周也会过 1500。
MAX_BARS_OUT = 3200


def normalize_view(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    if text in SPEC_BY_ID:
        return text
    aliases = {
        "分时": "intraday",
        "五日": "d5",
        "5d": "d5",
        "day": "day",
        "1d": "day",
        "daily": "day",
        "week": "week",
        "month": "month",
        "quarter": "quarter",
        "季": "quarter",
        "季k": "quarter",
        "year": "year",
        "年": "year",
        "年k": "year",
        "1m": "1min",
        "2m": "2min",
        "3m": "3min",
        "5m": "5min",
        "10m": "10min",
        "15m": "15min",
        "30m": "30min",
        "60m": "60min",
        "1h": "60min",
    }
    return aliases.get(text, "day")


def spec_for(view: Any) -> ChartSpec:
    return SPEC_BY_ID[normalize_view(view)]


def views_public() -> list[dict[str, str]]:
    return [
        {"id": s.id, "label": s.label, "group": s.group, "style": s.style, "bar_size": s.bar_size, "duration": s.duration}
        for s in CHART_SPECS
    ]


def bar_size_zh(bar_size: str) -> str:
    """表头用的中文周期。只改给人看的字，不能拿去当 reqHistoricalData 的 bar size 或缓存键。"""
    text = " ".join(str(bar_size or "").split())
    exact = {
        "1 min": "每分钟",
        "1 hour": "每小时",
        "1 day": "每日",
        "1 week": "每周",
        "1 month": "每月",
    }
    if text in exact:
        return exact[text]
    parts = text.split(" ")
    if len(parts) == 2 and parts[0].isdigit():
        n = int(parts[0])
        unit = {
            "min": "分钟",
            "mins": "分钟",
            "hour": "小时",
            "hours": "小时",
            "day": "日",
            "days": "日",
            "week": "周",
            "weeks": "周",
            "month": "月",
            "months": "月",
        }.get(parts[1])
        if unit:
            if n == 1 and unit == "分钟":
                return "每分钟"
            if n == 1 and unit == "小时":
                return "每小时"
            if n == 1 and unit == "日":
                return "每日"
            if n == 1 and unit == "周":
                return "每周"
            if n == 1 and unit == "月":
                return "每月"
            return f"每 {n} {unit}"
    return text


def series_ttl(bar_size: str, session_open: bool, slow_ttl: float) -> float:
    if bar_size in ("1 day", "1 week", "1 month"):
        return slow_ttl
    return INTRADAY_TTL_SESSION_SEC if session_open else slow_ttl


def moving_average(values: list[float | None], n: int) -> list[float | None]:
    """简单移动平均。前 n-1 个没有值。中间遇到空值就重新累计。"""
    out: list[float | None] = []
    window: list[float] = []
    total = 0.0
    for value in values:
        if value is None:
            window = []
            total = 0.0
            out.append(None)
            continue
        window.append(float(value))
        total += float(value)
        if len(window) > n:
            total -= window.pop(0)
        out.append(round(total / n, 4) if len(window) == n else None)
    return out


def ema(values: list[float | None], n: int) -> list[float | None]:
    """指数移动平均。前 n 个收盘的均值当作第一颗种子，之后按 2/(n+1) 递推。"""
    out: list[float | None] = [None] * len(values)
    k = 2.0 / (n + 1)
    seed: list[float] = []
    prev: float | None = None
    for i, value in enumerate(values):
        if value is None:
            seed = []
            prev = None
            continue
        number = float(value)
        if prev is None:
            seed.append(number)
            if len(seed) == n:
                prev = sum(seed) / n
                out[i] = round(prev, 4)
            continue
        prev = prev + k * (number - prev)
        out[i] = round(prev, 4)
    return out


def _window_ready(values: list[float | None], i: int, n: int) -> list[float] | None:
    chunk = values[i - n + 1 : i + 1]
    if len(chunk) < n or any(v is None for v in chunk):
        return None
    return [float(v) for v in chunk if v is not None]


def bollinger(values: list[float | None], n: int = 20, k: float = 2.0) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """布林带。中轨是 n 日均线，标准差用这 n 个数的总体标准差（除以 n）。"""
    mid: list[float | None] = []
    up: list[float | None] = []
    dn: list[float | None] = []
    for i in range(len(values)):
        chunk = _window_ready(values, i, n)
        if chunk is None:
            mid.append(None)
            up.append(None)
            dn.append(None)
            continue
        mean = sum(chunk) / n
        var = sum((x - mean) ** 2 for x in chunk) / n
        std = var ** 0.5
        mid.append(round(mean, 4))
        up.append(round(mean + k * std, 4))
        dn.append(round(mean - k * std, 4))
    return mid, up, dn


def macd(
    values: list[float | None], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """MACD。DIF = EMA(fast) − EMA(slow)，DEA = DIF 的 EMA(signal)，柱 = (DIF − DEA) × 2。

    柱乘 2 是国内行情软件（含长桥经典图）的习惯，和国际上只画 DIF−DEA 的柱不一样。
    """
    fast_l = ema(values, fast)
    slow_l = ema(values, slow)
    dif: list[float | None] = []
    for a, b in zip(fast_l, slow_l):
        dif.append(None if a is None or b is None else a - b)
    dea = ema(dif, signal)
    hist: list[float | None] = []
    out_dif: list[float | None] = []
    out_dea: list[float | None] = []
    for d, s in zip(dif, dea):
        if d is None or s is None:
            out_dif.append(None)
            out_dea.append(None)
            hist.append(None)
            continue
        out_dif.append(round(d, 4))
        out_dea.append(round(s, 4))
        hist.append(round((d - s) * 2, 4))
    return out_dif, out_dea, hist


def kdj(
    highs: list[float | None], lows: list[float | None], closes: list[float | None], n: int = 9, m1: int = 3, m2: int = 3
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """KDJ。RSV 用 n 根的最高最低，K、D 用通达信 SMA(X, M, 1)，初值 50。J = 3K − 2D。

    最高和最低相等时 RSV 取 50，避免除以 0。
    """
    k_prev = 50.0
    d_prev = 50.0
    ks: list[float | None] = []
    ds: list[float | None] = []
    js: list[float | None] = []
    for i, close in enumerate(closes):
        if close is None or i < n - 1:
            ks.append(None)
            ds.append(None)
            js.append(None)
            continue
        hh = [h for h in highs[i - n + 1 : i + 1] if h is not None]
        ll = [l for l in lows[i - n + 1 : i + 1] if l is not None]
        if len(hh) < n or len(ll) < n:
            ks.append(None)
            ds.append(None)
            js.append(None)
            continue
        high = max(hh)
        low = min(ll)
        if high == low:
            rsv = 50.0
        else:
            rsv = (float(close) - low) / (high - low) * 100.0
        k_prev = (rsv + (m1 - 1) * k_prev) / m1
        d_prev = (k_prev + (m2 - 1) * d_prev) / m2
        ks.append(round(k_prev, 4))
        ds.append(round(d_prev, 4))
        js.append(round(3 * k_prev - 2 * d_prev, 4))
    return ks, ds, js


def rsi(closes: list[float | None], n: int = 14) -> list[float | None]:
    """RSI（Wilder）。第一段用 n 个涨跌的平均，之后用 (前值×(n−1) + 本次) / n。全程上涨时为 100。"""
    out: list[float | None] = [None] * len(closes)
    gains: list[float] = []
    losses: list[float] = []
    avg_gain: float | None = None
    avg_loss: float | None = None
    prev: float | None = None
    for i, close in enumerate(closes):
        if close is None:
            prev = None
            gains = []
            losses = []
            avg_gain = None
            avg_loss = None
            continue
        price = float(close)
        if prev is None:
            prev = price
            continue
        change = price - prev
        prev = price
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        if avg_gain is None or avg_loss is None:
            gains.append(gain)
            losses.append(loss)
            if len(gains) < n:
                continue
            avg_gain = sum(gains) / n
            avg_loss = sum(losses) / n
        else:
            avg_gain = (avg_gain * (n - 1) + gain) / n
            avg_loss = (avg_loss * (n - 1) + loss) / n
        if avg_loss == 0:
            out[i] = 100.0 if avg_gain and avg_gain > 0 else 50.0
        else:
            rs = avg_gain / avg_loss
            out[i] = round(100.0 - 100.0 / (1.0 + rs), 4)
    return out


def _sort_key(row: dict[str, Any]) -> str:
    return str(row.get("ts") or f"{row.get('date') or ''} {row.get('time') or ''}".strip())


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def daily_close_map(bars: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in bars:
        date = str(row.get("date") or "")[:10]
        close = _f(row.get("close"))
        if date and close is not None and close > 0:
            out[date] = close
    return out


def ref_close(date: str, closes: dict[str, float], fallback: float | None, latest_date: str) -> float | None:
    """这一交易日的昨收：日 K 里早于当天的最近收盘。没有日 K 时，只给最新一天用行情昨收。"""
    prior = [d for d in closes if d < date]
    if prior:
        return closes[max(prior)]
    if fallback is not None and date == latest_date:
        return fallback
    return None


def annotate(
    rows: list[dict[str, Any]],
    *,
    volume_lot: bool,
    line: bool,
    keep_avg: bool = False,
    ref_of: Callable[[str], float | None] | None = None,
) -> list[dict[str, Any]]:
    """给排好序的 K 线加上均线、布林、MACD、KDJ、RSI、分时均价和涨跌。"""
    ordered = sorted(rows, key=_sort_key)
    closes = [_f(r.get("close")) for r in ordered]
    highs = [_f(r.get("high")) if _f(r.get("high")) is not None else _f(r.get("close")) for r in ordered]
    lows = [_f(r.get("low")) if _f(r.get("low")) is not None else _f(r.get("close")) for r in ordered]
    vols = [
        (_f(r.get("volume")) * 100.0 if volume_lot else _f(r.get("volume")))
        if _f(r.get("volume")) is not None
        else None
        for r in ordered
    ]
    ma5 = moving_average(closes, 5)
    ma10 = moving_average(closes, 10)
    ma20 = moving_average(closes, 20)
    ma50 = moving_average(closes, 50)
    ma60 = moving_average(closes, 60)
    vma5 = moving_average(vols, 5)
    vma20 = moving_average(vols, 20)
    ema12 = ema(closes, 12)
    ema26 = ema(closes, 26)
    boll_mid, boll_up, boll_dn = bollinger(closes, 20, 2.0)
    macd_dif, macd_dea, macd_hist = macd(closes)
    k_line, d_line, j_line = kdj(highs, lows, closes)
    rsi14 = rsi(closes, 14)
    dates = [str(r.get("date") or "")[:10] for r in ordered]
    latest = dates[-1] if dates else ""
    avgs = _session_avg(ordered, dates)
    out: list[dict[str, Any]] = []
    prev_close: float | None = None
    for i, row in enumerate(ordered):
        close = closes[i]
        vol = _f(row.get("volume"))
        if vol is not None and volume_lot:
            vol = vol * 100.0
        date = dates[i]
        # 夜盘的日历日是前一天，昨收要按它所属的常规交易日（session_date）取。
        ref_key = str(row.get("session_date") or date)[:10]
        ref = ref_of(ref_key) if ref_of else None
        bar_ref = prev_close
        base_ref = ref if line else bar_ref
        chg = chg_pct = None
        if close is not None and base_ref:
            chg = round(close - base_ref, 4)
            chg_pct = chg / base_ref
        item = {
            "date": date,
            "time": row.get("time") or "",
            "ts": row.get("ts") or (f"{date} {row.get('time')}".strip() if row.get("time") else date),
            "session": row.get("session") or "",
            "session_zh": row.get("session_zh") or "",
            "session_date": str(row.get("session_date") or date)[:10],
            "open": _f(row.get("open")),
            "high": highs[i],
            "low": lows[i],
            "close": close,
            "volume": vol,
            "vma5": vma5[i],
            "vma20": vma20[i],
            "avg": avgs[i] if (line or keep_avg) else None,
            "ref": base_ref,
            "chg": chg,
            "chg_pct": chg_pct,
            "ma5": ma5[i],
            "ma10": ma10[i],
            "ma20": ma20[i],
            "ma50": ma50[i],
            "ma60": ma60[i],
            "ema12": ema12[i],
            "ema26": ema26[i],
            "boll_mid": boll_mid[i],
            "boll_up": boll_up[i],
            "boll_dn": boll_dn[i],
            "macd": macd_dif[i],
            "macd_signal": macd_dea[i],
            "macd_hist": macd_hist[i],
            "k": k_line[i],
            "d": d_line[i],
            "j": j_line[i],
            "rsi": rsi14[i],
        }
        out.append(item)
        if close is not None:
            prev_close = close
    return out


def _session_avg(rows: list[dict[str, Any]], dates: list[str]) -> list[float | None]:
    """分时均价：只累计盘中 09:30–16:00，每个常规交易日重新算。

    盘前、盘后、夜盘不计入（2026-10-05 定）。这三段的均价留空，线在图上断开。
    有 bar 的 wap 就用 wap，否则用 (高+低+收)/3，成交量加权。
    """
    from ibkr_engine.session_bands import in_regular_session

    out: list[float | None] = []
    cum_v = 0.0
    cum_pv = 0.0
    last_date = None
    last_avg: float | None = None
    for row, date in zip(rows, dates):
        day = str(row.get("session_date") or date)[:10]
        if day != last_date:
            cum_v = 0.0
            cum_pv = 0.0
            last_avg = None
            last_date = day
        if not in_regular_session(row):
            out.append(None)
            continue
        vol = _f(row.get("volume")) or 0.0
        wap = _f(row.get("wap"))
        if wap is None or wap <= 0:
            parts = [x for x in (_f(row.get("high")), _f(row.get("low")), _f(row.get("close"))) if x is not None]
            wap = sum(parts) / len(parts) if parts else None
        if vol > 0 and wap is not None and wap > 0:
            cum_v += vol
            cum_pv += wap * vol
            last_avg = round(cum_pv / cum_v, 4)
        out.append(last_avg)
    return out


def rollup_bars(rows: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """把月 K 收成自然季或自然年。只合并手里已有的 K 线，缺的季度、年份不补一根。

    开盘取该段第一根的开盘，最高取最高，最低取最低，收盘取最后一根的收盘，成交量相加。
    日期用该段最后一根的日期。输入没有可用的月 K 时返回空列表。
    """
    if kind not in ("quarter", "year"):
        return []
    usable: list[tuple[tuple[int, int], str, dict[str, Any], float]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        date = str(row.get("date") or "")[:10]
        key = _rollup_key(date, kind)
        close = _f(row.get("close"))
        if key is None or close is None:
            continue
        usable.append((key, date, row, close))
    usable.sort(key=lambda item: (item[1], item[0]))
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    current_key: tuple[int, int] | None = None
    for key, date, row, close in usable:
        high = _f(row.get("high"))
        low = _f(row.get("low"))
        open_ = _f(row.get("open"))
        vol = _f(row.get("volume"))
        if current is None or key != current_key:
            current = {
                "date": date,
                "time": "",
                "open": close if open_ is None else open_,
                "high": close if high is None else high,
                "low": close if low is None else low,
                "close": close,
                "volume": vol,
            }
            current_key = key
            out.append(current)
            continue
        if high is not None:
            current["high"] = max(float(current["high"]), high)
        elif close > float(current["high"]):
            current["high"] = close
        if low is not None:
            current["low"] = min(float(current["low"]), low)
        elif close < float(current["low"]):
            current["low"] = close
        current["close"] = close
        current["date"] = date
        if vol is not None:
            current["volume"] = vol if current["volume"] is None else float(current["volume"]) + vol
    return out


def _rollup_key(date: str, kind: str) -> tuple[int, int] | None:
    parts = date.split("-")
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return None
    year = int(parts[0])
    month = int(parts[1])
    if year < 1900 or month < 1 or month > 12:
        return None
    if kind == "year":
        return (year, 0)
    return (year, (month - 1) // 3)


def prepare_series(
    bars: list[dict[str, Any]],
    spec: ChartSpec,
    *,
    prev_map: dict[str, float] | None = None,
    fallback_prev: float | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    rows = [b for b in bars if isinstance(b, dict) and b.get("date") and _f(b.get("close"))]
    if spec.rollup:
        rows = rollup_bars(rows, spec.rollup)
    if not rows:
        return []
    dates = [str(r.get("date") or "")[:10] for r in rows]
    latest = max(dates) if dates else ""
    closes = prev_map or {}

    def ref_of(date: str) -> float | None:
        return ref_close(date, closes, fallback_prev, latest)

    # 分钟 K 线默认仍是蜡烛；页面可在本地改成折线，所以均价一并算好。涨跌基准不改，缓存键也不改。
    ann = annotate(
        rows,
        volume_lot=spec.volume_lot,
        line=spec.style == "line",
        keep_avg=spec.group == "min",
        ref_of=ref_of if spec.style == "line" else None,
    )
    if spec.id == "day":
        keep = 126 if limit is None else limit
        return ann[-keep:]
    if limit is not None:
        return ann[-limit:]
    if len(ann) > MAX_BARS_OUT:
        return ann[-MAX_BARS_OUT:]
    return ann


def prev_close_line(series: list[dict[str, Any]]) -> float | None:
    """只有整段共用一个昨收时才画横线（当日分时）。五日每天的昨收不同，不画一条横线。"""
    refs = {row.get("ref") for row in series if row.get("ref")}
    if len(refs) == 1:
        return float(next(iter(refs)))
    return None
