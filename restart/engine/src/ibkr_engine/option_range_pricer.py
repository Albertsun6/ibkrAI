"""日内高低点估算驱动的期权定价、路径概率与收益/稳健选优纯算法模块。

仅做纯数学定价、校准、过滤与可执行限价/净收益排序，不依赖网络或券商写操作。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from ibkr_engine.clock import ET
from ibkr_engine.order_policy import option_tick, round_option_limit
from ibkr_engine.order_ticket import estimated_commission
from ibkr_engine.us_session import _EARLY_RTH_END, is_early_close, is_us_equity_session

TRADING_DAYS_PER_YEAR = 252
MINUTES_PER_SESSION = 390
ANNUAL_TRADING_MINUTES = TRADING_DAYS_PER_YEAR * MINUTES_PER_SESSION
_RTH_OPEN_MIN = 9 * 60 + 30
_RTH_CLOSE_MIN = 16 * 60
_ZERO_DTE_CUTOFF_BEFORE_CLOSE_MIN = 15
_MIN_IV = 0.03
_MAX_IV = 4.00


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _d1_d2(
    spot: float,
    strike: float,
    tau: float,
    rate: float,
    vol: float,
    div_yield: float = 0.0,
) -> tuple[float, float]:
    sqrt_t = math.sqrt(max(tau, 1e-9))
    sig_sqrt_t = max(vol, 1e-6) * sqrt_t
    d1 = (math.log(spot / strike) + (rate - div_yield + 0.5 * vol * vol) * tau) / sig_sqrt_t
    d2 = d1 - sig_sqrt_t
    return d1, d2


def bs_price(
    spot: float,
    strike: float,
    tau: float,
    rate: float,
    vol: float,
    right: str,
    div_yield: float = 0.0,
) -> float:
    """欧式 Black-Scholes 理论价格（含连续股息率/分红调整）。"""
    r_type = str(right or "").upper()[:1]
    if spot <= 0 or strike <= 0:
        return 0.0
    if tau <= 1e-9 or vol <= 1e-9:
        return max(0.0, spot - strike) if r_type == "C" else max(0.0, strike - spot)
    d1, d2 = _d1_d2(spot, strike, tau, rate, vol, div_yield)
    df_q = math.exp(-div_yield * tau)
    df_r = math.exp(-rate * tau)
    if r_type == "C":
        return max(0.0, spot * df_q * norm_cdf(d1) - strike * df_r * norm_cdf(d2))
    return max(0.0, strike * df_r * norm_cdf(-d2) - spot * df_q * norm_cdf(-d1))


def bs_greeks(
    spot: float,
    strike: float,
    tau: float,
    rate: float,
    vol: float,
    right: str,
    div_yield: float = 0.0,
) -> dict[str, float]:
    """返回 delta / gamma / theta_day / vega_1pct（dP per 1% IV）。"""
    r_type = str(right or "").upper()[:1]
    if spot <= 0 or strike <= 0 or tau <= 1e-9 or vol <= 1e-9:
        intrinsic_delta = (1.0 if spot > strike else 0.0) if r_type == "C" else (-1.0 if spot < strike else 0.0)
        return {"delta": intrinsic_delta, "gamma": 0.0, "theta_day": 0.0, "vega_1pct": 0.0}
    d1, d2 = _d1_d2(spot, strike, tau, rate, vol, div_yield)
    sqrt_t = math.sqrt(tau)
    df_q = math.exp(-div_yield * tau)
    df_r = math.exp(-rate * tau)
    pdf_d1 = norm_pdf(d1)
    delta = df_q * norm_cdf(d1) if r_type == "C" else -df_q * norm_cdf(-d1)
    gamma = (df_q * pdf_d1) / (spot * vol * sqrt_t)
    vega_raw = spot * df_q * pdf_d1 * sqrt_t
    term1 = -(spot * df_q * pdf_d1 * vol) / (2.0 * sqrt_t)
    if r_type == "C":
        theta_annual = term1 - rate * strike * df_r * norm_cdf(d2) + div_yield * spot * df_q * norm_cdf(d1)
    else:
        theta_annual = term1 + rate * strike * df_r * norm_cdf(-d2) - div_yield * spot * df_q * norm_cdf(-d1)
    return {
        "delta": delta,
        "gamma": gamma,
        "theta_day": theta_annual / TRADING_DAYS_PER_YEAR,
        "vega_1pct": vega_raw * 0.01,
    }


def bs_no_arb_bounds(
    spot: float,
    strike: float,
    tau: float,
    rate: float,
    right: str,
    div_yield: float = 0.0,
) -> tuple[float, float]:
    r_type = str(right or "").upper()[:1]
    df_q = math.exp(-div_yield * max(tau, 0.0))
    df_r = math.exp(-rate * max(tau, 0.0))
    if r_type == "C":
        low = max(0.0, spot * df_q - strike * df_r)
        high = spot * df_q
    else:
        low = max(0.0, strike * df_r - spot * df_q)
        high = strike * df_r
    return low, high


def implied_vol_bisection(
    mkt_price: float,
    spot: float,
    strike: float,
    tau: float,
    rate: float,
    right: str,
    *,
    div_yield: float = 0.0,
    min_vega_1pct: float = 1e-4,
) -> tuple[float | None, str]:
    """用二分法从市场期权中间价反解 BS 隐含波动率（带无套利边界与最小 Vega 检查）。"""
    if mkt_price <= 0 or spot <= 0 or strike <= 0 or tau <= 1e-8:
        return None, "无效输入或零时间价值"
    low_b, high_b = bs_no_arb_bounds(spot, strike, tau, rate, right, div_yield)
    tol = max(0.02, 0.005 * mkt_price)
    if mkt_price < low_b - tol or mkt_price > high_b + tol:
        return None, "超出无套利定价边界"
    p_min = bs_price(spot, strike, tau, rate, _MIN_IV, right, div_yield)
    p_max = bs_price(spot, strike, tau, rate, _MAX_IV, right, div_yield)
    if mkt_price <= p_min + 1e-6:
        return None, "权利金贴近内在价值无法稳健反解 IV"
    if mkt_price >= p_max - 1e-6:
        return None, "隐含波动率高于上限 400%"

    lo, hi = _MIN_IV, _MAX_IV
    for _ in range(60):
        mid_iv = 0.5 * (lo + hi)
        val = bs_price(spot, strike, tau, rate, mid_iv, right, div_yield)
        if abs(val - mkt_price) < 1e-6:
            lo = hi = mid_iv
            break
        if val < mkt_price:
            lo = mid_iv
        else:
            hi = mid_iv
    solved = 0.5 * (lo + hi)
    greeks = bs_greeks(spot, strike, tau, rate, solved, right, div_yield)
    if greeks["vega_1pct"] < min_vega_1pct:
        return None, "Vega 过小导致 IV 反解不稳定"
    return solved, ""


def _et_moment(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(ET)
    if now.tzinfo is None:
        return now.replace(tzinfo=ET)
    return now.astimezone(ET)


def _session_close_min(day: date) -> int:
    return _EARLY_RTH_END if is_early_close(day) else _RTH_CLOSE_MIN


def remaining_session_minutes(now: datetime, day: date | None = None) -> float:
    """给定交易日当前（或待开盘）剩余 RTH 交易分钟数。"""
    et = _et_moment(now)
    target_day = day or et.date()
    if not is_us_equity_session(target_day):
        return 0.0
    close_min = _session_close_min(target_day)
    if et.date() < target_day:
        return float(close_min - _RTH_OPEN_MIN)
    if et.date() > target_day:
        return 0.0
    cur_min = et.hour * 60 + et.minute + et.second / 60.0
    if cur_min <= _RTH_OPEN_MIN:
        return float(close_min - _RTH_OPEN_MIN)
    if cur_min >= close_min:
        return 0.0
    return float(close_min - cur_min)


def trading_minutes_to_expiry(now: datetime, expiry_str: str) -> tuple[float, bool, bool]:
    """按美股实际 RTH 交易日历（含早收盘日）计算到期剩余交易分钟数。

    返回 (remaining_minutes, is_0dte, past_0dte_cutoff)。
    """
    clean = str(expiry_str or "").replace("-", "").strip()
    if len(clean) != 8 or not clean.isdigit():
        return 0.0, False, False
    exp_day = date(int(clean[:4]), int(clean[4:6]), int(clean[6:8]))
    et = _et_moment(now)
    cur_day = et.date()
    if exp_day < cur_day:
        return 0.0, False, False
    is_0dte = exp_day == cur_day
    cutoff = False
    if is_0dte:
        if not is_us_equity_session(cur_day):
            return 0.0, True, True
        rem = remaining_session_minutes(et, cur_day)
        cutoff = rem <= _ZERO_DTE_CUTOFF_BEFORE_CLOSE_MIN
        return rem, True, cutoff

    total = remaining_session_minutes(et, cur_day)
    probe = cur_day + timedelta(days=1)
    guard = 0
    while probe <= exp_day and guard < 365:
        if is_us_equity_session(probe):
            total += float(_session_close_min(probe) - _RTH_OPEN_MIN)
        probe += timedelta(days=1)
        guard += 1
    return total, False, False


def _touch_probability(spot: float, target: float, sigma_rem: float) -> float:
    """几何布朗运动反射原理估算剩余交易时段内触达单边目标的概率（仅作量化参考）。"""
    if spot <= 0 or target <= 0:
        return 0.0
    if abs(target - spot) / spot < 1e-6:
        return 1.0
    if sigma_rem <= 1e-6:
        return 0.0
    dist = abs(math.log(target / spot))
    prob = 2.0 * (1.0 - norm_cdf(dist / sigma_rem))
    return max(0.01, min(0.99, prob))


def _effective_dividend_adjustment(
    spot: float,
    expiry_day: date | None,
    now_et: datetime,
    dividend_cash: float,
    ex_dividend_date: date | None,
    rate: float,
) -> tuple[float, str]:
    """若到期前包含明确除息日，扣除现值 PV(D) 作为欧式近似现货输入并附注。"""
    if dividend_cash <= 0 or ex_dividend_date is None or expiry_day is None:
        return spot, ""
    today = now_et.date()
    if today <= ex_dividend_date <= expiry_day:
        days_to_ex = max(0, (ex_dividend_date - today).days)
        pv = dividend_cash * math.exp(-rate * (days_to_ex / 365.0))
        adj = max(0.01, spot - pv)
        return adj, f"含到期前除息 {ex_dividend_date.isoformat()}（-${dividend_cash:.2f}）"
    return spot, ""


@dataclass(frozen=True)
class PricerConfig:
    rate: float = 0.045
    hold_fraction: float = 0.50
    entry_wait_fraction: float = 0.20
    exit_iv_buffer: float = 0.02
    min_premium: float = 0.20
    max_spread_pct: float = 25.0
    max_spread_abs: float = 1.00
    min_delta: float = 0.15
    max_delta: float = 0.85
    max_extreme_range_pct: float = 25.0
    include_0dte: bool = False
    allow_extreme_range: bool = False
    include_earnings: bool = False
    qty: int = 1
    budget_usd: float = 0.0
    max_dte: int = 21
    max_expiries: int = 4
    target_strike: float | None = None
    right_filter: str = ""
    require_liq_if_available: bool = True
    min_oi_if_available: int = 10


def _round_opt(price: float, quote_row: dict[str, Any]) -> float:
    penny = bool(quote_row.get("penny_pilot", True))
    tick = option_tick(price, penny_pilot=penny)
    return max(tick, round_option_limit(price, penny_pilot=penny))


def _evaluate_candidate(
    *,
    symbol: str,
    spot: float,
    low_price: float,
    high_price: float,
    atm_iv: float,
    rem_total_min: float,
    rem_session_min: float,
    is_0dte: bool,
    expiry: str,
    dte: int,
    strike: float,
    right: str,
    quote_row: dict[str, Any],
    mode: str,
    cfg: PricerConfig,
    now_et: datetime,
    dividend_cash: float,
    ex_div_date: date | None,
) -> tuple[dict[str, Any] | None, str]:
    """评估单个合约在特定模式（range_edge 或 current_spot）下的可执行限价与收益指标。"""
    mult = int(quote_row.get("multiplier") or 100)
    if mult != 100:
        return None, "乘数未确认（非标准100股）"
    bid = float(quote_row.get("bid") or 0.0)
    ask = float(quote_row.get("ask") or 0.0)
    if bid <= 0 or ask <= 0 or ask < bid:
        return None, "缺有效双边盘口"
    mid = 0.5 * (bid + ask)
    spread_abs = ask - bid
    spread_pct = (spread_abs / mid) * 100.0 if mid > 0 else 999.0
    if ask < cfg.min_premium:
        return None, f"权利金低于 ${cfg.min_premium:.2f}"
    if spread_pct > cfg.max_spread_pct:
        return None, f"买卖价差 {spread_pct:.1f}% > {cfg.max_spread_pct:.0f}%"
    if spread_abs > cfg.max_spread_abs and mid < 20.0:
        return None, f"绝对点差 ${spread_abs:.2f} > ${cfg.max_spread_abs:.2f}"

    vol_stat = float(quote_row.get("volume") or 0.0)
    oi_stat = float(quote_row.get("oi") or 0.0)
    has_chain_liq = bool(quote_row.get("_chain_has_liq"))
    if cfg.require_liq_if_available and has_chain_liq and oi_stat < cfg.min_oi_if_available and vol_stat <= 0:
        return None, f"流动性不足（OI {int(oi_stat)} / 量 {int(vol_stat)}）"

    tau_in = rem_total_min / ANNUAL_TRADING_MINUTES
    session_base = rem_session_min if rem_session_min > 0 else float(MINUTES_PER_SESSION)
    is_call = right == "C"
    already_at_entry = (mode == "current_spot") or (is_call and spot <= low_price) or ((not is_call) and spot >= high_price)
    wait_frac = max(0.0, min(0.45, float(cfg.entry_wait_fraction)))
    if already_at_entry or wait_frac <= 0.0:
        rem_entry_min = rem_total_min
    else:
        entry_wait_min = min(rem_total_min * 0.30, max(3.0, session_base * wait_frac))
        if rem_total_min > 2.0:
            rem_entry_min = min(rem_total_min - 0.5, max(1.5, rem_total_min - entry_wait_min))
        else:
            rem_entry_min = rem_total_min
    tau_entry = rem_entry_min / ANNUAL_TRADING_MINUTES

    hold_min = min(rem_entry_min * 0.65, max(10.0, session_base * cfg.hold_fraction))
    if rem_entry_min > 0.5:
        rem_out_min = min(rem_entry_min - 0.5, max(0.25, rem_entry_min - hold_min))
    else:
        rem_out_min = max(0.25, rem_entry_min * 0.5)
    tau_out = rem_out_min / ANNUAL_TRADING_MINUTES

    exp_day = date(int(expiry[:4]), int(expiry[4:6]), int(expiry[6:8]))
    spot_eff, div_note = _effective_dividend_adjustment(spot, exp_day, now_et, dividend_cash, ex_div_date, cfg.rate)
    div_shift = spot - spot_eff

    iv_solved, iv_err = implied_vol_bisection(mid, spot_eff, strike, tau_in, cfg.rate, right)
    if iv_solved is None:
        return None, iv_err or "IV反解失败"
    ib_iv_raw = quote_row.get("iv")
    ib_iv = float(ib_iv_raw) if ib_iv_raw not in (None, "", 0) else None
    if ib_iv is not None and ib_iv > 5.0:
        ib_iv /= 100.0
    greeks_now = bs_greeks(spot_eff, strike, tau_in, cfg.rate, iv_solved, right)
    delta_now = float(quote_row.get("delta")) if quote_row.get("delta") not in (None, "") else greeks_now["delta"]
    abs_delta = abs(delta_now)
    if abs_delta < cfg.min_delta or abs_delta > cfg.max_delta:
        return None, f"|Delta|={abs_delta:.2f} 超出 [{cfg.min_delta:.2f}, {cfg.max_delta:.2f}]"

    penny = bool(quote_row.get("penny_pilot", True))
    tick = option_tick(mid, penny_pilot=penny)
    half_spread = max(0.5 * spread_abs, 0.5 * tick)

    s_entry = (low_price if is_call else high_price) if mode == "range_edge" else spot
    s_exit = high_price if is_call else low_price
    s_entry_eff = max(0.01, s_entry - div_shift)
    s_exit_eff = max(0.01, s_exit - div_shift)

    if mode == "current_spot":
        if is_call and spot >= high_price:
            return None, "现价已高于目标高点"
        if (not is_call) and spot <= low_price:
            return None, "现价已低于目标低点"
        buy_px = _round_opt(ask, quote_row)
        buy_px_passive = _round_opt(mid, quote_row)
        proj_half = half_spread
    else:
        fair_entry = bs_price(s_entry_eff, strike, tau_entry, cfg.rate, iv_solved, right)
        proj_half = max(0.5 * max(spread_abs, fair_entry * min(0.12, spread_pct / 100.0)), 0.5 * tick)
        raw_buy = fair_entry + proj_half
        if (is_call and spot <= low_price) or ((not is_call) and spot >= high_price):
            raw_buy = min(ask, max(mid, raw_buy))
        buy_px = _round_opt(raw_buy, quote_row)
        buy_px_passive = _round_opt(max(tick, fair_entry), quote_row)

    fair_exit = bs_price(s_exit_eff, strike, tau_out, cfg.rate, iv_solved, right)
    proj_exit_half = max(0.5 * max(spread_abs, fair_exit * min(0.12, spread_pct / 100.0)), 0.5 * tick)
    sell_px = _round_opt(max(tick, fair_exit - proj_exit_half), quote_row)

    iv_exit_cons = max(_MIN_IV, iv_solved - max(0.0, float(cfg.exit_iv_buffer)))
    fair_exit_cons = bs_price(s_exit_eff, strike, tau_out, cfg.rate, iv_exit_cons, right)
    proj_cons_half = max(0.5 * max(spread_abs, fair_exit_cons * min(0.12, spread_pct / 100.0)), 0.5 * tick)
    sell_px_exec = min(sell_px, _round_opt(max(tick, fair_exit_cons - 1.5 * proj_cons_half), quote_row))

    qty = max(1, int(cfg.qty or 1))
    if cfg.budget_usd > 0:
        affordable = int(cfg.budget_usd // (buy_px * mult))
        if affordable < 1:
            return None, f"单张权利金 ${buy_px * mult:.0f} 超出预算 ${cfg.budget_usd:.0f}"
        qty = affordable

    f_buy = estimated_commission(qty, buy_px, sec_type="OPT")
    f_sell = estimated_commission(qty, sell_px, sec_type="OPT")
    f_sell_exec = estimated_commission(qty, sell_px_exec, sec_type="OPT")
    outlay_usd = qty * mult * buy_px + f_buy
    net_profit_usd = qty * mult * (sell_px - buy_px) - f_buy - f_sell
    if sell_px <= buy_px or net_profit_usd <= 0:
        return None, "扣减点差与佣金后净收益不为正"
    net_profit_exec_usd = qty * mult * (sell_px_exec - buy_px) - f_buy - f_sell_exec
    if sell_px_exec <= buy_px or net_profit_exec_usd <= 0:
        return None, "扣除IV回落与滑点后可成交卖价无正收益"
    scenario_net_roi_pct = (net_profit_usd / outlay_usd) * 100.0 if outlay_usd > 0 else 0.0
    scenario_exec_roi_pct = (net_profit_exec_usd / outlay_usd) * 100.0 if outlay_usd > 0 else 0.0

    # 只读参考止损位（绝不代填下单）+ 双障碍先触达概率与期望收益估值
    span = max(0.01, high_price - low_price)
    sugg_und_stop = round(max(0.01, low_price - 0.5 * span), 2) if is_call else round(high_price + 0.5 * span, 2)
    est_stop_raw = bs_price(max(0.01, sugg_und_stop - div_shift), strike, tau_out, cfg.rate, min(_MAX_IV, iv_solved + 0.02), right)
    est_opt_at_stop = _round_opt(max(tick, est_stop_raw - proj_exit_half), quote_row)

    if is_call and sugg_und_stop < s_entry < high_price:
        p_tp_before_sl = max(0.01, min(0.99, math.log(s_entry / sugg_und_stop) / math.log(high_price / sugg_und_stop)))
    elif (not is_call) and low_price < s_entry < sugg_und_stop:
        p_tp_before_sl = max(0.01, min(0.99, math.log(sugg_und_stop / s_entry) / math.log(sugg_und_stop / low_price)))
    else:
        p_tp_before_sl = 0.50

    sig_rem_yr = max(atm_iv, iv_solved) * math.sqrt(max(session_base, 15.0) / ANNUAL_TRADING_MINUTES)
    sig_post_yr = sig_rem_yr * math.sqrt(max(0.15, 1.0 - cfg.hold_fraction * 0.6))
    if mode == "range_edge":
        p_in = 1.0 if ((is_call and spot <= s_entry) or ((not is_call) and spot >= s_entry)) else _touch_probability(spot, s_entry, sig_rem_yr)
        p_out_given_in = min(_touch_probability(s_entry, s_exit, sig_post_yr), p_tp_before_sl)
        p_round_trip = p_in * p_out_given_in
        p_only_in = max(0.0, p_in - p_round_trip)
    else:
        p_in = 1.0
        p_round_trip = min(_touch_probability(spot, s_exit, sig_rem_yr), p_tp_before_sl)
        p_only_in = max(0.0, 1.0 - p_round_trip)

    rem_eod_min = 0.0 if is_0dte else max(5.0, rem_total_min - session_base)
    tau_eod = rem_eod_min / ANNUAL_TRADING_MINUTES
    fallback_exit = _round_opt(max(0.0, bs_price(spot_eff, strike, tau_eod, cfg.rate, iv_solved, right) - half_spread), quote_row)
    miss_pnl_usd = qty * mult * (fallback_exit - buy_px) - f_buy - f_sell
    expected_profit_usd = p_round_trip * net_profit_exec_usd + p_only_in * miss_pnl_usd
    expected_roi_pct = (expected_profit_usd / outlay_usd) * 100.0 if outlay_usd > 0 else 0.0

    # 非对称 IV 压力带（入场偏斜抬升 + 出场 IV 回落 vs 入场温和 + 出场扩张）
    in_iv_w = min(_MAX_IV, iv_solved + 0.03)
    out_iv_w = max(_MIN_IV, iv_solved - 0.03)
    buy_w = buy_px if mode == "current_spot" else max(buy_px, _round_opt(bs_price(s_entry_eff, strike, tau_entry, cfg.rate, in_iv_w, right) + proj_half, quote_row))
    sell_w = min(sell_px, _round_opt(max(tick, bs_price(s_exit_eff, strike, tau_out, cfg.rate, out_iv_w, right) - proj_exit_half), quote_row))
    outlay_w = qty * mult * buy_w + estimated_commission(qty, buy_w, sec_type="OPT")
    net_w = qty * mult * (sell_w - buy_w) - estimated_commission(qty, buy_w, sec_type="OPT") - estimated_commission(qty, sell_w, sec_type="OPT")
    roi_worst = (net_w / outlay_w) * 100.0 if outlay_w > 0 else 0.0

    in_iv_b = max(_MIN_IV, iv_solved - 0.02)
    out_iv_b = min(_MAX_IV, iv_solved + 0.03)
    buy_b = buy_px if mode == "current_spot" else min(buy_px, _round_opt(max(tick, bs_price(s_entry_eff, strike, tau_entry, cfg.rate, in_iv_b, right) + proj_half), quote_row))
    sell_b = max(sell_px, _round_opt(max(tick, bs_price(s_exit_eff, strike, tau_out, cfg.rate, out_iv_b, right) - proj_exit_half), quote_row))
    outlay_b = qty * mult * buy_b + estimated_commission(qty, buy_b, sec_type="OPT")
    net_b = qty * mult * (sell_b - buy_b) - estimated_commission(qty, buy_b, sec_type="OPT") - estimated_commission(qty, sell_b, sec_type="OPT")
    roi_best = (net_b / outlay_b) * 100.0 if outlay_b > 0 else 0.0
    stress_rois = [min(roi_worst, scenario_net_roi_pct), scenario_net_roi_pct, max(roi_best, scenario_net_roi_pct)]

    warn_notes: list[str] = []
    if div_note:
        warn_notes.append(div_note)
    if is_0dte:
        warn_notes.append("0DTE 末日时间衰减极快，注意尾盘流动性及收盘行权风险")
    if ib_iv is not None and abs(ib_iv - iv_solved) > 0.15:
        warn_notes.append(f"反解IV({iv_solved*100:.1f}%)与IB估值({ib_iv*100:.1f}%)差异较大")
    if (is_call and spot <= low_price and mode == "range_edge") or ((not is_call) and spot >= high_price and mode == "range_edge"):
        warn_notes.append("现价已在入场端或外侧，依赖当前/再次触及")

    cand_id = f"{symbol}:{expiry}:{strike:g}:{right}:{int(quote_row.get('con_id') or 0)}:{mode}"
    trigger_op = "le" if is_call else "ge"
    exit_op = "ge" if is_call else "le"
    return {
        "candidate_id": cand_id,
        "symbol": symbol,
        "con_id": int(quote_row.get("con_id") or 0),
        "expiry": expiry,
        "dte": dte,
        "is_0dte": is_0dte,
        "strike": strike,
        "right": right,
        "mode": mode,
        "qty": qty,
        "multiplier": mult,
        "bid": round(bid, 2),
        "ask": round(ask, 2),
        "mid": round(mid, 2),
        "spread_abs": round(spread_abs, 2),
        "spread_pct": round(spread_pct, 1),
        "volume": int(vol_stat),
        "oi": int(oi_stat),
        "delta": round(delta_now, 2),
        "iv_solved": round(iv_solved, 4),
        "iv_pct": round(iv_solved * 100.0, 1),
        "tau_in_min": round(rem_total_min, 1),
        "tau_entry_min": round(rem_entry_min, 1),
        "tau_out_min": round(rem_out_min, 1),
        "buy_price": buy_px,
        "buy_price_passive": buy_px_passive,
        "sell_price": sell_px,
        "sell_price_executable": sell_px_exec,
        "commission_round_trip": round(f_buy + f_sell, 2),
        "outlay_usd": round(outlay_usd, 2),
        "net_profit_usd": round(net_profit_usd, 2),
        "net_profit_exec_usd": round(net_profit_exec_usd, 2),
        "scenario_net_roi_pct": round(scenario_net_roi_pct, 1),
        "scenario_exec_roi_pct": round(scenario_exec_roi_pct, 1),
        "expected_profit_usd": round(expected_profit_usd, 2),
        "expected_roi_pct": round(expected_roi_pct, 1),
        "p_touch_entry": round(p_in * 100.0, 1),
        "p_tp_before_sl": round(p_tp_before_sl * 100.0, 1),
        "p_round_trip": round(p_round_trip * 100.0, 1),
        "stress_worst_roi_pct": round(min(stress_rois), 1),
        "stress_best_roi_pct": round(max(stress_rois), 1),
        "suggested_underlying_stop": sugg_und_stop,
        "est_option_at_stop": est_opt_at_stop,
        "warnings": warn_notes,
        "underlying_trigger": (
            {"symbol": symbol, "op": trigger_op, "price": round(s_entry, 2), "trigger_method": 3}
            if mode == "range_edge"
            else None
        ),
        "exit_underlying_trigger": {"symbol": symbol, "op": exit_op, "price": round(s_exit, 2), "trigger_method": 3},
    }, ""


def _finalize_bucket(items: list[dict[str, Any]], rejected: dict[str, int], *, target_strike: float | None = None) -> dict[str, Any]:
    if not items:
        msg = (
            f"指定行权价 {target_strike:g} 暂无符合净收益/流动性门槛的合约"
            if (target_strike is not None and target_strike > 0)
            else "筛选后无符合净收益/流动性门槛的合约"
        )
        return {
            "ok": False,
            "best_roi": None,
            "best_expected": None,
            "ranking_unstable": False,
            "candidates": [],
            "rejected": rejected,
            "message": msg,
        }
    by_roi = sorted(items, key=lambda x: (-x["scenario_exec_roi_pct"], x["spread_pct"], -x["expected_roi_pct"]))
    by_exp = sorted(items, key=lambda x: (-x["expected_roi_pct"], x["spread_pct"], -x["scenario_exec_roi_pct"]))
    best_roi = by_roi[0]
    best_exp = by_exp[0]
    unstable = False
    if len(by_roi) >= 2:
        c0, c1 = by_roi[0], by_roi[1]
        if c0["stress_worst_roi_pct"] < c1["stress_best_roi_pct"] and abs(c0["scenario_exec_roi_pct"] - c1["scenario_exec_roi_pct"]) < 15.0:
            unstable = True
    top_cands = list(by_roi[:5])
    if best_exp["candidate_id"] not in {c["candidate_id"] for c in top_cands}:
        top_cands.append(best_exp)
    return {
        "ok": True,
        "best_roi": best_roi,
        "best_expected": best_exp,
        "ranking_unstable": unstable,
        "candidates": top_cands,
        "rejected": rejected,
        "message": "",
    }


def score_option_range(
    *,
    symbol: str,
    spot: float,
    low_price: float,
    high_price: float,
    chain_snapshots: list[dict[str, Any]],
    now_et: datetime | None = None,
    config: PricerConfig | None = None,
    dividend_cash: float = 0.0,
    ex_dividend_date: date | None = None,
    earnings_date: date | None = None,
    quote_status: str = "REALTIME",
) -> dict[str, Any]:
    """按股票估算日低/日高对多到期期权链执行定标、净收益计算与分情景选优。"""
    cfg = config or PricerConfig()
    et = _et_moment(now_et)
    sym = str(symbol or "").strip().upper()
    if not sym:
        return {"ok": False, "error": "缺少股票代码"}
    if spot <= 0:
        return {"ok": False, "error": f"缺少 {sym} 有效正股参考价"}
    if low_price <= 0 or high_price <= 0 or low_price >= high_price:
        return {"ok": False, "error": "估算低点与高点必须大于 0 且低点严格小于高点"}

    dev_low = abs(low_price - spot) / spot * 100.0
    dev_high = abs(high_price - spot) / spot * 100.0
    extreme_range = max(dev_low, dev_high) > cfg.max_extreme_range_pct
    if extreme_range and not cfg.allow_extreme_range:
        return {
            "ok": False,
            "extreme_range": True,
            "error": (
                f"{sym} 现价 {spot:.2f}，但估算高低点 [{low_price:.2f}, {high_price:.2f}] 偏离现价超过 "
                f"{cfg.max_extreme_range_pct:.0f}%，请核对是否语音数字识别有误"
            ),
        }

    rem_sess_min = remaining_session_minutes(et, et.date())
    buckets: dict[str, list[dict[str, Any]]] = {
        "call_range_edge": [],
        "call_current_spot": [],
        "put_range_edge": [],
        "put_current_spot": [],
    }
    rejected_counts: dict[str, dict[str, int]] = {k: {} for k in buckets}
    scanned_expiries: list[str] = []
    skipped_expiries: list[dict[str, str]] = []
    scanned_contracts = 0

    all_ivs: list[float] = []
    for ch in chain_snapshots:
        rows = ch.get("rows") or []
        for r in rows:
            for side_k in ("call", "put"):
                iv_raw = (r.get(side_k) or {}).get("iv")
                if iv_raw not in (None, "", 0):
                    iv_val = float(iv_raw)
                    all_ivs.append(iv_val / 100.0 if iv_val > 5.0 else iv_val)
    atm_iv = (sorted(all_ivs)[len(all_ivs) // 2]) if all_ivs else 0.35
    session_base_yr = max(rem_sess_min if rem_sess_min > 0 else float(MINUTES_PER_SESSION), 15.0) / ANNUAL_TRADING_MINUTES
    implied_1sigma = spot * atm_iv * math.sqrt(session_base_yr)
    range_sigma_multiple = ((high_price - low_price) / (2.0 * implied_1sigma)) if implied_1sigma > 0 else None

    for ch in chain_snapshots:
        expiry = str(ch.get("expiry") or "").replace("-", "").strip()
        if not expiry:
            continue
        rem_min, is_0dte, cutoff = trading_minutes_to_expiry(et, expiry)
        if rem_min <= 0:
            skipped_expiries.append({"expiry": expiry, "reason": "已到期或休市无剩余时间"})
            continue
        if is_0dte and not cfg.include_0dte:
            skipped_expiries.append({"expiry": expiry, "reason": "默认关闭末日 0DTE（可手动开启）"})
            continue
        if is_0dte and cutoff:
            skipped_expiries.append({"expiry": expiry, "reason": "0DTE 临近收盘前 15 分钟已停开新仓"})
            continue
        exp_day = date(int(expiry[:4]), int(expiry[4:6]), int(expiry[6:8]))
        dte = int(ch.get("dte") if ch.get("dte") is not None else max(0, (exp_day - et.date()).days))
        if dte > cfg.max_dte:
            skipped_expiries.append({"expiry": expiry, "reason": f"DTE {dte} 超过上限 {cfg.max_dte} 天"})
            continue
        if earnings_date is not None and not cfg.include_earnings and et.date() <= earnings_date <= exp_day:
            skipped_expiries.append({"expiry": expiry, "reason": f"含财报日 {earnings_date.isoformat()} 事件波动"})
            continue
        scanned_expiries.append(expiry)

        rows = ch.get("rows") or []
        has_liq = any(
            float((r.get(sk) or {}).get("volume") or 0) > 0 or float((r.get(sk) or {}).get("oi") or 0) > 0
            for r in rows
            for sk in ("call", "put")
        )
        want_right = str(cfg.right_filter or "").strip().upper()[:1]
        for r in rows:
            strike = float(r.get("strike") or 0)
            if strike <= 0:
                continue
            if cfg.target_strike is not None and cfg.target_strike > 0 and abs(strike - float(cfg.target_strike)) > 1e-4:
                continue
            for side_k, right in (("call", "C"), ("put", "P")):
                if want_right in {"C", "P"} and right != want_right:
                    continue
                leg = dict(r.get(side_k) or {})
                if not leg:
                    continue
                scanned_contracts += 1
                leg["_chain_has_liq"] = has_liq
                for mode in ("range_edge", "current_spot"):
                    b_key = f"{'call' if right == 'C' else 'put'}_{mode}"
                    cand, err = _evaluate_candidate(
                        symbol=sym,
                        spot=spot,
                        low_price=low_price,
                        high_price=high_price,
                        atm_iv=atm_iv,
                        rem_total_min=rem_min,
                        rem_session_min=rem_sess_min,
                        is_0dte=is_0dte,
                        expiry=expiry,
                        dte=dte,
                        strike=strike,
                        right=right,
                        quote_row=leg,
                        mode=mode,
                        cfg=cfg,
                        now_et=et,
                        dividend_cash=dividend_cash,
                        ex_div_date=ex_dividend_date,
                    )
                    if cand is not None:
                        buckets[b_key].append(cand)
                    elif err:
                        rejected_counts[b_key][err] = rejected_counts[b_key].get(err, 0) + 1

    notes: list[str] = []
    if range_sigma_multiple is not None and range_sigma_multiple > 2.0:
        notes.append(f"估算振幅较当前市场隐含 1σ（±${implied_1sigma:.2f}）放大 {range_sigma_multiple:.1f} 倍，属激进估计")
    if quote_status != "REALTIME":
        notes.append(f"当前行情状态为 {quote_status}，仅建议只读参考；正式下单前须确认实时报价")
    if not any(
        float((r.get(sk) or {}).get("volume") or 0) > 0 or float((r.get(sk) or {}).get("oi") or 0) > 0
        for ch in chain_snapshots
        for r in (ch.get("rows") or [])
        for sk in ("call", "put")
    ):
        notes.append("当前链路未上报成交量/持仓量（常见于盘外或沙箱），未按量/OI 剔除合约")
    if extreme_range:
        notes.append("估算高低点偏离现价超过 25%，已按人工强制覆盖模式测算")

    scenarios = {k: _finalize_bucket(buckets[k], rejected_counts[k], target_strike=cfg.target_strike) for k in buckets}
    return {
        "ok": True,
        "symbol": sym,
        "spot": round(spot, 2),
        "low_price": round(low_price, 2),
        "high_price": round(high_price, 2),
        "quote_status": quote_status,
        "implied_1sigma_usd": round(implied_1sigma, 2),
        "range_sigma_multiple": round(range_sigma_multiple, 2) if range_sigma_multiple is not None else None,
        "atm_iv_pct": round(atm_iv * 100.0, 1),
        "scanned_expiries": scanned_expiries,
        "skipped_expiries": skipped_expiries,
        "scanned_contracts": scanned_contracts,
        "notes": notes,
        "scenarios": scenarios,
    }
