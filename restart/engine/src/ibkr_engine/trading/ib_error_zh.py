"""IBKR 常见拒单与警告消息中文化（仅用于面向用户的展示层，不修改底层英文审计原文）。"""

from __future__ import annotations

import re
from typing import Iterable

from ibkr_engine.prompts import match_custom_ibkr_rule, msg, record_untranslated_ibkr

_HAS_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BR_RE = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")
_LEADING_CODE_RE = re.compile(r"^\s*(\d{3,5})\b\s*(.*)$")
_ERROR_CODE_ONLY_RE = re.compile(r"^\s*error\s+(\d{3,5})\s*$", re.IGNORECASE)

_SHELL_PREFIX_RE = re.compile(
    r"^(?:"
    r"order\s+rejected\s*(?:-\s*reason\s*:?)?"
    r"|order\s+message\s*:?"
    r"|order\s+canceled\s*(?:-\s*reason\s*:?)?"
    r"|error\s+validating\s+request[^:]*:?"
    r")\s*",
    re.IGNORECASE,
)

_EQUITY_MARGIN_RE = re.compile(
    r"equity\s+with\s+loan\s+value\s*\[\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Z]{3})?\s*\]\s*"
    r"must\s+exceed\b[^\[\]]{0,80}?\b(initial|maintenance)\s+margin\b[^\[\]]{0,40}?\["
    r"\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Z]{3})?\s*\]",
    re.IGNORECASE,
)

_CASH_NEEDED_RE = re.compile(
    r"cash\s+available\s*:\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Z]{3})?\b.*?"
    r"cash\s+needed[^:]*:\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Z]{3})?\b",
    re.IGNORECASE,
)


def _norm_spaces(raw: str) -> str:
    txt = _BR_RE.sub(" ", str(raw or ""))
    return _WS_RE.sub(" ", txt).strip()


def _parse_num(raw: str) -> float:
    return float(str(raw or "0").replace(",", "").strip())


def _fmt_amt(val: float, cur: str = "") -> str:
    c = str(cur or "").strip().upper()
    abs_s = f"{abs(val):,.2f}"
    sign = "-" if val < 0 else ""
    if not c or c == "USD":
        return f"{sign}${abs_s}"
    return f"{sign}{abs_s} {c}"


def _classify_existing_zh(text: str) -> str:
    if "可用保证金不足" in text or "保证金不足" in text:
        return "margin_insufficient"
    if "可用现金不足" in text or "现金不足" in text:
        return "cash_insufficient"
    if "融券" in text or "卖空" in text:
        return "short_restricted"
    if "只读" in text:
        return "readonly"
    return "other"


def _strip_shell(body: str) -> str:
    cur = body.strip()
    for _ in range(2):
        nxt = _SHELL_PREFIX_RE.sub("", cur).strip(" -:;.")
        if nxt == cur:
            break
        cur = nxt
    return cur


def _extract_code_and_body(text: str) -> tuple[int | None, str]:
    m_only = _ERROR_CODE_ONLY_RE.match(text)
    if m_only:
        return int(m_only.group(1)), ""
    m_lead = _LEADING_CODE_RE.match(text)
    if m_lead:
        return int(m_lead.group(1)), m_lead.group(2).strip()
    return None, text


