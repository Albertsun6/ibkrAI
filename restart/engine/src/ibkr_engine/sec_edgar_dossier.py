"""SEC EDGAR 半自动投研档案（stock_dossiers.json）拉取与无损合并工具。

遵循合天事实诚信红线：
- 仅从 SEC 官方 JSON API（company_tickers / submissions / companyfacts）提取经审计或已申报的客观数字；
- 缺数一律返回 None（JSON null），严禁编造或推测；
- 严格校验并拦截买卖指令与目标价等禁用词；
- 与既有 stock_dossiers.json 非破坏式合并，保护人工核实的拆股、业务拆解与多空客观事实。
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_write_json

DEFAULT_USER_AGENT = "HetianIBKRAIResearch/1.0 (research@hetian.local)"
FORBIDDEN_ADVICE_WORDS = ("建议买入", "建议卖出", "立即买入", "立即卖出", "目标价")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

REVENUE_TAGS = (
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
VALID_FORMS = ("10-K", "10-K/A", "10-Q", "10-Q/A", "424B4", "S-1")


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
) -> dict[str, Any]:
    """按 SEC 速率礼仪与自定义 User-Agent 拉取官方 JSON。"""
    ua = (user_agent or os.environ.get("SEC_EDGAR_USER_AGENT") or DEFAULT_USER_AGENT).strip()
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": ua,
                "Accept": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(max(0.5, pause_sec * (attempt + 2)))
    raise RuntimeError(f"SEC EDGAR 请求失败 ({url}): {last_err}")


def fetch_ticker_map(*, user_agent: str | None = None) -> dict[str, dict[str, str]]:
    """拉取 SEC Ticker -> {cik, title} 映射表。"""
    raw = fetch_sec_json(TICKERS_URL, user_agent=user_agent)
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
    us_gaap: dict[str, Any],
    tags: tuple[str, ...],
    unit_key: str,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """按 (start, end, kind) 聚合某财务科目的最新申报值（早优先级 tag 优先）。"""
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    for priority, tag in enumerate(tags):
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units")
        if not isinstance(units, dict):
            continue
        items = units.get(unit_key)
        if not isinstance(items, list):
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
    """从 SEC submissions JSON 提取最近一份核心定期/招股申报元数据。"""
    rec = (submissions.get("filings") or {}).get("recent") or {}
    forms = rec.get("form") or []
    filed_dates = rec.get("filingDate") or []
    report_dates = rec.get("reportDate") or []
    for form, fdate, rdate in zip(forms, filed_dates, report_dates):
        f_up = str(form or "").strip().upper()
        if f_up in VALID_FORMS:
            return {
                "form": f_up,
                "period_end": str(rdate or "")[:10] or None,
                "filed": str(fdate or "")[:10] or None,
                "url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
                "note_zh": f"SEC EDGAR 最近申报 {f_up}（报告期末 {str(rdate or '')[:10] or '未知'}，申报日 {str(fdate or '')[:10] or '未知'}）",
            }
    return {
        "form": None,
        "period_end": None,
        "filed": None,
        "url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
        "note_zh": "SEC EDGAR 暂未检索到 10-K/10-Q/S-1 申报记录",
    }


def _period_label(row: dict[str, Any]) -> str:
    end_dt = _parse_date(row["end"])
    end_yr = end_dt.year if end_dt else ""
    fy_raw = row.get("fy")
    fy_yr = int(fy_raw) if isinstance(fy_raw, int) and 1990 <= fy_raw <= 2100 else None
    kind = row["kind"]
    fp = row.get("fp") or ""
    if kind == "FY":
        return f"FY{fy_yr or end_yr} 全年"
    if kind == "Q" and fp in ("Q1", "Q2", "Q3", "Q4"):
        if fy_yr and end_yr and fy_yr != end_yr:
            return f"FY{fy_yr} {fp}"
        return f"{fy_yr or end_yr} {fp}"
    if kind == "9M":
        return f"{fy_yr or end_yr} 前三季"
    if kind == "6M":
        return f"{fy_yr or end_yr} 上半年"
    return f"{fy_yr or end_yr} {kind}"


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
    """从 SEC XBRL companyfacts 提取最近季度与年度财报期及年化营收。"""
    us_gaap = (companyfacts.get("facts") or {}).get("us-gaap") or {}
    rev_map = _collect_metric_rows(us_gaap, REVENUE_TAGS, "USD")
    gp_map = _collect_metric_rows(us_gaap, GROSS_PROFIT_TAGS, "USD")
    op_map = _collect_metric_rows(us_gaap, OP_INCOME_TAGS, "USD")
    ni_map = _collect_metric_rows(us_gaap, NET_INCOME_TAGS, "USD")
    eps_map = _collect_metric_rows(us_gaap, EPS_DILUTED_TAGS, "USD/shares")
    ocf_map = _collect_metric_rows(us_gaap, OCF_TAGS, "USD")
    capex_map = _collect_metric_rows(us_gaap, CAPEX_TAGS, "USD")

    if not rev_map:
        return [], None, ""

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
            "quality_note_zh": f"SEC {row['form']}（{row['start']} 至 {row['end']}，申报日 {row['filed'] or '未知'}）",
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
    latest_fy_end = fy_rows[0]["end"] if fy_rows else ""
    recent_qs = [r for r in q_rows if r["end"] > latest_fy_end][:max_quarters]
    selected = recent_qs + fy_rows[:max_years]
    selected.sort(key=lambda r: (r["end"], 1 if r["kind"] == "Q" else 0), reverse=True)
    periods = [_build_period(r) for r in selected]

    # 计算年化营收：优先近 4 季滚动或最新单季/全年中信息量最完整者
    ann_rev: int | None = None
    ann_basis = ""
    if len(q_rows) >= 4 and (not fy_rows or q_rows[0]["end"] > fy_rows[0]["end"]):
        # 检查最近 4 个单季是否连续约一年
        four_qs = q_rows[:4]
        span_start = _parse_date(four_qs[-1]["start"])
        span_end = _parse_date(four_qs[0]["end"])
        if span_start and span_end and 340 <= (span_end - span_start).days <= 390:
            ttm = sum(r["val"] for r in four_qs)
            ann_rev = int(round(ttm))
            ann_basis = f"按 SEC 10-Q/10-K 最近 4 个连续单季滚动合计（截至 {four_qs[0]['end']}）"
    if ann_rev is None and fy_rows:
        ann_rev = int(round(fy_rows[0]["val"]))
        ann_basis = f"按最新 {fy_rows[0]['form']} 全年经审计营收（截至 {fy_rows[0]['end']}）"
    elif ann_rev is None and q_rows:
        ann_rev = int(round(q_rows[0]["val"] * 4.0))
        ann_basis = f"按最新单季 {q_rows[0]['form']} 营收线性年化（截至 {q_rows[0]['end']}）"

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
    gen_lf = generated.get("last_filing") if isinstance(generated.get("last_filing"), dict) else None
    if gen_lf and gen_lf.get("form") and (refresh_periods or not merged.get("last_filing")):
        merged["last_filing"] = gen_lf
        changed = True
    gen_periods = generated.get("periods") or []
    if gen_periods and (refresh_periods or not merged.get("periods")):
        merged["periods"] = gen_periods
        changed = True
    if generated.get("annualized_revenue_usd") is not None and (
        refresh_periods or merged.get("annualized_revenue_usd") is None
    ):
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
