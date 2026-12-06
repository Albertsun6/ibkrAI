"""IBKR Flex Web Service v3 客户端（只读报表）。

官方文档：
- 生成报表 SendRequest：https://www.interactivebrokers.com/docs/web-api/flex-web-service/using-flex-web-service/generate-the-report
  GET https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/SendRequest?t={token}&q={queryId}&v=3
  成功返回 <Status>Success</Status> 和 <ReferenceCode>；返回里的 <Url> 应忽略；失败返回 <Status>Fail</Status> 和 <ErrorMessage>。
  限速：每秒 1 次、每分钟最多 10 次。
- 取回报表 GetStatement（Client Portal 配置说明）：https://www.ibkrguides.com/clientportal/performanceandstatements/flex3.htm
  GET https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement?t={token}&q={referenceCode}&v=3
  程序调用需要设置 User-Agent 请求头。
- 错误码：https://ibkrguides.com/adminportal/performanceandstatements/flex3error.htm
  （1019 报表生成中、1018 请求太频繁、1001/1004/1009/1021 稍后重试，属于可重试；1012 token 过期、1015 token 无效、1014 query 无效等不可重试）
- Open Positions 字段：https://www.ibkrguides.com/reportingreference/reportguide/open%20positionsfq.htm
  XML 属性名（Activity Flex Query 的 XML 输出）：symbol, assetCategory, position, multiplier, markPrice,
  costBasisPrice, currency, expiry, strike, putCall, underlyingSymbol, reportDate
峰哥需要在 Client Portal 建一个只含 Open Positions 的 Activity Flex Query（格式选 XML），并开启 Flex Web Service 拿 token。
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from typing import Any, Callable

BASE = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService"
SEND_URL = f"{BASE}/SendRequest"
GET_URL = f"{BASE}/GetStatement"
USER_AGENT = "FenggeHoldingsReader/1.0 (read-only; python)"
RETRYABLE = {"1001", "1004", "1005", "1006", "1007", "1008", "1009", "1018", "1019", "1021"}

Transport = Callable[[str, dict[str, str]], str]


class FlexError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"Flex 错误 {code}：{message}")
        self.code = code
        self.message = message


def _httpx_get(url: str, params: dict[str, str]) -> str:
    import httpx

    resp = httpx.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
    resp.raise_for_status()
    return resp.text


def _parse_status(xml_text: str) -> tuple[str, str, str, str]:
    root = ET.fromstring(xml_text)
    return (
        (root.findtext("Status") or "").strip(),
        (root.findtext("ReferenceCode") or "").strip(),
        (root.findtext("ErrorCode") or "").strip(),
        (root.findtext("ErrorMessage") or "").strip(),
    )


class FlexClient:
    def __init__(self, token: str, query_id: str, *, transport: Transport | None = None,
                 sleep: Callable[[float], None] = time.sleep, max_tries: int = 8, wait_seconds: float = 5) -> None:
        if not token or not query_id:
            raise ValueError("Flex token 和 query id 都不能为空")
        self.token = token
        self.query_id = query_id
        self.transport = transport or _httpx_get
        self.sleep = sleep
        self.max_tries = max_tries
        self.wait_seconds = wait_seconds

    def send_request(self) -> str:
        text = self.transport(SEND_URL, {"t": self.token, "q": self.query_id, "v": "3"})
        status, ref, code, msg = _parse_status(text)
        if status != "Success" or not ref:
            raise FlexError(code or "?", msg or "SendRequest 失败")
        return ref

    def get_statement(self, reference_code: str) -> str:
        last: FlexError | None = None
        for attempt in range(self.max_tries):
            if attempt:
                self.sleep(self.wait_seconds)
            text = self.transport(GET_URL, {"t": self.token, "q": reference_code, "v": "3"})
            if "<FlexQueryResponse" in text:
                return text
            _, _, code, msg = _parse_status(text)
            last = FlexError(code or "?", msg or "GetStatement 返回了未知内容")
            if code not in RETRYABLE:
                raise last
        raise last or FlexError("?", "报表一直没生成好")

    def fetch_positions_xml(self) -> str:
        ref = self.send_request()
        self.sleep(2)
        return self.get_statement(ref)


def _num(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _date(value: str | None) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    digits = v.replace("-", "").replace("/", "")[:8]
    if len(digits) == 8 and digits.isdigit():
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return v


def parse_open_positions(xml_text: str) -> tuple[list[dict[str, Any]], str | None]:
    """把 FlexQueryResponse 里的 OpenPosition 解析成快照条目。不保留账户号。"""
    root = ET.fromstring(xml_text)
    positions: list[dict[str, Any]] = []
    as_of: str | None = None
    for el in root.iter("OpenPosition"):
        a = el.attrib
        # 汇总行（levelOfDetail=SUMMARY 以外的明细行）只取 SUMMARY 或未标注的
        level = (a.get("levelOfDetail") or "SUMMARY").upper()
        if level not in {"SUMMARY", ""}:
            continue
        cat = (a.get("assetCategory") or "").upper()
        asset = "stock" if cat == "STK" else "option" if cat == "OPT" else (cat.lower() or "other")
        symbol = (a.get("symbol") or "").strip()
        underlying = (a.get("underlyingSymbol") or "").strip() or symbol.split(" ")[0]
        as_of = as_of or _date(a.get("reportDate"))
        positions.append(
            {
                "symbol": symbol,
                "underlying": underlying.upper(),
                "asset_type": asset,
                "qty": _num(a.get("position")) or 0.0,
                "multiplier": _num(a.get("multiplier")) or (100.0 if asset == "option" else 1.0),
                "expiry": _date(a.get("expiry")),
                "strike": _num(a.get("strike")),
                "right": ((a.get("putCall") or "").strip().upper()[:1] or None),
                "mark_price": _num(a.get("markPrice")),
                "cost_basis_price": _num(a.get("costBasisPrice")),
                "currency": a.get("currency") or "USD",
            }
        )
    return positions, as_of
