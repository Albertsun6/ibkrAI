"""个股详情页（#52 第一版）：只读白名单、按需取数节奏、缓存、页面数据、列表链接。"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS
from ibkr_engine.ib import detail_feed as feed_mod
from ibkr_engine.ib.allowlist import MethodNotAllowed, assert_allowed
from ibkr_engine.ib.detail_feed import DetailFeed, ib_symbol
from ibkr_engine.ib.fake import fake_daily_bars
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.ib.safe_client import OrderSubmitForbidden, WriteAccessForbidden
from ibkr_engine.models import ObservedExecution, ObservedOrder, Position
from ibkr_engine.stock_detail import chart_series, moving_average, normalize_symbol, same_symbol
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.lists import build_lists, stock_href

ENGINE_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PICKS = ENGINE_ROOT / "tests" / "fixtures" / "stock_picks_example.json"
WEB = ENGINE_ROOT / "src" / "ibkr_engine" / "web"


# ---------- 白名单 ----------


def test_allowlist_adds_only_readonly_detail_methods():
    for name in ("reqContractDetails", "reqHistoricalData", "cancelHistoricalData"):
        assert name in ALLOWED_ECLIENT_METHODS
        assert_allowed(name)
    # 新闻三件按 #52 第 7 条先放进名单；第一版页面不发。
    for name in ("reqNewsProviders", "reqHistoricalNews", "reqNewsArticle"):
        assert name in ALLOWED_ECLIENT_METHODS
    # 下单相关永远不放。
    for name in ("placeOrder", "cancelOrder", "reqGlobalCancel"):
        with pytest.raises(OrderSubmitForbidden):
            assert_allowed(name)
    with pytest.raises(WriteAccessForbidden):
        assert_allowed("reqOpenOrders")
    with pytest.raises(MethodNotAllowed):
        assert_allowed("reqFundamentalData")  # IB 已在 10.47 移除，也不用


def test_detail_code_never_mentions_order_calls():
    for rel in (
        "src/ibkr_engine/ib/detail_feed.py",
        "src/ibkr_engine/stock_detail.py",
        "src/ibkr_engine/web/static/stock-detail.js",
    ):
        text = (ENGINE_ROOT / rel).read_text(encoding="utf-8")
        for bad in ("placeOrder", "cancelOrder", "reqGlobalCancel", "/actions/", "confirm_and_submit", "trading_enabled"):
            assert bad not in text, (rel, bad)
    js = (WEB / "static" / "stock-detail.js").read_text(encoding="utf-8")
    # 页头「返回」之外只有走势图周期/指标按钮，没有表单、没有下单。
    assert 'id="stock-back"' in js
    assert "sd-chart-btn" in js and "data-view" in js
    assert "<form" not in js
    assert "method: \"POST\"" not in js and "method:'POST'" not in js


# ---------- 纯函数 ----------


def test_symbol_normalization():
    assert normalize_symbol("brk b") == "BRK.B"
    assert normalize_symbol(" AAPL ") == "AAPL"
    assert normalize_symbol("<script>") is None
    assert normalize_symbol("") is None
    assert same_symbol("BRK B", "BRK.B")
    assert not same_symbol("AAPL", "AAP")
    assert ib_symbol("BRK.B") == "BRK B"
    assert stock_href("BRK B") == "#stock/BRK.B"
    assert stock_href("AAPL", "options") == "#stock/AAPL?s=options"


def test_moving_average_and_half_year_series():
    assert moving_average([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]
    bars = fake_daily_bars(100.0, days=252)
    series = chart_series(bars)
    assert len(series) == 126
    # 用一年数据算均线，半年图第一根就有 50 日均线。
    assert series[0]["ma50"] is not None and series[0]["ma20"] is not None
    closes = [b["close"] for b in bars]
    assert series[-1]["ma20"] == pytest.approx(sum(closes[-20:]) / 20, rel=1e-6)
    # 成交量按 100 股一手换算（待实测）。
    assert series[-1]["volume"] == bars[-1]["volume"] * 100


# ---------- 按需取数与节奏 ----------


class _Rec:
    def __init__(self, ok: bool = True) -> None:
        self.calls: list[tuple] = []
        self.ok = ok
        self.req = 5000

    def send(self, method, *args, now=None):
        self.calls.append((method, args))
        return self.ok

    def next_req(self):
        self.req += 1
        return self.req

    def contract(self, symbol, con_id):
        return SimpleNamespace(symbol=symbol, conId=con_id)

    def names(self):
        return [c[0] for c in self.calls]


def _bar(day: str, close: float):
    return SimpleNamespace(date=day.replace("-", ""), open=close, high=close + 1, low=close - 1, close=close, volume=10)


def _details(con_id=265598, currency="USD", primary="NASDAQ"):
    c = SimpleNamespace(conId=con_id, symbol="AAPL", currency=currency, primaryExchange=primary, exchange="SMART")
    return SimpleNamespace(contract=c, longName="APPLE INC", industry="Technology", category="Computers",
                           subcategory="Computers", stockType="COMMON", timeZoneId="US/Eastern", minTick=0.01)


def _listed(con_id, symbol, primary, stock_type, currency="USD", long_name=""):
    c = SimpleNamespace(conId=con_id, symbol=symbol, currency=currency, primaryExchange=primary, exchange="SMART")
    return SimpleNamespace(
        contract=c,
        longName=long_name,
        industry="",
        category="",
        subcategory="",
        stockType=stock_type,
        timeZoneId="US/Eastern",
        minTick=0.01,
    )


def test_contract_end_keeps_nyse_limited_partnership_units(tmp_path):
    """BEP 是有限合伙。多个结果时留纽交所的合伙单位，不留粉单，也不留优先股。"""
    rec = _Rec()
    feed = DetailFeed(tmp_path)
    feed.want("BEP", now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    req = rec.calls[0][1][0]
    feed.on_contract_details(req, _listed(1, "BEP", "PINK", "COMMON", long_name="BEP PINK"))
    feed.on_contract_details(req, _listed(2, "BEP", "NYSE", "PREFERRED", long_name="BEP PREFERRED"))
    feed.on_contract_details(
        req,
        _listed(3, "BEP", "NYSE", "LP", long_name="Brookfield Renewable Partners L.P."),
    )
    feed.on_contract_details(req, _listed(4, "BEP", "TSE", "COMMON", currency="CAD", long_name="BEP CAD"))
    feed.on_contract_end(req)
    st = feed.state("BEP", now=1.0)
    assert st["con_id"] == 3
    assert st["contract"]["primary_exchange"] == "NYSE"
    assert st["contract"]["stock_type"] == "LP"
    assert st["contract"]["long_name"] == "Brookfield Renewable Partners L.P."


def test_feed_contract_first_then_stream_and_bars(tmp_path):
    rec = _Rec()
    feed = DetailFeed(tmp_path)
    feed.want("AAPL", now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    assert rec.names() == ["reqContractDetails"]
    req = rec.calls[0][1][0]
    feed.on_contract_details(req, _details())
    feed.on_contract_end(req)
    feed.pump(rec.send, rec.next_req, rec.contract, now=1.0)
    assert rec.names() == ["reqContractDetails", "reqMktData", "reqHistoricalData"]
    mkt = rec.calls[1][1]
    assert mkt[1].conId == 265598 and mkt[2] == "165,106"
    hist = rec.calls[2][1]
    assert hist[3:7] == ("1 Y", "1 day", "TRADES", 1)
    hist_req = hist[0]
    feed.on_hist_bar(hist_req, _bar("2026-10-01", 10.0))
    feed.on_hist_bar(hist_req, _bar("2026-10-02", 11.0))
    feed.on_hist_end(hist_req)
    st = feed.state("AAPL", now=2.0)
    assert [b["date"] for b in st["bars"]] == ["2026-10-01", "2026-10-02"]
    assert st["contract"]["long_name"] == "APPLE INC" and st["con_id"] == 265598
    # 新鲜的日 K 不重取。
    feed.pump(rec.send, rec.next_req, rec.contract, now=30.0)
    assert rec.names().count("reqHistoricalData") == 1
    # 磁盘缓存：新进程（断线）也能看到上次的日 K 和合约。
    again = DetailFeed(tmp_path).state("AAPL")
    assert len(again["bars"]) == 2 and again["contract"]["primary_exchange"] == "NASDAQ"


def test_feed_quote_ticks_and_market_data_type(tmp_path):
    rec = _Rec()
    feed = DetailFeed(tmp_path)
    feed.want("NOK", con_id=1234, now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    # 有 conId 就不必等合约资料，同一拍把三类请求都发出去。
    assert rec.names() == ["reqContractDetails", "reqMktData", "reqHistoricalData"]
    stream_req = rec.calls[1][1][0]
    assert feed.on_market_data_type(stream_req, 3)
    feed.on_tick_price(stream_req, 68, 5.12)  # 延时最新价
    feed.on_tick_price(stream_req, 75, 5.0)
    feed.on_tick_price(stream_req, 24, 0.316)  # 标的隐含波动率
    feed.on_tick_size(stream_req, 21, 250000)
    st = feed.state("NOK")
    assert st["quote"]["last"] == 5.12 and st["quote"]["close"] == 5.0
    assert st["quote"]["implied_vol"] == pytest.approx(0.316)
    feed.on_tick_price(stream_req, 24, 0)
    assert "implied_vol" not in feed.state("NOK")["quote"]
    assert st["quote"]["avg_volume_90d"] == 250000
    assert st["md_type"] == 3 and st["md_type_zh"] == "延时"
    # 不认识的 reqId 不吞。
    assert not feed.on_tick_price(999999, 4, 1.0)


def test_feed_pacing_same_symbol_window_and_in_flight(tmp_path, monkeypatch):
    rec = _Rec()
    feed = DetailFeed(None)
    for sym in ("AAA", "BBB", "CCC"):
        feed.want(sym, con_id=1, now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    # 同时在途最多 2 条日 K。
    assert rec.names().count("reqHistoricalData") == 2
    # 行情流最多 3 只。
    assert rec.names().count("reqMktData") == 3
    # 第一条出错（无权限）→ 30 分钟内不再取这只。
    first = next(c for c in rec.calls if c[0] == "reqHistoricalData")
    sym_first = first[1][1].symbol
    assert feed.on_error(first[1][0], 162, "Historical Market Data Service error message:No market data permissions")
    feed.pump(rec.send, rec.next_req, rec.contract, now=1.0)
    hist_syms = [c[1][1].symbol for c in rec.calls if c[0] == "reqHistoricalData"]
    assert hist_syms.count(sym_first) == 1
    assert len(hist_syms) == 3  # 空出的名额给了第三只
    st = feed.state(sym_first, now=1.0)
    assert "162" in st["bars_error"] and st["bars_wait_sec"] > 1700
    # 超时 60 秒 → cancelHistoricalData，并退避。
    for sym in ("AAA", "BBB", "CCC"):
        feed.want(sym, now=61.5)
    feed.pump(rec.send, rec.next_req, rec.contract, now=61.5)
    assert rec.names().count("cancelHistoricalData") == 2


def test_feed_window_cap_50_per_10_minutes(monkeypatch):
    monkeypatch.setattr(feed_mod, "HIST_MAX_IN_FLIGHT", 100)
    monkeypatch.setattr(feed_mod, "MAX_STREAMS", 0)
    rec = _Rec()
    feed = DetailFeed(None)
    for i in range(60):
        feed.want(f"S{i}", con_id=i + 1, now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    assert rec.names().count("reqHistoricalData") == 50


def test_feed_same_symbol_gap_and_stream_release():
    rec = _Rec()
    feed = DetailFeed(None)
    feed.want("AAPL", con_id=1, now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    hist_req = next(c[1][0] for c in rec.calls if c[0] == "reqHistoricalData")
    feed.on_hist_end(hist_req)  # 空结果 → 出错退避
    st = feed.state("AAPL", now=1.0)
    assert st["bars_error"] == "IB 没有返回日 K"
    feed.want("AAPL", now=5.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=5.0)
    assert rec.names().count("reqHistoricalData") == 1
    # 页面关掉超过 90 秒 → 退订行情。
    feed.pump(rec.send, rec.next_req, rec.contract, now=200.0)
    assert "cancelMktData" in rec.names()
    assert feed.open_stream_ids() == []


def test_feed_ignores_info_codes_and_unknown_requests():
    rec = _Rec()
    feed = DetailFeed(None)
    feed.want("AAPL", con_id=1, now=0.0)
    feed.pump(rec.send, rec.next_req, rec.contract, now=0.0)
    stream_req = next(c[1][0] for c in rec.calls if c[0] == "reqMktData")
    assert feed.on_error(stream_req, 10167, "Displaying delayed market data")
    assert feed.state("AAPL")["streaming"] is True
    assert not feed.on_error(-1, 2104, "farm ok")
    assert not feed.on_error(424242, 200, "unknown")


def test_ibapi_broker_detail_requests_go_through_allowlist(cfg):
    class Sess:
        def __init__(self):
            self.calls = []

        def __getattr__(self, name):
            def _rec(*args, **kwargs):
                self.calls.append(name)

            return _rec

    sess = Sess()
    broker = IbapiBroker(cfg, session=sess)
    broker._accounts = ["DU00000000"]
    broker._mark_connected(now=1000.0)
    broker.detail.want("AAPL", con_id=265598, now=1000.0)
    broker.request_refresh(now=1001.0)
    assert {"reqContractDetails", "reqMktData", "reqHistoricalData"} <= set(sess.calls)
    # 详情页请求的 354 不触发全局切延时。
    hist_req = broker.detail.open_hist_ids()[0]
    broker.on_ib_error(hist_req, 354, "Requested market data is not subscribed")
    assert broker._delayed_switched is False
    assert "354" in broker.detail_state("AAPL")["bars_error"]
    # 断开时退订详情页行情。
    before = sess.calls.count("cancelMktData")
    broker.disconnect()
    assert sess.calls.count("cancelMktData") == before + 1
    assert broker.detail.open_stream_ids() == []


# ---------- 页面数据 /api/stock ----------


def _with_holdings(fake):
    fake.set_positions(
        [
            Position("AAPL", 265598, qty=120.5, avg_cost=150.25, market_price=190.0, market_value=22895.0,
                     unrealized_pnl=4789.38, sec_type="STK"),
            Position("AAPL", 7001, qty=-2, avg_cost=310.0, market_price=2.5, market_value=-500.0, unrealized_pnl=120.0,
                     sec_type="OPT", expiry="2026-11-20", strike=200.0, right="CALL", multiplier=100,
                     local_symbol="AAPL  261120C00200000"),
            Position("NOK", 6688, qty=1000, avg_cost=4.1, market_price=5.0, market_value=5000.0, unrealized_pnl=900.0,
                     sec_type="STK"),
        ]
    )
    fake.inject_open_order(ObservedOrder(ib_order_id=77, symbol="AAPL", side="SELL", qty=10, filled=0, remaining=10,
                                         limit_price=210.0, status="Submitted"))
    fake.inject_execution(ObservedExecution(exec_id="e1", ib_order_id=55, symbol="AAPL", side="BOT", qty=5, price=188.0,
                                            time=None, con_id=265598))


def test_api_stock_open_without_login_and_validates_symbol(engine):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    engine.start()
    client = TestClient(create_app(engine))
    opened = client.get("/api/stock/AAPL", follow_redirects=False)
    assert opened.status_code != 401
    assert opened.status_code != 302
    assert client.get("/api/stock/%3Cscript%3E").status_code == 404
    page = client.get("/stock/brk%20b", follow_redirects=False)
    assert page.status_code == 302 and page.headers["location"] == "/#stock/BRK.B"


def test_api_stock_picks_symbol_with_holdings_and_chart(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    _with_holdings(fake)
    fake.set_detail(
        "AAPL",
        bars=fake_daily_bars(150.0),
        bars_fetched_at="2026-10-04T12:00:00+00:00",
        bars_fresh=True,
        quote={"last": 191.2, "bid": 191.1, "ask": 191.3, "close": 190.0, "high_52w": 240.0, "low_52w": 160.0,
               "volume": 400000, "avg_volume_90d": 520000},
        md_type=1,
        contract={"con_id": 265598, "long_name": "APPLE INC", "industry": "Technology", "category": "Computers",
                  "subcategory": "Computers", "primary_exchange": "NASDAQ"},
    )
    engine.start()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/aapl").json()
    assert data["ok"] and data["symbol"] == "AAPL" and data["connected"] is True
    assert data["header"]["name_zh"] == "苹果" and data["header"]["in_picks"] and data["header"]["held"]
    q = data["quote"]
    assert q["status"] == "live" and q["status_zh"] == "实时"
    assert q["change"] == pytest.approx(1.2) and q["change_pct"] == pytest.approx(1.2 / 190.0)
    assert q["volume"] == 400000 and q["avg_volume_90d"] == 520000 and q["hilo_source"].startswith("IB")
    assert data["chart"]["status"] == "ok" and data["chart"]["days"] == 126
    h = data["holdings"]
    assert len(h["stocks"]) == 1 and len(h["options"]) == 1 and h["options"][0]["right"] == "CALL"
    assert [o["ib_order_id"] for o in h["orders"]] == [77]
    assert [e["exec_id"] for e in h["executions"]] == ["e1"]
    assert all(p["symbol"] == "AAPL" for p in h["stocks"] + h["options"])  # 不混进 NOK
    company = {r["label"]: r for r in data["company"]["rows"]}
    assert company["英文名"]["value"] == "Apple Inc."
    assert company["IB 行业分类（英文）"]["value"] == "Technology / Computers / Computers"
    assert company["主交易所"]["value"] == "NASDAQ"
    assert company["公司介绍"]["kind"] == "long" and company["公司介绍"]["value"] == "—"
    assert company["介绍来源"]["value"] == "—" and company["介绍来源"]["empty"] and company["介绍来源"]["href"] == ""
    picks = {r["label"]: r for r in data["picks"]["rows"]}
    # 选股页原来展开行里的内容都在这里。
    assert picks["日均成交额"]["value"] == "123 亿美元"
    assert picks["日均成交股数"]["value"] == "5600 万股"
    assert picks["买卖点差"]["value"] == "0.012%"
    assert picks["点差来源"]["value"] == "报价"
    assert picks["入选理由"]["value"].startswith("EXAMPLE")
    assert picks["总部"]["value"] == "One Apple Park Way, Cupertino, CA"
    assert data["picks"]["sources"] == ["https://example.com/aapl"]
    assert "AAPL" in fake.detail_wanted


def test_api_stock_non_picks_holding_nok(engine, fake, tmp_path):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    _with_holdings(fake)
    engine.start()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/NOK").json()
    assert data["ok"] and data["header"]["in_picks"] is False
    assert data["header"]["name_zh"] == "诺基亚"
    assert data["picks"]["in_picks"] is False and "不在当前选股名单" in data["picks"]["message"]
    assert data["holdings"]["stocks"][0]["qty"] == 1000
    # 没有 IB 行情 → 状态「无」，价格退到持仓市价并说明。
    assert data["quote"]["status"] == "none"
    assert data["quote"]["last"] == 5.0 and "持仓" in data["quote"]["price_note"]
    assert data["chart"]["status"] == "loading"
    company = {r["label"]: r for r in data["company"]["rows"]}
    assert company["CEO（中文）"]["value"] == "—" and company["CEO（中文）"]["empty"]
    assert company["总部（中文）"]["value"] == "—" and company["介绍来源"]["value"] == "—"


def test_api_stock_when_gateway_down(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    fake.fail_next_connect()
    engine.start()
    assert not engine.broker.is_connected()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/JPM").json()
    assert data["ok"] and data["connected"] is False
    assert "未连接" in data["connection_zh"]
    assert data["quote"]["status"] == "none" and data["quote"]["last"] is None
    assert data["chart"]["status"] == "none" and "未连接" in data["chart"]["message"]
    assert data["holdings"]["stocks"] == [] and data["picks"]["in_picks"] is True
    # 列表页也说明原因，而不是只写「暂无」。
    page = client.get("/").text
    assert "未连接 IB Gateway（周末或断开），暂无数据" in page


def test_api_stock_gateway_down_hides_stale_quote_but_keeps_cached_bars(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    fake.set_detail("AAPL", bars=fake_daily_bars(150.0), bars_fresh=False,
                    quote={"last": 191.2, "bid": 191.1, "ask": 191.3, "close": 190.0}, md_type=1)
    fake.fail_next_connect()
    engine.start()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/AAPL").json()
    q = data["quote"]
    assert q["status"] == "none" and q["bid"] is None and q["ask"] is None and q["change"] is None
    assert q["last"] == pytest.approx(fake_daily_bars(150.0)[-1]["close"])
    assert "未连接" in q["price_note"]
    assert data["chart"]["status"] == "ok"  # 断开时仍显示上次缓存的日 K


def test_company_profile_file_is_optional_and_marked_translation(engine, fake, tmp_path):
    picks = tmp_path / "stock_picks.json"
    picks.write_text(EXAMPLE_PICKS.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "company_profiles.json").write_text(
        json.dumps(
            {
                "profiles": {
                    "NOK": {
                        "cik": "0000924613",
                        "sec_name": "NOKIA CORP",
                        "business_address": "KARAKAARI 7, ESPOO, Finland",
                        "headquarters": "Espoo, Finland",
                        "headquarters_zh": "芬兰埃斯波",
                        "fiscal_year_end": "1231",
                        "state_of_incorporation": "Finland",
                        "fetched_at": "2026-10-04",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    engine.cfg = replace(engine.cfg, stock_picks_path=picks)
    engine.start()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/NOK").json()
    rows = {r["label"]: r for r in data["company"]["rows"]}
    assert rows["总部（中文）"]["value"] == "芬兰埃斯波" and rows["总部（中文）"]["tag"] == "译文"
    assert rows["总部（英文）"]["value"] == "Espoo, Finland"
    assert rows["总部完整地址（SEC 登记，英文）"]["value"].startswith("KARAKAARI 7")
    assert rows["财年结束"]["value"] == "12 月 31 日"
    assert rows["SEC 档案"]["href"].endswith("CIK=0000924613")


# ---------- 列表链接 ----------


def test_lists_link_symbols_to_detail_page(engine, fake):
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    _with_holdings(fake)
    engine.start()
    snap = engine.snapshot()
    lists = build_lists(snap, {"ok": False}, engine.cfg.company_names_path)
    positions = str(lists["positions_table"])
    assert 'href="#stock/AAPL"' in positions and 'href="#stock/NOK"' in positions
    options = str(lists["options_table"])
    assert 'href="#stock/AAPL?s=options"' in options
    assert 'href="#stock/AAPL"' in str(lists["orders_table"])
    assert 'href="#stock/AAPL"' in str(lists["executions_table"])
    names = str(lists["names_table"])
    assert 'href="#stock/NOK"' in names and 'href="#stock/BRK.B"' in names
    # 合计行不是链接。
    assert 'href="#stock/%E5%90%88' not in positions


def test_dashboard_has_stock_page_and_assets(engine):
    engine.start()
    client = TestClient(create_app(engine))
    html = client.get("/").text
    assert 'id="page-stock" data-page="stock"' in html
    assert "/static/stock-detail.js" in html and "/static/stock-detail.css" in html
    # 不在顶部导航里（只从代码链接进）。
    nav = html.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert "#stock" not in nav
    js = (WEB / "static" / "dashboard.js").read_text(encoding="utf-8")
    assert 'ROUTE_ONLY = ["stock", "watch"]' in js and "[?&/]" in js
    css = (WEB / "static" / "stock-detail.css").read_text(encoding="utf-8")
    import re

    sizes = [int(x) for x in re.findall(r"font-size: (\d+)px", css)]
    assert sizes and min(sizes) >= 13  # 字号不缩小
    assert ".page-stock.is-active { display: block; overflow-y: auto;" in css
    detail_js = (WEB / "static" / "stock-detail.js").read_text(encoding="utf-8")
    assert "ibkr-detail-quote-collapsed" in detail_js
    assert "localStorage.getItem(QUOTE_COLLAPSE_KEY)" in detail_js
    assert "localStorage.setItem(QUOTE_COLLAPSE_KEY" in detail_js
    assert 'id="sd-quote-toggle"' in detail_js
    assert "收起" in detail_js and "展开" in detail_js
    assert "今日预期" in detail_js
    assert "买价" in detail_js and "卖价" in detail_js and "今开" in detail_js
    assert "最高" in detail_js and "最低" in detail_js and "成交量" in detail_js
    assert "昨收" in detail_js and "90 日均量" in detail_js and "52 周最高" in detail_js and "52 周最低" in detail_js
    render_bit = detail_js.split("function render()", 1)[1].split("function resizeChart", 1)[0]
    assert '"sd-top"' in render_bit and "renderQuote(d) + renderChart(d)" in render_bit
    assert "sd-top" in css and "sd-quote-bar" in css and "sd-chart-slot" in css
    assert "height: 520px" in css and "460px" not in css
    # 公司概况和选股仍是两列；行情不再跟走势图并排。
    assert "minmax(0, 1fr) minmax(0, 1.6fr)" in css


def test_list_table_js_links_and_no_picks_toggle():
    js = (WEB / "static" / "list-table.js").read_text(encoding="utf-8")
    assert "picks-toggle" not in js
    # ▾ 只出现在持仓「按标的」组行，不给选股页做展开。
    assert "▾" not in js.split("function buildGroupRow", 1)[0]
    assert 'function stockHref' in js and '"options"' in js
    assert "未连接 IB Gateway（周末或断开），暂无数据" in js


def test_list_table_js_stock_href_in_node(tmp_path):
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("没有 node")
    script = (
        "const L=require(%r);"
        "console.log(JSON.stringify([L.stockHref('BRK B'),L.stockHref('aapl','options'),L.stockHref('')]))"
    ) % str(WEB / "static" / "list-table.js")
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout.strip()
    assert json.loads(out) == ["#stock/BRK.B", "#stock/AAPL?s=options", ""]


def test_sec_profile_script_parses_submissions_and_seed_file_is_valid():
    import importlib.util
    import json as _json

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("fetch_sec_profiles", root / "scripts" / "fetch_sec_profiles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    prof = mod.profile_from_submissions(
        {
            "cik": "924613",
            "name": "NOKIA CORP",
            "sic": "3663",
            "sicDescription": "Radio & Tv Broadcasting & Communications Equipment",
            "fiscalYearEnd": "1231",
            "stateOfIncorporationDescription": "Finland",
            "addresses": {"business": {"street1": "KARAKAARI 7", "city": "ESPOO", "stateOrCountry": "H9",
                                         "zipCode": "02610", "isForeignLocation": 1, "country": "Finland"}},
        },
        "2026-10-04",
    )
    assert prof["cik"] == "0000924613"
    assert prof["business_address"].endswith("Finland")
    assert "United States" not in prof["business_address"]
    # NOK 的 SEC 州代码是 H9，有时不给 isForeignLocation / country。不能当成美国地址。
    bare = mod._address(
        {"street1": "KARAKAARI 7", "city": "ESPOO", "stateOrCountry": "H9", "zipCode": "02610"}
    )
    assert "United States" not in bare and "H9" not in bare and bare.endswith("02610")
    named = mod._address(
        {
            "street1": "KARAKAARI 7",
            "city": "ESPOO",
            "stateOrCountry": "H9",
            "stateOrCountryDescription": "Finland",
            "zipCode": "02610",
            "isForeignLocation": 0,
        }
    )
    assert named.endswith("Finland") and "United States" not in named and "H9" not in named
    us = mod._address(
        {"street1": "ONE APPLE PARK WAY", "city": "CUPERTINO", "stateOrCountry": "CA", "zipCode": "95014"}
    )
    assert us.endswith("United States") and "CA 95014" in us
    seed = _json.loads((root / "config" / "company_profiles.json").read_text(encoding="utf-8"))
    assert {"AAPL", "NOK", "ANT", "SPCX", "SNDK"} <= set(seed["profiles"])
    assert len(seed["profiles"]) == 35 and "VWRA" not in seed["profiles"]
    assert "United States" not in seed["profiles"]["NOK"]["business_address"]
    assert seed["profiles"]["AAPL"]["headquarters_zh"] == "美国加州库比蒂诺"
    assert seed["profiles"]["NOK"]["headquarters"] == "Espoo, Finland"
    for p in seed["profiles"].values():
        assert p["cik"] and p["fetched_at"]
        src = p["description_source"]
        assert src["form"] and src["filed"] and src["url"].startswith("https://")
        assert "来源：" in p["description"]


def test_company_profiles_render_source_row_and_strip_citation():
    """档案能加载；介绍行是长文本；有 description_source 时去掉末尾来源行，改放到「介绍来源」链接。"""
    from ibkr_engine.stock_detail import (
        _company_block,
        _description_body,
        _description_source_label,
        load_company_profiles,
    )

    path = ENGINE_ROOT / "config" / "company_profiles.json"
    profiles = load_company_profiles(path)
    assert set(profiles) == set(json.loads(path.read_text(encoding="utf-8"))["profiles"])
    assert len(profiles) == 35 and profiles["BRK.B"]["description_source"]["form"] == "10-K"
    nvda = profiles["NVDA"]
    assert "来源：" in nvda["description"]  # JSON 原文保留
    body = _description_body(nvda["description"], nvda["description_source"])
    assert body.startswith("英伟达开创了加速计算") and "来源：" not in body
    assert _description_source_label(nvda["description_source"]) == "英伟达 2026 财年 10-K，提交日 2026-02-25"
    assert profiles["SPCX"]["description_source"]["form"] == "424B4"
    assert _description_source_label(profiles["SPCX"]["description_source"]).startswith("SpaceX 招股说明书（424B4），提交日 ")
    xom = profiles["XOM"]
    assert xom["cik"] == "0002115436" and xom["description_source"]["filer_cik"] == "0000034088"
    for sym, prof in profiles.items():
        shown = _description_body(prof["description"], prof["description_source"])
        assert shown and "来源：" not in shown, sym
        label = _description_source_label(prof["description_source"])
        assert "提交日" in label and "http" not in label, sym
        block = _company_block(sym, None, SimpleNamespace(zh="", en=""), {}, prof)
        rows = {r["label"]: r for r in block["rows"]}
        assert rows["公司介绍"]["kind"] == "long" and rows["公司介绍"]["value"] == shown
        assert rows["介绍来源"]["kind"] == "link"
        assert rows["介绍来源"]["value"] == label
        assert rows["介绍来源"]["href"] == prof["description_source"]["url"]
        assert rows["介绍来源"]["empty"] is False
    # 持仓里这三只还没有手填总部 / CEO。
    for sym in ("CRCL", "IBKR", "INTC"):
        rows = {r["label"]: r for r in _company_block(sym, None, SimpleNamespace(zh="", en=""), {}, profiles[sym])["rows"]}
        assert rows["总部（中文）"]["value"] == "—" and rows["CEO（英文）"]["value"] == "—"

    kept = "收入来源：产品销售为主。 来源：苹果 2025 财年 10-K（提交日 2025-10-31）https://www.sec.gov/aapl.htm"
    assert _description_body(kept, None) == kept
    assert _description_body(kept, {"form": "10-K"}) == "收入来源：产品销售为主。"
    multiline = "第一段。\n来源：某文件（提交日 2024-01-02）https://example.com/a"
    assert _description_body(multiline, {"url": "https://example.com/a"}) == "第一段。"
    assert _description_source_label({"fiscal_year_zh": "2026 财年", "form": "10-K", "filed": "2026-02-25"}) == (
        "2026 财年 10-K，提交日 2026-02-25"
    )
    assert _description_source_label({}) == ""
    assert _description_source_label("nope") == ""

    empty = _company_block("ZZZ", None, SimpleNamespace(zh="", en=""), {}, {"description": "没有来源对象。"})
    rows = {r["label"]: r for r in empty["rows"]}
    assert rows["公司介绍"]["value"] == "没有来源对象。" and rows["公司介绍"]["kind"] == "long"
    assert rows["介绍来源"]["value"] == "—" and rows["介绍来源"]["empty"] and rows["介绍来源"]["href"] == ""
    bad = _company_block(
        "ZZZ",
        None,
        SimpleNamespace(zh="", en=""),
        {},
        {"description": "有介绍。", "description_source": {"text": "内部备忘", "url": "javascript:alert(1)"}},
    )
    rows = {r["label"]: r for r in bad["rows"]}
    assert rows["介绍来源"]["value"] == "内部备忘" and rows["介绍来源"]["href"] == ""

    css = (WEB / "static" / "stock-detail.css").read_text(encoding="utf-8")
    assert ".sd-dl-row.sd-long" in css
    js = (WEB / "static" / "stock-detail.js").read_text(encoding="utf-8")
    assert 'target="_blank" rel="noopener noreferrer"' in js
    assert 'r.kind === "long" ? " sd-long"' in js


def test_api_stock_description_source_is_a_link(engine, tmp_path):
    picks = tmp_path / "stock_picks.json"
    picks.write_text(EXAMPLE_PICKS.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "company_profiles.json").write_text(
        json.dumps(
            {
                "profiles": {
                    "aapl": {
                        "cik": "0000320193",
                        "description": "苹果设计、制造和销售智能手机。 来源：苹果 2025 财年 10-K（提交日 2025-10-31）https://www.sec.gov/aapl.htm",
                        "description_source": {
                            "form": "10-K",
                            "fiscal_year_zh": "2025 财年",
                            "filed": "2025-10-31",
                            "url": "https://www.sec.gov/aapl.htm",
                            "text_zh": "来源：苹果 2025 财年 10-K（提交日 2025-10-31）https://www.sec.gov/aapl.htm",
                        },
                        "fetched_at": "2026-10-05",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    engine.cfg = replace(engine.cfg, stock_picks_path=picks)
    engine.start()
    client = TestClient(create_app(engine))
    data = client.get("/api/stock/AAPL").json()
    rows = {r["label"]: r for r in data["company"]["rows"]}
    assert rows["公司介绍"]["kind"] == "long"
    assert rows["公司介绍"]["value"] == "苹果设计、制造和销售智能手机。"
    assert rows["介绍来源"]["value"] == "苹果 2025 财年 10-K，提交日 2025-10-31"
    assert rows["介绍来源"]["href"] == "https://www.sec.gov/aapl.htm"
    assert rows["介绍来源"]["kind"] == "link"


def test_browser_picks_click_opens_detail_and_back_works(engine, fake):
    """真浏览器：选股页点代码进详情；点行的空白处不跳；后退回选股页；NOK 也能打开。"""
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    from test_panel_push import live_server

    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    _with_holdings(fake)
    fake.set_quotes([replace(q, delayed=True, market_data_type=3) for q in fake.quotes()])
    minutes = [
        {"date": "2026-10-02", "time": stamp, "ts": "2026-10-02 " + stamp,
         "open": price, "close": price, "high": price, "low": price, "volume": 200}
        for stamp, price in [("09:30", 190.0), ("09:31", 191.2)]
    ]
    fake.set_detail("AAPL", bars=fake_daily_bars(150.0), bars_fresh=True,
                    chart_view="intraday", chart_use_rth=0, chart_bars=minutes, chart_fresh=True,
                    quote={"last": 191.2, "close": 190.0}, md_type=3)
    engine.start()
    app = create_app(engine)
    with live_server(app) as base:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(channel="chrome", headless=True,
                                             args=["--no-sandbox", "--disable-dev-shm-usage"])
            except Exception as exc:  # noqa: BLE001
                pytest.skip(f"没有可用的 Chrome：{exc}")
            page = browser.new_page(viewport={"width": 1280, "height": 760})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto(base + "/#picks")
                page.locator('#desk-tabs button[data-g="全部"]').click()
                page.wait_for_selector('#desk-tb tr[data-symbol="AAPL"]')
                assert page.locator("#desk-tb .picks-detail").count() == 0
                # 名称单元格只选中本行；代码链接才导航到完整详情。
                page.locator('#desk-tb tr[data-symbol="AAPL"] td[data-k="name"]').click()
                page.locator('#desk-tb tr.sel[data-symbol="AAPL"]').wait_for()
                assert page.url.endswith("#picks")
                page.locator('#desk-tb tr[data-symbol="AAPL"] a.stock-link').first.click()
                page.locator("#s-head").get_by_text("AAPL", exact=True).wait_for()
                assert "#stock/AAPL" in page.url
                page.locator("#s-head").get_by_text("延时", exact=True).wait_for()
                assert page.locator("#vStock form").count() == 0
                assert page.locator("#s-back").is_visible()
                periods = page.locator("#s-periods")
                for period in ("intraday", "day", "intraday"):
                    periods.locator(f'button[data-p="{period}"]').click()
                    periods.locator(f'button.on[data-p="{period}"]').wait_for()
                    page.locator("#big-chart svg").first.wait_for()
                page.go_back()
                assert page.url.endswith("#picks")
                page.locator('#desk-tabs button[data-g="关注"].on').wait_for()
                page.locator('#desk-tabs button[data-g="全部"]').click()
                page.locator('#desk-tb tr[data-symbol="AAPL"]').wait_for()
                page.goto(base + "/#stock/NOK?s=options")
                page.locator("#s-head").get_by_text("NOK", exact=True).wait_for()
                page.locator("#s-head").get_by_text("不在当前选股名单", exact=True).wait_for()
                assert errors == []
            finally:
                browser.close()


def test_api_stock_market_closed_uses_latest_bar_close_not_stale_close_tick(engine, fake):
    """实测：周末 IB 只给「收盘价」tick，而且是上上个交易日的；应显示最近一根日 K 收盘。"""
    engine.cfg = replace(engine.cfg, stock_picks_path=EXAMPLE_PICKS)
    bars = fake_daily_bars(150.0)
    fake.set_detail("AAPL", bars=bars, bars_fresh=True, quote={"close": 140.0, "avg_volume_90d": 46_010_000}, md_type=1)
    engine.start()
    client = TestClient(create_app(engine))
    q = client.get("/api/stock/AAPL").json()["quote"]
    assert q["last"] == pytest.approx(bars[-1]["close"])
    assert bars[-1]["date"] in q["price_note"] and "休市" in q["price_note"]
    assert q["change"] == pytest.approx(bars[-1]["close"] - 140.0)
    assert q["avg_volume_90d"] == 46_010_000  # 已是股数，不再 ×100
