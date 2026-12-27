"""报告页「导出 HTML」：离线单文件、与 CSV 同数、转义与不外泄内部字段。数据全部虚构。"""

from __future__ import annotations

import csv
import io
import re
import subprocess
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.models import ObservedExecution, Position
from ibkr_engine.web.app import create_app
from ibkr_engine.web.report_html import export_report_html

pytestmark = pytest.mark.usefixtures("two_person_ledger")

STATIC = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web" / "static"
Q = "start=2026-12-01&end=2026-12-05&trader=partner"


def _ex(eid: str, oid: int, sym: str, side: str, qty: float, px: float, day: int, rpnl: float = 0.0) -> ObservedExecution:
    return ObservedExecution(
        eid, oid, sym, side, qty, px, datetime(2026, 12, day, 15, oid % 60, tzinfo=timezone.utc),
        commission=1.0, realized_pnl=rpnl, currency="USD", sec_type="STK", trade_date=f"2026-12-0{day}", perm_id=oid,
    )


@pytest.fixture
def client(engine, fake) -> TestClient:
    for ex in (
        _ex("fakeexec-a1", 901, "NVDA", "BOT", 100, 100.0, 1),
        _ex("fakeexec-a2", 902, "NVDA", "SLD", 100, 105.0, 2, 498.0),
        _ex("fakeexec-b1", 903, "AAPL", "BOT", 50, 200.0, 3),
        _ex("fakeexec-b2", 904, "AAPL", "SLD", 50, 196.0, 3, -202.0),
        _ex("fakeexec-c1", 905, "MSFT", "BOT", 10, 300.0, 3),
    ):
        engine.store.observe_execution(ex)
    fake.set_positions([Position("MSFT", 11, qty=10.0, avg_cost=300.1, market_price=310.0, unrealized_pnl=99.0)])
    fake.connect()
    return TestClient(create_app(engine))


def _table(html: str, table_id: str) -> tuple[list[list[str]], list[str]]:
    tbl = re.search(rf'<table id="{table_id}">(.*?)</table>', html, re.S).group(1)

    def rows(part: str) -> list[list[str]]:
        m = re.search(rf"<{part}>(.*?)</{part}>", tbl, re.S)
        return [
            [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1) if m else "", re.S)
        ]

    foot = rows("tfoot")
    return rows("tbody"), foot[0] if foot else []


def _csv(client: TestClient, name: str, qs: str = Q) -> list[list[str]]:
    text = client.get(f"/api/reports/{name}.csv?{qs}").text
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


def _f(cell: str) -> float:
    return float(cell.replace(",", "").rstrip("%"))


def test_html_numbers_match_csv(client: TestClient) -> None:
    resp = client.get(f"/api/reports/subbook.html?{Q}")
    assert resp.status_code == 200
    html = resp.text

    def body(table_id: str, name: str) -> tuple[list, list, list]:
        """两边第一列都是编号，先核对编号一样，再去掉它比数字。"""
        rows, foot = _table(html, table_id)
        ref = _csv(client, name)
        assert {r[0] for r in rows} == {r[0] for r in ref[1:] if r[0]}
        return [r[1:] for r in rows], foot[1:], [r[1:] for r in ref]

    days, day_foot, daily = body("t-daily", "daily")
    assert [r[0] for r in days] == [r[1] for r in daily[1:-1]] == ["2026-12-03", "2026-12-02", "2026-12-01"]
    # 列对应：挂单 平仓 股数 成交额 当日盈亏 累计盈亏
    assert [(r[2], r[6] == "未平仓") for r in days] == [("1", False), ("1", False), ("0", True)]
    days[2][6] = "0.00"  # 当天没有平仓的写「未平仓」，CSV 里是 0
    for row, ref in zip([*days, day_foot], daily[1:]):
        assert [_f(row[i]) for i in (1, 2, 3, 4, 6, 7)] == [_f(ref[i]) for i in (2, 4, 7, 10, 13, 14)]
        assert -_f(row[5]) == _f(ref[11])
    assert _f(day_foot[6]) == 296.0

    lots, lot_foot, positions = body("t-open", "positions")
    positions = positions[1:]
    assert len(lots) == len(positions) == 1
    assert [_f(c) for c in lots[0][2:8]] == [_f(c) for c in positions[0][3:9]]
    assert _f(lot_foot[6]) == _f(positions[0][7]) != 0

    syms, sym_foot, ref_syms = body("t-symbol", "symbols")
    ref_syms = {r[0]: r for r in ref_syms[1:]}
    assert {r[0] for r in syms} == {r[0] + r[1] for r in ref_syms.values()}
    assert _f(sym_foot[4]) == sum(_f(r[7]) for r in ref_syms.values())
    assert _f(sym_foot[6]) == pytest.approx(sum(_f(r[9]) for r in ref_syms.values()))

    # 文件里自带的两个 CSV 按钮就是面板同一份 CSV
    hrefs = re.findall(r'href="data:text/csv;charset=utf-8,([^"]+)"', html)
    assert [urllib.parse.unquote(h) for h in hrefs] == [
        client.get(f"/api/reports/{n}.csv?{Q}").text for n in ("positions", "daily")
    ]


