"""导航「关注」页（#126）。和选股 watchlist.yaml 分开。提交只出草稿。"""

from __future__ import annotations

from dataclasses import replace

import inspect
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from helpers import REAL_PICKS
from ibkr_engine.order_preview import panel_csrf_token

from ibkr_engine.constants import DraftState
from ibkr_engine.ib.ibapi_session import IbapiBroker
from ibkr_engine.models import Quote
from ibkr_engine.company_names import CompanyName
from ibkr_engine.constants import ALLOWED_ECLIENT_METHODS
from ibkr_engine.ib.allowlist import assert_allowed
from ibkr_engine.watchlist_panel import (
    MAX_SYMBOLS,
    FULL_ERROR,
    PanelWatchlist,
    plan_watch_market_data,
    parse_watch_symbol,
)
from ibkr_engine.watchlist_search import candidate_symbols, merge_search_rows
from ibkr_engine.watchlist_quote import decorate_watch_quote, equity_session
from ibkr_engine.web.app import create_app
from ibkr_engine.web.pages.watchlist_view import render_watchlist_table

ET = ZoneInfo("America/New_York")
SCREENING_YAML = Path(__file__).resolve().parents[2] / "screening" / "picks" / "watchlist.yaml"


def test_parse_stock_and_reject_option():
    assert parse_watch_symbol("aapl") == ("AAPL", "")
    assert parse_watch_symbol("BRK B") == ("BRK.B", "")
    symbol, err = parse_watch_symbol("NOK Sep18'26 10.5 PUT")
    assert symbol is None and "期权" in err
    symbol, err = parse_watch_symbol("AAPL  261016C00180000")
    assert symbol is None and "期权" in err


def _stk(symbol: str, con_id: int, **extra) -> dict:
    row = {
        "symbol": symbol,
        "sec_type": "STK",
        "con_id": con_id,
        "currency": "USD",
        "primary_exchange": "NASDAQ",
        "long_name": extra.pop("long_name", symbol),
        "min_tick": 0.01,
    }
    row.update(extra)
    return row


def _arm(fake, symbol: str, con_id: int, **extra) -> None:
    fake.set_contract_choices(symbol, [_stk(symbol, con_id, **extra)])


def test_store_add_remove_reorder_and_cap(tmp_path):
    store = PanelWatchlist(tmp_path / "watchlist_panel.json")
    assert store.symbols() == []
    now = datetime(2026, 10, 5, 12, 0, tzinfo=ZoneInfo("UTC"))
    assert store.add_contract({"symbol": "MSFT", "sec_type": "STK"}, now=now)["ok"] is False
    assert store.add_contract({"symbol": "随便添加", "sec_type": "STK", "con_id": 9}, now=now)["ok"] is False
    assert store.add_contract({"symbol": "AAPL", "sec_type": "OPT", "con_id": 9}, now=now)["ok"] is False
    assert store.add_contract(_stk("msft", 1), now=now)["ok"]
    assert store.add_contract(_stk("AAPL", 2), now=now)["already"] is False
    again = store.add_contract(_stk("AAPL", 9), now=now)
    assert again["ok"] and again["already"] is True
    same_id = store.add_contract(_stk("IBM", 2), now=now)
    assert same_id["ok"] and same_id["already"] is True
    assert store.symbols() == ["MSFT", "AAPL"]
    moved = store.reorder(["AAPL", "MSFT"])
    assert moved["ok"] and store.symbols() == ["AAPL", "MSFT"]
    assert store.reorder(["AAPL"])["ok"] is False
    assert store.remove("MSFT")["removed"] is True
    assert store.symbols() == ["AAPL"]
    for index in range(MAX_SYMBOLS - 1):
        assert store.add_contract(_stk(f"T{index}", 100 + index), now=now)["ok"]
    assert len(store.symbols()) == MAX_SYMBOLS
    full = store.add_contract(_stk("ZZZZ", 999), now=now)
    assert full["ok"] is False and full["error"] == FULL_ERROR
    assert "ZZZZ" not in store.symbols()
    raw = json.loads((tmp_path / "watchlist_panel.json").read_text(encoding="utf-8"))
    assert raw["version"] == 1 and len(raw["symbols"]) == MAX_SYMBOLS
    assert raw["symbols"][0]["sec_type"] == "STK" and raw["symbols"][0]["con_id"] > 0


def test_legacy_row_without_con_id_still_lists(tmp_path):
    path = tmp_path / "watchlist_panel.json"
    path.write_text(
        json.dumps({"version": 1, "symbols": [{"symbol": "aapl", "added_at": "", "order": 0}]}),
        encoding="utf-8",
    )
    store = PanelWatchlist(path)
    assert store.symbols() == ["AAPL"]
    assert store.items()[0]["con_id"] == 0


