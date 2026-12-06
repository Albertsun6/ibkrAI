"""账户概览新卡片（#83）。不按币种存储，不标币种，各币种现金不出现。"""

from __future__ import annotations

import inspect
from pathlib import Path

from fastapi.testclient import TestClient

from ibkr_engine.account_cards import build_account_cards, card_catalog
from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_TAGS,
    DEFAULT_CUSHION_ORANGE,
    DEFAULT_CUSHION_RED,
    DEFAULT_CUSHION_YELLOW,
)
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.web.app import create_app
from ibkr_engine.web.push import snapshot_fingerprint

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "ibkr_engine" / "web" / "static"


def test_summary_callback_stays_tag_and_value_only():
    params = list(inspect.signature(IbapiBroker._on_account_summary).parameters)
    assert params == ["self", "tag", "value"]


def test_new_tags_are_scalars_and_pnl_path_is_unchanged(cfg):
    broker = IbapiBroker(cfg, session=object())
    broker._on_account_summary("UnrealizedPnL", 10)
    broker._on_account_summary("AvailableFunds", 100)
    broker._on_account_summary("UnrealizedPnL", 3)
    broker._on_account_summary("AvailableFunds", 40)
    broker._on_account_summary("CashBalance", 9)
    broker._on_account_summary("ExchangeRate", 7.8)
    broker._on_account_summary("BuyingPower", "n/a")
    broker._on_account_summary("LookAheadNextChange", 160000)
    broker._on_account_summary("NetLiquidation", 250000)
    pnl = broker.pnl()
    extra = broker.account_extra()
    assert pnl.unrealized_pnl == 3
    assert pnl.net_liquidation == 250000
    assert extra["AvailableFunds"] == 40
    assert extra["LookAheadNextChange"] == "160000"
    assert "UnrealizedPnL" not in extra
    assert "NetLiquidation" not in extra
    assert "CashBalance" not in extra
    assert "ExchangeRate" not in extra
    assert "BuyingPower" not in extra
    assert "SettledCash" in ACCOUNT_SUMMARY_TAGS
    assert "CashBalance" not in ACCOUNT_SUMMARY_TAGS
    assert "ExchangeRate" not in ACCOUNT_SUMMARY_TAGS
    assert "$LEDGER" not in ACCOUNT_SUMMARY_TAGS
    assert (DEFAULT_CUSHION_YELLOW, DEFAULT_CUSHION_ORANGE, DEFAULT_CUSHION_RED) == (0.05, 0.025, 0.0125)


def test_card_catalog_defaults_skip_currency():
    catalog = card_catalog()
    by_id = {row["id"]: row for row in catalog}
    assert set(by_id) >= {
        "nlv",
        "daily",
        "excess",
        "margin",
        "pending",
        "conn",
        "available_funds",
        "buying_power",
        "total_cash",
        "settled_cash",
        "stock_mv",
        "option_mv",
        "lookahead_excess",
        "sma",
        "day_trades",
    }
    assert "cash_by_ccy" not in by_id
    blob = " ".join(row["title"] for row in catalog)
    assert "各币种" not in blob
    assert "汇率" not in blob
    for card_id in (
        "nlv",
        "daily",
        "excess",
        "margin",
        "pending",
        "conn",
        "available_funds",
        "buying_power",
        "total_cash",
        "settled_cash",
        "stock_mv",
        "option_mv",
        "lookahead_excess",
    ):
        assert by_id[card_id]["default_on"] is True
    for card_id in ("sma", "dividends", "day_trades", "full_liquidity", "segment", "other_mv", "whatif_pm"):
        assert by_id[card_id]["default_on"] is False


def test_card_text_has_no_currency_suffix():
    cards = {row["id"]: row for row in build_account_cards({
        "AvailableFunds": 1500.5,
        "LookAheadExcessLiquidity": 800,
        "LookAheadNextChange": "160000",
        "NetDividend": 2.5,
        "AccruedDividend": 1.25,
        "DayTradesRemaining": -1,
        "DayTradesRemainingT+1": 3,
        "StockMarketValue": 10,
        "NetLiquidation-S": 20,
        "FuturesPNL": 4,
        "WhatIfPMEnabled": "false",
    })}
    assert cards["available_funds"]["primary"] == "1500.50"
    assert cards["available_funds"]["detail"] == ""
    assert "USD" not in cards["available_funds"]["primary"]
    assert cards["lookahead_excess"]["primary"] == "800.00"
    assert cards["lookahead_excess"]["detail"] == "生效 16:00:00"
    assert cards["dividends"]["primary"] == "2.50"
    assert cards["dividends"]["detail"] == "应计 1.25"
    assert cards["day_trades"]["primary"] == "-1"
    assert cards["day_trades"]["detail"] == "T+1 3"
    assert cards["settled_cash"]["primary"] == "—"
    assert cards["segment"]["primary"] == "20.00"
    assert "证券净值 20.00" in cards["segment"]["detail"]
    assert cards["other_mv"]["detail"].startswith("期货盈亏 4.00")
    assert cards["whatif_pm"]["primary"] == "false"
    joined = " ".join(row["primary"] + row["detail"] for row in cards.values())
    assert "USD" not in joined
    assert "HKD" not in joined
    assert "汇率" not in joined


def test_overview_page_renders_cards_and_keeps_old_copy(engine, fake):
    fake.set_account_extra(
        {
            "AvailableFunds": 1500.5,
            "BuyingPower": 6000,
            "TotalCashValue": 200,
            "SettledCash": 180,
            "StockMarketValue": 9000,
            "OptionMarketValue": 300,
            "LookAheadExcessLiquidity": 800,
            "LookAheadNextChange": "160000",
            "SMA": 12,
        }
    )
    engine.start()
    first = engine.snapshot()
    fake.set_account_extra({"AvailableFunds": 1, "SMA": 12})
    second = engine.snapshot()
    assert snapshot_fingerprint(first) != snapshot_fingerprint(second)

    client = TestClient(create_app(engine))
    # 指纹用例改过假数据，页面用单独一份，避免和上面的 1 混在一起。
    fake.set_account_extra(
        {
            "AvailableFunds": 1500.5,
            "BuyingPower": 6000,
            "TotalCashValue": 200,
            "SettledCash": 180,
            "StockMarketValue": 9000,
            "OptionMarketValue": 300,
            "LookAheadExcessLiquidity": 800,
            "LookAheadNextChange": "160000",
            "SMA": 12,
        }
    )
    page = client.get("/")
    assert page.status_code == 200
    overview = page.text.split('id="page-overview"', 1)[1].split('id="page-positions"', 1)[0]
    for title in ("可用资金", "购买力", "现金", "已结算现金", "股票市值", "期权市值", "预估超额流动性"):
        assert title in overview
    assert "1500.50" in overview
    assert "生效 16:00:00" in overview
    assert 'data-card="available_funds" data-default-on="1"' in overview
    assert 'data-card="sma" data-default-on="0" hidden' in overview
    assert "恢复默认" in overview
    assert 'id="overview-cards-open"' in overview
    assert "各币种" not in overview
    assert "汇率" not in overview
    assert "黄 5% / 橙 2.5% / 红 1.25%" in overview
    assert "超额流动性" in page.text
    js = (STATIC / "panel-render.js").read_text(encoding="utf-8")
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert "ibkr-overview-cards" in js
    assert "localStorage" in js
    assert ".card .num { font-family: var(--mono); font-size: 24px; }" in css
    assert "#page-overview .num" not in css
