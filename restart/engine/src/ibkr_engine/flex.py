"""H01 Flex Web Service v3：SendRequest → 轮询 GetStatement → 解析按日净值。

令牌只出现在 HTTP 查询参数里，不写日志、不写磁盘、不进返回值。
"""

from __future__ import annotations

from collections import Counter
import hashlib
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import httpx

from ibkr_engine.interest_ledger import interest_cash_key, is_interest_cash
from ibkr_engine.lot_pairing import option_under_stock
from ibkr_engine.position_lots import DEFAULT_FX
from ibkr_engine.stock_splits import StockSplit, parse_split

log = logging.getLogger("ibkr_engine.flex")

SEND_URL = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/SendRequest"
GET_URL = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement"

# 公开文档对部分码的说法不完全一致。按消息和常见码分类，测试覆盖。
RETRY_CODES = frozenset({1001, 1019})
TOKEN_CODES = frozenset({1002, 1003, 1012, 1018})
RATE_CODES = frozenset({1009, 1015})
ACCOUNT_RE = re.compile(r"\b(?:U|DU)\d{5,9}\b")


class FlexNotConfigured(RuntimeError):
    pass


class FlexError(RuntimeError):
    def __init__(self, kind: str, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.code = code


@dataclass(frozen=True)
class FlexTrade:
    exec_id: str
    symbol: str
    side: str
    qty: float
    price: float
    proceeds: float
    commission: float
    realized_pnl: float | None
    trade_date: str
    time_iso: str
    ib_order_id: int = 0
    exchange: str = ""
    sec_type: str = "STK"
    currency: str = "USD"
    multiplier: float = 1.0
    con_id: int = 0
    account_masked: str = ""
    contract_desc: str = ""
    fx_rate_to_base: float = 1.0
    has_exact_time: bool = True


@dataclass(frozen=True)
class FlexBorrowFee:
    fee_key: str
    value_date: str
    symbol: str
    con_id: int = 0
    quantity: float = 0.0
    price: float = 0.0
    fee_usd: float = 0.0
    fee_rate: float = 0.0
    currency: str = "USD"
    account_masked: str = ""


@dataclass(frozen=True)
class FlexDividend:
    div_key: str
    action_id: str
    pay_date: str
    ex_date: str
    report_date: str
    symbol: str
    con_id: int = 0
    tx_type: str = "dividend"
    category_zh: str = "股息分红"
    description: str = ""
    account_masked: str = ""
    currency: str = "USD"
    fx_rate: float | None = 1.0
    raw_amount: float = 0.0
    amount_usd: float = 0.0
    level_of_detail: str = "DETAIL"
    pending_reconcile: bool = False
    fingerprint: str = ""


@dataclass(frozen=True)
class FlexInterestVoucher:
    interest_key: str
    from_date: str
    to_date: str
    post_date: str
    account_masked: str = ""
    currency: str = "USD"
    interest_accrued: float = 0.0
    accrual_reversal: float = 0.0
    ending_balance: float = 0.0
    amount_usd: float = 0.0
    is_period_accrual: bool = True
    pending_reconcile: bool = False


@dataclass(frozen=True)
class FlexInterestCash:
    interest_key: str
    post_date: str
    account_masked: str
    currency: str
    fx_rate: float | None
    raw_amount: float
    amount_usd: float
    description: str


@dataclass(frozen=True)
class FlexParseResult:
    nav: list[tuple[date, float]]
    flows: list[tuple[date, float]]
    from_date: date | None
    to_date: date | None
    generated_at: str
    raw_redacted: str = ""
    trades: tuple[FlexTrade, ...] = ()
    borrow_fees: tuple[FlexBorrowFee, ...] = ()
    splits: tuple[StockSplit, ...] = ()
    dividends: tuple[FlexDividend, ...] = ()
    interest_vouchers: tuple[FlexInterestVoucher, ...] = ()
    interest_cash: tuple[FlexInterestCash, ...] = ()
    interest_summary: dict[str, Any] | None = None
    has_cash_tx_section: bool = False


def redact_account_ids(text: str) -> str:
    return ACCOUNT_RE.sub("U00000000", text or "")


def _safe_message(text: str) -> str:
    return redact_account_ids((text or "").replace("\n", " ").strip())[:240]


def classify_flex_error(code: int | None, message: str) -> str:
    msg = (message or "").lower()
    if code in RETRY_CODES or "in progress" in msg or "try again shortly" in msg or "not available" in msg:
        return "retry"
    if code in RATE_CODES or "too many" in msg or "rate" in msg:
        return "rate_limit"
    if code in TOKEN_CODES or "token" in msg and ("expir" in msg or "invalid" in msg or "过期" in msg):
        return "token"
    if "expired" in msg or "过期" in msg:
        return "token"
    return "error"


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def _parse_flex_date(raw: str | None) -> date | None:
    text = (raw or "").strip()
    if not text:
        return None
    text = text.split(";")[0].split(" ")[0].strip()
    for fmt, n in (("%Y%m%d", 8), ("%Y-%m-%d", 10)):
        chunk = text[:n]
        try:
            return datetime.strptime(chunk, fmt).date()
        except ValueError:
            continue
    return None


def _parse_flex_datetime_iso(raw_dt: str | None, fallback_day: date | None) -> str:
    text = (raw_dt or "").strip()
    et = ZoneInfo("America/New_York")
    if text:
        clean = text.replace(";", " ").replace("T", " ").strip()
        for fmt in ("%Y%m%d %H%M%S", "%Y-%m-%d %H:%M:%S", "%Y%m%d %H:%M:%S", "%Y-%m-%d %H%M%S"):
            try:
                dt = datetime.strptime(clean[:19].strip(), fmt).replace(tzinfo=et)
                return dt.astimezone(timezone.utc).isoformat()
            except ValueError:
                continue
    if fallback_day is not None:
        dt = datetime(fallback_day.year, fallback_day.month, fallback_day.day, 16, 0, 0, tzinfo=et)
        return dt.astimezone(timezone.utc).isoformat()
    return ""


def _int_safe(raw: Any) -> int:
    try:
        return int(str(raw or "").strip())
    except (TypeError, ValueError):
        return 0


def _parse_flex_trade(attrs: dict[str, str]) -> FlexTrade | None:
    lod = (attrs.get("levelOfDetail") or "").strip().upper()
    if lod in {"SYMBOL_SUMMARY", "ASSET_SUMMARY", "SUMMARY"}:
        return None
    symbol = (attrs.get("symbol") or "").strip().upper()
    if not symbol:
        return None
    qty_raw = _float(attrs.get("quantity"))
    price = _float(attrs.get("tradePrice") or attrs.get("price"))
    if qty_raw is None or abs(qty_raw) <= 0 or price is None:
        return None
    buy_sell = (attrs.get("buySell") or "").strip().upper()
    if buy_sell in {"BUY", "BOT"}:
        side = "BOT"
    elif buy_sell in {"SELL", "SLD"}:
        side = "SLD"
    else:
        side = "BOT" if qty_raw > 0 else "SLD"
    qty = abs(qty_raw)
    proceeds = _float(attrs.get("proceeds") or attrs.get("amount"))
    if proceeds is None:
        proceeds = (-qty * price) if side == "BOT" else (qty * price)
    comm_raw = _float(attrs.get("ibCommission") or attrs.get("commission"))
    commission = abs(comm_raw) if comm_raw is not None else 0.0
    realized = _float(attrs.get("fifoPnlRealized") or attrs.get("realizedPnl"))
    t_day = _parse_flex_date(attrs.get("tradeDate") or attrs.get("dateTime") or attrs.get("reportDate"))
    raw_dt_attr = (attrs.get("dateTime") or "").strip()
    time_iso = _parse_flex_datetime_iso(raw_dt_attr, t_day)
    has_exact_time = bool(raw_dt_attr and len(raw_dt_attr.replace(";", " ").replace("T", " ").strip()) > 10)
    exec_id = (attrs.get("ibExecID") or attrs.get("execID") or "").strip()
    if not exec_id:
        tid = (attrs.get("tradeID") or attrs.get("ibOrderID") or attrs.get("orderID") or "").strip()
        exec_id = f"flex:{tid or symbol}:{attrs.get('dateTime') or (t_day.isoformat() if t_day else '')}:{symbol}:{qty:g}:{price:g}"
    sec_type = (attrs.get("assetCategory") or attrs.get("secType") or "STK").strip().upper()
    if sec_type == "CASH":
        return None
    mult = _float(attrs.get("multiplier")) or 1.0
    raw_acct = (attrs.get("accountId") or attrs.get("acctAlias") or "").strip()
    if raw_acct:
        acct_masked = raw_acct if "***" in raw_acct else ("***" if len(raw_acct) <= 4 else f"{raw_acct[:2]}***{raw_acct[-2:]}")
    else:
        acct_masked = ""
    raw_desc = (attrs.get("description") or "").strip()
    contract_desc = raw_desc if (sec_type != "STK" and raw_desc) else ""
    symbol, contract_desc = option_under_stock(sec_type, symbol, contract_desc, (attrs.get("underlyingSymbol") or "").strip().upper())
    ccy = (attrs.get("currency") or "USD").strip().upper() or "USD"
    fx_raw = _float(attrs.get("fxRateToBase"))
    fx_rate = 1.0 if (ccy == "USD" or fx_raw is None or fx_raw <= 0) else float(fx_raw)
    return FlexTrade(
        exec_id=exec_id,
        symbol=symbol,
        side=side,
        qty=qty,
        price=price,
        proceeds=proceeds,
        commission=commission,
        realized_pnl=realized,
        trade_date=t_day.isoformat() if t_day else "",
        time_iso=time_iso,
        ib_order_id=_int_safe(attrs.get("ibOrderID") or attrs.get("orderID")),
        exchange=(attrs.get("exchange") or "").strip(),
        sec_type=sec_type,
        currency=ccy,
        multiplier=mult,
        con_id=_int_safe(attrs.get("conid") or attrs.get("conId")),
        account_masked=acct_masked,
        contract_desc=contract_desc,
        fx_rate_to_base=fx_rate,
        has_exact_time=has_exact_time,
    )


def _mask_account_id(raw_acct: str) -> str:
    s = str(raw_acct or "").strip()
    if not s:
        return ""
    if "***" in s or s == "U00000000":
        return s
    return "***" if len(s) <= 4 else f"{s[:2]}***{s[-2:]}"


def _parse_flex_borrow_fee(attrs: dict[str, str], *, stmt_acct: str = "") -> FlexBorrowFee | None:
    symbol = (attrs.get("symbol") or "").strip().upper()
    vday = _parse_flex_date(attrs.get("valueDate") or attrs.get("reportDate"))
    raw_fee = _float(attrs.get("borrowFee") or attrs.get("totalBorrowFee"))
    if not symbol or vday is None or raw_fee is None or abs(raw_fee) <= 1e-9:
        return None
    ccy = (attrs.get("currency") or "USD").strip().upper() or "USD"
    fx_raw = _float(attrs.get("fxRateToBase"))
    fx_rate = 1.0 if (ccy == "USD" or fx_raw is None or fx_raw <= 0) else float(fx_raw)
    fee_usd = float(raw_fee) * fx_rate
    qty = abs(_float(attrs.get("quantity")) or 0.0)
    price = _float(attrs.get("price")) or 0.0
    rate = _float(attrs.get("borrowFeeRate")) or 0.0
    vstr = vday.isoformat()
    fee_key = f"{vstr}:{symbol}:{qty:g}:{fee_usd:.4f}"
    acct_masked = _mask_account_id(attrs.get("accountId") or attrs.get("acctAlias") or stmt_acct)
    return FlexBorrowFee(
        fee_key=fee_key,
        value_date=vstr,
        symbol=symbol,
        con_id=_int_safe(attrs.get("conid") or attrs.get("conId")),
        quantity=qty,
        price=price,
        fee_usd=fee_usd,
        fee_rate=rate,
        currency=ccy,
        account_masked=acct_masked,
    )


def _classify_dividend_cash_tx(type_str: str, desc_str: str, symbol: str) -> tuple[str, str] | None:
    t = (type_str or "").strip().lower()
    d = (desc_str or "").strip().lower()
    if "payment in lieu" in t or "pil" in t:
        return ("pil", "股息分红")
    if "dividend" in t:
        return ("dividend", "股息分红")
    if "withhold" in t and ("tax" in t or "div" in d or symbol):
        return ("withholding_tax", "股息预扣税")
    return None


def _parse_flex_dividend(
    attrs: dict[str, str],
    *,
    stmt_acct: str,
    ex_by_action: dict[str, str],
    ex_by_sym_pay: dict[tuple[str, str], str],
    fp_counter: Counter[str],
) -> FlexDividend | None:
    lod = (attrs.get("levelOfDetail") or "").strip().upper()
    if lod in {"SYMBOL_SUMMARY", "ASSET_SUMMARY", "SUMMARY"}:
        return None
    raw_type = attrs.get("type") or attrs.get("transactionType") or ""
    symbol = (attrs.get("symbol") or "").strip().upper()
    desc = (attrs.get("description") or "").strip()
    classified = _classify_dividend_cash_tx(raw_type, desc, symbol)
    if classified is None:
        return None
    tx_type, cat_zh = classified
    raw_amt = _float(attrs.get("amount"))
    if raw_amt is None or abs(raw_amt) <= 1e-9:
        return None
    report_d = _parse_flex_date(attrs.get("reportDate"))
    settle_d = _parse_flex_date(attrs.get("settleDate"))
    dt_d = _parse_flex_date(attrs.get("dateTime"))
    pay_d = settle_d or report_d or dt_d
    if pay_d is None:
        return None
    pay_iso = pay_d.isoformat()
    rep_iso = report_d.isoformat() if report_d else pay_iso
    con_id = _int_safe(attrs.get("conid") or attrs.get("conId"))
    ccy = (attrs.get("currency") or "USD").strip().upper() or "USD"
    fx_raw = _float(attrs.get("fxRateToBase"))
    if ccy == "USD":
        fx_rate: float | None = 1.0
        pending = False
        usd_amt = float(raw_amt)
    elif fx_raw is not None and fx_raw > 0:
        fx_rate = float(fx_raw)
        pending = False
        usd_amt = float(raw_amt) * fx_rate
    else:
        fx_rate = None
        pending = True
        usd_amt = 0.0
    acct_masked = _mask_account_id(attrs.get("accountId") or attrs.get("acctAlias") or stmt_acct)
    action_id = (attrs.get("actionID") or "").strip()
    tx_id = (attrs.get("transactionID") or "").strip()
    ex_d = _parse_flex_date(attrs.get("exDate"))
    ex_iso = ex_d.isoformat() if ex_d else (
        ex_by_action.get(action_id)
        or ex_by_sym_pay.get((symbol, pay_iso))
        or ""
    )
    desc_norm = " ".join(desc.upper().split())
    fp_raw = "|".join((
        acct_masked,
        rep_iso,
        settle_d.isoformat() if settle_d else "",
        (attrs.get("dateTime") or "").strip(),
        symbol,
        str(con_id),
        tx_type,
        ccy,
        f"{float(raw_amt):.6f}",
        desc_norm,
    ))
    fp_hash = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:16]
    fp_counter[fp_hash] += 1
    occ = fp_counter[fp_hash]
    fp_key = f"fp_{fp_hash}_{occ}"
    div_key = f"tx_{tx_id}" if tx_id else fp_key
    return FlexDividend(
        div_key=div_key,
        action_id=action_id,
        pay_date=pay_iso,
        ex_date=ex_iso,
        report_date=rep_iso,
        symbol=symbol,
        con_id=con_id,
        tx_type=tx_type,
        category_zh=cat_zh,
        description=desc,
        account_masked=acct_masked,
        currency=ccy,
        fx_rate=fx_rate,
        raw_amount=float(raw_amt),
        amount_usd=float(usd_amt),
        level_of_detail=lod or "DETAIL",
        pending_reconcile=pending,
        fingerprint=fp_key,
    )


