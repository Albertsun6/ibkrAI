"""模块 1.3.2 全市场百亿高波双轨扫描与无偏主池重评核心引擎（ADR-0014）。

职责边界：
- L0 离线全美股百亿底池量化评估与去噪（严格复用 picks_volatility 同口径指标）；
- 彻底打破旧 65 只主池默认保留权，按统一大盘高波硬标准对全美股进行无偏评估与淘汰归因；
- 只读加载 universe_largecap_hv.json（inode+mtime+size+deepcopy 缓存防并发污染）并与 L1 盘中雷达内存 Join。
- 零网络请求、零历史 K 线排队列、零报单触碰。
"""

from __future__ import annotations

import copy
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

from ibkr_engine.bar_freshness import bars_cover_returns
from ibkr_engine.picks_volatility import (
    _completed_bars,
    _finite,
    _round_half_up,
    _score_against,
    clean_ohlcv_bars,
    compute_adr20,
    compute_atr20_pct,
    compute_cross_sectional_rs,
    compute_rs_raw,
    compute_rvol,
    corwin_schultz_spread_pct,
)
from ibkr_engine.stock_detail import normalize_symbol

_ADR5_WINDOW = 5
_MIN_ADR5_DAYS = 5
_MIN_UNIVERSE_FRICTION_DAYS = 10

# 仅保留单词边界匹配的非普通股特征；严禁使用子串 "unit" 以免误杀 UnitedHealth (UNH) 等公司。
# 同时保留 American Depositary Shares / Receipts 等优质美股 ADR（如 TSM / ARM / BABA / SE）。
_EXCLUDED_SECURITY_RE = re.compile(
    r"\b(?:warrants?|rights?|units?|preferred|preference|debentures?|"
    r"notes\s+due|subordinated\s+notes|etfs?|etns?|trust\s+units?|"
    r"beneficial\s+interest|contingent\s+value\s+rights?|cvr|spac)\b",
    re.IGNORECASE,
)
_BOND_YIELD_RE = re.compile(r"\b\d+(?:\.\d+)?%|\bdue\s+20\d{2}\b", re.IGNORECASE)
_CLASS_SUFFIX_RE = re.compile(
    r"\b(?:class\s+[a-z]|series\s+[a-z0-9]+|common\s+stock|capital\s+stock|"
    r"ordinary\s+shares?|american\s+depositary\s+shares?|ads|adr|"
    r"incorporated|corporation|corp\.?|inc\.?|company|co\.?|limited|ltd\.?|plc|n\.v\.?|s\.a\.?)\b",
    re.IGNORECASE,
)

# 已知双层股权首选保留映射：淘汰代码 -> 优先保留的主流动性/投票权代码。
DUAL_CLASS_DROP_TO_KEEP: dict[str, str] = {
    "GOOG": "GOOGL",
    "BRK.A": "BRK.B",
    "FOXA": "FOX",
    "NWSA": "NWS",
    "BF.A": "BF.B",
    "HEI.A": "HEI",
    "LEN.B": "LEN",
    "UHAL.B": "UHAL",
    "FWONA": "FWONK",
    "LBRDA": "LBRDK",
    "LSXMA": "LSXMK",
    "ZG": "Z",
    "DISCA": "DISCK",
}

_SECTOR_TO_BUCKET: dict[str, str] = {
    "Technology": "科技",
    "Telecommunications": "科技",
    "Finance": "金融",
    "Financials": "金融",
    "Health Care": "医疗",
    "Healthcare": "医疗",
    "Consumer Discretionary": "消费",
    "Consumer Staples": "消费",
    "Energy": "能源",
    "Industrials": "工业",
    "Basic Materials": "基础材料",
    "Utilities": "AI 电力基建",
    "Real Estate": "房地产",
}

_SECTOR_EN_TO_ZH: dict[str, str] = {
    "Technology": "科技",
    "Telecommunications": "科技",
    "Finance": "金融",
    "Financials": "金融",
    "Health Care": "医疗",
    "Healthcare": "医疗",
    "Consumer Discretionary": "消费",
    "Consumer Staples": "消费",
    "Energy": "能源",
    "Industrials": "工业",
    "Basic Materials": "基础材料",
    "Utilities": "公用事业",
    "Real Estate": "房地产",
}

