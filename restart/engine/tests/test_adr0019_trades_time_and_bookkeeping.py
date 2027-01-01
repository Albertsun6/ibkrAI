"""ADR-0019 回归测试：挂单级交易历史、美东最佳时间分析、独立多人记账与 DeskUI 前端门禁。"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ibkr_engine.flex import parse_flex_statement
from ibkr_engine.models import ObservedExecution
from ibkr_engine.order_preview import panel_csrf_token
from ibkr_engine.trade_time_analytics import (
    build_pnl_time_report,
    build_trades_history,
    classify_et_session,
    resolve_et_date_range,
)
from ibkr_engine.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]
STATIC_DIR = REPO_ROOT / "restart" / "engine" / "src" / "ibkr_engine" / "web" / "static"


def _exec(
    *,
    exec_id: str,
    symbol: str,
    side: str,
    qty: float,
    price: float,
    utc_ts: str,
    order_id: int | str = 0,
    perm_id: int | str = 0,
    commission: float = 0.5,
    realized_pnl: float | None = None,
    currency: str = "USD",
    account: str = "U100001",
    exchange: str = "NASDAQ",
    has_exact_time: bool = True,
) -> dict:
    return {
        "exec_id": exec_id,
        "symbol": symbol,
        "sec_type": "STK",
        "side": side,
        "qty": qty,
        "price": price,
        "exec_time": utc_ts,
        "ib_order_id": order_id,
        "perm_id": perm_id,
        "commission": commission,
        "realized_pnl": realized_pnl,
        "currency": currency,
        "account_masked": account,
        "exchange": exchange,
        "source": "live",
        "has_exact_time": has_exact_time,
    }


# ---------------------------------------------------------------------------
# 1. 美东时间分类、夏令时、周日夜盘与早收盘
# ---------------------------------------------------------------------------


def test_et_session_dst_sunday_overnight_and_early_close() -> None:
    # 2026-03-08 夏令时切换日（EDT = UTC-4）: 13:30 UTC -> 09:30 ET (开盘)
    dt_dst_spring = datetime(2026, 3, 9, 13, 35, tzinfo=timezone.utc)
    assert classify_et_session(dt_dst_spring) == "open_1h"

    # 2026-11-02 冬令时切换后（EST = UTC-5）: 14:35 UTC -> 09:35 ET (开盘)
    dt_dst_fall = datetime(2026, 11, 2, 14, 35, tzinfo=timezone.utc)
    assert classify_et_session(dt_dst_fall) == "open_1h"

    # 周日 20:30 ET 夜盘 -> 归入 overnight 且周一交易日语义
    dt_sun_night = datetime(2026, 12, 7, 1, 30, tzinfo=timezone.utc)  # 2026-12-06 20:30 EST (周日)
    assert classify_et_session(dt_sun_night) == "overnight"

    # 早收盘日（感恩节次日 2026-11-27，13:00 ET 收盘）：12:30 ET 属尾盘，13:15 ET 属盘后
    dt_early_power = datetime(2026, 11, 27, 17, 30, tzinfo=timezone.utc)  # 12:30 EST
    dt_early_after = datetime(2026, 11, 27, 18, 15, tzinfo=timezone.utc)  # 13:15 EST
    assert classify_et_session(dt_early_power) == "power_hour"
    assert classify_et_session(dt_early_after) == "after"


def test_date_presets_today_month_quarter_all() -> None:
    cut = date(2026, 12, 9)
    ear = date(2026, 1, 15)
    assert resolve_et_date_range("today", "", "", cutoff_date=cut, earliest_date=ear) == ("2026-12-09", "2026-12-09", "today")
    assert resolve_et_date_range("month", "", "", cutoff_date=cut, earliest_date=ear) == ("2026-12-01", "2026-12-09", "month")
    assert resolve_et_date_range("quarter", "", "", cutoff_date=cut, earliest_date=ear) == ("2026-10-01", "2026-12-09", "quarter")
    assert resolve_et_date_range("all", "", "", cutoff_date=cut, earliest_date=ear) == ("2026-01-15", "2026-12-09", "all")


# ---------------------------------------------------------------------------
# 2. 挂单级可折叠交易历史：同一挂单聚合、不同挂单绝不合并、统计与筛选
# ---------------------------------------------------------------------------


def test_trades_history_order_grouping_stats_and_filters() -> None:
    execs = [
        # 同一挂单 perm_id=501 分 3 笔成交（SNDK 买入）
        _exec(exec_id="e1", symbol="SNDK", side="BOT", qty=90, price=97.40, utc_ts="2026-12-07T23:07:01Z", perm_id=501, commission=0.60),
        _exec(exec_id="e2", symbol="SNDK", side="BOT", qty=10, price=97.40, utc_ts="2026-12-07T23:07:02Z", perm_id=501, commission=0.07),
        _exec(exec_id="e3", symbol="SNDK", side="BOT", qty=165, price=97.41, utc_ts="2026-12-07T23:07:05Z", perm_id=501, commission=1.11),
        # 不同挂单 perm_id=502（同日同标的，绝不合并；12:00 EST = 17:00 UTC 属盘中）
        _exec(exec_id="e4", symbol="SNDK", side="BOT", qty=50, price=98.00, utc_ts="2026-12-07T17:00:00Z", perm_id=502, commission=0.35),
        # 另一标的 ANT 卖出，开盘时段（09:35 EST = 14:35 UTC）
        _exec(exec_id="e5", symbol="ANT", side="SLD", qty=42, price=126.75, utc_ts="2026-12-07T14:35:00Z", perm_id=503, commission=0.70, exchange="SMART"),
    ]
    people = [
        {"id": "me", "name": "峰哥", "role": "主理人", "active": True, "builtin": True},
        {"id": "partner", "name": "合作", "role": "合伙人", "active": True, "builtin": True},
    ]

    rep = build_trades_history(
        raw_executions=execs,
        assignments={"e5": "partner"},
        default_trader="me",
        people=people,
        preset="month",
    )
    # 5 笔子成交归为 3 笔挂单
    assert rep["stats"]["order_count"] == 3
    assert rep["stats"]["fill_count"] == 5
    assert rep["stats"]["total_qty"] == pytest.approx(357.0)
    assert rep["stats"]["total_fee_usd"] == pytest.approx(2.83)

    by_key = {o["fill_count"]: o for o in rep["orders"] if o["symbol"] == "SNDK"}
    assert 3 in by_key and 1 in by_key
    assert len(by_key[3]["fills"]) == 3
    assert by_key[3]["trader_id"] == "me"

    # 按时段筛选：open_1h 只保留 ANT（09:35 ET）
    rep_open = build_trades_history(
        raw_executions=execs,
        assignments={"e5": "partner"},
        default_trader="me",
        people=people,
        preset="month",
        session_filter="open_1h",
    )
    assert rep_open["stats"]["order_count"] == 1
    assert rep_open["orders"][0]["symbol"] == "ANT"
    assert rep_open["orders"][0]["trader_id"] == "partner"

    # 按交易人筛选
    rep_partner = build_trades_history(
        raw_executions=execs,
        assignments={"e5": "partner"},
        default_trader="me",
        people=people,
        preset="month",
        trader_filter="partner",
    )
    assert rep_partner["stats"]["order_count"] == 1
    assert rep_partner["orders"][0]["symbol"] == "ANT"


# ---------------------------------------------------------------------------
# 3. 盈亏与最佳时间分析：跨账户隔离、反手 split、保本平仓、非美股/无时刻透明披露
# ---------------------------------------------------------------------------


def test_pnl_time_report_account_isolation_split_breakeven_and_meta() -> None:
    execs = [
        # 账户 A：开盘买入 100 股 @ 100，盘中卖出 150 股 @ 110（role=split：平 100 多 + 开 50 空）
        _exec(exec_id="a1", symbol="NVDA", side="BOT", qty=100, price=100.0, utc_ts="2026-12-07T14:40:00Z", perm_id=1, commission=1.0, account="U_A"),
        _exec(exec_id="a2", symbol="NVDA", side="SLD", qty=150, price=110.0, utc_ts="2026-12-07T16:10:00Z", perm_id=2, commission=1.5, realized_pnl=998.0, account="U_A"),
        # 账户 B：同标的同日买入 100 股 @ 200（不可与账户 A 串账）
        _exec(exec_id="b1", symbol="NVDA", side="BOT", qty=100, price=200.0, utc_ts="2026-12-07T15:00:00Z", perm_id=3, commission=1.0, account="U_B"),
        # 保本平仓（realized_pnl == 0，但配对 close_qty > 0，应计入平仓）
        _exec(exec_id="c1", symbol="AAPL", side="BOT", qty=10, price=150.0, utc_ts="2026-12-07T14:35:00Z", perm_id=4, commission=0.5, account="U_A"),
        _exec(exec_id="c2", symbol="AAPL", side="SLD", qty=10, price=150.0, utc_ts="2026-12-07T16:30:00Z", perm_id=5, commission=0.5, realized_pnl=0.0, account="U_A"),
        # 亏损平仓（尾盘入场 15:10 EST = 20:10 UTC）
        _exec(exec_id="d1", symbol="TSLA", side="BOT", qty=10, price=300.0, utc_ts="2026-12-07T20:10:00Z", perm_id=6, commission=0.5, account="U_A"),
        _exec(exec_id="d2", symbol="TSLA", side="SLD", qty=10, price=280.0, utc_ts="2026-12-07T20:40:00Z", perm_id=7, commission=0.5, realized_pnl=-201.0, account="U_A"),
        # 港股非美股成交（应排除出美股时段排名，在 meta.excluded_non_us_count 披露）
        _exec(exec_id="h1", symbol="0700", side="BOT", qty=100, price=400.0, utc_ts="2026-12-07T02:00:00Z", perm_id=8, commission=10.0, currency="HKD", account="U_A"),
        _exec(exec_id="h2", symbol="0700", side="SLD", qty=100, price=410.0, utc_ts="2026-12-07T03:00:00Z", perm_id=9, commission=10.0, realized_pnl=980.0, currency="HKD", account="U_A"),
        # 无精确时刻 Flex 日期回退成交（应排除出时段排名，在 meta.excluded_no_time_count 披露）
        _exec(exec_id="f1", symbol="MSFT", side="BOT", qty=10, price=400.0, utc_ts="2026-12-07T14:30:00Z", perm_id=10, commission=0.5, account="U_A", has_exact_time=False),
        _exec(exec_id="f2", symbol="MSFT", side="SLD", qty=10, price=410.0, utc_ts="2026-12-07T15:30:00Z", perm_id=11, commission=0.5, realized_pnl=99.0, account="U_A", has_exact_time=False),
    ]
    people = [{"id": "me", "name": "峰哥", "role": "主理人", "active": True, "builtin": True}]
    rep = build_pnl_time_report(
        raw_executions=execs,
        manual_pairings=[],
        assignments={},
        default_trader="me",
        people=people,
        preset="month",
        time_basis="entry",
    )

    # 盈利与亏损分开统计
    assert rep["summary"]["gross_win_usd"] > 0
    assert rep["summary"]["gross_loss_usd"] < 0
    assert rep["summary"]["closed_count"] == 5

    # NVDA 反手单 close_qty 应为 100（非 150）
    nvda_row = [r for r in rep["pnl_rows"] if r["symbol"] == "NVDA"][0]
    assert nvda_row["qty"] == pytest.approx(100.0)
    assert nvda_row["split_open_qty"] == pytest.approx(50.0)

    # meta 透明披露排除项
    meta = rep["time_analytics"]["meta"]
    assert meta["excluded_non_us_count"] == 1
    assert meta["excluded_no_time_count"] == 1
    assert meta["eligible_count"] == 3

    # 最佳时段应为开盘（NVDA +998），最差时段应为尾盘（TSLA -201）
    assert rep["time_analytics"]["best_session"]["id"] == "open_1h"
    assert rep["time_analytics"]["worst_session"]["id"] == "power_hour"


def test_flex_xml_date_only_sets_has_exact_time_false() -> None:
    xml = """<FlexQueryResponse><FlexStatements><FlexStatement>
      <Trades>
        <Trade tradeID="T1" ibExecID="EX1" symbol="AAPL" assetCategory="STK" buySell="BUY"
               quantity="10" tradePrice="150" tradeDate="2026-12-07" currency="USD" />
        <Trade tradeID="T2" ibExecID="EX2" symbol="AAPL" assetCategory="STK" buySell="SELL"
               quantity="-10" tradePrice="155" tradeDate="2026-12-07" dateTime="2026-12-07;10:15:00" currency="USD" />
      </Trades>
    </FlexStatement></FlexStatements></FlexQueryResponse>"""
    trades = parse_flex_statement(xml).trades
    by_id = {t.exec_id: t for t in trades}
    assert by_id["EX1"].has_exact_time is False
    assert by_id["EX2"].has_exact_time is True


# ---------------------------------------------------------------------------
# 4. 独立多人记账：人员 CRUD、payout 不扣减净收益、非法输入 400、严格 CSRF 403、CSV 防注入
# ---------------------------------------------------------------------------


def test_bookkeeping_multi_person_and_api_security(engine, monkeypatch) -> None:
    class Dec9(datetime):  # 下面查的是「本月」，成交和记账都写在 2026-12-07，今天也固定在那个月
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 9, 17, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("ibkr_engine.bookkeeping.datetime", Dec9)
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="t1",
            ib_order_id=101,
            perm_id=1,
            symbol="NVDA",
            side="BOT",
            qty=10.0,
            price=100.0,
            time=datetime(2026, 12, 7, 14, 35, 0, tzinfo=timezone.utc),
            account="U100001",
            commission=1.0,
            realized_pnl=0.0,
            currency="USD",
            sec_type="STK",
        )
    )
    engine.store.observe_execution(
        ObservedExecution(
            exec_id="t2",
            ib_order_id=102,
            perm_id=2,
            symbol="NVDA",
            side="SLD",
            qty=10.0,
            price=120.0,
            time=datetime(2026, 12, 7, 15, 35, 0, tzinfo=timezone.utc),
            account="U100001",
            commission=1.0,
            realized_pnl=198.0,
            currency="USD",
            sec_type="STK",
        )
    )
    store = engine.store
    client = TestClient(create_app(engine))
    csrf = {"X-CSRF-Token": panel_csrf_token(engine)}

    # 0) 核对 /api/reports/pnl-time 正常且退役 /api/trades/history 返回 404
    r_pt = client.get("/api/reports/pnl-time?preset=month")
    assert r_pt.status_code == 200
    assert r_pt.json()["ok"] is True
    assert r_pt.json()["summary"]["closed_count"] == 1
    assert client.get("/api/trades/history?preset=month").status_code == 404
    r_sb = client.get("/api/reports/subbook?preset=month")
    assert r_sb.status_code == 200 and r_sb.json()["ok"] is True

    # 1) 缺 CSRF 须 403
    r_no_csrf = client.post("/api/bookkeeping/people", json={"name": "小李", "role": "财务"})
    assert r_no_csrf.status_code == 403

    # 2) 新增多人成员
    r_add = client.post("/api/bookkeeping/people", json={"name": "小李", "role": "财务"}, headers=csrf)
    assert r_add.status_code == 200
    pid = r_add.json()["person"]["id"]
    assert pid.startswith("p_")

    # 3) 将交易默认交易人切换为小李，并给单笔挂单标记小李（走现行默认归属与批量改属路由）
    assert client.post("/api/trades/assign-trader", json={"default_person_id": pid}, headers=csrf).status_code == 404
    r_def = client.put("/api/bookkeeping/default-owner", json={"person_id": pid}, headers=csrf)
    assert r_def.status_code == 200
    r_asg = client.post("/api/bookkeeping/entries/batch-owner", json={"targets": [{"kind": "exec", "id": "t1"}], "owner_id": pid}, headers=csrf)
    assert r_asg.status_code == 200
    assert store.get_default_trade_person() == pid

    # 4) 软停用小李 -> 默认交易人自动回退到其他启用人员
    r_arch = client.put(f"/api/bookkeeping/people/{pid}", json={"active": False}, headers=csrf)
    assert r_arch.status_code == 200
    assert r_arch.json()["default_trader"] != pid

    # 重新启用小李并记账：费用 50 + 分红 30 + 人员结算 100（payout 不应扣减 combined_net_usd）
    client.put(f"/api/bookkeeping/people/{pid}", json={"active": True}, headers=csrf)
    e1 = client.post(
        "/api/bookkeeping/entries",
        json={"entry_date": "2026-12-07", "kind": "expense", "category": "行情费", "person_id": pid, "currency": "USD", "raw_amount": 50, "note": "=CMD('x')"},
        headers=csrf,
    )
    assert e1.status_code == 200
    e2 = client.post(
        "/api/bookkeeping/entries",
        json={"entry_date": "2026-12-07", "kind": "dividend", "category": "分红", "person_id": "me", "symbol": "AAPL", "currency": "USD", "raw_amount": 30, "note": "Q4"},
        headers=csrf,
    )
    assert e2.status_code == 200
    e3 = client.post(
        "/api/bookkeeping/entries",
        json={"entry_date": "2026-12-07", "kind": "payout", "category": "利润发放", "person_id": pid, "currency": "USD", "raw_amount": 100, "note": "月结"},
        headers=csrf,
    )
    assert e3.status_code == 200

    # NaN / Inf / 0 / 负数须返回 400
    for bad_amt in ("NaN", "Inf", -50, 0):
        r_bad = client.post(
            "/api/bookkeeping/entries",
            json={"entry_date": "2026-12-07", "kind": "expense", "raw_amount": bad_amt},
            headers=csrf,
        )
        assert r_bad.status_code == 400

    # 汇总核对：交易已实现 +198，分红 +30，费用 -50，payout 100 不扣减净收益 -> combined_net = 178
    r_sum = client.get("/api/bookkeeping/summary?preset=month")
    assert r_sum.status_code == 200
    s = r_sum.json()["summary"]
    assert s["trade_realized_usd"] == pytest.approx(198.0, abs=1.0)
    assert s["dividend_income_usd"] == pytest.approx(30.0)
    assert s["expense_usd"] == pytest.approx(-50.0)
    assert s["payout_usd"] == pytest.approx(100.0)
    assert s["combined_net_usd"] == pytest.approx(s["trade_realized_usd"] + 30.0 - 50.0)

    # CSV 导出防公式注入（=CMD('x') 应被前置单引号转义）
    r_csv = client.get("/api/bookkeeping/entries.csv?preset=month")
    assert r_csv.status_code == 200
    assert "'=CMD('x')" in r_csv.text

    # DELETE 缺 CSRF 须 403，带 CSRF 须 200
    eid = e1.json()["entry"]["id"]
    assert client.delete(f"/api/bookkeeping/entries/{eid}").status_code == 403
    assert client.delete(f"/api/bookkeeping/entries/{eid}", headers=csrf).status_code == 200


# ---------------------------------------------------------------------------
# 5. 前端组件库与四大 UI 铁律自动化门禁（Node VM 渲染实测）
# ---------------------------------------------------------------------------


def test_desk_ui_css_token_single_source_of_truth() -> None:
    css = (STATIC_DIR / "desk-ui.css").read_text(encoding="utf-8")
    assert not re.search(r"--(?:c|fs|fw|lb)-[a-z0-9-]+\s*:", css), "desk-ui.css 不得重声明基础主题 Token"
    for js_name in ("trades-history.js", "bookkeeping.js", "ledger-time.js"):
        src = (STATIC_DIR / js_name).read_text(encoding="utf-8")
        assert "X-IBKR-CSRF" not in src, f"{js_name} 须使用标准 X-CSRF-Token 头"
        assert not re.search(r"apiJson\([^)]*\{[^}]*\bbody\s*:\s*\{", src, re.S), f"{js_name} 调用 apiJson 须使用 json 字段"


def test_frontend_three_pages_desk_ui_gates() -> None:
    script = r"""
    const fs = require("fs");
    const vm = require("vm");
    const path = require("path");
    const dir = process.argv[1];

    const nodes = {};
    function makeEl(id) {
      return {
        id,
        innerHTML: "",
        addEventListener() {},
        querySelector() { return null; },
        closest() { return null; },
      };
    }
    ["trades-root", "bookkeeping-root"].forEach((id) => { nodes[id] = makeEl(id); });

    const sandbox = {
      console,
      setTimeout,
      clearTimeout,
      encodeURIComponent,
      location: { hash: "#trades" },
      document: {
        getElementById: (id) => nodes[id] || null,
        querySelector: () => null,
        activeElement: null,
        createElement: () => ({ innerHTML: "", firstChild: null }),
      },
      fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true }) }),
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    vm.createContext(sandbox);

    ["desk-ui.js", "trades-history.js", "ledger-time.js", "bookkeeping.js"].forEach((f) => {
      vm.runInContext(fs.readFileSync(path.join(dir, f), "utf8"), sandbox, { filename: f });
    });

    // 1) 渲染 TradesHistory
    sandbox.TradesHistory._state.data = {
      ok: true,
      start_date: "2026-12-01",
      end_date: "2026-12-09",
      default_trader: "me",
      people: [
        { id: "me", name: "峰哥", active: true },
        { id: "partner", name: "合作", active: true },
      ],
      stats: { order_count: 5, fill_count: 10, total_qty: 1133, total_amount_usd: 188538.94, total_fee_usd: 5.82 },
      orders: [
        {
          order_key: "o1", symbol: "SNDK", side: "BOT", side_zh: "买入",
          qty: 291, avg_price: 97.41, amount_usd: 28345.31, fee_usd: 1.96,
          datetime_et: "2026-12-07 18:07", session: "after", exchange: "NASDAQ",
          fill_count: 5, exec_ids: ["e1"], trader_id: "me", trader_name: "峰哥", fills: []
        }
      ]
    };
    sandbox.TradesHistory.render();

    // 2) 渲染 LedgerTimeView
    sandbox.LedgerTimeView._state.data = {
      ok: true,
      start_date: "2026-12-01",
      end_date: "2026-12-09",
      people: [{ id: "me", name: "峰哥", active: true }],
      summary: { gross_win_usd: 1200, gross_loss_usd: -300, fee_usd: 12.5, net_pnl_usd: 900, win_rate_pct: 66.7, closed_count: 3 },
      pnl_rows: [],
      by_symbol: [],
      time_analytics: {
        by_session: [{ id: "open_1h", label: "开盘", range_et: "09:30–10:30", closed_count: 2, win_rate_pct: 100, gross_win_usd: 1200, gross_loss_usd: 0, net_pnl_usd: 1200 }],
        by_hour: [{ hour_et: 9, label: "09:00–09:59", closed_count: 2, win_rate_pct: 100, gross_win_usd: 1200, gross_loss_usd: 0, net_pnl_usd: 1200 }],
        meta: { eligible_count: 3, excluded_no_time_count: 0, excluded_non_us_count: 0 }
      }
    };
    const ltHtml = sandbox.LedgerTimeView.renderHtml();

    // 3) 渲染 BookkeepingPage
    sandbox.BookkeepingPage._state.data = {
      ok: true,
      start_date: "2026-12-01",
      end_date: "2026-12-09",
      cutoff_date: "2026-12-09",
      people: [{ id: "me", name: "峰哥", role: "主理人", active: true }],
      summary: { trade_realized_usd: 900, dividend_income_usd: 30, expense_usd: -50, payout_usd: 100, combined_net_usd: 880 },
      entries: [
        { id: 1, entry_date: "2026-12-07", kind: "expense", kind_zh: "费用支出", category: "行情费", person_name: "峰哥", symbol: "", currency: "USD", raw_amount: 50, fx_rate: 1, amount_usd: -50, note: "12月" }
      ],
      by_person: []
    };
    sandbox.BookkeepingPage.render();

    console.log(JSON.stringify({
      trades: nodes["trades-root"].innerHTML,
      ledgerTime: ltHtml,
      bookkeeping: nodes["bookkeeping-root"].innerHTML,
    }));
    """
    proc = subprocess.run(
        ["node", "-e", script, str(STATIC_DIR)],
        capture_output=True,
        text=True,
        check=True,
    )
    rendered = json.loads(proc.stdout)

    for name, html in rendered.items():
        # 1) 顶部控制区严格 <= 2 行
        top_rows = re.findall(r'class="dui-top-row"', html)
        assert 1 <= len(top_rows) <= 2, f"{name} 顶部行数超限: {len(top_rows)}"
        # 2) 严禁出现 USD 或 $
        visible_text = re.sub(r"<[^>]+>", " ", html)
        assert "USD" not in visible_text, f"{name} 出现冗余 USD"
        assert "$" not in visible_text, f"{name} 出现冗余 $"
        # 3) 严禁出现「笔数 X 笔」冗余单位
        assert not re.search(r"笔数\s*\d+\s*笔", visible_text), f"{name} 出现冗余单位「笔数 X 笔」"
        # 4) 所有 placeholder 须 <= 6 字（纯字段名，禁止举例式教学文案）
        for ph in re.findall(r'placeholder="([^"]*)"', html):
            assert len(ph) <= 6, f"{name} placeholder 过长: {ph!r}"
        # 5) 必须包含 data-tip 悬停帮助
        assert "data-tip=" in html, f"{name} 缺少 data-tip 悬停帮助"