def _float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _parse_flex_interest_cash(attrs: dict[str, str], *, stmt_acct: str, seen: Counter[str]) -> FlexInterestCash | None:
    desc = (attrs.get("description") or "").strip()
    if not is_interest_cash(attrs.get("type") or attrs.get("transactionType") or "", attrs.get("levelOfDetail") or "", desc):
        return None
    amount = _float(attrs.get("amount"))
    day = _parse_flex_date(attrs.get("reportDate") or attrs.get("settleDate") or attrs.get("dateTime"))
    if not amount or day is None:
        return None
    ccy = (attrs.get("currency") or "USD").strip().upper() or "USD"
    fx = 1.0 if ccy == "USD" else (_float(attrs.get("fxRateToBase")) or None)
    acct = _mask_account_id(attrs.get("accountId") or attrs.get("acctAlias") or stmt_acct)
    parts = (day.isoformat(), ccy, f"{amount:.6f}", desc.upper())
    return FlexInterestCash(
        interest_key=interest_cash_key((attrs.get("transactionID") or "").strip(), parts, seen),
        post_date=day.isoformat(),
        account_masked=acct,
        currency=ccy,
        fx_rate=fx,
        raw_amount=amount,
        amount_usd=amount * (fx or 0.0),
        description=desc,
    )