_UNIVERSE_CACHE: dict[str, tuple[int, int, int, dict[str, Any]]] = {}


def compute_adr5(
    cleaned: list[dict[str, Any]],
    *,
    as_of: date | None = None,
    rth_open: bool = False,
) -> float | None:
    """5 日平均日内波幅 ADR5% = mean((High / Low - 1) * 100)，用于剔除现金收购横盘死水股。"""
    if not cleaned:
        return None
    if as_of is not None and not bars_cover_returns(cleaned, as_of):
        return None
    done = _completed_bars(cleaned, as_of=as_of, rth_open=rth_open)
    valid = [b for b in done if b["high"] >= b["low"] > 0]
    window = valid[-_ADR5_WINDOW:]
    if len(window) < _MIN_ADR5_DAYS:
        return None
    adr = sum((b["high"] / b["low"] - 1.0) * 100.0 for b in window) / len(window)
    return round(adr, 2)


def normalize_nasdaq_symbol(raw: Any) -> str | None:
    """标准化美股代码：BRK/B 或 BRK B 统一转为 BRK.B；含 ^ / $ 等衍生后缀返回 None。"""
    text = str(raw or "").strip().upper()
    if not text or "^" in text or "$" in text:
        return None
    return normalize_symbol(text.replace("/", "."))


def to_yahoo_symbol(symbol: str) -> str:
    """引擎规范代码转 Yahoo Finance 格式（BRK.B -> BRK-B）。"""
    return str(symbol or "").strip().upper().replace(".", "-")


def is_excluded_security(
    raw_symbol: Any,
    name: Any,
    *,
    is_etf: bool = False,
    is_test: bool = False,
) -> bool:
    """剔除 ETF/ETN、优先股、权证、债券、测试代码及 ^/$ 衍生品；保留优质普通股与 ADR。"""
    if is_etf or is_test:
        return True
    sym_raw = str(raw_symbol or "").strip().upper()
    if not sym_raw or "^" in sym_raw or "$" in sym_raw:
        return True
    if normalize_nasdaq_symbol(sym_raw) is None:
        return True
    sec_name = str(name or "").strip()
    if not sec_name:
        return False
    if _EXCLUDED_SECURITY_RE.search(sec_name):
        return True
    if _BOND_YIELD_RE.search(sec_name) and ("preferred" in sec_name.lower() or "depositary" in sec_name.lower() or "notes" in sec_name.lower()):
        return True
    return False


def _company_dedupe_key(name: str) -> str:
    cleaned = _CLASS_SUFFIX_RE.sub(" ", str(name or ""))
    cleaned = re.sub(r"[^A-Za-z0-9]+", " ", cleaned).strip().lower()
    return cleaned