def test_each_matched_trade_is_listed_with_the_orders_behind_it(client: TestClient) -> None:
    html = client.get(f"/api/reports/subbook.html?{Q}").text
    trips, _ = _table(html, "t-trips")
    assert [(r[0], r[1], r[2][:4], *r[3:]) for r in trips] == [
        ("CL2", "2026-12-03", "AAPL", "多", "50", "200.00", "196.00", "-2.00", "-202.00"),
        ("CL1", "2026-12-02", "NVDA", "多", "100", "100.00", "105.00", "-2.00", "+498.00"),
    ]
    details = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)) for x in re.findall(r"<template>(.*?)</template>", html, re.S)]
    assert len(details) == len(trips)
    assert not any("不算在这笔" in x for x in details)  # 整张单都用上时不加说明
    assert re.search(r"CL1-1 买 开仓 \S+ \S+ 100 100\.00 CL1-2 卖 平仓 \S+ \S+ 100 105\.00", details[1]) and re.search(r"CL2-1 买 开仓 \S+ \S+ 50 200\.00", details[0])


def test_matched_trade_shows_only_the_part_of_an_order_it_used(client: TestClient, engine) -> None:
    engine.store.observe_execution(_ex("fakeexec-d1", 906, "KO", "BOT", 300, 60.0, 4))
    engine.store.observe_execution(_ex("fakeexec-d2", 907, "KO", "SLD", 120, 61.0, 5, 118.0))
    html = client.get(f"/api/reports/subbook.html?{Q}&symbol=%3DKO").text
    detail = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.search(r"<template>(.*?)</template>", html, re.S).group(1)))
    assert re.search(r"CL3-1 买 开仓 \S+ \S+ 120 60\.00 这张单共 300 股，另外 180 股不算在这笔 CL3-2 卖 平仓 \S+ \S+ 120 61\.00", detail)


def test_trade_number_does_not_change_with_filters(client: TestClient) -> None:
    def numbers(extra: str) -> dict:
        r = client.get(f"/api/reports/subbook?{Q}{extra}").json()
        return {t["round_trip_id"]: t["no"] for t in r["round_trips"]}
    everything = numbers("")
    assert sorted(everything.values()) == ["CL1", "CL2"]
    only = numbers("&symbol=%3DAAPL")
    assert len(only) == 1 and only.items() <= everything.items() and list(only.values()) == ["CL2"]


def test_short_trade_shows_open_price_first(client: TestClient, engine) -> None:
    engine.store.observe_execution(_ex("fakeexec-e1", 908, "KO", "SLD", 80, 62.0, 4))
    engine.store.observe_execution(_ex("fakeexec-e2", 909, "KO", "BOT", 80, 60.0, 5, 158.0))
    html = client.get(f"/api/reports/subbook.html?{Q}&symbol=%3DKO").text
    trips, _ = _table(html, "t-trips")
    assert [r[3:] for r in trips] == [["空", "80", "62.00", "60.00", "-2.00", "+158.00"]]


def test_html_follows_symbol_filter_including_unrealized(client: TestClient) -> None:
    html = client.get(f"/api/reports/subbook.html?{Q}&symbol=%3DNVDA").text
    assert "代码 NVDA" in html
    days, foot = _table(html, "t-daily")
    assert [r[1] for r in days] == ["2026-12-02", "2026-12-01"] and _f(foot[7]) == 498.0
    # 持仓只有 MSFT：按 NVDA 导出时，顶栏未实现也必须是 0，不能带上别的股票
    stats = re.sub(r"<[^>]+>", " ", html.split('id="stats">', 1)[1].split("data-sec=", 1)[0])
    assert re.search(r"未实现\s+0\.00", stats) and re.search(r"总盈亏（未计借券费）\s+\+498\.00", stats)
    assert "MSFT" not in html

    empty = client.get(f"/api/reports/subbook.html?{Q}&symbol=%3DZZZZ")
    assert empty.status_code == 200 and "当前筛选下没有交易" in empty.text


