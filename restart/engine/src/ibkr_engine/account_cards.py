"""账户概览上可勾选的卡片。

新数值和现有净值等 9 项同一条路：只按字段名留一份，不按币种分行，金额旁不标币种。
各币种现金、汇率不在这里。
"""

from __future__ import annotations

from dataclasses import dataclass

from ibkr_engine.glossary import t as _gt


@dataclass(frozen=True)
class Field:
    tag: str
    label: str = ""
    kind: str = "money"  # money | count | text | clock


@dataclass(frozen=True)
class CardSpec:
    id: str
    title: str
    priority: str  # high | medium | low
    default_on: bool
    fields: tuple[Field, ...]


# 页面上原来就有的六张。默认开。配置里和下面的新卡片一起勾。
CORE_CARDS: tuple[tuple[str, str], ...] = (
    ("nlv", _gt("account.nlv")),
    ("daily", _gt("account.daily_pnl")),
    ("excess", _gt("account.excess_liquidity")),
    ("margin", _gt("account.margin")),
    ("pending", _gt("account.pending_confirm")),
    ("conn", _gt("account.conn")),
)

CARD_SPECS: tuple[CardSpec, ...] = (
    # 高：#80 建议天天看的，去掉各币种现金和汇率。默认开。
    CardSpec("available_funds", _gt("account.card.available_funds"), "high", True, (Field("AvailableFunds"),)),
    CardSpec("buying_power", _gt("account.card.buying_power"), "high", True, (Field("BuyingPower"),)),
    CardSpec("total_cash", _gt("account.card.total_cash"), "high", True, (Field("TotalCashValue"),)),
    CardSpec("settled_cash", _gt("account.card.settled_cash"), "high", True, (Field("SettledCash"),)),
    CardSpec("stock_mv", _gt("account.card.stock_mv"), "high", True, (Field("StockMarketValue"),)),
    CardSpec("option_mv", _gt("account.card.option_mv"), "high", True, (Field("OptionMarketValue"),)),
    CardSpec(
        "lookahead_excess",
        _gt("account.card.lookahead_excess"),
        "high",
        True,
        (
            Field("LookAheadExcessLiquidity"),
            Field("LookAheadNextChange", "", "clock"),
        ),
    ),
    # 中：默认关。
    CardSpec("ewl", _gt("account.card.ewl"), "medium", False, (Field("EquityWithLoanValue"),)),
    CardSpec("gross_pos", _gt("account.card.gross_pos"), "medium", False, (Field("GrossPositionValue"),)),
    CardSpec("leverage", _gt("account.card.leverage"), "medium", False, (Field("Leverage-S"),)),
    CardSpec("lookahead_funds", _gt("account.card.lookahead_funds"), "medium", False, (Field("LookAheadAvailableFunds"),)),
    CardSpec(
        "lookahead_margin",
        _gt("account.card.lookahead_margin"),
        "medium",
        False,
        (
            Field("LookAheadInitMarginReq"),
            Field("LookAheadMaintMarginReq", "维持"),
        ),
    ),
    CardSpec(
        "post_exp",
        _gt("account.card.post_exp"),
        "medium",
        False,
        (
            Field("PostExpirationExcess"),
            Field("PostExpirationMargin", "保证金"),
        ),
    ),
    CardSpec("sma", _gt("account.card.sma"), "medium", False, (Field("SMA"),)),
    CardSpec("accrued_cash", _gt("account.card.accrued_cash"), "medium", False, (Field("AccruedCash"),)),
    CardSpec(
        "dividends",
        _gt("account.card.dividends"),
        "medium",
        False,
        (
            Field("NetDividend"),
            Field("AccruedDividend", "应计"),
        ),
    ),
    CardSpec(
        "regt",
        _gt("account.card.regt"),
        "medium",
        False,
        (
            Field("RegTEquity"),
            Field("RegTMargin", "保证金"),
        ),
    ),
    CardSpec("prev_ewl", _gt("account.card.prev_ewl"), "medium", False, (Field("PreviousDayEquityWithLoanValue"),)),
    # 低：默认关。没有单独 API 字段的项（隔夜、净值不确定度、外汇在途、净值曲线、持仓分布、通知）不做卡。
    CardSpec(
        "day_trades",
        _gt("account.card.day_trades"),
        "low",
        False,
        (
            Field("DayTradesRemaining", "", "count"),
            Field("DayTradesRemainingT+1", "T+1", "count"),
            Field("DayTradesRemainingT+2", "T+2", "count"),
            Field("DayTradesRemainingT+3", "T+3", "count"),
            Field("DayTradesRemainingT+4", "T+4", "count"),
        ),
    ),
    CardSpec(
        "full_liquidity",
        _gt("account.card.full_liquidity"),
        "low",
        False,
        (
            Field("FullExcessLiquidity"),
            Field("FullInitMarginReq", "初始"),
            Field("FullMaintMarginReq", "维持"),
            Field("FullAvailableFunds", "可用"),
        ),
    ),
    CardSpec(
        "segment",
        _gt("account.card.segment"),
        "low",
        False,
        (
            Field("NetLiquidation-S", "证券净值"),
            Field("NetLiquidation-C", "期货净值"),
            Field("ExcessLiquidity-S", "证券超额流动性"),
            Field("ExcessLiquidity-C", "期货超额流动性"),
            Field("AvailableFunds-S", "证券可用"),
            Field("AvailableFunds-C", "期货可用"),
            Field("InitMarginReq-S", "证券初始"),
            Field("InitMarginReq-C", "期货初始"),
            Field("MaintMarginReq-S", "证券维持"),
            Field("MaintMarginReq-C", "期货维持"),
        ),
    ),
    CardSpec(
        "other_mv",
        _gt("account.card.other_mv"),
        "low",
        False,
        (
            Field("FuturesPNL", "期货盈亏"),
            Field("FutureOptionValue", "期货期权"),
            Field("FundValue", "基金"),
            Field("MutualFundValue", "共同基金"),
            Field("MoneyMarketFundValue", "货币基金"),
            Field("CorporateBondValue", "企业债"),
            Field("TBondValue", "国债"),
            Field("TBillValue", "国库券"),
            Field("WarrantValue", "权证"),
        ),
    ),
    CardSpec("whatif_pm", _gt("account.card.whatif_pm"), "low", False, (Field("WhatIfPMEnabled", "", "text"),)),
)

