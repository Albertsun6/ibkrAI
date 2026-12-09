"""IBKR 常见拒单与警告消息中文化（仅用于面向用户的展示层，不修改底层英文审计原文）。"""

from __future__ import annotations

import re
from typing import Iterable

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
    r"must\s+exceed\s+(?:the\s+)?(initial|maintenance)\s+margin\s*\[\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Z]{3})?\s*\]",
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
            zh_body = stripped
            if code is not None and f"[#{code}]" not in zh_body:
                zh_body = f"{zh_body}{code_tag}"
            return (_classify_existing_zh(zh_body), zh_body)

        low = body.lower()

        # 1. 初始 / 维持保证金不足（带金额精确提取）
        m_eq = _EQUITY_MARGIN_RE.search(body)
        if m_eq:
            elv = _parse_num(m_eq.group(1))
            c1 = (m_eq.group(2) or "USD").upper()
            m_type = "初始保证金" if m_eq.group(3).lower() == "initial" else "维持保证金"
            req = _parse_num(m_eq.group(4))
            c2 = (m_eq.group(5) or c1).upper()
            elv_s = _fmt_amt(elv, c1)
            req_s = _fmt_amt(req, c2)
            if c1 == c2:
                gap = max(0.0, req - elv)
                return (
                    "margin_insufficient",
                    f"可用保证金不足（含贷权益 {elv_s} 低于所需{m_type} {req_s}，差额 {_fmt_amt(gap, c1)}）{code_tag}",
                )
            return (
                "margin_insufficient",
                f"可用保证金不足（含贷权益 {elv_s}，所需{m_type} {req_s}）{code_tag}",
            )

        if any(
            k in low
            for k in (
                "insufficient margin",
                "insufficient equity",
                "margin deficit",
                "would expose account to margin",
                "equity with loan value",
            )
        ):
            return ("margin_insufficient", f"可用保证金不足{code_tag}")

        # 2. 现金不足（带金额精确提取）
        m_cash = _CASH_NEEDED_RE.search(body)
        if m_cash:
            avail = _parse_num(m_cash.group(1))
            c1 = (m_cash.group(2) or "USD").upper()
            need = _parse_num(m_cash.group(3))
            c2 = (m_cash.group(4) or c1).upper()
            avail_s = _fmt_amt(avail, c1)
            need_s = _fmt_amt(need, c2)
            if c1 == c2:
                gap = max(0.0, need - avail)
                return (
                    "cash_insufficient",
                    f"可用现金不足（可用 {avail_s}，本单及挂单共需 {need_s}，差额 {_fmt_amt(gap, c1)}）{code_tag}",
                )
            return (
                "cash_insufficient",
                f"可用现金不足（可用 {avail_s}，本单及挂单共需 {need_s}）{code_tag}",
            )

        if any(k in low for k in ("insufficient cash", "insufficient settled cash", "insufficient funds")):
            return ("cash_insufficient", f"可用现金不足{code_tag}")

        # 3. 卖空券源受限 / 404 寻券提示
        if code == 404 or (
            is_warning and ("shares for this order are not immediately available" in low or "locate" in low)
        ):
            return ("short_restricted", f"融券券源需后台寻券确认，报出后可能延迟或被拒{code_tag}")

        if (
            "not available for short sale" in low
            or "not shortable" in low
            or (
                "short sale" in low
                and any(k in low for k in ("not allowed", "restricted", "no shares", "unavailable", "cannot"))
            )
        ):
            return ("short_restricted", f"该标的当前无可用融券额度，暂不支持卖空{code_tag}")

        # 4. 碎股限制
        if "odd lot" in low or "odd-lot" in low:
            if any(k in low for k in ("outside regular", "overnight", "extended", "pre-market", "after-hours")):
                return ("odd_lot", f"盘外/夜盘时段不支持碎股（不足 100 股）委托{code_tag}")
            return ("odd_lot", f"当前时段或单型不支持碎股委托{code_tag}")

        # 5. 最小报价单位 & 价格带偏离
        if code == 110 or "minimum price variation" in low:
            return ("tick_size", f"委托价格不符合该合约最小报价单位{code_tag}")

        if any(
            k in low
            for k in (
                "too far outside of nbbo",
                "percentage constraint",
                "price bands",
                "limit price too far",
                "price is too far",
                "more aggressive than",
            )
        ):
            return ("price_band", f"委托价格超出交易所允许偏离范围（NBBO/价格带限制）{code_tag}")

        # 6. 网关只读
        if (code == 321 and ("read-only" in low or "read only" in low)) or "read-only mode" in low or "read-only api" in low:
            return ("readonly", f"IB Gateway 处于只读模式（Read-Only API 已开启），拒绝写入{code_tag}")

        # 7. 合约 / 交易权限
        if code == 200 or "no security definition has been found" in low:
            return ("contract", f"未找到匹配的证券或期权合约定义{code_tag}")

        if code == 203 or "no trading permissions" in low or "not available or allowed for this account" in low:
            return ("permission", f"当前账户无该品种交易权限或受交易限制{code_tag}")

        # 8. 单号 / 状态 / 撤改单失败
        if code == 103 or "duplicate order id" in low:
            return ("duplicate_id", f"委托单号重复，请重试{code_tag}")

        if code == 104 or "modify a filled order" in low:
            return ("already_filled", f"委托已成交，无法修改{code_tag}")

        if code == 105 or "does not match original order" in low:
            return ("amend_mismatch", f"改单参数与原挂单合约或方向不一致{code_tag}")

        if code in {135, 10147} or "can't find order" in low or "needs to be cancelled is not found" in low:
            return ("cancel_not_found", f"未找到对应活动挂单（可能已成交或已撤销）{code_tag}")

        if code in {136, 161, 10148} or "cannot be cancelled" in low or "not in a cancellable state" in low:
            return ("cancel_state", f"当前挂单状态不可撤销（可能已成交或正在撤销）{code_tag}")

        if code == 202 or "order canceled" in low:
            return ("cancelled", f"委托已撤销{code_tag}")

        if code in {388, 434} or any(
            k in low for k in ("smaller than the minimum required size", "order size cannot be zero", "size exceeds")
        ):
            return ("size_limit", f"委托数量不符合交易所最小或最大数量限制{code_tag}")

        # 9. 高频警告码
        if code == 2109 or "outside regular trading hours attribute is ignored" in low:
            return ("warning", f"当前单型不支持盘外成交，「含盘外」属性已被网关忽略{code_tag}")

        if code == 10349 or "tif was set to day based on order preset" in low:
            return ("warning", f"有效期已按 IBKR 预设规则调整为 DAY{code_tag}")

        if code in {10268, 10269} or "etradeonly" in low or "firmquoteonly" in low:
            return ("warning", f"已不再支持的旧路由属性已被网关自动忽略{code_tag}")

        if "will not be placed at the exchange until" in low:
            return ("warning", f"当前非该交易所撮合时段，委托将暂存至开盘后报出{code_tag}")

        # 10. 未知英文兜底（区分警告 / 无外壳 / 默认拒单）
        warn_mode = is_warning or (code in {399, 404, 2109, 10349})
        if not stripped:
            if warn_mode:
                return ("warning", f"券商提示{code_tag}")
            if bare:
                return ("other", f"券商或交易所拒绝该委托{code_tag}")
            return ("other", f"委托被券商拒绝{code_tag}")

        if warn_mode:
            return ("warning", f"券商提示：{stripped}{code_tag}")
        if bare:
            return ("other", f"{stripped}{code_tag}")
        return ("other", f"委托被券商拒绝（{stripped}）{code_tag}")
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
