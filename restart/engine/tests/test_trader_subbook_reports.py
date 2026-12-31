"""双人分账报告测试：切归属绝不改变总账、防假做空、借券费按卖空分配、美东交易日与结算台账。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import pytest

from ibkr_engine.flex import parse_flex_statement
from ibkr_engine.models import ObservedExecution
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.trader_reports import infer_us_trade_date
from ibkr_engine.web.app import create_app

# 这组用例测的是两人分账，用拆分前老库的默认值。
pytestmark = pytest.mark.usefixtures("two_person_ledger")


def _csrf_headers(engine) -> dict[str, str]:
    return {"Origin": "http://testserver", "X-CSRF-Token": panel_csrf_token(engine)}


def test_us_trade_date_rollover_on_overnight_and_weekend():
    assert infer_us_trade_date({"utc_ts": "2026-12-04T01:06:07+00:00"}) == "2026-12-04"
    assert infer_us_trade_date({"utc_ts": "2026-12-04T20:30:00+00:00"}) == "2026-12-04"
    assert infer_us_trade_date({"utc_ts": "2026-12-05T01:15:00+00:00"}) == "2026-12-07"
    assert infer_us_trade_date({"trade_date": "2026-11-27", "utc_ts": "2026-11-28T02:00:00+00:00"}) == "2026-11-27"


def test_switching_trader_preserves_total_and_never_creates_fake_short(engine):
    xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement fromDate="20261101" toDate="20261204" whenGenerated="20261205;080000">
          <Trades>
            <Trade ibExecID="me_hk_buy" ibOrderID="101" symbol="2800" buySell="BUY" quantity="1000"
                   tradePrice="25.0" ibCommission="-20.0" fifoPnlRealized="0" tradeDate="20261110"
                   dateTime="20261110;010000" assetCategory="STK" currency="HKD" fxRateToBase="0.128" />
            <Trade ibExecID="me_hk_sell" ibOrderID="102" symbol="2800" buySell="SELL" quantity="-1000"
                   tradePrice="26.0" ibCommission="-20.0" fifoPnlRealized="960.0" tradeDate="20261115"
                   dateTime="20261115;020000" assetCategory="STK" currency="HKD" fxRateToBase="0.128" />
          </Trades>
          <HardToBorrowDetails>
            <HardToBorrowDetail symbol="SNDK" valueDate="20261129" quantity="200" price="100"
                                borrowFee="-12.0" borrowFeeRate="0.5" currency="USD" fxRateToBase="1" />
          </HardToBorrowDetails>
          <CashTransactions>
            <CashTransaction levelOfDetail="DETAIL" type="Broker Interest Paid" reportDate="20261203" amount="-8.0"
                             currency="USD" transactionID="INT1" description="USD DEBIT INT" />
          </CashTransactions>
          <InterestAccruals>
            <InterestAccrualsCurrency currency="BASE_SUMMARY" fromDate="20261101" toDate="20261204"
                                      interestAccrued="-10.0" accrualReversal="2.0" endingAccrualBalance="-8.0" />
          </InterestAccruals>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    parsed = parse_flex_statement(xml)
    engine._apply_flex_trades(parsed.trades)
    engine._apply_flex_extras(parsed)

    # 模拟缺失早盘买单的平多卖单 + 后续正常买入（realized_pnl=0 绝不能被错算成「平空」！）
    execs = [
        ObservedExecution("e_sld_miss", 201, "SNDK", "SLD", 300, 103.45, datetime(2026, 12, 4, 17, 2, tzinfo=timezone.utc), commission=1.36, realized_pnl=1639.13, currency="USD", sec_type="STK", trade_date="2026-12-04"),
        ObservedExecution("e_bot_new", 202, "SNDK", "BOT", 300, 102.60, datetime(2026, 12, 4, 17, 35, tzinfo=timezone.utc), commission=0.72, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-04"),
        ObservedExecution("e_sld_close", 203, "SNDK", "SLD", 300, 105.90, datetime(2026, 12, 4, 19, 17, tzinfo=timezone.utc), commission=1.38, realized_pnl=887.90, currency="USD", sec_type="STK", trade_date="2026-12-04"),
        # 11-28 ~ 11-30 空头（承担 11-29 借券费 -12）
        ObservedExecution("e_short_open", 204, "SNDK", "SLD", 200, 110.0, datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-11-28"),
        ObservedExecution("e_short_cov", 205, "SNDK", "BOT", 200, 108.0, datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=398.0, currency="USD", sec_type="STK", trade_date="2026-11-30"),
    ]
    for ex in execs:
        engine.store.observe_execution(ex)

    client = TestClient(create_app(engine))
    r0 = client.get("/api/reports/subbook").json()
    assert r0["ok"] is True
    assert r0["active_trader"] == "partner"
    assert r0["start_date"] == "2026-11-27"
    # 12-04 的 e_bot_new (realized_pnl=0) 绝不被错算为平空；12-04 两张平多单各成 1 行 300 股（合计 +2527.03）
    total_before = round(r0["cards"]["all"]["net_pnl_usd"], 2)
    assert total_before == round(1639.13 + 887.90 + 398.0 - 12.0, 2)
    assert round(r0["cards"]["partner"]["net_pnl_usd"], 2) == total_before
    assert round(r0["margin_interest"]["net_usd"], 2) == -8.0

    # 把 12-04 的 SNDK 两行切给「我」-> 合计必须纹丝不动，且 合作 + 我 == 合计！
    rts_1204 = [rt for rt in r0["round_trips"] if rt["trade_date"] == "2026-12-04"]
    assert [rt["qty"] for rt in rts_1204] == [300.0, 300.0]
    sw = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "exec", "id": eid} for rt in rts_1204 for eid in rt["switch_exec_ids"]], "owner_id": "me"},
        headers=_csrf_headers(engine),
    ).json()
    assert sw["ok"] is True

    r1 = client.get("/api/reports/subbook").json()
    assert round(r1["cards"]["all"]["net_pnl_usd"], 2) == total_before
    assert round(r1["cards"]["partner"]["net_pnl_usd"] + r1["cards"]["me"]["net_pnl_usd"], 2) == total_before
    assert round(r1["cards"]["me"]["net_pnl_usd"], 2) == round(1639.13 + 887.90, 2)
    assert round(r1["cards"]["partner"]["net_pnl_usd"], 2) == round(398.0 - 12.0, 2)

    # 11-15 港股 2800 默认归「我」，按 0.128 折算 USD：960 * 0.128 = 122.88
    r_hk = client.get("/api/reports/subbook?start=2026-11-01&end=2026-11-20&trader=me").json()
    assert round(r_hk["cards"]["me"]["net_pnl_usd"], 2) == 122.88

    # 利润结算台账（现行走 /api/bookkeeping/entries kind=payout）
    st = client.post(
        "/api/bookkeeping/entries",
        json={"entry_date": "2026-12-01", "kind": "payout", "category": "利润分配", "person_id": "partner", "currency": "USD", "raw_amount": 200, "note": "结算"},
        headers=_csrf_headers(engine),
    ).json()
    assert st["ok"] is True
    r2 = client.get("/api/reports/subbook").json()
    assert round(r2["cards"]["partner"]["unsettled_usd"], 2) == round(386.0 - 200.0, 2)

    # CSV 导出（报告 & 成交记录）
    csv_resp = client.get("/api/reports/subbook.csv")
    assert csv_resp.status_code == 200
    assert csv_resp.text.startswith("\ufeff编号,日期,股票,名称,买均价,卖均价,数量,佣金,盈亏,归属")

    fills_csv = client.get("/api/reports/fills.csv")
    assert fills_csv.status_code == 200
    assert fills_csv.text.startswith("\ufeff编号,美东交易日,时间(香港),股票,名称,方向,数量,成交价,成交额,佣金,券商盈亏,来源,归属")
    assert len(r0["fills"]) == 5

    # 融资利息归「我」单独列示，不侵占「合作」待结
    assert r0["margin_interest"]["trader_id"] == "me"
    assert round(r0["cards"]["me"]["margin_interest_usd"], 2) == -8.0
    assert round(r0["cards"]["partner"]["margin_interest_usd"], 2) == 0.0


def test_positions_standalone_ibkr_to_me_and_reconcile_states(engine, monkeypatch):
    from datetime import date
    from ibkr_engine.models import Position

    # 1. 实时先采一笔 e_live_1 (无 trade_date -> 实时·待核)，另一笔 e_live_2 稍后被 Flex 校验盖章 (-> 已对账)
    engine.store.observe_execution(
        ObservedExecution(
            "e_live_1", 301, "ANT", "BOT", 300, 122.21,
            datetime(2026, 12, 4, 18, 6, tzinfo=timezone.utc),
            commission=0.72, realized_pnl=0.0, currency="USD", sec_type="STK", order_ref="33131651",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            "e_live_2", 302, "SNDK", "SLD", 100, 100.0,
            datetime(2026, 12, 3, 16, 5, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=250.0, currency="USD", sec_type="STK", order_ref="74686398",
        )
    )
    # Flex 日结对账单到达：核验 e_live_2，并补齐网关断线漏单 e_flex_miss
    flex_xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement fromDate="20261201" toDate="20261203" whenGenerated="20261204;080000">
          <Trades>
            <Trade ibExecID="e_live_2" ibOrderID="302" symbol="SNDK" buySell="SELL" quantity="-100"
                   tradePrice="100.0" ibCommission="-1.0" fifoPnlRealized="250.0" tradeDate="20261203"
                   dateTime="20261203;110500" assetCategory="STK" currency="USD" fxRateToBase="1" />
            <Trade ibExecID="e_flex_miss" ibOrderID="303" symbol="ANT" buySell="SELL" quantity="-100"
                   tradePrice="118.0" ibCommission="-1.0" fifoPnlRealized="180.0" tradeDate="20261202"
                   dateTime="20261202;155900" assetCategory="STK" currency="USD" fxRateToBase="1" />
          </Trades>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    parsed = parse_flex_statement(flex_xml)
    engine._apply_flex_trades(parsed.trades)

    # 2. 注入 3 只实盘持仓：ANT (有开仓单), CRWV (漏开仓单无 exec_id), IBKR (碎股，默认归「我」)
    engine.broker.connect()
    engine.broker.set_positions(
        [
            Position(symbol="ANT", con_id=1, qty=300.0, avg_cost=122.21, market_price=125.04, unrealized_pnl=848.28),
            Position(symbol="CRWV", con_id=2, qty=600.0, avg_cost=50.87, market_price=46.46, unrealized_pnl=-2647.44),
            Position(symbol="IBKR", con_id=3, qty=3.9862, avg_cost=89.93, market_price=74.45, unrealized_pnl=-61.71),
        ]
    )

    client = TestClient(create_app(engine))
    rep = client.get("/api/reports/subbook?trader=all").json()
    assert rep["ok"] is True

    # 对账三态校验
    fills_by_sym_dt = {(f["symbol"], f["trade_date"]): f for f in rep["fills"]}
    assert fills_by_sym_dt[("ANT", "2026-12-04")]["source_zh"] == "实时·待核"
    assert fills_by_sym_dt[("ANT", "2026-12-04")]["reconciled"] is False
    assert fills_by_sym_dt[("SNDK", "2026-12-03")]["source_zh"] == "已对账"
    assert fills_by_sym_dt[("SNDK", "2026-12-03")]["reconciled"] is True
    assert fills_by_sym_dt[("ANT", "2026-12-02")]["source_zh"] == "Flex补齐"
    assert fills_by_sym_dt[("ANT", "2026-12-02")]["reconciled"] is True

    # 持仓独立列表：3 只全齐，IBKR 归「我」，ANT 与 CRWV 默认归「合作」，合计浮盈严丝合缝
    lots = {x["symbol"]: x for x in rep["open_lots"]}
    assert set(lots.keys()) == {"ANT", "CRWV", "IBKR"}
    assert lots["IBKR"]["trader_id"] == "me"
    assert lots["CRWV"]["trader_id"] == "partner"
    assert round(rep["cards"]["me"]["unrealized_pnl_usd"], 2) == -61.71
    assert round(rep["cards"]["partner"]["unrealized_pnl_usd"], 2) == round(848.28 - 2647.44, 2)
    assert round(rep["cards"]["all"]["unrealized_pnl_usd"], 2) == round(848.28 - 2647.44 - 61.71, 2)

    # 无 exec_id 的 CRWV 也能一键切给「我」，且总浮盈恒等不变（现行走 /api/bookkeeping/entries/batch-owner 或 traders/config position_override）
    sw_pos = client.put(
        "/api/reports/traders/config",
        json={"position_override": {"symbol": "CRWV", "trader_id": "me"}},
        headers=_csrf_headers(engine),
    ).json()
    assert sw_pos["ok"] is True
    rep2 = client.get("/api/reports/subbook?trader=all").json()
    lots2 = {x["symbol"]: x for x in rep2["open_lots"]}
    assert lots2["CRWV"]["trader_id"] == "me"
    assert round(rep2["cards"]["me"]["unrealized_pnl_usd"], 2) == round(-2647.44 - 61.71, 2)
    assert round(rep2["cards"]["partner"]["unrealized_pnl_usd"], 2) == 848.28
    assert round(
        rep2["cards"]["partner"]["unrealized_pnl_usd"] + rep2["cards"]["me"]["unrealized_pnl_usd"], 2
    ) == round(rep2["cards"]["all"]["unrealized_pnl_usd"], 2)

    # 持仓 CSV 导出与双 Flex Query ID 配置保存
    pos_csv = client.get("/api/reports/positions.csv?trader=all")
    assert pos_csv.status_code == 200
    assert pos_csv.text.startswith("\ufeff编号,股票,名称,方向,数量,成本价,现价,市值,浮盈,浮盈%,开仓日,来源,归属")
    assert "IBKR" in pos_csv.text and "CRWV" in pos_csv.text

    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    cfg_put = client.put(
        "/api/reports/traders/config",
        json={"flex_query_id": "1729877", "trade_confirm_query_id": "2888999"},
        headers=_csrf_headers(engine),
    ).json()
    assert cfg_put["ok"] is True
    rep3 = client.get("/api/reports/subbook").json()
    assert rep3["flex_meta"]["query_id"] == "1729877"
    assert rep3["flex_meta"]["trade_confirm_query_id"] == "2888999"

    # 周六美东应追周五日结对账单
    assert engine._expected_flex_cov_day(date(2026, 12, 5)) == "2026-12-04"