ACCOUNT_TEXT_TAGS = frozenset(
    field.tag for spec in CARD_SPECS for field in spec.fields if field.kind in {"text", "clock"}
)
ACCOUNT_NUMBER_TAGS = frozenset(
    field.tag for spec in CARD_SPECS for field in spec.fields if field.kind not in {"text", "clock"}
)


def card_catalog() -> list[dict]:
    rows = [
        {"id": card_id, "title": title, "priority": "core", "default_on": True}
        for card_id, title in CORE_CARDS
    ]
    for spec in CARD_SPECS:
        rows.append(
            {
                "id": spec.id,
                "title": spec.title,
                "priority": spec.priority,
                "default_on": spec.default_on,
            }
        )
    return rows


def build_account_cards(extra: dict | None) -> list[dict]:
    data = extra or {}
    out: list[dict] = []
    for spec in CARD_SPECS:
        primary, detail = _render(spec, data)
        out.append(
            {
                "id": spec.id,
                "title": spec.title,
                "priority": spec.priority,
                "default_on": spec.default_on,
                "primary": primary,
                "detail": detail,
            }
        )
    return out


def _render(spec: CardSpec, extra: dict) -> tuple[str, str]:
    formatted = [(field, _format_field(field, extra)) for field in spec.fields]
    if spec.id == "dividends":
        return _dividends(formatted)
    if spec.id in {"segment", "other_mv"}:
        return _labeled_list(formatted)
    primary_field, primary_val = formatted[0]
    primary = primary_val if primary_val is not None else "—"
    bits: list[str] = []
    for field, val in formatted:
        if val is None:
            continue
        if field.kind == "clock":
            bits.append(f"生效 {val}")
            continue
        if field is primary_field:
            continue
        bits.append(f"{field.label} {val}".strip() if field.label else val)
    return primary, " · ".join(bits)


def _dividends(formatted: list[tuple[Field, str | None]]) -> tuple[str, str]:
    by_tag = {field.tag: val for field, val in formatted}
    net = by_tag.get("NetDividend")
    accrued = by_tag.get("AccruedDividend")
    if net and accrued:
        return net, f"应计 {accrued}"
    if net:
        return net, ""
    if accrued:
        return accrued, ""
    return "—", ""


def _labeled_list(formatted: list[tuple[Field, str | None]]) -> tuple[str, str]:
    present = [(field, val) for field, val in formatted if val is not None]
    if not present:
        return "—", ""
    bits = [f"{field.label} {val}".strip() if field.label else val for field, val in present]
    return present[0][1], " · ".join(bits)


def _format_field(field: Field, extra: dict) -> str | None:
    raw = extra.get(field.tag)
    if field.kind == "clock":
        return _clock(raw)
    if field.kind == "text":
        text = str(raw or "").strip()
        return text or None
    if field.kind == "count":
        return _count(raw)
    return _money(raw)


def _money(value: object) -> str | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return f"{number:.2f}"


def _count(value: object) -> str | None:
    text = _money(value)
    if text is None:
        return None
    number = float(value)  # type: ignore[arg-type]
    if number == int(number) and abs(number) < 1e9:
        return str(int(number))
    return text


def _clock(raw: object) -> str | None:
    text = str(raw or "").strip()
    if text.endswith(".0") and text[:-2].lstrip("-").isdigit():
        text = text[:-2]
    if not text:
        return None
    if text.isdigit() and 1 <= len(text) <= 6:
        digits = text.zfill(6)
        hh, mm, ss = int(digits[0:2]), int(digits[2:4]), int(digits[4:6])
        if hh < 24 and mm < 60 and ss < 60:
            return f"{hh:02d}:{mm:02d}:{ss:02d}"
    return text