def _is_external_cash(type_str: str) -> bool:
    text = (type_str or "").lower()
    if any(x in text for x in ("dividend", "interest", "withhold", "commission", "fee", "tax")):
        return False
    return "deposit" in text or "withdraw" in text


def _walk(root: ET.Element):
    yield root
    for child in root:
        yield from _walk(child)


def parse_flex_response_status(xml_text: str) -> dict[str, Any]:
    """解析 SendRequest / 未就绪的 GetStatement 信封。"""
    text = (xml_text or "").strip()
    if not text:
        raise FlexError("error", "Flex 返回空响应")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise FlexError("error", f"Flex XML 无法解析：{exc.__class__.__name__}") from None
    status = ""
    ref = ""
    url = ""
    code = None
    message = ""
    for el in _walk(root):
        name = _local(el.tag)
        val = (el.text or "").strip()
        if name == "Status":
            status = val
        elif name == "ReferenceCode":
            ref = val
        elif name == "Url":
            url = val
        elif name == "ErrorCode":
            try:
                code = int(val)
            except ValueError:
                code = None
        elif name in {"ErrorMessage", "ErrorMsg"}:
            message = val
    return {
        "status": status,
        "reference_code": ref,
        "url": url,
        "error_code": code,
        "error_message": _safe_message(message),
    }


