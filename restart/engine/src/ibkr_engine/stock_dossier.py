"""个股双层分析拼装：第一层自动定量估值/区间表现/同行对比 + 第二层 SEC 结构化投研档案。

严守铁律：只做只读事实陈列、股本/拆股口径校准、事件倒计时与多空事实对照；不写任何买卖指令。
没有来源的数字一律返回 None（前端画 --），绝不编造。
"""

from __future__ import annotations

import copy
import json
import logging
import math
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("ibkr_engine.stock_dossier")

_dossier_cache: dict[str, Any] = {"key": None, "data": {}}


def dossiers_path(stock_picks_path: Path | None) -> Path | None:
    if not stock_picks_path:
        return None
    return Path(stock_picks_path).with_name("stock_dossiers.json")


def load_stock_dossiers(path: Path | None) -> dict[str, dict[str, Any]]:
    """按 (path, st_ino, st_mtime_ns, st_size) 缓存加载 config/stock_dossiers.json 并返回深拷贝。"""
    if path is None:
        return {}
    p = Path(path)
    try:
        with p.open("r", encoding="utf-8") as fh:
            st = os.fstat(fh.fileno())
            cache_key = (str(p), st.st_ino, st.st_mtime_ns, st.st_size)
            if _dossier_cache["key"] == cache_key:
                return copy.deepcopy(_dossier_cache["data"])
            raw = json.load(fh)
    except (OSError, ValueError):
        if p.exists():
            log.warning("stock_dossiers.json 无法解析")
        return {}
    items = raw.get("dossiers") if isinstance(raw, dict) else None
    out: dict[str, dict[str, Any]] = {}
    if isinstance(items, dict):
        for k, v in items.items():
            sym = str(k or "").strip().upper().replace(" ", ".")
            if sym and isinstance(v, dict):
                out[sym] = v
    _dossier_cache.update(key=cache_key, data=out)
    return copy.deepcopy(out)