def dedupe_dual_class(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """双层股权去重：同公司多股类只保留首选代码或流动性更佳的一类。"""
    by_sym: dict[str, dict[str, Any]] = {}
    for row in rows:
        sym = normalize_nasdaq_symbol(row.get("symbol"))
        if not sym:
            continue
        item = dict(row)
        item["symbol"] = sym
        prev = by_sym.get(sym)
        if prev is None or (_finite(item.get("mcap")) or 0.0) > (_finite(prev.get("mcap")) or 0.0):
            by_sym[sym] = item

    # 1) 显式双层映射优先
    for drop_sym, keep_sym in DUAL_CLASS_DROP_TO_KEEP.items():
        if drop_sym in by_sym and keep_sym in by_sym:
            by_sym.pop(drop_sym, None)

    # 2) 按清洗后公司主体名合并残余多类股（至少 6 个字符避免短前缀误并）
    by_company: dict[str, dict[str, Any]] = {}
    passthrough: list[dict[str, Any]] = []
    for sym, row in by_sym.items():
        ckey = _company_dedupe_key(str(row.get("name") or ""))
        if len(ckey) < 6:
            passthrough.append(row)
            continue
        cur = by_company.get(ckey)
        if cur is None:
            by_company[ckey] = row
            continue
        cur_score = (_finite(cur.get("adv_usd")) or 0.0, _finite(cur.get("dollar_volume")) or 0.0)
        new_score = (_finite(row.get("adv_usd")) or 0.0, _finite(row.get("dollar_volume")) or 0.0)
        if new_score > cur_score:
            by_company[ckey] = row

    merged = list(by_company.values()) + passthrough
    merged.sort(key=lambda r: (-float(_finite(r.get("mcap")) or 0.0), r["symbol"]))
    return merged


def compute_universe_bar_metrics(
    bars: list[dict[str, Any]] | None,
    *,
    as_of: date,
    ref_price: float | None = None,
    existing_spread_pct: float | None = None,
    existing_spread_source: str = "",
) -> dict[str, Any]:
    """基于日 K 计算全市场底池指标；已有 IBKR 盘中实测点差时无损保留。"""
    cleaned = clean_ohlcv_bars(bars)
    valid = [b for b in cleaned if b["volume"] > 0 and b["close"] > 0]
    px = _finite(ref_price)
    if (px is None or px <= 0) and valid:
        px = valid[-1]["close"]

    adr20 = compute_adr20(cleaned, as_of=as_of, rth_open=False)
    adr5 = compute_adr5(cleaned, as_of=as_of, rth_open=False)
    atr20 = compute_atr20_pct(cleaned, ref_price=px, as_of=as_of, rth_open=False)
    rvol = compute_rvol(cleaned, as_of=as_of, moment=None, live_vol=None)
    rs_raw = compute_rs_raw(cleaned, ref_price=px, as_of=as_of, rth_open=False)

    adv_usd = None
    avg_vol = None
    if len(valid) >= _MIN_UNIVERSE_FRICTION_DAYS:
        win = valid[-63:]
        adv_usd = round(sum(b["close"] * b["volume"] for b in win) / len(win), 0)
        avg_vol = round(sum(b["volume"] for b in win) / len(win), 0)

    measured = _finite(existing_spread_pct)
    if measured is not None and measured >= 0 and str(existing_spread_source).startswith("IBKR"):
        spread_pct = round(measured, 4)
        spread_src = str(existing_spread_source)
    else:
        spread_pct = corwin_schultz_spread_pct(cleaned, n_days=63)
        spread_src = "Corwin-Schultz 63日估算" if spread_pct is not None else ""

    r5 = None
    ytd = None
    if len(valid) >= 6 and valid[-6]["close"] > 0 and px and px > 0:
        r5 = round((px / valid[-6]["close"] - 1.0) * 100.0, 4)
    prev_year_bars = [b for b in valid if b["date"] < f"{as_of.year:04d}-01-01"]
    if prev_year_bars and prev_year_bars[-1]["close"] > 0 and px and px > 0:
        ytd = round((px / prev_year_bars[-1]["close"] - 1.0) * 100.0, 4)

    return {
        "last": round(px, 4) if px is not None else None,
        "adr20": adr20,
        "adr5": adr5,
        "atr20": atr20,
        "rvol": rvol,
        "rs_raw": rs_raw,
        "adv_usd": adv_usd,
        "avg_volume": avg_vol,
        "spread_pct": spread_pct,
        "spread_source": spread_src,
        "r5": r5,
        "ytd": ytd,
        "n_days": len(valid),
    }


def score_universe_liquidity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """以全市场有效样本作统一基准尺子：60% 日均成交额 + 30% 点差 + 10% 成交股数十分位换算 1–10 分。"""
    adv_ref: list[float] = []
    sp_ref: list[float] = []
    vol_ref: list[float] = []
    for r in rows:
        a = _finite(r.get("adv_usd"))
        sp = _finite(r.get("spread_pct"))
        v = _finite(r.get("avg_volume"))
        if a is not None and a > 0 and sp is not None and sp >= 0 and v is not None and v > 0:
            adv_ref.append(a)
            sp_ref.append(sp)
            vol_ref.append(v)

    rs_raw_map = {str(r["symbol"]): _finite(r.get("rs_raw")) for r in rows if r.get("symbol")}
    rs_scores = compute_cross_sectional_rs(rs_raw_map)

    out: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        a = _finite(item.get("adv_usd"))
        sp = _finite(item.get("spread_pct"))
        v = _finite(item.get("avg_volume"))
        s_adv = _score_against(adv_ref, a, ascending=False)
        s_sp = _score_against(sp_ref, sp, ascending=True)
        s_vol = _score_against(vol_ref, v, ascending=False)
        if s_adv is not None and s_sp is not None and s_vol is not None:
            item["liq_score"] = int(_round_half_up(0.6 * s_adv + 0.3 * s_sp + 0.1 * s_vol))
            item["liq_parts"] = {"adv": s_adv, "spread": s_sp, "vol": s_vol}
        else:
            item["liq_score"] = None
            item["liq_parts"] = {}
        item["rs"] = rs_scores.get(str(item.get("symbol") or ""))
        out.append(item)
    return out


def evaluate_high_vol_eligibility(
    row: dict[str, Any],
    *,
    min_mcap_usd: float = 10_000_000_000.0,
    min_adr20: float = 3.0,
    min_adr5: float = 1.5,
    min_adv_usd: float = 50_000_000.0,
    min_liq_score: int = 6,
    max_spread_pct: float = 2.5,
) -> tuple[bool, list[str]]:
    """无偏评估单只标的是否满足大盘高波硬标准，并返回可审计淘汰原因。"""
    reasons: list[str] = []
    mcap = _finite(row.get("mcap"))
    adr20 = _finite(row.get("adr20"))
    adr5 = _finite(row.get("adr5"))
    adv = _finite(row.get("adv_usd"))
    liq = _finite(row.get("liq_score"))
    spread = _finite(row.get("spread_pct"))

    if mcap is None or mcap < min_mcap_usd:
        yi = (mcap / 1e8) if mcap is not None else None
        reasons.append(f"市值不足${min_mcap_usd/1e8:.0f}亿（当前{f'${yi:.1f}亿' if yi is not None else '缺失'}）")
    if adr20 is None or adr20 < min_adr20:
        reasons.append(f"20日ADR%<{min_adr20:.1f}%（当前{f'{adr20:.2f}%' if adr20 is not None else '缺失'}）")
    if adr5 is None or adr5 < min_adr5:
        reasons.append(f"近5日ADR%<{min_adr5:.1f}%/疑似横盘死水（当前{f'{adr5:.2f}%' if adr5 is not None else '缺失'}）")
    if adv is None or adv < min_adv_usd:
        reasons.append(f"日均成交额<${min_adv_usd/1e6:.0f}M（当前{f'${adv/1e6:.1f}M' if adv is not None else '缺失'}）")
    if liq is None or liq < min_liq_score:
        reasons.append(f"流动性分<{min_liq_score}（当前{int(liq) if liq is not None else '缺失'}）")
    if spread is None or spread > max_spread_pct:
        reasons.append(f"点差>{max_spread_pct:.2f}%（当前{f'{spread:.3f}%' if spread is not None else '缺失'}）")
    return len(reasons) == 0, reasons


def map_sector_and_bucket(
    row: dict[str, Any],
    *,
    ai_segments: dict[str, str] | None = None,
) -> tuple[str, str, str]:
    """返回 (中文一级sector, bucket分组名, ai_segment)。"""
    sym = str(row.get("symbol") or "").upper()
    ai_map = ai_segments or {}
    raw_sector = str(row.get("sector_raw") or row.get("sector") or "").strip()
    raw_ind = str(row.get("industry") or "").strip()
    low_ind = raw_ind.lower()

    if sym in ai_map:
        sector_zh = _SECTOR_EN_TO_ZH.get(raw_sector, raw_sector if raw_sector in _SECTOR_EN_TO_ZH.values() else "科技")
        return sector_zh, "AI 产业链", ai_map[sym]

    sector_zh = _SECTOR_EN_TO_ZH.get(raw_sector, raw_sector if raw_sector else "其他")
    if "gold" in low_ind or "precious metals" in low_ind or "silver" in low_ind:
        return "基础材料", "黄金", ""
    if "major banks" in low_ind or "regional banks" in low_ind or "savings institutions" in low_ind:
        return "金融", "银行", ""
    if raw_sector == "Utilities" or "electric utilities" in low_ind or "power generation" in low_ind or "nuclear" in low_ind:
        return "公用事业" if raw_sector == "Utilities" else sector_zh, "AI 电力基建", ""
    bucket = _SECTOR_TO_BUCKET.get(raw_sector, sector_zh or "其他")
    return sector_zh, bucket, ""


def select_unbiased_master_picks(
    evaluated_rows: list[dict[str, Any]],
    *,
    target_n: int = 45,
    max_per_sector: int = 32,
    max_per_industry: int = 12,
) -> list[dict[str, Any]]:
    """无偏精选全市场百亿高波 Top N（严格一视同仁、不保留任何历史低波/豁免特权）。"""
    eligible = [dict(r) for r in evaluated_rows if r.get("eligible") is True]

    def _rank_key(r: dict[str, Any]) -> tuple[float, float, float, float]:
        adr20 = float(_finite(r.get("adr20")) or 0.0)
        liq = float(_finite(r.get("liq_score")) or 0.0)
        rs = float(_finite(r.get("rs")) or 50.0)
        adv = float(_finite(r.get("adv_usd")) or 0.0)
        mcap = float(_finite(r.get("mcap")) or 0.0)
        # 大盘高波无偏综合得分：高日内波幅 × 机构级成交深度/百亿规模 × 低摩擦 × 动量
        vol_score = min(adr20, 14.0) * 1.15
        depth_score = max(0.0, math.log10(max(adv, 1e7)) - 7.7) * 1.8 + max(0.0, math.log10(max(mcap, 1e10)) - 10.0) * 1.1
        friction_score = (liq - 5.0) * 0.55
        rs_score = rs / 50.0
        composite = vol_score + depth_score + friction_score + rs_score
        return (round(composite, 6), adr20, adv, -float(_finite(r.get("spread_pct")) or 9.9))

    eligible.sort(key=_rank_key, reverse=True)
    chosen: list[dict[str, Any]] = []
    chosen_syms: set[str] = set()
    sec_cnt: dict[str, int] = {}
    ind_cnt: dict[str, int] = {}

    for row in eligible:
        sym = str(row.get("symbol") or "")
        if not sym or sym in chosen_syms:
            continue
        sec = str(row.get("sector_zh") or row.get("sector") or "其他")
        ind = str(row.get("industry") or "")
        if sec_cnt.get(sec, 0) >= max_per_sector:
            continue
        if ind and ind_cnt.get(ind, 0) >= max_per_industry:
            continue
        chosen.append(row)
        chosen_syms.add(sym)
        sec_cnt[sec] = sec_cnt.get(sec, 0) + 1
        if ind:
            ind_cnt[ind] = ind_cnt.get(ind, 0) + 1
        if len(chosen) >= target_n:
            break

    # 若受行业分散帽限制未满 target_n，放宽行业帽补齐高质量达标标的
    if len(chosen) < target_n:
        for row in eligible:
            sym = str(row.get("symbol") or "")
            if not sym or sym in chosen_syms:
                continue
            chosen.append(row)
            chosen_syms.add(sym)
            if len(chosen) >= target_n:
                break

    for idx, row in enumerate(chosen, start=1):
        row["rank"] = idx
    return chosen


def load_largecap_universe(path: Path | str | None) -> dict[str, Any]:
    """按文件 (inode, mtime_ns, size) 缓存只读全市场百亿底池，返回深拷贝防并发污染。"""
    if path is None:
        return {"ok": False, "error": "未配置全市场底池路径", "rows": [], "generated_at": "", "data_as_of": "", "total": 0}
    target = Path(path)
    key = str(target)
    try:
        st = target.stat()
    except FileNotFoundError:
        return {"ok": False, "error": f"全市场百亿底池未生成：{target}", "rows": [], "generated_at": "", "data_as_of": "", "total": 0}
    except OSError as exc:
        return {"ok": False, "error": f"全市场底池读取失败：{exc}", "rows": [], "generated_at": "", "data_as_of": "", "total": 0}

    cached = _UNIVERSE_CACHE.get(key)
    if cached is not None and cached[0] == st.st_ino and cached[1] == st.st_mtime_ns and cached[2] == st.st_size:
        return copy.deepcopy(cached[3])

    try:
        import json

        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"全市场底池 JSON 解析失败：{exc}", "rows": [], "generated_at": "", "data_as_of": "", "total": 0}

    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        return {"ok": False, "error": "全市场底池格式非法：缺少 rows 列表", "rows": [], "generated_at": "", "data_as_of": "", "total": 0}

    rows = [r for r in raw["rows"] if isinstance(r, dict) and r.get("symbol")]
    parsed = {
        "ok": True,
        "error": "",
        "generated_at": str(raw.get("generated_at") or ""),
        "data_as_of": str(raw.get("data_as_of") or ""),
        "source": str(raw.get("source") or "Nasdaq Screener + Yahoo v8"),
        "stats": dict(raw.get("stats") or {}),
        "rows": rows,
        "total": len(rows),
    }
    _UNIVERSE_CACHE[key] = (st.st_ino, st.st_mtime_ns, st.st_size, parsed)
    return copy.deepcopy(parsed)


