"""L0 全美股百亿底池构建与旧主池无偏大换血重评脚本（ADR-0014）。

用法：
  PYTHONPATH=restart/engine/src python3 scripts/build_largecap_universe.py --rebuild-picks
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE_SRC = REPO_ROOT / "restart" / "engine" / "src"
if str(ENGINE_SRC) not in sys.path:
    sys.path.insert(0, str(ENGINE_SRC))

from ibkr_engine.atomic_json import atomic_write_json
from ibkr_engine.company_names import load_company_names
from ibkr_engine.personal import editable_path
from ibkr_engine.universe_scanner import (
    compute_universe_bar_metrics,
    dedupe_dual_class,
    evaluate_high_vol_eligibility,
    is_excluded_security,
    map_sector_and_bucket,
    normalize_nasdaq_symbol,
    score_universe_liquidity,
    select_unbiased_master_picks,
    to_yahoo_symbol,
)
from ibkr_engine.us_session import last_us_equity_session

ET = ZoneInfo("America/New_York")

NASDAQ_SCREENER_URL = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true"
SYMDIR_URLS = {
    "nasdaqlisted.txt": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "otherlisted.txt": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
}
YAHOO_CHART_HOSTS = ("query1.finance.yahoo.com", "query2.finance.yahoo.com")
YAHOO_CHART_URL = "https://{host}/v8/finance/chart/{sym}?range=6mo&interval=1d"
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

DEFAULT_UNIVERSE_OUT = REPO_ROOT / "restart" / "engine" / "config" / "universe_largecap_hv.json"
DEFAULT_PICKS_PATH = editable_path("stock_picks.json")
DEFAULT_NAMES_PATH = REPO_ROOT / "restart" / "engine" / "config" / "company_names_zh.yaml"
DEFAULT_VERIFIED_PROFILES = REPO_ROOT / "restart" / "screening" / "picks" / "verified_profiles.json"
DEFAULT_AI_UNIVERSE = REPO_ROOT / "restart" / "screening" / "picks" / "ai_universe.yaml"
DEFAULT_REPORT_OUT = REPO_ROOT / "restart" / "screening" / "picks" / "output" / "pool_reeval_report.md"

_NASDAQ_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}
_YAHOO_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
}

_SUFFIX_CLEAN_RE = re.compile(
    r"\s+(?:Common\s+Stock|Capital\s+Stock|Ordinary\s+Shares?|Common\s+Shares?|"
    r"Class\s+[A-C]\s+Common\s+Stock|Class\s+[A-C]\s+Ordinary\s+Shares?|"
    r"American\s+Depositary\s+Shares(?:\s+each\s+representing[^,]+)?|"
    r"New\s+York\s+Registry\s+Shares|ADS)\s*(?:\([A-Z]{2}\))?$",
    re.IGNORECASE,
)


def _http_get_text(url: str, *, headers: dict[str, str] | None = None, timeout: float = 20.0, retries: int = 3) -> str:
    hdrs = dict(_NASDAQ_HEADERS)
    if headers:
        hdrs.update(headers)
    last_exc: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                time.sleep(1.5 * (2**attempt) + random.uniform(0.1, 0.5))
                continue
            raise
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(1.0 * (2**attempt))
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError(f"GET failed: {url}")


def _parse_float(raw: Any) -> float | None:
    if raw in (None, "", "NA", "N/A"):
        return None
    text = str(raw).strip().replace("$", "").replace(",", "").replace("%", "")
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    return val if val == val else None


def _clean_en_name(raw_name: str, symbol: str) -> str:
    text = re.sub(r"\s+", " ", str(raw_name or "")).strip()
    if not text:
        return symbol
    cleaned = _SUFFIX_CLEAN_RE.sub("", text).strip(" ,;-")
    # 某些名字末尾还有一层 Common Stock / Ordinary Shares
    cleaned = _SUFFIX_CLEAN_RE.sub("", cleaned).strip(" ,;-")
    return cleaned or text


def fetch_symbol_directory(cache_dir: Path, *, refresh: bool = False) -> dict[str, dict[str, Any]]:
    """拉取 nasdaqtrader.com 全美上市目录 -> {norm_symbol: {exchange, sec_name, is_etf, is_test}}。"""
    out: dict[str, dict[str, Any]] = {}
    for fname, url in SYMDIR_URLS.items():
        cpath = cache_dir / fname
        if refresh or not cpath.is_file():
            text = _http_get_text(url, timeout=25.0)
            cpath.parent.mkdir(parents=True, exist_ok=True)
            cpath.write_text(text, encoding="utf-8")
        else:
            text = cpath.read_text(encoding="utf-8")
        for line in text.splitlines():
            parts = line.rstrip("\n").split("|")
            if len(parts) < 7 or parts[0] in ("Symbol", "ACT Symbol") or line.startswith("File Creation"):
                continue
            raw_sym = parts[0].strip().upper()
            norm_sym = normalize_nasdaq_symbol(raw_sym)
            if not norm_sym:
                continue
            if fname == "nasdaqlisted.txt":
                is_test = parts[3].strip().upper() == "Y"
                is_etf = parts[6].strip().upper() == "Y"
                exchange = "纳斯达克"
                sec_name = parts[1].strip()
            else:
                is_etf = parts[4].strip().upper() == "Y"
                is_test = parts[6].strip().upper() == "Y"
                ex_code = parts[2].strip().upper()
                exchange = {"N": "纽交所", "A": "纽交所美国", "P": "纽交所高增长板", "Z": "Cboe", "V": "IEX"}.get(ex_code, ex_code)
                sec_name = parts[1].strip()
            out[norm_sym] = {
                "raw_symbol": raw_sym,
                "exchange": exchange,
                "sec_name": sec_name,
                "is_etf": is_etf,
                "is_test": is_test,
            }
    return out


def fetch_nasdaq_screener(cache_dir: Path, *, refresh: bool = False) -> list[dict[str, Any]]:
    cpath = cache_dir / "nasdaq_screener.json"
    if refresh or not cpath.is_file():
        text = _http_get_text(NASDAQ_SCREENER_URL, timeout=30.0)
        cpath.parent.mkdir(parents=True, exist_ok=True)
        cpath.write_text(text, encoding="utf-8")
    else:
        text = cpath.read_text(encoding="utf-8")
    payload = json.loads(text)
    rows = ((payload.get("data") or {}).get("rows") or []) if isinstance(payload, dict) else []
    return [r for r in rows if isinstance(r, dict)]


def fetch_yahoo_bars(symbol: str, cache_dir: Path, *, refresh: bool = False, idx: int = 0) -> list[dict[str, Any]]:
    bars_dir = cache_dir / "bars"
    bars_dir.mkdir(parents=True, exist_ok=True)
    safe_name = symbol.replace("/", "_").replace(".", "_")
    cpath = bars_dir / f"{safe_name}.json"
    if not refresh and cpath.is_file():
        try:
            doc = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and isinstance(doc.get("bars"), list):
                return doc["bars"]
        except (OSError, json.JSONDecodeError):
            pass

    ysym = to_yahoo_symbol(symbol)
    host = YAHOO_CHART_HOSTS[idx % len(YAHOO_CHART_HOSTS)]
    url = YAHOO_CHART_URL.format(host=host, sym=ysym)
    try:
        raw_text = _http_get_text(url, headers=_YAHOO_HEADERS, timeout=10.0, retries=3)
        payload = json.loads(raw_text)
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not isinstance(result, dict):
            return []
        ts_list = result.get("timestamp") or []
        quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        vols = quote.get("volume") or []
        bars: list[dict[str, Any]] = []
        for idx, ts in enumerate(ts_list):
            if ts is None or idx >= len(highs) or idx >= len(lows) or idx >= len(closes) or idx >= len(vols):
                continue
            o = opens[idx] if idx < len(opens) else None
            h, l, c, v = highs[idx], lows[idx], closes[idx], vols[idx]
            if h is None or l is None or c is None or v is None or h <= 0 or l <= 0 or c <= 0 or v < 0:
                continue
            day_str = dt.datetime.fromtimestamp(int(ts), tz=ET).date().isoformat()
            bars.append(
                {
                    "date": day_str,
                    "open": round(float(o if o is not None and o > 0 else c), 4),
                    "high": round(float(h), 4),
                    "low": round(float(l), 4),
                    "close": round(float(c), 4),
                    "volume": float(v),
                }
            )
        atomic_write_json(cpath, {"symbol": symbol, "bars": bars})
        return bars
    except Exception:
        return []


def _load_ai_segments(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    if not path.is_file():
        return {}, {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    seg_short: dict[str, str] = {}
    for seg in doc.get("segments") or []:
        if isinstance(seg, dict) and seg.get("name"):
            seg_short[str(seg["name"])] = str(seg.get("short") or seg["name"])
    sym_seg: dict[str, str] = {}
    for item in doc.get("stocks") or []:
        if isinstance(item, dict) and item.get("symbol"):
            sym = normalize_nasdaq_symbol(item["symbol"])
            if sym:
                raw_seg = str(item.get("segment") or "").strip()
                sym_seg[sym] = seg_short.get(raw_seg, raw_seg)
    return sym_seg, {}


def _sync_company_names_yaml(names_path: Path, picks_stocks: list[dict[str, Any]], old_names: dict[str, Any]) -> int:
    """将新版主池标的增量补入 company_names_zh.yaml，保证与 stock_picks.json 100% 对齐且不破坏原有注释。"""
    text = names_path.read_text(encoding="utf-8") if names_path.is_file() else "names:\n"
    lines = text.splitlines()
    added = 0
    to_append: list[str] = []

    for stock in picks_stocks:
        sym = str(stock.get("symbol") or "").strip().upper()
        zh = str(stock.get("name_zh") or "").strip()
        en = str(stock.get("_name_en") or stock.get("name") or sym).strip()
        entry = old_names.get(sym)
        if entry is None:
            safe_zh = zh.replace('"', '\\"')
            safe_en = en.replace('"', '\\"')
            to_append.extend([f'  "{sym}":', f'    zh: "{safe_zh}"', f'    en: "{safe_en}"'])
            added += 1
        elif not entry.en:
            safe_zh = (zh or entry.zh or "").replace('"', '\\"')
            safe_en = en.replace('"', '\\"')
            dict_pat = re.compile(rf'^\s*["\']?{re.escape(sym)}["\']?\s*:\s*$')
            flat_pat = re.compile(rf'^(\s*)["\']?{re.escape(sym)}["\']?\s*:\s*\S.*$')
            replaced = False
            for idx, ln in enumerate(lines):
                if dict_pat.match(ln):
                    j = idx + 1
                    has_en = False
                    while j < len(lines) and (lines[j].startswith("    ") or not lines[j].strip()):
                        if lines[j].strip().startswith("en:"):
                            lines[j] = f'    en: "{safe_en}"'
                            has_en = True
                            replaced = True
                            added += 1
                            break
                        j += 1
                    if not has_en:
                        lines.insert(idx + 1, f'    en: "{safe_en}"')
                        replaced = True
                        added += 1
                    break
                m_flat = flat_pat.match(ln)
                if m_flat:
                    indent = m_flat.group(1)
                    lines[idx : idx + 1] = [
                        f'{indent}"{sym}":',
                        f'{indent}  zh: "{safe_zh}"',
                        f'{indent}  en: "{safe_en}"',
                    ]
                    replaced = True
                    added += 1
                    break
            if not replaced:
                to_append.extend([f'  "{sym}":', f'    zh: "{safe_zh}"', f'    en: "{safe_en}"'])
                added += 1

    if to_append:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("# 模块 1.3.2 全市场无偏主池自动补齐")
        lines.extend(to_append)

    if added > 0:
        names_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return added


def _build_report_md(
    *,
    generated_at: str,
    as_of: str,
    universe_total: int,
    universe_eligible: int,
    old_audit: list[dict[str, Any]],
    new_picks: list[dict[str, Any]],
) -> str:
    kept = [r for r in old_audit if r["status"] == "留存"]
    dropped = [r for r in old_audit if r["status"] == "淘汰"]
    old_syms = {r["symbol"] for r in old_audit}
    new_entrants = [r for r in new_picks if r["symbol"] not in old_syms]

    lines = [
        "# 模块 1.3.2 全市场百亿高波重评与旧 65 只主池对照审计报告",
        "",
        f"- **生成时间**：{generated_at}",
        f"- **行情截止美东交易日**：{as_of}",
        f"- **L0 全美股百亿去噪底池**：{universe_total} 只（其中完全达标：{universe_eligible} 只）",
        f"- **旧主池重评结果（零豁免/零默认保留）**：原 {len(old_audit)} 只主表 → **留存入选 {len(kept)} 只**、**未入选/淘汰 {len(dropped)} 只**",
        f"- **新晋主池全市场百亿龙头**：{len(new_entrants)} 只（合计新版主池 {len(new_picks)} 只）",
        "",
        "## 一、评估硬标准（统一无偏）",
        "- 总市值 `>= $10B`（100 亿美元）；",
        "- `20日ADR% >= 3.0%`；",
        "- `近5日ADR% >= 1.5%`（剔除现金要约收购横盘死水股）；",
        "- 近 63 日日均成交额 `>= $50M`；",
        "- 全美股百亿统一流动性尺子 `>= 6 分` 且点差 `<= 2.5%`。",
        "",
        f"## 二、新晋全市场百亿高波龙头（{len(new_entrants)} 只）",
        "| 排名 | 代码 | 名称 | 板块 | 市值($B) | 20日ADR% | 5日ADR% | RS | 流动分 | 日均成交额($M) |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in new_entrants:
        mcap_b = f"{(r.get('mcap') or 0)/1e9:.1f}"
        adv_m = f"{(r.get('adv_usd') or 0)/1e6:.0f}"
        rs_txt = f"{r['rs']:.1f}" if r.get("rs") is not None else "--"
        lines.append(
            f"| {r.get('rank')} | {r['symbol']} | {r.get('name_zh') or r.get('name')} | {r.get('bucket')} | {mcap_b} | "
            f"{r.get('adr20') if r.get('adr20') is not None else '--'} | {r.get('adr5') if r.get('adr5') is not None else '--'} | {rs_txt} | {r.get('liq_score') if r.get('liq_score') is not None else '--'} | {adv_m} |"
        )

    lines.extend(
        [
            "",
            f"## 三、原 {len(old_audit)} 只主池逐只留存 / 淘汰对照表",
            "| 代码 | 原分组 | 市值($B) | 20日ADR% | 5日ADR% | 日均成交额($M) | 流动分 | 结果 | 原因 / 排名说明 |",
            "|---|---|---:|---:|---:|---:|---:|---|---|",
        ]
    )
    for r in old_audit:
        mcap_b = f"{(r['mcap']/1e9):.1f}" if r.get("mcap") else "--"
        adv_m = f"{(r['adv_usd']/1e6):.0f}" if r.get("adv_usd") else "--"
        lines.append(
            f"| {r['symbol']} | {r.get('old_bucket','')} | {mcap_b} | {r.get('adr20') if r.get('adr20') is not None else '--'} | "
            f"{r.get('adr5') if r.get('adr5') is not None else '--'} | {adv_m} | {r.get('liq_score') if r.get('liq_score') is not None else '--'} | "
            f"**{r['status']}** | {r['note']} |"
        )
    return "\n".join(lines) + "\n"


def run_build(args: argparse.Namespace) -> dict[str, Any]:
    now_et = dt.datetime.now(ET)
    as_of = last_us_equity_session(now_et)
    day_str = as_of.isoformat()
    cache_dir = Path(args.cache_dir) if args.cache_dir else (REPO_ROOT / "restart" / "screening" / "picks" / "cache" / f"v8_bars_{now_et.date().isoformat()}")
    cache_dir.mkdir(parents=True, exist_ok=True)

    print(f"[L0] 拉取官方股票目录与 Nasdaq Screener (as_of={day_str})...")
    symdir = fetch_symbol_directory(cache_dir, refresh=args.refresh)
    screener_rows = fetch_nasdaq_screener(cache_dir, refresh=args.refresh)

    old_picks_path = Path(args.picks_path)
    try:
        import subprocess
        git_show = subprocess.run(
            ["git", "show", f"{args.baseline_ref}:restart/engine/config/stock_picks.json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        if git_show.returncode == 0 and git_show.stdout.strip():
            old_picks_doc = json.loads(git_show.stdout)
        else:
            old_picks_doc = json.loads(old_picks_path.read_text(encoding="utf-8")) if old_picks_path.is_file() else {}
    except Exception:
        old_picks_doc = json.loads(old_picks_path.read_text(encoding="utf-8")) if old_picks_path.is_file() else {}
    old_by_sym: dict[str, dict[str, Any]] = {}
    for item in old_picks_doc.get("stocks") or []:
        if isinstance(item, dict) and item.get("symbol"):
            ns = normalize_nasdaq_symbol(item["symbol"])
            if ns:
                old_by_sym[ns] = item

    verified_profiles = json.loads(DEFAULT_VERIFIED_PROFILES.read_text(encoding="utf-8")) if DEFAULT_VERIFIED_PROFILES.is_file() else {}
    names_table = load_company_names(DEFAULT_NAMES_PATH)
    ai_segments, _ = _load_ai_segments(DEFAULT_AI_UNIVERSE)

    # 汇总 Nasdaq Screener 候选并去噪
    candidates_raw: list[dict[str, Any]] = []
    screener_by_sym: dict[str, dict[str, Any]] = {}
    excluded_count = 0
    for row in screener_rows:
        raw_sym = str(row.get("symbol") or "").strip().upper()
        norm_sym = normalize_nasdaq_symbol(raw_sym)
        if not norm_sym:
            excluded_count += 1
            continue
        sdir = symdir.get(norm_sym) or {}
        name_raw = str(row.get("name") or sdir.get("sec_name") or norm_sym).strip()
        if is_excluded_security(raw_sym, name_raw, is_etf=bool(sdir.get("is_etf")), is_test=bool(sdir.get("is_test"))):
            excluded_count += 1
            continue
        mcap = _parse_float(row.get("marketCap"))
        last = _parse_float(row.get("lastsale"))
        vol = _parse_float(row.get("volume"))
        pct = _parse_float(row.get("pctchange"))
        dollar_vol = (last * vol) if (last and vol and last > 0 and vol > 0) else 0.0
        rec = {
            "symbol": norm_sym,
            "name_raw": name_raw,
            "name": _clean_en_name(name_raw, norm_sym),
            "mcap": mcap,
            "last_screener": last,
            "pct_screener": pct,
            "dollar_volume": dollar_vol,
            "sector_raw": str(row.get("sector") or "").strip(),
            "industry": str(row.get("industry") or "").strip(),
            "country": str(row.get("country") or "").strip(),
            "exchange": str(sdir.get("exchange") or ""),
            "is_adr": ("depositary" in name_raw.lower() or " ads" in name_raw.lower() or "adr" in name_raw.lower()),
        }
        screener_by_sym[norm_sym] = rec
        # >= 9.5B 预留缓冲抓日线，最终严格校验 >= 10B；同时保证旧主池标的拉取日线用于审计对照
        if (mcap is not None and mcap >= 9_500_000_000.0) or norm_sym in old_by_sym:
            candidates_raw.append(rec)

    deduped = dedupe_dual_class(candidates_raw)
    # 保证因双层映射被排除但属于旧池的符号仍能出审计原因（仅审计，不进 universe）
    deduped_syms = {r["symbol"] for r in deduped}
    audit_extra: list[dict[str, Any]] = [
        screener_by_sym[s]
        for s in old_by_sym
        if s not in deduped_syms and s in screener_by_sym
    ]
    # 兜底：旧池中极个别完全不在 Nasdaq Screener 的（如有）
    for s in old_by_sym:
        if s not in deduped_syms and s not in screener_by_sym:
            old = old_by_sym[s]
            audit_extra.append(
                {
                    "symbol": s,
                    "name": str(old.get("name") or s),
                    "mcap": None,
                    "last_screener": None,
                    "sector_raw": str(old.get("sector") or ""),
                    "industry": str(old.get("industry") or ""),
                    "country": str(old.get("country") or ""),
                    "exchange": str(old.get("exchange") or ""),
                    "is_adr": bool(old.get("is_adr")),
                }
            )

    fetch_targets = list(deduped) + audit_extra
    print(f"[L0] 去噪双层去重后待拉日K {len(deduped)} 只（含审计对照共 {len(fetch_targets)} 只），并发={args.workers}...")

    bars_by_sym: dict[str, list[dict[str, Any]]] = {}

    def _job(pair: tuple[int, str]) -> tuple[str, list[dict[str, Any]]]:
        i, sym = pair
        return sym, fetch_yahoo_bars(sym, cache_dir, refresh=args.refresh_bars, idx=i)

    done_cnt = 0
    ok_cnt = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(args.workers))) as ex:
        for sym, bars in ex.map(_job, list(enumerate(r["symbol"] for r in fetch_targets))):
            bars_by_sym[sym] = bars
            done_cnt += 1
            if bars:
                ok_cnt += 1
            if done_cnt % 100 == 0 or done_cnt == len(fetch_targets):
                print(f"[L0] 日K进度 {done_cnt}/{len(fetch_targets)} (有效={ok_cnt})", flush=True)

    # 计算指标（严格筛选 mcap >= 10B 进入 L0 底池；旧池不足 10B 者仅入审计清单）
    universe_pre: list[dict[str, Any]] = []
    audit_only_rows: dict[str, dict[str, Any]] = {}

    for rec in fetch_targets:
        sym = rec["symbol"]
        old = old_by_sym.get(sym) or {}
        bm = compute_universe_bar_metrics(
            bars_by_sym.get(sym) or [],
            as_of=as_of,
            ref_price=rec.get("last_screener"),
            existing_spread_pct=old.get("spread_pct"),
            existing_spread_source=str(old.get("spread_source") or ""),
        )
        mcap = rec.get("mcap")
        sec_zh, bucket, ai_seg = map_sector_and_bucket(rec, ai_segments=ai_segments)
        name_entry = names_table.get(sym)
        prof = verified_profiles.get(sym) or {}
        zh_name = str(old.get("name_zh") or prof.get("name_zh") or (name_entry.zh if name_entry else "") or "").strip()

        enriched = {
            **rec,
            **bm,
            "mcap": mcap,
            "sector": sec_zh,
            "sector_zh": sec_zh,
            "bucket": bucket,
            "ai_segment": ai_seg,
            "name_zh": zh_name,
        }
        if sym in deduped_syms and mcap is not None and mcap >= 10_000_000_000.0:
            universe_pre.append(enriched)
        else:
            audit_only_rows[sym] = enriched

    scored_universe = score_universe_liquidity(universe_pre)
    for row in scored_universe:
        ok, reasons = evaluate_high_vol_eligibility(row)
        row["eligible"] = ok
        row["reject_reasons"] = reasons

    # 将选拔后的排序与保留字段写入 universe_largecap_hv.json
    scored_universe.sort(key=lambda r: (1 if r.get("eligible") else 0, float(r.get("adr20") or 0.0), float(r.get("mcap") or 0.0)), reverse=True)

    universe_rows_out: list[dict[str, Any]] = []
    for row in scored_universe:
        universe_rows_out.append(
            {
                "symbol": row["symbol"],
                "name": row["name"],
                "name_zh": row.get("name_zh") or "",
                "sector": row["sector"],
                "sector_raw": row.get("sector_raw") or "",
                "industry": row.get("industry") or "",
                "bucket": row["bucket"],
                "exchange": row.get("exchange") or "",
                "country": row.get("country") or "",
                "is_adr": bool(row.get("is_adr")),
                "mcap": row.get("mcap"),
                "last": row.get("last"),
                "pct": row.get("pct_screener"),
                "r5": row.get("r5"),
                "ytd": row.get("ytd"),
                "adr20": row.get("adr20"),
                "adr5": row.get("adr5"),
                "atr20": row.get("atr20"),
                "rs": row.get("rs"),
                "rvol": row.get("rvol"),
                "adv_usd": row.get("adv_usd"),
                "avg_volume": row.get("avg_volume"),
                "spread_pct": row.get("spread_pct"),
                "spread_source": row.get("spread_source") or "",
                "liq_score": row.get("liq_score"),
                "eligible": bool(row.get("eligible")),
                "reject_reasons": list(row.get("reject_reasons") or []),
                "n_days": row.get("n_days") or 0,
            }
        )

    universe_payload = {
        "title": "全市场百亿高波底池",
        "generated_at": now_et.isoformat(timespec="seconds"),
        "data_as_of": day_str,
        "source": "Nasdaq Screener API + nasdaqtrader.com + Yahoo Finance v8",
        "stats": {
            "screener_raw": len(screener_rows),
            "excluded_non_common": excluded_count,
            "mcap_10b_count": len(universe_rows_out),
            "eligible_high_vol_count": sum(1 for r in universe_rows_out if r["eligible"]),
        },
        "rows": universe_rows_out,
    }
    u_out = Path(args.universe_out)
    atomic_write_json(u_out, universe_payload)
    print(f"[L0] 已写入 {u_out}: 百亿底池={len(universe_rows_out)} 只, 完全达标高波={universe_payload['stats']['eligible_high_vol_count']} 只")

    if args.rebuild_picks:
        chosen = select_unbiased_master_picks(scored_universe, target_n=int(args.target_picks))
        chosen_syms = {r["symbol"] for r in chosen}

        new_stocks: list[dict[str, Any]] = []
        for row in chosen:
            sym = row["symbol"]
            old = old_by_sym.get(sym) or {}
            prof = verified_profiles.get(sym) or {}
            entry = names_table.get(sym)

            zh_name = str(
                (entry.zh if entry is not None else None)
                if (entry is not None and entry.zh is not None)
                else (old.get("name_zh") or prof.get("name_zh") or "")
            ).strip()
            # 优先沿用 company_names_zh.yaml 中已存在的 en 保证 test_issue37 一致；其次旧池/档案/Nasdaq 清洗英文名
            base_en = (
                (entry.en if entry and entry.en else "")
                or str(prof.get("name") or "").strip()
                or row["name"]
            )
            # 去掉已有中文括注避免重复
            base_en = re.sub(r"[（(][^（）()]*[\u4e00-\u9fff][^（）()]*[）)]\s*$", "", base_en).strip() or row["name"]
            full_name = f"{base_en}（{zh_name}）" if zh_name else base_en
            if entry and entry.en and entry.en not in full_name:
                base_en = entry.en
                full_name = entry.en if zh_name and zh_name in entry.en else (f"{entry.en}（{zh_name}）" if zh_name else entry.en)

            hq = str(old.get("headquarters") or prof.get("headquarters") or row.get("country") or "").strip()
            hq_zh = str(old.get("headquarters_zh") or prof.get("headquarters_zh") or "").strip()
            ceo = str(old.get("ceo") or prof.get("ceo") or "").strip()
            ceo_zh = str(old.get("ceo_zh") or prof.get("ceo_zh") or "").strip()
            sources = list(old.get("sources") or prof.get("verify_sources") or [])
            if not sources:
                sources = [f"https://finance.yahoo.com/quote/{to_yahoo_symbol(sym)}"]

            mcap_yi = (row["mcap"] / 1e8) if row.get("mcap") else 0.0
            adv_yi = (row["adv_usd"] / 1e8) if row.get("adv_usd") else 0.0
            reason = (
                f"全市场百亿高波无偏精选（第{row['rank']}名）：市值 ${mcap_yi:.0f}亿，"
                f"20日ADR {row.get('adr20')}% / 5日ADR {row.get('adr5')}%，"
                f"RS {row.get('rs') or '--'}，流动性 {row.get('liq_score')} 分（日均成交 ${adv_yi:.1f}亿）"
            )
            new_stocks.append(
                {
                    "rank": row["rank"],
                    "symbol": sym,
                    "name": full_name,
                    "_name_en": base_en,
                    "name_zh": zh_name or None,
                    "headquarters": hq,
                    "headquarters_zh": hq_zh,
                    "ceo": ceo,
                    "ceo_zh": ceo_zh,
                    "sector": row["sector"],
                    "industry": f"{row['sector']} / {row['industry']}" if row.get("industry") else row["sector"],
                    "bucket": row["bucket"],
                    "ai_segment": row.get("ai_segment") or "",
                    "must_include": False,
                    "exchange": row.get("exchange") or str(old.get("exchange") or "纳斯达克"),
                    "is_adr": bool(row.get("is_adr")),
                    "country": row.get("country") or str(old.get("country") or ""),
                    "liquidity_score": int(row["liq_score"]),
                    "adv_usd": float(row["adv_usd"]),
                    "avg_volume": float(row["avg_volume"]),
                    "spread_pct": float(row["spread_pct"]),
                    "spread_source": str(row.get("spread_source") or "Corwin-Schultz 63日估算"),
                    "n_days": int(row.get("n_days") or 0),
                    "reason": reason,
                    "sources": sources,
                }
            )

        added_names = _sync_company_names_yaml(DEFAULT_NAMES_PATH, new_stocks, names_table)
        # 清理内部辅助键 _name_en
        for s in new_stocks:
            s.pop("_name_en", None)

        # 构建旧 65 只逐只留存/淘汰审计
        scored_by_sym = {r["symbol"]: r for r in scored_universe}
        old_audit: list[dict[str, Any]] = []
        for sym, old_item in old_by_sym.items():
            cur = scored_by_sym.get(sym) or audit_only_rows.get(sym) or {}
            if sym in chosen_syms and sym in scored_by_sym:
                rk = next((s["rank"] for s in new_stocks if s["symbol"] == sym), None)
                status = "留存"
                note = f"全面达标（新版主池第 {rk} 名）"
            else:
                status = "淘汰"
                reasons = list(cur.get("reject_reasons") or [])
                if not reasons and cur:
                    _, reasons = evaluate_high_vol_eligibility(cur)
                if not reasons:
                    reasons = ["未进入全市场 Top " + str(int(args.target_picks)) + " 高波综合排序"]
                note = "；".join(reasons)
            old_audit.append(
                {
                    "symbol": sym,
                    "old_bucket": str(old_item.get("bucket") or ""),
                    "mcap": cur.get("mcap"),
                    "adr20": cur.get("adr20"),
                    "adr5": cur.get("adr5"),
                    "adv_usd": cur.get("adv_usd"),
                    "liq_score": cur.get("liq_score"),
                    "status": status,
                    "note": note,
                }
            )

        ibkr_kept = sum(1 for s in new_stocks if str(s.get("spread_source") or "").startswith("IBKR"))
        picks_payload = {
            "title": "选股",
            "generated_at": now_et.isoformat(timespec="seconds"),
            "data_as_of": day_str,
            "spread_status": f"留存主池标的保留 {day_str} IBKR 盘中实时报价（{ibkr_kept}/{len(new_stocks)} 只），新晋全市场标的为 Corwin-Schultz 估算（待开盘采真点差）",
            "universe": (
                f"ADR-0014 全市场百亿高波无偏重构（{day_str}）：彻底打散旧主池默认保留权，"
                f"基于 Nasdaq Screener + nasdaqtrader.com 全美股 {len(universe_rows_out)} 只百亿普通股与 ADR（排除 ETF/优先股/权证/双层副股），"
                f"统一按 市值>=$10B + 20日ADR%>=3.0% + 5日ADR%>=1.5% + 日均成交额>=$50M + 流动性>=6 无偏筛选出 Top {len(new_stocks)} 只；"
                "保留顶层只读峰哥关注（NOK）与独立人工自选（watchlist_panel.json）。"
            ),
            "method_summary": [
                f"L0 全美股百亿底池共 {len(universe_rows_out)} 只，其中完全满足大盘高波硬标准共 {universe_payload['stats']['eligible_high_vol_count']} 只；新版常驻主池无偏精选 Top {len(new_stocks)} 只。",
                "彻底取消旧主池默认保留权：所有历史标的与全市场新发现标的同台竞争、统一量化打分，低波或并购横盘死水股一律淘汰。",
                "流动性分（1–10）：以全美股百亿有效池为统一尺子，按日均成交额 60% + 点差 30% + 成交股数 10% 十分位换算。",
            ],
            "provisional": [
                "全市场新晋标的当前使用 Corwin-Schultz 63 日高低价点差估算，下个美股交易日开盘后可按需刷新 IBKR 盘中实测点差。",
            ],
            "notes": [
                f"数据截止 {day_str}。全市场底池快照落盘于 restart/engine/config/universe_largecap_hv.json，不自动注入 IBKR 历史 K 线队列。",
                f"本次重构对照审计明细见 restart/screening/picks/output/pool_reeval_report.md（旧主池留存 {sum(1 for a in old_audit if a['status']=='留存')} 只、淘汰 {sum(1 for a in old_audit if a['status']=='淘汰')} 只）。",
            ],
            "stocks": new_stocks,
            "watchlist": list(old_picks_doc.get("watchlist") or []),
        }
        atomic_write_json(old_picks_path, picks_payload)

        report_md = _build_report_md(
            generated_at=now_et.isoformat(timespec="seconds"),
            as_of=day_str,
            universe_total=len(universe_rows_out),
            universe_eligible=universe_payload["stats"]["eligible_high_vol_count"],
            old_audit=old_audit,
            new_picks=chosen,
        )
        r_out = Path(args.report_out)
        r_out.parent.mkdir(parents=True, exist_ok=True)
        r_out.write_text(report_md, encoding="utf-8")
        print(
            f"[Rebuild] 已重构 {old_picks_path}: 主池={len(new_stocks)} 只, "
            f"留存={sum(1 for a in old_audit if a['status']=='留存')} 只, "
            f"淘汰={sum(1 for a in old_audit if a['status']=='淘汰')} 只, "
            f"补齐译名={added_names} 条, 报告={r_out}"
        )

    return universe_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建全美股百亿高波底池并可选无偏重构 stock_picks.json")
    parser.add_argument("--universe-out", default=str(DEFAULT_UNIVERSE_OUT))
    parser.add_argument("--picks-path", default=str(DEFAULT_PICKS_PATH))
    parser.add_argument("--report-out", default=str(DEFAULT_REPORT_OUT))
    parser.add_argument("--cache-dir", default="")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--target-picks", type=int, default=45)
    parser.add_argument("--rebuild-picks", action="store_true")
    parser.add_argument("--baseline-ref", default="origin/main", help="审计对比基准 Git ref（默认 origin/main）")
    parser.add_argument("--refresh", action="store_true", help="强制重拉 Nasdaq 目录与 Screener")
    parser.add_argument("--refresh-bars", action="store_true", help="强制重拉 Yahoo v8 日 K")
    args = parser.parse_args(argv)
    run_build(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