def test_plan_is_smart_and_keeps_position_lines():
    plan = plan_watch_market_data(
        active=True,
        wanted=["AAPL", "MSFT", "AAPL"],
        already={"AAPL"},
        owned=set(),
        keep={"AAPL"},
    )
    assert plan["exchange"] == "SMART"
    assert plan["sec_type"] == "STK"
    assert plan["subscribe"] == ["MSFT"]
    assert "OVERNIGHT" not in json.dumps(plan)
    leave = plan_watch_market_data(
        active=False,
        wanted=["AAPL", "MSFT"],
        already={"AAPL", "MSFT"},
        owned={"AAPL", "MSFT"},
        keep={"AAPL"},
    )
    assert leave["subscribe"] == []
    assert leave["cancel"] == ["MSFT"]
    assert "AAPL" in leave["release"]
    assert "AAPL" not in leave["cancel"]


def test_watchlist_sub_source_does_not_request_overnight():
    sync_src = inspect.getsource(IbapiBroker._sync_watchlist_market_data)
    plan_src = inspect.getsource(IbapiBroker._apply_symbol_plan)
    assert "OVERNIGHT" not in sync_src and "OVERNIGHT" not in plan_src
    assert "_apply_symbol_plan" in sync_src
    assert "plan[" in plan_src


def test_quote_labels_follow_no_live_rules():
    rth = equity_session(datetime(2026, 10, 5, 14, 0, tzinfo=ET))
    assert rth["label"] == "盘中" and rth["closed"] is False
    weekend = equity_session(datetime(2026, 10, 4, 15, 0, tzinfo=ET))
    assert weekend["label"] == "24/7·周末" and weekend["closed"] is False and weekend["show_ext"] is True
    weekend = equity_session(datetime(2026, 12, 26, 15, 0, tzinfo=ET))
    assert weekend["label"] == "24/7·周末" and weekend["ats_only"] and not weekend["closed"]
    hol = equity_session(datetime(2026, 12, 25, 15, 0, tzinfo=ET))
    assert hol["label"] == "休市·假日" and hol["closed"] is True
    sunday = datetime(2026, 10, 4, 21, 0, tzinfo=ET)
    sunday_night = equity_session(sunday)
    assert sunday_night["label"] == "夜盘"
    pre = equity_session(datetime(2026, 10, 5, 8, 0, tzinfo=ET))
    assert pre["label"] == "盘前" and pre["show_ext"] is True

    now = datetime(2026, 10, 5, 18, 0, tzinfo=ZoneInfo("UTC"))
    close_only = decorate_watch_quote(
        Quote("AAPL", 1, last=0.0, close=188.5, delayed=True, market_data_type=4),
        session=rth,
        connected=True,
        now=now,
    )
    assert close_only["source"] == "close"
    assert close_only["source_label"] == "收盘"
    assert close_only["source_label"] != "延时"
    delayed = decorate_watch_quote(
        Quote("AAPL", 1, last=190.0, close=188.0, delayed=True, market_data_type=3),
        session=rth,
        connected=True,
        now=now,
    )
    assert delayed["source_label"] == "延时"
    assert delayed["change_text"] == "+2.00"
    frozen = decorate_watch_quote(
        Quote("AAPL", 1, last=190.0, close=188.0, market_data_type=2),
        session=rth,
        connected=True,
        now=now,
    )
    assert frozen["source_label"] == "冻结"
    extended = decorate_watch_quote(
        Quote("AAPL", 1, last=191.0, close=188.0),
        session=pre,
        connected=True,
        now=now,
    )
    assert extended["last_text"] == "188.00"
    assert "盘前" in extended["ext_text"] and "191.00" in extended["ext_text"]
    overnight = decorate_watch_quote(
        Quote("AAPL", 1, last=191.0, close=188.0, market_data_type=1, last_ts=int(sunday.timestamp())),
        session=sunday_night,
        connected=True,
        now=sunday,
    )
    assert "夜盘" in overnight["ext_text"] and "191.00" in overnight["ext_text"]
    assert overnight["source"] == "close"
    assert overnight["last_text"] == "188.00"
    overnight_frozen = decorate_watch_quote(
        Quote("AAPL", 1, last=191.0, close=188.0, market_data_type=2, last_ts=int(sunday.timestamp())),
        session=sunday_night,
        connected=True,
        now=sunday,
    )
    assert overnight_frozen["ext_text"] == ""
    gray = decorate_watch_quote(
        Quote("AAPL", 1, last=190.0, close=188.0),
        session=hol,
        connected=True,
        now=now,
    )
    assert gray["stale"] is True


def _client(engine) -> TestClient:
    engine.start()
    client = TestClient(create_app(engine), headers={"X-CSRF-Token": panel_csrf_token(engine)})
    return client


