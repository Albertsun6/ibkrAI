"""ADR-0024 (v11) 报告/历史/记账三合一全栈回归与先红后绿验收测试。"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.db import transaction
from ibkr_engine.flex import FlexError, parse_flex_statement
from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.web.app import create_app

# 这组用例测的是两人分账，用拆分前老库的默认值。
pytestmark = pytest.mark.usefixtures("two_person_ledger")


def _csrf_headers(engine) -> dict[str, str]:
    tok = panel_csrf_token(engine)
    return {
        "Origin": "http://testserver",
        "X-CSRF-Token": tok,
        "Content-Type": "application/json",
    }


def test_db_transaction_savepoint_prevents_partial_commit(engine) -> None:
    """嵌套 transaction() 必须通过 SAVEPOINT 保持最外层原子提交，内层正常退出不得提前提交外层变更。"""
    with pytest.raises(RuntimeError, match="boom"):
        with transaction(engine.store.conn):
            engine.store.conn.execute(
                "INSERT INTO engine_meta(key, value) VALUES ('tx_outer', '1')"
            )
            with transaction(engine.store.conn):
                engine.store.conn.execute(
                    "INSERT INTO engine_meta(key, value) VALUES ('tx_inner', '1')"
                )
            raise RuntimeError("boom")
    assert engine.store.get_meta("tx_outer", "") == ""
    assert engine.store.get_meta("tx_inner", "") == ""


def test_flex_dividends_action_id_summary_nav_only_and_v2_hydration(engine, monkeypatch) -> None:
    """同 actionID 股息+预扣税不互吞、跳过 SUMMARY、NAV-only 不误删分红、无 fx_rate 标待核、多账户拒收、v2 回填 last.xml。"""
    monkeypatch.setattr(engine, "cfg", replace(engine.cfg, account_mode="live"))
    multi_xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement accountId="DU0000000" fromDate="20261201" toDate="20261205" />
        <FlexStatement accountId="DU00000000" fromDate="20261201" toDate="20261205" />
      </FlexStatements>
    </FlexQueryResponse>
    """
    with pytest.raises(FlexError):
        parse_flex_statement(multi_xml)

    xml_main = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210" whenGenerated="20261211;080000">
          <OpenDividendAccruals>
            <OpenDividendAccrual symbol="AAPL" conid="265598" exDate="20261202" payDate="20261208" actionID="9001" grossRate="0.25" currency="USD" />
          </OpenDividendAccruals>
          <CashTransactions>
            <CashTransaction levelOfDetail="SUMMARY" type="Dividends" symbol="AAPL" conid="265598" reportDate="20261208" settleDate="20261208" dateTime="20261208;093000" amount="25.00" currency="USD" fxRateToBase="1" actionID="9001" transactionID="TX_SUMMARY_SKIP" />
            <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="AAPL" conid="265598" reportDate="20261208" settleDate="20261208" dateTime="20261208;093000" amount="25.00" currency="USD" fxRateToBase="1" actionID="9001" transactionID="TX_DIV_1" description="AAPL CASH DIVIDEND" />
            <CashTransaction levelOfDetail="DETAIL" type="Withholding Tax" symbol="AAPL" conid="265598" reportDate="20261208" settleDate="20261208" dateTime="20261208;093000" amount="-3.75" currency="USD" fxRateToBase="1" actionID="9001" transactionID="TX_TAX_1" description="AAPL WITHHOLDING TAX" />
            <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="700" conid="9999" reportDate="20261209" settleDate="20261209" dateTime="20261209;093000" amount="100.0" currency="HKD" actionID="9002" transactionID="TX_HKD_NOFX" description="TENCENT DIV NO FX" />
          </CashTransactions>
          <InterestAccruals>
            <InterestAccrualsCurrency currency="USD" fromDate="20261201" toDate="20261205" interestAccrued="-5.0" accrualReversal="0" endingAccrualBalance="-5.0" />
          </InterestAccruals>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    flex_dir = engine.cfg.data_dir / "flex"
    flex_dir.mkdir(parents=True, exist_ok=True)
    (flex_dir / "last.xml").write_text(xml_main, encoding="utf-8")
    engine.store.set_meta("flex.subbook_v1_mtime", str((flex_dir / "last.xml").stat().st_mtime_ns))

    engine._hydrate_local_flex_if_needed()
    divs = engine.store.list_flex_dividends()
    div_keys = {d["div_key"]: d for d in divs}
    assert "tx_TX_DIV_1" in div_keys
    assert "tx_TX_TAX_1" in div_keys
    assert "tx_TX_SUMMARY_SKIP" not in div_keys
    assert div_keys["tx_TX_DIV_1"]["ex_date"] == "2026-12-02"
    assert round(div_keys["tx_TX_DIV_1"]["amount_usd"], 2) == 25.00
    assert round(div_keys["tx_TX_TAX_1"]["amount_usd"], 2) == -3.75
    assert div_keys["tx_TX_HKD_NOFX"]["pending_reconcile"] is True

    # NAV-only 报文覆盖同一区间绝不能误删已有分红！
    nav_only_xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210" whenGenerated="20261212;080000">
          <EquitySummaryInBase>
            <EquitySummaryByReportDateInBase reportDate="20261208" total="105000" />
          </EquitySummaryInBase>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    parsed_nav = parse_flex_statement(nav_only_xml)
    engine._apply_flex_extras(parsed_nav)
    assert len(engine.store.list_flex_dividends()) == 3

    # 部分重叠利息凭证置 pending_reconcile；完整包含月报到达后自动核平替代！
    part_xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement accountId="U00000000" fromDate="20261203" toDate="20261208">
          <InterestAccruals>
            <InterestAccrualsCurrency currency="USD" fromDate="20261203" toDate="20261208" interestAccrued="-4.0" accrualReversal="0" endingAccrualBalance="-9.0" />
          </InterestAccruals>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(part_xml))
    vouchers_overlap = [v for v in engine.store.list_flex_interest_vouchers() if not v["superseded"]]
    assert len(vouchers_overlap) == 2 and all(v["pending_reconcile"] for v in vouchers_overlap)

    superset_xml = """
    <FlexQueryResponse>
      <FlexStatements>
        <FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
          <InterestAccruals>
            <InterestAccrualsCurrency currency="USD" fromDate="20261201" toDate="20261210" interestAccrued="-9.5" accrualReversal="0" endingAccrualBalance="-9.5" />
          </InterestAccruals>
        </FlexStatement>
      </FlexStatements>
    </FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(superset_xml))
    vouchers_final = [v for v in engine.store.list_flex_interest_vouchers() if not v["superseded"]]
    assert len(vouchers_final) == 1
    assert vouchers_final[0]["pending_reconcile"] is False
    assert round(vouchers_final[0]["amount_usd"], 2) == -9.50


def test_multi_owner_sot_disable_delete_guard_and_default_history(engine) -> None:
    """第三归属 p_xxx 全链路生效；改默认不改写历史与迟到补单；有历史禁止物理删除但可停用并切换继任者。"""
    # 1) 先在合作日后记录 A 的历史成交 + IBKR 2026-11-26 合作前成交 + 空归属老分录
    with transaction(engine.store.conn):
        engine.store.conn.execute(
            "INSERT INTO bookkeeping_entries(entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at) "
            "VALUES ('2026-12-02', 'expense', '软件费', '', '', 'USD', 1.0, 20.0, -20.0, 'legacy empty', '2026-12-02T12:00:00Z', '2026-12-02T12:00:00Z')"
        )
    engine.store.observe_execution(
        ObservedExecution("pre_open", 1, "NVDA", "BOT", 10, 100.0, datetime(2026, 11, 20, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-11-20")
    )
    engine.store.observe_execution(
        ObservedExecution("pre_close", 2, "NVDA", "SLD", 10, 110.0, datetime(2026, 11, 21, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=98.0, currency="USD", sec_type="STK", trade_date="2026-11-21")
    )
    engine.store.observe_execution(
        ObservedExecution("post_open", 3, "AAPL", "BOT", 10, 200.0, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01")
    )
    engine.store.observe_execution(
        ObservedExecution("post_close", 4, "AAPL", "SLD", 10, 210.0, datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=98.0, currency="USD", sec_type="STK", trade_date="2026-12-02")
    )

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 创建第三归属 C 及零足迹第四人 D
    c_resp = client.post("/api/bookkeeping/people", json={"name": "阿丙", "role": "基金经理"}, headers=hdrs).json()
    d_resp = client.post("/api/bookkeeping/people", json={"name": "临时D", "role": "临时"}, headers=hdrs).json()
    cid = c_resp["person"]["id"]
    did = d_resp["person"]["id"]
    assert cid.startswith("p_")

    # 切换默认归属为 C（2026-12-10 起生效）
    engine.store.clock.instant = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    def_resp = client.put("/api/bookkeeping/default-owner", json={"person_id": cid}, headers=hdrs)
    assert def_resp.status_code == 200

    # 模拟晚到 Flex 补齐 12-02（切换前！）成交 -> 按成交时刻版本表应归旧默认 partner，而不是新默认 C！
    engine.store.observe_execution(
        ObservedExecution(
            "flex:late_1202:TSLA:10:300", 5, "TSLA", "SLD", 10, 300.0,
            datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc),
            commission=1.0, realized_pnl=150.0, currency="USD", sec_type="STK", order_ref="flex", trade_date="2026-12-02"
        )
    )
    pre_assign = client.get("/api/reports/subbook?start=2026-11-01&end=2026-12-31&trader=all").json()
    late_rt = next(rt for rt in pre_assign["round_trips"] if rt["symbol"] == "TSLA")
    assert late_rt["trader_id"] == "partner"
    # 同时把一笔新交易及多冒号 flex ID 明确指派给 C，验证 p_xxxx 全链路 + 多冒号 flex: ID 生效
    engine.store.observe_execution(
        ObservedExecution("new_c_open", 6, "MSFT", "BOT", 5, 400.0, datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-12")
    )
    engine.store.observe_execution(
        ObservedExecution("new_c_close", 7, "MSFT", "SLD", 5, 420.0, datetime(2026, 12, 12, 16, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=98.0, currency="USD", sec_type="STK", trade_date="2026-12-12")
    )
    assign_flex = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "exec", "id": "flex:late_1202:TSLA:10:300"}], "owner_id": cid},
        headers=hdrs,
    )
    assert assign_flex.status_code == 200

    rep = client.get("/api/reports/subbook?start=2026-11-01&end=2026-12-31&trader=all").json()
    owners = {o["id"]: o for o in rep["owners"]}
    assert round(owners["me"]["net_pnl_usd"], 2) == 98.00  # pre_close 归 me 不被 1900 种子冲丢
    assert round(owners["partner"]["net_pnl_usd"], 2) == 98.00  # post_close 归 partner 不因切默认换人
    assert round(owners[cid]["net_pnl_usd"], 2) == round(150.00 + 98.00, 2)  # flex:late + new_c_close 归 C
    assert round(sum(o["net_pnl_usd"] for o in owners.values()), 2) == round(rep["cards"]["all"]["net_pnl_usd"], 2)

    # 停用后 C 的历史净盈亏仍保留在 owners 汇总，保证 all == sum(owners)
    arch_c = client.put(f"/api/bookkeeping/people/{cid}", json={"active": False, "successor_id": "partner"}, headers=hdrs)
    assert arch_c.status_code == 200
    rep2 = client.get("/api/reports/subbook?start=2026-11-01&end=2026-12-31&trader=all").json()
    owners2 = {o["id"]: o for o in rep2["owners"]}
    assert owners2[cid]["active"] is False
    assert round(sum(o["net_pnl_usd"] for o in owners2.values()), 2) == round(rep2["cards"]["all"]["net_pnl_usd"], 2)

    # 有历史足迹的 C 禁止物理删除（400），零足迹 D 允许物理删除（200）
    del_c = client.delete(f"/api/bookkeeping/people/{cid}", headers=hdrs)
    assert del_c.status_code == 400
    del_d = client.delete(f"/api/bookkeeping/people/{did}", headers=hdrs)
    assert del_d.status_code == 200


def test_fifo_split_reversing_zero_pnl_and_detail_linked_orders(engine) -> None:
    """买100分40(0盈亏)/60平仓呈 partial->closed；反手-100拆分60平多+40空并支持独立 close_leg 改属；详情不截断。"""
    # 场景 1: 买 100 @ 50 (11-28)，卖 40 @ 50.05 (佣金2, net=0.0!) (12-01)，再卖 60 @ 52 (12-05)
    execs = [
        ObservedExecution("m_buy100", 101, "META", "BOT", 100, 50.0, datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-11-28"),
        ObservedExecution("m_sell40_zero", 102, "META", "SLD", 40, 50.05, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), commission=2.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01"),
        # 场景 2: AMD 买 60 @ 100，随后反手一笔卖出 100 @ 105 (平多60 + 开空40, 佣金 10 -> 6平仓/4开空)
        ObservedExecution("a_buy60", 201, "AMD", "BOT", 60, 100.0, datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-02"),
        ObservedExecution("a_rev100", 202, "AMD", "SLD", 100, 105.0, datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc), commission=10.0, realized_pnl=294.0, currency="USD", sec_type="STK", trade_date="2026-12-03"),
    ]
    for ex in execs:
        engine.store.observe_execution(ex)
    engine.broker.connect()
    engine.broker.set_positions([
        Position(symbol="META", con_id=1, qty=60.0, avg_cost=50.0, market_price=51.0, unrealized_pnl=60.0),
        Position(symbol="AMD", con_id=2, qty=-40.0, avg_cost=105.0, market_price=104.0, unrealized_pnl=40.0),
    ])

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 筛选 12-01~12-04：META m_sell40_zero (0 盈亏!) 必须有 round_trip，且 linked_orders 含 11-28 跨期开仓 m_buy100
    rep = client.get("/api/reports/subbook?start=2026-11-27&end=2026-12-04&trader=all").json()
    fills = {eid: f for f in rep["fills"] for eid in f["exec_ids"]}
    assert fills["m_buy100"]["position_status"] == "partial"
    assert fills["m_sell40_zero"]["position_status"] == "closed"
    assert fills["a_rev100"]["position_status"] == "partial"

    meta_rt = next(rt for rt in rep["round_trips"] if rt["symbol"] == "META")
    assert round(meta_rt["qty"], 2) == 40.0
    linked_eids = {eid for lo in meta_rt["linked_orders"] for eid in lo["exec_ids"]}
    assert {"m_buy100", "m_sell40_zero"}.issubset(linked_eids)

    amd_rt = next(rt for rt in rep["round_trips"] if rt["symbol"] == "AMD")
    assert round(amd_rt["qty"], 2) == 60.0  # 仅平仓 60 股，非整笔 100！
    assert round(amd_rt["comm_usd"], 2) == 7.0  # 平仓 10 * 60/100 + 开仓 1

    # 开仓定归属：修改 amd_rt["switch_targets"](a_buy60) -> 60 股平多归 me，反手卖单 a_rev100 的 -40 空仓仍保持 partner 直到改 a_rev100
    sw = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": amd_rt["switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw.status_code == 200
    rep2 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-12-04&trader=all").json()
    amd_rt2 = next(rt for rt in rep2["round_trips"] if rt["symbol"] == "AMD")
    amd_lot2 = next(l for l in rep2["open_lots"] if l["symbol"] == "AMD")
    assert amd_rt2["trader_id"] == "me"
    assert amd_lot2["trader_id"] == "partner"
    sw_lot = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": amd_lot2["switch_targets"], "owner_id": "me"},
        headers=hdrs,
    )
    assert sw_lot.status_code == 200
    rep2b = client.get("/api/reports/subbook?start=2026-11-27&end=2026-12-04&trader=all").json()
    assert next(l for l in rep2b["open_lots"] if l["symbol"] == "AMD")["trader_id"] == "me"

    # 再补第二笔平掉剩余 60 股 META -> 原买单 m_buy100 从 partial 跃迁为 closed
    engine.store.observe_execution(
        ObservedExecution("m_sell60_fin", 103, "META", "SLD", 60, 52.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=119.0, currency="USD", sec_type="STK", trade_date="2026-12-05")
    )
    rep3 = client.get("/api/reports/subbook?start=2026-11-27&end=2026-12-06&trader=all").json()
    fills3 = {eid: f for f in rep3["fills"] for eid in f["exec_ids"]}
    assert fills3["m_buy100"]["position_status"] == "closed"


def test_unified_bookkeeping_gl_no_borrow_double_count_payouts_and_security(engine) -> None:
    """总账纯交易已实现不双扣借券费且等于报告；trader_settlements 负冲回迁移无碰撞删除；CSRF 403 全覆盖；CSV 防注入。"""
    # 预先写入老 trader_settlements（含负数冲回与可能撞 ID 的分录）
    with transaction(engine.store.conn):
        engine.store.conn.execute(
            "INSERT INTO trader_settlements(id, trader_id, settle_date, amount_usd, note, created_at) "
            "VALUES (7, 'partner', '2026-12-01', -50.0, '冲回结算', '2026-12-01T12:00:00Z')"
        )
        engine.store.conn.execute(
            "INSERT INTO bookkeeping_entries(id, entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at) "
            "VALUES (7, '2026-12-02', 'expense', '订阅与运营费用', 'me', '', 'USD', 1.0, 30.0, -30.0, '=CMD|calc', '2026-12-02T12:00:00Z', '2026-12-02T12:00:00Z')"
        )
    # 同日两笔真实盈亏 + 借券费 -12
    xml = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
      <HardToBorrowDetails><HardToBorrowDetail symbol="SNDK" valueDate="20261204" quantity="100" price="50" borrowFee="-12.0" borrowFeeRate="0.4" currency="USD" fxRateToBase="1" /></HardToBorrowDetails>
      <CashTransactions><CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="SNDK" conid="555" reportDate="20261205" settleDate="20261205" dateTime="20261205;100000" amount="40.0" currency="USD" fxRateToBase="1" actionID="77" transactionID="TX_DIV_S" /></CashTransactions>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    parsed = parse_flex_statement(xml)
    engine._apply_flex_extras(parsed)
    for ex in (
        ObservedExecution("s_open", 301, "SNDK", "SLD", 100, 60.0, datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-03"),
        ObservedExecution("s_close", 302, "SNDK", "BOT", 100, 55.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=498.0, currency="USD", sec_type="STK", trade_date="2026-12-05"),
    ):
        engine.store.observe_execution(ex)

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 1) 旧路由 /api/reports/traders/settlements* 已物理下线返回 404，现行写路由强制 strict_csrf=True 返回 403
    assert client.post("/api/reports/traders/settlements", json={"trader_id": "partner", "settle_date": "2026-12-05", "amount_usd": 100}).status_code == 404
    assert client.delete("/api/reports/traders/settlements/7").status_code == 404
    assert client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [], "owner_id": "me"}).status_code == 403

    # 2) 按 legacy_settlement_id 删除旧结算 7 不误删 id=7 的手工费用！
    assert engine.store.delete_trader_settlement("7") is True

    # 3) 周末记账（2026-12-12 是周六）与总账/报告一致性（借券费不双扣！）
    wk = client.post("/api/bookkeeping/entries", json={"entry_date": "2026-12-12", "kind": "expense", "category": "订阅与运营费用", "person_id": "me", "raw_amount": 15.0, "note": "周六订阅"}, headers=hdrs)
    assert wk.status_code == 200

    sub = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-13&trader=all").json()
    bk = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-13&person=all").json()
    gl = bk["general_ledger"]
    # 纯交易已实现 = 498.0；分红 = +40.0；借券费 = -12.0；订阅费用 = -30 - 15 = -45.0 -> 实现净利润 = 481.0
    assert round(gl["stocks_realized_usd"], 2) == round(sub["cards"]["all"]["trade_net_pnl_usd"], 2) == 498.00
    assert round(gl["dividends_usd"], 2) == 40.00
    assert round(gl["borrow_and_interest_usd"], 2) == -12.00
    assert round(gl["operating_expense_usd"], 2) == -45.00
    assert round(gl["realized_net_profit_usd"], 2) == 481.00

    # 只读汇总/未实现行 batch-owner 拒绝 400
    ro_rows = [j for j in bk["journal"] if j.get("readonly")]
    if ro_rows:
        bad = client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [{"kind": ro_rows[0]["target_kind"], "id": ro_rows[0]["target_id"]}], "owner_id": "partner"}, headers=hdrs)
        assert bad.status_code == 400

    # CSV 防公式注入检查
    csv_text = client.get("/api/bookkeeping/entries.csv?start=2026-12-01&end=2026-12-13").text
    assert "'=CMD|calc" in csv_text


def test_cold_start_assign_trader_inside_transaction_no_executescript(engine) -> None:
    """C-F3: 冷启动未迁移态下在外层 transaction() 内触发迁移不得用 executescript 破坏 SAVEPOINT。"""
    for trig in ("trader_settlements_freeze_ins", "trader_settlements_freeze_upd", "trader_settlements_freeze_del"):
        engine.store.conn.execute(f"DROP TRIGGER IF EXISTS {trig}")
    engine.store.conn.commit()
    engine.store._v11_migrated_cache = False
    engine.store.observe_execution(
        ObservedExecution("cf3_e1", 701, "AAPL", "BOT", 10, 100.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-05")
    )
    app = create_app(engine)
    client = TestClient(app)
    resp = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "exec", "id": "cf3_e1"}], "owner_id": "me"},
        headers=_csrf_headers(engine),
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    trigs = {
        r[0]
        for r in engine.store.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
    }
    assert {"trader_settlements_freeze_ins", "trader_settlements_freeze_upd", "trader_settlements_freeze_del"} <= trigs


def test_colliding_settlement_ids_unique_list_and_exact_delete(engine) -> None:
    """B-F1 + C-F2: 旧结算表与新分润台账 id 碰撞时列表唯一且按 legacy:/entry: 精准删除不误伤。"""
    with transaction(engine.store.conn):
        engine.store.conn.execute(
            "INSERT INTO trader_settlements(id, trader_id, settle_date, amount_usd, note, created_at) "
            "VALUES (7, 'partner', '2026-12-01', 120.0, 'legacy_s7', '2026-12-01T10:00:00Z'),"
            "       (9, 'me', '2026-12-02', 45.0, 'legacy_s9', '2026-12-02T10:00:00Z')"
        )
        engine.store.conn.execute(
            "INSERT INTO bookkeeping_entries(id, entry_date, kind, category, person_id, symbol, currency, fx_rate, raw_amount, amount_usd, note, created_at, updated_at) "
            "VALUES (7, '2026-12-03', 'payout', '已分配分润', 'partner', '', 'USD', 1.0, 88.0, 88.0, 'new_p7', '2026-12-03T10:00:00Z', '2026-12-03T10:00:00Z'),"
            "       (9, '2026-12-04', 'payout', '已分配分润', 'me', '', 'USD', 1.0, 66.0, 66.0, 'new_p9', '2026-12-04T10:00:00Z', '2026-12-04T10:00:00Z')"
        )

    items = engine.store.list_trader_settlements()
    ids = [x["id"] for x in items]
    assert len(ids) == len(set(ids)) == 4
    by_note = {x["note"]: x for x in items}
    assert by_note["legacy_s7"]["legacy_settlement_id"] == 7
    assert by_note["new_p7"]["legacy_settlement_id"] is None

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    # 删前分润总额 = 120 + 45 + 88 + 66 = 319.0
    bk0 = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-05&person=all").json()
    assert round(bk0["general_ledger"]["payouts_usd"], 2) == 319.0

    # 先按字符串 legacy:7 删除旧迁移分润，新手工分润 id=7 必须保留（扣减 120 -> 199）
    assert engine.store.delete_trader_settlement("legacy:7") is True
    notes_after_1 = {x["note"] for x in engine.store.list_trader_settlements()}
    assert "legacy_s7" not in notes_after_1
    assert {"new_p7", "legacy_s9", "new_p9"} <= notes_after_1
    bk1 = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-05&person=all").json()
    assert round(bk1["general_ledger"]["payouts_usd"], 2) == 199.0

    # 对同时存在 id=9 与 legacy_settlement_id=9 的裸整数删除：先删精确主键 new_p9 (扣 66 -> 133)，再删 legacy_s9 (扣 45 -> 88)
    assert engine.store.delete_trader_settlement("9") is True
    notes_after_2 = {x["note"] for x in engine.store.list_trader_settlements()}
    assert "new_p9" not in notes_after_2
    assert "legacy_s9" in notes_after_2
    bk2 = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-05&person=all").json()
    assert round(bk2["general_ledger"]["payouts_usd"], 2) == 133.0
    assert engine.store.delete_trader_settlement("9") is True
    bk3 = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-05&person=all").json()
    assert round(bk3["general_ledger"]["payouts_usd"], 2) == 88.0


def test_interest_voucher_overlap_pending_and_superset_and_all_range(engine) -> None:
    """B-F2 + B-F3 + C-F1 + B-F13: 重叠待核区间确认利息为 0、期末余额凭证不覆盖计息凭证、全覆盖超集核平、preset=all 纳入历史利息日期。"""
    overlap_xml = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261001" toDate="20261015">
      <InterestAccruals>
        <InterestAccrualsCurrency currency="USD" fromDate="20261001" toDate="20261010" interestAccrued="-4.00" accrualReversal="0" endingAccrualBalance="-4.00" />
        <InterestAccrualsCurrency currency="USD" fromDate="20261005" toDate="20261015" interestAccrued="-6.00" accrualReversal="0" endingAccrualBalance="-6.00" />
      </InterestAccruals>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(overlap_xml))

    app = create_app(engine)
    client = TestClient(app)
    bk1 = client.get("/api/bookkeeping/summary?preset=all&person=all").json()
    bk1_exp = client.get("/api/bookkeeping/summary?start=2026-10-01&end=2026-10-15&person=all").json()
    gl1 = bk1["general_ledger"]
    assert bk1["start_date"] <= "2026-10-01"  # B-F13: 无交易时 preset=all 仍覆盖利息日期
    assert gl1["borrow_and_interest_usd"] == bk1_exp["general_ledger"]["borrow_and_interest_usd"] == 0.0
    assert gl1["realized_net_profit_usd"] == 0.0
    assert round(gl1["pending_interest_usd"], 2) == -10.00
    assert gl1["pending_reconcile_count"] == 2
    int_rows = [j for j in bk1["journal"] if j["target_kind"] == "int"]
    assert len(int_rows) == 2
    assert all(j["pending_reconcile"] is True and j["amount_usd_effective"] == 0.0 for j in int_rows)

    sub1 = client.get("/api/reports/subbook?start=2026-10-01&end=2026-10-20&trader=all").json()
    assert sub1["margin_interest"]["net_usd"] == 0.0
    assert sub1["cards"]["all"]["margin_interest_usd"] == 0.0
    assert round(sub1["margin_interest"]["pending_interest_usd"], 2) == -10.00

    # B-F3: 纯结余凭证（is_period_accrual=False）既不得计入成本，也不得覆盖期间计息凭证（两种到达顺序均保持 -9.50）
    bal_only_xml = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261001" toDate="20261020">
      <InterestAccruals>
        <InterestAccrualsCurrency currency="USD" fromDate="20261001" toDate="20261020" interestAccrued="0" accrualReversal="0" endingAccrualBalance="-20.00" />
      </InterestAccruals>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(bal_only_xml))
    assert all(v["superseded"] == 0 for v in engine.store.list_flex_interest_vouchers() if v["is_period_accrual"])

    # 全覆盖超集周期计息凭证到达：取代两笔待复核期间并落账 -9.50
    superset_xml = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261001" toDate="20261020">
      <InterestAccruals>
        <InterestAccrualsCurrency currency="USD" fromDate="20261001" toDate="20261020" interestAccrued="-9.50" accrualReversal="0" endingAccrualBalance="-9.50" />
      </InterestAccruals>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(superset_xml))
    bk2 = client.get("/api/bookkeeping/summary?preset=all&person=all").json()
    assert round(bk2["general_ledger"]["borrow_and_interest_usd"], 2) == -9.50
    assert bk2["general_ledger"]["pending_interest_usd"] == 0.0
    sub2 = client.get("/api/reports/subbook?start=2026-10-01&end=2026-10-20&trader=all").json()
    assert round(sub2["margin_interest"]["net_usd"], 2) == -9.50
    # 若结余凭证后到达，亦不得覆盖已落账的 -9.50 计息凭证
    engine._apply_flex_extras(parse_flex_statement(bal_only_xml))
    bk3 = client.get("/api/bookkeeping/summary?preset=all&person=all").json()
    assert round(bk3["general_ledger"]["borrow_and_interest_usd"], 2) == -9.50


def test_flex_dividend_manual_owner_guard_and_ambiguous_fp_no_hijack(engine) -> None:
    """B-F4 + B-F8: 跨归属手工分红不被 Flex 吞并；同日同额缺失 transactionID 的模糊指纹不互相劫持。"""
    # AAPL exDate=2026-12-02 由 partner 独自持有
    ex1 = ObservedExecution("d_p1", 711, "AAPL", "BOT", 100, 150.0, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-01")
    engine.store.observe_execution(ex1)
    engine.store.assign_ledger_owners([("exec", "d_p1")], "partner")

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)
    # 用户为 me 记了一笔 25.00 AAPL 分红
    r_man = client.post(
        "/api/bookkeeping/entries",
        json={"entry_date": "2026-12-08", "kind": "dividend", "person_id": "me", "symbol": "AAPL", "raw_amount": 25.0, "note": "me手工分红"},
        headers=hdrs,
    )
    assert r_man.status_code == 200
    man_id = r_man.json()["entry"]["id"]

    # Flex 同步属于 partner 的 AAPL $25.00 分红：因归属不同，不得吞并 me 的手工分红！
    xml_div = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
      <OpenDividendAccruals><OpenDividendAccrual symbol="AAPL" conid="265598" exDate="20261202" payDate="20261208" actionID="510" currency="USD" /></OpenDividendAccruals>
      <CashTransactions>
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="AAPL" conid="265598" reportDate="20261208" settleDate="20261208" dateTime="20261208;100000" amount="25.0" currency="USD" fxRateToBase="1" actionID="510" transactionID="TX_AAPL_P" />
      </CashTransactions>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(xml_div))
    row_man = engine.store.conn.execute("SELECT superseded_by_key FROM bookkeeping_entries WHERE id = ?", (man_id,)).fetchone()
    assert not str(row_man["superseded_by_key"] or "")

    # B-F8: 两笔同日同股同金额但无 transactionID 的现金分红先落库 -> 后续仅补回一条 transactionID，不得劫持模糊 fp_ 记录
    xml_dup_fp = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
      <CashTransactions>
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="IBM" conid="8314" reportDate="20261209" settleDate="20261209" dateTime="20261209;100000" amount="10.0" currency="USD" fxRateToBase="1" description="IBM DIV" />
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="IBM" conid="8314" reportDate="20261209" settleDate="20261209" dateTime="20261209;100000" amount="10.0" currency="USD" fxRateToBase="1" description="IBM DIV" />
      </CashTransactions>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(xml_dup_fp))
    ibm_fp = sorted((d for d in engine.store.list_flex_dividends() if d["symbol"] == "IBM" and d["div_key"].startswith("fp_")), key=lambda x: x["div_key"])
    assert len(ibm_fp) == 2
    engine.store.assign_ledger_owners([("div", ibm_fp[0]["div_key"])], "partner")
    engine.store.assign_ledger_owners([("div", ibm_fp[1]["div_key"])], "me")

    xml_tx_upgrade = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261210">
      <CashTransactions>
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="IBM" conid="8314" reportDate="20261209" settleDate="20261209" dateTime="20261209;100000" amount="10.0" currency="USD" fxRateToBase="1" description="IBM DIV" transactionID="TX_IBM_ONE" />
      </CashTransactions>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(xml_tx_upgrade))
    ibm_after = [d for d in engine.store.list_flex_dividends() if d["symbol"] == "IBM"]
    assert any(d["div_key"] == "tx_TX_IBM_ONE" for d in ibm_after)
    assert all(d["pending_reconcile"] is True for d in ibm_after if d["div_key"].startswith("fp_"))
    assigns_after = engine.store.list_ledger_owner_assignments()
    assert assigns_after[("div", ibm_fp[0]["div_key"])] == "partner"
    assert assigns_after[("div", ibm_fp[1]["div_key"])] == "me"


def test_dividend_ex_date_cutoff_and_split_readonly_batch_owner_block(engine) -> None:
    """B-F5 + B-F6: 除息日当天买入不计股息、除息日卖出得股息；多归属按持仓分摊的分红与借券费禁止单腿改属。"""
    execs = (
        # partner 周五买入 NVDA，除息周一 2026-12-07 卖出（仍享除息权）
        ObservedExecution("ex_p_buy", 801, "NVDA", "BOT", 100, 120.0, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-04"),
        ObservedExecution("ex_p_sell", 802, "NVDA", "SLD", 100, 125.0, datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc), realized_pnl=500.0, currency="USD", sec_type="STK", trade_date="2026-12-07"),
        # me 在除息当天 2026-12-07 买入 NVDA（无除息权）
        ObservedExecution("ex_m_buy", 803, "NVDA", "BOT", 100, 124.0, datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-07"),
        # MSFT 多归属共持仓（60 partner + 40 me，都在 exDate 2026-12-08 之前买入）
        ObservedExecution("ms_p_buy", 804, "MSFT", "BOT", 60, 400.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-05"),
        ObservedExecution("ms_m_buy", 805, "MSFT", "BOT", 40, 400.0, datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-05"),
        # TSLA 多归属卖空以测试分摊借券费禁止单腿改属
        ObservedExecution("ts_p_short", 806, "TSLA", "SLD", 50, 300.0, datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-05"),
        ObservedExecution("ts_m_short", 807, "TSLA", "SLD", 50, 305.0, datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc), currency="USD", sec_type="STK", trade_date="2026-12-05"),
    )
    for ex in execs:
        engine.store.observe_execution(ex)
    engine.store.assign_ledger_owners([("exec", "ex_p_buy"), ("exec", "ex_p_sell"), ("exec", "ms_p_buy"), ("exec", "ts_p_short")], "partner")
    engine.store.assign_ledger_owners([("exec", "ex_m_buy"), ("exec", "ms_m_buy"), ("exec", "ts_m_short")], "me")

    xml = """
    <FlexQueryResponse><FlexStatements><FlexStatement accountId="U00000000" fromDate="20261201" toDate="20261212">
      <OpenDividendAccruals>
        <OpenDividendAccrual symbol="NVDA" conid="4815747" exDate="20261207" payDate="20261210" actionID="601" currency="USD" />
        <OpenDividendAccrual symbol="MSFT" conid="272093" exDate="20261208" payDate="20261211" actionID="602" currency="USD" />
      </OpenDividendAccruals>
      <CashTransactions>
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="NVDA" conid="4815747" reportDate="20261210" settleDate="20261210" dateTime="20261210;093000" amount="20.0" currency="USD" fxRateToBase="1" actionID="601" transactionID="TX_NVDA" />
        <CashTransaction levelOfDetail="DETAIL" type="Dividends" symbol="MSFT" conid="272093" reportDate="20261211" settleDate="20261211" dateTime="20261211;093000" amount="50.0" currency="USD" fxRateToBase="1" actionID="602" transactionID="TX_MSFT" />
      </CashTransactions>
      <HardToBorrowDetails>
        <HardToBorrowDetail symbol="TSLA" valueDate="20261208" quantity="100" price="300" borrowFee="-10.0" borrowFeeRate="0.3" currency="USD" fxRateToBase="1" />
      </HardToBorrowDetails>
    </FlexStatement></FlexStatements></FlexQueryResponse>
    """
    engine._apply_flex_extras(parse_flex_statement(xml))

    app = create_app(engine)
    client = TestClient(app)
    hdrs = _csrf_headers(engine)

    sub = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-12&trader=all").json()
    nvda_divs = [d for d in sub["allocated_dividends"] if d["symbol"] == "NVDA"]
    assert len(nvda_divs) == 1
    assert nvda_divs[0]["trader_id"] == "partner"
    assert round(nvda_divs[0]["amount_usd"], 2) == 20.0

    msft_divs = [d for d in sub["allocated_dividends"] if d["symbol"] == "MSFT"]
    assert len(msft_divs) == 2
    assert all(d["is_split_shared"] is True for d in msft_divs)

    bk = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-12&person=all").json()
    msft_j = [j for j in bk["journal"] if j["symbol"] == "MSFT" and j["kind"] == "dividend"]
    assert len(msft_j) == 2
    assert all(j["can_change_owner"] is False and j["readonly"] is True and j["target_kind"] == "readonly" for j in msft_j)

    bk_partner = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-12&person=partner").json()
    msft_jp = [j for j in bk_partner["journal"] if j["symbol"] == "MSFT" and j["kind"] == "dividend"]
    assert len(msft_jp) == 1 and msft_jp[0]["can_change_owner"] is False and msft_jp[0]["readonly"] is True

    # 即使从单人视图直接调用接口尝试给多归属分红/借券费单腿改属，也必须返回 400 且各人分红/成本不变
    bad_div = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "div", "id": "tx_TX_MSFT"}], "owner_id": "me"},
        headers=hdrs,
    )
    assert bad_div.status_code == 400
    tsla_bf_key = sub["allocated_borrows"][0]["fee_key"]
    bad_bf = client.post(
        "/api/bookkeeping/entries/batch-owner",
        json={"targets": [{"kind": "bf", "id": tsla_bf_key}], "owner_id": "me"},
        headers=hdrs,
    )
    assert bad_bf.status_code == 400
    sub_after = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-12&trader=all").json()
    assert round(sub_after["cards"]["partner"]["dividend_usd"], 2) == round(sub["cards"]["partner"]["dividend_usd"], 2)
    assert round(sub_after["cards"]["me"]["dividend_usd"], 2) == round(sub["cards"]["me"]["dividend_usd"], 2)


def test_same_symbol_stk_opt_live_positions_and_dynamic_person_override_roundtrip(engine) -> None:
    """B-F7 + B-F9: 同标的正股+期权换序结果完全一致不互相覆盖；动态成员 p_xxx 持仓覆写在保存无关配置后保留。"""
    from ibkr_engine.bookkeeping import add_person, list_people
    from ibkr_engine.trader_reports import build_subbook_report

    p_alex = add_person(engine.store, name="Alex", role="合作")["id"]
    engine.store.save_trader_config({"position_override": {"symbol": "TSLA", "trader_id": p_alex}})
    engine.store.save_trader_config({"default_trader": "me"})
    assert engine.store.get_trader_config()["position_overrides"]["TSLA"] == p_alex

    execs = [
        {"exec_id": "stk_1", "symbol": "AAPL", "sec_type": "STK", "side": "BOT", "qty": 100, "price": 200.0, "exec_time": "2026-12-05T15:00:00Z", "trade_date": "2026-12-05", "currency": "USD"},
        {"exec_id": "opt_1", "symbol": "AAPL", "sec_type": "OPT", "con_id": 888001, "contract_desc": "AAPL 261218C210", "multiplier": 100.0, "side": "BOT", "qty": 2, "price": 5.0, "exec_time": "2026-12-05T15:05:00Z", "trade_date": "2026-12-05", "currency": "USD"},
    ]
    pos_stk = Position(symbol="AAPL", con_id=265598, sec_type="STK", qty=100, avg_cost=200.0, market_price=205.0, unrealized_pnl=500.0, multiplier=1.0)
    pos_opt = Position(symbol="AAPL", con_id=888001, sec_type="OPT", qty=2, avg_cost=5.0, market_price=4.4, unrealized_pnl=-120.0, multiplier=100.0, local_symbol="AAPL 261218C210")
    pos_tsla = Position(symbol="TSLA", con_id=76792991, sec_type="STK", qty=10, avg_cost=300.0, market_price=310.0, unrealized_pnl=100.0, multiplier=1.0)

    r_ab = build_subbook_report(
        raw_executions=execs,
        manual_pairings=[],
        assignments={("exec", "stk_1"): "partner", ("exec", "opt_1"): p_alex},
        trader_config=engine.store.get_trader_config(),
        people=list_people(engine.store, include_inactive=True),
        live_positions=[pos_stk, pos_opt, pos_tsla],
        start_str="2026-12-01",
        end_str="2026-12-06",
        trader_filter="all",
    )
    r_ba = build_subbook_report(
        raw_executions=execs,
        manual_pairings=[],
        assignments={("exec", "stk_1"): "partner", ("exec", "opt_1"): p_alex},
        trader_config=engine.store.get_trader_config(),
        people=list_people(engine.store, include_inactive=True),
        live_positions=[pos_tsla, pos_opt, pos_stk],
        start_str="2026-12-01",
        end_str="2026-12-06",
        trader_filter="all",
    )
    assert round(r_ab["cards"]["all"]["unrealized_pnl_usd"], 2) == round(r_ba["cards"]["all"]["unrealized_pnl_usd"], 2) == 480.0
    assert round(r_ab["cards"][p_alex]["unrealized_pnl_usd"], 2) == -20.0  # AAPL OPT (-120) + TSLA pos_ovr (+100)
    assert len({x["lot_key"] for x in r_ab["open_lots"] if x["symbol"] == "AAPL"}) == 2


def test_valuation_unavailable_fail_safe_ai_consistency_time_report_and_concurrent_idempotency(engine) -> None:
    """B-F10 + B-F11 + B-F12 + B-F14: 持仓读取失败不虚报 $0、AI 与 HTTP 记账全等、平仓腿归属跨页一致、并发幂等锁零竞态。"""
    from ibkr_engine.ai_local_tools import tool_bookkeeping_and_subbook, tool_trades_and_time_analytics
    from ibkr_engine.bookkeeping import IdempotencyConflictError, add_bookkeeping_entry, set_default_person

    # 1) B-F12: 切换默认归属前后同一笔历史成交在 subbook / pnl-time / trades/history 完全一致，反手单 close_leg 改属为 me
    engine.store.observe_execution(
        ObservedExecution("hist_open", 900, "MSFT", "BOT", 10, 400.0, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-01")
    )
    set_default_person(engine.store, "me")
    app = create_app(engine)
    client = TestClient(app)
    sub_hist = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-06&trader=all").json()
    assert client.get("/api/trades/history?start=2026-12-01&end=2026-12-06&trader=all").status_code == 404
    sub_msft_owner = next(f["trader_id"] for f in sub_hist["fills"] if f["symbol"] == "MSFT")
    assert sub_msft_owner == "partner"  # 改默认后历史成交锁定当时归属 partner

    engine.store.observe_execution(
        ObservedExecution("r_open", 901, "NVDA", "BOT", 100, 100.0, datetime(2026, 12, 5, 14, 30, tzinfo=timezone.utc), commission=1.0, realized_pnl=0.0, currency="USD", sec_type="STK", trade_date="2026-12-05")
    )
    engine.store.observe_execution(
        ObservedExecution("r_rev", 902, "NVDA", "SLD", 140, 105.0, datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc), commission=1.4, realized_pnl=498.0, currency="USD", sec_type="STK", trade_date="2026-12-05")
    )
    engine.store.assign_ledger_owners([("exec", "r_open")], "me")
    engine.store.assign_ledger_owners([("exec", "r_rev")], "partner")
    engine.store.assign_ledger_owners([("close_leg", "r_rev")], "me")

    sub_me = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-06&trader=me").json()
    pt_me = client.get("/api/reports/pnl-time?start=2026-12-01&end=2026-12-06&trader=me").json()
    ai_time = tool_trades_and_time_analytics(engine, {"mode": "best_time", "start_date": "2026-12-01", "end_date": "2026-12-06", "trader": "me"})
    assert round(sub_me["cards"]["me"]["trade_net_pnl_usd"], 2) == 498.0
    assert round(pt_me["summary"]["net_pnl_usd"], 2) == 498.0
    assert round(ai_time["summary"]["net_pnl_usd"], 2) == 498.0
    # 确认 r_rev 整单归属一致为 me（close_leg 归一），且平多已实现按开仓 r_open 归 me
    r_rev_fill = next(f for f in sub_me["fills"] if "r_rev" in f["exec_ids"])
    assert r_rev_fill["trader_id"] == "me"

    # 2) B-F11: 有实盘持仓未实现浮盈 +333.0 时，AI 工具与 HTTP 记账总账完全相等
    engine.snapshot = lambda: {
        "pnl": {"realized": 0.0, "net_liquidation": 100000.0, "daily": 333.0},
        "positions": [Position(symbol="AAPL", con_id=265598, sec_type="STK", qty=10, avg_cost=150.0, market_price=183.3, unrealized_pnl=333.0, multiplier=1.0)],
    }
    bk_http = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-06&person=all").json()
    bk_ai = tool_bookkeeping_and_subbook(engine, {"mode": "bookkeeping", "start_date": "2026-12-01", "end_date": "2026-12-06", "person": "all"})
    assert bk_http["general_ledger"]["stock_unrealized_usd"] == bk_ai["general_ledger"]["stock_unrealized_usd"] == 333.0
    assert bk_http["general_ledger"]["net_profit_usd"] == bk_ai["general_ledger"]["net_profit_usd"] == 831.0

    # 3) B-F10: broker 已连接但 positions() 抛错时必须显式降级为估值不可用
    class _BrokenBroker:
        def is_connected(self) -> bool:
            return True

        def positions(self):
            raise RuntimeError("TWS timeout")

        def pnl(self):
            raise RuntimeError("TWS timeout")

    orig_broker = getattr(engine, "broker", None)
    engine.broker = _BrokenBroker()
    engine.snapshot = lambda: {"positions": []}
    try:
        bk_fail = client.get("/api/bookkeeping/summary?start=2026-12-01&end=2026-12-06&person=all").json()
        ai_fail = tool_bookkeeping_and_subbook(engine, {"mode": "bookkeeping", "start_date": "2026-12-01", "end_date": "2026-12-06", "person": "all"})
        assert bk_fail["valuation_available"] is False and bk_fail["general_ledger"]["valuation_available"] is False
        assert ai_fail["valuation_available"] is False and ai_fail["general_ledger"]["stock_unrealized_usd"] is None
        assert bk_fail["general_ledger"]["realized_net_profit_usd"] == 498.0
    finally:
        engine.broker = orig_broker

    # 4) B-F14: 同幂等键并发写入（不抛 IntegrityError），异荷载冲突 409
    barrier = threading.Barrier(2)
    results: list[dict] = []
    errors: list[Exception] = []

    def _worker():
        try:
            barrier.wait(timeout=3)
            res = add_bookkeeping_entry(
                engine.store,
                entry_date="2026-12-12",
                kind="expense",
                category="订阅与运营费用",
                person_id="me",
                raw_amount=19.9,
                note="并发幂等",
                idempotency_key="race-k-1",
            )
            results.append(res)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    assert not errors
    assert len(results) == 2
    assert results[0]["id"] == results[1]["id"]
    with pytest.raises(IdempotencyConflictError):
        add_bookkeeping_entry(
            engine.store,
            entry_date="2026-12-12",
            kind="expense",
            category="订阅与运营费用",
            person_id="me",
            raw_amount=29.9,
            note="冲突",
            idempotency_key="race-k-1",
        )
