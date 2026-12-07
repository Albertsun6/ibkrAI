"""模块 1「选股 · 大盘高波」量化指标与交易摩擦纯计算引擎（WBS 1.1.3 / 1.1.2）。

职责边界：
- 纯本地计算，不发起网络请求、不触碰下单边界。
- 严格遵循业界标杆口径：
  - ADR%：Qullamaggie 20 日平均日内振幅 mean((H/L - 1) * 100)
  - ATR%：20 日含隔夜跳空真实波幅均值 ÷ 参考现价 × 100
  - rVol：SMB Capital 相对 20 日均量倍数（盘中按已开盘时长折算，剔除当日未走完 K 线防重复计入）
  - RS：池内横截面相对强度百分位（21d 40% + 63d 30% + 126d 30%，0–100）
  - IV / IV Rank / IV%：Tastytrade 52w IV Rank 与 F3 52w IV 百分位（无期权 IV 数据时严格返回 None，绝不用 HV 冒充）
  - 交易摩擦兜底：对 stock_picks.json 缺少流动性估算的标的，用 market_cache 近 63 日日 K 按 Corwin-Schultz (2012)
    与 pool_scores.csv 300 只基准尺子同口径补算 adv_usd / spread_pct / liq_score。
  - ADR 美元市值兜底：仅对 Finnhub 返回非美元本币导致 mcap=None 的美股 ADR（如 TSM，1 ADS = 5 股 2330.TW）
    按折算后 ADS 总股本 × 美元现价回填，不修改 list_metrics.align_fundamentals_usd 既有拒收台币行为。
"""

from __future__ import annotations

import csv
import math
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.bar_freshness import bars_cover_returns
from ibkr_engine.expected_range import normalize_iv
from ibkr_engine.us_session import is_early_close, session_status

# 经 20-F / IR 核实的非美元本币上市美股 ADR 折算后 ADS 总股本（1 TSM ADS = 5 股台积电普通股）。
ADR_ADS_SHARES: dict[str, float] = {
    "TSM": 5_186_546_648.0,
}

# 300 只流动性基准尺子（由 restart/screening/picks/run_picks.py 生成并入库）
_DEFAULT_RULER_PATH = Path(__file__).resolve().parents[3] / "screening" / "picks" / "output" / "pool_scores.csv"
_DEFAULT_ENGINE_YAML = Path(__file__).resolve().parents[2] / "config" / "engine.yaml"
_RULER_CACHE: dict[str, tuple[int, int, dict[str, list[float]]]] = {}

SCREENING_CONFIG_FILE = "screening_config.json"
DEFAULT_SCREENING_CONFIG: dict[str, Any] = {
    "min_mcap_yi_usd": 100.0,
    "mega_mcap_yi_usd": 2000.0,
    "min_adr20_pct": 3.0,
    "max_spread_pct": 2.5,
    "min_liquidity_score": 6,
    "last_scan_at": "",
}

_MIN_VOL_DAYS = 10
_ADR_WINDOW = 20
_ATR_WINDOW = 20
_RVOL_WINDOW = 20
_FRICTION_WINDOW = 63
_FRICTION_MIN_DAYS = 20
_IV_MIN_SAMPLES = 60
_RS_WEIGHTS: tuple[tuple[int, float], ...] = ((21, 0.4), (63, 0.3), (126, 0.3))