def test_page_has_follow_nav_and_stars(engine):
    engine.cfg = replace(engine.cfg, stock_picks_path=REAL_PICKS)
    client = _client(engine)
    text = client.get("/").text
    nav = text.split('<nav class="page-nav"', 1)[1].split("</nav>", 1)[0]
    assert 'href="#follow"' in nav and ">关注</a>" in nav
    assert 'href="#watch"' not in nav.replace('href="#follow"', "")
    assert 'id="page-follow"' in text
    positions = text[text.index('id="page-positions"') : text.index('id="page-orders"')]
    picks = text[text.index('id="page-picks"') : text.index('id="page-watch"')]
    assert 'data-watch-star="AAPL"' in positions
    assert 'data-watch-star=' in picks
    follow = text[text.index('id="page-follow"') : text.index('id="page-status"')]
    assert "关注已满" not in follow
    assert 'id="watchlist-table"' in follow
    assert 'id="watchlist-results"' in follow
    assert 'placeholder="代码或名称"' in follow
    assert "不会存进去" not in follow
    assert "重点关注" not in follow.split("<h2>", 1)[0]
    help_follow = text[text.index('id="help-follow"') : text.index('id="help-names"')]
    assert "Gateway" in help_follow and "conid" in help_follow


def test_api_add_remove_reorder_cap_and_isolation(engine, fake):
    client = _client(engine)
    yaml_before = SCREENING_YAML.read_bytes()
    picks_before = engine.cfg.stock_picks_path.read_bytes()
    _arm(fake, "NOK", 1001)
    added = client.post("/api/watchlist", json={"symbol": "nok"})
    assert added.status_code == 200 and added.json()["symbol"] == "NOK"
    assert client.post("/api/watchlist", json={"symbol": "AAPL"}).json()["already"] is False
    dup = client.post("/api/watchlist", json={"symbol": "AAPL"}).json()
    assert dup["already"] is True and dup["count"] == 2
    bad = client.post("/api/watchlist", json={"symbol": "NOK Sep18'26 10.5 PUT"})
    assert bad.status_code == 400 and "期权" in bad.json()["error"]
    order = client.post("/api/watchlist/reorder", json={"symbols": ["AAPL", "NOK"]})
    assert order.status_code == 200
    assert order.json()["watchlist"]["symbols"] == ["AAPL", "NOK"]
    page = client.get("/").text
    follow = page[page.index('id="page-follow"') : page.index('id="page-status"')]
    body = follow[follow.index('id="watchlist-body"') :]
    assert body.index(">AAPL<") < body.index(">NOK<")
    removed = client.post("/api/watchlist/remove", json={"symbol": "NOK"})
    assert removed.json()["watchlist"]["symbols"] == ["AAPL"]
    symbols = ["AAPL"]
    for index in range(MAX_SYMBOLS - 1):
        sym = f"S{index}"
        symbols.append(sym)
        _arm(fake, sym, 3000 + index)
        assert client.post("/api/watchlist", json={"symbol": sym, "sec_type": "STK", "con_id": 3000 + index}).status_code == 200
    _arm(fake, "ZZZZ", 9999)
    full = client.post("/api/watchlist", json={"symbol": "ZZZZ", "sec_type": "STK", "con_id": 9999})
    assert full.status_code == 400 and full.json()["error"] == FULL_ERROR
    listed = client.get("/api/watchlist").json()["watchlist"]["symbols"]
    assert len(listed) == MAX_SYMBOLS and "ZZZZ" not in listed
    assert SCREENING_YAML.read_bytes() == yaml_before
    assert engine.cfg.stock_picks_path.read_bytes() == picks_before
    panel_path = engine.cfg.watchlist_panel_path
    assert panel_path.name == "watchlist_panel.json"
    assert panel_path.resolve() != SCREENING_YAML.resolve()
    saved = json.loads(panel_path.read_text(encoding="utf-8"))
    assert "NOK" not in {row["symbol"] for row in saved["symbols"]}
    assert len(saved["symbols"]) == MAX_SYMBOLS
    assert all(row.get("sec_type") == "STK" and int(row.get("con_id") or 0) > 0 for row in saved["symbols"])


def test_presence_subscribes_smart_only_while_page_open(engine, fake):
    client = _client(engine)
    _arm(fake, "MSFT", 272093)
    assert client.post("/api/watchlist", json={"symbol": "MSFT", "sec_type": "STK", "con_id": 272093}).status_code == 200
    on = client.post("/api/watchlist/presence", json={"active": True})
    assert on.json()["active"] is True
    assert fake.watchlist_md_calls[-1]["active"] is True
    assert fake.watchlist_md_calls[-1]["exchange"] == "SMART"
    assert fake.watchlist_md_calls[-1]["symbols"] == ["MSFT"]
    assert all(call["exchange"] != "OVERNIGHT" for call in fake.watchlist_md_calls)
    off = client.post("/api/watchlist/presence", json={"active": False})
    assert off.json()["active"] is False
    assert fake.watchlist_md_calls[-1]["active"] is False
    assert fake.watchlist_md_calls[-1]["symbols"] == []


