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


def test_api_stock_picks_symbol_with_holdings_and_chart(engine, fake, tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.stock_detail.LEGACY_CONFIG_DIR", tmp_path)  # 不带程序自带的公司概况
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


def test_api_stock_non_picks_holding_nok(engine, fake, tmp_path, monkeypatch):
    monkeypatch.setattr("ibkr_engine.stock_detail.LEGACY_CONFIG_DIR", tmp_path)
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

    real_picks = Path(__file__).resolve().parents[1] / "config" / "stock_picks.json"
    engine.cfg = replace(engine.cfg, stock_picks_path=real_picks)
    _with_holdings(fake)
    fake.set_detail("AAPL", bars=fake_daily_bars(150.0), bars_fresh=True,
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
                page.wait_for_selector('#desk-tb tr[data-symbol="AAPL"]')
                assert page.locator("#picks-table .picks-detail").count() == 0
                # 点行里非链接的地方：不跳转、不展开。
                page.locator('#desk-tb tr[data-symbol="AAPL"] td').last.click()
                page.wait_for_timeout(200)
                assert page.url.endswith("#picks")
                page.locator('#desk-tb tr[data-symbol="AAPL"] a.stock-link').first.click()
                page.wait_for_selector("#stock-sec-header >> text=AAPL")
                assert "#stock/AAPL" in page.url
                page.wait_for_selector("#stock-sec-chart svg")
                assert "延时" in page.locator("#stock-sec-quote").inner_text()
                assert page.locator("#page-stock form").count() == 0
                assert page.locator("#stock-back").count() == 1
                assert page.locator(".sd-chart-btn[data-view='day'].is-on").count() == 1
                page.locator(".sd-chart-btn[data-view='intraday']").click()
                page.wait_for_selector("#stock-sec-chart >> text=分时")
                page.locator(".sd-chart-btn[data-view='day']").click()
                page.wait_for_selector("#stock-sec-chart svg")
                page.go_back()
                page.wait_for_selector('#desk-tb tr[data-symbol="AAPL"]')
                assert page.url.endswith("#picks")
                page.goto(base + "/#stock/NOK?s=options")
                page.wait_for_selector("#stock-sec-header >> text=NOK")
                assert "不在当前选股名单" in page.locator("#stock-sec-picks").inner_text()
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

    # BBO-only（无成交、无昨收、无日K）绝不拿买一/卖一充当 last
    fake.set_detail("CRWD", bars=[], bars_fresh=True, quote={"bid": 233.10, "ask": 233.60}, md_type=1)
    q_bbo = client.get("/api/stock/CRWD").json()["quote"]
    assert q_bbo["last"] is None and q_bbo["bid"] == 233.10 and q_bbo["ask"] == 233.60

    # 统一报价已选中官方收盘 110 时，详情内早盘 100 成交不得被贴上“收盘”+新时间戳
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI
    from ibkr_engine.stock_detail import _merge_unified_quote

    ts_1000 = int(_dt(2026, 12, 10, 10, 0, tzinfo=_ZI("America/New_York")).timestamp())
    det_q = {"last": 100.0, "last_ts": ts_1000, "price_note": "", "status": "live"}
    _merge_unified_quote(
        det_q,
        SimpleNamespace(
            unified_display_quote=lambda _s: {
                "last": 110.0,
                "label": "收盘",
                "price_source": "bar_close",
                "price_date": "2026-12-10",
                "quote_ts": 9999999,
                "prev": 105.0,
            }
        ),
        "AAPL",
        True,
    )
    assert det_q["last"] == 110.0 and det_q["display_label"] == "收盘" and det_q["price_source"] == "bar_close"

    # 18:00 盘后成交价恰好等于官方收盘价 110 时，display_label 保留“盘后”，不误贴“收盘”；单独 45 无 paired LAST 不虚增 last_ts
    ts_1800 = int(_dt(2026, 12, 10, 18, 0, tzinfo=_ZI("America/New_York")).timestamp())
    det_eq = {"last": 110.0, "last_ts": ts_1800, "price_note": "", "status": "live"}
    _merge_unified_quote(
        det_eq,
        SimpleNamespace(
            unified_display_quote=lambda _s: {
                "last": 110.0,
                "label": "收盘",
                "price_source": "bar_close",
                "price_date": "2026-12-10",
                "quote_ts": 9999999,
            }
        ),
        "AAPL",
        True,
    )
    assert det_eq["display_label"] == "盘后"

    # 停盘（周六）下带 clock 的引擎：主价统一对齐周五常规收盘、status_zh 为「已休市」、陈旧盘前 ext_last 自动校准为盘后价
    ts_fri_post = int(_dt(2026, 12, 11, 19, 59, tzinfo=_ZI("America/New_York")).timestamp())
    det_closed = {
        "last": 128.29,
        "last_ts": ts_fri_post,
        "prev_close": 125.57,
        "price_note": "",
        "status": "live",
        "status_zh": "实时",
        "ext_last": 125.29,
        "ext_session": "pre",
        "ext_session_zh": "盘前",
        "ext_time": "09:29",
        "ext_date": "2026-12-11",
    }
    sat_clock = SimpleNamespace(now_et=lambda: _dt(2026, 12, 12, 4, 36, tzinfo=_ZI("America/New_York")))
    _merge_unified_quote(
        det_closed,
        SimpleNamespace(
            clock=sat_clock,
            unified_display_quote=lambda _s: {
                "last": 127.53,
                "prev": 125.57,
                "chg": 1.96,
                "pct": 1.56,
                "label": "收盘",
                "price_source": "bar_close",
                "price_date": "2026-12-11",
                "post": 128.29,
                "stale": False,
                "frozen": False,
                "prior_close": False,
                "quote_ts": 9999999,
            },
        ),
        "NVDA",
        True,
    )
    assert det_closed["last"] == pytest.approx(127.53)
    assert det_closed["prev_close"] == pytest.approx(125.57)
    assert det_closed["change"] == pytest.approx(1.96)
    assert det_closed["display_label"] == "收盘"
    assert det_closed["status"] in {"frozen", "live", "close"}
    assert det_closed["ext_last"] == pytest.approx(128.29)
    assert det_closed["ext_session"] == "post" and det_closed["ext_session_zh"] == "盘后"
    assert det_closed["ext_time"] == "19:59"

    # F4 回归：同一交易日既有凌晨 night 又有当晚 19:59 post 时，不得将最新盘后倒退为凌晨夜盘或清空 19:59
    det_same_day = {
        "last": 127.53,
        "last_ts": ts_fri_post,
        "prev_close": 125.57,
        "price_note": "",
        "status": "frozen",
        "ext_last": 128.29,
        "ext_session": "post",
        "ext_session_zh": "盘后",
        "ext_time": "19:59",
        "ext_date": "2026-12-11",
    }
    _merge_unified_quote(
        det_same_day,
        SimpleNamespace(
            clock=sat_clock,
            unified_display_quote=lambda _s: {
                "last": 127.53,
                "prev": 125.57,
                "label": "收盘",
                "price_source": "bar_close",
                "price_date": "2026-12-11",
                "night": 126.10,
                "post": 128.29,
                "stale": False,
                "frozen": False,
                "prior_close": False,
                "quote_ts": 9999999,
            },
        ),
        "NVDA",
        True,
    )
    assert det_same_day["ext_session"] == "post" and det_same_day["ext_last"] == pytest.approx(128.29)
    assert det_same_day["ext_time"] == "19:59"

    from ibkr_engine.ib.detail_feed import DetailFeed
    from ibkr_engine.constants import TICK_LAST_TIMESTAMP

    df2 = DetailFeed(engine.cfg.data_dir / "df2_cache")
    df2.want("D45")
    st2 = df2._syms["D45"]
    st2.stream_req = 901
    df2._by_req[901] = ("D45", "stream")
    st2.quote = {"last": 100.0, "last_ts": ts_1000}
    st2.quote_at = float(ts_1000)
    df2.on_tick_string(901, TICK_LAST_TIMESTAMP, str(ts_1800))
    assert int(st2.quote["last_ts"]) == ts_1000

    # 同 req 上先到 45 后到 4 配对推进到 ts_1800；release + 重订新 stream_req 后，新 req 的单独 45 不得借旧 req 遗留的 LAST 推进到 ts_1900
    df2.on_tick_price(901, 4, 102.0)
    assert int(st2.quote["last_ts"]) == ts_1800
    df2.release("D45")
    st2.stream_req = 902
    df2._by_req[902] = ("D45", "stream")
    df2.on_tick_string(902, TICK_LAST_TIMESTAMP, str(ts_1800 + 3600))
    assert int(st2.quote["last_ts"]) == ts_1800

    ts_1600_exact = int(_dt(2026, 12, 10, 16, 0, 0, tzinfo=_ZI("America/New_York")).timestamp())
    for close_src in ("bar_close", "ib_close"):
        det_1600 = {"last": 110.0, "last_ts": ts_1600_exact, "price_note": "", "status": "live"}
        _merge_unified_quote(
            det_1600,
            SimpleNamespace(unified_display_quote=lambda _s, s=close_src: {"last": 110.0, "label": "收盘", "price_source": s, "price_date": "2026-12-10"}),
            "AAPL",
            True,
        )
        assert det_1600["display_label"] == "盘后" and int(det_1600["last_ts"]) == ts_1600_exact

    # 详情页 03:00 旧成交 90 在无日 K 时也应被已核验 ib_close 110 覆盖；旧未标时价格 release 后重订不能被新 req 的单独 45 推进 last_ts
    ts_0300 = int(_dt(2026, 12, 10, 3, 0, 0, tzinfo=_ZI("America/New_York")).timestamp())
    det_0300 = {"last": 90.0, "last_ts": ts_0300, "price_note": "", "status": "live"}
    _merge_unified_quote(
        det_0300,
        SimpleNamespace(unified_display_quote=lambda _s: {"last": 110.0, "label": "收盘", "price_source": "ib_close", "price_date": "2026-12-10"}),
        "AAPL",
        True,
    )
    assert det_0300["last"] == 110.0 and det_0300["display_label"] == "收盘"

    df3 = DetailFeed(engine.cfg.data_dir / "df3_cache")
    df3.want("UNTS")
    st3 = df3._syms["UNTS"]
    st3.stream_req = 905
    df3._by_req[905] = ("UNTS", "stream")
    df3.on_tick_price(905, 4, 75.0)
    df3.release("UNTS")
    st3.stream_req = 906
    df3._by_req[906] = ("UNTS", "stream")
    df3.on_tick_string(906, TICK_LAST_TIMESTAMP, str(ts_1800))
    assert int(st3.quote.get("last_ts") or 0) == 0

    # 已有 100 @ T 时，迟到 LAST=90 搭配旧时间戳 T-10 不得把 90 挂成 T，应保留 100 @ T
    df4 = DetailFeed(engine.cfg.data_dir / "df4_cache")
    df4.want("LATEP")
    st4 = df4._syms["LATEP"]
    st4.stream_req = 907
    df4._by_req[907] = ("LATEP", "stream")
    st4.quote = {"last": 100.0, "last_ts": ts_1800}
    df4.on_tick_price(907, 4, 90.0)
    assert st4.quote["last"] == 100.0
    df4.on_tick_string(907, TICK_LAST_TIMESTAMP, str(ts_1800 - 10))
    assert st4.quote["last"] == 100.0 and int(st4.quote["last_ts"]) == ts_1800
    # 随后新成交 LAST=110 配新时间戳 T+10 应正常提交 110 @ T+10；再先到 T+20 后到 LAST=120 应发布 120 @ T+20；延时 LAST=90 切 live 后配 T+30 不得升格成 live 90
    df4.on_tick_price(907, 4, 110.0)
    df4.on_tick_string(907, TICK_LAST_TIMESTAMP, str(ts_1800 + 10))
    assert st4.quote["last"] == 110.0 and int(st4.quote["last_ts"]) == ts_1800 + 10
    df4.on_tick_string(907, TICK_LAST_TIMESTAMP, str(ts_1800 + 20))
    df4.on_tick_price(907, 4, 120.0)
    assert st4.quote["last"] == 120.0 and int(st4.quote["last_ts"]) == ts_1800 + 20
    df4.on_market_data_type(907, 1)
    df4.on_tick_price(907, 68, 90.0)
    df4.on_market_data_type(907, 1)
    df4.on_tick_string(907, TICK_LAST_TIMESTAMP, str(ts_1800 + 30))
    assert st4.quote["last"] == 120.0 and int(st4.quote["last_ts"]) == ts_1800 + 20 and st4.md_type == 1

    # 冷流仅收到 68=90 -> 切 live -> 45=T+1 时不得把延迟 90 标成 live；冻结 md_type=2 下 LAST=90 -> 切 live -> 45=T+1 不得推 90
    df5 = DetailFeed(engine.cfg.data_dir / "df5_cache")
    df5.want("COLDLIVE")
    st5 = df5._syms["COLDLIVE"]
    st5.stream_req = 908
    df5._by_req[908] = ("COLDLIVE", "stream")
    df5.on_tick_price(908, 68, 90.0)
    df5.on_market_data_type(908, 1)
    df5.on_tick_string(908, TICK_LAST_TIMESTAMP, str(ts_1800 + 10))
    assert "last" not in st5.quote and int(st5.quote.get("last_ts") or 0) == 0

    df5.want("FRZLIVE")
    st5f = df5._syms["FRZLIVE"]
    st5f.stream_req = 909
    df5._by_req[909] = ("FRZLIVE", "stream")
    st5f.md_type = 2
    st5f.quote = {"last": 100.0, "last_ts": ts_1800}
    df5.on_tick_price(909, 4, 90.0)
    df5.on_market_data_type(909, 1)
    df5.on_tick_string(909, TICK_LAST_TIMESTAMP, str(ts_1800 + 10))
    assert st5f.quote["last"] == 100.0 and int(st5f.quote["last_ts"]) == ts_1800 and st5f.md_type == 1

    # 冻结 md_type=2 下 LAST=90 已先配对 45=T，再切 live md_type=1 时亦不得把冻结 90 当成 live
    df5.want("FRZPAIR")
    st5p = df5._syms["FRZPAIR"]
    st5p.stream_req = 910
    df5._by_req[910] = ("FRZPAIR", "stream")
    st5p.md_type = 2
    df5.on_tick_price(910, 4, 90.0)
    df5.on_tick_string(910, TICK_LAST_TIMESTAMP, str(ts_1800))
    assert st5p.quote["last"] == 90.0 and int(st5p.quote["last_ts"]) == ts_1800
    from ibkr_engine.stock_detail import _quote_block

    df5.reset_requests()
    interim_blk = _quote_block(df5.state("FRZPAIR"), True, [], None, [])
    assert st5p.md_type == 0 and interim_blk["last"] is None and interim_blk["status"] == "none"
    st5p.stream_req = 911
    df5._by_req[911] = ("FRZPAIR", "stream")
    df5.on_market_data_type(911, 1)
    assert "last" not in st5p.quote and int(st5p.quote.get("last_ts") or 0) == 0 and st5p.md_type == 1

    # 迟到 45=T-1 必须一并丢弃排队旧价 110，T+1 到来时绝不先把 110 错挂成 T+1；随后新成交 120 才按 T+1 提交；冷流 LAST=90->md=1->45(T) 不得升格 live
    df5.want("LATEKEEP2")
    st5l = df5._syms["LATEKEEP2"]
    st5l.stream_req = 912
    df5._by_req[912] = ("LATEKEEP2", "stream")
    st5l.quote = {"last": 100.0, "last_ts": ts_1800}
    df5.on_tick_price(912, 4, 110.0)
    df5.on_tick_string(912, TICK_LAST_TIMESTAMP, str(ts_1800 - 1))
    df5.on_tick_string(912, TICK_LAST_TIMESTAMP, str(ts_1800 + 1))
    assert st5l.quote["last"] == 100.0 and int(st5l.quote["last_ts"]) == ts_1800
    df5.on_tick_price(912, 4, 120.0)
    assert st5l.quote["last"] == 120.0 and int(st5l.quote["last_ts"]) == ts_1800 + 1

    df5.want("PRELIVE90")
    st5pl = df5._syms["PRELIVE90"]
    st5pl.stream_req = 915
    df5._by_req[915] = ("PRELIVE90", "stream")
    df5.on_tick_price(915, 4, 90.0)
    df5.on_market_data_type(915, 1)
    df5.on_tick_string(915, TICK_LAST_TIMESTAMP, str(ts_1800 + 5))
    assert "last" not in st5pl.quote and int(st5pl.quote.get("last_ts") or 0) == 0

    # 在线仅靠过期日K price_note 兜底时，详情返回 stale=True 且图表 live_price 必须为空
    fake.set_detail("CBRS", bars=fake_daily_bars(100.69), bars_fresh=False, quote={}, md_type=1)
    cbrs_det = client.get("/api/stock/CBRS").json()
    assert cbrs_det["quote"]["stale"] is True
    assert cbrs_det["chart"]["live_price"] is None

    # 乱序先收 LAST=90 -> 45=T 再收 md=2 然后断线 reset_requests()，重连回调前绝不把 90 当 live
    df5.want("REORD")
    st5r = df5._syms["REORD"]
    st5r.stream_req = 913
    df5._by_req[913] = ("REORD", "stream")
    df5.on_tick_price(913, 4, 90.0)
    df5.on_tick_string(913, TICK_LAST_TIMESTAMP, str(ts_1800))
    df5.on_market_data_type(913, 2)
    assert st5r.last_md == 2
    df5.reset_requests()
    interim_reord = _quote_block(df5.state("REORD"), True, [], None, [])
    assert interim_reord["last"] is None and interim_reord["status"] == "none"

    # _merge_unified_quote 合入 frozen 90 时保留 frozen 状态，且用新鲜成交覆盖旧 stale 兜底时清掉 stale=False
    det_frz = {"last": None, "status": "none", "stale": True, "price_note": "expired"}
    _merge_unified_quote(
        det_frz,
        SimpleNamespace(
            unified_display_quote=lambda _s: {
                "last": 90.0,
                "last_ts": ts_1800,
                "label": "盘中",
                "price_source": "session",
                "price_date": "2026-12-10",
                "frozen": True,
                "delayed": False,
                "stale": False,
                "quote_ts": 9999999,
            }
        ),
        "FRZ",
        True,
    )
    assert det_frz["last"] == 90.0 and det_frz["status"] == "frozen" and det_frz["stale"] is False

    # 详情流 75=90 延时昨收切 live md=1 后必须清掉，随后 live LAST=120 不得拿 90 算 +33.33%
    df5.want("DLYCLSDET")
    st5c = df5._syms["DLYCLSDET"]
    st5c.stream_req = 914
    df5._by_req[914] = ("DLYCLSDET", "stream")
    df5.on_tick_price(914, 75, 90.0)
    df5.on_market_data_type(914, 1)
    df5.on_tick_price(914, 4, 120.0)
    blk_dc = _quote_block(df5.state("DLYCLSDET"), True, [], None, [])
    assert blk_dc["status"] == "live" and blk_dc["prev_close"] is None and blk_dc["change_pct"] is None

    # 详情自带过期多日时间戳 12-04 LAST=100.69 但统一报价为 none 时，合并必须清成 None 与 stale=True
    ts_dec4 = int(_dt(2026, 12, 4, 15, 30, tzinfo=_ZI("America/New_York")).timestamp())
    det_exp = {"last": 100.69, "last_ts": ts_dec4, "price_note": "", "status": "live", "stale": False}
    _merge_unified_quote(
        det_exp,
        SimpleNamespace(
            clock=SimpleNamespace(now_et=lambda: _dt(2026, 12, 10, 18, 0, tzinfo=_ZI("America/New_York"))),
            unified_display_quote=lambda _s: {"last": None, "price_source": "none", "stale": False},
        ),
        "CBRS",
        True,
    )
    assert det_exp["last"] is None and det_exp["stale"] is True and det_exp["price_source"] == "none"

    # DetailFeed 同理支持 100@T -> 88 -> T-1 -> T+1 -> 101，终态显示 101@T+1 而非被拒 88@T+1
    df5.want("RECLMDET")
    st5rc = df5._syms["RECLMDET"]
    st5rc.stream_req = 915
    df5._by_req[915] = ("RECLMDET", "stream")
    df5.on_tick_price(915, 4, 100.0)
    df5.on_tick_string(915, TICK_LAST_TIMESTAMP, str(ts_1800))
    df5.on_tick_price(915, 4, 88.0)
    df5.on_tick_string(915, TICK_LAST_TIMESTAMP, str(ts_1800 - 1))
    df5.on_tick_string(915, TICK_LAST_TIMESTAMP, str(ts_1800 + 1))
    df5.on_tick_price(915, 4, 101.0)
    assert st5rc.quote["last"] == 101.0 and int(st5rc.quote["last_ts"]) == ts_1800 + 1

    # 同秒推进 100@T -> 45=T -> LAST=110 在 DetailFeed 与 SMART 同口径提交 110@T
    df5.on_tick_string(915, TICK_LAST_TIMESTAMP, str(ts_1800 + 1))
    df5.on_tick_price(915, 4, 110.0)
    assert st5rc.quote["last"] == 110.0 and int(st5rc.quote["last_ts"]) == ts_1800 + 1

    # build_stock_push 仅含昨日 bar_close=90（无今日实盘成交）时，绝不把今日分时 K 线 105..110 压成 low=90/close=90
    from ibkr_engine.stock_detail import build_stock_push
    from ibkr_engine.us_session import completed_rth_date as _crth

    push_sym = "PUSHPC"
    push_eng = SimpleNamespace(
        clock=SimpleNamespace(now_et=lambda: _dt(2026, 12, 11, 10, 5, tzinfo=_ZI("America/New_York"))),
        snapshot=lambda: {"status": {"connected": True}, "positions": []},
        broker=fake,
        unified_display_quote=lambda _s: {
            "last": 90.0,
            "label": "收盘",
            "price_source": "bar_close",
            "price_date": _crth(_dt(2026, 12, 11, 10, 5, tzinfo=_ZI("America/New_York"))).isoformat(),
            "stale": False,
            "quote_ts": 9999999,
        },
    )
    fake.set_detail(
        push_sym,
        bars=fake_daily_bars(90.0, days=5),
        bars_fresh=True,
        quote={},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=0,
        chart_bars=[
            {
                "date": "2026-12-11",
                "time": "10:04",
                "ts": "2026-12-11 10:04",
                "open": 106.0,
                "high": 111.0,
                "low": 105.0,
                "close": 110.0,
                "volume": 1000,
                "session": "rth",
                "session_zh": "盘中",
                "session_date": "2026-12-11",
            }
        ],
        chart_fresh=True,
    )
    push_pkg = build_stock_push(push_eng, push_sym, chart="intraday", use_rth=0)
    assert push_pkg["chart"]["bars"][-1]["low"] == 105.0 and push_pkg["chart"]["bars"][-1]["close"] == 110.0

    # 昨日 18:00 盘后成交 90 不得在今日 10:05 盘中造出 90 分时 K；今日 16:00 收于 110 后，早间 09:29 盘前 90 亦不得在 16:05 盘后造出 90 分时 K
    yday_1800_ts = int(_dt(2026, 12, 10, 18, 0, tzinfo=_ZI("America/New_York")).timestamp())
    old_sym = "OLD90PUSH"
    fake.set_detail(old_sym, bars=[], bars_fresh=True, quote={}, md_type=1, chart_view="intraday", chart_use_rth=0, chart_bars=[], chart_fresh=True)
    push_eng_old = SimpleNamespace(
        clock=SimpleNamespace(now_et=lambda: _dt(2026, 12, 11, 10, 5, tzinfo=_ZI("America/New_York"))),
        snapshot=lambda: {"status": {"connected": True}, "positions": []},
        broker=fake,
        unified_display_quote=lambda _s: {
            "last": 90.0,
            "last_ts": yday_1800_ts,
            "price_source": "verified_last",
            "price_date": "2026-12-10",
            "label": "盘后",
        },
    )
    pkg_old = build_stock_push(push_eng_old, old_sym, chart="intraday", use_rth=0)
    assert pkg_old is not None and pkg_old["chart"]["bars"] == []

    post_now = _dt(2026, 12, 11, 16, 5, tzinfo=_ZI("America/New_York"))
    bars_rth_done = [
        {
            "date": "2026-12-11",
            "time": "09:29",
            "ts": "2026-12-11 09:29",
            "open": 90.0,
            "high": 90.0,
            "low": 90.0,
            "close": 90.0,
            "volume": 500,
            "session": "pre",
            "session_zh": "盘前",
            "session_date": "2026-12-11",
        },
        {
            "date": "2026-12-11",
            "time": "15:59",
            "ts": "2026-12-11 15:59",
            "open": 108.0,
            "high": 111.0,
            "low": 108.0,
            "close": 110.0,
            "volume": 1000,
            "session": "rth",
            "session_zh": "盘中",
            "session_date": "2026-12-11",
        },
    ]
    pre_sym = "PRE90PUSH"
    fake.set_detail(pre_sym, bars=[], bars_fresh=True, quote={"close": 110.0}, md_type=1, chart_view="intraday", chart_use_rth=0, chart_bars=bars_rth_done, chart_fresh=True)
    push_eng_pre = SimpleNamespace(
        clock=SimpleNamespace(now_et=lambda: post_now),
        snapshot=lambda: {"status": {"connected": True}, "positions": []},
        broker=fake,
        unified_display_quote=lambda _s: {
            "last": 110.0,
            "price_source": "bar_close",
            "price_date": "2026-12-11",
            "label": "收盘",
            "ext_last": 90.0,
            "ext_session": "pre",
        },
    )
    pkg_pre = build_stock_push(push_eng_pre, pre_sym, chart="intraday", use_rth=0)
    assert pkg_pre is not None and len(pkg_pre["chart"]["bars"]) == 2 and pkg_pre["chart"]["bars"][-1]["close"] == 110.0

    # 末根无 session 标签 + 昨日独立 post 缓存 90 时，16:05 post 不得凭昨日 ext_last 造出 90 分时 K；未打 45 时间戳的 LAST=90 不进 live_price/live_bar
    yday_ext_sym = "YDAYEXT"
    fake.set_detail(
        yday_ext_sym,
        bars=[{"date": "2026-12-10", "time": "18:00", "ts": "2026-12-10 18:00", "open": 90.0, "high": 90.0, "low": 90.0, "close": 90.0, "volume": 10, "session": "post", "session_zh": "盘后", "session_date": "2026-12-10"}],
        bars_fresh=True,
        quote={"last": 90.0, "close": 110.0},
        md_type=1,
        chart_view="intraday",
        chart_use_rth=0,
        chart_bars=[{"date": "2026-12-11", "time": "15:59", "ts": "2026-12-11 15:59", "open": 109.0, "high": 111.0, "low": 109.0, "close": 110.0, "volume": 1000, "session_date": "2026-12-11"}],
        chart_fresh=True,
    )
    push_eng_yext = SimpleNamespace(
        clock=SimpleNamespace(now_et=lambda: post_now),
        snapshot=lambda: {"status": {"connected": True}, "positions": []},
        broker=fake,
        unified_display_quote=lambda _s: {"last": 110.0, "price_source": "bar_close", "price_date": "2026-12-11", "label": "收盘"},
    )
    pkg_yext = build_stock_push(push_eng_yext, yday_ext_sym, chart="intraday", use_rth=0)
    assert pkg_yext is not None and len(pkg_yext["chart"]["bars"]) == 1 and pkg_yext["chart"]["bars"][-1]["close"] == 110.0
    assert pkg_yext["chart"]["live_price"] is None

    df_unp = DetailFeed(engine.cfg.data_dir / "df_unp_cache")
    df_unp.want("UNP90")
    st_u = df_unp._syms["UNP90"]
    st_u.stream_req = 919
    df_unp._by_req[919] = ("UNP90", "stream")
    df_unp.on_market_data_type(919, 1)
    df_unp.on_tick_price(919, 4, 90.0)
    pkg_unp = build_stock_push(
        SimpleNamespace(
            clock=SimpleNamespace(now_et=lambda: post_now),
            snapshot=lambda: {"status": {"connected": True}, "positions": []},
            broker=SimpleNamespace(detail_state=lambda s, *a, **k: df_unp.state(s), quotes=lambda: []),
        ),
        "UNP90",
        chart="intraday",
        use_rth=0,
    )
    assert pkg_unp is not None and pkg_unp["live_bar"] is None and pkg_unp["chart"]["live_price"] is None

    # 重开详情流时重置 md_type=0，不允许上一条流的 md_type=1 留存并把 LAST=90->md=1->45(T) 升格为 live
    df5.want("REOPEN")
    st_ro = df5._syms["REOPEN"]
    st_ro.stream_req = 916
    st_ro.md_type = 1
    df5._by_req[916] = ("REOPEN", "stream")
    df5.release("REOPEN")
    assert st_ro.md_type == 0
    st_ro.stream_req = 917
    df5._by_req[917] = ("REOPEN", "stream")
    df5.on_tick_price(917, 4, 90.0)
    df5.on_market_data_type(917, 1)
    df5.on_tick_string(917, TICK_LAST_TIMESTAMP, str(ts_1800 + 25))
    assert "last" not in st_ro.quote

    # DetailFeed 乱序 100@T -> 45(T-1) -> LAST 88 -> 45(T+1) -> LAST 101 绝不先把 88 挂成 T+1
    df5.want("OOO45L")
    st_o3 = df5._syms["OOO45L"]
    st_o3.stream_req = 918
    df5._by_req[918] = ("OOO45L", "stream")
    df5.on_tick_price(918, 4, 100.0)
    df5.on_tick_string(918, TICK_LAST_TIMESTAMP, str(ts_1800))
    df5.on_tick_string(918, TICK_LAST_TIMESTAMP, str(ts_1800 - 1))
    df5.on_tick_price(918, 4, 88.0)
    df5.on_tick_string(918, TICK_LAST_TIMESTAMP, str(ts_1800 + 1))
    assert st_o3.quote["last"] == 100.0
    df5.on_tick_price(918, 4, 101.0)
    assert st_o3.quote["last"] == 101.0 and int(st_o3.quote["last_ts"]) == ts_1800 + 1


def test_live_intraday_bar_num_compat_with_bool_input():
    """PR-4a 零行为变更回归：stock_detail_live._num 与 stock_detail._num 对 bool/数值语义完全一致。"""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from ibkr_engine.stock_detail import _num as sd_num, live_intraday_bar
    from ibkr_engine.stock_detail_live import _num as live_num

    assert live_num(True) == sd_num(True) == 1.0
    assert live_num(False) == sd_num(False) == 0.0
    now_et = datetime(2026, 12, 11, 10, 5, tzinfo=ZoneInfo("America/New_York"))
    series = [
        {
            "date": "2026-12-11",
            "time": "10:05",
            "open": 1.2,
            "high": 1.5,
            "low": 1.1,
            "close": 1.2,
            "ref": 1.0,
            "session_date": "2026-12-11",
        }
    ]
    bar = live_intraday_bar(series, True, now_et, use_rth=1)
    assert bar is not None
    assert bar["close"] == 1.0
    assert bar["low"] == 1.0
    assert bar["append"] is False


def test_weekend_24x7_live_meta_unified_without_forging_cross_day_bars(tmp_path):
    """周六 24/7·周末实时价 153.60 叠在周五盘后 153.91 上：HTTP 首屏与推送同源透传标签且不伪造跨日柱。"""
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from zoneinfo import ZoneInfo

    from ibkr_engine.stock_detail import build_stock_detail
    from ibkr_engine.stock_detail_live import build_stock_push, resolve_chart_live_meta

    et = ZoneInfo("America/New_York")
    sat_et = datetime(2026, 12, 19, 22, 23, tzinfo=et)
    sat_ts = int(datetime(2026, 12, 19, 22, 20, tzinfo=et).timestamp())
    fri_post_bars = [
        {"date": "2026-12-18", "time": "19:58", "ts": "2026-12-18 19:58", "open": 153.76, "high": 153.80, "low": 153.71, "close": 153.78, "volume": 19720, "session": "post", "session_zh": "盘后", "session_date": "2026-12-18"},
        {"date": "2026-12-18", "time": "19:59", "ts": "2026-12-18 19:59", "open": 153.87, "high": 153.93, "low": 153.80, "close": 153.91, "volume": 14302, "session": "post", "session_zh": "盘后", "session_date": "2026-12-18"},
    ]
    fake_state = {
        "symbol": "ANT",
        "bars": [{"date": "2026-12-18", "open": 137.66, "high": 155.99, "low": 136.09, "close": 155.07, "volume": 1000}],
        "bars_fresh": True,
        "quote": {"last": 153.60, "last_ts": sat_ts, "close": 155.07},
        "md_type": 1,
        "chart_view": "1min",
        "chart_use_rth": 0,
        "chart_bars": list(fri_post_bars),
        "chart_fresh": True,
    }
    eng = SimpleNamespace(
        clock=SimpleNamespace(now_et=lambda: sat_et),
        cfg=SimpleNamespace(stock_picks_path=tmp_path / "picks.json", company_names_path=None, data_dir=tmp_path),
        snapshot=lambda: {"status": {"connected": True}, "positions": [], "orders": [], "fills": []},
        broker=SimpleNamespace(detail_want=lambda *a, **k: None, detail_state=lambda _s, *a, **k: dict(fake_state), quotes=lambda: []),
        unified_display_quote=lambda _s: {
            "last": 153.60, "last_ts": sat_ts, "prev": 155.07, "price_source": "session",
            "price_date": "2026-12-19", "label": "24/7·周末", "display_label": "24/7·周末",
            "quote_ts": 1797737038928, "stale": False,
        },
    )
    det = build_stock_detail(eng, "ANT", chart="1min", use_rth=0)
    assert det["chart"]["live_price"] == 153.60
    assert det["chart"]["live_price_label"] == "24/7·周末"
    assert det["chart"]["live_price_session"] == "weekend_24_7"
    assert det["chart"]["quote_ts"] == 1797737038928
    assert det["chart"]["bars"][-1]["date"] == "2026-12-18" and det["chart"]["bars"][-1]["close"] == 153.91

    push = build_stock_push(eng, "ANT", chart="1min", use_rth=0)
    assert push is not None
    assert push["chart"]["live_price"] == 153.60
    assert push["chart"]["live_price_label"] == "24/7·周末"
    assert push["chart"]["live_price_session"] == "weekend_24_7"
    assert push["live_bar"] is None
    assert push["chart"]["bars"][-1]["date"] == "2026-12-18"

    stale_meta = resolve_chart_live_meta({"last": 153.60, "stale": True, "price_source": "stale_cache"}, sat_et, "1min", require_same_session=False)
    assert stale_meta["live_price"] is None and stale_meta["live_price_label"] == ""
    assert resolve_chart_live_meta({"last": 153.60, "price_source": "none"}, sat_et, "1min", require_same_session=False)["live_price"] is None
    # F1: 历史收盘来源（bar_close / ib_close）首屏与推送统一拒绝冒充当前实时价与周末徽标
    for hist_src in ("bar_close", "ib_close"):
        hm = resolve_chart_live_meta({"last": 155.07, "price_source": hist_src, "display_label": "收盘"}, sat_et, "1min", require_same_session=False)
        assert hm["live_price"] is None and hm["live_price_label"] == "" and hm["live_price_session"] == ""
    # F3: 跨日旧成交（last_ts 在周五盘后且无 display_label/ext_session_zh）首屏必须从 q_sess 同步派生机器时段与展示标签
    fri_post_ts = int(datetime(2026, 12, 18, 19, 55, tzinfo=et).timestamp())
    old_meta = resolve_chart_live_meta({"last": 153.91, "last_ts": fri_post_ts, "price_source": "session", "session_label": "24/7·周末"}, sat_et, "1min", require_same_session=False)
    assert old_meta["live_price"] == 153.91
    assert old_meta["live_price_session"] == "post"
    assert old_meta["live_price_label"] == "盘后"

    # ADR-0034：合入 EARLY 周末柱后，bars_rev 随 EARLY 时间戳与根数变化，首屏合入实时价且周六 use_rth=1 / 无 EARLY 的 d5 严禁跨日伪造柱
    from ibkr_engine.stock_detail_live import live_chart_bar
    early_bars = [
        {"date": "2026-12-18", "time": "20:30", "ts": "2026-12-18 20:30", "open": 154.0, "high": 154.0, "low": 153.8, "close": 153.85, "volume": 100},
        {"date": "2026-12-19", "time": "22:23", "ts": "2026-12-19 22:23", "open": 153.7, "high": 153.7, "low": 153.55, "close": 153.65, "volume": 50},
    ]
    rev_no_early = det["chart"]["bars_rev"]
    fake_state_early = {
        **fake_state,
        "chart_fetched_at": "2026-12-20T03:00:00+00:00",
        "chart_overnight_bars": early_bars,
        "chart_overnight_fetched_at": "2026-12-20T03:20:00+00:00",
        "chart_overnight_source": "early",
        "chart_overnight_error": "",
    }
    eng_early = SimpleNamespace(**{**eng.__dict__, "broker": SimpleNamespace(detail_want=lambda *a, **k: None, detail_state=lambda _s, *a, **k: dict(fake_state_early), quotes=lambda: [])})
    det_early = build_stock_detail(eng_early, "ANT", chart="1min", use_rth=0)
    assert det_early["chart"]["bars_rev"] != rev_no_early
    assert det_early["chart"]["bars"][-1]["session"] == "overnight"
    assert det_early["chart"]["bars"][-1]["session_zh"] == "24/7·周末"
    assert det_early["chart"]["bars"][-1]["close"] == 153.60
    assert det_early["chart"]["overnight_note"] == ""
    sat_daytime = datetime(2026, 12, 19, 10, 30, tzinfo=et)
    assert live_chart_bar(fri_post_bars, 153.60, sat_daytime, view="1min", use_rth=1) is None
    assert live_chart_bar(fri_post_bars, 153.60, sat_et, view="d5", use_rth=0) is None