def parse_flex_statement(xml_text: str) -> FlexParseResult:
    text = (xml_text or "").strip()
    if not text:
        raise FlexError("error", "Flex 报表为空")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise FlexError("error", f"Flex 报表 XML 无法解析：{exc.__class__.__name__}") from None
    if _local(root.tag) == "FlexStatementResponse":
        envelope = parse_flex_response_status(text)
        kind = classify_flex_error(envelope["error_code"], envelope["error_message"])
        raise FlexError(
            kind,
            envelope["error_message"] or f"Flex 错误 {envelope['error_code']}",
            envelope["error_code"],
        )

    raw_real_accts: set[str] = set()
    for el in _walk(root):
        if _local(el.tag) == "FlexStatement":
            aid = str(el.attrib.get("accountId") or "").strip()
            if aid and aid != "U00000000" and "***" not in aid:
                raw_real_accts.add(aid)
    if len(raw_real_accts) > 1:
        raise FlexError("error", "暂不支持单份 Flex 报文导入多个 IBKR 账户，请保持单账户配置")

    ex_by_action: dict[str, str] = {}
    ex_by_sym_pay: dict[tuple[str, str], str] = {}
    for el in _walk(root):
        if _local(el.tag) in {"OpenDividendAccrual", "ChangeInDividendAccrual"}:
            ea = el.attrib
            ex_d = _parse_flex_date(ea.get("exDate"))
            if not ex_d:
                continue
            ex_s = ex_d.isoformat()
            act_id = (ea.get("actionID") or "").strip()
            if act_id:
                ex_by_action[act_id] = ex_s
            esym = (ea.get("symbol") or "").strip().upper()
            epay = _parse_flex_date(ea.get("payDate"))
            if esym and epay:
                ex_by_sym_pay[(esym, epay.isoformat())] = ex_s

    nav_map: dict[date, float] = {}
    flow_map: dict[date, float] = {}
    summary_flow_map: dict[date, float] = {}
    has_flow_detail = False
    trades_map: dict[str, FlexTrade] = {}
    borrow_map: dict[str, FlexBorrowFee] = {}
    split_map: dict[str, StockSplit] = {}
    div_map: dict[str, FlexDividend] = {}
    div_fp_counter: Counter[str] = Counter()
    interest_vouchers: dict[str, FlexInterestVoucher] = {}
    interest_cash: dict[str, FlexInterestCash] = {}
    interest_seen: Counter[str] = Counter()
    interest_base: dict[str, Any] | None = None
    interest_usd: dict[str, Any] | None = None
    from_date = None
    to_date = None
    generated_at = ""
    stmt_acct = ""
    has_cash_tx_section = False

    for el in _walk(root):
        name = _local(el.tag)
        attrs = el.attrib
        if name == "FlexStatement":
            from_date = _parse_flex_date(attrs.get("fromDate")) or from_date
            to_date = _parse_flex_date(attrs.get("toDate")) or to_date
            generated_at = str(attrs.get("whenGenerated") or generated_at)
            stmt_acct = str(attrs.get("accountId") or stmt_acct).strip()
        elif name == "CashTransactions":
            has_cash_tx_section = True
        elif name == "EquitySummaryByReportDateInBase":
            day = _parse_flex_date(attrs.get("reportDate"))
            total = _float(attrs.get("total"))
            if day and total is not None and total > 0:
                nav_map[day] = total
            dep = _float(attrs.get("depositsWithdrawals") or attrs.get("deposits"))
            if day and dep:
                flow_map[day] = flow_map.get(day, 0.0) + dep
        elif name == "ChangeInNAV":
            day = _parse_flex_date(attrs.get("reportDate"))
            ending = _float(attrs.get("endingValue") or (el.findtext("endingValue") if el.find("endingValue") is not None else None))
            if ending is None:
                for child in el:
                    if _local(child.tag) == "endingValue":
                        ending = _float(child.text)
            if day and ending is not None and ending > 0:
                nav_map.setdefault(day, ending)
            dep = _float(attrs.get("depositsWithdrawals"))
            if dep is None:
                for child in el:
                    if _local(child.tag) == "depositsWithdrawals":
                        dep = _float(child.text)
            if day and dep:
                flow_map[day] = flow_map.get(day, 0.0) + dep
        elif name == "CashTransaction":
            has_cash_tx_section = True
            t_type_raw = attrs.get("type") or attrs.get("transactionType") or ""
            if _is_external_cash(t_type_raw):
                day = _parse_flex_date(attrs.get("reportDate") or attrs.get("dateTime") or attrs.get("settleDate"))
                amount = _float(attrs.get("amount"))
                if day and amount:
                    # amount 是原币（如港币），净值是基础货币，要先换算
                    fx = _float(attrs.get("fxRateToBase")) or DEFAULT_FX.get(str(attrs.get("currency") or "USD").upper(), 1.0)
                    # 同一笔钱在报表里可能既有明细行又有汇总行：有明细就只算明细
                    is_summary = "SUMMARY" in (attrs.get("levelOfDetail") or "").upper()
                    has_flow_detail = has_flow_detail or not is_summary
                    target = summary_flow_map if is_summary else flow_map
                    target[day] = target.get(day, 0.0) + amount * fx
            elif (cash := _parse_flex_interest_cash(attrs, stmt_acct=stmt_acct, seen=interest_seen)) is not None:
                interest_cash[cash.interest_key] = cash
            else:
                div = _parse_flex_dividend(
                    attrs,
                    stmt_acct=stmt_acct,
                    ex_by_action=ex_by_action,
                    ex_by_sym_pay=ex_by_sym_pay,
                    fp_counter=div_fp_counter,
                )
                if div is not None:
                    div_map[div.div_key] = div
        elif name in {"Trade", "TradeConfirm"}:
            trade = _parse_flex_trade(attrs)
            if trade is not None:
                trades_map[trade.exec_id] = trade
        elif name == "CorporateAction":
            split = parse_split(attrs)
            if split is not None:
                split_map[split.key] = split
        elif name == "HardToBorrowDetail":
            bf = _parse_flex_borrow_fee(attrs, stmt_acct=stmt_acct)
            if bf is not None:
                borrow_map[bf.fee_key] = bf
        elif name == "InterestAccrualsCurrency":
            iccy = (attrs.get("currency") or "").strip().upper()
            raw_acc = _float(attrs.get("interestAccrued"))
            raw_rev = _float(attrs.get("accrualReversal"))
            accrued = raw_acc or 0.0
            reversal = raw_rev or 0.0
            ending = _float(attrs.get("endingAccrualBalance")) or 0.0
            f_d = _parse_flex_date(attrs.get("fromDate")) or from_date
            t_d = _parse_flex_date(attrs.get("toDate")) or to_date
            f_iso = f_d.isoformat() if f_d else ""
            t_iso = t_d.isoformat() if t_d else ""
            has_period = ((raw_acc is not None) or (raw_rev is not None)) and (abs(accrued) > 1e-9 or abs(reversal) > 1e-9)
            period_amt = (accrued + reversal) if has_period else ending
            rec = {
                "currency": iccy,
                "interest_accrued_usd": accrued,
                "accrual_reversal_usd": reversal,
                "ending_balance_usd": ending,
                "net_usd": ending if abs(ending) > 1e-9 else (accrued + reversal),
                "from_date": f_iso,
                "to_date": t_iso,
            }
            if iccy == "BASE_SUMMARY":
                interest_base = rec
            elif iccy == "USD":
                interest_usd = rec
            if iccy in {"BASE_SUMMARY", "USD"} and (abs(period_amt) > 1e-9 or abs(ending) > 1e-9) and t_iso:
                acct_m = _mask_account_id(attrs.get("accountId") or attrs.get("acctAlias") or stmt_acct)
                ikey = f"{acct_m or 'default'}|{iccy}|{f_iso or t_iso}|{t_iso}|{'P' if has_period else 'B'}"
                voucher = FlexInterestVoucher(
                    interest_key=ikey,
                    from_date=f_iso or t_iso,
                    to_date=t_iso,
                    post_date=t_iso,
                    account_masked=acct_m,
                    currency=iccy,
                    interest_accrued=accrued,
                    accrual_reversal=reversal,
                    ending_balance=ending,
                    amount_usd=float(period_amt),
                    is_period_accrual=has_period,
                    pending_reconcile=not has_period,
                )
                if iccy == "BASE_SUMMARY" or not any(v.currency == "BASE_SUMMARY" for v in interest_vouchers.values()):
                    if iccy == "BASE_SUMMARY":
                        interest_vouchers = {k: v for k, v in interest_vouchers.items() if v.currency != "USD"}
                    interest_vouchers[ikey] = voucher

    if not has_flow_detail:
        for day, amount in summary_flow_map.items():
            flow_map[day] = flow_map.get(day, 0.0) + amount
    nav = sorted(nav_map.items())
    flows = sorted((d, a) for d, a in flow_map.items() if abs(a) > 1e-9)
    if nav:
        from_date = from_date or nav[0][0]
        to_date = to_date or nav[-1][0]
    return FlexParseResult(
        nav=nav,
        flows=flows,
        from_date=from_date,
        to_date=to_date,
        generated_at=generated_at,
        raw_redacted=redact_account_ids(text),
        trades=tuple(trades_map.values()),
        borrow_fees=tuple(borrow_map.values()),
        splits=tuple(split_map.values()),
        dividends=tuple(div_map.values()),
        interest_vouchers=tuple(interest_vouchers.values()),
        interest_cash=tuple(interest_cash.values()),
        interest_summary=interest_base or interest_usd,
        has_cash_tx_section=has_cash_tx_section,
    )