def test_ticket_creates_draft_and_does_not_place(engine, fake):
    client = _client(engine)
    placed = []

    def boom(*_args, **_kwargs):
        placed.append("place")
        raise AssertionError("不应报单")

    fake.placeOrder = boom
    calls = []
    real_confirm = engine.confirm_and_submit

    def spy(*args, **kwargs):
        calls.append("confirm")
        return real_confirm(*args, **kwargs)

    engine.confirm_and_submit = spy
    assert client.post("/api/watchlist", json={"symbol": "AAPL"}).status_code == 200
    assert client.post(
        "/api/watchlist/draft",
        json={"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 180},
    ).status_code == 404
    body = engine.create_watchlist_draft({"symbol": "AAPL", "side": "BUY", "qty": 10, "order_type": "LMT", "limit_price": 180})
    assert body["ok"] is True and body["state"] == "PENDING_CONFIRM"
    assert "没有向 IB 报单" in body["message"]
    draft = engine.store.get_draft(body["draft_id"])
    assert draft.state == DraftState.PENDING_CONFIRM
    assert (draft.extra or {}).get("source") == "watchlist"
    assert calls == [] and placed == []
    market = engine.create_watchlist_draft({"symbol": "AAPL", "side": "BUY", "qty": 1, "order_type": "MKT", "limit_price": 1})
    assert market["ok"] is False and "市价" in market["error"]
    assert calls == [] and placed == []
    assert engine.cfg.trading_enabled is False


def test_name_search_ranks_symbol_and_company():
    table = {
        "AAPL": CompanyName(zh="苹果", en="Apple Inc."),
        "AAP": CompanyName(zh="", en="Advance Auto Parts"),
        "MSFT": CompanyName(zh="微软", en="Microsoft Corporation"),
    }
    assert candidate_symbols("AAPL", table)[0] == "AAPL"
    assert candidate_symbols("苹果", table) == ["AAPL"]
    assert "AAPL" in candidate_symbols("apple", table)
    assert candidate_symbols("随便添加", table) == []
    rows = merge_search_rows(
        [
            {"symbol": "7203", "sec_type": "STK", "currency": "JPY", "con_id": 1, "long_name": "TOYOTA", "primary_exchange": "TSEJ"},
            {"symbol": "AAPL", "sec_type": "OPT", "currency": "USD", "con_id": 9, "long_name": "AAPL CALL", "primary_exchange": "SMART"},
            {
                "symbol": "AAPL",
                "sec_type": "STK",
                "currency": "USD",
                "con_id": 265598,
                "long_name": "APPLE INC",
                "primary_exchange": "NASDAQ",
            },
            {
                "symbol": "SPY",
                "sec_type": "STK",
                "currency": "USD",
                "con_id": 756733,
                "long_name": "SPDR S&P 500 ETF TRUST",
                "primary_exchange": "ARCA",
            },
        ],
        [],
        table,
    )
    assert [row["symbol"] for row in rows] == ["AAPL", "SPY"]
    assert rows[0]["name"] == "苹果" and rows[0]["market"] == "NASDAQ" and rows[0]["type"] == "股票"
    assert rows[1]["type"] == "ETF"


def test_search_select_add_rejects_free_text_and_refreshes_quotes(engine, fake):
    client = _client(engine)
    _arm(fake, "MSFT", 272093, long_name="MICROSOFT CORP")
    fake.set_search_catalog([_stk("MSFT", 272093, long_name="MICROSOFT CORP")])
    assert client.post("/api/watchlist/presence", json={"active": True}).json()["active"] is True

    chinese = client.get("/api/watchlist/search", params={"q": "苹果"})
    assert chinese.status_code == 200, chinese.text
    apple = chinese.json()["rows"]
    assert apple and apple[0]["symbol"] == "AAPL"
    assert apple[0]["con_id"] == 265598
    assert apple[0]["market"] == "NASDAQ"
    assert apple[0]["type"] == "股票"
    assert apple[0]["sec_type"] == "STK"

    catalog = client.get("/api/watchlist/search", params={"q": "microsoft"})
    assert catalog.status_code == 200
    msft = catalog.json()["rows"][0]
    assert msft["symbol"] == "MSFT" and msft["con_id"] == 272093

    junk = client.post("/api/watchlist", json={"symbol": "随便添加"})
    assert junk.status_code == 400
    unknown = client.post("/api/watchlist", json={"symbol": "ZZZZ"})
    assert unknown.status_code == 400 and "找不到" in unknown.json()["error"]
    mismatch = client.post("/api/watchlist", json={"symbol": "AAPL", "sec_type": "STK", "con_id": 1})
    assert mismatch.status_code == 400 and "校验" in mismatch.json()["error"]
    option = client.post("/api/watchlist", json={"symbol": "AAPL", "sec_type": "OPT", "con_id": 265598})
    assert option.status_code == 400 and "期权" in option.json()["error"]
    listed = client.get("/api/watchlist").json()["watchlist"]["symbols"]
    assert listed == []

    added = client.post(
        "/api/watchlist",
        json={"symbol": msft["symbol"], "sec_type": msft["sec_type"], "con_id": msft["con_id"]},
    )
    assert added.status_code == 200, added.text
    body = added.json()
    assert body["ok"] is True and body["already"] is False and body["symbol"] == "MSFT"
    assert body["watchlist"]["symbols"] == ["MSFT"]
    assert fake.watchlist_md_calls[-1]["active"] is True
    assert fake.watchlist_md_calls[-1]["symbols"] == ["MSFT"]
    assert fake.watchlist_md_calls[-1]["exchange"] == "SMART"
    assert fake.watchlist_md_calls[-1]["contracts"] == [{"symbol": "MSFT", "con_id": 272093, "sec_type": "STK"}]
    saved = json.loads(engine.cfg.watchlist_panel_path.read_text(encoding="utf-8"))
    assert saved["symbols"][0]["con_id"] == 272093
    assert saved["symbols"][0]["sec_type"] == "STK"

    dup = client.post(
        "/api/watchlist",
        json={"symbol": "MSFT", "sec_type": "STK", "con_id": 272093},
    )
    assert dup.status_code == 200 and dup.json()["already"] is True
    assert dup.json()["watchlist"]["count"] == 1

    many = client.get("/api/watchlist/search", params={"q": "AAPL"})
    assert many.status_code == 200
    picked = next(row for row in many.json()["rows"] if row["symbol"] == "AAPL")
    selected = client.post(
        "/api/watchlist",
        json={"symbol": picked["symbol"], "sec_type": picked["sec_type"], "con_id": picked["con_id"]},
    )
    assert selected.status_code == 200 and selected.json()["already"] is False

    removed = client.post("/api/watchlist/remove", json={"symbol": "MSFT"})
    assert removed.json()["watchlist"]["symbols"] == ["AAPL"]
    assert fake.watchlist_md_calls[-1]["symbols"] == ["AAPL"]
    assert fake.watchlist_md_calls[-1]["contracts"][0]["con_id"] == 265598
    assert "MSFT" not in {row["symbol"] for row in json.loads(engine.cfg.watchlist_panel_path.read_text(encoding="utf-8"))["symbols"]}


def test_watchlist_search_requires_connection(engine, fake):
    client = _client(engine)
    fake.disconnect()
    missed = client.get("/api/watchlist/search", params={"q": "AAPL"})
    assert missed.status_code == 400 and missed.json()["error"] == "未连接"
    blocked = client.post("/api/watchlist", json={"symbol": "AAPL", "sec_type": "STK", "con_id": 265598})
    assert blocked.status_code == 400 and blocked.json()["error"] == "未连接"


def test_ambiguous_symbol_is_not_saved_without_con_id(engine, fake):
    client = _client(engine)
    fake.set_contract_choices(
        "AAPL",
        [
            _stk("AAPL", 1, primary_exchange="NASDAQ", long_name="苹果甲"),
            _stk("AAPL", 2, primary_exchange="NYSE", long_name="苹果乙"),
        ],
    )
    missed = client.post("/api/watchlist", json={"symbol": "AAPL"})
    assert missed.status_code == 400 and "列表" in missed.json()["error"]
    picked = client.post("/api/watchlist", json={"symbol": "AAPL", "sec_type": "STK", "con_id": 2})
    assert picked.status_code == 200 and picked.json()["con_id"] == 2
    saved = json.loads(engine.cfg.watchlist_panel_path.read_text(encoding="utf-8"))
    assert saved["symbols"] == [
        {
            "symbol": "AAPL",
            "sec_type": "STK",
            "con_id": 2,
            "primary_exchange": "NYSE",
            "long_name": "苹果乙",
            "added_at": saved["symbols"][0]["added_at"],
            "order": 0,
        }
    ]


def test_add_script_posts_selected_contract_not_raw_text():
    js = (Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "watchlist.js").read_text(
        encoding="utf-8"
    )
    assert "/api/watchlist/search" in js
    assert "con_id" in js
    assert "请选择一只" in js
    assert "无匹配" in js
    assert "getBoundingClientRect" in js
    css = (
        Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "app.css"
    ).read_text(encoding="utf-8")
    results = css.split(".watchlist-results {", 1)[1].split("}", 1)[0]
    assert "position: fixed" in results
    assert "z-index: 40" in results
    buttons = css.split(".watchlist-add .btn,", 1)[1].split("}", 1)[0]
    assert "height: 24px" in buttons and "font-size: 12px" in buttons
    assert ".watchlist-table {" not in css
    assert "reqMatchingSymbols" in ALLOWED_ECLIENT_METHODS
    assert_allowed("reqMatchingSymbols")


def test_search_dropdown_shows_hits_and_empty_state():
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node")
    script = r"""
const fs = require("fs");
const vm = require("vm");
const lists = {};
function el(id) {
  if (lists[id]) return lists[id];
  const node = {
    id: id,
    hidden: true,
    value: "",
    innerHTML: "",
    style: {},
    _attr: {},
    getAttribute: function (name) { return this._attr[name] || ""; },
    setAttribute: function (name, value) { this._attr[name] = String(value); },
    getBoundingClientRect: function () { return { left: 24, top: 40, bottom: 64, right: 240, width: 216, height: 24 }; },
    addEventListener: function (type, fn) { (this._on || (this._on = {}))[type] = fn; },
    querySelectorAll: function () { return []; },
  };
  lists[id] = node;
  return node;
}
const document = {
  body: { getAttribute: function () { return ""; } },
  getElementById: function (id) { return el(id); },
  addEventListener: function () {},
  querySelectorAll: function () { return []; },
};
let payload = { ok: true, rows: [] };
function fetch() {
  return Promise.resolve({
    status: payload.ok ? 200 : 400,
    json: function () { return Promise.resolve(payload); },
  });
}
const window = {
  document: document,
  innerWidth: 1200,
  innerHeight: 800,
  addEventListener: function () {},
  setTimeout: setTimeout,
  clearTimeout: clearTimeout,
  fetch: fetch,
};
const context = vm.createContext({
  window: window,
  document: document,
  fetch: fetch,
  setTimeout: setTimeout,
  clearTimeout: clearTimeout,
  console: console,
});
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context, { filename: "watchlist.js" });
const input = el("watchlist-symbol");
const list = el("watchlist-results");
input.value = "苹果";
input._on.input({ target: input });
setTimeout(function () {
  if (list.hidden || list.innerHTML.indexOf("无匹配") < 0) {
    console.error("empty", list.hidden, list.innerHTML);
    process.exit(2);
  }
  if (!list.style.top || list.style.top === "0px") {
    console.error("not placed", JSON.stringify(list.style));
    process.exit(3);
  }
  payload = { ok: true, rows: [{ symbol: "AAPL", name: "苹果", market: "NASDAQ", type: "股票", sec_type: "STK", con_id: 265598 }] };
  input._on.input({ target: input });
  setTimeout(function () {
    if (list.innerHTML.indexOf("data-watch-pick") < 0 || list.innerHTML.indexOf("AAPL") < 0 || list.innerHTML.indexOf("苹果") < 0) {
      console.error("hits", list.innerHTML);
      process.exit(4);
    }
    if (list.getAttribute("aria-expanded") && input.getAttribute("aria-expanded") !== "true") {
      console.error("aria");
      process.exit(5);
    }
    console.log("ok");
  }, 400);
}, 400);
"""
    js = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "watchlist.js"
    proc = subprocess.run([node, "-e", script, str(js)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_follow_rows_are_quotes_and_sort_is_one_segment(engine):
    client = _client(engine)
    page = client.get("/").text
    follow = page[page.index('id="page-follow"') : page.index('id="page-status"')]
    assert 'class="view-toggle" id="watchlist-sort-toggle"' in follow
    change = follow[follow.index('data-sort="change"') : follow.index('data-sort="change"') + 90]
    manual = follow[follow.index('data-sort="manual"') : follow.index('data-sort="manual"') + 90]
    assert 'aria-pressed="false"' in change and ">涨跌幅</button>" in change
    assert 'aria-pressed="true"' in manual and ">手工</button>" in manual
    assert 'id="watchlist-sort-change"' not in follow
    assert 'id="watchlist-sort-manual"' not in follow
    assert "按涨跌幅" not in follow and "手工序" not in follow
    assert ">加入</button>" not in follow
    menu_at = follow.index('id="watchlist-menu"')
    assert "hidden" in follow[menu_at - 40 : menu_at + 80]
    table = follow[follow.index('id="watchlist-table"') : menu_at]
    for banned in ("上移", "下移", "下单", "删除", "watchlist-move", "watchlist-order", "watchlist-remove"):
        assert banned not in table
    assert 'data-menu="order"' in follow and 'data-menu="remove"' in follow
    assert 'data-menu="up"' in follow and 'data-menu="down"' in follow
    rendered = render_watchlist_table(
        {
            "count": 2,
            "rows": [
                {"symbol": "AAPL", "name": "苹果", "last_text": "190.00", "change_text": "+1.00", "change_pct_text": "+0.53%", "quote_label": "盘中"},
                {"symbol": "MSFT", "name": "微软", "last_text": "420.00", "change_text": "+2.00", "change_pct_text": "+0.48%", "quote_label": "盘中"},
            ],
        }
    )
    assert 'data-watch-menu="AAPL"' in rendered and 'data-watch-menu="MSFT"' in rendered
    assert 'draggable="true"' in rendered
    for banned in ("上移", "下移", ">下单<", ">删除<", "watchlist-move", "watchlist-order", "watchlist-remove", "data-move=", "data-order-symbol", "data-remove-symbol"):
        assert banned not in rendered
    js = (Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "watchlist.js").read_text(encoding="utf-8")
    assert "watchlist-move" not in js and "watchlist-order" not in js and "watchlist-remove" not in js
    assert "contextmenu" in js and "pointerdown" in js and "data-watch-menu" in js
    assert 'action === "order"' in js and "openTicket(menuSymbol)" in js
    assert 'if (row && !event.target.closest("button, a, input"))' not in js
    assert "/api/watchlist/draft" not in js
    assert "OrderHub" in js and "openGlobalDrawer" in js
    help_follow = page[page.index('id="help-follow"') : page.index('id="help-names"')]
    assert "Gateway" in help_follow and "conid" in help_follow
    assert "点一行即写入" in help_follow


def test_pick_adds_contract_and_menu_does_not_place():
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        raise AssertionError("需要 node")
    script = r"""
const fs = require("fs");
const vm = require("vm");
const nodes = {};
const posts = [];
function button(attrs) {
  return {
    hidden: false,
    disabled: false,
    _attr: Object.assign({}, attrs),
    getAttribute: function (name) { return this._attr[name] == null ? "" : String(this._attr[name]); },
    setAttribute: function (name, value) { this._attr[name] = String(value); },
    closest: function (sel) {
      if (sel === "[data-sort]" && this._attr["data-sort"]) return this;
      if (sel === "[data-watch-pick]" && this._attr["data-watch-pick"]) return this;
      if (sel === "#watchlist-menu [data-menu]" && this._attr["data-menu"]) return this;
      if (sel === "[data-watch-menu]" && this._attr["data-watch-menu"]) return this;
      return null;
    },
    getBoundingClientRect: function () { return { left: 12, top: 40, bottom: 64, right: 90, width: 78, height: 24 }; },
  };
}
const sortItems = [button({ "data-sort": "change" }), button({ "data-sort": "manual" })];
const menuItems = {
  order: button({ "data-menu": "order" }),
  up: button({ "data-menu": "up" }),
  down: button({ "data-menu": "down" }),
  remove: button({ "data-menu": "remove" }),
};
function el(id) {
  if (nodes[id]) return nodes[id];
  const node = {
    id: id,
    hidden: id !== "watchlist-sort-toggle",
    value: "",
    innerHTML: "",
    textContent: "",
    style: {},
    _attr: {},
    _on: {},
    getAttribute: function (name) { return this._attr[name] == null ? "" : String(this._attr[name]); },
    setAttribute: function (name, value) { this._attr[name] = String(value); },
    removeAttribute: function (name) { delete this._attr[name]; },
    addEventListener: function (type, fn) { this._on[type] = fn; },
    getBoundingClientRect: function () { return { left: 24, top: 40, bottom: 64, right: 240, width: 216, height: 24 }; },
    querySelector: function () { return null; },
    querySelectorAll: function () { return []; },
  };
  if (id === "watchlist-sort-toggle") {
    node.querySelectorAll = function (sel) { return sel === "[data-sort]" ? sortItems : []; };
  }
  if (id === "watchlist-menu") {
    node.querySelector = function (sel) {
      const match = /data-menu="([^"]+)"/.exec(sel || "");
      return match ? menuItems[match[1]] || null : null;
    };
  }
  if (id === "watchlist-ticket-form") {
    const fields = {
      qty: { value: "1" },
      limit_price: { value: "190" },
      order_type: { value: "LMT" },
      side: { value: "BUY" },
    };
    node.querySelector = function (sel) {
      const match = /name=([a-z_]+)/.exec(sel || "");
      return match ? fields[match[1]] || null : null;
    };
  }
  nodes[id] = node;
  return node;
}
const document = {
  body: { getAttribute: function () { return ""; } },
  getElementById: function (id) { return el(id); },
  addEventListener: function (type, fn) { (this._on || (this._on = {}))[type] = fn; },
  querySelectorAll: function () { return []; },
};
function fetch(url, opts) {
  if (opts && opts.method === "POST") {
    posts.push({ url: url, body: JSON.parse(opts.body) });
  }
  return Promise.resolve({
    status: 200,
    json: function () {
      return Promise.resolve({
        ok: true,
        already: false,
        watchlist: {
          symbols: ["AAPL", "MSFT"],
          count: 2,
          limit: 30,
          rows: [
            { symbol: "AAPL", name: "苹果", last_text: "190.00", change_text: "+1", change_pct_text: "+1%", change_pct_num: 1, quote_label: "盘中" },
            { symbol: "MSFT", name: "微软", last_text: "420.00", change_text: "+5", change_pct_text: "+5%", change_pct_num: 5, quote_label: "盘中" },
          ],
        },
      });
    },
  });
}
const window = {
  document: document,
  innerWidth: 1200,
  innerHeight: 800,
  OrderHub: {
    openGlobalDrawer: function (spec) { posts.push({ url: "drawer:" + spec.symbol }); },
  },
  addEventListener: function () {},
  setTimeout: setTimeout,
  clearTimeout: clearTimeout,
  fetch: fetch,
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({
  window: window, document: document, fetch: fetch, setTimeout: setTimeout, clearTimeout: clearTimeout, console: console,
}), { filename: "watchlist.js" });
function fail(code, msg) { console.error(msg); process.exit(code); }
const block = {
  symbols: ["AAPL", "MSFT"],
  count: 2,
  limit: 30,
  rows: [
    { symbol: "AAPL", name: "苹果", last_text: "190.00", change_text: "+1", change_pct_text: "+1%", change_pct_num: 1, quote_label: "盘中" },
    { symbol: "MSFT", name: "微软", last_text: "420.00", change_text: "+5", change_pct_text: "+5%", change_pct_num: 5, quote_label: "盘中" },
  ],
};
window.WatchlistPage.apply({ watchlist: block });
const body = el("watchlist-body").innerHTML;
if (body.indexOf("data-watch-menu=\"AAPL\"") < 0 || body.indexOf("draggable=\"true\"") < 0) fail(2, body);
["上移", "下移", ">下单<", ">删除<", "watchlist-move", "watchlist-order", "watchlist-remove"].forEach(function (word) {
  if (body.indexOf(word) >= 0) fail(3, word + " " + body);
});
if (sortItems[0].getAttribute("aria-pressed") !== "false" || sortItems[1].getAttribute("aria-pressed") !== "true") {
  fail(4, "sort pressed");
}
const row = {
  symbol: "MSFT",
  closest: function (sel) {
    if (sel === "#watchlist-table tr.watchlist-row" || sel === "tr.watchlist-row") {
      return { getAttribute: function (name) { return name === "data-symbol" ? row.symbol : ""; } };
    }
    return null;
  },
};
document._on.contextmenu({ target: row, clientX: 30, clientY: 80, preventDefault: function () {} });
const menu = el("watchlist-menu");
if (menu.hidden || menu.getAttribute("data-symbol") !== "MSFT") fail(5, "menu msft");
if (menuItems.up.hidden || menuItems.up.disabled || !menuItems.down.disabled) fail(6, "move state");
document._on.click({
  target: menuItems.order,
  preventDefault: function () {},
  stopPropagation: function () {},
});
if (!posts.some(function (item) { return item.url === "drawer:MSFT"; })) fail(7, "ticket");
if (posts.some(function (item) { return item.url.indexOf("/draft") >= 0; })) fail(8, "draft posted");
row.symbol = "AAPL";
document._on.pointerdown({ target: row, pointerType: "touch", clientX: 40, clientY: 90 });
setTimeout(function () {
  if (menu.hidden || menu.getAttribute("data-symbol") !== "AAPL") fail(9, "long press");
  if (!menuItems.up.disabled || menuItems.down.disabled) fail(10, "aapl move");
  document._on.click({ target: row, preventDefault: function () {}, stopPropagation: function () {} });
  if (menu.hidden || menu.getAttribute("data-symbol") !== "AAPL") fail(16, "row click closed menu");
  el("watchlist-sort-toggle")._on.click({
    target: sortItems[0],
    preventDefault: function () {},
    stopPropagation: function () {},
  });
  const sorted = el("watchlist-body").innerHTML;
  if (sorted.indexOf("draggable=\"false\"") < 0) fail(11, sorted);
  if (sorted.indexOf("MSFT") > sorted.indexOf("AAPL")) fail(12, sorted);
  if (sortItems[0].getAttribute("aria-pressed") !== "true" || sortItems[1].getAttribute("aria-pressed") !== "false") fail(13, "segment");
  document._on.contextmenu({ target: row, clientX: 30, clientY: 80, preventDefault: function () {} });
  if (!menuItems.up.hidden || !menuItems.down.hidden) fail(14, "change menu");
  document._on.click({
    target: button({ "data-watch-pick": "1", "data-symbol": "NVDA", "data-sec-type": "STK", "data-con-id": "481690752" }),
    preventDefault: function () {},
    stopPropagation: function () {},
  });
  setTimeout(function () {
    const add = posts.filter(function (item) { return item.url === "/api/watchlist"; })[0];
    if (!add || add.body.symbol !== "NVDA" || add.body.con_id !== 481690752 || add.body.sec_type !== "STK") {
      fail(15, JSON.stringify(posts));
    }
    console.log("ok");
  }, 0);
}, 600);
"""
    js = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static" / "watchlist.js"
    proc = subprocess.run([node, "-e", script, str(js)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr or proc.stdout