def merge_universe_with_radar(
    universe_doc: dict[str, Any],
    radar_doc: dict[str, Any] | None = None,
    *,
    picks_syms: set[str] | None = None,
    watch_syms: set[str] | None = None,
) -> dict[str, Any]:
    """将 L0 离线百亿底池与 L1 盘中 IBKR Scanner 异动雷达做内存 Join，绝不发起历史 K 线排队列。"""
    picks_set = {normalize_symbol(s) or "" for s in (picks_syms or set()) if s}
    picks_set.discard("")
    watch_set = {normalize_symbol(s) or "" for s in (watch_syms or set()) if s}
    watch_set.discard("")

    radar = radar_doc if isinstance(radar_doc, dict) else {}
    hits = radar.get("hits") if isinstance(radar.get("hits"), dict) else {}
    normalized_hits: dict[str, dict[str, Any]] = {}
    for sym_raw, info in hits.items():
        sym = normalize_symbol(sym_raw) or ""
        if sym and isinstance(info, dict):
            normalized_hits[sym] = info

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for base in universe_doc.get("rows") or []:
        if not isinstance(base, dict):
            continue
        sym = normalize_symbol(base.get("symbol")) or ""
        if not sym or sym in seen:
            continue
        seen.add(sym)
        row = dict(base)
        row["symbol"] = sym
        hit = normalized_hits.get(sym) or {}
        tags = list(hit.get("tags") or [])
        ranks = dict(hit.get("ranks") or {})
        row["in_play_tags"] = tags
        row["in_play_ranks"] = ranks
        row["radar_only"] = False
        row["in_pool"] = sym in picks_set
        row["in_watch"] = sym in watch_set
        rows.append(row)

    # 盘中雷达击中但 L0 尚未纳入的新晋/边界百亿标的同样合并进结果，方便立刻可见
    for sym, hit in normalized_hits.items():
        if sym in seen:
            continue
        company = str(hit.get("company") or "")
        if is_excluded_security(sym, company):
            continue
        seen.add(sym)
        rows.append(
            {
                "symbol": sym,
                "name": company or sym,
                "name_zh": "",
                "sector": "",
                "industry": "",
                "mcap": None,
                "adr20": None,
                "adr5": None,
                "atr20": None,
                "rs": None,
                "rvol": None,
                "adv_usd": None,
                "avg_volume": None,
                "spread_pct": None,
                "liq_score": None,
                "eligible": False,
                "in_play_tags": list(hit.get("tags") or []),
                "in_play_ranks": dict(hit.get("ranks") or {}),
                "radar_only": True,
                "in_pool": sym in picks_set,
                "in_watch": sym in watch_set,
            }
        )

    radar_hit_count = sum(1 for r in rows if r.get("in_play_tags"))
    return {
        "ok": bool(universe_doc.get("ok")) or bool(rows),
        "error": str(universe_doc.get("error") or "") if not rows else "",
        "generated_at": str(universe_doc.get("generated_at") or ""),
        "data_as_of": str(universe_doc.get("data_as_of") or ""),
        "total": len(rows),
        "eligible_count": sum(1 for r in rows if r.get("eligible") is True),
        "radar_status": str(radar.get("status") or ("idle" if not radar else "unknown")),
        "radar_ok": bool(radar.get("ok")),
        "radar_error": str(radar.get("error") or ""),
        "radar_scanned_at": str(radar.get("scanned_at") or ""),
        "radar_cached": bool(radar.get("cached")),
        "radar_hit_count": radar_hit_count,
        "radar_ok_channels": radar.get("ok_channels"),
        "radar_total_channels": radar.get("total_channels"),
        "rows": rows,
    }