def _num(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        n = float(val)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return n


def _parse_iso_date(raw: Any) -> date | None:
    text = str(raw or "").strip()[:10]
    if len(text) != 10:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def split_factor_after(corporate_actions: dict[str, Any] | None, as_of_date: str | date | None) -> float:
    """计算某报告期末之后已生效的累计拆股倍数（例如 SNDK 2026-10-02 季报遇 2026-11-20 1拆8 → 返回 8.0）。"""
    if not isinstance(corporate_actions, dict):
        return 1.0
    base = as_of_date if isinstance(as_of_date, date) else _parse_iso_date(as_of_date)
    if base is None:
        return 1.0
    factor = 1.0
    for item in corporate_actions.get("splits") or []:
        if not isinstance(item, dict):
            continue
        eff = _parse_iso_date(item.get("effective_date"))
        ratio = _num(item.get("ratio"))
        if eff is not None and ratio is not None and ratio > 0 and eff > base:
            factor *= ratio
    return factor


def calibrate_per_share_and_shares(
    *,
    shares: float | None,
    eps: float | None,
    bps: float | None,
    report_period_end: str | None,
    corporate_actions: dict[str, Any] | None,
) -> dict[str, Any]:
    """用公司行动校准表修正拆股前的股本与每股指标。"""
    factor = split_factor_after(corporate_actions, report_period_end)
    if factor == 1.0:
        return {
            "shares": shares,
            "eps": eps,
            "bps": bps,
            "split_factor_applied": 1.0,
            "calibration_note_zh": "",
        }
    adj_shares = shares * factor if shares is not None and shares > 0 else shares
    adj_eps = eps / factor if eps is not None else None
    adj_bps = bps / factor if bps is not None and bps > 0 else bps
    return {
        "shares": adj_shares,
        "eps": adj_eps,
        "bps": adj_bps,
        "split_factor_applied": factor,
        "calibration_note_zh": f"已按 {report_period_end} 后累计 {factor:g} 倍拆股校准股本与每股指标",
    }


def check_mcap_divergence(calc_mcap: float | None, external_mcap: float | None) -> str:
    """当自算总市值与外部缓存（如 Finnhub）偏差超过 10% 时给出显式提示。"""
    a = _num(calc_mcap)
    b = _num(external_mcap)
    if a is None or b is None or a <= 0 or b <= 0:
        return ""
    diff_pct = abs(a - b) / max(a, b) * 100.0
    if diff_pct >= 10.0:
        return f"口径偏差提示：实时重算市值与外部源相差 {diff_pct:.1f}%，请核对近期拆股或多类别股本口径"
    return ""


def _enrich_events(events: list[dict[str, Any]] | None, today: date) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in events or []:
        if not isinstance(raw, dict):
            continue
        dt_val = _parse_iso_date(raw.get("date"))
        days_away: int | None = None
        badge = ""
        urgent = False
        if dt_val is not None:
            days_away = (dt_val - today).days
            if days_away == 0:
                badge = "今日"
                urgent = True
            elif days_away > 0:
                badge = f"还有 {days_away} 天"
                urgent = days_away <= 14
            else:
                badge = f"已过 {abs(days_away)} 天"
        out.append(
            {
                "date": str(raw.get("date") or ""),
                "title": str(raw.get("title") or ""),
                "kind": str(raw.get("kind") or "event"),
                "impact_zh": str(raw.get("impact_zh") or ""),
                "days_away": days_away,
                "badge_zh": badge,
                "urgent": urgent,
            }
        )
    return out


def _build_peers(
    symbol: str,
    pick: dict[str, Any] | None,
    picks: dict[str, Any],
    metrics_map: dict[str, dict[str, Any]],
    quotes_map: dict[str, dict[str, Any]],
    *,
    self_quote: dict[str, Any] | None = None,
    self_mcap: float | None = None,
    daily_bars: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows = picks.get("rows") or []
    if not rows:
        return []
    target_seg = str((pick or {}).get("ai_segment") or "").strip()
    target_grp = str((pick or {}).get("group") or "").strip()

    same_seg: list[dict[str, Any]] = []
    same_grp: list[dict[str, Any]] = []
    for r in rows:
        sym = str(r.get("symbol") or "").strip().upper()
        if not sym:
            continue
        if target_seg and str(r.get("ai_segment") or "").strip() == target_seg:
            same_seg.append(r)
        elif target_grp and str(r.get("group") or "").strip() == target_grp:
            same_grp.append(r)

    chosen = same_seg + [r for r in same_grp if r not in same_seg]
    if not chosen and pick:
        chosen = [pick]
    chosen = chosen[:6]

    peer_rows: list[dict[str, Any]] = []
    for r in chosen:
        sym = str(r.get("symbol") or "").strip().upper()
        m = metrics_map.get(sym) or {}
        q = quotes_map.get(sym) or {}
        last = _num(q.get("last"))
        pct = _num(q.get("pct"))
        if sym == symbol and self_quote:
            if last is None:
                last = _num(self_quote.get("last"))
            if pct is None:
                cp = _num(self_quote.get("change_pct"))
                pct = (cp * 100.0) if cp is not None else _num(self_quote.get("chg_pct"))
        if sym == symbol and pct is None and last and last > 0 and daily_bars and len(daily_bars) >= 2:
            prev_c = _num((daily_bars[-2] or {}).get("close"))
            if prev_c and prev_c > 0:
                pct = (last - prev_c) / prev_c * 100.0
        shares = _num(m.get("shares"))
        mcap = _num(m.get("mcap"))
        if sym == symbol and self_mcap and self_mcap > 0:
            mcap = self_mcap
        elif last and shares and last > 0 and shares > 0:
            mcap = last * shares
        peer_rows.append(
            {
                "symbol": sym,
                "is_self": sym == symbol,
                "name_zh": str(r.get("name_zh") or r.get("display_name") or sym),
                "segment_zh": str(r.get("bucket") or r.get("group") or ""),
                "last": last,
                "pct": pct,
                "mcap": mcap,
                "pe": _num(m.get("pe")),
                "pb": _num(m.get("pb")),
                "dy": _num(m.get("dy")),
                "r5": _num(m.get("r5")),
                "ytd": _num(m.get("ytd")),
            }
        )
    return peer_rows


def _bar_day(bar: dict[str, Any]) -> str:
    return str(bar.get("session_date") or bar.get("date") or "")[:10]


def build_intraday_levels(
    *,
    quote: dict[str, Any] | None,
    daily_bars: list[dict[str, Any]] | None,
    ipo_price: float | None = None,
    ref_trade_date: date | None = None,
) -> dict[str, Any]:
    """计算今日预期波动带（±0.5σ / ±1σ / ±1.5σ / ±2σ）与多重支撑阻力位阶梯。

    优先使用 IBKR 期权隐含波动率（IV）计算日 σ = 昨收 × IV ÷ √252；
    若无期权 IV（如刚上市新股或未订期权），则用已收盘日 K 计算历史波动率 / ATR 估算并显式标明口径。
    """
    q = dict(quote or {})
    bars = [b for b in (daily_bars or []) if isinstance(b, dict) and _num(b.get("close"))]
    if ref_trade_date is not None:
        cutoff = ref_trade_date.isoformat()
        closed_bars = [b for b in bars if not (len(_bar_day(b)) == 10 and _bar_day(b) >= cutoff)]
    else:
        closed_bars = list(bars)
    last = _num(q.get("last"))
    prev = _num(q.get("prev_close")) or _num(q.get("prev"))
    if (prev is None or prev <= 0) and closed_bars:
        prev = _num(closed_bars[-1].get("close"))
    if (last is None or last <= 0) and prev and prev > 0:
        last = prev

    anchor = prev if (prev and prev > 0) else last
    ref_px = last if (last and last > 0) else anchor

    def _kind_vs(val: float, default_kind: str) -> str:
        if ref_px and ref_px > 0:
            if val > ref_px + 1e-6:
                return "resistance"
            if val < ref_px - 1e-6:
                return "support"
            return "pivot"
        return default_kind

    exp = q.get("expected_range") if isinstance(q.get("expected_range"), dict) else {}
    iv = _num(exp.get("iv")) or _num(q.get("implied_vol"))
    sigma = _num(exp.get("sigma"))
    sigma_source_zh = ""
    annual_vol_pct: float | None = None

    if sigma and sigma > 0 and anchor and anchor > 0:
        sigma_source_zh = "IBKR 期权隐含波动率 (IV)"
        if iv and iv > 0:
            annual_vol_pct = iv * 100.0 if iv <= 5.0 else iv
    elif anchor and anchor > 0 and len(closed_bars) >= 5:
        # 用最近最多 20 根已收盘日 K 对数收益率计算年化历史波动率（HV）
        closes = [_num(b.get("close")) for b in closed_bars[-21:]]
        closes = [c for c in closes if c and c > 0]
        rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
        if len(rets) >= 3:
            mean_r = sum(rets) / len(rets)
            var = sum((r - mean_r) ** 2 for r in rets) / max(1, len(rets) - 1)
            daily_std = math.sqrt(max(0.0, var))
            if daily_std > 0:
                sigma = anchor * daily_std
                annual_vol_pct = daily_std * math.sqrt(252.0) * 100.0
                sigma_source_zh = f"近 {len(rets)} 日历史波动率 (HV) 估算（无期权 IV）"
    if (sigma is None or sigma <= 0) and anchor and anchor > 0 and closed_bars:
        # 兜底：已收盘日 K 的 ATR 粗估
        trs = []
        for b in closed_bars[-14:]:
            hi, lo = _num(b.get("high")), _num(b.get("low"))
            if hi and lo and hi > lo:
                trs.append(hi - lo)
        if trs:
            sigma = sum(trs) / len(trs) * 0.75
            sigma_source_zh = f"近 {len(trs)} 日真实波幅 (ATR) 估算"
    if (sigma is None or sigma <= 0) and anchor and anchor > 0:
        q_hi, q_lo = _num(q.get("high")), _num(q.get("low"))
        if q_hi and q_lo and q_hi > q_lo:
            sigma = (q_hi - q_lo) * 0.65
            sigma_source_zh = "当日实时盘中振幅估算（日 K / 期权 IV 尚未就绪）"

    sigma_bands: list[dict[str, Any]] = []
    z_score: float | None = None
    zone_zh = "暂无足够波动率数据"
    if anchor and anchor > 0 and sigma and sigma > 0:
        for mult, label, role in (
            (2.0, "+2σ 极端强阻", "resistance"),
            (1.5, "+1.5σ 强阻力", "resistance"),
            (1.0, "+1σ 常规上沿", "resistance"),
            (0.5, "+0.5σ 弱阻力", "resistance"),
            (0.0, "昨收基准 (0σ)", "pivot"),
            (-0.5, "-0.5σ 弱支撑", "support"),
            (-1.0, "-1σ 常规下沿", "support"),
            (-1.5, "-1.5σ 强支撑", "support"),
            (-2.0, "-2σ 极端强撑", "support"),
        ):
            px_val = round(anchor + mult * sigma, 2)
            dist = ((px_val / last - 1.0) * 100.0) if (last and last > 0) else None
            sigma_bands.append(
                {
                    "mult": mult,
                    "label": label,
                    "role": role,
                    "kind": _kind_vs(px_val, role),
                    "price": px_val,
                    "dist_pct": round(dist, 2) if dist is not None else None,
                }
            )
        if last and last > 0:
            z_score = round((last - anchor) / sigma, 2)
            if z_score > 1.5:
                zone_zh = f"现价已突破 +1.5σ（{z_score:+.2f}σ），处于日内高位超伸区"
            elif z_score > 1.0:
                zone_zh = f"现价突破 +1σ 上沿（{z_score:+.2f}σ），贴近上方强阻力带"
            elif z_score >= 0.5:
                zone_zh = f"现价位于 ±1σ 偏强区（{z_score:+.2f}σ）"
            elif z_score > -0.5:
                zone_zh = f"现价位于昨收中轴附近（{z_score:+.2f}σ）"
            elif z_score >= -1.0:
                zone_zh = f"现价位于 ±1σ 偏弱区（{z_score:+.2f}σ），靠近下方第一支撑"
            elif z_score >= -1.5:
                zone_zh = f"现价跌破 -1σ 下沿（{z_score:+.2f}σ），进入下方支撑测试带"
            else:
                zone_zh = f"现价跌破 -1.5σ（{z_score:+.2f}σ），处于日内极端波动下沿"

    # 经典枢轴支撑阻力位与昨高/昨低（严格基于上一完整交易日 T-1 的 H / L / C；缺 T-1 时不偷看当日盘中高低）
    pivots: list[dict[str, Any]] = []
    ref_bar = closed_bars[-1] if closed_bars else None
    bh = _num(ref_bar.get("high")) if ref_bar else None
    bl = _num(ref_bar.get("low")) if ref_bar else None
    bc = _num(ref_bar.get("close")) if ref_bar else None
    if bh and bl and bc and bh >= bl > 0:
        p = (bh + bl + bc) / 3.0
        r1 = 2 * p - bl
        s1 = 2 * p - bh
        r2 = p + (bh - bl)
        s2 = p - (bh - bl)
        r3 = bh + 2 * (p - bl)
        s3 = bl - 2 * (bh - p)
        for code, label, val, role in (
            ("R3", "枢轴强阻 R3", r3, "resistance"),
            ("R2", "枢轴中阻 R2", r2, "resistance"),
            ("R1", "枢轴一阻 R1", r1, "resistance"),
            ("P", "日内枢轴 P", p, "pivot"),
            ("S1", "枢轴一撑 S1", s1, "support"),
            ("S2", "枢轴中撑 S2", s2, "support"),
            ("S3", "枢轴强撑 S3", s3, "support"),
        ):
            if val > 0:
                px_r = round(val, 2)
                dist = ((px_r / last - 1.0) * 100.0) if (last and last > 0) else None
                pivots.append(
                    {
                        "code": code,
                        "label": label,
                        "role": role,
                        "kind": _kind_vs(px_r, role),
                        "price": px_r,
                        "dist_pct": round(dist, 2) if dist is not None else None,
                    }
                )

    # 合并关键参考位并按价位从高到低排成统一梯队
    ladder: list[dict[str, Any]] = []
    for item in sigma_bands:
        if item["mult"] in (2.0, 1.0, -1.0, -2.0):
            ladder.append(
                {
                    "tag": f"{item['mult']:+g}σ",
                    "label": item["label"],
                    "source": "波动带",
                    "kind": item["kind"],
                    "price": item["price"],
                    "dist_pct": item["dist_pct"],
                }
            )
    for item in pivots:
        if item["code"] in ("R2", "R1", "P", "S1", "S2"):
            ladder.append(
                {
                    "tag": item["code"],
                    "label": item["label"],
                    "source": "枢轴位",
                    "kind": item["kind"],
                    "price": item["price"],
                    "dist_pct": item["dist_pct"],
                }
            )
    if bh and bl and bh >= bl > 0:
        for tag, label, raw_val, role in (
            ("昨高", "昨日最高 PDH", bh, "resistance"),
            ("昨低", "昨日最低 PDL", bl, "support"),
        ):
            px_v = round(raw_val, 2)
            dist = ((px_v / last - 1.0) * 100.0) if (last and last > 0) else None
            ladder.append(
                {
                    "tag": tag,
                    "label": label,
                    "source": "结构位",
                    "kind": _kind_vs(px_v, role),
                    "price": px_v,
                    "dist_pct": round(dist, 2) if dist is not None else None,
                }
            )
    # 均线（含当日最新价的动态均线）与 IPO 发行价
    closes_all = [_num(b.get("close")) for b in bars]
    closes_all = [c for c in closes_all if c and c > 0]
    for win in (5, 20):
        if len(closes_all) >= win:
            ma = round(sum(closes_all[-win:]) / win, 2)
            dist = ((ma / last - 1.0) * 100.0) if (last and last > 0) else None
            ladder.append(
                {
                    "tag": f"MA{win}",
                    "label": f"{win} 日均线",
                    "source": "技术位",
                    "kind": _kind_vs(ma, "resistance" if (last and ma > last) else "support"),
                    "price": ma,
                    "dist_pct": round(dist, 2) if dist is not None else None,
                }
            )
    if ipo_price and ipo_price > 0:
        px_ipo = round(ipo_price, 2)
        dist = ((px_ipo / last - 1.0) * 100.0) if (last and last > 0) else None
        ladder.append(
            {
                "tag": "IPO",
                "label": "IPO 发行价",
                "source": "发行基准",
                "kind": _kind_vs(px_ipo, "resistance" if (last and px_ipo > last) else "support"),
                "price": px_ipo,
                "dist_pct": round(dist, 2) if dist is not None else None,
            }
        )
    if last and last > 0:
        ladder.append(
            {
                "tag": "现价",
                "label": "当前实时/参考价",
                "source": "盘口",
                "kind": "current",
                "price": round(last, 2),
                "dist_pct": 0.0,
            }
        )
    ladder.sort(key=lambda r: float(r["price"]), reverse=True)

    return {
        "anchor_price": round(anchor, 2) if anchor else None,
        "last_price": round(last, 2) if last else None,
        "sigma": round(sigma, 2) if sigma else None,
        "sigma_pct": round((sigma / anchor) * 100.0, 2) if (sigma and anchor and anchor > 0) else None,
        "annual_vol_pct": round(annual_vol_pct, 1) if annual_vol_pct is not None else None,
        "sigma_source_zh": sigma_source_zh,
        "z_score": z_score,
        "zone_zh": zone_zh,
        "ref_trade_date": ref_trade_date.isoformat() if ref_trade_date else "",
        "ref_bar_date": _bar_day(ref_bar) if ref_bar else "",
        "sigma_bands": sigma_bands,
        "pivots": pivots,
        "ladder": ladder,
    }


def build_stock_analysis(
    *,
    symbol: str,
    today_et: date,
    dossier: dict[str, Any] | None,
    metric_row: dict[str, Any] | None,
    live_price: float | None,
    daily_bars: list[dict[str, Any]] | None,
    pick: dict[str, Any] | None,
    picks: dict[str, Any],
    metrics_map: dict[str, dict[str, Any]] | None = None,
    quotes_map: dict[str, dict[str, Any]] | None = None,
    quote_block: dict[str, Any] | None = None,
    now_et: datetime | None = None,
    bars_at: float = 0.0,
    chart_view: str = "day",
    chart_bars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """拼装单只股票的双层分析数据包（供 /api/stock/{sym} 与面板各页签消费）。"""
    from ibkr_engine.list_metrics import period_returns
    from ibkr_engine.tech_analysis import build_stock_technical_bundle, extract_clean_rth_quote_ts

    m = dict(metric_row or {})
    dos = dict(dossier or {})
    has_dossier = bool(dos)
    corp = dos.get("corporate_actions") if isinstance(dos.get("corporate_actions"), dict) else {}

    px = _num(live_price)
    if (px is None or px <= 0) and daily_bars:
        px = _num(daily_bars[-1].get("close"))

    returns = period_returns(daily_bars or [], last=px, as_of=today_et)
    raw_ipo_price = _num(corp.get("ipo_price"))
    ipo_date = _parse_iso_date(corp.get("ipo_date"))
    ipo_split_factor = split_factor_after(corp, ipo_date) if ipo_date is not None else 1.0
    ipo_price = (
        raw_ipo_price / ipo_split_factor
        if raw_ipo_price is not None and raw_ipo_price > 0 and ipo_split_factor > 0
        else raw_ipo_price
    )
    vs_ipo_pct: float | None = None
    if px is not None and px > 0 and ipo_price is not None and ipo_price > 0:
        vs_ipo_pct = (px / ipo_price - 1.0) * 100.0
    listing_days: int | None = None
    if ipo_date is not None and today_et >= ipo_date:
        listing_days = (today_et - ipo_date).days

    shares = _num(m.get("shares"))
    ext_mcap = _num(m.get("mcap"))
    calc_mcap = px * shares if px and shares and px > 0 and shares > 0 else None
    effective_mcap = calc_mcap if calc_mcap and calc_mcap > 0 else ext_mcap
    divergence_zh = check_mcap_divergence(calc_mcap, ext_mcap)

    ann_rev = _num(dos.get("annualized_revenue_usd"))
    ps_ratio: float | None = None
    if effective_mcap and effective_mcap > 0 and ann_rev and ann_rev > 0:
        ps_ratio = effective_mcap / ann_rev

    pe = _num(m.get("pe"))
    eps = _num(m.get("eps"))
    pb = _num(m.get("pb"))
    bps = _num(m.get("bps"))
    dy = _num(m.get("dy"))
    if (pe is None or pe <= 0) and px and eps and eps > 0:
        pe = px / eps
    if (pb is None or pb <= 0) and px and bps and bps > 0:
        pb = px / bps

    splits = corp.get("splits") if isinstance(corp.get("splits"), list) else []
    latest_split_note = ""
    if splits:
        last_sp = splits[-1]
        if isinstance(last_sp, dict):
            latest_split_note = str(last_sp.get("note_zh") or "")

    from ibkr_engine.us_session import equity_trade_date

    archetype = str(dos.get("archetype") or "mature")
    archetype_zh = str(dos.get("archetype_zh") or ("常规成熟标的" if not has_dossier else "重点跟踪标的"))
    trade_day = equity_trade_date(now_et) if now_et is not None else today_et
    today_levels = build_intraday_levels(
        quote=quote_block,
        daily_bars=daily_bars,
        ipo_price=ipo_price,
        ref_trade_date=trade_day,
    )
    rth_q_ts = extract_clean_rth_quote_ts(now_et=now_et, quote_block=quote_block)
    technical = build_stock_technical_bundle(
        symbol=symbol,
        daily_bars=daily_bars,
        bars_at=bars_at,
        now_et=now_et,
        live_price=live_price,
        price_is_rth_live=rth_q_ts is not None,
        quote_ts=rth_q_ts,
        rvol=_num(m.get("rvol")),
        chart_view=chart_view,
        chart_bars=chart_bars,
        today_levels=today_levels,
    )

    return {
        "symbol": symbol,
        "has_dossier": has_dossier,
        "archetype": archetype,
        "archetype_zh": archetype_zh,
        "updated_at": str(dos.get("updated_at") or ""),
        "last_filing": dos.get("last_filing") if isinstance(dos.get("last_filing"), dict) else None,
        "share_structure_zh": str(corp.get("share_structure_zh") or ""),
        "split_note_zh": latest_split_note,
        "divergence_warn_zh": divergence_zh,
        "performance": {
            "r5": returns.get("r5"),
            "r10": returns.get("r10"),
            "r6m": returns.get("r6m"),
            "ytd": returns.get("ytd"),
            "ipo_date": str(corp.get("ipo_date") or ""),
            "ipo_price": ipo_price,
            "ipo_price_raw": raw_ipo_price,
            "ipo_split_factor": ipo_split_factor,
            "vs_ipo_pct": vs_ipo_pct,
            "listing_days": listing_days,
        },
        "valuation": {
            "mcap": effective_mcap,
            "shares": shares,
            "ps_annualized": ps_ratio,
            "ps_basis_zh": str(dos.get("annualized_revenue_basis_zh") or ""),
            "pe_ttm": pe,
            "eps_ttm": eps,
            "pb": pb,
            "bps": bps,
            "dy_ttm": dy,
        },
        "periods": list(dos.get("periods") or []),
        "segments": list(dos.get("segments") or []),
        "capital_and_commitments": list(dos.get("capital_and_commitments") or []),
        "events": _enrich_events(dos.get("events"), today_et),
        "watch_metrics": list(dos.get("watch_metrics") or []),
        "bull_facts": list(dos.get("bull_facts") or []),
        "bear_facts": list(dos.get("bear_facts") or []),
        "peers": _build_peers(
            symbol,
            pick,
            picks,
            metrics_map or {},
            quotes_map or {},
            self_quote=quote_block,
            self_mcap=effective_mcap,
            daily_bars=daily_bars,
        ),
        "today_levels": today_levels,
        "technical": technical,
    }