def test_html_is_download_only_offline_and_leaks_nothing(client: TestClient) -> None:
    resp = client.get(f"/api/reports/subbook.html?{Q}")
    assert resp.headers["content-disposition"] == 'attachment; filename="hetian-report-partner-2026-12-01-2026-12-05.html"'
    assert resp.headers["x-content-type-options"] == "nosniff"
    html = resp.text
    assert not re.search(r"https?://|<link|<iframe|@import|\ssrc=|url\(", html)
    assert all(h.startswith("data:text/csv") for h in re.findall(r'href="([^"]*)"', html))
    for word in ("fakeexec-", "query_id", "exec_id", "order_key", "net_liquidation"):
        assert word not in html


def test_html_escapes_user_text(client: TestClient) -> None:
    rep = client.get("/api/reports/subbook?start=2026-12-01&end=2026-12-05&trader=all").json()
    evil = '</script><img src=x onerror="alert(1)">'
    rep["symbol_filter"] = evil
    for row in [*rep["open_lots"], *rep["by_symbol"]]:
        row["name_zh"] = row["trader_name"] = evil
    html = export_report_html(rep)
    assert "<img" not in html and "&lt;img" in html
    rep["active_trader"] = "partner"
    rep["cards"]["partner"]["name"] = evil
    assert "<img" not in export_report_html(rep)


def test_html_says_so_when_live_valuation_missing(client: TestClient) -> None:
    rep = client.get(f"/api/reports/subbook?{Q}").json()
    rep["valuation_available"] = False
    assert "未实现盈亏不可用" in export_report_html(rep)


PAGE_SCRIPT = r"""
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const handlers = {}, urls = [], timers = [];
let html = "";
const host = {
  addEventListener: (t, fn) => { (handlers[t] = handlers[t] || []).push(fn); },
  contains: () => false, querySelector: () => null, querySelectorAll: () => [],
  hasAttribute: () => false, setAttribute() {}, getAttribute: () => null,
  get innerHTML() { return html; }, set innerHTML(v) { html = String(v); },
};
const win = {
  document: { readyState: "complete", activeElement: null, getElementById: (id) => (id === "ledger-root" ? host : null), querySelector: () => null, querySelectorAll: () => [], addEventListener() {} },
  location: { hash: "#returns" }, addEventListener() {}, console, URLSearchParams, Intl,
  setTimeout: (fn) => timers.push(fn), clearTimeout: (id) => { if (id) timers[id - 1] = null; },
  fetch: (u) => { urls.push(String(u)); return new Promise(() => {}); },
};
win.window = win;
vm.createContext(win);
for (const f of ["desk-core.js", "desk-ui.js", "desk-table.js", "ledger-schemas.js", "ledger.js"]) {
  vm.runInContext(fs.readFileSync(path.join(process.argv[1], f), "utf8"), win, { filename: f });
}
const links = () => [...html.matchAll(/<a href="([^"]+)" download[^>]*>([^<]+)</g)].map((m) => [m[2], m[1].replace(/&amp;/g, "&")]);
const fire = (type, attr, value) => {
  const t = { value, hasAttribute: (k) => k === attr, getAttribute: (k) => (k === attr ? "1" : null), closest: () => null };
  handlers[type].forEach((fn) => fn({ type, target: t }));
  timers.splice(0).forEach((fn) => fn && fn());
};
win.LedgerPage.boot(); win.LedgerPage.refresh();
fire("input", "data-sb-sym", "nvda");
fire("change", "data-sb-owner", "me");
const got = Object.fromEntries(links());
const qs = urls[urls.length - 1].split("?")[1];
assert.ok(qs.includes("symbol=NVDA") && qs.includes("trader=me"), qs);
assert.strictEqual(got["导出 HTML"], "/api/reports/subbook.html?" + qs);
assert.strictEqual(got["导出 CSV"], "/api/reports/subbook.csv?" + qs);
"""


def test_page_export_links_follow_current_filters() -> None:
    res = subprocess.run(["node", "-e", PAGE_SCRIPT, str(STATIC)], capture_output=True, text=True, timeout=20)
    assert res.returncode == 0, res.stderr
