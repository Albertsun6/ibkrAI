"""SEC EDGAR 半自动投研档案（stock_dossiers.json）拉取与无损合并工具。

遵循合天事实诚信红线：
- 仅从 SEC 官方 JSON API（company_tickers / submissions / companyfacts）提取经审计或已申报的客观数字；
- 缺数一律返回 None（JSON null），严禁编造或推测；
- 严格校验并拦截买卖指令与目标价等禁用词；
- 与既有 stock_dossiers.json 非破坏式合并，保护人工核实的拆股、业务拆解与多空客观事实。
"""

from __future__ import annotations

import gzip
import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_write_json

DEFAULT_USER_AGENT = "HetianIBKRAIResearch/1.0 (research@hetian.local)"
FORBIDDEN_ADVICE_WORDS = ("建议买入", "建议卖出", "立即买入", "立即卖出", "目标价")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

REVENUE_TAGS = (
    "RevenuesNetOfInterestExpense",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
GROSS_PROFIT_TAGS = ("GrossProfit",)
OP_INCOME_TAGS = ("OperatingIncomeLoss",)
NET_INCOME_TAGS = ("NetIncomeLoss", "ProfitLoss")
EPS_DILUTED_TAGS = ("EarningsPerShareDiluted",)
OCF_TAGS = ("NetCashProvidedByUsedInOperatingActivities",)
CAPEX_TAGS = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
)

IFRS_REVENUE_TAGS = (
    "RevenueFromContractsWithCustomers",
    "Revenue",
)
IFRS_GROSS_PROFIT_TAGS = ("GrossProfit",)
IFRS_OP_INCOME_TAGS = ("ProfitLossFromOperatingActivities",)
IFRS_NET_INCOME_TAGS = ("ProfitLossAttributableToOwnersOfParent", "ProfitLoss")
IFRS_EPS_DILUTED_TAGS = ("DilutedEarningsLossPerShare",)
IFRS_OCF_TAGS = ("CashFlowsFromUsedInOperatingActivities",)
IFRS_CAPEX_TAGS = ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",)

PRIMARY_FILING_FORMS = (
    "10-K",
    "10-K/A",
    "10-Q",
    "10-Q/A",
    "20-F",
    "20-F/A",
    "40-F",
    "40-F/A",
    "424B4",
    "S-1",
    "S-1/A",
    "F-1",
    "F-1/A",
)
FALLBACK_FILING_FORMS = ("6-K", "6-K/A")
VALID_FORMS = PRIMARY_FILING_FORMS + FALLBACK_FILING_FORMS

_RATE_LOCK = threading.Lock()
_LAST_REQ_TS = 0.0


class SecNotFoundError(RuntimeError):
    """SEC EDGAR 返回 HTTP 404（例如仅招股书尚无 XBRL companyfacts）。"""


def _throttle_sec_request(min_interval_sec: float) -> None:
    """进程级全局限速：确保任意两次实际 SEC HTTP 请求（含并发与重试）间隔 >= min_interval_sec。"""
    global _LAST_REQ_TS
    if min_interval_sec <= 0:
        return
    with _RATE_LOCK:
        now = time.monotonic()
        wait = _LAST_REQ_TS + min_interval_sec - now
        if wait > 0:
            time.sleep(wait)
            now = time.monotonic()
        _LAST_REQ_TS = now


def validate_dossier_integrity(payload: Any) -> None:
    """校验投研档案不含任何买卖建议或目标价禁词。"""
    body = json.dumps(payload, ensure_ascii=False)
    for word in FORBIDDEN_ADVICE_WORDS:
        if word in body:
            raise ValueError(f"投研档案包含禁止词：{word}")


