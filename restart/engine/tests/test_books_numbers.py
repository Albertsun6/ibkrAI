"""记账和报告的数字：用虚构成交核对页面该显示的数。"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest

from ibkr_engine.bookkeeping import build_bookkeeping_summary, list_people
from ibkr_engine.flex import parse_flex_statement
from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.trader_reports import build_subbook_report


def _t(month: int, day: int, hour: int = 15, minute: int = 0) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


def _fill(eid: str, side: str, qty: float, price: float, at: datetime, *, symbol: str = "AAA", pnl: float | None = 0.0, **kw) -> ObservedExecution:
    kw.setdefault("sec_type", "STK")
    kw.setdefault("currency", "USD")
    return ObservedExecution(eid, kw.pop("order_id", 0), symbol, side, qty, price, at, realized_pnl=pnl, **kw)


def _add(store, *fills: ObservedExecution) -> None:
    for f in fills:
        store.observe_execution(f)


def _own(store, eid: str, owner: str) -> None:
    store.conn.execute(
        "INSERT OR REPLACE INTO ledger_owner_assignments(target_kind, target_id, owner_id, updated_at) VALUES ('exec', ?, ?, '2026-12-01T00:00:00Z')",
        (eid, owner),
    )


def _raw(store) -> list[dict]:
    return [dict(r) for r in store.list_observed_executions()]


def _report(store, positions=(), **kw) -> dict:
    kw.setdefault("start_str", "2026-01-01")
    kw.setdefault("end_str", "2026-12-31")
    kw.setdefault("trader_filter", "all")
    return build_subbook_report(
        raw_executions=_raw(store),
        manual_pairings=store.list_manual_pairings(),
        assignments=store.list_ledger_owner_assignments(),
        trader_config=store.get_trader_config(),
        people=list_people(store),
        borrow_fees=store.list_flex_borrow_fees(),
        interest_vouchers=store.list_flex_interest_vouchers(),
        flex_dividends=store.list_flex_dividends(),
        default_history=store.get_owner_default_history(),
        default_owner=store.get_default_trade_person(),
        live_positions=list(positions),
        **kw,
    )


def _book(store, positions=(), **kw) -> dict:
    return build_bookkeeping_summary(
        store=store, raw_executions=_raw(store), manual_pairings=store.list_manual_pairings(), live_positions=list(positions), **kw
    )


def _statement(body: str, *, start: str = "20261101", end: str = "20261231", account: str = "U00000000"):
    return parse_flex_statement(
        f'<FlexQueryResponse><FlexStatements><FlexStatement accountId="{account}" fromDate="{start}" toDate="{end}">'
        f"{body}</FlexStatement></FlexStatements></FlexQueryResponse>"
    )


# ---- 速度 ----


def test_bookkeeping_page_stays_fast_with_4000_fills(engine):
    """一只股票 4000 笔成交，记账页 1 秒内算完（放宽到 2 秒，给慢机器留余地）。"""
    start = _t(2, 2)
    _add(
        engine.store,
        *(
            _fill(f"x{i:04d}", "SLD" if i % 2 else "BOT", 10, 101 if i % 2 else 100, start + timedelta(minutes=5 * i), pnl=10.0 if i % 2 else 0.0, order_id=i + 1, perm_id=10_000 + i)
            for i in range(4000)
        ),
    )
    raw = _raw(engine.store)
    began = time.process_time()
    book = build_bookkeeping_summary(
        store=engine.store, raw_executions=raw, manual_pairings=[], start_str="2026-01-01", end_str="2026-12-31"
    )
    assert time.process_time() - began < 2.0
    assert book["general_ledger"]["stocks_realized_usd"] == pytest.approx(20_000)


# ---- 出入金 ----


def _deposit(amount: int, level: str = "", day: str = "20261203") -> str:
    lod = f' levelOfDetail="{level}"' if level else ""
    return f'<CashTransactions><CashTransaction type="Deposits/Withdrawals" currency="USD" amount="{amount}" reportDate="{day}"{lod}/></CashTransactions>'


@pytest.mark.parametrize(
    ("rows", "total"),
    [
        (_deposit(500, "DETAIL") + _deposit(300, "DETAIL") + _deposit(800, "SUMMARY"), 800),
        (_deposit(800, "SUMMARY") + _deposit(500, "DETAIL") + _deposit(300, "DETAIL"), 800),
        (_deposit(800, "SUMMARY"), 800),
        (_deposit(800), 800),
    ],
)
def test_deposit_is_counted_once_when_report_has_detail_and_summary(rows, total):
    assert [a for _, a in _statement(rows).flows] == [total]


# ---- 分红、借券费只按正股分 ----


@pytest.mark.usefixtures("two_person_ledger")
@pytest.mark.parametrize("closed", [False, True])
def test_dividend_and_borrow_fee_ignore_option_contracts(engine, closed):
    """一人持有正股、另一人只持有同代码期权：分红和借券费全归持有正股的人。"""
    store = engine.store
    opt = {"sec_type": "OPT", "con_id": 5, "multiplier": 100.0}
    _add(
        store,
        _fill("s1", "BOT", 100, 10, _t(11, 3), order_id=1),
        _fill("o1", "BOT", 100, 1, _t(11, 3, 16), order_id=2, **opt),
        _fill("s2", "SLD", 50, 20, _t(11, 3), symbol="BBB", order_id=3),
        _fill("o2", "SLD", 50, 1, _t(11, 3, 16), symbol="BBB", order_id=4, **{**opt, "con_id": 6}),
    )
    if closed:
        _add(
            store,
            _fill("s1c", "SLD", 100, 10, _t(12, 28), order_id=5),
            _fill("o1c", "SLD", 100, 1, _t(12, 28, 16), order_id=6, **opt),
            _fill("s2c", "BOT", 50, 20, _t(12, 28), symbol="BBB", order_id=7),
            _fill("o2c", "BOT", 50, 1, _t(12, 28, 16), symbol="BBB", order_id=8, **{**opt, "con_id": 6}),
        )
    for eid, owner in {"s1": "partner", "o1": "me", "s2": "partner", "o2": "me"}.items():
        _own(store, eid, owner)
    parsed = _statement(
        '<CashTransactions><CashTransaction type="Dividends" symbol="AAA" currency="USD" amount="30" reportDate="20261215"'
        ' exDate="20261201" transactionID="7"/></CashTransactions><HardToBorrowDetails><HardToBorrowDetail symbol="BBB"'
        ' valueDate="20261201" quantity="50" borrowFee="-4" currency="USD"/></HardToBorrowDetails>'
    )
    store.merge_flex_dividends(parsed.dividends)
    store.merge_flex_borrow_fees(parsed.borrow_fees)
    rep = _report(store)
    assert [(d["trader_id"], d["amount_usd"]) for d in rep["allocated_dividends"]] == [("partner", 30)]
    assert [(b["trader_id"], b["fee_usd"]) for b in rep["allocated_borrows"]] == [("partner", -4)]


# ---- 期权成本价 ----


def test_option_cost_is_per_share_with_or_without_opening_fill(engine):
    """每股 5 买入的期权：找得到开仓成交和找不到，成本价都显示 5，涨跌幅都是 20%。"""
    opt = {"sec_type": "OPT", "con_id": 9, "multiplier": 100.0}
    pos = Position("AAA", 9, 4, 500, 6, 2400, 400, sec_type="OPT", multiplier=100)
    lots = [_report(engine.store, [pos])["open_lots"]]
    _add(engine.store, _fill("o1", "BOT", 2, 5, _t(12, 1), order_id=1, **opt))
    lots.append(_report(engine.store, [pos])["open_lots"])
    _add(engine.store, _fill("o2", "BOT", 2, 5, _t(12, 2), order_id=2, **opt))
    lots.append(_report(engine.store, [pos])["open_lots"])
    for [lot] in lots:
        assert (lot["qty"], lot["cost_price"], lot["market_value_usd"], lot["unrealized_pnl_usd"]) == (4, 5, 2400, 400)
        assert lot["unrealized_pct"] == pytest.approx(20)


# ---- 周末成交 ----


@pytest.mark.parametrize("preset", ["today", "month", "quarter", "all"])
@pytest.mark.parametrize(
    ("sold_at", "monday"),
    [
        (_t(12, 19), "2026-12-21"),  # 周六
        (_t(12, 20), "2026-12-21"),  # 周日
        (_t(10, 31), "2026-11-02"),  # 周六，下周一已是下个月
        (datetime(2026, 12, 19, 2, tzinfo=timezone.utc), "2026-12-21"),  # 周五美东晚上 9 点
    ],
)
def test_weekend_sale_shows_in_bookkeeping_right_away(engine, preset, sold_at, monday):
    _add(
        engine.store,
        _fill("w1", "BOT", 100, 10, sold_at - timedelta(days=2), order_id=1),
        _fill("w2", "SLD", 100, 12, sold_at, pnl=200, order_id=2),
    )
    now = sold_at + timedelta(hours=1)
    book = _book(engine.store, preset=preset, now_utc=now)
    assert book["general_ledger"]["stocks_realized_usd"] == 200
    assert [j["entry_date"] for j in book["journal"] if j["kind"] == "realized"] == [monday]
    assert book["cutoff_date"] <= now.date().isoformat()  # 手工记账默认日期仍是今天


# ---- 日报收益率和报告页一致 ----


@pytest.mark.parametrize(
    ("navs", "flows"),
    [
        ([1000, 1100, 550, 550, 560, 555, 570], {2: -550}),  # 转出一半
        ([1000, 1010, 11000, 11100, 11050, 11200, 11300], {2: 9900}),  # 转入大额
        ([1000, 1020, 1300, 1290, 1310, 1305, 1320], {2: 300, 4: -10}),
        ([1000, 990, 1005, 980, 1010, 1015, 1000], {}),
    ],
)
def test_daily_report_uses_same_returns_as_report_page(engine, navs, flows):
    from datetime import date

    from ibkr_engine.analytics import daily_report_markdown
    from ibkr_engine.models import AccountPnL
    from ibkr_engine.pnl_reports import account_return, compute_twr_series

    days = [date(2026, 12, 1) + timedelta(days=i) for i in range(len(navs))]
    engine.store.merge_flex_nav(
        [(d.isoformat(), n) for d, n in zip(days, navs, strict=True)], [(days[i].isoformat(), a) for i, a in flows.items()]
    )
    page = account_return(list(zip(days, navs, strict=True)), [(days[i], a) for i, a in flows.items()], "2026-01-01", days[-1].isoformat())
    sharpe = compute_twr_series(list(zip(days, navs, strict=True)), [(days[i], a) for i, a in flows.items()], days[1], days[-1])["sharpe"]
    hist = engine._history_block()
    total = hist["periods"]["inception"]
    assert round(total["pct"] * 100, 2) == page["pct"]
    assert round(hist["max_drawdown"]["pct"] * 100, 2) == page["max_drawdown_pct"]
    assert hist["sharpe"]["value"] == sharpe
    assert total["amount"] == navs[-1] - navs[0] - sum(flows.values())
    text = daily_report_markdown(day_et="2026-12-08", pnl=AccountPnL(0, 0, 0), positions=[], executions=[], history=hist)
    assert f"最大回撤：{page['max_drawdown_pct']:.2f}%" in text


def test_daily_report_says_not_enough_data_when_deposit_day_has_no_nav():
    from datetime import date

    from ibkr_engine.analytics import period_change

    out = period_change([(date(2026, 12, 1), 100.0), (date(2026, 12, 3), 220.0)], start=None, flows=[(date(2026, 12, 2), 100.0)])
    assert (out["amount"], out["pct"]) == (20, None)


# ---- 报表里的期权归到正股 ----

_CODE = "AAA   270115C00020000"


def _option_trade(eid: str, *, qty: int, price: float, pnl: float = 0, conid: str = "77", underlying: str = "AAA", desc: str = "AAA 15JAN27 20 C") -> str:
    under = f' underlyingSymbol="{underlying}"' if underlying else ""
    return (
        f'<Trade ibExecID="{eid}" ibOrderID="{abs(qty)}{eid[-1]}" symbol="{_CODE}"{under} description="{desc}" conid="{conid}" assetCategory="OPT"'
        f' multiplier="100" buySell="{"BUY" if qty > 0 else "SELL"}" quantity="{qty}" tradePrice="{price}" fifoPnlRealized="{pnl}"'
        f' tradeDate="20261{"202" if qty > 0 else "203"}" dateTime="20261{"202" if qty > 0 else "203"};110000" currency="USD"/>'
    )


@pytest.mark.parametrize("underlying", ["AAA", ""])
@pytest.mark.parametrize("filter_", ["", "=AAA"])
def test_flex_option_is_grouped_with_its_stock(engine, underlying, filter_):
    store = engine.store
    _add(store, _fill("s1", "BOT", 10, 20, _t(12, 1), order_id=1), _fill("s2", "SLD", 10, 21, _t(12, 2), pnl=10, order_id=2))
    engine._apply_flex_trades(
        _statement("<Trades>" + _option_trade("o1", qty=1, price=1, underlying=underlying) + _option_trade("o2", qty=-1, price=2, pnl=100, underlying=underlying) + "</Trades>").trades
    )
    rep = _report(store, symbol_filter=filter_)
    assert [(s["symbol"], s["closed_count"], s["net_pnl_usd"]) for s in rep["by_symbol"]] == [("AAA", 2, 110)]


@pytest.mark.parametrize("desc", ["", "AAA 15JAN27 20 C"])
@pytest.mark.parametrize("con_id", [0, 77])
def test_old_option_rows_keep_contract_owner_and_pairing(engine, con_id, desc):
    """库里原来存长代码的期权：读出来就归到正股，合约标识、归属不变；重新同步后库里也改过来。"""
    from ibkr_engine.manual_matching import build_manual_match_workbench
    from ibkr_engine.pnl_reports import _normalize_all_fills

    store = engine.store
    opt = {"sec_type": "OPT", "con_id": con_id, "multiplier": 100.0, "symbol": _CODE, "contract_desc": desc, "order_ref": "flex"}
    _add(store, _fill("o1", "BOT", 1, 1, _t(12, 2, 16), order_id=11, trade_date="2026-12-02", **opt), _fill("o2", "SLD", 1, 2, _t(12, 3, 16), order_id=12, pnl=100, trade_date="2026-12-03", **opt))
    _own(store, "o1", "partner")
    key = f"OPT:conid:{con_id}" if con_id else f"OPT:desc:{desc or _CODE}:USD"
    store.conn.execute(
        "INSERT INTO manual_match_groups(match_id, account_key, contract_key, symbol, owner_id, note, created_at, updated_at) VALUES ('m1', 'default', ?, ?, 'me', '', 'x', 'x')",
        (key, _CODE),
    )

    def check():
        fills = _normalize_all_fills(_raw(store))
        assert {(f["symbol"], f["contract_key"]) for f in fills} == {("AAA", key)}
        assert [(r["symbol"], r["trader_id"], r["net_pnl_usd"]) for r in _report(store)["round_trips"]] == [("AAA", "partner", 100)]
        assert [g["match_id"] for g in build_manual_match_workbench(store=store, raw_executions=_raw(store), symbol="AAA")["groups"]] == ["m1"]

    check()
    engine._apply_flex_trades(
        _statement("<Trades>" + "".join(_option_trade(e, qty=q, price=p, pnl=r, conid=str(con_id), desc=desc) for e, q, p, r in (("o1", 1, 1, 0), ("o2", -1, 2, 100))) + "</Trades>").trades
    )
    assert {r["symbol"] for r in _raw(store)} == {"AAA"}
    assert [r[0] for r in store.conn.execute("SELECT symbol FROM manual_match_groups")] == ["AAA"]
    check()


def test_resync_does_not_strip_space_from_class_share_symbol(engine):
    opt = {"sec_type": "OPT", "con_id": 5, "multiplier": 100.0, "order_ref": "flex"}
    _add(engine.store, _fill("k1", "BOT", 1, 1, _t(12, 2), symbol="BRK B", **opt))
    _add(engine.store, _fill("k1", "BOT", 1, 1, _t(12, 2), symbol="BRKB", **opt))
    assert _raw(engine.store)[0]["symbol"] == "BRK B"
    _add(engine.store, _fill("k2", "BOT", 1, 1, _t(12, 2), symbol="BRKB", **opt))
    _add(engine.store, _fill("k2", "BOT", 1, 1, _t(12, 2), symbol="BRK B", **opt))
    assert {r["symbol"] for r in _raw(engine.store)} == {"BRK B"}


@pytest.mark.parametrize(
    ("code", "root"),
    [("AAPL  261218C00200000", "AAPL"), ("AAPL1 261218C00200000", "AAPL"), ("AAPL261218P00200000", "AAPL"), ("AAPL", ""), ("BRK B", ""), ("ESZ6 C5000", "")],
)
def test_option_root(code, root):
    from ibkr_engine.lot_pairing import option_root

    assert option_root(code) == root


# ---- 批次和持仓对不上 ----


def _lots(rep: dict) -> list[tuple]:
    return sorted((x["trader_id"], x["qty"], round(x["cost_price"], 4), round(x["unrealized_pnl_usd"], 4), bool(x.get("pending_reason"))) for x in rep["open_lots"])


@pytest.mark.usefixtures("two_person_ledger")
@pytest.mark.parametrize(
    ("bought", "held", "avg", "price"),
    [(10, 100, 100, 110), (100, 10, 10_000, 11_000)],  # 一拆十、十合一
)
def test_split_position_uses_broker_cost_and_is_marked_for_review(engine, bought, held, avg, price):
    """1000 买入后拆股：成本价按券商的显示，浮盈全归买的人，标待核。"""
    _add(engine.store, _fill("b1", "BOT", bought, 1000, _t(12, 1), order_id=1))
    _own(engine.store, "b1", "partner")
    pnl = held * (price - avg)
    rep = _report(engine.store, [Position("AAA", 7, held, avg, price, held * price, pnl, multiplier=1)])
    assert _lots(rep) == [("partner", held, avg, pnl, True)]
    assert rep["open_lots"][0]["unrealized_pct"] == pytest.approx(10)


@pytest.mark.usefixtures("two_person_ledger")
def test_position_with_missing_early_buys_keeps_numbers_and_is_marked(engine):
    _add(engine.store, _fill("b1", "BOT", 60, 120, _t(12, 1), order_id=1))
    _own(engine.store, "b1", "partner")
    pos = Position("AAA", 7, 100, 120, 130, 13_000, 1000, multiplier=1)
    engine.store.save_trader_config({"position_overrides": {"STK:AAA:USD": "me"}})
    assert _lots(_report(engine.store, [pos])) == [("me", 40, 120, 400, True), ("partner", 60, 120, 600, True)]
    _add(engine.store, _fill("b2", "BOT", 40, 120, _t(12, 2), order_id=2))
    _own(engine.store, "b2", "me")
    assert _lots(_report(engine.store, [pos])) == [("me", 40, 120, 400, False), ("partner", 60, 120, 600, False)]


def test_position_note_in_bookkeeping_says_why_it_needs_review(engine):
    _add(engine.store, _fill("b1", "BOT", 10, 1000, _t(12, 1), order_id=1))
    book = _book(engine.store, [Position("AAA", 7, 100, 100, 110, 11_000, 1000, multiplier=1)], preset="all")
    [row] = [j for j in book["journal"] if j["kind"] == "unrealized"]
    assert (row["amount_usd"], row["needs_review"]) == (1000, True)
    assert "成本 100.00 · 成交和持仓数量对不上" in row["note"]


# ---- 非美元持仓 ----


def test_foreign_position_is_converted_with_latest_rate(engine):
    """2 种外币 + 美元：换成美元再加总；汇率用最近一次成交的。"""
    _add(
        engine.store,
        _fill("h1", "BOT", 1000, 25, _t(12, 1), symbol="2800", currency="HKD", fx_rate_to_base=0.12, order_id=1),
        _fill("e1", "BOT", 1, 50, _t(12, 1), symbol="EEE", currency="EUR", fx_rate_to_base=1.2, order_id=2),
        _fill("e2", "SLD", 1, 50, _t(12, 2), symbol="EEE", currency="EUR", fx_rate_to_base=1.25, order_id=3),
    )
    positions = [
        Position("2800", 1, 1000, 25, 26, 26_000, 1000, currency="HKD", multiplier=1),
        Position("FFF", 2, 10, 40, 44, 440, 40, currency="EUR", multiplier=1),
        Position("AAA", 3, 10, 10, 12, 120, 20, multiplier=1),
    ]
    rep = _report(engine.store, positions)
    got = {x["symbol"]: (round(x["market_value_usd"], 4), round(x["unrealized_pnl_usd"], 4), round(x["unrealized_pct"], 4)) for x in rep["open_lots"]}
    assert got == {"2800": (3120, 120, 4), "FFF": (550, 50, 10), "AAA": (120, 20, 20)}
    assert rep["open_summary"]["market_value_usd"] == pytest.approx(3790)
    assert rep["cards"]["all"]["unrealized_pnl_usd"] == pytest.approx(190)
    assert _book(engine.store, positions, preset="all")["general_ledger"]["stock_unrealized_usd"] == pytest.approx(190)


def test_position_without_rate_shows_dashes_and_is_left_out_of_totals(engine):
    from ibkr_engine.bookkeeping import export_bookkeeping_csv
    from ibkr_engine.trader_reports import export_positions_csv
    from ibkr_engine.web.report_html import export_report_html

    positions = [Position("GGG", 2, 10, 40, 44, 440, 40, currency="GBP", multiplier=1), Position("AAA", 3, 10, 10, 12, 120, 20, multiplier=1)]
    rep = _report(engine.store, positions)
    [lot] = [x for x in rep["open_lots"] if x["symbol"] == "GGG"]
    assert (lot["market_value_usd"], lot["unrealized_pnl_usd"], lot["cost_price"]) == (None, None, 40)
    assert rep["open_summary"]["market_value_usd"] == 120
    assert rep["open_summary"]["no_fx_symbols"] == ["GGG"]
    assert ",40.00,44.00,,,10.00%," in export_positions_csv(rep)
    html = export_report_html(rep)
    assert "GGG 没有汇率，没算进合计" in html and "None" not in html
    book = _book(engine.store, positions, preset="all")
    assert book["general_ledger"]["stock_unrealized_usd"] == 20
    assert book["general_ledger"]["no_fx_symbols"] == ["GGG"]
    assert [j["amount_usd"] for j in book["journal"] if j["symbol"] == "GGG"] == [None]
    assert ",0.00,1.0000,,持仓 10 股" in export_bookkeeping_csv(book)


def test_gifted_foreign_stock_is_not_converted_twice(engine):
    from ibkr_engine.gifted_stock import take_out_gift_positions

    lots = [{"symbol": "HHH", "sec_type": "STK", "direction": "long", "qty": 10, "price": 10, "fx_rate": 0.125, "open_comm_usd": 1.0}]
    [pos] = take_out_gift_positions([Position("HHH", 1, 12, 9, 12, 144, 36, currency="HKD", multiplier=1)], {"gift": {"left": {"HHH": 2}}, "open_lots": lots})
    assert pos["unrealized_pnl"] == 10 * 2 - 8  # 仍是港币，由报告统一换成美元


# ---- 融资利息 ----


def _cash(tx: str, amount: float, day: str = "20261203", kind: str = "Broker Interest Paid", **kw: str) -> str:
    attrs = {"levelOfDetail": "DETAIL", "currency": "USD", "description": "USD DEBIT INT", **kw}
    extra = " ".join(f'{k}="{v}"' for k, v in attrs.items())
    return f'<CashTransaction type="{kind}" transactionID="{tx}" amount="{amount}" reportDate="{day}" {extra} />'


def _accrued(start: str, end: str, amount: float) -> str:
    return f'<InterestAccrualsCurrency currency="USD" fromDate="{start}" toDate="{end}" interestAccrued="{amount}" accrualReversal="0" endingAccrualBalance="{amount}" />'


def _apply_interest(engine, cash: str = "", accruals: str = "", other: str = "") -> None:
    parsed = _statement(f"<CashTransactions>{cash}</CashTransactions><InterestAccruals>{accruals}</InterestAccruals>{other}")
    engine._apply_flex_extras(parsed)


def _interest(engine, **kw) -> dict:
    kw = {"preset": "all", **kw}
    return _book(engine.store, [], **kw)


def test_interest_books_actual_charges_and_ignores_daily_accruals(engine):
    """每天同步一次、计提区间互相重叠；真实扣款 -30、入账 +4，另有汇总行。"""
    cash = _cash("1", -30) + _cash("2", 4, kind="Broker Interest Received") + _cash("", -26, levelOfDetail="SUMMARY")
    for end in ("20261201", "20261202", "20261203"):
        _apply_interest(engine, cash, _accrued("20261130" if end > "20261201" else "20261120", end, -50))
    book = _interest(engine)
    assert book["general_ledger"]["borrow_and_interest_usd"] == -26
    assert book["general_ledger"]["pending_reconcile_count"] == 0
    assert sorted(j["amount_usd"] for j in book["journal"] if j["target_kind"] == "int") == [-30, 4]
    assert _report(engine.store, [])["cards"]["all"]["margin_interest_usd"] == -26


def test_interest_in_foreign_currency_is_converted_or_left_pending(engine):
    _apply_interest(engine, _cash("1", -100, currency="HKD", fxRateToBase="0.125") + _cash("2", -100, currency="HKD"))
    book = _interest(engine)
    assert book["general_ledger"]["borrow_and_interest_usd"] == -12.5
    assert book["general_ledger"]["pending_reconcile_count"] == 1
    assert sorted((j["amount_usd"] is None, j["raw_amount"]) for j in book["journal"]) == [(False, 100), (True, 100)]
    _apply_interest(engine, _cash("2", -100, currency="HKD", fxRateToBase="0.125"))
    _apply_interest(engine, _cash("2", -100, currency="HKD"))  # 后来的报表又缺汇率，不倒退
    assert _interest(engine)["general_ledger"]["borrow_and_interest_usd"] == -25


def test_borrow_fee_charge_is_not_counted_twice(engine):
    """借券费已按每日明细入账，月初那笔汇总扣款不再算。"""
    daily = '<HardToBorrowDetails><HardToBorrowDetail symbol="AAA" valueDate="20261201" quantity="10" price="10" borrowFee="-7" borrowFeeRate="0.5" currency="USD" fxRateToBase="1" /></HardToBorrowDetails>'
    _apply_interest(engine, _cash("1", -30) + _cash("2", -7, description="USD BORROW FEES"), other=daily)
    assert _interest(engine)["general_ledger"]["borrow_and_interest_usd"] == -37


@pytest.mark.usefixtures("two_person_ledger")
def test_interest_without_and_then_with_transaction_id_is_one_row(engine):
    _apply_interest(engine, _cash("", -30) + _cash("", -30))
    engine.store.assign_ledger_owners([("int", v["interest_key"]) for v in engine.store.list_flex_interest_vouchers()], "partner")
    _apply_interest(engine, _cash("1", -30) + _cash("2", -30))
    _apply_interest(engine, _cash("", -30) + _cash("", -30))
    rows = [j for j in _interest(engine)["journal"] if j["target_kind"] == "int"]
    assert sorted((j["target_id"], j["amount_usd"], j["person_id"]) for j in rows) == [("tx_1", -30, "partner"), ("tx_2", -30, "partner")]


@pytest.mark.usefixtures("two_person_ledger")
def test_interest_keeps_owner_set_on_old_accruals(engine):
    """以前把 11 月的计提归给合作：12 月初的扣款沿用；别的月份、之后手工改过的不动。"""
    _apply_interest(engine, accruals=_accrued("20261101", "20261130", -30))
    [old] = engine.store.list_flex_interest_vouchers()
    engine.store.assign_ledger_owners([("int", old["interest_key"])], "partner")
    cash = _cash("1", -30) + _cash("2", -20, day="20261005")
    _apply_interest(engine, cash)

    def owners() -> dict:
        return {j["target_id"]: j["person_id"] for j in _interest(engine)["journal"] if j["target_kind"] == "int"}

    assert owners() == {"tx_1": "partner", "tx_2": "me"}
    assert {p["id"]: p["expense_usd"] for p in _interest(engine)["by_person"]} == {"partner": -30, "me": -20}
    engine.store.assign_ledger_owners([("int", "tx_1")], "me")
    _apply_interest(engine, cash)
    assert owners() == {"tx_1": "me", "tx_2": "me"}
    assert engine.store.list_ledger_owner_assignments()[("int", old["interest_key"])] == "partner"


def test_page_says_when_report_has_no_interest_charge(engine):
    def cost_row(**kw) -> tuple:
        [row] = [r for s in _interest(engine, **kw)["general_ledger"]["sections"] for r in s["rows"] if r["key"] == "broker_cost"]
        return row["label"], row["amount_usd"]

    _apply_interest(engine, accruals=_accrued("20261101", "20261130", -30))
    assert cost_row() == ("资金与借券成本（报表里没有利息扣款）", None)
    _apply_interest(engine, _cash("1", -30))
    assert cost_row() == ("资金与借券成本", -30)
    november = {"preset": "custom", "start_str": "2026-11-01", "end_str": "2026-11-30"}
    assert cost_row(**november) == ("资金与借券成本", 0)  # 报表里有，只是不在这个月


@pytest.mark.usefixtures("two_person_ledger")
@pytest.mark.parametrize("tx", ["", "1"])
def test_interest_from_saved_report_matches_live_report(engine, tx):
    """升级后先读存下来的 last.xml（账户已脱敏），再同步原始报表：归属沿用，同一笔不算两遍。"""
    def _apply(body: str, *, saved: bool = False) -> None:
        parsed = _statement(body, account="DU0000000")
        engine._apply_flex_extras(parse_flex_statement(parsed.raw_redacted) if saved else parsed)

    _apply(f'<InterestAccruals>{_accrued("20261101", "20261130", -30)}</InterestAccruals>')
    [old] = engine.store.list_flex_interest_vouchers()
    engine.store.assign_ledger_owners([("int", old["interest_key"])], "partner")
    cash = f"<CashTransactions>{_cash(tx, -30)}</CashTransactions>"
    _apply(cash, saved=True)
    _apply(cash)
    assert [(j["amount_usd"], j["person_id"]) for j in _interest(engine)["journal"] if j["target_kind"] == "int"] == [(-30, "partner")]


def test_old_database_gets_interest_columns_and_can_run_twice(tmp_path):
    import sqlite3

    from ibkr_engine.db import init_db

    path = tmp_path / "old.sqlite"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE flex_interest_vouchers (interest_key TEXT PRIMARY KEY, from_date TEXT NOT NULL, to_date TEXT NOT NULL, "
        "post_date TEXT NOT NULL, account_masked TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD', "
        "interest_accrued REAL NOT NULL DEFAULT 0, accrual_reversal REAL NOT NULL DEFAULT 0, ending_balance REAL NOT NULL DEFAULT 0, "
        "amount_usd REAL NOT NULL, is_period_accrual INTEGER NOT NULL DEFAULT 1, pending_reconcile INTEGER NOT NULL DEFAULT 0, "
        "superseded INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT '')"
    )
    raw.execute("INSERT INTO flex_interest_vouchers(interest_key, from_date, to_date, post_date, amount_usd) VALUES ('k', '2026-11-01', '2026-11-30', '2026-11-30', -5)")
    raw.commit()
    raw.close()
    for _ in range(2):
        conn = init_db(path)
        assert [tuple(r) for r in conn.execute("SELECT interest_key, amount_usd, source, raw_amount FROM flex_interest_vouchers")] == [("k", -5, "accrual", 0)]
        conn.close()


def test_broker_rate_reaches_fills_and_flex_rate_wins(engine, cfg):
    """第一次买英镑股票：成交先到、汇率后到，也要按真实汇率换；对账单给了汇率以后，Gateway 的不再盖回去。"""
    from types import SimpleNamespace

    from ibkr_engine.ib.ibapi_session import IbapiBroker

    broker = IbapiBroker(cfg)
    contract = SimpleNamespace(symbol="GGG", currency="GBP", secType="STK", conId=2, multiplier="")
    broker._on_exec(contract, SimpleNamespace(execId="g1", side="BOT", shares=10, price=40, time="20261201 15:00:00 UTC"))
    _add(engine.store, *broker.executions())
    assert _report(engine.store, [])["open_summary"]["no_fx_fills"] == ["GGG"]

    broker._on_exchange_rate("BASE", "1.00")
    broker._on_exchange_rate("GBP", "1.30")
    broker._on_exec(contract, SimpleNamespace(execId="g2", side="SLD", shares=10, price=44, time="20261201 16:00:00 UTC"))
    _add(engine.store, *broker.executions())
    rates = lambda: dict(engine.store.conn.execute("SELECT exec_id, fx_rate_to_base FROM observed_executions").fetchall())  # noqa: E731
    assert rates() == {"g1": 1.3, "g2": 1.3}
    assert _report(engine.store, [])["open_summary"]["no_fx_fills"] == []

    _add(engine.store, _fill("g1", "BOT", 10, 40, _t(12, 1), symbol="GGG", currency="GBP", order_ref="flex", trade_date="2026-12-01", fx_rate_to_base=1.25))
    _add(engine.store, *broker.executions())
    assert rates() == {"g1": 1.25, "g2": 1.3}
