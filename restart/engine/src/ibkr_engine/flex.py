"""H01 Flex Web Service v3：SendRequest → 轮询 GetStatement → 解析按日净值。

令牌只出现在 HTTP 查询参数里，不写日志、不写磁盘、不进返回值。
"""

from __future__ import annotations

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
    interest_summary: dict[str, Any] | None = None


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


def _parse_flex_borrow_fee(attrs: dict[str, str]) -> FlexBorrowFee | None:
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
    )


def _float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return None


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

    nav_map: dict[date, float] = {}
    flow_map: dict[date, float] = {}
    trades_map: dict[str, FlexTrade] = {}
    borrow_map: dict[str, FlexBorrowFee] = {}
    interest_base: dict[str, Any] | None = None
    interest_usd: dict[str, Any] | None = None
    from_date = None
    to_date = None
    generated_at = ""

    for el in _walk(root):
        name = _local(el.tag)
        attrs = el.attrib
        if name == "FlexStatement":
            from_date = _parse_flex_date(attrs.get("fromDate")) or from_date
            to_date = _parse_flex_date(attrs.get("toDate")) or to_date
            generated_at = str(attrs.get("whenGenerated") or generated_at)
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
            if not _is_external_cash(attrs.get("type") or attrs.get("transactionType") or ""):
                continue
            day = _parse_flex_date(attrs.get("reportDate") or attrs.get("dateTime") or attrs.get("settleDate"))
            amount = _float(attrs.get("amount"))
            if day and amount:
                flow_map[day] = flow_map.get(day, 0.0) + amount
        elif name in {"Trade", "TradeConfirm"}:
            trade = _parse_flex_trade(attrs)
            if trade is not None:
                trades_map[trade.exec_id] = trade
        elif name == "HardToBorrowDetail":
            bf = _parse_flex_borrow_fee(attrs)
            if bf is not None:
                borrow_map[bf.fee_key] = bf
        elif name == "InterestAccrualsCurrency":
            iccy = (attrs.get("currency") or "").strip().upper()
            accrued = _float(attrs.get("interestAccrued")) or 0.0
            reversal = _float(attrs.get("accrualReversal")) or 0.0
            ending = _float(attrs.get("endingAccrualBalance")) or 0.0
            f_d = _parse_flex_date(attrs.get("fromDate"))
            t_d = _parse_flex_date(attrs.get("toDate"))
            rec = {
                "currency": iccy,
                "interest_accrued_usd": accrued,
                "accrual_reversal_usd": reversal,
                "ending_balance_usd": ending,
                "net_usd": ending if abs(ending) > 1e-9 else (accrued + reversal),
                "from_date": f_d.isoformat() if f_d else "",
                "to_date": t_d.isoformat() if t_d else "",
            }
            if iccy == "BASE_SUMMARY":
                interest_base = rec
            elif iccy == "USD":
                interest_usd = rec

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
        interest_summary=interest_base or interest_usd,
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