def translate_ibkr_error(
    raw: str,
    *,
    is_warning: bool = False,
    bare: bool = False,
    record_inbox: bool = True,
) -> tuple[str, str]:
    """将 IBKR 原始拒单或警告转为 `(kind, 中文说明)`；解析异常时兜底返回原文，绝不抛错。"""
    original = str(raw or "").strip()
    if not original:
        return ("other", "")
    try:
        text = _norm_spaces(original)
        code, body = _extract_code_and_body(text)
        code_tag = f" [#{code}]" if code is not None else ""

        # 已是无英文壳的纯中文提示（含本仓库已转译或本地生成的提示）→ 原样返回并幂等分类
        if _HAS_CJK_RE.search(text) and code is None and not _SHELL_PREFIX_RE.match(text):
            return (_classify_existing_zh(original), original)

        stripped = _strip_shell(body)
        if _HAS_CJK_RE.search(stripped):
            hi_cjk = match_custom_ibkr_rule(code, body, priority_only=True)
            if hi_cjk is not None:
                ck, czh = hi_cjk
                return (ck, f"{czh}{code_tag}" if (code_tag and f"[#{code}]" not in czh) else czh)
            if code == 10052 and "gtc" in stripped.lower():
                detail_zh = "IBKR 24/7 含周末时段（EARLY）仅支持当日有效（DAY），不支持撤前有效（GTC）；请改选当日（DAY）或取消勾选 24/7 改用 23×5 盘外"
                return ("other", f"{detail_zh}{code_tag}" if bare else msg("ibkr.reject_detail", body=detail_zh, tag=code_tag))
            zh_body = stripped
            if code is not None and f"[#{code}]" not in zh_body:
                zh_body = f"{zh_body}{code_tag}"
            return (_classify_existing_zh(zh_body), zh_body)

        low = body.lower()

        # 0. 高优自定义规则（priority=True 显式覆盖内置规则）
        hi_custom = match_custom_ibkr_rule(code, body, priority_only=True)
        if hi_custom is not None:
            ck, czh = hi_custom
            return (ck, f"{czh}{code_tag}" if (code_tag and f"[#{code}]" not in czh) else czh)

        if code == 10052 and "gtc" in stripped.lower():
            detail_zh = "IBKR 24/7 含周末时段（EARLY）仅支持当日有效（DAY），不支持撤前有效（GTC）；请改选当日（DAY）或取消勾选 24/7 改用 23×5 盘外"
            return ("other", f"{detail_zh}{code_tag}" if bare else msg("ibkr.reject_detail", body=detail_zh, tag=code_tag))

        # 1. 初始 / 维持保证金不足（带金额精确提取）
        m_eq = _EQUITY_MARGIN_RE.search(body)
        if m_eq:
            elv = _parse_num(m_eq.group(1))
            c1 = (m_eq.group(2) or "USD").upper()
            m_type = "初始保证金" if m_eq.group(3).lower() == "initial" else "维持保证金"
            req = _parse_num(m_eq.group(4))
            c2 = (m_eq.group(5) or c1).upper()
            elv_s, req_s = _fmt_amt(elv, c1), _fmt_amt(req, c2)
            if c1 == c2:
                gap_s = _fmt_amt(max(0.0, req - elv), c1)
                return ("margin_insufficient", msg("ibkr.margin_gap", elv=elv_s, kind=m_type, req=req_s, gap=gap_s, tag=code_tag))
            return ("margin_insufficient", msg("ibkr.margin_pair", elv=elv_s, kind=m_type, req=req_s, tag=code_tag))

        if any(k in low for k in ("insufficient margin", "insufficient equity", "margin deficit", "would expose account to margin", "equity with loan value")):
            return ("margin_insufficient", msg("ibkr.margin_generic", tag=code_tag))

        # 2. 现金不足（带金额精确提取）
        m_cash = _CASH_NEEDED_RE.search(body)
        if m_cash:
            avail = _parse_num(m_cash.group(1))
            c1 = (m_cash.group(2) or "USD").upper()
            need = _parse_num(m_cash.group(3))
            c2 = (m_cash.group(4) or c1).upper()
            avail_s, need_s = _fmt_amt(avail, c1), _fmt_amt(need, c2)
            if c1 == c2:
                gap_s = _fmt_amt(max(0.0, need - avail), c1)
                return ("cash_insufficient", msg("ibkr.cash_gap", avail=avail_s, need=need_s, gap=gap_s, tag=code_tag))
            return ("cash_insufficient", msg("ibkr.cash_pair", avail=avail_s, need=need_s, tag=code_tag))

        if any(k in low for k in ("insufficient cash", "insufficient settled cash", "insufficient funds")):
            return ("cash_insufficient", msg("ibkr.cash_generic", tag=code_tag))

        # 3. 卖空券源受限 / 404 寻券提示
        if code == 404 or (is_warning and ("shares for this order are not immediately available" in low or "locate" in low)):
            return ("short_restricted", msg("ibkr.short_locate_warn", tag=code_tag))

        if "not available for short sale" in low or "not shortable" in low or ("short sale" in low and any(k in low for k in ("not allowed", "restricted", "no shares", "unavailable", "cannot"))):
            return ("short_restricted", msg("ibkr.short_restricted", tag=code_tag))

        # 4. 碎股限制
        if "odd lot" in low or "odd-lot" in low:
            if any(k in low for k in ("outside regular", "overnight", "extended", "pre-market", "after-hours")):
                return ("odd_lot", msg("ibkr.odd_lot_ext", tag=code_tag))
            return ("odd_lot", msg("ibkr.odd_lot", tag=code_tag))

        # 5. 最小报价单位 & 价格带偏离
        if code == 110 or "minimum price variation" in low:
            return ("tick_size", msg("ibkr.tick_size", tag=code_tag))

        if any(k in low for k in ("too far outside of nbbo", "percentage constraint", "price bands", "limit price too far", "price is too far", "more aggressive than")):
            return ("price_band", msg("ibkr.price_band", tag=code_tag))

        # 6. 网关只读
        if (code == 321 and ("read-only" in low or "read only" in low)) or "read-only mode" in low or "read-only api" in low:
            return ("readonly", msg("ibkr.readonly", tag=code_tag))

        # 7. 合约 / 交易权限
        if code == 200 or "no security definition has been found" in low:
            return ("contract", msg("ibkr.no_contract", tag=code_tag))

        if code == 203 or "no trading permissions" in low or "not available or allowed for this account" in low:
            return ("permission", msg("ibkr.no_permission", tag=code_tag))

        # 8. 单号 / 状态 / 撤改单失败
        if code == 103 or "duplicate order id" in low:
            return ("duplicate_id", msg("ibkr.duplicate_id", tag=code_tag))

        if code == 104 or "modify a filled order" in low:
            return ("already_filled", msg("ibkr.already_filled", tag=code_tag))

        if code == 105 or "does not match original order" in low:
            return ("amend_mismatch", msg("ibkr.amend_mismatch", tag=code_tag))

        if code in {135, 10147} or "can't find order" in low or "needs to be cancelled is not found" in low:
            return ("cancel_not_found", msg("ibkr.cancel_not_found", tag=code_tag))

        if code in {136, 161, 10148} or "cannot be cancelled" in low or "not in a cancellable state" in low:
            return ("cancel_state", msg("ibkr.cancel_state", tag=code_tag))

        if code == 202 or "order canceled" in low:
            return ("cancelled", msg("ibkr.cancelled", tag=code_tag))

        if code in {388, 434} or any(k in low for k in ("smaller than the minimum required size", "order size cannot be zero", "size exceeds")):
            return ("size_limit", msg("ibkr.size_limit", tag=code_tag))

        # 9. 高频警告码
        if code == 2109 or "outside regular trading hours attribute is ignored" in low:
            return ("warning", msg("ibkr.rth_ignored", tag=code_tag))

        if code == 2161 or "limit price was capped" in low:
            return ("warning", f"限价已被价格管理算法按监管上限截断，委托仍在挂单但可能延迟成交{code_tag}")

        if code == 10349 or "tif was set to day based on order preset" in low:
            return ("warning", msg("ibkr.tif_preset_day", tag=code_tag))

        if code in {10268, 10269} or "etradeonly" in low or "firmquoteonly" in low:
            return ("warning", msg("ibkr.legacy_attr_ignored", tag=code_tag))

        if "will not be placed at the exchange until" in low:
            return ("warning", msg("ibkr.queued_until_open", tag=code_tag))

        # 10. 普通自定义包含词规则（内置规则未命中时接管）
        lo_custom = match_custom_ibkr_rule(code, body, priority_only=False)
        if lo_custom is not None:
            ck, czh = lo_custom
            return (ck, f"{czh}{code_tag}" if (code_tag and f"[#{code}]" not in czh) else czh)

        # 11. 未知英文兜底（区分警告 / 无外壳 / 默认拒单；自动脱敏记入未译收件箱）
        warn_mode = is_warning or (code in {399, 404, 2109, 2161, 10349})
        if not stripped:
            if warn_mode:
                return ("warning", msg("ibkr.warn_bare", tag=code_tag))
            if bare:
                return ("other", msg("ibkr.reject_bare_inner", tag=code_tag))
            return ("other", msg("ibkr.reject_bare", tag=code_tag))

        if record_inbox:
            try:
                record_untranslated_ibkr(code, stripped)
            except Exception:
                pass
        if warn_mode:
            return ("warning", msg("ibkr.warn_detail", body=stripped, tag=code_tag))
        if bare:
            return ("other", f"{stripped}{code_tag}")
        return ("other", msg("ibkr.reject_detail", body=stripped, tag=code_tag))
    except Exception:
        return ("other", original)


def format_ibkr_error_zh(
    raw: str,
    *,
    is_warning: bool = False,
    bare: bool = False,
) -> str:
    """返回中文化后的单条 IBKR 错误或警告文本。"""
    return translate_ibkr_error(raw, is_warning=is_warning, bare=bare)[1]


def format_ibkr_warnings_zh(items: Iterable[str] | None) -> list[str]:
    """逐条中文化 IBKR 警告列表并去重保序。"""
    out: list[str] = []
    seen: set[str] = set()
    for item in items or []:
        text = str(item or "").strip()
        if not text:
            continue
        zh = format_ibkr_error_zh(text, is_warning=True)
        if zh and zh not in seen:
            seen.add(zh)
            out.append(zh)
    return out