def _finite(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return num


def _parse_day(value: Any) -> date | None:
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def resolve_adr_usd_cap(
    symbol: str,
    mcap: float | None,
    shares: float | None,
    usd_price: float | None,
    row: dict[str, Any] | None = None,
) -> tuple[float | None, float | None, str]:
    """当 mcap 缺失且命中已知 ADR ADS 股本时，用美元现价 × ADS 总股本回填美元市值。"""
    mcap_val = _finite(mcap)
    shares_val = _finite(shares)
    if mcap_val is not None and mcap_val > 0:
        return mcap_val, shares_val, ""
    px = _finite(usd_price)
    if px is None or px <= 0:
        return mcap_val, shares_val, ""
    sym = str(symbol or "").strip().upper()
    ads = _finite((row or {}).get("shares_ads"))
    if ads is None or ads <= 0:
        ads = ADR_ADS_SHARES.get(sym)
    if ads is None or ads <= 0:
        return mcap_val, shares_val, ""
    return round(px * ads, 2), ads, "adr_ads_shares"


def clean_ohlcv_bars(bars: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """按日期去重升序排列的有效日 K 序列。"""
    by_day: dict[str, dict[str, Any]] = {}
    for row in bars or []:
        if not isinstance(row, dict):
            continue
        day = _parse_day(row.get("date"))
        close = _finite(row.get("close"))
        if day is None or close is None or close <= 0:
            continue
        high = _finite(row.get("high"))
        low = _finite(row.get("low"))
        vol = _finite(row.get("volume"))
        by_day[day.isoformat()] = {
            "date": day.isoformat(),
            "high": high if high is not None and high > 0 else close,
            "low": low if low is not None and low > 0 else close,
            "close": close,
            "volume": vol if vol is not None and vol >= 0 else 0.0,
        }
    return [by_day[k] for k in sorted(by_day)]


def _rth_progress(moment: datetime | None, as_of: date) -> tuple[bool, float, float]:
    """返回 (是否处于美股常规盘中, 已开盘分钟数, 当日盘中总分钟数)。"""
    if moment is None:
        return False, 0.0, 390.0
    st = session_status(moment)
    if st.get("kind") != "rth":
        return False, 0.0, 390.0
    et_hm = str(st.get("et") or "")
    try:
        hh, mm = et_hm.split(":", 1)
        now_min = int(hh) * 60 + int(mm)
    except (ValueError, TypeError):
        return False, 0.0, 390.0
    total = 210.0 if is_early_close(as_of) else 390.0
    elapsed = max(0.0, float(now_min - (9 * 60 + 30)))
    return True, min(elapsed, total), total


def _completed_bars(
    cleaned: list[dict[str, Any]],
    *,
    as_of: date | None,
    rth_open: bool,
) -> list[dict[str, Any]]:
    """若当前处于常规盘中且最后一根日 K 为当日未收盘 bar，则将其剥离。"""
    if not cleaned:
        return []
    if rth_open and as_of is not None and cleaned[-1]["date"] == as_of.isoformat():
        return cleaned[:-1]
    return cleaned


def compute_adr20(
    cleaned: list[dict[str, Any]],
    *,
    as_of: date | None = None,
    rth_open: bool = False,
) -> float | None:
    """Qullamaggie 20 日 ADR% = mean((High / Low - 1) * 100)。"""
    if not cleaned:
        return None
    if as_of is not None and not bars_cover_returns(cleaned, as_of):
        return None
    done = _completed_bars(cleaned, as_of=as_of, rth_open=rth_open)
    valid = [b for b in done if b["high"] >= b["low"] > 0]
    window = valid[-_ADR_WINDOW:]
    if len(window) < _MIN_VOL_DAYS:
        return None
    adr = sum((b["high"] / b["low"] - 1.0) * 100.0 for b in window) / len(window)
    return round(adr, 2)


def compute_atr20_pct(
    cleaned: list[dict[str, Any]],
    *,
    ref_price: float | None = None,
    as_of: date | None = None,
    rth_open: bool = False,
) -> float | None:
    """20 日含隔夜跳空真实波幅均值占参考价百分比（ATR%）。"""
    if not cleaned:
        return None
    if as_of is not None and not bars_cover_returns(cleaned, as_of):
        return None
    done = _completed_bars(cleaned, as_of=as_of, rth_open=rth_open)
    if len(done) < _MIN_VOL_DAYS + 1:
        return None
    trs: list[float] = []
    for idx in range(1, len(done)):
        cur = done[idx]
        prev_c = done[idx - 1]["close"]
        tr = max(cur["high"] - cur["low"], abs(cur["high"] - prev_c), abs(cur["low"] - prev_c))
        if math.isfinite(tr) and tr >= 0:
            trs.append(tr)
    window = trs[-_ATR_WINDOW:]
    if len(window) < _MIN_VOL_DAYS:
        return None
    px = _finite(ref_price)
    if px is None or px <= 0:
        px = done[-1]["close"]
    if px is None or px <= 0:
        return None
    atr_abs = sum(window) / len(window)
    return round((atr_abs / px) * 100.0, 2)


def compute_rvol(
    cleaned: list[dict[str, Any]],
    *,
    as_of: date | None = None,
    moment: datetime | None = None,
    live_vol: float | None = None,
) -> float | None:
    """SMB Capital 20 日相对成交量倍数（rVol）。

    - 常规盘中且开盘 >= 5 分钟、存在实时成交量时，按已开盘时长折算全天节奏，除以此前 20 日均量。
    - 休市/周末/盘前或无实时成交量时，用最近一根完整交易日成交量除以其前 20 个完整交易日均量。
    """
    if not cleaned:
        return None
    if as_of is not None and not bars_cover_returns(cleaned, as_of):
        return None
    rth_open, elapsed_min, total_min = _rth_progress(moment, as_of) if as_of is not None else (False, 0.0, 390.0)
    done = _completed_bars(cleaned, as_of=as_of, rth_open=rth_open)
    vols = [b["volume"] for b in done if b["volume"] > 0]
    lv = _finite(live_vol)
    if rth_open and lv is not None and lv > 0 and elapsed_min >= 5.0:
        base_window = vols[-_RVOL_WINDOW:]
        if len(base_window) < _MIN_VOL_DAYS:
            return None
        avg20 = sum(base_window) / len(base_window)
        if avg20 <= 0:
            return None
        projected = lv * (total_min / max(elapsed_min, 15.0))
        return round(projected / avg20, 2)
    # 离线/盘后/休市：最近一个完整交易日成交量 ÷ 其前 20 日均量（不重复计入自身）
    if len(vols) < _MIN_VOL_DAYS + 1:
        return None
    latest_vol = vols[-1]
    prior_window = vols[-(_RVOL_WINDOW + 1) : -1]
    avg20 = sum(prior_window) / len(prior_window)
    if avg20 <= 0:
        return None
    return round(latest_vol / avg20, 2)


def compute_rs_raw(
    cleaned: list[dict[str, Any]],
    *,
    ref_price: float | None = None,
    as_of: date | None = None,
    rth_open: bool = False,
) -> float | None:
    """单只股票的多周期加权动量原始得分（21d 40% + 63d 30% + 126d 30%）。"""
    if not cleaned:
        return None
    if as_of is not None and not bars_cover_returns(cleaned, as_of):
        return None
    done = _completed_bars(cleaned, as_of=as_of, rth_open=rth_open)
    if not done:
        return None
    px = _finite(ref_price)
    if px is None or px <= 0:
        px = done[-1]["close"]
        history = done[:-1]
    else:
        history = [b for b in done if as_of is None or b["date"] < as_of.isoformat()]
        if not history:
            history = done[:-1]
    if px is None or px <= 0 or len(history) < 21:
        return None
    weighted_sum = 0.0
    weight_total = 0.0
    for sessions, weight in _RS_WEIGHTS:
        if len(history) >= sessions:
            base = history[-sessions]["close"]
            if base > 0:
                weighted_sum += weight * ((px / base - 1.0) * 100.0)
                weight_total += weight
    if weight_total <= 0:
        return None
    return weighted_sum / weight_total


def compute_cross_sectional_rs(
    raw_scores: dict[str, float | None],
    *,
    min_pool: int = 5,
) -> dict[str, float | None]:
    """将池内多周期动量原始分转为 0–100 横截面中位百分位。"""
    valid = [(sym, val) for sym, val in raw_scores.items() if val is not None and math.isfinite(val)]
    out: dict[str, float | None] = {sym: None for sym in raw_scores}
    n = len(valid)
    if n < max(1, int(min_pool)):
        return out
    vals = [val for _, val in valid]
    for sym, val in valid:
        less = sum(1 for other in vals if other < val)
        equal = sum(1 for other in vals if other == val)
        out[sym] = round(((less + 0.5 * equal) / n) * 100.0, 1)
    return out


def compute_iv_metrics(
    live_iv_decimal: Any,
    iv_bars: list[dict[str, Any]] | None,
) -> dict[str, float | None]:
    """计算期权年化 IV（%）、Tastytrade 52w IV Rank（0–100）与 F3 52w IV 百分位（0–100）。

    严格原则：没有真实期权 IV 数据时全部返回 None，绝不用历史波动率 HV 冒充。
    """
    hist_pcts: list[float] = []
    for row in iv_bars or []:
        if not isinstance(row, dict):
            continue
        val = normalize_iv(row.get("close"))
        if val is not None:
            hist_pcts.append(val * 100.0)
    live = normalize_iv(live_iv_decimal)
    cur_pct = (live * 100.0) if live is not None else (hist_pcts[-1] if hist_pcts else None)
    if cur_pct is None:
        return {"iv": None, "iv_rank": None, "iv_pct": None}
    iv_out = round(cur_pct, 2)
    if len(hist_pcts) < _IV_MIN_SAMPLES:
        return {"iv": iv_out, "iv_rank": None, "iv_pct": None}
    window = hist_pcts[-252:]
    lo = min(window)
    hi = max(window)
    if hi - lo > 1e-6:
        rank = max(0.0, min(100.0, ((cur_pct - lo) / (hi - lo)) * 100.0))
        iv_rank: float | None = round(rank, 1)
    else:
        iv_rank = None
    below = sum(1 for x in window if x < cur_pct)
    iv_pct = round((below / len(window)) * 100.0, 1)
    return {"iv": iv_out, "iv_rank": iv_rank, "iv_pct": iv_pct}


def corwin_schultz_spread_pct(cleaned: list[dict[str, Any]], n_days: int = _FRICTION_WINDOW) -> float | None:
    """Corwin & Schultz (2012) 两日高低价点差估计（含隔夜跳空调整，负值截断为 0），返回百分数点数。"""
    valid = [b for b in cleaned if b["volume"] > 0 and b["high"] >= b["low"] > 0]
    window = valid[-(n_days + 1) :]
    if len(window) < 2:
        return None
    k = 3.0 - 2.0 * math.sqrt(2.0)
    estimates: list[float] = []
    for idx in range(1, len(window)):
        h0, l0, pc = window[idx - 1]["high"], window[idx - 1]["low"], window[idx - 1]["close"]
        h1, l1 = window[idx]["high"], window[idx]["low"]
        if pc > h1:
            shift = pc - h1
            h1, l1 = h1 + shift, l1 + shift
        elif pc < l1:
            shift = l1 - pc
            h1, l1 = h1 - shift, l1 - shift
        if min(l0, l1) <= 0:
            continue
        beta = math.log(h0 / l0) ** 2 + math.log(h1 / l1) ** 2
        gamma = math.log(max(h0, h1) / min(l0, l1)) ** 2
        alpha = (math.sqrt(2.0 * beta) - math.sqrt(beta)) / k - math.sqrt(gamma / k)
        exp_a = math.exp(min(alpha, 20.0))
        s = max(2.0 * (exp_a - 1.0) / (1.0 + exp_a), 0.0)
        estimates.append(s * 100.0)
    if not estimates:
        return None
    return round(sum(estimates) / len(estimates), 4)


def load_pool_ruler(path: Path | None = None) -> dict[str, list[float]]:
    """读取 300 只流动性打分基准尺子（按文件 mtime+size 缓存）。"""
    bundled_root = getattr(sys, "_MEIPASS", None)
    if path is None and bundled_root is not None:
        path = Path(bundled_root) / "config" / "market-ruler.csv"
    target = Path(path or _DEFAULT_RULER_PATH)
    key = str(target)
    try:
        st = target.stat()
    except OSError:
        return {"adv_usd": [], "spread_pct": [], "avg_volume": []}
    cached = _RULER_CACHE.get(key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    adv_list: list[float] = []
    spread_list: list[float] = []
    vol_list: list[float] = []
    try:
        with target.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for rec in reader:
                if str(rec.get("in_pool") or "").strip().lower() != "true":
                    continue
                a = _finite(rec.get("adv_usd"))
                sp = _finite(rec.get("spread_pct"))
                v = _finite(rec.get("avg_volume"))
                if a is not None and sp is not None and v is not None:
                    adv_list.append(a)
                    spread_list.append(sp)
                    vol_list.append(v)
    except OSError:
        return {"adv_usd": [], "spread_pct": [], "avg_volume": []}
    ruler = {"adv_usd": adv_list, "spread_pct": spread_list, "avg_volume": vol_list}
    _RULER_CACHE[key] = (st.st_mtime_ns, st.st_size, ruler)
    return ruler


def _score_against(ref: list[float], value: float | None, *, ascending: bool) -> int | None:
    n = len(ref)
    if n == 0 or value is None or not math.isfinite(value):
        return None
    better = sum(1 for x in ref if (x < value if ascending else x > value))
    rank = min(better + 1, n)
    return int(10 - math.floor((rank - 1) * 10 / n))


def compute_friction_metrics(
    row: dict[str, Any] | None,
    cleaned: list[dict[str, Any]],
    *,
    ruler_path: Path | None = None,
) -> dict[str, Any]:
    """返回交易摩擦指标：liq_score (1-10)、adv_usd (美元)、spread_pct (百分数)、spread_src。"""
    src_row = row or {}
    liq = _finite(src_row.get("liquidity_score_num"))
    adv = _finite(src_row.get("adv_usd_num"))
    spread = _finite(src_row.get("spread_pct_num"))
    spread_src = str(src_row.get("spread_source") or "").strip()
    if liq is not None and adv is not None and spread is not None:
        return {
            "liq_score": int(_round_half_up(liq)),
            "adv_usd": round(adv, 0),
            "spread_pct": round(spread, 4),
            "spread_src": spread_src or "stock_picks",
        }
    valid = [b for b in cleaned if b["volume"] > 0]
    if len(valid) < _FRICTION_MIN_DAYS:
        return {
            "liq_score": int(_round_half_up(liq)) if liq is not None else None,
            "adv_usd": round(adv, 0) if adv is not None else None,
            "spread_pct": round(spread, 4) if spread is not None else None,
            "spread_src": spread_src,
        }
    window = valid[-_FRICTION_WINDOW:]
    calc_adv = adv if adv is not None else (sum(b["close"] * b["volume"] for b in window) / len(window))
    calc_vol = sum(b["volume"] for b in window) / len(window)
    calc_spread = spread if spread is not None else corwin_schultz_spread_pct(valid, n_days=_FRICTION_WINDOW)
    calc_liq: int | None = int(_round_half_up(liq)) if liq is not None else None
    if calc_liq is None and calc_spread is not None:
        ruler = load_pool_ruler(ruler_path)
        s_adv = _score_against(ruler["adv_usd"], calc_adv, ascending=False)
        s_sp = _score_against(ruler["spread_pct"], calc_spread, ascending=True)
        s_vol = _score_against(ruler["avg_volume"], calc_vol, ascending=False)
        if s_adv is not None and s_sp is not None and s_vol is not None:
            calc_liq = _round_half_up(0.6 * s_adv + 0.3 * s_sp + 0.1 * s_vol)
    return {
        "liq_score": calc_liq,
        "adv_usd": round(calc_adv, 0) if calc_adv is not None else None,
        "spread_pct": round(calc_spread, 4) if calc_spread is not None else None,
        "spread_src": spread_src or ("market_cache_cs" if calc_spread is not None else ""),
    }


def compute_symbol_volatility(
    bars: list[dict[str, Any]] | None,
    *,
    ref_price: float | None,
    as_of: date,
    moment: datetime | None = None,
    live_vol: float | None = None,
    live_iv: Any = None,
    iv_bars: list[dict[str, Any]] | None = None,
    row: dict[str, Any] | None = None,
    ruler_path: Path | None = None,
) -> dict[str, Any]:
    """汇总单只标的的波动率、放量、动量原始分、期权 IV 与交易摩擦指标。"""
    cleaned = clean_ohlcv_bars(bars)
    rth_open, _elapsed, _total = _rth_progress(moment, as_of)
    friction = compute_friction_metrics(row, cleaned, ruler_path=ruler_path)
    iv_info = compute_iv_metrics(live_iv, iv_bars)
    return {
        "adr20": compute_adr20(cleaned, as_of=as_of, rth_open=rth_open),
        "atr20": compute_atr20_pct(cleaned, ref_price=ref_price, as_of=as_of, rth_open=rth_open),
        "rvol": compute_rvol(cleaned, as_of=as_of, moment=moment, live_vol=live_vol),
        "rs_raw": compute_rs_raw(cleaned, ref_price=ref_price, as_of=as_of, rth_open=rth_open),
        "iv": iv_info["iv"],
        "iv_rank": iv_info["iv_rank"],
        "iv_pct": iv_info["iv_pct"],
        "liq_score": friction["liq_score"],
        "adv_usd": friction["adv_usd"],
        "spread_pct": friction["spread_pct"],
        "spread_src": friction["spread_src"],
    }


def _yaml_screening_base(config_yaml_path: Path | str | None = None) -> dict[str, Any]:
    target = Path(config_yaml_path) if config_yaml_path else _DEFAULT_ENGINE_YAML
    if not target.is_file():
        return dict(DEFAULT_SCREENING_CONFIG)
    try:
        loaded = yaml.safe_load(target.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return dict(DEFAULT_SCREENING_CONFIG)
    section = loaded.get("screening") if isinstance(loaded, dict) else None
    return normalize_screening_config(section, base=DEFAULT_SCREENING_CONFIG)


def normalize_screening_config(raw: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """校验大盘高波阈值配置，越界或非法值安全回退到基底值。不做任何自动定时扫描。"""
    ref = dict(DEFAULT_SCREENING_CONFIG)
    if isinstance(base, dict):
        ref.update(base)
    if not isinstance(raw, dict):
        return ref
    min_mcap = _finite(raw.get("min_mcap_yi_usd"))
    if min_mcap is None or min_mcap <= 0 or min_mcap > 100_000:
        min_mcap = float(ref["min_mcap_yi_usd"])
    mega_mcap = _finite(raw.get("mega_mcap_yi_usd"))
    if mega_mcap is None or mega_mcap < min_mcap or mega_mcap > 500_000:
        mega_mcap = max(float(ref["mega_mcap_yi_usd"]), min_mcap)
    min_adr = _finite(raw.get("min_adr20_pct"))
    if min_adr is None or min_adr <= 0 or min_adr > 100:
        min_adr = float(ref["min_adr20_pct"])
    max_spread = _finite(raw.get("max_spread_pct"))
    if max_spread is None or max_spread <= 0 or max_spread > 50:
        max_spread = float(ref["max_spread_pct"])
    min_liq_raw = _finite(raw.get("min_liquidity_score"))
    if min_liq_raw is None or min_liq_raw < 1 or min_liq_raw > 10:
        min_liq = int(ref["min_liquidity_score"])
    else:
        min_liq = int(_round_half_up(min_liq_raw))
    last_scan_at = str(raw.get("last_scan_at") if raw.get("last_scan_at") is not None else ref.get("last_scan_at") or "").strip()[:32]
    return {
        "min_mcap_yi_usd": round(min_mcap, 2),
        "mega_mcap_yi_usd": round(mega_mcap, 2),
        "min_adr20_pct": round(min_adr, 2),
        "max_spread_pct": round(max_spread, 3),
        "min_liquidity_score": min_liq,
        "last_scan_at": last_scan_at,
    }


def screening_config_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / SCREENING_CONFIG_FILE


def load_screening_config(
    data_dir: Path | str,
    config_yaml_path: Path | str | None = None,
) -> dict[str, Any]:
    """读取选股阈值：engine.yaml 为基底，数据目录 screening_config.json 为网页端覆盖值。"""
    base = _yaml_screening_base(config_yaml_path)
    override = read_json_safe(screening_config_path(data_dir), {})
    return normalize_screening_config(override, base=base)


def save_screening_config(
    data_dir: Path | str,
    payload: Any,
    config_yaml_path: Path | str | None = None,
) -> dict[str, Any]:
    """持久化用户修改的 5 项大盘高波阈值（保留上次手动扫描时间）。"""
    current = load_screening_config(data_dir, config_yaml_path)
    incoming = dict(payload) if isinstance(payload, dict) else {}
    incoming["last_scan_at"] = current.get("last_scan_at", "")
    cleaned = normalize_screening_config(incoming, base=current)
    atomic_write_json(screening_config_path(data_dir), cleaned)
    return cleaned


def reset_screening_config(
    data_dir: Path | str,
    config_yaml_path: Path | str | None = None,
) -> dict[str, Any]:
    """恢复到 engine.yaml 默认阈值，保留上次手动扫描记录。"""
    current = load_screening_config(data_dir, config_yaml_path)
    base = _yaml_screening_base(config_yaml_path)
    base["last_scan_at"] = current.get("last_scan_at", "")
    path = screening_config_path(data_dir)
    if base["last_scan_at"]:
        atomic_write_json(path, base)
    elif path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    return base


def record_manual_scan(
    data_dir: Path | str,
    scanned_at: str,
    config_yaml_path: Path | str | None = None,
) -> dict[str, Any]:
    """记录一次人工点击「手动扫描」的时间戳，并清空尺子内存缓存。"""
    _RULER_CACHE.clear()
    current = load_screening_config(data_dir, config_yaml_path)
    updated = dict(current)
    updated["last_scan_at"] = str(scanned_at or "").strip()[:32]
    atomic_write_json(screening_config_path(data_dir), updated)
    return updated