class FlexClient:
    def __init__(
        self,
        token: str = "",
        query_id: str = "",
        *,
        timeout: float = 30.0,
        poll_sec: float = 5.0,
        poll_attempts: int = 8,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.token = (token or "").strip()
        self.query_id = (query_id or "").strip()
        self.timeout = float(timeout)
        self.poll_sec = max(0.0, float(poll_sec))
        self.poll_attempts = max(1, int(poll_attempts))
        self._http = http
        self._sleep = sleep

    def configured(self) -> bool:
        return bool(self.token and self.query_id)

    def status(self) -> dict:
        ready = self.configured()
        return {
            "enabled": ready,
            "configured": ready,
            "query_id": self.query_id,
            "has_token": bool(self.token),
            "note": "已配置 Flex，合天会按计划自动拉取。" if ready else "未配置 Flex token 或 Query ID，跳过拉取。",
        }

    def fetch(self) -> FlexParseResult:
        if not self.configured():
            raise FlexNotConfigured("Flex 未配置 token 或 query_id。")
        body = self._request(SEND_URL, {"t": self.token, "q": self.query_id, "v": "3"})
        if "<FlexQueryResponse" in body or "<FlexStatements" in body:
            return parse_flex_statement(body)
        envelope = parse_flex_response_status(body)
        if envelope["status"].lower() == "success" and envelope["reference_code"]:
            return self._get_statement(envelope["reference_code"], envelope["url"] or GET_URL)
        kind = classify_flex_error(envelope["error_code"], envelope["error_message"])
        raise FlexError(
            kind,
            envelope["error_message"] or f"Flex SendRequest 失败 {envelope['error_code']}",
            envelope["error_code"],
        )

    def _client(self) -> httpx.Client:
        if self._http is not None:
            return self._http
        return httpx.Client(timeout=self.timeout)

    def _request(self, url: str, params: dict[str, str]) -> str:
        own = self._http is None
        client = self._client()
        try:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            return resp.text or ""
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code if exc.response is not None else 0
            raise FlexError("network", f"Flex HTTP {code}") from None
        except httpx.HTTPError:
            raise FlexError("network", "Flex 网络失败") from None
        finally:
            if own:
                client.close()

    def _get_statement(self, reference: str, url: str) -> FlexParseResult:
        get_url = url or GET_URL
        last_err: FlexError | None = None
        for attempt in range(self.poll_attempts):
            params = {"t": self.token, "q": reference, "v": "3"}
            body = self._request(get_url, params)
            if "<FlexQueryResponse" in body or "<FlexStatements" in body:
                return parse_flex_statement(body)
            try:
                envelope = parse_flex_response_status(body)
            except FlexError as exc:
                last_err = exc
                break
            kind = classify_flex_error(envelope["error_code"], envelope["error_message"])
            err = FlexError(
                kind,
                envelope["error_message"] or f"Flex GetStatement 失败 {envelope['error_code']}",
                envelope["error_code"],
            )
            if kind == "retry" and attempt + 1 < self.poll_attempts:
                last_err = err
                if self.poll_sec > 0:
                    self._sleep(self.poll_sec)
                continue
            raise err
        if last_err:
            raise last_err
        raise FlexError("error", "Flex 报表未返回")


def mask_url(url: str) -> str:
    """测试/日志用：去掉 t= 令牌。"""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    qs.pop("t", None)
    return parsed._replace(query="&".join(f"{k}={v[0]}" for k, v in qs.items() if k != "t")).geturl()