def fetch_sec_json(
    url: str,
    *,
    user_agent: str | None = None,
    timeout: float = 20.0,
    retries: int = 2,
    pause_sec: float = 0.2,
    min_interval_sec: float = 0.21,
) -> dict[str, Any]:
    """按 SEC 速率礼仪与自定义 User-Agent 拉取官方 JSON（支持 gzip 与内层限速）。"""
    ua = (user_agent or os.environ.get("SEC_EDGAR_USER_AGENT") or DEFAULT_USER_AGENT).strip()
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        _throttle_sec_request(min_interval_sec)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": ua,
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_bytes = resp.read()
                encoding = ""
                if getattr(resp, "headers", None) is not None:
                    encoding = str(resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding:
                    raw_bytes = gzip.decompress(raw_bytes)
                return json.loads(raw_bytes.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise SecNotFoundError(f"SEC EDGAR 资源不存在 (404): {url}") from exc
            last_err = exc
            if attempt + 1 < retries and pause_sec > 0:
                time.sleep(max(0.5, pause_sec * (attempt + 2)))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            last_err = exc
            if attempt + 1 < retries and pause_sec > 0:
                time.sleep(max(0.5, pause_sec * (attempt + 2)))
    raise RuntimeError(f"SEC EDGAR 请求失败 ({url}): {last_err}")


def fetch_ticker_map(
    *,
    user_agent: str | None = None,
    min_interval_sec: float = 0.21,
) -> dict[str, dict[str, str]]:
    """拉取 SEC Ticker -> {cik, title} 映射表。"""
    raw = fetch_sec_json(TICKERS_URL, user_agent=user_agent, min_interval_sec=min_interval_sec)
    out: dict[str, dict[str, str]] = {}
    for item in raw.values():
        if not isinstance(item, dict):
            continue
        sym = str(item.get("ticker") or "").strip().upper()
        cik_raw = item.get("cik_str")
        if not sym or cik_raw is None:
            continue
        out[sym] = {
            "cik": f"{int(cik_raw):010d}",
            "title": str(item.get("title") or "").strip(),
        }
    return out


def resolve_ticker_meta(symbol: str, ticker_map: dict[str, dict[str, str]]) -> dict[str, str] | None:
    """按精确代码及 `.` / `-` 互转兜底查找 SEC CIK 元数据（不改变落盘代码）。"""
    sym = symbol.strip().upper()
    if not sym:
        return None
    for cand in (sym, sym.replace(".", "-"), sym.replace("-", ".")):
        meta = ticker_map.get(cand)
        if meta:
            return meta
    return None


def _parse_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _duration_kind(start: date, end: date) -> str | None:
    days = (end - start).days
    if 75 <= days <= 110:
        return "Q"
    if 165 <= days <= 205:
        return "6M"
    if 255 <= days <= 295:
        return "9M"
    if 345 <= days <= 385:
        return "FY"
    return None


def _collect_metric_rows(
    taxonomy_node: dict[str, Any],
    tags: tuple[str, ...],
    unit_key: str | tuple[str, ...],
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """按 (start, end, kind) 聚合某财务科目的最新申报值（早优先级 tag 优先）。"""
    unit_keys = (unit_key,) if isinstance(unit_key, str) else unit_key
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    for priority, tag in enumerate(tags):
        node = taxonomy_node.get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units")
        if not isinstance(units, dict):
            continue
        items: list[Any] = []
        for uk in unit_keys:
            cand_items = units.get(uk)
            if isinstance(cand_items, list) and cand_items:
                items = cand_items
                break
        if not items:
            continue
        for entry in items:
            if not isinstance(entry, dict):
                continue
            form = str(entry.get("form") or "").strip().upper()
            if form not in VALID_FORMS:
                continue
            s_dt = _parse_date(entry.get("start"))
            e_dt = _parse_date(entry.get("end"))
            if s_dt is None or e_dt is None:
                continue
            kind = _duration_kind(s_dt, e_dt)
            if kind is None:
                continue
            val = entry.get("val")
            if val is None or isinstance(val, bool):
                continue
            try:
                num_val = float(val)
            except (TypeError, ValueError):
                continue
            filed = str(entry.get("filed") or "")
            key = (s_dt.isoformat(), e_dt.isoformat(), kind)
            prev = rows.get(key)
            if prev is None or (priority < prev["priority"]) or (
                priority == prev["priority"] and filed >= prev["filed"]
            ):
                rows[key] = {
                    "val": num_val,
                    "filed": filed,
                    "form": form,
                    "fp": str(entry.get("fp") or "").strip().upper(),
                    "fy": entry.get("fy"),
                    "start": s_dt.isoformat(),
                    "end": e_dt.isoformat(),
                    "kind": kind,
                    "priority": priority,
                }
    return rows


def extract_last_filing(submissions: dict[str, Any], cik: str) -> dict[str, Any]:
    """从 SEC submissions JSON 提取最近一份核心定期/招股申报元数据（优先主表单，无主表单再兜底 6-K）。"""
    rec = (submissions.get("filings") or {}).get("recent") or {}
    forms = rec.get("form") or []
    filed_dates = rec.get("filingDate") or []
    report_dates = rec.get("reportDate") or []
    accessions = rec.get("accessionNumber") or []

    def _build_entry(idx: int, f_up: str) -> dict[str, Any]:
        fdate = filed_dates[idx] if idx < len(filed_dates) else ""
        rdate = report_dates[idx] if idx < len(report_dates) else ""
        accn = str(accessions[idx]).strip() if idx < len(accessions) and accessions[idx] else None
        out: dict[str, Any] = {
            "form": f_up,
            "period_end": str(rdate or "")[:10] or None,
            "filed": str(fdate or "")[:10] or None,
            "url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
            "note_zh": f"SEC EDGAR 最近申报 {f_up}（报告期末 {str(rdate or '')[:10] or '未知'}，申报日 {str(fdate or '')[:10] or '未知'}）",
        }
        if accn:
            out["accession"] = accn
        return out

    fallback_hit: tuple[int, str] | None = None
    for idx, form in enumerate(forms):
        f_up = str(form or "").strip().upper()
        if f_up in PRIMARY_FILING_FORMS:
            return _build_entry(idx, f_up)
        if fallback_hit is None and f_up in FALLBACK_FILING_FORMS:
            fallback_hit = (idx, f_up)

    if fallback_hit is not None:
        return _build_entry(fallback_hit[0], fallback_hit[1])

    return {
        "form": None,
        "period_end": None,
        "filed": None,
        "url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
        "note_zh": "SEC EDGAR 暂未检索到 10-K/10-Q/20-F/S-1/F-1 申报记录",
    }


def _period_label(row: dict[str, Any]) -> str:
    end_dt = _parse_date(row["end"])
    end_yr = end_dt.year if end_dt else None
    fy_raw = row.get("fy")
    fy_yr = int(fy_raw) if isinstance(fy_raw, int) and 1990 <= fy_raw <= 2100 else None
    kind = row["kind"]
    fp = row.get("fp") or ""

    if kind == "FY":
        # 年报比较期行在 SEC XBRL 中会携带当年年报的 fy，直接由期末日回推 15 天防 52/53 周跨年及比较期撞车
        true_fy = (end_dt - timedelta(days=15)).year if end_dt is not None else fy_yr
        return f"FY{true_fy or ''} 全年"

    eff_fy = fy_yr
    if end_dt is not None and eff_fy is not None:
        filed_dt = _parse_date(row.get("filed"))
        if filed_dt is not None and (filed_dt - end_dt).days >= 200 and eff_fy > end_dt.year:
            shift = max(1, round((filed_dt - end_dt).days / 365.0))
            eff_fy = max(end_dt.year, eff_fy - shift)
        if eff_fy < end_dt.year or eff_fy > end_dt.year + 1:
            eff_fy = end_dt.year

    yr_display = eff_fy or end_yr or ""
    if kind == "Q" and fp in ("Q1", "Q2", "Q3", "Q4"):
        if eff_fy and end_yr and eff_fy != end_yr:
            return f"FY{eff_fy} {fp}"
        return f"{yr_display} {fp}"
    if kind == "9M":
        return f"{yr_display} 前三季"
    if kind == "6M":
        return f"{yr_display} 上半年"
    return f"{yr_display} {kind}"


def detect_non_usd_revenue_currencies(companyfacts: dict[str, Any]) -> list[str]:
    """当公司无美元营收 XBRL 时，检查是否确有非美元原生货币营收记录（如 EUR/TWD）。"""
    facts = companyfacts.get("facts") or {}
    found: set[str] = set()
    for tax_name, rev_tags in (("us-gaap", REVENUE_TAGS), ("ifrs-full", IFRS_REVENUE_TAGS)):
        tax_node = facts.get(tax_name)
        if not isinstance(tax_node, dict):
            continue
        for tag in rev_tags:
            node = tax_node.get(tag)
            if not isinstance(node, dict):
                continue
            units = node.get("units")
            if not isinstance(units, dict):
                continue
            for unit_code, items in units.items():
                u_str = str(unit_code or "").strip().upper()
                if not u_str or u_str == "USD" or "/" in u_str or not isinstance(items, list):
                    continue
                for entry in items:
                    if not isinstance(entry, dict):
                        continue
                    form = str(entry.get("form") or "").strip().upper()
                    if form not in VALID_FORMS:
                        continue
                    s_dt = _parse_date(entry.get("start"))
                    e_dt = _parse_date(entry.get("end"))
                    if s_dt and e_dt and _duration_kind(s_dt, e_dt) is not None and entry.get("val") is not None:
                        found.add(u_str)
                        break
    return sorted(found)


def _select_company_taxonomy(
    companyfacts: dict[str, Any],
) -> tuple[str, dict[str, Any], dict[str, tuple[str, ...]], dict[tuple[str, str, str], dict[str, Any]]] | None:
    """按公司整体择一会计准则（us-gaap 或 ifrs-full），严禁同一公司跨准则混拼指标。"""
    facts = companyfacts.get("facts") or {}
    specs: list[tuple[str, dict[str, Any], dict[str, tuple[str, ...]]]] = [
        (
            "US-GAAP",
            facts.get("us-gaap") if isinstance(facts.get("us-gaap"), dict) else {},
            {
                "rev": REVENUE_TAGS,
                "gp": GROSS_PROFIT_TAGS,
                "op": OP_INCOME_TAGS,
                "ni": NET_INCOME_TAGS,
                "eps": EPS_DILUTED_TAGS,
                "ocf": OCF_TAGS,
                "capex": CAPEX_TAGS,
            },
        ),
        (
            "IFRS",
            facts.get("ifrs-full") if isinstance(facts.get("ifrs-full"), dict) else {},
            {
                "rev": IFRS_REVENUE_TAGS,
                "gp": IFRS_GROSS_PROFIT_TAGS,
                "op": IFRS_OP_INCOME_TAGS,
                "ni": IFRS_NET_INCOME_TAGS,
                "eps": IFRS_EPS_DILUTED_TAGS,
                "ocf": IFRS_OCF_TAGS,
                "capex": IFRS_CAPEX_TAGS,
            },
        ),
    ]
    best: tuple[str, str, dict[str, Any], dict[str, tuple[str, ...]], dict[tuple[str, str, str], dict[str, Any]]] | None = None
    for std_name, tax_node, tag_spec in specs:
        if not tax_node:
            continue
        rev_map = _collect_metric_rows(tax_node, tag_spec["rev"], "USD")
        if not rev_map:
            continue
        latest_end = max(r["end"] for r in rev_map.values())
        if best is None or latest_end > best[0]:
            best = (latest_end, std_name, tax_node, tag_spec, rev_map)
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


def _round_int_or_none(val: float | None) -> int | None:
    if val is None:
        return None
    return int(round(val))


def extract_periods_from_companyfacts(
    companyfacts: dict[str, Any],
    *,
    max_quarters: int = 2,
    max_years: int = 2,
) -> tuple[list[dict[str, Any]], int | None, str]:
    """从 SEC XBRL companyfacts 提取最近季度/中期与年度财报期及年化营收（严格美元口径）。"""
    chosen = _select_company_taxonomy(companyfacts)
    if chosen is None:
        return [], None, ""
    std_name, tax_node, tag_spec, rev_map = chosen
    gp_map = _collect_metric_rows(tax_node, tag_spec["gp"], "USD")
    op_map = _collect_metric_rows(tax_node, tag_spec["op"], "USD")
    ni_map = _collect_metric_rows(tax_node, tag_spec["ni"], "USD")
    eps_map = _collect_metric_rows(tax_node, tag_spec["eps"], ("USD/shares", "USD / shares"))
    ocf_map = _collect_metric_rows(tax_node, tag_spec["ocf"], "USD")
    capex_map = _collect_metric_rows(tax_node, tag_spec["capex"], "USD")

    # 对每个 (end, kind) 仅保留最新一份营收记录
    by_end_kind: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rev_map.values():
        ek = (row["end"], row["kind"])
        prev = by_end_kind.get(ek)
        if prev is None or row["filed"] >= prev["filed"]:
            by_end_kind[ek] = row

    def _find_yoy_rev(target: dict[str, Any]) -> float | None:
        t_end = _parse_date(target["end"])
        if t_end is None:
            return None
        best: tuple[int, float] | None = None
        for cand in by_end_kind.values():
            if cand["kind"] != target["kind"]:
                continue
            c_end = _parse_date(cand["end"])
            if c_end is None:
                continue
            diff = abs((t_end - c_end).days - 365)
            if diff <= 16 and cand["val"] > 0:
                if best is None or diff < best[0]:
                    best = (diff, cand["val"])
        return best[1] if best is not None else None

    std_suffix = " · IFRS" if std_name == "IFRS" else ""

    def _build_period(row: dict[str, Any]) -> dict[str, Any]:
        key = (row["start"], row["end"], row["kind"])
        rev = row["val"]
        prev_rev = _find_yoy_rev(row)
        yoy = round((rev / prev_rev - 1.0) * 100.0, 1) if prev_rev and prev_rev > 0 else None
        gp = gp_map.get(key, {}).get("val")
        gm = round((gp / rev) * 100.0, 1) if gp is not None and rev > 0 else None
        op = op_map.get(key, {}).get("val")
        ni = ni_map.get(key, {}).get("val")
        eps = eps_map.get(key, {}).get("val")
        ocf = ocf_map.get(key, {}).get("val")
        capex = capex_map.get(key, {}).get("val")
        fcf = (ocf - abs(capex)) if (ocf is not None and capex is not None) else None
        return {
            "period": _period_label(row),
            "period_end": row["end"],
            "form": row["form"],
            "revenue_usd": _round_int_or_none(rev),
            "revenue_yoy_pct": yoy,
            "revenue_qoq_pct": None,
            "gross_margin_pct": gm,
            "operating_income_usd": _round_int_or_none(op),
            "net_income_usd": _round_int_or_none(ni),
            "fcf_usd": _round_int_or_none(fcf),
            "eps_diluted": round(eps, 2) if eps is not None else None,
            "quality_note_zh": f"SEC {row['form']}{std_suffix}（{row['start']} 至 {row['end']}，申报日 {row['filed'] or '未知'}）",
        }

    fy_rows = sorted(
        (r for r in by_end_kind.values() if r["kind"] == "FY"),
        key=lambda r: r["end"],
        reverse=True,
    )
    q_rows = sorted(
        (r for r in by_end_kind.values() if r["kind"] == "Q"),
        key=lambda r: r["end"],
        reverse=True,
    )
    interim_rows = sorted(
        (r for r in by_end_kind.values() if r["kind"] in ("9M", "6M")),
        key=lambda r: (r["end"], 1 if r["kind"] == "9M" else 0),
        reverse=True,
    )
    latest_fy_end = fy_rows[0]["end"] if fy_rows else ""
    recent_qs = [r for r in q_rows if r["end"] > latest_fy_end][:max_quarters]
    if not recent_qs:
        recent_qs = [r for r in interim_rows if r["end"] > latest_fy_end][:max_quarters]
    selected = recent_qs + fy_rows[:max_years]
    selected.sort(key=lambda r: (r["end"], 0 if r["kind"] == "FY" else 1), reverse=True)
    periods = [_build_period(r) for r in selected]

    # 计算年化营收：优先近 4 季滚动或最新全年/单季/中期中信息量最完整者
    ann_rev: int | None = None
    ann_basis = ""
    if len(q_rows) >= 4 and (not fy_rows or q_rows[0]["end"] > fy_rows[0]["end"]):
        four_qs = q_rows[:4]
        span_start = _parse_date(four_qs[-1]["start"])
        span_end = _parse_date(four_qs[0]["end"])
        if span_start and span_end and 340 <= (span_end - span_start).days <= 390:
            ttm = sum(r["val"] for r in four_qs)
            ann_rev = int(round(ttm))
            ann_basis = f"按 SEC 10-Q/10-K 最近 4 个连续单季滚动合计（截至 {four_qs[0]['end']}）"
    if ann_rev is None and fy_rows:
        ann_rev = int(round(fy_rows[0]["val"]))
        ann_basis = f"按最新 {fy_rows[0]['form']}{std_suffix} 全年经审计营收（截至 {fy_rows[0]['end']}）"
    elif ann_rev is None and q_rows:
        ann_rev = int(round(q_rows[0]["val"] * 4.0))
        ann_basis = f"按最新单季 {q_rows[0]['form']}{std_suffix} 营收线性年化（截至 {q_rows[0]['end']}）"
    elif ann_rev is None and interim_rows:
        top_i = interim_rows[0]
        mult = (4.0 / 3.0) if top_i["kind"] == "9M" else 2.0
        span_zh = "前三季" if top_i["kind"] == "9M" else "上半年"
        ann_rev = int(round(top_i["val"] * mult))
        ann_basis = f"按最新{span_zh} {top_i['form']}{std_suffix} 营收线性年化（截至 {top_i['end']}）"

    return periods, ann_rev, ann_basis


def build_edgar_draft(
    symbol: str,
    *,
    cik: str,
    submissions: dict[str, Any],
    companyfacts: dict[str, Any],
    today_iso: str | None = None,
) -> dict[str, Any]:
    """基于 SEC submissions + companyfacts 构造标准化二层投研档案草案。"""
    sym = symbol.strip().upper()
    as_of = today_iso or datetime.now(timezone.utc).date().isoformat()
    last_filing = extract_last_filing(submissions, cik)
    periods, ann_rev, ann_basis = extract_periods_from_companyfacts(companyfacts)
    if not periods and last_filing.get("form"):
        non_usd = detect_non_usd_revenue_currencies(companyfacts)
        facts = companyfacts.get("facts") or {}
        if non_usd:
            last_filing["note_zh"] = (
                f"{last_filing['note_zh']}；XBRL 原生披露货币为 {'/'.join(non_usd)}，未折算美元"
            )
        elif not facts.get("us-gaap") and not facts.get("ifrs-full"):
            last_filing["note_zh"] = f"{last_filing['note_zh']}；尚无 SEC XBRL 结构化财报标签"
    entity_name = str(submissions.get("name") or companyfacts.get("entityName") or sym).strip()
    return {
        "symbol": sym,
        "archetype": "sec_edgar_draft",
        "archetype_zh": f"SEC EDGAR 档案 · {entity_name}",
        "updated_at": as_of,
        "corporate_actions": {
            "ipo_date": None,
            "ipo_price": None,
            "lockup_end": None,
            "share_structure_zh": "",
            "splits": [],
        },
        "last_filing": last_filing,
        "periods": periods,
        "annualized_revenue_usd": ann_rev,
        "annualized_revenue_basis_zh": ann_basis,
        "segments": [],
        "capital_and_commitments": [],
        "events": [],
        "watch_metrics": [],
        "bull_facts": [],
        "bear_facts": [],
    }


def _merge_last_filing(
    existing_lf: dict[str, Any] | None,
    generated_lf: dict[str, Any] | None,
    *,
    refresh_periods: bool,
) -> tuple[dict[str, Any] | None, bool]:
    if not generated_lf or not generated_lf.get("form"):
        return existing_lf, False
    if not isinstance(existing_lf, dict) or not existing_lf.get("form"):
        return generated_lf, True
    if not refresh_periods:
        return existing_lf, False

    ex_accn = existing_lf.get("accession")
    gen_accn = generated_lf.get("accession")
    same_filing = bool(
        (ex_accn and gen_accn and ex_accn == gen_accn)
        or (
            existing_lf.get("form") == generated_lf.get("form")
            and existing_lf.get("filed")
            and existing_lf.get("filed") == generated_lf.get("filed")
        )
    )
    if same_filing:
        patched = dict(existing_lf)
        changed = False
        if not patched.get("period_end") and generated_lf.get("period_end"):
            patched["period_end"] = generated_lf["period_end"]
            changed = True
        if not patched.get("accession") and gen_accn:
            patched["accession"] = gen_accn
            changed = True
        if not patched.get("url") and generated_lf.get("url"):
            patched["url"] = generated_lf["url"]
            changed = True
        return patched, changed

    ex_filed = str(existing_lf.get("filed") or "")
    gen_filed = str(generated_lf.get("filed") or "")
    if ex_filed and gen_filed and gen_filed < ex_filed:
        return existing_lf, False
    if (
        generated_lf.get("form") in FALLBACK_FILING_FORMS
        and not generated_lf.get("period_end")
        and existing_lf.get("form") in PRIMARY_FILING_FORMS
    ):
        return existing_lf, False
    return generated_lf, True


def _is_auto_quality_note(note: Any) -> bool:
    """判断财务期批注是否为空或自动生成的 SEC 模板说明（而非人工精修批注）。"""
    text = str(note or "").strip()
    return (not text) or text.startswith("SEC ")


def _period_merge_key(period_row: dict[str, Any]) -> tuple[str, bool]:
    """生成 (period_end, is_annual) 复合键，避免同报告期末的单季与全年行互相覆盖。"""
    end = str(period_row.get("period_end") or "").strip()
    label = str(period_row.get("period") or "")
    form = str(period_row.get("form") or "").upper()
    is_annual = ("全年" in label) or form.startswith(("10-K", "20-F", "40-F"))
    return end, is_annual


def _is_protected_curated_period(period_row: dict[str, Any]) -> bool:
    """判断既有手工期次是否属于招股书基准期或带有人工精修批注的受保护期次。"""
    form = str(period_row.get("form") or "").upper()
    if any(tok in form for tok in ("424B4", "S-1", "F-1")):
        return True
    return not _is_auto_quality_note(period_row.get("quality_note_zh"))


def _merge_curated_periods(
    ex_periods: list[dict[str, Any]],
    gen_periods: list[dict[str, Any]],
    *,
    max_keep: int = 5,
) -> list[dict[str, Any]]:
    """对已人工校准标的按 (period_end, is_annual) 逐期无损合并，保留手工批注与招股书基准期。"""
    ex_by_key: dict[tuple[str, bool], dict[str, Any]] = {}
    for ep in ex_periods:
        if isinstance(ep, dict):
            ex_by_key[_period_merge_key(ep)] = ep

    merged_map: dict[tuple[str, bool], dict[str, Any]] = {}
    for gp in gen_periods:
        if not isinstance(gp, dict):
            continue
        key = _period_merge_key(gp)
        ep = ex_by_key.get(key)
        if ep is None:
            merged_map[key] = json.loads(json.dumps(gp, ensure_ascii=False))
            continue
        row = json.loads(json.dumps(gp, ensure_ascii=False))
        # 若自动提取某字段为空而既有手工记录有值，则保留手工值
        for k, v in ep.items():
            if row.get(k) is None and v is not None:
                row[k] = v
        # 保护人工精修批注及手工期间标签
        if not _is_auto_quality_note(ep.get("quality_note_zh")):
            row["quality_note_zh"] = ep["quality_note_zh"]
            if ep.get("period"):
                row["period"] = ep["period"]
        merged_map[key] = row

    # 保留既有独有期次（如招股书 2025 全年基准期、或总期数未超上限的历史对比期）
    for key, ep in ex_by_key.items():
        if key not in merged_map:
            if _is_protected_curated_period(ep) or len(merged_map) < max_keep:
                merged_map[key] = json.loads(json.dumps(ep, ensure_ascii=False))

    combined = sorted(
        merged_map.values(),
        key=lambda p: (
            str(p.get("period_end") or ""),
            0 if _period_merge_key(p)[1] else 1,
        ),
        reverse=True,
    )
    if len(combined) <= max_keep:
        return combined

    # 超出上限时优先保留全部受保护期次，再按最新期末补齐至 max_keep
    protected_keys = {_period_merge_key(p) for p in combined if _is_protected_curated_period(p)}
    kept: list[dict[str, Any]] = []
    for p in combined:
        if _period_merge_key(p) in protected_keys or len(kept) < max_keep:
            kept.append(p)
    return kept


def merge_dossier(
    existing: dict[str, Any] | None,
    generated: dict[str, Any],
    *,
    refresh_periods: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """将 SEC EDGAR 自动提取结果与既有手工核实档案非破坏式合并。"""
    if overwrite or not isinstance(existing, dict) or not existing:
        merged = json.loads(json.dumps(generated, ensure_ascii=False))
        validate_dossier_integrity(merged)
        return merged

    merged = json.loads(json.dumps(existing, ensure_ascii=False))
    changed = False
    is_curated = merged.get("archetype") not in (None, "", "sec_edgar_draft")

    gen_lf = generated.get("last_filing") if isinstance(generated.get("last_filing"), dict) else None
    new_lf, lf_changed = _merge_last_filing(
        merged.get("last_filing") if isinstance(merged.get("last_filing"), dict) else None,
        gen_lf,
        refresh_periods=refresh_periods,
    )
    if lf_changed and new_lf is not None:
        merged["last_filing"] = new_lf
        changed = True

    gen_periods = generated.get("periods") or []
    ex_periods = merged.get("periods") or []
    ex_max_end = max((str(p.get("period_end") or "") for p in ex_periods if isinstance(p, dict)), default="")
    gen_max_end = max((str(p.get("period_end") or "") for p in gen_periods if isinstance(p, dict)), default="")
    periods_updated = False

    if gen_periods and (refresh_periods or not ex_periods):
        if is_curated and ex_periods:
            if gen_max_end >= ex_max_end:
                merged_periods = _merge_curated_periods(ex_periods, gen_periods)
                if merged_periods != ex_periods:
                    merged["periods"] = merged_periods
                    changed = True
                    periods_updated = True
        else:
            merged["periods"] = gen_periods
            changed = True
            periods_updated = True

    ex_ann_basis = str(merged.get("annualized_revenue_basis_zh") or "")
    allow_ann_update = (
        generated.get("annualized_revenue_usd") is not None
        and (
            merged.get("annualized_revenue_usd") is None
            or (
                refresh_periods
                and (
                    not is_curated
                    or (
                        periods_updated
                        and (gen_max_end > ex_max_end or ex_ann_basis.startswith("按最新 "))
                    )
                )
            )
        )
    )
    if allow_ann_update:
        merged["annualized_revenue_usd"] = generated.get("annualized_revenue_usd")
        merged["annualized_revenue_basis_zh"] = generated.get("annualized_revenue_basis_zh") or ""
        changed = True

    for key in (
        "corporate_actions",
        "segments",
        "capital_and_commitments",
        "events",
        "watch_metrics",
        "bull_facts",
        "bear_facts",
    ):
        if key not in merged:
            merged[key] = generated.get(key)
            changed = True
    if changed and generated.get("updated_at"):
        merged["updated_at"] = generated.get("updated_at")
    validate_dossier_integrity(merged)
    return merged


def atomic_write_dossiers(path: Path, payload: dict[str, Any]) -> None:
    """校验所有标的正文无禁用词后经统一原子写入口写入 stock_dossiers.json。"""
    target = payload.get("dossiers") if isinstance(payload, dict) and "dossiers" in payload else payload
    validate_dossier_integrity(target)
    atomic_write_json(path, payload)
